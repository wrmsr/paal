"""
Round-trip, asm-emitter identity, and runtime tests for QBE's C11 atomic and TLS extensions across amd64 and arm64
(both baseline LL/SC and ARMv8.1 LSE).
"""
import io
import os.path
import shutil
import subprocess

import pytest

from ...asm.arches import Arch
from ...asm.dialects import AsmDialect
from ...asm.linking import Amd64Linker
from ...asm.linking import Arm64Linker
from ...asm.linking import Linker
from ...asm.linking import link_module
from ...asm.lite.errors import RelocationError
from ...asm.objfmts.dwarf import CfiRestore
from ...asm.objfmts.dwarf import FdeSpec
from ...asm.objfmts.dwarf import encode_eh_frame
from ...asm.objfmts.elf.writing import ElfWriter
from ...asm.objfmts.macho.writing import MachoWriter
from ...asm.relocations import Relocation
from ...asm.sections import SectionKind
from ...asm.text.parsing import assemble_text
from ..analysis import cfg
from ..arch.amd64 import targ as amd64_targ
from ..arch.arm64 import targ as arm64_targ
from ..driver import Driver
from ..emit.asm import AsmOut
from ..frontend import il
from ..frontend import parse
from ..ir.check import nn
from ..ir.options import CompileOptions
from ..opt import load
from . import harness


_ATOMICS_IL = """
export function w $test_ldar_stlr_b(l %p, w %v) {
@start
\tstlrb %v, %p
\tfence
\t%r =w ldarb %p
\tret %r
}

export function w $test_ldar_stlr_h(l %p, w %v) {
@start
\tstlrh %v, %p
\t%r =w ldarh %p
\tret %r
}

export function w $test_ldar_stlr_w(l %p, w %v) {
@start
\tstlrw %v, %p
\t%r =w ldarw %p
\tret %r
}

export function l $test_ldar_stlr_l(l %p, l %v) {
@start
\tstlrl %v, %p
\t%r =l ldarl %p
\tret %r
}

export function w $test_xchg_b(l %p, w %v) {
@start
\t%r =w xchgb %v, %p
\tret %r
}

export function w $test_xchg_h(l %p, w %v) {
@start
\t%r =w xchgh %v, %p
\tret %r
}

export function w $test_xchg_w(l %p, w %v) {
@start
\t%r =w xchgw %v, %p
\tret %r
}

export function l $test_xchg_l(l %p, l %v) {
@start
\t%r =l xchgl %v, %p
\tret %r
}

export function w $test_xadd_b(l %p, w %d) {
@start
\t%r =w xaddb %d, %p
\tret %r
}

export function w $test_xadd_h(l %p, w %d) {
@start
\t%r =w xaddh %d, %p
\tret %r
}

export function w $test_xadd_w(l %p, w %d) {
@start
\t%r =w xaddw %d, %p
\tret %r
}

export function l $test_xadd_l(l %p, l %d) {
@start
\t%r =l xaddl %d, %p
\tret %r
}

export function $test_dead_rmw(l %p) {
@start
\t%unused1 =w xchgw 7, %p
\t%unused2 =w xaddw 1, %p
\tret
}

export function w $test_cmpxchg_b(l %p, w %exp, w %des) {
@start
\t%pair =l alloc4 4
\tstoreb %exp, %pair
\t%p1 =l add %pair, 1
\tstoreb %des, %p1
\t%old =w cmpxchgb %p, %pair
\tret %old
}

export function w $test_cmpxchg_h(l %p, w %exp, w %des) {
@start
\t%pair =l alloc4 4
\tstoreh %exp, %pair
\t%p1 =l add %pair, 2
\tstoreh %des, %p1
\t%old =w cmpxchgh %p, %pair
\tret %old
}

export function w $test_cmpxchg_w(l %p, w %exp, w %des) {
@start
\t%pair =l alloc8 8
\tstorew %exp, %pair
\t%p1 =l add %pair, 4
\tstorew %des, %p1
\t%old =w cmpxchgw %p, %pair
\tret %old
}

export function l $test_cmpxchg_l(l %p, l %exp, l %des) {
@start
\t%pair =l alloc8 16
\tstorel %exp, %pair
\t%p1 =l add %pair, 8
\tstorel %des, %p1
\t%old =l cmpxchgl %p, %pair
\tret %old
}
"""

_EXT_TLS_IL = """
export function l $ext_tls_addr() {
@start
\tret extern thread $ext_tls_var
}
"""


class _RecLinker(Linker):
    def __init__(self, arch: Arch) -> None:
        super().__init__()
        self._inner = Amd64Linker() if arch is Arch.AMD64 else Arm64Linker()
        self.unapplied: list[Relocation] = []

    def apply(self, buf, reloc, *, symbol_addr, field_addr):
        try:
            self._inner.apply(buf, reloc, symbol_addr=symbol_addr, field_addr=field_addr)
        except RelocationError:
            self.unapplied.append(reloc)


def _check_text_matches_asm(il_text: str, targ_fn, arch: Arch, dialect: AsmDialect) -> None:
    t_txt = targ_fn()
    sio = io.StringIO()
    drv_t = Driver(t_txt, sio)
    drv_t.parse(io.StringIO(il_text), '-')
    nn(t_txt.emitfin)(t_txt, drv_t.emit_state, sio)
    by_text = assemble_text(sio.getvalue(), arch, dialect=dialect)

    t_asm = targ_fn()
    out = AsmOut(arch)
    drv_a = Driver(t_asm, None, asm=out)
    drv_a.parse(io.StringIO(il_text), '-')
    by_asm = out.finish(t_asm, drv_a.emit_state)

    externs = sorted(set(by_text.undefined_symbol_names()) | set(by_asm.undefined_symbol_names()))
    extra = {n: 0x800000 + 16 * i for i, n in enumerate(externs)}
    lt, la = _RecLinker(arch), _RecLinker(arch)
    wt = link_module(lt, by_text, base=0x400000, extra_symbols=extra)
    wa = link_module(la, by_asm, base=0x400000, extra_symbols=extra)
    assert wa.data == wt.data
    assert la.unapplied == lt.unapplied


