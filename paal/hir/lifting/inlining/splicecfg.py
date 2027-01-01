"""Callee body CFG decoding, loop scanning, and reverse-postorder SSA splicing into a caller graph."""
import types
import typing as ta

from .... import _rt
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....utils import check
from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.ops import BackEdge
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import IntBinary
from ...ir.ops import IsNone
from ...ir.ops import IsTrue
from ...ir.ops import IterItem
from ...ir.ops import Null
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ...profiling.kinds.branches import Branches
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.receivers import Receivers
from ...profiling.profile import EmptyProfile
from ...profiling.profile import Profile
from ..capabilities.branchpolicy import LandingBranchPolicy
from ..capabilities.cfgstate import CfgState
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.inliningstate import InliningState
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..plans import NO_CALL_PLANS
from ..plans import CallPlans
from ..tracking import IMMUTABLE_TYPES
from ..tracking import NO_FINALIZER
from ..tracking import NUMBERS
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import Local
from ..tracking import NotInlinedError
from ..tracking import State
from ..tracking import TypeFact
from ..tracking import type_get
from ..tracking import type_in
from .common import COMPACT_LIMIT
from .common import ITER_ELEM_TYPES
from .common import ITER_LOOP_KINDS
from .common import LOCAL_WRITERS
from .common import MAX_INLINE_INSTRS
from .common import SLOT_WRITERS
from .common import STORES
from .common import BodyArrival
from .common import BodyJoin
from .common import Exit
from .common import LiftInstrFn
from .common import copy_inline
from .common import phi_preserves_type


if ta.TYPE_CHECKING:
    from ..lifter.joins import JoinAndLoopLifter


##


@dc.dataclass(frozen=True, slots=True)
class _BranchCond:
    cond: Value = dc.field() | dc.field_options(repr_fn='short')
    ways: tuple[str, str]
    given_up: Value | None = dc.field() | dc.field_options(repr_fn='short')
    close_on_hot: Value | None = dc.field() | dc.field_options(repr_fn='short')
    cold_way: int | None = dc.field() | dc.field_options(repr_fn='or_none')
    pre_state: FrameState | None = dc.field() | dc.field_options(repr_fn='short')


def resumes_at(graph: GraphEmitter, block: Block) -> bool:
    """Whether any frame state made so far says the interpreter may finish a callee and go on at `block`."""

    def there(state: FrameState | None) -> bool:
        return state is not None and state.callee is not None and state.callee.resumed is block

    for b in graph.graph.blocks[block.number:]:
        if (
            any(
                there(op.state) and
                not (
                    isinstance(op, IntBinary) and
                    (op.op in ('min', 'max', 'and', 'or', 'xor') or not op.checked)
                )
                for op in b.ops
            ) or
            (isinstance(b.term, (Leave, ForIter)) and there(b.term.state))
        ):
            return True

    return False


def callee_instr_observed(scopes: LiftScopeStack, instr: DecodedInstr) -> bool:
    """
    Whether the callee's own Tier-1 profile already proved a non-call instruction `instr` executes at runtime.
    (Un-inlined CALLs on cold arms are intentionally left to docs/81 `counted_sites` / `quiet_sites` so rare
    cold-call arms like `if self.v is None: return make(default)` keep their splice.)
    """

    if instr.opinfo.name in ('CALL', 'CALL_KW'):
        return False

    off = instr.offset
    if off in scopes.despecialized:
        return True

    prof = scopes.profile
    if isinstance(prof, EmptyProfile):
        return False

    seen = prof.read(OperandTypes, off)
    if seen is not None and len(seen) > 0 and all(s.types > 0 for s in seen):
        return True

    rec = prof.read(Receivers, off)
    if rec is not None and rec.things > 0:
        return True

    return False


def lift_body_instr(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        frames: FrameStateModel,
        instr: DecodedInstr,
        *,
        lift_instr: LiftInstrFn,
        block_live: bool = False,
) -> bool:
    """
    Lift one instruction of a body being spliced in. False: this way through the body ends here - `instr` is
    one this code has no form for in a body, and the interpreter goes on: from `instr`, in the callee, where
    the body can say where it has got to (docs/79); else from the body's call, which it makes itself.
    """

    ctx = scopes.inline
    if ctx is None:
        lift_instr(instr)
        return True

    cur, mark = graph.cur, len(graph.cur.ops)
    before = frames.state.copy()
    held = (
        set(ctx.owned_locals),
        set(ctx.maybe_unbound),
        list(ctx.deferred),
        ctx.done,
        ctx.ran_python,
        ctx.callouts,
        ctx.loop_callouts,
        ctx.monomorphized,
    )
    try:
        lift_instr(instr)
    except NotInlinedError:
        if graph.cur is not cur or scopes.inline is not ctx:
            raise  # (not undone from here)

        is_call = instr.opinfo.name in ('CALL', 'CALL_KW')
        if (
            not ctx.quiet and
            not ctx.counting and
            not is_call and
            (block_live or callee_instr_observed(scopes, instr))
        ):
            # Do not silently turn a profile-proven live instruction inside a callee into a hot Leave trap:
            # abort the splice so the caller emits a direct fast call to the callee's own compiled code.
            raise

        del cur.ops[mark:]
        frames.state = before
        (
            ctx.owned_locals,
            ctx.maybe_unbound,
            ctx.deferred,
            ctx.done,
            ctx.ran_python,
            ctx.callouts,
            ctx.loop_callouts,
            ctx.monomorphized,
        ) = held
        cur.term = Leave(state=frames.frame_state(instr))
        return False

    return True


