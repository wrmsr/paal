"""cacheprof.py WORKLOAD : how much of what a real workload executes has the interpreter specialized (no hook)?"""
import collections, dis, opcode, os, sys
sys.path.insert(0, os.getcwd())
from paal.tools import bench
name = sys.argv[1]
src, arg = bench.SUITES['real'][name]
fn, a = bench._make(src, arg)
for _ in range(200):
    fn(a)
mon = sys.monitoring
TOOL = 3
mon.use_tool_id(TOOL, 'cacheprof')
E = mon.events
counts = collections.Counter()
def on_instr(code, offset):
    counts[(code, offset)] += 1
mon.register_callback(TOOL, E.INSTRUCTION, on_instr)
mon.set_events(TOOL, E.INSTRUCTION)
fn(a)
mon.set_events(TOOL, 0)
mon.free_tool_id(TOOL)
for _ in range(400):
    fn(a)

SPEC = {s: head for head, specs in opcode._specializations.items() for s in specs}
HEADS = set(opcode._specializations)
by_code = collections.defaultdict(dict)
for (code, off), n in counts.items():
    by_code[code][off] = n
fam = collections.defaultdict(collections.Counter)      # head -> Counter[adaptive opname] (dynamic)
unspec = collections.Counter()
total = 0
for code, offs in by_code.items():
    base = {i.offset: i.opname for i in dis.get_instructions(code)}
    for ins in dis.get_instructions(code, adaptive=True):
        n = offs.get(ins.offset)
        if not n:
            continue
        total += n
        head = base.get(ins.offset, ins.opname)
        if head in HEADS:
            fam[head][ins.opname] += n
            if ins.opname == head:
                unspec[(code.co_qualname, code.co_filename.rsplit('/', 1)[-1], ins.positions.lineno if ins.positions else 0, head, str(ins.argrepr)[:30])] += n
print(f'=== {name}: {total / a:,.0f} bytecode instructions per unit; of them in adaptive families:')
allfam = sum(sum(c.values()) for c in fam.values())
allspec = sum(n for h, c in fam.items() for op, n in c.items() if op != h)
print(f'    {allfam / a:,.0f} ({allfam / total * 100:.0f}%), specialized {allspec / allfam * 100:.1f}%')
print(f'    {"family":22} {"per unit":>9} {"specialized":>11}   forms (share of the family)')
for h, c in sorted(fam.items(), key=lambda t: -sum(t[1].values())):
    n = sum(c.values())
    if n / a < 1:
        continue
    spec = n - c.get(h, 0)
    forms = ', '.join(f'{op.replace(h + "_", "")} {m / n * 100:.0f}%' for op, m in c.most_common(5) if op != h)
    print(f'    {h:22} {n / a:9.1f} {spec / n * 100:10.1f}%   {forms}')
print('    the unspecialized, by weight:')
for (q, f, line, head, arg_), n in unspec.most_common(14):
    print(f'      {n / a:7.1f}  {head:12} {arg_:30} {q} ({f}:{line})')
