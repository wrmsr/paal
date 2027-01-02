"""2..4-argument `zip(seq0, ..., strict=...)` iterator virtualization (`VirtualZipIter` + `ZipVal`)."""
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
from .common import plan_tuple_unpack_bodies
from .common import rewrite_iter_holders
from .common import scan_iter_uses


##


def _match_zip_call(op: Op) -> tuple[int, bool] | None:
    """Return `(n_pos, strict)` if `op` is a top-level `zip(s0, ..., [strict=True|False])` call with 2..4 seqs."""

    if (
        type(op) is not Call or
        len(op.args) < 4 or
        not isinstance(op.args[0], Const) or
        op.args[0].obj is not zip or
        not isinstance(op.args[1], Null) or
        op.state is None or
        op.state.callee is not None
    ):
        return None

    if not op.kw:
        n_pos = op.instr.oparg
        if 2 <= n_pos <= 4 and len(op.args) == 2 + n_pos:
            return n_pos, False
        return None

    # `CALL_KW`: args = [Const(zip), Null, seq0..seq_{n_pos-1}, Const(bool), Const(('strict',))]
    n_pos = op.instr.oparg - 1
    if not (2 <= n_pos <= 4) or len(op.args) != 4 + n_pos:
        return None
    kw_val, kw_names = op.args[-2], op.args[-1]
    if (
        isinstance(kw_names, Const) and
        kw_names.obj == ('strict',) and
        isinstance(kw_val, Const) and
        type(kw_val.obj) is bool
    ):
        return n_pos, kw_val.obj
    return None


def virtualize_zip_iters(graph: Graph, order: list[Block]) -> bool:
    """
    Scalar-replace non-escaping top-level 2..4-argument `for a, b[, c[, d]] in zip(seq0, ...[, strict=...]):`
    (exact `list` or `tuple`, including polymorphic `list | tuple` via `GuardListOrTuple`, and PEP 709 inlined
    comprehensions) with `VirtualZipIter` + `ZipVal`, eliminating `Call zip`, `PyZipObject`, sequence iterator
    allocations, and per-iteration tuple allocations.
    """

    cands: list[tuple[Block, Call, int, bool]] = []
    for b in order:
        for op in b.ops:
            if (m := _match_zip_call(op)) is not None:
                cands.append((b, ta.cast(Call, op), m[0], m[1]))
    if not cands:
        return False

    changed = False
    for def_block, call_op, n_pos, strict in cands:
        if _try_virtualize_zip_iter(graph, order, def_block, call_op, n_pos, strict):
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


def _try_virtualize_zip_iter(
        graph: Graph,
        order: list[Block],
        def_block: Block,
        call_op: Call,
        n_pos: int,
        strict: bool,
) -> bool:
    try:
        i_def = def_block.ops.index(call_op)
    except ValueError:
        return False

    st_call = call_op.state
    n_win = len(call_op.args)
    if st_call is None or len(st_call.stack) < n_win:
        return False
    win = st_call.stack[len(st_call.stack) - n_win:]
    if win[0].owned or win[1].owned:
        return False
    if call_op.kw and (win[-2].owned or win[-1].owned):
        return False

    seq_ents = win[2:2 + n_pos]
    seqs = call_op.args[2:2 + n_pos]
    owned_seqs: set[Value] = set()
    for ent, seq in zip(seq_ents, seqs):
        if (
            ent.value is not seq or
            ent.local is not None or
            ent.dup or
            seq.rep is not Rep.REF or
            isinstance(seq, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
            (seq.type is not None and seq.type is not list and seq.type is not tuple)
        ):
            return False
        if ent.owned:
            if seq in owned_seqs:
                return False
            owned_seqs.add(seq)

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

    all_immortal = all(isinstance(s, Const) and is_graph_immortal(graph, s.obj) for s in seqs)
    scan = scan_iter_uses(
        order,
        call_op,
        del_ops,
        kill_mode='release_or_immortal_close',
        seq_immortal=all_immortal,
    )
    if scan is None:
        return False

    body_plans = plan_tuple_unpack_bodies(order, scan.for_iters, n_pos)
    if body_plans is None:
        return False
    if any(it.borrowed for p in body_plans for it in p.items):
        return False

    need_idom = any(s.type is not list and s.type is not tuple for s in seqs)
    idom = dominators(order) if need_idom else {}
    clss: list[type | None] = [
        s.type if (s.type is list or s.type is tuple) else _infer_seq_cls(order, idom, def_block, call_op, s)
        for s in seqs
    ]

    # Emit all type guards BEFORE any Dup so a guard miss leaves `st_call` with original ownership intact.
    insert_ops: list[Op] = []
    for seq, cls in zip(seqs, clss):
        if cls is None:
            insert_ops.append(ta.cast(Op, graph.add(GuardListOrTuple(args=[seq], state=st_call))))

    seq_owns: list[Value] = []
    for ent, seq, cls in zip(seq_ents, seqs, clss):
        if ent.owned:
            seq_owns.append(seq)
        else:
            dup_s = ta.cast(Op, graph.add(Dup(args=[seq], type=cls)))
            seq_owns.append(dup_s)
            insert_ops.append(dup_s)

    vzi = ta.cast(Op, graph.add(VirtualZipIter(kinds=tuple(clss), strict=strict, args=seq_owns)))
    insert_ops.append(vzi)

    new_def_ops: list[Op] = []
    for op in def_block.ops:
        if op is call_op:
            new_def_ops.extend(insert_ops)
        elif op not in del_ops:
            new_def_ops.append(op)
    def_block.ops = new_def_ops

    _rewrite_zip_iter_kills(graph, order, call_op, seq_owns, scan.arg_kill_ops)
    rewrite_iter_holders(graph, call_op, vzi, scan.state_holders)

    repl_items: dict[Value, Value] = {}
    for plan in body_plans:
        plan.pair_op.type = None
        zvals: list[Op] = [ta.cast(Op, graph.add(ZipVal(index=j))) for j in range(1, n_pos)]
        new_body_ops: list[Op] = [plan.pair_op, *zvals]
        for op in plan.body.ops[1:]:
            if op not in plan.to_del:
                new_body_ops.append(op)
        plan.body.ops = new_body_ops
        repl_items[plan.items[0]] = plan.pair_op
        for j in range(1, n_pos):
            repl_items[plan.items[j]] = zvals[j - 1]

    graph.replace(repl_items)
    return True
