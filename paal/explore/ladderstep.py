"""ladderstep.py WORKLOAD OUT.json UNITS [--no-stage] : the ladder's final state (recording ignored), stepped."""
import collections, json, os, sys
sys.path.insert(0, os.getcwd())
from paal.tools import bench, footprint
name, out, units = sys.argv[1], sys.argv[2], int(sys.argv[3])
STAGE = '--no-stage' not in sys.argv


def prepare():
    from paal import install, _rt
    from paal.explore import cachefed
    from paal.rote import compiler as rote_compiler, snapshot
    from paal.compiler import CompileFailure
    from paal.runtime import _RUNTIME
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
    caches = cachefed.snapshot(heat, tables)
    if STAGE:
        for code in order:
            res = rote_compiler.compile_code(code, snapshot.take(code), metadata={'recompiles': 0})
            if isinstance(res, CompileFailure):
                continue
            with _RUNTIME._lock:
                _RUNTIME._compiled_metadata[code] = res.metadata
            _rt.attach_code(code, res.mem, 0, res.metadata, 0, False)
            for f in tables.by_code[code]:
                _rt.set_function_entry(f, True)
        for _ in range(30):
            fn(a)
    done = [cachefed.compile_function(c, tables, caches=caches) for c in order]
    ok = [d for d in done if d.failure is None]
    given_up, seen = {}, {}
    for _ in range(4):
        for _ in range(40):
            fn(a)
        if not cachefed.withdraw_stormed([d.code for d in ok], tables, given_up, seen, caches=caches):
            break
    for _ in range(300):
        fn(a)
    for _ in range(30):
        fn(units)
    return lambda: fn(units)


fp = footprint.measure(prepare, max_instructions=400_000_000)
res = {
    'name': name, 'engine': 'ladder' if STAGE else 'cachefed', 'units': units, 'instructions': fp.instructions,
    'regions': [(r.name, r.instructions, r.lines, r.pages) for r in fp.regions],
    'c_functions': [(c.library, c.name, c.instructions) for c in fp.c_functions],
    'functions': [(f.qualname, f.kind, f.size, f.instructions, f.executed) for f in fp.functions],
}
json.dump(res, open(out, 'w'))
print(name, 'stage' if STAGE else 'no stage', 'instructions/unit', fp.instructions / units, [(r.name, r.instructions // units) for r in fp.regions][:4], flush=True)
