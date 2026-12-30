"""
Shared worker abstractions, exceptions, cooperative compile cancellation, and generic checkout pools.

Provides a unified request/response interface (`RpcWorker`) and pooling (`WorkerPool`) across runtime thread workers,
subprocess workers, and potential future isolation backends (e.g. subinterpreters).
"""
import contextlib
import threading
import typing as ta
import weakref


W = ta.TypeVar('W', bound='RpcWorker')


##
# Exceptions & cooperative compile cancellation


class WorkerError(RuntimeError):
    """Base error for runtime worker transport/lifecycle failures."""


class WorkerClosedError(WorkerError):
    """Raised when attempting to use a closed worker."""


class WorkerCrashedError(WorkerError):
    """Raised when a worker exits unexpectedly or its channel breaks."""


class WorkerTimeoutError(WorkerError):
    """Raised when a worker RPC exceeds its deadline."""


class WorkerAbortedError(WorkerError):
    """Raised when an in-flight worker RPC is aborted (e.g. for `os.fork()` quiesce or runtime shutdown)."""


class CompileCancelled(BaseException):
    """
    Cooperative cancellation raised inside compile workers when the runtime quiesces for `os.fork()` or shutdown.

    Inherits from `BaseException` (like `KeyboardInterrupt` and `asyncio.CancelledError`) so speculative `except
    Exception:` blocks inside compiler passes cannot accidentally swallow cancellation and record a spurious failure.
    """


_cancel_lock = threading.Lock()
_cancel_depth = 0


def begin_compile_cancel() -> None:
    """Increment the cooperative compile cancellation depth (nestable across concurrent shutdown/fork)."""

    global _cancel_depth
    with _cancel_lock:
        _cancel_depth += 1


def end_compile_cancel() -> None:
    """Decrement the cooperative compile cancellation depth."""

    global _cancel_depth
    with _cancel_lock:
        if _cancel_depth > 0:
            _cancel_depth -= 1


def reset_compile_cancel_after_fork() -> None:
    """Reset cancellation state cleanly in a forked child process."""

    global _cancel_lock, _cancel_depth
    _cancel_lock = threading.Lock()
    _cancel_depth = 0


def is_compile_cancelled() -> bool:
    """Fast lock-free check for whether compile workers should cooperatively cancel."""

    return _cancel_depth > 0


def check_compile_cancelled() -> None:
    """Raise `CompileCancelled` if cooperative compile cancellation is currently active."""

    if _cancel_depth > 0:
        raise CompileCancelled('compile cancelled for runtime quiesce')


##
# Shared request/response worker protocol & generic lease pool


class RpcWorker(ta.Protocol):
    """Common request/response interface shared by thread, subprocess, and future subinterpreter workers."""

    @property
    def alive(self) -> bool: ...

    def call(self, req: ta.Any, *, timeout: float | None = None) -> ta.Any: ...

    def abort(self) -> None: ...

    def close(self) -> None: ...

    def after_fork_child(self) -> None: ...


def _close_pool_clients(
        lock: threading.Lock,
        clients: list[ta.Any],
        idle: list[ta.Any],
        active: set[ta.Any],
) -> None:
    with lock:
        to_close = list(clients)
        clients.clear()
        idle.clear()
        active.clear()
    for cli in to_close:
        try:
            cli.close()
        except Exception:  # noqa: BLE001, S110
            pass


