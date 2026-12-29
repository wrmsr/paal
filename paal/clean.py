"""
Clean-coordinator vs. ephemeral-scratch-thread isolation for free-threaded CPython 3.15t.

CPython 3.15t allocates GC-tracked objects from per-thread mimalloc heaps (`_Py_MIMALLOC_HEAP_GC` and
`_Py_MIMALLOC_HEAP_GC_PRE`) backed by 32 MiB segments (64 KiB pages on 64-bit), and stop-the-world `gc.collect()`
linearly scans every block slot of every live page in every non-empty segment. If a compile thread allocates tens of
thousands of ephemeral compiler IR objects and retains even a handful of GC-tracked metadata objects on the same thread
heap, those survivors pin peak scratch segments forever — inflating `gc.collect()` pauses 5-15x.

The structural boundary here inverts that:
- Clean `paal-jit` threads own runtime state, `CodeMap`, `codedicts`, `ProfileStore`, lazy compiler imports, and commit
  logic, and never run scratch HIR/MIR/QBE passes.
- Each `paal-jit` slot owns a lazy, ephemeral `ScratchRunner` thread (`paal-scratch`) that runs only the scratch compile
  pass (`is_scratch_thread() == True`) and exits completely when idle, returning 100% of its mimalloc segments to the
  OS.
- On return to the clean thread, `clone_clean_metadata()` performs a single fail-closed clone/adoption of retained
  metadata onto the clean thread's dense mimalloc heap, and drains any deferred one-shot cache warmups on the clean
  thread.
"""
import _signal  # type: ignore[import-not-found]
import _thread
import struct
import threading
import types
import typing as ta

from . import _rt


T = ta.TypeVar('T')
R = ta.TypeVar('R')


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
    _SCRATCH_TLS.caches = None
    _SCRATCH_TLS.burst_caches = None
    _rt.drain_thread_freelists(True, wait_ms)


def get_scratch_cache(name: str) -> dict[ta.Any, ta.Any] | None:
    """
    Return a thread-local ephemeral cache dict scoped to the current `paal-scratch` compile request (cleared after
    each request and on `retire()`), or `None` when called outside a scratch thread.
    """

    if not getattr(_SCRATCH_TLS, 'active', False):
        return None
    caches: dict[str, dict[ta.Any, ta.Any]] | None = getattr(_SCRATCH_TLS, 'caches', None)
    if caches is None:
        caches = {}
        _SCRATCH_TLS.caches = caches
    cache = caches.get(name)
    if cache is None:
        cache = {}
        caches[name] = cache
    return cache


def get_scratch_burst_cache(name: str) -> dict[ta.Any, ta.Any] | None:
    """
    Return a thread-local cache dict scoped to the current `paal-scratch` thread's burst lifetime (persisting across
    compiles within one burst and freed on `paal-scratch` when the runner retires), or `None` outside a scratch thread.
    """

    if not getattr(_SCRATCH_TLS, 'active', False):
        return None
    caches: dict[str, dict[ta.Any, ta.Any]] | None = getattr(_SCRATCH_TLS, 'burst_caches', None)
    if caches is None:
        caches = {}
        _SCRATCH_TLS.burst_caches = caches
    cache = caches.get(name)
    if cache is None:
        cache = {}
        caches[name] = cache
    return cache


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


def format_exc_clean(exc: BaseException) -> str:
    """Format an exception traceback without touching stdlib `linecache` or CPython 3.15's `_colorize`."""

    lines = ['Traceback (most recent call last):\n']
    tb = exc.__traceback__
    while tb is not None:
        co = tb.tb_frame.f_code
        lines.append(f'  File "{co.co_filename}", line {tb.tb_lineno}, in {co.co_name}\n')
        tb = tb.tb_next
    lines.append(f'{type(exc).__qualname__}: {exc}\n')
    return ''.join(lines)


##
# Fail-closed clean-heap metadata cloning / adoption


class CleanOpaque:
    """Marker mixin for clean-heap objects (e.g. `ProfileStore`) that pass through `clone_clean` by identity."""

    __slots__ = ()


class CleanAdoptable(ta.Protocol):
    """Protocol for C-resource shells (e.g. `DepSet`, `GlobalCacheCells`) that move ownership onto the clean thread."""

    def adopt_clean(self) -> ta.Any: ...


