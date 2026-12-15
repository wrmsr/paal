# ruff: noqa: S101
"""
Helpers for the rote engine's tests: run a function in the interpreter until its bytecode is specialized, then under
the engine, and hold the two to the same outcomes.
"""
import contextlib
import typing as ta

from .. import get_code_state
from .. import get_compile_failure
from .. import get_compiled_metadata
from ..testing import jit_session
from ..testing import wait_compiled
from ..testing import wait_jit_idle
from .site import SiteStats


##


class Outcome(ta.NamedTuple):
    value: ta.Any
    raised: str | None  # the exception's type and text, when it raised


def outcome(fn: ta.Callable[..., ta.Any], args: ta.Sequence[ta.Any]) -> Outcome:
    try:
        return Outcome(fn(*args), None)
    except Exception as e:  # noqa: BLE001
        return Outcome(None, f'{type(e).__name__}: {e}')


def same(got: ta.Sequence[Outcome], want: ta.Sequence[Outcome]) -> bool:
    """Whether two runs did the same: equal values - or values that print alike (a NaN is not equal to itself)."""

    def alike(a: ta.Any, b: ta.Any) -> bool:
        return type(a) is type(b) and (a == b or repr(a) == repr(b))

    return (
        len(got) == len(want) and
        all(
            g.raised == w.raised and alike(g.value, w.value)
            for g, w in zip(got, want)
        )
    )


def warm(fn: ta.Callable[..., ta.Any], argsets: ta.Sequence[ta.Sequence[ta.Any]], *, rounds: int = 40) -> None:
    """Run `fn` in the interpreter over `argsets`, `rounds` times: its instructions specialize for what they see."""

    for _ in range(rounds):
        for args in argsets:
            with contextlib.suppress(Exception):
                fn(*args)


@contextlib.contextmanager
def rote_session(*, threshold: int = 1, **kwargs: ta.Any) -> ta.Iterator[None]:
    with jit_session(threshold=threshold, engine='rote', **kwargs):
        yield


def compiled(fn: ta.Callable[..., ta.Any], args: ta.Sequence[ta.Any] = ()) -> ta.Mapping[str, ta.Any]:
    """Call `fn` once (in a rote session), wait for its compile, and return its metadata."""

    with contextlib.suppress(Exception):
        fn(*args)
    # (a long wait costs nothing when the compile is quick, and on a machine with every core taken - several test
    # runs at once - a function waited more than a minute for its turn in the queue)
    state = wait_compiled(fn, timeout=300)
    assert state == 'READY', (state, get_compile_failure(fn))
    md = get_compiled_metadata(fn)
    assert md is not None and md['kind'] == 'rote', md
    return md


def forms_compiled(md: ta.Mapping[str, ta.Any]) -> set[str]:
    """Every specialized form some site of the compiled code has a fast path for."""

    sites: ta.Mapping[int, SiteStats] = md['sites']
    return {f for st in sites.values() for f in st.forms}


def check(
        fn: ta.Callable[..., ta.Any],
        argsets: ta.Sequence[ta.Sequence[ta.Any]],
        *,
        expect_forms: ta.Collection[str] = (),
        then: ta.Sequence[ta.Sequence[ta.Any]] = (),
        rounds: int = 40,
        repeat: int = 8,
) -> ta.Mapping[str, ta.Any]:
    """
    The engine against the interpreter on one function. Warm `fn` over `argsets` in the interpreter and note what each
    call does; compile it with the engine and run the same calls - `repeat` times over, then the calls of `then` (what
    the fast paths were not specialized for: their guards must send those to the generic path), then the first again.
    Every outcome must be the interpreter's. `expect_forms`: specialized forms that must have got a fast path.
    Returns the compiled code's metadata.
    """

    warm(fn, argsets, rounds=rounds)
    want = [outcome(fn, a) for a in argsets]
    want_then = [outcome(fn, a) for a in then]
    warm(fn, argsets, rounds=rounds)  # (the calls of `then` may have despecialized something: as it was)
    with rote_session():
        md = compiled(fn, argsets[0] if argsets else ())
        assert wait_jit_idle()
        native_before = get_code_state(fn)['state']
        assert native_before == 'READY'
        for _ in range(repeat):
            got = [outcome(fn, a) for a in argsets]
            assert same(got, want), (got, want)
        got_then = [outcome(fn, a) for a in then]
        assert same(got_then, want_then), (got_then, want_then)
        got = [outcome(fn, a) for a in argsets]
        assert same(got, want), (got, want)
        md = get_compiled_metadata(fn) or md
    missing = set(expect_forms) - forms_compiled(md)
    assert not missing, (missing, {off: (st.forms, st.seen) for off, st in md['sites'].items()})
    return md
