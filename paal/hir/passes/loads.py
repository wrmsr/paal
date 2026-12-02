"""
Redundant load elimination and store-to-load forwarding across non-clobbering regions.

Two sound analyses (skipped for `graph.observed` so observed frames stay verbatim):
1. Immutable `Length` CSE (dominator-tree preorder): `len(x)` on exact `tuple`, `str`, `bytes`, `frozenset`, or
   `range` never changes, even across Python calls, and returns an unboxed `Rep.INT` (no refcount).
2. Forward RPO intersection across strictly non-clobbering paths (`is_non_clobbering`):
   - `LoadField` / `StoreField -> LoadField` (invalidating only matching field offsets on `StoreField`),
   - `ReadGlobal`, `LoadTupleItem`, `TupleItem`, `TypeOf`, and mutable `Length` (`list`, `dict`, `set`, `bytearray`).
   Any forwarded owned `Rep.REF` is emitted as `Dup(src)` ONLY while `src` is proven still alive in this thread (never
   closed, released, stolen, or overwritten in its local slot), guaranteeing memory safety under free-threading while
   eliminating `valid_offset` checks, `sr_try_new_compare` CAS/helper calls, leave sites, and cold deopt blocks.
"""
import ctypes
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.graphs import dominators
from ..ir.ops import AllocInstance
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import BytesConcat
from ..ir.ops import CallC
from ..ir.ops import CallRecord
from ..ir.ops import Chr
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstInt
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictIterVal
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import GetIter
from ..ir.ops import GuardType
from ..ir.ops import IntArithObj
from ..ir.ops import IntBitop
from ..ir.ops import IntToStr
from ..ir.ops import IntUnary
from ..ir.ops import Item
from ..ir.ops import IterItem
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListRepeat
from ..ir.ops import ListSlice
from ..ir.ops import LoadClass
from ..ir.ops import LoadField
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadLocal
from ..ir.ops import LoadStack
from ..ir.ops import LoadTupleItem
from ..ir.ops import MakeBoundMethod
from ..ir.ops import MakeGen1
from ..ir.ops import MaterializeLocal
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import Resumed
from ..ir.ops import SetAdd
from ..ir.ops import SetBinop
from ..ir.ops import SetDiscard
from ..ir.ops import SetFuncAttr
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import StoreLocal
from ..ir.ops import StrConcat
from ..ir.ops import StrSlice
from ..ir.ops import SwapLocal
from ..ir.ops import TupleItem
from ..ir.ops import TypeOf
from ..ir.ops import UnpackItem
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualTupleIter
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.reps import Rep
from ..ir.values import Value
from .base import Pass
from .guards import NON_CLOBBERING_TERMS
from .guards import is_non_clobbering


##


_IMMUTABLE_LEN_KINDS = frozenset({
    tuple,
    str,
    bytes,
    frozenset,
    range,
})

# Non-clobbering ops that return a fresh owned REF (guaranteed alive until closed, released, stolen, or stored).
_FRESH_OWNED_OPS = (
    AllocInstance,
    BoxFloat,
    BoxInt,
    BuildEmptyDict,
    BuildList,
    BuildTuple,
    BytesConcat,
    CallC,
    CallRecord,
    Chr,
    DictGet,
    DictItem,
    DictIterVal,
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
    LoadField,
    LoadGetSet,
    LoadStack,
    LoadTupleItem,
    MakeBoundMethod,
    MakeGen1,
    ReadGlobal,
    Resumed,
    StrConcat,
    StrSlice,
    SwapLocal,
    TupleItem,
    TypeOf,
    UnpackItem,
    VirtualDictIter,
    VirtualEnumIter,
    VirtualRangeIter,
    VirtualSeqIter,
    VirtualTupleIter,
    WeakrefGet,
    WeakrefNew,
)

