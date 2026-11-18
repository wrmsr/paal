"""
Generators under the JIT (docs/61). A generator's frame is entered once per resumption: the native code starts
where the frame was suspended, and a `yield` leaves it as the interpreter's YIELD_VALUE does. The function's own call
(RETURN_GENERATOR), a throw() and a close() stay the interpreter's - which may so run any part of a body and hand the
frame back at its next yield. Everything here is compared with the interpreter running the same source.
"""
import gc
import inspect
import sys
import threading
import traceback
import types
import typing as ta

import pytest

from .. import get_code_state
from .. import get_compile_failure
from .. import get_compiled_metadata
from ..api import get_default_engine
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
import contextlib

def count(n):
    for i in range(n):
        yield i * 2

def fib(n):
    a, b = 0, 1
    for _ in range(n):
        yield a
        a, b = b, a + b

def echo():
    got = None
    seen = 0
    while True:
        got = yield (seen, got)
        seen += 1
        if got == 'stop':
            return ('stopped', seen)

def guarded(xs, log):
    try:
        for x in xs:
            yield x
    finally:
        log.append('closed')

def catching(xs):
    for x in xs:
        try:
            yield x
        except ValueError as e:
            yield ('caught', str(e))

def raising(n):
    for i in range(n):
        if i == 3:
            raise KeyError(i)
        yield i

def returning(n):
    total = 0
    for i in range(n):
        total += i
        yield i
    return total

def stop_inside():
    yield 1
    raise StopIteration('inside')

def nested(n):
    for x in count(n):
        yield x + 1

def squares(xs):
    return sum(x * x for x in xs)

def pairs(xs, ys):
    return list((x, y) for x in xs for y in ys if x != y)

def joined(xs):
    return ','.join(str(x) for x in xs), any(x > 3 for x in xs), tuple(x for x in xs if x % 2)

class Ctx:
    def __init__(self, log):
        self.log = log
    def __enter__(self):
        self.log.append('enter')
        return self
    def __exit__(self, *exc):
        self.log.append(('exit', exc[0].__name__ if exc[0] else None))
        return False

def with_ctx(log, n):
    with Ctx(log):
        for i in range(n):
            yield i

def leaves(tree):
    if isinstance(tree, list):
        for t in tree:
            for leaf in leaves(t):
                yield leaf
    else:
        yield tree

def adder(k):
    def g(n):
        for i in range(n):
            yield i + k
    return g

def floats(n):
    acc = 0.0
    for i in range(n):
        acc = acc + i * 0.5
        yield acc

def mixed(xs):
    n = 0
    for x in xs:
        n = n + x
        yield n
        n = n * 2

@contextlib.contextmanager
def managed(log):
    log.append('before')
    try:
        yield 'resource'
    finally:
        log.append('after')

def use_managed(log, fail):
    with managed(log) as r:
        log.append(r)
        if fail:
            raise ValueError('boom')
    return len(log)

def first_only(xs):
    for x in xs:
        yield x

def with_default(xs, default=7):
    for x in xs:
        yield x + default

def unpacking(rows):
    for a, (b, c) in rows:
        yield a + b * c

def early_return(xs, limit):
    for x in xs:
        if x >= limit:
            return
        yield x

def no_yield_reached(flag):
    if flag:
        return 'early'
    yield 1

def inner(n, log):
    total = 0
    try:
        for i in range(n):
            got = yield i
            if got is not None:
                total += got
    except KeyError as e:
        log.append(('inner caught', str(e)))
        yield 'recovered'
    finally:
        log.append('inner done')
    return total

def outer(n, log):
    try:
        a = yield from inner(n, log)
        b = yield from [10, 20]
        c = yield from iter((7,))
    finally:
        log.append('outer done')
    yield (a, b, c)
    return 'done'

def chain(*its):
    for it in its:
        yield from it

def deep(depth, n):
    if depth == 0:
        for i in range(n):
            yield i
        return n
    got = yield from deep(depth - 1, n)
    return got + 1

