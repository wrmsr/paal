"""Check argument and result classification against a C caller and callee."""
import subprocess

import pytest

from . import fuzz


def _run(tmp_path, target, il, c, *, direct=False, fast=False):
    if direct:
        code = tmp_path / 'callee.o'
        code.write_bytes(fuzz.compile_object(il, target, fast=fast))
    else:
        code = tmp_path / 'callee.s'
        code.write_text(fuzz.compile_text(il, target))

    pair = fuzz.runner(target)
    if pair is None:
        pytest.skip(f'no toolchain for {target}')
    cc, run = pair
    driver = tmp_path / 'driver.c'
    driver.write_text(c)
    exe = tmp_path / 'test.exe'
    subprocess.run([*cc, '-O1', str(driver), str(code), '-o', str(exe)], check=True)
    subprocess.run([*run, str(exe)], check=True, timeout=60)


@pytest.mark.parametrize('direct', [False, True])
def test_sysv_tail_padding_takes_no_register(tmp_path, direct):
    # The second eightbyte has no fields. Its presence in the object must not
    # change the register used for the next double, including in a variadic call.
    _run(tmp_path, 'amd64', """
type :i = align 16 { w }
type :f = align 16 { s }
export function w $send(l %p) {
@start
    %v =w call $receive(w 1, ..., :i %p, d d_3.5)
    ret %v
}
export function d $after(:f %x, d %y) {
@start
    ret %y
}
export function :f $round_trip(:f %x) {
@start
    %r =:f call $increment(:f %x)
    ret %r
}
""", """
#include <stdarg.h>
typedef struct __attribute__((aligned(16))) { int x; } I;
typedef struct __attribute__((aligned(16))) { float x; } F;
extern int send(I *);
extern double after(F, double);
extern F round_trip(F);
int receive(int n, ...) {
    va_list ap;
    va_start(ap, n);
    I i = va_arg(ap, I);
    double d = va_arg(ap, double);
    va_end(ap);
    return i.x == 22 && d == 3.5;
}
F increment(F f) { f.x += 1; return f; }
int main(void) {
    I i = {22};
    F f = {4.25f};
    if (!send(&i)) return 1;
    if (after(f, 3.5) != 3.5) return 2;
    if (round_trip(f).x != 5.25f) return 3;
    return 0;
}
""", direct=direct)


def test_rv64_aggregate_registers(tmp_path):
    # Flatten nested fields at their true offsets, including when the mixed
    # aggregate needs the last available register of each kind.
    _run(tmp_path, 'rv64', """
type :inner = { w }
type :pair = { :inner, s }
export function :pair $nested(l %p) {
@start
    ret %p
}
export function w $last(l %p) {
@start
    %r =w call $receive(l 1, l 2, l 3, l 4, l 5, l 6, l 7, d 0, d 0, d 0, d 0, d 0, d 0, d 0, :pair %p, l 12, d d_25)
    ret %r
}
""", """
typedef struct { int i; } I;
typedef struct { I a; float b; } P;
extern P nested(P *);
extern int last(P *);
int receive(long a, long b, long c, long d, long e, long f, long g,
            double h, double i, double j, double k, double l, double m, double n, P p, long x, double y) {
    return p.a.i == 77 && p.b == 28.25f && x == 12 && y == 25;
}
int main(void) {
    P p = {{77}, 28.25f};
    P q = nested(&p);
    if (q.a.i != 77 || q.b != 28.25f) return 1;
    if (!last(&p)) return 2;
    return 0;
}
""")


