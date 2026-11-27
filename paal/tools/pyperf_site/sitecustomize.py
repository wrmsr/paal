"""
Site hook for paal.tools.bench_pyperf worker subprocesses.

Prepended to PYTHONPATH only when bench_pyperf spawns a pyperformance benchmark script so the benchmark runs as its own
`__main__` module (preserving multiprocessing/pickling semantics) while bench_pyperf installs the requested JIT engine,
settles it to steady state before pyperf measures, and collects JIT diagnostics on exit.

Deliberately avoids importing `paal` (or stdlib modules like `pickle`) at startup for in-process benchmarks: benchmarks
like `pickle_pure_python` block `_pickle` before importing `pickle` inside `__main__`, so `paal` is only imported
lazily once the benchmark calls `InProcessManager.create_bench()`.
"""
import importlib
import os
import typing as ta


def _activate() -> None:
    engine = os.environ.get('PAAL_PYPERF_ENGINE', '')
    if not engine or engine == 'ceval':
        return
    mode = os.environ.get('PAAL_PYPERF_MODE', 'inprocess')
    if mode == 'command_child':
        from paal.tools.bench_pyperf import activate_command_child

        activate_command_child()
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
