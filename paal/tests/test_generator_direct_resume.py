"""
A compiled generator is resumed directly from native code (docs/72).

FOR_ITER over a generator and SEND to one went through the type's tp_iternext or am_send, gen_send_ex2 and the
eval-frame hook: two hundred instructions around the generator's own, a hundred more than the interpreter spends
resuming one inside its loop. The runtime now makes the resume itself when the generator's code is compiled -
gen_send_ex2's steps and the hook's, merged - and leaves every other case to the general way. Each test here runs
the same thing in the interpreter first and compares.
"""
import gc
import sys
import traceback
import typing as ta
import weakref

import pytest

from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
import sys


def count(n):
    for i in range(n):
        yield i


def returns(n):
    for i in range(n):
        yield i
    return 'done'


def total(n):
    t = 0
    for x in count(n):
        t += x
    return t


def total_returns(n):
    t = 0
    for x in returns(n):
        t += x
    return t


def outer(n):
    r = yield from returns(n)
    yield r
    return 'outer'


def chain(n):
    return list(outer(n))


def raises_at(n, k):
    for i in range(n):
        if i == k:
            raise KeyError(i)
        yield i


def drain(g):
    out = []
    for x in g:
        out.append(x)
    return out


def stops(n):
    for i in range(n):
        yield i
    raise StopIteration('inside')


def reenters():
    me = yield
    while True:
        try:
            yield next(me)
        except ValueError as e:
            yield ('reentered', str(e))


def sees_exception(n):
    for i in range(n):
        yield (i, type(sys.exception()).__name__)


def in_handler(n):
    out = []
    try:
        raise KeyError('k')
    except KeyError:
        for x in sees_exception(n):
            out.append(x)
    out.append(type(sys.exception()).__name__)
    return out


def echo():
    got = []
    while True:
        x = yield len(got)
        if x is None:
            return got
        got.append(x)


def via_yield_from(g):
    r = yield from g
    return ('via', r)


def send_all(values):
    g = via_yield_from(echo())
    out = [next(g)]
    for v in values:
        out.append(g.send(v))
    try:
        g.send(None)
    except StopIteration as e:
        out.append(e.value)
    return out


def deep(n):
    if n == 0:
        yield 0
        return
    for x in deep(n - 1):
        yield x + 1


def deepest(n):
    return list(deep(n))


def early(n, stop):
    out = []
    for x in count(n):
        if x == stop:
            break
        out.append(x)
    return out


class Awaitable:
    def __init__(self, v):
        self.v = v

    def __await__(self):
        yield self.v
        return self.v * 2


async def leaf(v):
    return await Awaitable(v)


async def mid(v):
    a = await leaf(v)
    b = await leaf(v + 1)
    return a + b


async def top(n):
    t = 0
    for i in range(n):
        t += await mid(i)
    return t


def drive(coro):
    seen = []
    try:
        while True:
            seen.append(coro.send(None))
    except StopIteration as e:
        return seen, e.value
