"""
Run the upstream `pyperformance` suite (`ref/pyperformance`) under CPython's interpreter and paal's JIT engines.

    ./python -m paal.tools.bench_pyperf --setup-venv                 # create .venv-pyperf with pyperf + benchmark deps
    ./python -m paal.tools.bench_pyperf                              # run the whole MANIFEST suite across all 4 engines
    ./python -m paal.tools.bench_pyperf richards nbody deltablue     # run selected benchmarks
    ./python -m paal.tools.bench_pyperf --group math --fast          # run a group/tag quickly
    ./python -m paal.tools.bench_pyperf --columns 'ceval,hir direct' # run a subset of engines
    ./python -m paal.tools.bench_pyperf --compare a.json b.json      # diff two saved JSON runs

Engines (columns):
    ceval          CPython interpreter (PGO+LTO 3.14.10t, no JIT installed)
    rote           paal.install(engine='rote')
    hir hookless   paal.install(engine='hir', hookless=True, direct_entries=True)
    hir direct     paal.install(engine='hir', hookless=False, direct_entries=True)

Execution model:
  Each (MANIFEST benchmark, engine) runs in its own fresh OS process using `.venv-pyperf/bin/python` (built from the
  same interpreter binary as `.venv/bin/python`). For in-process benchmarks (95 of 99 MANIFEST entries),
  `run_benchmark.py` runs as `__main__` with `--in-process`: module imports and setup run first, then right before each
  `pyperf` benchmark calibrates loops or records values, the requested JIT engine is installed and settled until
  background compilation stops (`wait_jit_idle()` with zero new compiles across passes). This measures steady-state
  compiled execution without compile-thread GC noise or cross-engine code-object contamination.

  The 4 subprocess command benchmarks (`2to3`, `python_startup`, `python_startup_no_site`, `stdlib_startup`) spawn
  nested Python processes via `runner.bench_command`; they cannot run `--in-process` and measure cold subprocess
  execution (with the JIT engine installed in child processes via `sitecustomize.py` unless `-S` disables `site`).
  Summary tables report geometric means both for in-process steady-state benchmarks and for all benchmarks.
"""
import argparse
import atexit
import gc
import importlib
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib
import types
import typing as ta

from .. import _rt
from .. import api
from .. import runtime
from .. import testing
from ..engines import get_engine
from ..utils import dataclasses as dc
from .interpreter import interpreter_build


##


COLUMNS: tuple[str, ...] = ('ceval', 'rote', 'hir hookless', 'hir direct')

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
_BENCH_ROOT = os.path.join(_REPO_ROOT, 'ref', 'pyperformance', 'pyperformance', 'data-files', 'benchmarks')
_MANIFEST_PATH = os.path.join(_BENCH_ROOT, 'MANIFEST')
_DEFAULT_VENV = os.path.join(_REPO_ROOT, '.venv-pyperf')
_HOOK_DIR = os.path.join(os.path.dirname(__file__), 'pyperf_site')

_ENV_ENGINE = 'PAAL_PYPERF_ENGINE'
_ENV_MODE = 'PAAL_PYPERF_MODE'
_ENV_THRESHOLD = 'PAAL_PYPERF_THRESHOLD'
_ENV_WORKERS = 'PAAL_PYPERF_WORKERS'
_ENV_SETTLE_TIMEOUT = 'PAAL_PYPERF_SETTLE_TIMEOUT'
_ENV_FACTS_OUT = 'PAAL_PYPERF_FACTS_OUT'


@dc.dataclass(frozen=True)
class BenchmarkEntry:
    name: str
    metafile: str
    runscript: str
    extra_opts: tuple[str, ...]
    tags: tuple[str, ...]
    requirements: str | None
    is_command: bool


@dc.dataclass
class SubBenchResult:
    name: str
    manifest_name: str
    tags: tuple[str, ...]
    is_command: bool
    unit: str
    mean: float
    median: float
    minimum: float
    stdev: float
    n_values: int
    loops: int


@dc.dataclass
class EngineRunResult:
    manifest_name: str
    engine: str
    status: str  # 'ok', 'fail', 'timeout'
    elapsed_s: float
    sub_results: list[SubBenchResult] = dc.field(default_factory=list)
    facts: dict[str, ta.Any] = dc.field(default_factory=dict)
    error: str = ''


##
# Manifest discovery (no dependency on pyperformance / pyperf in the coordinator)


def _normalize_tags(raw: ta.Any) -> tuple[str, ...]:
    if not raw:
        return ()
    if isinstance(raw, str):
        return tuple(t for t in raw.replace(',', ' ').split() if t)
    return tuple(str(t) for t in raw if t)


def _load_toml_with_base(metafile: str) -> tuple[dict[str, ta.Any], dict[str, ta.Any]]:
    with open(metafile, 'rb') as f:
        data = tomllib.load(f)
    project = dict(data.get('project') or {})
    tool = dict((data.get('tool') or {}).get('pyperformance') or {})

    rootdir, basename = os.path.split(metafile)
    base_spec = tool.get('inherits') or tool.get('base')
    if not base_spec and basename != 'pyproject.toml' and basename.startswith('bm_') and basename.endswith('.toml'):
        candidate = os.path.join(rootdir, 'pyproject.toml')
        if os.path.isfile(candidate):
            base_spec = candidate
    if base_spec:
        base_path = base_spec if os.path.isabs(base_spec) else os.path.join(rootdir, base_spec)
        if os.path.isfile(base_path) and os.path.abspath(base_path) != os.path.abspath(metafile):
            base_proj, base_tool = _load_toml_with_base(base_path)
            project = {**base_proj, **project}
            tool = {**base_tool, **tool}
    return project, tool


