"""sim2.py PREFIX : sim.py's caches again with a 1024-entry L2 iTLB, and a next-line prefetch variant of the L1i."""
import array
import collections
import pickle
import sys


prefix = sys.argv[1]
meta = pickle.load(open(prefix + '.meta', 'rb'))
pcs = array.array('Q')
with open(prefix + '.pcs', 'rb') as f:
    pcs.frombytes(f.read())
units = meta['units']
n = len(pcs)
half = n // 2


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


l1 = Cache(64, 8)
l2 = Cache(1024, 8)
l1p = Cache(64, 8)      # with next-line prefetch on a miss
l2p = Cache(1024, 8)
itlb1 = Lru(64)
itlb2a = Lru(512)
itlb2b = Lru(1024)
C = collections.Counter()
prev_line = -1
prev_page = -1
for i in range(n - 1):
    pc = pcs[i]
    line = pc >> 6
    if line != prev_line:
        steady = i >= half
        if not l1.access(line):
            h = l2.access(line)
            if steady:
                C['l1i_miss'] += 1
                if not h:
                    C['l2_miss'] += 1
        if not l1p.access(line):
            h = l2p.access(line)
            if steady:
                C['p_l1i_miss'] += 1
                if not h:
                    C['p_l2_miss'] += 1
            if not l1p.access(line + 1):
                l2p.access(line + 1)
        page = pc >> 12
        if page != prev_page:
            if not itlb1.access(page):
                ha = itlb2a.access(page)
                hb = itlb2b.access(page)
                if steady:
                    C['itlb1_miss'] += 1
                    if not ha:
                        C['itlb2_miss_512'] += 1
                    if not hb:
                        C['itlb2_miss_1024'] += 1
            prev_page = page
        prev_line = line
u = units / 2
print(prefix.rsplit('/', 1)[-1])
for k in ('l1i_miss', 'l2_miss', 'p_l1i_miss', 'p_l2_miss', 'itlb1_miss', 'itlb2_miss_512', 'itlb2_miss_1024'):
    print(f'   {k:18} {C[k] / u:10,.0f} /unit')