def test_rv64_variadic_and_aligned_pairs(tmp_path):
    # Start the variadic pair after a0, a6 or the first stack word. The pair
    # must skip a1, skip a7, or skip one word of stack padding, respectively.
    _run(tmp_path, 'rv64', """
type :f = { s, s }
type :pair = align 16 { l, l }
export function w $floats(l %p) {
@start
    %r =w call $via_f(w 0, ..., :f %p, l 17)
    ret %r
}
export function w $regs(l %p) {
@start
    %r =w call $via(w 0, ..., :pair %p, l 17)
    ret %r
}
export function w $end(l %p) {
@start
    %r =w call $via(w 6, ..., l 1, l 2, l 3, l 4, l 5, l 6, :pair %p, l 17)
    ret %r
}
export function w $stack(l %p) {
@start
    %r =w call $via(w 8, ..., l 1, l 2, l 3, l 4, l 5, l 6, l 7, l 8, :pair %p, l 17)
    ret %r
}
export function l $incoming(l %a, l %b, l %c, l %d, l %e, l %f, l %g, l %h, l %i, :pair %p, l %j) {
@start
    %x =l loadl %p
    %v =l sub %x, %j
    ret %v
}
""", """
#include <stdarg.h>
typedef struct { float x, y; } F;
typedef struct __attribute__((aligned(16))) { long x, y; } P;
extern int floats(F *);
extern int regs(P *), end(P *), stack(P *);
extern long incoming(long, long, long, long, long, long, long, long, long, P, long);
int via_f(int n, ...) {
    va_list ap;
    va_start(ap, n);
    F f = va_arg(ap, F);
    long k = va_arg(ap, long);
    va_end(ap);
    return f.x == 3.5f && f.y == 7.75f && k == 17;
}
int via(int n, ...) {
    va_list ap;
    va_start(ap, n);
    for (int i = 0; i < n; i++) (void)va_arg(ap, long);
    P p = va_arg(ap, P);
    long k = va_arg(ap, long);
    va_end(ap);
    return p.x == 34 && p.y == 56 && k == 17;
}
int main(void) {
    F f = {3.5f, 7.75f};
    P p = {34, 56};
    if (!floats(&f)) return 1;
    if (!regs(&p)) return 2;
    if (!end(&p)) return 3;
    if (!stack(&p)) return 4;
    if (incoming(1, 2, 3, 4, 5, 6, 7, 8, 9, p, 17) != 17) return 5;
    return 0;
}
""")


