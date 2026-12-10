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
import struct
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.graphs import dominators
from ..ir.ops import MEMBER_BYTE_SIZES
from ..ir.ops import AllocInstance
from ..ir.ops import ArrayAppendInt
from ..ir.ops import ArrayPopInt
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildEmptySet
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import ByteArrayExtend
from ..ir.ops import ByteArraySlice
from ..ir.ops import BytesConcat
from ..ir.ops import BytesItem
from ..ir.ops import BytesSlice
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
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictIterVal
from ..ir.ops import DictLookupTuple2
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
from ..ir.ops import GuardType
from ..ir.ops import IntAbs
from ..ir.ops import IntArithObj
from ..ir.ops import IntBinary
from ..ir.ops import IntBitop
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IntToStr
from ..ir.ops import IntUnary
from ..ir.ops import Item
from ..ir.ops import IterItem
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListRepeat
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
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import Resumed
from ..ir.ops import SetAdd
from ..ir.ops import SetBinop
from ..ir.ops import SetDiscard
from ..ir.ops import SetFuncAttr
from ..ir.ops import SetIorSub
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import StoreLocal
from ..ir.ops import StoreMember
from ..ir.ops import StrConcat
from ..ir.ops import StrOrdItem
from ..ir.ops import StrRepeat
from ..ir.ops import StrSlice
from ..ir.ops import SwapLocal
from ..ir.ops import TupleConcat
from ..ir.ops import TupleItem
from ..ir.ops import TupleSlice
from ..ir.ops import TupleSplice
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnpackItem
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTupleIter
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .base import Pass
from .guards import NON_CLOBBERING_TERMS
from .guards import is_non_clobbering


##


_ST_D = struct.Struct('<d')

_IMMUTABLE_LEN_KINDS = frozenset({
    tuple,
    str,
    bytes,
    frozenset,
    frozendict,
    range,
})

