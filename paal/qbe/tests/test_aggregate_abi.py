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
