"""Cold resumed-block detachment, loop box elision, and dead `MaterializeLocal` elimination."""
import typing as ta

from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Graph
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.graphs import Return
from ...ir.graphs import Send
from ...ir.graphs import dominators
from ...ir.ops import BackEdge
from ...ir.ops import BoolOf
from ...ir.ops import BoxBool
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import Call
from ...ir.ops import CallC
from ...ir.ops import CallLruCache
from ...ir.ops import CallRecord
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import Dup
from ...ir.ops import Generic
from ...ir.ops import GetIter
from ...ir.ops import GuardNoFrameObject
from ...ir.ops import GuardType
from ...ir.ops import ListAppend
from ...ir.ops import LoadLocal
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import Op
from ...ir.ops import RangeIdx
from ...ir.ops import Release
from ...ir.ops import Resumed
from ...ir.ops import SetFuncAttr
from ...ir.ops import StoreDictItem
from ...ir.ops import StoreField
from ...ir.ops import StoreListInt
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxIntIndex
from ...ir.ops import UnboxNumber
from ...ir.ops import VirtualRangeIter
from ...ir.ops import VirtualSeqIter
from ...ir.ops import VirtualTuple
from ...ir.ops import is_exact_i64_val
from ...ir.optraits import is_virtual_composite
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ...lifting.tracking import NO_FINALIZER
from ...lifting.tracking import type_in
from ..guards import is_non_clobbering
from .common import VIRTUAL_ITERS
from .common import dominates
from .common import entry_state
from .common import is_non_clobbering_loop
from .common import is_single_kill
from .common import natural_loops
from .common import replace_state_unboxed
from .common import split_edge
from .common import state_has_ctor_inst
from .common import with_pending


##
# Cold spliced-call `resumed` block detachment


_COLD_RESUMED_TAIL_OPS: tuple[type[Op], ...] = (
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
        if not isinstance(op, _COLD_RESUMED_TAIL_OPS):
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


def detach_loop_resumed_blocks(graph: Graph) -> bool:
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
    loops = natural_loops(order, idom)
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
                    (isinstance(v, Const) and type_in(type(v.obj), NO_FINALIZER)) or
                    type_in(v.type, NO_FINALIZER)
                    for v in rem
                ):
                    quiet_phis.add(phi)

        hot_body = body - resumed_set
        if not is_non_clobbering_loop(hot_body, quiet_release_vals=quiet_phis)[0]:
            continue

        repl: dict[Value, Value] = {}
        for rb, (keep_count, leave_state, b_after) in resumed_info.items():
            rb.ops = rb.ops[:keep_count]
            rb.term = Leave(state=leave_state)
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


##
# Shared helpers for loop box elision


def _swap_used_only_by_kill(sw: SwapLocal, sw_kill: Op, order: list[Block]) -> bool:
    for ob in order:
        if any(v is sw for phi in ob.phis for v in phi.incoming):
            return False

        for op in ob.ops:
            if op is sw or op is sw_kill:
                continue
            if any(v is sw for v in op.operands()):
                return False

        if ob.term is not None and any(v is sw for v in ob.term.operands()):
            return False

    return True


def _local_unused_in_body(
        idx: int,
        sw: Op,
        body: set[Block],
        *,
        skip_header_term: Block | None = None,
        check_stack_local: bool = False,
        allow_pending_before: tuple[Block, int] | None = None,
) -> bool:
    for b in body:
        for oi, op in enumerate(b.ops):
            if op is sw:
                continue
            if isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and op.index == idx:
                return False
            if op.state is not None:
                if any(pi == idx for pi, _ in op.state.pending):
                    if not (
                        allow_pending_before is not None and
                        b is allow_pending_before[0] and
                        oi < allow_pending_before[1] and
                        not any(li == idx for li, _ in op.state.live)
                    ):
                        return False
                if check_stack_local and any(e.local == idx for e in op.state.stack):
                    return False

        if b is not skip_header_term and b.term is not None:
            tst = getattr(b.term, 'state', None)
            if tst is not None:
                if any(pi == idx for pi, _ in tst.pending):
                    return False
                if check_stack_local and any(e.local == idx for e in tst.stack):
                    return False

    return True


def _split_critical_header_preds(
        graph: Graph,
        header: Block,
        body: set[Block],
        order: list[Block],
        index: dict[Block, int],
        note: str,
) -> bool:
    for p in list(header.preds):
        if len(p.successors()) > 1:
            edge = split_edge(graph, p, header, note)
            if edge is None:
                return False
            body.add(edge)
            order.append(edge)
            index[edge] = len(order) - 1
    return True


##
# VirtualRangeIter index box elision