def _is_command_script(runscript: str) -> bool:
    try:
        with open(runscript, encoding='utf-8') as f:
            return '.bench_command(' in f.read()
    except OSError:
        return False


def load_manifest(manifest_path: str = _MANIFEST_PATH) -> list[BenchmarkEntry]:
    if not os.path.isfile(manifest_path):
        raise RuntimeError(
            f'pyperformance manifest not found at {manifest_path}; '
            f'is the ref/pyperformance submodule initialized?',
        )
    bench_dir = os.path.dirname(manifest_path)
    entries: list[BenchmarkEntry] = []
    in_benchmarks = False
    with open(manifest_path, encoding='utf-8') as f:
        for raw_line in f:
            line = raw_line.split('#', 1)[0].strip()
            if not line:
                continue
            if line.startswith('[') and line.endswith(']'):
                in_benchmarks = line[1:-1].strip() == 'benchmarks'
                continue
            if not in_benchmarks or line == 'name\tmetafile':
                continue
            parts = line.split('\t')
            if len(parts) != 2:
                continue
            name, meta = parts
            if meta == '<local>':
                metafile = os.path.join(bench_dir, f'bm_{name}', 'pyproject.toml')
            elif meta.startswith('<local:') and meta.endswith('>'):
                extra = meta[7:-1]
                metafile = os.path.join(bench_dir, f'bm_{extra}', f'bm_{name}.toml')
            else:
                metafile = os.path.join(bench_dir, meta)

            _, tool = _load_toml_with_base(metafile)
            rootdir = os.path.dirname(metafile)
            raw_script = tool.get('runscript')
            if raw_script:
                runscript = raw_script if os.path.isabs(raw_script) else os.path.join(rootdir, raw_script)
            else:
                runscript = os.path.join(rootdir, 'run_benchmark.py')
            extra_opts = tuple(str(x) for x in (tool.get('extra_opts') or ()))
            tags = _normalize_tags(tool.get('tags'))
            req_path = os.path.join(rootdir, 'requirements.txt')
            requirements = req_path if os.path.isfile(req_path) and os.path.getsize(req_path) > 0 else None
            entries.append(BenchmarkEntry(
                name=name,
                metafile=metafile,
                runscript=runscript,
                extra_opts=extra_opts,
                tags=tags,
                requirements=requirements,
                is_command=_is_command_script(runscript),
            ))
    return entries


def filter_benchmarks(
        entries: ta.Sequence[BenchmarkEntry],
        *,
        names: ta.Sequence[str] = (),
        groups: ta.Sequence[str] = (),
        excludes: ta.Sequence[str] = (),
) -> list[BenchmarkEntry]:
    selected = list(entries)
    if groups:
        group_set = set(groups)
        selected = [e for e in selected if group_set & set(e.tags) or 'all' in group_set]
    if names:
        wanted = set(names)
        known = {e.name for e in entries}
        unknown = sorted(wanted - known)
        if unknown:
            raise SystemExit(f'unknown benchmark(s): {", ".join(unknown)}')
        selected = [e for e in selected if e.name in wanted]
    if excludes:
        ex_set = set(excludes)
        selected = [e for e in selected if e.name not in ex_set and not (ex_set & set(e.tags))]
    return selected


##
# .venv-pyperf bootstrap


def setup_venv(venv_dir: str = _DEFAULT_VENV, base_python: str | None = None) -> str:
    base = os.path.realpath(base_python or sys.executable)
    venv_py = os.path.join(venv_dir, 'bin', 'python')
    uv = shutil.which('uv')

    print(f'Setting up pyperformance venv at {venv_dir} using {base}', file=sys.stderr, flush=True)
    if not os.path.exists(venv_py):
        if uv:
            subprocess.run([uv, 'venv', '--python', base, venv_dir], check=True)
        else:
            subprocess.run([base, '-m', 'venv', venv_dir], check=True)

    def _pip_install(*args: str) -> int:
        cmd = [uv, 'pip', 'install', '--python', venv_py, *args] if uv else [venv_py, '-m', 'pip', 'install', *args]
        proc = subprocess.run(cmd, check=False)
        return proc.returncode

    core_reqs = os.path.join(_REPO_ROOT, 'ref', 'pyperformance', 'pyperformance', 'requirements', 'requirements.txt')
    if os.path.isfile(core_reqs):
        if _pip_install('-r', core_reqs) != 0:
            raise RuntimeError('failed to install pyperformance core requirements')
    elif _pip_install('pyperf', 'psutil', 'packaging') != 0:
        raise RuntimeError('failed to install pyperf/psutil/packaging')

    vendor_2to3 = os.path.join(_BENCH_ROOT, 'bm_2to3', 'vendor')
    if os.path.isdir(vendor_2to3):
        _pip_install('--no-deps', vendor_2to3)

    seen_reqs: set[str] = set()
    failed: list[str] = []
    for entry in load_manifest():
        if entry.requirements and entry.requirements not in seen_reqs:
            seen_reqs.add(entry.requirements)
            if _pip_install('-r', entry.requirements) != 0:
                failed.append(entry.name)
    if failed:
        print(f'WARNING: failed to install deps for: {", ".join(failed)}', file=sys.stderr, flush=True)
    return venv_py


##
# Worker-side activation (invoked from pyperf_site/sitecustomize.py)


_WORKER_STATE: dict[str, ta.Any] = {
    'installed': False,
    'settled_s': {},
    'still_compiling': [],
    'engine': '',
}


