"""brkind.py PREFIX : a stepped trace's branches by kind and by where they are (amd64), from brtrace.py's output.

Per unit of work over the steady half of the trace: how many of each kind ran, how many were taken, at how many
different sites - and which taken ones a target buffer of this CPU's size (7,168 entries, least recently used: a
model) would have had no entry for. A conditional branch with no entry is predicted not taken, so a taken one is a
mispredict; a direct jump or call with none is redirected at decode; an indirect one has no target to predict.
Returns go through a 32-entry return stack. User space only: the stepper does not see the kernel.
"""
import array
import bisect
import collections
import pickle
import struct
import sys


prefix = sys.argv[1]
with open(prefix + '.meta', 'rb') as f:
    meta = pickle.load(f)
pcs = array.array('Q')
with open(prefix + '.pcs', 'rb') as f:
    pcs.frombytes(f.read())
units = meta['units']
n = len(pcs)
half = n // 2

functions = sorted(meta['functions'])
fstarts = [f[0] for f in functions]
code = meta['code']
maps = sorted(meta['maps'])
mstarts = [m[0] for m in maps]
file_starts = meta['file_starts']

_EHDR = struct.Struct('<16sHHIQQQIHHHHHH')
_PHDR = struct.Struct('<IIQQQQQQ')


class Elf:
    def __init__(self, path, start):
        with open(path, 'rb') as f:
            self.data = f.read()
        _, _, _, _, _, phoff, _, _, _, phentsize, phnum, _, _, _ = _EHDR.unpack_from(self.data)
        self.segs = []
        first = None
        for i in range(phnum):
            p_type, _, p_offset, p_vaddr, _, p_filesz, _, _ = _PHDR.unpack_from(self.data, phoff + i * phentsize)
            if p_type == 1:
                if first is None:
                    first = p_vaddr & ~0xFFF
                self.segs.append((p_vaddr, p_vaddr + p_filesz, p_offset))
        self.bias = start - (first or 0)

    def at(self, pc):
        v = pc - self.bias
        for lo, hi, off in self.segs:
            if lo <= v < hi:
                return self.data[v - lo + off:v - lo + off + 16]
        return b''


elfs = {}


def bytes_at(pc):
    """(region, the 16 bytes at pc) - region None where the bytes cannot be had."""
    j = bisect.bisect_right(fstarts, pc) - 1
    if j >= 0 and pc < functions[j][0] + functions[j][1]:
        entry = functions[j][0]
        return 'generated', code[entry][pc - entry:pc - entry + 16] if entry in code else b''
    i = bisect.bisect_right(mstarts, pc) - 1
    if i < 0 or pc >= maps[i][1]:
        return 'elsewhere', b''
    _, _, name, path = maps[i]
    if not path or path not in file_starts:
        return name, b''
    if path not in elfs:
        try:
            elfs[path] = Elf(path, file_starts[path])
        except (OSError, struct.error):
            elfs[path] = None
    e = elfs[path]
    return name, e.at(pc) if e is not None else b''


_PREFIXES = frozenset((0x26, 0x2E, 0x36, 0x3E, 0x64, 0x65, 0x66, 0xF2, 0xF3))


def classify(b):
    """(kind, length) of the branch instruction these bytes start with, or None. Length None where not needed."""
    i = 0
    while i < len(b) and b[i] in _PREFIXES:
        i += 1
    if i < len(b) and 0x40 <= b[i] <= 0x4F:
        i += 1
    if i >= len(b):
        return None
    op = b[i]
    if 0x70 <= op <= 0x7F or 0xE0 <= op <= 0xE3:
        return 'jcc', i + 2
    if op == 0x0F and i + 1 < len(b) and 0x80 <= b[i + 1] <= 0x8F:
        return 'jcc', i + 6
    if op == 0xEB:
        return 'jmp', i + 2
    if op == 0xE9:
        return 'jmp', i + 5
    if op == 0xE8:
        return 'call', i + 5
    if op == 0xC3:
        return 'ret', i + 1
    if op == 0xC2:
        return 'ret', i + 3
    if op == 0xFF and i + 1 < len(b):
        r = (b[i + 1] >> 3) & 7
        if r == 2:
            return 'icall', None
        if r == 4:
            return 'ijmp', None
    return None


class Lru:
    def __init__(self, cap):
        self.d = collections.OrderedDict()
        self.cap = cap

    def access(self, key):
        d = self.d
        if key in d:
            d.move_to_end(key)
            return True
        d[key] = None
        if len(d) > self.cap:
            d.popitem(last=False)
        return False


btb = Lru(7168)
last_target = {}
ras = collections.deque(maxlen=32)
info = {}        # pc -> (region, kind, length) for branches, None for anything else
unknown = collections.Counter()

C = collections.defaultdict(collections.Counter)      # (region, kind) -> counters
sites = collections.defaultdict(set)
taken_sites = collections.defaultdict(set)
shape = collections.Counter()                         # generated code's taken conditionals, by direction and reach
g_run = collections.Counter()                         # generated code's conditionals, by site
g_taken = collections.Counter()
g_absent = collections.Counter()

