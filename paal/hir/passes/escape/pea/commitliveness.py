"""CFG edge splitting, dead box cleanup, and compositional linear SSA liveness cleanup for PEA commit."""
import typing as ta

from ....ir.graphs import STATE_TERM_TYPES
from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.graphs import Return
from ....ir.graphs import Send
from ....ir.graphs import dominators
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import Close
from ....ir.ops import Generic
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.optraits import is_virtual_composite
from ....ir.states import CalleeFrame
from ....ir.states import FrameState
from ....ir.states import StackEntry
from ....ir.values import Value
from ..common import compress_repl
from ..common import compute_rpo
from ..common import is_single_kill
from ..common import replace_state_unboxed
from ..common import term_state_of


if ta.TYPE_CHECKING:
    from .commit import _Committer


##
# CFG edge splitting


def split_edge(graph: Graph, pred: Block, succ: Block) -> Block:
    """Split CFG edge `pred -> succ` by inserting a new jump block, preserving `succ.preds` / `succ.phis` alignment."""

    edge = graph.new_block(note='pea_edge')
    edge.term = Jump(target=succ)
    edge.preds.append(pred)

    # Redirect `pred.term` from `succ` -> `edge` (only the first matching slot if duplicate)
    term = pred.term

    if isinstance(term, Jump):
        if term.target is succ:
            term.target = edge

    elif isinstance(term, Branch):
        if term.then is succ:
            term.then = edge

        elif term.orelse is succ:
            term.orelse = edge

    elif isinstance(term, ForIter):
        if term.exhausted is succ:
            term.exhausted = edge

        elif term.body is succ:
            term.body = edge

    elif isinstance(term, Send):
        if term.finished is succ:
            term.finished = edge

        elif term.yielded is succ:
            term.yielded = edge

    idx = succ.preds.index(pred)
    succ.preds[idx] = edge
    return edge


def ensure_no_critical_preds(graph: Graph, blk: Block) -> dict[Block, Block]:
    """
    Split any predecessor `p` of `blk` with `len(p.successors()) > 1` so `blk` can legally hold `Phi`s.
    Returns `{original_pred: actual_pred_in_blk_preds}`.
    """

    mapping: dict[Block, Block] = {}
    for p in list(blk.preds):
        if len(p.successors()) > 1:
            edge = split_edge(graph, p, blk)
            mapping[p] = edge
        else:
            mapping[p] = p
    return mapping


##
# Stage 6b & Stage 7: dead scalar box cleanup


def _keep_state_boxes(dead: set[Op], state: FrameState, *, exact: bool) -> None:
    """Discard any candidate `Box*` that cannot be unboxed inside `state`."""

    if exact:
        for sv in state.values():
            if isinstance(sv, Op) and sv in dead:
                dead.discard(sv)
        return

    for _, pv in state.pending:
        if isinstance(pv, Op) and pv in dead:
            dead.discard(pv)

    for _, lv in state.live:
        if isinstance(lv, Op) and lv in dead:
            dead.discard(lv)

    for e in state.stack:
        if e.local is not None and isinstance(e.value, Op) and e.value in dead:
            dead.discard(e.value)

    cf = state.callee
    while cf is not None:
        if isinstance(cf.ctor_inst, Op) and cf.ctor_inst in dead:
            dead.discard(cf.ctor_inst)
        cf = cf.parent