def only_raises(
        body: ta.Mapping[str, DecodedBlock],
        block: DecodedBlock,
        seen: frozenset[str] = frozenset(),
) -> bool:
    if block.label in seen:
        return False

    control = block.instrs[-1].opinfo.control
    if control in ('raise', 'reraise'):
        return True

    if control not in ('next', 'jump', 'branch') or not block.successors:
        return False

    next_seen = seen | {block.label}
    return all(only_raises(body, body[s], next_seen) for s in block.successors)


def body_of(
        decoded: DecodedCode,
        *,
        handlers: bool = False,
        max_instrs: int = MAX_INLINE_INSTRS,
) -> list[DecodedBlock] | None:
    """
    The reachable blocks of a body that may be spliced, in reverse postorder: supports diamonds without
    duplicating shared tails and supports `while` and `for` loops. Rejects generators/coroutines and bodies
    whose non-raise instruction count exceeds `max_instrs`.
    """

    by_label = {b.label: b for b in decoded.blocks}
    entry = by_label[decoded.entry_label]
    seen = {entry.label}
    post: list[DecodedBlock] = []
    stack: list[tuple[DecodedBlock, int]] = [(entry, 0)]
    while stack:
        block, i = stack.pop()
        if i < len(block.successors):
            stack.append((block, i + 1))
            nxt = by_label[block.successors[i]]
            if nxt.label not in seen:
                seen.add(nxt.label)
                stack.append((nxt, 0))
        else:
            post.append(block)

    post.reverse()
    live_count = 0
    total_count = 0
    for block in post:
        n = len(block.instrs)
        total_count += n
        if total_count > max_instrs * 3:
            return None

        if not only_raises(by_label, block):
            live_count += n
            if live_count > max_instrs:
                return None

        control = block.instrs[-1].opinfo.control
        if control not in (
            'next',
            'jump',
            'branch',
            'return',
            'for_iter',
            'raise',
            'reraise',
        ):
            return None

        if not handlers and any(i.handler is not None for i in block.instrs):
            return None

    return post


def body_number_of(
        graph: GraphEmitter,
        frames: FrameStateModel,
        index: int,
        rep: Rep,
        arrival: BodyArrival,
        first: DecodedInstr,
) -> Value:
    st, blk, ctx = arrival.state, arrival.block, arrival.ctx
    cur = st.locals[index]
    if isinstance(cur, Value) and cur.rep is rep:
        return cur
    if not isinstance(cur, Value):
        raise NotInlinedError('unbound numeric local in body')
    if cur.rep is not Rep.REF:
        raise NotInlinedError('mismatched numeric local rep in body')

    twins = st.ints if rep is Rep.INT else st.floats
    twin = twins.get(cur)
    if twin is None:
        if (
            rep is Rep.INT and
            isinstance(cur, Const) and
            type(cur.obj) is int and
            -COMPACT_LIMIT < cur.obj < COMPACT_LIMIT
        ):
            twin = graph.emit_at(ConstInt(value=cur.obj), block=blk)
        elif rep is Rep.FLOAT and isinstance(cur, Const) and type(cur.obj) is float:
            twin = graph.emit_at(ConstFloat(obj=cur.obj), block=blk)
        else:
            unbox = UnboxInt if rep is Rep.INT else UnboxFloat
            twin = graph.emit_at(unbox(args=[cur], state=frames.frame_state_at(first, st)), block=blk)

        twins[cur] = twin

    if index in ctx.owned_locals:
        if any(e.value is cur and not e.owned for e in st.stack):
            raise NotInlinedError('borrowed numeric local on stack')
        graph.emit_at(Close(args=[cur]), block=blk)
        ctx.owned_locals.discard(index)

    return twin


