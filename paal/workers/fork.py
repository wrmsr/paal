"""
Central worker registry and `os.register_at_fork` lifecycle coordination (via `paal.utils.forkhooks.ForkHook`).

Before `os.fork()`:
1. Activates cooperative compile cancellation (`begin_compile_cancel`).
2. Signals registered runtimes to stop taking new compile work.
3. Aborts ONLY actively mid-RPC subprocess workers (leaving idle parent workers alive and warm!).
4. Joins all runtime OS threads (`jit-worker-*`, `jit-scratch-*`, `jit-clean`) so zero PAAL background threads exist at
   the instant `fork()` executes.
5. Reaps any dead idle subprocess workers.

After `os.fork()`:
- In parent: clears cancellation and resumes runtime worker threads (idle subprocess workers remain warm).
- In child: resets cancellation, detaches and closes inherited subprocess pipe FDs without touching parent PIDs, and
  restarts runtime worker threads in the child while keeping parent's already-compiled native code live.
"""
import threading
import typing as ta
import weakref

from .. import _rt
from ..utils.forkhooks import ForkHook
from .base import begin_compile_cancel
from .base import end_compile_cancel
from .base import reset_compile_cancel_after_fork


if ta.TYPE_CHECKING:
    from .base import WorkerPool
    from .subproc import SubprocWorkerClient


##


class ForkQuiesceTarget(ta.Protocol):
    """Protocol implemented by runtime controllers (e.g. `JitRuntime`) participating in fork quiesce."""

    def prepare_quiesce_before_fork(self) -> None: ...

    def join_before_fork(self) -> None: ...

    def resume_after_fork_parent(self) -> None: ...

    def reset_after_fork_child(self) -> None: ...


_registry_lock = threading.Lock()
_targets: list[weakref.ref[ForkQuiesceTarget]] = []
_pools: list[weakref.ref[WorkerPool[ta.Any]]] = []
_clients: list[weakref.ref[SubprocWorkerClient]] = []


def _live_refs(refs: list[weakref.ref[ta.Any]]) -> list[ta.Any]:
    live: list[ta.Any] = []
    kept: list[weakref.ref[ta.Any]] = []
    for r in refs:
        obj = r()
        if obj is not None:
            live.append(obj)
            kept.append(r)
    refs[:] = kept
    return live


def _add_weak(refs: list[weakref.ref[ta.Any]], obj: ta.Any) -> None:
    for r in refs:
        if r() is obj:
            return
    refs.append(weakref.ref(obj))


def _remove_weak(refs: list[weakref.ref[ta.Any]], obj: ta.Any) -> None:
    refs[:] = [r for r in refs if (o := r()) is not None and o is not obj]


def register_fork_target(target: ForkQuiesceTarget) -> None:
    with _registry_lock:
        _add_weak(_targets, target)
    ensure_fork_hook_installed()


def unregister_fork_target(target: ForkQuiesceTarget) -> None:
    with _registry_lock:
        _remove_weak(_targets, target)


def register_worker_pool(pool: WorkerPool[ta.Any]) -> None:
    with _registry_lock:
        _add_weak(_pools, pool)
    ensure_fork_hook_installed()


def register_subproc_client(client: SubprocWorkerClient) -> None:
    with _registry_lock:
        _add_weak(_clients, client)
    ensure_fork_hook_installed()


def abort_all_active_subprocs() -> None:
    """Abort every currently mid-RPC subprocess worker (leaving idle workers untouched)."""

    with _registry_lock:
        pools = _live_refs(_pools)
        clients = _live_refs(_clients)
    for pool in pools:
        try:
            pool.abort_active()
        except Exception:  # noqa: BLE001, S110
            pass
    for cli in clients:
        try:
            cli.abort_if_active()
        except Exception:  # noqa: BLE001, S110
            pass


def reap_all_idle_subprocs() -> int:
    """Reap dead idle subprocess workers across all registered pools and standalone clients."""

    with _registry_lock:
        pools = _live_refs(_pools)
        clients = _live_refs(_clients)
    reaped = 0
    for pool in pools:
        try:
            reaped += pool.reap_idle()
        except Exception:  # noqa: BLE001, S110
            pass
    for cli in clients:
        try:
            if not cli.in_flight and cli.reap_if_dead():
                reaped += 1
        except Exception:  # noqa: BLE001, S110
            pass
    return reaped


##


class PaalForkHook(ForkHook):
    # Runs after `ForkDepthTracker` (`-1000`).
    _hook_priority = 0

    @classmethod
    def _before_fork(cls) -> None:
        prev_disabled = _rt.is_thread_disabled()
        if not prev_disabled:
            _rt.set_thread_disabled(True)
        try:
            begin_compile_cancel()
            with _registry_lock:
                targets = _live_refs(_targets)
                pools = _live_refs(_pools)
                clients = _live_refs(_clients)

            for tgt in targets:
                tgt.prepare_quiesce_before_fork()

            # Abort only actively mid-RPC subprocesses so joining threads unblock immediately while idle subprocs stay
            # warm.
            for pool in pools:
                try:
                    pool.abort_active()
                except Exception:  # noqa: BLE001, S110
                    pass
            for cli in clients:
                try:
                    cli.abort_if_active()
                except Exception:  # noqa: BLE001, S110
                    pass

            for tgt in targets:
                tgt.join_before_fork()

            for pool in pools:
                try:
                    pool.reap_idle()
                except Exception:  # noqa: BLE001, S110
                    pass
            for cli in clients:
                try:
                    if not cli.in_flight:
                        cli.reap_if_dead()
                except Exception:  # noqa: BLE001, S110
                    pass
        finally:
            if not prev_disabled:
                _rt.set_thread_disabled(False)

    @classmethod
    def _after_fork_in_parent(cls) -> None:
        prev_disabled = _rt.is_thread_disabled()
        if not prev_disabled:
            _rt.set_thread_disabled(True)
        try:
            end_compile_cancel()
            with _registry_lock:
                targets = _live_refs(_targets)
            for tgt in targets:
                tgt.resume_after_fork_parent()
        finally:
            if not prev_disabled:
                _rt.set_thread_disabled(False)

    @classmethod
    def _after_fork_in_child(cls) -> None:
        prev_disabled = _rt.is_thread_disabled()
        if not prev_disabled:
            _rt.set_thread_disabled(True)
        try:
            global _registry_lock
            _registry_lock = threading.Lock()
            reset_compile_cancel_after_fork()

            targets = _live_refs(_targets)
            pools = _live_refs(_pools)
            clients = _live_refs(_clients)

            # Detach & close inherited parent subprocess FDs BEFORE restarting any child threads.
            for pool in pools:
                try:
                    pool.after_fork_child()
                except Exception:  # noqa: BLE001, S110
                    pass
            for cli in clients:
                try:
                    cli.after_fork_child()
                except Exception:  # noqa: BLE001, S110
                    pass

            for tgt in targets:
                tgt.reset_after_fork_child()
        finally:
            if not prev_disabled:
                _rt.set_thread_disabled(False)


def ensure_fork_hook_installed() -> bool:
    return PaalForkHook.install()