@pytest.mark.parametrize('direct', [False, True])
def test_arm64_aligned_float_aggregates(tmp_path, direct):
    # Over-aligned float structs with tail or nested padding are not AAPCS64
    # HFAs and pass in integer registers; unpadded float structs and unions are
    # HFAs and pass in FP registers.
    _run(tmp_path, 'arm64', """
type :s8 = align 8 { s }
type :ss8 = align 8 { s, s }
type :sss8 = align 8 { s, s, s }
type :nest = { :s8, s }
type :u_hfa = { { s } { s, s } }
type :u_pad = align 8 { { s } }
type :u_bad = { { :s8 } { s, s } }
export function w $send_s8(l %p) {
@start
    %r =w call $recv_s8(l 11, :s8 %p, l 117, d d_3.25)
    ret %r
}
export function :s8 $echo_s8(l %a, :s8 %t, l %x, d %y) {
@start
    ret %t
}
export function w $send_ss8(l %p) {
@start
    %r =w call $recv_ss8(l 11, :ss8 %p, l 117, d d_3.25)
    ret %r
}
export function w $send_sss8(l %p) {
@start
    %r =w call $recv_sss8(l 11, :sss8 %p, l 117, d d_3.25)
    ret %r
}
export function :sss8 $echo_sss8(l %a, :sss8 %t, l %x, d %y) {
@start
    ret %t
}
export function w $send_nest(l %p) {
@start
    %r =w call $recv_nest(l 11, :nest %p, l 117, d d_3.25)
    ret %r
}
export function w $send_u_hfa(l %p) {
@start
    %r =w call $recv_u_hfa(l 11, :u_hfa %p, l 117, d d_3.25)
    ret %r
}
export function w $send_u_pad(l %p) {
@start
    %r =w call $recv_u_pad(l 11, :u_pad %p, l 117, d d_3.25)
    ret %r
}
export function w $send_u_bad(l %p) {
@start
    %r =w call $recv_u_bad(l 11, :u_bad %p, l 117, d d_3.25)
    ret %r
}
""", """
typedef struct __attribute__((aligned(8))) { float x0; } S8;
typedef struct __attribute__((aligned(8))) { float x0, x1; } SS8;
typedef struct __attribute__((aligned(8))) { float x0, x1, x2; } SSS8;
typedef struct { S8 a; float b; } Nest;
typedef union { float a; struct { float x, y; } b; } UHfa;
typedef union __attribute__((aligned(8))) { float a; } UPad;
typedef union { S8 a; struct { float x, y; } b; } UBad;

extern int send_s8(S8 *), send_ss8(SS8 *), send_sss8(SSS8 *);
extern int send_nest(Nest *), send_u_hfa(UHfa *), send_u_pad(UPad *), send_u_bad(UBad *);
extern S8 echo_s8(long, S8, long, double);
extern SSS8 echo_sss8(long, SSS8, long, double);

int recv_s8(long a, S8 t, long x, double y) {
    return a == 11 && t.x0 == 7.5f && x == 117 && y == 3.25;
}
int recv_ss8(long a, SS8 t, long x, double y) {
    return a == 11 && t.x0 == 7.5f && t.x1 == 8.25f && x == 117 && y == 3.25;
}
int recv_sss8(long a, SSS8 t, long x, double y) {
    return a == 11 && t.x0 == 7.5f && t.x1 == 8.25f && t.x2 == 9.5f && x == 117 && y == 3.25;
}
int recv_nest(long a, Nest t, long x, double y) {
    return a == 11 && t.a.x0 == 7.5f && t.b == 9.5f && x == 117 && y == 3.25;
}
int recv_u_hfa(long a, UHfa t, long x, double y) {
    return a == 11 && t.b.x == 7.5f && t.b.y == 8.25f && x == 117 && y == 3.25;
}
int recv_u_pad(long a, UPad t, long x, double y) {
    return a == 11 && t.a == 7.5f && x == 117 && y == 3.25;
}
int recv_u_bad(long a, UBad t, long x, double y) {
    return a == 11 && t.b.x == 7.5f && t.b.y == 8.25f && x == 117 && y == 3.25;
}
int main(void) {
    S8 s8 = {7.5f};
    SS8 ss8 = {7.5f, 8.25f};
    SSS8 sss8 = {7.5f, 8.25f, 9.5f};
    Nest nest = {{7.5f}, 9.5f};
    UHfa u_hfa; u_hfa.b.x = 7.5f; u_hfa.b.y = 8.25f;
    UPad u_pad = {7.5f};
    UBad u_bad; u_bad.b.x = 7.5f; u_bad.b.y = 8.25f;
    if (!send_s8(&s8)) return 1;
    if (echo_s8(11, s8, 117, 3.25).x0 != 7.5f) return 2;
    if (!send_ss8(&ss8)) return 3;
    if (!send_sss8(&sss8)) return 4;
    SSS8 r3 = echo_sss8(11, sss8, 117, 3.25);
    if (r3.x0 != 7.5f || r3.x1 != 8.25f || r3.x2 != 9.5f) return 5;
    if (!send_nest(&nest)) return 6;
    if (!send_u_hfa(&u_hfa)) return 7;
    if (!send_u_pad(&u_pad)) return 8;
    if (!send_u_bad(&u_bad)) return 9;
    return 0;
}
""", direct=direct)


