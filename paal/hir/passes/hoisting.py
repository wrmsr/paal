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
import array
import types
import typing as ta

from ...cpy.layout import array_layout
from ...cpy.layout import bytearray_layout
from ...cpy.layout import object_layout
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.graphs import Yield
from ..ir.graphs import dominators
from ..ir.ops import MEMBER_BYTE_SIZES
from ..ir.ops import AllocInstance
from ..ir.ops import ArrayAppendInt
from ..ir.ops import ArrayBuf
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import ArrayCacheSuspend
from ..ir.ops import ArrayDoubleItem
from ..ir.ops import ArrayIntItem
from ..ir.ops import ArrayLen
from ..ir.ops import ArrayPopInt
from ..ir.ops import ArrayUnlock
from ..ir.ops import BackEdge
from ..ir.ops import BoolOf
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildDict
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildEmptySet
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import ByteArrayExtend
from ..ir.ops import ByteArrayItem
from ..ir.ops import ByteArraySlice
from ..ir.ops import BytesConcat
from ..ir.ops import BytesEqual
from ..ir.ops import BytesItem
from ..ir.ops import BytesSlice
from ..ir.ops import BytesSliceToInt
from ..ir.ops import BytesToInt
from ..ir.ops import Call
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallLruCache
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import CheckBreaker
from ..ir.ops import Chr
from ..ir.ops import Close
from ..ir.ops import Compare
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import ContainsDictInt
from ..ir.ops import ContainsListInt
from ..ir.ops import ContainsSetInt
from ..ir.ops import CopyFreeVars
from ..ir.ops import DeleteField
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictIterVal
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import FloatAbs
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import FloatNeg
from ..ir.ops import FloatSqrt
from ..ir.ops import FloatToInt
from ..ir.ops import FloatTrig
from ..ir.ops import Generic
from ..ir.ops import GetIter
from ..ir.ops import GuardCell
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardTupleLen
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import GuardVersionSet
from ..ir.ops import IntArithObj
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IntToStr
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsSubclass
from ..ir.ops import IsTypeVersion
from ..ir.ops import Item
from ..ir.ops import IterItem
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListRepeat
from ..ir.ops import ListReversePrefix
from ..ir.ops import ListToTuple
from ..ir.ops import LoadField
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadLocal
from ..ir.ops import LoadMember
from ..ir.ops import LoadStack
from ..ir.ops import LoadTupleItem
from ..ir.ops import MakeBoundMethod
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import RangeIdx
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import Resumed
from ..ir.ops import SetAdd
from ..ir.ops import SetAndLen
from ..ir.ops import SetBinop
from ..ir.ops import SetDiscard
from ..ir.ops import SetFuncAttr
from ..ir.ops import SetIorSub
from ..ir.ops import SetIsDisjoint
from ..ir.ops import StoreArrayDouble
from ..ir.ops import StoreArrayInt
from ..ir.ops import StoreByteArrayItem
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import StoreListSlice
from ..ir.ops import StoreLocal
from ..ir.ops import StoreMember
from ..ir.ops import StrConcat
from ..ir.ops import StrEqual
from ..ir.ops import StrOrdItem
from ..ir.ops import StrRepeat
from ..ir.ops import StrSlice
from ..ir.ops import StructCheckOffset
from ..ir.ops import StructPack
from ..ir.ops import StructPackInto
from ..ir.ops import StructUnpackByteArray
from ..ir.ops import StructUnpackBytes
from ..ir.ops import SwapLocal
from ..ir.ops import Truth
from ..ir.ops import TupleConcat
from ..ir.ops import TupleItem
from ..ir.ops import TupleSlice
from ..ir.ops import TupleSplice
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
from ..ir.ops import UnboxNumber
from ..ir.ops import UnpackItem
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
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
from ..lifting.tracking import NO_FINALIZER
from .base import Pass
from .guards import is_non_clobbering


##


_NON_NULL_DEFS = (
    AllocInstance,
    BoxBool,
    BoxFloat,
    BoxInt,
    BuildDict,
    BuildEmptyDict,
    BuildEmptySet,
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
    SetIorSub,
    StrConcat,
    StrRepeat,
    StrSlice,
    StructPack,
    ByteArraySlice,
    ListToTuple,
    TupleConcat,
    TupleItem,
    TupleSlice,
    TupleSplice,
    TypeOf,
    UnpackItem,
    VirtualDictIter,
    VirtualSetIter,
    VirtualEnumIter,
    VirtualRangeIter,
    VirtualDict,
    VirtualList,
    VirtualRecord,
    VirtualSeqIter,
    VirtualTupleIter,
    WeakrefGet,
    WeakrefNew,
)

# Ops whose execution already dereferences args[0] (proving args[0] non-null on dominated paths).
_PROVES_NON_NULL_ARG0 = (
    GuardType,
    GuardVersionSet,
    GuardCFunction,
    GuardFieldIs,
    GuardListOrTuple,
    GuardNonNull,
    IntArithObj,
    ListRepeat,
    StrRepeat,
    ByteArrayItem,
    StoreByteArrayItem,
    ByteArraySlice,
    StructPackInto,
    StructCheckOffset,
    StructUnpackBytes,
    StructUnpackByteArray,
    ListToTuple,
    TupleSlice,
    TupleConcat,
    TupleSplice,
    LoadField,
    LoadMember,
    LoadTupleItem,
    StoreMember,
    SetAdd,
    SetAndLen,
    SetBinop,
    SetDiscard,
    SetIorSub,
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
    VirtualSetIter,
)

_VIRTUAL_ITERS = (
    VirtualSeqIter,
    VirtualRangeIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
    VirtualSetIter,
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
    SetIorSub,
    CallC,
)
_ARRAY_MUT_OPS = (
    ArrayAppendInt,
    ArrayPopInt,
    CallC,
)
_CELL_REF = object_layout().cell_ref_offset
_ARR = array_layout()
_BA = bytearray_layout()

# Ops that only borrow REF operands (never steal, store into heap/locals, or retain beyond the op).
_BORROW_ONLY_OPS: tuple[type[Op], ...] = (
    ArrayBuf,
    ArrayLen,
    ArrayDoubleItem,
    ArrayIntItem,
    StoreArrayDouble,
    StoreArrayInt,
    ArrayAppendInt,
    ArrayPopInt,
    BoolOf,
    ByteArrayExtend,
    ByteArrayItem,
    ByteArraySlice,
    StoreByteArrayItem,
    StrRepeat,
    ListToTuple,
    TupleSlice,
    TupleConcat,
    TupleSplice,
    BytesConcat,
    BytesEqual,
    BytesItem,
    BytesSlice,
    BytesSliceToInt,
    BytesToInt,
    StructPack,
    StructPackInto,
    StructCheckOffset,
    StructUnpackBytes,
    StructUnpackByteArray,
    Contains,
    ContainsDictInt,
    ContainsListInt,
    ContainsSetInt,
    DictGet,
    DictItem,
    GuardClassVersion,
    GuardCFunction,
    GuardFieldIs,
    GuardIs,
    GuardListOrTuple,
    GuardNoDict,
    GuardNonNull,
    GuardTupleLen,
    GuardType,
    GuardUnshadowed,
    GuardVersionSet,
    IsNone,
    IsSame,
    IsTypeVersion,
    Item,
    Length,
    LoadField,
    LoadMember,
    LoadTupleItem,
    StoreMember,
    StrEqual,
    StrOrdItem,
    Truth,
    TupleItem,
    UnboxFloat,
    UnboxInt,
    UnboxIntIndex,
    UnboxNumber,
)

_HOIST_INT_BINOPS = frozenset({
    'add',
    'sub',
    'mul',
    'and',
    'or',
    'xor',
    'lshift',
    'rshift',
})
_HOIST_FLOAT_BINOPS = frozenset({
    'add',
    'sub',
    'mul',
})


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
    'LOAD_COMMON_CONSTANT',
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


_PURE_HEADER_OPS = (
    BoolOf,
    Const,
    ConstBool,
    ConstFloat,
    ConstInt,
    FloatBinary,
    FloatCompare,
    IntBinary,
    IntCompare,
    IntToFloat,
    IsNone,
    IsSame,
    TypeOf,
)

_PURE_SUCC_SCAN_OPS = (
    *_PURE_HEADER_OPS,
    LoadLocal,
)


def _synth_pure_header_state(graph: Graph, header: Block, first_instr: ta.Any) -> FrameState | None:
    """
    Synthesize the entry `FrameState` at `first_instr` for a purely unboxed loop header (e.g. `while i < n:` where
    `header` contains only pure `IntCompare`/`Branch` ops with `state is None`). Requires `first_instr.stack_depth == 0`
    and recovers `(pending, live)` from an exclusive successor before any local mutation.
    """

    if first_instr.stack_depth != 0 or first_instr.opinfo.name == 'RESUME':
        return None
    if not isinstance(header.term, (Branch, Jump)) or getattr(header.term, 'state', None) is not None:
        return None
    if not all(isinstance(op, _PURE_HEADER_OPS) and op.state is None for op in header.ops):
        return None

    header_ops = set(header.ops)
    cand: FrameState | None = None
    seen_ops: set[Op] = set(header_ops)
    path_blocks: list[Block] = [header]

    # Walk pure single-pred successors through both `Jump` and `Branch` (e.g. `while a < b and c < d:`) to locate
    # the first state-bearing op whose pending/live sets mirror `header`'s entry state.
    queue: list[tuple[Block, list[Block], set[Op]]] = []
    for succ in header.successors():
        if len(succ.preds) == 1 and not succ.phis:
            queue.append((succ, [header], set(header_ops)))

    visited: set[Block] = {header}
    while queue:
        cur, cur_path, cur_ops = queue.pop(0)
        if cur in visited:
            continue
        visited.add(cur)
        local_ops = set(cur_ops)
        aborted = False
        found: FrameState | None = None
        for op in cur.ops:
            if op.state is not None:
                found = op.state
                break
            if not isinstance(op, _PURE_SUCC_SCAN_OPS):
                aborted = True
                break
            local_ops.add(op)
        if aborted:
            continue
        if found is None:
            tstate = getattr(cur.term, 'state', None)
            if tstate is not None:
                found = tstate
        if found is not None:
            if found.callee is None:
                cand = found
                seen_ops = local_ops
                path_blocks = cur_path
                break
            continue
        if isinstance(cur.term, (Jump, Branch)):
            next_path = [*cur_path, cur]
            for nxt in cur.successors():
                if len(nxt.preds) == 1 and not nxt.phis and nxt not in visited:
                    queue.append((nxt, next_path, local_ops))

    if cand is None:
        return None
    if (
            any(v in seen_ops for _, v in cand.pending) or
            any(v in seen_ops for _, v in cand.live) or
            any(v in seen_ops for v in cand.drops)
    ):
        return None

    # Cross-check sibling exclusive successors of every pure block on the chain so no pending local materialized
    # only on an exit arm can be missed.
    pend_idxs = {idx for idx, _ in cand.pending}
    checked_siblings: set[Block] = set(path_blocks)
    for pblk in path_blocks:
        for other in pblk.successors():
            if other in checked_siblings or len(other.preds) != 1 or other.phis:
                continue
            checked_siblings.add(other)
            mutated: set[int] = set()
            for op in other.ops:
                if isinstance(op, MaterializeLocal):
                    if op.index not in mutated and op.index not in pend_idxs:
                        return None
                    mutated.add(op.index)
                    continue
                if isinstance(op, (StoreLocal, SwapLocal)):
                    mutated.add(op.index)
                    continue
                if op.state is not None:
                    if not mutated and op.state.callee is None:
                        if {idx for idx, _ in op.state.pending} != pend_idxs:
                            return None
                    break
                if not isinstance(op, _PURE_SUCC_SCAN_OPS):
                    break

    return graph.arena.alloc(FrameState, first_instr, (), cand.pending, cand.live, cand.drops, None)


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
    if state is None:
        return _synth_pure_header_state(graph, header, block.instrs[0])
    if state.callee is not None:
        return None
    target = state.instr.offset
    for instr in block.instrs:
        if instr.offset == target:
            return state
        if instr.opinfo.name not in _PURE_HEADER_PREFIX:
            return None

    return None


_IMMUTABLE_LEN_KINDS = frozenset({
    tuple,
    str,
    bytes,
    frozenset,
    frozendict,
})


class _EntryFacts(ta.NamedTuple):
    non_null: set[Value]
    mm_types: dict[Value, type]
    tuple_lens: dict[Value, int]
    guarded_types: dict[Value, tuple[type, int]]
    guarded_vsets: set[Value]


def _entry_facts(
        graph: Graph,
        idom: dict[Block, Block | None],
        block: Block,
        deleted_locals: ta.AbstractSet[int] = frozenset(),
) -> _EntryFacts:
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
    non_null: set[Value] = set()
    imm_types: dict[Value, type] = {}
    tuple_lens: dict[Value, int] = {}
    guarded_types: dict[Value, tuple[type, int]] = {}
    guarded_vsets: set[Value] = set()
    bound_locals: set[int] = {i for i in range(total_args) if i not in deleted_locals}
    for b in reversed(chain):
        for phi in b.phis:
            if phi.type is not None and phi.type in IMMUTABLE_TYPES:
                imm_types[phi] = phi.type

        for op in b.ops:
            if not is_non_clobbering(op):
                guarded_types.clear()
                guarded_vsets.clear()
            if op.type is not None and op.type in IMMUTABLE_TYPES:
                imm_types[op] = op.type

            if isinstance(op, _NON_NULL_DEFS):
                non_null.add(op)

            elif isinstance(op, LoadLocal) and op.index in bound_locals:
                non_null.add(op)

            elif isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                if op.index not in deleted_locals:
                    bound_locals.add(op.index)

            elif isinstance(op, Generic) and op.instr.opinfo.name == 'DELETE_FAST':
                bound_locals.discard(op.instr.oparg)

            elif isinstance(op, Dup):
                if op.args[0] in non_null:
                    non_null.add(op)
                if op.args[0] in imm_types:
                    imm_types[op] = imm_types[op.args[0]]
                if op.args[0] in guarded_types:
                    guarded_types[op] = guarded_types[op.args[0]]
                if op.args[0] in guarded_vsets:
                    guarded_vsets.add(op)

            elif isinstance(op, GuardType):
                non_null.add(op.args[0])
                guarded_types[op.args[0]] = (op.cls, op.version)
                if op.cls in IMMUTABLE_TYPES:
                    imm_types[op.args[0]] = op.cls

            elif isinstance(op, GuardVersionSet):
                non_null.add(op.args[0])
                guarded_vsets.add(op.args[0])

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
            guarded_vsets.clear()

    return _EntryFacts(
        non_null,
        imm_types,
        tuple_lens,
        guarded_types,
        guarded_vsets,
    )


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
                    not exact_unbox or
                    ob is not b or
                    not (idx < oj < i_kill) or
                    isinstance(op, Generic) or
                    (isinstance(op, Release) and op.observed) or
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


def _find_borrowed_tuple_unbox(
        b: Block,
        idx: int,
        src: Op,
        order: list[Block],
) -> tuple[Op, list[Op]] | None:
    """Variant of `_find_fused_unbox` for a `borrowed=True` `TupleItem`/`LoadTupleItem` (no trailing `Close`)."""

    unbox_op: Op | None = None
    i_unbox = -1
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
            else:
                return None

    if unbox_op is None:
        return None
    exact_unbox = isinstance(unbox_op, (UnboxInt, UnboxFloat))
    state_ops: list[Op] = []
    for ob in order:
        if any(v is src for phi in ob.phis for v in phi.incoming):
            return None

        for oj, op in enumerate(ob.ops):
            if op is src or op is unbox_op:
                continue
            if any(a is src for a in op.args):
                return None
            if op.state is not None and any(v is src for v in op.state.values()):
                if (
                    not exact_unbox or
                    ob is not b or
                    oj <= idx or
                    oj > i_unbox or
                    isinstance(op, Generic) or
                    (isinstance(op, Release) and op.observed) or
                    _state_has_ctor_inst(op.state, src) or
                    any(pv is src for _, pv in op.state.pending) or
                    any(lv is src for _, lv in op.state.live) or
                    any(e.value is src and e.local is not None for e in op.state.stack)
                ):
                    return None
                state_ops.append(op)

        if ob.term is not None and any(v is src for v in ob.term.operands()):
            return None

    return unbox_op, state_ops


def _find_fused_bool(
        b: Block,
        idx: int,
        src: Op,
        order: list[Block],
) -> tuple[BoolOf, Op | None] | None:
    """
    If `src` (`LoadField`/`ReadGlobal`/`DictItem`/`DictGet`) at `b.ops[idx]` is consumed ONLY by a single
    `BoolOf(src)` (and optional trailing `Close`/`Release(quiet)` of `src`) in `b`, with no other uses anywhere
    in the graph (except `BoolOf.state`), return `(bool_op, kill_op)`.
    """

    bool_op: BoolOf | None = None
    kill_op: Op | None = None
    for j in range(idx + 1, len(b.ops)):
        op = b.ops[j]
        if any(a is src for a in op.args):
            if bool_op is None and isinstance(op, BoolOf) and op.args[0] is src:
                bool_op = op

            elif bool_op is not None and kill_op is None and _is_single_kill(op, src):
                kill_op = op
                break

            else:
                return None

    if bool_op is None:
        return None

    for ob in order:
        if any(v is src for phi in ob.phis for v in phi.incoming):
            return None

        for op in ob.ops:
            if op is src or op is bool_op or op is kill_op:
                continue
            if any(v is src for v in op.operands()):
                return None

        if ob.term is not None and any(v is src for v in ob.term.operands()):
            return None

    return bool_op, kill_op


def _dict_hoist_key(k: Value) -> tuple[ta.Any, ...]:
    if isinstance(k, Const):
        if type(k.obj) in (str, int, bytes, bool):
            return ('const', type(k.obj), k.obj)
        if type(k.obj) is sentinel:
            return ('const_id', id(k.obj))
    return ('val', k)


def _is_pure_dict_key(k: Value, key_type: type | None, imm_types: dict[Value, type]) -> bool:
    if isinstance(k, Const):
        return type(k.obj) in (str, int, bytes, bool, sentinel)
    return (
        key_type in (str, int, sentinel) or
        imm_types.get(k) in (str, int, sentinel) or
        k.type in (str, int, sentinel)
    )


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


_IMMUTABLE_OB_TYPE_CLASSES: frozenset[type] = frozenset({
    int,
    float,
    bool,
    str,
    bytes,
    bytearray,
    tuple,
    list,
    dict,
    frozendict,
    set,
    frozenset,
    range,
    array.array,
    type(None),
})
_LOCAL_MUTATING_GENERIC_OPS: frozenset[str] = frozenset({
    'STORE_FAST',
    'STORE_FAST_LOAD_FAST',
    'STORE_FAST_STORE_FAST',
    'DELETE_FAST',
    'LOAD_LOCALS',
    'LOAD_FAST_AND_CLEAR',
    'STORE_DEREF',
    'DELETE_DEREF',
})
_FRAME_SAFE_CLOBBER_BARRIER_READS: tuple[type[Op], ...] = (
    LoadLocal,
    GuardType,
    ArrayBuf,
    ArrayLen,
    ArrayIntItem,
    StoreArrayInt,
    ArrayDoubleItem,
    StoreArrayDouble,
    ArrayAppendInt,
    ArrayPopInt,
)


def _is_frame_safe_loop(body: set[Block]) -> tuple[bool, list[BackEdge]]:
    """
    True when a loop body (which may contain Python calls or loud `Release`s) is safe for frame-guarded invariant
    hoisting (`LoadLocal` of non-written bound locals, immutable-`ob_type` `GuardType`, and non-escaping local
    `ArrayBuf`/`ArrayLen`): every clobbering op that can continue in the loop is followed by `GuardNoFrameObject`
    in the same block before any barrier read, `BackEdge`, or successor block, and no op mutates locals directly.
    """

    back_edges: list[BackEdge] = []
    for b in body:
        unverified_clobber = False
        for op in b.ops:
            if isinstance(op, BackEdge):
                if unverified_clobber:
                    return False, []
                back_edges.append(op)

            elif isinstance(op, GuardNoFrameObject):
                unverified_clobber = False

            elif isinstance(op, (CopyFreeVars, SetFuncAttr)):
                return False, []

            elif isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_MUTATING_GENERIC_OPS:
                return False, []

            elif is_non_clobbering(op) or (isinstance(op, Release) and op.quiet):
                if unverified_clobber and isinstance(op, _FRAME_SAFE_CLOBBER_BARRIER_READS):
                    return False, []

            else:
                unverified_clobber = True

        term = b.term

        if isinstance(term, (Return, Leave, Raise)):
            continue

        if unverified_clobber:
            return False, []

        if isinstance(term, (Jump, Branch)):
            continue

        if isinstance(term, ForIter):
            if (
                term.state.callee is None and
                len(term.state.stack) >= 2 and
                (
                    isinstance(term.state.stack[-2].value, _VIRTUAL_ITERS) or
                    (
                        isinstance(it := term.state.stack[-2].value, GetIter) and
                        it.kind in (range, list, tuple, str, bytes)
                    )
                )
            ):
                continue

        return False, []

    return True, back_edges


def _is_fresh_array_ctor(val: Value) -> bool:
    return (
        isinstance(val, (Call, CallC, CallBuiltin)) and
        bool(val.args) and
        isinstance(val.args[0], Const) and
        val.args[0].obj is array.array
    )


