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
import random
import shutil
import stat
import struct
import subprocess
import sys

import pytest

from ....asm.arch.amd64.relocationkinds import Amd64RelocationKind
from ....asm.arches import Arch
from ....asm.objfmts.ar import read_ar_archive
from ....asm.objfmts.macho import consts as mc
from ....asm.objfmts.macho.reading import MachoReader
from ....asm.sections import SectionKind
from ....utils import dataclasses as dc
from ..configs import CompileConfig
from ..configs import CrtMode
from ..configs import LinkConfig
from ..configs import OptimizeConfig
from ..configs import OutputKind
from ..configs import PreprocessConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..errors import LinkError
from ..link import LinkInput
from ..link.elfread import read_elf_relocatable
from ..link.elfread import read_elf_shared_library
from ..link.machoread import read_macho_relocatable
from ..probe import HostToolchainProber
from ..targets import target_darwin_amd64
from ..targets import target_darwin_arm64
from ..targets import target_linux_amd64
from ..targets import target_linux_arm64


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
    assert 0x1B in m_exe.load_commands  # LC_UUID (required by macOS dyld)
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
    assert 0x1B in m_lib.load_commands  # LC_UUID
    assert any(s.name == '_exported_add' and s.defined for s in m_lib.symbols)

    # Validate Mach-O binary headers & exports trie with llvm-objdump if installed!
    if shutil.which('llvm-objdump') is not None:
        p = os.path.join(str(tmp_path), f'{target.name}.macho')
        with open(p, 'wb') as f:
            f.write(exe_out.data)
        proc = subprocess.run(
            ['llvm-objdump', '--macho', '--private-headers', '--exports-trie', '--chained-fixups', p],
            capture_output=True, text=True, check=False, timeout=10,
        )
        assert proc.returncode == 0, f'llvm-objdump failed: {proc.stderr}'
        assert 'LC_UUID' in proc.stdout
        assert 'LC_MAIN' in proc.stdout
        assert 'LC_DYLD_CHAINED_FIXUPS' in proc.stdout
        assert 'LC_CODE_SIGNATURE' in proc.stdout
        assert '_main' in proc.stdout


