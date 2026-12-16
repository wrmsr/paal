"""Iterator virtualization passes (`range`, sequences, slices, `enumerate`, `reversed`, `dict`, `set`, `tuple`)."""
import array
import typing as ta

from ....cpy.layout import array_layout
from ....utils import check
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
from ...ir.ops import BackEdge
from ...ir.ops import BoxInt
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import BytesSlice
from ...ir.ops import Call
from ...ir.ops import CallC
from ...ir.ops import CallRecord
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import DeleteField
from ...ir.ops import DictItem
from ...ir.ops import DictIterVal
from ...ir.ops import Dup
from ...ir.ops import EnumIdx
from ...ir.ops import Generic
from ...ir.ops import GetIter
from ...ir.ops import GuardListOrTuple
from ...ir.ops import GuardNoFrameObject
from ...ir.ops import GuardTupleLen
from ...ir.ops import GuardType
from ...ir.ops import Leaf
from ...ir.ops import ListAppend
from ...ir.ops import ListExtend
from ...ir.ops import ListReversePrefix
from ...ir.ops import ListSlice
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadStack
from ...ir.ops import Null
from ...ir.ops import Op
from ...ir.ops import RangeIdx
from ...ir.ops import Release
from ...ir.ops import Resumed
from ...ir.ops import StoreField
from ...ir.ops import StoreListInt
from ...ir.ops import StoreListSlice
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import TupleItem
from ...ir.ops import TupleSlice
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualDictIter
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualEnumIter
from ...ir.ops import VirtualRangeIter
from ...ir.ops import VirtualSeqIter
from ...ir.ops import VirtualSetIter
from ...ir.ops import VirtualTuple
from ...ir.ops import VirtualTupleIter
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ..guards import is_non_clobbering
from ..refcounts import classify_src
from ..refcounts import op_kills_src
from .common import COMPACT_INT_LIMIT
from .common import DEEP_STACK_GENERICS
from .common import build_use_blocks
from .common import has_deeper_handler
from .common import is_immortal
from .common import is_single_kill
from .common import op_instrs
from .common import same_phi_obj


##


_LIST_REV_ITER_TYPE: type = type(reversed([]))
_ARR = array_layout()


def run_iterator_virtualization(graph: Graph, order: list[Block]) -> tuple[bool, list[Block]]:
    """Run all iterator virtualization rewrites; returns `(changed, refreshed_order)`."""

    changed = False
    if _virtualize_seq_iters(graph, order):
        changed = True
    if _virtualize_list_slice_iters(graph, order):
        changed = True
        order = graph.reachable()
    if _simplify_dup_loop_phis(graph, order):
        changed = True
    if _virtualize_enum_iters(graph, order):
        changed = True
    if _virtualize_dict_iters(graph, order):
        changed = True
    if _virtualize_set_iters(graph, order):
        changed = True
    if _virtualize_range_iters(graph, order):
        changed = True
    if _virtualize_reversed_iters(graph, order):
        changed = True
    if _virtualize_tuple_iters(graph, order):
        changed = True
    return changed, order


def _virtualize_seq_iters(graph: Graph, order: list[Block]) -> bool:
    cands: list[tuple[Block, GetIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if isinstance(op, GetIter) and op.kind in (tuple, list, bytes, array.array)
    ]
    if not cands:
        return False

    changed = False
    for def_block, gi in cands:
        if _try_virtualize_seq_iter(graph, order, def_block, gi):
            changed = True

    return changed


def _try_virtualize_seq_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
    try:
        i_def = def_block.ops.index(gi)
    except ValueError:
        return False

    seq = gi.args[0]
    seq_immortal = isinstance(seq, Const) and is_immortal(seq.obj)

    # Check if an immediately-following single-arg non-observed Close(seq)/Release(seq) lets us steal `seq`
    # (skipping the 2nd-slot `Null()` emitted by 3.15 `GET_ITER` when still adjacent).
    steal_next: Op | None = None
    steal_idx = -1
    k_st = i_def + 1
    if k_st < len(def_block.ops) and isinstance(def_block.ops[k_st], Null):
        k_st += 1
    if k_st < len(def_block.ops):
        nxt = def_block.ops[k_st]
        if is_single_kill(nxt, seq):
            steal_next = nxt
            steal_idx = k_st

    # Validate every single use of `gi` across the entire reachable graph.
    for_iters: list[ForIter] = []
    arg_kill_ops: list[Op] = []
    state_holders: list[Op | ForIter | Leave | Raise] = []

    for b in order:
        for phi in b.phis:
            if any(v is gi for v in phi.incoming):
                return False

        for op in b.ops:
            if op is steal_next:
                # Will be deleted when we steal `seq`; skip its `state.stack` check.
                continue

            if any(a is gi for a in op.args):
                if isinstance(op, Release) and not op.observed:
                    if op.state is not None and any(v is gi for v in op.state.values()):
                        return False
                    arg_kill_ops.append(op)

                elif isinstance(op, Close) and seq_immortal:
                    arg_kill_ops.append(op)

                else:
                    return False

            st = op.state
            if st is not None and any(v is gi for v in st.values()):
                if any(v is gi for v in st.drops):
                    return False
                if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                    return False
                if st.callee is not None and any(v is gi for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    if isinstance(op, Generic):
                        pops = op.instr.opinfo.pops(op.instr.oparg)
                        if d >= len(st.stack) - pops:
                            return False

                        if (
                                op.instr.opinfo.name in DEEP_STACK_GENERICS and
                                d >= len(st.stack) - op.instr.oparg - 2
                        ):
                            return False

                    if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                        if op.landing.level > d:
                            return False

                    if has_deeper_handler(d, op_instrs(op)):
                        return False

                state_holders.append(op)

        term = b.term
        if term is None:
            continue
        if not any(v is gi for v in term.operands()):
            continue
        if isinstance(term, (Return, Yield, Send)):
            return False

        if isinstance(term, (ForIter, Leave, Raise)):
            st = term.state
            if any(v is gi for v in st.drops):
                return False
            if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                return False
            if st.callee is not None and any(v is gi for v in st.callee.values()):
                return False
            depths = [d for d, e in enumerate(st.stack) if e.value is gi]
            if len(depths) != 1:
                return False
            d = depths[0]
            ent = st.stack[d]
            if not ent.owned or ent.local is not None or ent.dup:
                return False

            if st.callee is not None:
                base = len(st.stack) - st.callee.chain()[0].window
                if d >= base or has_deeper_handler(d, [st.instr]):
                    return False
            else:
                instrs = [st.instr]
                if isinstance(term, (ForIter, Raise)):
                    instrs.append(term.instr)
                if has_deeper_handler(d, instrs):
                    return False
                if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                    for_iters.append(term)

            state_holders.append(term)
        else:
            return False

    if not for_iters:
        return False

    array_body_loads: list[tuple[Block, LoadStack]] = []
    if gi.kind is array.array:
        if not (_ARR.valid and _ARR.sizeof_c_int == 4 and _ARR.sizeof_c_long_long == 8):
            return False
        item_vals: set[Value] = set()
        item_locals: set[int] = set()
        for fi in for_iters:
            body = fi.body
            if len(body.preds) != 1 or body.phis or not body.ops:
                return False
            item_op = body.ops[0]
            if not isinstance(item_op, LoadStack) or item_op.depth != len(fi.state.stack):
                return False
            array_body_loads.append((body, item_op))
            item_vals.add(item_op)
            if (
                    len(body.ops) >= 2 and
                    isinstance(body.ops[1], (StoreLocal, SwapLocal)) and
                    body.ops[1].args[0] is item_op
            ):
                item_locals.add(body.ops[1].index)

        # Expand to Dup / LoadLocal aliases of the yielded element and require int (not float) consumption.
        for b in order:
            for op in b.ops:
                if isinstance(op, Dup) and op.args[0] in item_vals:
                    item_vals.add(op)
                elif isinstance(op, LoadLocal) and op.index in item_locals:
                    item_vals.add(op)
        has_unbox_int = False
        for b in order:
            for op in b.ops:
                if isinstance(op, (UnboxFloat, UnboxNumber)) and op.args[0] in item_vals:
                    return False
                if isinstance(op, UnboxInt) and op.args[0] in item_vals:
                    has_unbox_int = True
        if not has_unbox_int:
            return False

    unboxed_int = gi.kind is array.array

    # Commit rewrite:
    # 1. Obtain owned `seq_own` (stealing from `steal_next` if present, else emitting `Dup(seq)`).
    if steal_next is not None:
        seq_own = seq
        del def_block.ops[steal_idx]
        vsi = ta.cast(Op, graph.add(graph.arena.alloc(
            VirtualSeqIter, kind=gi.kind, unboxed_int=unboxed_int, args=[seq_own],
        )))
        def_block.ops[i_def] = vsi
    else:
        seq_own = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[seq], type=gi.kind)))
        vsi = ta.cast(Op, graph.add(graph.arena.alloc(
            VirtualSeqIter, kind=gi.kind, unboxed_int=unboxed_int, args=[seq_own],
        )))
        def_block.ops[i_def:i_def + 1] = [seq_own, vsi]

    # 2. Rewrite `Release(gi, ...)` / `Close(gi)` args -> `seq_own`.
    for kop in arg_kill_ops:
        kop.args = [seq_own if a is gi else a for a in kop.args]

    # 3. Rewrite `FrameState.stack` occurrences of `gi` -> `vsi`.
    repl_state: dict[Value, Value] = {gi: vsi}
    for holder in state_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state, graph.arena)

    # 4. For unboxed integer `array.array` iteration, hand the yielded int through `RangeIdx -> BoxInt`.
    if array_body_loads:
        repl_items: dict[Value, Value] = {}
        for body, item_op in array_body_loads:
            ridx = ta.cast(Op, graph.add(graph.arena.alloc(RangeIdx)))
            rbox = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[ridx])))
            body.ops[0:1] = [ridx, rbox]
            repl_items[item_op] = rbox
        graph.replace(repl_items)

    return True


