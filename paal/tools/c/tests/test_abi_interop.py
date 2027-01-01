"""
Cross-compiler C ABI interoperability torture tests between host `gcc` and `paal.tools.c`.

Verifies:
1. Byte-for-byte layout parity (`sizeof`, `_Alignof`, `offsetof`, and raw in-memory bit patterns) for per-field
   `_Alignas`/`aligned`/`packed`, mixed-storage-type & packed bitfields, and wide enums.
2. Mixed static linking of `gcc`-compiled `.o` + `paal.tools.c`-compiled `.o` via BOTH GNU `ld` (through `gcc`) and
   `paal.tools.c`'s own pure-Python `ElfLinker`, exercising full SysV AMD64 calling conventions (register+stack spills,
   small/FP/mixed/sret by-value structs, callbacks, varargs both directions, atomics, and `__thread` TLS).
3. Zero-link dynamic interop (`dlopen`/`dlsym`) in BOTH directions (`gcc` host <-> `paal.tools.c` `.so` and
   `paal.tools.c` host <-> `gcc` `.so`), reaching directly into each other's complex internal structs without linking
   together, plus `backtrace()` unwinding across the boundary.
4. Real CPython internal header ABI parity (`gcc` vs `paal.tools.c`) AND live zero-link inspection of live objects
   inside the GCC-compiled host Python interpreter from a `paal.tools.c`-compiled `.so` loaded via `ctypes.CDLL`.
"""
import ctypes
import os
import platform
import shutil
import stat
import subprocess
import sys
import sysconfig

import pytest

from ....utils import dataclasses as dc
from ..configs import CompileConfig
from ..configs import CrtMode
from ..configs import OptimizeConfig
from ..configs import OutputKind
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..errors import LinkError
from ..ir import IR_F32
from ..ir import IR_F64
from ..ir import IR_U8
from ..ir import IR_U64
from ..ir import AggType
from ..ir import IrModule
from ..ir import IrTypeDef
from ..ir import IrTypeField
from ..link import LinkInput
from ..probe import HostToolchainProber
from ..targets import target_darwin_arm64
from ..targets import target_linux_amd64
from ..targets import target_linux_arm64


_IS_LINUX_AMD64 = getattr(sys, 'platform') == 'linux' and platform.machine() in ('x86_64', 'amd64')
_HAS_GCC = shutil.which('gcc') is not None
_PY_INC = sysconfig.get_path('include') or ''
_HAS_CPY_INTERNAL = os.path.isdir(os.path.join(_PY_INC, 'internal'))


def _probe_host_bundle():
    return HostToolchainProber().probe()


def _write_exec(path: str, data: bytes) -> None:
    with open(path, 'wb') as f:
        f.write(data)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


##
# 1. Layout & bit-representation parity: per-field _Alignas/aligned/packed, mixed bitfields, wide enums.


_LAYOUT_PARITY_SRC = r"""
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

struct A1 { char a; _Alignas(16) int b; char c; };
struct A2 { char a; int b __attribute__((aligned(8))); };
struct __attribute__((packed)) A3 { char a; int b __attribute__((aligned(8))); };
struct A4 { char a; int b __attribute__((packed)); char c; };
struct __attribute__((packed)) A5 { char a; int b __attribute__((aligned(2))); };
struct A6 { char a; _Alignas(64) long b; char c; _Alignas(64) long d; };
union U1 { char a; _Alignas(32) int b; };

struct B1 { uint8_t a:4; uint32_t b:4; };
struct B2 { uint8_t a:4; uint32_t b:28; };
struct B3 { uint8_t a:4; uint32_t b:29; };
struct B4 { uint32_t a:20; uint16_t b:12; };
struct B5 { uint8_t a:1; int :0; uint8_t b:1; };
struct B6 { uint8_t a:1; int :3; };
struct B7 { uint8_t a:1; uint64_t b:1; };
struct B8 { uint8_t a; uint32_t b:4; };
struct B9 { uint8_t a; uint32_t b:24; };
struct B10 { uint8_t a; uint32_t b:25; };
struct B11 { int a:1; char b; };
struct B12 { uint8_t a; uint8_t b:4; uint32_t c:4; uint8_t d; };
struct BSigned { int32_t a:5; int16_t b:7; int8_t c:4; };
struct __attribute__((packed)) P1 { uint8_t a:4; uint32_t b:4; };
struct __attribute__((packed)) P2 { uint8_t a:4; uint16_t b:8; uint8_t c:4; };

enum E1 { E1_A = 0, E1_B = 1 };
enum E2 { E2_A = -1, E2_B = 1 };
enum E3 { E3_A = 0xFFFFFFFFU };
enum E4 { E4_A = 0x100000000ULL, E4_B };
enum E5 { E5_A = -1, E5_B = 0x80000000ULL };

static struct B1 g_b1 = { 0xA, 0x5 };
static struct B4 g_b4 = { 0x12345, 0xABC };
static struct B9 g_b9 = { 0x11, 0xABCDEF };
static struct BSigned g_bs = { -13, -45, -7 };
static struct P1 g_p1 = { 0xA, 0x5 };
static struct P2 g_p2 = { 0xA, 0xBC, 0x5 };

#define P(T) printf("%-14s sz=%2zu al=%2zu\n", #T, sizeof(T), _Alignof(T))
#define PO(T, F) printf("%-14s sz=%2zu al=%2zu off(%s)=%zu\n", #T, sizeof(T), _Alignof(T), #F, offsetof(T, F))

int main(void) {
    PO(struct A1, b);
    PO(struct A1, c);
    PO(struct A2, b);
    PO(struct A3, b);
    PO(struct A4, b);
    PO(struct A4, c);
    PO(struct A5, b);
    PO(struct A6, b);
    PO(struct A6, d);
    P(union U1);

    P(struct B1);
    P(struct B2);
    P(struct B3);
    P(struct B4);
    P(struct B5);
    P(struct B6);
    P(struct B7);
    P(struct B8);
    P(struct B9);
    P(struct B10);
    PO(struct B11, b);
    PO(struct B12, d);
    P(struct BSigned);
    P(struct P1);
    P(struct P2);

    P(enum E1);
    P(enum E2);
    P(enum E3);
    P(enum E4);
    P(enum E5);
    enum E4 e4_fwd = E4_B;
    printf("enum_signed=%d,%d,%d,%d,%d e4_sz=%zu e4_v=%llu e1_expr=%d\n",
        (enum E1)-1 < 0, (enum E2)-1 < 0, (enum E3)-1 < 0, (enum E4)-1 < 0, (enum E5)-1 < 0,
        sizeof(e4_fwd), (unsigned long long)e4_fwd, (E1_A - 1) < 0);

    // Static init raw bytes & reads
    printf(
        "static: b1=0x%02x(%u,%u) b4=0x%08x(0x%x,0x%x) b9=0x%08x(0x%x,0x%x) "
        "bs=(%d,%d,%d) p1=0x%02x(%u,%u) p2=0x%04x(0x%x,0x%x,0x%x)\n",
        *(uint8_t *)&g_b1, g_b1.a, g_b1.b,
        *(uint32_t *)&g_b4, g_b4.a, g_b4.b,
        *(uint32_t *)&g_b9, g_b9.a, g_b9.b,
        g_bs.a, g_bs.b, g_bs.c,
        *(uint8_t *)&g_p1, g_p1.a, g_p1.b,
        *(uint16_t *)&g_p2, g_p2.a, g_p2.b, g_p2.c);

    // Runtime mutation & reads
    struct B1 lb1 = {0};
    lb1.a = 0x3;
    lb1.b = 0xC;
    struct B4 lb4 = {0};
    lb4.a = 0x54321;
    lb4.b = 0x789;
    struct B11 lb11 = {0};
    lb11.a = -1;
    lb11.b = 0x5A;
    struct BSigned lbs = {0};
    lbs.a = -9;
    lbs.b = 37;
    lbs.c = -3;
    struct P2 lp2 = {0};
    lp2.a = 0xE;
    lp2.b = 0x73;
    lp2.c = 0x9;
    printf("local:  b1=0x%02x(%u,%u) b4=0x%08x(0x%x,0x%x) b11=(%d,0x%x) bs=(%d,%d,%d) p2=0x%04x(0x%x,0x%x,0x%x)\n",
        *(uint8_t *)&lb1, lb1.a, lb1.b,
        *(uint32_t *)&lb4, lb4.a, lb4.b,
        lb11.a, (unsigned char)lb11.b,
        lbs.a, lbs.b, lbs.c,
        *(uint16_t *)&lp2, lp2.a, lp2.b, lp2.c);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc')
def test_layout_parity_per_field_alignas_bitfields_and_wide_enums(tmp_path):
    src_path = os.path.join(str(tmp_path), 'layout_parity.c')
    with open(src_path, 'w', encoding='utf-8') as f:
        f.write(_LAYOUT_PARITY_SRC)

    gcc_exe = os.path.join(str(tmp_path), 'layout_gcc')
    subprocess.run(['gcc', '-std=gnu11', '-O2', src_path, '-o', gcc_exe], check=True, capture_output=True, text=True)
    gcc_out = subprocess.check_output([gcc_exe], text=True, timeout=10)

    bundle = _probe_host_bundle()
    _, linked = CompilerDriver().build_with_bundle(
        [SourceInput(src_path, _LAYOUT_PARITY_SRC)],
        bundle=bundle,
        optimize=OptimizeConfig(level=1),
    )
    xc_exe = os.path.join(str(tmp_path), 'layout_xc')
    _write_exec(xc_exe, linked.data)
    xc_out = subprocess.check_output([xc_exe], text=True, timeout=10)

    assert xc_out == gcc_out


##
# 2. Mixed static linking (`gcc` .o + `paal.tools.c` .o) via BOTH GNU ld and paal.tools.c's pure-Python ElfLinker.


_SHARED_ABI_H = r"""
#ifndef ABI_SHARED_H
#define ABI_SHARED_H

#include <stdarg.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdint.h>

typedef struct { uint8_t x; } S1;
typedef struct { uint8_t a, b, c; } S3;
typedef struct { int32_t a, b; } S8;
typedef struct { int32_t a, b, c; } S12;
typedef struct { int64_t a, b; } S16I;
typedef struct { double x, y; } S16D;
typedef struct { int64_t tag; double val; } S16M;
typedef struct { float a, b, c, d; } S16F;
typedef struct { int64_t a, b, c; } S24;
typedef struct { int64_t vals[8]; } S64;

enum WideKind {
    WK_NEG = -5,
    WK_ZERO = 0,
    WK_BIG = 0x123456789LL
};

struct __attribute__((packed)) PackedMeta {
    uint8_t ver;
    uint32_t magic;
    uint16_t flags;
};

typedef int64_t (*CallbackFn)(int64_t x, double y);

typedef struct SharedInternal {
    uint8_t lead;
    uint32_t bf_u : 12;
    int32_t bf_s : 12;
    struct PackedMeta meta;
    enum WideKind kind;
    union {
        struct {
            int32_t left;
            int32_t right;
        };
        int64_t pair_raw;
    };
    _Alignas(64) _Atomic long atomic_hits;
    CallbackFn cb;
    _Alignas(64) double tail_val;
    uint32_t count;
    int32_t elems[];
} SharedInternal;

// Defined in side_xc.c (compiled by paal.tools.c)
int64_t xc_many_ints(int64_t a, int64_t b, int64_t c, int64_t d, int64_t e,
                     int64_t f, int64_t g, int64_t h, int64_t i, int64_t j);
double xc_many_doubles(double a, double b, double c, double d, double e,
                       double f, double g, double h, double i, double j);
double xc_mixed_args(int a, double b, long c, float d, int e, double f,
                     long g, double h, int i, double j, long k, double l);
