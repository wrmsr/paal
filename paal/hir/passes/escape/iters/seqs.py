"""Sequence iterator virtualization (`tuple`, `list`, `bytes`, `str`, integer `array.array`)."""
import array
import typing as ta

from .....cpy.layout import array_layout
from ....ir.graphs import Block
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import is_graph_immortal
from ....ir.ops import Const
from ....ir.ops import Dup
from ....ir.ops import GetIter
from ....ir.ops import LoadLocal
from ....ir.ops import LoadStack
from ....ir.ops import Op
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import UnboxNumber
from ....ir.ops import VirtualSeqIter
from ....ir.values import Value
from .common import find_steal_kill_after
from .common import rewrite_iter_holders
from .common import rewrite_range_body_loads
from .common import scan_iter_uses


##


_ARR = array_layout()


def virtualize_seq_iters(graph: Graph, order: list[Block]) -> bool:
    cands: list[tuple[Block, GetIter]] = [
        (b, op)
        for b in order
        for op in b.ops
        if (
            isinstance(op, GetIter) and
            type(op.kind) is type and
            op.kind in (tuple, list, bytes, str, array.array)
        )
    ]
    if not cands:
        return False

    changed = False
    for def_block, gi in cands:
        if _try_virtualize_seq_iter(graph, order, def_block, gi):
            changed = True
    return changed


def _collect_array_int_body_loads(
        order: list[Block],
        for_iters: list[ForIter],
) -> list[tuple[Block, LoadStack]] | None:
    if not (_ARR.valid and _ARR.sizeof_c_int == 4 and _ARR.sizeof_c_long_long == 8):
        return None

    array_body_loads: list[tuple[Block, LoadStack]] = []
    item_vals: set[Value] = set()
    item_locals: set[int] = set()

    for fi in for_iters:
        body = fi.body
        if len(body.preds) != 1 or body.phis or not body.ops:
            return None
        item_op = body.ops[0]
        if not isinstance(item_op, LoadStack) or item_op.depth != len(fi.state.stack):
            return None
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
                return None
            if isinstance(op, UnboxInt) and op.args[0] in item_vals:
                has_unbox_int = True

    if not has_unbox_int:
        return None
    return array_body_loads


def _try_virtualize_seq_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
    try:
        i_def = def_block.ops.index(gi)
    except ValueError:
        return False

    seq = gi.args[0]
    seq_immortal = isinstance(seq, Const) and is_graph_immortal(graph, seq.obj)
    steal_next, steal_idx = find_steal_kill_after(def_block, i_def, seq)
    skip_ops: set[Op] = {steal_next} if steal_next is not None else set()

    scan = scan_iter_uses(
        order,
        gi,
        skip_ops,
        kill_mode='release_or_immortal_close',
        seq_immortal=seq_immortal,
    )
    if scan is None:
        return False

    array_body_loads: list[tuple[Block, LoadStack]] = []
    if gi.kind is array.array:
        checked_loads = _collect_array_int_body_loads(order, scan.for_iters)
        if checked_loads is None:
            return False
        array_body_loads = checked_loads

    unboxed_int = gi.kind is array.array
    if steal_next is not None:
        seq_own = seq
        del def_block.ops[steal_idx]
        vsi = ta.cast(Op, graph.add(VirtualSeqIter(
            kind=gi.kind, unboxed_int=unboxed_int, args=[seq_own],
        )))
        def_block.ops[i_def] = vsi
    else:
        seq_own = ta.cast(Op, graph.add(Dup(args=[seq], type=gi.kind)))
        vsi = ta.cast(Op, graph.add(VirtualSeqIter(
            kind=gi.kind, unboxed_int=unboxed_int, args=[seq_own],
        )))
        def_block.ops[i_def:i_def + 1] = [seq_own, vsi]

    for kop in scan.arg_kill_ops:
        kop.args = [seq_own if a is gi else a for a in kop.args]

    rewrite_iter_holders(graph, gi, vsi, scan.state_holders)
    if array_body_loads:
        rewrite_range_body_loads(graph, array_body_loads)

    return True