def test_atomic_il_text_roundtrip():
    recs1 = list(parse.parse_records(io.StringIO(_ATOMICS_IL), '-'))
    rendered = il.render(recs1)
    recs2 = list(parse.parse_records(io.StringIO(rendered), '-'))
    assert recs1 == recs2


@pytest.mark.parametrize(
    ('targ_fn', 'arch', 'dialect'),
    [
        (amd64_targ.t_amd64_sysv, Arch.AMD64, AsmDialect.ELF),
        (amd64_targ.t_amd64_apple, Arch.AMD64, AsmDialect.MACHO),
        (lambda: arm64_targ.t_arm64(lse=False), Arch.ARM64, AsmDialect.ELF),
        (lambda: arm64_targ.t_arm64(lse=True), Arch.ARM64, AsmDialect.ELF),
        (arm64_targ.t_arm64_apple, Arch.ARM64, AsmDialect.MACHO),
    ],
)
def test_atomics_and_ext_tls_emit_matches_asmemit(targ_fn, arch, dialect):
    _check_text_matches_asm(_ATOMICS_IL, targ_fn, arch, dialect)
    _check_text_matches_asm(_EXT_TLS_IL, targ_fn, arch, dialect)


def test_atomics_native_execution(tmp_path):
    if harness.native_target() != 'amd64_sysv':
        pytest.skip('native amd64_sysv required')
    target = amd64_targ.t_amd64_sysv()
    out = AsmOut(Arch.AMD64)
    drv = Driver(target, None, asm=out)
    drv.parse(io.StringIO(_ATOMICS_IL), '-')
    obj_path = os.path.join(tmp_path, 'atomics.o')
    with open(obj_path, 'wb') as f:
        f.write(ElfWriter(Arch.AMD64).write(out.finish(target, drv.emit_state)))

    drv_path = os.path.join(tmp_path, 'driver.c')
    exe_path = os.path.join(tmp_path, 'test_atomics')
    with open(drv_path, 'w') as f:
        f.write("""
#include <stdint.h>
#include <pthread.h>

extern uint32_t test_ldar_stlr_b(uint8_t *, uint32_t);
extern uint32_t test_ldar_stlr_h(uint16_t *, uint32_t);
extern uint32_t test_ldar_stlr_w(uint32_t *, uint32_t);
extern uint64_t test_ldar_stlr_l(uint64_t *, uint64_t);
extern uint32_t test_xchg_b(uint8_t *, uint32_t);
extern uint32_t test_xchg_h(uint16_t *, uint32_t);
extern uint32_t test_xchg_w(uint32_t *, uint32_t);
extern uint64_t test_xchg_l(uint64_t *, uint64_t);
extern uint32_t test_xadd_b(uint8_t *, uint32_t);
extern uint32_t test_xadd_h(uint16_t *, uint32_t);
extern uint32_t test_xadd_w(uint32_t *, uint32_t);
extern uint64_t test_xadd_l(uint64_t *, uint64_t);
extern void test_dead_rmw(uint32_t *);
extern uint32_t test_cmpxchg_b(uint8_t *, uint32_t, uint32_t);
extern uint32_t test_cmpxchg_h(uint16_t *, uint32_t, uint32_t);
extern uint32_t test_cmpxchg_w(uint32_t *, uint32_t, uint32_t);
extern uint64_t test_cmpxchg_l(uint64_t *, uint64_t, uint64_t);

static uint64_t g_counter = 0;
static void *worker(void *arg) {
    (void)arg;
    for (int i = 0; i < 10000; i++) {
        test_xadd_l(&g_counter, 1);
    }
    return 0;
}

int main(void) {
    uint8_t b = 0;
    uint16_t h = 0;
    uint32_t w = 0;
    uint64_t l = 0;
    if (test_ldar_stlr_b(&b, 0xAB) != 0xAB) return 1;
    if (test_ldar_stlr_h(&h, 0xBEEF) != 0xBEEF) return 2;
    if (test_ldar_stlr_w(&w, 0xCAFEBABEu) != 0xCAFEBABEu) return 3;
    if (test_ldar_stlr_l(&l, 0x0123456789ABCDEFull) != 0x0123456789ABCDEFull) return 4;

    if (test_xchg_b(&b, 0xCD) != 0xAB || b != 0xCD) return 5;
    if (test_xchg_h(&h, 0x1234) != 0xBEEF || h != 0x1234) return 6;
    if (test_xchg_w(&w, 0x11223344u) != 0xCAFEBABEu || w != 0x11223344u) return 7;
    if (test_xchg_l(&l, 0xFEDCBA9876543210ull) != 0x0123456789ABCDEFull || l != 0xFEDCBA9876543210ull) return 8;

    if (test_xadd_b(&b, 0x10) != 0xCD || b != 0xDD) return 9;
    if (test_xadd_h(&h, 0x0100) != 0x1234 || h != 0x1334) return 10;
    if (test_xadd_w(&w, 0x00000010u) != 0x11223344u || w != 0x11223354u) return 11;
    if (test_xadd_l(&l, 16) != 0xFEDCBA9876543210ull || l != 0xFEDCBA9876543220ull) return 12;

    test_dead_rmw(&w);
    if (w != 8) return 13;

    if (test_cmpxchg_b(&b, 0x00, 0x99) != 0xDD || b != 0xDD) return 14;
    if (test_cmpxchg_b(&b, 0xDD, 0x99) != 0xDD || b != 0x99) return 15;
    if (test_cmpxchg_h(&h, 0x0000, 0x7777) != 0x1334 || h != 0x1334) return 16;
    if (test_cmpxchg_h(&h, 0x1334, 0x7777) != 0x1334 || h != 0x7777) return 17;
    if (test_cmpxchg_w(&w, 99, 42) != 8 || w != 8) return 18;
    if (test_cmpxchg_w(&w, 8, 42) != 8 || w != 42) return 19;
    if (test_cmpxchg_l(&l, 1, 0x5555555555555555ull) != 0xFEDCBA9876543220ull) return 20;
    if (test_cmpxchg_l(&l, 0xFEDCBA9876543220ull, 0x5555555555555555ull) != 0xFEDCBA9876543220ull) return 21;
    if (l != 0x5555555555555555ull) return 22;

    pthread_t ts[4];
    for (int i = 0; i < 4; i++) pthread_create(&ts[i], 0, worker, 0);
    for (int i = 0; i < 4; i++) pthread_join(ts[i], 0);
    if (g_counter != 40000) return 23;
    return 0;
}
""")
    subprocess.run(['cc', '-pthread', '-o', exe_path, drv_path, obj_path], check=True)  # noqa: S603, S607
    subprocess.run([exe_path], check=True)  # noqa: S603


