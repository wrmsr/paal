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
from ..baseline.tier import BaselineCompiler
from ..compiler import CompileResult
from ..feedback import FeedbackBuffer
from ..opto.tier import OptoCompiler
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

    def compile(self, code: types.CodeType, *, feedback: FeedbackBuffer) -> CompileResult:
        raise RuntimeError('injected opto compiler bug')


def _wait_for(cond: ta.Callable[[], ta.Any], *, timeout: float = 10.0) -> ta.Any:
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
    runtime = JitRuntime(compiler=_BoomBaselineCompiler())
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
    runtime = JitRuntime(opto=_BoomOptoCompiler())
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
