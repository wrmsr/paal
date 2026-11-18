"""
How one kind of graph instruction becomes machine IR: a rule, registered for the instruction's class by the module
that owns the family (attributes, calls, ...). The lowering looks an instruction's rule up by its class; what a rule
may use of the lowering is `Emitter`.
"""
import abc
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...cpy.builder import FrameFunctionBuilder
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...utils.abstract import Abstract
from ..ir.ops import Landing
from ..ir.ops import Op
from ..ir.states import FrameState
from ..ir.values import Value


OpT = ta.TypeVar('OpT', bound=Op)


##


class Emitter(Abstract):
    """What a rule emits through: the function being built, and the lowering's view of the graph's values."""

    @property
    @abc.abstractmethod
    def b(self) -> FrameFunctionBuilder:
        raise NotImplementedError

    @abc.abstractmethod
    def val(self, v: Value) -> MirValue:
        """A graph value's machine value: a stack reference (tagged), a machine number or a flag."""

        raise NotImplementedError

    @abc.abstractmethod
    def obj(self, v: Value) -> MirValue:
        """The object a reference value refers to (its tag masked off)."""

        raise NotImplementedError

    @abc.abstractmethod
    def cont(self, *, cold: bool = False) -> str:
        """A new block's label."""

        raise NotImplementedError

    @abc.abstractmethod
    def leave(self, state: FrameState) -> str:
        """The label of the block that hands the frame to the interpreter at `state`."""

        raise NotImplementedError

    @abc.abstractmethod
    def must(self, flag: MirValue, state: FrameState) -> None:
        """Go on where `flag` is set; leave to the interpreter through `state` where it is not."""

        raise NotImplementedError

    @abc.abstractmethod
    def helper(self, name: str) -> Temp:
        """The address of a runtime helper or an interpreter function, to call."""

        raise NotImplementedError

    # for an instruction that calls something which may run Python, or raise

    @abc.abstractmethod
    def call_out(self, instr: DecodedInstr, state: FrameState) -> None:
        """
        Before a call that may run Python: the frame put in order as `state` has it - the operand stack in its
        slots, the stack pointer, and `instr` as the instruction being run. (Pending locals are given their objects
        by the lifter, before any instruction that needs this.)
        """

        raise NotImplementedError

    @abc.abstractmethod
    def call_out_aside(self, instr: DecodedInstr, state: FrameState) -> None:
        """
        `call_out` on a side path of the instruction's - one the main path does not take: the frame is put in
        order by stores of this path's own, and what the main path knows of the frame's slots is unchanged.
        """

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def meet(self) -> Temp:
        """One word of the function's own, for an instruction (MEETS) whose ways meet with a value each."""

        raise NotImplementedError

    @abc.abstractmethod
    def consumed(self, state: FrameState, inputs: int) -> None:
        """After such an instruction: the top `inputs` entries of `state` are no longer the frame's."""

        raise NotImplementedError

    @abc.abstractmethod
    def raised(self, instr: DecodedInstr, state: FrameState) -> str:
        """
        The label to go to when `instr` has raised - the exception set, the frame as `call_out` left it: this
        frame enters the traceback, then its handler for the instruction (the stack unwound to the handler's level,
        the exception pushed), or its caller.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def land(self, landing: Landing, state: FrameState) -> None:
        """Go on past a handler's match, with no exception made (ops.Landing). Ends the block being emitted."""

        raise NotImplementedError


Rule: ta.TypeAlias = ta.Callable[[Emitter, ta.Any], MirValue | None]

RULES: dict[type[Op], Rule] = {}


def lowers(cls: type[OpT]) -> ta.Callable[[ta.Callable[[Emitter, OpT], MirValue | None]], Rule]:
    """Register the rule for instructions of exactly `cls`. Its result is the instruction's value, if it has one."""

    def register(rule: ta.Callable[[Emitter, OpT], MirValue | None]) -> Rule:
        if cls in RULES:
            raise KeyError(cls)
        RULES[cls] = rule
        return rule

    return register
