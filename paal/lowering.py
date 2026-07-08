import abc
import dataclasses as dc
import typing as ta

from . import _rt
from ._utils.abstract import Abstract
from .bytecode import CompilePlan
from .codeinfo import CodeInfo
from .targets import Target
from .targets import get_native_target


##


@dc.dataclass(frozen=True)
class CompiledCode:
    mem: _rt.CodeMemory
    metadata: ta.Mapping[str, ta.Any]


class CodeLowerer(Abstract):
    @abc.abstractmethod
    def lower(self, ci: CodeInfo, plan: CompilePlan) -> CompiledCode | None:
        raise NotImplementedError


class UnsupportedCodeLowerer(CodeLowerer):
    def __init__(self, *, target: Target) -> None:
        super().__init__()

        self._target = target

    def lower(self, ci: CodeInfo, plan: CompilePlan) -> CompiledCode | None:
        return None


def make_native_lowerer(*, target: Target | None = None) -> CodeLowerer:
    target = target if target is not None else get_native_target()
    if target.arch == 'arm64':
        from .arch.arm64lowering import Arm64CodeLowerer

        return Arm64CodeLowerer(target=target)

    if target.arch == 'amd64':
        from .arch.amd64lowering import Amd64CodeLowerer

        return Amd64CodeLowerer(target=target)

    return UnsupportedCodeLowerer(target=target)
