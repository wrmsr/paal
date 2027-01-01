"""Multi-stage loop-nest and body-CFG fuser for validated `<genexpr>` plans."""
import types
import typing as ta

from .....bytecode.decoding import Block as DecodedBlock
from .....bytecode.decoding import DecodedInstr
from .....utils import check
from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import ForIter
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.ops import BackEdge
from ....ir.ops import BoxBool
from ....ir.ops import BuildEmptySet
from ....ir.ops import BuildList
from ....ir.ops import Call
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstInt
from ....ir.ops import DictIterVal
from ....ir.ops import Dup
from ....ir.ops import IntBinary
from ....ir.ops import IntCompare
from ....ir.ops import IsNone
from ....ir.ops import IsTrue
from ....ir.ops import Item
from ....ir.ops import Length
from ....ir.ops import LoadField
from ....ir.ops import Null
from ....ir.ops import UnboxInt
from ....ir.ops import VirtualDictIter
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from ....profiling.hints import InterpreterHints
from ....profiling.hints import take as take_hints
from ....profiling.kinds.operand_types import OperandTypes
from ...capabilities.cfgstate import CfgState
from ...capabilities.coercer import ValueCoercer
from ...capabilities.constants import _VIRTUAL_STACK_OPS
from ...capabilities.effects import FrameEffects
from ...capabilities.framemodel import FrameStateModel
from ...capabilities.graphemit import GraphEmitter
from ...capabilities.policy import CompilePolicy
from ...capabilities.scopes import LiftScopeStack
from ...errors import HirUnsupportedError
from ...plans import NO_CALL_PLANS
from ...tracking import UNBOUND
from ...tracking import Entry
from ...tracking import Inline
from ...tracking import NotInlinedError
from ...tracking import State
from ..common import COMPACT_LIMIT
from ..common import BodyArrival
from ..common import BodyJoin
from ..common import LiftInstrFn
from ..splicecfg import lift_body_instr
from .consumers import GenexprConsumer
from .consumers import LatchEdge
from .consumers import release_body_locals
from .planning import BORROWED_DEFAULT_OPS
from .planning import PURE_DEFAULT_OPS
from .planning import RANGE_OFFSETS
from .planning import GenexprPlan
from .planning import RetryFloatError
from .planning import StageSpec
from .planning import state_with_drops


if ta.TYPE_CHECKING:
    from ...lifter.joins import JoinAndLoopLifter


##


