import ast
import os
import stat
import struct
import subprocess

import pytest

from ....asm.objfmts.macho import consts as mc
from ....asm.objfmts.macho.structs import HEADER_SIZE
from ....asm.objfmts.macho.structs import MachHeader
from ....targets import CPU_CAP_AMD64_AVX2
from ....targets import CPU_CAP_AMD64_POPCNT
from ....utils import marshal as msh
from ..args import DriverAction
from ..args import GccArgParser
from ..args import parse_gcc_args
from ..args import parse_gcc_command
from ..configs import CrtMode
from ..configs import LinkConfig
from ..configs import OutputKind
from ..configs import PlatformBundle
from ..configs import PreprocessConfig
from ..configs import SymbolVisibility
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..errors import ConfigError
from ..probe import HostToolchainProber
from ..targets import TargetOs
from ..targets import host_target
from ..targets import target_darwin_amd64
from ..targets import target_darwin_arm64
from ..targets import target_linux_amd64
from ..targets import target_linux_arm64
from ..vfs import DictFs


##


def test_core_never_imports_args_module() -> None:
    """Enforce strict architectural isolation: nothing in `paal.tools.c` core may import `paal.tools.c.args`."""

    xc_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    offenders: list[str] = []
    for dirpath, _dirnames, filenames in os.walk(xc_root):
        for fname in filenames:
            if not fname.endswith('.py'):
                continue
            fpath = os.path.join(dirpath, fname)
            rel = os.path.relpath(fpath, xc_root)
            if rel in ('args.py', os.path.join('tests', 'test_args.py')):
                continue
            with open(fpath, encoding='utf-8') as f:
                tree = ast.parse(f.read(), filename=rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name == 'paal.tools.c.args' or alias.name.startswith('paal.tools.c.args.'):
                            offenders.append(f'{rel}:{node.lineno}: import {alias.name}')
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ''
                    if mod == 'paal.tools.c.args' or mod.startswith('paal.tools.c.args.'):
                        offenders.append(f'{rel}:{node.lineno}: from {mod}')
                    elif node.level > 0:
                        if mod == 'args' or mod.endswith('.args'):
                            offenders.append(f'{rel}:{node.lineno}: relative from {mod}')
                        elif mod == '' and any(a.name == 'args' for a in node.names):
                            offenders.append(f'{rel}:{node.lineno}: relative import args')
    assert offenders == [], f'paal.tools.c core must not import args.py: {offenders}'


def test_marshal_roundtrip_for_new_clean_config_fields() -> None:
    pp = PreprocessConfig(
        include_dirs=('/inc',),
        prelude_includes=('config.h', '/abs/prelude.h'),
    )
    assert msh.unmarshal(msh.marshal(pp, PreprocessConfig), PreprocessConfig) == pp

    lk = LinkConfig(
        target=target_linux_amd64(),
        library_dirs=('/usr/lib',),
        runtime_library_dirs=('$ORIGIN', '/opt/lib'),
    )
    assert msh.unmarshal(msh.marshal(lk, LinkConfig), LinkConfig) == lk


def test_actions_and_input_classification() -> None:
    p_pp = parse_gcc_args(['-E', 'a.c', '-o', 'a.i'], strict=True)
    assert p_pp.action is DriverAction.PREPROCESS
    assert p_pp.output_path == 'a.i'
    assert p_pp.source_files == ('a.c',)

    p_asm = parse_gcc_args(['-S', 'a.c', '-oa.s'], strict=True)
    assert p_asm.action is DriverAction.COMPILE_ASM
    assert p_asm.output_path == 'a.s'
    assert p_asm.compile_config.emit_asm_text is True

    p_obj = parse_gcc_args(['-c', 'a.c', '-o', 'a.o'], strict=True)
    assert p_obj.action is DriverAction.COMPILE_OBJ
    assert p_obj.link_config.output_kind is OutputKind.OBJECT

    p_link = parse_gcc_args(['a.o', 'b.lo', 'libu.a', 'libfoo.so.1', '-o', 'prog'], strict=True)
    assert p_link.action is DriverAction.LINK
    assert p_link.object_files == ('a.o', 'b.lo')
    assert p_link.archive_files == ('libu.a',)
    assert p_link.shared_lib_files == ('libfoo.so.1',)
    assert './libfoo.so.1' in p_link.link_config.libraries
    assert p_link.link_config.extra_objects == ()
    assert p_link.link_config_with_objects.extra_objects == ('a.o', 'b.lo', 'libu.a')

    p_build = parse_gcc_args(['a.c', 'tramp.S', 'helper.o', '-o', 'app'], strict=True)
    assert p_build.action is DriverAction.BUILD
    assert p_build.source_files == ('a.c',)
    assert p_build.asm_files == ('tramp.S',)
    assert p_build.object_files == ('helper.o',)

    # `--` end-of-options sentinel and `-x` language overrides
    p_dd = parse_gcc_args(['-c', '-x', 'c', 'src.txt', '-x', 'none', '--', '-dash.c'], strict=True)
    assert p_dd.source_files == ('src.txt', '-dash.c')
    assert p_dd.language == 'c'

    with pytest.raises(ConfigError, match='unsupported language'):
        parse_gcc_args(['-x', 'c++', 'a.cc'])


def test_preprocessor_flags_precedence_and_nostdinc() -> None:
    bundle = PlatformBundle(
        name='test',
        target=target_linux_amd64(),
        preprocess=PreprocessConfig(
            include_dirs=('/bundle/inc',),
            quote_include_dirs=('/bundle/q',),
            system_include_dirs=('/usr/include',),
            defines=(('BASE', '1'), ('DROP_ME', '1'), ('OVERRIDE', 'old')),
        ),
    )
    cmd = parse_gcc_args(
        [
            '-c',
            '-I', 'local_inc',
            '-Iinc2',
            '-iquote', 'q1',
            '-isystem', '/sys/first',
            '-idirafter', '/sys/last',
            '-include', 'cfg.h',
            '-includeauto.h',
            '-DFOO',
            '-DBAR=42',
            '-D', 'OVERRIDE=new',
            '-D', 'TEMP=1',
            '-U', 'TEMP',
            '-UDROP_ME',
            '-D', 'REDEF=1',
            '-UREDEF',
            '-DREDEF=2',
            '-Wp,-DWP_MACRO=7,-MD,deps/main.d',
            '-Xpreprocessor', '-DXP_MACRO=9',
            'main.c',
        ],
        base_bundle=bundle,
        strict=True,
    )
    pp = cmd.compile_config.preprocess
    assert pp.include_dirs == ('local_inc', 'inc2', '/bundle/inc')
    assert pp.quote_include_dirs == ('q1', '/bundle/q')
    assert pp.system_include_dirs == ('/sys/first', '/usr/include', '/sys/last')
    assert pp.prelude_includes == ('cfg.h', 'auto.h')
    assert pp.include_builtin_headers is True
    assert dict(pp.defines) == {
        'BASE': '1',
        'OVERRIDE': 'new',
        'FOO': '1',
        'BAR': '42',
        'REDEF': '2',
        'WP_MACRO': '7',
        'XP_MACRO': '9',
    }
    assert set(pp.undefines) == {'TEMP', 'DROP_ME'}
    assert cmd.depfile == 'deps/main.d'

    # -nostdinc strips inherited system_include_dirs and builtin headers, but keeps explicit CLI -isystem.
    cmd_ns = parse_gcc_args(
        ['-c', '-nostdinc', '-isystem', '/custom/sys', 'main.c'],
        base_bundle=bundle,
        strict=True,
    )
    assert cmd_ns.compile_config.preprocess.include_builtin_headers is False
    assert cmd_ns.compile_config.preprocess.system_include_dirs == ('/custom/sys',)


def test_optimization_debug_pic_fp_and_unwind_flags() -> None:
    p0 = parse_gcc_args(
        ['-c', '-O3', '-O0', '-g', '-g0', '-fomit-frame-pointer', '-fno-unwind-tables', 'a.c'],
        strict=True,
    )
    assert p0.compile_config.optimize.level == 0
    assert p0.compile_config.optimize.inline is False
    assert p0.compile_config.optimize.qbe_fast is True
    assert p0.compile_config.debug_info is False
    assert p0.compile_config.frame_pointer is False
    assert p0.compile_config.unwind_tables is False
    assert p0.compile_config.pic is False

    p2 = parse_gcc_args(
        [
            '-c',
            '-O2',
            '-fno-inline',
            '-gdwarf-4',
            '-fPIC',
            '-fno-omit-frame-pointer',
            '-fasynchronous-unwind-tables',
            'a.c',
        ],
        strict=True,
    )
    assert p2.compile_config.optimize.level == 2
    assert p2.compile_config.optimize.inline is False
    assert p2.compile_config.optimize.qbe_fast is False
    assert p2.compile_config.debug_info is True
    assert p2.compile_config.frame_pointer is True
    assert p2.compile_config.unwind_tables is True
    assert p2.compile_config.pic is True

    pog = parse_gcc_args(['-c', '-Og', 'a.c'], strict=True)
    assert pog.compile_config.optimize.level == 1
    assert pog.compile_config.optimize.inline is False

    # -shared implies pic=True unless explicitly disabled by -fno-PIC
    psh = parse_gcc_args(['-shared', 'a.c', '-o', 'liba.so'], strict=True)
    assert psh.compile_config.pic is True
    assert psh.link_config.output_kind is OutputKind.SHARED_LIB
    assert psh.link_config.crt_mode is CrtMode.NONE

    psh_nopic = parse_gcc_args(['-shared', '-fno-PIC', 'a.c', '-o', 'liba.so'], strict=True)
    assert psh_nopic.compile_config.pic is False


def test_target_triples_cross_program_and_cwd_resolution() -> None:
    c1 = parse_gcc_command('aarch64-linux-gnu-gcc -c -O2 src/a.c -o build/a.o', strict=True)
    assert c1.program == 'aarch64-linux-gnu-gcc'
    assert c1.compile_config.target == target_linux_arm64()
    assert c1.link_config.target == target_linux_arm64()

    c2 = parse_gcc_args(['--target=arm64-apple-darwin23.4', '-c', 'a.c'], strict=True)
    assert c2.compile_config.target == target_darwin_arm64()

    c3 = parse_gcc_args(['-target', 'x86_64-apple-macos14', '-arch', 'arm64', '-c', 'a.c'], strict=True)
    assert c3.compile_config.target == target_darwin_arm64()

    c4 = parse_gcc_args(['-target', 'arm64-apple-darwin', '-arch', 'x86_64', '-c', 'a.c'], strict=True)
    assert c4.compile_config.target == target_darwin_amd64()

    with pytest.raises(ConfigError, match='32-bit'):
        parse_gcc_args(['-m32', '-c', 'a.c'])

    # cwd normalization preserves absolute paths, special rpath tokens, and unresolved `-include` header names,
    # while resolving `-include` paths that exist directly under `cwd`.
    vfs = DictFs({'/work/proj/local_defs.h': b'#define LOCAL 1\n'})
    c5 = parse_gcc_args(
        [
            '-Iinc',
            '-I/abs/inc',
            '-include', 'local_defs.h',
            '-include', 'from_inc.h',
            '-Llib',
            '-Wl,-rpath,$ORIGIN/lib:rel/rpath:/abs/rpath',
            'src/main.c',
            '-o', 'bin/app',
        ],
        vfs=vfs,
        cwd='/work/proj',
        strict=True,
    )
    assert c5.compile_config.preprocess.include_dirs == ('/work/proj/inc', '/abs/inc')
    assert c5.compile_config.preprocess.prelude_includes == ('/work/proj/local_defs.h', 'from_inc.h')
    assert c5.link_config.library_dirs == ('/work/proj/lib',)
    assert c5.link_config.runtime_library_dirs == ('$ORIGIN/lib', '/work/proj/rel/rpath', '/abs/rpath')
    assert c5.source_files == ('/work/proj/src/main.c',)
    assert c5.output_path == '/work/proj/bin/app'


def test_linker_flags_linux_and_darwin() -> None:
    # Linux ELF shared lib + -Wl, + -Xlinker
    clin = parse_gcc_args(
        [
            '-shared',
            '-L/opt/lib',
            '-L', '/usr/local/lib',
            '-lm',
            '-l', 'z',
            '-pthread',
            '-Wl,-soname,libdemo.so.1',
            '-Wl,-rpath,/opt/lib:/var/lib',
            '-Xlinker', '-rpath', '-Xlinker', '$ORIGIN',
            '-Wl,--no-undefined',
            '-Wl,--as-needed,-z,relro,-z,now,--hash-style=gnu',
            '-Wl,--version-script,exports.map',
            'a.o',
            '-o', 'libdemo.so.1.0',
        ],
        target=target_linux_amd64(),
        strict=True,
    )
    assert clin.action is DriverAction.LINK
    assert clin.link_config.output_kind is OutputKind.SHARED_LIB
    assert clin.link_config.crt_mode is CrtMode.NONE
    assert clin.link_config.soname == 'libdemo.so.1'
    assert clin.link_config.library_dirs == ('/opt/lib', '/usr/local/lib')
    assert clin.link_config.runtime_library_dirs == ('/opt/lib', '/var/lib', '$ORIGIN')
    assert clin.link_config.libraries == ('c', 'm', 'z', 'pthread')
    assert clin.link_config.allow_undefined is False
    assert ('_REENTRANT', '1') in clin.compile_config.preprocess.defines

    # ELF -shared without --no-undefined defaults to allow_undefined=True (GNU ld semantics).
    clin_def = parse_gcc_args(['-shared', 'a.o', '-o', 'mod.so'], target=target_linux_amd64(), strict=True)
    assert clin_def.link_config.allow_undefined is True

    # Executable with -rdynamic, -e, --dynamic-linker, -nostdlib
    cexe = parse_gcc_args(
        [
            '-nostdlib',
            '-rdynamic',
            '-e', 'my_start',
            '-Wl,--dynamic-linker=/custom/ld.so',
            '-lm',
            'start.o',
            '-o', 'tiny',
        ],
        target=target_linux_amd64(),
        strict=True,
    )
    assert cexe.link_config.crt_mode is CrtMode.NONE
    assert cexe.link_config.libraries == ('m',)
    assert cexe.link_config.export_dynamic is True
    assert cexe.link_config.entry_symbol == 'my_start'
    assert cexe.link_config.dynamic_linker == '/custom/ld.so'

    # Darwin dylib flags
    cdar = parse_gcc_args(
        [
            '-dynamiclib',
            '-pthread',
            '-install_name', '@rpath/libfoo.dylib',
            '-undefined', 'dynamic_lookup',
            '-rpath', '@loader_path',
            '-Wl,-platform_version,macos,13.0,14.0',
            '-Wl,-dead_strip,-headerpad_max_install_names',
            'a.o',
            '-o', 'libfoo.dylib',
        ],
        target=target_darwin_arm64(),
        strict=True,
    )
    assert cdar.link_config.output_kind is OutputKind.SHARED_LIB
    assert cdar.link_config.soname == '@rpath/libfoo.dylib'
    assert cdar.link_config.allow_undefined is True
    assert cdar.link_config.runtime_library_dirs == ('@loader_path',)
    # Darwin does not add -lpthread for -pthread.
    assert 'pthread' not in cdar.link_config.libraries


def test_response_files_and_strict_unknown_handling() -> None:
    vfs = DictFs({
        '/build/common.rsp': b'-O2 -DFROM_COMMON=1 @nested.rsp\n',
        '/build/nested.rsp': b'-I/inc/extra -DFROM_NESTED="hi"\n',
        '/build/loop.rsp': b'@loop.rsp\n',
    })
    parser = GccArgParser(vfs=vfs, cwd='/build', strict=True)
    cmd = parser.parse_args(['-c', '@common.rsp', 'main.c', '-o', 'main.o'])
    assert cmd.compile_config.optimize.level == 2
    assert cmd.compile_config.preprocess.include_dirs == ('/inc/extra',)
    assert dict(cmd.compile_config.preprocess.defines) == {
        'FROM_COMMON': '1',
        'FROM_NESTED': 'hi',
    }

    with pytest.raises(ConfigError, match='recursion limit'):
        parser.parse_args(['@loop.rsp', 'main.c'])

    with pytest.raises(ConfigError, match='response file not found'):
        parser.parse_args(['@missing.rsp', 'main.c'])

    # Unknown / ABI-changing flags are separated from ignored_flags and caught by strict=True.
    non_strict = parse_gcc_args(
        ['-c', '-Wall', '-fshort-enums', '-framework', 'CoreFoundation', '-funknown-magic', 'a.c'],
        strict=False,
    )
    assert '-Wall' in non_strict.ignored_flags
    assert non_strict.unknown_flags == ('-fshort-enums', '-framework', 'CoreFoundation', '-funknown-magic')
    # CoreFoundation was consumed by -framework, NOT misclassified as an object file!
    assert non_strict.object_files == ()
    assert non_strict.source_files == ('a.c',)

    with pytest.raises(ConfigError, match='unrecognized compiler/linker flags'):
        parse_gcc_args(['-c', '-fshort-enums', 'a.c'], strict=True)


def test_real_cpython_makefile_command_lines() -> None:
    compile_line = (
        'gcc -c -fno-omit-frame-pointer -mno-omit-leaf-frame-pointer '
        '-fno-strict-overflow -Wsign-compare -DNDEBUG -g -O3 -Wall '
        '-std=c11 -Wextra -Wno-unused-parameter -Wno-missing-field-initializers '
        '-Wstrict-prototypes -Werror=implicit-function-declaration -fvisibility=hidden '
        '-I/ref/cpython/Include/internal -IObjects -IInclude -IPython -I. '
        '-DPy_BUILD_CORE -DPYTHONPATH=\'""\' \\\n'
        '\t-DPREFIX=\'"/usr/local"\' \\\n'
        '\t-DVERSION=\'"3.15"\' \\\n'
        '\t-o Modules/getpath.o /ref/cpython/Modules/getpath.c'
    )
    c_cmd = parse_gcc_command(compile_line, strict=True)
    assert c_cmd.action is DriverAction.COMPILE_OBJ
    assert c_cmd.output_path == 'Modules/getpath.o'
    assert c_cmd.source_files == ('/ref/cpython/Modules/getpath.c',)
    assert c_cmd.std == 'c11'
    assert c_cmd.compile_config.debug_info is True
    assert c_cmd.compile_config.frame_pointer is True
    assert c_cmd.compile_config.optimize.level == 3
    defs = dict(c_cmd.compile_config.preprocess.defines)
    assert defs['Py_BUILD_CORE'] == '1'
    assert defs['PREFIX'] == '"/usr/local"'
    assert defs['VERSION'] == '"3.15"'
    assert c_cmd.unknown_flags == ()

    link_line = (
        'gcc -Xlinker -export-dynamic -o python Programs/python.o libpython3.15.a '
        '-ldl -lm'
    )
    l_cmd = parse_gcc_command(link_line, strict=True)
    assert l_cmd.action is DriverAction.LINK
    assert l_cmd.output_path == 'python'
    assert l_cmd.object_files == ('Programs/python.o',)
    assert l_cmd.archive_files == ('libpython3.15.a',)
    assert l_cmd.link_config.export_dynamic is True
    assert l_cmd.link_config.libraries == ('c', 'dl', 'm')
    assert l_cmd.unknown_flags == ()

    ext_compile_line = (
        'gcc -fno-omit-frame-pointer -g -O3 -Wall -std=c11 -msse4.2 -mavx2 '
        '-fPIC -c /ref/cpython/Modules/_csv.c -o Modules/_csv.o'
    )
    ec_cmd = parse_gcc_command(ext_compile_line, strict=True)
    assert ec_cmd.action is DriverAction.COMPILE_OBJ
    assert ec_cmd.compile_config.pic is True
    assert ec_cmd.unknown_flags == ()

    ext_link_line = 'gcc -shared Modules/_csv.o -o Modules/_csv.cpython-315-x86_64-linux-gnu.so'
    el_cmd = parse_gcc_command(ext_link_line, target=target_linux_amd64(), strict=True)
    assert el_cmd.action is DriverAction.LINK
    assert el_cmd.link_config.output_kind is OutputKind.SHARED_LIB
    assert el_cmd.link_config.allow_undefined is True
    assert el_cmd.unknown_flags == ()


def test_macho_rpath_load_command_emission() -> None:
    src = 'int main(void) { return 0; }\n'
    cmd = parse_gcc_args(
        ['-target', 'arm64-apple-darwin', '-rpath', '@loader_path', '-Wl,-rpath,/opt/custom', 'main.c', '-o', 'app'],
        strict=True,
    )
    drv = CompilerDriver()
    _, linked = drv.build_executable(
        [SourceInput('main.c', src)],
        compile_config=cmd.compile_config,
        link_config=cmd.link_config,
    )
    hdr = MachHeader.unpack(linked.data)
    off = HEADER_SIZE
    rpaths: list[str] = []
    for _ in range(hdr.ncmds):
        lc_cmd, lc_size = struct.unpack_from('<II', linked.data, off)
        if lc_cmd == mc.LC_RPATH:
            (name_off,) = struct.unpack_from('<I', linked.data, off + 8)
            raw = linked.data[off + name_off:off + lc_size].split(b'\x00', 1)[0]
            rpaths.append(raw.decode('utf-8'))
        off += lc_size
    assert rpaths == ['@loader_path', '/opt/custom']


@pytest.mark.skipif(host_target().os is not TargetOs.LINUX, reason='host execution test requires Linux ELF')
def test_e2e_gcc_command_compile_include_rpath_and_execute(tmp_path) -> None:
    """
    End-to-end proof: parse real GCC compile & link command lines (using `-include`, `-I`, `-D`, `-fPIC`, `-shared`,
    `-Wl,-soname,...`, `-L`, `-l`, `-Wl,-rpath,$ORIGIN/libs`), build with `CompilerDriver`, and execute the binary
    without `LD_LIBRARY_PATH` so the OS dynamic loader resolves the shared library via `DT_RUNPATH`!
    """

    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()

    inc_dir = tmp_path / 'inc'
    lib_dir = tmp_path / 'libs'
    inc_dir.mkdir()
    lib_dir.mkdir()

    (inc_dir / 'prelude.h').write_text('#define MAGIC_ADD 100\nint greet_val(int x);\n', encoding='utf-8')
    (tmp_path / 'greet.c').write_text(
        'int greet_val(int x) { return x + MAGIC_ADD + EXTRA_BIAS; }\n',
        encoding='utf-8',
    )
    (tmp_path / 'main.c').write_text(
        '#include <stdio.h>\n'
        'int main(void) {\n'
        '    printf("val=%d\\n", greet_val(23));\n'
        '    return 0;\n'
        '}\n',
        encoding='utf-8',
    )

    # 1. Build libgreet.so from a GCC-style command line.
    so_cmd = parse_gcc_command(
        f'gcc -shared -fPIC -O2 -Wall -Iinc -include prelude.h -DEXTRA_BIAS=7 '
        f'-Wl,-soname,libgreet.so greet.c -o libs/libgreet.so',
        base_bundle=bundle,
        cwd=str(tmp_path),
        strict=True,
    )
    assert so_cmd.action is DriverAction.BUILD
    assert so_cmd.output_path is not None
    _, so_linked = drv.build_executable(
        [SourceInput(p) for p in so_cmd.source_files],
        compile_config=so_cmd.compile_config,
        link_config=so_cmd.link_config_with_objects,
        vfs=bundle.build_vfs(),
    )
    with open(so_cmd.output_path, 'wb') as f:
        f.write(so_linked.data)
    os.chmod(so_cmd.output_path, stat.S_IRWXU)

    # 2. Build executable linking -lgreet with -Wl,-rpath,$ORIGIN/libs (no LD_LIBRARY_PATH needed!).
    app_cmd = parse_gcc_command(
        'gcc -O2 -Wall -Iinc -include prelude.h -Llibs -lgreet '
        '-Wl,-rpath,$ORIGIN/libs main.c -o app',
        base_bundle=bundle,
        cwd=str(tmp_path),
        strict=True,
    )
    assert app_cmd.action is DriverAction.BUILD
    assert app_cmd.output_path is not None
    _, app_linked = drv.build_executable(
        [SourceInput(p) for p in app_cmd.source_files],
        compile_config=app_cmd.compile_config,
        link_config=app_cmd.link_config_with_objects,
        vfs=bundle.build_vfs(),
    )
    with open(app_cmd.output_path, 'wb') as f:
        f.write(app_linked.data)
    os.chmod(app_cmd.output_path, stat.S_IRWXU)

    # 3. Execute with clean env (no LD_LIBRARY_PATH) to prove DT_RUNPATH ($ORIGIN/libs) actually works!
    env = {k: v for k, v in os.environ.items() if k != 'LD_LIBRARY_PATH'}
    proc = subprocess.run([app_cmd.output_path], capture_output=True, text=True, env=env, check=True)
    assert proc.stdout == 'val=130\n'


def test_lto_unroll_and_visibility_flags() -> None:
    cmd_o1 = parse_gcc_args(['-O1', '-c', 'a.c'], strict=True)
    assert cmd_o1.compile_config.optimize.unroll is False
    assert cmd_o1.compile_config.optimize.lto is False
    assert cmd_o1.compile_config.default_visibility is SymbolVisibility.DEFAULT

    cmd_o2 = parse_gcc_args(['-O2', '-c', 'a.c'], strict=True)
    assert cmd_o2.compile_config.optimize.unroll is True

    cmd_os = parse_gcc_args(['-Os', '-c', 'a.c'], strict=True)
    assert cmd_os.compile_config.optimize.unroll is False

    cmd_lto = parse_gcc_args(
        ['-flto=auto', '-O3', '-fno-unroll-loops', '-fvisibility=hidden', '-c', 'a.c'],
        strict=True,
    )
    assert cmd_lto.compile_config.optimize.lto is True
    assert cmd_lto.compile_config.optimize.unroll is False
    assert cmd_lto.compile_config.default_visibility is SymbolVisibility.HIDDEN
    assert cmd_lto.unknown_flags == ()

    cmd_nolto = parse_gcc_args(
        ['-flto', '-fno-lto', '-O1', '-funroll-loops', '-fvisibility=default', '-c', 'a.c'],
        strict=True,
    )
    assert cmd_nolto.compile_config.optimize.lto is False
    assert cmd_nolto.compile_config.optimize.unroll is True
    assert cmd_nolto.compile_config.default_visibility is SymbolVisibility.DEFAULT


def test_builtins_freestanding_and_cpu_cap_flags() -> None:
    from ....targets import CPU_CAP_AMD64_POPCNT  # noqa: PLC0415
    from ..targets import target_linux_amd64  # noqa: PLC0415

    cmd_def = parse_gcc_args(['-O2', '-c', 'a.c'], target=target_linux_amd64(), strict=True)
    assert cmd_def.compile_config.optimize.expand_libc_builtins is True
    assert cmd_def.compile_config.optimize.disabled_builtins == frozenset()
    assert cmd_def.compile_config.optimize.rotate_loops is True
    assert cmd_def.compile_config.freestanding is False
    assert cmd_def.compile_config.target_cpu_caps == 0
    assert cmd_def.compile_config.frame_pointer is True

    cmd_o0 = parse_gcc_args(['-O0', '-c', 'a.c'], target=target_linux_amd64(), strict=True)
    assert cmd_o0.compile_config.optimize.rotate_loops is False

    cmd_nb = parse_gcc_args(
        ['-O2', '-fno-builtin-memcpy', '-fno-builtin-memset', '-mpopcnt', '-c', 'a.c'],
        target=target_linux_amd64(),
        strict=True,
    )
    assert cmd_nb.compile_config.optimize.expand_libc_builtins is True
    assert cmd_nb.compile_config.optimize.disabled_builtins == frozenset({'memcpy', 'memset'})
    assert cmd_nb.compile_config.target_cpu_caps == CPU_CAP_AMD64_POPCNT

    cmd_fs = parse_gcc_args(
        ['-O2', '-ffreestanding', '-mpopcnt', '-mno-popcnt', '-c', 'a.c'],
        target=target_linux_amd64(),
        strict=True,
    )
    assert cmd_fs.compile_config.freestanding is True
    assert cmd_fs.compile_config.optimize.expand_libc_builtins is False
    assert cmd_fs.compile_config.target_cpu_caps == 0

    cmd_host = parse_gcc_args(
        [
            '-O2',
            '-ffreestanding',
            '-fhosted',
            '-fno-builtin',
            '-fbuiltin',
            '-fno-builtin-strlen',
            '-fbuiltin-strlen',
            '-c',
            'a.c',
        ],
        target=target_linux_amd64(),
        strict=True,
    )
    assert cmd_host.compile_config.freestanding is False
    assert cmd_host.compile_config.optimize.expand_libc_builtins is True
    assert cmd_host.compile_config.optimize.disabled_builtins == frozenset()


def test_malformed_command_and_response_file_raise_config_error(tmp_path):
    with pytest.raises(ConfigError):
        parse_gcc_command('gcc -DFOO="unclosed foo.c')

    bad_q = tmp_path / 'bad_quote.rsp'
    bad_q.write_text('-DFOO="unclosed\n', encoding='utf-8')
    with pytest.raises(ConfigError):
        parse_gcc_args([f'@{bad_q}', 'foo.c'])

    cyc_a = tmp_path / 'a.rsp'
    cyc_b = tmp_path / 'b.rsp'
    cyc_a.write_text(f'-O2 @{cyc_b}\n', encoding='utf-8')
    cyc_b.write_text(f'-g @{cyc_a}\n', encoding='utf-8')
    with pytest.raises(ConfigError):
        parse_gcc_args([f'@{cyc_a}', 'foo.c'])


def test_vectorize_and_fast_math_flags():
    inv = parse_gcc_args(['-O2', '-c', 'foo.c'], strict=True)
    assert inv.compile_config.optimize.vectorize is False
    assert inv.compile_config.optimize.vectorize_fast_math is False

    inv_on = parse_gcc_args(['-O2', '-ftree-vectorize', '-c', 'foo.c'], strict=True)
    assert inv_on.compile_config.optimize.vectorize is True
    assert inv_on.compile_config.optimize.vectorize_fast_math is False

    inv_clang = parse_gcc_args(['-O1', '-fvectorize', '-ffast-math', '-c', 'foo.c'], strict=True)
    assert inv_clang.compile_config.optimize.vectorize is True
    assert inv_clang.compile_config.optimize.vectorize_fast_math is True

    inv_off = parse_gcc_args(
        ['-O2', '-ftree-vectorize', '-ffast-math', '-fno-tree-vectorize', '-fno-fast-math', '-c', 'foo.c'],
        strict=True,
    )
    assert inv_off.compile_config.optimize.vectorize is False
    assert inv_off.compile_config.optimize.vectorize_fast_math is False

    inv_avx2 = parse_gcc_args(
        ['-O2', '-ftree-vectorize', '-mavx2', '-mpopcnt', '-c', 'foo.c'],
        target=target_linux_amd64(),
        strict=True,
    )
    assert inv_avx2.compile_config.target_cpu_caps == (CPU_CAP_AMD64_POPCNT | CPU_CAP_AMD64_AVX2)

    inv_no_avx2 = parse_gcc_args(
        ['-O2', '-mavx2', '-mpopcnt', '-mno-avx2', '-c', 'foo.c'],
        target=target_linux_amd64(),
        strict=True,
    )
    assert inv_no_avx2.compile_config.target_cpu_caps == CPU_CAP_AMD64_POPCNT

    inv_arm = parse_gcc_args(
        ['-O2', '-mavx2', '-c', 'foo.c'],
        target=target_linux_arm64(),
        strict=True,
    )
    assert inv_arm.compile_config.target_cpu_caps == 0
