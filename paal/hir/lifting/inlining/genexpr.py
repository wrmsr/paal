"""Generator-expression fusion for `sum`, `any`, `all`, `min`, `max`, `tuple`, and `set` over `range`/`list`/`tuple`."""
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_freevars
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import UnsupportedError
from ....bytecode.decoding import decode
from ....utils import check
from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.ops import BackEdge
from ...ir.ops import BoolOf
from ...ir.ops import BoxBool
from ...ir.ops import BuildEmptySet
from ...ir.ops import BuildList
from ...ir.ops import Call
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import FloatBinary
from ...ir.ops import FloatCompare
from ...ir.ops import IntBinary
from ...ir.ops import IntCompare
from ...ir.ops import IsNone
from ...ir.ops import IsTrue
from ...ir.ops import Item
from ...ir.ops import Length
from ...ir.ops import ListAppend
from ...ir.ops import ListToTuple
from ...ir.ops import LoadField
from ...ir.ops import Null
from ...ir.ops import Release
from ...ir.ops import SetAdd
from ...ir.ops import Truth
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ...profiling.hints import InterpreterHints
from ...profiling.hints import take as take_hints
from ..capabilities.cfgstate import CfgState
from ..capabilities.coercer import ValueCoercer
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.inliningstate import InliningState
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..errors import HirUnsupportedError
from ..plans import NO_CALL_PLANS
from ..tracking import NO_FINALIZER
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import NotInlinedError
from ..tracking import State
from .common import COMPACT_LIMIT
from .common import BodyArrival
from .common import BodyJoin
from .common import LiftInstrFn
from .splicecfg import lift_body_instr


if ta.TYPE_CHECKING:
    from ..lifter.joins import JoinAndLoopLifter


##


class _RetryFloatError(Exception):
    pass


def _range_slot_offsets() -> tuple[int, int, int] | None:
    s0 = _rt.plan_slot_attr(range, 'start')
    s1 = _rt.plan_slot_attr(range, 'stop')
    s2 = _rt.plan_slot_attr(range, 'step')
    if s0 is None or s1 is None or s2 is None:
        return None
    return s0[1], s1[1], s2[1]


_RANGE_OFFSETS: tuple[int, int, int] | None = _range_slot_offsets()
_FUSED_REDUCERS: tuple[object, ...] = (sum, any, all, tuple, set, min, max)
_SET_PURE_STATIC: frozenset[type] = frozenset((int, str, bytes, bool, type(None), tuple))


def _state_with_drops(st: FrameState, extra: ta.Sequence[Value]) -> FrameState:
    if not extra:
        return st
    return FrameState(st.instr, st.stack, st.pending, st.live, (*st.drops, *extra), st.callee)


@dc.dataclass(slots=True)
class _GenexprPlan:
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    for_lbl: str
    body_lbl: str
    body_order: list[DecodedBlock] = dc.field() | dc.field_options(repr_fn='short')
    is_range: bool
    seq_cls: type | None
    need_guard_ver: int


def _detect_genexpr_source(
        policy: CompilePolicy,
        frames: FrameStateModel,
        gen_code: types.CodeType,
        get_iter_ins: DecodedInstr,
        src_val: Value,
) -> tuple[bool, type | None, int] | None:
    is_range = (
        isinstance(src_val, Call) and
        len(src_val.args) in (3, 4, 5) and
        isinstance(src_val.args[0], Const) and
        src_val.args[0].obj is range and
        isinstance(src_val.args[1], Null)
    )
    if is_range:
        return True, None, 0

    allowed = (list, tuple, range) if _RANGE_OFFSETS is not None else (list, tuple)
    kt = frames.known_type(src_val)
    if kt in allowed:
        return False, kt, 0

    gen_prof = policy.profiles(gen_code) if policy.profiles is not None else None
    seen_it = gen_prof.operand_types(get_iter_ins.offset) if gen_prof is not None else None
    if seen_it and (s0 := seen_it[0]) is not None and s0 in allowed and (ver := _rt.type_version(s0)):
        return False, s0, ver
    hint_it = take_hints(gen_code).get(get_iter_ins.offset)
    if hint_it and (h0 := hint_it[0]) is not None and h0 in allowed and (ver := _rt.type_version(h0)):
        return False, h0, ver
    return None


def _collect_genexpr_body(
        by_lbl: dict[str, DecodedBlock],
        for_lbl: str,
        ex_lbl: str,
        body_lbl: str,
        *,
        max_instrs: int,
) -> list[DecodedBlock] | None:
    seen_b: set[str] = {for_lbl, ex_lbl, body_lbl}
    post_b: list[DecodedBlock] = []
    dfs_b: list[tuple[DecodedBlock, int]] = [(by_lbl[body_lbl], 0)]
    while dfs_b:
        blk_b, si = dfs_b.pop()
        last_b = blk_b.instrs[-1]
        ctrl_b = last_b.opinfo.control
        if ctrl_b == 'yield':
            if last_b.opinfo.name != 'YIELD_VALUE' or last_b.oparg != 0 or len(blk_b.successors) != 1:
                return None
            cont_lbl = blk_b.successors[0]
            cont_blk = by_lbl[cont_lbl]
            # Continuation after YIELD_VALUE 0 must be [RESUME 5,] POP_TOP, JUMP_BACKWARD -> for_lbl.
            cnames = [i.opinfo.name for i in cont_blk.instrs if i.opinfo.name != 'RESUME']
            if cnames != ['POP_TOP', 'JUMP_BACKWARD'] or cont_blk.successors != (for_lbl,):
                return None
            post_b.append(blk_b)
            continue

        if ctrl_b not in ('next', 'jump', 'branch'):
            return None

        if si < len(blk_b.successors):
            dfs_b.append((blk_b, si + 1))
            nxt_lbl = blk_b.successors[si]
            if nxt_lbl not in seen_b:
                seen_b.add(nxt_lbl)
                dfs_b.append((by_lbl[nxt_lbl], 0))
        else:
            post_b.append(blk_b)

    post_b.reverse()
    if sum(len(b.instrs) for b in post_b) > max_instrs:
        return None

    for b_chk in post_b:
        for i_chk in b_chk.instrs:
            if i_chk.handler is not None:
                h_blk = by_lbl.get(f'bb{i_chk.handler.target}')
                if h_blk is None or not h_blk.instrs or h_blk.instrs[0].opinfo.name != 'CALL_INTRINSIC_1':
                    return None

    return post_b


