"""
Uninterrupted foreground warmup and CPU-cost trajectory runner (reproduces `run.py`).

Primes application imports, fixtures, and correctness baselines, runs an unhooked CPython baseline (`>= 7s`), then
installs `paal` and continuously serves requests while streaming structured JSONL rows (`setup`, `base`, `install`,
`test`, `end`) until the compiler queue stays idle for `idle_streak` consecutive windows or `limit_s` elapses.
"""
import argparse
import collections
import json
import os
import resource
import sys
import typing as ta

import paal
from paal import _rt
from paal.runtime import _RUNTIME as _PAAL_RT

from .cpu import parse_cpu_mask
from .cpu import process_cpu
from .cpu import resolve_masks
from .cpu import set_affinity
from .cpu import thread_cpu
from .cpu import wall
from .registry import get_app_spec
from .registry import load_app_workloads
from .types import EngineOptions
from .types import MemoryModel
from .types import WarmupConfig
from .types import WarmupMode
from .types import WorkloadUnit


##


def emit_row(**row: ta.Any) -> None:
    print(json.dumps(row, separators=(',', ':'), default=str), flush=True)


def _package_name_of(location: str) -> str:
    if '/site-packages/' in location:
        return location.rsplit('/site-packages/', maxsplit=1)[-1].split('/', maxsplit=1)[0]
    if '/paal/' in location:
        return 'paal'
    return os.path.basename(location)


def _close_units(units: ta.Sequence[WorkloadUnit]) -> None:
    for unit in units:
        if unit.close is not None:
            unit.close()


def _install_jit(
        cfg: WarmupConfig,
        *,
        worker_mask: ta.Sequence[int],
        fg_mask: ta.Sequence[int],
) -> tuple[bool, ta.Any, float, float, float]:
    eng_opts = cfg.engine
    vault: paal.VaultConfig | None = None
    if cfg.mode not in ('bare', 'ceval') and eng_opts.use_vault:
        cache_dir = cfg.cache_dir
        if cache_dir is not None:
            os.makedirs(cache_dir, exist_ok=True)
            if cfg.mode == 'cold' and os.listdir(cache_dir):
                raise RuntimeError(f'cold warmup expects an empty cache dir, got non-empty {cache_dir!r}')
            if cfg.mode == 'restart' and not os.listdir(cache_dir):
                raise RuntimeError(f'restart warmup expects a populated cache dir, got empty {cache_dir!r}')
        eff_preload_workers = (
            eng_opts.preload_workers
            if eng_opts.preload_workers is not None else
            min(4, max(1, len(worker_mask) if worker_mask else eng_opts.compile_workers))
        )
        vault = paal.VaultConfig(
            cache_dir=os.path.abspath(cache_dir) if cache_dir is not None else None,
            use_bundled=eng_opts.use_bundled,
            preload_self=eng_opts.preload_self,
            preload_workers=eff_preload_workers,
            read_only=(cfg.mode in ('ro', 'restart')) or eng_opts.read_only_vault,
            adaptive_self=eng_opts.adaptive_self,
            use_reloc_worker=eng_opts.use_reloc_worker,
            worker_preload_cache=eng_opts.worker_preload_cache,
            lazy_compiler=eng_opts.lazy_compiler,
        )

    if cfg.mode != 'ceval' and worker_mask:
        set_affinity(worker_mask)

    start_w = wall()
    start_c = process_cpu()
    start_f = thread_cpu()
    installed = False
    if cfg.mode == 'bare':
        paal.install(
            engine=eng_opts.engine,
            threshold=eng_opts.threshold,
            direct_entries=eng_opts.direct_entries,
            hookless=eng_opts.hookless,
            memory_model=eng_opts.memory_model,
        )
        installed = True
    elif cfg.mode != 'ceval':
        paal.install(
            engine=eng_opts.engine,
            threshold=eng_opts.threshold,
            compile_workers=eng_opts.compile_workers,
            direct_entries=eng_opts.direct_entries,
            memory_model=eng_opts.memory_model,
            hookless=eng_opts.hookless,
            self_accel=eng_opts.self_accel,
            vault=vault,
        )
        installed = True

    if installed:
        _rt.set_thread_disabled(True)
    if fg_mask:
        set_affinity(fg_mask)

    eng = _PAAL_RT._engine if installed and cfg.mode != 'bare' else None  # noqa: SLF001
    preload = getattr(eng, 'last_preload', None) if eng is not None else None
    if eng is not None and eng_opts.require_preload:
        preload_ok = bool(
            preload and (
                preload.get('vault_bootstrapped')
                if preload.get('compiler_deferred') else
                preload.get('compiler_loaded')
            ),
        )
        if not preload_ok or getattr(eng, 'self_enqueue', True):
            raise RuntimeError(f'compiler preload requirement not met: preload={preload!r}')

    emit_row(
        kind='install',
        wall=wall() - start_w,
        cpu=process_cpu() - start_c,
        fg=thread_cpu() - start_f,
        preload=preload or {},
        cache=eng.stats.snapshot() if eng is not None and hasattr(eng, 'stats') else None,
    )
    if installed:
        _rt.set_thread_disabled(False)
    return (installed, eng, start_w, start_c, start_f)


