"""
How long pyqbe takes: the IL of real compiles (paal/pyqbe/tests/jitcases - captured from the JIT compiling the standard
library under CPython's tests, small functions to a 51,000-line one, in the proportions the JIT met them), each
compiled to machine code the way the JIT's compile thread does it (`mir.backend.records_to_code`: IL records to
pyqbe's Builder, its passes, its pyasm emitter, pyasm). Reading the IL text into records is not timed - the JIT never
writes the text. The IL is never run: it calls addresses of the process it was captured in.

    python -m paal.tools.bench_pyqbe                    every case, a process each, as many at once as there are cores
    python -m paal.tools.bench_pyqbe --one-process      every case in this process, one after the other, smallest first
    python -m paal.tools.bench_pyqbe --arch arm64       (amd64 unless said)
    python -m paal.tools.bench_pyqbe --repeat 3         the best of three compiles of each
    python -m paal.tools.bench_pyqbe --jobs 1           one at a time (the least noise)
    python -m paal.tools.bench_pyqbe parse read_token   only the cases with one of these in their names
    python -m paal.tools.bench_pyqbe --profile 40       in this process, under cProfile: the 40 functions with the
                                                        most time of their own (add case names: the large ones take
                                                        minutes under the profiler)

The figure to compare is the last line's seconds in all: the cases' compile times added up, however many ran at once.

pyqbe remembers what an instruction assembled to, for the life of the process (pyqbe/asmemit.py), so a compile is
faster for what the process compiled before it. A process each is the least a compile can count on: every timed
compile starts with nothing remembered. --one-process is the compile thread's own situation - a compile starts with
what the cases before it left - and each repeat starts over from nothing.
"""
import concurrent.futures as cf
import cProfile
import glob
import io
import json
import lzma
import os.path
import pstats
import subprocess
import sys
import time
import typing as ta


JITCASES_DIR = os.path.join(os.path.dirname(__file__), '..', 'pyqbe', 'tests', 'jitcases')

ARCHES = ('amd64', 'arm64')


class Case(ta.NamedTuple):
    name: str
    path: str


class Timing(ta.NamedTuple):
    name: str
    lines: int
    seconds: float
    code_bytes: int


def cases(only: ta.Sequence[str] = ()) -> list[Case]:
    out = []
    for path in sorted(glob.glob(os.path.join(JITCASES_DIR, '*.ssa.xz'))):
        name = os.path.basename(path).removesuffix('.ssa.xz')
        if not only or any(o in name for o in only):
            out.append(Case(name, path))
    return out


def read_il(path: str) -> str:
    with lzma.open(path, 'rt') as f:
        return f.read()


def read_records(path: str) -> list[ta.Any]:
    from ..pyqbe import parse  # noqa: PLC0415

    return parse.parse_records(io.StringIO(read_il(path)), path)


def _compile(records: list[ta.Any], arch: str) -> bytes:
    from ..mir.backend import records_to_code  # noqa: PLC0415

    return records_to_code(records, arch)


def _forget() -> None:
    from ..pyqbe import asmemit  # noqa: PLC0415

    asmemit.forget_ins_memos()


def _warm(arch: str) -> None:
    # the imports and the first-call work of every pass, outside the timing
    small = min(cases(), key=lambda c: os.path.getsize(c.path))
    _compile(read_records(small.path), arch)


def time_case(case: Case, arch: str, repeat: int = 1) -> Timing:
    """Compile one case `repeat` times in this process; the best time."""

    sys.setrecursionlimit(100000)
    lines = read_il(case.path).count('\n')
    records = read_records(case.path)
    _warm(arch)
    best = float('inf')
    code = b''
    for _ in range(repeat):
        _forget()
        t = time.perf_counter()
        code = _compile(records, arch)
        best = min(best, time.perf_counter() - t)
    return Timing(case.name, lines, best, len(code))


def _child(case: Case, arch: str, repeat: int) -> Timing:
    proc = subprocess.run(
        [sys.executable, '-m', __spec__.name, '--child', arch, str(repeat), case.path],
        capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f'{case.name}: exit {proc.returncode}\n{proc.stderr[-3000:]}')
    return Timing(*json.loads(proc.stdout.strip().splitlines()[-1]))


