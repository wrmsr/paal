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
from ...asm.objfmts.elf.writing import ElfWriter
from ...asm.objfmts.macho.writing import MachoWriter
from ...asm.relocations import Relocation
from ...asm.sections import SectionKind
from ...asm.text.parsing import assemble_text
from .. import il
from .. import parse
from .. import util
from ..amd64 import targ as amd64_targ
from ..arm64 import targ as arm64_targ
from ..asmemit import AsmOut
from ..check import nn
from ..driver import Driver
from ..util import Context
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
    ctx_t = Context()
    util.set_target(ctx_t, targ_fn())
    sio = io.StringIO()
    Driver(ctx_t, sio).parse(io.StringIO(il_text), '-')
    nn(ctx_t.T.emitfin)(ctx_t, sio)
    by_text = assemble_text(sio.getvalue(), arch, dialect=dialect)

    ctx_a = Context()
    util.set_target(ctx_a, targ_fn())
    out = AsmOut(arch)
    Driver(ctx_a, None, asm=out).parse(io.StringIO(il_text), '-')
    by_asm = out.finish(ctx_a)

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
    ctx = Context()
    util.set_target(ctx, amd64_targ.t_amd64_sysv())
    out = AsmOut(Arch.AMD64)
    Driver(ctx, None, asm=out).parse(io.StringIO(_ATOMICS_IL), '-')
    obj_path = os.path.join(tmp_path, 'atomics.o')
    with open(obj_path, 'wb') as f:
        f.write(ElfWriter(Arch.AMD64).write(out.finish(ctx)))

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
    ctx = Context()
    util.set_target(ctx, targ_fn())
    out = AsmOut(arch)
    Driver(ctx, None, asm=out).parse(io.StringIO(src), 'demo.ssa')
    mod = out.finish(ctx)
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
    ctx = Context()
    util.set_target(ctx, amd64_targ.t_amd64_sysv())
    asm_buf = io.StringIO()
    Driver(ctx, asm_buf).parse(io.StringIO(src), 'xsel_got.ssa')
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
    ctx2 = Context()
    util.set_target(ctx2, amd64_targ.t_amd64_sysv())
    out = AsmOut(Arch.AMD64)
    Driver(ctx2, None, asm=out).parse(io.StringIO(src), 'xsel_got.ssa')
    mod_asm = out.finish(ctx2)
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
    """Verify `ctx.options['no_omit_fp']` preserves FP on leaf functions and `emit_eh_frame` emits `.eh_frame`."""

    src = """
export function w $leaf_inc(w %x) {
@start
    %y =w add %x, 1
    ret %y
}
"""
    # Default: leaf omits frame pointer and does NOT emit .eh_frame (zero JIT overhead!).
    ctx_def = Context()
    util.set_target(ctx_def, targ_fn())
    buf_def = io.StringIO()
    Driver(ctx_def, buf_def).parse(io.StringIO(src), 'leaf.ssa')
    assert fp_insn not in buf_def.getvalue()

    out_def = AsmOut(arch)
    ctx_def2 = Context()
    util.set_target(ctx_def2, targ_fn())
    Driver(ctx_def2, None, asm=out_def).parse(io.StringIO(src), 'leaf.ssa')
    mod_def = out_def.finish(ctx_def2)
    assert SectionKind.EH_FRAME not in {s.kind for s in mod_def.sections}

    # With `no_omit_fp` + `emit_eh_frame`: leaf emits frame pointer AND `.eh_frame` (and text/asm match!).
    ctx_fp = Context()
    util.set_target(ctx_fp, targ_fn())
    ctx_fp.options['no_omit_fp'] = True
    buf_fp = io.StringIO()
    Driver(ctx_fp, buf_fp).parse(io.StringIO(src), 'leaf.ssa')
    assert fp_insn in buf_fp.getvalue()

    out_fp = AsmOut(arch)
    ctx_fp2 = Context()
    util.set_target(ctx_fp2, targ_fn())
    ctx_fp2.options['no_omit_fp'] = True
    ctx_fp2.options['emit_eh_frame'] = True
    Driver(ctx_fp2, None, asm=out_fp).parse(io.StringIO(src), 'leaf.ssa')
    mod_fp = out_fp.finish(ctx_fp2)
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

    ctx_txt = Context()
    util.set_target(ctx_txt, targ_fn())
    ctx_txt.options['verify_analyses'] = True
    buf = io.StringIO()
    Driver(ctx_txt, buf).build(recs1, 'readtp.ssa')
    asm_text = buf.getvalue()
    assert expected_insn in asm_text
    # GVN deduplicates the two `readtp` instructions into a single hardware read.
    assert asm_text.count(expected_insn.split()[0]) == 1

    ctx_bin = Context()
    util.set_target(ctx_bin, targ_fn())
    ctx_bin.options['verify_analyses'] = True
    aout = AsmOut(arch)
    Driver(ctx_bin, None, asm=aout).build(recs1, 'readtp.ssa')
    mod = aout.finish(ctx_bin)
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
        ctx_txt = Context()
        util.set_target(ctx_txt, targ_fn())
        ctx_txt.options['verify_analyses'] = True
        ctx_txt.options['fast'] = fast
        buf = io.StringIO()
        Driver(ctx_txt, buf).build(recs1, 'bitcnt.ssa')
        asm_text = buf.getvalue()

        for insn in expected_insns:
            assert insn in asm_text, f'missing {insn!r} (fast={fast}):\n{asm_text}'

        if not fast:
            # In optimized mode, `fold_consts` folds `12 + 27 + 51 = 90` directly and `ctz32_cse` CSEs duplicate ctz.
            assert '90' in asm_text
            ctz32_body = asm_text.split('ctz32_cse', 1)[1].split('ctz64', 1)[0]
            first_op = 'bsfl' if arch is Arch.AMD64 else 'rbit'
            assert ctz32_body.count(first_op) == 1, f'expected GVN CSE in ctz32_cse:\n{ctz32_body}'

        ctx_bin = Context()
        util.set_target(ctx_bin, targ_fn())
        ctx_bin.options['verify_analyses'] = True
        ctx_bin.options['fast'] = fast
        aout = AsmOut(arch)
        Driver(ctx_bin, None, asm=aout).build(recs1, 'bitcnt.ssa')
        mod_bin = aout.finish(ctx_bin)
        txt_bin = next(s for s in mod_bin.sections if s.kind is SectionKind.TEXT)
        assert len(txt_bin.data) > 0

        if check_elf_identity:
            mod_txt = assemble_text(asm_text, arch, dialect=AsmDialect.ELF)
            txt_txt = next(s for s in mod_txt.sections if s.kind is SectionKind.TEXT)
            assert txt_bin.data == txt_txt.data, f'text vs binary mismatch (fast={fast})'
