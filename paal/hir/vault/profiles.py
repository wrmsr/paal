"""
Symbolic persistence of HIR `ProfileStore` data across processes.

A `ProfileStore` holds raw 64-bit words recorded by tier-1 probes (`callees`, `receivers`, `operand_types`,
`executions`) containing Process-1 `PyTypeObject*`, `PyCodeObject*`, `PyFunctionObject*`, and `PyMethodDef*`
addresses (plus tag bits like `SEVERAL`, `NUMBER`, `_ITSELF`, `_BOUND`, `_BUILTIN`, `_INSTANCE`).

This module symbolizes every live address into an `ObjRef` (skipping ephemeral/unsymbolizable words cleanly as
`0` or `SEVERAL` without failing the whole profile!), serializes into a CRC32-checked compact binary blob, and
hydrates a fresh `ProfileStore` in Process 2 (calling `_rt.note_type` / `_rt.code_state_addr` so `RecordedProfile`
resolves every hydrated address identically!).

Why keep symbolic profiles alongside compiled native artifacts?
1. **Graceful degradation on layout/validation miss:** if a class layout shifted so the cached machine code cannot
   be attached directly, hydrating the profile lets HIR jump straight to tier-2 optimizing compile without paying
   tier-1 warm-up + profiling overhead!
2. **Offline/Pregen compilation:** real workload profiles collected once can be persisted and replayed to compile
   `paal` or user modules offline.
"""
import ctypes as ct
import marshal
import struct
import types
import typing as ta
import zlib

from ... import _rt
from ...cpy.layout import object_layout
from ..profiling.store import ProfileStore
from ..profiling.tags import ARRAY_FLT_SENTINELS
from ..profiling.tags import ARRAY_INT_SENTINELS
from ..profiling.tags import BIG_INT
from ..profiling.tags import CALLEE_BOUND as _BOUND
from ..profiling.tags import CALLEE_BUILTIN as _BUILTIN
from ..profiling.tags import CALLEE_INSTANCE as _INSTANCE
from ..profiling.tags import CALLEE_KIND as _KIND
from ..profiling.tags import IMPURE_TUPLE
from ..profiling.tags import NUMBER
from ..profiling.tags import PROBE_BRANCHES
from ..profiling.tags import PROBE_CALLEES
from ..profiling.tags import PROBE_EXECUTIONS
from ..profiling.tags import PROBE_OPERAND_TYPES
from ..profiling.tags import PROBE_RECEIVERS
from ..profiling.tags import RECEIVER_ITSELF as _ITSELF
from ..profiling.tags import SEVERAL
from .artifact import ArtifactFormatError
from .artifact import _from_tree
from .artifact import _to_tree
from .epoch import current_epoch
from .keys import code_digest
from .refs import ObjRef
from .refs import RefSymbolizer
from .refs import ResolveContext
from .refs import ResolveError
from .refs import SymbolizeError
from .refs import resolve_ref


##


_PROF_MAGIC = b'PAALPR01'
_FLAG_ZLIB = 1 << 0
_OBJ = object_layout()


def _read_word(addr: int) -> int:
    return ct.c_void_p.from_address(addr).value or 0


# Cache `PyMethodDef* -> builtin object` for standard builtins so `Callees` `'builtin'` entries round-trip cleanly!
def _build_builtin_ml_maps() -> tuple[dict[int, object], dict[int, int]]:
    import builtins  # noqa: PLC0415

    ml_to_obj: dict[int, object] = {}
    obj_to_ml: dict[int, int] = {}
    for val in dict.copy(builtins.__dict__).values():
        if type(val) is types.BuiltinFunctionType:
            ml = _read_word(id(val) + _OBJ.cfunction_ml_offset)
            if ml:
                ml_to_obj.setdefault(ml, val)
                obj_to_ml[id(val)] = ml

    return ml_to_obj, obj_to_ml


_BUILTIN_ML_TO_OBJ, _BUILTIN_OBJ_TO_ML = _build_builtin_ml_maps()


