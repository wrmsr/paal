"""
Tests for pure-Python ELF64 & Mach-O linking:
- Multi-threaded `_Thread_local` (`PT_TLS` + `.tdata`/`.tbss`) execution on Linux `amd64`
- `__attribute__((constructor))` / `__attribute__((destructor))` (`.init_array` / `.fini_array`)
- Static archive `.a` creation and selective fixpoint member extraction
- Pure-Python `ET_DYN` shared library (`.so`) dynamically loaded & called via `ctypes.CDLL`
- Pure-Python Darwin `arm64` & `amd64` Mach-O `MH_EXECUTE` / `MH_DYLIB` linking (`MachoReader` & `llvm-objdump`)
"""
import ctypes
import os
import platform
import shutil
import stat
import subprocess
import sys

import pytest

from paal.asm.objfmts.macho import consts as mc
from paal.asm.objfmts.macho.reading import MachoReader

from ..configs import CompileConfig
from ..configs import CrtMode
from ..configs import LinkConfig
from ..configs import OutputKind
from ..configs import PreprocessConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..link import LinkInput
from ..probe import HostToolchainProber
from ..targets import target_darwin_amd64
from ..targets import target_darwin_arm64


_IS_LINUX_AMD64 = getattr(sys, 'platform') == 'linux' and platform.machine() in ('x86_64', 'amd64')


