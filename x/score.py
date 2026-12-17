"""score.py [WORKLOAD ...] [--engines ceval,rote,hir] [--seconds N] [--json PATH]

The real-code scoreboard (docs/70 section 1) in one command, for a machine with no `perf`: each `bench real` workload
settled under each engine - one process per cell, one after another - then timed, and on macOS counted: the process's
retired instructions and cycles over N seconds (default 8) of the workload, per unit of work (proc_pid_rusage: no
privileges needed; elsewhere those rows are left out - perfx.py is the tool where there is `perf`).

Needs nothing but `paal` from the directory it is run in - master will do - built, and the omcore dev dependency.
Run it with nothing else busy on the machine: a ratio taken beside another load is not one.
"""
import ctypes
import json
import os
import platform
import subprocess
import sys
import tempfile
import time


sys.path.insert(0, os.getcwd())

WORKERS = 4
THRESHOLD = 20
ENGINES = ('ceval', 'rote', 'hir')

# struct rusage_info_v4 (xnu, bsd/sys/resource.h): a 16-byte uuid, then 64-bit fields; ri_instructions is the 30th
# of them and ri_cycles the 31st. Read as 64-bit words that is words 31 and 32. The buffer is larger than any
# flavor's struct, and what comes back is checked against the clock before it is believed (_plausible).
_RUSAGE_INFO_V4 = 4
_INSTRUCTIONS_WORD = 31
_CYCLES_WORD = 32


def _counter():
    """A function returning (instructions, cycles) retired by this process so far, or None where there is none."""
    if sys.platform != 'darwin':
        return None
    fn = None
    for lib in (None, '/usr/lib/libproc.dylib'):
        try:
            fn = ctypes.CDLL(lib, use_errno=True).proc_pid_rusage
            break
        except (OSError, AttributeError):
            continue
    if fn is None:
        return None
    fn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    fn.restype = ctypes.c_int
    buf = (ctypes.c_uint64 * 128)()
    pid = os.getpid()

    def read():
        if fn(pid, _RUSAGE_INFO_V4, ctypes.byref(buf)) != 0:
            return None
        return buf[_INSTRUCTIONS_WORD], buf[_CYCLES_WORD]

    try:
        return read if read() is not None else None
    except Exception:  # noqa
        return None


def _plausible(instructions, cycles, cpu_seconds):
    """Are these two numbers a busy core's? (The offsets above are from the header, not from a run on this OS.)"""
    if instructions <= 0 or cycles <= 0 or cpu_seconds <= 0:
        return False
    ghz = cycles / cpu_seconds / 1e9
    return 0.5 <= ghz <= 8.0 and 0.2 <= instructions / cycles <= 12.0


def _install(engine):
    from paal import install
    if engine == 'rote':
        install(threshold=THRESHOLD, engine='rote', compile_workers=WORKERS)
    elif engine == 'hir':
        install(threshold=THRESHOLD, engine='hir', compile_workers=WORKERS)
    elif engine == 'hookless':
        install(threshold=THRESHOLD, engine='hir', hookless=True, compile_workers=WORKERS)
    elif engine != 'ceval':
        sys.exit(f'score: no engine {engine!r}')


def _settle(fn, a):
    from paal.runtime import _RUNTIME
    from paal.testing import wait_jit_idle
    quiet = 0
    t0 = time.monotonic()
    while quiet < 4 and time.monotonic() - t0 < 900:
        c0 = _RUNTIME.compiles
        w0 = time.monotonic()
        while time.monotonic() - w0 < 2.0:
            fn(a)
        wait_jit_idle()
        quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
    return round(time.monotonic() - t0, 1), _RUNTIME.compiles, quiet >= 4


def run_one(name, engine, seconds, out_path):
    from paal.tools.bench import bench
    from paal.tools.bench.bench_real import REAL_WORKLOADS
    src, arg = REAL_WORKLOADS[name]
    fn, a = bench._make(src, arg)
    for _ in range(200):
        fn(a)
    res = {'name': name, 'engine': engine}
    if engine != 'ceval':
        _install(engine)
        res['settle_s'], res['compiles'], res['settled'] = _settle(fn, a)
    best = None
    for _ in range(45):
        t = time.perf_counter()
        fn(a)
        d = time.perf_counter() - t
        best = d if best is None or d < best else best
    res['us'] = best / a * 1e6

    read = _counter()
    n = 0
    before = read() if read is not None else None
    cpu0, t0 = time.process_time(), time.perf_counter()
    while time.perf_counter() - t0 < seconds:
        fn(a)
        n += a
    t1, cpu1 = time.perf_counter(), time.process_time()
    after = read() if read is not None else None
    res['window_us'] = (t1 - t0) / n * 1e6
    res['busy'] = (cpu1 - cpu0) / (t1 - t0)
    if before is not None and after is not None:
        instructions, cycles = after[0] - before[0], after[1] - before[1]
        if _plausible(instructions, cycles, cpu1 - cpu0):
            res['instructions'], res['cycles'] = instructions / n, cycles / n
            res['ghz'] = cycles / (cpu1 - cpu0) / 1e9
        else:
            res['counter_refused'] = [instructions, cycles, cpu1 - cpu0]
    with open(out_path, 'w') as f:
        json.dump(res, f)
    sys.stdout.flush()
    os._exit(0)


