"""stormcheck.py WORKLOAD OUT : real.py's `time` flow exactly (wait_jit_idle each window), with each request counted by
code object; once a window past 30 s still brings 20 requests, say which codes and what their state is, and stop."""
import collections
import dis
import json
import os
import sys
import time


sys.path.insert(0, os.getcwd())
from paal import _rt
from paal import install
from paal.runtime import _RUNTIME
from paal.testing import wait_jit_idle
from paal.tools import bench
from paal.tools.bench_real import REAL_WORKLOADS


name, out = sys.argv[1], sys.argv[2]
src, arg = REAL_WORKLOADS[name]
fn, a = bench._make(src, arg)
for _ in range(200):
    fn(a)

counts = collections.Counter()
codes = {}
orig = _RUNTIME._compile_one


def one(code, dicts=None):
    k = f'{code.co_qualname} {code.co_filename.rsplit("/", 1)[-1]}:{code.co_firstlineno}'
    counts[k] += 1
    codes[k] = code
    return orig(code, dicts)


_RUNTIME._compile_one = one
t0 = time.monotonic()
install(threshold=20, specialize=True, compile_workers=4)
curve = []
late = None
quiet = 0
while True:
    w0 = time.monotonic()
    n = 0
    c0 = _RUNTIME.compiles
    before = dict(counts)
    while time.monotonic() - w0 < 2.0:
        fn(a)
        n += a
    w1 = time.monotonic()
    curve.append((round(w1 - t0, 1), round((w1 - w0) / n * 1e6, 1), _RUNTIME.compiles))
    wait_jit_idle()
    quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
    if quiet >= 4 or w1 - t0 > 120:
        break
    if w1 - t0 > 30 and _RUNTIME.compiles - c0 >= 20:
        late = collections.Counter({k: v - before.get(k, 0) for k, v in counts.items() if v - before.get(k, 0)})
        break
res = {'name': name, 'curve': curve, 'compiles': _RUNTIME.compiles, 'storm': late is not None, 'late': {}}
for k, v in (late or collections.Counter()).most_common(6):
    code = codes[k]
    md = dict(_RUNTIME._compiled_metadata.get(code) or {})
    st = _rt.get_code_state(code)
    sites = st.get('deopt_sites', {})
    ins = {i.offset: f'{i.opname} {i.argrepr}' for i in dis.get_instructions(code, adaptive=False)}
    res['late'][k] = {
        'requests in the last window': v,
        'file': code.co_filename,
        'metadata': {x: (md[x] if isinstance(md[x], (int, float, str, bool, type(None))) else repr(md[x])[:400])
                     for x in md if x not in ('feedback',)},
        'state': {x: (st[x] if isinstance(st[x], (int, float, str, bool, type(None))) else repr(st[x])[:300]) for x in st},
        'deopt sites': {f'{off} {ins.get(off, "?")} line {next((ln for s, e, ln in code.co_lines() if s <= off < e), None)}': c
                        for off, c in sorted(sites.items(), key=lambda t: -t[1])[:8]},
    }
with open(out, 'w') as f:
    json.dump(res, f, indent=1)
print(name, 'STORM' if late else 'settled', _RUNTIME.compiles, list((late or {}).items())[:4], flush=True)
os._exit(0)
