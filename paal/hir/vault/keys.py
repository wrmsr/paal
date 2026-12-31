"""
Content-addressed keys for Python code objects and compile variants.

A `CodeKey` hashes every semantic component of a `types.CodeType` that affects bytecode execution or HIR compilation:
bytecode (`co_code`), exception table, argument counts, flags, names, varnames, freevars, cellvars, qualname, and a
type-preserving canonical encoding of `co_consts` (distinguishing `1` vs `True` vs `1.0`, `-0.0` vs `+0.0`, and
recursively hashing nested `CodeType` objects).
"""
import hashlib
import struct
import threading
import types
import typing as ta
import weakref

from ...bytecode.codeattrs import code_bytes
from ...bytecode.codeattrs import code_cellvars
from ...bytecode.codeattrs import code_freevars
from ...bytecode.codeattrs import code_varnames
from ...utils import dataclasses as dc
from ...workers.threads import defer_clean_warm
from ...workers.threads import is_scratch_thread


##


_DIGEST_CACHE: weakref.WeakKeyDictionary[types.CodeType, bytes] = weakref.WeakKeyDictionary()
_DIGEST_LOCK = threading.Lock()
_HDR_PACK = struct.Struct('<IIIIII').pack
_U32_PACK = struct.Struct('<I').pack
_F64_PACK = struct.Struct('<d').pack
_C128_PACK = struct.Struct('<dd').pack


def _append_str(parts: list[bytes], s: str) -> None:
    b = s.encode('utf-8', 'surrogatepass')
    parts.append(_U32_PACK(len(b)))
    parts.append(b)


def _append_bytes(parts: list[bytes], b: bytes) -> None:
    parts.append(_U32_PACK(len(b)))
    parts.append(b)


def _append_strs(parts: list[bytes], items: tuple[str, ...]) -> None:
    parts.append(_U32_PACK(len(items)))
    if items:
        # Length-prefix each string via one UTF-8 encode of `\x00`-escaped or direct list comprehension.
        for s in items:
            b = s.encode('utf-8', 'surrogatepass')
            parts.append(_U32_PACK(len(b)))
            parts.append(b)


def _append_const(parts: list[bytes], obj: object) -> None:
    tp = type(obj)
    if obj is None:
        parts.append(b'N')

    elif tp is str:
        b = ta.cast(str, obj).encode('utf-8', 'surrogatepass')
        parts.append(b'S')
        parts.append(_U32_PACK(len(b)))
        parts.append(b)

    elif tp is int:
        iv = ta.cast(int, obj)
        parts.append(b'I')
        nbytes = (iv.bit_length() + 8) // 8
        raw = iv.to_bytes(nbytes, 'little', signed=True)
        parts.append(_U32_PACK(len(raw)))
        parts.append(raw)

    elif tp is bool:
        parts.append(b'T' if obj else b'F')

    elif tp is float:
        parts.append(b'D')
        parts.append(_F64_PACK(ta.cast(float, obj)))

    elif tp is bytes:
        b = ta.cast(bytes, obj)
        parts.append(b'B')
        parts.append(_U32_PACK(len(b)))
        parts.append(b)

    elif tp is tuple:
        tv = ta.cast('tuple[object, ...]', obj)
        parts.append(b'(')
        parts.append(_U32_PACK(len(tv)))
        for item in tv:
            _append_const(parts, item)

    elif tp is types.CodeType:
        parts.append(b'K')
        parts.append(code_digest(ta.cast(types.CodeType, obj)))

    elif tp is frozenset:
        fs = ta.cast('frozenset[object]', obj)
        parts.append(b'{')
        elem_digests: list[bytes] = []
        for item in fs:
            ep: list[bytes] = []
            _append_const(ep, item)
            elem_digests.append(hashlib.sha256(b''.join(ep)).digest())

        elem_digests.sort()
        parts.append(_U32_PACK(len(elem_digests)))
        parts.extend(elem_digests)

    elif tp is complex:
        cv = ta.cast(complex, obj)
        parts.append(b'C')
        parts.append(_C128_PACK(cv.real, cv.imag))

    elif obj is Ellipsis:
        parts.append(b'E')

    else:
        parts.append(b'?')
        _append_str(parts, f'{tp.__module__}.{tp.__qualname__}')


def _store_digest(code: types.CodeType, digest: bytes) -> None:
    with _DIGEST_LOCK:
        _DIGEST_CACHE[code] = digest


def code_digest(code: types.CodeType) -> bytes:
    """32-byte SHA-256 content digest of `code` (independent of process addresses and PYTHONHASHSEED)."""

    cached = _DIGEST_CACHE.get(code)
    if cached is not None:
        return cached
    parts: list[bytes] = [b'paal-code-v1\0']
    _append_bytes(parts, code_bytes(code))
    _append_bytes(parts, code.co_exceptiontable)
    parts.append(_HDR_PACK(
        code.co_argcount,
        code.co_posonlyargcount,
        code.co_kwonlyargcount,
        code.co_nlocals,
        code.co_stacksize,
        code.co_flags,
    ))
    _append_str(parts, code.co_qualname)
    _append_strs(parts, code.co_names)
    _append_strs(parts, code_varnames(code))
    _append_strs(parts, code_freevars(code))
    _append_strs(parts, code_cellvars(code))
    consts = code.co_consts
    parts.append(_U32_PACK(len(consts)))
    for c in consts:
        _append_const(parts, c)
    digest = hashlib.sha256(b''.join(parts)).digest()
    if is_scratch_thread():
        defer_clean_warm(_store_digest, code, digest)
    else:
        _store_digest(code, digest)
    return digest


def code_key_hex(code: types.CodeType) -> str:
    """64-character hex content key for `code`."""

    return code_digest(code).hex()


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class VariantSpec:
    """Compile-mode dimensions that alter generated machine code independently of Python assumptions."""

    arch: str
    kind: str
    entry_mode: str
    direct_entries: bool
    observed: bool
    watched_dicts: bool
    memory_model: str = 'strict'
    cpu_caps: int = 0

    def tag(self) -> str:
        return (
            f'{self.arch}:{self.kind}:{self.entry_mode}:'
            f'de={int(self.direct_entries)}:obs={int(self.observed)}:wd={int(self.watched_dicts)}:'
            f'mm={self.memory_model}:caps={self.cpu_caps:x}'
        )