def scan_body_loops(
        scopes: LiftScopeStack,
        joins: JoinAndLoopLifter,
        order: list[DecodedBlock],
        by_label: ta.Mapping[str, DecodedBlock],
) -> tuple[dict[str, set[str]], set[str], dict[str, dict[int, Rep | None]]]:
    pos = {b.label: i for i, b in enumerate(order)}
    preds: dict[str, list[str]] = {}
    for b in order:
        for s in b.successors:
            preds.setdefault(s, []).append(b.label)

    members: dict[str, set[str]] = {}
    for b in order:
        for s in b.successors:
            if pos[s] > pos[b.label]:
                continue
            loop_body = members.setdefault(s, {s})
            work = [b.label]
            while work:
                lbl = work.pop()
                if lbl in loop_body:
                    continue
                loop_body.add(lbl)
                work.extend(preds.get(lbl, ()))

    in_loop = {lbl for m in members.values() for lbl in m}
    stores: dict[str, dict[int, Rep | None]] = {}
    for header, loop_body in members.items():
        found: dict[int, Rep | None] = {}

        def note(index: int, rep: Rep | None) -> None:
            found[index] = rep if found.get(index, rep) is rep else None  # noqa: B023

        for lbl in loop_body:
            for instr in by_label[lbl].instrs:
                name = instr.opinfo.name
                if name in STORES:
                    note(STORES[name](instr.oparg), joins.number_fed(instr))
                    if name == 'STORE_FAST_STORE_FAST':
                        note(instr.oparg & 15, None)
                elif name in SLOT_WRITERS:
                    note(instr.oparg, None)
                elif name in LOCAL_WRITERS:
                    for index in range(scopes.code.co_nlocals):
                        note(index, None)

        stores[header] = found

    return members, in_loop, stores


def get_callee_plans(
        policy: CompilePolicy,
        inlining_state: InliningState,
        code: types.CodeType,
        profile: Profile,
        decoded: DecodedCode,
) -> tuple[CallPlans, ta.Sequence[object]]:
    if policy.plan_callee is None:
        return NO_CALL_PLANS, ()
    cached = inlining_state.callee_plans.get(code)
    if cached is None:
        cached = inlining_state.callee_plans[code] = policy.plan_callee(code, profile, decoded)
    return cached


##


