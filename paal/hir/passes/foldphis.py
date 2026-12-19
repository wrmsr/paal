"""
Phi-level jump-threading and numeric-phi unboxing passes used by `FoldConstants`.

Separated from `folding.py` into small, focused helper stages so every function stays well under the 4 KB live
self-acceleration cap and QBE's CFG recursion ceiling.
"""
import sys
import typing as ta

from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import dominators
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import CallRecord
from ..ir.ops import CheckBreaker
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import DeleteField
from ..ir.ops import DictItem
from ..ir.ops import FloatBinary
from ..ir.ops import Generic
from ..ir.ops import IntToFloat
from ..ir.ops import IsSame
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxNumber
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from .guards import is_non_clobbering


##


_COMPACT_LIMIT = 1 << 59


_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)


def _remove_pred(target: Block, pred: Block) -> None:
    if pred not in target.preds:
        return
    idx = target.preds.index(pred)
    del target.preds[idx]
    for phi in target.phis:
        if idx < len(phi.incoming):
            del phi.incoming[idx]


def _prune_dead_preds(graph: Graph) -> bool:
    reachable = set(graph.reachable())
    changed = False
    for b in reachable:
        keep_indices = [i for i, p in enumerate(b.preds) if p in reachable and b in p.successors()]
        if len(keep_indices) != len(b.preds):
            b.preds = [b.preds[i] for i in keep_indices]
            for phi in b.phis:
                phi.incoming = [phi.incoming[i] for i in keep_indices]
            changed = True

    return changed


##
# `IsSame(phi(Const, ...), Const)` dispatch-ladder threading


def _collect_protected_blocks(graph: Graph, order: ta.Sequence[Block], resumed: set[Block]) -> set[Block]:
    protected: set[Block] = set(resumed)
    protected.add(graph.entry)
    for b in order:
        if isinstance(b.term, Dispatch):
            protected.add(b.term.start)
            protected.update(r.block for r in b.term.resumes)
            protected.update(r.block for r in b.term.handlers)

        for op in b.ops:
            if isinstance(op, (LoadField, DeleteField, DictItem)) and op.landing is not None:
                protected.add(op.landing.entry)
    return protected


def _match_is_same_step(
        blk: Block,
        phi: Phi,
        resumed: set[Block],
) -> tuple[IsSame, Const, Block, Block] | None:
    term = blk.term
    if not isinstance(term, Branch):
        return None

    cond = term.cond
    if not isinstance(cond, IsSame) or cond not in blk.ops:
        return None

    if (
            term.then is blk or
            term.orelse is blk or
            term.then is term.orelse
    ):
        return None

    if term.then in resumed or term.orelse in resumed:
        return None

    a0, a1 = cond.args
    if a0 is phi and isinstance(a1, Const):
        c_op = a1
    elif a1 is phi and isinstance(a0, Const):
        c_op = a0
    else:
        return None

    for op in blk.ops:
        if op is not cond and not isinstance(op, (Const, Null, LoadLocal)):
            return None

    return cond, c_op, term.then, term.orelse


def _clone_pure_ladder_op(graph: Graph, op: Op) -> Op:
    if isinstance(op, Const):
        return ta.cast(Op, graph.add(graph.arena.alloc(Const, obj=op.obj, type=op.type)))
    if isinstance(op, Null):
        return ta.cast(Op, graph.add(graph.arena.alloc(Null)))
    return ta.cast(Op, graph.add(graph.arena.alloc(LoadLocal, index=ta.cast(LoadLocal, op).index)))


def _collect_is_same_ladder(
        b: Block,
        phi: Phi,
        first_orelse: Block,
        protected: set[Block],
        dead_ladders: set[Block],
        resumed: set[Block],
) -> tuple[list[tuple[Block, IsSame, object, Block, Block]], set[Block], set[Op], Block]:
    steps: list[tuple[Block, IsSame, object, Block, Block]] = []
    ladder_blks: set[Block] = set()
    ladder_cmps: set[Op] = set()
    cur: Block | None = b
    default_blk = first_orelse

    while cur is not None:
        m = _match_is_same_step(cur, phi, resumed)
        if m is None:
            break

        cmp_op, c_op, t_blk, f_blk = m
        steps.append((cur, cmp_op, c_op.obj, t_blk, f_blk))
        ladder_blks.add(cur)
        ladder_cmps.add(cmp_op)
        default_blk = f_blk

        if (
                f_blk not in protected and
                f_blk not in dead_ladders and
                f_blk not in ladder_blks and
                not f_blk.phis and
                len(f_blk.preds) == 1 and
                f_blk.preds[0] is cur and
                _match_is_same_step(f_blk, phi, resumed) is not None
        ):
            cur = f_blk
        else:
            cur = None

    return steps, ladder_blks, ladder_cmps, default_blk