def walk(tree):
    if isinstance(tree, list):
        for t in tree:
            yield from walk(t)
    else:
        yield tree
"""


@pytest.fixture
def ns() -> dict:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    out: dict = {}
    exec(compile(_SRC, '<generators>', 'exec'), out)  # noqa: S102
    return out


def _ref() -> dict:
    out: dict = {}
    exec(compile(_SRC, '<generators>', 'exec'), out)  # noqa: S102
    return out


def _drain(make: ta.Callable[[], ta.Any]) -> tuple:
    # every value a generator yields, then how it ended: its return value, or the exception that came out
    out = []
    try:
        g = make()
        while True:
            try:
                out.append(next(g))
            except StopIteration as e:
                return (*out, ('returned', e.value))
    except Exception as e:  # noqa: BLE001
        return (*out, (type(e).__name__, str(e)))


def _warm(ns: dict, *names: str, drive: ta.Callable[[], ta.Any], want: str = 'optimized') -> None:
    # drive until each named generator function's code is compiled at `want`
    if want == 'optimized' and (engine := get_default_engine()) is not None:
        want = engine  # (the suite run under another engine, conftest --engine: its code is what to wait for)
    for _ in range(40):
        for _ in range(30):
            drive()
        wait_jit_idle()
        if all((get_compiled_metadata(ns[n]) or {}).get('kind') == want for n in names):
            return
    states = {n: (get_code_state(ns[n])['state'], get_compile_failure(ns[n])) for n in names}
    raise AssertionError(f'never reached {want}: {states}')


def test_generators_match_the_interpreter(ns: dict) -> None:
    ref = _ref()
    cases: list[tuple[str, ta.Callable[[dict], ta.Any]]] = [
        ('count', lambda m: _drain(lambda: m['count'](7))),
        ('count', lambda m: _drain(lambda: m['count'](0))),
        ('fib', lambda m: _drain(lambda: m['fib'](30))),
        ('raising', lambda m: _drain(lambda: m['raising'](6))),
        ('returning', lambda m: _drain(lambda: m['returning'](9))),
        ('stop_inside', lambda m: _drain(lambda: m['stop_inside']())),
        ('nested', lambda m: _drain(lambda: m['nested'](6))),
        ('leaves', lambda m: _drain(lambda: m['leaves']([1, [2, [3, 4]], [], [[5]], 6]))),
        ('floats', lambda m: _drain(lambda: m['floats'](12))),
        ('mixed', lambda m: _drain(lambda: m['mixed']([1, 2, 3, 4, 5]))),
        ('mixed', lambda m: _drain(lambda: m['mixed']([1, 2.5, 3, 2 ** 40, 5]))),
        ('first_only', lambda m: next(m['first_only']([4, 5, 6]))),
        ('with_default', lambda m: _drain(lambda: m['with_default']([1, 2, 3]))),
        ('with_default', lambda m: _drain(lambda: m['with_default']([1, 2, 3], default=1.5))),
        ('unpacking', lambda m: _drain(lambda: m['unpacking']([(1, (2, 3)), (4, (5, 6))]))),
        ('unpacking', lambda m: _drain(lambda: m['unpacking']([(1, (2, 3)), (4, 5)]))),
        ('early_return', lambda m: _drain(lambda: m['early_return']([1, 2, 3, 9, 4], 5))),
        ('no_yield_reached', lambda m: _drain(lambda: m['no_yield_reached'](True))),
        ('no_yield_reached', lambda m: _drain(lambda: m['no_yield_reached'](False))),
        ('squares', lambda m: m['squares'](list(range(20)))),
        ('pairs', lambda m: m['pairs']([1, 2, 3], [2, 3, 4])),
        ('joined', lambda m: m['joined']([1, 2, 3, 4, 5])),
        ('adder', lambda m: _drain(lambda: m['adder'](10)(5))),
        ('use_managed', lambda m: _drain(lambda: iter([m['use_managed']([], False)]))),
        ('use_managed', lambda m: _drain(lambda: iter([m['use_managed']([], True)]))),
    ]
    want = [fn(ref) for _, fn in cases]
    with jit_session(threshold=1, specialize=True):
        for _ in range(6):
            for _ in range(40):
                got = [fn(ns) for _, fn in cases]
                assert got == want, [(n, g, w) for (n, _), g, w in zip(cases, got, want) if g != w][:3]
            wait_jit_idle()
        compiled = {n: (get_compiled_metadata(ns[n]) or {}).get('kind') for n in (
            'count', 'fib', 'raising', 'returning', 'nested', 'leaves', 'floats', 'mixed', 'managed', 'early_return')}
        # (the suite run under another engine, conftest --engine: its code is what they are compiled to)
        assert set(compiled.values()) == {get_default_engine() or 'optimized'}, compiled
        # ... and the generator expressions: code objects of their own, in their functions' constants
        for name in ('squares', 'pairs', 'joined'):
            for const in ns[name].__code__.co_consts:
                if isinstance(const, types.CodeType):
                    assert get_code_state(const)['state'] == 'READY', (name, get_compile_failure(const))
        assert [fn(ns) for _, fn in cases] == want


def test_send_throw_and_close(ns: dict) -> None:
    ref = _ref()

    def script(m: dict) -> list:
        out: list = []
        g = m['echo']()
        out.append(next(g))
        out.append(g.send('a'))
        out.append(g.send(3))
        try:
            g.send('stop')
        except StopIteration as e:
            out.append(('returned', e.value))
        # a throw() the generator catches, and goes on from; one it does not
        c = m['catching']([1, 2, 3])
        out.append(next(c))
        out.append(c.throw(ValueError('thrown')))
        out.append(next(c))
        try:
            c.throw(KeyError('uncaught'))
        except KeyError as e:
            out.append(('raised', str(e)))
        out.append(list(c))
        # close(): the finally runs; a second close is nothing; a closed generator is exhausted
        log: list = []
        g2 = m['guarded']([1, 2, 3], log)
        out.append(next(g2))
        g2.close()
        g2.close()
        out.append((log, list(g2)))
        # close() of one never started runs nothing
        log2: list = []
        m['guarded']([1], log2).close()
        out.append(log2)
        # a with block's __exit__ on close, on exhaustion, and with the exception thrown in
        for how in ('close', 'drain', 'throw'):
            log3: list = []
            w = m['with_ctx'](log3, 3)
            next(w)
            if how == 'close':
                w.close()
            elif how == 'drain':
                log3.append(list(w))
            else:
                try:
                    w.throw(RuntimeError('in'))
                except RuntimeError as e:
                    log3.append(str(e))
            out.append(log3)
        # a non-None value sent to a generator not started; next() of one that is running
        try:
            m['count'](3).send(1)
        except TypeError as e:
            out.append(str(e))
        return out

    want = script(ref)
    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'echo', 'catching', 'guarded', 'with_ctx', 'count', drive=lambda: script(ns))
        for _ in range(50):
            assert script(ns) == want


def test_the_generators_own_view_of_itself(ns: dict) -> None:
    # gi_frame, its line and locals, the generator's state, between resumptions and inside one
    def script(m: dict) -> list:
        out: list = []
        g = m['fib'](5)
        out.append(inspect.getgeneratorstate(g))
        next(g)
        next(g)
        out.append((inspect.getgeneratorstate(g), g.gi_frame.f_lineno, dict(g.gi_frame.f_locals), g.gi_running))
        g.gi_frame.f_locals['a'] = 100  # (PEP 667: writes through; the next resumption computes from it)
        out.append([next(g), next(g)])
        out.append(list(g))
        out.append((inspect.getgeneratorstate(g), g.gi_frame))
        return out

    want = script(_ref())
    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'fib', drive=lambda: script(ns))
        for _ in range(30):
            assert script(ns) == want


def test_a_generator_resuming_itself_is_refused(ns: dict) -> None:
    src = """