class _CfgSplicer:
    """Short-lived collaborator that lifts a callee CFG in reverse postorder into the caller's graph."""

    __slots__ = (
        '_any_mono',
        '_body_blocks',
        '_branches',
        '_by_label',
        '_cfg',
        '_effects',
        '_entry_label',
        '_entry_looped',
        '_entry_states',
        '_exits',
        '_frames',
        '_graph',
        '_in_loop_blocks',
        '_joins',
        '_lift_instr',
        '_live_blocks',
        '_loop_members',
        '_loop_stores',
        '_max_loop_co',
        '_only_raises_blks',
        '_order',
        '_outer_in_loop',
        '_preds',
        '_scopes',
        '_start',
        '_typed_body_phis',
    )

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            frames: FrameStateModel,
            effects: FrameEffects,
            branches: LandingBranchPolicy,
            cfg: CfgState,
            joins: JoinAndLoopLifter,
            order: list[DecodedBlock],
            exits: list[Exit],
            *,
            lift_instr: LiftInstrFn,
            outer_in_loop: bool,
            only_raises_blks: set[Block] | None,
    ) -> None:
        self._graph = graph
        self._scopes = scopes
        self._frames = frames
        self._effects = effects
        self._branches = branches
        self._cfg = cfg
        self._lift_instr = lift_instr
        self._order = order
        self._exits = exits
        self._outer_in_loop = outer_in_loop
        self._only_raises_blks = only_raises_blks
        self._by_label = {b.label: b for b in order}
        self._loop_members, self._in_loop_blocks, self._loop_stores = scan_body_loops(
            scopes,
            joins,
            order,
            self._by_label,
        )
        self._entry_label = order[0].label
        self._start = graph.cur

        preds: dict[str, int] = {}
        for b in order:
            for s in b.successors:
                preds[s] = preds.get(s, 0) + 1

        self._entry_looped = self._entry_label in self._loop_members or preds.get(self._entry_label, 0) > 0
        if self._entry_looped:
            preds[self._entry_label] = preds.get(self._entry_label, 0) + 1
        self._preds = preds

        body_blocks: dict[str, Block] = {}
        for b in order:
            if b.label == self._entry_label and not self._entry_looped:
                hb = self._start
            else:
                hb = graph.graph.new_block(f'spliced {b.label}')
            hb.loop = self._start.loop or (b.label in self._in_loop_blocks)
            body_blocks[b.label] = hb
        self._body_blocks = body_blocks

        self._entry_states: dict[str, tuple[State, Inline]] = {}
        self._joins: dict[str, BodyJoin] = {}
        self._typed_body_phis: dict[Phi, type] = {}
        self._live_blocks: set[str] = set()
        self._max_loop_co = 0
        self._any_mono = False

    def _note_ctx(self, ctx: Inline) -> None:
        if ctx.loop_callouts > self._max_loop_co:
            self._max_loop_co = ctx.loop_callouts
        if ctx.monomorphized:
            self._any_mono = True

    def _feed(self, label: str, join: BodyJoin, arrival: BodyArrival) -> None:
        self._note_ctx(arrival.ctx)
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        saved = (graph.cur, frames.state, scopes.inline)
        graph.cur, frames.state, scopes.inline = arrival.block, arrival.state, arrival.ctx
        try:
            target = self._body_blocks[label]
            first_instr = self._by_label[label].instrs[0]
            target.preds.append(arrival.block)

            for at, phi in enumerate(join.stack_phis):
                if phi is not None:
                    if phi.rep is Rep.REF:
                        owned_v = frames.owned(arrival.state.stack[at], block=arrival.block, state=arrival.state)
                        arrival.state.stack[at] = Entry(owned_v, owned=True)
                    phi.incoming.append(arrival.state.stack[at].value)

            for j, dphi in enumerate(join.deferred_phis):
                if dphi is not None:
                    val = (
                        arrival.ctx.deferred[j]
                        if j < len(arrival.ctx.deferred) else
                        graph.emit_at(Null(), block=arrival.block)
                    )
                    dphi.incoming.append(val)

            for index, local_phi in join.local_phis.items():
                cur = arrival.state.locals[index]
                if local_phi.rep is not Rep.REF:
                    rep = check.not_none(local_phi.rep)
                    local_phi.incoming.append(body_number_of(graph, frames, index, rep, arrival, first_instr))
                elif cur is UNBOUND:
                    local_phi.incoming.append(graph.emit_at(Null(), block=arrival.block))
                elif index in arrival.ctx.owned_locals:
                    local_phi.incoming.append(ta.cast(Value, cur))
                elif isinstance(cur, VirtualEmptyDict):
                    d_v, _ = frames.materialize_virtual_empty_dict(
                        cur,
                        block=arrival.block,
                        state=arrival.state,
                        inline=arrival.ctx,
                        take_local=index,
                    )
                    local_phi.incoming.append(d_v)
                else:
                    owned_l = frames.owned(
                        Entry(ta.cast(Value, cur), owned=False),
                        block=arrival.block,
                        state=arrival.state,
                    )
                    local_phi.incoming.append(owned_l)

            for index, want in enumerate(join.entry_locals):
                if index not in join.local_phis:
                    cur = arrival.state.locals[index]
                    if cur is not want:
                        raise NotInlinedError(f'body join invariant local {index}')
        finally:
            graph.cur, frames.state, scopes.inline = saved

    def _edge(self, source: Block, label: str, state: State, ctx: Inline, *, two_way: bool) -> Block:
        target = self._body_blocks[label]
        needs_join = self._preds.get(label, 0) > 1 or label in self._loop_members
        if not needs_join:
            if label in self._entry_states:
                raise NotInlinedError('irreducible body cfg')
            self._entry_states[label] = (state.copy(), copy_inline(ctx))
            target.preds = [source]
            return target

        join = self._joins.setdefault(label, BodyJoin())
        if two_way:
            edge = self._graph.graph.new_block('edge')
            edge.preds = [source]
            edge.loop = source.loop
            edge.term = Jump(target=target)
        else:
            edge = source

        arrival = BodyArrival(edge, state.copy(), copy_inline(ctx))
        join.arrivals.append(arrival)
        if join.opened:
            self._feed(label, join, arrival)
        return edge if two_way else target

    def _phi_of(self, target: Block, rep: Rep) -> Phi:
        phi = ta.cast(Phi, self._graph.graph.add(Phi(rep=rep)))
        target.phis.append(phi)
        return phi

    def _open_stack_and_deferred(
            self,
            target: Block,
            join: BodyJoin,
            looping: bool,
            st: State,
            ctx: Inline,
    ) -> None:
        first_a = join.arrivals[0]
        for depth in range(len(first_a.state.stack)):
            entries = [a.state.stack[depth] for a in join.arrivals]
            head = entries[0]
            if (
                not looping and
                all(
                    e.value is head.value and e.owned == head.owned and e.local == head.local
                    for e in entries
                )
            ):
                join.stack_phis.append(None)
                st.stack.append(dc.replace(head))
                continue

            reps = {e.value.rep for e in entries}
            plain = (
                not looping and
                len(reps) == 1 and
                head.value.rep is not Rep.REF and
                all(e.local is None for e in entries)
            )
            phi = self._phi_of(target, check.not_none(head.value.rep) if plain else Rep.REF)
            join.stack_phis.append(phi)
            st.stack.append(Entry(phi, owned=phi.rep is Rep.REF))

        max_def = max((len(a.ctx.deferred) for a in join.arrivals), default=0)
        for j in range(max_def):
            vals_d = [a.ctx.deferred[j] if j < len(a.ctx.deferred) else None for a in join.arrivals]
            if vals_d[0] is not None and all(v is vals_d[0] for v in vals_d):
                join.deferred_phis.append(None)
                ctx.deferred.append(vals_d[0])
            else:
                dphi = self._phi_of(target, Rep.REF)
                join.deferred_phis.append(dphi)
                ctx.deferred.append(dphi)

    @staticmethod
    def _find_unboxed_local_rep(join: BodyJoin, vals: list[Local]) -> Rep | None:
        for v_c in vals:
            if not (isinstance(v_c, Value) and v_c.rep in NUMBERS):
                continue

            cand_rep = v_c.rep
            if all(
                isinstance(v_a, Value) and
                (
                    v_a.rep is cand_rep or
                    (
                        cand_rep is Rep.INT and
                        (
                            v_a in a_a.state.ints or
                            (
                                isinstance(v_a, Const) and
                                type(v_a.obj) is int and
                                -COMPACT_LIMIT < v_a.obj < COMPACT_LIMIT
                            )
                        )
                    ) or
                    (
                        cand_rep is Rep.FLOAT and
                        (
                            v_a in a_a.state.floats or
                            (
                                isinstance(v_a, Const) and
                                type(v_a.obj) is float
                            )
                        )
                    )
                )
                for a_a, v_a in zip(join.arrivals, vals)
            ):
                return cand_rep
            return None

        return None

    def _open_locals(
            self,
            target: Block,
            join: BodyJoin,
            looping: bool,
            stores: dict[int, Rep | None],
            st: State,
            ctx: Inline,
    ) -> None:
        first_a = join.arrivals[0]
        for index in range(len(first_a.state.locals)):
            vals = [a.state.locals[index] for a in join.arrivals]
            owned_flags = [index in a.ctx.owned_locals for a in join.arrivals]
            unbound_flags = [
                a.state.locals[index] is UNBOUND or index in a.ctx.maybe_unbound
                for a in join.arrivals
            ]
            stored = index in stores
            if (
                not stored and
                all(v is vals[0] for v in vals) and
                all(o == owned_flags[0] for o in owned_flags) and
                all(u == unbound_flags[0] for u in unbound_flags)
            ):
                st.locals.append(vals[0])
                if owned_flags[0]:
                    ctx.owned_locals.add(index)
                if unbound_flags[0] and vals[0] is not UNBOUND:
                    ctx.maybe_unbound.add(index)
                continue

            all_bound = not any(unbound_flags)
            reps = {v.rep for v in vals if isinstance(v, Value)}
            predicted = stores.get(index) if looping else None
            if (
                predicted is not None and
                any(a.state.number(a.state.locals[index]) not in (None, predicted) for a in join.arrivals)
            ):
                predicted = None

            if (
                predicted is not None and
                any(
                    isinstance(a.state.locals[index], Value) and
                    index in a.ctx.owned_locals and
                    any(e.value is a.state.locals[index] and not e.owned for e in a.state.stack)
                    for a in join.arrivals
                )
            ):
                predicted = None

            if (
                not looping and
                all_bound and
                len(reps) == 1 and
                next(iter(reps)) is not Rep.REF and
                not any(owned_flags)
            ):
                phi = join.local_phis[index] = self._phi_of(target, check.not_none(next(iter(reps))))
                st.locals.append(phi)

            elif predicted is not None and all_bound:
                phi = join.local_phis[index] = self._phi_of(target, predicted)
                st.locals.append(phi)

            else:
                unboxed_rep = (
                    self._find_unboxed_local_rep(join, vals)
                    if not looping and all_bound and not any(owned_flags) else
                    None
                )
                if unboxed_rep is not None:
                    phi = join.local_phis[index] = self._phi_of(target, unboxed_rep)
                    st.locals.append(phi)
                else:
                    phi = join.local_phis[index] = self._phi_of(target, Rep.REF)
                    st.locals.append(phi)
                    ctx.owned_locals.add(index)
                    if any(unbound_flags):
                        ctx.maybe_unbound.add(index)

    def _open(self, block: DecodedBlock) -> tuple[State, Inline]:
        join = self._joins[block.label]
        target = self._body_blocks[block.label]
        looping = block.label in self._loop_members
        stores = self._loop_stores.get(block.label, {}) if looping else {}
        if not looping and len(join.arrivals) == 1:
            a = join.arrivals[0]
            target.preds = [a.block]
            join.opened = True
            return a.state.copy(), copy_inline(a.ctx)

        first_a = join.arrivals[0]
        st = State(
            [],
            [],
            {k: v for k, v in first_a.state.ints.items() if all(a.state.ints.get(k) is v for a in join.arrivals)},
            {k: v for k, v in first_a.state.floats.items() if all(a.state.floats.get(k) is v for a in join.arrivals)},
            {
                k: v
                for k, v in first_a.state.types.items()
                if (
                    (type_in(v.cls, IMMUTABLE_TYPES) if looping else True) and
                    all(a.state.types.get(k) == v for a in join.arrivals)
                )
            },
        )
        ctx = copy_inline(first_a.ctx)
        ctx.owned_locals = set()
        ctx.maybe_unbound = set()
        ctx.deferred = []
        ctx.done = looping or any(a.ctx.done for a in join.arrivals)
        ctx.ran_python = looping or any(a.ctx.ran_python for a in join.arrivals)
        ctx.callouts = max(a.ctx.callouts for a in join.arrivals)
        ctx.loop_callouts = max(a.ctx.loop_callouts for a in join.arrivals)
        ctx.monomorphized = any(a.ctx.monomorphized for a in join.arrivals)

        self._open_stack_and_deferred(target, join, looping, st, ctx)
        self._open_locals(target, join, looping, stores, st, ctx)

        join.entry_locals = list(st.locals)
        join.opened = True
        for arrival in join.arrivals:
            self._feed(block.label, join, arrival)

        if not looping:
            for phi in target.phis:
                types_ = {v.type for v in phi.incoming}
                if len(types_) == 1:
                    phi.type = next(iter(types_))

        return st, ctx

    def _finish_return(self, st: State, ctx: Inline) -> None:
        if len(st.stack) != 1:
            raise NotInlinedError('stack')

        frames = self._frames
        entry = st.stack.pop()
        if isinstance(entry.value, (VirtualTuple, VirtualEmptyDict)):
            result = frames.boxed(entry)
        elif entry.value.rep is not Rep.REF or entry.local is not None:
            result = Entry(entry.value)
        elif entry.owned:
            result = entry
        else:
            result = Entry(frames.owned(entry), owned=True)

        self._exits.append(Exit(self._graph.cur, st, ctx, result))

    def _finish_for_iter(
            self,
            block: DecodedBlock,
            last: DecodedInstr,
            st: State,
            ctx: Inline,
            resumable: bool,
    ) -> None:
        graph = self._graph
        frames = self._frames
        if not resumable or len(st.stack) < 2 or not self._cfg.is_static_null(st.stack[-1].value, self._scopes.inline):
            raise NotInlinedError('FOR_ITER')

        st.clear_types()
        ctx.done = True
        ctx.ran_python = True
        source = graph.cur
        state = frames.frame_state(last)
        kind = self._branches.loop_kind(last)
        it_v = st.stack[-2].value
        if kind is None:
            if (it_k := type_get(ITER_LOOP_KINDS, it_v.type)) is not None:
                kind = it_k
            elif isinstance(it_v, Phi) and it_v.incoming and (in_t := it_v.incoming[0].type) is not None:
                kind = type_get(ITER_LOOP_KINDS, in_t)

        it_cls_f = it_v.type
        if (
            it_cls_f is None and
            isinstance(it_v, Phi) and
            it_v in source.phis and
            block.label in self._loop_members and
            it_v.incoming and
            (cand_f := it_v.incoming[0].type) is not None and
            type_get(ITER_ELEM_TYPES, cand_f) is not None and
            all(inc.type is cand_f for inc in it_v.incoming)
        ):
            it_cls_f = cand_f
            self._typed_body_phis[it_v] = cand_f
        elem_cls = type_get(ITER_ELEM_TYPES, it_cls_f) if it_cls_f is not None else None

        exhausted_label, body_label = block.successors
        body_state = st.copy()
        body_edge_blk = graph.graph.new_block('for body')
        body_edge_blk.preds = [source]
        body_edge_blk.loop = source.loop
        item_v_f = graph.emit_at(IterItem(type=elem_cls), block=body_edge_blk)
        body_state.stack.append(Entry(item_v_f, owned=True))
        if elem_cls is not None and (ever_f := _rt.type_version(elem_cls)):
            body_state.types[item_v_f] = TypeFact(elem_cls, ever_f)
        body_edge_blk.term = Jump(
            target=self._edge(body_edge_blk, body_label, body_state, ctx, two_way=False),
        )

        exh_edge_blk = graph.graph.new_block('for exhausted')
        exh_edge_blk.preds = [source]
        exh_edge_blk.loop = self._start.loop or (exhausted_label in self._in_loop_blocks)
        exh_edge_blk.term = Jump(
            target=self._edge(exh_edge_blk, exhausted_label, st.copy(), ctx, two_way=False),
        )
        source.term = ForIter(
            instr=last,
            state=state,
            exhausted=exh_edge_blk,
            body=body_edge_blk,
            exhausted_at=self._by_label[exhausted_label].instrs[0],
            body_at=self._by_label[body_label].instrs[0],
            kind=kind,
        )

    def _eval_branch_cond(
            self,
            last: DecodedInstr,
            taken: str,
            fall: str,
            st: State,
            resumable: bool,
    ) -> _BranchCond | None:
        graph = self._graph
        frames = self._frames
        branches = self._branches
        name = last.opinfo.name
        top = st.stack[-1]
        ways = (taken, fall)
        given_up: Value | None = None
        close_on_hot: Value | None = None
        cold_way: int | None = None
        pre_state: FrameState | None = None

        if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') and top.value.rep in (Rep.BOOL, Rep.REF):
            if name == 'POP_JUMP_IF_FALSE':
                ways = (fall, taken)

            if resumable and not isinstance(top.value, (Const, ConstBool)):
                cold_way = branches.cold_branch_way(last, ways[0], ways[1], self._by_label, in_inline=True)
                if cold_way is not None and only_raises(self._by_label, self._by_label[ways[cold_way]]):
                    cold_way = None
                if cold_way is not None:
                    pre_state = frames.frame_state(last)

            st.stack.pop()
            if top.value.rep is Rep.BOOL:
                cond: Value = top.value
            elif isinstance(top.value, Const) and type(top.value.obj) is bool:
                cond = graph.emit_at(ConstBool(value=top.value.obj))
            else:
                cond = graph.emit_at(IsTrue(args=[top.value]))
            return _BranchCond(cond, ways, given_up, close_on_hot, cold_way, pre_state)

        if (
            name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and
            top.value.rep is Rep.REF and
            top.local is None
        ):
            if name == 'POP_JUMP_IF_NOT_NONE':
                ways = (fall, taken)

            if resumable and not isinstance(top.value, (Const, VirtualTuple, VirtualEmptyDict)):
                cold_way = branches.cold_branch_way(last, ways[0], ways[1], self._by_label, in_inline=True)
                if cold_way is not None:
                    pre_state = frames.frame_state(last)

            st.stack.pop()
            if isinstance(top.value, Const):
                cond = graph.emit_at(ConstBool(value=top.value.obj is None))
            elif isinstance(top.value, (VirtualTuple, VirtualEmptyDict)):
                cond = graph.emit_at(ConstBool(value=False))
            else:
                cond = graph.emit_at(IsNone(args=[top.value]))

            if top.owned:
                if type_in(frames.type_of(top), NO_FINALIZER):
                    if cold_way is not None:
                        close_on_hot = top.value
                    else:
                        graph.emit_at(Close(args=[top.value]))
                else:
                    given_up = top.value
            return _BranchCond(cond, ways, given_up, close_on_hot, cold_way, pre_state)

        if resumable:
            graph.cur.term = Leave(state=frames.frame_state(last))
            return None

        raise NotInlinedError(name)

    def _finish_branch(
            self,
            block: DecodedBlock,
            last: DecodedInstr,
            st: State,
            ctx: Inline,
            resumable: bool,
    ) -> None:
        taken, fall = block.successors
        branch_info = self._eval_branch_cond(last, taken, fall, st, resumable)
        if branch_info is None:
            return
        cond = branch_info.cond
        ways = branch_info.ways
        given_up = branch_info.given_up
        close_on_hot = branch_info.close_on_hot
        cold_way = branch_info.cold_way
        pre_state = branch_info.pre_state

        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        effects = self._effects
        source = graph.cur
        if isinstance(cond, ConstBool):
            way_i = 0 if cond.value else 1
            chosen = ways[way_i]
            if given_up is not None and way_i == 1:
                effects.release(last, [given_up], then=self._by_label[chosen].instrs[0])
            source.term = Jump(
                target=self._edge(source, chosen, frames.state, ctx, two_way=False),
            )
            return

        name = last.opinfo.name
        br_counts = scopes.profile.read(Branches, last.offset)
        arm_counts: tuple[int, int] | None = None
        if br_counts is not None:
            if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE'):
                arm_counts = (br_counts[2] + br_counts[3], br_counts[1] + br_counts[0])
            elif name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE'):
                arm_counts = (br_counts[0], br_counts[1] + br_counts[2] + br_counts[3])

        targets: list[Block] = []
        for way_i, label in enumerate(ways):
            if arm_counts is not None and arm_counts[way_i] > 0:
                self._live_blocks.add(label)

            if way_i == cold_way and pre_state is not None:
                cold_blk = graph.graph.new_block('cold branch')
                cold_blk.preds = [source]
                cold_blk.loop = source.loop
                cold_blk.term = Leave(state=pre_state)
                targets.append(cold_blk)

            elif given_up is not None and way_i == 1:
                edge = graph.graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                edge_st = st.copy()
                edge_ctx = copy_inline(ctx)
                saved = (graph.cur, frames.state, scopes.inline)
                graph.cur, frames.state, scopes.inline = edge, edge_st, edge_ctx
                try:
                    effects.release(last, [given_up], then=self._by_label[label].instrs[0])
                    graph.cur.term = Jump(
                        target=self._edge(graph.cur, label, frames.state, edge_ctx, two_way=False),
                    )
                finally:
                    graph.cur, frames.state, scopes.inline = saved
                targets.append(edge)

            elif close_on_hot is not None and way_i == 1:
                edge = graph.graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                graph.emit_at(Close(args=[close_on_hot]), block=edge)
                edge.term = Jump(
                    target=self._edge(edge, label, st, ctx, two_way=False),
                )
                targets.append(edge)

            else:
                targets.append(self._edge(source, label, st, ctx, two_way=True))

        source.term = Branch(cond=cond, then=targets[0], orelse=targets[1])

    def _step_terminator(
            self,
            block: DecodedBlock,
            last: DecodedInstr,
            st: State,
            ctx: Inline,
            block_live: bool,
    ) -> None:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        control = last.opinfo.control
        resumable = ctx.resumed is not None

        if control == 'return':
            self._finish_return(st, ctx)

        elif control == 'next':
            if not lift_body_instr(graph, scopes, frames, last, lift_instr=self._lift_instr, block_live=block_live):
                return
            ctx = check.not_none(scopes.inline)
            self._note_ctx(ctx)
            if block_live:
                self._live_blocks.add(block.successors[0])
            graph.cur.term = Jump(
                target=self._edge(graph.cur, block.successors[0], frames.state, ctx, two_way=False),
            )

        elif control == 'jump':
            if last.opinfo.name == 'JUMP_BACKWARD':
                graph.emit_at(BackEdge(
                    instr=last,
                    state=frames.frame_state(last, next_instr=last),
                ))
                ctx.done = True
                ctx.ran_python = True
            if block_live:
                self._live_blocks.add(block.successors[0])
            graph.cur.term = Jump(
                target=self._edge(graph.cur, block.successors[0], st, ctx, two_way=False),
            )

        elif control == 'for_iter':
            self._finish_for_iter(block, last, st, ctx, resumable)

        elif control == 'branch':
            self._finish_branch(block, last, st, ctx, resumable)

        else:
            if not resumable:
                raise NotInlinedError(last.opinfo.name)
            graph.cur.term = Leave(state=frames.frame_state(last))

    def run(self) -> tuple[int, bool]:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        init_ctx = check.not_none(scopes.inline)
        if self._entry_looped:
            self._start.term = Jump(
                target=self._edge(self._start, self._entry_label, frames.state, init_ctx, two_way=False),
            )
        else:
            self._entry_states[self._entry_label] = (frames.state, init_ctx)

        for block in self._order:
            if block.label in self._joins:
                st, ctx = self._open(block)
            elif block.label in self._entry_states:
                st, ctx = self._entry_states.pop(block.label)
            else:
                continue  # (unreachable: every predecessor left via Leave or only_raises)

            graph.cur = self._body_blocks[block.label]
            frames.state = st
            scopes.inline = ctx
            ctx.in_loop = self._outer_in_loop or (block.label in self._in_loop_blocks)
            if len(st.stack) != block.entry_depth:
                raise NotInlinedError('body stack depth mismatch')

            if only_raises(self._by_label, block):
                graph.cur.term = Leave(state=frames.frame_state(block.instrs[0]))
                if self._only_raises_blks is not None:
                    self._only_raises_blks.add(graph.cur)
                continue

            block_live = block.label in self._live_blocks
            left_early = False
            for instr in block.instrs[:-1]:
                if not lift_body_instr(
                    graph,
                    scopes,
                    frames,
                    instr,
                    lift_instr=self._lift_instr,
                    block_live=block_live,
                ):
                    left_early = True
                    break
            if left_early:
                continue

            st = frames.state
            ctx = check.not_none(scopes.inline)
            self._note_ctx(ctx)
            self._step_terminator(block, block.instrs[-1], st, ctx, block_live)

        for phi_t, want_cls_t in self._typed_body_phis.items():
            if not phi_t.incoming or not all(phi_preserves_type(inc, phi_t, want_cls_t) for inc in phi_t.incoming):
                raise NotInlinedError('body loop stack phi changed type')

        return self._max_loop_co, self._any_mono


def splice_cfg(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        frames: FrameStateModel,
        effects: FrameEffects,
        branches: LandingBranchPolicy,
        cfg: CfgState,
        joins: JoinAndLoopLifter,
        order: list[DecodedBlock],
        exits: list[Exit],
        *,
        lift_instr: LiftInstrFn,
        outer_in_loop: bool,
        only_raises_blks: set[Block] | None = None,
) -> tuple[int, bool]:
    """
    Lift a spliced body's CFG in reverse postorder into the caller's graph. Shared tails meet at SSA joins
    instead of duplicating paths, and `while`/`for` loops keep their loop headers with local/stack phis,
    in-place `Release`, `BackEdge`, and `ForIter`.
    """

    return _CfgSplicer(
        graph,
        scopes,
        frames,
        effects,
        branches,
        cfg,
        joins,
        order,
        exits,
        lift_instr=lift_instr,
        outer_in_loop=outer_in_loop,
        only_raises_blks=only_raises_blks,
    ).run()