for i in range(n - 1):
    p = pcs[i]
    t = info.get(p, 0)
    if t == 0:
        region, b = bytes_at(p)
        k = classify(b) if b else None
        if not b:
            unknown[region] += 1
        t = info[p] = None if k is None else (region, k[0], k[1])
    if t is None:
        continue
    region, kind, length = t
    q = pcs[i + 1]
    steady = i >= half
    key = (region, kind)
    if kind == 'jcc':
        taken = q != p + length
        if steady:
            C[key]['run'] += 1
            sites[key].add(p)
            if region == 'generated':
                g_run[p] += 1
        if not taken:
            continue
        had = btb.access(p)
        if steady:
            C[key]['taken'] += 1
            taken_sites[key].add(p)
            if not had:
                C[key]['absent'] += 1
            if region == 'generated':
                g_taken[p] += 1
                if not had:
                    g_absent[p] += 1
                d = q - p
                shape[('back' if d < 0 else 'forward, at most 64 bytes' if d <= 64 else 'forward, further'),
                      'absent' if not had else 'known'] += 1
        continue
    had = btb.access(p)
    if steady:
        C[key]['run'] += 1
        C[key]['taken'] += 1
        sites[key].add(p)
        taken_sites[key].add(p)
        if kind != 'ret' and not had:
            C[key]['absent'] += 1
    if kind in ('call', 'icall'):
        # the return address: the next instruction - for an indirect call its length is not decoded, so the
        # address is learned from the matching return and only the depth is modelled
        ras.append(p + length if length is not None else None)
    if kind in ('icall', 'ijmp'):
        if steady and had and last_target.get(p) != q:
            C[key]['other target'] += 1
        last_target[p] = q
    if kind == 'ret':
        if ras:
            want = ras.pop()
            if steady and want is not None and want != q:
                C[key]['return stack wrong'] += 1
        elif steady:
            C[key]['return stack empty'] += 1

u = units / 2
name = prefix.rsplit('/', 1)[-1]
print(f'{name}: steady half = {u:g} units, {(n - half) / u:,.0f} instructions a unit')
if unknown:
    print('   distinct addresses with no bytes to read: ' + ', '.join(f'{r} {c}' for r, c in unknown.most_common()))
kinds = ('jcc', 'jmp', 'call', 'icall', 'ijmp', 'ret')
regions = sorted({r for r, _ in C}, key=lambda r: -sum(C[(r, k)]['run'] for k in kinds))
print(f'   {"per unit":34} {"run":>9} {"taken":>9} {"sites":>8} {"taken sites":>11} {"no entry":>9} {"other target":>12}')
tot = collections.defaultdict(collections.Counter)
for r in regions:
    for k in kinds:
        c = C[(r, k)]
        if not c['run']:
            continue
        other = c['other target'] + c['return stack wrong'] + c['return stack empty']
        print(f'   {r + ": " + k:34} {c["run"] / u:9,.0f} {c["taken"] / u:9,.0f} {len(sites[(r, k)]):8,} '
              f'{len(taken_sites[(r, k)]):11,} {c["absent"] / u:9,.0f} {other / u:12,.0f}')
        for f in ('run', 'taken', 'absent'):
            tot[k][f] += c[f]
        tot[k]['other'] += other
        tot[k]['sites'] += len(sites[(r, k)])
        tot[k]['taken sites'] += len(taken_sites[(r, k)])
for k in kinds:
    c = tot[k]
    print(f'   {"all: " + k:34} {c["run"] / u:9,.0f} {c["taken"] / u:9,.0f} {c["sites"]:8,} {c["taken sites"]:11,} '
          f'{c["absent"] / u:9,.0f} {c["other"] / u:12,.0f}')
print(f'   all taken sites: {sum(tot[k]["taken sites"] for k in kinds):,}')
if shape:
    print('   generated code, taken conditionals a unit: ' + ', '.join(
        f'{d} ({h}) {c / u:,.0f}' for (d, h), c in sorted(shape.items(), key=lambda t: -t[1])))
if g_run:
    b = collections.defaultdict(collections.Counter)
    for site, run in g_run.items():
        share = g_taken[site] / run
        k = 'never taken' if share == 0 else 'always taken' if share == 1 else 'taken sometimes'
        b[k]['sites'] += 1
        b[k]['run'] += run
        b[k]['taken'] += g_taken[site]
        b[k]['absent'] += g_absent[site]
    print('   generated code\'s conditionals by site:      sites       run     taken  no entry   (run, taken, no entry: a unit)')
    for k in ('never taken', 'always taken', 'taken sometimes'):
        c = b[k]
        print(f'      {k:36} {c["sites"]:8,} {c["run"] / u:9,.0f} {c["taken"] / u:9,.0f} {c["absent"] / u:9,.0f}')
