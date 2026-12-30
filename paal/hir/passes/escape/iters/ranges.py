"""`range(...)` and constant `range` iterator virtualization (`VirtualRangeIter` + `RangeIdx`)."""
import typing as ta

from ....ir.graphs import Block
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import is_graph_immortal
from ....ir.ops import BuildEmptyDict
from ....ir.ops import BuildEmptySet
from ....ir.ops import BuildList
from ....ir.ops import Call
from ....ir.ops import CallC
from ....ir.ops import CheckBreaker
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstInt
from ....ir.ops import GetIter
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardType
from ....ir.ops import LoadStack
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import SwapLocal
from ....ir.ops import UnboxInt
from ....ir.ops import VirtualBoundMethod
from ....ir.ops import VirtualEmptyDict
from ....ir.ops import VirtualFunc
from ....ir.ops import VirtualRangeIter
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.states import StackEntry
from ....ir.values import Value
from ..common import COMPACT_INT_LIMIT
from ..common import is_single_kill
from .common import delete_kill_locs
from .common import rewrite_iter_holders
from .common import rewrite_range_body_loads
from .common import scan_iter_uses


##


def virtualize_range_iters(graph: Graph, order: list[Block]) -> bool:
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


def _collect_range_body_loads(for_iters: list[ForIter]) -> list[tuple[Block, LoadStack]] | None:
    """Validate every `ForIter` body begins with `LoadStack(depth)` for the yielded int."""

    body_loads: list[tuple[Block, LoadStack]] = []
    for fi in for_iters:
        body = fi.body
        if len(body.preds) != 1 or body.phis or not body.ops:
            return None
        item_op = body.ops[0]
        if not isinstance(item_op, LoadStack) or item_op.depth != len(fi.state.stack):
            return None
        body_loads.append((body, item_op))
    return body_loads


def _try_virtualize_const_range_iter(graph: Graph, order: list[Block], def_block: Block, gi: GetIter) -> bool:
    try:
        i_gi = def_block.ops.index(gi)
    except ValueError:
        return False

    r = ta.cast(range, ta.cast(Const, gi.args[0]).obj)
    scan = scan_iter_uses(order, gi, {gi}, kill_mode='single_kill')
    if scan is None:
        return False

    body_loads = _collect_range_body_loads(scan.for_iters)
    if body_loads is None:
        return False

    c_start = ta.cast(Op, graph.add(ConstInt(value=r.start)))
    c_stop = ta.cast(Op, graph.add(ConstInt(value=r.stop)))
    c_step = ta.cast(Op, graph.add(ConstInt(value=r.step)))
    vri = ta.cast(Op, graph.add(VirtualRangeIter(args=[c_start, c_stop, c_step], state=None)))
    def_block.ops[i_gi:i_gi + 1] = [c_start, c_stop, c_step, vri]

    delete_kill_locs(scan.kill_locs)
    rewrite_iter_holders(graph, gi, vri, scan.state_holders)
    rewrite_range_body_loads(graph, body_loads)
    return True


def _is_comp_setup_op(op: Op) -> bool:
    """Pure, non-leaving inline comprehension setup op allowed between `Call(range)` and `GetIter(range)`."""

    if op.state is not None:
        return False
    if isinstance(op, SwapLocal):
        return len(op.args) == 1 and isinstance(op.args[0], Null)
    if isinstance(op, BuildList):
        return len(op.args) == 0
    return isinstance(op, (BuildEmptyDict, BuildEmptySet, Null, Const, ConstInt))


