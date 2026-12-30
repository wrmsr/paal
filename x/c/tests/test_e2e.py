"""
End-to-end tests: preprocess -> parse -> C-IR -> QBE -> asm -> pure-Python ELF64 link -> execute native binary!

Zero external compilers, assemblers, preprocessors, or linkers are invoked when building any binary here.
"""
import os
import platform
import shutil
import stat
import subprocess
import sys

import pytest

from paal.asm.objfmts.elf.reading import ElfReader
from paal.asm.objfmts.macho.reading import MachoReader

from ..configs import CompileConfig
from ..configs import CrtMode
from ..configs import LinkConfig
from ..configs import PreprocessConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..probe import HostToolchainProber
from ..targets import target_darwin_arm64
from ..targets import target_linux_amd64
from ..targets import target_linux_arm64


_IS_LINUX_AMD64 = getattr(sys, 'platform') == 'linux' and platform.machine() in ('x86_64', 'amd64')


def _run_linked_exe(tmp_path, name, data, args=()):
    exe = os.path.join(str(tmp_path), name)
    with open(exe, 'wb') as f:
        f.write(data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    return subprocess.run([exe, *args], capture_output=True, text=True, check=False, timeout=10)


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_freestanding_syscall_executable(tmp_path):
    """Compile and pure-Python link a standalone static Linux binary with zero libc or external tools."""

    src = """
    #include <stdint.h>
    #include <stdbool.h>

    struct Pair {
        int a;
        int b;
    };

    static struct Pair make_pair(int x, int y) {
        struct Pair p = { .b = y, .a = x };
        return p;
    }

    static int fib(int n) {
        if (n <= 1) return n;
        return fib(n - 1) + fib(n - 2);
    }

    int main(void) {
        struct Pair p = make_pair(fib(8), 21);
        int sum = 0;
        for (int i = 0; i < 5; i++) {
            switch (i) {
                case 0: sum += 1; break;
                case 1:
                case 2: sum += 2; break;
                default: sum += i; break;
            }
        }
        /* fib(8)=21, p.a+p.b=42, sum=1+2+2+3+4=12 -> 54 */
        bool ok = (p.a == 21) && (p.b == 21);
        return ok ? (p.a + p.b + sum) : 1;
    }
    """
    drv = CompilerDriver()
    target = target_linux_amd64()
    _, linked = drv.build_executable(
        [SourceInput('standalone.c', src)],
        compile_config=CompileConfig(target=target),
        link_config=LinkConfig(target=target, libraries=(), crt_mode=CrtMode.BUILTIN_SYSCALL),
    )
    proc = _run_linked_exe(tmp_path, 'standalone', linked.data)
    assert proc.returncode == 54


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_multifile_dynamic_libc_printf(tmp_path):
    """
    Compile TWO separate C files (with shared header, structs, pointers, floats, varargs, static locals,
    and real glibc `<stdio.h>` + `<string.h>`), link them purely in Python against `libc.so.6`, and run!
    """

    hdr_path = os.path.join(str(tmp_path), 'mathops.h')
    with open(hdr_path, 'w', encoding='utf-8') as f:
        f.write(
            'typedef struct Vec2 { double x; double y; } Vec2;\n'
            'extern int g_scale;\n'
            'int sum_array(const int *arr, int n);\n'
            'double dot_vec2(Vec2 a, Vec2 b);\n'
            'int next_counter(void);\n'
            'int sum_varargs(int count, ...);\n',
        )

    unit_a = """
    #include "mathops.h"
    #include <stdarg.h>

    int g_scale = 3;

    static int helper_mul(int x) {
        return x * g_scale;
    }

    int sum_array(const int *arr, int n) {
        int acc = 0;
        for (int i = 0; i < n; i++) {
            acc += helper_mul(arr[i]);
        }
        return acc;
    }

    double dot_vec2(Vec2 a, Vec2 b) {
        return a.x * b.x + a.y * b.y;
    }

    int next_counter(void) {
        static int c = 10;
        c += 5;
        return c;
    }

    int sum_varargs(int count, ...) {
        va_list ap;
        va_start(ap, count);
        int total = 0;
        for (int i = 0; i < count; i++) {
            total += va_arg(ap, int);
        }
        va_end(ap);
        return total;
    }
    """

    unit_b = """
    #include <stdio.h>
    #include <string.h>
    #include "mathops.h"

    static int helper_mul(int x) {
        /* Same static name as unit_a: verifies per-object local symbol isolation! */
        return x + 100;
    }

    int main(int argc, char **argv) {
        int nums[] = {1, 2, 3, 4};
        int s = sum_array(nums, 4);
        Vec2 v1 = {1.5, 2.0};
        Vec2 v2 = {4.0, 3.5};
        double d = dot_vec2(v1, v2);
        int c1 = next_counter();
        int c2 = next_counter();
        int va = sum_varargs(4, 10, 20, 30, 40);
        int loc = helper_mul(7);
        int arglen = (argc > 1) ? (int)strlen(argv[1]) : 0;
        printf("s=%d d=%.1f c=%d,%d va=%d loc=%d arg=%d\\n", s, d, c1, c2, va, loc, arglen);
        return 0;
    }
    """

    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()
    _, linked = drv.build_with_bundle(
        [
            SourceInput(os.path.join(str(tmp_path), 'unit_a.c'), unit_a),
            SourceInput(os.path.join(str(tmp_path), 'unit_b.c'), unit_b),
        ],
        bundle=bundle,
        extra_include_dirs=(str(tmp_path),),
    )

    assert 'libc.so.6' in linked.needed_libraries
    proc = _run_linked_exe(tmp_path, 'multifile', linked.data, args=('paal!',))
    assert proc.returncode == 0, f'stderr={proc.stderr!r}'
    assert proc.stdout == 's=30 d=13.0 c=15,20 va=100 loc=107 arg=5\n'


def test_cross_compile_arm64_linux_and_darwin_objects():
    """Verify cross-compilation to arm64-linux ELF (object + static exe) and arm64-darwin Mach-O .o."""

    src = """
    #include <stdint.h>
    int64_t add_mul(int64_t a, int64_t b, int64_t c) {
        return (a + b) * c;
    }
    int main(void) {
        return (int)add_mul(2, 5, 6);
    }
    """
    drv = CompilerDriver()

    # 1. arm64-linux ELF object + pure-Python linked executable
    t_a64 = target_linux_arm64()
    res_a64 = drv.compile_unit(
        SourceInput('a64.c', src),
        config=CompileConfig(target=t_a64, preprocess=PreprocessConfig()),
    )
    elf_obj = ElfReader().read(res_a64.object_bytes)
    assert any(s.name == 'add_mul' for s in elf_obj.symbols)

    _, linked_a64 = drv.build_executable(
        [SourceInput('a64.c', src)],
        compile_config=CompileConfig(target=t_a64),
        link_config=LinkConfig(target=t_a64, libraries=(), crt_mode=CrtMode.BUILTIN_SYSCALL),
    )
    assert linked_a64.data.startswith(b'\x7fELF')

    # 2. arm64-darwin Mach-O relocatable object
    t_mac = target_darwin_arm64()
    res_mac = drv.compile_unit(
        SourceInput('mac.c', src),
        config=CompileConfig(target=t_mac, preprocess=PreprocessConfig()),
    )
    macho_obj = MachoReader().read(res_mac.object_bytes)
    assert any(s.name == '_add_mul' for s in macho_obj.symbols)


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_c11_atomics_multithreaded_amd64(tmp_path):
    """Compile and pure-Python link a C11 <stdatomic.h> + <pthread.h> multi-threaded program and run natively."""

    src = """
    #include <stdio.h>
    #include <stdint.h>
    #include <stdbool.h>
    #include <stdatomic.h>
    #include <pthread.h>

    static atomic_ulong g_sum = 0;
    static atomic_uint g_mask = 0;
    static atomic_flag g_lock = ATOMIC_FLAG_INIT;
    static int g_protected = 0;

    static void *worker(void *arg) {
        int tid = *(int *)arg;
        for (int i = 0; i < 5000; i++) {
            atomic_fetch_add(&g_sum, 1);
        }
        atomic_fetch_or(&g_mask, (1u << tid));
        while (atomic_flag_test_and_set(&g_lock)) {}
        g_protected += tid + 1;
        atomic_flag_clear(&g_lock);
        return NULL;
    }

    int main(void) {
        atomic_uchar b = 10;
        atomic_ushort h = 1000;
        atomic_int w = -5;
        atomic_long l = 1000000L;

        atomic_store(&b, 0x20);
        if (atomic_load(&b) != 0x20) return 1;
        if (atomic_exchange(&b, 0x30) != 0x20 || atomic_load(&b) != 0x30) return 2;
        if (atomic_fetch_add(&b, 5) != 0x30 || atomic_load(&b) != 0x35) return 3;
        if (atomic_fetch_sub(&h, 250) != 1000 || atomic_load(&h) != 750) return 4;
        if (atomic_fetch_and(&h, 0xFF) != 750 || atomic_load(&h) != (750 & 0xFF)) return 5;
        if (atomic_fetch_xor(&w, 0) != -5) return 6;

        long exp = 999;
        if (atomic_compare_exchange_strong(&l, &exp, 2000000L)) return 7;
        if (exp != 1000000L) return 8;
        if (!atomic_compare_exchange_strong(&l, &exp, 2000000L)) return 9;
        if (atomic_load(&l) != 2000000L) return 10;
        atomic_thread_fence(memory_order_seq_cst);

        pthread_t threads[4];
        int tids[4] = {0, 1, 2, 3};
        for (int i = 0; i < 4; i++) {
            pthread_create(&threads[i], NULL, worker, &tids[i]);
        }
        for (int i = 0; i < 4; i++) {
            pthread_join(threads[i], NULL);
        }
        printf("sum=%lu mask=%u prot=%d\\n",
               (unsigned long)atomic_load(&g_sum),
               (unsigned int)atomic_load(&g_mask),
               g_protected);
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()
    _, linked = drv.build_with_bundle([SourceInput('atomics_mt.c', src)], bundle=bundle)
    proc = _run_linked_exe(tmp_path, 'atomics_mt', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == 'sum=20000 mask=15 prot=10\n'


@pytest.mark.skipif(shutil.which('qemu-aarch64') is None, reason='qemu-aarch64 not installed')
def test_e2e_c11_atomics_arm64_qemu(tmp_path):
    """Cross-compile C11 <stdatomic.h> for arm64-linux, pure-Python link static ELF64, run under qemu-aarch64."""

    src = """
    #include <stdint.h>
    #include <stdbool.h>
    #include <stdatomic.h>

    int main(void) {
        atomic_uchar b = 0;
        atomic_ushort h = 0;
        atomic_uint w = 0;
        atomic_ulong l = 0;

        atomic_store(&b, 0x40);
        if (atomic_load(&b) != 0x40) return 1;
        if (atomic_fetch_add(&b, 0x12) != 0x40 || atomic_load(&b) != 0x52) return 2;
        if (atomic_fetch_or(&b, 0x05) != 0x52 || atomic_load(&b) != 0x57) return 3;

        atomic_store(&h, 0x1000);
        if (atomic_fetch_sub(&h, 0x0100) != 0x1000 || atomic_load(&h) != 0x0F00) return 4;
        if (atomic_fetch_xor(&h, 0x00FF) != 0x0F00 || atomic_load(&h) != 0x0FFF) return 5;

        atomic_store(&w, 100);
        if (atomic_exchange(&w, 200) != 100 || atomic_load(&w) != 200) return 6;
        if (atomic_fetch_and(&w, 0x0F) != 200 || atomic_load(&w) != (200 & 0x0F)) return 7;

        atomic_store(&l, 123456789012345UL);
        unsigned long exp = 42;
        if (atomic_compare_exchange_strong(&l, &exp, 999UL)) return 8;
        if (exp != 123456789012345UL) return 9;
        if (!atomic_compare_exchange_strong(&l, &exp, 987654321098765UL)) return 10;
        if (atomic_load(&l) != 987654321098765UL) return 11;
        atomic_thread_fence(memory_order_seq_cst);
        return 42;
    }
    """
    drv = CompilerDriver()
    t_a64 = target_linux_arm64()
    _, linked = drv.build_executable(
        [SourceInput('arm64_atomics.c', src)],
        compile_config=CompileConfig(target=t_a64),
        link_config=LinkConfig(target=t_a64, libraries=(), crt_mode=CrtMode.BUILTIN_SYSCALL),
    )
    exe = os.path.join(str(tmp_path), 'arm64_atomics')
    with open(exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    proc = subprocess.run(['qemu-aarch64', exe], capture_output=True, text=True, check=False, timeout=10)
    assert proc.returncode == 42, f'rc={proc.returncode} stderr={proc.stderr!r}'
