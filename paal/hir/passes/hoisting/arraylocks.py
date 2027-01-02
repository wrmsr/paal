"""Conditional array/length field matching and loop-scoped `ArrayBuf`/`ArrayUnlock` locking."""
import array
import typing as ta

from ...ir.graphs import Block
from ...ir.graphs import ForIter
from ...ir.graphs import Graph
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.graphs import Return
from ...ir.graphs import dominators
from ...ir.ops import AbcToken
from ...ir.ops import ArrayBuf
from ...ir.ops import ArrayCacheLoad
from ...ir.ops import ArrayCacheSuspend
from ...ir.ops import ArrayDoubleItem
from ...ir.ops import ArrayIntItem
from ...ir.ops import ArrayLen
from ...ir.ops import ArrayUnlock
from ...ir.ops import BackEdge
from ...ir.ops import BisectInt
from ...ir.ops import BuildDict
from ...ir.ops import ByteArrayExtend
from ...ir.ops import ByteArrayExtendZero
from ...ir.ops import ByteArrayItem
from ...ir.ops import ByteArraySlice
from ...ir.ops import CallC
from ...ir.ops import CallRecord
from ...ir.ops import Close
from ...ir.ops import Compare
from ...ir.ops import Contains
from ...ir.ops import ContainsDictInt
from ...ir.ops import ContainsListInt
from ...ir.ops import ContainsSetInt
from ...ir.ops import DeleteField
from ...ir.ops import DictGet
from ...ir.ops import DictItem
from ...ir.ops import DictIterVal
from ...ir.ops import DictPop
from ...ir.ops import Generic
from ...ir.ops import GuardNonNull
from ...ir.ops import GuardType
from ...ir.ops import IsInstanceKnown
from ...ir.ops import IsNone
from ...ir.ops import IsSame
from ...ir.ops import IsSubclassKnown
from ...ir.ops import Item
from ...ir.ops import Length
from ...ir.ops import ListAppend
from ...ir.ops import ListExtend
from ...ir.ops import ListRepeat
from ...ir.ops import ListReversePrefix
from ...ir.ops import ListSlice
from ...ir.ops import ListSliceStep
from ...ir.ops import ListToTuple
from ...ir.ops import LoadField
from ...ir.ops import ObjectLock
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import SetAdd
from ...ir.ops import SetAndLen
from ...ir.ops import SetBinop
from ...ir.ops import SetCompare
from ...ir.ops import SetDiscard
from ...ir.ops import SetIorSub
from ...ir.ops import SetIsDisjoint
from ...ir.ops import StoreArrayDouble
from ...ir.ops import StoreArrayInt
from ...ir.ops import StoreByteArrayItem
from ...ir.ops import StoreDictItem
from ...ir.ops import StoreField
from ...ir.ops import StoreListInt
from ...ir.ops import StoreListSlice
from ...ir.ops import StructPackInto
from ...ir.ops import StructUnpackByteArray
from ...ir.ops import TupleSplice
from ...ir.ops import UnpackList
from ...ir.ops import VirtualRecord
from ...ir.ops import ZipVal
from ...ir.ops import op_landing
from ...ir.values import Value
from ..guards import is_non_clobbering
from .common import ARR
from .common import ARRAY_MUT_OPS_TUPLE
from .common import MAX_ARRAY_LOCK_SLOTS
from .common import dominates
from .common import is_loop_leave_exit
from .common import is_non_clobbering_loop
from .common import is_single_kill
from .common import natural_loops
from .common import state_safe_for_hoisted_ref
from .common import strip_dup


##
# Conditional field-length / field-array use matchers