def _install_engine(engine: str, *, threshold: int, compile_workers: int) -> None:
    if engine == 'ceval':
        return
    if engine == 'rote':
        api.install(engine='rote', threshold=threshold, compile_workers=compile_workers)
    elif engine == 'hir hookless':
        api.install(
            engine='hir',
            hookless=True,
            direct_entries=True,
            threshold=threshold,
            compile_workers=compile_workers,
        )
    elif engine == 'hir direct':
        api.install(
            engine='hir',
            hookless=False,
            direct_entries=True,
            threshold=threshold,
            compile_workers=compile_workers,
        )
    else:
        raise ValueError(f'unknown engine: {engine!r}')


def _collect_facts() -> dict[str, ta.Any]:
    kinds: dict[str, int] = {}
    deopts = 0
    code_bytes = 0
    seen: set[int] = set()
    for o in gc.get_objects():
        if isinstance(o, types.FunctionType) and id(o.__code__) not in seen:
            seen.add(id(o.__code__))
            md = api.get_compiled_metadata(o)
            if md:
                kind = str(md.get('kind'))
                kinds[kind] = kinds.get(kind, 0) + 1
                code_bytes += int(md.get('code_bytes') or 0)
                deopts += int((api.get_code_state(o) or {}).get('deopts') or 0)
    facts: dict[str, ta.Any] = {
        'settled_s': {k: round(v, 2) for k, v in _WORKER_STATE['settled_s'].items()},
        'still_compiling': sorted(set(_WORKER_STATE['still_compiling'])),
        'kinds': kinds,
        'code_kb': code_bytes // 1024,
        'deopts': deopts,
        'compiles': runtime._RUNTIME.compiles,  # noqa: SLF001
        'optimized_compiles': runtime._RUNTIME.optimized_compiles,  # noqa: SLF001
    }
    if _WORKER_STATE['engine'].startswith('hir'):
        try:
            eng = get_engine('hir')
        except Exception:  # noqa: BLE001
            return facts
        facts.update({
            'hir_compiled': getattr(eng, 'compiled', 0),
            'hir_by_tier': dict(getattr(eng, 'by_tier', {})),
            'hir_refused': dict(getattr(eng, 'refused', {})),
            'hir_errors': [
                f'{err.qualname}: {err.traceback.strip().splitlines()[-1][:160]}'
                for err in getattr(eng, 'errors', [])[-5:]
            ],
        })
    return facts


def _settle_task(
        task_name: str,
        task_func: ta.Callable[[ta.Any, int], ta.Any],
        dummy_task: ta.Any,
        *,
        settle_timeout_s: float,
) -> None:
    """
    Drive `task_func` until the JIT has compiled, tier-promoted, and settled with zero background compiles in flight.

    All settle-loop bookkeeping runs with `_rt.set_thread_disabled(True)` so `wait_jit_idle()`, `is_runtime_idle()`,
    and runtime counters never queue themselves for compilation or spuriously bump `_RUNTIME.compiles`.
    """

    _rt.set_thread_disabled(True)
    try:
        started = time.monotonic()
        deadline = started + settle_timeout_s

        # First call measures the single-call timescale and starts queuing hot functions.
        _rt.set_thread_disabled(False)
        try:
            t0 = time.perf_counter()
            task_func(dummy_task, 1)
            one_s = max(time.perf_counter() - t0, 1e-9)
        finally:
            _rt.set_thread_disabled(True)
        testing.wait_jit_idle(timeout=max(1.0, deadline - time.monotonic()))

        # Choose a per-pass batch size large enough to cross threshold + promote_after=8 + RETIER_AFTER=64 quickly
        # without spending excessive wall time on slow benchmarks.
        if one_s < 0.0005:
            batch = 64
        elif one_s < 0.005:
            batch = 16
        elif one_s < 0.05:
            batch = max(2, min(16, int(0.08 / one_s)))
        else:
            batch = 1

        calm_passes = 0
        total_loops = 1
        # Ensure even slow single-call-per-iter benchmarks cross threshold + promote_after before settling.
        min_loops = 10 if one_s < 0.25 else 5
        max_passes = 30 if one_s < 0.15 else 20
        for i in range(max_passes):
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            before = runtime._RUNTIME.compiles  # noqa: SLF001
            n_loops = batch
            if i == 1 and one_s < 0.05 and n_loops < 10:
                n_loops = 10
            elif i == 0 and batch == 1 and one_s < 0.05:
                n_loops = 2
            _rt.set_thread_disabled(False)
            try:
                task_func(dummy_task, n_loops)
            finally:
                _rt.set_thread_disabled(True)
            total_loops += n_loops
            testing.wait_jit_idle(timeout=max(1.0, deadline - time.monotonic()))
            after = runtime._RUNTIME.compiles  # noqa: SLF001
            if after == before and runtime.is_runtime_idle():
                calm_passes += 1
                if calm_passes >= 2 and total_loops >= min_loops:
                    break
            else:
                calm_passes = 0

        _WORKER_STATE['settled_s'][task_name] = time.monotonic() - started
        if not runtime.is_runtime_idle():
            _WORKER_STATE['still_compiling'].append(task_name)
    finally:
        _rt.set_thread_disabled(False)


def activate_command_child() -> None:
    """Install the requested engine directly in a `bench_command` child subprocess."""

    engine = os.environ.get(_ENV_ENGINE, '')
    if not engine or engine == 'ceval':
        return
    threshold = int(os.environ.get(_ENV_THRESHOLD, '2'))
    compile_workers = int(os.environ.get(_ENV_WORKERS, '0'))
    _WORKER_STATE['engine'] = engine
    _install_engine(engine, threshold=threshold, compile_workers=compile_workers)
    atexit.register(api.shutdown)


