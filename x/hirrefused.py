"""
Where each function of a real-program workload ended up in a hir session (docs/83 section 9, for the first-tier
design): compiled by hir, still on the first tier's code (never hot enough to be compiled again), refused by hir
and why, or failed by the first tier itself (the interpreter runs those for good).

    ./python x/hirrefused.py marshal
"""
import gc
import sys
import types

import paal
from paal.engines import get_engine
from paal.testing import wait_jit_idle
from paal.tools import bench


name = sys.argv[1]
src, arg = bench.SUITES['real'][name]
fn, a = bench._make(src, arg)
paal.install(threshold=20, engine='hir')
for _ in range(30):
    for _ in range(5):
        fn(a)
    wait_jit_idle(timeout=120.0)
engine = get_engine('hir')
kinds: dict[str, int] = {}
failed: dict[str, int] = {}
seen: set[int] = set()
for o in gc.get_objects():
    if isinstance(o, types.FunctionType) and id(o.__code__) not in seen:
        seen.add(id(o.__code__))
        md = paal.get_compiled_metadata(o)
        st = paal.get_code_state(o) or {}
        if md:
            kinds[str(md.get('kind'))] = kinds.get(str(md.get('kind')), 0) + 1
        elif st.get('state') == 'FAILED':
            f = paal.get_compile_failure(o)
            reason = f.reason if f is not None else '?'
            failed[reason] = failed.get(reason, 0) + 1
print(name, 'kinds', kinds, '| hir compiled', engine.compiled, '| hir refused', dict(engine.refused), '| first tier failed', failed)
