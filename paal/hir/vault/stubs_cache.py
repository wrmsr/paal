"""
Disk caching for `paal`'s 6 process-wide direct-entry & generator-resume stubs (`paal.hir.lowering.entries`) and
pure-Python `paal/llpy` native stubs (`STUBS`), stored as `ENTRY_STUBS` / `LL_STUB` entries inside LSM `.pvpack`
files (in `paal/__pycache__/__paal__/<ver>/` or an explicit `PackStore`).
"""
import contextlib
import ctypes as ct
import json
import struct
import threading
import types
import typing as ta
import zlib

from ... import _rt
from ...llpy.stubmem import SHARED_STUB_MEMS
from ...symbols import SymbolTable
from ...symbols import cpython_symbol_addr
from ...targets import Target
from ...targets import caps_compatible
from ...targets import format_cpu_caps
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ..lowering.entrymeta import _STUBS
from ..lowering.entrymeta import _STUBS_LOCK
from ..lowering.entrymeta import Stubs
from ..lowering.entrymeta import layout as entry_layout
from .artifact import Arm64RelocSpec
from .artifact import CStrSlot
from .artifact import FloatBitsSlot
from .artifact import HelperSlot
from .artifact import PatchSlot
from .artifact import RuntimeAddrSlot
from .epoch import current_epoch
from .loader import LoadError
from .loader import _resolve_runtime_addr
from .loader import patch_arm64_raw
from .store import PackStore


if ta.TYPE_CHECKING:
    from .routing import VaultRouter


##


def _resolve_stub_store(store: PackStore | VaultRouter | None) -> PackStore | VaultRouter | None:
    if store is None:
        return None
    if hasattr(store, 'load_entry_stubs') and hasattr(store, 'load_ll_stub'):
        return store
    return None


_PACK_U64 = struct.Struct('<Q').pack_into


def _pack_u64s(words: ta.Sequence[int]) -> bytes:
    buf = bytearray(8 * len(words))
    for i, w in enumerate(words):
        _PACK_U64(buf, i * 8, w)
    return bytes(buf)


_MAGIC = b'PAALST01'


@dc.dataclass(frozen=True, slots=True)
class CachedStubPart:
    name: str
    text: bytes = dc.field() | dc.field_options(repr_fn='short')
    pt_offset: int
    patch_slots: tuple[PatchSlot, ...] = dc.field() | dc.field_options(repr_fn='short')
    arm64_relocs: tuple[Arm64RelocSpec, ...] = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(frozen=True, slots=True)
class CachedStubBundle:
    epoch: str
    arch: str
    code_extra_index: int
    parts: tuple[CachedStubPart, ...] = dc.field() | dc.field_options(repr_fn='short')
    cpu_caps: int = 0


def _encode_slot(s: PatchSlot) -> list[ta.Any]:
    if isinstance(s, HelperSlot):
        return ['H', s.name, s.addend]
    if isinstance(s, RuntimeAddrSlot):
        return ['R', s.kind, s.arg, s.tag_or]
    if isinstance(s, FloatBitsSlot):
        return ['F', s.bits]
    if isinstance(s, CStrSlot):
        return ['C', s.text]
    raise TypeError(f'unexpected stub PatchSlot: {s!r}')


def _decode_slot(raw: list[ta.Any]) -> PatchSlot:
    if raw[0] == 'H':
        return HelperSlot(str(raw[1]), int(raw[2]))
    if raw[0] == 'R':
        return RuntimeAddrSlot(str(raw[1]), int(raw[2]), int(raw[3]))
    if raw[0] == 'F':
        return FloatBitsSlot(int(raw[1]))
    if raw[0] == 'C':
        return CStrSlot(str(raw[1]))
    raise LoadError(f'corrupt stub slot: {raw!r}')


def encode_stub_bundle(bundle: CachedStubBundle) -> bytes:
    meta = {
        'epoch': bundle.epoch,
        'arch': bundle.arch,
        'cpu_caps': bundle.cpu_caps,
        'code_extra_index': bundle.code_extra_index,
        'parts': [
            {
                'name': p.name,
                'text_len': len(p.text),
                'pt_offset': p.pt_offset,
                'slots': [_encode_slot(s) for s in p.patch_slots],
                'relocs': [[r.offset, r.kind, r.addend] for r in p.arm64_relocs],
            }
            for p in bundle.parts
        ],
    }
    meta_b = json.dumps(meta, separators=(',', ':')).encode('utf-8')
    body = bytearray()
    body += struct.pack('<I', len(meta_b))
    body += meta_b
    for p in bundle.parts:
        body += p.text
    payload = zlib.compress(bytes(body), level=1)
    crc = zlib.crc32(payload) & 0xFFFF_FFFF
    return _MAGIC + struct.pack('<II', len(payload), crc) + payload


