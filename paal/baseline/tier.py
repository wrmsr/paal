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
    def __init__(self, *, target: Target | None = None, feedback: bool = False, registers: bool = False) -> None:
        super().__init__()

        self._target = target if target is not None else get_native_target()
        # when True, instrument feedback sites (BINARY_OP type feedback) - a profiling mode for the optimizing tier;
        # the default False keeps the baseline a dumb 1:1 executor.
        self._feedback = feedback
        # when True, enable register-decoupling mode (keep some operand-stack values in temps instead of localsplus);
        # the default False keeps the baseline a dumb 1:1 eager-localsplus executor.
        self._registers = registers

    def compile(self, code: types.CodeType) -> CompileResult:
        try:
            cg = codegen(code, target=self._target, feedback=self._feedback, registers=self._registers)
        except UnsupportedError as e:
            return CompileFailure(reason=e.reason, detail=e.detail, instructions=format_instructions(code))

        mem = _rt.CodeMemory(len(cg.code))
        mem.write(0, cg.code)
        mem.make_executable()

        metadata: dict = {
            'kind': 'baseline',
            'qualname': code.co_qualname,
            'opcodes': tuple(instr.opinfo.name for instr in cg.decoded.instrs),
        }
        if cg.feedback is not None:
            # the feedback buffer rides in metadata so co_extra pins it for exactly the compiled code's lifetime - the
            # native code writes to its (baked-in) address, so buffer and code must live and die together.
            metadata['feedback'] = cg.feedback
        return CompiledCode(mem, metadata)
