"""CLI entrypoint for `paal.hir.matching` (`python -m paal.hir.matching.cli gen ...`)."""
import argparse
import typing as ta

from ..pregen import generate_matchers


##


def _cmd_gen(ns: argparse.Namespace) -> int:
    paths: list[str] = ns.paths or ['paal/hir']
    results = generate_matchers(
        paths,
        dry_run=ns.dry_run,
        print_code=ns.print_code,
    )
    for r in results:
        print(f'[{r.status}] {r.out_path} ({r.matcher_name}: {r.num_rules} rules, {r.num_roots} roots)')
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='python -m paal.hir.matching.cli')
    sub = parser.add_subparsers(dest='command', required=True)

    p_gen = sub.add_parser('gen', help='Generate pregen _matchers_<mod>.py files for define_matcher() declarations.')
    p_gen.add_argument('paths', nargs='*', help='Root directories to scan (default: paal/hir).')
    p_gen.add_argument('--dry-run', action='store_true', help='Compile and check without writing files.')
    p_gen.add_argument('--print', dest='print_code', action='store_true', help='Print generated source to stdout.')
    p_gen.set_defaults(func=_cmd_gen)

    return parser


def main(argv: ta.Sequence[str] | None = None) -> int:
    parser = build_parser()
    ns = parser.parse_args(argv)
    return int(ns.func(ns))
