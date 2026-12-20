"""
Run the upstream `pyperformance` suite (`ref/pyperformance`) under CPython's interpreter, paal's JIT engines, and
(optionally) CinderX, PyPy, and GraalPy.

    ./python -m paal.tools.bench_pyperf --setup-venv                 # create .venv-pyperf (+ cinderx/pypy/graalpy)
    ./python -m paal.tools.bench_pyperf --jobs 8                     # run MANIFEST across all 7 columns in parallel
    ./python -m paal.tools.bench_pyperf richards nbody deltablue     # run selected benchmarks
    ./python -m paal.tools.bench_pyperf --group math --fast          # run a group/tag quickly
    ./python -m paal.tools.bench_pyperf --columns 'ceval,hir direct,cinderx,pypy,graalpy'
    ./python -m paal.tools.bench_pyperf --compare a.json b.json      # diff two saved JSON runs

Engines (columns):
    ceval          CPython interpreter (PGO+LTO 3.15.3t, no JIT installed)
    rote           paal.install(engine='rote')
    hir hookless   paal.install(engine='hir', hookless=True, direct_entries=True)
    hir direct     paal.install(engine='hir', hookless=False, direct_entries=True)
    cinderx        Meta's CinderX JIT extension (`cinderx.jit.auto()`) on GIL CPython (PGO+LTO 3.15/3.14)
    pypy           Latest PyPy 3 binary release auto-resolved & installed via ~/.pyenv
    graalpy        Latest GraalPy release auto-resolved & installed via ~/.pyenv

Execution model:
  Each (MANIFEST benchmark, engine) runs in its own fresh OS process. CPython/paal columns use `.venv-pyperf/bin/python`
  (built from the same interpreter binary as `.venv/bin/python`); `cinderx` uses a dedicated venv
  (`.venv-pyperf-cinderx`) built on a GIL-enabled CPython 3.15/3.14 from `~/.pyenv` (or `--cinderx-python`); `pypy`
  and `graalpy` auto-resolve the latest stable releases from `~/.pyenv`, install them via `pyenv install -s` if absent,
  and bootstrap dedicated venvs (`.venv-pyperf-pypy`, `.venv-pyperf-graalpy`).

  With `--jobs N` (N > 1), MANIFEST benchmarks run across N worker threads, each pinned via `taskset` to its own
  dedicated last-level (L3) cache domain when available so all columns of a given benchmark share identical hardware
  with minimal cross-worker cache contention. Benchmarks that share hardcoded localhost ports (e.g. `asyncio_tcp` and
  `asyncio_tcp_ssl`) are serialized within the same worker unit.

  For in-process benchmarks (95 of 99 MANIFEST entries), `run_benchmark.py` runs as `__main__` with `--in-process`:
  module imports and setup run first, then right before each `pyperf` benchmark calibrates loops or records values,
  paal installs & settles its JIT (or CinderX/PyPy/GraalPy run a time-bounded pre-calibration warmup without importing
  `paal`). This measures steady-state compiled execution with warm loop calibration and zero cross-engine contamination.

  The 4 subprocess command benchmarks (`2to3`, `python_startup`, `python_startup_no_site`, `stdlib_startup`) spawn
  nested Python processes via `runner.bench_command` and measure cold subprocess execution.
"""
import argparse
import atexit
import concurrent.futures
import datetime
import gc
import glob
import importlib
import json
import math
import os
import platform
import queue
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import types
import typing as ta

from ... import _rt
from ... import api
from ... import runtime
from ... import testing
from ...engines import get_engine
from ...utils import dataclasses as dc
from ..interpreter import interpreter_build


##


PAAL_COLUMNS: tuple[str, ...] = ('ceval', 'rote', 'hir hookless', 'hir direct')
EXTERNAL_COLUMNS: tuple[str, ...] = ('cinderx', 'pypy', 'graalpy')
COLUMNS: tuple[str, ...] = (*PAAL_COLUMNS, *EXTERNAL_COLUMNS)

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
_BENCH_ROOT = os.path.join(_REPO_ROOT, 'ref', 'pyperformance', 'pyperformance', 'data-files', 'benchmarks')
_MANIFEST_PATH = os.path.join(_BENCH_ROOT, 'MANIFEST')
_DEFAULT_VENV = os.path.join(_REPO_ROOT, '.venv-pyperf')
_DEFAULT_PYENV_ROOT = os.path.expanduser('~/.pyenv')
_HOOK_DIR = os.path.join(os.path.dirname(__file__), 'pyperf_site')
_VENV_VERSION_MARKER = '.paal-pyperf-version'

_DEFAULT_EXTERNAL_WARMUP: ta.Mapping[str, float] = frozendict({
    'cinderx': 2.0,
    'pypy': 2.0,
    'graalpy': 5.0,
})

# GC-only benchmarks excluded alongside tag='startup' in the ex-gc/startup summary row (all raw data is still recorded).
_GC_BENCHMARKS: frozenset[str] = frozenset({'btree_gc_only', 'gc_collect', 'gc_traversal'})

# Benchmarks that share hardcoded OS resources (bm_asyncio_tcp/run_benchmark.py binds 127.0.0.1:8882) and must not run
# concurrently under --jobs > 1.
_SERIAL_GROUPS: tuple[tuple[str, ...], ...] = (
    ('asyncio_tcp', 'asyncio_tcp_ssl'),
)

_ENV_ENGINE = 'PAAL_PYPERF_ENGINE'
_ENV_MODE = 'PAAL_PYPERF_MODE'
_ENV_THRESHOLD = 'PAAL_PYPERF_THRESHOLD'
_ENV_WORKERS = 'PAAL_PYPERF_WORKERS'
_ENV_SETTLE_TIMEOUT = 'PAAL_PYPERF_SETTLE_TIMEOUT'
_ENV_TIMEOUT = 'PAAL_PYPERF_TIMEOUT'
_ENV_FACTS_OUT = 'PAAL_PYPERF_FACTS_OUT'
_ENV_EXT_WARMUP = 'PAAL_PYPERF_EXT_WARMUP'

_PYPY_VER_RE = re.compile(r'^pypy(\d+)\.(\d+)-(\d+(?:\.\d+)*)$')
_GRAALPY_VER_RE = re.compile(r'^graalpy(?:(\d+)\.(\d+))?(-community)?-(\d+(?:\.\d+)*)$')
_CINDERX_PY_RE = re.compile(r'^3\.(14|15)\.(\d+)(-pgo-lto)?$')


@dc.dataclass(frozen=True, slots=True)
class BenchmarkEntry:
    name: str
    metafile: str
    runscript: str
    extra_opts: tuple[str, ...]
    tags: tuple[str, ...]
    requirements: str | None
    is_command: bool
    unsupported_implementations: tuple[str, ...] = ()


@dc.dataclass(slots=True)
class SubBenchResult:
    name: str
    manifest_name: str
    tags: tuple[str, ...]
    is_command: bool
    unit: str
    mean: float
    median: float
    minimum: float
    stdev: float
    n_values: int
    loops: int
    values: list[float] = dc.field(default_factory=list)


@dc.dataclass(slots=True)
class EngineRunResult:
    manifest_name: str
    engine: str
    status: str  # 'ok', 'fail', 'timeout'
    elapsed_s: float
    sub_results: list[SubBenchResult] = dc.field(default_factory=list)
    facts: dict[str, ta.Any] = dc.field(default_factory=dict)
    error: str = ''


##
# Manifest discovery (no dependency on pyperformance / pyperf in the coordinator)


def _normalize_tags(raw: ta.Any) -> tuple[str, ...]:
    if not raw:
        return ()
    if isinstance(raw, str):
        return tuple(t for t in raw.replace(',', ' ').split() if t)
    return tuple(str(t) for t in raw if t)


def _load_toml_with_base(metafile: str) -> tuple[dict[str, ta.Any], dict[str, ta.Any]]:
    with open(metafile, 'rb') as f:
        data = tomllib.load(f)
    project = dict(data.get('project') or {})
    tool = dict((data.get('tool') or {}).get('pyperformance') or {})

    rootdir, basename = os.path.split(metafile)
    base_spec = tool.get('inherits') or tool.get('base')
    if not base_spec and basename != 'pyproject.toml' and basename.startswith('bm_') and basename.endswith('.toml'):
        candidate = os.path.join(rootdir, 'pyproject.toml')
        if os.path.isfile(candidate):
            base_spec = candidate
    if base_spec:
        base_path = base_spec if os.path.isabs(base_spec) else os.path.join(rootdir, base_spec)
        if os.path.isfile(base_path) and os.path.abspath(base_path) != os.path.abspath(metafile):
            base_proj, base_tool = _load_toml_with_base(base_path)
            project = {**base_proj, **project}
            tool = {**base_tool, **tool}
    return project, tool


def _is_command_script(runscript: str) -> bool:
    try:
        with open(runscript, encoding='utf-8') as f:
            return '.bench_command(' in f.read()
    except OSError:
        return False