def cleanup_scalar_box_loads(
        cm: _Committer,
        scalar_box_loads: dict[Op, tuple[Block, Value, bool]],
) -> None:
    """Delete `BoxInt`/`BoxFloat`/`BoxBool` emitted for `LoadField` of a scalar if all real uses were unboxed."""

    if not scalar_box_loads:
        return

    order = compute_rpo(cm._g)  # noqa: SLF001
    box_to_raw: dict[Op, tuple[Value, bool]] = {}
    stolen_loads = cm._plan.stolen_scalar_box_loads  # noqa: SLF001
    for orig_lf, (_, raw_v, is_borrowed) in scalar_box_loads.items():
        bx = cm._repl.get(orig_lf)  # noqa: SLF001
        if isinstance(bx, (BoxInt, BoxFloat, BoxBool)):
            box_to_raw[bx] = (cm._resolve(raw_v), is_borrowed or orig_lf in stolen_loads)  # noqa: SLF001
    if not box_to_raw:
        return

    # Count non-kill, non-cold-state uses of each `bx`
    dead_boxes: set[Op] = set(box_to_raw.keys())
    box_kills: dict[Op, list[Op]] = {bx: [] for bx in box_to_raw}
    multi_rel_strips: dict[Op, list[Op]] = {bx: [] for bx in box_to_raw}

    for b in order:
        for phi in b.phis:
            for v in phi.incoming:
                if isinstance(v, Op) and v in dead_boxes:
                    dead_boxes.discard(v)

        for op in b.ops:
            for a in op.args:
                if isinstance(a, Op) and a in dead_boxes:
                    if is_single_kill(op, a):
                        box_kills[a].append(op)

                    elif (
                        isinstance(op, Release) and
                        not op.observed and
                        (op.state is None or not any(sv is a for sv in op.state.values()))
                    ):
                        multi_rel_strips[a].append(op)

                    else:
                        dead_boxes.discard(a)

            if op.state is not None:
                _keep_state_boxes(
                    dead_boxes,
                    op.state,
                    exact=isinstance(op, Generic) or (isinstance(op, Release) and op.observed),
                )

        if b.term is not None:
            if isinstance(b.term, Leave):
                if b.term.state is not None:
                    _keep_state_boxes(dead_boxes, b.term.state, exact=False)
            else:
                for v in b.term.operands():
                    if isinstance(v, Op) and v in dead_boxes:
                        dead_boxes.discard(v)

    # Any surviving `Box*` from a `borrowed=True` read or stolen virtual capture has no Close/Release ->
    # manage via `_owned_captures`.
    for bx, (_, needs_close) in box_to_raw.items():
        if needs_close and bx not in dead_boxes:
            cm._owned_captures.add(bx)  # noqa: SLF001

    if not dead_boxes:
        return

    to_delete: set[Op] = set(dead_boxes)
    rels_to_strip: dict[Op, set[Op]] = {}
    for bx in dead_boxes:
        cm._state_unbox_repl[bx] = box_to_raw[bx][0]  # noqa: SLF001
        to_delete.update(box_kills[bx])
        for rop in multi_rel_strips[bx]:
            rels_to_strip.setdefault(rop, set()).add(bx)

    for rop, strip_set in rels_to_strip.items():
        rop.args = [a for a in rop.args if a not in strip_set]
        if not rop.args:
            to_delete.add(rop)

    for b in order:
        if any(op in to_delete for op in b.ops):
            b.ops = [op for op in b.ops if op not in to_delete]


def cleanup_dead_unwrapped_boxes(cm: _Committer) -> None:
    """Delete original `BoxInt`/`BoxFloat`/`BoxBool` ops unwrapped by active virtual objects if no real uses remain."""

    cands: dict[Op, Value] = {}
    for vid in cm._plan.active_vids:  # noqa: SLF001
        for _, bx in cm._plan.unwrapped_boxes.get(vid, ()):  # noqa: SLF001
            if isinstance(bx, (BoxInt, BoxFloat, BoxBool)):
                cands[bx] = cm._resolve(bx.args[0])  # noqa: SLF001
    if not cands:
        return

    order = compute_rpo(cm._g)  # noqa: SLF001
    dead: set[Op] = set(cands.keys())
    kills: dict[Op, list[Op]] = {bx: [] for bx in cands}

    for b in order:
        for phi in b.phis:
            for v in phi.incoming:
                if isinstance(v, Op) and v in dead:
                    dead.discard(v)

        for op in b.ops:
            for a in op.args:
                if isinstance(a, Op) and a in dead:
                    if is_single_kill(op, a):
                        kills[a].append(op)
                    else:
                        dead.discard(a)

            if op.state is not None:
                _keep_state_boxes(
                    dead,
                    op.state,
                    exact=isinstance(op, Generic) or (isinstance(op, Release) and op.observed),
                )

        if b.term is not None:
            if isinstance(b.term, Leave):
                if b.term.state is not None:
                    _keep_state_boxes(dead, b.term.state, exact=False)
            else:
                for v in b.term.operands():
                    if isinstance(v, Op) and v in dead:
                        dead.discard(v)

    if not dead:
        return

    to_del: set[Op] = set(dead)
    for bx in dead:
        cm._state_unbox_repl[bx] = cands[bx]  # noqa: SLF001
        to_del.update(kills[bx])

    for b in order:
        if any(op in to_del for op in b.ops):
            b.ops = [op for op in b.ops if op not in to_del]

    if cm._state_unbox_repl:  # noqa: SLF001
        compress_repl(cm._state_unbox_repl)  # noqa: SLF001
        for b in order:
            for op in b.ops:
                if op.state is not None:
                    op.state = replace_state_unboxed(op.state, cm._state_unbox_repl)  # noqa: SLF001

            ts = term_state_of(b.term)
            if ts is not None and isinstance(b.term, STATE_TERM_TYPES):
                b.term.state = replace_state_unboxed(ts, cm._state_unbox_repl)  # noqa: SLF001


