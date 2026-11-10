# ruff: noqa: ISC004
"""
A benchmark harness: time hot workloads three ways - the interpreter (ceval), the baseline JIT (dumb 1:1), and the
optimizing JIT (specialized) - to see where we actually stand. It measures the *steady-state* speed of the generated
code, not compile time.

    python -m paal.tools.bench [glue|glue2|game|numeric|all] [workload ...]     (default: glue)

Two suites. `glue` is the scoreboard (docs/37): ordinary object/dispatch code - attribute reads, method calls, dict
lookups, small-function call chains - which is what paal is for. `numeric` is the original set of numeric loops (docs
24-33), kept as a regression check for the unboxing/loop-carry machinery.

Each (workload, mode) runs on a FRESH code object under a FRESH install session, so JIT state never carries between
modes. For each we warm the function to its target tier, then take the min wall-time over several rounds of a tight call
loop (min = least noise). The table prints ns/call and the speedup vs ceval.
"""
import sys
import time
import typing as ta

from .. import get_code_state
from .. import get_compiled_metadata
from .. import install
from .. import shutdown
from ..runtime import _RUNTIME
from ..testing import native_backend
from ..testing import wait_jit_idle
from .bench_game import GAME_WORKLOADS
from .bench_game import Expr
from .bench_real import REAL_WORKLOADS


##


# each workload: source defining `work(arg)`, the arg, and the inner-loop trip count (so all do comparable work/call).
NUMERIC_WORKLOADS: dict[str, tuple[str, ta.Any]] = {
    'int_loop': (
        'def work(n):\n'
        '    s = 0\n'
        '    i = 0\n'
        '    while i < n:\n'
        '        s = s + i * i - 1\n'
        '        i = i + 1\n'
        '    return s\n',
        2000,
    ),
    'float_loop': (
        'def work(n):\n'
        '    s = 0.0\n'
        '    i = 0\n'
        '    while i < n:\n'
        '        s = s + (i * 2.0)\n'
        '        i = i + 1\n'
        '    return s\n',
        2000,
    ),
    'poly_chain': (  # a straight-line int add/sub chain of small values - what unboxed forwarding targets
        'def work(n):\n'
        '    acc = 0\n'
        '    i = 0\n'
        '    while i < n:\n'
        '        a = i - (i - 1) + 2 - 3 + 4 - 5 + 6\n'   # a 7-op add/sub chain, stays compact
        '        acc = acc - acc + a\n'                    # keep acc small (stays compact)
        '        i = i + 1\n'
        '    return acc\n',
        2000,
    ),
    'float_accum': (  # a pure-float carried accumulator (s double, i int) - the float loop-carried target
        'def work(n):\n'
        '    s = 0.0\n'
        '    i = 0\n'
        '    while i < n:\n'
        '        s = s + 2.0 - 0.5\n'   # float add/sub only -> s carried as a double across the back-edge
        '        i = i + 1\n'
        '    return s\n',
        2000,
    ),
    'nested_loop': (  # a nested while-nest: s + i carried across both back-edges, j (inner counter) on the normal path
        'def work(n):\n'
        '    s = 0\n'
        '    i = 0\n'
        '    while i < n:\n'
        '        j = 0\n'
        '        while j < n:\n'
        '            s = s + i - j\n'
        '            j = j + 1\n'
        '        i = i + 1\n'
        '    return s\n',
        60,   # 60*60 = 3600 inner iterations per call; s stays compact
    ),
    'counter_loop': (  # pure add/sub loop-carried counters (i, s stay compact) - the loop-carried unboxing target
        'def work(n):\n'
        '    s = 0\n'
        '    i = 0\n'
        '    while i < n:\n'
        '        s = s + i - 1\n'   # add/sub only, no mul/const-of-a-non-forwarded-op; s kept small by staying near i
        '        i = i + 1\n'
        '    return s\n',
        2000,
    ),
    'method_loop': (
        'class P:\n'
        '    __slots__ = ("x",)\n'
        '    def __init__(self, x): self.x = x\n'
        '    def step(self): return self.x * 3 - 1\n'
        'def work(n):\n'
        '    p = P(3)\n'
        '    s = 0\n'
        '    i = 0\n'
        '    while i < n:\n'
        '        s = s + p.step()\n'
        '        i = i + 1\n'
        '    return s\n',
        2000,
    ),
}