# Value -> -1 (permanently alive / owned directly by SSA value) or local_index >= 0 (kept alive by localsplus[idx]).
_AliveMap: ta.TypeAlias = dict[Value, int]
# (obj, offset, is_slot) -> (src_val, guaranteed_non_null, default_id)
_FieldEntry: ta.TypeAlias = tuple[Value, bool, int]
_FieldMap: ta.TypeAlias = dict[tuple[Value, int, bool], _FieldEntry]
_GlobalMap: ta.TypeAlias = dict[tuple[int, int, str], Value]
_TupleItemMap: ta.TypeAlias = dict[tuple[Value, int], Value]
_TypeOfMap: ta.TypeAlias = dict[Value, Value]
_MutLenMap: ta.TypeAlias = dict[Value, Value]
_BlockState: ta.TypeAlias = tuple[_AliveMap, _FieldMap, _GlobalMap, _TupleItemMap, _TypeOfMap, _MutLenMap]


def _strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


def _is_always_alive(v: Value) -> bool:
    return isinstance(v, (Const, BoxBool))


def _is_alive(v: Value, alive: _AliveMap) -> bool:
    return _is_always_alive(v) or v in alive


def _kill_val(alive: _AliveMap, v: Value) -> None:
    alive.pop(v, None)


def _kill_local(alive: _AliveMap, idx: int) -> None:
    dead = [v for v, slot in alive.items() if slot == idx]
    for v in dead:
        del alive[v]


def _intersect_dict[K, V](maps: list[dict[K, V]]) -> dict[K, V]:
    first = maps[0]
    if len(maps) == 1:
        return dict(first)
    rest = maps[1:]
    return {k: v for k, v in first.items() if all(m.get(k) == v for m in rest)}


