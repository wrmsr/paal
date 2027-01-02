"""
Authoritative, single-source-of-truth trait metadata for HIR `Op` subclasses.

Centralizes the op-classification tables shared across lifting, optimization passes, lowering, and verification.
Unknown external `Op` subclasses fail closed unless they declare `TRAITS` on the class itself (e.g. `Record`).
"""
import typing as ta

from . import ops as _ops
from .ops import Op
from .traits import OpTraits


##


# The 22 ops in `ir.ops` that may execute arbitrary Python or mutate external state (fail-closed allowlist complement).
_CLOBBERING_IR_OPS: frozenset[type[Op]] = frozenset((
    _ops.BackEdge,
    _ops.Call,
    _ops.CallBound,
    _ops.CallBuiltin,
    _ops.CallC,
    _ops.CallEx,
    _ops.CallGetter,
    _ops.CallKnown,
    _ops.CallLruCache,
    _ops.CallMapCtor,
    _ops.CallRecord,
    _ops.CheckBreaker,
    _ops.Compare,
    _ops.DeleteField,
    _ops.Generic,
    _ops.GetAttrDefault,
    _ops.IsInstance,
    _ops.IsSubclass,
    _ops.Leaf,
    _ops.MakeContainer,
    _ops.ObjectGetAttr,
    _ops.PopExcept,
    _ops.Release,
    _ops.Resumed,
    _ops.StoreField,
))

# Fail-closed allowlist of ops statically guaranteed never to read or write shared mutable heap (used by
# `strict` memory model in EliminateGuards, ForwardLoads, and HoistInvariants). Ops with kind/flag-dependent
# behavior (`Item`, `DictItem`, `DictGet`, `Contains`, `Length`, `Truth`, `GetIter`, `StoreField`, `Release`,
# `CallRecord`, `GuardGlobal`, `GuardCell`) are excluded here and checked dynamically in `is_shared_heap_op`.
# `GuardFieldIs` and `GuardEmptyDict` read mutable shared state and are excluded too. Any newly added op
# defaults to touching shared heap unless listed here.
_HEAP_FREE_SET: frozenset[type[Op]] = frozenset((
    # Constants, locals, stack slots, unpack/iter scratch
    _ops.Const,
    _ops.ConstBool,
    _ops.ConstFloat,
    _ops.ConstInt,
    _ops.Null,
    _ops.LoadLocal,
    _ops.StoreLocal,
    _ops.SwapLocal,
    _ops.MaterializeLocal,
    _ops.LoadStack,
    _ops.CopyFreeVars,
    _ops.ExtractOut,
    _ops.IterItem,
    _ops.UnpackItem,
    # Identity, refcount, type checks, and structural guards
    _ops.Dup,
    _ops.Close,
    _ops.IsSame,
    _ops.IsNone,
    _ops.IsTrue,
    _ops.TypeOf,
    _ops.IsTypeVersion,
    _ops.WeakrefNew,
    _ops.GuardType,
    _ops.GuardUnshadowed,
    _ops.GuardVersionSet,
    _ops.GuardClassVersion,
    _ops.GuardNoDict,
    _ops.GuardNoFrameObject,
    _ops.GuardNonNull,
    _ops.GuardIs,
    _ops.GuardCFunction,
    _ops.GuardListOrTuple,
    _ops.GuardTupleLen,
    _ops.GuardFunction,
    _ops.IsInstanceKnown,
    _ops.IsSubclassKnown,
    _ops.AbcToken,
    _ops.ResolveMethod,
    _ops.ObjectLock,
    _ops.ArrayUnlock,
    _ops.ArrayCacheSuspend,
    # Pure scalar / numeric / boolean arithmetic and conversions
    _ops.BoxBool,
    _ops.BoxFloat,
    _ops.BoxInt,
    _ops.UnboxFloat,
    _ops.UnboxInt,
    _ops.UnboxIntIndex,
    _ops.UnboxNumber,
    _ops.BoolBitop,
    _ops.BoolNot,
    _ops.BoolOf,
    _ops.BoolToInt,
    _ops.IntAbs,
    _ops.IntArithObj,
    _ops.IntBinary,
    _ops.IntBitCount,
    _ops.IntBitLength,
    _ops.IntBitop,
    _ops.IntCompare,
    _ops.IntCompareObj,
    _ops.IntMask,
    _ops.IntWideChain,
    _ops.IntToFloat,
    _ops.IntToStr,
    _ops.IntUnary,
    _ops.FloatAbs,
    _ops.FloatBinary,
    _ops.FloatCompare,
    _ops.FloatNeg,
    _ops.FloatSqrt,
    _ops.FloatToInt,
    _ops.FloatTrig,
    _ops.Chr,
    _ops.Ord,
    # Immutable sequence / struct / index ops
    _ops.StrConcat,
    _ops.StrEqual,
    _ops.StrOrdItem,
    _ops.TupleFloatItem,
    _ops.TupleIntItem,
    _ops.StrRepeat,
    _ops.StrSlice,
    _ops.BytesConcat,
    _ops.BytesEqual,
    _ops.BytesItem,
    _ops.BytesNew,
    _ops.BytesSlice,
    _ops.BytesSliceToInt,
    _ops.BytesToInt,
    _ops.Tuple2Eq,
    _ops.TupleCompare,
    _ops.TupleConcat,
    _ops.TupleEqual,
    _ops.TupleItem,
    _ops.LoadTupleItem,
    _ops.TupleSlice,
    _ops.TupleSplice,
    _ops.StructCheckOffset,
    _ops.StructPack,
    _ops.StructUnpackBytes,
    _ops.PolyEq,
    _ops.EnumIdx,
    _ops.RangeIdx,
    _ops.FloatIterVal,
    # Fresh thread-private allocations and virtual placeholders
    _ops.AllocInstance,
    _ops.BuildTuple,
    _ops.BuildList,
    _ops.BuildIntList,
    _ops.IntListAppend,
    _ops.IntListItem,
    _ops.IntListStore,
    _ops.IntListLen,
    _ops.IntListPop,
    _ops.IntListReduce,
    _ops.IntListCheckLen,
    _ops.BuildDict,
    _ops.BuildEmptyDict,
    _ops.BuildEmptySet,
    _ops.ByteArrayNew,
    _ops.MakeBoundMethod,
    _ops.MakeFunction,
    _ops.MakeGen1,
    _ops.VirtualBoundMethod,
    _ops.VirtualDict,
    _ops.VirtualDictIter,
    _ops.VirtualEmptyDict,
    _ops.VirtualEnumIter,
    _ops.VirtualFunc,
    _ops.VirtualList,
    _ops.VirtualRangeIter,
    _ops.VirtualRecord,
    _ops.VirtualSeqIter,
    _ops.VirtualSetIter,
    _ops.VirtualTuple,
    _ops.VirtualTupleIter,
    _ops.VirtualZipIter,
))