def _phi_used_outside_ladder(order: ta.Sequence[Block], phi: Phi, ladder_cmps: set[Op]) -> bool:
    for ub in order:
        for up in ub.phis:
            if any(v is phi for v in up.incoming):
                return True
        for uop in ub.ops:
            if uop not in ladder_cmps and any(v is phi for v in uop.operands()):
                return True
        if ub.term is not None and any(v is phi for v in ub.term.operands()):
            return True
    return False


def _plan_ladder_pure_clones(
        order: ta.Sequence[Block],
        ladder_blks: set[Block],
        ladder_cmps: set[Op],
        exit_pairs: list[tuple[Block, Block]],
        doms: ta.Callable[[Block, Block], bool],
) -> dict[Block, list[Op]] | None:
    pure_uses: dict[Op, set[Block]] = {
        op: set()
        for lb in ladder_blks
        for op in lb.ops
        if op not in ladder_cmps
    }
    if not pure_uses:
        return {}

    for ub in order:
        if ub in ladder_blks:
            continue
        for up in ub.phis:
            for v in up.incoming:
                if isinstance(v, Op) and v in pure_uses:
                    pure_uses[v].add(ub)
        for uop in ub.ops:
            for v in uop.operands():
                if isinstance(v, Op) and v in pure_uses:
                    pure_uses[v].add(ub)
        if ub.term is not None:
            for v in ub.term.operands():
                if isinstance(v, Op) and v in pure_uses:
                    pure_uses[v].add(ub)

    clone_plan: dict[Block, list[Op]] = {}
    for op, ubs in pure_uses.items():
        if not ubs:
            continue
        for ub in ubs:
            owners = [
                ex for src_lb, ex in exit_pairs
                if len(ex.preds) == 1 and ex.preds[0] is src_lb and doms(ex, ub)
            ]
            if len(owners) != 1:
                return None
            lst = clone_plan.setdefault(owners[0], [])
            if op not in lst:
                lst.append(op)
    return clone_plan


def _plan_ladder_redirections(
        b: Block,
        phi: Phi,
        steps: list[tuple[Block, IsSame, object, Block, Block]],
        default_blk: Block,
) -> list[tuple[Block, Block, Block]] | None:
    pred_targets: list[tuple[Block, Block, Block]] = []
    seen_edges: set[tuple[Block, Block]] = set()
    for pred, inc in zip(b.preds, phi.incoming):
        c_val = ta.cast(Const, inc).obj
        src_lb, tgt = steps[-1][0], default_blk
        for s_blk, _, s_obj, t_blk, _ in steps:
            if c_val is s_obj:
                src_lb, tgt = s_blk, t_blk
                break

        if (
                pred in tgt.preds or
                src_lb not in tgt.preds or
                (pred, tgt) in seen_edges
        ):
            return None

        seen_edges.add((pred, tgt))
        pred_targets.append((pred, src_lb, tgt))
    return pred_targets


def _commit_is_same_ladder(
        graph: Graph,
        order: ta.Sequence[Block],
        b: Block,
        phi: Phi,
        steps: list[tuple[Block, IsSame, object, Block, Block]],
        ladder_blks: set[Block],
        clone_plan: dict[Block, list[Op]],
        pred_targets: list[tuple[Block, Block, Block]],
        doms: ta.Callable[[Block, Block], bool],
) -> None:
    for ex_owner, ops_to_clone in clone_plan.items():
        ex_repl: dict[Value, Value] = {}
        clones: list[Op] = []
        for op in ops_to_clone:
            cl = _clone_pure_ladder_op(graph, op)
            clones.append(cl)
            ex_repl[op] = cl

        ex_owner.ops = [*clones, *ex_owner.ops]
        for ub in order:
            if ub in ladder_blks or not doms(ex_owner, ub):
                continue
            for up in ub.phis:
                up.replace_operands(ex_repl)
            for uop in ub.ops:
                uop.replace_operands(ex_repl)
            if ub.term is not None:
                ub.term.replace_operands(ex_repl)

    for pred, src_lb, tgt in pred_targets:
        bi = tgt.preds.index(src_lb)
        pred.term = graph.arena.alloc(Jump, target=tgt)
        tgt.preds.append(pred)
        for tphi in tgt.phis:
            tphi.incoming.append(tphi.incoming[bi])

    b.preds = []
    phi.incoming = []
    for s_blk, _, _, t_blk, f_blk in steps:
        _remove_pred(t_blk, s_blk)
        _remove_pred(f_blk, s_blk)


