"""
JIT-thread resilience: an unexpected exception out of a compile (a compiler *bug*, as opposed to an orderly
CompileFailure) must never kill the JIT thread. A dead thread strands the whole compile queue and silently pins every
function at its current tier, with the traceback lost to the thread's demise (the doc-30 archaeology). Instead the
runtime records the failure retrievably (reason 'internal_error', the traceback in detail) and keeps serving:

- a crashed *fresh* compile marks the code FAILED - the interpreter keeps running it, like any other compile failure;
- a crashed *tier-up* recompile keeps the attached, working baseline code - the optimizer having a bug does not make
  the code uncompilable, and tearing out correct native code would punish the user code for our bug.

These tests drive the real JitRuntime thread and the real C-side queue/state machine; the "bug" is injected by
dependency-constructing the runtime with a compiler subclass that raises, not by patching.
"""
import time
import types
import typing as ta

import pytest

from .. import _rt
from .. import compile_under_instrumentation
from .. import enqueue_compile_request
from .. import get_code_state
from ..baseline.engine import BuiltinEngine
from ..baseline.opto import OptoCompiler
from ..baseline.tier import BaselineCompiler
from ..compiler import CompileResult
from ..runtime import JitRuntime
from ..testing import native_backend as _native
from ..testing import wait_compiled


##


class _BoomBaselineCompiler(BaselineCompiler):
    """Raises on the marked function, compiles everything else normally - an injected fresh-compile bug."""

    def compile(self, code: types.CodeType) -> CompileResult:
        if code.co_name == '_boom_fresh':
            raise RuntimeError('injected baseline compiler bug')
        return super().compile(code)


class _BoomOptoCompiler(OptoCompiler):
    """Raises on any tier-up recompile - an injected optimizer bug."""

    def compile(self, code: types.CodeType, **kwargs: ta.Any) -> CompileResult:
        raise RuntimeError('injected opto compiler bug')


def _wait_for(cond: ta.Callable[[], ta.Any], *, timeout: float = 60.0) -> ta.Any:
    deadline = time.monotonic() + timeout
    while not (result := cond()) and time.monotonic() < deadline:
        time.sleep(0.01)
    return result


@compile_under_instrumentation
def _boom_fresh(a, b):  # noqa: ANN001, ANN202
    return a + b


@compile_under_instrumentation
def _hot(a, b):  # noqa: ANN001, ANN202
    return a + b - 1


def test_fresh_compile_crash_marks_failed_and_thread_survives() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    # a nested def makes a fresh, never-before-seen code object per test, so its compile proves this test's thread.
    @compile_under_instrumentation
    def healthy(a, b):  # noqa: ANN001, ANN202
        return a * b

    # the hook must be installed for the per-code co_extra machinery; the huge threshold means only this test's manual
    # enqueues ever reach the queue, and the global runtime thread is never started, so `runtime` is its sole consumer.
    _rt.install(threshold=1 << 30)
    runtime = JitRuntime(builtin=BuiltinEngine(compiler=_BoomBaselineCompiler()))
    runtime.start()
    try:
        enqueue_compile_request(_boom_fresh)
        assert wait_compiled(_boom_fresh) == 'FAILED'

        failure = runtime.get_compile_failure(_boom_fresh.__code__)
        assert failure is not None
        assert failure.reason == 'internal_error'
        assert 'RuntimeError: injected baseline compiler bug' in failure.detail

        # the thread survived the crash and still serves the queue: a subsequent good compile goes READY.
        enqueue_compile_request(healthy)
        assert wait_compiled(healthy) == 'READY'
    finally:
        runtime.shutdown()
        _rt.uninstall()