_NEVER_NONE_SET: frozenset[type[Op]] = frozenset((
    _ops.BoxInt,
    _ops.BoxFloat,
    _ops.BoxBool,
    _ops.Chr,
    _ops.BuildTuple,
    _ops.BuildList,
    _ops.BuildIntList,
    _ops.BuildDict,
    _ops.BuildEmptyDict,
    _ops.BuildEmptySet,
    _ops.AllocInstance,
    _ops.MakeBoundMethod,
    _ops.MakeFunction,
    _ops.IntToStr,
    _ops.StrConcat,
    _ops.StrRepeat,
    _ops.StrSlice,
    _ops.BytesConcat,
    _ops.BytesNew,
    _ops.BytesSlice,
    _ops.StructPack,
    _ops.ByteArrayNew,
    _ops.ByteArraySlice,
    _ops.ListToTuple,
    _ops.TupleConcat,
    _ops.TupleSlice,
    _ops.TupleSplice,
    _ops.VirtualTuple,
    _ops.VirtualList,
    _ops.VirtualDict,
    _ops.VirtualEmptyDict,
    _ops.VirtualBoundMethod,
    _ops.VirtualFunc,
    _ops.VirtualRecord,
    _ops.VirtualSeqIter,
    _ops.VirtualTupleIter,
    _ops.VirtualEnumIter,
    _ops.VirtualDictIter,
    _ops.VirtualSetIter,
    _ops.VirtualRangeIter,
    _ops.VirtualZipIter,
))

_BOX_UNBOX_BARRIER_SET: frozenset[type[Op]] = frozenset((
    _ops.Close,
    _ops.Release,
    _ops.StoreLocal,
    _ops.SwapLocal,
    _ops.BuildTuple,
    _ops.BuildList,
    _ops.BuildDict,
    _ops.ListAppend,
    _ops.SetFuncAttr,
    _ops.StoreListInt,
    _ops.StoreDictItem,
    _ops.VirtualSeqIter,
    _ops.VirtualTupleIter,
    _ops.VirtualEnumIter,
    _ops.VirtualDictIter,
    _ops.VirtualSetIter,
    _ops.VirtualZipIter,
))

_DEAD_PURE_SET: frozenset[type[Op]] = frozenset((
    _ops.Const,
    _ops.ConstInt,
    _ops.ConstFloat,
    _ops.ConstBool,
    _ops.Null,
    _ops.LoadLocal,
    _ops.IsSame,
    _ops.IsNone,
    _ops.IsTrue,
    _ops.IsTypeVersion,
    _ops.BoolNot,
    _ops.BoolToInt,
    _ops.IntCompare,
    _ops.FloatCompare,
    _ops.VirtualTuple,
    _ops.VirtualList,
    _ops.VirtualDict,
    _ops.VirtualEmptyDict,
    _ops.VirtualBoundMethod,
    _ops.VirtualFunc,
    _ops.VirtualRecord,
    _ops.EnumIdx,
    _ops.RangeIdx,
    _ops.FloatIterVal,
    _ops.ArrayBuf,
    _ops.ArrayLen,
    _ops.StructUnpackBytes,
))

_CAN_LEAVE_SET: frozenset[type[Op]] = frozenset((
    _ops.UnboxInt,
    _ops.UnboxFloat,
    _ops.IntBinary,
    _ops.FloatBinary,
    _ops.GuardNoFrameObject,
    _ops.Release,
    _ops.GuardType,
    _ops.GuardUnshadowed,
    _ops.GuardVersionSet,
    _ops.LoadField,
    _ops.ObjectGetAttr,
    _ops.GetAttrDefault,
    _ops.LoadMember,
    _ops.StoreMember,
    _ops.StructUnpackBytes,
    _ops.GuardFunction,
    _ops.BoolOf,
    _ops.GuardIs,
    _ops.GuardGlobal,
    _ops.ObjectLock,
    _ops.BytesItem,
    _ops.TupleFloatItem,
    _ops.TupleIntItem,
    _ops.BuildIntList,
    _ops.IntListItem,
    _ops.IntListStore,
    _ops.IntListPop,
    _ops.IntListReduce,
    _ops.IntListCheckLen,
))

