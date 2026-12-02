"""
Loop-invariant checks, unboxes, pure/non-clobbering loads, self-store elimination, and loop-carried scalar field
caching hoisted to loop preheaders (docs/76, Wave 2).

Unconditional (sound for every loop, even clobbering loops):
- `UnboxInt` / `UnboxFloat` / `UnboxNumber` (non-nullable), `GuardIs`, `GuardType` for `IMMUTABLE_TYPES`, `Length`
  for `_IMMUTABLE_LEN_KINDS`, `IntToFloat`, and fused `(LoadTupleItem|TupleItem -> Unbox* -> Close)` on a proven
  loop-invariant `tuple`.

Non-clobbering loops (`not graph.observed`, every op in body is `is_non_clobbering` or `BackEdge`, every `ForIter`
in body uses a virtual iterator; marks loop `BackEdge`s `deopt_on_pending = True` so signals/monitoring hand over
before running Python):
- Mutable-world guards (`GuardType`, `GuardClassVersion`, `GuardFunction`, `GuardGlobal`, `GuardUnshadowed`,
  `GuardNoDict`) and mutable `Length` (when no length-mutating ops exist for that container kind) from blocks
  dominating all loop back-edges.
- Fused `(LoadField -> Unbox* -> Close)` on loop-invariant guarded objects when no aliasing `StoreField`/`DeleteField`
  exists in the loop body, and fused `(ReadGlobal -> Unbox* -> Close)` when no dict-mutating ops exist.
- Self-store elimination (`LoadField(obj, off) -> StoreField(obj, off, v)` directly or across a 2-arm diamond phi)
  so no-op writes like `self.x = self.x if self.x > other.x else other.x` execute `StoreField` only on the mutating
  arm.
- Write-through loop-carried unboxed field register caching: loads `(obj, off)` once in the preheader, threads its
  unboxed `int`/`float` value in a loop-carried SSA `Phi` (updating on each write-through `StoreField`), eliminating
  all per-iteration `LoadField` + `Unbox*` + `Close` on `obj.field` while keeping the heap object up to date on every
  cold exit.
"""
import types
import typing as ta

from ...cpy.layout import object_layout
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.graphs import dominators
from ..ir.ops import AllocInstance
from ..ir.ops import BackEdge
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import Call
from ..ir.ops import CallC
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import Chr
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import DeleteField
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictIterVal
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import Generic
from ..ir.ops import GetIter
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardTupleLen
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntArithObj
from ..ir.ops import IntToFloat
from ..ir.ops import IntToStr
from ..ir.ops import Item
from ..ir.ops import IterItem
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListRepeat
from ..ir.ops import ListReversePrefix
from ..ir.ops import LoadField
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadLocal
from ..ir.ops import LoadStack
from ..ir.ops import LoadTupleItem
from ..ir.ops import MakeBoundMethod
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import Resumed
from ..ir.ops import SetAdd
from ..ir.ops import SetBinop
from ..ir.ops import SetDiscard
from ..ir.ops import SetFuncAttr
from ..ir.ops import SetIsDisjoint
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import StoreListSlice
from ..ir.ops import StoreLocal
from ..ir.ops import StrConcat
from ..ir.ops import StrSlice
from ..ir.ops import SwapLocal
from ..ir.ops import TupleItem
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxNumber
from ..ir.ops import UnpackItem
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualTupleIter
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from .base import Pass
from .guards import is_non_clobbering


##


_NON_NULL_DEFS = (
    AllocInstance,
    BoxBool,
    BoxFloat,
    BoxInt,
    BuildEmptyDict,
    BuildList,
    BuildTuple,
    Call,
    CallMapCtor,
    CallRecord,
    Chr,
    Const,
    DictGet,
    DictItem,
    DictIterVal,
    DictPop,
    GetIter,
    IntArithObj,
    IntToStr,
    Item,
    IterItem,
    ListRepeat,
    LoadField,
    LoadGetSet,
    LoadStack,
    LoadTupleItem,
    MakeBoundMethod,
    ReadGlobal,
    Resumed,
    SetBinop,
    StrConcat,
    StrSlice,
    TupleItem,
    TypeOf,
    UnpackItem,
    VirtualDictIter,
    VirtualEnumIter,
    VirtualRangeIter,
    VirtualRecord,
    VirtualSeqIter,
    VirtualTupleIter,
    WeakrefGet,
    WeakrefNew,
)

# Ops whose execution already dereferences args[0] (proving args[0] non-null on dominated paths).
_PROVES_NON_NULL_ARG0 = (
    GuardType,
    GuardFieldIs,
    GuardListOrTuple,
    GuardNonNull,
    IntArithObj,
    ListRepeat,
    LoadField,
    LoadTupleItem,
    SetAdd,
    SetBinop,
    SetDiscard,
    SetIsDisjoint,
    TupleItem,
    TypeOf,
    Item,
    DictItem,
    DictGet,
    DictPop,
    GetIter,
    VirtualSeqIter,
    VirtualEnumIter,
    VirtualDictIter,
)

_VIRTUAL_ITERS = (
    VirtualSeqIter,
    VirtualRangeIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
)
_LIST_MUT_OPS = (
    ListAppend,
    ListExtend,
    StoreListInt,
    StoreListSlice,
    ListReversePrefix,
    CallC,
)
_DICT_MUT_OPS = (
    StoreDictItem,
    DictPop,
    SetFuncAttr,
    CallC,
)
_SET_MUT_OPS = (
    SetAdd,
    SetDiscard,
    CallC,
)
_CELL_REF = object_layout().cell_ref_offset


def _strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


def _dominates(idom: dict[Block, Block | None], a: Block, b: Block) -> bool:
    at: Block | None = b
    while at is not None:
        if at is a:
            return True
        at = idom.get(at)

    return False


def _with_drop(state: FrameState, v: Value) -> FrameState:
    return FrameState(
        state.instr,
        state.stack,
        state.pending,
        state.live,
        (*state.drops, v),
        state.callee,
    )


