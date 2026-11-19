"""
The bench suites (paal.tools.bench), five ways: the interpreter, the built-in optimizing tier, the hir engine behind
the hook, the same with direct entries (docs/80), and the hir engine with no hook (paal.hookless).

    ./python x/hirbench.py [glue|glue2|game|numeric|real] [workload ...]      (glue unless said)
    ./python x/hirbench.py real --columns 'ceval,hir,hir direct'              (some of the columns: ceval and others)

Steady-state time of one call of each workload, the least of several rounds - as paal.tools.bench measures it, whose
helpers these are. Each JIT column also holds every workload to the interpreter's result. Run it on a quiet machine.

`real`'s programs import a library and take minutes to compile (docs/59): each column then runs in a process of its
own, with the long wait.
"""
import json
import subprocess
import sys

from paal.tools import bench
from paal.tools.interpreter import interpreter_build


COLUMNS: tuple[str, ...] = ('ceval', 'opto', 'hir', 'hir direct', 'hir no hook')


def column(name: str, workloads: dict, *, own_process: bool) -> dict[str, float]:
    if name == 'ceval':
        return bench._bench_ceval(workloads)
    if own_process:
        for wname, (src, arg) in workloads.items():  # (the interpreter's results, for this process's check)
            fn, a = bench._make(src, arg)
            first, second = fn(a), fn(a)
            if first == second:
                bench._EXPECTED[wname] = first
    kw = dict(wait_s=bench._OWN_PROCESS_WAIT_S, progress=True) if own_process else {}
    if name == 'opto':
        return bench._bench_jit(workloads, kind='optimized', specialize=True, **kw)
    if name == 'hir':
        return bench._bench_jit(workloads, kind='hir', engine='hir', **kw)
    if name == 'hir direct':  # (compiled functions entered directly: docs/80)
        return bench._bench_jit(workloads, kind='hir', engine='hir', direct_entries=True, **kw)
    return bench._bench_jit(workloads, kind='hir', engine='hir', hookless=True, **kw)


def main() -> None:
    args = sys.argv[1:]
    one = None
    if '--column' in args:
        at = args.index('--column')
        one = args[at + 1]
        del args[at:at + 2]
    chosen = COLUMNS
    if '--columns' in args:
        at = args.index('--columns')
        chosen = tuple(c.strip() for c in args[at + 1].split(','))
        if 'ceval' not in chosen or not set(chosen) <= set(COLUMNS):
            raise SystemExit(f'--columns: ceval and any of {", ".join(COLUMNS[1:])}')
        del args[at:at + 2]
    suite = args[0] if args else 'glue'
    workloads = bench.SUITES[suite]
    if args[1:]:
        workloads = {name: w for name, w in workloads.items() if name in args[1:]}
    own_process = suite in bench._OWN_PROCESS
    if one is not None:
        print(json.dumps(column(one, workloads, own_process=own_process)), flush=True)
        return
    columns: dict[str, dict[str, float]] = {}
    for name in chosen:
        if own_process:
            proc = subprocess.run(
                [sys.executable, __file__, suite, '--column', name, *args[1:]],
                stdout=subprocess.PIPE, check=False, text=True)
            if proc.returncode != 0:
                raise SystemExit(f'the {name!r} column failed (exit status {proc.returncode})')
            columns[name] = json.loads(proc.stdout.strip().splitlines()[-1])
        else:
            columns[name] = column(name, workloads, own_process=False)
    print(interpreter_build())
    print(f'{"workload":16}' + ''.join(f'{n + " ns":>18}' for n in chosen) +
          ''.join(f'{n + "/ceval":>20}' for n in chosen[1:]))
    for name in workloads:
        ns = [columns[n][name] for n in chosen]
        print(f'{name:16}' + ''.join(f'{v:18.0f}' for v in ns) + ''.join(f'{v / ns[0]:19.2f}x' for v in ns[1:]))
    print('\n(ratios < 1.00x mean faster than the interpreter)')


if __name__ == '__main__':
    main()
