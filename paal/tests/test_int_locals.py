"""
Deferred int locals (docs/58): an int local stored from a specialized int op or a small int lives as a machine int,
its frame slot stale until something could look - the float locals' machinery (docs/48, test_float_locals.py), for
compact ints. Every way of looking must see the current value: a callee reading its caller's frame, a traceback after
an error raised in the jitted code or after a deopt, `locals()` after the loop, a frame object kept past the return,
a signal handler at a back-edge. Results against the interpreter - through the compact range's edge, where the int
ops hand the frame back - which object a name is bound to, subscripts taking a raw index, and no leaked boxes.
"""
import gc
import os
import signal
import sys
import threading
import time
import types
import typing as ta

import pytest

from .. import get_code_state
from ..api import get_default_engine
from ..runtime import _RUNTIME
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


##


_SRC = """
import sys

def peek(names):
    f = sys._getframe(1)
    return tuple(f.f_locals[n] for n in names)

def accum(xs, k):
    s = 0
    n = 0
    for x in xs:
        d = x * k
        e = d - 1
        s = s + d * e
        n += 1
    t = 0
    for x in xs:   # (a second loop: nothing is loop-carried, these are the deferred locals' own)
        t = t + x
    return s, n, t

def seen_by_callee(xs, k):
    out = []
    for x in xs:
        d = x * k
        e = d + 500
        out.append(peek(('d', 'e')))
    return out

def after_loop(xs, k):
    for x in xs:
        d = x * k
        e = d - 300
    return locals()

def deopt_after_loop(xs, k, w):
    for x in xs:
        d = x * k
        e = d - 300
    z = k * w
    return locals()

def raises_after(xs, k, bad):
    for x in xs:
        d = x * k
        e = d - 3
        if x > 25:
            e + bad
    return 0

def deopts_after(xs, k):
    t = 0
    for x in xs:
        d = x * k
        e = d - 1
        t = t + e * x
    u = 0
    for x in xs:
        u += 1
    return t, u

def keeps_frame(xs, k):
    f = sys._getframe()
    for x in xs:
        d = x * k
        e = d * 2
    return f

def branches(xs, k):
    s = 0
    hits = 0
    for x in xs:
        d = x * k
        if d > 300:
            e = d - 300
            hits += 1
        else:
            e = d + 300
        s = s + e
    for x in xs:
        hits = hits + 0
    return s, hits

def straight(a, b):
    d = a * b
    e = d - a
    return e * d

def countdown(limit, step):
    i = 0
    j = -3
    last = 256
    while i < limit:
        j = j + i
        i = i + step
        last = i - j
    k = 0
    while k < 3:
        k += 1
    return i, j, last, k

class Rebinding:
    # yields (i, 2) pairs; its __next__ rebinds its caller's `acc` through f_locals at call `at`
    def __init__(self, n, at, value):
        self.i = 0
        self.n = n
        self.at = at
        self.value = value

    def __iter__(self):
        return self

    def __next__(self):
        self.i += 1
        if self.i == self.at:
            sys._getframe(1).f_locals['acc'] = self.value
        if self.i > self.n:
            raise StopIteration
        return (self.i, 2)

def over(it):
    acc = 0
    for a, b in it:
        acc = acc + a * b
    return acc

def count_to(limit, pair):
    x = 0
    while x < limit:
        a, b = pair
        x = x + a
    return x

def rebind_caller(value):
    sys._getframe(1).f_locals['h'] = value

def held_across_call(xs, k, value):
    h = k * 2
    t = 0
    for x in xs:
        t = t + x * h
    rebind_caller(value)
    return h * t

def spin(n, k):
    s = 0
    for i in range(n):
        d = k * 3
        e = d + 1
        s = s + e
    return s

def pick(xs, n):
    # subscripts whose index is a raw int: a held local, an int op's result
    i = 0
    total = 0
    while i < n:
        total = total + xs[i]
        i = i + 1
    j = n - 1
    last = xs[j]
    k = j - n
    wrapped = xs[k]            # (-1: the generic path's answer)
    for x in xs:
        pass
    return total, last, wrapped, xs[i - 1]

def fill(ys, n, v):
    # ... and the list store's
    i = 0
    while i < n:
        ys[i] = v + i
        i = i + 1
    j = i - n - 1
    ys[j] = -7                 # (-1: the generic store's)
    for y in ys:
        pass
    return ys

def one_object(a, b):
    n = a + b
    more = n > a   # (read raw: `n` is held as a machine int)
    m = n
    return n is m, [n, n][0] is n, n, n, more

def copied(a, b):
    n = a + b
    m = 0          # (`m` is an int local too - and the copy below must still bind it to n's own object)
    if n > m:
        m = m + 3
    if n > m:
        m = n
    more = m > a   # (and `m` is read raw after the copy: kept raw there, it would be boxed on its own)
    return n is m, m, more

def large_constant(flag):
    n = 0
    if flag:
        n = n + 2
    if n > 1:
        n = 100000     # (one object, the code's constant, every time)
    return n

ZERO, TOP, NEG = int('0'), int('256'), int('-5')  # (the cached small ints themselves)

def small_objects():
    zero = 0
    top = 256
    neg = -5
    count = zero + top
    return zero is ZERO, top is TOP, neg is NEG, count is TOP
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<int_locals>', 'exec'), ns)  # noqa: S102
    return ns


def _optimized(fn, *args) -> dict:  # noqa: ANN001, ANN002
    md = dict(drive_to_optimized(fn, *args))
    if get_default_engine() is None:  # (the built-in engine's own plan; another engine keeps numbers its own way)
        assert md.get('int_locals'), md
    return md


def _outcome(fn, *args) -> tuple:  # noqa: ANN001, ANN002
    try:
        return ('ok', repr(fn(*args)))
    except Exception as e:  # noqa: BLE001
        return (type(e).__name__, str(e))


_XS = [5, 10, 20, 30, 400]
_EDGE = 2 ** 30  # (a compact int is one of magnitude below this)


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_results_match_the_interpreter() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        for name, args in (('accum', (_XS, 3)), ('branches', (_XS, 3)), ('straight', (15, 25))):
            _optimized(ns[name], *args)
        cases: list[tuple[str, tuple]] = [
            ('accum', (_XS, 3)), ('accum', ([], 1)), ('accum', (_XS, -7)), ('accum', (_XS, 2.5)),
            ('accum', ([1, 2.0, 3], 3)), ('accum', ([True, 2, False], 3)), ('accum', ([1, 2 ** 70, 3], 3)),
            ('accum', ([1, None, 3], 3)), ('accum', (['a', 'b'], 3)), ('accum', ([_EDGE - 1, 5], 1)),
            ('accum', ([40000, 50000], 30000)), ('branches', (_XS, 3)), ('branches', ([1, 2.0, 'x'], 3)),
            ('branches', ([-400, 400, 0], 1)), ('straight', (15, 25)), ('straight', (2, 2.5)), ('straight', ('a', 2)),
            ('straight', (_EDGE - 1, 1)), ('straight', (-_EDGE + 1, 1)), ('straight', (_EDGE, 1)),
            ('straight', (40000, 40000)), ('straight', (2 ** 15, 2 ** 15)), ('straight', (True, 7)),
        ]
        for name, args in cases:
            assert _outcome(ns[name], *args) == _outcome(ref[name], *args), (name, args)


def test_constants_and_loops_match_the_interpreter() -> None:
    # small-int constants (`i = 0`, `j = -3`, `last = 256`) and int ops feed locals kept as ints across the loops
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = _optimized(ns['countdown'], 50, 3)
        names = ns['countdown'].__code__.co_varnames
        assert {names[i] for i in md['int_locals']} >= {'i', 'j', 'last', 'k'}, md
        for args in ((50, 3), (0, 1), (1, 1), (10 ** 6, 99991), (5, -0), (50, 2.5), (_EDGE, _EDGE - 1), (3, 2 ** 70)):
            if args[1] == 0:
                continue  # (never ends, in either)
            assert _outcome(ns['countdown'], *args) == _outcome(ref['countdown'], *args), args


def test_which_object_a_name_is_bound_to() -> None:
    # an int local is never fed by a copy or by a constant outside the small-int cache: `m = n` is one object, a
    # value read twice is one object, and the cached small ints are themselves
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['one_object'], 1000, 2000)
        for a, b in ((1000, 2000), (1, 2), (2 ** 29, 2 ** 29 - 1), (-70000, 3)):
            same, in_list, n1, n2, more = ns['one_object'](a, b)
            assert (same, in_list) == (True, True) == ref['one_object'](a, b)[:2]
            assert n1 is n2 and n1 == a + b and more is (b > 0)
        md = _optimized(ns['copied'], 1000, 2000)
        if get_default_engine() is None:
            assert {ns['copied'].__code__.co_varnames[i] for i in md['int_locals']} == {'n', 'm'}, md
        for a, b in ((1000, 2000), (1, 2), (-70000, 3)):
            assert ns['copied'](a, b) == ref['copied'](a, b)
        assert ns['copied'](1000, 2000) == (True, 3000, True)
        _optimized(ns['large_constant'], True)
        big = ns['large_constant'](True)
        assert big is ns['large_constant'](True) and any(c is big for c in ns['large_constant'].__code__.co_consts)
        assert ns['large_constant'](False) == 0
        drive_to_optimized(ns['small_objects'])
        assert ns['small_objects']() == (True, True, True, True) == ref['small_objects']()


def test_a_generic_next_that_rebinds_a_local() -> None:
    # a custom iterator's __next__ is Python on FOR_ITER's generic path: `acc`, kept as an int across the loop, is
    # written back before it and read back after - so its rebinding through f_locals holds, to another int, to
    # something that is no compact int at all (the frame goes to the interpreter), mid-loop and in the last call
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = _optimized(ns['over'], [(1, 2), (3, 4)])
        assert not md.get('loop_carried'), md  # (the unpack keeps loop carry out: this is the deferred locals' path)
        for value in (1000, -5, 2.5, 2 ** 70, 'text', True):
            for n, at in ((10, 3), (10, 11), (10, 0), (5, 1)):
                mine = _outcome(ns['over'], ref['Rebinding'](n, at, value))
                assert mine == _outcome(ref['over'], ref['Rebinding'](n, at, value)), (value, n, at)


def test_subscripts_take_a_raw_index() -> None:
    # `xs[i]` and `ys[i] = v` with the index a machine int (docs/58): hits; the misses - out of range, a negative
    # index (the generic op wraps it), another container - with the index boxed for the generic op
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        xs = [7, 300, 5000, 11, 13]
        md = _optimized(ns['pick'], xs, 5)
        assert {'sub:list_int'} <= set(md.get('specialized', {}).values()), md
        for args in ((xs, 5), (xs, 3), (xs, 1), (xs, 0), (xs, 6), (tuple(xs), 5), (xs * 40, 200), ([1.5, 2, 3], 3),
                     ({0: 1, 1: 2, -1: 9, 2: 5}, 2), ('abc', 2), ([], 0)):
            assert _outcome(ns['pick'], *args) == _outcome(ref['pick'], *args), args
        md = _optimized(ns['fill'], [0] * 5, 5, 1000)
        assert 'store:list_int' in set(md.get('specialized', {}).values()), md
        for n, size in ((5, 5), (3, 5), (0, 5), (5, 6), (6, 5), (1, 1), (300, 300)):
            for make in (lambda size=size: [0] * size, lambda size=size: {i: 0 for i in range(size)}):
                assert _outcome(ns['fill'], make(), n, 1000) == _outcome(ref['fill'], make(), n, 1000), (n, size)


def test_a_callee_that_rebinds_a_local() -> None:
    # `h` is held as an int across the loop and the call; the callee rebinds it through f_locals - read back after
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['held_across_call'], _XS, 3, 9)
        for value in (9, 70000, -2, 2.5, 2 ** 80, 'x', None):
            assert _outcome(ns['held_across_call'], _XS, 5, value) == _outcome(ref['held_across_call'], _XS, 5, value)


def test_a_signal_handler_that_rebinds_a_local() -> None:
    # the back-edge's pending work: a handler rebinding `x` through f_locals ends the loop - x is read back after it
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, 'pthread_kill'):
        pytest.skip('needs the main thread and pthread_kill')
    ns = _make()

    def handler(signum, frame) -> None:  # noqa: ANN001
        while frame is not None and frame.f_code.co_name != 'count_to':
            frame = frame.f_back
        if frame is not None and 'x' in frame.f_locals:
            frame.f_locals['x'] = 10 ** 9 - 7

    prev = signal.signal(signal.SIGUSR2, handler)
    try:
        with jit_session(threshold=1, specialize=True):
            md = _optimized(ns['count_to'], 100, (1, 2))
            assert not md.get('loop_carried'), md  # (the unpack keeps loop carry out)
            done = threading.Event()

            def sender() -> None:
                time.sleep(0.05)
                while not done.is_set():
                    signal.pthread_kill(threading.main_thread().ident, signal.SIGUSR2)  # type: ignore[arg-type]
                    time.sleep(0.01)

            t = threading.Thread(target=sender)
            t.start()
            try:
                result = ns['count_to'](10 ** 9 - 8, (1, 2))  # (a minute or so, if the rebinding were lost)
            finally:
                done.set()
                t.join()
    finally:
        signal.signal(signal.SIGUSR2, prev)
    assert result == 10 ** 9 - 7


def test_a_callee_sees_its_callers_current_values() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['seen_by_callee'], _XS, 3)
        assert ns['seen_by_callee'](_XS, 7) == ref['seen_by_callee'](_XS, 7)


def test_locals_after_the_loop() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['after_loop'], _XS, 3)
        assert ns['after_loop'](_XS, 7) == ref['after_loop'](_XS, 7)


def test_a_traceback_after_an_error_in_the_jitted_code() -> None:
    # `e + bad` (a str) raises from the generic op: the traceback's frame holds the iteration's d and e
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['raises_after'], [5, 10], 3, 0)
        for _ in range(3):
            try:
                ns['raises_after'](_XS, 200, 'x')
            except TypeError as e:
                tb = e.__traceback__
                assert tb is not None and tb.tb_next is not None
                frame_locals = tb.tb_next.tb_frame.f_locals
                assert (frame_locals['d'], frame_locals['e'], frame_locals['x']) == (6000, 5997, 30)
            else:
                raise AssertionError('no TypeError')


def test_a_deopt_mid_loop_resumes_with_current_values() -> None:
    # a float in an int-specialized loop deopts at `x * k`: the interpreter goes on with the previous iteration's d
    # and e, and the result is the interpreter's. So does a product past the compact range.
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['deopts_after'], _XS, 3)
        for xs, k in (([5, 15, 7.5, 25], 3), ([5, 2 ** 20, 7], 2 ** 20), ([5, 15, 2 ** 64, 25], 3)):
            base = get_code_state(ns['deopts_after'])['deopts']
            assert ns['deopts_after'](xs, k) == ref['deopts_after'](xs, k), (xs, k)
            assert get_code_state(ns['deopts_after'])['deopts'] > base, (xs, k)


def test_a_deopt_writes_back_what_is_still_deferred() -> None:
    # d and e are dead after the loop - still deferred, their slots never written - when `k * w` deopts on a float w:
    # the interpreter's locals() must see them
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['deopt_after_loop'], _XS, 3, 2)
        assert ns['deopt_after_loop'](_XS, 7, 2.5) == ref['deopt_after_loop'](_XS, 7, 2.5)
        assert ns['deopt_after_loop'](_XS, 7, 2 ** 40) == ref['deopt_after_loop'](_XS, 7, 2 ** 40)


def test_a_frame_kept_past_the_return() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['keeps_frame'], _XS, 3)
        f = ns['keeps_frame'](_XS, 7)
        assert (f.f_locals['d'], f.f_locals['e']) == (2800, 5600)


def test_a_signal_handler_at_a_back_edge_sees_current_values() -> None:
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, 'pthread_kill'):
        pytest.skip('needs the main thread and pthread_kill')
    ns = _make()
    seen: list = []

    def handler(signum, frame) -> None:  # noqa: ANN001
        while frame is not None and frame.f_code.co_name != 'spin':
            frame = frame.f_back
        if frame is not None and 'e' in frame.f_locals:
            seen.append((frame.f_locals['d'], frame.f_locals['e']))

    prev = signal.signal(signal.SIGUSR1, handler)
    try:
        with jit_session(threshold=1, specialize=True):
            _optimized(ns['spin'], 100, 200)
            done = threading.Event()

            def sender() -> None:
                while not done.is_set():
                    signal.pthread_kill(threading.main_thread().ident, signal.SIGUSR1)  # type: ignore[arg-type]
                    time.sleep(0.002)

            t = threading.Thread(target=sender)
            t.start()
            try:
                deadline = time.monotonic() + 20.0
                while len(seen) < 5 and time.monotonic() < deadline:
                    ns['spin'](200_000, 200)
            finally:
                done.set()
                t.join()
    finally:
        signal.signal(signal.SIGUSR1, prev)
    assert seen, 'no signal landed in the loop'
    assert all(s == (600, 601) for s in seen), seen[:5]


def _high_source(fill: int) -> str:
    # the same shapes, in a function with `fill` other locals first: `n` is local fill + 3
    filler = '\n'.join(f'    v{i} = None' for i in range(fill))
    return f"""
