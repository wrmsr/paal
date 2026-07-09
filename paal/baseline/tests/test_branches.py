"""
End-to-end branch/loop tests through the real JIT (install -> hot -> background compile -> native execution), plus the
refcount regression that guards frame teardown. These run on any arch with a native backend (arm64 and amd64), since
the pipeline above the pyqbe target flip is arch-neutral.
"""
import gc
import time

import pytest

from ... import _rt
from ... import get_code_state
from ... import install
from ... import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _wait_ready(fn: object, timeout: float = 3.0) -> str:
    deadline = time.monotonic() + timeout
    state = get_code_state(fn)
    while state['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.01)
        state = get_code_state(fn)
    return state['state']


def _choose(x):  # noqa: ANN001, ANN202
    if x:
        y = 1
    else:
        y = 2
    return y


def _sum_to(n):  # noqa: ANN001, ANN202
    i = 0
    acc = 0
    while i < n:
        acc = acc + i
        i = i + 1
    return acc


def test_if_else_runs_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        assert _choose(1) == 1
        assert _wait_ready(_choose) == 'READY'

        # truthiness (TO_BOOL) covers ints, strings, containers and None on the native path
        for value, expected in [(1, 1), (0, 2), ('x', 1), ('', 2), ([1], 1), ([], 2), (None, 2), (3.5, 1)]:
            assert _choose(value) == expected, value
        assert get_code_state(_choose)['native_calls'] >= 8
    finally:
        shutdown()


def test_while_loop_runs_native() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        assert _sum_to(5) == 10
        assert _wait_ready(_sum_to) == 'READY'

        # exercises COMPARE_OP, POP_JUMP_IF_FALSE, the JUMP_BACKWARD backedge and STORE_FAST_LOAD_FAST across many iters
        for n, expected in [(0, 0), (1, 0), (5, 10), (10, 45), (100, 4950), (1000, 499500)]:
            assert _sum_to(n) == expected, n
    finally:
        shutdown()


def test_to_bool_exception_propagates() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    class BadBool:
        def __bool__(self):
            raise ValueError('boom')

    install(threshold=1)
    try:
        _choose(1)
        assert _wait_ready(_choose) == 'READY'

        for _ in range(5):
            with pytest.raises(ValueError, match='boom'):
                _choose(BadBool())
        assert _choose(1) == 1  # still healthy after the exception
    finally:
        shutdown()


def test_compare_op_exception_propagates() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    class BadCmp:
        def __gt__(self, other):  # `i < n` dispatches to n.__gt__(i)
            raise RuntimeError('cmp boom')

    install(threshold=1)
    try:
        _sum_to(3)
        assert _wait_ready(_sum_to) == 'READY'

        with pytest.raises(RuntimeError, match='cmp boom'):
            _sum_to(BadCmp())
        assert _sum_to(10) == 45
    finally:
        shutdown()


def test_native_frames_do_not_leak_locals() -> None:
    # Regression: the JIT must tear the frame down like the default evaluator (clear locals, decref code, pop frame).
    # Without it every local - arguments included - leaks. We assert real finalization, not just refcount arithmetic.
    if not _native():
        pytest.skip('no native backend for this arch')

    finalized: list[int] = []

    class Tracked:
        def __del__(self) -> None:
            finalized.append(1)

    install(threshold=1)
    try:
        _choose(object())
        _sum_to(1)
        assert _wait_ready(_choose) == 'READY'
        assert _wait_ready(_sum_to) == 'READY'

        for _ in range(500):
            t = Tracked()
            _choose(t)          # borrows the arg (LOAD_FAST_BORROW): only the frame's local ref keeps it alive
            del t
        gc.collect()

        assert len(finalized) == 500, f'leaked {500 - len(finalized)} frames worth of locals'
    finally:
        shutdown()
