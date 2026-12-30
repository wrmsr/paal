"""CLI entrypoint for `paal.utils.dataclasses` (`python -m paal.utils.dataclasses.cli gen ...`)."""
import argparse
import sys
import typing as ta

from ..codegen.runner import CodegenOptions
from ..codegen.runner import run_codegen


##


def _cmd_gen(ns: argparse.Namespace) -> int:
    force_inproc: bool | None = None
    if ns.inproc:
        force_inproc = True
    elif ns.subproc:
        force_inproc = False

    paths: list[str] = ns.paths or ['paal']
    results = run_codegen(
        paths,
        CodegenOptions(
            dry_run=ns.dry_run,
            print_code=ns.print_code,
            debug=ns.debug,
            force_inproc=force_inproc,
            concurrency=ns.concurrency,
        ),
    )

    had_errors = False
    for r in results:
        print(f'[{r.status}] {r.out_path} ({r.num_classes} classes, {r.num_installers} installers)')
        for mod_name, tb in r.import_errors.items():
            had_errors = True
            print(f'ERROR importing {mod_name}:\n{tb}', file=sys.stderr)

    return 1 if had_errors else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='python -m paal.utils.dataclasses.cli')
    sub = parser.add_subparsers(dest='command', required=True)

    p_gen = sub.add_parser(
        'gen',
        help='Generate pregen _dataclasses.py modules for init_package()-configured packages.',
    )
    p_gen.add_argument('paths', nargs='*', help='Root directories to scan (default: paal).')
    p_gen.add_argument('--dry-run', action='store_true', help='Run discovery and compilation without writing files.')
    p_gen.add_argument('--print', dest='print_code', action='store_true', help='Print generated source to stdout.')
    p_gen.add_argument('--debug', action='store_true', help='Print per-dataclass debug output to stderr.')
    p_gen.add_argument('--concurrency', type=int, default=4, help='Max subprocess workers (default: 4, max: 8).')
    mode_grp = p_gen.add_mutually_exclusive_group()
    mode_grp.add_argument('--inproc', action='store_true', help='Force all packages to run in-process when possible.')
    mode_grp.add_argument('--subproc', action='store_true', help='Force all packages to run in isolated subprocesses.')
    p_gen.set_defaults(func=_cmd_gen)

    return parser


def main(argv: ta.Sequence[str] | None = None) -> int:
    parser = build_parser()
    ns = parser.parse_args(argv)
    return int(ns.func(ns))