def _is_single_kill(op: Op, v: Value) -> bool:
    if isinstance(op, Close):
        return op.args[0] is v

    if isinstance(op, Release) and not op.observed:
        return (
            len(op.args) == 1 and op.args[0] is v and
            (op.state is None or not any(sv is v for sv in op.state.values()))
        )

    return False


# Pure, non-raising, non-mutating bytecodes that may precede the first state-bearing op in a loop header
# (e.g. `while i < len(s):` begins with `LOAD_FAST_BORROW i` before `LOAD_GLOBAL len`).
_PURE_HEADER_PREFIX = frozenset({
    'CACHE',
    'LOAD_CONST',
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_SMALL_INT',
    'NOP',
    'NOT_TAKEN',
    'PUSH_NULL',
})


def _entry_state(graph: Graph, header: Block) -> FrameState | None:
    """The frame on arriving at the header's first state-bearing instruction (preceded only by pure loads)."""

    label = header.note
    block = next((b for b in graph.decoded.blocks if b.label == label), None)
    if block is None or not block.instrs:
        return None
    state: FrameState | None = None
    for op in header.ops:
        if op.state is not None:
            state = op.state
            break

    if state is None:
        state = getattr(header.term, 'state', None)
    if state is None or state.drops or state.callee is not None:
        return None
    target = state.instr.offset
    for instr in block.instrs:
        if instr.offset == target:
            return state
        if instr.opinfo.name not in _PURE_HEADER_PREFIX:
            return None

    return None


_IMMUTABLE_LEN_KINDS = frozenset({tuple, str, bytes, frozenset})


def _entry_facts(
        graph: Graph,
        idom: dict[Block, Block | None],
        block: Block,
) -> tuple[set[Value], dict[Value, type], dict[Value, int], dict[Value, tuple[type, int]]]:
    """
    Facts proven at the end of `block` along its dominator chain:
    - `non_null`: values guaranteed non-null
    - `imm_types`: exact immutable types proven
    - `tuple_lens`: known exact tuple lengths
    - `guarded_types`: values guarded with `GuardType(cls, version)` without intervening clobber
    """

    chain: list[Block] = []
    cur: Block | None = block
    while cur is not None:
        chain.append(cur)
        cur = idom.get(cur)

    total_args = graph.argcount
    start = graph.entry.term.start if isinstance(graph.entry.term, Dispatch) else graph.entry
    non_null: set[Value] = set()
    imm_types: dict[Value, type] = {}
    tuple_lens: dict[Value, int] = {}
    guarded_types: dict[Value, tuple[type, int]] = {}
    for b in reversed(chain):
        for phi in b.phis:
            if phi.type is not None and phi.type in IMMUTABLE_TYPES:
                imm_types[phi] = phi.type

        clobbered: set[int] = set()
        generic_seen = False
        for op in b.ops:
            if not is_non_clobbering(op):
                guarded_types.clear()
            if op.type is not None and op.type in IMMUTABLE_TYPES:
                imm_types[op] = op.type

            if isinstance(op, _NON_NULL_DEFS):
                non_null.add(op)

            elif (
                b is start
                and not generic_seen
                and isinstance(op, LoadLocal)
                and op.index < total_args
                and op.index not in clobbered
            ):
                non_null.add(op)

            elif isinstance(op, (StoreLocal, SwapLocal)):
                clobbered.add(op.index)

            elif isinstance(op, Generic):
                generic_seen = True

            elif isinstance(op, Dup):
                if op.args[0] in non_null:
                    non_null.add(op)
                if op.args[0] in imm_types:
                    imm_types[op] = imm_types[op.args[0]]
                if op.args[0] in guarded_types:
                    guarded_types[op] = guarded_types[op.args[0]]

            elif isinstance(op, GuardType):
                non_null.add(op.args[0])
                guarded_types[op.args[0]] = (op.cls, op.version)
                if op.cls in IMMUTABLE_TYPES:
                    imm_types[op.args[0]] = op.cls

            elif isinstance(op, GuardTupleLen):
                non_null.add(op.args[0])
                tuple_lens[op.args[0]] = op.size

            elif isinstance(op, BuildTuple):
                tuple_lens[op] = len(op.args)

            elif isinstance(op, _PROVES_NON_NULL_ARG0):
                non_null.add(op.args[0])

            elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and not getattr(op, 'maybe_null', False):
                non_null.add(op.args[0])
                imm_types[op.args[0]] = int if isinstance(op, UnboxInt) else float

        if b is not block and not isinstance(b.term, (Jump, Branch, Return, Leave)):
            guarded_types.clear()

    return non_null, imm_types, tuple_lens, guarded_types


def _build_use_counts(order: list[Block]) -> tuple[dict[Value, int], dict[Value, int]]:
    """Return `(arg_uses, total_uses)` across all phis, ops (including FrameStates), and terminators."""

    arg_uses: dict[Value, int] = {}
    total_uses: dict[Value, int] = {}
    for b in order:
        for phi in b.phis:
            for v in phi.incoming:
                arg_uses[v] = arg_uses.get(v, 0) + 1
                total_uses[v] = total_uses.get(v, 0) + 1

        for op in b.ops:
            for a in op.args:
                arg_uses[a] = arg_uses.get(a, 0) + 1
            for v in op.operands():
                total_uses[v] = total_uses.get(v, 0) + 1

        if b.term is not None:
            for v in b.term.operands():
                total_uses[v] = total_uses.get(v, 0) + 1

    return arg_uses, total_uses


def _state_has_ctor_inst(state: FrameState, v: Value) -> bool:
    cf: CalleeFrame | None = state.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent

    return False


