"""Background compile worker pool, per-slot capabilities (`ThreadCompileWorker`), and fork-safe lifecycle control."""
import _thread
import threading
import time
import types
import typing as ta

from .. import _rt
from ..bytecode.monitoring import is_instrumented
from ..engines import CompileJob
from ..engines import CompileWorker
from ..workers.base import CompileCancelled
from ..workers.base import begin_compile_cancel
from ..workers.base import end_compile_cancel
from ..workers.base import is_compile_cancelled
from ..workers.fork import abort_all_active_subprocs
from ..workers.store import ScopedStore
from ..workers.threads import CleanRunner
from ..workers.threads import ScratchRunner
from ..workers.threads import block_async_signals
from ..workers.threads import disable_scratch_runner_code
from ..workers.threads import drain_deferred
from ..workers.threads import is_scratch_thread
from ..workers.threads import restore_signal_mask
from ..workers.threads import take_scratch_deferred
from ..workers.threads import wait_os_thread_reaped
from .requests import CompileRequest
from .requests import dicts_of
lazy from ..compiler import CompileFailure
lazy from ..mir.stage import WorkerStage


if ta.TYPE_CHECKING:
    from .runtime import JitRuntime


R = ta.TypeVar('R')
T = ta.TypeVar('T')


##


THREAD_PREFIX = 'jit'

# A compile thread with nothing to do polls for work this often - and, once it has found none this many times in a
# row (about a second), this often: a request then waits up to that long for a thread to notice it, against compiles
# of tenths of seconds.
_IDLE_POLL_S = 0.01
_IDLE_SETTLED_AFTER = 100
_IDLE_SETTLED_POLL_S = 0.05
# After a compile burst drains for this many idle polls (~150 ms), retire this slot's ephemeral `paal-scratch` thread
# so CPython 3.15t's `_PyMem_mi_thread_fini()` immediately returns 100% of temporary compiler 4 MB mimalloc segments
# to the OS before stop-the-world GC scans.
_SCRATCH_IDLE_RETIRE = 15
_BUILD_INFO = _rt.get_build_info()
_SHUTDOWN_JOIN_TIMEOUT_S = 120.0 if (_BUILD_INFO['asan'] or _BUILD_INFO['tsan']) else 30.0
_CLEAN_BATCH_MAX_HITS = 64
_CLEAN_BATCH_BUDGET_S = 0.15


class _StopSignal:
    """
    Allocation-free, OOM-safe stop signal backed by a single C `_thread.allocate_lock()`.

    Replaces `threading.Event` for `WorkerPoolController._stop_event`: `threading.Event.wait(timeout)` allocates a
    fresh condition waiter lock on every idle poll and its `Condition.__exit__(self, *args)` can fail to allocate
    `*args` under transient OOM (`_testcapi.set_nomemory`), leaking `_cond._lock` permanently and deadlocking
    `shutdown()`.
    """

    __slots__ = ('_lock', '_flag')

    def __init__(self) -> None:
        super().__init__()

        self._lock = _thread.allocate_lock()
        self._lock.acquire()
        self._flag = False

    def is_set(self) -> bool:
        return self._flag

    def set(self) -> None:
        self._flag = True
        try:
            self._lock.release()
        except RuntimeError:
            pass

    def wait(self, timeout: float) -> bool:
        if self._flag:
            return True
        if self._lock.acquire(True, timeout):
            # Cascade wakeup to any other waiting workers.
            try:
                self._lock.release()
            except RuntimeError:
                pass
            return True
        return self._flag


def _take_no_signals() -> None:
    # The JIT's own threads take no signals (docs/72). Python runs a signal's handler on the main thread, but the C
    # handler that notes it runs on whichever thread the kernel hands the signal to - and a CPU-time timer's
    # (ITIMER_VIRTUAL, ITIMER_PROF: the whole process's time) is handed to the thread that was running when it
    # expired: a compile thread as often as not, at a moment that has nothing to do with what the main thread is
    # doing. With every asynchronous signal blocked here, the kernel hands them to the program's threads as if these
    # were not there.
    # (uses `_signal` directly via `paal.workers.threads.block_async_signals`: `signal`'s own wrappers turn every
    # number into an enum member, which run in each compile thread was calls enough of the enum machinery for it to
    # be queued)
    block_async_signals()


