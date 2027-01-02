"""
End-to-end tests for Phase 2.2 QBE loop auto-vectorization (`paal/qbe/opt/vect.py`), porting the `x/vect` test
corpus (`t2.ssa`, `harness.c`, `bench.ssa`) with dual-path (`emitfn` vs `asmemitfn`) byte-identity checks,
live native amd64 JIT differential execution, and live `qemu-aarch64` differential execution.
"""
import contextlib
import ctypes as ct
import io
import math
import re
import typing as ta

import pytest

from ...asm.arches import Arch
from ...asm.dialects import AsmDialect
from ...asm.linking import Amd64Linker
from ...asm.linking import Arm64Linker
from ...asm.linking import link_module
from ...asm.objfmts.elf.writing import ElfWriter
from ...asm.tests.tools.jit import map_executable
from ...asm.tests.tools.qemu import have_arm64_runner
from ...asm.tests.tools.qemu import link_elf_and_run_arm64
from ...asm.text.parsing import assemble_text
from ...targets import CPU_CAP_AMD64_AVX2
from ...targets import host_cpu_caps
from ..arch.amd64 import targ as amd64_targ
from ..arch.arm64 import targ as arm64_targ
from ..arch.rv64 import targ as rv64_targ
from ..driver import Driver
from ..emit.asm import AsmOut
from ..ir.check import nn
from ..ir.options import CompileOptions
from ..ir.options import DebugFlags
from ..main import main as qbe_main
from . import harness


##


_BINARY_TARGETS: ta.Mapping[str, tuple[ta.Callable[[], ta.Any], Arch, AsmDialect]] = frozendict({
    'amd64_sysv': (amd64_targ.t_amd64_sysv, Arch.AMD64, AsmDialect.ELF),
    'amd64_apple': (amd64_targ.t_amd64_apple, Arch.AMD64, AsmDialect.MACHO),
    'amd64_sysv_avx2': (lambda: amd64_targ.t_amd64_sysv(avx2=True), Arch.AMD64, AsmDialect.ELF),
    'amd64_apple_avx2': (lambda: amd64_targ.t_amd64_apple(avx2=True), Arch.AMD64, AsmDialect.MACHO),
    'arm64': (arm64_targ.t_arm64, Arch.ARM64, AsmDialect.ELF),
    'arm64_apple': (arm64_targ.t_arm64_apple, Arch.ARM64, AsmDialect.MACHO),
})


def _make_press2_il() -> str:
    """9. 34 simultaneous loads: spills KV vectors even on arm64 (31 V regs)."""

    lines = [
        'export function l $press2(l %a, l %n) {',
        '@start',
        '\tjmp @loop',
        '@loop',
        '\t%i =l phi @start 0, @loop %i1',
        '\t%s =l phi @start 0, @loop %s1',
        '\t%off =l shl %i, 3',
        '\t%p =l add %a, %off',
    ]
    for k in range(34):
        lines.append(f'\t%q{k} =l add %p, {k * 8}')
        lines.append(f'\t%x{k} =l loadl %q{k}')
    lines.append('\t%t0 =l add %x0, %x1')
    for k in range(2, 34):
        lines.append(f'\t%t{k - 1} =l add %t{k - 2}, %x{k}')
    lines.append('\t%u0 =l and %x0, %t32')
    for k in range(1, 34):
        lines.append(f'\t%w{k} =l and %x{k}, %t32')
        lines.append(f'\t%u{k} =l xor %u{k - 1}, %w{k}')
    lines.extend([
        '\t%s1 =l add %s, %u33',
        '\t%i1 =l add %i, 1',
        '\t%cmp =w csltl %i1, %n',
        '\tjnz %cmp, @loop, @end',
        '@end',
        '\tret %s1',
        '}',
    ])
    return '\n'.join(lines) + '\n'


T2_IL = """
# 1. c[i] = a[i]*b[i] + k  (double, three arrays)
export function $fma(l %a, l %b, l %c, l %n, d %k) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%x =d loadd %pa
\t%pb =l add %b, %off
\t%y =d loadd %pb
\t%m =d mul %x, %y
\t%r =d add %m, %k
\t%pc =l add %c, %off
\tstored %r, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

# 2. s += a[i] ^ b[i]  (long reduction)
export function l $xorsum(l %a, l %b, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%s =l phi @start 7, @loop %s1
\t%off =l mul %i, 8
\t%pa =l add %a, %off
\t%x =l loadl %pa
\t%pb =l add %b, %off
\t%y =l loadl %pb
\t%m =l xor %x, %y
\t%s1 =l add %s, %m
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret %s1
}

# 3. y[i] = y[i] + a*x[i]  (in place, exit on !=, start at %lo)
export function $axpy(l %x, l %y, l %lo, l %hi, d %a) {
@start
\tjmp @loop
@loop
\t%i =l phi @start %lo, @loop %i1
\t%off =l shl %i, 3
\t%px =l add %x, %off
\t%vx =d loadd %px
\t%py =l add %y, %off
\t%vy =d loadd %py
\t%m =d mul %a, %vx
\t%r =d add %vy, %m
\tstored %r, %py
\t%i1 =l add %i, 1
\t%cmp =w cnel %i1, %hi
\tjnz %cmp, @loop, @end
@end
\tret
}

# 4. c[i] = ((a[i] + b[i]) - k) & m | (a[i] ^ 3), exit test inverted, unsigned
export function $imix(l %a, l %b, l %c, l %n, l %k, l %m) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%x =l loadl %pa
\t%pb =l add %b, %off
\t%y =l loadl %pb
\t%t0 =l add %x, %y
\t%t1 =l sub %t0, %k
\t%t2 =l and %t1, %m
\t%t3 =l xor %x, 3
\t%t4 =l or %t2, %t3
\t%pc =l add %c, %off
\tstorel %t4, %pc
\t%i1 =l add %i, 1
\t%cmp =w cugel %i1, %n
\tjnz %cmp, @end, @loop
@end
\tret
}

# 5. s += a[i]*b[i]  (double reduction: needs vectorize_fast_math)
export function d $dot(l %a, l %b, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%s =d phi @start d_0, @loop %s1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%x =d loadd %pa
\t%pb =l add %b, %off
\t%y =d loadd %pb
\t%m =d mul %x, %y
\t%s1 =d add %s, %m
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret %s1
}

# 6. pointer-bumping form: *q++ = *p++ - *q
export function $bump(l %p, l %q, l %n) {
@start
\tjmp @loop
@loop
\t%pp =l phi @start %p, @loop %pp1
\t%qq =l phi @start %q, @loop %qq1
\t%i =l phi @start 0, @loop %i1
\t%x =l loadl %pp
\t%y =l loadl %qq
\t%d =l sub %x, %y
\tstorel %d, %qq
\t%pp1 =l add %pp, 8
\t%qq1 =l add %qq, 8
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

# 7. 16 invariants: forces vector register spills
export function $press(l %a, l %c, l %n, d %k0, d %k1, d %k2, d %k3, d %k4, d %k5, d %k6, d %k7) {
@start
\t%k8 =d add %k0, %k1
\t%k9 =d add %k2, %k3
\t%ka =d add %k4, %k5
\t%kb =d add %k6, %k7
\t%kc =d mul %k0, %k7
\t%kd =d mul %k1, %k6
\t%ke =d mul %k2, %k5
\t%kf =d mul %k3, %k4
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%x =d loadd %pa
\t%t0 =d mul %x, %k0
\t%t1 =d add %t0, %k1
\t%t2 =d mul %t1, %k2
\t%t3 =d sub %t2, %k3
\t%t4 =d mul %t3, %k4
\t%t5 =d add %t4, %k5
\t%t6 =d div %t5, %k6
\t%t7 =d sub %k7, %t6
\t%t8 =d mul %t7, %k8
\t%t9 =d add %t8, %k9
\t%ta =d mul %t9, %ka
\t%tb0 =d add %ta, %x
\t%tb =d sub %tb0, %kb
\t%tc =d mul %tb, %kc
\t%td =d add %tc, %kd
\t%te =d div %ke, %td
\t%tf =d add %te, %kf
\t%pc =l add %c, %off
\tstored %tf, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

# 8. not vectorizable: 64-bit integer multiply has no baseline SIMD form
export function $imul(l %a, l %c, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%x =l loadl %pa
\t%t =l mul %x, %x
\t%pc =l add %c, %off
\tstorel %t, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}
""" + _make_press2_il()


BENCH_IL = """
export function $fma_strip64(l %a, l %b, l %c, l %n, d %k) {
@start
\tjmp @outer
@outer
\t%i0 =l phi @start 0, @next %i1
\t%left =l sub %n, %i0
\t%c0 =w csltl %left, 64
\tjnz %c0, @pre, @full
@full
\tjmp @pre
@pre
\t%len =l phi @outer %left, @full 64
\t%lim =l add %i0, %len
\tjmp @inner
@inner
\t%i =l phi @pre %i0, @inner %i1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%x =d loadd %pa
\t%pb =l add %b, %off
\t%y =d loadd %pb
\t%m =d mul %x, %y
\t%r =d add %m, %k
\t%pc =l add %c, %off
\tstored %r, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %lim
\tjnz %cmp, @inner, @next
@next
\t%more =w csltl %i1, %n
\tjnz %more, @outer, @end
@end
\tret
}

export function l $sum_poll64(l %a, l %b, l %n, l %sink) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @cont %i1
\t%cnt =l phi @start 64, @cont %cnt2
\t%s =l phi @start 0, @cont %s1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%x =l loadl %pa
\t%pb =l add %b, %off
\t%y =l loadl %pb
\t%m =l xor %x, %y
\t%s1 =l add %s, %m
\t%i1 =l add %i, 1
\t%cnt1 =l sub %cnt, 1
\tjnz %cnt1, @cont, @poll
@poll
\tstorel %i1, %sink
\tjmp @cont
@cont
\t%cnt2 =l phi @loop %cnt1, @poll 64
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret %s1
}

export function l $sum_strip64(l %a, l %b, l %n) {
@start
\tjmp @outer
@outer
\t%i0 =l phi @start 0, @next %i1
\t%s0 =l phi @start 0, @next %s1
\t%left =l sub %n, %i0
\t%c0 =w csltl %left, 64
\tjnz %c0, @pre, @full
@full
\tjmp @pre
@pre
\t%len =l phi @outer %left, @full 64
\t%lim =l add %i0, %len
\tjmp @inner
@inner
\t%i =l phi @pre %i0, @inner %i1
\t%s =l phi @pre %s0, @inner %s1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%x =l loadl %pa
\t%pb =l add %b, %off
\t%y =l loadl %pb
\t%m =l xor %x, %y
\t%s1 =l add %s, %m
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %lim
\tjnz %cmp, @inner, @next
@next
\t%more =w csltl %i1, %n
\tjnz %more, @outer, @end
@end
\tret %s1
}
"""