def _virtualize_list_slice_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Eliminate `ListSlice` / `BytesSlice` / `tuple` `BINARY_SLICE` copy when immediately consumed by a
    `VirtualSeqIter(list|bytes|tuple)` whose loop body is non-clobbering and (for `list`) never mutates any
    list (`for x in xs[a:b]:`). Marks list-loop `BackEdge`s `deopt_on_pending` so signal handlers cannot mutate
    `xs` mid-loop, and redirects cold spliced `resumed` blocks inside the loop to `Leave` (materializing the
    exact pre-mutation slice on cold exits).
    """

    list_mut_ops = (ListAppend, ListExtend, StoreListInt, StoreListSlice, ListReversePrefix, CallC)
    cands: list[tuple[Block, VirtualSeqIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if (
            isinstance(op, VirtualSeqIter) and
            not op.reverse and
            not op.sliced and
            (
                (op.kind is list and isinstance(op.args[0], ListSlice)) or
                (op.kind is bytes and isinstance(op.args[0], BytesSlice)) or
                (op.kind is tuple and isinstance(op.args[0], TupleSlice)) or
                (
                    op.kind is tuple and
                    isinstance(op.args[0], Leaf) and
                    (
                        (
                            op.args[0].instr.opinfo.name == 'BINARY_SLICE' and
                            len(op.args[0].args) == 3
                        ) or
                        (
                            op.args[0].instr.opinfo.name == 'BINARY_OP' and
                            op.args[0].instr.oparg == 26 and
                            len(op.args[0].args) == 2
                        )
                    )
                )
            )
        )
    ]
    if not cands:
        return False

    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}

    def doms(a: Block, b: Block) -> bool:
        at: Block | None = b
        while at is not None:
            if at is a:
                return True
            at = idom.get(at)

        return False

    changed = False
    for def_block, vsi in cands:
        if def_block not in index:
            continue
        sl = vsi.args[0]
        if not isinstance(sl, (ListSlice, BytesSlice, TupleSlice, Leaf)):
            continue
        is_tuple_sl = isinstance(sl, Leaf)
        is_immut_sl = isinstance(sl, (BytesSlice, TupleSlice, Leaf))

        try:
            i_sl = def_block.ops.index(sl)
            i_vsi = def_block.ops.index(vsi)
        except ValueError:
            continue

        if i_sl >= i_vsi:
            continue

        gt_sl: GuardType | None = None
        need_seq_gt = False
        tuple_bounds: tuple[int, int, int] | None = None
        if is_tuple_sl:
            seq_v = sl.args[0]
            if len(sl.args) == 3:
                start_v, stop_v = sl.args[1], sl.args[2]
                if not isinstance(start_v, Const) or not isinstance(stop_v, Const):
                    continue
                s_obj, e_obj = start_v.obj, stop_v.obj
            else:
                slc_v = sl.args[1]
                if not isinstance(slc_v, Const) or type(slc_v.obj) is not slice or slc_v.obj.step is not None:
                    continue
                s_obj, e_obj = slc_v.obj.start, slc_v.obj.stop
            has_seq_gt = (
                seq_v.type is tuple or
                any(
                    isinstance(o, GuardType) and o.cls is tuple and o.args[0] is seq_v and doms(b_gt, def_block)
                    for b_gt in order
                    for o in b_gt.ops
                )
            )
            if not has_seq_gt:
                if sl.state is None:
                    continue
                need_seq_gt = True
            if s_obj is not None and not (type(s_obj) is int and -COMPACT_INT_LIMIT < s_obj < COMPACT_INT_LIMIT):
                continue
            if e_obj is not None and not (type(e_obj) is int and -COMPACT_INT_LIMIT < e_obj < COMPACT_INT_LIMIT):
                continue
            none_mask_t = (1 if s_obj is None else 0) | (2 if e_obj is None else 0)
            tuple_bounds = (0 if s_obj is None else s_obj, 0 if e_obj is None else e_obj, none_mask_t)
            if i_sl + 1 < i_vsi:
                cand_gt = def_block.ops[i_sl + 1]
                if isinstance(cand_gt, GuardType) and cand_gt.cls is tuple and cand_gt.args[0] is sl:
                    gt_sl = cand_gt
            if need_seq_gt and gt_sl is None:
                continue

        if any(
            mid is not gt_sl and (not is_non_clobbering(mid) or (not is_immut_sl and isinstance(mid, list_mut_ops)))
            for mid in def_block.ops[i_sl + 1:i_vsi]
        ):
            continue

        # `sl` must be used ONLY by `vsi`, optional `gt_sl`, and non-observed kills (`Close(sl)` / `Release(sl)`).
        sl_kills: list[Op] = []
        sl_bad = False
        for b in order:
            if any(v is sl for phi in b.phis for v in phi.incoming):
                sl_bad = True
                break

            for op in b.ops:
                if op is sl or op is vsi or op is gt_sl:
                    continue

                if op.state is not None and any(v is sl for v in op.state.values()):
                    sl_bad = True
                    break

                if any(a is sl for a in op.args):
                    if (
                            isinstance(op, Close) or
                            (isinstance(op, Release) and not op.observed)
                    ):
                        sl_kills.append(op)
                    else:
                        sl_bad = True
                        break

            if sl_bad:
                break

            if b.term is not None and any(v is sl for v in b.term.operands()):
                sl_bad = True
                break

        if sl_bad:
            continue

        # Locate the unique `ForIter` header driven by `vsi`.
        headers = [
            b for b in order
            if (
                isinstance(b.term, ForIter) and b.term.state.callee is None and
                len(b.term.state.stack) >= 2 and b.term.state.stack[-2].value is vsi
            )
        ]
        if len(headers) != 1:
            continue
        header = headers[0]
        if not (isinstance(def_block.term, Jump) and def_block.term.target is header):
            continue

        # Collect natural loop body of `header`.
        body: set[Block] = {header}
        for b in order:
            if header in b.successors() and doms(header, b):
                work = [b]
                while work:
                    at = work.pop()
                    if at in body:
                        continue
                    body.add(at)
                    work.extend(p for p in at.preds if p in index)

        if def_block in body or not all(doms(header, b) for b in body):
            continue

        # Identify redirectable cold `resumed` blocks inside `body`.
        resumed_redirs: list[tuple[Block, Block, int]] = []
        resumed_set: set[Block] = set()
        loop_ok = True
        for b in body:
            if any(isinstance(op, Resumed) for op in b.ops):
                if (
                    len(b.ops) in (2, 3) and
                    isinstance(b.ops[0], Resumed) and
                    (
                        isinstance(b.ops[1], CheckBreaker) or
                        (isinstance(b.ops[1], GuardType) and b.ops[1].args[0] is b.ops[0])
                    ) and
                    b.ops[1].state is not None and
                    (
                        len(b.ops) == 2 or
                        (isinstance(b.ops[2], GuardType) and b.ops[2].args[0] is b.ops[0])
                    ) and
                    isinstance(b.term, Jump) and
                    b in b.term.target.preds and
                    len(b.term.target.preds) >= 2
                ):
                    jb = b.term.target
                    c_i = jb.preds.index(b)
                    res_v = b.ops[0]
                    # Ensure `res_v` is not used outside `b` except in `jb.phis[*].incoming[c_i]`.
                    bad_res = False
                    for ob in order:
                        if ob is b:
                            continue

                        for op in ob.ops:
                            if any(v is res_v for v in op.operands()):
                                bad_res = True
                                break

                        if bad_res or (ob.term is not None and any(v is res_v for v in ob.term.operands())):
                            bad_res = True
                            break

                        for phi in ob.phis:
                            for pi, pv in enumerate(phi.incoming):
                                if pv is res_v and not (ob is jb and pi == c_i):
                                    bad_res = True
                                    break

                    if not bad_res:
                        resumed_redirs.append((b, jb, c_i))
                        resumed_set.add(b)
                        continue

                loop_ok = False
                break

        if not loop_ok:
            continue

        # Check every non-resumed block in `body` is non-clobbering and (for `list`) non-list-mutating.
        back_edges: list[BackEdge] = []
        quiet_rels: list[Release] = []
        for b in body:
            if b in resumed_set:
                continue

            for op in b.ops:
                if isinstance(op, BackEdge):
                    back_edges.append(op)

                elif (
                    isinstance(op, Release) and
                    not op.observed and
                    op.state is not None and
                    op.state.callee is None
                ):
                    if not is_immut_sl and not op.quiet:
                        # Promote SwapLocal / non-fresh releases to quiet (deopts before any __del__ runs).
                        if isinstance(op.args[0], (AllocInstance, CallRecord)):
                            loop_ok = False
                            break

                        quiet_rels.append(op)

                elif not is_non_clobbering(op) or (not is_immut_sl and isinstance(op, list_mut_ops)):
                    loop_ok = False
                    break

            if not loop_ok:
                break
            term = b.term
            if isinstance(term, (Jump, Branch, Return, Leave)):
                pass

            elif isinstance(term, ForIter):
                if b is not header:
                    it_ok = (
                        term.state.callee is None and
                        len(term.state.stack) >= 2 and
                        isinstance(
                            term.state.stack[-2].value,
                            (
                                VirtualSeqIter,
                                VirtualRangeIter,
                                VirtualTupleIter,
                                VirtualEnumIter,
                                VirtualDictIter,
                                VirtualSetIter,
                            ),
                        )
                    )
                    if not it_ok:
                        loop_ok = False
                        break

            else:
                loop_ok = False
                break

        if not loop_ok:
            continue

        # Verify `vsi` is never held in any `FrameState` outside `body` (except cold `Leave` targets of `body`,
        # or non-clobbering preheader ops hoisted into `def_block` after `vsi`).
        for b in order:
            if b in body:
                continue

            if b is def_block:
                if (
                    any(v is vsi for op in b.ops[:i_vsi] for v in op.operands()) or
                    any(
                        (
                            any(v is vsi for v in op.args) or
                            not is_non_clobbering(op) or
                            (not is_immut_sl and isinstance(op, list_mut_ops))
                        )
                        for op in b.ops[i_vsi + 1:]
                    ) or
                    (b.term is not None and any(v is vsi for v in b.term.operands()))
                ):
                    loop_ok = False
                    break
                continue

            if (
                any(v is vsi for op in b.ops for v in op.operands()) or
                (b.term is not None and any(v is vsi for v in b.term.operands()))
            ):
                if not (isinstance(b.term, Leave) and not b.ops):
                    loop_ok = False
                    break

        if not loop_ok:
            continue

        # Commit!
        dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[sl.args[0]], type=vsi.kind)))
        if isinstance(sl, Leaf):
            st_i, sp_i, nm_t = check.not_none(tuple_bounds)
            c_start = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=st_i)))
            c_stop = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=sp_i)))
            rep_ops: list[Op] = []
            if need_seq_gt:
                rep_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(
                    GuardType,
                    cls=tuple,
                    version=check.not_none(gt_sl).version,
                    args=[sl.args[0]],
                    state=sl.state,
                ))))
            rep_ops.extend((c_start, c_stop, dup))
            def_block.ops[i_sl:i_sl + 1] = rep_ops
            if gt_sl is not None:
                def_block.ops.remove(gt_sl)
            vsi.sliced = True
            vsi.none_mask = nm_t
            vsi.args = [dup, c_start, c_stop]
        else:
            def_block.ops[i_sl] = dup
            vsi.sliced = True
            vsi.none_mask = sl.none_mask
            vsi.args = [dup, sl.args[1], sl.args[2]]

        for kop in sl_kills:
            kop.args = [dup if a is sl else a for a in kop.args]
        if not is_immut_sl:
            for be in back_edges:
                be.deopt_on_pending = True
            for rel in quiet_rels:
                rel.quiet = True

        # Redirect cold `resumed` blocks to `Leave` and prune their pred edges from join blocks.
        val_repl: dict[Value, Value] = {}
        by_jb: dict[Block, list[Block]] = {}
        for rb, jb, _ in resumed_redirs:
            cb = rb.ops[1]
            rb.ops = rb.ops[:1]
            rb.term = graph.arena.alloc(Leave, state=check.not_none(cb.state))
            by_jb.setdefault(jb, []).append(rb)

        for jb, rbs in by_jb.items():
            keep_i = [pi for pi, p in enumerate(jb.preds) if p not in rbs]
            jb.preds = [jb.preds[pi] for pi in keep_i]
            if len(jb.preds) == 1:
                for q in jb.phis:
                    val_repl[q] = q.incoming[keep_i[0]]
                jb.phis = []
            else:
                for q in jb.phis:
                    q.incoming = [q.incoming[pi] for pi in keep_i]

        if val_repl:
            graph.replace(val_repl)
        changed = True
        break

    return changed


def _simplify_dup_loop_phis(graph: Graph, order: list[Block]) -> bool:
    """
    Simplify purely-borrowed loop-invariant object Phis `v = phi(init, Dup(v))` (or `phi(init, phi(Dup(v), ...))`)
    to `init` (e.g. `next = next.maximize(p)` returning `self`), exposing `init` as loop-invariant for hoisting.
    """

    idom = dominators(order)
    where: dict[Value, Block] = {}
    for b in order:
        for phi in b.phis:
            where[phi] = b
        for op in b.ops:
            where[op] = b

    def doms(a: Block, b: Block) -> bool:
        at: Block | None = b
        while at is not None:
            if at is a:
                return True
            at = idom.get(at)

        return False

    # Collect values used in an owned position anywhere in the graph.
    owned_vals: set[Value] = set()
    for b in order:
        for op in b.ops:
            if isinstance(op, (Close, Release, StoreLocal, SwapLocal)):
                owned_vals.update(op.args)

            elif isinstance(op, StoreField) and op.owned:
                owned_vals.add(op.args[1])

            elif isinstance(op, (BuildTuple, BuildList)):
                for a, own in zip(op.args, op.owned):
                    if own:
                        owned_vals.add(a)

            elif isinstance(op, ListAppend) and op.owned:
                owned_vals.add(op.args[1])

            elif isinstance(op, (VirtualSeqIter, VirtualEnumIter)):
                owned_vals.add(op.args[0])

            elif isinstance(op, VirtualTupleIter):
                owned_vals.update(op.args)

            if op.state is not None:
                for e in op.state.stack:
                    if e.owned and not e.dup:
                        owned_vals.add(e.value)

                owned_vals.update(op.state.drops)
                for _, pv in op.state.pending:
                    owned_vals.add(pv)
                for _, lv in op.state.live:
                    owned_vals.add(lv)

                if op.state.callee is not None:
                    for cf in op.state.callee.chain():
                        for e in cf.stack:
                            if e.owned and not e.dup:
                                owned_vals.add(e.value)

                        if cf.ctor_inst is not None:
                            owned_vals.add(cf.ctor_inst)

        term = b.term
        if isinstance(term, Return) and term.owned:
            owned_vals.add(term.value)

        elif isinstance(term, (ForIter, Leave, Raise, Yield, Send)) and term.state is not None:
            for e in term.state.stack:
                if e.owned and not e.dup:
                    owned_vals.add(e.value)

            owned_vals.update(term.state.drops)
            for _, pv in term.state.pending:
                owned_vals.add(pv)
            for _, lv in term.state.live:
                owned_vals.add(lv)

    repl: dict[Value, Value] = {}
    changed = False
    for b in order:
        kept_phis: list[Phi] = []
        for phi in b.phis:
            if phi.rep is not Rep.REF or phi in owned_vals:
                kept_phis.append(phi)
                continue

            inits = [inc for inc in phi.incoming if not same_phi_obj(inc, phi, set())]
            if len(inits) == 1 and inits[0] in where and doms(where[inits[0]], b):
                # Verify `inits[0]` is stored into a local or otherwise kept alive (not killed before loop).
                repl[phi] = inits[0]
                changed = True
                continue

            kept_phis.append(phi)

        b.phis = kept_phis

    if repl:
        graph.replace(repl)
    return changed


def _virtualize_enum_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level `for i, c in enumerate(seq):` (exact `list` or `tuple`, including
    polymorphic `list | tuple` via `GuardListOrTuple`) with `VirtualEnumIter` + `EnumIdx`, eliminating
    `PyEnumerateObject`, sequence iterator allocation, and per-iteration `(i, c)` 2-tuple allocation.
    """

    cands: list[tuple[Block, Call]] = [
        (b, op)
        for b in order
        for op in b.ops
        if (
            type(op) is Call and
            not op.kw and
            op.instr.oparg == 1 and
            len(op.args) == 3 and
            isinstance(op.args[0], Const) and
            op.args[0].obj is enumerate and
            isinstance(op.args[1], Null) and
            op.state is not None and
            op.state.callee is None
        )
    ]
    if not cands:
        return False

    changed = False
    for def_block, call_op in cands:
        if _try_virtualize_enum_iter(graph, order, def_block, call_op):
            changed = True

    return changed


