"""Reloadable stack-resident `ArrayCache` hoisting for clobbering loops."""
import array
import typing as ta

from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Graph
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.graphs import Raise
from ...ir.graphs import Return
from ...ir.graphs import Send
from ...ir.graphs import Yield
from ...ir.graphs import dominators
from ...ir.ops import AllocInstance
from ...ir.ops import ArrayBuf
from ...ir.ops import ArrayCacheLoad
from ...ir.ops import ArrayCacheSuspend
from ...ir.ops import ArrayDoubleItem
from ...ir.ops import ArrayIntItem
from ...ir.ops import ArrayLen
from ...ir.ops import ArrayUnlock
from ...ir.ops import BackEdge
from ...ir.ops import CallC
from ...ir.ops import Close
from ...ir.ops import Generic
from ...ir.ops import GetIter
from ...ir.ops import GuardType
from ...ir.ops import ListAppend
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadStack
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import ObjectLock
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import Resumed
from ...ir.ops import SetFuncAttr
from ...ir.ops import StoreArrayDouble
from ...ir.ops import StoreArrayInt
from ...ir.ops import StoreDictItem
from ...ir.ops import StoreField
from ...ir.ops import StoreListInt
from ...ir.ops import StoreLocal
from ...ir.ops import StructPackInto
from ...ir.ops import StructUnpackByteArray
from ...ir.ops import SwapLocal
from ...ir.ops import VirtualRecord
from ...ir.ops import op_landing
from ...ir.optraits import is_array_item_op
from ...ir.states import FrameState
from ...ir.values import Value
from ...lifting.tracking import type_in
from ..guards import is_non_clobbering
from .arraylocks import _COMMON_LOCK_UNSAFE_OPS
from .arraylocks import _is_blocking_lock_op
from .common import ARR
from .common import LOCAL_MUTATING_GENERIC_OPS
from .common import VIRTUAL_ITERS
from .common import dominates
from .common import natural_loops
from .common import split_edge
from .common import strip_dup


##


_MAX_ARRAY_CACHE_SLOTS = 24

_VALID_INT_FMTS = frozenset({
    'i',
    'I',
    'q',
    'B',
    'h',
    'H',
})

_AcacheKey: ta.TypeAlias = tuple[Value, int, type | None, int]
_AcacheFieldCand: ta.TypeAlias = tuple[Block, LoadField, Op, list[Release], list[GuardType], list[Op]]


@dc.dataclass(slots=True)
class _AcachePlan:
    base_slot: int
    slot_of_key: dict[_AcacheKey, int] = dc.field() | dc.field_options(repr_fn='short')
    slot_entry_by_slot: dict[int, tuple[int, Value, type | None, int, int]] = (
        dc.field() | dc.field_options(repr_fn='short')
    )
    cached_field_offs: set[int] = dc.field() | dc.field_options(repr_fn='short')
    direct_cands: dict[_AcacheKey, list[Op]] = dc.field() | dc.field_options(repr_fn='short')
    field_cands: dict[_AcacheKey, list[_AcacheFieldCand]] = dc.field() | dc.field_options(repr_fn='short')
    planned_slot: dict[Op, int] = dc.field() | dc.field_options(repr_fn='short')
    del_ops: set[Op] = dc.field() | dc.field_options(repr_fn='short')
    strip_rel_tail: dict[Op, set[Value]] = dc.field() | dc.field_options(repr_fn='short')
    strip_drop_vals: set[Value] = dc.field() | dc.field_options(repr_fn='short')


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
    ops_out.append(ta.cast(Op, graph.add(ArrayCacheSuspend(lo=lo, count=count))))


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
        _merge_cache_load(ops_out[-1], owners, owner_classes, specs)
        return
    ops_out.append(ta.cast(Op, graph.add(ArrayCacheLoad(
        args=owners,
        owner_classes=tuple(owner_classes),
        specs=tuple(specs),
    ))))


##