def _fmt(v, ratio=False):
    if v is None:
        return '-'
    if ratio:
        return f'{v:.2f}x'
    if abs(v) >= 100:
        return f'{v:,.0f}'
    return f'{v:,.2f}'


def _machine():
    line = f'{platform.system()} {platform.release()}, {platform.machine()}'
    if sys.platform == 'darwin':
        try:
            line += ', ' + subprocess.run(
                ['sysctl', '-n', 'machdep.cpu.brand_string'], capture_output=True, text=True, timeout=10,
            ).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return line


def table(name, cells, engines):
    width = 34
    base = cells.get('ceval')

    def row(label, key, ratio=False):
        out = []
        for e in engines:
            v = cells.get(e, {}).get(key)
            if ratio:
                b = base.get(key) if base else None
                v = v / b if v is not None and b else None
            out.append(_fmt(v, ratio).rjust(12))
        print(label.ljust(width) + ''.join(out))

    print()
    print(f'{name}, per unit of work'.ljust(width) + ''.join(e.rjust(12) for e in engines))
    row('time, best of 45 (us)', 'us')
    row('   against the interpreter', 'us', ratio=True)
    row('time over the counted stretch (us)', 'window_us')
    row('   against the interpreter', 'window_us', ratio=True)
    if any('instructions' in cells.get(e, {}) for e in engines):
        row('instructions', 'instructions')
        row('   against the interpreter', 'instructions', ratio=True)
        row('cycles', 'cycles')
        row('   against the interpreter', 'cycles', ratio=True)
        print('instructions a cycle'.ljust(width) + ''.join(
            _fmt(c['instructions'] / c['cycles'] if 'cycles' in (c := cells.get(e, {})) else None).rjust(12)
            for e in engines))
        row('GHz while counting', 'ghz')
    row('threads busy', 'busy')
    row('settled after (s)', 'settle_s')
    row('compiles', 'compiles')
    for e in engines:
        c = cells.get(e, {})
        if c.get('settled') is False:
            print(f'   ({e}: STILL COMPILING after 900 s - not the steady state)')
        if 'counter_refused' in c:
            print(f'   ({e}: counters not believed - instructions, cycles, cpu seconds: {c["counter_refused"]})')


def main(argv):
    seconds = 8
    dump = None
    engines = list(ENGINES)
    if '--seconds' in argv:
        i = argv.index('--seconds')
        seconds = int(argv[i + 1])
        del argv[i:i + 2]
    if '--json' in argv:
        i = argv.index('--json')
        dump = argv[i + 1]
        del argv[i:i + 2]
    if '--engines' in argv:
        i = argv.index('--engines')
        engines = argv[i + 1].split(',')
        del argv[i:i + 2]
    if argv and argv[0] == '--one':
        run_one(argv[1], argv[2], seconds, argv[3])
        return
    from paal.tools.bench.bench_real import REAL_WORKLOADS
    from paal.tools.interpreter import interpreter_build
    names = argv or list(REAL_WORKLOADS)
    if not REAL_WORKLOADS or not set(names) <= set(REAL_WORKLOADS):
        sys.exit(f'score: workloads are {", ".join(REAL_WORKLOADS) or "none - omcore is not installed"}')
    head = [interpreter_build(), 'machine: ' + _machine()]
    try:
        head.append('tree: ' + subprocess.run(
            ['git', 'log', '-1', '--format=%h %s'], capture_output=True, text=True, timeout=10,
        ).stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    print('\n'.join(head), flush=True)
    results = {}
    with tempfile.TemporaryDirectory(prefix='score') as d:
        for name in names:
            cells = results[name] = {}
            for engine in engines:
                out = os.path.join(d, f'{name}_{engine}.json')
                print(f'score: {name} {engine} ...', file=sys.stderr, flush=True)
                r = subprocess.run([sys.executable, os.path.abspath(__file__), '--one', name, engine, out,
                                    '--seconds', str(seconds)])
                if r.returncode != 0 or not os.path.exists(out):
                    print(f'score: {name} {engine} failed (exit {r.returncode})', flush=True)
                    continue
                with open(out) as f:
                    cells[engine] = json.load(f)
            table(name, cells, engines)
            sys.stdout.flush()
    if dump:
        with open(dump, 'w') as f:
            json.dump(results, f)


if __name__ == '__main__':
    main(sys.argv[1:])
