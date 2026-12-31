import _thread
import atexit
import sys
import threading
import time
import types
import typing as ta
import weakref
lazy import traceback

from . import _rt
from .bytecode.monitoring import is_instrumented
from .codedicts import CodeDictStore
from .engines import DEFAULT_ENGINE
from .engines import CompileJob
from .engines import CompileWorker
from .engines import Engine
from .engines import EngineRegistry
from .engines import InlineCompileWorker
from .hookless import HooklessSession
from .utils.forkhooks import _ForkHookManager
from .workers.base import CompileCancelled
from .workers.base import begin_compile_cancel
from .workers.base import end_compile_cancel
from .workers.base import is_compile_cancelled
from .workers.fork import PaalForkHook
from .workers.fork import abort_all_active_subprocs
from .workers.fork import register_fork_target
from .workers.store import ScopedStore
from .workers.threads import CleanRunner
from .workers.threads import ScratchRunner
from .workers.threads import block_async_signals
from .workers.threads import disable_scratch_runner_code
from .workers.threads import drain_deferred
from .workers.threads import is_scratch_thread
from .workers.threads import restore_signal_mask
from .workers.threads import take_scratch_deferred
from .workers.threads import wait_os_thread_reaped
lazy from .compiler import CompileFailure
lazy from .compiler import format_instructions
lazy from .config import DebugConfig
lazy from .config import SelfAccelMode
lazy from .config import normalize_self_accel
lazy from .marks import marks_of
lazy from .mir.stage import WorkerStage


R = ta.TypeVar('R')
T = ta.TypeVar('T')
V = ta.TypeVar('V')


class RuntimeTraceEvent(ta.NamedTuple):
    """Compile lifecycle event delivered to `TraceListener` callbacks."""

    kind: str  # 'compiled' | 'failed' | 'evicted'
    code: types.CodeType
    payload: ta.Any
    is_self: bool = False


# Observer callback for compile lifecycle events.
TraceListener: ta.TypeAlias = ta.Callable[[RuntimeTraceEvent], None]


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


