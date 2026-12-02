"""
Site hook for paal.tools.bench_pyperf worker subprocesses.

Prepended to PYTHONPATH only when bench_pyperf spawns a pyperformance benchmark script so the benchmark runs as its own
`__main__` module (preserving multiprocessing/pickling semantics) while bench_pyperf either:
  - installs and settles a paal JIT engine (`mode='inprocess'` / `mode='command_child'`), or
  - runs a time-bounded pre-calibration warmup for external JIT runtimes (`mode='external_inprocess'`, e.g. PyPy or
    GraalPy) without importing `paal`, so pyperf calibrates `loops` and measures at steady-state JIT speed.

Deliberately avoids importing `paal` (or stdlib modules like `pickle`) at startup for in-process benchmarks: benchmarks
like `pickle_pure_python` block `_pickle` before importing `pickle` inside `__main__`, so `paal` is only imported
lazily once the benchmark calls `InProcessManager.create_bench()`.
"""
import importlib
import os
import time
import typing as ta


def _warmup_external_task(
        task_func: ta.Callable[[ta.Any, int], ta.Any],
        dummy_task: ta.Any,
        warmup_s: float,
) -> None:
    if warmup_s <= 0.0:
        return
    started = time.monotonic()
    deadline = started + warmup_s

    t0 = time.perf_counter()
    task_func(dummy_task, 1)
    one_s = max(time.perf_counter() - t0, 1e-9)

    if one_s >= warmup_s:
        return

    # Pick a batch size taking roughly ~50ms per call so fast benchmarks get lots of iterations while slow ones stay
    # within the warmup budget.
    if one_s < 1e-4:
        batch = 512
    elif one_s < 1e-3:
        batch = 64
    elif one_s < 1e-2:
        batch = 16
    elif one_s < 0.05:
        batch = max(2, int(0.05 / one_s))
    else:
        batch = 1

    while time.monotonic() < deadline:
        t1 = time.perf_counter()
        task_func(dummy_task, batch)
        dt = max(time.perf_counter() - t1, 1e-9)
        # Re-scale batch upward as the JIT speeds up so we don't spend all warmup time in Python loop overhead.
        if dt < 0.02 and batch < 65536:
            batch = min(65536, batch * 2)


def _activate() -> None:
    engine = os.environ.get('PAAL_PYPERF_ENGINE', '')
    if not engine or engine == 'ceval':
        return
    mode = os.environ.get('PAAL_PYPERF_MODE', 'inprocess')
    if mode == 'command_child':
        from paal.tools.bench_pyperf import activate_command_child

        activate_command_child()
        return

    if mode == 'external_inprocess':
        os.environ.pop('PAAL_PYPERF_ENGINE', None)
        os.environ.pop('PAAL_PYPERF_MODE', None)
        warmup_s = float(os.environ.pop('PAAL_PYPERF_EXT_WARMUP', '0.0'))

        inproc_mod = importlib.import_module('pyperf._inprocess_manager')
        worker_mod = importlib.import_module('pyperf._worker')
        inproc_cls = inproc_mod.InProcessManager
        orig_create_bench = inproc_cls.create_bench

        def patched_external_create_bench(self: ta.Any) -> ta.Any:
            task_name = str(getattr(self, '_task_name'))
            orig_task_func = getattr(self, '_task_func')
            func_meta = getattr(self, '_func_metadata')
            dummy_task = worker_mod.WorkerProcessTask(self.runner, task_name, orig_task_func, func_meta)
            _warmup_external_task(orig_task_func, dummy_task, warmup_s)
            return orig_create_bench(self)

        inproc_cls.create_bench = patched_external_create_bench
        return

    # Save config before clearing env vars so benchmark child processes (e.g. multiprocessing.Pool) stay unaffected.
    cfg = {
        'engine': os.environ.pop('PAAL_PYPERF_ENGINE', ''),
        'mode': os.environ.pop('PAAL_PYPERF_MODE', 'inprocess'),
        'threshold': int(os.environ.get('PAAL_PYPERF_THRESHOLD', '2')),
        'compile_workers': int(os.environ.get('PAAL_PYPERF_WORKERS', '0')),
        'settle_timeout_s': float(os.environ.get('PAAL_PYPERF_SETTLE_TIMEOUT', '60.0')),
        'facts_out': os.environ.pop('PAAL_PYPERF_FACTS_OUT', ''),
    }

    inproc_mod = importlib.import_module('pyperf._inprocess_manager')
    inproc_cls = inproc_mod.InProcessManager
    orig_create_bench = inproc_cls.create_bench

    def patched_create_bench(self: ta.Any) -> ta.Any:
        from paal.tools.bench_pyperf import run_inprocess_bench

        return run_inprocess_bench(self, orig_create_bench, cfg)

    inproc_cls.create_bench = patched_create_bench


_activate()