def _run_exe(tmp_path, name, data):
    exe = os.path.join(str(tmp_path), name)
    with open(exe, 'wb') as f:
        f.write(data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
    return subprocess.run([exe], capture_output=True, text=True, check=False, timeout=10)


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_elf_tls_multithreaded(tmp_path):
    """Verify `_Thread_local` `.tdata` + `.tbss` + address-taking across 4 real pthreads."""

    src = """
    #include <stdio.h>
    #include <pthread.h>

    static _Thread_local int tls_init = 100;
    static _Thread_local long tls_zero = 0;

    static void *worker(void *arg) {
        int id = *(int *)arg;
        int *p = &tls_init;
        *p += id * 10;
        tls_zero = (long)(id + 1) * 1000L + (long)tls_init;
        return (void *)tls_zero;
    }

    int main(void) {
        tls_init += 7;
        pthread_t ts[4];
        int ids[4] = {1, 2, 3, 4};
        long results[4] = {0, 0, 0, 0};
        for (int i = 0; i < 4; i++) {
            pthread_create(&ts[i], NULL, worker, &ids[i]);
        }
        for (int i = 0; i < 4; i++) {
            void *rv = NULL;
            pthread_join(ts[i], &rv);
            results[i] = (long)rv;
        }
        printf("main=%d,%ld t=%ld,%ld,%ld,%ld\\n",
               tls_init, tls_zero, results[0], results[1], results[2], results[3]);
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    _, linked = CompilerDriver().build_with_bundle([SourceInput('tls_mt.c', src)], bundle=bundle)
    proc = _run_exe(tmp_path, 'tls_mt', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    # main: tls_init=107, tls_zero=0; thread i (id=i+1): (id+1)*1000 + (100 + id*10)
    assert proc.stdout == 'main=107,0 t=2110,3120,4130,5140\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_elf_constructors_and_destructors(tmp_path):
    """Verify `.init_array` and `.fini_array` run before and after `main()`."""

    src = """
    #include <stdio.h>

    static int g_state = 0;

    __attribute__((constructor))
    static void on_init(void) {
        g_state = 41;
        puts("ctor");
    }

    __attribute__((destructor))
    static void on_fini(void) {
        printf("dtor:%d\\n", g_state);
    }

    int main(void) {
        g_state += 1;
        printf("main:%d\\n", g_state);
        return 0;
    }
    """
    bundle = HostToolchainProber().probe()
    _, linked = CompilerDriver().build_with_bundle([SourceInput('ctors.c', src)], bundle=bundle)
    proc = _run_exe(tmp_path, 'ctors', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == 'ctor\nmain:42\ndtor:42\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_elf_constructor_destructor_priorities_and_prototypes(tmp_path):
    """Verify cross-object constructor/destructor priority sorting and forward/redecl prototype propagation."""

    src_a = """
    #include <stdio.h>

    // Forward-prototype-only constructor(200) and destructor(101).
    static void c_200(void) __attribute__((constructor(200)));
    static void d_101(void) __attribute__((destructor(101)));

    __attribute__((constructor(300)))
    static void c_300(void) { printf("c300 "); }

    static void c_200(void) { printf("c200 "); }

    // Post-definition redeclaration adding constructor with default priority.
    static void c_def(void) { printf("cdef "); }
    static void c_def(void) __attribute__((constructor));

    static void d_101(void) { printf("d101\\n"); }

    __attribute__((destructor))
    static void d_def(void) { printf("ddef "); }

    int main(void) {
        printf("MAIN ");
        return 0;
    }
    """

    src_b = """
    #include <stdio.h>

    __attribute__((constructor(101)))
    static void c_101(void) { printf("c101 "); }

    __attribute__((__constructor__(100 + 50)))
    static void c_150(void) { printf("c150 "); }

    __attribute__((destructor(200)))
    static void d_200(void) { printf("d200 "); }

    __attribute__((__destructor__(300)))
    static void d_300(void) { printf("d300 "); }
    """

    drv = CompilerDriver()
    bundle = HostToolchainProber().probe()
    ccfg = CompileConfig(target=bundle.target, preprocess=bundle.preprocess)
    obj_a = drv.compile_unit(SourceInput('a.c', src_a), config=ccfg)
    obj_b = drv.compile_unit(SourceInput('b.c', src_b), config=ccfg)

    # Confirm ElfWriter emitted real `.init_array.<NNNNN>` / `.fini_array.<NNNNN>` sections.
    assert b'.init_array.00200\x00' in obj_a.object_bytes
    assert b'.init_array.00300\x00' in obj_a.object_bytes
    assert b'.fini_array.00101\x00' in obj_a.object_bytes
    assert b'.init_array.00101\x00' in obj_b.object_bytes
    assert b'.init_array.00150\x00' in obj_b.object_bytes

    # Link via serialized ELF `.o` bytes to exercise ElfWriter -> read_elf_relocatable -> ElfLinker end-to-end.
    linked = drv.link_units(
        [
            LinkInput('a.o', raw_bytes=obj_a.object_bytes),
            LinkInput('b.o', raw_bytes=obj_b.object_bytes),
        ],
        config=bundle.effective_link,
    )
    proc = _run_exe(tmp_path, 'ctor_prio', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == 'c101 c150 c200 c300 cdef MAIN ddef d300 d200 d101\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_elf_selective_static_archive_linking(tmp_path):
    """Build a `.a` archive with 3 members (A -> B, plus unused C with unresolved ref) and selectively link it."""

    drv = CompilerDriver()
    bundle = HostToolchainProber().probe()
    ccfg = CompileConfig(target=bundle.target, preprocess=bundle.preprocess)

    obj_a = drv.compile_unit(SourceInput('a.c', 'extern int lib_b(int); int lib_a(int x) { return lib_b(x) + 1; }'),
                             config=ccfg)
    obj_b = drv.compile_unit(SourceInput('b.c', 'int lib_b(int x) { return x * 6; }'), config=ccfg)
    obj_c = drv.compile_unit(
        SourceInput('c.c', 'extern void never_defined_sym(void); void lib_unused(void) { never_defined_sym(); }'),
        config=ccfg,
    )

    ar_out = drv.link_units(
        [
            LinkInput('a.o', asm_module=obj_a.unit.asm_module),
            LinkInput('b.o', asm_module=obj_b.unit.asm_module),
            LinkInput('c.o', asm_module=obj_c.unit.asm_module),
        ],
        config=LinkConfig(target=bundle.target, output_kind=OutputKind.STATIC_ARCHIVE),
    )
    ar_path = os.path.join(str(tmp_path), 'libdemo.a')
    with open(ar_path, 'wb') as f:
        f.write(ar_out.data)

    main_src = """
    #include <stdio.h>
    extern int lib_a(int x);
    int main(void) {
        printf("res=%d\\n", lib_a(7));
        return 0;
    }
    """
    main_obj = drv.compile_unit(SourceInput('main.c', main_src), config=ccfg)
    base_link = bundle.effective_link
    linked = drv.link_units(
        [LinkInput('main.o', asm_module=main_obj.unit.asm_module)],
        config=LinkConfig(
            target=bundle.target,
            library_dirs=(str(tmp_path), *base_link.library_dirs),
            libraries=('demo', *base_link.libraries),
            dynamic_linker=base_link.dynamic_linker,
        ),
    )
    proc = _run_exe(tmp_path, 'use_ar', linked.data)
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout == 'res=43\n'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native execution test requires Linux amd64')
def test_elf_shared_library_dlopen_ctypes(tmp_path):
    """
    Compile & pure-Python link an ELF64 `ET_DYN` shared library (`.so`) with exported functions, constructors,
    global struct function pointers (`R_X86_64_RELATIVE`), and libc calls, then `dlopen` & call it via `ctypes.CDLL`!
    """

    src = """
    #include <string.h>

    typedef int (*op_fn)(int, int);

    struct OpTable {
        const char *name;
        op_fn fn;
    };

    static int g_init_tag = 0;

    __attribute__((constructor))
    static void init_lib(void) {
        g_init_tag = 1000;
    }

    static int do_add(int a, int b) { return a + b; }
    static int do_mul(int a, int b) { return a * b; }

    static struct OpTable g_ops[2] = {
        { "add", do_add },
        { "mul", do_mul },
    };

    int run_op(int idx, int a, int b) {
        if (idx < 0 || idx > 1) return -1;
        return g_ops[idx].fn(a, b) + g_init_tag;
    }

    int op_name_len(int idx) {
        if (idx < 0 || idx > 1) return -1;
        return (int)strlen(g_ops[idx].name);
    }
    """
    bundle = HostToolchainProber().probe()
    _, linked = CompilerDriver().build_shared_library(
        [SourceInput('libcalc.c', src)],
        bundle=bundle,
        soname='libcalc.so',
    )
    so_path = os.path.join(str(tmp_path), 'libcalc.so')
    with open(so_path, 'wb') as f:
        f.write(linked.data)

    lib = ctypes.CDLL(so_path)
    lib.run_op.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.run_op.restype = ctypes.c_int
    lib.op_name_len.argtypes = [ctypes.c_int]
    lib.op_name_len.restype = ctypes.c_int

    assert lib.run_op(0, 17, 25) == 1042
    assert lib.run_op(1, 6, 7) == 1042
    assert lib.op_name_len(0) == 3
    assert lib.op_name_len(1) == 3


@pytest.mark.parametrize('target_fn', [target_darwin_arm64, target_darwin_amd64])
def test_macho_executable_and_dylib_linking(target_fn, tmp_path):
    """Cross-compile and pure-Python link Darwin Mach-O `MH_EXECUTE` & `MH_DYLIB` and validate structure."""

    src = """
    extern int puts(const char *s);
    static const char *g_msg = "hello darwin";
    int helper(int x) { return x * 3 + 1; }
    int main(void) {
        puts(g_msg);
        return helper(13);
    }
    """
    drv = CompilerDriver()
    target = target_fn()

    # 1. MH_EXECUTE
    _, exe_out = drv.build_executable(
        [SourceInput('hello_mac.c', src)],
        compile_config=CompileConfig(target=target),
        link_config=LinkConfig(target=target, crt_mode=CrtMode.NONE, libraries=()),
    )
    m_exe = MachoReader().read(exe_out.data)
    assert m_exe.filetype == mc.MH_EXECUTE
    assert mc.LC_MAIN in m_exe.load_commands
    assert mc.LC_LOAD_DYLINKER in m_exe.load_commands
    assert mc.LC_LOAD_DYLIB in m_exe.load_commands
    assert mc.LC_DYLD_CHAINED_FIXUPS in m_exe.load_commands
    assert mc.LC_CODE_SIGNATURE in m_exe.load_commands

    # 2. MH_DYLIB
    _, dylib_out = drv.build_executable(
        [SourceInput('lib_mac.c', 'int exported_add(int a, int b) { return a + b; }')],
        compile_config=CompileConfig(target=target),
        link_config=LinkConfig(
            target=target,
            output_kind=OutputKind.SHARED_LIB,
            crt_mode=CrtMode.NONE,
            libraries=(),
            soname='@rpath/libmac.dylib',
        ),
    )
    m_lib = MachoReader().read(dylib_out.data)
    assert m_lib.filetype == mc.MH_DYLIB
    assert mc.LC_ID_DYLIB in m_lib.load_commands
    assert any(s.name == '_exported_add' and s.defined for s in m_lib.symbols)

    # Validate Mach-O binary headers & exports trie with llvm-objdump if installed!
    if shutil.which('llvm-objdump') is not None:
        p = os.path.join(str(tmp_path), f'{target.name}.macho')
        with open(p, 'wb') as f:
            f.write(exe_out.data)
        proc = subprocess.run(
            ['llvm-objdump', '--macho', '--private-headers', '--exports-trie', p],
            capture_output=True, text=True, check=False, timeout=10,
        )
        assert proc.returncode == 0, f'llvm-objdump failed: {proc.stderr}'
        assert 'LC_MAIN' in proc.stdout
        assert 'LC_DYLD_CHAINED_FIXUPS' in proc.stdout
        assert 'LC_CODE_SIGNATURE' in proc.stdout
        assert '_main' in proc.stdout


@pytest.mark.parametrize('target_fn', [target_darwin_arm64, target_darwin_amd64])
def test_macho_raw_objects_archives_tls_and_weak_symbols(target_fn, tmp_path):
    """
    Pure-Python Darwin Mach-O linking from serialized `.o` files & selective `.a` static archives with `_Thread_local`
    TLV sections (`__thread_vars`/`__thread_data`), weak symbol override, and `llvm-objdump --macho` validation.
    """

    used_c = """
    _Thread_local int tls_val = 42;
    __attribute__((weak))
    int pick_val(void) { return 1; }
    int from_ar(int x) { return x + tls_val + pick_val(); }
    """
    unused_c = """
    extern int never_defined_on_darwin(void);
    int dead_member(void) { return never_defined_on_darwin(); }
    """
    main_c = """
    extern int from_ar(int x);
    extern int puts(const char *s);
    static _Thread_local int s_tls = 7;
    int pick_val(void) { return 100; }
    int main(void) {
        puts("darwin-tlv-ar");
        return from_ar(s_tls);
    }
    """
    drv = CompilerDriver()
    target = target_fn()
    ccfg = CompileConfig(target=target)

    used_res = drv.compile_unit(SourceInput('used.c', used_c), config=ccfg)
    unused_res = drv.compile_unit(SourceInput('unused.c', unused_c), config=ccfg)
    main_res = drv.compile_unit(SourceInput('main.c', main_c), config=ccfg)

    # Pack serialized Mach-O `.o` bytes into a `.a` static archive.
    ar_out = drv.link_units(
        [
            LinkInput('used.o', raw_bytes=used_res.object_bytes),
            LinkInput('unused.o', raw_bytes=unused_res.object_bytes),
        ],
        config=LinkConfig(target=target, output_kind=OutputKind.STATIC_ARCHIVE, crt_mode=CrtMode.NONE, libraries=()),
    )
    ar_path = os.path.join(str(tmp_path), f'libdar_{target.name}.a')
    with open(ar_path, 'wb') as f:
        f.write(ar_out.data)

    # Link raw Mach-O `main.o` bytes against `-ldar_<target>` static archive!
    exe_out = drv.link_units(
        [LinkInput('main.o', raw_bytes=main_res.object_bytes)],
        config=LinkConfig(
            target=target,
            crt_mode=CrtMode.NONE,
            library_dirs=(str(tmp_path),),
            libraries=(f'dar_{target.name}',),
        ),
    )
    m_exe = MachoReader().read(exe_out.data)
    assert m_exe.filetype == mc.MH_EXECUTE
    sect_names = {s.sectname for s in m_exe.sections}
    assert '__thread_vars' in sect_names
    assert '__thread_data' in sect_names
    sym_names = {s.name for s in m_exe.symbols}
    assert '_from_ar' in sym_names
    assert '_pick_val' in sym_names
    assert '_dead_member' not in sym_names
    assert '_never_defined_on_darwin' not in sym_names

    if shutil.which('llvm-objdump') is not None:
        p = os.path.join(str(tmp_path), f'{target.name}_tlv_ar.macho')
        with open(p, 'wb') as f:
            f.write(exe_out.data)
        proc = subprocess.run(
            ['llvm-objdump', '--macho', '--private-headers', '--exports-trie', p],
            capture_output=True, text=True, check=False, timeout=10,
        )
        assert proc.returncode == 0, f'llvm-objdump failed: {proc.stderr}'
        assert '__thread_vars' in proc.stdout
        assert '__thread_data' in proc.stdout
        assert 'LC_CODE_SIGNATURE' in proc.stdout


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native ELF DWARF test requires Linux amd64')
def test_elf_dwarf_debug_line_end_to_end(tmp_path):
    """Compile C with `debug_info=True`, pure-Python link into ELF64, and verify with `llvm-dwarfdump` & `addr2line`."""

    src = (
        'int compute(int x) {\n'        # line 1
        '    int y = x * 3;\n'          # line 2
        '    y += 7;\n'                 # line 3
        '    return y;\n'               # line 4
        '}\n'                           # line 5
        'int main(void) {\n'            # line 6
        '    int r = compute(11);\n'    # line 7
        '    return r == 40 ? 0 : 1;\n'  # line 8
        '}\n'                           # line 9
    )
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()
    ccfg = CompileConfig(target=bundle.target, preprocess=bundle.preprocess, debug_info=True)
    _, linked = drv.build_executable(
        [SourceInput('sample_dbg.c', src)],
        compile_config=ccfg,
        link_config=bundle.effective_link,
        vfs=bundle.build_vfs(),
    )
    exe = os.path.join(str(tmp_path), 'sample_dbg')
    with open(exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)

    run_p = subprocess.run([exe], capture_output=True, text=True, timeout=10, check=False)
    assert run_p.returncode == 0

    if shutil.which('llvm-dwarfdump') is not None:
        dd = subprocess.run(
            ['llvm-dwarfdump', '--debug-line', exe],
            capture_output=True, text=True, timeout=10, check=False,
        )
        assert dd.returncode == 0, dd.stderr
        assert 'sample_dbg.c' in dd.stdout
        assert 'end_sequence' in dd.stdout
        # Verify linked virtual addresses of compute() (lines 2-4) and main() (lines 7-8) appear in `.debug_line`.
        comp_va = linked.defined_symbols['compute']
        main_va = linked.defined_symbols['main']
        seen_lines: dict[int, int] = {}
        for ln in dd.stdout.splitlines():
            parts = ln.split()
            if len(parts) >= 3 and parts[0].startswith('0x') and parts[1].isdigit():
                seen_lines[int(parts[1])] = int(parts[0], 16)
        assert comp_va <= seen_lines[2] < seen_lines[3] < seen_lines[4] < main_va
        assert main_va <= seen_lines[7] < seen_lines[8]


def test_macho_constructor_priority_ordering():
    """Verify cross-object `constructor(priority)` ordering in Mach-O `__DATA,__mod_init_func`."""

    target = target_darwin_arm64()
    drv = CompilerDriver()
    ccfg = CompileConfig(target=target, preprocess=PreprocessConfig(include_builtin_headers=True))

    obj_a = drv.compile_unit(
        SourceInput(
            'a.c',
            'void c_200(void) __attribute__((constructor(200)));\n'
            'void c_200(void) {}\n'
            '__attribute__((constructor)) void c_def(void) {}\n'
            'int main(void) { return 0; }\n',
        ),
        config=ccfg,
    )
    obj_b = drv.compile_unit(
        SourceInput(
            'b.c',
            '__attribute__((constructor(101))) void c_101(void) {}\n',
        ),
        config=ccfg,
    )
    linked = drv.link_units(
        [
            LinkInput('a.o', asm_module=obj_a.unit.asm_module),
            LinkInput('b.o', asm_module=obj_b.unit.asm_module),
        ],
        config=LinkConfig(target=target, crt_mode=CrtMode.NONE, libraries=()),
    )
    m = MachoReader().read(linked.data)
    init_sec = next(s for s in m.sections if s.sectname == '__mod_init_func')
    assert len(init_sec.data) == 24
    # In Mach-O with chained fixups, rebase entries store the target offset relative to text_base (0x100000000) in the
    # low 36 bits of each 64-bit pointer slot (bind bit 63 == 0).
    base = 0x100000000
    ptrs = [
        base + (int.from_bytes(init_sec.data[i:i + 8], 'little') & ((1 << 36) - 1))
        for i in range(0, 24, 8)
    ]
    assert ptrs == [
        linked.defined_symbols['_c_101'],
        linked.defined_symbols['_c_200'],
        linked.defined_symbols['_c_def'],
    ]
