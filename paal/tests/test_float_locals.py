"""
Deferred float locals (docs/48): a float local stored from a float op lives as a double, its frame slot stale until
something could look. Every way of looking must see the current value: a callee reading its caller's frame, a traceback
after an error raised in the jitted code or after a deopt, `locals()` after the loop, a frame object kept past the
return, a signal handler at a back-edge. Results against the interpreter, and no leaked boxes.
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
    s = 0.0
    for x in xs:
        d = x * k
        e = d - 1.0
        s = s + d * e
    return s

def seen_by_callee(xs, k):
    out = []
    for x in xs:
        d = x * k
        e = d + 0.5
        out.append(peek(('d', 'e')))
    return out

def after_loop(xs, k):
    for x in xs:
        d = x * k
        e = d / 2.0
    return locals()

def deopt_after_loop(xs, k, w):
    for x in xs:
        d = x * k
        e = d / 2.0
    z = k * w
    return locals()

def raises_after(xs, k, bad):
    for x in xs:
        d = x * k
        e = d - 3.0
        if x > 2.5:
            e + bad
    return 0

def deopts_after(xs, k):
    t = 0.0
    for x in xs:
        d = x * k
        e = d - 1.0
        t = t + e * x
    return t

def keeps_frame(xs, k):
    f = sys._getframe()
    for x in xs:
        d = x * k
        e = d * 2.0
    return f

def branches(xs, k):
    s = 0.0
    for x in xs:
        d = x * k
        if d > 3.0:
            e = d - 3.0
        else:
            e = d + 3.0
        s = s + e
    return s

def straight(a, b):
    d = a * b
    e = d - a
    return e * d

class Rebinding:
    # yields (i, 1.0) pairs; its __next__ rebinds its caller's `acc` through f_locals at call `at`
    def __init__(self, n, at):
        self.i = 0
        self.n = n
        self.at = at

    def __iter__(self):
        return self

    def __next__(self):
        self.i += 1
        if self.i == self.at:
            sys._getframe(1).f_locals['acc'] = 1000.0
        if self.i > self.n:
            raise StopIteration
        return (float(self.i), 1.0)

def over(it):
    acc = 0.0
    for a, b in it:
        acc = acc + a * b
    return acc

def escape(cr, ci, limit):
    zr = 0.0
    zi = 0.0
    i = 0
    while i < limit:
        tr = zr * zr - zi * zi + cr
        zi = 2.0 * zr * zi + ci
        zr = tr
        if zr * zr + zi * zi > 4.0:
            return i
        i = i + 1
    return limit

def count_to(limit, pair):
    x = 0.0
    while x < limit:
        a, b = pair
        x = x + a
    return x

def rebind_caller():
    sys._getframe(1).f_locals['h'] = 7.5

def held_across_call(xs, k):
    h = k * 2.0
    t = 0.0
    for x in xs:
        t = t + x * h
    rebind_caller()
    return h * t

def weight(j):
    k = 0
    while k < 1:  # (a loop: not an inlinable body - the point is a real call with `s` held across it)
        k = k + 1
    return 1.0 / (j + k)

def dot_rows(u, n):
    s = 0.0
    for j in range(n):
        s += weight(j) * u[j]
    return s

def spin(n, k):
    s = 0.0
    for i in range(n):
        d = k * 1.5
        e = d + 1.0
        s = s + e
    return s
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<float_locals>', 'exec'), ns)  # noqa: S102
    return ns


def _optimized(fn, *args) -> dict:  # noqa: ANN001, ANN002
    md = dict(drive_to_optimized(fn, *args))
    if get_default_engine() is None:  # (the built-in engine's own plan; another engine keeps numbers its own way)
        assert md.get('float_locals'), md
    return md


_XS = [0.5, 1.0, 2.0, 3.0, 4.0]


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_results_match_the_interpreter() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        for name, args in (('accum', (_XS, 1.5)), ('branches', (_XS, 1.5)), ('straight', (1.5, 2.5))):
            _optimized(ns[name], *args)
        cases: list[tuple[str, tuple]] = [
            ('accum', (_XS, 1.5)), ('accum', ([], 1.0)), ('accum', (_XS, float('nan'))), ('accum', (_XS, 2)),
            ('accum', ([1.0, 2, 3.0], 1.5)), ('accum', ([1e308, 1e308], 10.0)), ('branches', (_XS, 1.5)),
            ('branches', ([1, 2.0, 'x'], 1.5)), ('straight', (1.5, 2.5)), ('straight', (2, 2.5)),
            ('straight', ('a', 2)),
        ]
        for name, args in cases:
            try:
                mine = ('ok', ns[name](*args))
            except Exception as e:  # noqa: BLE001
                mine = (type(e).__name__, str(e))
            try:
                theirs = ('ok', ref[name](*args))
            except Exception as e:  # noqa: BLE001
                theirs = (type(e).__name__, str(e))
            assert repr(mine) == repr(theirs), (name, args)


def test_constants_copies_and_loops_match_the_interpreter() -> None:
    # float constants and copies (`zr = tr`) feed locals kept as doubles across the loop's blocks
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = _optimized(ns['escape'], -0.5, 0.25, 50)
        names = ns['escape'].__code__.co_varnames
        assert {names[i] for i in md['float_locals']} >= {'zr', 'zi', 'tr'}, md
        for args in ((-0.5, 0.25, 50), (0.3, 0.6, 50), (2.0, 2.0, 50), (-0.75, 0.1, 1000), (0, 0, 10), (0.25, 0.0, 50)):
            assert ns['escape'](*args) == ref['escape'](*args), args


def test_a_generic_next_that_rebinds_a_local() -> None:
    # a custom iterator's __next__ is Python on FOR_ITER's generic path: `acc`, kept as a double across the loop, is
    # written back before it and read back after - so its rebinding through f_locals holds, mid-loop and in the last
    # (StopIteration) call
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = _optimized(ns['over'], [(1.0, 2.0), (3.0, 4.0)])
        assert not md.get('loop_carried'), md  # (the unpack keeps loop carry out: this is the float locals' path)
        for n, at in ((10, 3), (10, 11), (10, 0), (5, 1)):
            assert ns['over'](ref['Rebinding'](n, at)) == ref['over'](ref['Rebinding'](n, at)), (n, at)


def test_a_subscript_miss_while_a_local_is_held() -> None:
    # docs/48's open miscompile: `s` held as a double across the call, the specialized u[j] misses (a short list, a
    # tuple, a float index) - the miss path must hand the frame to the interpreter, not fall through with u and j
    # still on the stack (the interpreter then multiplied by the list)
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        u = [0.5, 1.5, 2.5, 3.5]
        md = _optimized(ns['dot_rows'], u, 4)
        assert 'sub:list_int' in md.get('specialized', {}).values(), md
        for args in ((u, 4), (u, 6), (tuple(u), 4), ([0.5, 1.5, 'x'], 3), ([0.5, 1.5, 2.5, 3.5] * 20, 80)):
            try:
                mine = ('ok', ns['dot_rows'](*args))
            except Exception as e:  # noqa: BLE001
                mine = (type(e).__name__, str(e))
            try:
                theirs = ('ok', ref['dot_rows'](*args))
            except Exception as e:  # noqa: BLE001
                theirs = (type(e).__name__, str(e))
            assert mine == theirs, args


def test_a_callee_that_rebinds_a_local() -> None:
    # `h` is held as a double across the loop and the call; the callee rebinds it through f_locals - read back after
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['held_across_call'], _XS, 1.5)
        assert ns['held_across_call'](_XS, 2.5) == ref['held_across_call'](_XS, 2.5)


def test_a_signal_handler_that_rebinds_a_local() -> None:
    # the back-edge's pending work: a handler rebinding `x` through f_locals ends the loop - x is read back after it
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, 'pthread_kill'):
        pytest.skip('needs the main thread and pthread_kill')
    ns = _make()

    def handler(signum, frame) -> None:  # noqa: ANN001
        while frame is not None and frame.f_code.co_name != 'count_to':
            frame = frame.f_back
        if frame is not None and 'x' in frame.f_locals:
            frame.f_locals['x'] = 1e300

    prev = signal.signal(signal.SIGUSR2, handler)
    try:
        with jit_session(threshold=1, specialize=True):
            md = _optimized(ns['count_to'], 100.0, (1.0, 2.0))
            assert not md.get('loop_carried'), md  # (the unpack keeps loop carry out: this is the float locals' path)
            done = threading.Event()

            def sender() -> None:
                time.sleep(0.05)
                while not done.is_set():
                    signal.pthread_kill(threading.main_thread().ident, signal.SIGUSR2)  # type: ignore[arg-type]
                    time.sleep(0.01)

            t = threading.Thread(target=sender)
            t.start()
            try:
                result = ns['count_to'](3e8, (1.0, 2.0))  # (a few seconds, if the rebinding were lost)
            finally:
                done.set()
                t.join()
    finally:
        signal.signal(signal.SIGUSR2, prev)
    assert result == 1e300


def test_a_callee_sees_its_callers_current_values() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['seen_by_callee'], _XS, 1.5)
        assert ns['seen_by_callee'](_XS, 2.5) == ref['seen_by_callee'](_XS, 2.5)


def test_locals_after_the_loop() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['after_loop'], _XS, 1.5)
        assert ns['after_loop'](_XS, 2.5) == ref['after_loop'](_XS, 2.5)


def test_a_traceback_after_an_error_in_the_jitted_code() -> None:
    # `e + bad` (a str) raises from the generic op: the traceback's frame holds the iteration's d and e
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['raises_after'], [0.5, 1.0], 1.5, 0.0)
        for _ in range(3):
            try:
                ns['raises_after'](_XS, 2.0, 'x')
            except TypeError as e:
                tb = e.__traceback__
                assert tb is not None and tb.tb_next is not None
                frame_locals = tb.tb_next.tb_frame.f_locals
                assert (frame_locals['d'], frame_locals['e'], frame_locals['x']) == (6.0, 3.0, 3.0)
            else:
                raise AssertionError('no TypeError')


def test_a_deopt_mid_loop_resumes_with_current_values() -> None:
    # an int in a float-specialized loop deopts at `x * k`: the interpreter goes on with the previous iteration's d
    # and e, and the result is the interpreter's
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['deopts_after'], _XS, 1.5)
        base = get_code_state(ns['deopts_after'])['deopts']
        xs = [0.5, 1.5, 7, 2.5]
        assert ns['deopts_after'](xs, 1.5) == ref['deopts_after'](xs, 1.5)
        assert get_code_state(ns['deopts_after'])['deopts'] > base


def test_a_deopt_writes_back_what_is_still_deferred() -> None:
    # d and e are dead after the loop - still deferred, their slots never written - when `k * w` deopts on an int w:
    # the interpreter's locals() must see them
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['deopt_after_loop'], _XS, 1.5, 2.0)
        assert ns['deopt_after_loop'](_XS, 2.5, 3) == ref['deopt_after_loop'](_XS, 2.5, 3)


def test_a_frame_kept_past_the_return() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['keeps_frame'], _XS, 1.5)
        f = ns['keeps_frame'](_XS, 2.5)
        assert (f.f_locals['d'], f.f_locals['e']) == (10.0, 20.0)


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
            _optimized(ns['spin'], 100, 2.0)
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
                    ns['spin'](200_000, 2.0)
            finally:
                done.set()
                t.join()
    finally:
        signal.signal(signal.SIGUSR1, prev)
    assert seen, 'no signal landed in the loop'
    assert all(s == (3.0, 4.0) for s in seen), seen[:5]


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
    n = 0.0
    n = a * b
    m = n + 1.0
    if flag:
        peek()
    return n + m, n, m

def seen(a, b, flag):
{filler}
    n = 0.0
    n = a * b
    m = n + 1.0
    if flag:
        return m, look('n'), look('m')
    return m, n, m

def dead(a, b, flag):
{filler}
    n = 0.0
    if flag:
        n = a * b
        m = n + 1.0
    else:
        m = 1.0
    return m, look('n')

def deopts(a, b, w):
{filler}
    n = 0.0
    n = a * b
    m = n + 1.0
    return m + w, n          # (`w` of another type: the frame goes to the interpreter with both still deferred)

def raises(a, b, box):
{filler}
    n = 0.0
    n = a * b
    m = n + 1.0
    return m + box.value

def caught(a, b):
    try:
        raises(a, b, None)
    except AttributeError as e:
        seen = e.__traceback__.tb_next.tb_frame.f_locals
        return seen['n'], seen['m']

def looped(xs, flag):
{filler}
    n = 0.0
    m = 0.0
    for x in xs:
        n = n + 2.0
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
    # unbound local, and so did the code after the call, which reads it back from the frame: wrong sums, and a crash
    # where the interpreter took over a frame whose local was never bound (docs/58: from docs/48 until then). Around
    # the boundary, in the middle, and at the last bits.
    cases = (('held', (1.5, 2.5, True)), ('seen', (1.5, 2.5, True)), ('dead', (1.5, 2.5, True)),
             ('dead', (1.5, 2.5, False)), ('looped', ([1.0, 0.5, 5.0, 7.0], True)), ('deopts', (1.5, 2.5, 0.25)),
             ('raises', (1.5, 2.5, types.SimpleNamespace(value=7.0))))
    after = (('deopts', (1.5, 2.5, 3)), ('caught', (1.5, 2.5)))  # (once compiled: a deopt, an error)
    ref: dict = {}
    exec(compile(_high_source(fill), '<float_locals_high>', 'exec'), ref)  # noqa: S102
    want = [ref[name](*args) for name, args in cases]
    want_after = [ref[name](*args) for name, args in after]
    ns: dict = {}
    exec(compile(_high_source(fill), '<float_locals_high>', 'exec'), ns)  # noqa: S102
    with jit_session(threshold=1, specialize=True):
        deferred: set[int] = set()
        for name, args in cases:
            deferred.update(dict(drive_to_optimized(ns[name], *args)).get('float_locals') or ())
        assert fill + 3 in deferred, deferred  # (`n`; `m` is the next one - past the last bit when fill is 60)
        assert all(local < 64 for local in deferred), deferred
        for _ in range(5):
            assert [ns[name](*args) for name, args in cases] == want
        assert [ns[name](*args) for name, args in after] == want_after


def test_no_boxes_leak() -> None:
    # every path that writes deferred locals back - a callee's look, a deopt, the frame exit with an error, a frame kept
    # past the return - closes the stale box it replaces
    ns = _make()
    calls = [
        ('accum', (_XS, 1.5)), ('seen_by_callee', (_XS, 1.5)), ('keeps_frame', (_XS, 1.5)), ('straight', (1.5, 2.5)),
        ('deopts_after', ([0.5, 1.5, 7, 2.5], 1.5)), ('raises_after', (_XS, 2.0, 'x')),
    ]
    with jit_session(threshold=1, specialize=True):
        _optimized(ns['raises_after'], [0.5, 1.0], 1.5, 0.0)
        for name, args in calls[:-1]:
            _optimized(ns[name], *args)
        wait_jit_idle()

        def window() -> int | None:
            # None when a compile landed inside the window: the JIT thread's allocations for it (its IL, its
            # metadata) are what the block count then measures, not the calls' (docs/54: tracemalloc put every
            # growing allocation of a failing window in pyqbe's parser)
            wait_jit_idle()  # (a compile begun before the window would allocate through it; the counter counts starts)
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

        # (window itself compiles and tiers up: the JIT thread's allocations for it - kept, with its metadata - first)
        for _ in range(3):
            window()
        wait_jit_idle()
        # a leaked box per call would grow every clean window by thousands of blocks; the count is noisy under free
        # threading (frees are deferred), so the smallest clean window of several is the measure
        clean = [w for w in (window() for _ in range(10)) if w is not None]
        assert clean, 'no window without a compile landing in it'
        assert min(clean) < 200, clean


##
# a small fuzzer: random loops over float locals - assignments, copies, constants, branches, division - with calls that
# record their caller's float locals and sometimes rebind one; against the interpreter on inputs that stay floats and
# on ones that deopt (an int, a big int) or raise (None)

_NAMES = ('a', 'b', 'c', 'd', 'e')


def _fuzz_source(seed: int) -> str:
    import random  # noqa: PLC0415

    rng = random.Random(seed)

    def operand() -> str:
        return rng.choice([*_NAMES, 'x', 'x', 'k', f'{rng.uniform(-3, 3):.3f}'])

    def expr(depth: int = 0) -> str:
        if depth >= 2 or rng.random() < 0.4:
            return operand()
        op = rng.choice(['+', '-', '*', '*', '/'])
        lhs, rhs = expr(depth + 1), expr(depth + 1)
        if op == '/':
            rhs = f'({rhs} * {rhs} + 1.0)'  # (never zero for finite floats)
        return f'({lhs} {op} {rhs})'

    def stmt(indent: str) -> list[str]:
        kind = rng.random()
        v = rng.choice(_NAMES)
        if kind < 0.45:
            return [f'{indent}{v} = {expr()}']
        if kind < 0.55:
            return [f'{indent}{v} = {rng.choice(_NAMES)}']
        if kind < 0.65:
            return [f'{indent}{v} = {rng.uniform(-2, 2):.2f}']
        if kind < 0.80:
            return [f'{indent}if {rng.choice(_NAMES)} > {rng.uniform(-1, 1):.2f}:', f'{indent}    {v} = {expr()}']
        if kind < 0.90:
            return [f'{indent}poke({rng.choice(["None", repr(v)])})']
        return [f'{indent}{v} = {v} / 4.0 if {v} > 1e6 or {v} < -1e6 else {v}']

    lines = ['def f(xs, k, poke):']
    # half the locals start from a parameter - an ordinary store, so the frame holds a float a missed write-back would
    # leave stale (from a constant, kept as a double, the slot is still empty: a re-read would bail to the interpreter)
    lines += [f'    {n} = k' if rng.random() < 0.5 else f'    {n} = {rng.uniform(-1, 1):.2f}' for n in _NAMES]
    lines += [line for _ in range(rng.randint(0, 2)) for line in stmt('    ')]
    lines.append('    for x in xs:')
    lines += [line for _ in range(rng.randint(2, 7)) for line in stmt('        ')]
    lines += [line for _ in range(rng.randint(0, 2)) for line in stmt('    ')]
    lines.append(f'    return ({", ".join(_NAMES)})')
    return '\n'.join(lines) + '\n'


def _poker() -> tuple[ta.Callable, list]:
    seen: list = []

    def poke(name):  # noqa: ANN001, ANN202
        frame = sys._getframe(1)  # noqa: SLF001
        seen.append(tuple(repr(frame.f_locals.get(n)) for n in _NAMES))
        if name is not None:
            frame.f_locals[name] = 0.25
    return poke, seen


def _run(fn, xs, k) -> tuple:  # noqa: ANN001
    poke, seen = _poker()
    try:
        out: object = ('ok', repr(fn(xs, k, poke)))
    except Exception as e:  # noqa: BLE001
        out = (type(e).__name__, str(e))
    return out, seen


@pytest.mark.parametrize('seed', range(int(os.environ.get('PAAL_FUZZ_SEEDS', '6')) * 2))
def test_float_locals_fuzz(seed: int) -> None:
    src = _fuzz_source(seed)
    ns: dict = {}
    ref: dict = {}
    exec(compile(src, f'<fl_fuzz_{seed}>', 'exec'), ns)  # noqa: S102
    exec(compile(src, f'<fl_fuzz_{seed}>', 'exec'), ref)  # noqa: S102
    typical = [0.5, 1.25, -0.75, 2.0, 0.1, -1.5]
    poke, _ = _poker()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['f'], typical, 1.5, poke)
        for xs, k in (
                (typical, 1.5), (typical, -0.25), ([], 1.0), ([*typical[:3], 2, *typical[3:]], 1.5),
                ([1.0, 2 ** 70, 3.0], 1.5), ([1.0, None, 3.0], 1.5), (typical, 3), (typical * 4, 0.5),
        ):
            assert _run(ns['f'], xs, k) == _run(ref['f'], xs, k), (src, xs, k)