NARROW_IL = """
export function $fma_f32(l %a, l %b, l %c, l %n, s %k) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 2
\t%pa =l add %a, %off
\t%x =s loads %pa
\t%pb =l add %b, %off
\t%y =s loads %pb
\t%m =s mul %x, %y
\t%r =s add %m, %k
\t%pc =l add %c, %off
\tstores %r, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function s $dot_f32(l %a, l %b, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%s =s phi @start s_0.0, @loop %s1
\t%off =l shl %i, 2
\t%pa =l add %a, %off
\t%x =s loads %pa
\t%pb =l add %b, %off
\t%y =s loads %pb
\t%m =s mul %x, %y
\t%s1 =s add %s, %m
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret %s1
}

export function $mix_i32(l %a, l %b, l %c, l %n, w %k) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 2
\t%pa =l add %a, %off
\t%x =w loadsw %pa
\t%pb =l add %b, %off
\t%y =w loaduw %pb
\t%t0 =w add %x, %y
\t%t1 =w sub %k, %t0
\t%t2 =w xor %t1, 13
\t%pc =l add %c, %off
\tstorew %t2, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function w $red_i32(l %a, l %b, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%sa =w phi @start 5, @loop %sa1
\t%sx =w phi @start 17, @loop %sx1
\t%sn =w phi @start -1, @loop %sn1
\t%so =w phi @start 0, @loop %so1
\t%off =l shl %i, 2
\t%pa =l add %a, %off
\t%x =w loadw %pa
\t%pb =l add %b, %off
\t%y =w loadw %pb
\t%sa1 =w add %sa, %x
\t%sx1 =w xor %sx, %y
\t%sn1 =w and %sn, %x
\t%so1 =w or %so, %y
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\t%r0 =w add %sa1, %sx1
\t%r1 =w xor %sn1, %so1
\t%r2 =w add %r0, %r1
\tret %r2
}

export function w $dot_i32(l %a, l %b, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%s =w phi @start 0, @loop %s1
\t%off =l shl %i, 2
\t%pa =l add %a, %off
\t%x =w loadsw %pa
\t%pb =l add %b, %off
\t%y =w loadsw %pb
\t%m =w mul %x, %y
\t%s1 =w add %s, %m
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret %s1
}

export function $mix_u8(l %a, l %b, l %c, l %n, w %k) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%pa =l add %a, %i
\t%x =w loadub %pa
\t%pb =l add %b, %i
\t%y =w loadub %pb
\t%t0 =w add %x, %y
\t%t1 =w sub %k, %t0
\t%t2 =w xor %t1, 90
\t%pc =l add %c, %i
\tstoreb %t2, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function w $red_u8(l %a, l %b, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%sa =w phi @start 3, @loop %sa2
\t%sx =w phi @start 11, @loop %sx2
\t%sn =w phi @start 255, @loop %sn2
\t%so =w phi @start 0, @loop %so2
\t%pa =l add %a, %i
\t%x =w loadub %pa
\t%pb =l add %b, %i
\t%y =w loadub %pb
\t%sa1 =w add %sa, %x
\t%sa2 =w extub %sa1
\t%sx1 =w xor %sx, %y
\t%sx2 =w extub %sx1
\t%sn1 =w and %sn, %x
\t%sn2 =w extub %sn1
\t%so1 =w or %so, %y
\t%so2 =w extub %so1
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\t%s1 =w shl %sx2, 8
\t%s2 =w shl %sn2, 16
\t%s3 =w shl %so2, 24
\t%o0 =w or %sa2, %s1
\t%o1 =w or %o0, %s2
\t%o2 =w or %o1, %s3
\tret %o2
}

export function w $red_i8(l %a, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%s =w phi @start -5, @loop %s2
\t%pa =l add %a, %i
\t%x =w loadsb %pa
\t%s1 =w add %s, %x
\t%s2 =w extsb %s1
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret %s2
}
"""


def _rename_funcs(il: str, suffix: str) -> str:
    return re.sub(r'(export function(?: [wlsd])? \$)([A-Za-z0-9_]+)(\()', rf'\1\2{suffix}\3', il)


def _compile_il_text(
        il: str,
        target_name: str,
        *,
        options: CompileOptions,
) -> str:
    if target_name == 'amd64_win':
        target = amd64_targ.t_amd64_win()
    elif target_name == 'rv64':
        target = rv64_targ.t_rv64()
    else:
        target = _BINARY_TARGETS[target_name][0]()
    out = io.StringIO()
    drv = Driver(target, out, options=options)
    drv.parse(io.StringIO(il), '-')
    nn(target.emitfin)(target, drv.emit_state, out)
    return out.getvalue()


def _compile_il_asm(
        il: str,
        target_name: str,
        *,
        options: CompileOptions,
):
    t_fn, arch, _ = _BINARY_TARGETS[target_name]
    target = t_fn()
    asm_out = AsmOut(arch)
    drv = Driver(target, None, asm=asm_out, options=options)
    drv.parse(io.StringIO(il), '-')
    return asm_out.finish(target, drv.emit_state)


def _vect_debug_lines(il: str, target, *, options: CompileOptions) -> list[str]:
    buf = io.StringIO()
    drv = Driver(target, buf, dbg=True, options=options, debug=DebugFlags(vect=True))
    cap = io.StringIO()
    with contextlib.redirect_stderr(cap):
        drv.parse(io.StringIO(il), '-')
    return [line for line in cap.getvalue().splitlines() if line.startswith('vect:')]


##
# 1. Vectorization diagnostics, legality/rejection checks, and CLI flags.


def test_vect_diagnostics_t2_strict_and_fast_math():
    target = amd64_targ.t_amd64_sysv()
    strict = _vect_debug_lines(T2_IL, target, options=CompileOptions(vectorize=True, vectorize_fast_math=False))
    assert strict == [
        'vect: @loop vectorized, VF=2, 2 runtime check(s), 1 splat(s)',  # fma
        'vect: @loop vectorized, VF=2, 0 runtime check(s), 1 splat(s)',  # xorsum
        'vect: @loop vectorized, VF=2, 1 runtime check(s), 1 splat(s)',  # axpy
        'vect: @loop vectorized, VF=2, 2 runtime check(s), 3 splat(s)',  # imix
        'vect: @loop not vectorized: phi is neither an induction nor a reduction',  # dot
        'vect: @loop vectorized, VF=2, 1 runtime check(s), 0 splat(s)',  # bump
        'vect: @loop vectorized, VF=2, 1 runtime check(s), 16 splat(s)',  # press
        'vect: @loop not vectorized: operation or operand cannot be widened',  # imul
        'vect: @loop vectorized, VF=2, 0 runtime check(s), 1 splat(s)',  # press2
    ]

    fast = _vect_debug_lines(T2_IL, target, options=CompileOptions(vectorize=True, vectorize_fast_math=True))
    assert fast[4] == 'vect: @loop vectorized, VF=2, 0 runtime check(s), 1 splat(s)'  # dot vectorized!
    assert fast[7] == 'vect: @loop not vectorized: operation or operand cannot be widened'  # imul still rejected


def test_vect_diagnostics_stripmined_vs_polled():
    target = amd64_targ.t_amd64_sysv()
    lines = _vect_debug_lines(BENCH_IL, target, options=CompileOptions(vectorize=True))
    assert 'vect: @inner vectorized, VF=2, 2 runtime check(s), 1 splat(s)' in lines
    assert 'vect: @inner vectorized, VF=2, 0 runtime check(s), 1 splat(s)' in lines
    assert any('@loop not vectorized: loop has several blocks' in l for l in lines)


def test_vect_rejects_illegal_loops_and_respects_flags():
    il_rejects = """
export function $bad_stride(l %a, l %c, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 4
\t%pa =l add %a, %off
\t%x =l loadl %pa
\t%pc =l add %c, %off
\tstorel %x, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $bad_i16_shr(l %a, l %c, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 1
\t%pa =l add %a, %off
\t%x =w loadsh %pa
\t%y =w shr %x, 3
\t%pc =l add %c, %off
\tstoreh %y, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $mixed_width(l %a, l %c, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off4 =l shl %i, 2
\t%off8 =l shl %i, 3
\t%pa =l add %a, %off4
\t%x =w loadsw %pa
\t%pc =l add %c, %off8
\tstorel %i, %pc
\tstorew %x, %pa
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function w $widening_u8_red(l %a, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%s =w phi @start 0, @loop %s1
\t%pa =l add %a, %i
\t%x =w loadub %pa
\t%s1 =w add %s, %x
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret %s1
}

export function $non_unit_iv(l %a, l %c, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%x =l loadl %pa
\t%pc =l add %c, %off
\tstorel %x, %pc
\t%i1 =l add %i, 2
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}
"""
    lines = _vect_debug_lines(il_rejects, amd64_targ.t_amd64_sysv(), options=CompileOptions(vectorize=True))
    assert lines == [
        'vect: @loop not vectorized: load is not a consecutive 64/32/16/8-bit load',
        'vect: @loop vectorized, VF=4, 1 runtime check(s), 0 splat(s)',  # i16 shr promoted to 32-bit lanes
        'vect: @loop not vectorized: store is not a consecutive 64/32/16/8-bit store',  # storing IV %i
        'vect: @loop vectorized, VF=4, 0 runtime check(s), 1 splat(s)',  # widening u8->i32 reduction
        'vect: @loop not vectorized: load is not a consecutive 64/32/16/8-bit load',  # stride 16 != 8
    ]

    # rv64 has vbytes == 0 -> no vectorization
    assert _vect_debug_lines(T2_IL, rv64_targ.t_rv64(), options=CompileOptions(vectorize=True)) == []

    # Default vectorize=False and fast=True produce zero vector instructions.
    asm_off = _compile_il_text(T2_IL, 'amd64_sysv', options=CompileOptions(vectorize=False))
    assert 'mulpd' not in asm_off and 'paddq' not in asm_off
    asm_fast = _compile_il_text(T2_IL, 'amd64_sysv', options=CompileOptions(fast=True, vectorize=True))
    assert 'mulpd' not in asm_fast and 'paddq' not in asm_fast


def test_vect_diagnostics_narrow_and_avx2():
    # Baseline amd64 SSE2 (vbytes=16, has_vmulw=False): dot_i32 rejected, dot_f32 only under fast-math.
    sse_strict = _vect_debug_lines(
        NARROW_IL, amd64_targ.t_amd64_sysv(), options=CompileOptions(vectorize=True, vectorize_fast_math=False),
    )
    assert sse_strict == [
        'vect: @loop vectorized, VF=4, 2 runtime check(s), 1 splat(s)',   # fma_f32
        'vect: @loop not vectorized: phi is neither an induction nor a reduction',  # dot_f32
        'vect: @loop vectorized, VF=4, 2 runtime check(s), 2 splat(s)',   # mix_i32
        'vect: @loop vectorized, VF=4, 0 runtime check(s), 2 splat(s)',   # red_i32
        'vect: @loop not vectorized: operation or operand cannot be widened',  # dot_i32 (no SSE4.1 pmulld)
        'vect: @loop vectorized, VF=16, 2 runtime check(s), 2 splat(s)',  # mix_u8
        'vect: @loop vectorized, VF=16, 0 runtime check(s), 2 splat(s)',  # red_u8
        'vect: @loop vectorized, VF=16, 0 runtime check(s), 1 splat(s)',  # red_i8
    ]

    # AVX2 (vbytes=32, has_vmulw=True) + fast-math: VF doubles (8 for 32-bit, 32 for 8-bit) and dot_i32 vectorizes!
    avx_fast = _vect_debug_lines(
        NARROW_IL,
        amd64_targ.t_amd64_sysv(avx2=True),
        options=CompileOptions(vectorize=True, vectorize_fast_math=True),
    )
    assert avx_fast == [
        'vect: @loop vectorized, VF=8, 2 runtime check(s), 1 splat(s)',   # fma_f32
        'vect: @loop vectorized, VF=8, 0 runtime check(s), 1 splat(s)',   # dot_f32
        'vect: @loop vectorized, VF=8, 2 runtime check(s), 2 splat(s)',   # mix_i32
        'vect: @loop vectorized, VF=8, 0 runtime check(s), 2 splat(s)',   # red_i32
        'vect: @loop vectorized, VF=8, 0 runtime check(s), 1 splat(s)',   # dot_i32
        'vect: @loop vectorized, VF=32, 2 runtime check(s), 2 splat(s)',  # mix_u8
        'vect: @loop vectorized, VF=32, 0 runtime check(s), 2 splat(s)',  # red_u8
        'vect: @loop vectorized, VF=32, 0 runtime check(s), 1 splat(s)',  # red_i8
    ]

    # ARM64 NEON (vbytes=16, has_vmulw=True) + fast-math: VF=4/16 and dot_i32 vectorizes!
    arm_fast = _vect_debug_lines(
        NARROW_IL, arm64_targ.t_arm64(), options=CompileOptions(vectorize=True, vectorize_fast_math=True),
    )
    assert arm_fast[1] == 'vect: @loop vectorized, VF=4, 0 runtime check(s), 1 splat(s)'
    assert arm_fast[4] == 'vect: @loop vectorized, VF=4, 0 runtime check(s), 1 splat(s)'
    assert arm_fast[5] == 'vect: @loop vectorized, VF=16, 2 runtime check(s), 2 splat(s)'


def test_qbe_cli_vectorize_flags(tmp_path):
    in_path = tmp_path / 't2.ssa'
    out_strict = tmp_path / 'strict.s'
    out_fast = tmp_path / 'fast.s'
    out_avx2 = tmp_path / 'avx2.s'
    in_path.write_text(T2_IL)

    assert qbe_main(['-t', 'amd64_sysv', '--vectorize', '-o', str(out_strict), str(in_path)]) == 0
    s_strict = out_strict.read_text()
    assert 'mulpd' in s_strict and 'paddq' in s_strict
    assert 'movhlps' not in s_strict  # dot not vectorized without --vectorize-fast-math

    assert qbe_main([
        '-t', 'amd64_sysv', '--vectorize', '--vectorize-fast-math', '-o', str(out_fast), str(in_path),
    ]) == 0
    assert 'movhlps' in out_fast.read_text()

    assert qbe_main([
        '-t', 'amd64_sysv', '--vectorize', '--vectorize-fast-math', '--avx2', '-o', str(out_avx2), str(in_path),
    ]) == 0
    s_avx2 = out_avx2.read_text()
    assert 'vmulpd' in s_avx2 and 'vpaddq' in s_avx2 and 'vzeroupper' in s_avx2


