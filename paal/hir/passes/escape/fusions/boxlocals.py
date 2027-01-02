"""Dead boxed-scalar local elision (`BoxInt`/`BoxFloat` -> `SwapLocal`/`StoreLocal` into cold-only post-store)."""
import typing as ta

from ....ir.graphs import NON_CLOBBERING_TERM_SET
from ....ir.graphs import STATE_TERM_TYPES
from ....ir.graphs import Block
from ....ir.graphs import Graph
from ....ir.graphs import Leave
from ....ir.graphs import dominators
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import Close
from ....ir.ops import Generic
from ....ir.ops import LoadLocal
from ....ir.ops import MaterializeLocal
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Value
from ..common import LOCAL_TOUCH_GENERICS
from ..common import doms
from ..common import is_cold_state_op
from ..common import is_single_kill
from ..common import replace_state_unboxed
from ..common import state_has_ctor_inst


##


def _add_pending_unboxed(
        graph: Graph,
        st: FrameState,
        box: Value,
        raw: Value,
        idx: int,
) -> FrameState:
    st2 = replace_state_unboxed(st, {box: raw})
    if any(pi == idx for pi, _ in st2.pending):
        return st2

    new_pend = tuple(sorted((*st2.pending, (idx, raw)), key=lambda p: p[0]))
    return FrameState(
        st2.instr,
        st2.stack,
        new_pend,
        st2.live,
        st2.drops,
        st2.callee,
    )


def _collect_post_store_blocks(
        idom: ta.Mapping[Block, Block | None],
        b_sw: Block,
) -> set[Block] | None:
    """
    Collect acyclic post-store blocks, requiring every block reachable after `b_sw` to be dominated by `b_sw`
    (so `raw` dominates all cold states and no external edge bypasses the store).
    """

    post_blocks: set[Block] = set()
    pw = list(b_sw.term.successors()) if b_sw.term is not None else []
    while pw:
        nb = pw.pop()
        if nb is b_sw:
            return None
        if nb in post_blocks:
            continue
        if not doms(idom, b_sw, nb):
            return None

        post_blocks.add(nb)
        if nb.term is not None:
            pw.extend(nb.term.successors())

    return post_blocks


def _state_mentions_local(st: FrameState, idx: int) -> bool:
    return (
        any(e.local == idx for e in st.stack) or
        any(pi == idx for pi, _ in st.pending) or
        any(li == idx for li, _ in st.live)
    )


def _validate_box_local_uses(
        order: list[Block],
        b_sw: Block,
        i_sw: int,
        sw: SwapLocal | StoreLocal,
        box: BoxInt | BoxFloat,
        post_blocks: set[Block],
) -> tuple[set[Op], Op | None] | None:
    idx = sw.index
    box_kills: set[Op] = set()
    swap_kill: Op | None = None

    for b in order:
        for phi in b.phis:
            if any(v is box or v is sw for v in phi.incoming):
                return None

        for j, op in enumerate(b.ops):
            if op is box or op is sw:
                continue

            if (
                isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and
                op.index == idx
            ):
                return None

            if isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS:
                return None

            if op.state is not None and _state_mentions_local(op.state, idx):
                return None

            if any(a is box for a in op.args):
                if is_single_kill(op, box):
                    box_kills.add(op)
                else:
                    return None

            elif op.state is not None and any(v is box for v in op.state.values()):
                in_post = b in post_blocks or (b is b_sw and j > i_sw)
                if (
                    not in_post or
                    not is_cold_state_op(op) or
                    state_has_ctor_inst(op.state, box) or
                    any(pv is box for _, pv in op.state.pending) or
                    any(lv is box for _, lv in op.state.live)
                ):
                    return None

            if isinstance(sw, SwapLocal) and any(v is sw for v in op.operands()):
                if swap_kill is None and is_single_kill(op, sw):
                    swap_kill = op
                else:
                    return None

        term = b.term
        if term is None:
            continue

        if (
            isinstance(term, STATE_TERM_TYPES) and
            term.state is not None and
            _state_mentions_local(term.state, idx)
        ):
            return None

        if any(v is sw for v in term.operands()):
            return None

        if any(v is box for v in term.operands()):
            if (
                not isinstance(term, Leave) or
                term.state is None or
                (b is not b_sw and b not in post_blocks) or
                state_has_ctor_inst(term.state, box) or
                any(pv is box for _, pv in term.state.pending) or
                any(lv is box for _, lv in term.state.live)
            ):
                return None

    return box_kills, swap_kill


