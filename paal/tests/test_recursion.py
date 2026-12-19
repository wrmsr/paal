"""
Recursion limits through jitted frames. The eval-frame hook enters native code in place of _PyEval_EvalFrameDefault, so
it must apply the two recursion guards ceval applies on entry - the machine-stack check and the Python-depth count - or
a jitted function recursing into itself never hits the recursion limit and runs the C stack out (a segfault, not a
RecursionError). The depth count must also balance on every exit, or the reachable depth drifts across calls.
"""
import os.path
import subprocess
import sys
import textwrap

import pytest

from .. import compile_under_instrumentation
from .. import get_code_state
from .. import install
from .. import shutdown
from ..testing import native_backend
from ..testing import recursion_limit
from ..testing import wait_compiled


##


@compile_under_instrumentation
def _probe(n):  # noqa: ANN001, ANN202
    # how deep recursion gets before RecursionError, measured from the caller's depth
    try:
        return _probe(n + 1)
    except RecursionError:
        return n


def test_jitted_recursion_reaches_interpreter_depth() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    # A pinned, modest limit, so the Python-depth count is what stops the probe in both modes. (Under a large limit
    # the jitted probe legitimately stops sooner: a jitted level uses machine stack, an interpreted one does not, so the
    # machine-stack guard binds first - test_runaway_jitted_recursion_raises covers that guard.)
    with recursion_limit(1000):
        expected = _probe(0)  # the interpreter's answer, from this same call depth

        install(threshold=50, call_stats=True)
        try:
            _probe(0)  # ~1000 calls in one go: crosses the threshold
            assert wait_compiled(_probe) == 'READY'

            # repeated: the hook's depth count must balance across both normal returns and RecursionError unwinds, or
            # the reachable depth would shrink (or grow) run over run
            for _ in range(3):
                before = get_code_state(_probe)['native_calls']
                assert _probe(0) == expected
                assert get_code_state(_probe)['native_calls'] - before >= expected  # every level really ran native
        finally:
            shutdown()


# Runaway recursion must raise the interpreter's RecursionError, not crash. Out-of-process so that a regression (a
# segfault) fails this test instead of taking the whole suite down with it.
_RUNAWAY_SCRIPT = textwrap.dedent(
    """
    import sys, time
    from paal import install, shutdown, get_code_state

    def dive(n):
        return dive(n - 1) if n else 0     # a negative n never reaches the base case

    def wait(f, t=10.0):
        d = time.monotonic() + t
        s = get_code_state(f)
        while s['state'] not in ('READY', 'FAILED') and time.monotonic() < d:
            time.sleep(0.01); s = get_code_state(f)
        return s['state']

    sys.setrecursionlimit(1000)
    install(threshold=50, call_stats=True)
    try:
        for _ in range(60):
            dive(3)
        if wait(dive) != 'READY':
            sys.exit(2)

        # the Python-depth count stops it
        for _ in range(3):
            try:
                dive(-1)
                sys.exit(3)
            except RecursionError as e:
                if str(e) != 'maximum recursion depth exceeded':
                    print(repr(e))
                    sys.exit(4)
        if dive(500) != 0:                 # still healthy: deep-but-legal recursion still fits
            sys.exit(5)
        if get_code_state(dive)['native_calls'] < 3000:
            sys.exit(6)                    # the runaways must have run native, not in the interpreter

        # a limit far beyond what the machine stack can hold: only the machine-stack guard can stop it now
        sys.setrecursionlimit(10 ** 7)
        for _ in range(3):
            try:
                dive(-1)
                sys.exit(7)
            except RecursionError as e:
                if not str(e).startswith('Stack overflow'):
                    print(repr(e))
                    sys.exit(8)
        sys.setrecursionlimit(1000)
        if dive(500) != 0:
            sys.exit(9)
    finally:
        shutdown()
    """,
)

_RUNAWAY_EXITS = frozendict({
    2: 'dive never compiled',
    3: 'runaway recursion returned',
    4: 'wrong RecursionError message',
    5: 'legal recursion failed after the runaways',
    6: 'runaway recursion did not run native',
    7: 'runaway recursion returned under a huge limit',
    8: 'expected the machine-stack RecursionError under a huge limit',
    9: 'legal recursion failed after the stack-overflow runaways',
})


def test_runaway_jitted_recursion_raises() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    try:
        proc = subprocess.run(  # noqa: S603
            [sys.executable, '-c', _RUNAWAY_SCRIPT],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise AssertionError('runaway recursion subprocess hung') from None

    assert proc.returncode == 0, (
        f'runaway recursion subprocess failed rc={proc.returncode} '
        f'({_RUNAWAY_EXITS.get(proc.returncode, "crashed")})\nstdout={proc.stdout}\nstderr={proc.stderr}'
    )