def _try_virtualize_enum_iter(graph: Graph, order: list[Block], def_block: Block, call_op: Call) -> bool:
    try:
        i_def = def_block.ops.index(call_op)
    except ValueError:
        return False

    st_call = call_op.state
    if st_call is None or len(st_call.stack) < 3:
        return False
    fn_ent, null_ent, seq_ent = st_call.stack[-3], st_call.stack[-2], st_call.stack[-1]
    seq = call_op.args[2]
    if (
        fn_ent.owned or
        null_ent.owned or
        seq_ent.value is not seq or
        seq_ent.local is not None or
        seq_ent.dup or
        isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
    ):
        return False

    if seq.rep is not Rep.REF:
        return False

    # Skip optional immediately-following CheckBreaker, GuardNoFrameObject, and GuardType(enumerate, call_op).
    skip_ops: set[Op] = set()
    k = i_def + 1
    if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
        skip_ops.add(def_block.ops[k])
        k += 1

    if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
        skip_ops.add(def_block.ops[k])
        k += 1

    if k < len(def_block.ops):
        maybe_gt = def_block.ops[k]
        if isinstance(maybe_gt, GuardType) and maybe_gt.cls is enumerate and maybe_gt.args[0] is call_op:
            skip_ops.add(maybe_gt)

    seq_immortal = isinstance(seq, Const) and is_immortal(seq.obj)
    for_iters: list[ForIter] = []
    arg_kill_ops: list[Op] = []
    state_holders: list[Op | ForIter | Leave | Raise] = []

    for b in order:
        for phi in b.phis:
            if any(v is call_op for v in phi.incoming):
                return False

        for op in b.ops:
            if op is call_op or op in skip_ops:
                continue

            if any(a is call_op for a in op.args):
                if isinstance(op, Release) and not op.observed:
                    if op.state is not None and any(v is call_op for v in op.state.values()):
                        return False
                    arg_kill_ops.append(op)

                elif isinstance(op, Close) and seq_immortal:
                    arg_kill_ops.append(op)

                else:
                    return False

            st = op.state
            if st is not None and any(v is call_op for v in st.values()):
                if any(v is call_op for v in st.drops):
                    return False
                if any(v is call_op for _, v in st.pending) or any(v is call_op for _, v in st.live):
                    return False
                if st.callee is not None and any(v is call_op for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is call_op]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    if isinstance(op, Generic):
                        pops = op.instr.opinfo.pops(op.instr.oparg)
                        if d >= len(st.stack) - pops:
                            return False

                        if (
                                op.instr.opinfo.name in DEEP_STACK_GENERICS and
                                d >= len(st.stack) - op.instr.oparg - 2
                        ):
                            return False

                    if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                        if op.landing.level > d:
                            return False

                    if has_deeper_handler(d, op_instrs(op)):
                        return False

                state_holders.append(op)

        term = b.term
        if term is None or not any(v is call_op for v in term.operands()):
            continue
        if isinstance(term, (Return, Yield, Send)):
            return False

        if isinstance(term, (ForIter, Leave, Raise)):
            st = term.state
            if any(v is call_op for v in st.drops):
                return False
            if any(v is call_op for _, v in st.pending) or any(v is call_op for _, v in st.live):
                return False
            if st.callee is not None and any(v is call_op for v in st.callee.values()):
                return False
            depths = [d for d, e in enumerate(st.stack) if e.value is call_op]
            if len(depths) != 1:
                return False
            d = depths[0]
            ent = st.stack[d]
            if not ent.owned or ent.local is not None or ent.dup:
                return False

            if st.callee is not None:
                base = len(st.stack) - st.callee.chain()[0].window
                if d >= base or has_deeper_handler(d, [st.instr]):
                    return False
            else:
                instrs = [st.instr]
                if isinstance(term, (ForIter, Raise)):
                    instrs.append(term.instr)
                if has_deeper_handler(d, instrs):
                    return False
                if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                    for_iters.append(term)

            state_holders.append(term)
        else:
            return False

    if not for_iters:
        return False

    # Validate every `ForIter` body unpacks the yielded `(i, c)` 2-tuple immediately via `UNPACK_SEQUENCE 2`
    # and drops the pair cleanly (`LoadStack -> GuardType tuple -> GuardTupleLen 2 -> TupleItem [0|1] -> Close`).
    use_blocks = build_use_blocks(order)
    body_plans: list[tuple[Block, LoadStack, set[Op], TupleItem, TupleItem]] = []
    for fi in for_iters:
        body = fi.body
        if len(body.preds) != 1 or body.phis or not body.ops:
            return False
        pair_op = body.ops[0]
        if not isinstance(pair_op, LoadStack) or pair_op.depth != len(fi.state.stack):
            return False
        if use_blocks.get(pair_op) != {body}:
            return False
        if body.term is not None and any(v is pair_op for v in body.term.operands()):
            return False

        i_close = -1
        for j in range(1, len(body.ops)):
            if any(v is pair_op for v in body.ops[j].operands()):
                i_close = j

        if i_close < 0 or not is_single_kill(body.ops[i_close], pair_op):
            return False

        gt_op: GuardType | None = None
        gtl_op: GuardTupleLen | None = None
        ti0: TupleItem | None = None
        ti1: TupleItem | None = None
        to_del: set[Op] = {body.ops[i_close]}
        for j in range(1, i_close):
            mid = body.ops[j]
            if not is_non_clobbering(mid):
                return False

            if any(a is pair_op for a in mid.args):
                if isinstance(mid, GuardType) and mid.cls is tuple and mid.args[0] is pair_op and gt_op is None:
                    gt_op = mid
                    to_del.add(mid)
                    continue

                if isinstance(mid, GuardTupleLen) and mid.size == 2 and mid.args[0] is pair_op and gtl_op is None:
                    gtl_op = mid
                    to_del.add(mid)
                    continue

                if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 0 and ti0 is None:
                    ti0 = mid
                    to_del.add(mid)
                    continue

                if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 1 and ti1 is None:
                    ti1 = mid
                    to_del.add(mid)
                    continue

                return False

            if mid.state is not None and any(v is pair_op for v in mid.state.values()):
                return False

        if ti0 is None or ti1 is None:
            return False
        body_plans.append((body, pair_op, to_del, ti0, ti1))

    # Commit rewrite:
    cls = seq.type if seq.type in (list, tuple) else None
    insert_ops: list[Op] = []
    if cls is None:
        insert_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(GuardListOrTuple, args=[seq], state=st_call))))

    if seq_ent.owned:
        seq_own: Value = seq
    else:
        dup_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[seq], type=cls)))
        seq_own = dup_op
        insert_ops.append(dup_op)

    vei = ta.cast(Op, graph.add(graph.arena.alloc(VirtualEnumIter, kind=cls, args=[seq_own])))
    insert_ops.append(vei)

    end_del = i_def + 1 + len(skip_ops)
    def_block.ops[i_def:end_del] = insert_ops

    for kop in arg_kill_ops:
        kop.args = [seq_own if a is call_op else a for a in kop.args]

    repl_state: dict[Value, Value] = {call_op: vei}
    for holder in state_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state, graph.arena)

    repl_items: dict[Value, Value] = {}
    for body, pair_op, to_del, ti0, ti1 in body_plans:
        pair_op.type = None
        eidx = ta.cast(Op, graph.add(graph.arena.alloc(EnumIdx)))
        ebox = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[eidx])))
        new_body_ops: list[Op] = [pair_op, eidx, ebox]
        for op in body.ops[1:]:
            if op not in to_del:
                new_body_ops.append(op)

        body.ops = new_body_ops
        repl_items[ti0] = ebox
        repl_items[ti1] = pair_op

    graph.replace(repl_items)
    return True


