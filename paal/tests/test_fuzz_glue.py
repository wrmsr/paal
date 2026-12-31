"""
A differential fuzz of glue code (docs/43): seeded random functions built from the shapes the optimizing tier
specializes - attribute reads and writes on ordinary and __slots__ instances, zero- and one-argument methods over one
or two receiver classes, global, keyword and default-argument calls, instantiation, C calls, iteration over lists,
tuples and ranges, tuple unpacking, truth tests, dict lookups, try/except, f-strings, mixed-size arithmetic. Each
function runs in the interpreter, is driven to the optimizing tier on typical inputs, then must agree with the
interpreter on typical AND atypical inputs (other classes, missing attributes, big ints, floats, None): values, and
exception types and messages. Inputs are rebuilt for every run, since the functions mutate them.
"""
import dataclasses
import os
import random
import threading
import time
import types
import typing as ta

import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


# seeds per run; a wider sweep is a test-suite switch: PAAL_FUZZ_SEEDS=200 pytest paal/tests/test_fuzz_glue.py
_SEEDS = int(os.environ.get('PAAL_FUZZ_SEEDS', '6'))


class _NT(ta.NamedTuple):
    # constructed directly at a planned call site, its fields read by index (docs/45)
    a: object
    b: object


@dataclasses.dataclass(frozen=True)
class _FD:
    # a frozen dataclass constructed directly (docs/45)
    x: object
    y: object = 0


def _namespace() -> dict:
    # a program's namespace: the records are made here, not by its source - a class decorator run inside a JIT session
    # queues the whole dataclasses machinery ahead of the program at threshold=1
    return {'NT': _NT, 'FD': _FD}


_PRELUDE = """
class Box:
    def __init__(self, v, w=1):
        self.v = v
        self.w = w
        self.tag = 'box'
    def get(self):
        return self.v
    def scaled(self, k):
        return self.v * k

class Pt:
    __slots__ = ('v', 'w', 'tag')
    def __init__(self, v, w=2):
        self.v = v
        self.w = w
        self.tag = 'pt'
    def get(self):
        return self.v + 1
    def scaled(self, k):
        return self.v * k + self.w

class Odd:
    tag = 'odd'
    def __init__(self, v):
        self.v = v
    @property
    def w(self):
        return 7
    def get(self):
        return 'odd'
    def scaled(self, k):
        return [k]

def leaf(x):
    return x + 1

def pair(a, b=3):
    return a - b

K1 = 1


def lf(x):
    return x + K1

def md(x):
    return lf(x) * 2

def tp(x):
    # a chain inlined whole (docs/44): bodies reading globals, calls inside inlined bodies
    return md(x) - 3

def ret(o):
    return o

def wrap(o):
    return ret(o)

def attrsum(o):
    return o.v + K1

def via(o):
    return attrsum(o) * 2

def kw(a, *, scale=2):
    return a * scale

def raises(x):
    if x % 3 == 0:
        raise KeyError(x)
    return x

class Ctx:
    def __init__(self, log):
        self.log = log
    def __enter__(self):
        self.log.append('in')
        return self
    def __exit__(self, t, v, tb):
        self.log.append('out')
        return t is KeyError

G = 0

D = {i: i * i for i in range(0, 40, 3)}

def gen(n):
    # a generator (the interpreter runs it) that calls jitted code and raises through it
    for k in range(n):
        yield leaf(k)
    if n == 4:
        raise ValueError(n)

def fact(n):
    return 1 if n <= 1 else n * fact(n - 1)

def bounce(n):
    # recursion through a generator and back: jitted -> interpreted -> jitted
    if n <= 0:
        raise KeyError('bottom')
    return sum(bounce_gen(n))

def bounce_gen(n):
    yield n
    try:
        yield bounce(n - 1)
    except KeyError:
        yield -1

import gc as _gc
FIN = [0]

class Fin:
    # a finalizer that runs wherever its object's last reference is closed: it rebinds globals (cached global loads
    # miss and refill) and now and then collects
    def __repr__(self):
        return 'Fin'  # (formatted into results: no address)
    def __del__(self):
        global G, K1
        FIN[0] += 1
        G = G + 1
        K1 = 1  # (a store into a global an inlined body reads)
        if FIN[0] % 5000 == 0:  # (a collection stops the world - JIT thread included: keep them rare)
            _gc.collect()
"""

