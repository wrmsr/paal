"""
JIT-thread resilience: an unexpected exception out of a compile (a compiler *bug*, as opposed to an orderly
CompileFailure) must never kill the JIT thread. Instead the runtime records the failure retrievably (reason
'internal_error', the traceback in detail) and keeps serving:

- a crashed *fresh* compile marks the code FAILED - the interpreter keeps running it, like any other compile failure;
- a crashed *tier-up* recompile keeps the attached, working first-tier code.

These tests drive the real JitRuntime thread and the real C-side queue/state machine using custom Engine subclasses.
"""
import time
import typing as ta

import pytest

from .. import _rt
from .. import compile_under_instrumentation
from .. import enqueue_compile_request
from .. import get_code_state
from ..engines import INLINE_COMPILE_WORKER
from ..engines import CompileJob
from ..engines import CompileWorker
from ..hir.runtime.engine import HirEngine
from ..runtime import JitRuntime
from ..testing import native_backend as _native
from ..testing import wait_compiled


##


class _BoomFreshEngine(HirEngine):
    """Raises on the marked function's compile, compiles everything else normally."""

    def compile_one(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
    ) -> None:
        if job.code.co_name == '_boom_fresh':
            raise RuntimeError('injected fresh compiler bug')
        super().compile_one(runtime, worker, job)


class _BoomTierUpEngine(HirEngine):
    """Raises on any tier-up recompile (when code already has compiled metadata)."""

    def compile_one(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
    ) -> None:
        if runtime.get_compiled_metadata(job.code) is not None:
            raise RuntimeError('injected tier-up compiler bug')
        super().compile_one(runtime, worker, job)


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

    @compile_under_instrumentation
    def healthy(a, b):  # noqa: ANN001, ANN202
        return a * b

    _rt.install(threshold=1 << 30)
    runtime = JitRuntime(engine=_BoomFreshEngine())
    runtime.start()
    try:
        enqueue_compile_request(_boom_fresh)
        assert wait_compiled(_boom_fresh) == 'FAILED'

        failure = runtime.get_compile_failure(_boom_fresh.__code__)
        assert failure is not None
        assert failure.reason == 'internal_error'
        assert 'RuntimeError: injected fresh compiler bug' in failure.detail

        # the thread survived the crash and still serves the queue: a subsequent good compile goes READY.
        enqueue_compile_request(healthy)
        assert wait_compiled(healthy) == 'READY'
    finally:
        runtime.shutdown()
        _rt.uninstall()


def test_tier_up_crash_keeps_working_first_tier_and_thread_survives() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    @compile_under_instrumentation
    def healthy(a, b):  # noqa: ANN001, ANN202
        return a * b

    _rt.install(threshold=1000)
    runtime = JitRuntime(engine=_BoomTierUpEngine())
    runtime.start()
    try:
        for _ in range(1100):
            assert _hot(1, 2) == 2
        assert wait_compiled(_hot) == 'READY'
        md = runtime.get_compiled_metadata(_hot.__code__)
        assert md is not None
        assert md['kind'] == 'hir_first'
        entry = get_code_state(_hot)['entry']
        assert entry != 0

        # run the attached first-tier code natively past the tier-up mark: the hook re-queues, and tier-up raises.
        for _ in range(200):
            assert _hot(5, 6) == 10
        failure = _wait_for(lambda: runtime.get_compile_failure(_hot.__code__))
        assert failure is not None
        assert failure.reason == 'internal_error'
        assert 'RuntimeError: injected tier-up compiler bug' in failure.detail

        # the working first-tier code is untouched: still READY, same native entry, still executes correctly.
        state = get_code_state(_hot)
        assert state['state'] == 'READY'
        assert state['entry'] == entry
        md = runtime.get_compiled_metadata(_hot.__code__)
        assert md is not None
        assert md['kind'] == 'hir_first'
        assert _hot(100, 25) == 124

        # and the thread survived: a fresh function still compiles.
        for _ in range(1100):
            assert healthy(3, 4) == 12
        assert wait_compiled(healthy) == 'READY'
    finally:
        runtime.shutdown()
        _rt.uninstall()


def test_equal_code_objects_keep_separate_metadata() -> None:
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
    if not _native():
        pytest.skip('no native backend for this arch')

    from ..runtime import _RUNTIME  # noqa: PLC0415
    from ..runtime import configure_runtime  # noqa: PLC0415
    from ..testing import drive_to_optimized  # noqa: PLC0415
    from ..testing import jit_session  # noqa: PLC0415

    def f(a):  # noqa: ANN001, ANN202
        return a + 1

    # a session with no compile thread: the first compile is made by hand, the tier-up it arms is never taken
    configure_runtime(engine=None)
    _rt.install(threshold=1)
    try:
        assert f(1) == 2
        _rt.set_thread_disabled(True)
        try:
            while (code := _rt.take_compile_request()) is not None:
                if code is f.__code__:
                    _RUNTIME._compile_one(INLINE_COMPILE_WORKER, CompileJob(code))  # noqa: SLF001
        finally:
            _rt.set_thread_disabled(False)
        assert get_code_state(f)['state'] == 'READY'
        for _ in range(100):
            assert f(1) == 2
        assert _rt.get_compile_queue_length() >= 1  # (the tier-up, waiting)
    finally:
        _rt.uninstall()

    with jit_session(threshold=1):
        md = drive_to_optimized(f, 1, timeout=30.0)
        assert md.get('kind') == 'hir'
        assert f(1) == 2


def test_in_flight_tier_up_deduplicates_and_preserves_explicit_requeue() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    from ..runtime import _RUNTIME  # noqa: PLC0415
    from ..runtime import configure_runtime  # noqa: PLC0415

    def g(a):  # noqa: ANN001, ANN202
        return a + 1

    configure_runtime(engine=None)
    _rt.install(threshold=1)
    try:
        assert g(1) == 2
        _rt.set_thread_disabled(True)
        try:
            while (taken := _rt.take_compile_request_for_worker()) is not None:
                if taken[0] is g.__code__:
                    assert taken[4] is False  # first compile, not tier-up
                    _RUNTIME._compile_one(INLINE_COMPILE_WORKER, CompileJob(taken[0]))  # noqa: SLF001
            assert get_code_state(g)['state'] == 'READY'

            # Enqueue one tier-up and take it as a worker (marks PAAL_TIER_UP_IN_FLIGHT).
            assert _rt.request_tier_up(g.__code__) is True
            taken = None
            while (req := _rt.take_compile_request_for_worker()) is not None:
                if req[0] is g.__code__:
                    taken = req
                    break
            assert taken is not None and taken[4] is True
            assert _rt.get_compile_queue_length() == 0

            # Explicit request_tier_up while in-flight marks REQUEUE rather than pushing immediately.
            assert _rt.request_tier_up(g.__code__) is True
            assert _rt.get_compile_queue_length() == 0

            # Finishing the in-flight request atomically re-enqueues the pending explicit request.
            _rt.finish_compile_request(g.__code__)
            req2 = _rt.take_compile_request_for_worker()
            assert req2 is not None and req2[0] is g.__code__ and req2[4] is True
            assert _rt.get_compile_queue_length() == 0

            # Finishing without a pending explicit request leaves the queue empty.
            _rt.finish_compile_request(g.__code__)
            assert _rt.get_compile_queue_length() == 0
        finally:
            _rt.set_thread_disabled(False)
    finally:
        _rt.uninstall()
