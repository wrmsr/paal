"""Polymorphic call dispatch, multi-arm control-flow splitting, conjunction splitting, and inline-context meeting."""
import types
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....utils import check
from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import Jump
from ...ir.ops import Const
from ...ir.ops import IsSame
from ...ir.ops import Null
from ...ir.ops import VirtualEmptyDict
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..errors import HirUnsupportedError
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import NotInlinedError
from ..tracking import State
from ..tracking import fixed_type
from .common import CMETHOD_TYPE_ADDR
from .common import LiftInstrFn
from .common import copy_inline
from .common import rollback_split
from .common import save_split_state


if ta.TYPE_CHECKING:
    from ..calls import CallRules
    from ..lifter.joins import JoinAndLoopLifter


##


def is_dispatchable_callable(fn: object, *, kw: bool = False) -> bool:
    tp = type(fn)
    if (
        isinstance(fn, type) or
        tp is types.FunctionType or (
            tp is types.MethodType and
            type(ta.cast(types.MethodType, fn).__func__) is types.FunctionType
        )
    ):
        return True

    if kw:
        return False
    return (
        tp is types.BuiltinFunctionType or
        tp is types.MethodDescriptorType or
        tp is types.WrapperDescriptorType or
        id(tp) == CMETHOD_TYPE_ADDR
    )


def call_polymorphic(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        policy: CompilePolicy,
        frames: FrameStateModel,
        joins: JoinAndLoopLifter,
        calls: CallRules,
        instr: DecodedInstr,
        *,
        call_fn: ta.Callable[[DecodedInstr, LiftInstrFn], bool],
        call_kw_fn: ta.Callable[[DecodedInstr, LiftInstrFn], bool],
        lift_instr: LiftInstrFn,
        kw: bool = False,
) -> bool:
    """
    CALL / CALL_KW whose callable is a 2..4-way Phi of constant callables (e.g. from polymorphic method LOAD_ATTR):
    branch on identity across unique callables and dispatch/splice each arm with its constant callable and, where
    unambiguous, its restored receiver type fact.
    """

    if not policy.can_call_out(instr):
        return False
    st = frames.state
    nargs = instr.oparg
    n_in = nargs + (3 if kw else 2)
    if len(st.stack) < n_in:
        return False

    if kw:
        kwnames_v = frames.settle(1)
        if not isinstance(kwnames_v, Const) or type(kwnames_v.obj) is not tuple:
            return False

    frames.settle(n_in - 1)
    callee = frames.settle(n_in)
    if not isinstance(callee, Phi) or not 2 <= len(callee.incoming) <= 6:
        return False
    if not all(isinstance(c, Const) for c in callee.incoming):
        return False

    unique_fns: list[object] = []
    for c in callee.incoming:
        fn_obj = ta.cast(Const, c).obj
        if not any(fn_obj is u for u in unique_fns):
            unique_fns.append(fn_obj)

    if len(unique_fns) == 1:
        target = unique_fns[0]
        if st.stack[-n_in].owned or not is_dispatchable_callable(target, kw=kw):
            return False
        graph.pin(target)
        st.stack[-n_in] = Entry(graph.emit_at(Const(obj=target, type=fixed_type(target))))
        if kw:
            return call_kw_fn(instr, lift_instr) or calls.call_kw(instr)
        return calls.builtin(instr, lift_instr) or call_fn(instr, lift_instr) or calls.call(instr, lift_instr)

    if len(unique_fns) < 2 or not any(is_dispatchable_callable(fn, kw=kw) for fn in unique_fns):
        return False
    poly_info = st.poly_types.get(callee)

    arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
    last_i = len(unique_fns) - 1
    for i, fn_obj in enumerate(unique_fns):
        def make_cond(target: object = fn_obj) -> Value:
            graph.pin(target)
            const = graph.emit_at(Const(obj=target, type=fixed_type(target)))
            return graph.emit_at(IsSame(args=[callee, const]))

        def run_arm(target: object = fn_obj) -> bool:
            arm_st = frames.state
            graph.pin(target)
            arm_st.stack[-n_in] = Entry(graph.emit_at(Const(
                obj=target, type=fixed_type(target),
            )))
            if poly_info is not None:
                matches = [(owner_v, tf) for obj_m, owner_v, tf in poly_info if obj_m is target]
                if len(matches) == 1:
                    arm_st.types[matches[0][0]] = matches[0][1]

            if kw:
                return call_kw_fn(instr, lift_instr) or calls.call_kw(instr)
            return calls.builtin(instr, lift_instr) or call_fn(instr, lift_instr) or calls.call(instr, lift_instr)

        arms.append((make_cond if i < last_i else None, run_arm, f'call poly {i + 1}'))

    return split_polymorphic(graph, scopes, frames, joins, arms, join_note='call poly join')


