"""
Alternating two-process paired steady-state timing, call audit, and SIGPROF profiler (reproduces `paired.py`).

Keeps two separately warmed worker processes (`py` unhooked CPython and `jit` PAAL) pinned to the exact same
foreground vCPU(s), alternating which arm executes first across `reps` windows, followed by call-event auditing
(`sys.setprofile`), per-code settled deopt deltas, and native SIGPROF sampling.
"""
import argparse
import collections
import json
import os
import subprocess
import sys
import typing as ta

import paal
from paal import _rt
from paal.runtime import _RUNTIME as _PAAL_RT

from .cpu import format_cpu_mask
from .cpu import parse_cpu_mask
from .cpu import process_cpu
from .cpu import resolve_masks
from .cpu import set_affinity
from .cpu import thread_cpu
from .cpu import wall
from .registry import get_app_spec
from .registry import load_app_workloads
from .sampling import collect_compiled_code_objects
from .sampling import sample_workloads
from .types import EngineOptions
from .types import MemoryModel
from .types import PairedConfig
from .types import WorkloadUnit


##


def _emit(**row: ta.Any) -> None:
    print(json.dumps(row, separators=(',', ':'), default=str), flush=True)


def audit_call_events(units: ta.Sequence[WorkloadUnit]) -> dict[str, int]:
    """Count Python call/resume events by code object identity on one interpreted cycle."""

    counts: collections.Counter[int] = collections.Counter()

    def _profile(frame: ta.Any, event: str, arg: ta.Any) -> None:
        if event == 'call':
            counts[id(frame.f_code)] += 1

    sys.setprofile(_profile)
    try:
        for unit in units:
            unit.fn(unit.arg)
    finally:
        sys.setprofile(None)

    return {
        'code_ids': len(counts),
        'starts': sum(counts.values()),
        'seen_once': sum(1 for n in counts.values() if n == 1),
        'seen_le5': sum(1 for n in counts.values() if n <= 5),
        'top10': sum(n for _, n in counts.most_common(10)),
    }


def _run_window(
        units: ta.Sequence[WorkloadUnit],
        seconds: float,
) -> tuple[list[ta.Any], dict[str, ta.Any]]:
    times: list[list[float]] = [[] for _ in units]
    n = 0
    t0 = wall()
    c0 = process_cpu()
    f0 = thread_cpu()
    now = t0
    out: list[ta.Any] = []
    while now - t0 < seconds:
        out = []
        for idx, unit in enumerate(units):
            begin = wall()
            out.append(unit.fn(unit.arg))
            now = wall()
            if unit.inner_duration_attr is not None:
                dur = float(getattr(unit.fn, unit.inner_duration_attr))
            else:
                dur = now - begin
            times[idx].append(dur)
        n += 1
    return (
        out,
        {
            'dt': wall() - t0,
            'dc': process_cpu() - c0,
            'df': thread_cpu() - f0,
            'n': n,
            'per': [sum(series) / n for series in times],
        },
    )


def _close_units(units: ta.Sequence[WorkloadUnit]) -> None:
    for unit in units:
        if unit.close is not None:
            unit.close()