def _replace_callee_unboxed(cf: CalleeFrame, repl: ta.Mapping[Value, Value]) -> CalleeFrame:
    return CalleeFrame(
        cf.func,
        cf.instr,
        tuple(repl.get(v, v) if v is not None else None for v in cf.locals),
        tuple(
            StackEntry(repl[e.value], False, None, False) if e.value in repl else e
            for e in cf.stack
        ),
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        _replace_callee_unboxed(cf.parent, repl) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def _replace_state_unboxed(state: FrameState, repl: ta.Mapping[Value, Value]) -> FrameState:
    if not repl or not any(v in repl for v in state.values()):
        return state
    return FrameState(
        state.instr,
        tuple(
            StackEntry(repl[e.value], False, None, False) if e.value in repl else e
            for e in state.stack
        ),
        state.pending,
        state.live,
        tuple(v for v in state.drops if v not in repl),
        _replace_callee_unboxed(state.callee, repl) if state.callee is not None else None,
    )


def _find_fused_unbox(
        b: Block,
        idx: int,
        src: Op,
        order: list[Block],
) -> tuple[Op, Op, list[Op]] | None:
    """
    If `src` (`LoadTupleItem`/`TupleItem`/`LoadField`/`ReadGlobal`) at `b.ops[idx]` is consumed ONLY by a single
    non-nullable `UnboxInt`/`UnboxFloat`/`UnboxNumber` and a single kill (`Close`/`Release`) in `b`, return
    `(unbox_op, kill_op, state_ops)`. Intervening cold `FrameState` uses in `b` between `idx` and `i_kill` are
    permitted for exact `UnboxInt`/`UnboxFloat` (rewritten via `_replace_state_unboxed` to lazily box on deopt).
    """

    unbox_op: Op | None = None
    kill_op: Op | None = None
    i_unbox = -1
    i_kill = -1
    for j in range(idx + 1, len(b.ops)):
        op = b.ops[j]
        if any(a is src for a in op.args):
            if (
                    unbox_op is None and
                    isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and
                    not getattr(op, 'maybe_null', False) and
                    op.args[0] is src
            ):
                unbox_op = op
                i_unbox = j

            elif kill_op is None and _is_single_kill(op, src):
                kill_op = op
                i_kill = j
                break

            else:
                return None

    if unbox_op is None or kill_op is None or i_unbox > i_kill:
        return None
    exact_unbox = isinstance(unbox_op, (UnboxInt, UnboxFloat))
    state_ops: list[Op] = []
    for ob in order:
        if any(v is src for phi in ob.phis for v in phi.incoming):
            return None

        for oj, op in enumerate(ob.ops):
            if op is src or op is unbox_op or op is kill_op:
                continue
            if any(a is src for a in op.args):
                return None

            if op.state is not None and any(v is src for v in op.state.values()):
                if (
                        not exact_unbox or ob is not b or not (idx < oj < i_kill) or
                        isinstance(op, Generic) or (isinstance(op, Release) and op.observed) or
                        _state_has_ctor_inst(op.state, src) or
                        any(pv is src for _, pv in op.state.pending) or
                        any(lv is src for _, lv in op.state.live) or
                        any(e.value is src and e.local is not None for e in op.state.stack)
                ):
                    return None

                state_ops.append(op)

        if ob.term is not None and any(v is src for v in ob.term.operands()):
            return None

    return unbox_op, kill_op, state_ops


def _feeds_loop_exit(val: Value, body: set[Block]) -> bool:
    """True if `val` (or values derived from it in `body`) feeds a `Branch` terminator that can exit `body`."""

    tainted: set[Value] = {val}
    changed = True
    while changed:
        changed = False
        for b in body:
            for phi in b.phis:
                if phi not in tainted and any(v in tainted for v in phi.incoming):
                    tainted.add(phi)
                    changed = True

            for op in b.ops:
                if op not in tainted and any(a in tainted for a in op.args):
                    tainted.add(op)
                    changed = True

    for b in body:
        term = b.term
        if isinstance(term, Branch) and term.cond in tainted:
            if any(s not in body for s in term.successors()):
                return True

    return False


def _natural_loops(order: list[Block], idom: dict[Block, Block | None]) -> dict[Block, set[Block]]:
    index = {b: i for i, b in enumerate(order)}
    loops: dict[Block, set[Block]] = {}
    for b in order:
        for s in b.successors():
            if s in index and _dominates(idom, s, b):
                body = loops.setdefault(s, {s})
                work = [b]
                while work:
                    at = work.pop()
                    if at in body:
                        continue
                    body.add(at)
                    work.extend(p for p in at.preds if p in index)

    return loops


def _is_non_clobbering_loop(body: set[Block]) -> tuple[bool, list[BackEdge]]:
    back_edges: list[BackEdge] = []
    for b in body:
        for op in b.ops:
            if isinstance(op, BackEdge):
                back_edges.append(op)

            elif not is_non_clobbering(op):
                return False, []

        term = b.term
        if isinstance(term, (Jump, Branch, Return, Leave)):
            continue

        if isinstance(term, ForIter):
            if (
                    term.state.callee is None and bool(term.state.stack) and
                    isinstance(term.state.stack[-1].value, _VIRTUAL_ITERS)
            ):
                continue

        return False, []

    return True, back_edges


def _strip_drop_from_state(state: FrameState, target: Value) -> FrameState:
    if not any(v is target for v in state.drops):
        return state
    return FrameState(
        state.instr,
        state.stack,
        state.pending,
        state.live,
        tuple(v for v in state.drops if v is not target),
        state.callee,
    )


def _sf_old_val_only_released(sf: StoreField, order: list[Block]) -> tuple[bool, list[Op], list[Op]]:
    """
    Check if `StoreField`'s returned old value `sf` is ONLY used in `Release` ops (either as `args[0]` or extra
    `args[1:]`), `Close(sf)`, or `FrameState.drops`. Returns `(ok, kill_releases_or_closes, strip_releases)`.
    """

    kills: list[Op] = []
    strips: list[Op] = []
    for b in order:
        if any(v is sf for phi in b.phis for v in phi.incoming):
            return False, [], []

        for op in b.ops:
            if op is sf:
                continue

            if any(a is sf for a in op.args):
                if isinstance(op, Close) and op.args[0] is sf:
                    kills.append(op)

                elif isinstance(op, Release) and not op.observed:
                    if op.state is not None and any(v is sf for v in op.state.values()):
                        return False, [], []

                    if op.args[0] is sf:
                        kills.append(op)
                    else:
                        strips.append(op)

                else:
                    return False, [], []

            if op.state is not None:
                if any(e.value is sf for e in op.state.stack):
                    return False, [], []
                if any(v is sf for _, v in op.state.pending) or any(v is sf for _, v in op.state.live):
                    return False, [], []
                if op.state.callee is not None and any(v is sf for v in op.state.callee.values()):
                    return False, [], []

        if b.term is not None and any(v is sf for v in b.term.operands()):
            return False, [], []

    return True, kills, strips


def _eliminate_self_stores(graph: Graph) -> bool:
    """
    Eliminate no-op self-stores of the form:
    1. Direct: `v = LoadField(obj, off)` -> `s = StoreField(obj, off, v)` (same `obj`, same `off`, no intervening
       aliasing write/clobber).
    2. 2-arm diamond: `b_self: v_s = LoadField(obj, off); jmp b_join` + `b_other: v_o = ...; jmp b_join` ->
       `b_join: p = phi(v_s, v_o); s = StoreField(obj, off, p)`. Pushes `StoreField` up into `b_other` ONLY,
       putting `Null` on `b_self`'s arm for `s` (`phi(Null, s_other)`), completely avoiding `LoadField` +
       `StoreField` + refcount churn on the no-op arm (e.g. `self.x = self.x if self.x > other.x else other.x`).
    """

    if graph.observed:
        return False
    order = graph.reachable()
    changed = False

    # Pass 1: direct intra-block self-stores (`v = LoadField(obj, off)` -> `s = StoreField(obj, off, v)`).
    for b in order:
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            if (
                    isinstance(op, StoreField) and op.keeps and not op.fresh and op.owned and
                    isinstance(op.args[1], LoadField)
            ):
                lf = op.args[1]
                if (
                        lf.landing is None and not lf.cold_attr and not lf.keys_version and
                        lf.offset == op.offset and _strip_dup(lf.args[0]) is _strip_dup(op.args[0])
                ):
                    try:
                        i_lf = b.ops.index(lf)
                    except ValueError:
                        i_lf = -1

                    if 0 <= i_lf < i:
                        # Ensure no intervening clobber or aliasing StoreField/DeleteField and `lf` only used by `op`.
                        mid_ok = all(
                            is_non_clobbering(m) and
                            not (isinstance(m, StoreField) and m.offset == op.offset) and
                            not isinstance(m, DeleteField)
                            for m in b.ops[i_lf + 1:i]
                        )
                        lf_only_op = mid_ok
                        if lf_only_op:
                            for ob in order:
                                if any(v is lf for phi in ob.phis for v in phi.incoming):
                                    lf_only_op = False
                                    break

                                for mop in ob.ops:
                                    if mop is lf or mop is op:
                                        continue

                                    if any(v is lf for v in mop.operands()):
                                        lf_only_op = False
                                        break

                                if not lf_only_op or (ob.term is not None and any(v is lf for v in ob.term.operands())):
                                    lf_only_op = False
                                    break

                        if lf_only_op:
                            ok_old, kills, strips = _sf_old_val_only_released(op, order)
                            if ok_old:
                                kill_set = set(kills)
                                for sop in strips:
                                    sop.args = [a for a in sop.args if a is not op]

                                for ob in order:
                                    new_ops: list[Op] = []
                                    for mop in ob.ops:
                                        if mop is lf or mop is op or mop in kill_set:
                                            continue
                                        if mop.state is not None:
                                            mop.state = _strip_drop_from_state(mop.state, op)
                                        new_ops.append(mop)

                                    ob.ops = new_ops

                                changed = True
                                continue

            i += 1

    # Pass 2: 2-arm diamond phi self-stores (`b_self: LoadField(obj, off)` + `b_other: val` -> `phi` -> `StoreField`).
    order = graph.reachable()
    for b_join in order:
        if len(b_join.preds) != 2 or not b_join.ops:
            continue
        sf = b_join.ops[0]
        if not (isinstance(sf, StoreField) and sf.keeps and not sf.fresh and sf.owned and sf.state is not None):
            continue
        p_val = sf.args[1]
        if not isinstance(p_val, Phi) or p_val not in b_join.phis or len(p_val.incoming) != 2:
            continue
        # Ensure `p_val` is ONLY used by `sf` (and `sf.state`).
        p_other = False
        for ob in order:
            if any(v is p_val for phi in ob.phis for v in phi.incoming):
                p_other = True
                break

            for mop in ob.ops:
                if mop is sf:
                    continue

                if any(v is p_val for v in mop.operands()):
                    p_other = True
                    break

            if p_other or (ob.term is not None and any(v is p_val for v in ob.term.operands())):
                p_other = True
                break

        if p_other:
            continue

        # Identify which predecessor supplies the self-load `LoadField(obj, sf.offset)`.
        self_idx = -1
        for k in (0, 1):
            inc = p_val.incoming[k]
            pred = b_join.preds[k]
            if (
                    isinstance(inc, LoadField) and inc.landing is None and not inc.cold_attr and
                    not inc.keys_version and inc.offset == sf.offset and
                    _strip_dup(inc.args[0]) is _strip_dup(sf.args[0]) and
                    isinstance(pred.term, Jump) and pred.term.target is b_join and
                    pred.ops and pred.ops[-1] is inc
            ):
                # Ensure `inc` has no other uses anywhere except `p_val`.
                inc_other = False
                for ob in order:
                    for phi in ob.phis:
                        if phi is p_val:
                            continue

                        if any(v is inc for v in phi.incoming):
                            inc_other = True
                            break

                    if inc_other:
                        break

                    for mop in ob.ops:
                        if mop is inc:
                            continue

                        if any(v is inc for v in mop.operands()):
                            inc_other = True
                            break

                    if inc_other or (ob.term is not None and any(v is inc for v in ob.term.operands())):
                        inc_other = True
                        break

                if not inc_other:
                    self_idx = k
                    break

        if self_idx < 0:
            continue
        other_idx = 1 - self_idx
        b_self = b_join.preds[self_idx]
        b_other = b_join.preds[other_idx]
        v_other = p_val.incoming[other_idx]
        if not (isinstance(b_other.term, Jump) and b_other.term.target is b_join):
            continue

        # Ensure `sf.args[0]` (`obj`) and all values in `sf.state` (except `p_val`) are available at `b_other`
        # (specifically not defined by another phi in `b_join`!).
        join_phis = set(b_join.phis)
        if sf.args[0] in join_phis:
            continue
        if any(v in join_phis and v is not p_val for v in sf.state.values()):
            continue

        # Rewrite:
        # - `b_self`: delete trailing `LoadField`, emit `v_null = Null`.
        # - `b_other`: emit `sf_other = StoreField(obj, v_other)` with `sf.state.replaced({p_val: v_other})`.
        # - `b_join`: replace `p_val` with `sf_phi = phi(v_null, sf_other)`, delete `sf`, replace `sf -> sf_phi`.
        b_self.ops.pop()
        v_null = ta.cast(Op, graph.add(Null()))
        b_self.ops.append(v_null)
        sf_other = ta.cast(Op, graph.add(StoreField(
            instr=sf.instr,
            offset=sf.offset,
            version=sf.version,
            attr=sf.attr,
            slot=sf.slot,
            fresh=sf.fresh,
            keeps=sf.keeps,
            owned=sf.owned,
            consumed=sf.consumed,
            rep=sf.rep,
            state=sf.state.replaced({p_val: v_other}),
            args=[sf.args[0], v_other],
        )))
        b_other.ops.append(sf_other)
        inc_pair: list[Value] = [v_null, sf_other] if self_idx == 0 else [sf_other, v_null]
        sf_phi = ta.cast(Phi, graph.add(Phi(incoming=inc_pair, rep=Rep.REF)))
        b_join.phis = [sf_phi if phi is p_val else phi for phi in b_join.phis]
        del b_join.ops[0]
        graph.replace({sf: sf_phi})
        changed = True

    return changed


def _cache_loop_scalar_fields(graph: Graph) -> bool:
    """
    Write-through loop-carried unboxed field register caching (B2):
    For a single-header, single-preheader, non-clobbering DAG-bodied loop (no nested inner loops), when a
    loop-invariant guarded object `obj` has a scalar field `(obj, off)` that is both read via fused
    `(LoadField -> UnboxInt/UnboxFloat -> Close)` and written via `StoreField(obj, off, val)` inside the loop:
    - Load & unbox `(obj, off)` once in `pre`.
    - Thread the unboxed machine `int`/`float` value in a loop-carried SSA `Phi` (updating on each write-through
      `StoreField(obj, off, val)`).
    - Delete every fused `(LoadField(obj, off) -> Unbox* -> Close)` in the loop body!
    Because every `StoreField` still writes through to the heap object, cold deopts/exceptions always see the
    exact up-to-date field without any frame-state flush overhead.
    """

    if graph.observed:
        return False
    order = graph.reachable()
    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}
    loops = _natural_loops(order, idom)

    where: dict[Value, Block] = {}
    for b in order:
        for phi in b.phis:
            where[phi] = b
        for op in b.ops:
            where[op] = b

    changed = False
    for header, body in sorted(loops.items(), key=lambda kv: -len(kv[1])):
        outside = [p for p in header.preds if p in index and p not in body]
        if len(outside) != 1:
            continue
        pre = outside[0]
        if not isinstance(pre.term, Jump) or not all(_dominates(idom, header, b) for b in body):
            continue
        nc_ok, back_edges = _is_non_clobbering_loop(body)
        if not nc_ok:
            continue
        # Require `body` to be a DAG except for back-edges to `header` (no inner loops).
        body_rpo = sorted(body, key=lambda b: index[b])
        if body_rpo[0] is not header:
            continue
        seen_rpo: set[Block] = {header}
        dag_ok = True
        for b in body_rpo[1:]:
            if not b.preds or any(p not in seen_rpo for p in b.preds):
                dag_ok = False
                break

            seen_rpo.add(b)

        if not dag_ok:
            continue
        if any(isinstance(op, DeleteField) for b in body for op in b.ops):
            continue

        entry = _entry_state(graph, header)
        if entry is None or entry.instr.offset in graph.despecialized:
            continue
        way = header.preds.index(pre)
        entry = entry.replaced({phi: phi.incoming[way] for phi in header.phis})
        if any(where.get(v) in body or v not in where for v in entry.values()):
            continue

        _, _, _, guarded_types = _entry_facts(graph, idom, pre)

        # Find candidate `(base_obj, offset)` pairs that have BOTH:
        # - at least one fused `(LoadField -> UnboxInt|UnboxFloat -> Close)` on loop-invariant guarded `obj`
        # - at least one `StoreField` at `offset`, and ALL `StoreField`s at `offset` target the SAME `base_obj`.
        loads_by_key: dict[tuple[Value, int], list[tuple[Block, LoadField, Op, Op, list[Op]]]] = {}
        stores_by_off: dict[int, list[tuple[Block, StoreField]]] = {}
        for b in body_rpo:
            for j, op in enumerate(b.ops):
                if isinstance(op, StoreField):
                    stores_by_off.setdefault(op.offset, []).append((b, op))

                elif (
                        isinstance(op, LoadField) and op.landing is None and
                        not op.cold_attr and not op.keys_version
                ):
                    obj = op.args[0]
                    if obj in where and where[obj] not in body and obj in guarded_types:
                        fused = _find_fused_unbox(b, j, op, order)
                        if fused is not None and isinstance(fused[0], (UnboxInt, UnboxFloat)):
                            loads_by_key.setdefault((_strip_dup(obj), op.offset), []).append(
                                (b, op, fused[0], fused[1], fused[2]))

        # Also collect dominating `(base_obj, off) -> unbox_val` for `LoadField`s in `body` so a `StoreField`
        # storing `LoadField(other, off2)` can reuse an already-computed `UnboxFloat`/`UnboxInt` (zero extra unbox!).
        dom_unbox_by_field: dict[tuple[Block, Value, int, type], Value] = {}
        for b in body_rpo:
            for j, op in enumerate(b.ops):
                if isinstance(op, LoadField) and op.landing is None and not op.cold_attr and not op.keys_version:
                    for k in range(j + 1, len(b.ops)):
                        uop = b.ops[k]
                        if isinstance(uop, (UnboxInt, UnboxFloat)) and not getattr(uop, 'maybe_null', False) and \
                                uop.args[0] is op:
                            dom_unbox_by_field[(b, _strip_dup(op.args[0]), op.offset, type(uop))] = uop
                            break

        split_orig: dict[Block, Block] = {}
        for (base_obj, off), load_list in loads_by_key.items():
            st_list = stores_by_off.get(off)
            if not st_list:
                continue
            # All StoreFields at `off` in `body` must target the exact same `base_obj`!
            if any(_strip_dup(sf.args[0]) is not base_obj for _, sf in st_list):
                continue
            # All fused unboxes must have the same type (`UnboxFloat` or `UnboxInt`).
            unbox_cls = type(load_list[0][2])
            if any(type(u) is not unbox_cls for _, _, u, _, _ in load_list):
                continue
            want_rep = Rep.FLOAT if unbox_cls is UnboxFloat else Rep.INT
            box_cls = BoxFloat if unbox_cls is UnboxFloat else BoxInt

            # Verify every `StoreField` can produce a `want_rep` value cleanly.
            st_sources: dict[StoreField, tuple[str, Value]] = {}
            st_ok = True
            for sb, sf in st_list:
                val = sf.args[1]
                if isinstance(val, box_cls):
                    st_sources[sf] = ('direct', val.args[0])
                    continue

                if isinstance(val, LoadField) and val.landing is None and not val.cold_attr and not val.keys_version:
                    # Check if a dominating block already unboxed `(val.args[0], val.offset)` with no intervening store.
                    reused: Value | None = None
                    cur_d: Block | None = sb
                    while cur_d is not None and cur_d in body:
                        cand_u = dom_unbox_by_field.get((cur_d, _strip_dup(val.args[0]), val.offset, unbox_cls))
                        if cand_u is not None:
                            reused = cand_u
                            break

                        cur_d = idom.get(cur_d)

                    if reused is not None:
                        st_sources[sf] = ('direct', reused)
                        continue

                if sf.state is not None:
                    st_sources[sf] = ('unbox_before_sf', val)
                else:
                    st_ok = False
                    break

            if not st_ok:
                continue

            # Pick a representative `LoadField` to clone into `pre` for initial load.
            rep_lf = load_list[0][1]
            obj_val = rep_lf.args[0]
            if obj_val not in where or where[obj_val] in body:
                continue

            # Emit preheader load + unbox + close!
            lf0 = ta.cast(Op, graph.add(LoadField(
                offset=rep_lf.offset,
                valid_offset=rep_lf.valid_offset,
                managed_dict=rep_lf.managed_dict,
                attr=rep_lf.attr,
                has_default=rep_lf.has_default,
                default=rep_lf.default,
                state=entry,
                args=[obj_val],
            )))
            u0 = ta.cast(Op, graph.add(unbox_cls(args=[lf0], state=_with_drop(entry, lf0))))
            cl0 = ta.cast(Op, graph.add(Close(args=[lf0])))
            pre.ops.extend((lf0, u0, cl0))
            where[lf0] = pre
            where[u0] = pre
            where[cl0] = pre

            def _split_critical_preds(blk: Block) -> None:
                for pi, p in enumerate(list(blk.preds)):
                    if len(p.successors()) <= 1:
                        continue
                    t = p.term
                    edge = graph.new_block('edge')
                    edge.loop = blk.loop
                    edge.preds = [p]
                    edge.term = Jump(target=blk)
                    if isinstance(t, Branch):
                        if t.then is blk:
                            t.then = edge

                        elif t.orelse is blk:
                            t.orelse = edge

                        else:
                            continue

                    elif isinstance(t, ForIter):
                        if t.body is blk:
                            t.body = edge

                        elif t.exhausted is blk:
                            t.exhausted = edge

                        else:
                            continue

                    elif isinstance(t, Send):
                        if t.finished is blk:
                            t.finished = edge

                        elif t.yielded is blk:
                            t.yielded = edge

                        else:
                            continue

                    else:
                        continue

                    blk.preds[pi] = edge
                    split_orig[edge] = split_orig.get(p, p)

            # Thread SSA value through `body_rpo`!
            out_val: dict[Block, Value] = {}
            _split_critical_preds(header)
            hdr_phi = ta.cast(Phi, graph.add(Phi(incoming=[], rep=want_rep)))
            header.phis.append(hdr_phi)
            where[hdr_phi] = header

            load_map: dict[Op, tuple[Op, Op, list[Op]]] = {
                lf: (u, cl, sops) for _, lf, u, cl, sops in load_list
            }
            del_ops: set[Op] = set()
            repl: dict[Value, Value] = {}

            for b in body_rpo:
                if b is header:
                    cur_v: Value = hdr_phi
                else:
                    inc_vs = [out_val[split_orig.get(p, p)] for p in b.preds]
                    if all(v is inc_vs[0] for v in inc_vs):
                        cur_v = inc_vs[0]
                    else:
                        _split_critical_preds(b)
                        inc_vs = [out_val[split_orig.get(p, p)] for p in b.preds]
                        m_phi = ta.cast(Phi, graph.add(Phi(incoming=inc_vs, rep=want_rep)))
                        b.phis.append(m_phi)
                        where[m_phi] = b
                        cur_v = m_phi

                new_ops: list[Op] = []
                for op in b.ops:
                    if op in del_ops:
                        continue

                    if op in load_map:
                        u_old, cl_old, sops = load_map[op]
                        repl[u_old] = cur_v
                        for sop in sops:
                            if sop.state is not None:
                                sop.state = _replace_state_unboxed(sop.state, {op: cur_v})

                        del_ops.add(u_old)
                        del_ops.add(cl_old)
                        continue

                    if isinstance(op, StoreField) and op in st_sources:
                        kind_s, src_v = st_sources[op]
                        if kind_s == 'direct':
                            cur_v = src_v
                        else:
                            u_new = ta.cast(Op, graph.add(unbox_cls(args=[src_v], state=op.state)))
                            new_ops.append(u_new)
                            where[u_new] = b
                            cur_v = u_new

                    new_ops.append(op)

                b.ops = new_ops
                out_val[b] = cur_v

            hdr_phi.incoming = [u0 if p is pre else out_val[split_orig.get(p, p)] for p in header.preds]
            for be in back_edges:
                be.deopt_on_pending = True
            graph.replace(repl)
            changed = True

    return changed