def _validate_genexpr_shape(
        policy: CompilePolicy,
        frames: FrameStateModel,
        gen_code: types.CodeType,
        src_val: Value,
) -> _GenexprPlan | None:
    """
    Decode and validate CPython 3.15 single-loop `<genexpr>` shape:
      entry: [COPY_FREE_VARS?, LOAD_FAST[_BORROW] 0, GET_ITER 0, RETURN_GENERATOR]
      prep:  [POP_TOP] -> for_lbl
    """

    try:
        decoded = decode(gen_code, refuse_instrumented=not policy.allow_instrumented)
    except UnsupportedError:
        return None

    by_lbl = {b.label: b for b in decoded.blocks}
    ent = by_lbl[decoded.entry_label]
    ent_ins = ent.instrs
    if len(ent.successors) != 1:
        return None
    ent_i = 0
    while ent_i < len(ent_ins) and ent_ins[ent_i].opinfo.name in ('COPY_FREE_VARS', 'RESUME'):
        ent_i += 1
    ent_tail = ent_ins[ent_i:]
    if len(ent_tail) != 3:
        return None
    if (
        ent_tail[0].opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or
        ent_tail[0].oparg != 0 or
        ent_tail[1].opinfo.name != 'GET_ITER' or
        ent_tail[1].oparg != 0 or
        ent_tail[2].opinfo.name != 'RETURN_GENERATOR'
    ):
        return None

    prep = by_lbl[ent.successors[0]]
    if not prep.instrs or prep.instrs[0].opinfo.name != 'POP_TOP' or len(prep.successors) != 1:
        return None
    for mid in prep.instrs[1:]:
        if mid.opinfo.name not in ('COPY_FREE_VARS', 'RESUME'):
            return None

    src_info = _detect_genexpr_source(policy, frames, gen_code, ent_tail[1], src_val)
    if src_info is None:
        return None
    is_range, seq_cls, need_guard_ver = src_info

    for_lbl = prep.successors[0]
    for_blk = by_lbl[for_lbl]
    if (
        len(for_blk.instrs) != 1 or
        for_blk.instrs[0].opinfo.name != 'FOR_ITER' or
        len(for_blk.successors) != 2
    ):
        return None

    ex_lbl, body_lbl = for_blk.successors
    ex_blk = by_lbl[ex_lbl]
    if not ex_blk.instrs or ex_blk.instrs[-1].opinfo.name != 'RETURN_VALUE':
        return None

    body_order = _collect_genexpr_body(
        by_lbl,
        for_lbl,
        ex_lbl,
        body_lbl,
        max_instrs=policy.inlining.max_inline_instrs,
    )
    if body_order is None:
        return None

    return _GenexprPlan(
        decoded=decoded,
        for_lbl=for_lbl,
        body_lbl=body_lbl,
        body_order=body_order,
        is_range=is_range,
        seq_cls=seq_cls,
        need_guard_ver=need_guard_ver,
    )


##


