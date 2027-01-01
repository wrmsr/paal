"""`reversed(seq)` iterator virtualization (`VirtualSeqIter(reverse=True)`)."""
import typing as ta

from ....ir.graphs import Block
from ....ir.graphs import Graph
from ....ir.graphs import is_graph_immortal
from ....ir.ops import Call
from ....ir.ops import CheckBreaker
from ....ir.ops import Const
from ....ir.ops import Dup
from ....ir.ops import GuardListOrTuple
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardType
from ....ir.ops import Leaf
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import VirtualBoundMethod
from ....ir.ops import VirtualEmptyDict
from ....ir.ops import VirtualFunc
from ....ir.ops import VirtualSeqIter
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.values import Value
from .common import rewrite_iter_holders
from .common import scan_iter_uses


##


_LIST_REV_ITER_TYPE: type = type(reversed([]))


def virtualize_reversed_iters(graph: Graph, order: list[Block]) -> bool:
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
        isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc))
    ):
        return False

    if seq.type is not None and seq.type is not list and seq.type is not tuple:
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
            (nxt.cls is _LIST_REV_ITER_TYPE or nxt.cls is reversed) and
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
    seq_immortal = isinstance(seq, Const) and is_graph_immortal(graph, seq.obj)
    scan = scan_iter_uses(
        order,
        iter_val,
        replaced_ops,
        kill_mode='release_or_immortal_close',
        seq_immortal=seq_immortal,
        dead_val=call_op if iter_val is not call_op else None,
    )
    if scan is None:
        return False

    cls = seq.type if (seq.type is list or seq.type is tuple) else None
    insert_ops: list[Op] = []
    if cls is None:
        insert_ops.append(ta.cast(Op, graph.add(GuardListOrTuple(args=[seq], state=st_call))))

    if seq_ent.owned:
        seq_own: Value = seq
    else:
        dup_op = ta.cast(Op, graph.add(Dup(args=[seq], type=cls)))
        seq_own = dup_op
        insert_ops.append(dup_op)

    vsi = ta.cast(Op, graph.add(VirtualSeqIter(kind=cls, reverse=True, args=[seq_own])))
    insert_ops.append(vsi)

    end_del = i_def + 1 + len(skip_ops)
    def_block.ops[i_def:end_del] = insert_ops

    for kop in scan.arg_kill_ops:
        kop.args = [seq_own if a is iter_val else a for a in kop.args]

    rewrite_iter_holders(graph, iter_val, vsi, scan.state_holders)
    return True
