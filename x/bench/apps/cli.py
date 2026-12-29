"""Unified CLI for `x.bench.apps`: list, setup, check, warmup, paired, and summarize."""
import argparse
import json
import os
import subprocess
import sys
import typing as ta

from . import paired
from . import warmup
from .registry import get_app_spec
from .registry import list_app_specs
from .reporting import format_summary_table
from .reporting import summarize_paths
from .types import AppSpec
from .venvs import build_subprocess_env
from .venvs import default_venv_root
from .venvs import ensure_app_venv
from .venvs import find_repo_root
from .venvs import is_venv_ready


##


def _resolve_target_specs(names: ta.Sequence[str]) -> tuple[AppSpec, ...]:
    if not names:
        return list_app_specs()
    out: list[AppSpec] = []
    seen: set[str] = set()
    for raw in names:
        if raw in ('django', 'fastapi'):
            # Allow selecting by group during setup/check if exact alias isn't what's wanted?
            # `django` -> `django:portal`, `fastapi` -> `fastapi:asgi`; `django:all` / `fastapi:all` selects group.
            spec = get_app_spec(raw)
            if spec.name not in seen:
                seen.add(spec.name)
                out.append(spec)
        elif raw.endswith(':all'):
            group = raw[:-4]
            matched = [s for s in list_app_specs() if s.group == group]
            if not matched:
                raise KeyError(f'unknown app group: {group!r}')
            for spec in matched:
                if spec.name not in seen:
                    seen.add(spec.name)
                    out.append(spec)
        else:
            spec = get_app_spec(raw)
            if spec.name not in seen:
                seen.add(spec.name)
                out.append(spec)
    return tuple(out)


def _cmd_list(args: argparse.Namespace) -> int:
    venv_root = args.venv_root or default_venv_root()
    print(f'App benchmarks (venv root: {venv_root}):')
    for spec in list_app_specs():
        ready = is_venv_ready(spec, venv_root=venv_root)
        status = 'ready' if ready else 'needs setup'
        aliases = f' (aliases: {", ".join(spec.aliases)})' if spec.aliases else ''
        venv_label = f'venv:{spec.group}' if spec.requirements_package is not None else 'repo-venv'
        print(f'  {spec.name:16s} [{venv_label:12s} | {status:11s}] {spec.description}{aliases}')
    return 0


def _cmd_setup(args: argparse.Namespace) -> int:
    venv_root = args.venv_root or default_venv_root()
    specs = _resolve_target_specs(args.apps)
    done_groups: set[str] = set()
    for spec in specs:
        if spec.requirements_package is None or spec.group in done_groups:
            continue
        py = ensure_app_venv(
            spec,
            venv_root=venv_root,
            force=args.force,
            only_binary=not args.allow_source,
        )
        done_groups.add(spec.group)
        print(f'{spec.group}: ready ({py})')
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    repo_root = find_repo_root()
    venv_root = args.venv_root or default_venv_root(repo_root)
    specs = _resolve_target_specs(args.apps)
    for spec in specs:
        py = ensure_app_venv(spec, venv_root=venv_root) if args.auto_setup else (
            ensure_app_venv(spec, venv_root=venv_root)
            if is_venv_ready(spec, venv_root=venv_root)
            else None
        )
        if py is None:
            print(
                f'{spec.name}: venv not ready; run `./python -m x.bench.apps setup {spec.name}` first',
                file=sys.stderr,
            )
            return 2
        mod_name = f'{__package__}{spec.module}' if spec.module.startswith('.') else spec.module
        env = build_subprocess_env(
            repo_root=repo_root,
            hash_seed=args.hash_seed,
            no_proxy=spec.default_no_proxy,
        )
        proc = subprocess.run(
            [py, '-B', '-X', 'faulthandler', '-m', mod_name],
            env=env,
            check=False,
        )
        if proc.returncode != 0:
            return proc.returncode
    return 0