def test_macho_exports_trie_large_symbol_count(tmp_path):
    """Verify Mach-O prefix radix exports trie scales past 255 exported symbols (validated via llvm-objdump)."""

    src_lines = [f'int fn_{i:03d}(void) {{ return {i}; }}' for i in range(300)]
    src_lines.append('int main(void) { return fn_000() + fn_299(); }')
    target = target_darwin_arm64()
    _, exe_out = CompilerDriver().build_executable(
        [SourceInput('many_exports.c', '\n'.join(src_lines))],
        compile_config=CompileConfig(target=target),
        link_config=LinkConfig(target=target, crt_mode=CrtMode.NONE, libraries=()),
    )
    m_exe = MachoReader().read(exe_out.data)
    assert 0x1B in m_exe.load_commands
    if shutil.which('llvm-objdump') is not None:
        p = os.path.join(str(tmp_path), 'many_exports.macho')
        with open(p, 'wb') as f:
            f.write(exe_out.data)
        proc = subprocess.run(
            ['llvm-objdump', '--macho', '--private-headers', '--exports-trie', p],
            capture_output=True, text=True, check=False, timeout=10,
        )
        assert proc.returncode == 0, f'llvm-objdump failed: {proc.stderr}'
        assert 'LC_UUID' in proc.stdout
        assert '_fn_000' in proc.stdout
        assert '_fn_299' in proc.stdout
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
    assert m_exe.flags & mc.MH_HAS_TLV_DESCRIPTORS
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


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native ELF debug/unwind test requires Linux amd64')
def test_elf_symtab_dwarf_gdb_and_glibc_backtrace(tmp_path):
    """
    End-to-end verification of `.symtab`/`.strtab`, multi-CU DWARF v4 (`.debug_abbrev`/`.debug_info`/`.debug_line`),
    and `.eh_frame`/`.eh_frame_hdr`/`PT_GNU_EH_FRAME` unwinding via live glibc `backtrace()`, `nm`, `llvm-dwarfdump`,
    and `gdb` breakpoints + stepping + backtraces!
    """

    src_a = (
        '#include <execinfo.h>\n'
        '#include <stdio.h>\n'
        'static int deep_leaf(int x) {\n'
        '    void *frames[16];\n'
        '    int n = backtrace(frames, 16);\n'
        '    char **syms = backtrace_symbols(frames, n);\n'
        '    printf("BT_COUNT=%d\\n", n);\n'
        '    for (int i = 0; i < n; i++) printf("BT_%d=%s\\n", i, syms[i]);\n'
        '    return x * 3 + 1;\n'
        '}\n'
        'int mid_fn(int x) {\n'
        '    return deep_leaf(x) + 2;\n'
        '}\n'
    )
    src_b = (
        'int mid_fn(int x);\n'
        'int main(void) {\n'
        '    int r = mid_fn(5);\n'
        '    return r == 18 ? 0 : 1;\n'
        '}\n'
    )
    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()
    ccfg = CompileConfig(
        target=bundle.target,
        preprocess=bundle.preprocess,
        optimize=OptimizeConfig(inline=False),
        debug_info=True,
        frame_pointer=True,
        unwind_tables=True,
    )
    lcfg = dc.replace(bundle.effective_link, export_dynamic=True)
    _, linked = drv.build_executable(
        [SourceInput('a.c', src_a), SourceInput('b.c', src_b)],
        compile_config=ccfg,
        link_config=lcfg,
        vfs=bundle.build_vfs(),
    )

    exe = os.path.join(str(tmp_path), 'dbg_unwind')
    with open(exe, 'wb') as f:
        f.write(linked.data)
    with open(os.path.join(str(tmp_path), 'a.c'), 'w', encoding='utf-8') as f:
        f.write(src_a)
    with open(os.path.join(str(tmp_path), 'b.c'), 'w', encoding='utf-8') as f:
        f.write(src_b)
    os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)

    # 1. Live execution: glibc `backtrace()` unwinds cleanly via PT_GNU_EH_FRAME + .eh_frame_hdr + .eh_frame!
    run_p = subprocess.run([exe], capture_output=True, text=True, timeout=10, check=False)
    assert run_p.returncode == 0, run_p.stderr
    assert 'mid_fn+' in run_p.stdout
    assert 'main+' in run_p.stdout

    # 2. `.symtab` exposes both static (`t deep_leaf`) and global (`T mid_fn`, `T main`) symbols!
    if shutil.which('nm') is not None:
        nm_p = subprocess.run(['nm', '-n', exe], capture_output=True, text=True, timeout=10, check=False)
        assert nm_p.returncode == 0, nm_p.stderr
        assert ' t deep_leaf' in nm_p.stdout
        assert ' T mid_fn' in nm_p.stdout
        assert ' T main' in nm_p.stdout

    # 3. `llvm-dwarfdump --verify` & `--eh-frame` validate both CUs (`a.c` and `b.c`) with zero errors!
    if shutil.which('llvm-dwarfdump') is not None:
        ver_p = subprocess.run(
            ['llvm-dwarfdump', '--verify', exe],
            capture_output=True, text=True, timeout=10, check=False,
        )
        assert ver_p.returncode == 0, ver_p.stdout + ver_p.stderr
        assert 'No errors.' in ver_p.stdout
        eh_p = subprocess.run(
            ['llvm-dwarfdump', '--eh-frame', exe],
            capture_output=True, text=True, timeout=10, check=False,
        )
        assert eh_p.returncode == 0, eh_p.stderr
        assert 'CIE' in eh_p.stdout and 'FDE' in eh_p.stdout and 'ZERO terminator' in eh_p.stdout

    # 4. Live `gdb`: breakpoint on `static` function `deep_leaf`, line-by-line `next`, and multi-file `bt`!
    if shutil.which('gdb') is not None:
        gdb_p = subprocess.run(
            [
                'gdb', '-batch',
                '-ex', f'dir {tmp_path}',
                '-ex', 'b deep_leaf',
                '-ex', 'run',
                '-ex', 'bt',
                '-ex', 'n',
                '-ex', 'bt',
                exe,
            ],
            capture_output=True, text=True, timeout=20, check=False,
        )
        assert gdb_p.returncode == 0, gdb_p.stderr
        assert 'deep_leaf () at a.c:5' in gdb_p.stdout
        assert 'deep_leaf () at a.c:6' in gdb_p.stdout
        assert 'mid_fn () at a.c:12' in gdb_p.stdout
        assert 'main () at b.c:3' in gdb_p.stdout