def load_manifest(manifest_path: str = _MANIFEST_PATH) -> list[BenchmarkEntry]:
    if not os.path.isfile(manifest_path):
        raise RuntimeError(
            f'pyperformance manifest not found at {manifest_path}; '
            f'is the ref/pyperformance submodule initialized?',
        )
    bench_dir = os.path.dirname(manifest_path)
    entries: list[BenchmarkEntry] = []
    in_benchmarks = False
    with open(manifest_path, encoding='utf-8') as f:
        for raw_line in f:
            line = raw_line.split('#', 1)[0].strip()
            if not line:
                continue
            if line.startswith('[') and line.endswith(']'):
                in_benchmarks = line[1:-1].strip() == 'benchmarks'
                continue
            if not in_benchmarks or line == 'name\tmetafile':
                continue
            parts = line.split('\t')
            if len(parts) != 2:
                continue
            name, meta = parts
            if meta == '<local>':
                metafile = os.path.join(bench_dir, f'bm_{name}', 'pyproject.toml')
            elif meta.startswith('<local:') and meta.endswith('>'):
                extra = meta[7:-1]
                metafile = os.path.join(bench_dir, f'bm_{extra}', f'bm_{name}.toml')
            else:
                metafile = os.path.join(bench_dir, meta)

            _, tool = _load_toml_with_base(metafile)
            rootdir = os.path.dirname(metafile)
            raw_script = tool.get('runscript')
            if raw_script:
                runscript = raw_script if os.path.isabs(raw_script) else os.path.join(rootdir, raw_script)
            else:
                runscript = os.path.join(rootdir, 'run_benchmark.py')
            extra_opts = tuple(str(x) for x in (tool.get('extra_opts') or ()))
            tags = _normalize_tags(tool.get('tags'))
            unsup = tuple(str(x).lower() for x in (tool.get('unsupported_implementations') or ()))
            req_path = os.path.join(rootdir, 'requirements.txt')
            requirements = req_path if os.path.isfile(req_path) and os.path.getsize(req_path) > 0 else None
            entries.append(BenchmarkEntry(
                name=name,
                metafile=metafile,
                runscript=runscript,
                extra_opts=extra_opts,
                tags=tags,
                requirements=requirements,
                is_command=_is_command_script(runscript),
                unsupported_implementations=unsup,
            ))
    return entries


def filter_benchmarks(
        entries: ta.Sequence[BenchmarkEntry],
        *,
        names: ta.Sequence[str] = (),
        groups: ta.Sequence[str] = (),
        excludes: ta.Sequence[str] = (),
) -> list[BenchmarkEntry]:
    selected = list(entries)
    if groups:
        group_set = set(groups)
        selected = [e for e in selected if group_set & set(e.tags) or 'all' in group_set]
    if names:
        wanted = set(names)
        known = {e.name for e in entries}
        unknown = sorted(wanted - known)
        if unknown:
            raise SystemExit(f'unknown benchmark(s): {", ".join(unknown)}')
        selected = [e for e in selected if e.name in wanted]
    if excludes:
        ex_set = set(excludes)
        selected = [e for e in selected if e.name not in ex_set and not (ex_set & set(e.tags))]
    return selected


##
# pyenv auto-lookup / auto-install (~/.pyenv) & .venv-pyperf bootstrap


def _parse_ver_tuple(raw: str) -> tuple[int, ...]:
    return tuple(int(part) for part in raw.split('.'))


def pyenv_executable(pyenv_root: str = _DEFAULT_PYENV_ROOT) -> str:
    root = os.path.expanduser(pyenv_root)
    exe = os.path.join(root, 'bin', 'pyenv')
    if not os.path.isfile(exe):
        raise RuntimeError(
            f'pyenv executable not found at {exe}; expected a pyenv clone in {root}',
        )
    return exe


def _pyenv_env(pyenv_root: str) -> dict[str, str]:
    root = os.path.expanduser(pyenv_root)
    env = dict(os.environ)
    env['PYENV_ROOT'] = root
    return env


def find_latest_pyenv_version(
        kind: str,
        *,
        pyenv_root: str = _DEFAULT_PYENV_ROOT,
        community: bool = False,
) -> str:
    """Query `~/.pyenv` for the latest stable binary release of `pypy` or `graalpy`."""

    exe = pyenv_executable(pyenv_root)
    proc = subprocess.run(
        [exe, 'install', '--list'],
        env=_pyenv_env(pyenv_root),
        capture_output=True,
        text=True,
        check=True,
    )
    candidates: list[tuple[ta.Any, str]] = []
    for raw in proc.stdout.splitlines():
        name = raw.strip()
        if not name:
            continue
        if kind == 'pypy':
            m = _PYPY_VER_RE.match(name)
            if m is None:
                continue
            py_ver = (int(m.group(1)), int(m.group(2)))
            impl_ver = _parse_ver_tuple(m.group(3))
            candidates.append(((py_ver, impl_ver), name))
        elif kind == 'graalpy':
            m = _GRAALPY_VER_RE.match(name)
            if m is None:
                continue
            is_comm = m.group(3) is not None
            if community and not is_comm:
                continue
            py_ver = (int(m.group(1)), int(m.group(2))) if m.group(1) and m.group(2) else (0, 0)
            impl_ver = _parse_ver_tuple(m.group(4))
            # Prefer highest GraalPy version, then highest Python version, then Oracle GraalVM over Community Edition.
            candidates.append(((impl_ver, py_ver, 0 if is_comm else 1), name))
        else:
            raise ValueError(f'unsupported external runtime: {kind!r}')

    if not candidates:
        raise RuntimeError(f'no stable {kind} versions found in {pyenv_root} (`pyenv install --list`)')
    candidates.sort(key=lambda item: item[0])
    return candidates[-1][1]