class ThreadCompileWorker(CompileWorker):
    """Per-slot worker capabilities owned by one `JitRuntime` compile thread."""

    __slots__ = (
        '_clean_runner',
        '_scratch_runner',
        '_stop_event',
        '_stage',
    )

    def __init__(
            self,
            *,
            clean_runner: CleanRunner | None,
            scratch_runner: ScratchRunner,
            stop_event: _StopSignal,
            stage: WorkerStage | None = None,
    ) -> None:
        super().__init__()

        self._clean_runner = clean_runner
        self._scratch_runner = scratch_runner
        self._stop_event = stop_event
        self._stage = stage

    @property
    def stage(self) -> WorkerStage | None:
        return self._stage

    def is_stopping(self) -> bool:
        return self._stop_event.is_set()

    def run_clean(self, fn: ta.Callable[[], T]) -> T:
        if self._clean_runner is not None:
            return self._clean_runner.run(fn)
        return fn()

    @ta.overload
    def run_scratch(self, fn: ta.Callable[[], R], commit: None = None) -> R: ...

    @ta.overload
    def run_scratch(self, fn: ta.Callable[[], R], commit: ta.Callable[[R], T]) -> T: ...

    def run_scratch(
            self,
            fn: ta.Callable[[], R],
            commit: ta.Callable[[R], T] | None = None,
    ) -> R | T:
        if is_scratch_thread():
            res = fn()
            if commit is None:
                return res
            deferred = take_scratch_deferred()

            def _do_commit() -> T:
                if deferred:
                    drain_deferred(deferred)
                return commit(res)

            try:
                return self.run_clean(_do_commit)
            finally:
                res = None  # type: ignore[assignment]
                deferred = None

        return (
            self._scratch_runner.run(fn, commit)
            if commit is not None else
            self._scratch_runner.run(fn)
        )

    @ta.overload
    def run_scratch_scoped(self, fn: ta.Callable[[ScopedStore], R], commit: None = None) -> R: ...

    @ta.overload
    def run_scratch_scoped(self, fn: ta.Callable[[ScopedStore], R], commit: ta.Callable[[R], T]) -> T: ...

    def run_scratch_scoped(
            self,
            fn: ta.Callable[[ScopedStore], R],
            commit: ta.Callable[[R], T] | None = None,
    ) -> R | T:
        if is_scratch_thread():
            store = self._scratch_runner.get_burst_store()
            res = fn(store)
            if commit is None:
                return res
            deferred = take_scratch_deferred()

            def _do_commit() -> T:
                if deferred:
                    drain_deferred(deferred)
                return commit(res)

            try:
                return self.run_clean(_do_commit)
            finally:
                res = None  # type: ignore[assignment]
                deferred = None

        return (
            self._scratch_runner.run_with_store(fn, commit)
            if commit is not None else
            self._scratch_runner.run_with_store(fn)
        )


