"""Round-trip, analysis-verification, and execution tests for QBE's `jmptab` jump-table terminator."""
import io
import os
import platform
import shutil
import stat
import subprocess
import sys

import pytest

from ...asm.arches import Arch
from ...asm.objfmts.elf.writing import ElfWriter
from ...asm.objfmts.macho.writing import MachoWriter
from ..arch.amd64 import targ as amd64_targ
from ..arch.arm64 import targ as arm64_targ
from ..driver import Driver
from ..emit.asm import AsmOut
from ..frontend import il
from ..frontend import parse
from ..ir.options import CompileOptions


##


_DISPATCH_IL = """
export function w $dispatch(w %op, w %x) {
@start
\t%ok =w cultw %op, 6
\tjnz %ok, @jt, @def
@jt
\tjmptab %op, @c0, @c1, @c2, @c0, @c3, @def
@c0
\t%r0 =w add %x, 10
\tjmp @end
@c1
\t%r1 =w mul %x, 3
\tjmp @end
@c2
\t%r2 =w sub %x, 7
\tjmp @end
@c3
\t%r3 =w xor %x, 42
\tjmp @end
@def
\t%rd =w copy -1
\tjmp @end
@end
\t%res =w phi @c0 %r0, @c1 %r1, @c2 %r2, @c3 %r3, @def %rd
\tret %res
}
"""

_HIGH_PRESSURE_IL = """
export function w $high_pressure(w %op, w %a, w %b, w %c, w %d, w %e) {
@start
\t%v0 =w add %a, 1
\t%v1 =w add %b, 2
\t%v2 =w add %c, 3
\t%v3 =w add %d, 4
\t%v4 =w add %e, 5
\t%v5 =w add %v0, %v1
\t%v6 =w add %v1, %v2
\t%v7 =w add %v2, %v3
\t%v8 =w add %v3, %v4
\t%v9 =w add %v4, %v0
\t%v10 =w add %v5, %v6
\t%v11 =w add %v6, %v7
\t%v12 =w add %v7, %v8
\t%v13 =w add %v8, %v9
\t%v14 =w add %v9, %v5
\t%v15 =w add %v10, %v11
\t%ok =w cultw %op, 4
\tjnz %ok, @jt, @def
@jt
\tjmptab %op, @c0, @c1, @c2, @c3
@c0
\t%s0 =w add %v0, %v1
\t%s1 =w add %v2, %v3
\t%s2 =w add %v4, %v5
\t%s3 =w add %v6, %v7
\t%s4 =w add %s0, %s1
\t%s5 =w add %s2, %s3
\t%r0 =w add %s4, %s5
\tjmp @end
@c1
\t%t0 =w add %v8, %v9
\t%t1 =w add %v10, %v11
\t%t2 =w add %v12, %v13
\t%t3 =w add %v14, %v15
\t%t4 =w add %t0, %t1
\t%t5 =w add %t2, %t3
\t%r1 =w add %t4, %t5
\tjmp @end
@c2
\t%u0 =w add %v0, %v15
\t%r2 =w add %u0, %v7
\tjmp @end
@c3
\t%w0 =w sub %v14, %v3
\t%r3 =w add %w0, %v11
\tjmp @end
@def
\t%rd =w copy 0
\tjmp @end
@end
\t%res =w phi @c0 %r0, @c1 %r1, @c2 %r2, @c3 %r3, @def %rd
\tret %res
}
"""

_CONST_FOLD_IL = """
export function w $const_jt(w %x) {
@start
\tjmptab 2, @c0, @c1, @c2
@c0
\tret 10
@c1
\tret 20
@c2
\t%r =w add %x, 30
\tret %r
}
"""


def test_jmptab_il_text_roundtrip():
    for src in (_DISPATCH_IL, _HIGH_PRESSURE_IL, _CONST_FOLD_IL):
        recs1 = list(parse.parse_records(io.StringIO(src), 'jt.ssa'))
        rendered = il.render(recs1)
        recs2 = list(parse.parse_records(io.StringIO(rendered), 'jt2.ssa'))
        assert recs1 == recs2
        assert 'jmptab ' in rendered


@pytest.mark.parametrize(
    ('mk_target', 'arch', 'is_macho'),
    [
        (amd64_targ.t_amd64_sysv, Arch.AMD64, False),
        (amd64_targ.t_amd64_apple, Arch.AMD64, True),
        (arm64_targ.t_arm64, Arch.ARM64, False),
        (arm64_targ.t_arm64_apple, Arch.ARM64, True),
    ],
)
def test_jmptab_compile_all_targets_with_verify_analyses(mk_target, arch, is_macho):
    src = _DISPATCH_IL + '\n' + _HIGH_PRESSURE_IL + '\n' + _CONST_FOLD_IL
    recs = list(parse.parse_records(io.StringIO(src), 'jt_all.ssa'))

    opts = CompileOptions(verify_analyses=True)
    out = io.StringIO()
    Driver(mk_target(), out, options=opts).build(recs, 'jt_all.ssa')
    asm_text = out.getvalue()
    if arch is Arch.AMD64:
        assert 'leaq ' in asm_text
        assert 'jmpq *' in asm_text
        assert '.long ' in asm_text
    else:
        assert '\tadr\tx' in asm_text
        assert '\tbr\tx' in asm_text
        assert '.word ' in asm_text

    target_bin = mk_target()
    aout = AsmOut(arch)
    drv_bin = Driver(target_bin, None, asm=aout, options=opts)
    drv_bin.build(recs, 'jt_all.ssa')
    mod = aout.finish(target_bin, drv_bin.emit_state, options=opts)

    # Jump tables live in .text as local PC-relative deltas: zero relocations required!
    for sec in mod.sections:
        assert len(sec.relocations) == 0

    obj = MachoWriter(arch).write(mod) if is_macho else ElfWriter(arch).write(mod)
    assert len(obj) > 64


