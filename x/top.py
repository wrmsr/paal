import json
import sys


f = sys.argv[1]; top = int(sys.argv[2]) if len(sys.argv) > 2 else 40
d = json.load(open(f))
u = d['units']; tot = d['instructions']
print(f"{d['name']} {d['engine']}: {tot / u:,.0f} instructions/unit")
for n, i, l, p in d['regions']:
    print(f'   region {n:18} {i / u:12,.0f} {i / tot * 100:5.1f}%  lines {l} pages {p}')
acc = 0
for lib, name, i in d['c_functions'][:top]:
    acc += i
    print(f'   {lib:10} {name[:60]:60} {i / u:10,.0f} {i / tot * 100:5.1f}%  cum {acc / tot * 100:5.1f}%')
if d['functions']:
    g = sum(x[3] for x in d['functions'])
    print(f"   generated functions: {len(d['functions'])}, bytes entered {sum(x[4] for x in d['functions']):,} of {sum(x[2] for x in d['functions']):,}")
