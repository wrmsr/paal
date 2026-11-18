"""calltrace.py VARIANT [--asm] [--engine ceval|builtin] : one settled iteration of a callcost.py loop, in order.

The loop is single-stepped under the optimizing tier (or the interpreter); one iteration from the middle of the
run is printed as the runs of instructions it executes, function by function, in the order they execute - so a
call's cost can be read off as what it is made of: the caller's code before the call, each C function on the way
in, the callee's prologue, body and epilogue, each C function on the way out. With --asm every instruction is
printed (generated code disassembled by pyasm, C by objdump).
"""
import bisect
import collections
import os
import subprocess
import sys


sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import callcost  # noqa: E402


N = 200


def capture(variant, engine):
    from paal.tools import footprint
    got = {}
    orig = footprint._report

    def report(pcs, maps, file_starts, functions, code):
        got.update(pcs=pcs, maps=maps, file_starts=file_starts, functions=sorted(functions), code=code)
        return orig(pcs, maps, file_starts, functions, code)

    footprint._report = report
    try:
        callcost.measure(variant, engine, N, whole=True)
    finally:
        footprint._report = orig
    return got


class Symbols:
    def __init__(self, got):
        from paal.tools import footprint
        self._fp = footprint
        self.maps = got['maps']
        self.starts = [m[0] for m in self.maps]
        self.file_starts = got['file_starts']
        self.functions = got['functions']
        self.fstarts = [f[0] for f in self.functions]
        self.code = got['code']
        self._tables: dict = {}
        self._asm: dict = {}

    def where(self, pc):
        """(function name, its start address, the file it is in or '' for generated code)"""
        i = bisect.bisect_right(self.starts, pc) - 1
        if i < 0 or pc >= self.maps[i][1]:
            return ('?', pc, '?')
        name, path = self.maps[i][2], self.maps[i][3]
        if name == self._fp.GENERATED:
            j = bisect.bisect_right(self.fstarts, pc) - 1
            if j >= 0 and pc < self.functions[j][0] + self.functions[j][1]:
                entry, _, kind, qualname = self.functions[j]
                return (f'generated: {qualname} ({kind})', entry, '')
            return ('generated: ?', pc, '')
        if path not in self._tables:
            elf = self._fp._elf_functions(path) if path in self.file_starts else None
            self._tables[path] = None if elf is None else (
                self.file_starts[path] - elf[0], elf[1], [sym[0] for sym in elf[1]])
        table = self._tables[path]
        if table is not None:
            addr = pc - table[0]
            k = bisect.bisect_right(table[2], addr) - 1
            if k >= 0 and addr < table[1][k][0] + max(1, table[1][k][1]):
                return (table[1][k][2], table[1][k][0] + table[0], path)
        return (f'? ({os.path.basename(path)})', pc, path)

    def asm(self, pc):
        name, start, path = self.where(pc)
        if path == '':
            if start not in self._asm:
                from paal.pyasm.arches import Arch
                from paal.pyasm.disasm.sweeps import disassemble
                arch = Arch.AMD64 if self._fp._machine() == 'amd64' else Arch.ARM64
                data = self.code.get(start, b'')
                self._asm[start] = {
                    d.address: d.text for d in disassemble(arch, data, base_address=start, forensic=True)}
            return self._asm[start].get(pc, '?')
        table = self._tables.get(path)
        if table is None:
            return '?'
        key = (path, start)
        if key not in self._asm:
            k = bisect.bisect_right(table[2], start - table[0]) - 1
            lo, size = table[1][k][0], max(1, table[1][k][1])
            out = subprocess.run(
                ['objdump', '-d', '--no-show-raw-insn', f'--start-address={lo:#x}', f'--stop-address={lo + size:#x}',
                 path], capture_output=True, text=True, check=False).stdout
            listing = {}
            for line in out.splitlines():
                head, _, rest = line.partition(':\t')
                try:
                    listing[int(head.strip(), 16) + table[0]] = ' '.join(rest.split())
                except ValueError:
                    continue
            self._asm[key] = listing
        return self._asm[key].get(pc, '?')


def one_iteration(got, sym, variant):
    pcs = got['pcs']
    # an instruction of the loop's own function that runs once an iteration: the anchor
    counts = collections.Counter()
    for pc in pcs:
        name, _, path = sym.where(pc)
        if (path == '' and name.startswith(f'generated: {variant} ')) or (
                path != '' and name.startswith('_PyEval_EvalFrameDefault')):
            counts[pc] += 1
    anchors = sorted(pc for pc, c in counts.items() if N <= c <= N + 2)
    if not anchors:
        raise SystemExit(f'no instruction ran once an iteration (the loop was not compiled?): {counts.most_common(3)}')
    anchor = anchors[0]
    at = [i for i, pc in enumerate(pcs) if pc == anchor]
    k = len(at) // 2
    return pcs[at[k]:at[k + 1]]


def main(argv):
    asm = '--asm' in argv
    engine = 'builtin'
    if '--engine' in argv:
        engine = argv[argv.index('--engine') + 1]
    variant = next(a for a in argv if not a.startswith('--') and a not in ('ceval', 'builtin'))
    got = capture(variant, engine)
    sym = Symbols(got)
    it = one_iteration(got, sym, variant)
    print(f'{variant} under {"the interpreter" if engine == "ceval" else "the optimizing tier"}: '
          f'one iteration, {len(it)} instructions')
    run_name, run = None, []
    totals = collections.Counter()

    def flush():
        if run_name is not None:
            print(f'{len(run):6}  {run_name}')
            if asm:
                for pc in run:
                    print(f'            {pc:#x}  {sym.asm(pc)}')

    for pc in it:
        name = sym.where(pc)[0]
        totals[name] += 1
        if name != run_name:
            flush()
            run_name, run = name, []
        run.append(pc)
    flush()
    print()
    for name, n in totals.most_common():
        print(f'{n:6}  {name}')


if __name__ == '__main__':
    main(sys.argv[1:])
