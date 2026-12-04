import atexit
import threading
import time
import traceback
import types
import typing as ta
import weakref

from . import _rt
from . import hookless
from .bytecode.decoding import is_instrumented
from .codedicts import code_dicts
from .codedicts import dicts_by_address
from .codedicts import note_function_dicts
from .codedicts import note_other_dicts
from .compiler import CompileFailure
from .compiler import format_instructions
from .engines import DEFAULT_ENGINE
from .engines import Engine
from .engines import get_engine
from .marks import marks_of
from .mir.textstage import WorkerTextStage
from .mir.textstage import set_text_stage
from .pool import block_async_signals
from .pool import clean_heap_threads
from .pool import new_list
from .pool import restore_signal_mask
from .pool import run_on_clean_heap
from .pool import set_clean_thread_change_hook
from .pool import shutdown_clean_heap


V = ta.TypeVar('V')

# Observer callback for compile lifecycle events: (kind, code, payload) where kind is 'compiled' or 'failed'.
TraceListener: ta.TypeAlias = ta.Callable[[str, types.CodeType, ta.Any], None]


##


# A compile thread with nothing to do polls for work this often - and, once it has found none this many times in a
# row (about a second), this often: a request then waits up to that long for a thread to notice it, against compiles
# of tenths of seconds.
_IDLE_POLL_S = 0.01
_IDLE_SETTLED_AFTER = 100
_IDLE_SETTLED_POLL_S = 0.05
# After a compile burst drains for this many idle polls (~500 ms), a dirty compile worker replaces itself with a virgin
# thread of the same name (handing off its `WorkerTextStage` subprocess) so CPython 3.15t's `_PyMem_mi_thread_fini()`
# immediately returns 100% of empty temporary compiler mimalloc pages/segments to the OS before stop-the-world GC scans.
_WORKER_IDLE_RECYCLE = 50
_WORKER_TLS = threading.local()


##


class _CodeRef(weakref.ref):
    __slots__ = ('_key',)
    _key: int

    def __new__(
            cls,
            obj: types.CodeType,
            callback: ta.Callable[[weakref.ref], None],
            key: int,
    ) -> ta.Self:
        self = super().__new__(cls, obj, callback)
        self._key = key
        return self

    def __init__(
            self,
            obj: types.CodeType,
            callback: ta.Callable[[weakref.ref], None],
            key: int,
    ) -> None:
        pass


