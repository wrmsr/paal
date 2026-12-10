# ruff: noqa: S101
"""
What the tests of the attribute and name forms share. A guard is there for the world changing under the code - a
method replaced on the class, a global deleted - so the function under test comes with a world made for it, twice
over: once for the interpreter and once for the engine, each taken through the same script of calls and changes.
And a fast path that never ran would pass every such comparison, so the calls a form was specialized for are held
to have taken it: a guard that misses advances the instruction's adaptive counter, a hit leaves it alone.
"""
import dis
import sys
import threading
import typing as ta

from ... import _rt
from ...testing import wait_jit_idle
from ..testing import Outcome
from ..testing import compiled
from ..testing import forms_compiled
from ..testing import outcome
from ..testing import rote_session
from ..testing import same
from ..testing import warm


##


Args: ta.TypeAlias = tuple[ta.Any, ...]
Change: ta.TypeAlias = ta.Callable[[], object]


class Script(ta.NamedTuple):
    fn: ta.Callable[..., ta.Any]
    hits: ta.Sequence[Args]  # the calls it is specialized on
    then: ta.Sequence[Args | Change] = ()  # after them, in order: more calls, and changes to the world between calls


def fresh(src: str, name: str = 'f', **names: ta.Any) -> ta.Any:
    """`name` of `src` executed in a namespace of its own, holding `names`: a function with bytecode no one has run."""

    ns: dict[str, ta.Any] = {'__builtins__': __builtins__, **names}
    exec(compile(src, f'<rote-{name}>', 'exec'), ns)  # noqa: S102
    return ns[name]


def namespace(src: str, **names: ta.Any) -> dict[str, ta.Any]:
    """The namespace `src` leaves, executed in one of its own."""

    ns: dict[str, ta.Any] = {'__builtins__': __builtins__, **names}
    exec(compile(src, '<rote-world>', 'exec'), ns)  # noqa: S102
    return ns


def counters(fn: ta.Callable[..., ta.Any], offsets: ta.Sequence[int]) -> list[tuple[int, ...]]:
    """The adaptive counters of the instructions at `offsets`, in every copy of the function's bytecode."""

    return [
        tuple(int.from_bytes(copy[off + 2:off + 4], sys.byteorder) for off in offsets)
        for copy in _rt.get_bytecode_copies(fn.__code__, True)
    ]


def sites_of(fn: ta.Callable[..., ta.Any], family: str) -> list[int]:
    """The offsets of the function's instructions of `family`, whatever each is specialized to."""

    return [
        i.offset for i in dis.get_instructions(fn, adaptive=True)
        if i.opname == family or i.opname.startswith(family + '_')
    ]


def _play(fn: ta.Callable[..., ta.Any], steps: ta.Sequence[Args | Change]) -> list[Outcome]:
    out: list[Outcome] = []
    for step in steps:
        if callable(step):
            step()
        else:
            out.append(outcome(fn, step))
    return out


def scripted(
        make: ta.Callable[[], Script],
        *,
        expect_forms: ta.Collection[str] = (),
        rounds: int = 40,
        repeat: int = 8,
        steady: bool = True,
) -> ta.Mapping[str, ta.Any]:
    """
    The engine against the interpreter on one script, each in a world of its own (`make`, called twice): the calls of
    `hits`, warmed in the interpreter first so that the bytecode is specialized for them, then the steps of `then`.
    Every call's outcome under the engine must be the interpreter's - so what the function returns has to compare equal
    across the two worlds: plain values, not instances of classes each world makes. `expect_forms`: the specialized
    forms that must have got a fast path. `steady`: no site of those forms missed a guard during the calls of `hits`.
    Returns the compiled code's metadata.
    """

    s = make()
    warm(s.fn, s.hits, rounds=rounds)
    want_hits = [outcome(s.fn, a) for a in s.hits]
    want_then = _play(s.fn, s.then)

    s = make()
    warm(s.fn, s.hits, rounds=rounds)
    with rote_session():
        md = compiled(s.fn, s.hits[0])
        assert wait_jit_idle()
        missing = set(expect_forms) - forms_compiled(md)
        assert not missing, (missing, {off: (st.forms, st.seen) for off, st in md['sites'].items()})
        # (the sites of the forms the test is about: another family's may miss as the interpreter's own does - a
        # CALL_METHOD_DESCRIPTOR_O of an inherited method misses on every call, there and here)
        sites = [off for off, st in md['sites'].items() if set(st.forms) & set(expect_forms)]
        before = counters(s.fn, sites)
        for _ in range(repeat):
            got = [outcome(s.fn, a) for a in s.hits]
            assert same(got, want_hits), (got, want_hits)
        if steady:
            after = counters(s.fn, sites)
            assert after == before, (before, after, {off: md['sites'][off].forms for off in sites})
        got_then = _play(s.fn, s.then)
        assert same(got_then, want_then), (got_then, want_then)
    return md


def balanced(
        fn: ta.Callable[..., ta.Any],
        args: Args,
        watched: ta.Sequence[ta.Any],
        *,
        expect_forms: ta.Collection[str] = (),
        calls: int = 2000,
        rounds: int = 40,
) -> None:
    """
    The engine's fast paths take and give up as many references as they should: after `calls` calls under the engine,
    each of `watched` has the reference count it had (a count too low is an object freed while in use, sooner or
    later). The function must keep nothing it is handed or returns.
    """

    warm(fn, [args], rounds=rounds)
    with rote_session():
        md = compiled(fn, args)
        assert wait_jit_idle()
        missing = set(expect_forms) - forms_compiled(md)
        assert not missing, (missing, {off: (st.forms, st.seen) for off, st in md['sites'].items()})
        for _ in range(8):
            fn(*args)
        before = [sys.getrefcount(o) for o in watched]
        for _ in range(calls):
            fn(*args)
        after = [sys.getrefcount(o) for o in watched]
    assert after == before, (before, after)


def hammer(
        work: ta.Callable[[], None],
        mutate: ta.Callable[[], None],
        *,
        threads: int = 5,
        seconds: float = 1.5,
) -> None:
    """
    `work` in a loop on several threads while one more runs `mutate` in a loop, for `seconds` - what either raises is
    raised here. Each worker specializes its own copy of the bytecode `work` runs, under the mutation.
    """

    stop = threading.Event()
    errors: list[BaseException] = []

    def loop(body: ta.Callable[[], None]) -> None:
        try:
            while not stop.is_set():
                body()
        except BaseException as e:  # noqa: BLE001
            errors.append(e)
            stop.set()

    ts = [threading.Thread(target=loop, args=(work,)) for _ in range(threads)]
    ts.append(threading.Thread(target=loop, args=(mutate,)))
    for t in ts:
        t.start()
    stop.wait(seconds)
    stop.set()
    for t in ts:
        t.join()
    if errors:
        raise errors[0]
