"""
Global cache-busting epoch fingerprint for the HIR persistent code cache.

Any change to the CPython build, `_rt.so` native extension, struct layout offsets/flags, target architecture,
or `paal` / `paal/hir/vault` compiler sources produces a distinct epoch digest so stale machine code is never
loaded across compiler or runtime updates.

Modes:
- `'fast'` (default): uses `paal.__about__.__revision__` when build-stamped (zero filesystem walk), otherwise
  fingerprints `_rt` and `paal`'s `.py` tree by `(st_size, st_mtime_ns)` via `os.scandir` (~2 ms cold boot).
- `'content'`: hashes the full byte contents of `_rt` and every `.py` source file with SHA-256.
"""
import hashlib
import os
import platform
import sys
import typing as ta

from ... import _rt
from ...__about__ import __revision__ as _paal_revision
from ...cpy.layout import object_layout
from ...utils import dataclasses as dc
from ..lowering.entrymeta import layout as entry_layout


EpochMode: ta.TypeAlias = ta.Literal['fast', 'content']


##


CACHE_FORMAT_VERSION = 11

# Source trees whose edits alter HIR lifting, lowering, legalization, QBE/ASM emission, ll stubs, or vault reload.
_PAAL_SUBDIRS: tuple[str, ...] = (
    'asm',
    'bytecode',
    'cpy',
    'hir',
    'llpy',
    'mir',
    'opinfo',
    'qbe',
    'sites',
    'utils',
)

_SKIP_DIRS = frozenset({'__pycache__', 'tests', 'bench', '.pytest_cache'})

_CACHED: dict[EpochMode, tuple[str, ta.Mapping[str, str]]] = {}


def _is_address_field(name: str) -> bool:
    return (
        name.endswith('_addr') or
        name in (
            'stackref_none',
            'small_int_zero_addr',
            'deopt_sentinel',
            'code_extra_index',
        )
    )


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest_mapping_structural(mapping: ta.Mapping[str, ta.Any]) -> str:
    parts: list[str] = []
    for k in sorted(mapping):
        if _is_address_field(k):
            continue
        v = mapping[k]
        if isinstance(v, (int, bool)):
            parts.append(f'{k}={int(v)};')

        elif isinstance(v, str):
            parts.append(f'{k}={v};')

    return _digest(''.join(parts).encode('utf-8'))


def _digest_rt_build_info(info: ta.Mapping[str, ta.Any]) -> str:
    # Exclude `python_version` (compiler/build-date banner) so shared vs non-shared and cross-distro builds of the
    # same pinned CPython ABI match, while `rt_source_hash`, sanitizers, and platform/pin flags are all hashed.
    return _digest_mapping_structural({k: v for k, v in info.items() if k != 'python_version'})


def _digest_struct_fields(obj: ta.Any) -> str:
    if dc.is_dataclass(obj):
        names = tuple(f.name for f in dc.fields(obj))
    else:
        names = getattr(obj, '_fields', ())

    return _digest_mapping_structural({f: getattr(obj, f) for f in names})


def _digest_file(path: str) -> str:
    fd = os.open(path, os.O_RDONLY)
    try:
        h = hashlib.sha256()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            h.update(chunk)
        return h.hexdigest()
    finally:
        os.close(fd)


def _stat_fingerprint(path: str) -> str:
    st = os.stat(path)
    return f'{st.st_size}:{st.st_mtime_ns}'


def _scan_py_files(
        root: str,
        prefix: str,
        *,
        fast: bool,
        out: dict[str, str],
) -> None:
    if not os.path.isdir(root):
        return

    stack: list[tuple[str, str]] = [(root, prefix)]
    while stack:
        cur_dir, cur_pref = stack.pop()
        try:
            it = os.scandir(cur_dir)
        except OSError:
            continue
        with it:
            for entry in it:
                name = entry.name
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if name not in _SKIP_DIRS:
                            stack.append((entry.path, f'{cur_pref}/{name}'))
                    elif name.endswith('.py'):
                        rel = f'{cur_pref}/{name}'
                        if fast:
                            st = entry.stat(follow_symlinks=True)
                            out[rel] = f'{st.st_size}:{st.st_mtime_ns}'
                        else:
                            out[rel] = _digest_file(entry.path)
                except OSError:
                    continue


