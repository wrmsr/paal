"""Shape validation, source-prefix extraction, and stage planning for `<genexpr>` fusion."""
import itertools
import types
import typing as ta

from ..... import _rt
from .....bytecode.decoding import Block as DecodedBlock
from .....bytecode.decoding import DecodedCode
from .....bytecode.decoding import DecodedInstr
from .....bytecode.decoding import UnsupportedError
from .....bytecode.decoding import decode
from .....utils import dataclasses as dc
from ....ir.ops import BoolNot
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildTuple
from ....ir.ops import Call
from ....ir.ops import CallC
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import DictItem
from ....ir.ops import Dup
from ....ir.ops import FloatBinary
from ....ir.ops import FloatCompare
from ....ir.ops import GuardCell
from ....ir.ops import GuardCFunction
from ....ir.ops import GuardClassVersion
from ....ir.ops import GuardEmptyDict
from ....ir.ops import GuardFunction
from ....ir.ops import GuardGlobal
from ....ir.ops import GuardIs
from ....ir.ops import GuardNoDict
from ....ir.ops import GuardType
from ....ir.ops import GuardUnshadowed
from ....ir.ops import GuardVersionSet
from ....ir.ops import IntBinary
from ....ir.ops import IntCompare
from ....ir.ops import IntToFloat
from ....ir.ops import IsNone
from ....ir.ops import IsSame
from ....ir.ops import IsTrue
from ....ir.ops import IsTypeVersion
from ....ir.ops import Item
from ....ir.ops import Length
from ....ir.ops import LoadField
from ....ir.ops import LoadLocal
from ....ir.ops import LoadMember
from ....ir.ops import LoadTupleItem
from ....ir.ops import Null
from ....ir.ops import Truth
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import VirtualEmptyDict
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Value
from ....profiling.hints import take as take_hints
from ....profiling.kinds.callees import Callees
from ...capabilities.constants import _VIRTUAL_STACK_OPS
from ...capabilities.framemodel import FrameStateModel
from ...capabilities.policy import CompilePolicy
from ...capabilities.scopes import LiftScopeStack
from ...tracking import type_in


##


class RetryFloatError(Exception):
    """Raised when an integer-speculated reducer encounters a float yield and must retry in `Rep.FLOAT`."""


def _range_slot_offsets() -> tuple[int, int, int] | None:
    s0 = _rt.plan_slot_attr(range, 'start')
    s1 = _rt.plan_slot_attr(range, 'stop')
    s2 = _rt.plan_slot_attr(range, 'step')
    if s0 is None or s1 is None or s2 is None:
        return None
    return s0[1], s1[1], s2[1]


RANGE_OFFSETS: tuple[int, int, int] | None = _range_slot_offsets()
FUSED_REDUCERS: tuple[object, ...] = (sum, any, all, tuple, set, min, max, next)
FUSED_REDUCER_IDS: frozenset[int] = frozenset(id(r) for r in FUSED_REDUCERS)
SET_PURE_STATIC: frozenset[type] = frozenset((int, str, bytes, bool, type(None), tuple))
STATIC_TUPLE_MAX: int = 4
STATIC_UNROLL_INSTR_BUDGET: int = 48
CHAIN_MAX_ARGS: int = 4
DICT_VIEW_METHODS: dict[object, tuple[type, int]] = {
    dict.keys: (dict, 0),
    dict.values: (dict, 1),
    frozendict.keys: (frozendict, 0),
    frozendict.values: (frozendict, 1),
}
DICT_VIEW_METHODS_BY_ID: dict[int, tuple[type, int]] = {id(k): v for k, v in DICT_VIEW_METHODS.items()}