class ArrayCacheIndex:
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
                    g_arg = strip_dup(op.args[0])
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
        if op.fmt == 'f' and ARR.sizeof_c_float != 4:
            return None
        return ord(op.fmt)
    if isinstance(op, (ArrayIntItem, StoreArrayInt)):
        if (
                op.fmt in _VALID_INT_FMTS and
                (op.fmt != 'q' or ARR.sizeof_c_long_long == 8) and
                (op.fmt not in ('h', 'H') or ARR.sizeof_c_short == 2)
        ):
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


def _acache_scan_field_cands(
        sorted_body: list[Block],
        idx_info: ArrayCacheIndex,
        owner_invariant: ta.Callable[[Value], bool],
        resolve_owner_cls: ta.Callable[[Value], type | None],
) -> tuple[dict[_AcacheKey, list[_AcacheFieldCand]], set[Op]]:
    field_cands: dict[_AcacheKey, list[_AcacheFieldCand]] = {}
    handled_arr_ops: set[Op] = set()
    val_phi_used = idx_info.val_phi_used
    val_arg_uses = idx_info.val_arg_uses
    val_state_uses = idx_info.val_state_uses
    val_term_uses = idx_info.val_term_uses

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
            own = strip_dup(op.args[0])
            if not owner_invariant(own):
                continue
            ocls = resolve_owner_cls(own)
            if ocls is None or op in val_phi_used:
                continue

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
                        is_array_item_op(uop) and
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

            fkey: _AcacheKey = (own, op.offset, ocls, tc_lf)
            field_cands.setdefault(fkey, []).append((b, op, kill_op, tail_rels, gts, arr_ops_lf))
            handled_arr_ops.update(arr_ops_lf)

    return field_cands, handled_arr_ops


