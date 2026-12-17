"""
The interpreter against the rote engine, on the workloads of paal.tools.bench (docs/66):

    python -m paal.rote.bench                  the glue suite
    python -m paal.rote.bench glue2 game       those suites
    python -m paal.rote.bench glue attr_sum    one workload of a suite
    --jobs N                                   workloads at a time, each in a process of its own (1 unless said: timings
                                               taken side by side are noisier)

Each workload runs in a process of its own: under the interpreter first - warmed, so that its bytecode is as specialized
as it gets, then timed - then with the engine installed, run until a whole pass compiles nothing more, and timed again.
The interpreter's result is the engine's check. A ratio under 1.00x is the engine ahead.
"""
import concurrent.futures as cf
import json
import subprocess
import sys
import typing as ta

from .. import install
from .. import shutdown
from ..runtime import _RUNTIME
from ..testing import wait_jit_idle
from ..tools.bench import bench as _bench
from ..tools.interpreter import interpreter_build


##


THRESHOLD = 16  # calls before a function is compiled: the interpreter has specialized what those calls ran


def _one(suite: str, name: str) -> dict[str, ta.Any]:
    src, arg = _bench.SUITES[suite][name]
    fn, a = _bench._make(src, arg)  # noqa: SLF001
    first, second = fn(a), fn(a)
    _bench._settle(fn, a)  # noqa: SLF001
    ceval = _bench._time_call(fn, a)  # noqa: SLF001

    install(threshold=THRESHOLD, engine='rote')
    try:
        for _ in range(40):
            before = _RUNTIME.compiles
            _bench._settle(fn, a)  # noqa: SLF001
            wait_jit_idle()
            if _RUNTIME.compiles == before:
                break

        rote = _bench._time_call(fn, a)  # noqa: SLF001
        got = fn(a)
        compiles = _RUNTIME.compiles
    finally:
        shutdown()

    if first == second and got != first:
        raise AssertionError(f'{name}: the engine gave {got!r}, the interpreter {first!r}')
    return {'name': name, 'ceval': ceval, 'rote': rote, 'compiles': compiles}


def _child(suite: str, name: str) -> dict[str, ta.Any]:
    proc = subprocess.run(
        [sys.executable, '-m', __spec__.name, '--child', suite, name],  # noqa
        stdout=subprocess.PIPE,
        check=False,
        text=True,
    )
    if proc.returncode != 0:
        return {'name': name, 'error': f'exit status {proc.returncode}'}
    return ta.cast('dict[str, ta.Any]', json.loads(proc.stdout.strip().splitlines()[-1]))


def main(argv: ta.Sequence[str]) -> None:
    args = list(argv)
    if args[:1] == ['--child']:
        print(json.dumps(_one(args[1], args[2])), flush=True)
        return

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
    print(interpreter_build())
    print(f'{"workload":16} {"ceval ns":>12} {"rote ns":>12} {"rote/ceval":>11} {"compiles":>9}')
    print('-' * 64)
    ratios = []
    with cf.ThreadPoolExecutor(max_workers=jobs) as pool:
        for r in pool.map(lambda t: _child(*t), todo):
            if 'error' in r:
                print(f'{r["name"]:16} {r["error"]}')
                continue

            ratio = r['rote'] / r['ceval']
            ratios.append(ratio)
            print(f'{r["name"]:16} {r["ceval"]:12.0f} {r["rote"]:12.0f} {ratio:10.2f}x {r["compiles"]:9d}', flush=True)

    if ratios:
        geo = 1.0
        for x in ratios:
            geo *= x
        print('-' * 64)
        print(f'{"geometric mean":16} {"":12} {"":12} {geo ** (1 / len(ratios)):10.2f}x')


if __name__ == '__main__':
    main(sys.argv[1:])
