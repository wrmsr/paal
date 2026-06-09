"""
The baseline front-end: a code object to a flat, recipe-bound, straight-line program the lowerer can walk. Decodes the
CANONICAL bytecode (dis gives the deopt'd, cache-hidden form, so quickening can't taint us), folds EXTENDED_ARG, and
fails closed - it refuses anything v1 does not model rather than miscompiling it.

v1 is straight-line only: every supported op is in the OpInfo table, none of them branch, so the decoded sequence is a
single path ending in a terminator. Operand-stack depth is therefore statically known at every point, and each operand
lands at a fixed frame->localsplus offset (no runtime stack-pointer arithmetic inside the function).
"""
import dataclasses as dc
import dis
import sys
import types

from ..opinfo import OP_INFO_BY_NAME
from ..opinfo import OpInfo


##


# v1 skips these (no operand-stack effect): RESUME's eval-breaker/instrumentation work is deferred, NOT_TAKEN/NOP are
# markers. EXTENDED_ARG is handled separately (dis has already folded its value into the following instruction's arg).
# CACHE entries are hidden by dis by default.
_SKIP: frozenset[str] = frozenset({'RESUME', 'NOT_TAKEN', 'NOP'})


class UnsupportedError(Exception):
    """Raised when a code object cannot be compiled by the baseline tier; carries a machine-readable reason."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f'{reason}: {detail}')

        self.reason = reason
        self.detail = detail


@dc.dataclass(frozen=True)
class DecodedInstr:
    opinfo: OpInfo
    oparg: int
    stack_depth: int    # number of live operand-stack slots BEFORE this instruction


@dc.dataclass(frozen=True)
class DecodedCode:
    instrs: tuple[DecodedInstr, ...]
    stacksize: int      # max operand-stack depth (co_stacksize)

    # NB: the operand stack lives at localsplus[nlocalsplus + depth]; the lowerer supplies nlocalsplus from CodeInfo
    # (it is C-internal, not a Python-level code attribute), so the front-end stays pure decode.


def _is_instrumented(code: types.CodeType) -> bool:
    if sys.gettrace() is not None or sys.getprofile() is not None:
        return True
    mon = sys.monitoring
    try:
        for tool in range(6):  # the six reserved monitoring tool ids
            if mon.get_events(tool) or mon.get_local_events(tool, code):
                return True
    except (ValueError, TypeError):  # be conservative if the API surprises us
        return True
    return False


def decode(code: types.CodeType, *, refuse_instrumented: bool = True) -> DecodedCode:
    # refuse_instrumented=False lets the codegen run under a debugger's trace function (for stepping through the
    # compiler); the production path keeps it True and fails closed.
    if refuse_instrumented and _is_instrumented(code):
        raise UnsupportedError('instrumented', 'tracing/profiling/monitoring is active; refusing (fail closed)')
    if code.co_exceptiontable:
        raise UnsupportedError('exception_table', 'code has an exception table; v1 does not model exceptions')

    instrs: list[DecodedInstr] = []
    depth = 0
    seen_terminator = False
    for ins in dis.get_instructions(code):
        op = ins.opname
        if op == 'EXTENDED_ARG' or op in _SKIP:
            continue
        if seen_terminator:
            raise UnsupportedError('after_terminator', f'instruction {op} after a terminator; v1 is single-path')

        opinfo = OP_INFO_BY_NAME.get(op)
        if opinfo is None:
            raise UnsupportedError('unsupported_op', f'unsupported opcode {op}')
        if len(opinfo.inputs) > depth:
            raise UnsupportedError('stack_underflow', f'{op} needs {len(opinfo.inputs)} inputs at depth {depth}')

        instrs.append(DecodedInstr(opinfo, ins.arg or 0, depth))
        depth = depth - len(opinfo.inputs) + len(opinfo.outputs)
        seen_terminator = opinfo.terminator

    if not instrs or not instrs[-1].opinfo.terminator:
        raise UnsupportedError('no_terminator', 'v1 requires a single straight-line path ending in a terminator')

    return DecodedCode(tuple(instrs), code.co_stacksize)
