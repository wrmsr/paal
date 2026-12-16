"""
Refcount optimization pass:
1. Dominator-aware immortality and pure-destructor propagation (`NO_FINALIZER` types):
   - Deletes `Close`/`Release` on known-immortal values and folds `Dup(immortal) -> immortal`.
   - Demotes non-observed `Release(v)` to non-clobbering `Close(v)` when `v` has no Python finalizer or weakrefs,
     eliminating the cold frame-flush/deopt block and exposing longer non-clobbering spans to `EliminateGuards`,
     `ForwardLoads`, `HoistInvariants`, and watcher `DepSet` planning.
2. Borrowed `Dup` elimination (skipped for `graph.observed`):
   - Eliminates `d = Dup(src)` + matching `Close(d)`/`Release(d)` pairs (both intra-block and across simple
     `Branch(IsNone(d))` / two-arm diamonds) whenever `d` only has pure read-only borrowing uses and `src` stays
     strictly alive across `d`'s entire lifetime. Cold leaving `FrameState` entries holding `d` with `owned=True`
     are rewritten to `StackEntry(src, owned=True, dup=True)` so the refcount is materialized lazily only on cold
     deopt paths, while `d` is dropped from `FrameState.drops`.
"""
import sys
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.graphs import dominators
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
from ..ir.ops import BisectInt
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
from ..ir.ops import CallGetter
from ..ir.ops import CallLruCache
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import Chr
from ..ir.ops import Close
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
from ..ir.ops import DictLookupTuple2
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import Generic
from ..ir.ops import GetIter
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardEmptyDict
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardIs
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardTupleLen
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import GuardVersionSet
from ..ir.ops import IntArithObj
from ..ir.ops import IntBitCount
from ..ir.ops import IntBitLength
from ..ir.ops import IntBitop
from ..ir.ops import IntCompareObj
from ..ir.ops import IntToStr
from ..ir.ops import IntUnary
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsSubclassKnown
from ..ir.ops import IsTrue
from ..ir.ops import IsTypeVersion
from ..ir.ops import Item
from ..ir.ops import IterItem
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListRepeat
from ..ir.ops import ListReversePrefix
from ..ir.ops import ListSlice
from ..ir.ops import ListToTuple
from ..ir.ops import LoadClass
from ..ir.ops import LoadField
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadLocal
from ..ir.ops import LoadMember
from ..ir.ops import LoadStack
from ..ir.ops import LoadTupleItem
from ..ir.ops import LoadTypeName
from ..ir.ops import MakeBoundMethod
from ..ir.ops import MakeGen1
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Ord
from ..ir.ops import PolyEq
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import ResolveMethod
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
from ..ir.ops import Tuple2Eq
from ..ir.ops import TupleCompare
from ..ir.ops import TupleConcat
from ..ir.ops import TupleEqual
from ..ir.ops import TupleItem
from ..ir.ops import TupleSlice
from ..ir.ops import TupleSplice
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
from ..ir.ops import UnboxNumber
from ..ir.ops import UnpackItem
from ..ir.ops import UnpackList
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTupleIter
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.tracking import NO_FINALIZER
from ..lifting.tracking import fixed_type
from .base import Pass
from .guards import NON_CLOBBERING_TERMS
from .guards import is_non_clobbering


##


_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)


def _is_pod_struct(cls: object) -> bool:
    return isinstance(cls, type) and _rt.is_pod_struct_type(cls)


# Exact types whose every instance is immortal in CPython 3.15.
_IMMORTAL_TYPES = (
    bool,
    type(None),
)

# Non-None built-in scalar types with no finalizer: storing one into a field/list/dict slot almost always overwrites
# another scalar (or None/immortal), making its Release safe to mark `quiet=True` (cold path checks NO_FINALIZER).
_SCALAR_NO_FIN = frozenset((
    int,
    float,
    str,
    bytes,
    bytearray,
    bool,
    complex,
    range,
))

# Ops that ALWAYS borrow their REF args (never steal, close, or run Python on them).
_BORROWING_OPS = (
    GuardType,
    GuardUnshadowed,
    GuardVersionSet,
    GuardClassVersion,
    GuardNoDict,
    GuardNonNull,
    GuardIs,
    GuardCFunction,
    GuardFieldIs,
    GuardListOrTuple,
    GuardEmptyDict,
    GuardTupleLen,
    IsTypeVersion,
    UnboxInt,
    UnboxIntIndex,
    UnboxFloat,
    UnboxNumber,
    BoolOf,
    IsTrue,
    IsNone,
    IsSame,
    Truth,
    IntToStr,
    StrConcat,
    StrEqual,
    StrOrdItem,
    StrRepeat,
    StrSlice,
    ListToTuple,
    TupleConcat,
    TupleSlice,
    TupleSplice,
    Ord,
    ByteArrayExtend,
    ByteArrayItem,
    ByteArraySlice,
    StoreByteArrayItem,
    BytesConcat,
    BytesEqual,
    BytesSlice,
    BytesSliceToInt,
    BytesToInt,
    StructPack,
    StructPackInto,
    StructCheckOffset,
    StructUnpackBytes,
    StructUnpackByteArray,
    TupleEqual,
    Tuple2Eq,
    TupleCompare,
    PolyEq,
    ListSlice,
    Length,
    Item,
    BytesItem,
    ArrayBuf,
    ArrayCacheLoad,
    ArrayCacheSuspend,
    ArrayLen,
    ArrayUnlock,
    ArrayDoubleItem,
    StoreArrayDouble,
    ArrayIntItem,
    StoreArrayInt,
    ArrayAppendInt,
    ArrayPopInt,
    IntBitop,
    IntArithObj,
    IntBitLength,
    IntBitCount,
    IntCompareObj,
    IntUnary,
    SetAdd,
    SetAndLen,
    SetDiscard,
    SetBinop,
    SetIorSub,
    SetIsDisjoint,
    ListRepeat,
    DictItem,
    DictGet,
    DictLookupTuple2,
    BisectInt,
    DictPop,
    Contains,
    ContainsDictInt,
    ContainsListInt,
    ContainsSetInt,
    LoadField,
    LoadGetSet,
    LoadMember,
    LoadTupleItem,
    StoreMember,
    TupleItem,
    LoadClass,
    LoadTypeName,
    TypeOf,
    WeakrefGet,
    WeakrefNew,
    GetIter,
    UnpackList,
    ResolveMethod,
    MakeBoundMethod,
    MakeGen1,
    IsInstanceKnown,
    IsSubclassKnown,
    ListExtend,
    Dup,
)

# Non-clobbering ops that return a freshly owned SSA REF.
_FRESH_OWNED_OPS = (
    AllocInstance,
    BoxFloat,
    BoxInt,
    BuildDict,
    BuildEmptyDict,
    BuildEmptySet,
    BuildList,
    BuildTuple,
    ByteArraySlice,
    BytesConcat,
    BytesSlice,
    Call,
    CallBuiltin,
    CallC,
    CallGetter,
    CallLruCache,
    CallMapCtor,
    CallRecord,
    Chr,
    DictGet,
    DictItem,
    DictIterVal,
    DictLookupTuple2,
    DictPop,
    Dup,
    GetIter,
    IntArithObj,
    IntBitop,
    IntToStr,
    IntUnary,
    Item,
    IterItem,
    ListRepeat,
    ListSlice,
    LoadClass,
    LoadTypeName,
    LoadField,
    LoadGetSet,
    LoadStack,
    LoadTupleItem,
    MakeBoundMethod,
    MakeGen1,
    ReadGlobal,
    Resumed,
    SetBinop,
    SetIorSub,
    StrConcat,
    StrRepeat,
    StrSlice,
    StructPack,
    SwapLocal,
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
    VirtualSeqIter,
    VirtualTupleIter,
    WeakrefGet,
    WeakrefNew,
)


def _op_borrows_arg(op: Op, v: Value) -> bool:
    """Whether every occurrence of `v` in `op.args` is strictly read-only / borrowed (never stolen or closed)."""

    if isinstance(op, _BORROWING_OPS):
        return True

    if isinstance(op, StoreField) and op.keeps:
        return not (op.owned and op.args[1] is v)

    if isinstance(op, CallC) and op.pure:
        return True

    if isinstance(op, CallLruCache):
        return True

    if isinstance(op, CallRecord) and op.pure:
        return True

    if isinstance(op, (ListAppend, SetFuncAttr)):
        return not (op.owned and op.args[1] is v)

    if isinstance(op, (StoreListInt, StoreDictItem)):
        return not (op.owned and op.args[2] is v)

    if isinstance(op, (BuildTuple, BuildList, BuildDict)):
        return all(not (owned and a is v) for a, owned in zip(op.args, op.owned))

    return False


def _state_has_ctor_inst(op: Op, v: Value) -> bool:
    if op.state is None or op.state.callee is None:
        return False

    cf: CalleeFrame | None = op.state.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent

    return False


def _strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


def _state_has_live_stack_use(op: Op, v: Value) -> bool:
    return op.state is not None and any(e.value is v for e in op.state.stack)