def test_arm64_and_macho_dwarf_and_eh_frame(tmp_path):
    """Verify cross-compiled `arm64-linux` ELF64 and Darwin Mach-O `.o` DWARF v4 + `.eh_frame` + `.symtab`."""

    drv = CompilerDriver()
    src = (
        'static int leaf_add(int a, int b) {\n'
        '    return a + b;\n'
        '}\n'
        'int mid(int x) {\n'
        '    int y = leaf_add(x, 1);\n'
        '    return y * 2;\n'
        '}\n'
        'int main(void) {\n'
        '    return mid(20) == 42 ? 0 : 1;\n'
        '}\n'
    )

    # 1. Cross-compiled arm64-linux ELF64.
    arm_t = target_linux_arm64()
    _, alinked = drv.build_executable(
        [SourceInput('arm_dbg.c', src)],
        compile_config=CompileConfig(target=arm_t, optimize=OptimizeConfig(inline=False), debug_info=True),
        link_config=LinkConfig(target=arm_t, crt_mode=CrtMode.BUILTIN_SYSCALL, libraries=()),
    )
    aexe = os.path.join(str(tmp_path), 'arm_dbg')
    with open(aexe, 'wb') as f:
        f.write(alinked.data)
    os.chmod(aexe, os.stat(aexe).st_mode | stat.S_IXUSR)

    if shutil.which('qemu-aarch64') is not None:
        q = subprocess.run(['qemu-aarch64', aexe], capture_output=True, text=True, timeout=10, check=False)
        assert q.returncode == 0, q.stderr

    if shutil.which('llvm-dwarfdump') is not None:
        av = subprocess.run(['llvm-dwarfdump', '--verify', aexe], capture_output=True, text=True, timeout=10, check=False)  # noqa: E501
        assert av.returncode == 0, av.stdout + av.stderr
        assert 'No errors.' in av.stdout
        aeh = subprocess.run(['llvm-dwarfdump', '--eh-frame', aexe], capture_output=True, text=True, timeout=10, check=False)  # noqa: E501
        assert aeh.returncode == 0, aeh.stderr
        assert 'Return address column: 30' in aeh.stdout
        assert 'W29' in aeh.stdout and 'W30' in aeh.stdout

        # 2. Cross-compiled Darwin amd64 & arm64 Mach-O `.o` objects.
        for dt in (target_darwin_amd64(), target_darwin_arm64()):
            res = drv.compile_unit(
                SourceInput('mac_dbg.c', src),
                config=CompileConfig(target=dt, optimize=OptimizeConfig(inline=False), debug_info=True),
            )
            obj_p = os.path.join(str(tmp_path), f'{dt.name}.o')
            with open(obj_p, 'wb') as f:
                f.write(res.object_bytes)
            mv = subprocess.run(['llvm-dwarfdump', '--verify', obj_p], capture_output=True, text=True, timeout=10, check=False)  # noqa: E501
            assert mv.returncode == 0, f'{dt.name}: {mv.stdout}\n{mv.stderr}'
            assert 'No errors.' in mv.stdout
            meh = subprocess.run(['llvm-dwarfdump', '--eh-frame', obj_p], capture_output=True, text=True, timeout=10, check=False)  # noqa: E501
            assert meh.returncode == 0, f'{dt.name}: {meh.stderr}'
            assert 'FDE' in meh.stdout