def _is_local_nonescaping_array(
        arr: Value,
        order: list[Block],
        body: set[Block],
        argcount: int,
) -> bool:
    """
    True when `arr` originates from a fresh `array.array(...)` call inside this function and never escapes to any
    call, heap store, container, phi, return, or size-mutating operation across the entire function. Under a
    `frame_safe_ok` loop, no call in `body` (and no other thread) can alias or resize `arr`.
    """

    if _is_fresh_array_ctor(arr):
        def_v: Value = arr
    elif isinstance(arr, LoadLocal) and arr.index >= argcount:
        stores: list[StoreLocal] = []
        for b in order:
            for op in b.ops:
                if isinstance(op, (SwapLocal, MaterializeLocal)) and op.index == arr.index:
                    return False
                if isinstance(op, StoreLocal) and op.index == arr.index:
                    if b in body:
                        return False
                    stores.append(op)
        if len(stores) != 1 or not _is_fresh_array_ctor(stores[0].args[0]):
            return False
        def_v = stores[0].args[0]
    else:
        return False

    aliases: set[Value] = {def_v}
    owned_locals: set[int] = set()
    grown = True
    while grown:
        grown = False
        for b in order:
            for op in b.ops:
                if isinstance(op, StoreLocal) and op.args[0] in aliases:
                    idx = op.index
                    if idx < argcount:
                        return False
                    if idx not in owned_locals:
                        # Ensure `idx` is never overwritten with anything outside `aliases`.
                        for b2 in order:
                            for op2 in b2.ops:
                                if isinstance(op2, (SwapLocal, MaterializeLocal)) and op2.index == idx:
                                    return False
                                if isinstance(op2, StoreLocal) and op2.index == idx and op2.args[0] not in aliases:
                                    return False
                        owned_locals.add(idx)
                        grown = True
                elif isinstance(op, LoadLocal) and op.index in owned_locals and op not in aliases:
                    aliases.add(op)
                    grown = True
                elif isinstance(op, Dup) and op.args[0] in aliases and op not in aliases:
                    aliases.add(op)
                    grown = True

    for b in order:
        for phi in b.phis:
            if any(v in aliases for v in phi.incoming):
                return False
        for op in b.ops:
            if not any(a in aliases for a in op.args):
                continue
            if isinstance(op, StoreLocal) and op.index in owned_locals and op.args[0] in aliases:
                continue
            if isinstance(op, (Dup, Close, Release)):
                continue
            if isinstance(op, GuardType) and op.cls is array.array and op.args[0] in aliases:
                continue
            if (
                isinstance(
                    op,
                    (
                        ArrayBuf,
                        ArrayLen,
                        Length,
                        ArrayIntItem,
                        ArrayDoubleItem,
                        StoreArrayInt,
                        StoreArrayDouble,
                    ),
                ) and
                op.args[0] in aliases and
                not any(x in aliases for x in op.args[1:])
            ):
                continue
            return False

        term = b.term
        if term is not None and not isinstance(term, (Jump, Leave, ForIter)):
            if any(v in aliases for v in term.operands()):
                return False

    return True


def _is_non_clobbering_loop(
        body: set[Block],
        quiet_release_vals: set[Value] | None = None,
) -> tuple[bool, list[BackEdge]]:
    back_edges: list[BackEdge] = []
    for b in body:
        for op in b.ops:
            if isinstance(op, BackEdge):
                back_edges.append(op)

            elif (
                quiet_release_vals is not None and
                isinstance(op, Release) and
                not op.observed and
                bool(op.args) and
                all(a in quiet_release_vals for a in op.args)
            ):
                continue

            elif not is_non_clobbering(op):
                return False, []

        term = b.term
        if isinstance(term, (Jump, Branch, Return, Leave)):
            continue

        if isinstance(term, ForIter):
            if (
                term.state.callee is None and
                len(term.state.stack) >= 2 and
                (
                    isinstance(term.state.stack[-2].value, _VIRTUAL_ITERS) or
                    (
                        isinstance(it := term.state.stack[-2].value, GetIter) and
                        it.kind in (range, list, tuple, str, bytes)
                    )
                )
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
                isinstance(op, StoreField) and
                op.keeps and
                not op.fresh and
                op.owned and
                isinstance(op.args[1], LoadField)
            ):
                lf = op.args[1]
                if (
                    lf.landing is None and
                    not lf.cold_attr and
                    not lf.keys_version and
                    lf.offset == op.offset and
                    _strip_dup(lf.args[0]) is _strip_dup(op.args[0])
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
                isinstance(inc, LoadField) and
                inc.landing is None and
                not inc.cold_attr and
                not inc.keys_version and
                inc.offset == sf.offset and
                _strip_dup(inc.args[0]) is _strip_dup(sf.args[0]) and
                isinstance(pred.term, Jump) and
                pred.term.target is b_join and
                pred.ops and
                pred.ops[-1] is inc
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
        v_null = ta.cast(Op, graph.add(graph.arena.alloc(Null)))
        b_self.ops.append(v_null)
        sf_other = ta.cast(Op, graph.add(graph.arena.alloc(
            StoreField,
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
            state=sf.state.replaced({p_val: v_other}, graph.arena),
            args=[sf.args[0], v_other],
        )))
        b_other.ops.append(sf_other)
        inc_pair: list[Value] = [v_null, sf_other] if self_idx == 0 else [sf_other, v_null]
        sf_phi = ta.cast(Phi, graph.add(graph.arena.alloc(Phi, incoming=inc_pair, rep=Rep.REF)))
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
        entry = entry.replaced({phi: phi.incoming[way] for phi in header.phis}, graph.arena)
        if any(where.get(v) in body or v not in where for v in entry.values()):
            continue

        _, _, _, guarded_types, _ = _entry_facts(graph, idom, pre)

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
                    isinstance(op, LoadField) and
                    op.landing is None and
                    not op.cold_attr and
                    not op.keys_version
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
            lf0 = ta.cast(Op, graph.add(graph.arena.alloc(
                LoadField,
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
            cl0 = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[lf0])))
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
                    edge.term = graph.arena.alloc(Jump, target=blk)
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
            hdr_phi = ta.cast(Phi, graph.add(graph.arena.alloc(Phi, incoming=[], rep=want_rep)))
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
                        m_phi = ta.cast(Phi, graph.add(graph.arena.alloc(Phi, incoming=inc_vs, rep=want_rep)))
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


def _split_edge(graph: Graph, src: Block, dst: Block, note: str = 'edge') -> Block | None:
    """Insert a fresh block on the single CFG edge `src -> dst`. Returns None if unsupported or duplicate."""

    if src.successors().count(dst) != 1 or dst not in src.successors():
        return None

    t = src.term
    edge = graph.new_block(note)
    edge.loop = dst.loop
    edge.preds = [src]
    edge.term = graph.arena.alloc(Jump, target=dst)

    if isinstance(t, Jump):
        t.target = edge

    elif isinstance(t, Branch):
        if t.then is dst:
            t.then = edge
        elif t.orelse is dst:
            t.orelse = edge
        else:
            return None

    elif isinstance(t, ForIter):
        if t.body is dst:
            t.body = edge
        elif t.exhausted is dst:
            t.exhausted = edge
        else:
            return None

    elif isinstance(t, Send):
        if t.finished is dst:
            t.finished = edge
        elif t.yielded is dst:
            t.yielded = edge
        else:
            return None

    else:
        return None

    dst.preds[dst.preds.index(src)] = edge
    return edge


def _with_pending(
        state: FrameState,
        idx: int,
        val: Value,
        live_val: Value | None = None,
) -> FrameState:
    return FrameState(
        state.instr,
        state.stack,
        (*state.pending, (idx, val)),
        (*state.live, (idx, live_val)) if live_val is not None else state.live,
        state.drops,
        state.callee,
    )


def _rewrite_callee_hoisted_ref(cf: CalleeFrame, repl: ta.Mapping[Value, Value]) -> CalleeFrame:
    return CalleeFrame(
        cf.func,
        cf.instr,
        tuple(repl.get(v, v) if v is not None else None for v in cf.locals),
        tuple(
            StackEntry(repl[e.value], e.owned, e.local, True if e.owned else e.dup) if e.value in repl else e
            for e in cf.stack
        ),
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        _rewrite_callee_hoisted_ref(cf.parent, repl) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def _rewrite_state_hoisted_ref(
        state: FrameState,
        repl: ta.Mapping[Value, Value],
        drop_val: Value,
) -> FrameState:
    new_stack = tuple(
        StackEntry(repl[e.value], e.owned, e.local, True if e.owned else e.dup) if e.value in repl else e
        for e in state.stack
    )
    new_drops = tuple(v for v in state.drops if v not in repl)
    if drop_val not in new_drops:
        new_drops = (*new_drops, drop_val)

    return FrameState(
        state.instr,
        new_stack,
        state.pending,
        state.live,
        new_drops,
        _rewrite_callee_hoisted_ref(state.callee, repl) if state.callee is not None else None,
    )


def _is_cold_resumed_block(rb: Block, body: set[Block], order: list[Block]) -> tuple[int, FrameState, Block] | None:
    """
    If `rb` is a cold spliced-call `resumed` block entered only via `branch ConstBool(True) _ rb`, starting with
    `Resumed`, containing a post-call `CheckBreaker` (or trailing `Release` with post-call `state`), and jumping to
    `b_after in body`, return `(keep_count, leave_state, b_after)`.
    """

    if len(rb.preds) != 1 or not isinstance(rb.term, Jump):
        return None

    pred = rb.preds[0]
    if (
            not isinstance(pred.term, Branch) or
            pred.term.orelse is not rb or
            not isinstance(pred.term.cond, ConstBool) or
            not pred.term.cond.value
    ):
        return None

    b_after = rb.term.target
    if b_after not in body or rb not in b_after.preds or len(b_after.preds) < 2:
        return None

    if len(rb.ops) < 2 or not isinstance(rb.ops[0], Resumed):
        return None

    keep_count = -1
    leave_state: FrameState | None = None
    res_v = rb.ops[0]
    for i, op in enumerate(rb.ops[1:], 1):
        if (
                isinstance(op, (CheckBreaker, GuardNoFrameObject)) or
                (isinstance(op, (GuardType, UnboxInt, UnboxFloat, BoolOf)) and op.args[0] is res_v)
        ):
            if op.state is None:
                return None
            keep_count = i
            leave_state = op.state
            break

        if not isinstance(op, (Close, Release)):
            return None

    if keep_count < 0:
        last = rb.ops[-1]
        if isinstance(last, Release) and last.state is not None:
            keep_count = len(rb.ops)
            leave_state = last.state

        elif isinstance(last, GuardType) and last.args[0] is rb.ops[0] and last.state is not None:
            keep_count = len(rb.ops) - 1
            leave_state = last.state

        else:
            return None

    if leave_state is None:
        return None

    # Every op after `keep_count` must be pure local post-processing (e.g. UnboxFloat + Close feeding `b_after.phis`).
    tail_defs: set[Value] = {rb.ops[0]}
    for op in rb.ops[keep_count:]:
        if not isinstance(
            op,
            (
                CheckBreaker,
                UnboxInt,
                UnboxFloat,
                UnboxNumber,
                Close,
                Release,
                GuardNoFrameObject,
                GuardType,
                BoolOf,
                Const,
                ConstInt,
                ConstFloat,
                ConstBool,
            ),
        ):
            return None
        tail_defs.add(op)

    # None of `tail_defs` may be used outside `rb` except as incoming edges from `rb` into `b_after.phis`.
    rb_idx = b_after.preds.index(rb)
    for ob in order:
        if ob is rb:
            continue

        for phi in ob.phis:
            for pi, v in enumerate(phi.incoming):
                if v in tail_defs and not (ob is b_after and pi == rb_idx):
                    return None

        for op in ob.ops:
            if any(v in tail_defs for v in op.operands()):
                return None

        if ob.term is not None and any(v in tail_defs for v in ob.term.operands()):
            return None

    return keep_count, leave_state, b_after


def _detach_loop_resumed_blocks(graph: Graph) -> bool:
    """
    When a loop's hot body is entirely non-clobbering except for synthetic cold spliced-call `resumed` blocks,
    convert each cold `resumed` block's `CheckBreaker; jump b_after` (or trailing `Release; jump b_after`) into
    `Leave(leave_state)`. On the hot path these blocks never execute; on an actual cold callee resume, handing off
    to the interpreter ensures no stale hoisted loop invariants are reused while unlocking full LICM and domination
    across spliced calls in the loop.
    """

    if graph.observed:
        return False

    order = graph.reachable()
    idom = dominators(order)
    loops = _natural_loops(order, idom)
    changed = False
    detached: set[Block] = set()

    for header, body in sorted(loops.items(), key=lambda kv: -len(kv[1])):
        resumed_info: dict[Block, tuple[int, FrameState, Block]] = {}
        for b in body:
            if b is header or b in detached:
                continue
            info = _is_cold_resumed_block(b, body, order)
            if info is not None:
                resumed_info[b] = info

        if not resumed_info:
            continue

        # Phis in `b_after` whose remaining (non-detached) incoming values all have `NO_FINALIZER` types
        # (e.g. `phi(Const None, Resumed)` from void spliced calls) will make any `Release(phi)` quiet/no-op
        # immediately after detaching `resumed_info`.
        resumed_set = set(resumed_info)
        quiet_phis: set[Value] = set()
        for b_after in {info[2] for info in resumed_info.values()}:
            keep_idxs = [i for i, p in enumerate(b_after.preds) if p not in resumed_set]
            if not keep_idxs:
                continue
            for phi in b_after.phis:
                rem = [phi.incoming[i] for i in keep_idxs]
                if all(
                    isinstance(v, (BoxInt, BoxFloat, BoxBool, Null)) or
                    (isinstance(v, Const) and type(v.obj) in NO_FINALIZER) or
                    v.type in NO_FINALIZER
                    for v in rem
                ):
                    quiet_phis.add(phi)

        hot_body = body - resumed_set
        if not _is_non_clobbering_loop(hot_body, quiet_release_vals=quiet_phis)[0]:
            continue

        repl: dict[Value, Value] = {}
        for rb, (keep_count, leave_state, b_after) in resumed_info.items():
            rb.ops = rb.ops[:keep_count]
            rb.term = graph.arena.alloc(Leave, state=leave_state)
            detached.add(rb)

            if rb in b_after.preds:
                pidx = b_after.preds.index(rb)
                del b_after.preds[pidx]
                for phi in b_after.phis:
                    del phi.incoming[pidx]

                if len(b_after.preds) == 1 and b_after.phis:
                    for phi in b_after.phis:
                        repl[phi] = phi.incoming[0]
                    b_after.phis.clear()

            changed = True

        if quiet_phis:
            for hb in hot_body:
                new_ops: list[Op] = []
                for op in hb.ops:
                    if (
                        isinstance(op, Release) and
                        not op.observed and
                        bool(op.args) and
                        all(a in quiet_phis for a in op.args)
                    ):
                        if (
                            len(op.args) == 1 and
                            isinstance(rv := repl.get(op.args[0]), Const) and
                            rv.obj in (None, True, False)
                        ):
                            continue
                        op.quiet = True

                    new_ops.append(op)

                hb.ops = new_ops

        if repl:
            graph.replace(repl)

    return changed


def _elide_range_idx_boxes(graph: Graph) -> bool:
    """
    For non-clobbering `VirtualRangeIter` loops where `RangeIdx -> BoxInt -> SwapLocal/StoreLocal` is never needed as
    a boxed object inside the loop (only unboxed via `UnboxInt` or referenced in cold `FrameState`s), eliminate the
    per-iteration `BoxInt` + local swap + `Close`, carry the unboxed `RangeIdx` in `FrameState.pending`, and emit
    `MaterializeLocal` once at loop exit.
    """

    if graph.observed:
        return False

    order = graph.reachable()
    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}
    loops = _natural_loops(order, idom)
    changed = False

    # Innermost-first so nested `for i in range(...): for j in range(...):` loops elide cleanly.
    for header, body in sorted(loops.items(), key=lambda kv: len(kv[1])):
        if not isinstance(header.term, ForIter):
            continue

        fi = header.term
        if (
            fi.state.callee is not None or len(fi.state.stack) < 2 or
            not (
                isinstance(fi.state.stack[-2].value, VirtualRangeIter) or
                (isinstance(fi.state.stack[-2].value, VirtualSeqIter) and fi.state.stack[-2].value.unboxed_int)
            )
        ):
            continue

        outside = [p for p in header.preds if p in index and p not in body]
        if len(outside) != 1:
            continue

        pre = outside[0]
        if not isinstance(pre.term, Jump) or not all(_dominates(idom, header, b) for b in body):
            continue

        body_blk = fi.body
        if (
            body_blk not in body or
            body_blk is header or
            body_blk.preds != [header] or
            len(body_blk.ops) < 3 or
            not isinstance(body_blk.ops[0], RangeIdx) or
            not isinstance(body_blk.ops[1], BoxInt) or
            body_blk.ops[1].args[0] is not body_blk.ops[0]
        ):
            continue

        nc_ok, back_edges = _is_non_clobbering_loop(body)
        if not nc_ok:
            continue

        ridx = body_blk.ops[0]
        rbox = body_blk.ops[1]
        sw = body_blk.ops[2]
        if not isinstance(sw, (SwapLocal, StoreLocal)) or sw.args[0] is not rbox:
            continue

        idx = sw.index
        sw_kill: Op | None = None
        if isinstance(sw, SwapLocal):
            for op in body_blk.ops[3:]:
                if _is_single_kill(op, sw):
                    sw_kill = op
                    break

            if sw_kill is None:
                continue

        # Verify `sw` (if SwapLocal) has no uses anywhere except `sw_kill`, and `idx` is not otherwise accessed
        # or already pending inside `body`.
        bad = False
        if isinstance(sw, SwapLocal):
            for ob in order:
                if any(v is sw for phi in ob.phis for v in phi.incoming):
                    bad = True
                    break

                for op in ob.ops:
                    if op is sw or op is sw_kill:
                        continue
                    if any(v is sw for v in op.operands()):
                        bad = True
                        break

                if bad or (ob.term is not None and any(v is sw for v in ob.term.operands())):
                    bad = True
                    break

        if bad:
            continue

        if any(pi == idx for pi, _ in fi.state.pending):
            continue

        for b in body:
            for op in b.ops:
                if op is sw:
                    continue
                if isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and op.index == idx:
                    bad = True
                    break
                if op.state is not None and any(pi == idx for pi, _ in op.state.pending):
                    bad = True
                    break

            if bad:
                break
            if b is not header and b.term is not None:
                tst = getattr(b.term, 'state', None)
                if tst is not None and any(pi == idx for pi, _ in tst.pending):
                    bad = True
                    break

        if bad:
            continue

        # Inspect every use of `rbox` across the whole graph.
        unbox_ops: list[Op] = []
        rbox_kills: set[Op] = set()
        exit_drop_blocks: set[Block] = set()
        exit_state_ops: list[Op] = []
        exit_state_terms: list[Block] = []
        for ob in order:
            if any(v is rbox for phi in ob.phis for v in phi.incoming):
                bad = True
                break

            ob_in_body = ob in body
            ob_dom = ob_in_body or _dominates(idom, body_blk, ob)
            for oj, op in enumerate(ob.ops):
                if op is rbox or op is sw:
                    continue

                if any(a is rbox for a in op.args):
                    if not ob_dom:
                        bad = True
                        break

                    if isinstance(op, UnboxInt) and not getattr(op, 'maybe_null', False) and op.args[0] is rbox:
                        unbox_ops.append(op)
                        if not ob_in_body:
                            exit_drop_blocks.add(ob)

                    elif _is_single_kill(op, rbox):
                        rbox_kills.add(op)
                        if not ob_in_body:
                            exit_drop_blocks.add(ob)

                    else:
                        bad = True
                        break

                if op.state is not None and any(v is rbox for v in op.state.values()):
                    if (
                        not ob_dom or
                        ob is header or
                        (ob is body_blk and oj <= 2) or
                        isinstance(op, Generic) or
                        (isinstance(op, Release) and op.observed) or
                        _state_has_ctor_inst(op.state, rbox) or
                        any(pv is rbox for _, pv in op.state.pending) or
                        any(lv is rbox for _, lv in op.state.live) or
                        any(e.value is rbox and e.local is not None for e in op.state.stack)
                    ):
                        bad = True
                        break
                    if not ob_in_body:
                        exit_state_ops.append(op)

            if bad:
                break
            if ob.term is not None and any(v is rbox for v in ob.term.operands()):
                if (
                    isinstance(ob.term, Leave) and
                    ob_dom and
                    ob is not header and
                    not _state_has_ctor_inst(ob.term.state, rbox) and
                    not any(pv is rbox for _, pv in ob.term.state.pending) and
                    not any(lv is rbox for _, lv in ob.term.state.live) and
                    not any(e.value is rbox and e.local is not None for e in ob.term.state.stack)
                ):
                    if not ob_in_body:
                        exit_state_terms.append(ob)
                else:
                    bad = True
                    break

        if bad:
            continue

        # Verify every loop exit edge can receive `MaterializeLocal`.
        exits: list[tuple[Block, Block]] = []
        for b in body:
            for s in b.successors():
                if s not in body:
                    if b.successors().count(s) != 1:
                        bad = True
                        break
                    if not isinstance(b.term, (Jump, Branch, ForIter, Send)):
                        bad = True
                        break
                    exits.append((b, s))

            if bad:
                break

        if bad:
            continue

        # Split critical predecessors of `header` so adding `phi_val`/`phi_live` satisfies `verifying.py`.
        for p in list(header.preds):
            if len(p.successors()) > 1:
                edge = _split_edge(graph, p, header, 'rng_be')
                if edge is None:
                    bad = True
                    break
                body.add(edge)
                order.append(edge)
                index[edge] = len(order) - 1

        if bad:
            continue

        c0 = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=0)))
        c_false = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=False)))
        c_true = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=True)))
        pre.ops.extend((c0, c_false))
        body_blk.ops.insert(1, c_true)

        phi_val = ta.cast(Phi, graph.add(graph.arena.alloc(
            Phi,
            incoming=[c0 if p is pre else ridx for p in header.preds],
            rep=Rep.INT,
        )))
        phi_live = ta.cast(Phi, graph.add(graph.arena.alloc(
            Phi,
            incoming=[c_false if p is pre else c_true for p in header.preds],
            rep=Rep.BOOL,
        )))
        header.phis.extend((phi_val, phi_live))
        fi.state = _with_pending(fi.state, idx, phi_val, phi_live)

        # Remove `rbox`, `sw`, `sw_kill`, `unbox_ops`, `rbox_kills` and rewrite in-body `FrameState`s.
        drop_ops: set[Op] = {rbox, sw, *unbox_ops, *rbox_kills}
        if sw_kill is not None:
            drop_ops.add(sw_kill)

        for b in body:
            seen_sw = b is not body_blk
            new_ops: list[Op] = []
            for op in b.ops:
                if op is sw:
                    seen_sw = True
                    continue
                if op in drop_ops:
                    continue
                if seen_sw and op.state is not None:
                    st = _replace_state_unboxed(op.state, {rbox: ridx})
                    op.state = _with_pending(st, idx, ridx)

                new_ops.append(op)

            b.ops = new_ops
            if b is not header and b.term is not None:
                tst = getattr(b.term, 'state', None)
                if tst is not None:
                    tst = _replace_state_unboxed(tst, {rbox: ridx})
                    setattr(b.term, 'state', _with_pending(tst, idx, ridx))

        for eb in exit_drop_blocks:
            eb.ops = [op for op in eb.ops if op not in drop_ops]

        for eop in exit_state_ops:
            if eop.state is not None:
                eop.state = _replace_state_unboxed(eop.state, {rbox: ridx})

        for eb in exit_state_terms:
            if isinstance(eb.term, Leave):
                eb.term.state = _replace_state_unboxed(eb.term.state, {rbox: ridx})

        if unbox_ops:
            graph.replace({u: ridx for u in unbox_ops})

        # Emit `MaterializeLocal` on every loop exit edge (or update `Leave.state.pending` on cold pure-`Leave` exits).
        handled_leave_dsts: set[Block] = set()
        for src_b, dst_b in exits:
            if (
                isinstance(dst_b.term, Leave) and
                (
                    (dst_b.ops and isinstance(dst_b.ops[0], Resumed)) or
                    (
                        all(p in body and p is not header for p in dst_b.preds) and
                        all(isinstance(o, (Resumed, Release, Close)) for o in dst_b.ops)
                    )
                )
            ):
                if dst_b not in handled_leave_dsts:
                    handled_leave_dsts.add(dst_b)
                    for rop in dst_b.ops:
                        if rop.state is not None:
                            rst = _replace_state_unboxed(rop.state, {rbox: ridx})
                            rop.state = _with_pending(rst, idx, ridx)
                    tst = _replace_state_unboxed(dst_b.term.state, {rbox: ridx})
                    dst_b.term.state = _with_pending(tst, idx, ridx)
                continue

            mat = ta.cast(Op, graph.add(
                graph.arena.alloc(MaterializeLocal, index=idx, args=[phi_val, phi_live]) if src_b is header else
                graph.arena.alloc(MaterializeLocal, index=idx, args=[ridx], type=int),
            ))
            if len(dst_b.preds) == 1:
                dst_b.ops.insert(0, mat)
            else:
                edge = _split_edge(graph, src_b, dst_b, 'rng_exit')
                if edge is not None:
                    edge.ops.append(mat)
                    order.append(edge)
                    index[edge] = len(order) - 1

        for be in back_edges:
            be.deopt_on_pending = True

        changed = True

    return changed