"""


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def _ns() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<gen_direct>', 'exec'), ns)  # noqa: S102
    return ns


def _outcome(fn: ta.Callable[..., ta.Any], *args: ta.Any) -> tuple[str, ta.Any]:
    try:
        return ('ok', fn(*args))
    except Exception as e:  # noqa: BLE001
        return (type(e).__name__, str(e))


def _hot(fn: ta.Callable[..., ta.Any], *args: ta.Any, n: int = 300) -> None:
    for _ in range(n):
        _outcome(fn, *args)
    wait_jit_idle()
    for _ in range(50):
        _outcome(fn, *args)
    wait_jit_idle()


def _same(ns: dict, calls: list[tuple[str, tuple[ta.Any, ...]]]) -> None:
    expect = [_outcome(ns[name], *args) for name, args in calls]
    with jit_session(threshold=1, specialize=True):
        for name, args in calls:
            _hot(ns[name], *args)
        for (name, args), want in zip(calls, expect):
            assert _outcome(ns[name], *args) == want, (name, args)


def test_loops_sends_and_returns_are_the_interpreters() -> None:
    ns = _ns()
    _same(ns, [
        ('total', (0,)), ('total', (1,)), ('total', (50,)),
        ('total_returns', (0,)), ('total_returns', (7,)),
        ('chain', (0,)), ('chain', (3,)),
        ('in_handler', (0,)), ('in_handler', (3,)),
        ('send_all', ([],)), ('send_all', (['a', 'b', 'c'],)),
        ('deepest', (0,)), ('deepest', (12,)),
        ('early', (10, 3)), ('early', (3, 10)),
    ])


def test_an_error_inside_the_generator_comes_out_of_the_loop() -> None:
    ns = _ns()

    def drain_raises(n: int, k: int) -> list[int]:
        return ns['drain'](ns['raises_at'](n, k))

    def drain_stops(n: int) -> list[int]:
        return ns['drain'](ns['stops'](n))

    want = [_outcome(drain_raises, 5, 2), _outcome(drain_raises, 5, 9), _outcome(drain_stops, 3)]
    assert [w[0] for w in want] == ['KeyError', 'ok', 'RuntimeError']
    with jit_session(threshold=1, specialize=True):
        _hot(drain_raises, 5, 9)
        _hot(drain_raises, 5, 2)
        _hot(drain_stops, 3)
        assert [_outcome(drain_raises, 5, 2), _outcome(drain_raises, 5, 9), _outcome(drain_stops, 3)] == want
        with pytest.raises(KeyError) as ei:
            drain_raises(5, 2)
        assert [f.name for f in traceback.extract_tb(ei.value.__traceback__)][-2:] == ['drain', 'raises_at']


def test_a_finished_a_running_and_an_unstarted_generator() -> None:
    ns = _ns()

    def finished() -> tuple[ta.Any, ...]:
        g = ns['count'](2)
        first = ns['drain'](g)
        return (first, ns['drain'](g), ns['drain'](g))

    def running() -> ta.Any:
        g = ns['reenters']()
        next(g)
        g.send(g)
        return ns['drain'](x for x in [next(g)])

    def unstarted() -> ta.Any:
        g = ns['echo']()
        return g.send(1)

    def closed() -> ta.Any:
        g = ns['count'](5)
        next(g)
        g.close()
        return ns['drain'](g)

    def thrown() -> ta.Any:
        g = ns['count'](5)
        next(g)
        try:
            g.throw(KeyError('t'))
        except KeyError:
            pass
        return ns['drain'](g)

    want = [_outcome(f) for f in (finished, running, unstarted, closed, thrown)]
    assert want[0] == ('ok', ([0, 1], [], []))
    assert want[1] == ('ok', [('reentered', 'generator already executing')])
    assert want[2][0] == 'TypeError'
    with jit_session(threshold=1, specialize=True):
        for f in (finished, running, unstarted, closed, thrown):
            _hot(f)
        assert [_outcome(f) for f in (finished, running, unstarted, closed, thrown)] == want


def test_coroutines_awaited_through_send() -> None:
    ns = _ns()
    want = ns['drive'](ns['top'](6))
    with jit_session(threshold=1, specialize=True):
        for _ in range(200):
            assert ns['drive'](ns['top'](6)) == want
        wait_jit_idle()
        for _ in range(50):
            assert ns['drive'](ns['top'](6)) == want
        # an exhausted coroutine sent to again: the interpreter's RuntimeError
        c = ns['top'](1)
        ns['drive'](c)
        with pytest.raises(RuntimeError, match='cannot reuse already awaited coroutine'):
            c.send(None)


def test_recursion_through_generators_is_a_recursion_error() -> None:
    ns = _ns()
    with jit_session(threshold=1, specialize=True):
        _hot(ns['deepest'], 20)
        assert ns['deepest'](30) == [30]
        with pytest.raises(RecursionError):
            ns['deepest'](10 ** 6)
        assert ns['deepest'](5) == [5]


def test_a_generator_and_what_it_holds_are_freed() -> None:
    class Mark:
        pass

    def held(m: Mark) -> ta.Iterator[Mark]:
        for _ in range(3):
            yield m

    def use(m: Mark) -> int:
        n = 0
        for x in held(m):
            n += x is m
        g = held(m)
        next(g)   # (left suspended: freed with what its frame holds)
        return n

    with jit_session(threshold=1, specialize=True):
        m = Mark()
        _hot(use, m)
        before = sys.getrefcount(m)
        for _ in range(500):
            assert use(m) == 3
        gc.collect()
        assert sys.getrefcount(m) == before
        ref = weakref.ref(m)
        del m
        gc.collect()
        assert ref() is None
