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


##
# Wave 3: iterative yield-from chain walking, direct sync await, local closure splicing, genexpr fusion


def _yf_tree(depth, seed, *, fail_at=None, inspect=False):
    if depth <= 0:
        if inspect:
            import sys  # noqa: PLC0415
            f: types.FrameType | None = sys._getframe()
            names: list[str] = []
            while f is not None:
                names.append(f.f_code.co_name)
                if f.f_code.co_name == '_yf_run':
                    break
                f = f.f_back
            yield tuple(names)
            return seed
        if fail_at is not None and seed == fail_at:
            raise ValueError(f'boom:{seed}')
        yield seed
        return seed + 1
    a = yield from _yf_tree(depth - 1, seed * 2, fail_at=fail_at, inspect=inspect)
    b = yield from _yf_tree(depth - 1, seed * 2 + 1, fail_at=fail_at, inspect=inspect)
    return a + b


def _yf_catch(depth, fail_at):
    try:
        r = yield from _yf_tree(depth, 1, fail_at=fail_at)
        yield ('ok', r)
    except ValueError as e:
        yield ('caught', str(e))


def _yf_run(depth, seed, fail_at=None, inspect=False):
    g = _yf_tree(depth, seed, fail_at=fail_at, inspect=inspect)
    out = []
    try:
        while True:
            out.append(next(g))
    except StopIteration as stop:
        return out, stop.value


def test_deep_yield_from_chain_walk_returns_exceptions_and_frames() -> None:
    check(
        _yf_run,
        [(4, 1), (5, 1)],
        [(0, 7), (3, 1, 9), (4, 1, None, True)],
        subject=_yf_tree,
    )
    check(
        all_of,
        [(_yf_catch, 4, None), (_yf_catch, 4, 17)],
        [(_yf_catch, 1, 2), (_yf_catch, 3, 999)],
        subject=_yf_catch,
    )


async def _coro_leaf(x, k):
    return x * k + 1


async def _coro_stop_iter(flag):
    if flag:
        raise StopIteration('inner')
    return 42


async def _coro_caller_leaf(n, k):
    t = 0
    for i in range(n):
        t += await _coro_leaf(i, k)
    return t


async def _coro_caller_stop(flag):
    return await _coro_stop_iter(flag)


class _SyncAsyncCM:
    def __init__(self, v):
        self.v = v

    async def __aenter__(self):
        return self.v + 10

    async def __aexit__(self, exc_type, exc, tb):
        return False


async def _coro_async_with(n):
    t = 0
    for i in range(n):
        async with _SyncAsyncCM(i) as v:
            t += v
    return t


async def _coro_fib(n):
    if n <= 1:
        return n
    return await _coro_fib(n - 1) + await _coro_fib(n - 2)


async def _coro_fib_direct(n):
    if n <= 1:
        return n
    return await _coro_fib_direct(n - 1) + await _coro_fib_direct(n - 2)


def _run_coro(fn, *args):
    return asyncio.run(fn(*args))


def test_direct_sync_await_splicing_and_frameless_coro() -> None:
    check(
        _run_coro,
        [(_coro_caller_leaf, 40, 3)],
        [(_coro_caller_leaf, 0, 3), (_coro_caller_leaf, 5, 1.5), (_coro_caller_leaf, 3, 'a')],
        subject=_coro_caller_leaf,
    )
    check(
        _run_coro,
        [(_coro_async_with, 20)],
        [(_coro_async_with, 0), (_coro_async_with, 5)],
        subject=_coro_async_with,
    )
    with hir_session(direct_entries=True):
        drive(_run_coro, [(_coro_caller_leaf, 40, 3)], until=_coro_caller_leaf)
        g = graph_of(_coro_caller_leaf)
        assert 'GET_AWAITABLE' not in g, g
        # StopIteration raised inside a spliced zero-yield coroutine must still become RuntimeError (PEP 479).
        drive(_run_coro, [(_coro_caller_stop, False)], until=_coro_caller_stop)
        assert 'GET_AWAITABLE' not in graph_of(_coro_caller_stop)
        with pytest.raises(RuntimeError):
            _run_coro(_coro_caller_stop, True)

    # Pure recursive sync-await frameless coroutine (fibonacci).
    orig = globals()['_coro_fib_direct']
    try:
        with hir_session(direct_entries=True):
            drive(_run_coro, [(_coro_fib_direct, 10)], until=_coro_fib_direct)
            md = get_compiled_metadata(_coro_fib_direct.__code__)
            assert md is not None and (md.get('frameless_offset') or 0) > 0, md
            assert _run_coro(_coro_fib_direct, 18) == 2584
            # Rebinding global invalidates sync-await fast path cleanly.

            async def _fake(n):
                return 100 + n
            globals()['_coro_fib_direct'] = _fake
            assert _run_coro(orig, 3) == 203
    finally:
        globals()['_coro_fib_direct'] = orig

    check(
        _run_coro,
        [(_coro_fib, 8)],
        [(_coro_fib, 0), (_coro_fib, 1), (_coro_fib, 10), (_coro_fib, 'bad')],
        subject=_coro_fib,
    )


