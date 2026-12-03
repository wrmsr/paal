"""
Clean-heap object pooling for long-lived JIT metadata on free-threaded CPython 3.15t.

CPython 3.15t allocates GC-tracked objects (`dict`, `list`, `tuple`, class instances, locks, weakrefs) from per-thread
mimalloc heaps (`_Py_MIMALLOC_HEAP_GC`) backed by 4 MB segments, and stop-the-world `gc.collect()` linearly scans every
block slot of every live page in every non-empty segment (`_mi_heap_area_visit_blocks`).

When a JIT compile thread allocates tens of thousands of short-lived compiler IR objects (spanning multiple 4 MB
segments) and then allocates a handful of long-lived metadata containers (`md`, `ProfileStore`, `DepSet`, lists/dicts),
those tiny survivors land in peak temporary segments and pin them forever — inflating `gc.collect()` pauses 5-15x.

Refilling small batches of mutable metadata containers on a short-lived virgin thread (with asynchronous signals blocked
and JIT hooks disabled, synchronously joined before returning) packs long-lived metadata densely into shared clean
segments so temporary compiler segments empty completely and return to the OS.
"""
import _signal  # type: ignore[import-not-found]
import atexit
import os
import threading
import types
import typing as ta
import weakref

from . import _rt
from .utils import dataclasses as _dc


T = ta.TypeVar('T')


##


EMPTY_DICT: ta.Mapping[ta.Any, ta.Any] = types.MappingProxyType({})

_OWN_SIGNALS: tuple[str, ...] = (
    'SIGSEGV',
    'SIGBUS',
    'SIGILL',
    'SIGFPE',
    'SIGABRT',
    'SIGTRAP',
    'SIGSYS',
)
_ASYNC_SIGNALS: frozenset[int] | None = None


def _async_signals() -> frozenset[int]:
    global _ASYNC_SIGNALS
    if _ASYNC_SIGNALS is None:
        own = {getattr(_signal, name) for name in _OWN_SIGNALS if hasattr(_signal, name)}
        _ASYNC_SIGNALS = frozenset(s for s in _signal.valid_signals() if s not in own)
    return _ASYNC_SIGNALS


def block_async_signals() -> ta.Any:
    """Block all asynchronous signals on the current thread; return the previous mask (or None)."""

    if not hasattr(_signal, 'pthread_sigmask'):
        return None
    return _signal.pthread_sigmask(_signal.SIG_BLOCK, _async_signals())


def restore_signal_mask(old_mask: ta.Any) -> None:
    if old_mask is not None and hasattr(_signal, 'pthread_sigmask'):
        _signal.pthread_sigmask(_signal.SIG_SETMASK, old_mask)


_CLEAN_LOCK = threading.Lock()
_CLEAN_CALL_LOCK = threading.Lock()
_CLEAN_THREAD: threading.Thread | None = None
_CLEAN_TID: int = -1
_CLEAN_REQ_EV = threading.Event()
_CLEAN_DONE_EV = threading.Event()
_CLEAN_STOP = False
_CLEAN_FN: ta.Callable[..., ta.Any] | None = None
_CLEAN_ARGS: tuple[ta.Any, ...] = ()
_CLEAN_RES: ta.Any = None
_CLEAN_ERR: BaseException | None = None
_CLEAN_ATEXIT_REGISTERED = False
_THREAD_CHANGE_HOOK: ta.Callable[[], None] | None = None


def set_clean_thread_change_hook(hook: ta.Callable[[], None] | None) -> None:
    """Register a callback invoked whenever the persistent clean-heap thread starts or stops."""

    global _THREAD_CHANGE_HOOK
    _THREAD_CHANGE_HOOK = hook


def clean_heap_threads() -> int:
    """Number of currently live persistent clean-heap threads (0 or 1)."""

    t = _CLEAN_THREAD
    return 1 if (t is not None and t.is_alive()) else 0


