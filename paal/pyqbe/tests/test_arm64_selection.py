"""
arm64 instruction selection past qbe's (arm64/isel.py): what it does at the edges of each encoding it chooses.

Each case is a tiny function - one instruction over a parameter and a constant - and the cases of a kind are compiled
together and checked three ways:

- the text says which form was selected, against a rule written here on its own (and pyasm's own encoder of bitmask
  immediates, not the selector's test): an immediate where one exists, a register where none does;
- the pyasm emitter's bytes are the text's, read by pyasm's text frontend - and by GNU as, where there is one;
- and where there is a cross compiler and qemu, the functions run, and return what Python computes.
"""
import io
import itertools
import os.path
import shutil
import subprocess
import typing as ta

from ...pyasm.arches import Arch
from ...pyasm.arm64.immediates import encode_logical_immediate
from ...pyasm.dialects import AsmDialect
from ...pyasm.sections import SectionKind
from ...pyasm.text.parsing import assemble_text
from .. import util
from ..arm64 import targ as arm64_targ
from ..asmemit import AsmOut
from ..check import nn
from ..driver import Driver
from ..util import Context
from . import harness


M64 = (1 << 64) - 1
M32 = (1 << 32) - 1

# what the functions are called with
_XS: ta.Sequence[int] = (
    0, 1, 2, 0x7FF, 0xFFF, 0x1000, 0xFFFFFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0x100000000, 0x123456789ABCDEF0,
    0x7FFFFFFFFFFFFFFF, 0x8000000000000000, 0xFEDCBA9876543210, M64,
)


class Case(ta.NamedTuple):
    name: str
    cls: str  # 'w' or 'l': the class of the parameter, the instruction and the result
    il: str  # the function's body: `%x` to `%r`
    fn: ta.Callable[[int], int]  # what it computes, of the parameter as an unsigned of its class
    mnemonics: ta.AbstractSet[str]  # the instruction's, in the text - any of them
    immediate: bool  # whether its constant is to be an immediate


def _signed(v: int, bits: int) -> int:
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def _il_const(c: int) -> str:
    return str(_signed(c, 64))


##
# The cases


_ADDSUB_CONSTS: ta.Sequence[int] = (
    0, 1, 0xFFF, 0x1000, 0x1001, 0xFFF000, 0xFFF001, 0x1000000, 0xFFFFFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF,
    0x100000000, 0x100000001, 0x7FFFFFFFFFFFFFFF,
    -1, -0xFFF, -0x1000, -0x1001, -0xFFF000, -0xFFF001, -0x1000000, -0x80000000, -0x80000001, -0x8000000000000000,
)

_LOGICAL_CONSTS: ta.Sequence[int] = (
    0, 1, 2, 3, 5, 6, 7, 0xFF, 0xFF0, 0xFF000, 0x1FF, 0x101, 0xFFFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFE, 0xFFFFFFFF,
    0x100000000, 0x1000000FF, 0x5555555555555555, 0xAAAAAAAAAAAAAAAA, 0x0F0F0F0F0F0F0F0F, 0x00FF00FF00FF00FF,
    0xFFFF0000FFFF0000, 0xFFFFFFFF00000000, 0x8000000000000000, 0x8000000000000001, 0x7FFFFFFFFFFFFFFF,
    0xFFFFFFFFFFFFFFFE, 0xFFFFFFFFFFFF0000, 0x0000FFFFFFFF0000, 0x123456789ABCDEF0, M64,
    -2, -4, -256, -0x100000000,
)

_SHIFT_AMOUNTS: ta.Sequence[int] = (0, 1, 2, 7, 31, 32, 33, 63, 64, 65, 0x1001)


def _addsub_immediate(c: int, bits: int) -> bool:
    a = abs(_signed(c, bits))
    return a < (1 << 12) or (a < (1 << 24) and not a & 0xFFF)


