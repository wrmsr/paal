import _signal  # type: ignore[import-not-found]
import threading
import time
import traceback
import types
import typing as ta
import weakref

from . import _rt
from . import hookless
from .codedicts import code_dicts
from .codedicts import dicts_by_address
from .codedicts import note_function_dicts
from .codedicts import note_other_dicts
from .compiler import CompileFailure
from .compiler import format_instructions
from .engines import Engine
from .engines import get_engine
from .marks import marks_of
from .mir.textstage import WorkerTextStage
from .mir.textstage import set_text_stage


V = ta.TypeVar('V')


##


# ... except once, late (docs/56). The functions past that cost are the program's largest and most central - its
# dispatch loops, its parser - compiled early, while most of what they call was not compiled yet: every such call
# stayed the general call for good. Each gets one more optimizing compile when the queue has stood empty this long,
# with everything it calls known by then; the recompile, as costly as the first, never re-arms.
_LATE_QUIET_S = 2.0

# A compile thread with nothing to do polls for work this often - and, once it has found none this many times in a
# row (about a second), this often: a request then waits up to that long for a thread to notice it, against compiles
# of tenths of seconds.
_IDLE_POLL_S = 0.01
_IDLE_SETTLED_AFTER = 100
_IDLE_SETTLED_POLL_S = 0.05



##


class CodeMap(ta.Generic[V]):
    """
    A weak mapping keyed by code object IDENTITY (docs/42). Code objects compare and hash by value: the same source
    exec'd twice, or two dataclasses' generated __init__ with the same fields, give distinct but equal code objects, and
    a WeakKeyDictionary keyed by them shares one entry between both - each one's compile overwriting the other's
    metadata, and the first to die deleting the entry the other still uses. Entries go away with their code object.
    """

    def __init__(self) -> None:
        super().__init__()

        # (re-entrant: _drop is a weakref callback, and a collection can run one on a thread that is inside one of the
        # locked regions below - which, with a plain lock, then waits for itself)
        self._lock = threading.RLock()
        self._entries: dict[int, tuple[weakref.ref, V]] = {}

    # Entries leave the dict under the lock but are released after it: releasing one can free metadata whose keepalives
    # held the last reference to another code object, whose callback then re-enters _drop.

    def _drop(self, ref: weakref.ref, key: int) -> None:
        # a dead code's callback: remove its entry - unless the address was already reused by a newer code's entry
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
        return entry[1]

    def __setitem__(self, code: types.CodeType, value: V) -> None:
        key = id(code)

        def gone(r: weakref.ref) -> None:
            self._drop(r, key)

        ref = weakref.ref(code, gone)
        with self._lock:
            old = self._entries.get(key)
            self._entries[key] = (ref, value)
        del old

    def pop(self, code: types.CodeType) -> V | None:
        key = id(code)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry[0]() is not code:
                return None
            del self._entries[key]
            return entry[1]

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
        return [c for ref, _ in list(self._entries.values()) if (c := ref()) is not None]


