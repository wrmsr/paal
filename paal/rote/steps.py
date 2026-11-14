"""
The interpreter against the rote engine in instructions executed, on the workloads of paal.tools.bench (docs/66):

    python -m paal.rote.steps                  the glue suite
    python -m paal.rote.steps glue2 game       those suites
    python -m paal.rote.steps glue attr_sum    one workload of a suite
    --jobs N                                   workloads at a time (1 unless said: the counts do not depend on it)
    --engine builtin                           the built-in engine in rote's place (its optimizing tier, settled):
                                               what a change to the shared lowering, runtime or back end did to it
    --where                                    instead: for each workload, where the engine's instructions are -
                                               the generated functions and the C functions, by name
                                               (paal.tools.footprint's report)

One call of each workload is single-stepped (paal.tools.footprint): under the interpreter - warmed, so that its
bytecode is as specialized as it gets - and with the engine installed, run until a whole pass compiles nothing more.
The count is exact, whatever else the machine is doing - paal.rote.bench's timings of one workload move by a quarter
from run to run on a busy one - and it says where the engine's instructions are: in generated code, in libpython, in
the runtime's helpers. It is not time: a missed branch or cache line costs what many instructions do.

Each workload runs in a process of its own, its hash seed fixed (a dict's probes are instructions too). Linux only;
a step is a few microseconds, and a game workload millions of them.
"""
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import typing as ta

from .. import install
from ..runtime import _RUNTIME
from ..testing import wait_jit_idle
from ..tools import bench as _bench
from ..tools import footprint
from ..tools.interpreter import interpreter_build


##


THRESHOLD = 16  # calls before a function is compiled: the interpreter has specialized what those calls ran


def _prepare(
        suite: str,
        name: str,
        *,
        engine: bool | str,
) -> ta.Callable[[], ta.Callable[[], ta.Any]]:
    def prepare() -> ta.Callable[[], ta.Any]:
        # (in the stepped process) as paal.rote.bench readies a workload for its timing
        src, arg = _bench.SUITES[suite][name]
        fn, a = _bench._make(src, arg)  # noqa: SLF001
        _bench._settle(fn, a)  # noqa: SLF001
        if engine:
            if engine == 'builtin':
                install(threshold=THRESHOLD, specialize=True)
            else:
                install(threshold=THRESHOLD, engine='rote')
            for _ in range(40):
                before = _RUNTIME.compiles
                _bench._settle(fn, a)  # noqa: SLF001
                wait_jit_idle()
                if _RUNTIME.compiles == before:
                    break
        return lambda: fn(a)

    return prepare


def _one(suite: str, name: str, engine: str = 'rote') -> dict[str, ta.Any]:
    plain = footprint.measure(_prepare(suite, name, engine=False))
    rote = footprint.measure(_prepare(suite, name, engine=engine))
    return {
        'name': name,
        'ceval': plain.instructions,
        'rote': rote.instructions,
        'generated': rote.region(footprint.GENERATED).instructions,
        'python': rote.region('python').instructions,
        'rt': rote.region('paal _rt').instructions,
    }


def _child(suite: str, name: str, engine: str = 'rote') -> dict[str, ta.Any]:
    proc = subprocess.run(
        [sys.executable, '-m', __spec__.name, '--child', suite, name, engine],
        stdout=subprocess.PIPE,
        check=False,
        text=True,
        env={**os.environ, 'PYTHONHASHSEED': '0'},
    )
    if proc.returncode != 0:
        return {'name': name, 'error': f'exit status {proc.returncode}'}
    return ta.cast('dict[str, ta.Any]', json.loads(proc.stdout.strip().splitlines()[-1]))


def main(argv: ta.Sequence[str]) -> None:
    args = list(argv)
    if args[:1] == ['--child']:
        print(json.dumps(_one(args[1], args[2], args[3])), flush=True)
        return
    engine = 'rote'
    if '--engine' in args:
        at = args.index('--engine')
        engine = args[at + 1]
        del args[at:at + 2]
        if engine not in ('rote', 'builtin'):
            raise SystemExit(__doc__)
    where = '--where' in args
    if where:
        args.remove('--where')
    jobs = 1
    if '--jobs' in args:
        at = args.index('--jobs')
        jobs = int(args[at + 1])
        del args[at:at + 2]
    # a suite name selects the suite; workload names after it narrow it to those
    picked: dict[str, list[str]] = {}
    suite = 'glue'
    for a in args or ['glue']:
        if a in _bench.SUITES and a != 'real':
            suite = a
            picked.setdefault(suite, [])
        elif a in _bench.SUITES[suite]:
            picked.setdefault(suite, []).append(a)
        else:
            raise SystemExit(__doc__)
    todo = [(su, n) for su, names in picked.items() for n in (names or _bench.SUITES[su])]
    if where:
        for su, n in todo:
            print(f'== {n}')
            print(footprint.render(footprint.measure(_prepare(su, n, engine=engine)), top=14))
        return
    print(interpreter_build())
    print(f'{"workload":16} {"ceval":>11} {engine:>11} {engine + "/ceval":>11}   {"generated":>10} {"libpython":>10} '
          f'{"runtime":>10}')
    print('-' * 88)
    ratios = []
    with cf.ThreadPoolExecutor(max_workers=jobs) as pool:
        for r in pool.map(lambda t: _child(t[0], t[1], engine), todo):
            if 'error' in r:
                print(f'{r["name"]:16} {r["error"]}')
                continue
            ratio = r['rote'] / r['ceval']
            ratios.append(ratio)
            print(f'{r["name"]:16} {r["ceval"]:11d} {r["rote"]:11d} {ratio:10.2f}x   {r["generated"]:10d} '
                  f'{r["python"]:10d} {r["rt"]:10d}', flush=True)
    if ratios:
        geo = 1.0
        for x in ratios:
            geo *= x
        print('-' * 88)
        print(f'{"geometric mean":16} {"":11} {"":11} {geo ** (1 / len(ratios)):10.2f}x')


if __name__ == '__main__':
    main(sys.argv[1:])
