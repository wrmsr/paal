"""Tests for QBE backend optimizations and the amd64 64-bit flag-reuse bugfix."""
import io
import os.path
import platform
import shutil
import subprocess
import tempfile

import pytest

from ...asm.arches import Arch
from ...asm.dialects import AsmDialect
from ...asm.sections import SectionKind
from ...asm.text.parsing import assemble_text
from ..arch.amd64 import targ as amd64_targ
from ..arch.arm64 import targ as arm64_targ
from ..driver import Driver
from ..emit.asm import AsmOut
from ..ir.options import CompileOptions
from ..regalloc.rega.state import _Rega
from . import fuzz


##


def _compile_asm(il: str, arch: str, *, textonly: bool = True) -> str:
    target = amd64_targ.t_amd64_sysv() if arch == 'amd64' else arm64_targ.t_arm64()
    buf = io.StringIO()
    Driver(target, buf, options=CompileOptions(textonly=textonly)).parse(io.StringIO(il), '<test>')
    return buf.getvalue()


def _compile_both_and_check_parity(il: str, arch: str, *, textonly: bool = True) -> str:
    """Compile via both text emitter and direct AsmOut emitter and assert byte-identical .text."""

    asm_text = _compile_asm(il, arch, textonly=textonly)
    target = amd64_targ.t_amd64_sysv() if arch == 'amd64' else arm64_targ.t_arm64()
    opts = CompileOptions(textonly=textonly)
    asm_arch = Arch.AMD64 if arch == 'amd64' else Arch.ARM64
    out = AsmOut(asm_arch)
    drv = Driver(target, None, asm=out, options=opts)
    drv.parse(io.StringIO(il), '<test>')
    mod_direct = out.finish(target, drv.emit_state, options=opts)
    mod_text = assemble_text(asm_text, asm_arch, dialect=AsmDialect.ELF)
    b_direct = next(s.data for s in mod_direct.sections if s.kind == SectionKind.TEXT)
    b_text = next(s.data for s in mod_text.sections if s.kind == SectionKind.TEXT)
    assert b_direct == b_text, f'{arch} direct vs text mismatch:\n{asm_text}'
    return asm_text


def _run_native_amd64(il: str, c_driver: str, *, textonly: bool = False) -> str:
    if platform.machine() not in ('x86_64', 'AMD64'):
        pytest.skip('native amd64 execution requires x86_64 host')
    cc = shutil.which('cc') or shutil.which('gcc') or shutil.which('clang')
    if cc is None:
        pytest.skip('no native C compiler')
    asm = _compile_asm(il, 'amd64', textonly=textonly)
    with tempfile.TemporaryDirectory() as d:
        s_path = os.path.join(d, 't.s')
        c_path = os.path.join(d, 'main.c')
        bin_path = os.path.join(d, 't')
        with open(s_path, 'w') as f:
            f.write(asm)
        with open(c_path, 'w') as f:
            f.write(c_driver)
        subprocess.run([cc, s_path, c_path, '-o', bin_path], check=True)
        return subprocess.check_output([bin_path], text=True)


##


_NEG_FLOAT = """
export function w $negs(w %bits) {
@start
    %x =s cast %bits
    %y =s neg %x
    %r =w cast %y
    ret %r
}
export function l $negd(l %bits) {
@start
    %x =d cast %bits
    %y =d neg %x
    %r =l cast %y
    ret %r
}
"""


def test_amd64_negates_floats_without_relocations():
    asm = _compile_both_and_check_parity(_NEG_FLOAT, 'amd64')
    assert '.Lfp' not in asm
    assert 'pslld' in asm and 'psllq' in asm


def test_amd64_negation_only_flips_the_sign_bit():
    _run_native_amd64(_NEG_FLOAT, """
#include <stdint.h>
extern uint32_t negs(uint32_t);
extern uint64_t negd(uint64_t);
int main(void) {
    return negs(0) != 0x80000000u || negs(0xff800001u) != 0x7f800001u ||
           negd(1ull << 63) != 0 || negd(0x7ff0000000000001ull) != 0xfff0000000000001ull;
}
""", textonly=True)


def test_amd64_reassociated_immediates_fit_a_word():
    # The system assembler may silently truncate an oversized immediate. Exercise the direct emitter too.
    asm = _compile_both_and_check_parity("""
export function w $word(w %a) {
@start
    %x =w add %a, 4294967295
    %y =w add %x, 4095
    ret %y
}
""", 'amd64')
    assert '4094' in asm


_BRANCHES = """
export function l $dec(l %p, l %a, l %b, l %c, l %d) {
@start
    %t =w cultw %a, 2
    jnz %t, @done, @write
@write
    %v =w sub %a, 1
    storew %v, %p
    jmp @done
@done
    ret %a
}
export function l $subsigned(l %p, l %a, l %b, l %c, l %d) {
@start
    %t =w csltl %b, 5
    jnz %t, @done, @write
@write
    %v =l sub %b, 4
    storel %v, %p
    jmp @done
@done
    ret %b
}
export function l $choose(l %p, l %a, l %b, l %c, l %d) {
@start
    %x =w ceql %a, 0
    %y =w cnew %b, -1
    %z =w and %x, %y
    jnz %z, @ok, @retry
@ok
    storel %a, %p
    ret 11
@retry
    %t =w cnew %b, -1
    jnz %t, @other.cold, @finish
@other.cold
    storel %b, %p
    ret 21
@finish
    ret 31
}
export function l $bounded(l %p, l %a, l %b, l %c, l %d) {
@start
    %x =w ceql %a, %b
    %n =w sub %c, 2
    %y =w cultw %n, -3
    %z =w and %x, %y
    jnz %z, @ok, @retry
@ok
    storel %a, %p
    ret 11
@retry
    %t =w cnew %c, -1
    jnz %t, @other.cold, @finish
@other.cold
    storel %b, %p
    ret 21
@finish
    ret 31
}
export function l $either(l %p, l %a, l %b, l %c, l %d) {
@start
    %x =w csltl %a, %b
    %y =w cultw %c, 10
    %z =w or %y, %x
    jnz %z, @ok, @miss
@ok
    storel %a, %p
    ret 11
@miss
    storel %b, %p
    ret 21
}
export function l $thread(l %p, l %a, l %b, l %c, l %d) {
@start
    jnz %a, @compare, @join
@compare
    %val =l loadl %p
    %ok =w cultl %val, %b
    jmp @join
@join
    %both =w phi @start 0, @compare %ok
    jnz %both, @test, @done
@test
    %v =l loadl %p
    %end =w cnel %v, %c
    jmp @done
@done
    %all =w phi @join 0, @test %end
    jnz %all, @ok, @miss
@ok
    storel %b, %p
    ret 1
@miss
    ret %c
}
"""


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_branch_only_comparisons(arch):
    asm = _compile_both_and_check_parity(_BRANCHES, arch)
    # Choose, bounded, either and thread branch on the comparisons themselves. The two
    # decrements retain the subtraction result and branch on its signed or unsigned flags.
    if arch == 'amd64':
        assert '\tset' not in asm
        assert 'subl $1,' in asm and 'jbe ' in asm
        assert 'subq $4,' in asm and 'jle ' in asm
    else:
        assert '\tcset' not in asm
        assert 'subs\tw' in asm and 'bls\t' in asm
        assert 'subs\tx' in asm and 'ble\t' in asm


_INCREMENTS = """
export function l $inc(l %p, l %a, l %b, l %c, l %d) {
@start
    %full =w ceqw %a, -1
    jnz %full, @done, @next
@next
    %other =w cnel %b, %c
    jnz %other, @miss, @write
@write
    %v =w add %a, 1
    storew %v, %p
    jmp @done
@miss
    ret -1
@done
    ret %a
}
export function l $inc64(l %p, l %a, l %b, l %c, l %d) {
@start
    %room =w cnel %a, -5
    jnz %room, @write, @done
@write
    %v =l add %a, 5
    storel %v, %p
    jmp @done
@done
    ret %a
}
"""


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_guarded_increment_uses_zero_flag(arch):
    asm = _compile_both_and_check_parity(_INCREMENTS, arch)
    if arch == 'amd64':
        assert 'addl $1,' in asm and 'addq $5,' in asm
        assert 'cmpl' not in asm and asm.count('cmpq') == 1  # the second guard
    else:
        assert 'adds\tw' in asm and 'adds\tx' in asm
        assert 'cmn' not in asm and asm.count('cmp\t') == 1

    # A different threshold does not test whether the result is zero.
    other = _compile_both_and_check_parity(_INCREMENTS.replace('ceqw %a, -1', 'ceqw %a, -2'), arch)
    assert ('cmpl' if arch == 'amd64' else 'cmn\tw') in other