##
# 2. Dual-path (emitfn vs asmemitfn) byte-for-byte parity on t2.ssa, bench.ssa, & narrow loops across all targets.


@pytest.mark.parametrize('target', sorted(_BINARY_TARGETS))
@pytest.mark.parametrize('fast_math', [False, True])
@pytest.mark.parametrize('textonly', [False, True])
def test_dual_path_t2_and_bench_parity(target, fast_math, textonly):
    _, arch, dialect = _BINARY_TARGETS[target]
    opts = CompileOptions(vectorize=True, vectorize_fast_math=fast_math, textonly=textonly)
    il_src = T2_IL + '\n' + BENCH_IL + '\n' + NARROW_IL
    asm_text = _compile_il_text(il_src, target, options=opts)
    mod_text = assemble_text(asm_text, arch, dialect=dialect)
    mod_direct = _compile_il_asm(il_src, target, options=opts)
    linker_cls = Amd64Linker if arch is Arch.AMD64 else Arm64Linker
    img_text = link_module(linker_cls(), mod_text, base=0x400000)
    img_direct = link_module(linker_cls(), mod_direct, base=0x400000)
    assert img_direct.data == img_text.data
    for name, addr in img_direct.symbols.items():
        assert img_text.symbols.get(name) == addr, name


def test_amd64_win_t2_vectorized_text():
    asm = _compile_il_text(T2_IL, 'amd64_win', options=CompileOptions(vectorize=True, vectorize_fast_math=True))
    assert 'mulpd' in asm and 'paddq' in asm and 'movhlps' in asm and 'movups %xmm15' in asm


##
# 3. Live native amd64_sysv JIT differential test matrix (port of x/vect/qbe-vect-poc-tests/harness.c).


@pytest.mark.skipif(harness.native_target() != 'amd64_sysv', reason='native amd64_sysv JIT test')
@pytest.mark.parametrize('fast_math', [False, True])
@pytest.mark.parametrize('use_avx2', [False, True])
def test_live_jit_amd64_t2_differential_matrix(fast_math, use_avx2):
    if use_avx2 and not (host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2):
        pytest.skip('host CPU does not advertise AVX2')
    vec_opts = CompileOptions.for_jit(vectorize=True, vectorize_fast_math=fast_math)
    ref_opts = CompileOptions.for_jit(vectorize=False)

    # Compile vectorized functions and scalar *_ref functions into one linked module via direct AsmOut.
    target = amd64_targ.t_amd64_sysv(avx2=use_avx2)
    asm_out = AsmOut(Arch.AMD64)
    drv_vec = Driver(target, None, asm=asm_out, options=vec_opts)
    drv_vec.parse(io.StringIO(T2_IL + '\n' + BENCH_IL), '-')
    drv_ref = Driver(target, None, asm=asm_out, options=ref_opts, emit_state=drv_vec.emit_state)
    drv_ref.parse(io.StringIO(_rename_funcs(T2_IL + '\n' + BENCH_IL, '_ref')), '-')
    mod = asm_out.finish(target, drv_vec.emit_state)

    probe = link_module(Amd64Linker(), mod, base=0)
    exe = map_executable(bytes(len(probe.data)))
    try:
        image = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(image.data, 0)

        p = ct.c_void_p
        i64 = ct.c_int64
        f64 = ct.c_double
        fma = ct.CFUNCTYPE(None, p, p, p, i64, f64)(image.address_of('fma'))
        fma_ref = ct.CFUNCTYPE(None, p, p, p, i64, f64)(image.address_of('fma_ref'))
        xorsum = ct.CFUNCTYPE(i64, p, p, i64)(image.address_of('xorsum'))
        xorsum_ref = ct.CFUNCTYPE(i64, p, p, i64)(image.address_of('xorsum_ref'))
        axpy = ct.CFUNCTYPE(None, p, p, i64, i64, f64)(image.address_of('axpy'))
        axpy_ref = ct.CFUNCTYPE(None, p, p, i64, i64, f64)(image.address_of('axpy_ref'))
        imix = ct.CFUNCTYPE(None, p, p, p, i64, i64, i64)(image.address_of('imix'))
        imix_ref = ct.CFUNCTYPE(None, p, p, p, i64, i64, i64)(image.address_of('imix_ref'))
        dot = ct.CFUNCTYPE(f64, p, p, i64)(image.address_of('dot'))
        dot_ref = ct.CFUNCTYPE(f64, p, p, i64)(image.address_of('dot_ref'))
        bump = ct.CFUNCTYPE(None, p, p, i64)(image.address_of('bump'))
        bump_ref = ct.CFUNCTYPE(None, p, p, i64)(image.address_of('bump_ref'))
        press_t = ct.CFUNCTYPE(None, p, p, i64, f64, f64, f64, f64, f64, f64, f64, f64)
        press = press_t(image.address_of('press'))
        press_ref = press_t(image.address_of('press_ref'))
        imul = ct.CFUNCTYPE(None, p, p, i64)(image.address_of('imul'))
        imul_ref = ct.CFUNCTYPE(None, p, p, i64)(image.address_of('imul_ref'))
        press2 = ct.CFUNCTYPE(i64, p, i64)(image.address_of('press2'))
        press2_ref = ct.CFUNCTYPE(i64, p, i64)(image.address_of('press2_ref'))
        fma_s64 = ct.CFUNCTYPE(None, p, p, p, i64, f64)(image.address_of('fma_strip64'))
        fma_s64_ref = ct.CFUNCTYPE(None, p, p, p, i64, f64)(image.address_of('fma_strip64_ref'))
        sum_s64 = ct.CFUNCTYPE(i64, p, p, i64)(image.address_of('sum_strip64'))
        sum_s64_ref = ct.CFUNCTYPE(i64, p, p, i64)(image.address_of('sum_strip64_ref'))

        n_max = 72
        pad = 16
        sz = n_max + 2 * pad
        total = 3 * sz
        rs = 88172645463325252
        mask64 = (1 << 64) - 1

        def rnd() -> int:
            nonlocal rs
            rs ^= (rs << 13) & mask64
            rs ^= rs >> 7
            rs ^= (rs << 17) & mask64
            return rs

        def s64(x: int) -> int:
            return x - (1 << 64) if x >= (1 << 63) else x

        base_d = (ct.c_double * total)(*[float(s64(rnd() % 2001) - 1000) / 8.0 + 1.5 for _ in range(total)])
        base_l = (ct.c_int64 * total)(*[s64(rnd()) for _ in range(total)])
        nbytes = total * 8

        m1_d = (ct.c_double * total)()
        m2_d = (ct.c_double * total)()
        m1_l = (ct.c_int64 * total)()
        m2_l = (ct.c_int64 * total)()
        a1_d, a2_d = ct.addressof(m1_d), ct.addressof(m2_d)
        a1_l, a2_l = ct.addressof(m1_l), ct.addressof(m2_l)

        def reset_d() -> None:
            ct.memmove(a1_d, base_d, nbytes)
            ct.memmove(a2_d, base_d, nbytes)

        def reset_l() -> None:
            ct.memmove(a1_l, base_l, nbytes)
            ct.memmove(a2_l, base_l, nbytes)

        # All 12 offset patterns from harness.c (disjoint, identical, overlapping +/-1, +/-2, etc.)
        offs = (
            (0, sz, 2 * sz),
            (0, 0, 2 * sz),
            (0, sz, 0),
            (0, sz, 1),   # c one element after a: loop-carried dependence
            (1, sz, 0),   # c one element before a
            (0, 2, 1),
            (2, 0, 1),
            (0, 3, 5),
            (5, 3, 0),
            (0, 1, 2),
            (2, 1, 0),
            (0, 0, 0),
        )
        ns = (1, 2, 3, 4, 5, 7, 8, 15, 16, 17, 33, 64, 65, 71)
        for oa0, ob0, oc0 in offs:
            oa, ob, oc = pad + oa0, pad + ob0, pad + oc0
            for n in ns:
                reset_d()
                fma(a1_d + oa * 8, a1_d + ob * 8, a1_d + oc * 8, n, 0.75)
                fma_ref(a2_d + oa * 8, a2_d + ob * 8, a2_d + oc * 8, n, 0.75)
                assert bytes(m1_d) == bytes(m2_d), f'fma n={n} offs={(oa0, ob0, oc0)}'

                reset_l()
                assert xorsum(a1_l + oa * 8, a1_l + ob * 8, n) == xorsum_ref(a2_l + oa * 8, a2_l + ob * 8, n)

                for lo in range(min(3, n)):
                    reset_d()
                    axpy(a1_d + oa * 8, a1_d + oc * 8, lo, n, 0.75)
                    axpy_ref(a2_d + oa * 8, a2_d + oc * 8, lo, n, 0.75)
                    assert bytes(m1_d) == bytes(m2_d), f'axpy n={n} lo={lo} offs={(oa0, ob0, oc0)}'

                reset_l()
                imix(a1_l + oa * 8, a1_l + ob * 8, a1_l + oc * 8, n, 12345, 0x0F0F0F0F0F0F0F0F)
                imix_ref(a2_l + oa * 8, a2_l + ob * 8, a2_l + oc * 8, n, 12345, 0x0F0F0F0F0F0F0F0F)
                assert bytes(m1_l) == bytes(m2_l), f'imix n={n} offs={(oa0, ob0, oc0)}'

                reset_l()
                bump(a1_l + oa * 8, a1_l + oc * 8, n)
                bump_ref(a2_l + oa * 8, a2_l + oc * 8, n)
                assert bytes(m1_l) == bytes(m2_l), f'bump n={n} offs={(oa0, ob0, oc0)}'

                reset_d()
                press(a1_d + oa * 8, a1_d + oc * 8, n, 1.25, -2.5, 3.0, 0.5, 1.5, -0.75, 2.0, 9.0)
                press_ref(a2_d + oa * 8, a2_d + oc * 8, n, 1.25, -2.5, 3.0, 0.5, 1.5, -0.75, 2.0, 9.0)
                assert bytes(m1_d) == bytes(m2_d), f'press n={n} offs={(oa0, ob0, oc0)}'

                reset_l()
                imul(a1_l + oa * 8, a1_l + oc * 8, n)
                imul_ref(a2_l + oa * 8, a2_l + oc * 8, n)
                assert bytes(m1_l) == bytes(m2_l)

                if n <= 24:
                    reset_l()
                    assert press2(a1_l + oa * 8, n) == press2_ref(a2_l + oa * 8, n)

                reset_d()
                d1 = dot(a1_d + oa * 8, a1_d + ob * 8, n)
                d2 = dot_ref(a2_d + oa * 8, a2_d + ob * 8, n)
                if fast_math:
                    assert math.isclose(d1, d2, rel_tol=1e-9, abs_tol=1e-9)
                else:
                    assert ct.c_double(d1).value == ct.c_double(d2).value

        # Strip-mined outer+inner loops from bench.ssa (crossing the 64-element strip boundary).
        for n in (1, 2, 63, 64, 65, 71):
            oa, ob, oc = pad, pad + sz, pad + 2 * sz
            reset_d()
            fma_s64(a1_d + oa * 8, a1_d + ob * 8, a1_d + oc * 8, n, 0.75)
            fma_s64_ref(a2_d + oa * 8, a2_d + ob * 8, a2_d + oc * 8, n, 0.75)
            assert bytes(m1_d) == bytes(m2_d)
            reset_l()
            assert sum_s64(a1_l + oa * 8, a1_l + ob * 8, n) == sum_s64_ref(a2_l + oa * 8, a2_l + ob * 8, n)
    finally:
        exe.close()


##
# 4. Live qemu-aarch64 differential execution of all 9 t2.ssa functions (vectorized vs scalar *_ref).


