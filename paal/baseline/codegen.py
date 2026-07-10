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
    specialized: dict[int, str] | None = None  # {BINARY_OP offset -> fast-path symbol} emitted, iff specialize was used


# NB_ operator codes (BINARY_OP's oparg) with an inline compact-int fast path -> the machine-op mnemonic used on the
# unboxed values. Arithmetic-only, and only ops that cannot overflow when both operands are compact (< 2**30 in
# magnitude, so add/sub < 2**31 and mul < 2**60, within a 63-bit Py_ssize_t). NB_ADD=0, NB_MULTIPLY=5, NB_SUBTRACT=10.
_INT_BINOP_OPS: dict[int, str] = {
    0: 'add',
    5: 'mul',
    10: 'sub',
}


# float shares the arithmetic op set; the fast path unboxes ob_fval (no compact concept) and reboxes PyFloat_FromDouble.
_FLOAT_BINOP_OPS: dict[int, str] = {0: 'add', 5: 'mul', 10: 'sub'}

# COMPARE_OP's rich-compare code (oparg >> 5) -> the signed 64-bit machine-compare mnemonic on the unboxed values.
# Py_LT=0, Py_LE=1, Py_EQ=2, Py_NE=3, Py_GT=4, Py_GE=5.
_INT_CMP_OPS: dict[int, str] = {0: 'csltl', 1: 'cslel', 2: 'ceql', 3: 'cnel', 4: 'csgtl', 5: 'csgel'}


def _plan_specialization(decoded: DecodedCode, fb: FeedbackBuffer) -> dict[int, str]:
    # From recorded feedback, pick the BINARY_OP / COMPARE_OP sites that stayed monomorphic-int (or -float, for
    # arithmetic) with a fast-path operator. The plan value is '<kind>:<op>' - 'int:add', 'float:mul', 'cmp:csltl' -
    # naming the fast-path family and the machine op; the lowering dispatches on the family prefix.
    readout = fb.readout()
    out: dict[int, str] = {}
    for instr in decoded.instrs:
        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic:
            continue
        types_ = {o.type for o in site.operands}
        name = instr.opinfo.name
        if name == 'BINARY_OP' and types_ == {int}:
            op = _INT_BINOP_OPS.get(instr.oparg)
            entry = f'int:{op}' if op else None
        elif name == 'BINARY_OP' and types_ == {float}:
            op = _FLOAT_BINOP_OPS.get(instr.oparg)
            entry = f'float:{op}' if op else None
        elif name == 'COMPARE_OP' and types_ == {int}:
            mnem = _INT_CMP_OPS.get(instr.oparg >> 5)
            entry = f'cmp:{mnem}' if mnem else None
        else:
            entry = None
        if entry is not None:
            out[instr.offset] = entry
    return out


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
        specialize: FeedbackBuffer | None = None,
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

    # Optional type specialization from *recorded* feedback (a tier-up recompile): int fast paths at the monomorphic
    # BINARY_OP sites, each with an inline deopt to the generic lowering. Mutually exclusive with fresh instrumentation.
    spec = _plan_specialization(decoded, specialize) if specialize is not None else None

    # SymbolTable resolves the _rt shims from the helper table and plain CPython exports (PyObject_Format, the
    # _PyEval_BinaryOps table, ...) directly via ctypes.pythonapi - the generated code calls CPython guts by address.
    helpers = SymbolTable(_rt.get_helper_addrs())
    mir = lower(
        decoded, nlocalsplus=ci.nlocalsplus, helpers=helpers, name=sym_name(ci.qualname),
        feedback=fb, registers=registers, specialize=spec,
    )
    return Codegen(decoded=decoded, mir=mir, code=assemble(mir, tgt.arch), feedback=fb, specialized=spec)