def _virtualize_dict_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level `for k in d:`, `for k in d.keys():`, `for v in d.values():`, and
    `for k, v in d.items():` with `VirtualDictIter` (+ `DictIterVal` for unpacked `.items()`), eliminating
    dict views, `dict_*iterator` objects, and per-iteration `(k, v)` 2-tuple allocations.
    """

    dict_view_modes: dict[object, tuple[int, type, bool]] = {
        dict.keys: (0, type({}.keys()), False),
        dict.values: (1, type({}.values()), False),
        dict.items: (2, type({}.items()), False),
        frozendict.keys: (0, type({}.keys()), True),
        frozendict.values: (1, type({}.values()), True),
        frozendict.items: (2, type({}.items()), True),
    }
    view_cands: list[tuple[Block, CallC, int, type, bool]] = [
        (b, op, *dict_view_modes[op.args[0].obj])
        for b in order
        for op in b.ops
        if (
            isinstance(op, CallC) and
            op.pure and
            op.method and
            op.target is not None and
            len(op.args) == 2 and
            isinstance(op.args[0], Const) and
            op.args[0].obj in dict_view_modes
        )
    ]
    changed = False
    for def_block, call_op, mode, view_cls, frozen in view_cands:
        if _try_virtualize_dict_view_iter(
                graph,
                order,
                def_block,
                call_op,
                mode,
                view_cls,
                frozen=frozen,
        ):
            changed = True

    key_cands: list[tuple[Block, GetIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if isinstance(op, GetIter) and op.kind in (dict, frozendict)
    ]
    for def_block, gi in key_cands:
        if _try_virtualize_dict_iter(graph, order, def_block, gi):
            changed = True

    return changed


def _virtualize_set_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level `for x in s:` over exact `set` or `frozenset` with `VirtualSetIter`,
    eliminating `set_iterator` GC allocations and `setiter_iternext` C calls.
    """

    cands: list[tuple[Block, GetIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if isinstance(op, GetIter) and op.kind in (set, frozenset)
    ]
    changed = False
    for def_block, gi in cands:
        if _try_virtualize_set_iter(graph, order, def_block, gi):
            changed = True
    return changed


def _try_virtualize_set_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
    try:
        i_def = def_block.ops.index(gi)
    except ValueError:
        return False

    s_val = gi.args[0]
    if s_val.rep is not Rep.REF or isinstance(s_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
        return False
    steal_next: Op | None = None
    null_op: Op | None = None
    k_st = i_def + 1
    if k_st < len(def_block.ops) and isinstance(def_block.ops[k_st], Null):
        null_op = def_block.ops[k_st]
        k_st += 1
    if k_st < len(def_block.ops) and is_single_kill(def_block.ops[k_st], s_val):
        steal_next = def_block.ops[k_st]
    skip_ops: set[Op] = {steal_next} if steal_next is not None else set()
    checked = _check_dict_iter_uses(order, gi, skip_ops)
    if checked is None:
        return False
    _, arg_kill_ops, state_holders = checked
    insert_ops: list[Op] = []
    frozen = gi.kind is frozenset
    if steal_next is not None:
        s_own: Value = s_val
        end_del = k_st + 1
    else:
        dup_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[s_val], type=frozenset if frozen else set)))
        s_own = dup_op
        insert_ops.append(dup_op)
        end_del = i_def + 1
        null_op = None

    vsi = ta.cast(Op, graph.add(graph.arena.alloc(VirtualSetIter, frozen=frozen, args=[s_own])))
    insert_ops.append(vsi)
    if null_op is not None:
        insert_ops.append(null_op)
    def_block.ops[i_def:end_del] = insert_ops
    for kop in arg_kill_ops:
        kop.args = [s_own if a is gi else a for a in kop.args]
    repl_state: dict[Value, Value] = {gi: vsi}
    for holder in state_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state, graph.arena)

    return True