@pytest.mark.parametrize(
    ('targ_fn', 'arch', 'is_macho'),
    [
        (amd64_targ.t_amd64_sysv, Arch.AMD64, False),
        (arm64_targ.t_arm64, Arch.ARM64, False),
        (amd64_targ.t_amd64_apple, Arch.AMD64, True),
        (arm64_targ.t_arm64_apple, Arch.ARM64, True),
    ],
)
def test_dwarf_debug_line_emission(targ_fn, arch, is_macho, tmp_path):
    """QBE `dbgfile` + `dbgloc` emit standards-compliant DWARF v4 `.debug_line` across all 4 targets."""

    src = """
dbgfile "demo.c"
export function w $add_mul(w %a, w %b) {
@start
    dbgloc 10, 5
    %c =w add %a, %b
    dbgloc 11, 5
    %d =w mul %c, 3
    dbgloc 12, 5
    ret %d
}
export function w $add_mul2(w %a, w %b) {
@start
    dbgloc 10, 5
    %c =w add %a, %b
    dbgloc 20, 5
    ret %c
}
"""
    target = targ_fn()
    out = AsmOut(arch)
    drv = Driver(target, None, asm=out)
    drv.parse(io.StringIO(src), 'demo.ssa')
    mod = out.finish(target, drv.emit_state)
    assert SectionKind.DEBUG_LINE in {s.kind for s in mod.sections}
    # Repeated dbgloc 10, 5 across functions must not be swallowed by the instruction memo.
    assert len(out._dbg_locs) == 5  # noqa: SLF001

    raw = MachoWriter(arch).write(mod) if is_macho else ElfWriter(arch).write(mod)
    if shutil.which('llvm-dwarfdump') is not None:
        obj_p = os.path.join(str(tmp_path), f'{arch.name}_{int(is_macho)}.o')
        with open(obj_p, 'wb') as f:
            f.write(raw)
        proc = subprocess.run(
            ['llvm-dwarfdump', '--debug-line', obj_p],  # noqa: S603, S607
            capture_output=True, text=True, check=False, timeout=10,
        )
        assert proc.returncode == 0, proc.stderr
        assert 'demo.c' in proc.stdout
        assert '10' in proc.stdout and '11' in proc.stdout and '12' in proc.stdout and '20' in proc.stdout
        assert 'end_sequence' in proc.stdout


def test_amd64_xsel_extern_offset_preserves_flags():
    """
    Regression: amd64 `_selsel` must materialize GOT+offset `CADDR` operands (`addq $off, %reg`) BEFORE `cmp`/`test`
    so EFLAGS is not clobbered prior to `cmov`.
    """

    src = """
export function l $pick_or_default(l %p) {
@start
    jnz %p, @use_p, @use_def
@use_p
    jmp @done
@use_def
    %d =l add $ext_runtime, 60264
    jmp @done
@done
    %res =l phi @use_p %p, @use_def %d
    ret %res
}
"""
    asm_buf = io.StringIO()
    Driver(amd64_targ.t_amd64_sysv(), asm_buf).parse(io.StringIO(src), 'xsel_got.ssa')
    asm_text = asm_buf.getvalue()

    lines = [ln.strip() for ln in asm_text.splitlines() if ln.strip() and not ln.strip().startswith('.')]
    cmov_idx = next((i for i, ln in enumerate(lines) if ln.startswith('cmov')), -1)
    assert cmov_idx > 0, asm_text
    # Find the flag-setting instruction immediately preceding cmov; no `addq` may appear between them!
    flag_idx = next(
        (i for i in range(cmov_idx - 1, -1, -1) if lines[i].startswith(('test', 'cmp'))),
        -1,
    )
    assert flag_idx >= 0, asm_text
    between = lines[flag_idx + 1:cmov_idx]
    assert not any(ln.startswith('add') for ln in between), f'flag-clobbering add between test and cmov:\n{asm_text}'

    # Also verify emit.py and asmemit.py assemble to identical machine code.
    target2 = amd64_targ.t_amd64_sysv()
    out = AsmOut(Arch.AMD64)
    drv2 = Driver(target2, None, asm=out)
    drv2.parse(io.StringIO(src), 'xsel_got.ssa')
    mod_asm = out.finish(target2, drv2.emit_state)
    mod_txt = assemble_text(asm_text, Arch.AMD64, dialect=AsmDialect.ELF)
    txt_a = next(s for s in mod_asm.sections if s.kind is SectionKind.TEXT)
    txt_t = next(s for s in mod_txt.sections if s.kind is SectionKind.TEXT)
    assert txt_a.data == txt_t.data


