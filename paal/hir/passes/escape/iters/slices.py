"""Slice-copy elimination for `VirtualSeqIter` (`for x in xs[a:b]:` over `list`, `bytes`, `tuple`)."""
import typing as ta

from .....utils import check
from ....ir.graphs import NON_CLOBBERING_TERM_SET
from ....ir.graphs import Block
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.graphs import dominators
from ....ir.ops import AllocInstance
from ....ir.ops import BackEdge
from ....ir.ops import BytesSlice
from ....ir.ops import CallRecord
from ....ir.ops import CheckBreaker
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import GuardType
from ....ir.ops import Leaf
from ....ir.ops import ListSlice
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.ops import TupleSlice
from ....ir.ops import VirtualSeqIter
from ....ir.optraits import LIST_MUT_OPS
from ....ir.optraits import VIRTUAL_LOOP_ITER_SET
from ....ir.values import Value
from ...guards import is_non_clobbering
from ..common import COMPACT_INT_LIMIT
from ..common import doms


##


def _is_slice_iter_candidate(op: Op) -> bool:
    if not isinstance(op, VirtualSeqIter) or op.reverse or op.sliced:
        return False
    src = op.args[0]
    if op.kind is list and isinstance(src, ListSlice):
        return True
    if op.kind is bytes and isinstance(src, BytesSlice):
        return True
    if op.kind is tuple and isinstance(src, TupleSlice):
        return True
    if op.kind is tuple and isinstance(src, Leaf):
        return (
            (src.instr.opinfo.name == 'BINARY_SLICE' and len(src.args) == 3) or
            (src.instr.opinfo.name == 'BINARY_OP' and src.instr.oparg == 26 and len(src.args) == 2)
        )
    return False


def _check_tuple_leaf_slice(
        order: list[Block],
        idom: ta.Mapping[Block, Block | None],
        def_block: Block,
        i_sl: int,
        i_vsi: int,
        sl: Leaf,
) -> tuple[GuardType | None, bool, tuple[int, int, int]] | None:
    seq_v = sl.args[0]
    if len(sl.args) == 3:
        start_v, stop_v = sl.args[1], sl.args[2]
        if not isinstance(start_v, Const) or not isinstance(stop_v, Const):
            return None
        s_obj, e_obj = start_v.obj, stop_v.obj
    else:
        slc_v = sl.args[1]
        if not isinstance(slc_v, Const) or type(slc_v.obj) is not slice or slc_v.obj.step is not None:
            return None
        s_obj, e_obj = slc_v.obj.start, slc_v.obj.stop

    has_seq_gt = (
        seq_v.type is tuple or
        any(
            isinstance(o, GuardType) and o.cls is tuple and o.args[0] is seq_v and doms(idom, b_gt, def_block)
            for b_gt in order
            for o in b_gt.ops
        )
    )
    need_seq_gt = False
    if not has_seq_gt:
        if sl.state is None:
            return None
        need_seq_gt = True

    if s_obj is not None and not (type(s_obj) is int and -COMPACT_INT_LIMIT < s_obj < COMPACT_INT_LIMIT):
        return None
    if e_obj is not None and not (type(e_obj) is int and -COMPACT_INT_LIMIT < e_obj < COMPACT_INT_LIMIT):
        return None

    none_mask_t = (1 if s_obj is None else 0) | (2 if e_obj is None else 0)
    tuple_bounds = (0 if s_obj is None else s_obj, 0 if e_obj is None else e_obj, none_mask_t)

    gt_sl: GuardType | None = None
    if i_sl + 1 < i_vsi:
        cand_gt = def_block.ops[i_sl + 1]
        if isinstance(cand_gt, GuardType) and cand_gt.cls is tuple and cand_gt.args[0] is sl:
            gt_sl = cand_gt
    if need_seq_gt and gt_sl is None:
        return None

    return gt_sl, need_seq_gt, tuple_bounds


def _collect_slice_kills(
        order: list[Block],
        sl: Op,
        vsi: VirtualSeqIter,
        gt_sl: GuardType | None,
) -> list[Op] | None:
    """Verify `sl` is used ONLY by `vsi`, optional `gt_sl`, and non-observed kills (`Close`/`Release`)."""

    sl_kills: list[Op] = []
    for b in order:
        if any(v is sl for phi in b.phis for v in phi.incoming):
            return None
        for op in b.ops:
            if op is sl or op is vsi or op is gt_sl:
                continue
            if op.state is not None and any(v is sl for v in op.state.values()):
                return None
            if any(a is sl for a in op.args):
                if isinstance(op, Close) or (isinstance(op, Release) and not op.observed):
                    sl_kills.append(op)
                else:
                    return None
        if b.term is not None and any(v is sl for v in b.term.operands()):
            return None
    return sl_kills


def _find_slice_loop_body(
        order: list[Block],
        idom: ta.Mapping[Block, Block | None],
        index: dict[Block, int],
        def_block: Block,
        vsi: VirtualSeqIter,
) -> tuple[Block, set[Block]] | None:
    headers = [
        b for b in order
        if (
            isinstance(b.term, ForIter) and
            b.term.state.callee is None and
            len(b.term.state.stack) >= 2 and
            b.term.state.stack[-2].value is vsi
        )
    ]
    if len(headers) != 1:
        return None
    header = headers[0]
    if not (isinstance(def_block.term, Jump) and def_block.term.target is header):
        return None

    body: set[Block] = {header}
    for b in order:
        if header in b.successors() and doms(idom, header, b):
            work = [b]
            while work:
                at = work.pop()
                if at in body:
                    continue
                body.add(at)
                work.extend(p for p in at.preds if p in index)

    if def_block in body or not all(doms(idom, header, b) for b in body):
        return None
    return header, body