def _check_dict_iter_uses(
        order: list[Block],
        it_op: Op,
        skip_ops: set[Op],
) -> tuple[list[ForIter], list[Op], list[Op | ForIter | Leave | Raise]] | None:
    for_iters: list[ForIter] = []
    arg_kill_ops: list[Op] = []
    state_holders: list[Op | ForIter | Leave | Raise] = []

    for b in order:
        for phi in b.phis:
            if any(v is it_op for v in phi.incoming):
                return None

        for op in b.ops:
            if op is it_op or op in skip_ops:
                continue

            if any(a is it_op for a in op.args):
                if isinstance(op, Release) and not op.observed:
                    if op.state is not None and any(v is it_op for v in op.state.values()):
                        return None
                    arg_kill_ops.append(op)
                else:
                    return None

            st = op.state
            if st is not None and any(v is it_op for v in st.values()):
                if any(v is it_op for v in st.drops):
                    return None
                if any(v is it_op for _, v in st.pending) or any(v is it_op for _, v in st.live):
                    return None
                if st.callee is not None and any(v is it_op for v in st.callee.values()):
                    return None
                depths = [d for d, e in enumerate(st.stack) if e.value is it_op]
                if len(depths) != 1:
                    return None
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return None

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or has_deeper_handler(d, [st.instr]):
                        return None
                else:
                    if isinstance(op, Generic):
                        pops = op.instr.opinfo.pops(op.instr.oparg)
                        if d >= len(st.stack) - pops:
                            return None

                        if (
                            op.instr.opinfo.name in DEEP_STACK_GENERICS and
                            d >= len(st.stack) - op.instr.oparg - 2
                        ):
                            return None

                    if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                        if op.landing.level > d:
                            return None

                    if has_deeper_handler(d, op_instrs(op)):
                        return None

                state_holders.append(op)

        term = b.term
        if term is None or not any(v is it_op for v in term.operands()):
            continue
        if isinstance(term, (Return, Yield, Send)):
            return None

        if isinstance(term, (ForIter, Leave, Raise)):
            st = term.state
            if any(v is it_op for v in st.drops):
                return None
            if any(v is it_op for _, v in st.pending) or any(v is it_op for _, v in st.live):
                return None
            if st.callee is not None and any(v is it_op for v in st.callee.values()):
                return None
            depths = [d for d, e in enumerate(st.stack) if e.value is it_op]
            if len(depths) != 1:
                return None
            d = depths[0]
            ent = st.stack[d]
            if not ent.owned or ent.local is not None or ent.dup:
                return None

            if st.callee is not None:
                base = len(st.stack) - st.callee.chain()[0].window
                if d >= base or has_deeper_handler(d, [st.instr]):
                    return None
            else:
                instrs = [st.instr]
                if isinstance(term, (ForIter, Raise)):
                    instrs.append(term.instr)
                if has_deeper_handler(d, instrs):
                    return None
                if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                    for_iters.append(term)

            state_holders.append(term)
        else:
            return None

    if not for_iters:
        return None
    return for_iters, arg_kill_ops, state_holders


def _try_virtualize_dict_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
    try:
        i_def = def_block.ops.index(gi)
    except ValueError:
        return False

    d_val = gi.args[0]
    if d_val.rep is not Rep.REF or isinstance(d_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
        return False
    steal_next: Op | None = None
    null_op: Op | None = None
    k_st = i_def + 1
    if k_st < len(def_block.ops) and isinstance(def_block.ops[k_st], Null):
        null_op = def_block.ops[k_st]
        k_st += 1
    if k_st < len(def_block.ops) and is_single_kill(def_block.ops[k_st], d_val):
        steal_next = def_block.ops[k_st]
    skip_ops: set[Op] = {steal_next} if steal_next is not None else set()
    checked = _check_dict_iter_uses(order, gi, skip_ops)
    if checked is None:
        return False
    _, arg_kill_ops, state_holders = checked
    insert_ops: list[Op] = []
    frozen = gi.kind is frozendict
    if steal_next is not None:
        d_own: Value = d_val
        end_del = k_st + 1
    else:
        dup_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[d_val], type=frozendict if frozen else dict)))
        d_own = dup_op
        insert_ops.append(dup_op)
        end_del = i_def + 1
        null_op = None

    vdi = ta.cast(Op, graph.add(graph.arena.alloc(VirtualDictIter, mode=0, frozen=frozen, args=[d_own])))
    insert_ops.append(vdi)
    if null_op is not None:
        insert_ops.append(null_op)
    def_block.ops[i_def:end_del] = insert_ops
    for kop in arg_kill_ops:
        kop.args = [d_own if a is gi else a for a in kop.args]
    repl_state: dict[Value, Value] = {gi: vdi}
    for holder in state_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state, graph.arena)

    return True


