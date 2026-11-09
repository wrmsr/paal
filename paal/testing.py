"""
Shared helpers for the JIT end-to-end tests.

Every baseline e2e test needs the same two things: a "does this arch have a native backend" gate, and a way to wait for
a function to finish compiling. Both live here so the tests don't each re-roll them. The compile-wait disables its
timeout under instrumentation (a tracer/profiler/monitor - i.e. a debugger) so that single-stepping the JIT compiler
never makes the wait give up early. The JIT-fodder functions the tests compile carry @compile_under_instrumentation so
they are jitted even while a debugger's trace function is active.
"""
import contextlib
import math
import sys
import time
import typing as ta

from . import _rt
from . import get_code_state


##


def native_backend() -> bool:
    """True when this arch has a baseline backend (arm64 / amd64); e2e tests skip otherwise."""

    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def instrumented() -> bool:
    """True when a tracer/profiler/monitor is active (e.g. a debugger). Compile waits should not time out then."""

    if sys.gettrace() is not None or sys.getprofile() is not None:
        return True
    mon = sys.monitoring
    return any(mon.get_events(t) for t in range(6))  # the six reserved monitoring tool ids


def wait_compiled(fn: ta.Any, *, timeout: float = 60.0) -> str:
    """
    Poll `fn`'s compile state until READY or FAILED, returning it. The default timeout is generous because the very
    first compile in a process pays a one-time cold start (lazily importing the pyqbe/pyasm backend), and under
    pytest-xdist every worker's JIT thread competes for the CPU - it returns as soon as the state settles, so a long
    timeout costs nothing. Under instrumentation the timeout is disabled, so single-stepping the compiler in a debugger
    never gives up early.
    """

    deadline = time.monotonic() + (math.inf if instrumented() else timeout)
    state = get_code_state(fn)
    while state['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.01)
        state = get_code_state(fn)
    return state['state']


def wait_jit_idle(*, timeout: float = 60.0) -> bool:
    """
    Wait until the JIT thread has nothing queued and nothing in progress (seen twice in a row, so a request queued by
    the poll loop's own first run is caught). For measurements: a compile running concurrently allocates heavily, and
    under free threading the GC it drives stops every thread - timing taken meanwhile is skewed. True if idle in time.
    """

    from .runtime import is_runtime_idle  # deferred: the runtime module imports the compiler stack

    deadline = time.monotonic() + timeout
    calm = 0
    while time.monotonic() < deadline:
        calm = calm + 1 if is_runtime_idle() else 0
        if calm >= 2:
            return True
        time.sleep(0.02)
    return False


@contextlib.contextmanager
def recursion_limit(limit: int) -> ta.Iterator[None]:
    """
    Pin sys.getrecursionlimit() for a block, restoring the previous limit after. Tests that compare recursion depths
    need a known Python limit: other suites raise it session-wide (pyqbe's conftest sets 100000), and past a few
    thousand levels the machine-stack guard - not the Python-depth count - is what stops a recursion.
    """

    prev = sys.getrecursionlimit()
    sys.setrecursionlimit(limit)
    try:
        yield
    finally:
        sys.setrecursionlimit(prev)