def test_live_qemu_arm64_t2_differential():
    if not have_arm64_runner():
        pytest.skip('aarch64-linux-gnu-ld + qemu-aarch64 not available')

    # QBE IL test driver running vectorized vs scalar *_ref across disjoint and overlapping offsets.
    harness_il = """
export function w $memeq(l %p, l %q, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @next %i1
\t%off =l shl %i, 3
\t%ap =l add %p, %off
\t%aq =l add %q, %off
\t%vp =l loadl %ap
\t%vq =l loadl %aq
\t%eq =w ceql %vp, %vq
\tjnz %eq, @next, @bad
@next
\t%i1 =l add %i, 1
\t%more =w csltl %i1, %n
\tjnz %more, @loop, @ok
@ok
\tret 1
@bad
\tret 0
}

export function $init_i64(l %p, l %q, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 3
\t%v0 =l mul %i, 1000003
\t%v =l xor %v0, 123456789
\t%ap =l add %p, %off
\t%aq =l add %q, %off
\tstorel %v, %ap
\tstorel %v, %aq
\t%i1 =l add %i, 1
\t%more =w csltl %i1, %n
\tjnz %more, @loop, @end
@end
\tret
}

export function $init_f64(l %p, l %q, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 3
\t%f0 =d sltof %i
\t%f1 =d mul %f0, d_0.25
\t%f =d add %f1, d_1.5
\t%ap =l add %p, %off
\t%aq =l add %q, %off
\tstored %f, %ap
\tstored %f, %aq
\t%i1 =l add %i, 1
\t%more =w csltl %i1, %n
\tjnz %more, @loop, @end
@end
\tret
}

export function w $run_t2_arm64() {
@start
\t%m1 =l alloc16 768
\t%m2 =l alloc16 768
\t%b1 =l add %m1, 256
\t%b2 =l add %m2, 256
\t%c1 =l add %m1, 512
\t%c2 =l add %m2, 512
\t%c1_ov =l add %m1, 8
\t%c2_ov =l add %m2, 8

\t# 1. fma disjoint (n=11) + overlapping c == a + 1 (n=11)
\tcall $init_f64(l %m1, l %m2, l 96)
\tcall $fma(l %m1, l %b1, l %c1, l 11, d d_0.75)
\tcall $fma_ref(l %m2, l %b2, l %c2, l 11, d d_0.75)
\t%ok1 =w call $memeq(l %m1, l %m2, l 96)
\tjnz %ok1, @t2, @f1
@t2
\tcall $init_f64(l %m1, l %m2, l 96)
\tcall $fma(l %m1, l %b1, l %c1_ov, l 11, d d_0.75)
\tcall $fma_ref(l %m2, l %b2, l %c2_ov, l 11, d d_0.75)
\t%ok2 =w call $memeq(l %m1, l %m2, l 96)
\tjnz %ok2, @t3, @f2

\t# 2. xorsum (n=13)
@t3
\tcall $init_i64(l %m1, l %m2, l 96)
\t%xs1 =l call $xorsum(l %m1, l %b1, l 13)
\t%xs2 =l call $xorsum_ref(l %m2, l %b2, l 13)
\t%ok3 =w ceql %xs1, %xs2
\tjnz %ok3, @t4, @f3

\t# 3. axpy (lo=1, hi=14)
@t4
\tcall $init_f64(l %m1, l %m2, l 96)
\tcall $axpy(l %m1, l %c1, l 1, l 14, d d_0.75)
\tcall $axpy_ref(l %m2, l %c2, l 1, l 14, d d_0.75)
\t%ok4 =w call $memeq(l %m1, l %m2, l 96)
\tjnz %ok4, @t5, @f4

\t# 4. imix (n=15)
@t5
\tcall $init_i64(l %m1, l %m2, l 96)
\tcall $imix(l %m1, l %b1, l %c1, l 15, l 12345, l 1085102592571150095)
\tcall $imix_ref(l %m2, l %b2, l %c2, l 15, l 12345, l 1085102592571150095)
\t%ok5 =w call $memeq(l %m1, l %m2, l 96)
\tjnz %ok5, @t6, @f5

\t# 5. bump (n=11, overlapping + disjoint)
@t6
\tcall $init_i64(l %m1, l %m2, l 96)
\tcall $bump(l %m1, l %c1_ov, l 11)
\tcall $bump_ref(l %m2, l %c2_ov, l 11)
\t%ok6 =w call $memeq(l %m1, l %m2, l 96)
\tjnz %ok6, @t7, @f6

\t# 6. press (16 invariants, n=9)
@t7
\tcall $init_f64(l %m1, l %m2, l 96)
\tcall $press(l %m1, l %c1, l 9, d d_1.25, d d_-2.5, d d_3.0, d d_0.5, d d_1.5, d d_-0.75, d d_2.0, d d_9.0)
\tcall $press_ref(l %m2, l %c2, l 9, d d_1.25, d d_-2.5, d d_3.0, d d_0.5, d d_1.5, d d_-0.75, d d_2.0, d d_9.0)
\t%ok7 =w call $memeq(l %m1, l %m2, l 96)
\tjnz %ok7, @t8, @f7

\t# 7. press2 (34 live vectors -> forces arm64 KV spills, n=7)
@t8
\tcall $init_i64(l %m1, l %m2, l 96)
\t%p1 =l call $press2(l %m1, l 7)
\t%p2 =l call $press2_ref(l %m2, l 7)
\t%ok8 =w ceql %p1, %p2
\tjnz %ok8, @t9, @f8

\t# 8. dot with fast-math (n=12; exact for dyadic quarter inputs!)
@t9
\tcall $init_f64(l %m1, l %m2, l 96)
\t%d1 =d call $dot(l %m1, l %b1, l 12)
\t%d2 =d call $dot_ref(l %m2, l %b2, l 12)
\t%ok9 =w ceqd %d1, %d2
\tjnz %ok9, @ok_all, @f9

@ok_all
\tret 42
@f1
\tret 1
@f2
\tret 2
@f3
\tret 3
@f4
\tret 4
@f5
\tret 5
@f6
\tret 6
@f7
\tret 7
@f8
\tret 8
@f9
\tret 9
}
"""
    target = arm64_targ.t_arm64()
    out = io.StringIO()
    drv_vec = Driver(target, out, options=CompileOptions(vectorize=True, vectorize_fast_math=True))
    drv_vec.parse(io.StringIO(T2_IL), '-')
    drv_ref = Driver(target, out, options=CompileOptions(vectorize=False), emit_state=drv_vec.emit_state)
    drv_ref.parse(io.StringIO(_rename_funcs(T2_IL, '_ref') + '\n' + harness_il), '-')
    nn(target.emitfin)(target, drv_vec.emit_state, out)

    start_stub = (
        '.text\n'
        '.globl _start\n'
        '_start:\n'
        '\tbl run_t2_arm64\n'
        '\tmov x8, #93\n'
        '\t.word 0xd4000001\n'
    )
    mod = assemble_text(start_stub + out.getvalue(), Arch.ARM64, dialect=AsmDialect.ELF)
    rc = link_elf_and_run_arm64(ElfWriter(Arch.ARM64).write(mod))
    assert rc == 42, f'arm64 qemu t2 differential failed with exit code {rc}'


@pytest.mark.skipif(harness.native_target() != 'amd64_sysv', reason='native amd64_sysv JIT test')
@pytest.mark.parametrize('use_avx2', [False, True])
def test_live_jit_amd64_narrow_differential_matrix(use_avx2):
    if use_avx2 and not (host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2):
        pytest.skip('host CPU does not advertise AVX2')
    vec_opts = CompileOptions.for_jit(vectorize=True, vectorize_fast_math=True)
    ref_opts = CompileOptions.for_jit(vectorize=False)

    target = amd64_targ.t_amd64_sysv(avx2=use_avx2)
    asm_out = AsmOut(Arch.AMD64)
    drv_vec = Driver(target, None, asm=asm_out, options=vec_opts)
    drv_vec.parse(io.StringIO(NARROW_IL), '-')
    drv_ref = Driver(target, None, asm=asm_out, options=ref_opts, emit_state=drv_vec.emit_state)
    drv_ref.parse(io.StringIO(_rename_funcs(NARROW_IL, '_ref')), '-')
    mod = asm_out.finish(target, drv_vec.emit_state)

    probe = link_module(Amd64Linker(), mod, base=0)
    exe = map_executable(bytes(len(probe.data)))
    try:
        img = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(img.data, 0)
        p = ct.c_void_p

        def fn(name: str, *sig: ta.Any) -> ta.Any:
            return ct.CFUNCTYPE(*sig)(img.address_of(name))

        fma_f32 = fn('fma_f32', None, p, p, p, ct.c_int64, ct.c_float)
        fma_f32_r = fn('fma_f32_ref', None, p, p, p, ct.c_int64, ct.c_float)
        dot_f32 = fn('dot_f32', ct.c_float, p, p, ct.c_int64)
        dot_f32_r = fn('dot_f32_ref', ct.c_float, p, p, ct.c_int64)
        mix_i32 = fn('mix_i32', None, p, p, p, ct.c_int64, ct.c_int32)
        mix_i32_r = fn('mix_i32_ref', None, p, p, p, ct.c_int64, ct.c_int32)
        red_i32 = fn('red_i32', ct.c_int32, p, p, ct.c_int64)
        red_i32_r = fn('red_i32_ref', ct.c_int32, p, p, ct.c_int64)
        dot_i32 = fn('dot_i32', ct.c_int32, p, p, ct.c_int64)
        dot_i32_r = fn('dot_i32_ref', ct.c_int32, p, p, ct.c_int64)
        mix_u8 = fn('mix_u8', None, p, p, p, ct.c_int64, ct.c_int32)
        mix_u8_r = fn('mix_u8_ref', None, p, p, p, ct.c_int64, ct.c_int32)
        red_u8 = fn('red_u8', ct.c_uint32, p, p, ct.c_int64)
        red_u8_r = fn('red_u8_ref', ct.c_uint32, p, p, ct.c_int64)
        red_i8 = fn('red_i8', ct.c_int32, p, ct.c_int64)
        red_i8_r = fn('red_i8_ref', ct.c_int32, p, ct.c_int64)

        total = 512
        base_f = (ct.c_float * total)(*[float((i % 15) - 7) * 0.25 for i in range(total)])
        base_i = (ct.c_int32 * total)(*[(i * 2654435761) & 0x7FFFFFFF for i in range(total)])
        base_b = (ct.c_uint8 * total)(*[(i * 53 + 17) & 0xFF for i in range(total)])
        m1_f, m2_f = (ct.c_float * total)(), (ct.c_float * total)()
        m1_i, m2_i = (ct.c_int32 * total)(), (ct.c_int32 * total)()
        m1_b, m2_b = (ct.c_uint8 * total)(), (ct.c_uint8 * total)()
        a1_f, a2_f = ct.addressof(m1_f), ct.addressof(m2_f)
        a1_i, a2_i = ct.addressof(m1_i), ct.addressof(m2_i)
        a1_b, a2_b = ct.addressof(m1_b), ct.addressof(m2_b)

        # Include overlap distances crossing both 16-byte (SSE2) and 32-byte (AVX2) windows!
        offs_32 = (
            (0, 128, 256), (0, 128, 0), (0, 128, 1), (1, 128, 0),
            (0, 128, 3), (0, 128, 4), (0, 128, 7), (0, 128, 8),
        )
        offs_8 = (
            (0, 128, 256), (0, 128, 0), (0, 128, 1), (1, 128, 0),
            (0, 128, 15), (0, 128, 16), (0, 128, 17), (0, 128, 31), (0, 128, 32),
        )
        ns = (0, 1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 17, 31, 32, 33, 64, 65, 97)

        for oa, ob, oc in offs_32:
            for n in ns:
                ct.memmove(a1_f, base_f, total * 4)
                ct.memmove(a2_f, base_f, total * 4)
                fma_f32(a1_f + oa * 4, a1_f + ob * 4, a1_f + oc * 4, n, 1.25)
                fma_f32_r(a2_f + oa * 4, a2_f + ob * 4, a2_f + oc * 4, n, 1.25)
                assert bytes(m1_f) == bytes(m2_f)

                ct.memmove(a1_i, base_i, total * 4)
                ct.memmove(a2_i, base_i, total * 4)
                mix_i32(a1_i + oa * 4, a1_i + ob * 4, a1_i + oc * 4, n, 0x1234567)
                mix_i32_r(a2_i + oa * 4, a2_i + ob * 4, a2_i + oc * 4, n, 0x1234567)
                assert bytes(m1_i) == bytes(m2_i)

        for oa, ob, oc in offs_8:
            for n in ns:
                ct.memmove(a1_b, base_b, total)
                ct.memmove(a2_b, base_b, total)
                mix_u8(a1_b + oa, a1_b + ob, a1_b + oc, n, 0x5A)
                mix_u8_r(a2_b + oa, a2_b + ob, a2_b + oc, n, 0x5A)
                assert bytes(m1_b) == bytes(m2_b)

        for n in ns:
            assert math.isclose(
                dot_f32(ct.addressof(base_f), ct.addressof(base_f) + 128 * 4, n),
                dot_f32_r(ct.addressof(base_f), ct.addressof(base_f) + 128 * 4, n),
                rel_tol=1e-5,
                abs_tol=1e-5,
            )
            assert red_i32(ct.addressof(base_i), ct.addressof(base_i) + 128 * 4, n) == red_i32_r(
                ct.addressof(base_i), ct.addressof(base_i) + 128 * 4, n,
            )
            assert dot_i32(ct.addressof(base_i), ct.addressof(base_i) + 128 * 4, n) == dot_i32_r(
                ct.addressof(base_i), ct.addressof(base_i) + 128 * 4, n,
            )
            assert red_u8(ct.addressof(base_b), ct.addressof(base_b) + 128, n) == red_u8_r(
                ct.addressof(base_b), ct.addressof(base_b) + 128, n,
            )
            assert red_i8(ct.addressof(base_b), n) == red_i8_r(ct.addressof(base_b), n)
    finally:
        exe.close()


