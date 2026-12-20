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
from ...ir.ops import ArrayBuf
from ...ir.ops import ArrayDoubleItem
from ...ir.ops import ArrayIntItem
from ...ir.ops import ArrayLen
from ...ir.ops import ArrayUnlock
from ...ir.ops import ByteArrayExtend
from ...ir.ops import ByteArrayExtendZero
from ...ir.ops import ByteArrayItem
from ...ir.ops import ByteArraySlice
from ...ir.ops import CallC
from ...ir.ops import Close
from ...ir.ops import Compare
from ...ir.ops import Contains
from ...ir.ops import DeleteField
from ...ir.ops import DictItem
from ...ir.ops import Generic
from ...ir.ops import GuardNonNull
from ...ir.ops import GuardType
from ...ir.ops import IsNone
from ...ir.ops import IsSame
from ...ir.ops import Length
from ...ir.ops import ListExtend
from ...ir.ops import LoadField
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import StoreArrayDouble
from ...ir.ops import StoreArrayInt
from ...ir.ops import StoreByteArrayItem
from ...ir.ops import StructPackInto
from ...ir.ops import StructUnpackByteArray
from ...ir.ops import VirtualRecord
from ...ir.values import Value
from .common import ARR
from .common import ARRAY_MUT_OPS_TUPLE
from .common import BA
from .common import MAX_ARRAY_LOCK_SLOTS
from .common import dominates
from .common import is_loop_leave_exit
from .common import is_non_clobbering_loop
from .common import is_single_kill
from .common import natural_loops
from .common import state_safe_for_hoisted_ref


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
    ByteArrayItem,
    ByteArraySlice,
    StoreByteArrayItem,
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


def _is_array_lock_unsafe_op(op: Op) -> bool:
    if isinstance(op, StructUnpackByteArray):
        return len(op.args) != 4

    if isinstance(op, StructPackInto):
        return len(op.args) != 4 + len(op.plan.fields)

    return isinstance(op, _ARRAY_LOCK_UNSAFE_OPS)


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


def _first_free_lock_slot(
        body: set[Block],
        pre: Block,
        loops: dict[Block, set[Block]],
        index: dict[Block, int],
) -> int:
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
    return used_max + 1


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

        # Every use of `arr` inside `body` must be a safe non-locking array op (never escaping or calling C).
        for ub, uop in uses_by_val.get(arr, ()):
            if ub in body and not (
                    isinstance(uop, _SAFE_LOCKED_ARRAY_USERS) or
                    (isinstance(uop, VirtualRecord) and not uop.owned_mask)
            ):
                return False

    return True


def _emit_loop_array_unlocks(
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
            ta.cast(Op, graph.add(ArrayUnlock(slot=slot)))
            for _, slot in reversed(locked)
        ]
        tgt.ops[0:0] = unlocks

    locked_arrs = {arr for arr, _ in locked}
    for b in sorted_body:
        if isinstance(b.term, Return):
            ins_at = len(b.ops)
            for idx_op, bop in enumerate(b.ops):
                if isinstance(bop, (Close, Release)) and any(a in locked_arrs for a in bop.args):
                    ins_at = idx_op
                    break
            unlocks = [
                ta.cast(Op, graph.add(ArrayUnlock(slot=slot)))
                for _, slot in reversed(locked)
            ]
            b.ops[ins_at:ins_at] = unlocks


def attach_array_locks(graph: Graph) -> bool:
    """
    Assign loop-scoped inline `ob_mutex` lock slots to hoisted `ArrayBuf` ops in strictly non-clobbering loops
    (and insert paired `ArrayUnlock` ops on every normal loop exit and in-body `Return`). On single-threaded runs
    (`paal_st_head == interp->threads.head`), `ArrayBuf` takes the zero-lock path and leaves `lock_slot == 0`; when
    multi-threaded (or while `paal-jit` workers are active), `ArrayBuf` acquires `arr->ob_mutex` once in the loop
    preheader via non-blocking `casb` instead of falling back to out-of-line helpers per item.
    """

    if graph.observed or not (ARR.valid or BA.valid):
        return False

    order = graph.reachable()
    if not any(isinstance(op, ArrayBuf) and op.lock_slot < 0 for b in order for op in b.ops):
        return False

    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}
    loops = natural_loops(order, idom)
    if not loops:
        return False

    uses_by_val = _collect_uses_by_val(order)
    changed = False

    # Innermost-first: inner loops acquire their own `lock_slot`s first so enclosing outer loops see every inner
    # `ArrayBuf` already assigned a slot (`lock_slot >= 0`) and can safely lock outer-loop arrays too.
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
        if any(_is_array_lock_unsafe_op(op) for b in body for op in b.ops):
            continue
        if any(isinstance(op, ArrayBuf) and op.lock_slot < 0 for b in body for op in b.ops):
            continue

        cands = [op for op in pre.ops if isinstance(op, ArrayBuf) and op.lock_slot < 0]
        if not cands:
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

        for be in back_edges:
            be.deopt_on_pending = True

        _emit_loop_array_unlocks(graph, body, index, locked)
        changed = True

    return changed