def _block_post_region_ok(blk: Block, start: int, del_set: set[Op]) -> bool:
    for m in range(start, len(blk.ops)):
        pop = blk.ops[m]
        if pop in del_set:
            continue
        if isinstance(pop, Generic) or (isinstance(pop, Release) and pop.observed):
            return False
        if pop.state is not None and not is_cold_state_op(pop):
            return False

    return blk.term is None or type(blk.term) in NON_CLOBBERING_TERM_SET


def _commit_dead_box_local(
        graph: Graph,
        order: list[Block],
        b_sw: Block,
        i_sw: int,
        box: BoxInt | BoxFloat,
        raw: Value,
        idx: int,
        post_blocks: set[Block],
        del_set: set[Op],
) -> None:
    for m in range(i_sw + 1, len(b_sw.ops)):
        pop = b_sw.ops[m]
        if pop not in del_set and pop.state is not None:
            pop.state = _add_pending_unboxed(graph, pop.state, box, raw, idx)

    if isinstance(b_sw.term, Leave) and b_sw.term.state is not None:
        b_sw.term.state = _add_pending_unboxed(graph, b_sw.term.state, box, raw, idx)

    for pb in post_blocks:
        for pop in pb.ops:
            if pop not in del_set and pop.state is not None:
                pop.state = _add_pending_unboxed(graph, pop.state, box, raw, idx)

        if isinstance(pb.term, Leave) and pb.term.state is not None:
            pb.term.state = _add_pending_unboxed(graph, pb.term.state, box, raw, idx)

    for b in order:
        if any(op in del_set for op in b.ops):
            b.ops = [op for op in b.ops if op not in del_set]


def elide_dead_box_locals(graph: Graph, order: list[Block]) -> bool:
    """
    Elide `BoxInt`/`BoxFloat` -> `SwapLocal`/`StoreLocal` into a never-loaded non-argument local whose post-store
    region is strictly cold-state-only, moving `(local_idx, raw)` into cold `FrameState.pending` and unboxing
    borrowed `&box` stack entries in `FrameState`.
    """

    idom = dominators(order)
    changed = False

    for b_sw in order:
        i_sw = 0
        while i_sw < len(b_sw.ops):
            sw = b_sw.ops[i_sw]
            if (
                not isinstance(sw, (SwapLocal, StoreLocal)) or
                not (graph.argcount <= sw.index < graph.nlocalsplus)
            ):
                i_sw += 1
                continue

            box = sw.args[0]
            if not isinstance(box, (BoxInt, BoxFloat)):
                i_sw += 1
                continue

            raw = box.args[0]
            if raw.rep not in (Rep.INT, Rep.FLOAT):
                i_sw += 1
                continue

            i_box = -1
            for m in range(i_sw):
                if b_sw.ops[m] is box:
                    i_box = m
                    break

            if (
                i_box < 0 or
                any(any(v is box for v in b_sw.ops[m].operands()) for m in range(i_box + 1, i_sw))
            ):
                i_sw += 1
                continue

            post_blocks = _collect_post_store_blocks(idom, b_sw)
            if post_blocks is None:
                i_sw += 1
                continue

            validated = _validate_box_local_uses(order, b_sw, i_sw, sw, box, post_blocks)
            if validated is None:
                i_sw += 1
                continue
            box_kills, swap_kill = validated

            del_set: set[Op] = {box, sw, *box_kills}
            if swap_kill is not None:
                del_set.add(swap_kill)

            if (
                not _block_post_region_ok(b_sw, i_sw + 1, del_set) or
                not all(_block_post_region_ok(pb, 0, del_set) for pb in post_blocks)
            ):
                i_sw += 1
                continue

            _commit_dead_box_local(graph, order, b_sw, i_sw, box, raw, sw.index, post_blocks, del_set)
            changed = True
            i_sw = 0

    if _elide_dead_materialize_locals(graph, order, idom):
        changed = True

    if _elide_same_block_overwritten_box_stores(graph, order):
        changed = True

    return changed