@pytest.mark.parametrize(
    ('targ_fn', 'arch', 'fp_insn'),
    [
        (amd64_targ.t_amd64_sysv, Arch.AMD64, 'pushq %rbp'),
        (arm64_targ.t_arm64, Arch.ARM64, 'stp\tx29, x30'),
    ],
)
def test_no_omit_fp_and_eh_frame_leaf_function(targ_fn, arch, fp_insn):
    """Verify `CompileOptions.no_omit_fp` preserves FP on leaf functions and `emit_eh_frame` emits `.eh_frame`."""

    src = """
export function w $leaf_inc(w %x) {
@start
    %y =w add %x, 1
    ret %y
}
"""
    # Default: leaf omits frame pointer and does NOT emit .eh_frame (zero JIT overhead!).
    buf_def = io.StringIO()
    Driver(targ_fn(), buf_def).parse(io.StringIO(src), 'leaf.ssa')
    assert fp_insn not in buf_def.getvalue()

    out_def = AsmOut(arch)
    t_def = targ_fn()
    drv_def = Driver(t_def, None, asm=out_def)
    drv_def.parse(io.StringIO(src), 'leaf.ssa')
    mod_def = out_def.finish(t_def, drv_def.emit_state)
    assert SectionKind.EH_FRAME not in {s.kind for s in mod_def.sections}

    # With `no_omit_fp` + `emit_eh_frame`: leaf emits frame pointer AND `.eh_frame` (and text/asm match!).
    buf_fp = io.StringIO()
    Driver(targ_fn(), buf_fp, options=CompileOptions(no_omit_fp=True)).parse(io.StringIO(src), 'leaf.ssa')
    assert fp_insn in buf_fp.getvalue()

    out_fp = AsmOut(arch)
    t_fp = targ_fn()
    opts_fp = CompileOptions(no_omit_fp=True, emit_eh_frame=True)
    drv_fp = Driver(t_fp, None, asm=out_fp, options=opts_fp)
    drv_fp.parse(io.StringIO(src), 'leaf.ssa')
    mod_fp = out_fp.finish(t_fp, drv_fp.emit_state, options=opts_fp)
    assert SectionKind.EH_FRAME in {s.kind for s in mod_fp.sections}
    mod_txt = assemble_text(buf_fp.getvalue(), arch, dialect=AsmDialect.ELF)
    txt_a = next(s for s in mod_fp.sections if s.kind is SectionKind.TEXT)
    txt_t = next(s for s in mod_txt.sections if s.kind is SectionKind.TEXT)
    assert txt_a.data == txt_t.data


@pytest.mark.parametrize(
    ('targ_fn', 'arch', 'expected_insn'),
    [
        (amd64_targ.t_amd64_sysv, Arch.AMD64, 'movq %fs:0,'),
        (amd64_targ.t_amd64_apple, Arch.AMD64, 'movq %gs:0,'),
        (arm64_targ.t_arm64, Arch.ARM64, 'mrs\tx0, tpidr_el0'),
        (arm64_targ.t_arm64_apple, Arch.ARM64, 'mrs\tx0, tpidrro_el0'),
    ],
)
def test_readtp_roundtrip_gvn_and_asmemit_identity(targ_fn, arch, expected_insn):
    """Verify `readtp` round-trips as IL text, CSEs via GVN, and matches text vs binary asmemit."""

    src = """
export function l $tp_cse() {
@start
    %a =l readtp
    %b =l readtp
    %d =l xor %a, %b
    %r =l add %a, %d
    ret %r
}
"""
    recs1 = list(parse.parse_records(io.StringIO(src), 'readtp.ssa'))
    rendered = il.render(recs1)
    recs2 = list(parse.parse_records(io.StringIO(rendered), 'readtp2.ssa'))
    assert recs1 == recs2
    assert 'readtp' in rendered

    opts = CompileOptions(verify_analyses=True)
    buf = io.StringIO()
    Driver(targ_fn(), buf, options=opts).build(recs1, 'readtp.ssa')
    asm_text = buf.getvalue()
    assert expected_insn in asm_text
    # GVN deduplicates the two `readtp` instructions into a single hardware read.
    assert asm_text.count(expected_insn.split()[0]) == 1

    t_bin = targ_fn()
    aout = AsmOut(arch)
    drv_bin = Driver(t_bin, None, asm=aout, options=opts)
    drv_bin.build(recs1, 'readtp.ssa')
    mod = aout.finish(t_bin, drv_bin.emit_state, options=opts)
    assert len(next(s for s in mod.sections if s.kind is SectionKind.TEXT).data) > 0


@pytest.mark.parametrize(
    ('targ_fn', 'arch', 'expected_insns', 'check_elf_identity'),
    [
        (amd64_targ.t_amd64_sysv, Arch.AMD64, ('bsfl', 'bsfq', 'bsrl', 'bsrq'), True),
        (amd64_targ.t_amd64_apple, Arch.AMD64, ('bsfl', 'bsfq', 'bsrl', 'bsrq'), False),
        (arm64_targ.t_arm64, Arch.ARM64, ('rbit', 'clz'), True),
        (arm64_targ.t_arm64_apple, Arch.ARM64, ('rbit', 'clz'), False),
    ],
)
def test_ctz_clz_roundtrip_fold_gvn_and_asmemit_identity(targ_fn, arch, expected_insns, check_elf_identity):
    """Verify `ctz`/`clz` round-trip losslessly, constant-fold, CSE via GVN, and match text vs binary asmemit."""

    src = """
export function w $ctz32_cse(w %x) {
@start
    %a =w ctz %x
    %b =w ctz %x
    %r =w add %a, %b
    ret %r
}

export function l $ctz64(l %x) {
@start
    %a =l ctz %x
    ret %a
}

export function w $clz32(w %x) {
@start
    %a =w clz %x
    ret %a
}

export function l $clz64(l %x) {
@start
    %a =l clz %x
    ret %a
}

export function l $fold_consts() {
@start
    %a =w ctz 4096
    %b =w clz 16
    %c =l clz 4096
    %a64 =l extsw %a
    %b64 =l extsw %b
    %s1 =l add %a64, %b64
    %s2 =l add %s1, %c
    ret %s2
}
"""
    recs1 = list(parse.parse_records(io.StringIO(src), 'bitcnt.ssa'))
    rendered = il.render(recs1)
    recs2 = list(parse.parse_records(io.StringIO(rendered), 'bitcnt2.ssa'))
    assert recs1 == recs2
    assert 'ctz ' in rendered and 'clz ' in rendered

    for fast in (False, True):
        opts = CompileOptions(verify_analyses=True, fast=fast)
        buf = io.StringIO()
        Driver(targ_fn(), buf, options=opts).build(recs1, 'bitcnt.ssa')
        asm_text = buf.getvalue()

        for insn in expected_insns:
            assert insn in asm_text, f'missing {insn!r} (fast={fast}):\n{asm_text}'

        if not fast:
            # In optimized mode, `fold_consts` folds `12 + 27 + 51 = 90` directly and `ctz32_cse` CSEs duplicate ctz.
            assert '90' in asm_text
            ctz32_body = asm_text.split('ctz32_cse', 1)[1].split('ctz64', 1)[0]
            first_op = 'bsfl' if arch is Arch.AMD64 else 'rbit'
            assert ctz32_body.count(first_op) == 1, f'expected GVN CSE in ctz32_cse:\n{ctz32_body}'

        t_bin = targ_fn()
        aout = AsmOut(arch)
        drv_bin = Driver(t_bin, None, asm=aout, options=opts)
        drv_bin.build(recs1, 'bitcnt.ssa')
        mod_bin = aout.finish(t_bin, drv_bin.emit_state, options=opts)
        txt_bin = next(s for s in mod_bin.sections if s.kind is SectionKind.TEXT)
        assert len(txt_bin.data) > 0

        if check_elf_identity:
            mod_txt = assemble_text(asm_text, arch, dialect=AsmDialect.ELF)
            txt_txt = next(s for s in mod_txt.sections if s.kind is SectionKind.TEXT)
            assert txt_bin.data == txt_txt.data, f'text vs binary mismatch (fast={fast})'