def _collect_resumed_redirects(
        order: list[Block],
        body: set[Block],
) -> tuple[list[tuple[Block, Block, int]], set[Block]] | None:
    resumed_redirs: list[tuple[Block, Block, int]] = []
    resumed_set: set[Block] = set()

    for b in body:
        if not any(isinstance(op, Resumed) for op in b.ops):
            continue
        if not (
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
            return None

        jb = b.term.target
        c_i = jb.preds.index(b)
        res_v = b.ops[0]
        for ob in order:
            if ob is b:
                continue
            if any(v is res_v for op in ob.ops for v in op.operands()):
                return None
            if ob.term is not None and any(v is res_v for v in ob.term.operands()):
                return None
            for phi in ob.phis:
                for pi, pv in enumerate(phi.incoming):
                    if pv is res_v and not (ob is jb and pi == c_i):
                        return None

        resumed_redirs.append((b, jb, c_i))
        resumed_set.add(b)

    return resumed_redirs, resumed_set


def _validate_slice_loop_body(
        body: set[Block],
        header: Block,
        resumed_set: set[Block],
        is_immut_sl: bool,
) -> tuple[list[BackEdge], list[Release]] | None:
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
                    if isinstance(op.args[0], (AllocInstance, CallRecord)):
                        return None
                    quiet_rels.append(op)
            elif not is_non_clobbering(op) or (not is_immut_sl and type(op) in LIST_MUT_OPS):
                return None

        term = b.term
        if type(term) in NON_CLOBBERING_TERM_SET:
            pass
        elif isinstance(term, ForIter):
            if b is not header:
                if not (
                    term.state.callee is None and
                    len(term.state.stack) >= 2 and
                    type(term.state.stack[-2].value) in VIRTUAL_LOOP_ITER_SET
                ):
                    return None
        else:
            return None

    return back_edges, quiet_rels


def _validate_vsi_external_uses(
        order: list[Block],
        def_block: Block,
        i_vsi: int,
        vsi: VirtualSeqIter,
        body: set[Block],
        is_immut_sl: bool,
) -> bool:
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
                        (not is_immut_sl and type(op) in LIST_MUT_OPS)
                    )
                    for op in b.ops[i_vsi + 1:]
                ) or
                (b.term is not None and any(v is vsi for v in b.term.operands()))
            ):
                return False
            continue

        if (
            any(v is vsi for op in b.ops for v in op.operands()) or
            (b.term is not None and any(v is vsi for v in b.term.operands()))
        ):
            if not (isinstance(b.term, Leave) and not b.ops):
                return False

    return True


def _commit_slice_iter(
        graph: Graph,
        def_block: Block,
        i_sl: int,
        sl: ListSlice | BytesSlice | TupleSlice | Leaf,
        vsi: VirtualSeqIter,
        gt_sl: GuardType | None,
        need_seq_gt: bool,
        tuple_bounds: tuple[int, int, int] | None,
        sl_kills: list[Op],
        is_immut_sl: bool,
        back_edges: list[BackEdge],
        quiet_rels: list[Release],
        resumed_redirs: list[tuple[Block, Block, int]],
) -> None:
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


def virtualize_list_slice_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Eliminate `ListSlice` / `BytesSlice` / `tuple` `BINARY_SLICE` copy when immediately consumed by a
    `VirtualSeqIter(list|bytes|tuple)` whose loop body is non-clobbering and (for `list`) never mutates any
    list (`for x in xs[a:b]:`). Marks list-loop `BackEdge`s `deopt_on_pending` so signal handlers cannot mutate
    `xs` mid-loop, and redirects cold spliced `resumed` blocks inside the loop to `Leave` (materializing the
    exact pre-mutation slice on cold exits).
    """

    cands: list[tuple[Block, VirtualSeqIter]] = [
        (b, ta.cast(VirtualSeqIter, op))
        for b in order
        for op in b.ops
        if _is_slice_iter_candidate(op)
    ]
    if not cands:
        return False

    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}

    for def_block, vsi in cands:
        if def_block not in index:
            continue
        sl = vsi.args[0]
        if not isinstance(sl, (ListSlice, BytesSlice, TupleSlice, Leaf)):
            continue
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
        if isinstance(sl, Leaf):
            t_info = _check_tuple_leaf_slice(order, idom, def_block, i_sl, i_vsi, sl)
            if t_info is None:
                continue
            gt_sl, need_seq_gt, tuple_bounds = t_info

        if any(
            mid is not gt_sl and (not is_non_clobbering(mid) or (not is_immut_sl and type(mid) in LIST_MUT_OPS))
            for mid in def_block.ops[i_sl + 1:i_vsi]
        ):
            continue

        sl_kills = _collect_slice_kills(order, sl, vsi, gt_sl)
        if sl_kills is None:
            continue

        loop_info = _find_slice_loop_body(order, idom, index, def_block, vsi)
        if loop_info is None:
            continue
        header, body = loop_info

        res_info = _collect_resumed_redirects(order, body)
        if res_info is None:
            continue
        resumed_redirs, resumed_set = res_info

        body_info = _validate_slice_loop_body(body, header, resumed_set, is_immut_sl)
        if body_info is None:
            continue
        back_edges, quiet_rels = body_info

        if not _validate_vsi_external_uses(order, def_block, i_vsi, vsi, body, is_immut_sl):
            continue

        _commit_slice_iter(
            graph,
            def_block,
            i_sl,
            sl,
            vsi,
            gt_sl,
            need_seq_gt,
            tuple_bounds,
            sl_kills,
            is_immut_sl,
            back_edges,
            quiet_rels,
            resumed_redirs,
        )
        return True

    return False