@pytest.mark.parametrize('target_fn', [target_darwin_arm64, target_darwin_amd64])
def test_darwin_sdk_predefines_and_common_symbols_link(target_fn) -> None:
    """
    Verify Darwin builtin macros expected by macOS SDK headers (`<libkern/OSByteOrder.h>`, `<TargetConditionals.h>`,
    `<math.h>`) and Mach-O emission + linking of tentative/common globals (`Python/pyfpe.c` pattern).
    """

    tu1 = SourceInput(
        'pyfpe_like.c',
        """
        #if !defined(__LITTLE_ENDIAN__)
        #error Unknown endianess.
        #endif

        #if !(defined(__GNUC__) && defined(__APPLE_CC__) && defined(__APPLE__) && defined(__MACH__))
        #error TargetConditionals.h: unknown compiler
        #endif

        #if !defined(__DYNAMIC__) || __ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__ < 120000
        #error Missing Darwin deployment macros
        #endif

        int PyFPE_counter;
        long PyFPE_jbuf[16];

        static __inline__ int __inline_isnormalf(float x) {
            return __builtin_isfinite(x) && __builtin_fabsf(x) >= __FLT_MIN__;
        }

        static __inline__ int __inline_isnormald(double x) {
            return __builtin_isfinite(x) && __builtin_fabs(x) >= __DBL_MIN__;
        }

        #if __SIZEOF_LONG_DOUBLE__ == 8
        static __inline__ int __inline_isnormall(long double x) {
            return __builtin_isfinite(x) && __builtin_fabsl(x) >= __LDBL_MIN__;
        }
        #endif

        int check_math_and_common(float f, double d) {
            PyFPE_counter += 1;
            int ld_ok = (double)__LDBL_MIN__ > 0.0;
        #if __SIZEOF_LONG_DOUBLE__ == 8
            ld_ok += __inline_isnormall((long double)d);
        #endif
            return __inline_isnormalf(f) + __inline_isnormald(d) + ld_ok;
        }
        """,
    )
    tu2 = SourceInput(
        'main_common.c',
        """
        int PyFPE_counter;
        extern int check_math_and_common(float f, double d);

        int main(void) {
            return check_math_and_common(1.5f, -2.5) + PyFPE_counter;
        }
        """,
    )

    target = target_fn()
    drv = CompilerDriver(verify_ir=True)
    ccfg = CompileConfig(target=target)
    r1 = drv.compile_unit(tu1, config=ccfg)
    r2 = drv.compile_unit(tu2, config=ccfg)

    # Verify Mach-O `.o` emitted common symbols cleanly with expected size & alignment.
    m1 = MachoReader().read(r1.object_bytes)
    syms1 = {s.name: s for s in m1.symbols}
    assert '_PyFPE_counter' in syms1
    assert not syms1['_PyFPE_counter'].defined
    assert syms1['_PyFPE_counter'].value == 4
    assert syms1['_PyFPE_counter'].common_align == 4
    assert '_PyFPE_jbuf' in syms1
    assert syms1['_PyFPE_jbuf'].value == 128
    # SysV AMD64 psABI §3.1.2 aligns >=16-byte array variables to 16 bytes; ARM64 keeps element align (8).
    assert syms1['_PyFPE_jbuf'].common_align == (16 if target.arch is Arch.AMD64 else 8)

    # Link both raw Mach-O `.o` objects through MachoLinker (merges duplicate common `_PyFPE_counter`).
    exe = drv.link_units(
        [
            LinkInput('pyfpe_like.o', raw_bytes=r1.object_bytes),
            LinkInput('main_common.o', raw_bytes=r2.object_bytes),
        ],
        config=LinkConfig(target=target, crt_mode=CrtMode.NONE, libraries=()),
    )
    m_exe = MachoReader().read(exe.data)
    assert m_exe.filetype == mc.MH_EXECUTE
    exe_syms = {s.name for s in m_exe.symbols}
    assert '_PyFPE_counter' in exe_syms
    assert '_PyFPE_jbuf' in exe_syms
    assert '_main' in exe_syms


