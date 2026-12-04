"""
Clean-heap object pooling for long-lived JIT metadata on free-threaded CPython 3.15t.

CPython 3.15t allocates GC-tracked objects (`dict`, `list`, `tuple`, class instances, locks, weakrefs) from per-thread
mimalloc heaps (`_Py_MIMALLOC_HEAP_GC`) backed by 4 MB segments, and stop-the-world `gc.collect()` linearly scans every
block slot of every live page in every non-empty segment (`_mi_heap_area_visit_blocks`).

When a JIT compile thread allocates tens of thousands of short-lived compiler IR objects (spanning multiple 4 MB
segments) and then allocates a handful of long-lived metadata containers (`md`, `ProfileStore`, `DepSet`, lists/dicts),
those tiny survivors land in peak temporary segments and pin them forever — inflating `gc.collect()` pauses 5-15x.

Dispatching long-lived allocations and pool refills onto a dedicated persistent daemon thread (`paal-pool`, with
asynchronous signals blocked and JIT hooks disabled) packs long-lived metadata densely into shared clean segments so
temporary compiler segments empty completely and return to the OS.
"""
import _signal  # type: ignore[import-not-found]
import atexit
import collections
import os
import threading
import types
import typing as ta
import weakref

from . import _rt
from .utils.abstract import NotInstantiable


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


##


class _CleanRequest:
    __slots__ = (
        'fn',
        'args',
        'done',
        'res',
        'err',
    )

    def __init__(self, fn: ta.Callable[..., ta.Any], args: tuple[ta.Any, ...]) -> None:
        super().__init__()

        self.fn: ta.Callable[..., ta.Any] | None = fn
        self.args: tuple[ta.Any, ...] = args
        self.done: threading.Event = threading.Event()
        self.res: ta.Any = None
        self.err: BaseException | None = None