def _one_process(todo: list[Case], arch: str, repeat: int) -> list[Timing]:
    sys.setrecursionlimit(100000)
    loaded = sorted(
        ((c, read_il(c.path).count('\n'), read_records(c.path)) for c in todo), key=lambda x: x[1])
    _warm(arch)
    best = [float('inf')] * len(loaded)
    sizes = [0] * len(loaded)
    for _ in range(repeat):
        _forget()
        for n, (_, _, records) in enumerate(loaded):
            t = time.perf_counter()
            sizes[n] = len(_compile(records, arch))
            best[n] = min(best[n], time.perf_counter() - t)
    return [Timing(c.name, lines, best[n], sizes[n]) for n, (c, lines, _) in enumerate(loaded)]


def bench(
        only: ta.Sequence[str] = (),
        *,
        arch: str = 'amd64',
        repeat: int = 1,
        jobs: int | None = None,
        one_process: bool = False,
) -> float:
    """
    Time every case (or those named), each in a process of its own - or, with `one_process`, in this one, in sequence;
    print the table; the seconds in all.
    """

    todo = cases(only)
    if one_process:
        timings = _one_process(todo, arch, repeat)
    else:
        # (the longest first: with every core busy, the run is as long as the largest case)
        todo.sort(key=lambda c: -os.path.getsize(c.path))
        with cf.ThreadPoolExecutor(max_workers=jobs or os.cpu_count() or 4) as pool:
            timings = list(pool.map(lambda c: _child(c, arch, repeat), todo))
    timings.sort(key=lambda t: t.lines)
    print(f'{"case":<58} {"IL lines":>9} {"seconds":>9} {"ms/line":>8}')
    print('-' * 87)
    for t in timings:
        print(f'{t.name[:58]:<58} {t.lines:>9} {t.seconds:>9.3f} {1000 * t.seconds / max(1, t.lines):>8.3f}')
    total = sum(t.seconds for t in timings)
    lines = sum(t.lines for t in timings)
    print('-' * 87)
    what = f'{len(timings)} cases, {arch}' + (', one process' if one_process else '') + \
        (f', best of {repeat}' if repeat > 1 else '')
    print(f'{what:<58} {lines:>9} {total:>9.3f} {1000 * total / max(1, lines):>8.3f}')
    return total


def profile(only: ta.Sequence[str] = (), *, arch: str = 'amd64', top: int = 40) -> None:
    """Compile the cases (or those named) in this process under cProfile; print the functions by their own time."""

    sys.setrecursionlimit(100000)
    ils = [read_records(c.path) for c in cases(only)]
    _warm(arch)
    prof = cProfile.Profile()
    prof.enable()
    for records in ils:
        _compile(records, arch)
    prof.disable()
    st = pstats.Stats(prof)
    st.sort_stats('tottime')
    rows = sorted(st.stats.items(), key=lambda kv: -kv[1][2])  # type: ignore[attr-defined]
    total = sum(v[2] for _, v in rows)
    print(f'{len(ils)} cases, {arch}: {total:.1f} s under the profiler')
    print(f'{"own s":>8} {"own %":>6} {"cum s":>8} {"calls":>10}  function')
    for (file, line, name), (_cc, nc, tt, ct, _callers) in rows[:top]:
        where = file.split('/paal/')[-1] if '/paal/' in file else os.path.basename(file)
        print(f'{tt:8.2f} {100 * tt / total:5.1f}% {ct:8.2f} {nc:>10}  {where}:{line} {name}')


def _main(argv: list[str]) -> None:
    if argv[:1] == ['--child']:
        arch, repeat, path = argv[1], int(argv[2]), argv[3]
        name = os.path.basename(path).removesuffix('.ssa.xz')
        print(json.dumps(time_case(Case(name, path), arch, repeat)), flush=True)
        return
    arch, repeat, jobs, top = 'amd64', 1, None, None
    one_process = False
    only: list[str] = []
    it = iter(argv)
    for a in it:
        if a == '--one-process':
            one_process = True
        elif a == '--arch':
            arch = next(it)
            if arch not in ARCHES:
                raise SystemExit(f'--arch: one of {ARCHES}')
        elif a == '--repeat':
            repeat = int(next(it))
        elif a == '--jobs':
            jobs = int(next(it))
        elif a == '--profile':
            top = int(next(it))
        elif a.startswith('-'):
            raise SystemExit(__doc__)
        else:
            only.append(a)
    if top is not None:
        profile(only, arch=arch, top=top)
    else:
        bench(only, arch=arch, repeat=repeat, jobs=jobs, one_process=one_process)


if __name__ == '__main__':
    _main(sys.argv[1:])