# Non-clobbering ops that return a fresh owned REF (guaranteed alive until closed, released, stolen, or stored).
_FRESH_OWNED_OPS = (
    AllocInstance,
    BoxFloat,
    BoxInt,
    BuildEmptyDict,
    BuildEmptySet,
    BuildList,
    BuildTuple,
    ByteArraySlice,
    BytesConcat,
    BytesSlice,
    CallC,
    CallLruCache,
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
    LoadField,
    LoadGetSet,
    LoadStack,
    LoadTupleItem,
    LoadTypeName,
    MakeBoundMethod,
    MakeGen1,
    ReadGlobal,
    Resumed,
    StrConcat,
    StrRepeat,
    StrSlice,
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

# Value -> -1 (permanently alive / owned directly by SSA value) or local_index >= 0 (kept alive by localsplus[idx]).
_AliveMap: ta.TypeAlias = dict[Value, int]
# (obj, offset, is_slot) -> (src_val, guaranteed_non_null, default_id)
_FieldEntry: ta.TypeAlias = tuple[Value, bool, int]
_FieldMap: ta.TypeAlias = dict[tuple[Value, int, bool], _FieldEntry]
_GlobalMap: ta.TypeAlias = dict[tuple[int, int, str], Value]
_TupleItemMap: ta.TypeAlias = dict[tuple[Value, int], Value]
_TypeOfMap: ta.TypeAlias = dict[Value, Value]
_MutLenMap: ta.TypeAlias = dict[Value, Value]
_ScalarFieldMap: ta.TypeAlias = dict[tuple[Value, int, bool], tuple[Rep, Value]]
_DictKeySig: ta.TypeAlias = tuple[ta.Any, ...]
_DictItemMap: ta.TypeAlias = dict[tuple[Value, _DictKeySig], Value]
_DictGetMap: ta.TypeAlias = dict[tuple[Value, _DictKeySig, Value], Value]
_DictContainsMap: ta.TypeAlias = dict[tuple[Value, _DictKeySig], tuple[Value, bool]]
_MemberMap: ta.TypeAlias = dict[tuple[Value, int, str], Value]
_BlockState: ta.TypeAlias = tuple[
    _AliveMap,
    _FieldMap,
    _GlobalMap,
    _TupleItemMap,
    _TypeOfMap,
    _MutLenMap,
    _ScalarFieldMap,
    _DictItemMap,
    _DictGetMap,
    _DictContainsMap,
    _MemberMap,
]


def _dict_key_sig(k: Value, key_type: type | None, *, strict: bool = False) -> _DictKeySig | None:
    k = _strip_dup(k)
    if isinstance(k, ConstInt):
        return ('const', int, k.value)
    if k.rep is Rep.INT:
        return ('val', k)
    if isinstance(k, Const):
        if type(k.obj) in (str, int, bytes, bool):
            return ('const', type(k.obj), k.obj)
        if not strict or type(k.obj) in (type(None), type, sentinel):
            return ('const_id', id(k.obj))
        return None

    if key_type in (str, int, sentinel) or k.type in (str, int, bytes, bool, sentinel):
        return ('val', k)
    return None


def _clear_mutable_dict_maps(ditems: _DictItemMap, dgets: _DictGetMap, dcontains: _DictContainsMap) -> None:
    for dk in [k for k, v in ditems.items() if not (isinstance(v, DictItem) and v.frozen)]:
        del ditems[dk]
    for dgk in [k for k, v in dgets.items() if not (isinstance(v, DictGet) and v.frozen)]:
        del dgets[dgk]
    dcontains.clear()


def _replace_callee_unboxed(cf: CalleeFrame, target: Value, unboxed: Value) -> CalleeFrame:
    return CalleeFrame(
        cf.func,
        cf.instr,
        tuple(unboxed if v is target else v for v in cf.locals),
        tuple(
            StackEntry(unboxed, False, None, False) if e.value is target else e
            for e in cf.stack
        ),
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        _replace_callee_unboxed(cf.parent, target, unboxed) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def _replace_state_unboxed(state: FrameState, target: Value, unboxed: Value) -> FrameState:
    return FrameState(
        state.instr,
        tuple(StackEntry(unboxed, False, None, False) if e.value is target else e for e in state.stack),
        state.pending,
        state.live,
        tuple(v for v in state.drops if v is not target),
        _replace_callee_unboxed(state.callee, target, unboxed) if state.callee is not None else None,
    )


def _state_has_ctor_inst(state: FrameState, v: Value) -> bool:
    cf = state.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent
    return False


def _find_scalar_unbox_kill(
        b: Block,
        idx: int,
        lf: LoadField,
        want_rep: Rep,
        order: list[Block],
) -> tuple[Op, Op, list[Op]] | None:
    """
    If `lf` (`LoadField`) is consumed solely by a matching `UnboxInt`/`UnboxFloat` + `Close`/`Release(quiet)` in the
    same block `b` (with no escaping uses elsewhere in the graph), return `(unbox_op, kill_op, state_ops)` so all
    three ops can be replaced by an already-live unboxed scalar value.
    """

    unbox_cls = UnboxInt if want_rep is Rep.INT else UnboxFloat if want_rep is Rep.FLOAT else None
    if unbox_cls is None:
        return None

    u_op: Op | None = None
    cl_op: Op | None = None
    i_cl = -1
    state_ops: list[Op] = []
    for j in range(idx + 1, len(b.ops)):
        op = b.ops[j]
        if any(a is lf for a in op.args):
            if u_op is None and isinstance(op, unbox_cls) and not getattr(op, 'maybe_null', False):
                u_op = op

            elif (
                    u_op is not None and cl_op is None and (
                        isinstance(op, Close) or
                        (
                            isinstance(op, Release) and not op.observed and len(op.args) == 1 and
                            (op.state is None or not any(sv is lf for sv in op.state.values()))
                        )
                    )
            ):
                cl_op = op
                i_cl = j
                break

            else:
                return None

        if op.state is not None and any(sv is lf for sv in op.state.values()):
            if (
                    isinstance(op, Generic) or (isinstance(op, Release) and op.observed) or
                    _state_has_ctor_inst(op.state, lf) or
                    any(pv is lf for _, pv in op.state.pending) or
                    any(lv is lf for _, lv in op.state.live) or
                    any(e.value is lf and e.local is not None for e in op.state.stack)
            ):
                return None
            state_ops.append(op)

    if u_op is None or cl_op is None:
        return None

    span_ops = set(b.ops[idx:i_cl + 1])
    for ob in order:
        if any(v is lf for phi in ob.phis for v in phi.incoming):
            return None

        for op in ob.ops:
            if op in span_ops:
                continue
            if any(a is lf for a in op.args):
                return None
            if op.state is not None and any(sv is lf for sv in op.state.values()):
                return None

        if ob.term is not None and any(v is lf for v in ob.term.operands()):
            return None

    return u_op, cl_op, state_ops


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

        seen: dict[tuple[ta.Any, ...], Value] = {}
        repl: dict[Value, Value] = {}
        changed = False

        comm_int = frozenset(('add', 'mul', 'and', 'or', 'xor', 'min', 'max'))
        comm_float = frozenset(('add', 'mul'))

        def norm_val(v: Value) -> ta.Any:
            while v in repl:
                v = repl[v]
            if isinstance(v, ConstInt):
                return (ConstInt, v.value)
            if isinstance(v, ConstFloat):
                return (ConstFloat, _ST_D.pack(v.obj))
            if isinstance(v, ConstBool):
                return (ConstBool, v.value)
            return v

        def norm_pair(a: Value, b: Value) -> tuple[ta.Any, ta.Any]:
            ka, kb = norm_val(a), norm_val(b)
            oa = (0, ka[0].__name__, ka[1]) if isinstance(ka, tuple) else (1, '', id(ka))
            ob = (0, kb[0].__name__, kb[1]) if isinstance(kb, tuple) else (1, '', id(kb))
            return (ka, kb) if oa <= ob else (kb, ka)

        stack: list[tuple[Block, list[tuple[ta.Any, ...]] | None]] = [(order[0], None)]
        while stack:
            b, undo = stack.pop()
            if undo is not None:
                for ck in undo:
                    seen.pop(ck, None)
                continue

            added: list[tuple[ta.Any, ...]] = []
            kept: list[Op] = []
            for op in b.ops:
                ckey: tuple[ta.Any, ...] | None = None
                if isinstance(op, Length) and op.kind in _IMMUTABLE_LEN_KINDS:
                    ckey = (Length, _strip_dup(op.args[0]))

                elif isinstance(op, Contains) and op.kind is frozendict:
                    ksig = _dict_key_sig(op.args[0], op.key_type, strict=True)
                    if ksig is not None:
                        ckey = (Contains, frozendict, _strip_dup(op.args[1]), ksig, op.negate)

                elif isinstance(op, (StrOrdItem, BytesItem)):
                    ckey = (type(op), _strip_dup(op.args[0]), norm_val(op.args[1]))

                elif isinstance(op, IntBinary):
                    if op.op in comm_int:
                        ckey = (IntBinary, op.op, *norm_pair(op.args[0], op.args[1]))
                    else:
                        ckey = (IntBinary, op.op, norm_val(op.args[0]), norm_val(op.args[1]))

                elif isinstance(op, FloatBinary):
                    if op.op in comm_float:
                        ckey = (FloatBinary, op.op, *norm_pair(op.args[0], op.args[1]))
                    else:
                        ckey = (FloatBinary, op.op, norm_val(op.args[0]), norm_val(op.args[1]))

                elif isinstance(op, (IntCompare, FloatCompare)):
                    ckey = (type(op), op.cond, norm_val(op.args[0]), norm_val(op.args[1]))

                elif isinstance(op, IntToFloat):
                    ckey = (IntToFloat, op.exact, norm_val(op.args[0]))

                elif isinstance(op, (FloatToInt, FloatNeg, FloatAbs, IntAbs, FloatSqrt)):
                    ckey = (type(op), norm_val(op.args[0]))

                elif isinstance(op, FloatTrig):
                    ckey = (FloatTrig, op.op, norm_val(op.args[0]))

                if ckey is not None:
                    prev = seen.get(ckey)
                    if prev is not None:
                        repl[op] = prev
                        changed = True
                        continue

                    seen[ckey] = op
                    added.append(ckey)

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
                sfields: _ScalarFieldMap = {}
                ditems: _DictItemMap = {}
                dgets: _DictGetMap = {}
                dcontains: _DictContainsMap = {}
                members: _MemberMap = {}
            else:
                pstates = [out_state[p] for p in preds]
                alive = _intersect_dict([s[0] for s in pstates])
                fields = _intersect_dict([s[1] for s in pstates])
                globs = _intersect_dict([s[2] for s in pstates])
                titems = _intersect_dict([s[3] for s in pstates])
                typeofs = _intersect_dict([s[4] for s in pstates])
                mlens = _intersect_dict([s[5] for s in pstates])
                sfields = _intersect_dict([s[6] for s in pstates])
                ditems = _intersect_dict([s[7] for s in pstates])
                dgets = _intersect_dict([s[8] for s in pstates])
                dcontains = _intersect_dict([s[9] for s in pstates])
                members = _intersect_dict([s[10] for s in pstates])

            kept: list[Op] = []
            skip_ops: set[Op] = set()
            for j, op in enumerate(b.ops):
                if op in skip_ops:
                    continue

                # 1. Try forwarding reads
                if isinstance(op, LoadField) and op.landing is None and not op.cold_attr and not op.keys_version:
                    fkey = (_strip_dup(op.args[0]), op.offset, op.valid_offset == 0)
                    if not op.has_default and (sfent := sfields.get(fkey)) is not None:
                        s_rep, s_val = sfent
                        while s_val in repl:
                            s_val = repl[s_val]
                        if (found := _find_scalar_unbox_kill(b, j, op, s_rep, order)) is not None:
                            u_op, cl_op, sops = found
                            for sop in sops:
                                if sop.state is not None:
                                    sop.state = _replace_state_unboxed(sop.state, op, s_val)
                            repl[u_op] = s_val
                            skip_ops.add(u_op)
                            skip_ops.add(cl_op)
                            changed = True
                            continue

                    fent = fields.get(fkey)
                    if fent is not None:
                        src, non_null, def_id = fent
                        if _is_alive(src, alive) and (non_null or (op.has_default and id(op.default) == def_id)):
                            dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[src], type=op.type or src.type)))
                            kept.append(dup)
                            repl[op] = dup
                            alive[dup] = -1
                            changed = True
                            continue

                    alive[op] = -1
                    fields[fkey] = (op, not op.has_default, id(op.default) if op.has_default else 0)
                    kept.append(op)
                    continue

                if isinstance(op, LoadMember):
                    mkey = (_strip_dup(op.args[0]), op.offset, op.kind)
                    msrc = members.get(mkey)
                    if msrc is not None:
                        while msrc in repl:
                            msrc = repl[msrc]
                        repl[op] = msrc
                        changed = True
                        continue

                    members[mkey] = op
                    kept.append(op)
                    continue

                if isinstance(op, ReadGlobal):
                    gkey = (id(op.globals), id(op.builtins), op.global_name)
                    gsrc = globs.get(gkey)
                    if gsrc is not None and _is_alive(gsrc, alive):
                        dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[gsrc], type=op.type or gsrc.type)))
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
                        dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[tsrc], type=op.type or tsrc.type)))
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
                        dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[tsrc], type=type)))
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

                if isinstance(op, DictItem):
                    ksig = _dict_key_sig(op.args[1], op.key_type)
                    if ksig is not None:
                        dkey = (_strip_dup(op.args[0]), ksig)
                        dsrc = ditems.get(dkey)
                        if dsrc is not None and _is_alive(dsrc, alive):
                            dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[dsrc], type=op.type or dsrc.type)))
                            kept.append(dup)
                            repl[op] = dup
                            alive[dup] = -1
                            changed = True
                            continue

                        alive[op] = -1
                        ditems[dkey] = op
                        kept.append(op)
                        continue

                if isinstance(op, DictGet):
                    ksig = _dict_key_sig(op.args[1], op.key_type)
                    if ksig is not None:
                        d_v = _strip_dup(op.args[0])
                        dkey = (d_v, ksig)
                        dsrc = ditems.get(dkey)
                        if dsrc is not None and _is_alive(dsrc, alive):
                            dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[dsrc], type=op.type or dsrc.type)))
                            kept.append(dup)
                            repl[op] = dup
                            alive[dup] = -1
                            changed = True
                            continue

                        dgkey = (d_v, ksig, _strip_dup(op.args[2]))
                        dgsrc = dgets.get(dgkey)
                        if dgsrc is not None and _is_alive(dgsrc, alive):
                            dup = ta.cast(Op, graph.add(graph.arena.alloc(
                                Dup, args=[dgsrc], type=op.type or dgsrc.type,
                            )))
                            kept.append(dup)
                            repl[op] = dup
                            alive[dup] = -1
                            changed = True
                            continue

                        alive[op] = -1
                        dgets[dgkey] = op
                        kept.append(op)
                        continue

                if (
                        (isinstance(op, Contains) and op.kind is dict) or
                        (isinstance(op, ContainsDictInt) and not op.frozen)
                ):
                    ksig = _dict_key_sig(op.args[0], op.key_type if isinstance(op, Contains) else int)
                    if ksig is not None:
                        dkey = (_strip_dup(op.args[1]), ksig)
                        prev_c = dcontains.get(dkey)
                        if prev_c is not None and prev_c[1] == op.negate:
                            repl[op] = prev_c[0]
                            changed = True
                            continue

                        dcontains[dkey] = (op, op.negate)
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
                    sfields.clear()
                    ditems.clear()
                    dgets.clear()
                    dcontains.clear()
                    members.clear()
                    continue

                if isinstance(op, StoreMember):
                    st_lo = op.offset
                    st_hi = st_lo + MEMBER_BYTE_SIZES[op.kind]
                    dead_mkeys = [
                        mk for mk in members
                        if mk[1] < st_hi and st_lo < mk[1] + MEMBER_BYTE_SIZES[mk[2]]
                    ]
                    for mk in dead_mkeys:
                        del members[mk]
                    if op.kind != 'f32':
                        members[(_strip_dup(op.args[0]), st_lo, op.kind)] = op.args[1]
                    continue

                if isinstance(op, StoreField):
                    # Invalidate any cached field at the same byte offset (may alias), then forward stored value.
                    off = op.offset
                    dead_keys = [k for k in fields if k[1] == off]
                    for k in dead_keys:
                        del fields[k]
                    dead_skeys = [k for k in sfields if k[1] == off]
                    for k in dead_skeys:
                        del sfields[k]
                    val = op.args[1]
                    if op.owned:
                        _kill_val(alive, val)
                    fkey_st = (_strip_dup(op.args[0]), off, op.slot)
                    if _is_alive(val, alive):
                        fields[fkey_st] = (val, True, 0)
                    if isinstance(val, BoxInt):
                        sfields[fkey_st] = (Rep.INT, val.args[0])

                    elif isinstance(val, BoxFloat):
                        sfields[fkey_st] = (Rep.FLOAT, val.args[0])

                    if op.rep is Rep.REF:
                        alive[op] = -1

                elif isinstance(op, (UnboxInt, UnboxFloat)) and not getattr(op, 'maybe_null', False):
                    src_u = _strip_dup(op.args[0])
                    if isinstance(src_u, LoadField) and src_u.landing is None and not src_u.has_default:
                        ufkey = (_strip_dup(src_u.args[0]), src_u.offset, src_u.valid_offset == 0)
                        cur_f = fields.get(ufkey)
                        if cur_f is not None and cur_f[0] is src_u and op.rep is not None:
                            sfields[ufkey] = (op.rep, op)

                elif isinstance(op, Close):
                    _kill_val(alive, op.args[0])

                elif isinstance(op, Release):
                    _kill_val(alive, op.args[0])

                elif isinstance(op, (VirtualSeqIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter)):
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
                        ci = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=len(op.args))))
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
                        base_addr = ctor.stores_addr
                        for idx in range(ctor.nfields):
                            e = ctypes.c_int64.from_address(base_addr + idx * 16).value
                            if not (e & 2):
                                arg_idx = ctypes.c_int64.from_address(base_addr + idx * 16 + 8).value
                                if 2 + arg_idx < len(op.args):
                                    a = op.args[2 + arg_idx]
                                    if _is_alive(a, alive):
                                        fields[(op, e >> 2, bool(e & 1))] = (a, True, 0)

                elif isinstance(op, (BuildEmptyDict, BuildEmptySet)):
                    alive[op] = -1
                    ci = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=0)))
                    kept.append(ci)
                    mlens[op] = ci

                elif isinstance(op, ListAppend):
                    if op.owned:
                        _kill_val(alive, op.args[1])
                    mlens.clear()

                elif isinstance(op, SetFuncAttr):
                    if op.owned:
                        _kill_val(alive, op.args[1])

                elif isinstance(op, (ListExtend, ByteArrayExtend, SetAdd, SetDiscard, ArrayAppendInt, ArrayPopInt)):
                    mlens.clear()

                elif isinstance(op, SetBinop):
                    if op.op.startswith('i'):
                        mlens.clear()
                    alive[op] = -1

                elif isinstance(op, SetIorSub):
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
                    globs.clear()
                    _clear_mutable_dict_maps(ditems, dgets, dcontains)
                    ksig_s = _dict_key_sig(op.args[1], op.key_type)
                    if ksig_s is not None and _is_alive(op.args[2], alive):
                        ditems[(_strip_dup(op.args[0]), ksig_s)] = op.args[2]
                    alive[op] = -1

                elif isinstance(op, DictPop):
                    mlens.clear()
                    globs.clear()
                    _clear_mutable_dict_maps(ditems, dgets, dcontains)
                    alive[op] = -1

                elif isinstance(op, CallC):
                    # Pure C calls (e.g. list.pop, StringIO.write) may mutate container lengths/dicts/members.
                    mlens.clear()
                    globs.clear()
                    _clear_mutable_dict_maps(ditems, dgets, dcontains)
                    members.clear()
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
                out_state[b] = (
                    alive, fields, globs, titems, typeofs, mlens, sfields, ditems, dgets, dcontains, members,
                )
            else:
                out_state[b] = ({}, {}, {}, {}, {}, {}, {}, {}, {}, {}, {})

        if repl:
            graph.replace(repl)
        return changed
