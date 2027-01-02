"""
CLI entry point (`python -m x.llpy2.cimport`) for generating fingerprinted `.abi.json` snapshots and `.pyi` stubs
from C headers, and verifying snapshot fingerprints against the host runtime.
"""
import argparse
import sys
import typing as ta
from pathlib import Path

from paal.tools.c.configs import PreprocessConfig
from paal.tools.c.probe import HostToolchainProber
from paal.tools.c.targets import parse_target
from paal.utils import dataclasses as dc

from .importer import CHeaderImporter
from .module import CHeaderModule


##


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog='python -m x.llpy2.cimport',
        description='Introspect C headers into fingerprinted .abi.json snapshots and .pyi stubs.',
    )
    p.add_argument('--verify', type=Path, help='Verify an existing .abi.json snapshot against the current runtime.')
    p.add_argument('--header', type=Path, help='Path to a C header file to introspect.')
    p.add_argument('--source', type=str, help='Inline C header snippet (e.g. "#include <stdint.h>").')
    p.add_argument('--include', action='append', default=[], help='Extra -I include directory (repeatable).')
    p.add_argument('--define', action='append', default=[], help='Preprocessor macro NAME or NAME=VAL (repeatable).')
    p.add_argument('--target', type=str, default=None, help='Target triple (default: host target).')
    p.add_argument('--struct', action='append', default=[], help='Struct/typedef name to include (repeatable).')
    p.add_argument('--func', action='append', default=[], help='Function name to include (repeatable).')
    p.add_argument('--macro', action='append', default=[], help='Integer #define macro name to probe (repeatable).')
    p.add_argument('--stamp-python', action='store_true', help='Stamp Python runtime ABI fields into the fingerprint.')
    p.add_argument('--out-json', type=Path, help='Write pruned .abi.json snapshot to this path.')
    p.add_argument('--out-pyi', type=Path, help='Write generated .pyi stub to this path.')
    p.add_argument('--indent', type=int, default=2, help='JSON indentation (default: 2; 0 for compact).')
    return p


def main(argv: ta.Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.verify is not None:
        CHeaderModule.from_json(args.verify.read_text(), verify_fingerprint=True)
        print(f'OK: verified {args.verify}')
        return 0

    if args.header is not None:
        src = args.header.read_text()
        filename = str(args.header)
    elif args.source is not None:
        src = args.source
        filename = '<cli.h>'
    else:
        print('error: provide --header, --source, or --verify', file=sys.stderr)
        return 2

    bundle = HostToolchainProber().probe()
    target = parse_target(args.target) if args.target else bundle.target

    defines: dict[str, str] = dict(bundle.preprocess.defines)
    for d in args.define:
        if '=' in d:
            k, v = d.split('=', 1)
            defines[k] = v
        else:
            defines[d] = '1'

    pp_cfg: PreprocessConfig = dc.replace(
        bundle.preprocess,
        include_dirs=(*args.include, *bundle.preprocess.include_dirs),
        defines=tuple(defines.items()),
    )

    hdr = CHeaderImporter().load_header(
        src,
        target=target,
        preprocess=pp_cfg,
        vfs=bundle.build_vfs(),
        filename=filename,
        const_macros=tuple(args.macro),
    )

    sel_structs: tuple[str, ...] | None = tuple(args.struct) if args.struct else None
    sel_funcs: tuple[str, ...] | None = tuple(args.func) if args.func else None
    sel_consts: tuple[str, ...] | None = tuple(args.macro) if args.macro else None

    fp = hdr.build_fingerprint(
        include_python=bool(args.stamp_python),
        check_structs=sel_structs or (),
    )

    if args.out_json is not None:
        indent = args.indent if args.indent > 0 else None
        args.out_json.write_text(hdr.to_json(
            structs=sel_structs,
            functions=sel_funcs,
            constants=sel_consts,
            fingerprint=fp,
            indent=indent,
        ))

    if args.out_pyi is not None:
        args.out_pyi.write_text(hdr.emit_pyi(
            structs=sel_structs or (),
            functions=sel_funcs or (),
            constants=sel_consts or (),
        ))

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