class GenexprFuser:
    """Short-lived collaborator that lowers one validated `<genexpr>` into an unboxed multi-stage loop."""

    __slots__ = (
        '__weakref__',
        '_active_d_own',
        '_b_ctxs',
        '_b_hir',
        '_b_joins',
        '_b_preds',
        '_b_states',
        '_base_loop_state',
        '_branch_targets',
        '_call0_state',
        '_cells',
        '_cfg',
        '_coercer',
        '_consumer',
        '_container_ex_lbl',
        '_cur_acc',
        '_cur_comp',
        '_cur_has',
        '_default_instrs',
        '_effects',
        '_first_ins',
        '_frames',
        '_gen_code',
        '_graph',
        '_joins',
        '_latch_in',
        '_lift_instr',
        '_loop_state',
        '_plan',
        '_policy',
        '_reducer',
        '_release_ins',
        '_scopes',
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
            plan: GenexprPlan,
            first_ins: DecodedInstr,
            release_ins: DecodedInstr,
            reducer: object,
            gen_code: types.CodeType,
            cells: tuple[Value, ...] | None,
            *,
            lift_instr: LiftInstrFn,
            window: int,
            branch_targets: tuple[str, str] | None,
            container_ex_lbl: str | None = None,
            default_instrs: tuple[DecodedInstr, ...] = (),
    ) -> None:
        super().__init__()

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
        self._first_ins = first_ins
        self._release_ins = release_ins
        self._reducer = reducer
        self._gen_code = gen_code
        self._cells = cells
        self._window = window
        self._branch_targets = branch_targets
        self._container_ex_lbl = container_ex_lbl
        self._default_instrs = default_instrs
        self._consumer = GenexprConsumer(
            graph,
            scopes,
            frames,
            coercer,
            first_ins,
            reducer,
            branch_targets,
            graph.cur,
        )
        self._call0_state: FrameState | None = None
        self._base_loop_state: FrameState | None = None
        self._loop_state: FrameState | None = None
        self._active_d_own: Value | None = None
        self._cur_acc: Value | None = None
        self._cur_comp: Value | None = None
        self._cur_has: Value | None = None
        self._b_preds: dict[str, int] = {}
        self._b_states: dict[str, State] = {}
        self._b_ctxs: dict[str, Inline] = {}
        self._b_joins: dict[str, BodyJoin] = {}
        self._b_hir: dict[str, Block] = {}
        self._latch_in: list[LatchEdge] = []

    def _emit_stage_bounds(
            self,
            stage: StageSpec,
            call0_state: FrameState,
    ) -> tuple[Value, Value, int, Value]:
        graph = self._graph
        coercer = self._coercer
        if stage.kind == 'range_call':
            r_call = ta.cast(Call, stage.src_val)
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

        if stage.kind == 'range_obj':
            offs = check.not_none(RANGE_OFFSETS)
            start_obj = graph.emit_at(LoadField(
                offset=offs[0], valid_offset=0, attr='start', args=[stage.src_val], state=call0_state,
            ))
            start_v = graph.emit_at(UnboxInt(args=[start_obj], state=state_with_drops(call0_state, (start_obj,))))
            graph.emit_at(Close(args=[start_obj]))
            stop_obj = graph.emit_at(LoadField(
                offset=offs[1], valid_offset=0, attr='stop', args=[stage.src_val], state=call0_state,
            ))
            stop_v = graph.emit_at(UnboxInt(args=[stop_obj], state=state_with_drops(call0_state, (stop_obj,))))
            graph.emit_at(Close(args=[stop_obj]))
            step_obj = graph.emit_at(LoadField(
                offset=offs[2], valid_offset=0, attr='step', args=[stage.src_val], state=call0_state,
            ))
            step_v = graph.emit_at(UnboxInt(args=[step_obj], state=state_with_drops(call0_state, (step_obj,))))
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

        seq_k = check.not_none(stage.seq_cls)
        start_v = graph.emit_at(ConstInt(value=0))
        stop_v = graph.emit_at(Length(kind=seq_k, args=[stage.src_val], state=call0_state))
        step_v = graph.emit_at(ConstInt(value=1))
        return start_v, stop_v, 1, step_v

    def _lift_default_instrs(self, call0_state: FrameState) -> Entry:
        """
        Speculatively lift 2-arg `next(<genexpr>, default)`'s default expression in the outer scope, requiring
        every emitted op to be pure and side-effect-free, and pinning every leaving op's `FrameState` to
        `call0_state` (with live temporary default-stack owned refs in `drops`).
        """

        graph = self._graph
        frames = self._frames
        base_blk = graph.cur
        base_depth = len(frames.state.stack)
        for ins_d in self._default_instrs:
            op_i0 = len(base_blk.ops)
            live_owned = [
                e.value for e in frames.state.stack[base_depth:]
                if e.owned and e.value.rep is Rep.REF and not isinstance(e.value, (Const, Null, BoxBool))
            ]
            self._lift_instr(ins_d)
            if graph.cur is not base_blk or base_blk.term is not None:
                raise NotInlinedError('next default split block')
            if len(frames.state.stack) < base_depth:
                raise NotInlinedError('next default stack underflow')
            for op in base_blk.ops[op_i0:]:
                if type(op) not in PURE_DEFAULT_OPS:
                    raise NotInlinedError(f'next default impure op {op.mnemonic}')
                if op.state is not None:
                    op.state = state_with_drops(call0_state, live_owned)
                if isinstance(op, Close):
                    if op.args and op.args[0] in live_owned:
                        live_owned.remove(op.args[0])
                elif op.rep is Rep.REF and type(op) not in BORROWED_DEFAULT_OPS:
                    live_owned.append(op)

        if len(frames.state.stack) != base_depth + 1:
            raise NotInlinedError('next default bad stack delta')
        def_entry = frames.state.stack.pop()
        if type(def_entry.value) in _VIRTUAL_STACK_OPS or def_entry.local is not None:
            raise NotInlinedError('next default virtual/pending value')
        return def_entry

    def _send_edge(
            self,
            src_b: Block,
            dst_lbl: str,
            st_e: State,
            ctx_e: Inline,
            *,
            from_branch: bool = False,
            in_loop: bool = True,
    ) -> Block:
        graph = self._graph
        if dst_lbl == self._plan.for_lbl:
            if ctx_e.ran_python or ctx_e.done or ctx_e.callouts > 0:
                raise NotInlinedError('genexpr filter not pure')
            # Filter skip: release owned locals and jump to latch with unchanged accumulator
            skip_b = graph.graph.new_block('gx_skip')
            skip_b.loop = in_loop
            skip_b.preds = [src_b]
            release_body_locals(
                graph,
                self._scopes,
                self._frames,
                skip_b,
                st_e,
                ctx_e,
                check.not_none(self._loop_state),
            )
            self._latch_in.append((skip_b, self._cur_acc, self._cur_has, self._cur_comp))
            return skip_b

        dst_h = self._b_hir[dst_lbl]
        if self._b_preds.get(dst_lbl, 0) <= 1:
            dst_h.preds.append(src_b)
            self._b_states[dst_lbl] = st_e
            self._b_ctxs[dst_lbl] = ctx_e
            return dst_h

        if from_branch:
            edge_b = graph.graph.new_block('gx_edge')
            edge_b.loop = in_loop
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

    def _open_diamond(self, hb: Block, jn: BodyJoin, *, in_loop: bool) -> tuple[State, Inline]:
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
            in_loop=in_loop,
            resumed=None,
            window=4,
        )
        ctx_cur.owned_locals = set().union(*(a.ctx.owned_locals for a in jn.arrivals))
        def0 = a0.ctx.deferred
        if all(
            len(a.ctx.deferred) == len(def0) and
            all(x is y for x, y in zip(a.ctx.deferred, def0))
            for a in jn.arrivals[1:]
        ):
            ctx_cur.deferred = list(def0)
        else:
            raise NotInlinedError('genexpr deferred across diamond')

        for si_k in range(len(st_cur.stack)):
            reps_s = {a.state.stack[si_k].value.rep for a in jn.arrivals}
            owns_s = {a.state.stack[si_k].owned for a in jn.arrivals}
            if len(reps_s) != 1 or len(owns_s) != 1:
                raise NotInlinedError('genexpr diamond stack phi')
            phi_s = ta.cast(Phi, graph.graph.add(Phi(rep=next(iter(reps_s)))))
            phi_s.incoming.extend(a.state.stack[si_k].value for a in jn.arrivals)
            hb.phis.append(phi_s)
            st_cur.stack[si_k] = Entry(phi_s, owned=next(iter(owns_s)))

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

    def _handle_branch(self, bb: DecodedBlock, last_b: DecodedInstr, ctx_cur: Inline, *, in_loop: bool) -> None:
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
            in_loop=in_loop,
            resumed=None,
            window=4,
            owned_locals=set(ctx_cur.owned_locals),
            deferred=list(ctx_cur.deferred),
        )
        t_blk = self._send_edge(hb_now, t_lbl, frames.state.copy(), ctx_cur, from_branch=True, in_loop=in_loop)
        f_blk = self._send_edge(hb_now, f_lbl, frames.state.copy(), ctx_f, from_branch=True, in_loop=in_loop)
        hb_now.term = Branch(cond=cond_b, then=t_blk, orelse=f_blk)

    def _walk_body(
            self,
            sum_rep: Rep,
            inner_init: State,
            ctx: Inline,
            body_entry: Block,
            *,
            in_loop: bool,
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
            hb.loop = in_loop
            self._b_hir[bb.label] = hb

        self._latch_in = []

        for bb in plan.body_order:
            hb = self._b_hir[bb.label]
            if bb.label in self._b_joins:
                jn = self._b_joins[bb.label]
                if not jn.arrivals:
                    continue
                st_cur, ctx_cur = self._open_diamond(hb, jn, in_loop=in_loop)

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
                    target=self._send_edge(hb_now, bb.successors[0], frames.state, ctx_cur, in_loop=in_loop),
                )

            elif ctrl_b == 'jump':
                hb_now = graph.cur
                hb_now.term = Jump(
                    target=self._send_edge(hb_now, bb.successors[0], frames.state, ctx_cur, in_loop=in_loop),
                )

            elif ctrl_b == 'branch':
                self._handle_branch(bb, last_b, ctx_cur, in_loop=in_loop)

            elif ctrl_b == 'yield':
                self._consumer.emit_yield(
                    ctx_cur,
                    sum_rep,
                    self._cur_acc,
                    self._cur_has,
                    self._cur_comp,
                    check.not_none(self._loop_state),
                    self._active_d_own,
                    self._latch_in,
                    in_loop=in_loop,
                )

    def _emit_zip_count(
            self,
            stage: StageSpec,
            bounds: tuple[Value, Value, int, Value] | None,
            call0_state: FrameState,
    ) -> Value:
        graph = self._graph
        if stage.kind == 'empty':
            return graph.emit_at(ConstInt(value=0))
        start_v, stop_v, step_const, step_v = check.not_none(bounds)
        if stage.kind == 'seq':
            return stop_v

        zero_v = graph.emit_at(ConstInt(value=0))
        if (
            step_const > 0 and
            isinstance(start_v, ConstInt) and
            start_v.value == 0 and
            isinstance(step_v, ConstInt) and
            step_v.value == 1
        ):
            return graph.emit_at(IntBinary(op='max', args=[stop_v, zero_v], state=call0_state))

        cur_b = graph.cur
        one_v = graph.emit_at(ConstInt(value=1))
        has_any = graph.emit_at(IntCompare(
            cond='lt' if step_const > 0 else 'gt',
            args=[start_v, stop_v],
        ))
        ne_blk = graph.graph.new_block('genexpr zip rne')
        ne_blk.loop = cur_b.loop
        ne_blk.preds = [cur_b]
        em_blk = graph.graph.new_block('genexpr zip rem')
        em_blk.loop = cur_b.loop
        em_blk.preds = [cur_b]
        cur_b.term = Branch(cond=has_any, then=ne_blk, orelse=em_blk)

        graph.cur = ne_blk
        if step_const > 0:
            span = graph.emit_at(IntBinary(op='sub', args=[stop_v, start_v], state=call0_state))
            if isinstance(step_v, ConstInt) and step_v.value == 1:
                cnt_ne = span
            else:
                span_m1 = graph.emit_at(IntBinary(op='sub', args=[span, one_v], state=call0_state))
                q_c = graph.emit_at(IntBinary(op='floordiv', args=[span_m1, step_v], state=call0_state))
                cnt_ne = graph.emit_at(IntBinary(op='add', args=[q_c, one_v], state=call0_state))
        else:
            span = graph.emit_at(IntBinary(op='sub', args=[start_v, stop_v], state=call0_state))
            if step_const == -1:
                cnt_ne = span
            else:
                neg_step = graph.emit_at(ConstInt(value=-step_const))
                span_m1 = graph.emit_at(IntBinary(op='sub', args=[span, one_v], state=call0_state))
                q_c = graph.emit_at(IntBinary(op='floordiv', args=[span_m1, neg_step], state=call0_state))
                cnt_ne = graph.emit_at(IntBinary(op='add', args=[q_c, one_v], state=call0_state))

        join_blk = graph.graph.new_block('genexpr zip rjoin')
        join_blk.loop = cur_b.loop
        join_blk.preds = [ne_blk, em_blk]
        ne_blk.term = Jump(target=join_blk)
        em_blk.term = Jump(target=join_blk)
        cnt_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.INT)))
        cnt_phi.incoming.extend((cnt_ne, zero_v))
        join_blk.phis.append(cnt_phi)
        graph.cur = join_blk
        return cnt_phi

    def _emit_zip_stage(
            self,
            stage: StageSpec,
            zip_info: tuple[Value, list[tuple[Value, Value, int, Value] | None]],
            cur_blk: Block,
            cur_acc: Value | None,
            cur_has: Value | None,
            cur_comp: Value | None,
            caller: State,
            sum_rep: Rep,
    ) -> tuple[Block | None, Value | None, Value | None, Value | None]:
        graph = self._graph
        base_loop_state = check.not_none(self._base_loop_state)
        tracks_has = self._consumer.tracks_has(sum_rep)
        tracks_comp = self._consumer.tracks_comp(sum_rep)
        total_cnt, child_bounds = zip_info
        if any(cs.kind == 'empty' for cs in stage.zip_stages):
            return cur_blk, cur_acc, cur_has, cur_comp

        self._loop_state = base_loop_state
        self._active_d_own = None

        zero_v = graph.emit_at(ConstInt(value=0), block=cur_blk)
        one_v = graph.emit_at(ConstInt(value=1), block=cur_blk)

        hdr = graph.graph.new_block('genexpr zip hdr')
        hdr.loop = True
        hdr.preds = [cur_blk]
        cur_blk.term = Jump(target=hdr)

        idx_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.INT)))
        idx_phi.incoming.append(zero_v)
        hdr.phis.append(idx_phi)

        # For any range child whose start != 0 or step != 1, thread its current value in a loop-carried Phi.
        range_phis: list[tuple[int, Phi, Value]] = []
        child_elem_src: list[Value | None] = []
        for ci, (cs, cb) in enumerate(zip(stage.zip_stages, child_bounds, strict=True)):
            if cs.kind in ('range_call', 'range_obj'):
                c_start, _, _, c_step = check.not_none(cb)
                if (
                    isinstance(c_start, ConstInt) and
                    c_start.value == 0 and
                    isinstance(c_step, ConstInt) and
                    c_step.value == 1
                ):
                    child_elem_src.append(idx_phi)
                else:
                    r_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.INT)))
                    r_phi.incoming.append(c_start)
                    hdr.phis.append(r_phi)
                    range_phis.append((ci, r_phi, c_step))
                    child_elem_src.append(r_phi)
            else:
                child_elem_src.append(None)

        acc_phi_i: Phi | None = None
        has_phi_i: Phi | None = None
        comp_phi_i: Phi | None = None
        if self._reducer in (sum, min, max):
            acc_phi_i = ta.cast(Phi, graph.graph.add(Phi(rep=sum_rep)))
            acc_phi_i.incoming.append(check.not_none(cur_acc))
            hdr.phis.append(acc_phi_i)
            if tracks_has:
                has_phi_i = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
                has_phi_i.incoming.append(check.not_none(cur_has))
                hdr.phis.append(has_phi_i)
            if tracks_comp:
                comp_phi_i = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.FLOAT)))
                comp_phi_i.incoming.append(check.not_none(cur_comp))
                hdr.phis.append(comp_phi_i)

        body_entry = graph.graph.new_block('genexpr zip body')
        body_entry.loop = True
        body_entry.preds = [hdr]
        exhausted_blk = graph.graph.new_block('genexpr zip done')
        exhausted_blk.loop = cur_blk.loop
        exhausted_blk.preds = [hdr]

        cond_v = graph.emit_at(IntCompare(cond='lt', args=[idx_phi, total_cnt]), block=hdr)
        hdr.term = Branch(cond=cond_v, then=body_entry, orelse=exhausted_blk)

        graph.cur = body_entry
        elem_vals: list[Value] = []
        owned_items: list[Value] = []
        for cs, pre_v in zip(stage.zip_stages, child_elem_src, strict=True):
            if pre_v is not None:
                elem_vals.append(pre_v)
            else:
                seq_k = check.not_none(cs.seq_cls)
                item_state = state_with_drops(base_loop_state, owned_items)
                item_v = graph.emit_at(Item(kind=seq_k, args=[cs.src_val, idx_phi], state=item_state))
                elem_vals.append(item_v)
                owned_items.append(item_v)

        vt_val = graph.emit_at(VirtualTuple(args=elem_vals))

        self._cur_acc = acc_phi_i
        self._cur_has = has_phi_i
        self._cur_comp = comp_phi_i
        ctx_i = Inline(
            base_loop_state,
            0,
            1,
            func=None,
            local_cells=self._cells,
            in_loop=True,
            resumed=None,
            window=4,
            deferred=list(owned_items),
        )
        inner_i = State(
            [Entry(vt_val, owned=False)],
            [UNBOUND] * self._gen_code.co_nlocals,
            dict(caller.ints),
            dict(caller.floats),
            dict(caller.types),
        )
        self._frames.state = inner_i
        self._walk_body(sum_rep, inner_i, ctx_i, body_entry, in_loop=True)

        if self._latch_in:
            latch = graph.graph.new_block('genexpr zip latch')
            latch.loop = True
            acc_li, has_li, comp_li = self._consumer.join_latch(
                sum_rep,
                latch,
                self._latch_in,
                tracks_has=tracks_has,
                tracks_comp=tracks_comp,
            )
            if acc_phi_i is not None:
                acc_phi_i.incoming.append(check.not_none(acc_li))
            if has_phi_i is not None:
                has_phi_i.incoming.append(check.not_none(has_li))
            if comp_phi_i is not None:
                comp_phi_i.incoming.append(check.not_none(comp_li))
            graph.cur, self._scopes.inline = latch, None
            idx_next = graph.emit_at(IntBinary(op='add', args=[idx_phi, one_v], state=base_loop_state))
            for _, r_phi, c_step in range_phis:
                r_next = graph.emit_at(IntBinary(op='add', args=[r_phi, c_step], state=base_loop_state))
                r_phi.incoming.append(r_next)
            graph.emit_at(BackEdge(instr=self._first_ins, state=base_loop_state, deopt_on_pending=True))
            idx_phi.incoming.append(idx_next)
            hdr.preds.append(latch)
            latch.term = Jump(target=hdr)
        else:
            hdr.loop = cur_blk.loop

        return exhausted_blk, acc_phi_i, has_phi_i, comp_phi_i

    def _emit_stage(
            self,
            stage: StageSpec,
            bounds: ta.Any,
            cur_blk: Block,
            cur_acc: Value | None,
            cur_has: Value | None,
            cur_comp: Value | None,
            caller: State,
            sum_rep: Rep,
    ) -> tuple[Block | None, Value | None, Value | None, Value | None]:
        graph = self._graph
        base_loop_state = check.not_none(self._base_loop_state)
        tracks_has = self._consumer.tracks_has(sum_rep)
        tracks_comp = self._consumer.tracks_comp(sum_rep)

        if stage.kind == 'empty':
            return cur_blk, cur_acc, cur_has, cur_comp

        if stage.kind == 'zip':
            return self._emit_zip_stage(
                stage,
                check.not_none(bounds),
                cur_blk,
                cur_acc,
                cur_has,
                cur_comp,
                caller,
                sum_rep,
            )

        if stage.kind == 'static_tuple':
            in_loop = cur_blk.loop
            blk_now: Block | None = cur_blk
            acc_now, has_now, comp_now = cur_acc, cur_has, cur_comp
            self._loop_state = base_loop_state
            self._active_d_own = None
            for elem_v in stage.elems:
                if blk_now is None:
                    break
                self._cur_acc = acc_now
                self._cur_has = has_now
                self._cur_comp = comp_now
                ctx_u = Inline(
                    base_loop_state,
                    0,
                    1,
                    func=None,
                    local_cells=self._cells,
                    in_loop=in_loop,
                    resumed=None,
                    window=4,
                )
                inner_u = State(
                    [Entry(elem_v, owned=False)],
                    [UNBOUND] * self._gen_code.co_nlocals,
                    dict(caller.ints),
                    dict(caller.floats),
                    dict(caller.types),
                )
                self._frames.state = inner_u
                self._walk_body(sum_rep, inner_u, ctx_u, blk_now, in_loop=in_loop)
                if not self._latch_in:
                    return None, None, None, None
                if len(self._latch_in) == 1:
                    blk_now, acc_now, has_now, comp_now = self._latch_in[0]
                else:
                    next_u = graph.graph.new_block('genexpr step')
                    next_u.loop = in_loop
                    acc_now, has_now, comp_now = self._consumer.join_latch(
                        sum_rep,
                        next_u,
                        self._latch_in,
                        tracks_has=tracks_has,
                        tracks_comp=tracks_comp,
                    )
                    blk_now = next_u
            return blk_now, acc_now, has_now, comp_now

        if stage.kind == 'dict_iter':
            seq_cls = check.not_none(stage.seq_cls)
            graph.cur = cur_blk
            d_len = graph.emit_at(Length(kind=seq_cls, args=[stage.src_val], state=base_loop_state), block=cur_blk)
            z_d = graph.emit_at(ConstInt(value=0), block=cur_blk)
            non_empty = graph.emit_at(IntCompare(cond='ne', args=[d_len, z_d]), block=cur_blk)

            pre_dict = graph.graph.new_block('genexpr dict pre')
            pre_dict.loop = cur_blk.loop
            pre_dict.preds = [cur_blk]
            skip_empty = graph.graph.new_block('genexpr dict empty')
            skip_empty.loop = cur_blk.loop
            skip_empty.preds = [cur_blk]
            cur_blk.term = Branch(cond=non_empty, then=pre_dict, orelse=skip_empty)

            d_own = graph.emit_at(Dup(args=[stage.src_val], type=seq_cls), block=pre_dict)
            vdi = graph.emit_at(
                VirtualDictIter(mode=stage.dict_mode, frozen=stage.dict_frozen, args=[d_own]),
                block=pre_dict,
            )
            stage_loop_state = state_with_drops(base_loop_state, (d_own,))
            self._loop_state = stage_loop_state
            self._active_d_own = d_own

            hdr = graph.graph.new_block('genexpr dict hdr')
            hdr.loop = True
            hdr.preds = [pre_dict]
            pre_dict.term = Jump(target=hdr)

            acc_phi: Phi | None = None
            has_phi: Phi | None = None
            comp_phi: Phi | None = None
            if self._reducer in (sum, min, max):
                acc_phi = ta.cast(Phi, graph.graph.add(Phi(rep=sum_rep)))
                acc_phi.incoming.append(check.not_none(cur_acc))
                hdr.phis.append(acc_phi)
                if tracks_has:
                    has_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
                    has_phi.incoming.append(check.not_none(cur_has))
                    hdr.phis.append(has_phi)
                if tracks_comp:
                    comp_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.FLOAT)))
                    comp_phi.incoming.append(check.not_none(cur_comp))
                    hdr.phis.append(comp_phi)

            body_entry = graph.graph.new_block('genexpr dict body')
            body_entry.loop = True
            body_entry.preds = [hdr]
            dict_ex = graph.graph.new_block('genexpr dict done')
            dict_ex.loop = cur_blk.loop
            dict_ex.preds = [hdr]
            hdr.term = ForIter(
                instr=self._first_ins,
                state=stage_loop_state,
                exhausted=dict_ex,
                body=body_entry,
                exhausted_at=self._first_ins,
                body_at=self._first_ins,
                kind=None,
                viter=vdi,
            )

            item_v = graph.emit_at(DictIterVal(), block=body_entry)
            self._cur_acc = acc_phi
            self._cur_has = has_phi
            self._cur_comp = comp_phi
            ctx_d = Inline(
                stage_loop_state,
                0,
                1,
                func=None,
                local_cells=self._cells,
                in_loop=True,
                resumed=None,
                window=4,
            )
            inner_d = State(
                [Entry(item_v, owned=True)],
                [UNBOUND] * self._gen_code.co_nlocals,
                dict(caller.ints),
                dict(caller.floats),
                dict(caller.types),
            )
            self._frames.state = inner_d
            self._walk_body(sum_rep, inner_d, ctx_d, body_entry, in_loop=True)

            if self._latch_in:
                latch_d = graph.graph.new_block('genexpr dict latch')
                latch_d.loop = True
                acc_l, has_l, comp_l = self._consumer.join_latch(
                    sum_rep,
                    latch_d,
                    self._latch_in,
                    tracks_has=tracks_has,
                    tracks_comp=tracks_comp,
                )
                if acc_phi is not None:
                    acc_phi.incoming.append(check.not_none(acc_l))
                if has_phi is not None:
                    has_phi.incoming.append(check.not_none(has_l))
                if comp_phi is not None:
                    comp_phi.incoming.append(check.not_none(comp_l))
                graph.cur, self._scopes.inline = latch_d, None
                graph.emit_at(BackEdge(instr=self._first_ins, state=stage_loop_state, deopt_on_pending=True))
                hdr.preds.append(latch_d)
                latch_d.term = Jump(target=hdr)
            else:
                hdr.loop = cur_blk.loop

            graph.emit_at(Close(args=[d_own]), block=dict_ex)
            self._active_d_own = None
            self._loop_state = base_loop_state

            stage_done = graph.graph.new_block('genexpr dict join')
            stage_done.loop = cur_blk.loop
            stage_done.preds = [skip_empty, dict_ex]
            skip_empty.term = Jump(target=stage_done)
            dict_ex.term = Jump(target=stage_done)

            done_acc: Value | None = None
            done_has: Value | None = None
            done_comp: Value | None = None
            if acc_phi is not None:
                done_acc_phi = ta.cast(Phi, graph.graph.add(Phi(rep=sum_rep)))
                done_acc_phi.incoming.extend((check.not_none(cur_acc), acc_phi))
                stage_done.phis.append(done_acc_phi)
                done_acc = done_acc_phi
            if has_phi is not None:
                done_has_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
                done_has_phi.incoming.extend((check.not_none(cur_has), has_phi))
                stage_done.phis.append(done_has_phi)
                done_has = done_has_phi
            if comp_phi is not None:
                done_comp_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.FLOAT)))
                done_comp_phi.incoming.extend((check.not_none(cur_comp), comp_phi))
                stage_done.phis.append(done_comp_phi)
                done_comp = done_comp_phi
            return stage_done, done_acc, done_has, done_comp

        # Indexed loop: 'range_call' | 'range_obj' | 'seq'
        start_v, stop_v, step_const, step_v = check.not_none(bounds)
        self._loop_state = base_loop_state
        self._active_d_own = None

        hdr = graph.graph.new_block('genexpr hdr')
        hdr.loop = True
        hdr.preds = [cur_blk]
        cur_blk.term = Jump(target=hdr)

        idx_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.INT)))
        idx_phi.incoming.append(start_v)
        hdr.phis.append(idx_phi)

        acc_phi_i: Phi | None = None
        has_phi_i: Phi | None = None
        comp_phi_i: Phi | None = None
        if self._reducer in (sum, min, max):
            acc_phi_i = ta.cast(Phi, graph.graph.add(Phi(rep=sum_rep)))
            acc_phi_i.incoming.append(check.not_none(cur_acc))
            hdr.phis.append(acc_phi_i)
            if tracks_has:
                has_phi_i = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
                has_phi_i.incoming.append(check.not_none(cur_has))
                hdr.phis.append(has_phi_i)
            if tracks_comp:
                comp_phi_i = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.FLOAT)))
                comp_phi_i.incoming.append(check.not_none(cur_comp))
                hdr.phis.append(comp_phi_i)

        body_entry = graph.graph.new_block('genexpr body')
        body_entry.loop = True
        body_entry.preds = [hdr]
        exhausted_blk = graph.graph.new_block('genexpr done')
        exhausted_blk.loop = cur_blk.loop
        exhausted_blk.preds = [hdr]

        cmp_cond = 'lt' if step_const > 0 else 'gt'
        cond_v = graph.emit_at(IntCompare(cond=cmp_cond, args=[idx_phi, stop_v]), block=hdr)
        hdr.term = Branch(cond=cond_v, then=body_entry, orelse=exhausted_blk)

        graph.cur = body_entry
        if stage.kind in ('range_call', 'range_obj'):
            elem_entry = Entry(idx_phi)
        else:
            seq_k = check.not_none(stage.seq_cls)
            item_v = graph.emit_at(Item(
                kind=seq_k, args=[stage.src_val, idx_phi], state=base_loop_state,
            ))
            elem_entry = Entry(item_v, owned=True)

        self._cur_acc = acc_phi_i
        self._cur_has = has_phi_i
        self._cur_comp = comp_phi_i
        ctx_i = Inline(
            base_loop_state,
            0,
            1,
            func=None,
            local_cells=self._cells,
            in_loop=True,
            resumed=None,
            window=4,
        )
        inner_i = State(
            [elem_entry],
            [UNBOUND] * self._gen_code.co_nlocals,
            dict(caller.ints),
            dict(caller.floats),
            dict(caller.types),
        )
        self._frames.state = inner_i
        self._walk_body(sum_rep, inner_i, ctx_i, body_entry, in_loop=True)

        if self._latch_in:
            latch = graph.graph.new_block('genexpr latch')
            latch.loop = True
            acc_li, has_li, comp_li = self._consumer.join_latch(
                sum_rep,
                latch,
                self._latch_in,
                tracks_has=tracks_has,
                tracks_comp=tracks_comp,
            )
            if acc_phi_i is not None:
                acc_phi_i.incoming.append(check.not_none(acc_li))
            if has_phi_i is not None:
                has_phi_i.incoming.append(check.not_none(has_li))
            if comp_phi_i is not None:
                comp_phi_i.incoming.append(check.not_none(comp_li))
            graph.cur, self._scopes.inline = latch, None
            idx_next = graph.emit_at(IntBinary(op='add', args=[idx_phi, step_v], state=base_loop_state))
            graph.emit_at(BackEdge(instr=self._first_ins, state=base_loop_state, deopt_on_pending=True))
            idx_phi.incoming.append(idx_next)
            hdr.preds.append(latch)
            latch.term = Jump(target=hdr)
        else:
            hdr.loop = cur_blk.loop

        return exhausted_blk, acc_phi_i, has_phi_i, comp_phi_i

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
        saved_state = frames.state
        saved_taken = set(scopes.taken)
        caller = saved_state.copy()
        frames.state = caller
        self._consumer.reset(mark.start)
        self._active_d_own = None
        try:
            call0_state = frames.frame_state(self._first_ins)
            self._call0_state = call0_state

            # Emit upfront type guards and indexed-stage bounds at `call0_state` (before evaluating any
            # 2-arg `next` default expression, preserving exact Python `iter(src)`-before-`default` order).
            stage_bounds: list[ta.Any] = []
            for stg in self._plan.stages:
                if stg.kind == 'zip':
                    child_bounds: list[tuple[Value, Value, int, Value] | None] = []
                    total_cnt: Value | None = None
                    for cs in stg.zip_stages:
                        if cs.need_guard_ver:
                            frames.guard_type(cs.src_val, check.not_none(cs.seq_cls), cs.need_guard_ver, call0_state)
                        cb = (
                            self._emit_stage_bounds(cs, call0_state)
                            if cs.kind in ('range_call', 'range_obj', 'seq') else
                            None
                        )
                        child_bounds.append(cb)
                        cnt_c = self._emit_zip_count(cs, cb, call0_state)
                        total_cnt = (
                            cnt_c
                            if total_cnt is None else
                            graph.emit_at(IntBinary(op='min', args=[total_cnt, cnt_c], state=call0_state))
                        )
                    stage_bounds.append((check.not_none(total_cnt), child_bounds))
                    continue

                if stg.need_guard_ver:
                    frames.guard_type(stg.src_val, check.not_none(stg.seq_cls), stg.need_guard_ver, call0_state)
                if stg.kind in ('range_call', 'range_obj', 'seq'):
                    stage_bounds.append(self._emit_stage_bounds(stg, call0_state))
                else:
                    stage_bounds.append(None)

            extra_drops: list[Value] = []
            if self._default_instrs:
                def_entry = self._lift_default_instrs(call0_state)
                self._consumer.set_default(def_entry, extra_drops)

            self._consumer.init_container(extra_drops)

            base_loop_state = state_with_drops(call0_state, extra_drops)
            self._base_loop_state = base_loop_state
            self._loop_state = base_loop_state

            cur_acc, cur_has, cur_comp = self._consumer.init_accumulators(sum_rep)

            profile = policy.profiles(self._gen_code) if policy.profiles is not None else None
            has_body_prof = profile is not None and any(
                (seen_ot := profile.read(OperandTypes, ins.offset)) is not None and
                bool(seen_ot) and
                all(s.types > 0 for s in seen_ot)
                for bb in self._plan.body_order
                for ins in bb.instrs
            )
            if not has_body_prof and (gen_hints := take_hints(self._gen_code)):
                profile = InterpreterHints(gen_hints)

            cur_blk: Block | None = graph.cur
            dummy_ctx = Inline(
                base_loop_state,
                0,
                1,
                func=None,
                local_cells=self._cells,
                in_loop=True,
                resumed=None,
                window=4,
            )
            with scopes.enter_callee(
                code=self._gen_code,
                decoded=self._plan.decoded,
                inline=dummy_ctx,
                profile=profile,
                call_plans=NO_CALL_PLANS,
            ):
                for stg, bnd in zip(self._plan.stages, stage_bounds, strict=True):
                    if cur_blk is None:
                        break
                    cur_blk, cur_acc, cur_has, cur_comp = self._emit_stage(
                        stg, bnd, cur_blk, cur_acc, cur_has, cur_comp, caller, sum_rep,
                    )

                done_blk, res_val = self._consumer.finalize_result(
                    call0_state,
                    base_loop_state,
                    sum_rep,
                    cur_blk,
                    cur_acc,
                    cur_has,
                    cur_comp,
                )
        except RetryFloatError:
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
            if done_blk is not None:
                self._finish_branch_target(caller, done_blk, ex_lbl_t)
            if (short_blk := self._consumer.merge_short_block()) is not None:
                self._finish_branch_target(caller, short_blk, short_lbl_t)
            return True

        done_b = check.not_none(done_blk)
        res_v = check.not_none(res_val)

        if self._container_ex_lbl is not None:
            after_c = caller.copy()
            ops_win = after_c.stack[len(after_c.stack) - self._window:]
            del after_c.stack[len(after_c.stack) - self._window:]
            graph.cur, frames.state = done_b, after_c
            after_c.stack.append(Entry(res_v, owned=True))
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
        is_owned = (
            self._reducer is tuple or
            self._reducer is list or
            self._reducer is set or
            self._reducer is next
        )
        after.stack.append(Entry(res_v, owned=is_owned))
        graph.cur, frames.state = done_b, after
        self._effects.release(self._release_ins, [e.value for e in operands if e.owned and e.value.rep is Rep.REF])
        return True