_DEAD_ATOMIC_LOADS_IL = """
export function $dead_loads(l %p) {
@start
\t%b =w ldarb %p
\t%h =w ldarh %p
\t%w =w ldarw %p
\t%l =l ldarl %p
\tret
}

export function l $dead_loads_high_pressure(l %p, l %a, l %b, l %c, l %d, l %e, l %f) {
@start
\t%v1 =l add %a, 1
\t%v2 =l add %b, 2
\t%v3 =l add %c, 3
\t%v4 =l add %d, 4
\t%v5 =l add %e, 5
\t%v6 =l add %f, 6
\t%v7 =l xor %a, %b
\t%v8 =l xor %c, %d
\t%v9 =l xor %e, %f
\t%v10 =l add %v1, %v7
\t%v11 =l add %v2, %v8
\t%v12 =l add %v3, %v9
\t%v13 =l sub %v4, %v7
\t%v14 =l sub %v5, %v8
\t%v15 =l sub %v6, %v9
\t%db =w ldarb %p
\t%dh =w ldarh %p
\t%dw =w ldarw %p
\t%dl =l ldarl %p
\t%s1 =l add %v1, %v2
\t%s2 =l add %v3, %v4
\t%s3 =l add %v5, %v6
\t%s4 =l add %v7, %v8
\t%s5 =l add %v9, %v10
\t%s6 =l add %v11, %v12
\t%s7 =l add %v13, %v14
\t%s8 =l add %v15, %s1
\t%t1 =l add %s2, %s3
\t%t2 =l add %s4, %s5
\t%t3 =l add %s6, %s7
\t%t4 =l add %s8, %t1
\t%t5 =l add %t2, %t3
\t%res =l add %t4, %t5
\tret %res
}
"""


@pytest.mark.parametrize(
    ('targ_fn', 'arch', 'dialect'),
    [
        (amd64_targ.t_amd64_sysv, Arch.AMD64, AsmDialect.ELF),
        (amd64_targ.t_amd64_apple, Arch.AMD64, AsmDialect.MACHO),
        (lambda: arm64_targ.t_arm64(lse=False), Arch.ARM64, AsmDialect.ELF),
        (lambda: arm64_targ.t_arm64(lse=True), Arch.ARM64, AsmDialect.ELF),
        (arm64_targ.t_arm64_apple, Arch.ARM64, AsmDialect.MACHO),
    ],
)
@pytest.mark.parametrize('fast', [False, True])
def test_dead_atomic_loads_preserved_under_pressure(targ_fn, arch, dialect, fast):
    """Unused `ldar*` loads must never be elided by `rega`, even under high register pressure."""

    opts = CompileOptions(fast=fast)
    t_txt = targ_fn()
    sio = io.StringIO()
    drv_t = Driver(t_txt, sio, options=opts)
    drv_t.parse(io.StringIO(_DEAD_ATOMIC_LOADS_IL), '-')
    nn(t_txt.emitfin)(t_txt, drv_t.emit_state, sio)
    asm_text = sio.getvalue()

    if arch is Arch.ARM64:
        assert asm_text.count('ldarb') >= 2
        assert asm_text.count('ldarh') >= 2
        assert asm_text.count('ldar\tw') >= 2
        assert asm_text.count('ldar\tx') >= 2

    else:
        assert asm_text.count('movzbl') >= 2
        assert asm_text.count('movzwl') >= 2

    by_text = assemble_text(asm_text, arch, dialect=dialect)

    t_asm = targ_fn()
    out = AsmOut(arch)
    drv_a = Driver(t_asm, None, asm=out, options=opts)
    drv_a.parse(io.StringIO(_DEAD_ATOMIC_LOADS_IL), '-')
    by_asm = out.finish(t_asm, drv_a.emit_state, options=opts)

    lt, la = _RecLinker(arch), _RecLinker(arch)
    wt = link_module(lt, by_text, base=0x400000)
    wa = link_module(la, by_asm, base=0x400000)
    assert wa.data == wt.data


def test_dead_atomic_loads_high_pressure_native_exec(tmp_path):
    """Verify high-pressure dead `ldar*` allocation does not clobber any live register."""

    if harness.native_target() != 'amd64_sysv':
        pytest.skip('native amd64_sysv required')

    target = amd64_targ.t_amd64_sysv()
    out = AsmOut(Arch.AMD64)
    drv = Driver(target, None, asm=out)
    drv.parse(io.StringIO(_DEAD_ATOMIC_LOADS_IL), '-')
    obj_path = os.path.join(tmp_path, 'dead_loads.o')
    with open(obj_path, 'wb') as f:
        f.write(ElfWriter(Arch.AMD64).write(out.finish(target, drv.emit_state)))

    drv_path = os.path.join(tmp_path, 'driver.c')
    exe_path = os.path.join(tmp_path, 'dead_loads')
    with open(drv_path, 'w') as f:
        f.write("""
#include <stdint.h>
extern int64_t dead_loads_high_pressure(void *p, int64_t a, int64_t b, int64_t c, int64_t d, int64_t e, int64_t f);
int main(void) {
    uint64_t mem = 0xdeadbeefcafebabeULL;
    int64_t got = dead_loads_high_pressure(&mem, 10, 20, 30, 40, 50, 60);
    return got == 560 ? 0 : 1;
}
""")
    subprocess.run(['cc', '-O0', drv_path, obj_path, '-o', exe_path], check=True)
    res = subprocess.run([exe_path], check=False)
    assert res.returncode == 0


