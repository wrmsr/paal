"""
Joinable runtime worker threads for free-threaded CPython 3.15t.

All runtime threads (`ThreadRpcWorker`, `CleanRunner`, `ScratchRunner`) use `_thread.start_joinable_thread()` so
`handle.join()` performs a true OS `pthread_join()` and guarantees `PyThreadState` + `_PyMem_mi_thread_fini()` teardown
completes before `os.fork()` executes.

`ScratchRunner` intentionally avoids `threading.Thread` / `queue.Queue` frames on the scratch thread so transient
compiler IR allocations stay isolated on ephemeral mimalloc segments that return 100% to the OS on `retire()`.
"""
import _signal  # type: ignore[import-not-found]
import _thread
import os
import sys
import threading
import time
import typing as ta

from .. import _rt
from .base import WorkerAbortedError
from .base import WorkerClosedError
from .base import WorkerCrashedError
from .base import WorkerTimeoutError
from .store import ScopedStore


R = ta.TypeVar('R')
T = ta.TypeVar('T')


##
# Async signal blocking & joinable runtime-thread spawn


_OWN_SIGNALS: tuple[str, ...] = (
    'SIGSEGV',
    'SIGBUS',
    'SIGILL',
    'SIGFPE',
    'SIGABRT',
    'SIGTRAP',
    'SIGSYS',
)
_ASYNC_SIGNALS: frozenset[int] = (
    frozenset(
        s for s in _signal.valid_signals()
        if s not in {getattr(_signal, name) for name in _OWN_SIGNALS if hasattr(_signal, name)}
    )
    if hasattr(_signal, 'valid_signals') else frozenset()
)


def block_async_signals() -> ta.Any:
    """Block all asynchronous signals on the current thread; return the previous mask (or None)."""

    if not hasattr(_signal, 'pthread_sigmask'):
        return None
    return _signal.pthread_sigmask(_signal.SIG_BLOCK, _ASYNC_SIGNALS)


def restore_signal_mask(old_mask: ta.Any) -> None:
    if old_mask is not None and hasattr(_signal, 'pthread_sigmask'):
        _signal.pthread_sigmask(_signal.SIG_SETMASK, old_mask)


def start_joinable_thread(
        fn: ta.Callable[[], ta.Any],
        *,
        daemon: bool = True,
) -> ta.Any:
    """
    Start a joinable daemon OS thread with async signals masked so the child thread inherits the blocked signal mask
    and callers can `handle.join()` to guarantee full OS + `PyThreadState` teardown before `os.fork()`.
    """

    old_mask = block_async_signals()
    try:
        return _thread.start_joinable_thread(fn, daemon=daemon)
    finally:
        restore_signal_mask(old_mask)


def wait_os_thread_reaped(native_tid: int | None, *, timeout: float = 0.25) -> None:
    """
    On Linux, wait until an already-`pthread_join`ed task disappears from `/proc/self/task/<tid>`.

    Linux wakes `pthread_join()` from `CLONE_CHILD_CLEARTID` (`exit_mm`) slightly before `release_task()` decrements
    `sig->nr_threads` and unhashes `/proc/self/task/<tid>`. Calling `os.fork()` in that microsecond window (widened
    under heavy CPU contention) triggers CPython's `get_number_of_os_threads() > 1` multi-threaded fork warning even
    though the thread was cleanly joined. Checking only the specific joined PAAL TID avoids ever waiting on unrelated
    application threads and is a no-op on non-Linux platforms.
    """

    if getattr(sys, 'platform') != 'linux' or not native_tid:
        return
    task_path = f'/proc/self/task/{native_tid}'
    if not os.path.exists(task_path):
        return
    deadline = time.monotonic() + timeout
    while os.path.exists(task_path) and time.monotonic() < deadline:
        time.sleep(0.0005)


##
# Scratch-thread context (strictly thread-local; zero global mutable state)


_SCRATCH_TLS = threading.local()


def is_scratch_thread() -> bool:
    """Whether the current thread is an ephemeral compiler scratch thread."""

    return bool(getattr(_SCRATCH_TLS, 'active', False))


