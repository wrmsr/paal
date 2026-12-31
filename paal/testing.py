"""
Shared helpers for the JIT end-to-end tests.

Every baseline e2e test needs the same two things: a "does this arch have a native backend" gate, and a way to wait for
a function to finish compiling. Both live here so the tests don't each re-roll them. The compile-wait disables its
timeout under instrumentation (a tracer/profiler/monitor - i.e. a debugger) so that single-stepping the JIT compiler
never makes the wait give up early. The JIT-fodder functions the tests compile carry @compile_under_instrumentation so
they are jitted even while a debugger's trace function is active.
"""
import contextlib
import importlib
import math
import sys
import time
import typing as ta

from . import _rt
from . import get_code_state


##


_BUILD_INFO = _rt.get_build_info()
_SANITIZER_TIMEOUT_SCALE = (
    4.0
    if (_BUILD_INFO['asan'] or _BUILD_INFO['tsan'] or _BUILD_INFO.get('ubsan'))
    else 1.0
)


def _default_timeout(timeout: float | None, base: float = 60.0) -> float:
    return base * _SANITIZER_TIMEOUT_SCALE if timeout is None else timeout


def native_backend() -> bool:
    """True when this arch has a baseline backend (arm64 / amd64); e2e tests skip otherwise."""

    return _BUILD_INFO['machine'] in ('arm64', 'amd64')


def instrumented() -> bool:
    """True when a tracer/profiler/monitor is active (e.g. a debugger). Compile waits should not time out then."""

    if sys.gettrace() is not None or sys.getprofile() is not None:
        return True
    mon = sys.monitoring
    return any(mon.get_events(t) for t in range(6))  # the six reserved monitoring tool ids


