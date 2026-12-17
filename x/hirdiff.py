"""
Where two JIT configurations differ on a request: one request of a real-program workload single-stepped under each
(as x/hirfoot.py), and the differences by function - in generated code, and in the C the generated code calls.

    ./python x/hirdiff.py marshal [top]
    ./python x/hirdiff.py marshal 25 hir direct     # two sides: hir, direct, hookless, rote

A C function that only one of the two calls much is a plan the other is missing; a generated function that is
longer under one is that function's code.
"""
import gc
import json
import subprocess
import sys
from collections import Counter


# how each side of a comparison is installed
INSTALLS: dict[str, dict] = {
    'hir': dict(engine='hir', direct_entries=False),
    'direct': dict(engine='hir', direct_entries=True),  # hir, compiled functions entered directly (docs/80)
    'hookless': dict(engine='hir', hookless=True),
    'rote': dict(engine='rote'),
}
TITLES = {
    'hir': 'hir (no direct entries)',
    'direct': 'hir with direct entries',
    'hookless': 'hir hookless',
    'rote': 'rote',
}


def one(name: str, engine: str) -> None:
    from paal.tools import footprint

    def prepare():
        import paal
        from paal.runtime import shutdown_runtime
        from paal.testing import wait_jit_idle
        from paal.tools.bench import bench

        src, arg = bench.SUITES['real'][name]
        fn, a = bench._make(src, arg)
        paal.install(threshold=20, compile_workers=4, **INSTALLS[engine])
        for _ in range(30):
            for _ in range(5):
                fn(a)
            wait_jit_idle(timeout=120.0)
        for _ in range(20):
            fn(1)
        # nothing compiling behind the request, and nothing of the compile threads' left to be freed in it: the
        # stepped process is a fork, and what its vanished threads had queued for freeing would be freed by the
        # request (half a million instructions of `free_work_item`, once)
        wait_jit_idle(timeout=120.0)
        shutdown_runtime()  # (the compile threads only: the code stays attached and entered)
        gc.collect()
        for _ in range(3):
            fn(1)
        return lambda: fn(1)

    fp = footprint.measure(prepare)
    print('JSON ' + json.dumps({
        'instructions': fp.instructions,
        'regions': {r.name: r.instructions for r in fp.regions},
        'generated': [[f.qualname, f.kind, f.instructions] for f in fp.functions],
        'c': [[c.library, c.name, c.instructions] for c in fp.c_functions],
    }), flush=True)


def measure(name: str, engine: str) -> dict:
    out = subprocess.run(
        [sys.executable, __file__, '--one', name, engine], check=True, capture_output=True, text=True).stdout
    return json.loads(next(line for line in out.splitlines() if line.startswith('JSON '))[5:])


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == '--one':
        one(sys.argv[2], sys.argv[3])
        return
    name = sys.argv[1]
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 25
    base, against = (sys.argv[3], sys.argv[4]) if len(sys.argv) > 4 else ('hir', 'direct')
    b, h = measure(name, base), measure(name, against)
    print(f'== {name}: one request, {TITLES[base]} {b["instructions"]}, {TITLES[against]} {h["instructions"]} '
          f'({h["instructions"] / b["instructions"]:.3f}x)')
    for region in sorted(set(b['regions']) | set(h['regions']), key=lambda r: -h['regions'].get(r, 0)):
        x, y = b['regions'].get(region, 0), h['regions'].get(region, 0)
        print(f'  {region:18} {x:10d} {y:10d} {y - x:+9d}')
    gb: Counter = Counter()
    gh: Counter = Counter()
    kinds: dict[str, str] = {}
    for q, _, n in b['generated']:
        gb[q] += n
    for q, k, n in h['generated']:
        gh[q] += n
        kinds[q] = k if kinds.get(q, k) == k else 'mixed'
    print('  generated code, by function (second - first):')
    for q in sorted(set(gb) | set(gh), key=lambda q: -abs(gh[q] - gb[q]))[:top]:
        print(f'    {gb[q]:9d} {gh[q]:9d} {gh[q] - gb[q]:+8d}  {kinds.get(q, "-"):9} {q}')
    cb: Counter = Counter()
    ch: Counter = Counter()
    for lib, sym, n in b['c']:
        cb[f'{lib}: {sym}'] += n
    for lib, sym, n in h['c']:
        ch[f'{lib}: {sym}'] += n
    print('  outside generated code, by function (second - first):')
    for q in sorted(set(cb) | set(ch), key=lambda q: -abs(ch[q] - cb[q]))[:top]:
        print(f'    {cb[q]:9d} {ch[q]:9d} {ch[q] - cb[q]:+8d}  {q}')


if __name__ == '__main__':
    main()