def _scan_range_box_uses(
        rbox: Op,
        sw: Op,
        header: Block,
        body_blk: Block,
        body: set[Block],
        order: list[Block],
        idom: dict[Block, Block | None],
) -> tuple[set[Op], list[Op], list[Op], list[Op], set[Op], set[Block], list[Op], list[Block]] | None:
    box_vals: set[Op] = {rbox}
    dup_ops: list[Op] = []
    exit_drop_blocks: set[Block] = set()

    # Collect transitively-closed `Dup(rbox)` copies dominated by `body_blk`.
    fp = True
    while fp:
        fp = False
        for ob in order:
            ob_in_body = ob in body
            ob_dom = ob_in_body or dominates(idom, body_blk, ob)
            for op in ob.ops:
                if op not in box_vals and isinstance(op, Dup) and op.args[0] in box_vals:
                    if not ob_dom:
                        return None
                    box_vals.add(op)
                    dup_ops.append(op)
                    if not ob_in_body:
                        exit_drop_blocks.add(ob)
                    fp = True

    unbox_ops: list[Op] = []
    vt_ops: list[Op] = []
    rbox_kills: set[Op] = set()
    exit_state_ops: list[Op] = []
    exit_state_terms: list[Block] = []
    for ob in order:
        if any(v in box_vals for phi in ob.phis for v in phi.incoming):
            return None

        ob_in_body = ob in body
        ob_dom = ob_in_body or dominates(idom, body_blk, ob)
        for oj, op in enumerate(ob.ops):
            if op is rbox or op is sw or op in box_vals:
                continue

            if any(a in box_vals for a in op.args):
                if not ob_dom:
                    return None

                if isinstance(op, UnboxInt) and not getattr(op, 'maybe_null', False) and op.args[0] in box_vals:
                    unbox_ops.append(op)
                    if not ob_in_body:
                        exit_drop_blocks.add(ob)

                elif isinstance(op, VirtualTuple):
                    vt_ops.append(op)

                elif any(is_single_kill(op, bv) for bv in box_vals):
                    rbox_kills.add(op)
                    if not ob_in_body:
                        exit_drop_blocks.add(ob)

                else:
                    return None

            if op.state is not None and any(v in box_vals for v in op.state.values()):
                if (
                        not ob_dom or
                        ob is header or
                        (ob is body_blk and oj <= 2) or
                        isinstance(op, Generic) or
                        (isinstance(op, Release) and op.observed) or
                        any(state_has_ctor_inst(op.state, bv) for bv in box_vals) or
                        any(pv in box_vals for _, pv in op.state.pending) or
                        any(lv in box_vals for _, lv in op.state.live) or
                        any(e.value in box_vals and e.local is not None for e in op.state.stack)
                ):
                    return None
                if not ob_in_body:
                    exit_state_ops.append(op)

        if ob.term is not None and any(v in box_vals for v in ob.term.operands()):
            if (
                    isinstance(ob.term, Leave) and
                    ob_dom and
                    ob is not header and
                    not any(state_has_ctor_inst(ob.term.state, bv) for bv in box_vals) and
                    not any(pv in box_vals for _, pv in ob.term.state.pending) and
                    not any(lv in box_vals for _, lv in ob.term.state.live) and
                    not any(e.value in box_vals and e.local is not None for e in ob.term.state.stack)
            ):
                if not ob_in_body:
                    exit_state_terms.append(ob)
            else:
                return None

    return box_vals, dup_ops, unbox_ops, vt_ops, rbox_kills, exit_drop_blocks, exit_state_ops, exit_state_terms