def _encode_word(
        probe: str,
        word_idx: int,
        word: int,
        *,
        sym: RefSymbolizer,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None,
) -> tuple[str, ta.Any]:
    """Encode one raw 64-bit `ProfileStore` word into a portable `(tag, payload)` tuple."""

    if probe == PROBE_EXECUTIONS:
        return ('raw', word)

    if word == 0:
        return ('raw', 0)
    if word == SEVERAL:
        return ('raw', SEVERAL)
    if probe == PROBE_OPERAND_TYPES and word in (
            NUMBER,
            BIG_INT,
            *ARRAY_INT_SENTINELS,
            *ARRAY_FLT_SENTINELS,
            IMPURE_TUPLE,
    ):
        return ('raw', word)

    def try_sym(obj: object | None) -> ObjRef | None:
        if obj is None:
            return None

        try:
            return sym.symbolize(obj)
        except SymbolizeError:
            return None

    if probe == PROBE_OPERAND_TYPES:
        tp = _rt.noted_type(word)
        ref = try_sym(tp)
        return ('type', ref) if ref is not None else ('raw', 0)

    if probe == PROBE_RECEIVERS:
        if word & _ITSELF:
            tp = _rt.noted_type(word & ~_ITSELF)
            ref = try_sym(tp)
            return ('type_itself', ref) if ref is not None else ('raw', 0)

        tp = _rt.noted_type(word)
        ref = try_sym(tp)
        return ('type', ref) if ref is not None else ('raw', 0)

    if probe == PROBE_CALLEES:
        if word_idx >= 3:
            if word & _BOUND:
                obj = _rt.noted_type(word & ~_BOUND)
                ref = try_sym(obj)
                return ('obj_bound', ref) if ref is not None else ('raw', 0)

            obj = _rt.noted_type(word)
            ref = try_sym(obj)
            return ('obj', ref) if ref is not None else ('raw', 0)

        if word_idx == 2:
            # arg0_cls
            if word == IMPURE_TUPLE:
                return ('raw', IMPURE_TUPLE)
            tp = _rt.noted_type(word)
            ref = try_sym(tp)
            return ('type', ref) if ref is not None else ('raw', 0)

        if word_idx == 1:
            # Function pointer or instance callable pointer
            obj = _rt.noted_type(word)
            ref = try_sym(obj)
            return ('obj', ref) if ref is not None else ('raw', 0)

        # word_idx == 0
        what, addr = word & _KIND, word & ~_KIND
        if what == _BOUND:
            cobj = resolve_code(addr) if resolve_code is not None else None
            ref = try_sym(cobj)
            return ('code_bound', ref) if ref is not None else ('raw', 0)

        if what == _BUILTIN:
            bobj = _BUILTIN_ML_TO_OBJ.get(addr)
            ref = try_sym(bobj)
            return ('builtin_ml', ref) if ref is not None else ('raw', 0)

        if what == _INSTANCE:
            tp = _rt.noted_type(addr)
            ref = try_sym(tp)
            return ('type_instance', ref) if ref is not None else ('raw', 0)

        # Plain function code or class
        cobj = resolve_code(addr) if resolve_code is not None else None
        if cobj is not None:
            ref = try_sym(cobj)
            return ('code', ref) if ref is not None else ('raw', 0)

        tp = _rt.noted_type(addr)
        ref = try_sym(tp)
        return ('type', ref) if ref is not None else ('raw', 0)

    return ('raw', 0)


def _decode_word(
        tag: str,
        payload: ta.Any,
        ctx: ResolveContext,
        keep: list[object],
) -> int:
    if tag == 'raw':
        return int(payload)

    try:
        obj = resolve_ref(payload, ctx)
    except ResolveError:
        return 0

    keep.append(obj)
    if tag == 'type':
        if issubclass(type(obj), type):
            _rt.note_type(ta.cast(type, obj))
            return id(obj)

        return 0

    if tag == 'type_itself':
        if issubclass(type(obj), type):
            _rt.note_type(ta.cast(type, obj))
            return id(obj) | _ITSELF

        return 0

    if tag == 'type_instance':
        if issubclass(type(obj), type):
            _rt.note_type(ta.cast(type, obj))
            return id(obj) | _INSTANCE

        return 0

    if tag == 'obj':
        if issubclass(type(obj), type):
            _rt.note_type(ta.cast(type, obj))
        return id(obj)

    if tag == 'obj_bound':
        if issubclass(type(obj), type):
            _rt.note_type(ta.cast(type, obj))
        return id(obj) | _BOUND

    if tag == 'code':
        if type(obj) is types.CodeType:
            _rt.code_state_addr(obj)
            return id(obj)

        return 0

    if tag == 'code_bound':
        if type(obj) is types.CodeType:
            _rt.code_state_addr(obj)
            return id(obj) | _BOUND

        return 0

    if tag == 'builtin_ml':
        if type(obj) is types.BuiltinFunctionType:
            ml = _read_word(id(obj) + _OBJ.cfunction_ml_offset)
            return (ml | _BUILTIN) if ml else 0

        return 0

    return 0