def run_warmup(cfg: WarmupConfig) -> None:
    """Execute a complete warmup benchmark in the current process and stream JSONL to stdout."""

    if sys._is_gil_enabled():  # noqa: SLF001
        raise RuntimeError('paal requires free-threaded CPython (--disable-gil)')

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
    eng: ta.Any = None
    try:
        expected = [unit.fn(unit.arg) for unit in units]
        for idx, unit in enumerate(units):
            if unit.check is not None:
                unit.check(expected[idx])
            second = unit.fn(unit.arg)
            if expected[idx] != second:
                raise RuntimeError(f'non-deterministic workload output for {unit.label!r}')

        for helper in (emit_row, run_warmup, _install_jit):
            paal.disable_code(helper)

        start_w = wall()
        start_c = process_cpu()
        start_f = thread_cpu()
        emit_row(
            kind='setup',
            name=spec.name,
            mode=cfg.mode,
            workers=cfg.engine.compile_workers,
            mask=list(full_mask),
            threshold=cfg.engine.threshold,
            hookless=cfg.engine.hookless,
            direct_entries=cfg.engine.direct_entries,
            memory_model=cfg.engine.memory_model,
            self_accel=cfg.engine.self_accel,
            units={u.label: u.units for u in units},
            python=sys.version,
            gil=sys._is_gil_enabled(),  # noqa: SLF001
        )

        for phase in ('base', 'test'):
            if phase == 'test':
                installed, eng, start_w, start_c, start_f = _install_jit(
                    cfg,
                    worker_mask=worker_mask,
                    fg_mask=fg_mask,
                )

            streak = 0
            last_comp = -1
            while True:
                times: list[list[int]] = [[] for _ in units]
                values: list[ta.Any] = [None] * len(units)
                t0 = wall()
                c0 = process_cpu()
                f0 = thread_cpu()
                now = t0
                while now - t0 < cfg.window_seconds:
                    for idx, unit in enumerate(units):
                        b = wall()
                        values[idx] = unit.fn(unit.arg)
                        now = wall()
                        if unit.inner_duration_attr is not None:
                            dur = float(getattr(unit.fn, unit.inner_duration_attr))
                        else:
                            dur = now - b
                        times[idx].append(round(dur * 1e6))
                end = wall()
                c1 = process_cpu()
                f1 = thread_cpu()

                if installed:
                    _rt.set_thread_disabled(True)
                if sys._is_gil_enabled():  # noqa: SLF001
                    raise RuntimeError('GIL was re-enabled during benchmark run')
                if expected != values:
                    raise RuntimeError(f'output mismatch in {spec.name} ({phase}) at t={end - start_w:.2f}s')

                comp = _PAAL_RT._compiles  # noqa: SLF001
                idle = _PAAL_RT.is_idle()
                streak = streak + 1 if (idle and last_comp == comp) else 0
                last_comp = comp
                emit_row(
                    kind=phase,
                    t=end - start_w,
                    cpu=c1 - start_c,
                    fg=f1 - start_f,
                    dt=end - t0,
                    dc=c1 - c0,
                    df=f1 - f0,
                    cycles=len(times[0]),
                    us=times,
                    comp=comp,
                    opt=_PAAL_RT._optimized,  # noqa: SLF001
                    idle=idle,
                    q=_rt.get_compile_queue_length(),
                    busy=_PAAL_RT._pool._busy,  # noqa: SLF001
                    streak=streak,
                    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                )
                if installed:
                    _rt.set_thread_disabled(False)
                if phase == 'base' and (end - start_w) >= cfg.base_seconds:
                    break
                if phase == 'test' and ((end - start_w) >= cfg.limit_s or streak >= cfg.idle_streak):
                    break

        if installed:
            _rt.set_thread_disabled(True)
            mods: collections.Counter[str] = collections.Counter()
            tiers: collections.Counter[str] = collections.Counter()
            deopts = 0
            total_bytes = 0
            for ref, md in list(_PAAL_RT._compiled_metadata._entries.values()):  # noqa: SLF001
                co = ref()
                if co is None or not md:
                    continue
                mods[_package_name_of(co.co_filename)] += 1
                tiers[str(md.get('kind'))] += 1
                st = paal.get_code_state(co)
                if st:
                    deopts += int(st.get('deopts', 0))
                total_bytes += int(md.get('code_bytes', 0))
            emit_row(
                kind='end',
                cache=eng.stats.snapshot() if eng is not None and hasattr(eng, 'stats') else None,
                modules=dict(mods),
                tiers=dict(tiers),
                bytes=total_bytes,
                deopts=deopts,
                arena=paal.code_arena_stats(),
            )
        else:
            emit_row(kind='end', cache=None, modules={}, tiers={}, bytes=0, deopts=0, arena=None)
    finally:
        if installed:
            paal.shutdown()
        _close_units(units)