def wait_compiled(fn: ta.Any, *, timeout: float | None = None) -> str:
    """
    Poll `fn`'s compile state until READY or FAILED, returning it. The default timeout is generous because the very
    first compile in a process pays a one-time cold start (lazily importing the qbe/asm backend), and under
    pytest-xdist every worker's JIT thread competes for the CPU - it returns as soon as the state settles, so a long
    timeout costs nothing. Under instrumentation the timeout is disabled, so single-stepping the compiler in a debugger
    never gives up early.
    """

    deadline = time.monotonic() + (math.inf if instrumented() else _default_timeout(timeout))
    state = get_code_state(fn)
    while state['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.01)
        state = get_code_state(fn)
    return state['state']


def wait_jit_idle(*, timeout: float | None = None, user_only: bool = False) -> bool:
    """
    Wait until the JIT thread has nothing queued and nothing in progress (seen twice in a row, so a request queued by
    the poll loop's own first run is caught). When `user_only=True`, ignore queued or in-flight `self_accel` compiler
    compiles (and self vectorcall swaps). For measurements: a compile running concurrently allocates heavily, and under
    free threading the GC it drives stops every thread - timing taken meanwhile is skewed. True if idle in time.
    """

    from .runtime import flush_runtime_swaps  # deferred: the runtime module imports the compiler stack
    from .runtime import is_runtime_idle  # deferred: the runtime module imports the compiler stack

    deadline = time.monotonic() + _default_timeout(timeout)
    calm = 0
    while time.monotonic() < deadline:
        if not user_only or _rt.pending_swaps(user_only=True):
            flush_runtime_swaps()
        calm = calm + 1 if is_runtime_idle(user_only=user_only) else 0
        if calm >= 2:
            return True
        time.sleep(0.02)
    return False


def settle_jit(
        run: ta.Callable[[], ta.Any],
        fns: ta.Iterable[ta.Any] = (),
        *,
        passes: int = 40,
        timeout: float | None = None,
) -> bool:
    """
    Call `run` - a batch of the workload - until a whole batch leaves the JIT nothing to do: no compile was asked
    for or made, and none of `fns` handed a frame to the interpreter. True if it came to that within `passes`.

    For a measurement that a compile landing mid-way would spoil - a recompile pins its plan's objects, and the code
    it replaces keeps its own (docs/49), which a count of references taken around it sees as drift. wait_jit_idle
    says the queue is empty now; a function still deopting will fill it again a few calls later (a storm asks for a
    recompile every sixty-four deopts, and takes one recompile per site: docs/53), and on a busy machine each of
    those lands long after any fixed number of warm-up calls. A batch should be more than one storm's worth of
    calls. (A function that deopts by design never settles in this sense: leave it out of `fns`.)
    """

    from .runtime import _RUNTIME  # noqa: PLC0415

    watched = list(fns)
    for pass_idx in range(passes):
        compiles = _RUNTIME.compiles
        deopts = [get_code_state(f)['deopts'] for f in watched]
        # Track every compiled code object with an armed `tier_up_at` before calling `run()`: a driver (`run` itself)
        # or helper sitting at tier='first' (e.g. nc=7 with tier_up_at=8) has a tier-up ticking down that would fire
        # during the caller's measured `run()`, pinning its new plan's objects and causing spurious refcount drift.
        armed = [
            (code, st['native_calls'])
            for code in _RUNTIME.compiled_codes()
            if (st := _rt.get_code_state(code))['tier_up_at'] > 0
        ]
        run()
        rem_passes = max(1, passes - 1 - pass_idx)
        pending_tier_up = any(
            (delta := (st1 := _rt.get_code_state(code))['native_calls'] - nc0) > 0 and
            (tier_up_at := st1['tier_up_at']) > 0 and
            (tier_up_at - st1['native_calls']) <= delta * rem_passes
            for code, nc0 in armed
        )
        wait_jit_idle(timeout=timeout)
        if (
                not pending_tier_up and
                _RUNTIME.compiles == compiles and
                [get_code_state(f)['deopts'] for f in watched] == deopts
        ):
            return True
    return False


@contextlib.contextmanager
def recursion_limit(limit: int) -> ta.Iterator[None]:
    """
    Pin sys.getrecursionlimit() for a block, restoring the previous limit after. Tests that compare recursion depths
    need a known Python limit: other suites raise it session-wide (qbe's conftest sets 100000), and past a few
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
    from .engines import get_engine  # noqa: PLC0415

    profitability = install_kwargs.pop('profitability', False)
    eng_name = install_kwargs.get('engine') or 'hir'
    saved_profit: tuple[ta.Any, ta.Any] | None = None
    if profitability is not None and eng_name == 'hir':
        from .hir.runtime.profitconfig import DEFAULT_PROFITABILITY_CONFIG  # noqa: PLC0415
        from .hir.runtime.profitconfig import DISABLED_PROFITABILITY_CONFIG  # noqa: PLC0415

        eng = get_engine('hir')
        saved_profit = (eng, getattr(eng, 'profitability_config', None))
        setattr(
            eng,
            'profitability_config',
            DEFAULT_PROFITABILITY_CONFIG if profitability else DISABLED_PROFITABILITY_CONFIG,
        )

    install(**install_kwargs)
    try:
        yield
    finally:
        try:
            shutdown()
        finally:
            if saved_profit is not None:
                eng_s, prev_p = saved_profit
                if prev_p is not None:
                    setattr(eng_s, 'profitability_config', prev_p)


def drive_to_optimized(
        fn: ta.Callable[..., ta.Any],
        *args: ta.Any,
        timeout: float | None = None,
) -> ta.Mapping[str, ta.Any]:
    """
    Call fn(*args) until the active engine's optimized compile is attached; return its metadata.
    Exceptions from fn are swallowed (a case may raise by design). Raises AssertionError on timeout.
    """

    from .api import get_default_engine  # noqa: PLC0415
    from .engines import DEFAULT_ENGINE  # noqa: PLC0415
    from .runtime import _RUNTIME  # noqa: PLC0415

    raw = _RUNTIME.last_session_engine or get_default_engine() or DEFAULT_ENGINE
    engine = 'rote' if raw == 'rote' else 'hir'
    return _drive_engine(fn, args, engine, _default_timeout(timeout))


def _drive_engine(
        fn: ta.Callable[..., ta.Any],
        args: ta.Sequence[ta.Any],
        engine: str,
        timeout: float,
) -> ta.Mapping[str, ta.Any]:
    from . import _rt  # noqa: PLC0415
    from . import get_compile_failure  # noqa: PLC0415
    from . import get_compiled_metadata  # noqa: PLC0415
    from .runtime import flush_runtime_swaps  # noqa: PLC0415

    # Keep `_drive_engine` itself interpreted so it never wastes time compiling itself and, in hookless mode,
    # calling `fn(*args)` goes through CPython's `PY_START` callback so `fn->vectorcall` gets queued for swap.
    _rt.disable_code(_drive_engine.__code__)

    deadline = time.monotonic() + timeout
    rounds = 0
    while True:
        md = get_compiled_metadata(fn)
        # (hir: code made from its profile - or first-tier code its next tier refused, which then stays)
        refused = engine == 'hir' and get_compile_failure(fn) is not None
        kinds = (engine, 'hir_first') if refused else (engine,)
        if md is not None and md.get('kind') in kinds and rounds >= 3:
            flush_runtime_swaps()
            return md
        if time.monotonic() > deadline:
            raise AssertionError(f'{getattr(fn, "__name__", fn)} never compiled under the {engine} engine: {md}')
        for _ in range(50):
            try:
                fn(*args)
            except Exception:  # noqa: BLE001, S110
                pass
        wait_jit_idle(timeout=max(0.1, deadline - time.monotonic()))
        flush_runtime_swaps()
        if md is not None and md.get('kind') in kinds:
            rounds += 1


# Keep test-harness polling/driving helpers interpreted so waiting for compiles or reclamation never triggers
# self-compiles, tier-ups, or retirements in the helpers themselves.
for _testing_helper in (
    _default_timeout,
    instrumented,
    wait_compiled,
    wait_jit_idle,
    settle_jit,
    drive_to_optimized,
    _drive_engine,
):
    _rt.disable_code(_testing_helper.__code__)


_FAIL_NOTHING = (1, 1)  # _testcapi.set_nomemory's (start, stop): fail after one request, until the first - never


def keep_allocation_hook_in() -> bool:
    """
    CPython's allocation-failure hook, installed once and never taken out. For a process that will switch it on and
    off beside other threads - call this before there are any (before install()). False without `_testcapi`.

    `_testcapi.set_nomemory(start, stop)` makes allocations fail - every thread's - and CPython's tests switch it on
    and off around a call (support.inject_memory_error_cm; test_bytes, test_str, test_class, test_memoryio,
    test_pickle). On and off is `PyMem_SetAllocator`, three times each way: five words copied into the allocator
    table while other threads call through it. A thread that allocates or frees at that instant can pick up the new
    function with the old context and die in the hook (`hook_ffree`, on a NULL) - with paal installed the compile
    thread is always such a thread, and on a release-built interpreter test_bytes died of it in more than half its
    full-soak runs (docs/68; docs/62 met it first: CAVEATS.md, "Compilation runs on its own thread"). It is
    CPython's race - two plain threads do it - and it is never what a test of the JIT is about.

    The hook decides by three counters, and setting those is all set_nomemory does when the hook is already in. So:
    in from the start, failing nothing, and remove_mem_hooks made to set it back to that. What is asked for is what
    happens - allocations failing between the two calls, in every thread, the compile thread's too - with no table
    swapped under anybody.
    """

    try:
        testcapi: ta.Any = importlib.import_module('_testcapi')
    except ImportError:
        return False
    set_nomemory = testcapi.set_nomemory

    def remove_mem_hooks() -> None:
        # (called while every allocation fails, so nothing here may allocate: the arguments go as a tuple that
        # exists - `set_nomemory(1, 1)` has one made for the call, and when that failed the hook stayed on for good)
        set_nomemory(*_FAIL_NOTHING)

    def call_with_nomemory(start: int, stop: int, func: ta.Any, *callargs: ta.Any) -> ta.Any:
        # CPython 3.15's C `call_with_nomemory` invokes `fm_remove_hooks()` directly, bypassing our patched
        # `remove_mem_hooks` and swapping the allocator table under the compile thread. Emulate it without
        # removing the hook, pre-building `bounds` so neither `set_nomemory` nor `func(*callargs)` allocates.
        bounds = (start, stop)
        set_nomemory(*bounds)
        try:
            return func(*callargs)
        finally:
            remove_mem_hooks()

    remove_mem_hooks()
    testcapi.remove_mem_hooks = remove_mem_hooks
    testcapi.call_with_nomemory = call_with_nomemory
    return True
