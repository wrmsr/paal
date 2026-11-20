# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Generators and coroutines (docs/74): their code is entered once per resumption, through a dispatch on where the
frame was left, and left again at each yield with the frame as the interpreter leaves it - so whichever of the two
ran the frame last, the other can run it next. What is typed between two yields is typed as anywhere else; what was
known of the frame before a yield is not known after it.
"""
import asyncio
import types

import pytest

from ... import get_compiled_metadata
from ..testing import check
from ..testing import drive
from ..testing import graph_of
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
    # (code of its own: `running`'s is what the tests above force every way out of - its leaves are counted
    # against it, and a compile of it made after enough of them asks nothing of the frame: another shape. It
    # failed for that, now and then, in a whole-suite run under load.)
    fresh = types.FunctionType(running.__code__.replace(), running.__globals__, 'running')
    with hir_session():
        drive(all_of, [(fresh, _FLOATS, 1.5)], until=fresh)
        text = graph_of(fresh)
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


##
# a generator's globals: its code is entered at every resumption, and asks each time that the frame's dicts are the
# ones it was compiled for - so what holds for a function's globals holds for a generator's


_GEN_GLOBALS = """
class Shape:
    SIDES = 4

    def __init__(self, w):
        self.w = w

    @classmethod
    def unit(cls):
        return cls(1)


SCALE = 3


def helper(x):
    return x + 1


def areas(ws):
    for w in ws:
        s = Shape(w)
        yield helper(s.w) * SCALE + Shape.SIDES


def kinds(xs):
    for x in xs:
        if type(x) is int:
            yield 'int'
        elif isinstance(x, Shape):
            yield 'shape'
        else:
            yield len(xs)


def lazy(objs):
    for o in objs:
        try:
            yield o.cached
        except AttributeError:
            pass
        yield None


class Holder:
    def __init__(self, fill):
        self.n = 0
        if fill:
            self.cached = 'kept'


def run(gen, arg):
    return list(gen(arg))
"""


def _gen_globals() -> dict:
    ns: dict = {'__name__': 'paal_hir_gen_globals'}
    exec(compile(_GEN_GLOBALS, '<hir-gen-globals>', 'exec'), ns)  # noqa: S102
    return ns


def test_a_generators_globals_are_constants_and_cells_as_a_functions_are() -> None:
    ns = _gen_globals()
    run, areas, kinds, lazy = ns['run'], ns['areas'], ns['kinds'], ns['lazy']
    holder = ns['Holder']
    check(run, [(areas, [1, 2, 3])], [(areas, []), (areas, [2.5]), (areas, ['a'])], subject=areas)
    check(run, [(kinds, [1, ns['Shape'](2), 'x'])], [(kinds, []), (kinds, [None])], subject=kinds)
    check(run, [(lambda: (lazy, [holder(True), holder(False)]))], [(lambda: (lazy, [3]))], subject=lazy)


def test_a_generators_global_reads_are_typed_and_seen_when_they_change() -> None:
    ns = _gen_globals()
    run, areas = ns['run'], ns['areas']
    want = run(areas, [1, 2, 3])
    with hir_session():
        drive(run, [(areas, [1, 2, 3])], until=areas)
        graph = graph_of(areas)
        assert 'Generic LOAD_GLOBAL' not in graph, graph
        assert 'ReadGlobal SCALE' in graph and 'GuardGlobal helper' in graph, graph
        assert run(areas, [1, 2, 3]) == want
        ns['SCALE'] = 10
        assert run(areas, [1, 2, 3]) == [(w + 1) * 10 + 4 for w in [1, 2, 3]]
        ns['helper'] = lambda x: x - 1
        assert run(areas, [1, 2, 3]) == [(w - 1) * 10 + 4 for w in [1, 2, 3]]
        ns['Shape'].SIDES = 0
        assert run(areas, [1, 2, 3]) == [(w - 1) * 10 for w in [1, 2, 3]]


def test_a_generator_of_the_same_code_under_other_globals_is_the_interpreters() -> None:
    import types  # noqa: PLC0415

    ns = _gen_globals()
    run, areas = ns['run'], ns['areas']
    want = run(areas, [1, 2, 3])

    class Wide:
        SIDES = 100

        def __init__(self, w):
            self.w = w * 10

    other = {'__builtins__': ns['__builtins__'], 'Shape': Wide, 'helper': lambda x: x, 'SCALE': 2}
    twin = types.FunctionType(areas.__code__, other, 'areas_twin')
    twin_want = [w * 10 * 2 + 100 for w in [1, 2, 3]]
    with hir_session():
        drive(run, [(areas, [1, 2, 3])], until=areas)
        for _ in range(30):
            assert run(areas, [1, 2, 3]) == want
            assert run(twin, [1, 2, 3]) == twin_want
        # one generator of each, advanced in turn: each resumption is checked on its own
        a, b = areas([1, 2, 3]), twin([1, 2, 3])
        assert [(next(a), next(b)) for _ in range(3)] == list(zip(want, twin_want))