def _try_virtualize_dict_view_iter(
        graph: Graph,
        order: list[Block],
        def_block: Block,
        call_op: CallC,
        mode: int,
        view_cls: type,
        *,
        frozen: bool = False,
) -> bool:
    try:
        i_call = def_block.ops.index(call_op)
    except ValueError:
        return False

    d_val = call_op.args[1]
    if d_val.rep is not Rep.REF or isinstance(d_val, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
        return False

    del_ops: set[Op] = {call_op}
    k = i_call + 1
    if k < len(def_block.ops):
        maybe_gt = def_block.ops[k]
        if isinstance(maybe_gt, GuardType) and maybe_gt.cls is view_cls and maybe_gt.args[0] is call_op:
            del_ops.add(maybe_gt)
            k += 1

    if k >= len(def_block.ops):
        return False
    gi = def_block.ops[k]
    if not isinstance(gi, GetIter) or gi.args[0] is not call_op or gi.kind not in (view_cls, None):
        return False
    del_ops.add(gi)
    k += 1
    if k < len(def_block.ops) and isinstance(def_block.ops[k], Null):
        k += 1
    if k < len(def_block.ops) and is_single_kill(def_block.ops[k], call_op):
        del_ops.add(def_block.ops[k])

    # Verify `call_op` (the dict view) has zero uses anywhere outside `del_ops`.
    for b in order:
        for phi in b.phis:
            if any(v is call_op for v in phi.incoming):
                return False

        for op in b.ops:
            if op in del_ops:
                continue
            if any(v is call_op for v in op.operands()):
                return False

        if b.term is not None and any(v is call_op for v in b.term.operands()):
            return False

    checked = _check_dict_iter_uses(order, gi, del_ops)
    if checked is None:
        return False
    for_iters, arg_kill_ops, state_holders = checked

    body_plans: list[tuple[Block, LoadStack, set[Op], TupleItem, TupleItem]] = []
    if mode == 2:
        use_blocks = build_use_blocks(order)
        for fi in for_iters:
            body = fi.body
            if len(body.preds) != 1 or body.phis or not body.ops:
                return False
            pair_op = body.ops[0]
            if not isinstance(pair_op, LoadStack) or pair_op.depth != len(fi.state.stack):
                return False
            if use_blocks.get(pair_op) != {body}:
                return False
            if body.term is not None and any(v is pair_op for v in body.term.operands()):
                return False
            i_close = -1
            for j in range(1, len(body.ops)):
                if any(v is pair_op for v in body.ops[j].operands()):
                    i_close = j

            if i_close < 0 or not is_single_kill(body.ops[i_close], pair_op):
                return False
            gt_op: GuardType | None = None
            gtl_op: GuardTupleLen | None = None
            ti0: TupleItem | None = None
            ti1: TupleItem | None = None
            to_del: set[Op] = {body.ops[i_close]}
            for j in range(1, i_close):
                mid = body.ops[j]
                if not is_non_clobbering(mid):
                    return False

                if any(a is pair_op for a in mid.args):
                    if isinstance(mid, GuardType) and mid.cls is tuple and mid.args[0] is pair_op and gt_op is None:
                        gt_op = mid
                        to_del.add(mid)
                        continue

                    if (
                            isinstance(mid, GuardTupleLen) and mid.size == 2 and
                            mid.args[0] is pair_op and gtl_op is None
                    ):
                        gtl_op = mid
                        to_del.add(mid)
                        continue

                    if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 0 and ti0 is None:
                        ti0 = mid
                        to_del.add(mid)
                        continue

                    if isinstance(mid, TupleItem) and mid.args[0] is pair_op and mid.index == 1 and ti1 is None:
                        ti1 = mid
                        to_del.add(mid)
                        continue

                    return False

                if mid.state is not None and any(v is pair_op for v in mid.state.values()):
                    return False

            if ti0 is None or ti1 is None:
                return False
            body_plans.append((body, pair_op, to_del, ti0, ti1))

    # Commit rewrite:
    d_own = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[d_val], type=frozendict if frozen else dict)))
    vdi = ta.cast(Op, graph.add(graph.arena.alloc(VirtualDictIter, mode=mode, frozen=frozen, args=[d_own])))
    new_def_ops: list[Op] = []
    for op in def_block.ops:
        if op is call_op:
            new_def_ops.append(d_own)
            new_def_ops.append(vdi)

        elif op not in del_ops:
            new_def_ops.append(op)

    def_block.ops = new_def_ops

    for kop in arg_kill_ops:
        kop.args = [d_own if a is gi else a for a in kop.args]
    repl_state: dict[Value, Value] = {gi: vdi}
    for holder in state_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state, graph.arena)

    if mode == 2:
        repl_items: dict[Value, Value] = {}
        for body, pair_op, to_del, ti0, ti1 in body_plans:
            pair_op.type = None
            dval = ta.cast(Op, graph.add(graph.arena.alloc(DictIterVal)))
            new_body_ops: list[Op] = [pair_op, dval]
            for op in body.ops[1:]:
                if op not in to_del:
                    new_body_ops.append(op)

            body.ops = new_body_ops
            repl_items[ti0] = pair_op
            repl_items[ti1] = dval

        graph.replace(repl_items)

    return True


