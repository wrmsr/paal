"""
finalizerthread.py MODE [RUNS [py]] : a cycle's finalizer run by another thread's collection, and a test that
assumes its own thread runs it.

Free-threaded CPython runs a collection on the thread whose allocation brought it on, and that collection runs the
finalizers of what it finds - whoever made the garbage. A program with one thread has its `__del__`s run between its
own instructions; with a second thread that allocates they run beside them. CPython's
`test.test_queue.*.test_reentrancy` is written for the first: its `__del__` does `q.put(next(gen))`, its loop does
the same, and it expects what comes out of the queue to be in order - which two threads doing those two steps
do not keep (one takes 4186, the other takes 4187 and puts it first; a put that comes late enough is of a value the
test never sees). With paal installed the second thread is the compile thread (CAVEATS.md: "Finalizers can run on a
compile thread"), and the soak found the test failing so (docs/87). This runs the test's own body RUNS times:

    ./python x/finalizerthread.py plain          no second thread: never fails
    ./python x/finalizerthread.py thread         a second thread that only allocates - no JIT: fails the same way
    ./python x/finalizerthread.py hir            under the hir engine, a thread making new functions to compile
    ./python x/finalizerthread.py builtin        ... under the built-in engine

    (a third argument `py`: queue's pure-Python SimpleQueue rather than the C one)

and says, of each run that failed, which threads collected while it ran - and at the end how many failed with no
collection but the test's own thread's: a failure there would be the JIT's. How often it fails depends on how busy
the machine is (a put comes late when its thread is not running); that it fails only beside another thread's
collection does not.
"""
import _queue
import gc
import itertools
import queue
import sys
import threading
import time
import typing as ta


N = 10000


def test_reentrancy(q: ta.Any) -> list[int]:  # test.test_queue.BaseSimpleQueueTest.test_reentrancy, but for `self`
    gen = itertools.count()
    results = []

    class Circular:
        def __init__(self) -> None:
            self.circular = self

        def __del__(self) -> None:
            q.put(next(gen))

    while True:
        o = Circular()  # noqa: F841
        q.put(next(gen))
        del o
        results.append(q.get())
        if results[-1] >= N:
            break

    return results


_SRC = """
def f{n}(xs):
    t = 0
    for x in xs:
        t += x * {n}
    return [t, (t, xs), {{'a': t}}]
"""


def main() -> None:
    mode = sys.argv[1]
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    make_queue = queue._PySimpleQueue if 'py' in sys.argv[3:] else _queue.SimpleQueue  # noqa: SLF001
    stop = threading.Event()
    collectors: list[str] = []
    main_id = threading.get_ident()

    def on_gc(phase: str, info: ta.Mapping[str, int]) -> None:
        # (called on the thread that collects)
        if phase == 'start' and threading.get_ident() != main_id:
            collectors.append(threading.current_thread().name)

    gc.callbacks.append(on_gc)

    def allocate() -> None:
        while not stop.is_set():
            keep = [[i] for i in range(2000)]
            keep.clear()

    def churn() -> None:
        # new functions, each called enough to be compiled: the compile thread kept at work
        n = 0
        while not stop.is_set():
            ns: dict[str, ta.Any] = {'__name__': 'churn'}
            exec(compile(_SRC.format(n=n), f'<churn{n}>', 'exec'), ns)  # noqa: S102
            for _ in range(3):
                ns[f'f{n}']([1, 2, 3])
            n += 1
            time.sleep(0.0002)

    threads = []
    if mode == 'thread':
        threads.append(threading.Thread(target=allocate, name='allocator'))
    elif mode in ('hir', 'builtin'):
        import paal  # noqa: PLC0415

        if mode == 'hir':
            paal.install(threshold=1, engine='hir')
        else:
            paal.install(threshold=1, specialize=True)
        threads.append(threading.Thread(target=churn, name='churn'))
    elif mode != 'plain':
        raise SystemExit(__doc__)
    for t in threads:
        t.start()

    want = list(range(N + 1))
    bad = beside = bad_alone = 0
    kinds: dict[str, int] = {}
    for r in range(runs):
        del collectors[:]
        got = test_reentrancy(make_queue())
        who = sorted(set(collectors))
        beside += bool(who)
        if got != want:
            bad += 1
            bad_alone += not who
            missing = sorted(set(want) - set(got))
            kind = 'a value never seen' if missing else 'out of order'
            kinds[kind] = kinds.get(kind, 0) + 1
            first = next(i for i, (a, b) in enumerate(zip(got, want)) if a != b)
            print(f'  run {r}: {kind}: {len(got)} results, first differs at {first}: {got[first:first + 4]}, '
                  f'missing {missing[:4]}; collected meanwhile by {who}', flush=True)
    stop.set()
    for t in threads:
        t.join()
    print(f'{mode}: {runs} runs, {bad} failed {kinds or ""}; {beside} runs had another thread collect; '
          f'{bad_alone} failed with none')


if __name__ == '__main__':
    main()