def _finish_split_join(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        frames: FrameStateModel,
        joins: JoinAndLoopLifter,
        start: Block,
        base_inline: Inline | None,
        ends: list[tuple[Block, State, Inline | None]],
        join_note: str,
) -> None:
    join_blk = graph.graph.new_block(join_note)
    join_blk.loop = start.loop
    graph.cur = join_blk
    if base_inline is None:
        scopes.inline = None
        frames.state = joins.meet(join_blk, [(b, s) for b, s, _ in ends])
    else:
        frames.state, scopes.inline = meet_inline(
            graph,
            frames,
            join_blk,
            [(b, s, check.not_none(c)) for b, s, c in ends],
        )


def split_polymorphic(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        frames: FrameStateModel,
        joins: JoinAndLoopLifter,
        arms: ta.Sequence[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]],
        *,
        join_note: str = 'poly join',
) -> bool:
    if len(arms) < 2:
        return False

    snap = save_split_state(graph, scopes, frames)
    start = snap.mark.start
    base_state = snap.base_state
    base_inline = snap.base_inline
    try:
        dispatch = start
        ends: list[tuple[Block, State, Inline | None]] = []
        last_i = len(arms) - 1

        for i, (make_cond, arm_fn, note) in enumerate(arms):
            if i < last_i:
                if make_cond is None:
                    return rollback_split(graph, scopes, frames, snap)

                graph.cur = dispatch
                frames.state = base_state
                scopes.inline = base_inline
                cond = make_cond()
                arm_blk = graph.graph.new_block(note)
                arm_blk.preds = [dispatch]
                arm_blk.loop = start.loop
                next_blk = graph.graph.new_block(arms[last_i][2] if i + 1 == last_i else f'check {i + 1}')
                next_blk.preds = [dispatch]
                next_blk.loop = start.loop
                dispatch.term = Branch(cond=cond, then=arm_blk, orelse=next_blk)
                dispatch = next_blk
            else:
                arm_blk = dispatch

            graph.cur = arm_blk
            frames.state = base_state.copy()
            scopes.inline = copy_inline(base_inline) if base_inline is not None else None
            if not arm_fn() or graph.cur.term is not None:
                return rollback_split(graph, scopes, frames, snap)
            ends.append((graph.cur, frames.state, scopes.inline))

        depth = len(ends[0][1].stack)
        if any(len(s.stack) != depth for _, s, _ in ends):
            return rollback_split(graph, scopes, frames, snap)

        _finish_split_join(graph, scopes, frames, joins, start, base_inline, ends, join_note)
        return True
    except (NotInlinedError, HirUnsupportedError):
        return rollback_split(graph, scopes, frames, snap)


