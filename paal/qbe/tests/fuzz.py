"""
Random programs against a backend: what the code qbe emits for a target computes, compared with what the IL means.

    python -m paal.qbe.tests.fuzz                         seeds 0..199, arm64 (cross compiled, run under qemu)
    python -m paal.qbe.tests.fuzz --target amd64          amd64, run natively
    python -m paal.qbe.tests.fuzz --target rv64           rv64, cross assembled and run under qemu
    python -m paal.qbe.tests.fuzz --direct                use the JIT's assembler and emit ELF objects
    python -m paal.qbe.tests.fuzz --direct --fast         exercise first-tier code generation
    python -m paal.qbe.tests.fuzz --seeds 200 1200 --jobs 12
    python -m paal.qbe.tests.fuzz --show 17               seed 17's IL

A program is a few functions `l f(l p, l a, l b, l c, l d)`, `p` pointing at a buffer the driver maps at a fixed
address and fills with a pattern. A function is straight-line arithmetic in both integer classes over constants picked
from the edges of the immediate encodings (and anything else), loads and stores at offsets picked from the edges of
the addressing forms, compares as values and as branches, diamonds joined by phis, short loops, and calls to a C
helper - and every value it made that reaches its end is mixed into its result, so that far more values are live than
there are registers. Nothing in it is undefined: no division, and a shift's count is taken modulo the width, as
all three targets' instructions take it.

`expected` is the oracle: an interpreter of exactly this IL, in Python, with no backend in it. The driver calls every
function with a few argument tuples and prints each result and a hash of the buffer. A program passes when what it
prints is what `expected` returns. Cross targets need a cross compiler and qemu (harness.find_cross).

test_fuzz.py runs a few seeds on each target, including the alias offset overflow (19) and a partially overlapping
sign-extending load (72). The default goes through the system assembler. With --direct the compiler produces an
object itself, so the same oracle also checks instruction encoding, branch resolution and relocations.
"""
import concurrent.futures as cf
import functools
import io
import itertools
import os.path
import random
import re
import subprocess
import sys
import tempfile
import typing as ta

from ...asm.arches import Arch
from ...asm.objfmts.elf.writing import ElfWriter
from ...utils import dataclasses as dc
from ..arch.amd64 import targ as amd64_targ
from ..arch.arm64 import targ as arm64_targ
from ..arch.rv64 import targ as rv64_targ
from ..driver import Driver
from ..emit.asm import AsmOut
from ..ir.check import nn
from ..ir.options import CompileOptions
from . import harness


M64 = (1 << 64) - 1
M32 = (1 << 32) - 1

BUFFER_ADDRESS = 0x20000000
BUFFER_SIZE = 40064

INPUTS: ta.Sequence[tuple[int, int, int, int]] = (
    (0, 0, 0, 0),
    (1, 2, 3, 4),
    (0xFFFFFFFFFFFFFFFF, 0x8000000000000000, 0x7FFFFFFF, 0x100000000),
    (0x123456789ABCDEF0, 0xFEDCBA9876543210, 4096, 0xFFF),
    (0xFFFFFFFF, 0x80000000, 255, 0xFF00FF00FF00FF00),
)

