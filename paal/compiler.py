"""
Compile-result types shared by the runtime and the baseline tier. The compiler itself lives in paal.baseline.tier; this
module is just the small vocabulary of what a compile produces (CompiledCode) or why it didn't (CompileFailure).
"""
import dataclasses as dc
import types
import typing as ta

from . import _rt
from .utils.stdlib import dis


##


@dc.dataclass(frozen=True)
class CompiledCode:
    mem: _rt.CodeMemory
    metadata: ta.Mapping[str, ta.Any]


@dc.dataclass(frozen=True)
class CompileFailure:
    reason: str
    detail: str
    instructions: tuple[str, ...]


CompileResult: ta.TypeAlias = CompiledCode | CompileFailure


def format_instructions(code: types.CodeType) -> tuple[str, ...]:
    return tuple(
        ' '.join(
            part
            for part in (
                instr.opname,
                '' if instr.arg is None else str(instr.arg),
                instr.argrepr,
            )
            if part
        )
        for instr in dis.get_instructions(code)
        if instr.opname != 'RESUME'
    )
