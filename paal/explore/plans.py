"""plans.py WORKLOAD MODE(cache|baseline) OUT.json : per code object, how many plans of each kind the optimizing compile made."""
import collections, json, os, sys, time
sys.path.insert(0, os.getcwd())
from paal import install, _rt
from paal.runtime import _RUNTIME
from paal.testing import wait_jit_idle
from paal.tools import bench
name, mode, out = sys.argv[1:4]
src, arg = bench.SUITES['real'][name]
fn, a = bench._make(src, arg)
if mode == 'cache':
    from paal.explore import cachefed
    install(threshold=10 ** 9, specialize=True)
    _rt.unhook()
    _RUNTIME.shutdown()  # (the compile threads: nothing but this script attaches code)
    for _ in range(600):
        fn(a)
    tables = cachefed.Tables().scan()
    mon = sys.monitoring
    codes = set()
    mon.use_tool_id(3, 'p')
    mon.register_callback(3, mon.events.PY_START, lambda code, off: codes.add(code))
    mon.set_events(3, mon.events.PY_START)
    fn(a)
    mon.set_events(3, 0)
    mon.free_tool_id(3)
    for _ in range(400):
        fn(a)
    for c in codes:
        if c in tables.by_code:
            cachefed.compile_function(c, tables)
else:
    for _ in range(200):
        fn(a)
    install(threshold=20, specialize=True, compile_workers=4)
    quiet = 0
    t0 = time.monotonic()
    while quiet < 4 and time.monotonic() - t0 < 200:
        c0 = _RUNTIME.compiles
        w0 = time.monotonic()
        while time.monotonic() - w0 < 2.0:
            fn(a)
        wait_jit_idle()
        quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
res = {}
for ref, md in list(_RUNTIME._compiled_metadata._entries.values()):
    code = ref()
    if code is None or not md or md.get('kind') != 'optimized':
        continue
    row = {}
    for k, v in md.items():
        if isinstance(v, (dict, list, tuple, set, frozenset)):
            row[k] = len(v)
        elif isinstance(v, (int, float, str, bool)) or v is None:
            row[k] = v
    res[f'{code.co_qualname}@{code.co_firstlineno}'] = row
json.dump(res, open(out, 'w'))
tot = collections.Counter()
for row in res.values():
    for k, v in row.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            tot[k] += v
print(mode, len(res), 'optimized;', {k: round(v, 1) for k, v in sorted(tot.items())})
sys.stdout.flush()
os._exit(0)