class _StopSignal:
    """
    Allocation-free, OOM-safe stop signal backed by a single C `_thread.allocate_lock()`.

    Replaces `threading.Event` for `JitRuntime._stop_event`: `threading.Event.wait(timeout)` allocates a fresh
    condition waiter lock on every idle poll and its `Condition.__exit__(self, *args)` can fail to allocate `*args`
    under transient OOM (`_testcapi.set_nomemory`), leaking `_cond._lock` permanently and deadlocking `shutdown()`.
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

    def __setitem__(self, code: types.CodeType, value: V) -> None:
        key = id(code)
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry[0]() is code:
                old: ta.Any = entry[1]
                entry[1] = value
            else:
                old = entry
                self._entries[key] = [_CodeRef(code, self._cb, key), value]
        del old

    def pop(self, code: types.CodeType) -> V | None:
        key = id(code)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry[0]() is not code:
                return None
            del self._entries[key]
            return ta.cast('V', entry[1])

    def clear(self) -> None:
        with self._lock:
            old = self._entries
            self._entries = {}
        del old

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


def _dicts_of(store: CodeDictStore, request: CompileRequest) -> tuple[dict, dict] | None:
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
        found = store.dicts_by_address(request.globals_addr, request.builtins_addr)

    if found is not None and type(found[0]) is dict and type(found[1]) is dict:
        return None if store.note_function_dicts(code, found[0], found[1], request.function_ref) else found

    if request.globals_addr:
        if store.note_other_dicts(code, request.globals_addr, request.builtins_addr):
            return None
        noted = store.code_dicts(code)
        if noted is None or (id(noted.globals), id(noted.builtins)) != (request.globals_addr, request.builtins_addr):
            return None  # (not the dicts that frame ran in: nothing to say about those)
        return noted.globals, noted.builtins

    noted = store.code_dicts(code)
    if noted is None or noted.several:
        return None
    return noted.globals, noted.builtins


def _settle_and_dicts(store: CodeDictStore, taken: tuple[ta.Any, ...]) -> tuple[dict, dict] | None:
    _rt.settle_noted_types()
    return _dicts_of(store, CompileRequest(taken[0], taken[1], taken[2], taken[3]))


_CLEAN_BATCH_MAX_HITS = 64
_CLEAN_BATCH_BUDGET_S = 0.15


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
        '_worker',
        'taken',
        'req_dicts',
        'vault_checked',
        'batch_last_is_self',
    )

    def __init__(self, runtime: JitRuntime, worker: ThreadCompileWorker) -> None:
        self._rt = runtime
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
        cur_is_self = bool(cur[5])
        self.batch_last_is_self = cur_is_self
        _rt.settle_noted_types()
        eng = rt._serving()  # noqa: SLF001
        try_load_clean = getattr(eng, 'try_load_clean', None)
        if try_load_clean is None:
            self.taken = cur
            self.req_dicts = _dicts_of(rt.code_dicts, CompileRequest(cur[0], cur[1], cur[2], cur[3]))
            return True

        batch_t0 = time.monotonic()
        hits_done = 0
        while True:
            code: types.CodeType = cur[0]
            is_tier_up = bool(cur[4])
            if is_compile_cancelled() or rt._stop_event.is_set():  # noqa: SLF001
                rt.engine_compiled_nothing()
                try:
                    _rt.requeue_compile_request(code, is_tier_up, cur_is_self, cur[1], cur[2], cur[3])
                except Exception:  # noqa: BLE001, S110
                    pass
                return False

            req_dicts = _dicts_of(rt.code_dicts, CompileRequest(cur[0], cur[1], cur[2], cur[3]))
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
                rt._stop_event.is_set() or  # noqa: SLF001
                hits_done >= _CLEAN_BATCH_MAX_HITS or
                (time.monotonic() - batch_t0) >= _CLEAN_BATCH_BUDGET_S
            ):
                return False

            nxt = _rt.take_compile_request_for_worker()
            if nxt is None:
                return False
            nxt_is_self = bool(nxt[5])
            with rt._lock:  # noqa: SLF001
                rt._compiles += 1  # noqa: SLF001
                if cur_is_self != nxt_is_self:
                    if nxt_is_self:
                        rt._user_busy -= 1  # noqa: SLF001
                    else:
                        rt._user_busy += 1  # noqa: SLF001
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
    # (uses `_signal` directly via `paal.workers.threads.block_async_signals`: `signal`'s own wrappers turn every
    # number into an enum member, which run in each compile thread was calls enough of the enum machinery for it to
    # be queued)
    block_async_signals()


class JitRuntime:
    def __init__(self, *, engine: Engine | None = None) -> None:
        super().__init__()

        # The engine every compile request goes to (paal.engines). None resolves lazily to `_engine_name` (or
        # DEFAULT_ENGINE) on first request so installing a builtin engine never imports its compiler stack upfront.
        self._engine: Engine | None = engine
        self._engine_name: str | None = engine.name if engine is not None else None

        self.code_dicts: CodeDictStore = CodeDictStore()
        self.hookless_session: HooklessSession = HooklessSession()
        self.engines: EngineRegistry = EngineRegistry()

        # Harness/session defaults (set by test harnesses via `api.set_default_*`, or tracked across `install()` calls).
        self.default_engine: str | None = None
        self.default_hookless: bool = False
        self.default_direct_entries: bool | None = None
        self.default_memory_model: ta.Literal['strict', 'relaxed'] | None = None
        self.last_session_engine: str | None = None
        self.last_session_memory_model: str | None = None

        self._lock = threading.RLock()

        # Keyed weakly by code object so a compiled/failed function is never pinned alive by this bookkeeping - it dies
        # with its normal referrers, and the _rt co_extra freefunc then reaps the native code + state. Keyed by
        # identity, not equality: equal code objects are distinct functions (see CodeMap).
        self._failures: CodeMap[CompileFailure] = CodeMap()
        self._compiled_metadata: CodeMap[ta.Mapping] = CodeMap()

        self._stop_event = _StopSignal()
        self._thread: threading.Thread | None = None

        self._busy = 0  # compile threads with a compile in flight (docs/54: there may be several)
        self._user_busy = 0  # compile threads currently serving a user (non-self_accel) compile request
        self._idle_flush_pending = False  # engine.on_idle() due once compiles drain (served by worker 0)
        self._idle_flush_busy = 0  # engine.on_idle() currently executing
        self._swaps = 0  # stop-the-worlds made to give functions the vectorcall entry (paal.hookless)
        self._swapped = 0  # ... and the functions given it
        self._compiles = 0  # every compile attempted, for observing that a workload has settled (bench)
        self._optimized = 0  # the optimizing compiles among them that landed (what a soak's rounds got to run)
        self._threads: list[threading.Thread] = []
        self._runners: list[ScratchRunner] = []
        self._stages: list[WorkerStage | None] = []
        self._clean_runner: CleanRunner | None = None
        self._workers: int = 0  # compile threads with a backend worker subprocess each (install(compile_workers=))
        self._self_accel_mode: SelfAccelMode = 'off'  # compiler self-acceleration mode ('off' | 'prepack' | 'dynamic')
        self._reclaim_code: bool = False  # opt-in background Stage 2/3 code-memory reaping & cache sweep
        self._max_bytecode_bytes: int | None = None  # optional override for engine max bytecode size (0 = unlimited)
        self._debug: DebugConfig | None = None
        self._trace_listeners: tuple[TraceListener, ...] = ()
        self._atexit_registered: bool = False
        self._fork_registered: bool = False
        self._fork_quiescing: bool = False
        self._fork_had_threads: bool = False

    @property
    def engine_name(self) -> str | None:
        eng = self._engine
        if eng is not None:
            return eng.name
        return self._engine_name

    @property
    def debug(self) -> DebugConfig:
        return self._debug if self._debug is not None else DebugConfig()

    @property
    def sync(self) -> bool:
        return self._debug.sync if self._debug is not None else False

    @property
    def raise_on_error(self) -> bool:
        return self._debug.raise_on_error if self._debug is not None else False

    @property
    def self_accel_mode(self) -> SelfAccelMode:
        return self._self_accel_mode

    @property
    def self_accel(self) -> bool:
        return self._self_accel_mode != 'off'

    @property
    def self_accel_dynamic(self) -> bool:
        return self._self_accel_mode == 'dynamic'

    @property
    def reclaim_code(self) -> bool:
        return self._reclaim_code

    def configure_reclaim(self, enabled: bool) -> None:
        self._reclaim_code = bool(enabled)

    @property
    def max_bytecode_bytes(self) -> int | None:
        return self._max_bytecode_bytes

    def configure_max_bytecode(self, max_bytes: int | None) -> None:
        self._max_bytecode_bytes = max_bytes

    @property
    def compiles(self) -> int:
        return self._compiles

    @property
    def optimized_compiles(self) -> int:
        return self._optimized

    @property
    def clean_runner(self) -> CleanRunner | None:
        return self._clean_runner

    def run_on_clean_runner(self, fn: ta.Callable[[], T]) -> T:
        """
        Execute `fn()` on the runtime's current dedicated `CleanRunner` when multi-worker mode is active, or inline
        otherwise. Safe to hold across `os.fork()` because it resolves `self._clean_runner` dynamically.
        """

        cr = self._clean_runner
        if cr is not None:
            return cr.run(fn)
        return fn()

    def is_idle(self, *, user_only: bool = False) -> bool:
        """
        No compile in progress and none queued - nothing is compiling concurrently with the caller.
        When `user_only=True`, ignore queued or in-flight `self_accel` compiler compiles and self swaps.
        """

        if user_only:
            return (
                self._user_busy == 0 and
                _rt.get_compile_queue_length(user_only=True) == 0 and
                not (self.hookless_session.is_active() and _rt.pending_swaps(user_only=True))
            )
        has_workers = bool(self._threads)
        return (
            self._busy == 0 and
            (not has_workers or (not self._idle_flush_pending and self._idle_flush_busy == 0)) and
            _rt.get_compile_queue_length() == 0 and
            not (self.hookless_session.is_active() and _rt.pending_swaps())
        )

    def force_fresh_next_session(self) -> None:
        """Force the next `install()` to start a fresh `_rt` generation even if the engine name matches."""

        self.last_session_engine = '__fresh__'

    @property
    def swaps(self) -> tuple[int, int]:
        """(stop-the-worlds made to give functions the vectorcall entry, functions given it) - paal.hookless."""

        with self._lock:
            return (self._swaps, self._swapped)

    def flush_swaps(self) -> int:
        """Give any functions waiting in hookless `swap_pending` the vectorcall entry now."""

        if not self.hookless_session.is_active() or _rt.pending_swaps() == 0:
            return 0
        n = _rt.swap_vectorcalls()
        if n > 0:
            with self._lock:
                self._swapped += n
                self._swaps += 1
        return n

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
            clean_cb(lambda: _SlotDispatcher(self, slot_worker)) if clean_cb is not None else None
        )
        try:
            while not stop.is_set():
                taken: ta.Any = None
                is_tier_up = False

                try:
                    # a session with no hook (docs/74): the functions waiting to be given the entry get it, all of
                    # them inside one stop-the-world - here, on the first compile thread, between compiles
                    now = time.monotonic()
                    if first and self.hookless_session.swap_due(swapped_at, now):
                        swapped_at = now
                        self.flush_swaps()
                    if first and self._reclaim_code and (
                        (self._compiles != last_reclaim_compiles and (now - reclaimed_at) >= 0.25) or
                        (now - reclaimed_at) >= 1.0
                    ):
                        reclaimed_at = now
                        last_reclaim_compiles = self._compiles
                        self._reclaim_and_sweep()
                except MemoryError:
                    pass  # (as below: nothing this loop does may end the thread for want of memory)

                try:
                    # (the types the running code noted since the last look, docs/63: held weakly from here on;
                    # multi-worker slots settle inside `_SlotDispatcher.try_clean_batch` while busy)
                    if self._clean_runner is None:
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
                    if first and self.hookless_session.is_active() and _rt.pending_swaps() > 0:
                        now = time.monotonic()
                        if idle == 1 or self.hookless_session.swap_due(swapped_at, now):
                            try:
                                if self.flush_swaps() > 0:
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
                                    self.notify_engine_idle()
                                except MemoryError:
                                    pass
                                finally:
                                    with self._lock:
                                        self._idle_flush_busy -= 1
                    if first and self._reclaim_code and idle == 2 and self._compiles != last_reclaim_compiles:
                        try:
                            reclaimed_at = time.monotonic()
                            last_reclaim_compiles = self._compiles
                            self._reclaim_and_sweep()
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

                    has_pending_swaps = first and self.hookless_session.is_active() and _rt.pending_swaps() > 0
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
                    self._compiles += 1
                    if getattr(self._engine, 'on_idle', None) is not None:
                        self._idle_flush_pending = True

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
                        self._compile_one(
                            slot_worker,
                            CompileJob(
                                code,
                                _dicts_of(self.code_dicts, CompileRequest(taken[0], taken[1], taken[2], taken[3])),
                                is_self=is_self,
                            ),
                        )
                except CompileCancelled:
                    cancelled = True
                    try:
                        self.engine_compiled_nothing()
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
                        self._record_internal_failure(code, run_clean=slot_worker.run_clean, is_self=is_self)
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

    def _reclaim_and_sweep(self, *, release_reserve: bool = False) -> None:
        def _do() -> None:
            _rt.reclaim_code_memory(force_poll=True, release_reserve=release_reserve)
            evicted = _rt.sweep_code_cache()
            if evicted:
                with self._lock:
                    for co in evicted:
                        self._compiled_metadata.pop(co)
                        self._failures.pop(co)
                if self._trace_listeners:
                    for co in evicted:
                        self._notify_trace(RuntimeTraceEvent('evicted', co, None))

        clean_runner = self._clean_runner
        if clean_runner is not None and clean_runner.alive:
            clean_runner.run(_do)
        else:
            _do()

    def configure(self, *, engine: Engine | None = None, engine_name: str | None = None) -> None:
        with self._lock:
            self._engine = engine
            self._engine_name = engine.name if engine is not None else engine_name
            self._idle_flush_pending = False

    def add_trace_listener(self, listener: TraceListener) -> None:
        with self._lock:
            if listener not in self._trace_listeners:
                self._trace_listeners = (*self._trace_listeners, listener)

    def remove_trace_listener(self, listener: TraceListener) -> None:
        with self._lock:
            self._trace_listeners = tuple(fn for fn in self._trace_listeners if fn != listener)

    def _notify_trace(self, event: RuntimeTraceEvent) -> None:
        listeners = self._trace_listeners
        if not listeners:
            return
        for fn in listeners:
            try:
                fn(event)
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
            is_self: bool = False,
    ) -> None:
        """
        Record what an engine compiled for `code` (get_compiled_metadata), clearing any failure recorded for it.
        `optimizing`: counted with the optimizing compiles (`optimized_compiles`: what a soak reports).
        """

        with self._lock:
            self._failures.pop(code)
            self._compiled_metadata[code] = metadata
            if optimizing:
                self._optimized += 1
        if self._trace_listeners:
            self._notify_trace(RuntimeTraceEvent('compiled', code, metadata, is_self=is_self))

    def engine_failed(
            self,
            code: types.CodeType,
            failure: CompileFailure,
            *,
            keep_code: bool = False,
            is_self: bool = False,
    ) -> None:
        """
        Record that an engine could not compile `code`. Unless `keep_code` - a recompile failed, and what is attached
        still runs - the code is marked failed: the interpreter runs it from here on.
        """

        with self._lock:
            self._failures[code] = failure
            if not keep_code:
                self._compiled_metadata.pop(code)
        if not keep_code:
            _rt.mark_failed(code, failure.reason)
        if self._trace_listeners:
            self._notify_trace(RuntimeTraceEvent('failed', code, failure, is_self=is_self))

    def compiles_under_monitoring(self, code: types.CodeType) -> bool:
        dbg = self._debug
        return (
            (dbg is not None and (dbg.compile_under_monitoring or dbg.run_under_monitoring)) or
            _runs_under_monitoring(code)
        )

    def runs_under_monitoring(self, code: types.CodeType) -> bool:
        dbg = self._debug
        return (dbg is not None and dbg.run_under_monitoring) or _runs_under_monitoring(code)

    def engine_compiled_nothing(self) -> None:
        """The request an engine is serving turned out to need no compile: it is not counted as one (`compiles`)."""

        with self._lock:
            self._compiles -= 1

    ##

    def _drain_sync(self) -> None:
        """
        Drain all pending compile requests and hookless vectorcall swaps directly on the calling thread. Used in
        synchronous single-thread debug mode (`DebugConfig(sync=True)`) so the entire compile pipeline runs on the
        active call stack with zero background threads.
        """

        sync_worker = InlineCompileWorker(stop_check=self._stop_event.is_set)
        while True:
            if sync_worker.is_stopping() or is_compile_cancelled():
                return
            _rt.settle_noted_types()
            taken = _rt.take_compile_request_for_worker()
            if taken is None:
                break

            code: types.CodeType = taken[0]
            is_tier_up = bool(taken[4])
            is_self = bool(taken[5])
            cancelled = False
            with self._lock:
                self._busy += 1
                if not is_self:
                    self._user_busy += 1
                self._compiles += 1
            try:
                self._compile_one(
                    sync_worker,
                    CompileJob(
                        code,
                        _dicts_of(self.code_dicts, CompileRequest(taken[0], taken[1], taken[2], taken[3])),
                        is_self=is_self,
                    ),
                )
            except CompileCancelled:
                cancelled = True
                try:
                    self.engine_compiled_nothing()
                    _rt.requeue_compile_request(code, is_tier_up, is_self, taken[1], taken[2], taken[3])
                except Exception:  # noqa: BLE001, S110
                    pass
                return
            except Exception:  # noqa: BLE001
                try:
                    self._record_internal_failure(code, is_self=is_self)
                except Exception:  # noqa: BLE001, S110
                    pass
                if self.raise_on_error:
                    raise
            finally:
                if is_tier_up and not cancelled:
                    try:
                        _rt.finish_compile_request(code)
                    except Exception:  # noqa: BLE001, S110
                        pass
                del taken, code
                with self._lock:
                    self._busy -= 1
                    if not is_self:
                        self._user_busy -= 1

        self.flush_swaps()
        self.notify_engine_idle()

    def notify_engine_idle(self) -> None:
        eng = self._engine
        on_idle = getattr(eng, 'on_idle', None) if eng is not None else None
        if on_idle is None:
            return
        try:
            clean_runner = self._clean_runner
            if clean_runner is not None and clean_runner.alive:
                clean_runner.run(on_idle)
            else:
                on_idle()
        except Exception:  # noqa: BLE001, S110
            pass

    def flush_engine(self) -> None:
        eng = self._engine
        on_shutdown = getattr(eng, 'on_shutdown', None) if eng is not None else None
        if on_shutdown is None:
            return
        try:
            clean_runner = self._clean_runner
            if clean_runner is not None and clean_runner.alive:
                clean_runner.run(on_shutdown)
            else:
                on_shutdown()
        except Exception:  # noqa: BLE001, S110
            pass

    def _compile_one(self, worker: CompileWorker, job: CompileJob) -> None:
        if is_compile_cancelled():
            raise CompileCancelled('compile cancelled before dispatch')
        if worker.is_stopping():
            return
        code = job.code
        if is_instrumented(code) and not worker.run_clean(lambda: self.compiles_under_monitoring(code)):
            ready = _rt.get_code_state(code)['state'] == 'READY'
            self.engine_failed(
                code,
                worker.run_clean(lambda: CompileFailure(
                    reason='instrumented',
                    detail='tracing/profiling/monitoring is active; refusing',
                    instructions=(),
                )),
                keep_code=ready,
                is_self=job.is_self,
            )
            return
        self._serving(run_clean=worker.run_clean).compile_one(self, worker, job)

    def _serving(
            self,
            *,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
    ) -> Engine:
        eng = self._engine
        if eng is not None:
            return eng
        name = self._engine_name or DEFAULT_ENGINE

        def _load_clean() -> Engine:
            # Resolve runtime's lazy compiler-side bindings on the clean heap so scratch threads never import them.
            _ = (marks_of, CompileFailure, format_instructions)
            return self.engines.get(name)

        loaded = run_clean(_load_clean) if run_clean is not None else _load_clean()
        with self._lock:
            if self._engine is None:
                self._engine = loaded
            return self._engine

    def _resolve_code(self, addr: int) -> types.CodeType | None:
        return self._compiled_metadata.by_address(addr)

    def resolve_code(self, addr: int) -> types.CodeType | None:
        """A call site's recorded callee, by address: a code object this runtime compiled and holds, or None."""

        return self._resolve_code(addr)

    def _record_internal_failure(
            self,
            code: types.CodeType,
            *,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
            is_self: bool = False,
    ) -> None:
        exc_type, exc_val, exc_tb = sys.exc_info()

        def _commit_failure() -> CompileFailure:
            tb = (
                ''.join(traceback.format_exception(exc_type, exc_val, exc_tb))
                if exc_type is not None else ''
            )
            failure = CompileFailure(
                reason='internal_error',
                detail=tb,
                instructions=format_instructions(code),
            )
            ready = _rt.get_code_state(code)['state'] == 'READY'

            with self._lock:
                self._failures[code] = failure
                if not ready:
                    self._compiled_metadata.pop(code)

            if not ready:
                _rt.mark_failed(code, failure.reason)
            return failure

        failure = run_clean(_commit_failure) if run_clean is not None else _commit_failure()
        if self._trace_listeners:
            self._notify_trace(RuntimeTraceEvent('failed', code, failure, is_self=is_self))

    def get_compile_failure(self, code: types.CodeType) -> CompileFailure | None:
        with self._lock:
            return self._failures.get(code)

    def get_compiled_metadata(self, code: types.CodeType) -> ta.Mapping[str, ta.Any] | None:
        with self._lock:
            return self._compiled_metadata.get(code)

    def _spawn_workers_locked(self, *, reuse_stages: bool) -> None:
        self._stop_event = _StopSignal()
        # In self-accel mode (`'prepack'` or `'dynamic'`), keep QBE+ASM in-process (or on Vault's own
        # `RelocWorkerPool`) rather than offloading over pipes to unaccelerated `paal.mir.worker` subprocesses.
        use_subproc = self._workers > 0 and self._self_accel_mode == 'off'
        n = self._workers or 1
        if reuse_stages and len(self._stages) == n:
            stages: list[WorkerStage | None] = self._stages
        else:
            stages = [None] * n
            self._stages = stages
        _rt.set_thread_disabled(True)
        try:
            if _rt.is_installed():
                disable_runtime_control_code()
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

    def start(
            self,
            compile_workers: int = 0,
            *,
            self_accel: SelfAccelMode | bool = 'off',
            debug: DebugConfig | None = None,
    ) -> None:
        with self._lock:
            self._debug = debug

            if not self._atexit_registered:
                # Stop compile threads and uninstall hooks/sync callbacks before CPython 3.15t's _Py_Finalize tears
                # down module dicts or hangs daemon threads while they may hold internal locks (e.g. types.mutex).
                self._atexit_registered = True
                atexit.register(self._shutdown_at_exit)

            if not self._fork_registered:
                self._fork_registered = True
                register_fork_target(self)

            if debug is not None and debug.sync:
                self._stop_event = _StopSignal()
                self._workers = 0
                self._self_accel_mode = 'off'
                return

            if self._thread is not None and self._thread.is_alive():
                return

            self._workers = max(0, compile_workers)
            raw_sa: object = self_accel
            if raw_sa is False:
                self._self_accel_mode = 'off'
            elif raw_sa is True:
                self._self_accel_mode = 'dynamic'
            elif raw_sa == 'off' or raw_sa == 'prepack' or raw_sa == 'dynamic':
                self._self_accel_mode = raw_sa
            else:
                self._self_accel_mode = normalize_self_accel(raw_sa)  # type: ignore[arg-type]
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
            if had and _rt.is_installed() and not self.sync:
                self._spawn_workers_locked(reuse_stages=True)

    def reset_after_fork_child(self) -> None:
        self._lock = threading.RLock()
        self._stop_event = _StopSignal()
        self._failures._lock = threading.RLock()  # noqa: SLF001
        self._compiled_metadata._lock = threading.RLock()  # noqa: SLF001
        self.code_dicts._lock = threading.RLock()  # noqa: SLF001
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
        if had and _rt.is_installed() and not self.sync:
            self._spawn_workers_locked(reuse_stages=False)

    def _shutdown_at_exit(self) -> None:
        try:
            self.shutdown()
            if _rt.is_installed():
                self.hookless_session.end()
                _rt.uninstall()
        except Exception:  # noqa: BLE001, S110
            pass

    def shutdown(self) -> None:
        prev_disabled = _rt.is_thread_disabled()
        if not prev_disabled:
            _rt.set_thread_disabled(True)
        try:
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

            self.flush_engine()
            with self._lock:
                clean_runner = self._clean_runner
                self._clean_runner = None
                self._idle_flush_pending = False
                self._idle_flush_busy = 0
                self._self_accel_mode = 'off'
                reclaim_on_shutdown = self._reclaim_code
                self._reclaim_code = False
                self._debug = None
            if clean_runner is not None:
                clean_runner.stop(timeout=_SHUTDOWN_JOIN_TIMEOUT_S)
            if reclaim_on_shutdown:
                try:
                    _rt.reclaim_code_memory(force_poll=True, release_reserve=False)
                except Exception:  # noqa: BLE001, S110
                    pass
        finally:
            if not prev_disabled:
                _rt.set_thread_disabled(False)