_VIRTUAL_SET: frozenset[type[Op]] = frozenset((
    _ops.VirtualTuple,
    _ops.VirtualList,
    _ops.VirtualDict,
    _ops.VirtualEmptyDict,
    _ops.VirtualBoundMethod,
    _ops.VirtualFunc,
    _ops.VirtualRecord,
    _ops.VirtualSeqIter,
    _ops.VirtualTupleIter,
    _ops.VirtualEnumIter,
    _ops.VirtualDictIter,
    _ops.VirtualSetIter,
    _ops.VirtualRangeIter,
    _ops.VirtualZipIter,
))

_VIRTUAL_LOOP_ITER_SET: frozenset[type[Op]] = frozenset((
    _ops.VirtualSeqIter,
    _ops.VirtualRangeIter,
    _ops.VirtualTupleIter,
    _ops.VirtualEnumIter,
    _ops.VirtualDictIter,
    _ops.VirtualSetIter,
    _ops.VirtualZipIter,
))

_VIRTUAL_VALUE_SET: frozenset[type[Op]] = frozenset((
    _ops.VirtualTuple,
    _ops.VirtualList,
    _ops.VirtualDict,
    _ops.VirtualEmptyDict,
    _ops.VirtualBoundMethod,
    _ops.VirtualFunc,
    _ops.VirtualRecord,
))

_VIRTUAL_COMPOSITE_SET: frozenset[type[Op]] = frozenset((
    _ops.VirtualRecord,
    _ops.VirtualTuple,
    _ops.VirtualList,
    _ops.VirtualDict,
))

_VIRTUAL_REF_ITER_SET: frozenset[type[Op]] = frozenset((
    _ops.VirtualSeqIter,
    _ops.VirtualEnumIter,
    _ops.VirtualDictIter,
    _ops.VirtualSetIter,
))

_ARRAY_ITEM_SET: frozenset[type[Op]] = frozenset((
    _ops.ArrayIntItem,
    _ops.StoreArrayInt,
    _ops.ArrayDoubleItem,
    _ops.StoreArrayDouble,
))

_CALL_SET: frozenset[type[Op]] = frozenset((
    _ops.Call,
    _ops.CallKnown,
    _ops.CallBound,
    _ops.CallEx,
    _ops.CallC,
    _ops.CallLruCache,
    _ops.CallBuiltin,
    _ops.CallRecord,
    _ops.CallGetter,
    _ops.CallMapCtor,
))

_NEEDS_STATE_SET: frozenset[type[Op]] = frozenset((
    _ops.AllocInstance,
    _ops.WeakrefNew,
    _ops.UnboxInt,
    _ops.UnboxFloat,
    _ops.Generic,
    _ops.PopExcept,
    _ops.GuardNoFrameObject,
    _ops.Release,
    _ops.GuardType,
    _ops.GuardUnshadowed,
    _ops.GuardVersionSet,
    _ops.LoadField,
    _ops.ObjectGetAttr,
    _ops.GetAttrDefault,
    _ops.GuardFunction,
    _ops.BoolOf,
    _ops.GuardIs,
    _ops.GuardGlobal,
    _ops.ObjectLock,
))

_DEFINITELY_NON_NULL_SET: frozenset[type[Op]] = frozenset((
    _ops.Const,
    _ops.BoxInt,
    _ops.BoxFloat,
    _ops.BoxBool,
    _ops.Chr,
    _ops.BuildList,
    _ops.BuildIntList,
    _ops.BuildTuple,
    _ops.BuildDict,
    _ops.BuildEmptyDict,
    _ops.BuildEmptySet,
    _ops.AllocInstance,
    _ops.MakeFunction,
    _ops.Item,
    _ops.LoadField,
    _ops.ExtractOut,
    _ops.IntToStr,
    _ops.StrConcat,
    _ops.StrRepeat,
    _ops.BytesConcat,
    _ops.BytesNew,
    _ops.BytesSlice,
    _ops.StructPack,
    _ops.ByteArrayNew,
    _ops.ByteArraySlice,
    _ops.ListSlice,
    _ops.ListRepeat,
    _ops.ListToTuple,
    _ops.StrSlice,
    _ops.TupleSlice,
    _ops.TupleConcat,
    _ops.TupleSplice,
    _ops.IntBitop,
    _ops.IntArithObj,
    _ops.IntUnary,
    _ops.SetBinop,
    _ops.SetIorSub,
    _ops.DictItem,
    _ops.DictGet,
    _ops.GetIter,
))

