"""
What a family of the lifter's rules - attributes, calls - works through: the lifter, as much of it as a rule needs.
A rule looks at one instruction with the frame as the lifter has it (`state`) and either makes typed instructions of
it and says so, or says no and changes nothing: the instruction then stays itself.
"""
import abc
import types
import typing as ta

from ...bytecode.decoding import Block as DecodedBlock
from ...bytecode.decoding import DecodedInstr
from ...utils.abstract import Abstract
from ...utils.arena import Arena
from ..ir.ops import Landing
from ..ir.ops import Op
from ..ir.states import FrameState
from ..ir.values import Value
from ..profiling.profile import Profile
from .tracking import Entry
from .tracking import Inline
from .tracking import State


##


class Lifting(Abstract):
    @property
    @abc.abstractmethod
    def arena(self) -> Arena:
        """The graph's arena, for allocating HIR nodes whose lifetime is bounded by the graph."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def state(self) -> State:
        """The frame at the instruction being lifted: the operand stack and the locals, as values."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def code(self) -> types.CodeType:
        """The code whose instruction is being lifted: the function's own, or - in a body spliced in - the callee's."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def profile(self) -> Profile:
        """... and what is known of how that code has run."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def inline(self) -> Inline | None:
        """The body being spliced in, inside one."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def observed(self) -> bool:
        """
        The frame is read again - locals and stack - after anything that can run Python, and nothing is asked of
        it (the lifter's `observed`). An instruction that may run Python must then leave the whole operand stack in
        the frame whichever way it took: what follows reads it from there.
        """

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def speculates(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def direct_entries(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def await_end(self) -> DecodedInstr | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def await_done(self) -> bool:
        raise NotImplementedError

    @await_done.setter
    @abc.abstractmethod
    def await_done(self, value: bool) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def use_managed_dict(self, instr: DecodedInstr, cls: type) -> bool:
        """Whether inline-values LoadField/GuardUnshadowed on `cls` at `instr` should emit a managed-dict fallback."""

        raise NotImplementedError

    @abc.abstractmethod
    def emit(self, op: Op) -> Op:
        raise NotImplementedError

    @abc.abstractmethod
    def frame_state(self, instr: DecodedInstr, *, next_instr: DecodedInstr | None = None) -> FrameState:
        """The frame as the interpreter would have it on arriving at `instr`, from the state as it is now."""

        raise NotImplementedError

    @abc.abstractmethod
    def guard_type(self, v: Value, cls: type, version: int, state: FrameState) -> None:
        """`v` is an instance of exactly `cls`, at `version` - asked once for as long as nothing can change it."""

        raise NotImplementedError

    @abc.abstractmethod
    def known_type(self, v: Value) -> type | None:
        """The class `v` is known to be an instance of exactly, here: a guard's finding, or the value's own."""

        raise NotImplementedError

    @abc.abstractmethod
    def hint_type(self, v: Value) -> type | None:
        """Speculative class hint for `v` from prior guards/allocs (never trusted without emitting `GuardType`)."""

        raise NotImplementedError

    @abc.abstractmethod
    def taken_for(self, entry: Entry, profiled: type | None) -> type | None:
        """What to take an operand for: what it is known to be here, else what the profile has seen it be."""

        raise NotImplementedError

    @abc.abstractmethod
    def as_object(self, entry: Entry) -> Entry:
        """
        `entry` as an object: itself where it is one; a machine number's own new object, a flag's True or False.
        Making one runs nothing.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def int_of(self, entry: Entry, state: FrameState) -> Value:
        """
        An operand taken for an int, as a machine int: the number it is, a constant's, or the object's own value -
        asked once, and leaving through `state` where the object is no int in the compact range.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def float_of(self, entry: Entry, taken_for: type | None, state: FrameState) -> Value:
        """An operand taken for a float (or int widened to float), as a machine double."""

        raise NotImplementedError

    @abc.abstractmethod
    def number_val(self, entry: Entry, known: type | None, state: FrameState) -> Value:
        """An operand that may be either an exact float or a compact int, as a machine double (`UnboxNumber`)."""

        raise NotImplementedError

    @abc.abstractmethod
    def array_elem_kind(self, instr: DecodedInstr, container: Value | None = None) -> type | None:
        """Infer whether `array.array[i]` at `instr` produces `int` or `float` (or `None` if unknown)."""

        raise NotImplementedError

    @abc.abstractmethod
    def release(
            self,
            instr: DecodedInstr,
            held: ta.Sequence[Value | None],
            *,
            then: DecodedInstr | None = None,
    ) -> None:
        """
        Give up the references `instr` has taken out of the frame, which is now as the instruction leaves it. `then`:
        the instruction the interpreter goes on with if giving one up ran Python - the next, unless said.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def can_call_out(self, instr: DecodedInstr) -> bool:
        """Whether `instr` may emit an un-inlined call-out here (false for cold sites in spliced bodies)."""

        raise NotImplementedError

    @abc.abstractmethod
    def call_out(self, *, quiet: bool = False, skip_top: int = 0, keep_locals: bool = False) -> None:
        """
        Before an instruction that may run Python: every pending local is given its object and every stack entry
        made one, and nothing learned of any object's type is kept. `quiet`: it runs no Python - the frame is put
        in order for what it may raise, and what is known of types stands.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def runs_no_python(self, instr: DecodedInstr) -> bool:
        """`instr`, as the interpreter runs it, runs nothing that could look at this frame or write its locals."""

        raise NotImplementedError

    @abc.abstractmethod
    def ran_python(self, then: DecodedInstr, *, defer_frame_guard: bool = False) -> None:
        """
        After one: Python may have run, with the frame in order - and may have written its locals. The interpreter
        goes on from `then` where it has (see the lifter's `observed`).
        """

        raise NotImplementedError

    @abc.abstractmethod
    def splice(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            guard_is: tuple[Value, object] | None = None,
            forbid_not_implemented: bool = False,
            require_nonneg_int: bool = False,
    ) -> bool:
        """
        The body of `func` in place of `instr`, where it is one to splice in: `instr` takes the top `window`
        entries of the stack, the last `nparams` of them the function's arguments, and leaves its result. False,
        and nothing changed, where the body is not spliced.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def pin(self, obj: object) -> None:
        """Keep `obj` alive for as long as the code made from the graph: it is named there by address."""

        raise NotImplementedError

    @abc.abstractmethod
    def pin_synth_tuple(self, tup: tuple[ta.Any, ...]) -> None:
        """
        Pin a compile-synthesized tuple (e.g. `isinstance(x, (A, B))`) without retaining a scratch-allocated tuple
        on `paal-scratch`: on scratch threads, elements are pinned and the tuple is reconstructed on the clean heap.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def settle(self, depth: int) -> Value:
        """
        The value of the stack entry `depth` from the top (1: the top) - as the one constant it is, where it is a
        value chosen where ways met and every way brought that same constant: `f(a if c else b)`, a call made
        after a loop its callable lay on the stack through. The entry is then that constant from here on.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def take(self, instr: DecodedInstr) -> None:
        """`instr`, which comes later, is lifted with the instruction being lifted now: nothing more is made of it."""

        raise NotImplementedError

    @abc.abstractmethod
    def next_in_block(self, instr: DecodedInstr) -> DecodedInstr | None:
        """The instruction right after `instr`, where the two are one block's: nothing comes in between them."""

        raise NotImplementedError

    @abc.abstractmethod
    def paired_null(self, instr: DecodedInstr) -> DecodedInstr | None:
        """
        The PUSH_NULL right after `instr`, a plain-form LOAD_ATTR, where the two make what a CALL takes: its
        callable, and nothing for its self. (`check.state(x)` on an import-bound object: the compiler emits the
        method form only where it sees a method call.)
        """

        raise NotImplementedError

    @abc.abstractmethod
    def landing(self, instr: DecodedInstr, state: FrameState, exc_name: str = 'AttributeError') -> Landing | None:
        """
        Where the read `instr` goes on if it finds its attribute or key absent, where that is in this code: the
        read stands under `except <exc_name>:` of the shape a raise is elided into (ops.Landing). Asking emits
        the guard that the handler's exception name is still the builtin, leaving through `state`.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def after(self, instr: DecodedInstr) -> DecodedInstr:
        raise NotImplementedError

    @abc.abstractmethod
    def skip(self, instr: DecodedInstr) -> None:
        """`instr`'s work has been done by the instruction before it: it is lifted as nothing."""

        raise NotImplementedError

    @abc.abstractmethod
    def can_elide_empty_kwargs(self, instr: DecodedInstr) -> bool:
        """Whether `instr` (`BUILD_MAP 0; LOAD_FAST kw; DICT_MERGE 1; CALL_FUNCTION_EX`) will lift without Generic."""

        raise NotImplementedError

    @abc.abstractmethod
    def split_polymorphic(
            self,
            arms: ta.Sequence[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]],
            *,
            join_note: str = 'poly join',
    ) -> bool:
        """
        Split the current block across 2 or more arms: each arm except the last provides `make_cond` (evaluated in
        the dispatch chain; true enters that arm, false proceeds to the next check); the last arm's `make_cond` is
        None (the else branch). Merges all arm end states into a join block; rolls back completely and returns False
        if any arm fails.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def is_reraise_only_handler(self, instr: DecodedInstr) -> bool:
        """Whether `instr`'s exception handler is a `finally:`/cleanup handler that never catches exceptions."""

        raise NotImplementedError

    @abc.abstractmethod
    def is_cold_exc_handler(self, instr: DecodedInstr) -> bool:
        """Whether `instr`'s `except` handler recorded zero executions during first-tier profiling."""

        raise NotImplementedError

    @abc.abstractmethod
    def is_state_frameless(self, state_addr: int) -> bool:
        """Whether the callee runtime state at `state_addr` currently exposes a frameless entry (cached per Inputs)."""

        raise NotImplementedError

    @abc.abstractmethod
    def state_unboxed_sig(self, state_addr: int) -> int:
        """Cached `_rt.state_unboxed_sig(state_addr)` snapshot for this compile's Inputs."""

        raise NotImplementedError

    @abc.abstractmethod
    def cold_branch_way(
            self,
            last: DecodedInstr,
            when_set: str,
            when_clear: str,
            by_label: ta.Mapping[str, DecodedBlock],
            *,
            in_inline: bool,
    ) -> int | None:
        """
        Return 0 (`when_set`) or 1 (`when_clear`) if that branch arm was never taken in profiling and should prune.
        """

        raise NotImplementedError