def selfish(box):
    yield 1
    try:
        next(box[0])
    except ValueError as e:
        yield str(e)
"""

    def run(m: dict) -> list:
        box: list = []
        g = m['selfish'](box)
        box.append(g)
        return list(g)

    ref: dict = {}
    exec(src, ref)  # noqa: S102
    exec(src, ns)  # noqa: S102
    want = run(ref)
    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'selfish', drive=lambda: run(ns))
        assert run(ns) == want == [1, 'generator already executing']


def test_a_traceback_through_a_generator(ns: dict) -> None:
    def lines(m: dict) -> list:
        try:
            list(m['raising'](6))
        except KeyError:
            return [(f.name, f.lineno) for f in traceback.extract_tb(sys.exc_info()[2])][1:]
        return []

    want = lines(_ref())
    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'raising', drive=lambda: lines(ns))
        assert lines(ns) == want and want and want[-1][0] == 'raising'


def test_a_deopt_inside_a_generator(ns: dict) -> None:
    # the int addition specialized in `mixed` meets a float and a big int: the frame goes to the interpreter
    # mid-body, which yields from it - and the next resumption is the native code's again, at that yield
    ref = _ref()
    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'mixed', drive=lambda: list(ns['mixed']([1, 2, 3, 4])))
        before = get_code_state(ns['mixed'])['deopts']
        for xs in ([1, 2.5, 3, 4], [1, 2 ** 62, 3], [1, 'x'], [2, 3, 4, 5]):
            assert _drain(lambda: ns['mixed'](xs)) == _drain(lambda: ref['mixed'](xs))  # noqa: B023
        assert get_code_state(ns['mixed'])['deopts'] > before


def test_a_generator_resumed_on_another_thread(ns: dict) -> None:
    # (a frame's instr_ptr is into its thread's copy of the bytecode: rebased at each entry)
    ref = _ref()
    want = list(ref['fib'](40))
    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'fib', drive=lambda: list(ns['fib'](40)))
        g = ns['fib'](40)
        got = [next(g), next(g)]
        lock = threading.Lock()

        def pull() -> None:
            while True:
                with lock:
                    try:
                        got.append(next(g))
                    except StopIteration:
                        return

        threads = [threading.Thread(target=pull) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30.0)
        assert got == want


def test_a_suspended_generator_dropped(ns: dict) -> None:
    # a generator suspended inside try/finally and then lost: its finalizer closes it - a GeneratorExit thrown in,
    # which is the interpreter's to run - and nothing it held is leaked
    class Held:
        live = 0

        def __init__(self) -> None:
            Held.live += 1

        def __del__(self) -> None:
            Held.live -= 1

    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'guarded', drive=lambda: list(ns['guarded']([1, 2], [])))
        log: list = []
        for _ in range(200):
            g = ns['guarded']([Held(), Held(), Held()], log)
            next(g)
            next(g)
            del g
        gc.collect()
        assert len(log) == 200 and Held.live == 0


def test_references_are_balanced(ns: dict) -> None:
    with jit_session(threshold=1, specialize=True):
        def drive() -> None:
            list(ns['count'](20))
            list(ns['fib'](20))
            ns['squares'](list(range(10)))
            _drain(lambda: ns['raising'](6))

        _warm(ns, 'count', 'fib', 'raising', drive=drive)
        token = object()
        base = sys.getrefcount(token)
        for _ in range(300):
            assert list(ns['first_only']([token, token])) == [token, token]
            g = ns['first_only']([token])
            assert next(g) is token
            g.close()
            assert _drain(lambda: ns['with_default']([token]))[-1][0] == 'TypeError'
        gc.collect()
        assert sys.getrefcount(token) == base


def _pump(g: ta.Any, sends: ta.Sequence = ()) -> list:
    # drive a generator with next(), or send() while there is something to send; then how it ended
    out: list = []
    pending = list(sends)
    try:
        v = next(g)
        while True:
            out.append(v)
            v = g.send(pending.pop(0)) if pending else next(g)
    except StopIteration as e:
        out.append(('returned', e.value))
    except Exception as e:  # noqa: BLE001
        out.append((type(e).__name__, str(e)))
    return out


def test_yield_from(ns: dict) -> None:
    ref = _ref()

    def script(m: dict) -> list:
        out: list = []
        log: list = []
        out.append(_pump(m['outer'](4, log)))
        out.append(_pump(m['outer'](3, log), [5, 6, 7]))
        out.append(_pump(m['chain']([1, 2], (3,), m['inner'](2, log), 'ab', range(2))))
        out.append(_pump(m['chain'](5)))  # (not iterable)
        out.append(_pump(m['chain']([1], m['raising'](5), [2])))  # (the receiver raises: it comes out of the outer)
        out.append(_pump(m['deep'](6, 3)))
        out.append(_pump(m['walk']([1, [2, [3, [4, []]]], 5])))
        out.append(list(log))
        return out

    want = script(ref)
    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'outer', 'inner', 'chain', 'deep', 'walk', drive=lambda: script(ns))
        for _ in range(40):
            assert script(ns) == want


def test_throw_and_close_into_a_yield_from(ns: dict) -> None:
    # a generator suspended in a `yield from` shows its receiver (gi_yieldfrom); a throw() goes to the receiver first
    # - which may handle it and go on - and a close() closes both, inner first. All of that is the interpreter's
    # (throw(), and CLEANUP_THROW after it), on frames the native code suspended and resumes afterwards.
    ref = _ref()

    def script(m: dict) -> list:
        out: list = []
        log: list = []
        g = m['outer'](5, log)
        out.append([next(g), next(g)])
        out.append((type(g.gi_yieldfrom).__name__, inspect.getgeneratorstate(g)))
        out.append(g.throw(KeyError('k')))      # (the inner catches it and yields)
        out.append(_pump(g))                    # (the inner's finally, its return, the rest of the outer)
        out.append(list(log))
        log2: list = []
        g2 = m['outer'](5, log2)
        next(g2)
        try:
            g2.throw(ValueError('v'))           # (nobody catches: out of both, finally blocks in order)
        except ValueError as e:
            out.append(('raised', str(e)))
        out.append(list(log2))
        log3: list = []
        g3 = m['outer'](5, log3)
        next(g3)
        next(g3)
        g3.close()
        out.append((list(log3), g3.gi_yieldfrom, inspect.getgeneratorstate(g3)))
        # a StopIteration thrown in is the receiver's return, by way of CLEANUP_THROW
        g4 = m['chain']([1, 2, 3], [4])
        next(g4)
        out.append(_pump(g4))
        return out

    want = script(ref)
    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'outer', 'inner', 'chain', drive=lambda: script(ns))
        for _ in range(40):
            assert script(ns) == want


_ASYNC_SRC = """
import asyncio

