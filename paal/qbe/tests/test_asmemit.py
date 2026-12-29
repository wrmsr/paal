"""
The asm emitters (asmemit.py, amd64/asmemit.py, arm64/asmemit.py) against the asm text: over the whole corpus, for
each target that has one, a compile assembled by the asm emitter links to the same image as the same compile written
as asm text and read by asm's text frontend - code, data and constants, every symbol at the same address.

The two modules are not identical, by design: the text frontend resolves a call to a same-section local function in
place where the emitter leaves a relocation, and it makes a symbol of every label. Linking makes them comparable.
asm's in-memory linker cannot apply GOT relocations; those are left unapplied on both sides, and must be the same on
both.
"""
import io
import os.path

import pytest

from ...asm.arches import Arch
from ...asm.dialects import AsmDialect
from ...asm.errors import UnsupportedFeatureError
from ...asm.linking import Amd64Linker
from ...asm.linking import Arm64Linker
from ...asm.linking import Linker
from ...asm.linking import link_module
from ...asm.lite.errors import RelocationError
from ...asm.relocations import Relocation
from ...asm.sections import SectionKind
from ...asm.text.parsing import assemble_text
from .. import util
from ..amd64 import targ as amd64_targ
from ..amd64.asmemit import _Amd64SysvAsmEmitfn
from ..amd64.emit import _E
from ..amd64.emit import _Amd64SysvEmitfn
from ..amd64.types import RBP
from ..amd64.types import XMM0
from ..amd64.types import XMM1
from ..arm64 import targ as arm64_targ
from ..asmemit import AsmOut
from ..check import nn
from ..driver import Driver
from ..ops import O
from ..types import CBITS
from ..types import CON
from ..types import KD
from ..types import KL
from ..types import SLOT
from ..types import TMP
from ..types import Con
from ..types import Fn
from ..types import Ins
from ..types import R
from ..util import Context
from . import harness


_TARGETS = frozendict({
    'arm64': (arm64_targ.t_arm64, Arch.ARM64, AsmDialect.ELF),
    'arm64_apple': (arm64_targ.t_arm64_apple, Arch.ARM64, AsmDialect.MACHO),
    'amd64_sysv': (amd64_targ.t_amd64_sysv, Arch.AMD64, AsmDialect.ELF),
    'amd64_apple': (amd64_targ.t_amd64_apple, Arch.AMD64, AsmDialect.MACHO),
})

# thread-local storage: asm supports none of it, so both ways refuse these
_TLS = frozenset(['tls.ssa'])


def _ctx(target):
    ctx = Context()
    util.set_target(ctx, _TARGETS[target][0]())
    return ctx


def _by_text(text, target):
    _, arch, dialect = _TARGETS[target]
    ctx = _ctx(target)
    out = io.StringIO()
    Driver(ctx, out).parse(io.StringIO(text), '-')
    nn(ctx.T.emitfin)(ctx, out)
    return assemble_text(out.getvalue(), arch, dialect=dialect)


def _by_asm(text, target):
    ctx = _ctx(target)
    out = AsmOut(_TARGETS[target][1])
    Driver(ctx, None, asm=out).parse(io.StringIO(text), '-')
    return out.finish(ctx)


class _RecordingLinker(Linker):
    """asm's linker for the arch, recording (not failing on) the relocations it cannot apply."""

    def __init__(self, arch):
        super().__init__()

        self._inner = Amd64Linker() if arch is Arch.AMD64 else Arm64Linker()
        self.unapplied: list[Relocation] = []

    def apply(self, buf, reloc, *, symbol_addr, field_addr):
        try:
            self._inner.apply(buf, reloc, symbol_addr=symbol_addr, field_addr=field_addr)
        except RelocationError:
            self.unapplied.append(reloc)


def _link(module, arch, externs):
    linker = _RecordingLinker(arch)
    image = link_module(
        linker,
        module,
        base=0x400000,
        extra_symbols={n: 0x800000 + 16 * i for i, n in enumerate(externs)},
    )
    return image, linker.unapplied