@ta.final
class _CleanWorker(NotInstantiable):
    def __init_subclass__(cls, **kwargs: ta.Any) -> None:
        raise TypeError

    #

    # Lock discipline:
    # - `_lock` (backing `_cond`) is ONLY held for short queue/state transitions and thread startup, NEVER across
    #   waiting for request completion (`req.done.wait()`), NEVER across running `fn(*args)`, and NEVER across
    #   `_thread_change_hook()`.
    # - Callers MUST NOT hold locks that `fn(*args)` or GC/weakref callbacks on `paal-pool` could acquire.
    # - Fork order: `_lock` -> each `CleanPool._lock` in `_pools` order (neither is ever nested in normal execution).
    _lock: ta.ClassVar[threading.Lock] = threading.Lock()
    _cond: ta.ClassVar[threading.Condition] = threading.Condition(_lock)
    _queue: ta.ClassVar[collections.deque[_CleanRequest]] = collections.deque()

    _thread: ta.ClassVar[threading.Thread | None] = None
    _tid: ta.ClassVar[int] = -1
    _stop: ta.ClassVar[bool] = False
    _stopping: ta.ClassVar[bool] = False
    _atexit_registered: ta.ClassVar[bool] = False
    _fork_registered: ta.ClassVar[bool] = False

    _thread_change_hook: ta.ClassVar[ta.Callable[[], None] | None] = None

    _pools: ta.ClassVar[list[CleanPool[ta.Any]]] = []
    _fork_pools: ta.ClassVar[tuple[CleanPool[ta.Any], ...]] = ()

    #

    @classmethod
    def set_thread_change_hook(cls, hook: ta.Callable[[], None] | None) -> None:
        with cls._lock:
            cls._thread_change_hook = hook

    @classmethod
    def _fire_thread_change_hook(cls) -> None:
        with cls._lock:
            hook = cls._thread_change_hook
        if hook is not None:
            hook()

    @classmethod
    def thread_count(cls) -> int:
        with cls._lock:
            t = cls._thread
        return 1 if (t is not None and t.is_alive()) else 0

    @classmethod
    def disable_code(cls) -> None:
        if _rt.is_installed():
            _rt.disable_code(cls._worker_loop.__func__.__code__)  # type: ignore[attr-defined]

    #

    @classmethod
    def _install_fork_hooks_locked(cls) -> None:
        if not cls._fork_registered and hasattr(os, 'register_at_fork'):
            cls._fork_registered = True
            os.register_at_fork(
                before=cls._before_fork,
                after_in_parent=cls._after_fork_in_parent,
                after_in_child=cls._after_fork_in_child,
            )

    @classmethod
    def register_pool(cls, pool: CleanPool[ta.Any]) -> None:
        with cls._lock:
            cls._pools.append(pool)
            cls._install_fork_hooks_locked()

    @classmethod
    def pools_snapshot(cls) -> tuple[CleanPool[ta.Any], ...]:
        with cls._lock:
            return tuple(cls._pools)

    @classmethod
    def _before_fork(cls) -> None:
        cls._lock.acquire()
        pools = tuple(cls._pools)
        cls._fork_pools = pools
        for p in pools:
            p._lock.acquire()  # noqa: SLF001

    @classmethod
    def _after_fork_in_parent(cls) -> None:
        pools = cls._fork_pools
        cls._fork_pools = ()
        for p in reversed(pools):
            p._lock.release()  # noqa: SLF001
        cls._lock.release()

    @classmethod
    def _after_fork_in_child(cls) -> None:
        pools = cls._fork_pools
        cls._fork_pools = ()
        for p in pools:
            p._lock = threading.Lock()  # noqa: SLF001
        cls._lock = threading.Lock()
        cls._cond = threading.Condition(cls._lock)
        cls._queue = collections.deque()
        cls._thread = None
        cls._tid = -1
        cls._stop = False
        cls._stopping = False
        cls._thread_change_hook = None

    #

    @classmethod
    def _worker_loop(cls) -> None:
        _rt.set_thread_disabled(True)
        block_async_signals()
        cur = threading.current_thread()
        with cls._cond:
            cls._tid = threading.get_ident()
        try:
            while True:
                with cls._cond:
                    while not cls._queue and not cls._stop:
                        cls._cond.wait()
                    if not cls._queue and cls._stop:
                        break
                    req = cls._queue.popleft()

                fn = req.fn
                args = req.args
                try:
                    if fn is not None:
                        req.res = fn(*args) if args else fn()
                except BaseException as e:  # noqa: BLE001
                    req.err = e
                finally:
                    # Drop strong references on `paal-pool` before sleeping so callers' weakref/lifetime checks never
                    # see objects pinned in this frame. (The caller's `run()` frame still holds `fn`/`args` until it
                    # returns, so dropping them here does not invoke finalizers on `paal-pool`.)
                    req.fn = None
                    req.args = ()
                    fn = None
                    args = ()
                    req.done.set()
                    del req
        finally:
            with cls._cond:
                if cls._thread is cur:
                    cls._tid = -1
                    cls._thread = None
                while cls._queue:
                    dropped = cls._queue.popleft()
                    dropped.fn = None
                    dropped.args = ()
                    dropped.err = RuntimeError('paal clean-heap worker stopped')
                    dropped.done.set()
                cls._cond.notify_all()
            _rt.set_thread_disabled(False)

    @classmethod
    def _start_locked(cls) -> threading.Thread:
        cls._stop = False
        cls.disable_code()
        t = threading.Thread(target=cls._worker_loop, name='paal-pool', daemon=True)
        old_mask = block_async_signals()
        try:
            t.start()
        finally:
            restore_signal_mask(old_mask)
        cls._thread = t
        if not cls._atexit_registered:
            cls._atexit_registered = True
            atexit.register(cls._shutdown_at_exit)
        cls._install_fork_hooks_locked()
        return t

    @classmethod
    def _shutdown_at_exit(cls) -> None:
        try:
            cls.shutdown()
        except Exception:  # noqa: BLE001, S110
            pass

    @classmethod
    def shutdown(cls) -> None:
        if threading.get_ident() == cls._tid:
            raise RuntimeError('cannot shut down clean-heap worker from within clean-heap worker thread')

        stopped = False
        while True:
            with cls._cond:
                while cls._stopping:
                    cls._cond.wait()
                t = cls._thread
                if t is None or not t.is_alive():
                    cls._thread = None
                    cls._tid = -1
                    cls._stop = False
                    break
                cls._stop = True
                cls._stopping = True
                cls._cond.notify_all()

            try:
                t.join(timeout=5.0)
            finally:
                with cls._cond:
                    alive = t.is_alive()
                    if cls._thread is t and not alive:
                        cls._thread = None
                        cls._tid = -1
                    cls._stop = False
                    cls._stopping = False
                    cls._cond.notify_all()
            stopped = not alive
            break

        if stopped:
            cls._fire_thread_change_hook()

    @classmethod
    def run(cls, fn: ta.Callable[..., T], *args: ta.Any) -> T:
        if threading.get_ident() == cls._tid:
            return fn(*args) if args else fn()

        req = _CleanRequest(fn, args)
        started = False

        try:
            with cls._cond:
                while cls._stopping:
                    cls._cond.wait()

                t = cls._thread
                if t is None or not t.is_alive():
                    t = cls._start_locked()
                    started = True

                cls._queue.append(req)
                cls._cond.notify()

            while not req.done.wait(timeout=1.0):
                with cls._cond:
                    if req.done.is_set():
                        break
                    if not t.is_alive():
                        raise RuntimeError('paal clean-heap worker thread died while servicing request')
        finally:
            if started:
                cls._fire_thread_change_hook()

        err = req.err
        res = req.res
        req.res = None
        req.err = None
        if err is not None:
            raise err
        return ta.cast('T', res)


