"""Core `JitRuntime` coordinator, default `_RUNTIME` instance, and runtime control-plane entrypoints."""
import atexit
import sys
import threading
import types
import typing as ta
lazy import traceback

from .. import _rt
from ..bytecode.monitoring import is_instrumented
from ..codedicts import CodeDictStore
from ..engines import DEFAULT_ENGINE
from ..engines import CompileJob
from ..engines import CompileWorker
from ..engines import Engine
from ..engines import EngineRegistry
from ..engines import InlineCompileWorker
from ..hookless import HooklessSession
from ..utils.forkhooks import _ForkHookManager
from ..workers.base import CompileCancelled
from ..workers.base import is_compile_cancelled
from ..workers.fork import PaalForkHook
from ..workers.fork import register_fork_target
from ..workers.threads import CleanRunner
from ..workers.threads import ScratchRunner
from .codemap import CodeMap
from .events import RuntimeTraceEvent
from .events import TraceBus
from .events import TraceListener
from .requests import CompileRequest
from .requests import dicts_of
from .workers import ThreadCompileWorker
from .workers import WorkerPoolController
from .workers import _StopSignal
lazy from ..compiler import CompileFailure
lazy from ..compiler import format_instructions
lazy from ..config import DebugConfig
lazy from ..config import SelfAccelMode
lazy from ..config import normalize_self_accel
lazy from ..marks import marks_of
lazy from ..mir.stage import WorkerStage


if ta.TYPE_CHECKING:
    from ..diag import Diagnostics


T = ta.TypeVar('T')


##