def enter_scratch_thread() -> None:
    """Mark the current ephemeral worker thread as a scratch thread (paired with `exit_scratch_thread`)."""

    _SCRATCH_TLS.active = True
    _SCRATCH_TLS.deferred = []


def exit_scratch_thread(*, wait_ms: int = 50) -> None:
    """Clear scratch TLS and drain/disable CPython freelists before an ephemeral scratch thread exits."""

    _SCRATCH_TLS.active = False
    _SCRATCH_TLS.deferred = None
    _rt.drain_thread_freelists(True, wait_ms)


def defer_clean_warm(fn: ta.Callable[..., None], *args: ta.Any) -> None:
    """
    Schedule a one-shot global cache warmup (`fn(*args)`) to run on the owning clean thread once the current scratch
    compile returns. When called outside a scratch thread, runs `fn(*args)` immediately.
    """

    deferred: list[tuple[ta.Callable[..., None], tuple[ta.Any, ...]]] | None = getattr(_SCRATCH_TLS, 'deferred', None)
    if deferred is not None:
        deferred.append((fn, args))
    elif args:
        fn(*args)
    else:
        fn()


def take_scratch_deferred() -> list[tuple[ta.Callable[..., None], tuple[ta.Any, ...]]] | None:
    """Take and reset any deferred clean-heap warmups queued on the current `paal-scratch` thread."""

    deferred: list[tuple[ta.Callable[..., None], tuple[ta.Any, ...]]] | None = getattr(_SCRATCH_TLS, 'deferred', None)
    if not deferred:
        return None
    taken = list(deferred)
    deferred.clear()
    return taken


def drain_deferred(deferred: list[tuple[ta.Callable[..., None], tuple[ta.Any, ...]]]) -> None:
    for cb, args in deferred:
        if args:
            cb(*args)
        else:
            cb()


##
# Generic joinable RPC / callable thread worker


