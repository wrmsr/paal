"""`enumerate(seq)` iterator virtualization (`VirtualEnumIter` + `EnumIdx`)."""
import typing as ta

from ....ir.graphs import Block
from ....ir.graphs import Graph
from ....ir.graphs import dominators
from ....ir.graphs import is_graph_immortal
from ....ir.ops import BoxInt
from ....ir.ops import Call
from ....ir.ops import CheckBreaker
from ....ir.ops import Const
from ....ir.ops import Dup
from ....ir.ops import EnumIdx
from ....ir.ops import GuardListOrTuple
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardType
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import VirtualBoundMethod
from ....ir.ops import VirtualEmptyDict
from ....ir.ops import VirtualEnumIter
from ....ir.ops import VirtualFunc
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.values import Value
from ..common import doms
from .common import plan_pair_unpack_bodies
from .common import rewrite_iter_holders
from .common import scan_iter_uses


##


def virtualize_enum_iters(graph: Graph, order: list[Block]) -> bool:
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
        seq.rep is not Rep.REF or
        isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc))
    ):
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

    seq_immortal = isinstance(seq, Const) and is_graph_immortal(graph, seq.obj)
    scan = scan_iter_uses(
        order,
        call_op,
        skip_ops,
        kill_mode='release_or_immortal_close',
        seq_immortal=seq_immortal,
    )
    if scan is None:
        return False

    body_plans = plan_pair_unpack_bodies(order, scan.for_iters)
    if body_plans is None:
        return False

    cls = seq.type if (seq.type is list or seq.type is tuple or seq.type is str) else None
    if cls is None:
        idom = dominators(order)
        for b_gt in order:
            if not doms(idom, b_gt, def_block):
                continue
            for o_gt in b_gt.ops:
                if b_gt is def_block and o_gt is call_op:
                    break
                if (
                        isinstance(o_gt, GuardType) and
                        o_gt.args[0] is seq and
                        (o_gt.cls is list or o_gt.cls is tuple or o_gt.cls is str)
                ):
                    cls = o_gt.cls
                    break
            if cls is not None:
                break
    insert_ops: list[Op] = []
    if cls is None:
        insert_ops.append(ta.cast(Op, graph.add(GuardListOrTuple(args=[seq], state=st_call))))

    if seq_ent.owned:
        seq_own: Value = seq
    else:
        dup_op = ta.cast(Op, graph.add(Dup(args=[seq], type=cls)))
        seq_own = dup_op
        insert_ops.append(dup_op)

    vei = ta.cast(Op, graph.add(VirtualEnumIter(kind=cls, args=[seq_own])))
    insert_ops.append(vei)

    end_del = i_def + 1 + len(skip_ops)
    def_block.ops[i_def:end_del] = insert_ops

    for kop in scan.arg_kill_ops:
        kop.args = [seq_own if a is call_op else a for a in kop.args]

    rewrite_iter_holders(graph, call_op, vei, scan.state_holders)

    repl_items: dict[Value, Value] = {}
    for plan in body_plans:
        plan.pair_op.type = str if cls is str else None
        eidx = ta.cast(Op, graph.add(EnumIdx()))
        ebox = ta.cast(Op, graph.add(BoxInt(args=[eidx])))
        new_body_ops: list[Op] = [plan.pair_op, eidx, ebox]
        for op in plan.body.ops[1:]:
            if op not in plan.to_del:
                new_body_ops.append(op)
        plan.body.ops = new_body_ops
        repl_items[plan.ti0] = ebox
        repl_items[plan.ti1] = plan.pair_op

    graph.replace(repl_items)
    return True