def _acache_plan_loop(
        sorted_body: list[Block],
        body: set[Block],
        pre: Block,
        index: dict[Block, int],
        idom: dict[Block, Block | None],
        idx_info: ArrayCacheIndex,
        *,
        strict_heap: bool = True,
) -> _AcachePlan | None:
    written_locals_in_body = {
        op.index
        for b in body
        for op in b.ops
        if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal))
    }
    has_local_mut_gen = any(
        isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_MUTATING_GENERIC_OPS
        for b in body for op in b.ops
    )
    closed_in_body: set[Value] = {
        op.args[0]
        for b in body
        for op in b.ops
        if isinstance(op, (Close, Release)) and op.args
    }
    where = idx_info.where
    guard_cls_of = idx_info.guard_cls_of
    val_local_store = idx_info.val_local_store
    val_kill_blks = idx_info.val_kill_blks

    def _owner_invariant(own: Value) -> bool:
        w = where.get(own)
        if w is None or w in body or not dominates(idom, w, pre):
            return False
        if isinstance(own, (Null, VirtualRecord)) or own in closed_in_body:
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

    if strict_heap:
        field_cands: dict[_AcacheKey, list[_AcacheFieldCand]] = {}
        handled_arr_ops: set[Op] = set()
    else:
        field_cands, handled_arr_ops = _acache_scan_field_cands(
            sorted_body,
            idx_info,
            _owner_invariant,
            _resolve_owner_cls,
        )

    direct_cands: dict[_AcacheKey, list[Op]] = {}
    for b in sorted_body:
        for op in b.ops:
            if op in handled_arr_ops or not is_array_item_op(op) or op.cache_slot >= 0:
                continue
            if len(op.args) != (2 if isinstance(op, (ArrayIntItem, ArrayDoubleItem)) else 3):
                continue
            tc_d = _acache_arr_op_tc(op)
            if tc_d is None:
                continue
            arr = strip_dup(op.args[0])
            if not _owner_invariant(arr):
                continue
            direct_cands.setdefault((arr, -1, None, tc_d), []).append(op)

    all_keys: list[tuple[int, _AcacheKey]] = []
    for k, flist in field_cands.items():
        all_keys.append((sum(len(aops) for _, _, _, _, _, aops in flist), k))
    for k, dlist in direct_cands.items():
        all_keys.append((len(dlist), k))
    if not all_keys:
        return None

    used_max = max(
        (
            s
            for b in body
            for op in b.ops
            if isinstance(op, ArrayCacheLoad)
            for s, _, _, _ in op.specs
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
    slot_of_key: dict[_AcacheKey, int] = {k: base_slot + i for i, k in enumerate(chosen_keys)}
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

    return _AcachePlan(
        base_slot=base_slot,
        slot_of_key=slot_of_key,
        slot_entry_by_slot=slot_entry_by_slot,
        cached_field_offs=cached_field_offs,
        direct_cands=direct_cands,
        field_cands=field_cands,
        planned_slot=planned_slot,
        del_ops=del_ops,
        strip_rel_tail=strip_rel_tail,
        strip_drop_vals=strip_drop_vals,
    )


_ACACHE_LOCK_UNSAFE_OPS: tuple[type[Op], ...] = tuple(
    cls for cls in _COMMON_LOCK_UNSAFE_OPS if cls not in (ArrayCacheLoad, ArrayCacheSuspend)
)


def _acache_is_clobber(op: Op, del_ops: set[Op], lo_s: int, cached_field_offs: set[int]) -> bool:
    if op in del_ops:
        return False
    if isinstance(op, ArrayCacheSuspend):
        return op.lo < lo_s
    if isinstance(op, (
            ArrayCacheLoad,
            BackEdge,
            ArrayBuf,
            ArrayLen,
            ObjectLock,
            ArrayUnlock,
    )):
        return False
    if isinstance(op, Release):
        return op.observed or not op.quiet
    if isinstance(op, CallC):
        return True
    if isinstance(op, StoreField):
        if op.offset in cached_field_offs or not is_non_clobbering(op):
            return True
        return not op.fresh and not op.slot and not (op.keeps and op.state is not None)
    if isinstance(op, _ACACHE_LOCK_UNSAFE_OPS) or _is_blocking_lock_op(op):
        return True
    if isinstance(op, (StructPackInto, StructUnpackByteArray)):
        return True
    return not is_non_clobbering(op)


def _acache_backward_need(
        sorted_body: list[Block],
        body: set[Block],
        planned_slot: dict[Op, int],
        is_clobber: ta.Callable[[Op], bool],
) -> tuple[dict[Block, set[int]], dict[Block, list[set[int]]]]:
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
                if is_clobber(op):
                    cur_n = set()
                elif (pslot := planned_slot.get(op)) is not None:
                    cur_n.add(pslot)
            if cur_n != need_in[b]:
                need_in[b] = cur_n
                fp_changed = True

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
            if is_clobber(op_j):
                cur_n = set()
            else:
                cur_n = set(cur_n)
                if (pslot := planned_slot.get(op_j)) is not None:
                    cur_n.add(pslot)
            arr_n[j] = cur_n
        need_before_op[b] = arr_n

    return need_in, need_before_op


def _acache_forward_valid(
        header: Block,
        sorted_body: list[Block],
        body: set[Block],
        pre: Block,
        all_slots: set[int],
        pre_slots: set[int],
        need_in: dict[Block, set[int]],
        need_before_op: dict[Block, list[set[int]]],
        planned_slot: dict[Op, int],
        is_clobber: ta.Callable[[Op], bool],
) -> tuple[dict[Block, set[int]], dict[Block, bool], dict[Block, set[int]], dict[Block, bool]]:
    landing_in_body: set[Block] = set()
    for b in sorted_body:
        for op in b.ops:
            land = getattr(op, 'landing', None)
            if land is not None and land.entry in body and is_clobber(op):
                landing_in_body.add(land.entry)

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
                if is_clobber(op):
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

    return in_valid, in_may_hold, out_valid, out_may_hold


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
        plan: _AcachePlan,
) -> bool:
    n_chosen = len(plan.slot_of_key)
    lo_s = plan.base_slot
    hi_s = lo_s + n_chosen
    all_slots = set(range(lo_s, hi_s))
    planned_slot = plan.planned_slot
    slot_entry_by_slot = plan.slot_entry_by_slot

    def _is_clobber(op: Op) -> bool:
        return _acache_is_clobber(op, plan.del_ops, lo_s, plan.cached_field_offs)

    def _register_edge_blk(src: Block, dst: Block, edge: Block) -> None:
        index[edge] = index[src]
        idom[edge] = src
        order.append(edge)
        for b_o in loops.values():
            if src in b_o and dst in b_o:
                b_o.add(edge)

    need_in, need_before_op = _acache_backward_need(sorted_body, body, planned_slot, _is_clobber)
    pre_slots = set(need_in[header])
    in_valid, in_may_hold, out_valid, out_may_hold = _acache_forward_valid(
        header,
        sorted_body,
        body,
        pre,
        all_slots,
        pre_slots,
        need_in,
        need_before_op,
        planned_slot,
        _is_clobber,
    )

    # Profitability gate: require at least one hot valid back-edge and bounded in-body reload work.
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

    for _, _, ocls, _ in plan.slot_of_key:
        if ocls is not None and ocls not in graph.pins:
            graph.pins.append(ocls)

    for k, slot in plan.slot_of_key.items():
        own, off, ocls, _ = k
        if off >= 0:
            for _, _, _, _, _, arr_ops_lf in plan.field_cands.get(k, ()):
                for aop in arr_ops_lf:
                    aop.args[0] = own
                    ta.cast(ta.Any, aop).cache_slot = slot
                    ta.cast(ta.Any, aop).field_off = off
                    ta.cast(ta.Any, aop).owner_cls = ocls
        else:
            for aop in plan.direct_cands.get(k, ()):
                aop.args[0] = own
                ta.cast(ta.Any, aop).cache_slot = slot
                ta.cast(ta.Any, aop).field_off = -1
                ta.cast(ta.Any, aop).owner_cls = None

    if plan.strip_drop_vals:
        sdv = plan.strip_drop_vals
        for ob in order:
            for oop in ob.ops:
                if oop.state is not None and oop.state.drops and any(v in sdv for v in oop.state.drops):
                    st = oop.state
                    oop.state = FrameState(
                        st.instr,
                        st.stack,
                        st.pending,
                        st.live,
                        tuple(v for v in st.drops if v not in sdv),
                        st.callee,
                    )
            if ob.term is not None and isinstance(ob.term, Leave) and ob.term.state is not None:
                tst = ob.term.state
                if tst.drops and any(v in sdv for v in tst.drops):
                    ob.term.state = FrameState(
                        tst.instr,
                        tst.stack,
                        tst.pending,
                        tst.live,
                        tuple(v for v in tst.drops if v not in sdv),
                        tst.callee,
                    )

    for b in body:
        for op in b.ops:
            if isinstance(op, BackEdge):
                op.deopt_on_pending = True

    if pre_slots:
        _append_cache_load(pre.ops, graph, [slot_entry_by_slot[s] for s in sorted(pre_slots)])

    for b in sorted_body:
        cur_v = set(in_valid[b])
        cur_m = in_may_hold[b]
        nb_ops = need_before_op[b]
        new_ops_c: list[Op] = []
        b_mod = False
        for j, op in enumerate(b.ops):
            if op in plan.del_ops:
                b_mod = True
                continue
            if (slfs := plan.strip_rel_tail.get(op)) is not None:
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
                if (
                        cur_m and
                        isinstance(op, StoreField) and
                        not op.fresh and
                        not op.slot and
                        not op.locked
                ):
                    op.trylock_only = True
                new_ops_c.append(op)
        if b_mod:
            b.ops = new_ops_c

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
                edge = split_edge(graph, p, b, 'acache_reload')
                if edge is not None:
                    _append_cache_load(edge.ops, graph, [slot_entry_by_slot[s] for s in missing])
                    _register_edge_blk(p, b, edge)
                    out_valid[edge] = out_valid[p] | set(missing)
                    out_may_hold[edge] = True
                    body.add(edge)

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
                            ta.cast(Op, graph.add(ArrayCacheSuspend(lo=lo_s, count=n_chosen))),
                        )
                else:
                    edge = split_edge(graph, b, succ, 'acache_exit')
                    if edge is not None:
                        edge.ops = [
                            ta.cast(Op, graph.add(ArrayCacheSuspend(lo=lo_s, count=n_chosen))),
                        ]
                        _register_edge_blk(b, succ, edge)

        for bop in b.ops:
            if (land := op_landing(bop)) is not None:
                le = land.entry
                if le not in body and le in index and (b, le) not in seen_exit_edges:
                    seen_exit_edges.add((b, le))
                    ins_p = 0
                    while ins_p < len(le.ops) and isinstance(le.ops[ins_p], (LoadStack, Resumed)):
                        ins_p += 1
                    le.ops.insert(
                        ins_p,
                        ta.cast(Op, graph.add(ArrayCacheSuspend(lo=lo_s, count=n_chosen))),
                    )

    return True


