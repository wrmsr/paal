"""Clean structured CLI for `python -m paal.tools.c` (subcommands, not 1970s gcc flag soup)."""
import argparse
import json
import os
import stat
import sys
import typing as ta

from ...targets import parse_cpu_caps
from ...utils import dataclasses as dc
from ...utils import marshal as msh
from .configs import CompileConfig
from .configs import CrtMode
from .configs import LinkConfig
from .configs import OptimizeConfig
from .configs import OutputKind
from .configs import PlatformBundle
from .configs import PreprocessConfig
from .configs import load_platform_bundle
from .configs import save_platform_bundle
from .driver import CompilerDriver
from .driver import SourceInput
from .errors import CCompilerError
from .ir import format_module
from .link import LinkInput
from .probe import HostToolchainProber
from .targets import host_target
from .targets import parse_target


##


def _parse_define(raw: str) -> tuple[str, str]:
    if '=' in raw:
        k, v = raw.split('=', 1)
        return k, v
    return raw, '1'


def _load_bundle_or_default(bundle_path: str | None, target_name: str | None) -> PlatformBundle:
    if bundle_path is not None:
        return load_platform_bundle(bundle_path)
    target = parse_target(target_name) if target_name else host_target()
    return PlatformBundle(
        name=target.name,
        target=target,
        preprocess=PreprocessConfig(),
        link=LinkConfig(target=target),
    )


def _cmd_probe(ns: argparse.Namespace) -> int:
    target = parse_target(ns.target) if ns.target else host_target()
    prober = HostToolchainProber(cc=ns.cc, target=target)
    bundle = prober.probe(name=ns.name)
    if ns.output:
        save_platform_bundle(bundle, ns.output)
        print(f'wrote platform bundle to {ns.output}')
    else:
        print(json.dumps(msh.marshal(bundle, PlatformBundle), indent=2, sort_keys=True))
    return 0


def _opt_from_ns(ns: argparse.Namespace) -> OptimizeConfig:
    return OptimizeConfig(
        level=ns.opt_level,
        vectorize=bool(ns.vectorize),
        vectorize_fast_math=bool(ns.vectorize_fast_math),
    )


def _cpu_caps_from_ns(ns: argparse.Namespace, bundle: PlatformBundle) -> int:
    if not ns.cpu_caps:
        return 0
    return parse_cpu_caps(bundle.target.arch.value, ns.cpu_caps)


def _cmd_dump_ir(ns: argparse.Namespace) -> int:
    bundle = _load_bundle_or_default(ns.bundle, ns.target)
    pp = dc.replace(
        bundle.preprocess,
        include_dirs=(*bundle.preprocess.include_dirs, *ns.include_dir),
        defines=(*bundle.preprocess.defines, *(_parse_define(d) for d in ns.define)),
    )
    cfg = CompileConfig(
        target=bundle.target,
        preprocess=pp,
        optimize=_opt_from_ns(ns),
        debug_info=bool(ns.debug),
        target_cpu_caps=_cpu_caps_from_ns(ns, bundle),
    )
    drv = CompilerDriver()
    ir_mod = drv.compile_to_ir(SourceInput(ns.source), config=cfg, vfs=bundle.build_vfs())
    sys.stdout.write(format_module(ir_mod))
    return 0


def _cmd_dump_qbe(ns: argparse.Namespace) -> int:
    bundle = _load_bundle_or_default(ns.bundle, ns.target)
    pp = dc.replace(
        bundle.preprocess,
        include_dirs=(*bundle.preprocess.include_dirs, *ns.include_dir),
        defines=(*bundle.preprocess.defines, *(_parse_define(d) for d in ns.define)),
    )
    cfg = CompileConfig(
        target=bundle.target,
        preprocess=pp,
        optimize=_opt_from_ns(ns),
        target_cpu_caps=_cpu_caps_from_ns(ns, bundle),
        emit_il_text=True,
        emit_asm_text=ns.asm,
    )
    drv = CompilerDriver()
    res = drv.compile_unit(SourceInput(ns.source), config=cfg, vfs=bundle.build_vfs())
    if ns.asm and res.unit.asm_text is not None:
        sys.stdout.write(res.unit.asm_text)
    elif res.unit.il_text is not None:
        sys.stdout.write(res.unit.il_text)
    return 0


