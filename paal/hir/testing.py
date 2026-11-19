# ruff: noqa: S101
"""
Helpers for this engine's tests: hold a function to what the interpreter does with it - compiled, and then again with
each instruction that can leave to the interpreter made to (docs/74).
"""
import contextlib
import gc
import sys
import types
import typing as ta

from .. import _rt
from .. import get_compiled_metadata
from ..engines import get_engine
from ..runtime import _RUNTIME
from ..runtime import shutdown_runtime
from ..testing import jit_session
from ..testing import wait_jit_idle
from .ir.printing import format_graph
from .lifting.tracking import SplicedSites
from .profiles.sites import FeedbackProfile
from .profiles.sites import Profile
from .runtime.compiling import KIND
from .runtime.compiling import Forcing
from .runtime.compiling import build_graph
from .runtime.compiling import compile_code


##


Args: ta.TypeAlias = ta.Sequence[ta.Any] | ta.Callable[[], ta.Sequence[ta.Any]]


class Outcome(ta.NamedTuple):
    value: ta.Any
    raised: str | None  # the exception's type and text, when it raised


def _args(args: Args) -> ta.Sequence[ta.Any]:
    return args() if callable(args) else args


def outcome(fn: ta.Callable[..., ta.Any], args: Args) -> Outcome:
    try:
        return Outcome(fn(*_args(args)), None)
    except Exception as e:  # noqa: BLE001
        return Outcome(None, f'{type(e).__name__}: {e}')


def _alike(a: ta.Any, b: ta.Any) -> bool:
    return type(a) is type(b) and (a == b or repr(a) == repr(b))


def same(got: ta.Sequence[Outcome], want: ta.Sequence[Outcome]) -> bool:
    return len(got) == len(want) and all(g.raised == w.raised and _alike(g.value, w.value) for g, w in zip(got, want))


@contextlib.contextmanager
def hir_session(*, threshold: int = 2, **kwargs: ta.Any) -> ta.Iterator[None]:
    with jit_session(threshold=threshold, engine=KIND, **kwargs):
        yield


def drive(
        fn: ta.Callable[..., ta.Any],
        argsets: ta.Sequence[Args],
        *,
        rounds: int = 400,
        until: ta.Callable[..., ta.Any] | None = None,
) -> ta.Mapping[str, ta.Any]:
    """
    Call `fn` over `argsets` (in an hir session) until this engine's code for it - or for `until`, a function it
    runs - is attached; that code's metadata.
    """

    md: ta.Mapping[str, ta.Any] | None = None
    for _ in range(rounds):
        for args in argsets:
            with contextlib.suppress(Exception):
                fn(*_args(args))
        md = get_compiled_metadata(until if until is not None else fn)
        if md is not None and md.get('kind') == KIND:
            return md
        if md is not None and md.get('kind') == 'optimized':
            break
        wait_jit_idle(timeout=5.0)
    raise AssertionError(f'{getattr(fn, "__name__", fn)} was not compiled by the {KIND} engine: {md}')


# Calls of each argument set over which reference counts are held to the interpreter's (0: they are not). A test
# run's `--hir-refs N` sets it: one call's outcome does not show a reference given up twice, or never, on a path -
# the object is usually still there - and that is exactly what a path taken once in a thousand runs can get wrong
# (docs/74, "One crash").
REFS_CALLS = 0


def ref_drift(fn: ta.Callable[..., ta.Any], args: Args, calls: int) -> list[int]:
    """How far each argument's reference count moves over `calls` calls of `fn` with the same arguments."""

    made = list(_args(args))

    def counts() -> list[int]:
        gc.collect()  # (an exception's traceback holds the frames that held the arguments)
        return [sys.getrefcount(o) for o in made]

    outcome(fn, made)  # (what a first call caches is not drift)
    before = counts()
    for _ in range(calls):
        outcome(fn, made)
    return [a - b for a, b in zip(counts(), before)]


