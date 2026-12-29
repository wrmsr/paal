"""Watcher-driven compile dependency planning (`GuardGlobal`, `GuardFunction`, `GuardClassVersion`, `CallKnown`)."""
import types
import typing as ta

from ...utils import dataclasses as dc
from ..ir.graphs import Block
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Send
from ..ir.graphs import Yield
from ..ir.ops import BackEdge
from ..ir.ops import CallKnown
from ..ir.ops import Const
from ..ir.ops import GetAttrDefault
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import LoadField
from ..ir.ops import ObjectGetAttr
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.ops import op_landing
from ..ir.optraits import VIRTUAL_LOOP_ITER_SET
from ..passes.guards import is_non_clobbering
from .deps import DepSet
from .deps import new_depset


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(default_repr_fn='short')
class DepsPlan:
    deps: DepSet
    watched_ops: set[Op]
    check_deps_before: set[Op]
    cold_deps_ops: set[Op]
    cold_deps_for_iter: set[Block]
    skip_mon_ops: set[Op]


def _collect_candidates(order: list[Block]) -> tuple[set[Op], int, int, int, int]:
    """Collect candidate 100%-elidable invariant guards (`GuardType` keeps its compact 32-bit version check)."""

    cands: set[Op] = set()
    n_global = n_func = n_class = n_call_known = 0
    for b in order:
        for op in b.ops:
            if isinstance(op, GuardGlobal):
                cands.add(op)
                n_global += 1

            elif isinstance(op, GuardFunction):
                cands.add(op)
                n_func += 1

            elif isinstance(op, GuardClassVersion):
                arg0 = op.args[0]
                if isinstance(arg0, Const) and isinstance(arg0.obj, type):
                    cands.add(op)
                    n_class += 1

            elif isinstance(op, CallKnown) and op.is_function and isinstance(op.args[0], Const):
                fn_obj = op.args[0].obj
                if type(fn_obj) is types.FunctionType and id(fn_obj.__code__) == op.code_addr:
                    cands.add(op)
                    n_call_known += 1

    return cands, n_global, n_func, n_class, n_call_known


def _compute_backward_reach(order: list[Block], in_graph: set[Block], cands: set[Op]) -> dict[Block, bool]:
    """Blocks from which a candidate watched op can still execute at or after block exit."""

    has_cand = {b: any(op in cands for op in b.ops) for b in order}
    reach_after: dict[Block, bool] = {b: False for b in order}
    reach_in: dict[Block, bool] = {b: has_cand[b] for b in order}
    for _ in range(len(order) + 2):
        changed = False
        for b in reversed(order):
            succs = [s for s in b.successors() if s in in_graph]
            after = any(reach_in[s] for s in succs)
            enter = has_cand[b] or after
            if after != reach_after[b] or enter != reach_in[b]:
                reach_after[b] = after
                reach_in[b] = enter
                changed = True

        if not changed:
            break

    return reach_after


def _clobbers_deps(op: Op) -> bool:
    if isinstance(op, Release):
        return op.observed
    if isinstance(op, BackEdge):
        return False
    return not is_non_clobbering(op)


def _term_clobbers(b: Block) -> bool:
    t = b.term
    if isinstance(t, (Yield, Send)):
        return True

    if isinstance(t, ForIter):
        if len(t.state.stack) >= 2 and type(t.state.stack[-2].value) in VIRTUAL_LOOP_ITER_SET:
            return False
        if t.kind not in ('list', 'tuple', 'range'):
            return True

    return False


def _compute_check_barriers(
        graph: Graph,
        order: list[Block],
        in_graph: set[Block],
        cands: set[Op],
        handler_blocks: set[Block],
) -> set[Op]:
    """Forward validity fixed-point locating minimal `CheckDeps` barriers before candidate watched ops."""

    out_valid: dict[Block, bool] = {b: True for b in order}
    check_before: set[Op] = set()
    for _ in range(len(order) + 2):
        changed = False
        new_check: set[Op] = set()
        for b in order:
            if b is graph.entry:
                valid = True
            elif b in handler_blocks:
                valid = False
            else:
                preds = [p for p in b.preds if p in in_graph]
                valid = bool(preds) and all(out_valid[p] for p in preds)

            for op in b.ops:
                if op in cands and not valid and op.state is not None:
                    new_check.add(op)
                    valid = True
                if _clobbers_deps(op):
                    valid = False

            if _term_clobbers(b):
                valid = False

            if out_valid[b] != valid:
                out_valid[b] = valid
                changed = True

        check_before = new_check
        if not changed:
            break

    return check_before