##
# Stage 8: compositional linear SSA liveness cleanup for owned captures


def _collect_owned_uses(owned: set[Value], vals: ta.Iterable[Value]) -> set[Value]:
    res: set[Value] = set()
    stack = list(vals)
    seen_vr: set[Value] = set()
    while stack:
        v = stack.pop()
        if v in owned:
            res.add(v)
        elif is_virtual_composite(v) and v not in seen_vr:
            seen_vr.add(v)
            stack.extend(v.args)
    return res


def _resumed_block_of(st: FrameState | None, live_in: dict[Block, set[Value]]) -> Block | None:
    if st is None or st.callee is None:
        return None
    rblk = ta.cast(Block, st.callee.chain()[0].resumed)
    return rblk if rblk in live_in else None


def _compute_owned_liveness(
        cm: _Committer,
        order: list[Block],
        owned: set[Value],
        def_blk: dict[Value, Block],
) -> tuple[dict[Block, set[Value]], dict[Block, set[Value]]]:
    live_in: dict[Block, set[Value]] = {b: set() for b in order}
    live_out: dict[Block, set[Value]] = {b: set() for b in order}

    changed = True
    while changed:
        changed = False
        for b in reversed(order):
            out_s: set[Value] = set()
            for s in b.successors():
                if s not in live_in:
                    continue

                out_s.update(live_in[s])
                if s.phis and b in s.preds:
                    pi = s.preds.index(b)
                    for phi in s.phis:
                        inc = phi.incoming[pi]
                        if inc in owned:
                            out_s.add(inc)

            # A leaving/spliced terminator inside a spliced body (`state.callee is not None`) resumes at
            # `outermost.resumed` on normal interpreter finish rather than exiting the outer function: keep
            # any outer-live owned capture needed at `outermost.resumed` live through this block so it is not
            # prematurely `Close`d before leaving (and instead rides in `term.state.drops`, where
            # `resuming._split_drops` keeps it alive on normal resume and closes it only on `raised`/`fo_leave`).
            ts_rblk = _resumed_block_of(term_state_of(b.term), live_in)
            if ts_rblk is not None:
                out_s.update(live_in[ts_rblk])

            out_s = {v for v in out_s if cm._doms(def_blk[v], b)}  # noqa: SLF001

            cur = set(out_s)
            if b.term is not None:
                cur.update(_collect_owned_uses(owned, b.term.operands()))

            for op in reversed(b.ops):
                if op in owned:
                    cur.discard(op)
                cur.update(_collect_owned_uses(owned, op.operands()))
                op_rblk = _resumed_block_of(op.state, live_in)
                if op_rblk is not None:
                    cur.update(live_in[op_rblk])

            for phi in b.phis:
                if phi in owned:
                    cur.discard(phi)

            cur = {v for v in cur if cm._doms(def_blk[v], b)}  # noqa: SLF001

            if out_s != live_out[b] or cur != live_in[b]:
                live_out[b] = out_s
                live_in[b] = cur
                changed = True

    return live_in, live_out


