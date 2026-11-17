"""
The JIT's own threads take no signals (docs/72).

A signal's Python handler runs on the main thread, but the C handler that notes it runs on whichever thread the
kernel hands the signal to. The compile threads block every asynchronous signal, so that is never one of them: a
program with no threads of its own gets its signals - a CPU-time timer's above all, which the kernel hands to the
thread that was running when it expired - where it got them before the JIT was installed.
"""
import os
import signal
import threading
import time
import typing as ta

import pytest

from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


@pytest.fixture(autouse=True)
def _posix():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')
    if not hasattr(signal, 'pthread_kill') or not hasattr(signal, 'SIGUSR1'):
        pytest.skip('no pthread_kill on this platform')


def _work(n: int) -> int:
    t = 0
    for i in range(n):
        t += i
    return t


def _fresh(n: int) -> int:
    return n + 1


@pytest.mark.parametrize('workers', [0, 2])
def test_a_signal_sent_to_a_compile_thread_is_not_taken_there(workers: int) -> None:
    seen: list[int] = []

    def handler(signum: int, frame: ta.Any) -> None:
        seen.append(signum)

    old = signal.signal(signal.SIGUSR1, handler)
    try:
        with jit_session(threshold=1, compile_workers=workers):
            for _ in range(50):
                _work(100)
            wait_jit_idle()  # (the compile threads are running, and have set their masks)
            idents = [t.ident for t in threading.enumerate() if t.name.startswith('paal-jit') and t.ident]
            assert len(idents) == max(1, workers)
            for ident in idents:
                signal.pthread_kill(ident, signal.SIGUSR1)
            end = time.monotonic() + 0.3
            while time.monotonic() < end:
                _work(1000)
            assert seen == []  # blocked there: it stays that thread's, pending, and is dropped with the thread
            # ... and one sent to the process arrives as it always did
            os.kill(os.getpid(), signal.SIGUSR1)
            assert seen == [signal.SIGUSR1]
            for _ in range(50):  # (and the compile threads still compile)
                _fresh(1)
            assert wait_jit_idle()
    finally:
        signal.signal(signal.SIGUSR1, old)


def test_a_virtual_timer_never_fires_after_its_handler_disarmed_it() -> None:
    # CPython's test_itimer_virtual, with the compile thread kept busy: the handler disarms the timer on its fourth
    # call, and no call may *begin* once it has. (As there, the count goes up after the disarming, so an expiry
    # that was already pending when the timer was disarmed - handled as that call returns, inside the handler -
    # is the disarming call over again, not a late one.)
    if not hasattr(signal, 'setitimer'):
        pytest.skip('no setitimer on this platform')
    count = [0]
    late: list[int] = []

    def handler(signum: int, frame: ta.Any) -> None:
        if count[0] > 3:
            late.append(count[0])
        elif count[0] == 3:
            signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        count[0] += 1

    old = signal.signal(signal.SIGVTALRM, handler)
    try:
        with jit_session(threshold=1, specialize=True, compile_workers=0):
            for round_ in range(20):
                count[0] = 0
                ns: dict = {}
                # new functions each round: the compile thread has work, and uses the process's CPU time
                src = '\n'.join(
                    f'def f{k}(n):\n    t = 0\n    for i in range(n):\n        t += i * {k + 1}\n    return t'
                    for k in range(12))
                exec(src, ns)  # noqa: S102
                signal.setitimer(signal.ITIMER_VIRTUAL, 0.001, 0.001)
                end = time.monotonic() + 30
                while signal.getitimer(signal.ITIMER_VIRTUAL) != (0.0, 0.0) and time.monotonic() < end:
                    for k in range(12):
                        ns[f'f{k}'](300)
                assert signal.getitimer(signal.ITIMER_VIRTUAL) == (0.0, 0.0)
                for k in range(12):
                    ns[f'f{k}'](3000)
                assert count[0] >= 4 and not late, (round_, count[0], late)
    finally:
        signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        signal.signal(signal.SIGVTALRM, old)