def _local_closure_sum(n, k):
    def add(x):
        return x + k
    t = 0
    for i in range(n):
        t += add(i)
    return t


def _local_lambda_sum(n, k):
    f = lambda x: x * k + 1  # noqa: E731
    t = 0
    for i in range(n):
        t += f(i)
    return t


def _escaped_local_closure(x):
    def f(v):
        return v + 1
    # Escapes via attribute mutation -> must NOT be assumed unescaped.
    f.__code__ = (lambda v: v + 10).__code__
    return f(x)


def _gx_sum_range(n):
    return sum(i * i for i in range(n))


def _gx_sum_filtered(n, m):
    return sum(i * i for i in range(n) if i % m == 0)


def _gx_sum_float(xs):
    return sum(x * 0.5 for x in xs)


def _gx_sum_seq(xs, k):
    return sum(x + k for x in xs)


def _gx_any_gt(xs, limit):
    return any(x > limit for x in xs)


def _gx_all_pos(xs):
    return all(x > 0 for x in xs)


class _GxItem:
    def __init__(self, kind, val):
        self.kind = kind
        self.val = val


def _gx_any_short_circuit_diamond(xs):
    return any(a.kind != 1 and (a.kind != 2 or a.val < 3) for a in xs)


def test_local_closure_splicing_and_genexpr_fusion() -> None:
    check(
        _local_closure_sum,
        [(50, 3)],
        [(0, 3), (10, 1.5), (5, 10**25), (3, 'x')],
    )
    check(
        _local_lambda_sum,
        [(50, 3)],
        [(0, 3), (10, 0.5), (5, 10**25), (3, 'x')],
    )
    check(
        _escaped_local_closure,
        [(5,)],
        [(0,), (-3,)],
    )
    check(
        _gx_sum_range,
        [(100,)],
        [(0,), (1,), (10**6,), (-5,)],
    )
    check(
        _gx_sum_filtered,
        [(100, 3)],
        [(0, 3), (20, 1), (10, 0)],
    )
    check(
        _gx_sum_float,
        [([1, 2, 3, 4],)],
        [([],), ([1.5, 2.5],), ([10**30],)],
    )
    check(
        _gx_sum_seq,
        [([1, 2, 3, 4], 5)],
        [([], 5), ((1, 2, 3), 5), ([1, 2], 1.5), ([1, 'a'], 5)],
    )
    check(
        _gx_any_gt,
        [([1, 2, 3, 4], 3), ([1, 2, 3, 4], 10)],
        [([], 0), ((1, 5, 2), 4), ([1, 'a'], 0)],
    )
    check(
        _gx_all_pos,
        [([1, 2, 3, 4],), ([1, 0, 3],)],
        [([],), ((1, 2, 3),), ((1, -1),), ([1, 'a'],)],
    )
    check(
        _gx_any_short_circuit_diamond,
        [([_GxItem(1, 5), _GxItem(2, 5), _GxItem(3, 1)],), ([_GxItem(1, 5), _GxItem(2, 5)],)],
        [([],), ([_GxItem(2, 1)],), ([_GxItem(1, 0)],), ([_GxItem(3, 9)],)],
    )
    with hir_session(direct_entries=True):
        drive(_local_closure_sum, [(50, 3)])
        assert 'Call ' not in graph_of(_local_closure_sum)
        drive(_gx_sum_range, [(100,)])
        assert 'CallBuiltin sum' not in graph_of(_gx_sum_range)
        drive(_gx_sum_float, [([1, 2, 3, 4],)])
        # Empty float genexpr sum MUST preserve exact Python type `int(0)`!
        z = _gx_sum_float([])
        assert z == 0 and type(z) is int
        drive(_gx_any_gt, [([1, 2, 3, 4], 10)])
        assert 'FOR_ITER' not in graph_of(_gx_any_gt)
        drive(_gx_all_pos, [([1, 2, 3, 4],)])
        assert 'FOR_ITER' not in graph_of(_gx_all_pos)
        drive(_gx_any_short_circuit_diamond, [([_GxItem(1, 5), _GxItem(2, 5), _GxItem(3, 1)],)])
        assert 'FOR_ITER' not in graph_of(_gx_any_short_circuit_diamond)