S1 xc_s1(S1 v);
S3 xc_s3(S3 v);
S8 xc_s8(S8 v);
S12 xc_s12(S12 v);
S16I xc_s16i(S16I v);
S16D xc_s16d(S16D v);
S16M xc_s16m(S16M v);
S16F xc_s16f(S16F v);
S24 xc_s24(S24 v);
S64 xc_s64(S64 v);
int64_t xc_mutate_shared(SharedInternal *st, int64_t delta);
int64_t xc_consume_va(int count, va_list ap);
int64_t xc_call_gcc_va(void);
int64_t xc_ping_pong(int depth, int64_t acc);
int64_t xc_tls_bump(int64_t delta);

// Defined in side_gcc.c (compiled by gcc)
int64_t gcc_many_ints(int64_t a, int64_t b, int64_t c, int64_t d, int64_t e,
                      int64_t f, int64_t g, int64_t h, int64_t i, int64_t j);
double gcc_many_doubles(double a, double b, double c, double d, double e,
                        double f, double g, double h, double i, double j);
S16D gcc_s16d(S16D v);
S16M gcc_s16m(S16M v);
S24 gcc_s24(S24 v);
int64_t gcc_consume_va(int count, va_list ap);
int64_t gcc_ping_pong(int depth, int64_t acc);
extern int64_t g_shared_global;
extern __thread int64_t g_shared_tls;

#endif
"""

_SIDE_XC_C = r"""
#include "abi_shared.h"
#include <stdarg.h>

int64_t xc_many_ints(int64_t a, int64_t b, int64_t c, int64_t d, int64_t e,
                     int64_t f, int64_t g, int64_t h, int64_t i, int64_t j) {
    return a*1 + b*2 + c*3 + d*4 + e*5 + f*6 + g*7 + h*8 + i*9 + j*10;
}

double xc_many_doubles(double a, double b, double c, double d, double e,
                       double f, double g, double h, double i, double j) {
    return a*1.0 + b*2.0 + c*3.0 + d*4.0 + e*5.0 + f*6.0 + g*7.0 + h*8.0 + i*9.0 + j*10.0;
}

double xc_mixed_args(int a, double b, long c, float d, int e, double f,
                     long g, double h, int i, double j, long k, double l) {
    return (double)a + b*2.0 + (double)c*3.0 + (double)d*4.0 + (double)e*5.0 + f*6.0
         + (double)g*7.0 + h*8.0 + (double)i*9.0 + j*10.0 + (double)k*11.0 + l*12.0;
}

S1 xc_s1(S1 v) { S1 r = { (uint8_t)(v.x + 11) }; return r; }
S3 xc_s3(S3 v) { S3 r = { (uint8_t)(v.a + 1), (uint8_t)(v.b + 2), (uint8_t)(v.c + 3) }; return r; }
S8 xc_s8(S8 v) { S8 r = { v.a * 2, v.b + 7 }; return r; }
S12 xc_s12(S12 v) { S12 r = { v.a + 1, v.b + 2, v.c + 3 }; return r; }
S16I xc_s16i(S16I v) { S16I r = { v.a + v.b, v.a - v.b }; return r; }
S16D xc_s16d(S16D v) { S16D r = { v.x * 1.5, v.y - 0.25 }; return r; }
S16M xc_s16m(S16M v) { S16M r = { v.tag ^ 0x55AA, v.val + 3.5 }; return r; }
S16F xc_s16f(S16F v) { S16F r = { v.a + 1.0f, v.b + 2.0f, v.c + 3.0f, v.d + 4.0f }; return r; }
S24 xc_s24(S24 v) { S24 r = { v.a + 10, v.b + 20, v.c + 30 }; return r; }
S64 xc_s64(S64 v) {
    S64 r;
    for (int k = 0; k < 8; k++) {
        r.vals[k] = v.vals[7 - k] + k;
    }
    return r;
}

int64_t xc_mutate_shared(SharedInternal *st, int64_t delta) {
    // Verify layout-sensitive reads from gcc-initialized struct, then mutate fields in place.
    int64_t before = (int64_t)st->lead
        + (int64_t)st->bf_u
        + (int64_t)st->bf_s
        + (int64_t)st->meta.ver
        + (int64_t)st->meta.magic
        + (int64_t)st->meta.flags
        + (int64_t)st->kind
        + (int64_t)st->left
        + (int64_t)st->right;

    st->bf_u = (st->bf_u + 17) & 0xFFFU;
    st->bf_s = -123;
    st->meta.flags ^= 0x0F0FU;
    st->kind = WK_NEG;
    st->left += 100;
    st->right -= 50;
    long prev_hits = atomic_fetch_add(&st->atomic_hits, delta);
    st->tail_val *= 2.0;
    int64_t elem_sum = 0;
    for (uint32_t i = 0; i < st->count; i++) {
        st->elems[i] += (int32_t)(i + 1);
        elem_sum += st->elems[i];
    }
    int64_t cb_res = st->cb(prev_hits, st->tail_val);

    // Call back into gcc-compiled functions with spills and structs too.
    int64_t gi = gcc_many_ints(1, 2, 3, 4, 5, 6, 7, 8, 9, 10);
    double gd = gcc_many_doubles(1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0);
    S16D s16d = gcc_s16d((S16D){ 2.0, 4.0 });
    S16M s16m = gcc_s16m((S16M){ 77, 1.25 });
    S24 s24 = gcc_s24((S24){ 100, 200, 300 });
    g_shared_global += 1000;
    return before + elem_sum + cb_res + gi + (int64_t)gd
         + (int64_t)(s16d.x + s16d.y) + s16m.tag + (int64_t)(s16m.val * 4.0)
         + s24.a + s24.b + s24.c;
}

int64_t xc_consume_va(int count, va_list ap) {
    int64_t total = 0;
    for (int i = 0; i < count; i++) {
        if ((i & 1) == 0) {
            total += va_arg(ap, int64_t) * (i + 1);
        } else {
            total += (int64_t)(va_arg(ap, double) * 10.0) * (i + 1);
        }
    }
    return total;
}

static int64_t xc_make_va_helper(int count, ...) {
    va_list ap;
    va_start(ap, count);
    int64_t r = gcc_consume_va(count, ap);
    va_end(ap);
    return r;
}

int64_t xc_call_gcc_va(void) {
    return xc_make_va_helper(
        10,
        (int64_t)11, 1.5, (int64_t)22, 2.5, (int64_t)33,
        3.5, (int64_t)44, 4.5, (int64_t)55, 5.5
    );
}

int64_t xc_ping_pong(int depth, int64_t acc) {
    if (depth <= 0) {
        return acc;
    }
    return gcc_ping_pong(depth - 1, acc * 3 + depth);
}

int64_t xc_tls_bump(int64_t delta) {
    g_shared_tls += delta;
    return g_shared_tls;
}
"""

_SIDE_GCC_C = r"""
#include "abi_shared.h"
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>

int64_t g_shared_global = 42;
__thread int64_t g_shared_tls = 700;

int64_t gcc_many_ints(int64_t a, int64_t b, int64_t c, int64_t d, int64_t e,
                      int64_t f, int64_t g, int64_t h, int64_t i, int64_t j) {
    return a*1 + b*2 + c*3 + d*4 + e*5 + f*6 + g*7 + h*8 + i*9 + j*10;
}

double gcc_many_doubles(double a, double b, double c, double d, double e,
                        double f, double g, double h, double i, double j) {
    return a*1.0 + b*2.0 + c*3.0 + d*4.0 + e*5.0 + f*6.0 + g*7.0 + h*8.0 + i*9.0 + j*10.0;
}

S16D gcc_s16d(S16D v) { return (S16D){ v.x + 10.0, v.y * 3.0 }; }
S16M gcc_s16m(S16M v) { return (S16M){ v.tag + 5, v.val * 2.0 }; }
S24 gcc_s24(S24 v) { return (S24){ v.a + 1, v.b + 2, v.c + 3 }; }

int64_t gcc_consume_va(int count, va_list ap) {
    int64_t total = 0;
    for (int i = 0; i < count; i++) {
        if ((i & 1) == 0) {
            total += va_arg(ap, int64_t) * (i + 1);
        } else {
            total += (int64_t)(va_arg(ap, double) * 10.0) * (i + 1);
        }
    }
    return total;
}

static int64_t gcc_call_xc_va(int count, ...) {
    va_list ap;
    va_start(ap, count);
    int64_t r = xc_consume_va(count, ap);
    va_end(ap);
    return r;
}

int64_t gcc_ping_pong(int depth, int64_t acc) {
    if (depth <= 0) {
        return acc;
    }
    return xc_ping_pong(depth - 1, acc * 2 + depth);
}

static int64_t my_callback(int64_t x, double y) {
    return x * 10 + (int64_t)y;
}

