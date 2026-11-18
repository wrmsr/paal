import _signal  # type: ignore[import-not-found]
import threading
import time
import traceback
import types
import typing as ta
import weakref

from . import _rt
from . import hookless
from .baseline.inline import code_dicts
from .baseline.inline import dicts_by_address
from .baseline.inline import note_function_dicts
from .baseline.inline import note_other_dicts
from .baseline.opto import OptoCompiler
from .baseline.tier import BaselineCompiler
from .compiler import CompileFailure
from .compiler import format_instructions
from .engines import Engine
from .feedback import FeedbackBuffer
from .feedback import feedback_of
from .marks import marks_of
from .mir.backend import preload as preload_backend
from .mir.textstage import WorkerTextStage
from .mir.textstage import set_text_stage
from .targets import get_native_target
from .utils.stdlib import dis


V = ta.TypeVar('V')


##


# native-call count after the initial (feedback) compile at which a hot function re-queues for a specialized recompile.
_TIER_UP_THRESHOLD = 8

# the same for code that recorded no type feedback (no instrumented site): the optimizing tier still improves it -
# cached global loads (docs/42), inline refcount fast paths - but generically, so it waits for clearer evidence of heat
# before spending a compile on it (~0.25 s of the JIT thread)
_TIER_UP_THRESHOLD_NO_FEEDBACK = 64

# the bounded re-tier's longer fuse (docs/33): a first opto compile whose inline callee had not recorded feedback yet
# re-arms once at this count, so the caller recompiles (specializing the spliced body, possibly unlocking loop carry)
# after the callee has run hot. One retry only - the re-tier compile never re-arms - so a forever-cold callee costs
# exactly one extra recompile.
_RETIER_THRESHOLD = 64

# ... and how many times an optimized compile may re-tier that way (docs/50): each time its plans were still held back
# - a callee without recorded feedback yet - it re-arms, up to this many. A callee not compiled at all is waited for by
# address instead (unresolved_callees), so this covers only the window between a callee's compile and its feedback.
_MAX_RETIERS = 3

# ... and only when the compile itself was cheaper than this (docs/53): a 600-bytecode function takes the JIT thread
# seconds per compile, and three re-tiers plus a recompile per callee landing were 15 s of it for one function - more
# than any spliced body in it can return. Past this cost a compile keeps what it got: no re-arm, no wait on a callee.
_RETIER_MAX_COMPILE_S = 1.0

# ... except once, late (docs/56). The functions past that cost are the program's largest and most central - its
# dispatch loops, its parser - compiled early, while most of what they call was not compiled yet: every such call
# stayed the general call for good. Each gets one more optimizing compile when the queue has stood empty this long,
# with everything it calls known by then; the recompile, as costly as the first, never re-arms.
_LATE_QUIET_S = 2.0

# A compile thread with nothing to do polls for work this often - and, once it has found none this many times in a
# row (about a second), this often: a request then waits up to that long for a thread to notice it, against compiles
# of tenths of seconds.
# (the compile threads' clock and sleep, as they were when this was imported: a program that replaces `time.sleep`
# - tests do - is not thereby in the compile loop, which would spin, or call the replacement from a thread it never
# expected. paal.isolation is the same thought, for the builtins.)
_monotonic = time.monotonic
_sleep = time.sleep

_IDLE_POLL_S = 0.01
_IDLE_SETTLED_AFTER = 100
_IDLE_SETTLED_POLL_S = 0.05

# A deopt storm (docs/50): this many deopts of one optimized compile (the extension counts them and asks for a
# recompile every 64) drops the speculation that can cause one - bodies with cold paths - from that code, once.
_DEOPT_STORM = 64
# A storm names its sites (docs/53): an instruction that took a quarter of the storm's deopts is despecialized in the
# recompile. Storms past this many are from something a recompile cannot fix; the code stays as it is.
_MAX_STORMS = 4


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
    # ones, and its callers' (inline.function_dicts). With no frame behind the request, the pair last noted. None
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


