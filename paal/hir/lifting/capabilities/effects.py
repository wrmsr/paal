"""
Layer-3 lifting capability: `FrameEffects` interface and `StandardFrameEffects` implementation.

Coordinates call-out barriers, `ran_python` / `GuardNoFrameObject` emission, `forget` / `forget_locals`,
generic interpreter fallback (`Generic`), and reference releases (`release`, `pop_top`).
"""
import abc
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....utils.abstract import Abstract
from ...ir.graphs import Block
from ...ir.ops import BoxBool
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import Generic
from ...ir.ops import GuardNoFrameObject
from ...ir.ops import LoadStack
from ...ir.ops import Null
from ...ir.ops import Release
from ...ir.reps import Rep
from ...ir.values import Value
from ..errors import HirUnsupportedError
from ..tracking import NO_FINALIZER
from ..tracking import Entry
from ..tracking import NotInlinedError
from ..tracking import State
from ..tracking import is_pending
from ..tracking import type_in
from .cfgstate import CfgState
from .constants import _LOCAL_WRITERS
from .framemodel import FrameStateModel
from .graphemit import GraphEmitter
from .inliningstate import InliningState
from .policy import CompilePolicy
from .scopes import LiftScopeStack


##


class FrameEffects(Abstract):
    """Side-effect barriers: call-outs, frame guards, generic fallback, reference releases, and stack pops."""

    @abc.abstractmethod
    def call_out(self, *, quiet: bool = False, skip_top: int = 0, keep_locals: bool = False) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def ran_python(self, then: DecodedInstr, *, defer_frame_guard: bool = False) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def ran_python_at(
            self,
            then: DecodedInstr,
            *,
            block: Block | None = None,
            state: State | None = None,
            defer_frame_guard: bool = False,
    ) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def guard_frame(self, then: DecodedInstr, *, block: Block | None = None, state: State | None = None) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def flush_frame_guard(self, instr: DecodedInstr) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def guard_cached_locals(self, instr: DecodedInstr, *indices: int) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def forget_locals(self, st: State) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def forget(
            self,
            *,
            block: Block | None = None,
            state: State | None = None,
            keep_stack: bool = False,
    ) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def generic(self, instr: DecodedInstr, *, then: DecodedInstr | None = None) -> Generic:
        raise NotImplementedError

    @abc.abstractmethod
    def release(
            self,
            instr: DecodedInstr,
            held: ta.Sequence[Value | None],
            *,
            then: DecodedInstr | None = None,
    ) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def pop_top(self, instr: DecodedInstr) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def mark_no_frameless_attr(self, offset: int) -> None:
        raise NotImplementedError