# Shared definitions for the glue suite: plain (managed-dict) classes, a __slots__ class, two classes sharing a method
# name (a bimorphic call site), and a three-deep chain of tiny functions. Each glue `work` iterates 200 items.
_GLUE_PRELUDE = (
    'class Order:\n'
    '    def __init__(self, qty, price, sku):\n'
    '        self.qty = qty\n'
    '        self.price = price\n'
    '        self.sku = sku\n'
    '    def total(self):\n'
    '        return self.qty * self.price\n'
    '    def is_open(self):\n'
    '        return self.qty > 0\n'
    'class Vec:\n'
    '    __slots__ = ("x", "y")\n'
    '    def __init__(self, x, y):\n'
    '        self.x = x\n'
    '        self.y = y\n'
    '    def dot(self, o):\n'
    '        return self.x * o.x + self.y * o.y\n'
    'class Sq:\n'
    '    def __init__(self, s):\n'
    '        self.s = s\n'
    '    def area(self):\n'
    '        return self.s * self.s\n'
    'class Rect:\n'
    '    def __init__(self, w, h):\n'
    '        self.w = w\n'
    '        self.h = h\n'
    '    def area(self):\n'
    '        return self.w * self.h\n'
    'def leaf(x):\n'
    '    return x + 1\n'
    'def mid(x):\n'
    '    return leaf(x) * 2\n'
    'def top(x):\n'
    '    return mid(x) - 3\n'
    'ORDERS = [Order(i % 5, 3, "s%d" % i) for i in range(200)]\n'
    'VECS = [Vec(i, i + 1) for i in range(200)]\n'
    'W = Vec(2, 3)\n'
    'SHAPES = [Sq(i % 7) if i % 2 else Rect(i % 5, 3) for i in range(200)]\n'
    'D = {i: i * 2 for i in range(100)}\n'
    'KEYS = list(range(200))\n'
)


GLUE_WORKLOADS: dict[str, tuple[str, ta.Any]] = {
    'attr_sum': (  # attribute reads on plain instances + in-place add
        _GLUE_PRELUDE +
        'def work(xs):\n'
        '    t = 0\n'
        '    for o in xs:\n'
        '        t += o.qty * o.price\n'
        '    return t\n',
        Expr('ORDERS'),
    ),
    'method_sum': (  # a zero-arg method call on plain instances
        _GLUE_PRELUDE +
        'def work(xs):\n'
        '    t = 0\n'
        '    for o in xs:\n'
        '        t += o.total()\n'
        '    return t\n',
        Expr('ORDERS'),
    ),
    'filter_map': (  # method-call predicate + attribute read + list.append
        _GLUE_PRELUDE +
        'def work(xs):\n'
        '    out = []\n'
        '    for o in xs:\n'
        '        if o.is_open():\n'
        '            out.append(o.sku)\n'
        '    return out\n',
        Expr('ORDERS'),
    ),
    'slots_dot': (  # a one-arg method on a __slots__ class
        _GLUE_PRELUDE +
        'def work(xs):\n'
        '    s = 0\n'
        '    for v in xs:\n'
        '        s = s + v.dot(W)\n'
        '    return s\n',
        Expr('VECS'),
    ),
    'bimorphic': (  # one call site, two receiver classes alternating
        _GLUE_PRELUDE +
        'def work(xs):\n'
        '    s = 0\n'
        '    for sh in xs:\n'
        '        s += sh.area()\n'
        '    return s\n',
        Expr('SHAPES'),
    ),
    'dict_get': (  # a builtin method call + None test
        _GLUE_PRELUDE +
        'def work(ks):\n'
        '    s = 0\n'
        '    for k in ks:\n'
        '        v = D.get(k)\n'
        '        if v is not None:\n'
        '            s += v\n'
        '    return s\n',
        Expr('KEYS'),
    ),
    'call_chain': (  # three nested tiny-function calls per item
        _GLUE_PRELUDE +
        'def work(xs):\n'
        '    s = 0\n'
        '    for i in range(len(xs)):\n'
        '        s += top(i)\n'
        '    return s\n',
        Expr('ORDERS'),
    ),
}