class CodeMap(ta.Generic[V]):
    """
    A weak mapping keyed by code object IDENTITY (docs/42). Code objects compare and hash by value: the same source
    exec'd twice, or two dataclasses' generated __init__ with the same fields, give distinct but equal code objects, and
    a WeakKeyDictionary keyed by them shares one entry between both - each one's compile overwriting the other's
    metadata, and the first to die deleting the entry the other still uses. Entries go away with their code object.
    """

    def __init__(self) -> None:
        super().__init__()

        # (re-entrant: _drop_ref is a weakref callback, and a collection can run one on a thread that is inside one of
        # the locked regions below - which, with a plain lock, then waits for itself)
        self._lock = threading.RLock()
        self._entries: dict[int, list[ta.Any]] = {}
        # Single bound callback shared across all entries (eliminates per-entry closure + cell allocations on GC heap).
        self._cb: ta.Callable[[weakref.ref], None] = self._drop_ref

    # Entries leave the dict under the lock but are released after it: releasing one can free metadata whose keepalives
    # held the last reference to another code object, whose callback then re-enters _drop_ref.

    def _drop_ref(self, ref: weakref.ref) -> None:
        # a dead code's callback: remove its entry - unless the address was already reused by a newer code's entry
        # (avoid module-global lookups like `ta.cast` here: weakref callbacks may run during interpreter shutdown)
        key = ref._key  # type: ignore[attr-defined]  # noqa: SLF001
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry[0] is ref:
                del self._entries[key]
            else:
                entry = None
        del entry

    def get(self, code: types.CodeType) -> V | None:
        entry = self._entries.get(id(code))
        if entry is None or entry[0]() is not code:
            return None
        return ta.cast('V', entry[1])

    def prepare(self, code: types.CodeType) -> list[ta.Any] | None:
        """If `code` is not yet present, pre-allocate its clean-heap slot `[ref, None]` outside any lock."""

        key = id(code)
        entry = self._entries.get(key)
        if entry is not None and entry[0]() is code:
            return None
        ref = run_on_clean_heap(_CodeRef, code, self._cb, key)
        slot = new_list()
        slot.append(ref)
        slot.append(None)
        return slot

    def try_set_prepared(self, code: types.CodeType, value: V, slot: list[ta.Any] | None) -> bool:
        """Insert/update `code -> value` without calling `run_on_clean_heap` under lock. Returns False on race."""

        key = id(code)
        old: ta.Any = None
        discard: ta.Any = None
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry[0]() is code:
                old = entry[1]
                entry[1] = value
                discard = slot
                ok = True
            elif slot is not None:
                old = entry
                slot[1] = value
                self._entries[key] = slot
                ok = True
            else:
                ok = False
        del old, discard
        return ok

    def __setitem__(self, code: types.CodeType, value: V) -> None:
        while True:
            slot = self.prepare(code)
            if self.try_set_prepared(code, value, slot):
                return

    def pop(self, code: types.CodeType) -> V | None:
        key = id(code)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry[0]() is not code:
                return None
            del self._entries[key]
            return ta.cast('V', entry[1])

    def __len__(self) -> int:
        return len(self._entries)

    def by_address(self, addr: int) -> types.CodeType | None:
        """The live code object at this address, if this map holds it - never a dereference of `addr` itself."""

        entry = self._entries.get(addr)
        if entry is None:
            return None
        code = entry[0]()
        return code if code is not None and id(code) == addr else None

    def codes(self) -> list[types.CodeType]:
        return [c for entry in list(self._entries.values()) if (c := entry[0]()) is not None]


class CompileRequest(ta.NamedTuple):
    """
    A code object to compile and where the request came from (docs/63) - the frame the eval hook made it for: a weak
    reference to that frame's function, and the addresses of its globals and builtins. Nothing of the frame's is
    held: these are the means to find its dicts again, if they are still there. None, 0, 0 for a request made from
    outside the hook (the API).
    """

    code: types.CodeType
    function_ref: weakref.ref[types.FunctionType] | None = None
    globals_addr: int = 0
    builtins_addr: int = 0


def _dicts_of(request: CompileRequest) -> tuple[dict, dict] | None:
    # The globals and builtins the code's functions run in (docs/63), when there is one pair to name. The requesting
    # frame's, found again through its function if that still lives, else as the namespace of the module whose dict
    # is at its globals' address - and noted, for the compiles that will ask without a frame: this code's own later
    # ones, and its callers' (codedicts.function_dicts). With no frame behind the request, the pair last noted. None
    # once the code's functions have been seen in more than one pair (a code object can back functions of different
    # modules), and when the frame's dicts cannot be found again (a function made per call, in a namespace that is
    # no module's).
    code = request.code
    fn = request.function_ref() if request.function_ref is not None else None
    if fn is not None and fn.__code__ is code:
        found: tuple[dict, dict] | None = (fn.__globals__, fn.__builtins__)  # type: ignore[attr-defined,unused-ignore]
    else:
        found = dicts_by_address(request.globals_addr, request.builtins_addr)
    if found is not None and type(found[0]) is dict and type(found[1]) is dict:
        return None if note_function_dicts(code, found[0], found[1], request.function_ref) else found
    if request.globals_addr:
        if note_other_dicts(code, request.globals_addr, request.builtins_addr):
            return None
        noted = code_dicts(code)
        if noted is None or (id(noted.globals), id(noted.builtins)) != (request.globals_addr, request.builtins_addr):
            return None  # (not the dicts that frame ran in: nothing to say about those)
        return noted.globals, noted.builtins
    noted = code_dicts(code)
    if noted is None or noted.several:
        return None
    return noted.globals, noted.builtins


