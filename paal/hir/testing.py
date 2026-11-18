# ruff: noqa: S101
"""
Helpers for this engine's tests: hold a function to what the interpreter does with it - compiled, and then again with
each instruction that can leave to the interpreter made to (docs/74).
"""
import contextlib
import types
import typing as ta

from .. import _rt
from .. import get_compiled_metadata
from ..runtime import shutdown_runtime
from ..testing import jit_session
from ..testing import wait_jit_idle
from .profiles.sites import FeedbackProfile
from .profiles.sites import Profile
from .runtime.compiling import KIND
from .runtime.compiling import Forcing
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
    with hir_session(hookless=hookless):
        md = drive(fn, typical, until=target)
        for _ in range(repeat):
            got = [outcome(fn, a) for a in argsets]
            assert same(got, want), f'{fn.__name__}: compiled\n  got  {got}\n  want {want}'
        assert wait_jit_idle()
        md = get_compiled_metadata(target) or md
        if leaves and md.get('kind') == KIND:
            shutdown_runtime()  # (nothing recompiles the function behind this)
            feedback = md['feedback']
            code = target.__code__
            callees = md.get('callee_feedback', {})

            def profiles(callee: types.CodeType) -> Profile | None:
                return FeedbackProfile(callees[callee]) if callee in callees else None

            # (counted on a compile made now: the profile may have moved since the one the session attached - a
            # code object shared with another test's session)
            plain = compile_code(
                code,
                FeedbackProfile(feedback),
                metadata={'feedback': feedback, 'callee_feedback': callees},
                profiles=profiles,
                observed=bool(md.get('observed')),
            ).metadata
            forcings = [Forcing(leave=site) for site in range(plain['leaves'])]
            forcings += [Forcing(side=site) for site in range(plain['sides'])]
            for force in forcings:
                forced = compile_code(
                    code,
                    FeedbackProfile(feedback),
                    metadata={'feedback': feedback, 'callee_feedback': callees},
                    profiles=profiles,
                    observed=bool(md.get('observed')),
                    force=force,
                )
                assert forced.metadata['leaves'] == plain['leaves'], (forced.metadata['leaves'], plain['leaves'])
                _rt.attach_code(code, forced.mem, 0, forced.metadata, 0, False)
                got = [outcome(fn, a) for a in argsets]
                assert same(got, want), f'{fn.__name__}: with {force}\n  got  {got}\n  want {want}'
            # ... and compiled the other way a function is (the lifter's `observed`): asking nothing of the frame
            # after a call, reading it again
            observed = compile_code(
                code,
                FeedbackProfile(feedback),
                metadata={'feedback': feedback, 'callee_feedback': callees},
                profiles=profiles,
                observed=True,
            )
            _rt.attach_code(code, observed.mem, 0, observed.metadata, 0, False)
            for _ in range(2):
                got = [outcome(fn, a) for a in argsets]
                assert same(got, want), f'{fn.__name__}: observed\n  got  {got}\n  want {want}'
    return md