# A second glue suite (docs/43): the everyday shapes the first one leaves out - building objects (class instantiation,
# attribute writes in __init__), keyword calls, f-strings, dict iteration, isinstance/len checks, exceptions as control
# flow, string methods, attribute updates.
_GLUE2_PRELUDE = _GLUE_PRELUDE + (
    'def scaled(x, *, by=1):\n'
    '    return x * by\n'
    'class Counter:\n'
    '    def __init__(self):\n'
    '        self.n = 0\n'
    'C = Counter()\n'
    'WORDS = ["  Alpha%d " % i for i in range(200)]\n'
    'MIXED = [i if i % 3 else str(i) for i in range(200)]\n'
    'SPARSE = {i: i for i in range(0, 200, 2)}\n'
)

GLUE2_WORKLOADS: dict[str, tuple[str, ta.Any]] = {
    'make_objects': (  # class instantiation: CALL on a class, __init__ with three attribute writes
        _GLUE2_PRELUDE +
        'def work(xs):\n'
        '    out = []\n'
        '    for i in range(len(xs)):\n'
        '        out.append(Order(i, 3, "s"))\n'
        '    return len(out)\n',
        Expr('ORDERS'),
    ),
    'kw_calls': (  # a keyword-argument call per item
        _GLUE2_PRELUDE +
        'def work(xs):\n'
        '    s = 0\n'
        '    for i in range(len(xs)):\n'
        '        s += scaled(i, by=2)\n'
        '    return s\n',
        Expr('ORDERS'),
    ),
    'fstrings': (  # attribute reads formatted into a string
        _GLUE2_PRELUDE +
        'def work(xs):\n'
        '    n = 0\n'
        '    for o in xs:\n'
        '        n += len(f"{o.sku}:{o.qty}")\n'
        '    return n\n',
        Expr('ORDERS'),
    ),
    'dict_items': (  # iterating a dict's items, tuple unpacking
        _GLUE2_PRELUDE +
        'def work(d):\n'
        '    t = 0\n'
        '    for k, v in d.items():\n'
        '        t += k * v\n'
        '    return t\n',
        Expr('D'),
    ),
    'type_checks': (  # isinstance / len branching over mixed values
        _GLUE2_PRELUDE +
        'def work(xs):\n'
        '    n = 0\n'
        '    for x in xs:\n'
        '        if isinstance(x, str) and len(x) > 1:\n'
        '            n += 1\n'
        '        elif isinstance(x, int):\n'
        '            n += 2\n'
        '    return n\n',
        Expr('MIXED'),
    ),
    'try_except': (  # a KeyError as control flow on half the lookups
        _GLUE2_PRELUDE +
        'def work(ks):\n'
        '    n = 0\n'
        '    for k in ks:\n'
        '        try:\n'
        '            n += SPARSE[k]\n'
        '        except KeyError:\n'
        '            n -= 1\n'
        '    return n\n',
        Expr('KEYS'),
    ),
    'str_methods': (  # chained string methods
        _GLUE2_PRELUDE +
        'def work(ws):\n'
        '    n = 0\n'
        '    for w in ws:\n'
        '        if w.strip().lower().startswith("alpha1"):\n'
        '            n += 1\n'
        '    return n\n',
        Expr('WORDS'),
    ),
    'attr_update': (  # read-modify-write of an attribute
        _GLUE2_PRELUDE +
        'def work(xs):\n'
        '    c = C\n'
        '    for x in xs:\n'
        '        c.n = c.n + 1\n'
        '    return c.n\n',
        Expr('ORDERS'),
    ),
}