def split_conjunction(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        frames: FrameStateModel,
        joins: JoinAndLoopLifter,
        make_conds: ta.Sequence[ta.Callable[[], Value]],
        arm_all_true: ta.Callable[[], bool],
        arm_otherwise: ta.Callable[[], bool],
        *,
        then_note: str = 'and then',
        else_note: str = 'and else',
        join_note: str = 'and join',
) -> bool:
    """2-arm split where `arm_all_true` runs iff every condition in `make_conds` holds, else shared `arm_otherwise`."""

    if len(make_conds) < 2:
        return False

    snap = save_split_state(graph, scopes, frames)
    start = snap.mark.start
    base_state = snap.base_state
    base_inline = snap.base_inline
    try:
        else_blk = graph.graph.new_block(else_note)
        else_blk.loop = start.loop
        then_blk = graph.graph.new_block(then_note)
        then_blk.loop = start.loop

        dispatch = start
        last_i = len(make_conds) - 1
        for i, make_cond in enumerate(make_conds):
            graph.cur = dispatch
            frames.state = base_state
            scopes.inline = base_inline
            cond = make_cond()
            if i < last_i:
                nxt = graph.graph.new_block(f'and chk {i + 1}')
                nxt.preds = [dispatch]
                nxt.loop = start.loop
                dispatch.term = Branch(cond=cond, then=nxt, orelse=else_blk)
                else_blk.preds.append(dispatch)
                dispatch = nxt
            else:
                dispatch.term = Branch(cond=cond, then=then_blk, orelse=else_blk)
                then_blk.preds.append(dispatch)
                else_blk.preds.append(dispatch)

        ends: list[tuple[Block, State, Inline | None]] = []
        for blk, arm_fn in ((else_blk, arm_otherwise), (then_blk, arm_all_true)):
            graph.cur = blk
            frames.state = base_state.copy()
            scopes.inline = copy_inline(base_inline) if base_inline is not None else None
            if not arm_fn() or graph.cur.term is not None:
                return rollback_split(graph, scopes, frames, snap)
            ends.append((graph.cur, frames.state, scopes.inline))

        if len(ends[0][1].stack) != len(ends[1][1].stack):
            return rollback_split(graph, scopes, frames, snap)

        _finish_split_join(graph, scopes, frames, joins, start, base_inline, ends, join_note)
        return True
    except (NotInlinedError, HirUnsupportedError):
        return rollback_split(graph, scopes, frames, snap)


##


def _meet_inline_deferred(
        graph: GraphEmitter,
        block: Block,
        ends: ta.Sequence[tuple[Block, State, Inline]],
        ctx: Inline,
) -> None:
    max_def = max(len(c.deferred) for _, _, c in ends)
    for j in range(max_def):
        vals = [c.deferred[j] if j < len(c.deferred) else None for _, _, c in ends]
        if vals[0] is not None and all(v is vals[0] for v in vals):
            ctx.deferred.append(vals[0])
        else:
            phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.REF)))
            phi.incoming = [
                v if v is not None else graph.emit_at(Null(), block=blk)
                for (blk, _, _), v in zip(ends, vals)
            ]
            block.phis.append(phi)
            ctx.deferred.append(phi)


def _meet_inline_locals(
        graph: GraphEmitter,
        frames: FrameStateModel,
        block: Block,
        ends: ta.Sequence[tuple[Block, State, Inline]],
        st: State,
        ctx: Inline,
) -> None:
    n_locals = len(ends[0][1].locals)
    for index in range(n_locals):
        lvs = [s.locals[index] for _, s, _ in ends]
        owns = [index in c.owned_locals for _, _, c in ends]
        unbs = [lv is UNBOUND or index in c.maybe_unbound for (_, _, c), lv in zip(ends, lvs)]
        if (
            all(lv is lvs[0] for lv in lvs) and
            all(o == owns[0] for o in owns) and
            all(u == unbs[0] for u in unbs)
        ):
            st.locals.append(lvs[0])
            if owns[0]:
                ctx.owned_locals.add(index)
            if unbs[0] and lvs[0] is not UNBOUND:
                ctx.maybe_unbound.add(index)
            continue

        if (
            not any(unbs) and
            not any(owns) and
            all(isinstance(lv, Value) for lv in lvs)
        ):
            reps = {ta.cast(Value, lv).rep for lv in lvs}
            if len(reps) == 1 and next(iter(reps)) is not Rep.REF:
                phi = ta.cast(Phi, graph.graph.add(Phi(rep=next(iter(reps)))))
                phi.incoming = [ta.cast(Value, lv) for lv in lvs]
                block.phis.append(phi)
                st.locals.append(phi)
                continue

        phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.REF)))
        incoming: list[Value] = []
        for blk, s, c in ends:
            cur = s.locals[index]
            if cur is UNBOUND:
                incoming.append(graph.emit_at(Null(), block=blk))
            elif index in c.owned_locals:
                incoming.append(ta.cast(Value, cur))
            elif isinstance(cur, VirtualEmptyDict):
                d_v, _ = frames.materialize_virtual_empty_dict(cur, block=blk, state=s, inline=c, take_local=index)
                incoming.append(d_v)
            else:
                incoming.append(frames.owned(Entry(ta.cast(Value, cur), owned=False), block=blk, state=s))

        phi.incoming = incoming
        block.phis.append(phi)
        st.locals.append(phi)
        ctx.owned_locals.add(index)
        if any(unbs):
            ctx.maybe_unbound.add(index)


