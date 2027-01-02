"""Shared iterator-use validation, pair-unpack planning, loop-phi simplification, and rewrite helpers."""
import typing as ta

from .....utils import dataclasses as dc
from ....ir.graphs import STATE_TERM_TYPES
from ....ir.graphs import Block
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.graphs import Return
from ....ir.graphs import Send
from ....ir.graphs import Yield
from ....ir.graphs import dominators
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildList
from ....ir.ops import BuildTuple
from ....ir.ops import Close
from ....ir.ops import FloatIterVal
from ....ir.ops import Generic
from ....ir.ops import GuardTupleLen
from ....ir.ops import GuardType
from ....ir.ops import ListAppend
from ....ir.ops import LoadStack
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import RangeIdx
from ....ir.ops import Release
from ....ir.ops import StoreField
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.ops import TupleItem
from ....ir.ops import VirtualEnumIter
from ....ir.ops import VirtualSeqIter
from ....ir.ops import VirtualTupleIter
from ....ir.ops import VirtualZipIter
from ....ir.ops import is_raw_int_list_val
from ....ir.ops import op_landing
from ....ir.ops import viter_owned_ref_args
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from ...guards import is_non_clobbering
from ..common import DEEP_STACK_GENERICS
from ..common import build_use_blocks
from ..common import doms
from ..common import has_deeper_handler
from ..common import is_single_kill
from ..common import op_instrs
from ..common import same_phi_obj


##
# Shared iterator-use & FrameState validation


@dc.dataclass(slots=True)
@dc.class_options(default_repr_fn='short')
class IterUseScan:
    for_iters: list[ForIter]
    arg_kill_ops: list[Op]
    kill_locs: list[tuple[Block, Op]]
    state_holders: list[Op | ForIter | Leave | Raise]


def _check_iter_stack_slot(st: FrameState, iter_val: Value) -> int | None:
    if any(v is iter_val for v in st.drops):
        return None
    if any(v is iter_val for _, v in st.pending) or any(v is iter_val for _, v in st.live):
        return None
    if st.callee is not None and any(v is iter_val for v in st.callee.values()):
        return None
    depths = [d for d, e in enumerate(st.stack) if e.value is iter_val]
    if len(depths) != 1:
        return None
    d = depths[0]
    ent = st.stack[d]
    if not ent.owned or ent.local is not None or ent.dup:
        return None
    return d


def _check_op_iter_state(op: Op, st: FrameState, iter_val: Value) -> bool:
    d = _check_iter_stack_slot(st, iter_val)
    if d is None:
        return False

    if st.callee is not None:
        base = len(st.stack) - st.callee.chain()[0].window
        return not (d >= base or has_deeper_handler(d, [st.instr]))

    if isinstance(op, Generic):
        pops = op.instr.opinfo.pops(op.instr.oparg)
        if d >= len(st.stack) - pops:
            return False
        if (
            op.instr.opinfo.name in DEEP_STACK_GENERICS and
            d >= len(st.stack) - op.instr.oparg - 2
        ):
            return False

    if (land := op_landing(op)) is not None:
        if land.level > d:
            return False

    return not has_deeper_handler(d, op_instrs(op))


def _check_term_iter_state(
        term: ForIter | Leave | Raise,
        st: FrameState,
        iter_val: Value,
) -> tuple[bool, bool]:
    d = _check_iter_stack_slot(st, iter_val)
    if d is None:
        return False, False

    if st.callee is not None:
        base = len(st.stack) - st.callee.chain()[0].window
        if d >= base or has_deeper_handler(d, [st.instr]):
            return False, False
        return True, False

    instrs = [st.instr]
    if isinstance(term, (ForIter, Raise)):
        instrs.append(term.instr)
    if has_deeper_handler(d, instrs):
        return False, False

    is_matching_for_iter = (
        isinstance(term, ForIter) and
        d == len(st.stack) - 2 and
        isinstance(st.stack[-1].value, Null)
    )
    return True, is_matching_for_iter