def _atomic_il(packed: int) -> str:
    return f"""
export function l $atomic{packed}(l %p, l %a, l %b, l %c, l %d) {{
@start
    storeb %a, %p
    %ok =w casb %p, {packed}
    jnz %ok, @ok, @miss
@ok
    %after =l loadub %p
    ret %after
@miss
    ret -1
}}
"""


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_branch_on_casb_flags(arch):
    asm = _compile_both_and_check_parity(_atomic_il(513), arch)
    if arch == 'amd64':
        assert 'lock cmpxchgb' in asm and '\tset' not in asm
    elif arm64_targ.t_arm64().lse:
        assert 'casalb' in asm and 'ldaxrb' not in asm and 'cset' not in asm
    else:
        assert 'ldaxrb' in asm and 'lsr #8' in asm and 'stlxrb' in asm
        assert 'cset' not in asm


def test_arm64_lse_casb_and_flag_fusion():
    """M2: ARMv8.1 LSE emits single-instruction `casalb` with NZCV flag-fusion, parity, and live qemu execution."""

    from ...asm.objfmts.elf.writing import ElfWriter

    il = _atomic_il(513)
    il_zero = _atomic_il(256)  # exp=0, des=1 (ob_mutex try-lock shape!)
    for src_il in (il, il_zero):
        # 1. Explicit lse=False emits LL/SC
        opts_txt = CompileOptions(textonly=True)
        buf_llsc = io.StringIO()
        Driver(arm64_targ.t_arm64(lse=False), buf_llsc, options=opts_txt).parse(io.StringIO(src_il), '-')
        asm_llsc = buf_llsc.getvalue()
        assert 'ldaxrb' in asm_llsc and 'stlxrb' in asm_llsc and 'casalb' not in asm_llsc and 'cset' not in asm_llsc

        # 2. Explicit lse=True emits single-instruction LSE `casalb` and matches text-parsed bytes identically
        buf_lse = io.StringIO()
        Driver(arm64_targ.t_arm64(lse=True), buf_lse, options=opts_txt).parse(io.StringIO(src_il), '-')
        asm_lse = buf_lse.getvalue()
        assert 'casalb' in asm_lse and 'ldaxrb' not in asm_lse and 'stlxrb' not in asm_lse and 'cset' not in asm_lse

        target_dir = arm64_targ.t_arm64(lse=True)
        opts_dir = CompileOptions(ssa_input=True, textonly=True)
        out = AsmOut(Arch.ARM64)
        drv_dir = Driver(target_dir, None, asm=out, options=opts_dir)
        drv_dir.parse(io.StringIO(src_il), '-')
        mod_direct = out.finish(target_dir, drv_dir.emit_state, options=opts_dir)
        mod_text = assemble_text(asm_lse, Arch.ARM64, dialect=AsmDialect.ELF)
        b_direct = next(s.data for s in mod_direct.sections if s.kind == SectionKind.TEXT)
        b_text = next(s.data for s in mod_text.sections if s.kind == SectionKind.TEXT)
        assert b_direct == b_text

    # 3. Live execution under qemu-aarch64 (when cross toolchain is installed)
    cc_run = fuzz.runner('arm64')
    if cc_run is None:
        return
    cc, run = cc_run
    exec_il = """
export function w $try_lock(l %p) {
@start
    %ok =w casb %p, 256
    ret %ok
}
export function w $cas_branch(l %p, l %packed) {
@start
    %ok =w casb %p, %packed
    jnz %ok, @hit, @miss
@hit
    ret 100
@miss
    ret 200
}
"""
    target_exec = arm64_targ.t_arm64(lse=True)
    opts_exec = CompileOptions(ssa_input=True, textonly=True)
    out_exec = AsmOut(Arch.ARM64)
    drv_exec = Driver(target_exec, None, asm=out_exec, options=opts_exec)
    drv_exec.parse(io.StringIO(exec_il), '-')
    obj = ElfWriter(Arch.ARM64).write(out_exec.finish(target_exec, drv_exec.emit_state, options=opts_exec))
    drv = """
#include <stdint.h>
extern int try_lock(uint8_t *p);
extern int cas_branch(uint8_t *p, uint64_t packed);
int main(void) {
    uint8_t b = 0;
    if (try_lock(&b) != 1 || b != 1) return 1;
    if (try_lock(&b) != 0 || b != 1) return 2;
    if (cas_branch(&b, (5ULL << 8) | 1ULL) != 100 || b != 5) return 3;
    if (cas_branch(&b, (9ULL << 8) | 1ULL) != 200 || b != 5) return 4;
    return 0;
}
"""
    with tempfile.TemporaryDirectory() as td:
        obj_p = os.path.join(td, 'lse.o')
        c_p = os.path.join(td, 'drv.c')
        exe_p = os.path.join(td, 'lse.exe')
        with open(obj_p, 'wb') as f:
            f.write(obj)
        with open(c_p, 'w') as f:
            f.write(drv)
        subprocess.run([*cc, '-O1', '-o', exe_p, c_p, obj_p], check=True)
        subprocess.run([*run, exe_p], check=True)


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_rega_abi_copy_hints_eliminate_redundant_moves(arch):
    """L3d: pre-seeding conflict-free ABI copy hints eliminates redundant moves on return & call-result values."""

    il = """
export function l $sum_ret(l %n) {
@start
    %c0 =w csgtl %n, 0
    jnz %c0, @loop, @exit0
@exit0
    ret 0
@loop
    %i =l phi @start 0, @loop %i1
    %s =l phi @start 0, @loop %s1
    %s1 =l add %s, %i
    %i1 =l add %i, 1
    %c =w csltl %i1, %n
    jnz %c, @loop, @done
@done
    ret %s1
}
"""
    asm = _compile_both_and_check_parity(il, arch)
    if arch == 'amd64':
        # Return value `%s1` is computed directly in `%rax` without a final `movq %r, %rax` before `ret`.
        lines = [ln.strip() for ln in asm.splitlines() if ln.strip()]
        ret_idx = next(i for i, ln in enumerate(lines) if ln == 'ret' and i > 4)
        assert not (lines[ret_idx - 1].startswith('mov') and lines[ret_idx - 1].endswith(', %rax')), asm


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_rega_skips_temporaries_seeded_by_successors(arch, monkeypatch):
    # The loop has live-outs to allocate, but its predecessor can inherit its assignments.
    original = _Rega.ralloctry
    attempts = 0

    def observe(self, m, t, try_):
        nonlocal attempts
        if try_:
            assert m.reg[t] == -1
            attempts += 1
        return original(self, m, t, try_)

    monkeypatch.setattr(_Rega, 'ralloctry', observe)
    il = """
export function l $count(l %n, l %a, l %b) {
@start
    jmp @head
@head
    %i =l phi @start 0, @head %next
    %s =l phi @start %a, @head %sum
    %sum =l add %s, %b
    %next =l add %i, 1
    %more =w csltl %next, %n
    jnz %more, @head, @done
@done
    ret %sum
}
"""
    _compile_both_and_check_parity(il, arch)
    assert attempts > 0


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_branch_results_and_side_effects(arch):
    if fuzz.runner(arch) is None:
        pytest.skip(f'no toolchain for {arch}')

    # Check both edges, the new byte in memory, and a non-branch user of a CAS result.
    names = ['dec', 'subsigned', 'choose', 'bounded', 'either', 'thread', 'inc', 'inc64']
    il = _BRANCHES + _INCREMENTS
    for packed in (1, 255, 256, 513, 65535):
        il += _atomic_il(packed)
        names.append(f'atomic{packed}')
    il += """
export function l $value(l %p, l %a, l %b, l %c, l %d) {
@start
    storeb %a, %p
    %ok =w casb %p, 513
    %v =l extuw %ok
    ret %v
}
"""
    names.append('value')
    assert fuzz.check(fuzz.make_program(il, names), arch, direct=True) is None


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_keep_comparison_when_the_threshold_differs(arch):
    il = """
export function w $skip(w %n, l %p) {
@start
    %small =w cultw %n, 3
    jnz %small, @done, @store
@store
    %v =w sub %n, 1
    storew %v, %p
    jmp @done
@done
    ret %n
}
"""
    asm = _compile_both_and_check_parity(il, arch)
    assert ('cmpl $3,' if arch == 'amd64' else ', #3') in asm


def test_amd64_jnz_on_64bit_non_compare_tests_low_32_bits():
    il = """
export function l $f(l %a) {
@start
    %m =l and %a, -2147483648
    jnz %m, @nonzero, @zero
@nonzero
    ret 1
@zero
    ret 0
}
"""
    asm = _compile_both_and_check_parity(il, 'amd64')
    assert 'testl' in asm or 'cmpl' in asm, asm
    out = _run_native_amd64(
        il,
        '#include <stdio.h>\n'
        'extern long f(long);\n'
        'int main(void) {\n'
        '  printf("%ld %ld %ld\\n", f(0x100000000L), f(0x80000000L), f(0L));\n'
        '  return 0;\n'
        '}\n',
    )
    assert out.strip() == '0 1 0'