class ThreadRpcWorker:
    """
    Joinable single-thread worker implementing the shared `RpcWorker` interface (`call(req)` + `run(fn)`).

    - Starts lazily on first `call()` / `run()` via `_thread.start_joinable_thread(daemon=True)`.
    - Masks async signals and disables `_rt` hooks on the worker thread.
    - Supports both message-driven `call(req, *, timeout=...)` (matching `SubprocWorkerClient` and future
      subinterpreter workers) and direct callable execution `run(fn, *, timeout=...)` (re-entrant safe).
    - `stop()` / `close()` performs a true OS `handle.join()` so the OS thread is gone before `os.fork()`.
    """

    __slots__ = (
        '_name',
        '_handler',
        '_drain_on_start',
        '_drain_on_exit_ms',
        '_alive',
        '_closed',
        '_aborted',
        '_tid',
        '_native_tid',
        '_handle',
        '_call_lock',
        '_req_lock',
        '_done_lock',
        '_stop',
        '_fn',
        '_req',
        '_is_call',
        '_res',
        '_err',
    )

    def __init__(
            self,
            handler: ta.Callable[[ta.Any], ta.Any] | None = None,
            *,
            name: str = 'jit-thread-worker',
            drain_on_start: bool = False,
            drain_on_exit_ms: int | None = None,
    ) -> None:
        super().__init__()

        self._name = name
        self._handler = handler
        self._drain_on_start = bool(drain_on_start)
        self._drain_on_exit_ms = drain_on_exit_ms
        self._alive = False
        self._closed = False
        self._aborted = False
        self._tid: int = 0
        self._native_tid: int = 0
        self._handle: ta.Any = None
        self._call_lock = _thread.allocate_lock()
        self._req_lock = _thread.allocate_lock()
        self._req_lock.acquire()
        self._done_lock = _thread.allocate_lock()
        self._done_lock.acquire()
        self._stop = False
        self._fn: ta.Callable[[], ta.Any] | None = None
        self._req: ta.Any = None
        self._is_call = False
        self._res: ta.Any = None
        self._err: BaseException | None = None

    @property
    def alive(self) -> bool:
        return self._alive

    def _loop(self) -> None:
        _rt.set_thread_disabled(True)
        block_async_signals()
        self._native_tid = _thread.get_native_id() if hasattr(_thread, 'get_native_id') else 0
        if self._drain_on_start:
            _rt.drain_thread_freelists(True, 0)
        self._tid = _thread.get_ident()
        self._native_tid = _thread.get_native_id() if hasattr(_thread, 'get_native_id') else 0
        try:
            while True:
                self._req_lock.acquire()
                if self._stop:
                    if self._drain_on_exit_ms is not None:
                        _rt.drain_thread_freelists(True, self._drain_on_exit_ms)
                    break
                is_call = self._is_call
                fn = self._fn
                req = self._req
                self._fn = None
                self._req = None
                self._is_call = False
                if not is_call and fn is None:
                    self._done_lock.release()
                    continue
                try:
                    if is_call:
                        handler = self._handler
                        if handler is None:
                            raise RuntimeError(f'{self._name} has no request handler configured')
                        self._res = handler(req)
                    elif fn is not None:
                        self._res = fn()
                    self._err = None
                except BaseException as e:  # noqa: BLE001
                    self._res = None
                    self._err = e
                finally:
                    fn = None
                    req = None
                    self._done_lock.release()
        finally:
            self._alive = False
            self._tid = 0
            if self._done_lock.locked():
                try:
                    self._done_lock.release()
                except RuntimeError:
                    pass

    def _ensure_started_locked(self) -> None:
        if self._alive:
            return
        if self._closed:
            raise WorkerClosedError(f'{self._name} is closed')
        self._stop = False
        self._aborted = False
        if not self._req_lock.locked():
            self._req_lock.acquire()
        if not self._done_lock.locked():
            self._done_lock.acquire()
        self._alive = True
        disable_scratch_runner_code()
        try:
            self._handle = start_joinable_thread(self._loop, daemon=True)
        except BaseException:
            self._alive = False
            self._handle = None
            raise

    def _wait_done_locked(self, timeout: float | None) -> None:
        if timeout is not None:
            if not self._done_lock.acquire(timeout=max(0.0, timeout)):
                raise WorkerTimeoutError(f'{self._name} request timed out after {timeout:.3f}s')
            if self._aborted:
                raise WorkerAbortedError(f'{self._name} request aborted')
            return
        while not self._done_lock.acquire(timeout=1.0):
            if self._aborted:
                raise WorkerAbortedError(f'{self._name} request aborted')
            if not self._alive:
                if self._done_lock.acquire(blocking=False):
                    return
                self._fn = None
                self._req = None
                raise WorkerCrashedError(f'{self._name} thread died while servicing request')
        if self._aborted:
            raise WorkerAbortedError(f'{self._name} request aborted')

    def run(self, fn: ta.Callable[[], R], *, timeout: float | None = None) -> R:
        if self._alive and _thread.get_ident() == self._tid:
            return fn()
        with self._call_lock:
            self._ensure_started_locked()
            self._is_call = False
            self._fn = fn
            self._req = None
            self._req_lock.release()
            self._wait_done_locked(timeout)
            res = self._res
            err = self._err
            self._res = None
            self._err = None
            if err is not None:
                raise err
            return ta.cast('R', res)

    def call(self, req: ta.Any, *, timeout: float | None = None) -> ta.Any:
        if self._handler is None:
            raise RuntimeError(f'{self._name} has no request handler configured')
        if self._alive and _thread.get_ident() == self._tid:
            return self._handler(req)
        with self._call_lock:
            self._ensure_started_locked()
            self._is_call = True
            self._fn = None
            self._req = req
            self._req_lock.release()
            self._wait_done_locked(timeout)
            res = self._res
            err = self._err
            self._res = None
            self._err = None
            if err is not None:
                raise err
            return res

    def abort(self) -> None:
        self._aborted = True
        if self._done_lock.locked():
            try:
                self._done_lock.release()
            except RuntimeError:
                pass

    def stop(self, *, timeout: float = 5.0, raise_on_timeout: bool = False) -> bool:
        with self._call_lock:
            handle = self._handle
            if handle is None:
                return False
            native_tid = self._native_tid
            if self._alive:
                self._stop = True
                self._req_lock.release()
            handle.join(timeout)
            joined = handle.is_done()
            if joined:
                wait_os_thread_reaped(native_tid)
            self._handle = None
            self._alive = False
            self._tid = 0
            self._native_tid = 0
            self._stop = False
            self._aborted = False
            self._fn = None
            self._req = None
            self._is_call = False
            self._res = None
            self._err = None
            if joined:
                if not self._req_lock.locked():
                    self._req_lock.acquire()
                if not self._done_lock.locked():
                    self._done_lock.acquire()
            else:
                self._req_lock = _thread.allocate_lock()
                self._req_lock.acquire()
                self._done_lock = _thread.allocate_lock()
                self._done_lock.acquire()
                if raise_on_timeout:
                    raise RuntimeError(f'{self._name} thread did not stop within {timeout:.1f}s')
            return True

    def close(self) -> None:
        self._closed = True
        self.stop()

    def after_fork_child(self) -> None:
        self._handle = None
        self._native_tid = 0
        self._alive = False
        self._tid = 0
        self._stop = False
        self._aborted = False
        self._fn = None
        self._req = None
        self._is_call = False
        self._res = None
        self._err = None
        self._call_lock = _thread.allocate_lock()
        self._req_lock = _thread.allocate_lock()
        self._req_lock.acquire()
        self._done_lock = _thread.allocate_lock()
        self._done_lock.acquire()