_CONSTS: ta.Sequence[int] = (
    0, 1, 2, 3, 4, 5, 7, 8, 12, 15, 16, 24, 31, 32, 33, 63, 64, 255, 256, 4095, 4096, 4097, 0xFFF000, 0xFFF001,
    0xFFFFFF, 0x1000000, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0x100000000, 0xFF00, 0xFF0000, 0x5555555555555555,
    0xAAAAAAAAAAAAAAAA, 0x0F0F0F0F0F0F0F0F, 0x7FFFFFFFFFFFFFFF, -1, -2, -3, -4, -8, -255, -256, -4095, -4096, -4097,
    -0xFFF000, -0x1000000, -0x80000000, -0x8000000000000000, 0xFFFF0000FFFF0000, 0x123456789ABCDEF,
)
_OFFSETS: ta.Sequence[int] = (
    0, 1, 2, 3, 4, 8, 12, 16, 24, 32, 255, 256, 257, 4092, 4094, 4095, 4096, 4104, 8190, 16380, 16384, 32752, 32760,
    32764, 32768, 32776,
)
_SHIFTS_L: ta.Sequence[int] = (0, 1, 2, 7, 31, 32, 33, 62, 63, 64, 65)
_SHIFTS_W: ta.Sequence[int] = (0, 1, 2, 7, 30, 31, 32, 33, 63, 64)
_LOADS: ta.Sequence[str] = ('loadsb', 'loadub', 'loadsh', 'loaduh', 'loadsw', 'loaduw', 'loadl')
_LOADS_W: ta.Sequence[str] = ('loadsb', 'loadub', 'loadsh', 'loaduh', 'loadw')
_STORES: ta.Sequence[tuple[str, str]] = (('storeb', 'w'), ('storeh', 'w'), ('storew', 'w'), ('storel', 'l'))
_BINOPS: ta.Sequence[str] = ('add', 'sub', 'and', 'or', 'xor', 'mul', 'shl', 'shr', 'sar')
_SHIFTS: ta.AbstractSet[str] = frozenset(['shl', 'shr', 'sar'])
_CMPS: ta.Sequence[str] = ('ceq', 'cne', 'cslt', 'csle', 'csgt', 'csge', 'cult', 'cule', 'cugt', 'cuge')
_EXTS: ta.Sequence[str] = ('extsw', 'extuw', 'extsb', 'extub', 'extsh', 'extuh')
_MASKS: ta.Sequence[int] = (1, 2, 3, 4, 7, 8, 64, 255, 256, 1 << 31, 1 << 32, 1 << 63)

_SIZES: ta.Mapping[str, int] = frozendict({'b': 1, 'h': 2, 'w': 4, 'l': 8})


##
# The generator


def _signed(v: int, bits: int) -> int:
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


