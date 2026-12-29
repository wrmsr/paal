"""
Generator-expression fusion for `sum`, `any`, `all`, `min`, `max`, `tuple`, `list`, `set`, and 1-arg / 2-arg `next`
over `range`, `list`, `tuple`, `VirtualTuple`, small `BuildTuple`, `VirtualEmptyDict`, `dict`/`frozendict` (direct,
`.keys()`, `.values()`), and multi-stage `itertools.chain(...)` sources.
"""
import itertools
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
from ...ir.graphs import ForIter
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.ops import BackEdge
from ...ir.ops import BoolNot
from ...ir.ops import BoolOf
from ...ir.ops import BoxBool
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import BuildEmptySet
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import Call
from ...ir.ops import CallC
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import DictItem
from ...ir.ops import DictIterVal
from ...ir.ops import Dup
from ...ir.ops import FloatAbs
from ...ir.ops import FloatBinary
from ...ir.ops import FloatCompare
from ...ir.ops import GuardCell
from ...ir.ops import GuardCFunction
from ...ir.ops import GuardClassVersion
from ...ir.ops import GuardEmptyDict
from ...ir.ops import GuardFunction
from ...ir.ops import GuardGlobal
from ...ir.ops import GuardIs
from ...ir.ops import GuardNoDict
from ...ir.ops import GuardType
from ...ir.ops import GuardUnshadowed
from ...ir.ops import GuardVersionSet
from ...ir.ops import IntBinary
from ...ir.ops import IntCompare
from ...ir.ops import IntToFloat
from ...ir.ops import IsNone
from ...ir.ops import IsSame
from ...ir.ops import IsTrue
from ...ir.ops import IsTypeVersion
from ...ir.ops import Item
from ...ir.ops import Length
from ...ir.ops import ListAppend
from ...ir.ops import ListToTuple
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadMember
from ...ir.ops import LoadTupleItem
from ...ir.ops import Null
from ...ir.ops import Release
from ...ir.ops import SetAdd
from ...ir.ops import Truth
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualDictIter
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ...profiling.hints import InterpreterHints
from ...profiling.hints import take as take_hints
from ...profiling.kinds.callees import Callees
from ..capabilities.cfgstate import CfgState
from ..capabilities.coercer import ValueCoercer
from ..capabilities.constants import _VIRTUAL_STACK_OPS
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
_FUSED_REDUCERS: tuple[object, ...] = (sum, any, all, tuple, set, min, max, next)
_SET_PURE_STATIC: frozenset[type] = frozenset((int, str, bytes, bool, type(None), tuple))
_STATIC_TUPLE_MAX: int = 4
_STATIC_UNROLL_INSTR_BUDGET: int = 48
_CHAIN_MAX_ARGS: int = 4
_DICT_VIEW_METHODS: dict[object, tuple[type, int]] = {
    dict.keys: (dict, 0),
    dict.values: (dict, 1),
    frozendict.keys: (frozendict, 0),
    frozendict.values: (frozendict, 1),
}

# Pure, side-effect-free ops allowed inside 2-arg `next(<genexpr>, default)`'s default expression.
# Every owned `Rep.REF` produced by these ops is either a `NO_FINALIZER` primitive (`int`/`float`/`bool`)
# or a reference loaded from an object still alive in the caller's frame (refcount >= 2), so closing it
# on the short-circuit path cannot trigger `__del__` finalizers.
_PURE_DEFAULT_OPS: frozenset[type] = frozenset((
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    LoadLocal,
    LoadField,
    LoadMember,
    LoadTupleItem,
    Item,
    DictItem,
    Length,
    GuardType,
    GuardGlobal,
    GuardIs,
    GuardUnshadowed,
    GuardNoDict,
    GuardCell,
    GuardClassVersion,
    GuardVersionSet,
    GuardEmptyDict,
    GuardCFunction,
    GuardFunction,
    UnboxInt,
    UnboxFloat,
    BoxInt,
    BoxFloat,
    BoxBool,
    IntToFloat,
    IntBinary,
    IntCompare,
    FloatBinary,
    FloatCompare,
    IsNone,
    IsTrue,
    IsSame,
    BoolNot,
    Truth,
    IsTypeVersion,
    Dup,
    Close,
))

_BORROWED_DEFAULT_OPS: frozenset[type] = frozenset((
    Const,
    Null,
    LoadLocal,
    BoxBool,
))


def _state_with_drops(st: FrameState, extra: ta.Sequence[Value]) -> FrameState:
    if not extra:
        return st
    return FrameState(st.instr, st.stack, st.pending, st.live, (*st.drops, *extra), st.callee)


@dc.dataclass(slots=True)
class _StageSpec:
    kind: str  # 'range_call' | 'range_obj' | 'seq' | 'static_tuple' | 'empty' | 'dict_iter'
    src_val: Value
    seq_cls: type | None = None
    need_guard_ver: int = 0
    elems: tuple[Value, ...] = ()
    dict_mode: int = 0  # 0 = keys, 1 = values
    dict_frozen: bool = False


@dc.dataclass(slots=True)
class _GenexprPlan:
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    for_lbl: str
    body_lbl: str
    body_order: list[DecodedBlock] = dc.field() | dc.field_options(repr_fn='short')
    stages: tuple[_StageSpec, ...]