class WorkerPool(ta.Generic[W]):
    """
    Reusable checkout pool of `RpcWorker` instances with active-vs-idle tracking, zombie reaping, and fork safety.

    - `lease()` checks out an idle worker (reaping any dead idle workers along the way) or spawns a new one via
      `factory()`.
    - `abort_active()` aborts ONLY workers currently mid-RPC (`_active`), leaving idle workers warm across `os.fork()`.
    - `after_fork_child()` detaches all inherited workers in a forked child (closing pipe FDs without signaling parent
      PIDs) and resets the pool so the child lazily spawns its own workers on demand.
    """

    def __init__(
            self,
            factory: ta.Callable[[], W],
            *,
            register: bool = True,
    ) -> None:
        super().__init__()

        self._factory = factory
        self._lock = threading.Lock()
        self._clients: list[W] = []
        self._idle: list[W] = []
        self._active: set[W] = set()
        self._closed = False
        self._finalizer = weakref.finalize(
            self,
            _close_pool_clients,
            self._lock,
            self._clients,
            self._idle,
            self._active,
        )
        if register:
            from .fork import register_worker_pool  # noqa: PLC0415

            register_worker_pool(self)

    @property
    def clients(self) -> list[W]:
        with self._lock:
            return list(self._clients)

    @property
    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    @property
    def idle_count(self) -> int:
        with self._lock:
            return len(self._idle)

    def _is_closed(self) -> bool:
        return self._closed

    def _take_idle_locked(self) -> tuple[W | None, list[W]]:
        dead: list[W] = []
        while self._idle:
            cli = self._idle.pop()
            if cli.alive:
                return cli, dead
            try:
                self._clients.remove(cli)
            except ValueError:
                pass
            dead.append(cli)
        return None, dead

    @contextlib.contextmanager
    def lease(self) -> ta.Iterator[W]:
        with self._lock:
            if self._closed:
                raise WorkerClosedError('worker pool is closed')
            cli, dead = self._take_idle_locked()
            if cli is not None:
                self._active.add(cli)

        for d in dead:
            try:
                d.close()
            except Exception:  # noqa: BLE001, S110
                pass

        if cli is None:
            cli = self._factory()
            with self._lock:
                if self._is_closed():
                    close_new = True
                else:
                    close_new = False
                    self._clients.append(cli)
                    self._active.add(cli)
            if close_new:
                cli.close()
                raise WorkerClosedError('worker pool is closed')

        try:
            yield cli
        finally:
            close_now = False
            with self._lock:
                self._active.discard(cli)
                if self._closed or not cli.alive:
                    close_now = True
                    try:
                        self._clients.remove(cli)
                    except ValueError:
                        pass
                else:
                    self._idle.append(cli)
            if close_now:
                try:
                    cli.close()
                except Exception:  # noqa: BLE001, S110
                    pass

    def get(self) -> W:
        with self._lock:
            if self._closed:
                raise WorkerClosedError('worker pool is closed')
            if self._idle:
                return self._idle[-1]
            if self._clients:
                return self._clients[0]
        cli = self._factory()
        with self._lock:
            if self._is_closed():
                close_new = True
            else:
                close_new = False
                self._clients.append(cli)
                self._idle.append(cli)
        if close_new:
            cli.close()
            raise WorkerClosedError('worker pool is closed')
        return cli

    def abort_active(self) -> None:
        """Abort any workers currently mid-RPC without disturbing idle warm workers."""

        with self._lock:
            active = list(self._active)
        for cli in active:
            try:
                cli.abort()
            except Exception:  # noqa: BLE001, S110
                pass

    def reap_idle(self) -> int:
        """Close and remove any dead idle workers so no zombie processes linger."""

        dead: list[W] = []
        with self._lock:
            still_idle: list[W] = []
            for cli in self._idle:
                if cli.alive:
                    still_idle.append(cli)
                else:
                    dead.append(cli)
                    try:
                        self._clients.remove(cli)
                    except ValueError:
                        pass
            self._idle[:] = still_idle
        for cli in dead:
            try:
                cli.close()
            except Exception:  # noqa: BLE001, S110
                pass
        return len(dead)

    def close_all(self) -> None:
        with self._lock:
            self._closed = True
            active = list(self._active)
        for cli in active:
            try:
                cli.abort()
            except Exception:  # noqa: BLE001, S110
                pass
        self._finalizer()

    def after_fork_child(self) -> None:
        """Detach all inherited workers in a forked child without signaling parent PIDs."""

        self._lock = threading.Lock()
        to_detach = list(self._clients)
        self._clients.clear()
        self._idle.clear()
        self._active.clear()
        for cli in to_detach:
            try:
                cli.after_fork_child()
            except Exception:  # noqa: BLE001, S110
                pass
        self._finalizer.detach()
        self._finalizer = weakref.finalize(
            self,
            _close_pool_clients,
            self._lock,
            self._clients,
            self._idle,
            self._active,
        )