class _Gen:
    def __init__(self, rng: random.Random, name: str) -> None:
        super().__init__()

        self._r = rng
        self._name = name
        self._lines: list[str] = []
        self._ntmp = 0
        self._nblk = 0
        self._blk = 'start'
        self._ls = ['%a', '%b', '%c', '%d']  # the l values in scope
        self._ws: list[str] = []  # the w values

    def _tmp(self) -> str:
        self._ntmp += 1
        return f'%t{self._ntmp}'

    def _label(self) -> str:
        self._nblk += 1
        return f'b{self._nblk}'

    def _emit(self, s: str) -> None:
        self._lines.append('\t' + s)

    def _start(self, label: str) -> None:
        self._lines.append(f'@{label}')
        self._blk = label

    def _const(self) -> int:
        r = self._r
        if r.random() < 0.15:
            return r.randrange(-(1 << 63), 1 << 63)
        if r.random() < 0.2:
            return r.randrange(4200)
        return _signed(r.choice(_CONSTS), 64)

    def _l(self) -> str:
        return self._r.choice(self._ls)

    def _w(self) -> str:
        # (an l does where a w is wanted: its low word)
        if self._ws and self._r.random() < 0.7:
            return self._r.choice(self._ws)
        return self._l()

    def _of(self, cls: str) -> str:
        return self._l() if cls == 'l' else self._w()

    def _addr(self) -> str:
        off = self._r.choice(_OFFSETS)
        a = self._tmp()
        self._emit(f'{a} =l add %p, {off}' if self._r.random() < 0.5 else f'{a} =l add {off}, %p')
        return a

    def _binop(self, cls: str) -> None:
        r = self._r
        op = r.choice(_BINOPS)
        x = self._of(cls)
        y = str(self._const()) if r.random() < 0.6 else self._of(cls)
        if op in _SHIFTS:
            if not y.startswith('%'):
                y = str(r.choice(_SHIFTS_L if cls == 'l' else _SHIFTS_W))
        elif r.random() < 0.25:
            x, y = y, x
        v = self._tmp()
        self._emit(f'{v} ={cls} {op} {x}, {y}')
        (self._ls if cls == 'l' else self._ws).append(v)

    def _load(self, a: str) -> None:
        v = self._tmp()
        if self._r.random() < 0.7:
            self._emit(f'{v} =l {self._r.choice(_LOADS)} {a}')
            self._ls.append(v)
        else:
            self._emit(f'{v} =w {self._r.choice(_LOADS_W)} {a}')
            self._ws.append(v)

    def _store(self, a: str) -> None:
        op, cls = self._r.choice(_STORES)
        self._emit(f'{op} {self._of(cls)}, {a}')

    def _stmt(self) -> None:
        r = self._r
        k = r.random()
        if k < 0.34:
            self._binop('l')
        elif k < 0.5:
            self._binop('w')
        elif k < 0.62:
            # a compare, as a value
            cls = r.choice('lw')
            x = self._of(cls)
            y = str(r.choice([0, 0, 0, 1, -1, 5, 4095, 4096, -4096, self._const()])) if r.random() < 0.7 \
                else self._of(cls)
            if r.random() < 0.2:
                x, y = y, x
            v = self._tmp()
            self._emit(f'{v} =w {r.choice(_CMPS)}{cls} {x}, {y}')
            self._ws.append(v)
        elif k < 0.78:
            a = self._addr()
            self._load(a)
            if r.random() < 0.3:
                # the same address again: another access - or the address as a value
                again = r.random()
                if again < 0.5:
                    self._load(a)
                elif again < 0.75:
                    self._store(a)
                else:
                    self._ls.append(a)
        elif k < 0.9:
            a = self._addr()
            self._store(a)
            if r.random() < 0.15:
                self._emit(f'storel {a}, {a}')
        elif k < 0.95:
            v = self._tmp()
            self._emit(f'{v} =l call $ext(l {self._l()})')
            self._ls.append(v)
        else:
            v = self._tmp()
            self._emit(f'{v} =l {r.choice(_EXTS)} {self._w()}')
            self._ls.append(v)

    def _cond(self) -> str:
        """A jump's argument: a plain value, or a compare only the jump uses - most often with zero."""

        r = self._r
        k = r.random()
        if k < 0.25:
            return self._w()
        cls = r.choice('lw')
        x = self._of(cls)
        if k < 0.65:
            op, y = r.choice(['ceq', 'cne']), '0'
        elif k < 0.8:
            m = self._tmp()
            self._emit(f'{m} ={cls} and {x}, {_signed(r.choice(_MASKS), 64)}')
            x, op, y = m, r.choice(['ceq', 'cne']), '0'
        else:
            op = r.choice(_CMPS)
            y = str(r.choice([0, 1, -1, 7, 4096, self._const()])) if r.random() < 0.6 else self._of(cls)
        if r.random() < 0.2:
            x, y = y, x
        c = self._tmp()
        self._emit(f'{c} =w {op}{cls} {x}, {y}')
        return c

    def _diamond(self) -> None:
        r = self._r
        c = self._cond()
        t, f, j = self._label(), self._label(), self._label()
        self._emit(f'jnz {c}, @{t}, @{f}')
        nl, nw = len(self._ls), len(self._ws)
        outs = []
        for lab in (t, f):
            self._start(lab)
            for _ in range(r.randrange(1, 6)):
                self._stmt()
            outs.append((self._blk, self._l()))
            del self._ls[nl:]
            del self._ws[nw:]
            self._emit(f'jmp @{j}')
        self._start(j)
        v = self._tmp()
        self._emit(f'{v} =l phi @{outs[0][0]} {outs[0][1]}, @{outs[1][0]} {outs[1][1]}')
        self._ls.append(v)

    def _loop(self) -> None:
        r = self._r
        pre = self._blk
        head, body, done = self._label(), self._label(), self._label()
        seed = self._l()
        self._emit(f'jmp @{head}')
        self._start(head)
        i, acc, i2, acc2 = self._tmp(), self._tmp(), self._tmp(), self._tmp()
        self._emit(f'{i} =l phi @{pre} {r.randrange(2, 6)}, @{body} {i2}')
        self._emit(f'{acc} =l phi @{pre} {seed}, @{body} {acc2}')
        if r.random() < 0.5:
            c = self._tmp()
            self._emit(f'{c} =w cnel {i}, 0')
            self._emit(f'jnz {c}, @{body}, @{done}')
        else:
            self._emit(f'jnz {i}, @{body}, @{done}')
        self._start(body)
        nl, nw = len(self._ls), len(self._ws)
        self._ls += [acc, i]
        for _ in range(r.randrange(1, 5)):
            self._stmt()
        self._emit(f'{acc2} =l add {acc}, {self._ls[-1]}')
        self._emit(f'{i2} =l sub {i}, 1')
        del self._ls[nl:]
        del self._ws[nw:]
        self._emit(f'jmp @{head}')
        self._start(done)
        self._ls.append(acc)

    def function(self, size: int) -> str:
        r = self._r
        self._lines.append(f'export function l ${self._name}(l %p, l %a, l %b, l %c, l %d) {{')
        self._lines.append('@start')
        for _ in range(size):
            k = r.random()
            if k < 0.12:
                self._diamond()
            elif k < 0.18:
                self._loop()
            else:
                self._stmt()
        # every value in scope goes into the result
        acc = '%a'
        vals = [(v, 'l') for v in self._ls] + [(v, 'w') for v in self._ws]
        r.shuffle(vals)
        for v, cls in vals:
            if cls == 'w':
                e = self._tmp()
                self._emit(f'{e} =l extuw {v}')
                v = e
            m = self._tmp()
            self._emit(f'{m} =l mul {acc}, 31')
            acc = self._tmp()
            self._emit(f'{acc} =l {r.choice(["add", "xor"])} {m}, {v}')
        self._emit(f'ret {acc}')
        self._lines.append('}')
        return '\n'.join(self._lines) + '\n'