def _cmd_compile(ns: argparse.Namespace) -> int:
    bundle = _load_bundle_or_default(ns.bundle, ns.target)
    pp = dc.replace(
        bundle.preprocess,
        include_dirs=(*bundle.preprocess.include_dirs, *ns.include_dir),
        defines=(*bundle.preprocess.defines, *(_parse_define(d) for d in ns.define)),
    )
    cfg = CompileConfig(
        target=bundle.target,
        preprocess=pp,
        optimize=_opt_from_ns(ns),
        debug_info=bool(ns.debug),
        target_cpu_caps=_cpu_caps_from_ns(ns, bundle),
    )
    drv = CompilerDriver()
    res = drv.compile_unit(SourceInput(ns.source), config=cfg, vfs=bundle.build_vfs())
    out_path = ns.output or (os.path.splitext(ns.source)[0] + '.o')
    with open(out_path, 'wb') as f:
        f.write(res.object_bytes)
    return 0


def _cmd_build(ns: argparse.Namespace) -> int:
    bundle = _load_bundle_or_default(ns.bundle, ns.target)
    pp = dc.replace(
        bundle.preprocess,
        include_dirs=(*bundle.preprocess.include_dirs, *ns.include_dir),
        defines=(*bundle.preprocess.defines, *(_parse_define(d) for d in ns.define)),
    )
    base_link = bundle.effective_link
    out_kind = OutputKind(ns.output_kind) if ns.output_kind else base_link.output_kind
    compile_cfg = CompileConfig(
        target=bundle.target,
        preprocess=pp,
        optimize=_opt_from_ns(ns),
        debug_info=bool(ns.debug),
        pic=out_kind is OutputKind.SHARED_LIB,
        target_cpu_caps=_cpu_caps_from_ns(ns, bundle),
    )
    if out_kind in (OutputKind.SHARED_LIB, OutputKind.STATIC_ARCHIVE):
        crt = CrtMode.NONE
    else:
        crt = CrtMode(ns.crt) if ns.crt else base_link.crt_mode
    libs = () if crt is CrtMode.BUILTIN_SYSCALL else tuple(dict.fromkeys([*base_link.libraries, *ns.lib]))
    link_cfg = dc.replace(
        base_link,
        output_kind=out_kind,
        library_dirs=tuple(dict.fromkeys([*base_link.library_dirs, *ns.lib_dir])),
        libraries=libs,
        crt_mode=crt,
        soname=ns.soname or base_link.soname,
        allow_undefined=bool(ns.allow_undefined or base_link.allow_undefined),
    )
    drv = CompilerDriver()
    sources = [SourceInput(p) for p in ns.sources]
    _, linked = drv.build_executable(
        sources,
        compile_config=compile_cfg,
        link_config=link_cfg,
        vfs=bundle.build_vfs(),
    )
    with open(ns.output, 'wb') as f:
        f.write(linked.data)
    if out_kind in (OutputKind.EXECUTABLE, OutputKind.SHARED_LIB):
        os.chmod(ns.output, os.stat(ns.output).st_mode | stat.S_IXUSR)
    return 0


def _cmd_link(ns: argparse.Namespace) -> int:
    bundle = _load_bundle_or_default(ns.bundle, ns.target)
    base_link = bundle.effective_link
    out_kind = OutputKind(ns.output_kind) if ns.output_kind else base_link.output_kind
    if out_kind in (OutputKind.SHARED_LIB, OutputKind.STATIC_ARCHIVE):
        crt = CrtMode.NONE
    else:
        crt = CrtMode(ns.crt) if ns.crt else base_link.crt_mode
    libs = () if crt is CrtMode.BUILTIN_SYSCALL else tuple(dict.fromkeys([*base_link.libraries, *ns.lib]))
    link_cfg = dc.replace(
        base_link,
        output_kind=out_kind,
        library_dirs=tuple(dict.fromkeys([*base_link.library_dirs, *ns.lib_dir])),
        libraries=libs,
        crt_mode=crt,
        soname=ns.soname or base_link.soname,
        allow_undefined=bool(ns.allow_undefined or base_link.allow_undefined),
    )
    vfs = bundle.build_vfs()
    inputs = [LinkInput(name=p, raw_bytes=vfs.read_bytes(p)) for p in ns.objects]
    drv = CompilerDriver()
    linked = drv.link_units(inputs, config=link_cfg, vfs=vfs)
    with open(ns.output, 'wb') as f:
        f.write(linked.data)
    if out_kind in (OutputKind.EXECUTABLE, OutputKind.SHARED_LIB):
        os.chmod(ns.output, os.stat(ns.output).st_mode | stat.S_IXUSR)
    return 0