def scan_iter_uses(
        order: list[Block],
        iter_val: Value,
        skip_ops: set[Op],
        *,
        kill_mode: ta.Literal['release_only', 'release_or_immortal_close', 'single_kill'],
        seq_immortal: bool = False,
        dead_val: Value | None = None,
) -> IterUseScan | None:
    """
    Validate every use of iterator `iter_val` (and optional eliminated `dead_val`) across all reachable blocks in
    `order`, collecting matching `ForIter` terminators, clean refcount kills, and `FrameState` holders.
    """

    for_iters: list[ForIter] = []
    arg_kill_ops: list[Op] = []
    kill_locs: list[tuple[Block, Op]] = []
    state_holders: list[Op | ForIter | Leave | Raise] = []

    for b in order:
        for phi in b.phis:
            if any(v is iter_val or (dead_val is not None and v is dead_val) for v in phi.incoming):
                return None

        for op in b.ops:
            if op is iter_val or op in skip_ops:
                continue
            if dead_val is not None and any(v is dead_val for v in op.operands()):
                return None

            if any(a is iter_val for a in op.args):
                if kill_mode == 'single_kill':
                    if is_single_kill(op, iter_val):
                        kill_locs.append((b, op))
                        continue
                    return None

                if isinstance(op, Release) and not op.observed:
                    if op.state is not None and any(v is iter_val for v in op.state.values()):
                        return None
                    arg_kill_ops.append(op)
                elif (
                    kill_mode == 'release_or_immortal_close' and
                    seq_immortal and
                    isinstance(op, Close)
                ):
                    arg_kill_ops.append(op)
                else:
                    return None

            st = op.state
            if st is not None and any(v is iter_val for v in st.values()):
                if not _check_op_iter_state(op, st, iter_val):
                    return None
                state_holders.append(op)

        term = b.term
        if term is None:
            continue
        if dead_val is not None and any(v is dead_val for v in term.operands()):
            return None
        if not any(v is iter_val for v in term.operands()):
            continue
        if isinstance(term, (Return, Yield, Send)):
            return None

        if isinstance(term, (ForIter, Leave, Raise)):
            ok, is_fi = _check_term_iter_state(term, term.state, iter_val)
            if not ok:
                return None
            if is_fi:
                for_iters.append(ta.cast(ForIter, term))
            state_holders.append(term)
        else:
            return None

    if not for_iters:
        return None
    return IterUseScan(
        for_iters=for_iters,
        arg_kill_ops=arg_kill_ops,
        kill_locs=kill_locs,
        state_holders=state_holders,
    )


##
# Shared body-unpacking and rewrite utilities


@dc.dataclass(slots=True)
@dc.class_options(default_repr_fn='short')
class PairUnpackPlan:
    body: Block
    pair_op: LoadStack
    to_del: set[Op]
    ti0: TupleItem
    ti1: TupleItem


@dc.dataclass(slots=True)
@dc.class_options(default_repr_fn='short')
class TupleUnpackPlan:
    body: Block
    pair_op: LoadStack
    to_del: set[Op]
    items: tuple[TupleItem, ...]


def plan_tuple_unpack_bodies(
        order: list[Block],
        for_iters: list[ForIter],
        arity: int,
) -> list[TupleUnpackPlan] | None:
    """
    Validate that every `ForIter` body immediately unpacks a yielded `arity`-tuple via `UNPACK_SEQUENCE arity` and
    cleanly drops the tuple (`LoadStack -> GuardType tuple -> GuardTupleLen arity -> TupleItem [0..arity-1] ->
    single kill`).
    """

    use_blocks = build_use_blocks(order)
    plans: list[TupleUnpackPlan] = []

    for fi in for_iters:
        body = fi.body
        if len(body.preds) != 1 or body.phis or not body.ops:
            return None
        pair_op = body.ops[0]
        if not isinstance(pair_op, LoadStack) or pair_op.depth != len(fi.state.stack):
            return None
        if use_blocks.get(pair_op) != {body}:
            return None
        if body.term is not None and any(v is pair_op for v in body.term.operands()):
            return None

        i_close = -1
        for j in range(1, len(body.ops)):
            if any(v is pair_op for v in body.ops[j].operands()):
                i_close = j

        if i_close < 0 or not is_single_kill(body.ops[i_close], pair_op):
            return None

        gt_op: GuardType | None = None
        gtl_op: GuardTupleLen | None = None
        items: list[TupleItem | None] = [None] * arity
        to_del: set[Op] = {body.ops[i_close]}

        for j in range(1, i_close):
            mid = body.ops[j]
            if not is_non_clobbering(mid):
                return None

            if any(a is pair_op for a in mid.args):
                if (
                    isinstance(mid, GuardType) and
                    mid.cls is tuple and
                    mid.args[0] is pair_op and
                    gt_op is None
                ):
                    gt_op = mid
                    to_del.add(mid)
                    continue

                if (
                    isinstance(mid, GuardTupleLen) and
                    mid.size == arity and
                    mid.args[0] is pair_op and
                    gtl_op is None
                ):
                    gtl_op = mid
                    to_del.add(mid)
                    continue

                if (
                    isinstance(mid, TupleItem) and
                    mid.args[0] is pair_op and
                    0 <= mid.index < arity and
                    items[mid.index] is None
                ):
                    items[mid.index] = mid
                    to_del.add(mid)
                    continue

                return None

            if mid.state is not None and any(v is pair_op for v in mid.state.values()):
                return None

        if any(it is None for it in items):
            return None
        plans.append(TupleUnpackPlan(
            body=body,
            pair_op=pair_op,
            to_del=to_del,
            items=tuple(ta.cast(list[TupleItem], items)),
        ))

    return plans