_DRIVER = r"""
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#define SIZE %(size)d
/* at the same address whatever runs it: a function may use an address as a value */
static unsigned char *buf;
uint64_t ext(uint64_t x) { return x * 31 + 7; }
static void fill(uint64_t s) { for (int j = 0; j < SIZE; j++) buf[j] = (unsigned char)((j + s) * 131 + 89); }
static uint64_t hash(void) {
    uint64_t h = 0;
    for (int j = 0; j < SIZE; j++) h = h * 1099511628211ull + buf[j];
    return h;
}
typedef uint64_t fn(unsigned char *, uint64_t, uint64_t, uint64_t, uint64_t);
%(protos)s
static fn *fns[] = { %(names)s };
static const uint64_t in[][4] = {
%(inputs)s
};
int main(void) {
    buf = mmap((void *)%(address)#x, 65536, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
    if (buf != (unsigned char *)%(address)#x) return 3;
    for (unsigned f = 0; f < sizeof fns / sizeof *fns; f++)
        for (unsigned k = 0; k < sizeof in / sizeof *in; k++) {
            fill(k);
            uint64_t r = fns[f](buf, in[k][0], in[k][1], in[k][2], in[k][3]);
            printf("%%u %%u %%016llx %%016llx\n", f, k, (unsigned long long)r, (unsigned long long)hash());
        }
    return 0;
}
"""


@dc.dataclass(frozen=True)
class Program:
    il: str
    driver: str  # the C that calls its functions and prints what `expected(il)` returns


def program(seed: int) -> Program:
    rng = random.Random(seed)  # noqa: S311
    names = [f'f{k}' for k in range(rng.randrange(2, 6))]
    il = ''.join(_Gen(rng, n).function(rng.choice([8, 20, 40, 80, 160])) for n in names)
    return make_program(il, names)