def _op_kills_src(op: Op, src: Value, src_kind: str | tuple[str, int]) -> bool:
    """Whether `op` could drop/steal/overwrite what keeps `src` alive."""

    if isinstance(op, Close):
        return op.args[0] is src

    if isinstance(op, Release):
        return any(a is src for a in op.args)

    if isinstance(op, (StoreLocal, SwapLocal)):
        if op.args[0] is src and src_kind == 'ssa':
            return True

        if isinstance(src_kind, tuple) and op.index == src_kind[1]:
            return True

        if src_kind == 'any_local':
            return True

        return False

    if isinstance(op, MaterializeLocal):
        if isinstance(src_kind, tuple) and op.index == src_kind[1]:
            return True

        if src_kind == 'any_local':
            return True

        return False

    if isinstance(op, CopyFreeVars):
        if isinstance(src_kind, tuple) and op.base <= src_kind[1] < op.base + op.count:
            return True

        if src_kind == 'any_local':
            return True

        return False

    if isinstance(op, (BuildTuple, BuildList, BuildDict)):
        return any(owned and a is src for a, owned in zip(op.args, op.owned))

    if isinstance(op, (ListAppend, SetFuncAttr, StoreField)):
        return op.owned and op.args[1] is src

    if isinstance(op, (StoreListInt, StoreDictItem)):
        return op.owned and op.args[2] is src

    if isinstance(op, (VirtualSeqIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter)):
        return op.args[0] is src

    if isinstance(op, VirtualTupleIter):
        return any(a is src for a in op.args)

    if not is_non_clobbering(op):
        # Strictly SSA-owned values stay alive across clobbering ops as long as the op does not take them from
        # the caller's live frame stack or args.
        if src_kind == 'ssa':
            return any(a is src for a in op.args) or _state_has_live_stack_use(op, src)
        return True

    return False


def _classify_src(b: Block, i_def: int, src: Value) -> str | tuple[str, int]:
    """Determine what keeps `src` alive at `b.ops[i_def]`."""

    if isinstance(src, (Const, Null, BoxBool)):
        return 'const'

    if isinstance(src, (LoadLocal, MaterializeLocal)):
        return ('local', src.index)

    # Check if `src` is a fresh owned SSA op defined earlier in the same block and track any move to a local slot.
    if isinstance(src, _FRESH_OWNED_OPS) or (isinstance(src, StoreField) and op_has_ref(src)):
        for j in range(i_def):
            if b.ops[j] is src:
                kind: str | tuple[str, int] = 'ssa'
                for k in range(j + 1, i_def):
                    mid = b.ops[k]
                    if not is_non_clobbering(mid):
                        if kind != 'ssa':
                            return 'any_local'
                        continue

                    if isinstance(mid, (StoreLocal, SwapLocal)) and mid.args[0] is src:
                        kind = ('local', mid.index)

                    elif _op_kills_src(mid, src, kind):
                        return 'any_local'

                return kind

    return 'any_local'


classify_src = _classify_src
op_kills_src = _op_kills_src


def op_has_ref(op: StoreField) -> bool:
    return op.keeps and not op.fresh and op.rep is Rep.REF


def _is_kill_op(op: Op, d: Value) -> bool:
    """Whether `op` solely consumes `d` via `Close(d)` or non-observed `Release(d, ...)`."""

    if isinstance(op, Close):
        return op.args[0] is d

    if isinstance(op, Release) and not op.observed:
        if op.args[0] is not d:
            return False
        if any(a is d for a in op.args[1:]):
            return False
        return op.state is None or not any(v is d for v in op.state.values())

    return False


def _rewrite_op_dup(op: Op, d: Value, src: Value) -> None:
    if any(a is d for a in op.args):
        op.args = [src if a is d else a for a in op.args]
    if op.state is not None:
        op.state = op.state.replace_borrowed_dup(d, src)


_PURE_NO_LEAVE = (
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    LoadLocal,
)