def run_worker(cfg: PairedConfig, *, arm_mode: ta.Literal['py', 'jit']) -> None:
    """Run one worker arm (`py` or `jit`), driven by line-oriented commands on stdin."""

    if sys._is_gil_enabled():  # noqa: SLF001
        raise RuntimeError('paal requires free-threaded CPython (--disable-gil)')

    is_jit = arm_mode == 'jit'
    spec = get_app_spec(cfg.app)
    full_mask, fg_mask, server_mask, worker_mask = resolve_masks(
        cfg.cpu_mask,
        uses_server_vcpu=spec.uses_server_vcpu,
    )
    if full_mask:
        set_affinity(full_mask)

    units = load_app_workloads(spec, server_mask=server_mask, restore_mask=full_mask)
    if fg_mask:
        set_affinity(fg_mask)

    installed = False
    try:
        expected = [unit.fn(unit.arg) for unit in units]
        for idx, unit in enumerate(units):
            if unit.check is not None:
                unit.check(expected[idx])

        for helper in (_run_window, run_worker, collect_compiled_code_objects, _emit):
            paal.disable_code(helper)

        eng_opts = cfg.engine
        if is_jit:
            if worker_mask:
                set_affinity(worker_mask)
            vault: paal.VaultConfig | None = None
            if eng_opts.use_vault:
                eff_preload_workers = (
                    eng_opts.preload_workers
                    if eng_opts.preload_workers is not None else
                    min(4, max(1, len(worker_mask) if worker_mask else eng_opts.compile_workers))
                )
                vault = paal.VaultConfig(
                    cache_dir=os.path.abspath(cfg.cache_dir) if cfg.cache_dir is not None else None,
                    use_bundled=eng_opts.use_bundled,
                    preload_self=eng_opts.preload_self,
                    preload_workers=eff_preload_workers,
                    read_only=True,
                    adaptive_self=eng_opts.adaptive_self,
                    use_reloc_worker=eng_opts.use_reloc_worker,
                    worker_preload_cache=eng_opts.worker_preload_cache,
                    lazy_compiler=eng_opts.lazy_compiler,
                )
            paal.install(
                threshold=eng_opts.threshold,
                engine=eng_opts.engine,
                compile_workers=eng_opts.compile_workers,
                self_accel=eng_opts.self_accel,
                hookless=eng_opts.hookless,
                direct_entries=eng_opts.direct_entries,
                memory_model=eng_opts.memory_model,
                vault=vault,
            )
            installed = True
            _rt.set_thread_disabled(True)
            if fg_mask:
                set_affinity(fg_mask)
            eng = _PAAL_RT._engine  # noqa: SLF001
            preload = getattr(eng, 'last_preload', None) if eng is not None else None
            if eng_opts.require_preload:
                preload_ok = bool(
                    preload and (
                        preload.get('vault_bootstrapped')
                        if preload.get('compiler_deferred') else
                        preload.get('compiler_loaded')
                    ),
                )
                if not preload_ok or getattr(eng, 'self_enqueue', True):
                    raise RuntimeError(f'compiler preload requirement not met: preload={preload!r}')

        ts = wall()
        last_comp = -1
        same = 0
        while same < cfg.settle_streak:
            if is_jit:
                _rt.set_thread_disabled(False)
            val, _ = _run_window(units, cfg.settle_window_s)
            if is_jit:
                _rt.set_thread_disabled(True)
            if val != expected:
                raise RuntimeError(f'output mismatch while settling {spec.name} ({arm_mode})')
            count = _PAAL_RT._compiles  # noqa: SLF001
            same = same + 1 if (last_comp == count and _PAAL_RT.is_idle()) else 0
            last_comp = count
            if wall() - ts >= cfg.settle_timeout_s:
                raise RuntimeError(
                    f'timed out settling {spec.name} ({arm_mode}) after {cfg.settle_timeout_s}s '
                    f'(compiles={count}, q={_rt.get_compile_queue_length()})',
                )

        before = collect_compiled_code_objects() if is_jit else {}
        eng = _PAAL_RT._engine if is_jit else None  # noqa: SLF001
        _emit(
            kind='ready',
            mode=arm_mode,
            case=spec.name,
            compiles=_PAAL_RT._compiles,  # noqa: SLF001
            tiers=dict(collections.Counter(md.get('kind') for _, md, _ in before.values())),
            loaded=getattr(eng, 'last_preload', None) if eng is not None else None,
            ready_s=wall() - ts,
            cache=eng.stats.snapshot() if eng is not None and hasattr(eng, 'stats') else None,
        )

        trial_window_s = cfg.window_s if cfg.window_s is not None else spec.default_pair_window_s
        while True:
            command = sys.stdin.readline().strip()
            if command == 'run':
                if is_jit:
                    _rt.set_thread_disabled(False)
                val, metrics = _run_window(units, trial_window_s)
                if is_jit:
                    _rt.set_thread_disabled(True)
                if val != expected:
                    raise RuntimeError(f'output mismatch during trial {spec.name} ({arm_mode})')
                if sys._is_gil_enabled():  # noqa: SLF001
                    raise RuntimeError('GIL was re-enabled during paired trial')
                _emit(
                    kind='trial',
                    mode=arm_mode,
                    compiles=_PAAL_RT._compiles,  # noqa: SLF001
                    idle=_PAAL_RT.is_idle(),
                    **metrics,
                )
            elif command == 'done':
                counts: dict[str, ta.Any] | None = None
                if is_jit:
                    after = collect_compiled_code_objects()
                    deopts: collections.Counter[str] = collections.Counter()
                    for cid, (co, _, st) in after.items():
                        prev_entry = before.get(cid)
                        prev_d = int(prev_entry[2].get('deopts', 0)) if prev_entry is not None else 0
                        delta = int(st.get('deopts', 0)) - prev_d
                        if delta:
                            label = f'{co.co_qualname} {os.path.basename(co.co_filename)}:{co.co_firstlineno}'
                            deopts[label] += delta
                    counts = {'sum': sum(deopts.values()), 'top': deopts.most_common(12)}
                elif spec.supports_single_thread_profile:
                    counts = audit_call_events(units)
                _emit(kind='stats', mode=arm_mode, counts=counts)
            elif command == 'profile':
                if spec.supports_single_thread_profile:
                    prof = sample_workloads(
                        units,
                        expected,
                        is_jit=is_jit,
                        duration_s=cfg.sample_seconds,
                        period_us=cfg.sample_period_us,
                    )
                else:
                    prof = {}
                _emit(kind='profile', mode=arm_mode, **prof)
            else:
                break
    finally:
        if installed:
            paal.shutdown()
        _close_units(units)