_NON_ESCAPING_USE_SET: frozenset[type[Op]] = frozenset((
    _ops.GuardType,
    _ops.GuardUnshadowed,
    _ops.GuardVersionSet,
    _ops.GuardNoDict,
    _ops.GuardNonNull,
    _ops.GuardIs,
    _ops.GuardCFunction,
    _ops.GuardFieldIs,
    _ops.IsTypeVersion,
    _ops.IsSame,
    _ops.IsNone,
    _ops.TypeOf,
    _ops.LoadField,
    _ops.LoadMember,
    _ops.StoreMember,
    _ops.StructPack,
    _ops.StructPackInto,
    _ops.StructCheckOffset,
    _ops.StructUnpackBytes,
    _ops.StructUnpackByteArray,
    _ops.Close,
))

_LIST_MUT_SET: frozenset[type[Op]] = frozenset((
    _ops.ListAppend,
    _ops.ListExtend,
    _ops.StoreListInt,
    _ops.StoreListSlice,
    _ops.ListReversePrefix,
    _ops.CallC,
))

_DICT_MUT_SET: frozenset[type[Op]] = frozenset((
    _ops.StoreDictItem,
    _ops.DictPop,
    _ops.SetFuncAttr,
    _ops.CallC,
))

_SET_MUT_SET: frozenset[type[Op]] = frozenset((
    _ops.SetAdd,
    _ops.SetDiscard,
    _ops.SetIorSub,
    _ops.CallC,
))

_ARRAY_MUT_SET: frozenset[type[Op]] = frozenset((
    _ops.ArrayAppendInt,
    _ops.ArrayPopInt,
    _ops.CallC,
))

# Ops that return a freshly owned SSA REF (guaranteed alive until closed, released, stolen, or stored).
_FRESH_OWNED_SET: frozenset[type[Op]] = frozenset((
    _ops.AllocInstance,
    _ops.BoxFloat,
    _ops.BoxInt,
    _ops.BuildDict,
    _ops.BuildEmptyDict,
    _ops.BuildEmptySet,
    _ops.BuildList,
    _ops.BuildTuple,
    _ops.ByteArrayNew,
    _ops.ByteArraySlice,
    _ops.BytesConcat,
    _ops.BytesNew,
    _ops.BytesSlice,
    _ops.Call,
    _ops.CallBound,
    _ops.CallBuiltin,
    _ops.CallC,
    _ops.CallEx,
    _ops.CallGetter,
    _ops.CallKnown,
    _ops.CallLruCache,
    _ops.CallMapCtor,
    _ops.CallRecord,
    _ops.Chr,
    _ops.DictGet,
    _ops.DictItem,
    _ops.DictIterVal,
    _ops.DictLookupTuple2,
    _ops.DictPop,
    _ops.Dup,
    _ops.GetIter,
    _ops.IntArithObj,
    _ops.IntBitop,
    _ops.IntToStr,
    _ops.IntUnary,
    _ops.Item,
    _ops.IterItem,
    _ops.ListRepeat,
    _ops.ListSlice,
    _ops.LoadClass,
    _ops.LoadTypeName,
    _ops.LoadField,
    _ops.ObjectGetAttr,
    _ops.GetAttrDefault,
    _ops.LoadGetSet,
    _ops.LoadStack,
    _ops.LoadTupleItem,
    _ops.MakeBoundMethod,
    _ops.MakeFunction,
    _ops.MakeGen1,
    _ops.ReadGlobal,
    _ops.Resumed,
    _ops.SetBinop,
    _ops.SetIorSub,
    _ops.StrConcat,
    _ops.StrRepeat,
    _ops.StrSlice,
    _ops.StructPack,
    _ops.SwapLocal,
    _ops.ListToTuple,
    _ops.TupleConcat,
    _ops.TupleItem,
    _ops.TupleSlice,
    _ops.TupleSplice,
    _ops.TypeOf,
    _ops.UnpackItem,
    _ops.VirtualDictIter,
    _ops.VirtualSetIter,
    _ops.VirtualEnumIter,
    _ops.VirtualRangeIter,
    _ops.VirtualSeqIter,
    _ops.VirtualTupleIter,
    _ops.VirtualZipIter,
    _ops.WeakrefGet,
    _ops.WeakrefNew,
    _ops.ZipVal,
))

# Ops that allocate a guaranteed-fresh unique heap object (never `is`-equal to any pre-existing `Const`).
_FRESH_UNIQUE_ALLOC_SET: frozenset[type[Op]] = frozenset((
    _ops.AllocInstance,
    _ops.BuildList,
    _ops.BuildDict,
    _ops.BuildEmptyDict,
    _ops.BuildEmptySet,
    _ops.MakeBoundMethod,
    _ops.MakeFunction,
))

