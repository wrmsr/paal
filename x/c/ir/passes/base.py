"""Abstract IR optimization pass and pass manager."""
import abc
import typing as ta

from paal.utils.abstract import Abstract

from ..module import IrModule
from ..verify import IrVerifier


##


class IrPass(Abstract):
    @property
    @abc.abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def run(self, mod: IrModule) -> IrModule:
        raise NotImplementedError


class PassManager:
    """Runs an ordered pipeline of `IrPass` transforms, optionally verifying IR invariants after each pass."""

    def __init__(
            self,
            passes: ta.Sequence[IrPass],
            *,
            verifier: IrVerifier | None = None,
            verify_each: bool = False,
    ) -> None:
        super().__init__()

        self._passes = tuple(passes)
        self._verifier = verifier if verifier is not None else IrVerifier()
        self._verify_each = verify_each

    @property
    def passes(self) -> ta.Sequence[IrPass]:
        return self._passes

    def run(self, mod: IrModule) -> IrModule:
        cur = mod
        if self._verify_each:
            self._verifier.verify_module(cur)
        for p in self._passes:
            cur = p.run(cur)
            if self._verify_each:
                self._verifier.verify_module(cur)
        return cur
