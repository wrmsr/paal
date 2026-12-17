import os
import sys


sys.path.insert(0, os.getcwd())
from paal.tools.bench import bench


for name in sys.argv[1:]:
    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    for _ in range(50):
        fn(a)
    mon = sys.monitoring
    mon.use_tool_id(3, 'd')
    seen = set(); total = [0]; codes = set()
    def on_instr(code, offset):
        seen.add((code, offset)); total[0] += 1; codes.add(code)
    mon.register_callback(3, mon.events.INSTRUCTION, on_instr)
    mon.set_events(3, mon.events.INSTRUCTION)
    fn(a)
    mon.set_events(3, 0)
    mon.free_tool_id(3)
    print(f'{name}: {total[0] / a:,.0f} bytecode instructions per unit; {len(seen):,} distinct over the {a} units of one call, in {len(codes)} code objects')
