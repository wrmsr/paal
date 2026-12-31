import argparse
import asyncio
import os.path
import typing as ta

from ...utils import inject as inj
from ...utils import logs
from ...utils.filecache import TextFileCache
from ...utils.srccaches import AstCache
from ...utils.srccaches import HeadersCache
from ...utils.srccaches import TokensCache
from ..imports import ImportAnalyzer
from .base import Precheck
from .base import PrecheckContext
from .caches import DirWalkCache
from .checks.blanklines import BlankLinesPrecheck
from .checks.git import GitBlacklistPrecheck
from .checks.imports import RootRelativeImportPrecheck
from .checks.imports import TransitiveImportPrecheck
from .checks.manifests import ManifestsPrecheck
from .checks.scripts import ScriptPrecheck
from .checks.unicode import UnicodePrecheck


log = logs.get_module_logger(globals())


##


def bind_main(
        ctx: PrecheckContext,
        pc_cfgs: ta.Iterable[Precheck.Config],
) -> inj.Elements:
    lst: list[inj.Elemental] = [
        inj.bind(ctx),

        inj.set_binder[Precheck](),

        inj.bind(AstCache, singleton=True),
        inj.bind(DirWalkCache, singleton=True),
        inj.bind(HeadersCache, singleton=True),
        inj.bind(ImportAnalyzer.Config(search_paths=ctx.src_roots)),
        inj.bind(ImportAnalyzer, singleton=True),
        inj.bind(TextFileCache, singleton=True),
        inj.bind(TokensCache, singleton=True),
    ]

    #

    for pc_cfg in pc_cfgs:
        lst.extend([
            inj.bind(pc_cfg),
            inj.bind(pc_cfg.configurable_cls, eager=True, singleton=True),
            inj.set_binder[Precheck]().bind(pc_cfg.configurable_cls),
        ])

    #

    return inj.as_elements(*lst)


def _check_cmd(args) -> None:
    if not os.path.isfile('pyproject.toml'):
        raise RuntimeError('must run in project root')

    ctx = PrecheckContext(
        src_roots=args.roots,
    )

    pc_cfgs: list[Precheck.Config] = [
        BlankLinesPrecheck.Config(),
        GitBlacklistPrecheck.Config(),
        ManifestsPrecheck.Config(),
        RootRelativeImportPrecheck.Config(),
        ScriptPrecheck.Config(),
        *([TransitiveImportPrecheck.Config()] if False else []),
        UnicodePrecheck.Config(),
    ]

    with inj.create_managed_injector(bind_main(
        ctx,
        pc_cfgs,
    )) as injector:
        async def run() -> list[Precheck.Violation]:
            vs: list[Precheck.Violation] = []

            pcs = sorted(
                injector[ta.AbstractSet[Precheck]],
                key=lambda pc: type(pc).__name__,
            )

            for pc in pcs:
                log.info('Running precheck: %s', type(pc).__name__)
                async for v in pc.run():
                    vs.append(v)
                    print('*** VIOLATION ***')
                    print(f'Seq: {len(vs)}')
                    print(f'Precheck: {v.pc}')
                    print(f'Message:')
                    print(v.msg.strip())
                    print()

            return vs

        vs = asyncio.run(run())

        if vs:
            print(f'{len(vs)} violations found')
            raise SystemExit(1)


##


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument('-v', '--verbose', action='store_true')

    subparsers = parser.add_subparsers()

    parser_check = subparsers.add_parser('check')
    parser_check.add_argument('roots', nargs='+')
    parser_check.set_defaults(func=_check_cmd)

    return parser


def _main(argv: ta.Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)

    logs.configure_standard_logging('DEBUG' if args.verbose else 'INFO')

    if not getattr(args, 'func', None):
        parser.print_help()
    else:
        args.func(args)


if __name__ == '__main__':
    _main()
