"""
Local non-escaping `list[int]` unboxing (`BuildList` -> `BuildIntList` / `IntListAppend` / `IntListItem` /
`IntListStore` / `IntListLen`).

Converts a function-private `BuildList` whose elements are all compact s59 `int`s and whose uses are confined to
`ListAppend`, `StoreListInt` (discarded old value), `Item(list, ...)` (non-landing), `Length(list)`, guards,
kills, and at most one never-loaded non-argument local variable into a stack-resident 64-element `RawIntList`
(spilling to `PyMem_Malloc` above 64 elements).

When the local variable remains live across an enclosing loop back-edge to the `BuildList` site (e.g. a per-iteration
buffer reassigned on every outer-loop pass), uses standard IDF SSA phi placement with a 2-slot ping-pong buffer
(`slot` / `alt_slot`) so the previous iteration's list stays intact for cold deopts while the new list is built.
"""
import typing as ta

from .....opinfo.intrinsics import StoreLocal as IntrinsicStoreLocal
from .....utils import check
from ....ir.graphs import STATE_TERM_TYPES
from ....ir.graphs import Block
from ....ir.graphs import Dispatch
from ....ir.graphs import Graph
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.graphs import Send
from ....ir.graphs import Yield
from ....ir.graphs import dominates
from ....ir.graphs import dominators
from ....ir.ops import BackEdge
from ....ir.ops import BoxInt
from ....ir.ops import BuildIntList
from ....ir.ops import BuildList
from ....ir.ops import Call
from ....ir.ops import CallBound
from ....ir.ops import CallC
from ....ir.ops import CallEx
from ....ir.ops import CallKnown
from ....ir.ops import Const
from ....ir.ops import ConstInt
from ....ir.ops import Generic
from ....ir.ops import GuardNonNull
from ....ir.ops import GuardType
from ....ir.ops import IntListAppend
from ....ir.ops import IntListItem
from ....ir.ops import IntListLen
from ....ir.ops import IntListStore
from ....ir.ops import Item
from ....ir.ops import Length
from ....ir.ops import ListAppend
from ....ir.ops import LoadLocal
from ....ir.ops import MaterializeLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import StoreListInt
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.ops import UnboxInt
from ....ir.ops import is_exact_i64_val
from ....ir.ops import is_s59_int
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.states import StackEntry
from ....ir.values import Phi
from ....ir.values import Value
from ..common import LOCAL_TOUCH_GENERICS
from ..common import is_cold_state_op
from ..common import is_single_kill
from ..common import replace_state_unboxed
from ..common import state_has_ctor_inst


##


MAX_RAW_INT_LIST_SLOTS: int = 6
_RAW_INT_LIST_INLINE_CAP: int = 64


def _extract_s59_int_arg(v: Value) -> tuple[Value | None, int | None] | None:
    """Return `(raw_int_val, None)` for `BoxInt(s59)` or `(None, const_int)` for `Const(s59)`, else `None`."""

    if isinstance(v, BoxInt) and v.args[0].rep is Rep.INT and not is_exact_i64_val(v.args[0]):
        return v.args[0], None
    if isinstance(v, Const) and is_s59_int(v.obj):
        return None, int(v.obj)
    return None


def _state_mentions_local(st: FrameState, idx: int) -> bool:
    return (
        any(e.local == idx for e in st.stack) or
        any(pi == idx for pi, _ in st.pending) or
        any(li == idx for li, _ in st.live)
    )


def _op_allows_pending(op: Op) -> bool:
    if isinstance(op, Release) and op.observed:
        return False
    if isinstance(op, Generic):
        return op.instr.opinfo.name == 'JUMP_BACKWARD' or (
            op.instr.opinfo.control == 'next' and
            op.state is not None and
            op.state.callee is None and
            not any(isinstance(s, IntrinsicStoreLocal) for s in op.instr.opinfo.recipe)
        )
    return True


def _add_pending_ref(st: FrameState, idx: int, v_il: Value) -> FrameState:
    if any(pi == idx for pi, _ in st.pending):
        return st
    new_pend = tuple(sorted((*st.pending, (idx, v_il)), key=lambda p: p[0]))
    return FrameState(st.instr, st.stack, new_pend, st.live, st.drops, st.callee)


