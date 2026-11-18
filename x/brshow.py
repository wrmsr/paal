"""brshow.py PREFIX QUALNAME OFFSET [BEFORE AFTER] : the listing around one site of one compiled function."""
import pickle
import sys


sys.path.insert(0, '.')
from paal.pyasm.arches import Arch
from paal.pyasm.disasm.sweeps import disassemble


meta = pickle.load(open(sys.argv[1] + '.meta', 'rb'))
q, off = sys.argv[2], int(sys.argv[3], 16)
before = int(sys.argv[4]) if len(sys.argv) > 4 else 6
after = int(sys.argv[5]) if len(sys.argv) > 5 else 22
for entry, size, kind, qual in meta['functions']:
    if qual == q and entry in meta['code']:
        ins = disassemble(Arch.AMD64, meta['code'][entry], forensic=True)
        k = next((i for i, d in enumerate(ins) if d.address == off), None)
        if k is None:
            continue
        print(f'{qual} [{kind}] size {size}')
        for d in ins[max(0, k - before):k + after]:
            print(f'   {"=>" if d.address == off else "  "} {d.address:#7x}  {d.text}')
        break