@pytest.mark.parametrize('target', sorted(_TARGETS))
def test_the_asm_emitter_links_to_what_the_text_does(any_ssa_file, target):
    with open(any_ssa_file) as f:
        text = f.read()
    if harness.target_skipped(text, target):
        pytest.skip(f'skip-marked for {target}')
    if os.path.basename(any_ssa_file) in _TLS:
        with pytest.raises(UnsupportedFeatureError):
            _by_asm(text, target)
        return

    by_text = _by_text(text, target)
    by_asm = _by_asm(text, target)

    arch = _TARGETS[target][1]
    externs = sorted(set(by_text.undefined_symbol_names()) | set(by_asm.undefined_symbol_names()))
    want, want_unapplied = _link(by_text, arch, externs)
    got, got_unapplied = _link(by_asm, arch, externs)
    assert got.data == want.data
    assert got_unapplied == want_unapplied
    for name, addr in got.symbols.items():
        assert want.symbols.get(name) == addr, name


@pytest.mark.parametrize('target', ['amd64_sysv', 'amd64_apple'])
def test_repeated_float_negation_keeps_each_relocation(target):
    # A sign mask needs a relocation even though both operands in the memo key are registers.
    src = ''.join(f"""export function d $neg{n}(d %a) {{
@start
    %r =d neg %a
    ret %r
}}
""" for n in range(3))
    text = _by_text(src, target).section(SectionKind.TEXT)
    direct = _by_asm(src, target).section(SectionKind.TEXT)
    assert len(direct.relocations) == 3
    assert [r.offset for r in direct.relocations] == [r.offset for r in text.relocations]


@pytest.mark.parametrize('op', [O.add, O.sub, O.div])
def test_two_address_conversion_preserves_allocated_operands(op):
    ctx = _ctx('amd64_sysv')
    ctx.options['textonly'] = True
    f = io.StringIO()
    e = _E(f, Fn())
    ins = Ins(op, KD, TMP(XMM0), TMP(XMM1), TMP(XMM0))
    original = ins.copy()
    _Amd64SysvEmitfn(ctx)._emitins(ins, e)
    assert ins == original
    out = AsmOut(Arch.AMD64)
    _Amd64SysvAsmEmitfn(ctx, out)._emitins(ins, e)
    assert ins == original
    assert out.assembler.finish().data == assemble_text('.text\n' + f.getvalue(), Arch.AMD64).sections[0].data


def test_a_64_bit_constant_stored_to_a_slot():
    # `movl $N, slot` then `movl $N>>32, 4+slot`: the form asm's text frontend once could not read
    ctx = _ctx('amd64_sysv')
    fn = Fn()
    fn.con = [Con(type=CBITS, bits=0xDEADDEAD), Con(type=CBITS, bits=0), Con(type=CBITS, bits=-81985529216486895)]
    fn.slot = 4

    def ins():
        return Ins(O.copy, KL, SLOT(2), CON(2), R)

    f = io.StringIO()
    e = _E(f, fn)
    e.fp = RBP
    _Amd64SysvEmitfn(ctx)._emitins(ins(), e)
    assert f.getvalue() == (
        '\tmovl $-81985529216486895, -8(%rbp)\n'
        '\tmovl $-81985529216486895>>32, 4+-8(%rbp)\n'
    )

    out = AsmOut(Arch.AMD64)
    e = _E(io.StringIO(), fn)
    e.fp = RBP
    _Amd64SysvAsmEmitfn(ctx, out)._emitins(ins(), e)

    want = bytes.fromhex('c745f811325476c745fc98badcfe')  # (llvm-mc's and gas's)
    assert out.assembler.finish().data == want
    assert assemble_text('.text\n' + f.getvalue(), Arch.AMD64).sections[0].data == want


