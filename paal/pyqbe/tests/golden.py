"""
The golden outputs the suite compares pyqbe against (tests/golden), and the tool that rewrites them.

    golden/asm/<target>/<case>.s     the assembly `pyqbe -t <target> <case>.ssa` writes
    golden/stages/<case>.txt.xz      what `pyqbe -t amd64_sysv -d PMNCGKAILSR <case>.ssa` dumps, every stage
    golden/ops.txt                   the op table (test_units)

They were first written by the C qbe the translation was checked against (upstream e786f06 plus patches/), from the
same command lines: pyqbe's output was qbe's, byte for byte, when it stopped being compared with a qbe built from a
clone. From there they are pyqbe's own, and say when its output changes.

    golden/jit/<arch>/<case>.s.xz    the assembly of a JIT case (tests/jitcases), compiled as paal's backend does
    golden/jit/code.json             the sha256 of each one's machine code, through the pyasm emitters

Those are pyqbe's own from the start (qbe has no such inputs): what it emitted for them before its first change that
was not a translation.

    python -m paal.pyqbe.tests.golden            rewrite them all from what pyqbe does now, and say what changed
    python -m paal.pyqbe.tests.golden --check    only say

A change to them is a change to what pyqbe emits: it belongs in the commit that makes it, with the reason.
"""
import concurrent.futures as cf
import glob
import hashlib
import json
import lzma
import os.path
import subprocess
import sys
import typing as ta

from . import harness
from .conftest import all_ssa_files


GOLDEN_DIR = os.path.join(os.path.dirname(__file__), 'golden')

STAGES_TARGET = 'amd64_sysv'
STAGES = 'PMNCGKAILSR'

JITCASES_DIR = os.path.join(os.path.dirname(__file__), 'jitcases')
JIT_ARCHES = ('amd64', 'arm64')


##


def case_name(ssa_file: str) -> str:
    return os.path.splitext(os.path.basename(ssa_file))[0]


def asm_path(ssa_file: str, target: str) -> str:
    return os.path.join(GOLDEN_DIR, 'asm', target, case_name(ssa_file) + '.s')


def stages_path(ssa_file: str) -> str:
    return os.path.join(GOLDEN_DIR, 'stages', case_name(ssa_file) + '.txt.xz')


def read_asm(ssa_file: str, target: str) -> str:
    with open(asm_path(ssa_file, target)) as f:
        return f.read()


def read_stages(ssa_file: str) -> str:
    with lzma.open(stages_path(ssa_file), 'rt') as f:
        return f.read()


def _pyqbe(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, '-m', __package__.rpartition('.')[0], *args],
        check=False,
        capture_output=True,
        text=True,
        cwd=harness.ROOT_DIR,
    )


def run_asm(ssa_file: str, target: str) -> subprocess.CompletedProcess:
    """pyqbe's assembly for a case, as the command line gives it (stdout)."""

    return _pyqbe('-t', target, ssa_file)


def run_stages(ssa_file: str) -> subprocess.CompletedProcess:
    """pyqbe's dump of every stage for a case (stderr)."""

    return _pyqbe('-t', STAGES_TARGET, '-d', STAGES, ssa_file)


def parse_dump(stages: str) -> str:
    """The `After parsing` dumps out of a stages dump - every function as the parser built it, nothing between."""

    keep: list[str] = []
    on = False
    for line in stages.splitlines(keepends=True):
        if line.startswith(('> ', '**** ')):
            on = line == '> After parsing:\n'
            continue
        if on and line != '\n':
            keep.append(line)
    return ''.join(keep)


def first_difference(ours: str, want: str) -> str:
    """Where two stage dumps part: the function and the stage of the first line that differs, and the two lines."""

    fn = stage = '(start)'
    a, b = ours.splitlines(), want.splitlines()
    for i in range(max(len(a), len(b))):
        la = a[i] if i < len(a) else '<end of output>'
        lb = b[i] if i < len(b) else '<end of output>'
        if la != lb:
            return f'{fn} / {stage} / line {i + 1}:\n  ours:   {la!r}\n  golden: {lb!r}'
        if la.startswith('**** '):
            fn = la.strip('* ')
        elif la.startswith('> '):
            stage = la[2:].rstrip(':')
    return 'no difference'


##
# the JIT cases: IL captured from paal's compiles (jitcases/README.md), compiled as mir.backend compiles


def all_jit_cases() -> list[str]:
    return sorted(glob.glob(os.path.join(JITCASES_DIR, '*.ssa.xz')))


def jit_case_name(path: str) -> str:
    return os.path.basename(path).removesuffix('.ssa.xz')


def read_jit_case(path: str) -> str:
    with lzma.open(path, 'rt') as f:
        return f.read()


def jit_asm_path(path: str, arch: str) -> str:
    return os.path.join(GOLDEN_DIR, 'jit', arch, jit_case_name(path) + '.s.xz')


def read_jit_asm(path: str, arch: str) -> str:
    with lzma.open(jit_asm_path(path, arch), 'rt') as f:
        return f.read()