SUITES: dict[str, dict[str, tuple[str, ta.Any]]] = {
    'glue': GLUE_WORKLOADS,
    'glue2': GLUE2_WORKLOADS,
    'game': GAME_WORKLOADS,
    'numeric': NUMERIC_WORKLOADS,
    'real': REAL_WORKLOADS,  # (needs the omcore dev dependency; not in 'all')
    'all': {**GLUE_WORKLOADS, **GLUE2_WORKLOADS, **GAME_WORKLOADS, **NUMERIC_WORKLOADS},
}


def _make(src: str, arg: ta.Any) -> tuple[ta.Callable[[ta.Any], ta.Any], ta.Any]:
    ns: dict = {}
    exec(src, ns)  # noqa: S102
    if isinstance(arg, Expr):
        arg = eval(arg, ns)  # noqa: S307
    return ns['work'], arg


def _wait(fn: ta.Callable, *, kind: str | None, arg: ta.Any, deadline_s: float = 60.0, pending_s: float = 10.0) -> None:
    # warm the function until it reaches READY and, if kind is given, that metadata kind (e.g. 'optimized').
    end = time.monotonic() + deadline_s
    pending_since: float | None = None
    while time.monotonic() < end:
        for _ in range(20):
            fn(arg)
        state = get_code_state(fn)['state']
        if state == 'FAILED':
            raise RuntimeError(f'{fn} failed to compile')
        md = get_compiled_metadata(fn)
        if state == 'READY' and (kind is None or (md is not None and md.get('kind') == kind)):
            # steady state only: an optimized compile whose inline callee had not recorded yet re-tiers once more
            # (inline_pending, docs/33) - keep warming until that settles, or the measurement races the recompile. The
            # re-tier is bounded (it never re-arms), so a flag still set after `pending_s` is the steady state.
            if md is None or not md.get('inline_pending'):
                return
            now = time.monotonic()
            if pending_since is None:
                pending_since = now
            elif now - pending_since > pending_s:
                return
        time.sleep(0.01)
    md = get_compiled_metadata(fn)
    seen = {k: md.get(k) for k in ('kind', 'inline_pending')} if md else None
    raise RuntimeError(f'{fn} never reached state=READY kind={kind}: state={get_code_state(fn)}, metadata={seen}')


def _settle(
        fn: ta.Callable,
        arg: ta.Any,
        *,
        batch: int = 100,
        patience: int = 8,
        min_s: float = 1.0,
        max_s: float = 6.0,
) -> None:
    # Run for at least `min_s`, then until the per-call time stops improving (`patience` consecutive batches without
    # beating the best by 2%). This is CPU frequency ramp-up, not JIT warm-up: under a power-saving governor (schedutil
    # here) a core that has been idle - the tier-up wait sleeps between polls - runs ~2x slower for its first ~50 ms of
    # load, boosting in flat steps (docs/40). The minimum carries the measurement past those plateaus, which a patience
    # test alone would stop on. Applied to every column alike.
    start = time.monotonic()
    end = start + max_s
    best = float('inf')
    stale = 0
    batch = _calls_for(fn, arg, batch, 0.02)
    while (stale < patience or time.monotonic() - start < min_s) and time.monotonic() < end:
        t0 = time.perf_counter()
        for _ in range(batch):
            fn(arg)
        dt = time.perf_counter() - t0
        if dt < best * 0.98:
            best = dt
            stale = 0
        else:
            stale += 1


def _calls_for(fn: ta.Callable, arg: ta.Any, most: int, budget_s: float) -> int:
    # how many calls fit in about `budget_s` (at most `most`): the glue workloads keep their fixed counts, a
    # milliseconds-long program (the game suite, docs/45) runs a handful per round instead of hundreds
    t0 = time.perf_counter()
    fn(arg)
    one = time.perf_counter() - t0
    return max(1, min(most, int(budget_s / max(one, 1e-9))))