# Ops whose REF definition is guaranteed non-null.
_NON_NULL_DEF_SET: frozenset[type[Op]] = frozenset((
    _ops.AllocInstance,
    _ops.BoxBool,
    _ops.BoxFloat,
    _ops.BoxInt,
    _ops.BuildDict,
    _ops.BuildEmptyDict,
    _ops.BuildEmptySet,
    _ops.BuildList,
    _ops.BuildTuple,
    _ops.Call,
    _ops.CallBound,
    _ops.CallBuiltin,
    _ops.CallC,
    _ops.CallEx,
    _ops.CallKnown,
    _ops.CallLruCache,
    _ops.CallMapCtor,
    _ops.CallRecord,
    _ops.Chr,
    _ops.Const,
    _ops.DictGet,
    _ops.DictItem,
    _ops.DictIterVal,
    _ops.DictPop,
    _ops.GetIter,
    _ops.IntArithObj,
    _ops.IntToStr,
    _ops.Item,
    _ops.IterItem,
    _ops.ListRepeat,
    _ops.LoadField,
    _ops.ObjectGetAttr,
    _ops.GetAttrDefault,
    _ops.LoadGetSet,
    _ops.LoadTupleItem,
    _ops.MakeBoundMethod,
    _ops.MakeFunction,
    _ops.ReadGlobal,
    _ops.Resumed,
    _ops.SetBinop,
    _ops.SetIorSub,
    _ops.StrConcat,
    _ops.StrRepeat,
    _ops.StrSlice,
    _ops.StructPack,
    _ops.ByteArrayNew,
    _ops.ByteArraySlice,
    _ops.BytesNew,
    _ops.ListToTuple,
    _ops.TupleConcat,
    _ops.TupleItem,
    _ops.TupleSlice,
    _ops.TupleSplice,
    _ops.TypeOf,
    _ops.UnpackItem,
    _ops.VirtualDictIter,
    _ops.VirtualSetIter,
    _ops.VirtualEnumIter,
    _ops.VirtualRangeIter,
    _ops.VirtualDict,
    _ops.VirtualList,
    _ops.VirtualRecord,
    _ops.VirtualSeqIter,
    _ops.VirtualTupleIter,
    _ops.VirtualZipIter,
    _ops.WeakrefGet,
    _ops.WeakrefNew,
    _ops.ZipVal,
))

# Ops whose execution already dereferences args[0] (proving args[0] non-null on dominated paths).
_PROVES_NON_NULL_ARG0_SET: frozenset[type[Op]] = frozenset((
    _ops.GuardType,
    _ops.GuardVersionSet,
    _ops.GuardCFunction,
    _ops.GuardFieldIs,
    _ops.GuardListOrTuple,
    _ops.GuardNonNull,
    _ops.ObjectLock,
    _ops.IntArithObj,
    _ops.ListRepeat,
    _ops.StrRepeat,
    _ops.ByteArrayItem,
    _ops.StoreByteArrayItem,
    _ops.ByteArraySlice,
    _ops.StructPackInto,
    _ops.StructCheckOffset,
    _ops.StructUnpackBytes,
    _ops.StructUnpackByteArray,
    _ops.ListToTuple,
    _ops.TupleSlice,
    _ops.TupleConcat,
    _ops.TupleSplice,
    _ops.LoadField,
    _ops.ObjectGetAttr,
    _ops.GetAttrDefault,
    _ops.LoadMember,
    _ops.LoadTupleItem,
    _ops.StoreMember,
    _ops.SetAdd,
    _ops.SetAndLen,
    _ops.SetBinop,
    _ops.SetCompare,
    _ops.SetDiscard,
    _ops.SetIorSub,
    _ops.SetIsDisjoint,
    _ops.TupleItem,
    _ops.TypeOf,
    _ops.Item,
    _ops.DictItem,
    _ops.DictGet,
    _ops.DictPop,
    _ops.GetIter,
    _ops.VirtualSeqIter,
    _ops.VirtualEnumIter,
    _ops.VirtualDictIter,
    _ops.VirtualSetIter,
    _ops.VirtualZipIter,
))

# Ops that only borrow REF operands (never steal, store into heap/locals, or retain beyond the op).
_BORROW_ONLY_SET: frozenset[type[Op]] = frozenset((
    _ops.ArrayBuf,
    _ops.ObjectLock,
    _ops.ArrayLen,
    _ops.ArrayDoubleItem,
    _ops.ArrayIntItem,
    _ops.StoreArrayDouble,
    _ops.StoreArrayInt,
    _ops.ArrayAppendInt,
    _ops.ArrayPopInt,
    _ops.BoolOf,
    _ops.ByteArrayExtend,
    _ops.ByteArrayExtendZero,
    _ops.ByteArrayItem,
    _ops.ByteArraySlice,
    _ops.StoreByteArrayItem,
    _ops.StrRepeat,
    _ops.ListToTuple,
    _ops.TupleSlice,
    _ops.TupleConcat,
    _ops.TupleSplice,
    _ops.BytesConcat,
    _ops.BytesEqual,
    _ops.BytesItem,
    _ops.BytesSlice,
    _ops.BytesSliceToInt,
    _ops.BytesToInt,
    _ops.StructPack,
    _ops.StructPackInto,
    _ops.StructCheckOffset,
    _ops.StructUnpackBytes,
    _ops.StructUnpackByteArray,
    _ops.Contains,
    _ops.ContainsDictInt,
    _ops.ContainsListInt,
    _ops.ContainsSetInt,
    _ops.DictGet,
    _ops.DictItem,
    _ops.GuardClassVersion,
    _ops.GuardCFunction,
    _ops.GuardFieldIs,
    _ops.GuardIs,
    _ops.GuardListOrTuple,
    _ops.GuardNoDict,
    _ops.GuardNonNull,
    _ops.GuardTupleLen,
    _ops.GuardType,
    _ops.GuardUnshadowed,
    _ops.GuardVersionSet,
    _ops.IsNone,
    _ops.IsSame,
    _ops.IsTypeVersion,
    _ops.Item,
    _ops.Length,
    _ops.LoadField,
    _ops.LoadMember,
    _ops.LoadTupleItem,
    _ops.StoreMember,
    _ops.StrEqual,
    _ops.StrOrdItem,
    _ops.TupleFloatItem,
    _ops.TupleIntItem,
    _ops.Truth,
    _ops.TupleItem,
    _ops.UnboxFloat,
    _ops.UnboxInt,
    _ops.UnboxIntIndex,
    _ops.UnboxNumber,
))

