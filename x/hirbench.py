"""
The bench suites (paal.tools.bench), four ways: the interpreter, the built-in optimizing tier, the hir engine behind
the hook, and the hir engine with no hook (paal.hookless).

    ./python x/hirbench.py [glue|glue2|game|numeric] [workload ...]      (glue unless said)

Steady-state time of one call of each workload, the least of several rounds - as paal.tools.bench measures it, whose
helpers these are. Run it on a quiet machine.
"""
import sys

from paal.tools import bench
from paal.tools.interpreter import interpreter_build


def main() -> None:
    args = sys.argv[1:]
    suite = args[0] if args else 'glue'
    workloads = bench.SUITES[suite]
    if args[1:]:
        workloads = {name: w for name, w in workloads.items() if name in args[1:]}
    columns = {
        'ceval': bench._bench_ceval(workloads),
        'opto': bench._bench_jit(workloads, kind='optimized', specialize=True),
        'hir': bench._bench_jit(workloads, kind='hir', engine='hir'),
        'hir, no hook': bench._bench_jit(workloads, kind='hir', engine='hir', hookless=True),
    }
    print(interpreter_build())
    names = list(columns)
    print(f'{"workload":16}' + ''.join(f'{n + " ns":>16}' for n in names) + ''.join(f'{n + "/ceval":>20}' for n in names[1:]))
    for name in workloads:
        ns = [columns[n][name] for n in names]
        print(f'{name:16}' + ''.join(f'{v:16.0f}' for v in ns) + ''.join(f'{v / ns[0]:19.2f}x' for v in ns[1:]))
    print('\n(ratios < 1.00x mean faster than the interpreter)')


if __name__ == '__main__':
    main()