def _register_watchers(deps: DepSet, order: list[Block], cands: set[Op]) -> set[Op]:
    """Register live CPython dict/type/function watchers; failed registrations fall back to inline guards."""

    watched: set[Op] = set()
    for b in order:
        for op in b.ops:
            if op not in cands:
                continue

            if isinstance(op, GuardGlobal):
                if deps.watch_global(op.globals, op.builtins, op.global_name, op.obj):
                    watched.add(op)

            elif isinstance(op, GuardFunction):
                if deps.watch_func(
                        op.func,
                        op.code,
                        op.defaults,
                        op.kwdefaults,
                        0 if op.own else op.version,
                ):
                    watched.add(op)

            elif isinstance(op, GuardClassVersion):
                arg0 = op.args[0]
                if (
                    isinstance(arg0, Const) and
                    isinstance(arg0.obj, type) and
                    deps.watch_type(arg0.obj, op.version)
                ):
                    watched.add(op)

            elif isinstance(op, CallKnown) and isinstance(op.args[0], Const):
                fn_obj = op.args[0].obj
                if (
                    type(fn_obj) is types.FunctionType and
                    deps.watch_func(fn_obj, fn_obj.__code__, fn_obj.__defaults__, fn_obj.__kwdefaults__, 0)
                ):
                    watched.add(op)

    return watched


def _compute_cold_deps(
        order: list[Block],
        reach_after: dict[Block, bool],
        watched: set[Op],
) -> tuple[set[Op], set[Block]]:
    """Compute exact per-op/terminator need for cold-path dep checks (only if a watched op can still run after)."""

    cold_need: set[Op] = set()
    cold_for_iter: set[Block] = set()
    for b in order:
        after = reach_after[b]
        if (
            after and
            isinstance(b.term, ForIter) and
            not (
                len(b.term.state.stack) >= 2 and
                type(b.term.state.stack[-2].value) in VIRTUAL_LOOP_ITER_SET
            )
        ):
            cold_for_iter.add(b)

        seen_after = after
        for op in reversed(b.ops):
            if (
                seen_after and
                (
                    isinstance(op, (Release, BackEdge, ObjectGetAttr, GetAttrDefault)) or
                    (isinstance(op, LoadField) and op.cold_attr)
                )
            ):
                cold_need.add(op)
            if op in watched:
                seen_after = True

    return cold_need, cold_for_iter


def _compute_skip_mon(
        graph: Graph,
        order: list[Block],
        in_graph: set[Block],
        handler_blocks: set[Block],
        watched: set[Op],
) -> set[Op]:
    """Deduplicate `GuardFunction` vectorcall + `co_monitoring` checks per function across non-clobbering spans."""

    skip_mon: set[Op] = set()
    if not any(isinstance(op, GuardFunction) for op in watched):
        return skip_mon

    out_mon: dict[Block, set[int]] = {}
    for b in order:
        if b is graph.entry or b in handler_blocks:
            mon_ok: set[int] = set()
        else:
            preds = [p for p in b.preds if p in in_graph]
            if not preds or any(p not in out_mon for p in preds):
                mon_ok = set()
            else:
                mon_ok = set(out_mon[preds[0]])
                for p in preds[1:]:
                    mon_ok.intersection_update(out_mon[p])

        for op in b.ops:
            if isinstance(op, GuardFunction) and op in watched:
                fid = id(op.func)
                if fid in mon_ok:
                    skip_mon.add(op)
                else:
                    mon_ok.add(fid)
            if not is_non_clobbering(op):
                mon_ok.clear()

        if _term_clobbers(b):
            mon_ok.clear()
        out_mon[b] = mon_ok

    return skip_mon


def plan_deps(
        graph: Graph,
        order: list[Block],
        handler_entries: ta.Mapping[int, Block],
) -> DepsPlan | None:
    """
    Register watchable GuardGlobal / GuardFunction / GuardClassVersion assumptions with CPython's dict, type, and
    function watchers, and place minimal `CheckDeps` barriers after clobbering paths ONLY where watched ops follow.
    """

    cands, n_global, n_func, n_class, n_call_known = _collect_candidates(order)
    if not cands:
        return None

    in_graph = set(order)
    reach_after = _compute_backward_reach(order, in_graph, cands)

    handler_blocks: set[Block] = set(handler_entries.values())
    for b in order:
        for op in b.ops:
            if (land := op_landing(op)) is not None:
                handler_blocks.add(land.entry)

    check_before = _compute_check_barriers(graph, order, in_graph, cands, handler_blocks)

    # Exact profitability gate: only activate watchers when elided guard bytes beat entry + CheckDeps cost.
    # GuardFunction still emits a compact deduplicated co_monitoring check (~18B on first sight per non-clobbering
    # span), saving ~34B on the first sight and ~52B on every repeat sight; watched CallKnown elides the code check
    # and cold general fallback (~95B).
    bytes_saved = 41 * n_global + 34 * n_func + 24 * n_class + 95 * n_call_known
    bytes_added = 18 * (1 + len(check_before))
    if bytes_saved <= bytes_added:
        return None

    deps = new_depset()
    watched = _register_watchers(deps, order, cands)
    if not watched:
        deps.release()
        return None

    cold_need, cold_for_iter = _compute_cold_deps(order, reach_after, watched)
    skip_mon = _compute_skip_mon(graph, order, in_graph, handler_blocks, watched)
    return DepsPlan(
        deps=deps,
        watched_ops=watched,
        check_deps_before=check_before & watched,
        cold_deps_ops=cold_need,
        cold_deps_for_iter=cold_for_iter,
        skip_mon_ops=skip_mon,
    )
