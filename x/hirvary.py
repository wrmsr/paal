"""hirvary.py PROGRAM[,PROGRAM...] [--foot] [--jobs N] [--repeat K] LABEL=SETTING[;SETTING...] ... : variants of the hir engine, timed.

Each variant is the hir engine with some of its modules' attributes set to other values before it is installed, run
in a process of its own, and timed as x/hirbench.py times a column (the least of several rounds of one call of the
workload, settled). A SETTING is `module:attribute=<python literal>`, the module given below `paal.`; a label with
nothing after its `=` is the engine as it is.

    ./python x/hirvary.py http_ping as-is= loops=hir.runtime.compiling:INLINE_REFCOUNTS="'loops'"
    ./python x/hirvary.py http_ping,marshal --jobs 6 --repeat 6 as-is= direct=install:direct_entries=True

A SETTING list that begins `@TREE;` is run from another checkout - `TREE/x/hirvary.py` with `TREE` on the path
(a `git worktree` of another commit, the built `paal/_rt*.so` copied in): one commit against another, in one run.

    ./python x/hirvary.py http_ping --jobs 6 --repeat 6 "then=@/tmp/w;" now=

`--foot`: also one request single-stepped (paal.tools.footprint) - its instructions, and the distinct 64-byte lines
of generated code and of everything it executed from. Time on an idle machine; the footprint does not mind.

`--repeat K`: K processes a variant, and the median of them beside each. Two processes of one configuration differ
by up to 2.7% (docs/81) - what got compiled when, and so where the code lies - so one process a variant says
nothing about a difference smaller than that.

`--jobs N`: N processes at a time, each kept to the cores of one last-level cache of its own (Linux; on this
Zen 2, three cores a cache, eight caches). The variants take turns in every slot, so whatever a neighbour costs,
it costs each alike. Times come out a little higher than alone; compare within one run.

For experiments (docs/81): what a request executes from against what it executes.
"""
import ast
import collections
import concurrent.futures
import glob
import importlib
import json
import os
import queue
import statistics
import subprocess
import sys


def _apply(settings: str) -> dict:
    install: dict = {}
    for setting in filter(None, settings.split(';')):
        where, _, value = setting.partition('=')
        module, _, attribute = where.partition(':')
        if module == 'install':  # (install:direct_entries=True - an argument of paal.install)
            install[attribute] = ast.literal_eval(value)
            continue
        mod = importlib.import_module('paal.' + module)
        if not hasattr(mod, attribute):
            raise SystemExit(f'paal.{module} has no {attribute}')
        setattr(mod, attribute, ast.literal_eval(value))
    return install


def one(program: str, settings: str, foot: bool) -> None:
    from paal.tools.bench import bench

    install = _apply(settings)
    workload = {program: bench.SUITES['real'][program]}
    out: dict = {}
    if foot:
        from paal.tools import footprint

        def prepare():
            import paal
            from paal.runtime import shutdown_runtime
            from paal.testing import wait_jit_idle

            src, arg = workload[program]
            fn, a = bench._make(src, arg)
            paal.install(threshold=20, compile_workers=4, engine='hir', **install)
            for _ in range(30):
                for _ in range(5):
                    fn(a)
                wait_jit_idle(timeout=120.0)
            for _ in range(20):
                fn(1)
            wait_jit_idle(timeout=120.0)
            shutdown_runtime()
            import gc
            gc.collect()
            for _ in range(3):
                fn(1)
            return lambda: fn(1)

        fp = footprint.measure(prepare)
        gen = fp.region('generated code')
        out.update(
            instructions=fp.instructions, lines=fp.lines, generated_instructions=gen.instructions,
            generated_lines=gen.lines, generated_bytes=sum(f.size for f in fp.functions))
    else:
        out['ns'] = bench._bench_jit(
            workload, kind='hir', engine='hir', wait_s=bench._OWN_PROCESS_WAIT_S, **install)[program]
    print('JSON ' + json.dumps(out), flush=True)