_RUNTIME: JitRuntime = JitRuntime()


##


def start_runtime(
        compile_workers: int = 0,
        *,
        self_accel: SelfAccelMode | bool = 'off',
        debug: DebugConfig | None = None,
) -> None:
    _RUNTIME.start(compile_workers, self_accel=self_accel, debug=debug)


def shutdown_runtime() -> None:
    _RUNTIME.shutdown()


def is_runtime_idle(*, user_only: bool = False) -> bool:
    return _RUNTIME.is_idle(user_only=user_only)


def flush_runtime_swaps() -> int:
    return _RUNTIME.flush_swaps()


def get_runtime_compile_failure(code: types.CodeType) -> CompileFailure | None:
    return _RUNTIME.get_compile_failure(code)


def get_runtime_compiled_metadata(code: types.CodeType) -> ta.Mapping[str, ta.Any] | None:
    return _RUNTIME.get_compiled_metadata(code)


def configure_runtime(*, engine: Engine | None = None, engine_name: str | None = None) -> None:
    _RUNTIME.configure(engine=engine, engine_name=engine_name)


def configure_runtime_reclaim(enabled: bool) -> None:
    _RUNTIME.configure_reclaim(enabled)


def add_runtime_trace_listener(listener: TraceListener) -> None:
    _RUNTIME.add_trace_listener(listener)