##
# CleanRunner & ScratchRunner (clean-heap / ephemeral-scratch isolation)


class CleanRunner(ThreadRpcWorker):
    """
    Single dedicated clean-heap committer thread shared across multi-worker `paal-jit-0..N` dispatchers so all
    persistent compiled metadata packs onto ONE dense mimalloc segment rather than fragmenting across N separate 32 MiB
    per-worker segments.

    - Strictly one-way (`paal-jit-k` -> `paal-clean`): `paal-clean` only runs tiny (~30 us) metadata cloning/attachment
      closures and never calls back into `ScratchRunner` or waits on compile workers.
    - Re-entrant safe: if already executing on `paal-clean`, `run(fn)` / `call(req)` executes inline.
    - Disables CPython per-thread PyObject freelists on startup (`drain_thread_freelists(True, 0)`) and drains with
      QSBR wait (`drain_thread_freelists(True, 25)`) before exiting via joinable OS thread handle.
    """

    __slots__ = ()

    def __init__(
            self,
            *,
            name: str = 'jit-clean',
            handler: ta.Callable[[ta.Any], ta.Any] | None = None,
    ) -> None:
        super().__init__(
            handler=handler,
            name=name,
            drain_on_start=True,
            drain_on_exit_ms=25,
        )


class ScratchRunner:
    """
    Single-owner ephemeral scratch thread that isolates temporary compiler IR allocations from a clean `paal-jit`
    coordinator thread.

    - Strictly one-way (`paal-jit` -> `paal-scratch` -> `paal-jit`): the scratch thread never calls back into the
      coordinator, eliminating cross-thread lock-order deadlocks by construction.
    - Starts lazily on first `run()` via `_thread.start_joinable_thread(daemon=True)` and exits completely on
      `retire()` (idle timeout, fork quiesce, or shutdown) via `handle.join()`, returning 100% of its mimalloc
      segments to the OS.
    """

    __slots__ = (
        '_name',
        '_alive',
        '_req_lock',
        '_done_lock',
        '_handle',
        '_native_tid',
        '_stop',
        '_fn',
        '_res',
        '_err',
        '_deferred',
        '_run_clean',
        '_needs_drop',
        '_burst_store',
    )

    def __init__(
            self,
            *,
            name: str = 'jit-scratch',
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
    ) -> None:
        super().__init__()

        self._name = name
        self._alive = False
        self._req_lock = _thread.allocate_lock()
        self._req_lock.acquire()
        self._done_lock = _thread.allocate_lock()
        self._done_lock.acquire()
        self._handle: ta.Any = None
        self._native_tid: int = 0
        self._stop = False
        self._fn: ta.Callable[[], ta.Any] | None = None
        self._res: ta.Any = None
        self._err: BaseException | None = None
        self._deferred: list[tuple[ta.Callable[..., None], tuple[ta.Any, ...]]] | None = None
        self._run_clean = run_clean
        self._needs_drop = False
        self._burst_store: ScopedStore | None = None

    @property
    def alive(self) -> bool:
        return self._alive

    def _loop(self) -> None:
        _rt.set_thread_disabled(True)
        block_async_signals()
        self._native_tid = _thread.get_native_id() if hasattr(_thread, 'get_native_id') else 0
        hold: ta.Any = None
        try:
            while True:
                self._req_lock.acquire()
                # Drop any retained scratch objects ON `paal-scratch` so freed dicts/lists/tuples push into
                # `paal-scratch`'s own CPython freelists (destroyed on `retire()`), never contaminating `paal-jit`'s
                # freelists with blocks residing inside `paal-scratch`'s mimalloc segments.
                hold = None
                if self._stop:
                    # Drop burst-scoped resources (e.g. QBE instruction memos) on `paal-scratch` before draining
                    # freelists so zero scratch-heap objects survive thread retirement.
                    burst = self._burst_store
                    self._burst_store = None
                    if burst is not None:
                        burst.clear()
                        burst = None
                    # Drain & disable CPython freelists and await one QSBR epoch before exiting.
                    _rt.drain_thread_freelists(True, 50)
                    break
                fn = self._fn
                self._fn = None
                if fn is None:
                    self._done_lock.release()
                    continue
                deferred: list[tuple[ta.Callable[..., None], tuple[ta.Any, ...]]] = []
                _SCRATCH_TLS.active = True
                _SCRATCH_TLS.deferred = deferred
                res: ta.Any = None
                try:
                    res = fn()
                    self._res = res
                    self._err = None
                except BaseException as e:  # noqa: BLE001
                    res = None
                    self._res = None
                    self._err = e
                finally:
                    _SCRATCH_TLS.active = False
                    _SCRATCH_TLS.deferred = None
                    if res is None and self._err is None and not deferred:
                        self._deferred = None
                        hold = None
                        self._needs_drop = False
                    else:
                        self._deferred = deferred or None
                        hold = (res, self._err, deferred)
                        self._needs_drop = True
                    fn = None
                    res = None
                    del deferred
                    self._done_lock.release()
        finally:
            hold = None  # noqa: F841
            burst = self._burst_store
            self._burst_store = None
            if burst is not None:
                burst.clear()
                burst = None
            self._alive = False
            if self._done_lock.locked():
                try:
                    self._done_lock.release()
                except RuntimeError:
                    pass
            # Keep `_rt.set_thread_disabled(True)` through thread exit so teardown never triggers JIT hooks.

    def _ensure_started(self) -> None:
        if self._alive:
            return
        self._stop = False
        if not self._req_lock.locked():
            self._req_lock.acquire()
        if not self._done_lock.locked():
            self._done_lock.acquire()
        self._alive = True
        disable_scratch_runner_code()
        try:
            self._handle = start_joinable_thread(self._loop, daemon=True)
        except BaseException:
            self._alive = False
            self._handle = None
            raise

    def _wait_done(self) -> None:
        while not self._done_lock.acquire(timeout=1.0):
            if not self._alive:
                if self._done_lock.acquire(blocking=False):
                    return
                self._fn = None
                raise RuntimeError(f'{self._name} thread died while servicing compile request')

    @ta.overload
    def run(self, fn: ta.Callable[[], R], commit: None = None) -> R: ...

    @ta.overload
    def run(self, fn: ta.Callable[[], R], commit: ta.Callable[[R], T]) -> T: ...

    def run(
            self,
            fn: ta.Callable[[], R],
            commit: ta.Callable[[R], T] | None = None,
    ) -> R | T:
        """
        Execute `fn()` on the scratch thread, then run deferred clean-heap warmups and `commit(res)` on the clean
        caller thread (or via `self._run_clean` on the dedicated clean-heap committer thread) while `paal-scratch` still
        retains `hold` (preventing cross-thread freelist contamination), and finally instruct `paal-scratch` to drop
        `hold` on its own thread before returning.
        """

        self._ensure_started()
        self._fn = fn
        self._req_lock.release()
        self._wait_done()

        res = self._res
        err = self._err
        deferred = self._deferred
        self._res = None
        self._err = None
        self._deferred = None

        try:
            if deferred or commit is not None:
                def _do_commit() -> ta.Any:
                    if deferred:
                        drain_deferred(deferred)
                    if err is not None:
                        raise err
                    return commit(res) if commit is not None else res

                if self._run_clean is not None:
                    return ta.cast('T', self._run_clean(_do_commit))
                return ta.cast('T', _do_commit())
            if err is not None:
                raise err
            return ta.cast('T', res)
        finally:
            # Drop caller references first (refcount remains >= 1 via `paal-scratch`'s `hold`), then wake
            # `paal-scratch` with `_fn = None` so `hold = None` frees all scratch objects on `paal-scratch` (skipped
            # when `paal-scratch` returned `None` with no error or deferred callbacks).
            res = None
            err = None
            deferred = None
            if self._alive and self._needs_drop:
                self._fn = None
                self._req_lock.release()
                self._wait_done()

    def get_burst_store(self) -> ScopedStore:
        """
        Return the burst-scoped `ScopedStore` owned by this scratch thread (lazily created on `paal-scratch`,
        persisting across compiles in one burst and cleared/freed on `paal-scratch` when the runner retires).
        """

        store = self._burst_store
        if store is None:
            store = ScopedStore()
            self._burst_store = store
        return store

    @ta.overload
    def run_with_store(self, fn: ta.Callable[[ScopedStore], R], commit: None = None) -> R: ...

    @ta.overload
    def run_with_store(self, fn: ta.Callable[[ScopedStore], R], commit: ta.Callable[[R], T]) -> T: ...

    def run_with_store(
            self,
            fn: ta.Callable[[ScopedStore], R],
            commit: ta.Callable[[R], T] | None = None,
    ) -> R | T:
        """Execute `fn(burst_store)` on the scratch thread and optionally commit its result on the clean thread."""

        def _run_scoped() -> R:
            return fn(self.get_burst_store())

        return self.run(_run_scoped, commit) if commit is not None else self.run(_run_scoped)

    def retire(self, *, timeout: float = 5.0, raise_on_timeout: bool = False) -> bool:
        """Stop and join the scratch OS thread (returning True if one was running) to release all scratch segments."""

        handle = self._handle
        if handle is None:
            return False
        native_tid = self._native_tid
        if self._alive:
            self._stop = True
            self._req_lock.release()
        handle.join(timeout)
        joined = handle.is_done()
        if joined:
            wait_os_thread_reaped(native_tid)
        self._handle = None
        self._native_tid = 0
        self._alive = False
        self._stop = False
        self._fn = None
        self._res = None
        self._err = None
        self._deferred = None
        self._needs_drop = False
        self._burst_store = None
        if joined:
            # Scratch thread exited cleanly and cannot touch `_req_lock`/`_done_lock` again; re-lock in place with
            # zero heap allocations so `retire()` cannot raise `MemoryError` under OOM.
            if not self._req_lock.locked():
                self._req_lock.acquire()
            if not self._done_lock.locked():
                self._done_lock.acquire()
        else:
            self._req_lock = _thread.allocate_lock()
            self._req_lock.acquire()
            self._done_lock = _thread.allocate_lock()
            self._done_lock.acquire()
            if raise_on_timeout:
                raise RuntimeError(f'{self._name} thread did not retire within {timeout:.1f}s')
        return True

    def close(self) -> None:
        self.retire()

    def after_fork_child(self) -> None:
        self._handle = None
        self._native_tid = 0
        self._alive = False
        self._stop = False
        self._fn = None
        self._res = None
        self._err = None
        self._deferred = None
        self._needs_drop = False
        self._burst_store = None
        self._req_lock = _thread.allocate_lock()
        self._req_lock.acquire()
        self._done_lock = _thread.allocate_lock()
        self._done_lock.acquire()


def disable_scratch_runner_code() -> None:
    """Disable JIT compilation of `ScratchRunner._loop` and `ThreadRpcWorker._loop`."""

    if _rt.is_installed():
        _rt.disable_code(ScratchRunner._loop.__code__)  # noqa: SLF001
        _rt.disable_code(ThreadRpcWorker._loop.__code__)  # noqa: SLF001
