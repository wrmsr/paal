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
import ctypes as ct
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
from ..ir.ops import BuildDict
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
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntAbs
from ..ir.ops import IntArithObj
from ..ir.ops import IntBinary
from ..ir.ops import IntBitop
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IntToStr
from ..ir.ops import IntUnary
from ..ir.ops import IsNone
from ..ir.ops import IsSame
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
from ..ir.ops import Null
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
from ..ir.ops import StructPack
from ..ir.ops import SwapLocal
from ..ir.ops import TupleConcat
from ..ir.ops import TupleItem
from ..ir.ops import TupleSlice
from ..ir.ops import TupleSplice
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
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
    BuildDict,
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
                isinstance(op, Generic) or
                (isinstance(op, Release) and op.observed) or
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
        changed = self._forward_nonescaping_write_once(graph, order)
        if self._cse_immutable_lengths(graph, order):
            changed = True
        if self._forward_mutable(graph, order):
            changed = True
        return changed

    @staticmethod
    def _forward_nonescaping_write_once(graph: Graph, order: list[Block]) -> bool:
        """
        Dominator-aware write-once field & member forwarding for fresh `AllocInstance` objects before they escape:
        when an `AllocInstance` has a single `StoreField(inst, +off, val)` or `StoreMember(inst, +off, val)` with no
        other writes/deletes to that field/member on `inst`, and along every path from allocation to a dominated
        `LoadField`/`LoadMember` `inst` has neither escaped to external code nor been exposed through `f_locals`
        without an intervening `GuardNoFrameObject`, forward `LoadField -> Dup(val)` (sound since `inst` itself holds
        a live strong reference to `val` at the load) and `LoadMember -> val`.
        """

        allocs: list[tuple[Block, int, AllocInstance]] = []
        loaded_locals: set[int] = set()
        swap_locals: dict[int, list[SwapLocal]] = {}
        arg_uses: dict[Value, list[tuple[Block, int, Op]]] = {}
        phi_used: set[Value] = set()
        term_used: set[Value] = set()
        killed_vals: set[Value] = set()
        written_locals: set[int] = set()
        local_write_cnt: dict[int, int] = {}
        val_store_locals: dict[Value, set[int]] = {}
        has_local_mut_gen = False

        for b in order:
            for phi in b.phis:
                for iv in phi.incoming:
                    phi_used.add(iv)

            for j, op in enumerate(b.ops):
                if isinstance(op, AllocInstance):
                    allocs.append((b, j, op))

                elif isinstance(op, LoadLocal):
                    loaded_locals.add(op.index)

                elif isinstance(op, SwapLocal):
                    swap_locals.setdefault(op.index, []).append(op)
                    written_locals.add(op.index)
                    local_write_cnt[op.index] = local_write_cnt.get(op.index, 0) + 1
                    val_store_locals.setdefault(op.args[0], set()).add(op.index)

                elif isinstance(op, StoreLocal):
                    written_locals.add(op.index)
                    local_write_cnt[op.index] = local_write_cnt.get(op.index, 0) + 1
                    val_store_locals.setdefault(op.args[0], set()).add(op.index)

                elif isinstance(op, MaterializeLocal):
                    written_locals.add(op.index)
                    local_write_cnt[op.index] = local_write_cnt.get(op.index, 0) + 1

                elif (
                    isinstance(op, Generic) and
                    op.instr.opinfo.name in (
                        'DELETE_FAST',
                        'STORE_FAST',
                        'STORE_FAST_MAYBE_NULL',
                        'STORE_FAST_STORE_FAST',
                        'LOAD_FAST_AND_CLEAR',
                    )
                ):
                    has_local_mut_gen = True

                # Track every SSA ref whose owned lifetime ends anywhere in the graph so we never emit
                # `Dup(iv)` after `iv` was closed, released, or stolen.
                if isinstance(op, Close) and op.args:
                    killed_vals.add(op.args[0])

                elif isinstance(op, Release):
                    for a in op.args:
                        killed_vals.add(a)

                elif isinstance(op, (StoreField, ListAppend, SetFuncAttr)) and op.owned and len(op.args) >= 2:
                    killed_vals.add(op.args[1])

                elif isinstance(op, (StoreListInt, StoreDictItem)) and op.owned and len(op.args) >= 3:
                    killed_vals.add(op.args[2])

                elif isinstance(op, (BuildTuple, BuildList, BuildDict)):
                    for a, is_own in zip(op.args, op.owned):
                        if is_own:
                            killed_vals.add(a)

                elif isinstance(op, (VirtualSeqIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter)) and op.args:
                    killed_vals.add(op.args[0])

                elif isinstance(op, VirtualTupleIter):
                    for a in op.args:
                        killed_vals.add(a)

                for a in op.args:
                    arg_uses.setdefault(a, []).append((b, j, op))

            if b.term is not None:
                for tv in b.term.operands():
                    term_used.add(tv)

        if not allocs:
            return False

        idom = dominators(order)
        index = {b: i for i, b in enumerate(order)}

        def _dom(a: Block, b: Block) -> bool:
            cur: Block | None = b
            while cur is not None:
                if cur is a:
                    return True
                cur = idom.get(cur)
            return False

        # Safe non-escaping read/guard/local/release ops for an `AllocInstance` alias.
        safe_read_ops = (
            LoadField,
            LoadMember,
            GuardType,
            GuardUnshadowed,
            GuardIs,
            IsNone,
            IsSame,
            TypeOf,
            Close,
            Release,
            Dup,
        )

        # Map each candidate `(b_use, lf/lm)` -> replacement `('field', src) | ('member', src)`.
        field_fwd: dict[LoadField, Value] = {}
        member_fwd: dict[LoadMember, Value] = {}

        for b_alloc, j_alloc, inst in allocs:
            # Collect transitive `Dup(inst)` aliases.
            aliases: set[Value] = {inst}
            work: list[Value] = [inst]
            while work:
                cur_v = work.pop()
                for _, _, uop in arg_uses.get(cur_v, ()):
                    if isinstance(uop, Dup) and uop not in aliases:
                        aliases.add(uop)
                        work.append(uop)

            # Classify every op using any alias of `inst`.
            field_writes: dict[tuple[int, bool], list[tuple[Block, int, StoreField]]] = {}
            member_writes: dict[tuple[int, str], list[tuple[Block, int, StoreMember]]] = {}
            field_reads: list[tuple[Block, int, LoadField]] = []
            member_reads: list[tuple[Block, int, LoadMember]] = []
            escape_ops: set[Op] = set()
            local_store_ops: set[Op] = set()
            stored_locals: set[int] = set()
            cant_local = False

            if any(a in phi_used or a in term_used for a in aliases):
                # Alias crosses a phi or terminator (e.g. Return/Yield); treat terminators as escaping if used there,
                # skip phi-merged instances conservatively.
                if any(a in phi_used for a in aliases):
                    continue

            for a in aliases:
                for ub, uj, uop in arg_uses.get(a, ()):
                    if isinstance(uop, StoreField) and uop.args[0] in aliases and uop.args[1] not in aliases:
                        field_writes.setdefault((uop.offset, uop.slot), []).append((ub, uj, uop))

                    elif isinstance(uop, StoreMember) and uop.args[0] in aliases and uop.args[1] not in aliases:
                        member_writes.setdefault((uop.offset, uop.kind), []).append((ub, uj, uop))

                    elif isinstance(uop, LoadField) and uop.args[0] in aliases:
                        if (
                            uop.valid_offset == 0 and
                            uop.landing is None and
                            not uop.cold_attr and
                            not uop.keys_version and
                            not uop.has_default
                        ):
                            field_reads.append((ub, uj, uop))

                    elif isinstance(uop, LoadMember) and uop.args[0] in aliases:
                        member_reads.append((ub, uj, uop))

                    elif isinstance(uop, (StoreLocal, SwapLocal)) and uop.args[0] in aliases:
                        local_store_ops.add(uop)
                        stored_locals.add(uop.index)
                        if uop.index in loaded_locals:
                            cant_local = True

                    elif isinstance(uop, safe_read_ops):
                        pass

                    else:
                        escape_ops.add(uop)

            if not field_reads and not member_reads:
                continue

            # If any SwapLocal on a local holding `inst` exposes the old value to non-Close/Release ops, mark escaped.
            if stored_locals and not cant_local:
                for li in stored_locals:
                    for sw in swap_locals.get(li, ()):
                        if sw in phi_used or sw in term_used:
                            cant_local = True
                            break
                        for _, _, suop in arg_uses.get(sw, ()):
                            if not isinstance(suop, (Close, Release)):
                                cant_local = True
                                break
                        if cant_local:
                            break
                    if cant_local:
                        break
            if cant_local:
                escape_ops.update(local_store_ops)
                local_store_ops.clear()

            # Single-write fields and members.
            single_fields: dict[tuple[int, bool], tuple[Block, int, Value]] = {}
            for fkey, wlist in field_writes.items():
                if len(wlist) != 1:
                    continue
                wb, wj, sf = wlist[0]
                iv = _strip_dup(sf.args[1])
                if isinstance(
                    iv, (Null, VirtualRecord, VirtualTuple, VirtualList, VirtualDict),
                ) or iv.rep is not Rep.REF:
                    continue
                if not _is_always_alive(iv):
                    if iv in killed_vals:
                        continue
                    if isinstance(iv, LoadLocal):
                        if has_local_mut_gen or iv.index in written_locals:
                            continue
                    else:
                        slocs = val_store_locals.get(iv)
                        if not slocs or has_local_mut_gen or any(local_write_cnt.get(li, 0) > 1 for li in slocs):
                            continue
                single_fields[fkey] = (wb, wj, iv)

            single_members: dict[tuple[int, str], tuple[Block, int, Value]] = {}
            for mkey, mwlist in member_writes.items():
                if len(mwlist) != 1 or mkey[1] == 'f32':
                    continue
                wb, wj, sm = mwlist[0]
                # Ensure no other StoreMember overlaps this byte span.
                lo_b = mkey[0]
                hi_b = lo_b + MEMBER_BYTE_SIZES[mkey[1]]
                if any(
                    ok != mkey and
                    ok[0] < hi_b and
                    lo_b < ok[0] + MEMBER_BYTE_SIZES[ok[1]]
                    for ok in member_writes
                ):
                    continue
                single_members[mkey] = (wb, wj, sm.args[1])

            if not single_fields and not single_members:
                continue

            # Filter reads to those dominated by their single write.
            dom_freads = [
                (rb, rj, lf, single_fields[(lf.offset, True)][2])
                for rb, rj, lf in field_reads
                if (lf.offset, True) in single_fields
                and (
                    (
                        single_fields[(lf.offset, True)][0] is rb and
                        single_fields[(lf.offset, True)][1] < rj
                    ) or
                    (
                        single_fields[(lf.offset, True)][0] is not rb and
                        _dom(single_fields[(lf.offset, True)][0], rb)
                    )
                )
            ]
            dom_mreads = [
                (rb, rj, lm, single_members[(lm.offset, lm.kind)][2])
                for rb, rj, lm in member_reads
                if (lm.offset, lm.kind) in single_members
                and (
                    (
                        single_members[(lm.offset, lm.kind)][0] is rb and
                        single_members[(lm.offset, lm.kind)][1] < rj
                    )
                    or (
                        single_members[(lm.offset, lm.kind)][0] is not rb and
                        _dom(single_members[(lm.offset, lm.kind)][0], rb)
                    )
                )
            ]
            if not dom_freads and not dom_mreads:
                continue

            # Forward 3-bit dataflow over blocks dominated by `b_alloc`:
            #   bit 0: `escaped` (an escaping op executed since `b_alloc[j_alloc]`)
            #   bit 1: `in_local` (`inst` has been stored into a frame local)
            #   bit 2: `frame_dirty` (clobber ran while `in_local` without an intervening `GuardNoFrameObject`)
            dom_blocks = [b for b in order if _dom(b_alloc, b)]
            dom_set = set(dom_blocks)
            out_bits: dict[Block, int] = {b: 0 for b in dom_blocks}
            in_bits: dict[Block, int] = {b: 0 for b in dom_blocks}
            landing_bits: dict[Block, int] = {}

            def _step_op(bits: int, op: Op) -> int:
                if op is inst:
                    return 0
                if op in escape_ops:
                    bits |= 1
                if op in local_store_ops:
                    bits |= 2
                if isinstance(op, GuardNoFrameObject):
                    bits &= ~4
                elif (
                    (bits & 2) and
                    not is_non_clobbering(op) and
                    not (isinstance(op, Release) and op.quiet and not op.observed)
                ):
                    bits |= 4
                return bits

            fp_changed = True
            while fp_changed:
                fp_changed = False
                for b in dom_blocks:
                    if b is b_alloc:
                        ib = 0
                    else:
                        ib = landing_bits.get(b, 0)
                        for p in b.preds:
                            if p in dom_set:
                                ib |= out_bits[p]
                    in_bits[b] = ib
                    cur = ib
                    start_j = j_alloc + 1 if b is b_alloc else 0
                    for j in range(start_j, len(b.ops)):
                        op_j = b.ops[j]
                        cur = _step_op(cur, op_j)
                        land = getattr(op_j, 'landing', None)
                        if land is not None and land.entry in dom_set:
                            le = land.entry
                            prev_lb = landing_bits.get(le, 0)
                            if (prev_lb | cur) != prev_lb:
                                landing_bits[le] = prev_lb | cur
                                fp_changed = True
                    if not isinstance(b.term, NON_CLOBBERING_TERMS) and (cur & 2):
                        cur |= 4
                    if cur != out_bits[b]:
                        out_bits[b] = cur
                        fp_changed = True

            # Record safe forwards where `(bits & 5) == 0` (neither escaped nor frame_dirty).
            f_by_blk: dict[Block, dict[int, tuple[LoadField, Value]]] = {}
            for rb, rj, lf, iv in dom_freads:
                f_by_blk.setdefault(rb, {})[rj] = (lf, iv)
            m_by_blk: dict[Block, dict[int, tuple[LoadMember, Value]]] = {}
            for rb, rj, lm, mv in dom_mreads:
                m_by_blk.setdefault(rb, {})[rj] = (lm, mv)

            for rb in sorted(set(f_by_blk) | set(m_by_blk), key=lambda blk: index[blk]):
                cur = 0 if rb is b_alloc else in_bits[rb]
                start_j = j_alloc + 1 if rb is b_alloc else 0
                fb = f_by_blk.get(rb)
                mb = m_by_blk.get(rb)
                for j in range(start_j, len(rb.ops)):
                    if (cur & 5) == 0:
                        if fb is not None and j in fb:
                            lf_r, iv_r = fb[j]
                            if lf_r not in field_fwd:
                                field_fwd[lf_r] = iv_r
                        if mb is not None and j in mb:
                            lm_r, mv_r = mb[j]
                            if lm_r not in member_fwd:
                                member_fwd[lm_r] = mv_r
                    cur = _step_op(cur, rb.ops[j])

        if not field_fwd and not member_fwd:
            return False

        repl: dict[Value, Value] = {}
        for b in order:
            if not any(op in field_fwd or op in member_fwd for op in b.ops):
                continue
            kept: list[Op] = []
            for op in b.ops:
                if isinstance(op, LoadField) and (src := field_fwd.get(op)) is not None:
                    while src in repl:
                        src = repl[src]
                    dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[src], type=op.type or src.type)))
                    kept.append(dup)
                    repl[op] = dup
                elif isinstance(op, LoadMember) and (msrc := member_fwd.get(op)) is not None:
                    while msrc in repl:
                        msrc = repl[msrc]
                    repl[op] = msrc
                else:
                    kept.append(op)
            b.ops = kept

        if repl:
            graph.replace(repl)
            return True
        return False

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

        comm_int = frozenset((
            'add',
            'mul',
            'and',
            'or',
            'xor',
            'min',
            'max',
        ))
        comm_float = frozenset((
            'add',
            'mul',
        ))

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
        # Map each non-LoadLocal REF value stored into a single local slot to that slot index (or -2 if multiple).
        val_local: dict[Value, int] = {}
        for ob in order:
            for oop in ob.ops:
                if isinstance(oop, (StoreLocal, SwapLocal)):
                    sv = oop.args[0]
                    prev_li = val_local.get(sv)
                    if prev_li is None:
                        val_local[sv] = oop.index
                    elif prev_li != oop.index:
                        val_local[sv] = -2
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

                if not is_non_clobbering(op) and not (isinstance(op, Release) and op.quiet and not op.observed):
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
                    elif not _is_alive(val, alive):
                        if isinstance(val, LoadLocal):
                            alive[val] = val.index
                        elif isinstance(val, _FRESH_OWNED_OPS):
                            li_v = val_local.get(val, -1)
                            if li_v >= -1:
                                alive[val] = li_v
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
                    for a in op.args:
                        _kill_val(alive, a)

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

                elif isinstance(op, (BuildTuple, BuildList, BuildDict)):
                    for a, is_owned in zip(op.args, op.owned):
                        if is_owned:
                            _kill_val(alive, a)

                    alive[op] = -1
                    if isinstance(op, BuildTuple):
                        for idx, a in enumerate(op.args):
                            if _is_alive(a, alive):
                                titems[(op, idx)] = a
                    elif isinstance(op, BuildList):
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
                            e = ct.c_int64.from_address(base_addr + idx * 16).value
                            if not (e & 2):
                                arg_idx = ct.c_int64.from_address(base_addr + idx * 16 + 8).value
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
                    alive,
                    fields,
                    globs,
                    titems,
                    typeofs,
                    mlens,
                    sfields,
                    ditems,
                    dgets,
                    dcontains,
                    members,
                )
            else:
                out_state[b] = ({}, {}, {}, {}, {}, {}, {}, {}, {}, {}, {})

        if repl:
            graph.replace(repl)
        return changed
