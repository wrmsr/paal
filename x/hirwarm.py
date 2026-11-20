"""
What warming up costs: the time a real-program workload's first calls take, from a cold process - under the
interpreter, the built-in engine and hir - as the cumulative seconds after 1, 3, 10, 30, 100 and 300 calls.

    ./python x/hirwarm.py marshal
    ./python x/hirwarm.py marshal --repeat 5 "before=@/tmp/w;"   # ... and hir from another checkout
    ./python x/hirwarm.py marshal "plain=hir.runtime.tiers:SOME_NAME=<literal>"   # ... with a module's name set

Settled time (x/hirvary.py, x/hirbench.py) says what the last tier's code is worth; this says what getting there
costs - the first tier's code, the compiles, what is left in the interpreter meanwhile. Each variant in a process
of its own, one after another, `--repeat` times; the medians. On an otherwise idle machine: the compile threads
are part of what is measured.

`LABEL=@TREE;settings`: hir as the checkout at TREE has it (a `git worktree` of another commit with the built
`_rt` copied in) - this file run with TREE on the path; `settings` as x/hirvary.py's, `module:NAME=<literal>`
separated by `;`, set before the session starts. A variant labelled `hir` replaces the working tree's.
"""
import json
import os
import statistics
import subprocess
import sys
import time


CHECKPOINTS = (1, 3, 10, 30, 100, 300)


def one(program: str, how: str, settings: str) -> None:
    import ast
    import importlib

    from paal.tools import bench

    for setting in filter(None, settings.split(';')):
        where, _, value = setting.partition('=')
        module, _, attribute = where.partition(':')
        mod = importlib.import_module('paal.' + module)
        if not hasattr(mod, attribute):
            raise SystemExit(f'paal.{module} has no {attribute}')
        setattr(mod, attribute, ast.literal_eval(value))
    src, arg = bench.SUITES['real'][program]
    fn, a = bench._make(src, arg)  # noqa: SLF001
    if how != 'ceval':
        import paal

        paal.install(**({'engine': 'hir'} if how == 'hir' else {'specialize': True}))
    at: dict[int, float] = {}
    began = time.perf_counter()
    for n in range(1, CHECKPOINTS[-1] + 1):
        fn(a)
        if n in CHECKPOINTS:
            at[n] = time.perf_counter() - began
    # ... and what a call costs by then (the mean of twenty more)
    t = time.perf_counter()
    for _ in range(20):
        fn(a)
    print('JSON ' + json.dumps({'at': at, 'then_ms': (time.perf_counter() - t) / 20 * 1e3}))


def main() -> None:
    args = sys.argv[1:]
    if args and args[0] == '--one':
        one(args[1], args[2], args[3])
        return
    program = args.pop(0)
    repeat = 3
    if '--repeat' in args:
        i = args.index('--repeat')
        repeat = int(args[i + 1])
        del args[i:i + 2]
    # (label, how, the checkout it runs from, the settings)
    variants: list[tuple[str, str, str | None, str]] = [('ceval', 'ceval', None, ''), ('builtin', 'builtin', None, '')]
    for arg in args:
        label, _, spec = arg.partition('=')
        tree = None
        if spec.startswith('@'):
            tree, _, spec = spec[1:].partition(';')
        variants.append((label, 'hir', tree, spec))
    if not any(label == 'hir' for label, _, _, _ in variants):
        variants.append(('hir', 'hir', None, ''))
    runs: dict[str, list[dict]] = {label: [] for label, _, _, _ in variants}
    for _ in range(repeat):
        for label, how, tree, settings in variants:
            env = dict(os.environ)
            cwd = None
            if tree is not None:
                env['PYTHONPATH'] = tree
                cwd = tree  # (so that `paal` is the checkout's, not the working tree's beside this file)
            out = subprocess.run(  # noqa: S603
                [sys.executable, os.path.abspath(__file__), '--one', program, how, settings],
                capture_output=True, text=True, env=env, cwd=cwd, check=False)
            line = [ln for ln in out.stdout.splitlines() if ln.startswith('JSON ')]
            if not line:
                raise SystemExit(f'{label}: no result\n{out.stderr[-2000:]}')
            runs[label].append(json.loads(line[-1][5:]))
    print(f'== {program}: cumulative seconds after N calls from a cold process (medians of {repeat})')
    print(f'  {"":10}' + ''.join(f'{n:>9}' for n in CHECKPOINTS) + '   then, ms a call')
    for label, _, _, _ in variants:
        got = runs[label]
        row = ''.join(f'{statistics.median(r["at"][str(n)] for r in got):9.3f}' for n in CHECKPOINTS)
        print(f'  {label:10}{row}   {statistics.median(r["then_ms"] for r in got):9.3f}')


if __name__ == '__main__':
    main()