# statement templates: {o} is the loop's current object, {i} its index; `acc` is the result list
_STMTS = [
    'acc.append({o}.v)',
    'acc.append({o}.w + {i})',
    '{o}.w = {i} * 2',
    '{o}.v = {o}.v + 1',
    'acc.append({o}.get())',
    'acc.append({o}.scaled({i}))',
    'acc.append(leaf({i}))',
    'acc.append(pair({i}))',
    'acc.append(pair({i}, b={i}))',
    'acc.append(kw({i}, scale=3))',
    'acc.append(Box({i}).v)',
    'acc.append(Pt({i}, w={i}).w)',
    'acc.append(isinstance({o}, Box))',
    'acc.append(len(acc) > {i})',
    'acc.append(D.get({i}))',
    'acc.append(1 if {o}.v else 0)',
    'acc.append(f"{{{o}.tag}}:{{{i}}}")',
    'acc.append(sum(t for t in range({i} % 5)))',
    'a, b = ({i}, {o}.w)\n        acc.append(a * b)',
    'for z in ({i}, {i} + 1):\n            acc.append(z)',
    'try:\n            acc.append(D[{i}])\n        except KeyError:\n            acc.append(-1)',
    'try:\n            acc.append({o}.missing)\n        except AttributeError as e:\n            acc.append(str(e))',
    'acc.append({o}.v * 10 ** 20 + {i})',
    'acc.append({o}.v / 2 if isinstance({o}.v, int) else None)',
    'with Ctx(acc):\n            acc.append(raises({i}))',
    'try:\n            acc.append(raises({i}))\n        finally:\n            acc.append("f")',
    'try:\n            acc.append(raises({i}))\n        except KeyError as e:\n            acc.append(e.args)',
    'acc.append([t * 2 for t in range({i} % 4)])',
    'acc.append((lambda q: q + {i})(3))',
    'global G\n        G = G + 1\n        acc.append(G > 0)',
    'k = 0\n        while k < {i} % 3:\n            k = k + 1\n        acc.append(k)',
    'd = {{}}\n        d[{i}] = {o}.v\n        acc.append(d.get({i}))',
    'acc.append(acc[-2:])',
    'acc.append({o}.v if {o}.v and {i} else -{i})',
    'acc.append(isinstance({o}, (Box, Pt)) or {i} > 3)',
    'try:\n            del {o}.w\n            acc.append(1)\n        except AttributeError:\n            acc.append(0)',
    'acc.append(Box({i}, w={i}).scaled(2))',
    'acc.append(len([Fin(), {i}]))',
    'acc.append(leaf(len((Fin(), Fin()))) + {i})',
    'f = Fin()\n        acc.append({o}.v)\n        del f',
    '{o}.tag = Fin() if {i} % 2 else {o}.tag',
    'acc.append(list(gen({i} % 4)))',
    'try:\n            acc.append(sum(gen({i} % 5)))\n        except ValueError as e:\n            acc.append(e.args)',
    'g = gen(3)\n        acc.append(next(g))\n        acc.append(next(g, None))',
    'acc.append(fact({i} % 12))',
    'acc.append(bounce({i} % 5))',
    'acc.append(tp({i}))',
    'acc.append(wrap([{i}]))',
    'acc.append(wrap({o}) is {o})',
    'acc.append(via({o}))',
    'acc.append(NT({i}, {o}.v).b)',
    'acc.append(NT({o}.v, {i}))',
    'acc.append(FD({i}, {o}.v).y)',
    'acc.append(FD({o}.v, [{i}]))',
]


def _program(rng: random.Random, name: str) -> str:
    body = rng.sample(_STMTS, rng.randint(3, 7))
    lines = [f'def {name}(xs):', '    acc = []', '    for i, o in enumerate(xs):']
    for stmt in body:
        lines.append('        ' + stmt.format(o='o', i='i'))
    lines.append('    return acc')
    return '\n'.join(lines) + '\n'