def test_tier_up_crash_keeps_working_baseline_and_thread_survives() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    @compile_under_instrumentation
    def healthy(a, b):  # noqa: ANN001, ANN202
        return a * b

    # The tier-up re-queue only happens on the eval hook's native-entry path (the Python-facing enqueue refuses READY
    # code), so this drives the real flow: the hook counts the warm loop, `runtime` (whose opto tier is poisoned)
    # baseline-compiles at the threshold, and native calls past the tier-up mark re-queue for the crashing recompile.
    # The global runtime thread is never started, so `runtime` is the queue's sole consumer; the threshold is high
    # enough that only the test's warm loops cross it.
    _rt.install(threshold=1000)
    runtime = JitRuntime(builtin=BuiltinEngine(opto=_BoomOptoCompiler()))
    runtime.configure(specialize=True)  # baseline-with-feedback first; tier-up goes through the (poisoned) opto tier
    runtime.start()
    try:
        for _ in range(1100):
            assert _hot(1, 2) == 2
        assert wait_compiled(_hot) == 'READY'
        md = runtime.get_compiled_metadata(_hot.__code__)
        assert md is not None
        assert md['kind'] == 'baseline'
        entry = get_code_state(_hot)['entry']
        assert entry != 0

        # run the attached baseline natively past the tier-up mark: the hook re-queues, and the opto tier raises.
        for _ in range(50):
            assert _hot(5, 6) == 10
        failure = _wait_for(lambda: runtime.get_compile_failure(_hot.__code__))
        assert failure is not None
        assert failure.reason == 'internal_error'
        assert 'RuntimeError: injected opto compiler bug' in failure.detail

        # the working baseline is untouched: still READY, the same native entry (the opto tier never re-attached),
        # metadata still the baseline's - and it still executes correctly.
        state = get_code_state(_hot)
        assert state['state'] == 'READY'
        assert state['entry'] == entry
        md = runtime.get_compiled_metadata(_hot.__code__)
        assert md is not None
        assert md['kind'] == 'baseline'
        assert _hot(100, 25) == 124

        # and the thread survived: a fresh function still compiles.
        for _ in range(1100):
            assert healthy(3, 4) == 12
        assert wait_compiled(healthy) == 'READY'
    finally:
        runtime.shutdown()
        _rt.uninstall()


def test_equal_code_objects_keep_separate_metadata() -> None:
    # Code objects compare by value: the same source exec'd twice gives distinct, EQUAL code objects (dataclasses'
    # generated __init__ do this routinely). Each must keep its own compile metadata, and one dying must not drop the
    # other's (docs/42).
    import gc  # noqa: PLC0415

    from ..runtime import CodeMap  # noqa: PLC0415

    src = 'def f(x):\n    return x + 1\n'
    a: dict = {}
    b: dict = {}
    exec(src, a)  # noqa: S102
    exec(src, b)  # noqa: S102
    fa, fb = a['f'], b['f']
    assert fa.__code__ == fb.__code__ and fa.__code__ is not fb.__code__

    m: CodeMap[str] = CodeMap()
    m[fa.__code__] = 'a'
    m[fb.__code__] = 'b'
    assert (m.get(fa.__code__), m.get(fb.__code__)) == ('a', 'b')
    del a, fa
    gc.collect()
    assert m.get(fb.__code__) == 'b'
    assert len(m) == 1


def test_a_tier_up_dropped_with_its_sessions_queue_is_made_again() -> None:
    # A tier-up request still waiting when a session ends goes with that session's queue (docs/63). Its code must
    # not stay at baseline for good in the sessions after: the request's flag left set held off every later one,
    # and the count that would have made another was zeroed when the first was queued.
    if not _native():
        pytest.skip('no native backend for this arch')

    from ..runtime import _RUNTIME  # noqa: PLC0415
    from ..runtime import configure_runtime  # noqa: PLC0415
    from ..testing import drive_to_optimized  # noqa: PLC0415
    from ..testing import jit_session  # noqa: PLC0415

    def f(a):  # noqa: ANN001, ANN202
        return a + 1

    # a session with no compile thread: the first compile is made by hand, the tier-up it arms is never taken
    configure_runtime(specialize=True)
    _rt.install(threshold=1)
    try:
        assert f(1) == 2
        _rt.set_thread_disabled(True)
        try:
            while (code := _rt.take_compile_request()) is not None:
                if code is f.__code__:
                    _RUNTIME._compile_one(code)  # noqa: SLF001
        finally:
            _rt.set_thread_disabled(False)
        assert get_code_state(f)['state'] == 'READY'
        for _ in range(100):
            assert f(1) == 2
        assert _rt.get_compile_queue_length() >= 1  # (the tier-up, waiting)
    finally:
        _rt.uninstall()

    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(f, 1, timeout=30.0)
        assert md.get('kind') == 'optimized'
        assert f(1) == 2