def _elide_dead_materialize_locals(
        graph: Graph,
        order: list[Block],
        idom: dict[Block, Block | None],
) -> bool:
    """
    Elide unused 1-arg `MaterializeLocal(idx, raw)` (`raw` unboxed `INT`/`FLOAT`) when `idx` is never read in the
    post-store region and the post-store region is strictly cold-state-only, keeping `(idx, raw)` in `state.pending`.
    """

    changed = False
    for b_mat in order:
        i_mat = 0
        while i_mat < len(b_mat.ops):
            mat = b_mat.ops[i_mat]
            if (
                not isinstance(mat, MaterializeLocal) or
                len(mat.args) != 1 or
                mat.args[0].rep not in (Rep.INT, Rep.FLOAT) or
                not (graph.argcount <= mat.index < graph.nlocalsplus)
            ):
                i_mat += 1
                continue

            idx = mat.index
            raw = mat.args[0]
            post_blocks = _collect_post_store_blocks(idom, b_mat)
            if post_blocks is None:
                i_mat += 1
                continue

            # `mat` itself must have zero uses anywhere in the graph.
            used = False
            for ob in order:
                if any(v is mat for phi in ob.phis for v in phi.incoming):
                    used = True
                    break
                for oop in ob.ops:
                    if oop is not mat and any(v is mat for v in oop.operands()):
                        used = True
                        break
                if used:
                    break
                if ob.term is not None and any(v is mat for v in ob.term.operands()):
                    used = True
                    break
            if used:
                i_mat += 1
                continue

            # Post-region must be cold-state-only and never read/overwrite local `idx` (nor mention it in stack/live).
            def _post_ok(blk: Block, start: int) -> bool:
                for m in range(start, len(blk.ops)):
                    pop = blk.ops[m]
                    if (
                        isinstance(pop, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and
                        pop.index == idx
                    ):
                        return False
                    if isinstance(pop, Generic):
                        return False
                    if isinstance(pop, Release) and pop.observed:
                        return False
                    if pop.state is not None:
                        if not is_cold_state_op(pop):
                            return False
                        if (
                            any(e.local == idx for e in pop.state.stack) or
                            any(li == idx for li, _ in pop.state.live) or
                            any(pi == idx and pv is not raw for pi, pv in pop.state.pending)
                        ):
                            return False
                term = blk.term
                if term is not None:
                    if type(term) not in NON_CLOBBERING_TERM_SET:
                        return False
                    if isinstance(term, Leave) and term.state is not None:
                        if (
                            any(e.local == idx for e in term.state.stack) or
                            any(li == idx for li, _ in term.state.live) or
                            any(pi == idx and pv is not raw for pi, pv in term.state.pending)
                        ):
                            return False
                return True

            if not _post_ok(b_mat, i_mat + 1) or not all(_post_ok(pb, 0) for pb in post_blocks):
                i_mat += 1
                continue

            for m in range(i_mat + 1, len(b_mat.ops)):
                pop = b_mat.ops[m]
                if pop.state is not None:
                    pop.state = _add_pending_unboxed(graph, pop.state, mat, raw, idx)
            if isinstance(b_mat.term, Leave) and b_mat.term.state is not None:
                b_mat.term.state = _add_pending_unboxed(graph, b_mat.term.state, mat, raw, idx)
            for pb in post_blocks:
                for pop in pb.ops:
                    if pop.state is not None:
                        pop.state = _add_pending_unboxed(graph, pop.state, mat, raw, idx)
                if isinstance(pb.term, Leave) and pb.term.state is not None:
                    pb.term.state = _add_pending_unboxed(graph, pb.term.state, mat, raw, idx)

            del b_mat.ops[i_mat]
            changed = True

    return changed


def _elide_same_block_overwritten_box_stores(graph: Graph, order: list[Block]) -> bool:
    """
    Elide a dead-before-overwrite `BoxInt`/`BoxFloat` -> `StoreLocal`/`SwapLocal` (`sw1`) when a later
    `StoreLocal`/`SwapLocal` (`sw2`) to the same local `idx` appears in the same basic block with no `LoadLocal idx`,
    no `LOCAL_TOUCH_GENERICS`, and only cold-state ops in between. Moves `(idx, raw1)` into the cold `FrameState`s
    between `sw1` and `sw2` so the overwritten intermediate never boxes.
    """

    changed = False
    for blk in order:
        i1 = 0
        while i1 < len(blk.ops):
            sw1 = blk.ops[i1]
            if not isinstance(sw1, (SwapLocal, StoreLocal)):
                i1 += 1
                continue

            box1 = sw1.args[0]
            if not isinstance(box1, (BoxInt, BoxFloat)):
                i1 += 1
                continue

            raw1 = box1.args[0]
            if raw1.rep not in (Rep.INT, Rep.FLOAT):
                i1 += 1
                continue

            idx = sw1.index
            # Find the next same-block overwrite `sw2` to `idx`, ensuring no intervening read/clobber/local-mention.
            i2 = -1
            sw1_close: Op | None = None
            ok = True
            for j in range(i1 + 1, len(blk.ops)):
                op = blk.ops[j]
                if isinstance(sw1, SwapLocal) and isinstance(op, Close) and len(op.args) == 1 and op.args[0] is sw1:
                    if sw1_close is None:
                        sw1_close = op
                        continue
                    ok = False
                    break

                if isinstance(op, (StoreLocal, SwapLocal)) and op.index == idx:
                    i2 = j
                    break

                if isinstance(op, (LoadLocal, MaterializeLocal)) and op.index == idx:
                    ok = False
                    break

                if isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS:
                    ok = False
                    break

                if isinstance(op, Generic) or (isinstance(op, Release) and op.observed):
                    ok = False
                    break

                if op.state is not None:
                    if not is_cold_state_op(op) or _state_mentions_local(op.state, idx):
                        ok = False
                        break

            if not ok or i2 < 0:
                i1 += 1
                continue

            # `sw1` must either be `StoreLocal` (already no-fin) or `SwapLocal` killed strictly by `Close`.
            if isinstance(sw1, SwapLocal) and sw1_close is None:
                i1 += 1
                continue

            # If `sw2` is `SwapLocal`, its returned old value must only be `Close`d (since old0 replaces box1).
            sw2 = blk.ops[i2]
            if isinstance(sw2, SwapLocal):
                sw2_ok = True
                for ob in order:
                    if any(v is sw2 for phi in ob.phis for v in phi.incoming):
                        sw2_ok = False
                        break
                    for oop in ob.ops:
                        if any(v is sw2 for v in oop.operands()):
                            if not (isinstance(oop, Close) and len(oop.args) == 1 and oop.args[0] is sw2):
                                sw2_ok = False
                                break
                    if not sw2_ok:
                        break
                    if ob.term is not None and any(v is sw2 for v in ob.term.operands()):
                        sw2_ok = False
                        break
                if not sw2_ok:
                    i1 += 1
                    continue

            # Verify `box1` and `sw1` have no disallowed uses anywhere in the graph.
            box_kills: set[Op] = set()
            valid = True
            for ob in order:
                if any(v is box1 or v is sw1 for phi in ob.phis for v in phi.incoming):
                    valid = False
                    break
                for oj, oop in enumerate(ob.ops):
                    if oop is box1 or oop is sw1 or oop is sw1_close:
                        continue
                    if any(a is box1 for a in oop.args):
                        if is_single_kill(oop, box1):
                            box_kills.add(oop)
                        else:
                            valid = False
                            break
                    elif oop.state is not None and any(v is box1 for v in oop.state.values()):
                        if not (
                            ob is blk and
                            i1 < oj < i2 and
                            is_cold_state_op(oop) and
                            not state_has_ctor_inst(oop.state, box1) and
                            not any(pv is box1 for _, pv in oop.state.pending) and
                            not any(lv is box1 for _, lv in oop.state.live)
                        ):
                            valid = False
                            break
                    if isinstance(sw1, SwapLocal) and any(v is sw1 for v in oop.operands()):
                        valid = False
                        break
                if not valid:
                    break
                if ob.term is not None and any(v is box1 or v is sw1 for v in ob.term.operands()):
                    valid = False
                    break

            if not valid:
                i1 += 1
                continue

            del_set: set[Op] = {box1, sw1, *box_kills}
            if sw1_close is not None:
                del_set.add(sw1_close)

            for m in range(i1 + 1, i2):
                pop = blk.ops[m]
                if pop not in del_set and pop.state is not None:
                    pop.state = _add_pending_unboxed(graph, pop.state, box1, raw1, idx)

            for ob in order:
                if any(op in del_set for op in ob.ops):
                    ob.ops = [op for op in ob.ops if op not in del_set]

            changed = True
            i1 = 0

    return changed