##


def set_clean_thread_change_hook(hook: ta.Callable[[], None] | None) -> None:
    """Register a callback invoked whenever the persistent clean-heap thread starts or stops."""

    _CleanWorker.set_thread_change_hook(hook)


def clean_heap_threads() -> int:
    """Number of currently live persistent clean-heap threads (0 or 1)."""

    return _CleanWorker.thread_count()


def disable_clean_worker_code() -> None:
    """Disable JIT compilation of the clean-heap worker loop."""

    _CleanWorker.disable_code()


def shutdown_clean_heap() -> None:
    """Stop the persistent clean-heap thread cleanly (called on `JitRuntime.shutdown()` and interpreter exit)."""

    _CleanWorker.shutdown()


def run_on_clean_heap(fn: ta.Callable[..., T], *args: ta.Any) -> T:
    """
    Run `fn(*args)` on the dedicated persistent clean-heap thread (`paal-pool`) so long-lived JIT metadata packs
    densely into shared mimalloc segments instead of pinning sparse 4 MB temporary compiler segments. Re-entrant safe.
    """

    return _CleanWorker.run(fn, *args)


def clean_weakref(
        obj: T,
        callback: ta.Callable[[weakref.ref[T]], ta.Any] | None = None,
) -> weakref.ref[T]:
    """Allocate a `weakref.ref` on the dense clean heap."""

    if callback is None:
        return run_on_clean_heap(weakref.ref, obj)
    return run_on_clean_heap(weakref.ref, obj, callback)


##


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
        _CleanWorker.register_pool(self)

    @classmethod
    def _refill_low(cls, trigger: CleanPool[ta.Any]) -> None:
        # Refill all currently-empty/low pools together on `paal-pool` so every pool's objects pack into the same
        # shared 4 MB mimalloc segment rather than opening one segment per pool type. Executing the check+make+extend
        # inside `run_on_clean_heap` serializes refills without a separate `_REFILL_LOCK` (avoiding lock-order cycles
        # when a callable running on `paal-pool` triggers a pool miss).
        def _refill() -> None:
            pools = _CleanWorker.pools_snapshot()
            need: list[CleanPool[ta.Any]] = []
            for p in pools:
                with p._lock:  # noqa: SLF001
                    if (p is trigger and not p._items) or len(p._items) < p._batch // 4:  # noqa: SLF001
                        need.append(p)
            if not need:
                return
            batches = [(p, p._make_batch()) for p in need]  # noqa: SLF001
            for p, items in batches:
                with p._lock:  # noqa: SLF001
                    p._items.extend(items)  # noqa: SLF001

        run_on_clean_heap(_refill)

    def acquire(self) -> T:
        with self._lock:
            if self._items:
                return self._items.pop()
        self._refill_low(self)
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
