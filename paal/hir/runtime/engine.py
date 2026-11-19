"""
The hir engine, as the runtime sees it (paal.engines).

For now it is hosted on the built-in engine's runtime (docs/74): the eval-frame hook, the queue, and the first tier,
whose recorded feedback is the profile a function is lifted with. A request for a function the first tier has run
hot is this engine's to serve; anything it does not take - a first compile, a function it does not lift yet - is
the built-in engine's, exactly as if this one were not installed. And a function whose code from here keeps leaving
for the interpreter (the runtime asks again every so many times) is handed to the built-in optimizing tier too.
"""
import time
import traceback
import types
import typing as ta

from ... import _rt
from ...feedback import FeedbackBuffer
from ...feedback import feedback_of
from ...runtime import JitRuntime
from ..lifting.errors import HirUnsupportedError
from ..profiles.sites import FeedbackProfile
from ..profiles.sites import Profile
from .compiling import KIND
from .compiling import compile_code
from .compiling import plan_sites


##


# Times a compile's code has left for the interpreter before something is done about it (the runtime asks again
# every so many). What is done is said by where it left (the runtime counts leaves by the instruction the
# interpreter went on from): an instruction that took a quarter of them is lifted as itself in the next compile -
# its typed form, or the plan under it, is what kept failing - and a guard on the frame after Python ran is
# answered with `observed`. A storm that names nothing new, or the last of MAX_STORMS, gives the function to the
# built-in optimizing tier.
STORM = 64
MAX_STORMS = 4

# the instructions of one function lifted as themselves because a compile said their typed form cannot be made
# (HirUnsupportedError.site), at most: past that the function is the built-in tier's
MAX_SITES_GIVEN_UP = 16

# a compile held back for want of a callee's profile is made again after this many more calls, at most this often
RETIER_AFTER = 64
MAX_RETIERS = 3

MAX_ERRORS_KEPT = 16


class HirError(ta.NamedTuple):
    """A compile of this engine's that raised what it should not have."""

    qualname: str
    traceback: str