def _runs_under_monitoring(code: types.CodeType) -> bool:
    # Native code emits no monitoring events, so the hook runs a frame in the interpreter while any monitoring is active
    # (a debugger, a profiler, coverage) - except for code marked @compile_under_instrumentation, which opted in to
    # running jitted under a debugger (single-stepping the JIT's own tests).
    return marks_of(code).compile_under_instrumentation


def _take_no_signals() -> None:
    # The JIT's own threads take no signals (docs/72). Python runs a signal's handler on the main thread, but the C
    # handler that notes it runs on whichever thread the kernel hands the signal to - and a CPU-time timer's
    # (ITIMER_VIRTUAL, ITIMER_PROF: the whole process's time) is handed to the thread that was running when it
    # expired: a compile thread as often as not, at a moment that has nothing to do with what the main thread is
    # doing. With every asynchronous signal blocked here, the kernel hands them to the program's threads as if these
    # were not there.
    # (uses `_signal` directly via `paal.pool.block_async_signals`: `signal`'s own wrappers turn every number into an
    # enum member, which run in each compile thread was calls enough of the enum machinery for it to be queued)
    block_async_signals()


def _spawn_worker_thread(
        rt: JitRuntime,
        stop: threading.Event,
        worker: bool,
        slot: int,
        hand_stage: WorkerTextStage | None,
        prev_thread: threading.Thread,
        name: str,
) -> threading.Thread:
    # Runs on `paal-pool` (async signals already blocked) with zero closure cells or args tuples allocated on the
    # retiring dirty worker's heap.
    t = threading.Thread(
        target=rt._run,  # noqa: SLF001
        args=(stop, worker, slot, None, hand_stage, prev_thread),
        name=name,
        daemon=True,
    )
    t.start()
    return t