def _elide_loop_scalar_local_boxes(graph: Graph) -> bool:
    """
    For non-clobbering loops where a local `idx` is written once in the loop body via `BoxInt(raw)` or
    `BoxFloat(raw) -> SwapLocal/StoreLocal` (e.g. `x = rng.random()` or `op_v = ins.op`) and the boxed object is
    never needed as a heap ref inside the loop (only unboxed or referenced in cold `FrameState`s), eliminate the
    per-iteration `Box*` + local swap + `Close`, carry `raw` in `FrameState.pending` (`(phi_val, phi_live)` before
    the store, `raw` after), and emit `MaterializeLocal` once at each loop exit.
    """

    if graph.observed:
        return False

    order = graph.reachable()
    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}
    loops = _natural_loops(order, idom)

    # Innermost-first; return after transforming one local so the caller recomputes fresh `order`/`idom`.
    for header, body in sorted(loops.items(), key=lambda kv: len(kv[1])):
        outside = [p for p in header.preds if p in index and p not in body]
        if len(outside) != 1:
            continue

        pre = outside[0]
        if not isinstance(pre.term, Jump) or not all(_dominates(idom, header, b) for b in body):
            continue

        back_preds = [p for p in header.preds if p in body]
        if not back_preds:
            continue

        nc_ok, back_edges = _is_non_clobbering_loop(body)
        if not nc_ok:
            continue

        # Respect `_MAX_NUMBER_LOCALS` (16) so huge-local loops stay safely under QBE's parallel-move cap.
        hdr_entry = _entry_state(graph, header)
        if (hdr_entry is not None and len(hdr_entry.pending) >= 16) or len(header.phis) >= 24:
            continue

        for def_blk in sorted(body, key=lambda b: index[b]):
            if def_blk is header or not all(_dominates(idom, def_blk, bp) for bp in back_preds):
                continue

            for sw_i, sw in enumerate(def_blk.ops):
                if not isinstance(sw, (SwapLocal, StoreLocal)):
                    continue

                box = sw.args[0]
                if not isinstance(box, (BoxInt, BoxFloat)):
                    continue

                if box not in def_blk.ops[:sw_i]:
                    continue

                box_i = def_blk.ops.index(box)
                raw = box.args[0]
                is_int = isinstance(box, BoxInt)
                expected_rep = Rep.INT if is_int else Rep.FLOAT
                if raw.rep is not expected_rep or isinstance(raw, RangeIdx):
                    continue

                idx = sw.index
                sw_kill: Op | None = None
                if isinstance(sw, SwapLocal):
                    for op in def_blk.ops[sw_i + 1:]:
                        if _is_single_kill(op, sw):
                            sw_kill = op
                            break

                    if sw_kill is None:
                        continue

                # Verify `sw` (if SwapLocal) has no uses anywhere except `sw_kill`.
                bad = False
                if isinstance(sw, SwapLocal):
                    for ob in order:
                        if any(v is sw for phi in ob.phis for v in phi.incoming):
                            bad = True
                            break

                        for op in ob.ops:
                            if op is sw or op is sw_kill:
                                continue
                            if any(v is sw for v in op.operands()):
                                bad = True
                                break

                        if bad or (ob.term is not None and any(v is sw for v in ob.term.operands())):
                            bad = True
                            break

                if bad:
                    continue

                # Verify `idx` is not otherwise accessed or already pending anywhere in `body`.
                for b in body:
                    for op in b.ops:
                        if op is sw:
                            continue

                        if isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and op.index == idx:
                            bad = True
                            break

                        if op.state is not None and (
                                any(pi == idx for pi, _ in op.state.pending) or
                                any(e.local == idx for e in op.state.stack)
                        ):
                            bad = True
                            break

                    if bad:
                        break

                    if b.term is not None:
                        tst = getattr(b.term, 'state', None)
                        if tst is not None and (
                                any(pi == idx for pi, _ in tst.pending) or
                                any(e.local == idx for e in tst.stack)
                        ):
                            bad = True
                            break

                if bad:
                    continue

                # Inspect every use of `box` across the whole graph.
                unbox_ops: list[Op] = []
                box_kills: set[Op] = set()
                exit_drop_blocks: set[Block] = set()
                exit_state_ops: list[Op] = []
                exit_state_terms: list[Block] = []
                for ob in order:
                    if any(v is box for phi in ob.phis for v in phi.incoming):
                        bad = True
                        break

                    ob_in_body = ob in body
                    ob_strict_dom = ob is not def_blk and _dominates(idom, def_blk, ob)
                    for oj, op in enumerate(ob.ops):
                        if op is box or op is sw:
                            continue

                        after_box = ob_strict_dom or (ob is def_blk and oj > box_i)
                        if any(a is box for a in op.args):
                            if not after_box:
                                bad = True
                                break

                            if (
                                    (is_int and isinstance(op, UnboxInt)) or
                                    (not is_int and isinstance(op, (UnboxFloat, UnboxNumber)))
                            ) and not getattr(op, 'maybe_null', False) and op.args[0] is box:
                                unbox_ops.append(op)
                                if not ob_in_body:
                                    exit_drop_blocks.add(ob)

                            elif _is_single_kill(op, box):
                                box_kills.add(op)
                                if not ob_in_body:
                                    exit_drop_blocks.add(ob)

                            else:
                                bad = True
                                break

                        if op.state is not None and any(v is box for v in op.state.values()):
                            if (
                                    not after_box or
                                    ob is header or
                                    isinstance(op, Generic) or
                                    (isinstance(op, Release) and op.observed) or
                                    _state_has_ctor_inst(op.state, box) or
                                    any(pv is box for _, pv in op.state.pending) or
                                    any(lv is box for _, lv in op.state.live) or
                                    any(e.value is box and e.local is not None for e in op.state.stack)
                            ):
                                bad = True
                                break

                            if not ob_in_body:
                                exit_state_ops.append(op)

                    if bad:
                        break

                    if ob.term is not None and any(v is box for v in ob.term.operands()):
                        if (
                                isinstance(ob.term, Leave) and
                                (ob is def_blk or ob_strict_dom) and
                                ob is not header and
                                not _state_has_ctor_inst(ob.term.state, box) and
                                not any(pv is box for _, pv in ob.term.state.pending) and
                                not any(lv is box for _, lv in ob.term.state.live) and
                                not any(e.value is box and e.local is not None for e in ob.term.state.stack)
                        ):
                            if not ob_in_body:
                                exit_state_terms.append(ob)
                        else:
                            bad = True
                            break

                if bad:
                    continue

                # Verify every loop exit edge can cleanly materialize `idx`.
                exits: list[tuple[Block, Block, bool]] = []
                for b in body:
                    b_after_sw = b is def_blk or _dominates(idom, def_blk, b)
                    for s in b.successors():
                        if s not in body:
                            if b.successors().count(s) != 1:
                                bad = True
                                break

                            if not isinstance(b.term, (Jump, Branch, ForIter, Send)):
                                bad = True
                                break

                            if s.ops and isinstance(s.ops[0], Resumed):
                                if not (
                                        isinstance(s.term, Leave) and
                                        all(
                                            p in body and (p is def_blk or _dominates(idom, def_blk, p)) == b_after_sw
                                            for p in s.preds
                                        )
                                ):
                                    bad = True
                                    break

                            exits.append((b, s, b_after_sw))

                    if bad:
                        break

                if bad:
                    continue

                # Split critical predecessors of `header` before inserting `phi_val` / `phi_live`.
                for p in list(header.preds):
                    if len(p.successors()) > 1:
                        edge = _split_edge(graph, p, header, 'scl_be')
                        if edge is None:
                            bad = True
                            break
                        body.add(edge)
                        order.append(edge)
                        index[edge] = len(order) - 1

                if bad:
                    continue

                if is_int:
                    c0 = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=0)))
                else:
                    zero_f = 0.0
                    graph.pins.append(zero_f)
                    c0 = ta.cast(Op, graph.add(graph.arena.alloc(ConstFloat, obj=zero_f)))
                c_false = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=False)))
                c_true = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=True)))
                pre.ops.extend((c0, c_false))
                def_blk.ops.insert(0, c_true)

                phi_val = ta.cast(Phi, graph.add(graph.arena.alloc(
                    Phi,
                    incoming=[c0 if p is pre else raw for p in header.preds],
                    rep=expected_rep,
                )))
                phi_live = ta.cast(Phi, graph.add(graph.arena.alloc(
                    Phi,
                    incoming=[c_false if p is pre else c_true for p in header.preds],
                    rep=Rep.BOOL,
                )))
                header.phis.extend((phi_val, phi_live))

                drop_ops: set[Op] = {box, sw, *unbox_ops, *box_kills}
                if sw_kill is not None:
                    drop_ops.add(sw_kill)

                for b in body:
                    b_after_sw = b is not def_blk and _dominates(idom, def_blk, b)
                    seen_sw = b_after_sw
                    new_ops: list[Op] = []
                    for op in b.ops:
                        if op is sw:
                            seen_sw = True
                            continue

                        if op in drop_ops:
                            continue

                        if op.state is not None:
                            st = _replace_state_unboxed(op.state, {box: raw})
                            if seen_sw:
                                op.state = _with_pending(st, idx, raw)
                            else:
                                op.state = _with_pending(st, idx, phi_val, phi_live)

                        new_ops.append(op)

                    b.ops = new_ops
                    if b.term is not None:
                        tst = getattr(b.term, 'state', None)
                        if tst is not None:
                            tst = _replace_state_unboxed(tst, {box: raw})
                            if b is def_blk or b_after_sw:
                                setattr(b.term, 'state', _with_pending(tst, idx, raw))
                            else:
                                setattr(b.term, 'state', _with_pending(tst, idx, phi_val, phi_live))

                for eb in exit_drop_blocks:
                    eb.ops = [op for op in eb.ops if op not in drop_ops]

                for eop in exit_state_ops:
                    if eop.state is not None:
                        eop.state = _replace_state_unboxed(eop.state, {box: raw})

                for eb in exit_state_terms:
                    if isinstance(eb.term, Leave):
                        eb.term.state = _replace_state_unboxed(eb.term.state, {box: raw})

                if unbox_ops:
                    graph.replace({u: raw for u in unbox_ops})

                mat_type = int if is_int else float
                handled_leave_dsts: set[Block] = set()
                for src_b, dst_b, src_after_sw in exits:
                    all_agree = all(
                        p in body and (p is def_blk or _dominates(idom, def_blk, p)) == src_after_sw
                        for p in dst_b.preds
                    )
                    if (
                            isinstance(dst_b.term, Leave) and
                            all_agree and
                            (
                                (dst_b.ops and isinstance(dst_b.ops[0], Resumed)) or
                                all(isinstance(o, (Resumed, Release, Close)) for o in dst_b.ops)
                            )
                    ):
                        if dst_b not in handled_leave_dsts:
                            handled_leave_dsts.add(dst_b)
                            for rop in dst_b.ops:
                                if rop.state is not None:
                                    rst = _replace_state_unboxed(rop.state, {box: raw})
                                    rop.state = (
                                        _with_pending(rst, idx, raw) if src_after_sw else
                                        _with_pending(rst, idx, phi_val, phi_live)
                                    )
                            tst = _replace_state_unboxed(dst_b.term.state, {box: raw})
                            dst_b.term.state = (
                                _with_pending(tst, idx, raw) if src_after_sw else
                                _with_pending(tst, idx, phi_val, phi_live)
                            )
                        continue

                    mat = ta.cast(Op, graph.add(
                        graph.arena.alloc(MaterializeLocal, index=idx, args=[raw], type=mat_type)
                        if src_after_sw else
                        graph.arena.alloc(MaterializeLocal, index=idx, args=[phi_val, phi_live]),
                    ))
                    if len(dst_b.preds) == 1:
                        dst_b.ops.insert(0, mat)
                    else:
                        edge = _split_edge(graph, src_b, dst_b, 'scl_exit')
                        if edge is not None:
                            edge.ops.append(mat)
                            order.append(edge)
                            index[edge] = len(order) - 1

                for be in back_edges:
                    be.deopt_on_pending = True

                return True

    return False


def _is_loop_leave_exit(dst: Block, body: set[Block]) -> bool:
    """True if `dst` is a cold `Leave` exit block entered exclusively from `body`."""

    return (
        isinstance(dst.term, Leave) and
        bool(dst.preds) and
        all(p in body for p in dst.preds) and
        all(isinstance(o, (Resumed, Release, Close, MaterializeLocal)) for o in dst.ops)
    )


def _state_safe_for_hoisted_ref(state: FrameState, lf: Value) -> bool:
    return (
        not _state_has_ctor_inst(state, lf) and
        not any(pv is lf for _, pv in state.pending) and
        not any(lv is lf for _, lv in state.live) and
        not any(e.value is lf and e.local is not None for e in state.stack)
    )


def _is_borrow_only_for_hoisted_lf(op: Op, body: set[Block], order: list[Block]) -> bool:
    if isinstance(op, _BORROW_ONLY_OPS):
        return True

    if isinstance(op, VirtualRecord) and not op.owned_mask:
        for ob in order:
            if ob in body:
                continue
            if any(v is op for phi in ob.phis for v in phi.incoming):
                return False
            leave_exit = _is_loop_leave_exit(ob, body)
            for uop in ob.ops:
                if any(v is op for v in uop.operands()) and not leave_exit:
                    return False
            if ob.term is not None and any(v is op for v in ob.term.operands()):
                if not leave_exit or not isinstance(ob.term, Leave):
                    return False
        return True

    return False


def _can_hoist_owned_load_field(
        b: Block,
        idx: int,
        lf: Op,
        body: set[Block],
        order: list[Block],
        idom: dict[Block, Block | None],
        back_edge_blks: list[Block],
) -> Op | None:
    """
    If `lf` (`LoadField` returning an owned `Rep.REF`) is killed by a single dominating `Close`/`Release` in `body`,
    never escapes `body` (except through pure loop-local `Leave` exits), and is only passed to borrowing ops
    (`_BORROW_ONLY_OPS` or loop-confined non-owning `VirtualRecord`) or safe `FrameState`s, return its kill op so `lf`
    can be hoisted to the loop preheader with `Close(lf)` on normal loop exits and `drops` on `Leave` exits.
    """

    kill_op: Op | None = None
    kb: Block | None = None
    i_kill = -1
    for ob in body:
        for j, op in enumerate(ob.ops):
            if op is lf:
                continue

            if any(a is lf for a in op.args):
                if _is_single_kill(op, lf):
                    if kill_op is not None:
                        return None
                    kill_op = op
                    kb = ob
                    i_kill = j

                elif not _is_borrow_only_for_hoisted_lf(op, body, order):
                    return None

    if kill_op is None or kb is None:
        return None

    if kb is b:
        if i_kill <= idx:
            return None
    else:
        if not _dominates(idom, b, kb):
            return None
        if not back_edge_blks or not all(_dominates(idom, kb, beb) for beb in back_edge_blks):
            return None

    for ob in order:
        if any(v is lf for phi in ob.phis for v in phi.incoming):
            return None

        in_body = ob in body
        leave_exit = (not in_body) and _is_loop_leave_exit(ob, body)

        for op in ob.ops:
            if op is lf or op is kill_op:
                continue

            if any(a is lf for a in op.args):
                if not in_body or not _is_borrow_only_for_hoisted_lf(op, body, order):
                    return None

            if op.state is not None and any(v is lf for v in op.state.values()):
                if (
                    (not in_body and not leave_exit) or
                    isinstance(op, Generic) or
                    (isinstance(op, Release) and op.observed) or
                    not _state_safe_for_hoisted_ref(op.state, lf)
                ):
                    return None

        if ob.term is not None and any(v is lf for v in ob.term.operands()):
            if not leave_exit or not isinstance(ob.term, Leave):
                return None
            if not _state_safe_for_hoisted_ref(ob.term.state, lf):
                return None

    return kill_op


def _bound_locals_at(
        graph: Graph,
        idom: dict[Block, Block | None],
        block: Block,
        deleted_locals: set[int],
        non_null: set[Value],
) -> set[int]:
    """Local indices proven bound (non-null) at the end of `block`."""

    bound = {i for i in range(graph.argcount) if i not in deleted_locals}
    chain: list[Block] = []
    cur: Block | None = block
    while cur is not None:
        chain.append(cur)
        cur = idom.get(cur)

    for b in reversed(chain):
        for op in b.ops:
            if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index not in deleted_locals:
                bound.add(op.index)

            elif isinstance(op, LoadLocal) and op in non_null and op.index not in deleted_locals:
                bound.add(op.index)

    return bound


_MAX_ARRAY_LOCK_SLOTS = 16
_COMPACT_LIMIT = 1 << 59
_MISSING = object()


def _global_is_compact_prim(op: ReadGlobal, u_op: Op) -> bool:
    """True if `op.global_name` currently resolves to a compact int/float matching `u_op` at compile time."""

    val = op.globals.get(op.global_name, _MISSING)
    if val is _MISSING:
        val = op.builtins.get(op.global_name, _MISSING)
    if isinstance(u_op, UnboxInt):
        return type(val) is int and -_COMPACT_LIMIT < val < _COMPACT_LIMIT
    if isinstance(u_op, UnboxFloat):
        return type(val) is float
    return False