def find_cond_len_field_uses(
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
                if is_single_kill(op, lf):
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
    elif not dominates(idom, b, kb):
        return None

    drop_ops: list[Op] = []
    drop_leaves: list[Block] = []
    for ob in order:
        if any(v is lf for phi in ob.phis for v in phi.incoming):
            return None
        in_body = ob in body
        leave_exit = (not in_body) and is_loop_leave_exit(ob, body)
        for op in ob.ops:
            if op is lf or op is kill_op:
                continue
            if any(a is lf for a in op.args) and op is not gt_op and op is not len_op:
                return None
            if op.state is not None and any(v is lf for v in op.state.values()):
                if not in_body and not leave_exit:
                    return None
                if op is not gt_op and op is not len_op:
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


def find_cond_array_field_uses(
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
            if is_single_kill(op, lf):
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
                    (not isinstance(op, ArrayIntItem) or ARR.sizeof_c_int == 4)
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
                    (not isinstance(op, StoreArrayInt) or ARR.sizeof_c_int == 4)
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
        leave_exit = (not in_body) and is_loop_leave_exit(ob, body)

        for j, op in enumerate(ob.ops):
            if op is lf or op is kill_op:
                continue
            if any(a is lf for a in op.args):
                if ob is not b or not (idx < j < j_kill):
                    return None
            if op.state is not None and any(v is lf for v in op.state.values()):
                if (
                        (not in_body and not leave_exit) or
                        isinstance(op, Generic) or
                        (isinstance(op, Release) and op.observed) or
                        not state_safe_for_hoisted_ref(op.state, lf)
                ):
                    return None

        if ob.term is not None and any(v is lf for v in ob.term.operands()):
            if not leave_exit or not isinstance(ob.term, Leave):
                return None
            if not state_safe_for_hoisted_ref(ob.term.state, lf):
                return None

    return kill_op, gts, arr_ops


##
# Loop-scoped `ArrayBuf` / `ArrayUnlock` slot locking


_ARRAY_LOCK_UNSAFE_OPS: tuple[type[Op], ...] = (
    ByteArrayExtend,
    ByteArrayExtendZero,
    ByteArraySlice,
    Compare,
    Contains,
    CallC,
    ListExtend,
    *ARRAY_MUT_OPS_TUPLE,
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


_LIST_LOCK_UNSAFE_OPS: tuple[type[Op], ...] = (
    ListAppend,
    ListExtend,
    StoreListSlice,
    ListReversePrefix,
    ListToTuple,
    ListSlice,
    ListSliceStep,
    ListRepeat,
    BisectInt,
    UnpackList,
)

# Any op whose slow/fast path can acquire a blocking `PyMutex_Lock` (critical section / ABC lock) and therefore
# cannot safely execute while a raw loop/block-scoped `ObjectLock` or `ArrayBuf` lock slot holds an object's
# `ob_mutex` (preventing single-thread self-deadlock and multi-thread AB-BA deadlock).
# (`StoreField` is validated explicitly because non-fresh non-slot stores are made lock-held or non-blocking
# `trylock_only`.)
_COMMON_LOCK_UNSAFE_OPS: tuple[type[Op], ...] = (
    DeleteField,
    DictItem,
    DictGet,
    DictPop,
    StoreDictItem,
    DictIterVal,
    ZipVal,
    BuildDict,
    TupleSplice,
    *_LIST_LOCK_UNSAFE_OPS,
    SetAdd,
    SetDiscard,
    SetIorSub,
    SetBinop,
    SetAndLen,
    SetCompare,
    SetIsDisjoint,
    ContainsDictInt,
    ContainsListInt,
    ContainsSetInt,
    AbcToken,
    IsInstanceKnown,
    IsSubclassKnown,
    ArrayCacheLoad,
    ArrayCacheSuspend,
    *_ARRAY_LOCK_UNSAFE_OPS,
)

_OBJECT_LOCK_UNSAFE_OPS: tuple[type[Op], ...] = (
    StoreListInt,
    *_COMMON_LOCK_UNSAFE_OPS,
)


def _is_blocking_lock_op(op: Op) -> bool:
    if isinstance(op, Item) and op.kind is list and op.landing is not None:
        return True
    if isinstance(op, CallRecord) and op.ctor.kind == 'tuple':
        return True
    if isinstance(op, StoreField) and not op.fresh and not (op.keeps and op.state is not None):
        return True
    if isinstance(op, LoadField) and op.cold_attr:
        return True
    return False


def is_object_lock_safe_body(body: set[Block]) -> bool:
    """True when `body` contains zero ops that can execute a blocking `PyMutex_Lock` while `ObjectLock` is held."""

    for b in body:
        for op in b.ops:
            if isinstance(op, _OBJECT_LOCK_UNSAFE_OPS) or _is_blocking_lock_op(op):
                return False
            if isinstance(op, Release) and (op.observed or not op.quiet):
                return False
            if isinstance(op, StructUnpackByteArray) and len(op.args) != 4:
                return False
            if isinstance(op, StructPackInto) and len(op.args) != 4 + len(op.plan.fields):
                return False
            if isinstance(op, ByteArrayItem) and len(op.args) != 4:
                return False
            if isinstance(op, StoreByteArrayItem) and len(op.args) != 5:
                return False
    return True


def enclosing_object_locks(
        pre: Block,
        body: set[Block],
        loops: dict[Block, set[Block]],
        index: dict[Block, int],
) -> dict[Value, bool]:
    """Map `strip_dup(owner) -> check_no_dict` for any `ObjectLock` already held in `pre` or an enclosing preheader."""

    locked: dict[Value, bool] = {}
    for op in pre.ops:
        if isinstance(op, ObjectLock):
            base = strip_dup(op.args[0])
            locked[base] = locked.get(base, False) or op.check_no_dict
    for other_hdr, other_body in loops.items():
        if other_body is body or pre not in other_body:
            continue
        outside = [p for p in other_hdr.preds if p in index and p not in other_body]
        if len(outside) != 1:
            continue
        for op in outside[0].ops:
            if isinstance(op, ObjectLock):
                base = strip_dup(op.args[0])
                locked[base] = locked.get(base, False) or op.check_no_dict
    return locked


def finalize_object_locked_stores(body: set[Block], locked_owners: ta.AbstractSet[Value]) -> None:
    """
    Reconcile all non-fresh `StoreField` ops inside `body` with active loop-scoped `ObjectLock`s:
    - Stores on a locked owner (`strip_dup(args[0]) in locked_owners`) become `locked=True` (skip `ob_mutex`
      acquire/release, avoiding self-deadlock and eliminating per-iteration CAS/release overhead).
    - Non-slot stores on unlocked owners become `trylock_only=True` (disable blocking `dict_store_dispatch`,
      preventing AB-BA deadlock and ensuring runtime aliasing with a locked owner bails out cleanly).
    """

    for b in body:
        for op in b.ops:
            if isinstance(op, StoreField) and not op.fresh:
                if strip_dup(op.args[0]) in locked_owners:
                    op.locked = True
                    op.trylock_only = False
                elif not op.slot and not op.locked:
                    op.trylock_only = True


def _is_array_lock_unsafe_op(op: Op, *, has_list_buf: bool = False) -> bool:
    if isinstance(op, StructUnpackByteArray):
        return len(op.args) != 4

    if isinstance(op, StructPackInto):
        return len(op.args) != 4 + len(op.plan.fields)

    if isinstance(op, ByteArrayItem):
        return len(op.args) != 4

    if isinstance(op, StoreByteArrayItem):
        return len(op.args) != 5

    if has_list_buf and isinstance(op, StoreListInt) and len(op.args) != 5:
        return True

    if isinstance(op, _COMMON_LOCK_UNSAFE_OPS) or _is_blocking_lock_op(op):
        return True

    if has_list_buf and isinstance(op, Release) and (op.observed or op.state is None or op.state.callee is not None):
        return True

    return False


def _collect_uses_by_val(order: list[Block]) -> dict[Value, list[tuple[Block, Op | None]]]:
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
    return uses_by_val


def _op_lock_slot(op: Op) -> int:
    if isinstance(op, ArrayBuf):
        return op.lock_slot
    if isinstance(op, ObjectLock):
        return op.slot
    return -1


def first_free_lock_slot(
        body: set[Block],
        pre: Block,
        loops: dict[Block, set[Block]],
        index: dict[Block, int],
) -> int:
    used_max = max((_op_lock_slot(op) for b in body for op in b.ops), default=-1)
    for op in pre.ops:
        s = _op_lock_slot(op)
        if s > used_max:
            used_max = s
    for other_hdr, other_body in loops.items():
        if other_body is not body and pre in other_body:
            for b in other_body:
                for op in b.ops:
                    s = _op_lock_slot(op)
                    if s > used_max:
                        used_max = s
            for opred in other_hdr.preds:
                if opred in index and opred not in other_body:
                    for op in opred.ops:
                        s = _op_lock_slot(op)
                        if s > used_max:
                            used_max = s
    return used_max + 1


_first_free_lock_slot = first_free_lock_slot


def _can_lock_all_bufs(
        cands: list[ArrayBuf],
        pre: Block,
        body: set[Block],
        uses_by_val: dict[Value, list[tuple[Block, Op | None]]],
) -> bool:
    for op in cands:
        arr = op.args[0]
        # Every use of `abuf` (and its paired `ArrayLen` in `pre`) outside `pre` must stay inside `body`.
        for ub, uop in uses_by_val.get(op, ()):
            if ub is pre and isinstance(uop, ArrayLen):
                for lb, _ in uses_by_val.get(uop, ()):
                    if lb is not pre and lb not in body:
                        return False
            elif ub not in body:
                return False

        # Every use of `arr` inside `body` must be a safe non-locking array/list op (never escaping or calling C).
        is_list_buf = op.typecode == 'list'
        is_ba_buf = op.typecode == 'ba'
        for ub, uop in uses_by_val.get(arr, ()):
            if ub in body and not (
                    isinstance(uop, _SAFE_LOCKED_ARRAY_USERS) or
                    (is_list_buf and isinstance(uop, Item) and uop.kind is list and len(uop.args) == 4) or
                    (is_list_buf and isinstance(uop, StoreListInt) and len(uop.args) == 5) or
                    (is_ba_buf and isinstance(uop, ByteArrayItem) and len(uop.args) == 4) or
                    (is_ba_buf and isinstance(uop, StoreByteArrayItem) and len(uop.args) == 5) or
                    (isinstance(uop, VirtualRecord) and not uop.owned_mask)
            ):
                return False

    return True


def emit_loop_array_unlocks(
        graph: Graph,
        body: set[Block],
        index: dict[Block, int],
        locked: list[tuple[Value, int]],
) -> None:
    exit_targets: list[Block] = []
    seen_exits: set[Block] = set()
    sorted_body = sorted(body, key=lambda blk: index[blk])
    for b in sorted_body:
        for s in b.successors():
            if s not in body and s in index and s not in seen_exits:
                seen_exits.add(s)
                exit_targets.append(s)
        for bop in b.ops:
            if (land := op_landing(bop)) is not None:
                le = land.entry
                if le not in body and le in index and le not in seen_exits:
                    seen_exits.add(le)
                    exit_targets.append(le)

    for tgt in exit_targets:
        if isinstance(tgt.term, Leave) and all(isinstance(o, ArrayUnlock) for o in tgt.ops):
            # `Lowerer._leave` / `FramelessLowerer.emit_resume_exit` unlocks all array slots first.
            continue
        unlocks = [
            ta.cast(Op, graph.add(ArrayUnlock(slot=slot)))
            for _, slot in reversed(locked)
        ]
        tgt.ops[0:0] = unlocks

    locked_bases = {strip_dup(arr) for arr, _ in locked}
    for b in sorted_body:
        if isinstance(b.term, Return):
            ins_at = len(b.ops)
            for idx_op, bop in enumerate(b.ops):
                if isinstance(bop, (Close, Release)) and any(strip_dup(a) in locked_bases for a in bop.args):
                    ins_at = idx_op
                    break
            unlocks = [
                ta.cast(Op, graph.add(ArrayUnlock(slot=slot)))
                for _, slot in reversed(locked)
            ]
            b.ops[ins_at:ins_at] = unlocks


def _block_span_op_safe(op: Op, lst: Value) -> bool:
    if isinstance(op, (BackEdge, ArrayBuf, ObjectLock, ArrayUnlock, ArrayCacheLoad, ArrayCacheSuspend)):
        return False
    if not is_non_clobbering(op):
        return False
    if getattr(op, 'landing', None) is not None:
        return False
    if isinstance(op, _COMMON_LOCK_UNSAFE_OPS) or _is_blocking_lock_op(op):
        return False
    if isinstance(op, StructUnpackByteArray) and len(op.args) != 4:
        return False
    if isinstance(op, StructPackInto) and len(op.args) != 4 + len(op.plan.fields):
        return False
    if isinstance(op, ByteArrayItem) and len(op.args) != 4:
        return False
    if isinstance(op, StoreByteArrayItem) and len(op.args) != 5:
        return False
    if isinstance(op, (Close, Release)) and any(a is lst for a in op.args):
        return False
    if isinstance(op, Release) and (op.observed or op.state is None or op.state.callee is not None):
        return False
    if isinstance(op, StoreListInt):
        return op.args[0] is lst and len(op.args) == 3
    return True


def _attach_block_list_locks(graph: Graph, order: list[Block]) -> bool:
    """
    Batch 2+ consecutive `StoreListInt` (and immediately preceding `Item(list)`) operations targeting the same
    non-hoisted `list` inside a single basic block under one block-scoped `ArrayBuf('list')` + `ArrayLen` +
    `ArrayUnlock` span (e.g. `v[0] -= ...; v[1] -= ...; v[2] -= ...` in `nbody`).
    """

    max_slot = max((_op_lock_slot(op) for b in order for op in b.ops), default=-1)
    block_slot = max_slot + 1
    if block_slot >= MAX_ARRAY_LOCK_SLOTS:
        return False

    changed = False
    for b in order:
        ops = b.ops
        n = len(ops)
        if n < 2:
            continue

        # Collect non-overlapping safe spans `[lo..hi]` with >= 2 unhoisted `StoreListInt` ops on the same `lst`.
        spans: list[tuple[int, int, Value]] = []
        i = 0
        while i < n:
            op = ops[i]
            if not (isinstance(op, StoreListInt) and len(op.args) == 3):
                i += 1
                continue
            lst = op.args[0]
            first_store = i
            last_store = i
            store_cnt = 1
            j = i + 1
            while j < n:
                opj = ops[j]
                if not _block_span_op_safe(opj, lst):
                    break
                if isinstance(opj, StoreListInt) and opj.args[0] is lst and len(opj.args) == 3:
                    last_store = j
                    store_cnt += 1
                j += 1

            if store_cnt >= 2:
                # Extend `lo` backward across safe ops to include the immediately preceding `Item(list, lst)` if any.
                lo = first_store
                prev_limit = spans[-1][1] + 1 if spans else 0
                k = first_store - 1
                while k >= prev_limit:
                    opk = ops[k]
                    if not _block_span_op_safe(opk, lst):
                        break
                    if (
                        isinstance(opk, Item) and
                        opk.kind is list and
                        opk.args[0] is lst and
                        len(opk.args) == 2 and
                        opk.landing is None
                    ):
                        lo = k
                    k -= 1
                spans.append((lo, last_store, lst))
                i = last_store + 1
            else:
                i += 1

        if not spans:
            continue

        for lo, hi, lst in reversed(spans):
            lbuf = ta.cast(
                Op,
                graph.add(ArrayBuf(
                    typecode='list',
                    fmt='',
                    lock_slot=block_slot,
                    check_type=False,
                    args=[lst],
                )),
            )
            llen = ta.cast(Op, graph.add(ArrayLen(args=[lst, lbuf])))
            unlock = ta.cast(Op, graph.add(ArrayUnlock(slot=block_slot)))
            for k in range(lo, hi + 1):
                opk = ops[k]
                if isinstance(opk, StoreListInt) and opk.args[0] is lst and len(opk.args) == 3:
                    opk.args.extend((lbuf, llen))
                elif (
                    isinstance(opk, Item) and
                    opk.kind is list and
                    opk.args[0] is lst and
                    len(opk.args) == 2 and
                    opk.landing is None
                ):
                    opk.args.extend((lbuf, llen))
                elif isinstance(opk, Release) and not opk.quiet:
                    opk.quiet = True
                elif isinstance(opk, StoreField) and not opk.fresh and not opk.slot and not opk.locked:
                    opk.trylock_only = True
            ops.insert(hi + 1, unlock)
            ops[lo:lo] = [lbuf, llen]
            changed = True

    return changed


def attach_array_locks(graph: Graph) -> bool:
    """
    Assign loop-scoped inline `ob_mutex` lock slots to hoisted `ArrayBuf` ops in strictly non-clobbering loops
    (and insert paired `ArrayUnlock` ops on every normal loop exit and in-body `Return`), plus batch intra-block
    same-list `StoreListInt` spans under a block-scoped `ArrayBuf('list')` + `ArrayUnlock`.
    """

    if graph.observed:
        return False

    order = graph.reachable()
    changed = False

    if any(isinstance(op, ArrayBuf) and op.lock_slot < 0 for b in order for op in b.ops):
        idom = dominators(order)
        index = {b: i for i, b in enumerate(order)}
        loops = natural_loops(order, idom)
        if loops:
            uses_by_val = _collect_uses_by_val(order)

            # Innermost-first: inner loops acquire their own `lock_slot`s first so enclosing outer loops see every
            # inner `ArrayBuf` already assigned a slot (`lock_slot >= 0`) and can safely lock outer-loop arrays too.
            for header, body in sorted(loops.items(), key=lambda kv: len(kv[1])):
                outside = [p for p in header.preds if p in index and p not in body]
                if len(outside) != 1:
                    continue
                pre = outside[0]
                if not isinstance(pre.term, Jump) or not all(dominates(idom, header, b) for b in body):
                    continue
                nc_ok, back_edges = is_non_clobbering_loop(body)
                if not nc_ok:
                    continue
                cands = [op for op in pre.ops if isinstance(op, ArrayBuf) and op.lock_slot < 0]
                if not cands:
                    continue
                has_list_buf = any(op.typecode == 'list' for op in cands)
                if any(_is_array_lock_unsafe_op(op, has_list_buf=has_list_buf) for b in body for op in b.ops):
                    continue
                if any(isinstance(op, ArrayBuf) and op.lock_slot < 0 for b in body for op in b.ops):
                    continue

                base_slot = _first_free_lock_slot(body, pre, loops, index)
                if base_slot + len(cands) > MAX_ARRAY_LOCK_SLOTS:
                    continue
                if not _can_lock_all_bufs(cands, pre, body, uses_by_val):
                    continue

                locked: list[tuple[Value, int]] = []
                for i, op in enumerate(cands):
                    slot = base_slot + i
                    op.lock_slot = slot
                    locked.append((op.args[0], slot))

                for b in body:
                    for bop in b.ops:
                        if has_list_buf and isinstance(bop, Release) and not bop.quiet:
                            bop.quiet = True
                        elif isinstance(bop, StoreField) and not bop.fresh and not bop.slot and not bop.locked:
                            bop.trylock_only = True

                for be in back_edges:
                    be.deopt_on_pending = True

                emit_loop_array_unlocks(graph, body, index, locked)
                changed = True

    if _attach_block_list_locks(graph, order):
        changed = True

    return changed
