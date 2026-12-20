"""
Site hook for paal.tools.bench_pyperf worker subprocesses.

Prepended to PYTHONPATH only when bench_pyperf spawns a pyperformance benchmark script so the benchmark runs as its own
`__main__` module (preserving multiprocessing/pickling semantics) while bench_pyperf either:
  - installs and settles a paal JIT engine (`mode='inprocess'` / `mode='command_child'`),
  - enables CinderX's JIT (`cinderx.jit.auto()`) and warms/drains background compiles (`mode='cinderx_inprocess'` /
    `mode='cinderx_command_child'`), or
  - runs a time-bounded pre-calibration warmup for external JIT runtimes (`mode='external_inprocess'`, e.g. PyPy or
    GraalPy) without importing `paal`, so pyperf calibrates `loops` and measures at steady-state JIT speed.

Deliberately avoids importing `paal` or `cinderx` (or stdlib modules like `pickle`) at startup for in-process
benchmarks: benchmarks like `pickle_pure_python` block `_pickle` before importing `pickle` inside `__main__`, so the
JIT extension is only imported lazily once the benchmark calls `InProcessManager.create_bench()`.
"""
import atexit
import os


def _warmup_external_task(task_func, dummy_task, warmup_s):
    import time  # noqa: PLC0415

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


def _activate_cinderx_inprocess() -> None:
    import importlib  # noqa: PLC0415
    import json  # noqa: PLC0415

    os.environ.pop('PAAL_PYPERF_ENGINE', None)
    os.environ.pop('PAAL_PYPERF_MODE', None)
    warmup_s = float(os.environ.pop('PAAL_PYPERF_EXT_WARMUP', '2.0'))
    facts_out = os.environ.pop('PAAL_PYPERF_FACTS_OUT', '')

    inproc_mod = importlib.import_module('pyperf._inprocess_manager')
    worker_mod = importlib.import_module('pyperf._worker')
    inproc_cls = inproc_mod.InProcessManager
    orig_create_bench = inproc_cls.create_bench
    state = {'installed': False}

    def _dump_cinderx_facts(cj):
        if not facts_out:
            return
        try:
            funcs = cj.get_compiled_functions()
            code_bytes = sum(int(cj.get_compiled_size(fn)) for fn in funcs)
            facts = {
                'compiles': len(funcs),
                'code_kb': code_bytes // 1024,
                'compile_time_ms': int(cj.get_compilation_time()),
            }
            with open(facts_out, 'w', encoding='utf-8') as f:
                json.dump(facts, f)
        except Exception:  # noqa: BLE001
            return

    def patched_cinderx_create_bench(self):
        cj = importlib.import_module('cinderx.jit')
        if not state['installed']:
            cj.auto()
            state['installed'] = True
            atexit.register(_dump_cinderx_facts, cj)

        task_name = str(getattr(self, '_task_name'))
        orig_task_func = getattr(self, '_task_func')
        func_meta = getattr(self, '_func_metadata')
        dummy_task = worker_mod.WorkerProcessTask(self.runner, task_name, orig_task_func, func_meta)
        _warmup_external_task(orig_task_func, dummy_task, warmup_s)
        cj.wait_for_background_compiles()
        # One follow-up pass after background compiles drain in case newly compiled callers trigger further compiles.
        orig_task_func(dummy_task, 1)
        cj.wait_for_background_compiles()
        return orig_create_bench(self)

    inproc_cls.create_bench = patched_cinderx_create_bench


def _activate_paal_command_child(engine: str) -> None:
    import paal  # noqa: PLC0415

    threshold = int(os.environ.get('PAAL_PYPERF_THRESHOLD', '2'))
    compile_workers = int(os.environ.get('PAAL_PYPERF_WORKERS', '0'))
    if engine == 'rote':
        paal.install(engine='rote', threshold=threshold, compile_workers=compile_workers)
    elif engine == 'hir hookless':
        paal.install(
            engine='hir',
            hookless=True,
            direct_entries=True,
            threshold=threshold,
            compile_workers=compile_workers,
        )
    elif engine == 'hir direct':
        paal.install(
            engine='hir',
            hookless=False,
            direct_entries=True,
            threshold=threshold,
            compile_workers=compile_workers,
        )
    else:
        raise ValueError(f'unknown engine: {engine!r}')
    atexit.register(paal.shutdown)


def _activate() -> None:
    engine = os.environ.get('PAAL_PYPERF_ENGINE', '')
    if not engine or engine == 'ceval':
        return
    mode = os.environ.get('PAAL_PYPERF_MODE', 'inprocess')
    if mode == 'command_child':
        _activate_paal_command_child(engine)
        return

    if mode == 'cinderx_command_child':
        import importlib  # noqa: PLC0415

        cj = importlib.import_module('cinderx.jit')
        cj.auto()
        return

    if mode == 'cinderx_inprocess':
        _activate_cinderx_inprocess()
        return

    if mode == 'external_inprocess':
        import importlib  # noqa: PLC0415

        os.environ.pop('PAAL_PYPERF_ENGINE', None)
        os.environ.pop('PAAL_PYPERF_MODE', None)
        warmup_s = float(os.environ.pop('PAAL_PYPERF_EXT_WARMUP', '0.0'))

        inproc_mod = importlib.import_module('pyperf._inprocess_manager')
        worker_mod = importlib.import_module('pyperf._worker')
        inproc_cls = inproc_mod.InProcessManager
        orig_create_bench = inproc_cls.create_bench

        def patched_external_create_bench(self):
            task_name = str(getattr(self, '_task_name'))
            orig_task_func = getattr(self, '_task_func')
            func_meta = getattr(self, '_func_metadata')
            dummy_task = worker_mod.WorkerProcessTask(self.runner, task_name, orig_task_func, func_meta)
            _warmup_external_task(orig_task_func, dummy_task, warmup_s)
            return orig_create_bench(self)

        inproc_cls.create_bench = patched_external_create_bench
        return

    import importlib  # noqa: PLC0415

    # Save config before clearing env vars so benchmark child processes (e.g. multiprocessing.Pool) stay unaffected.
    cfg = {
        'engine': os.environ.pop('PAAL_PYPERF_ENGINE', ''),
        'mode': os.environ.pop('PAAL_PYPERF_MODE', 'inprocess'),
        'threshold': int(os.environ.get('PAAL_PYPERF_THRESHOLD', '2')),
        'compile_workers': int(os.environ.get('PAAL_PYPERF_WORKERS', '0')),
        'settle_timeout_s': float(os.environ.get('PAAL_PYPERF_SETTLE_TIMEOUT', '60.0')),
        'timeout_s': float(os.environ.get('PAAL_PYPERF_TIMEOUT', '0.0')),
        'facts_out': os.environ.pop('PAAL_PYPERF_FACTS_OUT', ''),
    }

    inproc_mod = importlib.import_module('pyperf._inprocess_manager')
    inproc_cls = inproc_mod.InProcessManager
    orig_create_bench = inproc_cls.create_bench

    def patched_create_bench(self):
        bp = importlib.import_module('paal.tools.bench.bench_pyperf')
        return bp.run_inprocess_bench(self, orig_create_bench, cfg)

    inproc_cls.create_bench = patched_create_bench


_activate()
