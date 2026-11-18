"""
Machine instructions per trip round a loop, single-stepped (paal.tools.footprint): the hir engine's code against the
built-in optimizing tier's, for the functions of x/hirshow.py.

    ./python x/hirsteps.py sum_totals            # both engines
    ./python x/hirsteps.py count hir

Each engine is measured in a process of its own, at two trip counts: the difference, per trip, is what one trip costs
- everything outside the loop cancels.
"""
import subprocess
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

LOW, HIGH = 100, 200


def measure(case: str, engine: str, n: int) -> None:
    import hirshow
    from calltrace import Symbols

    import paal
    from paal import testing
    from paal.tools import footprint

    fn, args = hirshow.CASES[case]
    seq = args[0]
    short = (n,) if isinstance(seq, int) else (seq[:n], *args[1:])
    want = 'hir' if engine == 'hir' else 'optimized'

    def prepare():
        paal.install(threshold=5, specialize=True, engine=engine if engine == 'hir' else None)
        for _ in range(60):
            hirshow.ITEMS[0].total()
        if engine != 'hir':
            testing.drive_to_optimized(hirshow.Item.total, hirshow.ITEMS[0])
        md = None
        for _ in range(60):
            for _ in range(100):
                fn(*args)
            assert testing.wait_jit_idle()
            md = paal.get_compiled_metadata(fn)
            if md is not None and md.get('kind') == want and testing.settle_jit(lambda: fn(*args), (fn,)):
                break
        md = paal.get_compiled_metadata(fn)
        assert md is not None and md.get('kind') == want, md

        def run():
            fn(*short)
        return run

    where: Counter = Counter()
    calls: Counter = Counter()
    original = footprint._report

    def report(pcs, maps, file_starts, functions, code):
        symbols = Symbols(dict(maps=maps, file_starts=file_starts, functions=sorted(functions), code=code))
        mine = f'generated: {fn.__name__}'
        for pc, following in zip(pcs, pcs[1:]):
            a = symbols.where(pc)[0]
            where[a] += 1
            b = symbols.where(following)[0]
            if a.startswith(mine) and not b.startswith(mine):
                calls[b] += 1
        return original(pcs, maps, file_starts, functions, code)

    with patch.object(footprint, '_report', report):
        footprint.measure(prepare)
    generated = sum(v for k, v in where.items() if k.startswith(f'generated: {fn.__name__}'))
    print(f'{sum(where.values())} {generated} {dict(calls)!r}')


def main() -> None:
    if len(sys.argv) == 5 and sys.argv[1] == '--one':
        measure(sys.argv[2], sys.argv[3], int(sys.argv[4]))
        return
    case = sys.argv[1]
    engines = sys.argv[2:] or ['builtin', 'hir']
    for engine in engines:
        rows = []
        for n in (LOW, HIGH):
            out = subprocess.run(
                [sys.executable, __file__, '--one', case, engine, str(n)],
                check=True, capture_output=True, text=True).stdout.strip().splitlines()[-1]
            total, generated, calls = out.split(' ', 2)
            rows.append((int(total), int(generated), eval(calls)))  # noqa: S307
        (t0, g0, c0), (t1, g1, c1) = rows
        per = HIGH - LOW
        out_calls = {k: (c1.get(k, 0) - c0.get(k, 0)) / per for k in c1 if c1.get(k, 0) != c0.get(k, 0)}
        print(f'{case} [{engine}]: {(t1 - t0) / per:.1f} instructions per trip, '
              f'{(g1 - g0) / per:.1f} of them in the generated code; calls out per trip: {out_calls}')


if __name__ == '__main__':
    main()