def test_amd64_load_fold_cmp_test_alu_and_store_barrier():
    il = """
export function l $fold_cmp(l %p, l %k) {
@start
    %a1 =l add %p, 24
    %v1 =l loadl %a1
    %c1 =w ceql %v1, %k
    jnz %c1, @next, @fail
@next
    %a2 =l add %p, 400
    %v2 =l loaduw %a2
    %c2 =w ceqw %v2, 137456
    jnz %c2, @next2, @fail
@next2
    %a3 =l add %p, 35
    %v3 =w loadub %a3
    %c3 =w cnew %v3, 0
    jnz %c3, @ok, @fail
@ok
    %a4 =l add %p, 16
    %v4 =l loadl %a4
    %sum =l add %k, %v4
    ret %sum
@fail
    ret 0
}
"""
    asm = _compile_both_and_check_parity(il, 'amd64')
    assert 'cmpq 24(' in asm or ', 24(' in asm, asm
    assert 'cmpl $137456, 400(' in asm, asm
    assert 'cmpb $0, 35(' in asm, asm
    assert 'addq 16(' in asm, asm

    # Must NOT fold a load past an intervening store to possibly-aliasing memory.
    il_barrier = """
export function w $barrier(l %p, l %q) {
@start
    %v =l loadl %p
    storel 99, %q
    %c =w ceql %v, 0
    jnz %c, @yes, @no
@yes
    ret 1
@no
    ret 0
}
"""
    _compile_both_and_check_parity(il_barrier, 'amd64')
    out = _run_native_amd64(
        il_barrier,
        '#include <stdio.h>\n'
        'extern int barrier(long*, long*);\n'
        'int main(void) {\n'
        '  long x = 0;\n'
        '  printf("%d\\n", barrier(&x, &x));\n'
        '  return 0;\n'
        '}\n',
    )
    assert out.strip() == '1'


def test_amd64_load_fold_2addr_disjoint_base():
    # Stress case: 2-addr add with folded memory operand where base dies at the add;
    # rega must not overwrite base before reading memory.
    il = """
export function l $f(l %p, l %a, l %b) {
@start
    %pa =l add %p, 32
    %v =l loadl %pa
    %s1 =l add %a, %v
    %s2 =l add %s1, %b
    ret %s2
}
"""
    _compile_both_and_check_parity(il, 'amd64')
    out = _run_native_amd64(
        il,
        '#include <stdio.h>\n'
        'extern long f(long*, long, long);\n'
        'int main(void) {\n'
        '  long buf[8] = {0, 0, 0, 0, 42, 0, 0, 0};\n'
        '  printf("%ld\\n", f(buf, 10, 5));\n'
        '  return 0;\n'
        '}\n',
    )
    assert out.strip() == '57'


def test_scmp_and_cmp0_fusion_amd64_and_arm64():
    il = """
export function l $f(l %p) {
@start
    %a =l add %p, 11
    %b =w loadub %a
    %m =w and %b, 64
    %c =w cnew %m, 0
    jnz %c, @t, @f
@t
    %ce =l extuw %c
    %r =l or %p, %ce
    ret %r
@f
    ret 0
}
export function l $f_multi_bit(l %p) {
@start
    %a =l add %p, 11
    %b =w loadub %a
    %m =w and %b, 96
    %c =w cnew %m, 0
    jnz %c, @t, @f
@t
    %ce =l extuw %c
    %r =l or %p, %ce
    ret %r
@f
    ret 0
}
"""
    asm_x = _compile_both_and_check_parity(il, 'amd64')
    assert 'testb $64, 11(' in asm_x, asm_x
    assert 'testb $96, 11(' in asm_x, asm_x
    assert 'andl' not in asm_x, asm_x

    asm_a = _compile_both_and_check_parity(il, 'arm64')
    # Single-bit mask folds `extuw %c` via GVN + `zeroval` into `orr #1` and branches directly via `tbnz`.
    assert 'tbnz\tw' in asm_a, asm_a
    assert 'tst\t' in asm_a, asm_a
    assert '\tand\t' not in asm_a, asm_a


def test_share_wide_consts_across_call_free_chain():
    il = """
export function w $probe(l %v) {
@start
    %p0 =l copy 6118317214080
    %x0 =l loadl %p0
    %c0 =w ceql %x0, %v
    jnz %c0, @hit, @b1
@b1
    %p1 =l add %p0, 8
    %x1 =l loadl %p1
    %c1 =w ceql %x1, %v
    jnz %c1, @hit, @b2
@b2
    %p2 =l add %p0, 16
    %x2 =l loadl %p2
    %c2 =w ceql %x2, %v
    jnz %c2, @hit, @miss
@hit
    ret 1
@miss
    ret 0
}
"""
    asm_x = _compile_both_and_check_parity(il, 'amd64')
    assert '6118317214088' not in asm_x and '6118317214096' not in asm_x, asm_x
    assert '8(' in asm_x and '16(' in asm_x, asm_x

    asm_a = _compile_both_and_check_parity(il, 'arm64')
    assert asm_a.count('.Llit') == 2, asm_a  # 1 load + 1 pool entry (not 3!)
    assert '#8]' in asm_a and '#16]' in asm_a, asm_a


def test_amd64_cross_block_addressing():
    il = """
export function l $idx_load(l %seq, l %i, w %flag) {
@start
    %items =l add %seq, 48
    %off =l shl %i, 3
    jnz %flag, @use, @ret0
@use
    %ptr =l add %items, %off
    %v =l loadl %ptr
    ret %v
@ret0
    ret 0
}
"""
    asm = _compile_both_and_check_parity(il, 'amd64')
    assert '48(' in asm and ', 8)' in asm, asm
    assert 'leaq' not in asm, asm


def test_sink_cold_uses_removes_cold_only_and_mixed_addr_from_hot():
    il = """
export function l $f(l %obj, l %flag) {
@start
    %addr =l add %obj, 112
    %v =l loadl %addr
    jnz %flag, @ok, @slow.cold
@ok
    ret %v
@slow.cold
    %r =l call $helper(l %addr)
    ret %r
}
"""
    asm_x = _compile_both_and_check_parity(il, 'amd64')
    # Hot path before the first jump should not compute leaq 112(...)
    hot_x = asm_x.split('ret')[0]
    assert 'leaq 112(' not in hot_x, asm_x
    assert '112(' in hot_x, asm_x

    asm_a = _compile_both_and_check_parity(il, 'arm64')
    hot_a = asm_a.split('\tret')[0]
    assert '#112]' in hot_a, asm_a
    assert '\tadd\t' not in hot_a, asm_a


def test_amd64_mul_3_5_9_to_lea():
    il = """
export function l $m9(l %x) {
@start
    %r =l mul %x, 9
    ret %r
}
"""
    asm = _compile_both_and_check_parity(il, 'amd64')
    assert 'leaq (' in asm and ', 8)' in asm, asm
    assert 'imul' not in asm, asm


def test_arm64_pair_across_disjoint_same_base_and_spill():
    il = """
export function l $f(l %p, l %a, l %b, l %c, l %d) {
@start
    %s =l call $ext(l %a)
    %p0 =l add %p, 16
    %p1 =l add %p, 24
    %p2 =l add %p, 40
    storel %b, %p0
    storel %d, %p2
    storel %c, %p1
    ret %s
}
"""
    asm = _compile_both_and_check_parity(il, 'arm64')
    assert '\tstp\t' in asm, asm


def test_arm64_register_offset_mem_and_atomics_unfolded():
    il = """
export function l $idx_loads(l %p, l %i) {
@start
    %off8 =l shl %i, 3
    %p8 =l add %p, %off8
    %v8 =l loadl %p8
    %off4 =l shl %i, 2
    %p4 =l add %p, %off4
    %v4 =w loaduw %p4
    %p1 =l add %p, %i
    %v1 =w loadub %p1
    %v4l =l extuw %v4
    %v1l =l extub %v1
    %s1 =l add %v8, %v4l
    %s2 =l add %s1, %v1l
    ret %s2
}
export function $idx_stores(l %p, l %i, l %v8, w %v4, w %v2) {
@start
    %off8 =l shl %i, 3
    %p8 =l add %p, %off8
    storel %v8, %p8
    %off4 =l shl %i, 2
    %p4 =l add %p, %off4
    storew %v4, %p4
    %off2 =l shl %i, 1
    %p2 =l add %p, %off2
    storeh %v2, %p2
    ret
}
export function l $atomic_no_reg_offset(l %p, l %i) {
@start
    %off =l shl %i, 3
    %q =l add %p, %off
    %v =l ldarl %q
    stlrl %v, %q
    ret %v
}
"""
    asm = _compile_both_and_check_parity(il, 'arm64')
    assert 'lsl #3]' in asm, asm
    assert 'lsl #2]' in asm, asm
    assert 'lsl #1]' in asm, asm
    assert any('ldrb\tw' in ln and ', x' in ln and ']' in ln for ln in asm.splitlines()), asm
    # Acquire/release atomics only accept [base], never [base, idx].
    atom_fn = asm[asm.index('atomic_no_reg_offset:'):]
    assert 'ldar\t' in atom_fn and 'stlr\t' in atom_fn, atom_fn
    assert 'lsl #3]' not in atom_fn, atom_fn