def test_amd64_isel_and_peepholes(tmp_path):
    import subprocess

    from ...asm.sections import SectionKind

    il = """
export function l $shl_addr(l %p, l %i) {
@start
    %off =l shl %i, 3
    %a =l add %p, %off
    %v =l loadl %a
    ret %v
}
export function l $sub_addr(l %p) {
@start
    %a =l sub %p, 16
    %v =l loadl %a
    ret %v
}
export function d $fp_pzero() {
@start
    ret d_0.0
}
export function d $fp_nzero() {
@start
    ret d_-0.0
}
export function d $fp_add_pzero(d %x) {
@start
    %r =d add %x, d_0.0
    ret %r
}
export function l $and_narrow(l %x) {
@start
    %m =l and %x, 7
    ret %m
}
export function l $and_neg(l %x) {
@start
    %m =l and %x, -2
    ret %m
}
export function l $shl_lea(l %x) {
@start
    %y =l shl %x, 1
    %z =l shl %x, 3
    %r =l add %y, %z
    ret %r
}
export function l $sel_and_test(l %x, l %a, l %b) {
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
"""
    ctx = _ctx('amd64_sysv')
    out_s = io.StringIO()
    Driver(ctx, out_s).parse(io.StringIO(il), '-')
    nn(ctx.T.emitfin)(ctx, out_s)
    text = out_s.getvalue()

    bodies: dict[str, list[str]] = {}
    cur: list[str] | None = None
    for line in text.splitlines():
        if line.endswith(':') and not line.startswith(('.L', '\t')):
            cur = bodies.setdefault(line[:-1], [])
        elif cur is not None and line.startswith('\t') and not line.startswith('\t.'):
            cur.append(line.strip())

    # shl 3 folds into (, %rsi, 8) addressing with no shl or add
    assert any(', 8)' in l for l in bodies['shl_addr']), bodies['shl_addr']
    assert not any(l.startswith(('shl', 'add')) for l in bodies['shl_addr']), bodies['shl_addr']
    # sub 16 folds into -16(%rdi) with no sub
    assert any('-16(' in l for l in bodies['sub_addr']), bodies['sub_addr']
    assert not any(l.startswith('sub') for l in bodies['sub_addr']), bodies['sub_addr']
    # +0.0 uses xorpd (zero .rodata); -0.0 must NOT use xorpd
    assert any(l.startswith('xorpd ') for l in bodies['fp_pzero']), bodies['fp_pzero']
    assert any(l.startswith('xorpd ') for l in bodies['fp_add_pzero']), bodies['fp_add_pzero']
    assert not any(l.startswith('xorpd ') for l in bodies['fp_nzero']), bodies['fp_nzero']
    # non-negative 32-bit mask narrows to andl; negative mask stays andq
    assert any(l.startswith('andl $7,') for l in bodies['and_narrow']), bodies['and_narrow']
    assert any(l.startswith('andq $-2,') for l in bodies['and_neg']), bodies['and_neg']
    # 3-address shl 1/3 uses lea
    assert any(l.startswith('leaq ') for l in bodies['shl_lea']), bodies['shl_lea']
    # and + cne 0 + sel fuses into testb/testl + cmov
    assert any(l.startswith('test') for l in bodies['sel_and_test']), bodies['sel_and_test']
    assert any(l.startswith('cmov') for l in bodies['sel_and_test']), bodies['sel_and_test']

    # textonly +0.0 produces zero relocations
    ctx_to = Context()
    ctx_to.options['textonly'] = True
    util.set_target(ctx_to, amd64_targ.t_amd64_sysv())
    out_to = AsmOut(Arch.AMD64)
    Driver(ctx_to, None, asm=out_to).parse(
        io.StringIO('export function d $z() {\n@start\n\tret d_0.0\n}\n'), '-',
    )
    assert len(out_to.finish(ctx_to).section(SectionKind.TEXT).relocations) == 0

    # Byte-for-byte link identity between emit.py and asmemit.py
    by_text = assemble_text(text, Arch.AMD64, dialect=AsmDialect.ELF)
    by_asm = _by_asm(il, 'amd64_sysv')
    want, _ = _link(by_text, Arch.AMD64, [])
    got, _ = _link(by_asm, Arch.AMD64, [])
    assert got.data == want.data

    # Native runtime execution check (only when the host toolchain matches amd64_sysv)
    if harness.native_target() != 'amd64_sysv':
        return
    asm_p = os.path.join(tmp_path, 't.s')
    drv_p = os.path.join(tmp_path, 'd.c')
    exe_p = os.path.join(tmp_path, 't.exe')
    with open(asm_p, 'w') as f:
        f.write(text)
    with open(drv_p, 'w') as f:
        f.write("""
#include <stdint.h>
#include <string.h>
extern uint64_t shl_addr(uint64_t *, uint64_t);
extern uint64_t sub_addr(uint64_t *);
extern double fp_pzero(void);
extern double fp_nzero(void);
extern double fp_add_pzero(double);
extern uint64_t and_narrow(uint64_t);
extern uint64_t and_neg(uint64_t);
extern uint64_t shl_lea(uint64_t);
extern uint64_t sel_and_test(uint64_t, uint64_t, uint64_t);
static uint64_t dbits(double d) { uint64_t u; memcpy(&u, &d, 8); return u; }
int main(void) {
    uint64_t arr[6] = {10, 20, 30, 40, 50, 60};
    if (shl_addr(arr, 4) != 50) return 1;
    if (sub_addr(arr + 4) != 30) return 2;
    if (dbits(fp_pzero()) != 0ull) return 3;
    if (dbits(fp_nzero()) != 0x8000000000000000ull) return 4;
    if (dbits(fp_add_pzero(-0.0)) != 0ull) return 5;
    if (and_narrow(0x123456789abcdef5ull) != 5ull) return 6;
    if (and_neg(0x123456789abcdef5ull) != 0x123456789abcdef4ull) return 7;
    if (shl_lea(7) != 70) return 8;
    if (sel_and_test(0x10, 11, 22) != 22 || sel_and_test(0x13, 11, 22) != 11) return 9;
    return 0;
}
""")
    subprocess.run(['cc', '-o', exe_p, drv_p, asm_p], check=True)
    subprocess.run([exe_p], check=True)