class StandardFrameEffects(FrameEffects):
    """Concrete Layer-3 `FrameEffects` depending strictly downward on Layers 0-2 capabilities."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            cfg: CfgState,
            inlining_state: InliningState,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._cfg = cfg
        self._inlining_state = inlining_state

    def call_out(self, *, quiet: bool = False, skip_top: int = 0, keep_locals: bool = False) -> None:
        if not quiet:
            self._frames.state.clear_types()

        ctx = self._scopes.inline
        if ctx is not None:
            ctx.callouts += 1
            if ctx.in_loop:
                ctx.loop_callouts += 1
            self._frames.materialize_stack(skip_top=skip_top)
            return

        if not keep_locals:
            self._frames.materialize_locals()
        self._frames.materialize_stack(skip_top=skip_top)

    def ran_python(self, then: DecodedInstr, *, defer_frame_guard: bool = False) -> None:
        self._inlining_state.fresh_varkw_dicts.clear()
        self._frames.state.clear_types()
        if (inline := self._scopes.inline) is not None:
            inline.done = True
            inline.ran_python = True
            return

        self.ran_python_at(then, defer_frame_guard=defer_frame_guard)

    def ran_python_at(
            self,
            then: DecodedInstr,
            *,
            block: Block | None = None,
            state: State | None = None,
            defer_frame_guard: bool = False,
    ) -> None:
        st = state if state is not None else self._frames.state
        if self._policy.observed:
            self.forget(block=block, state=state)

        elif (self._policy.rereads or self._cfg.in_handler) and self.forget_locals(st):
            st.needs_frame_guard_mask = 0

        elif (
                block is None and
                self._scopes.inline is None and
                not st.live and
                (defer_frame_guard or not any(is_pending(v) for v in st.locals)) and
                not any(e.local is not None for e in st.stack)
        ):
            mask = st.needs_frame_guard_mask
            for i, v in enumerate(st.locals):
                if v is not None:
                    mask |= 1 << i
            st.needs_frame_guard_mask = mask

        else:
            self.guard_frame(then, block=block, state=st)

    def guard_frame(self, then: DecodedInstr, *, block: Block | None = None, state: State | None = None) -> None:
        self._graph.emit_at(
            GuardNoFrameObject(state=self._frames.frame_state_at(then, state)),
            block=block,
        )

    def flush_frame_guard(self, instr: DecodedInstr) -> None:
        st = self._frames.state
        if st.needs_frame_guard_mask:
            st.needs_frame_guard_mask = 0
            self.guard_frame(instr)

    def guard_cached_locals(self, instr: DecodedInstr, *indices: int) -> None:
        st = self._frames.state
        if st.needs_frame_guard_mask and any((st.needs_frame_guard_mask >> i) & 1 for i in indices):
            self.flush_frame_guard(instr)

    def forget_locals(self, st: State) -> bool:
        if (
                st.live or
                any(st.number(v) is not None for v in st.locals) or
                any(e.local is not None for e in st.stack) or
                any(st.droppable(st.locals[i]) for i in self._cfg.loop_number_locals)
        ):
            return False

        st.locals = [None] * len(st.locals)
        return True

    def forget(
            self,
            *,
            block: Block | None = None,
            state: State | None = None,
            keep_stack: bool = False,
    ) -> None:
        st = state if state is not None else self._frames.state
        st.locals = [None] * len(st.locals)
        st.live.clear()
        st.needs_frame_guard_mask = 0
        if not keep_stack:
            st.stack = [
                Entry(self._graph.emit_at(LoadStack(depth=depth), block=block), owned=True)
                for depth in range(len(st.stack))
            ]
        st.clear_types()

    def generic(
            self,
            instr: DecodedInstr,
            *,
            then: DecodedInstr | None = None,
    ) -> Generic:
        oi = instr.opinfo
        if self._scopes.inline is not None:
            raise NotInlinedError(oi.name)
        n_in = oi.pops(instr.oparg)
        n_out = oi.pushes(instr.oparg)
        if self._policy.runnable is not None and not self._policy.runnable(instr):
            raise HirUnsupportedError('generic', f'{oi.name} at {instr.offset}')

        quiet = self._policy.runs_no_python(instr)
        if not quiet:
            self._frames.state.clear_types()
        self._frames.materialize_locals()
        self._frames.materialize_stack()
        st = self._frames.state
        if n_in > len(st.stack):
            raise HirUnsupportedError('stack', f'{oi.name} at {instr.offset} takes more than the stack has')

        op = ta.cast(Generic, self._graph.emit_at(Generic(
            instr=instr,
            args=[e.value for e in st.stack[len(st.stack) - n_in:]],
            state=self._frames.frame_state_at(instr),
            rep=Rep.BOOL if oi.control == 'branch' else None,
            frameless_ok=instr.offset not in self._cfg.no_frameless_attrs,
        )))
        del st.stack[len(st.stack) - n_in:]
        base = len(st.stack)
        for j in range(n_out):
            st.stack.append(Entry(self._graph.emit_at(LoadStack(depth=base + j)), owned=True))

        if oi.name in _LOCAL_WRITERS:
            st.locals = [None] * len(st.locals)
            st.live.clear()
            st.needs_frame_guard_mask = 0

        if not quiet and oi.control == 'next':
            after = then if then is not None else self._scopes.after(instr)
            if self._policy.calls_python is not None and self._policy.calls_python(instr):
                self._graph.emit_at(CheckBreaker(instr=instr, state=self._frames.frame_state_at(after)))
            self.ran_python_at(after)

        return op

    def release(
            self,
            instr: DecodedInstr,
            held: ta.Sequence[Value | None],
            *,
            then: DecodedInstr | None = None,
    ) -> None:
        st = self._frames.state
        refs: list[Value] = []
        for v in held:
            if v is None or isinstance(v, (Const, Null, BoxBool)):
                continue
            kt = self._frames.known_type(v)
            if kt is bool or kt is type(None):
                continue

            if type_in(kt, NO_FINALIZER) or v in st.ints or v in st.floats:
                self._graph.emit_at(Close(args=[v]))
            else:
                refs.append(v)

        if not refs:
            return

        ctx = self._scopes.inline
        if ctx is not None:
            if not ctx.in_loop:
                ctx.deferred.extend(refs)
                return

            if ctx.resumed is None:
                state = self._frames.frame_state_at(instr)
                for at in range(len(refs)):
                    self._graph.emit_at(Release(
                        args=refs[at:],
                        state=state,
                        at=state.instr,
                        observed=False,
                        quiet=True,
                    ))
                return

            next_i = then if then is not None else self._scopes.after(instr)
            state = self._frames.frame_state_at(instr, next_instr=next_i)
            for at in range(len(refs)):
                self._graph.emit_at(Release(args=refs[at:], state=state, at=instr, observed=False))
            ctx.done = True
            ctx.ran_python = True
            st.clear_types()
            return

        if self._policy.observed:
            self._frames.materialize_locals()
            self._frames.materialize_stack()

        check_frame = True
        if not self._policy.observed and self._cfg.in_handler and self.forget_locals(st):
            st.needs_frame_guard_mask = 0
            check_frame = False

        state = self._frames.frame_state_at(then if then is not None else self._scopes.after(instr))
        for at in range(len(refs)):
            self._graph.emit_at(Release(
                args=refs[at:],
                state=state,
                at=instr,
                observed=self._policy.observed,
                check_frame=check_frame,
            ))
        st.clear_types()
        if self._policy.observed:
            self.forget()

    def pop_top(self, instr: DecodedInstr) -> None:
        entry = self._frames.state.stack.pop()
        if not entry.owned or entry.value.rep is not Rep.REF:
            pass
        elif type_in(self._frames.type_of(entry), NO_FINALIZER):
            self._graph.emit_at(Close(args=[entry.value]))
        else:
            self.release(instr, [entry.value])

    def mark_no_frameless_attr(self, offset: int) -> None:
        self._cfg.no_frameless_attrs.add(offset)
