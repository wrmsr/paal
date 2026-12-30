"""
End-to-end execution tests for `InlinePass` (`AggType`, high site count, multi-round) and dense `Switch` jump tables
on both native `amd64-linux` and cross-compiled `arm64-linux` (under `qemu-aarch64`), plus PIC shared libraries.
"""
import ctypes
import os
import platform
import shutil
import stat
import subprocess
import sys

import pytest

from ..configs import CompileConfig
from ..configs import CrtMode
from ..configs import LinkConfig
from ..configs import OptimizeConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..probe import HostToolchainProber
from ..targets import target_linux_amd64
from ..targets import target_linux_arm64


_IS_LINUX_AMD64 = getattr(sys, 'platform') == 'linux' and platform.machine() in ('x86_64', 'amd64')
_QEMU_AARCH64 = shutil.which('qemu-aarch64')


_OPT_PROG_SRC = """
#include <stdint.h>

typedef union {
    uint64_t bits;
} StackRef;

typedef struct {
    int a;
    int b;
    int c;
} Triple;

static inline StackRef sr_from_int(int64_t v) {
    StackRef r;
    r.bits = ((uint64_t)v << 2) | 3ULL;
    return r;
}

static inline int sr_is_tagged(StackRef s) {
    return (s.bits & 3ULL) == 3ULL;
}

static inline int64_t sr_as_int(StackRef s) {
    return (int64_t)s.bits >> 2;
}

/* Multi-block aggregate-returning static inline */
static inline StackRef sr_choose(int cond, StackRef a, StackRef b) {
    if (cond) {
        return sr_from_int(sr_as_int(a) + 1);
    }
    return sr_from_int(sr_as_int(b) * 2);
}

/* Mutating aggregate param must NOT mutate caller's struct! */
static inline Triple mutate_copy(Triple t) {
    t.a += 100;
    t.b += 200;
    t.c += 300;
    return t;
}

static int dense_switch_zero(int x) {
    switch (x) {
        case 0: return 10;
        case 1: return 20;
        case 2: return 30;
        case 3: return 40;
        case 4: return 50;
        case 5: return 60;
        case 7: return 80;
        case 9: return 100;
        default: return -1;
    }
}

static int dense_switch_negative(int x) {
    switch (x) {
        case -5: return 1;
        case -4: return 2;
        case -3: return 3;
        case -2: return 4;
        case -1: return 5;
        case 0: return 6;
        case 1: return 7;
        case 2: return 8;
        default: return -99;
    }
}

static int dense_switch_intmin(int x) {
    switch (x) {
        case (-2147483647 - 1): return 11;
        case (-2147483647): return 12;
        case (-2147483646): return 13;
        case (-2147483645): return 14;
        case (-2147483644): return 15;
        case (-2147483643): return 16;
        default: return 0;
    }
}

static int dense_switch_64(int64_t x) {
    switch (x) {
        case 10000000000LL: return 1;
        case 10000000001LL: return 2;
        case 10000000002LL: return 3;
        case 10000000003LL: return 4;
        case 10000000004LL: return 5;
        case 10000000005LL: return 6;
        default: return -7;
    }
}

static int mixed_dense_and_sparse(int x) {
    switch (x) {
        case -100000: return 77;
        case 10: return 1;
        case 11: return 2;
        case 12: return 3;
        case 13: return 4;
        case 14: return 5;
        case 15: return 6;
        case 16: return 7;
        case 100000: return 88;
        default: return -1;
    }
}

static int run_computed_goto_vm(const int *code, int n) {
    static void *table[6] = { &&OP_ADD, &&OP_SUB, &&OP_MUL, &&OP_XOR, &&OP_INC, &&OP_HALT };
    int acc = 0;
    int pc = 0;
    goto *table[code[pc++]];
OP_ADD:
    acc += code[pc++];
    goto *table[code[pc++]];
OP_SUB:
    acc -= code[pc++];
    goto *table[code[pc++]];
OP_MUL:
    acc *= code[pc++];
    goto *table[code[pc++]];
OP_XOR:
    acc ^= code[pc++];
    goto *table[code[pc++]];
OP_INC:
    acc += 1;
    goto *table[code[pc++]];
OP_HALT:
    return (pc <= n) ? acc : -1;
}

int run_all_checks(void) {
    /* 1. Aggregate inline + > 25 sites */
    int64_t total = 0;
    for (int i = 0; i < 30; i++) {
        StackRef a = sr_from_int(i);
        StackRef b = sr_from_int(i + 5);
        StackRef c = sr_choose(i & 1, a, b);
        if (!sr_is_tagged(c)) return 1;
        total += sr_as_int(c);
    }
    /* Even i (0,2,..,28): 2*(i+5) -> sum = 2*(15*14 + 15*5) = 570
       Odd i (1,3,..,29): (i+1) -> sum = 2+4+..+30 = 240 -> total = 810 */
    if (total != 810) return 2;

    /* 2. Pass-by-value struct mutation isolation */
    Triple orig = { 1, 2, 3 };
    Triple mod = mutate_copy(orig);
    if (orig.a != 1 || orig.b != 2 || orig.c != 3) return 3;
    if (mod.a != 101 || mod.b != 202 || mod.c != 303) return 4;

    /* 3. Dense 0-based switch */
    if (dense_switch_zero(0) != 10) return 10;
    if (dense_switch_zero(5) != 60) return 11;
    if (dense_switch_zero(6) != -1) return 12;
    if (dense_switch_zero(7) != 80) return 13;
    if (dense_switch_zero(9) != 100) return 14;
    if (dense_switch_zero(10) != -1) return 15;
    if (dense_switch_zero(-1) != -1) return 16;

    /* 4. Negative-range signed switch */
    if (dense_switch_negative(-6) != -99) return 20;
    if (dense_switch_negative(-5) != 1) return 21;
    if (dense_switch_negative(0) != 6) return 22;
    if (dense_switch_negative(2) != 8) return 23;
    if (dense_switch_negative(3) != -99) return 24;
    if (dense_switch_negative(-2147483647 - 1) != -99) return 25;

    /* 5. INT32_MIN-near switch (tests modular wraparound soundness) */
    if (dense_switch_intmin(-2147483647 - 1) != 11) return 30;
    if (dense_switch_intmin(-2147483643) != 16) return 31;
    if (dense_switch_intmin(-2147483642) != 0) return 32;
    if (dense_switch_intmin(2147483647) != 0) return 33;

    /* 6. 64-bit switch */
    if (dense_switch_64(10000000000LL) != 1) return 40;
    if (dense_switch_64(10000000005LL) != 6) return 41;
    if (dense_switch_64(10000000006LL) != -7) return 42;
    if (dense_switch_64(9999999999LL) != -7) return 43;
    /* Lower 32 bits match 10000000000LL, upper 32 bits differ! */
    if (dense_switch_64(10000000000LL + (1LL << 32)) != -7) return 44;

    /* 7. Mixed dense cluster + sparse outliers */
    if (mixed_dense_and_sparse(-100000) != 77) return 50;
    if (mixed_dense_and_sparse(10) != 1) return 51;
    if (mixed_dense_and_sparse(16) != 7) return 52;
    if (mixed_dense_and_sparse(100000) != 88) return 53;
    if (mixed_dense_and_sparse(0) != -1) return 54;

    /* 8. Computed goto VM */
    int prog[] = { 0, 10, 4, 2, 3, 1, 5, 3, 12, 5 };
    /* ((0 + 10) + 1) * 3 - 5 ^ 12 = (33 - 5) ^ 12 = 28 ^ 12 = 16 */
    if (run_computed_goto_vm(prog, 10) != 16) return 60;

    return 42;
}

int main(void) {
    return run_all_checks();
}
"""


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_inline_and_jmptab_amd64_freestanding(tmp_path):
    drv = CompilerDriver()
    target = target_linux_amd64()
    _, linked = drv.build_executable(
        [SourceInput('opt_prog.c', _OPT_PROG_SRC)],
        compile_config=CompileConfig(target=target, optimize=OptimizeConfig(level=1)),
        link_config=LinkConfig(target=target, libraries=(), crt_mode=CrtMode.BUILTIN_SYSCALL),
    )
    exe = os.path.join(str(tmp_path), 'opt_amd64')
    with open(exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    res = subprocess.run([exe], capture_output=True, text=True, check=False, timeout=10)
    assert res.returncode == 42


@pytest.mark.skipif(
    not (_IS_LINUX_AMD64 and _QEMU_AARCH64 is not None),
    reason='requires Linux amd64 host and qemu-aarch64',
)
def test_e2e_inline_and_jmptab_arm64_qemu(tmp_path):
    drv = CompilerDriver()
    target = target_linux_arm64()
    _, linked = drv.build_executable(
        [SourceInput('opt_prog.c', _OPT_PROG_SRC)],
        compile_config=CompileConfig(target=target, optimize=OptimizeConfig(level=1)),
        link_config=LinkConfig(target=target, libraries=(), crt_mode=CrtMode.BUILTIN_SYSCALL),
    )
    exe = os.path.join(str(tmp_path), 'opt_arm64')
    with open(exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    assert _QEMU_AARCH64 is not None
    res = subprocess.run([_QEMU_AARCH64, exe], capture_output=True, text=True, check=False, timeout=10)
    assert res.returncode == 42


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native PIC shared library test requires Linux amd64')
def test_e2e_jmptab_pic_shared_library(tmp_path):
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()
    _, linked = drv.build_shared_library(
        [SourceInput('opt_lib.c', _OPT_PROG_SRC)],
        bundle=bundle,
        soname='libopt_jt.so',
        optimize=OptimizeConfig(level=1),
    )
    so_path = os.path.join(str(tmp_path), 'libopt_jt.so')
    with open(so_path, 'wb') as f:
        f.write(linked.data)
    lib = ctypes.CDLL(so_path)
    lib.run_all_checks.restype = ctypes.c_int
    assert lib.run_all_checks() == 42