def jit_code_path() -> str:
    return os.path.join(GOLDEN_DIR, 'jit', 'code.json')


def read_jit_code() -> dict[str, str]:
    with open(jit_code_path()) as f:
        return ta.cast('dict[str, str]', json.load(f))


def jit_code_key(path: str, arch: str) -> str:
    return f'{arch}/{jit_case_name(path)}'


def run_jit_asm(path: str, arch: str) -> str:
    from ...mir.backend import qbe_to_asm  # noqa: PLC0415

    return qbe_to_asm(read_jit_case(path), arch)


def run_jit_code(path: str, arch: str) -> str:
    from ...mir.backend import qbe_to_code  # noqa: PLC0415

    return hashlib.sha256(qbe_to_code(read_jit_case(path), arch)).hexdigest()


def _jit_fresh(job: tuple[str, str]) -> tuple[str, str, bytes, str]:
    # (in a worker process) one JIT case for one arch: its assembly and its code's hash
    path, arch = job
    sys.setrecursionlimit(100000)
    return path, arch, run_jit_asm(path, arch).encode(), run_jit_code(path, arch)


##


def _targets_of(ssa_file: str) -> list[str]:
    with open(ssa_file) as f:
        text = f.read()
    return [t for t in harness.ALL_TARGETS if not harness.target_skipped(text, t)]


def _fresh(ssa_file: str, target: str | None) -> tuple[str, bytes]:
    # (path, contents) of one golden file as pyqbe makes it now
    if target is None:
        p = run_stages(ssa_file)
        if p.returncode != 0:
            raise RuntimeError(f'{ssa_file}: stages: exit {p.returncode}: {p.stderr[-2000:]}')
        return stages_path(ssa_file), p.stderr.encode()
    p = run_asm(ssa_file, target)
    if p.returncode != 0:
        raise RuntimeError(f'{ssa_file}: {target}: exit {p.returncode}: {p.stderr[-2000:]}')
    return asm_path(ssa_file, target), p.stdout.encode()


def _current(path: str) -> bytes | None:
    try:
        if path.endswith('.xz'):
            with lzma.open(path, 'rb') as f:
                return f.read()
        with open(path, 'rb') as f:
            return f.read()
    except FileNotFoundError:
        return None


def _write(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if path.endswith('.xz'):
        with lzma.open(path, 'wb', preset=9) as f:
            f.write(data)
    else:
        with open(path, 'wb') as f:
            f.write(data)


def regenerate(*, check: bool = False, jobs: int | None = None) -> list[str]:
    """
    Make every golden file from what pyqbe does now; the paths that differ from what is there (written, unless
    `check`), a file that has no case any more among them (removed, unless `check`).
    """

    jobs_: list[tuple[str, str | None]] = []
    for f in all_ssa_files(underscore=True):
        jobs_.append((f, None))
        jobs_.extend((f, t) for t in _targets_of(f))
    changed: list[str] = []
    wanted: set[str] = set()
    with cf.ThreadPoolExecutor(max_workers=jobs or os.cpu_count() or 4) as pool:
        for path, data in pool.map(lambda j: _fresh(*j), jobs_):
            wanted.add(path)
            if _current(path) != data:
                changed.append(path)
                if not check:
                    _write(path, data)
    codes: dict[str, str] = {}
    jit_jobs = [(p, a) for p in all_jit_cases() for a in JIT_ARCHES]
    with cf.ProcessPoolExecutor(max_workers=jobs or os.cpu_count() or 4) as procs:
        for jpath, arch, asm, sha in procs.map(_jit_fresh, jit_jobs):
            codes[jit_code_key(jpath, arch)] = sha
            path = jit_asm_path(jpath, arch)
            wanted.add(path)
            if _current(path) != asm:
                changed.append(path)
                if not check:
                    _write(path, asm)
    code_json = (json.dumps(codes, indent=1, sort_keys=True) + '\n').encode()
    if _current(jit_code_path()) != code_json:
        changed.append(jit_code_path())
        if not check:
            _write(jit_code_path(), code_json)
    have = glob.glob(os.path.join(GOLDEN_DIR, 'asm', '*', '*.s')) + \
        glob.glob(os.path.join(GOLDEN_DIR, 'stages', '*.txt.xz')) + \
        glob.glob(os.path.join(GOLDEN_DIR, 'jit', '*', '*.s.xz'))
    for path in sorted(set(have) - wanted):
        changed.append(path)
        if not check:
            os.remove(path)
    return sorted(changed)


def _main(argv: ta.Sequence[str]) -> int:
    check = '--check' in argv
    changed = regenerate(check=check)
    for path in changed:
        print(os.path.relpath(path, GOLDEN_DIR))
    print(f'{len(changed)} golden file(s) {"differ" if check else "rewritten"}')
    return 1 if check and changed else 0


if __name__ == '__main__':
    raise SystemExit(_main(sys.argv[1:]))
