"""Differential execution tests comparing `paal.tools.c` (native amd64 & qemu-aarch64) directly against host `gcc`."""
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
_HAS_GCC = shutil.which('gcc') is not None
_QEMU_AARCH64 = shutil.which('qemu-aarch64')


def _diff_against_gcc(tmp_path, name, c_source):
    src_path = os.path.join(str(tmp_path), f'{name}.c')
    with open(src_path, 'w', encoding='utf-8') as f:
        f.write(c_source)

    # 1. Compile & run with host gcc as oracle.
    gcc_exe = os.path.join(str(tmp_path), f'{name}_gcc')
    subprocess.run(['gcc', '-std=gnu11', '-O1', src_path, '-o', gcc_exe], check=True, capture_output=True, text=True)
    gcc_res = subprocess.run([gcc_exe], capture_output=True, text=True, check=False, timeout=10)

    # 2. Compile & pure-Python link with paal.tools.c.
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()
    _, linked = drv.build_with_bundle([SourceInput(src_path, c_source)], bundle=bundle)
    xc_exe = os.path.join(str(tmp_path), f'{name}_xc')
    with open(xc_exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(xc_exe, os.stat(xc_exe).st_mode | stat.S_IXUSR)
    xc_res = subprocess.run([xc_exe], capture_output=True, text=True, check=False, timeout=10)

    assert xc_res.returncode == gcc_res.returncode, (
        f'returncode mismatch: paal.tools.c={xc_res.returncode} vs gcc={gcc_res.returncode}, stderr={xc_res.stderr!r}'
    )
    assert xc_res.stdout == gcc_res.stdout, (
        f'stdout mismatch:\npaal.tools.c: {xc_res.stdout!r}\ngcc: {gcc_res.stdout!r}'
    )


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc oracle')
def test_diff_c11_and_gnu_features(tmp_path):
    src = """
    #include <stdio.h>
    #include <stdint.h>
    #include <stddef.h>

    struct __attribute__((packed)) PackedHdr {
        uint8_t tag;
        uint32_t len;
        uint16_t flags;
    };

    struct __attribute__((aligned(16))) AlignedRec {
        int a;
        int b;
    };

    struct Bits {
        unsigned a : 3;
        unsigned b : 5;
        signed c : 4;
    };

    struct Nested {
        int x;
        struct {
            int vals[3];
        } inner;
    };

    static inline int sq(int n) {
        return n * n;
    }

    static inline int unused_header_helper(int n) {
        return n * 12345;
    }

    static int apply_op(int (*fn)(int, int), int a, int b) {
        return fn(a, b);
    }

    static int add2(int a, int b) { return a + b; }
    static int mul2(int a, int b) { return a * b; }

    int kr_sum(a, b)
        int a;
        int b;
    {
        return a + b * 10;
    }

    int main(void) {
        struct PackedHdr ph = { .tag = 7, .len = 0x12345678u, .flags = 0xabcd };
        struct AlignedRec ar = { 3, 4 };
        struct Bits bs = { .a = 5, .b = 19, .c = -3 };
        struct Nested ns = { .x = 9, .inner.vals[1] = 42, .inner.vals[2] = 77 };
        int rng[5] = { [0 ... 2] = 11, [4] = 99 };

        int x = 6;
        __typeof__(x) y = ({ int tmp = sq(x); tmp + 1; });
        int g1 = _Generic(x, int: 100, double: 200, default: 300);
        int g2 = _Generic(1.5, int: 100, double: 200, default: 300);
        int e1 = 0 ?: 55;
        int e2 = 88 ?: 55;

        int sw = 0;
        for (int i = 0; i < 8; i++) {
            switch (i) {
                case 0 ... 2: sw += 1; break;
                case 3 ... 5: sw += 10; break;
                default: sw += 100; break;
            }
        }

        int fp1 = apply_op(add2, 7, 8);
        int fp2 = apply_op(mul2, 7, 8);

        printf("sz=%zu,%zu off=%zu,%zu\\n",
               sizeof(struct PackedHdr), sizeof(struct AlignedRec),
               __builtin_offsetof(struct PackedHdr, len),
               __builtin_offsetof(struct Nested, inner.vals[2]));
        printf("ph=%u,%u,%u ar=%d,%d\\n", ph.tag, ph.len, ph.flags, ar.a, ar.b);
        printf("bits=%u,%u,%d\\n", bs.a, bs.b, bs.c);
        printf("ns=%d,%d,%d,%d rng=%d,%d,%d,%d,%d\\n",
               ns.x, ns.inner.vals[0], ns.inner.vals[1], ns.inner.vals[2],
               rng[0], rng[1], rng[2], rng[3], rng[4]);
        printf("gnu=%d,%d,%d,%d,%d sw=%d fp=%d,%d kr=%d\\n",
               y, g1, g2, e1, e2, sw, fp1, fp2, kr_sum(3, 4));
        return 0;
    }
    """
    _diff_against_gcc(tmp_path, 'c11_gnu', src)


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc oracle')
def test_inline_and_dead_global_strip_passes():
    src = """
    static inline int helper(int x) { return x * 2 + 1; }
    static inline int dead_helper(int x) { return x * 99; }
    int entry(int a) { return helper(a) + helper(a + 1); }
    """
    drv = CompilerDriver()
    ir = drv.compile_to_ir(
        SourceInput('inl.c', src),
        config=CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=1)),
    )
    fn_names = [f.name for f in ir.functions]
    assert fn_names == ['entry']


@pytest.mark.skipif(_QEMU_AARCH64 is None, reason='qemu-aarch64 not installed')
def test_execute_pure_python_linked_arm64_binary_under_qemu(tmp_path):
    """Cross-compile C -> arm64-linux ELF64 purely in Python and EXECUTE it natively under `qemu-aarch64`!"""

    src = """
    #include <stdint.h>

    struct Vec { int64_t x; int64_t y; };

    static inline int64_t dot(struct Vec a, struct Vec b) {
        return a.x * b.x + a.y * b.y;
    }

    static int64_t sum_to(int64_t n) {
        int64_t acc = 0;
        for (int64_t i = 1; i <= n; i++) {
            acc += i;
        }
        return acc;
    }

    int main(void) {
        struct Vec v1 = { 3, 4 };
        struct Vec v2 = { 5, 6 };
        /* dot = 15 + 24 = 39; sum_to(10) = 55 -> 94 */
        return (int)(dot(v1, v2) + sum_to(10));
    }
    """
    drv = CompilerDriver()
    target = target_linux_arm64()
    _, linked = drv.build_executable(
        [SourceInput('arm64_run.c', src)],
        compile_config=CompileConfig(target=target),
        link_config=LinkConfig(target=target, libraries=(), crt_mode=CrtMode.BUILTIN_SYSCALL),
    )
    exe = os.path.join(str(tmp_path), 'arm64_run')
    with open(exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    assert _QEMU_AARCH64 is not None
    proc = subprocess.run([_QEMU_AARCH64, exe], capture_output=True, text=True, check=False, timeout=10)
    assert proc.returncode == 94, f'qemu-aarch64 returned {proc.returncode}, stderr={proc.stderr!r}'