class _SlotDispatcher:
    """
    Reusable per-worker callable (allocated once on `paal-clean`) so multi-worker `paal-jit-k` threads dispatch
    cold compiles onto `paal-scratch` with zero temporary compiler-object allocations on `paal-jit-k`, while
    fast-path Vault cache hits drain directly on `paal-clean` in bounded batches without per-function thread
    ping-pongs (eliminating the 1-vCPU / saturated-host futex preemption cliff).
    """

    __slots__ = (
        '_rt',
        '_pool',
        '_worker',
        'taken',
        'req_dicts',
        'vault_checked',
        'batch_last_is_self',
    )

    def __init__(
            self,
            runtime: JitRuntime,
            pool: WorkerPoolController,
            worker: ThreadCompileWorker,
    ) -> None:
        self._rt = runtime
        self._pool = pool
        self._worker = worker
        self.taken: tuple[ta.Any, ...] | None = None
        self.req_dicts: tuple[dict, dict] | None = None
        self.vault_checked: bool = False
        self.batch_last_is_self: bool = False

    def try_clean_batch(self) -> bool:
        """
        Run on `paal-clean`. Resolves `req_dicts` for `self.taken`; when the active engine implements
        `try_load_clean` (Vault), drains up to `_CLEAN_BATCH_MAX_HITS` consecutive cache hits directly on `paal-clean`
        before returning. Returns `True` if a compile miss remains in `self.taken`/`self.req_dicts` for
        `ScratchRunner`, or `False` if the entire batch completed on `paal-clean`.
        """

        cur = self.taken
        self.taken = None
        self.req_dicts = None
        self.vault_checked = False
        if cur is None:
            return False

        rt = self._rt
        pool = self._pool
        cur_is_self = bool(cur[5])
        self.batch_last_is_self = cur_is_self
        _rt.settle_noted_types()
        eng = rt._serving()  # noqa: SLF001
        try_load_clean = getattr(eng, 'try_load_clean', None)
        if try_load_clean is None:
            self.taken = cur
            self.req_dicts = dicts_of(rt.code_dicts, CompileRequest(cur[0], cur[1], cur[2], cur[3]))
            return True

        batch_t0 = time.monotonic()
        hits_done = 0
        while True:
            code: types.CodeType = cur[0]
            is_tier_up = bool(cur[4])
            if is_compile_cancelled() or pool.is_stopping:
                rt.engine_compiled_nothing()
                try:
                    _rt.requeue_compile_request(code, is_tier_up, cur_is_self, cur[1], cur[2], cur[3])
                except Exception:  # noqa: BLE001, S110
                    pass
                return False

            req_dicts = dicts_of(rt.code_dicts, CompileRequest(cur[0], cur[1], cur[2], cur[3]))
            if is_instrumented(code) and not rt.compiles_under_monitoring(code):
                ready = _rt.get_code_state(code)['state'] == 'READY'
                rt.engine_failed(
                    code,
                    CompileFailure(
                        reason='instrumented',
                        detail='tracing/profiling/monitoring is active; refusing',
                        instructions=(),
                    ),
                    keep_code=ready,
                    is_self=cur_is_self,
                )
                handled = True
            else:
                try:
                    job = CompileJob(code, req_dicts, is_self=cur_is_self)
                    handled = bool(try_load_clean(rt, self._worker, job))
                except CompileCancelled:
                    rt.engine_compiled_nothing()
                    try:
                        _rt.requeue_compile_request(code, is_tier_up, cur_is_self, cur[1], cur[2], cur[3])
                    except Exception:  # noqa: BLE001, S110
                        pass
                    return False
                except Exception:  # noqa: BLE001
                    try:
                        rt._record_internal_failure(code, is_self=cur_is_self)  # noqa: SLF001
                    except Exception:  # noqa: BLE001, S110
                        pass
                    handled = True

            if not handled:
                self.taken = cur
                self.req_dicts = req_dicts
                self.vault_checked = True
                return True

            if is_tier_up:
                try:
                    _rt.finish_compile_request(code)
                except Exception:  # noqa: BLE001, S110
                    pass

            hits_done += 1
            if (
                pool.is_stopping or
                hits_done >= _CLEAN_BATCH_MAX_HITS or
                (time.monotonic() - batch_t0) >= _CLEAN_BATCH_BUDGET_S
            ):
                return False

            nxt = _rt.take_compile_request_for_worker()
            if nxt is None:
                return False
            nxt_is_self = bool(nxt[5])
            pool.note_batch_next(cur_is_self=cur_is_self, nxt_is_self=nxt_is_self)
            cur = nxt
            cur_is_self = nxt_is_self
            self.batch_last_is_self = cur_is_self

    def __call__(self) -> None:
        taken = self.taken
        req_dicts = self.req_dicts
        vault_checked = self.vault_checked
        self.taken = None
        self.req_dicts = None
        self.vault_checked = False
        if taken is None:
            return
        code: types.CodeType = taken[0]
        is_self = bool(taken[5])
        job = CompileJob(code, req_dicts, is_self=is_self, vault_checked=vault_checked)
        try:
            self._rt._compile_one(self._worker, job)  # noqa: SLF001
        except Exception:  # noqa: BLE001
            try:
                self._rt._record_internal_failure(  # noqa: SLF001
                    code,
                    run_clean=self._worker.run_clean,
                    is_self=is_self,
                )
            except Exception:  # noqa: BLE001, S110
                pass


