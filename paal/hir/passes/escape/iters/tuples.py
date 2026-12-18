"""Inline small-tuple iterator virtualization (`for x in (a, b):` -> `VirtualTupleIter`)."""
import typing as ta

from ....ir.graphs import Block
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.ops import BuildTuple
from ....ir.ops import Close
from ....ir.ops import Dup
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import VirtualSeqIter
from ....ir.ops import VirtualTupleIter
from ....ir.values import Value
from ...guards import is_non_clobbering
from ...refcounts import classify_src
from ...refcounts import op_kills_src
from .common import rewrite_iter_holders


##


def virtualize_tuple_iters(graph: Graph, order: list[Block]) -> bool:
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
            isinstance(op, VirtualSeqIter) and
            op.kind is tuple and
            isinstance(op.args[0], BuildTuple) and
            1 <= len(op.args[0].args) <= 4
        )
    ]
    if not cands:
        return False

    changed = False
    for def_block, vsi in cands:
        if _try_virtualize_tuple_iter(graph, order, def_block, vsi):
            changed = True
    return changed


def _validate_tuple_iter_uses(
        order: list[Block],
        bt: BuildTuple,
        vsi: VirtualSeqIter,
) -> tuple[list[tuple[Block, Op]], list[Op | ForIter | Leave | Raise]] | None:
    bt_kills: list[tuple[Block, Op]] = []
    vsi_holders: list[Op | ForIter | Leave | Raise] = []

    for b in order:
        for phi in b.phis:
            if any(v is bt or v is vsi for v in phi.incoming):
                return None

        for op in b.ops:
            if op is bt or op is vsi:
                continue
            if any(a is vsi for a in op.args):
                return None
            if op.state is not None and any(v is bt for v in op.state.values()):
                return None

            if any(a is bt for a in op.args):
                if isinstance(op, Close) and op.args[0] is bt:
                    bt_kills.append((b, op))
                elif isinstance(op, Release) and not op.observed:
                    bt_kills.append((b, op))
                else:
                    return None

            if op.state is not None and any(v is vsi for v in op.state.values()):
                vsi_holders.append(op)

        term = b.term
        if term is None:
            continue
        if any(v is bt for v in term.operands()):
            return None
        if any(v is vsi for v in term.operands()):
            if isinstance(term, (ForIter, Leave, Raise)):
                vsi_holders.append(term)
            else:
                return None

    return bt_kills, vsi_holders


def _rewrite_tuple_iter_kills(
        graph: Graph,
        bt: BuildTuple,
        elems: list[Value],
        bt_kills: list[tuple[Block, Op]],
) -> None:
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

    validated = _validate_tuple_iter_uses(order, bt, vsi)
    if validated is None:
        return False
    bt_kills, vsi_holders = validated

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
    def_block.ops[i_vsi:i_vsi + 1] = [*dups, vti]
    del def_block.ops[i_bt]

    _rewrite_tuple_iter_kills(graph, bt, elems, bt_kills)
    rewrite_iter_holders(graph, vsi, vti, vsi_holders)
    return True