def remove_runtime_trace_listener(listener: TraceListener) -> None:
    _RUNTIME.remove_trace_listener(listener)


def get_runtime_compiled_codes() -> list[types.CodeType]:
    return _RUNTIME.compiled_codes()


_RUNTIME_CONTROL_FUNCS: tuple[ta.Any, ...] = (
    JitRuntime._run,  # noqa: SLF001
    JitRuntime._spawn_workers_locked,  # noqa: SLF001
    JitRuntime.prepare_quiesce_before_fork,
    JitRuntime.join_before_fork,
    JitRuntime.resume_after_fork_parent,
    JitRuntime.reset_after_fork_child,
    JitRuntime.shutdown,
    JitRuntime.is_idle,
    JitRuntime.compiles,
    JitRuntime.optimized_compiles,
    ThreadCompileWorker.is_stopping,
    InlineCompileWorker.is_stopping,
    JitRuntime.flush_swaps,
    JitRuntime.get_compile_failure,
    JitRuntime.get_compiled_metadata,
    _StopSignal.is_set,
    _StopSignal.set,
    _StopSignal.wait,
    _ForkHookManager._before_fork,  # noqa: SLF001
    _ForkHookManager._after_fork_in_parent,  # noqa: SLF001
    _ForkHookManager._after_fork_in_child,  # noqa: SLF001
    PaalForkHook._before_fork,  # noqa: SLF001
    PaalForkHook._after_fork_in_parent,  # noqa: SLF001
    PaalForkHook._after_fork_in_child,  # noqa: SLF001
    CodeMap.get,
    HooklessSession.is_active,
    is_runtime_idle,
    flush_runtime_swaps,
    get_runtime_compile_failure,
    get_runtime_compiled_metadata,
)


def disable_runtime_control_code() -> None:
    """
    Disable JIT compilation of runtime worker/introspection/control-plane functions so querying runtime state or
    polling for idle never compiles, tiers up, or retires runtime plumbing.
    """

    for fn in _RUNTIME_CONTROL_FUNCS:
        if isinstance(fn, property):
            fn = fn.fget
        if fn is not None:
            _rt.disable_code(fn.__code__)