class OptimizeRefcounts(Pass):
    def __init__(self, *, borrow_tuples: bool = False) -> None:
        super().__init__()
        self._borrow_tuples = borrow_tuples

    @property
    def name(self) -> str:
        return 'optimize-refcounts'

    def run(self, graph: Graph) -> bool:
        order = graph.reachable()
        changed = False
        if not graph.observed:
            if self._fuse_guard_field_is(graph, order):
                changed = True

        scalar_no_fin: set[Value] = set()
        if self._demote_and_elide_immortal(graph, order, scalar_no_fin):
            changed = True

        if not graph.observed:
            if self._mark_quiet_releases(graph, order, scalar_no_fin):
                changed = True
            if self._eliminate_borrowed_dups(order):
                changed = True
            if self._borrow_tuples and self._borrow_tuple_items(order):
                changed = True

        return changed

    @staticmethod
    def _fuse_guard_field_is(graph: Graph, order: list[Block]) -> bool:
        """
        Fuse `lf = LoadField(obj, off, voff)` + `GuardIs(lf, target)` + `Close(lf)`/`Release(lf)` into a single
        zero-refcount `GuardFieldIs(obj, off, voff, target)`.
        """

        use_blocks: dict[Value, set[Block]] = {}
        phi_or_term_uses: set[Value] = set()
        for b in order:
            for phi in b.phis:
                for v in phi.incoming:
                    use_blocks.setdefault(v, set()).add(b)
                    phi_or_term_uses.add(v)

            for op in b.ops:
                for v in op.operands():
                    use_blocks.setdefault(v, set()).add(b)

            if b.term is not None:
                for v in b.term.operands():
                    use_blocks.setdefault(v, set()).add(b)
                    phi_or_term_uses.add(v)

        changed = False
        for b in order:
            i = 0
            while i < len(b.ops):
                lf = b.ops[i]
                if not (
                    isinstance(lf, LoadField) and
                    not lf.has_default and
                    lf.landing is None and
                    not lf.cold_attr and
                    lf.state is not None
                ):
                    i += 1
                    continue

                if lf in phi_or_term_uses or use_blocks.get(lf) != {b}:
                    i += 1
                    continue

                # Scan across pure non-leaving, non-`lf`-using ops to find `GuardIs(lf, target)`.
                j = i + 1
                while (
                    j < len(b.ops) and
                    isinstance(b.ops[j], _PURE_NO_LEAVE) and
                    not any(v is lf for v in b.ops[j].operands())
                ):
                    j += 1

                if j >= len(b.ops) or not (isinstance(b.ops[j], GuardIs) and b.ops[j].args[0] is lf):
                    i += 1
                    continue

                gi = ta.cast(GuardIs, b.ops[j])
                target = gi.obj
                imm = _is_immortal(target)

                # Verify all uses of `lf` after `gi` are only FrameState / Release.args[1:] up to a single kill op.
                kill_idx = -1
                safe = True
                need_const = False
                for m in range(j + 1, len(b.ops)):
                    mop = b.ops[m]
                    if not any(v is lf for v in mop.operands()):
                        continue

                    if kill_idx >= 0:
                        safe = False
                        break

                    if _is_kill_op(mop, lf):
                        kill_idx = m
                        continue

                    if _state_has_ctor_inst(mop, lf):
                        safe = False
                        break

                    if isinstance(mop, Release):
                        if mop.args[0] is lf:
                            safe = False
                            break

                    elif any(a is lf for a in mop.args):
                        safe = False
                        break

                    if mop.state is not None and (
                            any(e.value is lf for e in mop.state.stack) or
                            (mop.state.callee is not None and any(v is lf for v in mop.state.callee.values()))
                    ):
                        need_const = True

                if not safe or (kill_idx < 0 and not imm):
                    i += 1
                    continue

                gfi = ta.cast(Op, graph.add(graph.arena.alloc(
                    GuardFieldIs,
                    args=[lf.args[0]],
                    offset=lf.offset,
                    valid_offset=lf.valid_offset,
                    obj=target,
                    state=lf.state,
                )))
                graph.pins.append(target)
                const_val: Value = lf
                if need_const:
                    const_val = graph.add(graph.arena.alloc(Const, obj=target, type=fixed_type(target)))
                end_scan = kill_idx if kill_idx >= 0 else len(b.ops)
                for m in range(j + 1, end_scan):
                    mop = b.ops[m]
                    if isinstance(mop, Release) and any(a is lf for a in mop.args[1:]):
                        mop.args = [mop.args[0], *(a for a in mop.args[1:] if a is not lf)]
                    if mop.state is not None:
                        mop.state = mop.state.replace_borrowed_dup(lf, const_val, graph.arena)

                if kill_idx >= 0:
                    del b.ops[kill_idx]
                del b.ops[j]
                b.ops[i] = gfi
                if need_const:
                    b.ops.insert(i + 1, ta.cast(Op, const_val))
                    i += 2
                else:
                    i += 1

                use_blocks.pop(lf, None)
                changed = True

        return changed

    @staticmethod
    def _demote_and_elide_immortal(graph: Graph, order: list[Block], scalar_no_fin: set[Value]) -> bool:
        """
        Propagate exact immortality and `NO_FINALIZER` facts across definitions, Phis, and dominator trees:
        - `Dup(immortal)` -> `immortal`
        - `Close(immortal)` / non-observed `Release(immortal)` -> deleted
        - non-observed `Release(pure_dtor)` -> `Close(pure_dtor)`
        """

        immortal: set[Value] = set()
        pure_dtor: set[Value] = set()

        small_int_lo = -object_layout().small_int_neg_count
        small_int_hi = object_layout().small_int_pos_count

        def is_base_immortal(v: Value) -> bool:
            if isinstance(v, (Null, BoxBool)):
                return True
            if isinstance(v, Const) and _is_immortal(v.obj):
                return True
            if (
                isinstance(v, BoxInt) and
                isinstance(v.args[0], ConstInt) and
                small_int_lo <= v.args[0].value < small_int_hi
            ):
                return True
            return v.type in _IMMORTAL_TYPES

        def is_base_scalar(v: Value) -> bool:
            if isinstance(v, BoxBool):
                return True
            if v.type in _SCALAR_NO_FIN:
                return True
            if isinstance(v, Const) and type(v.obj) in _SCALAR_NO_FIN:
                return True

            if isinstance(v, (
                    BoxInt,
                    BoxFloat,
                    IntToStr,
                    StrConcat,
                    StrRepeat,
                    StrSlice,
                    BytesConcat,
                    BytesSlice,
                    StructPack,
                    ByteArraySlice,
                    IntBitop,
                    IntArithObj,
                    IntUnary,
            )):
                return True

            return isinstance(v, Item) and v.kind in (str, bytes)

        def is_base_pod(v: Value) -> bool:
            if isinstance(v, AllocInstance) and _is_pod_struct(v.cls):
                return True
            if _is_pod_struct(v.type):
                return True
            return isinstance(v, Const) and _is_pod_struct(type(v.obj))

        def is_base_pure(v: Value) -> bool:
            if is_base_immortal(v) or is_base_scalar(v):
                return True
            if v.type in NO_FINALIZER:
                return True
            if isinstance(v, Const) and type(v.obj) in NO_FINALIZER:
                return True
            if isinstance(v, SetDiscard) and v.key_type in (str, int):
                return True
            return False

        # 1. Fixed-point over SSA definitions, Phis, non-parameter pure local slots, and dominator guard facts.
        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        all_phis: list[tuple[Block, Phi]] = []
        all_dups: list[Dup] = []
        # Non-parameter local slots start NULL and can be proven NO_FINALIZER if every stored value is NO_FINALIZER.
        local_writes: dict[int, list[tuple[Op, Value]]] = {}
        local_reads_swaps: dict[int, list[Value]] = {}
        unsafe_locals: set[int] = set()
        can_infer_locals = (
            not graph.observed and
            not (isinstance(graph.entry.term, Dispatch) and bool(graph.entry.term.resumes))
        )
        local_mutating_generics = frozenset({
            'STORE_FAST',
            'STORE_FAST_LOAD_FAST',
            'STORE_FAST_STORE_FAST',
            'DELETE_FAST',
            'LOAD_FAST_AND_CLEAR',
            'MAKE_CELL',
            'COPY_FREE_VARS',
        })
        for b in order:
            if (
                len(b.preds) == 1 and
                b.ops and
                isinstance(b.ops[0], LoadStack) and
                isinstance(b.preds[0].term, ForIter) and
                b.preds[0].term.body is b
            ):
                fi = b.preds[0].term
                if len(fi.state.stack) >= 2 and b.ops[0].depth == len(fi.state.stack):
                    it_v = fi.state.stack[-2].value
                    if (
                        (isinstance(it_v, GetIter) and it_v.kind in (range, str, bytes)) or
                        (it_v.type is type(iter(range(0))))
                    ):
                        pure_dtor.add(b.ops[0])

            for phi in b.phis:
                if phi.rep is Rep.REF:
                    all_phis.append((b, phi))
                    if phi.type in _SCALAR_NO_FIN or _is_pod_struct(phi.type):
                        scalar_no_fin.add(phi)

                    if phi.type in _IMMORTAL_TYPES:
                        immortal.add(phi)
                        pure_dtor.add(phi)

                    elif phi.type in NO_FINALIZER:
                        pure_dtor.add(phi)

            for j, op in enumerate(b.ops):
                if can_infer_locals:
                    if isinstance(op, (StoreLocal, SwapLocal)):
                        idx = op.index
                        if idx >= graph.argcount:
                            dead_exit_store = isinstance(b.term, (Raise, Return)) and not any(
                                (isinstance(op2, (LoadLocal, SwapLocal, MaterializeLocal)) and op2.index == idx) or
                                isinstance(op2, Generic)
                                for op2 in b.ops[j + 1:]
                            )
                            if not dead_exit_store:
                                local_writes.setdefault(idx, []).append((op, op.args[0]))
                            if isinstance(op, SwapLocal):
                                local_reads_swaps.setdefault(idx, []).append(op)

                    elif isinstance(op, LoadLocal) and op.index >= graph.argcount:
                        local_reads_swaps.setdefault(op.index, []).append(op)

                    elif isinstance(op, CopyFreeVars):
                        for ci in range(op.base, op.base + op.count):
                            unsafe_locals.add(ci)

                    elif isinstance(op, Generic) and op.instr.opinfo.name in local_mutating_generics:
                        gname = op.instr.opinfo.name
                        if gname == 'DELETE_FAST':
                            pass

                        elif gname == 'LOAD_FAST_AND_CLEAR':
                            idx = op.instr.oparg
                            nxt_op = b.ops[j + 1] if j + 1 < len(b.ops) else None
                            if (
                                    idx >= graph.argcount and
                                    isinstance(nxt_op, LoadStack) and
                                    op.state is not None and
                                    nxt_op.depth == len(op.state.stack)
                            ):
                                local_reads_swaps.setdefault(idx, []).append(nxt_op)

                        elif gname in ('STORE_FAST', 'MAKE_CELL'):
                            unsafe_locals.add(op.instr.oparg)

                        elif gname == 'STORE_FAST_LOAD_FAST':
                            unsafe_locals.add(op.instr.oparg >> 4)

                        elif gname == 'STORE_FAST_STORE_FAST':
                            unsafe_locals.add(op.instr.oparg >> 4)
                            unsafe_locals.add(op.instr.oparg & 15)

                        else:
                            can_infer_locals = False

                if op.rep is not Rep.REF:
                    continue
                if isinstance(op, Dup):
                    all_dups.append(op)
                if is_base_scalar(op) or is_base_pod(op):
                    scalar_no_fin.add(op)

                if is_base_immortal(op):
                    immortal.add(op)
                    pure_dtor.add(op)

                elif is_base_pure(op):
                    pure_dtor.add(op)

        # Compute per-block exit pure_dtor facts (dominator-inherited) so Phis whose incoming edges each prove
        # NO_FINALIZER (e.g. `Null` on one arm and `UnboxInt`-ed `int` on the other) become `pure_dtor`.
        exit_pure: dict[Block, set[Value]] = {}
        store_pure_before: set[Op] = set()
        cur_pure: set[Value] = set()
        exit_stack: list[tuple[Block, list[Value] | None]] = [(order[0], None)]
        while exit_stack:
            b, undo_pure = exit_stack.pop()
            if undo_pure is not None:
                for v in undo_pure:
                    cur_pure.discard(v)
                continue

            added: list[Value] = []
            if len(b.preds) == 1 and isinstance(b.preds[0].term, Branch):
                br = b.preds[0].term
                if br.then is b and br.orelse is not b:
                    cond = br.cond
                    if isinstance(cond, IsNone):
                        for arg in (cond.args[0], _strip_dup(cond.args[0])):
                            if arg not in cur_pure:
                                cur_pure.add(arg)
                                added.append(arg)
                    elif isinstance(cond, IsSame):
                        c_pair: tuple[Value, Const] | None = None
                        if isinstance(cond.args[1], Const):
                            c_pair = (cond.args[0], cond.args[1])
                        elif isinstance(cond.args[0], Const):
                            c_pair = (cond.args[1], cond.args[0])
                        if c_pair is not None:
                            s_arg, s_const = c_pair
                            if type(s_const.obj) in NO_FINALIZER or _is_immortal(s_const.obj):
                                for arg in (s_arg, _strip_dup(s_arg)):
                                    if arg not in cur_pure:
                                        cur_pure.add(arg)
                                        added.append(arg)
                            s_base = _strip_dup(s_arg)
                            if (
                                    isinstance(s_base, TypeOf) and
                                    isinstance(s_const.obj, type) and
                                    s_const.obj in NO_FINALIZER
                            ):
                                for arg in (s_base.args[0], _strip_dup(s_base.args[0])):
                                    if arg not in cur_pure:
                                        cur_pure.add(arg)
                                        added.append(arg)
            for op in b.ops:
                if isinstance(op, (StoreLocal, SwapLocal)) and op.args[0] in cur_pure:
                    store_pure_before.add(op)

                if isinstance(op, GuardIs) and type(op.obj) in NO_FINALIZER:
                    for arg in (op.args[0], _strip_dup(op.args[0])):
                        if arg not in cur_pure:
                            cur_pure.add(arg)
                            added.append(arg)

                elif isinstance(op, GuardType) and op.cls in NO_FINALIZER:
                    for arg in (op.args[0], _strip_dup(op.args[0])):
                        if arg not in cur_pure:
                            cur_pure.add(arg)
                            added.append(arg)

                elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and not getattr(op, 'maybe_null', False):
                    for arg in (op.args[0], _strip_dup(op.args[0])):
                        if arg not in cur_pure:
                            cur_pure.add(arg)
                            added.append(arg)

                elif isinstance(op, (IntBitop, IntArithObj)):
                    for raw_a in op.args:
                        for arg in (raw_a, _strip_dup(raw_a)):
                            if arg not in cur_pure:
                                cur_pure.add(arg)
                                added.append(arg)

                elif isinstance(op, IntCompareObj):
                    for raw_a, hint_c in ((op.args[0], op.cls_l), (op.args[1], op.cls_r)):
                        if hint_c in (int, bool):
                            for arg in (raw_a, _strip_dup(raw_a)):
                                if arg not in cur_pure:
                                    cur_pure.add(arg)
                                    added.append(arg)

                elif isinstance(op, IntUnary) or (
                        isinstance(op, (IntBitLength, IntBitCount)) and not op.unboxed
                ):
                    for arg in (op.args[0], _strip_dup(op.args[0])):
                        if arg not in cur_pure:
                            cur_pure.add(arg)
                            added.append(arg)

                elif isinstance(op, ResolveMethod):
                    for arg in (op.args[1], _strip_dup(op.args[1])):
                        if arg not in cur_pure:
                            cur_pure.add(arg)
                            added.append(arg)

            exit_pure[b] = set(cur_pure)
            if added:
                exit_stack.append((b, added))
            for child in reversed(children[b]):
                exit_stack.append((child, None))

        pure_locals: set[int] = set()
        while True:
            grew = False
            for dup in all_dups:
                src = dup.args[0]
                if src in scalar_no_fin and dup not in scalar_no_fin:
                    scalar_no_fin.add(dup)
                    grew = True

                if src in immortal and dup not in immortal:
                    immortal.add(dup)
                    pure_dtor.add(dup)
                    grew = True

                elif src in pure_dtor and dup not in pure_dtor:
                    pure_dtor.add(dup)
                    grew = True

            for pb, phi in all_phis:
                inc = [v for v in phi.incoming if v is not phi]
                if not inc:
                    continue

                if phi not in scalar_no_fin and all(v in scalar_no_fin for v in inc):
                    scalar_no_fin.add(phi)
                    grew = True

                if phi not in immortal and all(v in immortal for v in inc):
                    immortal.add(phi)
                    pure_dtor.add(phi)
                    grew = True

                elif phi not in pure_dtor:
                    if (
                        all(v in pure_dtor for v in inc) or
                        (
                            len(pb.preds) == len(phi.incoming) and
                            all(
                                v is phi or v in pure_dtor or v in exit_pure.get(pred, ())
                                for pred, v in zip(pb.preds, phi.incoming)
                            )
                        )
                    ):
                        pure_dtor.add(phi)
                        grew = True

            if can_infer_locals:
                for idx, writes in local_writes.items():
                    if idx in pure_locals or idx in unsafe_locals:
                        continue

                    reads_of_idx = set(local_reads_swaps.get(idx, ()))
                    if all(
                        v in pure_dtor or wop in store_pure_before or _strip_dup(v) in reads_of_idx
                        for wop, v in writes
                    ):
                        pure_locals.add(idx)
                        for lv in local_reads_swaps.get(idx, ()):
                            if lv not in pure_dtor:
                                pure_dtor.add(lv)
                                grew = True

            if not grew:
                break

        # 2. Dominator-tree walk incorporating immutable guard facts (GuardIs, GuardType, UnboxInt/Float).

        dom_immortal: set[Value] = set()
        dom_pure: set[Value] = set()
        repl: dict[Value, Value] = {}
        changed = False

        walk_stack: list[tuple[Block, tuple[list[Value], list[Value]] | None]] = [(order[0], None)]
        while walk_stack:
            b, undo = walk_stack.pop()
            if undo is not None:
                u_imm, u_pure = undo
                for v in u_imm:
                    dom_immortal.discard(v)
                for v in u_pure:
                    dom_pure.discard(v)
                continue

            added_imm: list[Value] = []
            added_pure: list[Value] = []
            if len(b.preds) == 1 and isinstance(b.preds[0].term, Branch):
                br = b.preds[0].term
                if br.then is b and br.orelse is not b:
                    cond = br.cond

                    if isinstance(cond, IsNone):
                        for arg in (cond.args[0], _strip_dup(cond.args[0])):
                            if arg not in immortal and arg not in dom_immortal:
                                dom_immortal.add(arg)
                                added_imm.append(arg)
                            if arg not in pure_dtor and arg not in dom_pure:
                                dom_pure.add(arg)
                                added_pure.append(arg)

                    elif isinstance(cond, IsSame):
                        c_pair2: tuple[Value, Const] | None = None

                        if isinstance(cond.args[1], Const):
                            c_pair2 = (cond.args[0], cond.args[1])

                        elif isinstance(cond.args[0], Const):
                            c_pair2 = (cond.args[1], cond.args[0])

                        if c_pair2 is not None:
                            s_arg, s_const = c_pair2

                            if _is_immortal(s_const.obj):
                                for arg in (s_arg, _strip_dup(s_arg)):
                                    if arg not in immortal and arg not in dom_immortal:
                                        dom_immortal.add(arg)
                                        added_imm.append(arg)

                            if type(s_const.obj) in NO_FINALIZER or _is_immortal(s_const.obj):
                                for arg in (s_arg, _strip_dup(s_arg)):
                                    if arg not in pure_dtor and arg not in dom_pure:
                                        dom_pure.add(arg)
                                        added_pure.append(arg)

                            s_base = _strip_dup(s_arg)

                            if isinstance(s_base, TypeOf) and isinstance(s_const.obj, type):
                                if s_const.obj in _IMMORTAL_TYPES:
                                    for arg in (s_base.args[0], _strip_dup(s_base.args[0])):
                                        if arg not in immortal and arg not in dom_immortal:
                                            dom_immortal.add(arg)
                                            added_imm.append(arg)

                                if s_const.obj in NO_FINALIZER:
                                    for arg in (s_base.args[0], _strip_dup(s_base.args[0])):
                                        if arg not in pure_dtor and arg not in dom_pure:
                                            dom_pure.add(arg)
                                            added_pure.append(arg)
            kept: list[Op] = []
            for op in b.ops:
                if isinstance(op, GuardIs):
                    arg = op.args[0]
                    if _is_immortal(op.obj) and arg not in immortal and arg not in dom_immortal:
                        dom_immortal.add(arg)
                        added_imm.append(arg)

                    if type(op.obj) in NO_FINALIZER and arg not in pure_dtor and arg not in dom_pure:
                        dom_pure.add(arg)
                        added_pure.append(arg)

                    kept.append(op)
                    continue

                if isinstance(op, GuardType):
                    arg = op.args[0]
                    if op.cls in _SCALAR_NO_FIN or _is_pod_struct(op.cls):
                        scalar_no_fin.add(arg)
                        scalar_no_fin.add(_strip_dup(arg))

                    if op.cls in _IMMORTAL_TYPES and arg not in immortal and arg not in dom_immortal:
                        dom_immortal.add(arg)
                        added_imm.append(arg)

                    if op.cls in NO_FINALIZER and arg not in pure_dtor and arg not in dom_pure:
                        dom_pure.add(arg)
                        added_pure.append(arg)

                    kept.append(op)
                    continue

                if isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and not getattr(op, 'maybe_null', False):
                    for arg in (op.args[0], _strip_dup(op.args[0])):
                        scalar_no_fin.add(arg)
                        if arg not in pure_dtor and arg not in dom_pure:
                            dom_pure.add(arg)
                            added_pure.append(arg)

                    kept.append(op)
                    continue

                if isinstance(op, (IntBitop, IntArithObj)):
                    for raw_a in op.args:
                        for arg in (raw_a, _strip_dup(raw_a)):
                            if arg not in pure_dtor and arg not in dom_pure:
                                dom_pure.add(arg)
                                added_pure.append(arg)

                    kept.append(op)
                    continue

                if isinstance(op, IntCompareObj):
                    for raw_a, hint_c in ((op.args[0], op.cls_l), (op.args[1], op.cls_r)):
                        if hint_c in (int, bool):
                            for arg in (raw_a, _strip_dup(raw_a)):
                                if arg not in pure_dtor and arg not in dom_pure:
                                    dom_pure.add(arg)
                                    added_pure.append(arg)

                    kept.append(op)
                    continue

                if isinstance(op, IntUnary) or (
                        isinstance(op, (IntBitLength, IntBitCount)) and not op.unboxed
                ):
                    for arg in (op.args[0], _strip_dup(op.args[0])):
                        if arg not in pure_dtor and arg not in dom_pure:
                            dom_pure.add(arg)
                            added_pure.append(arg)

                    kept.append(op)
                    continue

                if isinstance(op, ResolveMethod):
                    # ResolveMethod verifies PyUnicode_CheckExact(args[1]) before succeeding.
                    for arg in (op.args[1], _strip_dup(op.args[1])):
                        if arg not in pure_dtor and arg not in dom_pure:
                            dom_pure.add(arg)
                            added_pure.append(arg)

                    kept.append(op)
                    continue

                if isinstance(op, Dup):
                    src = op.args[0]
                    if src in immortal or src in dom_immortal:
                        repl[op] = src
                        changed = True
                        continue

                    kept.append(op)
                    continue

                if isinstance(op, Close):
                    arg = op.args[0]
                    if arg in immortal or arg in dom_immortal:
                        changed = True
                        continue

                    kept.append(op)
                    continue

                if isinstance(op, Release) and not op.observed:
                    arg0 = op.args[0]
                    if arg0 in immortal or arg0 in dom_immortal:
                        changed = True
                        continue

                    if arg0 in pure_dtor or arg0 in dom_pure:
                        close_op = ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[arg0])))
                        kept.append(close_op)
                        changed = True
                        continue

                    if len(op.args) > 1 and any(a in immortal or a in dom_immortal for a in op.args[1:]):
                        op.args = [arg0, *(a for a in op.args[1:] if a not in immortal and a not in dom_immortal)]
                        changed = True

                    kept.append(op)
                    continue

                kept.append(op)

            b.ops = kept
            if added_imm or added_pure:
                walk_stack.append((b, (added_imm, added_pure)))
            for child in reversed(children[b]):
                walk_stack.append((child, None))

        if repl:
            graph.replace(repl)
        return changed

    @staticmethod
    def _mark_quiet_releases(graph: Graph, order: list[Block], scalar_no_fin: set[Value]) -> bool:
        """
        Mark non-observed top-level `Release(v)` ops as `quiet=True` (non-clobbering on the hot path; hands over to
        the interpreter if a non-scalar actually deallocates on the cold path) whenever `v` is proven backed by a
        still-live container/field/global/source along every path from its read to its release (or is an overwritten
        `list[int]` slot from `StoreListInt`, whose old element is an `int` closed with zero deopts by
        `paal_close_sr_check_nofin`).
        """

        in_graph = set(order)

        # Value -> (source_tag, backing_owner_or_None)
        # source_tag: ('field', off) | 'tuple' | 'list' | 'list_int' | 'dict' | 'global' | ('local', idx) | 'any_mut'
        out_backed: dict[Block, dict[Value, tuple[ta.Any, Value | None]]] = {}
        out_sfields: dict[Block, set[tuple[Value, int]]] = {}
        out_val_in_local: dict[Block, dict[Value, int]] = {}
        changed = False

        # Locals whose every write is a no-finalizer scalar or a container-backed element (e.g. loop target of
        # `for p in xs:` or an accumulator `next = next.maximize(p)` returning `self`), so overwriting them
        # via `SwapLocal` releases NULL or a refcount>=2 / no-finalizer object -> quiet Release without false deopts.
        for_iter_seq_loads: dict[Value, tuple[str, Block]] = {}
        for b in order:
            if (
                len(b.preds) == 1 and
                b.ops and
                isinstance(b.ops[0], LoadStack) and
                isinstance(b.preds[0].term, ForIter) and
                b.preds[0].term.body is b and
                b.preds[0].term.state.callee is None and
                len(b.preds[0].term.state.stack) >= 2
            ):
                it_v = b.preds[0].term.state.stack[-2].value
                if isinstance(it_v, VirtualSeqIter) and it_v.kind in (list, tuple):
                    for_iter_seq_loads[b.ops[0]] = ('list' if it_v.kind is list else 'tuple', b.preds[0])

        list_mut_ops = (
            Generic,
            StoreListInt,
            StoreListSlice,
            ListReversePrefix,
            CallC,
        )
        dict_mut_ops = (
            Generic,
            StoreDictItem,
            DictPop,
            CallC,
        )

        def _is_clean_for_iter(term: ta.Any) -> bool:
            return (
                isinstance(term, ForIter) and
                term.state.callee is None and
                len(term.state.stack) >= 2 and (
                    isinstance(term.state.stack[-2].value, (
                        VirtualRangeIter,
                        VirtualSeqIter,
                        VirtualEnumIter,
                        VirtualDictIter,
                        VirtualSetIter,
                    )) or (
                        isinstance(it_l := term.state.stack[-2].value, GetIter) and
                        it_l.kind in (range, list, tuple, str, bytes)
                    )
                )
            )

        has_generic = False
        has_list_mut = False
        has_dict_mut = False
        has_delete_field = False
        mutated_field_offsets: set[int] = set()

        for b in order:
            if isinstance(b.term, (Leave, Raise)):
                continue
            if not isinstance(b.term, NON_CLOBBERING_TERMS) and not _is_clean_for_iter(b.term):
                has_generic = has_list_mut = has_dict_mut = has_delete_field = True

            for op in b.ops:
                if (
                    isinstance(op, Generic) or
                    (not is_non_clobbering(op) and not isinstance(op, (Release, BackEdge)))
                ):
                    has_generic = has_list_mut = has_dict_mut = has_delete_field = True

                if isinstance(op, list_mut_ops):
                    has_list_mut = True

                if isinstance(op, dict_mut_ops):
                    has_dict_mut = True

                if isinstance(op, DeleteField):
                    has_delete_field = True

                if isinstance(op, StoreField) and not op.fresh:
                    mutated_field_offsets.add(op.offset)

        writes_by_local: dict[int, list[tuple[Block, Value]]] = {}
        bad_locals: set[int] = set()
        for b in order:
            for op in b.ops:
                if isinstance(op, (StoreLocal, SwapLocal)):
                    writes_by_local.setdefault(op.index, []).append((b, op.args[0]))

                elif isinstance(op, MaterializeLocal):
                    bad_locals.add(op.index)

                elif isinstance(op, CopyFreeVars):
                    for ci in range(op.base, op.base + op.count):
                        bad_locals.add(ci)

                elif isinstance(op, Generic):
                    gname = op.instr.opinfo.name
                    if gname in ('DELETE_FAST', 'LOAD_FAST_AND_CLEAR', 'STORE_FAST', 'MAKE_CELL'):
                        bad_locals.add(op.instr.oparg)
                    elif gname in ('STORE_FAST_LOAD_FAST', 'STORE_FAST_STORE_FAST'):
                        bad_locals.add(op.instr.oparg >> 4)
                        if gname == 'STORE_FAST_STORE_FAST':
                            bad_locals.add(op.instr.oparg & 15)

        entry_const_locals: dict[Value, int] = {}
        for idx, bvals in writes_by_local.items():
            if idx not in bad_locals and len(bvals) == 1 and bvals[0][0] is order[0]:
                entry_const_locals[bvals[0][1]] = idx

        def is_backed_write_val(
                v: Value,
                *,
                list_mut: bool,
                dict_mut: bool,
                del_field: bool,
                mut_fields: set[int],
                generic: bool,
        ) -> bool:
            stack_v: list[Value] = [v]
            seen_v: set[Value] = set()
            while stack_v:
                cur = stack_v.pop()
                if cur in seen_v:
                    continue
                seen_v.add(cur)
                cur = _strip_dup(cur)
                if cur in scalar_no_fin or isinstance(cur, (Const, Null, BoxBool)):
                    continue

                if isinstance(cur, LoadLocal) and cur.index < graph.argcount and cur.index not in writes_by_local:
                    continue

                if isinstance(cur, (TupleItem, LoadTupleItem)):
                    # Tuple elements only stay backed as long as their owning tuple itself stays alive (e.g. a tuple
                    # unpacked from a popped list entry or a temporary return value can be freed before overwrite).
                    if cur.args:
                        stack_v.append(cur.args[0])
                        continue
                    return False

                if isinstance(cur, ReadGlobal):
                    if not generic:
                        continue
                    return False

                if (fi_info := for_iter_seq_loads.get(cur)) is not None:
                    if fi_info[0] == 'tuple' or not list_mut:
                        continue
                    return False

                if isinstance(cur, Item):
                    if cur.kind is tuple:
                        if cur.args:
                            stack_v.append(cur.args[0])
                            continue
                        return False
                    if not list_mut:
                        continue
                    return False

                if isinstance(cur, (DictItem, DictGet)):
                    if not dict_mut:
                        continue
                    return False

                if (
                    isinstance(cur, LoadField) and
                    cur.landing is None and
                    not cur.cold_attr and
                    not cur.keys_version
                ):
                    if not del_field and cur.offset not in mut_fields:
                        continue
                    return False

                if isinstance(cur, Phi):
                    stack_v.extend(cur.incoming)
                    continue

                return False

            return True

        backed_locals: set[int] = set()
        for idx, bvals in writes_by_local.items():
            if idx in bad_locals:
                continue

            if all(
                is_backed_write_val(
                    v,
                    list_mut=has_list_mut,
                    dict_mut=has_dict_mut,
                    del_field=has_delete_field,
                    mut_fields=mutated_field_offsets,
                    generic=has_generic,
                )
                for _, v in bvals
            ):
                backed_locals.add(idx)

        # Even when an earlier/unrelated loop in the same function mutates lists/dicts/fields (e.g. Loop 1 populates
        # `uses[t] = u`, Loop 2 reads `ut = uses[t]; uo = ut[c]`), OR a later cold loop reuses the same loop variable
        # (e.g. `for i in range(m): ...` followed by a cold `for i in range(m, na): ...`), a local written inside a
        # clean natural loop whose reaching writes are backed is safely backed within that loop body.
        loop_backed_locals: dict[Block, set[int]] = {}
        if any(
            idx >= graph.argcount and idx not in bad_locals and idx not in backed_locals
            for idx in writes_by_local
        ):
            idom = dominators(order)

            def doms(a: Block, target: Block) -> bool:
                cur_d: Block | None = target
                while cur_d is not None:
                    if cur_d is a:
                        return True
                    nxt_d = idom.get(cur_d)
                    if nxt_d is cur_d:
                        break
                    cur_d = nxt_d
                return False

            loops: dict[Block, set[Block]] = {}
            for b in order:
                for s in b.successors():
                    if s in in_graph and doms(s, b):
                        body = loops.setdefault(s, {s})
                        if b not in body:
                            work = [b]
                            body.add(b)
                            while work:
                                cur_b = work.pop()
                                for p in cur_b.preds:
                                    if p in in_graph and p not in body:
                                        body.add(p)
                                        work.append(p)

            for hdr, loop_body in loops.items():
                l_generic = False
                l_list_mut = False
                l_dict_mut = False
                l_del_field = False
                l_mut_fields: set[int] = set()

                for eb in loop_body:
                    if isinstance(eb.term, (Leave, Raise)):
                        continue

                    if eb.ops and isinstance(eb.ops[0], Resumed):
                        continue

                    if not isinstance(eb.term, NON_CLOBBERING_TERMS):
                        if not (
                            isinstance(eb.term, ForIter) and
                            eb.term.state.callee is None and
                            len(eb.term.state.stack) >= 2 and
                            (
                                isinstance(
                                    eb.term.state.stack[-2].value,
                                    (
                                        VirtualRangeIter,
                                        VirtualSeqIter,
                                        VirtualEnumIter,
                                        VirtualDictIter,
                                        VirtualSetIter,
                                    ),
                                ) or
                                (
                                    isinstance(it_l := eb.term.state.stack[-2].value, GetIter) and
                                    it_l.kind in (range, list, tuple, str, bytes)
                                )
                            )
                        ):
                            l_generic = True
                            break

                    for eop in eb.ops:
                        if (
                            isinstance(eop, Generic) or
                            (
                                not is_non_clobbering(eop) and
                                not isinstance(eop, (Release, BackEdge))
                            )
                        ):
                            l_generic = True
                            break
                        if isinstance(eop, list_mut_ops):
                            l_list_mut = True
                        if isinstance(eop, dict_mut_ops):
                            l_dict_mut = True
                        if isinstance(eop, DeleteField):
                            l_del_field = True
                        if isinstance(eop, StoreField) and not eop.fresh:
                            l_mut_fields.add(eop.offset)
                    if l_generic:
                        break

                if l_generic:
                    continue

                # Blocks that can reach `hdr` from outside `loop_body` (includes any outer loop feeding back into hdr).
                can_reach_hdr: set[Block] = set()
                rwork = [p for p in hdr.preds if p in in_graph and p not in loop_body]
                while rwork:
                    rb = rwork.pop()
                    if rb in can_reach_hdr:
                        continue
                    can_reach_hdr.add(rb)
                    for rp in rb.preds:
                        if rp in in_graph and rp not in can_reach_hdr:
                            rwork.append(rp)

                for idx, bvals in writes_by_local.items():
                    if idx < graph.argcount or idx in bad_locals or idx in backed_locals:
                        continue

                    ok_loop = True
                    used_in_loop = False
                    for wb, v in bvals:
                        if wb in loop_body:
                            used_in_loop = True
                            if not is_backed_write_val(
                                    v,
                                    list_mut=l_list_mut,
                                    dict_mut=l_dict_mut,
                                    del_field=l_del_field,
                                    mut_fields=l_mut_fields,
                                    generic=False,
                            ):
                                ok_loop = False
                                break
                        elif wb in can_reach_hdr:
                            if not is_backed_write_val(
                                    v,
                                    list_mut=has_list_mut,
                                    dict_mut=has_dict_mut,
                                    del_field=has_delete_field,
                                    mut_fields=mutated_field_offsets,
                                    generic=has_generic,
                            ):
                                ok_loop = False
                                break

                    if ok_loop and used_in_loop:
                        for lb in loop_body:
                            loop_backed_locals.setdefault(lb, set()).add(idx)

        def _is_any_mut(tag: ta.Any) -> bool:
            return tag == 'any_mut' or (isinstance(tag, tuple) and tag[0] == 'local_mut')

        def kill_owner(backed: dict[Value, tuple[ta.Any, Value | None]], dead: Value) -> None:
            dead_base = _strip_dup(dead)
            dead_info = backed.pop(dead, None)
            reparent_own: tuple[bool, Value | None, ta.Any] = (False, None, 'any_mut')
            if dead_info is not None:
                dtag, down = dead_info
                if (
                    dtag in ('tuple', 'list', 'dict', 'global', 'any_mut') or
                    (isinstance(dtag, tuple) and dtag[0] in ('field', 'local', 'local_mut'))
                ):
                    rtag: ta.Any = (
                        ('local_mut', dtag[1])
                        if (isinstance(dtag, tuple) and dtag[0] in ('local', 'local_mut')) else
                        'any_mut'
                    )
                    reparent_own = (True, down, rtag)

            stale = [
                k
                for k, (_, own) in backed.items()
                if own is not None
                and (own is dead or _strip_dup(own) is dead_base)
            ]
            for k in stale:
                if reparent_own[0]:
                    backed[k] = (reparent_own[2], reparent_own[1])
                else:
                    del backed[k]

        def kill_local_owners(backed: dict[Value, tuple[ta.Any, Value | None]], idx: int) -> None:
            stale = [
                k
                for k, (tag, own) in backed.items()
                if (
                    tag in (('local', idx), ('local_mut', idx)) or
                    (isinstance(own, (LoadLocal, MaterializeLocal)) and own.index == idx)
                )
            ]
            for k in stale:
                del backed[k]

        despec = graph.despecialized

        for b in order:
            preds = [p for p in b.preds if p in in_graph]
            if not preds or any(p not in out_backed for p in preds):
                backed: dict[Value, tuple[ta.Any, Value | None]] = {}
                sfields: set[tuple[Value, int]] = set()
                val_in_local: dict[Value, int] = {}

            elif len(preds) == 1:
                backed = dict(out_backed[preds[0]])
                sfields = set(out_sfields[preds[0]])
                val_in_local = dict(out_val_in_local[preds[0]])

            else:
                first = out_backed[preds[0]]
                rest = [out_backed[p] for p in preds[1:]]
                backed = {k: v for k, v in first.items() if all(m.get(k) == v for m in rest)}
                sfields = set.intersection(*(out_sfields[p] for p in preds))
                first_vl = out_val_in_local[preds[0]]
                rest_vl = [out_val_in_local[p] for p in preds[1:]]
                val_in_local = {k: v for k, v in first_vl.items() if all(m.get(k) == v for m in rest_vl)}

            def is_scalar(v: Value) -> bool:
                return v in scalar_no_fin or _strip_dup(v) in scalar_no_fin

            if preds and all(p in out_backed for p in preds):
                for phi in b.phis:
                    if phi.rep is not Rep.REF or len(phi.incoming) != len(b.preds):
                        continue
                    inc_ok = True
                    has_live = False
                    for pred, v in zip(b.preds, phi.incoming):
                        if pred not in in_graph or v is phi:
                            continue
                        if isinstance(v, (Const, Null, BoxBool)) or is_scalar(v):
                            continue

                        if v in out_backed[pred]:
                            has_live = True
                        else:
                            inc_ok = False
                            break

                    if inc_ok and has_live:
                        backed[phi] = ('any_mut', None)

            for op in b.ops:
                if isinstance(op, Release):
                    dup_arg_backed = (
                        op.state is not None and
                        op.state.callee is None and
                        isinstance(op.args[0], Dup) and
                        (
                            (
                                isinstance(dsrc := op.args[0].args[0], LoadLocal) and
                                dsrc.index < graph.argcount and
                                dsrc.index not in bad_locals and
                                dsrc.index not in writes_by_local
                            ) or (
                                b is not order[0] and
                                op.args[0].args[0] in entry_const_locals
                            )
                        )
                    )
                    if (
                            not op.observed and
                            not op.quiet and
                            op.state is not None and
                            op.at.offset not in despec and
                            op.state.instr.offset not in despec and
                            op.state.instr.resume_offset not in despec and
                            (
                                is_scalar(op.args[0]) or
                                dup_arg_backed or
                                op.args[0] in backed
                            )
                    ):
                        op.quiet = True
                        changed = True

                    if op.quiet and not op.observed:
                        kill_owner(backed, op.args[0])
                    else:
                        backed.clear()
                        sfields.clear()
                        val_in_local.clear()

                    continue

                if not is_non_clobbering(op):
                    backed.clear()
                    sfields.clear()
                    val_in_local.clear()
                    continue

                if isinstance(op, LoadStack) and (fi_info := for_iter_seq_loads.get(op)) is not None:
                    backed[op] = (fi_info[0], None)

                elif isinstance(op, LoadField) and op.landing is None and not op.cold_attr and not op.keys_version:
                    backed[op] = (('field', op.offset), op.args[0])
                    if is_scalar(op):
                        sfields.add((_strip_dup(op.args[0]), op.offset))

                elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)):
                    src_u = _strip_dup(op.args[0])
                    if (
                        isinstance(src_u, LoadField) and
                        src_u.landing is None and
                        not src_u.cold_attr and
                        not src_u.keys_version
                    ):
                        sfields.add((_strip_dup(src_u.args[0]), src_u.offset))

                elif isinstance(op, GuardType) and (op.cls in NO_FINALIZER or _is_pod_struct(op.cls)):
                    src_g = _strip_dup(op.args[0])
                    if (
                        isinstance(src_g, LoadField) and
                        src_g.landing is None and
                        not src_g.cold_attr and
                        not src_g.keys_version
                    ):
                        sfields.add((_strip_dup(src_g.args[0]), src_g.offset))

                elif isinstance(op, (TupleItem, LoadTupleItem)):
                    backed[op] = ('tuple', op.args[0])

                elif isinstance(op, Item):
                    backed[op] = ('tuple' if op.kind is tuple else 'list', op.args[0])

                elif isinstance(op, (DictItem, DictGet)):
                    backed[op] = ('dict', op.args[0])

                elif isinstance(op, ReadGlobal):
                    backed[op] = ('global', None)

                elif isinstance(op, TypeOf):
                    backed[op] = ('any_mut', op.args[0])

                elif isinstance(op, Dup):
                    src = op.args[0]
                    if isinstance(src, (LoadLocal, MaterializeLocal)):
                        backed[op] = (('local', src.index), src)

                    elif (loc_idx := val_in_local.get(src)) is not None:
                        backed[op] = (('local', loc_idx), None)

                    elif src in backed:
                        backed[op] = (backed[src][0], src)

                    elif isinstance(src, (
                            Phi,
                            AllocInstance,
                            CallRecord,
                            BuildTuple,
                            BuildList,
                            BuildDict,
                            BuildEmptyDict,
                            BuildEmptySet,
                    )):
                        backed[op] = ('any_mut', src)

                elif isinstance(op, Close):
                    kill_owner(backed, op.args[0])

                elif isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    kill_local_owners(backed, op.index)
                    stale_vl = [k for k, v_idx in val_in_local.items() if v_idx == op.index]
                    for k in stale_vl:
                        del val_in_local[k]

                    if isinstance(op, (StoreLocal, SwapLocal)):
                        kill_owner(backed, op.args[0])
                        val_in_local[op.args[0]] = op.index
                        val_in_local[_strip_dup(op.args[0])] = op.index

                    if (
                        isinstance(op, SwapLocal) and
                        (
                            op.index in backed_locals or
                            op.index in loop_backed_locals.get(b, ())
                        )
                    ):
                        backed[op] = ('overwritten_backed_local', None)

                elif isinstance(op, StoreField):
                    if not op.fresh:
                        off = op.offset
                        stale = [k for k, (tag, _) in backed.items() if tag == ('field', off) or _is_any_mut(tag)]
                        for k in stale:
                            del backed[k]
                    if op.owned:
                        kill_owner(backed, op.args[1])
                    if not op.fresh:
                        off = op.offset
                        fkey = (_strip_dup(op.args[0]), off)
                        if op.keeps and op.rep is Rep.REF and (is_scalar(op.args[1]) or fkey in sfields):
                            backed[op] = ('overwritten_scalar', None)
                        sfields = {k for k in sfields if k[1] != off}
                        if is_scalar(op.args[1]):
                            sfields.add(fkey)

                elif isinstance(op, DeleteField):
                    stale = [
                        k for k, (tag, _) in backed.items()
                        if _is_any_mut(tag) or (isinstance(tag, tuple) and tag[0] == 'field')
                    ]
                    for k in stale:
                        del backed[k]
                    sfields.clear()

                elif isinstance(op, StoreListInt):
                    stale = [k for k, (tag, _) in backed.items() if tag == 'list' or _is_any_mut(tag)]
                    for k in stale:
                        del backed[k]
                    if op.owned:
                        kill_owner(backed, op.args[2])
                    if is_scalar(op.args[2]):
                        backed[op] = ('overwritten_scalar', None)

                elif isinstance(op, StoreListSlice):
                    stale = [k for k, (tag, _) in backed.items() if tag == 'list' or _is_any_mut(tag)]
                    for k in stale:
                        del backed[k]

                elif isinstance(op, StoreDictItem):
                    stale = [k for k, (tag, _) in backed.items() if tag == 'dict' or _is_any_mut(tag)]
                    for k in stale:
                        del backed[k]
                    if op.owned:
                        kill_owner(backed, op.args[2])
                    if is_scalar(op.args[2]):
                        backed[op] = ('overwritten_scalar', None)

                elif isinstance(op, SetDiscard):
                    if is_scalar(op.args[1]):
                        backed[op] = ('overwritten_scalar', None)

                elif isinstance(op, DictPop):
                    stale = [k for k, (tag, _) in backed.items() if tag == 'dict' or _is_any_mut(tag)]
                    for k in stale:
                        del backed[k]

                elif isinstance(op, CallC):
                    stale = [k for k, (tag, _) in backed.items() if tag in ('list', 'dict') or _is_any_mut(tag)]
                    for k in stale:
                        del backed[k]

                elif isinstance(op, (BuildTuple, BuildList, BuildDict)):
                    for a, own in zip(op.args, op.owned):
                        if own:
                            kill_owner(backed, a)

                elif isinstance(op, (ListAppend, SetFuncAttr)):
                    if op.owned:
                        kill_owner(backed, op.args[1])

                elif isinstance(op, (VirtualSeqIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter)):
                    kill_owner(backed, op.args[0])

                elif isinstance(op, VirtualTupleIter):
                    for a in op.args:
                        kill_owner(backed, a)

            out_backed[b] = backed if isinstance(b.term, NON_CLOBBERING_TERMS) else {}
            out_sfields[b] = sfields if isinstance(b.term, NON_CLOBBERING_TERMS) else set()
            out_val_in_local[b] = val_in_local if isinstance(b.term, NON_CLOBBERING_TERMS) else {}

        return changed

    @staticmethod
    def _eliminate_borrowed_dups(order: list[Block]) -> bool:
        """
        Eliminate `d = Dup(src)` + matching `Close(d)`/`Release(d)` pairs when `d` only has read-only borrowing uses
        and `src` remains strictly alive across `d`'s lifetime.
        """

        # Map every Value to the set of blocks where it is used (in phis, ops, or terminators).
        use_blocks: dict[Value, set[Block]] = {}
        for b in order:
            for phi in b.phis:
                for v in phi.incoming:
                    use_blocks.setdefault(v, set()).add(b)

            for op in b.ops:
                for v in op.operands():
                    use_blocks.setdefault(v, set()).add(b)

            if b.term is not None:
                for v in b.term.operands():
                    use_blocks.setdefault(v, set()).add(b)

        changed = False
        for b in order:
            if not b.ops:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if not isinstance(op, Dup):
                    i += 1
                    continue

                d = op
                src = d.args[0]
                if src is d or src.rep is not Rep.REF:
                    i += 1
                    continue

                ub = use_blocks.get(d)
                if not ub:
                    i += 1
                    continue

                if OptimizeRefcounts._try_elim_transfer_dup(b, i, d, src, use_blocks):
                    changed = True
                    continue

                if ub == {b}:
                    if OptimizeRefcounts._try_elim_intra_block(b, i, d, src, use_blocks):
                        changed = True
                        # Re-check index `i` since `b.ops[i]` was removed.
                        continue

                elif len(ub) <= 3 and b in ub and isinstance(b.term, Branch):
                    if OptimizeRefcounts._try_elim_branch_dup(b, i, d, src, ub, use_blocks):
                        changed = True
                        continue

                i += 1

        return changed

    @staticmethod
    def _try_elim_transfer_dup(
            b: Block,
            i_def: int,
            d: Dup,
            src: Value,
            use_blocks: dict[Value, set[Block]],
    ) -> bool:
        """
        Eliminate a trivial SSA ownership transfer `d = Dup(src); ...non-leaving...; Close(src)/Release(quiet, src)`
        where `src` is a fresh SSA-owned value in `b` with no remaining uses after the kill: deleting both `Dup` and
        the kill of `src` and replacing `d -> src` transfers `src`'s single owned reference directly to `d`'s uses.
        """

        if d.type is not None and d.type is not src.type:
            return False

        if use_blocks.get(src) != {b}:
            return False

        if any(v is src for phi in b.phis for v in phi.incoming):
            return False

        if b.term is not None and any(v is src for v in b.term.operands()):
            return False

        if _classify_src(b, i_def, src) != 'ssa':
            return False

        i_src_kill = -1
        mid_drop_ops: list[Op] = []
        for k in range(i_def + 1, len(b.ops)):
            mid = b.ops[k]
            if (
                (isinstance(mid, Close) and len(mid.args) == 1 and mid.args[0] is src) or
                (
                    isinstance(mid, Release) and
                    mid.quiet and
                    not mid.observed and
                    len(mid.args) == 1 and
                    _is_kill_op(mid, src)
                )
            ):
                i_src_kill = k
                break

            if _is_kill_op(mid, d):
                return False

            if not mid.LEAVES and mid.state is None:
                if any(v is src for v in mid.operands()):
                    return False
                continue

            if not is_non_clobbering(mid) or mid.state is None:
                return False

            if any(a is src or a is d for a in mid.args):
                return False

            st = mid.state
            if sum(1 for v in st.drops if v is d) != 1:
                return False

            if (
                any(e.value is d for e in st.stack) or
                any(pv is d for _, pv in st.pending) or
                any(lv is d for _, lv in st.live) or
                (st.callee is not None and any(cv is d for cv in st.callee.values()))
            ):
                return False

            # Ensure `mid` does not leave with an already-constructed virtual wrapper holding `d` while `src` is live.
            if any(
                isinstance(e.value, VirtualRecord) and any(a is d for a in e.value.args)
                for e in st.stack
            ):
                return False

            mid_drop_ops.append(mid)

        if i_src_kill < 0:
            return False

        for k in range(i_src_kill + 1, len(b.ops)):
            if any(v is src for v in b.ops[k].operands()):
                return False

        for mid in mid_drop_ops:
            st = check.not_none(mid.state)
            mid.state = FrameState(
                st.instr,
                st.stack,
                st.pending,
                st.live,
                tuple(v for v in st.drops if v is not d),
                st.callee,
            )

        del b.ops[i_src_kill]
        del b.ops[i_def]

        repl: dict[Value, Value] = {d: src}
        d_blocks = use_blocks.pop(d, set())
        for ub_blk in d_blocks:
            for phi in ub_blk.phis:
                phi.replace_operands(repl)
            for uop in ub_blk.ops:
                uop.replace_operands(repl)
            if ub_blk.term is not None:
                ub_blk.term.replace_operands(repl)

        use_blocks.setdefault(src, set()).update(d_blocks)
        return True

    @staticmethod
    def _try_elim_intra_block(
            b: Block,
            i_def: int,
            d: Dup,
            src: Value,
            use_blocks: dict[Value, set[Block]],
    ) -> bool:
        if any(v is d for phi in b.phis for v in phi.incoming):
            return False
        if b.term is not None and any(v is d for v in b.term.operands()):
            return False

        # Find the last op in `b` using `d`.
        i_kill = -1
        for j in range(i_def + 1, len(b.ops)):
            if any(v is d for v in b.ops[j].operands()):
                i_kill = j

        if i_kill < 0 or not _is_kill_op(b.ops[i_kill], d):
            return False

        src_kind = _classify_src(b, i_def, src)
        for j in range(i_def + 1, i_kill):
            mid = b.ops[j]
            if _op_kills_src(mid, src, src_kind):
                # Allow `Close(src)` after the last non-kill use of `d` when only pure `Close` ops precede `Close(d)`.
                if (
                    isinstance(mid, Close) and
                    len(mid.args) == 1 and
                    mid.args[0] is src and
                    isinstance(b.ops[i_kill], Close) and
                    all(
                        isinstance(b.ops[k], Close) and not any(a is d for a in b.ops[k].args)
                        for k in range(j + 1, i_kill)
                    )
                ):
                    break
                return False

            if not is_non_clobbering(mid):
                # Across a clobbering op (only allowed for strictly SSA-owned `src`), `d` may only appear in
                # `state.drops` or `state.callee` (and `Release.args[1:]` — dropped cleanly when `d` is deleted).
                if src_kind != 'ssa':
                    return False

                if isinstance(mid, Release):
                    if mid.args[0] is d or _state_has_live_stack_use(mid, d):
                        return False
                else:
                    if any(a is d for a in mid.args) or _state_has_live_stack_use(mid, d):
                        return False

                if _state_has_ctor_inst(mid, d):
                    return False
                continue

            if any(a is d for a in mid.args) and not _op_borrows_arg(mid, d):
                return False
            if _state_has_ctor_inst(mid, d):
                return False

        # Rewrite all intermediate uses of `d` to borrow `src` (marking cold leaving stack entries `dup=True`),
        # and delete both `d = Dup(src)` and its closing `Close(d)`/`Release(d)`.
        for j in range(i_def + 1, i_kill):
            mid = b.ops[j]
            if isinstance(mid, Release) and any(a is d for a in mid.args[1:]):
                mid.args = [mid.args[0], *(a for a in mid.args[1:] if a is not d)]
                if mid.state is not None:
                    mid.state = mid.state.replace_borrowed_dup(d, src)
            else:
                _rewrite_op_dup(mid, d, src)

        del b.ops[i_kill]
        del b.ops[i_def]
        use_blocks.pop(d, None)
        use_blocks.setdefault(src, set()).add(b)
        return True

    @staticmethod
    def _try_elim_branch_dup(
            b: Block,
            i_def: int,
            d: Dup,
            src: Value,
            ub: set[Block],
            use_blocks: dict[Value, set[Block]],
    ) -> bool:
        """
        Handle the `POP_JUMP_IF_NONE` / 2-arm diamond pattern: `d = Dup(src)` in `b` ending in `Branch(cond, t, f)`
        where `t` and `f` have `preds == [b]`, `d` is never used outside `{b, t, f}`, and each arm either closes `d`
        within a non-clobbering prefix or proves `d is None` (immortal) via `cond = IsNone(d)`.
        """

        term = b.term
        if not isinstance(term, Branch):
            return False
        t_blk, f_blk = term.then, term.orelse
        if t_blk is b or f_blk is b or t_blk is f_blk:
            return False
        if not (ub <= {b, t_blk, f_blk}):
            return False
        if any(v is d for phi in b.phis for v in phi.incoming):
            return False
        if term.cond is d:
            return False

        # Check `b` from `i_def + 1` to end of `b.ops`: no clobbers, `src` stays alive, `d` only borrowed.
        src_kind = _classify_src(b, i_def, src)
        for j in range(i_def + 1, len(b.ops)):
            mid = b.ops[j]
            if not is_non_clobbering(mid):
                return False
            if _op_kills_src(mid, src, src_kind):
                return False
            if any(a is d for a in mid.args) and not _op_borrows_arg(mid, d):
                return False
            if _state_has_ctor_inst(mid, d):
                return False

        is_none_on_then = (
            isinstance(term.cond, IsNone) and
            (term.cond.args[0] is d or term.cond.args[0] is src)
        )

        def check_mid(mid: Op) -> bool:
            if _op_kills_src(mid, src, src_kind):
                return False

            if not is_non_clobbering(mid):
                if src_kind != 'ssa':
                    return False

                if isinstance(mid, Release):
                    if mid.args[0] is d or _state_has_live_stack_use(mid, d):
                        return False
                else:
                    if any(a is d for a in mid.args) or _state_has_live_stack_use(mid, d):
                        return False

                return not _state_has_ctor_inst(mid, d)

            if any(a is d for a in mid.args) and not _op_borrows_arg(mid, d):
                return False
            return not _state_has_ctor_inst(mid, d)

        def check_arm(arm: Block, allow_none_skip: bool) -> tuple[int, int] | None:
            """Return `(kill_idx, early_src_close_idx)` (`-1` when absent/Leave-exiting), or `None` if unsafe."""

            if arm.preds != [b]:
                return None
            if any(v is d for phi in arm.phis for v in phi.incoming):
                return None

            if isinstance(arm.term, Leave):
                for mid in arm.ops:
                    if not check_mid(mid):
                        return None

                if any(v is d for v in arm.term.state.values()):
                    if arm.term.state.callee is not None:
                        cf: CalleeFrame | None = arm.term.state.callee
                        while cf is not None:
                            if cf.ctor_inst is d:
                                return None
                            cf = cf.parent

                return (-1, -1)

            if arm.term is not None and any(v is d for v in arm.term.operands()):
                return None
            last_use = -1
            for j, aop in enumerate(arm.ops):
                if any(v is d for v in aop.operands()):
                    last_use = j

            if last_use < 0:
                return (-1, -1) if allow_none_skip else None
            if not _is_kill_op(arm.ops[last_use], d):
                return None
            early_src_close = -1
            for j in range(last_use):
                mid = arm.ops[j]
                if (
                    src_kind == 'ssa' and
                    early_src_close < 0 and
                    isinstance(mid, Close) and
                    mid.args[0] is src
                ):
                    # Allow sinking pure `Close(src)` down to `Close(d)`/`Release(d)` if every op in between only
                    # mentions `d` as an extra drop on non-observed `Release` (where `d -> src` preserves cold closes)
                    # and neither kills `src` nor leaves elsewhere.
                    can_sink = True
                    for k in range(j + 1, last_use):
                        between = arm.ops[k]
                        if _op_kills_src(between, src, src_kind):
                            can_sink = False
                            break

                        if isinstance(between, Release):
                            if between.observed or between.args[0] is d or not any(a is d for a in between.args[1:]):
                                can_sink = False
                                break

                            if _state_has_live_stack_use(between, d) or _state_has_ctor_inst(between, d):
                                can_sink = False
                                break

                        elif between.state is not None or not is_non_clobbering(between) or \
                                any(a is d for a in between.args):
                            can_sink = False
                            break

                    if can_sink:
                        early_src_close = j
                        continue

                if early_src_close >= 0:
                    continue
                if not check_mid(mid):
                    return None

            return (last_use, early_src_close)

        def rewrite_arm(arm: Block, kill_idx: int, early_src_close: int) -> None:
            end = kill_idx if kill_idx >= 0 else len(arm.ops)
            for j in range(end):
                if j == early_src_close:
                    continue
                mid = arm.ops[j]
                if isinstance(mid, Release) and any(a is d for a in mid.args[1:]):
                    if early_src_close >= 0 and j > early_src_close:
                        # `Close(src)` moved past this `Release`: keep `src` in `args[1:]` in `d`'s place.
                        mid.args = [mid.args[0], *(src if a is d else a for a in mid.args[1:])]
                    else:
                        mid.args = [mid.args[0], *(a for a in mid.args[1:] if a is not d)]

                    if mid.state is not None:
                        mid.state = mid.state.replace_borrowed_dup(d, src)
                else:
                    _rewrite_op_dup(mid, d, src)

            if early_src_close >= 0:
                arm.ops[kill_idx] = arm.ops[early_src_close]
                del arm.ops[early_src_close]

            elif kill_idx >= 0:
                del arm.ops[kill_idx]

            elif isinstance(arm.term, Leave):
                arm.term.state = arm.term.state.replace_borrowed_dup(d, src)

            use_blocks.setdefault(src, set()).add(arm)

        t_res = check_arm(t_blk, allow_none_skip=is_none_on_then)
        if t_res is None:
            return False
        f_res = check_arm(f_blk, allow_none_skip=False)
        if f_res is None:
            return False

        # Rewrite `b`, `t_blk`, `f_blk` and delete `d = Dup(src)` plus arm kills.
        for j in range(i_def + 1, len(b.ops)):
            _rewrite_op_dup(b.ops[j], d, src)
        rewrite_arm(t_blk, t_res[0], t_res[1])
        rewrite_arm(f_blk, f_res[0], f_res[1])
        del b.ops[i_def]
        use_blocks.pop(d, None)
        use_blocks.setdefault(src, set()).add(b)
        return True

    @staticmethod
    def _borrow_tuple_items(order: list[Block]) -> bool:
        """
        Mark intra-block `Item(tuple)`, `TupleItem`, and `LoadTupleItem` as `borrowed=True` and delete their matching
        `Close`/`Release` when all uses before the kill are strictly borrowing and the immutable parent tuple stays
        alive across the entire lifetime (zero INCREF/DECREF on the hot path; cold leaves materialize via `sr_dup`).
        """

        use_blocks: dict[Value, set[Block]] = {}
        for b in order:
            for phi in b.phis:
                for v in phi.incoming:
                    use_blocks.setdefault(v, set()).add(b)
            for op in b.ops:
                for v in op.operands():
                    use_blocks.setdefault(v, set()).add(b)
            if b.term is not None:
                for v in b.term.operands():
                    use_blocks.setdefault(v, set()).add(b)

        changed = False
        for b in order:
            if not b.ops:
                continue
            i = 0
            while i < len(b.ops):
                op = b.ops[i]
                if not (
                    (isinstance(op, (TupleItem, LoadTupleItem)) and not op.borrowed) or
                    (isinstance(op, Item) and op.kind is tuple and not op.borrowed)
                ):
                    i += 1
                    continue

                tup = op.args[0]
                if tup is op or tup.rep is not Rep.REF or use_blocks.get(op) != {b}:
                    i += 1
                    continue
                if any(v is op for phi in b.phis for v in phi.incoming) or (
                        b.term is not None and any(v is op for v in b.term.operands())
                ):
                    i += 1
                    continue

                i_kill = -1
                for j in range(i + 1, len(b.ops)):
                    if any(v is op for v in b.ops[j].operands()):
                        i_kill = j

                if i_kill < 0:
                    i += 1
                    continue
                kill_op = b.ops[i_kill]
                if not _is_kill_op(kill_op, op) or (isinstance(kill_op, Release) and len(kill_op.args) > 1):
                    i += 1
                    continue

                tup_kind = _classify_src(b, i, tup)
                ok = True
                for j in range(i + 1, i_kill):
                    mid = b.ops[j]
                    if _op_kills_src(mid, tup, tup_kind):
                        ok = False
                        break

                    if not is_non_clobbering(mid):
                        if tup_kind != 'ssa':
                            ok = False
                            break
                        if isinstance(mid, Release):
                            if mid.args[0] is op or _state_has_live_stack_use(mid, op):
                                ok = False
                                break
                        else:
                            if any(a is op for a in mid.args) or _state_has_live_stack_use(mid, op):
                                ok = False
                                break
                        if _state_has_ctor_inst(mid, op):
                            ok = False
                            break
                        if (
                            mid.state is not None and
                            (
                                any(v is op for _, v in mid.state.pending) or
                                any(v is op for _, v in mid.state.live)
                            )
                        ):
                            ok = False
                            break
                        continue

                    if any(a is op for a in mid.args) and not _op_borrows_arg(mid, op):
                        ok = False
                        break
                    if _state_has_ctor_inst(mid, op):
                        ok = False
                        break
                    if (
                        mid.state is not None and
                        (
                            any(v is op for _, v in mid.state.pending) or
                            any(v is op for _, v in mid.state.live)
                        )
                    ):
                        ok = False
                        break

                if not ok:
                    i += 1
                    continue

                op.borrowed = True
                for j in range(i + 1, i_kill):
                    mid = b.ops[j]
                    if isinstance(mid, Release) and any(a is op for a in mid.args[1:]):
                        mid.args = [mid.args[0], *(a for a in mid.args[1:] if a is not op)]
                    if mid.state is not None:
                        mid.state = mid.state.replace_borrowed_dup(op, op)

                del b.ops[i_kill]
                changed = True
                i += 1

        return changed