def _immediate_cases() -> list[Case]:
    out: list[Case] = []

    def add(cls: str, op: str, c: int, fn: ta.Callable[[int, int, int], int], mn: ta.AbstractSet[str], imm: bool,
            *, first: bool = False) -> None:
        bits = 64 if cls == 'l' else 32
        mask = (1 << bits) - 1
        args = f'{_il_const(c)}, %x' if first else f'%x, {_il_const(c)}'

        def value(x: int) -> int:
            return fn(x, c & mask, bits) & mask

        out.append(Case(f'{op}{cls}{"r" if first else ""}_{len(out)}', cls, f'%r ={cls} {op} {args}', value, mn, imm))

    for cls in 'lw':
        bits = 64 if cls == 'l' else 32
        for c in _ADDSUB_CONSTS:
            imm = _addsub_immediate(c, bits)
            add(cls, 'add', c, lambda x, c, b: x + c, {'add', 'sub'}, imm)
            add(cls, 'sub', c, lambda x, c, b: x - c, {'add', 'sub'}, imm)
            # commutative: a constant first is an immediate all the same - but not what a constant is subtracted from
            add(cls, 'add', c, lambda x, c, b: x + c, {'add', 'sub'}, imm, first=True)
            add(cls, 'sub', c, lambda x, c, b: c - x, {'add', 'sub'}, False, first=True)
        for c in _LOGICAL_CONSTS:
            imm = encode_logical_immediate(c & ((1 << bits) - 1), width=bits) is not None
            add(cls, 'and', c, lambda x, c, b: x & c, {'and'}, imm)
            add(cls, 'or', c, lambda x, c, b: x | c, {'orr'}, imm)
            add(cls, 'xor', c, lambda x, c, b: x ^ c, {'eor'}, imm)
            add(cls, 'and', c, lambda x, c, b: x & c, {'and'}, imm, first=True)
            add(cls, 'or', c, lambda x, c, b: x | c, {'orr'}, imm, first=True)
            add(cls, 'xor', c, lambda x, c, b: x ^ c, {'eor'}, imm, first=True)
        for c in _SHIFT_AMOUNTS:
            # the amount is taken modulo the width, as the register form takes it - and a shift by nothing stays a
            # register's (`lsl #0` is no instruction of its own)
            imm = c % bits != 0
            add(cls, 'shl', c, lambda x, c, b: x << (c % b), {'lsl'}, imm)
            add(cls, 'shr', c, lambda x, c, b: x >> (c % b), {'lsr'}, imm)
            add(cls, 'sar', c, lambda x, c, b: _signed(x, b) >> (c % b), {'asr'}, imm)
            add(cls, 'shl', c, lambda x, c, b: c << (x % b), {'lsl'}, False, first=True)
    return out


##
# Compiling, comparing, running


def _ctx() -> Context:
    ctx = Context()
    util.set_target(ctx, arm64_targ.t_arm64())
    return ctx


def _text(il: str) -> str:
    ctx = _ctx()
    out = io.StringIO()
    Driver(ctx, out).parse(io.StringIO(il), '-')
    nn(ctx.T.emitfin)(ctx, out)
    return out.getvalue()


def _code(il: str) -> bytes:
    ctx = _ctx()
    out = AsmOut(Arch.ARM64)
    Driver(ctx, None, asm=out).parse(io.StringIO(il), '-')
    return bytes(out.finish(ctx).section(SectionKind.TEXT).data)


def _il(cases: ta.Sequence[Case]) -> str:
    return ''.join(
        f'export function {c.cls} ${c.name}({c.cls} %x) {{\n@start\n\t{c.il}\n\tret %r\n}}\n'
        for c in cases
    )


def _bodies(text: str) -> dict[str, list[str]]:
    """Each function's instructions, by its name."""

    out: dict[str, list[str]] = {}
    cur: list[str] | None = None
    for line in text.split('\n'):
        if line.endswith(':') and not line.startswith(('.L', '\t')):
            cur = out.setdefault(line[:-1], [])
        elif cur is not None and line.startswith('\t') and not line.startswith('\t.'):
            cur.append(line.strip())
    return out