def _meet_inline_stack(
        graph: GraphEmitter,
        frames: FrameStateModel,
        block: Block,
        ends: ta.Sequence[tuple[Block, State, Inline]],
        st: State,
) -> None:
    n_stack = len(ends[0][1].stack)
    for depth in range(n_stack):
        entries = [s.stack[depth] for _, s, _ in ends]
        head = entries[0]
        if all(
            e.value is head.value and e.owned == head.owned and e.local == head.local
            for e in entries
        ):
            st.stack.append(dc.replace(head))
            continue

        if (
            isinstance(head.value, Const) and
            all(
                isinstance(e.value, Const) and
                e.value.obj is head.value.obj and
                e.local is None
                for e in entries
            )
        ):
            st.stack.append(Entry(graph.emit_at(Const(
                obj=head.value.obj, type=head.value.type,
            ), block=block)))
            continue

        if isinstance(head.value, Null) and all(isinstance(e.value, Null) and e.local is None for e in entries):
            st.stack.append(Entry(graph.emit_at(Null(), block=block)))
            continue

        reps = {e.value.rep for e in entries}
        phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.REF)))
        if (
            len(reps) == 1 and
            head.value.rep is not Rep.REF and
            all(e.local is None for e in entries)
        ):
            phi.rep = head.value.rep
            phi.incoming = [e.value for e in entries]
            st.stack.append(Entry(phi))
        else:
            phi.incoming = [frames.owned(e, block=blk, state=s) for (blk, s, _), e in zip(ends, entries)]
            st.stack.append(Entry(phi, owned=True))

        kinds = {v.type for v in phi.incoming}
        if len(kinds) == 1:
            phi.type = next(iter(kinds))
        block.phis.append(phi)


def meet_inline(
        graph: GraphEmitter,
        frames: FrameStateModel,
        block: Block,
        ends: ta.Sequence[tuple[Block, State, Inline]],
) -> tuple[State, Inline]:
    _, first_s, first_c = ends[0]
    st = State(
        [],
        [],
        {k: v for k, v in first_s.ints.items() if all(s.ints.get(k) is v for _, s, _ in ends)},
        {k: v for k, v in first_s.floats.items() if all(s.floats.get(k) is v for _, s, _ in ends)},
        {k: v for k, v in first_s.types.items() if all(s.types.get(k) == v for _, s, _ in ends)},
        {},
        {k: v for k, v in first_s.poly_types.items() if all(s.poly_types.get(k) == v for _, s, _ in ends)},
    )
    ctx = copy_inline(first_c)
    ctx.owned_locals = set()
    ctx.maybe_unbound = set()
    ctx.deferred = []
    ctx.done = any(c.done for _, _, c in ends)
    ctx.ran_python = any(c.ran_python for _, _, c in ends)
    ctx.callouts = max(c.callouts for _, _, c in ends)
    ctx.loop_callouts = max(c.loop_callouts for _, _, c in ends)
    ctx.monomorphized = any(c.monomorphized for _, _, c in ends)

    _meet_inline_deferred(graph, block, ends, ctx)
    _meet_inline_locals(graph, frames, block, ends, st, ctx)
    _meet_inline_stack(graph, frames, block, ends, st)

    for blk, _, _ in ends:
        blk.term = Jump(target=block)
        block.preds.append(blk)

    return st, ctx
