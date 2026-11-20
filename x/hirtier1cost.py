"""
What a first-tier compile costs: the built-in first tier's, against hir's own first tier (docs/84: every
instruction as itself, everything recorded) over the same functions - those a real-program workload gets
compiled. One thread, the compiler itself interpreted; two rounds, the second the one to read. Also: whether
hir's first tier refuses any of them, and how much code it makes.

    ./python x/hirtier1cost.py sql_render
"""
import gc
import sys
import time
import types

import paal
from paal import _rt
from paal.baseline.tier import BaselineCompiler
from paal.hir.lifting.errors import HirUnsupportedError
from paal.hir.profiling.recording import Recording
from paal.hir.profiling.store import ProfileStore
from paal.hir.runtime.compiling import Inputs
from paal.hir.runtime.compiling import generate
from paal.hir.runtime.tiers import FIRST
from paal.testing import wait_jit_idle
from paal.tools import bench


name = sys.argv[1]
src, arg = bench.SUITES['real'][name]
fn, a = bench._make(src, arg)
paal.install(threshold=20, engine='hir')
for _ in range(10):
    for _ in range(5):
        fn(a)
    wait_jit_idle(timeout=120.0)
codes = []
seen = set()
for o in gc.get_objects():
    if isinstance(o, types.FunctionType) and id(o.__code__) not in seen:
        seen.add(id(o.__code__))
        if paal.get_compiled_metadata(o):
            codes.append(o.__code__)
paal.shutdown()
_rt.set_thread_disabled(True)
first = BaselineCompiler(feedback=True)
for round_ in (1, 2):  # (the second round is the one to read: the first pays for imports and the back end's warm-up)
    t_first = t_hir = t_bare = 0.0
    b_first = b_hir = b_bare = 0
    refused: dict[str, int] = {}
    ok = 0
    for code in codes:
        t = time.perf_counter()
        try:
            g = generate(code, Inputs(tier=FIRST, recording=Recording(FIRST.probes(), ProfileStore())))
            ok += 1
            b_hir += len(g.machine)
        except HirUnsupportedError as e:
            refused[e.reason] = refused.get(e.reason, 0) + 1
        t_hir += time.perf_counter() - t
        t = time.perf_counter()
        try:
            b_bare += len(generate(code, Inputs(tier=FIRST)).machine)  # (the same with nothing recorded)
        except HirUnsupportedError:
            pass
        t_bare += time.perf_counter() - t
        t = time.perf_counter()
        made = first.compile(code)
        t_first += time.perf_counter() - t
        b_first += int(getattr(made, 'metadata', {}).get('code_bytes') or 0)
    print(f'{name} round {round_}: {len(codes)} functions')
    print(f'  built-in first tier        {t_first * 1e3:6.0f} ms  {b_first // 1024:5d} KB')
    print(f'  hir first tier             {t_hir * 1e3:6.0f} ms  {b_hir // 1024:5d} KB  ({ok} compiled; refused {refused})')
    print(f'  ... with nothing recorded  {t_bare * 1e3:6.0f} ms  {b_bare // 1024:5d} KB')
