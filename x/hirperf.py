"""hirperf.py PROGRAM [MODE ...] [--calls N] [--perf PATH] : where the cycles go - hardware counters around the timed calls.

For a machine with `perf` (Linux; the container this was written in has no counters at all - docs/81). For each MODE
- ceval, hir, direct (hir with direct entries), hookless; ceval, hir and direct unless said - a process of its own
warms the real program up until nothing compiles, stops the compile threads, and then makes N calls of the workload
(30 unless said) with `perf stat` attached to its thread for exactly those calls. What is printed is per call:

    time, cycles, instructions, instructions a cycle;
    branches and branch misses; L1 instruction-cache misses and instruction-TLB misses; L1 data-cache misses and
    data-TLB misses; last-level cache misses; cycles the front end and the back end stalled (where the CPU says)

    ./python x/hirperf.py http_ping
    ./python x/hirperf.py http_ping hir direct --calls 100

Why it exists: hir executes about one instruction a cycle on http_ping (0.23 ms and 930,000 instructions a request
on a 4 GHz Zen 2), a change that removed instructions made it slower, and without counters the reason is a guess.
"""
import os
import shutil
import signal
import subprocess
import sys
import threading
import time


EVENTS = (
    'cycles', 'instructions', 'branches', 'branch-misses',
    'L1-icache-load-misses', 'iTLB-load-misses', 'L1-dcache-load-misses', 'dTLB-load-misses',
    'cache-misses', 'stalled-cycles-frontend', 'stalled-cycles-backend',
)
INSTALLS: dict[str, dict] = {
    'hir': dict(engine='hir', direct_entries=False),
    'direct': dict(engine='hir', direct_entries=True),
    'hookless': dict(engine='hir', hookless=True),
}


def driver(program: str, mode: str, calls: int) -> None:
    import gc

    from paal.tools.bench import bench

    src, arg = bench.SUITES['real'][program]
    fn, a = bench._make(src, arg)
    if mode != 'ceval':
        import paal
        from paal.runtime import _RUNTIME
        from paal.runtime import shutdown_runtime
        from paal.testing import wait_jit_idle

        # settled as x/hirbench.py settles a column (paal.tools.bench.bench's helpers): the workload's function at its
        # kind, then until a whole pass compiles nothing
        paal.install(threshold=1, **INSTALLS[mode])
        bench._wait(fn, kind='hir', arg=a, deadline_s=1800.0)
        bench._settle(fn, a)
        wait_jit_idle()
        for _ in range(20):
            before = _RUNTIME.compiles
            bench._settle(fn, a)
            wait_jit_idle()
            if _RUNTIME.compiles == before:
                break
        shutdown_runtime()  # (the compile threads: the code stays attached and entered)
    gc.collect()
    for _ in range(5):
        fn(a)
    print(f'READY {threading.get_native_id()}', flush=True)
    sys.stdin.readline()
    t0 = time.perf_counter_ns()
    for _ in range(calls):
        fn(a)
    print(f'DONE {time.perf_counter_ns() - t0}', flush=True)
    sys.stdin.readline()


def measure(program: str, mode: str, calls: int, perf: str) -> dict[str, float]:
    proc = subprocess.Popen(
        [sys.executable, __file__, '--driver', program, mode, str(calls)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    assert proc.stdin is not None and proc.stdout is not None
    tid = None
    for line in proc.stdout:
        if line.startswith('READY '):
            tid = int(line.split()[1])
            break
    if tid is None:
        raise SystemExit(f'{mode}: the driver ended before it was ready (exit status {proc.wait()})')
    stat = subprocess.Popen(
        [perf, 'stat', '-x', ',', '-t', str(tid), '-e', ','.join(e + ':u' for e in EVENTS)],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    time.sleep(1.0)  # (perf attaches)
    proc.stdin.write('go\n')
    proc.stdin.flush()
    elapsed = None
    for line in proc.stdout:
        if line.startswith('DONE '):
            elapsed = int(line.split()[1])
            break
    stat.send_signal(signal.SIGINT)
    _, err = stat.communicate(timeout=60)
    proc.stdin.write('quit\n')
    proc.stdin.flush()
    proc.wait(timeout=60)
    if elapsed is None:
        raise SystemExit(f'{mode}: the driver ended before its calls were made')
    out: dict[str, float] = {'ns': elapsed / calls}
    for line in err.splitlines():
        # value,unit,event,run time,percentage of the time it was counted,...
        fields = line.split(',')
        if len(fields) < 3:
            continue
        event = fields[2].removesuffix(':u')
        try:
            out[event] = float(fields[0]) / calls
        except ValueError:
            out[event] = float('nan')  # '<not supported>', '<not counted>'
    return out


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ['--driver']:
        driver(args[1], args[2], int(args[3]))
        return
    calls = 30
    perf = shutil.which('perf') or ''
    for flag in ('--calls', '--perf'):
        if flag in args:
            at = args.index(flag)
            if flag == '--calls':
                calls = int(args[at + 1])
            else:
                perf = args[at + 1]
            del args[at:at + 2]
    if not perf or not os.path.exists(perf):
        raise SystemExit('no `perf` here (Linux, linux-tools): this needs the hardware counters it reads')
    program = args[0]
    modes = args[1:] or ['ceval', 'hir', 'direct']
    rows = {mode: measure(program, mode, calls, perf) for mode in modes}
    print(f'{program}: one call of the workload, {calls} of them counted')
    print(f'{"":28}' + ''.join(f'{m:>16}' for m in modes))
    print(f'{"ms":28}' + ''.join(f'{rows[m]["ns"] / 1e6:16.3f}' for m in modes))
    for event in EVENTS:
        print(f'{event:28}' + ''.join(f'{rows[m].get(event, float("nan")):16,.0f}' for m in modes))
    print(f'{"instructions a cycle":28}' + ''.join(
        f'{rows[m].get("instructions", float("nan")) / max(1.0, rows[m].get("cycles", float("nan"))):16.2f}'
        for m in modes))


if __name__ == '__main__':
    main()