import sys

def peek():
    return None

def look(name):
    return sys._getframe(1).f_locals[name]

def held(a, b, flag):
{filler}
    n = 0
    n = a + b
    m = n + 1
    if flag:
        peek()
    return n + m, n, m

def seen(a, b, flag):
{filler}
    n = 0
    n = a + b
    m = n + 1
    if flag:
        return m, look('n'), look('m')
    return m, n, m

def dead(a, b, flag):
{filler}
    n = 0
    if flag:
        n = a + b
        m = n + 1
    else:
        m = 1
    return m, look('n')

def deopts(a, b, w):
{filler}
    n = 0
    n = a + b
    m = n + 1
    return m + w, n          # (`w` of another type: the frame goes to the interpreter with both still deferred)

def raises(a, b, box):
{filler}
    n = 0
    n = a + b
    m = n + 1
    return m + box.value

def caught(a, b):
    try:
        raises(a, b, None)
    except AttributeError as e:
        seen = e.__traceback__.tb_next.tb_frame.f_locals
        return seen['n'], seen['m']

def looped(xs, flag):
{filler}
    n = 0
    m = 0
    for x in xs:
        n = n + 2
        m = m + x
        if flag:
            peek()
    return n, m, look('n'), look('m')
"""


@pytest.mark.parametrize('fill', [28, 29, 34, 59, 60])
def test_locals_past_the_32nd(fill: int) -> None:
    # The pending word has a bit per local, 64 of them, and a branch on a 64-bit value tests its low half: a test of
    # the word, or of one bit of it, has to be a 64-bit compare. With `jnz` on the word itself a deferred local
    # numbered 32 or more was never written back unless a lower one was pending too - so a callee read a stale or
    # unbound local, and so did the code after the call, which reads it back from the frame (docs/58; float locals
    # had this from docs/48 on). Around the boundary, in the middle, and at the last bits.
    cases = (('held', (1000, 2000, True)), ('seen', (1000, 2000, True)), ('dead', (1000, 2000, True)),
             ('dead', (1000, 2000, False)), ('looped', ([1, 0, 5, 7], True)), ('deopts', (1000, 2000, 5)),
             ('raises', (1000, 2000, types.SimpleNamespace(value=7))))
    after = (('deopts', (1000, 2000, 0.5)), ('caught', (1000, 2000)))  # (once compiled: a deopt, an error)
    ref: dict = {}
    exec(compile(_high_source(fill), '<int_locals_high>', 'exec'), ref)  # noqa: S102
    want = [ref[name](*args) for name, args in cases]
    want_after = [ref[name](*args) for name, args in after]
    ns: dict = {}
    exec(compile(_high_source(fill), '<int_locals_high>', 'exec'), ns)  # noqa: S102
    with jit_session(threshold=1, specialize=True):
        deferred: set[int] = set()
        for name, args in cases:
            deferred.update(dict(drive_to_optimized(ns[name], *args)).get('int_locals') or ())
        assert fill + 3 in deferred, deferred  # (`n`; `m` is the next one - past the last bit when fill is 60)
        assert all(local < 64 for local in deferred), deferred
        for _ in range(5):
            assert [ns[name](*args) for name, args in cases] == want
        assert [ns[name](*args) for name, args in after] == want_after


def test_no_boxes_leak() -> None:
    # every path that writes deferred locals back - a callee's look, a deopt, the frame exit with an error, a frame kept
    # past the return - closes the stale box it replaces (the values are past the small-int cache: each box is one)
    ns = _make()
    calls = [
        ('accum', (_XS, 300)), ('seen_by_callee', (_XS, 300)), ('keeps_frame', (_XS, 300)), ('straight', (1500, 25)),
        ('branches', (_XS, 300)), ('pick', ([700, 300, 5000], 3)), ('fill', ([0] * 4, 4, 1000)),
        ('deopts_after', ([5, 15, 7.5, 25], 300)), ('raises_after', (_XS, 200, 'x')),
    ]
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['raises_after'], [5, 10], 3, 0)
        for name, args in calls[:-1]:
            _optimized(ns[name], *args)
        wait_jit_idle()

        def window() -> int | None:
            # None when a compile landed inside the window (as test_float_locals: its allocations are the JIT thread's)
            wait_jit_idle()
            gc.collect()  # (keeps_frame's frame holds its own frame object: a cycle)
            compiles = _RUNTIME.compiles
            base = sys.getallocatedblocks()
            for _ in range(1000):
                for name, args in calls:
                    try:
                        ns[name](*args)
                    except TypeError:
                        pass
            gc.collect()
            grown = sys.getallocatedblocks() - base
            return grown if _RUNTIME.compiles == compiles else None

        for _ in range(3):
            window()
        wait_jit_idle()
        clean = [w for w in (window() for _ in range(10)) if w is not None]
        assert clean, 'no window without a compile landing in it'
        assert min(clean) < 200, clean


##
# a small fuzzer: random loops over int locals - int ops, small and large constants, copies, compares, branches,
# subscripts by a local - with calls that record their caller's locals and sometimes rebind one; against the
# interpreter on inputs that stay compact ints and on ones that deopt (a float, a big int, a product past the compact
# range) or raise (None)

_NAMES = ('a', 'b', 'c', 'd', 'e')


def _fuzz_source(seed: int) -> str:
    import random  # noqa: PLC0415

    rng = random.Random(seed)

    def const() -> str:
        return str(rng.choice([0, 1, 2, 3, -1, -5, 7, 100, 255, 256, 257, 1000, -300, 70000]))

    def operand() -> str:
        return rng.choice([*_NAMES, 'x', 'x', 'k', const()])

    def expr(depth: int = 0) -> str:
        if depth >= 2 or rng.random() < 0.4:
            return operand()
        op = rng.choice(['+', '+', '-', '-', '*'])
        return f'({expr(depth + 1)} {op} {expr(depth + 1)})'

    def stmt(indent: str) -> list[str]:
        kind = rng.random()
        v = rng.choice(_NAMES)
        if kind < 0.40:
            return [f'{indent}{v} = {expr()}']
        if kind < 0.48:
            return [f'{indent}{v} = {rng.choice(_NAMES)}']
        if kind < 0.58:
            return [f'{indent}{v} = {const()}']
        if kind < 0.72:
            cmp = rng.choice(['>', '<', '==', '!=', '>=', '<='])
            return [f'{indent}if {rng.choice(_NAMES)} {cmp} {operand()}:', f'{indent}    {v} = {expr()}']
        if kind < 0.80:
            return [f'{indent}poke({rng.choice(["None", repr(v)])})']
        if kind < 0.90:
            return [f'{indent}{v} = ys[{rng.choice(_NAMES)}]' if rng.random() < 0.6 else
                    f'{indent}ys[{rng.choice(_NAMES)}] = {expr()}']
        # (kept from running away: a local past a million comes back down)
        return [f'{indent}{v} = {v} - 1000000 if {v} > 1000000 else {v}']

    lines = ['def f(xs, k, poke, ys):']
    # half the locals start from a parameter - an ordinary store, so the frame holds an int a missed write-back would
    # leave stale (from a small constant, kept as a machine int, the slot is still empty)
    lines += [f'    {n} = k' if rng.random() < 0.5 else f'    {n} = {rng.randrange(-5, 257)}' for n in _NAMES]
    lines += [line for _ in range(rng.randint(0, 2)) for line in stmt('    ')]
    lines.append('    for x in xs:')
    lines += [line for _ in range(rng.randint(2, 7)) for line in stmt('        ')]
    if rng.random() < 0.5:
        lines.append('    i = 0')
        lines.append('    while i < 3:')
        lines += [line for _ in range(rng.randint(1, 3)) for line in stmt('        ')]
        lines.append('        i = i + 1')
    lines += [line for _ in range(rng.randint(0, 2)) for line in stmt('    ')]
    lines.append(f'    return ({", ".join(_NAMES)})')
    return '\n'.join(lines) + '\n'


def _poker() -> tuple[ta.Callable, list]:
    seen: list = []

    def poke(name):  # noqa: ANN001, ANN202
        frame = sys._getframe(1)  # noqa: SLF001
        seen.append(tuple(repr(frame.f_locals.get(n)) for n in _NAMES))
        if name is not None:
            frame.f_locals[name] = 4
    return poke, seen


def _run(fn, xs, k) -> tuple:  # noqa: ANN001
    poke, seen = _poker()
    ys = [3, 1, 4, 1, 5, 9, 2, 6]
    try:
        out: object = ('ok', repr(fn(xs, k, poke, ys)))
    except Exception as e:  # noqa: BLE001
        out = (type(e).__name__, str(e))
    return out, seen, ys


@pytest.mark.parametrize('seed', range(int(os.environ.get('PAAL_FUZZ_SEEDS', '6')) * 2))
def test_int_locals_fuzz(seed: int) -> None:
    src = _fuzz_source(seed)
    ns: dict = {}
    ref: dict = {}
    exec(compile(src, f'<il_fuzz_{seed}>', 'exec'), ns)  # noqa: S102
    exec(compile(src, f'<il_fuzz_{seed}>', 'exec'), ref)  # noqa: S102
    typical = [1, 3, -2, 5, 0, 2]
    poke, _ = _poker()
    with jit_session(threshold=1, specialize=True):
        try:
            drive_to_optimized(ns['f'], typical, 2, poke, [3, 1, 4, 1, 5, 9, 2, 6])
        except AssertionError:
            pass  # (a source the optimizing tier refuses: the baseline is still checked below)
        for xs, k in (
                (typical, 2), (typical, -1), ([], 1), ([*typical[:3], 2.5, *typical[3:]], 2),
                ([1, 2 ** 70, 3], 2), ([1, None, 3], 2), (typical, 3.5), (typical * 4, 1),
                ([2 ** 28, 2 ** 29, 7], 2 ** 28), ([40000, -50000, 60000], 30000), ([True, False, 2], 1),
        ):
            assert _run(ns['f'], xs, k) == _run(ref['f'], xs, k), (src, xs, k)