def _typical(ns: dict, rng: random.Random) -> list:
    return [ns['Box'](rng.randint(0, 50)) if k % 2 else ns['Pt'](rng.randint(0, 50)) for k in range(12)]


def _atypical(ns: dict, rng: random.Random) -> list:
    out = _typical(ns, rng)
    odd = [
        ns['Odd'](rng.randint(0, 5)),
        ns['Box'](10 ** 25),
        ns['Box'](2.5),
        ns['Pt'](None),
        ns['Box']('s'),
    ]
    for item in odd:
        out.insert(rng.randrange(len(out) + 1), item)
    return out


# CPython 3.15's adaptive `BINARY_OP_EXTEND` (`str.__mul__` -> `PyLong_AsSsize_t`) vs generic `PyNumber_Multiply`
# (`PyNumber_AsSsize_t`) emit two different OverflowError messages for the same `str * big_int` operation depending on
# whether the inline cache counter specialized before the call. Normalize both so differential comparison stays exact.
_SSIZE_OVERFLOW_MSGS = frozenset({
    'Python int too large to convert to C ssize_t',
    "cannot fit 'int' into an index-sized integer",
})


def _outcome(fn: types.FunctionType, xs: list) -> tuple:
    try:
        return 'ok', repr(fn(xs))
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if isinstance(e, OverflowError) and msg in _SSIZE_OVERFLOW_MSGS:
            msg = '<ssize_t overflow>'
        return 'raised', type(e).__name__, msg


@pytest.mark.parametrize('seed', range(_SEEDS))
def test_glue_fuzz_matches_the_interpreter(seed: int) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    rng = random.Random(20261109 + seed)
    names = [f'f{k}' for k in range(5)]
    src = _PRELUDE + ''.join(_program(rng, n) for n in names)

    def fresh() -> dict:
        ns: dict = _namespace()
        exec(compile(src, f'<glue-fuzz-{seed}>', 'exec'), ns)  # noqa: S102
        return ns

    data_seeds = [rng.randrange(1 << 30) for _ in range(4)]

    def inputs(ns: dict) -> list[list]:
        return [
            _typical(ns, random.Random(data_seeds[0])),
            _typical(ns, random.Random(data_seeds[1])),
            _atypical(ns, random.Random(data_seeds[2])),
            _atypical(ns, random.Random(data_seeds[3])),
        ]

    ref = fresh()
    expected = {n: [_outcome(ref[n], xs) for xs in inputs(ref)] for n in names}

    def jitted() -> dict:
        ns = fresh()
        for n in names:
            fn = ns[n]
            _outcome(fn, _typical(ns, random.Random(data_seeds[0])))
            assert wait_compiled(fn) == 'READY', (n, src)
            drive_to_optimized(fn, _typical(ns, random.Random(data_seeds[1])))
        return {n: [_outcome(ns[n], xs) for xs in inputs(ns)] for n in names}

    with jit_session(threshold=1):
        if seed % 2:
            # odd seeds run the jitted side on a worker thread: a non-main thread has its own copy of the bytecode,
            # which native frames and their deopts must use (docs/43)
            box: list = []
            worker = threading.Thread(target=lambda: box.append(jitted()))
            worker.start()
            worker.join()
            assert box, 'the worker thread failed'
            got = box[0]
        else:
            got = jitted()

    mismatches = {n: (expected[n], got[n]) for n in names if expected[n] != got[n]}
    assert not mismatches, (src, mismatches)