def plan_pair_unpack_bodies(
        order: list[Block],
        for_iters: list[ForIter],
) -> list[PairUnpackPlan] | None:
    """
    Validate that every `ForIter` body immediately unpacks a yielded 2-tuple via `UNPACK_SEQUENCE 2` and cleanly
    drops the pair (`LoadStack -> GuardType tuple -> GuardTupleLen 2 -> TupleItem [0|1] -> single kill`).
    """

    raw = plan_tuple_unpack_bodies(order, for_iters, 2)
    if raw is None:
        return None
    return [
        PairUnpackPlan(
            body=p.body,
            pair_op=p.pair_op,
            to_del=p.to_del,
            ti0=p.items[0],
            ti1=p.items[1],
        )
        for p in raw
    ]


def find_steal_kill_after(def_block: Block, i_def: int, val: Value) -> tuple[Op | None, int]:
    """Find an adjacent post-`GetIter` single kill of `val` (skipping a 2nd-slot `Null()` if present)."""

    k_st = i_def + 1
    if k_st < len(def_block.ops) and isinstance(def_block.ops[k_st], Null):
        k_st += 1
    if k_st < len(def_block.ops):
        nxt = def_block.ops[k_st]
        if is_single_kill(nxt, val):
            return nxt, k_st
    return None, -1


def rewrite_iter_holders(
        graph: Graph,
        old_iter: Value,
        new_iter: Value,
        state_holders: list[Op | ForIter | Leave | Raise],
) -> None:
    repl_state: dict[Value, Value] = {old_iter: new_iter}
    for holder in state_holders:
        if holder.state is not None:
            holder.state = holder.state.replaced(repl_state)


def delete_kill_locs(kill_locs: list[tuple[Block, Op]]) -> None:
    kills_by_block: dict[Block, set[Op]] = {}
    for kb, kop in kill_locs:
        kills_by_block.setdefault(kb, set()).add(kop)
    for kb, kset in kills_by_block.items():
        kb.ops = [op for op in kb.ops if op not in kset]


def rewrite_range_body_loads(graph: Graph, body_loads: list[tuple[Block, LoadStack]]) -> None:
    """Rewrite each `ForIter` body's initial `LoadStack` into `RangeIdx -> BoxInt`."""

    repl_items: dict[Value, Value] = {}
    for body, item_op in body_loads:
        ridx = ta.cast(Op, graph.add(RangeIdx()))
        rbox = ta.cast(Op, graph.add(BoxInt(args=[ridx])))
        body.ops[0:1] = [ridx, rbox]
        repl_items[item_op] = rbox
    graph.replace(repl_items)


def rewrite_float_iter_body_loads(graph: Graph, body_loads: list[tuple[Block, LoadStack]]) -> None:
    """Rewrite each `ForIter` body's initial `LoadStack` into `FloatIterVal -> BoxFloat`."""

    repl_items: dict[Value, Value] = {}
    for body, item_op in body_loads:
        fval = ta.cast(Op, graph.add(FloatIterVal()))
        fbox = ta.cast(Op, graph.add(BoxFloat(args=[fval])))
        body.ops[0:1] = [fval, fbox]
        repl_items[item_op] = fbox
    graph.replace(repl_items)


##
# Loop-invariant borrowed Phi simplification


def _collect_owned_vals(order: list[Block]) -> set[Value]:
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
                if not is_raw_int_list_val(op.args[0]):
                    owned_vals.add(op.args[0])
            elif isinstance(op, (VirtualTupleIter, VirtualZipIter)):
                owned_vals.update(viter_owned_ref_args(op))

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
        elif isinstance(term, STATE_TERM_TYPES) and term.state is not None:
            for e in term.state.stack:
                if e.owned and not e.dup:
                    owned_vals.add(e.value)
            owned_vals.update(term.state.drops)
            for _, pv in term.state.pending:
                owned_vals.add(pv)
            for _, lv in term.state.live:
                owned_vals.add(lv)

    return owned_vals


def simplify_dup_loop_phis(graph: Graph, order: list[Block]) -> bool:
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

    owned_vals = _collect_owned_vals(order)
    repl: dict[Value, Value] = {}
    changed = False

    for b in order:
        kept_phis: list[Phi] = []
        for phi in b.phis:
            if phi.rep is not Rep.REF or phi in owned_vals:
                kept_phis.append(phi)
                continue

            inits = [inc for inc in phi.incoming if not same_phi_obj(inc, phi, set())]
            if len(inits) == 1 and inits[0] in where and doms(idom, where[inits[0]], b):
                repl[phi] = inits[0]
                changed = True
                continue

            kept_phis.append(phi)

        b.phis = kept_phis

    if repl:
        graph.replace(repl)
    return changed