@pytest.mark.parametrize(('target', 'direct', 'fast'), [
    ('amd64', False, False),
    ('amd64', True, False),
    ('amd64', True, True),
    ('arm64', False, False),
    ('arm64', True, False),
    ('arm64', True, True),
    ('rv64', False, False),
])
def test_aggregate_loads_stay_within_object_bounds(tmp_path, target, direct, fast):
    # Place each aggregate right before an unreadable guard page so any
    # over-read during register/stack argument setup or return faults.
    long_args = ', '.join(['l 1'] * 9 + ['d d_1'] * 9)
    long_types = ', '.join([f'long x{i}' for i in range(9)] + [f'double d{i}' for i in range(9)])
    shapes = [*((f'b {n}', f'unsigned char bytes[{n}]', n) for n in range(1, 17))]
    shapes += [
        ('s', 'float f[1]', 4),
        ('s 3', 'float f[3]', 12),
        ('b 20', 'unsigned char bytes[20]', 20),
        ('b 31', 'unsigned char bytes[31]', 31),
    ]
    c_parts = ["""
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
static unsigned char expected[32];
"""]
    q_parts = []
    calls = []
    for i, (qfield, cfield, size) in enumerate(shapes):
        c_parts.append(f"""
typedef struct {{ {cfield}; }} T{i};
int recv{i}(T{i} t) {{ return memcmp(expected, &t, {size}); }}
int recvstack{i}({long_types}, T{i} t) {{ return memcmp(expected, &t, {size}); }}
extern T{i} pick{i}(void *);
extern int send{i}(void *), sendstack{i}(void *);
""")
        q_parts.append(f"""
type :t{i} = {{ {qfield} }}
export function :t{i} $pick{i}(l %p) {{
@start
    ret %p
}}
export function w $send{i}(l %p) {{
@start
    %ans =w call $recv{i}(:t{i} %p)
    ret %ans
}}
export function w $sendstack{i}(l %p) {{
@start
    %ans =w call $recvstack{i}({long_args}, :t{i} %p)
    ret %ans
}}
""")
        calls.append(f"""    {{
        unsigned char *p = limit - {size};
        memcpy(p, expected, {size});
        T{i} out = pick{i}(p);
        if (memcmp(&out, expected, {size})) return {i * 3 + 1};
        if (send{i}(p)) return {i * 3 + 2};
        if (sendstack{i}(p)) return {i * 3 + 3};
    }}""")

    c_parts.append(
        'int main(void) {\n'
        '    long page = sysconf(_SC_PAGESIZE);\n'
        '    unsigned char *m = mmap(\n'
        '        NULL, (size_t)page * 2, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);\n'
        '    if (m == MAP_FAILED || mprotect(m + page, (size_t)page, PROT_NONE)) return 99;\n'
        '    unsigned char *limit = m + page;\n'
        '    for (int j = 0; j < 32; j++) expected[j] = (unsigned char)((j * 163 + 101) & 255);\n'
        + '\n'.join(calls)
        + '\n    return 0;\n}\n',
    )
    _run(tmp_path, target, ''.join(q_parts), '\n'.join(c_parts), direct=direct, fast=fast)


