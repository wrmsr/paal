"""
Redundant guard and unbox elimination across dominators and side-effect-free regions.

Two sound analyses:
1. Immutable facts (dominator-tree preorder):
   - `GuardIs(v, obj)`: object identity never changes.
   - `UnboxInt(v)` / `UnboxFloat(v)` (non-nullable): an exact int or float never changes type or value.
   Any dominated repeat is eliminated / replaced with the dominating value, even across Python calls and loops.
2. Mutable-world guards (single-pass forward RPO dataflow intersection):
   - `GuardType`, `GuardUnshadowed`, `GuardClassVersion`, `GuardNoDict`, `GuardGlobal`, `GuardFunction`,
     `GuardCell`, `GuardEmptyDict`.
   Valid across blocks only along paths with no clobbering op or terminator (using a strict allowlist of
   non-clobbering pure ops). Eliminates repeated guards exposed by wider inlining and CFG splicing.
"""
import sys
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Return
from ..ir.graphs import dominators
from ..ir.ops import AbcToken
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
from ..ir.ops import BisectInt
from ..ir.ops import BoolBitop
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoolToInt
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
from ..ir.ops import CallC
from ..ir.ops import CallLruCache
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
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictIterVal
from ..ir.ops import DictLookupTuple2
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import EnumIdx
from ..ir.ops import FloatAbs
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import FloatNeg
from ..ir.ops import FloatSqrt
from ..ir.ops import FloatToInt
from ..ir.ops import FloatTrig
from ..ir.ops import GetIter
from ..ir.ops import GuardCell
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardEmptyDict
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
from ..ir.ops import IntAbs
from ..ir.ops import IntArithObj
from ..ir.ops import IntBinary
from ..ir.ops import IntBitCount
from ..ir.ops import IntBitLength
from ..ir.ops import IntBitop
from ..ir.ops import IntCompare
from ..ir.ops import IntCompareObj
from ..ir.ops import IntToFloat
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
from ..ir.ops import ListSliceStep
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
from ..ir.ops import RangeIdx
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import ResolveMethod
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
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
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
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from ..profiling.recording import Record
from .base import Pass


##


# Strict allowlist of ops guaranteed never to run Python or mutate types, dicts, globals, cells, or functions.
_NON_CLOBBERING: frozenset[type[Op]] = frozenset({
    LoadLocal,
    LoadStack,
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    Dup,
    Close,
    StoreLocal,
    SwapLocal,
    MaterializeLocal,
    UnboxInt,
    UnboxIntIndex,
    UnboxFloat,
    UnboxNumber,
    IntToFloat,
    BoxInt,
    BoxFloat,
    BoxBool,
    IntAbs,
    IntBinary,
    IntBitop,
    IntArithObj,
    IntBitLength,
    IntBitCount,
    IntUnary,
    FloatAbs,
    FloatBinary,
    FloatNeg,
    FloatSqrt,
    FloatToInt,
    FloatTrig,
    Ord,
    Chr,
    BoolBitop,
    BoolToInt,
    IntCompare,
    IntCompareObj,
    FloatCompare,
    IsTrue,
    IsNone,
    IsSame,
    IsTypeVersion,
    BoolOf,
    BoolNot,
    IntToStr,
    StrConcat,
    StrEqual,
    StrOrdItem,
    StrRepeat,
    StrSlice,
    TupleConcat,
    TupleSlice,
    TupleSplice,
    ListToTuple,
    ByteArrayExtend,
    ByteArrayItem,
    ByteArraySlice,
    StoreByteArrayItem,
    LoadMember,
    StoreMember,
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
    ListSliceStep,
    ListReversePrefix,
    StoreListSlice,
    TypeOf,
    WeakrefGet,
    WeakrefNew,
    Truth,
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
    DictItem,
    DictGet,
    DictLookupTuple2,
    BisectInt,
    DictPop,
    Contains,
    ContainsDictInt,
    ContainsListInt,
    ContainsSetInt,
    GetIter,
    IterItem,
    BuildTuple,
    BuildList,
    BuildDict,
    BuildEmptyDict,
    BuildEmptySet,
    AllocInstance,
    VirtualTuple,
    VirtualList,
    VirtualDict,
    VirtualEmptyDict,
    VirtualBoundMethod,
    VirtualRecord,
    VirtualSeqIter,
    VirtualTupleIter,
    VirtualEnumIter,
    VirtualDictIter,
    VirtualSetIter,
    VirtualRangeIter,
    EnumIdx,
    DictIterVal,
    RangeIdx,
    GuardListOrTuple,
    AbcToken,
    ResolveMethod,
    ListAppend,
    ListExtend,
    ListRepeat,
    SetAdd,
    SetAndLen,
    SetDiscard,
    SetBinop,
    SetIorSub,
    SetIsDisjoint,
    StoreListInt,
    StoreDictItem,
    GuardTupleLen,
    TupleItem,
    UnpackList,
    UnpackItem,
    CopyFreeVars,
    IsInstanceKnown,
    IsSubclassKnown,
    LoadClass,
    LoadTypeName,
    LoadField,
    LoadGetSet,
    LoadTupleItem,
    MakeBoundMethod,
    MakeGen1,
    SetFuncAttr,
    ReadGlobal,
    GuardType,
    GuardUnshadowed,
    GuardVersionSet,
    GuardClassVersion,
    GuardNoDict,
    GuardIs,
    GuardGlobal,
    GuardFunction,
    GuardCell,
    GuardCFunction,
    GuardFieldIs,
    GuardEmptyDict,
    GuardNoFrameObject,
    GuardNonNull,
    Record,
})