def make_program(il: str, names: ta.Sequence[str]) -> Program:
    driver = _DRIVER % dict(
        size=BUFFER_SIZE,
        address=BUFFER_ADDRESS,
        protos='\n'.join(f'fn {n};' for n in names),
        names=', '.join(names),
        inputs='\n'.join('    {' + ', '.join(f'{x:#x}ull' for x in i) + '},' for i in INPUTS),
    )
    return Program(il, driver)


##
# The oracle


@dc.dataclass(frozen=True)
class _Function:
    blocks: ta.Mapping[str, ta.Sequence[str]]
    entry: str


def _parse(il: str) -> list[_Function]:
    out: list[_Function] = []
    blocks: dict[str, list[str]] = {}
    blk: list[str] = []
    for line in il.split('\n'):
        s = line.strip()
        if not s:
            continue
        if s.startswith('export function'):
            blocks = {}
        elif s == '}':
            out.append(_Function(blocks, next(iter(blocks))))
        elif s.startswith('@'):
            blk = blocks[s[1:]] = []
        else:
            blk.append(s)
    return out


_PHI = re.compile(r'(%\w+) =(\w) phi (.*)')
_STORE = re.compile(r'store(\w) (.*), (.*)')
_DEF = re.compile(r'(%\w+) =(\w) (\w+) (.*)')
_CMP = re.compile(r'c(s|u|)(eq|ne|lt|le|gt|ge)([wl])')
_CALL_ARG = re.compile(r'\(l (.*)\)')

_COMPARE: ta.Mapping[str, ta.Callable[[int, int], bool]] = frozendict({
    'eq': lambda x, y: x == y,
    'ne': lambda x, y: x != y,
    'lt': lambda x, y: x < y,
    'le': lambda x, y: x <= y,
    'gt': lambda x, y: x > y,
    'ge': lambda x, y: x >= y,
})

_ARITH: ta.Mapping[str, ta.Callable[[int, int, int], int]] = frozendict({
    'add': lambda x, y, bits: x + y,
    'sub': lambda x, y, bits: x - y,
    'and': lambda x, y, bits: x & y,
    'or': lambda x, y, bits: x | y,
    'xor': lambda x, y, bits: x ^ y,
    'mul': lambda x, y, bits: x * y,
    'shl': lambda x, y, bits: x << (y % bits),
    'shr': lambda x, y, bits: x >> (y % bits),
    'sar': lambda x, y, bits: _signed(x, bits) >> (y % bits),
})


