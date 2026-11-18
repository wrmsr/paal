"""
Reads of a register that some path to them has not written, in a function's machine code (amd64).

    objdump -D -b binary -mi386:x86-64 code.bin > code.s
    ./python x/regcheck.py code.s

For a crash in generated code that looks like a register holding what it never should: is it the code's doing? A
forward must-analysis over the basic blocks of one function, as objdump lists it: at entry every register is
defined; a call leaves the caller-saved ones undefined and defines rax; an instruction that reads a register no
path has written since is reported. Rough where it has to be (an instruction it does not know both reads and
writes its last operand), and it says nothing of memory.

(docs/75: it cleared 374 functions of one crashed run's code in a minute - the code was what the compiler meant; the
compiler had been told a wrong `len`.)
"""
import re
import sys

FULL = {}
for names in (
        ('rax', 'eax', 'ax', 'al', 'ah'), ('rbx', 'ebx', 'bx', 'bl', 'bh'), ('rcx', 'ecx', 'cx', 'cl', 'ch'),
        ('rdx', 'edx', 'dx', 'dl', 'dh'), ('rsi', 'esi', 'si', 'sil'), ('rdi', 'edi', 'di', 'dil'),
        ('rbp', 'ebp', 'bp', 'bpl'), ('rsp', 'esp', 'sp', 'spl')):
    for n in names:
        FULL[n] = names[0]
for k in range(8, 16):
    for suf in ('', 'd', 'w', 'b'):
        FULL[f'r{k}{suf}'] = f'r{k}'
for k in range(16):
    FULL[f'xmm{k}'] = f'xmm{k}'
CALLER_SAVED = {'rax', 'rcx', 'rdx', 'rsi', 'rdi', 'r8', 'r9', 'r10', 'r11'} | {f'xmm{k}' for k in range(16)}
ALL = set(FULL.values())

NOWRITE = ('cmp', 'test', 'ucomis', 'comis', 'bt')
JCC = re.compile(r'^j[a-z]+$')


def regs_in(operand):
    return {FULL[m] for m in re.findall(r'%([a-z0-9]+)', operand) if m in FULL}


def parse(path):
    insts = []
    for line in open(path):
        m = re.match(r'\s*([0-9a-f]+):\t[0-9a-f ]+\t(\S+)\s*(.*)$', line)
        if not m:
            continue
        addr, op, args = int(m.group(1), 16), m.group(2), m.group(3).strip()
        args = re.sub(r'\s*[#<].*$', '', args)
        insts.append((addr, op, args))
    return insts


def split_operands(args):
    out, depth, cur = [], 0, ''
    for ch in args:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def effect(op, args):
    """(reads, writes, kills_caller_saved)"""
    ops = split_operands(args)
    reads, writes = set(), set()
    if op.startswith('call'):
        return regs_in(args) | {'rsp'}, {'rax'}, True
    if op in ('ret', 'leave', 'nop', 'endbr64', 'ud2', 'cqto', 'cltq', 'cltd', 'cdqe', 'cqo') or op.startswith('nop'):
        if op in ('cqto', 'cqo', 'cltd'):
            return {'rax'}, {'rdx'}, False
        if op in ('cltq', 'cdqe'):
            return {'rax'}, {'rax'}, False
        return set(), set(), False
    if op.startswith('push'):
        return regs_in(args), set(), False
    if op.startswith('pop'):
        return set(), regs_in(args), False
    if op.startswith('j'):
        return regs_in(args), set(), False
    if op.startswith(('idiv', 'div')):
        return regs_in(args) | {'rax', 'rdx'}, {'rax', 'rdx'}, False
    if op.startswith('set'):
        return set(), regs_in(args), False
    if not ops:
        return set(), set(), False
    dst = ops[-1]
    srcs = ops[:-1]
    for s in srcs:
        reads |= regs_in(s)
    if '(' in dst:
        reads |= regs_in(dst)  # a memory destination: its address registers are read
    else:
        d = regs_in(dst)
        if op.startswith(NOWRITE):
            reads |= d
        elif (
                (op.startswith(('mov', 'lea', 'cvt', 'pxor')) and not op.startswith('movs')) or
                op.startswith(('movslq', 'movsbq', 'movswq', 'movsbl', 'movswl', 'movsd', 'movss'))
        ):
            writes |= d  # a pure definition
        elif op.startswith('xchg'):
            reads |= d
            writes |= d | regs_in(srcs[0]) if srcs and '(' not in srcs[0] else d
        elif op.startswith(('xor', 'sub', 'pxor')) and srcs and srcs[0] == dst:
            writes |= d  # the zeroing idiom
        elif op.startswith('cmov'):
            reads |= d
            writes |= d
        elif len(ops) == 1:
            reads |= d  # neg, not, inc, dec, shl by one...
            writes |= d
        else:
            reads |= d
            writes |= d
    return reads, writes, False