@pytest.mark.skipif(
    not (getattr(sys, 'platform') == 'linux' and platform.machine() in ('x86_64', 'amd64')),
    reason='native amd64 execution test requires Linux amd64',
)
def test_jmptab_native_amd64_execution(tmp_path):
    cc = shutil.which('gcc') or shutil.which('cc')
    if cc is None:
        pytest.skip('no host C compiler available to link test harness')

    src = _DISPATCH_IL + '\n' + _HIGH_PRESSURE_IL + '\n' + _CONST_FOLD_IL
    recs = list(parse.parse_records(io.StringIO(src), 'jt_exec.ssa'))
    target = amd64_targ.t_amd64_sysv()
    opts = CompileOptions(verify_analyses=True)
    aout = AsmOut(Arch.AMD64)
    drv = Driver(target, None, asm=aout, options=opts)
    drv.build(recs, 'jt_exec.ssa')
    obj_path = os.path.join(str(tmp_path), 'jt.o')
    with open(obj_path, 'wb') as f:
        f.write(ElfWriter(Arch.AMD64).write(aout.finish(target, drv.emit_state, options=opts)))

    harness_c = """
    #include <stdio.h>
    int dispatch(int op, int x);
    int high_pressure(int op, int a, int b, int c, int d, int e);
    int const_jt(int x);
    int main(void) {
        if (dispatch(0, 5) != 15) return 1;
        if (dispatch(1, 5) != 15) return 2;
        if (dispatch(2, 5) != -2) return 3;
        if (dispatch(3, 5) != 15) return 4;
        if (dispatch(4, 5) != (5 ^ 42)) return 5;
        if (dispatch(5, 5) != -1) return 6;
        if (dispatch(99, 5) != -1) return 7;
        if (dispatch(-1, 5) != -1) return 8;
        if (const_jt(12) != 42) return 9;
        /* Verify high-pressure spilling across jmptab preserves all 16 live values. */
        int a = 1, b = 2, c = 3, d = 4, e = 5;
        int v0 = a + 1, v1 = b + 2, v2 = c + 3, v3 = d + 4, v4 = e + 5;
        int v5 = v0 + v1, v6 = v1 + v2, v7 = v2 + v3, v8 = v3 + v4, v9 = v4 + v0;
        int v10 = v5 + v6, v11 = v6 + v7, v12 = v7 + v8, v13 = v8 + v9, v14 = v9 + v5;
        int v15 = v10 + v11;
        if (high_pressure(0, a, b, c, d, e) != (v0 + v1 + v2 + v3 + v4 + v5 + v6 + v7)) return 10;
        if (high_pressure(1, a, b, c, d, e) != (v8 + v9 + v10 + v11 + v12 + v13 + v14 + v15)) return 11;
        if (high_pressure(2, a, b, c, d, e) != (v0 + v15 + v7)) return 12;
        if (high_pressure(3, a, b, c, d, e) != (v14 - v3 + v11)) return 13;
        if (high_pressure(4, a, b, c, d, e) != 0) return 14;
        return 0;
    }
    """
    c_path = os.path.join(str(tmp_path), 'main.c')
    exe_path = os.path.join(str(tmp_path), 'jt_test')
    with open(c_path, 'w') as f:
        f.write(harness_c)

    subprocess.run([cc, '-fPIE', '-pie', c_path, obj_path, '-o', exe_path], check=True)
    os.chmod(exe_path, os.stat(exe_path).st_mode | stat.S_IXUSR)
    res = subprocess.run([exe_path], check=False, timeout=10)
    assert res.returncode == 0