class WorkerPoolController:
    """
    Owns the background `jit-worker` threads, ephemeral `ScratchRunner`s, shared `CleanRunner`, optional subprocess
    `WorkerStage`s, in-flight busy accounting, and fork/shutdown quiescing for one `JitRuntime`.
    """

    def __init__(
            self,
            runtime: JitRuntime,
            *,
            disable_control_code: ta.Callable[[], None],
    ) -> None:
        super().__init__()

        self._rt = runtime
        self._disable_control_code = disable_control_code
        self._lock = threading.RLock()
        self._stop_event = _StopSignal()
        self._thread: threading.Thread | None = None
        self._threads: list[threading.Thread] = []
        self._runners: list[ScratchRunner] = []
        self._stages: list[WorkerStage | None] = []
        self._clean_runner: CleanRunner | None = None
        self._workers: int = 0
        self._busy = 0
        self._user_busy = 0
        self._idle_flush_pending = False
        self._idle_flush_busy = 0
        self._fork_quiescing: bool = False
        self._fork_had_threads: bool = False

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def is_stopping(self) -> bool:
        return self._stop_event.is_set()

    @property
    def stop_event(self) -> _StopSignal:
        return self._stop_event

    @property
    def clean_runner(self) -> CleanRunner | None:
        return self._clean_runner

    @property
    def runners(self) -> list[ScratchRunner]:
        return self._runners

    @property
    def stages(self) -> list[WorkerStage | None]:
        return self._stages

    def run_on_clean_runner(self, fn: ta.Callable[[], T]) -> T:
        cr = self._clean_runner
        if cr is not None:
            return cr.run(fn)
        return fn()

    def run_if_clean_alive(self, fn: ta.Callable[[], T]) -> T:
        cr = self._clean_runner
        if cr is not None and cr.alive:
            return cr.run(fn)
        return fn()

    def clear_idle_flush_pending(self) -> None:
        with self._lock:
            self._idle_flush_pending = False

    def reset_for_sync_mode(self) -> None:
        with self._lock:
            self._stop_event = _StopSignal()
            self._workers = 0

    def begin_sync_compile(self, *, is_self: bool) -> None:
        with self._lock:
            self._busy += 1
            if not is_self:
                self._user_busy += 1
        self._rt._note_compile_started()  # noqa: SLF001

    def end_sync_compile(self, *, is_self: bool) -> None:
        with self._lock:
            self._busy -= 1
            if not is_self:
                self._user_busy -= 1

    def note_batch_next(self, *, cur_is_self: bool, nxt_is_self: bool) -> None:
        with self._lock:
            if cur_is_self != nxt_is_self:
                if nxt_is_self:
                    self._user_busy -= 1
                else:
                    self._user_busy += 1
        self._rt._note_compile_started()  # noqa: SLF001

    def is_idle(self, *, user_only: bool = False) -> bool:
        rt = self._rt
        if user_only:
            return (
                self._user_busy == 0 and
                _rt.get_compile_queue_length(user_only=True) == 0 and
                not (rt.hookless_session.is_active() and _rt.pending_swaps(user_only=True))
            )
        has_workers = bool(self._threads)
        return (
            self._busy == 0 and
            (not has_workers or (not self._idle_flush_pending and self._idle_flush_busy == 0)) and
            _rt.get_compile_queue_length() == 0 and
            not (rt.hookless_session.is_active() and _rt.pending_swaps())
        )

    def _run(
            self,
            stop: _StopSignal,
            worker: bool,
            slot: int,
            ready: threading.Event,
            runner: ScratchRunner,
            stage: WorkerStage | None = None,
    ) -> None:
        _rt.set_thread_disabled(True)
        _take_no_signals()
        # Disable CPython per-thread PyObject freelists on `paal-jit` so automatic GC running on this thread can never
        # push freed `paal-scratch` objects into `paal-jit`'s freelists (and stateless multi-worker dispatchers retain
        # zero freelist pages while idle).
        _rt.drain_thread_freelists(True, 0)
        ready.set()
        rt = self._rt
        first = slot == 0
        idle = 0
        swapped_at = 0.0
        reclaimed_at = 0.0
        last_reclaim_compiles = 0
        clean_runner = self._clean_runner
        clean_cb = clean_runner.run if clean_runner is not None else None
        if stage is None and worker:
            stage = (
                clean_cb(lambda: WorkerStage(run_clean=self.run_on_clean_runner))
                if clean_cb is not None else
                WorkerStage(run_clean=None)
            )
            with self._lock:
                if slot < len(self._stages):
                    self._stages[slot] = stage
        slot_worker: ThreadCompileWorker = (
            clean_cb(lambda: ThreadCompileWorker(
                clean_runner=clean_runner,
                scratch_runner=runner,
                stop_event=stop,
                stage=stage,
            ))
            if clean_cb is not None else
            ThreadCompileWorker(
                clean_runner=None,
                scratch_runner=runner,
                stop_event=stop,
                stage=stage,
            )
        )
        dispatcher: _SlotDispatcher | None = (
            clean_cb(lambda: _SlotDispatcher(rt, self, slot_worker)) if clean_cb is not None else None
        )
        try:
            while not stop.is_set():
                taken: ta.Any = None
                is_tier_up = False

                try:
                    # a session with no hook (docs/74): the functions waiting to be given the entry get it, all of
                    # them inside one stop-the-world - here, on the first compile thread, between compiles
                    now = time.monotonic()
                    if first and rt.hookless_session.swap_due(swapped_at, now):
                        swapped_at = now
                        rt.flush_swaps()
                    if first and rt.reclaim_code and (
                        (rt.compiles != last_reclaim_compiles and (now - reclaimed_at) >= 0.25) or
                        (now - reclaimed_at) >= 1.0
                    ):
                        reclaimed_at = now
                        last_reclaim_compiles = rt.compiles
                        rt._reclaim_and_sweep()  # noqa: SLF001
                except MemoryError:
                    pass  # (as below: nothing this loop does may end the thread for want of memory)

                try:
                    # (the types the running code noted since the last look, docs/63: held weakly from here on;
                    # multi-worker slots settle inside `_SlotDispatcher.try_clean_batch` while busy)
                    if clean_runner is None:
                        _rt.settle_noted_types()
                    taken = _rt.take_compile_request_for_worker()
                except MemoryError:
                    pass  # (as below: an allocation failing here is no reason for compiles to stop for good)

                if taken is None:
                    idle += 1
                    if first and idle == 1 and clean_runner is not None and clean_runner.alive:
                        try:
                            clean_runner.run(_rt.settle_noted_types)
                        except MemoryError:
                            pass
                    if first and rt.hookless_session.is_active() and _rt.pending_swaps() > 0:
                        now = time.monotonic()
                        if idle == 1 or rt.hookless_session.swap_due(swapped_at, now):
                            try:
                                if rt.flush_swaps() > 0:
                                    swapped_at = now
                            except MemoryError:
                                pass
                    if first and self._idle_flush_pending and self._busy == 0:
                        try:
                            qlen = _rt.get_compile_queue_length()
                        except MemoryError:
                            qlen = 1
                        if qlen == 0:
                            run_idle_flush = False
                            with self._lock:
                                if self._idle_flush_pending and self._busy == 0:
                                    self._idle_flush_pending = False
                                    self._idle_flush_busy += 1
                                    run_idle_flush = True
                            if run_idle_flush:
                                try:
                                    rt.notify_engine_idle()
                                except MemoryError:
                                    pass
                                finally:
                                    with self._lock:
                                        self._idle_flush_busy -= 1
                    if first and rt.reclaim_code and idle == 2 and rt.compiles != last_reclaim_compiles:
                        try:
                            reclaimed_at = time.monotonic()
                            last_reclaim_compiles = rt.compiles
                            rt._reclaim_and_sweep()  # noqa: SLF001
                        except MemoryError:
                            pass

                    if (
                        runner.alive and
                        idle >= _SCRATCH_IDLE_RETIRE and
                        not stop.is_set() and
                        self._busy == 0
                    ):
                        try:
                            runner.retire()
                        except MemoryError:
                            pass

                    has_pending_swaps = first and rt.hookless_session.is_active() and _rt.pending_swaps() > 0
                    has_pending_flush = first and self._idle_flush_pending
                    try:
                        stop.wait(
                            _IDLE_POLL_S
                            if (idle < _IDLE_SETTLED_AFTER or has_pending_swaps or has_pending_flush) else
                            _IDLE_SETTLED_POLL_S,
                        )
                    except MemoryError:
                        pass
                    continue

                idle = 0

                code = taken[0]
                is_tier_up = bool(taken[4])
                is_self = bool(taken[5])

                with self._lock:
                    self._busy += 1
                    if not is_self:
                        self._user_busy += 1
                    if rt.has_engine_on_idle():
                        self._idle_flush_pending = True
                rt._note_compile_started()  # noqa: SLF001

                req_taken = taken
                cancelled = False
                try:
                    if dispatcher is not None:
                        dispatcher.taken = taken
                        dispatcher.batch_last_is_self = is_self
                        try:
                            need_scratch = slot_worker.run_clean(dispatcher.try_clean_batch)
                            is_self = dispatcher.batch_last_is_self
                            if need_scratch:
                                miss_taken = dispatcher.taken
                                if miss_taken is not None:
                                    req_taken = miss_taken
                                    code = miss_taken[0]
                                    is_tier_up = bool(miss_taken[4])
                                    runner.run(dispatcher)
                                else:
                                    is_tier_up = False
                            else:
                                is_tier_up = False
                        finally:
                            is_self = dispatcher.batch_last_is_self
                            miss_taken = None  # Release the last miss before the worker parks.
                            dispatcher.taken = None
                            dispatcher.req_dicts = None
                            dispatcher.vault_checked = False
                    else:
                        rt._compile_one(  # noqa: SLF001
                            slot_worker,
                            CompileJob(
                                code,
                                dicts_of(rt.code_dicts, CompileRequest(taken[0], taken[1], taken[2], taken[3])),
                                is_self=is_self,
                            ),
                        )
                except CompileCancelled:
                    cancelled = True
                    try:
                        rt.engine_compiled_nothing()
                        _rt.requeue_compile_request(
                            code,
                            is_tier_up,
                            is_self,
                            req_taken[1],
                            req_taken[2],
                            req_taken[3],
                        )
                    except Exception:  # noqa: BLE001, S110
                        pass
                except Exception:  # noqa: BLE001
                    try:
                        rt._record_internal_failure(  # noqa: SLF001
                            code,
                            run_clean=slot_worker.run_clean,
                            is_self=is_self,
                        )
                    except Exception:  # noqa: BLE001, S110
                        pass
                finally:
                    if is_tier_up and not cancelled:
                        try:
                            _rt.finish_compile_request(code)
                        except Exception:  # noqa: BLE001, S110
                            pass
                    del taken, req_taken, code  # (an idle compile thread holds no code object)
                    with self._lock:
                        self._busy -= 1
                        if not is_self:
                            self._user_busy -= 1
        finally:
            try:
                runner.retire(timeout=_SHUTDOWN_JOIN_TIMEOUT_S)
            except MemoryError:
                pass
            if stage is not None and not self._fork_quiescing:
                stage.close()
            _rt.set_thread_disabled(False)

    def _spawn_workers_locked(self, *, reuse_stages: bool) -> None:
        self._stop_event = _StopSignal()
        # In self-accel mode (`'prepack'` or `'dynamic'`), keep QBE+ASM in-process (or on Vault's own
        # `RelocWorkerPool`) rather than offloading over pipes to unaccelerated `paal.mir.worker` subprocesses.
        use_subproc = self._workers > 0 and self._rt.self_accel_mode == 'off'
        n = self._workers or 1
        if reuse_stages and len(self._stages) == n:
            stages: list[WorkerStage | None] = self._stages
        else:
            stages = [None] * n
            self._stages = stages
        _rt.set_thread_disabled(True)
        try:
            if _rt.is_installed():
                self._disable_control_code()
                disable_scratch_runner_code()
            ready_events = [threading.Event() for _ in range(n)]
            self._clean_runner = CleanRunner(name=f'{THREAD_PREFIX}-clean') if n > 1 else None
            clean_cb = self._clean_runner.run if self._clean_runner is not None else None
            self._runners = [
                ScratchRunner(
                    name=f'{THREAD_PREFIX}-scratch-{i}' if n > 1 else f'{THREAD_PREFIX}-scratch',
                    run_clean=clean_cb,
                )
                for i in range(n)
            ]
            self._threads = [
                threading.Thread(
                    target=self._run,
                    args=(self._stop_event, use_subproc, i, ready_events[i], self._runners[i], stages[i]),
                    name=f'{THREAD_PREFIX}-worker-{i}' if n > 1 else f'{THREAD_PREFIX}-worker',
                    daemon=True,
                )
                for i in range(n)
            ]
            self._thread = self._threads[0]
            old_mask = block_async_signals()
            try:
                for t in self._threads:
                    t.start()
            finally:
                restore_signal_mask(old_mask)
            for ev in ready_events:
                ev.wait(timeout=5.0)
        finally:
            _rt.set_thread_disabled(False)

    def start(self, compile_workers: int = 0) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._workers = max(0, compile_workers)
            self._spawn_workers_locked(reuse_stages=False)

    def prepare_quiesce_before_fork(self) -> None:
        with self._lock:
            self._fork_had_threads = bool(self._threads)
            if not self._fork_had_threads:
                return
            self._fork_quiescing = True
            self._stop_event.set()

    def join_before_fork(self) -> None:
        if not self._fork_had_threads:
            return
        while True:
            with self._lock:
                threads = self._threads
                self._thread = None
                self._threads = []
                self._runners = []
            if not threads:
                break
            for thread in threads:
                native_tid = getattr(thread, 'native_id', None)
                thread.join(timeout=_SHUTDOWN_JOIN_TIMEOUT_S)
                if thread.is_alive():
                    raise RuntimeError('JIT worker thread did not stop before fork')
                wait_os_thread_reaped(native_tid)

        with self._lock:
            clean_runner = self._clean_runner
            self._clean_runner = None
            self._idle_flush_pending = False
            self._idle_flush_busy = 0
        if clean_runner is not None:
            clean_runner.stop(timeout=_SHUTDOWN_JOIN_TIMEOUT_S, raise_on_timeout=True)

    def resume_after_fork_parent(self) -> None:
        with self._lock:
            had = self._fork_had_threads
            self._fork_had_threads = False
            self._fork_quiescing = False
            if had and _rt.is_installed() and not self._rt.sync:
                self._spawn_workers_locked(reuse_stages=True)

    def reset_after_fork_child(self) -> None:
        self._lock = threading.RLock()
        self._stop_event = _StopSignal()
        had = self._fork_had_threads
        self._fork_had_threads = False
        self._fork_quiescing = False
        self._thread = None
        self._threads = []
        self._runners = []
        self._stages = []
        self._clean_runner = None
        self._busy = 0
        self._user_busy = 0
        self._idle_flush_pending = False
        self._idle_flush_busy = 0
        if had and _rt.is_installed() and not self._rt.sync:
            self._spawn_workers_locked(reuse_stages=False)

    def shutdown(self, *, on_before_stop_clean: ta.Callable[[], None] | None = None) -> None:
        with self._lock:
            self._fork_quiescing = False
            self._fork_had_threads = False
            self._stop_event.set()
            has_threads = bool(self._threads)

        if has_threads:
            begin_compile_cancel()
            try:
                abort_all_active_subprocs()
                while True:
                    with self._lock:
                        threads = self._threads
                        self._thread = None
                        self._threads = []
                        self._runners = []
                    if not threads:
                        break
                    for thread in threads:
                        thread.join(timeout=_SHUTDOWN_JOIN_TIMEOUT_S)
                        if thread.is_alive():
                            raise RuntimeError('JIT worker thread did not stop')
            finally:
                end_compile_cancel()
        else:
            with self._lock:
                self._thread = None
                self._threads = []
                self._runners = []

        with self._lock:
            stages = self._stages
            self._stages = []
        for st in stages:
            if st is not None:
                try:
                    st.close()
                except Exception:  # noqa: BLE001, S110
                    pass

        if on_before_stop_clean is not None:
            on_before_stop_clean()

        with self._lock:
            clean_runner = self._clean_runner
            self._clean_runner = None
            self._idle_flush_pending = False
            self._idle_flush_busy = 0
        if clean_runner is not None:
            clean_runner.stop(timeout=_SHUTDOWN_JOIN_TIMEOUT_S)