def _run(fn: _Function, mem: bytearray, args: ta.Sequence[int]) -> int:  # noqa: C901
    env: dict[str, int] = {'%p': BUFFER_ADDRESS, '%a': args[0], '%b': args[1], '%c': args[2], '%d': args[3]}

    def val(tok: str) -> int:
        tok = tok.strip()
        return env[tok] if tok.startswith('%') else int(tok) & M64

    def span(addr: int, size: int) -> slice:
        o = addr - BUFFER_ADDRESS
        if not (0 <= o and o + size <= len(mem)):
            raise ValueError(f'an access outside the buffer: {addr:#x}')
        return slice(o, o + size)

    label = fn.entry
    prev = ''
    while True:
        blk = fn.blocks[label]
        # the phis read their arguments as of the block's entry, together
        phis: dict[str, int] = {}
        k = 0
        while k < len(blk) and (m := _PHI.match(blk[k])) is not None:
            for part in m.group(3).split(','):
                lab, v = part.split()
                if lab[1:] == prev:
                    phis[m.group(1)] = val(v) & (M64 if m.group(2) in ('l', 'd') else M32)
            k += 1
        env.update(phis)
        for s in blk[k:]:
            if s.startswith('jnz '):
                c, t, f = (x.strip() for x in s[4:].split(','))
                prev, label = label, (t[1:] if val(c) & M32 else f[1:])  # (jnz tests a word)
                break
            if s.startswith('jmp '):
                prev, label = label, s[5:].strip()
                break
            if s.startswith('ret '):
                return val(s[4:])
            if (m := _STORE.match(s)) is not None:
                size = _SIZES[m.group(1)]
                mem[span(val(m.group(3)), size)] = (val(m.group(2)) & ((1 << (8 * size)) - 1)).to_bytes(size, 'little')
                continue
            to, cls, op, rest = nn(_DEF.match(s)).groups()
            bits = 64 if cls in ('l', 'd') else 32
            mask = (1 << bits) - 1
            if op == 'call':
                r = val(nn(_CALL_ARG.search(rest)).group(1)) * 31 + 7
            elif op == 'cast':
                # Floating-point values in parallel moves are raw bits, including NaN payloads.
                r = val(rest)
            elif op == 'casb':
                addr, packed = (val(t) for t in rest.split(','))
                off = span(addr, 1).start
                r = int(mem[off] == packed & 0xff)
                if r:
                    mem[off] = (packed >> 8) & 0xff
            elif op.startswith('load'):
                kind = op[4:]
                size = _SIZES[kind[-1]]
                r = int.from_bytes(mem[span(val(rest), size)], 'little')
                if kind[0] == 's':
                    r = _signed(r, 8 * size)
            elif op.startswith('ext'):
                size = 8 * _SIZES[op[4]]
                r = val(rest) & ((1 << size) - 1)
                if op[3] == 's':
                    r = _signed(r, size)
            elif (m := _CMP.fullmatch(op)) is not None:
                cb = 64 if m.group(3) == 'l' else 32
                x, y = (val(t) & ((1 << cb) - 1) for t in rest.split(','))
                if m.group(1) == 's':
                    x, y = _signed(x, cb), _signed(y, cb)
                r = int(_COMPARE[m.group(2)](x, y))
            else:
                x, y = (val(t) & mask for t in rest.split(','))
                r = _ARITH[op](x, y, bits)
            env[to] = r & mask
        else:
            raise ValueError(f'a block with no jump: {label}')