_COND_GUARD_CONFLICT_OPS: tuple[type[Op], ...] = (
    IsNone,
    IsSame,
    GuardIs,
    Truth,
    BoolOf,
    TypeOf,
    IsInstance,
    IsInstanceKnown,
    IsSubclass,
    GuardListOrTuple,
    IsTypeVersion,
    GuardVersionSet,
)


def _find_cond_len_field_uses(
        b: Block,
        idx: int,
        lf: LoadField,
        body: set[Block],
        order: list[Block],
        idom: dict[Block, Block | None],
) -> tuple[GuardType, Length, Op, list[Op], list[Block]] | None:
    """
    Match `lf = LoadField(arg, off)` -> `GuardType(kind, lf)` -> `Length(kind, lf)` -> single `Close`/`Release(lf)`
    where `lf` is never used in any other op args or `FrameState` (except `drops` on `GuardType`/`Length`/intervening
    in-body ops/pure loop-local `Leave` exits), so `(lf, gt, len_op, Close(lf))` can hoist to `pre` cleanly.
    """

    gt_op: GuardType | None = None
    len_op: Length | None = None
    kill_op: Op | None = None
    kb: Block | None = None
    j_kill = -1

    for ob in body:
        for j, op in enumerate(ob.ops):
            if op is lf:
                continue
            if any(a is lf for a in op.args):
                if _is_single_kill(op, lf):
                    if kill_op is not None:
                        return None
                    kill_op = op
                    kb = ob
                    j_kill = j
                elif ob is b and j > idx and isinstance(op, GuardType) and op.args[0] is lf and gt_op is None:
                    gt_op = op
                elif (
                    ob is b and
                    j > idx and
                    isinstance(op, Length) and
                    op.args[0] is lf and
                    len_op is None and
                    gt_op is not None and
                    op.kind is gt_op.cls
                ):
                    len_op = op
                else:
                    return None

    if gt_op is None or len_op is None or kill_op is None or kb is None:
        return None
    if kb is b:
        if j_kill <= idx:
            return None
    else:
        if not _dominates(idom, b, kb):
            return None

    drop_ops: list[Op] = []
    drop_leaves: list[Block] = []
    for ob in order:
        if any(v is lf for phi in ob.phis for v in phi.incoming):
            return None
        in_body = ob in body
        leave_exit = (not in_body) and _is_loop_leave_exit(ob, body)
        for op in ob.ops:
            if op is lf or op is kill_op:
                continue
            if any(a is lf for a in op.args) and op is not gt_op and op is not len_op:
                return None
            if op.state is not None and any(v is lf for v in op.state.values()):
                if not in_body and not leave_exit:
                    return None
                if op is not gt_op and op is not len_op:
                    # Only `drops` may reference `lf` (never `stack`, `pending`, `live`, or `callee`).
                    if (
                        any(e.value is lf for e in op.state.stack) or
                        any(pv is lf for _, pv in op.state.pending) or
                        any(lv is lf for _, lv in op.state.live) or
                        (op.state.callee is not None and any(cv is lf for cv in op.state.callee.values()))
                    ):
                        return None
                    drop_ops.append(op)
        if ob.term is not None and any(v is lf for v in ob.term.operands()):
            if not leave_exit or not isinstance(ob.term, Leave) or ob.term.state is None:
                return None
            tst = ob.term.state
            if (
                any(e.value is lf for e in tst.stack) or
                any(pv is lf for _, pv in tst.pending) or
                any(lv is lf for _, lv in tst.live) or
                (tst.callee is not None and any(cv is lf for cv in tst.callee.values()))
            ):
                return None
            drop_leaves.append(ob)

    return gt_op, len_op, kill_op, drop_ops, drop_leaves


def _find_cond_array_field_uses(
        b: Block,
        idx: int,
        lf: LoadField,
        body: set[Block],
        order: list[Block],
) -> tuple[
    Op,
    list[GuardType],
    list[ArrayIntItem | StoreArrayInt | ArrayDoubleItem | StoreArrayDouble],
] | None:
    """
    For a conditional-block slot `LoadField` (`doms_all_be == False`) whose result is only guarded as `array.array`,
    consumed by unhoisted `Array*Item`/`StoreArray*` ops in the same block `b`, and killed by a single `Release`/`Close`
    in `b`, return `(kill_op, guard_types, arr_ops)` so `lf` can hoist to `pre` with zero-deopt `check_type=True`
    `ArrayBuf` + `ArrayLen` (never deopting if the branch is untaken and the slot holds `None` or a non-array).
    """

    kill_op: Op | None = None
    j_kill = -1
    gts: list[GuardType] = []
    arr_ops: list[ArrayIntItem | StoreArrayInt | ArrayDoubleItem | StoreArrayDouble] = []
    for j in range(idx + 1, len(b.ops)):
        op = b.ops[j]
        if any(a is lf for a in op.args):
            if _is_single_kill(op, lf):
                if kill_op is not None:
                    return None
                kill_op = op
                j_kill = j
                break
            if isinstance(op, GuardType) and op.cls is array.array and op.args[0] is lf:
                gts.append(op)
                continue
            if (
                isinstance(op, (ArrayIntItem, ArrayDoubleItem)) and
                len(op.args) == 2 and
                op.args[0] is lf and
                op.args[1] is not lf and
                (not isinstance(op, ArrayIntItem) or _ARR.sizeof_c_int == 4)
            ):
                if not gts:
                    return None
                arr_ops.append(op)
                continue
            if (
                isinstance(op, (StoreArrayInt, StoreArrayDouble)) and
                len(op.args) == 3 and
                op.args[0] is lf and
                op.args[1] is not lf and
                op.args[2] is not lf and
                (not isinstance(op, StoreArrayInt) or _ARR.sizeof_c_int == 4)
            ):
                if not gts:
                    return None
                arr_ops.append(op)
                continue
            return None

    if kill_op is None or j_kill < 0 or not gts or not arr_ops:
        return None

    for ob in order:
        if any(v is lf for phi in ob.phis for v in phi.incoming):
            return None

        in_body = ob in body
        leave_exit = (not in_body) and _is_loop_leave_exit(ob, body)

        for j, op in enumerate(ob.ops):
            if op is lf or op is kill_op:
                continue
            if any(a is lf for a in op.args):
                if ob is not b or not (idx < j < j_kill):
                    return None
            if op.state is not None and any(v is lf for v in op.state.values()):
                if (
                        (not in_body and not leave_exit) or
                        isinstance(op, Generic) or (isinstance(op, Release) and op.observed) or
                        not _state_safe_for_hoisted_ref(op.state, lf)
                ):
                    return None

        if ob.term is not None and any(v is lf for v in ob.term.operands()):
            if not leave_exit or not isinstance(ob.term, Leave):
                return None
            if not _state_safe_for_hoisted_ref(ob.term.state, lf):
                return None

    return kill_op, gts, arr_ops


_ARRAY_LOCK_UNSAFE_OPS: tuple[type[Op], ...] = (
    ByteArrayExtend,
    ByteArrayItem,
    ByteArraySlice,
    StoreByteArrayItem,
    Compare,
    Contains,
    CallC,
    ListExtend,
    *_ARRAY_MUT_OPS,
)
_SAFE_LOCKED_ARRAY_USERS: tuple[type[Op], ...] = (
    ArrayIntItem,
    StoreArrayInt,
    ArrayDoubleItem,
    StoreArrayDouble,
    StructPackInto,
    StructUnpackByteArray,
    Length,
    GuardType,
    GuardNonNull,
    IsSame,
    IsNone,
    ArrayBuf,
    ArrayLen,
)


def _is_array_lock_unsafe_op(op: Op) -> bool:
    if isinstance(op, StructUnpackByteArray):
        return len(op.args) != 4

    if isinstance(op, StructPackInto):
        return len(op.args) != 4 + len(op.plan.fields)

    return isinstance(op, _ARRAY_LOCK_UNSAFE_OPS)


def _attach_array_locks(graph: Graph) -> bool:
    """
    Assign loop-scoped inline `ob_mutex` lock slots to hoisted `ArrayBuf` ops in strictly non-clobbering loops
    (and insert paired `ArrayUnlock` ops on every normal loop exit and in-body `Return`). On single-threaded runs
    (`paal_st_head == interp->threads.head`), `ArrayBuf` takes the zero-lock path and leaves `lock_slot == 0`; when
    multi-threaded (or while `paal-jit` workers are active), `ArrayBuf` acquires `arr->ob_mutex` once in the loop
    preheader via non-blocking `casb` instead of falling back to out-of-line helpers per item.
    """

    if graph.observed or not (_ARR.valid or _BA.valid):
        return False

    order = graph.reachable()
    if not any(isinstance(op, ArrayBuf) and op.lock_slot < 0 for b in order for op in b.ops):
        return False

    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}
    loops = _natural_loops(order, idom)
    if not loops:
        return False

    # Collect all operand uses per Value (block, op_or_None_for_phi_or_term) once.
    uses_by_val: dict[Value, list[tuple[Block, Op | None]]] = {}
    for b in order:
        for phi in b.phis:
            for inc in phi.incoming:
                uses_by_val.setdefault(inc, []).append((b, None))
        for op in b.ops:
            for a in op.args:
                uses_by_val.setdefault(a, []).append((b, op))
        if b.term is not None:
            if isinstance(b.term, (ForIter, Leave)) and b.term.state is not None:
                # `state.drops` only closes hoisted refs after `emit_unlock_all_array_locks()` on leave/deopt.
                tst = b.term.state
                for se in tst.stack:
                    uses_by_val.setdefault(se.value, []).append((b, None))
                for _, pv in tst.pending:
                    uses_by_val.setdefault(pv, []).append((b, None))
                for _, lv in tst.live:
                    uses_by_val.setdefault(lv, []).append((b, None))
                if tst.callee is not None:
                    for cv in tst.callee.values():
                        uses_by_val.setdefault(cv, []).append((b, None))
            else:
                for a in b.term.operands():
                    uses_by_val.setdefault(a, []).append((b, None))

    changed = False
    # Innermost-first: inner loops acquire their own `lock_slot`s first so enclosing outer loops see every inner
    # `ArrayBuf` already assigned a slot (`lock_slot >= 0`) and can safely lock outer-loop arrays too (all slots are
    # checked for aliasing and locked via non-blocking `casb`). Disjoint sibling loops reuse slots starting from 0
    # (every exit of a locked loop clears its slots via `ArrayUnlock`), avoiding `_MAX_ARRAY_LOCK_SLOTS` exhaustion
    # on multi-loop functions (e.g. `SparseBitIntSet.union_update`).
    for header, body in sorted(loops.items(), key=lambda kv: len(kv[1])):
        outside = [p for p in header.preds if p in index and p not in body]
        if len(outside) != 1:
            continue
        pre = outside[0]
        if not isinstance(pre.term, Jump) or not all(_dominates(idom, header, b) for b in body):
            continue
        nc_ok, back_edges = _is_non_clobbering_loop(body)
        if not nc_ok:
            continue
        if any(_is_array_lock_unsafe_op(op) for b in body for op in b.ops):
            continue
        # Only lock an outer loop if every inner `ArrayBuf` inside `body` also obtained a `lock_slot` (otherwise an
        # unlocked inner `ArrayBuf` would return 0 when `st_head == 0` and deopt via `_emit_array_slow_guard`).
        # Non-hoisted array item ops use inline non-blocking `casb` + slot-alias checks and never block locking.
        if any(isinstance(op, ArrayBuf) and op.lock_slot < 0 for b in body for op in b.ops):
            continue

        cands = [op for op in pre.ops if isinstance(op, ArrayBuf) and op.lock_slot < 0]
        if not cands:
            continue

        # Compute first free slot disjoint from any nested loop inside `body`, any pre-existing locked `ArrayBuf` in
        # `pre`, and any other loop whose body contains `pre`.
        used_max = max(
            (op.lock_slot for b in body for op in b.ops if isinstance(op, ArrayBuf) and op.lock_slot >= 0),
            default=-1,
        )
        for op in pre.ops:
            if isinstance(op, ArrayBuf) and op.lock_slot > used_max:
                used_max = op.lock_slot
        for other_hdr, other_body in loops.items():
            if other_body is not body and pre in other_body:
                for b in other_body:
                    for op in b.ops:
                        if isinstance(op, ArrayBuf) and op.lock_slot > used_max:
                            used_max = op.lock_slot
                for opred in other_hdr.preds:
                    if opred in index and opred not in other_body:
                        for op in opred.ops:
                            if isinstance(op, ArrayBuf) and op.lock_slot > used_max:
                                used_max = op.lock_slot
        base_slot = used_max + 1

        # All-or-nothing per loop: never lock a subset of `pre`'s `ArrayBuf`s while leaving a sibling `ArrayBuf` in
        # the same loop unlocked (`lock_slot == -1`), or the unlocked array would fail `_emit_array_uncontended` when
        # `st_head == 0` and trigger `_emit_array_slow_guard` deopts while the sibling lock is held.
        if base_slot + len(cands) > _MAX_ARRAY_LOCK_SLOTS:
            continue

        all_ok = True
        for op in cands:
            arr = op.args[0]
            # Every use of `abuf` (and its paired `ArrayLen` in `pre`) outside `pre` must stay inside `body`.
            for ub, uop in uses_by_val.get(op, ()):
                if ub is pre and isinstance(uop, ArrayLen):
                    for lb, _ in uses_by_val.get(uop, ()):
                        if lb is not pre and lb not in body:
                            all_ok = False
                            break
                    if not all_ok:
                        break
                elif ub not in body:
                    all_ok = False
                    break
            if not all_ok:
                break

            # Every use of `arr` inside `body` must be a safe non-locking array op (never escaping or calling C).
            for ub, uop in uses_by_val.get(arr, ()):
                if ub in body and not (
                    isinstance(uop, _SAFE_LOCKED_ARRAY_USERS) or
                    (isinstance(uop, VirtualRecord) and not uop.owned_mask)
                ):
                    all_ok = False
                    break
            if not all_ok:
                break

        if not all_ok:
            continue

        locked: list[tuple[Value, int]] = []
        for i, op in enumerate(cands):
            slot = base_slot + i
            op.lock_slot = slot
            locked.append((op.args[0], slot))

        for be in back_edges:
            be.deopt_on_pending = True

        exit_targets: list[Block] = []
        seen_exits: set[Block] = set()
        for b in sorted(body, key=lambda blk: index[blk]):
            for s in b.successors():
                if s not in body and s in index and s not in seen_exits:
                    seen_exits.add(s)
                    exit_targets.append(s)
            for bop in b.ops:
                if isinstance(bop, (LoadField, DeleteField, DictItem)) and bop.landing is not None:
                    le = bop.landing.entry
                    if le not in body and le in index and le not in seen_exits:
                        seen_exits.add(le)
                        exit_targets.append(le)

        for tgt in exit_targets:
            if isinstance(tgt.term, Leave) and all(isinstance(o, ArrayUnlock) for o in tgt.ops):
                # `Lowerer._leave` / `FramelessLowerer.emit_resume_exit` unlocks all array slots first.
                continue
            unlocks = [
                ta.cast(Op, graph.add(graph.arena.alloc(ArrayUnlock, slot=slot)))
                for _, slot in reversed(locked)
            ]
            tgt.ops[0:0] = unlocks

        locked_arrs = {arr for arr, _ in locked}
        for b in sorted(body, key=lambda blk: index[blk]):
            if isinstance(b.term, Return):
                ins_at = len(b.ops)
                for idx_op, bop in enumerate(b.ops):
                    if isinstance(bop, (Close, Release)) and any(a in locked_arrs for a in bop.args):
                        ins_at = idx_op
                        break
                unlocks = [
                    ta.cast(Op, graph.add(graph.arena.alloc(ArrayUnlock, slot=slot)))
                    for _, slot in reversed(locked)
                ]
                b.ops[ins_at:ins_at] = unlocks

        changed = True

    return changed


_MAX_ARRAY_CACHE_SLOTS = 24
_CACHE_ARR_OPS = (ArrayIntItem, StoreArrayInt, ArrayDoubleItem, StoreArrayDouble)
_VALID_INT_FMTS = frozenset({'i', 'I', 'q', 'B'})


def _state_only_drops(state: FrameState, v: Value) -> bool:
    """True iff `v` does not appear in `state.stack`, `state.pending`, `state.live`, or any `state.callee`."""

    if any(e.value is v for e in state.stack):
        return False
    if any(pv is v for _, pv in state.pending) or any(lv is v for _, lv in state.live):
        return False
    cf = state.callee
    while cf is not None:
        if cf.ctor_inst is v or any(lv is v for lv in cf.locals) or any(e.value is v for e in cf.stack):
            return False
        cf = cf.parent
    return True


def _merge_cache_load(
        graph: Graph,
        prev: ArrayCacheLoad,
        owners: list[Value],
        owner_classes: list[type | None],
        specs: list[tuple[int, int, int, int]],
) -> ArrayCacheLoad:
    """Coalesce two adjacent `ArrayCacheLoad` ops into one batched load."""

    new_owners = list(prev.args)
    new_classes = list(prev.owner_classes)
    owner_idx: dict[tuple[Value, type | None], int] = {
        (o, c): i
        for i, (o, c) in enumerate(zip(new_owners, new_classes))
    }
    by_slot: dict[int, tuple[int, int, int, int]] = {s: (s, a, off, tc) for s, a, off, tc in prev.specs}
    for s, a, off, tc in specs:
        key = (owners[a], owner_classes[a])
        idx = owner_idx.get(key)
        if idx is None:
            idx = len(new_owners)
            owner_idx[key] = idx
            new_owners.append(owners[a])
            new_classes.append(owner_classes[a])
        by_slot[s] = (s, idx, off, tc)
    prev.args = new_owners
    prev.owner_classes = tuple(new_classes)
    prev.specs = tuple(by_slot[s] for s in sorted(by_slot))
    return prev


def _append_cache_suspend(ops_out: list[Op], graph: Graph, lo: int, count: int) -> None:
    """Emit `ArrayCacheSuspend(lo, count)`, coalescing with an immediately preceding `ArrayCacheSuspend`."""

    if ops_out and isinstance(ops_out[-1], ArrayCacheSuspend):
        prev = ops_out[-1]
        nlo = min(prev.lo, lo)
        nhi = max(prev.lo + prev.count, lo + count)
        prev.lo = nlo
        prev.count = nhi - nlo
        return
    ops_out.append(ta.cast(Op, graph.add(graph.arena.alloc(ArrayCacheSuspend, lo=lo, count=count))))


def _append_cache_load(
        ops_out: list[Op],
        graph: Graph,
        slot_entries: ta.Sequence[tuple[int, Value, type | None, int, int]],
) -> None:
    """Emit a batched `ArrayCacheLoad` for `slot_entries`, coalescing with an immediately preceding `ArrayCacheLoad`."""

    if not slot_entries:
        return
    owners: list[Value] = []
    owner_classes: list[type | None] = []
    owner_map: dict[tuple[Value, type | None], int] = {}
    specs: list[tuple[int, int, int, int]] = []
    for slot, owner, ocls, off, tc in sorted(slot_entries, key=lambda e: e[0]):
        okey = (owner, ocls)
        aidx = owner_map.get(okey)
        if aidx is None:
            aidx = len(owners)
            owner_map[okey] = aidx
            owners.append(owner)
            owner_classes.append(ocls)
        specs.append((slot, aidx, off, tc))

    if ops_out and isinstance(ops_out[-1], ArrayCacheLoad):
        _merge_cache_load(graph, ops_out[-1], owners, owner_classes, specs)
        return
    ops_out.append(ta.cast(Op, graph.add(graph.arena.alloc(
        ArrayCacheLoad,
        args=owners,
        owner_classes=tuple(owner_classes),
        specs=tuple(specs),
    ))))


class _ArrayCacheIndex:
    __slots__ = (
        'where',
        'guard_cls_of',
        'val_local_store',
        'val_phi_used',
        'val_arg_uses',
        'val_state_uses',
        'val_term_uses',
        'val_kill_blks',
    )

    def __init__(self, order: list[Block]) -> None:
        where: dict[Value, Block] = {}
        guard_cls_of: dict[Value, type] = {}
        val_local_store: dict[Value, set[int]] = {}
        val_phi_used: set[Value] = set()
        val_arg_uses: dict[Value, list[tuple[Block, int, Op]]] = {}
        val_state_uses: dict[Value, list[tuple[Block, Op]]] = {}
        val_term_uses: dict[Value, list[Block]] = {}
        val_kill_blks: dict[Value, set[Block]] = {}

        for b in order:
            for phi in b.phis:
                where[phi] = b
                for iv in phi.incoming:
                    val_phi_used.add(iv)
            for j, op in enumerate(b.ops):
                where[op] = b
                if isinstance(op, GuardType):
                    g_arg = _strip_dup(op.args[0])
                    if g_arg not in guard_cls_of:
                        guard_cls_of[g_arg] = op.cls
                if isinstance(op, (StoreLocal, SwapLocal)):
                    val_local_store.setdefault(op.args[0], set()).add(op.index)
                if isinstance(op, (Close, Release)) and op.args:
                    val_kill_blks.setdefault(op.args[0], set()).add(b)
                elif isinstance(op, (StoreField, ListAppend, SetFuncAttr)) and op.owned and len(op.args) >= 2:
                    val_kill_blks.setdefault(op.args[1], set()).add(b)
                elif isinstance(op, (StoreListInt, StoreDictItem)) and op.owned and len(op.args) >= 3:
                    val_kill_blks.setdefault(op.args[2], set()).add(b)
                for a in op.args:
                    val_arg_uses.setdefault(a, []).append((b, j, op))
                if op.state is not None:
                    for sv in op.state.values():
                        val_state_uses.setdefault(sv, []).append((b, op))
            if b.term is not None:
                for tv in b.term.operands():
                    val_term_uses.setdefault(tv, []).append(b)

        self.where = where
        self.guard_cls_of = guard_cls_of
        self.val_local_store = val_local_store
        self.val_phi_used = val_phi_used
        self.val_arg_uses = val_arg_uses
        self.val_state_uses = val_state_uses
        self.val_term_uses = val_term_uses
        self.val_kill_blks = val_kill_blks