def test_arm64_32bit_pairs_and_madd_msub():
    il = """
export function l $pair32_and_ldpsw(l %p, w %a, w %b) {
@start
    %p1 =l add %p, 4
    storew %a, %p
    storew %b, %p1
    %p2 =l add %p, 8
    %p3 =l add %p, 12
    storew 0, %p2
    storew 0, %p3
    %p4 =l add %p, 16
    %p5 =l add %p, 20
    %x =l loadsw %p4
    %y =l loadsw %p5
    %s =l add %x, %y
    ret %s
}
export function l $mulacc(l %a, l %b, l %c, l %d) {
@start
    %p =l mul %a, %b
    %s =l add %c, %p
    %q =l mul %s, %d
    %r =l sub %a, %q
    ret %r
}
"""
    asm = _compile_both_and_check_parity(il, 'arm64')
    assert '\tstp\tw' in asm, asm
    assert 'wzr, wzr' in asm, asm
    assert '\tldpsw\tx' in asm, asm
    assert '\tmadd\tx' in asm, asm
    assert '\tmsub\tx' in asm, asm


def test_amd64_shift_out_of_range_const():
    il = """
export function w $sar_huge(w %x) {
@start
    %z =w xor %x, %x
    %c =w add %z, 2147483647
    %r =w sar %x, %c
    ret %r
}
export function w $shl_zero_mod(w %x) {
@start
    %r =w shl %x, 32
    ret %r
}
export function l $shr_65(l %x) {
@start
    %r =l shr %x, 65
    ret %r
}
"""
    asm = _compile_both_and_check_parity(il, 'amd64')
    assert '$2147483647' not in asm, asm
    assert 'sarl $31,' in asm, asm
    assert 'shrq $1,' in asm, asm
    # shl %x, 32 masks to 0 and folds to copy (no shift emitted)
    shl_fn = asm[asm.index('shl_zero_mod:'):asm.index('shr_65:')]
    assert '\tshl' not in shl_fn, shl_fn