def _detect_stage_spec(
        policy: CompilePolicy,
        frames: FrameStateModel,
        gen_code: types.CodeType,
        get_iter_ins: DecodedInstr,
        src_val: Value,
        *,
        body_instr_count: int,
        view_spec: tuple[type, int] | None = None,
        from_chain: bool = False,
        chain_seen_cls: type | None = None,
) -> _StageSpec | None:
    if view_spec is not None:
        view_cls, view_mode = view_spec
        if isinstance(src_val, VirtualEmptyDict):
            return _StageSpec(kind='empty', src_val=src_val)
        if src_val.rep is not Rep.REF or type(src_val) in _VIRTUAL_STACK_OPS:
            return None
        kt_v = frames.known_type(src_val)
        if kt_v is view_cls:
            return _StageSpec(
                kind='dict_iter',
                src_val=src_val,
                seq_cls=view_cls,
                dict_mode=view_mode,
                dict_frozen=(view_cls is frozendict),
            )
        return None

    if isinstance(src_val, VirtualEmptyDict):
        return _StageSpec(kind='empty', src_val=src_val)

    if isinstance(src_val, VirtualTuple):
        n_el = len(src_val.args)
        if n_el == 0:
            return _StageSpec(kind='empty', src_val=src_val)
        if (
            n_el <= _STATIC_TUPLE_MAX and
            n_el * body_instr_count <= _STATIC_UNROLL_INSTR_BUDGET and
            all(a.rep is Rep.REF and type(a) not in _VIRTUAL_STACK_OPS for a in src_val.args)
        ):
            return _StageSpec(kind='static_tuple', src_val=src_val, elems=tuple(src_val.args))
        return None

    if src_val.rep is not Rep.REF or type(src_val) in _VIRTUAL_STACK_OPS:
        return None

    if isinstance(src_val, BuildTuple):
        n_bt = len(src_val.args)
        if n_bt == 0:
            return _StageSpec(kind='empty', src_val=src_val)
        if (
            n_bt <= _STATIC_TUPLE_MAX and
            n_bt * body_instr_count <= _STATIC_UNROLL_INSTR_BUDGET and
            all(a.rep is Rep.REF and type(a) not in _VIRTUAL_STACK_OPS for a in src_val.args)
        ):
            return _StageSpec(kind='static_tuple', src_val=src_val, elems=tuple(src_val.args))
        return _StageSpec(kind='seq', src_val=src_val, seq_cls=tuple)

    if isinstance(src_val, Const) and type(src_val.obj) is tuple and len(src_val.obj) == 0:
        return _StageSpec(kind='empty', src_val=src_val)

    if (
        isinstance(src_val, Call) and
        len(src_val.args) in (3, 4, 5) and
        isinstance(src_val.args[0], Const) and
        src_val.args[0].obj is range and
        isinstance(src_val.args[1], Null)
    ):
        return _StageSpec(kind='range_call', src_val=src_val)

    if (
        isinstance(src_val, CallC) and
        len(src_val.args) == 2 and
        isinstance(src_val.args[0], Const) and
        (vm := _DICT_VIEW_METHODS.get(src_val.args[0].obj)) is not None
    ):
        d_val = src_val.args[1]
        view_cls_c, view_mode_c = vm
        if frames.known_type(d_val) is view_cls_c:
            return _StageSpec(
                kind='dict_iter',
                src_val=d_val,
                seq_cls=view_cls_c,
                dict_mode=view_mode_c,
                dict_frozen=(view_cls_c is frozendict),
            )

    allowed: tuple[type, ...] = (
        (list, tuple, range, dict, frozendict)
        if _RANGE_OFFSETS is not None else
        (list, tuple, dict, frozendict)
    )

    def _from_cls(cls: type, ver: int) -> _StageSpec:
        if cls is range:
            return _StageSpec(kind='range_obj', src_val=src_val, seq_cls=range, need_guard_ver=ver)
        if cls in (dict, frozendict):
            return _StageSpec(
                kind='dict_iter',
                src_val=src_val,
                seq_cls=cls,
                need_guard_ver=ver,
                dict_mode=0,
                dict_frozen=(cls is frozendict),
            )
        return _StageSpec(kind='seq', src_val=src_val, seq_cls=cls, need_guard_ver=ver)

    kt = frames.known_type(src_val)
    if kt in allowed:
        return _from_cls(kt, 0)

    if from_chain:
        if chain_seen_cls is not None and chain_seen_cls in allowed and (ver_c := _rt.type_version(chain_seen_cls)):
            return _from_cls(chain_seen_cls, ver_c)
        return None

    gen_prof = policy.profiles(gen_code) if policy.profiles is not None else None
    seen_it = gen_prof.operand_types(get_iter_ins.offset) if gen_prof is not None else None
    if seen_it and (s0 := seen_it[0]) is not None and s0 in allowed and (ver := _rt.type_version(s0)):
        return _from_cls(s0, ver)
    hint_it = take_hints(gen_code).get(get_iter_ins.offset)
    if hint_it and (h0 := hint_it[0]) is not None and h0 in allowed and (ver := _rt.type_version(h0)):
        return _from_cls(h0, ver)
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
        raw_sources: ta.Sequence[tuple[Value, tuple[type, int] | None, type | None]],
        *,
        from_chain: bool,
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

    body_instr_count = sum(len(b.instrs) for b in body_order)
    stages: list[_StageSpec] = []
    for src_val, view_spec, chain_seen_cls in raw_sources:
        spec = _detect_stage_spec(
            policy,
            frames,
            gen_code,
            ent_tail[1],
            src_val,
            body_instr_count=body_instr_count,
            view_spec=view_spec,
            from_chain=from_chain,
            chain_seen_cls=chain_seen_cls,
        )
        if spec is None:
            return None
        stages.append(spec)

    if not stages:
        return None

    return _GenexprPlan(
        decoded=decoded,
        for_lbl=for_lbl,
        body_lbl=body_lbl,
        body_order=body_order,
        stages=tuple(stages),
    )


##