def _replace_borrowed_in_state(st: FrameState, target: Value, raw: Value) -> FrameState:
    if not any(e.value is target and not e.owned and not e.dup and e.local is None for e in st.stack):
        return st
    return FrameState(
        st.instr,
        tuple(
            StackEntry(raw, False, None, False)
            if (e.value is target and not e.owned and not e.dup and e.local is None) else e
            for e in st.stack
        ),
        st.pending,
        st.live,
        st.drops,
        st.callee,
    )


def _dominance_frontiers(
        order: list[Block],
        idom: dict[Block, Block | None],
) -> dict[Block, set[Block]]:
    in_order = set(order)
    df: dict[Block, set[Block]] = {b: set() for b in order}
    for b in order:
        valid_preds = [p for p in b.preds if p in in_order]
        if len(valid_preds) < 2:
            continue
        ib = idom.get(b)
        for p in valid_preds:
            runner: Block | None = p
            while runner is not None and runner is not ib:
                df[runner].add(b)
                runner = idom.get(runner)
    return df


def _iterated_df(seed: Block, df: dict[Block, set[Block]]) -> set[Block]:
    idf: set[Block] = set()
    work: list[Block] = [seed]
    while work:
        cur = work.pop()
        for y in df.get(cur, ()):
            if y not in idf:
                idf.add(y)
                work.append(y)
    return idf


def _reachable_from_succs(start: Block) -> set[Block]:
    seen: set[Block] = set()
    work: list[Block] = list(start.successors())
    while work:
        b = work.pop()
        if b in seen:
            continue
        seen.add(b)
        work.extend(b.successors())
    return seen


def _find_or_insert_null(graph: Graph, start_blk: Block) -> Value:
    for op in start_blk.ops:
        if isinstance(op, Null):
            return op
    nv = ta.cast(Op, graph.add(Null()))
    start_blk.ops.insert(0, nv)
    return nv


