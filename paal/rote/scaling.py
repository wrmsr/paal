"""
One small function called from N threads at once: what a call costs each of them, under the interpreter, under the
engine, and under the engine with the runtime's recompile counter armed (docs/66).

    python -m paal.rote.scaling              1, 8 and 24 threads
    python -m paal.rote.scaling 1 4 16 48    those

The third column is what the second is kept from being. An armed counter makes every native entry of the function
count itself - a store to the code state all its threads share - so the engine arms it only where the code has reason
to ask for a look (paal.rote.site, `_request_look`), and a function that has settled runs with it off. The tool
checks that it is: the settled function's entries must go uncounted.
"""
import sys
import threading
import time
import typing as ta

from .. import _rt
from .. import get_code_state
from .. import install
from .. import shutdown
from ..testing import wait_jit_idle


##


_SOURCE = """
def leaf(x):
    return x

def work(n):
    t = 0
    for i in range(n):
        t += leaf(i)
    return t
"""

_CALLS = 1000  # of leaf, per call of work

_FAR = 1 << 40  # entries: a counter armed this far ahead counts, and never fires


def _per_call(work: ta.Callable[[int], int], threads: int, reps: int) -> float:
    """ns per call of leaf, averaged over `threads` threads each calling work `reps` times, started together."""

    out = [0.0] * threads
    barrier = threading.Barrier(threads)

    def run(i: int) -> None:
        for _ in range(30):
            work(_CALLS)  # (this thread's copy of the bytecode, specialized)
        barrier.wait()
        t = time.perf_counter()
        for _ in range(reps):
            work(_CALLS)
        out[i] = (time.perf_counter() - t) / reps / _CALLS * 1e9

    ts = [threading.Thread(target=run, args=(i,)) for i in range(threads)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return sum(out) / threads


def _best(work: ta.Callable[[int], int], threads: int, reps: int = 2000, of: int = 3) -> float:
    return min(_per_call(work, threads, reps) for _ in range(of))


def _main(argv: ta.Sequence[str]) -> None:
    counts = [int(a) for a in argv] or [1, 8, 24]
    ns: dict[str, ta.Any] = {}
    exec(compile(_SOURCE, '<rote-scaling>', 'exec'), ns)  # noqa: S102
    leaf, work = ns['leaf'], ns['work']

    for _ in range(50):
        work(_CALLS)
    ceval = {k: _best(work, k) for k in counts}

    install(threshold=4, engine='rote')
    try:
        for _ in range(6):
            for _ in range(300):
                work(_CALLS)
            wait_jit_idle()

        rows = []
        for k in counts:
            _per_call(work, k, 300)  # (new threads: their exits, and the looks those ask for)
            wait_jit_idle()
            counted = get_code_state(leaf)['native_calls']
            settled = _best(work, k)
            if get_code_state(leaf)['native_calls'] != counted:
                raise AssertionError('the settled function counted its entries: its recompile counter is armed')
            if not _rt.arm_tier_up(leaf.__code__, _FAR):
                raise AssertionError('leaf is not compiled')
            armed = _best(work, k)
            _rt.arm_tier_up(leaf.__code__, 0)
            rows.append((k, ceval[k], settled, armed))
    finally:
        shutdown()

    print(f'{"threads":>7} {"ceval ns":>10} {"rote ns":>10} {"rote, counter armed":>21}')
    for k, c, s, a in rows:
        print(f'{k:>7} {c:>10.1f} {s:>10.1f} {a:>21.1f}')


if __name__ == '__main__':
    _main(sys.argv[1:])
