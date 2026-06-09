"""
The baseline tier's runtime-facing compiler: a code object -> native CodeMemory, exposing the
`.compile(code) -> CompiledCode | CompileFailure` surface the runtime expects. The codegen pipeline
(decode -> recipe lowering -> MIR -> native bytes) lives in paal.baseline.codegen; this just adds the executable
CodeMemory + metadata and turns refusals into CompileFailures.
"""
import types

from .. import _rt
from ..compiler import CompiledCode
from ..compiler import CompileFailure
from ..compiler import CompileResult
from ..compiler import format_instructions
from ..targets import Target
from ..targets import get_native_target
from .codegen import codegen
from .frontend import UnsupportedError


##


class BaselineCompiler:
    def __init__(self, *, target: Target | None = None) -> None:
        super().__init__()

        self._target = target if target is not None else get_native_target()

    def compile(self, code: types.CodeType) -> CompileResult:
        try:
            cg = codegen(code, target=self._target)
        except UnsupportedError as e:
            return CompileFailure(reason=e.reason, detail=e.detail, instructions=format_instructions(code))

        mem = _rt.CodeMemory(len(cg.code))
        mem.write(0, cg.code)
        mem.make_executable()

        metadata = {
            'kind': 'baseline',
            'qualname': code.co_qualname,
            'opcodes': tuple(instr.opinfo.name for instr in cg.decoded.instrs),
        }
        return CompiledCode(mem, metadata)