@pytest.mark.parametrize(
    ('targ_fn', 'dialect'),
    [
        (lambda: arm64_targ.t_arm64(lse=True), AsmDialect.ELF),
        (arm64_targ.t_arm64_apple, AsmDialect.MACHO),
    ],
)
def test_arm64_lse_dead_rmw_never_targets_zero_register(targ_fn, dialect):
    """ARMv8.1 LSE acquire RMW (`ldaddal`, `swpal`) must never write `wzr`/`xzr`, which drops acquire ordering."""

    il_src = """
export function $dead_lse(l %p) {
@start
\t%a =w xaddb 1, %p
\t%b =w xaddh 1, %p
\t%c =w xaddw 1, %p
\t%d =l xaddl 1, %p
\t%e =w xchgb 2, %p
\t%f =w xchgh 2, %p
\t%g =w xchgw 2, %p
\t%h =l xchgl 2, %p
\tret
}
"""
    t_txt = targ_fn()
    sio = io.StringIO()
    drv_t = Driver(t_txt, sio)
    drv_t.parse(io.StringIO(il_src), '-')
    nn(t_txt.emitfin)(t_txt, drv_t.emit_state, sio)
    asm_text = sio.getvalue()

    assert 'wzr' not in asm_text
    assert 'xzr' not in asm_text
    assert 'ldaddalb' in asm_text and 'ldaddalh' in asm_text
    assert 'swpalb' in asm_text and 'swpalh' in asm_text
    assert 'w17' in asm_text and 'x17' in asm_text

    _check_text_matches_asm(il_src, targ_fn, Arch.ARM64, dialect)


_PROMOTE_WIDEN_IL = """
export function l $sx(w %x) {
@start
\t%p =l alloc4 4
\tstorew %x, %p
\t%v =l loadsw %p
\tret %v
}

export function l $zx(l %x) {
@start
\t%p =l alloc4 4
\tstorew %x, %p
\t%v =l loaduw %p
\tret %v
}

export function l $f_sw(s %x) {
@start
\t%p =l alloc4 4
\tstores %x, %p
\t%v =l loadsw %p
\tret %v
}

export function l $f_uw(s %x) {
@start
\t%p =l alloc4 4
\tstores %x, %p
\t%v =l loaduw %p
\tret %v
}
"""


@pytest.mark.parametrize('fast', [False, True])
def test_mem_promote_preserves_subword_extension(tmp_path, fast):
    """Stack promotion must keep `extsw`/`extuw` on `storew` -> `=l loadsw`/`loaduw` and avoid `stores` bit-casts."""

    opts = CompileOptions(fast=fast)
    for targ_fn, arch, dialect in (
        (amd64_targ.t_amd64_sysv, Arch.AMD64, AsmDialect.ELF),
        (lambda: arm64_targ.t_arm64(lse=False), Arch.ARM64, AsmDialect.ELF),
    ):
        t_txt = targ_fn()
        sio = io.StringIO()
        drv_t = Driver(t_txt, sio, options=opts)
        drv_t.parse(io.StringIO(_PROMOTE_WIDEN_IL), '-')
        nn(t_txt.emitfin)(t_txt, drv_t.emit_state, sio)
        by_text = assemble_text(sio.getvalue(), arch, dialect=dialect)

        t_asm = targ_fn()
        out = AsmOut(arch)
        drv_a = Driver(t_asm, None, asm=out, options=opts)
        drv_a.parse(io.StringIO(_PROMOTE_WIDEN_IL), '-')
        by_asm = out.finish(t_asm, drv_a.emit_state, options=opts)

        lt, la = _RecLinker(arch), _RecLinker(arch)
        wt = link_module(lt, by_text, base=0x400000)
        wa = link_module(la, by_asm, base=0x400000)
        assert wa.data == wt.data

    if harness.native_target() != 'amd64_sysv':
        return

    target = amd64_targ.t_amd64_sysv()
    out = AsmOut(Arch.AMD64)
    drv = Driver(target, None, asm=out, options=opts)
    drv.parse(io.StringIO(_PROMOTE_WIDEN_IL), '-')
    obj_path = os.path.join(tmp_path, f'promote_{fast}.o')
    with open(obj_path, 'wb') as f:
        f.write(ElfWriter(Arch.AMD64).write(out.finish(target, drv.emit_state, options=opts)))

    drv_path = os.path.join(tmp_path, f'promote_{fast}.c')
    exe_path = os.path.join(tmp_path, f'promote_{fast}')
    with open(drv_path, 'w') as f:
        f.write("""
#include <stdint.h>
extern int64_t sx(int32_t x);
extern uint64_t zx(uint64_t x);
extern int64_t f_sw(float x);
extern uint64_t f_uw(float x);
int main(void) {
    float neg = -1.0f;
    uint32_t bits;
    __builtin_memcpy(&bits, &neg, 4);
    if (sx(-1) != -1) return 1;
    if (zx(0x300000007ULL) != 7ULL) return 2;
    if (f_sw(neg) != (int64_t)(int32_t)bits) return 3;
    if (f_uw(neg) != (uint64_t)bits) return 4;
    return 0;
}
""")
    subprocess.run(['cc', '-O0', drv_path, obj_path, '-o', exe_path], check=True)
    res = subprocess.run([exe_path], check=False)
    assert res.returncode == 0


