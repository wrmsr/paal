"""
arm64 instruction selection past qbe's (arm64/isel.py): what it does at the edges of each encoding it chooses.

Each case is a tiny function - one instruction over a parameter and a constant - and the cases of a kind are compiled
together and checked three ways:

- the text says which form was selected, against a rule written here on its own (and asm's own encoder of bitmask
  immediates, not the selector's test): an immediate where one exists, a register where none does;
- the asm emitter's bytes are the text's, read by asm's text frontend - and by GNU as, where there is one;
- and where there is a cross compiler and qemu, the functions run, and return what Python computes.
"""
import io
import itertools
import os.path
import shutil
import subprocess
import typing as ta

from ...asm.arch.arm64.immediates import encode_logical_immediate
from ...asm.arches import Arch
from ...asm.dialects import AsmDialect
from ...asm.sections import SectionKind
from ...asm.text.parsing import assemble_text
from ..arch.arm64 import targ as arm64_targ
from ..driver import Driver
from ..emit.asm import AsmOut
from ..ir.check import nn
from ..ir.emitstate import EmitState
from ..ir.options import CompileOptions
from ..ir.strings import StringTable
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
            mask = (1 << bits) - 1
            if (c & mask) == mask:
                # bitwise NOT (`xor x, -1`) lowers to `mvn`, not `eor` with a register/immediate
                add(cls, 'xor', c, lambda x, c, b: x ^ c, {'mvn'}, False)
                add(cls, 'xor', c, lambda x, c, b: x ^ c, {'mvn'}, False, first=True)
            else:
                imm = encode_logical_immediate(c & mask, width=bits) is not None
                add(cls, 'xor', c, lambda x, c, b: x ^ c, {'eor'}, imm)
                add(cls, 'xor', c, lambda x, c, b: x ^ c, {'eor'}, imm, first=True)
            imm = encode_logical_immediate(c & mask, width=bits) is not None
            add(cls, 'and', c, lambda x, c, b: x & c, {'and'}, imm)
            add(cls, 'or', c, lambda x, c, b: x | c, {'orr'}, imm)
            add(cls, 'and', c, lambda x, c, b: x & c, {'and'}, imm, first=True)
            add(cls, 'or', c, lambda x, c, b: x | c, {'orr'}, imm, first=True)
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


def _text(il: str) -> str:
    target = arm64_targ.t_arm64()
    out = io.StringIO()
    drv = Driver(target, out)
    drv.parse(io.StringIO(il), '-')
    nn(target.emitfin)(target, drv.emit_state, out)
    return out.getvalue()


def _code(il: str) -> bytes:
    target = arm64_targ.t_arm64()
    out = AsmOut(Arch.ARM64)
    drv = Driver(target, None, asm=out)
    drv.parse(io.StringIO(il), '-')
    return bytes(out.finish(target, drv.emit_state).section(SectionKind.TEXT).data)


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

_C_TYPES: ta.Mapping[str, str] = frozendict({'w': 'uint32_t', 'l': 'uint64_t', 's': 'float', 'd': 'double'})

_STORED = 0xF1E2D3C4B5A69788  # what the stores store (its low bytes)


def _offsets(size: int) -> list[int]:
    return sorted({
        0, 1, size, 2 * size, 3, 12, 24, 255, 256, 257, 4094, 4095, 4096, 4095 * size - size, 4095 * size,
        4095 * size + 1, 4096 * size, 4095 * 8, 4096 * 8, -1, -size, -8, -256, -4096,
    })


