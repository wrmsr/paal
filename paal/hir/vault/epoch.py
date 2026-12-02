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

from paal import _rt
from paal.cpy.layout import object_layout
from paal.hir.lowering.entries import layout as entry_layout

from ...utils import dataclasses as dc


##


CACHE_FORMAT_VERSION = 2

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
)

_CACHED_EPOCH: str | None = None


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


def _hash_mapping_structural(h: ta.Any, tag: str, mapping: ta.Mapping[str, ta.Any]) -> None:
    h.update(tag.encode('utf-8'))
    h.update(b'\0')
    for k in sorted(mapping):
        if _is_address_field(k):
            continue
        v = mapping[k]
        if isinstance(v, (int, bool)):
            h.update(f'{k}={int(v)};'.encode())

        elif isinstance(v, str):
            h.update(f'{k}={v};'.encode())


def _hash_struct_fields(h: ta.Any, tag: str, obj: ta.Any) -> None:
    if dc.is_dataclass(obj):
        names = tuple(f.name for f in dc.fields(obj))
    else:
        names = getattr(obj, '_fields', ())

    if not names:
        return
    _hash_mapping_structural(h, tag, {f: getattr(obj, f) for f in names})


def _hash_file(h: ta.Any, rel_name: str, path: str) -> None:
    h.update(rel_name.encode('utf-8'))
    h.update(b'\0')
    with open(path, 'rb') as f:
        data = f.read()
    h.update(struct.pack('<Q', len(data)))
    h.update(data)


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


def compute_epoch(*, extra_salt: str = '') -> str:
    """Compute the 16-hex-character epoch fingerprint for this exact runtime and compiler tree."""

    h = hashlib.sha256()
    h.update(f'paal-hir-codecache-v{CACHE_FORMAT_VERSION}\0'.encode())
    h.update(f'{sys.version}\0{sys.abiflags}\0{sys.byteorder}\0'.encode())
    gil_fn = getattr(sys, '_is_gil_enabled', None)
    gil_on = bool(gil_fn()) if gil_fn is not None else True
    h.update(f'gil={int(gil_on)}\0machine={platform.machine()}\0'.encode())
    if extra_salt:
        h.update(f'salt={extra_salt}\0'.encode())

    # Build-constant boolean delta (True - False) is baked into _bool_ref arithmetic.
    h.update(struct.pack('<q', id(True) - id(False)))

    # Hash `_rt` binary directly so any C++ extension rebuild invalidates the epoch.
    rt_file = getattr(_rt, '__file__', None)
    if isinstance(rt_file, str) and os.path.isfile(rt_file):
        _hash_file(h, '_rt', rt_file)
    else:
        build_info = _rt.get_build_info()
        _hash_mapping_structural(h, 'build_info', build_info)

    # Structural offsets/flags/masks (excluding ASLR addresses).
    _hash_struct_fields(h, 'object_layout', object_layout())
    _hash_struct_fields(h, 'entry_layout', entry_layout())
    _hash_mapping_structural(h, 'type_layout', _rt.get_type_layout())
    _hash_mapping_structural(h, 'long_layout', _rt.get_long_layout())
    _hash_mapping_structural(h, 'float_layout', _rt.get_float_layout())
    _hash_mapping_structural(h, 'll_layout', _rt.get_ll_layout())

    # Hash all relevant `paal/` source files (including `paal/hir/vault/` and `paal/llpy/`).
    paal_root = os.path.dirname(os.path.abspath(_rt.__file__ or ''))
    files: list[tuple[str, str]] = []
    if os.path.isdir(paal_root):
        for fn in sorted(os.listdir(paal_root)):
            if fn.endswith('.py'):
                files.append((f'paal/{fn}', os.path.join(paal_root, fn)))

        for sub in _PAAL_SUBDIRS:
            files.extend(_iter_py_files(os.path.join(paal_root, sub), f'paal/{sub}'))

    files.sort()
    for rel, full in files:
        _hash_file(h, rel, full)

    return h.hexdigest()[:16]


def current_epoch() -> str:
    """Process-cached epoch fingerprint."""

    global _CACHED_EPOCH  # noqa: PLW0603
    if _CACHED_EPOCH is None:
        _CACHED_EPOCH = compute_epoch()
    return _CACHED_EPOCH
