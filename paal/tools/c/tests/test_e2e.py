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
from ..errors import TypeCheckError
from ..link import LinkInput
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