def _unbox_one_build_list(
        graph: Graph,
        order: list[Block],
        idom: dict[Block, Block | None],
        df: dict[Block, set[Block]],
        start_blk: Block,
        b_def: Block,
        bl: BuildList,
        next_slot: int,
) -> int:
    """Try to unbox `bl`. Returns number of slots consumed (`0` if rejected, `1` single, `2` ping-pong)."""

    if len(bl.args) > _RAW_INT_LIST_INLINE_CAP:
        return 0
    if not dominates(idom, start_blk, b_def):
        return 0

    init_specs: list[tuple[Value | None, int | None]] = []
    for a in bl.args:
        spec = _extract_s59_int_arg(a)
        if spec is None:
            return 0
        init_specs.append(spec)

    # Scan all uses of `bl` across `order`.
    append_ops: dict[Op, tuple[Value | None, int | None]] = {}
    store_ops: dict[StoreListInt, tuple[Value | None, int | None, Op | None]] = {}
    item_ops: list[Item] = []
    len_ops: list[Length] = []
    kill_ops: set[Op] = set()
    fold_guards: set[Op] = set()
    sw_op: SwapLocal | StoreLocal | None = None
    b_sw: Block | None = None
    i_sw: int = -1

    # Also build use lists to inspect `StoreListInt`, `SwapLocal`, and `Item` consumers cleanly.
    op_arg_users: dict[Value, list[Op]] = {}
    phi_used: set[Value] = set()
    term_nonstate_used: set[Value] = set()

    for b in order:
        for phi in b.phis:
            for iv in phi.incoming:
                phi_used.add(iv)
        for op in b.ops:
            for a in op.args:
                op_arg_users.setdefault(a, []).append(op)
        if b.term is not None:
            tst = getattr(b.term, 'state', None)
            st_set: set[Value] = set(tst.values()) if tst is not None else set()
            for v in b.term.operands():
                if v not in st_set:
                    term_nonstate_used.add(v)

    if bl in phi_used or bl in term_nonstate_used:
        return 0

    for b in order:
        for j, op in enumerate(b.ops):
            if op is bl:
                continue

            if op.state is not None:
                st = op.state
                if (
                    any(dv is bl for dv in st.drops) or
                    any(pv is bl for _, pv in st.pending) or
                    any(lv is bl for _, lv in st.live) or
                    state_has_ctor_inst(st, bl) or
                    any(e.value is bl and (e.dup or e.local is not None) for e in st.stack)
                ):
                    return 0

            if not any(a is bl for a in op.args):
                continue

            if isinstance(op, ListAppend):
                if op.args[0] is not bl or op.args[1] is bl:
                    return 0
                spec = _extract_s59_int_arg(op.args[1])
                if spec is None:
                    return 0
                append_ops[op] = spec

            elif isinstance(op, StoreListInt):
                if len(op.args) != 3 or op.args[0] is not bl or op.args[2] is bl:
                    return 0
                spec = _extract_s59_int_arg(op.args[2])
                if spec is None:
                    return 0
                if op in phi_used or op in term_nonstate_used:
                    return 0
                s_users = op_arg_users.get(op, [])
                old_kill: Op | None = None
                if len(s_users) == 1 and is_single_kill(s_users[0], op):
                    old_kill = s_users[0]
                elif s_users:
                    return 0
                # Ensure old value is not referenced in any FrameState.
                for ob in order:
                    for oop in ob.ops:
                        if oop is not old_kill and oop.state is not None and any(v is op for v in oop.state.values()):
                            return 0
                    if ob.term is not None:
                        otst = getattr(ob.term, 'state', None)
                        if otst is not None and any(v is op for v in otst.values()):
                            return 0
                store_ops[op] = (spec[0], spec[1], old_kill)

            elif isinstance(op, Item):
                if op.kind is not list or len(op.args) != 2 or op.args[0] is not bl or op.landing is not None:
                    return 0
                item_ops.append(op)

            elif isinstance(op, Length):
                if op.kind is not list or op.args[0] is not bl:
                    return 0
                len_ops.append(op)

            elif isinstance(op, GuardType) and op.cls is list and op.args[0] is bl:
                fold_guards.add(op)

            elif isinstance(op, GuardNonNull) and op.args[0] is bl:
                fold_guards.add(op)

            elif is_single_kill(op, bl):
                kill_ops.add(op)

            elif isinstance(op, (SwapLocal, StoreLocal)) and op.args[0] is bl:
                if sw_op is not None:
                    return 0
                sw_op = op
                b_sw = b
                i_sw = j

            else:
                return 0

        if b.term is not None:
            tst = getattr(b.term, 'state', None)
            if tst is not None:
                if (
                    any(dv is bl for dv in tst.drops) or
                    any(pv is bl for _, pv in tst.pending) or
                    any(lv is bl for _, lv in tst.live) or
                    state_has_ctor_inst(tst, bl) or
                    any(e.value is bl and (e.dup or e.local is not None) for e in tst.stack)
                ):
                    return 0

    # Must actually do something useful (at least one list op or non-empty init).
    if not (append_ops or store_ops or item_ops or len_ops or init_specs):
        return 0

    # Validate local slot if `sw_op` is present, and plan SSA phi placement for local `k`.
    sw_kill: Op | None = None
    k_idx: int = -1
    idf: set[Block] = set()
    post_store: set[Block] = set()
    is_ping_pong = False
    n_slots_needed = 1

    if sw_op is not None:
        b_sw = check.not_none(b_sw)
        k_idx = sw_op.index
        if not (graph.argcount <= k_idx < graph.nlocalsplus):
            return 0
        if not dominates(idom, b_def, b_sw):
            return 0

        if isinstance(sw_op, SwapLocal):
            if sw_op in phi_used or sw_op in term_nonstate_used:
                return 0
            sw_users = op_arg_users.get(sw_op, [])
            if len(sw_users) == 1 and is_single_kill(sw_users[0], sw_op):
                sw_kill = sw_users[0]
            elif sw_users:
                return 0
            for ob in order:
                for oop in ob.ops:
                    if oop is not sw_kill and oop.state is not None and any(v is sw_op for v in oop.state.values()):
                        return 0
                if ob.term is not None:
                    otst = getattr(ob.term, 'state', None)
                    if otst is not None and any(v is sw_op for v in otst.values()):
                        return 0

        post_store = _reachable_from_succs(b_sw)
        idf = _iterated_df(b_sw, df)

        # Local `k_idx` must have zero LoadLocal, zero other writes, zero LOCAL_TOUCH_GENERICS, and zero mentions
        # in any FrameState anywhere in the graph - EXCEPT earlier in the same non-loop block `b_sw` when `sw_op`
        # is a `StoreLocal` (e.g. PEA-sunk `VirtualList` pending entries before `BuildList` + `StoreLocal`).
        for b in order:
            for j, op in enumerate(b.ops):
                if op is sw_op:
                    continue
                if isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal)) and op.index == k_idx:
                    return 0
                if isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS:
                    return 0
                if op.state is not None and _state_mentions_local(op.state, k_idx):
                    if not (b is b_sw and j < i_sw and b_sw not in post_store and isinstance(sw_op, StoreLocal)):
                        return 0
            if b.term is not None and isinstance(b.term, STATE_TERM_TYPES):
                tst = b.term.state
                if tst is not None and _state_mentions_local(tst, k_idx):
                    return 0
        # Ensure every IDF block can legally host a Phi (no critical edges) and is dominated by start_blk.
        in_order = set(order)
        for yb in idf:
            if not dominates(idom, start_blk, yb):
                return 0
            if any(len(p.successors()) != 1 for p in yb.preds if p in in_order):
                return 0

        # Determine whether local `k_idx` is still live at `b_def` (ping-pong needed).
        is_ping_pong = (b_def in post_store) or (b_def is b_sw and b_def in post_store)
        n_slots_needed = 2 if is_ping_pong else 1

        # Verify every op/term that will receive `(k_idx, k_val)` in `state.pending` legally accepts `pending`.
        pending_blocks = post_store | {b_sw}
        for pb in pending_blocks:
            start_j = (i_sw + 1) if (pb is b_sw and pb not in post_store) else 0
            for j in range(start_j, len(pb.ops)):
                pop = pb.ops[j]
                if pop is sw_op or pop is sw_kill or pop in kill_ops or pop in fold_guards:
                    continue
                if pop.state is not None and not _op_allows_pending(pop):
                    return 0
                if pb.loop and isinstance(pop, (Call, CallKnown, CallBound, CallEx, CallC, Generic)):
                    return 0
            if isinstance(pb.term, (Raise, Yield, Send)):
                return 0

    if next_slot + n_slots_needed > MAX_RAW_INT_LIST_SLOTS:
        return 0

    # Plan rewriting for each `Item(list, bl, idx)`: check whether it needs a `BoxInt` for any non-UnboxInt REF use
    # or any exact-frame (non-cold-state) FrameState mention.
    item_set = set(item_ops)
    exact_state_items: set[Value] = set()
    for b in order:
        for op in b.ops:
            if op.state is not None and not is_cold_state_op(op):
                for sv in op.state.values():
                    if sv in item_set:
                        exact_state_items.add(sv)
        if b.term is not None and not isinstance(b.term, Leave):
            tst = getattr(b.term, 'state', None)
            if tst is not None:
                for sv in tst.values():
                    if sv in item_set:
                        exact_state_items.add(sv)

    item_plans: dict[Item, tuple[list[UnboxInt], list[Op], bool]] = {}
    for it in item_ops:
        if it in phi_used or it in term_nonstate_used or it in exact_state_items:
            need_box = True
            unboxes: list[UnboxInt] = []
            it_kills: list[Op] = []
        else:
            unboxes = []
            it_kills = []
            need_box = False
            for u in op_arg_users.get(it, []):
                if isinstance(u, UnboxInt) and u.args[0] is it:
                    unboxes.append(u)
                elif is_single_kill(u, it):
                    it_kills.append(u)
                else:
                    need_box = True
        item_plans[it] = (unboxes, it_kills, need_box)

    # All checks passed! Commit the transformation.
    null_v: Value | None = None
    phi_k: dict[Block, Phi] = {}
    k_val_in: dict[Block, Value] = {}
    k_val_out: dict[Block, Value] = {}

    if sw_op is not None:
        b_sw = check.not_none(b_sw)
        null_v = _find_or_insert_null(graph, start_blk)
        in_order = set(order)
        for yb in idf:
            ph = ta.cast(Phi, graph.add(Phi(incoming=[null_v for _ in yb.preds], rep=Rep.REF)))
            yb.phis.append(ph)
            phi_k[yb] = ph

    slot0 = next_slot
    slot1 = (next_slot + 1) if is_ping_pong else -1

    # Helper to emit a ConstInt right before `op` when an element is a `Const(s59)`.
    def _materialize_int_arg(
            spec: tuple[Value | None, int | None],
            emit_into: list[Op],
    ) -> Value:
        raw_v, cval = spec
        if raw_v is not None:
            return raw_v
        ci = ta.cast(Op, graph.add(ConstInt(value=check.not_none(cval))))
        emit_into.append(ci)
        return ci

    # Create the `BuildIntList` op (args wired below once `k_val_in[b_def]` is known).
    v_il = ta.cast(BuildIntList, graph.add(BuildIntList(slot=slot0, alt_slot=slot1, args=[])))

    if sw_op is not None:
        b_sw = check.not_none(b_sw)
        null_v = check.not_none(null_v)
        # Compute `k_val_in` / `k_val_out` in dominator preorder (RPO order guarantees idom before child).
        for b in order:
            if b is start_blk or not dominates(idom, start_blk, b):
                k_val_in[b] = null_v
            elif b in phi_k:
                k_val_in[b] = phi_k[b]
            else:
                parent = idom.get(b)
                k_val_in[b] = k_val_out[parent] if (parent is not None and parent in k_val_out) else null_v
            k_val_out[b] = v_il if b is b_sw else k_val_in[b]

        in_order = set(order)
        for yb, ph in phi_k.items():
            ph.incoming = [k_val_out[p] if (p in in_order and p in k_val_out) else null_v for p in yb.preds]

    # Collect ops to delete and replacements to apply.
    del_ops: set[Op] = set(kill_ops) | set(fold_guards)
    if sw_op is not None:
        del_ops.add(sw_op)
    if sw_kill is not None:
        del_ops.add(sw_kill)
    for _, _, old_k in store_ops.values():
        if old_k is not None:
            del_ops.add(old_k)

    repl: dict[Value, Value] = {bl: v_il}
    unbox_state_repl: dict[Value, Value] = {}
    borrowed_state_repl: dict[Value, Value] = {}
    before_sw_ops: set[Op] = set()

    for b in order:
        new_ops: list[Op] = []
        seen_sw = b is not b_sw
        for op in b.ops:
            if op is sw_op:
                seen_sw = True
                continue
            if op in del_ops:
                continue

            start_len = len(new_ops)
            if op is bl:
                bl_args: list[Value] = []
                if is_ping_pong:
                    check.not_none(null_v)
                    bl_args.append(k_val_in[b_def])
                for spec in init_specs:
                    bl_args.append(_materialize_int_arg(spec, new_ops))
                v_il.args = bl_args
                new_ops.append(v_il)

            elif op in append_ops:
                raw_v = _materialize_int_arg(append_ops[op], new_ops)
                new_ops.append(ta.cast(Op, graph.add(IntListAppend(args=[v_il, raw_v]))))

            elif isinstance(op, StoreListInt) and op in store_ops:
                raw_spec = store_ops[op]
                raw_v = _materialize_int_arg((raw_spec[0], raw_spec[1]), new_ops)
                new_ops.append(ta.cast(Op, graph.add(IntListStore(
                    args=[v_il, op.args[1], raw_v],
                    state=op.state,
                ))))

            elif isinstance(op, Item) and op in item_plans:
                unboxes, it_kills, need_box = item_plans[op]
                it_raw = ta.cast(Op, graph.add(IntListItem(
                    args=[v_il, op.args[1]],
                    non_neg=op.non_neg,
                    state=op.state,
                )))
                new_ops.append(it_raw)
                for u in unboxes:
                    repl[u] = it_raw
                    del_ops.add(u)
                if need_box:
                    box_op = ta.cast(Op, graph.add(BoxInt(args=[it_raw])))
                    new_ops.append(box_op)
                    repl[op] = box_op
                    borrowed_state_repl[op] = it_raw
                else:
                    for k_op in it_kills:
                        del_ops.add(k_op)
                    unbox_state_repl[op] = it_raw

            elif isinstance(op, Length) and op in len_ops:
                len_op = ta.cast(Op, graph.add(IntListLen(args=[v_il])))
                new_ops.append(len_op)
                repl[op] = len_op

            else:
                new_ops.append(op)

            if not seen_sw:
                for added_op in new_ops[start_len:]:
                    before_sw_ops.add(added_op)

        b.ops = [op for op in new_ops if op not in del_ops]

    # Second cleanup pass for `del_ops` discovered during iteration (e.g. UnboxInt/Close appearing before/after).
    for b in order:
        if any(op in del_ops for op in b.ops):
            b.ops = [op for op in b.ops if op not in del_ops]

    # Update cold-state `FrameState`s for unboxed items (before `graph.replace` rewrites `op -> box_op`).
    if unbox_state_repl or borrowed_state_repl:
        for b in order:
            for op in b.ops:
                if op.state is not None and is_cold_state_op(op):
                    st = op.state
                    if unbox_state_repl:
                        st = replace_state_unboxed(st, unbox_state_repl)
                    for target, raw in borrowed_state_repl.items():
                        st = _replace_borrowed_in_state(st, target, raw)
                    op.state = st
            if isinstance(b.term, Leave) and b.term.state is not None:
                tst = b.term.state
                if unbox_state_repl:
                    tst = replace_state_unboxed(tst, unbox_state_repl)
                for target, raw in borrowed_state_repl.items():
                    tst = _replace_borrowed_in_state(tst, target, raw)
                b.term.state = tst

    # Apply SSA replacements (`bl -> v_il`, `UnboxInt -> IntListItem`, `Item -> BoxInt`, `Length -> IntListLen`).
    graph.replace(repl)

    # Stamp `(k_idx, k_val)` into `state.pending` wherever `k_val` is not `null_v`.
    if sw_op is not None:
        b_sw = check.not_none(b_sw)
        null_v = check.not_none(null_v)
        for b in order:
            in_kv = k_val_in[b]
            out_kv = k_val_out[b]
            if b is b_sw:
                for op in b.ops:
                    if op.state is not None:
                        kv = in_kv if op in before_sw_ops else v_il
                        if kv is not null_v:
                            op.state = _add_pending_ref(op.state, k_idx, kv)
                            if isinstance(op, BackEdge):
                                op.deopt_on_pending = True
                if b.term is not None:
                    tst = getattr(b.term, 'state', None)
                    if tst is not None:
                        setattr(b.term, 'state', _add_pending_ref(tst, k_idx, v_il))
            elif in_kv is not null_v:
                for op in b.ops:
                    if op.state is not None:
                        op.state = _add_pending_ref(op.state, k_idx, in_kv)
                        if isinstance(op, BackEdge):
                            op.deopt_on_pending = True
                if b.term is not None:
                    tst = getattr(b.term, 'state', None)
                    if tst is not None:
                        setattr(b.term, 'state', _add_pending_ref(tst, k_idx, out_kv))

    return n_slots_needed