def _time_call(fn: ta.Callable, arg: ta.Any, *, rounds: int = 7, calls: int = 200) -> float:
    # ns per call: min over `rounds` of a tight `calls`-call loop (fewer calls for a slow workload).
    calls = _calls_for(fn, arg, calls, 0.05)
    best = float('inf')
    for _ in range(rounds):
        t0 = time.perf_counter()
        for _ in range(calls):
            fn(arg)
        best = min(best, time.perf_counter() - t0)
    return best / calls * 1e9


# each workload's result in the interpreter: every JIT column's must equal it (a bench run is a differential test too)
_EXPECTED: dict[str, ta.Any] = {}


def _bench_ceval(workloads: ta.Mapping[str, tuple[str, ta.Any]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for name, (src, arg) in workloads.items():
        fn, a = _make(src, arg)
        first, second = fn(a), fn(a)
        if first == second:  # (a workload that keeps state across calls - attr_update's counter - is not checked)
            _EXPECTED[name] = first
        _settle(fn, a)
        out[name] = _time_call(fn, a)
    return out


def _bench_jit(
        workloads: ta.Mapping[str, tuple[str, ta.Any]],
        kind: str | None,
        **install_kwargs: ta.Any,
) -> dict[str, float]:
    out: dict[str, float] = {}
    # each program's namespace is built before the JIT is on: building it - a @dataclass decorator, say - runs a pile of
    # stdlib code once, which at threshold=1 would queue every function of it ahead of the workload's own
    made = {name: _make(src, arg) for name, (src, arg) in workloads.items()}
    install(threshold=1, **install_kwargs)
    try:
        for name, (fn, a) in made.items():
            _wait(fn, kind=kind, arg=a)
            # Measure with nothing compiling: the timing helpers themselves are queued on first use (threshold=1), and
            # a concurrent compile's allocation drives stop-the-world GC pauses into the timed thread - which inflated
            # every JIT column before this (docs/40). Run the helper once, then wait for the JIT thread to go idle.
            _time_call(fn, a, rounds=1, calls=1)
            _settle(fn, a)
            wait_jit_idle()
            # ... and until a whole settle pass compiles nothing: `work` being optimized no longer means its callees
            # are - their tier-ups need their own native calls after their (now later) first compiles (docs/50)
            for _ in range(20):
                before = _RUNTIME.compiles
                _settle(fn, a)
                wait_jit_idle()
                if _RUNTIME.compiles == before:
                    break
            out[name] = _time_call(fn, a)
            if name in _EXPECTED and (got := fn(a)) != _EXPECTED[name]:
                raise AssertionError(f'{name}: the JIT gave {got!r}, the interpreter {_EXPECTED[name]!r}')
    finally:
        shutdown()
    return out


def main(argv: ta.Sequence[str] | None = None) -> None:
    if not native_backend():
        print('no native backend for this arch; JIT modes unavailable')
        return

    args = list(sys.argv[1:] if argv is None else argv)
    suite = args[0] if args else 'glue'
    if suite not in SUITES or not set(args[1:]) <= set(SUITES[suite]):
        raise SystemExit(f'usage: python -m paal.tools.bench [{"|".join(SUITES)}] [workload ...]')
    workloads = SUITES[suite]
    if args[1:]:  # just these workloads
        workloads = {name: w for name, w in workloads.items() if name in args[1:]}

    ceval = _bench_ceval(workloads)
    baseline = _bench_jit(workloads, kind='baseline')
    opto = _bench_jit(workloads, kind='optimized', specialize=True)

    print(f'{"workload":14} {"ceval ns":>12} {"baseline ns":>14} {"opto ns":>12} '
          f'{"base/ceval":>12} {"opto/ceval":>12}')
    print('-' * 82)
    for name in workloads:
        c, b, o = ceval[name], baseline[name], opto[name]
        print(f'{name:14} {c:12.0f} {b:14.0f} {o:12.0f} {b / c:11.2f}x {o / c:11.2f}x')
    print('\n(ratios < 1.00x mean faster than the interpreter)')


if __name__ == '__main__':
    main()
