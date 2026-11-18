"""brwhat.py PREFIX [N] : what generated code's always-taken conditionals jump over, and what its indirect calls are.

For each conditional site in generated code that was taken every time it ran (steady half): the instructions between
it and its target (what it skips), as mnemonics; the N most common shapes, by taken executions a unit. And the
instructions just before an indirect call (how the target got into the register).
"""
import array
import bisect
import collections
import pickle
import sys


sys.path.insert(0, '.')
from paal.pyasm.arches import Arch
from paal.pyasm.disasm.sweeps import disassemble


prefix = sys.argv[1]
top = int(sys.argv[2]) if len(sys.argv) > 2 else 25
meta = pickle.load(open(prefix + '.meta', 'rb'))
pcs = array.array('Q')
pcs.frombytes(open(prefix + '.pcs', 'rb').read())
units = meta['units']
n = len(pcs)
half = n // 2
u = units / 2
functions = sorted(meta['functions'])
fstarts = [f[0] for f in functions]
code = meta['code']

dis = {}       # entry -> ({address: index}, [DecodedInstruction])


def fn_of(pc):
    j = bisect.bisect_right(fstarts, pc) - 1
    if j >= 0 and pc < functions[j][0] + functions[j][1] and functions[j][0] in code:
        return functions[j]
    return None


def listing(f):
    entry = f[0]
    if entry not in dis:
        ins = disassemble(Arch.AMD64, code[entry], forensic=True)
        dis[entry] = ({d.address: i for i, d in enumerate(ins)}, ins)
    return dis[entry]


run = collections.Counter()
taken = collections.Counter()
target = {}
icall = collections.Counter()
for i in range(half, n - 1):
    p = pcs[i]
    f = fn_of(p)
    if f is None:
        continue
    index, ins = listing(f)
    k = index.get(p - f[0])
    if k is None:
        continue
    d = ins[k]
    mn = d.mnemonic or ''
    if mn.startswith('j') and mn != 'jmp':
        run[p] += 1
        if pcs[i + 1] != p + len(d.data):
            taken[p] += 1
            target[p] = pcs[i + 1]
    elif mn.startswith('call'):
        icall[p] += 1

shapes = collections.Counter()
example = {}
kinds = collections.Counter()
for p, r in run.items():
    if taken[p] != r:
        continue
    f = fn_of(p)
    index, ins = listing(f)
    k = index[p - f[0]]
    t = target[p] - f[0]
    if t <= p - f[0]:
        key = (ins[k].mnemonic, '(backward)')
    else:
        skipped = []
        j = k + 1
        while j < len(ins) and ins[j].address < t and len(skipped) < 12:
            skipped.append(ins[j].mnemonic or '?')
            j += 1
        more = j < len(ins) and ins[j].address < t
        prev = ins[k - 1].mnemonic if k else ''
        key = (f'{prev}; {ins[k].mnemonic}', ' '.join(skipped) + (' ...' if more else ''))
    shapes[(f[2], key)] += r
    kinds[f[2]] += r
    example.setdefault((f[2], key), (f[3], p - f[0]))

print(f'{prefix.rsplit("/", 1)[-1]}: always-taken conditionals in generated code, taken executions a unit by function kind: '
      + ', '.join(f'{k} {c / u:,.0f}' for k, c in kinds.most_common()))
for (kind, (br, skipped)), c in shapes.most_common(top):
    q, off = example[(kind, (br, skipped))]
    print(f'   {c / u:7,.0f}  [{kind}] {br:16} over: {skipped[:110]}    e.g. {q}+{off:#x}')

before = collections.Counter()
for p, c in icall.items():
    f = fn_of(p)
    index, ins = listing(f)
    k = index[p - f[0]]
    before[(f[2], ' | '.join(d.text.split('#')[0].strip()[:40] for d in ins[max(0, k - 1):k + 1]))] += c
print('   calls in generated code, a unit: ' + f'{sum(icall.values()) / u:,.0f}')
shape2 = collections.Counter()
for (kind, text), c in before.items():
    import re
    shape2[(kind, re.sub(r'0x[0-9a-f]+|\$-?\d+', 'N', text))] += c
for (kind, text), c in shape2.most_common(8):
    print(f'   {c / u:7,.0f}  [{kind}] {text}')
