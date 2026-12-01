"""sigthreads.py [idle|mmap|thread] : the virtual-timer scenario of paal/tests/test_jit_threads_take_no_signals.py with NO JIT.

A handler disarms ITIMER_VIRTUAL on its fourth call; no call may begin once it has. Beside the main thread: a
busy thread that blocks every signal (as a compile thread does) - and, with `idle`, a sleeping thread that takes
them (as pytest-xdist's execnet thread does). The kernel hands an expiry noticed while the busy thread ran to a
thread that takes the signal: with only the main thread to hand it to, its C handler has run by the time the
disarming setitimer returns; handed to the sleeping one, it runs when that has been woken - late.

    for i in 1 2 3 4 5 6; do ./python x/sigthreads.py idle & done; wait     # some rounds late, in most processes
    for i in 1 2 3 4 5 6; do ./python x/sigthreads.py & done; wait          # none

On Darwin/XNU, `mmap` (syscalls/mmap inside the signal-blocking busy thread) and `thread` (spawning short-lived
signal-blocking threads) also trigger a single in-flight late call (~2/300 and ~27/300 rounds) because XNU's
`bsd_ast()` on the other core can drop the timer lock and call `psignal(p, SIGVTALRM)` concurrently with the main
thread's `setitimer(ITIMER_VIRTUAL, 0)`.

(Several at once: a late call wants the main thread descheduled at the wrong moment.)
"""
import mmap
import os
import signal
import sys
import threading
import time


idle = 'idle' in sys.argv
do_mmap = 'mmap' in sys.argv
do_thread = 'thread' in sys.argv
count = [0]
late = []


def handler(signum, frame):
    if count[0] > 3:
        late.append(count[0])
    elif count[0] == 3:
        signal.setitimer(signal.ITIMER_VIRTUAL, 0)
    count[0] += 1


def busy(stop):
    own = {signal.SIGSEGV, signal.SIGBUS, signal.SIGFPE, signal.SIGILL, signal.SIGTRAP, signal.SIGABRT, signal.SIGSYS}
    signal.pthread_sigmask(signal.SIG_BLOCK, signal.valid_signals() - own)
    x = 0
    while not stop.is_set():
        for i in range(500 if (do_mmap or do_thread) else 20000):
            x += i * i
        if do_mmap:
            m = mmap.mmap(-1, 65536)
            m.close()
            os.getpid()
        if do_thread:
            t2 = threading.Thread(target=lambda: None, daemon=True)
            t2.start()
            t2.join()


def sleeper(stop):
    stop.wait()


def f(n):
    t = 0
    for i in range(n):
        t += i * 3
    return t


stop = threading.Event()
threads = [threading.Thread(target=busy, args=(stop,), daemon=True)]
if idle:
    threads.append(threading.Thread(target=sleeper, args=(stop,), daemon=True))
for t in threads:
    t.start()
signal.signal(signal.SIGVTALRM, handler)
bad = 0
rounds = 300
for _ in range(rounds):
    count[0] = 0
    del late[:]
    signal.setitimer(signal.ITIMER_VIRTUAL, 0.001, 0.001)
    end = time.monotonic() + 30
    while signal.getitimer(signal.ITIMER_VIRTUAL) != (0.0, 0.0) and time.monotonic() < end:
        for _ in range(12):
            f(300)
    for _ in range(12):
        f(3000)
    if late:
        bad += 1
stop.set()
print(f'{"with" if idle else "without"} an idle thread that takes signals: {bad} of {rounds} rounds had a late call')