def _virtualize_range_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level `for i in range(a[, b[, c]]):` and constant global `range`
    loops (`for i in RANGE_CONST:`) with `VirtualRangeIter` + `RangeIdx`, eliminating `PyRangeObject`,
    `PyRangeIterObject`, `CheckBreaker`, `GuardType(range)`, `GetIter`, and per-iteration `_unique` /
    unboxing overhead.
    """

    cands: list[tuple[Block, Call | CallC]] = [
        (b, op)
        for b in order
        for op in b.ops
        if (
            ((type(op) is Call and not op.kw) or (type(op) is CallC and op.pure)) and
            op.instr.oparg in (1, 2, 3) and
            len(op.args) == op.instr.oparg + 2 and
            isinstance(op.args[0], Const) and
            op.args[0].obj is range and
            isinstance(op.args[1], Null) and
            op.state is not None and
            op.state.callee is None
        )
    ]
    const_cands: list[tuple[Block, GetIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if (
            type(op) is GetIter and
            op.kind is range and
            len(op.args) == 1 and
            isinstance(op.args[0], Const) and
            type(op.args[0].obj) is range and
            op.args[0].obj.step != 0 and
            -COMPACT_INT_LIMIT < op.args[0].obj.start < COMPACT_INT_LIMIT and
            -COMPACT_INT_LIMIT < op.args[0].obj.stop < COMPACT_INT_LIMIT and
            -COMPACT_INT_LIMIT < op.args[0].obj.step < COMPACT_INT_LIMIT and
            (op.state is None or op.state.callee is None)
        )
    ]
    if not cands and not const_cands:
        return False

    changed = False
    for def_block, call_op in cands:
        if _try_virtualize_range_iter(graph, order, def_block, call_op):
            changed = True

    for def_block, gi_op in const_cands:
        if _try_virtualize_const_range_iter(graph, order, def_block, gi_op):
            changed = True

    return changed


def _validate_range_iter_uses(
        order: list[Block],
        gi: GetIter,
        replaced_ops: set[Op],
        *,
        dead_val: Value | None = None,
) -> tuple[
    list[tuple[Block, Op]],
    list[Op | ForIter | Leave | Raise],
    list[tuple[Block, LoadStack]],
] | None:
    """Validate every use of range iterator `gi` (and optional eliminated `dead_val`) across `order`."""

    for_iters: list[ForIter] = []
    kill_locs: list[tuple[Block, Op]] = []
    state_holders: list[Op | ForIter | Leave | Raise] = []

    for b in order:
        for phi in b.phis:
            if any((dead_val is not None and v is dead_val) or v is gi for v in phi.incoming):
                return None

        for op in b.ops:
            if op in replaced_ops:
                continue
            if dead_val is not None and any(v is dead_val for v in op.operands()):
                return None

            if any(a is gi for a in op.args):
                if is_single_kill(op, gi):
                    kill_locs.append((b, op))
                    continue

                return None

            st = op.state
            if st is not None and any(v is gi for v in st.values()):
                if any(v is gi for v in st.drops):
                    return None
                if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                    return None
                if st.callee is not None and any(v is gi for v in st.callee.values()):
                    return None
                depths = [d for d, e in enumerate(st.stack) if e.value is gi]
                if len(depths) != 1:
                    return None
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return None

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or has_deeper_handler(d, [st.instr]):
                        return None
                else:
                    if isinstance(op, Generic):
                        pops = op.instr.opinfo.pops(op.instr.oparg)
                        if d >= len(st.stack) - pops:
                            return None

                        if (
                                op.instr.opinfo.name in DEEP_STACK_GENERICS and
                                d >= len(st.stack) - op.instr.oparg - 2
                        ):
                            return None

                    if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                        if op.landing.level > d:
                            return None

                    if has_deeper_handler(d, op_instrs(op)):
                        return None

                state_holders.append(op)

        term = b.term
        if term is None:
            continue
        if dead_val is not None and any(v is dead_val for v in term.operands()):
            return None
        if not any(v is gi for v in term.operands()):
            continue
        if isinstance(term, (Return, Yield, Send)):
            return None

        if isinstance(term, (ForIter, Leave, Raise)):
            st = term.state
            if any(v is gi for v in st.drops):
                return None
            if any(v is gi for _, v in st.pending) or any(v is gi for _, v in st.live):
                return None
            if st.callee is not None and any(v is gi for v in st.callee.values()):
                return None
            depths = [d for d, e in enumerate(st.stack) if e.value is gi]
            if len(depths) != 1:
                return None
            d = depths[0]
            ent = st.stack[d]
            if not ent.owned or ent.local is not None or ent.dup:
                return None

            if st.callee is not None:
                base = len(st.stack) - st.callee.chain()[0].window
                if d >= base or has_deeper_handler(d, [st.instr]):
                    return None
            else:
                instrs = [st.instr]
                if isinstance(term, (ForIter, Raise)):
                    instrs.append(term.instr)
                if has_deeper_handler(d, instrs):
                    return None
                if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                    for_iters.append(term)

            state_holders.append(term)
        else:
            return None

    if not for_iters:
        return None

    # Validate every `ForIter` body begins with `LoadStack(depth)` for the yielded int.
    body_loads: list[tuple[Block, LoadStack]] = []
    for fi in for_iters:
        body = fi.body
        if len(body.preds) != 1 or body.phis or not body.ops:
            return None
        item_op = body.ops[0]
        if not isinstance(item_op, LoadStack) or item_op.depth != len(fi.state.stack):
            return None
        body_loads.append((body, item_op))

    return (kill_locs, state_holders, body_loads)


def _try_virtualize_const_range_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
    try:
        i_gi = def_block.ops.index(gi)
    except ValueError:
        return False

    r = ta.cast(range, ta.cast(Const, gi.args[0]).obj)
    validated = _validate_range_iter_uses(order, gi, {gi})
    if validated is None:
        return False
    kill_locs, state_holders, body_loads = validated

    c_start = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=r.start)))
    c_stop = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=r.stop)))
    c_step = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=r.step)))
    vri = ta.cast(Op, graph.add(graph.arena.alloc(VirtualRangeIter, args=[c_start, c_stop, c_step], state=None)))
    def_block.ops[i_gi:i_gi + 1] = [c_start, c_stop, c_step, vri]

    kills_by_block: dict[Block, set[Op]] = {}
    for kb, kop in kill_locs:
        kills_by_block.setdefault(kb, set()).add(kop)
    for kb, kset in kills_by_block.items():
        kb.ops = [op for op in kb.ops if op not in kset]

    repl_state: dict[Value, Value] = {gi: vri}
    for holder in state_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state, graph.arena)

    repl_items: dict[Value, Value] = {}
    for body, item_op in body_loads:
        ridx = ta.cast(Op, graph.add(graph.arena.alloc(RangeIdx)))
        rbox = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[ridx])))
        body.ops[0:1] = [ridx, rbox]
        repl_items[item_op] = rbox

    graph.replace(repl_items)
    return True


def _try_virtualize_range_iter(
        graph: Graph,
        order: list[Block],
        def_block: Block,
        call_op: Call | CallC,
) -> bool:
    try:
        i_def = def_block.ops.index(call_op)
    except ValueError:
        return False

    nargs = call_op.instr.oparg
    st_call = call_op.state
    if st_call is None or len(st_call.stack) < nargs + 2:
        return False
    fn_ent = st_call.stack[-(nargs + 2)]
    null_ent = st_call.stack[-(nargs + 1)]
    arg_ents = st_call.stack[-nargs:]
    if fn_ent.owned or null_ent.owned:
        return False

    for ent, arg_v in zip(arg_ents, call_op.args[2:]):
        if (
            ent.value is not arg_v or
            ent.local is not None or
            ent.dup or
            arg_v.rep is not Rep.REF or
            isinstance(arg_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

    # Match `Call/CallC(range, ...) -> [Close/Release(owned args) for CallC] -> [CheckBreaker]
    # -> [GuardNoFrameObject] -> [GuardType(range)] -> GetIter(range) -> [Null] -> Close/Release(call_op)`
    # consecutively inside `def_block`.
    k = i_def + 1
    if type(call_op) is CallC:
        rem_closes: dict[Value, int] = {}
        for ent in arg_ents:
            if ent.owned and not (isinstance(ent.value, Const) and is_immortal(ent.value.obj)):
                rem_closes[ent.value] = rem_closes.get(ent.value, 0) + 1
        while k < len(def_block.ops) and rem_closes:
            op_k = def_block.ops[k]
            if (
                (isinstance(op_k, Close) or (isinstance(op_k, Release) and len(op_k.args) == 1)) and
                rem_closes.get(op_k.args[0], 0) > 0
            ):
                v_k = op_k.args[0]
                if rem_closes[v_k] == 1:
                    del rem_closes[v_k]
                else:
                    rem_closes[v_k] -= 1
                k += 1
            else:
                break
        if rem_closes:
            return False
    if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
        k += 1
    if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
        k += 1

    if k < len(def_block.ops):
        maybe_gt = def_block.ops[k]
        if isinstance(maybe_gt, GuardType) and maybe_gt.cls is range and maybe_gt.args[0] is call_op:
            k += 1

    if k >= len(def_block.ops):
        return False
    gi = def_block.ops[k]
    if not (isinstance(gi, GetIter) and gi.kind is range and gi.args[0] is call_op):
        return False
    k += 1
    null_op: Op | None = None
    if k < len(def_block.ops) and isinstance(def_block.ops[k], Null):
        null_op = def_block.ops[k]
        k += 1
    if k >= len(def_block.ops) or not is_single_kill(def_block.ops[k], call_op):
        return False
    end_del = k + 1
    replaced_ops = {op for op in def_block.ops[i_def:end_del] if op is not null_op}

    validated = _validate_range_iter_uses(order, gi, replaced_ops, dead_val=call_op)
    if validated is None:
        return False
    kill_locs, state_holders, body_loads = validated

    # Commit rewrite: unbox range args, emit `VirtualRangeIter(start, stop, step)`, close owned args.
    insert_ops: list[Op] = []

    def _unbox_arg(v: Value) -> Value:
        if isinstance(v, Const) and type(v.obj) is int and -COMPACT_INT_LIMIT < v.obj < COMPACT_INT_LIMIT:
            ci = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=v.obj)))
            insert_ops.append(ci)
            return ci

        u = ta.cast(Op, graph.add(graph.arena.alloc(UnboxInt, args=[v], state=st_call)))
        insert_ops.append(u)
        return u

    raw_args = call_op.args[2:]
    start_v: Value
    stop_v: Value
    step_v: Value
    if nargs == 1:
        c0 = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=0)))
        insert_ops.append(c0)
        start_v = c0
        stop_v = _unbox_arg(raw_args[0])
        c1 = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=1)))
        insert_ops.append(c1)
        step_v = c1

    elif nargs == 2:
        start_v = _unbox_arg(raw_args[0])
        stop_v = _unbox_arg(raw_args[1])
        c1 = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=1)))
        insert_ops.append(c1)
        step_v = c1

    else:
        start_v = _unbox_arg(raw_args[0])
        stop_v = _unbox_arg(raw_args[1])
        step_v = _unbox_arg(raw_args[2])

    const_nonzero_step = isinstance(step_v, ConstInt) and step_v.value != 0
    vri = ta.cast(Op, graph.add(graph.arena.alloc(
        VirtualRangeIter,
        args=[start_v, stop_v, step_v],
        state=None if const_nonzero_step else st_call,
    )))
    insert_ops.append(vri)
    if null_op is not None:
        insert_ops.append(null_op)
    for ent in arg_ents:
        if ent.owned and not (isinstance(ent.value, Const) and is_immortal(ent.value.obj)):
            insert_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[ent.value]))))

    def_block.ops[i_def:end_del] = insert_ops

    # Delete loop-exit `Close(gi)` / `Release(gi)` (VirtualRangeIter owns no heap object).
    kills_by_block: dict[Block, set[Op]] = {}
    for kb, kop in kill_locs:
        kills_by_block.setdefault(kb, set()).add(kop)
    for kb, kset in kills_by_block.items():
        kb.ops = [op for op in kb.ops if op not in kset]

    repl_state: dict[Value, Value] = {gi: vri}
    for holder in state_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state, graph.arena)

    repl_items: dict[Value, Value] = {}
    for body, item_op in body_loads:
        ridx = ta.cast(Op, graph.add(graph.arena.alloc(RangeIdx)))
        rbox = ta.cast(Op, graph.add(graph.arena.alloc(BoxInt, args=[ridx])))
        body.ops[0:1] = [ridx, rbox]
        repl_items[item_op] = rbox

    graph.replace(repl_items)
    return True


def _virtualize_reversed_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level `for x in reversed(seq):` (exact `list` or `tuple`, including
    polymorphic `list | tuple` via `GuardListOrTuple`) with `VirtualSeqIter(reverse=True)`.
    """

    cands: list[tuple[Block, Call]] = [
        (b, op)
        for b in order
        for op in b.ops
        if (
            type(op) is Call and
            not op.kw and
            op.instr.oparg == 1 and
            len(op.args) == 3 and
            isinstance(op.args[0], Const) and
            op.args[0].obj is reversed and
            isinstance(op.args[1], Null) and
            op.state is not None and
            op.state.callee is None
        )
    ]
    if not cands:
        return False

    changed = False
    for def_block, call_op in cands:
        if _try_virtualize_reversed_iter(graph, order, def_block, call_op):
            changed = True

    return changed


