"""
Global cache-busting epoch fingerprint for the HIR persistent code cache.

Any change to the CPython build, `_rt.so` native extension, struct layout offsets/flags, target architecture,
or `paal` / `paal/hir/vault` compiler sources produces a distinct epoch digest so stale machine code is never
loaded across compiler or runtime updates.
"""
import hashlib
import os
import platform
import struct
import sys
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...utils import dataclasses as dc
from ..lowering.entries import layout as entry_layout


##


CACHE_FORMAT_VERSION = 9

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

_CACHED: tuple[str, ta.Mapping[str, str]] | None = None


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


def _digest_struct_fields(obj: ta.Any) -> str:
    if dc.is_dataclass(obj):
        names = tuple(f.name for f in dc.fields(obj))
    else:
        names = getattr(obj, '_fields', ())

    return _digest_mapping_structural({f: getattr(obj, f) for f in names})


def _digest_file(path: str) -> str:
    with open(path, 'rb') as f:
        return _digest(f.read())


def _iter_py_files(root: str, prefix: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if not os.path.isdir(root):
        return out

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ('__pycache__', 'tests', 'bench', '.pytest_cache'))
        for fn in sorted(filenames):
            if fn.endswith('.py'):
                full = os.path.join(dirpath, fn)
                rel = prefix + '/' + os.path.relpath(full, root).replace(os.sep, '/')
                out.append((rel, full))

    return out


def epoch_inputs(*, extra_salt: str = '') -> dict[str, str]:
    """
    Everything the epoch is a hash of, by name, each with a digest of its own: the interpreter, `_rt`'s binary, the
    layouts, and every source file (the names with a `/` in them). Two processes that disagree on the epoch disagree
    on one of these, and comparing what each was made from says which.
    """

    out: dict[str, str] = {}
    gil_fn = getattr(sys, '_is_gil_enabled', None)
    gil_on = bool(gil_fn()) if gil_fn is not None else True
    out['python'] = _digest(
        f'{sys.version}\0{sys.abiflags}\0{sys.byteorder}\0gil={int(gil_on)}\0machine={platform.machine()}\0'.encode(),
    )
    if extra_salt:
        out['salt'] = _digest(extra_salt.encode('utf-8'))

    # Build-constant boolean delta (True - False) is baked into _bool_ref arithmetic.
    out['bool_delta'] = _digest(struct.pack('<q', id(True) - id(False)))

    # Hash `_rt` binary directly so any C++ extension rebuild invalidates the epoch.
    rt_file = getattr(_rt, '__file__', None)
    if isinstance(rt_file, str) and os.path.isfile(rt_file):
        out['_rt'] = _digest_file(rt_file)
    else:
        out['_rt'] = _digest_mapping_structural(_rt.get_build_info())

    # Structural offsets/flags/masks (excluding ASLR addresses).
    out['object_layout'] = _digest_struct_fields(object_layout())
    out['entry_layout'] = _digest_struct_fields(entry_layout())
    out['type_layout'] = _digest_mapping_structural(_rt.get_type_layout())
    out['long_layout'] = _digest_mapping_structural(_rt.get_long_layout())
    out['float_layout'] = _digest_mapping_structural(_rt.get_float_layout())
    out['ll_layout'] = _digest_mapping_structural(_rt.get_ll_layout())

    # Hash all relevant compiler source files (including vault and llpy).
    pkg_name = __name__.partition('.')[0]
    pkg_root = os.path.dirname(os.path.abspath(_rt.__file__ or ''))
    files: list[tuple[str, str]] = []
    if os.path.isdir(pkg_root):
        for fn in sorted(os.listdir(pkg_root)):
            if fn.endswith('.py'):
                files.append((f'{pkg_name}/{fn}', os.path.join(pkg_root, fn)))

        for sub in _PAAL_SUBDIRS:
            files.extend(_iter_py_files(os.path.join(pkg_root, sub), f'{pkg_name}/{sub}'))

    for rel, full in files:
        out[rel] = _digest_file(full)

    return out


def _epoch_of(inputs: ta.Mapping[str, str]) -> str:
    h = hashlib.sha256()
    h.update(f'hir-codecache-v{CACHE_FORMAT_VERSION}\0'.encode())
    for name in sorted(inputs):
        h.update(f'{name}\0{inputs[name]}\0'.encode())
    return h.hexdigest()[:16]


def compute_epoch(*, extra_salt: str = '') -> str:
    """Compute the 16-hex-character epoch fingerprint for this exact runtime and compiler tree."""

    return _epoch_of(epoch_inputs(extra_salt=extra_salt))


def _current() -> tuple[str, ta.Mapping[str, str]]:
    global _CACHED  # noqa: PLW0603
    if _CACHED is None:
        inputs = epoch_inputs()
        _CACHED = (_epoch_of(inputs), inputs)
    return _CACHED


def current_epoch() -> str:
    """Process-cached epoch fingerprint."""

    return _current()[0]


def current_epoch_inputs() -> ta.Mapping[str, str]:
    """What the process-cached epoch was made from (`epoch_inputs`, as read when it was first asked for)."""

    return _current()[1]
