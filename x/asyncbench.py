"""
An asyncio workload four ways: the interpreter, the built-in optimizing tier, the hir engine behind the hook, and
the hir engine with no hook. Coroutines awaiting coroutines, a gather of tasks a batch, a queue between a producer
and consumers, an async generator, `async with` - the shapes of a server's request path, nothing blocking.

    ./python x/asyncbench.py            all four, each a process of its own
    ./python x/asyncbench.py hir        one

Each column: the least time of `ROUNDS` runs of the workload once it has settled, against the interpreter's; then
what compiled each of the workload's functions, and what the hir engine refused and why. Run it on a quiet machine.

Settled takes a while, and what comes before it is not small: a function that records nothing tiers up after 64
compiled calls and the functions here called once a run reach that some 150 runs in; until then part of the
program is first-tier code, and a run takes twice the interpreter's time (docs/76). So the warm-up is 300 runs,
a pause longer than the late recompile's quiet time, and 40 more.
"""
import asyncio
import subprocess
import sys
import time


ROUNDS = 40


class Lock:
    def __init__(self):
        self.depth = 0

    async def __aenter__(self):
        self.depth += 1
        return self

    async def __aexit__(self, *exc):
        self.depth -= 1
        return False


class Store:
    def __init__(self):
        self.rows = {k: (k, f'name-{k}', k * 1.5) for k in range(64)}
        self.lock = Lock()
        self.hits = 0

    async def fetch(self, key):
        async with self.lock:
            self.hits += 1
            return self.rows[key % 64]

    async def scan(self, lo, hi):
        for k in range(lo, hi):
            yield self.rows[k % 64]


def render(row, extra):
    ident, name, score = row
    return f'{ident}:{name}:{score + extra:.1f}'


async def handle(store, req):
    row = await store.fetch(req)
    total = 0.0
    async for other in store.scan(req, req + 4):
        total += other[2]
    return render(row, total)


async def consumer(queue, store, out):
    while True:
        req = await queue.get()
        if req is None:
            return
        out.append(await handle(store, req))


async def serve(store, n):
    queue = asyncio.Queue()
    out = []
    workers = [asyncio.ensure_future(consumer(queue, store, out)) for _ in range(4)]
    for req in range(n):
        queue.put_nowait(req)
    for _ in workers:
        queue.put_nowait(None)
    await asyncio.gather(*workers)
    batch = await asyncio.gather(*(handle(store, req) for req in range(n // 4)))
    return len(out) + len(batch), out[0], batch[-1]


FUNCTIONS = (
    Lock.__aenter__, Lock.__aexit__, Store.fetch, Store.scan, render, handle, consumer, serve,
)


def work(loop, n=200):
    return loop.run_until_complete(serve(Store(), n))


def one(mode: str) -> None:
    loop = asyncio.new_event_loop()
    want = work(loop)
    if mode != 'ceval':
        import paal
        from paal.testing import wait_jit_idle

        if mode == 'opto':
            paal.install(threshold=20, specialize=True)
        else:
            paal.install(threshold=20, engine='hir', hookless=mode == 'hir, no hook')
        for _ in range(30):
            for _ in range(10):
                assert work(loop) == want
            wait_jit_idle(timeout=120.0)
        time.sleep(2.5)  # (the queue quiet for long enough that the late recompiles are made: paal.runtime)
        for _ in range(4):
            for _ in range(10):
                assert work(loop) == want
            wait_jit_idle(timeout=120.0)
    best = float('inf')
    for _ in range(ROUNDS):
        began = time.perf_counter()
        got = work(loop)
        best = min(best, time.perf_counter() - began)
        assert got == want
    print(f'RESULT {best * 1000:.3f}')
    if mode != 'ceval':
        kinds = {
            fn.__qualname__: (paal.get_compiled_metadata(fn.__code__) or {}).get('kind', '-') for fn in FUNCTIONS}
        print(f'KINDS {kinds}')
        if mode != 'opto':
            from paal.engines import get_engine

            print(f'REFUSED {get_engine("hir").refused}')
    loop.close()


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == '--one':
        one(sys.argv[2])
        return
    columns = sys.argv[1:] or ['ceval', 'opto', 'hir', 'hir, no hook']
    base = None
    for mode in columns:
        out = subprocess.run(
            [sys.executable, __file__, '--one', mode], check=True, capture_output=True, text=True).stdout
        ms = float(next(line for line in out.splitlines() if line.startswith('RESULT ')).split()[1])
        if mode == 'ceval':
            base = ms
        rel = f'  {ms / base:.2f}x' if base else ''
        print(f'{mode:14} {ms:8.3f} ms{rel}')
        for line in out.splitlines():
            if line.startswith(('KINDS', 'REFUSED')):
                print('    ' + line)


if __name__ == '__main__':
    main()
