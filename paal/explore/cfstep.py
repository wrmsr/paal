"""cfstep.py WORKLOAD K OUT.json UNITS : the cache-fed, hook-free configuration, single-stepped."""
import collections, json, os, sys
sys.path.insert(0, os.getcwd())
from paal.tools import bench, footprint
name, K, out, units = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])


def prepare():
    from paal import install, _rt
    from paal.explore import cachefed
    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    install(threshold=10 ** 9, specialize=True)
    _rt.unhook()
    from paal.runtime import _RUNTIME as _R
    _R.shutdown()  # (the compile threads: nothing but this script attaches code)
    for _ in range(300):
        fn(a)
    mon = sys.monitoring
    heat = collections.Counter()
    def on_instr(code, offset):
        heat[code] += 1
    mon.use_tool_id(3, 'cf')
    mon.register_callback(3, mon.events.INSTRUCTION, on_instr)
    mon.set_events(3, mon.events.INSTRUCTION)
    fn(a)
    mon.set_events(3, 0)
    mon.free_tool_id(3)
    for _ in range(400):
        fn(a)
    tables = cachefed.Tables().scan()
    order = [c for c, _ in heat.most_common() if not (c.co_flags & cachefed._GENERATOR_FLAGS) and c in tables.by_code]
    for c in order[:K]:
        cachefed.compile_function(c, tables)
    for _ in range(300):
        fn(a)
    for _ in range(30):
        fn(units)
    return lambda: fn(units)


fp = footprint.measure(prepare, max_instructions=400_000_000)
res = {
    'name': name, 'engine': f'cachefed{K}', 'units': units, 'instructions': fp.instructions,
    'regions': [(r.name, r.instructions, r.lines, r.pages) for r in fp.regions],
    'c_functions': [(c.library, c.name, c.instructions) for c in fp.c_functions],
    'functions': [(f.qualname, f.kind, f.size, f.instructions, f.executed) for f in fp.functions],
}
json.dump(res, open(out, 'w'))
print(name, K, 'instructions/unit', fp.instructions / units, [(r.name, r.instructions // units) for r in fp.regions][:4], flush=True)