_NON_CLOBBERING_TERMS = (
    Jump,
    Branch,
    Return,
    Leave,
)
NON_CLOBBERING_TERMS = _NON_CLOBBERING_TERMS

_GuardKey: ta.TypeAlias = tuple[ta.Any, ...]


def _strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


def _mutable_guard_key(op: Op) -> _GuardKey | None:
    if isinstance(op, GuardType):
        return ('type', _strip_dup(op.args[0]), id(op.cls), op.version)

    if isinstance(op, GuardVersionSet):
        return (
            'vset',
            _strip_dup(op.args[0]),
            id(op.base),
            op.versions,
            id(op.method_func) if op.kind == 'method' else 0,
        )

    if isinstance(op, GuardUnshadowed):
        return (
            'unshadowed',
            _strip_dup(op.args[0]),
            id(op.cls),
            op.keys_version,
            op.valid_offset,
            op.attr if op.managed_dict else '',
        )

    if isinstance(op, GuardClassVersion):
        return ('clsver', _strip_dup(op.args[0]), op.version)

    if isinstance(op, GuardNoDict):
        return ('nodict', _strip_dup(op.args[0]), op.offset)

    if isinstance(op, GuardGlobal):
        return ('global', id(op.globals), id(op.builtins), op.global_name, id(op.obj))

    if isinstance(op, GuardFunction):
        return (
            'func',
            id(op.func),
            op.version,
            id(op.code),
            id(op.defaults) if op.defaults is not None else 0,
            id(op.kwdefaults) if op.kwdefaults is not None else 0,
            op.own,
        )

    if isinstance(op, GuardCell):
        return ('cell', id(op.cell), id(op.obj))

    if isinstance(op, GuardFieldIs):
        return ('fieldis', _strip_dup(op.args[0]), op.offset, op.valid_offset, id(op.obj))

    if isinstance(op, GuardCFunction):
        return ('cfunc', _strip_dup(op.args[0]), id(op.func))

    if isinstance(op, GuardEmptyDict):
        return ('emptydict', _strip_dup(op.args[0]))

    return None


_DEFINITELY_NON_NULL = (
    Const,
    BoxInt,
    BoxFloat,
    BoxBool,
    Chr,
    BuildList,
    BuildTuple,
    BuildDict,
    BuildEmptyDict,
    BuildEmptySet,
    AllocInstance,
    Item,
    LoadField,
    IntToStr,
    StrConcat,
    StrRepeat,
    BytesConcat,
    BytesSlice,
    StructPack,
    ByteArraySlice,
    ListSlice,
    ListRepeat,
    ListToTuple,
    StrSlice,
    TupleSlice,
    TupleConcat,
    TupleSplice,
    IntBitop,
    IntArithObj,
    IntUnary,
    SetBinop,
    SetIorSub,
    DictItem,
    DictGet,
    GetIter,
)

_NON_ESCAPING_USES = (
    GuardType,
    GuardUnshadowed,
    GuardVersionSet,
    GuardNoDict,
    GuardNonNull,
    GuardIs,
    GuardCFunction,
    GuardFieldIs,
    IsTypeVersion,
    IsSame,
    IsNone,
    TypeOf,
    LoadField,
    LoadMember,
    StoreMember,
    StructPack,
    StructPackInto,
    StructCheckOffset,
    StructUnpackBytes,
    StructUnpackByteArray,
    Close,
)


