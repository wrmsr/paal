"""
What is known of how a function has run, as the lifter asks for it.

A `Profile` answers one thing: what a kind of profiling (probes) found at an instruction - `read`. The
questions the lifter's rules ask most are put here in their terms, each a reading of a probe or two. Where the
answers come from is a profile's business: this engine's own recording (reading), the interpreter's own
specialization (hints), whatever else knows something of the same instructions.
"""
import abc
import typing as ta

from ...utils.abstract import Abstract
from .kinds.callees import Callees
from .kinds.operand_types import OperandTypes
from .kinds.receivers import Receivers
from .probes import Probe


T = ta.TypeVar('T')


##


class Profile(Abstract):
    @abc.abstractmethod
    def read(self, probe: type[Probe[T]], offset: int) -> T | None:
        """What `probe` found at the instruction at `offset`: None where it kept nothing for it."""

        raise NotImplementedError

    def operand_types(self, offset: int) -> ta.Sequence[type | None] | None:
        """
        For the instruction at `offset`: the one type each of its operands has been (stack order), None for an
        operand that has been several or was never seen - or None altogether, when nothing is known of the site.
        """

        seen = self.read(OperandTypes, offset)
        if seen is not None:
            return tuple(s.one for s in seen)
        owner = self.read(Receivers, offset)
        if owner is not None:
            return (owner.one,)
        return None

    def operand_numbers(self, offset: int) -> tuple[bool, ...] | None:
        """
        For the instruction at `offset`: whether each operand has seen both exact `int` and exact `float` and nothing
        else (stack order), or None when OperandTypes has nothing for the site.
        """

        seen = self.read(OperandTypes, offset)
        if seen is not None:
            return tuple(s.number for s in seen)
        return None

    def operand_big_int(self, offset: int) -> bool:
        """Whether any operand at `offset` has been profiled as an exact `int` with >= 3 digits (>= 2**60)."""

        seen = self.read(OperandTypes, offset)
        return seen is not None and any(s.big_int for s in seen)

    def operand_array_elem(self, offset: int) -> type | None:
        """Profiled element kind (`int` or `float`) of an `array.array` container operand at `offset`, if known."""

        seen = self.read(OperandTypes, offset)
        if seen:
            return seen[0].array_elem
        return None

    def operand_array_tc(self, offset: int, slot: int = 0) -> str:
        """Profiled exact `array.array` typecode (`'i'|'I'|'q'|'B'|'d'`) at `offset` operand `slot`, or `''`."""

        seen = self.read(OperandTypes, offset)
        if seen and slot < len(seen):
            return seen[slot].array_tc
        return ''

    def receiver(self, offset: int) -> type | None:
        """
        For the attribute read at `offset`: the one class its owner has itself been - `Color.RED`, `Config.make()` -
        where it has always been that class, the object. None otherwise.
        """

        owner = self.read(Receivers, offset)
        return owner.itself if owner is not None and owner.things == 1 else None

    def receiver_types(self, offset: int) -> tuple[type, ...] | None:
        """
        For the attribute read at `offset`: the 2 to 6 instance types its owner has been when polymorphic;
        None otherwise.
        """

        owner = self.read(Receivers, offset)
        if owner is not None and 2 <= owner.things <= 6 and len(owner.types) == owner.things:
            return owner.types
        return None

    def receiver_sample_types(self, offset: int) -> tuple[type, ...] | None:
        """
        For the attribute access at `offset`: the 2..6 resolved instance sample types when polymorphic OR megamorphic
        (`words[0..4]` preserved alongside `SEVERAL` in `words[5]`); None otherwise.
        """

        owner = self.read(Receivers, offset)
        if owner is not None and len(owner.types) >= 2:
            return owner.types
        return None

    def receiver_classes(self, offset: int) -> tuple[type, ...] | None:
        """
        For the attribute read at `offset`: the 2 to 6 distinct class objects its owner itself has been
        (`cls._PAT` across subclasses); None otherwise.
        """

        owner = self.read(Receivers, offset)
        if owner is not None and 2 <= owner.things <= 6 and len(owner.itself_classes) == owner.things:
            return owner.itself_classes
        return None

    def big_int_sites(self) -> frozenset[int]:
        """Offsets in this code object known to see >59-bit ints (propagated into spliced bodies)."""

        return frozenset()

    def despecialized_sites(self) -> frozenset[int]:
        """Offsets in this code object despecialized after deopt storms (propagated into spliced bodies)."""

        return frozenset()

    def managed_dict_sites(self) -> frozenset[int]:
        """Offsets in this code object promoted to managed-dict fallback (propagated into spliced bodies)."""

        return frozenset()

    def receiver_pair(self, offset: int) -> tuple[type, type] | None:
        """
        For the attribute read at `offset`: the two instance types its owner has been when bimorphic; None otherwise.
        """

        types_ = self.receiver_types(offset)
        if types_ is not None and len(types_) == 2:
            return (types_[0], types_[1])
        return None

    def called_instance(self, offset: int) -> type | None:
        """
        For the CALL at `offset`: the one type whose instances - not the type itself, not a function - have been
        what was called there: a weakref, an object with a `__call__`. None otherwise.
        """

        callee = self.read(Callees, offset)
        return callee.cls if callee is not None and callee.kind == 'instance' else None

    def called_class(self, offset: int) -> type | None:
        """For the CALL at `offset`: the one class (its metaclass `type`) that has been what was called there."""

        callee = self.read(Callees, offset)
        return callee.cls if callee is not None and callee.kind == 'class' else None


class EmptyProfile(Profile):
    """Nothing is known: what a compile that speculates on nothing is made from."""

    def read(self, probe: type[Probe[T]], offset: int) -> T | None:
        return None