def _try_virtualize_reversed_iter(graph: Graph, order: list[Block], def_block: Block, call_op: Call) -> bool:
    try:
        i_def = def_block.ops.index(call_op)
    except ValueError:
        return False

    st_call = call_op.state
    if st_call is None or len(st_call.stack) < 3:
        return False
    fn_ent, null_ent, seq_ent = st_call.stack[-3], st_call.stack[-2], st_call.stack[-1]
    seq = call_op.args[2]
    if (
        fn_ent.owned or
        null_ent.owned or
        seq_ent.value is not seq or
        seq_ent.local is not None or
        seq_ent.dup or
        seq.rep is not Rep.REF or
        isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
    ):
        return False

    if seq.type is not None and seq.type not in (list, tuple):
        return False

    skip_ops: set[Op] = set()
    k = i_def + 1
    if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
        skip_ops.add(def_block.ops[k])
        k += 1

    if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
        skip_ops.add(def_block.ops[k])
        k += 1

    iter_val: Value = call_op
    if k < len(def_block.ops):
        nxt = def_block.ops[k]
        if (
            isinstance(nxt, GuardType) and
            nxt.cls in (_LIST_REV_ITER_TYPE, reversed) and
            nxt.args[0] is call_op
        ):
            skip_ops.add(nxt)

        elif (
            isinstance(nxt, Leaf) and
            nxt.instr.opinfo.name == 'GET_ITER' and
            len(nxt.args) == 1 and
            nxt.args[0] is call_op
        ):
            skip_ops.add(nxt)
            iter_val = nxt

    replaced_ops = skip_ops | {call_op}

    seq_immortal = isinstance(seq, Const) and is_immortal(seq.obj)
    has_for_iter = False
    arg_kill_ops: list[Op] = []
    state_holders: list[Op | ForIter | Leave | Raise] = []

    for b in order:
        for phi in b.phis:
            if any(v is call_op or v is iter_val for v in phi.incoming):
                return False

        for op in b.ops:
            if op in replaced_ops:
                continue
            if iter_val is not call_op and any(v is call_op for v in op.operands()):
                return False

            if any(a is iter_val for a in op.args):
                if isinstance(op, Release) and not op.observed:
                    if op.state is not None and any(v is iter_val for v in op.state.values()):
                        return False
                    arg_kill_ops.append(op)

                elif isinstance(op, Close) and seq_immortal:
                    arg_kill_ops.append(op)

                else:
                    return False

            st = op.state
            if st is not None and any(v is iter_val for v in st.values()):
                if any(v is iter_val for v in st.drops):
                    return False
                if any(v is iter_val for _, v in st.pending) or any(v is iter_val for _, v in st.live):
                    return False
                if st.callee is not None and any(v is iter_val for v in st.callee.values()):
                    return False
                depths = [d for d, e in enumerate(st.stack) if e.value is iter_val]
                if len(depths) != 1:
                    return False
                d = depths[0]
                ent = st.stack[d]
                if not ent.owned or ent.local is not None or ent.dup:
                    return False

                if st.callee is not None:
                    base = len(st.stack) - st.callee.chain()[0].window
                    if d >= base or has_deeper_handler(d, [st.instr]):
                        return False
                else:
                    if isinstance(op, Generic):
                        pops = op.instr.opinfo.pops(op.instr.oparg)
                        if d >= len(st.stack) - pops:
                            return False

                        if (
                                op.instr.opinfo.name in DEEP_STACK_GENERICS and
                                d >= len(st.stack) - op.instr.oparg - 2
                        ):
                            return False

                    if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                        if op.landing.level > d:
                            return False

                    if has_deeper_handler(d, op_instrs(op)):
                        return False

                state_holders.append(op)

        term = b.term
        if term is None:
            continue
        if iter_val is not call_op and any(v is call_op for v in term.operands()):
            return False
        if not any(v is iter_val for v in term.operands()):
            continue
        if isinstance(term, (Return, Yield, Send)):
            return False

        if isinstance(term, (ForIter, Leave, Raise)):
            st = term.state
            if any(v is iter_val for v in st.drops):
                return False
            if any(v is iter_val for _, v in st.pending) or any(v is iter_val for _, v in st.live):
                return False
            if st.callee is not None and any(v is iter_val for v in st.callee.values()):
                return False
            depths = [d for d, e in enumerate(st.stack) if e.value is iter_val]
            if len(depths) != 1:
                return False
            d = depths[0]
            ent = st.stack[d]
            if not ent.owned or ent.local is not None or ent.dup:
                return False

            if st.callee is not None:
                base = len(st.stack) - st.callee.chain()[0].window
                if d >= base or has_deeper_handler(d, [st.instr]):
                    return False
            else:
                instrs = [st.instr]
                if isinstance(term, (ForIter, Raise)):
                    instrs.append(term.instr)
                if has_deeper_handler(d, instrs):
                    return False
                if isinstance(term, ForIter) and d == len(st.stack) - 2 and isinstance(st.stack[-1].value, Null):
                    has_for_iter = True

            state_holders.append(term)
        else:
            return False

    if not has_for_iter:
        return False

    cls = seq.type if seq.type in (list, tuple) else None
    insert_ops: list[Op] = []
    if cls is None:
        insert_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(GuardListOrTuple, args=[seq], state=st_call))))

    if seq_ent.owned:
        seq_own: Value = seq
    else:
        dup_op = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[seq], type=cls)))
        seq_own = dup_op
        insert_ops.append(dup_op)

    vsi = ta.cast(Op, graph.add(graph.arena.alloc(VirtualSeqIter, kind=cls, reverse=True, args=[seq_own])))
    insert_ops.append(vsi)

    end_del = i_def + 1 + len(skip_ops)
    def_block.ops[i_def:end_del] = insert_ops

    for kop in arg_kill_ops:
        kop.args = [seq_own if a is iter_val else a for a in kop.args]

    repl_state: dict[Value, Value] = {iter_val: vsi}
    for holder in state_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state, graph.arena)

    return True


def _virtualize_tuple_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace `VirtualSeqIter(tuple, BuildTuple(a0..a_{k-1}))` (`1 <= k <= 4`, forward or reversed, e.g.
    `for r in (a0, a1):`) with `VirtualTupleIter(e0..e_{k-1})`, eliminating the temporary `PyTupleObject`
    allocation/deallocation while keeping elements in SSA registers.
    """

    cands: list[tuple[Block, VirtualSeqIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if (
            isinstance(op, VirtualSeqIter) and op.kind is tuple and
            isinstance(op.args[0], BuildTuple) and 1 <= len(op.args[0].args) <= 4
        )
    ]
    if not cands:
        return False

    changed = False
    for def_block, vsi in cands:
        if _try_virtualize_tuple_iter(graph, order, def_block, vsi):
            changed = True

    return changed


def _try_virtualize_tuple_iter(
        graph: Graph,
        order: list[Block],
        def_block: Block,
        vsi: VirtualSeqIter,
) -> bool:
    try:
        i_vsi = def_block.ops.index(vsi)
    except ValueError:
        return False

    bt = vsi.args[0]
    if not isinstance(bt, BuildTuple):
        return False

    try:
        i_bt = def_block.ops.index(bt)
    except ValueError:
        return False

    if i_bt >= i_vsi:
        return False

    # Validate ops between `bt` and `vsi`: non-clobbering, non-leaving, not touching `bt` or killing borrowed args.
    arg_kinds = [
        'ssa' if own else classify_src(def_block, i_bt, a)
        for a, own in zip(bt.args, bt.owned)
    ]
    for mid in def_block.ops[i_bt + 1:i_vsi]:
        if mid.LEAVES or mid.state is not None or not is_non_clobbering(mid):
            return False
        if any(v is bt for v in mid.operands()):
            return False

        for a, kind in zip(bt.args, arg_kinds):
            if op_kills_src(mid, a, kind):
                return False

    # Verify `bt` has NO uses anywhere outside `vsi` and non-observed `Close`/`Release` kill ops,
    # and collect every `FrameState` holder referencing `vsi`.
    bt_kills: list[tuple[Block, Op]] = []
    vsi_holders: list[Op | ForIter | Leave | Raise] = []
    for b in order:
        for phi in b.phis:
            if any(v is bt or v is vsi for v in phi.incoming):
                return False

        for op in b.ops:
            if op is bt or op is vsi:
                continue
            if any(a is vsi for a in op.args):
                return False
            if op.state is not None and any(v is bt for v in op.state.values()):
                return False

            if any(a is bt for a in op.args):
                if isinstance(op, Close) and op.args[0] is bt:
                    bt_kills.append((b, op))

                elif isinstance(op, Release) and not op.observed:
                    bt_kills.append((b, op))

                else:
                    return False

            if op.state is not None and any(v is vsi for v in op.state.values()):
                vsi_holders.append(op)

        term = b.term
        if term is None:
            continue
        if any(v is bt for v in term.operands()):
            return False

        if any(v is vsi for v in term.operands()):
            if isinstance(term, (ForIter, Leave, Raise)):
                vsi_holders.append(term)
            else:
                return False

    # Commit rewrite: take owned refs for every tuple element (stealing owned, Duping borrowed).
    dups: list[Op] = []
    elems: list[Value] = []
    for a, own in zip(bt.args, bt.owned):
        if own:
            elems.append(a)
        else:
            dup = ta.cast(Op, graph.add(graph.arena.alloc(Dup, args=[a], type=a.type)))
            dups.append(dup)
            elems.append(dup)

    vti = ta.cast(Op, graph.add(graph.arena.alloc(VirtualTupleIter, reverse=vsi.reverse, args=elems)))
    # Replace `vsi` with `[...dups, vti]` and remove `bt` (i_vsi > i_bt).
    def_block.ops[i_vsi:i_vsi + 1] = [*dups, vti]
    del def_block.ops[i_bt]

    # Rewrite all `Close(bt)` / `Release(..., bt, ...)` to close every owned element.
    kills_by_block: dict[Block, set[Op]] = {}
    for kb, kop in bt_kills:
        kills_by_block.setdefault(kb, set()).add(kop)

    for kb, kset in kills_by_block.items():
        new_ops: list[Op] = []
        for op in kb.ops:
            if op not in kset:
                new_ops.append(op)
                continue

            if isinstance(op, Close):
                for e in elems:
                    new_ops.append(ta.cast(Op, graph.add(graph.arena.alloc(Close, args=[e]))))

            elif isinstance(op, Release):
                if op.args[0] is bt:
                    tail: list[Value] = []
                    for a in op.args[1:]:
                        if a is bt:
                            tail.extend(elems)
                        else:
                            tail.append(a)

                    for m in range(len(elems)):
                        new_ops.append(ta.cast(Op, graph.add(
                            graph.arena.alloc(Release, args=[*elems[m:], *tail], at=op.at, state=op.state),
                        )))
                else:
                    new_args: list[Value] = []
                    for a in op.args:
                        if a is bt:
                            new_args.extend(elems)
                        else:
                            new_args.append(a)

                    op.args = new_args
                    new_ops.append(op)

        kb.ops = new_ops

    repl_state: dict[Value, Value] = {vsi: vti}
    for holder in vsi_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state, graph.arena)

    return True