def _worker_cli_args(cfg: PairedConfig, *, arm_mode: str) -> list[str]:
    eng = cfg.engine
    mod_name = __spec__.name if __spec__ is not None else f'{__package__}.paired'
    cmd = [
        sys.executable,
        '-B',
        '-X',
        'faulthandler',
        '-m',
        mod_name,
        cfg.app,
        '--worker-arm',
        arm_mode,
        '--reps',
        str(cfg.reps),
        '--settle-window',
        str(cfg.settle_window_s),
        '--settle-streak',
        str(cfg.settle_streak),
        '--settle-timeout',
        str(cfg.settle_timeout_s),
        '--sample-seconds',
        str(cfg.sample_seconds),
        '--sample-period-us',
        str(cfg.sample_period_us),
        '--workers',
        str(eng.compile_workers),
        '--threshold',
        str(eng.threshold),
        '--engine',
        eng.engine,
        '--memory-model',
        eng.memory_model,
    ]
    if cfg.cache_dir is not None:
        cmd.extend(['--cache-dir', cfg.cache_dir])
    if cfg.window_s is not None:
        cmd.extend(['--window', str(cfg.window_s)])
    if cfg.cpu_mask:
        cmd.extend(['--cpu-mask', format_cpu_mask(cfg.cpu_mask)])
    if cfg.no_sampler:
        cmd.append('--no-sampler')
    if eng.hookless:
        cmd.append('--hookless')
    if not eng.direct_entries:
        cmd.append('--no-direct-entries')
    if not eng.self_accel:
        cmd.append('--no-self-accel')
    if not eng.use_vault:
        cmd.append('--no-vault')
    if not eng.use_bundled:
        cmd.append('--no-bundled')
    if not eng.preload_self:
        cmd.append('--no-preload')
    if eng.require_preload:
        cmd.append('--require-preload')
    if eng.adaptive_self:
        cmd.append('--adaptive-self')
    if eng.use_reloc_worker:
        cmd.append('--reloc-worker')
    if not eng.worker_preload_cache:
        cmd.append('--no-worker-preload')
    if eng.preload_workers is not None:
        cmd.extend(['--preload-workers', str(eng.preload_workers)])
    if eng.lazy_compiler is True:
        cmd.append('--lazy-compiler')
    elif eng.lazy_compiler is False:
        cmd.append('--no-lazy-compiler')
    return cmd


def run_paired(cfg: PairedConfig) -> None:
    """Coordinate alternating `py` and `jit` worker processes and stream NDJSON rows to stdout."""

    workers: dict[str, subprocess.Popen[str]] = {}

    def _read_row(proc: subprocess.Popen[str], arm_mode: str) -> dict[str, ta.Any]:
        if proc.stdout is None:
            raise RuntimeError(f'worker {arm_mode} has no stdout pipe')
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError(f'worker {arm_mode} exited prematurely (rc={proc.poll()})')
        print(line.rstrip(), flush=True)
        return json.loads(line)

    try:
        for arm_mode in ('py', 'jit'):
            proc = subprocess.Popen(
                _worker_cli_args(cfg, arm_mode=arm_mode),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            )
            workers[arm_mode] = proc
            row = _read_row(proc, arm_mode)
            if row.get('kind') != 'ready':
                raise RuntimeError(f'expected kind="ready" from {arm_mode}, got {row!r}')

        for idx in range(cfg.reps):
            order = ('py', 'jit') if idx % 2 == 0 else ('jit', 'py')
            for arm_mode in order:
                proc = workers[arm_mode]
                if proc.stdin is None:
                    raise RuntimeError(f'worker {arm_mode} has no stdin pipe')
                print('run', file=proc.stdin, flush=True)
                _read_row(proc, arm_mode)

        for arm_mode, proc in workers.items():
            if proc.stdin is None:
                raise RuntimeError(f'worker {arm_mode} has no stdin pipe')
            print('done', file=proc.stdin, flush=True)
            _read_row(proc, arm_mode)

        if not cfg.no_sampler:
            for arm_mode, proc in workers.items():
                if proc.stdin is None:
                    raise RuntimeError(f'worker {arm_mode} has no stdin pipe')
                print('profile', file=proc.stdin, flush=True)
                _read_row(proc, arm_mode)
    finally:
        for proc in workers.values():
            if proc.stdin is not None:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
        failed: list[tuple[str, int]] = []
        for arm_mode, proc in workers.items():
            rc = proc.wait()
            if rc != 0:
                failed.append((arm_mode, rc))
        if failed:
            raise RuntimeError(f'paired worker(s) exited non-zero: {failed}')


