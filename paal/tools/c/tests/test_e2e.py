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

from ....asm.objfmts.elf.reading import ElfReader
from ....asm.objfmts.macho.reading import MachoReader
from ....utils import dataclasses as dc
from ..configs import CompileConfig
from ..configs import CrtMode
from ..configs import LinkConfig
from ..configs import OptimizeConfig
from ..configs import OutputKind
from ..configs import PreprocessConfig
from ..configs import SymbolVisibility
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..errors import LowerError
from ..errors import PreprocessError
from ..errors import TypeCheckError
from ..link import LinkInput
from ..probe import HostToolchainProber
from ..targets import target_darwin_amd64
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


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native amd64 Linux execution test')
def test_e2e_cpython_bringup_regressions(tmp_path):
    """
    End-to-end regressions for compiler & ELF linker edge cases surfaced while building CPython 3.15.3:
    wide/UTF-16 literals, flexible-array static initializers, mutable `const T *` globals, sub-32-bit signed/unsigned
    bitfields, GNU ELF symbol versioning (`pthread_cond_init@@GLIBC_2.3.2` + `CLOCK_MONOTONIC`), constant float/comma
    expressions, tentative incomplete arrays, noreturn inlining, and `export_dynamic`.
    """

    src = """
    #include <float.h>
    #include <inttypes.h>
    #include <limits.h>
    #include <math.h>
    #include <pthread.h>
    #include <stdbool.h>
    #include <stddef.h>
    #include <stdint.h>
    #include <stdio.h>
    #include <stdlib.h>
    #include <string.h>
    #include <time.h>
    #include <wchar.h>

    #ifndef __has_include
    #error "__has_include must be defined"
    #endif

    // Tentative incomplete array forward declaration completed later (C11 6.9.2).
    static const char g_tentative[];

    // Mutable pointer-to-const globals MUST land in writable .data, not .rodata!
    const wchar_t *g_mut_wptr = NULL;
    static const char *g_mut_cptr = "initial";

    // Flexible array member static initializer MUST grow the emitted object bytes!
    struct FlexDict {
        long refcnt;
        signed char indices[];
    };
    static struct FlexDict g_flex = {
        7,
        { -1, -1, -1, -1, -1, -1, -1, -1 },
    };
    long g_canary = 0x1122334455667788L;

    // Static float arithmetic, comma expr, ternary & array-member decay static addresses.
    static const double g_floats[] = { 9007199254740992. * 1e-16, 1.5 + 2.5 };
    static const size_t g_arr_len = ((void)sizeof(g_floats), sizeof(g_floats) / sizeof(g_floats[0]));
    struct Inner { double buf[4]; };
    struct Outer { struct Inner in; };
    static struct Outer g_outer;
    static double *g_decay_ptr = (&g_outer)->in.buf;
    static double *g_tern_ptr = (1 < 2 ? &g_outer.in.buf[2] : &g_outer.in.buf[0]);

    static const char g_tentative[] = "completed";

    struct SmallBits {
        uint8_t tag;
        bool is_at_end : 1;
        bool is_first_run : 1;
        signed char delta : 3;
        unsigned short flags : 5;
    };

    static int noreturn_helper(int x) {
        if (x) exit(99);
        __builtin_unreachable();
    }

    int exported_probe_fn(void) { return 77; }

    int main(void) {
        // 1. Wide & UTF-16 string literals and sizeof.
        if (sizeof(L"hello") != 6 * sizeof(wchar_t)) return 1;
        if (sizeof(u"ab") != 3 * 2) return 2;
        if (wcscmp(L"surrogateescape", L"surrogate" L"escape") != 0) return 3;
        if (L'\\u00e9' != 0xe9) return 4;

        // 2. Mutable pointer-to-const globals & static locals.
        g_mut_wptr = L"strict";
        g_mut_cptr = "updated";
        static const char *s_local = "a";
        s_local = "b";
        if (wcscmp(g_mut_wptr, L"strict") != 0) return 5;
        if (strcmp(g_mut_cptr, "updated") != 0 || strcmp(s_local, "b") != 0) return 6;

        // 3. Flexible array member static initializer & canary integrity.
        if (g_flex.refcnt != 7 || g_canary != 0x1122334455667788L) return 7;
        for (int i = 0; i < 8; i++) {
            if (g_flex.indices[i] != -1) return 8;
        }

        // 4. Sub-32-bit signed & unsigned bitfields.
        struct SmallBits sb = { 0 };
        sb.tag = 0xAA;
        sb.is_at_end = false;
        sb.is_first_run = true;
        sb.delta = -3;
        sb.flags = 19;
        if (sb.is_at_end != false || sb.is_first_run != true) return 9;
        sb.is_at_end = true;
        sb.is_first_run = false;
        if (sb.is_at_end != true || sb.is_first_run != false) return 10;
        if (sb.delta != -3 || sb.flags != 19 || sb.tag != 0xAA) return 11;

        // 5. GNU symbol versioning: pthread_cond_init@@GLIBC_2.3.2 with CLOCK_MONOTONIC.
        pthread_condattr_t ca;
        pthread_cond_t cond;
        if (pthread_condattr_init(&ca) != 0) return 12;
        if (pthread_condattr_setclock(&ca, CLOCK_MONOTONIC) != 0) return 13;
        if (pthread_cond_init(&cond, &ca) != 0) return 14;
        pthread_cond_destroy(&cond);
        pthread_condattr_destroy(&ca);

        // 6. Static initializers, macros, builtins, tentative array, noreturn call.
        if (g_arr_len != 2 || g_floats[1] != 4.0) return 15;
        if (g_decay_ptr != g_outer.in.buf || g_tern_ptr != &g_outer.in.buf[2]) return 16;
        if (strcmp(g_tentative, "completed") != 0) return 17;
        if (SSIZE_MAX <= 0 || DBL_MAX_10_EXP != 308) return 18;
        if (UINT64_MAX != 0xFFFFFFFFFFFFFFFFULL || ULLONG_MAX != UINT64_MAX || SIZE_MAX != UINT64_MAX) return 22;
        if ('\\x80' != -128 || (signed char)'\\x80' != '\\x80') return 23;
        if (!__builtin_signbit(-0.0) || __builtin_signbit(0.0) || !__builtin_signbitf(-1.0f)) return 24;
        if (__builtin_frame_address(0) == NULL) return 19;
        if (!isinf(__builtin_inff()) || !isnan(__builtin_nanf(""))) return 20;
        if (0) return noreturn_helper(1);
        char buf[64];
        snprintf(buf, sizeof(buf), "%" PRIxPTR, (uintptr_t)0xdeadbeef);
        if (strcmp(buf, "deadbeef") != 0) return 21;
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()
    comp = drv.compile_unit(
        SourceInput('cpy_regressions.c', src),
        config=CompileConfig(target=bundle.target, preprocess=bundle.preprocess),
    )
    assert bundle.link is not None
    linked = drv.link_units(
        [LinkInput(name='cpy_regressions.o', asm_module=comp.unit.asm_module)],
        config=dc.replace(bundle.link, libraries=('c', 'm'), export_dynamic=True),
    )
    assert b'exported_probe_fn\x00' in linked.data
    proc = _run_linked_exe(tmp_path, 'cpy_regressions', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_mimalloc_tls_slot_and_builtins(tmp_path):
    """Covers mimalloc/free-threading primitives: `%fs:ofs` TLS slot read, `__builtin_assume_aligned`, fences."""

    src = """
    #include <pthread.h>
    #include <stddef.h>
    #include <stdint.h>

    static inline void *read_tls_slot(size_t slot) {
        void *res;
        const size_t ofs = slot * sizeof(void *);
        __asm__("movq %%fs:%1, %0" : "=r"(res) : "m"(*((void **)ofs)) : );
        return res;
    }

    static void *worker(void *arg) {
        uintptr_t *out = (uintptr_t *)__builtin_assume_aligned(arg, 8);
        __builtin_assume(out != NULL);
        __asm__ volatile("nop" ::: "memory");
        __asm__ volatile("mfence");
        void *tp = __builtin_thread_pointer();
        void *s0 = read_tls_slot(0);
        if (tp == NULL || tp != s0) {
            *out = 0;
        } else {
            *out = (uintptr_t)tp;
        }
        return NULL;
    }

    int main(void) {
        uintptr_t main_tp = (uintptr_t)read_tls_slot(0);
        if (main_tp == 0 || main_tp != (uintptr_t)__builtin_thread_pointer()) return 1;
        uintptr_t t1_tp = 0, t2_tp = 0;
        pthread_t th1, th2;
        if (pthread_create(&th1, NULL, worker, &t1_tp) != 0) return 2;
        if (pthread_create(&th2, NULL, worker, &t2_tp) != 0) return 3;
        pthread_join(th1, NULL);
        pthread_join(th2, NULL);
        if (t1_tp == 0 || t2_tp == 0) return 4;
        if (t1_tp == main_tp || t2_tp == main_tp || t1_tp == t2_tp) return 5;
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()
    comp = drv.compile_unit(
        SourceInput('mimalloc_tls.c', src),
        config=CompileConfig(target=bundle.target, preprocess=bundle.preprocess),
    )
    assert bundle.link is not None
    linked = drv.link_units(
        [LinkInput(name='mimalloc_tls.o', asm_module=comp.unit.asm_module)],
        config=dc.replace(bundle.link, libraries=('c',)),
    )
    proc = _run_linked_exe(tmp_path, 'mimalloc_tls', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'


@pytest.mark.skipif(shutil.which('qemu-aarch64') is None, reason='requires qemu-aarch64')
def test_e2e_arm64_va_list_wchar_weak_undef_and_init_array(tmp_path):
    """Cross-compile & run arm64-linux ELF testing va_list forwarding, unsigned wchar_t, weak undefs, init_array."""

    src = """
    // Forward-declare using __builtin_va_list BEFORE <stdarg.h> is included!
    static int vsum(int count, __builtin_va_list ap);
    #include <stdarg.h>
    #include <stddef.h>

    #if !defined(__aarch64__) || !defined(__AARCH64EL__)
    #error "expected __aarch64__ and __AARCH64EL__"
    #endif
    _Static_assert((wchar_t)-1 > 0, "arm64-linux wchar_t must be unsigned");
    _Static_assert((char)-1 > 0, "arm64-linux char must be unsigned");

    extern void (*__init_array_start[])(void);
    extern void (*__init_array_end[])(void);
    __attribute__((weak)) extern int unresolved_optional_hook(void);

    static int g_ctor_ran = 0;

    __attribute__((constructor))
    static void my_ctor(void) {
        g_ctor_ran = 17;
    }

    static int vsum(int count, va_list ap) {
        int acc = 0;
        for (int i = 0; i < count; i++) {
            acc += va_arg(ap, int);
        }
        return acc;
    }

    static int sum_all(int count, ...) {
        va_list ap, ap2;
        va_start(ap, count);
        va_copy(ap2, ap);
        int a = vsum(count, ap);
        int b = vsum(count, ap2);
        va_end(ap2);
        va_end(ap);
        return a + b;
    }

    int main(void) {
        // Run init_array manually (freestanding syscall CRT skips libc __libc_start_main).
        for (void (**fn)(void) = __init_array_start; fn < __init_array_end; fn++) {
            (*fn)();
        }
        if (g_ctor_ran != 17) return 1;
        if (unresolved_optional_hook != (int (*)(void))0) return 2;
        int total = sum_all(5, 1, 2, 3, 4, 5);
        if (total != 30) return 3;
        return 0;
    }
    """
    target = target_linux_arm64()
    drv = CompilerDriver()
    comp = drv.compile_unit(
        SourceInput('arm64_abi.c', src),
        config=CompileConfig(
            target=target,
            preprocess=PreprocessConfig(include_builtin_headers=True, gnu_compat_shims=False),
        ),
    )
    linked = drv.link_units(
        [LinkInput(name='arm64_abi.o', raw_bytes=comp.object_bytes)],
        config=LinkConfig(target=target, libraries=(), crt_mode=CrtMode.BUILTIN_SYSCALL),
    )
    exe = os.path.join(str(tmp_path), 'arm64_abi')
    with open(exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    proc = subprocess.run(['qemu-aarch64', exe], capture_output=True, text=True, check=False, timeout=15)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_attribute_cleanup(tmp_path):
    """Comprehensive differential test of `__attribute__((cleanup(fn)))` against host `gcc`."""

    src = """
    #include <stdio.h>
    #include <stdlib.h>

    #if !__has_attribute(cleanup)
    #error "__has_attribute(cleanup) must be true"
    #endif

    static void cln_int(int *p) { printf("i:%d ", *p); *p = -1; }
    static int cln_int_ret(int *p) { printf("r:%d ", *p); *p = -2; return 99; }
    static void cln_ptr(void *vp) {
        char **pp = (char **)vp;
        printf("p:%s ", *pp ? *pp : "null");
        *pp = NULL;
    }

    struct Pair { int a; int b; };
    static void cln_pair(struct Pair *p) {
        printf("pair:%d,%d ", p->a, p->b);
        p->a = 0;
        p->b = 0;
    }

    static int test_return_scalar(void) {
        __attribute__((cleanup(cln_int))) int x = 42;
        return x;
    }

    static struct Pair test_return_struct(void) {
        struct Pair __attribute__((__cleanup__(cln_pair))) p = { 10, 20 };
        return p;
    }

    static void test_void_fallthrough(void) {
        int a __attribute__((cleanup(cln_int))) = 1, __attribute__((cleanup(cln_int_ret))) b = 2;
        __attribute__((cleanup(cln_int))) int c = 3, d = 4;
        char * __attribute__((cleanup(cln_ptr))) s = "ok";
        (void)a; (void)b; (void)c; (void)d; (void)s;
    }

    static void test_loops_and_switch(void) {
        for (int h __attribute__((cleanup(cln_int))) = 100; h < 103; h++) {
            __attribute__((cleanup(cln_int))) int body = h * 10;
            if (h == 100) {
                __attribute__((cleanup(cln_int))) int inner = 1;
                (void)inner;
                continue;
            }
            if (h == 101) {
                switch (h) {
                    case 101: {
                        __attribute__((cleanup(cln_int))) int swv = 77;
                        (void)swv;
                        break;
                    }
                }
            }
            if (h == 102) {
                __attribute__((cleanup(cln_int))) int brkv = 99;
                (void)brkv;
                break;
            }
        }
    }

    static void test_goto_forward_and_backward(void) {
        __attribute__((cleanup(cln_int))) int outer = 500;
        (void)outer;
        {
            __attribute__((cleanup(cln_int))) int mid = 501;
            (void)mid;
            {
                __attribute__((cleanup(cln_int))) int leaf = 502;
                (void)leaf;
                goto done;
            }
        }
    done:
        ;
        int n = 0;
        __attribute__((cleanup(cln_int))) int keep = 600;
        (void)keep;
    retry:
        ;
        __attribute__((cleanup(cln_int))) int per_iter = 700 + n;
        (void)per_iter;
        n++;
        if (n < 2) {
            goto retry;
        }
    }

    static void test_stmt_expr(void) {
        struct Pair got = ({
            __attribute__((cleanup(cln_pair))) struct Pair tmp = { 7, 8 };
            tmp;
        });
        printf("se:%d,%d ", got.a, got.b);
    }

    int main(void) {
        int s = test_return_scalar();
        printf("ret=%d | ", s);
        struct Pair p = test_return_struct();
        printf("retp=%d,%d | ", p.a, p.b);
        test_void_fallthrough();
        printf("| ");
        test_loops_and_switch();
        printf("| ");
        test_goto_forward_and_backward();
        printf("| ");
        test_stmt_expr();
        printf("\\n");
        return 0;
    }
    """

    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()
    comp = drv.compile_unit(
        SourceInput('cleanup_test.c', src),
        config=CompileConfig(target=bundle.target, preprocess=bundle.preprocess),
    )
    assert bundle.link is not None
    linked = drv.link_units(
        [LinkInput(name='cleanup_test.o', asm_module=comp.unit.asm_module)],
        config=dc.replace(bundle.link, libraries=('c',)),
    )
    proc_xc = _run_linked_exe(tmp_path, 'cleanup_xc', linked.data)
    assert proc_xc.returncode == 0, f'rc={proc_xc.returncode} stderr={proc_xc.stderr!r}'

    # Differential check against host gcc (when available).
    if shutil.which('gcc') is not None:
        c_path = os.path.join(str(tmp_path), 'cleanup_test.c')
        gcc_exe = os.path.join(str(tmp_path), 'cleanup_gcc')
        with open(c_path, 'w', encoding='utf-8') as f:
            f.write(src)
        subprocess.run(['gcc', '-O1', c_path, '-o', gcc_exe], check=True)
        proc_gcc = subprocess.run([gcc_exe], capture_output=True, text=True, check=True, timeout=10)
        assert proc_xc.stdout == proc_gcc.stdout, f'paal.tools.c={proc_xc.stdout!r}\ngcc={proc_gcc.stdout!r}'
    else:
        assert proc_xc.stdout == (
            'i:42 ret=42 | pair:10,20 retp=10,20 | p:ok i:4 i:3 r:2 i:1 | '
            'i:1 i:1000 i:77 i:1010 i:99 i:1020 i:102 | '
            'i:502 i:501 i:700 i:701 i:600 i:500 | pair:7,8 se:7,8 \n'
        )

    # Negative check: cleanup on static variable must be rejected.
    bad_src = 'static void f(int *p) { (void)p; } void g(void) { static int x __attribute__((cleanup(f))) = 0; }'
    with pytest.raises(TypeCheckError, match='cleanup'):
        drv.compile_unit(
            SourceInput('bad_cleanup.c', bad_src),
            config=CompileConfig(target=bundle.target, preprocess=bundle.preprocess),
        )


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_bitcount_and_loop_unroll_execution(tmp_path) -> None:
    """Verify hardware `ctz`/`clz`, SWAR `popcount`, and full/partial loop unrolling edge cases at runtime."""

    src = """
    #include <limits.h>
    #include <stdint.h>
    #include <stdio.h>

    __attribute__((noinline)) static int sum_const4(const int *a) {
        int s = 0;
        for (int i = 0; i < 4; i++) s += a[i];
        return s;
    }

    __attribute__((noinline)) static int sum_const0(const int *a) {
        int s = 99;
        for (int i = 5; i < 5; i++) s += a[i];
        return s;
    }

    __attribute__((noinline)) static int sum_up(const int *a, int n) {
        int s = 0;
        for (int i = 0; i < n; i++) s += a[i];
        return s;
    }

    __attribute__((noinline)) static int sum_down(const int *a, int n) {
        int s = 0;
        for (int i = n; i > 0; i--) s += a[i - 1];
        return s;
    }

    __attribute__((noinline)) static int sum_near_int_max(int start, int lim) {
        int cnt = 0;
        for (int i = start; i < lim; i++) cnt++;
        return cnt;
    }

    int main(void) {
        volatile unsigned int u32_1 = 1U;
        volatile unsigned int u32_hi = 0x80000000U;
        volatile unsigned int u32_mid = 0x00108000U;
        volatile unsigned long long u64_1 = 1ULL;
        volatile unsigned long long u64_hi = 1ULL << 63;
        volatile unsigned long long u64_pat = 0xF0F00F0F5555AAAAULL;
        volatile unsigned int u32_zero = 0U;
        volatile unsigned long long u64_zero = 0ULL;

        if (__builtin_ctz(u32_1) != 0) return 1;
        if (__builtin_ctz(u32_hi) != 31) return 2;
        if (__builtin_ctz(u32_mid) != 15) return 3;
        if (__builtin_clz(u32_1) != 31) return 4;
        if (__builtin_clz(u32_hi) != 0) return 5;
        if (__builtin_clz(u32_mid) != 11) return 6;
        if (__builtin_ctzll(u64_1) != 0) return 7;
        if (__builtin_ctzll(u64_hi) != 63) return 8;
        if (__builtin_ctzll(u64_pat) != 1) return 9;
        if (__builtin_clzll(u64_1) != 63) return 10;
        if (__builtin_clzll(u64_hi) != 0) return 11;
        if (__builtin_clzll(0x0000100000000000ULL) != 19) return 12;
        if (__builtin_popcount(u32_zero) != 0) return 13;
        if (__builtin_popcount(0xFFFFFFFFU) != 32) return 14;
        if (__builtin_popcount(0x12345678U) != 13) return 15;
        if (__builtin_popcountll(u64_zero) != 0) return 16;
        if (__builtin_popcountll(~0ULL) != 64) return 17;
        if (__builtin_popcountll(u64_pat) != 32) return 18;

        int arr[17];
        for (int i = 0; i < 17; i++) arr[i] = i + 1;
        if (sum_const4(arr) != 10) return 20;
        if (sum_const0(arr) != 99) return 21;
        if (sum_up(arr, -3) != 0) return 22;
        if (sum_up(arr, 0) != 0) return 23;
        if (sum_up(arr, 1) != 1) return 24;
        if (sum_up(arr, 3) != 6) return 25;
        if (sum_up(arr, 4) != 10) return 26;
        if (sum_up(arr, 5) != 15) return 27;
        if (sum_up(arr, 17) != 153) return 28;
        if (sum_down(arr, 0) != 0) return 29;
        if (sum_down(arr, 5) != 15) return 30;
        if (sum_down(arr, 17) != 153) return 31;
        if (sum_near_int_max(INT_MAX - 5, INT_MAX) != 5) return 32;
        if (sum_near_int_max(INT_MAX - 1, INT_MAX) != 1) return 33;
        if (sum_near_int_max(INT_MAX, INT_MAX) != 0) return 34;
        if (sum_near_int_max(-6, 4) != 10) return 35;

        printf("ok\\n");
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_with_bundle(
        [SourceInput('bits_unr.c', src)],
        bundle=bundle,
        optimize=OptimizeConfig(level=3, unroll=True),
    )
    proc = _run_linked_exe(tmp_path, 'bits_unr', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == 'ok\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_ir_lto_and_hidden_visibility_shared_lib(tmp_path) -> None:
    """
    End-to-end IR-level LTO verification:
    1. Multi-TU LTO executable with colliding statics, common/weak/strong globals, and cross-TU inlining.
    2. Multi-TU LTO partitioned shared library with `-fvisibility=hidden`, explicit `visibility("default")`,
       and hidden `__thread` variables verifying `.dynsym` export filtering and `ctypes.CDLL` execution.
    """

    import ctypes  # noqa: PLC0415

    from ..link.elfread import read_elf_shared_library  # noqa: PLC0415

    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    opt_lto = OptimizeConfig(level=3, unroll=True, lto=True)

    # 1. Multi-TU LTO executable
    tu1 = SourceInput('tu1.c', """
    int common_val;
    __attribute__((weak)) int weak_fn(int x) { return x + 1000; }
    static int priv(int x) { return x * 3; }
    int cross_add(int a, int b) { return priv(a) + b + common_val; }
    """)
    tu2 = SourceInput('tu2.c', """
    #include <stdio.h>
    int common_val;
    extern int cross_add(int a, int b);
    int weak_fn(int x) { return x + 2; }
    static int priv(int x) { return x + 50; }
    int main(void) {
        common_val = 10;
        int r = cross_add(4, 5) + priv(1) + weak_fn(7);
        printf("%d\\n", r);
        return 0;
    }
    """)
    res_exec, linked_exec = drv.build_with_bundle([tu1, tu2], bundle=bundle, optimize=opt_lto)
    assert len(res_exec) == 1
    assert 'cross_add' not in {f.name for f in res_exec[0].ir_module.functions}
    proc = _run_linked_exe(tmp_path, 'lto_exec', linked_exec.data)
    assert proc.returncode == 0
    assert proc.stdout == '87\n'

    # 2. Multi-TU LTO partitioned shared lib with default_visibility=HIDDEN + hidden TLS
    d1 = SourceInput('d1.c', """
    __thread int hidden_tls = 13;
    int hidden_global = 5;
    int hidden_calc(int n) {
        int s = hidden_tls + hidden_global;
        for (int i = 0; i < n; i++) s += i;
        return s;
    }
    """)
    d2 = SourceInput('d2.c', """
    extern __thread int hidden_tls;
    extern int hidden_global;
    extern int hidden_calc(int n);
    __attribute__((visibility("default")))
    int exported_api(int n) {
        hidden_tls += 1;
        return hidden_calc(n) + hidden_global;
    }
    """)
    ccfg = CompileConfig(
        target=bundle.target,
        preprocess=bundle.preprocess,
        optimize=opt_lto,
        default_visibility=SymbolVisibility.HIDDEN,
        pic=True,
    )
    assert bundle.link is not None
    lcfg = dc.replace(
        bundle.link,
        output_kind=OutputKind.SHARED_LIB,
        crt_mode=CrtMode.NONE,
        libraries=('c',),
        allow_undefined=True,
    )
    parts = drv.compile_units_lto(
        [d1, d2],
        compile_config=ccfg,
        link_config=lcfg,
        vfs=bundle.build_vfs(),
        num_partitions=2,
    )
    so_out = drv.link_units(
        [LinkInput(name=r.ir_module.name, asm_module=r.unit.asm_module) for r in parts],
        config=lcfg,
        vfs=bundle.build_vfs(),
    )
    sinfo = read_elf_shared_library('liblto.so', so_out.data)
    assert sinfo.exported_symbols == frozenset({'exported_api'})

    so_path = str(tmp_path / 'liblto.so')
    with open(so_path, 'wb') as f:
        f.write(so_out.data)
    lib = ctypes.CDLL(so_path)
    lib.exported_api.argtypes = [ctypes.c_int]
    lib.exported_api.restype = ctypes.c_int
    # 1st call: hidden_tls becomes 14, hidden_calc(6)=14+5+15=34, +5 => 39
    assert lib.exported_api(6) == 39
    # 2nd call: hidden_tls becomes 15, hidden_calc(6)=15+5+15=35, +5 => 40
    assert lib.exported_api(6) == 40


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
@pytest.mark.parametrize('opt_level', [0, 2])
def test_e2e_p0_correctness_regressions(tmp_path, opt_level):
    """Regression coverage for bswap16 masking, 64-bit signed div/rem folding, frame_address(0), and stack widening."""

    bundle = HostToolchainProber().probe()
    src = """
    #include <stdint.h>
    #include <stdio.h>

    #if (-9223372036854775807LL % 3LL) == -1LL && ((-9223372036854775807LL - 1LL) / 3LL) == -3074457345618258602LL
    int pp_ok = 1;
    #else
    int pp_ok = 0;
    #endif

    long long init_rem = (-9223372036854775807LL) % 3LL;
    long long init_div = (-9223372036854775807LL - 1LL) / 3LL;

    static unsigned short swap16(unsigned int x) {
        return __builtin_bswap16(x);
    }

    static long long fold_rem64(void) {
        return (-9223372036854775807LL) % 3LL;
    }

    static long long fold_div64(void) {
        return (-9223372036854775807LL - 1LL) / 3LL;
    }

    static int same_frame(void) {
        void *a = __builtin_frame_address(0);
        void *b = __builtin_frame_address(0);
        return a == b && a != (void *)0;
    }

    static int64_t widen_s(int32_t x) {
        int32_t tmp = x;
        return (int64_t)tmp;
    }

    static uint64_t widen_u(uint64_t x) {
        uint32_t tmp = (uint32_t)x;
        return (uint64_t)tmp;
    }

    int main(void) {
        volatile unsigned int v1 = 0x10000u;
        volatile unsigned int v2 = 0x1234u;
        volatile int32_t s = -1;
        volatile uint64_t u = 0x300000007ULL;
        printf(
            "%u %x %lld %lld %lld %lld %d %d %lld %llu\\n",
            (unsigned)swap16(v1),
            (unsigned)swap16(v2),
            fold_rem64(),
            fold_div64(),
            init_rem,
            init_div,
            pp_ok,
            same_frame(),
            (long long)widen_s(s),
            (unsigned long long)widen_u(u)
        );
        return 0;
    }
    """
    _, linked = CompilerDriver().build_with_bundle(
        [SourceInput('p0_reg.c', src)],
        bundle=bundle,
        optimize=OptimizeConfig(level=opt_level),
    )
    proc = _run_linked_exe(tmp_path, f'p0_reg_O{opt_level}', linked.data)
    assert proc.returncode == 0
    assert proc.stdout == '0 3412 -1 -3074457345618258602 -1 -3074457345618258602 1 1 -1 7\n'


def test_volatile_atomic_and_lse_codegen_across_targets():
    """Verify dead volatile/atomic loads, ARM64 relaxed volatile `_Atomic`, and ARM64 LSE acquire destinations."""

    src = """
    void plain(volatile int *p) { (void)*p; }
    void drop_acquire(_Atomic int *p) { (void)__atomic_load_n(p, __ATOMIC_ACQUIRE); }
    int twice(volatile _Atomic int *p) {
        int a = __atomic_load_n(p, __ATOMIC_RELAXED);
        int b = __atomic_load_n(p, __ATOMIC_RELAXED);
        return b - a;
    }
    int sync_fetch(int *p, int *q) {
        __atomic_fetch_add(p, 1, __ATOMIC_ACQ_REL);
        return *q;
    }
    int sync_xchg(int *p, int *q) {
        __atomic_exchange_n(p, 1, __ATOMIC_ACQ_REL);
        return *q;
    }
    """
    drv = CompilerDriver()

    for targ, is_arm64 in (
        (target_linux_amd64(), False),
        (target_linux_arm64(), True),
        (target_darwin_arm64(), True),
    ):
        res = drv.compile_unit(
            SourceInput('effects.c', src),
            config=CompileConfig(
                target=targ,
                optimize=OptimizeConfig(level=2),
                emit_asm_text=True,
            ),
        )
        asm = res.unit.asm_text
        assert asm is not None

        def _body(fn_name: str, _asm: str = asm, _is_apple: bool = targ.os.value == 'darwin') -> str:
            sym = f'_{fn_name}:\n' if _is_apple else f'{fn_name}:\n'
            return _asm.split(sym, 1)[1].split('/* end function', 1)[0]

        if is_arm64:
            assert 'ldar' in _body('plain')
            assert 'ldar' in _body('drop_acquire')
            assert _body('twice').count('ldar') == 2

        else:
            assert '(%rdi)' in _body('plain')
            assert '(%rdi)' in _body('drop_acquire')
            assert _body('twice').count('(%rdi)') == 2

        if targ.os.value == 'darwin':
            for fn_name, op in (('sync_fetch', 'ldaddal'), ('sync_xchg', 'swpal')):
                b = _body(fn_name)
                assert op in b
                assert 'wzr' not in b and 'xzr' not in b


def test_unsupported_scalar_types_and_frame_address_diagnostics():
    """Verify fail-closed diagnostics for `__int128`, non-8B `long double`, and `__builtin_frame_address(>0)`."""

    drv = CompilerDriver()

    # Non-zero __builtin_frame_address level must fail closed.
    with pytest.raises(LowerError, match='level 0'):
        drv.compile_to_ir(
            SourceInput('fa.c', 'void *f(void) { return __builtin_frame_address(1); }'),
            config=CompileConfig(target=target_linux_amd64()),
        )

    # __int128 / __uint128_t values, initializers, and by-value aggregates fail closed at lowering.
    for snippet in (
        '__int128 f(__int128 x) { return x; }',
        'unsigned __int128 f(unsigned __int128 x) { return x; }',
        '__int128_t f(__int128_t x) { return x; }',
        '__uint128_t f(__uint128_t x) { return x; }',
        '__int128 g = 1;',
        'struct S { __uint128_t w; }; struct S f(struct S s) { return s; }',
    ):
        with pytest.raises(LowerError, match='128-bit'):
            drv.compile_to_ir(
                SourceInput('i128.c', snippet),
                config=CompileConfig(target=target_linux_amd64()),
            )

    # Unused __uint128_t typedefs and pointer fields (e.g. CPython pycore_uop.h) keep true 16-byte ABI layout.
    drv.compile_to_ir(
        SourceInput('i128_layout.c', """
        typedef __uint128_t w128_t;
        typedef struct { w128_t bits[2]; } Bloom;
        _Static_assert(sizeof(__int128) == 16, "sizeof");
        _Static_assert(_Alignof(__int128) == 16, "alignof");
        _Static_assert(sizeof(Bloom) == 32, "bloom size");
        int ok(Bloom *p) { return p != 0; }
        """),
        config=CompileConfig(target=target_linux_amd64()),
    )

    # long double fails closed on targets where sizeof(long double) != 8, but works on darwin-arm64 (8B IEEE double).
    for targ in (target_linux_amd64(), target_linux_arm64(), target_darwin_amd64()):
        for snippet in (
            'long double f(long double x) { return x + 1.0L; }',
            'long double g = 1.5L;',
            (
                'extern long double strtold(const char *, char **); '
                'double f(const char *s) { return (double)strtold(s, 0); }'
            ),
            'struct S { long double x; }; struct S f(struct S s) { return s; }',
        ):
            with pytest.raises(LowerError, match='long double'):
                drv.compile_to_ir(
                    SourceInput('ld.c', snippet),
                    config=CompileConfig(target=targ),
                )

        # sizeof(long double), unused prototypes, and dead branches of constant ternaries (glibc <math.h> isinf/isnan)
        # must remain allowed without lowering the untaken long double branch.
        drv.compile_to_ir(
            SourceInput('ld_hdr.c', """
            extern long double strtold(const char *, char **);
            extern int __isinff(float);
            extern int __isinf(double);
            extern int __isinfl(long double);
            typedef struct { long long a; long double b; } max_align_t;
            int sz(double x) {
                int c = sizeof(x) == sizeof(float) ? __isinff((float)x)
                      : sizeof(x) == sizeof(double) ? __isinf(x)
                      : __isinfl(x);
                return c + (int)sizeof(long double) + (int)sizeof(max_align_t);
            }
            """),
            config=CompileConfig(target=targ),
        )

    drv.compile_to_ir(
        SourceInput('ld_mac.c', 'long double g = 1.5L; long double f(long double x) { return x + g; }'),
        config=CompileConfig(target=target_darwin_arm64()),
    )


def test_frontend_malformed_inputs_fail_closed() -> None:
    """
    Malformed recursive structs, negative/oversized arrays, under-arity builtins, and bad `#if` tokens fail closed.
    """

    drv = CompilerDriver()
    cfg = CompileConfig(target=target_linux_amd64())

    for snippet, exc_cls, match in (
        ('struct S { struct S s; }; int f(struct S x) { return 0; }', TypeCheckError, 'recursive record'),
        ('int a[-5];', TypeCheckError, 'non-negative'),
        ('int a[1ULL << 62];', TypeCheckError, 'maximum object size'),
        ('struct S { int x : -1; };', TypeCheckError, 'non-negative'),
        ('int f(void) { return __builtin_expect(); }', TypeCheckError, 'argument'),
        ('int f(void) { return __builtin_clz(); }', TypeCheckError, 'argument'),
        ('int f(void) { return __builtin_choose_expr(1, 2); }', TypeCheckError, 'argument'),
        ('int f(void) { return __atomic_load_n(); }', TypeCheckError, 'argument'),
        ('#define M(x) x ## y\n#if M(1)\nint x;\n#endif\n', PreprocessError, 'invalid integer'),
    ):
        with pytest.raises(exc_cls, match=match):
            drv.compile_unit(SourceInput('bad.c', snippet), config=cfg)


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_slice3_ptr_diff_mem_builtins_bitops_and_loop_rotation(tmp_path) -> None:
    """End-to-end runtime verification of all Slice 3 C lowering & QBE optimizations."""

    src = r"""
    #include <stdio.h>
    #include <stdint.h>
    #include <string.h>
    #include <stdlib.h>

    struct S3 { char a, b, c; };
    struct S12 { int a, b, c; };
    struct S24 { long a, b, c; };
    struct S40 { long v[5]; };
    struct Big256 { long v[32]; };

    __attribute__((noinline)) long pdiff3(const struct S3 *a, const struct S3 *b) { return a - b; }
    __attribute__((noinline)) long pdiff12(const struct S12 *a, const struct S12 *b) { return a - b; }
    __attribute__((noinline)) long pdiff24(const struct S24 *a, const struct S24 *b) { return a - b; }
    __attribute__((noinline)) long pdiff40(const struct S40 *a, const struct S40 *b) { return a - b; }

    __attribute__((noinline)) uint32_t rotl32(uint32_t x, unsigned int s) {
        return (x << s) | (x >> (32 - s));
    }
    __attribute__((noinline)) uint64_t rotr64(uint64_t x, unsigned int s) {
        return (x >> s) | (x << (64 - s));
    }
    __attribute__((noinline)) uint32_t rotl32_7(uint32_t x) {
        return (x << 7) | (x >> 25);
    }

    __attribute__((noinline)) void copy_big(struct Big256 *d, const struct Big256 *s) {
        *d = *s;
    }

    __attribute__((noinline)) int zero_large_stack(int idx) {
        unsigned char buf[512] = {0};
        buf[idx] = 7;
        int sum = 0;
        for (int i = 0; i < 512; i++) sum += buf[i];
        return sum;
    }

    __attribute__((noinline)) int test_memmove_overlap(void) {
        unsigned char buf[64];
        for (int i = 0; i < 64; i++) buf[i] = (unsigned char)i;
        /* Forward overlap: dst > src, 23 bytes */
        memmove(buf + 5, buf, 23);
        for (int i = 0; i < 23; i++) {
            if (buf[5 + i] != (unsigned char)i) return 1;
        }
        /* Backward overlap: dst < src, 31 bytes */
        for (int i = 0; i < 64; i++) buf[i] = (unsigned char)(100 + i);
        memmove(buf, buf + 7, 31);
        for (int i = 0; i < 31; i++) {
            if (buf[i] != (unsigned char)(107 + i)) return 2;
        }
        /* Zero-length */
        memmove(buf, buf + 1, 0);
        return 0;
    }

    __attribute__((noinline)) int test_memset_and_memcmp(int rt_byte) {
        unsigned char a[64], b[64];
        memset(a, 0x5A, 37);
        memset(b, rt_byte, 37);
        if (memcmp(a, b, 16) != 0) return 1;
        if (!(memcmp(a, b, 15) == 0)) return 2;
        if (!memcmp(a, b, 7) == 0) return 3;
        b[14] ^= 1;
        if (memcmp(a, b, 15) == 0) return 4;
        if (memcmp(a, b, 14) != 0) return 5;
        if (memcmp(a, b, 0) != 0) return 6;
        /* Constant zero memset */
        memset(a, 0, 29);
        for (int i = 0; i < 29; i++) if (a[i] != 0) return 7;
        /* Small memcpy */
        unsigned char c[64];
        memcpy(c, b, 37);
        if (c[14] != (unsigned char)(0x5A ^ 1)) return 8;
        if (c[36] != 0x5A) return 9;
        /* Compile-time strlen */
        if (strlen("abcdef") != 6) return 10;
        if (strlen("") != 0) return 11;
        if (strlen("ab\0cd") != 2) return 12;
        return 0;
    }

    __attribute__((noinline)) int rotated_loops(const int *arr, int n) {
        int s = 0;
        for (int i = 0; i < n; i++) {
            if (arr[i] < 0) continue;
            if (arr[i] == 99) break;
            s += arr[i];
        }
        int k = 0;
        const char *p = "hello!";
        while (*p++) k++;
        return s * 10 + k;
    }

    static int big_once(int x) {
        int r = x;
        r = (r * 3 + 1) ^ (r >> 1);
        r = (r * 5 + 2) ^ (r >> 2);
        r = (r * 7 + 3) ^ (r >> 3);
        r = (r * 11 + 4) ^ (r >> 4);
        r = (r * 13 + 5) ^ (r >> 5);
        r = (r * 17 + 6) ^ (r >> 6);
        return r;
    }

    __attribute__((noinline)) int test_expect_and_noreturn(int x) {
        if (__builtin_expect(x < 0, 0)) {
            abort();
        }
        int v = (x == -99) ? (abort(), 0) : (x + 5);
        return v;
    }

    int main(void) {
        struct S3 a3[20];
        struct S12 a12[20];
        struct S24 a24[20];
        struct S40 a40[20];
        if (pdiff3(&a3[17], &a3[4]) != 13 || pdiff3(&a3[4], &a3[17]) != -13) return 1;
        if (pdiff12(&a12[15], &a12[2]) != 13 || pdiff12(&a12[2], &a12[15]) != -13) return 2;
        if (pdiff24(&a24[19], &a24[0]) != 19 || pdiff24(&a24[0], &a24[19]) != -19) return 3;
        if (pdiff40(&a40[11], &a40[11]) != 0 || pdiff40(&a40[3], &a40[10]) != -7) return 4;

        if (__builtin_bswap16(0x1234) != 0x3412) return 5;
        if (__builtin_bswap32(0x12345678u) != 0x78563412u) return 6;
        if (__builtin_bswap64(0x0102030405060708ULL) != 0x0807060504030201ULL) return 7;
        if (__builtin_popcount(0xF0F055AAu) != 16) return 8;
        if (__builtin_popcountll(0xFFFFFFFF00000001ULL) != 33) return 9;
        if (rotl32(0x12345678u, 8) != 0x34567812u) return 10;
        if (rotl32_7(0x80000001u) != 0x000000C0u) return 11;
        if (rotr64(0x0123456789ABCDEFULL, 16) != 0xCDEF0123456789ABULL) return 12;

        struct Big256 b1, b2;
        for (int i = 0; i < 32; i++) b1.v[i] = i * 100 + 7;
        copy_big(&b2, &b1);
        for (int i = 0; i < 32; i++) if (b2.v[i] != i * 100 + 7) return 13;

        if (zero_large_stack(123) != 7) return 14;
        if (test_memmove_overlap() != 0) return 15;
        if (test_memset_and_memcmp(0x5A) != 0) return 16;

        int arr[] = {1, -2, 3, 4, 99, 50};
        if (rotated_loops(arr, 6) != 86) return 17;
        if (rotated_loops(arr, 0) != 6) return 18;
        if (test_expect_and_noreturn(10) != 15) return 19;
        if (big_once(42) == 0) return 20;

        printf("slice3_ok\n");
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_with_bundle(
        [SourceInput('slice3_e2e.c', src)],
        bundle=bundle,
        optimize=OptimizeConfig(level=2, unroll=True, rotate_loops=True),
    )
    proc = _run_linked_exe(tmp_path, 'slice3_e2e', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == 'slice3_ok\n'

    # Also test freestanding execution of large ZeroMem + large Blit copy loop + -mpopcnt on host!
    from ....targets import host_cpu_caps  # noqa: PLC0415

    ccfg_pop = CompileConfig(
        target=bundle.target,
        preprocess=bundle.preprocess,
        optimize=OptimizeConfig(level=2, unroll=False, rotate_loops=True),
        target_cpu_caps=host_cpu_caps('amd64'),
        pic=True,
    )
    assert bundle.link is not None
    _, linked_pop = drv.build_executable(
        [SourceInput('slice3_pop.c', src)],
        compile_config=ccfg_pop,
        link_config=bundle.link,
        vfs=bundle.build_vfs(),
    )
    proc_pop = _run_linked_exe(tmp_path, 'slice3_pop', linked_pop.data)
    assert proc_pop.returncode == 0, f'rc={proc_pop.returncode} stderr={proc_pop.stderr!r}'
    assert proc_pop.stdout == 'slice3_ok\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_slice4a_computed_goto_vm_and_known_bits(tmp_path) -> None:
    """End-to-end execution of computed-goto tail-duplicated VM, unreachable-default switch, and GVN facts."""

    src = r"""
    #include <stdio.h>
    #include <stdint.h>

    __attribute__((noinline)) int switch_exhaustive(int x) {
        switch (x) {
            case 0: return 10;
            case 1: return 20;
            case 2: return 30;
            case 3: return 40;
            case 4: return 50;
            case 5: return 60;
            default: __builtin_unreachable();
        }
    }

    __attribute__((noinline)) int run_vm(const unsigned char *code) {
        static const void * const tbl[5] = { &&op_inc, &&op_add5, &&op_dbl, &&op_dec, &&op_halt };
        int acc = 0;
        const unsigned char *pc = code;
        goto *tbl[*pc++];
    op_inc:
        acc += 1;
        goto *tbl[*pc++];
    op_add5:
        acc += 5;
        goto *tbl[*pc++];
    op_dbl:
        acc *= 2;
        goto *tbl[*pc++];
    op_dec:
        acc -= 1;
        goto *tbl[*pc++];
    op_halt:
        return acc;
    }

    __attribute__((noinline)) int tag_and_range(uint64_t x, uint32_t idx) {
        int out = 0;
        if ((x & 7) == 0) {
            if ((x & 3) == 0) out += 10;
            if ((x & 7) == 5) out += 1000;
        }
        if (idx < 10u) {
            if (idx < 20u) out += 1;
            if (idx == 5u) out += (int)(idx + 3u);
        }
        return out;
    }

    int main(void) {
        for (int i = 0; i < 6; i++) {
            if (switch_exhaustive(i) != (i + 1) * 10) return 1;
        }
        /* (((0 + 1 + 5) * 2) - 1) * 2 + 5 = 27 */
        unsigned char prog[] = { 0, 1, 2, 3, 2, 1, 4 };
        if (run_vm(prog) != 27) return 2;
        if (tag_and_range(24, 5) != 19) return 3;
        if (tag_and_range(24, 7) != 11) return 4;
        if (tag_and_range(25, 12) != 0) return 5;
        printf("slice4a_ok\n");
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_with_bundle(
        [SourceInput('slice4a_e2e.c', src)],
        bundle=bundle,
        optimize=OptimizeConfig(level=2),
    )
    proc = _run_linked_exe(tmp_path, 'slice4a_e2e', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == 'slice4a_ok\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_float_limit_macros_and_fp_builtins(tmp_path) -> None:
    """Verify predefined float/int limit macros and `__builtin_{fabs,copysign,isnan,isinf,isfinite,object_size}`."""

    src = """
    #include <stdio.h>

    #if !defined(__LITTLE_ENDIAN__)
    #error missing __LITTLE_ENDIAN__
    #endif
    #if __INT_MAX__ != 2147483647 || __SCHAR_MAX__ != 127 || __SHRT_MAX__ != 32767
    #error bad int limit predefines
    #endif
    #if __FLT_RADIX__ != 2 || __FLT_MANT_DIG__ != 24 || __DBL_MANT_DIG__ != 53
    #error bad float radix/mant predefines
    #endif

    int main(void) {
        float fn = -3.5f;
        double dn = -7.25;
        if (__builtin_fabsf(fn) != 3.5f) return 1;
        if (__builtin_fabs(dn) != 7.25) return 2;
        if (__builtin_fabsl(-9.5) != 9.5) return 3;
        if (__builtin_signbitf(__builtin_fabsf(-0.0f)) != 0) return 4;
        if (__builtin_signbit(__builtin_fabs(-0.0)) != 0) return 5;

        if (__builtin_copysignf(2.5f, -1.0f) != -2.5f) return 6;
        if (__builtin_copysign(4.5, -1.0) != -4.5) return 7;
        if (__builtin_signbit(__builtin_copysign(0.0, -1.0)) == 0) return 8;

        double inf = __builtin_inf();
        double nan = __builtin_nan("");
        float finf = __builtin_inff();
        float fnan = __builtin_nanf("");
        if (!__builtin_isnan(nan) || !__builtin_isnan(fnan) || __builtin_isnan(1.0)) return 9;
        if (!__builtin_isinf(inf) || !__builtin_isinf(-inf) || !__builtin_isinf(finf)) return 10;
        if (__builtin_isinf(nan) || __builtin_isinf(1.0)) return 11;
        if (!__builtin_isfinite(1.0) || !__builtin_isfinite(-0.0f)) return 12;
        if (__builtin_isfinite(inf) || __builtin_isfinite(nan)) return 13;
        if (__builtin_isfinite(finf) || __builtin_isfinite(fnan)) return 21;

        if (!(__FLT_MIN__ > 0.0f && __FLT_MIN__ < 1e-37f && __FLT_MAX__ > 1e38f)) return 14;
        if (!(__DBL_MIN__ > 0.0 && __DBL_MIN__ < 1e-307 && __DBL_MAX__ > 1e308)) return 15;
        if (!(__FLT_DENORM_MIN__ > 0.0f && __FLT_DENORM_MIN__ < __FLT_MIN__)) return 16;
        if (!(__DBL_DENORM_MIN__ > 0.0 && __DBL_DENORM_MIN__ < __DBL_MIN__)) return 17;
        if (!((double)__LDBL_MIN__ > 0.0 && (double)__LDBL_MAX__ > 1e308)) return 20;

        char buf[16];
        if (__builtin_object_size(buf, 0) != (unsigned long)-1) return 18;
        if (__builtin_object_size(buf, 2) != 0UL) return 19;

        printf("fp_builtins_ok\\n");
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_with_bundle(
        [SourceInput('fp_builtins.c', src)],
        bundle=bundle,
        optimize=OptimizeConfig(level=2),
    )
    proc = _run_linked_exe(tmp_path, 'fp_builtins', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == 'fp_builtins_ok\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_c23_features_and_checked_arithmetic(tmp_path) -> None:
    """Verify C23 features (fixed enums, [[attrs]], #elifdef, __VA_OPT__, stdckdint, compound literals, __auto_type)."""

    src = r"""
    #include <limits.h>
    #include <stdbool.h>
    #include <stdckdint.h>
    #include <stddef.h>
    #include <stdint.h>
    #include <stdio.h>

    #define HAS_A 1
    #ifdef NO_SUCH_MACRO
    #error branch 1
    #elifdef NO_SUCH_2
    #error branch 2
    #elifndef HAS_A
    #error branch 3
    #elifdef HAS_A
    #define ELIFDEF_OK 1
    #else
    #error branch 4
    #endif

    #ifndef ELIFDEF_OK
    #error elifdef failed
    #endif

    #define VA_TAG(base, ...) base ## __VA_OPT__(_extra)
    #define VA_SUM(a, ...) ((a) __VA_OPT__(+ __VA_ARGS__))

    typedef enum : uint8_t {
        ST_EMPTY = 0,
        ST_FULL = 1,
    } SmallStatus;

    typedef enum : int8_t {
        ORD_LT = -1,
        ORD_EQ = 0,
        ORD_GT = 1,
    } SmallOrder;

    struct TagWrap { uint8_t v; };
    enum : typeof((struct TagWrap){}.v) {
        TAG_BITS = 63 - __builtin_clzll(64ULL),
    };

    static_assert(sizeof(SmallStatus) == 1, "uint8_t enum size");
    static_assert(alignof(SmallStatus) == 1, "uint8_t enum align");
    static_assert(sizeof(SmallOrder) == 1, "int8_t enum size");
    static_assert(ORD_LT < 0, "signed int8_t enumerator");
    static_assert(TAG_BITS == 6, "const builtin clzll");
    static_assert(__builtin_ctz(8u) == 3, "const builtin ctz");
    static_assert(__builtin_popcount(0x55u) == 4, "const builtin popcount");
    static_assert(__builtin_bswap16(0x1234) == 0x3412, "const builtin bswap16");

    [[maybe_unused]] static __auto_type const layout_probe = (struct {
        alignas(8) int data[3];
        alignas(8) uint8_t tags[4];
    }){};
    static_assert(offsetof(typeof(layout_probe), tags[2]) == 18, "offsetof indexed member");

    [[gnu::always_inline]] [[nodiscard]] static inline int add_one(int x) {
        return x + 1;
    }

    typedef struct {
        int a;
        int b;
    } Pair;

    static int sum_slice(const int *p, size_t n) {
        int s = 0;
        for (size_t i = 0; i < n; ++i) s += p[i];
        return s;
    }

    static int bump_static_clit(void) {
        int *p = &(static int[2]){10, 20}[0];
        *p += 1;
        return *p;
    }

    int main(void) {
        /* __VA_OPT__ */
        int VA_TAG(var) = 5;
        int VA_TAG(var, 1) = 7;
        if (var != 5 || var_extra != 7) return 1;
        if (VA_SUM(10) != 10 || VA_SUM(10, 20) != 30) return 2;

        /* Incomplete-array compound literals + sizeof */
        if (sizeof((int[]){1, 2, 3, 4}) != 4 * sizeof(int)) return 3;
        if (sum_slice((int[]){10, 20, 30}, 3) != 60) return 4;

        /* C23 static compound literal persistence */
        if (bump_static_clit() != 11 || bump_static_clit() != 12) return 5;

        /* Statement expression returning struct inside compound literal wrapper */
        Pair *pp = &(struct { Pair priv; }){(__extension__({
            Pair tmp = {.a = add_one(3), .b = 9};
            tmp;
        }))}.priv;
        if (pp->a != 4 || pp->b != 9) return 6;

        /* Local __auto_type and [[fallthrough]] */
        __auto_type local_ord = ORD_LT;
        int sw = 0;
        switch (local_ord) {
        case ORD_LT:
            sw += 1;
            [[fallthrough]];
        case ORD_EQ:
            sw += 2;
            break;
        default:
            sw = 99;
        }
        if (sw != 3) return 7;

        /* Checked arithmetic (<stdckdint.h>) across signed/unsigned/narrow/mixed edge cases */
        uint64_t u64 = 0;
        if (ckd_add(&u64, UINT64_MAX - 5ULL, 5ULL) || u64 != UINT64_MAX) return 10;
        if (!ckd_add(&u64, UINT64_MAX, 1ULL) || u64 != 0ULL) return 11;
        if (!ckd_sub(&u64, 0ULL, 1ULL) || u64 != UINT64_MAX) return 12;
        if (ckd_sub(&u64, 10ULL, 3ULL) || u64 != 7ULL) return 13;
        if (ckd_mul(&u64, 1000000ULL, 1000000ULL) || u64 != 1000000000000ULL) return 14;
        if (!ckd_mul(&u64, UINT64_MAX, 2ULL) || u64 != UINT64_MAX - 1ULL) return 15;

        int64_t i64 = 0;
        if (!ckd_add(&i64, INT64_MAX, 1LL)) return 16;
        if (!ckd_sub(&i64, INT64_MIN, 1LL)) return 17;
        if (!ckd_mul(&i64, INT64_MIN, -1LL)) return 18;
        if (ckd_mul(&i64, -7LL, -6LL) || i64 != 42LL) return 19;

        /* Mixed-sign & narrow destination checks */
        if (ckd_add(&u64, (int64_t)-1, (uint64_t)1) || u64 != 0ULL) return 20;
        if (!ckd_add(&u64, (int64_t)-1, (uint64_t)0)) return 21;
        if (ckd_mul(&u64, INT64_MIN, -1LL) || u64 != ((uint64_t)1 << 63)) return 22;
        int32_t i32 = 0;
        if (!ckd_add(&i32, INT32_MAX, 1)) return 23;
        if (ckd_add(&i32, INT32_MAX, 0) || i32 != INT32_MAX) return 24;
        uint8_t u8 = 0;
        if (!ckd_add(&u8, 200u, 100u) || u8 != 44u) return 25;
        if (ckd_add(&u8, 200u, 55u) || u8 != 255u) return 26;

        printf("c23_ok\n");
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_with_bundle(
        [SourceInput('c23_e2e.c', src)],
        bundle=bundle,
        optimize=OptimizeConfig(level=2),
    )
    proc = _run_linked_exe(tmp_path, 'c23_e2e', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == 'c23_ok\n'


@pytest.mark.parametrize('target_fn', [target_linux_amd64, target_linux_arm64])
def test_builtin_va_end_and_has_builtin(target_fn) -> None:
    """Freestanding `__builtin_va_end(ap)` and `__has_builtin(__builtin_va_end)` must lower without extern calls."""

    src = """
    #if !__has_builtin(__builtin_va_end)
    #error "__has_builtin(__builtin_va_end) must be true"
    #endif

    static int sum_va(int n, ...) {
        __builtin_va_list ap, ap2;
        __builtin_va_start(ap, n);
        __builtin_va_copy(ap2, ap);
        int acc = 0;
        for (int i = 0; i < n; i++) {
            acc += __builtin_va_arg(ap, int);
        }
        int first = __builtin_va_arg(ap2, int);
        __builtin_va_end(ap2);
        __builtin_va_end(ap);
        return acc + first;
    }

    int main(void) {
        return sum_va(3, 10, 20, 30);
    }
    """
    t = target_fn()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_executable(
        [SourceInput('va_end.c', src)],
        compile_config=CompileConfig(target=t, optimize=OptimizeConfig(level=2)),
        link_config=LinkConfig(target=t, libraries=(), crt_mode=CrtMode.BUILTIN_SYSCALL),
    )
    assert linked.data[:4] == b'\x7fELF'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_stack_over_alignment_alignas_32_and_64(tmp_path) -> None:
    """Stack `_Alignas(32)` / `_Alignas(64)` locals and VLAs must align past QBE's 16-byte `alloc16` ceiling."""

    src = r"""
    #include <stdint.h>
    #include <stdio.h>

    __attribute__((noinline)) static int check_overaligned(int n) {
        char pad = 1;
        _Alignas(32) int s32 = 10 + n;
        _Alignas(64) double s64[2] = { 1.5, 2.5 };
        _Alignas(128) uint64_t s128 = 99ULL;
        _Alignas(64) int vla64[n];
        if (((uintptr_t)&s32 & 31u) != 0) return 1;
        if (((uintptr_t)&s64[0] & 63u) != 0) return 2;
        if (((uintptr_t)&s128 & 127u) != 0) return 3;
        if (((uintptr_t)vla64 & 63u) != 0) return 4;
        for (int i = 0; i < n; i++) vla64[i] = i + s32;
        int sum = (int)pad + (int)(s64[0] + s64[1]) + (int)s128 + vla64[n - 1];
        return sum == (1 + 4 + 99 + (10 + n + n - 1)) ? 0 : 5;
    }

    int main(void) {
        for (int k = 1; k <= 7; k++) {
            int rc = check_overaligned(k);
            if (rc != 0) return rc;
        }
        printf("alignas_ok\n");
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    for lvl in (0, 2):
        _, linked = drv.build_with_bundle(
            [SourceInput('overalign.c', src)],
            bundle=bundle,
            optimize=OptimizeConfig(level=lvl),
        )
        proc = _run_linked_exe(tmp_path, f'overalign_O{lvl}', linked.data)
        assert proc.returncode == 0, f'O{lvl} rc={proc.returncode} stderr={proc.stderr!r}'
        assert proc.stdout == 'alignas_ok\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_e2e_constexpr_c11_unsigned_and_promotions(tmp_path) -> None:
    """C11 constant expressions must apply integer promotions, usual arithmetic conversions, and unsigned wrap."""

    src = r"""
    #include <stdint.h>
    #include <stdio.h>

    enum {
        E_UWRAP = (0U - 1U) > 0,
        E_URSH = (~0U) >> 1,
        E_UAC = (-1 < 1U),
        E_UADD = (0xFFFFFFFFU + 1U) == 0,
        E_USH = (1U << 31) >> 31,
        E_SZT = (sizeof(int) > -1),
        E_TERN = ((1 ? -1 : 1U) > 0),
        E_PROM_ADD = (((unsigned char)255 + (unsigned char)1) == 256),
        E_PROM_SUB = (((unsigned short)0 - (unsigned short)1) < 0),
        E_UDIV = (((unsigned int)-1) / 2U == 0x7FFFFFFFU),
        E_SDIV = ((-10) / 3 == -3),
        E_SREM = ((-10) % 3 == -1),
        E_UREM = ((-1U) % 10U == 5U),
        E_ULLSH = ((1ULL << 63) >> 63 == 1ULL),
        E_SRSH = (((int64_t)-1) >> 1 == -1),
        E_UNOT = ((~0ULL) > 0),
    };

    _Static_assert((0U - 1U) > 0, "unsigned wrap");
    _Static_assert((~0U) >> 1 == 0x7FFFFFFFU, "unsigned logical rshift");
    _Static_assert((-1 < 1U) == 0, "usual arithmetic conversion");
    _Static_assert((sizeof(int) > -1) == 0, "sizeof is size_t");
    _Static_assert((1 ? -1 : 1U) > 0, "ternary usual arithmetic conversion");

    int a1[(0U - 1U) > 0 ? 7 : 3];
    int a2[(-1 < 1U) ? 11 : 5];
    int a3[(sizeof(int) > -1) ? 13 : 9];

    int main(void) {
        printf(
            "%d %u %d %d %u %d %d %d %d %d %d %d %d %d %d %d %zu %zu %zu\n",
            E_UWRAP, (unsigned)E_URSH, E_UAC, E_UADD, (unsigned)E_USH,
            E_SZT, E_TERN, E_PROM_ADD, E_PROM_SUB, E_UDIV, E_SDIV, E_SREM,
            E_UREM, E_ULLSH, E_SRSH, E_UNOT,
            sizeof(a1) / sizeof(int), sizeof(a2) / sizeof(int), sizeof(a3) / sizeof(int)
        );
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_with_bundle([SourceInput('ce_uac.c', src)], bundle=bundle)
    proc = _run_linked_exe(tmp_path, 'ce_uac', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == '1 2147483647 0 1 1 0 1 1 1 1 1 1 1 1 1 1 7 5 9\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
@pytest.mark.parametrize('opt_level', [0, 1])
def test_e2e_c11_scoping_inits_bitfields_ternary_and_missing_returns(tmp_path, opt_level) -> None:
    """
    Regression coverage for C11 scoping/linkage, static initializers, tentative incomplete globals,
    designated anon-struct union continuation, missing return values, uninitialized SSA promotion,
    SysV AMD64 >=16B array alignment, bitfield integer promotions, and ternary pointer type merging.
    """

    src = r"""
    #include <stddef.h>
    #include <stdint.h>
    #include <stdnoreturn.h>

    // 1. Block-scope extern shadowing local/static-local, internal linkage preservation, prototype enum scope.
    int g_ext = 5;
    static int g_internal_fn(void);
    extern int g_internal_fn(void);
    int g_internal_fn(void) {
        static int n = 0;
        return ++n;
    }

    enum { PROTO_E = 1 };
    extern int proto_fn(enum { PROTO_E = 4 } p, int arr[][PROTO_E]);

    static int test_scoping(void) {
        int g_ext = 3;
        {
            extern int g_ext;
            if (g_ext != 5) return 1;
            g_ext = 4;
        }
        if (g_ext != 3) return 2;

        static int sl = 10;
        {
            extern int g_ext;
            if (g_ext != 4) return 3;
        }
        if (sl != 10) return 4;

        // Tag shadowing across nested blocks.
        struct stag;
        struct stag *sp = 0;
        {
            union stag;
            union stag *up = 0;
            if (sp || up) return 5;
        }

        // Prototype-scope enum must not overwrite file-scope PROTO_E.
        if (PROTO_E != 1) return 6;
        if (g_internal_fn() != 1 || g_internal_fn() != 2) return 7;
        return 0;
    }

    // 2. Static initializers: float-to-int, string addr & arithmetic, *func, constant address index/offset.
    static int si_from_flt = 4.9;
    static unsigned long sul_from_flt = 18446744073709549568.;
    static char sc_from_flt = 15.6;
    static char (*s_str_ptr)[] = &"Hello";
    static long long s_str_off = 43 + (long long)"What" - 1;
    static int helper_fn(void) { return 77; }
    static int (*s_fn_deref)(void) = *helper_fn;

    struct Pt { long long x, y; };
    typedef float Vec3[3];
    typedef struct { Vec3 loc; } PtVec;
    static long long s_non_zero_off = (long long)&((struct Pt *)0x8)->y;
    static void *s_idx_p = (void *)&((char *)50)[2];
    static void *s_idx_q = (void *)&((char *)50)[-2];
    static int s_vec_offs[] = {
        (unsigned long)&((PtVec *)0)->loc[0],
        (unsigned long)&((PtVec *)0)->loc[2],
        (unsigned long)&((Vec3 *)0)[1],
    };

    // 3. Tentative incomplete global completed later in the TU.
    struct LateComplete late_g;
    struct LateComplete { int v; };

    // 4. Designated anon-struct inside union and struct with positional continuation.
    union AnonU {
        int a;
        struct { int b; int c; };
        int d;
    };
    static union AnonU g_au = { .b = 1, 2 };

    struct AnonS {
        int x;
        struct { int b; int c; };
        int y;
    };
    static struct AnonS g_as = { .b = 10, 20, 30 };

    // 5. Falling off non-void scalar & large aggregate functions (caller discards return value).
    struct BigRet { long a, b, c, d; };
    __attribute__((noinline)) static int no_ret_int(int *p) {
        *p = 11;
    }
    __attribute__((noinline)) static struct BigRet no_ret_big(int *p) {
        *p = 22;
    }

    // 6. Uninitialized local SSA promotion (short-circuit self-init & bitfield RMW).
    struct Bf1 { signed b : 3; };
    __attribute__((noinline)) static int test_uninit_ssa(void) {
        int a = 0 && a;
        struct Bf1 e;
        int c = 5;
        int r = e.b = c;
        if (a != 0 || r != -3) return 1;
        return 0;
    }

    // 7. SysV AMD64 >= 16-byte array alignment (static and auto), struct member remains align 1.
    static char static_arr16[16] = "x";
    struct UnalignedArr { char pad; char inner[20]; };
    _Static_assert(_Alignof(struct UnalignedArr) == 1, "embedded array must not force 16B struct align");

    // 8. Bitfield integer promotion & ternary pointer type merging.
    struct BfPromo {
        unsigned int u1 : 1;
        unsigned int u23 : 23;
        unsigned int u31 : 31;
        unsigned int u32 : 32;
        signed int s1 : 1;
    };

    static int test_bitfield_and_ternary(void) {
        struct BfPromo bf = {0};
        if (!(bf.u23 > -1)) return 1;
        if (!_Generic(+bf.u1, int: 1, default: 0)) return 2;
        if (!_Generic(+bf.u31, int: 1, default: 0)) return 3;
        if (!_Generic(+bf.u32, unsigned int: 1, default: 0)) return 4;
        if (!_Generic(+bf.s1, int: 1, default: 0)) return 5;
        if (!_Generic(bf.u1 + bf.u31, int: 1, default: 0)) return 6;
        if (!_Generic(bf.u1 + bf.u32, unsigned int: 1, default: 0)) return 7;

        int x = 1;
        int *p = &x;
        const int *cp = &x;
        const volatile int *cvp = &x;
        void *v = &x;
        if (!_Generic(1 ? p : v, void *: 1, default: 0)) return 8;
        if (!_Generic(0 ? v : p, void *: 1, default: 0)) return 9;
        if (!_Generic(1 ? p : cp, const int *: 1, default: 0)) return 10;
        if (!_Generic(1 ? p : NULL, int *: 1, default: 0)) return 11;
        if (!_Generic(1 ? NULL : p, int *: 1, default: 0)) return 12;
        if (!_Generic(1 ? p : 0, int *: 1, default: 0)) return 13;
        if (!_Generic(1 ? cp : cvp, const volatile int *: 1, default: 0)) return 14;
        return 0;
    }

    int main(void) {
        int rc = test_scoping();
        if (rc != 0) return 10 + rc;

        if (si_from_flt != 4) return 21;
        if (sul_from_flt != 18446744073709549568UL) return 22;
        if (sc_from_flt != 15) return 23;
        if ((*s_str_ptr)[0] != 'H' || (*s_str_ptr)[5] != 0) return 24;
        if (((const char *)s_str_off - 42)[0] != 'W') return 25;
        if (s_fn_deref() != 77) return 26;
        if (s_non_zero_off != 16) return 27;
        if ((unsigned long)s_idx_p + (unsigned long)s_idx_q != 100) return 28;
        if (s_vec_offs[0] != 0 || s_vec_offs[1] != 8 || s_vec_offs[2] != 12) return 29;

        char (*lstr)[4] = &"abc";
        if ((*lstr)[2] != 'c' || *((char *)(lstr + 1) - 1) != 0) return 30;

        late_g.v = 99;
        if (late_g.v != 99) return 31;

        if (g_au.a != 1 || g_au.b != 1 || g_au.c != 2 || g_au.d != 1) return 32;
        union AnonU l_au = { .b = 3, 4 };
        if (l_au.a != 3 || l_au.b != 3 || l_au.c != 4) return 33;
        if (g_as.x != 0 || g_as.b != 10 || g_as.c != 20 || g_as.y != 30) return 34;
        struct AnonS l_as = { .b = 5, 6, 7 };
        if (l_as.x != 0 || l_as.b != 5 || l_as.c != 6 || l_as.y != 7) return 35;

        int out = 0;
        no_ret_int(&out);
        if (out != 11) return 36;
        no_ret_big(&out);
        if (out != 22) return 37;

        if (test_uninit_ssa() != 0) return 38;

        char auto_arr[22];
        int auto_iarr[5] = {0};
        if (((uintptr_t)static_arr16 & 15u) != 0) return 39;
        if (((uintptr_t)auto_arr & 15u) != 0) return 40;
        if (((uintptr_t)auto_iarr & 15u) != 0) return 41;

        rc = test_bitfield_and_ternary();
        if (rc != 0) return 50 + rc;

        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_with_bundle(
        [SourceInput('c11_ctests_reg.c', src)],
        bundle=bundle,
        optimize=OptimizeConfig(level=opt_level),
    )
    proc = _run_linked_exe(tmp_path, f'c11_ctests_reg_O{opt_level}', linked.data)
    assert proc.returncode == 0, f'O{opt_level} rc={proc.returncode} stderr={proc.stderr!r}'


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_e2e_aggregate_va_arg_cross_arch(tmp_path, arch) -> None:
    """Verify aggregate `va_arg` (small, 2-reg spill, HFA, mixed int+double, large >16B) on amd64 and arm64."""

    qemu = shutil.which('qemu-aarch64')
    if arch == 'amd64' and not _IS_LINUX_AMD64:
        pytest.skip('native amd64 execution requires Linux amd64')
    if arch == 'arm64' and not (_IS_LINUX_AMD64 and qemu is not None):
        pytest.skip('arm64 execution requires Linux amd64 host with qemu-aarch64')

    src = r"""
    #include <stdarg.h>
    #include <stdint.h>

    struct Small3 { char a, b, c; };
    struct TwoReg { char tag; int x, y; };
    struct HfaD2 { double x, y; };
    struct HfaF3 { float a, b, c; };
    struct Mixed { long k; double d; };
    struct Big48 { char u; long a, b, c, d; short v; };

    __attribute__((noinline)) static int va_small(int n, ...) {
        va_list ap;
        va_start(ap, n);
        struct Small3 s = va_arg(ap, struct Small3);
        va_end(ap);
        return n + s.a + s.b + s.c;
    }

    __attribute__((noinline)) static int va_hfa_and_mixed(int n, ...) {
        va_list ap;
        va_start(ap, n);
        struct HfaD2 d2 = va_arg(ap, struct HfaD2);
        struct HfaF3 f3 = va_arg(ap, struct HfaF3);
        struct Mixed mx = va_arg(ap, struct Mixed);
        va_end(ap);
        return n + (int)(d2.x + d2.y) + (int)(f3.a + f3.b + f3.c) + (int)(mx.k + mx.d);
    }

    __attribute__((noinline)) static struct Big48 va_big_and_spill(int n, struct Big48 obj, ...) {
        va_list ap;
        va_start(ap, obj);
        int acc = 0;
        for (int i = 0; i < n; i++) {
            if (i == 2) {
                struct Big48 b = va_arg(ap, struct Big48);
                obj.c = b.u + b.a + b.b + b.c + b.d + b.v;
            } else if (i == 3 || i == 4) {
                struct TwoReg p = va_arg(ap, struct TwoReg);
                acc += p.tag + p.x + p.y;
            } else {
                acc += va_arg(ap, int);
            }
        }
        va_end(ap);
        obj.d += acc;
        return obj;
    }

    int main(void) {
        struct Small3 s3 = { 1, 2, 3 };
        if (va_small(10, s3) != 16) return 1;

        struct HfaD2 d2 = { 1.0, 2.0 };
        struct HfaF3 f3 = { 3.0f, 4.0f, 5.0f };
        struct Mixed mx = { 6, 7.0 };
        if (va_hfa_and_mixed(100, d2, f3, mx) != 128) return 2;

        struct Big48 obj = { 1, 2, 3, 4, 5, 6 };
        struct Big48 arg = { 10, 20, 30, 40, 50, 60 };
        struct TwoReg p1 = { 1, 2, 3 };
        struct TwoReg p2 = { 4, 5, 6 };
        struct Big48 res = va_big_and_spill(7, obj, 10, 20, arg, p1, p2, 30, 40);
        if (res.c != 210) return 3;
        if (res.d != 5 + 10 + 20 + (1 + 2 + 3) + (4 + 5 + 6) + 30 + 40) return 4;
        return 0;
    }
    """
    target = target_linux_amd64() if arch == 'amd64' else target_linux_arm64()
    drv = CompilerDriver(verify_ir=True)
    _, linked = drv.build_executable(
        [SourceInput('va_agg.c', src)],
        compile_config=CompileConfig(target=target, optimize=OptimizeConfig(level=1)),
        link_config=LinkConfig(target=target, libraries=(), crt_mode=CrtMode.BUILTIN_SYSCALL),
    )
    exe = os.path.join(str(tmp_path), f'va_agg_{arch}')
    with open(exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    cmd = [exe] if arch == 'amd64' else [str(qemu), exe]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10)
    assert proc.returncode == 0, f'{arch} rc={proc.returncode} stderr={proc.stderr!r}'


def test_e2e_darwin_arm64_variadic_aggregate_stack_abi():
    """Apple ARM64 passes all variadic arguments (including composites and >16B indirect pointers) on the stack."""

    src = """
    #include <stdarg.h>

    struct Small { int a; int b; };
    struct Hfa { double x; double y; };
    struct Big { long a; long b; long c; };

    void sink(int n, ...);

    void caller(struct Small s, struct Hfa h, struct Big b) {
        sink(3, s, h, b);
    }

    int receiver(int n, ...) {
        va_list ap;
        va_start(ap, n);
        struct Small s = va_arg(ap, struct Small);
        struct Hfa h = va_arg(ap, struct Hfa);
        struct Big b = va_arg(ap, struct Big);
        va_end(ap);
        return n + s.a + s.b + (int)(h.x + h.y) + (int)(b.a + b.b + b.c);
    }
    """
    target = target_darwin_arm64()
    drv = CompilerDriver(verify_ir=True)
    res = drv.compile_unit(
        SourceInput('va_darwin.c', src),
        config=CompileConfig(target=target, optimize=OptimizeConfig(level=1), emit_asm_text=True),
    )
    asm_text = res.unit.asm_text or ''
    # Extract `_caller` body and verify that it reserves stack space for all 3 variadic aggregates
    # (8B Small + 16B Hfa + 8B Big* = 32B) and calls `_sink` with only fixed arg `w0 = 3` (no `x1`/`d0` args).
    caller_start = asm_text.index('_caller:')
    caller_end = asm_text.index('_receiver:', caller_start)
    caller_asm = asm_text[caller_start:caller_end]
    assert 'bl\t_sink' in caller_asm
    assert 'sub\tsp, sp, #32' in caller_asm
    # Ensure `_caller` never copies variadic aggregate args into x1/d0 right before calling `_sink`.
    call_idx = caller_asm.index('bl\t_sink')
    pre_call = caller_asm[:call_idx]
    assert '\tmov\tw0, #3' in pre_call or '\tmov\tx0, #3' in pre_call
    assert '\tldr\td0,' not in pre_call.splitlines()[-6:]
    assert '\tmov\tx1,' not in pre_call.splitlines()[-6:]
