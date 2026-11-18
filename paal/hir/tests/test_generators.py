# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Generators and coroutines (docs/74): their code is entered once per resumption, through a dispatch on where the
frame was left, and left again at each yield with the frame as the interpreter leaves it - so whichever of the two
ran the frame last, the other can run it next. What is typed between two yields is typed as anywhere else; what was
known of the frame before a yield is not known after it.
"""
import asyncio

import pytest

from ... import get_compiled_metadata
from ..testing import check
from ..testing import drive
from ..testing import hir_session


##


def running(xs, k):
    total = 0.0
    for x in xs:
        total = total + x * k
        yield total


def counting(n):
    i = 0
    while i < n:
        got = yield i
        if got is not None:
            i = i + got
        i = i + 1
    return 'done'


def pairs(xs):
    for x in xs:
        yield x
        yield x * 2


def chained(xs, k):
    yield from running(xs, k)
    yield -1.0


def guarded(xs):
    total = 0
    try:
        for x in xs:
            total = total + 10 // x
            yield total
    except ZeroDivisionError:
        yield -total
    finally:
        yield 'closed'


def with_temps(n, k):
    a = 1.0
    b = 2.5
    for i in range(n):
        t = a * k + i
        yield t
        a = t - b
        b = b * 0.5


_FLOATS = [float(i) / 4 for i in range(30)]


def all_of(make, *args):
    return list(make(*args))


def sent(n, sends):
    gen = counting(n)
    out = [next(gen)]
    try:
        for s in sends:
            out.append(gen.send(s))
        while True:
            out.append(next(gen))
    except StopIteration as stop:
        out.append(stop.value)
    return out


def thrown(xs, k, at):
    gen = running(xs, k)
    out = []
    try:
        for i, v in enumerate(gen):
            out.append(v)
            if i == at:
                out.append(gen.throw(ValueError('into it')))
    except ValueError as e:
        out.append(str(e))
    return out


def abandoned(xs, k, take):
    gen = running(xs, k)
    out = [next(gen) for _ in range(take)]
    gen.close()
    return out, list(gen)


@pytest.mark.parametrize(('fn', 'subject', 'typical', 'others'), [
    (
        all_of, running,
        [(running, _FLOATS, 1.5)],
        [(running, [], 1.5), (running, [1, 2, 3], 2), (running, [1.0, 'x'], 1.5)],
    ),
    (all_of, pairs, [(pairs, [1, 2, 3])], [(pairs, []), (pairs, ['a', 2.5]), (pairs, [None])]),
    (all_of, chained, [(chained, _FLOATS, 1.5)], [(chained, [], 1.5), (chained, [1], 'k')]),
    (
        all_of, guarded,
        [(guarded, [1, 2, 5])],
        [(guarded, [1, 0, 5]), (guarded, []), (guarded, [2.5]), (guarded, ['x'])],
    ),
    (all_of, with_temps, [(with_temps, 12, 1.5)], [(with_temps, 0, 1.5), (with_temps, 3, 2), (with_temps, 3, None)]),
    (sent, counting, [(12, [None, 2, None])], [(0, []), (5, [10]), (12, ['x']), (3, [None] * 6)]),
    (thrown, running, [(_FLOATS, 1.5, 100)], [(_FLOATS, 1.5, 3), ([], 1.5, 0)]),
    (abandoned, running, [(_FLOATS, 1.5, 4)], [(_FLOATS, 1.5, 0), ([1.0], 2, 1)]),
], ids=lambda v: getattr(v, '__name__', None))
def test_matches_the_interpreter(fn, subject, typical, others) -> None:
    md = check(fn, typical, others, subject=subject)
    assert md['kind'] == 'hir', md


def test_a_number_stays_one_between_yields() -> None:
    from ..ir.printing import format_graph  # noqa: PLC0415
    from ..profiles.sites import FeedbackProfile  # noqa: PLC0415
    from ..runtime.compiling import build_graph  # noqa: PLC0415

    with hir_session():
        md = drive(all_of, [(running, _FLOATS, 1.5)], until=running)
        text = format_graph(build_graph(running.__code__, FeedbackProfile(md['feedback'])))
        assert 'dispatch start' in text and '\n    yield' in text, text
        assert 'FloatBinary add' in text and 'FloatBinary mul' in text, text
        # the running total is a machine number round the loop, given its object where the frame is left
        assert text.count('MaterializeLocal') == 1 and 'BoxFloat' not in text, text


# coroutines


class _Tick:
    """An awaitable that suspends once: the coroutine awaiting it is resumed by whoever drives it."""

    def __await__(self):
        yield None


async def ticking(n, k):
    total = 0
    for i in range(n):
        total = total + i * k
        await _Tick()
    return total


async def nested(n, k):
    first = await ticking(n, k)
    second = await ticking(n, k + 1)
    return first + second


async def gathering(n):
    results = await asyncio.gather(ticking(n, 2), ticking(n, 3), nested(n, 1))
    return sum(results)


class _Resource:
    def __init__(self, log):
        self._log = log

    async def __aenter__(self):
        await _Tick()
        self._log.append('in')
        return 7

    async def __aexit__(self, *exc):
        await _Tick()
        self._log.append('out')
        return False


async def _agen(n):
    for i in range(n):
        await _Tick()
        yield i * 1.5


async def using(n):
    log: list = []
    total = 0.0
    async with _Resource(log) as base:
        async for v in _agen(n):
            total = total + v * base
    return total, log


def steps(make, *args):
    # drive a coroutine by hand: every suspension, and what it returns
    coro = make(*args)
    n = 0
    try:
        while True:
            coro.send(None)
            n += 1
    except StopIteration as stop:
        return n, stop.value


def run(make, *args):
    return asyncio.run(make(*args))


@pytest.mark.parametrize(('fn', 'subject', 'typical', 'others'), [
    (steps, ticking, [(ticking, 12, 3)], [(ticking, 0, 3), (ticking, 4, 2.5), (ticking, 3, 'k')]),
    (steps, nested, [(nested, 6, 3)], [(nested, 0, 1), (nested, 3, 'k')]),
    (run, ticking, [(ticking, 12, 3)], [(ticking, 0, 3), (ticking, 4, 2.5)]),
    (run, gathering, [(gathering, 8)], [(gathering, 0)]),
    (run, using, [(using, 6)], [(using, 0)]),
], ids=lambda v: getattr(v, '__name__', None))
def test_coroutines_match_the_interpreter(fn, subject, typical, others) -> None:
    md = check(fn, typical, others, subject=subject)
    assert md['kind'] == 'hir', md


def test_a_coroutine_under_asyncio_runs_compiled() -> None:
    want = asyncio.run(gathering(10))
    with hir_session():
        drive(run, [(gathering, 10)], until=ticking)
        for _ in range(20):
            assert asyncio.run(gathering(10)) == want
        assert (get_compiled_metadata(ticking) or {}).get('kind') == 'hir'