def _clean_worker(ready: threading.Event) -> None:
    global _CLEAN_TID, _CLEAN_FN, _CLEAN_ARGS, _CLEAN_RES, _CLEAN_ERR
    _rt.set_thread_disabled(True)
    block_async_signals()
    _CLEAN_TID = threading.get_ident()
    ready.set()
    try:
        while True:
            _CLEAN_REQ_EV.wait()
            _CLEAN_REQ_EV.clear()
            if _CLEAN_STOP:
                break
            fn = _CLEAN_FN
            args = _CLEAN_ARGS
            _CLEAN_FN = None
            _CLEAN_ARGS = ()
            if fn is None:
                continue
            try:
                _CLEAN_RES = fn(*args) if args else fn()
                _CLEAN_ERR = None
            except BaseException as e:  # noqa: BLE001
                _CLEAN_RES = None
                _CLEAN_ERR = e
            finally:
                # Drop local strong references before sleeping on `_CLEAN_REQ_EV.wait()` so callers' weakref/lifetime
                # tests never see objects pinned in `paal-pool`'s frame.
                fn = None
                args = ()
                _CLEAN_DONE_EV.set()
    finally:
        _CLEAN_TID = -1
        _rt.set_thread_disabled(False)


def _ensure_clean_thread() -> None:
    global _CLEAN_THREAD, _CLEAN_STOP, _CLEAN_ATEXIT_REGISTERED
    started = False
    with _CLEAN_LOCK:
        if _CLEAN_THREAD is not None and _CLEAN_THREAD.is_alive():
            return
        _CLEAN_STOP = False
        _CLEAN_REQ_EV.clear()
        _CLEAN_DONE_EV.clear()
        if _rt.is_installed():
            _rt.disable_code(_clean_worker.__code__)
        ready = threading.Event()
        t = threading.Thread(target=_clean_worker, args=(ready,), name='paal-pool', daemon=True)
        old_mask = block_async_signals()
        try:
            t.start()
        finally:
            restore_signal_mask(old_mask)
        ready.wait(timeout=5.0)
        _CLEAN_THREAD = t
        started = True
        if not _CLEAN_ATEXIT_REGISTERED:
            _CLEAN_ATEXIT_REGISTERED = True
            atexit.register(_shutdown_clean_at_exit)

    if started and (hook := _THREAD_CHANGE_HOOK) is not None:
        hook()


def _shutdown_clean_at_exit() -> None:
    try:
        shutdown_clean_heap()
    except Exception:  # noqa: BLE001, S110
        pass


def shutdown_clean_heap() -> None:
    """Stop the persistent clean-heap thread cleanly (called on `JitRuntime.shutdown()` and interpreter exit)."""

    global _CLEAN_THREAD, _CLEAN_STOP
    stopped = False
    with _CLEAN_CALL_LOCK:
        with _CLEAN_LOCK:
            t = _CLEAN_THREAD
            if t is None or not t.is_alive():
                _CLEAN_THREAD = None
                return
            _CLEAN_STOP = True
            _CLEAN_REQ_EV.set()
        t.join(timeout=5.0)
        with _CLEAN_LOCK:
            _CLEAN_THREAD = None
            _CLEAN_STOP = False
        stopped = True

    if stopped and (hook := _THREAD_CHANGE_HOOK) is not None:
        hook()


def run_on_clean_heap(fn: ta.Callable[..., T], *args: ta.Any) -> T:
    """
    Run `fn(*args)` on the dedicated persistent clean-heap thread (`paal-pool`) so long-lived JIT metadata packs
    densely into shared mimalloc segments instead of pinning sparse 4 MB temporary compiler segments. Re-entrant safe.
    """

    if threading.get_ident() == _CLEAN_TID:
        return fn(*args) if args else fn()

    global _CLEAN_FN, _CLEAN_ARGS, _CLEAN_RES, _CLEAN_ERR
    with _CLEAN_CALL_LOCK:
        _ensure_clean_thread()
        _CLEAN_DONE_EV.clear()
        _CLEAN_FN = fn
        _CLEAN_ARGS = args
        _CLEAN_REQ_EV.set()
        _CLEAN_DONE_EV.wait()
        err = _CLEAN_ERR
        res = _CLEAN_RES
        _CLEAN_RES = None
        _CLEAN_ERR = None
        if err is not None:
            raise err
        return ta.cast('T', res)


def clean_weakref(
        obj: T,
        callback: ta.Callable[[weakref.ref[T]], ta.Any] | None = None,
) -> weakref.ref[T]:
    """Allocate a `weakref.ref` on the dense clean heap."""

    if callback is None:
        return run_on_clean_heap(weakref.ref, obj)
    return run_on_clean_heap(weakref.ref, obj, callback)


_dc.set_clean_alloc(run_on_clean_heap)


