"""
End-to-end tests for inlined comprehensions - the first code shape that exercises the exception machinery. A
comprehension's bytecode carries an exception table: the loop variable is saved (LOAD_FAST_AND_CLEAR) and, on any error
inside the loop, a handler restores it and re-raises (RERAISE). So these tests cover both the happy path and, crucially,
that an exception raised mid-iteration routes through the landing pad + handler and propagates correctly.
"""
import time

import pytest

from ... import _rt
from ... import get_code_state
from ... import install
from ... import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _wait(fn: object, timeout: float = 3.0) -> str:
    deadline = time.monotonic() + timeout
    state = get_code_state(fn)
    while state['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.01)
        state = get_code_state(fn)
    return state['state']


def _listc(xs):  # noqa: ANN001, ANN202
    return [x + 1 for x in xs]


def _setc(xs):  # noqa: ANN001, ANN202
    return {x * 2 for x in xs}


def _dictc(xs):  # noqa: ANN001, ANN202
    return {x: x + 1 for x in xs}


def _div(xs):  # noqa: ANN001, ANN202
    return [10 // x for x in xs]  # ZeroDivisionError when x == 0, raised inside the protected loop body


def test_comprehensions_run_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        for f in (_listc, _setc, _dictc):
            f([1])
        for f in (_listc, _setc, _dictc):
            assert _wait(f) == 'READY', f.__name__

        assert _listc([1, 2, 3]) == [2, 3, 4]
        assert _listc([]) == []
        assert _setc([1, 2, 3]) == {2, 4, 6}
        assert _dictc([1, 2]) == {1: 2, 2: 3}
    finally:
        shutdown()


def test_comprehension_exception_propagates() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        _div([1])
        assert _wait(_div) == 'READY'

        assert _div([1, 2, 5]) == [10, 5, 2]                 # happy path
        with pytest.raises(ZeroDivisionError):
            _div([1, 2, 0, 4])                               # error mid-iteration -> handler -> RERAISE -> propagate
        assert _div([2, 2]) == [5, 5]                        # healthy after the exception

        # an exception raised by a callee (a builtin, via CALL) inside the comprehension also unwinds correctly
        viacall([1])
        assert _wait(viacall) == 'READY'
        assert viacall(['1', '2', '10']) == [1, 2, 10]
        with pytest.raises(ValueError, match='invalid literal'):
            viacall(['1', 'x', '3'])                         # int('x') raises inside the loop body
    finally:
        shutdown()


def viacall(xs):  # noqa: ANN001, ANN202
    return [int(x) for x in xs]  # CALL to the int builtin, which raises ValueError on a bad string