def expected(il: str) -> str:
    """What the program's driver prints, from the IL alone."""

    out = []
    for f, fn in enumerate(_parse(il)):
        for k, args in enumerate(INPUTS):
            # The driver's pattern repeats every 256 bytes.
            period = bytes(((j + k) * 131 + 89) & 0xFF for j in range(256))
            mem = bytearray((period * ((BUFFER_SIZE + 255) // 256))[:BUFFER_SIZE])
            r = _run(fn, mem, args)
            h = 0
            for b in mem:
                h = (h * 1099511628211 + b) & M64
            out.append(f'{f} {k} {r:016x} {h:016x}')
    return '\n'.join(out) + '\n'


##
# Running one


_TARGETS: ta.Mapping[str, ta.Callable[[], ta.Any]] = frozendict({
    'arm64': arm64_targ.t_arm64,
    'amd64': amd64_targ.t_amd64_sysv,
    'rv64': rv64_targ.t_rv64,
})
_DIRECT_ARCHES = frozendict({'amd64': Arch.AMD64, 'arm64': Arch.ARM64})


def compile_text(il: str, target: str) -> str:
    targ = _TARGETS[target]()
    out = io.StringIO()
    drv = Driver(targ, out)
    drv.parse(io.StringIO(il), '-')
    nn(targ.emitfin)(targ, drv.emit_state, out)
    return out.getvalue()


def compile_object(il: str, target: str, *, fast: bool = False) -> bytes:
    targ = _TARGETS[target]()
    opts = CompileOptions(ssa_input=True, textonly=True, fast=fast)
    arch = _DIRECT_ARCHES[target]
    out = AsmOut(arch)
    drv = Driver(targ, None, asm=out, options=opts)
    drv.parse(io.StringIO(il), '-')
    return ElfWriter(arch).write(out.finish(targ, drv.emit_state, options=opts))


def runner(target: str) -> tuple[list[str], list[str]] | None:
    """(compiler argv, argv prefix to run what it links) for a target, or None where there is none."""

    native = harness.native_target()
    if (target == 'amd64' and native == 'amd64_sysv') or (target in ('arm64', 'rv64') and native == target):
        return ['cc'], []
    return harness.find_cross(target)


def check(
        seed: int | Program,
        target: str,
        tmp_dir: str | None = None,
        *,
        direct: bool = False,
        fast: bool = False,
) -> str | None:
    """Return the first discrepancy with the oracle, or None on success."""

    cc_run = runner(target)
    if cc_run is None:
        return f'no compiler and runner for {target}'
    cc, run = cc_run
    p = program(seed) if isinstance(seed, int) else seed
    try:
        data = compile_object(p.il, target, fast=fast) if direct else compile_text(p.il, target).encode()
    except Exception as e:  # noqa: BLE001
        return f'compile: {type(e).__name__}: {e}'
    with tempfile.TemporaryDirectory(dir=tmp_dir) as d:
        asm = os.path.join(d, 'out.o' if direct else 'out.s')
        drv = os.path.join(d, 'drv.c')
        exe = os.path.join(d, 't.exe')
        with open(asm, 'wb') as f:
            f.write(data)
        with open(drv, 'w') as f:
            f.write(p.driver)
        cc_flags = ['-O1']
        if target == 'arm64' and not direct and _TARGETS[target]().lse:
            cc_flags.append('-march=armv8.1-a')
        built = subprocess.run([*cc, *cc_flags, '-o', exe, drv, asm], check=False, capture_output=True, text=True)
        if built.returncode != 0:
            return 'cc: ' + built.stderr[-300:]
        ran = subprocess.run([*run, exe], check=False, capture_output=True, text=True, timeout=300)
    if ran.returncode != 0:
        return f'exit {ran.returncode}'
    want = expected(p.il)
    if ran.stdout != want:
        pairs = itertools.zip_longest(ran.stdout.split('\n'), want.split('\n'))
        bad = [(a, b) for a, b in pairs if a != b]
        got, wanted = bad[0]
        return f'{len(bad)} lines are not what the IL means: (function, input, result, buffer) {got!r}, not {wanted!r}'
    return None


def _job(seed: int, *, target: str, direct: bool, fast: bool) -> tuple[int, str | None]:
    sys.setrecursionlimit(100000)
    return seed, check(seed, target, direct=direct, fast=fast)


def _main(argv: ta.Sequence[str]) -> int:
    args = list(argv)

    def option(name: str, n: int) -> list[str] | None:
        if name not in args:
            return None
        k = args.index(name)
        vals = args[k + 1:k + 1 + n]
        del args[k:k + 1 + n]
        return vals

    if (show := option('--show', 1)) is not None:
        sys.stdout.write(program(int(show[0])).il)
        return 0
    target = (option('--target', 1) or ['arm64'])[0]
    lo, hi = (int(s) for s in (option('--seeds', 2) or ['0', '200']))
    jobs = int((option('--jobs', 1) or [str(os.cpu_count() or 1)])[0])
    direct = option('--direct', 0) is not None
    fast = option('--fast', 0) is not None
    if args or (fast and not direct) or target not in (_DIRECT_ARCHES if direct else _TARGETS):
        raise SystemExit(__doc__)
    if runner(target) is None:
        print(f'no compiler and runner for {target}')
        return 2
    bad = 0
    with cf.ProcessPoolExecutor(max_workers=jobs) as pool:
        job = functools.partial(_job, target=target, direct=direct, fast=fast)
        for seed, err in pool.map(job, range(lo, hi)):
            if err is not None:
                bad += 1
                print(f'seed {seed}: {err}', flush=True)
    print(f'fuzz: {target}: seeds {lo}..{hi - 1}: {hi - lo - bad} of {hi - lo} programs print what their IL means')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(_main(sys.argv[1:]))
