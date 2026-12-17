"""real.py MODE WORKLOAD ENGINE [OUT [UNITS]]   MODE: time | step | perf     ENGINE: ceval | rote | hir | hookless"""
import gc
import json
import sys
import time
import os; sys.path.insert(0, os.getcwd())
from paal import install
from paal.runtime import _RUNTIME
from paal.testing import wait_jit_idle
from paal.tools.bench import bench
from paal.tools import footprint
from paal.tools.bench.bench_real import REAL_WORKLOADS


WORKERS = 4
THRESHOLD = 20


def _install(engine):
    if engine == 'rote':
        install(threshold=THRESHOLD, engine='rote', compile_workers=WORKERS)
    elif engine == 'hir':
        install(threshold=THRESHOLD, engine='hir', compile_workers=WORKERS)
    elif engine == 'hookless':
        install(threshold=THRESHOLD, engine='hir', hookless=True, compile_workers=WORKERS)


def _unit_time(fn, a, rounds=7, reps=None):
    best = None
    for _ in range(rounds):
        t = time.perf_counter()
        fn(a)
        d = time.perf_counter() - t
        best = d if best is None or d < best else best
    return best / a


def run_time(name, engine, out):
    src, arg = REAL_WORKLOADS[name]
    fn, a = bench._make(src, arg)
    for _ in range(200):
        fn(a)
    base = _unit_time(fn, a, rounds=15)
    res = {'name': name, 'engine': engine, 'ceval_before_us': base * 1e6, 'curve': []}
    if engine != 'ceval':
        t0 = time.monotonic()
        _install(engine)
        window = 2.0
        quiet = 0
        units = 0
        while True:
            w0 = time.monotonic()
            n = 0
            c0 = _RUNTIME.compiles
            while time.monotonic() - w0 < window:
                fn(a)
                n += a
            w1 = time.monotonic()
            units += n
            res['curve'].append({
                't': round(w1 - t0, 2), 'us': (w1 - w0) / n * 1e6, 'units': units, 'compiles': _RUNTIME.compiles,
            })
            wait_jit_idle()
            if _RUNTIME.compiles == c0:
                quiet += 1
            else:
                quiet = 0
            if quiet >= 4 or w1 - t0 > 900:
                break
        res['settle_s'] = round(time.monotonic() - t0, 1)
        res['compiles'] = _RUNTIME.compiles
        wait_jit_idle()
    res['us'] = min(_unit_time(fn, a, rounds=15) for _ in range(3)) * 1e6
    # ... and the mean over many calls (docs/72): the best round leaves out what happens every so many - a
    # collection, a batch of deferred frees - which is part of what a unit costs
    calls = 1500
    t = time.perf_counter()
    for _ in range(calls):
        fn(a)
    res['mean_us'] = (time.perf_counter() - t) / (calls * a) * 1e6
    kinds = {}
    try:
        for ref, md in list(_RUNTIME._compiled_metadata._entries.values()):
            if ref() is not None:
                k = (md or {}).get('kind')
                kinds[k] = kinds.get(k, 0) + 1
    except Exception as e:  # noqa
        kinds = {'error': repr(e)}
    res['kinds'] = {str(k): v for k, v in kinds.items()}
    json.dump(res, open(out, 'w'))
    print(name, engine, f"{res['us']:.1f} us, mean {res['mean_us']:.1f}  (ceval before install {res['ceval_before_us']:.1f})", res.get('settle_s'), res['kinds'], flush=True)


def _idle(limit=1800.0):
    """Insist that the JIT is idle - nothing queued, compiling, or owed late (docs/56) - however long that takes."""
    t0 = time.monotonic()
    while not wait_jit_idle(timeout=60.0):
        if time.monotonic() - t0 > limit:
            raise SystemExit('the JIT did not go idle: not a settled state to measure')


def run_step(name, engine, out, units):
    def prepare():
        src, arg = REAL_WORKLOADS[name]
        fn, a = bench._make(src, arg)
        for _ in range(200):
            fn(a)
        if engine != 'ceval':
            _install(engine)
            quiet = 0
            t0 = time.monotonic()
            while quiet < 4 and time.monotonic() - t0 < 900:
                c0 = _RUNTIME.compiles
                w0 = time.monotonic()
                while time.monotonic() - w0 < 2.0:
                    fn(a)
                _idle()
                quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
        # The stepped stretch must hold no compile, and should hold no collection's leftovers (docs/72). A cyclic
        # collection frees the storage of the dicts it clears through QSBR's delayed queue - some 30,000 frees a
        # collection for sql_render, a third again of a unit's instructions over four units - and the main thread
        # pays them at a later check for pending work: inside the stretch, in half of sql_render's measurements
        # once pending work was run after calls. So: idle (insisted on - on a loaded machine wait_jit_idle's own
        # deadline passes), a warm-up, idle still - or again; then a collection, and calls enough for what it
        # queued to have been paid before the stretch begins.
        for _ in range(8):
            c0 = _RUNTIME.compiles if engine != 'ceval' else 0
            for _ in range(30):
                fn(units)
            if engine == 'ceval':
                break
            _idle()
            if _RUNTIME.compiles == c0:
                break
        gc.collect()
        for _ in range(30):
            fn(units)
        return lambda: fn(units)
    fp = footprint.measure(prepare, max_instructions=400_000_000)
    res = {
        'name': name, 'engine': engine, 'units': units, 'instructions': fp.instructions,
        'regions': [(r.name, r.instructions, r.lines, r.pages) for r in fp.regions],
        'c_functions': [(c.library, c.name, c.instructions) for c in fp.c_functions],
        'functions': [(f.qualname, f.kind, f.size, f.instructions, f.executed) for f in fp.functions],
    }
    json.dump(res, open(out, 'w'))
    print(name, engine, 'instructions/unit', fp.instructions / units, [(r.name, r.instructions) for r in fp.regions][:5], flush=True)


def run_perf(name, engine, seconds=15):
    """The settled workload under `perf stat`, by itself (needs bare metal: the container refuses the syscall).
    perfx.py is the fuller one: the three engines, per unit of work, more events."""
    import os
    import subprocess
    src, arg = REAL_WORKLOADS[name]
    fn, a = bench._make(src, arg)
    for _ in range(200):
        fn(a)
    if engine != 'ceval':
        _install(engine)
        quiet = 0
        t0 = time.monotonic()
        while quiet < 4 and time.monotonic() - t0 < 900:
            c0 = _RUNTIME.compiles
            w0 = time.monotonic()
            while time.monotonic() - w0 < 2.0:
                fn(a)
            wait_jit_idle()
            quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
    events = 'instructions,cycles,L1-icache-load-misses,iTLB-load-misses,branch-misses,branches'
    perf = subprocess.Popen(['perf', 'stat', '-e', events, '-p', str(os.getpid()), '--', 'sleep', str(seconds)])
    n = 0
    while perf.poll() is None:
        fn(a)
        n += a
    print(f'{name} {engine}: {n} units of work in the {seconds} s measured', flush=True)


if __name__ == '__main__':
    mode, name, engine = sys.argv[1:4]
    if mode == 'time':
        run_time(name, engine, sys.argv[4])
    elif mode == 'perf':
        run_perf(name, engine)
    else:
        run_step(name, engine, sys.argv[4], int(sys.argv[5]))