def test_live_qemu_arm64_narrow_differential():
    if not have_arm64_runner():
        pytest.skip('aarch64-linux-gnu-ld + qemu-aarch64 not available')

    harness_il = """
export function w $memeq_b(l %p, l %q, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @next %i1
\t%ap =l add %p, %i
\t%aq =l add %q, %i
\t%vp =w loadub %ap
\t%vq =w loadub %aq
\t%eq =w ceqw %vp, %vq
\tjnz %eq, @next, @bad
@next
\t%i1 =l add %i, 1
\t%more =w csltl %i1, %n
\tjnz %more, @loop, @ok
@ok
\tret 1
@bad
\tret 0
}

export function $init_u8(l %p, l %q, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%m =l mul %i, 37
\t%v =l add %m, 11
\t%ap =l add %p, %i
\t%aq =l add %q, %i
\tstoreb %v, %ap
\tstoreb %v, %aq
\t%i1 =l add %i, 1
\t%more =w csltl %i1, %n
\tjnz %more, @loop, @end
@end
\tret
}

export function $init_f32(l %p, l %q, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 2
\t%f0 =s sltof %i
\t%f1 =s mul %f0, s_0.25
\t%f =s add %f1, s_1.5
\t%ap =l add %p, %off
\t%aq =l add %q, %off
\tstores %f, %ap
\tstores %f, %aq
\t%i1 =l add %i, 1
\t%more =w csltl %i1, %n
\tjnz %more, @loop, @end
@end
\tret
}

export function w $run_narrow_arm64() {
@start
\t%m1 =l alloc16 512
\t%m2 =l alloc16 512
\t%b1 =l add %m1, 128
\t%b2 =l add %m2, 128
\t%c1 =l add %m1, 256
\t%c2 =l add %m2, 256
\t%c1_ov4 =l add %m1, 4
\t%c2_ov4 =l add %m2, 4
\t%c1_ov3 =l add %m1, 3
\t%c2_ov3 =l add %m2, 3

\t# 1. fma_f32 disjoint + overlapping
\tcall $init_f32(l %m1, l %m2, l 128)
\tcall $fma_f32(l %m1, l %b1, l %c1, l 29, s s_0.75)
\tcall $fma_f32_ref(l %m2, l %b2, l %c2, l 29, s s_0.75)
\t%ok1 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok1, @t2, @f1
@t2
\tcall $init_f32(l %m1, l %m2, l 128)
\tcall $fma_f32(l %m1, l %b1, l %c1_ov4, l 25, s s_0.75)
\tcall $fma_f32_ref(l %m2, l %b2, l %c2_ov4, l 25, s s_0.75)
\t%ok2 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok2, @t3, @f2

\t# 2. dot_f32 (exact dyadic quarters)
@t3
\tcall $init_f32(l %m1, l %m2, l 128)
\t%df1 =s call $dot_f32(l %m1, l %b1, l 21)
\t%df2 =s call $dot_f32_ref(l %m2, l %b2, l 21)
\t%ok3 =w ceqs %df1, %df2
\tjnz %ok3, @t4, @f3

\t# 3. mix_i32 + red_i32 + dot_i32 (uses NEON mul v.4s + addv s)
@t4
\tcall $init_u8(l %m1, l %m2, l 512)
\tcall $mix_i32(l %m1, l %b1, l %c1, l 27, w 1234567)
\tcall $mix_i32_ref(l %m2, l %b2, l %c2, l 27, w 1234567)
\t%ok4 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok4, @t5, @f4
@t5
\t%ri1 =w call $red_i32(l %m1, l %b1, l 27)
\t%ri2 =w call $red_i32_ref(l %m2, l %b2, l 27)
\t%ok5 =w ceqw %ri1, %ri2
\tjnz %ok5, @t6, @f5
@t6
\t%di1 =w call $dot_i32(l %m1, l %b1, l 27)
\t%di2 =w call $dot_i32_ref(l %m2, l %b2, l 27)
\t%ok6 =w ceqw %di1, %di2
\tjnz %ok6, @t7, @f6

\t# 4. mix_u8 disjoint + overlapping + red_u8 + red_i8
@t7
\tcall $init_u8(l %m1, l %m2, l 512)
\tcall $mix_u8(l %m1, l %b1, l %c1, l 69, w 90)
\tcall $mix_u8_ref(l %m2, l %b2, l %c2, l 69, w 90)
\t%ok7 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok7, @t8, @f7
@t8
\tcall $init_u8(l %m1, l %m2, l 512)
\tcall $mix_u8(l %m1, l %b1, l %c1_ov3, l 69, w 90)
\tcall $mix_u8_ref(l %m2, l %b2, l %c2_ov3, l 69, w 90)
\t%ok8 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok8, @t9, @f8
@t9
\tcall $init_u8(l %m1, l %m2, l 512)
\t%ru1 =w call $red_u8(l %m1, l %b1, l 73)
\t%ru2 =w call $red_u8_ref(l %m2, l %b2, l 73)
\t%ok9 =w ceqw %ru1, %ru2
\tjnz %ok9, @t10, @f9
@t10
\t%rs1 =w call $red_i8(l %m1, l 73)
\t%rs2 =w call $red_i8_ref(l %m2, l 73)
\t%ok10 =w ceqw %rs1, %rs2
\tjnz %ok10, @ok_all, @f10

@ok_all
\tret 42
@f1
\tret 1
@f2
\tret 2
@f3
\tret 3
@f4
\tret 4
@f5
\tret 5
@f6
\tret 6
@f7
\tret 7
@f8
\tret 8
@f9
\tret 9
@f10
\tret 10
}
"""
    target = arm64_targ.t_arm64()
    out = io.StringIO()
    drv_vec = Driver(target, out, options=CompileOptions(vectorize=True, vectorize_fast_math=True))
    drv_vec.parse(io.StringIO(NARROW_IL), '-')
    drv_ref = Driver(target, out, options=CompileOptions(vectorize=False), emit_state=drv_vec.emit_state)
    drv_ref.parse(io.StringIO(_rename_funcs(NARROW_IL, '_ref') + '\n' + harness_il), '-')
    nn(target.emitfin)(target, drv_vec.emit_state, out)

    start_stub = (
        '.text\n'
        '.globl _start\n'
        '_start:\n'
        '\tbl run_narrow_arm64\n'
        '\tmov x8, #93\n'
        '\t.word 0xd4000001\n'
    )
    mod = assemble_text(start_stub + out.getvalue(), Arch.ARM64, dialect=AsmDialect.ELF)
    rc = link_elf_and_run_arm64(ElfWriter(Arch.ARM64).write(mod))
    assert rc == 42, f'arm64 qemu narrow differential failed with exit code {rc}'


##
# 6. Extended loops: 16-bit, neg/sqrtd/shifts, int/unsigned/pointer IVs, integer & FP min/max.


EXTENDED_IL = """
export function $mix_i16(l %a, l %b, l %c, w %n, w %k) {
@start
\t%ok =w csltw 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =w phi @start 0, @loop %i1
\t%ie =l extsw %i
\t%off =l shl %ie, 1
\t%pa =l add %a, %off
\t%pb =l add %b, %off
\t%x =w loadsh %pa
\t%y =w loadsh %pb
\t%m =w mul %x, %y
\t%d =w sub %x, %y
\t%s =w add %m, %d
\t%ng =w neg %s
\t%sh =w shl %ng, 2
\t%t =w xor %sh, %k
\t%pc =l add %c, %off
\tstoreh %t, %pc
\t%i1 =w add %i, 1
\t%cmp =w csltw %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $shift_h(l %a, l %b, l %cu, l %cs, w %n) {
@start
\t%ok =w cultw 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =w phi @start 0, @loop %i1
\t%ie =l extuw %i
\t%off =l shl %ie, 1
\t%pa =l add %a, %off
\t%pb =l add %b, %off
\t%xu =w loaduh %pa
\t%xs =w loadsh %pb
\t%ru =w shr %xu, 5
\t%rs =w sar %xs, 4
\t%pcu =l add %cu, %off
\t%pcs =l add %cs, %off
\tstoreh %ru, %pcu
\tstoreh %rs, %pcs
\t%i1 =w add %i, 1
\t%cmp =w cultw %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function w $red_i16(l %a, l %b, w %n) {
@start
\t%ok =w csltw 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =w phi @start 0, @loop %i1
\t%sa =w phi @start 3, @loop %sa2
\t%sx =w phi @start 0, @loop %sx2
\t%ie =l extsw %i
\t%off =l shl %ie, 1
\t%pa =l add %a, %off
\t%pb =l add %b, %off
\t%x =w loadsh %pa
\t%y =w loaduh %pb
\t%sae =w extsh %sa
\t%sa1 =w add %sae, %x
\t%sa2 =w extsh %sa1
\t%sx2 =w xor %sx, %y
\t%i1 =w add %i, 1
\t%cmp =w csltw %i1, %n
\tjnz %cmp, @loop, @end
@end
\t%r1 =w phi @start 3, @loop %sa2
\t%r2 =w phi @start 0, @loop %sx2
\t%r1u =w extuh %r1
\t%r2s =w shl %r2, 16
\t%res =w or %r1u, %r2s
\tret %res
}

export function $neg_sqrt_f64(l %a, l %c, l %endp) {
@start
\t%ok =w cultl %a, %endp
\tjnz %ok, @loop, @end
@loop
\t%pa =l phi @start %a, @loop %pa1
\t%pc =l phi @start %c, @loop %pc1
\t%x =d loadd %pa
\t%sq =d sqrtd %x
\t%ng =d neg %sq
\tstored %ng, %pc
\t%pa1 =l add %pa, 8
\t%pc1 =l add %pc, 8
\t%cmp =w cultl %pa1, %endp
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $shift_neg_i64(l %a, l %c, l %endp) {
@start
\t%ok =w cnel %a, %endp
\tjnz %ok, @loop, @end
@loop
\t%pa =l phi @start %a, @loop %pa1
\t%pc =l phi @start %c, @loop %pc1
\t%x =l loadl %pa
\t%l1 =l shl %x, 5
\t%r1 =l shr %x, 7
\t%t =l xor %l1, %r1
\t%ng =l neg %t
\tstorel %ng, %pc
\t%pa1 =l add %pa, 8
\t%pc1 =l add %pc, 8
\t%cmp =w cnel %pa1, %endp
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $shift_neg_i32(l %a, l %c, w %lo, w %hi) {
@start
\t%ok =w csltw %lo, %hi
\tjnz %ok, @loop, @end
@loop
\t%i =w phi @start %lo, @loop %i1
\t%ie =l extsw %i
\t%off =l shl %ie, 2
\t%pa =l add %a, %off
\t%x =w loadsw %pa
\t%l1 =w shl %x, 3
\t%r1 =w shr %x, 5
\t%r2 =w sar %x, 2
\t%t1 =w xor %l1, %r1
\t%t2 =w add %t1, %r2
\t%ng =w neg %t2
\t%pc =l add %c, %off
\tstorew %ng, %pc
\t%i1 =w add %i, 1
\t%cmp =w csltw %i1, %hi
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $fmin_f64_diamond(l %a, l %b, l %c, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @join %i1
\t%off =l shl %i, 3
\t%pa =l add %a, %off
\t%pb =l add %b, %off
\t%x =d loadd %pa
\t%y =d loadd %pb
\t%lt =w cltd %x, %y
\tjnz %lt, @t, @f
@t
\tjmp @join
@f
\tjmp @join
@join
\t%m =d phi @t %x, @f %y
\t%pc =l add %c, %off
\tstored %m, %pc
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $clamp_i16_sel(l %a, l %c, w %n) {
@start
\t%ok =w csltw 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =w phi @start 0, @j2 %i1
\t%ie =l extsw %i
\t%off =l shl %ie, 1
\t%pa =l add %a, %off
\t%x =w loadsh %pa
\t%c1 =w csgtw %x, -100
\tjnz %c1, @t1, @f1
@t1
\tjmp @j1
@f1
\tjmp @j1
@j1
\t%m1 =w phi @t1 %x, @f1 -100
\t%c2 =w csltw %m1, 100
\tjnz %c2, @t2, @f2
@t2
\tjmp @j2
@f2
\tjmp @j2
@j2
\t%m2 =w phi @t2 %m1, @f2 100
\t%pc =l add %c, %off
\tstoreh %m2, %pc
\t%i1 =w add %i, 1
\t%cmp =w csltw %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}
"""