def _reset_after_fork() -> None:
    global _CLEAN_LOCK, _CLEAN_CALL_LOCK, _CLEAN_THREAD, _CLEAN_TID, _CLEAN_REQ_EV, _CLEAN_DONE_EV
    global _CLEAN_STOP, _CLEAN_FN, _CLEAN_ARGS, _CLEAN_RES, _CLEAN_ERR, _REFILL_LOCK
    _CLEAN_LOCK = threading.Lock()
    _CLEAN_CALL_LOCK = threading.Lock()
    _CLEAN_THREAD = None
    _CLEAN_TID = -1
    _CLEAN_REQ_EV = threading.Event()
    _CLEAN_DONE_EV = threading.Event()
    _CLEAN_STOP = False
    _CLEAN_FN = None
    _CLEAN_ARGS = ()
    _CLEAN_RES = None
    _CLEAN_ERR = None
    _REFILL_LOCK = threading.Lock()
    for p in _POOLS:
        p._lock = threading.Lock()  # noqa: SLF001


if hasattr(os, 'register_at_fork'):
    os.register_at_fork(after_in_child=_reset_after_fork)


_REFILL_LOCK = threading.Lock()
_POOLS: list[CleanPool[ta.Any]] = []


def _refill_low_pools(trigger: CleanPool[ta.Any]) -> None:
    # Refill all currently-empty/low pools together on ONE virgin thread so every pool's objects pack into the same
    # shared 4 MB mimalloc segment rather than opening one segment per pool type.
    with _REFILL_LOCK:
        need: list[CleanPool[ta.Any]] = []
        for p in _POOLS:
            with p._lock:  # noqa: SLF001
                if p is trigger or len(p._items) < p._batch // 4:  # noqa: SLF001
                    need.append(p)
        if not need:
            return

        def make_all() -> list[tuple[CleanPool[ta.Any], list[ta.Any]]]:
            return [(p, p._make_batch()) for p in need]  # noqa: SLF001

        batches = run_on_clean_heap(make_all)
        for p, items in batches:
            with p._lock:  # noqa: SLF001
                p._items.extend(items)  # noqa: SLF001


class CleanPool(ta.Generic[T]):
    """Thread-safe pool of pre-allocated objects packed densely on clean mimalloc segments."""

    __slots__ = (
        '_factory',
        '_batch',
        '_lock',
        '_items',
    )

    def __init__(self, factory: ta.Callable[[], T], batch: int = 256) -> None:
        super().__init__()

        self._factory = factory
        self._batch = batch
        self._lock = threading.Lock()
        self._items: list[T] = []
        _POOLS.append(self)

    def acquire(self) -> T:
        with self._lock:
            if self._items:
                return self._items.pop()
        _refill_low_pools(self)
        with self._lock:
            if self._items:
                return self._items.pop()
        return self._factory()

    def recycle(self, item: T) -> None:
        with self._lock:
            if len(self._items) < self._batch * 2:
                self._items.append(item)

    def _make_batch(self) -> list[T]:
        factory = self._factory
        return [factory() for _ in range(self._batch)]


_DICT_POOL: CleanPool[dict[ta.Any, ta.Any]] = CleanPool(dict, batch=512)
_LIST_POOL: CleanPool[list[ta.Any]] = CleanPool(list, batch=512)


def new_dict() -> dict[ta.Any, ta.Any]:
    """Return an empty `dict` allocated on a clean dense mimalloc segment."""

    return _DICT_POOL.acquire()


def new_list() -> list[ta.Any]:
    """Return an empty `list` allocated on a clean dense mimalloc segment."""

    return _LIST_POOL.acquire()


def new_dict_from(mapping: ta.Mapping[ta.Any, ta.Any]) -> ta.Mapping[ta.Any, ta.Any]:
    """Return `EMPTY_DICT` when empty, else a clean-heap `dict` copied from `mapping`."""

    if not mapping:
        return EMPTY_DICT
    out = _DICT_POOL.acquire()
    out.update(mapping)
    return out


def new_list_from(items: ta.Iterable[ta.Any]) -> list[ta.Any] | tuple[()]:
    """Return the immortal empty tuple `()` when empty, else a clean-heap `list` populated from `items`."""

    it = iter(items)
    try:
        first = next(it)
    except StopIteration:
        return ()
    out = _LIST_POOL.acquire()
    out.append(first)
    out.extend(it)
    return out
