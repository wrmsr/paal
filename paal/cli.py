"""
`python -m paal` relauncher CLI (`runpy`-style).

Usage:
    python -m paal [paal options] script.py [args ...]
    python -m paal [paal options] -m module [args ...]
    python -m paal [paal options] -c "code" [args ...]
"""
import argparse
import builtins
import os
import runpy
import sys
import types
import typing as ta

from . import api
from .config import SELF_ACCEL_MODES
from .config import CodeReclaimConfig
from .config import DebugConfig
from .config import InstallConfig
from .config import SelfAccelMode
from .config import VaultConfig
from .config import is_installed_release
from .config import normalize_self_accel
from .engines import DEFAULT_ENGINE
from .utils import dataclasses as dc


TargetKind: ta.TypeAlias = ta.Literal['script', 'module', 'command']


##


_ROOT_PKG = __name__.partition('.')[0]

_VALUE_OPTS = frozenset({
    '--memory-model',
    '--threshold',
    '--compile-workers',
    '--self-packages',
    '--max-code-bytes',
    '--vault-dir',
    '--vault-shared-dir',
    '--vault-preload-modules',
    '--vault-preload-workers',
})


@dc.dataclass(frozen=True, kw_only=True)
class Target:
    kind: TargetKind
    value: str
    args: tuple[str, ...] = ()


@dc.dataclass(frozen=True, kw_only=True)
class ParsedArgs:
    config: InstallConfig
    target: Target