class _GenexprFuser:
    """Short-lived collaborator that lowers one validated `<genexpr>` into an unboxed loop."""

    __slots__ = (
        '_acc_phi',
        '_b_ctxs',
        '_b_hir',
        '_b_joins',
        '_b_preds',
        '_b_states',
        '_branch_targets',
        '_call0_ins',
        '_call0_state',
        '_cells',
        '_cfg',
        '_coercer',
        '_container',
        '_container_ex_lbl',
        '_effects',
        '_frames',
        '_gen_code',
        '_graph',
        '_has_phi',
        '_joins',
        '_latch_in',
        '_lift_instr',
        '_loop_state',
        '_plan',
        '_policy',
        '_reducer',
        '_release_ins',
        '_scopes',
        '_short_in',
        '_src_val',
        '_start_blk',
        '_window',
    )

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            cfg: CfgState,
            joins: JoinAndLoopLifter,
            plan: _GenexprPlan,
            call0_ins: DecodedInstr,
            release_ins: DecodedInstr,
            reducer: object,
            gen_code: types.CodeType,
            cells: tuple[Value, ...] | None,
            src_val: Value,
            *,
            lift_instr: LiftInstrFn,
            window: int,
            branch_targets: tuple[str, str] | None,
            container_ex_lbl: str | None = None,
    ) -> None:
        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._cfg = cfg
        self._joins = joins
        self._lift_instr = lift_instr
        self._plan = plan
        self._call0_ins = call0_ins
        self._release_ins = release_ins
        self._reducer = reducer
        self._gen_code = gen_code
        self._cells = cells
        self._src_val = src_val
        self._window = window
        self._branch_targets = branch_targets
        self._container_ex_lbl = container_ex_lbl
        self._start_blk = graph.cur
        self._call0_state: FrameState | None = None
        self._loop_state: FrameState | None = None
        self._acc_phi: Phi | None = None
        self._has_phi: Phi | None = None
        self._container: Value | None = None
        self._b_preds: dict[str, int] = {}
        self._b_states: dict[str, State] = {}
        self._b_ctxs: dict[str, Inline] = {}
        self._b_joins: dict[str, BodyJoin] = {}
        self._b_hir: dict[str, Block] = {}
        self._latch_in: list[tuple[Block, Value | None, Value | None]] = []
        self._short_in: list[tuple[Block, bool]] = []

    def _emit_bounds(self, call0_state: FrameState) -> tuple[Value, Value, int, Value]:
        graph = self._graph
        coercer = self._coercer
        plan = self._plan
        if plan.is_range:
            r_call = ta.cast(Call, self._src_val)
            rargs = r_call.args[2:]
            if len(rargs) == 1:
                start_v: Value = graph.emit_at(ConstInt(value=0))
                stop_v: Value = coercer.int_of(Entry(rargs[0]), call0_state)
                return start_v, stop_v, 1, graph.emit_at(ConstInt(value=1))
            if len(rargs) == 2:
                start_v = coercer.int_of(Entry(rargs[0]), call0_state)
                stop_v = coercer.int_of(Entry(rargs[1]), call0_state)
                return start_v, stop_v, 1, graph.emit_at(ConstInt(value=1))

            if not (isinstance(rargs[2], Const) and type(rargs[2].obj) is int and rargs[2].obj != 0):
                raise NotInlinedError('non-constant range step')
            step_const = rargs[2].obj
            if not (-COMPACT_LIMIT < step_const < COMPACT_LIMIT):
                raise NotInlinedError('big range step')
            start_v = coercer.int_of(Entry(rargs[0]), call0_state)
            stop_v = coercer.int_of(Entry(rargs[1]), call0_state)
            step_v: Value = graph.emit_at(ConstInt(value=step_const))
            return start_v, stop_v, step_const, step_v

        seq_k = check.not_none(plan.seq_cls)
        if plan.need_guard_ver:
            self._frames.guard_type(self._src_val, seq_k, plan.need_guard_ver, call0_state)
        if seq_k is range:
            offs = check.not_none(_RANGE_OFFSETS)
            start_obj = graph.emit_at(LoadField(
                offset=offs[0], valid_offset=0, attr='start', args=[self._src_val], state=call0_state,
            ))
            start_v = graph.emit_at(UnboxInt(args=[start_obj], state=_state_with_drops(call0_state, (start_obj,))))
            graph.emit_at(Close(args=[start_obj]))
            stop_obj = graph.emit_at(LoadField(
                offset=offs[1], valid_offset=0, attr='stop', args=[self._src_val], state=call0_state,
            ))
            stop_v = graph.emit_at(UnboxInt(args=[stop_obj], state=_state_with_drops(call0_state, (stop_obj,))))
            graph.emit_at(Close(args=[stop_obj]))
            step_obj = graph.emit_at(LoadField(
                offset=offs[2], valid_offset=0, attr='step', args=[self._src_val], state=call0_state,
            ))
            step_v = graph.emit_at(UnboxInt(args=[step_obj], state=_state_with_drops(call0_state, (step_obj,))))
            graph.emit_at(Close(args=[step_obj]))
            cur_r = graph.cur
            zero_r = graph.emit_at(ConstInt(value=0))
            pos_step = graph.emit_at(IntCompare(cond='gt', args=[step_v, zero_r]))
            ok_blk = graph.graph.new_block('genexpr range pos')
            ok_blk.loop = cur_r.loop
            ok_blk.preds = [cur_r]
            neg_bail = graph.graph.new_block('genexpr range neg')
            neg_bail.loop = cur_r.loop
            neg_bail.preds = [cur_r]
            neg_bail.term = Leave(state=call0_state)
            cur_r.term = Branch(cond=pos_step, then=ok_blk, orelse=neg_bail)
            graph.cur = ok_blk
            return start_v, stop_v, 1, step_v

        start_v = graph.emit_at(ConstInt(value=0))
        stop_v = graph.emit_at(Length(kind=seq_k, args=[self._src_val], state=call0_state))
        step_v = graph.emit_at(ConstInt(value=1))
        return start_v, stop_v, 1, step_v

    def _emit_preheader(
            self,
            call0_state: FrameState,
            sum_rep: Rep,
    ) -> tuple[Value, Block, Phi, Block, Block]:
        graph = self._graph
        start_v, stop_v, step_const, step_v = self._emit_bounds(call0_state)
        pre_blk = graph.cur

        self._container = None
        if self._reducer in (tuple, list):
            self._container = graph.emit_at(BuildList(args=[], owned=()))
            self._loop_state = _state_with_drops(call0_state, (self._container,))
        elif self._reducer is set:
            self._container = graph.emit_at(BuildEmptySet())
            self._loop_state = _state_with_drops(call0_state, (self._container,))
        else:
            self._loop_state = call0_state

        init_acc: Value | None = None
        init_has: Value | None = None
        if self._reducer in (sum, min, max):
            init_acc = (
                graph.emit_at(ConstFloat(obj=0.0))
                if sum_rep is Rep.FLOAT else
                graph.emit_at(ConstInt(value=0))
            )
            if self._reducer in (min, max):
                init_has = graph.emit_at(ConstBool(value=False))

        hdr = graph.graph.new_block('genexpr hdr')
        hdr.loop = True
        cmp_cond = 'lt' if step_const > 0 else 'gt'
        if self._reducer is sum and sum_rep is Rep.FLOAT:
            # `sum(float_expr for x in empty)` must return `int(0)`, not `0.0`: bail cleanly on empty.
            non_empty = graph.emit_at(IntCompare(cond=cmp_cond, args=[start_v, stop_v]))
            pre_hdr = graph.graph.new_block('genexpr pre')
            pre_hdr.loop = pre_blk.loop
            pre_hdr.preds = [pre_blk]
            pre_hdr.term = Jump(target=hdr)
            empty_bail = graph.graph.new_block('genexpr empty float')
            empty_bail.loop = pre_blk.loop
            empty_bail.preds = [pre_blk]
            empty_bail.term = Leave(state=call0_state)
            pre_blk.term = Branch(cond=non_empty, then=pre_hdr, orelse=empty_bail)
            hdr.preds = [pre_hdr]
        else:
            pre_blk.term = Jump(target=hdr)
            hdr.preds = [pre_blk]

        idx_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.INT)))
        idx_phi.incoming.append(start_v)
        hdr.phis.append(idx_phi)

        if self._reducer in (sum, min, max):
            acc_phi = ta.cast(Phi, graph.graph.add(Phi(rep=sum_rep)))
            acc_phi.incoming.append(check.not_none(init_acc))
            hdr.phis.append(acc_phi)
            self._acc_phi = acc_phi
            if self._reducer in (min, max):
                has_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
                has_phi.incoming.append(check.not_none(init_has))
                hdr.phis.append(has_phi)
                self._has_phi = has_phi
            else:
                self._has_phi = None
        else:
            self._acc_phi = None
            self._has_phi = None

        body_entry = graph.graph.new_block('genexpr body')
        body_entry.loop = True
        body_entry.preds = [hdr]
        exhausted_blk = graph.graph.new_block('genexpr done')
        exhausted_blk.loop = pre_blk.loop
        exhausted_blk.preds = [hdr]

        cond_v = graph.emit_at(IntCompare(cond=cmp_cond, args=[idx_phi, stop_v]), block=hdr)
        hdr.term = Branch(cond=cond_v, then=body_entry, orelse=exhausted_blk)
        return step_v, hdr, idx_phi, body_entry, exhausted_blk

    def _yield_leave_state(
            self,
            st_r: State,
            ctx_r: Inline,
            extra_owned: Value | None = None,
    ) -> FrameState:
        extra: list[Value] = []
        for v_d in ctx_r.deferred:
            if not isinstance(v_d, (Const, Null, BoxBool)):
                extra.append(v_d)
        for li in sorted(ctx_r.owned_locals):
            lv = st_r.locals[li]
            if isinstance(lv, Value) and lv.rep is Rep.REF and not isinstance(lv, (Const, Null, BoxBool)):
                extra.append(lv)
        if extra_owned is not None and not isinstance(extra_owned, (Const, Null, BoxBool)):
            extra.append(extra_owned)
        return _state_with_drops(check.not_none(self._loop_state), extra)

    def _release_body_locals(self, blk_r: Block, st_r: State, ctx_r: Inline) -> None:
        graph = self._graph
        graph.cur, self._frames.state, self._scopes.inline = blk_r, st_r, ctx_r
        refs: list[Value] = []
        for v_d in ctx_r.deferred:
            if not isinstance(v_d, (Const, Null, BoxBool)):
                if self._frames.known_type(v_d) in NO_FINALIZER:
                    graph.emit_at(Close(args=[v_d]))
                else:
                    refs.append(v_d)
        ctx_r.deferred.clear()
        for li in sorted(ctx_r.owned_locals):
            lv = st_r.locals[li]
            if isinstance(lv, Value) and lv.rep is Rep.REF and not isinstance(lv, (Const, Null, BoxBool)):
                if self._frames.known_type(lv) in NO_FINALIZER:
                    graph.emit_at(Close(args=[lv]))
                else:
                    refs.append(lv)
        ctx_r.owned_locals.clear()
        if refs:
            st_rel = check.not_none(self._loop_state)
            for at in range(len(refs)):
                graph.emit_at(Release(
                    args=refs[at:],
                    state=st_rel,
                    at=st_rel.instr,
                    observed=False,
                    quiet=True,
                ))

    def _bool_of_entry(self, en: Entry, leave_state: FrameState) -> Value:
        graph = self._graph
        v = en.value
        if v.rep is Rep.BOOL:
            return v
        if v.rep is Rep.INT:
            z = graph.emit_at(ConstInt(value=0))
            return graph.emit_at(IntCompare(cond='ne', args=[v, z]))
        if v.rep is Rep.FLOAT:
            z_f = graph.emit_at(ConstFloat(obj=0.0))
            return graph.emit_at(FloatCompare(cond='ne', args=[v, z_f]))
        if isinstance(v, Const) and type(v.obj) in (bool, int, float, str, type(None)):
            return graph.emit_at(ConstBool(value=bool(v.obj)))
        kt_y = self._frames.known_type(v)
        if kt_y is bool:
            return graph.emit_at(IsTrue(args=[v]))
        if kt_y in (int, float, str, list, tuple, dict, set, bytes):
            return graph.emit_at(Truth(kind=kt_y, args=[v]))
        return graph.emit_at(BoolOf(args=[v], state=leave_state))

    def _send_edge(
            self,
            src_b: Block,
            dst_lbl: str,
            st_e: State,
            ctx_e: Inline,
            *,
            from_branch: bool = False,
    ) -> Block:
        graph = self._graph
        if dst_lbl == self._plan.for_lbl:
            # Filter skip: release owned locals and jump to latch with unchanged accumulator
            skip_b = graph.graph.new_block('gx_skip')
            skip_b.loop = True
            skip_b.preds = [src_b]
            self._release_body_locals(skip_b, st_e, ctx_e)
            self._latch_in.append((skip_b, self._acc_phi, self._has_phi))
            return skip_b

        dst_h = self._b_hir[dst_lbl]
        if self._b_preds.get(dst_lbl, 0) <= 1:
            dst_h.preds.append(src_b)
            self._b_states[dst_lbl] = st_e
            self._b_ctxs[dst_lbl] = ctx_e
            return dst_h

        if from_branch:
            edge_b = graph.graph.new_block('gx_edge')
            edge_b.loop = True
            edge_b.preds = [src_b]
            edge_b.term = Jump(target=dst_h)
            jn = self._b_joins.setdefault(dst_lbl, BodyJoin())
            jn.arrivals.append(BodyArrival(edge_b, st_e, ctx_e))
            dst_h.preds.append(edge_b)
            return edge_b

        jn = self._b_joins.setdefault(dst_lbl, BodyJoin())
        jn.arrivals.append(BodyArrival(src_b, st_e, ctx_e))
        dst_h.preds.append(src_b)
        return dst_h

    def _open_diamond(self, hb: Block, jn: BodyJoin) -> tuple[State, Inline]:
        if len(jn.arrivals) == 1:
            a0 = jn.arrivals[0]
            return a0.state, a0.ctx

        graph = self._graph
        a0 = jn.arrivals[0]
        if any(len(a.state.stack) != len(a0.state.stack) for a in jn.arrivals):
            raise NotInlinedError('genexpr mismatched stack diamond')
        st_cur = a0.state.copy()
        ctx_cur = Inline(
            check.not_none(self._loop_state),
            0,
            1,
            func=None,
            local_cells=self._cells,
            in_loop=True,
            resumed=None,
            window=4,
        )
        ctx_cur.owned_locals = set().union(*(a.ctx.owned_locals for a in jn.arrivals))
        ctx_cur.deferred = [v for a in jn.arrivals for v in a.ctx.deferred]
        if ctx_cur.deferred:
            raise NotInlinedError('genexpr deferred across diamond')

        for si_k in range(len(st_cur.stack)):
            reps_s = {a.state.stack[si_k].value.rep for a in jn.arrivals}
            if len(reps_s) != 1 or any(a.state.stack[si_k].owned for a in jn.arrivals):
                raise NotInlinedError('genexpr diamond stack phi')
            phi_s = ta.cast(Phi, graph.graph.add(Phi(rep=next(iter(reps_s)))))
            phi_s.incoming.extend(a.state.stack[si_k].value for a in jn.arrivals)
            hb.phis.append(phi_s)
            st_cur.stack[si_k] = Entry(phi_s)

        for li_k in range(len(st_cur.locals)):
            vals_l = [a.state.locals[li_k] for a in jn.arrivals]
            if all(v is vals_l[0] for v in vals_l):
                continue
            if not all(isinstance(v, Value) for v in vals_l):
                raise NotInlinedError('genexpr diamond local unbound')
            v_l = ta.cast(list[Value], vals_l)
            reps_l = {v.rep for v in v_l}
            if len(reps_l) != 1:
                raise NotInlinedError('genexpr diamond local rep')
            phi_l = ta.cast(Phi, graph.graph.add(Phi(rep=next(iter(reps_l)))))
            phi_l.incoming.extend(v_l)
            hb.phis.append(phi_l)
            st_cur.locals[li_k] = phi_l

        return st_cur, ctx_cur

    def _handle_branch(self, bb: DecodedBlock, last_b: DecodedInstr, ctx_cur: Inline) -> None:
        graph = self._graph
        frames = self._frames
        taken_l, fall_l = bb.successors
        bname = last_b.opinfo.name
        if bname not in (
            'POP_JUMP_IF_TRUE',
            'POP_JUMP_IF_FALSE',
            'POP_JUMP_IF_NONE',
            'POP_JUMP_IF_NOT_NONE',
        ):
            raise NotInlinedError('genexpr unsupported branch')

        top_b = frames.state.stack.pop()
        if bname in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE'):
            cond_b: Value = (
                top_b.value if top_b.value.rep is Rep.BOOL else
                graph.emit_at(IsTrue(args=[top_b.value]))
            )
            t_lbl, f_lbl = (taken_l, fall_l) if bname == 'POP_JUMP_IF_TRUE' else (fall_l, taken_l)
        else:
            if top_b.value.rep is not Rep.REF:
                raise NotInlinedError('genexpr non-ref none branch')
            cond_b = graph.emit_at(IsNone(args=[top_b.value]))
            if top_b.owned:
                graph.emit_at(Close(args=[top_b.value]))
            t_lbl, f_lbl = (taken_l, fall_l) if bname == 'POP_JUMP_IF_NONE' else (fall_l, taken_l)

        hb_now = graph.cur
        ctx_f = Inline(
            check.not_none(self._loop_state),
            0,
            1,
            func=None,
            local_cells=self._cells,
            in_loop=True,
            resumed=None,
            window=4,
            owned_locals=set(ctx_cur.owned_locals),
            deferred=list(ctx_cur.deferred),
        )
        t_blk = self._send_edge(hb_now, t_lbl, frames.state.copy(), ctx_cur, from_branch=True)
        f_blk = self._send_edge(hb_now, f_lbl, frames.state.copy(), ctx_f, from_branch=True)
        hb_now.term = Branch(cond=cond_b, then=t_blk, orelse=f_blk)

    def _handle_yield(self, ctx_cur: Inline, sum_rep: Rep, loop_state: FrameState) -> None:
        graph = self._graph
        frames = self._frames
        coercer = self._coercer
        if ctx_cur.ran_python or ctx_cur.done or ctx_cur.callouts > 0:
            raise NotInlinedError('genexpr body not pure')
        y_entry = frames.state.stack.pop()
        hb_now = graph.cur
        y_owned_ref = (
            y_entry.value
            if y_entry.owned and y_entry.value.rep is Rep.REF else
            None
        )
        y_state = self._yield_leave_state(frames.state, ctx_cur, y_owned_ref)

        if self._reducer in (tuple, list):
            if isinstance(y_entry.value, VirtualBoundMethod):
                raise NotInlinedError('genexpr tuple/list bound method')
            obj_e = frames.as_object(y_entry)
            graph.emit_at(ListAppend(
                args=[check.not_none(self._container), obj_e.value],
                owned=obj_e.owned,
            ))
            self._release_body_locals(hb_now, frames.state, ctx_cur)
            self._latch_in.append((hb_now, None, None))
            return

        if self._reducer is set:
            if y_entry.value.rep is Rep.INT:
                graph.emit_at(SetAdd(
                    key_type=int,
                    args=[check.not_none(self._container), y_entry.value],
                    state=y_state,
                ))
            else:
                if isinstance(y_entry.value, (VirtualEmptyDict, VirtualDict, VirtualBoundMethod)):
                    raise NotInlinedError('genexpr set unhashable virtual')
                obj_e = frames.as_object(y_entry)
                kt_s = frames.known_type(obj_e.value)
                if kt_s is not None and kt_s not in _SET_PURE_STATIC:
                    raise NotInlinedError('genexpr set non-pure static key')
                obj_state = self._yield_leave_state(
                    frames.state,
                    ctx_cur,
                    obj_e.value if obj_e.owned and obj_e.value.rep is Rep.REF else None,
                )
                key_t = kt_s if kt_s in (int, str) else None
                graph.emit_at(SetAdd(
                    key_type=key_t,
                    args=[check.not_none(self._container), obj_e.value],
                    state=obj_state,
                ))
                if (
                    obj_e.owned and
                    obj_e.value.rep is Rep.REF and
                    not isinstance(obj_e.value, (Const, Null, BoxBool))
                ):
                    graph.emit_at(Close(args=[obj_e.value]))

            self._release_body_locals(hb_now, frames.state, ctx_cur)
            self._latch_in.append((hb_now, None, None))
            return

        if self._reducer in (sum, min, max):
            if self._reducer in (min, max):
                kt_m = frames.known_type(y_entry.value)
                if y_entry.value.rep is Rep.REF and kt_m not in (int, float, None):
                    raise NotInlinedError('genexpr minmax non-numeric static')
                if (
                    y_entry.value.rep is Rep.REF and
                    kt_m is None and
                    self._call0_ins.offset in self._scopes.despecialized
                ):
                    raise NotInlinedError('genexpr minmax despecialized')

            if sum_rep is Rep.INT:
                if y_entry.value.rep is Rep.FLOAT or frames.known_type(y_entry.value) is float:
                    raise _RetryFloatError
                yv = coercer.int_of(y_entry, y_state)
                coercer.release_number(y_entry)
                y_state_after = self._yield_leave_state(frames.state, ctx_cur)
                if self._reducer is sum:
                    acc_next: Value = graph.emit_at(IntBinary(
                        op='add', args=[check.not_none(self._acc_phi), yv], state=y_state_after,
                    ))
                    self._release_body_locals(hb_now, frames.state, ctx_cur)
                    self._latch_in.append((hb_now, acc_next, None))
                    return
            else:
                yv = coercer.float_of(y_entry, float, y_state)
                coercer.release_number(y_entry)
                if self._reducer is sum:
                    acc_next = graph.emit_at(FloatBinary(
                        op='add', args=[check.not_none(self._acc_phi), yv],
                    ))
                    self._release_body_locals(hb_now, frames.state, ctx_cur)
                    self._latch_in.append((hb_now, acc_next, None))
                    return

            # `min` / `max`: update accumulator when `not has_phi` or `yv < acc_phi` / `yv > acc_phi`.
            self._release_body_locals(hb_now, frames.state, ctx_cur)
            acc_p = check.not_none(self._acc_phi)
            has_p = check.not_none(self._has_phi)
            true_v = graph.emit_at(ConstBool(value=True), block=hb_now)
            cmp_blk = graph.graph.new_block('gx_mm_cmp')
            cmp_blk.loop = True
            cmp_blk.preds = [hb_now]
            take_blk = graph.graph.new_block('gx_mm_take')
            take_blk.loop = True
            keep_blk = graph.graph.new_block('gx_mm_keep')
            keep_blk.loop = True
            hb_now.term = Branch(cond=has_p, then=cmp_blk, orelse=take_blk)
            cmp_op = 'lt' if self._reducer is min else 'gt'
            if sum_rep is Rep.INT:
                better: Value = graph.emit_at(IntCompare(cond=cmp_op, args=[yv, acc_p]), block=cmp_blk)
            else:
                better = graph.emit_at(FloatCompare(cond=cmp_op, args=[yv, acc_p]), block=cmp_blk)
            cmp_blk.term = Branch(cond=better, then=take_blk, orelse=keep_blk)
            take_blk.preds = [hb_now, cmp_blk]
            keep_blk.preds = [cmp_blk]
            self._latch_in.append((take_blk, yv, true_v))
            self._latch_in.append((keep_blk, acc_p, true_v))
            return

        bcond = self._bool_of_entry(y_entry, y_state)
        if (
            y_entry.owned and
            y_entry.value.rep is Rep.REF and
            not isinstance(y_entry.value, (Const, Null, BoxBool))
        ):
            graph.emit_at(Close(args=[y_entry.value]))

        self._release_body_locals(hb_now, frames.state, ctx_cur)
        short_b = graph.graph.new_block('gx_short')
        short_b.loop = self._start_blk.loop
        short_b.preds = [hb_now]
        cont_b = graph.graph.new_block('gx_cont')
        cont_b.loop = True
        cont_b.preds = [hb_now]
        if self._reducer is any:
            hb_now.term = Branch(cond=bcond, then=short_b, orelse=cont_b)
            self._short_in.append((short_b, True))
        else:
            hb_now.term = Branch(cond=bcond, then=cont_b, orelse=short_b)
            self._short_in.append((short_b, False))

        self._latch_in.append((cont_b, None, None))

    def _walk_body(
            self,
            call0_state: FrameState,
            sum_rep: Rep,
            inner_init: State,
            ctx: Inline,
            body_entry: Block,
    ) -> None:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        plan = self._plan
        self._b_preds = {}
        for bb in plan.body_order:
            if bb.instrs[-1].opinfo.control == 'yield':
                continue
            for s_lbl in bb.successors:
                if s_lbl != plan.for_lbl:
                    self._b_preds[s_lbl] = self._b_preds.get(s_lbl, 0) + 1

        self._b_states = {plan.body_lbl: inner_init}
        self._b_ctxs = {plan.body_lbl: ctx}
        self._b_joins = {}
        self._b_hir = {plan.body_lbl: body_entry}
        for bb in plan.body_order[1:]:
            hb = graph.graph.new_block(f'gx_{bb.label}')
            hb.loop = True
            self._b_hir[bb.label] = hb

        self._latch_in = []
        self._short_in = []

        for bb in plan.body_order:
            hb = self._b_hir[bb.label]
            if bb.label in self._b_joins:
                jn = self._b_joins[bb.label]
                if not jn.arrivals:
                    continue
                st_cur, ctx_cur = self._open_diamond(hb, jn)
            elif bb.label in self._b_states:
                st_cur, ctx_cur = self._b_states[bb.label], self._b_ctxs[bb.label]
            else:
                continue

            graph.cur, frames.state, scopes.inline = hb, st_cur, ctx_cur
            for ins_b in bb.instrs[:-1]:
                if not lift_body_instr(graph, scopes, frames, ins_b, lift_instr=self._lift_instr):
                    raise NotInlinedError('genexpr body instr left')

            last_b = bb.instrs[-1]
            ctrl_b = last_b.opinfo.control
            if ctrl_b == 'next':
                if not lift_body_instr(graph, scopes, frames, last_b, lift_instr=self._lift_instr):
                    raise NotInlinedError('genexpr body last left')
                hb_now = graph.cur
                hb_now.term = Jump(
                    target=self._send_edge(hb_now, bb.successors[0], frames.state, ctx_cur),
                )
            elif ctrl_b == 'jump':
                hb_now = graph.cur
                hb_now.term = Jump(
                    target=self._send_edge(hb_now, bb.successors[0], frames.state, ctx_cur),
                )
            elif ctrl_b == 'branch':
                self._handle_branch(bb, last_b, ctx_cur)
            elif ctrl_b == 'yield':
                self._handle_yield(ctx_cur, sum_rep, call0_state)

    def _emit_latch_and_join(
            self,
            call0_state: FrameState,
            loop_state: FrameState,
            sum_rep: Rep,
            hdr: Block,
            idx_phi: Phi,
            step_v: Value,
            exhausted_blk: Block,
    ) -> tuple[Block, Value]:
        graph = self._graph
        if not self._latch_in:
            raise NotInlinedError('genexpr has no loop back-edge')

        latch = graph.graph.new_block('genexpr latch')
        latch.loop = True
        latch.preds = [b_l for b_l, _, _ in self._latch_in]
        for b_l, _, _ in self._latch_in:
            b_l.term = Jump(target=latch)

        if self._reducer in (sum, min, max):
            acc_phi_s = check.not_none(self._acc_phi)
            if len(self._latch_in) == 1:
                acc_latch: Value = check.not_none(self._latch_in[0][1])
            else:
                acc_lphi = ta.cast(Phi, graph.graph.add(Phi(rep=sum_rep)))
                acc_lphi.incoming.extend(check.not_none(v_a) for _, v_a, _ in self._latch_in)
                latch.phis.append(acc_lphi)
                acc_latch = acc_lphi
            acc_phi_s.incoming.append(acc_latch)

            if self._reducer in (min, max):
                has_phi_s = check.not_none(self._has_phi)
                if len(self._latch_in) == 1:
                    has_latch: Value = check.not_none(self._latch_in[0][2])
                else:
                    has_lphi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
                    has_lphi.incoming.extend(check.not_none(v_h) for _, _, v_h in self._latch_in)
                    latch.phis.append(has_lphi)
                    has_latch = has_lphi
                has_phi_s.incoming.append(has_latch)

        graph.cur, self._scopes.inline = latch, None
        idx_next = graph.emit_at(IntBinary(op='add', args=[idx_phi, step_v], state=loop_state))
        graph.emit_at(BackEdge(instr=self._call0_ins, state=loop_state, deopt_on_pending=True))
        idx_phi.incoming.append(idx_next)
        hdr.preds.append(latch)
        latch.term = Jump(target=hdr)

        if self._branch_targets is not None:
            res_val: Value = graph.emit_at(
                ConstBool(value=(self._reducer is all)), block=exhausted_blk,
            )
            return exhausted_blk, res_val
        if self._reducer is sum:
            return exhausted_blk, check.not_none(self._acc_phi)
        if self._reducer in (min, max):
            done_mm = graph.graph.new_block('genexpr minmax ok')
            done_mm.loop = exhausted_blk.loop
            done_mm.preds = [exhausted_blk]
            empty_mm = graph.graph.new_block('genexpr minmax empty')
            empty_mm.loop = exhausted_blk.loop
            empty_mm.preds = [exhausted_blk]
            empty_mm.term = Leave(state=call0_state)
            exhausted_blk.term = Branch(cond=check.not_none(self._has_phi), then=done_mm, orelse=empty_mm)
            return done_mm, check.not_none(self._acc_phi)
        if self._reducer in (set, list):
            return exhausted_blk, check.not_none(self._container)
        if self._reducer is tuple:
            lst = check.not_none(self._container)
            tup = graph.emit_at(ListToTuple(args=[lst], state=loop_state), block=exhausted_blk)
            graph.emit_at(Close(args=[lst]), block=exhausted_blk)
            return exhausted_blk, tup
        if not self._short_in:
            res_val = graph.emit_at(ConstBool(value=(self._reducer is all)), block=exhausted_blk)
            return exhausted_blk, res_val

        done_blk = graph.graph.new_block('genexpr join')
        done_blk.loop = self._start_blk.loop
        ex_val = graph.emit_at(ConstBool(value=(self._reducer is all)), block=exhausted_blk)
        exhausted_blk.term = Jump(target=done_blk)
        done_blk.preds = [exhausted_blk]
        res_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
        res_phi.incoming.append(ex_val)
        for sb, sval in self._short_in:
            sv = graph.emit_at(ConstBool(value=sval), block=sb)
            sb.term = Jump(target=done_blk)
            done_blk.preds.append(sb)
            res_phi.incoming.append(sv)
        done_blk.phis.append(res_phi)
        return done_blk, res_phi

    def _finish_branch_target(self, caller: State, blk: Block, target_lbl: str) -> None:
        graph = self._graph
        frames = self._frames
        after = caller.copy()
        ops_win = after.stack[len(after.stack) - self._window:]
        del after.stack[len(after.stack) - self._window:]
        graph.cur, frames.state = blk, after
        after.stack.append(Entry(graph.emit_at(Const(obj=None, type=type(None))), owned=False))
        after.stack.append(Entry(graph.emit_at(Null()), owned=False))
        self._effects.release(
            self._release_ins,
            [e.value for e in ops_win if e.owned and e.value.rep is Rep.REF],
            then=self._cfg.by_label[target_lbl].instrs[0],
        )
        target = self._joins.edge(graph.cur, target_lbl, after, two_way=False)
        graph.cur.term = Jump(target=target)

    def try_emit(self, sum_rep: Rep) -> bool:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        policy = self._policy
        mark = graph.mark()
        self._start_blk = mark.start
        saved_state = frames.state
        saved_taken = set(scopes.taken)
        caller = saved_state.copy()
        frames.state = caller
        try:
            call0_state = frames.frame_state(self._call0_ins)
            self._call0_state = call0_state
            step_v, hdr, idx_phi, body_entry, exhausted_blk = self._emit_preheader(call0_state, sum_rep)
            loop_state = check.not_none(self._loop_state)

            graph.cur = body_entry
            if self._plan.is_range or self._plan.seq_cls is range:
                elem_entry = Entry(idx_phi)
            else:
                seq_k = check.not_none(self._plan.seq_cls)
                item_v = graph.emit_at(Item(
                    kind=seq_k, args=[self._src_val, idx_phi], state=loop_state,
                ))
                elem_entry = Entry(item_v, owned=True)

            ctx = Inline(
                loop_state,
                0,
                1,
                func=None,
                local_cells=self._cells,
                in_loop=True,
                resumed=None,
                window=4,
            )
            inner_init = State(
                [elem_entry],
                [UNBOUND] * self._gen_code.co_nlocals,
                dict(caller.ints),
                dict(caller.floats),
                dict(caller.types),
            )
            profile = policy.profiles(self._gen_code) if policy.profiles is not None else None
            if profile is None and (gen_hints := take_hints(self._gen_code)):
                profile = InterpreterHints(gen_hints)
            with scopes.enter_callee(
                code=self._gen_code,
                decoded=self._plan.decoded,
                inline=ctx,
                profile=profile,
                call_plans=NO_CALL_PLANS,
            ):
                frames.state = inner_init
                self._walk_body(loop_state, sum_rep, inner_init, ctx, body_entry)
                done_blk, res_val = self._emit_latch_and_join(
                    call0_state,
                    loop_state,
                    sum_rep,
                    hdr,
                    idx_phi,
                    step_v,
                    exhausted_blk,
                )
        except _RetryFloatError:
            graph.rollback(mark)
            scopes.null_done = None
            scopes.taken = saved_taken
            frames.state = saved_state
            raise
        except (NotInlinedError, HirUnsupportedError):
            graph.rollback(mark)
            scopes.null_done = None
            scopes.taken = saved_taken
            frames.state = saved_state
            return False

        graph.pin(self._gen_code)
        if self._branch_targets is not None:
            ex_lbl_t, short_lbl_t = self._branch_targets
            self._finish_branch_target(caller, exhausted_blk, ex_lbl_t)
            if self._short_in:
                if len(self._short_in) == 1:
                    short_blk = self._short_in[0][0]
                else:
                    short_blk = graph.graph.new_block('genexpr short')
                    short_blk.loop = self._start_blk.loop
                    short_blk.preds = [sb for sb, _ in self._short_in]
                    for sb, _ in self._short_in:
                        sb.term = Jump(target=short_blk)
                self._finish_branch_target(caller, short_blk, short_lbl_t)
            return True

        if self._container_ex_lbl is not None:
            after_c = caller.copy()
            ops_win = after_c.stack[len(after_c.stack) - self._window:]
            del after_c.stack[len(after_c.stack) - self._window:]
            graph.cur, frames.state = done_blk, after_c
            after_c.stack.append(Entry(res_val, owned=True))
            after_c.stack.append(Entry(graph.emit_at(Const(obj=None, type=type(None))), owned=False))
            after_c.stack.append(Entry(graph.emit_at(Null()), owned=False))
            rel_c: list[Value] = []
            for e in ops_win:
                if not (e.owned and e.value.rep is Rep.REF):
                    continue
                if isinstance(e.value, BuildEmptySet) or (isinstance(e.value, BuildList) and not e.value.args):
                    graph.emit_at(Close(args=[e.value]))
                else:
                    rel_c.append(e.value)
            if rel_c:
                self._effects.release(
                    self._release_ins,
                    rel_c,
                    then=self._cfg.by_label[self._container_ex_lbl].instrs[0],
                )
            target_c = self._joins.edge(graph.cur, self._container_ex_lbl, after_c, two_way=False)
            graph.cur.term = Jump(target=target_c)
            return True

        after = caller.copy()
        operands = after.stack[len(after.stack) - self._window:]
        del after.stack[len(after.stack) - self._window:]
        after.stack.append(Entry(res_val, owned=(self._reducer in (tuple, list, set))))
        graph.cur, frames.state = done_blk, after
        self._effects.release(self._release_ins, [e.value for e in operands if e.owned and e.value.rep is Rep.REF])
        return True