def _find_version_python(pyenv_root: str, version: str, kind: str) -> str | None:
    bin_dir = os.path.join(os.path.expanduser(pyenv_root), 'versions', version, 'bin')
    names = ('python3', 'python', 'pypy3') if kind == 'pypy' else ('python3', 'python', 'graalpy')
    for name in names:
        candidate = os.path.join(bin_dir, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def ensure_pyenv_version(
        kind: str,
        *,
        pyenv_root: str = _DEFAULT_PYENV_ROOT,
        version: str | None = None,
        community: bool = False,
) -> tuple[str, str]:
    """Resolve and (if absent) install the latest `pypy` or `graalpy` via `~/.pyenv`."""

    root = os.path.expanduser(pyenv_root)
    ver = version or find_latest_pyenv_version(kind, pyenv_root=root, community=community)
    py_exe = _find_version_python(root, ver, kind)
    if py_exe is not None:
        return ver, py_exe

    exe = pyenv_executable(root)
    print(f'Installing {kind} ({ver}) via {exe} ...', file=sys.stderr, flush=True)
    subprocess.run(
        [exe, 'install', '-s', ver],
        env=_pyenv_env(root),
        check=True,
    )
    py_exe = _find_version_python(root, ver, kind)
    if py_exe is None:
        raise RuntimeError(f'pyenv installed {ver} under {root}/versions/{ver}, but no python binary was found')
    return ver, py_exe


def _python_version_pair(python: str) -> tuple[int, int]:
    proc = subprocess.run(
        [python, '-c', 'import sys; print(sys.version_info[0], sys.version_info[1])'],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        parts = proc.stdout.strip().split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            return int(parts[0]), int(parts[1])
    return (3, 15)


def setup_venv(
        venv_dir: str = _DEFAULT_VENV,
        base_python: str | None = None,
        *,
        use_uv: bool = True,
        impl_name: str | None = None,
        extra_packages: ta.Sequence[str] = (),
        marker_version: str | None = None,
        pip_timeout_s: float = 300.0,
) -> str:
    base = os.path.realpath(base_python or sys.executable)
    venv_py = os.path.join(venv_dir, 'bin', 'python')
    uv = shutil.which('uv') if use_uv else None

    print(f'Setting up pyperformance venv at {venv_dir} using {base}', file=sys.stderr, flush=True)
    if not os.path.exists(venv_py):
        if uv:
            subprocess.run([uv, 'venv', '--python', base, venv_dir], check=True)
        else:
            subprocess.run([base, '-m', 'venv', venv_dir], check=True)

    def _pip_install(*args: str) -> int:
        cmd = [uv, 'pip', 'install', '--python', venv_py, *args] if uv else [venv_py, '-m', 'pip', 'install', *args]
        try:
            proc = subprocess.run(cmd, timeout=pip_timeout_s, check=False)
        except subprocess.TimeoutExpired:
            print(f'WARNING: pip install timed out after {pip_timeout_s:.0f}s: {" ".join(args)}',
                  file=sys.stderr, flush=True)
            return 124
        return proc.returncode

    core_reqs = os.path.join(_REPO_ROOT, 'ref', 'pyperformance', 'pyperformance', 'requirements', 'requirements.txt')
    if os.path.isfile(core_reqs):
        if _pip_install('-r', core_reqs) != 0:
            # Fallback if optional core dep (e.g. psutil sdist) fails: ensure pyperf itself is installed.
            if _pip_install('pyperf', 'packaging') != 0:
                raise RuntimeError('failed to install pyperformance core requirements')
    elif _pip_install('pyperf', 'psutil', 'packaging') != 0:
        raise RuntimeError('failed to install pyperf/psutil/packaging')

    if extra_packages:
        if _pip_install(*extra_packages) != 0:
            raise RuntimeError(f'failed to install extra packages: {", ".join(extra_packages)}')

    py_ver = _python_version_pair(venv_py)
    vendor_2to3 = os.path.join(_BENCH_ROOT, 'bm_2to3', 'vendor')
    if py_ver >= (3, 13) and os.path.isdir(vendor_2to3):
        with tempfile.TemporaryDirectory(prefix='paal_pyperf_2to3_') as tmp_2to3:
            vendor_copy = os.path.join(tmp_2to3, 'vendor')
            shutil.copytree(vendor_2to3, vendor_copy)
            _pip_install('--no-deps', vendor_copy)

    seen_reqs: set[str] = set()
    failed: list[str] = []
    for entry in load_manifest():
        if impl_name and impl_name in entry.unsupported_implementations:
            continue
        if entry.requirements and entry.requirements not in seen_reqs:
            seen_reqs.add(entry.requirements)
            if _pip_install('-r', entry.requirements) != 0:
                failed.append(entry.name)
    if failed:
        print(
            f'WARNING: failed to install deps for ({impl_name or "cpython"}): {", ".join(failed)}',
            file=sys.stderr,
            flush=True,
        )

    if marker_version is not None:
        with open(os.path.join(venv_dir, _VENV_VERSION_MARKER), 'w', encoding='utf-8') as f:
            f.write(marker_version + '\n')
    return venv_py


def find_cinderx_base_python(pyenv_root: str = _DEFAULT_PYENV_ROOT) -> str:
    """
    Locate a GIL-enabled CPython 3.15/3.14 interpreter in `~/.pyenv/versions` for CinderX.

    Prefers PGO+LTO builds and higher minor/patch versions (e.g. `3.15.3-pgo-lto`). Excludes free-threaded (`*t`)
    builds by default because CinderX's free-threaded JIT currently serializes JIT entrypoints behind a global guard
    lock and runs 2-3x slower than GIL CinderX; pass `--cinderx-python` to override explicitly.
    """

    versions_dir = os.path.join(os.path.expanduser(pyenv_root), 'versions')
    candidates: list[tuple[tuple[int, int, int], str]] = []
    if os.path.isdir(versions_dir):
        for name in os.listdir(versions_dir):
            m = _CINDERX_PY_RE.match(name)
            if m is None:
                continue
            minor = int(m.group(1))
            patch = int(m.group(2))
            is_pgo = 1 if m.group(3) else 0
            bin_dir = os.path.join(versions_dir, name, 'bin')
            for exe_name in ('python3', 'python'):
                exe = os.path.join(bin_dir, exe_name)
                if os.path.isfile(exe) and os.access(exe, os.X_OK):
                    candidates.append(((is_pgo, minor, patch), exe))
                    break
    if candidates:
        candidates.sort(key=lambda item: item[0])
        return candidates[-1][1]
    raise RuntimeError(
        f'no GIL CPython 3.14/3.15 found under {versions_dir}; '
        f'install one in pyenv or pass --cinderx-python PATH',
    )


def ensure_cinderx_python(
        *,
        pyenv_root: str = _DEFAULT_PYENV_ROOT,
        venv_base: str = _DEFAULT_VENV,
        python: str | None = None,
        force_setup: bool = False,
) -> tuple[str, str]:
    """Ensure `.venv-pyperf-cinderx` exists with `cinderx` and pyperformance requirements installed."""

    base_py = os.path.realpath(python or find_cinderx_base_python(pyenv_root))
    venv_dir = f'{venv_base}-cinderx'
    venv_py = os.path.join(venv_dir, 'bin', 'python')
    marker_path = os.path.join(venv_dir, _VENV_VERSION_MARKER)
    marker = f'cinderx:{base_py}'
    recorded = ''
    if os.path.isfile(marker_path):
        try:
            with open(marker_path, encoding='utf-8') as f:
                recorded = f.read().strip()
        except OSError:
            recorded = ''

    if force_setup or not os.path.isfile(venv_py) or recorded != marker:
        if os.path.isdir(venv_dir) and recorded and recorded != marker:
            print(f'Replacing stale cinderx venv {venv_dir} ({recorded} -> {marker})', file=sys.stderr, flush=True)
            shutil.rmtree(venv_dir)
        setup_venv(
            venv_dir,
            base_py,
            use_uv=True,
            impl_name='cpython',
            extra_packages=('cinderx',),
            marker_version=marker,
        )

    return 'cinderx', venv_py


def ensure_external_python(
        kind: str,
        *,
        pyenv_root: str = _DEFAULT_PYENV_ROOT,
        venv_base: str = _DEFAULT_VENV,
        version: str | None = None,
        community: bool = False,
        force_setup: bool = False,
) -> tuple[str, str]:
    """Ensure latest `pypy`/`graalpy` is installed via `~/.pyenv` and has a populated venv."""

    ver, base_py = ensure_pyenv_version(kind, pyenv_root=pyenv_root, version=version, community=community)
    venv_dir = f'{venv_base}-{kind}'
    venv_py = os.path.join(venv_dir, 'bin', 'python')
    marker_path = os.path.join(venv_dir, _VENV_VERSION_MARKER)
    recorded = ''
    if os.path.isfile(marker_path):
        try:
            with open(marker_path, encoding='utf-8') as f:
                recorded = f.read().strip()
        except OSError:
            recorded = ''

    if force_setup or not os.path.isfile(venv_py) or recorded != ver:
        if os.path.isdir(venv_dir) and recorded and recorded != ver:
            print(f'Replacing stale {kind} venv {venv_dir} ({recorded} -> {ver})', file=sys.stderr, flush=True)
            shutil.rmtree(venv_dir)
        # Never use `uv` for external runtimes so PyPy/GraalPy use their native venv & pip (incl. GraalPy autopatch).
        setup_venv(venv_dir, base_py, use_uv=False, impl_name=kind, marker_version=ver)

    return ver, venv_py


##
# Worker-side activation (invoked from pyperf_site/sitecustomize.py)


_WORKER_STATE: dict[str, ta.Any] = {
    'installed': False,
    'settled_s': {},
    'still_compiling': [],
    'engine': '',
}


def _install_engine(engine: str, *, threshold: int, compile_workers: int) -> None:
    if engine == 'ceval':
        return
    if engine == 'rote':
        api.install(engine='rote', threshold=threshold, compile_workers=compile_workers)
    elif engine == 'hir hookless':
        api.install(
            engine='hir',
            hookless=True,
            direct_entries=True,
            threshold=threshold,
            compile_workers=compile_workers,
        )
    elif engine == 'hir direct':
        api.install(
            engine='hir',
            hookless=False,
            direct_entries=True,
            threshold=threshold,
            compile_workers=compile_workers,
        )
    else:
        raise ValueError(f'unknown engine: {engine!r}')


def _collect_facts() -> dict[str, ta.Any]:
    kinds: dict[str, int] = {}
    deopts = 0
    code_bytes = 0
    seen: set[int] = set()
    for o in gc.get_objects():
        if isinstance(o, types.FunctionType) and id(o.__code__) not in seen:
            seen.add(id(o.__code__))
            md = api.get_compiled_metadata(o)
            if md:
                kind = str(md.get('kind'))
                kinds[kind] = kinds.get(kind, 0) + 1
                code_bytes += int(md.get('code_bytes') or 0)
                deopts += int((api.get_code_state(o) or {}).get('deopts') or 0)
    facts: dict[str, ta.Any] = {
        'settled_s': {k: round(v, 2) for k, v in _WORKER_STATE['settled_s'].items()},
        'still_compiling': sorted(set(_WORKER_STATE['still_compiling'])),
        'kinds': kinds,
        'code_kb': code_bytes // 1024,
        'deopts': deopts,
        'compiles': runtime._RUNTIME.compiles,  # noqa: SLF001
        'optimized_compiles': runtime._RUNTIME.optimized_compiles,  # noqa: SLF001
    }
    if _WORKER_STATE['engine'].startswith('hir'):
        try:
            eng = get_engine('hir')
        except Exception:  # noqa: BLE001
            return facts
        facts.update({
            'hir_compiled': getattr(eng, 'compiled', 0),
            'hir_by_tier': dict(getattr(eng, 'by_tier', {})),
            'hir_refused': dict(getattr(eng, 'refused', {})),
            'hir_errors': [
                f'{err.qualname}: {err.traceback.strip().splitlines()[-1][:160]}'
                for err in getattr(eng, 'errors', [])[-5:]
            ],
        })
    return facts


def _settle_task(
        task_name: str,
        task_func: ta.Callable[[ta.Any, int], ta.Any],
        dummy_task: ta.Any,
        *,
        settle_timeout_s: float,
        threshold: int = 2,
        engine: str = '',
) -> None:
    """
    Drive `task_func` until the JIT has compiled, tier-promoted, and settled with zero background compiles in flight.

    All settle-loop bookkeeping runs with `_rt.set_thread_disabled(True)` so `wait_jit_idle()`, `is_runtime_idle()`,
    and runtime counters never queue themselves for compilation or spuriously bump `_RUNTIME.compiles`.
    """

    _rt.set_thread_disabled(True)
    try:
        promote_after = 0
        if engine.startswith('hir'):
            from ...hir.runtime import tiers  # noqa: PLC0415

            promote_after = tiers.FIRST.promote_after
        promote_loops = threshold + promote_after

        started = time.monotonic()
        deadline = started + settle_timeout_s

        # First call measures the single-call timescale and starts queuing hot functions.
        _rt.set_thread_disabled(False)
        try:
            t0 = time.perf_counter()
            task_func(dummy_task, 1)
            one_s = max(time.perf_counter() - t0, 1e-9)
        finally:
            _rt.set_thread_disabled(True)
        testing.wait_jit_idle(timeout=max(1.0, deadline - time.monotonic()))

        # Choose a per-pass batch size large enough to cross threshold + promote_after + RETIER_AFTER quickly
        # without spending excessive wall time or serial wait_jit_idle barriers on slower benchmarks.
        if one_s < 0.0005:
            batch = 64
        elif one_s < 0.005:
            batch = 16
        elif one_s < 0.05:
            batch = max(4, min(16, int(0.25 / one_s)))
        elif one_s < 0.20:
            batch = max(3, min(6, int(0.50 / one_s)))
        elif one_s < 0.70:
            batch = 2
        else:
            batch = 1

        calm_passes = 0
        total_loops = 1
        # Ensure once-per-iter functions cross `threshold + FIRST.promote_after` on moderate-timescale benchmarks
        # (and `threshold + has_loop promote (4)` on slower ones) before settling. Include `batch` headroom because
        # hookless swaps / queuing passes can execute up to one batch in ceval before Tier-1 native calls begin.
        min_loops = max(10, promote_loops + batch + 2) if one_s < 0.25 else 7
        max_passes = max(20 if one_s < 0.15 else 12, (min_loops + batch - 1) // batch + 6)
        for i in range(max_passes):
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            before = (runtime._RUNTIME.compiles, runtime._RUNTIME.swaps[1])  # noqa: SLF001
            n_loops = batch
            if i == 0 and batch > 1 and one_s >= 0.05:
                # Cross `threshold` cleanly on pass 0 without burning `batch - 1` extra calls in ceval before Tier-1.
                n_loops = max(1, threshold - 1)
            elif i == 1 and one_s < 0.05 and n_loops < promote_loops:
                n_loops = promote_loops
            elif i == 0 and batch == 1 and one_s < 0.05:
                n_loops = 2
            _rt.set_thread_disabled(False)
            try:
                task_func(dummy_task, n_loops)
            finally:
                _rt.set_thread_disabled(True)
            total_loops += n_loops
            testing.wait_jit_idle(timeout=max(1.0, deadline - time.monotonic()))
            after = (runtime._RUNTIME.compiles, runtime._RUNTIME.swaps[1])  # noqa: SLF001
            if after == before and runtime.is_runtime_idle():
                calm_passes += 1
                if calm_passes >= 2 and total_loops >= min_loops:
                    break
            else:
                calm_passes = 0

        _WORKER_STATE['settled_s'][task_name] = time.monotonic() - started
        if not runtime.is_runtime_idle():
            _WORKER_STATE['still_compiling'].append(task_name)
    finally:
        _rt.set_thread_disabled(False)


def activate_command_child() -> None:
    """Install the requested engine directly in a `bench_command` child subprocess."""

    engine = os.environ.get(_ENV_ENGINE, '')
    if not engine or engine == 'ceval':
        return
    threshold = int(os.environ.get(_ENV_THRESHOLD, '2'))
    compile_workers = int(os.environ.get(_ENV_WORKERS, '0'))
    _WORKER_STATE['engine'] = engine
    _install_engine(engine, threshold=threshold, compile_workers=compile_workers)
    atexit.register(api.shutdown)


def _register_worker_finish(facts_out: str) -> None:
    if _WORKER_STATE.get('finish_registered'):
        return
    _WORKER_STATE['finish_registered'] = True

    def _finish() -> None:
        if _WORKER_STATE['installed']:
            _rt.set_thread_disabled(True)
            try:
                facts = _collect_facts()
                if facts_out:
                    try:
                        with open(facts_out, 'w', encoding='utf-8') as f:
                            json.dump(facts, f)
                    except OSError:
                        pass
            finally:
                _rt.set_thread_disabled(False)
            api.shutdown()

    atexit.register(_finish)


def run_inprocess_bench(
        manager: ta.Any,
        orig_create_bench: ta.Callable[[ta.Any], ta.Any],
        cfg: ta.Mapping[str, ta.Any],
) -> ta.Any:
    """Called lazily by `pyperf_site/sitecustomize.py` when an in-process benchmark begins."""

    engine = str(cfg['engine'])
    threshold = int(cfg['threshold'])
    compile_workers = int(cfg['compile_workers'])
    settle_timeout_s = float(cfg['settle_timeout_s'])
    proc_timeout_s = float(cfg.get('timeout_s') or 0.0)
    facts_out = str(cfg['facts_out'])
    _WORKER_STATE['engine'] = engine

    # Bound cumulative settle time across multi-sub-benchmark scripts (e.g. `sympy` with 4 sub-benchmarks) so they
    # cannot exhaust the outer subprocess timeout solely in settle loops (no-op for single-benchmark scripts).
    effective_settle_s = settle_timeout_s
    if proc_timeout_s > 0.0:
        spent_s = sum(_WORKER_STATE['settled_s'].values())
        proc_settle_cap = max(12.0, proc_timeout_s * 0.55 - spent_s)
        effective_settle_s = min(effective_settle_s, proc_settle_cap)

    worker_mod = importlib.import_module('pyperf._worker')

    _rt.set_thread_disabled(True)
    try:
        if not _WORKER_STATE['installed']:
            _install_engine(engine, threshold=threshold, compile_workers=compile_workers)
            # `api.install()` resets `set_thread_disabled(False)` in its finally block; re-disable for harness setup.
            _rt.set_thread_disabled(True)
            _WORKER_STATE['installed'] = True
            _register_worker_finish(facts_out)

        task_name = str(getattr(manager, '_task_name'))
        orig_task_func = getattr(manager, '_task_func')
        func_meta = getattr(manager, '_func_metadata')
        dummy_task = worker_mod.WorkerProcessTask(manager.runner, task_name, orig_task_func, func_meta)
        _settle_task(
            task_name,
            orig_task_func,
            dummy_task,
            settle_timeout_s=effective_settle_s,
            threshold=threshold,
            engine=engine,
        )

        # Keep pyperf's own loop harness, metadata collector (psutil/platform), and JSON dumper out of the JIT queue
        # so compiles/deopts/code_kb reflect only the benchmark itself and no background compiles start mid-run.
        def wrapped_task_func(task: ta.Any, loops: int) -> ta.Any:
            _rt.set_thread_disabled(False)
            try:
                return orig_task_func(task, loops)
            finally:
                _rt.set_thread_disabled(True)

        setattr(manager, '_task_func', wrapped_task_func)
        _rt.set_thread_disabled(True)
        try:
            return orig_create_bench(manager)
        finally:
            setattr(manager, '_task_func', orig_task_func)
    except BaseException:
        _rt.set_thread_disabled(False)
        raise


##
# Coordinator: spawn one isolated subprocess per (benchmark, engine)


def _parse_pyperf_json(path: str, entry: BenchmarkEntry) -> list[SubBenchResult]:
    with open(path, encoding='utf-8') as f:
        doc = json.load(f)
    root_meta = doc.get('metadata') or {}
    results: list[SubBenchResult] = []
    for bm in doc.get('benchmarks') or []:
        bm_meta = {**root_meta, **(bm.get('metadata') or {})}
        name = str(bm_meta.get('name') or entry.name)
        unit = str(bm_meta.get('unit') or 'second')
        values: list[float] = []
        loops = 1
        for run in bm.get('runs') or []:
            rm = run.get('metadata') or {}
            if 'loops' in rm:
                loops = int(rm['loops'])
            vals = run.get('values')
            if vals:
                values.extend(float(v) for v in vals)
        if not values:
            continue
        mean = statistics.fmean(values)
        median = statistics.median(values)
        minimum = min(values)
        stdev = statistics.stdev(values) if len(values) > 1 else 0.0
        results.append(SubBenchResult(
            name=name,
            manifest_name=entry.name,
            tags=entry.tags,
            is_command=entry.is_command,
            unit=unit,
            mean=mean,
            median=median,
            minimum=minimum,
            stdev=stdev,
            n_values=len(values),
            loops=loops,
            values=values,
        ))
    return results


def _cache_groups() -> list[list[int]]:
    """The CPUs of each last-level (L3) cache on Linux, with CPU 0's group last (interrupts land there)."""

    groups: dict[str, list[int]] = {}
    for path in glob.glob('/sys/devices/system/cpu/cpu[0-9]*/cache/index3/shared_cpu_list'):
        try:
            with open(path, encoding='utf-8') as f:
                text = f.read().strip()
        except OSError:
            continue
        cpus: list[int] = []
        for part in text.split(','):
            lo, _, hi = part.partition('-')
            cpus.extend(range(int(lo), int(hi or lo) + 1))
        groups[text] = cpus
    allowed = os.sched_getaffinity(0) if hasattr(os, 'sched_getaffinity') else set()
    return sorted((g for g in groups.values() if set(g) <= allowed), key=lambda g: (min(g) == 0, min(g)))


def _build_cpu_slots(jobs: int) -> list[list[int] | None]:
    """Allocate dedicated L3 cache domain(s) per parallel worker when available."""

    if jobs <= 1 or shutil.which('taskset') is None:
        return [None] * max(1, jobs)
    groups = _cache_groups()
    if len(groups) >= jobs:
        per_slot = len(groups) // jobs
        return [
            [cpu for g in groups[i * per_slot:(i + 1) * per_slot] for cpu in g]
            for i in range(jobs)
        ]
    if hasattr(os, 'sched_getaffinity'):
        allowed = sorted(os.sched_getaffinity(0))
        if len(allowed) >= jobs:
            return [allowed[i::jobs] for i in range(jobs)]
    return [None] * jobs


def _group_work_units(entries: ta.Sequence[BenchmarkEntry]) -> list[list[BenchmarkEntry]]:
    """Group benchmarks that must not run concurrently (shared hardcoded ports) into sequential units."""

    group_by_name: dict[str, int] = {}
    for gid, grp in enumerate(_SERIAL_GROUPS):
        for name in grp:
            group_by_name[name] = gid

    units: list[list[BenchmarkEntry]] = []
    unit_idx_for_gid: dict[int, int] = {}
    for entry in entries:
        entry_gid = group_by_name.get(entry.name)
        if entry_gid is None:
            units.append([entry])
        elif entry_gid not in unit_idx_for_gid:
            unit_idx_for_gid[entry_gid] = len(units)
            units.append([entry])
        else:
            units[unit_idx_for_gid[entry_gid]].append(entry)
    return units


def run_one(
        entry: BenchmarkEntry,
        engine: str,
        *,
        python: str,
        values: int,
        warmups: int,
        min_time: float,
        threshold: int,
        compile_workers: int,
        settle_timeout_s: float,
        timeout_s: float,
        hash_seed: str | None,
        external_warmup_s: float = 0.0,
        cpu_affinity: ta.Sequence[int] | None = None,
) -> EngineRunResult:
    started = time.monotonic()
    is_external = engine in EXTERNAL_COLUMNS
    is_cinderx = engine == 'cinderx'
    if is_external and not is_cinderx and engine in entry.unsupported_implementations:
        return EngineRunResult(
            manifest_name=entry.name,
            engine=engine,
            status='skip',
            elapsed_s=0.0,
            error=f'declared unsupported on {engine}',
        )

    with tempfile.TemporaryDirectory(prefix=f'paal_pyperf_{entry.name}_') as tmp:
        out_json = os.path.join(tmp, 'pyperf.json')
        facts_json = os.path.join(tmp, 'facts.json')

        env = dict(os.environ)
        if not is_external:
            py_parts = [_HOOK_DIR, _REPO_ROOT]
            if existing := env.get('PYTHONPATH'):
                py_parts.append(existing)
            env['PYTHONPATH'] = os.pathsep.join(py_parts)
        elif is_cinderx or (not entry.is_command and external_warmup_s > 0.0):
            # External JITs get only `_HOOK_DIR` (stdlib-only hook, never imports `paal`).
            py_parts = [_HOOK_DIR]
            if existing := env.get('PYTHONPATH'):
                py_parts.append(existing)
            env['PYTHONPATH'] = os.pathsep.join(py_parts)

        if hash_seed is not None:
            env['PYTHONHASHSEED'] = hash_seed

        if entry.is_command:
            cmd = [
                python,
                entry.runscript,
                *entry.extra_opts,
                '--quiet',
                '--processes', '1',
                '--values', str(values),
                '--warmups', str(warmups),
                '--min-time', str(min_time),
                '--output', out_json,
            ]
            if is_cinderx:
                env[_ENV_ENGINE] = engine
                env[_ENV_MODE] = 'cinderx_command_child'
                cmd.extend([
                    '--inherit-environ',
                    ','.join([
                        'PYTHONPATH',
                        'PYTHONHASHSEED',
                        _ENV_ENGINE,
                        _ENV_MODE,
                    ]),
                ])
            elif not is_external and engine != 'ceval':
                env[_ENV_ENGINE] = engine
                env[_ENV_MODE] = 'command_child'
                env[_ENV_THRESHOLD] = str(threshold)
                # Always 0 workers for short-lived command subprocesses so startup doesn't spawn worker pools.
                env[_ENV_WORKERS] = '0'
                cmd.extend([
                    '--inherit-environ',
                    ','.join([
                        'PYTHONPATH',
                        'PYTHONHASHSEED',
                        _ENV_ENGINE,
                        _ENV_MODE,
                        _ENV_THRESHOLD,
                        _ENV_WORKERS,
                    ]),
                ])
        else:
            cmd = [
                python,
                entry.runscript,
                *entry.extra_opts,
                '--in-process',
                '--quiet',
                '--processes', '1',
                '--values', str(values),
                '--warmups', str(warmups),
                '--min-time', str(min_time),
                '--output', out_json,
            ]
            if is_cinderx:
                env[_ENV_ENGINE] = engine
                env[_ENV_MODE] = 'cinderx_inprocess'
                env[_ENV_EXT_WARMUP] = str(external_warmup_s)
                env[_ENV_FACTS_OUT] = facts_json
            elif is_external:
                if external_warmup_s > 0.0:
                    env[_ENV_ENGINE] = engine
                    env[_ENV_MODE] = 'external_inprocess'
                    env[_ENV_EXT_WARMUP] = str(external_warmup_s)
            elif engine != 'ceval':
                env[_ENV_ENGINE] = engine
                env[_ENV_MODE] = 'inprocess'
                env[_ENV_THRESHOLD] = str(threshold)
                env[_ENV_WORKERS] = str(compile_workers)
                env[_ENV_SETTLE_TIMEOUT] = str(settle_timeout_s)
                env[_ENV_TIMEOUT] = str(timeout_s)
                env[_ENV_FACTS_OUT] = facts_json

        if cpu_affinity and (taskset := shutil.which('taskset')):
            cmd = [taskset, '-c', ','.join(str(c) for c in cpu_affinity), *cmd]

        try:
            proc = subprocess.run(
                cmd,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return EngineRunResult(
                manifest_name=entry.name,
                engine=engine,
                status='timeout',
                elapsed_s=time.monotonic() - started,
                error=f'timed out after {timeout_s:.0f}s',
            )

        elapsed = time.monotonic() - started
        facts: dict[str, ta.Any] = {}
        if os.path.isfile(facts_json):
            try:
                with open(facts_json, encoding='utf-8') as f:
                    facts = json.load(f)
            except (OSError, json.JSONDecodeError):
                pass

        if proc.returncode != 0 or not os.path.isfile(out_json):
            tail = (proc.stderr or proc.stdout or '').strip().splitlines()[-8:]
            err_msg = f'exit {proc.returncode}: ' + ' | '.join(tail)
            return EngineRunResult(
                manifest_name=entry.name,
                engine=engine,
                status='fail',
                elapsed_s=elapsed,
                facts=facts,
                error=err_msg[:500],
            )

        try:
            sub_results = _parse_pyperf_json(out_json, entry)
        except Exception as exc:  # noqa: BLE001
            return EngineRunResult(
                manifest_name=entry.name,
                engine=engine,
                status='fail',
                elapsed_s=elapsed,
                facts=facts,
                error=f'failed to parse pyperf JSON: {exc}',
            )

        return EngineRunResult(
            manifest_name=entry.name,
            engine=engine,
            status='ok',
            elapsed_s=elapsed,
            sub_results=sub_results,
            facts=facts,
        )


##
# Formatting, geometric means, and comparison


def _format_time(seconds: float) -> str:
    if seconds >= 1.0:
        return f'{seconds:7.3f} s '
    if seconds >= 1e-3:
        return f'{seconds * 1e3:7.2f} ms'
    if seconds >= 1e-6:
        return f'{seconds * 1e6:7.2f} us'
    return f'{seconds * 1e9:7.1f} ns'


def _geomean(ratios: ta.Sequence[float]) -> float | None:
    valid = [r for r in ratios if r > 0.0 and math.isfinite(r)]
    if not valid:
        return None
    return math.exp(sum(math.log(r) for r in valid) / len(valid))


def _stat_value(res: SubBenchResult, stat: str) -> float:
    if stat == 'median':
        return res.median
    if stat == 'min':
        return res.minimum
    return res.mean


def _print_report(
        columns: ta.Sequence[str],
        runs: ta.Mapping[str, ta.Mapping[str, EngineRunResult]],
        entries: ta.Sequence[BenchmarkEntry],
        *,
        stat: str,
        interp_line: str,
        interp_lines: ta.Mapping[str, str] | None = None,
) -> None:
    # Build ordered list of sub-benchmarks seen across any column.
    sub_order: list[str] = []
    sub_seen: set[str] = set()
    sub_meta: dict[str, tuple[str, tuple[str, ...], bool]] = {}
    by_col_sub: dict[str, dict[str, SubBenchResult]] = {c: {} for c in columns}

    for entry in entries:
        found_any = False
        for col in columns:
            run = runs.get(entry.name, {}).get(col)
            if run is None:
                continue
            for sr in run.sub_results:
                found_any = True
                by_col_sub[col][sr.name] = sr
                if sr.name not in sub_seen:
                    sub_seen.add(sr.name)
                    sub_order.append(sr.name)
                    sub_meta[sr.name] = (entry.name, entry.tags, entry.is_command)
        if not found_any and entry.name not in sub_seen:
            sub_seen.add(entry.name)
            sub_order.append(entry.name)
            sub_meta[entry.name] = (entry.name, entry.tags, entry.is_command)

    name_w = max(24, max((len(n) for n in sub_order), default=24) + 2)
    base_col = columns[0]
    other_cols = columns[1:]
    ratio_w = max(16, max((len(c) + len(base_col) + 3 for c in other_cols), default=16))

    print()
    if interp_line:
        print(interp_line)
    if interp_lines:
        for col in columns:
            if col in EXTERNAL_COLUMNS and col in interp_lines:
                print(f'interpreter ({col}): {interp_lines[col]}')
    print(f'stat: {stat} (ratios < 1.00x mean faster than {base_col})')
    hdr = (
        f'{"benchmark":<{name_w}}'
        + ''.join(f'{c:>13}' for c in columns)
        + ''.join(f'{c + "/" + base_col:>{ratio_w}}' for c in other_cols)
    )
    print(hdr)
    print('-' * len(hdr))

    inproc_ratios: dict[str, list[float]] = {c: [] for c in other_cols}
    common_inproc_ratios: dict[str, list[float]] = {c: [] for c in other_cols}
    ex_gc_inproc_ratios: dict[str, list[float]] = {c: [] for c in other_cols}
    common_ex_gc_inproc_ratios: dict[str, list[float]] = {c: [] for c in other_cols}
    all_ratios: dict[str, list[float]] = {c: [] for c in other_cols}
    tag_ratios: dict[str, dict[str, list[float]]] = {}
    per_col_ratios: dict[str, list[tuple[float, str]]] = {c: [] for c in other_cols}

    for sname in sub_order:
        mname, tags, is_cmd = sub_meta[sname]
        is_gc_or_startup = mname in _GC_BENCHMARKS or 'startup' in tags
        label = f'{sname} [cmd]' if is_cmd else sname
        base_sr = by_col_sub[base_col].get(sname)
        base_v = _stat_value(base_sr, stat) if base_sr is not None else None
        all_cols_ok = (
            not is_cmd
            and base_v is not None
            and base_v > 0
            and all(by_col_sub[c].get(sname) is not None for c in other_cols)
        )

        time_cells: list[str] = []
        ratio_cells: list[str] = []
        for col in columns:
            sub = by_col_sub[col].get(sname)
            if sub is not None:
                v = _stat_value(sub, stat)
                time_cells.append(f'{_format_time(v):>13}')
            else:
                run = runs.get(mname, {}).get(col)
                st = run.status.upper() if run is not None else 'MISS'
                time_cells.append(f'{st:>13}')
            if col != base_col:
                if sub is not None and base_v is not None and base_v > 0:
                    ratio = _stat_value(sub, stat) / base_v
                    ratio_cells.append(f'{ratio:{ratio_w - 1}.2f}x')
                    all_ratios[col].append(ratio)
                    if not is_cmd:
                        inproc_ratios[col].append(ratio)
                        if not is_gc_or_startup:
                            ex_gc_inproc_ratios[col].append(ratio)
                            per_col_ratios[col].append((ratio, sname))
                            if all_cols_ok:
                                common_ex_gc_inproc_ratios[col].append(ratio)
                        if all_cols_ok:
                            common_inproc_ratios[col].append(ratio)
                    for tag in (tags or ('other',)):
                        tag_ratios.setdefault(tag, {c: [] for c in other_cols})[col].append(ratio)
                else:
                    ratio_cells.append(f'{"-":>{ratio_w}}')

        print(f'{label:<{name_w}}' + ''.join(time_cells) + ''.join(ratio_cells))

    print('-' * len(hdr))

    def _print_geomean_row(title: str, bucket: ta.Mapping[str, list[float]]) -> None:
        cells = ''.join(f'{"":>13}' for _ in columns)
        rcells = []
        for c in other_cols:
            gm = _geomean(bucket.get(c, []))
            if gm is not None:
                s = f'{gm:.3f}x ({len(bucket[c])})'
                rcells.append(f'{s:>{ratio_w}}')
            else:
                rcells.append(f'{"-":>{ratio_w}}')
        print(f'{title:<{name_w}}{cells}' + ''.join(rcells))

    if any(ex_gc_inproc_ratios[c] for c in other_cols):
        _print_geomean_row('geomean (ex-gc/startup)', ex_gc_inproc_ratios)
        if other_cols and len({len(ex_gc_inproc_ratios[c]) for c in other_cols}) > 1:
            _print_geomean_row('geomean (common ex-gc)', common_ex_gc_inproc_ratios)
    _print_geomean_row('geomean (in-process)', inproc_ratios)
    if other_cols and len({len(inproc_ratios[c]) for c in other_cols}) > 1:
        _print_geomean_row('geomean (common in-proc)', common_inproc_ratios)
    if any(sub_meta[s][2] for s in sub_order):
        _print_geomean_row('geomean (all)', all_ratios)

    if len(tag_ratios) > 1:
        print()
        print('Geometric mean by tag:')
        for tag in sorted(tag_ratios):
            _print_geomean_row(f'  tag:{tag}', tag_ratios[tag])

    # Engine diagnostics summary
    print()
    for col in columns:
        ok = sum(1 for e in entries if (r := runs.get(e.name, {}).get(col)) and r.status == 'ok')
        skips = sum(1 for e in entries if (r := runs.get(e.name, {}).get(col)) and r.status == 'skip')
        fails = [(e.name, runs[e.name][col]) for e in entries
                 if e.name in runs and col in runs[e.name] and runs[e.name][col].status not in ('ok', 'skip')]
        tot_compiles = 0
        tot_opt = 0
        tot_deopts = 0
        tot_kb = 0
        refused_agg: dict[str, int] = {}
        err_list: list[tuple[str, str]] = []
        still_list: list[str] = []
        for e in entries:
            r = runs.get(e.name, {}).get(col)
            if r is None or not r.facts:
                continue
            f = r.facts
            tot_compiles += int(f.get('compiles', 0))
            tot_opt += int(f.get('optimized_compiles', 0))
            tot_deopts += int(f.get('deopts', 0))
            tot_kb += int(f.get('code_kb', 0))
            for rk, rv in (f.get('hir_refused') or {}).items():
                refused_agg[rk] = refused_agg.get(rk, 0) + int(rv)
            for err in (f.get('hir_errors') or ()):
                err_list.append((e.name, str(err)))
            for sc in (f.get('still_compiling') or ()):
                still_list.append(f'{e.name}:{sc}')
        summary = f'{col}: {ok}/{len(entries)} manifest benchmarks ok'
        if skips:
            summary += f' ({skips} skipped)'
        if col in PAAL_COLUMNS and col != 'ceval':
            summary += f'; {tot_compiles} compiles ({tot_opt} opt), {tot_kb} KB code, {tot_deopts} deopts'
        elif col == 'cinderx' and tot_compiles:
            summary += f'; {tot_compiles} compiles, {tot_kb} KB code'
        print(summary)
        if fails:
            for fname, fr in fails:
                print(f'  FAIL {fname} ({fr.status}): {fr.error}')
        if refused_agg:
            top_ref = sorted(refused_agg.items(), key=lambda kv: -kv[1])[:8]
            print('  refused: ' + ', '.join(f'{k}={v}' for k, v in top_ref))
        if err_list:
            print(f'  hir_errors ({len(err_list)}):')
            for ename, emsg in err_list[:10]:
                print(f'    {ename}: {emsg}')
        if still_list:
            print(f'  still_compiling ({len(still_list)}): {", ".join(still_list[:10])}')

    # Highlight best & worst vs base_col for key JIT columns (ex-gc/startup)
    if other_cols:
        focus_cols: list[str] = []
        for candidate in ('hir direct', 'cinderx', 'pypy', 'graalpy'):
            if candidate in other_cols:
                focus_cols.append(candidate)
        if not focus_cols:
            focus_cols.append(other_cols[-1])
        for focus in focus_cols:
            ranked = sorted(per_col_ratios[focus])
            if len(ranked) >= 6:
                print(
                    f'\nFastest {focus} vs {base_col} (ex-gc/startup): '
                    + ', '.join(f'{n}={r:.2f}x' for r, n in ranked[:8]),
                )
                print(
                    f'Slowest {focus} vs {base_col} (ex-gc/startup): '
                    + ', '.join(f'{n}={r:.2f}x' for r, n in ranked[-8:][::-1]),
                )


def _git_rev_parse(repo_dir: str) -> str:
    proc = subprocess.run(
        ['git', '-C', repo_dir, 'rev-parse', 'HEAD'],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.stdout.strip() if proc.returncode == 0 else ''


def _host_info() -> dict[str, ta.Any]:
    cpu_model = platform.processor()
    if os.path.isfile('/proc/cpuinfo'):
        try:
            with open('/proc/cpuinfo', encoding='utf-8') as f:
                for line in f:
                    if line.startswith('model name'):
                        cpu_model = line.split(':', 1)[1].strip()
                        break
        except OSError:
            pass
    uname = platform.uname()
    os_desc = f'{uname.system} {uname.release} {uname.version}'.strip()
    return {
        'arch': platform.machine(),
        'os': os_desc,
        'cpu_model': cpu_model,
        'logical_cpus': os.cpu_count() or 1,
    }


def _save_json(
        path: str,
        *,
        columns: ta.Sequence[str],
        interp_line: str,
        runs: ta.Mapping[str, ta.Mapping[str, EngineRunResult]],
        interp_lines: ta.Mapping[str, str] | None = None,
        entry_order: ta.Sequence[str] | None = None,
        run_config: ta.Mapping[str, ta.Any] | None = None,
        git_commit: str | None = None,
        ref_pyperf_commit: str | None = None,
        host: ta.Mapping[str, ta.Any] | None = None,
) -> None:
    if entry_order is not None:
        ordered_names = [n for n in entry_order if n in runs]
        ordered_names.extend(n for n in runs if n not in ordered_names)
    else:
        ordered_names = list(runs)

    payload: dict[str, ta.Any] = {
        'schema_version': 1,
        'captured_at': datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'git_commit': git_commit if git_commit is not None else _git_rev_parse(_REPO_ROOT),
        'ref_pyperformance_commit': (
            ref_pyperf_commit if ref_pyperf_commit is not None
            else _git_rev_parse(os.path.join(_REPO_ROOT, 'ref', 'pyperformance'))
        ),
        'host': dict(host) if host is not None else _host_info(),
        'run_config': dict(run_config) if run_config is not None else {},
        'interpreter': interp_line,
        'interpreters': dict(interp_lines) if interp_lines else {},
        'columns': list(columns),
        'runs': {
            mname: {col: dc.asdict(runs[mname][col]) for col in columns if col in runs[mname]}
            for mname in ordered_names
        },
    }
    abs_path = os.path.abspath(path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    tmp_path = f'{abs_path}.tmp'
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp_path, abs_path)


def _compare_json(path_a: str, path_b: str, *, column: str | None, stat: str) -> None:
    with open(path_a, encoding='utf-8') as f:
        doc_a = json.load(f)
    with open(path_b, encoding='utf-8') as f:
        doc_b = json.load(f)

    cols_a = doc_a.get('columns') or []
    cols_b = doc_b.get('columns') or []
    target = column or ('hir direct' if 'hir direct' in cols_b else (cols_b[-1] if cols_b else 'hir direct'))

    def _extract(doc: dict[str, ta.Any], col: str) -> dict[str, tuple[float, bool]]:
        out: dict[str, tuple[float, bool]] = {}
        for col_map in (doc.get('runs') or {}).values():
            run = col_map.get(col)
            if not run or run.get('status') != 'ok':
                continue
            for sr in run.get('sub_results') or []:
                key = 'minimum' if stat == 'min' else stat
                out[sr['name']] = (float(sr[key]), bool(sr.get('is_command')))
        return out

    a_vals = _extract(doc_a, target)
    b_vals = _extract(doc_b, target)
    a_ceval = _extract(doc_a, 'ceval') if 'ceval' in cols_a else {}
    b_ceval = _extract(doc_b, 'ceval') if 'ceval' in cols_b else {}

    names = sorted(set(a_vals) & set(b_vals))
    if not names:
        raise SystemExit(f'no overlapping benchmarks for column {target!r} between {path_a} and {path_b}')

    name_w = max(24, max(len(n) for n in names) + 2)
    print(f'Comparing {target!r} ({stat}):')
    print(f'  A: {path_a}')
    print(f'  B: {path_b}')
    print(f'{"benchmark":<{name_w}}{"A":>13}{"B":>13}{"B/A":>10}{"A/ceval":>10}{"B/ceval":>10}')
    print('-' * (name_w + 56))

    inproc_ba: list[float] = []
    all_ba: list[float] = []
    for n in names:
        va, is_cmd = a_vals[n]
        vb, _ = b_vals[n]
        ba = vb / va if va > 0 else float('nan')
        all_ba.append(ba)
        if not is_cmd:
            inproc_ba.append(ba)
        ac = f'{va / a_ceval[n][0]:9.2f}x' if n in a_ceval and a_ceval[n][0] > 0 else f'{"-":>10}'
        bc = f'{vb / b_ceval[n][0]:9.2f}x' if n in b_ceval and b_ceval[n][0] > 0 else f'{"-":>10}'
        print(f'{n:<{name_w}}{_format_time(va):>13}{_format_time(vb):>13}{ba:9.2f}x{ac}{bc}')
    print('-' * (name_w + 56))
    if (gm := _geomean(inproc_ba)) is not None:
        print(f'{"geomean (in-process)":<{name_w}}{"":>26}{gm:9.3f}x  ({len(inproc_ba)} benches)')
    if (gm_all := _geomean(all_ba)) is not None and len(all_ba) != len(inproc_ba):
        print(f'{"geomean (all)":<{name_w}}{"":>26}{gm_all:9.3f}x  ({len(all_ba)} benches)')


def _interpreter_line_for(python: str) -> str:
    if os.path.realpath(python) == os.path.realpath(sys.executable):
        return interpreter_build()
    proc = subprocess.run(
        [python, '-c', 'from paal.tools.interpreter import interpreter_build; print(interpreter_build())'],
        env={**os.environ, 'PYTHONPATH': _REPO_ROOT},
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return interpreter_build()


def _external_interpreter_line(version: str, python: str) -> str:
    proc = subprocess.run(
        [python, '-c', 'import sys; print(" ".join(sys.version.splitlines()))'],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return f'{version} ({proc.stdout.strip()})'
    return version


def _cinderx_interpreter_line(python: str) -> str:
    proc = subprocess.run(
        [
            python,
            '-c',
            (
                'import importlib.metadata; '
                'from paal.tools.interpreter import interpreter_build; '
                'v = importlib.metadata.version("cinderx"); '
                'b = interpreter_build().removeprefix("interpreter: "); '
                'print(f"cinderx {v} ({b})")'
            ),
        ],
        env={**os.environ, 'PYTHONPATH': _REPO_ROOT},
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return _external_interpreter_line('cinderx', python)


def _parse_args(argv: ta.Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog='python -m paal.tools.bench_pyperf',
        description=(
            'Run upstream pyperformance benchmarks across ceval (PGO+LTO), rote, hir hookless, hir direct, '
            'cinderx, pypy, and graalpy.'
        ),
    )
    p.add_argument('benchmarks', nargs='*', help='Specific MANIFEST benchmark names to run (default: all).')
    p.add_argument('--list', action='store_true', help='List all MANIFEST benchmarks and their tags, then exit.')
    p.add_argument(
        '--setup-venv',
        action='store_true',
        help='Create/update .venv-pyperf and external cinderx/pypy/graalpy venvs for selected --columns.',
    )
    p.add_argument('--venv', default=_DEFAULT_VENV, help=f'Path to pyperformance venv (default: {_DEFAULT_VENV}).')
    p.add_argument('--python', default=None, help='Explicit CPython executable for ceval/rote/hir columns.')
    p.add_argument(
        '--cinderx-python',
        default=None,
        help='Explicit CPython executable for cinderx (default: auto-detect GIL PGO+LTO 3.15/3.14 in pyenv).',
    )
    p.add_argument(
        '--pyenv-root',
        default=_DEFAULT_PYENV_ROOT,
        help=f'Path to pyenv clone used to auto-lookup/install cinderx/pypy/graalpy (default: {_DEFAULT_PYENV_ROOT}).',
    )
    p.add_argument('--pypy-version', default=None, help='Explicit pyenv PyPy version (default: auto-latest).')
    p.add_argument('--graalpy-version', default=None, help='Explicit pyenv GraalPy version (default: auto-latest).')
    p.add_argument(
        '--graalpy-community',
        action='store_true',
        help='Use GraalPy Community Edition instead of Oracle GraalVM when auto-resolving latest GraalPy.',
    )
    p.add_argument('--group', action='append', default=[], help='Filter to benchmarks with this tag (repeatable).')
    p.add_argument('--exclude', action='append', default=[], help='Exclude benchmark name or tag (repeatable).')
    p.add_argument(
        '--columns',
        default=','.join(COLUMNS),
        help=f'Comma-separated engines to run (default: {",".join(COLUMNS)}).',
    )
    p.add_argument(
        '-j',
        '--jobs',
        type=int,
        default=1,
        help='Parallel benchmark workers, each pinned to its own L3 cache domain when available (default: 1).',
    )
    p.add_argument('--fast', action='store_true', help='Faster, rougher run (values=3, warmups=1, min-time=0.05).')
    p.add_argument('--rigorous', action='store_true', help='More samples per benchmark (values=10, warmups=3).')
    p.add_argument('--values', type=int, default=None, help='Number of timed pyperf values per benchmark (default: 5).')
    p.add_argument('--warmups', type=int, default=None, help='Number of pyperf warmup values after JIT settle.')
    p.add_argument('--min-time', type=float, default=None, help='pyperf --min-time in seconds (default: 0.1).')
    p.add_argument(
        '--external-warmup',
        type=float,
        default=None,
        help='Seconds of pre-calibration warmup for cinderx/pypy/graalpy (default: 2s cinderx/pypy, 5s graalpy).',
    )
    p.add_argument('--threshold', type=int, default=2, help='paal.install(threshold=...) (default: 2).')
    p.add_argument(
        '--compile-workers',
        type=int,
        default=None,
        help='paal.install(compile_workers=...) for in-process warmup (default: auto-sized to available cores/CCX).',
    )
    p.add_argument('--settle-timeout', type=float, default=60.0, help='Max seconds to settle JIT per sub-benchmark.')
    p.add_argument('--timeout', type=float, default=180.0, help='Max seconds per (benchmark, engine) subprocess.')
    p.add_argument('--hash-seed', default='0', help='PYTHONHASHSEED for workers ("random" for randomized).')
    p.add_argument('--stat', choices=('mean', 'median', 'min'), default='mean', help='Statistic for table & ratios.')
    p.add_argument('--json-out', default=None, help='Save full results + JIT diagnostics to JSON file.')
    p.add_argument('--compare', nargs=2, metavar=('A_JSON', 'B_JSON'), help='Compare two saved JSON result files.')
    p.add_argument('--compare-column', default=None, help='Column to compare with --compare (default: hir direct).')
    p.add_argument('-q', '--quiet', action='store_true', help='Suppress per-benchmark progress lines on stderr.')
    return p.parse_args(argv)


def main(argv: ta.Sequence[str] | None = None) -> None:
    args = _parse_args(argv)

    if args.compare:
        _compare_json(args.compare[0], args.compare[1], column=args.compare_column, stat=args.stat)
        return

    if args.jobs < 1:
        raise SystemExit('--jobs must be >= 1')

    columns = tuple(c.strip() for c in args.columns.split(',') if c.strip())
    if not columns or not set(columns) <= set(COLUMNS):
        raise SystemExit(f'--columns must be a subset of: {", ".join(COLUMNS)}')

    need_cpython = any(c in PAAL_COLUMNS for c in columns)
    need_paal_jit = any(c in PAAL_COLUMNS and c != 'ceval' for c in columns)
    need_external = tuple(c for c in columns if c in EXTERNAL_COLUMNS)

    if args.setup_venv:
        if need_cpython:
            setup_venv(args.venv, args.python)
        for ext in need_external:
            if ext == 'cinderx':
                ensure_cinderx_python(
                    pyenv_root=args.pyenv_root,
                    venv_base=args.venv,
                    python=args.cinderx_python,
                    force_setup=True,
                )
            else:
                ext_ver = args.pypy_version if ext == 'pypy' else args.graalpy_version
                ensure_external_python(
                    ext,
                    pyenv_root=args.pyenv_root,
                    venv_base=args.venv,
                    version=ext_ver,
                    community=(args.graalpy_community if ext == 'graalpy' else False),
                    force_setup=True,
                )
        if not args.benchmarks and not args.group and not args.list:
            return

    entries = load_manifest()
    if args.list:
        for e in entries:
            tags = ','.join(e.tags) if e.tags else '-'
            kind = ' [cmd]' if e.is_command else ''
            print(f'{e.name:34} tags={tags:16} opts={" ".join(e.extra_opts)}{kind}')
        print(f'\nTotal: {len(entries)} MANIFEST benchmarks')
        return

    if need_paal_jit and not testing.native_backend():
        raise SystemExit('no native backend for this arch; JIT modes unavailable')

    col_python: dict[str, str] = {}
    interp_lines: dict[str, str] = {}
    interp_line = ''

    if need_cpython:
        cpy = args.python or os.path.join(args.venv, 'bin', 'python')
        if not os.path.isfile(cpy):
            raise SystemExit(
                f'pyperformance python not found at {cpy}\n'
                f'Run with --setup-venv first to create {args.venv}.',
            )
        interp_line = _interpreter_line_for(cpy)
        for c in columns:
            if c in PAAL_COLUMNS:
                col_python[c] = cpy
                interp_lines[c] = interp_line

    for ext in need_external:
        if ext == 'cinderx':
            _, ext_py = ensure_cinderx_python(
                pyenv_root=args.pyenv_root,
                venv_base=args.venv,
                python=args.cinderx_python,
            )
            col_python[ext] = ext_py
            interp_lines[ext] = _cinderx_interpreter_line(ext_py)
        else:
            ext_ver = args.pypy_version if ext == 'pypy' else args.graalpy_version
            ver, ext_py = ensure_external_python(
                ext,
                pyenv_root=args.pyenv_root,
                venv_base=args.venv,
                version=ext_ver,
                community=(args.graalpy_community if ext == 'graalpy' else False),
            )
            col_python[ext] = ext_py
            interp_lines[ext] = _external_interpreter_line(ver, ext_py)

    selected = filter_benchmarks(entries, names=args.benchmarks, groups=args.group, excludes=args.exclude)
    if not selected:
        raise SystemExit('no benchmarks matched filters')

    if args.fast:
        values = args.values if args.values is not None else 3
        warmups = args.warmups if args.warmups is not None else 1
        min_time = args.min_time if args.min_time is not None else 0.05
    elif args.rigorous:
        values = args.values if args.values is not None else 10
        warmups = args.warmups if args.warmups is not None else 3
        min_time = args.min_time if args.min_time is not None else 0.1
    else:
        values = args.values if args.values is not None else 5
        warmups = args.warmups if args.warmups is not None else 2
        min_time = args.min_time if args.min_time is not None else 0.1

    jobs = min(args.jobs, len(selected))
    cpu_slots = _build_cpu_slots(jobs)
    if args.compile_workers is not None:
        compile_workers = args.compile_workers
    elif jobs == 1:
        compile_workers = min(8, max(1, (os.cpu_count() or 2) // 4))
    else:
        slot_cpus = len(cpu_slots[0]) if cpu_slots[0] else max(1, (os.cpu_count() or 2) // jobs)
        # During wait_jit_idle the main thread sleeps; size compile workers to the slot's physical cores.
        compile_workers = min(8, max(1, slot_cpus // 2))

    hash_seed = None if args.hash_seed == 'random' else str(args.hash_seed)
    ext_warmup_map = {
        ext: (
            args.external_warmup
            if args.external_warmup is not None
            else _DEFAULT_EXTERNAL_WARMUP[ext] * (0.5 if args.fast else 1.0)
        )
        for ext in need_external
    }

    git_commit = _git_rev_parse(_REPO_ROOT)
    ref_pyperf_commit = _git_rev_parse(os.path.join(_REPO_ROOT, 'ref', 'pyperformance'))
    host = _host_info()
    entry_order = [e.name for e in selected]
    cmd_str = ' '.join(shlex.quote(a) for a in (argv if argv is not None else sys.argv))
    base_run_config: dict[str, ta.Any] = {
        'command': cmd_str,
        'values': values,
        'warmups': warmups,
        'min_time_s': min_time,
        'threshold': args.threshold,
        'compile_workers': compile_workers,
        'settle_timeout_s': args.settle_timeout,
        'timeout_s': args.timeout,
        'hash_seed': args.hash_seed,
        'external_warmup_s': ext_warmup_map,
        'jobs': jobs,
    }

    if not args.quiet and jobs > 1:
        pinned_desc = (
            f'L3-pinned ({len(cpu_slots[0])} CPUs/slot)'
            if cpu_slots[0] is not None
            else 'unpinned'
        )
        print(
            f'Running {len(selected)} benchmarks x {len(columns)} columns with --jobs {jobs} '
            f'({pinned_desc}, compile_workers={compile_workers})',
            file=sys.stderr,
            flush=True,
        )

    runs: dict[str, dict[str, EngineRunResult]] = {}
    t_suite = time.monotonic()
    total_jobs = len(selected) * len(columns)
    done = 0
    done_benches = 0
    lock = threading.Lock()

    def _format_run_tail(
            res: EngineRunResult,
            col: str,
            base_sub: ta.Mapping[str, float],
    ) -> str:
        if res.status != 'ok':
            return f'{res.status.upper()} ({res.elapsed_s:.1f}s): {res.error}'
        if len(res.sub_results) == 1:
            sr = res.sub_results[0]
            v = _stat_value(sr, args.stat)
            ratio_s = ''
            if col != columns[0] and sr.name in base_sub and base_sub[sr.name] > 0:
                ratio_s = f' ({v / base_sub[sr.name]:.2f}x)'
            extra = ''
            if res.facts:
                if 'deopts' in res.facts:
                    extra = f' [{res.facts.get("compiles", 0)}c, {res.facts.get("deopts", 0)}d]'
                elif 'compiles' in res.facts:
                    extra = f' [{res.facts.get("compiles", 0)}c]'
            return f'{_format_time(v).strip()}{ratio_s} in {res.elapsed_s:.1f}s{extra}'
        return f'{len(res.sub_results)} sub-benches in {res.elapsed_s:.1f}s'

    def _run_entry(entry: BenchmarkEntry, cpus: list[int] | None, bench_idx: int) -> None:
        nonlocal done, done_benches
        entry_runs: dict[str, EngineRunResult] = {}
        base_sub: dict[str, float] = {}
        for col in columns:
            if jobs == 1 and not args.quiet:
                done += 1
                print(
                    f'[{bench_idx}/{len(selected)} {done}/{total_jobs}] {entry.name} ({col}) ... ',
                    end='',
                    file=sys.stderr,
                    flush=True,
                )
            ext_warmup_s = ext_warmup_map.get(col, 0.0)
            res = run_one(
                entry,
                col,
                python=col_python[col],
                values=values,
                warmups=warmups,
                min_time=min_time,
                threshold=args.threshold,
                compile_workers=compile_workers,
                settle_timeout_s=args.settle_timeout,
                timeout_s=args.timeout,
                hash_seed=hash_seed,
                external_warmup_s=ext_warmup_s,
                cpu_affinity=cpus,
            )
            entry_runs[col] = res
            if col == columns[0] and res.status == 'ok':
                for sr in res.sub_results:
                    base_sub[sr.name] = _stat_value(sr, args.stat)
            tail = _format_run_tail(res, col, base_sub)
            with lock:
                if jobs > 1:
                    done += 1
                    if not args.quiet:
                        print(
                            f'[{done}/{total_jobs}] {entry.name} ({col}): {tail}',
                            file=sys.stderr,
                            flush=True,
                        )
                elif not args.quiet:
                    print(tail, file=sys.stderr, flush=True)

        with lock:
            runs[entry.name] = entry_runs
            done_benches += 1
            if args.json_out:
                _save_json(
                    args.json_out,
                    columns=columns,
                    interp_line=interp_line,
                    interp_lines=interp_lines,
                    runs=runs,
                    entry_order=entry_order,
                    run_config={**base_run_config, 'total_elapsed_s': round(time.monotonic() - t_suite, 1)},
                    git_commit=git_commit,
                    ref_pyperf_commit=ref_pyperf_commit,
                    host=host,
                )

    if jobs == 1:
        for idx, entry in enumerate(selected, 1):
            _run_entry(entry, None, idx)
    else:
        slot_queue: queue.SimpleQueue[list[int] | None] = queue.SimpleQueue()
        for slot in cpu_slots:
            slot_queue.put(slot)
        units = _group_work_units(selected)

        def _worker(unit: list[BenchmarkEntry]) -> None:
            cpus = slot_queue.get()
            try:
                for entry in unit:
                    _run_entry(entry, cpus, 0)
            finally:
                slot_queue.put(cpus)

        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            futs = [pool.submit(_worker, unit) for unit in units]
            for fut in concurrent.futures.as_completed(futs):
                fut.result()

    total_elapsed = time.monotonic() - t_suite
    if args.json_out:
        _save_json(
            args.json_out,
            columns=columns,
            interp_line=interp_line,
            interp_lines=interp_lines,
            runs=runs,
            entry_order=entry_order,
            run_config={**base_run_config, 'total_elapsed_s': round(total_elapsed, 1)},
            git_commit=git_commit,
            ref_pyperf_commit=ref_pyperf_commit,
            host=host,
        )

    if not args.quiet:
        print(f'\nCompleted {total_jobs} runs in {total_elapsed:.1f}s', file=sys.stderr, flush=True)

    _print_report(
        columns,
        runs,
        selected,
        stat=args.stat,
        interp_line=interp_line,
        interp_lines=interp_lines,
    )


if __name__ == '__main__':
    main()