def _acache_arr_op_tc(op: Op) -> int | None:
    if isinstance(op, (ArrayDoubleItem, StoreArrayDouble)):
        return ord('d')
    if isinstance(op, (ArrayIntItem, StoreArrayInt)):
        if op.fmt in _VALID_INT_FMTS and (op.fmt != 'q' or _ARR.sizeof_c_long_long == 8):
            return ord(op.fmt)
    return None


def _acache_kills_reach_pre(
        kbs: set[Block],
        w: Block,
        pre: Block,
        body: set[Block],
        index: dict[Block, int],
) -> bool:
    if pre in kbs:
        return True
    seen_r: set[Block] = {pre}
    stk_r: list[Block] = [pre]
    while stk_r:
        cur_r = stk_r.pop()
        if cur_r is w:
            continue
        for pr in cur_r.preds:
            if pr in kbs:
                return True
            if pr in index and pr not in seen_r and pr not in body:
                seen_r.add(pr)
                stk_r.append(pr)
    return False


def _acache_plan_loop(
        sorted_body: list[Block],
        body: set[Block],
        pre: Block,
        index: dict[Block, int],
        idom: dict[Block, Block | None],
        idx_info: _ArrayCacheIndex,
) -> tuple[
    int,
    dict[tuple[Value, int, type | None, int], int],
    dict[int, tuple[int, Value, type | None, int, int]],
    set[int],
    dict[tuple[Value, int, type | None, int], list[Op]],
    dict[
        tuple[Value, int, type | None, int],
        list[tuple[Block, LoadField, Op, list[Release], list[GuardType], list[Op]]],
    ],
    dict[Op, int],
    set[Op],
    dict[Op, set[Value]],
    set[Value],
] | None:
    written_locals_in_body = {
        op.index for b in body for op in b.ops
        if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal))
    }
    has_local_mut_gen = any(
        isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_MUTATING_GENERIC_OPS
        for b in body for op in b.ops
    )
    closed_in_body: set[Value] = {
        op.args[0] for b in body for op in b.ops
        if isinstance(op, (Close, Release)) and op.args
    }
    where = idx_info.where
    guard_cls_of = idx_info.guard_cls_of
    val_local_store = idx_info.val_local_store
    val_phi_used = idx_info.val_phi_used
    val_arg_uses = idx_info.val_arg_uses
    val_state_uses = idx_info.val_state_uses
    val_term_uses = idx_info.val_term_uses
    val_kill_blks = idx_info.val_kill_blks

    def _owner_invariant(own: Value) -> bool:
        w = where.get(own)
        if w is None or w in body or not _dominates(idom, w, pre):
            return False
        if isinstance(own, (Null, VirtualRecord)):
            return False
        if own in closed_in_body:
            return False
        kbs = val_kill_blks.get(own)
        if kbs is not None:
            if any(kb in body for kb in kbs) or _acache_kills_reach_pre(kbs, w, pre, body, index):
                return False
        if isinstance(own, LoadLocal):
            if has_local_mut_gen or own.index in written_locals_in_body:
                return False
        if (lset := val_local_store.get(own)) is not None:
            if has_local_mut_gen or any(li in written_locals_in_body for li in lset):
                return False
        return True

    def _resolve_owner_cls(own: Value) -> type | None:
        if isinstance(own.type, type):
            return own.type
        if (gc := guard_cls_of.get(own)) is not None:
            return gc
        if isinstance(own, AllocInstance):
            return own.cls
        return None

    # Collect candidates keyed by `(owner, field_off, owner_cls, tc_ord)`.
    direct_cands: dict[tuple[Value, int, type | None, int], list[Op]] = {}
    field_cands: dict[
        tuple[Value, int, type | None, int],
        list[tuple[Block, LoadField, Op, list[Release], list[GuardType], list[Op]]],
    ] = {}
    handled_arr_ops: set[Op] = set()

    # 1. Scan elidable in-body slotted `LoadField`s feeding unhoisted array ops.
    for b in sorted_body:
        for idx_op, op in enumerate(b.ops):
            if not (
                isinstance(op, LoadField) and
                op.valid_offset == 0 and
                op.landing is None and
                not op.cold_attr and
                not op.keys_version and
                not op.has_default
            ):
                continue
            own = _strip_dup(op.args[0])
            if not _owner_invariant(own):
                continue
            ocls = _resolve_owner_cls(own)
            if ocls is None or op in val_phi_used:
                continue

            # Scan forward in `b` up to the single kill (`Close(op)` or non-observed `Release(op, ...)` where
            # `args[0] is op`). Earlier `Release(other, ..., op, ...)` carry `op` only in `args[1:]` as a cold
            # pending drop and are stripped cleanly.
            kill_op: Op | None = None
            j_kill = -1
            tail_rels: list[Release] = []
            gts: list[GuardType] = []
            arr_ops_lf: list[Op] = []
            tc_lf: int | None = None
            lf_ok = True
            for j in range(idx_op + 1, len(b.ops)):
                uop = b.ops[j]
                if not any(a is op for a in uop.args):
                    continue
                if isinstance(uop, Close) and uop.args[0] is op:
                    kill_op = uop
                    j_kill = j
                    break
                if isinstance(uop, Release) and not uop.observed:
                    if uop.state is not None and not _state_only_drops(uop.state, op):
                        lf_ok = False
                        break
                    if uop.args[0] is op:
                        kill_op = uop
                        j_kill = j
                        break
                    tail_rels.append(uop)
                    continue
                if isinstance(uop, GuardType) and uop.cls is array.array and uop.args[0] is op:
                    gts.append(uop)
                    continue
                if (
                    isinstance(uop, _CACHE_ARR_OPS) and
                    uop.cache_slot < 0 and
                    len(uop.args) == (2 if isinstance(uop, (ArrayIntItem, ArrayDoubleItem)) else 3) and
                    uop.args[0] is op and
                    not any(a is op for a in uop.args[1:])
                ):
                    tc_u = _acache_arr_op_tc(uop)
                    if tc_u is not None and (tc_lf is None or tc_lf == tc_u):
                        tc_lf = tc_u
                        arr_ops_lf.append(uop)
                        continue
                lf_ok = False
                break

            if not lf_ok or kill_op is None or j_kill < 0 or not arr_ops_lf or tc_lf is None:
                continue

            # Verify no arg use outside `(b, idx_op..j_kill)` and all state/term uses are drops-only.
            for ub, uj, uop in val_arg_uses.get(op, ()):
                if uop is kill_op:
                    continue
                if ub is not b or not (idx_op < uj < j_kill):
                    lf_ok = False
                    break
            if not lf_ok:
                continue
            for _, sop in val_state_uses.get(op, ()):
                if sop.state is not None and not _state_only_drops(sop.state, op):
                    lf_ok = False
                    break
            if not lf_ok:
                continue
            for tb in val_term_uses.get(op, ()):
                if not isinstance(tb.term, Leave) or tb.term.state is None or not _state_only_drops(tb.term.state, op):
                    lf_ok = False
                    break
            if not lf_ok:
                continue

            fkey = (own, op.offset, ocls, tc_lf)
            field_cands.setdefault(fkey, []).append((b, op, kill_op, tail_rels, gts, arr_ops_lf))
            handled_arr_ops.update(arr_ops_lf)

    # 2. Scan direct loop-invariant `array.array` ops in `body`.
    for b in sorted_body:
        for op in b.ops:
            if op in handled_arr_ops or not isinstance(op, _CACHE_ARR_OPS) or op.cache_slot >= 0:
                continue
            if len(op.args) != (2 if isinstance(op, (ArrayIntItem, ArrayDoubleItem)) else 3):
                continue
            tc_d = _acache_arr_op_tc(op)
            if tc_d is None:
                continue
            arr = _strip_dup(op.args[0])
            if not _owner_invariant(arr):
                continue
            dkey = (arr, -1, None, tc_d)
            direct_cands.setdefault(dkey, []).append(op)

    # Rank all keys by total access count descending and allocate disjoint slot range `[base_slot ..]`.
    all_keys: list[tuple[int, tuple[Value, int, type | None, int]]] = []
    for k, flist in field_cands.items():
        cnt = sum(len(aops) for _, _, _, _, _, aops in flist)
        all_keys.append((cnt, k))
    for k, dlist in direct_cands.items():
        all_keys.append((len(dlist), k))
    if not all_keys:
        return None

    # Compute disjoint base slot above any inner/pre-existing `ArrayCacheLoad` in `body`, `pre`, or dominators.
    used_max = max(
        (
            s for b in body for op in b.ops
            if isinstance(op, ArrayCacheLoad) for s, _, _, _ in op.specs
        ),
        default=-1,
    )
    for op in pre.ops:
        if isinstance(op, ArrayCacheLoad):
            for s, _, _, _ in op.specs:
                if s > used_max:
                    used_max = s
    cur_dom: Block | None = idom.get(pre)
    while cur_dom is not None:
        for op in cur_dom.ops:
            if isinstance(op, ArrayCacheLoad):
                for s, _, _, _ in op.specs:
                    if s > used_max:
                        used_max = s
        cur_dom = idom.get(cur_dom)

    base_slot = used_max + 1
    avail = _MAX_ARRAY_CACHE_SLOTS - base_slot
    if avail <= 0:
        return None

    all_keys.sort(key=lambda pair: -pair[0])
    chosen_keys = [k for _, k in all_keys[:avail]]
    slot_of_key: dict[tuple[Value, int, type | None, int], int] = {
        k: base_slot + i for i, k in enumerate(chosen_keys)
    }
    slot_entry_by_slot: dict[int, tuple[int, Value, type | None, int, int]] = {}
    cached_field_offs: set[int] = set()
    for k, slot in slot_of_key.items():
        own, off, ocls, tc = k
        slot_entry_by_slot[slot] = (slot, own, ocls, off, tc)
        if off >= 0:
            cached_field_offs.add(off)

    planned_slot: dict[Op, int] = {}
    del_ops: set[Op] = set()
    strip_rel_tail: dict[Op, set[Value]] = {}
    strip_drop_vals: set[Value] = set()
    for k, slot in slot_of_key.items():
        _, off, _, _ = k
        if off >= 0:
            for _, lf, kill_op, tail_rels, gts, arr_ops_lf in field_cands.get(k, ()):
                del_ops.add(lf)
                del_ops.update(gts)
                del_ops.add(kill_op)
                strip_drop_vals.add(lf)
                for tr in tail_rels:
                    strip_rel_tail.setdefault(tr, set()).add(lf)
                for aop in arr_ops_lf:
                    planned_slot[aop] = slot
        else:
            for aop in direct_cands.get(k, ()):
                planned_slot[aop] = slot

    return (
        base_slot,
        slot_of_key,
        slot_entry_by_slot,
        cached_field_offs,
        direct_cands,
        field_cands,
        planned_slot,
        del_ops,
        strip_rel_tail,
        strip_drop_vals,
    )


def _acache_commit_loop(
        graph: Graph,
        header: Block,
        sorted_body: list[Block],
        body: set[Block],
        pre: Block,
        index: dict[Block, int],
        idom: dict[Block, Block | None],
        order: list[Block],
        loops: dict[Block, set[Block]],
        base_slot: int,
        slot_of_key: dict[tuple[Value, int, type | None, int], int],
        slot_entry_by_slot: dict[int, tuple[int, Value, type | None, int, int]],
        cached_field_offs: set[int],
        direct_cands: dict[tuple[Value, int, type | None, int], list[Op]],
        field_cands: dict[
            tuple[Value, int, type | None, int],
            list[tuple[Block, LoadField, Op, list[Release], list[GuardType], list[Op]]],
        ],
        planned_slot: dict[Op, int],
        del_ops: set[Op],
        strip_rel_tail: dict[Op, set[Value]],
        strip_drop_vals: set[Value],
) -> bool:
    n_chosen = len(slot_of_key)
    lo_s = base_slot
    hi_s = base_slot + n_chosen
    all_slots = set(range(lo_s, hi_s))

    def _is_clobber(op: Op) -> bool:
        if op in del_ops:
            return False
        if isinstance(op, ArrayCacheSuspend):
            return op.lo < lo_s
        if isinstance(op, (ArrayCacheLoad, BackEdge, ArrayBuf, ArrayLen, ArrayUnlock)):
            return False
        if isinstance(op, Release):
            return op.observed or not op.quiet
        if isinstance(op, CallC):
            return not op.pure
        if isinstance(op, StoreField):
            return op.offset in cached_field_offs or not is_non_clobbering(op)
        if isinstance(op, (DeleteField, ByteArrayExtend, StructPackInto, StructUnpackByteArray, *_ARRAY_MUT_OPS)):
            return True
        return not is_non_clobbering(op)

    def _register_edge_blk(src: Block, dst: Block, edge: Block) -> None:
        index[edge] = index[src]
        idom[edge] = src
        order.append(edge)
        for b_o in loops.values():
            if src in b_o and dst in b_o:
                b_o.add(edge)

    # Pass 1 (Backward fixpoint): `need_in[b]` = slots in `[lo_s, hi_s)` used on a clobber-free path in `body`
    # starting at entry of `b`. Clobbers kill demand before them so chains of clobbering blocks never reload.
    need_in: dict[Block, set[int]] = {b: set() for b in body}
    fp_changed = True
    while fp_changed:
        fp_changed = False
        for b in reversed(sorted_body):
            cur_n: set[int] = set()
            for succ in b.successors():
                if succ in body:
                    cur_n.update(need_in[succ])
            for op in reversed(b.ops):
                if _is_clobber(op):
                    cur_n = set()
                elif (pslot := planned_slot.get(op)) is not None:
                    cur_n.add(pslot)
            if cur_n != need_in[b]:
                need_in[b] = cur_n
                fp_changed = True

    # Precompute `need_before_op[b][j]` = slots needed on clobber-free paths starting at `b.ops[j]`.
    need_before_op: dict[Block, list[set[int]]] = {}
    for b in sorted_body:
        n_ops = len(b.ops)
        arr_n: list[set[int]] = [set() for _ in range(n_ops + 1)]
        cur_n = set()
        for succ in b.successors():
            if succ in body:
                cur_n.update(need_in[succ])
        arr_n[n_ops] = cur_n
        for j in range(n_ops - 1, -1, -1):
            op_j = b.ops[j]
            if _is_clobber(op_j):
                cur_n = set()
            else:
                cur_n = set(cur_n)
                if (pslot := planned_slot.get(op_j)) is not None:
                    cur_n.add(pslot)
            arr_n[j] = cur_n
        need_before_op[b] = arr_n

    # Landing blocks inside `body` entered from an in-body clobber arrive with invalidated cache (even in ST mode).
    landing_in_body: set[Block] = set()
    for b in sorted_body:
        for op in b.ops:
            land = getattr(op, 'landing', None)
            if land is not None and land.entry in body and _is_clobber(op):
                landing_in_body.add(land.entry)

    # Pass 2 (Forward fixpoint): track `(out_valid[b], out_may_hold[b])` with cold-edge reloads at `header` and
    # hot/cold merge blocks so hot paths stay free of suspends and reloads.
    pre_slots = set(need_in[header])
    out_valid: dict[Block, set[int]] = {pre: set(pre_slots)}
    out_may_hold: dict[Block, bool] = {pre: bool(pre_slots)}
    for b in sorted_body:
        out_valid[b] = set(all_slots)
        out_may_hold[b] = False
    in_valid: dict[Block, set[int]] = {b: set() for b in body}
    in_may_hold: dict[Block, bool] = {b: False for b in body}

    max_iters = len(body) * 4 + 8
    for _ in range(max_iters):
        fp_changed = False
        for b in sorted_body:
            ps = [p for p in b.preds if p in body or p is pre]
            is_forced_cold = b in landing_in_body or (bool(b.ops) and isinstance(b.ops[0], Resumed))
            if is_forced_cold:
                in_v: set[int] = set()
                im = any(out_may_hold[p] for p in ps) if ps else False
            elif b is header and pre_slots:
                in_v = set(pre_slots)
                im = True
            else:
                raw_iv = set.intersection(*(out_valid[p] for p in ps)) if ps else set()
                nb = need_in[b]
                if nb and not (nb <= raw_iv) and any(nb <= out_valid[p] for p in ps):
                    in_v = raw_iv | nb
                    im = True
                else:
                    in_v = raw_iv
                    im = any(out_may_hold[p] for p in ps)

            in_valid[b] = in_v
            in_may_hold[b] = im

            cur_v = set(in_v)
            cur_m = im
            nb_ops = need_before_op[b]
            for j, op in enumerate(b.ops):
                if _is_clobber(op):
                    cur_v = set()
                    cur_m = False
                elif (pslot := planned_slot.get(op)) is not None:
                    if pslot not in cur_v:
                        to_load = nb_ops[j] - cur_v
                        cur_v |= to_load
                        cur_m = True

            if cur_v != out_valid[b] or cur_m != out_may_hold[b]:
                out_valid[b] = cur_v
                out_may_hold[b] = cur_m
                fp_changed = True
        if not fp_changed:
            break

    # Profitability gate: only commit `ArrayCache` when at least one loop back-edge stays valid across iterations
    # AND total in-body reload slot work does not exceed cached array ops (avoids out-of-line reload thrashing in
    # hot-clobber loops where inline ST `ArrayIntItem` is faster and smaller).
    has_hot_backedge = bool(pre_slots) and any(pre_slots <= out_valid[p] for p in header.preds if p in body)
    if not has_hot_backedge:
        return False
    total_reload_slots = 0
    for b in sorted_body:
        cur_v = set(in_valid[b])
        nb_ops = need_before_op[b]
        for j, op in enumerate(b.ops):
            if _is_clobber(op):
                cur_v = set()
            elif (pslot := planned_slot.get(op)) is not None and pslot not in cur_v:
                to_load = nb_ops[j] - cur_v
                total_reload_slots += len(to_load)
                cur_v |= to_load
        iv_b = in_valid[b]
        if iv_b:
            for p in b.preds:
                if p in body:
                    total_reload_slots += len(iv_b - out_valid[p])
    if total_reload_slots > len(planned_slot):
        return False

    # Commit rewrites: pin owner classes, rewrite chosen array ops, strip elided LoadFields/GuardTypes/kills,
    # and mark BackEdges.
    for _, _, ocls, _ in slot_of_key:
        if ocls is not None and ocls not in graph.pins:
            graph.pins.append(ocls)

    for k, slot in slot_of_key.items():
        own, off, ocls, _ = k
        if off >= 0:
            for _, _, _, _, _, arr_ops_lf in field_cands.get(k, ()):
                for aop in arr_ops_lf:
                    aop.args[0] = own
                    ta.cast(ta.Any, aop).cache_slot = slot
                    ta.cast(ta.Any, aop).field_off = off
                    ta.cast(ta.Any, aop).owner_cls = ocls
        else:
            for aop in direct_cands.get(k, ()):
                aop.args[0] = own
                ta.cast(ta.Any, aop).cache_slot = slot
                ta.cast(ta.Any, aop).field_off = -1
                ta.cast(ta.Any, aop).owner_cls = None

    if strip_drop_vals:
        for ob in order:
            for oop in ob.ops:
                if oop.state is not None and oop.state.drops and any(v in strip_drop_vals for v in oop.state.drops):
                    st = oop.state
                    oop.state = graph.arena.alloc(
                        FrameState,
                        st.instr,
                        st.stack,
                        st.pending,
                        st.live,
                        tuple(v for v in st.drops if v not in strip_drop_vals),
                        st.callee,
                    )
            if ob.term is not None and isinstance(ob.term, Leave) and ob.term.state is not None:
                tst = ob.term.state
                if tst.drops and any(v in strip_drop_vals for v in tst.drops):
                    ob.term.state = graph.arena.alloc(
                        FrameState,
                        tst.instr,
                        tst.stack,
                        tst.pending,
                        tst.live,
                        tuple(v for v in tst.drops if v not in strip_drop_vals),
                        tst.callee,
                    )

    # Mark all `BackEdge`s in `body` to deopt on pending signals/GC so arrays can never resize behind the cache.
    for b in body:
        for op in b.ops:
            if isinstance(op, BackEdge):
                op.deopt_on_pending = True

    # Pass 3: Materialize `ArrayCacheLoad` (preheader, demand sites, cold edges) and `ArrayCacheSuspend` (clobbers,
    # exits) while deleting elided ops in a single pass over `sorted_body`.
    if pre_slots:
        _append_cache_load(pre.ops, graph, [slot_entry_by_slot[s] for s in sorted(pre_slots)])

    for b in sorted_body:
        cur_v = set(in_valid[b])
        cur_m = in_may_hold[b]
        nb_ops = need_before_op[b]
        new_ops_c: list[Op] = []
        b_mod = False
        for j, op in enumerate(b.ops):
            if op in del_ops:
                b_mod = True
                continue
            if (slfs := strip_rel_tail.get(op)) is not None:
                op.args = [op.args[0], *(a for a in op.args[1:] if a not in slfs)]
            if _is_clobber(op):
                if cur_m and not isinstance(op, Resumed):
                    if isinstance(op, ArrayCacheSuspend):
                        op.count = max(op.lo + op.count, hi_s) - op.lo
                    else:
                        _append_cache_suspend(new_ops_c, graph, lo_s, n_chosen)
                    b_mod = True
                cur_v = set()
                cur_m = False
                new_ops_c.append(op)
            else:
                if (pslot := planned_slot.get(op)) is not None and pslot not in cur_v:
                    to_load_list = sorted(nb_ops[j] - cur_v)
                    if to_load_list:
                        _append_cache_load(new_ops_c, graph, [slot_entry_by_slot[s] for s in to_load_list])
                        cur_v.update(to_load_list)
                        cur_m = True
                        b_mod = True
                new_ops_c.append(op)
        if b_mod:
            b.ops = new_ops_c

    # Emit cold-edge reloads for edges `p -> b` inside `body` where `in_valid[b] - out_valid[p]` is non-empty.
    seen_reload_edges: set[tuple[Block, Block]] = set()
    for b in sorted_body:
        iv_b = in_valid[b]
        if not iv_b:
            continue
        for p in list(b.preds):
            if p not in body or (p, b) in seen_reload_edges:
                continue
            missing = sorted(iv_b - out_valid[p])
            if not missing:
                continue
            seen_reload_edges.add((p, b))
            if isinstance(p.term, Jump) and p.term.target is b:
                _append_cache_load(p.ops, graph, [slot_entry_by_slot[s] for s in missing])
                out_valid[p] = out_valid[p] | set(missing)
                out_may_hold[p] = True
            else:
                edge = _split_edge(graph, p, b, 'acache_reload')
                if edge is not None:
                    _append_cache_load(edge.ops, graph, [slot_entry_by_slot[s] for s in missing])
                    _register_edge_blk(p, b, edge)
                    out_valid[edge] = out_valid[p] | set(missing)
                    out_may_hold[edge] = True
                    body.add(edge)

    # Emit `ArrayCacheSuspend(lo_s, n_chosen)` on normal loop exits where `out_may_hold[b]` is True.
    seen_exit_edges: set[tuple[Block, Block]] = set()
    for b in sorted_body:
        if out_may_hold[b]:
            for succ in list(b.successors()):
                if succ in body or succ not in index or (b, succ) in seen_exit_edges:
                    continue
                seen_exit_edges.add((b, succ))
                if (
                        isinstance(succ.term, Leave) and
                        all(isinstance(o, (ArrayUnlock, ArrayCacheSuspend)) for o in succ.ops)
                ):
                    continue
                if succ.ops and isinstance(succ.ops[0], Resumed):
                    continue
                if (
                        all(p in body for p in succ.preds) and
                        (not succ.ops or not isinstance(succ.ops[0], (LoadStack, Resumed)))
                ):
                    if succ.ops and isinstance(succ.ops[0], ArrayCacheSuspend):
                        prev_s = succ.ops[0]
                        nlo = min(prev_s.lo, lo_s)
                        nhi = max(prev_s.lo + prev_s.count, hi_s)
                        prev_s.lo = nlo
                        prev_s.count = nhi - nlo
                    else:
                        succ.ops.insert(
                            0,
                            ta.cast(Op, graph.add(graph.arena.alloc(ArrayCacheSuspend, lo=lo_s, count=n_chosen))),
                        )
                else:
                    edge = _split_edge(graph, b, succ, 'acache_exit')
                    if edge is not None:
                        edge.ops = [
                            ta.cast(Op, graph.add(graph.arena.alloc(ArrayCacheSuspend, lo=lo_s, count=n_chosen))),
                        ]
                        _register_edge_blk(b, succ, edge)

        for bop in b.ops:
            if isinstance(bop, (LoadField, DeleteField, DictItem)) and bop.landing is not None:
                le = bop.landing.entry
                if le not in body and le in index and (b, le) not in seen_exit_edges:
                    seen_exit_edges.add((b, le))
                    ins_p = 0
                    while ins_p < len(le.ops) and isinstance(le.ops[ins_p], (LoadStack, Resumed)):
                        ins_p += 1
                    le.ops.insert(
                        ins_p,
                        ta.cast(Op, graph.add(graph.arena.alloc(ArrayCacheSuspend, lo=lo_s, count=n_chosen))),
                    )

    return True