def _runs_under_monitoring(code: types.CodeType) -> bool:
    # Native code emits no monitoring events, so the hook runs a frame in the interpreter while any monitoring is active
    # (a debugger, a profiler, coverage) - except for code marked @compile_under_instrumentation, which opted in to
    # running jitted under a debugger (single-stepping the JIT's own tests).
    return marks_of(code).compile_under_instrumentation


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
        self._trace: TraceBus = TraceBus()
        self._pool: WorkerPoolController = WorkerPoolController(
            self,
            disable_control_code=disable_runtime_control_code,
        )

        self._swaps = 0  # stop-the-worlds made to give functions the vectorcall entry (paal.hookless)
        self._swapped = 0  # ... and the functions given it
        self._compiles = 0  # every compile attempted, for observing that a workload has settled (bench)
        self._optimized = 0  # the optimizing compiles among them that landed (what a soak's rounds got to run)
        self._self_accel_mode: SelfAccelMode = 'off'  # compiler self-acceleration mode ('off' | 'prepack' | 'dynamic')
        self._reclaim_code: bool = False  # opt-in background Stage 2/3 code-memory reaping & cache sweep
        self._max_bytecode_bytes: int | None = None  # optional override for engine max bytecode size (0 = unlimited)
        self._debug: DebugConfig | None = None
        self._diagnostics: Diagnostics | None = None
        self._atexit_registered: bool = False
        self._fork_registered: bool = False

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
    def diagnostics(self) -> Diagnostics | None:
        return self._diagnostics

    def configure_diagnostics(self, diagnostics: Diagnostics | None) -> None:
        self._diagnostics = diagnostics

    @property
    def compiles(self) -> int:
        return self._compiles

    @property
    def optimized_compiles(self) -> int:
        return self._optimized

    @property
    def is_running(self) -> bool:
        return self._pool.is_running

    @property
    def clean_runner(self) -> CleanRunner | None:
        return self._pool.clean_runner

    @property
    def _clean_runner(self) -> CleanRunner | None:
        return self._pool.clean_runner

    @property
    def _runners(self) -> list[ScratchRunner]:
        return self._pool.runners

    @property
    def _stages(self) -> list[WorkerStage | None]:
        return self._pool.stages

    def run_on_clean_runner(self, fn: ta.Callable[[], T]) -> T:
        """
        Execute `fn()` on the runtime's current dedicated `CleanRunner` when multi-worker mode is active, or inline
        otherwise. Safe to hold across `os.fork()` because it resolves the active `CleanRunner` dynamically.
        """

        return self._pool.run_on_clean_runner(fn)

    def has_engine_on_idle(self) -> bool:
        return getattr(self._engine, 'on_idle', None) is not None

    def _note_compile_started(self) -> None:
        with self._lock:
            self._compiles += 1

    def is_idle(self, *, user_only: bool = False) -> bool:
        """
        No compile in progress and none queued - nothing is compiling concurrently with the caller.
        When `user_only=True`, ignore queued or in-flight `self_accel` compiler compiles and self swaps.
        """

        return self._pool.is_idle(user_only=user_only)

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

    def _reclaim_and_sweep(self, *, release_reserve: bool = False) -> None:
        def _do() -> None:
            _rt.reclaim_code_memory(force_poll=True, release_reserve=release_reserve)
            evicted = _rt.sweep_code_cache()
            if evicted:
                with self._lock:
                    for co in evicted:
                        self._compiled_metadata.pop(co)
                        self._failures.pop(co)
                if self._trace.has_listeners:
                    for co in evicted:
                        self._trace.notify(RuntimeTraceEvent('evicted', co, None))

        self._pool.run_if_clean_alive(_do)

    def configure(self, *, engine: Engine | None = None, engine_name: str | None = None) -> None:
        with self._lock:
            self._engine = engine
            self._engine_name = engine.name if engine is not None else engine_name
        self._pool.clear_idle_flush_pending()

    def add_trace_listener(self, listener: TraceListener) -> None:
        self._trace.add(listener)

    def remove_trace_listener(self, listener: TraceListener) -> None:
        self._trace.remove(listener)

    def _notify_trace(self, event: RuntimeTraceEvent) -> None:
        self._trace.notify(event)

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
        if self._trace.has_listeners:
            self._trace.notify(RuntimeTraceEvent('compiled', code, metadata, is_self=is_self))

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
        if self._trace.has_listeners:
            self._trace.notify(RuntimeTraceEvent('failed', code, failure, is_self=is_self))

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

        sync_worker = InlineCompileWorker(stop_check=self._pool.stop_event.is_set)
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
            self._pool.begin_sync_compile(is_self=is_self)
            try:
                self._compile_one(
                    sync_worker,
                    CompileJob(
                        code,
                        dicts_of(self.code_dicts, CompileRequest(taken[0], taken[1], taken[2], taken[3])),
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
                self._pool.end_sync_compile(is_self=is_self)

        self.flush_swaps()
        self.notify_engine_idle()

    def notify_engine_idle(self) -> None:
        eng = self._engine
        on_idle = getattr(eng, 'on_idle', None) if eng is not None else None
        if on_idle is None:
            return
        try:
            self._pool.run_if_clean_alive(on_idle)
        except Exception:  # noqa: BLE001, S110
            pass

    def flush_engine(self) -> None:
        eng = self._engine
        on_shutdown = getattr(eng, 'on_shutdown', None) if eng is not None else None
        if on_shutdown is None:
            return
        try:
            self._pool.run_if_clean_alive(on_shutdown)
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
        if self._trace.has_listeners:
            self._trace.notify(RuntimeTraceEvent('failed', code, failure, is_self=is_self))

    def get_compile_failure(self, code: types.CodeType) -> CompileFailure | None:
        with self._lock:
            return self._failures.get(code)

    def get_compiled_metadata(self, code: types.CodeType) -> ta.Mapping[str, ta.Any] | None:
        with self._lock:
            return self._compiled_metadata.get(code)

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
                self._pool.reset_for_sync_mode()
                self._self_accel_mode = 'off'
                return

            if self._pool.is_running:
                return

            raw_sa: object = self_accel
            if raw_sa is False:
                self._self_accel_mode = 'off'
            elif raw_sa is True:
                self._self_accel_mode = 'dynamic'
            elif raw_sa == 'off' or raw_sa == 'prepack' or raw_sa == 'dynamic':
                self._self_accel_mode = raw_sa
            else:
                self._self_accel_mode = normalize_self_accel(raw_sa)  # type: ignore[arg-type]
            self._pool.start(compile_workers)

    def prepare_quiesce_before_fork(self) -> None:
        self._pool.prepare_quiesce_before_fork()

    def join_before_fork(self) -> None:
        self._pool.join_before_fork()

    def resume_after_fork_parent(self) -> None:
        self._pool.resume_after_fork_parent()

    def reset_after_fork_child(self) -> None:
        self._lock = threading.RLock()
        self._failures.reset_lock_after_fork()
        self._compiled_metadata.reset_lock_after_fork()
        self._trace.reset_lock_after_fork()
        self.code_dicts._lock = threading.RLock()  # noqa: SLF001
        self._pool.reset_after_fork_child()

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
            self._pool.shutdown(on_before_stop_clean=self.flush_engine)
            with self._lock:
                self._self_accel_mode = 'off'
                reclaim_on_shutdown = self._reclaim_code
                self._reclaim_code = False
                self._debug = None
            if reclaim_on_shutdown:
                try:
                    _rt.reclaim_code_memory(force_poll=True, release_reserve=False)
                except Exception:  # noqa: BLE001, S110
                    pass
        finally:
            if not prev_disabled:
                _rt.set_thread_disabled(False)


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
    WorkerPoolController._run,  # noqa: SLF001
    WorkerPoolController._spawn_workers_locked,  # noqa: SLF001
    WorkerPoolController.prepare_quiesce_before_fork,
    WorkerPoolController.join_before_fork,
    WorkerPoolController.resume_after_fork_parent,
    WorkerPoolController.reset_after_fork_child,
    WorkerPoolController.shutdown,
    WorkerPoolController.is_idle,
    WorkerPoolController.is_running,
    WorkerPoolController.is_stopping,
    JitRuntime.prepare_quiesce_before_fork,
    JitRuntime.join_before_fork,
    JitRuntime.resume_after_fork_parent,
    JitRuntime.reset_after_fork_child,
    JitRuntime.shutdown,
    JitRuntime.is_idle,
    JitRuntime.is_running,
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


_RUNTIME: JitRuntime = JitRuntime()
