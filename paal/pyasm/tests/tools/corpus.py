"""
Test-only qbe corpus access: invoke pyqbe as a subprocess (keeping the iron curtain - pyasm never imports pyqbe) to
get the assembly text for a .ssa file at a given target, plus the embedded driver/output extraction from the .ssa,
mirroring tools/test.sh.
"""
import functools
import glob
import importlib.util
import os.path
import re
import subprocess
import sys


##


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
CORPUS_DIR = os.path.join(ROOT, 'paal', 'pyqbe', 'tests', 'cases')  # (a path, not an import: see above)

# the sibling pyqbe package's dotted name, resolved relatively (never imported - see module docstring)
PYQBE_MODULE = importlib.util.resolve_name('....pyqbe', __package__)


@functools.cache
def corpus_files() -> tuple[str, ...]:
    return tuple(sorted(glob.glob(os.path.join(CORPUS_DIR, '*.ssa'))))


def read_ssa(path: str) -> str:
    with open(path) as f:
        return f.read()


def pyqbe_assemble(path: str, target: str) -> str:
    proc = subprocess.run(  # noqa: S603
        [sys.executable, '-m', PYQBE_MODULE, '-t', target, path],
        cwd=ROOT,
        capture_output=True,
        check=False,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'pyqbe failed on {path} ({target}):\n{proc.stderr.decode("utf-8", "replace")}')
    return proc.stdout.decode('utf-8')


def target_skipped(text: str, target: str) -> bool:
    first = text.splitlines()[0] if text else ''
    return re.search(rf'skip.* {target}( .*)?$', first) is not None


def extract_section(what: str, text: str) -> str:
    """Extract a `# >>> what ... # <<<` block (driver/output), mirroring tools/test.sh's awk + sed pipeline."""

    lines = []
    on = False
    for line in text.splitlines(keepends=True):
        if line.startswith(f'# >>> {what}'):
            on = True
            continue
        if line.startswith('# <<<'):
            on = False
            continue
        if on:
            line = line.replace('# ', '', 1)
            body = line.rstrip('\n')
            nl = line[len(body):]
            if body.endswith('#'):
                line = body[:-1] + nl
            lines.append(line)
    return ''.join(lines)