def thread_const_is_same_phis(graph: Graph, order: list[Block], resumed: set[Block]) -> bool:
    """
    Thread `Jump -> phi(Const, ...) -> Branch(IsSame(phi, Const))` dispatch ladders (e.g. polymorphic
    `LOAD_ATTR` method lookup followed by `CALL` PIC) directly from each producer arm to its matching target,
    exposing exact receiver types to `EliminateGuards` and eliminating redundant `IsSame` checks.
    """

    protected = _collect_protected_blocks(graph, order, resumed)
    idom_cache: dict[Block, Block | None] | None = None

    def _doms(a: Block, x: Block) -> bool:
        nonlocal idom_cache
        if idom_cache is None:
            idom_cache = dominators(order)
        at: Block | None = x
        while at is not None:
            if at is a:
                return True
            at = idom_cache.get(at)
        return False

    threaded = False
    dead_ladders: set[Block] = set()
    for b in order:
        if b in protected or b in dead_ladders or len(b.phis) != 1:
            continue

        phi = b.phis[0]
        if len(b.preds) != len(phi.incoming) or not b.preds:
            continue

        if not all(
                isinstance(p.term, Jump) and p.term.target is b and isinstance(inc, Const)
                for p, inc in zip(b.preds, phi.incoming)
        ):
            continue

        first = _match_is_same_step(b, phi, resumed)
        if first is None:
            continue

        steps, ladder_blks, ladder_cmps, default_blk = _collect_is_same_ladder(
            b,
            phi,
            first[3],
            protected,
            dead_ladders,
            resumed,
        )
        exit_pairs: list[tuple[Block, Block]] = [(s[0], s[3]) for s in steps]
        exit_pairs.append((steps[-1][0], default_blk))
        if any(ex in ladder_blks or ex in resumed for _, ex in exit_pairs):
            continue

        if _phi_used_outside_ladder(order, phi, ladder_cmps):
            continue

        clone_plan = _plan_ladder_pure_clones(order, ladder_blks, ladder_cmps, exit_pairs, _doms)
        if clone_plan is None:
            continue

        pred_targets = _plan_ladder_redirections(b, phi, steps, default_blk)
        if pred_targets is None:
            continue

        _commit_is_same_ladder(graph, order, b, phi, steps, ladder_blks, clone_plan, pred_targets, _doms)
        dead_ladders.update(ladder_blks)
        idom_cache = None
        threaded = True

    if threaded:
        _prune_dead_preds(graph)
    return threaded


##
# Numeric-phi unboxing (`phi(BoxFloat | BoxInt | Const) -> Rep.FLOAT | Rep.INT`)


def _state_has_ctor_inst(st: FrameState, v: Value) -> bool:
    cf: CalleeFrame | None = st.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent
    return False