def _add_config_args(parser: argparse.ArgumentParser) -> None:
    eng_group = parser.add_mutually_exclusive_group()
    eng_group.add_argument(
        '--hir',
        dest='engine',
        action='store_const',
        const='hir',
        help='use the hir engine (default)',
    )
    eng_group.add_argument(
        '--rote',
        dest='engine',
        action='store_const',
        const='rote',
        help='use the rote engine',
    )
    parser.add_argument(
        '--hookless',
        action='store_true',
        default=None,
        help='install without an eval-frame hook (only supported with --hir)',
    )
    parser.add_argument(
        '--direct-entries',
        dest='direct_entries',
        action=argparse.BooleanOptionalAction,
        default=None,
        help='enable/disable direct native entries (only supported with --hir)',
    )
    parser.add_argument(
        '--memory-model',
        dest='memory_model',
        choices=('strict', 'relaxed'),
        default=None,
        help=(
            'cross-object memory visibility model for HIR optimizations '
            f'(default: {api.DEFAULT_MEMORY_MODEL})'
        ),
    )
    parser.add_argument(
        '--threshold',
        type=int,
        default=None,
        help=f'call count threshold before compiling (default: {api.DEFAULT_THRESHOLD})',
    )
    parser.add_argument(
        '--compile-workers',
        type=int,
        default=None,
        help=f'background compile worker processes (default: {api.DEFAULT_COMPILE_WORKERS})',
    )
    parser.add_argument(
        '--self-accel',
        nargs='?',
        const='dynamic',
        choices=SELF_ACCEL_MODES,
        default=None,
        help=(
            'compiler self-acceleration mode: off, prepack (baked vault prepack only), '
            'or dynamic (live self-compilation; bare --self-accel selects dynamic)'
        ),
    )
    parser.add_argument(
        '--self-packages',
        default=None,
        help=(
            'comma-separated compiler subpackages eligible for self-acceleration '
            f'(default: {",".join(api.DEFAULT_SELF_PACKAGES)}; e.g. qbe,asm,cpy,mir,hir.vault)'
        ),
    )
    parser.add_argument(
        '--debug-sync',
        action='store_true',
        default=False,
        help='compile synchronously on the calling thread with zero background threads',
    )
    parser.add_argument(
        '--debug-raise-on-error',
        action='store_true',
        default=False,
        help='propagate internal compiler exceptions instead of swallowing them',
    )
    parser.add_argument(
        '--debug-compile-under-monitoring',
        action='store_true',
        default=False,
        help='allow compiling functions while a debugger or profiler is active',
    )
    parser.add_argument(
        '--debug-run-under-monitoring',
        action='store_true',
        default=False,
        help='allow running compiled code while a debugger or profiler is active',
    )
    parser.add_argument(
        '--reclaim-code',
        dest='reclaim_code',
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            'enable/disable background zero-STW reclamation of retired compiled code '
            '(default: off unless --max-code-bytes > 0)'
        ),
    )
    parser.add_argument(
        '--max-code-bytes',
        type=int,
        default=None,
        help=f'opt-in executable code cache budget in bytes (0 = unlimited, default: {api.DEFAULT_MAX_CODE_BYTES})',
    )
    parser.add_argument(
        '--vault',
        dest='vault',
        action=argparse.BooleanOptionalAction,
        default=None,
        help='enable/disable persistent HIR disk code cache in __pycache__/__paal__ (default: off)',
    )
    parser.add_argument(
        '--vault-dir',
        default=None,
        help='explicit vault cache directory (implies --vault; default uses per-root-package __pycache__/__paal__)',
    )
    parser.add_argument(
        '--vault-shared-dir',
        default=None,
        help=(
            'opt-in shared user/system vault cache directory layered with __pycache__ '
            'and bundled packs (implies --vault)'
        ),
    )
    parser.add_argument(
        '--vault-shared-read-only',
        action='store_true',
        default=False,
        help='treat --vault-shared-dir as read-only and write new packs to local __pycache__ (implies --vault)',
    )
    parser.add_argument(
        '--vault-bundled',
        dest='vault_bundled',
        action=argparse.BooleanOptionalAction,
        default=None,
        help='enable/disable loading wheel-bundled read-only vault packs (default: enabled when --vault is active)',
    )
    parser.add_argument(
        '--vault-read-only',
        dest='vault_read_only',
        action=argparse.BooleanOptionalAction,
        default=None,
        help='load from vault without writing new packs (implies --vault)',
    )
    parser.add_argument(
        '--vault-no-compact',
        action='store_true',
        default=False,
        help='disable automatic background compaction of vault packfiles',
    )
    parser.add_argument(
        '--vault-reloc-worker',
        dest='vault_reloc_worker',
        action=argparse.BooleanOptionalAction,
        default=None,
        help='offload relocatable and fallback backend compiles to isolated worker subprocesses (implies --vault)',
    )
    parser.add_argument(
        '--vault-worker-preload',
        dest='vault_worker_preload',
        action=argparse.BooleanOptionalAction,
        default=None,
        help='preload cached/bundled compiler backend code inside reloc worker subprocesses (implies --vault)',
    )
    parser.add_argument(
        '--vault-lazy-compiler',
        dest='vault_lazy_compiler',
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            'defer importing/warming compiler packages until first vault cache miss '
            '(default: enabled with --vault-reloc-worker; implies --vault)'
        ),
    )
    parser.add_argument(
        '--vault-preload-self',
        action='store_true',
        default=False,
        help='eagerly bootstrap vault itself and preload compiler packages on install (implies --vault)',
    )
    parser.add_argument(
        '--vault-adaptive-self',
        action='store_true',
        default=False,
        help='keep compiling compiler code after --vault-preload-self loads a compiler artifact',
    )
    parser.add_argument(
        '--vault-preload-modules',
        default=None,
        help='comma-separated module prefixes to preload from vault on install (implies --vault)',
    )
    parser.add_argument(
        '--vault-preload-workers',
        type=int,
        default=None,
        help='number of free-threaded workers for vault preload (default: 1, implies --vault)',
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f'python -m {_ROOT_PKG}',
        usage='%(prog)s [options] (-m MODULE | -c CODE | SCRIPT) [args ...]',
        description='Run a Python script, module, or command string with the JIT installed.',
    )
    _add_config_args(parser)
    parser.add_argument(
        '-m',
        dest='module',
        metavar='MODULE',
        help='run library module as a script',
    )
    parser.add_argument(
        '-c',
        dest='command',
        metavar='CODE',
        help='program passed in as string',
    )
    return parser