def decode_stub_bundle(raw: bytes) -> CachedStubBundle:
    if len(raw) < 16 or raw[:8] != _MAGIC:
        raise LoadError('bad stub bundle magic')
    plen, crc = struct.unpack('<II', raw[8:16])
    payload = raw[16:]
    if len(payload) != plen or (zlib.crc32(payload) & 0xFFFF_FFFF) != crc:
        raise LoadError('corrupt stub bundle CRC')

    try:
        body = zlib.decompress(payload)
        mlen = struct.unpack('<I', body[:4])[0]
        meta = json.loads(body[4:4 + mlen].decode('utf-8'))
    except Exception as e:  # noqa: BLE001
        raise LoadError(f'corrupt stub bundle payload: {e}') from e

    if not isinstance(meta, dict):
        raise LoadError('corrupt stub bundle metadata: expected JSON object')

    pos = 4 + mlen
    parts: list[CachedStubPart] = []
    try:
        raw_parts = meta['parts']
        if not isinstance(raw_parts, list):
            raise LoadError('corrupt stub bundle metadata: parts must be a list')
        for pd in raw_parts:
            if not isinstance(pd, dict):
                raise LoadError('corrupt stub bundle part: expected JSON object')
            tlen = int(pd['text_len'])
            if tlen < 0 or pos + tlen > len(body):
                raise LoadError('truncated stub text')
            text = body[pos:pos + tlen]
            pos += tlen
            parts.append(CachedStubPart(
                name=str(pd['name']),
                text=text,
                pt_offset=int(pd['pt_offset']),
                patch_slots=tuple(_decode_slot(s) for s in pd['slots']),
                arm64_relocs=tuple(Arm64RelocSpec(int(r[0]), str(r[1]), int(r[2])) for r in pd['relocs']),
            ))

        return CachedStubBundle(
            epoch=str(meta['epoch']),
            arch=str(meta['arch']),
            code_extra_index=int(meta['code_extra_index']),
            parts=tuple(parts),
            cpu_caps=int(meta.get('cpu_caps', 0)),
        )
    except LoadError:
        raise
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise LoadError(f'corrupt stub bundle metadata: {exc}') from exc


def build_relocatable_stubs(
        helpers: SymbolTable,
        target: Target,
        *,
        epoch: str | None = None,
        worker: ta.Any = None,
) -> CachedStubBundle:
    """Build all 6 process-wide entry & generator stubs in relocatable `$__pt` form via `entries.build_stub_mirs`."""

    from ..lowering import entries as _entries  # noqa: PLC0415
    from .mirrewrite import _assemble_relocatable  # noqa: PLC0415
    from .mirrewrite import _rewrite_mir_with_patch_table  # noqa: PLC0415
    from .reloccommon import _build_runtime_addr_map  # noqa: PLC0415

    lay = entry_layout()
    if lay.code_extra_index >= 1 << 63:
        raise LoadError('entries.layout() called before install()')

    captured = _entries.build_stub_mirs(helpers, target)
    eff_caps = target.effective_cpu_caps

    # Build runtime address map AFTER legalize() has populated `SymbolTable` via dlsym.
    addr_map = _build_runtime_addr_map(dict(helpers.items()))
    extra_imms = {lay.code_extra_index, lay.code_extra_entries_offset + lay.code_extra_index * 8}
    parts: list[CachedStubPart] = []
    for name, mir_fn in captured:
        try:
            rw_fn, slots = _rewrite_mir_with_patch_table(mir_fn, addr_map, extra_imms)
            try:
                text, pt_off, relocs = _assemble_relocatable(
                    rw_fn, len(slots), target.arch, cpu_caps=eff_caps, worker=worker,
                )
            finally:
                rw_fn.dispose()
        finally:
            mir_fn.dispose()
        parts.append(CachedStubPart(
            name=name,
            text=text,
            pt_offset=pt_off,
            patch_slots=slots,
            arm64_relocs=relocs,
        ))

    return CachedStubBundle(
        epoch=epoch or current_epoch(),
        arch=target.arch,
        code_extra_index=lay.code_extra_index,
        parts=tuple(parts),
        cpu_caps=eff_caps,
    )