def elide_range_idx_boxes(graph: Graph) -> bool:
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
    loops = natural_loops(order, idom)
    changed = False

    # Innermost-first so nested `for i in range(...): for j in range(...):` loops elide cleanly.
    for header, body in sorted(loops.items(), key=lambda kv: len(kv[1])):
        if not isinstance(header.term, ForIter):
            continue

        fi = header.term
        if (
                fi.state.callee is not None or
                len(fi.state.stack) < 2 or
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
        if not isinstance(pre.term, Jump) or not all(dominates(idom, header, b) for b in body):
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

        nc_ok, back_edges = is_non_clobbering_loop(body)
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
                if is_single_kill(op, sw):
                    sw_kill = op
                    break
            if sw_kill is None or not _swap_used_only_by_kill(sw, sw_kill, order):
                continue

        if any(pi == idx for pi, _ in fi.state.pending):
            continue
        if not _local_unused_in_body(idx, sw, body, skip_header_term=header):
            continue

        scanned = _scan_range_box_uses(rbox, sw, header, body_blk, body, order, idom)
        if scanned is None:
            continue
        box_vals, dup_ops, unbox_ops, vt_ops, rbox_kills, exit_drop_blocks, exit_state_ops, exit_state_terms = scanned
        unbox_repl: dict[Value, Value] = {bv: ridx for bv in box_vals}

        # Verify every loop exit edge can receive `MaterializeLocal`.
        exits: list[tuple[Block, Block]] = []
        bad = False
        for b in body:
            for s in b.successors():
                if s not in body:
                    if b.successors().count(s) != 1 or not isinstance(b.term, (Jump, Branch, ForIter, Send)):
                        bad = True
                        break
                    exits.append((b, s))
            if bad:
                break

        if bad or not _split_critical_header_preds(graph, header, body, order, index, 'rng_be'):
            continue

        c0 = ta.cast(Op, graph.add(ConstInt(value=0)))
        c_false = ta.cast(Op, graph.add(ConstBool(value=False)))
        c_true = ta.cast(Op, graph.add(ConstBool(value=True)))
        pre.ops.extend((c0, c_false))
        body_blk.ops.insert(1, c_true)

        phi_val = ta.cast(Phi, graph.add(Phi(
            incoming=[c0 if p is pre else ridx for p in header.preds],
            rep=Rep.INT,
        )))
        phi_live = ta.cast(Phi, graph.add(Phi(
            incoming=[c_false if p is pre else c_true for p in header.preds],
            rep=Rep.BOOL,
        )))
        header.phis.extend((phi_val, phi_live))
        fi.state = with_pending(fi.state, idx, phi_val, phi_live)

        drop_ops: set[Op] = {rbox, sw, *dup_ops, *unbox_ops, *rbox_kills}
        if sw_kill is not None:
            drop_ops.add(sw_kill)

        for vt in vt_ops:
            vt.args = [ridx if a in box_vals else a for a in vt.args]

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
                    st = replace_state_unboxed(op.state, unbox_repl)
                    op.state = with_pending(st, idx, ridx)

                new_ops.append(op)

            b.ops = new_ops
            if b is not header and b.term is not None:
                tst = getattr(b.term, 'state', None)
                if tst is not None:
                    tst = replace_state_unboxed(tst, unbox_repl)
                    setattr(b.term, 'state', with_pending(tst, idx, ridx))

        for eb in exit_drop_blocks:
            eb.ops = [op for op in eb.ops if op not in drop_ops]

        for eop in exit_state_ops:
            if eop.state is not None:
                eop.state = replace_state_unboxed(eop.state, unbox_repl)

        for eb in exit_state_terms:
            if isinstance(eb.term, Leave):
                eb.term.state = replace_state_unboxed(eb.term.state, unbox_repl)

        if unbox_ops:
            graph.replace({u: ridx for u in unbox_ops})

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
                            rst = replace_state_unboxed(rop.state, unbox_repl)
                            rop.state = with_pending(rst, idx, ridx)
                    tst = replace_state_unboxed(dst_b.term.state, unbox_repl)
                    dst_b.term.state = with_pending(tst, idx, ridx)
                continue

            mat = ta.cast(Op, graph.add(
                MaterializeLocal(index=idx, args=[phi_val, phi_live]) if src_b is header else
                MaterializeLocal(index=idx, args=[ridx], type=int),
            ))
            if len(dst_b.preds) == 1:
                dst_b.ops.insert(0, mat)
            else:
                edge = split_edge(graph, src_b, dst_b, 'rng_exit')
                if edge is not None:
                    edge.ops.append(mat)
                    order.append(edge)
                    index[edge] = len(order) - 1

        for be in back_edges:
            be.deopt_on_pending = True

        changed = True

    return changed


##
# Loop scalar-local box elision


def _scan_scalar_box_uses(
        box: Op,
        sw: Op,
        box_i: int,
        is_int: bool,
        allow_unbox: bool,
        header: Block,
        def_blk: Block,
        body: set[Block],
        order: list[Block],
        idom: dict[Block, Block | None],
) -> tuple[list[Op], set[Op], set[Block], list[Op], list[Block]] | None:
    unbox_ops: list[Op] = []
    box_kills: set[Op] = set()
    exit_drop_blocks: set[Block] = set()
    exit_state_ops: list[Op] = []
    exit_state_terms: list[Block] = []
    for ob in order:
        if any(v is box for phi in ob.phis for v in phi.incoming):
            return None

        ob_in_body = ob in body
        ob_strict_dom = ob is not def_blk and dominates(idom, def_blk, ob)
        for oj, op in enumerate(ob.ops):
            if op is box or op is sw:
                continue

            after_box = ob_strict_dom or (ob is def_blk and oj > box_i)
            if any(a is box for a in op.args):
                if not after_box:
                    return None

                if (
                        allow_unbox and
                        (
                            (is_int and isinstance(op, UnboxInt)) or
                            (not is_int and isinstance(op, (UnboxFloat, UnboxNumber)))
                        ) and
                        not getattr(op, 'maybe_null', False) and
                        op.args[0] is box
                ):
                    unbox_ops.append(op)
                    if not ob_in_body:
                        exit_drop_blocks.add(ob)

                elif is_single_kill(op, box):
                    box_kills.add(op)
                    if not ob_in_body:
                        exit_drop_blocks.add(ob)

                else:
                    return None

            if op.state is not None and any(v is box for v in op.state.values()):
                if (
                        not after_box or
                        ob is header or
                        isinstance(op, Generic) or
                        (isinstance(op, Release) and op.observed) or
                        state_has_ctor_inst(op.state, box) or
                        any(pv is box for _, pv in op.state.pending) or
                        any(lv is box for _, lv in op.state.live) or
                        any(e.value is box and e.local is not None for e in op.state.stack)
                ):
                    return None

                if not ob_in_body:
                    exit_state_ops.append(op)

        if ob.term is not None and any(v is box for v in ob.term.operands()):
            if (
                    isinstance(ob.term, Leave) and
                    (ob is def_blk or ob_strict_dom) and
                    ob is not header and
                    not state_has_ctor_inst(ob.term.state, box) and
                    not any(pv is box for _, pv in ob.term.state.pending) and
                    not any(lv is box for _, lv in ob.term.state.live) and
                    not any(e.value is box and e.local is not None for e in ob.term.state.stack)
            ):
                if not ob_in_body:
                    exit_state_terms.append(ob)
            else:
                return None

    return unbox_ops, box_kills, exit_drop_blocks, exit_state_ops, exit_state_terms


def elide_loop_scalar_local_boxes(graph: Graph) -> bool:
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
    loops = natural_loops(order, idom)

    # Innermost-first; return after transforming one local so the caller recomputes fresh `order`/`idom`.
    for header, body in sorted(loops.items(), key=lambda kv: len(kv[1])):
        outside = [p for p in header.preds if p in index and p not in body]
        if len(outside) != 1:
            continue

        pre = outside[0]
        if not isinstance(pre.term, Jump) or not all(dominates(idom, header, b) for b in body):
            continue

        back_preds = [p for p in header.preds if p in body]
        if not back_preds:
            continue

        nc_ok, back_edges = is_non_clobbering_loop(body)
        if not nc_ok:
            continue

        # Respect `_MAX_NUMBER_LOCALS` (16) so huge-local loops stay safely under QBE's parallel-move cap.
        hdr_entry = entry_state(graph, header)
        n_num_pending = (
            sum(1 for _, pv in hdr_entry.pending if pv.rep in (Rep.INT, Rep.FLOAT))
            if hdr_entry is not None else 0
        )
        if n_num_pending >= 16 or len(header.phis) >= 24:
            continue

        for def_blk in sorted(body, key=lambda b: index[b]):
            if def_blk is header or not all(dominates(idom, def_blk, bp) for bp in back_preds):
                continue

            for sw_i, sw in enumerate(def_blk.ops):
                if not isinstance(sw, (SwapLocal, StoreLocal)):
                    continue

                box = sw.args[0]
                if not isinstance(box, (BoxInt, BoxFloat)) or box not in def_blk.ops[:sw_i]:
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
                        if is_single_kill(op, sw):
                            sw_kill = op
                            break
                    if sw_kill is None or not _swap_used_only_by_kill(sw, sw_kill, order):
                        continue

                if not _local_unused_in_body(
                    idx,
                    sw,
                    body,
                    check_stack_local=True,
                    allow_pending_before=(def_blk, sw_i),
                ):
                    continue

                scanned = _scan_scalar_box_uses(
                    box, sw, box_i, is_int, not (is_int and is_exact_i64_val(raw)),
                    header, def_blk, body, order, idom,
                )
                if scanned is None:
                    continue
                unbox_ops, box_kills, exit_drop_blocks, exit_state_ops, exit_state_terms = scanned

                exits: list[tuple[Block, Block, bool]] = []
                bad = False
                for b in body:
                    b_after_sw = b is def_blk or dominates(idom, def_blk, b)
                    for s in b.successors():
                        if s not in body:
                            if b.successors().count(s) != 1 or not isinstance(b.term, (Jump, Branch, ForIter, Send)):
                                bad = True
                                break
                            if s.ops and isinstance(s.ops[0], Resumed):
                                if not (
                                        isinstance(s.term, Leave) and
                                        all(
                                            p in body and (p is def_blk or dominates(idom, def_blk, p)) == b_after_sw
                                            for p in s.preds
                                        )
                                ):
                                    bad = True
                                    break
                            exits.append((b, s, b_after_sw))
                    if bad:
                        break

                if bad or not _split_critical_header_preds(graph, header, body, order, index, 'scl_be'):
                    continue

                if is_int:
                    c0 = ta.cast(Op, graph.add(ConstInt(value=0)))
                else:
                    zero_f = 0.0
                    graph.pins.append(zero_f)
                    c0 = ta.cast(Op, graph.add(ConstFloat(obj=zero_f)))
                c_false = ta.cast(Op, graph.add(ConstBool(value=False)))
                c_true = ta.cast(Op, graph.add(ConstBool(value=True)))
                pre.ops.extend((c0, c_false))
                def_blk.ops.insert(0, c_true)

                phi_val = ta.cast(Phi, graph.add(Phi(
                    incoming=[c0 if p is pre else raw for p in header.preds],
                    rep=expected_rep,
                )))
                phi_live = ta.cast(Phi, graph.add(Phi(
                    incoming=[c_false if p is pre else c_true for p in header.preds],
                    rep=Rep.BOOL,
                )))
                header.phis.extend((phi_val, phi_live))

                drop_ops: set[Op] = {box, sw, *unbox_ops, *box_kills}
                if sw_kill is not None:
                    drop_ops.add(sw_kill)

                for b in body:
                    b_after_sw = b is not def_blk and dominates(idom, def_blk, b)
                    seen_sw = b_after_sw
                    new_ops: list[Op] = []
                    for op in b.ops:
                        if op is sw:
                            seen_sw = True
                            continue
                        if op in drop_ops:
                            continue
                        if op.state is not None:
                            st = replace_state_unboxed(op.state, {box: raw})
                            if seen_sw:
                                op.state = with_pending(st, idx, raw)
                            elif not any(pi == idx for pi, _ in st.pending):
                                op.state = with_pending(st, idx, phi_val, phi_live)
                            else:
                                op.state = st
                        new_ops.append(op)

                    b.ops = new_ops
                    if b.term is not None:
                        tst = getattr(b.term, 'state', None)
                        if tst is not None:
                            tst = replace_state_unboxed(tst, {box: raw})
                            new_tst = (
                                with_pending(tst, idx, raw)
                                if (b is def_blk or b_after_sw) else
                                with_pending(tst, idx, phi_val, phi_live)
                            )
                            setattr(b.term, 'state', new_tst)

                for eb in exit_drop_blocks:
                    eb.ops = [op for op in eb.ops if op not in drop_ops]

                for eop in exit_state_ops:
                    if eop.state is not None:
                        eop.state = replace_state_unboxed(eop.state, {box: raw})

                for eb in exit_state_terms:
                    if isinstance(eb.term, Leave):
                        eb.term.state = replace_state_unboxed(eb.term.state, {box: raw})

                if unbox_ops:
                    graph.replace({u: raw for u in unbox_ops})

                mat_type = int if is_int else float
                handled_leave_dsts: set[Block] = set()
                for src_b, dst_b, src_after_sw in exits:
                    all_agree = all(
                        p in body and (p is def_blk or dominates(idom, def_blk, p)) == src_after_sw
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
                                    rst = replace_state_unboxed(rop.state, {box: raw})
                                    rop.state = (
                                        with_pending(rst, idx, raw) if src_after_sw else
                                        with_pending(rst, idx, phi_val, phi_live)
                                    )
                            tst = replace_state_unboxed(dst_b.term.state, {box: raw})
                            dst_b.term.state = (
                                with_pending(tst, idx, raw) if src_after_sw else
                                with_pending(tst, idx, phi_val, phi_live)
                            )
                        continue

                    mat = ta.cast(Op, graph.add(
                        MaterializeLocal(index=idx, args=[raw], type=mat_type)
                        if src_after_sw else
                        MaterializeLocal(index=idx, args=[phi_val, phi_live]),
                    ))
                    if len(dst_b.preds) == 1:
                        dst_b.ops.insert(0, mat)
                    else:
                        edge = split_edge(graph, src_b, dst_b, 'scl_exit')
                        if edge is not None:
                            edge.ops.append(mat)
                            order.append(edge)
                            index[edge] = len(order) - 1

                for be in back_edges:
                    be.deopt_on_pending = True

                return True

    return False


##
# Dead `MaterializeLocal` elimination


def _fold_unbox_of_materialize(graph: Graph, order: list[Block]) -> bool:
    unbox_repl: dict[Value, Value] = {}
    for b in order:
        new_ops: list[Op] | None = None
        for idx_op, op in enumerate(b.ops):
            repl_v: Value | None = None
            if isinstance(op, UnboxInt) and not op.maybe_null:
                cand = op.args[0]
                if (
                    isinstance(cand, MaterializeLocal) and
                    len(cand.args) == 1 and
                    cand.args[0].rep is Rep.INT and
                    not is_exact_i64_val(cand.args[0])
                ):
                    repl_v = cand.args[0]
            elif isinstance(op, UnboxIntIndex) and (op.cls is None or op.cls is int):
                cand = op.args[0]
                if (
                    isinstance(cand, MaterializeLocal) and
                    len(cand.args) == 1 and
                    cand.args[0].rep is Rep.INT and
                    not is_exact_i64_val(cand.args[0])
                ):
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

    if unbox_repl:
        graph.replace(unbox_repl)
        return True
    return False


def _scan_dead_mat_op(
        op: Op,
        blk: Block,
        need_dom: bool,
        b_m: Block,
        idx: int,
        idom: dict[Block, Block | None],
        vr_refs: set[Value],
        vr_ref_locals: set[int],
        state_ops: list[Op],
        back_edges: list[BackEdge],
        *,
        allow_already_pending: bool = False,
        true_live: ta.AbstractSet[Value] = frozenset(),
) -> int:
    # 0 = continue, 1 = path stopped cleanly (overwrite), -1 = reject
    if vr_refs:
        if isinstance(op, (Close, Release)) and op.args and op.args[0] in vr_refs:
            return -1

        if (
                isinstance(op, (StoreField, ListAppend, SetFuncAttr)) and
                op.owned and
                len(op.args) >= 2 and
                op.args[1] in vr_refs
        ):
            return -1

        if (
                isinstance(op, (StoreListInt, StoreDictItem)) and
                op.owned and
                len(op.args) >= 3 and
                op.args[2] in vr_refs
        ):
            return -1

        if isinstance(op, (StoreLocal, SwapLocal)) and op.args[0] in vr_refs:
            return -1

        if vr_ref_locals and isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index in vr_ref_locals:
            return -1

    if isinstance(op, StoreLocal) and op.index == idx:
        return 1

    if isinstance(op, MaterializeLocal) and op.index == idx:
        if len(op.args) == 1:
            return 1
        return 1 if (len(op.args) == 2 and op.args[1] in true_live) else -1

    if isinstance(op, (LoadLocal, SwapLocal)) and op.index == idx:
        return -1

    if isinstance(op, BackEdge):
        st = op.state
        if st is None or st.callee is not None or any(li == idx and lv not in true_live for li, lv in st.live):
            return -1
        if any(pi == idx for pi, _ in st.pending):
            return 0 if allow_already_pending else -1
        if need_dom and not dominates(idom, b_m, blk):
            return -1
        state_ops.append(op)
        back_edges.append(op)
        return 0

    if isinstance(op, (Call, CallC, CallRecord, CallLruCache)) or not is_non_clobbering(op):
        return -1

    st = op.state
    if st is not None:
        if st.callee is not None or any(li == idx and lv not in true_live for li, lv in st.live):
            return -1
        if any(pi == idx for pi, _ in st.pending):
            return 0 if allow_already_pending else -1
        if need_dom and not dominates(idom, b_m, blk):
            return -1
        state_ops.append(op)

    return 0


def _scan_dead_mat_term(
        blk: Block,
        need_dom: bool,
        b_m: Block,
        idx: int,
        idom: dict[Block, Block | None],
        state_terms: list[Block],
        *,
        allow_already_pending: bool = False,
        true_live: ta.AbstractSet[Value] = frozenset(),
) -> ta.Sequence[Block] | None:
    term = blk.term
    if isinstance(term, (Return, Leave)):
        tst = getattr(term, 'state', None)
        if tst is not None:
            if tst.callee is not None or any(li == idx and lv not in true_live for li, lv in tst.live):
                return None
            if any(pi == idx for pi, _ in tst.pending):
                return () if allow_already_pending else None
            if need_dom and not dominates(idom, b_m, blk):
                return None
            state_terms.append(blk)
        return ()
    if isinstance(term, (Jump, Branch)) and getattr(term, 'state', None) is None:
        return term.successors()
    if isinstance(term, ForIter):
        tst = term.state
        if (
                tst.callee is not None or
                len(tst.stack) < 2 or
                not (
                    isinstance(tst.stack[-2].value, VIRTUAL_ITERS) or
                    (
                        isinstance(it := tst.stack[-2].value, GetIter) and
                        type_in(it.kind, (range, list, tuple, str, bytes))
                    )
                ) or
                any(li == idx and lv not in true_live for li, lv in tst.live)
        ):
            return None
        if any(pi == idx for pi, _ in tst.pending):
            return term.successors() if allow_already_pending else None
        if need_dom and not dominates(idom, b_m, blk):
            return None
        state_terms.append(blk)
        return term.successors()
    return None


def _src_local_killed_before_obs(
        blk: Block,
        op_pos: int,
        src_idx: int,
        dst_idx: int,
        raw: Value,
) -> bool:
    """
    True iff `src_idx` and `dst_idx` can never both be observed holding `raw` after `blk.ops[op_pos]`, preserving
    Python object identity (`is`) across normal paths, deopts, and exception handlers.
    """

    if src_idx == dst_idx:
        return True

    for op_k in blk.ops[op_pos + 1:]:
        if isinstance(op_k, (StoreLocal, SwapLocal)) and op_k.index == src_idx:
            return True

        if (
                isinstance(op_k, MaterializeLocal) and
                op_k.index == src_idx and
                len(op_k.args) == 1 and
                op_k.args[0] is not raw
        ):
            return True

        if isinstance(op_k, Generic):
            return False

        if isinstance(op_k, (LoadLocal, MaterializeLocal)) and op_k.index == src_idx:
            return False

        if op_k.state is not None:
            st = op_k.state
            if (
                    any(pi == src_idx and pv is not raw for pi, pv in st.pending) and
                    not any(li == src_idx for li, _ in st.live)
            ):
                return True
            return False

    term = blk.term
    if isinstance(term, Return):
        return True

    if term is not None and (tst := getattr(term, 'state', None)) is not None:
        if (
                any(pi == src_idx and pv is not raw for pi, pv in tst.pending) and
                not any(li == src_idx for li, _ in tst.live)
        ):
            return True

    return False


def _rewrite_dup_mat_store_locals(graph: Graph, order: list[Block]) -> bool:
    """
    Rewrite `d = Dup(m); StoreLocal idx d` (where `m` is a 1-arg scalar `MaterializeLocal` and `d` is the sole
    non-state use of `m`, and `m.index` is overwritten/rebound before any observation) into `MaterializeLocal idx raw`,
    allowing `elide_dead_materialize_locals` to eliminate both `m` and the store into `pending` while preserving
    Python object identity (`is`) whenever both locals remain live.
    """

    use_counts: dict[Value, int] = {}
    non_state_uses: dict[Value, int] = {}
    for b in order:
        for phi in b.phis:
            for v in phi.incoming:
                use_counts[v] = use_counts.get(v, 0) + 1
                non_state_uses[v] = non_state_uses.get(v, 0) + 1
        for op in b.ops:
            for v in op.args:
                non_state_uses[v] = non_state_uses.get(v, 0) + 1
            for v in op.operands():
                use_counts[v] = use_counts.get(v, 0) + 1
        if b.term is not None:
            tst = getattr(b.term, 'state', None)
            st_vals = set(tst.values()) if tst is not None else set()
            for v in b.term.operands():
                use_counts[v] = use_counts.get(v, 0) + 1
                if v not in st_vals:
                    non_state_uses[v] = non_state_uses.get(v, 0) + 1

    changed = False
    for b in order:
        new_ops: list[Op] = []
        dead_dups: set[Op] = set()
        for op_pos, op in enumerate(b.ops):
            if (
                    isinstance(op, StoreLocal) and
                    isinstance(d := op.args[0], Dup) and
                    use_counts.get(d, 0) == 1 and
                    isinstance(m := d.args[0], MaterializeLocal) and
                    non_state_uses.get(m, 0) == 1 and
                    len(m.args) == 1 and
                    m.args[0].rep in (Rep.INT, Rep.FLOAT) and
                    _src_local_killed_before_obs(b, op_pos, m.index, op.index, m.args[0])
            ):
                mat = ta.cast(Op, graph.add(MaterializeLocal(
                    index=op.index,
                    args=[m.args[0]],
                    type=int if m.args[0].rep is Rep.INT else float,
                )))
                dead_dups.add(d)
                new_ops.append(mat)
                changed = True
                continue
            new_ops.append(op)
        if dead_dups:
            b.ops = [o for o in new_ops if o not in dead_dups]
    return changed


def _unbox_state_only_materializes(order: list[Block]) -> bool:
    """
    For any 1-arg scalar `m = MaterializeLocal(idx, raw)` (`raw.rep in (Rep.INT, Rep.FLOAT)`) whose ONLY uses across
    the graph are borrowed `&m` entries in `FrameState.stack`, rewrite `&m -> &raw` so `m` becomes dead and can be
    eliminated into `pending` (deopt VM boxes `raw` identically via `OP_BOX_INT`/`OP_BOX_FLOAT`).
    """

    non_state_used: set[Value] = set()
    for b in order:
        for phi in b.phis:
            non_state_used.update(phi.incoming)
        for op in b.ops:
            non_state_used.update(op.args)
        if b.term is not None:
            tst = getattr(b.term, 'state', None)
            st_vals = set(tst.values()) if tst is not None else set()
            for v in b.term.operands():
                if v not in st_vals:
                    non_state_used.add(v)

    repl: dict[Value, Value] = {}
    for b in order:
        for op in b.ops:
            if (
                isinstance(op, MaterializeLocal) and
                len(op.args) == 1 and
                op.args[0].rep in (Rep.INT, Rep.FLOAT) and
                op not in non_state_used
            ):
                repl[op] = op.args[0]

    if not repl:
        return False

    # Verify every state use of each candidate is a borrowed stack entry on a cold-state op or `Leave` terminator
    # (never pending/live/drops/callee, and never on an exact-frame op like Generic/Call/Leaf/ForIter/Raise/Yield).
    bad: set[Value] = set()

    def _is_cold_mat_state_op(op: Op) -> bool:
        if isinstance(op, Generic):
            return False
        if isinstance(op, Release):
            return not op.observed
        if isinstance(op, CheckBreaker):
            return True
        if isinstance(op, CallRecord) and op.pure:
            return True
        return is_non_clobbering(op)

    def _check_st(st: FrameState, *, cold_ok: bool) -> None:
        if not cold_ok:
            for v in st.values():
                if v in repl:
                    bad.add(v)
            return
        if st.callee is not None:
            for cv in st.callee.values():
                if cv in repl:
                    bad.add(cv)
        for _, pv in st.pending:
            if pv in repl:
                bad.add(pv)
        for _, lv in st.live:
            if lv in repl:
                bad.add(lv)
        for dv in st.drops:
            if dv in repl:
                bad.add(dv)
        for e in st.stack:
            if e.value in repl and (e.owned or e.local is not None):
                bad.add(e.value)

    for b in order:
        for op in b.ops:
            if op.state is not None:
                _check_st(op.state, cold_ok=_is_cold_mat_state_op(op))
        if b.term is not None and (tst := getattr(b.term, 'state', None)) is not None:
            _check_st(tst, cold_ok=isinstance(b.term, Leave))

    for bv in bad:
        repl.pop(bv, None)
    if not repl:
        return False

    changed = False
    for b in order:
        for op in b.ops:
            if op.state is not None and any(v in repl for v in op.state.values()):
                op.state = replace_state_unboxed(op.state, repl)
                changed = True
        if b.term is not None and (tst := getattr(b.term, 'state', None)) is not None:
            if any(v in repl for v in tst.values()):
                setattr(b.term, 'state', replace_state_unboxed(tst, repl))
                changed = True
    return changed


def elide_dead_materialize_locals(graph: Graph) -> bool:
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

    changed = _fold_unbox_of_materialize(graph, order)
    if _rewrite_dup_mat_store_locals(graph, order):
        changed = True
    if _unbox_state_only_materializes(order):
        changed = True

    idom = dominators(order)
    loops = natural_loops(order, idom)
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
        # Compute loop-header bool live-flag phis guaranteed True on every path leaving `b_m` into a loop header.
        true_live: set[Value] = set()
        if isinstance(b_m.term, Jump) and (hdr_t := b_m.term.target) in loops and b_m in loops[hdr_t]:
            lbody = loops[hdr_t]
            b_idx = hdr_t.preds.index(b_m)
            for phi in hdr_t.phis:
                if phi.rep is not Rep.BOOL:
                    continue
                inc_m = phi.incoming[b_idx]
                if not (isinstance(inc_m, ConstBool) and inc_m.value):
                    continue
                if all(
                    (isinstance(pv, ConstBool) and pv.value) or pv is phi
                    for p, pv in zip(hdr_t.preds, phi.incoming)
                    if p in lbody
                ):
                    true_live.add(phi)

        i_m = len(b_m.ops) - 1
        while i_m >= 0:
            m = b_m.ops[i_m]
            if not isinstance(m, MaterializeLocal) or m in used or not (1 <= len(m.args) <= 2):
                i_m -= 1
                continue

            raw = m.args[0]
            if raw.rep not in (Rep.INT, Rep.FLOAT) and not is_virtual_composite(raw):
                i_m -= 1
                continue
            live = m.args[1] if len(m.args) == 2 else None
            if live is not None and live.rep is not Rep.BOOL:
                i_m -= 1
                continue
            idx = m.index
            vr_refs: set[Value] = {a for a in raw.args if a.rep is Rep.REF} if is_virtual_composite(raw) else set()
            vr_ref_locals: set[int] = {a.index for a in vr_refs if isinstance(a, LoadLocal)}

            state_ops: list[Op] = []
            state_terms: list[Block] = []
            back_edges_to_mark: list[BackEdge] = []
            ok = True

            allow_pend = not vr_refs and live is None
            m_true_live: ta.AbstractSet[Value] = true_live if allow_pend else frozenset()
            stopped = False
            for j in range(i_m + 1, len(b_m.ops)):
                rc = _scan_dead_mat_op(
                    b_m.ops[j],
                    b_m,
                    False,
                    b_m,
                    idx,
                    idom,
                    vr_refs,
                    vr_ref_locals,
                    state_ops,
                    back_edges_to_mark,
                    allow_already_pending=allow_pend,
                    true_live=m_true_live,
                )
                if rc < 0:
                    ok = False
                    break
                if rc > 0:
                    stopped = True
                    break

            work: list[Block] = []
            if ok and not stopped:
                succs0 = _scan_dead_mat_term(
                    b_m,
                    False,
                    b_m,
                    idx,
                    idom,
                    state_terms,
                    allow_already_pending=allow_pend,
                    true_live=m_true_live,
                )
                if succs0 is None:
                    ok = False
                else:
                    work.extend(succs0)

            visited: set[Block] = set()
            checked_bm_prefix = False
            while ok and work:
                nb = work.pop()
                if nb is b_m:
                    if not allow_pend:
                        ok = False
                        break
                    if not checked_bm_prefix:
                        checked_bm_prefix = True
                        prefix_ops: list[Op] = []
                        prefix_be: list[BackEdge] = []
                        for pre_op in b_m.ops[:i_m]:
                            rc = _scan_dead_mat_op(
                                pre_op,
                                b_m,
                                True,
                                b_m,
                                idx,
                                idom,
                                vr_refs,
                                vr_ref_locals,
                                prefix_ops,
                                prefix_be,
                                allow_already_pending=True,
                                true_live=m_true_live,
                            )
                            if rc < 0 or prefix_ops or prefix_be:
                                ok = False
                                break
                            if rc > 0:
                                break
                    continue
                if nb in visited:
                    continue
                visited.add(nb)
                nb_stopped = False
                for op in nb.ops:
                    rc = _scan_dead_mat_op(
                        op,
                        nb,
                        True,
                        b_m,
                        idx,
                        idom,
                        vr_refs,
                        vr_ref_locals,
                        state_ops,
                        back_edges_to_mark,
                        allow_already_pending=allow_pend,
                        true_live=m_true_live,
                    )
                    if rc < 0:
                        ok = False
                        break
                    if rc > 0:
                        nb_stopped = True
                        break
                if not ok or nb_stopped:
                    continue
                succs = _scan_dead_mat_term(
                    nb,
                    True,
                    b_m,
                    idx,
                    idom,
                    state_terms,
                    allow_already_pending=allow_pend,
                    true_live=m_true_live,
                )
                if succs is None:
                    ok = False
                    break
                work.extend(succs)

            if ok:
                for op in state_ops:
                    st = op.state
                    if st is not None:
                        op.state = FrameState(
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
                        FrameState(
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