def _register_worker_finish(facts_out: str) -> None:
    if _WORKER_STATE.get('finish_registered'):
        return
    _WORKER_STATE['finish_registered'] = True

    def _finish() -> None:
        if _WORKER_STATE['installed']:
            _rt.set_thread_disabled(True)
            try:
                facts = _collect_facts()
                if facts_out:
                    try:
                        with open(facts_out, 'w', encoding='utf-8') as f:
                            json.dump(facts, f)
                    except OSError:
                        pass
            finally:
                _rt.set_thread_disabled(False)
            api.shutdown()

    atexit.register(_finish)


def run_inprocess_bench(
        manager: ta.Any,
        orig_create_bench: ta.Callable[[ta.Any], ta.Any],
        cfg: ta.Mapping[str, ta.Any],
) -> ta.Any:
    """Called lazily by `pyperf_site/sitecustomize.py` when an in-process benchmark begins."""

    engine = str(cfg['engine'])
    threshold = int(cfg['threshold'])
    compile_workers = int(cfg['compile_workers'])
    settle_timeout_s = float(cfg['settle_timeout_s'])
    facts_out = str(cfg['facts_out'])
    _WORKER_STATE['engine'] = engine

    worker_mod = importlib.import_module('pyperf._worker')

    _rt.set_thread_disabled(True)
    try:
        if not _WORKER_STATE['installed']:
            _install_engine(engine, threshold=threshold, compile_workers=compile_workers)
            _WORKER_STATE['installed'] = True
            _register_worker_finish(facts_out)

        task_name = str(getattr(manager, '_task_name'))
        orig_task_func = getattr(manager, '_task_func')
        func_meta = getattr(manager, '_func_metadata')
        dummy_task = worker_mod.WorkerProcessTask(manager.runner, task_name, orig_task_func, func_meta)
        _settle_task(task_name, orig_task_func, dummy_task, settle_timeout_s=settle_timeout_s)

        # Keep pyperf's own loop harness, metadata collector (psutil/platform), and JSON dumper out of the JIT queue
        # so compiles/deopts/code_kb reflect only the benchmark itself and no background compiles start mid-run.
        def wrapped_task_func(task: ta.Any, loops: int) -> ta.Any:
            _rt.set_thread_disabled(False)
            try:
                return orig_task_func(task, loops)
            finally:
                _rt.set_thread_disabled(True)

        setattr(manager, '_task_func', wrapped_task_func)
        _rt.set_thread_disabled(True)
        try:
            return orig_create_bench(manager)
        finally:
            setattr(manager, '_task_func', orig_task_func)
    finally:
        _rt.set_thread_disabled(False)


##
# Coordinator: spawn one isolated subprocess per (benchmark, engine)


def _parse_pyperf_json(path: str, entry: BenchmarkEntry) -> list[SubBenchResult]:
    with open(path, encoding='utf-8') as f:
        doc = json.load(f)
    root_meta = doc.get('metadata') or {}
    results: list[SubBenchResult] = []
    for bm in doc.get('benchmarks') or []:
        bm_meta = {**root_meta, **(bm.get('metadata') or {})}
        name = str(bm_meta.get('name') or entry.name)
        unit = str(bm_meta.get('unit') or 'second')
        values: list[float] = []
        loops = 1
        for run in bm.get('runs') or []:
            rm = run.get('metadata') or {}
            if 'loops' in rm:
                loops = int(rm['loops'])
            vals = run.get('values')
            if vals:
                values.extend(float(v) for v in vals)
        if not values:
            continue
        mean = statistics.fmean(values)
        median = statistics.median(values)
        minimum = min(values)
        stdev = statistics.stdev(values) if len(values) > 1 else 0.0
        results.append(SubBenchResult(
            name=name,
            manifest_name=entry.name,
            tags=entry.tags,
            is_command=entry.is_command,
            unit=unit,
            mean=mean,
            median=median,
            minimum=minimum,
            stdev=stdev,
            n_values=len(values),
            loops=loops,
        ))
    return results


