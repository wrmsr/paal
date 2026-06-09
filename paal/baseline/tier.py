"""
The baseline tier's compiler: code object -> native CodeMemory, via decode -> recipe lowering -> MIR -> QBE -> pyasm.
Exposes the same `.compile(code) -> CompiledCode | CompileFailure` surface the runtime expects, so it drops in for the
old hardcoded CodeCompiler. Arch is handled entirely by the MIR backend (pyqbe target), so there is no per-arch code
here - amd64 is a flip of the target, not new lowering.
"""
import types

from .. import _rt
from ..codeinfo import CodeInfo
from ..compiler import CompiledCode
from ..compiler import CompileFailure
from ..compiler import CompileResult
from ..compiler import format_instructions
from ..mir.backend import assemble
from ..targets import Target
from ..targets import get_native_target
from .frontend import UnsupportedError
from .frontend import decode
from .lowering import lower


##


_SUPPORTED_ARCHES = ('arm64', 'amd64')


def _sym_name(qualname: str) -> str:
    return 'paal_jit_' + ''.join(c if c.isalnum() else '_' for c in qualname)


class BaselineCompiler:
    def __init__(self, *, target: Target | None = None) -> None:
        super().__init__()

        self._target = target if target is not None else get_native_target()

    def compile(self, code: types.CodeType) -> CompileResult:
        ci = CodeInfo.from_raw(_rt.get_code_info(code))

        if self._target.arch not in _SUPPORTED_ARCHES:
            return CompileFailure(
                reason='unsupported_target',
                detail=f'no baseline backend for arch {self._target.arch!r}',
                instructions=format_instructions(code),
            )

        try:
            decoded = decode(code)
        except UnsupportedError as e:
            return CompileFailure(reason=e.reason, detail=e.detail, instructions=format_instructions(code))

        fn = lower(decoded, nlocalsplus=ci.nlocalsplus, helpers=_rt.get_helper_addrs(), name=_sym_name(ci.qualname))
        code_bytes = assemble(fn, self._target.arch)

        mem = _rt.CodeMemory(len(code_bytes))
        mem.write(0, code_bytes)
        mem.make_executable()

        metadata = {
            'kind': 'baseline',
            'qualname': ci.qualname,
            'opcodes': tuple(instr.opinfo.name for instr in decoded.instrs),
        }
        return CompiledCode(mem, metadata)
