"""
Clean-heap object pooling for long-lived JIT metadata on free-threaded CPython 3.14t.

CPython 3.14t allocates GC-tracked objects (`dict`, `list`, `tuple`, class instances, locks, weakrefs) from per-thread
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
import threading
import types
import typing as ta

from . import _rt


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


def run_on_clean_heap(fn: ta.Callable[[], T]) -> T:
    """Run `fn()` on a fresh short-lived thread with a virgin mimalloc GC heap, blocking signals and JIT hooks."""

    box: list[T] = []
    err: list[BaseException] = []

    def target() -> None:
        block_async_signals()
        _rt.set_thread_disabled(True)
        try:
            box.append(fn())
        except BaseException as e:  # noqa: BLE001
            err.append(e)
        finally:
            _rt.set_thread_disabled(False)

    t = threading.Thread(target=target, name='paal-pool', daemon=True)
    # Block async signals across `t.start()` so `paal-pool` inherits the blocked mask from birth via `pthread_create`,
    # leaving zero window where it can accept a signal even if invoked from a thread with unblocked signals.
    old_mask = block_async_signals()
    try:
        t.start()
    finally:
        restore_signal_mask(old_mask)
    t.join()
    if err:
        raise err[0]
    return box[0]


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