async def leaf(x):
    return x * 2

async def add(a, b):
    return await leaf(a) + await leaf(b)

async def sleepy(x):
    await asyncio.sleep(0)
    return x + 1

async def agen(n):
    for i in range(n):
        await asyncio.sleep(0)
        yield i * 3

async def agen_guarded(n, log):
    try:
        for i in range(n):
            yield i
    finally:
        log.append('agen closed')

class Ctx:
    def __init__(self, log):
        self.log = log
    async def __aenter__(self):
        self.log.append('enter')
        return self
    async def __aexit__(self, *exc):
        self.log.append(('exit', exc[0].__name__ if exc[0] else None))
        return False

class Countdown:
    def __init__(self, n):
        self.n = n
    def __aiter__(self):
        return self
    async def __anext__(self):
        if self.n <= 0:
            raise StopAsyncIteration
        self.n -= 1
        return self.n

async def failing(x):
    await asyncio.sleep(0)
    raise ValueError(x)

async def main(n):
    out = []
    out.append(await add(1, 2))
    out.append(await sleepy(5))
    out.append(await asyncio.gather(*(sleepy(i) for i in range(n))))
    total = 0
    async for v in agen(n):
        total += v
    out.append(total)
    out.append([v async for v in agen(3)])
    out.append([v async for v in Countdown(4)])
    log = []
    async with Ctx(log):
        log.append(await leaf(4))
    try:
        async with Ctx(log):
            await failing('boom')
    except ValueError as e:
        log.append(str(e))
    try:
        async for v in Countdown(3):
            if v == 1:
                await failing('in the loop')
    except ValueError as e:
        log.append(str(e))
    try:
        async for v in 5:
            pass
    except TypeError as e:
        log.append(str(e))
    try:
        await 5
    except TypeError as e:
        log.append(str(e))
    g = agen_guarded(5, log)
    log.append([await g.asend(None), await g.asend(None)])
    await g.aclose()
    out.append(log)
    try:
        await asyncio.wait_for(asyncio.sleep(10), 0.001)
    except asyncio.TimeoutError:
        out.append('timeout')
    t = asyncio.ensure_future(sleepy(1))
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        out.append('cancelled')
    return out