def epoch_inputs(
        *,
        extra_salt: str = '',
        mode: EpochMode = 'fast',
        revision: str | None = None,
) -> dict[str, str]:
    """
    Everything the epoch is a hash of, by name, each with a fingerprint of its own: the interpreter, `_rt`'s binary,
    the layouts, and either the build stamp (`__revision__`) or every source file (the names with a `/` in them). Two
    processes that disagree on the epoch disagree on one of these, and comparing what each was made from says which.
    """

    if mode not in ('fast', 'content'):
        raise ValueError(f'unsupported epoch mode: {mode!r}')

    fast = mode == 'fast'
    rev = revision if revision is not None else _paal_revision
    out: dict[str, str] = {}
    gil_fn = getattr(sys, '_is_gil_enabled', None)
    gil_on = bool(gil_fn()) if gil_fn is not None else True
    py_ver = (
        f'{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}'
        f'-{sys.version_info.releaselevel}'
    )
    out['python'] = (
        f'py={py_ver} abi={sys.abiflags} endian={sys.byteorder} '
        f'gil={int(gil_on)} os={sys.platform} arch={platform.machine()}'
    )
    if extra_salt:
        out['salt'] = _digest(extra_salt.encode('utf-8'))

    # Fingerprint `_rt` by its compiled C++ source-tree hash + build ABI flags (`tsan`/`asan`/`ubsan`/platform/pin)
    # rather than linked `.so` binary bytes/mtime, so two `_rt.so` binaries built from identical `paal/_rt` sources
    # (e.g. shared vs non-shared CPython, different toolchains/RUNPATHs, or wheel unpack mtimes) share one epoch
    # while any C++ edit+rebuild or sanitizer/ABI change invalidates immediately.
    build_info = _rt.get_build_info()
    rt_file = getattr(_rt, '__file__', None)
    if build_info.get('rt_source_hash'):
        out['_rt'] = _digest_rt_build_info(build_info)
    elif isinstance(rt_file, str) and os.path.isfile(rt_file):
        out['_rt'] = _stat_fingerprint(rt_file) if (fast and not rev) else _digest_file(rt_file)
    else:
        out['_rt'] = _digest_rt_build_info(build_info)

    # Structural offsets/flags/masks (excluding ASLR addresses).
    out['object_layout'] = _digest_struct_fields(object_layout())
    out['entry_layout'] = _digest_struct_fields(entry_layout())
    out['type_layout'] = _digest_mapping_structural(_rt.get_type_layout())
    out['long_layout'] = _digest_mapping_structural(_rt.get_long_layout())
    out['float_layout'] = _digest_mapping_structural(_rt.get_float_layout())
    out['ll_layout'] = _digest_mapping_structural(_rt.get_ll_layout())

    if fast and rev:
        out['revision'] = rev
        return out

    # Fingerprint all relevant compiler source files (including vault and llpy).
    pkg_name = __name__.partition('.')[0]
    pkg_root = os.path.dirname(os.path.abspath(rt_file)) if isinstance(rt_file, str) and rt_file else ''
    if pkg_root and os.path.isdir(pkg_root):
        try:
            with os.scandir(pkg_root) as it:
                for entry in it:
                    name = entry.name
                    if name.endswith('.py') and entry.is_file(follow_symlinks=True):
                        rel = f'{pkg_name}/{name}'
                        if fast:
                            st = entry.stat(follow_symlinks=True)
                            out[rel] = f'{st.st_size}:{st.st_mtime_ns}'
                        else:
                            out[rel] = _digest_file(entry.path)
        except OSError:
            pass

        for sub in _PAAL_SUBDIRS:
            _scan_py_files(os.path.join(pkg_root, sub), f'{pkg_name}/{sub}', fast=fast, out=out)

    return out


def format_epoch_manifest(inputs: ta.Mapping[str, str]) -> str:
    """Canonical human-readable UTF-8 manifest whose SHA-256 prefix defines the cache epoch."""

    lines = [f'format=hir-codecache-v{CACHE_FORMAT_VERSION}']
    for name in sorted(inputs):
        val = inputs[name].replace('\r', '\\r').replace('\n', '\\n')
        lines.append(f'{name}={val}')
    return '\n'.join(lines) + '\n'


def epoch_manifest(
        *,
        extra_salt: str = '',
        mode: EpochMode = 'fast',
        revision: str | None = None,
) -> str:
    """Return the exact human-readable manifest string hashed by `compute_epoch(...)`."""

    return format_epoch_manifest(epoch_inputs(extra_salt=extra_salt, mode=mode, revision=revision))


def _epoch_of(inputs: ta.Mapping[str, str]) -> str:
    return hashlib.sha256(format_epoch_manifest(inputs).encode('utf-8')).hexdigest()[:16]


def compute_epoch(*, extra_salt: str = '', mode: EpochMode = 'fast', revision: str | None = None) -> str:
    """Compute the 16-hex-character epoch fingerprint for this exact runtime and compiler tree."""

    return _epoch_of(epoch_inputs(extra_salt=extra_salt, mode=mode, revision=revision))


def _current(mode: EpochMode = 'fast') -> tuple[str, ta.Mapping[str, str]]:
    cached = _CACHED.get(mode)
    if cached is None:
        inputs = epoch_inputs(mode=mode)
        cached = (_epoch_of(inputs), inputs)
        _CACHED[mode] = cached
    return cached


def current_epoch(*, mode: EpochMode = 'fast') -> str:
    """Process-cached epoch fingerprint."""

    return _current(mode)[0]


def current_epoch_inputs(*, mode: EpochMode = 'fast') -> ta.Mapping[str, str]:
    """What the process-cached epoch was made from (`epoch_inputs`, as read when it was first asked for)."""

    return _current(mode)[1]
