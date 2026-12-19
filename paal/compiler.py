"""
Compile-result types shared by the runtime and the engines: the small vocabulary of what a compile produces
(CompiledCode) or why it didn't (CompileFailure).
"""
import types
import typing as ta

from . import _rt
from .bytecode.codeattrs import code_instructions
from .utils import dataclasses as dc


##


@dc.dataclass(frozen=True, slots=True)
class CompiledCode:
    mem: _rt.CodeMemory
    metadata: ta.Mapping[str, ta.Any] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)


@dc.dataclass(frozen=True, slots=True)
class CompileFailure:
    reason: str
    detail: str
    instructions: tuple[str, ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)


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
        for instr in code_instructions(code)
        if instr.opname != 'RESUME'
    )