int main(void) {
    if (xc_many_ints(1, 2, 3, 4, 5, 6, 7, 8, 9, 10) != 385) return 1;
    if (fabs(xc_many_doubles(1, 2, 3, 4, 5, 6, 7, 8, 9, 10) - 385.0) > 1e-9) return 2;
    double mix = xc_mixed_args(1, 2.0, 3, 4.0f, 5, 6.0, 7, 8.0, 9, 10.0, 11, 12.0);
    if (fabs(mix - 650.0) > 1e-6) return 3;

    S1 r1 = xc_s1((S1){ 5 });
    S3 r3 = xc_s3((S3){ 10, 20, 30 });
    S8 r8 = xc_s8((S8){ -7, 9 });
    S12 r12 = xc_s12((S12){ 10, 20, 30 });
    S16I r16i = xc_s16i((S16I){ 100, 37 });
    S16D r16d = xc_s16d((S16D){ 4.0, 1.5 });
    S16M r16m = xc_s16m((S16M){ 0x1234, 2.5 });
    S16F r16f = xc_s16f((S16F){ 1.0f, 2.0f, 3.0f, 4.0f });
    S24 r24 = xc_s24((S24){ 1, 2, 3 });
    S64 r64 = xc_s64((S64){{ 10, 20, 30, 40, 50, 60, 70, 80 }});

    if (r1.x != 16) return 10;
    if (r3.a != 11 || r3.b != 22 || r3.c != 33) return 11;
    if (r8.a != -14 || r8.b != 16) return 12;
    if (r12.a != 11 || r12.b != 22 || r12.c != 33) return 13;
    if (r16i.a != 137 || r16i.b != 63) return 14;
    if (fabs(r16d.x - 6.0) > 1e-9 || fabs(r16d.y - 1.25) > 1e-9) return 15;
    if (r16m.tag != (0x1234 ^ 0x55AA) || fabs(r16m.val - 6.0) > 1e-9) return 16;
    if (fabsf(r16f.a - 2.0f) > 1e-6f || fabsf(r16f.d - 8.0f) > 1e-6f) return 17;
    if (r24.a != 11 || r24.b != 22 || r24.c != 33) return 18;
    if (r64.vals[0] != 80 || r64.vals[7] != 17) return 19;

    // Shared complex struct allocated on gcc side, mutated on paal.tools.c side.
    SharedInternal *st = aligned_alloc(64, sizeof(SharedInternal) + 4 * sizeof(int32_t));
    st->lead = 0x7A;
    st->bf_u = 300;
    st->bf_s = -456;
    st->meta.ver = 3;
    st->meta.magic = 0x102030;
    st->meta.flags = 0xA5A5;
    st->kind = WK_BIG;
    st->left = 500;
    st->right = 600;
    atomic_store(&st->atomic_hits, 99L);
    st->cb = my_callback;
    st->tail_val = 12.5;
    st->count = 4;
    st->elems[0] = 10; st->elems[1] = 20; st->elems[2] = 30; st->elems[3] = 40;

    int64_t mres = xc_mutate_shared(st, 5);
    if (st->bf_u != 317 || st->bf_s != -123) return 20;
    if (st->meta.flags != (0xA5A5 ^ 0x0F0F)) return 21;
    if (st->kind != WK_NEG) return 22;
    if (st->left != 600 || st->right != 550) return 23;
    if (atomic_load(&st->atomic_hits) != 104L) return 24;
    if (fabs(st->tail_val - 25.0) > 1e-9) return 25;
    if (st->elems[0] != 11 || st->elems[3] != 44) return 26;
    if (g_shared_global != 1042) return 27;

    int64_t va_g2x = gcc_call_xc_va(
        10,
        (int64_t)11, 1.5, (int64_t)22, 2.5, (int64_t)33,
        3.5, (int64_t)44, 4.5, (int64_t)55, 5.5
    );
    int64_t va_x2g = xc_call_gcc_va();
    if (va_g2x != va_x2g) return 28;

    int64_t pp = gcc_ping_pong(8, 1);
    int64_t tls1 = xc_tls_bump(23);
    if (tls1 != 723 || g_shared_tls != 723) return 29;

    printf("OK mres=%lld va=%lld pp=%lld tls=%lld\n",
        (long long)mres, (long long)va_g2x, (long long)pp, (long long)tls1);
    free(st);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc')
def test_mixed_object_linking_with_gcc_ld_and_paal_elflinker(tmp_path):
    td = str(tmp_path)
    hdr_path = os.path.join(td, 'abi_shared.h')
    xc_c = os.path.join(td, 'side_xc.c')
    gcc_c = os.path.join(td, 'side_gcc.c')
    with open(hdr_path, 'w', encoding='utf-8') as f:
        f.write(_SHARED_ABI_H)
    with open(xc_c, 'w', encoding='utf-8') as f:
        f.write(_SIDE_XC_C)
    with open(gcc_c, 'w', encoding='utf-8') as f:
        f.write(_SIDE_GCC_C)

    # Compile side_gcc.c with host gcc (-fPIC, emitting R_X86_64_TLSGD for __thread!).
    gcc_o = os.path.join(td, 'side_gcc.o')
    subprocess.run(
        ['gcc', '-std=gnu11', '-O2', '-fPIC', '-c', gcc_c, '-o', gcc_o],
        check=True,
        capture_output=True,
        text=True,
    )

    # Compile side_xc.c with paal.tools.c.
    bundle = _probe_host_bundle()
    drv = CompilerDriver()
    pp_cfg = dc.replace(bundle.preprocess, include_dirs=(*bundle.preprocess.include_dirs, td))
    xc_res = drv.compile_unit(
        SourceInput(xc_c, _SIDE_XC_C),
        config=CompileConfig(target=bundle.target, preprocess=pp_cfg, optimize=OptimizeConfig(level=1)),
        vfs=bundle.build_vfs(),
    )
    xc_o = os.path.join(td, 'side_xc.o')
    with open(xc_o, 'wb') as f:
        f.write(xc_res.object_bytes)

    # Pure gcc reference build for exact output oracle.
    ref_exe = os.path.join(td, 'ref_gcc')
    subprocess.run(
        ['gcc', '-std=gnu11', '-O2', gcc_c, xc_c, '-lm', '-o', ref_exe],
        check=True,
        capture_output=True,
        text=True,
    )
    ref_out = subprocess.check_output([ref_exe], text=True, timeout=10)
    assert ref_out.startswith('OK ')

    # (a) Link mixed .o files using host gcc / GNU ld!
    ld_exe = os.path.join(td, 'mixed_ld')
    subprocess.run(
        ['gcc', gcc_o, xc_o, '-lm', '-o', ld_exe],
        check=True,
        capture_output=True,
        text=True,
    )
    ld_out = subprocess.check_output([ld_exe], text=True, timeout=10)
    assert ld_out == ref_out

    # (b) Link the exact same mixed .o files using paal.tools.c's own pure-Python ElfLinker!
    with open(gcc_o, 'rb') as f:
        gcc_obj_bytes = f.read()
    base_link = bundle.effective_link
    link_cfg = dc.replace(base_link, libraries=tuple(dict.fromkeys([*base_link.libraries, 'm'])))
    linked = drv.link_units(
        [
            LinkInput(name='side_gcc.o', raw_bytes=gcc_obj_bytes),
            LinkInput(name='side_xc.o', raw_bytes=xc_res.object_bytes),
        ],
        config=link_cfg,
        vfs=bundle.build_vfs(),
    )
    elflink_exe = os.path.join(td, 'mixed_elflink')
    _write_exec(elflink_exe, linked.data)
    elflink_out = subprocess.check_output([elflink_exe], text=True, timeout=10)
    assert elflink_out == ref_out


##
# 3. Zero-link dynamic interop (dlopen/dlsym) in BOTH directions + cross-boundary backtrace() unwinding.


_DLOPEN_HDR = r"""
#ifndef DLOPEN_INTEROP_H
#define DLOPEN_INTEROP_H

#include <stdatomic.h>
#include <stdint.h>

typedef struct {
    int64_t code;
    double score;
} PluginResult;

typedef int64_t (*HostVtableFn)(void *ctx, int64_t arg);

typedef struct HostState {
    uint8_t tag;
    uint32_t flags : 11;
    int32_t bias : 9;
    _Alignas(64) _Atomic long seq;
    HostVtableFn on_event;
    int64_t (*capture_bt)(void);
    _Alignas(64) double scale;
    int64_t values[4];
} HostState;

#endif
"""

_DLOPEN_PLUGIN_C = r"""
#include "dlopen_interop.h"

__attribute__((noinline))
static PluginResult plugin_inner(HostState *st, int64_t delta) {
    int64_t old_seq = atomic_fetch_add(&st->seq, delta);
    st->flags = (st->flags + 5) & 0x7FFU;
    st->bias = -77;
    st->values[2] += old_seq;
    int64_t ev = st->on_event(st, st->values[2]);
    int64_t bt_frames = st->capture_bt();
    PluginResult r = {
        .code = ev + bt_frames,
        .score = st->scale * (double)(old_seq + delta),
    };
    return r;
}

PluginResult plugin_touch(HostState *st, int64_t delta) {
    return plugin_inner(st, delta);
}
"""

_DLOPEN_HOST_C = r"""
#include "dlopen_interop.h"
#include <dlfcn.h>
#include <execinfo.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

typedef PluginResult (*TouchFn)(HostState *st, int64_t delta);

static int64_t host_on_event(void *ctx, int64_t arg) {
    HostState *st = (HostState *)ctx;
    return arg + (int64_t)st->tag + (int64_t)st->flags + (int64_t)st->bias;
}

__attribute__((noinline))
static int64_t host_capture_bt(void) {
    void *frames[32];
    int n = backtrace(frames, 32);
    return (int64_t)n;
}

int main(int argc, char **argv) {
    if (argc < 2) return 99;
    void *h = dlopen(argv[1], RTLD_NOW);
    if (!h) {
        fprintf(stderr, "dlopen failed: %s\n", dlerror());
        return 98;
    }
    TouchFn fn = (TouchFn)dlsym(h, "plugin_touch");
    if (!fn) {
        fprintf(stderr, "dlsym failed: %s\n", dlerror());
        return 97;
    }
    HostState *st = aligned_alloc(64, sizeof(HostState));
    st->tag = 19;
    st->flags = 100;
    st->bias = -12;
    atomic_store(&st->seq, 40L);
    st->on_event = host_on_event;
    st->capture_bt = host_capture_bt;
    st->scale = 2.5;
    st->values[0] = 1; st->values[1] = 2; st->values[2] = 300; st->values[3] = 4;

    PluginResult r = fn(st, 7);
    if (st->flags != 105) return 1;
    if (st->bias != -77) return 2;
    if (atomic_load(&st->seq) != 47L) return 3;
    if (st->values[2] != 340) return 4;
    if (fabs(r.score - 117.5) > 1e-9) return 5;
    // ev = 340 + 19 + 105 - 77 = 387; bt_frames must be >= 4 (host_capture_bt -> plugin_inner -> plugin_touch -> main)
    int64_t bt_frames = r.code - 387;
    if (bt_frames < 4) {
        fprintf(stderr, "too few unwound frames across boundary: %lld\n", (long long)bt_frames);
        return 6;
    }
    printf("OK seq=%ld v2=%lld score=%.1f bt=%lld\n",
        atomic_load(&st->seq), (long long)st->values[2], r.score, (long long)bt_frames);
    dlclose(h);
    free(st);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc')
def test_zero_link_dlopen_shared_internals_both_directions(tmp_path):
    td = str(tmp_path)
    hdr = os.path.join(td, 'dlopen_interop.h')
    plug_c = os.path.join(td, 'plugin.c')
    host_c = os.path.join(td, 'host.c')
    for p, txt in [(hdr, _DLOPEN_HDR), (plug_c, _DLOPEN_PLUGIN_C), (host_c, _DLOPEN_HOST_C)]:
        with open(p, 'w', encoding='utf-8') as f:
            f.write(txt)

    bundle = _probe_host_bundle()
    drv = CompilerDriver()

    # Build gcc host + gcc plugin
    gcc_host = os.path.join(td, 'host_gcc')
    gcc_so = os.path.join(td, 'plugin_gcc.so')
    subprocess.run(['gcc', '-std=gnu11', '-O2', host_c, '-ldl', '-o', gcc_host], check=True)
    subprocess.run(['gcc', '-std=gnu11', '-O2', '-shared', '-fPIC', plug_c, '-o', gcc_so], check=True)

    # Build paal.tools.c host + paal.tools.c plugin (.so) -- completely independent, never linked against gcc outputs!
    _, xc_host_out = drv.build_with_bundle(
        [SourceInput(host_c, _DLOPEN_HOST_C)],
        bundle=bundle,
        extra_include_dirs=(td,),
        extra_libraries=('dl', 'm'),
    )
    xc_host = os.path.join(td, 'host_xc')
    _write_exec(xc_host, xc_host_out.data)

    _, xc_so_out = drv.build_shared_library(
        [SourceInput(plug_c, _DLOPEN_PLUGIN_C)],
        bundle=bundle,
        soname='plugin_xc.so',
        extra_include_dirs=(td,),
    )
    xc_so = os.path.join(td, 'plugin_xc.so')
    with open(xc_so, 'wb') as f:
        f.write(xc_so_out.data)

    # Direction 1: GCC host executable dlopens paal.tools.c-compiled .so and shares raw HostState*!
    out_g2x = subprocess.check_output([gcc_host, xc_so], text=True, timeout=10)
    assert out_g2x.startswith('OK seq=47 v2=340 score=117.5 bt=')

    # Direction 2: paal.tools.c host executable dlopens GCC-compiled .so and shares raw HostState*!
    out_x2g = subprocess.check_output([xc_host, gcc_so], text=True, timeout=10)
    assert out_x2g.startswith('OK seq=47 v2=340 score=117.5 bt=')


##
# 4. Real CPython internal header ABI parity (gcc vs paal.tools.c) + live inspection of host GCC CPython objects.


_CPY_PARITY_PROBE_C = r"""
#define Py_BUILD_CORE 1
#include "Python.h"
#include "internal/pycore_object.h"
#include "internal/pycore_frame.h"
#include "internal/pycore_tstate.h"
#include "internal/pycore_interp.h"
#include "internal/pycore_dict.h"
#include "internal/pycore_list.h"
#include "internal/pycore_long.h"
#include "internal/pycore_unicodeobject.h"
#include "internal/pycore_code.h"
#include "internal/pycore_function.h"
#include "internal/pycore_lock.h"
#include "internal/pycore_runtime.h"
#include "internal/pycore_tracemalloc.h"
#include <stddef.h>
#include <stdio.h>

#define SZ(T) printf("sizeof(%s)=%zu align=%zu\n", #T, sizeof(T), _Alignof(T))
#define OFF(T, F) printf("offsetof(%s,%s)=%zu\n", #T, #F, offsetof(T, F))

int main(void) {
    SZ(PyObject);
    OFF(PyObject, ob_type);
#ifdef Py_GIL_DISABLED
    OFF(PyObject, ob_tid);
    OFF(PyObject, ob_flags);
    OFF(PyObject, ob_mutex);
    OFF(PyObject, ob_gc_bits);
    OFF(PyObject, ob_ref_local);
    OFF(PyObject, ob_ref_shared);
#else
    OFF(PyObject, ob_refcnt);
#endif
    SZ(PyVarObject);
    OFF(PyVarObject, ob_size);

    SZ(PyTypeObject);
    OFF(PyTypeObject, tp_name);
    OFF(PyTypeObject, tp_basicsize);
    OFF(PyTypeObject, tp_dealloc);
    OFF(PyTypeObject, tp_vectorcall_offset);
    OFF(PyTypeObject, tp_call);
    OFF(PyTypeObject, tp_flags);
    OFF(PyTypeObject, tp_dict);
    OFF(PyTypeObject, tp_new);
    OFF(PyTypeObject, tp_vectorcall);

    SZ(PyLongObject);
    OFF(PyLongObject, long_value.lv_tag);
    OFF(PyLongObject, long_value.ob_digit);

    SZ(PyASCIIObject);
    OFF(PyASCIIObject, length);
    OFF(PyASCIIObject, hash);
    OFF(PyASCIIObject, state);
    SZ(PyCompactUnicodeObject);
    OFF(PyCompactUnicodeObject, utf8_length);
    OFF(PyCompactUnicodeObject, utf8);
    SZ(PyUnicodeObject);
    OFF(PyUnicodeObject, data);

    SZ(PyListObject);
    OFF(PyListObject, ob_item);
    OFF(PyListObject, allocated);

    SZ(PyTupleObject);
    OFF(PyTupleObject, ob_item);

    SZ(PyDictObject);
    OFF(PyDictObject, ma_used);
    OFF(PyDictObject, ma_keys);
    OFF(PyDictObject, ma_values);
    SZ(PyDictKeysObject);
    OFF(PyDictKeysObject, dk_refcnt);
    OFF(PyDictKeysObject, dk_log2_size);
    OFF(PyDictKeysObject, dk_kind);
    OFF(PyDictKeysObject, dk_nentries);
    OFF(PyDictKeysObject, dk_indices);

    SZ(_PyStackRef);
    SZ(_PyInterpreterFrame);
    OFF(_PyInterpreterFrame, f_executable);
    OFF(_PyInterpreterFrame, previous);
    OFF(_PyInterpreterFrame, f_globals);
    OFF(_PyInterpreterFrame, instr_ptr);
    OFF(_PyInterpreterFrame, stackpointer);
    OFF(_PyInterpreterFrame, localsplus);

    SZ(PyCodeObject);
    OFF(PyCodeObject, co_consts);
    OFF(PyCodeObject, co_flags);
    OFF(PyCodeObject, co_argcount);
    OFF(PyCodeObject, co_code_adaptive);

    SZ(PyFunctionObject);
    OFF(PyFunctionObject, func_code);
    OFF(PyFunctionObject, func_globals);
    OFF(PyFunctionObject, vectorcall);

    SZ(PyMutex);
    SZ(PyThreadState);
    OFF(PyThreadState, interp);
    OFF(PyThreadState, current_frame);
    OFF(PyThreadState, py_recursion_remaining);
    OFF(PyThreadState, thread_id);
    OFF(PyThreadState, dict);

    SZ(_PyThreadStateImpl);
    OFF(_PyThreadStateImpl, base);
#ifdef Py_GIL_DISABLED
    OFF(_PyThreadStateImpl, mimalloc);
    OFF(_PyThreadStateImpl, qsbr);
#endif
    SZ(PyInterpreterState);
    OFF(PyInterpreterState, ceval);
    OFF(PyInterpreterState, id);
    OFF(PyInterpreterState, builtins);
    OFF(PyInterpreterState, gc);

    SZ(_PyRuntimeState);
    OFF(_PyRuntimeState, interpreters);
    OFF(_PyRuntimeState, main_tstate);
    OFF(_PyRuntimeState, types);

    SZ(struct tracemalloc_frame);
    OFF(struct tracemalloc_frame, lineno);
    SZ(struct tracemalloc_traceback);
    OFF(struct tracemalloc_traceback, frames);
    return 0;
}
"""

_CPY_LIVE_INSPECTOR_C = r"""
#define Py_BUILD_CORE 1
#include "Python.h"
#include "internal/pycore_object.h"
#include "internal/pycore_dict.h"
#include "internal/pycore_list.h"
#include "internal/pycore_long.h"
#include "internal/pycore_unicodeobject.h"
#include "internal/pycore_code.h"
#include "internal/pycore_function.h"
#include <stdint.h>

// Zero CPython API calls -- purely reaches into live GCC-built CPython structs via C ABI offsets!

const char *xc_type_name(uintptr_t obj_addr) {
    PyObject *obj = (PyObject *)obj_addr;
    return Py_TYPE(obj)->tp_name;
}

int64_t xc_read_small_int(uintptr_t obj_addr) {
    PyLongObject *lo = (PyLongObject *)obj_addr;
    // CPython 3.12+: lv_tag low 2 bits encode sign (0=pos, 1=zero, 2=neg); ob_digit[0] holds magnitude.
    uintptr_t sign_bits = lo->long_value.lv_tag & 3;
    if (sign_bits == 1) {
        return 0;
    }
    int64_t mag = (int64_t)lo->long_value.ob_digit[0];
    return sign_bits == 2 ? -mag : mag;
}

int64_t xc_unicode_info(uintptr_t obj_addr, int *out_ascii, int *out_compact) {
    PyASCIIObject *u = (PyASCIIObject *)obj_addr;
    *out_ascii = (int)u->state.ascii;
    *out_compact = (int)u->state.compact;
    return (int64_t)u->length;
}

int64_t xc_list_len_and_item_addr(uintptr_t obj_addr, int64_t idx, uintptr_t *out_elem_addr) {
    PyListObject *lst = (PyListObject *)obj_addr;
    *out_elem_addr = (uintptr_t)lst->ob_item[idx];
    return (int64_t)Py_SIZE(lst);
}

int64_t xc_dict_used(uintptr_t obj_addr) {
    PyDictObject *d = (PyDictObject *)obj_addr;
    return (int64_t)d->ma_used;
}

int64_t xc_func_argcount(uintptr_t obj_addr) {
    PyFunctionObject *fn = (PyFunctionObject *)obj_addr;
    PyCodeObject *code = (PyCodeObject *)fn->func_code;
    return (int64_t)code->co_argcount;
}
"""


@pytest.mark.skipif(
    not (_IS_LINUX_AMD64 and _HAS_GCC and _HAS_CPY_INTERNAL),
    reason='requires Linux amd64 with gcc and installed CPython internal headers',
)
def test_cpython_real_header_abi_parity_and_live_inspection(tmp_path):
    td = str(tmp_path)
    inc_dirs = (
        _PY_INC,
        os.path.join(_PY_INC, 'internal'),
        os.path.join(_PY_INC, 'internal', 'mimalloc'),
    )
    bundle = _probe_host_bundle()
    drv = CompilerDriver()

    # 1) Compile & run the CPython internal struct layout probe with BOTH gcc and paal.tools.c.
    probe_c = os.path.join(td, 'cpy_probe.c')
    with open(probe_c, 'w', encoding='utf-8') as f:
        f.write(_CPY_PARITY_PROBE_C)

    gcc_probe = os.path.join(td, 'cpy_probe_gcc')
    subprocess.run(
        [
            'gcc', '-std=c11', '-O2', '-DNDEBUG', '-DPy_BUILD_CORE',
            *[f'-I{d}' for d in inc_dirs], probe_c, '-o', gcc_probe,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    gcc_out = subprocess.check_output([gcc_probe], text=True, timeout=10)

    _, xc_linked = drv.build_with_bundle(
        [SourceInput(probe_c, _CPY_PARITY_PROBE_C)],
        bundle=bundle,
        optimize=OptimizeConfig(level=1),
        extra_defines=(('NDEBUG', '1'), ('Py_BUILD_CORE', '1')),
        extra_include_dirs=inc_dirs,
    )
    xc_probe = os.path.join(td, 'cpy_probe_xc')
    _write_exec(xc_probe, xc_linked.data)
    xc_out = subprocess.check_output([xc_probe], text=True, timeout=10)

    assert xc_out == gcc_out

    # 2) Build a standalone paal.tools.c .so (ZERO linking against libpython!) and reach directly into live objects
    #    owned by THIS GCC-compiled host Python interpreter via ctypes.CDLL!
    insp_c = os.path.join(td, 'cpy_inspector.c')
    with open(insp_c, 'w', encoding='utf-8') as f:
        f.write(_CPY_LIVE_INSPECTOR_C)
    _, insp_so_out = drv.build_shared_library(
        [SourceInput(insp_c, _CPY_LIVE_INSPECTOR_C)],
        bundle=bundle,
        soname='cpy_inspector.so',
        optimize=OptimizeConfig(level=1),
        extra_defines=(('NDEBUG', '1'), ('Py_BUILD_CORE', '1')),
        extra_include_dirs=inc_dirs,
        allow_undefined=True,
    )
    insp_so = os.path.join(td, 'cpy_inspector.so')
    with open(insp_so, 'wb') as bf:
        bf.write(insp_so_out.data)

    lib = ctypes.CDLL(insp_so)
    lib.xc_type_name.argtypes = [ctypes.c_uint64]
    lib.xc_type_name.restype = ctypes.c_char_p
    lib.xc_read_small_int.argtypes = [ctypes.c_uint64]
    lib.xc_read_small_int.restype = ctypes.c_int64
    lib.xc_unicode_info.argtypes = [ctypes.c_uint64, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
    lib.xc_unicode_info.restype = ctypes.c_int64
    lib.xc_list_len_and_item_addr.argtypes = [ctypes.c_uint64, ctypes.c_int64, ctypes.POINTER(ctypes.c_uint64)]
    lib.xc_list_len_and_item_addr.restype = ctypes.c_int64
    lib.xc_dict_used.argtypes = [ctypes.c_uint64]
    lib.xc_dict_used.restype = ctypes.c_int64
    lib.xc_func_argcount.argtypes = [ctypes.c_uint64]
    lib.xc_func_argcount.restype = ctypes.c_int64

    val_pos = 123456
    val_neg = -98765
    val_zero = 0
    s = 'hello_paal_abi'
    lst = [val_pos, s, val_neg]
    dct = {'a': 1, 'b': 2, 'c': 3, 'd': 4}

    def sample_fn(a, b, c, d, e):
        return a + b + c + d + e

    assert lib.xc_type_name(id(val_pos)) == b'int'
    assert lib.xc_type_name(id(s)) == b'str'
    assert lib.xc_type_name(id(lst)) == b'list'
    assert lib.xc_type_name(id(dct)) == b'dict'
    assert lib.xc_type_name(id(sample_fn)) == b'function'

    assert lib.xc_read_small_int(id(val_pos)) == 123456
    assert lib.xc_read_small_int(id(val_neg)) == -98765
    assert lib.xc_read_small_int(id(val_zero)) == 0

    is_ascii = ctypes.c_int(-1)
    is_compact = ctypes.c_int(-1)
    assert lib.xc_unicode_info(id(s), ctypes.byref(is_ascii), ctypes.byref(is_compact)) == len(s)
    assert is_ascii.value == 1
    assert is_compact.value == 1

    elem_addr = ctypes.c_uint64(0)
    assert lib.xc_list_len_and_item_addr(id(lst), 1, ctypes.byref(elem_addr)) == 3
    assert elem_addr.value == id(s)

    assert lib.xc_dict_used(id(dct)) == 4
    assert lib.xc_func_argcount(id(sample_fn)) == 5


##
# 5. TLS in shared libraries (.so-defined global + static __thread) and gcc -fPIC GD/LD relocations in ElfLinker.


_TLS_MOD_C = r"""
#include <errno.h>
#include <stdint.h>

__thread int64_t g_tls_init = 100;
__thread int64_t g_tls_zero;
static __thread int64_t s_tls_init = 200;
static __thread int64_t s_tls_zero;

int64_t tls_step(int64_t delta) {
    g_tls_init += delta;
    g_tls_zero += delta * 2;
    s_tls_init += delta * 3;
    s_tls_zero += delta * 4;
    errno = (int)delta;
    return g_tls_init + g_tls_zero + s_tls_init + s_tls_zero + errno;
}
"""

_TLS_LD_MOD_C = r"""
#include <stdint.h>

static __thread int64_t ld_a = 10;
static __thread int64_t ld_b = 20;
static __thread int64_t ld_z;

int64_t tls_ld_step(int64_t delta) {
    ld_a += delta;
    ld_b += delta * 2;
    ld_z += delta * 3;
    return ld_a + ld_b + ld_z;
}
"""

_TLS_DLOPEN_HOST_C = r"""
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>

typedef int64_t (*StepFn)(int64_t);

struct ThreadArg {
    StepFn fn;
    int64_t d1;
    int64_t d2;
    int64_t r1;
    int64_t r2;
};

static void *worker(void *raw) {
    struct ThreadArg *a = (struct ThreadArg *)raw;
    a->r1 = a->fn(a->d1);
    a->r2 = a->fn(a->d2);
    return NULL;
}

int main(int argc, char **argv) {
    if (argc < 3) return 99;
    void *h = dlopen(argv[1], RTLD_NOW);
    if (!h) {
        fprintf(stderr, "dlopen failed: %s\n", dlerror());
        return 98;
    }
    StepFn fn = (StepFn)dlsym(h, argv[2]);
    if (!fn) {
        fprintf(stderr, "dlsym failed: %s\n", dlerror());
        return 97;
    }
    struct ThreadArg t1 = { fn, 5, 3, 0, 0 };
    struct ThreadArg t2 = { fn, 7, 2, 0, 0 };
    pthread_t p1, p2;
    pthread_create(&p1, NULL, worker, &t1);
    pthread_create(&p2, NULL, worker, &t2);
    pthread_join(p1, NULL);
    pthread_join(p2, NULL);
    printf("%lld %lld %lld %lld\n",
        (long long)t1.r1, (long long)t1.r2, (long long)t2.r1, (long long)t2.r2);
    dlclose(h);
    return 0;
}
"""

_TLS_EXEC_MAIN_C = r"""
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>

extern int64_t tls_step(int64_t delta);
extern int64_t tls_ld_step(int64_t delta);

struct ThreadArg {
    int64_t d;
    int64_t gd1;
    int64_t gd2;
    int64_t ld1;
    int64_t ld2;
};

static void *worker(void *raw) {
    struct ThreadArg *a = (struct ThreadArg *)raw;
    a->gd1 = tls_step(a->d);
    a->gd2 = tls_step(a->d + 1);
    a->ld1 = tls_ld_step(a->d);
    a->ld2 = tls_ld_step(a->d + 1);
    return NULL;
}

int main(void) {
    struct ThreadArg t1 = { 5, 0, 0, 0, 0 };
    struct ThreadArg t2 = { 10, 0, 0, 0, 0 };
    pthread_t p1, p2;
    pthread_create(&p1, NULL, worker, &t1);
    pthread_create(&p2, NULL, worker, &t2);
    pthread_join(p1, NULL);
    pthread_join(p2, NULL);
    printf("t1=(%lld,%lld,%lld,%lld) t2=(%lld,%lld,%lld,%lld)\n",
        (long long)t1.gd1, (long long)t1.gd2, (long long)t1.ld1, (long long)t1.ld2,
        (long long)t2.gd1, (long long)t2.gd2, (long long)t2.ld1, (long long)t2.ld2);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc')
def test_tls_shared_libs_and_gcc_fpic_gd_ld_linking(tmp_path):
    td = str(tmp_path)
    mod_c = os.path.join(td, 'tls_mod.c')
    ld_mod_c = os.path.join(td, 'tls_ld_mod.c')
    host_c = os.path.join(td, 'tls_host.c')
    exec_main_c = os.path.join(td, 'tls_exec_main.c')
    for p, txt in [
        (mod_c, _TLS_MOD_C),
        (ld_mod_c, _TLS_LD_MOD_C),
        (host_c, _TLS_DLOPEN_HOST_C),
        (exec_main_c, _TLS_EXEC_MAIN_C),
    ]:
        with open(p, 'w', encoding='utf-8') as f:
            f.write(txt)

    bundle = _probe_host_bundle()
    drv = CompilerDriver()
    vfs = bundle.build_vfs()

    # Host dlopen harness compiled with gcc.
    dl_host = os.path.join(td, 'dl_host')
    subprocess.run(['gcc', '-O2', host_c, '-ldl', '-lpthread', '-o', dl_host], check=True)

    # Expected per-thread outputs for tls_step(d1), tls_step(d2):
    # init sum = 300; each step adds 10*d to persistent TLS + d from errno.
    # t1 (5, 3): r1 = 300 + 50 + 5 = 355; r2 = 350 + 30 + 3 = 383
    # t2 (7, 2): r1 = 300 + 70 + 7 = 377; r2 = 370 + 20 + 2 = 392
    expected_step = '355 383 377 392\n'
    # Expected per-thread outputs for tls_ld_step(d1), tls_ld_step(d2):
    # init sum = 30; each step adds 6*d.
    # t1 (5, 3): 60, 78; t2 (7, 2): 72, 84
    expected_ld = '60 78 72 84\n'

    # (a) paal.tools.c .so defining global + static __thread (.tdata + .tbss) + external errno (IE + DF_STATIC_TLS)!
    _, xc_tls_so_out = drv.build_shared_library(
        [SourceInput(mod_c, _TLS_MOD_C)],
        bundle=bundle,
        soname='libxc_tls.so',
    )
    xc_tls_so = os.path.join(td, 'libxc_tls.so')
    with open(xc_tls_so, 'wb') as bf:
        bf.write(xc_tls_so_out.data)
    out_xc_so = subprocess.check_output([dl_host, xc_tls_so, 'tls_step'], text=True, timeout=10)
    assert out_xc_so == expected_step

    # (b) gcc -fPIC -O2 -c (R_X86_64_TLSGD) and gcc -fPIC -O0 -ftls-model=local-dynamic -c (R_X86_64_TLSLD + DTPOFF32)
    #     linked by ElfLinker into BOTH an ET_EXEC executable (GD->LE/IE & LD->LE relaxation) AND an ET_DYN .so
    #     (real DTPMOD64 + DTPOFF64 + __tls_get_addr@plt)!
    gcc_gd_o = os.path.join(td, 'gcc_gd.o')
    gcc_ld_o = os.path.join(td, 'gcc_ld.o')
    gcc_main_o = os.path.join(td, 'gcc_main.o')
    subprocess.run(['gcc', '-fPIC', '-O2', '-c', mod_c, '-o', gcc_gd_o], check=True)
    subprocess.run(['gcc', '-fPIC', '-O0', '-ftls-model=local-dynamic', '-c', ld_mod_c, '-o', gcc_ld_o], check=True)
    subprocess.run(['gcc', '-fPIC', '-O2', '-c', exec_main_c, '-o', gcc_main_o], check=True)

    with open(gcc_gd_o, 'rb') as bf:
        gd_bytes = bf.read()
    with open(gcc_ld_o, 'rb') as bf:
        ld_bytes = bf.read()
    with open(gcc_main_o, 'rb') as bf:
        main_bytes = bf.read()

    # Link into ET_EXEC via ElfLinker (relaxes GD->LE for locals/globals, GD->IE for errno, LD->LE for local-dynamic).
    exec_link_cfg = dc.replace(
        bundle.effective_link,
        libraries=tuple(dict.fromkeys([*bundle.effective_link.libraries, 'pthread'])),
    )
    exec_out = drv.link_units(
        [
            LinkInput(name='gcc_main.o', raw_bytes=main_bytes),
            LinkInput(name='gcc_gd.o', raw_bytes=gd_bytes),
            LinkInput(name='gcc_ld.o', raw_bytes=ld_bytes),
        ],
        config=exec_link_cfg,
        vfs=vfs,
    )
    elf_exec = os.path.join(td, 'tls_elflink_exec')
    _write_exec(elf_exec, exec_out.data)
    out_exec = subprocess.check_output([elf_exec], text=True, timeout=10)
    # t1 (5, 6): gd1=355, gd2=416, ld1=60, ld2=96
    # t2 (10, 11): gd1=410, gd2=521, ld1=90, ld2=156
    assert out_exec == 't1=(355,416,60,96) t2=(410,521,90,156)\n'

    # Link the exact same gcc -fPIC GD + LD .o files into an ET_DYN .so via ElfLinker!
    so_link_cfg = dc.replace(
        bundle.effective_link,
        output_kind=OutputKind.SHARED_LIB,
        crt_mode=CrtMode.NONE,
        soname='libgcc_tls_elflink.so',
    )
    so_out = drv.link_units(
        [
            LinkInput(name='gcc_gd.o', raw_bytes=gd_bytes),
            LinkInput(name='gcc_ld.o', raw_bytes=ld_bytes),
        ],
        config=so_link_cfg,
        vfs=vfs,
    )
    gcc_tls_so = os.path.join(td, 'libgcc_tls_elflink.so')
    with open(gcc_tls_so, 'wb') as bf:
        bf.write(so_out.data)
    assert subprocess.check_output([dl_host, gcc_tls_so, 'tls_step'], text=True, timeout=10) == expected_step
    assert subprocess.check_output([dl_host, gcc_tls_so, 'tls_ld_step'], text=True, timeout=10) == expected_ld

    # (c) Verify ElfLinker rejects non-PIC local-exec TPOFF32 relocations when linking a shared library.
    non_pic_res = drv.compile_unit(
        SourceInput(mod_c, _TLS_MOD_C),
        config=CompileConfig(target=bundle.target, preprocess=bundle.preprocess, pic=False),
        vfs=vfs,
    )
    with pytest.raises(LinkError, match='local-exec TLS relocation'):
        drv.link_units(
            [LinkInput(name='non_pic.o', raw_bytes=non_pic_res.object_bytes)],
            config=so_link_cfg,
            vfs=vfs,
        )


##
# 6. By-value union ABI interop with GCC (e.g. CPython `_PyStackRef`), `__dso_handle`/`atexit`, and `__ATOMIC_*`.


_UNION_ABI_HDR = r"""
#include <stddef.h>
#include <stdint.h>

typedef union {
    uintptr_t bits;
} FakeStackRef;

typedef union {
    int i;
    double d;
} IntOrDouble;

typedef union {
    float f;
    double d;
} FloatOrDouble;

FakeStackRef gcc_consume_unions(
    void *ctx,
    FakeStackRef ref,
    void *a2,
    void *a3,
    size_t n,
    IntOrDouble id,
    FloatOrDouble fd
);

FakeStackRef xc_consume_unions(
    void *ctx,
    FakeStackRef ref,
    void *a2,
    void *a3,
    size_t n,
    IntOrDouble id,
    FloatOrDouble fd
);
"""

_UNION_ABI_GCC_C = _UNION_ABI_HDR + r"""
FakeStackRef gcc_consume_unions(
    void *ctx,
    FakeStackRef ref,
    void *a2,
    void *a3,
    size_t n,
    IntOrDouble id,
    FloatOrDouble fd
) {
    uint64_t acc = (uintptr_t)ctx ^ (ref.bits * 3u) ^ ((uintptr_t)a2 << 1) ^ (uintptr_t)a3;
    acc += (uint64_t)n * 17u + (uint64_t)(uint32_t)id.i + (uint64_t)(int64_t)(fd.d * 100.0);
    FakeStackRef out;
    out.bits = acc;
    return out;
}

uint64_t gcc_call_xc(void) {
    FakeStackRef r;
    r.bits = 0x1122334455667788ULL;
    IntOrDouble id;
    id.i = 42;
    FloatOrDouble fd;
    fd.d = 3.25;
    FakeStackRef res = xc_consume_unions((void *)0x1000, r, (void *)0x2000, (void *)0x3000, 7, id, fd);
    return res.bits;
}
"""

_UNION_ABI_XC_C = _UNION_ABI_HDR + r"""
#include <stdio.h>

extern uint64_t gcc_call_xc(void);

FakeStackRef xc_consume_unions(
    void *ctx,
    FakeStackRef ref,
    void *a2,
    void *a3,
    size_t n,
    IntOrDouble id,
    FloatOrDouble fd
) {
    uint64_t acc = (uintptr_t)ctx ^ (ref.bits * 3u) ^ ((uintptr_t)a2 << 1) ^ (uintptr_t)a3;
    acc += (uint64_t)n * 17u + (uint64_t)(uint32_t)id.i + (uint64_t)(int64_t)(fd.d * 100.0);
    FakeStackRef out;
    out.bits = acc;
    return out;
}

int main(void) {
    FakeStackRef r;
    r.bits = 0x1122334455667788ULL;
    IntOrDouble id;
    id.i = 42;
    FloatOrDouble fd;
    fd.d = 3.25;
    FakeStackRef r_gcc = gcc_consume_unions((void *)0x1000, r, (void *)0x2000, (void *)0x3000, 7, id, fd);
    uint64_t r_xc = gcc_call_xc();
    printf("%llu %llu %d\n", (unsigned long long)r_gcc.bits, (unsigned long long)r_xc, r_gcc.bits == r_xc);
    return r_gcc.bits == r_xc ? 0 : 1;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc')
def test_union_by_value_abi_interop_with_gcc(tmp_path) -> None:
    """Verify SysV register classification for by-value C unions matches GCC in both call directions."""

    td = str(tmp_path)
    bundle = HostToolchainProber().probe()
    vfs = bundle.build_vfs()
    drv = CompilerDriver()

    gcc_c = os.path.join(td, 'u_gcc.c')
    xc_c = os.path.join(td, 'u_xc.c')
    gcc_o = os.path.join(td, 'u_gcc.o')
    with open(gcc_c, 'w', encoding='utf-8') as f:
        f.write(_UNION_ABI_GCC_C)
    with open(xc_c, 'w', encoding='utf-8') as f:
        f.write(_UNION_ABI_XC_C)

    subprocess.run(['gcc', '-O2', '-c', gcc_c, '-o', gcc_o], check=True)
    xc_res = drv.compile_unit(
        SourceInput(xc_c, _UNION_ABI_XC_C),
        config=CompileConfig(target=bundle.target, preprocess=bundle.preprocess),
        vfs=vfs,
    )
    with open(gcc_o, 'rb') as bf:
        gcc_bytes = bf.read()

    linked = drv.link_units(
        [
            LinkInput(name='u_xc.o', raw_bytes=xc_res.object_bytes),
            LinkInput(name='u_gcc.o', raw_bytes=gcc_bytes),
        ],
        config=bundle.effective_link,
        vfs=vfs,
    )
    exe = os.path.join(td, 'union_interop')
    _write_exec(exe, linked.data)
    out = subprocess.check_output([exe], text=True, timeout=10).strip()
    parts = out.split()
    assert len(parts) == 3 and parts[0] == parts[1] and parts[2] == '1'


_ATEXIT_BUILTINS_SO_C = r"""
#include <stdio.h>
#include <stdlib.h>

static int g_val = 0;

static void on_so_exit(void) {
    printf("so_atexit=%d\n", __atomic_load_n(&g_val, __ATOMIC_ACQUIRE));
    fflush(stdout);
}

int init_so_hooks(void) {
    char buf[16];
    __builtin___clear_cache(buf, buf + sizeof(buf));
    __atomic_store_n(&g_val, 77, __ATOMIC_RELEASE);
    atexit(on_so_exit);
    return __atomic_load_n(&g_val, __ATOMIC_RELAXED);
}
"""

_ATEXIT_HOST_C = r"""
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>

static void on_exe_exit(void) {
    printf("exe_atexit\n");
    fflush(stdout);
}

int main(int argc, char **argv) {
    atexit(on_exe_exit);
    void *h = dlopen(argv[1], RTLD_NOW);
    if (!h) {
        fprintf(stderr, "dlopen: %s\n", dlerror());
        return 1;
    }
    int (*fn)(void) = (int (*)(void))dlsym(h, "init_so_hooks");
    if (!fn) {
        return 2;
    }
    printf("init=%d\n", fn());
    fflush(stdout);
    return 0;
}
"""


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='requires Linux amd64')
def test_elflink_dso_handle_atexit_and_rt_builtins(tmp_path) -> None:
    """Verify hidden `__dso_handle` synthesis for `atexit()`, `__ATOMIC_*` macros, and `__builtin___clear_cache`."""

    td = str(tmp_path)
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()

    so_c = os.path.join(td, 'hook_so.c')
    host_c = os.path.join(td, 'hook_host.c')
    _, so_out = drv.build_shared_library(
        [SourceInput(so_c, _ATEXIT_BUILTINS_SO_C)],
        bundle=bundle,
        soname='libhook_so.so',
    )
    so_path = os.path.join(td, 'libhook_so.so')
    with open(so_path, 'wb') as bf:
        bf.write(so_out.data)

    _, exe_out = drv.build_with_bundle(
        [SourceInput(host_c, _ATEXIT_HOST_C)],
        bundle=bundle,
        extra_libraries=('dl',),
    )
    exe_path = os.path.join(td, 'hook_host')
    _write_exec(exe_path, exe_out.data)

    out = subprocess.check_output([exe_path, so_path], text=True, timeout=10)
    assert out == 'init=77\nso_atexit=77\nexe_atexit\n'


_PRAGMA_PACK_TEST_C = r"""
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#pragma pack(push, 4)
typedef struct {
    void *address;
    uint32_t deallocate : 8;
    uint32_t copy : 8;
    uint32_t pad1 : 8;
    uint32_t type : 8;
    uint32_t size;
} MachOolDesc;

typedef struct {
    uint64_t context;
    uint32_t name;
    uint16_t flags : 16;
    uint32_t disposition : 8;
    uint32_t type : 8;
} MachGuardedPortDesc;

typedef struct {
    uint32_t t_type;
    uint32_t t_size;
    uint32_t seqno;
    uint32_t sender[2];
    uint32_t audit[8];
    uint64_t context;
} MachContextTrailer;

typedef struct {
    uint32_t a;
    uint64_t b;
} Pack4U32U64;

typedef struct {
    uint32_t a;
    _Alignas(16) uint64_t b;
} Pack4FieldAlign;

typedef struct __attribute__((aligned(16))) {
    uint32_t a;
    uint64_t b;
} Pack4StructAlign;

typedef struct {
    uint8_t a;
    uint64_t b : 40;
    uint64_t c : 40;
} Pack4Bf64;

typedef struct {
    uint8_t a;
    uint32_t b : 28;
} Pack4Bf32;

typedef struct {
    uint32_t a : 1;
    uint64_t : 0;
    uint8_t b;
} Pack4ZeroBf;

typedef union {
    uint64_t a;
    uint32_t b[3];
} Pack4Union;
#pragma pack(pop)

_Static_assert(sizeof(MachOolDesc) == 16, "MachOolDesc");
_Static_assert(sizeof(MachGuardedPortDesc) == 16, "MachGuardedPortDesc");
_Static_assert(sizeof(MachContextTrailer) == 60, "MachContextTrailer");
_Static_assert(sizeof(Pack4U32U64) == 12, "Pack4U32U64");

typedef struct {
    uint32_t a;
    uint64_t b;
} DefaultU32U64;

#pragma pack(push, outer_tag, 1)
typedef struct { uint8_t a; uint32_t b; uint64_t c; } Pack1;
#pragma pack(push, inner_tag, 2)
typedef struct { uint8_t a; uint32_t b; } Pack2;
#pragma pack(pop, outer_tag)
typedef struct { uint8_t a; uint32_t b; } RestoredDefault;

_Pragma("pack(push, 2)")
typedef struct { uint8_t a; uint64_t b; } MacroPack2;
_Pragma("pack(pop)")

static uint64_t sum_pack4_by_ptr(const Pack4U32U64 *p) {
    return (uint64_t)p->a + p->b;
}

static uint64_t sum_pack4_by_val(Pack4U32U64 v) {
    return (uint64_t)v.a + v.b;
}

int main(void) {
    printf("ool=%zu/%zu/%zu\n", sizeof(MachOolDesc), _Alignof(MachOolDesc), offsetof(MachOolDesc, size));
    printf("gp=%zu/%zu/%zu\n",
        sizeof(MachGuardedPortDesc), _Alignof(MachGuardedPortDesc), offsetof(MachGuardedPortDesc, name));
    printf("tr=%zu/%zu/%zu\n",
        sizeof(MachContextTrailer), _Alignof(MachContextTrailer), offsetof(MachContextTrailer, context));
    printf("p4=%zu/%zu/%zu\n", sizeof(Pack4U32U64), _Alignof(Pack4U32U64), offsetof(Pack4U32U64, b));
    printf("p4fa=%zu/%zu/%zu\n", sizeof(Pack4FieldAlign), _Alignof(Pack4FieldAlign), offsetof(Pack4FieldAlign, b));
    printf("p4sa=%zu/%zu/%zu\n", sizeof(Pack4StructAlign), _Alignof(Pack4StructAlign), offsetof(Pack4StructAlign, b));
    printf("p4bf64=%zu/%zu\n", sizeof(Pack4Bf64), _Alignof(Pack4Bf64));
    printf("p4bf32=%zu/%zu\n", sizeof(Pack4Bf32), _Alignof(Pack4Bf32));
    printf("p4z=%zu/%zu/%zu\n", sizeof(Pack4ZeroBf), _Alignof(Pack4ZeroBf), offsetof(Pack4ZeroBf, b));
    printf("p4u=%zu/%zu\n", sizeof(Pack4Union), _Alignof(Pack4Union));
    printf("def=%zu/%zu/%zu\n", sizeof(DefaultU32U64), _Alignof(DefaultU32U64), offsetof(DefaultU32U64, b));
    printf("p1=%zu/%zu/%zu/%zu\n", sizeof(Pack1), _Alignof(Pack1), offsetof(Pack1, b), offsetof(Pack1, c));
    printf("p2=%zu/%zu/%zu\n", sizeof(Pack2), _Alignof(Pack2), offsetof(Pack2, b));
    printf("rst=%zu/%zu/%zu\n", sizeof(RestoredDefault), _Alignof(RestoredDefault), offsetof(RestoredDefault, b));
    printf("mp2=%zu/%zu/%zu\n", sizeof(MacroPack2), _Alignof(MacroPack2), offsetof(MacroPack2, b));

    Pack4U32U64 v = { 100, 0x100000000ULL + 23 };
    MachGuardedPortDesc g = { 0x1122334455667788ULL, 7, 0xBEEF, 19, 3 };
    printf("vals=%llu/%llu/%u/%u/%u\n",
        (unsigned long long)sum_pack4_by_ptr(&v),
        (unsigned long long)sum_pack4_by_val(v),
        (unsigned)g.flags,
        (unsigned)g.disposition,
        (unsigned)g.type);
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc')
def test_pragma_pack_layout_parity_with_gcc(tmp_path) -> None:
    """Verify exact GCC layout and runtime parity for `#pragma pack(...)` and `_Pragma("pack(...)")`."""

    td = str(tmp_path)
    src_path = os.path.join(td, 'pragma_pack.c')
    with open(src_path, 'w', encoding='utf-8') as f:
        f.write(_PRAGMA_PACK_TEST_C)

    gcc_exe = os.path.join(td, 'pragma_pack_gcc')
    subprocess.run(['gcc', '-std=gnu11', '-O2', src_path, '-o', gcc_exe], check=True)
    gcc_out = subprocess.check_output([gcc_exe], text=True, timeout=10)

    bundle = _probe_host_bundle()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_with_bundle(
        [SourceInput(src_path, _PRAGMA_PACK_TEST_C)],
        bundle=bundle,
        optimize=OptimizeConfig(level=2),
    )
    paal_exe = os.path.join(td, 'pragma_pack_paal')
    _write_exec(paal_exe, linked.data)
    paal_out = subprocess.check_output([paal_exe], text=True, timeout=10)

    assert paal_out == gcc_out


_STRUCT_ABI_CLASSIFICATION_HDR = r"""
#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef struct { float f; int64_t l; } MixFL;
typedef struct { int64_t l; float f; } MixLF;
typedef struct { float f; double d; } MixFD;
typedef struct { double d; float f; } MixDF;
typedef struct __attribute__((aligned(8))) { float f; } Al8F;
typedef struct __attribute__((aligned(16))) { float f; } Al16F;
typedef struct __attribute__((aligned(16))) { int32_t a; int32_t b; } Al16II;
typedef struct { float f; _Alignas(8) float g; } FAl8F;
typedef struct { float f; _Alignas(8) float g; int32_t k; } FAl8FK;
typedef struct { int a : 4; int b : 4; double d; } BfD;
typedef struct { double d; int a : 4; int b : 5; } DBf;
typedef struct { float f; int : 0; float g; } FZeroF;
typedef struct { float f; long : 0; float g; } FLongZeroF;
typedef struct __attribute__((packed)) { int8_t c; int32_t i; } PackCI;
typedef struct __attribute__((packed)) { int8_t c; float f; } PackCF;
typedef struct __attribute__((packed)) { int8_t c; int64_t l; } PackCL;
typedef struct __attribute__((packed)) { float f; double d; } PackFD;
typedef struct __attribute__((packed)) { float f; float g; } PackFF;
typedef struct __attribute__((packed)) { int32_t a; int16_t b; } PackIS;
typedef struct __attribute__((packed)) { int64_t a; int8_t c; } PackLC;
typedef struct __attribute__((packed)) { double d; int8_t c; } PackDC;
typedef struct __attribute__((packed)) { double d; float f; int8_t c; } PackDFC;
typedef struct { int8_t c; PackFF p; } CharPackFF;
typedef union { PackCI p; int64_t l; } UPackL;
typedef union { float f; MixFL s; } UFMix;
typedef union { float a[2]; float b; } UF2F1;
typedef struct { struct {} empty; float f; } EmptyF;
typedef struct __attribute__((packed)) { int8_t f0; int : 0; } PackZeroBf;
typedef struct __attribute__((packed)) { int8_t f0; int : 0; int8_t f1; } PackZeroBf2;

_Static_assert(sizeof(PackZeroBf) == 4 && _Alignof(PackZeroBf) == 1, "PackZeroBf");
_Static_assert(sizeof(PackZeroBf2) == 5 && _Alignof(PackZeroBf2) == 1, "PackZeroBf2");
_Static_assert(offsetof(PackZeroBf2, f1) == 4, "PackZeroBf2.f1");
"""

_STRUCT_ABI_CLASSIFICATION_CALLEE_C = _STRUCT_ABI_CLASSIFICATION_HDR + r"""
MixFL fn_mixfl(int64_t t, MixFL v, double d) { v.f += (float)d; v.l += t; return v; }
MixLF fn_mixlf(int64_t t, MixLF v, double d) { v.l += t; v.f += (float)d; return v; }
MixFD fn_mixfd(int64_t t, MixFD v, double d) { v.f += (float)t; v.d += d; return v; }
MixDF fn_mixdf(int64_t t, MixDF v, double d) { v.d += d; v.f += (float)t; return v; }
Al8F fn_al8f(int64_t t, Al8F v, double d) { v.f += (float)(t + d); return v; }
Al16F fn_al16f(int64_t t, Al16F v, double d) { v.f += (float)(t + d); return v; }
Al16II fn_al16ii(int64_t t, Al16II v, double d) { v.a += (int32_t)t; v.b += (int32_t)d; return v; }
FAl8F fn_fal8f(int64_t t, FAl8F v, double d) { v.f += (float)t; v.g += (float)d; return v; }
FAl8FK fn_fal8fk(int64_t t, FAl8FK v, double d) { v.f += (float)d; v.g += 1.5f; v.k += (int32_t)t; return v; }
BfD fn_bfd(int64_t t, BfD v, double d) { v.a = (v.a + 1) & 7; v.d += d + (double)t; return v; }
DBf fn_dbf(int64_t t, DBf v, double d) { v.d += d; v.b = (v.b + (int)t) & 7; return v; }
FZeroF fn_fzerof(int64_t t, FZeroF v, double d) { v.f += (float)t; v.g += (float)d; return v; }
FLongZeroF fn_flzf(int64_t t, FLongZeroF v, double d) { v.f += (float)t; v.g += (float)d; return v; }
PackCI fn_packci(int64_t t, PackCI v, double d) { v.c += (int8_t)t; v.i += (int32_t)d; return v; }
PackCF fn_packcf(int64_t t, PackCF v, double d) { v.c += (int8_t)t; v.f += (float)d; return v; }
PackCL fn_packcl(int64_t t, PackCL v, double d) { v.c += (int8_t)t; v.l += (int64_t)d; return v; }
PackFD fn_packfd(int64_t t, PackFD v, double d) { v.f += (float)t; v.d += d; return v; }
PackFF fn_packff(int64_t t, PackFF v, double d) { v.f += (float)t; v.g += (float)d; return v; }
PackIS fn_packis(int64_t t, PackIS v, double d) { v.a += (int32_t)t; v.b += (int16_t)d; return v; }
PackLC fn_packlc(int64_t t, PackLC v, double d) { v.a += t; v.c += (int8_t)d; return v; }
PackDC fn_packdc(int64_t t, PackDC v, double d) { v.d += d; v.c += (int8_t)t; return v; }
PackDFC fn_packdfc(int64_t t, PackDFC v, double d) { v.d += d; v.f += 0.5f; v.c += (int8_t)t; return v; }
CharPackFF fn_cpff(int64_t t, CharPackFF v, double d) { v.c += (int8_t)t; v.p.f += (float)d; v.p.g -= 1.0f; return v; }
UPackL fn_upackl(int64_t t, UPackL v, double d) { v.l += t + (int64_t)d; return v; }
UFMix fn_ufmix(int64_t t, UFMix v, double d) { v.s.f += (float)d; v.s.l += t; return v; }
EmptyF fn_emptyf(int64_t t, EmptyF v, double d) { v.f += (float)(t + d); return v; }
MixFL fn_mixfl_spill(
    int64_t g1, int64_t g2, int64_t g3, int64_t g4, int64_t g5,
    double x1, double x2, double x3, double x4, double x5, double x6, double x7,
    MixFL v, int64_t gt, double xt
) {
    v.f += (float)(x1 + x2 + x3 + x4 + x5 + x6 + x7 + xt);
    v.l += g1 + g2 + g3 + g4 + g5 + gt;
    return v;
}
"""

_STRUCT_ABI_CLASSIFICATION_CALLER_C = _STRUCT_ABI_CLASSIFICATION_HDR + r"""
#include <stdio.h>

extern MixFL fn_mixfl(int64_t, MixFL, double);
extern MixLF fn_mixlf(int64_t, MixLF, double);
extern MixFD fn_mixfd(int64_t, MixFD, double);
extern MixDF fn_mixdf(int64_t, MixDF, double);
extern Al8F fn_al8f(int64_t, Al8F, double);
extern Al16F fn_al16f(int64_t, Al16F, double);
extern Al16II fn_al16ii(int64_t, Al16II, double);
extern FAl8F fn_fal8f(int64_t, FAl8F, double);
extern FAl8FK fn_fal8fk(int64_t, FAl8FK, double);
extern BfD fn_bfd(int64_t, BfD, double);
extern DBf fn_dbf(int64_t, DBf, double);
extern FZeroF fn_fzerof(int64_t, FZeroF, double);
extern FLongZeroF fn_flzf(int64_t, FLongZeroF, double);
extern PackCI fn_packci(int64_t, PackCI, double);
extern PackCF fn_packcf(int64_t, PackCF, double);
extern PackCL fn_packcl(int64_t, PackCL, double);
extern PackFD fn_packfd(int64_t, PackFD, double);
extern PackFF fn_packff(int64_t, PackFF, double);
extern PackIS fn_packis(int64_t, PackIS, double);
extern PackLC fn_packlc(int64_t, PackLC, double);
extern PackDC fn_packdc(int64_t, PackDC, double);
extern PackDFC fn_packdfc(int64_t, PackDFC, double);
extern CharPackFF fn_cpff(int64_t, CharPackFF, double);
extern UPackL fn_upackl(int64_t, UPackL, double);
extern UFMix fn_ufmix(int64_t, UFMix, double);
extern EmptyF fn_emptyf(int64_t, EmptyF, double);
extern MixFL fn_mixfl_spill(
    int64_t, int64_t, int64_t, int64_t, int64_t,
    double, double, double, double, double, double, double,
    MixFL, int64_t, double
);

static uint64_t m64(uint64_t h, uint64_t v) {
    return h ^ (v + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2));
}
static uint64_t mf32(uint64_t h, float v) { uint32_t u = 0; memcpy(&u, &v, 4); return m64(h, u); }
static uint64_t mf64(uint64_t h, double v) { uint64_t u = 0; memcpy(&u, &v, 8); return m64(h, u); }

int main(void) {
    uint64_t h = 0x123456789abcdef0ULL;
    { MixFL r = fn_mixfl(7, (MixFL){3.5f, -9876543210LL}, 0.75); h = mf32(h, r.f); h = m64(h, (uint64_t)r.l); }
    { MixLF r = fn_mixlf(9, (MixLF){123456789LL, -2.25f}, 1.5); h = m64(h, (uint64_t)r.l); h = mf32(h, r.f); }
    { MixFD r = fn_mixfd(3, (MixFD){1.25f, -4.5}, 2.0); h = mf32(h, r.f); h = mf64(h, r.d); }
    { MixDF r = fn_mixdf(5, (MixDF){6.5, -1.5f}, -0.25); h = mf64(h, r.d); h = mf32(h, r.f); }
    { Al8F r = fn_al8f(2, (Al8F){4.25f}, 0.5); h = mf32(h, r.f); }
    { Al16F r = fn_al16f(4, (Al16F){-3.5f}, 1.25); h = mf32(h, r.f); }
    { Al16II r = fn_al16ii(6, (Al16II){10, 20}, 3.0); h = m64(h, (uint64_t)r.a); h = m64(h, (uint64_t)r.b); }
    { FAl8F r = fn_fal8f(1, (FAl8F){1.0f, 2.0f}, 0.5); h = mf32(h, r.f); h = mf32(h, r.g); }
    {
        FAl8FK r = fn_fal8fk(8, (FAl8FK){2.5f, 3.5f, -9}, 1.25);
        h = mf32(h, r.f); h = mf32(h, r.g); h = m64(h, (uint64_t)r.k);
    }
    { BfD r = fn_bfd(3, (BfD){2, 3, 5.5}, 1.25); h = m64(h, (uint64_t)r.a); h = mf64(h, r.d); }
    { DBf r = fn_dbf(2, (DBf){-7.25, 1, 2}, 0.5); h = mf64(h, r.d); h = m64(h, (uint64_t)r.b); }
#ifndef PAAL_TEST_ZERO_BITFIELD_ABI
#define PAAL_TEST_ZERO_BITFIELD_ABI 1
#endif
#if PAAL_TEST_ZERO_BITFIELD_ABI
    { FZeroF r = fn_fzerof(4, (FZeroF){1.5f, 2.5f}, 0.25); h = mf32(h, r.f); h = mf32(h, r.g); }
    { FLongZeroF r = fn_flzf(5, (FLongZeroF){3.5f, 4.5f}, 0.75); h = mf32(h, r.f); h = mf32(h, r.g); }
#endif
    { PackCI r = fn_packci(3, (PackCI){-4, 1000}, 7.0); h = m64(h, (uint64_t)r.c); h = m64(h, (uint64_t)r.i); }
    { PackCF r = fn_packcf(2, (PackCF){5, -1.25f}, 2.5); h = m64(h, (uint64_t)r.c); h = mf32(h, r.f); }
    { PackCL r = fn_packcl(9, (PackCL){-2, 0x100000005LL}, 4.0); h = m64(h, (uint64_t)r.c); h = m64(h, (uint64_t)r.l); }
    { PackFD r = fn_packfd(1, (PackFD){2.5f, -8.25}, 3.5); h = mf32(h, r.f); h = mf64(h, r.d); }
    { PackFF r = fn_packff(2, (PackFF){1.5f, -2.5f}, 0.5); h = mf32(h, r.f); h = mf32(h, r.g); }
    { PackIS r = fn_packis(3, (PackIS){77, -12}, 5.0); h = m64(h, (uint64_t)r.a); h = m64(h, (uint64_t)r.b); }
    { PackLC r = fn_packlc(4, (PackLC){-5555555LL, 9}, 2.0); h = m64(h, (uint64_t)r.a); h = m64(h, (uint64_t)r.c); }
    { PackDC r = fn_packdc(5, (PackDC){9.5, -3}, 1.25); h = mf64(h, r.d); h = m64(h, (uint64_t)r.c); }
    {
        PackDFC r = fn_packdfc(6, (PackDFC){-4.25, 1.5f, 7}, 0.75);
        h = mf64(h, r.d); h = mf32(h, r.f); h = m64(h, (uint64_t)r.c);
    }
    {
        CharPackFF r = fn_cpff(2, (CharPackFF){3, {1.25f, 2.75f}}, 0.5);
        h = m64(h, (uint64_t)r.c); h = mf32(h, r.p.f); h = mf32(h, r.p.g);
    }
    { UPackL u; u.l = 0x1122334455667788LL; UPackL r = fn_upackl(3, u, 4.0); h = m64(h, (uint64_t)r.l); }
    {
        UFMix u; memset(&u, 0, sizeof(u)); u.s.f = 2.5f; u.s.l = -77;
        UFMix r = fn_ufmix(9, u, 1.5); h = mf32(h, r.s.f); h = m64(h, (uint64_t)r.s.l);
    }
    { EmptyF r = fn_emptyf(1, (EmptyF){ .f = 6.25f }, 2.5); h = mf32(h, r.f); }
    {
        MixFL r = fn_mixfl_spill(
            1, 2, 3, 4, 5, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, (MixFL){1.25f, 99}, 11, 4.5);
        h = mf32(h, r.f); h = m64(h, (uint64_t)r.l);
    }
    printf("struct_abi=%016llx\n", (unsigned long long)h);
    return 0;
}
"""


def _gcc_has_sysv_zero_bitfield_abi() -> bool:
    """
    GCC < 12.1 misclassified structs with zero-width bitfields (`{ float f; int : 0; float g; }`) as INTEGER instead
    of SSE on SysV AMD64 (GCC PR target/102024, fixed in GCC 12.1 to match the psABI and Clang).
    """

    macros = subprocess.check_output(['gcc', '-dM', '-E', '-x', 'c', '/dev/null'], text=True, timeout=10)
    if '#define __clang__ ' in macros:
        return True
    for line in macros.splitlines():
        if line.startswith('#define __GNUC__ '):
            try:
                return int(line.split()[2]) >= 12
            except (IndexError, ValueError):
                return True
    return True


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc')
def test_sysv_struct_padding_packed_bitfield_abi_interop_with_gcc(tmp_path) -> None:
    """Verify SysV AMD64 ABI parity with GCC for padding-with-float, over-aligned, bitfield, and packed structs."""

    td = str(tmp_path)
    cal_c = os.path.join(td, 'cal.c')
    mai_c = os.path.join(td, 'mai.c')
    with open(cal_c, 'w', encoding='utf-8') as f:
        f.write(_STRUCT_ABI_CLASSIFICATION_CALLEE_C)
    with open(mai_c, 'w', encoding='utf-8') as f:
        f.write(_STRUCT_ABI_CLASSIFICATION_CALLER_C)

    zero_bf_flag = '1' if _gcc_has_sysv_zero_bitfield_abi() else '0'
    gcc_def = f'-DPAAL_TEST_ZERO_BITFIELD_ABI={zero_bf_flag}'

    gcc_cal_o = os.path.join(td, 'gcc_cal.o')
    gcc_mai_o = os.path.join(td, 'gcc_mai.o')
    gcc_exe = os.path.join(td, 'gcc_exe')
    subprocess.run(['gcc', '-std=gnu11', '-O2', gcc_def, '-c', cal_c, '-o', gcc_cal_o], check=True)
    subprocess.run(['gcc', '-std=gnu11', '-O2', gcc_def, '-c', mai_c, '-o', gcc_mai_o], check=True)
    subprocess.run(['gcc', '-O2', gcc_mai_o, gcc_cal_o, '-o', gcc_exe], check=True)
    gcc_out = subprocess.check_output([gcc_exe], text=True, timeout=10).strip()

    bundle = _probe_host_bundle()
    vfs = bundle.build_vfs()
    drv = CompilerDriver(verify_ir=True)
    pp = dc.replace(
        bundle.preprocess,
        defines=(*bundle.preprocess.defines, ('PAAL_TEST_ZERO_BITFIELD_ABI', zero_bf_flag)),
    )
    cfg = CompileConfig(target=bundle.target, preprocess=pp, optimize=OptimizeConfig(level=2))
    p_cal = drv.compile_unit(SourceInput(cal_c, _STRUCT_ABI_CLASSIFICATION_CALLEE_C), config=cfg, vfs=vfs)
    p_mai = drv.compile_unit(SourceInput(mai_c, _STRUCT_ABI_CLASSIFICATION_CALLER_C), config=cfg, vfs=vfs)
    with open(gcc_cal_o, 'rb') as f:
        gcc_cal_b = f.read()
    with open(gcc_mai_o, 'rb') as f:
        gcc_mai_b = f.read()

    for label, objs in (
        (
            'paal_paal',
            [LinkInput(name='m.o', raw_bytes=p_mai.object_bytes), LinkInput(name='c.o', raw_bytes=p_cal.object_bytes)],
        ),
        (
            'gcc_paal',
            [LinkInput(name='m.o', raw_bytes=gcc_mai_b), LinkInput(name='c.o', raw_bytes=p_cal.object_bytes)],
        ),
        (
            'paal_gcc',
            [LinkInput(name='m.o', raw_bytes=p_mai.object_bytes), LinkInput(name='c.o', raw_bytes=gcc_cal_b)],
        ),
    ):
        linked = drv.link_units(objs, config=bundle.effective_link, vfs=vfs)
        exe = os.path.join(td, f'exe_{label}')
        _write_exec(exe, linked.data)
        out = subprocess.check_output([exe], text=True, timeout=10).strip()
        assert out == gcc_out, f'{label}: {out!r} != {gcc_out!r}'


def test_cross_arch_typedef_abi_classification_and_packed_zero_bitfield() -> None:
    """Darwin-safe check for SysV AMD64 & AAPCS64 canonical typedef classification and packed `:0` bitfield layout."""

    src = """
    typedef signed char int8_t;
    typedef int int32_t;
    typedef long long int64_t;
    typedef struct { float f; int64_t l; } MixFL;
    typedef struct { int64_t l; float f; } MixLF;
    typedef struct __attribute__((aligned(16))) { float f; } Al16F;
    typedef struct __attribute__((packed)) { int8_t c; int32_t i; } PackCI;
    typedef struct __attribute__((packed)) { float f; float g; } PackFF;
    typedef union { float a[2]; float b; } UF2F1;
    typedef struct { float f; int : 0; float g; } FZeroF;
    typedef struct __attribute__((packed)) { int8_t f0; int : 0; int8_t f1; } PackZeroBf2;
    #if defined(__aarch64__) && !defined(__APPLE__)
    _Static_assert(sizeof(PackZeroBf2) == 8 && _Alignof(PackZeroBf2) == 4, "PackZeroBf2 aapcs64");
    #else
    _Static_assert(sizeof(PackZeroBf2) == 5 && _Alignof(PackZeroBf2) == 1, "PackZeroBf2");
    #endif
    _Static_assert(__builtin_offsetof(PackZeroBf2, f1) == 4, "PackZeroBf2.f1");

    typedef struct { _Alignas(16) int32_t a; int32_t b; } Al16II;

    MixFL f_mixfl(MixFL x) { return x; }
    MixLF f_mixlf(MixLF x) { return x; }
    Al16F f_al16f(Al16F x) { return x; }
    PackCI f_packci(PackCI x) { return x; }
    PackFF f_packff(PackFF x) { return x; }
    UF2F1 f_uf2f1(UF2F1 x) { return x; }
    FZeroF f_fzerof(FZeroF x) { return x; }
    int64_t f_al16_pad1(int64_t p0, Al16II v, int64_t tail) { return p0 + v.a + v.b + tail; }
    int64_t f_al16_stkodd(
        int64_t a0, int64_t a1, int64_t a2, int64_t a3,
        int64_t a4, int64_t a5, int64_t a6, int64_t a7,
        int64_t s0, Al16II v, int64_t tail
    ) {
        return a0 + a1 + a2 + a3 + a4 + a5 + a6 + a7 + s0 + v.a + v.b + tail;
    }
    """
    drv = CompilerDriver(verify_ir=True)

    def td_of(mod: IrModule, fn_name: str) -> IrTypeDef:
        rty = next(fn.ret_ty for fn in mod.functions if fn.name == fn_name)
        assert isinstance(rty, AggType)
        return next(td for td in mod.typedefs if td.name == rty.name)

    # 1. SysV AMD64 canonical eightbyte classification
    mod_x64 = drv.compile_to_ir(SourceInput('abi.c', src), config=CompileConfig(target=target_linux_amd64()))
    assert td_of(mod_x64, 'f_mixfl').fields == (IrTypeField(IR_F64, 1), IrTypeField(IR_U64, 1))
    assert td_of(mod_x64, 'f_mixlf').fields == (IrTypeField(IR_U64, 1), IrTypeField(IR_F64, 1))
    assert td_of(mod_x64, 'f_al16f').fields == (IrTypeField(IR_F64, 1),)
    assert td_of(mod_x64, 'f_al16f').align == 16
    assert td_of(mod_x64, 'f_packci').fields == ()  # Unaligned field -> MEMORY (dark) on SysV AMD64
    assert td_of(mod_x64, 'f_packff').fields == (IrTypeField(IR_F32, 2),)
    assert td_of(mod_x64, 'f_fzerof').fields == (IrTypeField(IR_F32, 2),)

    # 2. ARM64 AAPCS64 HFA + GPR classification, align-16 even-GPR/stack ABI, & clean codegen (Linux & Darwin ARM64)
    for is_darwin, targ in ((False, target_linux_arm64()), (True, target_darwin_arm64())):
        mod_a64 = drv.compile_to_ir(SourceInput('abi.c', src), config=CompileConfig(target=targ))
        assert td_of(mod_a64, 'f_mixfl').fields == (IrTypeField(IR_U8, 16),)
        assert td_of(mod_a64, 'f_packci').fields == (IrTypeField(IR_U8, 5),)
        assert td_of(mod_a64, 'f_packff').fields == (IrTypeField(IR_F32, 2),)
        assert td_of(mod_a64, 'f_fzerof').fields == (IrTypeField(IR_F32, 2),)
        assert td_of(mod_a64, 'f_uf2f1').variants == ((IrTypeField(IR_F32, 2),),)
        obj = drv.compile_unit(
            SourceInput('abi.c', src),
            config=CompileConfig(target=targ, optimize=OptimizeConfig(level=2), emit_asm_text=True),
        )
        assert len(obj.object_bytes) > 0
        asm = obj.unit.asm_text or ''
        # Linux ELF AAPCS64 C.8 aligns 16-byte-aligned composites to an even GPR pair (x2:x3); Apple ARM64 uses x1:x2.
        pad_lbl = '_f_al16_pad1:' if is_darwin else 'f_al16_pad1:'
        pad_idx = asm.index(pad_lbl)
        pad_body = asm[pad_idx:asm.index('ret', pad_idx)]
        if is_darwin:
            assert 'stp\tx1, x2,' in pad_body
        else:
            assert 'stp\tx2, x3,' in pad_body