@pytest.mark.parametrize('target', sorted(_BINARY_TARGETS))
@pytest.mark.parametrize('fast_math', [False, True])
@pytest.mark.parametrize('textonly', [False, True])
def test_dual_path_extended_il_parity(target, fast_math, textonly):
    _, arch, dialect = _BINARY_TARGETS[target]
    opts = CompileOptions(vectorize=True, vectorize_fast_math=fast_math, textonly=textonly)
    asm_text = _compile_il_text(EXTENDED_IL, target, options=opts)
    mod_text = assemble_text(asm_text, arch, dialect=dialect)
    mod_direct = _compile_il_asm(EXTENDED_IL, target, options=opts)
    linker_cls = Amd64Linker if arch is Arch.AMD64 else Arm64Linker
    img_text = link_module(linker_cls(), mod_text, base=0x400000)
    img_direct = link_module(linker_cls(), mod_direct, base=0x400000)
    assert img_direct.data == img_text.data
    for name, addr in img_direct.symbols.items():
        assert img_text.symbols.get(name) == addr, name


@pytest.mark.skipif(harness.native_target() != 'amd64_sysv', reason='native amd64_sysv JIT test')
@pytest.mark.parametrize('use_avx2', [False, True])
def test_live_jit_amd64_extended_differential(use_avx2):
    if use_avx2 and not (host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2):
        pytest.skip('host CPU does not advertise AVX2')
    vec_opts = CompileOptions.for_jit(vectorize=True, vectorize_fast_math=True)
    ref_opts = CompileOptions.for_jit(vectorize=False)
    target = amd64_targ.t_amd64_sysv(avx2=use_avx2)

    asm_out = AsmOut(Arch.AMD64)
    drv_vec = Driver(target, None, asm=asm_out, options=vec_opts)
    drv_vec.parse(io.StringIO(EXTENDED_IL), '-')
    drv_ref = Driver(target, None, asm=asm_out, options=ref_opts, emit_state=drv_vec.emit_state)
    drv_ref.parse(io.StringIO(_rename_funcs(EXTENDED_IL, '_ref')), '-')
    mod = asm_out.finish(target, drv_vec.emit_state)

    probe = link_module(Amd64Linker(), mod, base=0)
    exe = map_executable(bytes(len(probe.data)))
    try:
        image = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(image.data, 0)

        p, i64, i32 = ct.c_void_p, ct.c_int64, ct.c_int32
        mix_i16 = ct.CFUNCTYPE(None, p, p, p, i32, i32)(image.address_of('mix_i16'))
        mix_i16_ref = ct.CFUNCTYPE(None, p, p, p, i32, i32)(image.address_of('mix_i16_ref'))
        shift_h = ct.CFUNCTYPE(None, p, p, p, p, i32)(image.address_of('shift_h'))
        shift_h_ref = ct.CFUNCTYPE(None, p, p, p, p, i32)(image.address_of('shift_h_ref'))
        red_i16 = ct.CFUNCTYPE(i32, p, p, i32)(image.address_of('red_i16'))
        red_i16_ref = ct.CFUNCTYPE(i32, p, p, i32)(image.address_of('red_i16_ref'))
        neg_sqrt = ct.CFUNCTYPE(None, p, p, p)(image.address_of('neg_sqrt_f64'))
        neg_sqrt_ref = ct.CFUNCTYPE(None, p, p, p)(image.address_of('neg_sqrt_f64_ref'))
        sh_i64 = ct.CFUNCTYPE(None, p, p, p)(image.address_of('shift_neg_i64'))
        sh_i64_ref = ct.CFUNCTYPE(None, p, p, p)(image.address_of('shift_neg_i64_ref'))
        sh_i32 = ct.CFUNCTYPE(None, p, p, i32, i32)(image.address_of('shift_neg_i32'))
        sh_i32_ref = ct.CFUNCTYPE(None, p, p, i32, i32)(image.address_of('shift_neg_i32_ref'))
        fmin_d = ct.CFUNCTYPE(None, p, p, p, i64)(image.address_of('fmin_f64_diamond'))
        fmin_d_ref = ct.CFUNCTYPE(None, p, p, p, i64)(image.address_of('fmin_f64_diamond_ref'))
        clamp_h = ct.CFUNCTYPE(None, p, p, i32)(image.address_of('clamp_i16_sel'))
        clamp_h_ref = ct.CFUNCTYPE(None, p, p, i32)(image.address_of('clamp_i16_sel_ref'))

        sz = 96
        h_a = (ct.c_int16 * sz)(*[((k * 1337 - 15000) & 0xFFFF) - 32768 for k in range(sz)])
        h_b = (ct.c_int16 * sz)(*[((k * 733 + 5000) & 0xFFFF) - 32768 for k in range(sz)])
        for n in (0, 1, 7, 8, 9, 15, 16, 17, 31, 32, 33, 69):
            c1, c2 = (ct.c_int16 * sz)(), (ct.c_int16 * sz)()
            mix_i16(ct.addressof(h_a), ct.addressof(h_b), ct.addressof(c1), n, 0x5A3C)
            mix_i16_ref(ct.addressof(h_a), ct.addressof(h_b), ct.addressof(c2), n, 0x5A3C)
            assert list(c1) == list(c2)

            cu1, cu2 = (ct.c_int16 * sz)(), (ct.c_int16 * sz)()
            cs1, cs2 = (ct.c_int16 * sz)(), (ct.c_int16 * sz)()
            shift_h(ct.addressof(h_a), ct.addressof(h_b), ct.addressof(cu1), ct.addressof(cs1), n)
            shift_h_ref(ct.addressof(h_a), ct.addressof(h_b), ct.addressof(cu2), ct.addressof(cs2), n)
            assert list(cu1) == list(cu2) and list(cs1) == list(cs2)

            assert red_i16(ct.addressof(h_a), ct.addressof(h_b), n) == red_i16_ref(
                ct.addressof(h_a), ct.addressof(h_b), n,
            )

            cl1, cl2 = (ct.c_int16 * sz)(), (ct.c_int16 * sz)()
            clamp_h(ct.addressof(h_a), ct.addressof(cl1), n)
            clamp_h_ref(ct.addressof(h_a), ct.addressof(cl2), n)
            assert list(cl1) == list(cl2)

        # Pointer IVs: exact multiples AND unaligned byte endp (e.g. +3 bytes past element boundary!)
        da = (ct.c_double * sz)(*[float(k * k) * 0.25 + (0.0 if k == 3 else 0.0625) for k in range(sz)])
        db = (ct.c_double * sz)(*[float((k * 7) % 31) * 0.5 for k in range(sz)])
        for n in (0, 1, 2, 3, 4, 5, 17, 33):
            dc1, dc2 = (ct.c_double * sz)(), (ct.c_double * sz)()
            neg_sqrt(ct.addressof(da), ct.addressof(dc1), ct.addressof(da) + n * 8)
            neg_sqrt_ref(ct.addressof(da), ct.addressof(dc2), ct.addressof(da) + n * 8)
            assert bytes(dc1) == bytes(dc2)  # bit-exact including -0.0!

            # Unaligned pointer end (cultl must still match scalar!)
            if n < sz - 1:
                dc1, dc2 = (ct.c_double * sz)(), (ct.c_double * sz)()
                neg_sqrt(ct.addressof(da), ct.addressof(dc1), ct.addressof(da) + n * 8 + 3)
                neg_sqrt_ref(ct.addressof(da), ct.addressof(dc2), ct.addressof(da) + n * 8 + 3)
                assert bytes(dc1) == bytes(dc2)

            fm1, fm2 = (ct.c_double * sz)(), (ct.c_double * sz)()
            fmin_d(ct.addressof(da), ct.addressof(db), ct.addressof(fm1), n)
            fmin_d_ref(ct.addressof(da), ct.addressof(db), ct.addressof(fm2), n)
            assert bytes(fm1) == bytes(fm2)

        la = (ct.c_int64 * sz)(*[(k * 0x123456789ABCDEF - (1 << 62)) for k in range(sz)])
        for n in (0, 1, 2, 3, 4, 5, 17, 33):
            lc1, lc2 = (ct.c_int64 * sz)(), (ct.c_int64 * sz)()
            sh_i64(ct.addressof(la), ct.addressof(lc1), ct.addressof(la) + n * 8)
            sh_i64_ref(ct.addressof(la), ct.addressof(lc2), ct.addressof(la) + n * 8)
            assert list(lc1) == list(lc2)

        # Signed 32-bit IV with negative starting index (-10..+27)!
        wa = (ct.c_int32 * sz)(*[(k * 100003 - 5000000) for k in range(sz)])
        wc1, wc2 = (ct.c_int32 * sz)(), (ct.c_int32 * sz)()
        base_off = 20 * 4
        sh_i32(ct.addressof(wa) + base_off, ct.addressof(wc1) + base_off, -10, 27)
        sh_i32_ref(ct.addressof(wa) + base_off, ct.addressof(wc2) + base_off, -10, 27)
        assert list(wc1) == list(wc2)
    finally:
        exe.close()


def test_live_qemu_arm64_extended_differential():
    if not have_arm64_runner():
        pytest.skip('aarch64-linux-gnu-ld + qemu-aarch64 not available')

    harness_il = """
export function w $memeq_b(l %a, l %b, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @done
@loop
\t%i =l phi @start 0, @next %i1
\t%pa =l add %a, %i
\t%pb =l add %b, %i
\t%x =w loadub %pa
\t%y =w loadub %pb
\t%eq =w ceqw %x, %y
\tjnz %eq, @next, @bad
@next
\t%i1 =l add %i, 1
\t%more =w csltl %i1, %n
\tjnz %more, @loop, @done
@bad
\tret 0
@done
\tret 1
}

export function $init_h(l %p, l %q, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 1
\t%m =l mul %i, 1337
\t%v =l sub %m, 15000
\t%ap =l add %p, %off
\t%aq =l add %q, %off
\tstoreh %v, %ap
\tstoreh %v, %aq
\t%i1 =l add %i, 1
\t%more =w csltl %i1, %n
\tjnz %more, @loop, @end
@end
\tret
}

export function $init_d(l %p, l %q, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 3
\t%d0 =d sltof %i
\t%d1 =d mul %d0, d_0.25
\t%ap =l add %p, %off
\t%aq =l add %q, %off
\tstored %d1, %ap
\tstored %d1, %aq
\t%i1 =l add %i, 1
\t%more =w csltl %i1, %n
\tjnz %more, @loop, @end
@end
\tret
}

export function w $run_ext_arm64() {
@start
\t%m1 =l alloc16 512
\t%m2 =l alloc16 512
\t%b1 =l add %m1, 128
\t%b2 =l add %m2, 128
\t%c1 =l add %m1, 256
\t%c2 =l add %m2, 256
\t%d1 =l add %m1, 384
\t%d2 =l add %m2, 384

\tcall $init_h(l %m1, l %m2, l 256)
\tcall $mix_i16(l %m1, l %b1, l %c1, w 37, w 23100)
\tcall $mix_i16_ref(l %m2, l %b2, l %c2, w 37, w 23100)
\t%ok1 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok1, @t2, @f1
@t2
\tcall $init_h(l %m1, l %m2, l 256)
\tcall $shift_h(l %m1, l %b1, l %c1, l %d1, w 37)
\tcall $shift_h_ref(l %m2, l %b2, l %c2, l %d2, w 37)
\t%ok2 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok2, @t3, @f2
@t3
\t%r1 =w call $red_i16(l %m1, l %b1, w 37)
\t%r2 =w call $red_i16_ref(l %m2, l %b2, w 37)
\t%ok3 =w ceqw %r1, %r2
\tjnz %ok3, @t4, @f3
@t4
\tcall $init_h(l %m1, l %m2, l 256)
\tcall $clamp_i16_sel(l %m1, l %c1, w 37)
\tcall $clamp_i16_sel_ref(l %m2, l %c2, w 37)
\t%ok4 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok4, @t5, @f4
@t5
\tcall $init_d(l %m1, l %m2, l 64)
\t%e1 =l add %m1, 139
\t%e2 =l add %m2, 139
\tcall $neg_sqrt_f64(l %m1, l %c1, l %e1)
\tcall $neg_sqrt_f64_ref(l %m2, l %c2, l %e2)
\t%ok5 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok5, @t6, @f5
@t6
\tcall $init_d(l %m1, l %m2, l 64)
\tcall $fmin_f64_diamond(l %m1, l %b1, l %c1, l 15)
\tcall $fmin_f64_diamond_ref(l %m2, l %b2, l %c2, l 15)
\t%ok6 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok6, @t7, @f6
@t7
\tcall $init_h(l %m1, l %m2, l 256)
\t%pe1 =l add %m1, 120
\t%pe2 =l add %m2, 120
\tcall $shift_neg_i64(l %m1, l %c1, l %pe1)
\tcall $shift_neg_i64_ref(l %m2, l %c2, l %pe2)
\t%ok7 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok7, @t8, @f7
@t8
\tcall $init_h(l %m1, l %m2, l 256)
\tcall $shift_neg_i32(l %b1, l %c1, w -5, w 22)
\tcall $shift_neg_i32_ref(l %b2, l %c2, w -5, w 22)
\t%ok8 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok8, @ok_all, @f8

@ok_all
\tret 42
@f1
\tret 1
@f2
\tret 2
@f3
\tret 3
@f4
\tret 4
@f5
\tret 5
@f6
\tret 6
@f7
\tret 7
@f8
\tret 8
}
"""
    target = arm64_targ.t_arm64()
    out = io.StringIO()
    drv_vec = Driver(target, out, options=CompileOptions(vectorize=True, vectorize_fast_math=True))
    drv_vec.parse(io.StringIO(EXTENDED_IL), '-')
    drv_ref = Driver(target, out, options=CompileOptions(vectorize=False), emit_state=drv_vec.emit_state)
    drv_ref.parse(io.StringIO(_rename_funcs(EXTENDED_IL, '_ref') + '\n' + harness_il), '-')
    nn(target.emitfin)(target, drv_vec.emit_state, out)

    start_stub = (
        '.text\n'
        '.globl _start\n'
        '_start:\n'
        '\tbl run_ext_arm64\n'
        '\tmov x8, #93\n'
        '\t.word 0xd4000001\n'
    )
    mod = assemble_text(start_stub + out.getvalue(), Arch.ARM64, dialect=AsmDialect.ELF)
    rc = link_elf_and_run_arm64(ElfWriter(Arch.ARM64).write(mod))
    assert rc == 42, f'arm64 qemu extended differential failed with exit code {rc}'