def _hold_refs(
        fn: ta.Callable[..., ta.Any],
        argsets: ta.Sequence[Args],
        want: ta.Sequence[ta.Sequence[int]] | None,
        how: str,
) -> None:
    if want is None:
        return
    slack = max(2, REFS_CALLS // 2)  # (caches take and drop a reference or two; a path that leaks moves it by `calls`)
    for args, interpreted in zip(argsets, want):
        compiles = _RUNTIME.compiles
        got = ref_drift(fn, args, REFS_CALLS)
        landed = 0
        if not all(abs(g - w) < slack for g, w in zip(got, interpreted)):
            # A compile that landed among those calls (a loaded machine, an emulated one) is not drift: the new
            # code keeps what it was specialized on - an argument that is the call's one callee, three or five
            # times over - and takes it once, where a path that leaks takes it at every call. docs/81 section 13:
            # with a test's workers starved onto one CPU every nonzero drift was in a window with a compile in it,
            # and none without. Measured again, once, with the compiler idle; with no compile in between there
            # is nothing to measure again.
            wait_jit_idle()
            landed = _RUNTIME.compiles - compiles
            if landed:
                got = ref_drift(fn, args, REFS_CALLS)
        assert all(abs(g - w) < slack for g, w in zip(got, interpreted)), (
            f'{fn.__name__}: reference counts over {REFS_CALLS} calls, {how}: {got}; the interpreter: {interpreted}'
            + (f' ({landed} compiles landed in a first measurement; this is the second)' if landed else ''))


def _spliced_of(md: ta.Mapping[str, ta.Any]) -> SplicedSites:
    """What the engine said of the spliced sites when it made the code whose metadata this is (docs/81)."""

    counts = md.get('site_counts')
    return SplicedSites(counts.sites if counts is not None else (), frozenset(md.get('quiet_sites', ())))


def graph_of(fn: ta.Callable[..., ta.Any]) -> str:
    """
    The graph `fn`'s attached code was made from, printed. Built with the JIT off on this thread: in a session with
    a low threshold the lifter's own functions would otherwise get hot, and the compile thread would spend the test
    compiling the compiler.
    """

    md = get_compiled_metadata(fn)
    assert md is not None and md.get('kind') == KIND, md
    callees = md.get('callee_feedback', {})
    _rt.set_thread_disabled(True)
    try:
        return format_graph(build_graph(
            fn.__code__,
            FeedbackProfile(md['feedback']),
            profiles=lambda c: FeedbackProfile(callees[c]) if c in callees else None,
            observed=bool(md.get('observed')),
            despecialize=frozenset(md.get('despecialized', ())),
            spliced=_spliced_of(md),
            dicts=(fn.__globals__, fn.__builtins__),  # type: ignore[attr-defined]
            site_plans=md.get('site_plans'),
        ))
    finally:
        _rt.set_thread_disabled(False)


def check(
        fn: ta.Callable[..., ta.Any],
        typical: ta.Sequence[Args],
        others: ta.Sequence[Args] = (),
        *,
        leaves: bool = True,
        repeat: int = 3,
        hookless: bool = False,
        subject: ta.Callable[..., ta.Any] | None = None,
) -> ta.Mapping[str, ta.Any]:
    """
    `fn` does what the interpreter does. `typical`: the arguments it is profiled and compiled with; `others`: more to
    hold it to - the ones that make its guards fail. Then, `leaves`: once for each of its instructions that can leave
    to the interpreter, the function compiled so that that one always does, and held to the same; and once for each
    with a path of its own for what may run Python, compiled so that it always takes that path. Returns the metadata
    of the ordinary compile.

    Arguments may be callables that make them: for a function that changes what it is given. `hookless`: in a
    session with no eval-frame hook (paal.hookless). `subject`: the function whose compile this is about, where
    that is not `fn` but something `fn` runs - a generator, a coroutine: `fn` is what is called and compared.
    """

    target = subject if subject is not None else fn
    argsets = [*typical, *others]
    want = [outcome(fn, a) for a in argsets]
    want_refs = [ref_drift(fn, a, REFS_CALLS) for a in argsets] if REFS_CALLS else None
    with hir_session(hookless=hookless):
        md = drive(fn, typical, until=target)
        for _ in range(repeat):
            got = [outcome(fn, a) for a in argsets]
            assert same(got, want), f'{fn.__name__}: compiled\n  got  {got}\n  want {want}'
        _hold_refs(fn, argsets, want_refs, 'compiled')
        assert wait_jit_idle()
        md = get_compiled_metadata(target) or md
        if leaves and md.get('kind') == KIND:
            shutdown_runtime()  # (nothing recompiles the function behind this)
            feedback = md['feedback']
            code = target.__code__
            callees = md.get('callee_feedback', {})
            dicts = (target.__globals__, target.__builtins__)  # type: ignore[attr-defined]

            # (one picture for every compile below: a callee's first tier goes on recording whenever the interpreter
            # calls it - which a forced way out makes it do - and a body finished by the interpreter records nothing)
            pictures: dict[types.CodeType, Profile] = {}

            def profiles(callee: types.CodeType) -> Profile | None:
                if callee not in callees:
                    return None
                if callee not in pictures:
                    pictures[callee] = FeedbackProfile(callees[callee])
                return pictures[callee]

            # (counted on a compile made now: the profile may have moved since the one the session attached - a
            # code object shared with another test's session)
            # (calls of known functions as the session made them: through direct entries or not - docs/80)
            direct = bool(getattr(get_engine(KIND), 'direct_entries', False))
            plain = compile_code(
                code,
                FeedbackProfile(feedback),
                metadata={'feedback': feedback, 'callee_feedback': callees},
                profiles=profiles,
                dicts=dicts,
                direct_entries=direct,
                site_plans=md.get('site_plans'),
                observed=bool(md.get('observed')),
                despecialize=frozenset(md.get('despecialized', ())),
                spliced=_spliced_of(md),
            ).metadata
            forcings = [Forcing(leave=site) for site in range(plain['leaves'])]
            forcings += [Forcing(side=site) for site in range(plain['sides'])]
            for force in forcings:
                forced = compile_code(
                    code,
                    FeedbackProfile(feedback),
                    metadata={'feedback': feedback, 'callee_feedback': callees},
                    profiles=profiles,
                    dicts=dicts,
                    site_plans=md.get('site_plans'),
                    observed=bool(md.get('observed')),
                    despecialize=frozenset(md.get('despecialized', ())),
                    spliced=_spliced_of(md),
                    force=force,
                    direct_entries=direct,
                )
                assert forced.metadata['leaves'] == plain['leaves'], (forced.metadata['leaves'], plain['leaves'])
                _rt.attach_code(code, forced.mem, 0, forced.metadata, 0, False)
                got = [outcome(fn, a) for a in argsets]
                assert same(got, want), f'{fn.__name__}: with {force}\n  got  {got}\n  want {want}'
                _hold_refs(fn, argsets, want_refs, f'with {force}')
            # ... and compiled the other way a function is (the lifter's `observed`): asking nothing of the frame
            # after a call, reading it again
            observed = compile_code(
                code,
                FeedbackProfile(feedback),
                metadata={'feedback': feedback, 'callee_feedback': callees},
                profiles=profiles,
                dicts=dicts,
                site_plans=md.get('site_plans'),
                observed=True,
                despecialize=frozenset(md.get('despecialized', ())),
                spliced=_spliced_of(md),
                direct_entries=direct,
            )
            _rt.attach_code(code, observed.mem, 0, observed.metadata, 0, False)
            for _ in range(2):
                got = [outcome(fn, a) for a in argsets]
                assert same(got, want), f'{fn.__name__}: observed\n  got  {got}\n  want {want}'
            _hold_refs(fn, argsets, want_refs, 'observed')
            # What is left attached is an ordinary compile again, and the runtime's record of it says so - with the
            # leaves all of the above made counted as before it: a later session in this process, compiling a
            # function that shares the code object, is not to take them for the function's own.
            last = compile_code(
                code,
                FeedbackProfile(feedback),
                metadata={
                    'feedback': feedback,
                    'callee_feedback': callees,
                    'retiers': md.get('retiers', 0),
                    'deopts_at_compile': _rt.get_code_state(code)['deopts'],
                },
                profiles=profiles,
                dicts=dicts,
                site_plans=md.get('site_plans'),
                observed=bool(md.get('observed')),
                despecialize=frozenset(md.get('despecialized', ())),
                spliced=_spliced_of(md),
            )
            _RUNTIME.engine_compiled(code, last.metadata)
            _rt.attach_code(code, last.mem, 0, last.metadata, 0, False)
    return md