# Ops that ALWAYS borrow their REF args (never steal, close, or run Python on them).
_BORROWING_ARGS_SET: frozenset[type[Op]] = frozenset((
    _ops.GuardType,
    _ops.GuardUnshadowed,
    _ops.GuardVersionSet,
    _ops.GuardClassVersion,
    _ops.GuardNoDict,
    _ops.GuardNonNull,
    _ops.GuardIs,
    _ops.GuardCFunction,
    _ops.GuardFieldIs,
    _ops.GuardListOrTuple,
    _ops.GuardEmptyDict,
    _ops.GuardTupleLen,
    _ops.IsTypeVersion,
    _ops.UnboxInt,
    _ops.UnboxIntIndex,
    _ops.UnboxFloat,
    _ops.UnboxNumber,
    _ops.BoolOf,
    _ops.IsTrue,
    _ops.IsNone,
    _ops.IsSame,
    _ops.Truth,
    _ops.IntToStr,
    _ops.StrConcat,
    _ops.StrEqual,
    _ops.StrOrdItem,
    _ops.TupleFloatItem,
    _ops.TupleIntItem,
    _ops.BuildIntList,
    _ops.IntListAppend,
    _ops.IntListItem,
    _ops.IntListStore,
    _ops.IntListLen,
    _ops.IntListPop,
    _ops.IntListReduce,
    _ops.IntListCheckLen,
    _ops.StrRepeat,
    _ops.StrSlice,
    _ops.ListToTuple,
    _ops.TupleConcat,
    _ops.TupleSlice,
    _ops.TupleSplice,
    _ops.Ord,
    _ops.ByteArrayExtend,
    _ops.ByteArrayExtendZero,
    _ops.ByteArrayItem,
    _ops.ByteArraySlice,
    _ops.StoreByteArrayItem,
    _ops.BytesConcat,
    _ops.BytesEqual,
    _ops.BytesSlice,
    _ops.BytesSliceToInt,
    _ops.BytesToInt,
    _ops.StructPack,
    _ops.StructPackInto,
    _ops.StructCheckOffset,
    _ops.StructUnpackBytes,
    _ops.StructUnpackByteArray,
    _ops.TupleEqual,
    _ops.Tuple2Eq,
    _ops.TupleCompare,
    _ops.PolyEq,
    _ops.ListSlice,
    _ops.Length,
    _ops.Item,
    _ops.BytesItem,
    _ops.ArrayBuf,
    _ops.ArrayCacheLoad,
    _ops.ArrayCacheSuspend,
    _ops.ArrayLen,
    _ops.ObjectLock,
    _ops.ArrayUnlock,
    _ops.ArrayDoubleItem,
    _ops.StoreArrayDouble,
    _ops.ArrayIntItem,
    _ops.StoreArrayInt,
    _ops.ArrayAppendInt,
    _ops.ArrayPopInt,
    _ops.IntBitop,
    _ops.IntArithObj,
    _ops.IntBitLength,
    _ops.IntBitCount,
    _ops.IntMask,
    _ops.IntCompareObj,
    _ops.IntUnary,
    _ops.SetAdd,
    _ops.SetAndLen,
    _ops.SetCompare,
    _ops.SetDiscard,
    _ops.SetBinop,
    _ops.SetIorSub,
    _ops.SetIsDisjoint,
    _ops.ListRepeat,
    _ops.DictItem,
    _ops.DictGet,
    _ops.DictLookupTuple2,
    _ops.BisectInt,
    _ops.DictPop,
    _ops.Contains,
    _ops.ContainsDictInt,
    _ops.ContainsListInt,
    _ops.ContainsSetInt,
    _ops.LoadField,
    _ops.LoadGetSet,
    _ops.LoadMember,
    _ops.LoadTupleItem,
    _ops.StoreMember,
    _ops.TupleItem,
    _ops.LoadClass,
    _ops.LoadTypeName,
    _ops.TypeOf,
    _ops.WeakrefGet,
    _ops.WeakrefNew,
    _ops.GetIter,
    _ops.UnpackList,
    _ops.ResolveMethod,
    _ops.MakeBoundMethod,
    _ops.MakeFunction,
    _ops.MakeGen1,
    _ops.IsInstanceKnown,
    _ops.IsSubclassKnown,
    _ops.ListExtend,
    _ops.Dup,
))