class CompileRequest(ta.NamedTuple):
    """
    A code object to compile and where the request came from (docs/63) - the frame the eval hook made it for: a weak
    reference to that frame's function, and the addresses of its globals and builtins. Nothing of the frame's is
    held: these are the means to find its dicts again, if they are still there. None, 0, 0 for a request made from
    outside the hook (a callee landing, a late recompile, the API).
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


# The synchronous signals: a fault is the faulting thread's own, and stays deliverable to it.
_OWN_SIGNALS = ('SIGSEGV', 'SIGBUS', 'SIGFPE', 'SIGILL', 'SIGTRAP', 'SIGABRT', 'SIGSYS')


def _take_no_signals() -> None:
    # The JIT's own threads take no signals (docs/72). Python runs a signal's handler on the main thread, but the C
    # handler that notes it runs on whichever thread the kernel hands the signal to - and a CPU-time timer's
    # (ITIMER_VIRTUAL, ITIMER_PROF: the whole process's time) is handed to the thread that was running when it
    # expired: a compile thread as often as not, at a moment that has nothing to do with what the main thread is
    # doing. In a program with no threads of its own that is new - its timer used to expire in the main thread,
    # between two of its instructions (CPython's test_itimer_virtual met an expiry after its handler had disarmed
    # the timer) - and on a system that hands a process's signals to any thread, so is every other signal's. With
    # every asynchronous signal blocked here, the kernel hands them to the program's threads as if these were not
    # there.
    # (the C module's functions: `signal`'s own wrap them to turn every number into an enum member, which run in
    # each compile thread was calls enough of the enum machinery for it to be queued for compiling)
    if not hasattr(_signal, 'pthread_sigmask'):
        return
    own = {getattr(_signal, name) for name in _OWN_SIGNALS if hasattr(_signal, name)}
    _signal.pthread_sigmask(_signal.SIG_BLOCK, {s for s in _signal.valid_signals() if s not in own})


class BuiltinModes(ta.NamedTuple):
    """How the built-in engine is asked to compile (paal.install's feedback / registers / specialize)."""

    feedback: bool = False
    registers: bool = False
    specialize: bool = False


class JitRuntime:
    def __init__(self, *, builtin: Engine | None = None) -> None:
        super().__init__()

        # The engine every compile request goes to (paal.engines). None: the built-in one - `builtin`, or the
        # registry's - which is an engine like the others and is loaded when the first request needs it: a session
        # of another engine imports nothing of it (docs/84).
        self._engine: Engine | None = None
        self._builtin: Engine | None = builtin
        # the built-in engine's modes as last configured, and whether it has been told them yet (nothing
        # configured: the engine is as it was made)
        self._modes = BuiltinModes()
        self._modes_told = True

        self._lock = threading.RLock()

        # Keyed weakly by code object so a compiled/failed function is never pinned alive by this bookkeeping - it dies
        # with its normal referrers, and the _rt co_extra freefunc then reaps the native code + state. (Mirror of the
        # C-side per-code state, which is the authoritative store; these hold the richer Python objects.) Keyed by
        # identity, not equality: equal code objects are distinct functions (see CodeMap).
        self._failures: CodeMap[CompileFailure] = CodeMap()
        self._compiled_metadata: CodeMap[ta.Mapping] = CodeMap()

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        # True while the JIT thread is compiling a request (observability: idle = queue empty and not busy)
        self._busy = 0  # compile threads with a compile in flight (docs/54: there may be several)
        self._swaps = 0  # stop-the-worlds made to give functions the vectorcall entry (paal.hookless)
        self._swapped = 0  # ... and the functions given it
        self._compiles = 0  # every compile attempted, for observing that a workload has settled (bench)
        self._optimized = 0  # the optimizing compiles among them that landed (what a soak's rounds got to run)
        self._stale = 0  # ... and those dropped at landing: another compile of the code had landed meanwhile (docs/70)
        self._landing = threading.Lock()  # one optimizing compile lands at a time
        self._threads: list[threading.Thread] = []
        self._workers: int = 0  # compile threads with a text-stage worker subprocess each (install(compile_workers=))
        # {a callee's code address -> the optimized codes whose plans waited on it} (docs/50): when a code at that
        # address compiles, each is queued for an optimizing recompile. Weak: a waiting code may die first.
        self._waiting: dict[int, list[weakref.ref]] = {}
        # the costly compiles whose plans were held back, each owed one late recompile (docs/56); `_quiet_since` when
        # the queue was first seen empty with nothing compiling, `_late_open` once it stayed so for _LATE_QUIET_S
        self._late: list[weakref.ref] = []
        self._quiet_since: float | None = None
        self._late_open = False

    @property
    def compiles(self) -> int:
        return self._compiles

    @property
    def optimized_compiles(self) -> int:
        return self._optimized

    def is_idle(self) -> bool:
        """No compile in progress and none queued - nothing is compiling concurrently with the caller."""

        return self._busy == 0 and _rt.get_compile_queue_length() == 0 and not self._late and \
            not (hookless.is_active() and _rt.pending_swaps())

    @property
    def swaps(self) -> tuple[int, int]:
        """(stop-the-worlds made to give functions the vectorcall entry, functions given it) - paal.hookless."""

        return (self._swaps, self._swapped)

    def _take_late(self) -> types.CodeType | None:
        # with nothing queued: a late recompile to run now (docs/56), once the queue has been quiet long enough -
        # then one after another (and several at once, with several compile threads) until none is owed
        now = time.monotonic()
        with self._lock:
            if not self._late:
                self._late_open = False
                self._quiet_since = None
                return None
            if not self._late_open:
                if self._busy != 0:
                    self._quiet_since = None
                    return None
                if self._quiet_since is None:
                    self._quiet_since = now
                    return None
                if now - self._quiet_since < _LATE_QUIET_S:
                    return None
                self._late_open = True
            while self._late:
                code = self._late.pop(0)()
                if code is not None:
                    return code
            return None

    def _run(self, stop: threading.Event, worker: bool, first: bool = True) -> None:
        # `stop` is this thread's own: a later start() makes a new one, so it can never revive a thread whose shutdown
        # timed out mid-compile - that thread still exits once the compile is done. With `worker`, this thread's text
        # stage is a subprocess of its own (docs/54): several compile threads then run pyqbe and pyasm at once, each in
        # its own process, while the in-process stage stays one compile at a time.
        _take_no_signals()
        _rt.set_thread_disabled(True)
        stage = WorkerTextStage() if worker else None
        set_text_stage(stage)
        idle = 0
        swapped_at = 0.0
        try:
            while not stop.is_set():
                request: CompileRequest | None = None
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
                    if (taken := _rt.take_compile_request_with_origin()) is not None:
                        request = CompileRequest(*taken)
                    elif (late := self._take_late()) is not None:
                        request = CompileRequest(late)
                except MemoryError:
                    pass  # (as below: an allocation failing here is no reason for compiles to stop for good)
                if request is None:
                    # idle: a plain sleep, not stop.wait(0.01) (docs/55) - an Event's timed wait takes its lock by
                    # spinning first (forty sched_yield calls on this build), a hundred times a second per compile
                    # thread: a sampled profile of the settled server found 1.7% of the process's CPU there. And a
                    # thread idle for a second polls five times less often (docs/56): a settled program's compile
                    # threads were still 0.6% of its CPU, waking four hundred times a second for nothing.
                    idle += 1
                    time.sleep(_IDLE_POLL_S if idle < _IDLE_SETTLED_AFTER else _IDLE_SETTLED_POLL_S)
                    continue
                idle = 0

                with self._lock:
                    self._busy += 1
                    self._compiles += 1
                code = request.code
                try:
                    self._compile_one(code, _dicts_of(request))
                except Exception:  # noqa: BLE001
                    try:
                        self._record_internal_failure(code)
                    except Exception:  # noqa: BLE001, S110
                        # (no memory to say so, either - CPython's test_bytes runs with every allocation failing for
                        # a while, in every thread, docs/62: the code stays as it was, and this thread lives on)
                        pass
                finally:
                    del request, code  # (an idle compile thread holds no code object)
                    with self._lock:
                        self._busy -= 1
        finally:
            set_text_stage(None)
            if stage is not None:
                stage.close()
            _rt.set_thread_disabled(False)

    def configure(
            self,
            *,
            feedback: bool = False,
            registers: bool = False,
            specialize: bool = False,
            engine: Engine | None = None,
    ) -> None:
        # `engine`: the engine the session's requests go to (paal.engines); None for the built-in one, whose modes
        # the rest are - all default off, set before the code is (re)compiled, and told to it when it next serves
        # (so that naming no engine loads none).
        with self._lock:
            self._engine = engine
            self._modes = BuiltinModes(feedback, registers, specialize)
            self._modes_told = False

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

        with self._lock:
            self._failures.pop(code)
            self._compiled_metadata[code] = metadata
            if optimizing:
                self._optimized += 1

    def engine_failed(self, code: types.CodeType, failure: CompileFailure, *, keep_code: bool = False) -> None:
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

    def runs_under_monitoring(self, code: types.CodeType) -> bool:
        return _runs_under_monitoring(code)

    def engine_compiled_nothing(self) -> None:
        """The request an engine is serving turned out to need no compile: it is not counted as one (`compiles`)."""

        with self._lock:
            self._compiles -= 1

    ##

    def _compile_one(self, code: types.CodeType, dicts: tuple[dict, dict] | None = None) -> None:
        # Every request is the session's engine's to serve. `dicts`: the globals and builtins the code's functions
        # run in (_dicts_of), when there is one pair to name.
        self._serving().compile_one(self, code, dicts)

    def _serving(self) -> Engine:
        with self._lock:
            engine = self._engine
            if engine is not None:
                return engine
            builtin = self._builtin
            if builtin is None:
                builtin = self._builtin = get_engine('builtin')
            if not self._modes_told:
                builtin.configure(**self._modes._asdict())  # type: ignore[attr-defined]
                self._modes_told = True
            return builtin

    def _wake_waiters(self, code: types.CodeType) -> None:
        # a code compiled: the optimized codes whose plans waited on a callee at its address recompile (docs/50) - as
        # tier-ups, ahead of first compiles; a waiter since died is skipped. (An address reused by another code wakes
        # them for nothing: one recompile, which finds no plan and waits again on whatever it does see.)
        with self._lock:
            waiters = self._waiting.pop(id(code), [])
        for ref in waiters:
            waiter = ref()
            if waiter is not None and waiter is not code:
                _rt.request_tier_up(waiter)

    def _resolve_code(self, addr: int) -> types.CodeType | None:
        # a CALL site's recorded callee (docs/43): only a code object this runtime compiled - and so holds weakly and
        # can vouch is alive - resolves
        return self._compiled_metadata.by_address(addr)

    def resolve_code(self, addr: int) -> types.CodeType | None:
        """A call site's recorded callee, by address: a code object this runtime compiled and holds, or None."""

        return self._resolve_code(addr)

    def _record_internal_failure(self, code: types.CodeType) -> None:
        # An unexpected exception out of a compile (a compiler bug - distinct from an orderly CompileFailure) must never
        # kill the JIT thread: that strands the whole queue and silently pins every function at its current tier, with
        # the traceback lost to the thread's demise. Record it retrievably and keep serving.
        failure = CompileFailure(
            reason='internal_error',
            detail=traceback.format_exc(),
            instructions=format_instructions(code),
        )

        # READY here means working native code is attached - i.e. the crash was a tier-up recompile (only this thread
        # attaches, so the state cannot change under us).
        ready = _rt.get_code_state(code)['state'] == 'READY'

        with self._lock:
            self._failures[code] = failure
            if not ready:
                self._compiled_metadata.pop(code)

        if not ready:
            # A fresh compile crashed. Without this the code would sit QUEUED forever (the eval hook re-queues only from
            # COUNTING); FAILED means the interpreter keeps running it, like any other compile failure.
            _rt.mark_failed(code, failure.reason)

        # else: a tier-up recompile crashed. The optimizer having a bug does not make the code uncompilable, and
        # mark_failed would tear out the attached, correct baseline code - so keep it running at baseline (tier_up_at
        # was zeroed when the tier-up was queued, so it will not re-queue), with the diagnostic retrievable via
        # get_compile_failure().

    def get_compile_failure(self, code: types.CodeType) -> CompileFailure | None:
        with self._lock:
            return self._failures.get(code)

    def get_compiled_metadata(self, code: types.CodeType) -> ta.Mapping[str, ta.Any] | None:
        with self._lock:
            return self._compiled_metadata.get(code)

    def start(self, compile_workers: int = 0) -> None:
        # one compile thread with the in-process text stage (the default), or `compile_workers` threads each with a
        # worker subprocess for its text stage (docs/54)
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return

            self._stop_event = threading.Event()
            self._late = []
            self._quiet_since = None
            self._late_open = False
            self._workers = max(0, compile_workers)
            n = self._workers or 1
            self._threads = [
                threading.Thread(
                    target=self._run,
                    args=(self._stop_event, self._workers > 0, i == 0),
                    name=f'paal-jit-{i}' if n > 1 else 'paal-jit',
                    daemon=True,
                )
                for i in range(n)
            ]
            self._thread = self._threads[0]
            for t in self._threads:
                t.start()

    def shutdown(self) -> None:
        with self._lock:
            threads = self._threads
            self._thread = None
            self._threads = []
            self._late = []

            self._stop_event.set()

        for thread in threads:
            # a thread stops between compiles; one in flight can take seconds on a loaded machine
            thread.join(timeout=30.0)
            if thread.is_alive():
                raise RuntimeError('paal JIT thread did not stop')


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


def configure_runtime(
        *,
        feedback: bool = False,
        registers: bool = False,
        specialize: bool = False,
        engine: Engine | None = None,
) -> None:
    _RUNTIME.configure(
        feedback=feedback,
        registers=registers,
        specialize=specialize,
        engine=engine,
    )