def _hoist_clobber_array_caches(graph: Graph) -> bool:
    """
    Hoist unhoisted `ArrayIntItem`/`StoreArrayInt`/`ArrayDoubleItem`/`StoreArrayDouble` ops inside loops that contain
    clobbering ops (Python calls, generics, leaves, loud releases) into reloadable stack-resident `ArrayCache` slots:
    - Preheader emits one batched `ArrayCacheLoad`.
    - Before any clobber run inside `body`, emit `ArrayCacheSuspend` (zero-call 2-instruction check in ST mode).
    - After a clobber run (only where cached slots are still live in `body`), emit one batched `ArrayCacheLoad`.
    - On loop exits, emit `ArrayCacheSuspend` (skipping pure-`Leave` exits since `_leave` unlocks all).
    - Elides single-block slot `LoadField` + `GuardType(array.array)` + `Close`/`Release` when all uses are rewritten.
    """

    if graph.observed or not _ARR.valid or _ARR.sizeof_c_int != 4:
        return False

    order = graph.reachable()
    if not any(
            isinstance(op, _CACHE_ARR_OPS) and op.cache_slot < 0 and len(op.args) in (2, 3)
            for b in order for op in b.ops
    ):
        return False

    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}
    loops = _natural_loops(order, idom)
    if not loops:
        return False

    idx_info = _ArrayCacheIndex(order)
    changed = False

    # Process outermost-to-innermost so outer loops hoist function/block-invariant arrays once instead of inner
    # loops reloading them on every outer iteration, while inner loops allocate disjoint higher slot ranges cleanly.
    for header, body in sorted(loops.items(), key=lambda kv: -len(kv[1])):
        outside = [p for p in header.preds if p in index and p not in body]
        if len(outside) != 1:
            continue
        pre = outside[0]
        if not isinstance(pre.term, Jump) or not all(_dominates(idom, header, b) for b in body):
            continue
        if any(isinstance(b.term, (Yield, Send)) for b in body):
            continue
        if isinstance(header.term, ForIter):
            ft_st = header.term.state
            if not (
                ft_st.callee is None and
                len(ft_st.stack) >= 2 and
                (
                    isinstance(ft_st.stack[-2].value, _VIRTUAL_ITERS) or
                    (
                        isinstance(it := ft_st.stack[-2].value, GetIter) and
                        it.kind in (range, list, tuple, str, bytes)
                    )
                )
            ):
                continue

        # Check exit edges can receive `ArrayCacheSuspend` safely (normal exits or `Leave`/`Return`/`Raise`).
        if any(
            not isinstance(b.term, (Jump, Branch, ForIter, Leave, Return, Raise))
            or (isinstance(b.term, Branch) and b.term.then is b.term.orelse)
            for b in body
            for s in b.successors()
            if s not in body
        ):
            continue

        sorted_body = sorted(body, key=lambda blk: index[blk])
        plan = _acache_plan_loop(sorted_body, body, pre, index, idom, idx_info)
        if plan is None:
            continue
        if _acache_commit_loop(
                graph,
                header,
                sorted_body,
                body,
                pre,
                index,
                idom,
                order,
                loops,
                *plan,
        ):
            changed = True

    return changed


def _elide_dead_materialize_locals(graph: Graph) -> bool:
    """
    Eliminate dead `MaterializeLocal(idx, raw[, live])` ops (most commonly loop-exit write-backs of loop-local
    unboxed integers right before `Return` or an unconditional overwrite): when `m` has zero uses and every path
    reachable from `m` reaches `Return`/`Leave`/`Raise` or unconditionally overwrites `idx` without any
    `LoadLocal(idx)`, `SwapLocal(idx)`, `BackEdge`, or Python-calling op, delete `m` and carry `(idx, raw[, live])`
    in cold `FrameState.pending`/`live` of any intervening state-bearing ops/terminators.
    """

    if graph.observed:
        return False

    order = graph.reachable()
    if not any(isinstance(op, MaterializeLocal) for b in order for op in b.ops):
        return False

    # Fold `UnboxInt`/`UnboxIntIndex`/`UnboxFloat` on 1-arg `MaterializeLocal` -> raw before dead-use check so
    # `MaterializeLocal` orphaned by `EscapeAnalysis` (e.g. virtualized `range(off, end)`) can be deleted immediately.
    unbox_repl: dict[Value, Value] = {}
    for b in order:
        new_ops: list[Op] | None = None
        for idx_op, op in enumerate(b.ops):
            repl_v: Value | None = None
            if isinstance(op, UnboxInt) and not op.maybe_null:
                cand = op.args[0]
                if isinstance(cand, MaterializeLocal) and len(cand.args) == 1 and cand.args[0].rep is Rep.INT:
                    repl_v = cand.args[0]
            elif isinstance(op, UnboxIntIndex) and (op.cls is None or op.cls is int):
                cand = op.args[0]
                if isinstance(cand, MaterializeLocal) and len(cand.args) == 1 and cand.args[0].rep is Rep.INT:
                    repl_v = cand.args[0]
            elif isinstance(op, UnboxFloat) and not op.maybe_null:
                cand = op.args[0]
                if isinstance(cand, MaterializeLocal) and len(cand.args) == 1 and cand.args[0].rep is Rep.FLOAT:
                    repl_v = cand.args[0]
            if repl_v is not None:
                unbox_repl[op] = repl_v
                if new_ops is None:
                    new_ops = list(b.ops[:idx_op])
            elif new_ops is not None:
                new_ops.append(op)
        if new_ops is not None:
            b.ops = new_ops

    changed = False
    if unbox_repl:
        graph.replace(unbox_repl)
        changed = True

    idom = dominators(order)
    used: set[Value] = set()
    for b in order:
        for phi in b.phis:
            used.update(phi.incoming)
        for op in b.ops:
            used.update(op.operands())
            if op.state is not None:
                used.update(op.state.values())
        if b.term is not None:
            used.update(b.term.operands())
            tst = getattr(b.term, 'state', None)
            if tst is not None:
                used.update(tst.values())

    for b_m in order:
        i_m = len(b_m.ops) - 1
        while i_m >= 0:
            m = b_m.ops[i_m]
            if (
                not isinstance(m, MaterializeLocal) or
                m in used or
                not (1 <= len(m.args) <= 2)
            ):
                i_m -= 1
                continue

            raw = m.args[0]
            if raw.rep not in (Rep.INT, Rep.FLOAT) and not isinstance(
                raw, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict),
            ):
                i_m -= 1
                continue
            live = m.args[1] if len(m.args) == 2 else None
            if live is not None and live.rep is not Rep.BOOL:
                i_m -= 1
                continue
            idx = m.index
            vr_refs: set[Value] = (
                {a for a in raw.args if a.rep is Rep.REF}
                if isinstance(raw, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)) else
                set()
            )
            vr_ref_locals: set[int] = {a.index for a in vr_refs if isinstance(a, LoadLocal)}

            state_ops: list[Op] = []
            state_terms: list[Block] = []
            back_edges_to_mark: list[BackEdge] = []
            ok = True

            def _scan_op(
                    op: Op,
                    blk: Block,
                    need_dom: bool,
                    _b_m: Block = b_m,
                    _idx: int = idx,
                    _state_ops: list[Op] = state_ops,
                    _back_edges: list[BackEdge] = back_edges_to_mark,
                    _vr_refs: set[Value] = vr_refs,
                    _vr_ref_locals: set[int] = vr_ref_locals,
            ) -> int:
                # 0 = continue, 1 = path stopped cleanly (overwrite), -1 = reject
                if _vr_refs:
                    if isinstance(op, (Close, Release)) and op.args and op.args[0] in _vr_refs:
                        return -1
                    if (
                        isinstance(op, (StoreField, ListAppend, SetFuncAttr)) and
                        op.owned and
                        len(op.args) >= 2 and
                        op.args[1] in _vr_refs
                    ):
                        return -1
                    if (
                        isinstance(op, (StoreListInt, StoreDictItem)) and
                        op.owned and
                        len(op.args) >= 3 and
                        op.args[2] in _vr_refs
                    ):
                        return -1
                    if isinstance(op, (StoreLocal, SwapLocal)) and op.args[0] in _vr_refs:
                        return -1
                    if (
                        _vr_ref_locals and
                        isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and
                        op.index in _vr_ref_locals
                    ):
                        return -1
                if isinstance(op, StoreLocal) and op.index == _idx:
                    return 1
                if isinstance(op, MaterializeLocal) and op.index == _idx:
                    return 1 if len(op.args) == 1 else -1
                if isinstance(op, (LoadLocal, SwapLocal)) and op.index == _idx:
                    return -1
                if isinstance(op, BackEdge):
                    st = op.state
                    if st is None or st.callee is not None:
                        return -1
                    if need_dom and not _dominates(idom, _b_m, blk):
                        return -1
                    if any(pi == _idx for pi, _ in st.pending) or any(li == _idx for li, _ in st.live):
                        return -1
                    _state_ops.append(op)
                    _back_edges.append(op)
                    return 0
                if isinstance(op, (Call, CallC, CallRecord, CallLruCache)) or not is_non_clobbering(op):
                    return -1
                st = op.state
                if st is not None:
                    if st.callee is not None:
                        return -1
                    if need_dom and not _dominates(idom, _b_m, blk):
                        return -1
                    if any(pi == _idx for pi, _ in st.pending) or any(li == _idx for li, _ in st.live):
                        return -1
                    _state_ops.append(op)
                return 0

            def _scan_term(
                    blk: Block,
                    need_dom: bool,
                    _b_m: Block = b_m,
                    _idx: int = idx,
                    _state_terms: list[Block] = state_terms,
            ) -> ta.Sequence[Block] | None:
                term = blk.term
                if isinstance(term, (Return, Leave)):
                    tst = getattr(term, 'state', None)
                    if tst is not None:
                        if tst.callee is not None:
                            return None
                        if need_dom and not _dominates(idom, _b_m, blk):
                            return None
                        if any(pi == _idx for pi, _ in tst.pending) or any(li == _idx for li, _ in tst.live):
                            return None
                        _state_terms.append(blk)
                    return ()
                if isinstance(term, (Jump, Branch)) and getattr(term, 'state', None) is None:
                    return term.successors()
                if isinstance(term, ForIter):
                    tst = term.state
                    if (
                        tst.callee is not None or
                        len(tst.stack) < 2 or
                        not (
                            isinstance(tst.stack[-2].value, _VIRTUAL_ITERS) or
                            (
                                isinstance(it := tst.stack[-2].value, GetIter) and
                                it.kind in (range, list, tuple, str, bytes)
                            )
                        )
                    ):
                        return None
                    if need_dom and not _dominates(idom, _b_m, blk):
                        return None
                    if any(pi == _idx for pi, _ in tst.pending) or any(li == _idx for li, _ in tst.live):
                        return None
                    _state_terms.append(blk)
                    return term.successors()
                return None

            stopped = False
            for j in range(i_m + 1, len(b_m.ops)):
                rc = _scan_op(b_m.ops[j], b_m, False)
                if rc < 0:
                    ok = False
                    break
                if rc > 0:
                    stopped = True
                    break

            work: list[Block] = []
            if ok and not stopped:
                succs0 = _scan_term(b_m, False)
                if succs0 is None:
                    ok = False
                else:
                    work.extend(succs0)

            visited: set[Block] = set()
            while ok and work:
                nb = work.pop()
                if nb is b_m:
                    ok = False
                    break
                if nb in visited:
                    continue
                visited.add(nb)
                nb_stopped = False
                for op in nb.ops:
                    rc = _scan_op(op, nb, True)
                    if rc < 0:
                        ok = False
                        break
                    if rc > 0:
                        nb_stopped = True
                        break
                if not ok or nb_stopped:
                    continue
                succs = _scan_term(nb, True)
                if succs is None:
                    ok = False
                    break
                work.extend(succs)

            if ok:
                ar = graph.arena
                for op in state_ops:
                    st = op.state
                    if st is not None:
                        op.state = ar.alloc(
                            FrameState,
                            st.instr,
                            st.stack,
                            tuple(sorted((*st.pending, (idx, raw)), key=lambda p: p[0])),
                            tuple(sorted((*st.live, (idx, live)), key=lambda p: p[0])) if live is not None else st.live,
                            st.drops,
                            st.callee,
                        )
                for blk in state_terms:
                    tst = getattr(blk.term, 'state')
                    new_live = (
                        tuple(sorted((*tst.live, (idx, live)), key=lambda p: p[0]))
                        if live is not None else
                        tst.live
                    )
                    setattr(
                        blk.term,
                        'state',
                        ar.alloc(
                            FrameState,
                            tst.instr,
                            tst.stack,
                            tuple(sorted((*tst.pending, (idx, raw)), key=lambda p: p[0])),
                            new_live,
                            tst.drops,
                            tst.callee,
                        ),
                    )
                for be in back_edges_to_mark:
                    be.deopt_on_pending = True
                del b_m.ops[i_m]
                changed = True

            i_m -= 1

    return changed