def _replace_callee_val(cf: CalleeFrame, old: Value, new: Value) -> CalleeFrame:
    return CalleeFrame(
        cf.func,
        cf.instr,
        tuple(new if v is old else v for v in cf.locals),
        tuple(
            StackEntry(new, False, None, False) if e.value is old else e
            for e in cf.stack
        ),
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        _replace_callee_val(cf.parent, old, new) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def _replace_state_val(st: FrameState, old: Value, new: Value) -> FrameState:
    if not any(v is old for v in st.values()):
        return st

    return FrameState(
        st.instr,
        tuple(
            StackEntry(new, False, None, False) if e.value is old else e
            for e in st.stack
        ),
        st.pending,
        st.live,
        tuple(v for v in st.drops if v is not old),
        _replace_callee_val(st.callee, old, new) if st.callee is not None else None,
    )


def _count_value_uses(order: ta.Sequence[Block]) -> dict[Value, int]:
    use_counts: dict[Value, int] = {}
    for ub in order:
        for up in ub.phis:
            for v in up.incoming:
                use_counts[v] = use_counts.get(v, 0) + 1
        for uop in ub.ops:
            for v in uop.operands():
                use_counts[v] = use_counts.get(v, 0) + 1
        if ub.term is not None:
            for v in ub.term.operands():
                use_counts[v] = use_counts.get(v, 0) + 1
    return use_counts


def _classify_number_phi_incoming(
        b: Block,
        phi: Phi,
        use_counts: ta.Mapping[Value, int],
) -> list[tuple[str, ta.Any]] | None:
    kinds: list[tuple[str, ta.Any]] = []
    for pred, inc in zip(b.preds, phi.incoming):
        if not (isinstance(pred.term, Jump) and pred.term.target is b):
            return None

        if isinstance(inc, BoxFloat) and use_counts.get(inc, 0) == 1:
            kinds.append(('float', inc.args[0]))
        elif isinstance(inc, BoxInt) and use_counts.get(inc, 0) == 1:
            kinds.append(('int', inc.args[0]))
        elif isinstance(inc, Const) and type(inc.obj) is float and _is_immortal(inc.obj):
            kinds.append(('cfloat', inc.obj))
        elif (
                isinstance(inc, Const) and
                type(inc.obj) is int and
                _is_immortal(inc.obj) and
                -_COMPACT_LIMIT < inc.obj < _COMPACT_LIMIT
        ):
            kinds.append(('cint', inc.obj))
        else:
            return None
    return kinds


def _classify_phi_arg_use(
        uop: Op,
        phi: Phi,
        *,
        all_float: bool,
        all_int: bool,
        mixed: bool,
) -> ta.Literal['unbox', 'kill', 'bad']:
    if (
            all_float and
            isinstance(uop, (UnboxFloat, UnboxNumber)) and
            not getattr(uop, 'maybe_null', False)
    ):
        return 'unbox'

    if (
            all_int and
            isinstance(uop, UnboxInt) and
            not getattr(uop, 'maybe_null', False)
    ):
        return 'unbox'

    if mixed and isinstance(uop, UnboxNumber):
        return 'unbox'

    if isinstance(uop, Close) and uop.args[0] is phi:
        return 'kill'

    if (
            isinstance(uop, Release) and
            not uop.observed and
            len(uop.args) == 1 and
            uop.args[0] is phi and
            (uop.state is None or not any(sv is phi for sv in uop.state.values()))
    ):
        return 'kill'

    return 'bad'


def _can_state_carry_unboxed_phi(uop: Op, phi: Phi, *, mixed: bool) -> bool:
    st = uop.state
    if st is None:
        return False
    never_leaves = (
        isinstance(uop, FloatBinary) and
        uop.op in (
            'add',
            'sub',
            'mul',
            'min',
            'max',
        )
    )
    if (
            (mixed and not never_leaves) or
            isinstance(uop, Generic) or
            (isinstance(uop, Release) and uop.observed) or
            not (
                is_non_clobbering(uop) or
                isinstance(uop, (CheckBreaker, Release)) or
                (isinstance(uop, CallRecord) and uop.pure)
            ) or
            _state_has_ctor_inst(st, phi) or
            any(pv is phi for _, pv in st.pending) or
            any(lv is phi for _, lv in st.live)
    ):
        return False
    return True


def _collect_number_phi_uses(
        order: ta.Sequence[Block],
        phi: Phi,
        *,
        all_float: bool,
        all_int: bool,
        mixed: bool,
) -> tuple[list[Op], set[Op], list[Op], list[Leave]] | None:
    unbox_ops: list[Op] = []
    kill_ops: set[Op] = set()
    state_ops: list[Op] = []
    state_leaves: list[Leave] = []

    for ub in order:
        for up in ub.phis:
            if any(v is phi for v in up.incoming):
                return None

        for uop in ub.ops:
            if any(a is phi for a in uop.args):
                kind = _classify_phi_arg_use(uop, phi, all_float=all_float, all_int=all_int, mixed=mixed)
                if kind == 'unbox':
                    unbox_ops.append(uop)
                elif kind == 'kill':
                    kill_ops.add(uop)
                else:
                    return None
            elif uop.state is not None and any(v is phi for v in uop.state.values()):
                if not _can_state_carry_unboxed_phi(uop, phi, mixed=mixed):
                    return None
                state_ops.append(uop)

        if ub.term is not None and any(v is phi for v in ub.term.operands()):
            if (
                    not mixed and
                    isinstance(ub.term, Leave) and
                    ub.term.state is not None and
                    not _state_has_ctor_inst(ub.term.state, phi) and
                    not any(pv is phi for _, pv in ub.term.state.pending) and
                    not any(lv is phi for _, lv in ub.term.state.live)
            ):
                state_leaves.append(ub.term)
            else:
                return None

    if not unbox_ops:
        return None
    return unbox_ops, kill_ops, state_ops, state_leaves


def _lossy_mixed_int_consumers_ok(order: ta.Sequence[Block], unbox_ops: ta.Sequence[Op]) -> bool:
    """
    A dynamic 59-bit int converted via non-exact `IntToFloat` can round if `|x| > 2**53`; only allow lossy
    widening when every consumer of `unbox_ops` already converts `int -> double` (`FloatBinary` add/sub/mul).
    """

    unbox_set = set(unbox_ops)
    for ub in order:
        for up in ub.phis:
            if any(v in unbox_set for v in up.incoming):
                return False
        for uop in ub.ops:
            if (
                    any(a in unbox_set for a in uop.args) and
                    not (
                        isinstance(uop, FloatBinary) and
                        uop.op in ('add', 'sub', 'mul')
                    )
            ):
                return False
        if ub.term is not None and any(v in unbox_set for v in ub.term.operands()):
            return False
    return True


def _commit_unboxed_number_phi(
        graph: Graph,
        order: ta.Sequence[Block],
        b: Block,
        phi: Phi,
        kinds: list[tuple[str, ta.Any]],
        *,
        all_int: bool,
        unbox_ops: list[Op],
        kill_ops: set[Op],
        state_ops: list[Op],
        state_leaves: list[Leave],
) -> None:
    target_rep = Rep.INT if all_int else Rep.FLOAT
    new_inc: list[Value] = []
    dead_box_ops: set[Op] = set()
    for pred, inc, (k, payload) in zip(b.preds, phi.incoming, kinds):
        if isinstance(inc, (BoxFloat, BoxInt)):
            dead_box_ops.add(inc)

        if target_rep is Rep.INT:
            if k == 'int':
                new_inc.append(payload)
            else:
                ci = ta.cast(Op, graph.add(graph.arena.alloc(ConstInt, value=int(payload))))
                pred.ops.append(ci)
                new_inc.append(ci)
        else:
            if k == 'float':
                new_inc.append(payload)
            elif k == 'int':
                itf = ta.cast(Op, graph.add(graph.arena.alloc(IntToFloat, args=[payload])))
                pred.ops.append(itf)
                new_inc.append(itf)
            else:
                fobj = float(payload)
                graph.pins.append(fobj)
                cf = ta.cast(Op, graph.add(graph.arena.alloc(ConstFloat, obj=fobj)))
                pred.ops.append(cf)
                new_inc.append(cf)

    phi.rep = target_rep
    phi.type = None
    phi.incoming = new_inc

    for sop in state_ops:
        if sop.state is not None:
            sop.state = _replace_state_val(sop.state, phi, phi)

    for lv in state_leaves:
        if lv.state is not None:
            lv.state = _replace_state_val(lv.state, phi, phi)

    del_ops: set[Op] = set(unbox_ops) | kill_ops | dead_box_ops
    repl: dict[Value, Value] = {u: phi for u in unbox_ops}
    for ub in order:
        ub.ops = [op for op in ub.ops if op not in del_ops]

    graph.replace(repl)


def unbox_number_phis(graph: Graph, order: list[Block]) -> bool:
    """
    Replace `phi(BoxFloat | BoxInt | Const(float|int))` whose only runtime consumers are `UnboxFloat`/`UnboxInt`/
    `UnboxNumber` and `Close`/`Release` with an unboxed `Rep.FLOAT`/`Rep.INT` Phi, eliminating heap boxing on
    polymorphic numeric joins (e.g. `int`/`float` `BINARY_OP` diamonds).
    """

    use_counts = _count_value_uses(order)
    changed = False
    for b in order:
        for phi in list(b.phis):
            if (
                    phi.rep is not Rep.REF or
                    len(b.preds) != len(phi.incoming) or
                    len(phi.incoming) < 2 or
                    any(v is phi for v in phi.incoming)
            ):
                continue

            kinds = _classify_number_phi_incoming(b, phi, use_counts)
            if kinds is None:
                continue

            all_float = all(k in ('float', 'cfloat') for k, _ in kinds)
            all_int = all(k in ('int', 'cint') for k, _ in kinds)
            mixed = not all_float and not all_int

            uses = _collect_number_phi_uses(order, phi, all_float=all_float, all_int=all_int, mixed=mixed)
            if uses is None:
                continue
            unbox_ops, kill_ops, state_ops, state_leaves = uses

            if mixed and any(k == 'int' for k, _ in kinds):
                if not _lossy_mixed_int_consumers_ok(order, unbox_ops):
                    continue

            _commit_unboxed_number_phi(
                graph,
                order,
                b,
                phi,
                kinds,
                all_int=all_int,
                unbox_ops=unbox_ops,
                kill_ops=kill_ops,
                state_ops=state_ops,
                state_leaves=state_leaves,
            )
            changed = True

    return changed