def _gnu_as_code(text: str, tmp_path: str) -> bytes | None:
    as_ = shutil.which('aarch64-linux-gnu-as')
    objcopy = shutil.which('aarch64-linux-gnu-objcopy')
    if as_ is None or objcopy is None:
        return None
    src = os.path.join(tmp_path, 'gnu.s')
    obj = os.path.join(tmp_path, 'gnu.o')
    raw = os.path.join(tmp_path, 'gnu.bin')
    with open(src, 'w') as f:
        f.write(text)
    subprocess.run([as_, '-o', obj, src], check=True, capture_output=True)
    subprocess.run([objcopy, '-O', 'binary', '-j', '.text', obj, raw], check=True, capture_output=True)
    with open(raw, 'rb') as f:
        return f.read()


def _check_bytes(il: str, text: str, tmp_path: str) -> None:
    code = _code(il)
    by_text = assemble_text(text, Arch.ARM64, dialect=AsmDialect.ELF)
    assert bytes(by_text.section(SectionKind.TEXT).data) == code
    gnu = _gnu_as_code(text, tmp_path)
    if gnu is not None:
        assert gnu == code


def _run(text: str, driver: str, tmp_path: str) -> None:
    cross = harness.find_cross('arm64')
    if cross is None:
        return
    cc_argv, qemu_argv = cross
    asm = os.path.join(tmp_path, 'out.s')
    drv = os.path.join(tmp_path, 'drv.c')
    exe = os.path.join(tmp_path, 't.exe')
    with open(asm, 'w') as f:
        f.write(text)
    with open(drv, 'w') as f:
        f.write(driver)
    cc = subprocess.run([*cc_argv, '-o', exe, drv, asm], check=False, capture_output=True, text=True)
    assert cc.returncode == 0, cc.stderr
    run = subprocess.run([*qemu_argv, exe], check=False, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout[-2000:]


def _value_driver(cases: ta.Sequence[Case]) -> str:
    """A C driver calling every case with every `_XS`, against what Python computes."""

    lines = ['#include <stdint.h>', '#include <stdio.h>']
    rows: dict[str, list[str]] = {'l': [], 'w': []}
    for c in cases:
        ty = 'uint64_t' if c.cls == 'l' else 'uint32_t'
        mask = M64 if c.cls == 'l' else M32
        lines.append(f'extern {ty} {c.name}({ty});')
        rows[c.cls].extend(f'{{"{c.name}", {c.name}, {x & mask}ull, {c.fn(x & mask)}ull}},' for x in _XS)
    for cls, ty in (('l', 'uint64_t'), ('w', 'uint32_t')):
        lines.append(f'static const struct {{ const char *n; {ty} (*f)({ty}); {ty} x, want; }} t{cls}[] = {{')
        lines.extend(rows[cls])
        lines.append('{0, 0, 0, 0}};')
    lines.append("""
int main(void) {
    int bad = 0;
    for (int i = 0; tl[i].f; i++) {
        uint64_t r = tl[i].f(tl[i].x);
        if (r != tl[i].want && bad++ < 20)
            printf("%s(%#llx) = %#llx, not %#llx\\n", tl[i].n, (unsigned long long)tl[i].x,
                   (unsigned long long)r, (unsigned long long)tl[i].want);
    }
    for (int i = 0; tw[i].f; i++) {
        uint32_t r = tw[i].f(tw[i].x);
        if (r != tw[i].want && bad++ < 20)
            printf("%s(%#x) = %#x, not %#x\\n", tw[i].n, tw[i].x, r, tw[i].want);
    }
    return bad != 0;
}
""")
    return '\n'.join(lines)


def _selected(body: ta.Sequence[str], mnemonics: ta.AbstractSet[str]) -> str | None:
    """The case's instruction in its function's text - or None where the optimizer left none to select."""

    found = [line for line in body if line.split('\t', 1)[0] in mnemonics]
    if not found:
        return None
    assert len(found) == 1, body
    return found[0]


def test_constants_that_are_immediates(tmp_path: ta.Any) -> None:
    cases = _immediate_cases()
    il = _il(cases)
    text = _text(il)
    bodies = _bodies(text)
    selected = 0
    for c in cases:
        ins = _selected(bodies[c.name], c.mnemonics)
        if ins is None:
            continue
        selected += 1
        assert ('#' in ins) == c.immediate, (c.name, c.il, ins)
        # a constant that is an immediate is not also moved to a register
        assert not (c.immediate and any(line.startswith('mov\t') and '#' in line for line in bodies[c.name])), c.il
    assert selected > len(cases) * 3 // 4
    _check_bytes(il, text, str(tmp_path))
    _run(text, _value_driver(cases), str(tmp_path))


##
# Addresses folded into loads and stores


_BUF_BEFORE = 4096  # bytes of the driver's buffer below the pointer the functions are given
_BUF_AFTER = 4096 * 8 + 64


def _pattern(j: int) -> int:
    return (j * 131 + 89) & 0xFF


class Access(ta.NamedTuple):
    name: str  # the IL instruction: loadsb .. stored
    size: int
    cls: str  # a load's result class, a store's value class
    signed: bool = False


_LOADL = Access('loadl', 8, 'l')
_LOADSW = Access('loadsw', 4, 'l', True)

_LOADS: ta.Sequence[Access] = (
    Access('loadsb', 1, 'l', True), Access('loadub', 1, 'l'), Access('loadsb', 1, 'w', True), Access('loadub', 1, 'w'),
    Access('loadsh', 2, 'l', True), Access('loaduh', 2, 'l'), Access('loadsh', 2, 'w', True), Access('loaduh', 2, 'w'),
    _LOADSW, Access('loaduw', 4, 'l'), Access('loadw', 4, 'w'),
    _LOADL, Access('loads', 4, 's'), Access('loadd', 8, 'd'),
)

_STORES: ta.Sequence[Access] = (
    Access('storeb', 1, 'w'), Access('storeh', 2, 'w'), Access('storew', 4, 'w'), Access('storel', 8, 'l'),
    Access('stores', 4, 's'), Access('stored', 8, 'd'),
)

_C_TYPES: ta.Mapping[str, str] = {'w': 'uint32_t', 'l': 'uint64_t', 's': 'float', 'd': 'double'}

_STORED = 0xF1E2D3C4B5A69788  # what the stores store (its low bytes)


def _offsets(size: int) -> list[int]:
    return sorted({
        0, 1, size, 2 * size, 3, 12, 24, 255, 256, 257, 4094, 4095, 4096, 4095 * size - size, 4095 * size,
        4095 * size + 1, 4096 * size, 4095 * 8, 4096 * 8, -1, -size, -8, -256, -4096,
    })


def _folds(off: int, size: int) -> bool:
    """Whether a load or store of `size` bytes takes `off` beside its base: the scaled unsigned 12-bit form."""

    return off >= 0 and off % size == 0 and off // size <= 4095


class MemCase(ta.NamedTuple):
    name: str
    il: str  # the whole function
    proto: str  # its C declaration
    call: str  # the driver's statement checking it: `p` is the pointer, CHECK(name, cond) records a failure
    off: int | None  # the offset of its one access - None for a case whose text is looked at by hand
    folded: bool = False


class BranchCase(ta.NamedTuple):
    name: str
    il: str
    proto: str
    call: str
    tests: str | None  # the register a branch of its own tests ('w' or 'x'), or None for a compare and flags


def _load_value(a: Access, off: int) -> int:
    v = int.from_bytes(bytes(_pattern(_BUF_BEFORE + off + n) for n in range(a.size)), 'little')
    if a.signed:
        v = _signed(v, a.size * 8)
    return v & (M64 if a.cls in 'ld' else M32)


def _memory_cases() -> list[MemCase]:
    out: list[MemCase] = []
    for a in _LOADS:
        for off in _offsets(a.size):
            name = f'{a.name}{a.cls}_{len(out)}'
            cty = _C_TYPES[a.cls]
            bits = 'uint64_t' if a.cls in 'ld' else 'uint32_t'
            out.append(MemCase(
                name,
                f'export function {a.cls} ${name}(l %p) {{\n@start\n\t%a =l add %p, {off}\n'
                f'\t%v ={a.cls} {a.name} %a\n\tret %v\n}}\n',
                f'extern {cty} {name}(unsigned char *);',
                f'{{ {cty} r = {name}(p); {bits} b; memcpy(&b, &r, sizeof b); '
                f'CHECK("{name}", b == {_load_value(a, off)}ull); }}',
                off,
                _folds(off, a.size),
            ))
    for a in _STORES:
        for off in _offsets(a.size):
            name = f'{a.name}_{len(out)}'
            cty = _C_TYPES[a.cls]
            bits = 'uint64_t' if a.cls in 'ld' else 'uint32_t'
            stored = _STORED & (M64 if a.cls in 'ld' else M32)
            out.append(MemCase(
                name,
                f'export function ${name}(l %p, {a.cls} %v) {{\n@start\n\t%a =l add %p, {off}\n'
                f'\t{a.name} %v, %a\n\tret\n}}\n',
                f'extern void {name}(unsigned char *, {cty});',
                f'{{ {bits} b = {stored}ull; {cty} v; memcpy(&v, &b, sizeof v); {name}(p, v); '
                f'CHECK("{name}", stored(p, {off}, {a.size}, {_STORED}ull)); }}',
                off,
                _folds(off, a.size),
            ))

    def other(name: str, body: str, proto: str, call: str) -> None:
        out.append(MemCase(name, f'export function {body}', proto, call, None))

    at16 = _load_value(_LOADL, 16)
    # one address, a load and a store: both take it, and it is computed nowhere
    other(
        'rmw',
        'l $rmw(l %p) {\n@start\n\t%a =l add %p, 16\n\t%v =l loadl %a\n\t%w =l add %v, 1\n\tstorel %w, %a\n'
        '\tret %v\n}\n',
        'extern uint64_t rmw(unsigned char *);',
        f'{{ uint64_t r = rmw(p); CHECK("rmw", r == {at16}ull && stored(p, 16, 8, {(at16 + 1) & M64}ull)); }}',
    )
    # an address that is also a value stays a value, and the accesses go through it
    other(
        'escapes',
        'l $escapes(l %p) {\n@start\n\t%a =l add %p, 16\n\t%v =l loadl %a\n\tstorel %a, %a\n\tret %v\n}\n',
        'extern uint64_t escapes(unsigned char *);',
        f'{{ uint64_t r = escapes(p); CHECK("escapes", r == {at16}ull && '
        f'stored(p, 16, 8, (uint64_t)(uintptr_t)(p + 16))); }}',
    )
    # an offset one access can take and another cannot: neither does
    other(
        'mixed',
        'l $mixed(l %p, w %x) {\n@start\n\t%a =l add %p, 4\n\t%v =l loadl %a\n\tstorew %x, %a\n\tret %v\n}\n',
        'extern uint64_t mixed(unsigned char *, uint32_t);',
        f'{{ uint64_t r = mixed(p, {_STORED & M32}u); CHECK("mixed", r == {_load_value(_LOADL, 4)}ull && '
        f'stored(p, 4, 4, {_STORED}ull)); }}',
    )
    # an address used in other blocks than its own, one of them a loop
    total = (_load_value(_LOADL, 24) * 5) & M64
    other(
        'blocks',
        'l $blocks(l %p, l %n) {\n@start\n\t%a =l add %p, 24\n\tjnz %n, @loop, @end\n'
        '@loop\n\t%i =l phi @start %n, @loop %j\n\t%s =l phi @start 0, @loop %t\n\t%v =l loadl %a\n'
        '\t%t =l add %s, %v\n\t%j =l sub %i, 1\n\tjnz %j, @loop, @end\n'
        '@end\n\t%r =l phi @start 0, @loop %t\n\tstorel %r, %a\n\tret %r\n}\n',
        'extern uint64_t blocks(unsigned char *, uint64_t);',
        f'{{ uint64_t r = blocks(p, 5); CHECK("blocks", r == {total}ull && stored(p, 24, 8, {total}ull)); }}',
    )
    return out


def _memory_driver(cases: ta.Sequence[MemCase | BranchCase]) -> str:
    lines = [
        '#include <stdint.h>', '#include <stdio.h>', '#include <string.h>',
        f'#define BEFORE {_BUF_BEFORE}', f'#define SIZE {_BUF_BEFORE + _BUF_AFTER}',
        'static unsigned char buf[SIZE];',
        'static int bad;',
        '#define CHECK(n, c) do { if (!(c)) { if (bad++ < 20) printf("%s\\n", n); } } while (0)',
        'static void fill(void) { for (int j = 0; j < SIZE; j++) buf[j] = (unsigned char)(j * 131 + 89); }',
        # whether the buffer is the pattern but for `size` bytes at p+off, which are v's low ones - and put it back
        'static int stored(unsigned char *p, long off, int size, uint64_t v) {',
        '    int ok = 1;',
        '    for (long j = 0; j < SIZE; j++) {',
        '        long k = j - (BEFORE + off);',
        '        unsigned char want = (unsigned char)(j * 131 + 89);',
        '        if (k >= 0 && k < size) want = (unsigned char)(v >> (8 * k));',
        '        if (buf[j] != want) ok = 0;',
        '    }',
        '    (void)p;',
        '    fill();',
        '    return ok;',
        '}',
    ]
    lines.extend(c.proto for c in cases)
    lines.append('int main(void) {\n    unsigned char *p = buf + BEFORE;\n    fill();')
    lines.extend(f'    {c.call}' for c in cases)
    lines.append('    return bad != 0;\n}')
    return '\n'.join(lines)


_ACCESS_MNEMONICS = frozenset(['ldr', 'ldrb', 'ldrsb', 'ldrh', 'ldrsh', 'ldrsw', 'str', 'strb', 'strh'])


def test_addresses_that_are_memory_operands(tmp_path: ta.Any) -> None:
    cases = _memory_cases()
    il = ''.join(c.il for c in cases)
    text = _text(il)
    bodies = _bodies(text)
    folded = 0
    for c in cases:
        if c.off is None or c.off == 0:
            continue
        body = bodies[c.name]
        ins = _selected(body, _ACCESS_MNEMONICS)
        assert ins is not None
        assert ins.endswith(f', #{c.off}]') == c.folded, (c.name, ins)
        # a folded address is computed nowhere; one that is not is its register alone
        computed = any(line.split('\t', 1)[0] in ('add', 'sub') for line in body)
        assert computed != c.folded, (c.name, body)
        assert c.folded or '#' not in ins, (c.name, ins)
        folded += c.folded
    assert folded > 100
    # the shapes whose text is not matched line by line: what they must and must not have
    assert sum(line.endswith(', #16]') for line in bodies['rmw']) == 2
    assert not any(line.endswith(', #16') for line in bodies['rmw'])
    assert sum(line.endswith(', #16') for line in bodies['escapes']) == 1
    assert not any(line.endswith(', #16]') for line in bodies['escapes'])
    assert sum(line.endswith(', #4') for line in bodies['mixed']) == 1
    assert not any(line.endswith(', #4]') for line in bodies['mixed'])
    assert sum(line.endswith(', #24]') for line in bodies['blocks']) == 2
    assert not any(line.endswith(', #24') for line in bodies['blocks'])
    _check_bytes(il, text, str(tmp_path))
    _run(text, _memory_driver(cases), str(tmp_path))


##
# Branches that test a register themselves


_SPILLED_LIVE = 40  # values kept live across the branch of `spilled`: more than there are registers


def _branch_cases() -> list[BranchCase]:
    out: list[BranchCase] = []

    def add(name: str, params: str, body: str, tests: str | None, want: ta.Callable[[int], int], *,
            cls: str = 'l', xs: ta.Sequence[int] = _XS, ret: str = 'w') -> None:
        cty = _C_TYPES[cls]
        mask = M64 if cls == 'l' else M32
        rmask = M64 if ret == 'l' else M32
        out.append(BranchCase(
            name,
            f'export function {ret} ${name}({params}) {{\n{body}}}\n',
            f'extern {_C_TYPES[ret]} {name}({cty});',
            ' '.join(f'CHECK("{name}", {name}({x & mask}ull) == {want(x & mask) & rmask}ull);' for x in xs),
            tests,
        ))

    def branch(test: str) -> str:
        return f'@start\n{test}\tjnz %c, @t, @f\n@t\n\tret 1\n@f\n\tret 2\n'

    # jnz of a value: its low word, whatever its class
    add('jnz_w', 'w %c', branch(''), 'w', lambda x: 1 if x else 2, cls='w')
    add('jnz_l', 'l %c', branch(''), 'w', lambda x: 1 if x & M32 else 2)
    # an (in)equality with zero, in the compare's class, the constant on either side
    for cls, reg in (('w', 'w'), ('l', 'x')):
        for cmp, eq in (('ceq', True), ('cne', False)):
            for first in (False, True):
                args = '0, %x' if first else '%x, 0'
                add(
                    f'{cmp}{cls}{"r" if first else ""}', f'{cls} %x', branch(f'\t%c =w {cmp}{cls} {args}\n'), reg,
                    lambda x, eq=eq: 1 if (x == 0) == eq else 2,  # type: ignore[misc]
                    cls=cls,
                )
    # a word compare of a long: its low word
    add('ceqw_of_l', 'l %x', branch('\t%c =w ceqw %x, 0\n'), 'w', lambda x: 1 if not x & M32 else 2)
    # a word compare with a constant whose low word is zero
    add('cnew_hi', 'w %x', branch(f'\t%c =w cnew %x, {1 << 32}\n'), 'w', lambda x: 1 if x else 2, cls='w')
    # anything else is a compare and flags
    add('ceql_1', 'l %x', branch('\t%c =w ceql %x, 1\n'), None, lambda x: 1 if x == 1 else 2)
    add('cnel_m1', 'l %x', branch('\t%c =w cnel %x, -1\n'), None, lambda x: 1 if x != M64 else 2)
    add('csltl_0', 'l %x', branch('\t%c =w csltl %x, 0\n'), 'tb', lambda x: 1 if x >> 63 else 2)
    add('cultl_5', 'l %x', branch('\t%c =w cultl %x, 5\n'), None, lambda x: 1 if x < 5 else 2)
    add('ceql_hi', 'l %x', branch(f'\t%c =w ceql %x, {1 << 32}\n'), None, lambda x: 1 if x == 1 << 32 else 2)
    # a single-bit mask folds directly into tbz/tbnz; a multi-bit mask folds into tst + b.cc
    add('and_4', 'l %x', branch('\t%m =l and %x, 4\n\t%c =w cnel %m, 0\n'), 'tb', lambda x: 1 if x & 4 else 2)
    add('and_hi_bit', 'l %x', branch(f'\t%m =l and %x, {1 << 40}\n\t%c =w ceql %m, 0\n'), 'tb',
        lambda x: 1 if not (x & (1 << 40)) else 2)
    add('and_255', 'l %x', branch('\t%m =l and %x, 255\n\t%c =w cnel %m, 0\n'), 'tst', lambda x: 1 if x & 255 else 2)
    # a compare that is also a value: the value is made, and its word tested
    add(
        'both', 'l %x',
        '@start\n\t%c =w cnel %x, 0\n\t%d =w add %c, 10\n\tjnz %c, @t, @f\n@t\n\tret %d\n'
        '@f\n\t%e =w add %d, 100\n\tret %e\n',
        'w', lambda x: 11 if x else 110,
    )
    # a loop, on the branch
    add(
        'loop', 'l %n',
        '@start\n\tjmp @head\n@head\n\t%i =l phi @start %n, @body %j\n\t%s =l phi @start 0, @body %t\n'
        '\t%c =w cnel %i, 0\n\tjnz %c, @body, @end\n@body\n\t%t =l add %s, %i\n\t%j =l sub %i, 1\n\tjmp @head\n'
        '@end\n\tret %s\n',
        'x', lambda n: n * (n + 1) // 2, xs=(0, 1, 2, 3, 10, 1000), ret='l',
    )
    # more values live across the branch than there are registers, and the one it tests the cheapest to spill: the
    # branch loads it back (into ip1) to test it. (The values are products, which nothing recomputes where they are
    # used, and each is used on both sides, so they are made before the branch.)
    n = _SPILLED_LIVE
    live = ''.join(f'\t%a{k} =l mul %x, {k + 3}\n' for k in range(n))
    sums = ''.join(f'\t%s{k + 1} =l add %s{k}, %a{k}\n' for k in range(n))
    diffs = ''.join(f'\t%v{k + 1} =l sub %v{k}, %a{k}\n' for k in range(n))
    total = sum(k + 3 for k in range(n))
    add(
        'spilled', 'l %x',
        f'@start\n\t%m =l xor %x, 7\n{live}\t%c =w cnel %m, 0\n\tjnz %c, @t, @f\n'
        f'@t\n\t%s0 =l copy 0\n{sums}\tret %s{n}\n'
        f'@f\n\t%v0 =l copy 0\n{diffs}\tret %v{n}\n',
        'x',
        lambda x: total * x if (x ^ 7) else -total * x,
        ret='l',
    )
    # the same of a plain jnz: the word of a value
    add(
        'spilled_w', 'l %x',
        f'@start\n\t%m =w xor %x, 7\n{live}\tjnz %m, @t, @f\n'
        f'@t\n\t%s0 =l copy 0\n{sums}\tret %s{n}\n'
        f'@f\n\t%v0 =l copy 0\n{diffs}\tret %v{n}\n',
        'w',
        lambda x: total * x if ((x ^ 7) & M32) else -total * x,
        ret='l',
    )
    return out


def test_branches_that_test_a_register(tmp_path: ta.Any) -> None:
    cases = _branch_cases()
    il = ''.join(c.il for c in cases)
    text = _text(il)
    bodies = _bodies(text)
    for c in cases:
        body = bodies[c.name]
        tested = [line.split('\t')[1][0] for line in body if line.startswith(('cbz\t', 'cbnz\t'))]
        if c.tests is None:
            assert not tested, (c.name, body)
            assert any(line.startswith(('cmp\t', 'cmn\t')) for line in body), (c.name, body)
        elif c.tests == 'tb':
            assert not tested, (c.name, body)
            assert any(line.startswith(('tbz\t', 'tbnz\t')) for line in body), (c.name, body)
        elif c.tests == 'tst':
            assert not tested, (c.name, body)
            assert any(line.startswith('tst\t') for line in body), (c.name, body)
        else:
            assert tested == [c.tests], (c.name, body)
            # and nothing is compared with zero for a conditional branch to read
            assert not any(
                a.startswith('cmp\t') and a.endswith(', #0') and b.startswith(('beq\t', 'bne\t'))
                for a, b in itertools.pairwise(body)
            ), (c.name, body)
    # the spilled arguments: loaded from their slots into ip1, tested there
    for name, reg in (('spilled', 'x17'), ('spilled_w', 'w17')):
        body = bodies[name]
        at = next(n for n, line in enumerate(body) if line.startswith(('cbz\t', 'cbnz\t')))
        assert body[at].split('\t')[1].startswith(f'{reg},'), body[at]
        assert body[at - 1].startswith(f'ldr\t{reg}, [x29, '), body[at - 1]
    _check_bytes(il, text, str(tmp_path))
    _run(text, _memory_driver(cases), str(tmp_path))
