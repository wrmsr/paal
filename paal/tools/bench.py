"""
A benchmark harness: time hot workloads three ways - the interpreter (ceval), the baseline JIT (dumb 1:1), and the
optimizing JIT (specialized) - to see where we actually stand. It measures the *steady-state* speed of the generated
code, not compile time.

    python -m paal.tools.bench

Each (workload, mode) runs on a FRESH code object under a FRESH install session, so JIT state never carries between
modes. For each we warm the function to its target tier, then take the min wall-time over several rounds of a tight call
loop (min = least noise). The table prints ns/call and the speedup vs ceval.
"""
import time
import typing as ta

from .. import get_code_state
from .. import get_compiled_metadata
from .. import install
from .. import shutdown
from ..testing import native_backend


##


# each workload: source defining `work(arg)`, the arg, and the inner-loop trip count (so all do comparable work/call).
WORKLOADS: dict[str, tuple[str, ta.Any]] = {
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


def _make(src: str) -> ta.Callable[[int], ta.Any]:
    ns: dict = {}
    exec(src, ns)  # noqa: S102
    return ns['work']


def _wait(fn: ta.Callable, *, kind: str | None, arg: ta.Any, deadline_s: float = 15.0) -> None:
    # warm the function until it reaches READY and, if kind is given, that metadata kind (e.g. 'optimized').
    end = time.monotonic() + deadline_s
    while time.monotonic() < end:
        for _ in range(20):
            fn(arg)
        state = get_code_state(fn)['state']
        if state == 'FAILED':
            raise RuntimeError(f'{fn} failed to compile')
        md = get_compiled_metadata(fn)
        if state == 'READY' and (kind is None or (md is not None and md.get('kind') == kind)):
            # steady state only: an optimized compile whose inline callee had not recorded yet re-tiers once more
            # (inline_pending, docs/33) - keep warming until that settles, or the measurement races the recompile.
            if md is None or not md.get('inline_pending'):
                return
        time.sleep(0.01)
    raise RuntimeError(f'{fn} never reached state=READY kind={kind}')


def _time_call(fn: ta.Callable, arg: ta.Any, *, rounds: int = 7, calls: int = 200) -> float:
    # ns per call: min over `rounds` of a tight `calls`-call loop.
    best = float('inf')
    for _ in range(rounds):
        t0 = time.perf_counter()
        for _ in range(calls):
            fn(arg)
        best = min(best, time.perf_counter() - t0)
    return best / calls * 1e9


def _bench_ceval() -> dict[str, float]:
    return {name: _time_call(_make(src), arg) for name, (src, arg) in WORKLOADS.items()}


def _bench_jit(kind: str | None, **install_kwargs: ta.Any) -> dict[str, float]:
    out: dict[str, float] = {}
    install(threshold=1, **install_kwargs)
    try:
        for name, (src, arg) in WORKLOADS.items():
            fn = _make(src)
            _wait(fn, kind=kind, arg=arg)
            out[name] = _time_call(fn, arg)
    finally:
        shutdown()
    return out


def main() -> None:
    if not native_backend():
        print('no native backend for this arch; JIT modes unavailable')
        return

    ceval = _bench_ceval()
    baseline = _bench_jit(kind='baseline')
    opto = _bench_jit(kind='optimized', specialize=True)

    print(f'{"workload":14} {"ceval ns":>12} {"baseline ns":>14} {"opto ns":>12} '
          f'{"base/ceval":>12} {"opto/ceval":>12}')
    print('-' * 82)
    for name in WORKLOADS:
        c, b, o = ceval[name], baseline[name], opto[name]
        print(f'{name:14} {c:12.0f} {b:14.0f} {o:12.0f} {b / c:11.2f}x {o / c:11.2f}x')
    print('\n(ratios < 1.00x mean faster than the interpreter)')


if __name__ == '__main__':
    main()