def test_vect_constant_guard_true_and_false():
    """Constant trip counts folding the vector guard to 1 (always true) or 0 (always false) must emit valid IR."""

    il = """
export function $scale_const4(l %a) {
@start
\tjmp @loop
@loop
\t%i =w phi @start 0, @loop %i1
\t%il =l extsw %i
\t%off =l shl %il, 3
\t%p =l add %a, %off
\t%x =l loadl %p
\t%y =l shl %x, 1
\tstorel %y, %p
\t%i1 =w add %i, 1
\t%c =w csltw %i1, 4
\tjnz %c, @loop, @end
@end
\tret
}

export function $scale_const2(l %a) {
@start
\tjmp @loop
@loop
\t%i =w phi @start 0, @loop %i1
\t%il =l extsw %i
\t%off =l shl %il, 3
\t%p =l add %a, %off
\t%x =l loadl %p
\t%y =l shl %x, 1
\tstorel %y, %p
\t%i1 =w add %i, 1
\t%c =w csltw %i1, 2
\tjnz %c, @loop, @end
@end
\tret
}

export function $scale_const8(l %a) {
@start
\tjmp @loop
@loop
\t%i =w phi @start 0, @loop %i1
\t%il =l extsw %i
\t%off =l shl %il, 3
\t%p =l add %a, %off
\t%x =l loadl %p
\t%y =l shl %x, 1
\tstorel %y, %p
\t%i1 =w add %i, 1
\t%c =w csltw %i1, 8
\tjnz %c, @loop, @end
@end
\tret
}
"""
    # Compile cleanly for every vector target (covers guard==1 and guard==0 on both 16B and 32B vector widths).
    for tfactory, arch, _dialect in _BINARY_TARGETS.values():
        target = tfactory()
        asm_out = AsmOut(arch)
        drv = Driver(target, None, asm=asm_out, options=CompileOptions(vectorize=True))
        drv.parse(io.StringIO(il), '-')
        mod = asm_out.finish(target, drv.emit_state)

        text_out = io.StringIO()
        drv_t = Driver(target, text_out, options=CompileOptions(vectorize=True))
        drv_t.parse(io.StringIO(il), '-')
        nn(target.emitfin)(target, drv_t.emit_state, text_out)
        assert mod.sections
        assert 'scale_const4' in text_out.getvalue()

    # Execute live on native amd64 (SSE2 and AVX2 when supported) and verify exact results.
    if harness.native_target() == 'amd64_sysv':
        variants = [amd64_targ.t_amd64_sysv()]
        if host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2:
            variants.append(amd64_targ.t_amd64_sysv(avx2=True))
        for target in variants:
            asm_out = AsmOut(Arch.AMD64)
            drv = Driver(target, None, asm=asm_out, options=CompileOptions(vectorize=True))
            drv.parse(io.StringIO(il), '-')
            mod = asm_out.finish(target, drv.emit_state)
            probe = link_module(Amd64Linker(), mod, base=0)
            exe = map_executable(bytes(len(probe.data)))
            try:
                image = link_module(Amd64Linker(), mod, base=exe.address)
                exe.write(image.data, 0)
                for fn_name, count in (('scale_const2', 2), ('scale_const4', 4), ('scale_const8', 8)):
                    fn_ptr = ct.CFUNCTYPE(None, ct.c_void_p)(image.address_of(fn_name))
                    buf = (ct.c_int64 * 10)(*range(1, 11))
                    fn_ptr(ct.addressof(buf))
                    got = list(buf)
                    exp = [v * 2 if idx < count else v for idx, v in enumerate(range(1, 11))]
                    assert got == exp, f'{fn_name} mismatch: got={got} exp={exp}'
            finally:
                exe.close()


##
# 7. Mixed-width, widening reductions, promoted narrow ops, converts, abs, and constant-offset stencils.


MIXED_IL = """
export function $widen_u8_i32(l %a, l %out, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @loop %i1
\t%pa =l add %a, %i
\t%x =w loadub %pa
\t%y =w add %x, 1000
\t%off =l shl %i, 2
\t%po =l add %out, %off
\tstorew %y, %po
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $widen_i16_i64(l %a, l %out, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @loop %i1
\t%off2 =l shl %i, 1
\t%pa =l add %a, %off2
\t%x =l loadsh %pa
\t%y =l add %x, 100000
\t%off8 =l shl %i, 3
\t%po =l add %out, %off8
\tstorel %y, %po
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $f32_via_f64(l %a, l %b, l %out, l %n, d %k) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 2
\t%pa =l add %a, %off
\t%pb =l add %b, %off
\t%xa =s loads %pa
\t%xb =s loads %pb
\t%da =d exts %xa
\t%db =d exts %xb
\t%m =d mul %da, %k
\t%s =d add %m, %db
\t%r =s truncd %s
\t%po =l add %out, %off
\tstores %r, %po
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $cvt_i32_f64(l %a, l %out, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @loop %i1
\t%off4 =l shl %i, 2
\t%pa =l add %a, %off4
\t%x =w loadsw %pa
\t%d =d swtof %x
\t%m =d mul %d, d_0.5
\t%off8 =l shl %i, 3
\t%po =l add %out, %off8
\tstored %m, %po
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $cvt_f64_i32(l %a, l %out, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @loop %i1
\t%off8 =l shl %i, 3
\t%pa =l add %a, %off8
\t%d =d loadd %pa
\t%w =w dtosi %d
\t%off4 =l shl %i, 2
\t%po =l add %out, %off4
\tstorew %w, %po
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function l $sum_u8_i64(l %a, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @loop %i1
\t%s =l phi @start 0, @loop %s1
\t%pa =l add %a, %i
\t%x =l loadub %pa
\t%s1 =l add %s, %x
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\t%res =l phi @start 0, @loop %s1
\tret %res
}

export function d $sum_f32_f64(l %a, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @loop %i1
\t%s =d phi @start d_0.0, @loop %s1
\t%off =l shl %i, 2
\t%pa =l add %a, %off
\t%x =s loads %pa
\t%d =d exts %x
\t%s1 =d add %s, %d
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\t%res =d phi @start d_0.0, @loop %s1
\tret %res
}

export function $blend_u8(l %a, l %b, l %out, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @loop %i1
\t%pa =l add %a, %i
\t%pb =l add %b, %i
\t%xa =w loadub %pa
\t%xb =w loadub %pb
\t%s =w add %xa, %xb
\t%h =w sar %s, 1
\t%po =l add %out, %i
\tstoreb %h, %po
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $abs_all_f64_i64(l %ad, l %od, l %ai, l %oi, l %n) {
@start
\t%ok =w csltl 0, %n
\tjnz %ok, @loop, @end
@loop
\t%i =l phi @start 0, @loop %i1
\t%off =l shl %i, 3
\t%pad =l add %ad, %off
\t%xd =d loadd %pad
\t%bd =l cast %xd
\t%md =l and %bd, 9223372036854775807
\t%rd =d cast %md
\t%pod =l add %od, %off
\tstored %rd, %pod
\t%pai =l add %ai, %off
\t%xi =l loadl %pai
\t%mi =l sar %xi, 63
\t%tx =l xor %xi, %mi
\t%ri =l sub %tx, %mi
\t%poi =l add %oi, %off
\tstorel %ri, %poi
\t%i1 =l add %i, 1
\t%cmp =w csltl %i1, %n
\tjnz %cmp, @loop, @end
@end
\tret
}

export function $stencil_f64(l %a, l %out, w %n) {
@start
\t%n1 =w sub %n, 1
\t%ok =w csltw 1, %n1
\tjnz %ok, @loop, @end
@loop
\t%i =w phi @start 1, @loop %i1
\t%im1 =w sub %i, 1
\t%ip1 =w add %i, 1
\t%ie =l extsw %i
\t%em1 =l extsw %im1
\t%ep1 =l extsw %ip1
\t%o0 =l shl %em1, 3
\t%o1 =l shl %ie, 3
\t%o2 =l shl %ep1, 3
\t%p0 =l add %a, %o0
\t%p1 =l add %a, %o1
\t%p2 =l add %a, %o2
\t%v0 =d loadd %p0
\t%v1 =d loadd %p1
\t%v2 =d loadd %p2
\t%s1 =d add %v0, %v1
\t%s2 =d add %s1, %v2
\t%po =l add %out, %o1
\tstored %s2, %po
\t%i1 =w add %i, 1
\t%cmp =w csltw %i1, %n1
\tjnz %cmp, @loop, @end
@end
\tret
}
"""


def test_vect_mixed_width_diagnostics_and_dual_path():
    # AVX2 + fast-math: all 10 functions in MIXED_IL must vectorize!
    lines = _vect_debug_lines(
        MIXED_IL,
        amd64_targ.t_amd64_sysv(avx2=True),
        options=CompileOptions(vectorize=True, vectorize_fast_math=True),
    )
    assert len(lines) == 10
    assert all('vectorized, VF=' in ln for ln in lines), lines
    # blend_u8 promotes to 16-bit lanes -> VF=16 on AVX2!
    assert 'VF=16' in lines[7]
    # widen_u8_i32 runs at 32-bit lanes -> VF=8 on AVX2!
    assert 'VF=8' in lines[0]

    # Dual-path parity across SSE2, AVX2, and ARM64!
    opts = CompileOptions(vectorize=True, vectorize_fast_math=True, textonly=True)
    for tname, (_tfn, arch, dialect) in _BINARY_TARGETS.items():
        if tname not in ('amd64_sysv', 'amd64_sysv_avx2', 'arm64'):
            continue
        asm_text = _compile_il_text(MIXED_IL, tname, options=opts)
        mod_text = assemble_text(asm_text, arch, dialect=dialect)
        mod_direct = _compile_il_asm(MIXED_IL, tname, options=opts)
        linker_cls = Amd64Linker if arch is Arch.AMD64 else Arm64Linker
        img_t = link_module(linker_cls(), mod_text, base=0x400000)
        img_d = link_module(linker_cls(), mod_direct, base=0x400000)
        assert img_d.data == img_t.data, tname


