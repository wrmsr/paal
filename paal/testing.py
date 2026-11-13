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


@contextlib.contextmanager
def jit_session(**install_kwargs: ta.Any) -> ta.Iterator[None]:
    """
    install(**install_kwargs) for a block, shutdown() after. Use it in the test BODY, not a pytest fixture: a fixture
    installs before pytest's own setup/report machinery runs, and at threshold=1 every pytest internal it touches queues
    a ~0.25 s compile ahead of the code under test - a 45 s test instead of an 8 s one.
    """

    from . import install  # noqa: PLC0415
    from . import shutdown  # noqa: PLC0415

    install(**install_kwargs)
    try:
        yield
    finally:
        shutdown()


def drive_to_optimized(fn: ta.Callable[..., ta.Any], *args: ta.Any, timeout: float = 60.0) -> ta.Mapping[str, ta.Any]:
    """
    Call fn(*args) until the optimizing tier's compile is attached (metadata kind 'optimized'); return its metadata.
    Exceptions from fn are swallowed (a case may raise by design). Raises AssertionError on timeout.
    """

    from . import get_compiled_metadata  # noqa: PLC0415
    from .api import get_default_engine  # noqa: PLC0415

    if (engine := get_default_engine()) is not None:
        # the suite is being run under another engine (--engine): "optimized" is that engine's code, given the calls
        # and the quiet it needs to have compiled what it is going to
        return _drive_engine(fn, args, engine, timeout)

    deadline = time.monotonic() + timeout
    while True:
        md = get_compiled_metadata(fn)
        if md is not None and md.get('kind') == 'optimized':
            return md
        if time.monotonic() > deadline:
            raise AssertionError(f'{getattr(fn, "__name__", fn)} never reached the optimizing tier: {md}')
        for _ in range(20):
            try:
                fn(*args)
            except Exception:  # noqa: BLE001, S110
                pass
        time.sleep(0.005)


def _drive_engine(
        fn: ta.Callable[..., ta.Any],
        args: ta.Sequence[ta.Any],
        engine: str,
        timeout: float,
) -> ta.Mapping[str, ta.Any]:
    from . import get_compiled_metadata  # noqa: PLC0415

    deadline = time.monotonic() + timeout
    rounds = 0
    while True:
        md = get_compiled_metadata(fn)
        if md is not None and md.get('kind') == engine and rounds >= 3:
            return md
        if time.monotonic() > deadline:
            raise AssertionError(f'{getattr(fn, "__name__", fn)} never compiled under the {engine} engine: {md}')
        for _ in range(50):
            try:
                fn(*args)
            except Exception:  # noqa: BLE001, S110
                pass
        wait_jit_idle(timeout=max(0.1, deadline - time.monotonic()))
        if md is not None and md.get('kind') == engine:
            rounds += 1