def unbox_local_int_lists(graph: Graph, order: list[Block]) -> bool:
    """Unbox non-escaping local `BuildList`s of compact s59 `int`s into stack-backed `RawIntList`s."""

    if graph.observed:
        return False
    if any(isinstance(b.term, (Yield, Send)) for b in order):
        return False

    cands: list[tuple[Block, BuildList]] = [
        (b, op)
        for b in order
        for op in b.ops
        if isinstance(op, BuildList)
    ]
    if not cands:
        return False

    next_slot = max(
        (max(op.slot, op.alt_slot) for b in order for op in b.ops if isinstance(op, BuildIntList)),
        default=-1,
    ) + 1
    if next_slot >= MAX_RAW_INT_LIST_SLOTS:
        return False

    idom = dominators(order)
    df = _dominance_frontiers(order, idom)
    start_blk = graph.entry.term.start if isinstance(graph.entry.term, Dispatch) else graph.entry

    changed = False
    for b_def, bl in cands:
        if bl not in b_def.ops:
            continue
        used_slots = _unbox_one_build_list(graph, order, idom, df, start_blk, b_def, bl, next_slot)
        if used_slots > 0:
            next_slot += used_slots
            changed = True
            if next_slot >= MAX_RAW_INT_LIST_SLOTS:
                break

    return changed