def test_jmptab_arm64_text_matches_asmemit_and_executes_under_qemu(tmp_path):
    """
    ARM64 `jmptab` must lower through regalloc (`O.jtaddr`), match between text and direct binary emitters, and
    preserve all live registers (including allocatable `w16`/`x16`) across the jump table dispatch.
    """

    from ...asm.dialects import AsmDialect
    from ...asm.linking import Arm64Linker
    from ...asm.linking import link_module
    from ...asm.text.parsing import assemble_text

    src = _DISPATCH_IL + '\n' + _HIGH_PRESSURE_IL + '\n' + _CONST_FOLD_IL
    for mk_target, dialect in (
        (lambda: arm64_targ.t_arm64(lse=False), AsmDialect.ELF),
        (arm64_targ.t_arm64_apple, AsmDialect.MACHO),
    ):
        recs = list(parse.parse_records(io.StringIO(src), 'jt_arm64.ssa'))
        t_txt = mk_target()
        sio = io.StringIO()
        drv_t = Driver(t_txt, sio, options=CompileOptions(verify_analyses=True))
        drv_t.build(recs, 'jt_arm64.ssa')
        by_text = assemble_text(sio.getvalue(), Arch.ARM64, dialect=dialect)

        t_asm = mk_target()
        aout = AsmOut(Arch.ARM64)
        drv_a = Driver(t_asm, None, asm=aout, options=CompileOptions(verify_analyses=True))
        drv_a.build(recs, 'jt_arm64.ssa')
        by_asm = aout.finish(t_asm, drv_a.emit_state, options=CompileOptions(verify_analyses=True))

        wt = link_module(Arm64Linker(), by_text, base=0x400000)
        wa = link_module(Arm64Linker(), by_asm, base=0x400000)
        assert wa.data == wt.data

    qemu = shutil.which('qemu-aarch64')
    ld = shutil.which('aarch64-linux-gnu-ld')
    if qemu is None or ld is None or getattr(sys, 'platform') != 'linux':
        return

    # Execute high-pressure ARM64 jmptab natively via qemu-aarch64 (no cross-libc required).
    a, b, c, d, e = 1, 2, 3, 4, 5
    v0, v1, v2, v3, v4 = a + 1, b + 2, c + 3, d + 4, e + 5
    v5, v6, v7, v8, v9 = v0 + v1, v1 + v2, v2 + v3, v3 + v4, v4 + v0
    v10, v11, v12, v13, v14 = v5 + v6, v6 + v7, v7 + v8, v8 + v9, v9 + v5
    v15 = v10 + v11
    exp0 = v0 + v1 + v2 + v3 + v4 + v5 + v6 + v7
    exp1 = v8 + v9 + v10 + v11 + v12 + v13 + v14 + v15
    exp2 = v0 + v15 + v7
    exp3 = v14 - v3 + v11
    driver_il = src + f"""
export function w $check_all() {{
@start
\t%r0 =w call $dispatch(w 0, w 5)
\t%c0 =w cnew %r0, 15
\tjnz %c0, @fail1, @ok1
@ok1
\t%r1 =w call $dispatch(w 4, w 5)
\t%c1 =w cnew %r1, 47
\tjnz %c1, @fail2, @ok2
@ok2
\t%r2 =w call $high_pressure(w 0, w 1, w 2, w 3, w 4, w 5)
\t%c2 =w cnew %r2, {exp0}
\tjnz %c2, @fail3, @ok3
@ok3
\t%r3 =w call $high_pressure(w 1, w 1, w 2, w 3, w 4, w 5)
\t%c3 =w cnew %r3, {exp1}
\tjnz %c3, @fail4, @ok4
@ok4
\t%r4 =w call $high_pressure(w 2, w 1, w 2, w 3, w 4, w 5)
\t%c4 =w cnew %r4, {exp2}
\tjnz %c4, @fail5, @ok5
@ok5
\t%r5 =w call $high_pressure(w 3, w 1, w 2, w 3, w 4, w 5)
\t%c5 =w cnew %r5, {exp3}
\tjnz %c5, @fail6, @ok6
@ok6
\t%r6 =w call $const_jt(w 12)
\t%c6 =w cnew %r6, 42
\tjnz %c6, @fail7, @ok7
@ok7
\tret 0
@fail1
\tret 1
@fail2
\tret 2
@fail3
\tret 3
@fail4
\tret 4
@fail5
\tret 5
@fail6
\tret 6
@fail7
\tret 7
}}
"""
    target = arm64_targ.t_arm64(lse=False)
    aout = AsmOut(Arch.ARM64)
    drv = Driver(target, None, asm=aout, options=CompileOptions(verify_analyses=True))
    drv.parse(io.StringIO(driver_il), 'jt_qemu.ssa')
    qbe_o = os.path.join(str(tmp_path), 'jt_qbe.o')
    with open(qbe_o, 'wb') as f:
        f.write(ElfWriter(Arch.ARM64).write(aout.finish(target, drv.emit_state)))
    stub = assemble_text(
        '.text\n.globl _start\n_start:\n\tbl check_all\n\tmov x8, #93\n\t.word 0xd4000001\n',
        Arch.ARM64,
    )
    stub_o = os.path.join(str(tmp_path), 'jt_stub.o')
    with open(stub_o, 'wb') as f:
        f.write(ElfWriter(Arch.ARM64).write(stub))
    exe_path = os.path.join(str(tmp_path), 'jt_arm64')
    subprocess.run([ld, stub_o, qbe_o, '-o', exe_path, '-e', '_start'], check=True)
    res = subprocess.run([qemu, exe_path], check=False, timeout=10)
    assert res.returncode == 0
