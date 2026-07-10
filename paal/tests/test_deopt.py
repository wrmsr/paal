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
from ..baseline.codegen import codegen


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
        cg = codegen(self._fn.__code__, deopt_at=self._deopt_at)
        mem = _rt.CodeMemory(len(cg.code))
        mem.write(0, cg.code)
        mem.make_executable()
        _rt.install(threshold=10 ** 9)
        _rt.attach_code(self._fn.__code__, mem, 0, {})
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
