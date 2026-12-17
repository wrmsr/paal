"""
What the hir engine does with one of the real-program workloads (paal.tools.bench.bench_real): which engine's code its
functions end with, how often that code leaves to the interpreter and where, and what stays untyped.

    ./python x/hirreal.py sql_render [--hookless]
"""
import gc
import sys
import time
import types
from collections import Counter

import paal
from paal.engines import get_engine
from paal.testing import wait_jit_idle
from paal.tools.bench import bench


def main() -> None:
    name = sys.argv[1]
    hookless = '--hookless' in sys.argv
    src, arg = bench.SUITES['real'][name]
    work, a = bench._make(src, arg)
    want = work(a)
    paal.install(threshold=1, engine='hir', hookless=hookless)
    started = time.monotonic()
    for _ in range(40):
        for _ in range(5):
            assert work(a) == want
        wait_jit_idle(timeout=120.0)
    print(f'{time.monotonic() - started:.0f} s of warming')
    codes = [o for o in gc.get_objects() if isinstance(o, types.CodeType)]  # (a one-off's look, not the JIT's)
    kinds: Counter = Counter()
    deopts: Counter = Counter()
    observed = 0
    for code in codes:
        md = paal.get_compiled_metadata(code)
        if md is None:
            continue
        kinds[md.get('kind')] += 1
        observed += bool(md.get('observed'))
        n = paal.get_code_state(code)['deopts']
        if n:
            deopts[f'{code.co_qualname} ({md.get("kind")}{", observed" if md.get("observed") else ""})'] = n
    engine = get_engine('hir')
    print('code objects by what compiled them:', dict(kinds), f'({observed} of hir\'s observed)')
    print('refused by hir:', dict(engine.refused))
    print('leaves to the interpreter, in all:', sum(deopts.values()))
    for where, n in deopts.most_common(12):
        print(f'  {n:8} {where}')
    before = {c: paal.get_code_state(c)['deopts'] for c in codes if paal.get_compiled_metadata(c) is not None}
    for _ in range(5):
        work(a)
    after = Counter({
        f'{c.co_qualname}': paal.get_code_state(c)['deopts'] - n for c, n in before.items()
        if paal.get_code_state(c)['deopts'] != n})
    print('leaves in five more calls of the workload:', sum(after.values()), dict(after.most_common(8)))
    paal.shutdown()


if __name__ == '__main__':
    main()