def _config_from_namespace(args: argparse.Namespace) -> InstallConfig:
    debug: DebugConfig | None = None
    if (
        args.debug_sync or
        args.debug_raise_on_error or
        args.debug_compile_under_monitoring or
        args.debug_run_under_monitoring
    ):
        debug = DebugConfig(
            sync=bool(args.debug_sync),
            raise_on_error=bool(args.debug_raise_on_error),
            compile_under_monitoring=bool(args.debug_compile_under_monitoring),
            run_under_monitoring=bool(args.debug_run_under_monitoring),
        )
    reclaim: CodeReclaimConfig | None = None
    if args.reclaim_code is not None or args.max_code_bytes is not None:
        reclaim = CodeReclaimConfig(
            enabled=args.reclaim_code,
            max_code_bytes=args.max_code_bytes,
        )
    self_packages: tuple[str, ...] | None = None
    if args.self_packages is not None:
        self_packages = tuple(p.strip() for p in args.self_packages.split(',') if p.strip())

    vault_preload_modules: tuple[str, ...] = ()
    if args.vault_preload_modules is not None:
        vault_preload_modules = tuple(p.strip() for p in args.vault_preload_modules.split(',') if p.strip())

    vault_implied = bool(
        args.vault_dir is not None or
        args.vault_shared_dir is not None or
        args.vault_shared_read_only or
        args.vault_bundled is not None or
        args.vault_read_only is not None or
        args.vault_no_compact or
        args.vault_reloc_worker is not None or
        args.vault_worker_preload is not None or
        args.vault_lazy_compiler is not None or
        args.vault_preload_self or
        args.vault_adaptive_self or
        args.vault_preload_modules is not None or
        args.vault_preload_workers is not None,
    )
    vault: VaultConfig | None = None
    if args.vault is not None or vault_implied:
        vault_enabled = bool(args.vault) if args.vault is not None else vault_implied
        default_reloc_worker = is_installed_release()
        vault = VaultConfig(
            enabled=vault_enabled,
            cache_dir=args.vault_dir,
            shared_cache_dir=args.vault_shared_dir,
            shared_cache_read_only=bool(args.vault_shared_read_only),
            use_bundled=True if args.vault_bundled is None else bool(args.vault_bundled),
            read_only=False if args.vault_read_only is None else bool(args.vault_read_only),
            auto_compact=not bool(args.vault_no_compact),
            use_reloc_worker=(
                default_reloc_worker if args.vault_reloc_worker is None else bool(args.vault_reloc_worker)
            ),
            worker_preload_cache=bool(args.vault_worker_preload),
            lazy_compiler=args.vault_lazy_compiler,
            preload_self=bool(args.vault_preload_self),
            adaptive_self=bool(args.vault_adaptive_self),
            preload_modules=vault_preload_modules,
            preload_workers=args.vault_preload_workers if args.vault_preload_workers is not None else 1,
        )
    return InstallConfig(
        engine=args.engine,
        hookless=args.hookless,
        direct_entries=args.direct_entries,
        memory_model=args.memory_model,
        threshold=args.threshold,
        compile_workers=args.compile_workers,
        self_accel=args.self_accel,
        self_packages=self_packages,
        reclaim=reclaim,
        debug=debug,
        vault=vault,
    )


def _validate_config(cfg: InstallConfig, parser: argparse.ArgumentParser) -> InstallConfig:
    engine = cfg.engine or DEFAULT_ENGINE
    if cfg.hookless and engine != 'hir':
        parser.error('--hookless is only supported with --hir')
    if cfg.direct_entries and engine != 'hir':
        parser.error('--direct-entries is only supported with --hir')
    if cfg.memory_model == 'relaxed' and engine != 'hir':
        parser.error('--memory-model=relaxed is only supported with --hir')
    sa_mode: SelfAccelMode | None = normalize_self_accel(cfg.self_accel) if cfg.self_accel is not None else None
    if sa_mode is not None and sa_mode != 'off' and engine != 'hir':
        parser.error('--self-accel is only supported with --hir')
    if sa_mode == 'prepack' and cfg.vault is not None and not cfg.vault.enabled:
        parser.error('--self-accel=prepack requires vault to be enabled')
    if sa_mode == 'prepack' and cfg.vault is not None and cfg.vault.adaptive_self:
        parser.error('--vault-adaptive-self requires --self-accel=dynamic')
    if cfg.self_packages is not None:
        if engine != 'hir':
            parser.error('--self-packages is only supported with --hir')
        try:
            norm_pkgs = api._normalize_self_packages(cfg.self_packages)  # noqa: SLF001
        except (TypeError, ValueError) as exc:
            parser.error(f'--self-packages: {exc}')
        if norm_pkgs != cfg.self_packages:
            cfg = dc.replace(cfg, self_packages=norm_pkgs)
    if cfg.vault is not None and cfg.vault.enabled:
        if engine != 'hir':
            parser.error('--vault is only supported with --hir')
        if cfg.vault.preload_workers < 1:
            parser.error('--vault-preload-workers must be >= 1')
    if cfg.reclaim is not None:
        if (
                cfg.reclaim.enabled is False and
                cfg.reclaim.max_code_bytes is not None and
                cfg.reclaim.max_code_bytes > 0
        ):
            parser.error('--max-code-bytes > 0 requires --reclaim-code')
        effective_reclaim = (
            bool(cfg.reclaim.enabled)
            if cfg.reclaim.enabled is not None
            else bool(cfg.reclaim.max_code_bytes is not None and cfg.reclaim.max_code_bytes > 0)
        )
        if effective_reclaim and cfg.debug is not None and cfg.debug.sync:
            parser.error('--reclaim-code / --max-code-bytes is not supported with --debug-sync')
    if sa_mode is not None and sa_mode != 'off' and cfg.debug is not None and cfg.debug.sync:
        parser.error('--self-accel is not supported with --debug-sync')
    return cfg