class _GenexprFuser:
    """Short-lived collaborator that lowers one validated `<genexpr>` into an unboxed multi-stage loop."""

    __slots__ = (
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
        '_container',
        '_container_ex_lbl',
        '_cur_acc',
        '_cur_comp',
        '_cur_has',
        '_default_entry',
        '_default_instrs',
        '_default_owned_ref',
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
        '_short_in',
        '_short_vals',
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
        self._start_blk = graph.cur
        self._call0_state: FrameState | None = None
        self._base_loop_state: FrameState | None = None
        self._loop_state: FrameState | None = None
        self._active_d_own: Value | None = None
        self._cur_acc: Value | None = None
        self._cur_comp: Value | None = None
        self._cur_has: Value | None = None
        self._container: Value | None = None
        self._default_entry: Entry | None = None
        self._default_owned_ref: Value | None = None
        self._b_preds: dict[str, int] = {}
        self._b_states: dict[str, State] = {}
        self._b_ctxs: dict[str, Inline] = {}
        self._b_joins: dict[str, BodyJoin] = {}
        self._b_hir: dict[str, Block] = {}
        self._latch_in: list[tuple[Block, Value | None, Value | None, Value | None]] = []
        self._short_in: list[tuple[Block, bool]] = []
        self._short_vals: list[tuple[Block, Value]] = []

    def _tracks_has(self, sum_rep: Rep) -> bool:
        return self._reducer in (min, max) or (self._reducer is sum and sum_rep is Rep.FLOAT)

    def _tracks_comp(self, sum_rep: Rep) -> bool:
        return self._reducer is sum and sum_rep is Rep.FLOAT

    def _emit_stage_bounds(
            self,
            stage: _StageSpec,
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
            offs = check.not_none(_RANGE_OFFSETS)
            start_obj = graph.emit_at(LoadField(
                offset=offs[0], valid_offset=0, attr='start', args=[stage.src_val], state=call0_state,
            ))
            start_v = graph.emit_at(UnboxInt(args=[start_obj], state=_state_with_drops(call0_state, (start_obj,))))
            graph.emit_at(Close(args=[start_obj]))
            stop_obj = graph.emit_at(LoadField(
                offset=offs[1], valid_offset=0, attr='stop', args=[stage.src_val], state=call0_state,
            ))
            stop_v = graph.emit_at(UnboxInt(args=[stop_obj], state=_state_with_drops(call0_state, (stop_obj,))))
            graph.emit_at(Close(args=[stop_obj]))
            step_obj = graph.emit_at(LoadField(
                offset=offs[2], valid_offset=0, attr='step', args=[stage.src_val], state=call0_state,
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
                if type(op) not in _PURE_DEFAULT_OPS:
                    raise NotInlinedError(f'next default impure op {op.mnemonic}')
                if op.state is not None:
                    op.state = _state_with_drops(call0_state, live_owned)
                if isinstance(op, Close):
                    if op.args and op.args[0] in live_owned:
                        live_owned.remove(op.args[0])
                elif op.rep is Rep.REF and type(op) not in _BORROWED_DEFAULT_OPS:
                    live_owned.append(op)

        if len(frames.state.stack) != base_depth + 1:
            raise NotInlinedError('next default bad stack delta')
        def_entry = frames.state.stack.pop()
        if type(def_entry.value) in _VIRTUAL_STACK_OPS or def_entry.local is not None:
            raise NotInlinedError('next default virtual/pending value')
        return def_entry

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

    def _release_body_locals(
            self,
            blk_r: Block,
            st_r: State,
            ctx_r: Inline,
            *,
            extra_drop: Value | None = None,
    ) -> None:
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
            if extra_drop is not None and not isinstance(extra_drop, (Const, Null, BoxBool)):
                st_rel = _state_with_drops(st_rel, (extra_drop,))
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
            in_loop: bool = True,
    ) -> Block:
        graph = self._graph
        if dst_lbl == self._plan.for_lbl:
            # Filter skip: release owned locals and jump to latch with unchanged accumulator
            skip_b = graph.graph.new_block('gx_skip')
            skip_b.loop = in_loop
            skip_b.preds = [src_b]
            self._release_body_locals(skip_b, st_e, ctx_e)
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

    def _emit_short_cleanup(self, short_b: Block) -> None:
        graph = self._graph
        if self._active_d_own is not None:
            graph.emit_at(Close(args=[self._active_d_own]), block=short_b)
        if self._default_owned_ref is not None:
            graph.emit_at(Close(args=[self._default_owned_ref]), block=short_b)

    def _handle_yield(self, ctx_cur: Inline, sum_rep: Rep, *, in_loop: bool) -> None:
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

        if self._reducer is next:
            if isinstance(y_entry.value, (VirtualBoundMethod, VirtualFunc)):
                raise NotInlinedError('genexpr next virtual callable')
            if y_entry.value.rep is not Rep.REF:
                y_obj = frames.as_object(y_entry)
                y_val = y_obj.value
                if isinstance(y_val, (Const, Null, BoxBool)):
                    y_val = graph.emit_at(Dup(args=[y_val]))
            elif y_entry.owned:
                y_val = y_entry.value
                if isinstance(y_val, (Const, Null, BoxBool)):
                    y_val = graph.emit_at(Dup(args=[y_val]))
            else:
                stolen_li: int | None = None
                for li in sorted(ctx_cur.owned_locals):
                    if (
                        frames.state.locals[li] is y_entry.value and
                        y_entry.value not in ctx_cur.deferred and
                        sum(1 for li2 in ctx_cur.owned_locals if frames.state.locals[li2] is y_entry.value) == 1
                    ):
                        stolen_li = li
                        break
                if stolen_li is not None:
                    ctx_cur.owned_locals.remove(stolen_li)
                    y_val = y_entry.value
                else:
                    y_val = graph.emit_at(Dup(args=[y_entry.value]))

            self._release_body_locals(hb_now, frames.state, ctx_cur, extra_drop=y_val)
            self._emit_short_cleanup(hb_now)
            self._short_vals.append((hb_now, y_val))
            return

        if self._reducer in (tuple, list):
            if isinstance(y_entry.value, (VirtualBoundMethod, VirtualFunc)):
                raise NotInlinedError('genexpr tuple/list bound method')
            obj_e = frames.as_object(y_entry)
            graph.emit_at(ListAppend(
                args=[check.not_none(self._container), obj_e.value],
                owned=obj_e.owned,
            ))
            self._release_body_locals(hb_now, frames.state, ctx_cur)
            self._latch_in.append((hb_now, None, None, None))
            return

        if self._reducer is set:
            if y_entry.value.rep is Rep.INT:
                graph.emit_at(SetAdd(
                    key_type=int,
                    args=[check.not_none(self._container), y_entry.value],
                    state=y_state,
                ))
            else:
                if isinstance(y_entry.value, (VirtualEmptyDict, VirtualDict, VirtualBoundMethod, VirtualFunc)):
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
            self._latch_in.append((hb_now, None, None, None))
            return

        if self._reducer in (sum, min, max):
            if self._reducer in (min, max):
                kt_m = frames.known_type(y_entry.value)
                if y_entry.value.rep is Rep.REF and kt_m not in (int, float, None):
                    raise NotInlinedError('genexpr minmax non-numeric static')
                if (
                    y_entry.value.rep is Rep.REF and
                    kt_m is None and
                    self._first_ins.offset in self._scopes.despecialized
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
                        op='add', args=[check.not_none(self._cur_acc), yv], state=y_state_after,
                    ))
                    self._release_body_locals(hb_now, frames.state, ctx_cur)
                    self._latch_in.append((hb_now, acc_next, None, None))
                    return
            else:
                if self._reducer is sum and (
                    y_entry.value.rep is Rep.INT or frames.known_type(y_entry.value) is int
                ):
                    raise NotInlinedError('genexpr mixed int/float sum')
                yv = coercer.float_of(y_entry, float, y_state)
                coercer.release_number(y_entry)
                if self._reducer is sum:
                    # Match CPython 3.15 Python/bltinmodule.c:cs_add (Neumaier compensated float summation).
                    hi_p = check.not_none(self._cur_acc)
                    lo_p = check.not_none(self._cur_comp)
                    t_v = graph.emit_at(FloatBinary(op='add', args=[hi_p, yv]), block=hb_now)
                    abs_hi = graph.emit_at(FloatAbs(args=[hi_p]), block=hb_now)
                    abs_yv = graph.emit_at(FloatAbs(args=[yv]), block=hb_now)
                    hi_ge = graph.emit_at(FloatCompare(cond='ge', args=[abs_hi, abs_yv]), block=hb_now)
                    true_s = graph.emit_at(ConstBool(value=True), block=hb_now)
                    self._release_body_locals(hb_now, frames.state, ctx_cur)

                    ge_blk = graph.graph.new_block('gx_cs_ge')
                    ge_blk.loop = in_loop
                    ge_blk.preds = [hb_now]
                    lt_blk = graph.graph.new_block('gx_cs_lt')
                    lt_blk.loop = in_loop
                    lt_blk.preds = [hb_now]
                    hb_now.term = Branch(cond=hi_ge, then=ge_blk, orelse=lt_blk)

                    d_ge = graph.emit_at(FloatBinary(op='sub', args=[hi_p, t_v]), block=ge_blk)
                    e_ge = graph.emit_at(FloatBinary(op='add', args=[d_ge, yv]), block=ge_blk)
                    lo_ge = graph.emit_at(FloatBinary(op='add', args=[lo_p, e_ge]), block=ge_blk)

                    d_lt = graph.emit_at(FloatBinary(op='sub', args=[yv, t_v]), block=lt_blk)
                    e_lt = graph.emit_at(FloatBinary(op='add', args=[d_lt, hi_p]), block=lt_blk)
                    lo_lt = graph.emit_at(FloatBinary(op='add', args=[lo_p, e_lt]), block=lt_blk)

                    self._latch_in.append((ge_blk, t_v, true_s, lo_ge))
                    self._latch_in.append((lt_blk, t_v, true_s, lo_lt))
                    return

            # `min` / `max`: update accumulator when `not cur_has` or `yv < cur_acc` / `yv > cur_acc`.
            self._release_body_locals(hb_now, frames.state, ctx_cur)
            acc_p = check.not_none(self._cur_acc)
            has_p = check.not_none(self._cur_has)
            true_v = graph.emit_at(ConstBool(value=True), block=hb_now)
            cmp_blk = graph.graph.new_block('gx_mm_cmp')
            cmp_blk.loop = in_loop
            cmp_blk.preds = [hb_now]
            take_blk = graph.graph.new_block('gx_mm_take')
            take_blk.loop = in_loop
            keep_blk = graph.graph.new_block('gx_mm_keep')
            keep_blk.loop = in_loop
            hb_now.term = Branch(cond=has_p, then=cmp_blk, orelse=take_blk)
            cmp_op = 'lt' if self._reducer is min else 'gt'
            if sum_rep is Rep.INT:
                better: Value = graph.emit_at(IntCompare(cond=cmp_op, args=[yv, acc_p]), block=cmp_blk)
            else:
                better = graph.emit_at(FloatCompare(cond=cmp_op, args=[yv, acc_p]), block=cmp_blk)
            cmp_blk.term = Branch(cond=better, then=take_blk, orelse=keep_blk)
            take_blk.preds = [hb_now, cmp_blk]
            keep_blk.preds = [cmp_blk]
            self._latch_in.append((take_blk, yv, true_v, None))
            self._latch_in.append((keep_blk, acc_p, true_v, None))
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
        self._emit_short_cleanup(short_b)
        cont_b = graph.graph.new_block('gx_cont')
        cont_b.loop = in_loop
        cont_b.preds = [hb_now]
        if self._reducer is any:
            hb_now.term = Branch(cond=bcond, then=short_b, orelse=cont_b)
            self._short_in.append((short_b, True))
        else:
            hb_now.term = Branch(cond=bcond, then=cont_b, orelse=short_b)
            self._short_in.append((short_b, False))

        self._latch_in.append((cont_b, None, None, None))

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
                self._handle_yield(ctx_cur, sum_rep, in_loop=in_loop)

    def _join_latch(
            self,
            sum_rep: Rep,
            target_blk: Block,
            *,
            tracks_has: bool,
            tracks_comp: bool,
    ) -> tuple[Value | None, Value | None, Value | None]:
        graph = self._graph
        target_blk.preds = [b_l for b_l, _, _, _ in self._latch_in]
        for b_l, _, _, _ in self._latch_in:
            b_l.term = Jump(target=target_blk)

        acc_out: Value | None = None
        has_out: Value | None = None
        comp_out: Value | None = None
        if self._reducer in (sum, min, max):
            if len(self._latch_in) == 1:
                acc_out = check.not_none(self._latch_in[0][1])
            else:
                acc_lphi = ta.cast(Phi, graph.graph.add(Phi(rep=sum_rep)))
                acc_lphi.incoming.extend(check.not_none(v_a) for _, v_a, _, _ in self._latch_in)
                target_blk.phis.append(acc_lphi)
                acc_out = acc_lphi
            if tracks_has:
                if len(self._latch_in) == 1:
                    has_out = check.not_none(self._latch_in[0][2])
                else:
                    has_lphi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
                    has_lphi.incoming.extend(check.not_none(v_h) for _, _, v_h, _ in self._latch_in)
                    target_blk.phis.append(has_lphi)
                    has_out = has_lphi
            if tracks_comp:
                if len(self._latch_in) == 1:
                    comp_out = check.not_none(self._latch_in[0][3])
                else:
                    comp_lphi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.FLOAT)))
                    comp_lphi.incoming.extend(check.not_none(v_c) for _, _, _, v_c in self._latch_in)
                    target_blk.phis.append(comp_lphi)
                    comp_out = comp_lphi
        return acc_out, has_out, comp_out

    def _emit_stage(
            self,
            stage: _StageSpec,
            bounds: tuple[Value, Value, int, Value] | None,
            cur_blk: Block,
            cur_acc: Value | None,
            cur_has: Value | None,
            cur_comp: Value | None,
            caller: State,
            sum_rep: Rep,
    ) -> tuple[Block | None, Value | None, Value | None, Value | None]:
        graph = self._graph
        base_loop_state = check.not_none(self._base_loop_state)
        tracks_has = self._tracks_has(sum_rep)
        tracks_comp = self._tracks_comp(sum_rep)

        if stage.kind == 'empty':
            return cur_blk, cur_acc, cur_has, cur_comp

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
                    acc_now, has_now, comp_now = self._join_latch(
                        sum_rep,
                        next_u,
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
            stage_loop_state = _state_with_drops(base_loop_state, (d_own,))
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
                acc_l, has_l, comp_l = self._join_latch(
                    sum_rep,
                    latch_d,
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
            acc_li, has_li, comp_li = self._join_latch(
                sum_rep,
                latch,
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

    def _finalize_result(
            self,
            call0_state: FrameState,
            base_loop_state: FrameState,
            sum_rep: Rep,
            exhausted_blk: Block | None,
            final_acc: Value | None,
            final_has: Value | None,
            final_comp: Value | None,
    ) -> tuple[Block | None, Value | None]:
        graph = self._graph
        if self._branch_targets is not None:
            return exhausted_blk, None

        if self._reducer is next:
            arms: list[tuple[Block, Value]] = list(self._short_vals)
            if self._default_entry is None:
                if exhausted_blk is not None:
                    exhausted_blk.term = Leave(state=call0_state)
                if not arms:
                    raise NotInlinedError('next genexpr always exhausted')
            elif exhausted_blk is not None:
                graph.cur = exhausted_blk
                def_e = self._default_entry
                if def_e.value.rep is not Rep.REF:
                    def_obj = self._frames.as_object(def_e).value
                    if isinstance(def_obj, (Const, Null, BoxBool)):
                        def_obj = graph.emit_at(Dup(args=[def_obj]), block=exhausted_blk)
                elif def_e.owned:
                    def_obj = def_e.value
                    if isinstance(def_obj, (Const, Null, BoxBool)):
                        def_obj = graph.emit_at(Dup(args=[def_obj]), block=exhausted_blk)
                else:
                    def_obj = graph.emit_at(Dup(args=[def_e.value]), block=exhausted_blk)
                arms.append((exhausted_blk, def_obj))

            if len(arms) == 1:
                return arms[0][0], arms[0][1]
            done_n = graph.graph.new_block('genexpr next join')
            done_n.loop = self._start_blk.loop
            res_phi_n = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.REF)))
            for ab, av in arms:
                ab.term = Jump(target=done_n)
                done_n.preds.append(ab)
                res_phi_n.incoming.append(av)
            done_n.phis.append(res_phi_n)
            return done_n, res_phi_n

        ex_b = check.not_none(exhausted_blk)
        if self._reducer is sum:
            if sum_rep is Rep.FLOAT:
                done_sf = graph.graph.new_block('genexpr sum float ok')
                done_sf.loop = ex_b.loop
                done_sf.preds = [ex_b]
                empty_sf = graph.graph.new_block('genexpr empty float')
                empty_sf.loop = ex_b.loop
                empty_sf.preds = [ex_b]
                empty_sf.term = Leave(state=call0_state)
                ex_b.term = Branch(cond=check.not_none(final_has), then=done_sf, orelse=empty_sf)

                # Match CPython 3.15 Python/bltinmodule.c:cs_to_double(hi, lo):
                #   if lo != 0.0 and isfinite(lo): return hi + lo; else return hi
                hi_f = check.not_none(final_acc)
                lo_f = check.not_none(final_comp)
                abs_lo = graph.emit_at(FloatAbs(args=[lo_f]), block=done_sf)
                z_f = graph.emit_at(ConstFloat(obj=0.0), block=done_sf)
                inf_obj = float('inf')
                graph.pin(inf_obj)
                inf_f = graph.emit_at(ConstFloat(obj=inf_obj), block=done_sf)
                gt_zero = graph.emit_at(FloatCompare(cond='gt', args=[abs_lo, z_f]), block=done_sf)

                chk_fin = graph.graph.new_block('genexpr sum float fin')
                chk_fin.loop = ex_b.loop
                chk_fin.preds = [done_sf]
                add_lo = graph.graph.new_block('genexpr sum float addlo')
                add_lo.loop = ex_b.loop
                keep_hi = graph.graph.new_block('genexpr sum float keep')
                keep_hi.loop = ex_b.loop
                join_sf = graph.graph.new_block('genexpr sum float ret')
                join_sf.loop = ex_b.loop

                done_sf.term = Branch(cond=gt_zero, then=chk_fin, orelse=keep_hi)
                lt_inf = graph.emit_at(FloatCompare(cond='lt', args=[abs_lo, inf_f]), block=chk_fin)
                chk_fin.term = Branch(cond=lt_inf, then=add_lo, orelse=keep_hi)
                add_lo.preds = [chk_fin]
                summed = graph.emit_at(FloatBinary(op='add', args=[hi_f, lo_f]), block=add_lo)
                add_lo.term = Jump(target=join_sf)
                keep_hi.preds = [done_sf, chk_fin]
                keep_hi.term = Jump(target=join_sf)
                join_sf.preds = [keep_hi, add_lo]
                ret_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.FLOAT)))
                ret_phi.incoming.extend((hi_f, summed))
                join_sf.phis.append(ret_phi)
                return join_sf, ret_phi
            return ex_b, check.not_none(final_acc)

        if self._reducer in (min, max):
            done_mm = graph.graph.new_block('genexpr minmax ok')
            done_mm.loop = ex_b.loop
            done_mm.preds = [ex_b]
            empty_mm = graph.graph.new_block('genexpr minmax empty')
            empty_mm.loop = ex_b.loop
            empty_mm.preds = [ex_b]
            empty_mm.term = Leave(state=call0_state)
            ex_b.term = Branch(cond=check.not_none(final_has), then=done_mm, orelse=empty_mm)
            return done_mm, check.not_none(final_acc)

        if self._reducer in (set, list):
            return ex_b, check.not_none(self._container)

        if self._reducer is tuple:
            lst = check.not_none(self._container)
            tup = graph.emit_at(ListToTuple(args=[lst], state=base_loop_state), block=ex_b)
            graph.emit_at(Close(args=[lst]), block=ex_b)
            return ex_b, tup

        if not self._short_in:
            res_val = graph.emit_at(ConstBool(value=(self._reducer is all)), block=ex_b)
            return ex_b, res_val

        done_blk = graph.graph.new_block('genexpr join')
        done_blk.loop = self._start_blk.loop
        ex_val = graph.emit_at(ConstBool(value=(self._reducer is all)), block=ex_b)
        ex_b.term = Jump(target=done_blk)
        done_blk.preds = [ex_b]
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
        self._short_in = []
        self._short_vals = []
        self._default_entry = None
        self._default_owned_ref = None
        self._active_d_own = None
        try:
            call0_state = frames.frame_state(self._first_ins)
            self._call0_state = call0_state

            # Emit upfront type guards and indexed-stage bounds at `call0_state` (before evaluating any
            # 2-arg `next` default expression, preserving exact Python `iter(src)`-before-`default` order).
            stage_bounds: list[tuple[Value, Value, int, Value] | None] = []
            for stg in self._plan.stages:
                if stg.need_guard_ver:
                    frames.guard_type(stg.src_val, check.not_none(stg.seq_cls), stg.need_guard_ver, call0_state)
                if stg.kind in ('range_call', 'range_obj', 'seq'):
                    stage_bounds.append(self._emit_stage_bounds(stg, call0_state))
                else:
                    stage_bounds.append(None)

            extra_drops: list[Value] = []
            if self._default_instrs:
                def_entry = self._lift_default_instrs(call0_state)
                self._default_entry = def_entry
                if (
                    def_entry.owned and
                    def_entry.value.rep is Rep.REF and
                    not isinstance(def_entry.value, (Const, Null, BoxBool))
                ):
                    self._default_owned_ref = def_entry.value
                    extra_drops.append(def_entry.value)

            self._container = None
            if self._reducer in (tuple, list):
                self._container = graph.emit_at(BuildList(args=[], owned=()))
                extra_drops.append(self._container)
            elif self._reducer is set:
                self._container = graph.emit_at(BuildEmptySet())
                extra_drops.append(self._container)

            base_loop_state = _state_with_drops(call0_state, extra_drops)
            self._base_loop_state = base_loop_state
            self._loop_state = base_loop_state

            cur_acc: Value | None = None
            cur_has: Value | None = None
            cur_comp: Value | None = None
            if self._reducer in (sum, min, max):
                cur_acc = (
                    graph.emit_at(ConstFloat(obj=0.0))
                    if sum_rep is Rep.FLOAT else
                    graph.emit_at(ConstInt(value=0))
                )
                if self._tracks_has(sum_rep):
                    cur_has = graph.emit_at(ConstBool(value=False))
                if self._tracks_comp(sum_rep):
                    cur_comp = graph.emit_at(ConstFloat(obj=0.0))

            profile = policy.profiles(self._gen_code) if policy.profiles is not None else None
            if profile is None and (gen_hints := take_hints(self._gen_code)):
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

                done_blk, res_val = self._finalize_result(
                    call0_state,
                    base_loop_state,
                    sum_rep,
                    cur_blk,
                    cur_acc,
                    cur_has,
                    cur_comp,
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
            if done_blk is not None:
                self._finish_branch_target(caller, done_blk, ex_lbl_t)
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
        after.stack.append(Entry(res_v, owned=(self._reducer in (tuple, list, set, next))))
        graph.cur, frames.state = done_b, after
        self._effects.release(self._release_ins, [e.value for e in operands if e.owned and e.value.rep is Rep.REF])
        return True


def _extract_prefix_sources(
        scopes: LiftScopeStack,
        frames: FrameStateModel,
        prefix_instrs: ta.Sequence[DecodedInstr],
) -> tuple[int, bool, list[tuple[Value, tuple[type, int] | None, type | None]]] | None:
    """
    Inspect the operand stack for a `<genexpr>` call with optional elided source-call prefix:
      - `()` (direct):                  `[..., vf, src]`                                      -> src_window = 2
      - `(CALL 0,)` (dict view):        `[..., vf, Const(dict.values|keys), d]`               -> src_window = 3
      - `(CALL k,)` (itertools.chain):  `[..., vf, Const(chain), Null, s_0..s_{k-1}]`         -> src_window = 3 + k
      - `(CALL 0, CALL k)` (chain+view):`[..., vf, Const(chain), Null, s_0..s_{k-2}, vm, d]`  -> src_window = 4 + k
    Returns `(src_window, from_chain, raw_sources)` or `None` if the stack does not match.
    """

    st = frames.state
    n_pre = len(prefix_instrs)
    if n_pre == 0:
        if len(st.stack) < 2:
            return None
        return 2, False, [(st.stack[-1].value, None, None)]

    if n_pre == 1:
        p0 = prefix_instrs[0]
        if p0.opinfo.name != 'CALL':
            return None
        if p0.oparg == 0:
            if len(st.stack) < 3:
                return None
            m_val = st.stack[-2].value
            if isinstance(m_val, Const) and (vm := _DICT_VIEW_METHODS.get(m_val.obj)) is not None:
                return 3, False, [(st.stack[-1].value, vm, None)]
            return None
        k = p0.oparg
        if not (1 <= k <= _CHAIN_MAX_ARGS):
            return None
        src_win = 3 + k
        if len(st.stack) < src_win:
            return None
        c_val = st.stack[-(2 + k)].value
        n_val = st.stack[-(1 + k)].value
        if not (isinstance(c_val, Const) and c_val.obj is itertools.chain and isinstance(n_val, Null)):
            return None
        seen_c = scopes.profile.operand_types(p0.offset) if k <= 2 else None
        cal_c = scopes.profile.read(Callees, p0.offset) if k <= 3 else None
        raw: list[tuple[Value, tuple[type, int] | None, type | None]] = []
        for idx_s in range(k):
            sv = st.stack[len(st.stack) - k + idx_s].value
            sc = seen_c[idx_s] if (seen_c is not None and idx_s < len(seen_c)) else None
            if sc is None and idx_s == 0 and cal_c is not None:
                sc = cal_c.arg0_cls
            raw.append((sv, None, sc))
        return src_win, True, raw

    if n_pre == 2:
        p0, p1 = prefix_instrs[0], prefix_instrs[1]
        if p0.opinfo.name != 'CALL' or p0.oparg != 0 or p1.opinfo.name != 'CALL':
            return None
        k = p1.oparg
        if not (1 <= k <= _CHAIN_MAX_ARGS):
            return None
        src_win = 4 + k
        if len(st.stack) < src_win:
            return None
        m_val = st.stack[-2].value
        if not (isinstance(m_val, Const) and (vm := _DICT_VIEW_METHODS.get(m_val.obj)) is not None):
            return None
        c_val = st.stack[-(3 + k)].value
        n_val = st.stack[-(2 + k)].value
        if not (isinstance(c_val, Const) and c_val.obj is itertools.chain and isinstance(n_val, Null)):
            return None
        seen_c = scopes.profile.operand_types(p1.offset) if k <= 2 else None
        cal_c = scopes.profile.read(Callees, p1.offset) if k <= 3 else None
        raw = []
        base_args = len(st.stack) - (k + 1)
        for idx_s in range(k - 1):
            sv = st.stack[base_args + idx_s].value
            sc = seen_c[idx_s] if (seen_c is not None and idx_s < len(seen_c)) else None
            if sc is None and idx_s == 0 and cal_c is not None:
                sc = cal_c.arg0_cls
            raw.append((sv, None, sc))
        raw.append((st.stack[-1].value, vm, None))
        return src_win, True, raw

    return None


def _fuse_genexpr_core(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        effects: FrameEffects,
        cfg: CfgState,
        joins: JoinAndLoopLifter,
        first_ins: DecodedInstr,
        release_ins: DecodedInstr,
        reducer: object,
        gen_code: types.CodeType,
        cells: tuple[Value, ...] | None,
        raw_sources: ta.Sequence[tuple[Value, tuple[type, int] | None, type | None]],
        *,
        from_chain: bool,
        lift_instr: LiftInstrFn,
        window: int,
        branch_targets: tuple[str, str] | None,
        container_ex_lbl: str | None = None,
        default_instrs: tuple[DecodedInstr, ...] = (),
) -> bool:
    plan = _validate_genexpr_shape(policy, frames, gen_code, raw_sources, from_chain=from_chain)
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
        first_ins,
        release_ins,
        reducer,
        gen_code,
        cells,
        lift_instr=lift_instr,
        window=window,
        branch_targets=branch_targets,
        container_ex_lbl=container_ex_lbl,
        default_instrs=default_instrs,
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
        first_ins: DecodedInstr,
        call0_ins: DecodedInstr,
        reducer: object,
        ex_lbl: str,
        short_lbl: str,
        *,
        prefix_instrs: ta.Sequence[DecodedInstr] = (),
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Fuse CPython 3.15's bytecode-inlined `any(<genexpr>)` / `all(<genexpr>)` (`[prefix CALLs ->] CALL 0 ->
    PUSH_NULL -> FOR_ITER -> TO_BOOL -> POP_JUMP_IF_{TRUE|FALSE}`) directly into an unboxed loop over supported
    sources, branching to `short_lbl` on short-circuit or `ex_lbl` on exhaustion.
    """

    extracted = _extract_prefix_sources(scopes, frames, prefix_instrs)
    if extracted is None:
        return False
    src_win, from_chain, raw_sources = extracted
    fn_val = frames.settle(src_win)
    ginfo = inlining_state.local_genexpr(fn_val)
    if ginfo is None or not graph.is_local_func_unescaped(fn_val, observed=policy.observed):
        return False
    gen_code, cells = ginfo
    if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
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
        first_ins,
        call0_ins,
        reducer,
        gen_code,
        cells,
        raw_sources,
        from_chain=from_chain,
        lift_instr=lift_instr,
        window=src_win,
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
        first_ins: DecodedInstr,
        call0_ins: DecodedInstr,
        reducer: object,
        ex_lbl: str,
        *,
        prefix_instrs: ta.Sequence[DecodedInstr] = (),
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Fuse CPython 3.15's bytecode-inlined `list`/`tuple`/`set` `<genexpr>` (`BUILD_{LIST|SET} 0 -> ... ->
    [prefix CALLs ->] CALL 0 -> PUSH_NULL -> FOR_ITER -> {LIST_APPEND|SET_ADD} 3 -> JUMP_BACKWARD`) directly into
    an unboxed loop over supported sources.
    """

    extracted = _extract_prefix_sources(scopes, frames, prefix_instrs)
    if extracted is None:
        return False
    src_win, from_chain, raw_sources = extracted
    st = frames.state
    if len(st.stack) < src_win + 1:
        return False
    if reducer is set and first_ins.offset in scopes.despecialized:
        return False
    cont_e = st.stack[-(src_win + 1)]
    if not (cont_e.owned and frames.known_type(cont_e.value) is reducer):
        return False
    fn_val = frames.settle(src_win)
    ginfo = inlining_state.local_genexpr(fn_val)
    if ginfo is None or not graph.is_local_func_unescaped(fn_val, observed=policy.observed):
        return False
    gen_code, cells = ginfo
    if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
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
        first_ins,
        call0_ins,
        reducer,
        gen_code,
        cells,
        raw_sources,
        from_chain=from_chain,
        lift_instr=lift_instr,
        window=src_win + 1,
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
        first_ins: DecodedInstr,
        release_ins: DecodedInstr,
        *,
        prefix_instrs: ta.Sequence[DecodedInstr] = (),
        default_instrs: tuple[DecodedInstr, ...] = (),
        lift_instr: LiftInstrFn,
) -> bool:
    """
    Fuse `sum`, `any`, `all`, `tuple`, `set`, `min`, `max`, `next(gen)`, and `next(gen, default)` over a pure,
    single-loop generator expression (`MAKE_FUNCTION <genexpr> -> [prefix CALLs] -> CALL 0 -> [default] -> CALL 1|2`)
    into a direct unboxed loop with zero `PyGenObject` allocation and zero generator resumptions.
    """

    if scopes.inline is not None or policy.observed:
        return False
    extracted = _extract_prefix_sources(scopes, frames, prefix_instrs)
    if extracted is None:
        return False
    src_win, from_chain, raw_sources = extracted
    st = frames.state
    if len(st.stack) < src_win + 2:
        return False
    reducer_v = st.stack[-(src_win + 2)].value
    if default_instrs:
        if not (isinstance(reducer_v, Const) and reducer_v.obj is next):
            return False
    elif not (isinstance(reducer_v, Const) and reducer_v.obj in _FUSED_REDUCERS):
        return False
    if reducer_v.obj is set and first_ins.offset in scopes.despecialized:
        return False
    if not isinstance(st.stack[-(src_win + 1)].value, Null):
        return False
    fn_val = frames.settle(src_win)
    ginfo = inlining_state.local_genexpr(fn_val)
    if ginfo is None or not graph.is_local_func_unescaped(fn_val, observed=policy.observed):
        return False
    gen_code, cells = ginfo
    if len(code_freevars(gen_code)) != (len(cells) if cells is not None else 0):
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
        first_ins,
        release_ins,
        reducer_v.obj,
        gen_code,
        cells,
        raw_sources,
        from_chain=from_chain,
        lift_instr=lift_instr,
        window=src_win + 2,
        branch_targets=None,
        default_instrs=default_instrs,
    )