@pytest.mark.parametrize('target_fn', [target_darwin_arm64, target_darwin_amd64])
def test_darwin_mach_pragma_pack_and_os_log_shim(target_fn) -> None:
    """Verify Darwin `#pragma pack(push, 4)` Mach structs and builtin `<os/log.h>` fallback (`Python/pylifecycle.c`)."""

    src = """
    #include <stdint.h>
    #include <os/log.h>

    #pragma pack(push, 4)
    typedef struct {
        uint32_t msgh_trailer_type;
        uint32_t msgh_trailer_size;
        uint32_t msgh_seqno;
        uint32_t msgh_sender[2];
        uint32_t msgh_audit[8];
        uint64_t msgh_context;
    } mach_msg_context_trailer_t;
    #pragma pack(pop)

    _Static_assert(sizeof(mach_msg_context_trailer_t) == 60, "struct changed size unexpectedly");

    int main(void) {
        os_log_with_type(OS_LOG_DEFAULT, OS_LOG_TYPE_ERROR, "%{public}s", "hello");
        os_log(OS_LOG_DEFAULT, "plain");
        return (int)sizeof(mach_msg_context_trailer_t) - 60 + (OS_LOG_TYPE_DEFAULT == 0 ? 0 : 1);
    }
    """
    target = target_fn()
    drv = CompilerDriver(verify_ir=True)
    res = drv.compile_unit(SourceInput('pylifecycle_like.c', src), config=CompileConfig(target=target))
    exe = drv.link_units(
        [LinkInput('pylifecycle_like.o', raw_bytes=res.object_bytes)],
        config=LinkConfig(target=target, crt_mode=CrtMode.NONE, libraries=()),
    )
    m_exe = MachoReader().read(exe.data)
    assert m_exe.filetype == mc.MH_EXECUTE
    assert '_main' in {s.name for s in m_exe.symbols}


@pytest.mark.parametrize('target_fn', [target_darwin_arm64, target_darwin_amd64])
def test_darwin_gnu_inline_header_helpers_and_rodata_abs64_fixups(target_fn) -> None:
    """
    Verify:
    1. `__GNUC_STDC_INLINE__` + `extern __inline __attribute__((__gnu_inline__))` header helpers (Apple `<math.h>`
       `__inline_isfinitef` pattern) never collide across multiple TUs at `-O0` or `-O2`, while C11 `extern inline`
       without `gnu_inline` still emits an external definition.
    2. `MachoLinker` moves relocatable `RODATA` containing internal & external `ABS64` pointers (`const char *const[]`,
       `const` function pointer tables referencing external libc symbols) into `__DATA,__const` with chained fixups.
    """

    header = """
    #if !defined(__GNUC_STDC_INLINE__) || !__has_attribute(__gnu_inline__)
    #error missing gnu_inline support
    #endif

    extern __inline __attribute__((__gnu_inline__, __always_inline__))
    int __inline_isfinitef(float x) {
        return x == x && __builtin_fabsf(x) != __builtin_inff();
    }
    """
    tu1 = SourceInput(
        'tu1.c',
        header + """
        extern int strcmp(const char *a, const char *b);
        static int local_fn(int x) { return x + 7; }
        static const char *const k_strs[] = { "alpha", "beta" };
        static int (*const k_ext_tbl[])(const char *, const char *) = { strcmp };
        static int (*const k_loc_tbl[])(int) = { local_fn };

        extern inline int c11_exported_inline(int x) { return x * 2; }

        int helper_tu1(float f) {
            return __inline_isfinitef(f) + k_loc_tbl[0](1) + k_ext_tbl[0](k_strs[0], k_strs[1]);
        }
        """,
    )
    tu2 = SourceInput(
        'tu2.c',
        header + """
        extern int helper_tu1(float f);
        extern int c11_exported_inline(int x);

        int main(void) {
            return __inline_isfinitef(1.0f) + helper_tu1(2.0f) + c11_exported_inline(3);
        }
        """,
    )

    target = target_fn()
    drv = CompilerDriver(verify_ir=True)

    for opt_level in (0, 2):
        ccfg = CompileConfig(target=target, optimize=OptimizeConfig(level=opt_level))
        r1 = drv.compile_unit(tu1, config=ccfg)
        r2 = drv.compile_unit(tu2, config=ccfg)
        exe = drv.link_units(
            [
                LinkInput('tu1.o', raw_bytes=r1.object_bytes),
                LinkInput('tu2.o', raw_bytes=r2.object_bytes),
            ],
            config=LinkConfig(target=target, crt_mode=CrtMode.NONE, libraries=()),
        )
        m_exe = MachoReader().read(exe.data)
        assert m_exe.filetype == mc.MH_EXECUTE
        sym_names = {s.name for s in m_exe.symbols}
        assert '_main' in sym_names
        assert '_c11_exported_inline' in sym_names
        assert '___inline_isfinitef' not in sym_names
        const_secs = [s for s in m_exe.sections if s.sectname == '__const']
        assert len(const_secs) == 1
        assert const_secs[0].segname == '__DATA'