@pytest.mark.parametrize('seed', range(3))
def test_glue_fuzz_under_threads(seed: int) -> None:
    # The same generated functions, compiled, run by four threads at once over SHARED inputs they mutate: results race
    # by design, so only crashes and refcount damage count - every exception must be an ordinary one.
    if not native_backend():
        pytest.skip('no native backend for this arch')
    rng = random.Random(77 + seed)
    names = [f'f{k}' for k in range(4)]
    src = _PRELUDE + ''.join(_program(rng, n) for n in names)
    ns: dict = _namespace()
    with jit_session(threshold=1):
        exec(compile(src, f'<glue-fuzz-threads-{seed}>', 'exec'), ns)  # noqa: S102
        shared = [_typical(ns, random.Random(seed)), _atypical(ns, random.Random(seed + 1))]
        for n in names:
            _outcome(ns[n], _typical(ns, random.Random(3)))
            assert wait_compiled(ns[n]) == 'READY'
            drive_to_optimized(ns[n], _typical(ns, random.Random(4)))
        stop = threading.Event()
        unexpected: list = []

        def worker(k: int) -> None:
            local = random.Random(k)
            while not stop.is_set():
                fn = ns[local.choice(names)]
                try:
                    fn(local.choice(shared))
                except (AttributeError, TypeError, KeyError, ValueError, ZeroDivisionError, OverflowError):
                    pass
                except Exception as e:  # noqa: BLE001
                    unexpected.append(repr(e))

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
        for t in threads:
            t.start()
        time.sleep(1.0)
        stop.set()
        for t in threads:
            t.join()
    assert not unexpected, unexpected[:5]


@pytest.mark.parametrize('seed', range(3))
def test_glue_fuzz_under_chaos(seed: int) -> None:
    # The threaded fuzz plus a thread that keeps invalidating what the compiled code assumed: a monitoring tool toggling
    # events (every running jitted frame deopts at its next check), collections, a method swapped on a class and back,
    # globals added and removed (cached global loads miss and refill). Only crashes and unexpected exceptions count.
    if not native_backend():
        pytest.skip('no native backend for this arch')
    import gc  # noqa: PLC0415
    import sys  # noqa: PLC0415

    rng = random.Random(4242 + seed)
    names = [f'f{k}' for k in range(4)]
    src = _PRELUDE + ''.join(_program(rng, n) for n in names)
    ns: dict = _namespace()
    mon = sys.monitoring
    tool = 4
    with jit_session(threshold=1):
        exec(compile(src, f'<glue-fuzz-chaos-{seed}>', 'exec'), ns)  # noqa: S102
        shared = [_typical(ns, random.Random(seed)), _atypical(ns, random.Random(seed + 1))]
        for n in names:
            _outcome(ns[n], _typical(ns, random.Random(3)))
            assert wait_compiled(ns[n]) == 'READY'
            drive_to_optimized(ns[n], _typical(ns, random.Random(4)))
        stop = threading.Event()
        unexpected: list = []
        original_get = ns['Box'].get
        original_lf = ns['lf']
        original_fd_init = ns['FD'].__init__

        def swapped_fd_init(self: ta.Any, x: object, y: object = 0) -> None:
            object.__setattr__(self, 'x', y)
            object.__setattr__(self, 'y', x)

        def worker(k: int) -> None:
            local = random.Random(k)
            while not stop.is_set():
                fn = ns[local.choice(names)]
                try:
                    fn(local.choice(shared))
                except (AttributeError, TypeError, KeyError, ValueError, ZeroDivisionError, NameError, OverflowError):
                    pass
                except Exception as e:  # noqa: BLE001
                    unexpected.append(repr(e))

        def chaos() -> None:
            local = random.Random(seed)
            mon.use_tool_id(tool, 'paal-fuzz-chaos')
            try:
                while not stop.is_set():
                    r = local.random()
                    if r < 0.25:
                        mon.set_events(tool, mon.events.PY_START)
                        time.sleep(0.002)
                        mon.set_events(tool, 0)
                    elif r < 0.45:
                        gc.collect()
                    elif r < 0.65:
                        ns['Box'].get = lambda self: 'swapped'
                        time.sleep(0.002)
                        ns['Box'].get = original_get
                    elif r < 0.75:
                        ns[f'junk{local.randrange(50)}'] = r
                        ns.pop(f'junk{local.randrange(50)}', None)
                    elif r < 0.80:  # a global an inlined chain calls, rebound and back
                        ns['lf'] = lambda x: x + 1
                        time.sleep(0.002)
                        ns['lf'] = original_lf
                    elif r < 0.85:  # a directly constructed class's __init__ replaced and back
                        ns['FD'].__init__ = swapped_fd_init
                        time.sleep(0.002)
                        ns['FD'].__init__ = original_fd_init
                    else:
                        time.sleep(0.001)
            finally:
                mon.set_events(tool, 0)
                mon.free_tool_id(tool)

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)] + [threading.Thread(target=chaos)]
        for t in threads:
            t.start()
        time.sleep(1.5)
        stop.set()
        for t in threads:
            t.join()
    assert not unexpected, unexpected[:5]