def build_arg_parser(parser: argparse.ArgumentParser | None = None) -> argparse.ArgumentParser:
    p = parser or argparse.ArgumentParser(description='Run alternating paired steady-state benchmark.')
    p.add_argument('app', help='Application benchmark name or alias (e.g. django, fastapi, mixed).')
    p.add_argument('--cache-dir', default=None, help='Populated application Vault directory (read-only).')
    p.add_argument('--reps', type=int, default=10, help='Number of alternating py/jit pairs.')
    p.add_argument('--window', type=float, default=None, help='Seconds per timed arm window.')
    p.add_argument('--settle-window', type=float, default=0.65, help='Seconds per settling window.')
    p.add_argument('--settle-streak', type=int, default=4, help='Idle settling windows required before timing.')
    p.add_argument('--settle-timeout', type=float, default=210.0, help='Max seconds allowed to settle.')
    p.add_argument('--sample-seconds', type=float, default=4.0, help='SIGPROF sampling duration per arm.')
    p.add_argument('--sample-period-us', type=int, default=701, help='SIGPROF interval in microseconds.')
    p.add_argument('--no-sampler', action='store_true', default=False, help='Skip post-timing SIGPROF sampling.')
    p.add_argument('--workers', type=int, default=None, help='Number of compiler worker threads.')
    p.add_argument('--threshold', type=int, default=10, help='JIT compile call threshold.')
    p.add_argument('--cpu-mask', default=None, help='Optional CPU affinity list (e.g. 0-3 or 8).')
    p.add_argument('--engine', default='hir', choices=['hir', 'rote'])
    p.add_argument('--hookless', action='store_true', default=False)
    p.add_argument('--no-direct-entries', action='store_true', default=False)
    p.add_argument('--memory-model', default='strict', choices=['strict', 'relaxed'])
    p.add_argument('--no-self-accel', action='store_true', default=False)
    p.add_argument('--no-vault', action='store_true', default=False)
    p.add_argument('--no-bundled', action='store_true', default=False)
    p.add_argument('--no-preload', action='store_true', default=False)
    p.add_argument('--require-preload', action='store_true', default=False)
    p.add_argument('--adaptive-self', action='store_true', default=False)
    p.add_argument('--reloc-worker', action='store_true', default=False)
    p.add_argument('--no-worker-preload', action='store_true', default=False)
    p.add_argument('--preload-workers', type=int, default=None)
    p.add_argument('--lazy-compiler', action=argparse.BooleanOptionalAction, default=None)
    p.add_argument('--worker-arm', choices=['py', 'jit'], default=None, help=argparse.SUPPRESS)
    return p


def config_from_args(args: argparse.Namespace) -> PairedConfig:
    spec = get_app_spec(args.app)
    workers = spec.default_workers if args.workers is None else args.workers
    mm: MemoryModel = args.memory_model
    cpu_mask = parse_cpu_mask(args.cpu_mask) if args.cpu_mask else None
    return PairedConfig(
        app=spec.name,
        cache_dir=args.cache_dir,
        reps=args.reps,
        window_s=args.window,
        settle_window_s=args.settle_window,
        settle_streak=args.settle_streak,
        settle_timeout_s=args.settle_timeout,
        sample_seconds=args.sample_seconds,
        sample_period_us=args.sample_period_us,
        no_sampler=args.no_sampler,
        cpu_mask=cpu_mask,
        engine=EngineOptions(
            engine=args.engine,
            threshold=args.threshold,
            compile_workers=workers,
            direct_entries=not args.no_direct_entries,
            hookless=args.hookless,
            memory_model=mm,
            self_accel=not args.no_self_accel,
            use_vault=not args.no_vault,
            use_bundled=not args.no_bundled,
            preload_self=not args.no_preload,
            require_preload=args.require_preload,
            read_only_vault=True,
            adaptive_self=args.adaptive_self,
            use_reloc_worker=args.reloc_worker,
            worker_preload_cache=not args.no_worker_preload,
            preload_workers=args.preload_workers,
            lazy_compiler=args.lazy_compiler,
        ),
    )


def _main() -> None:
    args = build_arg_parser().parse_args()
    cfg = config_from_args(args)
    if args.worker_arm is not None:
        run_worker(cfg, arm_mode=args.worker_arm)
    else:
        run_paired(cfg)


if __name__ == '__main__':
    _main()
