"""
End-to-end tests for `for` loops (the iterator protocol: GET_ITER / FOR_ITER / POP_ITER) through the real JIT, including
the FOR_ITER interruptibility path run out-of-process so a regression fails fast rather than hanging.
"""
import gc
import os
import pathlib
import subprocess
import sys
import textwrap

import pytest

from ... import compile_under_instrumentation
from ... import install
from ... import shutdown
from ...testing import native_backend as _native
from ...testing import wait_compiled as _wait


##


@compile_under_instrumentation
def _total(xs):  # noqa: ANN001, ANN202
    s = 0
    for x in xs:
        s = s + x
    return s


@compile_under_instrumentation
def _count(xs):  # noqa: ANN001, ANN202
    n = 0
    for _ in xs:
        n = n + 1
    return n


def test_for_loop_over_various_iterables() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        assert _total([1, 2, 3]) == 6
        assert _count('abc') == 3
        assert _wait(_total) == 'READY'
        assert _wait(_count) == 'READY'

        assert _total([1, 2, 3, 4, 5]) == 15
        assert _total(range(100)) == 4950        # range iterator
        assert _total((10, 20, 30)) == 60        # tuple
        assert _total([]) == 0                   # empty: immediate exhaustion
        assert _count('hello world') == 11       # string iterator
        assert _count(range(1000)) == 1000
    finally:
        shutdown()


def test_for_loop_iterator_errors_propagate() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    class Boom:
        def __iter__(self):  # noqa: ANN204
            return self

        def __next__(self):  # noqa: ANN204
            raise RuntimeError('iter boom')

    install(threshold=1)
    try:
        _total([1])
        assert _wait(_total) == 'READY'

        with pytest.raises(RuntimeError, match='iter boom'):
            _total(Boom())
        with pytest.raises(TypeError):
            _total(42)  # not iterable
        assert _total([7, 8]) == 15  # healthy afterward
    finally:
        shutdown()


def test_for_loop_does_not_leak() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    finalized: list[int] = []

    class Tracked:
        def __del__(self) -> None:
            finalized.append(1)

    install(threshold=1)
    try:
        _count([0])
        assert _wait(_count) == 'READY'
        # every iterated element, plus the transient list and iterator, must be released
        for _ in range(500):
            items = [Tracked(), Tracked(), Tracked()]
            assert _count(items) == 3
            del items
        gc.collect()
        assert len(finalized) == 1500, f'leaked {1500 - len(finalized)} iterated objects'
    finally:
        shutdown()


# A for-loop over an unbounded iterator must remain interruptible - FOR_ITER falls through to a JUMP_BACKWARD whose
# periodic check services signals. Run out-of-process with a hard timeout so a regression fails fast, not hangs.
_LOOP_INTERRUPT_SCRIPT = textwrap.dedent(
    """
    import itertools, signal, threading, time, sys
    from paal import install, shutdown, get_code_state

    # (the interpreter's own handler, whatever was inherited: a process started in the background of a script has
    # SIGINT ignored, its children too, and Python then installs no handler - the loop would spin for a reason
    # that has nothing to do with it)
    signal.signal(signal.SIGINT, signal.default_int_handler)

    def drain(it):
        n = 0
        for _ in it:
            n = n + 1
        return n

    def wait(f, t=10.0):
        d = time.monotonic() + t
        s = get_code_state(f)
        while s['state'] not in ('READY', 'FAILED') and time.monotonic() < d:
            time.sleep(0.01); s = get_code_state(f)
        return s['state']

    # A realistic threshold so only the *hot* target crosses it - threshold=1 would queue every once-called startup
    # function (all of threading's internals) ahead of drain and clog the cold-start compile queue.
    install(threshold=50)
    try:
        for _ in range(60):
            drain([0])
        if wait(drain) != 'READY':
            sys.exit(2)
        threading.Timer(0.4, lambda: signal.raise_signal(signal.SIGINT)).start()
        try:
            drain(itertools.count())
            sys.exit(1)
        except KeyboardInterrupt:
            sys.exit(0)
    finally:
        shutdown()
    """,
)


def test_infinite_for_loop_is_interruptible() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    repo_root = pathlib.Path(__file__).resolve().parents[3]
    try:
        proc = subprocess.run(
            [sys.executable, '-c', _LOOP_INTERRUPT_SCRIPT],
            cwd=os.fspath(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise AssertionError('infinite for-loop never returned - it is not interruptible') from None

    assert proc.returncode == 0, (
        f'interrupt subprocess failed rc={proc.returncode}\nstdout={proc.stdout}\nstderr={proc.stderr}'
    )