_OPAQUE_TYPES: tuple[type, ...] = (
    CleanOpaque,
    types.CodeType,
    types.FunctionType,
    types.ModuleType,
    type,
    types.BuiltinFunctionType,
    types.MethodDescriptorType,
    types.WrapperDescriptorType,
    types.GetSetDescriptorType,
    types.MemberDescriptorType,
    types.ClassMethodDescriptorType,
)


# Exact CPython `Py_TPFLAGS_HAVE_GC` bit (`_PyType_IS_GC(tp)` in `pycore_object_alloc.h`): decides whether instances
# are allocated in `_Py_MIMALLOC_HEAP_GC{,_PRE}` (even when `gc.is_tracked(obj)` is False for atomic tuples/frozensets).
_TPFLAGS_HAVE_GC = 1 << 14
_TPFLAGS_TYPE_SUBCLASS = 1 << 31  # `Py_TPFLAGS_TYPE_SUBCLASS`
_RAW_WORDS_TYPE = _rt.RawWords
_TYPE_DICT: ta.Callable[[type], ta.Mapping[str, ta.Any]] = type.__dict__['__dict__'].__get__
_TYPE_MRO: ta.Callable[[type], tuple[type, ...]] = type.__dict__['__mro__'].__get__
_TYPE_FLAGS: ta.Callable[[type], int] = type.__dict__['__flags__'].__get__


def adopt_clean_if_adoptable(obj: T) -> T:
    """
    If `obj` is an instance (not a class) whose concrete type defines `adopt_clean`, return `adopt_clean(obj)`.

    Uses C-level `type` descriptors directly so inspecting arbitrary user objects stored in `pins` / `keepalive`
    never invokes user `__class__`, `__getattr__`, `__getattribute__`, or metaclass hooks.
    """

    tp = type(obj)
    if tp is type or (_TYPE_FLAGS(tp) & _TPFLAGS_TYPE_SUBCLASS):
        return obj
    for base in _TYPE_MRO(tp):
        adopt = _TYPE_DICT(base).get('adopt_clean')
        if adopt is not None:
            return ta.cast('T', adopt(obj))
    return obj


def clone_clean(obj: T) -> T:
    """
    Fail-closed clone of a retained metadata value onto the current (clean) thread's mimalloc heap.

    - `_rt.RawWords` transfers ownership of its C `calloc` buffer onto a fresh clean-heap object without moving the
      fixed C address baked into native code.
    - Non-small `int`s (`< -5` or `> 256`) are reconstructed on the clean heap so retained bytecode offsets / addresses
      do not pin scratch mimalloc `OBJ` segments.
    - Other non-GC types (`not (tp.__flags__ & Py_TPFLAGS_HAVE_GC)`: small `int`, `str`, `bytes`, `bytearray`, `float`,
      `bool`, `None`, `_rt.CodeMemory`, `_rt.ProfileStore`) pass through by identity.
    - Known opaque runtime objects (`CodeType`, `FunctionType`, `ModuleType`, `type`, descriptors, `CleanOpaque`) pass
      through by identity.
    - `CleanAdoptable` objects transfer C ownership via `adopt_clean()`.
    - Plain containers (`dict`, `list`, `tuple`, `NamedTuple`, `frozenset`, `set`) are reconstructed on the clean heap
      (including atomic tuples/frozensets whose `gc.is_tracked()` is False but still reside in `_Py_MIMALLOC_HEAP_GC`).
    - Any other GC-heap object raises `TypeError` rather than silently pinning a scratch mimalloc segment.
    """

    tp = type(obj)
    if tp is _RAW_WORDS_TYPE:
        return ta.cast('T', obj.adopt_clean())  # type: ignore[attr-defined]
    if tp is int:
        val = ta.cast(int, obj)
        if val > 256 or val < -5:
            return ta.cast('T', (val + 1) - 1)
        return obj
    if not (tp.__flags__ & _TPFLAGS_HAVE_GC):
        return obj
    if obj is EMPTY_DICT:
        return obj
    if isinstance(obj, _OPAQUE_TYPES):
        return obj

    adopt = getattr(obj, 'adopt_clean', None)
    if adopt is not None:
        return ta.cast('T', adopt())

    if tp is dict:
        if not obj:
            return ta.cast('T', EMPTY_DICT)
        return ta.cast('T', {clone_clean(k): clone_clean(v) for k, v in obj.items()})  # type: ignore[attr-defined]
    if tp is list:
        if not obj:
            return ta.cast('T', ())
        return ta.cast('T', [clone_clean(x) for x in obj])  # type: ignore[attr-defined]
    if tp is tuple:
        if not obj:
            return ta.cast('T', ())
        return ta.cast('T', tuple(clone_clean(x) for x in obj))  # type: ignore[attr-defined]
    if tp is frozenset:
        if not obj:
            return ta.cast('T', frozenset())
        return ta.cast('T', frozenset(clone_clean(x) for x in obj))  # type: ignore[attr-defined]
    if tp is set:
        return ta.cast('T', {clone_clean(x) for x in obj})  # type: ignore[attr-defined]
    if isinstance(obj, tuple) and hasattr(tp, '_fields'):
        return tp(*(clone_clean(x) for x in obj))

    raise TypeError(f'unhandled GC-heap metadata type in clone_clean: {tp.__module__}.{tp.__qualname__}')