def _globals_of(
        code: types.CodeType,
        dicts: tuple[dict, dict] | None,
) -> tuple[dict[int, str] | None, tuple[int, int] | None]:
    # {LOAD_GLOBAL offset -> 'module' | 'builtin'}: where each name is, in the globals and builtins of the functions
    # running this code (docs/54) - the form CPython's specializer picks per site. Only when there is one pair of dicts
    # to speak of (_dicts_of); the generated code still guards the dicts' versions, and a name that moves deopts. And
    # that pair itself, by address (docs/55): the optimizing tier compiles for it - an entry check - and reads its
    # global cells by their watched word.
    if dicts is None:
        return None, None
    g, b = dicts
    forms: dict[int, str] = {}
    for ins in dis.get_instructions(code):
        if ins.opname == 'LOAD_GLOBAL' and isinstance(ins.argval, str):
            if ins.argval in g:
                forms[ins.offset] = 'module'
            elif ins.argval in b:
                forms[ins.offset] = 'builtin'
    return forms or None, (id(g), id(b))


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


class JitRuntime:
    def __init__(
            self,
            *,
            compiler: BaselineCompiler | None = None,
            opto: OptoCompiler | None = None,
    ) -> None:
        super().__init__()

        self._compiler = compiler if compiler is not None else BaselineCompiler()

        # the optimizing tier: a hot, feedback-compiled function tiers up by recompiling here (register decoupling +
        # feedback specialization), sharing the baseline's front-end + back-end.
        self._opto = opto if opto is not None else OptoCompiler()

        # when on, a baseline feedback compile arms tier-up (recompile via the opto tier once hot).
        self._specialize = False

        # another engine (paal.engines), when one is installed: every compile request goes to it instead of the two
        # compilers above
        self._engine: Engine | None = None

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
        now = _monotonic()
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
                    if first and hookless.swap_due(swapped_at, now := _monotonic()):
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
                    _sleep(_IDLE_POLL_S if idle < _IDLE_SETTLED_AFTER else _IDLE_SETTLED_POLL_S)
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
        # Swap in a baseline compiler with the given modes. All default off - the baseline is a dumb 1:1 executor unless
        # asked otherwise. specialize implies feedback (it records the types the fast paths then specialize on) plus
        # tier-up. Set before the code is (re)compiled. `engine`: another engine altogether (paal.engines) - the modes
        # then mean nothing.
        with self._lock:
            self._specialize = specialize
            self._compiler = BaselineCompiler(feedback=feedback or specialize, registers=registers)
            self._engine = engine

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
        # A re-queued code that already has recorded feedback is a tier-up: recompile with int fast paths driven by that
        # feedback, then re-attach (replacing the baseline code). Otherwise it is a fresh compile. `dicts`: the globals
        # and builtins its functions run in (_dicts_of), when there is one pair to name.
        if (engine := self._engine) is not None:
            engine.compile_one(self, code, dicts)  # (another engine's request: none of what follows is its)
            return
        self.compile_builtin(code, dicts)

    @staticmethod
    def globals_of(
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
    ) -> tuple[dict[int, str] | None, tuple[int, int] | None]:
        """What the optimizing tier's planner is told of the code's globals: each read's form, and the dicts."""

        return _globals_of(code, dicts)

    def compile_builtin(self, code: types.CodeType, dicts: tuple[dict, dict] | None = None) -> None:
        """
        Serve a compile request as the built-in engine does. For the runtime with no engine installed, this is every
        request; an engine hosted on the built-in tiers (paal.hir) calls it for the requests it does not take.
        """

        # What this compile is made from: the metadata of the code attached as it begins - read once, and held to see
        # at landing whether it is still what is attached (below).
        began_from = self._compiled_metadata.get(code)
        prev_feedback = feedback_of(began_from) if self._specialize else None

        if prev_feedback is not None:
            # tier up to the optimizing tier; _lookup_feedback lets it specialize inlined callee bodies from the
            # callees' own recorded feedback.
            prev_md = began_from or {}
            code_state = _rt.get_code_state(code)
            deopts_now = code_state['deopts']
            storm = (
                prev_md.get('kind') == 'optimized' and
                deopts_now - prev_md.get('deopts_at_compile', 0) >= _DEOPT_STORM)
            allow_cold = prev_md.get('cold_paths', True)
            despecialize = frozenset(prev_md.get('despecialized', ()))
            if storm:
                # The sites that stormed (docs/53): the extension counts each native run's deopt at the instruction the
                # interpreter resumed at. A hot-path guard - two big ints subtracted at a site specialized on compact
                # ints, a dead weakref sending an inlined getter down its cold tail, every call - is nothing cold-path
                # pruning fixes: the recompile drops that instruction's specialization or plan instead. A storm with no
                # new site to drop (or past _MAX_STORMS) is from something a recompile cannot fix.
                prev_sites = prev_md.get('deopt_sites_at_compile', {})
                stormed = frozenset(
                    off for off, n in code_state['deopt_sites'].items()
                    if n - prev_sites.get(off, 0) >= _DEOPT_STORM // 4)
                storms = prev_md.get('storms', 0)
                if storms >= _MAX_STORMS:
                    return
                # What the recompile gives up (docs/62). The sites that stormed lose their plan - an inlined body sent
                # down a cold path at that call site, and only there: the function's other splices keep their cold
                # paths, which are good bets where they are. A storm that names no new site - or the last recompile
                # a storm gets - gives up every cold path, as every storm did before (docs/50); and with those gone
                # already there is nothing more a recompile can do.
                if not (stormed - despecialize) or storms >= _MAX_STORMS - 1:
                    if not allow_cold and storms:
                        return
                    allow_cold = False
                despecialize |= stormed
            started = _monotonic()
            # (each LOAD_GLOBAL's form, docs/54; the dicts, docs/55)
            global_forms, global_dicts = _globals_of(code, dicts)
            compiled = self._opto.compile(
                code,
                feedback=prev_feedback,
                callee_feedback=self._lookup_feedback,
                resolve_code=self._resolve_code,
                allow_cold=allow_cold,
                despecialize=despecialize or None,
                global_forms=global_forms,
                global_dicts=global_dicts,
            )
            compile_seconds = _monotonic() - started

            if isinstance(compiled, CompileFailure):
                # keep the working baseline code - a tier-up failure is not fatal - but keep the diagnostic retrievable
                # (get_compile_failure), as for any other compile failure
                with self._lock:
                    self._failures[code] = compiled
                return
            # One compile of a code lands per code it was made from (docs/70). With several compile threads two
            # requests for one code are served at once - a storm asks again every 64 deopts, and the code it is about
            # goes on deopting all through the first one's compile - and they landed in whatever order they finished.
            # The later could be the staler: made before the earlier one's code had run, knowing nothing of the site
            # that code then stormed at, it put the inlined body back at that site and took the function's last storm
            # doing it - after which the function deopted on every call for good (sql_render's BinaryBuilder.binary:
            # 190,000 deopts at one site, `storms` at its limit, the site not among `despecialized`). So a compile
            # lands only if what it began from is still what is attached; the landings themselves - metadata, code,
            # the counts the new code's deopts are measured from - are one at a time, in one order.
            with self._landing:
                with self._lock:
                    prev = self._compiled_metadata.get(code)
                    stale = prev is not began_from
                    if not stale:
                        prev = prev or {}
                        prev_kind = prev.get('kind')
                        # (A recompile because a callee it was waiting for has compiled - fewer unresolved than
                        # before - is not one of the bounded re-tiers, docs/71: those are for the window after
                        # that, until the callee has recorded. Counted, three callees landing one after another
                        # used the whole allowance up, and the last of them was never waited for: its body's
                        # splice stayed "pending" for good.)
                        woken = set(compiled.metadata.get('unresolved_callees') or ()) < set(
                            prev.get('unresolved_callees') or ())
                        retiers = prev.get('retiers', 0) + (1 if prev_kind == 'optimized' and not woken else 0)
                        ta.cast(dict, compiled.metadata)['retiers'] = retiers  # (build_compiled's dict)
                        ta.cast(dict, compiled.metadata)['deopts_at_compile'] = deopts_now
                        ta.cast(dict, compiled.metadata)['deopt_sites_at_compile'] = dict(code_state['deopt_sites'])
                        ta.cast(dict, compiled.metadata)['storms'] = prev.get('storms', 0) + (1 if storm else 0)
                        if despecialize:
                            ta.cast(dict, compiled.metadata)['despecialized'] = tuple(sorted(despecialize))
                        ta.cast(dict, compiled.metadata)['compile_seconds'] = round(compile_seconds, 3)
                        self._compiled_metadata[code] = compiled.metadata
                if stale:
                    # Another compile of this code landed meanwhile: this one is dropped, uncounted. What asked for
                    # it is asked again of the code as it now is - unless that was a storm, which asks for itself
                    # (every 64 deopts) if the code that landed still has one.
                    with self._lock:
                        self._stale += 1
                    if not storm:
                        _rt.request_tier_up(code)
                    return

                # Bounded re-tier (docs/33, 50): an opto compile whose plans were held back re-arms with a longer fuse,
                # up to _MAX_RETIERS times, so the caller recompiles after its callees have run hot; a callee not
                # compiled yet re-queues it when that callee compiles (below). Neither for a compile that cost more
                # than _RETIER_MAX_COMPILE_S (docs/53).
                cheap = compile_seconds <= _RETIER_MAX_COMPILE_S
                retier = _RETIER_THRESHOLD if (
                    cheap and compiled.metadata.get('inline_pending') and retiers < _MAX_RETIERS
                ) else 0
                _rt.attach_code(code, compiled.mem, 0, compiled.metadata, retier, _runs_under_monitoring(code))
                with self._lock:
                    self._optimized += 1
                # What the new code's deopts are counted from is read now that it is the code that runs - not when its
                # compile began (docs/62). The code it replaced ran on through the compile, a stormed site deopting on
                # every call - tens of thousands a second in a hot function, sixty-four in no time at all - and counted
                # from before the compile those were the new code's storm the moment it landed: one that names no new
                # site, which gives up every cold path of the function.
                landed = _rt.get_code_state(code)
                with self._lock:
                    ta.cast(dict, compiled.metadata)['deopts_at_compile'] = landed['deopts']
                    ta.cast(dict, compiled.metadata)['deopt_sites_at_compile'] = dict(landed['deopt_sites'])
            if cheap:
                with self._lock:
                    for addr in compiled.metadata.get('unresolved_callees', ()):
                        self._waiting.setdefault(addr, []).append(weakref.ref(code))
            elif retiers == 0 and not storm and (
                    compiled.metadata.get('inline_pending') or compiled.metadata.get('unresolved_callees')):
                with self._lock:  # one late recompile, when the queue has gone quiet (docs/56)
                    self._late.append(weakref.ref(code))
                    ta.cast(dict, compiled.metadata)['late_retier'] = True
            self._wake_waiters(code)
            return

        compiled = self._compiler.compile(code)
        if isinstance(compiled, CompileFailure):
            with self._lock:
                self._failures[code] = compiled
                self._compiled_metadata.pop(code)
            _rt.mark_failed(code, compiled.reason)
            return

        with self._lock:
            self._failures.pop(code)
            self._compiled_metadata[code] = compiled.metadata

        # arm tier-up when specializing: sooner when there is type feedback to specialize on.
        fb = feedback_of(compiled.metadata)
        tier_up = 0
        if self._specialize and fb is not None:
            tier_up = _TIER_UP_THRESHOLD if fb.sites else _TIER_UP_THRESHOLD_NO_FEEDBACK
        _rt.attach_code(code, compiled.mem, 0, compiled.metadata, tier_up, _runs_under_monitoring(code))
        self._wake_waiters(code)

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

    def lookup_feedback(self, code: types.CodeType) -> FeedbackBuffer | None:
        """Another code object's recorded type feedback, for an engine splicing its body into a caller."""

        return self._lookup_feedback(code)

    def _lookup_feedback(self, code: types.CodeType) -> FeedbackBuffer | None:
        # Another code object's recorded type feedback (for specializing its body when inlined into a caller). The opto
        # tier carries the buffer forward in its metadata, so this resolves whether the code is at baseline or already
        # optimized. Racy-by-design: the code may still be running and advancing its buffer; the reads are single
        # aligned words of a monotonic state machine, the same benign race as the tier-up readout.
        with self._lock:
            return feedback_of(self._compiled_metadata.get(code))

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

            preload_backend(get_native_target().arch)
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
