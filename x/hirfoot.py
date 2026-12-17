"""
What one request of a real-program workload executes (paal.tools.footprint: single-stepped), under hir (and
optionally direct/hookless/rote): instructions by region, and the functions outside generated code.

    ./python x/hirfoot.py sql_render [hir|direct|hookless|rote ...]       (direct and hookless unless said)

`direct`: hir with direct entries (docs/80). The table has, by region, the distinct 64-byte lines and 4 KB pages
the request executed from: what a front end has to hold, where the instruction count is what it has to do.
"""
import subprocess
import sys


def one(name: str, engine: str) -> None:
    from paal.tools import footprint

    def prepare():
        import paal
        from paal.testing import wait_jit_idle
        from paal.tools.bench import bench

        src, arg = bench.SUITES['real'][name]
        fn, a = bench._make(src, arg)
        if engine == 'rote':
            paal.install(threshold=20, engine='rote', compile_workers=4)
        else:
            paal.install(
                threshold=20, engine='hir', compile_workers=4, hookless=engine == 'hookless',
                direct_entries=engine in ('direct', 'hookless'))
        for _ in range(30):
            for _ in range(5):
                fn(a)
            wait_jit_idle(timeout=120.0)
        for _ in range(20):
            fn(1)
        return lambda: fn(1)

    print(f'== {name}, {engine}: one request', flush=True)
    print(footprint.render(footprint.measure(prepare), top=16), flush=True)


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == '--one':
        one(sys.argv[2], sys.argv[3])
        return
    for engine in sys.argv[2:] or ['direct', 'hookless']:
        subprocess.run([sys.executable, __file__, '--one', sys.argv[1], engine], check=True)


if __name__ == '__main__':
    main()