def run_one(
        entry: BenchmarkEntry,
        engine: str,
        *,
        python: str,
        values: int,
        warmups: int,
        min_time: float,
        threshold: int,
        compile_workers: int,
        settle_timeout_s: float,
        timeout_s: float,
        hash_seed: str | None,
) -> EngineRunResult:
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix=f'paal_pyperf_{entry.name}_') as tmp:
        out_json = os.path.join(tmp, 'pyperf.json')
        facts_json = os.path.join(tmp, 'facts.json')

        env = dict(os.environ)
        py_parts = [_HOOK_DIR, _REPO_ROOT]
        if existing := env.get('PYTHONPATH'):
            py_parts.append(existing)
        env['PYTHONPATH'] = os.pathsep.join(py_parts)
        if hash_seed is not None:
            env['PYTHONHASHSEED'] = hash_seed

        if entry.is_command:
            cmd = [
                python,
                entry.runscript,
                *entry.extra_opts,
                '--quiet',
                '--processes', '1',
                '--values', str(values),
                '--warmups', str(warmups),
                '--min-time', str(min_time),
                '--output', out_json,
            ]
            if engine != 'ceval':
                env[_ENV_ENGINE] = engine
                env[_ENV_MODE] = 'command_child'
                env[_ENV_THRESHOLD] = str(threshold)
                # Always 0 workers for short-lived command subprocesses so startup doesn't spawn worker pools.
                env[_ENV_WORKERS] = '0'
                cmd.extend([
                    '--inherit-environ',
                    ','.join([
                        'PYTHONPATH',
                        'PYTHONHASHSEED',
                        _ENV_ENGINE,
                        _ENV_MODE,
                        _ENV_THRESHOLD,
                        _ENV_WORKERS,
                    ]),
                ])
        else:
            cmd = [
                python,
                entry.runscript,
                *entry.extra_opts,
                '--in-process',
                '--quiet',
                '--processes', '1',
                '--values', str(values),
                '--warmups', str(warmups),
                '--min-time', str(min_time),
                '--output', out_json,
            ]
            if engine != 'ceval':
                env[_ENV_ENGINE] = engine
                env[_ENV_MODE] = 'inprocess'
                env[_ENV_THRESHOLD] = str(threshold)
                env[_ENV_WORKERS] = str(compile_workers)
                env[_ENV_SETTLE_TIMEOUT] = str(settle_timeout_s)
                env[_ENV_FACTS_OUT] = facts_json

        try:
            proc = subprocess.run(
                cmd,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return EngineRunResult(
                manifest_name=entry.name,
                engine=engine,
                status='timeout',
                elapsed_s=time.monotonic() - started,
                error=f'timed out after {timeout_s:.0f}s',
            )

        elapsed = time.monotonic() - started
        facts: dict[str, ta.Any] = {}
        if os.path.isfile(facts_json):
            try:
                with open(facts_json, encoding='utf-8') as f:
                    facts = json.load(f)
            except (OSError, json.JSONDecodeError):
                pass

        if proc.returncode != 0 or not os.path.isfile(out_json):
            tail = (proc.stderr or proc.stdout or '').strip().splitlines()[-8:]
            err_msg = f'exit {proc.returncode}: ' + ' | '.join(tail)
            return EngineRunResult(
                manifest_name=entry.name,
                engine=engine,
                status='fail',
                elapsed_s=elapsed,
                facts=facts,
                error=err_msg[:500],
            )

        try:
            sub_results = _parse_pyperf_json(out_json, entry)
        except Exception as exc:  # noqa: BLE001
            return EngineRunResult(
                manifest_name=entry.name,
                engine=engine,
                status='fail',
                elapsed_s=elapsed,
                facts=facts,
                error=f'failed to parse pyperf JSON: {exc}',
            )

        return EngineRunResult(
            manifest_name=entry.name,
            engine=engine,
            status='ok',
            elapsed_s=elapsed,
            sub_results=sub_results,
            facts=facts,
        )


##
# Formatting, geometric means, and comparison


def _format_time(seconds: float) -> str:
    if seconds >= 1.0:
        return f'{seconds:7.3f} s '
    if seconds >= 1e-3:
        return f'{seconds * 1e3:7.2f} ms'
    if seconds >= 1e-6:
        return f'{seconds * 1e6:7.2f} us'
    return f'{seconds * 1e9:7.1f} ns'


def _geomean(ratios: ta.Sequence[float]) -> float | None:
    valid = [r for r in ratios if r > 0.0 and math.isfinite(r)]
    if not valid:
        return None
    return math.exp(sum(math.log(r) for r in valid) / len(valid))


def _stat_value(res: SubBenchResult, stat: str) -> float:
    if stat == 'median':
        return res.median
    if stat == 'min':
        return res.minimum
    return res.mean


def _print_report(
        columns: ta.Sequence[str],
        runs: ta.Mapping[str, ta.Mapping[str, EngineRunResult]],
        entries: ta.Sequence[BenchmarkEntry],
        *,
        stat: str,
        interp_line: str,
) -> None:
    # Build ordered list of sub-benchmarks seen across any column.
    sub_order: list[str] = []
    sub_seen: set[str] = set()
    sub_meta: dict[str, tuple[str, tuple[str, ...], bool]] = {}
    by_col_sub: dict[str, dict[str, SubBenchResult]] = {c: {} for c in columns}

    for entry in entries:
        found_any = False
        for col in columns:
            run = runs.get(entry.name, {}).get(col)
            if run is None:
                continue
            for sr in run.sub_results:
                found_any = True
                by_col_sub[col][sr.name] = sr
                if sr.name not in sub_seen:
                    sub_seen.add(sr.name)
                    sub_order.append(sr.name)
                    sub_meta[sr.name] = (entry.name, entry.tags, entry.is_command)
        if not found_any and entry.name not in sub_seen:
            sub_seen.add(entry.name)
            sub_order.append(entry.name)
            sub_meta[entry.name] = (entry.name, entry.tags, entry.is_command)

    name_w = max(24, max((len(n) for n in sub_order), default=24) + 2)
    base_col = columns[0]
    other_cols = columns[1:]
    ratio_w = max(16, max((len(c) + len(base_col) + 3 for c in other_cols), default=16))

    print()
    print(interp_line)
    print(f'stat: {stat} (ratios < 1.00x mean faster than {base_col})')
    hdr = (
        f'{"benchmark":<{name_w}}'
        + ''.join(f'{c:>13}' for c in columns)
        + ''.join(f'{c + "/" + base_col:>{ratio_w}}' for c in other_cols)
    )
    print(hdr)
    print('-' * len(hdr))

    inproc_ratios: dict[str, list[float]] = {c: [] for c in other_cols}
    all_ratios: dict[str, list[float]] = {c: [] for c in other_cols}
    tag_ratios: dict[str, dict[str, list[float]]] = {}
    per_col_ratios: dict[str, list[tuple[float, str]]] = {c: [] for c in other_cols}

    for sname in sub_order:
        mname, tags, is_cmd = sub_meta[sname]
        label = f'{sname} [cmd]' if is_cmd else sname
        base_sr = by_col_sub[base_col].get(sname)
        base_v = _stat_value(base_sr, stat) if base_sr is not None else None

        time_cells: list[str] = []
        ratio_cells: list[str] = []
        for col in columns:
            sub = by_col_sub[col].get(sname)
            if sub is not None:
                v = _stat_value(sub, stat)
                time_cells.append(f'{_format_time(v):>13}')
            else:
                run = runs.get(mname, {}).get(col)
                st = run.status.upper() if run is not None else 'MISS'
                time_cells.append(f'{st:>13}')
            if col != base_col:
                if sub is not None and base_v is not None and base_v > 0:
                    ratio = _stat_value(sub, stat) / base_v
                    ratio_cells.append(f'{ratio:{ratio_w - 1}.2f}x')
                    all_ratios[col].append(ratio)
                    if not is_cmd:
                        inproc_ratios[col].append(ratio)
                        per_col_ratios[col].append((ratio, sname))
                    for tag in (tags or ('other',)):
                        tag_ratios.setdefault(tag, {c: [] for c in other_cols})[col].append(ratio)
                else:
                    ratio_cells.append(f'{"-":>{ratio_w}}')

        print(f'{label:<{name_w}}' + ''.join(time_cells) + ''.join(ratio_cells))

    print('-' * len(hdr))

    def _print_geomean_row(title: str, bucket: ta.Mapping[str, list[float]]) -> None:
        cells = ''.join(f'{"":>13}' for _ in columns)
        rcells = []
        for c in other_cols:
            gm = _geomean(bucket.get(c, []))
            if gm is not None:
                s = f'{gm:.3f}x ({len(bucket[c])})'
                rcells.append(f'{s:>{ratio_w}}')
            else:
                rcells.append(f'{"-":>{ratio_w}}')
        print(f'{title:<{name_w}}{cells}' + ''.join(rcells))

    _print_geomean_row('geomean (in-process)', inproc_ratios)
    if any(sub_meta[s][2] for s in sub_order):
        _print_geomean_row('geomean (all)', all_ratios)

    if len(tag_ratios) > 1:
        print()
        print('Geometric mean by tag:')
        for tag in sorted(tag_ratios):
            _print_geomean_row(f'  tag:{tag}', tag_ratios[tag])

    # Engine diagnostics summary
    print()
    for col in columns:
        ok = sum(1 for e in entries if (r := runs.get(e.name, {}).get(col)) and r.status == 'ok')
        fails = [(e.name, runs[e.name][col]) for e in entries
                 if e.name in runs and col in runs[e.name] and runs[e.name][col].status != 'ok']
        tot_compiles = 0
        tot_opt = 0
        tot_deopts = 0
        tot_kb = 0
        refused_agg: dict[str, int] = {}
        err_list: list[tuple[str, str]] = []
        still_list: list[str] = []
        for e in entries:
            r = runs.get(e.name, {}).get(col)
            if r is None or not r.facts:
                continue
            f = r.facts
            tot_compiles += int(f.get('compiles', 0))
            tot_opt += int(f.get('optimized_compiles', 0))
            tot_deopts += int(f.get('deopts', 0))
            tot_kb += int(f.get('code_kb', 0))
            for rk, rv in (f.get('hir_refused') or {}).items():
                refused_agg[rk] = refused_agg.get(rk, 0) + int(rv)
            for err in (f.get('hir_errors') or ()):
                err_list.append((e.name, str(err)))
            for sc in (f.get('still_compiling') or ()):
                still_list.append(f'{e.name}:{sc}')
        summary = f'{col}: {ok}/{len(entries)} manifest benchmarks ok'
        if col != 'ceval':
            summary += f'; {tot_compiles} compiles ({tot_opt} opt), {tot_kb} KB code, {tot_deopts} deopts'
        print(summary)
        if fails:
            for fname, fr in fails:
                print(f'  FAIL {fname} ({fr.status}): {fr.error}')
        if refused_agg:
            top_ref = sorted(refused_agg.items(), key=lambda kv: -kv[1])[:8]
            print('  refused: ' + ', '.join(f'{k}={v}' for k, v in top_ref))
        if err_list:
            print(f'  hir_errors ({len(err_list)}):')
            for ename, emsg in err_list[:10]:
                print(f'    {ename}: {emsg}')
        if still_list:
            print(f'  still_compiling ({len(still_list)}): {", ".join(still_list[:10])}')

    # Highlight best & worst for the last JIT column (typically 'hir direct')
    if other_cols:
        focus = other_cols[-1]
        ranked = sorted(per_col_ratios[focus])
        if len(ranked) >= 6:
            print(f'\nFastest {focus} vs {base_col}: ' + ', '.join(f'{n}={r:.2f}x' for r, n in ranked[:8]))
            print(f'Slowest {focus} vs {base_col}: ' + ', '.join(f'{n}={r:.2f}x' for r, n in ranked[-8:][::-1]))


def _save_json(
        path: str,
        *,
        columns: ta.Sequence[str],
        interp_line: str,
        runs: ta.Mapping[str, ta.Mapping[str, EngineRunResult]],
) -> None:
    payload = {
        'interpreter': interp_line,
        'columns': list(columns),
        'runs': {
            mname: {col: dc.asdict(res) for col, res in col_map.items()}
            for mname, col_map in runs.items()
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, indent=2)


def _compare_json(path_a: str, path_b: str, *, column: str | None, stat: str) -> None:
    with open(path_a, encoding='utf-8') as f:
        doc_a = json.load(f)
    with open(path_b, encoding='utf-8') as f:
        doc_b = json.load(f)

    cols_a = doc_a.get('columns') or []
    cols_b = doc_b.get('columns') or []
    target = column or (cols_b[-1] if cols_b else 'hir direct')

    def _extract(doc: dict[str, ta.Any], col: str) -> dict[str, tuple[float, bool]]:
        out: dict[str, tuple[float, bool]] = {}
        for col_map in (doc.get('runs') or {}).values():
            run = col_map.get(col)
            if not run or run.get('status') != 'ok':
                continue
            for sr in run.get('sub_results') or []:
                key = 'minimum' if stat == 'min' else stat
                out[sr['name']] = (float(sr[key]), bool(sr.get('is_command')))
        return out

    a_vals = _extract(doc_a, target)
    b_vals = _extract(doc_b, target)
    a_ceval = _extract(doc_a, 'ceval') if 'ceval' in cols_a else {}
    b_ceval = _extract(doc_b, 'ceval') if 'ceval' in cols_b else {}

    names = sorted(set(a_vals) & set(b_vals))
    if not names:
        raise SystemExit(f'no overlapping benchmarks for column {target!r} between {path_a} and {path_b}')

    name_w = max(24, max(len(n) for n in names) + 2)
    print(f'Comparing {target!r} ({stat}):')
    print(f'  A: {path_a}')
    print(f'  B: {path_b}')
    print(f'{"benchmark":<{name_w}}{"A":>13}{"B":>13}{"B/A":>10}{"A/ceval":>10}{"B/ceval":>10}')
    print('-' * (name_w + 56))

    inproc_ba: list[float] = []
    all_ba: list[float] = []
    for n in names:
        va, is_cmd = a_vals[n]
        vb, _ = b_vals[n]
        ba = vb / va if va > 0 else float('nan')
        all_ba.append(ba)
        if not is_cmd:
            inproc_ba.append(ba)
        ac = f'{va / a_ceval[n][0]:9.2f}x' if n in a_ceval and a_ceval[n][0] > 0 else f'{"-":>10}'
        bc = f'{vb / b_ceval[n][0]:9.2f}x' if n in b_ceval and b_ceval[n][0] > 0 else f'{"-":>10}'
        print(f'{n:<{name_w}}{_format_time(va):>13}{_format_time(vb):>13}{ba:9.2f}x{ac}{bc}')
    print('-' * (name_w + 56))
    if (gm := _geomean(inproc_ba)) is not None:
        print(f'{"geomean (in-process)":<{name_w}}{"":>26}{gm:9.3f}x  ({len(inproc_ba)} benches)')
    if (gm_all := _geomean(all_ba)) is not None and len(all_ba) != len(inproc_ba):
        print(f'{"geomean (all)":<{name_w}}{"":>26}{gm_all:9.3f}x  ({len(all_ba)} benches)')


def _interpreter_line_for(python: str) -> str:
    if os.path.realpath(python) == os.path.realpath(sys.executable):
        return interpreter_build()
    proc = subprocess.run(
        [python, '-c', 'from paal.tools.interpreter import interpreter_build; print(interpreter_build())'],
        env={**os.environ, 'PYTHONPATH': _REPO_ROOT},
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return interpreter_build()


def _parse_args(argv: ta.Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog='python -m paal.tools.bench_pyperf',
        description='Run upstream pyperformance benchmarks across ceval, rote, hir hookless, and hir direct.',
    )
    p.add_argument('benchmarks', nargs='*', help='Specific MANIFEST benchmark names to run (default: all).')
    p.add_argument('--list', action='store_true', help='List all MANIFEST benchmarks and their tags, then exit.')
    p.add_argument('--setup-venv', action='store_true', help='Create/update .venv-pyperf and install benchmark deps.')
    p.add_argument('--venv', default=_DEFAULT_VENV, help=f'Path to pyperformance venv (default: {_DEFAULT_VENV}).')
    p.add_argument('--python', default=None, help='Explicit Python executable to run benchmarks with.')
    p.add_argument('--group', action='append', default=[], help='Filter to benchmarks with this tag (repeatable).')
    p.add_argument('--exclude', action='append', default=[], help='Exclude benchmark name or tag (repeatable).')
    p.add_argument(
        '--columns',
        default=','.join(COLUMNS),
        help=f'Comma-separated engines to run (default: {",".join(COLUMNS)}).',
    )
    p.add_argument('--fast', action='store_true', help='Faster, rougher run (values=3, warmups=1, min-time=0.05).')
    p.add_argument('--rigorous', action='store_true', help='More samples per benchmark (values=10, warmups=3).')
    p.add_argument('--values', type=int, default=None, help='Number of timed pyperf values per benchmark (default: 5).')
    p.add_argument('--warmups', type=int, default=None, help='Number of pyperf warmup values after JIT settle.')
    p.add_argument('--min-time', type=float, default=None, help='pyperf --min-time in seconds (default: 0.1).')
    default_workers = min(8, max(1, (os.cpu_count() or 2) // 4))
    p.add_argument('--threshold', type=int, default=2, help='paal.install(threshold=...) (default: 2).')
    p.add_argument(
        '--compile-workers',
        type=int,
        default=default_workers,
        help=f'paal.install(compile_workers=...) for in-process warmup (default: {default_workers}).',
    )
    p.add_argument('--settle-timeout', type=float, default=60.0, help='Max seconds to settle JIT per sub-benchmark.')
    p.add_argument('--timeout', type=float, default=180.0, help='Max seconds per (benchmark, engine) subprocess.')
    p.add_argument('--hash-seed', default='0', help='PYTHONHASHSEED for workers ("random" for randomized).')
    p.add_argument('--stat', choices=('mean', 'median', 'min'), default='mean', help='Statistic for table & ratios.')
    p.add_argument('--json-out', default=None, help='Save full results + JIT diagnostics to JSON file.')
    p.add_argument('--compare', nargs=2, metavar=('A_JSON', 'B_JSON'), help='Compare two saved JSON result files.')
    p.add_argument('--compare-column', default=None, help='Column to compare with --compare (default: last column).')
    p.add_argument('-q', '--quiet', action='store_true', help='Suppress per-benchmark progress lines on stderr.')
    return p.parse_args(argv)


def main(argv: ta.Sequence[str] | None = None) -> None:
    args = _parse_args(argv)

    if args.compare:
        _compare_json(args.compare[0], args.compare[1], column=args.compare_column, stat=args.stat)
        return

    if args.setup_venv:
        setup_venv(args.venv, args.python)
        if not args.benchmarks and not args.group and not args.list:
            return

    entries = load_manifest()
    if args.list:
        for e in entries:
            tags = ','.join(e.tags) if e.tags else '-'
            kind = ' [cmd]' if e.is_command else ''
            print(f'{e.name:34} tags={tags:16} opts={" ".join(e.extra_opts)}{kind}')
        print(f'\nTotal: {len(entries)} MANIFEST benchmarks')
        return

    if not testing.native_backend():
        raise SystemExit('no native backend for this arch; JIT modes unavailable')

    columns = tuple(c.strip() for c in args.columns.split(',') if c.strip())
    if not columns or not set(columns) <= set(COLUMNS):
        raise SystemExit(f'--columns must be a subset of: {", ".join(COLUMNS)}')

    python = args.python or os.path.join(args.venv, 'bin', 'python')
    if not os.path.isfile(python):
        raise SystemExit(
            f'pyperformance python not found at {python}\n'
            f'Run with --setup-venv first to create {args.venv}.',
        )

    selected = filter_benchmarks(entries, names=args.benchmarks, groups=args.group, excludes=args.exclude)
    if not selected:
        raise SystemExit('no benchmarks matched filters')

    if args.fast:
        values = args.values if args.values is not None else 3
        warmups = args.warmups if args.warmups is not None else 1
        min_time = args.min_time if args.min_time is not None else 0.05
    elif args.rigorous:
        values = args.values if args.values is not None else 10
        warmups = args.warmups if args.warmups is not None else 3
        min_time = args.min_time if args.min_time is not None else 0.1
    else:
        values = args.values if args.values is not None else 5
        warmups = args.warmups if args.warmups is not None else 2
        min_time = args.min_time if args.min_time is not None else 0.1

    hash_seed = None if args.hash_seed == 'random' else str(args.hash_seed)
    interp_line = _interpreter_line_for(python)

    runs: dict[str, dict[str, EngineRunResult]] = {}
    t_suite = time.monotonic()
    total_jobs = len(selected) * len(columns)
    done = 0

    for idx, entry in enumerate(selected, 1):
        runs[entry.name] = {}
        ceval_sub: dict[str, float] = {}
        for col in columns:
            done += 1
            if not args.quiet:
                print(
                    f'[{idx}/{len(selected)} {done}/{total_jobs}] {entry.name} ({col}) ... ',
                    end='',
                    file=sys.stderr,
                    flush=True,
                )
            res = run_one(
                entry,
                col,
                python=python,
                values=values,
                warmups=warmups,
                min_time=min_time,
                threshold=args.threshold,
                compile_workers=args.compile_workers,
                settle_timeout_s=args.settle_timeout,
                timeout_s=args.timeout,
                hash_seed=hash_seed,
            )
            runs[entry.name][col] = res
            if col == columns[0] and res.status == 'ok':
                for sr in res.sub_results:
                    ceval_sub[sr.name] = _stat_value(sr, args.stat)
            if not args.quiet:
                if res.status == 'ok':
                    if len(res.sub_results) == 1:
                        sr = res.sub_results[0]
                        v = _stat_value(sr, args.stat)
                        ratio_s = ''
                        if col != columns[0] and sr.name in ceval_sub and ceval_sub[sr.name] > 0:
                            ratio_s = f' ({v / ceval_sub[sr.name]:.2f}x)'
                        extra = ''
                        if res.facts:
                            extra = f' [{res.facts.get("compiles", 0)}c, {res.facts.get("deopts", 0)}d]'
                        print(f'{_format_time(v).strip()}{ratio_s} in {res.elapsed_s:.1f}s{extra}',
                              file=sys.stderr, flush=True)
                    else:
                        print(f'{len(res.sub_results)} sub-benches in {res.elapsed_s:.1f}s',
                              file=sys.stderr, flush=True)
                else:
                    print(f'{res.status.upper()} ({res.elapsed_s:.1f}s): {res.error}',
                          file=sys.stderr, flush=True)

        # Checkpoint JSON incrementally after every benchmark so partial runs are never lost.
        if args.json_out:
            _save_json(args.json_out, columns=columns, interp_line=interp_line, runs=runs)

    if not args.quiet:
        print(f'\nCompleted {total_jobs} runs in {time.monotonic() - t_suite:.1f}s', file=sys.stderr, flush=True)

    _print_report(columns, runs, selected, stat=args.stat, interp_line=interp_line)


if __name__ == '__main__':
    main()
