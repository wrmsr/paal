"""CLI entrypoint for `paal.utils.manifests` (`python -m paal.utils.manifests.cli gen|check ...`)."""
import argparse
import sys
import typing as ta

from ..building import build_package_manifests
from ..building import check_package_manifests
from ..errors import ManifestBuildError
from ..paths import root_package_name


##


def _cmd_gen(ns: argparse.Namespace) -> int:
    pkg_dir: str = ns.path or root_package_name()
    res = build_package_manifests(
        pkg_dir,
        write=not ns.dry_run,
        dry_run=ns.dry_run,
    )
    print(f'[{res.status}] {res.out_path} ({len(res.manifests)} manifests)')
    if ns.print_json:
        print(res.rendered, end='')
    return 0


def _cmd_check(ns: argparse.Namespace) -> int:
    pkg_dir: str = ns.path or root_package_name()
    try:
        res = check_package_manifests(pkg_dir)
    except ManifestBuildError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        return 1
    print(f'[ok] {res.out_path} ({len(res.manifests)} manifests)')
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='python -m paal.utils.manifests.cli')
    sub = parser.add_subparsers(dest='command', required=True)

    p_gen = sub.add_parser('gen', help='Generate `.manifests.json` from `@paal-manifest` directives.')
    p_gen.add_argument('path', nargs='?', help='Package directory to scan (default: enclosing root package).')
    p_gen.add_argument('--dry-run', action='store_true', help='Build manifests without writing `.manifests.json`.')
    p_gen.add_argument('--print', dest='print_json', action='store_true', help='Print rendered JSON to stdout.')
    p_gen.set_defaults(func=_cmd_gen)

    p_check = sub.add_parser('check', help='Verify `.manifests.json` is present and up-to-date.')
    p_check.add_argument('path', nargs='?', help='Package directory to check (default: enclosing root package).')
    p_check.set_defaults(func=_cmd_check)

    return parser


def main(argv: ta.Sequence[str] | None = None) -> int:
    parser = build_parser()
    ns = parser.parse_args(argv)
    return int(ns.func(ns))