def hoist_clobber_array_caches(graph: Graph, *, strict_heap: bool = True) -> bool:
    """
    Hoist unhoisted `ArrayIntItem`/`StoreArrayInt`/`ArrayDoubleItem`/`StoreArrayDouble` ops inside loops that contain
    clobbering ops (Python calls, generics, leaves, loud releases) into reloadable stack-resident `ArrayCache` slots:
    - Preheader emits one batched `ArrayCacheLoad`.
    - Before any clobber run inside `body`, emit `ArrayCacheSuspend` (zero-call 2-instruction check in ST mode).
    - After a clobber run (only where cached slots are still live in `body`), emit one batched `ArrayCacheLoad`.
    - On loop exits, emit `ArrayCacheSuspend` (skipping pure-`Leave` exits since `_leave` unlocks all).
    - Elides single-block slot `LoadField` + `GuardType(array.array)` + `Close`/`Release` when all uses are rewritten.
    """

    if graph.observed or not ARR.valid or ARR.sizeof_c_int != 4:
        return False

    order = graph.reachable()
    if not any(
            is_array_item_op(op) and op.cache_slot < 0 and len(op.args) in (2, 3)
            for b in order for op in b.ops
    ):
        return False

    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}
    loops = natural_loops(order, idom)
    if not loops:
        return False

    idx_info = ArrayCacheIndex(order)
    changed = False

    for header, body in sorted(loops.items(), key=lambda kv: -len(kv[1])):
        outside = [p for p in header.preds if p in index and p not in body]
        if len(outside) != 1:
            continue
        pre = outside[0]
        if not isinstance(pre.term, Jump) or not all(dominates(idom, header, b) for b in body):
            continue
        if any(isinstance(b.term, (Yield, Send)) for b in body):
            continue
        if isinstance(header.term, ForIter):
            ft_st = header.term.state
            if not (
                    ft_st.callee is None and
                    len(ft_st.stack) >= 2 and
                    (
                        isinstance(ft_st.stack[-2].value, VIRTUAL_ITERS) or
                        (
                            isinstance(it := ft_st.stack[-2].value, GetIter) and
                            type_in(it.kind, (range, list, tuple, str, bytes))
                        )
                    )
            ):
                continue

        if any(
                not isinstance(b.term, (Jump, Branch, ForIter, Leave, Return, Raise)) or
                (isinstance(b.term, Branch) and b.term.then is b.term.orelse)
                for b in body
                for s in b.successors()
                if s not in body
        ):
            continue

        sorted_body = sorted(body, key=lambda blk: index[blk])
        plan = _acache_plan_loop(sorted_body, body, pre, index, idom, idx_info, strict_heap=strict_heap)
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
                plan,
        ):
            changed = True

    return changed