def cache_groups() -> list[list[int]]:
    """The CPUs of each last-level cache, as Linux tells them - the first CPU's own group last (interrupts land there)."""

    groups: dict[str, list[int]] = {}
    for path in glob.glob('/sys/devices/system/cpu/cpu[0-9]*/cache/index3/shared_cpu_list'):
        with open(path) as f:
            text = f.read().strip()
        cpus: list[int] = []
        for part in text.split(','):
            lo, _, hi = part.partition('-')
            cpus.extend(range(int(lo), int(hi or lo) + 1))
        groups[text] = cpus
    allowed = os.sched_getaffinity(0) if hasattr(os, 'sched_getaffinity') else set()
    out = sorted((g for g in groups.values() if set(g) <= allowed), key=lambda g: (min(g) == 0, min(g)))
    return out


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ['--one']:
        if len(args) > 4:  # (the CPUs to keep to)
            os.sched_setaffinity(0, {int(c) for c in args[4].split(',')})
        one(args[1], args[2], args[3] == 'foot')
        return
    foot = '--foot' in args
    args = [a for a in args if a != '--foot']
    jobs = repeat = 1
    for flag in ('--jobs', '--repeat'):
        if flag in args:
            at = args.index(flag)
            if flag == '--jobs':
                jobs = int(args[at + 1])
            else:
                repeat = int(args[at + 1])
            del args[at:at + 2]
    programs = args[0].split(',')
    variants = [a.partition('=')[::2] for a in args[1:]]

    def run(program: str, settings: str, what: str, cpus: list[int] | None = None) -> dict:
        # (`@TREE;...`: the variant is another checkout's engine - that tree's copy of this script, its paal)
        script, env, cwd = __file__, None, None
        if settings.startswith('@'):
            tree, _, settings = settings[1:].partition(';')
            script = os.path.join(tree, 'x', 'hirvary.py')
            env = {**os.environ, 'PYTHONPATH': tree}
            cwd = tree
        cmd = [sys.executable, script, '--one', program, settings, what]
        if cpus:
            cmd.append(','.join(map(str, cpus)))
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, text=True, env=env, cwd=cwd)
        return json.loads([line for line in proc.stdout.splitlines() if line.startswith('JSON ')][-1][5:])

    def footed(f: dict) -> str:
        return (f'   {f["instructions"]:9d} instructions from {f["lines"]:6d} lines; generated code: '
                f'{f["generated_instructions"]:8d} from {f["generated_lines"]:6d} lines, '
                f'{f["generated_bytes"] // 1024:6d} KB entered')

    if jobs > 1 or repeat > 1:
        groups = cache_groups() if jobs > 1 else []
        if jobs > 1 and len(groups) < jobs:
            raise SystemExit(f'--jobs {jobs}: {len(groups)} last-level caches to keep a process each to')
        slots: queue.SimpleQueue[list[int] | None] = queue.SimpleQueue()
        for k in range(jobs):
            slots.put(groups[k] if groups else None)

        def timed(task: tuple[str, str, str]) -> float:
            program, _, settings = task
            cpus = slots.get()
            try:
                return run(program, settings, 'time', cpus)['ns']
            finally:
                slots.put(cpus)

        # (round by round, the variants in turn: each variant's processes spread over the slots and the minutes)
        tasks = [(program, label, settings) for program in programs for _ in range(repeat)
                 for label, settings in variants]
        times: dict[tuple[str, str], list[float]] = collections.defaultdict(list)
        with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
            for (program, label, _), ns in zip(tasks, pool.map(timed, tasks)):
                times[program, label].append(ns)
            feet = {}
            if foot:
                pairs = [(program, label, settings) for program in programs for label, settings in variants]
                for (program, label, _), f in zip(pairs, pool.map(lambda t: run(t[0], t[2], 'foot'), pairs)):
                    feet[program, label] = f
        for program in programs:
            print(f'== {program}   (ms a call; {repeat} processes a variant, {jobs} at a time)')
            base = None
            for label, _ in variants:
                ts = sorted(times[program, label])
                median = statistics.median(ts)
                base = median if base is None else base
                line = (f'  {label:24} median {median / 1e6:7.3f}  {median / base:6.3f}x   least {ts[0] / 1e6:7.3f}   '
                        + ' '.join(f'{t / 1e6:.3f}' for t in ts))
                if foot:
                    line += footed(feet[program, label])
                print(line, flush=True)
        return

    for program in programs:
        print(f'== {program}')
        base = None
        for label, settings in variants:
            ns = run(program, settings, 'time')['ns']
            base = ns if base is None else base
            line = f'  {label:24} {ns / 1e6:8.3f} ms  {ns / base:6.3f}x'
            if foot:
                line += footed(run(program, settings, 'foot'))
            print(line, flush=True)


if __name__ == '__main__':
    main()