# Carried loops (docs/44): accumulator loops whose bodies stay within what loop carry admits - int arithmetic, compares,
# cached global and attribute reads, inlined (nested) calls - over every kind of iterator, so the FOR_ITER header's
# inline paths, its spilled generic path and every flush edge run; then fed what deopts them mid-loop.
_LOOP_PRELUDE = """
K = 3

class Q:
    def __init__(self, q):
        self.q = q

def leaf(x):
    return x + 1

def mid(x):
    return leaf(x) * 2

def gen(xs):
    for x in xs:
        yield x

def rebind(xs):
    # rebinds its caller's accumulator through f_locals, mid-loop and as it ends
    for k, x in enumerate(xs):
        if k == 3:
            sys._getframe(1).f_locals['s'] = 100
        yield x
    sys._getframe(1).f_locals['t'] = -5
"""

_LOOP_ITERS = ['xs', 'tuple(xs)', 'range(len(xs))', 'gen(xs)', 'iter(xs)', 'reversed(xs)', 'rebind(xs)']

_LOOP_STMTS = [
    's += x',
    's = s + x * K',
    't = t - x',
    't += K',
    's = s * 2',
    'if x > 5:\n            s += 1',
    'if t < s:\n            t = t + 1\n        else:\n            t = t - 2',
    's += leaf(x)',
    't += mid(x)',
    's += QS[x % 4].q',
]


def _loop_program(rng: random.Random, name: str) -> str:
    lines = [f'def {name}(xs):', '    s = 0', '    t = 0', f'    for x in {rng.choice(_LOOP_ITERS)}:']
    lines += ['        ' + stmt for stmt in rng.sample(_LOOP_STMTS, rng.randint(1, 4))]
    lines.append('    return s, t')
    return '\n'.join(lines) + '\n'


@pytest.mark.parametrize('seed', range(_SEEDS))
def test_carried_loop_fuzz_matches_the_interpreter(seed: int) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    import sys  # noqa: PLC0415

    rng = random.Random(4400 + seed)
    names = [f'g{k}' for k in range(6)]
    src = _LOOP_PRELUDE + 'QS = [Q(0), Q(1), Q(2), Q(3)]\n' + ''.join(_loop_program(rng, n) for n in names)
    typical = [rng.randrange(10) for _ in range(30)]
    inputs: list[list] = [
        typical,
        [],
        [rng.randrange(10) for _ in range(5)],
        [*typical[:10], 2 ** 40, *typical[10:]],     # leaves the compact range mid-loop
        [*typical[:7], 2.5, *typical[7:]],           # a float mid-loop
        [*typical[:5], None],                        # a TypeError mid-loop
        [True, False, *typical[:9]],                 # bools are ints, but not exact ones
    ]

    def fresh() -> dict:
        ns: dict = {'sys': sys}
        exec(compile(src, f'<loop-fuzz-{seed}>', 'exec'), ns)  # noqa: S102
        return ns

    ref = fresh()
    expected = {n: [_outcome(ref[n], xs) for xs in inputs] for n in names}
    ns = fresh()
    with jit_session(threshold=1):
        for fn in (ns['leaf'], ns['mid']):
            for _ in range(50):
                fn(3)
        for n in names:
            for _ in range(20):
                _outcome(ns[n], typical)
            drive_to_optimized(ns[n], typical)
        got = {n: [_outcome(ns[n], xs) for xs in inputs] for n in names}
        ns['K'] = ref['K'] = 7  # a global the bodies read, rebound
        expected2 = {n: [_outcome(ref[n], xs) for xs in inputs[:3]] for n in names}
        got2 = {n: [_outcome(ns[n], xs) for xs in inputs[:3]] for n in names}

    mismatches = {n: (expected[n], got[n]) for n in names if expected[n] != got[n]}
    mismatches |= {n + "'": (expected2[n], got2[n]) for n in names if expected2[n] != got2[n]}
    assert not mismatches, (src, mismatches)