def _fuse_genexpr_core(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        cfg: CfgState,
        joins: JoinAndLoopLifter,
        call0_ins: DecodedInstr,
        release_ins: DecodedInstr,
        reducer: object,
        gen_code: types.CodeType,
        cells: tuple[Value, ...] | None,
        src_val: Value,
        *,
        lift_instr: LiftInstrFn,
        window: int,
        branch_targets: tuple[str, str] | None,
        container_ex_lbl: str | None = None,
) -> bool:
    plan = _validate_genexpr_shape(policy, frames, gen_code, src_val)
    if plan is None:
        return False

    fuser = _GenexprFuser(
        graph,
        scopes,
        policy,
        frames,
        coercer,
        effects,
        cfg,
        joins,
        plan,
        call0_ins,
        release_ins,
        reducer,
        gen_code,
        cells,
        src_val,
        lift_instr=lift_instr,
        window=window,
        branch_targets=branch_targets,
        container_ex_lbl=container_ex_lbl,
    )
    try:
        return fuser.try_emit(Rep.INT)
    except _RetryFloatError:
        return fuser.try_emit(Rep.FLOAT)


##


def try_fuse_any_all_genexpr(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        cfg: CfgState,
        inlining_state: InliningState,
        joins: JoinAndLoopLifter,
        call0_ins: DecodedInstr,
        reducer: object,
        ex_lbl: str,
        short_lbl: str,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Fuse CPython 3.15's bytecode-inlined `any(<genexpr>)` / `all(<genexpr>)` (`CALL 0 -> PUSH_NULL -> FOR_ITER ->
    TO_BOOL -> POP_JUMP_IF_{TRUE|FALSE}`) directly into an unboxed loop over `range`/`list`/`tuple`, branching to
    `short_lbl` on short-circuit or `ex_lbl` on exhaustion (each with `(Const(None), Null())` on top for
    `POP_ITER`).
    """

    st = frames.state
    if len(st.stack) < 2:
        return False
    fn_val = frames.settle(2)
    ginfo = inlining_state.local_genexpr(fn_val)
    if ginfo is None or not graph.is_local_func_unescaped(fn_val, observed=policy.observed):
        return False
    gen_code, cells = ginfo
    if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
        return False
    src_val = st.stack[-1].value
    if src_val.rep is not Rep.REF or isinstance(src_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
        return False
    return _fuse_genexpr_core(
        graph,
        scopes,
        policy,
        frames,
        coercer,
        effects,
        cfg,
        joins,
        call0_ins,
        call0_ins,
        reducer,
        gen_code,
        cells,
        src_val,
        lift_instr=lift_instr,
        window=2,
        branch_targets=(ex_lbl, short_lbl),
    )


def try_fuse_container_genexpr(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        cfg: CfgState,
        inlining_state: InliningState,
        joins: JoinAndLoopLifter,
        call0_ins: DecodedInstr,
        reducer: object,
        ex_lbl: str,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Fuse CPython 3.15's bytecode-inlined `list`/`tuple`/`set` `<genexpr>` (`BUILD_{LIST|SET} 0 -> ... -> CALL 0 ->
    PUSH_NULL -> FOR_ITER -> {LIST_APPEND|SET_ADD} 3 -> JUMP_BACKWARD`) directly into an unboxed loop over
    `range`/`list`/`tuple`, replacing the empty container at `stack[-3]` with the populated one and jumping to
    `ex_lbl` with `(new_container, Const(None), Null())` on top for `END_FOR; POP_ITER`.
    """

    st = frames.state
    if len(st.stack) < 3:
        return False
    if reducer is set and call0_ins.offset in scopes.despecialized:
        return False
    cont_e = st.stack[-3]
    if not (cont_e.owned and frames.known_type(cont_e.value) is reducer):
        return False
    fn_val = frames.settle(2)
    ginfo = inlining_state.local_genexpr(fn_val)
    if ginfo is None or not graph.is_local_func_unescaped(fn_val, observed=policy.observed):
        return False
    gen_code, cells = ginfo
    if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
        return False
    src_val = st.stack[-1].value
    if src_val.rep is not Rep.REF or isinstance(src_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
        return False
    return _fuse_genexpr_core(
        graph,
        scopes,
        policy,
        frames,
        coercer,
        effects,
        cfg,
        joins,
        call0_ins,
        call0_ins,
        reducer,
        gen_code,
        cells,
        src_val,
        lift_instr=lift_instr,
        window=3,
        branch_targets=None,
        container_ex_lbl=ex_lbl,
    )


def try_fuse_genexpr(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        cfg: CfgState,
        inlining_state: InliningState,
        joins: JoinAndLoopLifter,
        call0_ins: DecodedInstr,
        call1_ins: DecodedInstr,
        *,
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Fuse `sum(expr for x in iterable)`, `any(...)`, and `all(...)` over a pure, single-loop generator
    expression (`MAKE_FUNCTION <genexpr> -> <iterable> -> CALL 0 -> CALL 1`) into a direct unboxed loop with
    zero `PyGenObject` allocation and zero generator resumptions.
    """

    if scopes.inline is not None or policy.observed:
        return False
    st = frames.state
    if len(st.stack) < 4:
        return False
    reducer_v = st.stack[-4].value
    if not (isinstance(reducer_v, Const) and reducer_v.obj in _FUSED_REDUCERS):
        return False
    if reducer_v.obj is set and call0_ins.offset in scopes.despecialized:
        return False
    if not isinstance(st.stack[-3].value, Null):
        return False
    fn_val = frames.settle(2)
    ginfo = inlining_state.local_genexpr(fn_val)
    if ginfo is None or not graph.is_local_func_unescaped(fn_val, observed=policy.observed):
        return False
    gen_code, cells = ginfo
    if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
        return False
    src_val = st.stack[-1].value
    if src_val.rep is not Rep.REF or isinstance(src_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
        return False
    return _fuse_genexpr_core(
        graph,
        scopes,
        policy,
        frames,
        coercer,
        effects,
        cfg,
        joins,
        call0_ins,
        call1_ins,
        reducer_v.obj,
        gen_code,
        cells,
        src_val,
        lift_instr=lift_instr,
        window=4,
        branch_targets=None,
    )