def _dispatch_in_app_venv(
        *,
        spec: AppSpec,
        module_name: str,
        forwarded_args: ta.Sequence[str],
        venv_root: str,
        repo_root: str,
        hash_seed: str,
        output_path: str | None,
        auto_setup: bool,
) -> int:
    if spec.requirements_package is not None and not is_venv_ready(spec, venv_root=venv_root):
        if not auto_setup:
            print(
                f'{spec.name}: isolated venv not initialized; run `./python -m x.bench.apps setup {spec.name}` '
                f'or pass --auto-setup',
                file=sys.stderr,
            )
            return 2
    py = ensure_app_venv(spec, venv_root=venv_root)
    env = build_subprocess_env(
        repo_root=repo_root,
        hash_seed=hash_seed,
        no_proxy=spec.default_no_proxy,
    )
    cmd = [py, '-B', '-X', 'faulthandler', '-m', module_name, *forwarded_args]
    if output_path is not None:
        out_dir = os.path.dirname(os.path.abspath(output_path))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as out_f:
            proc = subprocess.run(cmd, env=env, stdout=out_f, check=False)
        return proc.returncode
    proc = subprocess.run(cmd, env=env, check=False)
    return proc.returncode


def _cmd_warmup(args: argparse.Namespace) -> int:
    spec = get_app_spec(args.app)
    repo_root = find_repo_root()
    venv_root = args.venv_root or default_venv_root(repo_root)
    forwarded: list[str] = [spec.name, args.mode]
    if args.cache_dir is not None:
        forwarded.extend(['--cache-dir', args.cache_dir])
    if args.workers is not None:
        forwarded.extend(['--workers', str(args.workers)])
    if args.limit is not None:
        forwarded.extend(['--limit', str(args.limit)])
    forwarded.extend([
        '--idle', str(args.idle),
        '--base-seconds', str(args.base_seconds),
        '--window-seconds', str(args.window_seconds),
        '--threshold', str(args.threshold),
        '--engine', args.engine,
        '--memory-model', args.memory_model,
    ])
    if args.cpu_mask is not None:
        forwarded.extend(['--cpu-mask', args.cpu_mask])
    if args.preload_workers is not None:
        forwarded.extend(['--preload-workers', str(args.preload_workers)])
    for flag, attr in (
        ('--hookless', 'hookless'),
        ('--no-direct-entries', 'no_direct_entries'),
        ('--no-self-accel', 'no_self_accel'),
        ('--no-vault', 'no_vault'),
        ('--no-bundled', 'no_bundled'),
        ('--no-preload', 'no_preload'),
        ('--require-preload', 'require_preload'),
        ('--adaptive-self', 'adaptive_self'),
        ('--reloc-worker', 'reloc_worker'),
        ('--no-worker-preload', 'no_worker_preload'),
    ):
        if getattr(args, attr):
            forwarded.append(flag)
    if args.lazy_compiler is True:
        forwarded.append('--lazy-compiler')
    elif args.lazy_compiler is False:
        forwarded.append('--no-lazy-compiler')

    return _dispatch_in_app_venv(
        spec=spec,
        module_name=f'{__package__}.warmup',
        forwarded_args=forwarded,
        venv_root=venv_root,
        repo_root=repo_root,
        hash_seed=args.hash_seed,
        output_path=args.output,
        auto_setup=args.auto_setup,
    )