@pytest.mark.parametrize('target_fn', [target_darwin_arm64, target_darwin_amd64])
def test_darwin_asm_label_no_double_underscore(target_fn) -> None:
    """Verify Darwin `__asm("_" "fopen" "$DARWIN_EXTSN")` emits `_fopen$DARWIN_EXTSN`, never `__fopen$DARWIN_EXTSN`."""

    src = """
    typedef struct __sFILE FILE;
    FILE *fopen(const char *, const char *) __asm("_" "fopen" "$DARWIN_EXTSN");
    int raw_sym(void) __asm__("raw_unprefixed_sym");
    extern int clock_gettime(int, void *) __asm__("_clock_gettime");

    int main(void) {
        FILE *f = fopen("/dev/null", "r");
        return (f != 0) + raw_sym() + clock_gettime(0, 0);
    }
    """
    target = target_fn()
    drv = CompilerDriver(verify_ir=True)
    res = drv.compile_unit(SourceInput('darwin_asm_alias.c', src), config=CompileConfig(target=target))
    obj = MachoReader().read(res.object_bytes)
    obj_syms = {s.name for s in obj.symbols}
    assert '_fopen$DARWIN_EXTSN' in obj_syms
    assert '__fopen$DARWIN_EXTSN' not in obj_syms
    assert '_clock_gettime' in obj_syms
    assert '__clock_gettime' not in obj_syms
    assert 'raw_unprefixed_sym' in obj_syms
    assert '_raw_unprefixed_sym' not in obj_syms

    exe = drv.link_units(
        [LinkInput('darwin_asm_alias.o', raw_bytes=res.object_bytes)],
        config=LinkConfig(target=target, crt_mode=CrtMode.NONE, libraries=()),
    )
    m_exe = MachoReader().read(exe.data)
    exe_syms = {s.name for s in m_exe.symbols}
    assert '_fopen$DARWIN_EXTSN' in exe_syms
    assert '__fopen$DARWIN_EXTSN' not in exe_syms
    assert 'raw_unprefixed_sym' in exe_syms


