"""
End-to-end coverage for closures - nested functions and lambdas, which drive the cell-variable ops MAKE_CELL,
COPY_FREE_VARS, LOAD_DEREF, STORE_DEREF, plus MAKE_FUNCTION and SET_FUNCTION_ATTRIBUTE. These co-occur heavily in real
code (a census of paal's own source flagged them as the single biggest cluster of blockers).
"""
import pytest

from ... import compile_under_instrumentation
from ... import install
from ... import shutdown
from ...testing import native_backend as _native
from ...testing import wait_compiled as _wait


##


@compile_under_instrumentation
def _make_adder(n):  # noqa: ANN001, ANN202
    def add(x):  # MAKE_CELL(n) + MAKE_FUNCTION + SET_FUNCTION_ATTRIBUTE(closure) + BUILD_TUPLE
        return x + n
    return add


@compile_under_instrumentation
def _add_body(x):  # noqa: ANN001, ANN202
    # the inner function's body: COPY_FREE_VARS + LOAD_DEREF(n)
    return x + _N


@compile_under_instrumentation
def _counter():  # noqa: ANN202
    c = 0

    def inc():           # nonlocal -> STORE_DEREF / LOAD_DEREF on the cell
        nonlocal c
        c += 1
        return c

    return inc


@compile_under_instrumentation
def _doubled(xs):  # noqa: ANN001, ANN202
    return list(map(lambda v: v * 2, xs))   # noqa: C417  (the lambda is the point: MAKE_FUNCTION)


_N = 100  # a stand-in free variable for _add_body


def test_closures_run_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        for _ in range(3):
            _make_adder(1)(1)
            _counter()()
            _doubled([1])
        for f in (_make_adder, _counter, _doubled):
            assert _wait(f) == 'READY', f.__name__

        add5 = _make_adder(5)
        assert add5(10) == 15 and add5(0) == 5     # free variable captured

        inc = _counter()
        assert (inc(), inc(), inc()) == (1, 2, 3)  # mutable cell via nonlocal
        inc2 = _counter()
        assert inc2() == 1                         # independent cell

        assert _doubled([1, 2, 3]) == [2, 4, 6]    # lambda over map
    finally:
        shutdown()
