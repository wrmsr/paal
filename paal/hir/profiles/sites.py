"""
What is known of how a function has run, as the lifter asks for it: per instruction, the type each operand has had.

Where it comes from is a `Profile`'s business. Today that is the built-in engine's first tier, which records as it
runs (paal.feedback); the interpreter's own inline caches are another source of the same answers (docs/70).
"""
import abc
import typing as ta

from ...feedback import FeedbackBuffer
from ...utils.abstract import Abstract


##


class Profile(Abstract):
    @abc.abstractmethod
    def operand_types(self, offset: int) -> ta.Sequence[type | None] | None:
        """
        For the instruction at `offset`: the one type each of its operands has been (stack order), None for an
        operand that has been several or was never seen - or None altogether, when nothing is known of the site.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def receiver(self, offset: int) -> type | None:
        """
        For the attribute read at `offset`: the one class its owner has itself been - `Color.RED`, `Config.make()` -
        where it has always been that class, the object. None otherwise.
        """

        raise NotImplementedError


    @abc.abstractmethod
    def called_instance(self, offset: int) -> type | None:
        """
        For the CALL at `offset`: the one type whose instances - not the type itself, not a function - have been
        what was called there: a weakref, an object with a `__call__`. None otherwise.
        """

        raise NotImplementedError


class EmptyProfile(Profile):
    def operand_types(self, offset: int) -> ta.Sequence[type | None] | None:
        return None

    def receiver(self, offset: int) -> type | None:
        return None

    def called_instance(self, offset: int) -> type | None:
        return None


class FeedbackProfile(Profile):
    """The first tier's recorded feedback (read once: a compile works from one picture)."""

    def __init__(self, feedback: FeedbackBuffer) -> None:
        super().__init__()

        self._sites = feedback.readout()

    def operand_types(self, offset: int) -> ta.Sequence[type | None] | None:
        site = self._sites.get(offset)
        if site is None:
            return None
        return tuple(o.type if o.is_monomorphic else None for o in site.operands)

    def receiver(self, offset: int) -> type | None:
        site = self._sites.get(offset)
        if site is None or not site.operands:
            return None
        owner = site.operands[0]
        return owner.receiver if owner.is_monomorphic else None

    def called_instance(self, offset: int) -> type | None:
        site = self._sites.get(offset)
        if site is None or not site.operands:
            return None
        callee = site.operands[0]
        return callee.type if callee.is_monomorphic and callee.instance else None