class ForwardLoads(Pass):
    @property
    def name(self) -> str:
        return 'forward-loads'

    def run(self, graph: Graph) -> bool:
        if graph.observed:
            return False
        order = graph.reachable()
        changed = self._cse_immutable_lengths(graph, order)
        if self._forward_mutable(graph, order):
            changed = True
        return changed

    @staticmethod
    def _cse_immutable_lengths(graph: Graph, order: list[Block]) -> bool:
        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        seen: dict[Value, Value] = {}
        repl: dict[Value, Value] = {}
        changed = False

        stack: list[tuple[Block, list[Value] | None]] = [(order[0], None)]
        while stack:
            b, undo = stack.pop()
            if undo is not None:
                for obj in undo:
                    seen.pop(obj, None)
                continue

            added: list[Value] = []
            kept: list[Op] = []
            for op in b.ops:
                if isinstance(op, Length) and op.kind in _IMMUTABLE_LEN_KINDS:
                    obj = _strip_dup(op.args[0])
                    prev = seen.get(obj)
                    if prev is not None:
                        repl[op] = prev
                        changed = True
                        continue

                    seen[obj] = op
                    added.append(obj)

                kept.append(op)

            b.ops = kept
            if added:
                stack.append((b, added))
            for child in reversed(children[b]):
                stack.append((child, None))

        if repl:
            graph.replace(repl)
        return changed

    @staticmethod
    def _forward_mutable(graph: Graph, order: list[Block]) -> bool:
        in_graph = set(order)
        out_state: dict[Block, _BlockState] = {}
        repl: dict[Value, Value] = {}
        changed = False

        for b in order:
            preds = [p for p in b.preds if p in in_graph]
            if not preds or any(p not in out_state for p in preds):
                alive: _AliveMap = {}
                fields: _FieldMap = {}
                globs: _GlobalMap = {}
                titems: _TupleItemMap = {}
                typeofs: _TypeOfMap = {}
                mlens: _MutLenMap = {}
            else:
                pstates = [out_state[p] for p in preds]
                alive = _intersect_dict([s[0] for s in pstates])
                fields = _intersect_dict([s[1] for s in pstates])
                globs = _intersect_dict([s[2] for s in pstates])
                titems = _intersect_dict([s[3] for s in pstates])
                typeofs = _intersect_dict([s[4] for s in pstates])
                mlens = _intersect_dict([s[5] for s in pstates])

            kept: list[Op] = []
            for op in b.ops:
                # 1. Try forwarding reads
                if isinstance(op, LoadField) and op.landing is None and not op.cold_attr and not op.keys_version:
                    fkey = (_strip_dup(op.args[0]), op.offset, op.valid_offset == 0)
                    fent = fields.get(fkey)
                    if fent is not None:
                        src, non_null, def_id = fent
                        if _is_alive(src, alive) and (non_null or (op.has_default and id(op.default) == def_id)):
                            dup = ta.cast(Op, graph.add(Dup(args=[src], type=op.type or src.type)))
                            kept.append(dup)
                            repl[op] = dup
                            alive[dup] = -1
                            changed = True
                            continue

                    alive[op] = -1
                    fields[fkey] = (op, not op.has_default, id(op.default) if op.has_default else 0)
                    kept.append(op)
                    continue

                if isinstance(op, ReadGlobal):
                    gkey = (id(op.globals), id(op.builtins), op.global_name)
                    gsrc = globs.get(gkey)
                    if gsrc is not None and _is_alive(gsrc, alive):
                        dup = ta.cast(Op, graph.add(Dup(args=[gsrc], type=op.type or gsrc.type)))
                        kept.append(dup)
                        repl[op] = dup
                        alive[dup] = -1
                        changed = True
                        continue

                    alive[op] = -1
                    globs[gkey] = op
                    kept.append(op)
                    continue

                if isinstance(op, (LoadTupleItem, TupleItem)):
                    tkey = (_strip_dup(op.args[0]), op.index)
                    tsrc = titems.get(tkey)
                    if tsrc is not None and _is_alive(tsrc, alive):
                        dup = ta.cast(Op, graph.add(Dup(args=[tsrc], type=op.type or tsrc.type)))
                        kept.append(dup)
                        repl[op] = dup
                        alive[dup] = -1
                        changed = True
                        continue

                    alive[op] = -1
                    titems[tkey] = op
                    kept.append(op)
                    continue

                if isinstance(op, TypeOf):
                    obj = _strip_dup(op.args[0])
                    tsrc = typeofs.get(obj)
                    if tsrc is not None and _is_alive(tsrc, alive):
                        dup = ta.cast(Op, graph.add(Dup(args=[tsrc], type=type)))
                        kept.append(dup)
                        repl[op] = dup
                        alive[dup] = -1
                        changed = True
                        continue

                    alive[op] = -1
                    typeofs[obj] = op
                    kept.append(op)
                    continue

                if isinstance(op, Length) and op.kind not in _IMMUTABLE_LEN_KINDS:
                    obj = _strip_dup(op.args[0])
                    lsrc = mlens.get(obj)
                    if lsrc is not None:
                        repl[op] = lsrc
                        changed = True
                        continue

                    mlens[obj] = op
                    kept.append(op)
                    continue

                # 2. Update liveness and mutable maps for all other ops
                kept.append(op)

                if not is_non_clobbering(op):
                    alive.clear()
                    fields.clear()
                    globs.clear()
                    titems.clear()
                    typeofs.clear()
                    mlens.clear()
                    continue

                if isinstance(op, StoreField):
                    # Invalidate any cached field at the same byte offset (may alias), then forward stored value.
                    off = op.offset
                    dead_keys = [k for k in fields if k[1] == off]
                    for k in dead_keys:
                        del fields[k]
                    val = op.args[1]
                    if op.owned:
                        _kill_val(alive, val)
                    if _is_alive(val, alive):
                        fields[(_strip_dup(op.args[0]), off, op.slot)] = (val, True, 0)
                    if op.rep is Rep.REF:
                        alive[op] = -1

                elif isinstance(op, Close):
                    _kill_val(alive, op.args[0])

                elif isinstance(op, Release):
                    _kill_val(alive, op.args[0])

                elif isinstance(op, (VirtualSeqIter, VirtualEnumIter, VirtualDictIter)):
                    _kill_val(alive, op.args[0])

                elif isinstance(op, VirtualTupleIter):
                    for a in op.args:
                        _kill_val(alive, a)

                elif isinstance(op, StoreLocal):
                    _kill_local(alive, op.index)
                    val = op.args[0]
                    if not _is_always_alive(val):
                        alive[val] = op.index

                elif isinstance(op, SwapLocal):
                    _kill_local(alive, op.index)
                    val = op.args[0]
                    if not _is_always_alive(val):
                        alive[val] = op.index
                    alive[op] = -1

                elif isinstance(op, LoadLocal):
                    alive[op] = op.index

                elif isinstance(op, MaterializeLocal):
                    _kill_local(alive, op.index)
                    alive[op] = op.index

                elif isinstance(op, (BuildTuple, BuildList)):
                    for a, is_owned in zip(op.args, op.owned):
                        if is_owned:
                            _kill_val(alive, a)

                    alive[op] = -1
                    if isinstance(op, BuildTuple):
                        for idx, a in enumerate(op.args):
                            if _is_alive(a, alive):
                                titems[(op, idx)] = a
                    else:
                        ci = ta.cast(Op, graph.add(ConstInt(value=len(op.args))))
                        kept.append(ci)
                        mlens[op] = ci

                elif isinstance(op, CallRecord) and op.pure:
                    alive[op] = -1
                    ctor = op.ctor
                    if ctor.kind == 'tuple':
                        for idx in range(ctor.nfields):
                            if 2 + idx < len(op.args):
                                a = op.args[2 + idx]
                                if _is_alive(a, alive):
                                    titems[(op, idx)] = a

                    elif ctor.kind == 'dataclass' and ctor.stores_addr:
                        buf = (ctypes.c_int64 * (2 * ctor.nfields)).from_address(ctor.stores_addr)
                        for idx in range(ctor.nfields):
                            e = int(buf[2 * idx])
                            if not (e & 2):
                                arg_idx = int(buf[2 * idx + 1])
                                if 2 + arg_idx < len(op.args):
                                    a = op.args[2 + arg_idx]
                                    if _is_alive(a, alive):
                                        fields[(op, e >> 2, bool(e & 1))] = (a, True, 0)

                elif isinstance(op, BuildEmptyDict):
                    alive[op] = -1
                    ci = ta.cast(Op, graph.add(ConstInt(value=0)))
                    kept.append(ci)
                    mlens[op] = ci

                elif isinstance(op, ListAppend):
                    if op.owned:
                        _kill_val(alive, op.args[1])
                    mlens.clear()

                elif isinstance(op, SetFuncAttr):
                    if op.owned:
                        _kill_val(alive, op.args[1])

                elif isinstance(op, (ListExtend, SetAdd, SetDiscard)):
                    mlens.clear()

                elif isinstance(op, SetBinop):
                    if op.op.startswith('i'):
                        mlens.clear()
                    alive[op] = -1

                elif isinstance(op, StoreListInt):
                    if op.owned:
                        _kill_val(alive, op.args[2])
                    alive[op] = -1

                elif isinstance(op, StoreDictItem):
                    if op.owned:
                        _kill_val(alive, op.args[2])
                    mlens.clear()
                    alive[op] = -1

                elif isinstance(op, DictPop):
                    mlens.clear()
                    alive[op] = -1

                elif isinstance(op, CallC):
                    # Pure C calls (e.g. list.pop, StringIO.write) may mutate container lengths.
                    mlens.clear()
                    if op.rep is Rep.REF:
                        alive[op] = -1

                elif isinstance(op, GuardType):
                    if op.args[0] not in typeofs:
                        # GuardType pins exact class; leave TypeOf lookup to const-folding/lifter.
                        pass

                elif isinstance(op, _FRESH_OWNED_OPS) and op.rep is Rep.REF:
                    alive[op] = -1

            b.ops = kept
            if isinstance(b.term, NON_CLOBBERING_TERMS):
                out_state[b] = (alive, fields, globs, titems, typeofs, mlens)
            else:
                out_state[b] = ({}, {}, {}, {}, {}, {})

        if repl:
            graph.replace(repl)
        return changed