_OPAQUE_SEQ_KEYS: frozenset[str] = frozenset(('pins',))
_PACK_U64 = struct.Struct('<Q').pack_into


def clone_clean_metadata(
        md: ta.Mapping[str, ta.Any],
        *,
        opaque_seq_keys: frozenset[str] = _OPAQUE_SEQ_KEYS,
) -> dict[str, ta.Any]:
    """
    Clone a compile-result metadata mapping onto the current (clean) thread's heap.

    Always returns a fresh mutable `dict`. Keys in `opaque_seq_keys` (such as `pins`) clone only their outer list
    container, preserving user-owned element identities verbatim. Any `deferred_tuples` entries
    `((cell_bytearray, items), ...)` are materialized as clean-heap tuples, written into their 8-byte cells, and
    pinned in `out['pins']`.
    """

    out: dict[str, ta.Any] = {}
    deferred_tuples: ta.Sequence[tuple[ta.Any, tuple[ta.Any, ...]]] = ()
    pins_was_list = False
    for k, v in md.items():
        if k == 'deferred_tuples':
            deferred_tuples = v
        elif k in opaque_seq_keys:
            if not v:
                out[k] = ()
            elif type(v) is tuple:
                # Force a fresh tuple allocation on the clean thread (`tuple(existing_tuple)` is a no-op in CPython)
                # and adopt any scratch-owned `CleanAdoptable` keepalives (e.g. `GlobalCacheCells`) stored in `pins`.
                out[k] = tuple(adopt_clean_if_adoptable(x) for x in v)
            else:
                if k == 'pins':
                    pins_was_list = True
                out[k] = [adopt_clean_if_adoptable(x) for x in v]
        else:
            out[k] = clone_clean(v)

    if deferred_tuples:
        pins_list = list(out.get('pins') or ())
        for cell, items in deferred_tuples:
            # Force a fresh tuple allocation on the clean thread (`tuple(existing_tuple)` is a no-op in CPython).
            clean_t = tuple(x for x in items)
            if type(cell) is _RAW_WORDS_TYPE:
                clean_cell = cell.adopt_clean()
                clean_cell.write_u64(0, id(clean_t))
                pins_list.append(clean_cell)
            else:
                _PACK_U64(cell, 0, id(clean_t))
                pins_list.append(cell)
            pins_list.append(clean_t)
        out['pins'] = pins_list if pins_was_list else tuple(pins_list)

    return out


##
# Single-owner ephemeral scratch thread (instantiated per `paal-jit` slot inside `JitRuntime`)


def drain_deferred(deferred: list[tuple[ta.Callable[..., None], tuple[ta.Any, ...]]]) -> None:
    for cb, args in deferred:
        if args:
            cb(*args)
        else:
            cb()