# Pure, side-effect-free ops allowed inside 2-arg `next(<genexpr>, default)`'s default expression.
# Every owned `Rep.REF` produced by these ops is either a `NO_FINALIZER` primitive (`int`/`float`/`bool`)
# or a reference loaded from an object still alive in the caller's frame (refcount >= 2), so closing it
# on the short-circuit path cannot trigger `__del__` finalizers.
PURE_DEFAULT_OPS: frozenset[type] = frozenset((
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

BORROWED_DEFAULT_OPS: frozenset[type] = frozenset((
    Const,
    Null,
    LoadLocal,
    BoxBool,
))


def state_with_drops(st: FrameState, extra: ta.Sequence[Value]) -> FrameState:
    if not extra:
        return st
    return FrameState(st.instr, st.stack, st.pending, st.live, (*st.drops, *extra), st.callee)


@dc.dataclass(slots=True)
class StageSpec:
    kind: str  # 'range_call' | 'range_obj' | 'seq' | 'static_tuple' | 'empty' | 'dict_iter' | 'zip'
    src_val: Value
    seq_cls: type | None = None
    need_guard_ver: int = 0
    elems: tuple[Value, ...] = ()
    dict_mode: int = 0  # 0 = keys, 1 = values
    dict_frozen: bool = False
    zip_stages: tuple[StageSpec, ...] = ()


@dc.dataclass(slots=True)
class GenexprPlan:
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    for_lbl: str
    body_lbl: str
    body_order: list[DecodedBlock] = dc.field() | dc.field_options(repr_fn='short')
    stages: tuple[StageSpec, ...]


def detect_stage_spec(
        policy: CompilePolicy,
        frames: FrameStateModel,
        gen_code: types.CodeType,
        get_iter_ins: DecodedInstr,
        src_val: Value,
        *,
        body_instr_count: int,
        view_spec: tuple[type, int] | None = None,
        from_chain: bool = False,
        from_zip: bool = False,
        chain_seen_cls: type | None = None,
) -> StageSpec | None:
    if view_spec is not None:
        if from_zip:
            return None
        view_cls, view_mode = view_spec
        if isinstance(src_val, VirtualEmptyDict):
            return StageSpec(kind='empty', src_val=src_val)
        if src_val.rep is not Rep.REF or type(src_val) in _VIRTUAL_STACK_OPS:
            return None
        kt_v = frames.known_type(src_val)
        if kt_v is view_cls:
            return StageSpec(
                kind='dict_iter',
                src_val=src_val,
                seq_cls=view_cls,
                dict_mode=view_mode,
                dict_frozen=(view_cls is frozendict),
            )
        return None

    if isinstance(src_val, VirtualEmptyDict):
        return StageSpec(kind='empty', src_val=src_val)

    if isinstance(src_val, VirtualTuple):
        n_el = len(src_val.args)
        if n_el == 0:
            return StageSpec(kind='empty', src_val=src_val)
        if (
            not from_zip and
            n_el <= STATIC_TUPLE_MAX and
            n_el * body_instr_count <= STATIC_UNROLL_INSTR_BUDGET and
            all(a.rep is Rep.REF and type(a) not in _VIRTUAL_STACK_OPS for a in src_val.args)
        ):
            return StageSpec(kind='static_tuple', src_val=src_val, elems=tuple(src_val.args))
        return None

    if src_val.rep is not Rep.REF or type(src_val) in _VIRTUAL_STACK_OPS:
        return None

    if isinstance(src_val, BuildTuple):
        n_bt = len(src_val.args)
        if n_bt == 0:
            return StageSpec(kind='empty', src_val=src_val)
        if (
            not from_zip and
            n_bt <= STATIC_TUPLE_MAX and
            n_bt * body_instr_count <= STATIC_UNROLL_INSTR_BUDGET and
            all(a.rep is Rep.REF and type(a) not in _VIRTUAL_STACK_OPS for a in src_val.args)
        ):
            return StageSpec(kind='static_tuple', src_val=src_val, elems=tuple(src_val.args))
        return StageSpec(kind='seq', src_val=src_val, seq_cls=tuple)

    if isinstance(src_val, Const) and type(src_val.obj) is tuple and len(src_val.obj) == 0:
        return StageSpec(kind='empty', src_val=src_val)

    if (
        isinstance(src_val, Call) and
        len(src_val.args) in (3, 4, 5) and
        isinstance(src_val.args[0], Const) and
        src_val.args[0].obj is range and
        isinstance(src_val.args[1], Null)
    ):
        return StageSpec(kind='range_call', src_val=src_val)

    if (
        not from_zip and
        isinstance(src_val, CallC) and
        len(src_val.args) == 2 and
        isinstance(src_val.args[0], Const) and
        (vm := DICT_VIEW_METHODS_BY_ID.get(id(src_val.args[0].obj))) is not None
    ):
        d_val = src_val.args[1]
        view_cls_c, view_mode_c = vm
        if frames.known_type(d_val) is view_cls_c:
            return StageSpec(
                kind='dict_iter',
                src_val=d_val,
                seq_cls=view_cls_c,
                dict_mode=view_mode_c,
                dict_frozen=(view_cls_c is frozendict),
            )

    if from_zip:
        allowed: tuple[type, ...] = (list, tuple, range) if RANGE_OFFSETS is not None else (list, tuple)
    else:
        allowed = (
            (list, tuple, range, dict, frozendict)
            if RANGE_OFFSETS is not None else
            (list, tuple, dict, frozendict)
        )

    def _from_cls(cls: type, ver: int) -> StageSpec:
        if cls is range:
            return StageSpec(kind='range_obj', src_val=src_val, seq_cls=range, need_guard_ver=ver)
        if cls is dict or cls is frozendict:
            return StageSpec(
                kind='dict_iter',
                src_val=src_val,
                seq_cls=cls,
                need_guard_ver=ver,
                dict_mode=0,
                dict_frozen=(cls is frozendict),
            )
        return StageSpec(kind='seq', src_val=src_val, seq_cls=cls, need_guard_ver=ver)

    kt = frames.known_type(src_val)
    if type_in(kt, allowed):
        return _from_cls(kt, 0)

    if from_chain or from_zip:
        if (
                chain_seen_cls is not None and
                type_in(chain_seen_cls, allowed) and
                (ver_c := _rt.type_version(chain_seen_cls))
        ):
            return _from_cls(chain_seen_cls, ver_c)
        return None

    gen_prof = policy.profiles(gen_code) if policy.profiles is not None else None
    seen_it = gen_prof.operand_types(get_iter_ins.offset) if gen_prof is not None else None
    if seen_it and (s0 := seen_it[0]) is not None and type_in(s0, allowed) and (ver := _rt.type_version(s0)):
        return _from_cls(s0, ver)

    hint_it = take_hints(gen_code).get(get_iter_ins.offset)
    if hint_it and (h0 := hint_it[0]) is not None and type_in(h0, allowed) and (ver := _rt.type_version(h0)):
        return _from_cls(h0, ver)

    return None


def collect_genexpr_body(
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


def validate_genexpr_shape(
        policy: CompilePolicy,
        frames: FrameStateModel,
        gen_code: types.CodeType,
        raw_sources: ta.Sequence[tuple[Value, tuple[type, int] | None, type | None]],
        *,
        source_mode: str = 'direct',
) -> GenexprPlan | None:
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

    body_order = collect_genexpr_body(
        by_lbl,
        for_lbl,
        ex_lbl,
        body_lbl,
        max_instrs=policy.inlining.max_inline_instrs,
    )
    if body_order is None:
        return None

    body_instr_count = sum(len(b.instrs) for b in body_order)
    from_chain = source_mode == 'chain'
    from_zip = source_mode == 'zip'
    stages: list[StageSpec] = []
    for src_val, view_spec, chain_seen_cls in raw_sources:
        spec = detect_stage_spec(
            policy,
            frames,
            gen_code,
            ent_tail[1],
            src_val,
            body_instr_count=body_instr_count,
            view_spec=view_spec,
            from_chain=from_chain,
            from_zip=from_zip,
            chain_seen_cls=chain_seen_cls,
        )
        if spec is None:
            return None
        stages.append(spec)

    if not stages:
        return None

    final_stages: tuple[StageSpec, ...]
    if from_zip:
        if len(stages) < 2:
            return None
        final_stages = (StageSpec(kind='zip', src_val=stages[0].src_val, zip_stages=tuple(stages)),)
    else:
        final_stages = tuple(stages)

    return GenexprPlan(
        decoded=decoded,
        for_lbl=for_lbl,
        body_lbl=body_lbl,
        body_order=body_order,
        stages=final_stages,
    )


def extract_prefix_sources(
        scopes: LiftScopeStack,
        frames: FrameStateModel,
        prefix_instrs: ta.Sequence[DecodedInstr],
) -> tuple[int, str, list[tuple[Value, tuple[type, int] | None, type | None]]] | None:
    """
    Inspect the operand stack for a `<genexpr>` call with optional elided source-call prefix:
      - `()` (direct):                  `[..., vf, src]`                                      -> src_window = 2
      - `(CALL 0,)` (dict view):        `[..., vf, Const(dict.values|keys), d]`               -> src_window = 3
      - `(CALL k,)` (itertools.chain):  `[..., vf, Const(chain), Null, s_0..s_{k-1}]`         -> src_window = 3 + k
      - `(CALL k,)` (zip, 2..4 args):   `[..., vf, Const(zip), Null, s_0..s_{k-1}]`           -> src_window = 3 + k
      - `(CALL 0, CALL k)` (chain+view):`[..., vf, Const(chain), Null, s_0..s_{k-2}, vm, d]`  -> src_window = 4 + k
    Returns `(src_window, source_mode, raw_sources)` or `None` if the stack does not match.
    """

    st = frames.state
    n_pre = len(prefix_instrs)
    if n_pre == 0:
        if len(st.stack) < 2:
            return None
        return 2, 'direct', [(st.stack[-1].value, None, None)]

    if n_pre == 1:
        p0 = prefix_instrs[0]
        if p0.opinfo.name != 'CALL':
            return None
        if p0.oparg == 0:
            if len(st.stack) < 3:
                return None
            m_val = st.stack[-2].value
            if isinstance(m_val, Const) and (vm := DICT_VIEW_METHODS_BY_ID.get(id(m_val.obj))) is not None:
                return 3, 'direct', [(st.stack[-1].value, vm, None)]
            return None

        k = p0.oparg
        if not (1 <= k <= CHAIN_MAX_ARGS):
            return None
        src_win = 3 + k
        if len(st.stack) < src_win:
            return None
        c_val = st.stack[-(2 + k)].value
        n_val = st.stack[-(1 + k)].value
        if not (isinstance(c_val, Const) and isinstance(n_val, Null)):
            return None
        if c_val.obj is itertools.chain:
            mode = 'chain'
        elif c_val.obj is zip and k >= 2:
            mode = 'zip'
        else:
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
        return src_win, mode, raw

    if n_pre == 2:
        p0, p1 = prefix_instrs[0], prefix_instrs[1]
        if p0.opinfo.name != 'CALL' or p0.oparg != 0 or p1.opinfo.name != 'CALL':
            return None
        k = p1.oparg
        if not (1 <= k <= CHAIN_MAX_ARGS):
            return None
        src_win = 4 + k
        if len(st.stack) < src_win:
            return None
        m_val = st.stack[-2].value
        if not (isinstance(m_val, Const) and (vm := DICT_VIEW_METHODS_BY_ID.get(id(m_val.obj))) is not None):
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
        return src_win, 'chain', raw

    return None