class HirEngine:
    # the built-in engine's tiers run under this one: its first tier records what this compiles from
    hosted = True

    def __init__(self) -> None:
        super().__init__()

        # Compiled functions get direct entries, and calls of known functions use them (docs/80): said at install,
        # for the session (paal.install(direct_entries=True)) - a switch while it soaks.
        self.direct_entries = False
        self.compiled = 0  # (observability: tests, benches)
        self.refused: dict[str, int] = {}  # reason -> how many functions
        self.errors: list[HirError] = []  # the last compiles that failed as none should

    @property
    def name(self) -> str:
        return KIND

    def compile_one(
            self,
            runtime: JitRuntime,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
    ) -> None:
        prev = runtime.get_compiled_metadata(code)
        feedback = feedback_of(prev) if prev is not None else None
        if prev is None or feedback is None:
            runtime.compile_builtin(code, dicts)
            return
        retiers = 0
        observed = False
        despecialize: frozenset[int] = frozenset()
        storms = 0
        if prev.get('kind') == KIND:
            state = _rt.get_code_state(code)
            observed = bool(prev.get('observed'))
            despecialize = frozenset(prev.get('despecialized', ()))
            storms = prev.get('storms', 0)
            if state['deopts'] - prev.get('deopts_at_compile', 0) >= STORM:
                # Its code keeps leaving: from where?
                before = prev.get('deopt_sites_at_compile', {})
                stormed = frozenset(
                    off for off, n in state['deopt_sites'].items() if n - before.get(off, 0) >= STORM // 4)
                sites = (stormed & frozenset(prev.get('site_leaves', ()))) - despecialize
                frame = bool(stormed & frozenset(prev.get('frame_guards', ())))
                storms += 1
                if storms > MAX_STORMS or (not sites and observed):
                    runtime.compile_builtin(code, dicts)  # (its optimizing tier, from the same feedback)
                    return
                # An instruction named is lifted as itself from now on. And where the guard after a call is what
                # left - or nothing was named at all - the wager every call is followed by is taken back: that
                # nothing looked at the frame meanwhile (the lifter's `observed`). A frame an exception passes
                # through, or one something walks the stack past, loses it every time.
                despecialize |= sites
                if frame or not sites:
                    observed = True
                retiers = prev.get('retiers', 0)
            elif not prev.get('held_back') or prev.get('retiers', 0) >= MAX_RETIERS:
                runtime.engine_compiled_nothing()
                return
            else:
                retiers = prev.get('retiers', 0) + 1  # (compiled again: its callees may have profiles by now)
        elif prev.get('kind') != 'baseline':
            runtime.compile_builtin(code, dicts)
            return

        # (the types the running code noted since the compile thread last looked: a site whose type is not yet in
        # the registry reads as one never seen)
        _rt.settle_noted_types()

        # the profiles of the functions whose bodies the compile splices in (kept with it: what it was made from)
        callees: dict[types.CodeType, FeedbackBuffer] = {}

        def profiles(callee: types.CodeType) -> Profile | None:
            fb = runtime.lookup_feedback(callee)
            if fb is None:
                return None
            callees[callee] = fb
            return FeedbackProfile(fb)

        # (each global read's form and the dicts the code runs with, as the built-in tier's compile is told them)
        global_forms, global_dicts = runtime.globals_of(code, dicts)
        began = time.perf_counter()
        try:
            while True:
                try:
                    compiled = compile_code(
                        code,
                        FeedbackProfile(feedback),
                        metadata={
                            'feedback': feedback, 'callee_feedback': callees, 'retiers': retiers, 'storms': storms},
                        profiles=profiles,
                        observed=observed,
                        despecialize=despecialize,
                        direct_entries=self.direct_entries,
                        dicts=dicts,
                        site_plans=plan_sites(
                            code,
                            feedback,
                            callee_feedback=runtime.lookup_feedback,
                            resolve_code=runtime.resolve_code,
                            global_forms=global_forms,
                            global_dicts=global_dicts,
                            despecialize=despecialize,
                        ),
                    )
                    break
                except HirUnsupportedError as e:
                    # one instruction whose typed form cannot be made: compiled again with it lifted as itself
                    if e.site is None or e.site in despecialize or len(despecialize) >= MAX_SITES_GIVEN_UP:
                        raise
                    despecialize |= {e.site}
        except HirUnsupportedError as e:
            self.refused[e.reason] = self.refused.get(e.reason, 0) + 1
            runtime.compile_builtin(code, dicts)
            return
        except MemoryError:
            raise
        except Exception as e:  # noqa: BLE001
            # A compile that failed for no reason it should have - this engine's bug - is not the function's loss:
            # the built-in optimizing tier takes it, and the failure is kept to be looked at (`errors`, and under
            # `refused` by its type).
            reason = f'error: {type(e).__name__}'
            self.refused[reason] = self.refused.get(reason, 0) + 1
            self.errors.append(HirError(code.co_qualname, ''.join(traceback.format_exception(e))))
            del self.errors[:-MAX_ERRORS_KEPT]
            runtime.compile_builtin(code, dicts)
            return
        md = ta.cast('dict[str, ta.Any]', compiled.metadata)
        md['compile_seconds'] = time.perf_counter() - began
        landed = _rt.get_code_state(code)
        md['deopts_at_compile'] = landed['deopts']
        md['deopt_sites_at_compile'] = dict(landed['deopt_sites'])
        self.compiled += 1
        runtime.engine_compiled(code, md, optimizing=True)
        # a compile that left calls as calls for want of their callees' profiles asks to be made again, a few times
        again = RETIER_AFTER if md.get('held_back') and retiers < MAX_RETIERS else 0
        # The code's direct entry (lowering.entries), in the same allocation: given to the runtime once the code is
        # attached. Not for code whose calls are being counted toward another compile - a direct call is not
        # counted - nor for code made to run with its events watched.
        watched = runtime.runs_under_monitoring(code)
        _rt.attach_code(code, compiled.mem, 0, md, again, watched)
        direct_at = md.get('direct_at')
        if direct_at is not None and not again and not watched:
            _rt.set_direct_entry(code, compiled.mem.addr + direct_at)