def by_hand(x):
    # a coroutine driven without a loop: created, sent None, its result the StopIteration's
    c = add(x, x + 1)
    try:
        c.send(None)
    except StopIteration as e:
        return e.value
"""


def test_coroutines_and_async_generators() -> None:
    # `await`, `async for` (an async generator and a class with __anext__), `async with`, their errors, an event
    # loop's tasks, a timeout, a cancellation: the same frames as a generator's, driven by other callers
    import asyncio  # noqa: PLC0415

    if not native_backend():
        pytest.skip('no native backend for this arch')
    ref: dict = {}
    exec(compile(_ASYNC_SRC, '<coroutines>', 'exec'), ref)  # noqa: S102
    ns: dict = {}
    exec(compile(_ASYNC_SRC, '<coroutines>', 'exec'), ns)  # noqa: S102
    want = asyncio.run(ref['main'](5))
    with jit_session(threshold=1, specialize=True):
        def drive() -> None:
            assert asyncio.run(ns['main'](5)) == want
            assert ns['by_hand'](3) == 14

        _warm(ns, 'leaf', 'add', 'sleepy', 'agen', 'agen_guarded', 'failing', 'main', drive=drive)
        for _ in range(20):
            drive()


def test_making_the_generator(ns: dict) -> None:
    # The function's own call: RETURN_GENERATOR, done by the runtime when it is the code's first instruction
    # (docs/61). The arguments bound as any call binds them, a borrowed argument the generator's own from then on,
    # a call from C, a coroutine's recorded origin - the frames above the call - as the interpreter records it.
    import asyncio  # noqa: PLC0415

    src = """