class HoistInvariants(Pass):
    @property
    def name(self) -> str:
        return 'hoist-invariants'

    def run(self, graph: Graph) -> bool:
        changed = _eliminate_self_stores(graph)
        if _detach_loop_resumed_blocks(graph):
            changed = True
        if _elide_range_idx_boxes(graph):
            changed = True

        for _scl_pass in range(16):
            if _elide_loop_scalar_local_boxes(graph):
                changed = True
            else:
                break

        # Run up to 2 passes so invariants hoisted from an inner loop (e.g. `self.data`, `GuardType`, `ArrayBuf`)
        # can lift cleanly out of enclosing outer loops too.
        for _pass_idx in range(2):
            pass_changed = self._hoist_once(graph)
            if pass_changed:
                changed = True
            else:
                break

        if _cache_loop_scalar_fields(graph):
            changed = True
        if _attach_array_locks(graph):
            changed = True
        if _hoist_clobber_array_caches(graph):
            changed = True
        if _elide_dead_materialize_locals(graph):
            changed = True
        return changed

    def _hoist_once(self, graph: Graph) -> bool:
        changed = False
        order = graph.reachable()
        idom = dominators(order)
        index = {b: i for i, b in enumerate(order)}
        loops = _natural_loops(order, idom)
        deleted_locals = {
            op.instr.oparg
            for b in order
            for op in b.ops
            if isinstance(op, Generic) and op.instr.opinfo.name == 'DELETE_FAST'
        }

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

            non_null, imm_types, tuple_lens, guarded_types, guarded_vsets = _entry_facts(
                graph, idom, pre, deleted_locals,
            )
            back_edge_blks = [b for b in body if header in b.successors()]
            nc_ok, back_edges = (False, []) if graph.observed else _is_non_clobbering_loop(body)
            frame_safe_ok = nc_ok
            if not nc_ok and not graph.observed:
                frame_safe_ok, back_edges = _is_frame_safe_loop(body)
            is_for_iter_loop = isinstance(header.term, ForIter)

            made: dict[tuple[ta.Any, ...], Op] = {}
            repl: dict[Value, Value] = {}
            used_nc_hoist = False
            skipped_guard_types: set[Value] = set()

            # Pre-pass: hoist loop-invariant `LoadLocal` for bound non-written locals BEFORE validating `entry` so
            # `while`-loop headers whose first guard uses a header `LoadLocal` (e.g. `while True: tmp[r].phi`) expose
            # a valid preheader `entry` state and let downstream `GuardType`/`LoadField`/`ArrayBuf` hoist cleanly!
            ll_repl: dict[Value, Value] = {}
            if frame_safe_ok:
                written_locals = {
                    op.index
                    for b in body
                    for op in b.ops
                    if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal))
                }
                bound_at_pre = _bound_locals_at(graph, idom, pre, deleted_locals, non_null)
                # Reuse any `LoadLocal` already live at the end of `pre` (not clobbered by a subsequent store or
                # non-pure call in `pre`) so hoisted `LoadLocal`s don't duplicate preheader params and break CSE.
                for pop in pre.ops:
                    if isinstance(pop, LoadLocal) and pop.index not in written_locals and pop.index in bound_at_pre:
                        made[(LoadLocal, pop.index)] = pop
                    elif isinstance(pop, (StoreLocal, SwapLocal, MaterializeLocal)):
                        made.pop((LoadLocal, pop.index), None)
                    elif not is_non_clobbering(pop):
                        made.clear()
                for b in sorted(body, key=lambda b: index[b]):
                    kept_ll: list[Op] = []
                    for op in b.ops:
                        if (
                            isinstance(op, LoadLocal) and
                            op.index not in written_locals and
                            op.index in bound_at_pre
                        ):
                            lkey: tuple[ta.Any, ...] = (LoadLocal, op.index)
                            first_ll = made.get(lkey)
                            if first_ll is None:
                                made[lkey] = op
                                pre.ops.append(op)
                                where[op] = pre
                                non_null.add(op)
                            else:
                                ll_repl[op] = first_ll

                            used_nc_hoist = True
                            changed = True
                            continue

                        kept_ll.append(op)

                    b.ops = kept_ll

                if ll_repl:
                    graph.replace(ll_repl)

            way = header.preds.index(pre)
            entry = entry.replaced({phi: phi.incoming[way] for phi in header.phis}, graph.arena)
            if ll_repl:
                entry = entry.replaced(ll_repl, graph.arena)
            # Drop statically-dead `live == False` pending locals on entry from `pre` (e.g. loop-header
            # `VirtualRecord`s from `lem_info` or loop-local unboxed counters whose `live` phi is `False` on entry)
            # so they don't reference header-defined values and block all invariant hoisting for the loop.
            dead_live = {
                li for li, lv in entry.live
                if isinstance(lv, ConstBool) and not lv.value
            }
            if dead_live:
                entry = graph.arena.alloc(
                    FrameState,
                    entry.instr,
                    entry.stack,
                    tuple((pi, pv) for pi, pv in entry.pending if pi not in dead_live),
                    tuple((li, lv) for li, lv in entry.live if li not in dead_live),
                    entry.drops,
                    entry.callee,
                )
            if any(where.get(v) in body or v not in where for v in entry.values()):
                if used_nc_hoist:
                    for be in back_edges:
                        be.deopt_on_pending = True
                continue

            has_delete_field = any(isinstance(op, DeleteField) for b in body for op in b.ops)
            stored_offsets = {op.offset for b in body for op in b.ops if isinstance(op, StoreField)}
            stored_member_ranges = [
                (op.offset, op.offset + MEMBER_BYTE_SIZES[op.kind])
                for b in body
                for op in b.ops if isinstance(op, StoreMember)
            ]
            has_dict_mut = any(isinstance(op, _DICT_MUT_OPS) for b in body for op in b.ops)
            has_list_mut = any(isinstance(op, _LIST_MUT_OPS) for b in body for op in b.ops)
            has_set_mut = any(isinstance(op, _SET_MUT_OPS) for b in body for op in b.ops)
            has_array_mut = any(isinstance(op, _ARRAY_MUT_OPS) for b in body for op in b.ops)
            has_call_c = any(isinstance(op, (CallC, ByteArrayExtend)) for b in body for op in b.ops)

            exits_ok = all(
                b.successors().count(s) == 1 and isinstance(b.term, (Jump, Branch, ForIter, Send))
                for b in body
                for s in b.successors()
                if s not in body
            )
            hoisted_ref_fields: list[tuple[Op, dict[Value, Value]]] = []
            cond_array_refs: set[Value] = set()
            skip_ops: set[Op] = set()

            # Pre-scan for conditional `GuardType(arg, cls, ver)` candidates in `nc_ok` loops: when a loop-invariant
            # non-null value `arg` is guarded with ONE uniform `(cls, ver)` inside `body`, is never null/type-tested
            # in `body`, and feeds an invariant `LoadField`/`LoadMember`/`Item` in `body`, hoist its `GuardType` to
            # `pre` so downstream conditional column loads / `ArrayBuf`s / `Length`s can hoist out of the loop too.
            cond_gt_cands: dict[Value, tuple[type, int]] = {}
            if nc_ok:
                gt_by_arg: dict[Value, tuple[type, int] | None] = {}
                gt_conflict: set[Value] = set()
                gt_has_load: set[Value] = set()
                for cb in body:
                    for cop in cb.ops:
                        if isinstance(cop, GuardType):
                            ca = cop.args[0]
                            if ca in where and where[ca] not in body and ca in non_null and ca not in guarded_types:
                                pair_gt = (cop.cls, cop.version)
                                if ca not in gt_by_arg:
                                    gt_by_arg[ca] = pair_gt
                                elif gt_by_arg[ca] != pair_gt:
                                    gt_by_arg[ca] = None
                        elif isinstance(cop, _COND_GUARD_CONFLICT_OPS):
                            for ca in cop.args:
                                gt_conflict.add(ca)
                        elif (
                            isinstance(cop, LoadField) and
                            cop.landing is None and
                            not cop.cold_attr and
                            not cop.keys_version and
                            cop.valid_offset == 0 and
                            not cop.has_default and
                            not has_delete_field and
                            cop.offset not in stored_offsets
                        ):
                            gt_has_load.add(cop.args[0])
                        elif isinstance(cop, (LoadMember, Item)):
                            gt_has_load.add(cop.args[0])
                cond_gt_cands = {
                    ca: gt_val
                    for ca, gt_val in gt_by_arg.items()
                    if gt_val is not None
                    and ca not in gt_conflict
                    and ca in gt_has_load
                }

            # Track `Length(kind, LoadField(owner, off))` already computed in `pre` (unclobbered through the end of
            # `pre`) so hoisted `Length(kind, LoadField(owner, off))` reuses the exact same SSA value (allowing
            # `AnalyzeIntRanges` to fold `0 <= i < len(soa)` against `range(len(soa))`).
            pre_lf_src: dict[Value, tuple[Value, int]] = {}
            pre_field_lens: dict[tuple[Value, int, type | None], Op] = {}
            for pop in pre.ops:
                if (
                    isinstance(pop, LoadField) and
                    pop.landing is None and
                    not pop.cold_attr and
                    not pop.keys_version and
                    pop.valid_offset == 0 and
                    not pop.has_default
                ):
                    pre_lf_src[pop] = (_strip_dup(pop.args[0]), pop.offset)
                elif isinstance(pop, Length) and (lsrc := pre_lf_src.get(_strip_dup(pop.args[0]))) is not None:
                    pre_field_lens[(lsrc[0], lsrc[1], pop.kind)] = pop
                elif isinstance(pop, StoreField):
                    for pk in [k for k in pre_field_lens if k[1] == pop.offset]:
                        del pre_field_lens[pk]
                elif isinstance(pop, DeleteField):
                    pre_field_lens.clear()
                elif not is_non_clobbering(pop):
                    pre_field_lens.clear()
                else:
                    if isinstance(pop, _LIST_MUT_OPS):
                        for pk in [k for k in pre_field_lens if k[2] is list]:
                            del pre_field_lens[pk]
                    if isinstance(pop, _DICT_MUT_OPS):
                        for pk in [k for k in pre_field_lens if k[2] is dict]:
                            del pre_field_lens[pk]
                    if isinstance(pop, _SET_MUT_OPS):
                        for pk in [k for k in pre_field_lens if k[2] is set]:
                            del pre_field_lens[pk]
                    if isinstance(pop, _ARRAY_MUT_OPS):
                        for pk in [k for k in pre_field_lens if k[2] is array.array]:
                            del pre_field_lens[pk]
                    if isinstance(pop, (CallC, ByteArrayExtend)):
                        for pk in [k for k in pre_field_lens if k[2] is bytearray]:
                            del pre_field_lens[pk]

            for b in sorted(body, key=lambda b: index[b]):
                doms_all_be = bool(back_edge_blks) and all(_dominates(idom, b, beb) for beb in back_edge_blks)
                kept: list[Op] = []
                for j, op in enumerate(b.ops):
                    if op in skip_ops:
                        continue

                    if repl:
                        for ai, a in enumerate(op.args):
                            if a in repl:
                                op.args[ai] = repl[a]

                    # 1. Fused `(LoadTupleItem|TupleItem|LoadField|ReadGlobal) -> Unbox* -> Close`
                    if doms_all_be and isinstance(op, (LoadTupleItem, TupleItem)):
                        arg = op.args[0]
                        t_ok = (
                            arg in where and
                            where[arg] not in body and
                            imm_types.get(arg) is tuple and
                            (isinstance(op, LoadTupleItem) or op.index < tuple_lens.get(arg, -1))
                        )
                        if t_ok and op.borrowed and (bfused := _find_borrowed_tuple_unbox(b, j, op, order)) is not None:
                            u_op_b, sops_b = bfused
                            fkey_b: tuple[ta.Any, ...] = ('tuple_unbox', arg, op.index, type(u_op_b))
                            first_b = made.get(fkey_b)
                            if first_b is None:
                                if isinstance(op, LoadTupleItem):
                                    op.state = entry
                                u_op_b.state = entry
                                pre.ops.extend((op, u_op_b))
                                where[op] = pre
                                where[u_op_b] = pre
                                made[fkey_b] = u_op_b
                                target_ub: Value = u_op_b
                            else:
                                repl[u_op_b] = first_b
                                target_ub = first_b

                            for sop in sops_b:
                                if sop.state is not None:
                                    sop.state = _replace_state_unboxed(sop.state, {op: target_ub})

                            skip_ops.add(u_op_b)
                            changed = True
                            continue

                        if t_ok and not op.borrowed and (fused := _find_fused_unbox(b, j, op, order)) is not None:
                            u_op, cl_op, sops = fused
                            fkey: tuple[ta.Any, ...] = ('tuple_unbox', arg, op.index, type(u_op))
                            first = made.get(fkey)
                            if first is None:
                                if isinstance(op, LoadTupleItem):
                                    op.state = entry
                                u_op.state = _with_drop(entry, op)
                                new_cl = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[op])))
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
                            op.offset == _CELL_REF and
                            not op.attr and
                            op.valid_offset == 0 and
                            (
                                isinstance(arg, LoadLocal) or
                                (isinstance(arg, Const) and isinstance(arg.obj, types.CellType))
                            )
                        )
                        lf_ok = (
                            op.landing is None and
                            not op.cold_attr and
                            not op.keys_version and
                            arg in where and
                            where[arg] not in body and
                            (
                                (
                                    (arg in guarded_types or arg in guarded_vsets) and
                                    arg not in skipped_guard_types
                                ) or
                                is_cell_load
                            ) and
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
                                    new_cl = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[op])))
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

                        if (
                            lf_ok and
                            not op.has_default and
                            (fb := _find_fused_bool(b, j, op, order)) is not None
                        ):
                            b_op, cl_b = fb
                            if is_for_iter_loop or not _feeds_loop_exit(b_op, body):
                                fkey = ('field_bool', arg, op.offset)
                                first = made.get(fkey)
                                if first is None:
                                    op.state = entry
                                    b_op.state = _with_drop(entry, op)
                                    pre.ops.extend((op, b_op))
                                    where[op] = pre
                                    where[b_op] = pre
                                    if cl_b is not None:
                                        new_cl = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[op])))
                                        pre.ops.append(new_cl)
                                        where[new_cl] = pre
                                    made[fkey] = b_op
                                else:
                                    repl[b_op] = first

                                skip_ops.add(b_op)
                                if cl_b is not None:
                                    skip_ops.add(cl_b)
                                used_nc_hoist = True
                                changed = True
                                continue

                        if (
                            lf_ok and
                            exits_ok and
                            not op.has_default and
                            (ref_kill := _can_hoist_owned_load_field(
                                b,
                                j,
                                op,
                                body,
                                order,
                                idom,
                                back_edge_blks,
                            )) is not None
                        ):
                            rkey: tuple[ta.Any, ...] = ('field_ref', arg, op.offset)
                            first_ref = made.get(rkey)
                            if first_ref is None:
                                op.state = entry
                                pre.ops.append(op)
                                where[op] = pre
                                made[rkey] = op
                                non_null.add(op)
                                entry = _with_drop(entry, op)
                                hoisted_ref_fields.append((op, {op: op}))
                            else:
                                repl[op] = first_ref
                                for h_op, h_map in hoisted_ref_fields:
                                    if h_op is first_ref:
                                        h_map[op] = first_ref
                                        break

                            skip_ops.add(ref_kill)
                            used_nc_hoist = True
                            changed = True
                            continue

                    if (
                        nc_ok and
                        not doms_all_be and
                        exits_ok and
                        _ARR.valid and
                        not has_array_mut and
                        not has_delete_field and
                        isinstance(op, LoadField) and op.landing is None and not op.cold_attr and
                        not op.keys_version and
                        op.valid_offset == 0 and
                        not op.has_default
                    ):
                        arg = op.args[0]
                        if (
                            arg in where and
                            where[arg] not in body and
                            (arg in guarded_types or arg in guarded_vsets) and
                            arg not in skipped_guard_types and
                            op.offset not in stored_offsets and
                            (cond_arr := _find_cond_array_field_uses(b, j, op, body, order)) is not None
                        ):
                            c_kill, c_gts, c_aops = cond_arr
                            rkey = ('field_ref', arg, op.offset)
                            first_ref = made.get(rkey)
                            if first_ref is None:
                                op.state = entry
                                pre.ops.append(op)
                                where[op] = pre
                                made[rkey] = op
                                non_null.add(op)
                                entry = _with_drop(entry, op)
                                hoisted_ref_fields.append((op, {op: op}))
                                target_ref: Value = op
                            else:
                                repl[op] = first_ref
                                for h_op, h_map in hoisted_ref_fields:
                                    if h_op is first_ref:
                                        h_map[op] = first_ref
                                        break
                                target_ref = first_ref

                            gt_t = guarded_types.get(target_ref)
                            if not ((gt_t is not None and gt_t[0] is array.array) or target_ref.type is array.array):
                                cond_array_refs.add(target_ref)
                                for aop in c_aops:
                                    aop.check_type = True
                                if array.array not in graph.pins:
                                    graph.pins.append(array.array)

                            skip_ops.add(c_kill)
                            skip_ops.update(c_gts)
                            used_nc_hoist = True
                            changed = True
                            continue

                        if (
                            arg in where and
                            where[arg] not in body and
                            (arg in guarded_types or arg in guarded_vsets) and
                            arg not in skipped_guard_types and
                            op.offset not in stored_offsets and
                            (cond_len := _find_cond_len_field_uses(b, j, op, body, order, idom)) is not None
                        ):
                            cl_gt, cl_len, cl_kill, cl_dops, cl_dleaves = cond_len
                            cl_mut_ok = (
                                cl_len.kind in _IMMUTABLE_LEN_KINDS or
                                (cl_len.kind is list and not has_list_mut) or
                                (cl_len.kind is dict and not has_dict_mut) or
                                (cl_len.kind is set and not has_set_mut) or
                                (cl_len.kind is bytearray and not has_call_c) or
                                (cl_len.kind is array.array and not has_array_mut)
                            )
                            if cl_mut_ok and (is_for_iter_loop or not _feeds_loop_exit(cl_len, body)):
                                flkey: tuple[ta.Any, ...] = ('field_len', arg, op.offset, cl_len.kind)
                                prev_fl = pre_field_lens.get((_strip_dup(arg), op.offset, cl_len.kind))
                                first_fl = prev_fl if prev_fl is not None else made.get(flkey)
                                if first_fl is None:
                                    op.state = entry
                                    cl_gt.state = _with_drop(entry, op)
                                    cl_len.state = _with_drop(entry, op)
                                    new_cl = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[op])))
                                    pre.ops.extend((op, cl_gt, cl_len, new_cl))
                                    where[op] = pre
                                    where[cl_gt] = pre
                                    where[cl_len] = pre
                                    where[new_cl] = pre
                                    made[flkey] = cl_len
                                    pre_field_lens[(_strip_dup(arg), op.offset, cl_len.kind)] = cl_len
                                else:
                                    repl[cl_len] = first_fl

                                for dop in cl_dops:
                                    if dop.state is not None and any(v is op for v in dop.state.drops):
                                        dst = dop.state
                                        dop.state = graph.arena.alloc(
                                            FrameState,
                                            dst.instr,
                                            dst.stack,
                                            dst.pending,
                                            dst.live,
                                            tuple(v for v in dst.drops if v is not op),
                                            dst.callee,
                                        )
                                for dlb in cl_dleaves:
                                    if isinstance(dlb.term, Leave) and any(v is op for v in dlb.term.state.drops):
                                        tst = dlb.term.state
                                        dlb.term.state = graph.arena.alloc(
                                            FrameState,
                                            tst.instr,
                                            tst.stack,
                                            tst.pending,
                                            tst.live,
                                            tuple(v for v in tst.drops if v is not op),
                                            tst.callee,
                                        )

                                skip_ops.add(cl_gt)
                                skip_ops.add(cl_len)
                                skip_ops.add(cl_kill)
                                used_nc_hoist = True
                                changed = True
                                continue

                    if nc_ok and doms_all_be and isinstance(op, LoadMember) and not has_call_c:
                        arg = op.args[0]
                        m_lo = op.offset
                        m_hi = m_lo + MEMBER_BYTE_SIZES[op.kind]
                        lm_ok = (
                            arg in where and
                            where[arg] not in body and
                            (arg in guarded_types or arg in guarded_vsets) and
                            arg not in skipped_guard_types and
                            not any(m_lo < s_hi and s_lo < m_hi for s_lo, s_hi in stored_member_ranges) and
                            (op.state is None or is_for_iter_loop or not _feeds_loop_exit(op, body))
                        )
                        if lm_ok:
                            mkey: tuple[ta.Any, ...] = ('member', arg, op.offset, op.kind)
                            first_m = made.get(mkey)
                            if first_m is None:
                                if op.state is not None:
                                    op.state = entry
                                pre.ops.append(op)
                                where[op] = pre
                                made[mkey] = op
                            else:
                                repl[op] = first_m
                            used_nc_hoist = True
                            changed = True
                            continue

                    if nc_ok and isinstance(op, ReadGlobal) and not has_dict_mut:
                        if (fused := _find_fused_unbox(b, j, op, order)) is not None:
                            u_op, cl_op, sops = fused
                            if (
                                (doms_all_be or _global_is_compact_prim(op, u_op)) and
                                (is_for_iter_loop or not _feeds_loop_exit(u_op, body))
                            ):
                                fkey = ('global_unbox', id(op.globals), id(op.builtins), op.global_name, type(u_op))
                                first = made.get(fkey)
                                if first is None:
                                    op.state = entry
                                    u_op.state = _with_drop(entry, op)
                                    new_cl = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[op])))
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

                        if doms_all_be and (fb := _find_fused_bool(b, j, op, order)) is not None:
                            b_op, cl_b = fb
                            if is_for_iter_loop or not _feeds_loop_exit(b_op, body):
                                fkey = ('global_bool', id(op.globals), id(op.builtins), op.global_name)
                                first = made.get(fkey)
                                if first is None:
                                    op.state = entry
                                    b_op.state = _with_drop(entry, op)
                                    pre.ops.extend((op, b_op))
                                    where[op] = pre
                                    where[b_op] = pre
                                    if cl_b is not None:
                                        new_cl = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[op])))
                                        pre.ops.append(new_cl)
                                        where[new_cl] = pre
                                    made[fkey] = b_op
                                else:
                                    repl[b_op] = first

                                skip_ops.add(b_op)
                                if cl_b is not None:
                                    skip_ops.add(cl_b)
                                used_nc_hoist = True
                                changed = True
                                continue

                        if (
                            doms_all_be and
                            exits_ok and
                            (ref_kill := _can_hoist_owned_load_field(
                                b,
                                j,
                                op,
                                body,
                                order,
                                idom,
                                back_edge_blks,
                            )) is not None
                        ):
                            rkey = ('global_ref', id(op.globals), id(op.builtins), op.global_name)
                            first_ref = made.get(rkey)
                            if first_ref is None:
                                op.state = entry
                                pre.ops.append(op)
                                where[op] = pre
                                made[rkey] = op
                                non_null.add(op)
                                entry = _with_drop(entry, op)
                                hoisted_ref_fields.append((op, {op: op}))
                            else:
                                repl[op] = first_ref
                                for h_op, h_map in hoisted_ref_fields:
                                    if h_op is first_ref:
                                        h_map[op] = first_ref
                                        break

                            skip_ops.add(ref_kill)
                            used_nc_hoist = True
                            changed = True
                            continue

                    if (
                        doms_all_be and
                        isinstance(op, (DictItem, DictGet)) and
                        (op.frozen or (nc_ok and not has_dict_mut))
                    ):
                        d_arg, k_arg = op.args[0], op.args[1]
                        gt_d = guarded_types.get(d_arg)
                        def_ok = (
                            isinstance(op, DictItem) or
                            (op.args[2] in where and where[op.args[2]] not in body)
                        )
                        d_type_ok = (
                            imm_types.get(d_arg) is frozendict
                            if op.frozen else
                            (gt_d is not None and gt_d[0] is dict and d_arg not in skipped_guard_types)
                        )
                        dict_ok = (
                            (not isinstance(op, DictItem) or op.landing is None) and
                            d_arg in where and where[d_arg] not in body and
                            k_arg in where and where[k_arg] not in body and
                            d_type_ok and
                            _is_pure_dict_key(k_arg, op.key_type, imm_types) and
                            def_ok
                        )
                        if dict_ok:
                            dk_sig = _dict_hoist_key(k_arg)
                            d_base: tuple[ta.Any, ...] = (
                                (DictItem, d_arg, dk_sig)
                                if isinstance(op, DictItem) else
                                (DictGet, d_arg, dk_sig, op.args[2])
                            )
                            if (fused := _find_fused_unbox(b, j, op, order)) is not None:
                                u_op, cl_op, sops = fused
                                if is_for_iter_loop or not _feeds_loop_exit(u_op, body):
                                    fkey = ('dict_unbox', d_base, type(u_op))
                                    first = made.get(fkey)
                                    if first is None:
                                        op.state = entry
                                        u_op.state = _with_drop(entry, op)
                                        new_cl = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[op])))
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
                                    if not op.frozen:
                                        used_nc_hoist = True
                                    changed = True
                                    continue

                            if (fb := _find_fused_bool(b, j, op, order)) is not None:
                                b_op, cl_b = fb
                                if is_for_iter_loop or not _feeds_loop_exit(b_op, body):
                                    fkey = ('dict_bool', d_base)
                                    first = made.get(fkey)
                                    if first is None:
                                        op.state = entry
                                        b_op.state = _with_drop(entry, op)
                                        pre.ops.extend((op, b_op))
                                        where[op] = pre
                                        where[b_op] = pre
                                        if cl_b is not None:
                                            new_cl = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[op])))
                                            pre.ops.append(new_cl)
                                            where[new_cl] = pre
                                        made[fkey] = b_op
                                    else:
                                        repl[b_op] = first

                                    skip_ops.add(b_op)
                                    if cl_b is not None:
                                        skip_ops.add(cl_b)
                                    if not op.frozen:
                                        used_nc_hoist = True
                                    changed = True
                                    continue

                            if (
                                nc_ok and
                                exits_ok and
                                (ref_kill := _can_hoist_owned_load_field(
                                    b,
                                    j,
                                    op,
                                    body,
                                    order,
                                    idom,
                                    back_edge_blks,
                                )) is not None
                            ):
                                rkey = ('dict_ref', d_base)
                                first_ref = made.get(rkey)
                                if first_ref is None:
                                    op.state = entry
                                    pre.ops.append(op)
                                    where[op] = pre
                                    made[rkey] = op
                                    non_null.add(op)
                                    entry = _with_drop(entry, op)
                                    hoisted_ref_fields.append((op, {op: op}))
                                else:
                                    repl[op] = first_ref
                                    for h_op, h_map in hoisted_ref_fields:
                                        if h_op is first_ref:
                                            h_map[op] = first_ref
                                            break

                                skip_ops.add(ref_kill)
                                if not op.frozen:
                                    used_nc_hoist = True
                                changed = True
                                continue

                    # 2. Single-op hoisting (unconditional immutable + non-clobbering mutable guards/lengths/pure ops)
                    key: tuple[ta.Any, ...] | None = None
                    needs_state = True
                    nc_needed = False

                    if isinstance(op, Const):
                        key = (Const, id(op.obj))
                        needs_state = False

                    elif isinstance(op, ConstInt):
                        key = (ConstInt, op.value)
                        needs_state = False

                    elif isinstance(op, ConstFloat):
                        key = (ConstFloat, repr(op.obj))
                        needs_state = False

                    elif isinstance(op, ConstBool):
                        key = (ConstBool, op.value)
                        needs_state = False

                    elif doms_all_be and isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and \
                            not getattr(op, 'maybe_null', False):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (type(op), arg)

                    elif doms_all_be and isinstance(op, GuardIs):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (GuardIs, arg, id(op.obj))

                    elif doms_all_be and isinstance(op, GuardCFunction):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body and arg in non_null:
                            key = (GuardCFunction, arg, id(op.func))

                    elif doms_all_be and isinstance(op, GuardType) and op.cls in IMMUTABLE_TYPES:
                        arg = op.args[0]
                        if arg in where and where[arg] not in body and arg in non_null:
                            key = (GuardType, arg, id(op.cls), op.version)

                    elif isinstance(op, Length) and op.kind in _IMMUTABLE_LEN_KINDS:
                        arg = op.args[0]
                        if arg in where and where[arg] not in body and imm_types.get(arg) is op.kind:
                            key = (Length, arg, op.kind)

                    elif doms_all_be and isinstance(op, Contains) and op.kind is frozendict:
                        n_arg, h_arg = op.args[0], op.args[1]
                        if (
                            h_arg in where and
                            where[h_arg] not in body and
                            n_arg in where and
                            where[n_arg] not in body and
                            imm_types.get(h_arg) is frozendict and
                            _is_pure_dict_key(n_arg, op.key_type, imm_types)
                        ):
                            key = (Contains, frozendict, h_arg, _dict_hoist_key(n_arg), op.negate)

                    elif isinstance(op, IntToFloat) and (not op.exact or doms_all_be):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (IntToFloat, op.exact, arg)
                            needs_state = op.exact

                    elif isinstance(op, (FloatNeg, FloatAbs)):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (type(op), arg)
                            needs_state = False

                    elif doms_all_be and isinstance(op, (FloatSqrt, FloatToInt)):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (type(op), arg)

                    elif doms_all_be and isinstance(op, FloatTrig):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body:
                            key = (FloatTrig, op.op, arg)

                    elif isinstance(op, (IntCompare, FloatCompare)):
                        a0, a1 = op.args
                        if a0 in where and where[a0] not in body and a1 in where and where[a1] not in body:
                            key = (type(op), op.cond, a0, a1)
                            needs_state = False

                    elif isinstance(op, FloatBinary) and op.op in _HOIST_FLOAT_BINOPS:
                        a0, a1 = op.args
                        if a0 in where and where[a0] not in body and a1 in where and where[a1] not in body:
                            key = (FloatBinary, op.op, a0, a1)
                            needs_state = op.state is not None

                    elif doms_all_be and isinstance(op, IntBinary) and op.op in _HOIST_INT_BINOPS:
                        a0, a1 = op.args
                        if a0 in where and where[a0] not in body and a1 in where and where[a1] not in body:
                            key = (IntBinary, op.op, a0, a1)
                            needs_state = op.state is not None

                    elif (
                        frame_safe_ok and isinstance(op, GuardType) and
                        (
                            (doms_all_be and (nc_ok or op.cls in _IMMUTABLE_OB_TYPE_CLASSES)) or
                            (nc_ok and cond_gt_cands.get(op.args[0]) == (op.cls, op.version))
                        )
                    ):
                        arg = op.args[0]
                        prev_gt = guarded_types.get(arg)
                        if (
                            arg in where and
                            where[arg] not in body and
                            arg in non_null and
                            (prev_gt is None or prev_gt == (op.cls, op.version))
                        ):
                            key = (GuardType, arg, id(op.cls), op.version)
                            nc_needed = True
                        else:
                            skipped_guard_types.add(arg)

                    elif frame_safe_ok and doms_all_be and isinstance(op, ArrayBuf):
                        is_ba_buf = op.typecode == 'ba'
                        mut_ok_b = (nc_ok and not has_call_c) if is_ba_buf else (not has_array_mut)
                        want_cls: type = bytearray if is_ba_buf else array.array
                        arg = op.args[0]
                        gt_info = guarded_types.get(arg)
                        is_arr = (
                            op.check_type or
                            (gt_info is not None and gt_info[0] is want_cls) or
                            arg.type is want_cls
                        )
                        if (
                            mut_ok_b and
                            arg in where and
                            where[arg] not in body and
                            is_arr and
                            (nc_ok or (not is_ba_buf and _is_local_nonescaping_array(arg, order, body, graph.argcount)))
                        ):
                            key = (ArrayBuf, arg, op.typecode, op.fmt)
                            needs_state = False
                            nc_needed = True

                    elif frame_safe_ok and doms_all_be and isinstance(op, ArrayLen):
                        is_ba_len = isinstance(op.args[1], ArrayBuf) and op.args[1].typecode == 'ba'
                        mut_ok_l = (nc_ok and not has_call_c) if is_ba_len else (not has_array_mut)
                        want_cls_l: type = bytearray if is_ba_len else array.array
                        arg = op.args[0]
                        gt_info = guarded_types.get(arg)
                        is_arr = (
                            (isinstance(op.args[1], ArrayBuf) and op.args[1].check_type) or
                            (gt_info is not None and gt_info[0] is want_cls_l) or
                            arg.type is want_cls_l
                        )
                        if (
                            mut_ok_l and
                            arg in where and
                            where[arg] not in body and
                            op.args[1] in where and
                            where[op.args[1]] not in body and
                            is_arr and
                            (nc_ok or (not is_ba_len and _is_local_nonescaping_array(arg, order, body, graph.argcount)))
                        ):
                            key = (ArrayLen, arg, op.args[1])
                            needs_state = False
                            nc_needed = True

                    elif nc_ok and isinstance(op, GuardFunction):
                        key = (
                            GuardFunction, id(op.func), op.version, id(op.code),
                            id(op.defaults) if op.defaults is not None else 0,
                            id(op.kwdefaults) if op.kwdefaults is not None else 0,
                            op.own,
                        )
                        nc_needed = True

                    elif nc_ok and isinstance(op, GuardClassVersion):
                        arg = op.args[0]
                        if arg in where and where[arg] not in body and arg in non_null:
                            key = (GuardClassVersion, arg, op.version)
                            nc_needed = True

                    elif nc_ok and isinstance(op, GuardGlobal) and not has_dict_mut:
                        key = (GuardGlobal, id(op.globals), id(op.builtins), op.global_name, id(op.obj))
                        nc_needed = True

                    elif (
                        nc_ok and
                        isinstance(op, GuardCell) and
                        not has_delete_field and
                        _CELL_REF not in stored_offsets and
                        (doms_all_be or isinstance(op.obj, (type, types.FunctionType, types.BuiltinFunctionType)))
                    ):
                        key = (GuardCell, id(op.cell), id(op.obj))
                        nc_needed = True

                    elif nc_ok and doms_all_be:
                        if isinstance(op, GuardVersionSet):
                            arg = op.args[0]
                            if arg in where and where[arg] not in body and arg in non_null:
                                key = (
                                    GuardVersionSet, arg, id(op.base), op.attr, op.kind, op.offset, op.member_kind,
                                    id(op.method_func), op.versions, op.extra_checks,
                                )
                                nc_needed = True

                        elif isinstance(op, GuardUnshadowed) and not has_delete_field:
                            arg = op.args[0]
                            gt_info = guarded_types.get(arg)
                            if (
                                arg in where and
                                where[arg] not in body and
                                gt_info is not None and
                                gt_info[0] is op.cls and
                                arg not in skipped_guard_types
                            ):
                                key = (
                                    GuardUnshadowed,
                                    arg,
                                    id(op.cls),
                                    op.keys_version,
                                    op.valid_offset,
                                    op.attr if op.managed_dict else '',
                                )
                                nc_needed = True

                        elif isinstance(op, GuardNoDict) and not has_delete_field:
                            arg = op.args[0]
                            if (
                                arg in where and
                                where[arg] not in body and
                                arg in guarded_types and
                                arg not in skipped_guard_types
                            ):
                                key = (GuardNoDict, arg, op.offset)
                                nc_needed = True

                        elif isinstance(op, Length):
                            arg = op.args[0]
                            gt_l = guarded_types.get(arg)
                            mut_ok = (
                                (op.kind is list and not has_list_mut) or
                                (op.kind is dict and not has_dict_mut) or
                                (op.kind is set and not has_set_mut) or
                                (op.kind is bytearray and not has_call_c) or
                                (op.kind is array.array and not has_array_mut)
                            )
                            type_ok = (
                                imm_types.get(arg) is op.kind or
                                (gt_l is not None and gt_l[0] is op.kind and arg not in skipped_guard_types)
                            )
                            if mut_ok and arg in where and where[arg] not in body and type_ok:
                                if (
                                    isinstance(arg, LoadField) and
                                    arg.landing is None and
                                    not arg.cold_attr and
                                    not arg.keys_version and
                                    arg.valid_offset == 0 and
                                    not arg.has_default and
                                    (prev_len := pre_field_lens.get(
                                        (_strip_dup(arg.args[0]), arg.offset, op.kind),
                                    )) is not None
                                ):
                                    repl[op] = prev_len
                                    used_nc_hoist = True
                                    changed = True
                                    continue
                                key = (Length, arg, op.kind)
                                nc_needed = True

                        elif isinstance(op, Contains) and op.kind is dict and not has_dict_mut:
                            needle, haystack = op.args[0], op.args[1]
                            gt_h = guarded_types.get(haystack)
                            if (
                                needle in where and
                                where[needle] not in body and
                                haystack in where and
                                where[haystack] not in body and
                                gt_h is not None and
                                gt_h[0] is dict and
                                haystack not in skipped_guard_types and
                                _is_pure_dict_key(needle, op.key_type, imm_types)
                            ):
                                key = (Contains, dict, haystack, _dict_hoist_key(needle), op.negate)
                                nc_needed = True

                    if key is None:
                        if (
                            isinstance(op, GuardVersionSet) or
                            (isinstance(op, GuardType) and guarded_types.get(op.args[0]) != (op.cls, op.version))
                        ):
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
                        if isinstance(op, _NON_NULL_DEFS):
                            non_null.add(op)
                        if isinstance(op, GuardType):
                            guarded_types[op.args[0]] = (op.cls, op.version)
                            if op.cls in IMMUTABLE_TYPES:
                                imm_types[op.args[0]] = op.cls

                        elif isinstance(op, GuardVersionSet):
                            guarded_vsets.add(op.args[0])

                        elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)):
                            imm_types[op.args[0]] = int if isinstance(op, UnboxInt) else float

                    elif op.rep is not None:
                        repl[op] = first

                    if nc_needed:
                        used_nc_hoist = True
                    changed = True

                b.ops = kept

            # Finalize hoisted owned `LoadField` refs: update in-body `FrameState`s and emit `Close` on exits.
            if hoisted_ref_fields:
                exit_edges = [
                    (eb, s)
                    for eb in body
                    for s in eb.successors()
                    if s not in body
                ]
                exit_targets: list[Block] = []
                leave_exits: list[Block] = []
                seen_leave_exits: set[Block] = set()
                for src_b, dst_b in exit_edges:
                    if dst_b.ops and isinstance(dst_b.ops[0], Resumed) and isinstance(dst_b.term, Leave):
                        # Entered only via `resuming.py` from an in-body spliced call, which already closed
                        # `state.drops` (including `h_op`) before jumping here.
                        continue

                    if _is_loop_leave_exit(dst_b, body):
                        if dst_b not in seen_leave_exits:
                            seen_leave_exits.add(dst_b)
                            leave_exits.append(dst_b)
                        continue

                    if len(dst_b.preds) == 1:
                        exit_targets.append(dst_b)
                    else:
                        edge = _split_edge(graph, src_b, dst_b, 'hoist_close')
                        if edge is not None:
                            order.append(edge)
                            index[edge] = len(order) - 1
                            exit_targets.append(edge)

                for h_op, h_map in hoisted_ref_fields:
                    for b in body:
                        for op in b.ops:
                            if op.state is not None:
                                op.state = _rewrite_state_hoisted_ref(op.state, h_map, h_op)

                        if b.term is not None:
                            term_st: FrameState | None = getattr(b.term, 'state', None)
                            if term_st is not None:
                                setattr(b.term, 'state', _rewrite_state_hoisted_ref(term_st, h_map, h_op))
                            if isinstance(b.term, Return) and b.term.value is not h_op:
                                cl_r = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[h_op])))
                                b.ops.append(cl_r)
                                where[cl_r] = b

                    for r_exit in leave_exits:
                        if not isinstance(r_exit.term, Leave):
                            continue
                        for rop in r_exit.ops:
                            if rop.state is not None:
                                rop.state = _rewrite_state_hoisted_ref(rop.state, h_map, h_op)
                        r_exit.term.state = _rewrite_state_hoisted_ref(r_exit.term.state, h_map, h_op)

                    for tgt in exit_targets:
                        cl_e = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[h_op])))
                        tgt.ops.insert(0, cl_e)
                        where[cl_e] = tgt

            if repl:
                graph.replace(repl)

            # Post-pass: hoist `ArrayBuf` + `ArrayLen` for loop-invariant guarded `array.array` ops.
            if frame_safe_ok and _ARR.valid and not has_array_mut:
                # When all profiled int array accesses to the same `arr` in `body` agree on a single exact format
                # (e.g. `'I'` or `'i'`), unify any unprofiled `fmt=''` ops on that `arr` so they share one compact
                # single-typecode `ArrayBuf` (mismatches still fall back cleanly to `paal_array_get_int`/`set_int`).
                arr_int_fmts: dict[Value, set[str]] = {}
                for b in body:
                    for op in b.ops:
                        if (
                                (isinstance(op, ArrayIntItem) and len(op.args) == 2) or
                                (isinstance(op, StoreArrayInt) and len(op.args) == 3)
                        ) and op.fmt:
                            arr_int_fmts.setdefault(op.args[0], set()).add(op.fmt)
                unified_fmt: dict[Value, str] = {
                    a: next(iter(fs)) for a, fs in arr_int_fmts.items() if len(fs) == 1
                }

                arr_views: dict[tuple[Value, str, str], tuple[Op, Op]] = {}
                # Reuse any `ArrayBuf` + `ArrayLen` pair already placed in `pre` by an earlier pass (e.g. hoisted
                # out of an inner loop into the outer preheader) so outer-loop ops don't duplicate them or waste slots.
                pre_bufs: dict[Op, tuple[Value, str, str]] = {}
                for pop in pre.ops:
                    if isinstance(pop, ArrayBuf):
                        pre_bufs[pop] = (pop.args[0], pop.typecode, pop.fmt)
                    elif isinstance(pop, ArrayLen) and isinstance(pop.args[1], ArrayBuf) and pop.args[1] in pre_bufs:
                        arr_views.setdefault(pre_bufs[pop.args[1]], (pop.args[1], pop))
                local_arr_ok: dict[Value, bool] = {}
                for b in sorted(body, key=lambda b: index[b]):
                    for op in b.ops:
                        tc = ''
                        op_fmt = ''
                        if isinstance(op, ArrayDoubleItem) and len(op.args) == 2:
                            tc = 'd'

                        elif isinstance(op, StoreArrayDouble) and len(op.args) == 3:
                            tc = 'd'

                        elif isinstance(op, ArrayIntItem) and len(op.args) == 2 and _ARR.sizeof_c_int == 4:
                            tc = 'i'
                            op_fmt = op.fmt or unified_fmt.get(op.args[0], '')

                        elif isinstance(op, StoreArrayInt) and len(op.args) == 3 and _ARR.sizeof_c_int == 4:
                            tc = 'i'
                            op_fmt = op.fmt or unified_fmt.get(op.args[0], '')

                        if not tc:
                            continue

                        arr = op.args[0]
                        gt = guarded_types.get(arr)
                        exact_arr = (gt is not None and gt[0] is array.array) or arr.type is array.array
                        is_arr = exact_arr or arr in cond_array_refs
                        if (
                            arr not in where or
                            where[arr] in body or
                            not is_arr or
                            arr in skipped_guard_types
                        ):
                            continue

                        if not nc_ok:
                            ok_arr = local_arr_ok.get(arr)
                            if ok_arr is None:
                                ok_arr = _is_local_nonescaping_array(arr, order, body, graph.argcount)
                                local_arr_ok[arr] = ok_arr
                            if not ok_arr:
                                continue

                        if isinstance(op, (ArrayIntItem, StoreArrayInt)) and op.fmt != op_fmt:
                            op.fmt = op_fmt

                        vkey = (arr, tc, op_fmt)
                        pair = arr_views.get(vkey)
                        if pair is None:
                            abuf = ta.cast(
                                Op,
                                graph.add(graph.arena.alloc(
                                    ArrayBuf,
                                    typecode=tc,
                                    fmt=op_fmt,
                                    check_type=not exact_arr,
                                    args=[arr],
                                )),
                            )
                            alen = ta.cast(Op, graph.add(graph.arena.alloc(ArrayLen, args=[arr, abuf])))
                            pre.ops.extend((abuf, alen))
                            where[abuf] = pre
                            where[alen] = pre
                            pair = (abuf, alen)
                            arr_views[vkey] = pair

                        op.args.extend(pair)
                        used_nc_hoist = True
                        changed = True

            # Post-pass: hoist `ArrayBuf(typecode='ba')` + `ArrayLen` for loop-invariant guarded `bytearray`
            # `StructUnpackByteArray` / `StructPackInto` ops in strictly non-clobbering, non-resizing loops.
            if nc_ok and _BA.valid and not has_call_c:
                ba_views: dict[Value, tuple[Op, Op]] = {}
                pre_ba_bufs: dict[Op, Value] = {}
                for pop in pre.ops:
                    if isinstance(pop, ArrayBuf) and pop.typecode == 'ba':
                        pre_ba_bufs[pop] = pop.args[0]
                    elif isinstance(pop, ArrayLen) and isinstance(pop.args[1], ArrayBuf) and pop.args[1] in pre_ba_bufs:
                        ba_views.setdefault(pre_ba_bufs[pop.args[1]], (pop.args[1], pop))

                for b in sorted(body, key=lambda b: index[b]):
                    for op in b.ops:
                        if not (
                                (isinstance(op, StructUnpackByteArray) and len(op.args) == 2) or
                                (isinstance(op, StructPackInto) and len(op.args) == 2 + len(op.plan.fields))
                        ):
                            continue

                        ba = op.args[0]
                        gt_ba = guarded_types.get(ba)
                        exact_ba = (gt_ba is not None and gt_ba[0] is bytearray) or ba.type is bytearray
                        if (
                                ba not in where or
                                where[ba] in body or
                                not exact_ba or
                                ba in skipped_guard_types
                        ):
                            continue

                        ba_pair = ba_views.get(ba)
                        if ba_pair is None:
                            bbuf = ta.cast(
                                Op,
                                graph.add(graph.arena.alloc(
                                    ArrayBuf,
                                    typecode='ba',
                                    fmt='',
                                    check_type=False,
                                    args=[ba],
                                )),
                            )
                            blen = ta.cast(Op, graph.add(graph.arena.alloc(ArrayLen, args=[ba, bbuf])))
                            pre.ops.extend((bbuf, blen))
                            where[bbuf] = pre
                            where[blen] = pre
                            ba_pair = (bbuf, blen)
                            ba_views[ba] = ba_pair

                        op.args.extend(ba_pair)
                        used_nc_hoist = True
                        changed = True

            if used_nc_hoist:
                for be in back_edges:
                    be.deopt_on_pending = True

        return changed


HoistUnboxes = HoistInvariants
