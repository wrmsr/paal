"""Callee body CFG splicing, pure-leaf resumed-block elimination, and function splicing (docs/79)."""
import itertools
import types
import typing as ta

from .... import _rt
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import UnsupportedError
from ....bytecode.decoding import decode
from ....utils import check
from ....utils import dataclasses as dc
from ...ir import ops as _ops
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.graphs import Raise
from ...ir.ops import BackEdge
from ...ir.ops import BoolOf
from ...ir.ops import BuildDict
from ...ir.ops import Call
from ...ir.ops import CallBound
from ...ir.ops import CallKnown
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Compare
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import Generic
from ...ir.ops import GuardFunction
from ...ir.ops import GuardGlobal
from ...ir.ops import GuardIs
from ...ir.ops import IntBinary
from ...ir.ops import IntCompare
from ...ir.ops import IsNone
from ...ir.ops import IsTrue
from ...ir.ops import IterItem
from ...ir.ops import Leaf
from ...ir.ops import Length
from ...ir.ops import ListToTuple
from ...ir.ops import LoadField
from ...ir.ops import Null
from ...ir.ops import PolyEq
from ...ir.ops import Resumed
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
from ..errors import HirUnsupportedError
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
from ..tracking import fixed_type
from .common import BOOKKEEPING_INLINE_OPS
from .common import CO_VARARGS
from .common import CO_VARKEYWORDS
from .common import COMPACT_LIMIT
from .common import ESCAPING_CALLOUT_OPS
from .common import ITER_ELEM_TYPES
from .common import ITER_LOOP_KINDS
from .common import LOCAL_WRITERS
from .common import MAX_INLINE_DEPTH
from .common import MAX_INLINE_DEPTH_VIRTUAL
from .common import MAX_INLINE_INSTRS
from .common import MAX_INLINE_INSTRS_VIRTUAL
from .common import MAX_INLINE_INSTRS_WRAPPER
from .common import MAX_INLINE_LIFTED_OPS
from .common import MAX_INLINE_LIFTED_OPS_VIRTUAL
from .common import MAX_INLINE_SOFT_INSTRS
from .common import MAX_TOTAL_SPLICED_OPS_LOOP
from .common import MAX_TOTAL_SPLICED_OPS_STRAIGHT
from .common import NO_BOUND_SELF
from .common import PEA_ELIDABLE_OPS
from .common import PURE_LEAF_ABORT_OPS
from .common import PURE_LOCAL_CONTAINER_OPS
from .common import SLOT_WRITERS
from .common import SPECULATED
from .common import STORES
from .common import TINY_INLINE_EFF_OPS
from .common import TINY_INLINE_INSTRS
from .common import TINY_INLINE_LIFTED_OPS
from .common import VIRTUAL_ARG_BUDGET_BONUS_LOOP
from .common import VIRTUAL_ARG_BUDGET_BONUS_STRAIGHT
from .common import VIRTUAL_ARG_BUDGET_MAX_EFF_OPS
from .common import VIRTUAL_ARG_CALLOUT_MAX_EFF_OPS
from .common import VIRTUAL_ARG_EXTRA_DEPTH_INSTRS
from .common import BodyArrival
from .common import BodyJoin
from .common import BoundParams
from .common import Exit
from .common import SpliceBudget
from .common import bind_call_params
from .common import copy_inline
from .common import install_callee_env
from .common import is_plain_code
from .common import is_plain_coro
from .common import is_virtual_arg
from .common import merge_deferred_phis
from .common import phi_preserves_type
from .common import restore_lifter_outer
from .common import returns_only_none
from .common import rollback_lifter
from .common import save_lifter_state


if ta.TYPE_CHECKING:
    from ..lifter import Lifter


##


def resumes_at(lf: Lifter, block: Block) -> bool:
    """Whether any frame state made so far says the interpreter may finish a callee and go on at `block`."""

    def there(state: FrameState | None) -> bool:
        return state is not None and state.callee is not None and state.callee.resumed is block

    for b in lf.graph.blocks[block.number:]:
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


def callee_instr_observed(lf: Lifter, instr: DecodedInstr) -> bool:
    """
    Whether the callee's own Tier-1 profile already proved a non-call instruction `instr` executes at runtime.
    (Un-inlined CALLs on cold arms are intentionally left to docs/81 `counted_sites` / `quiet_sites` so rare
    cold-call arms like `if self.v is None: return make(default)` keep their splice.)
    """

    if instr.opinfo.name in ('CALL', 'CALL_KW'):
        return False
    off = instr.offset
    if off in lf.callee_despecialized:
        return True
    prof = lf.profile
    if isinstance(prof, EmptyProfile):
        return False
    seen = prof.read(OperandTypes, off)
    if seen is not None and len(seen) > 0 and all(s.types > 0 for s in seen):
        return True
    rec = prof.read(Receivers, off)
    if rec is not None and rec.things > 0:
        return True
    return False


def lift_body_instr(lf: Lifter, instr: DecodedInstr, *, block_live: bool = False) -> bool:
    """
    Lift one instruction of a body being spliced in. False: this way through the body ends here - `instr` is
    one this code has no form for in a body, and the interpreter goes on: from `instr`, in the callee, where
    the body can say where it has got to (docs/79); else from the body's call, which it makes itself.
    """

    ctx = lf.inline
    if ctx is None:
        lf.lift_instr(instr)
        return True

    cur, mark = lf.cur, len(lf.cur.ops)
    before = lf.state.copy()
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
        lf.lift_instr(instr)
    except NotInlinedError:
        if lf.cur is not cur or lf.inline is not ctx:
            raise  # (not undone from here)
        is_call = instr.opinfo.name in ('CALL', 'CALL_KW')
        if (
            not ctx.quiet and
            not ctx.counting and
            not is_call and
            (block_live or callee_instr_observed(lf, instr))
        ):
            # Do not silently turn a profile-proven live instruction inside a callee into a hot Leave trap:
            # abort the splice so the caller emits a direct fast call to the callee's own compiled code.
            raise
        del cur.ops[mark:]
        lf.state = before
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
        cur.term = lf.arena.alloc(Leave, state=lf.frame_state(instr))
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


def body_number_of(lf: Lifter, index: int, rep: Rep, arrival: BodyArrival, first: DecodedInstr) -> Value:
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
            twin = lf.emit_at(lf.arena.alloc(ConstInt, value=cur.obj), block=blk)
        elif rep is Rep.FLOAT and isinstance(cur, Const) and type(cur.obj) is float:
            twin = lf.emit_at(lf.arena.alloc(ConstFloat, obj=cur.obj), block=blk)
        else:
            unbox = UnboxInt if rep is Rep.INT else UnboxFloat
            twin = lf.emit_at(unbox(args=[cur], state=lf.frame_state_at(first, st)), block=blk)

        twins[cur] = twin

    if index in ctx.owned_locals:
        if any(e.value is cur and not e.owned for e in st.stack):
            raise NotInlinedError('borrowed numeric local on stack')
        lf.emit_at(lf.arena.alloc(Close, args=[cur]), block=blk)
        ctx.owned_locals.discard(index)

    return twin