# Ops that do not invalidate pre-init constructor-rewind cleanliness inside a spliced `__init__`.
_INIT_PURE_SET: frozenset[type[Op]] = frozenset((
    _ops.Const,
    _ops.ConstInt,
    _ops.ConstFloat,
    _ops.ConstBool,
    _ops.Null,
    _ops.BoxBool,
    _ops.BoxInt,
    _ops.BoxFloat,
    _ops.LoadLocal,
    _ops.GuardFunction,
    _ops.GuardCell,
    _ops.GuardGlobal,
    _ops.GuardClassVersion,
    _ops.GuardType,
    _ops.GuardNoDict,
    _ops.GuardNoFrameObject,
    _ops.GuardNonNull,
    _ops.GuardIs,
    _ops.GuardCFunction,
    _ops.GuardFieldIs,
    _ops.UnboxInt,
    _ops.UnboxIntIndex,
    _ops.UnboxFloat,
    _ops.UnboxNumber,
    _ops.BoolOf,
    _ops.BoolNot,
    _ops.BoolToInt,
    _ops.IntBinary,
    _ops.IntCompare,
    _ops.FloatBinary,
    _ops.FloatCompare,
    _ops.IsSame,
    _ops.IsNone,
    _ops.LoadMember,
    _ops.Dup,
    _ops.Close,
))


def _all_ir_op_classes() -> tuple[type[Op], ...]:
    return tuple(
        c for c in _ops.__dict__.values()
        if isinstance(c, type) and issubclass(c, Op) and c is not Op
    )


def _build_traits_map() -> ta.Mapping[type[Op], int]:
    out: dict[type[Op], int] = {}
    for cls in _all_ir_op_classes():
        flags = int(cls.TRAITS)
        if cls not in _CLOBBERING_IR_OPS:
            flags |= int(OpTraits.NON_CLOBBERING)
        if cls in _NEVER_NONE_SET:
            flags |= int(OpTraits.NEVER_NONE)
        if cls in _BOX_UNBOX_BARRIER_SET:
            flags |= int(OpTraits.BOX_UNBOX_BARRIER)
        if cls in _DEAD_PURE_SET:
            flags |= int(OpTraits.DEAD_PURE)
        if cls in _CAN_LEAVE_SET:
            flags |= int(OpTraits.CAN_LEAVE)
        if cls in _VIRTUAL_SET:
            flags |= int(OpTraits.VIRTUAL)
        if cls in _VIRTUAL_LOOP_ITER_SET:
            flags |= int(OpTraits.VIRTUAL_LOOP_ITER)
        if cls in _VIRTUAL_VALUE_SET:
            flags |= int(OpTraits.VIRTUAL_VALUE)
        if cls in _VIRTUAL_COMPOSITE_SET:
            flags |= int(OpTraits.VIRTUAL_COMPOSITE)
        if cls in _VIRTUAL_REF_ITER_SET:
            flags |= int(OpTraits.VIRTUAL_REF_ITER)
        if cls in _ARRAY_ITEM_SET:
            flags |= int(OpTraits.ARRAY_ITEM)
        if cls in _CALL_SET:
            flags |= int(OpTraits.CALL)
        if cls in _NEEDS_STATE_SET:
            flags |= int(OpTraits.NEEDS_STATE)
        if cls in _DEFINITELY_NON_NULL_SET:
            flags |= int(OpTraits.DEFINITELY_NON_NULL)
        if cls in _NON_ESCAPING_USE_SET:
            flags |= int(OpTraits.NON_ESCAPING_USE)
        if cls in _LIST_MUT_SET:
            flags |= int(OpTraits.LIST_MUT)
        if cls in _DICT_MUT_SET:
            flags |= int(OpTraits.DICT_MUT)
        if cls in _SET_MUT_SET:
            flags |= int(OpTraits.SET_MUT)
        if cls in _ARRAY_MUT_SET:
            flags |= int(OpTraits.ARRAY_MUT)
        if cls in _FRESH_OWNED_SET:
            flags |= int(OpTraits.FRESH_OWNED)
        if cls in _FRESH_UNIQUE_ALLOC_SET:
            flags |= int(OpTraits.FRESH_UNIQUE_ALLOC)
        if cls in _NON_NULL_DEF_SET:
            flags |= int(OpTraits.NON_NULL_DEF)
        if cls in _PROVES_NON_NULL_ARG0_SET:
            flags |= int(OpTraits.PROVES_NON_NULL_ARG0)
        if cls in _BORROW_ONLY_SET:
            flags |= int(OpTraits.BORROW_ONLY)
        if cls in _BORROWING_ARGS_SET:
            flags |= int(OpTraits.BORROWING_ARGS)
        if cls in _INIT_PURE_SET:
            flags |= int(OpTraits.INIT_PURE)
        if cls in _HEAP_FREE_SET:
            flags |= int(OpTraits.HEAP_FREE)
        out[cls] = flags
    return frozendict(out)


ALL_IR_OPS: tuple[type[Op], ...] = _all_ir_op_classes()
OP_TRAITS_MAP: ta.Mapping[type[Op], int] = _build_traits_map()


def ops_with_trait(trait: OpTraits) -> frozenset[type[Op]]:
    mask = int(trait)
    return frozenset(cls for cls, flags in OP_TRAITS_MAP.items() if (flags & mask) == mask)


NON_CLOBBERING_IR_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.NON_CLOBBERING)

HEAP_FREE_IR_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.HEAP_FREE)

NEVER_NONE_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.NEVER_NONE)

BOX_UNBOX_BARRIER_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.BOX_UNBOX_BARRIER)

DEAD_PURE_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.DEAD_PURE)

CAN_LEAVE_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.CAN_LEAVE)

VIRTUAL_OP_SET: frozenset[type[Op]] = ops_with_trait(OpTraits.VIRTUAL)

