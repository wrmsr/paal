"""
The compile queue serves its hottest entry first (docs/54): a queued first compile keeps counting its calls, and
the take picks the largest count. Thirty functions called once each queue ahead of one called a thousand times; the
hot one is ready while most of the thirty still wait.
"""
import time

from .. import get_code_state
from ..testing import jit_session
from ..testing import wait_jit_idle


def _make(n: int) -> dict:
    src = '\n'.join(f'def cold{i}(x):\n    return x + {i}\n' for i in range(n)) + '\ndef hot(x):\n    return x * 2\n'
    ns: dict = {}
    exec(compile(src, '<priority>', 'exec'), ns)  # noqa: S102
    return ns


def test_the_hottest_queued_code_compiles_first() -> None:
    ns = _make(30)
    colds = [ns[f'cold{i}'] for i in range(30)]
    hot = ns['hot']
    with jit_session(threshold=1, specialize=True):
        for f in colds:
            f(1)  # each queued, in this order, ahead of hot
        for _ in range(1000):
            hot(1)  # queued last, and counted while it waits
        deadline = time.monotonic() + 60
        while get_code_state(hot)['state'] != 'READY':
            assert time.monotonic() < deadline, get_code_state(hot)
            time.sleep(0.005)
        ready = sum(get_code_state(f)['state'] == 'READY' for f in colds)
        wait_jit_idle(timeout=120)
        # the compile in flight when hot was queued, at most a couple more: not the thirty it was queued behind
        assert ready <= 4, ready
        assert get_code_state(hot)['counter'] >= 1000
        assert all(get_code_state(f)['state'] == 'READY' for f in colds)
        assert hot(21) == 42 and colds[7](1) == 8