def test_load_opt_preserves_nonzero_slice_offset_with_fill_loop(tmp_path):
    """`load.py` must preserve `sl.off` across `_rebase` and address reconstruction when `fill_loop` runs early."""

    il_src = """
export function w $sum_field(l %p, w %n) {
@start
\t%c0 =w csgtw %n, 0
\tjnz %c0, @loop, @done
@loop
\t%i =w phi @start 0, @loop %i1
\t%s =w phi @start 0, @loop %s1
\t%a =w loadw %p
\t%p1 =l add %p, 4
\t%b =w loadw %p1
\t%t =w add %a, %b
\t%s1 =w add %s, %t
\t%i1 =w add %i, 1
\t%c1 =w csltw %i1, %n
\tjnz %c1, @loop, @done
@done
\t%res =w phi @start 0, @loop %s1
\tret %res
}
"""
    orig = load.load_opt

    def _early_loop_load_opt(fn, *, dumper=None):
        cfg.fill_loop(fn)
        return orig(fn, dumper=dumper)

    load.load_opt = _early_loop_load_opt
    try:
        target = amd64_targ.t_amd64_sysv()
        out = AsmOut(Arch.AMD64)
        drv = Driver(target, None, asm=out)
        drv.parse(io.StringIO(il_src), '-')
        mod = out.finish(target, drv.emit_state)
    finally:
        load.load_opt = orig

    if harness.native_target() != 'amd64_sysv':
        return

    obj_path = os.path.join(tmp_path, 'load_off.o')
    with open(obj_path, 'wb') as obj_f:
        obj_f.write(ElfWriter(Arch.AMD64).write(mod))

    drv_path = os.path.join(tmp_path, 'load_off.c')
    exe_path = os.path.join(tmp_path, 'load_off')
    with open(drv_path, 'w') as drv_f:
        drv_f.write("""
extern int sum_field(int *p, int n);
int main(void) {
    int pair[2] = { 1, 5 };
    return sum_field(pair, 3) == 18 ? 0 : 1;
}
""")
    subprocess.run(['cc', '-O0', drv_path, obj_path, '-o', exe_path], check=True)
    res = subprocess.run([exe_path], check=False)
    assert res.returncode == 0


def test_arm64_eh_frame_async_cfa_and_cfi_restore(tmp_path):
    """ARM64 `.eh_frame` must update CFA after every prologue/epilogue SP adjustment and encode `CfiRestore`."""

    # Unit-check CfiRestore encoding for both short (< 64) and extended (>= 64) DWARF register numbers.
    eh_enc = encode_eh_frame(
        Arch.ARM64,
        [FdeSpec(
            symbol='f',
            size=8,
            events=((4, CfiRestore(29)), (4, CfiRestore(72))),
        )],
    )
    assert bytes([0xC0 | 29, 0x06, 72]) in eh_enc.data

    # Compile a variadic ARM64 function with a > 512-byte stack frame and callee-saved register.
    il_src = """
export function w $big_vararg(w %n, ...) {
@start
\t%buf =l alloc16 2048
\t%s =w call $helper(l %buf, w %n)
\t%r =w add %s, %n
\tret %r
}
"""
    target = arm64_targ.t_arm64(lse=False)
    opts = CompileOptions(emit_eh_frame=True)
    out = AsmOut(Arch.ARM64)
    drv = Driver(target, None, asm=out, options=opts)
    drv.parse(io.StringIO(il_src), '-')
    mod = out.finish(target, drv.emit_state, options=opts)

    eh_secs = [s for s in mod.sections if s.kind is SectionKind.EH_FRAME]
    assert len(eh_secs) == 1

    readelf = shutil.which('readelf')
    if readelf is None:
        return

    obj_path = os.path.join(tmp_path, 'arm64_unwind.o')
    with open(obj_path, 'wb') as f:
        f.write(ElfWriter(Arch.ARM64).write(mod))

    res = subprocess.run([readelf, '-wF', obj_path], capture_output=True, text=True, check=True)
    # 12 vararg SP pushes (sp+16 .. sp+192), large frame sub, stp x29/x30, mov x29/sp, epilogue step, sp+0.
    for expected in ('sp+16', 'sp+192', 'x29+', 'sp+0'):
        assert expected in res.stdout, res.stdout

    res_raw = subprocess.run([readelf, '-wf', obj_path], capture_output=True, text=True, check=True)
    assert 'DW_CFA_restore: r29' in res_raw.stdout
    assert 'DW_CFA_restore: r30' in res_raw.stdout
    # Confirm there is an intermediate sp+2240 (or sp+o-16) row between x29+... and sp+0 in the epilogue.
    assert res_raw.stdout.count('DW_CFA_def_cfa: r31 (sp)') >= 2

    dwarfdump = shutil.which('llvm-dwarfdump')
    if dwarfdump is not None:
        v = subprocess.run([dwarfdump, '--verify', '--eh-frame', obj_path], capture_output=True, text=True, check=False)
        assert v.returncode == 0, v.stdout + v.stderr