import sys

def gen(a, b=2, *rest, k=5, **more):
    yield (a, b, rest, k, sorted(more))
    yield a

def from_c(xs):
    return [next(g) for g in map(gen, xs)]

def held(n):
    made = []
    for i in range(n):
        x = [i]              # (passed borrowed; the generator outlives this iteration's `x`)
        made.append(gen(x))
    return [next(g)[0] for g in made], [g.gi_frame.f_locals['a'] for g in made]

async def coro(x):
    return x

def origin():
    sys.set_coroutine_origin_tracking_depth(2)
    try:
        c = coro(1)
        found = [(name, line) for _file, line, name in c.cr_origin]
        c.close()
        return found
    finally:
        sys.set_coroutine_origin_tracking_depth(0)

def script():
    return (
        list(gen(1)), list(gen(1, 3, 4, 5, k=6, z=7)), from_c([1, 2, 3]), held(4), origin(),
    )
"""
    ref: dict = {}
    exec(compile(src, '<making>', 'exec'), ref)  # noqa: S102
    exec(compile(src, '<making>', 'exec'), ns)  # noqa: S102
    want = ref['script']()
    assert want[-1] and want[-1][0][0] == 'origin'
    del asyncio
    with jit_session(threshold=1, specialize=True):
        _warm(ns, 'gen', 'held', 'from_c', 'origin', drive=ns['script'])
        for _ in range(30):
            assert ns['script']() == want
        with pytest.raises(TypeError, match='missing 1 required positional argument'):
            ns['gen']()