def test_elf_pic_shared_interposable_globals_const_ptrs_and_eh_frame(tmp_path) -> None:
    """
    ELF `-fPIC` shared-library object invariants:
    1. Same-TU default-visibility external globals and functions are interposable and MUST go through
       `GOTPCREL` (never `PC32`) when addressed.
    2. `const` tables containing symbol pointer relocations MUST land in writable `.data` (not `.rodata`),
       while pure-data `const` tables remain in `.rodata`.
    3. `.eh_frame` FDE `pc_begin` PC32 relocations MUST target the local `.text` section symbol, never an
       interposable global function symbol (so GNU `ld -shared -Wl,--fatal-warnings` links cleanly).
    """

    src = """
    int g_counter = 10;

    int exported_fn(int x) {
        return x + g_counter;
    }

    static const int k_pure_nums[] = { 1, 2, 3, 4 };
    static int (*const k_fn_tbl[])(int) = { exported_fn };

    void *get_exported_fn_addr(void) {
        return (void *)exported_fn;
    }

    int call_via_tbl(int idx, int x) {
        g_counter += k_pure_nums[idx & 3];
        return k_fn_tbl[0](x);
    }
    """
    target = target_linux_amd64()
    drv = CompilerDriver(verify_ir=True)
    res = drv.compile_unit(
        SourceInput('pic_shared.c', src),
        config=CompileConfig(target=target, optimize=OptimizeConfig(level=2), pic=True),
    )
    obj = read_elf_relocatable('pic_shared.o', res.object_bytes)

    text_relocs = obj.sections[SectionKind.TEXT].relocs
    assert not any(
        r.kind is Amd64RelocationKind.PC32 and r.symbol in ('g_counter', 'exported_fn')
        for r in text_relocs
    ), text_relocs
    assert any(r.kind is Amd64RelocationKind.GOTPCREL and r.symbol == 'g_counter' for r in text_relocs)
    assert any(r.kind is Amd64RelocationKind.GOTPCREL and r.symbol == 'exported_fn' for r in text_relocs)

    rodata = obj.sections.get(SectionKind.RODATA)
    if rodata is not None:
        assert rodata.relocs == (), rodata.relocs
    data_sec = obj.sections[SectionKind.DATA]
    assert any(r.symbol == 'exported_fn' for r in data_sec.relocs)

    eh = obj.sections[SectionKind.EH_FRAME]
    assert eh.relocs
    assert all(r.is_local_symbol for r in eh.relocs), eh.relocs

    # Pure-Python ElfLinker handles both raw `.o` bytes and in-memory `Module` (with `$section$TEXT` relocs).
    lcfg = LinkConfig(
        target=target,
        output_kind=OutputKind.SHARED_LIB,
        crt_mode=CrtMode.NONE,
        soname='libpic_shared.so',
        allow_undefined=True,
        libraries=(),
    )
    so_bytes = drv.link_units([LinkInput('pic_shared.o', raw_bytes=res.object_bytes)], config=lcfg)
    so_mod = drv.link_units([LinkInput('pic_shared.o', asm_module=res.unit.asm_module)], config=lcfg)
    assert so_bytes.data[:4] == b'\x7fELF'
    assert so_mod.data[:4] == b'\x7fELF'

    gcc = shutil.which('gcc')
    if _IS_LINUX_AMD64 and gcc is not None:
        o_path = os.path.join(str(tmp_path), 'pic_shared.o')
        so_path = os.path.join(str(tmp_path), 'libpic_shared.so')
        with open(o_path, 'wb') as f:
            f.write(res.object_bytes)
        r = subprocess.run(
            [gcc, '-shared', '-Wl,--fatal-warnings', '-o', so_path, o_path],
            capture_output=True,
            text=True,
            check=False,
        )
        assert r.returncode == 0, r.stderr


def test_corrupted_object_readers_raise_link_error():
    src = 'int g = 7; int f(int x) { return x + g; }\n'
    drv = CompilerDriver()
    elf_o = drv.compile_unit(
        SourceInput('t.c', src),
        config=CompileConfig(target=target_linux_amd64()),
    ).object_bytes
    macho_o = drv.compile_unit(
        SourceInput('t.c', src),
        config=CompileConfig(target=target_darwin_arm64()),
    ).object_bytes
    elf_so = drv.link_units(
        [LinkInput('t.o', raw_bytes=elf_o)],
        config=LinkConfig(
            target=target_linux_amd64(),
            output_kind=OutputKind.SHARED_LIB,
            crt_mode=CrtMode.NONE,
            soname='libt.so',
            allow_undefined=True,
            libraries=(),
        ),
    ).data

    for fn in (read_elf_relocatable, read_elf_shared_library, read_macho_relocatable):
        for bad in (b'', b'\x00' * 32, b'\x7fELF' + b'\x00' * 64, b'\xcf\xfa\xed\xfe' + b'\x00' * 32):
            with pytest.raises(LinkError):
                fn('bad.bin', bad)

    rng = random.Random(4803)
    for fn, blob in (
        (read_elf_relocatable, elf_o),
        (read_elf_shared_library, elf_so),
        (read_macho_relocatable, macho_o),
    ):
        for _ in range(120):
            buf = bytearray(blob)
            for _ in range(rng.randint(1, 4)):
                idx = rng.randrange(len(buf))
                buf[idx] ^= 1 << rng.randrange(8)
            try:
                fn('mut.bin', bytes(buf))
            except LinkError:
                pass