def test_phicopyref_does_not_substitute_narrower_class():
    # Regression for phicopyref dominating-jnz rule (and _phieq): a 4-byte KW temp must not replace an 8-byte KL phi
    # (otherwise spilling the KW temp yields a 4-byte slot that KL uses read as 8 bytes, pulling adjacent stack bits).
    il = """
export function l $jnz_phi_wide(l %x, l %y) {
@start
    %f =w cnel %x, 0
    %a =l add %y, 1
    %b =l add %y, 2
    %c =l add %y, 3
    %d =l add %y, 4
    %e =l add %y, 5
    %g =l add %y, 6
    %h =l add %y, 7
    %k =l add %y, 8
    jnz %f, @t, @fa
@t
    jmp @m
@fa
    jmp @m
@m
    %pl =l phi @t 1, @fa 0
    %pw =w phi @t %x, @fa %y
    %pl2 =l phi @t %x, @fa %y
    %s0 =l call $clobber(l %a)
    %s1 =l add %s0, %b
    %s2 =l add %s1, %c
    %s3 =l add %s2, %d
    %s4 =l add %s3, %e
    %s5 =l add %s4, %g
    %s6 =l add %s5, %h
    %s7 =l add %s6, %k
    %s8 =l add %s7, %pl
    %s9 =l add %s8, %pl2
    %pw_ext =l extuw %pw
    %r =l xor %s9, %pw_ext
    ret %r
}
"""
    _compile_both_and_check_parity(il, 'amd64')
    _compile_both_and_check_parity(il, 'arm64')

    if platform.machine() not in ('x86_64', 'AMD64') or shutil.which('cc') is None:
        return
    asm = _compile_asm(il, 'amd64', textonly=False)
    harness = """
#include <stdint.h>
#include <stdio.h>
extern uint64_t jnz_phi_wide(uint64_t x, uint64_t y);
uint64_t clobber(uint64_t a) { return a ^ 0xdeadbeef12345678ULL; }
int main(void) {
    uint64_t x = 0x1122334455667788ULL;
    uint64_t y = 0x0102030405060708ULL;
    uint64_t got1 = jnz_phi_wide(x, y);
    uint64_t got0 = jnz_phi_wide(0, y);
    uint64_t base = ((y + 1) ^ 0xdeadbeef12345678ULL) + (y + 2) + (y + 3) + (y + 4)
                  + (y + 5) + (y + 6) + (y + 7) + (y + 8);
    uint64_t exp1 = (base + 1 + x) ^ (uint32_t)x;
    uint64_t exp0 = (base + 0 + y) ^ (uint32_t)y;
    if (got1 != exp1 || got0 != exp0) {
        fprintf(stderr, "got=(%llx, %llx) exp=(%llx, %llx)\\n",
                (unsigned long long)got1, (unsigned long long)got0,
                (unsigned long long)exp1, (unsigned long long)exp0);
        return 1;
    }
    return 0;
}
"""
    with tempfile.TemporaryDirectory() as td:
        s_path = os.path.join(td, 't.s')
        c_path = os.path.join(td, 'main.c')
        exe = os.path.join(td, 't')
        with open(s_path, 'w') as f:
            f.write(asm)
        with open(c_path, 'w') as f:
            f.write(harness)
        subprocess.run(['cc', s_path, c_path, '-o', exe], check=True)
        subprocess.run([exe], check=True)


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_check_abort_safepoints_mid_pass_and_parity(arch):
    """QBE inter-pass and intra-pass safepoints fire frequently, abort cleanly, and preserve byte parity."""

    import io
    import lzma

    from ...mir import backend
    from ..frontend import parse

    case_path = os.path.join(
        os.path.dirname(__file__),
        'jitcases',
        'opt_HttpParser_parse_message__parsing_L437.ssa.xz',
    )
    with lzma.open(case_path, 'rt') as f:
        records = parse.parse_records(io.StringIO(f.read()), case_path)

    baseline = backend.records_to_code(records, arch)

    calls = 0

    def count_cb() -> None:
        nonlocal calls
        calls += 1

    with_cb = backend.records_to_code(records, arch, check_abort=count_cb)
    assert with_cb == baseline
    assert calls >= 40, f'expected fine-grained safepoints across passes, got only {calls} calls'

    class _AbortedError(Exception):
        pass

    for limit in (1, calls // 3, (2 * calls) // 3, calls):
        seen = 0

        def abort_at(lim: int = limit) -> None:
            nonlocal seen
            seen += 1
            if seen >= lim:
                raise _AbortedError

        with pytest.raises(_AbortedError):
            backend.records_to_code(records, arch, check_abort=abort_at)
        assert seen == limit


def test_amd64_setcc_breaks_false_dependency():
    """amd64 materialized comparisons must zero the 32-bit dest before `setcc` instead of `setcc; movzbl`."""

    il = """
export function w $cmp_eq(l %a, l %b) {
@start
    %c =w ceql %a, %b
    ret %c
}
export function w $cmp_feq(d %a, d %b) {
@start
    %c =w ceqd %a, %b
    ret %c
}
"""
    asm = _compile_both_and_check_parity(il, 'amd64')
    assert 'movl $0, %' in asm, asm
    assert 'setz %' in asm, asm
    assert 'movzbl' not in asm, asm


def test_gvn_compare_and_load_ext_algebra():
    """GVN collapses `unlikely(p == 0)` chains, `xor (cmp), 1`, and widening extensions of sub-64-bit loads."""

    il = """
export function w $unlikely_null(l %p) {
@start
    %c1 =w ceql %p, 0
    %c2 =w ceqw %c1, 0
    %c3 =w ceqw %c2, 0
    %l1 =l extsw %c3
    %c4 =w cnel %l1, 0
    jnz %c4, @hit, @miss
@hit
    ret 1
@miss
    ret 0
}
export function w $xor_neg_cmp(w %a, w %b) {
@start
    %c =w csltw %a, %b
    %n =w xor %c, 1
    ret %n
}
export function l $load_ext_widen(l %p) {
@start
    %b =w loadub %p
    %l =l extuw %b
    %r =l add %l, 1
    ret %r
}
"""
    asm_x = _compile_both_and_check_parity(il, 'amd64')
    un_x = asm_x.split('unlikely_null:\n', 1)[1].split('xor_neg_cmp:', 1)[0]
    assert 'set' not in un_x, un_x
    assert 'movslq' not in un_x, un_x

    xor_x = asm_x.split('xor_neg_cmp:\n', 1)[1].split('/* end function', 1)[0]
    assert '\txor' not in xor_x and 'setge' in xor_x, xor_x

    ld_x = asm_x.split('load_ext_widen:\n', 1)[1]
    assert ld_x.count('movzbl') == 1 and 'movl %' not in ld_x, ld_x

    asm_a = _compile_both_and_check_parity(il, 'arm64')
    un_a = asm_a.split('unlikely_null:\n', 1)[1].split('xor_neg_cmp:', 1)[0]
    assert 'cset' not in un_a, un_a
    assert 'sxtw' not in un_a, un_a


def test_ifconvert_range_collapse_and_boolean_arms():
    """Verify branch-shape and value-shape range collapse, boolean `and`/`or`, and boundary execution."""

    il = """
export function w $is_digit_val(w %c) {
@start
    %ge =w csgew %c, 48
    jnz %ge, @rhs, @join
@rhs
    %le =w cslew %c, 57
    jmp @join
@join
    %r =w phi @start 0, @rhs %le
    ret %r
}
export function w $is_digit_branch(w %c) {
@start
    %ge =w csgew %c, 48
    jnz %ge, @rhs, @join
@rhs
    %le =w cslew %c, 57
    jmp @join
@join
    %r =w phi @start 0, @rhs %le
    jnz %r, @yes, @no
@yes
    ret 11
@no
    ret 22
}
export function w $out_of_neg_range(w %x) {
@start
    %lt =w csltw %x, -5
    jnz %lt, @yes, @rhs
@rhs
    %gt =w csgtw %x, 5
    jnz %gt, @yes, @no
@yes
    ret 1
@no
    ret 0
}
"""
    asm_x = _compile_both_and_check_parity(il, 'amd64')
    assert 'cmov' not in asm_x, asm_x
    assert ('subl $48,' in asm_x or 'leal -48(' in asm_x) and 'cmpl $9,' in asm_x, asm_x
    assert 'cmpl $10,' in asm_x, asm_x

    asm_a = _compile_both_and_check_parity(il, 'arm64')
    assert 'csel' not in asm_a, asm_a

    if platform.machine() not in ('x86_64', 'AMD64') or shutil.which('cc') is None:
        return

    out = _run_native_amd64(
        il,
        '#include <limits.h>\n'
        '#include <stdio.h>\n'
        'extern int is_digit_val(int c);\n'
        'extern int is_digit_branch(int c);\n'
        'extern int out_of_neg_range(int x);\n'
        'int main(void) {\n'
        '  int cases[] = {INT_MIN, -6, -5, 0, 5, 6, 47, 48, 53, 57, 58, INT_MAX};\n'
        '  for (int i = 0; i < 12; i++) {\n'
        '    int v = cases[i];\n'
        '    int d = (v >= 48 && v <= 57);\n'
        '    if (is_digit_val(v) != d) return 1;\n'
        '    if (is_digit_branch(v) != (d ? 11 : 22)) return 2;\n'
        '    if (out_of_neg_range(v) != (v < -5 || v > 5)) return 3;\n'
        '  }\n'
        '  printf("ok\\n");\n'
        '  return 0;\n'
        '}\n',
    )
    assert out.strip() == 'ok'


def test_emit_branch_targets_hot_polarity():
    """When neither successor is the fallthrough block, `branch_targets` picks the hotter target for the jcc."""

    from ..emit import text as qbe_emit
    from ..ir.types import Blk

    hdr = Blk(name='hdr', loop=10)
    exit_b = Blk(name='exit', loop=1)
    other = Blk(name='other', loop=1)
    cur = Blk(name='latch', loop=10, s1=hdr, s2=exit_b, link=other)

    idx, target, rest = qbe_emit.branch_targets(cur)
    assert (idx, target, rest) == (0, hdr, exit_b)

    # Also prefer non-.cold when loop weights tie.
    hot = Blk(name='hot', loop=1)
    cold = Blk(name='miss.cold', loop=1)
    cur2 = Blk(name='guard', loop=1, s1=hot, s2=cold, link=other)
    assert qbe_emit.branch_targets(cur2) == (0, hot, cold)


def test_gcm_sinkref_no_live_clone_and_amd64_rmw_folding():
    """Verify `gcm._sinkref` does not clone live loop adds and amd64 `isel` folds same-block load+alu+store RMW."""

    il = """
export function $rmw_ops(l %p, l %d, w %w) {
@start
    %a =l loadl %p
    %a1 =l add %a, 1
    storel %a1, %p
    %p1 =l add %p, 8
    %b =l loadl %p1
    %b1 =l sub %b, 3
    storel %b1, %p1
    %p2 =l add %p, 16
    %c =l loadl %p2
    %c1 =l xor %c, %d
    storel %c1, %p2
    %p3 =l add %p, 24
    %e =w loadw %p3
    %e1 =w add %e, %w
    storew %e1, %p3
    ret
}
export function $no_rmw_self_add(l %p) {
@start
    %a =l loadl %p
    %a1 =l add %a, %a
    storel %a1, %p
    ret
}
export function l $loop_add_no_clone(l %n) {
@start
    jmp @loop
@loop
    %i =l phi @start 0, @loop %i1
    %i1 =l add %i, 1
    %c =w csltl %i1, %n
    jnz %c, @loop, @exit
@exit
    ret %i1
}
"""
    asm = _compile_both_and_check_parity(il, 'amd64')
    rmw_body = asm.split('rmw_ops:\n', 1)[1].split('no_rmw_self_add:', 1)[0]
    assert 'addq $1, (%rdi)' in rmw_body, rmw_body
    assert 'subq $3, 8(%rdi)' in rmw_body, rmw_body
    assert 'xorq %rsi, 16(%rdi)' in rmw_body, rmw_body
    assert 'addl %edx, 24(%rdi)' in rmw_body, rmw_body

    loop_body = asm.split('loop_add_no_clone:\n', 1)[1]
    # Live loop `%i1 = add %i, 1` must not be cloned into `@exit`.
    assert loop_body.count('addq $1,') == 1, loop_body

    if platform.machine() not in ('x86_64', 'AMD64') or shutil.which('cc') is None:
        return

    out = _run_native_amd64(
        il,
        '#include <stdint.h>\n'
        '#include <stdio.h>\n'
        'extern void rmw_ops(void *p, int64_t d, int32_t w);\n'
        'extern void no_rmw_self_add(int64_t *p);\n'
        'extern int64_t loop_add_no_clone(int64_t n);\n'
        'int main(void) {\n'
        '  struct { int64_t a, b, c; int32_t e; } s = {10, 20, 0x55, 7};\n'
        '  rmw_ops(&s, 0x0f, 5);\n'
        '  int64_t v = 9;\n'
        '  no_rmw_self_add(&v);\n'
        '  if (s.a != 11 || s.b != 17 || s.c != 0x5a || s.e != 12) return 1;\n'
        '  if (v != 18) return 2;\n'
        '  if (loop_add_no_clone(5) != 5) return 3;\n'
        '  printf("ok\\n");\n'
        '  return 0;\n'
        '}\n',
    )
    assert out.strip() == 'ok'


def test_gvn_post_rpo_trivial_phi_folds_downstream_mul_and_jnz():
    """
    A loop phi made trivial to a constant by back-edge GVN deduplication must re-normalize and fold downstream
    instructions (e.g. `mul 0, 48` -> `0`, `mul 0, %x` -> `0`, `jnz 0` -> `jmp`) instead of reaching amd64 `isel`
    as an unencodable two-constant `imulq $0, %r`.
    """

    il = """
export function l $loop_zero_phi_mul(l %n, l %x) {
@start
    jmp @head
@head
    %i =l phi @start 0, @body %i1
    %z =l phi @start 0, @body %z_next
    %acc =l phi @start 0, @body %acc1
    %p =l mul %z, 48
    %q =l mul %z, %x
    %t =l add %p, %q
    %acc1 =l add %acc, %t
    %c =w csltl %i, %n
    jnz %c, @body, @exit
@body
    %i1 =l add %i, 1
    %z_next =l add %z, 0
    jmp @head
@exit
    ret %acc1
}
export function l $loop_const_phi_jnz(l %n) {
@start
    jmp @head
@head
    %i =l phi @start 0, @latch %i1
    %flag =w phi @start 1, @latch %flag_next
    jnz %flag, @take, @skip
@take
    %i1 =l add %i, 1
    jmp @latch
@skip
    ret 999
@latch
    %flag_next =w or %flag, 0
    %c =w csltl %i1, %n
    jnz %c, @head, @done
@done
    ret %i1
}
export function l $pruned_blk_dead_chain_with_trivial_phi(l %p, l %n) {
@start
    %zero =w copy 0
    jnz %zero, @dead, @head
@dead
    %ld =w loadw %p
    %m =w and %ld, 1
    %nz =w cnew %m, 0
    jmp @head
@head
    %i =l phi @start 0, @dead 0, @latch %i1
    %k =w phi @start 1, @dead %nz, @latch %k_next
    %c =w csltl %i, %n
    jnz %c, @latch, @done
@latch
    %i1 =l add %i, 1
    %k_next =w or %k, 0
    jmp @head
@done
    %r =l extsw %k
    ret %r
}
"""
    asm_x = _compile_both_and_check_parity(il, 'amd64')
    assert 'imul' not in asm_x, asm_x
    _compile_both_and_check_parity(il, 'arm64')

    if platform.machine() not in ('x86_64', 'AMD64') or shutil.which('cc') is None:
        return

    out = _run_native_amd64(
        il,
        '#include <stdint.h>\n'
        '#include <stdio.h>\n'
        'extern int64_t loop_zero_phi_mul(int64_t n, int64_t x);\n'
        'extern int64_t loop_const_phi_jnz(int64_t n);\n'
        'extern int64_t pruned_blk_dead_chain_with_trivial_phi(int32_t *p, int64_t n);\n'
        'int main(void) {\n'
        '  int32_t v = 7;\n'
        '  if (loop_zero_phi_mul(10, 7) != 0) return 1;\n'
        '  if (loop_const_phi_jnz(5) != 5) return 2;\n'
        '  if (pruned_blk_dead_chain_with_trivial_phi(&v, 4) != 1) return 3;\n'
        '  printf("ok\\n");\n'
        '  return 0;\n'
        '}\n',
    )
    assert out.strip() == 'ok'


def test_bit_ops_bswap_rot_popcnt_and_gvn_idioms():
    """Verify `bswap`, `rotl`/`rotr` (explicit + GVN idioms), and `popcnt` (SWAR + hw) on amd64 and arm64."""

    il = """
export function w $bs32(w %x) {
@start
    %r =w bswap %x
    ret %r
}
export function l $bs64(l %x) {
@start
    %r =l bswap %x
    ret %r
}
export function w $pc32(w %x) {
@start
    %r =w popcnt %x
    ret %r
}
export function l $pc64(l %x) {
@start
    %r =l popcnt %x
    ret %r
}
export function w $rl32c(w %x) {
@start
    %r =w rotl %x, 7
    ret %r
}
export function l $rr64c(l %x) {
@start
    %r =l rotr %x, 13
    ret %r
}
export function w $rl32v(w %x, w %s) {
@start
    %r =w rotl %x, %s
    ret %r
}
export function l $rr64v(l %x, w %s) {
@start
    %r =l rotr %x, %s
    ret %r
}
export function w $idiom_const(w %x) {
@start
    %a =w shl %x, 11
    %b =w shr %x, 21
    %r =w or %a, %b
    ret %r
}
export function l $idiom_var(l %x, w %s) {
@start
    %m =w and %s, 63
    %ns =w sub 0, %s
    %nm =w and %ns, 63
    %a =l shl %x, %m
    %b =l shr %x, %nm
    %r =l or %a, %b
    ret %r
}
"""
    asm_base = _compile_both_and_check_parity(il, 'amd64')
    assert 'bswapl' in asm_base and 'bswapq' in asm_base, asm_base
    assert 'popcnt' not in asm_base, asm_base
    assert 'roll $11,' in asm_base and 'rolq %cl,' in asm_base, asm_base

    # Also verify amd64 hardware `popcnt` path (text + AsmOut parity).
    buf_t = io.StringIO()
    Driver(amd64_targ.t_amd64_sysv(popcnt=True), buf_t).parse(io.StringIO(il), '<test>')
    asm_hw = buf_t.getvalue()
    assert 'popcntl' in asm_hw and 'popcntq' in asm_hw, asm_hw

    target_a = amd64_targ.t_amd64_sysv(popcnt=True)
    out_a = AsmOut(Arch.AMD64)
    drv_a = Driver(target_a, None, asm=out_a)
    drv_a.parse(io.StringIO(il), '<test>')
    mod_a = out_a.finish(target_a, drv_a.emit_state)
    assert any(s.data for s in mod_a.sections)

    asm_arm = _compile_both_and_check_parity(il, 'arm64')
    assert 'rev\tw' in asm_arm and 'rev\tx' in asm_arm, asm_arm
    assert 'ror\tw0, w0, #21' in asm_arm and 'ror\tx0, x0, x1' in asm_arm, asm_arm

    if platform.machine() not in ('x86_64', 'AMD64') or shutil.which('cc') is None:
        return

    out = _run_native_amd64(
        il,
        '#include <stdint.h>\n'
        '#include <stdio.h>\n'
        'extern uint32_t bs32(uint32_t);\n'
        'extern uint64_t bs64(uint64_t);\n'
        'extern uint32_t pc32(uint32_t);\n'
        'extern uint64_t pc64(uint64_t);\n'
        'extern uint32_t rl32c(uint32_t);\n'
        'extern uint64_t rr64c(uint64_t);\n'
        'extern uint32_t rl32v(uint32_t, uint32_t);\n'
        'extern uint64_t rr64v(uint64_t, uint32_t);\n'
        'extern uint32_t idiom_const(uint32_t);\n'
        'extern uint64_t idiom_var(uint64_t, uint32_t);\n'
        'int main(void) {\n'
        '  if (bs32(0x12345678U) != 0x78563412U) return 1;\n'
        '  if (bs64(0x0123456789ABCDEFULL) != 0xEFCDAB8967452301ULL) return 2;\n'
        '  if (pc32(0U) != 0 || pc32(0xFFFFFFFFU) != 32 || pc32(0xA5A5000FU) != 12) return 3;\n'
        '  if (pc64(0ULL) != 0 || pc64(~0ULL) != 64 || pc64(0x8000000000000001ULL) != 2) return 4;\n'
        '  if (rl32c(0x12345678U) != ((0x12345678U << 7) | (0x12345678U >> 25))) return 5;\n'
        '  uint64_t v64 = 0x0123456789ABCDEFULL;\n'
        '  if (rr64c(v64) != ((v64 >> 13) | (v64 << 51))) return 6;\n'
        '  if (rl32v(0x12345678U, 0) != 0x12345678U || rl32v(0x12345678U, 4) != 0x23456781U) return 7;\n'
        '  if (rr64v(0x0123456789ABCDEFULL, 0) != 0x0123456789ABCDEFULL) return 8;\n'
        '  if (rr64v(0x0123456789ABCDEFULL, 8) != 0xEF0123456789ABCDULL) return 9;\n'
        '  if (idiom_const(0x12345678U) != ((0x12345678U << 11) | (0x12345678U >> 21))) return 10;\n'
        '  if (idiom_var(0x0123456789ABCDEFULL, 0) != 0x0123456789ABCDEFULL) return 11;\n'
        '  if (idiom_var(0x0123456789ABCDEFULL, 16) != 0x456789ABCDEF0123ULL) return 12;\n'
        '  printf("ok\\n");\n'
        '  return 0;\n'
        '}\n',
    )
    assert out.strip() == 'ok'


def test_simpl_const_div_rem_mul_and_large_blit_loop():
    """Verify `simpl.py` signed pow2 div/rem, 32-bit magic div/rem, `2^k +/- 1` mul, and large `blit` loop cap."""

    il = """
export function w $sdiv8(w %x) {
@start
    %r =w div %x, 8
    ret %r
}
export function w $srem8(w %x) {
@start
    %r =w rem %x, 8
    ret %r
}
export function l $sdiv64_m4(l %x) {
@start
    %r =l div %x, -4
    ret %r
}
export function w $udiv7(w %x) {
@start
    %r =w udiv %x, 7
    ret %r
}
export function w $urem10(w %x) {
@start
    %r =w urem %x, 10
    ret %r
}
export function w $sdiv_m7(w %x) {
@start
    %r =w div %x, -7
    ret %r
}
export function w $srem10(w %x) {
@start
    %r =w rem %x, 10
    ret %r
}
export function l $mul33(l %x) {
@start
    %r =l mul %x, 33
    ret %r
}
export function l $mul31(l %x) {
@start
    %r =l mul %x, 31
    ret %r
}
export function $big_blit(l %src, l %dst) {
@start
    blit %src, %dst, 263
    ret
}
"""
    asm_x = _compile_both_and_check_parity(il, 'amd64')
    assert 'idiv' not in asm_x and '\tdivl' not in asm_x, asm_x
    # `big_blit` (263 B > 128 B) must lower to a compact copy loop rather than 35+ unrolled moves.
    bb_x = asm_x.split('big_blit:\n', 1)[1]
    assert len(bb_x.splitlines()) < 45, bb_x

    asm_a = _compile_both_and_check_parity(il, 'arm64')
    assert '\tsdiv\t' not in asm_a and '\tudiv\t' not in asm_a, asm_a
    bb_a = asm_a.split('big_blit:\n', 1)[1]
    assert len(bb_a.splitlines()) < 45, bb_a

    if platform.machine() not in ('x86_64', 'AMD64') or shutil.which('cc') is None:
        return

    out = _run_native_amd64(
        il,
        '#include <limits.h>\n'
        '#include <stdint.h>\n'
        '#include <stdio.h>\n'
        'extern int32_t sdiv8(int32_t);\n'
        'extern int32_t srem8(int32_t);\n'
        'extern int64_t sdiv64_m4(int64_t);\n'
        'extern uint32_t udiv7(uint32_t);\n'
        'extern uint32_t urem10(uint32_t);\n'
        'extern int32_t sdiv_m7(int32_t);\n'
        'extern int32_t srem10(int32_t);\n'
        'extern int64_t mul33(int64_t);\n'
        'extern int64_t mul31(int64_t);\n'
        'extern void big_blit(const void *src, void *dst);\n'
        'int main(void) {\n'
        '  int32_t svals[] = {INT32_MIN, -100, -15, -8, -7, -1, 0, 1, 7, 8, 15, 100, INT32_MAX};\n'
        '  for (int i = 0; i < 13; i++) {\n'
        '    int32_t v = svals[i];\n'
        '    if (sdiv8(v) != v / 8) return 1;\n'
        '    if (srem8(v) != v % 8) return 2;\n'
        '    if (sdiv_m7(v) != v / -7) return 3;\n'
        '    if (srem10(v) != v % 10) return 4;\n'
        '    if (sdiv64_m4((int64_t)v) != ((int64_t)v) / -4) return 5;\n'
        '  }\n'
        '  uint32_t uvals[] = {0U, 1U, 6U, 7U, 14U, 99U, 0x7FFFFFFFU, 0x80000000U, 0xFFFFFFFFU};\n'
        '  for (int i = 0; i < 9; i++) {\n'
        '    uint32_t u = uvals[i];\n'
        '    if (udiv7(u) != u / 7U) return 6;\n'
        '    if (urem10(u) != u % 10U) return 7;\n'
        '  }\n'
        '  if (mul33(123456789LL) != 123456789LL * 33LL) return 8;\n'
        '  if (mul31(-987654321LL) != -987654321LL * 31LL) return 9;\n'
        '  uint8_t src[263], dst[263];\n'
        '  for (int i = 0; i < 263; i++) { src[i] = (uint8_t)((i * 37 + 13) & 0xFF); dst[i] = 0; }\n'
        '  big_blit(src, dst);\n'
        '  for (int i = 0; i < 263; i++) if (dst[i] != src[i]) return 10;\n'
        '  printf("ok\\n");\n'
        '  return 0;\n'
        '}\n',
    )
    assert out.strip() == 'ok'


def test_unlikely_layout_polarity_and_ifconvert_veto():
    """Verify `.unlikely` orders after normal and before `.cold`, biases `branch_targets`, and vetoes `ifconvert`."""

    from ..emit import text as qbe_emit
    from ..ir.types import Blk

    norm = Blk(name='norm', loop=1)
    unl = Blk(name='slow.unlikely', loop=1)
    cold = Blk(name='err.cold', loop=1)
    other = Blk(name='other', loop=1)
    assert qbe_emit.branch_targets(Blk(name='b1', loop=1, s1=norm, s2=unl, link=other)) == (0, norm, unl)
    assert qbe_emit.branch_targets(Blk(name='b2', loop=1, s1=unl, s2=cold, link=other)) == (0, unl, cold)

    il = """
export function w $veto_unlikely(w %c, w %x) {
@start
    jnz %c, @slow.unlikely, @fast
@slow.unlikely
    %a =w add %x, 10
    jmp @join
@fast
    %b =w add %x, 1
    jmp @join
@join
    %r =w phi @slow.unlikely %a, @fast %b
    ret %r
}
"""
    asm_x = _compile_both_and_check_parity(il, 'amd64')
    assert 'cmov' not in asm_x, asm_x
    # `@fast` (`+1`) must be laid out before `@slow.unlikely` (`+10`).
    pos_fast = asm_x.find('1(') if '1(' in asm_x else asm_x.find('$1,')
    pos_slow = asm_x.find('10(') if '10(' in asm_x else asm_x.find('$10,')
    assert 0 <= pos_fast < pos_slow, asm_x


def test_gvn_known_bits_and_unsigned_interval_facts():
    """Verify GVN known-bits + unsigned-interval propagation, branch refinement, and width soundness."""

    il = """
export function w $byte_range_and_ext(l %p) {
@start
    %b =w loadub %p
    %b2 =w extub %b
    %lt =w cultw %b2, 256
    %eq =w ceqw %b2, 300
    %disj =w and %b2, 256
    %t1 =w add %lt, %eq
    %r =w add %t1, %disj
    ret %r
}
export function w $tag_bit_guard(l %x) {
@start
    %tag =l and %x, 7
    %is_zero =w ceql %tag, 0
    jnz %is_zero, @aligned, @unaligned
@aligned
    %m =l and %x, 3
    %ok =w ceql %m, 0
    %c =w cnel %tag, 5
    %r =w add %ok, %c
    ret %r
@unaligned
    ret 0
}
export function w $range_guard_and_const_prop(w %x) {
@start
    %c1 =w cultw %x, 10
    jnz %c1, @small, @big
@small
    %c2 =w cultw %x, 20
    %c3 =w ceqw %x, 15
    %s =w sub %c2, %c3
    %c4 =w ceqw %x, 5
    jnz %c4, @five, @other
@five
    %y =w add %x, 3
    %r5 =w add %s, %y
    ret %r5
@other
    ret %s
@big
    ret 99
}
export function l $kl_extuw_elim(l %x) {
@start
    %m =l and %x, 65535
    %e =l extuw %m
    ret %e
}
export function l $kw_does_not_leak_to_kl(w %x) {
@start
    %m =w and %x, 255
    %e =l extuw %m
    ret %e
}
export function w $nonneg_signed_guard(w %x) {
@start
    %ge0 =w csgew %x, 0
    jnz %ge0, @pos, @neg
@pos
    %lt10 =w csltw %x, 10
    jnz %lt10, @inrange, @posbig
@inrange
    %chk =w cultw %x, 10
    %sh =w sar %x, 1
    %r =w add %chk, %sh
    ret %r
@posbig
    ret 20
@neg
    ret -1
}
"""
    asm_x = _compile_both_and_check_parity(il, 'amd64')
    # `byte_range_and_ext` folds completely to `return 1` (zero loads/compares/ands needed).
    br_sec = asm_x.split('byte_range_and_ext:\n', 1)[1].split('/* end function', 1)[0]
    assert 'movzbl' not in br_sec and 'cmp' not in br_sec, br_sec

    # `tag_bit_guard` folds `@aligned` straight to `return 2` without re-testing bits.
    tb_sec = asm_x.split('tag_bit_guard:\n', 1)[1].split('/* end function', 1)[0]
    assert '$2,' in tb_sec and '$3,' not in tb_sec and '$5,' not in tb_sec, tb_sec

    # `range_guard_and_const_prop` folds `x < 20` -> 1, `x == 15` -> 0, and `x + 3` -> 8 inside `@five`.
    rg_sec = asm_x.split('range_guard_and_const_prop:\n', 1)[1].split('/* end function', 1)[0]
    assert '$20,' not in rg_sec and '$15,' not in rg_sec and '$9,' in rg_sec, rg_sec

    # `kw_does_not_leak_to_kl` MUST preserve 32->64 zero extension (`movl %edi, %eax` / `andl $255, %eax`).
    _compile_both_and_check_parity(il, 'arm64')

    if platform.machine() not in ('x86_64', 'AMD64') or shutil.which('cc') is None:
        return

    out = _run_native_amd64(
        il,
        '#include <stdint.h>\n'
        '#include <stdio.h>\n'
        'extern uint32_t byte_range_and_ext(const uint8_t *p);\n'
        'extern uint32_t tag_bit_guard(uint64_t x);\n'
        'extern uint32_t range_guard_and_const_prop(uint32_t x);\n'
        'extern uint64_t kl_extuw_elim(uint64_t x);\n'
        'extern uint64_t kw_does_not_leak_to_kl(uint64_t x);\n'
        'extern int32_t nonneg_signed_guard(int32_t x);\n'
        'int main(void) {\n'
        '  uint8_t b = 200;\n'
        '  if (byte_range_and_ext(&b) != 1) return 1;\n'
        '  if (tag_bit_guard(16) != 2 || tag_bit_guard(17) != 0) return 2;\n'
        '  if (range_guard_and_const_prop(5) != 9) return 3;\n'
        '  if (range_guard_and_const_prop(7) != 1) return 4;\n'
        '  if (range_guard_and_const_prop(10) != 99) return 5;\n'
        '  if (kl_extuw_elim(0x123456789ABCDEFULL) != 0xCDEFULL) return 6;\n'
        '  if (kw_does_not_leak_to_kl(0xDEADBEEF00000042ULL) != 0x42ULL) return 7;\n'
        '  if (nonneg_signed_guard(6) != 4 || nonneg_signed_guard(-3) != -1) return 8;\n'
        '  if (nonneg_signed_guard(10) != 20) return 9;\n'
        '  printf("ok\\n");\n'
        '  return 0;\n'
        '}\n',
    )
    assert out.strip() == 'ok'


def test_emit_tail_duplication_ret_and_jmptab():
    """Verify emit-time tail duplication of tiny `ret0` and shared `jmptab` blocks on amd64 and arm64."""

    ret_il = """
export function w $early_rets(w %x) {
@start
    %c0 =w ceqw %x, 0
    jnz %c0, @r0, @n1
@n1
    %c1 =w ceqw %x, 1
    jnz %c1, @r1, @n2
@n2
    %r2 =w add %x, 10
    jmp @done
@r0
    jmp @done
@r1
    jmp @done
@done
    %res =w phi @r0 100, @r1 200, @n2 %r2
    ret %res
}
"""
    vm_il = """
export function w $threaded_vm(l %ops, w %n) {
@start
    jmp @dispatch
@dispatch
    %pc =w phi @start 0, @h0 %pc0, @h1 %pc1, @h2 %pc2
    %acc =w phi @start 0, @h0 %acc0, @h1 %acc1, @h2 %acc2
    %p64 =l extuw %pc
    %addr =l add %ops, %p64
    %op =w loadub %addr
    jmptab %op, @h0, @h1, @h2, @halt
@h0
    %acc0 =w add %acc, 1
    %pc0 =w add %pc, 1
    jmp @dispatch
@h1
    %acc1 =w add %acc, 10
    %pc1 =w add %pc, 1
    jmp @dispatch
@h2
    %acc2 =w mul %acc, 2
    %pc2 =w add %pc, 1
    jmp @dispatch
@halt
    ret %acc
}
"""
    er_x = _compile_both_and_check_parity(ret_il, 'amd64')
    assert er_x.count('\tret\n') >= 2, er_x
    er_a = _compile_both_and_check_parity(ret_il, 'arm64')
    assert er_a.count('\tret\n') >= 2, er_a

    def _compile_asmemit(src_il: str, arch: str):
        target = amd64_targ.t_amd64_sysv() if arch == 'amd64' else arm64_targ.t_arm64()
        out_mod = AsmOut(Arch.AMD64 if arch == 'amd64' else Arch.ARM64)
        drv = Driver(target, None, asm=out_mod)
        drv.parse(io.StringIO(src_il), '<test>')
        return out_mod.finish(target, drv.emit_state)

    # Verify shared `jmptab` tail duplication on both amd64 and arm64 (text + AsmOut).
    vm_x = _compile_asm(vm_il, 'amd64')
    assert vm_x.count('\tjmpq *') >= 4, vm_x
    assert vm_x.count(':\n\t.long ') == 1, vm_x
    mod_x = _compile_asmemit(vm_il, 'amd64')
    assert any(s.data for s in mod_x.sections)

    vm_a = _compile_asm(vm_il, 'arm64')
    assert vm_a.count('\tbr\tx') >= 4, vm_a
    assert vm_a.count(':\n\t.word ') == 1, vm_a
    mod_a = _compile_asmemit(vm_il, 'arm64')
    assert any(s.data for s in mod_a.sections)

    if platform.machine() not in ('x86_64', 'AMD64') or shutil.which('cc') is None:
        return

    from ...asm.objfmts.elf.writing import ElfWriter  # noqa: PLC0415

    c_main = (
        '#include <stdint.h>\n'
        '#include <stdio.h>\n'
        'extern int32_t early_rets(int32_t x);\n'
        'extern int32_t threaded_vm(const uint8_t *ops, int32_t n);\n'
        'int main(void) {\n'
        '  if (early_rets(0) != 100 || early_rets(1) != 200 || early_rets(5) != 15) return 1;\n'
        '  uint8_t prog[] = {0, 1, 2, 0, 2, 3};\n'
        '  /* (((0 + 1 + 10) * 2) + 1) * 2 = 46 */\n'
        '  if (threaded_vm(prog, 6) != 46) return 2;\n'
        '  printf("ok\\n");\n'
        '  return 0;\n'
        '}\n'
    )
    out = _run_native_amd64(ret_il + '\n' + vm_il, c_main)
    assert out.strip() == 'ok'

    # Also link & execute the AsmOut ELF `.o` directly to verify binary patch encoding of duplicated `jmptab`.
    mod_both = _compile_asmemit(ret_il + '\n' + vm_il, 'amd64')
    obj_bytes = ElfWriter(Arch.AMD64).write(mod_both)
    with tempfile.TemporaryDirectory() as td:
        obj_p = os.path.join(td, 't.o')
        c_p = os.path.join(td, 'main.c')
        exe_p = os.path.join(td, 'a.out')
        with open(obj_p, 'wb') as fb:
            fb.write(obj_bytes)
        with open(c_p, 'w') as fc:
            fc.write(c_main)
        subprocess.run(['cc', '-O2', '-no-pie', c_p, obj_p, '-o', exe_p], check=True)
        res = subprocess.run([exe_p], capture_output=True, text=True, check=True)
        assert res.stdout.strip() == 'ok'


def test_amd64_lflag_respects_eflags_clobbering_ultof_stoui_dtoui():
    """
    Regression (BUG-31): `ultof`, `stoui`, and `dtoui` expand on amd64 into multi-instruction integer ALU
    sequences (`and`/`shr`/`or`/`shl`/`add`/`sar`) that clobber EFLAGS, so their `lflag` must be 0.
    `_flagi` must not hoist a `test`/`cmp` flag-producer across `ultof`/`stoui`/`dtoui` for a trailing `jnz`.
    """

    il = """
export function l $branch_across_ultof(l %a, l %u) {
@start
    %c1 =w csgel %a, -17
    %c2 =w cslel %a, 76
    %cond =w and %c1, %c2
    %fd =d ultof %u
    jnz %cond, @yes, @no
@yes
    %fi =l dtosi %fd
    %r1 =l add %fi, 1000
    ret %r1
@no
    %fi2 =l dtosi %fd
    %r2 =l add %fi2, 2000
    ret %r2
}
export function l $branch_across_dtoui(l %a, d %x) {
@start
    %c1 =w csgel %a, -10
    %c2 =w cslel %a, 10
    %cond =w and %c1, %c2
    %u =l dtoui %x
    jnz %cond, @yes, @no
@yes
    %r1 =l add %u, 100
    ret %r1
@no
    %r2 =l add %u, 200
    ret %r2
}
export function l $branch_across_stoui(l %a, s %x) {
@start
    %c1 =w csgel %a, -10
    %c2 =w cslel %a, 10
    %cond =w and %c1, %c2
    %u =l stoui %x
    jnz %cond, @yes, @no
@yes
    %r1 =l add %u, 300
    ret %r1
@no
    %r2 =l add %u, 400
    ret %r2
}
"""
    _compile_both_and_check_parity(il, 'amd64')
    _compile_both_and_check_parity(il, 'arm64')

    if platform.machine() not in ('x86_64', 'AMD64') or shutil.which('cc') is None:
        return

    out = _run_native_amd64(
        il,
        '#include <stdint.h>\n'
        '#include <stdio.h>\n'
        'extern int64_t branch_across_ultof(int64_t a, uint64_t u);\n'
        'extern int64_t branch_across_dtoui(int64_t a, double x);\n'
        'extern int64_t branch_across_stoui(int64_t a, float x);\n'
        'int main(void) {\n'
        '  if (branch_across_ultof(0, 0ULL) != 1000) return 1;\n'
        '  if (branch_across_ultof(0, 5ULL) != 1005) return 2;\n'
        '  if (branch_across_ultof(100, 0ULL) != 2000) return 3;\n'
        '  if (branch_across_dtoui(0, 0.0) != 100) return 4;\n'
        '  if (branch_across_dtoui(0, 7.0) != 107) return 5;\n'
        '  if (branch_across_dtoui(99, 0.0) != 200) return 6;\n'
        '  if (branch_across_stoui(0, 0.0f) != 300) return 7;\n'
        '  if (branch_across_stoui(0, 9.0f) != 309) return 8;\n'
        '  if (branch_across_stoui(99, 0.0f) != 400) return 9;\n'
        '  printf("ok\\n");\n'
        '  return 0;\n'
        '}\n',
        textonly=True,
    )
    assert out.strip() == 'ok'
