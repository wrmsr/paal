"""
The baseline tier's runtime-facing compiler: a code object -> native CodeMemory, exposing the `.compile(code) ->
CompiledCode | CompileFailure` surface the runtime expects.

The baseline tier's job is NOT to optimize - it is the dumb, correct, eager-localsplus 1:1 executor that the optimizing
tier (paal.opto) is built to *enable*: a trustworthy deopt target, and the source of the type feedback the opto tier
specializes on. So this compiler only ever does the dumb lowering, plus optional feedback instrumentation (profiling).
The specialization / register-decoupling / method-cache machinery lives in the codegen pipeline but is driven by the
opto tier, not here.
"""
import types

from ..bytecode.decoding import UnsupportedError
from ..compiler import CompileFailure
from ..compiler import CompileResult
from ..compiler import format_instructions
from ..targets import Target
from ..targets import get_native_target
from .codegen import build_compiled
from .codegen import codegen


##


class BaselineCompiler:
    def __init__(self, *, target: Target | None = None, feedback: bool = False, registers: bool = False) -> None:
        super().__init__()

        self._target = target if target is not None else get_native_target()

        # when True, instrument feedback sites (type feedback) - a profiling pass the opto tier's recording consumes.
        # Everything else stays dumb 1:1: no specialization. That is the point of the baseline.
        self._feedback = feedback

        # register decoupling is a lowering capability (exercised directly by the register tests); it is *off* by
        # default - the baseline default is the dumb 1:1 executor. The opto tier is what turns it on as policy.
        self._registers = registers

    def compile(self, code: types.CodeType) -> CompileResult:
        try:
            cg = codegen(code, target=self._target, feedback=self._feedback, registers=self._registers)
        except UnsupportedError as e:
            return CompileFailure(reason=e.reason, detail=e.detail, instructions=format_instructions(code))

        return build_compiled(code, cg, kind='baseline')