def _add_common_compile_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument('--bundle', help='Path to a PlatformBundle (.json or .zip)')
    ap.add_argument('--target', help='Target triple (amd64-linux, arm64-linux, amd64-darwin, arm64-darwin)')
    ap.add_argument('--include-dir', action='append', default=[], help='Additional include directory')
    ap.add_argument('--define', action='append', default=[], help='Macro definition NAME or NAME=VALUE')
    ap.add_argument('--opt-level', type=int, default=1, help='IR optimization level (0 or 1)')
    ap.add_argument('--vectorize', action='store_true', help='Enable QBE loop auto-vectorization')
    ap.add_argument(
        '--vectorize-fast-math',
        action='store_true',
        help='Allow reassociating FP reductions during auto-vectorization',
    )
    ap.add_argument(
        '--cpu-caps',
        default=None,
        help='Target CPU capabilities spec (e.g. baseline, host, popcnt, avx2, popcnt+avx2)',
    )
    ap.add_argument('-g', '--debug', action='store_true', help='Emit DWARF v4 .debug_line debug info')


def main(argv: ta.Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog='python -m paal.tools.c',
        description='Pure-Python C compiler & linker on paal.qbe/asm',
    )
    sub = ap.add_subparsers(dest='cmd', required=True)

    p_probe = sub.add_parser('probe', help='Probe host toolchain once to produce a PlatformBundle JSON/zip')
    p_probe.add_argument('--cc', default='cc', help='Host compiler binary to query for search paths')
    p_probe.add_argument('--target', help='Target spec name')
    p_probe.add_argument('--name', help='Bundle name')
    p_probe.add_argument('-o', '--output', help='Output .json or .zip path (default: stdout JSON)')
    p_probe.set_defaults(func=_cmd_probe)

    p_ir = sub.add_parser('dump-ir', help='Compile C source to mid-level C-IR and print it')
    _add_common_compile_args(p_ir)
    p_ir.add_argument('source')
    p_ir.set_defaults(func=_cmd_dump_ir)

    p_qbe = sub.add_parser('dump-qbe', help='Compile C source to QBE IL (or --asm text) and print it')
    _add_common_compile_args(p_qbe)
    p_qbe.add_argument('--asm', action='store_true', help='Print assembly text instead of QBE IL')
    p_qbe.add_argument('source')
    p_qbe.set_defaults(func=_cmd_dump_qbe)

    p_comp = sub.add_parser('compile', help='Compile one C translation unit to a relocatable .o object')
    _add_common_compile_args(p_comp)
    p_comp.add_argument('-o', '--output', help='Output .o path')
    p_comp.add_argument('source')
    p_comp.set_defaults(func=_cmd_compile)

    p_build = sub.add_parser('build', help='Compile and pure-Python-link C files into an executable/shared lib/archive')
    _add_common_compile_args(p_build)
    p_build.add_argument(
        '--output-kind',
        choices=[k.value for k in (OutputKind.EXECUTABLE, OutputKind.SHARED_LIB, OutputKind.STATIC_ARCHIVE)],
        help='Output artifact kind (default: executable)',
    )
    p_build.add_argument('--soname', help='SONAME / install_name for shared libraries')
    p_build.add_argument('--allow-undefined', action='store_true', help='Allow unresolved symbols in shared libs')
    p_build.add_argument('--lib-dir', action='append', default=[], help='Additional library search directory')
    p_build.add_argument('--lib', action='append', default=[], help='Additional shared library name (e.g. m)')
    p_build.add_argument('--crt', choices=[m.value for m in CrtMode], help='CRT startup mode')
    p_build.add_argument('-o', '--output', required=True, help='Output path')
    p_build.add_argument('sources', nargs='+')
    p_build.set_defaults(func=_cmd_build)

    p_link = sub.add_parser('link', help='Pure-Python-link existing .o/.a inputs into an executable/shared lib/archive')
    p_link.add_argument('--bundle', help='Path to a PlatformBundle (.json or .zip)')
    p_link.add_argument('--target', help='Target spec name')
    p_link.add_argument(
        '--output-kind',
        choices=[k.value for k in (OutputKind.EXECUTABLE, OutputKind.SHARED_LIB, OutputKind.STATIC_ARCHIVE)],
        help='Output artifact kind (default: executable)',
    )
    p_link.add_argument('--soname', help='SONAME / install_name for shared libraries')
    p_link.add_argument('--allow-undefined', action='store_true', help='Allow unresolved symbols in shared libs')
    p_link.add_argument('--lib-dir', action='append', default=[], help='Additional library search directory')
    p_link.add_argument('--lib', action='append', default=[], help='Additional shared library name')
    p_link.add_argument('--crt', choices=[m.value for m in CrtMode], help='CRT startup mode')
    p_link.add_argument('-o', '--output', required=True, help='Output path')
    p_link.add_argument('objects', nargs='+')
    p_link.set_defaults(func=_cmd_link)

    ns = ap.parse_args(argv)
    try:
        return int(ns.func(ns))
    except CCompilerError as e:
        sys.stderr.write(f'paal.tools.c error: {e}\n')
        return 1


def _main() -> None:
    sys.exit(main())


if __name__ == '__main__':
    _main()