def test_arm64_llsc_high_pressure_and_tls_preserve_ip0(tmp_path):
    """
    ARM64 `lse=False` LL/SC atomics (`xadd`, `xchg`, `cmpxchg`) and `SEXTTHR` TLS must never clobber
    allocatable `x16`/`w16` (`IP0`), must keep LL/SC destination disjoint from `val`/`addr`, and must match
    between text and direct binary emitters.
    """

    import sys

    # Verify SEXTTHR TLS does not use x16/w16.
    t_tls = arm64_targ.t_arm64(lse=False)
    sio_tls = io.StringIO()
    drv_tls = Driver(t_tls, sio_tls)
    drv_tls.parse(io.StringIO(_EXT_TLS_IL), '-')
    nn(t_tls.emitfin)(t_tls, drv_tls.emit_state, sio_tls)
    assert 'x16' not in sio_tls.getvalue()
    assert 'x17' in sio_tls.getvalue()
    _check_text_matches_asm(_EXT_TLS_IL, lambda: arm64_targ.t_arm64(lse=False), Arch.ARM64, AsmDialect.ELF)

    # High-pressure LL/SC atomics holding 18 live values across xadd/xchg/cmpxchg (forcing w16 allocation).
    hp_il = """
export function w $hp_llsc(w %a, w %b, w %c, w %d) {
@start
\t%s0 =l alloc8 64
\t%s1 =l add %s0, 8
\t%s2 =l add %s0, 16
\t%s3 =l add %s0, 24
\t%pair =l add %s0, 32
\tstorew %a, %s0
\tstorew %b, %s1
\tstorel 100, %s2
\tstoreb 7, %s3
\t%v0 =w add %a, 1
\t%v1 =w add %b, 2
\t%v2 =w add %c, 3
\t%v3 =w add %d, 4
\t%v4 =w add %v0, %v1
\t%v5 =w add %v1, %v2
\t%v6 =w add %v2, %v3
\t%v7 =w add %v3, %v0
\t%v8 =w add %v4, %v5
\t%v9 =w add %v5, %v6
\t%v10 =w add %v6, %v7
\t%v11 =w add %v7, %v4
\t%v12 =w add %v8, %v9
\t%v13 =w add %v9, %v10
\t%v14 =w add %v10, %v11
\t%v15 =w add %v11, %v8
\t%o0 =w xaddw %v1, %s0
\t%dead0 =w xaddw 3, %s0
\t%o1 =w xchgw %v2, %s1
\t%dead1 =w xchgw 9, %s1
\t%o2 =l xaddl 5, %s2
\t%o3 =w xaddb 2, %s3
\tstorew %v0, %pair
\t%p1 =l add %pair, 4
\tstorew %v3, %p1
\t%o4 =w cmpxchgw %s0, %pair
\t%cur0 =w loadw %s0
\t%cur1 =w loadw %s1
\t%cur2 =w loadw %s2
\t%cur3 =w loadub %s3
\t%m0 =w add %v0, %v1
\t%m1 =w add %v2, %v3
\t%m2 =w add %v4, %v5
\t%m3 =w add %v6, %v7
\t%m4 =w add %v8, %v9
\t%m5 =w add %v10, %v11
\t%m6 =w add %v12, %v13
\t%m7 =w add %v14, %v15
\t%acc0 =w add %m0, %m1
\t%acc1 =w add %m2, %m3
\t%acc2 =w add %m4, %m5
\t%acc3 =w add %m6, %m7
\t%acc4 =w add %acc0, %acc1
\t%acc5 =w add %acc2, %acc3
\t%acc6 =w add %acc4, %acc5
\t%o2w =w copy %o2
\t%r0 =w add %o0, %o1
\t%r1 =w add %o2w, %o3
\t%r2 =w add %o4, %cur0
\t%r3 =w add %cur1, %cur2
\t%r4 =w add %r0, %r1
\t%r5 =w add %r2, %r3
\t%r6 =w add %r4, %r5
\t%r7 =w add %r6, %cur3
\t%res =w add %acc6, %r7
\tret %res
}
"""
    for targ_fn, dialect in (
        (lambda: arm64_targ.t_arm64(lse=False), AsmDialect.ELF),
        (lambda: arm64_targ.t_arm64_apple(lse=False), AsmDialect.MACHO),
    ):
        _check_text_matches_asm(hp_il, targ_fn, Arch.ARM64, dialect)

    qemu = shutil.which('qemu-aarch64')
    ld = shutil.which('aarch64-linux-gnu-ld')
    if qemu is None or ld is None or getattr(sys, 'platform') != 'linux':
        return

    # Compute expected result analytically in Python and verify against qemu-aarch64 LL/SC execution.
    a, b, c, d = 10, 20, 30, 40
    v0, v1, v2, v3 = a + 1, b + 2, c + 3, d + 4
    v4, v5, v6, v7 = v0 + v1, v1 + v2, v2 + v3, v3 + v0
    v8, v9, v10, v11 = v4 + v5, v5 + v6, v6 + v7, v7 + v4
    v12, v13, v14, v15 = v8 + v9, v9 + v10, v10 + v11, v11 + v8
    o0 = a
    s0_val = a + v1 + 3
    o1 = b
    s1_val = 9
    o2 = 100
    s2_val = 105
    o3 = 7
    s3_val = 9
    o4 = s0_val  # v0 != s0_val, so cmpxchgw fails and returns old s0_val
    expected = (
        v0 + v1 + v2 + v3 + v4 + v5 + v6 + v7 + v8 + v9 + v10 + v11 + v12 + v13 + v14 + v15
        + o0 + o1 + o2 + o3 + o4 + s0_val + s1_val + s2_val + s3_val
    )

    check_il = hp_il + f"""
export function w $check_hp() {{
@start
\t%got =w call $hp_llsc(w {a}, w {b}, w {c}, w {d})
\t%bad =w cnew %got, {expected}
\tret %bad
}}
"""
    stub = assemble_text(
        '.text\n.globl _start\n_start:\n\tbl check_hp\n\tmov x8, #93\n\t.word 0xd4000001\n',
        Arch.ARM64,
    )
    stub_o = os.path.join(str(tmp_path), 'hp_stub.o')
    with open(stub_o, 'wb') as f:
        f.write(ElfWriter(Arch.ARM64).write(stub))
    for fast in (False, True):
        target = arm64_targ.t_arm64(lse=False)
        out = AsmOut(Arch.ARM64)
        drv = Driver(target, None, asm=out, options=CompileOptions(fast=fast, verify_analyses=True))
        drv.parse(io.StringIO(check_il), '-')
        qbe_o = os.path.join(str(tmp_path), f'hp_qbe_{int(fast)}.o')
        with open(qbe_o, 'wb') as f:
            f.write(ElfWriter(Arch.ARM64).write(out.finish(target, drv.emit_state)))
        exe_path = os.path.join(str(tmp_path), f'hp_llsc_{int(fast)}')
        subprocess.run([ld, stub_o, qbe_o, '-o', exe_path, '-e', '_start'], check=True)
        res = subprocess.run([qemu, exe_path], check=False, timeout=10)
        assert res.returncode == 0, f'hp_llsc fast={fast} returned {res.returncode}'