def is_non_clobbering(op: Op) -> bool:
    if isinstance(op, Release):
        return op.quiet and not op.observed

    if isinstance(op, LoadField) and op.cold_attr:
        return False

    if type(op) in _NON_CLOBBERING:
        return True

    if isinstance(op, (CallC, CallRecord)) and op.pure:
        return True

    if isinstance(op, CallLruCache):
        return True

    return isinstance(op, StoreField) and (op.keeps or op.fresh)


_is_non_clobbering = is_non_clobbering


class EliminateGuards(Pass):
    @property
    def name(self) -> str:
        return 'eliminate-guards'

    def run(self, graph: Graph) -> bool:
        order = graph.reachable()
        changed = self._eliminate_immutable(graph, order)
        if self._eliminate_mutable(graph, order):
            changed = True
        if self._mark_fresh_stores(graph, order):
            changed = True
        return changed

    @staticmethod
    def _eliminate_immutable(graph: Graph, order: list[Block]) -> bool:
        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        seen_is: set[tuple[Value, int]] = set()
        seen_imm_cls: dict[Value, type] = {}
        seen_unbox: dict[tuple[type, Value], Op] = {}
        seen_nonnull: set[Value] = set()
        repl: dict[Value, Value] = {}
        changed = False

        stack: list[
            tuple[
                Block,
                tuple[
                    list[tuple[Value, int]],
                    list[Value],
                    list[tuple[type, Value]],
                    list[Value],
                ] | None,
            ]
        ] = [(order[0], None)]
        while stack:
            b, undo = stack.pop()
            if undo is not None:
                u_is, u_imm, u_unbox, u_nn = undo
                for k in u_is:
                    seen_is.discard(k)
                for arg in u_imm:
                    seen_imm_cls.pop(arg, None)
                for uk in u_unbox:
                    seen_unbox.pop(uk, None)
                for nn_v in u_nn:
                    seen_nonnull.discard(nn_v)
                continue

            added_is: list[tuple[Value, int]] = []
            added_imm: list[Value] = []
            added_unbox: list[tuple[type, Value]] = []
            added_nn: list[Value] = []

            # Infer immutable exact types on REF phis whose incoming values all agree via `.type`, `Const`, or
            # dominating `seen_imm_cls` (e.g. `phicls` returning `Phi(param_t, BoxInt)` where `param_t` was
            # `UnboxInt`-ed in a dominator).
            for phi in b.phis:
                if phi.rep is not Rep.REF or phi.type is not None or not phi.incoming:
                    continue
                inferred_p: type | None = None
                ok_p = True
                for inc in phi.incoming:
                    if inc is phi:
                        continue
                    sv_p = _strip_dup(inc)
                    vt_p: type | None
                    if sv_p.type is not None:
                        vt_p = sv_p.type
                    elif isinstance(sv_p, Const):
                        vt_p = type(sv_p.obj)
                    else:
                        vt_p = seen_imm_cls.get(sv_p)
                    if vt_p not in IMMUTABLE_TYPES:
                        ok_p = False
                        break
                    if inferred_p is None:
                        inferred_p = vt_p
                    elif inferred_p is not vt_p:
                        ok_p = False
                        break
                if ok_p and inferred_p is not None:
                    phi.type = inferred_p
                    if phi not in seen_imm_cls:
                        seen_imm_cls[phi] = inferred_p
                        added_imm.append(phi)
                    changed = True

            kept: list[Op] = []

            for op in b.ops:
                if isinstance(op, GuardNonNull):
                    arg = _strip_dup(op.args[0])
                    if arg in seen_nonnull or isinstance(arg, _DEFINITELY_NON_NULL):
                        changed = True
                        continue

                    seen_nonnull.add(arg)
                    added_nn.append(arg)

                elif isinstance(op, GuardIs):
                    k = (_strip_dup(op.args[0]), id(op.obj))
                    if k in seen_is:
                        changed = True
                        continue

                    seen_is.add(k)
                    added_is.append(k)

                elif isinstance(op, GuardType) and op.cls in IMMUTABLE_TYPES:
                    arg = _strip_dup(op.args[0])
                    if arg.type is op.cls or op.args[0].type is op.cls or seen_imm_cls.get(arg) is op.cls:
                        changed = True
                        continue

                    if arg not in seen_imm_cls:
                        seen_imm_cls[arg] = op.cls
                        added_imm.append(arg)

                elif isinstance(op, IsTypeVersion):
                    arg = _strip_dup(op.args[0])
                    known_cls = arg.type if arg.type in IMMUTABLE_TYPES else seen_imm_cls.get(arg)
                    if known_cls is not None:
                        folded = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=(known_cls is op.cls))))
                        kept.append(folded)
                        repl[op] = folded
                        changed = True
                        continue

                elif isinstance(op, TypeOf):
                    arg = _strip_dup(op.args[0])
                    known_cls = arg.type if arg.type in IMMUTABLE_TYPES else seen_imm_cls.get(arg)
                    if known_cls is not None and getattr(sys, '_is_immortal', lambda _o: False)(known_cls):
                        graph.pins.append(known_cls)
                        folded = ta.cast(Op, graph.add(graph.arena.alloc(Const, obj=known_cls, type=type)))
                        kept.append(folded)
                        repl[op] = folded
                        changed = True
                        continue

                elif isinstance(op, UnboxIntIndex):
                    arg = _strip_dup(op.args[0])
                    if (op.cls is None or op.cls is int) and (prev := seen_unbox.get((UnboxInt, arg))) is not None:
                        repl[op] = prev
                        changed = True
                        continue
                    if op.cls is int and arg not in seen_imm_cls:
                        seen_imm_cls[arg] = int
                        added_imm.append(arg)

                elif isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)):
                    arg = _strip_dup(op.args[0])
                    if isinstance(op, UnboxInt) and arg not in seen_imm_cls:
                        seen_imm_cls[arg] = int
                        added_imm.append(arg)

                    if not getattr(op, 'maybe_null', False):
                        uk = (type(op), arg)
                        prev = seen_unbox.get(uk)
                        if prev is not None:
                            repl[op] = prev
                            changed = True
                            continue

                        seen_unbox[uk] = op
                        added_unbox.append(uk)

                elif isinstance(op, (DictItem, DictGet, DictPop, StoreDictItem, SetAdd, SetDiscard)):
                    if op.key_type is None and op.args[1].rep is Rep.REF:
                        karg = _strip_dup(op.args[1])
                        kt = karg.type if karg.type in (str, int) else seen_imm_cls.get(karg)
                        if kt in (str, int):
                            op.key_type = kt

                elif isinstance(op, Contains) and op.kind in (dict, frozendict, set, frozenset):
                    if op.key_type is None:
                        karg = _strip_dup(op.args[0])
                        kt = karg.type if karg.type in (str, int) else seen_imm_cls.get(karg)
                        if kt in (str, int):
                            op.key_type = kt

                elif isinstance(op, Ord) and op.kind is None:
                    oarg = _strip_dup(op.args[0])
                    ot = oarg.type if oarg.type in (str, bytes) else seen_imm_cls.get(oarg)
                    if ot in (str, bytes):
                        op.kind = ot

                elif isinstance(op, DictLookupTuple2):
                    if op.k0_cls is None:
                        a0 = _strip_dup(op.args[1])
                        t0 = a0.type if a0.type in (str, int, bytes, bool, type(None)) else seen_imm_cls.get(a0)
                        if t0 in (str, int, bytes, bool, type(None)):
                            op.k0_cls = t0
                    if op.k1_cls is None:
                        a1 = _strip_dup(op.args[2])
                        t1 = a1.type if a1.type in (str, int, bytes, bool, type(None)) else seen_imm_cls.get(a1)
                        if t1 in (str, int, bytes, bool, type(None)):
                            op.k1_cls = t1

                elif isinstance(op, CallLruCache) and op.key_cls is None:
                    karg = _strip_dup(op.args[2])
                    kt = karg.type if karg.type in (str, int) else seen_imm_cls.get(karg)
                    if kt in (str, int):
                        op.key_cls = kt

                kept.append(op)

            b.ops = kept
            if added_is or added_imm or added_unbox or added_nn:
                stack.append((b, (added_is, added_imm, added_unbox, added_nn)))
            for child in reversed(children[b]):
                stack.append((child, None))

        if repl:
            graph.replace(repl)
        return changed

    @staticmethod
    def _eliminate_mutable(graph: Graph, order: list[Block]) -> bool:
        in_graph = set(order)
        out_facts: dict[Block, set[_GuardKey]] = {}
        out_vsets: dict[Block, dict[_GuardKey, set[GuardVersionSet]]] = {}
        out_itv_vals: dict[Block, dict[tuple[Value, int, int], Value]] = {}
        out_itv_bools: dict[Block, dict[tuple[Value, int, int], bool]] = {}
        repl: dict[Value, Value] = {}
        changed = False

        def _edge_state(
                pred: Block,
                succ: Block,
        ) -> tuple[
            set[_GuardKey],
            dict[tuple[Value, int, int], Value],
            dict[tuple[Value, int, int], bool],
        ]:
            pf = out_facts[pred]
            piv = out_itv_vals[pred]
            pib = out_itv_bools[pred]
            term = pred.term
            if (
                    isinstance(term, Branch) and
                    term.then is not term.orelse and
                    isinstance(term.cond, IsTypeVersion)
            ):
                itv = term.cond
                ik = (_strip_dup(itv.args[0]), id(itv.cls), itv.version)
                if piv.get(ik) is itv:
                    if succ is term.then:
                        pf = pf | {('type', ik[0], ik[1], ik[2])}
                        pib = {**pib, ik: True}

                    elif succ is term.orelse:
                        pib = {**pib, ik: False}

            return pf, piv, pib

        for b in order:
            preds = [p for p in b.preds if p in in_graph]
            if not preds or any(p not in out_facts for p in preds):
                facts: set[_GuardKey] = set()
                cur_vsets: dict[_GuardKey, set[GuardVersionSet]] = {}
                itv_vals: dict[tuple[Value, int, int], Value] = {}
                itv_bools: dict[tuple[Value, int, int], bool] = {}

            else:
                pf0, piv0, pib0 = _edge_state(preds[0], b)
                facts = set(pf0)
                cur_vsets = {k: set(v) for k, v in out_vsets[preds[0]].items() if k in facts}
                itv_vals = dict(piv0)
                itv_bools = dict(pib0)
                for p in preds[1:]:
                    pf, piv, pib = _edge_state(p, b)
                    facts.intersection_update(pf)
                    if cur_vsets:
                        pv = out_vsets[p]
                        cur_vsets = {
                            k: (v | pv[k])
                            for k, v in cur_vsets.items()
                            if k in facts
                            and k in pv
                        }
                    if itv_vals:
                        itv_vals = {k: v for k, v in itv_vals.items() if piv.get(k) is v}
                    if itv_bools:
                        itv_bools = {k: bv for k, bv in itv_bools.items() if pib.get(k) is bv}

            known_types: dict[Value, tuple[int, int]] = {}
            fresh_unshadowed: dict[Value, tuple[int, frozenset[str]]] = {}
            for fk in facts:
                if fk[0] == 'type':
                    known_types[fk[1]] = (fk[2], fk[3])

                elif fk[0] == 'fresh_unshadowed':
                    fresh_unshadowed[fk[1]] = (fk[2], fk[3])

            kept: list[Op] = []
            for op in b.ops:
                if isinstance(op, GuardUnshadowed):
                    fu = fresh_unshadowed.get(_strip_dup(op.args[0]))
                    if fu is not None and fu[0] == id(op.cls) and op.attr and op.attr not in fu[1]:
                        changed = True
                        continue

                elif isinstance(op, GuardNoDict):
                    if _strip_dup(op.args[0]) in fresh_unshadowed:
                        changed = True
                        continue

                key = _mutable_guard_key(op)
                if key is not None:
                    if key in facts:
                        if isinstance(op, GuardVersionSet):
                            add_c = ((op.attr, op.kind, op.offset, op.member_kind), *op.extra_checks)
                            for prev_vs in cur_vsets.get(key, ()):
                                base_c = (prev_vs.attr, prev_vs.kind, prev_vs.offset, prev_vs.member_kind)
                                merged = list(prev_vs.extra_checks)
                                for ck in add_c:
                                    if ck != base_c and ck not in merged:
                                        merged.append(ck)
                                prev_vs.extra_checks = tuple(merged)
                        changed = True
                        continue

                    facts.add(key)
                    if isinstance(op, GuardVersionSet):
                        cur_vsets[key] = {op}
                    if key[0] == 'type':
                        known_types[key[1]] = (key[2], key[3])
                    kept.append(op)

                elif isinstance(op, IsTypeVersion):
                    arg = _strip_dup(op.args[0])
                    kt = known_types.get(arg)
                    if kt is not None and (kt[0] != id(op.cls) or kt[1] == op.version):
                        folded = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=(kt[0] == id(op.cls)))))
                        kept.append(folded)
                        repl[op] = folded
                        changed = True
                        continue

                    ik = (arg, id(op.cls), op.version)
                    if (kb := itv_bools.get(ik)) is not None:
                        folded = ta.cast(Op, graph.add(graph.arena.alloc(ConstBool, value=kb)))
                        kept.append(folded)
                        repl[op] = folded
                        changed = True
                        continue

                    if (prev_itv := itv_vals.get(ik)) is not None:
                        repl[op] = prev_itv
                        changed = True
                        continue

                    itv_vals[ik] = op
                    kept.append(op)

                else:
                    if not is_non_clobbering(op):
                        facts.clear()
                        cur_vsets.clear()
                        known_types.clear()
                        fresh_unshadowed.clear()
                        itv_vals.clear()
                        itv_bools.clear()

                    elif isinstance(op, StoreField):
                        # A field store at `op.offset` may overwrite a guarded field value (or cell) at that offset.
                        off = op.offset
                        stale = [
                            fk for fk in facts
                            if (fk[0] == 'fieldis' and fk[2] == off) or (op.slot and not op.fresh and fk[0] == 'cell')
                        ]
                        for fk in stale:
                            facts.discard(fk)
                        owner_v = _strip_dup(op.args[0])
                        if owner_v in fresh_unshadowed:
                            old_fu = fresh_unshadowed.pop(owner_v)
                            facts.discard(('fresh_unshadowed', owner_v, old_fu[0], old_fu[1]))
                            if op.attr:
                                new_fields = old_fu[1] | {op.attr}
                                fresh_unshadowed[owner_v] = (old_fu[0], new_fields)
                                facts.add(('fresh_unshadowed', owner_v, old_fu[0], new_fields))

                    if isinstance(op, AllocInstance) and op.version:
                        tk: _GuardKey = ('type', op, id(op.cls), op.version)
                        facts.add(tk)
                        known_types[op] = (id(op.cls), op.version)
                        fuk: _GuardKey = ('fresh_unshadowed', op, id(op.cls), frozenset())
                        facts.add(fuk)
                        fresh_unshadowed[op] = (id(op.cls), frozenset())

                    elif isinstance(op, CallRecord) and op.pure and op.ctor.version:
                        tk = ('type', op, op.ctor.type_addr, op.ctor.version)
                        facts.add(tk)
                        known_types[op] = (op.ctor.type_addr, op.ctor.version)
                        if op.ctor.kind == 'dataclass':
                            fset = frozenset(op.ctor.field_names)
                            fuk = ('fresh_unshadowed', op, op.ctor.type_addr, fset)
                            facts.add(fuk)
                            fresh_unshadowed[op] = (op.ctor.type_addr, fset)

                    kept.append(op)

            b.ops = kept
            if isinstance(b.term, _NON_CLOBBERING_TERMS):
                out_facts[b] = facts
                out_vsets[b] = cur_vsets
                out_itv_vals[b] = itv_vals
                out_itv_bools[b] = itv_bools
            else:
                out_facts[b] = set()
                out_vsets[b] = {}
                out_itv_vals[b] = {}
                out_itv_bools[b] = {}

        if repl:
            graph.replace(repl)
        return changed

    @staticmethod
    def _mark_fresh_stores(graph: Graph, order: list[Block]) -> bool:
        """
        Promote inline-values `StoreField(keeps=True)` on a freshly allocated, unescaped `AllocInstance` whose slot
        has not been written yet to `fresh=True` (lock-free store, no old value, dead `Release(Null)` pruned).
        """

        in_graph = set(order)
        out_fresh: dict[Block, dict[AllocInstance, set[int]]] = {}
        fresh_ops: list[tuple[Block, StoreField]] = []

        for b in order:
            preds = [p for p in b.preds if p in in_graph]
            if not preds or any(p not in out_fresh for p in preds):
                cur: dict[AllocInstance, set[int]] = {}
            else:
                first = out_fresh[preds[0]]
                cur = {}
                for inst, offs in first.items():
                    if all(inst in out_fresh[p] for p in preds[1:]):
                        merged = set(offs)
                        for p in preds[1:]:
                            merged.update(out_fresh[p][inst])
                        cur[inst] = merged

            for op in b.ops:
                if isinstance(op, AllocInstance) and op.version:
                    cur[op] = set()

                elif isinstance(op, StoreField) and op.keeps and not op.fresh:
                    owner, val = op.args[0], op.args[1]
                    if isinstance(val, AllocInstance) and val in cur:
                        cur.pop(val, None)

                    if (
                            isinstance(owner, AllocInstance) and owner in cur and
                            op.version == owner.version and op.offset not in cur[owner]
                    ):
                        cur[owner].add(op.offset)
                        fresh_ops.append((b, op))

                else:
                    if not _is_non_clobbering(op):
                        cur.clear()

                    elif cur:
                        for a in op.args:
                            if isinstance(a, AllocInstance) and a in cur and not isinstance(op, _NON_ESCAPING_USES):
                                cur.pop(a, None)

            out_fresh[b] = cur if isinstance(b.term, _NON_CLOBBERING_TERMS) else {}

        if not fresh_ops:
            return False

        repl: dict[Value, Value] = {}
        by_block: dict[Block, set[StoreField]] = {}
        for b, sf in fresh_ops:
            sf.fresh = True
            sf.rep = None
            by_block.setdefault(b, set()).add(sf)

        for b, sfs in by_block.items():
            new_ops: list[Op] = []
            for op in b.ops:
                new_ops.append(op)
                if isinstance(op, StoreField) and op in sfs:
                    null_v = ta.cast(Op, graph.add(graph.arena.alloc(Null)))
                    new_ops.append(null_v)
                    repl[op] = null_v

            b.ops = new_ops

        graph.replace(repl)

        for b in order:
            pruned: list[Op] = []
            for op in b.ops:
                if isinstance(op, Release):
                    if isinstance(op.args[0], Null):
                        continue
                    if any(isinstance(a, Null) for a in op.args[1:]):
                        op.args = [op.args[0], *(a for a in op.args[1:] if not isinstance(a, Null))]

                elif isinstance(op, Close) and isinstance(op.args[0], Null):
                    continue

                pruned.append(op)

            b.ops = pruned

        # Hoist `GuardCell` (e.g. dataclass `__dataclass_HAS_DEFAULT_FACTORY__` / `__dataclass_dflt_*__` checks)
        # past pure `StoreField(fresh=True)` / container-alloc prefix ops in the same spliced constructor block so
        # `state.callee.done` is still `False` on exit, keeping constructor callers frameless.
        for b in by_block:
            first_i = -1
            entry_state = None
            hoist_indices: list[int] = []
            seen_cells: set[tuple[int, int]] = set()
            drop_indices: set[int] = set()
            for idx, op in enumerate(b.ops):
                if first_i < 0:
                    if (
                        isinstance(op, StoreField) and
                        op.fresh and
                        op.state is not None and
                        op.state.callee is not None and
                        not op.state.callee.done
                    ):
                        first_i = idx
                        entry_state = op.state
                    elif isinstance(op, GuardCell):
                        seen_cells.add((id(op.cell), id(op.obj)))
                    continue

                if isinstance(op, GuardCell):
                    ckey = (id(op.cell), id(op.obj))
                    if ckey in seen_cells:
                        drop_indices.add(idx)
                        continue
                    seen_cells.add(ckey)
                    if (
                        op.state is not None and
                        op.state.callee is not None and
                        entry_state is not None and
                        entry_state.callee is not None and
                        op.state.callee.func is entry_state.callee.func and
                        op.state.callee.parent is entry_state.callee.parent
                    ):
                        hoist_indices.append(idx)
                    continue

                if (
                    (isinstance(op, StoreField) and op.fresh) or
                    (isinstance(op, StoreMember) and op.state is None) or
                    isinstance(op, (
                        BuildList,
                        BuildDict,
                        BuildEmptyDict,
                        BuildEmptySet,
                        Const,
                        ConstInt,
                        ConstBool,
                        Dup,
                        Null,
                    ))
                ):
                    continue
                break

            if entry_state is not None and (hoist_indices or drop_indices):
                moved = set(hoist_indices) | drop_indices
                hoisted_ops: list[Op] = []
                for idx in hoist_indices:
                    gc_op = b.ops[idx]
                    gc_op.state = entry_state
                    hoisted_ops.append(gc_op)
                b.ops = [
                    *b.ops[:first_i],
                    *hoisted_ops,
                    *(op for idx, op in enumerate(b.ops[first_i:], first_i) if idx not in moved),
                ]

        return True
