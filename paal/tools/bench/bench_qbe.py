"""
Time qbe and measure its output on real IL captured from the JIT (paal/qbe/tests/jitcases, up to 51,453 lines).
The timed call is `mir.backend.records_to_code`. It includes qbe's Builder, passes, asm emitter and asm. Reading
the IL text into records is outside the timer. The JIT normally builds a qbe function straight from MIR, skipping
the Builder. Never execute the captured programs. They call addresses in the process they came from.

    python -m paal.tools.bench.bench_qbe                    every case, a process each, up to one per core
    python -m paal.tools.bench.bench_qbe --one-process      in sequence in this process, smallest first
    python -m paal.tools.bench.bench_qbe --arch arm64       amd64 by default
    python -m paal.tools.bench.bench_qbe --fast base_       first-tier passes on the first-tier captures
    python -m paal.tools.bench.bench_qbe --repeat 3         the best of three compiles of each
    python -m paal.tools.bench.bench_qbe --jobs 1           one process at a time
    python -m paal.tools.bench.bench_qbe parse read_token   cases with one of these in their names
    python -m paal.tools.bench.bench_qbe --profile 40       under cProfile, the 40 most expensive functions by own time

The last line sums the cases' compile times and machine code sizes, however many ran at once. The default runs
the optimizing passes on all selected cases. The names only select inputs.

Instruction memos belong to each compilation Context (qbe/asmemit.py). records_to_code makes a fresh Context, so
every timed compile starts with an empty memo, including repeats and --one-process runs. --one-process avoids the
process-per-case overhead and measures consecutive compiles in one interpreter.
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

from ..interpreter import interpreter_build


JITCASES_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'qbe', 'tests', 'jitcases')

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
    from ...qbe.frontend import parse  # noqa: PLC0415

    return parse.parse_records(io.StringIO(read_il(path)), path)


def _compile(records: list[ta.Any], arch: str, *, fast: bool) -> bytes:
    from ...mir.backend import records_to_code  # noqa: PLC0415

    return records_to_code(records, arch, fast=fast)


def _warm(arch: str, *, fast: bool) -> None:
    # the imports and the first-call work of every pass, outside the timing
    small = min(cases(), key=lambda c: os.path.getsize(c.path))
    _compile(read_records(small.path), arch, fast=fast)


def time_case(case: Case, arch: str, repeat: int = 1, *, fast: bool = False) -> Timing:
    """Compile one case `repeat` times in this process; the best time."""

    sys.setrecursionlimit(100000)
    lines = read_il(case.path).count('\n')
    records = read_records(case.path)
    _warm(arch, fast=fast)
    best = float('inf')
    code = b''
    for _ in range(repeat):
        t = time.perf_counter()
        code = _compile(records, arch, fast=fast)
        best = min(best, time.perf_counter() - t)
    return Timing(case.name, lines, best, len(code))


def _child(case: Case, arch: str, repeat: int, *, fast: bool) -> Timing:
    args = [sys.executable, '-m', __spec__.name, '--child', arch, str(repeat), case.path]  # noqa
    if fast:
        args.append('--fast')
    proc = subprocess.run(
        args,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'{case.name}: exit {proc.returncode}\n{proc.stderr[-3000:]}')
    return Timing(*json.loads(proc.stdout.strip().splitlines()[-1]))


def _one_process(todo: list[Case], arch: str, repeat: int, *, fast: bool) -> list[Timing]:
    sys.setrecursionlimit(100000)
    loaded = sorted(
        ((c, read_il(c.path).count('\n'), read_records(c.path)) for c in todo), key=lambda x: x[1])
    _warm(arch, fast=fast)
    best = [float('inf')] * len(loaded)
    sizes = [0] * len(loaded)
    for _ in range(repeat):
        for n, (_, _, records) in enumerate(loaded):
            t = time.perf_counter()
            sizes[n] = len(_compile(records, arch, fast=fast))
            best[n] = min(best[n], time.perf_counter() - t)
    return [
        Timing(c.name, lines, best[n], sizes[n])
        for n, (c, lines, _) in enumerate(loaded)
    ]


def bench(
        only: ta.Sequence[str] = (),
        *,
        arch: str = 'amd64',
        repeat: int = 1,
        jobs: int | None = None,
        one_process: bool = False,
        fast: bool = False,
) -> float:
    """
    Time every case (or those named), each in a process of its own - or, with `one_process`, in this one, in sequence;
    print the table; the seconds in all.
    """

    todo = cases(only)
    if one_process:
        timings = _one_process(todo, arch, repeat, fast=fast)
    else:
        # (the longest first: with every core busy, the run is as long as the largest case)
        todo.sort(key=lambda c: -os.path.getsize(c.path))
        with cf.ThreadPoolExecutor(max_workers=jobs or os.cpu_count() or 4) as pool:
            timings = list(pool.map(lambda c: _child(c, arch, repeat, fast=fast), todo))
    timings.sort(key=lambda t: t.lines)
    print(interpreter_build())  # (qbe is Python: its seconds are this interpreter's)
    header = f'{"case":<58} {"IL lines":>9} {"code bytes":>10} {"seconds":>9} {"ms/line":>8}'
    print(header)
    print('-' * len(header))
    for t in timings:
        print(f'{t.name[:58]:<58} {t.lines:>9} {t.code_bytes:>10} {t.seconds:>9.3f} '
              f'{1000 * t.seconds / max(1, t.lines):>8.3f}')
    total = sum(t.seconds for t in timings)
    lines = sum(t.lines for t in timings)
    size = sum(t.code_bytes for t in timings)
    print('-' * len(header))
    what = f'{len(timings)} cases, {arch}'
    if fast:
        what += ', fast'
    if one_process:
        what += ', one process'
    if repeat > 1:
        what += f', best of {repeat}'
    print(f'{what:<58} {lines:>9} {size:>10} {total:>9.3f} {1000 * total / max(1, lines):>8.3f}')
    return total


def profile(only: ta.Sequence[str] = (), *, arch: str = 'amd64', top: int = 40, fast: bool = False) -> None:
    """Compile the cases (or those named) in this process under cProfile; print the functions by their own time."""

    sys.setrecursionlimit(100000)
    ils = [read_records(c.path) for c in cases(only)]
    _warm(arch, fast=fast)
    prof = cProfile.Profile()
    prof.enable()
    for records in ils:
        _compile(records, arch, fast=fast)
    prof.disable()
    st = pstats.Stats(prof)
    st.sort_stats('tottime')
    rows = sorted(st.stats.items(), key=lambda kv: -kv[1][2])  # type: ignore[attr-defined]
    total = sum(v[2] for _, v in rows)
    print(f'{len(ils)} cases, {arch}{", fast" if fast else ""}: {total:.1f} s under the profiler')
    print(f'{"own s":>8} {"own %":>6} {"cum s":>8} {"calls":>10}  function')
    for (file, line, name), (_cc, nc, tt, ct, _callers) in rows[:top]:
        where = file.split('/paal/')[-1] if '/paal/' in file else os.path.basename(file)
        print(f'{tt:8.2f} {100 * tt / total:5.1f}% {ct:8.2f} {nc:>10}  {where}:{line} {name}')


def _main(argv: list[str]) -> None:
    if argv[:1] == ['--child']:
        arch, repeat, path = argv[1], int(argv[2]), argv[3]
        name = os.path.basename(path).removesuffix('.ssa.xz')
        timing = time_case(Case(name, path), arch, repeat, fast='--fast' in argv[4:])
        print(json.dumps(timing), flush=True)
        return
    arch, repeat, jobs, top = 'amd64', 1, None, None
    one_process = fast = False
    only: list[str] = []
    it = iter(argv)
    for a in it:
        if a == '--one-process':
            one_process = True
        elif a == '--fast':
            fast = True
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
        profile(only, arch=arch, top=top, fast=fast)
    else:
        bench(only, arch=arch, repeat=repeat, jobs=jobs, one_process=one_process, fast=fast)


if __name__ == '__main__':
    _main(sys.argv[1:])