def serialize_profile(
        store: ProfileStore,
        code: types.CodeType,
        *,
        own_globals: dict[str, ta.Any] | None = None,
        own_builtins: dict[str, ta.Any] | None = None,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
        compress: bool = True,
) -> bytes | None:
    """Serialize `store` for `code` into a symbolic CRC32-checked binary blob, or `None` if empty."""

    sym = RefSymbolizer(code, own_globals=own_globals, own_builtins=own_builtins)
    entries: list[tuple[str, int, tuple[tuple[str, ta.Any], ...]]] = []

    for probe in (PROBE_OPERAND_TYPES, PROBE_RECEIVERS, PROBE_CALLEES, PROBE_EXECUTIONS, PROBE_BRANCHES):
        for off in sorted(store.offsets(probe)):
            raw_words = store.read(probe, off)
            if not raw_words or all(w == 0 for w in raw_words):
                continue
            enc_words = tuple(
                _encode_word(probe, wi, w, sym=sym, resolve_code=resolve_code)
                for wi, w in enumerate(raw_words)
            )
            if all(t == 'raw' and p == 0 for t, p in enc_words):
                continue
            entries.append((probe, off, enc_words))

    if not entries:
        return None

    payload = marshal.dumps(_to_tree((current_epoch(), code_digest(code), tuple(entries))), 4)
    flags = 0
    if compress and len(payload) > 128:
        z = zlib.compress(payload, level=1)
        if len(z) < len(payload):
            payload = z
            flags |= _FLAG_ZLIB

    crc = zlib.crc32(payload) & 0xFFFF_FFFF
    return _PROF_MAGIC + struct.pack('<BBI', 1, flags, crc) + payload


def deserialize_profile(
        data: bytes,
        code: types.CodeType,
        *,
        own_globals: dict[str, ta.Any] | None = None,
        own_builtins: dict[str, ta.Any] | None = None,
        verify_epoch: bool = True,
) -> ProfileStore | None:
    """Hydrate a `ProfileStore` from serialized profile bytes for `code`, or return `None` on mismatch/corruption."""

    if len(data) < 14 or data[:8] != _PROF_MAGIC:
        return None
    ver, flags, crc = struct.unpack_from('<BBI', data, 8)
    if ver != 1:
        return None
    payload = data[14:]
    if (zlib.crc32(payload) & 0xFFFF_FFFF) != crc:
        return None

    if flags & _FLAG_ZLIB:
        try:
            payload = zlib.decompress(payload)
        except zlib.error:
            return None

    try:
        # Local CRC32-verified primitive-tree blob; `_from_tree` strictly enforces closed primitive & dataclass types.
        epoch, digest, entries = _from_tree(marshal.loads(payload))  # noqa: S302
    except (ArtifactFormatError, ValueError, TypeError, EOFError):
        return None

    if verify_epoch and epoch != current_epoch():
        return None
    if digest != code_digest(code):
        return None

    ctx = ResolveContext(code, own_globals=own_globals, own_builtins=own_builtins)
    store = ProfileStore()
    keep: list[object] = []
    populated = 0

    for probe, off, enc_words in entries:
        n = len(enc_words)
        if n <= 0:
            continue
        decoded = [_decode_word(tag, p, ctx, keep) for tag, p in enc_words]
        if all(w == 0 for w in decoded):
            continue
        addr = store.words(probe, off, n)
        for i, w in enumerate(decoded):
            _rt.atomic_write_u64(addr + 8 * i, w)
        populated += 1

    if populated == 0:
        return None
    # Pin resolved types/codes/funcs on the store so noted addresses stay live (skipping `code` itself to avoid cycles).
    for obj in keep:
        if obj is not code and not (type(obj) is types.FunctionType and obj.__code__ is code):
            store.pin(obj)
    return store