@pytest.mark.skipif(harness.native_target() != 'amd64_sysv', reason='native amd64_sysv JIT execution')
@pytest.mark.parametrize('use_avx2', [False, True])
def test_vect_mixed_width_live_and_aliasing(use_avx2):
    if use_avx2 and not (host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2):
        pytest.skip('host CPU lacks AVX2')
    tname = 'amd64_sysv_avx2' if use_avx2 else 'amd64_sysv'
    opts = CompileOptions(vectorize=True, vectorize_fast_math=True, textonly=True)
    mod = _compile_il_asm(MIXED_IL, tname, options=opts)
    probe = link_module(Amd64Linker(), mod, base=0)
    exe = map_executable(bytes(len(probe.data)))
    try:
        img = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(img.data, 0)
        p = ct.c_void_p
        widen_u8_i32 = ct.CFUNCTYPE(None, p, p, ct.c_int64)(img.address_of('widen_u8_i32'))
        widen_i16_i64 = ct.CFUNCTYPE(None, p, p, ct.c_int64)(img.address_of('widen_i16_i64'))
        f32_via_f64 = ct.CFUNCTYPE(None, p, p, p, ct.c_int64, ct.c_double)(img.address_of('f32_via_f64'))
        cvt_i32_f64 = ct.CFUNCTYPE(None, p, p, ct.c_int64)(img.address_of('cvt_i32_f64'))
        cvt_f64_i32 = ct.CFUNCTYPE(None, p, p, ct.c_int64)(img.address_of('cvt_f64_i32'))
        sum_u8_i64 = ct.CFUNCTYPE(ct.c_int64, p, ct.c_int64)(img.address_of('sum_u8_i64'))
        sum_f32_f64 = ct.CFUNCTYPE(ct.c_double, p, ct.c_int64)(img.address_of('sum_f32_f64'))
        blend_u8 = ct.CFUNCTYPE(None, p, p, p, ct.c_int64)(img.address_of('blend_u8'))
        abs_all = ct.CFUNCTYPE(None, p, p, p, p, ct.c_int64)(img.address_of('abs_all_f64_i64'))
        stencil = ct.CFUNCTYPE(None, p, p, ct.c_int32)(img.address_of('stencil_f64'))

        for n in (0, 1, 2, 3, 4, 7, 8, 9, 15, 16, 17, 33):
            u8a = (ct.c_uint8 * 40)(*[(i * 37 + 11) & 0xFF for i in range(40)])
            u8b = (ct.c_uint8 * 40)(*[(i * 53 + 200) & 0xFF for i in range(40)])
            o32 = (ct.c_int32 * 40)(*([-99] * 40))
            widen_u8_i32(ct.addressof(u8a), ct.addressof(o32), n)
            assert [o32[i] for i in range(n)] == [u8a[i] + 1000 for i in range(n)]
            assert all(o32[i] == -99 for i in range(n, 40))

            h16 = (ct.c_int16 * 40)(*[((i * 12345) & 0xFFFF) - 32768 for i in range(40)])
            o64 = (ct.c_int64 * 40)()
            widen_i16_i64(ct.addressof(h16), ct.addressof(o64), n)
            assert [o64[i] for i in range(n)] == [h16[i] + 100000 for i in range(n)]

            fa = (ct.c_float * 40)(*[float((i % 9) - 4) * 0.5 for i in range(40)])
            fb = (ct.c_float * 40)(*[float((i % 7) - 3) * 0.25 for i in range(40)])
            fo = (ct.c_float * 40)()
            f32_via_f64(ct.addressof(fa), ct.addressof(fb), ct.addressof(fo), n, 2.5)
            assert [fo[i] for i in range(n)] == [float(ct.c_float(fa[i] * 2.5 + fb[i]).value) for i in range(n)]

            ia = (ct.c_int32 * 40)(*[i * 1000003 - 5000000 for i in range(40)])
            do = (ct.c_double * 40)()
            cvt_i32_f64(ct.addressof(ia), ct.addressof(do), n)
            assert [do[i] for i in range(n)] == [float(ia[i]) * 0.5 for i in range(n)]

            da = (ct.c_double * 40)(*[float(i * 3 - 50) * 0.7 for i in range(40)])
            io_buf = (ct.c_int32 * 40)()
            cvt_f64_i32(ct.addressof(da), ct.addressof(io_buf), n)
            assert [io_buf[i] for i in range(n)] == [int(da[i]) for i in range(n)]

            assert sum_u8_i64(ct.addressof(u8a), n) == sum(u8a[i] for i in range(n))
            assert sum_f32_f64(ct.addressof(fa), n) == sum(float(fa[i]) for i in range(n))

            bo = (ct.c_uint8 * 40)()
            blend_u8(ct.addressof(u8a), ct.addressof(u8b), ct.addressof(bo), n)
            assert [bo[i] for i in range(n)] == [((u8a[i] + u8b[i]) >> 1) & 0xFF for i in range(n)]

            ad = (ct.c_double * 40)(*([-0.0 if i == 0 else float(i - 17) * 0.5 for i in range(40)]))
            od = (ct.c_double * 40)()
            ai64 = (ct.c_int64 * 40)(*[-(1 << 63) if i == 1 else (i - 15) * 1000000007 for i in range(40)])
            oi64 = (ct.c_int64 * 40)()
            abs_all(ct.addressof(ad), ct.addressof(od), ct.addressof(ai64), ct.addressof(oi64), n)
            assert [od[i] for i in range(n)] == [abs(ad[i]) for i in range(n)]
            if n > 0:
                import math
                assert math.copysign(1.0, od[0]) == 1.0
            exp_i64 = [x if x == -(1 << 63) else abs(x) for x in [ai64[i] for i in range(n)]]
            assert [oi64[i] for i in range(n)] == exp_i64

            st_in = (ct.c_double * 40)(*[float(i) * 0.5 for i in range(40)])
            st_out = (ct.c_double * 40)(*([99.0] * 40))
            stencil(ct.addressof(st_in), ct.addressof(st_out), n)
            for i in range(1, max(1, n - 1)):
                assert st_out[i] == st_in[i - 1] + st_in[i] + st_in[i + 1]

        # CRITICAL SOUNDNESS CHECK: mixed-stride aliasing (out_u32 == in_u8 in-place!).
        # Scalar iter 0 writes bytes 0..3 overwriting in_u8[1..3], so iter 1 MUST see the written byte!
        buf = (ct.c_uint8 * 256)(*[(i * 29 + 7) & 0xFF for i in range(256)])
        exp_buf = bytearray(buf)
        n_ov = 25
        for i in range(n_ov):
            v = exp_buf[i] + 1000
            exp_buf[4 * i:4 * i + 4] = int(v).to_bytes(4, 'little', signed=True)
        widen_u8_i32(ct.addressof(buf), ct.addressof(buf), n_ov)
        assert bytes(buf) == bytes(exp_buf), 'mixed-stride in-place overlap miscompiled!'

        # Partial mixed-stride overlap: out_u32 starts 10 bytes after in_u8 (overlaps in_u8[10..24])!
        buf2 = (ct.c_uint8 * 256)(*[(i * 31 + 3) & 0xFF for i in range(256)])
        exp_buf2 = bytearray(buf2)
        for i in range(n_ov):
            v = exp_buf2[i] + 1000
            exp_buf2[10 + 4 * i:14 + 4 * i] = int(v).to_bytes(4, 'little', signed=True)
        widen_u8_i32(ct.addressof(buf2), ct.addressof(buf2) + 10, n_ov)
        assert bytes(buf2) == bytes(exp_buf2), 'mixed-stride partial overlap miscompiled!'

        # In-place stencil overlap (`out == a` -> loop-carried RAW dependence on a[i-1]!) MUST fall back to scalar!
        st_ov = (ct.c_double * 40)(*[float(i + 1) * 0.25 for i in range(40)])
        st_exp = list(st_ov)
        for i in range(1, 25):
            st_exp[i] = st_exp[i - 1] + st_exp[i] + st_exp[i + 1]
        stencil(ct.addressof(st_ov), ct.addressof(st_ov), 26)
        assert list(st_ov) == st_exp, 'in-place stencil RAW dependence miscompiled!'
    finally:
        exe.close()


@pytest.mark.skipif(not have_arm64_runner(), reason='aarch64 linker/qemu not available')
def test_vect_mixed_width_qemu_arm64():
    """Differential execution of MIXED_IL (vectorized vs scalar ref) on ARM64 NEON under qemu-aarch64."""

    harness_il = """
function $init_bytes(l %m1, l %m2, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @loop %i1
\t%v0 =l mul %i, 37
\t%v =l add %v0, 11
\t%p1 =l add %m1, %i
\t%p2 =l add %m2, %i
\tstoreb %v, %p1
\tstoreb %v, %p2
\t%i1 =l add %i, 1
\t%c =w csltl %i1, %n
\tjnz %c, @loop, @end
@end
\tret
}

function w $memeq_b(l %a, l %b, l %n) {
@start
\tjmp @loop
@loop
\t%i =l phi @start 0, @cont %i1
\t%pa =l add %a, %i
\t%pb =l add %b, %i
\t%va =w loadub %pa
\t%vb =w loadub %pb
\t%eq =w ceqw %va, %vb
\tjnz %eq, @cont, @diff
@cont
\t%i1 =l add %i, 1
\t%c =w csltl %i1, %n
\tjnz %c, @loop, @ok
@diff
\tret 0
@ok
\tret 1
}

export function w $run_mixed_arm64() {
@start
\t%m1 =l alloc16 512
\t%m2 =l alloc16 512
\t%o1 =l alloc16 512
\t%o2 =l alloc16 512
\tcall $init_bytes(l %m1, l %m2, l 512)
\tcall $init_bytes(l %o1, l %o2, l 512)
\tcall $widen_u8_i32(l %m1, l %o1, l 25)
\tcall $widen_u8_i32_ref(l %m2, l %o2, l 25)
\t%ok1 =w call $memeq_b(l %o1, l %o2, l 512)
\tjnz %ok1, @t2, @f1
@t2
\tcall $init_bytes(l %m1, l %m2, l 512)
\tcall $widen_u8_i32(l %m1, l %m1, l 25)
\tcall $widen_u8_i32_ref(l %m2, l %m2, l 25)
\t%ok2 =w call $memeq_b(l %m1, l %m2, l 512)
\tjnz %ok2, @t3, @f2
@t3
\tcall $init_bytes(l %m1, l %m2, l 512)
\t%s1 =l call $sum_u8_i64(l %m1, l 29)
\t%s2 =l call $sum_u8_i64_ref(l %m2, l 29)
\t%ok3 =w ceql %s1, %s2
\tjnz %ok3, @t4, @f3
@t4
\tcall $init_bytes(l %m1, l %m2, l 512)
\tcall $init_bytes(l %o1, l %o2, l 512)
\t%m1b =l add %m1, 64
\t%m2b =l add %m2, 64
\tcall $blend_u8(l %m1, l %m1b, l %o1, l 33)
\tcall $blend_u8_ref(l %m2, l %m2b, l %o2, l 33)
\t%ok4 =w call $memeq_b(l %o1, l %o2, l 512)
\tjnz %ok4, @t5, @f4
@t5
\tcall $init_bytes(l %m1, l %m2, l 512)
\tcall $init_bytes(l %o1, l %o2, l 512)
\tcall $widen_i16_i64(l %m1, l %o1, l 17)
\tcall $widen_i16_i64_ref(l %m2, l %o2, l 17)
\t%ok5 =w call $memeq_b(l %o1, l %o2, l 512)
\tjnz %ok5, @t6, @f5
@t6
\tcall $init_bytes(l %m1, l %m2, l 512)
\tcall $init_bytes(l %o1, l %o2, l 512)
\tcall $cvt_i32_f64(l %m1, l %o1, l 17)
\tcall $cvt_i32_f64_ref(l %m2, l %o2, l 17)
\t%ok6 =w call $memeq_b(l %o1, l %o2, l 512)
\tjnz %ok6, @ok, @f6
@ok
\tret 42
@f1
\tret 1
@f2
\tret 2
@f3
\tret 3
@f4
\tret 4
@f5
\tret 5
@f6
\tret 6
}
"""
    target = arm64_targ.t_arm64()
    out = io.StringIO()
    drv_vec = Driver(target, out, options=CompileOptions(vectorize=True, vectorize_fast_math=True))
    drv_vec.parse(io.StringIO(MIXED_IL), '-')
    drv_ref = Driver(target, out, options=CompileOptions(vectorize=False), emit_state=drv_vec.emit_state)
    drv_ref.parse(io.StringIO(_rename_funcs(MIXED_IL, '_ref') + '\n' + harness_il), '-')
    nn(target.emitfin)(target, drv_vec.emit_state, out)
    start_stub = (
        '.text\n'
        '.globl _start\n'
        '_start:\n'
        '\tbl run_mixed_arm64\n'
        '\tmov x8, #93\n'
        '\t.word 0xd4000001\n'
    )
    mod = assemble_text(start_stub + out.getvalue(), Arch.ARM64, dialect=AsmDialect.ELF)
    rc = link_elf_and_run_arm64(ElfWriter(Arch.ARM64).write(mod))
    assert rc == 42, f'arm64 qemu mixed-width differential failed with exit code {rc}'
