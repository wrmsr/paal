"""
What each kind of profiling adds to the first tier's code (docs/84): the functions a real-program workload gets
compiled, made again as first-tier code recording nothing, and then one kind at a time - kilobytes over, and bytes
a site.

    ./python x/hirprobesize.py json_stream

Measure a new kind with this before believing it is cheap: the first cut of the three there are was 164 to 532
bytes a site, and the recording was most of the tier's code.
"""
import gc
import sys
import types

import paal
from paal import _rt
from paal.hir.profiling.probes import kinds
from paal.hir.profiling.recording import Recording
from paal.hir.profiling.store import ProfileStore
from paal.hir.runtime.compiling import Inputs
from paal.hir.runtime.compiling import generate
from paal.hir.runtime.tiers import FIRST
from paal.testing import wait_jit_idle
from paal.tools.bench import bench


name = sys.argv[1]
src, arg = bench.SUITES['real'][name]
fn, a = bench._make(src, arg)  # noqa: SLF001
paal.install(threshold=20, engine='hir')
for _ in range(6):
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


def size(probes):  # noqa: ANN001, ANN201
    total = sites = 0
    for code in codes:
        store = ProfileStore()
        rec = Recording(tuple(probes), store) if probes else None
        total += len(generate(code, Inputs(tier=FIRST, recording=rec)).machine)
        sites += sum(len(store.offsets(p.name)) for p in probes)
    return total, sites


base, _ = size(())
print(f'{name}: {len(codes)} functions; nothing recorded {base // 1024} KB')
for p in kinds().values():
    if not p.always:
        continue
    total, sites = size((p,))
    print(f'  {p.name:14} +{(total - base) // 1024:4d} KB over {sites:5d} sites: {(total - base) / max(sites, 1):6.1f} bytes a site')