def _match_range_call_span(
        graph: Graph,
        def_block: Block,
        i_def: int,
        call_op: Call | CallC,
        arg_ents: ta.Sequence[StackEntry],
) -> tuple[GetIter, list[Op], Op | None, int] | None:
    """
    Match `Call/CallC(range, ...) -> [Close/Release(owned args) for CallC] -> [CheckBreaker] ->
    [GuardNoFrameObject] -> [GuardType(range)] -> [inline comp setup ops] -> GetIter(range) ->
    [Null] -> Close/Release(call_op)`.
    """

    k = i_def + 1
    if type(call_op) is CallC:
        rem_closes: dict[Value, int] = {}
        for ent in arg_ents:
            if ent.owned and not (isinstance(ent.value, Const) and is_graph_immortal(graph, ent.value.obj)):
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
            return None

    if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
        k += 1
    if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
        k += 1
    if k < len(def_block.ops):
        maybe_gt = def_block.ops[k]
        if isinstance(maybe_gt, GuardType) and maybe_gt.cls is range and maybe_gt.args[0] is call_op:
            k += 1

    mid_ops: list[Op] = []
    while k < len(def_block.ops) and _is_comp_setup_op(def_block.ops[k]):
        mid_ops.append(def_block.ops[k])
        k += 1

    if k >= len(def_block.ops):
        return None
    gi = def_block.ops[k]
    if not (isinstance(gi, GetIter) and gi.kind is range and gi.args[0] is call_op):
        return None
    k += 1

    null_op: Op | None = None
    if k < len(def_block.ops) and isinstance(def_block.ops[k], Null):
        null_op = def_block.ops[k]
        k += 1
    if k >= len(def_block.ops) or not is_single_kill(def_block.ops[k], call_op):
        return None

    return gi, mid_ops, null_op, k + 1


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
            isinstance(arg_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc))
        ):
            return False

    matched = _match_range_call_span(graph, def_block, i_def, call_op, arg_ents)
    if matched is None:
        return False
    gi, mid_ops, null_op, end_del = matched

    kept_set = set(mid_ops)
    if null_op is not None:
        kept_set.add(null_op)
    replaced_ops = {op for op in def_block.ops[i_def:end_del] if op not in kept_set}
    scan = scan_iter_uses(order, gi, replaced_ops, kill_mode='single_kill', dead_val=call_op)
    if scan is None:
        return False

    body_loads = _collect_range_body_loads(scan.for_iters)
    if body_loads is None:
        return False

    insert_ops: list[Op] = []

    def _unbox_arg(v: Value) -> Value:
        if isinstance(v, Const) and type(v.obj) is int and -COMPACT_INT_LIMIT < v.obj < COMPACT_INT_LIMIT:
            ci = ta.cast(Op, graph.add(ConstInt(value=v.obj)))
            insert_ops.append(ci)
            return ci
        u = ta.cast(Op, graph.add(UnboxInt(args=[v], state=st_call)))
        insert_ops.append(u)
        return u

    raw_args = call_op.args[2:]
    if nargs == 1:
        c0 = ta.cast(Op, graph.add(ConstInt(value=0)))
        insert_ops.append(c0)
        start_v: Value = c0
        stop_v: Value = _unbox_arg(raw_args[0])
        c1 = ta.cast(Op, graph.add(ConstInt(value=1)))
        insert_ops.append(c1)
        step_v: Value = c1
    elif nargs == 2:
        start_v = _unbox_arg(raw_args[0])
        stop_v = _unbox_arg(raw_args[1])
        c1 = ta.cast(Op, graph.add(ConstInt(value=1)))
        insert_ops.append(c1)
        step_v = c1
    else:
        start_v = _unbox_arg(raw_args[0])
        stop_v = _unbox_arg(raw_args[1])
        step_v = _unbox_arg(raw_args[2])

    const_nonzero_step = isinstance(step_v, ConstInt) and step_v.value != 0
    vri = ta.cast(Op, graph.add(VirtualRangeIter(
        args=[start_v, stop_v, step_v],
        state=None if const_nonzero_step else st_call,
    )))
    insert_ops.append(vri)
    for ent in arg_ents:
        if ent.owned and not (isinstance(ent.value, Const) and is_graph_immortal(graph, ent.value.obj)):
            insert_ops.append(ta.cast(Op, graph.add(Close(args=[ent.value]))))
    insert_ops.extend(mid_ops)
    if null_op is not None:
        insert_ops.append(null_op)

    def_block.ops[i_def:end_del] = insert_ops
    delete_kill_locs(scan.kill_locs)
    rewrite_iter_holders(graph, gi, vri, scan.state_holders)
    rewrite_range_body_loads(graph, body_loads)
    return True