class ScratchRunner:
    """
    Single-owner ephemeral scratch thread that isolates temporary compiler IR allocations from a clean `paal-jit`
    coordinator thread.

    - Strictly one-way (`paal-jit` -> `paal-scratch` -> `paal-jit`): the scratch thread never calls back into the
      coordinator, eliminating cross-thread lock-order deadlocks by construction.
    - Starts lazily on first `run()` and exits completely on `retire()` (idle timeout or shutdown), returning 100% of
      its mimalloc segments to the OS.
    """

    __slots__ = (
        '_name',
        '_alive',
        '_req_lock',
        '_done_lock',
        '_exit_lock',
        '_stop',
        '_fn',
        '_res',
        '_err',
        '_deferred',
        '_run_clean',
        '_needs_drop',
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
        self._exit_lock: _thread.LockType | None = None
        self._stop = False
        self._fn: ta.Callable[[], ta.Any] | None = None
        self._res: ta.Any = None
        self._err: BaseException | None = None
        self._deferred: list[tuple[ta.Callable[..., None], tuple[ta.Any, ...]]] | None = None
        self._run_clean = run_clean
        self._needs_drop = False

    @property
    def alive(self) -> bool:
        return self._alive

    def _loop(self, exit_lock: _thread.LockType) -> None:
        _rt.set_thread_disabled(True)
        block_async_signals()
        hold: ta.Any = None
        try:
            while True:
                self._req_lock.acquire()
                # Drop any retained scratch objects ON `paal-scratch` so freed dicts/lists/tuples push into
                # `paal-scratch`'s own CPython freelists (destroyed on `retire()`), never contaminating `paal-jit`'s
                # freelists with blocks residing inside `paal-scratch`'s mimalloc segments.
                hold = None
                _SCRATCH_TLS.caches = None
                if self._stop:
                    # Drop burst-scoped caches (e.g. QBE instruction memos) on `paal-scratch` before draining freelists
                    # so zero scratch-heap objects survive thread retirement.
                    _SCRATCH_TLS.burst_caches = None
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
                        _SCRATCH_TLS.caches = None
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
            _SCRATCH_TLS.caches = None
            _SCRATCH_TLS.burst_caches = None
            self._alive = False
            if self._done_lock.locked():
                try:
                    self._done_lock.release()
                except RuntimeError:
                    pass
            # Keep `_rt.set_thread_disabled(True)` through thread exit so teardown never triggers JIT hooks.
            exit_lock.release()

    def _ensure_started(self) -> None:
        if self._alive:
            return
        self._stop = False
        if not self._req_lock.locked():
            self._req_lock.acquire()
        if not self._done_lock.locked():
            self._done_lock.acquire()
        exit_lock = _thread.allocate_lock()
        exit_lock.acquire()
        self._exit_lock = exit_lock
        self._alive = True
        disable_scratch_runner_code()
        old_mask = block_async_signals()
        try:
            _thread.start_new_thread(self._loop, (exit_lock,))
        except BaseException:
            self._alive = False
            self._exit_lock = None
            exit_lock.release()
            raise
        finally:
            restore_signal_mask(old_mask)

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

    def retire(self) -> bool:
        """Stop and join the scratch thread (returning True if one was running) to release all scratch segments."""

        exit_lock = self._exit_lock
        if exit_lock is None:
            return False
        if self._alive:
            self._stop = True
            self._req_lock.release()
        exit_lock.acquire(timeout=5.0)
        self._exit_lock = None
        self._alive = False
        self._stop = False
        self._fn = None
        self._res = None
        self._err = None
        self._deferred = None
        self._needs_drop = False
        self._req_lock = _thread.allocate_lock()
        self._req_lock.acquire()
        self._done_lock = _thread.allocate_lock()
        self._done_lock.acquire()
        return True


class CleanRunner:
    """
    Single dedicated clean-heap committer thread shared across multi-worker `paal-jit-0..N` dispatchers so all
    persistent compiled metadata packs onto ONE dense mimalloc segment rather than fragmenting across N separate 32 MiB
    per-worker segments.

    - Strictly one-way (`paal-jit-k` -> `paal-clean`): `paal-clean` only runs tiny (~30 us) metadata cloning/attachment
      closures and never calls back into `ScratchRunner` or waits on compile workers.
    - Re-entrant safe: if already executing on `paal-clean`, `run(fn)` executes `fn()` inline.
    """

    __slots__ = (
        '_name',
        '_alive',
        '_tid',
        '_call_lock',
        '_req_lock',
        '_done_lock',
        '_exit_lock',
        '_stop',
        '_fn',
        '_res',
        '_err',
    )

    def __init__(self, *, name: str = 'jit-clean') -> None:
        super().__init__()

        self._name = name
        self._alive = False
        self._tid: int = 0
        self._call_lock = _thread.allocate_lock()
        self._req_lock = _thread.allocate_lock()
        self._req_lock.acquire()
        self._done_lock = _thread.allocate_lock()
        self._done_lock.acquire()
        self._exit_lock: _thread.LockType | None = None
        self._stop = False
        self._fn: ta.Callable[[], ta.Any] | None = None
        self._res: ta.Any = None
        self._err: BaseException | None = None

    @property
    def alive(self) -> bool:
        return self._alive

    def _loop(self, exit_lock: _thread.LockType) -> None:
        _rt.set_thread_disabled(True)
        block_async_signals()
        # Disable CPython per-thread PyObject freelists on `paal-clean` so even if stop-the-world GC runs on this
        # thread and breaks a temporary cycle belonging to `paal-scratch`, those freed blocks return straight to
        # `paal-scratch`'s mimalloc heap (`mi_free`) instead of entering `paal-clean`'s freelists and contaminating
        # persistent compiled metadata.
        _rt.drain_thread_freelists(True, 0)
        self._tid = _thread.get_ident()
        try:
            while True:
                self._req_lock.acquire()
                if self._stop:
                    _rt.drain_thread_freelists(True, 25)
                    break
                fn = self._fn
                self._fn = None
                if fn is None:
                    self._done_lock.release()
                    continue
                try:
                    self._res = fn()
                    self._err = None
                except BaseException as e:  # noqa: BLE001
                    self._res = None
                    self._err = e
                finally:
                    fn = None
                    self._done_lock.release()
        finally:
            self._alive = False
            self._tid = 0
            if self._done_lock.locked():
                try:
                    self._done_lock.release()
                except RuntimeError:
                    pass
            exit_lock.release()

    def _ensure_started_locked(self) -> None:
        if self._alive:
            return
        self._stop = False
        if not self._req_lock.locked():
            self._req_lock.acquire()
        if not self._done_lock.locked():
            self._done_lock.acquire()
        exit_lock = _thread.allocate_lock()
        exit_lock.acquire()
        self._exit_lock = exit_lock
        self._alive = True
        disable_scratch_runner_code()
        old_mask = block_async_signals()
        try:
            _thread.start_new_thread(self._loop, (exit_lock,))
        except BaseException:
            self._alive = False
            self._exit_lock = None
            exit_lock.release()
            raise
        finally:
            restore_signal_mask(old_mask)

    def run(self, fn: ta.Callable[[], R]) -> R:
        if self._alive and _thread.get_ident() == self._tid:
            return fn()
        with self._call_lock:
            self._ensure_started_locked()
            self._fn = fn
            self._req_lock.release()
            while not self._done_lock.acquire(timeout=1.0):
                if not self._alive:
                    if self._done_lock.acquire(blocking=False):
                        break
                    self._fn = None
                    raise RuntimeError(f'{self._name} thread died while servicing commit request')
            res = self._res
            err = self._err
            self._res = None
            self._err = None
            if err is not None:
                raise err
            return ta.cast('R', res)

    def stop(self) -> bool:
        with self._call_lock:
            exit_lock = self._exit_lock
            if exit_lock is None:
                return False
            if self._alive:
                self._stop = True
                self._req_lock.release()
            exit_lock.acquire(timeout=5.0)
            self._exit_lock = None
            self._alive = False
            self._tid = 0
            self._stop = False
            self._fn = None
            self._res = None
            self._err = None
            self._req_lock = _thread.allocate_lock()
            self._req_lock.acquire()
            self._done_lock = _thread.allocate_lock()
            self._done_lock.acquire()
            return True


def disable_scratch_runner_code() -> None:
    """Disable JIT compilation of `ScratchRunner._loop` and `CleanRunner._loop`."""

    if _rt.is_installed():
        _rt.disable_code(ScratchRunner._loop.__code__)  # noqa: SLF001
        _rt.disable_code(CleanRunner._loop.__code__)  # noqa: SLF001
