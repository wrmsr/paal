# ruff: noqa: SLF001
"""
The built-in engine, as the runtime sees it (paal.engines): the baseline tier, and the optimizing tier that
recompiles what the baseline profiled.

Until docs/84 this was the runtime's own code - what it did with a request when no engine was installed - and the
runtime imported these tiers whichever engine a session ran. It is an engine like the others now, loaded when a
session asks for it. Moved as it was: it still reaches into the runtime for what was its own state then (the
metadata, the landing lock, the waiters, the late recompiles); an engine written today uses what the runtime
offers engines (paal.hir.runtime.engine).
"""
import dis
import time
import types
import typing as ta
import weakref

from .. import _rt
from ..compiler import CompileFailure
from ..feedback import FeedbackBuffer
from ..feedback import feedback_of
from .opto import OptoCompiler
from .tier import BaselineCompiler


if ta.TYPE_CHECKING:
    from ..runtime import JitRuntime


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

# A deopt storm (docs/50): this many deopts of one optimized compile (the extension counts them and asks for a
# recompile every 64) drops the speculation that can cause one - bodies with cold paths - from that code, once.
_DEOPT_STORM = 64
# A storm names its sites (docs/53): an instruction that took a quarter of the storm's deopts is despecialized in the
# recompile. Storms past this many are from something a recompile cannot fix; the code stays as it is.
_MAX_STORMS = 4


##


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


def _lookup_feedback(runtime: JitRuntime, code: types.CodeType) -> FeedbackBuffer | None:
    # Another code object's recorded type feedback (for specializing its body when inlined into a caller). The opto
    # tier carries the buffer forward in its metadata, so this resolves whether the code is at baseline or already
    # optimized. Racy-by-design: the code may still be running and advancing its buffer; the reads are single
    # aligned words of a monotonic state machine, the same benign race as the tier-up readout.
    with runtime._lock:
        return feedback_of(runtime._compiled_metadata.get(code))


class BuiltinEngine:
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

    @property
    def name(self) -> str:
        return 'builtin'

    def configure(self, *, feedback: bool = False, registers: bool = False, specialize: bool = False) -> None:
        # Swap in a baseline compiler with the given modes. All default off - the baseline is a dumb 1:1 executor unless
        # asked otherwise. specialize implies feedback (it records the types the fast paths then specialize on) plus
        # tier-up. Set before the code is (re)compiled.
        self._specialize = specialize
        self._compiler = BaselineCompiler(feedback=feedback or specialize, registers=registers)

    def compile_one(
            self,
            runtime: JitRuntime,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None = None,
    ) -> None:
        """
        Serve one compile request: a first compile by the baseline tier, or - a code whose baseline compile recorded
        feedback, asked about again - the optimizing tier's, from that feedback.
        """

        # What this compile is made from: the metadata of the code attached as it begins - read once, and held to see
        # at landing whether it is still what is attached (below).
        began_from = runtime._compiled_metadata.get(code)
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
            started = time.monotonic()
            # (each LOAD_GLOBAL's form, docs/54; the dicts, docs/55)
            global_forms, global_dicts = _globals_of(code, dicts)
            compiled = self._opto.compile(
                code,
                feedback=prev_feedback,
                callee_feedback=lambda callee: _lookup_feedback(runtime, callee),
                resolve_code=runtime.resolve_code,
                allow_cold=allow_cold,
                despecialize=despecialize or None,
                global_forms=global_forms,
                global_dicts=global_dicts,
            )
            compile_seconds = time.monotonic() - started

            if isinstance(compiled, CompileFailure):
                # keep the working baseline code - a tier-up failure is not fatal - but keep the diagnostic retrievable
                # (get_compile_failure), as for any other compile failure
                with runtime._lock:
                    runtime._failures[code] = compiled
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
            with runtime._landing:
                with runtime._lock:
                    prev = runtime._compiled_metadata.get(code)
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
                        runtime._compiled_metadata[code] = compiled.metadata
                if stale:
                    # Another compile of this code landed meanwhile: this one is dropped, uncounted. What asked for
                    # it is asked again of the code as it now is - unless that was a storm, which asks for itself
                    # (every 64 deopts) if the code that landed still has one.
                    with runtime._lock:
                        runtime._stale += 1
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
                _rt.attach_code(code, compiled.mem, 0, compiled.metadata, retier, runtime.runs_under_monitoring(code))
                with runtime._lock:
                    runtime._optimized += 1
                # What the new code's deopts are counted from is read now that it is the code that runs - not when its
                # compile began (docs/62). The code it replaced ran on through the compile, a stormed site deopting on
                # every call - tens of thousands a second in a hot function, sixty-four in no time at all - and counted
                # from before the compile those were the new code's storm the moment it landed: one that names no new
                # site, which gives up every cold path of the function.
                landed = _rt.get_code_state(code)
                with runtime._lock:
                    ta.cast(dict, compiled.metadata)['deopts_at_compile'] = landed['deopts']
                    ta.cast(dict, compiled.metadata)['deopt_sites_at_compile'] = dict(landed['deopt_sites'])
            if cheap:
                with runtime._lock:
                    for addr in compiled.metadata.get('unresolved_callees', ()):
                        runtime._waiting.setdefault(addr, []).append(weakref.ref(code))
            elif retiers == 0 and not storm and (
                    compiled.metadata.get('inline_pending') or compiled.metadata.get('unresolved_callees')):
                with runtime._lock:  # one late recompile, when the queue has gone quiet (docs/56)
                    runtime._late.append(weakref.ref(code))
                    ta.cast(dict, compiled.metadata)['late_retier'] = True
            runtime._wake_waiters(code)
            return

        compiled = self._compiler.compile(code)
        if isinstance(compiled, CompileFailure):
            with runtime._lock:
                runtime._failures[code] = compiled
                runtime._compiled_metadata.pop(code)
            _rt.mark_failed(code, compiled.reason)
            return

        with runtime._lock:
            runtime._failures.pop(code)
            runtime._compiled_metadata[code] = compiled.metadata

        # arm tier-up when specializing: sooner when there is type feedback to specialize on.
        fb = feedback_of(compiled.metadata)
        tier_up = 0
        if self._specialize and fb is not None:
            tier_up = _TIER_UP_THRESHOLD if fb.sites else _TIER_UP_THRESHOLD_NO_FEEDBACK
        _rt.attach_code(code, compiled.mem, 0, compiled.metadata, tier_up, runtime.runs_under_monitoring(code))
        runtime._wake_waiters(code)
