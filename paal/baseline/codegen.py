"""
The baseline codegen pipeline as one debuggable call: a code object -> decode -> recipe lowering -> MIR -> native
machine-code bytes, WITHOUT installing or swapping anything in. Useful for stepping through the whole compiler in a
debugger - pass refuse_instrumented=False so the front-end's fail-closed instrumentation check does not trip under the
debugger's own trace function. BaselineCompiler.compile() builds on this, adding the executable CodeMemory + metadata.
"""
import dataclasses as dc
import types

from .. import _rt
from ..codeinfo import CodeInfo
from ..feedback import INSTRUMENTED_OPS
from ..feedback import FeedbackBuffer
from ..feedback import SiteSlots
from ..mir import Function
from ..mir.backend import assemble
from ..opinfo import eval_size
from ..opinfo import slot_size_expr
from ..symbols import SymbolTable
from ..targets import Target
from ..targets import get_native_target
from .frontend import DecodedCode
from .frontend import UnsupportedError
from .frontend import decode
from .lowering import lower


##


SUPPORTED_ARCHES = ('arm64', 'amd64')


def sym_name(qualname: str) -> str:
    return 'paal_jit_' + ''.join(c if c.isalnum() else '_' for c in qualname)


@dc.dataclass(frozen=True)
class Codegen:
    decoded: DecodedCode
    mir: Function
    code: bytes     # native machine code for the target arch (one self-contained .text, no relocations)
    feedback: FeedbackBuffer | None = None  # set iff feedback instrumentation was requested and there were sites


def _plan_feedback(decoded: DecodedCode) -> FeedbackBuffer | None:
    # Assign each instrumented site a contiguous run of operand words - one per size-1 input slot, in stack order (the
    # same slots the lowering's input walk loads). The site's word_base is where that run starts in the buffer.
    sites: dict[int, SiteSlots] = {}
    nwords = 0
    for instr in decoded.instrs:
        if instr.opinfo.name not in INSTRUMENTED_OPS:
            continue
        noperands = sum(
            1 for slot in instr.opinfo.inputs
            if eval_size(slot_size_expr(slot), instr.oparg) == 1
        )
        if noperands == 0:
            continue
        sites[instr.offset] = SiteSlots(op=instr.opinfo.name, word_base=nwords, noperands=noperands)
        nwords += noperands
    return FeedbackBuffer(sites, nwords) if sites else None


def codegen(
        code: types.CodeType,
        *,
        target: Target | None = None,
        refuse_instrumented: bool = True,
        feedback: bool = False,
        registers: bool = False,
) -> Codegen:
    tgt = target if target is not None else get_native_target()
    if tgt.arch not in SUPPORTED_ARCHES:
        raise UnsupportedError('unsupported_target', f'no baseline backend for arch {tgt.arch!r}')

    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    decoded = decode(code, refuse_instrumented=refuse_instrumented)

    # Optional type-feedback instrumentation (off by default -> dumb 1:1). Allocate one feedback word per observed
    # operand of each instrumented site up front, so the buffer address is a compile-time constant the generated code
    # writes into. No sites => no buffer and no instrumentation (identical to feedback=False).
    fb = _plan_feedback(decoded) if feedback else None

    # SymbolTable resolves the _rt shims from the helper table and plain CPython exports (PyObject_Format, the
    # _PyEval_BinaryOps table, ...) directly via ctypes.pythonapi - the generated code calls CPython guts by address.
    helpers = SymbolTable(_rt.get_helper_addrs())
    mir = lower(
        decoded, nlocalsplus=ci.nlocalsplus, helpers=helpers, name=sym_name(ci.qualname),
        feedback=fb, registers=registers,
    )
    return Codegen(decoded=decoded, mir=mir, code=assemble(mir, tgt.arch), feedback=fb)