def _folds(off: int, size: int) -> bool:
    """Whether a load or store of `size` bytes takes `off` beside its base: scaled unsigned 12-bit or unscaled simm9."""

    return (off >= 0 and off % size == 0 and off // size <= 4095) or (-256 <= off <= 255)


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
    # an offset one access can take (scaled 4-byte) and another cannot (neither scaled 8-byte nor simm9): neither does
    other(
        'mixed',
        'l $mixed(l %p, w %x) {\n@start\n\t%a =l add %p, 260\n\t%v =l loadl %a\n\tstorew %x, %a\n\tret %v\n}\n',
        'extern uint64_t mixed(unsigned char *, uint32_t);',
        f'{{ uint64_t r = mixed(p, {_STORED & M32}u); CHECK("mixed", r == {_load_value(_LOADL, 260)}ull && '
        f'stored(p, 260, 4, {_STORED}ull)); }}',
    )
    # unaligned small offset: loadl takes ldur [p, #4] and storew takes str [p, #4]
    other(
        'mixed_ldur',
        'l $mixed_ldur(l %p, w %x) {\n@start\n\t%a =l add %p, 4\n\t%v =l loadl %a\n\tstorew %x, %a\n\tret %v\n}\n',
        'extern uint64_t mixed_ldur(unsigned char *, uint32_t);',
        f'{{ uint64_t r = mixed_ldur(p, {_STORED & M32}u); CHECK("mixed_ldur", r == {_load_value(_LOADL, 4)}ull && '
        f'stored(p, 4, 4, {_STORED}ull)); }}',
    )
    # sub base, con folds into ldur/stur with negative offset
    other(
        'sub_neg',
        'l $sub_neg(l %p, l %x) {\n@start\n\t%a =l sub %p, 16\n\t%v =l loadl %a\n\tstorel %x, %a\n\tret %v\n}\n',
        'extern uint64_t sub_neg(unsigned char *, uint64_t);',
        f'{{ uint64_t r = sub_neg(p, {_STORED}ull); CHECK("sub_neg", r == {_load_value(_LOADL, -16)}ull && '
        f'stored(p, -16, 8, {_STORED}ull)); }}',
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


_ACCESS_MNEMONICS = frozenset([
    'ldr', 'ldrb', 'ldrsb', 'ldrh', 'ldrsh', 'ldrsw', 'str', 'strb', 'strh',
    'ldur', 'ldurb', 'ldursb', 'ldurh', 'ldursh', 'ldursw', 'stur', 'sturb', 'sturh',
])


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
    assert sum(line.endswith(', #260') for line in bodies['mixed']) == 1
    assert not any(line.endswith(', #260]') for line in bodies['mixed'])
    assert sum(line.endswith(', #4]') for line in bodies['mixed_ldur']) == 2
    assert any(line.startswith('ldur\t') for line in bodies['mixed_ldur']), bodies['mixed_ldur']
    assert not any(line.endswith(', #4') for line in bodies['mixed_ldur'])
    assert sum(line.endswith(', #-16]') for line in bodies['sub_neg']) == 2
    assert any(line.startswith('ldur\t') for line in bodies['sub_neg']), bodies['sub_neg']
    assert any(line.startswith('stur\t') for line in bodies['sub_neg']), bodies['sub_neg']
    assert not any(line.startswith('sub\t') for line in bodies['sub_neg']), bodies['sub_neg']
    assert sum(line.endswith(', #24]') for line in bodies['blocks']) >= 2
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


def test_textonly_literal_pool(tmp_path: ta.Any) -> None:
    from ..arch.arm64.asmemit import arm64_asmemitfn
    from ..arch.arm64.emit import arm64_emitfn
    from ..arch.arm64.types import R0
    from ..ir.ops import J
    from ..ir.ops import O
    from ..ir.types import CBITS
    from ..ir.types import CON
    from ..ir.types import KL
    from ..ir.types import TMP
    from ..ir.types import Blk
    from ..ir.types import Con
    from ..ir.types import Fn
    from ..ir.types import Ins
    from ..ir.types import R

    def compile_text(src: str, *, textonly: bool) -> str:
        target = arm64_targ.t_arm64()
        opts = CompileOptions(textonly=textonly)
        out = io.StringIO()
        drv = Driver(target, out, options=opts)
        drv.parse(io.StringIO(src), '-')
        nn(target.emitfin)(target, drv.emit_state, out)
        return out.getvalue()

    def compile_code(src: str, *, textonly: bool) -> tuple[bytes, int]:
        target = arm64_targ.t_arm64()
        opts = CompileOptions(textonly=textonly)
        out = AsmOut(Arch.ARM64)
        drv = Driver(target, None, asm=out, options=opts)
        drv.parse(io.StringIO(src), '-')
        sec = out.finish(target, drv.emit_state, options=opts).section(SectionKind.TEXT)
        return bytes(sec.data), len(sec.relocations)

    c1 = 0x123456789ABCDEF0
    c2 = 0x0FEDCBA987654321
    il = (
        'export function l $pool_use(l %x, l %flag) {\n'
        '@start\n'
        '\tjnz %flag, @a, @b\n'
        '@a\n'
        f'\t%r1 =l add %x, {c1}\n'
        f'\t%r2 =l xor %r1, {c2}\n'
        '\tret %r2\n'
        '@b\n'
        f'\t%r3 =l xor %x, {c1}\n'
        '\tret %r3\n'
        '}\n'
    )
    text = compile_text(il, textonly=True)
    # Both occurrences of c1 share one deduplicated pool entry; no movk for 3-4 chunk constants.
    assert text.count('.Llit') >= 3
    assert text.count('.quad ') == 2
    assert '\tmovk\t' not in text
    # Non-textonly leaves the pool disabled.
    assert '.Llit' not in compile_text(il, textonly=False)

    code, nreloc = compile_code(il, textonly=True)
    assert nreloc == 0
    by_text = assemble_text(text, Arch.ARM64, dialect=AsmDialect.ELF).section(SectionKind.TEXT)
    assert len(by_text.relocations) == 0
    assert bytes(by_text.data) == code
    gnu = _gnu_as_code(text, str(tmp_path))
    if gnu is not None:
        assert gnu == code

    drv = (
        '#include <stdint.h>\n'
        '#include <stdio.h>\n'
        'extern uint64_t pool_use(uint64_t, uint64_t);\n'
        'int main(void) {\n'
        f'    uint64_t a = pool_use(0x42ull, 1);\n'
        f'    uint64_t w1 = ((0x42ull + {c1}ull) ^ {c2}ull);\n'
        f'    uint64_t b = pool_use(0x42ull, 0);\n'
        f'    uint64_t w2 = (0x42ull ^ {c1}ull);\n'
        '    if (a != w1 || b != w2) { printf("mismatch\\n"); return 1; }\n'
        '    return 0;\n'
        '}\n'
    )
    _run(text, drv, str(tmp_path))

    # Over the 900 KB conservative size guard: pool must stay disabled so ldr Xt, label cannot overflow +-1 MiB.
    big_fn = Fn(name='huge_fn', leaf=True)
    big_blk = Blk(id=0, name='start')
    big_blk.ins = [Ins(O.nop)] * 60_000 + [Ins(O.copy, KL, TMP(R0), CON(2), R)]
    big_blk.jmp.type = J.ret0
    big_fn.start = big_blk
    big_fn.nblk = 1
    big_fn.con = [Con(type=CBITS, bits=0), Con(type=CBITS, bits=0), Con(type=CBITS, bits=c1)]
    target = arm64_targ.t_arm64()
    opts = CompileOptions(textonly=True)
    buf = io.StringIO()
    arm64_emitfn(big_fn, target, StringTable(), EmitState(), buf, opts)
    big_text = buf.getvalue()
    assert '.Llit' not in big_text
    assert '\tmovk\t' in big_text
    out = AsmOut(Arch.ARM64)
    emit_state = EmitState()
    arm64_asmemitfn(big_fn, target, StringTable(), emit_state, out, opts)
    big_code = bytes(out.finish(target, emit_state, options=opts).section(SectionKind.TEXT).data)
    assert bytes(assemble_text(big_text, Arch.ARM64, dialect=AsmDialect.ELF).section(SectionKind.TEXT).data) == big_code


def test_load_store_pairing(tmp_path: ta.Any) -> None:
    from ..arch.arm64.pair import pair_block
    from ..arch.arm64.types import R0
    from ..arch.arm64.types import R1
    from ..ir.ops import O
    from ..ir.types import CBITS
    from ..ir.types import KL
    from ..ir.types import MEM
    from ..ir.types import TMP
    from ..ir.types import Addr
    from ..ir.types import Con
    from ..ir.types import Fn
    from ..ir.types import Ins
    from ..ir.types import R

    il = """
export function $st_adj(l %p, l %a, l %b) {
@start
    %p8 =l add %p, 8
    storel %a, %p
    storel %b, %p8
    ret
}
export function $st_rev(l %p, l %a, l %b) {
@start
    %p8 =l add %p, 8
    storel %b, %p8
    storel %a, %p
    ret
}
export function $st_zero(l %p) {
@start
    %p8 =l add %p, 8
    storel 0, %p
    storel 0, %p8
    ret
}
export function l $ld_adj(l %p) {
@start
    %p8 =l add %p, 8
    %a =l loadl %p
    %b =l loadl %p8
    %s =l add %a, %b
    ret %s
}
export function d $fp_pair(l %p, l %q) {
@start
    %p8 =l add %p, 8
    %q8 =l add %q, 8
    %a =d loadd %p
    %b =d loadd %p8
    stored %a, %q
    stored %b, %q8
    %s =d add %a, %b
    ret %s
}
export function l $st_win(l %p, l %a, l %b, l %d) {
@start
    %p8 =l add %p, 8
    storel %a, %p
    %c =l add %d, 7
    storel %b, %p8
    %r =l add %c, %a
    ret %r
}
export function l $ld_win(l %p, l %x) {
@start
    %p8 =l add %p, 8
    %a =l loadl %p
    %t =l add %x, 7
    %b =l loadl %p8
    %s =l add %a, %b
    %r =l add %s, %t
    ret %r
}
export function l $ld_chase(l %p) {
@start
    %q =l loadl %p
    %q8 =l add %q, 8
    %v =l loadl %q8
    ret %v
}
export function l $st_alias(l %p, l %q, l %a, l %b) {
@start
    %p8 =l add %p, 8
    storel %a, %p
    %v =l loadl %q
    storel %b, %p8
    ret %v
}
export function l $ld_alias(l %p, l %q, l %v) {
@start
    %p8 =l add %p, 8
    %a =l loadl %p
    storel %v, %q
    %b =l loadl %p8
    %s =l add %a, %b
    ret %s
}
export function $st_unaligned(l %p, l %a, l %b) {
@start
    %p4 =l add %p, 4
    %p12 =l add %p, 12
    storel %a, %p4
    storel %b, %p12
    ret
}
export function $st_oor(l %p, l %a, l %b) {
@start
    %p1 =l add %p, 512
    %p2 =l add %p, 520
    storel %a, %p1
    storel %b, %p2
    ret
}
"""
    text = _text(il)
    bodies = _bodies(text)

    assert any(line.startswith('stp\tx1, x2, [x0]') for line in bodies['st_adj']), bodies['st_adj']
    assert any(line.startswith('stp\tx1, x2, [x0]') for line in bodies['st_rev']), bodies['st_rev']
    assert any(line.startswith('stp\txzr, xzr, [x0]') for line in bodies['st_zero']), bodies['st_zero']
    assert any(line.startswith('ldp\t') for line in bodies['ld_adj']), bodies['ld_adj']
    assert any(line.startswith('ldp\td') for line in bodies['fp_pair']), bodies['fp_pair']
    assert any(line.startswith('stp\td') for line in bodies['fp_pair']), bodies['fp_pair']
    assert any(line.startswith('stp\t') for line in bodies['st_win']), bodies['st_win']
    assert any(line.startswith('ldp\t') for line in bodies['ld_win']), bodies['ld_win']

    # Safety guards: must NOT form pairs across aliasing barriers, base clobber, unaligned, or >504 offsets.
    assert not any(line.startswith('ldp\t') for line in bodies['ld_chase']), bodies['ld_chase']
    assert not any(line.startswith('stp\t') for line in bodies['st_alias']), bodies['st_alias']
    assert not any(line.startswith('ldp\t') for line in bodies['ld_alias']), bodies['ld_alias']
    assert not any(line.startswith('stp\t') for line in bodies['st_unaligned']), bodies['st_unaligned']
    assert not any(line.startswith('stp\t') for line in bodies['st_oor']), bodies['st_oor']

    # Direct pair_block unit guards for ARM64 ldp UNPREDICTABLE (Rt == Rt2) and base-overwrite (c1.reg == base).
    fn = Fn(name='g')
    fn.mem = [Addr(Con(CBITS, bits=0), TMP(R0), R, 1), Addr(Con(CBITS, bits=8), TMP(R0), R, 1)]
    ins_same_rt = [
        Ins(O.load, KL, TMP(R1), MEM(0), R),
        Ins(O.load, KL, TMP(R1), MEM(1), R),
    ]
    assert pair_block(ins_same_rt, fn, lambda _: 0) is None
    ins_clobber_base = [
        Ins(O.load, KL, TMP(R0), MEM(0), R),
        Ins(O.load, KL, TMP(R1), MEM(1), R),
    ]
    assert pair_block(ins_clobber_base, fn, lambda _: 0) is None

    _check_bytes(il, text, str(tmp_path))

    drv = """
#include <stdint.h>
#include <stdio.h>
extern void st_adj(uint64_t *, uint64_t, uint64_t);
extern void st_rev(uint64_t *, uint64_t, uint64_t);
extern void st_zero(uint64_t *);
extern uint64_t ld_adj(uint64_t *);
extern double fp_pair(double *, double *);
extern uint64_t st_win(uint64_t *, uint64_t, uint64_t, uint64_t);
extern uint64_t ld_win(uint64_t *, uint64_t);
extern uint64_t ld_chase(uint64_t *);
extern uint64_t st_alias(uint64_t *, uint64_t *, uint64_t, uint64_t);
extern uint64_t ld_alias(uint64_t *, uint64_t *, uint64_t);
int main(void) {
    uint64_t buf[4] = {0, 0, 0, 0};
    st_adj(buf, 0x1111ull, 0x2222ull);
    if (buf[0] != 0x1111ull || buf[1] != 0x2222ull) return 1;
    st_rev(buf, 0x3333ull, 0x4444ull);
    if (buf[0] != 0x3333ull || buf[1] != 0x4444ull) return 2;
    if (ld_adj(buf) != 0x7777ull) return 3;
    st_zero(buf);
    if (buf[0] != 0 || buf[1] != 0) return 4;
    double dsrc[2] = {1.5, 2.25}, ddst[2] = {0.0, 0.0};
    if (fp_pair(dsrc, ddst) != 3.75 || ddst[0] != 1.5 || ddst[1] != 2.25) return 5;
    if (st_win(buf, 10, 20, 23) != 40 || buf[0] != 10 || buf[1] != 20) return 6;
    if (ld_win(buf, 5) != 42) return 7;
    uint64_t node[2] = {0, 0x9999ull};
    buf[0] = (uint64_t)(uintptr_t)node;
    if (ld_chase(buf) != 0x9999ull) return 8;
    buf[0] = 1; buf[1] = 2;
    if (st_alias(buf, &buf[0], 100, 200) != 100 || buf[0] != 100 || buf[1] != 200) return 9;
    buf[0] = 5; buf[1] = 6;
    if (ld_alias(buf, &buf[1], 70) != 75) return 10;
    return 0;
}
"""
    _run(text, drv, str(tmp_path))


def test_conditional_select(tmp_path: ta.Any) -> None:
    il = """
export function l $max_l(l %a, l %b) {
@start
    %c =w csgtl %a, %b
    jnz %c, @t, @f
@t
    jmp @j
@f
    jmp @j
@j
    %r =l phi @t %a, @f %b
    ret %r
}
export function l $sel_zero_else(l %a, l %b) {
@start
    %c =w csltl %a, %b
    jnz %c, @t, @f
@t
    %v =l add %a, 5
    jmp @j
@f
    jmp @j
@j
    %r =l phi @t %v, @f 0
    ret %r
}
export function l $sel_zero_then(l %x, l %y) {
@start
    %c =w ceql %x, 10
    jnz %c, @t, @f
@t
    jmp @j
@f
    jmp @j
@j
    %r =l phi @t 0, @f %y
    ret %r
}
export function l $sel_const_first(l %x, l %a, l %b) {
@start
    %c =w csltl 10, %x
    jnz %c, @t, @f
@t
    jmp @j
@f
    jmp @j
@j
    %r =l phi @t %a, @f %b
    ret %r
}
export function l $sel_and_mask(l %x, l %a, l %b) {
@start
    %m =l and %x, 15
    %c =w cnel %m, 0
    jnz %c, @t, @f
@t
    jmp @j
@f
    jmp @j
@j
    %r =l phi @t %a, @f %b
    ret %r
}
export function l $sel_two_phis(l %a, l %b) {
@start
    %c =w csltl %a, %b
    jnz %c, @t, @f
@t
    jmp @j
@f
    jmp @j
@j
    %lo =l phi @t %a, @f %b
    %hi =l phi @t %b, @f %a
    %d =l sub %hi, %lo
    ret %d
}
export function l $sel_fp_lt(d %x, d %y, l %a, l %b) {
@start
    %c =w cltd %x, %y
    jnz %c, @t, @f
@t
    jmp @j
@f
    jmp @j
@j
    %r =l phi @t %a, @f %b
    ret %r
}
export function l $sel_fp_eq(d %x, d %y, l %a, l %b) {
@start
    %c =w ceqd %x, %y
    jnz %c, @t, @f
@t
    jmp @j
@f
    jmp @j
@j
    %r =l phi @t %a, @f %b
    ret %r
}
"""
    text = _text(il)
    bodies = _bodies(text)
    for name in (
        'max_l', 'sel_zero_else', 'sel_zero_then', 'sel_const_first',
        'sel_and_mask', 'sel_two_phis', 'sel_fp_lt', 'sel_fp_eq',
    ):
        assert any(line.startswith('csel\t') for line in bodies[name]), (name, bodies[name])
    assert any(', xzr, ' in line for line in bodies['sel_zero_else']), bodies['sel_zero_else']
    assert any(', xzr, ' in line for line in bodies['sel_zero_then']), bodies['sel_zero_then']
    assert any(line.startswith('tst\t') for line in bodies['sel_and_mask']), bodies['sel_and_mask']
    assert sum(line.startswith('csel\t') for line in bodies['sel_two_phis']) == 2, bodies['sel_two_phis']
    assert any(line.startswith('fcmpe\t') for line in bodies['sel_fp_lt']), bodies['sel_fp_lt']
    assert any(line.startswith('fcmpe\t') for line in bodies['sel_fp_eq']), bodies['sel_fp_eq']

    _check_bytes(il, text, str(tmp_path))

    drv = """
#include <math.h>
#include <stdint.h>
#include <stdio.h>
extern int64_t max_l(int64_t, int64_t);
extern int64_t sel_zero_else(int64_t, int64_t);
extern int64_t sel_zero_then(int64_t, int64_t);
extern int64_t sel_const_first(int64_t, int64_t, int64_t);
extern int64_t sel_and_mask(int64_t, int64_t, int64_t);
extern int64_t sel_two_phis(int64_t, int64_t);
extern int64_t sel_fp_lt(double, double, int64_t, int64_t);
extern int64_t sel_fp_eq(double, double, int64_t, int64_t);
int main(void) {
    if (max_l(3, 7) != 7 || max_l(9, -2) != 9) return 1;
    if (sel_zero_else(3, 7) != 8 || sel_zero_else(7, 3) != 0) return 2;
    if (sel_zero_then(10, 99) != 0 || sel_zero_then(11, 99) != 99) return 3;
    if (sel_const_first(11, 100, 200) != 100 || sel_const_first(10, 100, 200) != 200) return 4;
    if (sel_and_mask(0x10, 10, 20) != 20 || sel_and_mask(0x12, 10, 20) != 10) return 5;
    if (sel_two_phis(10, 25) != 15 || sel_two_phis(25, 10) != 15) return 6;
    if (sel_fp_lt(1.0, 2.0, 11, 22) != 11 || sel_fp_lt(2.0, 1.0, 11, 22) != 22) return 7;
    if (sel_fp_lt(NAN, 1.0, 11, 22) != 22 || sel_fp_lt(1.0, NAN, 11, 22) != 22) return 8;
    if (sel_fp_eq(1.5, 1.5, 11, 22) != 11 || sel_fp_eq(NAN, NAN, 11, 22) != 22) return 9;
    return 0;
}
"""
    _run(text, drv, str(tmp_path))
