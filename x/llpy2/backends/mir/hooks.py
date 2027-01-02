"""
Pluggable MIR intrinsic hook interface (`MirIntrinsicHook`) keeping core `x.llpy2` 100% CPython-agnostic.
"""
import abc
import typing as ta

from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Value
from paal.utils.abstract import Abstract

from ...sema.nodes import SIntrinsicSpec


##


class MirIntrinsicHook(Abstract):
    """Interface allowing outer layers (like `x.llpy2.cpy`) to register custom MIR macro intrinsics."""

    @abc.abstractmethod
    def specs(self) -> ta.Mapping[str, SIntrinsicSpec]:
        raise NotImplementedError

    @abc.abstractmethod
    def emit(
            self,
            b: FunctionBuilder,
            name: str,
            args: ta.Sequence[Value],
            const_args: ta.Sequence[ta.Any],
    ) -> Value | None:
        raise NotImplementedError