def _promote_callee_dups(cf: CalleeFrame | None, drop_set: set[Value]) -> CalleeFrame | None:
    if cf is None:
        return None

    new_parent = _promote_callee_dups(cf.parent, drop_set)
    changed_cf = new_parent is not cf.parent
    new_cstack = tuple(
        StackEntry(e.value, e.owned, e.local, True)
        if (e.value in drop_set and not e.owned and not e.dup) else e
        for e in cf.stack
    )
    if new_cstack != cf.stack:
        changed_cf = True
    if not changed_cf:
        return cf

    return CalleeFrame(
        cf.func,
        cf.instr,
        cf.locals,
        new_cstack,
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        new_parent,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def _owned_on_state(st: FrameState) -> set[Value]:
    # Values already owned by a Python stack slot (caller or any spliced callee) MUST NOT also be added
    # to `state.drops`: on a leave before the stealing capture (e.g. virtual `BuildTuple`), the interpreter
    # stack already owns the value's single refcount, so dropping it too would double-free it.
    out = {e.value for e in st.stack if e.owned}
    cf = st.callee
    while cf is not None:
        for e in cf.stack:
            if e.owned:
                out.add(e.value)
        cf = cf.parent
    return out


def _add_drops_to_state(state: FrameState, add_d: list[Value]) -> FrameState:
    add_d_set = set(add_d)
    # If a dropped owned capture is also borrowed on `state.stack` (caller or spliced callee),
    # promote that stack entry to `dup=True` so `_leave` dups it BEFORE `drops` closes it.
    new_stack = tuple(
        StackEntry(e.value, e.owned, e.local, True)
        if (e.value in add_d_set and not e.owned and not e.dup) else e
        for e in state.stack
    )
    new_callee = _promote_callee_dups(state.callee, add_d_set)
    return FrameState(
        state.instr,
        new_stack,
        state.pending,
        state.live,
        (*state.drops, *add_d),
        new_callee,
    )


def close_owned_captures(cm: _Committer) -> None:
    """
    Compositional linear SSA liveness cleanup for synthetic owned REF `Phi`s/captures:
    - Adds each live owned capture to `state.drops` on top-level leaving ops/terminators inside its live range.
    - Transitively treats `VirtualRecord`/`VirtualTuple` operands inside `FrameState`s as uses of those leaving ops
      so a capture is NEVER closed before a leaving op that may materialize it.
    - Inserts `Close(v)` at the exact point `v` transitions from live to dead (including `Branch`/`ForIter` edges
      where `v` dies on one outgoing edge, splitting critical edges automatically).
    """

    g = cm._g  # noqa: SLF001
    order = compute_rpo(g)
    owned = {v for v in cm._owned_captures if not cm._is_always_alive_ref(v)}  # noqa: SLF001
    if not owned:
        return
    cm._idom = dominators(order)  # noqa: SLF001

    def_blk: dict[Value, Block] = {}
    for b in order:
        for phi in b.phis:
            if phi in owned:
                def_blk[phi] = b
        for op in b.ops:
            if op in owned:
                def_blk[op] = b

    owned &= set(def_blk.keys())
    if not owned:
        return

    live_in, live_out = _compute_owned_liveness(cm, order, owned, def_blk)

    edge_closes: list[tuple[Block, Block, list[Value]]] = []
    for b in order:
        # Find last use index in `b` for each owned value live in `b` that is NOT in `live_out[b]`
        last_use: dict[Value, int] = {}
        for j, op in enumerate(b.ops):
            for v in _collect_owned_uses(owned, op.operands()):
                last_use[v] = j

            op_rblk = _resumed_block_of(op.state, live_in)
            if op_rblk is not None:
                for v in live_in[op_rblk]:
                    if cm._doms(def_blk[v], b):  # noqa: SLF001
                        last_use[v] = j

        term_uses = _collect_owned_uses(owned, b.term.operands()) if b.term is not None else set()

        cur_live = set(live_in[b]) | {p for p in b.phis if p in owned}
        new_ops: list[Op] = []
        for j, op in enumerate(b.ops):
            # Add currently live owned refs to leaving op's `state.drops` (including spliced ops)
            if op.state is not None and cur_live:
                rel_args = set(op.args) if isinstance(op, Release) else ()
                owned_on_st = _owned_on_state(op.state)
                add_d = [
                    v
                    for v in cur_live
                    if (
                        v not in op.state.drops and
                        v is not op and
                        v not in rel_args and
                        v not in owned_on_st
                    )
                ]
                if add_d:
                    op.state = _add_drops_to_state(op.state, add_d)

            new_ops.append(op)
            if op in owned:
                cur_live.add(op)

            # Owned refs explicitly consumed by `release_dtors` at `op` retire here without an extra `Close`
            if op in cm._consumed_at_op:  # noqa: SLF001
                cur_live.difference_update(cm._consumed_at_op[op])  # noqa: SLF001

            # Close any owned ref whose last use was <= j and is NOT live_out and NOT used by `term`
            for v in list(cur_live):
                if v not in live_out[b] and v not in term_uses and last_use.get(v, -1) <= j:
                    new_ops.append(ta.cast(Op, g.add(Close(args=[v]))))
                    cur_live.discard(v)

        # Handle terminator drops and outgoing-edge transitions
        term = b.term
        if isinstance(term, (Leave, Raise, ForIter)) and cur_live:
            owned_on_tst = _owned_on_state(term.state)
            add_td = [
                v
                for v in cur_live
                if v not in term.state.drops and v not in owned_on_tst
            ]
            if add_td:
                term.state = _add_drops_to_state(term.state, add_td)

        if isinstance(term, Return):
            for v in list(cur_live):
                if v is term.value:
                    if not term.owned:
                        term.owned = True
                    cur_live.discard(v)
                else:
                    new_ops.append(ta.cast(Op, g.add(Close(args=[v]))))
                    cur_live.discard(v)

        elif isinstance(term, Jump):
            s = term.target
            xf: ta.AbstractSet[Value] = cm._transferred_on_edge.get((b, s), frozenset())  # noqa: SLF001
            s_in: ta.AbstractSet[Value] = live_in.get(s, frozenset())
            s_phi_uses: set[Value] = set()
            if s.phis and b in s.preds:
                pi = s.preds.index(b)
                s_phi_uses = {phi.incoming[pi] for phi in s.phis if phi.incoming[pi] in owned}

            for v in list(cur_live):
                if v not in s_in and v not in xf and v not in s_phi_uses:
                    new_ops.append(ta.cast(Op, g.add(Close(args=[v]))))
                    cur_live.discard(v)

        elif isinstance(term, (Branch, ForIter, Send)) and cur_live:
            for s in set(term.successors()):
                xf_s: ta.AbstractSet[Value] = cm._transferred_on_edge.get((b, s), frozenset())  # noqa: SLF001
                s_in_s: ta.AbstractSet[Value] = live_in.get(s, frozenset())
                s_phi_s: set[Value] = set()
                if s.phis and b in s.preds:
                    pi_s = s.preds.index(b)
                    s_phi_s = {phi.incoming[pi_s] for phi in s.phis if phi.incoming[pi_s] in owned}

                dying = [v for v in cur_live if v not in s_in_s and v not in xf_s and v not in s_phi_s]
                if dying:
                    edge_closes.append((b, s, dying))

        b.ops = new_ops

    # Emit per-edge `Close` ops on multi-successor edges where an owned capture died on one arm
    for b, s, dying in edge_closes:
        if s.ops and isinstance(s.ops[0], Resumed):
            # Never emit a fake-edge `Close` into a `Resumed` block (`Branch(True) -> Resumed` is never taken;
            # any live owned capture inside the spliced body is already closed via `op.state.drops` on leave,
            # and `Resumed` must remain `s.ops[0]`).
            continue

        if len(s.preds) == 1 and s.preds[0] is b:
            prefix_c = [ta.cast(Op, g.add(Close(args=[v]))) for v in dying]
            s.ops = prefix_c + s.ops
        else:
            eb = split_edge(g, b, s)
            eb.ops = [ta.cast(Op, g.add(Close(args=[v]))) for v in dying]