def materialize_stub_bundle(
        bundle: CachedStubBundle,
        helpers: SymbolTable,
        target: Target,
        *,
        expected_epoch: str | None = None,
) -> Stubs:
    """Validate, patch, and install a `CachedStubBundle` into one `_rt.CodeMemory` (`entries.Stubs`)."""

    want_epoch = expected_epoch or current_epoch()
    if bundle.epoch != want_epoch:
        raise LoadError(f'stub epoch mismatch: {bundle.epoch} != {want_epoch}')
    if bundle.arch != target.arch:
        raise LoadError(f'stub arch mismatch: {bundle.arch} != {target.arch}')
    if not caps_compatible(bundle.cpu_caps, target.effective_cpu_caps):
        raise LoadError(
            f'stub cpu_caps unsupported: requires {format_cpu_caps(target.arch, bundle.cpu_caps)}, '
            f'host has {format_cpu_caps(target.arch, target.effective_cpu_caps)}',
        )
    lay = entry_layout()
    if lay.code_extra_index != bundle.code_extra_index:
        raise LoadError(f'stub code_extra_index mismatch: {bundle.code_extra_index} != {lay.code_extra_index}')
    if len(bundle.parts) != 6:
        raise LoadError(f'expected 6 stub parts, got {len(bundle.parts)}')

    starts: list[int] = []
    size = 0
    for p in bundle.parts:
        size = -(-size // 64) * 64
        starts.append(size)
        size += p.pt_offset + 8 * len(p.patch_slots)

    mem = _rt.CodeMemory(size, pool='stubs')
    for start, p in zip(starts, bundle.parts):
        # Resolve patch table words
        pt_words: list[int] = []
        for s in p.patch_slots:
            if isinstance(s, HelperSlot):
                try:
                    base = helpers[s.name]
                except KeyError:
                    raise LoadError(f'missing stub helper {s.name!r}') from None

                pt_words.append((base + s.addend) & 0xFFFF_FFFF_FFFF_FFFF)

            elif isinstance(s, RuntimeAddrSlot):
                pt_words.append(_resolve_runtime_addr(s) & 0xFFFF_FFFF_FFFF_FFFF)

            else:
                raise LoadError(f'unsupported stub slot {s!r}')

        text = p.text
        if target.arch == 'arm64' and p.arm64_relocs:
            text = patch_arm64_raw(
                text,
                base_addr=mem.addr + start,
                pt_offset=p.pt_offset,
                arm64_relocs=p.arm64_relocs,
            )

        mem.write(start, text)
        if pt_words:
            pt_bytes = _pack_u64s(pt_words)
            mem.write(start + p.pt_offset, pt_bytes)

    mem.make_executable()
    return Stubs(mem, *(mem.addr + s for s in starts))


def try_load_cached_entry_stubs(
        store: PackStore | VaultRouter | None,
        *,
        target: Target | None = None,
        read_only: bool = False,
) -> Stubs | None:
    """
    Fast clean-heap lookup/load of cached direct-entry stubs without ever compiling stubs via QBE on cache miss.
    Returns live `Stubs` if already installed or loaded from disk cache, else `None`.
    """

    if _STUBS:
        try:
            return _STUBS[0]
        except IndexError:
            pass

    ps = _resolve_stub_store(store)
    if ps is None:
        return None
    lay = entry_layout()
    if lay.code_extra_index >= (1 << 63):
        return None
    tgt = target or get_native_target()
    eff_caps = tgt.effective_cpu_caps
    with _STUBS_LOCK:
        if _STUBS:
            return _STUBS[0]
        raw = ps.load_entry_stubs(lay.code_extra_index, cpu_caps=eff_caps)
        if raw is None:
            return None
        eff_ro = read_only or ps.stubs_read_only
        helpers: SymbolTable = CachingSymbolTable(
            _rt.get_helper_addrs(), store=ps, target=tgt, read_only=eff_ro,
        )
        try:
            bundle = decode_stub_bundle(raw)
            st_hit = materialize_stub_bundle(bundle, helpers, tgt, expected_epoch=ps.epoch)
        except LoadError:
            return None
        _STUBS.append(st_hit)
        return st_hit


_STUBS_BUILD_LOCK = threading.Lock()


def ensure_cached_entry_stubs(
        store: PackStore | VaultRouter | None,
        *,
        target: Target | None = None,
        read_only: bool = False,
        disable_hook: bool = False,
        run_scratch: ta.Callable[..., ta.Any] | None = None,
        run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
        worker: ta.Any = None,
) -> tuple[Stubs, bool]:
    """
    Populate `paal.hir.lowering.entries._STUBS` from the vault pack store if present (or build relocatable stubs and
    persist them if missing). Returns `(stubs, from_disk_cache)`.
    Pass `disable_hook=True` when calling from an application thread while `paal.install()` is active.
    When `run_scratch` is provided, a cache-miss build runs on the ephemeral scratch thread and returns encoded bytes
    so temporary QBE/ASM allocations never fragment the clean coordinator heap.
    When `run_clean` is provided, `Stubs` materialization and global `_STUBS` / `PackStore` publication run on the
    clean coordinator thread so ephemeral scratch threads never pin mimalloc segments.
    """

    if _STUBS:
        try:
            return _STUBS[0], False
        except IndexError:
            pass

    tgt = target or get_native_target()
    eff_caps = tgt.effective_cpu_caps
    ps = run_clean(lambda: _resolve_stub_store(store)) if run_clean is not None else _resolve_stub_store(store)
    prev_disabled = _rt.is_thread_disabled() if disable_hook else True
    if disable_hook and not prev_disabled:
        _rt.set_thread_disabled(True)

    try:
        lay = entry_layout()
        if lay.code_extra_index >= (1 << 63) or ps is None:
            def _fallback_stubs() -> Stubs:
                from ..lowering import entries as _entries  # noqa: PLC0415

                return _entries.stubs(SymbolTable(_rt.get_helper_addrs()), tgt)

            st_fb = run_clean(_fallback_stubs) if run_clean is not None else _fallback_stubs()
            return st_fb, False
        with _STUBS_BUILD_LOCK:
            if _STUBS:
                return _STUBS[0], False

            eff_ro = read_only or ps.stubs_read_only
            helpers: SymbolTable = CachingSymbolTable(
                _rt.get_helper_addrs(), store=ps, target=tgt, read_only=eff_ro, worker=worker,
            )

            # Never hold `_STUBS_LOCK` across `run_clean(...)`: `try_load_cached_entry_stubs` runs on the clean thread
            # and acquires `_STUBS_LOCK`, so holding `_STUBS_LOCK` before entering `run_clean` causes an AB-BA deadlock
            # with `CleanThreadRunner._call_lock` when `compile_workers >= 2`.
            def _try_load_hit() -> tuple[Stubs | None, bool]:
                with _STUBS_LOCK:
                    if _STUBS:
                        return _STUBS[0], False
                    raw = ps.load_entry_stubs(lay.code_extra_index, cpu_caps=eff_caps)
                    if raw is None:
                        return None, False
                    try:
                        bundle = decode_stub_bundle(raw)
                        st_hit = materialize_stub_bundle(bundle, helpers, tgt, expected_epoch=ps.epoch)
                        _STUBS.append(st_hit)
                        return st_hit, True
                    except LoadError:
                        return None, False

            st_loaded, from_disk = run_clean(_try_load_hit) if run_clean is not None else _try_load_hit()
            if st_loaded is not None:
                return st_loaded, from_disk

            # Cache miss: build relocatable stubs once (on scratch if available), buffer into pack store, and install!
            if run_scratch is not None:
                def _build_encoded() -> bytes:
                    return encode_stub_bundle(
                        build_relocatable_stubs(helpers, tgt, epoch=ps.epoch, worker=worker),
                    )

                encoded_raw: bytes = run_scratch(_build_encoded)
            else:
                encoded_raw = encode_stub_bundle(
                    build_relocatable_stubs(helpers, tgt, epoch=ps.epoch, worker=worker),
                )

            def _install_miss() -> Stubs:
                with _STUBS_LOCK:
                    if _STUBS:
                        return _STUBS[0]
                    bundle = decode_stub_bundle(encoded_raw)
                    st_miss = materialize_stub_bundle(bundle, helpers, tgt, expected_epoch=ps.epoch)
                    _STUBS.append(st_miss)
                    if not eff_ro:
                        clean_raw = bytes(bytearray(encoded_raw)) if run_scratch is not None else encoded_raw
                        ps.save_entry_stubs(lay.code_extra_index, clean_raw, cpu_caps=eff_caps)
                    return st_miss

            st = run_clean(_install_miss) if run_clean is not None else _install_miss()
            return st, False
    finally:
        if disable_hook and not prev_disabled:
            _rt.set_thread_disabled(False)


##
# Per-stub disk caching for pure-Python `paal/llpy` MIR stubs (`STUBS`)


_LL_STUB_MAGIC = b'PAALLL01'
_FLOAT_FVAL_OFF = _rt.get_float_layout()['fval_offset']
_BYTES_SVAL_OFF = _rt.get_ll_layout()['bytes_sval_offset']

_VAULT_PIN_LOCK = threading.Lock()
_VAULT_PINNED_FLOATS: dict[int, float] = {}
_VAULT_PINNED_CSTRS: dict[str, bytes] = {}


def _pin_vault_float(bits: int) -> int:
    key = bits & 0xFFFF_FFFF_FFFF_FFFF
    with _VAULT_PIN_LOCK:
        fobj = _VAULT_PINNED_FLOATS.get(key)
        if fobj is None:
            fobj = struct.unpack('<d', key.to_bytes(8, 'little'))[0]
            _VAULT_PINNED_FLOATS[key] = fobj
        return id(fobj) + _FLOAT_FVAL_OFF


def _pin_vault_cstr(text: str) -> int:
    with _VAULT_PIN_LOCK:
        buf = _VAULT_PINNED_CSTRS.get(text)
        if buf is None:
            buf = text.encode('utf-8') + b'\x00'
            _VAULT_PINNED_CSTRS[text] = buf
        return id(buf) + _BYTES_SVAL_OFF


def _encode_ll_stub(epoch: str, arch: str, part: CachedStubPart, *, cpu_caps: int = 0) -> bytes:
    meta = {
        'epoch': epoch,
        'arch': arch,
        'cpu_caps': cpu_caps,
        'name': part.name,
        'text_len': len(part.text),
        'pt_offset': part.pt_offset,
        'slots': [_encode_slot(s) for s in part.patch_slots],
        'relocs': [[r.offset, r.kind, r.addend] for r in part.arm64_relocs],
    }
    meta_b = json.dumps(meta, separators=(',', ':')).encode('utf-8')
    body = struct.pack('<I', len(meta_b)) + meta_b + part.text
    payload = zlib.compress(body, level=1)
    crc = zlib.crc32(payload) & 0xFFFF_FFFF
    return _LL_STUB_MAGIC + struct.pack('<II', len(payload), crc) + payload


def _decode_ll_stub(raw: bytes) -> tuple[str, str, int, CachedStubPart]:
    if len(raw) < 16 or raw[:8] != _LL_STUB_MAGIC:
        raise LoadError('bad ll stub magic')
    plen, crc = struct.unpack('<II', raw[8:16])
    payload = raw[16:]
    if len(payload) != plen or (zlib.crc32(payload) & 0xFFFF_FFFF) != crc:
        raise LoadError('corrupt ll stub CRC')

    try:
        body = zlib.decompress(payload)
        mlen = struct.unpack('<I', body[:4])[0]
        meta = json.loads(body[4:4 + mlen].decode('utf-8'))
    except Exception as e:  # noqa: BLE001
        raise LoadError(f'corrupt ll stub payload: {e}') from e

    tlen = int(meta['text_len'])
    text = body[4 + mlen:4 + mlen + tlen]
    if len(text) != tlen:
        raise LoadError('truncated ll stub text')
    part = CachedStubPart(
        name=str(meta['name']),
        text=text,
        pt_offset=int(meta['pt_offset']),
        patch_slots=tuple(_decode_slot(s) for s in meta['slots']),
        arm64_relocs=tuple(Arm64RelocSpec(int(r[0]), str(r[1]), int(r[2])) for r in meta['relocs']),
    )
    return str(meta['epoch']), str(meta['arch']), int(meta.get('cpu_caps', 0)), part


def _materialize_ll_part(part: CachedStubPart, helpers: SymbolTable, arch: str) -> _rt.CodeMemory:
    pt_words: list[int] = []
    for s in part.patch_slots:
        if isinstance(s, HelperSlot):
            try:
                base = helpers[s.name]
            except (KeyError, AttributeError) as e:
                raise LoadError(f'missing ll stub helper {s.name!r}') from e

            pt_words.append((base + s.addend) & 0xFFFF_FFFF_FFFF_FFFF)

        elif isinstance(s, RuntimeAddrSlot):
            pt_words.append(_resolve_runtime_addr(s) & 0xFFFF_FFFF_FFFF_FFFF)

        elif isinstance(s, FloatBitsSlot):
            pt_words.append(_pin_vault_float(s.bits) & 0xFFFF_FFFF_FFFF_FFFF)

        elif isinstance(s, CStrSlot):
            pt_words.append(_pin_vault_cstr(s.text) & 0xFFFF_FFFF_FFFF_FFFF)

        else:
            raise LoadError(f'unsupported ll stub slot {s!r}')

    total = part.pt_offset + 8 * len(pt_words)
    mem = _rt.CodeMemory(total, pool='stubs')
    text = part.text
    if arch == 'arm64' and part.arm64_relocs:
        text = patch_arm64_raw(text, base_addr=mem.addr, pt_offset=part.pt_offset, arm64_relocs=part.arm64_relocs)
    mem.write(0, text)
    if pt_words:
        mem.write(part.pt_offset, _pack_u64s(pt_words))
    mem.make_executable()
    return mem


def _build_ll_stub_part(
        name: str,
        fn: types.FunctionType,
        spec: dict[str, int | bool | float] | None,
        helpers: SymbolTable,
        arch: str,
        *,
        cpu_caps: int = 0,
        stub_resolver: ta.Callable[[types.FunctionType], int],
        worker: ta.Any = None,
) -> CachedStubPart:
    from ...llpy.compiler import compile_ast  # noqa: PLC0415
    from .mirrewrite import _assemble_relocatable  # noqa: PLC0415
    from .mirrewrite import _rewrite_mir_with_patch_table  # noqa: PLC0415
    from .reloccommon import _KNOWN_SAFE_IMMS  # noqa: PLC0415
    from .reloccommon import _build_runtime_addr_map  # noqa: PLC0415

    mir_fn = compile_ast(fn, helpers, name=name, spec=spec, arch=arch, stub_resolver=stub_resolver)
    try:
        from ...llpy import astcache as ll_ac  # noqa: PLC0415

        addr_map = _build_runtime_addr_map(dict(helpers.items()))
        for cname, caddr in list(ll_ac._RESOLVED_C_SYMS.items()):  # noqa: SLF001
            addr_map.setdefault(caddr, HelperSlot(cname))
        for bits, fobj in list(ll_ac._PINNED_FLOATS.items()):  # noqa: SLF001
            addr_map.setdefault(id(fobj) + _FLOAT_FVAL_OFF, FloatBitsSlot(bits))
        bytes_sval_off = _rt.get_ll_layout()['bytes_sval_offset']
        for cstr_text, cbuf in list(ll_ac._PINNED_CSTRS.items()):  # noqa: SLF001
            cstr_addr = id(cbuf) + bytes_sval_off if isinstance(cbuf, bytes) else ct.addressof(cbuf)
            addr_map.setdefault(cstr_addr, CStrSlot(cstr_text))

        # Relocate EVERY large non-bitmask int or `*_HASH` global in `fn.__globals__` without consulting
        # `/proc/self/maps` (which does not exist on Darwin/BSD): any process-specific pointer (`*_ADDR`, heap tables,
        # interned strings, exception classes) is always routed through `$__pt` and NEVER whitelisted as a literal.
        mod_name = fn.__module__
        for gname, gval in dict.copy(fn.__globals__).items():
            if type(gval) is int:
                if gname.endswith('_HASH') or (abs(gval) > 0x10000 and gval not in _KNOWN_SAFE_IMMS):
                    addr_map.setdefault(gval, RuntimeAddrSlot(f'mod_const:{mod_name}:{gname}', tag_or=0))
                    if gval < 0:
                        addr_map.setdefault(
                            gval & 0xFFFF_FFFF_FFFF_FFFF,
                            RuntimeAddrSlot(f'mod_const:{mod_name}:{gname}', tag_or=0),
                        )

                    elif not gname.endswith('_HASH'):
                        addr_map.setdefault(gval | 1, RuntimeAddrSlot(f'mod_const:{mod_name}:{gname}', tag_or=1))

        # Surgically register known constant-folded struct field addresses on `long_tp_as_number_addr` and
        # `abc_sga_state_addr` (never spray arbitrary `base + off` guesses that could alias adjacent symbols!).
        ll_lay = _rt.get_ll_layout()
        for base_key, pref in (('long_tp_as_number_addr', 'nb_'), ('abc_sga_state_addr', 'abc_sga_')):
            base_addr = ll_lay.get(base_key, 0)
            if base_addr:
                for k, off in ll_lay.items():
                    if k.startswith(pref) and k.endswith('_offset') and isinstance(off, int) and off > 0:
                        addr_map.setdefault(base_addr + off, RuntimeAddrSlot(f'll_layout:{base_key}', arg=off))

        rw_fn, slots = _rewrite_mir_with_patch_table(mir_fn, addr_map, frozenset())
        try:
            text, pt_off, relocs = _assemble_relocatable(
                rw_fn, len(slots), arch, cpu_caps=cpu_caps, worker=worker,
            )
        finally:
            rw_fn.dispose()
    finally:
        mir_fn.dispose()
    return CachedStubPart(name=name, text=text, pt_offset=pt_off, patch_slots=slots, arm64_relocs=relocs)


def _try_load_cached_ll_stub_thin(
        ps: PackStore | VaultRouter,
        name: str,
        helpers: SymbolTable,
        *,
        arch: str,
        eff_caps: int,
        key: str,
) -> int | None:
    """Load and materialize an `LL_STUB` directly from Vault pack storage without importing `paal.llpy`."""

    hit_addr, ev = SHARED_STUB_MEMS.claim_or_wait(key, cycle_label='cached paal.llpy stub')
    if hit_addr is not None:
        return hit_addr
    if ev is None:
        return None

    prev_disabled = _rt.is_thread_disabled()
    if not prev_disabled:
        _rt.set_thread_disabled(True)
    try:
        raw = ps.load_ll_stub(name, cpu_caps=eff_caps)
        if raw is not None:
            try:
                ep, got_arch, got_caps, part = _decode_ll_stub(raw)
                if ep == ps.epoch and got_arch == arch and caps_compatible(got_caps, eff_caps):
                    mem = _materialize_ll_part(part, helpers, arch)
                    return SHARED_STUB_MEMS.store(key, mem).addr
            except LoadError:
                pass
        return None
    finally:
        if not prev_disabled:
            _rt.set_thread_disabled(False)
        SHARED_STUB_MEMS.release_claim(key, ev)


def _default_ensure_ll_loaded() -> ta.Any:
    from ...llpy.stubs import ensure_loaded  # noqa: PLC0415

    return ensure_loaded()


ensure_ll_loaded: ta.Callable[[], ta.Any] = _default_ensure_ll_loaded


def ensure_cached_ll_stub(
        store: PackStore | VaultRouter | None,
        name: str,
        helpers: SymbolTable,
        *,
        target: Target | None = None,
        read_only: bool = False,
        worker: ta.Any = None,
) -> int | None:
    """
    Resolve a `paal/llpy` stub through the vault pack store (`EntryKind.LL_STUB`), materializing directly into
    `CodeMemory` with zero QBE invocations and zero `paal.llpy` import on warm cache hit! Returns `None` if `name`
    is not an ll stub.
    """

    tgt = target or get_native_target()
    arch = tgt.arch
    eff_caps = tgt.effective_cpu_caps
    key = f'{name}:{arch}'

    ps = _resolve_stub_store(store)
    eff_ro = read_only or (ps is not None and ps.stubs_read_only)

    # Fast paths 0/1: coordinate directly on `SHARED_STUB_MEMS` (shared with `STUBS`) without importing `paal.llpy`
    # when `ensure_ll_loaded` has not been overridden (e.g. isolated unit-test registries).
    if ensure_ll_loaded is _default_ensure_ll_loaded:
        cached_addr = SHARED_STUB_MEMS.get_addr(key)
        if cached_addr is not None and (eff_ro or ps is None or ps.has_ll_stub(name, cpu_caps=eff_caps)):
            return cached_addr

        if ps is not None and ps.has_ll_stub(name, cpu_caps=eff_caps):
            addr_hit = _try_load_cached_ll_stub_thin(ps, name, helpers, arch=arch, eff_caps=eff_caps, key=key)
            if addr_hit is not None:
                return addr_hit

    # Slow path (stub cache miss, no store, or `llpy.stubs` already loaded): coordinate via `StubRegistry`.
    from .reloccommon import UncacheableError  # noqa: PLC0415

    reg = ensure_ll_loaded()
    if ps is None:
        return reg.resolve_addr(name, helpers, arch=arch) if reg.has(name) else None

    hit_addr = reg.get_compiled_addr(key)
    if hit_addr is not None and (eff_ro or not reg.has(name) or ps.has_ll_stub(name, cpu_caps=eff_caps)):
        return hit_addr

    is_known = reg.has(name)
    if not is_known and not ps.has_ll_stub(name, cpu_caps=eff_caps):
        return None

    # Coordinate directly on `reg._lock` and `reg._in_flight` (the exact same lock/in-flight map used by
    # `StubRegistry.resolve_addr`) so background JIT threads and preload threads can NEVER race to compile the
    # same stub twice or overwrite/munmap a live `CodeMemory`!
    tid = threading.get_ident()
    while True:
        with reg._lock:  # noqa: SLF001
            hit_addr = reg.get_compiled_addr(key)
            if hit_addr is not None and (eff_ro or not reg.has(name) or ps.has_ll_stub(name, cpu_caps=eff_caps)):
                return hit_addr
            inflight = reg._in_flight.get(key)  # noqa: SLF001
            if inflight is None:
                ev = threading.Event()
                claim = (tid, ev)
                reg._in_flight[key] = claim  # noqa: SLF001
                break

            owner_tid, ev = inflight
            if owner_tid == tid:
                if hit_addr is not None:
                    return hit_addr
                raise RuntimeError(f'cyclic cached paal.llpy stub dependency on {name!r}')

        ev.wait()

    prev_disabled = _rt.is_thread_disabled()
    if not prev_disabled:
        _rt.set_thread_disabled(True)
    try:
        # 1. Try loading from pack store (handles both registered stubs and dynamic `_ll_*` sub-stubs!).
        if hit_addr is None:
            raw = ps.load_ll_stub(name, cpu_caps=eff_caps)
            if raw is not None:
                try:
                    ep, got_arch, got_caps, part = _decode_ll_stub(raw)
                    if ep == ps.epoch and got_arch == arch and caps_compatible(got_caps, eff_caps):
                        mem = _materialize_ll_part(part, helpers, arch)
                        return reg.store_compiled_mem(key, mem)
                except LoadError:
                    pass

        if not reg.has(name):
            return hit_addr

        # 2. Cache miss (or already in memory from tier-1, not yet persisted): build relocatable stub & save!
        fn, spec = reg.get_def(name)

        def _resolve_sub(sub_fn: types.FunctionType) -> int:
            with reg._lock:  # noqa: SLF001
                sub_name = reg._fn_names.get(sub_fn)  # noqa: SLF001
                if sub_name is None:
                    sub_name = f'_ll_{sub_fn.__name__}'
                    reg.register(sub_name, sub_fn)

            addr = ensure_cached_ll_stub(ps, sub_name, helpers, target=tgt, read_only=eff_ro, worker=worker)
            if addr is None:
                addr = reg.resolve_addr(sub_name, helpers, arch=arch)
            if addr is None:
                raise LoadError(f'failed to resolve sub-stub {sub_name!r}')
            helpers[sub_name] = addr
            return addr

        try:
            part = _build_ll_stub_part(
                name, fn, spec, helpers, arch, cpu_caps=eff_caps, stub_resolver=_resolve_sub, worker=worker,
            )
            if not eff_ro:
                ps.save_ll_stub(
                    name, _encode_ll_stub(ps.epoch, arch, part, cpu_caps=eff_caps), cpu_caps=eff_caps,
                )

            if hit_addr is not None:
                return hit_addr
            mem = _materialize_ll_part(part, helpers, arch)
            return reg.store_compiled_mem(key, mem)
        except (UncacheableError, LoadError):
            if hit_addr is not None:
                return hit_addr

            # Release our in-flight entry before delegating to `reg.resolve_addr` on the same thread!
            with reg._lock:  # noqa: SLF001
                reg._in_flight.pop(key, None)  # noqa: SLF001
                ev.set()

            return reg.resolve_addr(name, helpers, arch=arch)

    finally:
        if not prev_disabled:
            _rt.set_thread_disabled(False)
        with reg._lock:  # noqa: SLF001
            # A fallback may already have released this claim and let a different resolver take over.
            if reg._in_flight.get(key) is claim:  # noqa: SLF001
                reg._in_flight.pop(key, None)  # noqa: SLF001
                ev.set()


def ensure_cached_preserve_stub(
        store: PackStore | VaultRouter | None,
        name: str,
        helpers: SymbolTable,
        *,
        target: Target | None = None,
        read_only: bool = False,
        worker: ta.Any = None,
) -> int | None:
    """
    Resolve a preserve-most wrapper (`pm_all_*` / `pm_gpr_*`) through the vault pack store (`EntryKind.LL_STUB`) so
    warm Vault restarts (`lazy_compiler=True`) materialize preserve wrappers with zero `paal.asm` or `paal.mir`
    imports; on cache miss, assembles a relocatable wrapper (via `worker` when supplied) and persists it to the
    vault store.
    """

    tgt = target or get_native_target()
    arch = tgt.arch
    eff_caps = tgt.effective_cpu_caps
    key = f'{name}:{arch}'

    ps = _resolve_stub_store(store)
    eff_ro = read_only or (ps is not None and ps.stubs_read_only)

    cached_addr = SHARED_STUB_MEMS.get_addr(key)
    if cached_addr is not None and (eff_ro or ps is None or ps.has_ll_stub(name, cpu_caps=eff_caps)):
        return cached_addr

    if ps is not None and ps.has_ll_stub(name, cpu_caps=eff_caps):
        addr_hit = _try_load_cached_ll_stub_thin(ps, name, helpers, arch=arch, eff_caps=eff_caps, key=key)
        if addr_hit is not None:
            return addr_hit

    from ...llpy.preserve import PRESERVE_WRAPPERS  # noqa: PLC0415

    spec = PRESERVE_WRAPPERS.get(name)
    if spec is None:
        return None

    wres: tuple[bytes, int] | None = None
    if worker is not None:
        cm = worker.lease() if hasattr(worker, 'lease') else contextlib.nullcontext(worker)
        with cm as cli:
            if hasattr(cli, 'run_preserve'):
                wres = cli.run_preserve(arch, spec.cc, spec.n_gargs, spec.n_fargs, spec.has_fp_ret)

    if wres is not None:
        text, pt_off = wres
        part = CachedStubPart(
            name=name,
            text=text,
            pt_offset=pt_off,
            patch_slots=(HelperSlot(spec.target),),
            arm64_relocs=(),
        )
        mem = _materialize_ll_part(part, helpers, arch)
        if ps is not None and not eff_ro:
            ps.save_ll_stub(name, _encode_ll_stub(ps.epoch, arch, part, cpu_caps=eff_caps), cpu_caps=eff_caps)
        return SHARED_STUB_MEMS.store(key, mem).addr

    from ...llpy.preserve import assemble_preserve_wrapper_relocatable  # noqa: PLC0415
    from ...llpy.preserve import resolve_preserve_wrapper  # noqa: PLC0415

    if ps is None or eff_ro:
        return resolve_preserve_wrapper(name, helpers, arch=arch)

    text, pt_off = assemble_preserve_wrapper_relocatable(
        arch=arch,
        cc=spec.cc,
        n_gargs=spec.n_gargs,
        n_fargs=spec.n_fargs,
        has_fp_ret=spec.has_fp_ret,
    )
    part = CachedStubPart(
        name=name,
        text=text,
        pt_offset=pt_off,
        patch_slots=(HelperSlot(spec.target),),
        arm64_relocs=(),
    )
    mem = _materialize_ll_part(part, helpers, arch)
    ps.save_ll_stub(name, _encode_ll_stub(ps.epoch, arch, part, cpu_caps=eff_caps), cpu_caps=eff_caps)
    return SHARED_STUB_MEMS.store(key, mem).addr


class CachingSymbolTable(SymbolTable):
    """`SymbolTable` subclass resolving `paal/llpy` stubs through the vault pack store instead of cold QBE compiles."""

    def __init__(
            self,
            initial: ta.Mapping[str, int],
            *,
            store: PackStore | VaultRouter | None,
            target: Target | None = None,
            read_only: bool = False,
            worker: ta.Any = None,
    ) -> None:
        super().__init__(initial)

        self._store = _resolve_stub_store(store)
        self._target = target or get_native_target()
        self._read_only = read_only
        self._worker = worker

    def __missing__(self, name: str) -> int:
        # Resolve plain CPython / libc C-API symbols directly via `dlsym` first so Vault artifact loading never
        # triggers a lazy `paal.llpy` import for non-stub symbols (`PyObject_GetAttr`, `PyTuple_New`, etc.).
        if not name.startswith(('ll_', '_ll_', '_paal_', 'pm_')):
            try:
                caddr = cpython_symbol_addr(name)
                self[name] = caddr
                return caddr
            except AttributeError:
                pass

        addr: int | None
        if name.startswith('pm_'):
            addr = ensure_cached_preserve_stub(
                self._store,
                name,
                self,
                target=self._target,
                read_only=self._read_only,
                worker=self._worker,
            )
        else:
            addr = ensure_cached_ll_stub(
                self._store,
                name,
                self,
                target=self._target,
                read_only=self._read_only,
                worker=self._worker,
            )
        if addr is None:
            try:
                addr = cpython_symbol_addr(name)
            except AttributeError:
                sym = getattr(ct.CDLL(None), name)
                addr = ct.cast(sym, ct.c_void_p).value
                if addr is None:
                    raise KeyError(name) from None

        self[name] = addr
        return addr