def build_arg_parser(parser: argparse.ArgumentParser | None = None) -> argparse.ArgumentParser:
    p = parser or argparse.ArgumentParser(description='Run uninterrupted foreground warmup benchmark.')
    p.add_argument('app', help='Application benchmark name or alias (e.g. django, fastapi, mixed).')
    p.add_argument('mode', choices=['cold', 'restart', 'bare', 'ceval', 'ro'])
    p.add_argument('--cache-dir', default=None, help='Application Vault directory (required for cold/restart).')
    p.add_argument('--workers', type=int, default=None, help='Number of compiler worker threads.')
    p.add_argument('--limit', type=float, default=None, help='Max test phase wall seconds.')
    p.add_argument('--idle', type=int, default=12, help='Consecutive idle windows required to settle.')
    p.add_argument('--base-seconds', type=float, default=7.0, help='Unhooked baseline duration in seconds.')
    p.add_argument('--window-seconds', type=float, default=1.0, help='Logging window duration in seconds.')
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
    return p


def config_from_args(args: argparse.Namespace) -> WarmupConfig:
    spec = get_app_spec(args.app)
    workers = spec.default_workers if args.workers is None else args.workers
    limit_s = spec.default_limit_s if args.limit is None else args.limit
    mode: WarmupMode = args.mode
    mm: MemoryModel = args.memory_model
    cpu_mask = parse_cpu_mask(args.cpu_mask) if args.cpu_mask else None
    return WarmupConfig(
        app=spec.name,
        mode=mode,
        cache_dir=args.cache_dir,
        limit_s=limit_s,
        idle_streak=args.idle,
        base_seconds=args.base_seconds,
        window_seconds=args.window_seconds,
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
            adaptive_self=args.adaptive_self,
            use_reloc_worker=args.reloc_worker,
            worker_preload_cache=not args.no_worker_preload,
            preload_workers=args.preload_workers,
            lazy_compiler=args.lazy_compiler,
        ),
    )


def _main() -> None:
    args = build_arg_parser().parse_args()
    run_warmup(config_from_args(args))


if __name__ == '__main__':
    _main()