def main(path):
    insts = parse(path)
    if not insts:
        print('no instructions')
        return
    addrs = [a for a, _, _ in insts]
    index = {a: n for n, a in enumerate(addrs)}
    leaders = {0}
    for n, (a, op, args) in enumerate(insts):
        if op.startswith('j'):
            m = re.match(r'0x([0-9a-f]+)$', args)
            if m and int(m.group(1), 16) in index:
                leaders.add(index[int(m.group(1), 16)])
            if n + 1 < len(insts):
                leaders.add(n + 1)
        elif op in ('ret', 'ud2') and n + 1 < len(insts):
            leaders.add(n + 1)
    starts = sorted(leaders)
    block_of = {}
    blocks = []
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else len(insts)
        blocks.append((s, e))
        for n in range(s, e):
            block_of[n] = k
    succs = [[] for _ in blocks]
    for k, (s, e) in enumerate(blocks):
        a, op, args = insts[e - 1]
        if op.startswith('j'):
            m = re.match(r'0x([0-9a-f]+)$', args)
            if m and int(m.group(1), 16) in index:
                succs[k].append(block_of[index[int(m.group(1), 16)]])
            if op != 'jmp' and e < len(insts):
                succs[k].append(block_of[e])
        elif op in ('ret', 'ud2'):
            pass
        elif e < len(insts):
            succs[k].append(block_of[e])
    preds = [[] for _ in blocks]
    for k, ss in enumerate(succs):
        for s in ss:
            preds[s].append(k)

    def run(k, state, report):
        s, e = blocks[k]
        for n in range(s, e):
            a, op, args = insts[n]
            reads, writes, kills = effect(op, args)
            missing = reads - state - {'rsp', 'rbp'}
            if missing and report is not None:
                report.append((a, op, args, sorted(missing)))
            if kills:
                state = state - CALLER_SAVED
            state = state | writes
        return state

    out = [set(ALL) for _ in blocks]
    changed = True
    while changed:
        changed = False
        for k in range(len(blocks)):
            if k == 0:
                state = set(ALL)
            elif preds[k]:
                state = set(ALL)
                for p in preds[k]:
                    state &= out[p]
            else:
                state = set(ALL)
            new = run(k, set(state), None)
            if new != out[k]:
                out[k] = new
                changed = True
    report = []
    for k in range(len(blocks)):
        if k == 0:
            state = set(ALL)
        elif preds[k]:
            state = set(ALL)
            for p in preds[k]:
                state &= out[p]
        else:
            continue
        run(k, set(state), report)
    print(
        f'{len(insts)} instructions, {len(blocks)} blocks, '
        f'{len(report)} reads of a register not defined on every path',
    )
    for a, op, args, missing in report[:40]:
        print(f'  {a:#x}: {op} {args}   <- {", ".join(missing)}')


if __name__ == '__main__':
    main(sys.argv[1])
