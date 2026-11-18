"""sim.py PREFIX : simulate an instruction cache, iTLB and BTB over a stepped pc trace; report the steady half."""
import array
import bisect
import collections
import os
import pickle
import sys


sys.path.insert(0, os.getcwd())
from paal.tools import footprint


prefix = sys.argv[1]
meta = pickle.load(open(prefix + '.meta', 'rb'))
pcs = array.array('Q')
with open(prefix + '.pcs', 'rb') as f:
    pcs.frombytes(f.read())
units = meta['units']
n = len(pcs)
half = n // 2

# regions
gen = sorted((e, e + s) for e, s, _, _ in meta['functions'])
gen_starts = [a for a, _ in gen]
maps = sorted((a, b, footprint._region_name(perms, path) or 'other') for a, b, perms, path in meta['maps'])
map_starts = [a for a, _, _ in maps]


def region(pc):
    i = bisect.bisect_right(gen_starts, pc) - 1
    if i >= 0 and pc < gen[i][1]:
        return 'generated'
    i = bisect.bisect_right(map_starts, pc) - 1
    if i >= 0 and pc < maps[i][1]:
        return maps[i][2]
    return 'other'


class Cache:
    def __init__(self, sets, ways):
        self.sets = [[] for _ in range(sets)]
        self.mask = sets - 1
        self.ways = ways

    def access(self, key):
        s = self.sets[key & self.mask]
        if key in s:
            if s[0] != key:
                s.remove(key)
                s.insert(0, key)
            return True
        s.insert(0, key)
        if len(s) > self.ways:
            s.pop()
        return False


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


l1 = Cache(64, 8)        # 32 KB, 8-way
l2 = Cache(1024, 8)      # 512 KB, 8-way (code alone: optimistic)
itlb1 = Lru(64)
itlb2 = Lru(512)
btb1 = Lru(512)
btb2 = Lru(7168)

C = collections.Counter()
R = collections.defaultdict(collections.Counter)
lines2 = set()
srcs2 = set()
prev_line = -1
prev_page = -1
last_region = None
for i in range(n - 1):
    pc = pcs[i]
    steady = i >= half
    line = pc >> 6
    if line != prev_line:
        reg = region(pc)
        last_region = reg
        if steady:
            lines2.add(line)
        if not l1.access(line):
            hit2 = l2.access(line)
            if steady:
                seq = line == prev_line + 1
                C['l1i_miss'] += 1
                R[reg]['l1i_miss'] += 1
                if not seq:
                    C['l1i_miss_nonseq'] += 1
                    R[reg]['l1i_miss_nonseq'] += 1
                if not hit2:
                    C['l2_miss'] += 1
                    R[reg]['l2_miss'] += 1
                    if not seq:
                        C['l2_miss_nonseq'] += 1
        page = pc >> 12
        if page != prev_page:
            if not itlb1.access(page):
                h = itlb2.access(page)
                if steady:
                    C['itlb1_miss'] += 1
                    R[reg]['itlb1_miss'] += 1
                    if not h:
                        C['itlb2_miss'] += 1
                        R[reg]['itlb2_miss'] += 1
            prev_page = page
        prev_line = line
    d = pcs[i + 1] - pc
    if d < 0 or d > 15:
        h1 = btb1.access(pc)
        h2 = btb2.access(pc)
        if steady:
            C['taken'] += 1
            R[last_region]['taken'] += 1
            srcs2.add(pc)
            if not h1:
                C['btb1_miss'] += 1
                R[last_region]['btb1_miss'] += 1
            if not h2:
                C['btb2_miss'] += 1
                R[last_region]['btb2_miss'] += 1
    if steady:
        R[last_region]['instr'] += 1

u = units / 2
print(f'{os.path.basename(prefix)}: steady half = {u:g} units, {(n - half) / u:,.0f} instructions/unit')
print(f'   distinct code lines {len(lines2):,} ({len(lines2) * 64 / 1024:.0f} KB), distinct taken-branch sites {len(srcs2):,}')
for k in ('l1i_miss', 'l1i_miss_nonseq', 'l2_miss', 'l2_miss_nonseq', 'itlb1_miss', 'itlb2_miss', 'taken', 'btb1_miss', 'btb2_miss'):
    print(f'   {k:18} {C[k] / u:10,.0f} /unit')
print('   by region (per unit):            instr    l1i_miss  nonseq   l2_miss  itlb1  taken  btb1_miss btb2_miss')
for reg, c in sorted(R.items(), key=lambda t: -t[1]['instr']):
    print(f"   {reg:22} {c['instr'] / u:12,.0f} {c['l1i_miss'] / u:9,.0f} {c['l1i_miss_nonseq'] / u:7,.0f} {c['l2_miss'] / u:9,.0f} {c['itlb1_miss'] / u:6,.0f} {c['taken'] / u:7,.0f} {c['btb1_miss'] / u:9,.0f} {c['btb2_miss'] / u:9,.0f}")
