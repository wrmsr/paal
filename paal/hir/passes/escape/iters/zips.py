"""2-argument `zip(seq0, seq1)` iterator virtualization (`VirtualZipIter` + `ZipVal`)."""
import typing as ta

from ....ir.graphs import Block
from ....ir.graphs import Graph
from ....ir.graphs import dominators
from ....ir.graphs import is_graph_immortal
from ....ir.ops import Call
from ....ir.ops import CheckBreaker
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import Dup
from ....ir.ops import GuardListOrTuple
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardType
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import VirtualBoundMethod
from ....ir.ops import VirtualEmptyDict
from ....ir.ops import VirtualFunc
from ....ir.ops import VirtualTuple
from ....ir.ops import VirtualZipIter
from ....ir.ops import ZipVal
from ....ir.reps import Rep
from ....ir.values import Value
from ..common import doms
from .common import plan_pair_unpack_bodies
from .common import rewrite_iter_holders
from .common import scan_iter_uses


##


def virtualize_zip_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level 2-argument `for a, b in zip(seq0, seq1):` (exact `list` or `tuple`,
    including polymorphic `list | tuple` via `GuardListOrTuple`, and PEP 709 inlined comprehensions) with
    `VirtualZipIter` + `ZipVal`, eliminating `Call zip`, `PyZipObject`, sequence iterator allocations, and
    per-iteration `(a, b)` 2-tuple allocations.
    """

    cands: list[tuple[Block, Call]] = [
        (b, op)
        for b in order
        for op in b.ops
        if (
            type(op) is Call and
            not op.kw and
            op.instr.oparg == 2 and
            len(op.args) == 4 and
            isinstance(op.args[0], Const) and
            op.args[0].obj is zip and
            isinstance(op.args[1], Null) and
            op.state is not None and
            op.state.callee is None
        )
    ]
    if not cands:
        return False

    changed = False
    for def_block, call_op in cands:
        if _try_virtualize_zip_iter(graph, order, def_block, call_op):
            changed = True
    return changed


def _infer_seq_cls(
        order: list[Block],
        idom: dict[Block, Block | None],
        def_block: Block,
        call_op: Call,
        seq: Value,
) -> type | None:
    if seq.type is list or seq.type is tuple:
        return seq.type
    for b_gt in order:
        if not doms(idom, b_gt, def_block):
            continue
        for o_gt in b_gt.ops:
            if b_gt is def_block and o_gt is call_op:
                break
            if isinstance(o_gt, GuardType) and o_gt.args[0] is seq and (o_gt.cls is list or o_gt.cls is tuple):
                return o_gt.cls
    return None


def _rewrite_zip_iter_kills(
        graph: Graph,
        order: list[Block],
        call_op: Call,
        elems: list[Value],
        arg_kill_ops: list[Op],
) -> None:
    kill_set = set(arg_kill_ops)
    if not kill_set:
        return

    for kb in order:
        if not any(op in kill_set for op in kb.ops):
            continue
        new_ops: list[Op] = []
        for op in kb.ops:
            if op not in kill_set:
                new_ops.append(op)
                continue

            if isinstance(op, Close):
                for e in elems:
                    new_ops.append(ta.cast(Op, graph.add(Close(args=[e]))))

            elif isinstance(op, Release):
                if op.args[0] is call_op:
                    tail: list[Value] = []
                    for a in op.args[1:]:
                        if a is call_op:
                            tail.extend(elems)
                        else:
                            tail.append(a)
                    for m in range(len(elems)):
                        new_ops.append(ta.cast(Op, graph.add(
                            Release(args=[*elems[m:], *tail], at=op.at, state=op.state),
                        )))
                else:
                    new_args: list[Value] = []
                    for a in op.args:
                        if a is call_op:
                            new_args.extend(elems)
                        else:
                            new_args.append(a)
                    op.args = new_args
                    new_ops.append(op)

        kb.ops = new_ops


def _try_virtualize_zip_iter(graph: Graph, order: list[Block], def_block: Block, call_op: Call) -> bool:
    try:
        i_def = def_block.ops.index(call_op)
    except ValueError:
        return False

    st_call = call_op.state
    if st_call is None or len(st_call.stack) < 4:
        return False
    fn_ent, null_ent, seq0_ent, seq1_ent = (
        st_call.stack[-4],
        st_call.stack[-3],
        st_call.stack[-2],
        st_call.stack[-1],
    )
    seq0, seq1 = call_op.args[2], call_op.args[3]
    if (
        fn_ent.owned or
        null_ent.owned or
        seq0_ent.value is not seq0 or
        seq1_ent.value is not seq1 or
        seq0_ent.local is not None or
        seq1_ent.local is not None or
        seq0_ent.dup or
        seq1_ent.dup or
        seq0.rep is not Rep.REF or
        seq1.rep is not Rep.REF or
        isinstance(seq0, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
        isinstance(seq1, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
        (seq0 is seq1 and seq0_ent.owned and seq1_ent.owned)
    ):
        return False

    if seq0.type is not None and seq0.type is not list and seq0.type is not tuple:
        return False
    if seq1.type is not None and seq1.type is not list and seq1.type is not tuple:
        return False

    # Collect post-call ops to remove: optional adjacent CheckBreaker / GuardNoFrameObject, plus
    # GuardType(zip, call_op) (which may follow SwapLocal / BuildList 0 in PEP 709 comprehensions).
    del_ops: set[Op] = {call_op}
    k = i_def + 1
    if k < len(def_block.ops) and isinstance(def_block.ops[k], CheckBreaker):
        del_ops.add(def_block.ops[k])
        k += 1
    if k < len(def_block.ops) and isinstance(def_block.ops[k], GuardNoFrameObject):
        del_ops.add(def_block.ops[k])
        k += 1
    for m in range(k, len(def_block.ops)):
        mop = def_block.ops[m]
        if isinstance(mop, GuardType) and mop.cls is zip and mop.args[0] is call_op:
            del_ops.add(mop)
            break

    both_immortal = (
        isinstance(seq0, Const) and is_graph_immortal(graph, seq0.obj) and
        isinstance(seq1, Const) and is_graph_immortal(graph, seq1.obj)
    )
    scan = scan_iter_uses(
        order,
        call_op,
        del_ops,
        kill_mode='release_or_immortal_close',
        seq_immortal=both_immortal,
    )
    if scan is None:
        return False

    body_plans = plan_pair_unpack_bodies(order, scan.for_iters)
    if body_plans is None:
        return False
    if any(p.ti0.borrowed or p.ti1.borrowed for p in body_plans):
        return False

    s0_lt = seq0.type is list or seq0.type is tuple
    s1_lt = seq1.type is list or seq1.type is tuple
    idom = dominators(order) if (not s0_lt or not s1_lt) else {}
    cls0 = seq0.type if s0_lt else _infer_seq_cls(order, idom, def_block, call_op, seq0)
    cls1 = seq1.type if s1_lt else _infer_seq_cls(order, idom, def_block, call_op, seq1)

    # Emit both type guards BEFORE any Dup so a guard miss leaves `st_call` with original ownership intact.
    insert_ops: list[Op] = []
    if cls0 is None:
        insert_ops.append(ta.cast(Op, graph.add(GuardListOrTuple(args=[seq0], state=st_call))))
    if cls1 is None:
        insert_ops.append(ta.cast(Op, graph.add(GuardListOrTuple(args=[seq1], state=st_call))))

    if seq0_ent.owned:
        seq0_own: Value = seq0
    else:
        dup0 = ta.cast(Op, graph.add(Dup(args=[seq0], type=cls0)))
        seq0_own = dup0
        insert_ops.append(dup0)

    if seq1_ent.owned:
        seq1_own: Value = seq1
    else:
        dup1 = ta.cast(Op, graph.add(Dup(args=[seq1], type=cls1)))
        seq1_own = dup1
        insert_ops.append(dup1)

    vzi = ta.cast(Op, graph.add(VirtualZipIter(kind0=cls0, kind1=cls1, args=[seq0_own, seq1_own])))
    insert_ops.append(vzi)

    new_def_ops: list[Op] = []
    for op in def_block.ops:
        if op is call_op:
            new_def_ops.extend(insert_ops)
        elif op not in del_ops:
            new_def_ops.append(op)
    def_block.ops = new_def_ops

    _rewrite_zip_iter_kills(graph, order, call_op, [seq0_own, seq1_own], scan.arg_kill_ops)
    rewrite_iter_holders(graph, call_op, vzi, scan.state_holders)

    repl_items: dict[Value, Value] = {}
    for plan in body_plans:
        plan.pair_op.type = None
        zval = ta.cast(Op, graph.add(ZipVal()))
        new_body_ops: list[Op] = [plan.pair_op, zval]
        for op in plan.body.ops[1:]:
            if op not in plan.to_del:
                new_body_ops.append(op)
        plan.body.ops = new_body_ops
        repl_items[plan.ti0] = plan.pair_op
        repl_items[plan.ti1] = zval

    graph.replace(repl_items)
    return True