@pytest.mark.parametrize('target', ['amd64_sysv', 'arm64'])
def test_rcon_tag2_packing_boundary_constants_and_text_identity(target: str) -> None:
    """
    Verify RCON `tag 2` integer key packing across signed/unsigned 32-bit, 36-bit, 42-bit, and 64-bit constant
    boundaries, negative numbers, slots, and memory operands on both amd64 and arm64.
    """

    il = """
export function l $consts(l %x, l %p) {
@start
    %s =l alloc8 16
    storel %x, %s
    %a0 =l add %x, 0
    %a1 =l add %a0, 1
    %a2 =l add %a1, -1
    %a3 =l add %a2, -8
    %a4 =l and %a3, 2147483647
    %a5 =l xor %a4, -2147483648
    %a6 =l and %a5, 4294967295
    %a7 =l add %a6, 34359738367
    %a8 =l add %a7, -34359738368
    %a9 =l xor %a8, 1311768467463790320
    %a10 =l add %a9, -1311768467463790320
    %v =l loadl %s
    %m =l loadl %p
    %r0 =l add %a10, %v
    %r1 =l add %r0, %m
    ret %r1
}
export function l $leaf_and_nonleaf(l %a, l %b) {
@start
    %c =l call $ext_fn(l %a, l 42, l -7)
    %d =l add %c, %b
    %e =l sub %d, 2147483647
    ret %e
}
"""
    by_text = _by_text(il, target)
    arch = _TARGETS[target][1]

    from ..asmemit import InsMemoMap  # noqa: PLC0415
    from ..asmemit import set_ins_memos  # noqa: PLC0415

    shared: InsMemoMap = {}
    ctx = _ctx(target)
    set_ins_memos(ctx, shared)
    out = AsmOut(arch)
    Driver(ctx, None, asm=out).parse(io.StringIO(il), '-')
    by_asm = out.finish(ctx)

    want, _ = _link(by_text, arch, ['ext_fn'])
    got, _ = _link(by_asm, arch, ['ext_fn'])
    assert got.data == want.data

    # Verify small integer constants packed into `int` keys rather than tuples.
    all_keys = [k for m in shared.values() for k in m]
    assert all_keys
    int_keys = [k for k in all_keys if type(k) is int]
    assert len(int_keys) >= len(all_keys) // 2, (
        f'expected majority packed int keys, got {len(int_keys)}/{len(all_keys)}'
    )


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_cross_function_ins_memo_reuse_bit_identical(arch: str) -> None:
    """
    Reusing flavor-keyed instruction memos via `reuse_ins_memos()` across distinct functions (leaf/non-leaf, spills,
    FP, calls, mixed `cpu_caps`) must yield bit-identical code and stackmaps in both compilation orders and clean up
    properly on exit/exception.
    """

    from ...mir.backend import active_ins_memos  # noqa: PLC0415
    from ...mir.backend import qbe_to_code  # noqa: PLC0415
    from ...mir.backend import reuse_ins_memos  # noqa: PLC0415
    from ...targets import CPU_CAP_ARM64_LSE  # noqa: PLC0415

    funcs = [
        """
export function l $f_leaf(l %x, l %y) {
@start
    %a =l add %x, 8
    %b =l sub %y, -16
    %c =l and %a, 255
    %d =l add %b, %c
    ret %d
}
""",
        """
export function l $f_spill(l %x, l %y, l %z, l %cb) {
@start
    %a =l add %x, 8
    %b =l sub %y, -16
    %c =l mul %z, 3
    %r =l call %cb(l %a, l %b)
    %t =l add %r, %c
    %u =l add %t, %a
    %v =l add %u, %b
    ret %v
}
""",
        """
export function d $f_fp(d %a, d %b) {
@start
    %s =d add %a, %b
    %n =d neg %s
    %m =d mul %n, d_2.5
    ret %m
}
""",
        """
export function l $f_loop(l %n, l %p) {
@start
    jmp @loop
@loop
    %i =l phi @start 0, @body %i1
    %acc =l phi @start 0, @body %acc1
    %cond =w csltl %i, %n
    jnz %cond, @body, @done
@body
    %off =l shl %i, 3
    %addr =l add %p, %off
    %v =l loadl %addr
    %acc1 =l add %acc, %v
    %i1 =l add %i, 1
    jmp @loop
@done
    ret %acc
}
""",
    ]

    caps_list = [0, CPU_CAP_ARM64_LSE] if arch == 'arm64' else [0]
    cases = [(src, caps) for caps in caps_list for src in funcs]

    assert active_ins_memos() is None
    baseline = [qbe_to_code(src, arch, cpu_caps=caps) for src, caps in cases]

    # Forward order with shared memo
    with reuse_ins_memos() as shared_fwd:
        assert active_ins_memos() is shared_fwd
        fwd = [qbe_to_code(src, arch, cpu_caps=caps) for src, caps in cases]
        assert sum(len(m) for m in shared_fwd.values()) > 0
        if arch == 'arm64':
            assert len(shared_fwd) >= 2  # distinct `lse` flavors must stay separate
    assert active_ins_memos() is None
    assert not shared_fwd  # owned memo cleared on exit
    assert fwd == baseline

    # Reverse order with explicit caller-owned memo + nesting + exception restoration
    ext: dict = {}
    with reuse_ins_memos(ext):
        rev = [qbe_to_code(src, arch, cpu_caps=caps) for src, caps in reversed(cases)]
        try:
            with reuse_ins_memos() as inner:
                assert active_ins_memos() is inner
                raise RuntimeError('abort-inner')
        except RuntimeError:
            pass
        assert active_ins_memos() is ext
    assert active_ins_memos() is None
    assert len(ext) > 0  # caller-owned memo is NOT auto-cleared on exit
    assert list(reversed(rev)) == baseline
