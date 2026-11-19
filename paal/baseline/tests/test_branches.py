"""
End-to-end branch/loop tests through the real JIT (install -> hot -> background compile -> native execution), plus the
refcount regression that guards frame teardown. These run on any arch with a native backend (arm64 and amd64), since
the pipeline above the pyqbe target flip is arch-neutral.
"""
import gc
import os
import pathlib
import subprocess
import sys
import textwrap

import pytest

from ... import compile_under_instrumentation
from ... import get_code_state
from ... import install
from ... import shutdown
from ...testing import native_backend as _native
from ...testing import wait_compiled as _wait_ready


##


@compile_under_instrumentation
def _choose(x):  # noqa: ANN001, ANN202
    if x:
        y = 1
    else:
        y = 2
    return y


@compile_under_instrumentation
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

    install(threshold=1, call_stats=True)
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

    install(threshold=1, call_stats=True)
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

    install(threshold=1, call_stats=True)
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

    install(threshold=1, call_stats=True)
    try:
        _sum_to(3)
        assert _wait_ready(_sum_to) == 'READY'

        with pytest.raises(RuntimeError, match='cmp boom'):
            _sum_to(BadCmp())
        assert _sum_to(10) == 45
    finally:
        shutdown()


# The subprocess compiles a genuinely-unbounded native loop, arms a SIGINT after a short delay, and exits 0 only if
# KeyboardInterrupt escapes the loop (i.e. JUMP_BACKWARD's periodic check serviced it). Run out-of-process with a hard
# timeout so a regression to non-interruptible loops fails fast instead of hanging the suite.
_INTERRUPT_SCRIPT = textwrap.dedent(
    """
    import signal, threading, time, sys
    from paal import install, shutdown, get_code_state

    # (the interpreter's own handler, whatever was inherited: a process started in the background of a script has
    # SIGINT ignored, its children too, and Python then installs no handler - the loop would spin for a reason
    # that has nothing to do with it)
    signal.signal(signal.SIGINT, signal.default_int_handler)

    def spin(n):
        i = 0
        while i < n:
            i = i + 1
        return i

    def wait(f, t=10.0):
        d = time.monotonic() + t
        s = get_code_state(f)
        while s['state'] not in ('READY', 'FAILED') and time.monotonic() < d:
            time.sleep(0.01); s = get_code_state(f)
        return s['state']

    # A realistic threshold so only the *hot* target crosses it - threshold=1 would queue every once-called startup
    # function (all of threading's internals) ahead of spin and clog the cold-start compile queue.
    install(threshold=50, call_stats=True)
    try:
        for _ in range(60):
            spin(3)
        if wait(spin) != 'READY':
            sys.exit(2)
        threading.Timer(0.4, lambda: signal.raise_signal(signal.SIGINT)).start()
        try:
            spin(10 ** 18)            # unbounded in native code; only an interrupt escapes it
            sys.exit(1)               # loop returned -> was NOT interrupted -> fail
        except KeyboardInterrupt:
            sys.exit(0)               # interrupted -> pass
    finally:
        shutdown()
    """,
)


def test_hot_loop_is_interruptible() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    if not hasattr(__import__('signal'), 'SIGINT'):
        pytest.skip('no SIGINT on this platform')

    repo_root = pathlib.Path(__file__).resolve().parents[3]
    try:
        proc = subprocess.run(
            [sys.executable, '-c', _INTERRUPT_SCRIPT],
            cwd=os.fspath(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise AssertionError(
            'hot native loop never returned - it is not interruptible (deadlocked the subprocess)',
        ) from None

    assert proc.returncode == 0, (
        f'interrupt subprocess failed rc={proc.returncode}\nstdout={proc.stdout}\nstderr={proc.stderr}'
    )


def test_native_frames_do_not_leak_locals() -> None:
    # Regression: the JIT must tear the frame down like the default evaluator (clear locals, decref code, pop frame).
    # Without it every local - arguments included - leaks. We assert real finalization, not just refcount arithmetic.
    if not _native():
        pytest.skip('no native backend for this arch')

    finalized: list[int] = []

    class Tracked:
        def __del__(self) -> None:
            finalized.append(1)

    install(threshold=1, call_stats=True)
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