class JitRuntime:
    def __init__(self, *, engine: Engine | None = None) -> None:
        super().__init__()

        # The engine every compile request goes to (paal.engines). None resolves lazily to DEFAULT_ENGINE on first
        # request so that installing another engine never imports the default engine.
        self._engine: Engine | None = engine

        self._lock = threading.RLock()

        # Keyed weakly by code object so a compiled/failed function is never pinned alive by this bookkeeping - it dies
        # with its normal referrers, and the _rt co_extra freefunc then reaps the native code + state. Keyed by
        # identity, not equality: equal code objects are distinct functions (see CodeMap).
        self._failures: CodeMap[CompileFailure] = CodeMap()
        self._compiled_metadata: CodeMap[ta.Mapping] = CodeMap()

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._busy = 0  # compile threads with a compile in flight (docs/54: there may be several)
        self._swaps = 0  # stop-the-worlds made to give functions the vectorcall entry (paal.hookless)
        self._swapped = 0  # ... and the functions given it
        self._compiles = 0  # every compile attempted, for observing that a workload has settled (bench)
        self._optimized = 0  # the optimizing compiles among them that landed (what a soak's rounds got to run)
        self._threads: list[threading.Thread] = []
        self._workers: int = 0  # compile threads with a text-stage worker subprocess each (install(compile_workers=))
        self._trace_listeners: tuple[TraceListener, ...] = ()
        self._atexit_registered: bool = False

    @property
    def compiles(self) -> int:
        return self._compiles

    @property
    def optimized_compiles(self) -> int:
        return self._optimized

    @property
    def is_stopping(self) -> bool:
        """True on a background compile worker once `shutdown()` has signaled it to exit."""

        return bool(getattr(_WORKER_TLS, 'in_worker', False)) and self._stop_event.is_set()

    def is_idle(self) -> bool:
        """No compile in progress and none queued - nothing is compiling concurrently with the caller."""

        return self._busy == 0 and _rt.get_compile_queue_length() == 0 and \
            not (hookless.is_active() and _rt.pending_swaps())

    @property
    def swaps(self) -> tuple[int, int]:
        """(stop-the-worlds made to give functions the vectorcall entry, functions given it) - paal.hookless."""

        return (self._swaps, self._swapped)

    def _refresh_st_head_if_idle(self) -> None:
        with self._lock:
            if self._threads and not self._stop_event.is_set() and self._busy == 0:
                _rt.refresh_st_head(len(self._threads) + clean_heap_threads())

    def _run(
            self,
            stop: threading.Event,
            worker: bool,
            slot: int = 0,
            ready: threading.Event | None = None,
            stage: WorkerTextStage | None = None,
            prev_thread: threading.Thread | None = None,
    ) -> None:
        _rt.set_thread_disabled(True)
        _take_no_signals()
        need_st_refresh = False
        if prev_thread is not None:
            prev_thread.join(timeout=5.0)
            prev_thread = None
            self._refresh_st_head_if_idle()
            need_st_refresh = True
        if ready is not None:
            ready.set()
        first = slot == 0
        if stage is None and worker:
            stage = run_on_clean_heap(WorkerTextStage)
        set_text_stage(stage)
        idle = 0
        dirty = False
        swapped_at = 0.0
        _WORKER_TLS.in_worker = True
        try:
            while not stop.is_set():
                request: CompileRequest | None = None
                is_tier_up = False
                try:
                    # a session with no hook (docs/74): the functions waiting to be given the entry get it, all of
                    # them inside one stop-the-world - here, on the first compile thread, between compiles
                    if first and hookless.swap_due(swapped_at, now := time.monotonic()):
                        swapped_at = now
                        self._swapped += _rt.swap_vectorcalls()
                        self._swaps += 1
                except MemoryError:
                    pass  # (as below: nothing this loop does may end the thread for want of memory)
                try:
                    # (the types the running code noted since the last look, docs/63: held weakly from here on)
                    _rt.settle_noted_types()
                    if (taken := _rt.take_compile_request_for_worker()) is not None:
                        request = CompileRequest(*taken[:4])
                        is_tier_up = taken[4]
                except MemoryError:
                    pass  # (as below: an allocation failing here is no reason for compiles to stop for good)
                if request is None:
                    idle += 1
                    if need_st_refresh and idle in (2, 5, 10, 20, 40):
                        # `prev_thread.join()` returns once Python's `_tstate_lock` is released, which can race
                        # slightly ahead of CPython's `PyThreadState_DeleteCurrent()` unlinking `interp->threads.head`.
                        self._refresh_st_head_if_idle()
                        if idle >= 40:
                            need_st_refresh = False
                    if dirty and idle >= _WORKER_IDLE_RECYCLE and not stop.is_set():
                        cur = threading.current_thread()
                        with self._lock:
                            can_recycle = (
                                not stop.is_set() and
                                slot < len(self._threads) and
                                self._threads[slot] is cur and
                                _rt.get_compile_queue_length() == 0
                            )
                            if can_recycle:
                                hand_stage, stage = stage, None
                                # Reserve the slot with `None` sentinel? Keep `cur` until `rep` is created outside
                                # `self._lock` so `run_on_clean_heap` NEVER runs while `self._lock` is held.
                                dirty = False
                        if can_recycle:
                            rep = run_on_clean_heap(
                                _spawn_worker_thread, self, stop, worker, slot, hand_stage, cur, cur.name,
                            )
                            with self._lock:
                                if slot < len(self._threads) and self._threads[slot] is cur:
                                    self._threads[slot] = rep
                                    if first:
                                        self._thread = rep
                                elif stop.is_set():
                                    # `shutdown()` already grabbed `self._threads`; track `rep` so shutdown joins it.
                                    self._threads.append(rep)
                            return
                    stop.wait(_IDLE_POLL_S if idle < _IDLE_SETTLED_AFTER else _IDLE_SETTLED_POLL_S)
                    continue
                idle = 0
                dirty = True

                with self._lock:
                    if self._busy == 0:
                        _rt.set_workers_busy(True)
                    self._busy += 1
                    self._compiles += 1
                code = request.code
                try:
                    self._compile_one(code, _dicts_of(request))
                except Exception:  # noqa: BLE001
                    try:
                        self._record_internal_failure(code)
                    except Exception:  # noqa: BLE001, S110
                        pass
                finally:
                    if is_tier_up:
                        try:
                            _rt.finish_compile_request(code)
                        except Exception:  # noqa: BLE001, S110
                            pass
                    del request, code  # (an idle compile thread holds no code object)
                    with self._lock:
                        self._busy -= 1
                        if self._busy == 0:
                            _rt.set_workers_busy(False)
        finally:
            _WORKER_TLS.in_worker = False
            set_text_stage(None)
            if stage is not None:
                stage.close()
            _rt.set_thread_disabled(False)

    def configure(self, *, engine: Engine | None = None) -> None:
        with self._lock:
            self._engine = engine

    def add_trace_listener(self, listener: TraceListener) -> None:
        with self._lock:
            if listener not in self._trace_listeners:
                self._trace_listeners = (*self._trace_listeners, listener)

    def remove_trace_listener(self, listener: TraceListener) -> None:
        with self._lock:
            self._trace_listeners = tuple(fn for fn in self._trace_listeners if fn != listener)

    def _notify_trace(self, kind: str, code: types.CodeType, payload: ta.Any) -> None:
        listeners = self._trace_listeners
        if not listeners:
            return
        for fn in listeners:
            try:
                fn(kind, code, payload)
            except Exception:  # noqa: BLE001, S110
                pass

    def compiled_codes(self) -> list[types.CodeType]:
        return self._compiled_metadata.codes()

    ##
    # what an installed engine uses of the runtime

    def engine_compiled(
            self,
            code: types.CodeType,
            metadata: ta.Mapping[str, ta.Any],
            *,
            optimizing: bool = False,
    ) -> None:
        """
        Record what an engine compiled for `code` (get_compiled_metadata), clearing any failure recorded for it.
        `optimizing`: counted with the optimizing compiles (`optimized_compiles`: what a soak reports).
        """

        while True:
            slot = self._compiled_metadata.prepare(code)
            with self._lock:
                if self._compiled_metadata.try_set_prepared(code, metadata, slot):
                    self._failures.pop(code)
                    if optimizing:
                        self._optimized += 1
                    break
        if self._trace_listeners:
            self._notify_trace('compiled', code, metadata)

    def engine_failed(self, code: types.CodeType, failure: CompileFailure, *, keep_code: bool = False) -> None:
        """
        Record that an engine could not compile `code`. Unless `keep_code` - a recompile failed, and what is attached
        still runs - the code is marked failed: the interpreter runs it from here on.
        """

        while True:
            slot = self._failures.prepare(code)
            with self._lock:
                if self._failures.try_set_prepared(code, failure, slot):
                    if not keep_code:
                        self._compiled_metadata.pop(code)
                    break
        if not keep_code:
            _rt.mark_failed(code, failure.reason)
        if self._trace_listeners:
            self._notify_trace('failed', code, failure)

    def runs_under_monitoring(self, code: types.CodeType) -> bool:
        return _runs_under_monitoring(code)

    def engine_compiled_nothing(self) -> None:
        """The request an engine is serving turned out to need no compile: it is not counted as one (`compiles`)."""

        with self._lock:
            self._compiles -= 1

    ##

    def _compile_one(self, code: types.CodeType, dicts: tuple[dict, dict] | None = None) -> None:
        if not self.runs_under_monitoring(code) and is_instrumented(code):
            ready = _rt.get_code_state(code)['state'] == 'READY'
            self.engine_failed(
                code,
                CompileFailure(
                    reason='instrumented',
                    detail='tracing/profiling/monitoring is active; refusing',
                    instructions=(),
                ),
                keep_code=ready,
            )
            return
        self._serving().compile_one(self, code, dicts)

    def _serving(self) -> Engine:
        eng = self._engine
        if eng is not None:
            return eng
        loaded = run_on_clean_heap(lambda: get_engine(DEFAULT_ENGINE))
        with self._lock:
            if self._engine is None:
                self._engine = loaded
            return self._engine

    def _resolve_code(self, addr: int) -> types.CodeType | None:
        return self._compiled_metadata.by_address(addr)

    def resolve_code(self, addr: int) -> types.CodeType | None:
        """A call site's recorded callee, by address: a code object this runtime compiled and holds, or None."""

        return self._resolve_code(addr)

    def _record_internal_failure(self, code: types.CodeType) -> None:
        failure = CompileFailure(
            reason='internal_error',
            detail=traceback.format_exc(),
            instructions=format_instructions(code),
        )
        ready = _rt.get_code_state(code)['state'] == 'READY'

        while True:
            slot = self._failures.prepare(code)
            with self._lock:
                if self._failures.try_set_prepared(code, failure, slot):
                    if not ready:
                        self._compiled_metadata.pop(code)
                    break

        if not ready:
            _rt.mark_failed(code, failure.reason)
        if self._trace_listeners:
            self._notify_trace('failed', code, failure)

    def get_compile_failure(self, code: types.CodeType) -> CompileFailure | None:
        with self._lock:
            return self._failures.get(code)

    def get_compiled_metadata(self, code: types.CodeType) -> ta.Mapping[str, ta.Any] | None:
        with self._lock:
            return self._compiled_metadata.get(code)

    def start(self, compile_workers: int = 0) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return

            self._stop_event = threading.Event()
            self._workers = max(0, compile_workers)
            n = self._workers or 1
            _rt.set_thread_disabled(True)
            try:
                if _rt.is_installed():
                    _rt.disable_code(self._run.__code__)
                ready_events = [threading.Event() for _ in range(n)]
                self._threads = [
                    threading.Thread(
                        target=self._run,
                        args=(self._stop_event, self._workers > 0, i, ready_events[i]),
                        name=f'paal-jit-{i}' if n > 1 else 'paal-jit',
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
                set_clean_thread_change_hook(self._refresh_st_head_if_idle)
                _rt.refresh_st_head(n + clean_heap_threads())
                if not self._atexit_registered:
                    # Stop compile threads before CPython 3.15t's _Py_Finalize hangs daemon threads while they may
                    # hold internal locks (e.g. types.mutex across types_stop_world in apply_type_slot_updates).
                    self._atexit_registered = True
                    atexit.register(self._shutdown_at_exit)
            finally:
                _rt.set_thread_disabled(False)

    def _shutdown_at_exit(self) -> None:
        try:
            self.shutdown()
        except Exception:  # noqa: BLE001, S110
            pass

    def shutdown(self) -> None:
        set_clean_thread_change_hook(None)
        _rt.refresh_st_head(0)
        with self._lock:
            self._stop_event.set()

        while True:
            with self._lock:
                threads = self._threads
                self._thread = None
                self._threads = []
            if not threads:
                break
            for thread in threads:
                thread.join(timeout=30.0)
                if thread.is_alive():
                    raise RuntimeError('paal JIT thread did not stop')
        shutdown_clean_heap()


_RUNTIME: JitRuntime = JitRuntime()


##


def start_runtime(compile_workers: int = 0) -> None:
    _RUNTIME.start(compile_workers)


def shutdown_runtime() -> None:
    _RUNTIME.shutdown()


def is_runtime_idle() -> bool:
    return _RUNTIME.is_idle()


def get_runtime_compile_failure(code: types.CodeType) -> CompileFailure | None:
    return _RUNTIME.get_compile_failure(code)


def get_runtime_compiled_metadata(code: types.CodeType) -> ta.Mapping[str, ta.Any] | None:
    return _RUNTIME.get_compiled_metadata(code)


def configure_runtime(*, engine: Engine | None = None) -> None:
    _RUNTIME.configure(engine=engine)


def add_runtime_trace_listener(listener: TraceListener) -> None:
    _RUNTIME.add_trace_listener(listener)


def remove_runtime_trace_listener(listener: TraceListener) -> None:
    _RUNTIME.remove_trace_listener(listener)


def get_runtime_compiled_codes() -> list[types.CodeType]:
    return _RUNTIME.compiled_codes()