VIRTUAL_LOOP_ITER_SET: frozenset[type[Op]] = ops_with_trait(OpTraits.VIRTUAL_LOOP_ITER)

VIRTUAL_VALUE_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.VIRTUAL_VALUE)

VIRTUAL_COMPOSITE_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.VIRTUAL_COMPOSITE)

VIRTUAL_REF_ITER_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.VIRTUAL_REF_ITER)

VIRTUAL_NON_RANGE_ITER_OPS: frozenset[type[Op]] = VIRTUAL_LOOP_ITER_SET - frozenset((_ops.VirtualRangeIter,))

VIRTUAL_STATIC_VALUE_OPS: frozenset[type[Op]] = frozenset((
    _ops.VirtualTuple,
    _ops.VirtualList,
    _ops.VirtualDict,
    _ops.VirtualEmptyDict,
    _ops.VirtualBoundMethod,
    _ops.VirtualFunc,
    _ops.VirtualRecord,
))

ARRAY_ITEM_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.ARRAY_ITEM)

CALL_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.CALL)

NEEDS_STATE_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.NEEDS_STATE)

NO_RELEASE_REF_OPS: frozenset[type[Op]] = (
    frozenset((_ops.Const, _ops.Null, _ops.BoxBool, _ops.BuildIntList)) |
    (VIRTUAL_VALUE_OPS - frozenset((_ops.VirtualBoundMethod,)))
)

NO_RELEASE_REF_OR_RANGE_OPS: frozenset[type[Op]] = NO_RELEASE_REF_OPS | frozenset((_ops.VirtualRangeIter,))

NO_RELEASE_VALUE_OPS: frozenset[type[Op]] = (
    frozenset((
        _ops.Const,
        _ops.Null,
        _ops.BoxBool,
        _ops.BuildIntList,
    )) |
    VIRTUAL_VALUE_OPS
)

NO_RELEASE_STATIC_OPS: frozenset[type[Op]] = frozenset((
    _ops.Const,
    _ops.Null,
    _ops.BoxBool,
    _ops.BuildIntList,
    _ops.VirtualTuple,
    _ops.VirtualList,
    _ops.VirtualDict,
    _ops.VirtualEmptyDict,
    _ops.VirtualFunc,
    _ops.VirtualRecord,
))

DEFINITELY_NON_NULL_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.DEFINITELY_NON_NULL)

NON_ESCAPING_USE_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.NON_ESCAPING_USE)

LIST_MUT_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.LIST_MUT)

DICT_MUT_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.DICT_MUT)

SET_MUT_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.SET_MUT)

ARRAY_MUT_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.ARRAY_MUT)

FRESH_OWNED_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.FRESH_OWNED)

FRESH_UNIQUE_ALLOC_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.FRESH_UNIQUE_ALLOC)

NON_NULL_DEF_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.NON_NULL_DEF)

PROVES_NON_NULL_ARG0_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.PROVES_NON_NULL_ARG0)

BORROW_ONLY_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.BORROW_ONLY)

BORROWING_ARGS_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.BORROWING_ARGS)

INIT_PURE_OPS: frozenset[type[Op]] = ops_with_trait(OpTraits.INIT_PURE)


def op_traits(cls: type) -> int:
    """Return the bitmask of `OpTraits` for `cls` (falling back to `cls.TRAITS`, or 0 for non-`Op` values)."""

    flags = OP_TRAITS_MAP.get(cls)
    if flags is not None:
        return flags
    return int(getattr(cls, 'TRAITS', 0))


def has_op_trait(op: Op, trait: OpTraits) -> bool:
    return (op_traits(type(op)) & int(trait)) == int(trait)


VirtualValue: ta.TypeAlias = (
    _ops.VirtualTuple |
    _ops.VirtualList |
    _ops.VirtualDict |
    _ops.VirtualEmptyDict |
    _ops.VirtualBoundMethod |
    _ops.VirtualFunc |
    _ops.VirtualRecord
)

VirtualComposite: ta.TypeAlias = (
    _ops.VirtualRecord |
    _ops.VirtualTuple |
    _ops.VirtualList |
    _ops.VirtualDict
)

VirtualRefIter: ta.TypeAlias = (
    _ops.VirtualSeqIter |
    _ops.VirtualEnumIter |
    _ops.VirtualDictIter |
    _ops.VirtualSetIter
)

ArrayItemOp: ta.TypeAlias = (
    _ops.ArrayIntItem |
    _ops.StoreArrayInt |
    _ops.ArrayDoubleItem |
    _ops.StoreArrayDouble
)


def is_virtual_value(v: object) -> ta.TypeIs[VirtualValue]:
    return type(v) in VIRTUAL_VALUE_OPS


def is_virtual_static_value(v: object) -> ta.TypeIs[VirtualValue]:
    return type(v) in VIRTUAL_STATIC_VALUE_OPS


def is_virtual_composite(v: object) -> ta.TypeIs[VirtualComposite]:
    return type(v) in VIRTUAL_COMPOSITE_OPS


def is_virtual_ref_iter(v: object) -> ta.TypeIs[VirtualRefIter]:
    return type(v) in VIRTUAL_REF_ITER_OPS


def is_array_item_op(v: object) -> ta.TypeIs[ArrayItemOp]:
    return type(v) in ARRAY_ITEM_OPS