def scan_body_loops(
        lf: Lifter,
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
                    note(STORES[name](instr.oparg), lf.number_fed(instr))
                    if name == 'STORE_FAST_STORE_FAST':
                        note(instr.oparg & 15, None)
                elif name in SLOT_WRITERS:
                    note(instr.oparg, None)
                elif name in LOCAL_WRITERS:
                    for index in range(lf.code.co_nlocals):
                        note(index, None)

        stores[header] = found

    return members, in_loop, stores


def get_callee_plans(
        lf: Lifter,
        code: types.CodeType,
        profile: Profile,
        decoded: DecodedCode,
) -> tuple[CallPlans, ta.Sequence[object]]:
    if lf.plan_callee is None:
        return NO_CALL_PLANS, ()
    cached = lf.callee_plans.get(code)
    if cached is None:
        cached = lf.callee_plans[code] = lf.plan_callee(code, profile, decoded)
    return cached


##


class _CfgSplicer:
    """Short-lived collaborator that lifts a callee CFG in reverse postorder into the caller's graph."""

    __slots__ = (
        '_any_mono',
        '_body_blocks',
        '_by_label',
        '_entry_label',
        '_entry_looped',
        '_entry_states',
        '_exits',
        '_in_loop_blocks',
        '_joins',
        '_lf',
        '_live_blocks',
        '_loop_members',
        '_loop_stores',
        '_max_loop_co',
        '_only_raises_blks',
        '_order',
        '_outer_in_loop',
        '_preds',
        '_start',
        '_typed_body_phis',
    )

    def __init__(
            self,
            lf: Lifter,
            order: list[DecodedBlock],
            exits: list[Exit],
            *,
            outer_in_loop: bool,
            only_raises_blks: set[Block] | None,
    ) -> None:
        self._lf = lf
        self._order = order
        self._exits = exits
        self._outer_in_loop = outer_in_loop
        self._only_raises_blks = only_raises_blks
        self._by_label = {b.label: b for b in order}
        self._loop_members, self._in_loop_blocks, self._loop_stores = scan_body_loops(lf, order, self._by_label)
        self._entry_label = order[0].label
        self._start = lf.cur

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
                hb = lf.graph.new_block(f'spliced {b.label}')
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
        lf = self._lf
        saved = (lf.cur, lf.state, lf.inline)
        lf.cur, lf.state, lf.inline = arrival.block, arrival.state, arrival.ctx
        try:
            target = self._body_blocks[label]
            first_instr = self._by_label[label].instrs[0]
            target.preds.append(arrival.block)
            for at, phi in enumerate(join.stack_phis):
                if phi is not None:
                    if phi.rep is Rep.REF:
                        owned_v = lf.owned(arrival.state.stack[at], block=arrival.block, state=arrival.state)
                        arrival.state.stack[at] = Entry(owned_v, owned=True)
                    phi.incoming.append(arrival.state.stack[at].value)

            for j, dphi in enumerate(join.deferred_phis):
                if dphi is not None:
                    val = (
                        arrival.ctx.deferred[j]
                        if j < len(arrival.ctx.deferred) else
                        lf.emit_at(lf.arena.alloc(Null), block=arrival.block)
                    )
                    dphi.incoming.append(val)

            for index, local_phi in join.local_phis.items():
                cur = arrival.state.locals[index]
                if local_phi.rep is not Rep.REF:
                    rep = check.not_none(local_phi.rep)
                    local_phi.incoming.append(body_number_of(lf, index, rep, arrival, first_instr))
                elif cur is UNBOUND:
                    local_phi.incoming.append(lf.emit_at(lf.arena.alloc(Null), block=arrival.block))
                elif index in arrival.ctx.owned_locals:
                    local_phi.incoming.append(ta.cast(Value, cur))
                else:
                    owned_l = lf.owned(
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
            lf.cur, lf.state, lf.inline = saved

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
            edge = self._lf.graph.new_block('edge')
            edge.preds = [source]
            edge.loop = source.loop
            edge.term = self._lf.arena.alloc(Jump, target=target)
        else:
            edge = source

        arrival = BodyArrival(edge, state.copy(), copy_inline(ctx))
        join.arrivals.append(arrival)
        if join.opened:
            self._feed(label, join, arrival)
        return edge if two_way else target

    def _phi_of(self, target: Block, rep: Rep) -> Phi:
        phi = ta.cast(Phi, self._lf.graph.add(self._lf.arena.alloc(Phi, rep=rep)))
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
                if (v.cls in IMMUTABLE_TYPES if looping else True)
                and all(a.state.types.get(k) == v for a in join.arrivals)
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
        entry = st.stack.pop()
        if isinstance(entry.value, (VirtualTuple, VirtualEmptyDict)):
            result = self._lf.boxed(entry)
        elif entry.value.rep is not Rep.REF or entry.local is not None:
            result = Entry(entry.value)
        elif entry.owned:
            result = entry
        else:
            result = Entry(self._lf.owned(entry), owned=True)

        self._exits.append(Exit(self._lf.cur, st, ctx, result))

    def _finish_for_iter(
            self,
            block: DecodedBlock,
            last: DecodedInstr,
            st: State,
            ctx: Inline,
            resumable: bool,
    ) -> None:
        lf = self._lf
        if not resumable or len(st.stack) < 2 or not lf.is_static_null(st.stack[-1].value):
            raise NotInlinedError('FOR_ITER')
        st.clear_types()
        ctx.done = True
        ctx.ran_python = True
        source = lf.cur
        state = lf.frame_state(last)
        kind = lf.loop_kind(last)
        it_v = st.stack[-2].value
        if kind is None:
            if it_v.type is not None and it_v.type in ITER_LOOP_KINDS:
                kind = ITER_LOOP_KINDS[it_v.type]
            elif isinstance(it_v, Phi) and it_v.incoming and (in_t := it_v.incoming[0].type) is not None:
                kind = ITER_LOOP_KINDS.get(in_t)

        it_cls_f = it_v.type
        if (
            it_cls_f is None and
            isinstance(it_v, Phi) and
            it_v in source.phis and
            block.label in self._loop_members and
            it_v.incoming and
            (cand_f := it_v.incoming[0].type) is not None and
            cand_f in ITER_ELEM_TYPES and
            all(inc.type is cand_f for inc in it_v.incoming)
        ):
            it_cls_f = cand_f
            self._typed_body_phis[it_v] = cand_f
        elem_cls = ITER_ELEM_TYPES.get(it_cls_f) if it_cls_f is not None else None

        exhausted_label, body_label = block.successors
        body_state = st.copy()
        body_edge_blk = lf.graph.new_block('for body')
        body_edge_blk.preds = [source]
        body_edge_blk.loop = source.loop
        item_v_f = lf.emit_at(lf.arena.alloc(IterItem, type=elem_cls), block=body_edge_blk)
        body_state.stack.append(Entry(item_v_f, owned=True))
        if elem_cls is not None and (ever_f := _rt.type_version(elem_cls)):
            body_state.types[item_v_f] = TypeFact(elem_cls, ever_f)
        body_edge_blk.term = lf.arena.alloc(
            Jump,
            target=self._edge(body_edge_blk, body_label, body_state, ctx, two_way=False),
        )

        exh_edge_blk = lf.graph.new_block('for exhausted')
        exh_edge_blk.preds = [source]
        exh_edge_blk.loop = self._start.loop or (exhausted_label in self._in_loop_blocks)
        exh_edge_blk.term = lf.arena.alloc(
            Jump,
            target=self._edge(exh_edge_blk, exhausted_label, st.copy(), ctx, two_way=False),
        )
        source.term = lf.arena.alloc(
            ForIter,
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
    ) -> tuple[Value, tuple[str, str], Value | None, Value | None, int | None, FrameState | None] | None:
        lf = self._lf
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
                cold_way = lf.cold_branch_way(last, ways[0], ways[1], self._by_label, in_inline=True)
                if cold_way is not None and only_raises(self._by_label, self._by_label[ways[cold_way]]):
                    cold_way = None
                if cold_way is not None:
                    pre_state = lf.frame_state(last)
            st.stack.pop()
            if top.value.rep is Rep.BOOL:
                cond: Value = top.value
            elif isinstance(top.value, Const) and type(top.value.obj) is bool:
                cond = lf.emit_at(lf.arena.alloc(ConstBool, value=top.value.obj))
            else:
                cond = lf.emit_at(lf.arena.alloc(IsTrue, args=[top.value]))
            return cond, ways, given_up, close_on_hot, cold_way, pre_state

        if (
            name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and
            top.value.rep is Rep.REF and
            top.local is None
        ):
            if name == 'POP_JUMP_IF_NOT_NONE':
                ways = (fall, taken)
            if resumable and not isinstance(top.value, (Const, VirtualTuple, VirtualEmptyDict)):
                cold_way = lf.cold_branch_way(last, ways[0], ways[1], self._by_label, in_inline=True)
                if cold_way is not None:
                    pre_state = lf.frame_state(last)
            st.stack.pop()
            if isinstance(top.value, Const):
                cond = lf.emit_at(lf.arena.alloc(ConstBool, value=top.value.obj is None))
            elif isinstance(top.value, (VirtualTuple, VirtualEmptyDict)):
                cond = lf.emit_at(lf.arena.alloc(ConstBool, value=False))
            else:
                cond = lf.emit_at(lf.arena.alloc(IsNone, args=[top.value]))

            if top.owned:
                if lf.type_of(top) in NO_FINALIZER:
                    if cold_way is not None:
                        close_on_hot = top.value
                    else:
                        lf.emit_at(lf.arena.alloc(Close, args=[top.value]))
                else:
                    given_up = top.value
            return cond, ways, given_up, close_on_hot, cold_way, pre_state

        if resumable:
            lf.cur.term = lf.arena.alloc(Leave, state=lf.frame_state(last))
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
        cond, ways, given_up, close_on_hot, cold_way, pre_state = branch_info

        lf = self._lf
        source = lf.cur
        if isinstance(cond, ConstBool):
            way_i = 0 if cond.value else 1
            chosen = ways[way_i]
            if given_up is not None and way_i == 1:
                lf.release_at(last, [given_up], then=self._by_label[chosen].instrs[0])
            source.term = lf.arena.alloc(
                Jump,
                target=self._edge(source, chosen, lf.state, ctx, two_way=False),
            )
            return

        name = last.opinfo.name
        br_counts = lf.profile.read(Branches, last.offset)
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
                cold_blk = lf.graph.new_block('cold branch')
                cold_blk.preds = [source]
                cold_blk.loop = source.loop
                cold_blk.term = lf.arena.alloc(Leave, state=pre_state)
                targets.append(cold_blk)
            elif given_up is not None and way_i == 1:
                edge = lf.graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                edge_st = st.copy()
                edge_ctx = copy_inline(ctx)
                saved = (lf.cur, lf.state, lf.inline)
                lf.cur, lf.state, lf.inline = edge, edge_st, edge_ctx
                try:
                    lf.release_at(last, [given_up], then=self._by_label[label].instrs[0])
                    lf.cur.term = lf.arena.alloc(
                        Jump,
                        target=self._edge(lf.cur, label, lf.state, edge_ctx, two_way=False),
                    )
                finally:
                    lf.cur, lf.state, lf.inline = saved
                targets.append(edge)
            elif close_on_hot is not None and way_i == 1:
                edge = lf.graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                lf.emit_at(lf.arena.alloc(Close, args=[close_on_hot]), block=edge)
                edge.term = lf.arena.alloc(
                    Jump, target=self._edge(edge, label, st, ctx, two_way=False),
                )
                targets.append(edge)
            else:
                targets.append(self._edge(source, label, st, ctx, two_way=True))

        source.term = lf.arena.alloc(Branch, cond=cond, then=targets[0], orelse=targets[1])

    def _step_terminator(
            self,
            block: DecodedBlock,
            last: DecodedInstr,
            st: State,
            ctx: Inline,
            block_live: bool,
    ) -> None:
        lf = self._lf
        control = last.opinfo.control
        resumable = ctx.resumed is not None

        if control == 'return':
            self._finish_return(st, ctx)
        elif control == 'next':
            if not lift_body_instr(lf, last, block_live=block_live):
                return
            ctx = check.not_none(lf.inline)
            self._note_ctx(ctx)
            if block_live:
                self._live_blocks.add(block.successors[0])
            lf.cur.term = lf.arena.alloc(
                Jump,
                target=self._edge(lf.cur, block.successors[0], lf.state, ctx, two_way=False),
            )
        elif control == 'jump':
            if last.opinfo.name == 'JUMP_BACKWARD':
                lf.emit_at(lf.arena.alloc(
                    BackEdge, instr=last, state=lf.frame_state(last, next_instr=last),
                ))
                ctx.done = True
                ctx.ran_python = True
            if block_live:
                self._live_blocks.add(block.successors[0])
            lf.cur.term = lf.arena.alloc(
                Jump, target=self._edge(lf.cur, block.successors[0], st, ctx, two_way=False),
            )
        elif control == 'for_iter':
            self._finish_for_iter(block, last, st, ctx, resumable)
        elif control == 'branch':
            self._finish_branch(block, last, st, ctx, resumable)
        else:
            if not resumable:
                raise NotInlinedError(last.opinfo.name)
            lf.cur.term = lf.arena.alloc(Leave, state=lf.frame_state(last))

    def run(self) -> tuple[int, bool]:
        lf = self._lf
        init_ctx = check.not_none(lf.inline)
        if self._entry_looped:
            self._start.term = lf.arena.alloc(
                Jump, target=self._edge(self._start, self._entry_label, lf.state, init_ctx, two_way=False),
            )
        else:
            self._entry_states[self._entry_label] = (lf.state, init_ctx)

        for block in self._order:
            if block.label in self._joins:
                st, ctx = self._open(block)
            elif block.label in self._entry_states:
                st, ctx = self._entry_states.pop(block.label)
            else:
                continue  # (unreachable: every predecessor left via Leave or only_raises)

            lf.cur = self._body_blocks[block.label]
            lf.state = st
            lf.inline = ctx
            ctx.in_loop = self._outer_in_loop or (block.label in self._in_loop_blocks)
            if len(st.stack) != block.entry_depth:
                raise NotInlinedError('body stack depth mismatch')

            if only_raises(self._by_label, block):
                lf.cur.term = lf.arena.alloc(Leave, state=lf.frame_state(block.instrs[0]))
                if self._only_raises_blks is not None:
                    self._only_raises_blks.add(lf.cur)
                continue

            block_live = block.label in self._live_blocks
            left_early = False
            for instr in block.instrs[:-1]:
                if not lift_body_instr(lf, instr, block_live=block_live):
                    left_early = True
                    break
            if left_early:
                continue

            st = lf.state
            ctx = check.not_none(lf.inline)
            self._note_ctx(ctx)
            self._step_terminator(block, block.instrs[-1], st, ctx, block_live)

        for phi_t, want_cls_t in self._typed_body_phis.items():
            if not phi_t.incoming or not all(phi_preserves_type(inc, phi_t, want_cls_t) for inc in phi_t.incoming):
                raise NotInlinedError('body loop stack phi changed type')

        return self._max_loop_co, self._any_mono


def splice_cfg(
        lf: Lifter,
        order: list[DecodedBlock],
        exits: list[Exit],
        *,
        outer_in_loop: bool,
        only_raises_blks: set[Block] | None = None,
) -> tuple[int, bool]:
    """
    Lift a spliced body's CFG in reverse postorder into the caller's graph. Shared tails meet at SSA joins
    instead of duplicating paths, and `while`/`for` loops keep their loop headers with local/stack phis,
    in-place `Release`, `BackEdge`, and `ForIter`.
    """

    return _CfgSplicer(lf, order, exits, outer_in_loop=outer_in_loop, only_raises_blks=only_raises_blks).run()


##


def _check_pure_leaf_op(
        op: _ops.Op,
        local_allocs: set[Value],
        written_slots: set[tuple[Value, int]],
        ext_mut_ops: set[_ops.Op],
        ctor_inst: Value | None,
) -> bool:
    if isinstance(op, BackEdge):
        return False

    if isinstance(op, _ops.AllocInstance):
        cls_a = op.cls
        if cls_a.__weakrefoffset__ != 0 or any('__del__' in base.__dict__ for base in cls_a.__mro__):
            return False
        local_allocs.add(op)
        return True

    if isinstance(op, _ops.CallRecord) and op.pure:
        cls_r = op.type
        if (
            cls_r is None or
            cls_r.__weakrefoffset__ != 0 or
            any('__del__' in base.__dict__ for base in cls_r.__mro__)
        ):
            return False
        local_allocs.add(op)
        return True

    if isinstance(op, PURE_LOCAL_CONTAINER_OPS) and op.state is None:
        local_allocs.add(op)
        return True

    if isinstance(op, _ops.StoreField) and op.slot:
        if op.args[0] in local_allocs:
            if op.args[1] in local_allocs or (op.args[0], op.offset) in written_slots:
                return False
            written_slots.add((op.args[0], op.offset))
            return True
        if op.keeps and op.args[1] not in local_allocs and ctor_inst is None:
            ext_mut_ops.add(op)
            return True
        return False

    if isinstance(op, _ops.ListAppend) and op.args[0] in local_allocs and op.args[1] not in local_allocs:
        return True

    if isinstance(op, (_ops.StoreArrayInt, _ops.StoreArrayDouble, _ops.StructPackInto)):
        if ctor_inst is not None:
            return False
        ext_mut_ops.add(op)
        return True

    if isinstance(op, _ops.StoreMember):
        if op.args[0] not in local_allocs:
            if ctor_inst is not None:
                return False
            ext_mut_ops.add(op)
        return True

    return (
        isinstance(op, PURE_LEAF_ABORT_OPS) or
        (
            isinstance(op, _ops.LoadField) and
            op.landing is None and
            not op.cold_attr and
            not op.keys_version
        ) or
        (isinstance(op, _ops.Length) and op.kind is not None)
    )


def _has_post_mutation_exit(blocks: list[Block], ext_mut_ops: set[_ops.Op]) -> bool:
    """
    Atomic-on-deopt primitive stores validate bounds and range BEFORE writing memory, so aborting to the caller call
    is sound iff each path executes at most one such store and zero deopting ops/leaves can follow it.
    """

    blk_set = set(blocks)
    mutated_in: set[Block] = set()
    changed = True
    while changed:
        changed = False
        for b in blocks:
            mutated = b in mutated_in
            for op in b.ops:
                if mutated:
                    if op in ext_mut_ops or op.state is not None:
                        return True
                elif op in ext_mut_ops:
                    mutated = True
            term = b.term
            if mutated:
                if isinstance(term, (Leave, Raise, ForIter)):
                    return True
                if term is not None:
                    for succ in term.successors():
                        if succ in blk_set and succ not in mutated_in:
                            mutated_in.add(succ)
                            changed = True
    return False


def try_drop_pure_leaf_resumed(
        lf: Lifter,
        resumed_at: Block,
        live_instrs: int,
        eff_ops: int,
        decoded: DecodedCode,
        exits: ta.Sequence[Exit],
        ctx: Inline,
        ctor_inst: Value | None,
        only_raises_blks: set[Block],
) -> None:
    """
    For tiny pure leaf/constructor splices (zero side effects, zero exception handlers, zero call-outs, zero
    loops/speculative cold branches), convert any pure guard/read/arith/fresh-alloc `op.state` and non-speculative
    `only_raises` `Leave.state` from a `CalleeFrame` resume into a direct caller-side abort (`callee=None`,
    preserving `state.drops`). When all references to `resumed_at` are stripped, the caller omits the entire
    `Resumed` block, `CheckBreaker`, `ran_python_at` type-fact barrier, and join-block overhead.
    """

    if (live_instrs > 96 and eff_ops > 64) or ctx.quiet or ctx.counting:
        return
    if any(i.handler is not None for i in decoded.instrs):
        return
    if any(w.held.ran_python or w.held.callouts > 0 for w in exits):
        return

    local_allocs: set[Value] = set()
    if ctor_inst is not None:
        if not isinstance(ctor_inst, _ops.AllocInstance):
            return
        cls_c = ctor_inst.cls
        if cls_c.__weakrefoffset__ != 0 or any('__del__' in base.__dict__ for base in cls_c.__mro__):
            return
        local_allocs.add(ctor_inst)

    written_slots: set[tuple[Value, int]] = set()
    ext_mut_ops: set[_ops.Op] = set()
    to_strip_ops: list[_ops.Op] = []
    to_strip_leaves: list[Leave] = []
    blocks = lf.graph.blocks[resumed_at.number:]

    for b in blocks:
        for op in b.ops:
            if not _check_pure_leaf_op(op, local_allocs, written_slots, ext_mut_ops, ctor_inst):
                return
            st = op.state
            if st is not None and st.callee is not None and st.callee.resumed is resumed_at:
                if any(
                    cf.done or
                    (
                        cf.ctor_inst is not None and
                        (cf.ctor_inst not in local_allocs or cf.ctor_inst not in st.drops)
                    )
                    for cf in st.callee.chain()
                ):
                    return
                to_strip_ops.append(op)

        term = b.term
        if isinstance(term, Raise):
            return
        if isinstance(term, ForIter):
            tst = term.state
            if tst is not None and tst.callee is not None and tst.callee.resumed is resumed_at:
                return
        elif isinstance(term, Leave):
            tst = term.state
            if tst is not None and tst.callee is not None and tst.callee.resumed is resumed_at:
                if b not in only_raises_blks:
                    return
                if any(
                    cf.done or
                    (
                        cf.ctor_inst is not None and
                        (cf.ctor_inst not in local_allocs or cf.ctor_inst not in tst.drops)
                    )
                    for cf in tst.callee.chain()
                ):
                    return
                to_strip_leaves.append(term)

    if ext_mut_ops and _has_post_mutation_exit(blocks, ext_mut_ops):
        return

    ar = lf.arena
    for op in to_strip_ops:
        st = check.not_none(op.state)
        op.state = ar.alloc(FrameState, st.instr, st.stack, st.pending, st.live, st.drops, None)
    for lv in to_strip_leaves:
        st = check.not_none(lv.state)
        lv.state = ar.alloc(FrameState, st.instr, st.stack, st.pending, st.live, st.drops, None)


##


def _collect_virtual_arg_roots(
        st: State,
        nparams: int,
        kwnames: tuple[object, ...],
        explicit_args: tuple[Value, ...] | None,
        bound_self: object,
        bound_self_val: Value | None,
        ctor_inst: Value | None,
        varargs_tuple: Value | None,
) -> set[Value]:
    """Detect PEA-virtualizable arguments before sizing/depth gating."""

    roots: set[Value] = set()
    if ctor_inst is not None:
        roots.add(ctor_inst)
    if bound_self_val is not None and is_virtual_arg(bound_self_val):
        roots.add(bound_self_val)
    if varargs_tuple is not None and is_virtual_arg(varargs_tuple):
        roots.add(varargs_tuple)

    if explicit_args is not None:
        for ea in explicit_args:
            if is_virtual_arg(ea):
                roots.add(ea)
    else:
        has_bound_pre = bound_self_val is not None or bound_self is not NO_BOUND_SELF
        args_end_pre = len(st.stack) - (1 if kwnames else 0)
        n_stack_args_pre = nparams - (1 if has_bound_pre else 0)
        for at in range(max(0, args_end_pre - n_stack_args_pre), args_end_pre):
            sv = st.stack[at].value
            if is_virtual_arg(sv):
                roots.add(sv)

    return roots


def _decode_and_trim_coro(code: types.CodeType, is_await_coro: bool) -> DecodedCode | None:
    try:
        decoded = decode(code, refuse_instrumented=True)
    except UnsupportedError:
        return None

    if not is_await_coro:
        return decoded

    if any(i.opinfo.name == 'YIELD_VALUE' for i in decoded.instrs):
        return None
    by_lbl_c = {b.label: b for b in decoded.blocks}
    entry_c = by_lbl_c[decoded.entry_label]
    if (
        len(entry_c.instrs) != 1 or
        entry_c.instrs[0].opinfo.name != 'RETURN_GENERATOR' or
        len(entry_c.successors) != 1
    ):
        return None

    body_lbl = entry_c.successors[0]
    body_blk = by_lbl_c[body_lbl]
    if not body_blk.instrs or body_blk.instrs[0].opinfo.name != 'POP_TOP' or len(body_blk.instrs) < 2:
        return None
    # Skip `RETURN_GENERATOR` and the initial `POP_TOP` (which only pops `send(None)`'s None).
    trimmed = dc.replace(body_blk, instrs=body_blk.instrs[1:], entry_depth=0)
    return dc.replace(
        decoded,
        entry_label=body_lbl,
        blocks=tuple(trimmed if b.label == body_lbl else b for b in decoded.blocks if b.label != entry_c.label),
    )


def _collect_splice_arg_vals(
        lf: Lifter,
        caller: State,
        nparams: int,
        kwnames: tuple[object, ...],
        explicit_args: tuple[Value, ...] | None,
        bound_self: object,
        bound_self_val: Value | None,
        swap_pair: bool,
        rotate_setitem: bool,
) -> list[Value]:
    arg_vals: list[Value] = []
    has_bound = bound_self_val is not None or bound_self is not NO_BOUND_SELF
    if bound_self_val is not None:
        arg_vals.append(bound_self_val)
    elif bound_self is not NO_BOUND_SELF:
        lf.graph.pins.append(bound_self)
        arg_vals.append(lf.emit_at(lf.arena.alloc(Const, obj=bound_self, type=fixed_type(bound_self))))

    if explicit_args is not None:
        arg_vals.extend(explicit_args)
    else:
        args_end = len(caller.stack) - (1 if kwnames else 0)
        n_stack_args = nparams - (1 if has_bound else 0)
        for at in range(args_end - n_stack_args, args_end):
            entry = caller.stack[at]
            if entry.local is not None and entry.value.rep not in NUMBERS:
                caller.stack[at] = entry = lf.boxed(entry)
            arg_vals.append(entry.value)

        if swap_pair and len(arg_vals) == 2:
            arg_vals[0], arg_vals[1] = arg_vals[1], arg_vals[0]
        elif rotate_setitem and len(arg_vals) == 3:
            arg_vals[0], arg_vals[1], arg_vals[2] = arg_vals[1], arg_vals[2], arg_vals[0]

    return arg_vals


def _emit_splice_guards(
        lf: Lifter,
        instr: DecodedInstr,
        func: types.FunctionType,
        code: types.CodeType,
        version: int,
        func_defaults: tuple[object, ...] | None,
        func_kwdefaults: dict[str, object] | None,
        arg_vals: list[Value],
        ctor_inst: Value | None,
        extra_drop: Value | None,
        guard_self: tuple[Value, type, int] | None,
        guard_is: tuple[Value, object] | None,
        guard_other: tuple[type, int] | None,
        guard_prop: tuple[object, int, int, int, object] | None,
        varargs_tuple: Value | None,
) -> FrameState:
    call_state = lf.frame_state(instr)
    if ctor_inst is not None:
        call_state = dc.replace(call_state, drops=(*call_state.drops, ctor_inst))
    if extra_drop is not None:
        call_state = dc.replace(call_state, drops=(*call_state.drops, extra_drop))
    if guard_self is not None:
        lf.guard_type(guard_self[0], guard_self[1], guard_self[2], call_state)
    if guard_is is not None:
        lf.emit_at(lf.arena.alloc(GuardIs, args=[guard_is[0]], obj=guard_is[1], state=call_state))
        lf.graph.pins.append(guard_is[1])
    if guard_other is not None and len(arg_vals) >= 2 and arg_vals[1].rep is Rep.REF:
        lf.guard_type(arg_vals[1], guard_other[0], guard_other[1], call_state)
    if varargs_tuple is not None and lf.known_type(varargs_tuple) is None:
        lf.guard_type(varargs_tuple, tuple, _rt.type_version(tuple), call_state)

    if guard_prop is not None:
        p_obj, p_ver, fget_off, fget_valid, p_getter = guard_prop
        held = lf.emit_at(lf.arena.alloc(Const, obj=p_obj))
        lf.guard_type(held, type(p_obj), p_ver, call_state)
        fget_val = lf.emit_at(lf.arena.alloc(
            LoadField,
            args=[held],
            offset=fget_off,
            valid_offset=fget_valid,
            state=call_state,
        ))
        lf.emit_at(lf.arena.alloc(
            GuardIs,
            args=[fget_val],
            obj=p_getter,
            state=dc.replace(call_state, drops=(*call_state.drops, fget_val)),
        ))
        lf.emit_at(lf.arena.alloc(Close, args=[fget_val]))
        lf.graph.pins.append(p_obj)

    lf.emit_at(lf.arena.alloc(
        GuardFunction,
        func=func,
        version=version,
        code=code,
        defaults=func_defaults,
        kwdefaults=func_kwdefaults,
        state=call_state,
        # (a session with no hook: compiled functions are given this runtime's vectorcall)
        own=_rt.entry_mode() == 'vectorcall',
    ))
    if func_defaults is not None:
        lf.graph.pins.append(func_defaults)  # (compared by address: it must not be another's)
    if func_kwdefaults is not None:
        lf.graph.pins.append(func_kwdefaults)
    return call_state


def _build_splice_params_and_ctx(
        lf: Lifter,
        instr: DecodedInstr,
        func: types.FunctionType,
        code: types.CodeType,
        depth: int,
        window: int,
        outer_inline: Inline | None,
        start: Block,
        call_state: FrameState,
        arg_vals: list[Value],
        bound: BoundParams,
        has_varargs: bool,
        has_varkw: bool,
        varargs_tuple: Value | None,
        ctor_inst: Value | None,
        discard_result: bool,
        is_await_coro: bool,
) -> tuple[list[Local], Inline, int, int]:
    func_kwdefaults = func.__kwdefaults__
    params: list[Local] = [UNBOUND] * (bound.argcount + bound.kwonly)
    for i in range(min(bound.npos, bound.argcount)):
        params[i] = arg_vals[i]
    for slot, j_kw in bound.kw_slots:
        params[slot] = arg_vals[bound.npos + j_kw]

    for i, default in bound.pos_defaults:
        params[i] = lf.emit_at(lf.arena.alloc(Const, obj=default, type=fixed_type(default)))
        lf.graph.pins.append(default)

    if bound.kw_defaults:
        kw_dict = check.not_none(func_kwdefaults)
        for i, pname, kw_val in bound.kw_defaults:
            lf.emit_at(lf.arena.alloc(
                GuardGlobal,
                global_name=pname,
                obj=kw_val,
                globals=kw_dict,
                builtins=kw_dict,
                own=False,
                state=call_state,
            ))
            params[i] = lf.emit_at(lf.arena.alloc(Const, obj=kw_val, type=fixed_type(kw_val)))
            lf.graph.pins.append(kw_val)

    va_from_list = varargs_tuple is not None and lf.known_type(varargs_tuple) is list
    va_slot = -1
    if has_varargs:
        if varargs_tuple is not None:
            va_slot = len(params)
            params.append(varargs_tuple)
        else:
            extra = arg_vals[bound.argcount:bound.npos]
            # Never nest a VirtualTuple/VirtualEmptyDict inside another VirtualTuple.
            clean_extra = [
                lf.boxed(Entry(v, owned=False)).value
                if isinstance(v, (VirtualTuple, VirtualEmptyDict)) else v
                for v in extra
            ]
            params.append(lf.emit_at(lf.arena.alloc(VirtualTuple, args=clean_extra)))

    varkw_slot = -1
    if has_varkw:
        varkw_slot = len(params)
        if not bound.varkw_pairs:
            params.append(lf.emit_at(lf.arena.alloc(VirtualEmptyDict)))
        else:
            params.append(UNBOUND)  # populated inside spliced entry block with owned `BuildDict`

    total_params = len(params)
    if outer_inline is None:
        ctx = Inline(call_state, total_params, depth, func, window=window, ctor_inst=ctor_inst)
        # (the engine's say of this site - docs/81: its ways out are not counted any more)
        ctx.quiet = instr.offset in lf.spliced.quiet
        ctx.counting = lf.is_counted_splice(instr.offset)
        if is_await_coro:
            # Direct-await coroutine splices never push a CPython CalleeFrame (a CO_COROUTINE frame cannot be
            # resumed on the normal eval stack without returning an un-awaited coroutine object): any guard
            # failure/exception must leave cleanly at `call_state` (before GET_AWAITABLE/SEND) with zero side
            # effects so CPython creates and awaits the real coroutine object (preserving PEP 479 too).
            ctx.resumed = None
        else:
            resumed = lf.graph.new_block('resumed')
            first = lf.graph.new_block('spliced')
            for made in (resumed, first):
                made.preds = [start]
                made.loop = start.loop

            start.term = lf.arena.alloc(
                Branch,
                cond=lf.emit_at(lf.arena.alloc(ConstBool, value=True)),
                then=first,
                orelse=resumed,
            )
            lf.cur = first
            ctx.resumed = resumed
            if va_from_list and varargs_tuple is not None:
                va_tup = lf.emit_at(lf.arena.alloc(
                    ListToTuple, args=[varargs_tuple], state=call_state,
                ))
                params[va_slot] = va_tup
                ctx.owned_locals.add(va_slot)
    else:
        parent_cal = check.not_none(call_state.callee)
        parent_frame = dc.replace(
            parent_cal,
            stack=parent_cal.stack[:len(parent_cal.stack) - window],
            next_offset=lf.after(instr).resume_offset,
            push_null=instr.opinfo.name == 'LOAD_ATTR' and bool(instr.oparg & 1),
            discard_result=discard_result,
        )
        ctx = Inline(
            dc.replace(call_state, callee=None),
            total_params,
            depth,
            func,
            in_loop=outer_inline.in_loop,
            resumed=outer_inline.resumed,
            done=parent_frame.done,
            window=window,
            quiet=outer_inline.quiet,
            counting=outer_inline.counting,
            parent_frame=parent_frame,
            ctor_inst=ctor_inst,
        )

    if bound.varkw_pairs and varkw_slot >= 0:
        vk_args: list[Value] = []
        vk_owned: list[bool] = []
        for k_name, j_kw in bound.varkw_pairs:
            k_const = lf.emit_at(lf.arena.alloc(Const, obj=k_name, type=str))
            v_entry = lf.boxed(Entry(arg_vals[bound.npos + j_kw], owned=False))
            vk_args.append(k_const)
            vk_args.append(v_entry.value)
            vk_owned.append(False)
            vk_owned.append(v_entry.owned)
        bd_kw = lf.emit_at(lf.arena.alloc(BuildDict, args=vk_args, owned=tuple(vk_owned)))
        params[varkw_slot] = bd_kw
        ctx.owned_locals.add(varkw_slot)
        lf.fresh_varkw_dicts.add(bd_kw)

    return params, ctx, va_slot, varkw_slot


def _check_forbid_not_implemented(
        lf: Lifter,
        instr: DecodedInstr,
        exits: list[Exit],
        blocks_mark: int,
) -> None:
    if any(w.held.ran_python for w in exits) or any(
        isinstance(b.term, Leave) and
        b.term.state is not None and
        b.term.state.callee is not None and
        b.term.state.callee.done
        for b in lf.graph.blocks[blocks_mark:]
    ):
        raise NotInlinedError('dunder binop ran python / done leave')

    require_bool = instr.opinfo.name == 'COMPARE_OP' and bool(instr.oparg & 16)
    for way in exits:
        val = way.result.value
        if val.rep is Rep.BOOL:
            continue
        if require_bool:
            if isinstance(val, Const) and type(val.obj) is bool:
                continue
            vtype_b = val.type
            if vtype_b is None:
                tf_b = way.state.types.get(val)
                if tf_b is not None:
                    vtype_b = tf_b.cls
            if vtype_b is not bool:
                raise NotInlinedError('dunder compare may return non-bool')
            continue
        if val.rep in (Rep.INT, Rep.FLOAT):
            continue
        if isinstance(val, Const) and val.obj is not NotImplemented:
            continue
        vtype = val.type
        if vtype is None:
            tf = way.state.types.get(val)
            if tf is not None:
                vtype = tf.cls
        if vtype is None or vtype is type(NotImplemented):
            raise NotInlinedError('dunder binop may return NotImplemented')


def _enforce_nonneg_int_exits(
        lf: Lifter,
        exits: list[Exit],
        blocks_mark: int,
        call_state: FrameState,
) -> None:
    has_side_effect = (
        any(w.held.ran_python or w.held.done for w in exits) or
        any(
            isinstance(b.term, Leave) and
            b.term.state is not None and
            b.term.state.callee is not None and
            b.term.state.callee.done
            for b in lf.graph.blocks[blocks_mark:]
        )
    )
    saved_cur = lf.cur
    try:
        for wi, way in enumerate(exits):
            val = way.result.value
            if isinstance(val, Length):
                continue
            if isinstance(val, ConstInt):
                if val.value < 0:
                    raise NotInlinedError('dunder __len__ returns negative int')
                continue
            if isinstance(val, Const):
                if type(val.obj) is int and 0 <= val.obj < (1 << 59) and not way.result.owned:
                    lf.cur = way.block
                    ci = lf.emit_at(lf.arena.alloc(ConstInt, value=val.obj))
                    exits[wi] = Exit(way.block, way.state, way.held, Entry(ci))
                    continue
                raise NotInlinedError('dunder __len__ returns invalid const')
            if has_side_effect:
                raise NotInlinedError('side-effecting __len__ needs nonneg check')
            way_leftovers = tuple(
                v
                for v in (
                    *way.held.deferred,
                    *(way.state.locals[i] for i in sorted(way.held.owned_locals)),
                )
                if isinstance(v, Value) and v.rep is Rep.REF
            )
            lf.cur = way.block
            if val.rep is Rep.REF:
                pre_drops = (
                    *call_state.drops,
                    *way_leftovers,
                    *((val,) if way.result.owned else ()),
                )
                unboxed = lf.emit_at(lf.arena.alloc(
                    UnboxInt,
                    args=[val],
                    state=dc.replace(call_state, drops=pre_drops),
                ))
                if way.result.owned:
                    lf.emit_at(lf.arena.alloc(Close, args=[val]))
                int_val: Value = unboxed
            elif val.rep is Rep.INT:
                int_val = val
            else:
                raise NotInlinedError('dunder __len__ returns non-int')

            zero = lf.emit_at(lf.arena.alloc(ConstInt, value=0))
            is_neg = lf.emit_at(lf.arena.alloc(IntCompare, cond='lt', args=[int_val, zero]))
            bail_blk = lf.graph.new_block('len_neg')
            ok_blk = lf.graph.new_block('len_ok')
            bail_blk.preds = [way.block]
            ok_blk.preds = [way.block]
            bail_blk.loop = ok_blk.loop = way.block.loop
            bail_blk.term = lf.arena.alloc(
                Leave,
                state=dc.replace(call_state, drops=(*call_state.drops, *way_leftovers)),
            )
            way.block.term = lf.arena.alloc(Branch, cond=is_neg, then=bail_blk, orelse=ok_blk)
            exits[wi] = Exit(ok_blk, way.state, way.held, Entry(int_val))
    finally:
        lf.cur = saved_cur


def _check_unprofiled_callee(
        lf: Lifter,
        body_cur: Block,
        body_ops_mark: int,
        body_blocks_mark: int,
) -> None:
    """
    Callee has not profiled yet: if lifting with `EmptyProfile` left any speculative Leave trap, unspecialized loop,
    or generic op that a profile could specialize, abort the splice and hold back so the real call stays alive to
    profile and optimize the callee (which then wakes this caller).
    """

    spliced_blocks = lf.graph.blocks[body_blocks_mark:]
    if any(
        (
            isinstance(term, Leave) and
            term.state is not None and
            term.state.callee is not None and
            term.state.callee.instr.opinfo.name in SPECULATED
        ) or
        (isinstance(term, ForIter) and not term.kind)
        for term in (b.term for b in itertools.chain((body_cur,), spliced_blocks))
    ) or any(
        (isinstance(op, (Leaf, Generic)) and op.instr.opinfo.name in SPECULATED) or
        isinstance(op, (Compare, PolyEq)) or
        (type(op) is Call and not op.vectorcall)
        for op in itertools.chain(
            body_cur.ops[body_ops_mark:],
            *(b.ops for b in spliced_blocks),
        )
    ):
        raise NotInlinedError('unprofiled callee needs profile')


def _check_splice_budget(
        lf: Lifter,
        budget: SpliceBudget,
        outer_inline: Inline | None,
        exits: list[Exit],
        blocks_mark: int,
        live_instrs: int,
        has_virtual_arg: bool,
        virtual_arg_roots: set[Value],
        has_varargs: bool,
        has_varkw: bool,
        is_await_coro: bool,
        cfg_loop_callouts: int,
        cfg_mono: bool,
) -> tuple[int, int]:
    spliced_all_ops = [op for b in lf.graph.blocks[blocks_mark:] for op in b.ops]
    lifted_ops = len(spliced_all_ops)
    eff_ops = sum(1 for op in spliced_all_ops if not isinstance(op, BOOKKEEPING_INLINE_OPS))

    virt_aliases: set[Value] = set()
    pea_eff_ops = eff_ops
    if has_virtual_arg:
        virt_aliases = set(virtual_arg_roots)
        for op in spliced_all_ops:
            if isinstance(op, _ops.Dup) and op.args[0] in virt_aliases:
                virt_aliases.add(op)

        pea_eff_ops = sum(
            1
            for op in spliced_all_ops
            if (
                not isinstance(op, BOOKKEEPING_INLINE_OPS) and
                not (
                    isinstance(op, PEA_ELIDABLE_OPS) and
                    (
                        (isinstance(op, _ops.Contains) and len(op.args) >= 2 and op.args[1] in virt_aliases) or
                        (not isinstance(op, _ops.Contains) and bool(op.args) and op.args[0] in virt_aliases)
                    )
                )
            )
        )

    soft_lifted_cap = MAX_INLINE_LIFTED_OPS_VIRTUAL if has_virtual_arg else MAX_INLINE_LIFTED_OPS
    soft_ops_val = pea_eff_ops if has_virtual_arg else lifted_ops
    if live_instrs > MAX_INLINE_SOFT_INSTRS and soft_ops_val > soft_lifted_cap:
        raise NotInlinedError('body too large after folding')

    if outer_inline is not None:
        _, _, max_cond, max_loop, _ = lf.inlining_limits()
        if cfg_loop_callouts > max_loop:
            raise NotInlinedError('nested loop call-outs')
        if max(w.held.callouts for w in exits) > max_cond:
            raise NotInlinedError('nested too many call-outs')
        return lifted_ops, eff_ops

    op_budget = MAX_TOTAL_SPLICED_OPS_LOOP if lf.cur.loop else MAX_TOTAL_SPLICED_OPS_STRAIGHT
    if has_virtual_arg and pea_eff_ops <= VIRTUAL_ARG_BUDGET_MAX_EFF_OPS:
        op_budget += (
            VIRTUAL_ARG_BUDGET_BONUS_LOOP
            if lf.cur.loop else
            VIRTUAL_ARG_BUDGET_BONUS_STRAIGHT
        )

    if (
        budget.ops >= op_budget and
        live_instrs > TINY_INLINE_INSTRS and
        lifted_ops > TINY_INLINE_LIFTED_OPS and
        eff_ops > TINY_INLINE_EFF_OPS
    ):
        raise NotInlinedError('caller splice budget exceeded')

    max_uncond, max_mono, max_cond, max_loop, max_varargs = lf.inlining_limits()
    if is_await_coro and any(w.held.ran_python or w.held.done or w.held.callouts > 0 for w in exits):
        raise NotInlinedError('await coro not pure')
    if lf.observed and any(w.held.ran_python for w in exits):
        raise NotInlinedError('observed')
    if cfg_loop_callouts > max_loop:
        raise NotInlinedError('loop call-outs')

    max_co = max(w.held.callouts for w in exits)
    if max_co > 0:
        any_mono = cfg_mono or any(w.held.monomorphized for w in exits)
        varargs_wrapper = (has_varargs or has_varkw) and lifted_ops <= max_varargs
        if all(w.held.callouts > 0 for w in exits):
            has_unspec_call = any(type(op) is Call and not op.vectorcall for op in spliced_all_ops)
            mono_ok = any_mono and not has_unspec_call
            fl_calls = [op for op in spliced_all_ops if isinstance(op, (CallKnown, CallBound))]
            fl_wrapper = (
                max_co == 1 and
                lifted_ops <= 20 and
                not has_unspec_call and
                bool(fl_calls) and
                all(lf.is_state_frameless(op.state_addr) for op in fl_calls)
            )
            callee_has_loop = any(isinstance(op, BackEdge) for op in spliced_all_ops)
            pea_non_escaping_wrapper = (
                has_virtual_arg and
                not callee_has_loop and
                max_co == 1 and
                pea_eff_ops <= VIRTUAL_ARG_CALLOUT_MAX_EFF_OPS and
                not has_unspec_call and
                not any(
                    isinstance(op, ESCAPING_CALLOUT_OPS) and
                    any(a in virt_aliases for a in op.args)
                    for op in spliced_all_ops
                )
            )
            limit = max(
                max_uncond,
                max_mono if mono_ok else 0,
                1 if (varargs_wrapper or fl_wrapper or pea_non_escaping_wrapper) else 0,
            )
            if max_co > limit:
                raise NotInlinedError('unconditional call-outs')
        elif max_co > max_cond:
            raise NotInlinedError('too many call-outs')

    return lifted_ops, eff_ops


def _emit_splice_exits(
        lf: Lifter,
        instr: DecodedInstr,
        caller: State,
        exits: list[Exit],
        window: int,
        outer_inline: Inline | None,
        discard_result: bool,
        ctor_inst: Value | None,
        is_await_coro: bool,
        await_end: DecodedInstr | None,
        extra_drop: Value | None,
) -> tuple[list[tuple[Block, State]], list[list[Value]]]:
    """Each way out of the body, back in the caller: the call's operands gone, its result in their place."""

    ends: list[tuple[Block, State]] = []
    added_deferred: list[list[Value]] = []
    for way in exits:
        after = caller.copy()
        after.ints.update(way.state.ints)
        after.floats.update(way.state.floats)
        if way.held.ran_python:
            after.clear_types()
            after.types.update(way.state.types)
        else:
            after.types.update(way.state.types)
            after.poly_types.update(way.state.poly_types)

        lf.cur, lf.state = way.block, after
        operands = after.stack[len(after.stack) - window:]
        del after.stack[len(after.stack) - window:]
        if discard_result:
            extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []
        elif ctor_inst is not None:
            after.stack.append(Entry(ctor_inst, owned=True))
            extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []
        elif is_await_coro:
            after.stack.append(Entry(lf.emit_at(lf.arena.alloc(Const, obj=None, type=type(None))), owned=False))
            after.stack.append(Entry(lf.emit_at(lf.arena.alloc(Null)), owned=False))
            after.stack.append(way.result)
            extra_ret = []
        else:
            after.stack.append(way.result)
            extra_ret = []

        leftovers = [
            *way.held.deferred,
            *(ta.cast(Value, way.state.locals[i]) for i in sorted(way.held.owned_locals)),
            *extra_ret,
            *([extra_drop] if extra_drop is not None else []),
        ]
        owned_ops = [*(e.value for e in operands if e.owned and e.value.rep is Rep.REF), *leftovers]
        if outer_inline is not None:
            mark_def = len(outer_inline.deferred)
            lf.release_at(instr, owned_ops)
            added_deferred.append(outer_inline.deferred[mark_def:])
            del outer_inline.deferred[mark_def:]
        else:
            lf.release_at(instr, owned_ops, then=await_end if is_await_coro else None)

        ends.append((lf.cur, lf.state))

    return ends, added_deferred


def _emit_resumed_exit(
        lf: Lifter,
        instr: DecodedInstr,
        caller: State,
        resumed_at: Block,
        exits: list[Exit],
        ends: list[tuple[Block, State]],
        window: int,
        discard_result: bool,
        ctor_inst: Value | None,
        is_await_coro: bool,
        await_end: DecodedInstr | None,
) -> None:
    """Emit the interpreter-resumed exit path and align its result representation with the body exits."""

    after = caller.copy()
    lf.cur, lf.state = resumed_at, after
    operands = after.stack[len(after.stack) - window:]
    del after.stack[len(after.stack) - window:]
    after.clear_types()
    res_obs = lf.observed and not discard_result
    result = lf.emit_at(lf.arena.alloc(Resumed, depth=len(after.stack), observed=res_obs))
    if is_await_coro:
        after.stack.append(Entry(lf.emit_at(lf.arena.alloc(Const, obj=None, type=type(None))), owned=False))
        after.stack.append(Entry(lf.emit_at(lf.arena.alloc(Null)), owned=False))
        after.stack.append(Entry(result, owned=True))
    elif not discard_result:
        after.stack.append(Entry(result, owned=True))

    res_drops = [result] if discard_result else []
    then = check.not_none(await_end) if is_await_coro else lf.after(instr)
    lf.release_at(
        instr,
        [*res_drops, *(e.value for e in operands if e.owned and e.value.rep is Rep.REF)],
        then=then,
    )
    if instr.opinfo.name in ('CALL', 'CALL_KW', 'CALL_FUNCTION_EX', 'BINARY_OP'):
        lf.emit_at(lf.arena.alloc(CheckBreaker, instr=instr, state=lf.frame_state(then)))
    lf.ran_python_at(then)

    if not discard_result:
        reps = {Rep.REF} if ctor_inst is not None else {way.result.value.rep for way in exits}
        rep = next(iter(reps)) if len(reps) == 1 else Rep.REF
        if rep is not Rep.REF:
            st = lf.state
            top = st.stack[-1]
            state = lf.frame_state(then)
            number: Value
            if rep is Rep.INT:
                number = lf.int_of(top, state)
            elif rep is Rep.FLOAT:
                number = lf.float_of(top, float, state)
            else:
                number = lf.emit_at(lf.arena.alloc(BoolOf, args=[top.value], state=state))

            st.stack[-1] = Entry(number)
            lf.release_number(top)
        elif ends and not is_await_coro and lf.speculates and not lf.observed:
            exit_tfs: list[TypeFact | None] = []
            for _, end_st in ends:
                ev = end_st.stack[-1].value
                tf = end_st.types.get(ev)
                if (
                    tf is None and
                    ev.type is not None and
                    ev.type in IMMUTABLE_TYPES and
                    ev.type is not type(None)
                ):
                    iv = _rt.type_version(ev.type)
                    if iv:
                        tf = TypeFact(ev.type, iv)
                exit_tfs.append(tf)

            head_tf = exit_tfs[0]
            if (
                head_tf is not None and
                head_tf.version and
                head_tf.cls is not type(None) and
                all(t == head_tf for t in exit_tfs)
            ):
                lf.guard_type(result, head_tf.cls, head_tf.version, lf.frame_state(then))

    ends.append((lf.cur, lf.state))


def _join_splice_ends(
        lf: Lifter,
        start: Block,
        outer_inline: Inline | None,
        exits: list[Exit],
        ends: list[tuple[Block, State]],
        added_deferred: list[list[Value]],
        cfg_loop_callouts: int,
        cfg_mono: bool,
) -> None:
    if len(ends) == 1:
        lf.cur, lf.state = ends[0]
        if outer_inline is not None:
            outer_inline.deferred.extend(added_deferred[0])
            outer_inline.done = outer_inline.done or exits[0].held.done
            outer_inline.ran_python = outer_inline.ran_python or exits[0].held.ran_python
            outer_inline.callouts += exits[0].held.callouts
            outer_inline.loop_callouts += max(
                cfg_loop_callouts, exits[0].held.callouts if outer_inline.in_loop else 0,
            )
            outer_inline.monomorphized = outer_inline.monomorphized or cfg_mono or exits[0].held.monomorphized
        return

    lf.cur = lf.graph.new_block('after call')
    lf.cur.loop = start.loop
    if outer_inline is not None:
        merge_deferred_phis(lf, lf.cur, ends, added_deferred, outer_inline)
        outer_inline.done = outer_inline.done or any(w.held.done for w in exits)
        outer_inline.ran_python = outer_inline.ran_python or any(w.held.ran_python for w in exits)
        max_exit_co = max(w.held.callouts for w in exits)
        outer_inline.callouts += max_exit_co
        outer_inline.loop_callouts += max(
            cfg_loop_callouts, max_exit_co if outer_inline.in_loop else 0,
        )
        outer_inline.monomorphized = (
            outer_inline.monomorphized or cfg_mono or any(w.held.monomorphized for w in exits)
        )

    lf.state = lf.meet(lf.cur, ends)


@dc.dataclass(slots=True)
class _SplicePlan:
    code: types.CodeType
    depth: int
    version: int
    await_end: DecodedInstr | None
    is_await_coro: bool
    virtual_arg_roots: set[Value]
    has_varargs: bool
    has_varkw: bool
    bound: BoundParams
    decoded: DecodedCode
    order: list[DecodedBlock]
    live_instrs: int


def _prepare_splice_plan(
        lf: Lifter,
        instr: DecodedInstr,
        func: types.FunctionType,
        nparams: int,
        kwnames: tuple[object, ...],
        explicit_args: tuple[Value, ...] | None,
        bound_self: object,
        bound_self_val: Value | None,
        ctor_inst: Value | None,
        discard_result: bool,
        varargs_tuple: Value | None,
) -> _SplicePlan | None:
    st = lf.state
    code = func.__code__
    depth = lf.inline.depth + 1 if lf.inline is not None else 1
    version = _rt.code_version(code)
    await_end: DecodedInstr | None = (
        lf.await_end
        if lf.inline is None and instr.opinfo.name in ('CALL', 'CALL_KW') else
        None
    )
    is_await_coro = False
    if depth > MAX_INLINE_DEPTH_VIRTUAL or not version:
        return None

    virtual_arg_roots = _collect_virtual_arg_roots(
        st, nparams, kwnames, explicit_args, bound_self, bound_self_val, ctor_inst, varargs_tuple,
    )
    has_virtual_arg = bool(virtual_arg_roots)
    if depth > MAX_INLINE_DEPTH and not has_virtual_arg:
        return None

    if not is_plain_code(code):
        if await_end is not None and is_plain_coro(code) and ctor_inst is None and not discard_result:
            is_await_coro = True
        else:
            return None

    has_varargs = bool(code.co_flags & CO_VARARGS)
    has_varkw = bool(code.co_flags & CO_VARKEYWORDS)
    bound = bind_call_params(
        code, func.__defaults__, func.__kwdefaults__, nparams, kwnames,
        allow_varargs=has_varargs, allow_varkw=has_varkw,
    )
    if bound is None:
        return None
    if varargs_tuple is not None:
        if not has_varargs or has_varkw or kwnames or bound.npos != bound.argcount:
            return None
        vt_known = lf.known_type(varargs_tuple)
        if (
            vt_known not in (tuple, list, None) or
            (vt_known is list and lf.inline is not None) or
            (vt_known is None and not _rt.type_version(tuple))
        ):
            return None
    if bound.varkw_pairs and is_await_coro:
        return None

    decoded = _decode_and_trim_coro(code, is_await_coro)
    if decoded is None:
        return None
    if ctor_inst is not None and not returns_only_none(decoded, code):
        return None

    if bound.kwonly or has_varargs or has_varkw:
        max_instrs = MAX_INLINE_INSTRS_WRAPPER
    elif has_virtual_arg:
        max_instrs = MAX_INLINE_INSTRS_VIRTUAL
    else:
        max_instrs = MAX_INLINE_INSTRS

    order = body_of(decoded, handlers=True, max_instrs=max_instrs)
    if order is None:
        return None
    if (
        lf.inline is None and
        not lf.cur.loop and
        any(b.instrs[-1].opinfo.control == 'for_iter' for b in order) and
        any(i.opinfo.name == 'BINARY_SLICE' for b in order for i in b.instrs)
    ):
        return None

    by_lbl_ord = {b.label: b for b in decoded.blocks}
    live_instrs = sum(len(b.instrs) for b in order if not only_raises(by_lbl_ord, b))
    if depth > MAX_INLINE_DEPTH and live_instrs > VIRTUAL_ARG_EXTRA_DEPTH_INSTRS:
        return None

    return _SplicePlan(
        code=code,
        depth=depth,
        version=version,
        await_end=await_end,
        is_await_coro=is_await_coro,
        virtual_arg_roots=virtual_arg_roots,
        has_varargs=has_varargs,
        has_varkw=has_varkw,
        bound=bound,
        decoded=decoded,
        order=order,
        live_instrs=live_instrs,
    )


def splice_function(
        lf: Lifter,
        budget: SpliceBudget,
        instr: DecodedInstr,
        func: types.FunctionType,
        nparams: int,
        window: int,
        *,
        kwnames: tuple[object, ...] = (),
        explicit_args: tuple[Value, ...] | None = None,
        bound_self: object = NO_BOUND_SELF,
        bound_self_val: Value | None = None,
        ctor_inst: Value | None = None,
        extra_drop: Value | None = None,
        swap_pair: bool = False,
        rotate_setitem: bool = False,
        discard_result: bool = False,
        guard_self: tuple[Value, type, int] | None = None,
        guard_other: tuple[type, int] | None = None,
        guard_prop: tuple[object, int, int, int, object] | None = None,
        guard_is: tuple[Value, object] | None = None,
        forbid_not_implemented: bool = False,
        require_nonneg_int: bool = False,
        varargs_tuple: Value | None = None,
) -> bool:
    """
    The body of `func` in place of `instr`, which takes the top `window` entries of the stack - the last
    `nparams` of them (before `kwnames` for `CALL_KW`, or `explicit_args` for `CALL_FUNCTION_EX`) the function's
    arguments - and leaves the function's result. Supports positional, keyword, default, kwonly, `*args`, and
    empty `**kwargs` binding with virtual `*args`/`**kwargs` elision.
    """

    plan = _prepare_splice_plan(
        lf, instr, func, nparams, kwnames, explicit_args,
        bound_self, bound_self_val, ctor_inst, discard_result, varargs_tuple,
    )
    if plan is None:
        return False

    code = plan.code
    snap = save_lifter_state(lf)
    outer_inline = snap.inline
    start = snap.start
    caller = lf.state.copy()
    lf.state = caller
    exits: list[Exit] = []
    callee_kept: ta.Sequence[object] = ()
    cfg_loop_callouts = 0
    cfg_mono = False
    unprofiled_callee = False
    try:
        arg_vals = _collect_splice_arg_vals(
            lf, caller, nparams, kwnames, explicit_args, bound_self, bound_self_val, swap_pair, rotate_setitem,
        )
        call_state = _emit_splice_guards(
            lf, instr, func, code, plan.version, func.__defaults__, func.__kwdefaults__, arg_vals,
            ctor_inst, extra_drop, guard_self, guard_is, guard_other, guard_prop, varargs_tuple,
        )
        params, ctx, va_slot, varkw_slot = _build_splice_params_and_ctx(
            lf, instr, func, code, plan.depth, window, outer_inline, start, call_state, arg_vals,
            plan.bound, plan.has_varargs, plan.has_varkw, varargs_tuple, ctor_inst, discard_result, plan.is_await_coro,
        )

        inner = State(
            [],
            params + [UNBOUND] * (code.co_nlocals - len(params)),
            dict(caller.ints),
            dict(caller.floats),
            dict(caller.types),
        )
        if (
            plan.bound.varkw_pairs and
            varkw_slot >= 0 and
            isinstance(vk_v := params[varkw_slot], Value) and
            (dver := _rt.type_version(dict))
        ):
            inner.types[vk_v] = TypeFact(dict, dver)
        if va_slot >= 0 and isinstance(va_v := params[va_slot], Value) and (tver := _rt.type_version(tuple)):
            inner.types[va_v] = TypeFact(tuple, tver)

        profile = lf.profiles(code) if lf.profiles is not None else None
        unprofiled_callee = profile is None and lf.profiles is not None
        if profile is None:
            callee_calls = NO_CALL_PLANS
        else:
            callee_calls, callee_kept = get_callee_plans(lf, code, profile, plan.decoded)

        install_callee_env(lf, inner, code, ctx, plan.decoded, profile, callee_calls)
        body_cur = lf.cur
        body_ops_mark = len(body_cur.ops)
        body_blocks_mark = len(lf.graph.blocks)
        only_raises_blks: set[Block] = set()
        cfg_loop_callouts, cfg_mono = splice_cfg(
            lf, plan.order, exits, outer_in_loop=ctx.in_loop, only_raises_blks=only_raises_blks,
        )
        if not exits:
            raise NotInlinedError('no way through it returns')

        if forbid_not_implemented:
            _check_forbid_not_implemented(lf, instr, exits, snap.blocks_mark)
        if require_nonneg_int:
            _enforce_nonneg_int_exits(lf, exits, snap.blocks_mark, call_state)
        if unprofiled_callee:
            _check_unprofiled_callee(lf, body_cur, body_ops_mark, body_blocks_mark)

        lifted_ops, eff_ops = _check_splice_budget(
            lf, budget, outer_inline, exits, snap.blocks_mark, plan.live_instrs, bool(plan.virtual_arg_roots),
            plan.virtual_arg_roots, plan.has_varargs, plan.has_varkw, plan.is_await_coro, cfg_loop_callouts, cfg_mono,
        )
    except (NotInlinedError, HirUnsupportedError):
        if unprofiled_callee:
            lf.graph.held_back += 1  # (the callee has not run compiled yet: a later compile may splice it)
        rollback_lifter(lf, snap)
        return False

    if outer_inline is None:
        budget.ops += lifted_ops
    restore_lifter_outer(lf, snap)
    lf.graph.pins += [func, code, *callee_kept]

    resumed_at: Block | None = ctx.resumed if outer_inline is None else None
    if resumed_at is not None:
        try_drop_pure_leaf_resumed(
            lf, resumed_at, plan.live_instrs, eff_ops, plan.decoded, exits, ctx, ctor_inst, only_raises_blks,
        )
    if resumed_at is not None and not resumes_at(lf, resumed_at):
        start.term = lf.arena.alloc(Jump, target=check.not_none(start.term).successors()[0])
        resumed_at = None
    if resumed_at is not None:
        lf.graph.spliced.add(instr.offset)

    ends, added_deferred = _emit_splice_exits(
        lf, instr, caller, exits, window, outer_inline, discard_result,
        ctor_inst, plan.is_await_coro, plan.await_end, extra_drop,
    )
    if resumed_at is not None:
        _emit_resumed_exit(
            lf, instr, caller, resumed_at, exits, ends, window,
            discard_result, ctor_inst, plan.is_await_coro, plan.await_end,
        )

    _join_splice_ends(lf, start, outer_inline, exits, ends, added_deferred, cfg_loop_callouts, cfg_mono)
    if plan.is_await_coro:
        lf.await_done = True
    return True
