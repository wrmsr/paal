"""
Deopt to the interpreter (the fall-back-to-ceval escape hatch). At any chosen bytecode offset the JIT materializes the
frame - localsplus holds locals + the operand stack, frame->stackpointer at the live depth, frame->instr_ptr at the
offset - and hands it to _PyEval_EvalFrameDefault, which resumes it from there. Because the baseline is
eager-localsplus, every instruction boundary is a valid ceval resume point.

This is the mechanism the optimizing tier will emit at guard-fail points to bail to the interpreter. The tests drive it
directly: compile a function with a `deopt_at` offset, attach the machine code by hand, and check that the JIT-run
prefix plus the ceval-resumed remainder produce exactly the interpreter's result - across live operand stacks, loops,
and exceptions.
"""
import dis

import pytest

from .. import _rt
from .. import install
from .. import shutdown
from ..bytecode.decoding import decode
from ..codeinfo import CodeInfo
from ..cpy.pipeline import legalize
from ..mir.backend import assemble
from ..rote.lowering import lower
from ..symbols import SymbolTable
from ..targets import get_native_target
from ..testing import drive_to_optimized
from ..testing import recursion_limit
from ..testing import wait_compiled


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _binop_offsets(fn):  # noqa: ANN001, ANN202
    return [i.offset for i in dis.get_instructions(fn) if i.opname == 'BINARY_OP']


class _Attached:
    # install the runtime (hook active, auto-compile effectively off) and attach a deopt-compiled version of fn.
    def __init__(self, fn, deopt_at):  # noqa: ANN001, ANN204
        self._fn = fn
        self._deopt_at = frozenset(deopt_at)

    def __enter__(self):  # noqa: ANN204
        code = self._fn.__code__
        ci = CodeInfo.from_raw(_rt.get_code_info(code))
        helpers = SymbolTable(_rt.get_helper_addrs())
        decoded = decode(code, refuse_instrumented=False)
        ir = lower(
            decoded,
            nlocalsplus=ci.nlocalsplus,
            helpers=helpers,
            consts=code.co_consts,
            names=code.co_names,
            deopt_at=self._deopt_at,
        )
        mir = legalize(ir, helpers, inline_refcounts=False)
        machine = assemble(mir, get_native_target().arch)
        mem = _rt.CodeMemory(len(machine))
        mem.write(0, machine)
        mem.make_executable()
        _rt.install(threshold=10 ** 9)
        _rt.attach_code(code, mem, 0, {})
        return self._fn

    def __exit__(self, *exc) -> None:  # noqa: ANN002
        _rt.uninstall()


def test_deopt_straight_line() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f(a, b):  # noqa: ANN001, ANN202
        x = a + b       # JIT
        y = x * 2       # deopt here -> ceval
        z = y - 1
        return z

    off = _binop_offsets(f)[1]  # the x * 2 op
    with _Attached(f, {off}) as jf:
        assert jf(3, 4) == 13
        assert jf(10, 20) == 59


def test_deopt_with_live_operand_stack() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    # deopt at the *second* BINARY_OP inside one expression, so an operand (a+b) is live on the stack at the boundary.
    def f(a, b, c):  # noqa: ANN001, ANN202
        return (a + b) + (b * c)

    offs = _binop_offsets(f)
    for off in offs:  # deopt at each binop position -> every boundary must resume correctly
        with _Attached(f, {off}) as jf:
            assert jf(2, 3, 4) == (2 + 3) + (3 * 4)
            assert jf(10, 1, 7) == (10 + 1) + (1 * 7)


def test_deopt_in_loop_body() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f(n):  # noqa: ANN001, ANN202
        s = 0
        for i in range(n):
            s = s + i * i   # deopt mid-loop -> ceval finishes the loop
        return s

    off = _binop_offsets(f)[0]  # a binop in the loop body
    with _Attached(f, {off}) as jf:
        assert jf(10) == sum(i * i for i in range(10))
        assert jf(0) == 0


def test_deopt_then_exception_propagates() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f(a, b):  # noqa: ANN001, ANN202
        x = a + b
        return x / b   # deopt here; ceval does the divide (which raises on b == 0)

    off = _binop_offsets(f)[-1]
    with _Attached(f, {off}) as jf:
        assert jf(6, 2) == 4.0
        with pytest.raises(ZeroDivisionError):
            jf(6, 0)


def test_deopt_keeps_recursion_depth_balanced() -> None:
    # The hook takes a Python-depth recursion count for a frame entering native code, and ceval takes its own when it
    # resumes a deopted frame - so the sentinel hand-off must release the hook's count first. Otherwise every deopting
    # frame counts twice and the reachable recursion depth halves. Here every level enters native, deopts mid-
    # expression, and recurses from ceval: the depth reached must be exactly the interpreter's.
    if not _native():
        pytest.skip('no native backend for this arch')

    def probe(n):  # noqa: ANN001, ANN202
        try:
            return probe(n + 1)  # deopt at the `n + 1`, with the callee already on the operand stack
        except RecursionError:
            return n

    with recursion_limit(1000):  # a known limit, so the Python-depth count is what binds (see testing.recursion_limit)
        expected = probe(0)
        with _Attached(probe, {_binop_offsets(probe)[0]}) as jf:
            for _ in range(3):
                assert jf(0) == expected


def test_callee_deopt_keeps_caller_frame_chain() -> None:
    # docs/32: the sentinel hand-off must unwind tstate->current_frame to the caller BEFORE delegating to ceval.
    # ceval's entry pushes a C-stack entry frame whose `previous` captures current_frame and restores it on exit -
    # so leaving the deopting frame current had ceval restore current_frame to the frame it had just cleared and
    # popped. An interpreted caller re-sets current_frame right after the call, masking it; a JITTED caller does
    # not, so its own later NULL-path traceback materialization (or a GC frame scan) dereferenced the dangling
    # frame. Found as a segfault by the inline-specialization differential fuzz.
    if not _native():
        pytest.skip('no native backend for this arch')

    def callee(a, b):  # noqa: ANN001, ANN202
        return a + b

    def caller(o):  # noqa: ANN001, ANN202
        v = callee(o, o)   # a float o deopts the int-specialized callee to ceval mid-call
        return v / 0       # then the caller raises: its hook NULL path materializes the (must-be-live) frame chain

    install(threshold=1)
    try:
        drive_to_optimized(callee, 1, 2)
        for _ in range(5):
            with pytest.raises(ZeroDivisionError):
                caller(1)
        assert wait_compiled(caller) == 'READY'  # the caller runs native from here

        # the callee guard-misses (float vs its int training) and deopts to ceval; the caller then raises. The
        # exception must propagate with an intact frame chain - pre-fix this was a use-after-free segfault.
        for _ in range(5):
            with pytest.raises(ZeroDivisionError):
                caller(2.5)
    finally:
        shutdown()