def parse_config_args(
        argv: ta.Sequence[str],
        parser: argparse.ArgumentParser | None = None,
) -> InstallConfig:
    if parser is None:
        parser = _build_parser()
    args = parser.parse_args(argv)
    cfg = _config_from_namespace(args)
    return _validate_config(cfg, parser)


def _split_argv(argv: ta.Sequence[str]) -> tuple[list[str], Target | None]:
    """
    Split `argv` into `(paal_opts, target)` without consuming options that belong to the target script, `-m` module, or
    `-c` command.
    """

    paal_opts: list[str] = []
    i = 0
    n = len(argv)
    while i < n:
        arg = argv[i]
        if arg == '--':
            rest = argv[i + 1:]
            if not rest:
                return paal_opts, None
            return paal_opts, Target(kind='script', value=rest[0], args=tuple(rest[1:]))
        if arg in ('-m', '-c'):
            kind: TargetKind = 'module' if arg == '-m' else 'command'
            if i + 1 >= n:
                return [*paal_opts, arg], None
            return paal_opts, Target(kind=kind, value=argv[i + 1], args=tuple(argv[i + 2:]))
        if arg.startswith('-m') and len(arg) > 2:
            return paal_opts, Target(kind='module', value=arg[2:], args=tuple(argv[i + 1:]))
        if arg.startswith('-c') and len(arg) > 2:
            return paal_opts, Target(kind='command', value=arg[2:], args=tuple(argv[i + 1:]))
        if arg.startswith('-') and arg != '-':
            paal_opts.append(arg)
            if arg in _VALUE_OPTS and i + 1 < n:
                paal_opts.append(argv[i + 1])
                i += 2
            elif arg == '--self-accel' and i + 1 < n and argv[i + 1] in SELF_ACCEL_MODES:
                paal_opts.append(argv[i + 1])
                i += 2
            else:
                i += 1
            continue
        return paal_opts, Target(kind='script', value=arg, args=tuple(argv[i + 1:]))
    return paal_opts, None


def parse_args(argv: ta.Sequence[str]) -> ParsedArgs:
    parser = _build_parser()
    paal_opts, target = _split_argv(argv)
    cfg = parse_config_args(paal_opts, parser)
    if target is None:
        parser.error('a target is required: SCRIPT, -m MODULE, or -c CODE')
    return ParsedArgs(config=cfg, target=target)


def _run_command(source: str, target_args: ta.Sequence[str]) -> None:
    sys.argv = ['-c', *target_args]
    mod = types.ModuleType('__main__')
    mod.__dict__.update(
        __name__='__main__',
        __package__=None,
        __loader__=None,
        __spec__=None,
        __builtins__=builtins,
    )
    prev_main = sys.modules.get('__main__')
    sys.modules['__main__'] = mod
    try:
        code = compile(source, '<string>', 'exec')
        exec(code, mod.__dict__)
    finally:
        if prev_main is not None:
            sys.modules['__main__'] = prev_main


def _run_script(script: str, target_args: ta.Sequence[str]) -> None:
    script_dir = os.path.dirname(os.path.abspath(script))
    prev_path0: tuple[bool, str] = (bool(sys.path), sys.path[0] if sys.path else '')
    if sys.path:
        sys.path[0] = script_dir
    else:
        sys.path.insert(0, script_dir)
    sys.argv = [script, *target_args]
    try:
        runpy.run_path(script, run_name='__main__')
    finally:
        if prev_path0[0]:
            sys.path[0] = prev_path0[1]
        elif sys.path and sys.path[0] == script_dir:
            sys.path.pop(0)


def _run_module(module: str, target_args: ta.Sequence[str]) -> None:
    sys.argv = [module, *target_args]
    runpy.run_module(module, run_name='__main__', alter_sys=True)


def main(argv: ta.Sequence[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    parsed = parse_args(raw)

    prev_argv = sys.argv[:]
    if api.is_installed():
        api.shutdown()
    api.install_from_config(parsed.config)
    try:
        if parsed.target.kind == 'script':
            _run_script(parsed.target.value, parsed.target.args)
        elif parsed.target.kind == 'module':
            _run_module(parsed.target.value, parsed.target.args)
        elif parsed.target.kind == 'command':
            _run_command(parsed.target.value, parsed.target.args)
        else:
            raise ValueError(f'unexpected target kind: {parsed.target.kind!r}')
        return 0
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        print(code, file=sys.stderr)
        return 1
    finally:
        sys.argv = prev_argv
        api.shutdown()