def test_static_archive_symbol_index_sysv_and_bsd(tmp_path):
    """Static `.a` archives include SysV `/` (ELF) and BSD `__.SYMDEF` (Mach-O) symbol indexes for system linkers."""

    src1 = 'long ar_f1(long x) { return x * 3 + 7; }\n'
    src2 = 'extern long ar_f1(long); long ar_f2(long x) { return ar_f1(x) + 100; }\n'
    drv = CompilerDriver()

    # 1. ELF archive: SysV `/` symbol index first + roundtrip + live GNU `ld`/`gcc` linking on Linux.
    elf_tgt = target_linux_amd64()
    elf_m1 = drv.compile_unit(SourceInput('m1.c', src1), config=CompileConfig(target=elf_tgt)).unit.asm_module
    elf_b2 = drv.compile_unit(SourceInput('m2.c', src2), config=CompileConfig(target=elf_tgt)).object_bytes
    elf_ar = drv.link_units(
        [
            LinkInput('m1.o', asm_module=elf_m1),
            LinkInput('m2.o', raw_bytes=elf_b2),
        ],
        config=LinkConfig(target=elf_tgt, output_kind=OutputKind.STATIC_ARCHIVE, crt_mode=CrtMode.NONE, libraries=()),
    ).data
    assert elf_ar.startswith(b'!<arch>\n/               ')
    nsyms = struct.unpack('>I', elf_ar[68:72])[0]
    assert nsyms >= 2
    assert b'ar_f1\x00' in elf_ar and b'ar_f2\x00' in elf_ar
    members = read_ar_archive(elf_ar)
    assert [n for n, _ in members] == ['m1.o', 'm2.o']

    if _IS_LINUX_AMD64 and shutil.which('gcc') is not None:
        ar_p = tmp_path / 'libpaal_idx.a'
        ar_p.write_bytes(elf_ar)
        main_p = tmp_path / 'main.c'
        main_p.write_text(
            '#include <stdio.h>\n'
            'extern long ar_f2(long);\n'
            'int main(void){ printf("%ld\\n", ar_f2(10)); return 0; }\n',
        )
        exe_p = tmp_path / 'exe_gcc'
        proc = subprocess.run(
            ['gcc', '-O2', str(main_p), str(ar_p), '-o', str(exe_p)],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode == 0, f'gcc failed to link paal .a without ranlib: {proc.stderr}'
        run = subprocess.run([str(exe_p)], capture_output=True, text=True, check=True)
        assert run.stdout.strip() == '137'

    # 2. Mach-O archive: BSD `__.SYMDEF` symbol index first + roundtrip.
    mac_tgt = target_darwin_arm64()
    mac_m1 = drv.compile_unit(SourceInput('m1.c', src1), config=CompileConfig(target=mac_tgt)).unit.asm_module
    mac_b2 = drv.compile_unit(SourceInput('m2.c', src2), config=CompileConfig(target=mac_tgt)).object_bytes
    mac_ar = drv.link_units(
        [
            LinkInput('m1.o', asm_module=mac_m1),
            LinkInput('m2.o', raw_bytes=mac_b2),
        ],
        config=LinkConfig(target=mac_tgt, output_kind=OutputKind.STATIC_ARCHIVE, crt_mode=CrtMode.NONE, libraries=()),
    ).data
    assert mac_ar.startswith(b'!<arch>\n__.SYMDEF       ')
    ranlib_bytes = struct.unpack('<I', mac_ar[68:72])[0]
    assert ranlib_bytes >= 16
    assert b'_ar_f1\x00' in mac_ar and b'_ar_f2\x00' in mac_ar
    mac_members = read_ar_archive(mac_ar)
    assert [n for n, _ in mac_members] == ['m1.o', 'm2.o']