def test_amd64_win_abi_stack_floats_small_structs_and_xmm_callee_saved(tmp_path):
    """Regression test for BUG-58 (amd64_win stack floats, 8B stack slots, safe small loads, retregs, XMM6..15)."""

    import io
    import platform
    import shutil

    from ..arch.amd64.targ import t_amd64_win
    from ..arch.amd64.types import RAX
    from ..arch.amd64.types import XMM0
    from ..arch.amd64.winabi import amd64_winabi_retregs
    from ..driver import Driver
    from ..ir.check import nn
    from ..ir.types import CALL

    # 1. retregs must not mark XMM0 live on void CALL(0) and must report count 1 (not 2) for float return.
    p = [0, 0]
    assert amd64_winabi_retregs(CALL(0), p) == 0
    assert p == [0, 0]
    assert amd64_winabi_retregs(CALL(1), p) == (1 << RAX)
    assert p == [1, 0]
    assert amd64_winabi_retregs(CALL(2), p) == (1 << XMM0)
    assert p == [0, 1]

    # 2. Assembly checks (always run on Linux and Darwin):
    il = """
type :b1 = { b }
type :b3 = { b, b, b }
type :a16 = align 16 { l, l }

export function d $q_stack_fp(l %a0, d %f1, :b1 %s2, s %f3, l %a4, :b1 %s5, d %f6, s %f7) {
@start
    %v2 =l loadub %s2
    %v5 =l loadub %s5
    %f3d =d exts %f3
    %f7d =d exts %f7
    %s0 =d add %f1, %f3d
    %s1 =d add %s0, %f6
    %s2d =d add %s1, %f7d
    %i0 =l add %a0, %a4
    %i1 =l add %i0, %v2
    %i2 =l add %i1, %v5
    %id =d sltof %i2
    %r =d add %s2d, %id
    ret %r
}

export function d $q_call_c_stack_fp(:b1 %x, :b3 %y, :a16 %z) {
@start
    %r1 =d call $c_stack_fp(l 10, d d_2.5, :b1 %x, s s_3.25, l 40, :b1 %x, d d_5.5, s s_6.25)
    %r2 =:b1 call $c_ret_b1(:b1 %x)
    %r3 =:b3 call $c_ret_b3(:b3 %y)
    %r4 =:a16 call $c_ret_a16(:a16 %z)
    %v2 =l loadub %r2
    %v3 =l loadub %r3
    %v4 =l loadl %r4
    %sum =l add %v2, %v3
    %sum2 =l add %sum, %v4
    %sd =d sltof %sum2
    %out =d add %r1, %sd
    ret %out
}

export function d $q_leaf_xmm_clob(d %a0, d %a1, d %a2, d %a3, d %s4) {
@start
    %d0 =d add %a0, %s4
    %d1 =d add %a1, %s4
    %d2 =d mul %d0, %d1
    %d3 =d sub %d2, %a2
    %d4 =d div %d3, %a3
    %d5 =d add %d4, %d0
    %d6 =d add %d5, %d1
    %d7 =d add %d6, %d2
    %d8 =d add %d7, %d3
    %d9 =d add %d8, %d4
    %r0 =d add %d9, %d5
    %r1 =d add %r0, %d6
    %r2 =d add %r1, %d7
    %r3 =d add %r2, %d8
    ret %r3
}
"""
    out = io.StringIO()
    tgt = t_amd64_win()
    drv = Driver(tgt, out, False)
    drv.parse(io.StringIO(il), 'win_abi_test.ssa')
    nn(tgt.emitfin)(tgt, drv.emit_state, out)
    asm = out.getvalue()
    # Stack double/float parameters must never be loaded into GPRs or used with GPR operands in addsd.
    assert 'addsd %r' not in asm
    assert 'movups %xmm6' in asm

    # 3. Live native MS-ABI execution on Linux x86-64 when clang is available:
    cc = shutil.which('clang-18') or shutil.which('clang')
    if platform.system() != 'Linux' or platform.machine() != 'x86_64' or cc is None:
        return

    c = """
#include <math.h>
typedef struct { unsigned char a; } B1;
typedef struct { unsigned char a, b, c; } B3;
typedef struct __attribute__((aligned(16))) { long long a, b; } A16;

extern __attribute__((ms_abi)) double q_stack_fp(long long, double, B1, float, long long, B1, double, float);
extern __attribute__((ms_abi)) double q_call_c_stack_fp(B1, B3, A16);
extern __attribute__((ms_abi)) double q_leaf_xmm_clob(double, double, double, double, double);

__attribute__((ms_abi, noinline)) double c_stack_fp(
        long long a0, double f1, B1 s2, float f3, long long a4, B1 s5, double f6, float f7) {
    return (double)(a0 + a4 + s2.a + s5.a) + f1 + (double)f3 + f6 + (double)f7;
}
__attribute__((ms_abi, noinline)) B1 c_ret_b1(B1 x) { return x; }
__attribute__((ms_abi, noinline)) B3 c_ret_b3(B3 x) { return x; }
__attribute__((ms_abi, noinline)) A16 c_ret_a16(A16 x) { return x; }

__attribute__((ms_abi, noinline)) int run_all(void) {
    B1 x = {7};
    B3 y = {11, 22, 33};
    A16 z = {100, 200};
    double g1 = q_stack_fp(10, 2.5, x, 3.25f, 40, x, 5.5, 6.25f);
    if (fabs(g1 - 81.5) > 1e-9) return 1;
    double g2 = q_call_c_stack_fp(x, y, z);
    if (fabs(g2 - (81.5 + 7 + 11 + 100)) > 1e-9) return 2;

    double x6=1.5, x7=2.5, x8=3.5, x9=4.5, x10=5.5, x11=6.5, x12=7.5, x13=8.5, x14=9.5, x15=10.5;
    asm volatile("" : "+x"(x6), "+x"(x7), "+x"(x8), "+x"(x9), "+x"(x10),
                      "+x"(x11), "+x"(x12), "+x"(x13), "+x"(x14), "+x"(x15));
    double g3 = q_leaf_xmm_clob(1.0, 2.0, 3.0, 4.0, 5.5);
    double sumx = x6+x7+x8+x9+x10+x11+x12+x13+x14+x15;
    if (fabs(sumx - 60.0) > 1e-9) return 3;
    if (g3 == 0.0) return 4;
    return 0;
}

int main(void) { return run_all(); }
"""
    s_file = tmp_path / 'win.s'
    c_file = tmp_path / 'driver.c'
    exe = tmp_path / 'win.exe'
    s_file.write_text(asm)
    c_file.write_text(c)
    subprocess.run([cc, '-O2', str(c_file), str(s_file), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=30)
