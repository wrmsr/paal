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


##


_VALUE_OPTS = frozenset({'--threshold', '--compile-workers'})


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m paal',
        usage='%(prog)s [paal options] (-m MODULE | -c CODE | SCRIPT) [args ...]',
        description='Run a Python script, module, or command string with the paal JIT installed.',
    )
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
        default=False,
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
        '--threshold',
        type=int,
        default=10,
        help='call count threshold before compiling (default: 10)',
    )
    parser.add_argument(
        '--compile-workers',
        type=int,
        default=0,
        help='background compile worker processes (default: 0)',
    )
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


def _split_argv(
        argv: ta.Sequence[str],
) -> tuple[list[str], str | None, str | None, list[str]]:
    """
    Split `argv` into `(paal_opts, target_kind, target_value, target_args)` without consuming options that belong to
    the target script, `-m` module, or `-c` command.
    """

    paal_opts: list[str] = []
    i = 0
    n = len(argv)
    while i < n:
        arg = argv[i]
        if arg == '--':
            rest = list(argv[i + 1:])
            if not rest:
                return paal_opts, None, None, []
            return paal_opts, 'script', rest[0], rest[1:]
        if arg in ('-m', '-c'):
            kind = 'module' if arg == '-m' else 'command'
            if i + 1 >= n:
                return [*paal_opts, arg], None, None, []
            return paal_opts, kind, argv[i + 1], list(argv[i + 2:])
        if arg.startswith('-m') and len(arg) > 2:
            return paal_opts, 'module', arg[2:], list(argv[i + 1:])
        if arg.startswith('-c') and len(arg) > 2:
            return paal_opts, 'command', arg[2:], list(argv[i + 1:])
        if arg.startswith('-') and arg != '-':
            paal_opts.append(arg)
            if arg in _VALUE_OPTS and i + 1 < n:
                paal_opts.append(argv[i + 1])
                i += 2
            else:
                i += 1
            continue
        return paal_opts, 'script', arg, list(argv[i + 1:])
    return paal_opts, None, None, []


def _run_command(source: str, target_args: list[str]) -> None:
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


def _run_script(script: str, target_args: list[str]) -> None:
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


def _run_module(module: str, target_args: list[str]) -> None:
    sys.argv = [module, *target_args]
    runpy.run_module(module, run_name='__main__', alter_sys=True)


def main(argv: ta.Sequence[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    parser = _build_parser()
    paal_opts, target_kind, target_value, target_args = _split_argv(raw)
    args = parser.parse_args(paal_opts)

    if target_kind is None or target_value is None:
        parser.error('a target is required: SCRIPT, -m MODULE, or -c CODE')

    engine = args.engine or 'hir'
    if args.hookless and engine != 'hir':
        parser.error('--hookless is only supported with --hir')
    if args.direct_entries and engine != 'hir':
        parser.error('--direct-entries is only supported with --hir')

    prev_argv = sys.argv[:]
    api.install(
        engine=engine,
        hookless=True if args.hookless else None,
        direct_entries=args.direct_entries,
        threshold=args.threshold,
        compile_workers=args.compile_workers,
    )
    try:
        if target_kind == 'script':
            _run_script(target_value, target_args)
        elif target_kind == 'module':
            _run_module(target_value, target_args)
        elif target_kind == 'command':
            _run_command(target_value, target_args)
        else:
            raise AssertionError(f'unexpected target kind: {target_kind!r}')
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
