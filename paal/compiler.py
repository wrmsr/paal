import dataclasses as dc
import types
import typing as ta

from . import _rt
from .bytecode import BytecodePlanner
from .bytecode import StrictBytecodePlanner
from .bytecode import instructions
from .codeinfo import CodeInfo
from .lowering import CodeLowerer
from .lowering import CompiledCode
from .lowering import make_native_lowerer


##


@dc.dataclass(frozen=True)
class CompileFailure:
    reason: str
    detail: str
    instructions: tuple[str, ...]


CompileResult: ta.TypeAlias = CompiledCode | CompileFailure


def _format_instructions(code: types.CodeType) -> tuple[str, ...]:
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
        for instr in instructions(code)
    )


##


class CodeCompiler:
    def __init__(
            self,
            *,
            planner: BytecodePlanner | None = None,
            lowerer: CodeLowerer | None = None,
    ) -> None:
        super().__init__()

        self._planner = planner if planner is not None else StrictBytecodePlanner()
        self._lowerer = lowerer if lowerer is not None else make_native_lowerer()

    def compile(self, code: types.CodeType) -> CompileResult:
        ci = CodeInfo.from_raw(_rt.get_code_info(code))

        plan = self._planner.plan(ci)
        if plan is None:
            return CompileFailure(
                reason='unsupported_bytecode_shape',
                detail='bytecode did not match any supported strict plan',
                instructions=_format_instructions(code),
            )

        compiled = self._lowerer.lower(ci, plan)
        if compiled is None:
            return CompileFailure(
                reason='unsupported_target',
                detail='no lowerer is available for this native target',
                instructions=_format_instructions(code),
            )

        return compiled