class HoistInvariants(Pass):
    @property
    def name(self) -> str:
        return 'hoist-invariants'

    def run(self, graph: Graph) -> bool:
        changed = _eliminate_self_stores(graph)
        order = graph.reachable()
        idom = dominators(order)
        index = {b: i for i, b in enumerate(order)}
        loops = _natural_loops(order, idom)

        where: dict[Value, Block] = {}
        for b in order:
            for phi in b.phis:
                where[phi] = b
            for op in b.ops:
                where[op] = b

        # (outermost first: an invariant goes as far out as it can in one step)
        for header, body in sorted(loops.items(), key=lambda kv: -len(kv[1])):
            outside = [p for p in header.preds if p in index and p not in body]
            if len(outside) != 1:
                continue
            pre = outside[0]
            if not isinstance(pre.term, Jump) or not all(_dominates(idom, header, b) for b in body):
                continue
            entry = _entry_state(graph, header)
            if entry is None or entry.instr.offset in graph.despecialized:
                continue  # (... or code made before kept leaving at the loop's first instruction)
            way = header.preds.index(pre)
            entry = entry.replaced({phi: phi.incoming[way] for phi in header.phis})
            if any(where.get(v) in body or v not in where for v in entry.values()):
                continue

            non_null, imm_types, tuple_lens, guarded_types = _entry_facts(graph, idom, pre)
            back_edge_blks = [b for b in body if header in b.successors()]
            nc_ok, back_edges = (False, []) if graph.observed else _is_non_clobbering_loop(body)
            is_for_iter_loop = isinstance(header.term, ForIter)

            has_delete_field = any(isinstance(op, DeleteField) for b in body for op in b.ops)
            stored_offsets = {op.offset for b in body for op in b.ops if isinstance(op, StoreField)}
            has_dict_mut = any(isinstance(op, _DICT_MUT_OPS) for b in body for op in b.ops)
            has_list_mut = any(isinstance(op, _LIST_MUT_OPS) for b in body for op in b.ops)
            has_set_mut = any(isinstance(op, _SET_MUT_OPS) for b in body for op in b.ops)
            has_call_c = any(isinstance(op, CallC) for b in body for op in b.ops)

            made: dict[tuple[ta.Any, ...], Op] = {}
            repl: dict[Value, Value] = {}
            used_nc_hoist = False
            skipped_guard_types: set[Value] = set()

            for b in sorted(body, key=lambda b: index[b]):
                doms_all_be = bool(back_edge_blks) and all(_dominates(idom, b, beb) for beb in back_edge_blks)
                skip_ops: set[Op] = set()
                kept: list[Op] = []
                for j, op in enumerate(b.ops):
                    if op in skip_ops:
                        continue

                    # 1. Fused `(LoadTupleItem|TupleItem|LoadField|ReadGlobal) -> Unbox* -> Close`
                    if doms_all_be and isinstance(op, (LoadTupleItem, TupleItem)):
                        arg = op.args[0]
                        t_ok = (
                            arg in where and where[arg] not in body and
                            imm_types.get(arg) is tuple and
                            (isinstance(op, LoadTupleItem) or op.index < tuple_lens.get(arg, -1))
                        )
                        if t_ok and (fused := _find_fused_unbox(b, j, op, order)) is not None:
                            u_op, cl_op, sops = fused
                            fkey: tuple[ta.Any, ...] = ('tuple_unbox', arg, op.index, type(u_op))
                            first = made.get(fkey)
                            if first is None:
                                if isinstance(op, LoadTupleItem):
                                    op.state = entry
                                u_op.state = _with_drop(entry, op)
                                new_cl = ta.cast(Op, graph.add(Close(args=[op])))
                                pre.ops.extend((op, u_op, new_cl))
                                where[op] = pre
                                where[u_op] = pre
                                where[new_cl] = pre
                                made[fkey] = u_op
                                target_u: Value = u_op
                            else:
                                repl[u_op] = first
                                target_u = first

                            for sop in sops:
                                if sop.state is not None:
                                    sop.state = _replace_state_unboxed(sop.state, {op: target_u})

                            skip_ops.add(u_op)
                            skip_ops.add(cl_op)
                            changed = True
                            continue

                    if nc_ok and doms_all_be and isinstance(op, LoadField):
                        arg = op.args[0]
                        is_cell_load = (
                            op.offset == _CELL_REF and not op.attr and op.valid_offset == 0 and (
                                isinstance(arg, LoadLocal) or
                                (isinstance(arg, Const) and isinstance(arg.obj, types.CellType))
                            )
                        )
                        lf_ok = (
                            op.landing is None and not op.cold_attr and not op.keys_version and
                            arg in where and where[arg] not in body and
                            ((arg in guarded_types and arg not in skipped_guard_types) or is_cell_load) and
                            not has_delete_field and op.offset not in stored_offsets
                        )
                        if lf_ok and (fused := _find_fused_unbox(b, j, op, order)) is not None:
                            u_op, cl_op, sops = fused
                            if is_for_iter_loop or not _feeds_loop_exit(u_op, body):
                                fkey = ('field_unbox', arg, op.offset, type(u_op))
                                first = made.get(fkey)
                                if first is None:
                                    op.state = entry
                                    u_op.state = _with_drop(entry, op)
                                    new_cl = ta.cast(Op, graph.add(Close(args=[op])))
                                    pre.ops.extend((op, u_op, new_cl))
                                    where[op] = pre
                                    where[u_op] = pre
                                    where[new_cl] = pre
                                    made[fkey] = u_op
                                    target_u = u_op
                                else:
                                    repl[u_op] = first
                                    target_u = first

                                for sop in sops:
                                    if sop.state is not None:
                                        sop.state = _replace_state_unboxed(sop.state, {op: target_u})

                                skip_ops.add(u_op)
                                skip_ops.add(cl_op)
                                used_nc_hoist = True
                                changed = True
                                continue

                    if nc_ok and doms_all_be and isinstance(op, ReadGlobal) and not has_dict_mut:
                        if (fused := _find_fused_unbox(b, j, op, order)) is not None:
                            u_op, cl_op, sops = fused
                            if is_for_iter_loop or not _feeds_loop_exit(u_op, body):
                                fkey = ('global_unbox', id(op.globals), id(op.builtins), op.global_name, type(u_op))
                                first = made.get(fkey)
                                if first is None:
                                    op.state = entry
                                    u_op.state = _with_drop(entry, op)
                                    new_cl = ta.cast(Op, graph.add(Close(args=[op])))
                                    pre.ops.extend((op, u_op, new_cl))
                                    where[op] = pre
                                    where[u_op] = pre
                                    where[new_cl] = pre
                                    made[fkey] = u_op
                                    target_u = u_op
                                else:
                                    repl[u_op] = first
                                    target_u = first

                                for sop in sops:
                                    if sop.state is not None:
                                        sop.state = _replace_state_unboxed(sop.state, {op: target_u})

                                skip_ops.add(u_op)
                                skip_ops.add(cl_op)
                                used_nc_hoist = True
                                changed = True
                                continue

                    # 2. Single-op hoisting (unconditional immutable + non-clobbering mutable guards/lengths)
                    key: tuple[ta.Any, ...] | None = None
                    needs_state = True
                    nc_needed = False

                    if isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and not getattr(op, 'maybe_null', False):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (type(op), arg)

                    elif isinstance(op, GuardIs):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (GuardIs, arg, id(op.obj))

                    elif isinstance(op, GuardType) and op.cls in IMMUTABLE_TYPES:
                        arg = op.args[0]
                        if arg in where and where[arg] not in body and arg in non_null:
                            key = (GuardType, arg, id(op.cls), op.version)

                    elif isinstance(op, Length) and op.kind in _IMMUTABLE_LEN_KINDS:
                        arg = op.args[0]
                        if arg in where and where[arg] not in body and imm_types.get(arg) is op.kind:
                            key = (Length, arg, op.kind)

                    elif isinstance(op, IntToFloat):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (IntToFloat, arg)
                            needs_state = False

                    elif nc_ok and doms_all_be:
                        if isinstance(op, GuardType):
                            arg = op.args[0]
                            prev_gt = guarded_types.get(arg)
                            if (
                                    arg in where and where[arg] not in body and arg in non_null and
                                    (prev_gt is None or prev_gt == (op.cls, op.version))
                            ):
                                key = (GuardType, arg, id(op.cls), op.version)
                                nc_needed = True
                            else:
                                skipped_guard_types.add(arg)

                        elif isinstance(op, GuardClassVersion):
                            arg = op.args[0]
                            if arg in where and where[arg] not in body and arg in non_null:
                                key = (GuardClassVersion, arg, op.version)
                                nc_needed = True

                        elif isinstance(op, GuardFunction):
                            key = (
                                GuardFunction, id(op.func), op.version, id(op.code),
                                id(op.defaults) if op.defaults is not None else 0,
                                id(op.kwdefaults) if op.kwdefaults is not None else 0,
                                op.own,
                            )
                            nc_needed = True

                        elif isinstance(op, GuardGlobal) and not has_dict_mut:
                            key = (GuardGlobal, id(op.globals), id(op.builtins), op.global_name, id(op.obj))
                            nc_needed = True

                        elif isinstance(op, GuardUnshadowed) and not has_delete_field:
                            arg = op.args[0]
                            gt_info = guarded_types.get(arg)
                            if (
                                    arg in where and where[arg] not in body and
                                    gt_info is not None and gt_info[0] is op.cls and
                                    arg not in skipped_guard_types
                            ):
                                key = (
                                    GuardUnshadowed, arg, id(op.cls), op.keys_version,
                                    op.valid_offset, op.attr if op.managed_dict else '',
                                )
                                nc_needed = True

                        elif isinstance(op, GuardNoDict) and not has_delete_field:
                            arg = op.args[0]
                            if arg in where and where[arg] not in body and arg in guarded_types and \
                                    arg not in skipped_guard_types:
                                key = (GuardNoDict, arg, op.offset)
                                nc_needed = True

                        elif isinstance(op, Length):
                            arg = op.args[0]
                            mut_ok = (
                                (op.kind is list and not has_list_mut) or
                                (op.kind is dict and not has_dict_mut) or
                                (op.kind is set and not has_set_mut) or
                                (op.kind is bytearray and not has_call_c)
                            )
                            if mut_ok and arg in where and where[arg] not in body and imm_types.get(arg) is op.kind:
                                key = (Length, arg, op.kind)
                                nc_needed = True

                    if key is None:
                        if isinstance(op, GuardType):
                            skipped_guard_types.add(op.args[0])
                        kept.append(op)
                        continue

                    first = made.get(key)
                    if first is None:
                        made[key] = op
                        if needs_state:
                            op.state = entry
                        pre.ops.append(op)
                        where[op] = pre
                        if isinstance(op, GuardType):
                            guarded_types[op.args[0]] = (op.cls, op.version)
                            if op.cls in IMMUTABLE_TYPES:
                                imm_types[op.args[0]] = op.cls

                        elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)):
                            imm_types[op.args[0]] = int if isinstance(op, UnboxInt) else float

                    elif op.rep is not None:
                        repl[op] = first

                    if nc_needed:
                        used_nc_hoist = True
                    changed = True

                b.ops = kept

            if used_nc_hoist:
                for be in back_edges:
                    be.deopt_on_pending = True

            graph.replace(repl)

        if _cache_loop_scalar_fields(graph):
            changed = True
        return changed


HoistUnboxes = HoistInvariants