def _cmd_paired(args: argparse.Namespace) -> int:
    spec = get_app_spec(args.app)
    repo_root = find_repo_root()
    venv_root = args.venv_root or default_venv_root(repo_root)
    forwarded: list[str] = [spec.name]
    if args.cache_dir is not None:
        forwarded.extend(['--cache-dir', args.cache_dir])
    forwarded.extend([
        '--reps', str(args.reps),
        '--settle-window', str(args.settle_window),
        '--settle-streak', str(args.settle_streak),
        '--settle-timeout', str(args.settle_timeout),
        '--sample-seconds', str(args.sample_seconds),
        '--sample-period-us', str(args.sample_period_us),
        '--threshold', str(args.threshold),
        '--engine', args.engine,
        '--memory-model', args.memory_model,
    ])
    if args.window is not None:
        forwarded.extend(['--window', str(args.window)])
    if args.workers is not None:
        forwarded.extend(['--workers', str(args.workers)])
    if args.cpu_mask is not None:
        forwarded.extend(['--cpu-mask', args.cpu_mask])
    if args.preload_workers is not None:
        forwarded.extend(['--preload-workers', str(args.preload_workers)])
    for flag, attr in (
        ('--no-sampler', 'no_sampler'),
        ('--hookless', 'hookless'),
        ('--no-direct-entries', 'no_direct_entries'),
        ('--no-self-accel', 'no_self_accel'),
        ('--no-vault', 'no_vault'),
        ('--no-bundled', 'no_bundled'),
        ('--no-preload', 'no_preload'),
        ('--require-preload', 'require_preload'),
        ('--adaptive-self', 'adaptive_self'),
        ('--reloc-worker', 'reloc_worker'),
        ('--no-worker-preload', 'no_worker_preload'),
    ):
        if getattr(args, attr):
            forwarded.append(flag)
    if args.lazy_compiler is True:
        forwarded.append('--lazy-compiler')
    elif args.lazy_compiler is False:
        forwarded.append('--no-lazy-compiler')

    return _dispatch_in_app_venv(
        spec=spec,
        module_name=f'{__package__}.paired',
        forwarded_args=forwarded,
        venv_root=venv_root,
        repo_root=repo_root,
        hash_seed=args.hash_seed,
        output_path=args.output,
        auto_setup=args.auto_setup,
    )


def _cmd_summarize(args: argparse.Namespace) -> int:
    results = summarize_paths(args.paths, idle_streak=args.idle_streak)
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print(format_summary_table(results))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m x.bench.apps',
        description='Isolated application-level JIT benchmarks (Django, FastAPI, mixed).',
    )
    parser.add_argument('--venv-root', default=None, help='Root directory for isolated per-app virtualenvs.')
    parser.add_argument('--hash-seed', default='0', help='PYTHONHASHSEED passed to benchmark processes.')
    sub = parser.add_subparsers(dest='command', required=True)

    p_list = sub.add_parser('list', help='List registered application benchmarks and venv readiness.')
    p_list.set_defaults(handler=_cmd_list)

    p_setup = sub.add_parser('setup', help='Create or update isolated per-app virtualenvs.')
    p_setup.add_argument('apps', nargs='*', help='Apps to set up (default: all).')
    p_setup.add_argument('--force', action='store_true', default=False, help='Recreate existing virtualenvs.')
    p_setup.add_argument('--allow-source', action='store_true', default=False, help='Allow sdist builds.')
    p_setup.set_defaults(handler=_cmd_setup)

    p_check = sub.add_parser('check', help='Run standalone correctness self-checks for selected apps.')
    p_check.add_argument('apps', nargs='*', help='Apps to check (default: all).')
    p_check.add_argument('--auto-setup', action='store_true', default=False, help='Bootstrap missing venvs.')
    p_check.set_defaults(handler=_cmd_check)

    p_warm = sub.add_parser('warmup', help='Run uninterrupted foreground warmup trajectory (JSONL).')
    warmup.build_arg_parser(p_warm)
    p_warm.add_argument('-o', '--output', default=None, help='Write JSONL output to this file.')
    p_warm.add_argument('--auto-setup', action='store_true', default=False, help='Bootstrap missing venvs.')
    p_warm.set_defaults(handler=_cmd_warmup)

    p_pair = sub.add_parser('paired', help='Run alternating two-process paired steady-state timing (NDJSON).')
    paired.build_arg_parser(p_pair)
    p_pair.add_argument('-o', '--output', default=None, help='Write NDJSON output to this file.')
    p_pair.add_argument('--auto-setup', action='store_true', default=False, help='Bootstrap missing venvs.')
    p_pair.set_defaults(handler=_cmd_paired)

    p_sum = sub.add_parser('summarize', help='Summarize warmup JSONL and paired NDJSON files.')
    p_sum.add_argument('paths', nargs='+', help='Result directories or .jsonl/.ndjson files.')
    p_sum.add_argument('--json', action='store_true', default=False, help='Emit structured JSON instead of a table.')
    p_sum.add_argument('--idle-streak', type=int, default=12, help='Settled idle streak used in warmup runs.')
    p_sum.set_defaults(handler=_cmd_summarize)

    return parser


def main(argv: ta.Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.handler(args))


def _main() -> None:
    raise SystemExit(main())


if __name__ == '__main__':
    _main()
