"""
Disk caching for `paal`'s 6 process-wide direct-entry & generator-resume stubs (`paal.hir.lowering.entries`).

Normally, the very first time a session enables direct entries, `entries.stubs()` invokes QBE + asm 6 times to
compile `_direct_entry` (`known`, `found`, `bound`, `vec`), `_for_iter_stub`, and `_send_stub` (~200-400ms of pure
Python compilation!).

By compiling those 6 stubs once through our `$__pt` relocatable pipeline (`_rewrite_mir_with_patch_table` +
`_assemble_relocatable`) and persisting them under `<cache_dir>/<epoch>/stubs_<arch>.pcc`, a warm-cache cold boot
can load, patch, and attach ALL 6 entry stubs in `< 1 ms` with ZERO QBE invocations!
"""
import ctypes as ct
import json
import os
import struct
import sys
import threading
import types
import typing as ta
import zlib

from ... import _rt
from ...llpy.compiler import CompiledStub
from ...llpy.compiler import compile_ast
from ...llpy.stubs import ensure_loaded as ensure_ll_loaded
from ...symbols import SymbolTable
from ...symbols import cpython_symbol_addr
from ...targets import Target
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ..lowering import entries as _entries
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
from .reloc import UncacheableError
from .reloc import _assemble_relocatable
from .reloc import _rewrite_mir_with_patch_table
from .reloccommon import _KNOWN_SAFE_IMMS
from .reloccommon import _build_runtime_addr_map
from .store import DiskCacheStore


##


_PACK_U64 = struct.Struct('<Q').pack_into


def _pack_u64s(words: ta.Sequence[int]) -> bytes:
    buf = bytearray(8 * len(words))
    for i, w in enumerate(words):
        _PACK_U64(buf, i * 8, w)
    return bytes(buf)


_MAGIC = b'PAALST01'
_STUB_BUILD_LOCK = threading.Lock()


@dc.dataclass(frozen=True, slots=True)
class CachedStubPart:
    name: str
    text: bytes
    pt_offset: int
    patch_slots: tuple[PatchSlot, ...]
    arm64_relocs: tuple[Arm64RelocSpec, ...]


@dc.dataclass(frozen=True, slots=True)
class CachedStubBundle:
    epoch: str
    arch: str
    code_extra_index: int
    parts: tuple[CachedStubPart, ...]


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

    pos = 4 + mlen
    parts: list[CachedStubPart] = []
    for pd in meta['parts']:
        tlen = int(pd['text_len'])
        text = body[pos:pos + tlen]
        if len(text) != tlen:
            raise LoadError('truncated stub text')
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
    )


def build_relocatable_stubs(
        helpers: SymbolTable,
        target: Target,
        *,
        epoch: str | None = None,
) -> CachedStubBundle:
    """
    Build all 6 process-wide entry & generator stubs in relocatable `$__pt` form by intercepting `entries.assemble`
    (zero edits to `paal/hir/lowering/entries.py`).
    """

    lay = _entries.layout()
    if lay.code_extra_index >= 1 << 63:
        raise LoadError('entries.layout() called before paal.install()')

    captured: list[ta.Any] = []
    with _STUB_BUILD_LOCK:
        orig_assemble = _entries.assemble

        def _capture(mir_fn: ta.Any, arch: str) -> bytes:
            captured.append(mir_fn)
            return b''

        _entries.assemble = _capture  # type: ignore[assignment]
        try:
            _entries._direct_entry(helpers, target, mode='known')  # noqa: SLF001
            _entries._direct_entry(helpers, target, mode='found')  # noqa: SLF001
            _entries._direct_entry(helpers, target, mode='bound')  # noqa: SLF001
            _entries._direct_entry(helpers, target, mode='vec')  # noqa: SLF001
            _entries._for_iter_stub(helpers, target)  # noqa: SLF001
            _entries._send_stub(helpers, target)  # noqa: SLF001
        finally:
            _entries.assemble = orig_assemble

    # Build runtime address map AFTER legalize() has populated `SymbolTable` via dlsym!
    addr_map = _build_runtime_addr_map(dict(helpers.items()))
    extra_imms = {lay.code_extra_index, lay.code_extra_entries_offset + lay.code_extra_index * 8}
    names = ('known', 'found', 'bound', 'vec', 'for_iter', 'send')
    parts: list[CachedStubPart] = []
    for name, mir_fn in zip(names, captured):
        rw_fn, slots = _rewrite_mir_with_patch_table(mir_fn, addr_map, extra_imms)
        text, pt_off, relocs = _assemble_relocatable(rw_fn, len(slots), target.arch)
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
    )


def materialize_stub_bundle(
        bundle: CachedStubBundle,
        helpers: SymbolTable,
        target: Target,
        *,
        expected_epoch: str | None = None,
) -> _entries.Stubs:
    """Validate, patch, and install a `CachedStubBundle` into one `_rt.CodeMemory` (`entries.Stubs`)."""

    want_epoch = expected_epoch or current_epoch()
    if bundle.epoch != want_epoch:
        raise LoadError(f'stub epoch mismatch: {bundle.epoch} != {want_epoch}')
    if bundle.arch != target.arch:
        raise LoadError(f'stub arch mismatch: {bundle.arch} != {target.arch}')
    lay = _entries.layout()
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
    return _entries.Stubs(mem, *(mem.addr + s for s in starts))


def ensure_cached_entry_stubs(
        store: DiskCacheStore,
        *,
        target: Target | None = None,
        read_only: bool = False,
        disable_hook: bool = False,
        run_scratch: ta.Callable[..., ta.Any] | None = None,
) -> tuple[_entries.Stubs, bool]:
    """
    Populate `paal.hir.lowering.entries._STUBS` from disk cache if present (or build relocatable stubs and save to
    disk if missing). Returns `(stubs, from_disk_cache)`.
    Pass `disable_hook=True` when calling from an application thread while `paal.install()` is active.
    When `run_scratch` is provided, a cache-miss build runs on the ephemeral scratch thread and returns encoded bytes
    so temporary QBE/ASM allocations never fragment the clean coordinator heap.
    """

    tgt = target or get_native_target()
    if disable_hook:
        _rt.set_thread_disabled(True)

    try:
        if _entries.layout().code_extra_index >= (1 << 63):
            return _entries.stubs(SymbolTable(_rt.get_helper_addrs()), tgt), False
        with _entries._STUBS_LOCK:  # noqa: SLF001
            if _entries._STUBS:  # noqa: SLF001
                return _entries._STUBS[0], False  # noqa: SLF001

            path = os.path.join(store.epoch_dir, f'stubs_{tgt.arch}.pcc')
            helpers: SymbolTable = CachingSymbolTable(
                _rt.get_helper_addrs(), store=store, target=tgt, read_only=read_only,
            )

            if os.path.isfile(path):
                try:
                    with open(path, 'rb') as f:
                        raw = f.read()
                    bundle = decode_stub_bundle(raw)
                    st = materialize_stub_bundle(bundle, helpers, tgt, expected_epoch=store.epoch)
                    _entries._STUBS.append(st)  # noqa: SLF001
                    return st, True
                except (OSError, LoadError):
                    pass

            # Cache miss: build relocatable stubs once (on scratch if available), persist atomically, and install!
            if run_scratch is not None:
                def _build_encoded() -> bytes:
                    return encode_stub_bundle(build_relocatable_stubs(helpers, tgt, epoch=store.epoch))

                encoded_raw: bytes = run_scratch(_build_encoded)
                bundle = decode_stub_bundle(encoded_raw)
            else:
                bundle = build_relocatable_stubs(helpers, tgt, epoch=store.epoch)
                encoded_raw = encode_stub_bundle(bundle)
            st = materialize_stub_bundle(bundle, helpers, tgt, expected_epoch=store.epoch)
            _entries._STUBS.append(st)  # noqa: SLF001
            if not read_only:
                try:
                    os.makedirs(store.epoch_dir, exist_ok=True)
                    tmp = f'{path}.tmp.{os.getpid()}.{threading.get_ident()}'
                    with open(tmp, 'wb') as wf:
                        wf.write(encoded_raw)
                        wf.flush()

                    os.replace(tmp, path)
                except OSError:
                    pass

            return st, False
    finally:
        if disable_hook:
            _rt.set_thread_disabled(False)


##
# Per-stub disk caching for pure-Python `paal/llpy` MIR stubs (`STUBS`)


_LL_STUB_MAGIC = b'PAALLL01'
_FLOAT_FVAL_OFF = _rt.get_float_layout()['fval_offset']


def _ll_stub_path(store: DiskCacheStore, arch: str, name: str) -> str:
    return os.path.join(store.epoch_dir, f'll_{arch}', f'{name}.pcc')


def _encode_ll_stub(epoch: str, arch: str, part: CachedStubPart) -> bytes:
    meta = {
        'epoch': epoch,
        'arch': arch,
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


def _decode_ll_stub(raw: bytes) -> tuple[str, str, CachedStubPart]:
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
    return str(meta['epoch']), str(meta['arch']), part


def _materialize_ll_part(part: CachedStubPart, helpers: SymbolTable, arch: str) -> CompiledStub:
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
            from ...llpy.compiler import _pin_float  # noqa: PLC0415

            fval = struct.unpack('<d', (s.bits & 0xFFFF_FFFF_FFFF_FFFF).to_bytes(8, 'little'))[0]
            pt_words.append(_pin_float(fval) & 0xFFFF_FFFF_FFFF_FFFF)

        elif isinstance(s, CStrSlot):
            from ...llpy.compiler import _pin_cstr  # noqa: PLC0415

            pt_words.append(_pin_cstr(s.text) & 0xFFFF_FFFF_FFFF_FFFF)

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
    return CompiledStub(name=part.name, addr=mem.addr, size=total, mem=mem)


def _build_ll_stub_part(
        name: str,
        fn: types.FunctionType,
        spec: dict[str, int | bool | float] | None,
        helpers: SymbolTable,
        arch: str,
        *,
        stub_resolver: ta.Callable[[types.FunctionType], int],
) -> CachedStubPart:
    mir_fn = compile_ast(fn, helpers, name=name, spec=spec, arch=arch, stub_resolver=stub_resolver)
    addr_map = _build_runtime_addr_map(dict(helpers.items()))
    ll_comp = sys.modules.get('paal.llpy.compiler')
    if ll_comp is not None:
        for cname, caddr in list(getattr(ll_comp, '_RESOLVED_C_SYMS', {}).items()):
            addr_map.setdefault(caddr, HelperSlot(cname))
        for bits, fobj in list(getattr(ll_comp, '_PINNED_FLOATS', {}).items()):
            addr_map.setdefault(id(fobj) + _FLOAT_FVAL_OFF, FloatBitsSlot(bits))
        bytes_sval_off = _rt.get_ll_layout()['bytes_sval_offset']
        for text, cbuf in list(getattr(ll_comp, '_PINNED_CSTRS', {}).items()):
            cstr_addr = id(cbuf) + bytes_sval_off if isinstance(cbuf, bytes) else ct.addressof(cbuf)
            addr_map.setdefault(cstr_addr, CStrSlot(text))

    # Relocate EVERY large non-bitmask int or `*_HASH` global in `fn.__globals__` without consulting `/proc/self/maps`
    # (which does not exist on Darwin/BSD): any process-specific pointer (`*_ADDR`, heap tables, interned strings,
    # exception classes) is always routed through `$__pt` and NEVER whitelisted as a literal immediate.
    mod_name = fn.__module__
    for gname, gval in fn.__globals__.items():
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
    text, pt_off, relocs = _assemble_relocatable(rw_fn, len(slots), arch)
    return CachedStubPart(name=name, text=text, pt_offset=pt_off, patch_slots=slots, arm64_relocs=relocs)


def ensure_cached_ll_stub(
        store: DiskCacheStore,
        name: str,
        helpers: SymbolTable,
        *,
        target: Target | None = None,
        read_only: bool = False,
) -> int | None:
    """
    Resolve a `paal/llpy` stub through the disk cache (`<epoch_dir>/ll_<arch>/<name>.pcc`), installing it straight
    into `STUBS._compiled` with zero QBE invocations on warm cache hit! Returns `None` if `name` is not an ll stub.
    """

    reg = ensure_ll_loaded()
    tgt = target or get_native_target()
    arch = tgt.arch
    key = f'{name}:{arch}'

    path = _ll_stub_path(store, arch, name)
    hit_addr = reg.get_compiled_addr(key)
    if hit_addr is not None and (read_only or not reg.has(name) or os.path.isfile(path)):
        return hit_addr

    is_known = reg.has(name)
    if not is_known and not os.path.isfile(path):
        return None

    # Coordinate directly on `reg._lock` and `reg._in_flight` (the exact same lock/in-flight map used by
    # `StubRegistry.resolve_addr`) so background JIT threads and preload threads can NEVER race to compile the
    # same stub twice or overwrite/munmap a live `CodeMemory`!
    tid = threading.get_ident()
    while True:
        with reg._lock:  # noqa: SLF001
            hit_addr = reg.get_compiled_addr(key)
            if hit_addr is not None and (read_only or not reg.has(name) or os.path.isfile(path)):
                return hit_addr
            inflight = reg._in_flight.get(key)  # noqa: SLF001
            if inflight is None:
                ev = threading.Event()
                reg._in_flight[key] = (tid, ev)  # noqa: SLF001
                break

            owner_tid, ev = inflight
            if owner_tid == tid:
                if hit_addr is not None:
                    return hit_addr
                raise RuntimeError(f'cyclic cached paal.llpy stub dependency on {name!r}')

        ev.wait()

    try:
        # 1. Try loading from disk cache (handles both registered stubs and dynamic `_ll_*` sub-stubs!).
        if hit_addr is None and os.path.isfile(path):
            try:
                with open(path, 'rb') as f:
                    raw = f.read()
                ep, got_arch, part = _decode_ll_stub(raw)
                if ep == store.epoch and got_arch == arch:
                    stub = _materialize_ll_part(part, helpers, arch)
                    return reg.store_compiled_mem(key, stub.mem)
            except (OSError, LoadError):
                pass

        if not reg.has(name):
            return hit_addr

        # 2. Cache miss (or already in memory from tier-1, not yet persisted on disk): build relocatable stub & save!
        fn, spec = reg.get_def(name)

        def _resolve_sub(sub_fn: types.FunctionType) -> int:
            with reg._lock:  # noqa: SLF001
                sub_name = reg._fn_names.get(sub_fn)  # noqa: SLF001
                if sub_name is None:
                    sub_name = f'_ll_{sub_fn.__name__}'
                    reg.register(sub_name, sub_fn)

            addr = ensure_cached_ll_stub(store, sub_name, helpers, target=tgt, read_only=read_only)
            if addr is None:
                addr = reg.resolve_addr(sub_name, helpers, arch=arch)
            if addr is None:
                raise LoadError(f'failed to resolve sub-stub {sub_name!r}')
            helpers[sub_name] = addr
            return addr

        try:
            part = _build_ll_stub_part(name, fn, spec, helpers, arch, stub_resolver=_resolve_sub)
            if not read_only:
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    tmp = f'{path}.tmp.{os.getpid()}.{threading.get_ident()}'
                    with open(tmp, 'wb') as wf:
                        wf.write(_encode_ll_stub(store.epoch, arch, part))
                        wf.flush()

                    os.replace(tmp, path)
                except OSError:
                    pass

            if hit_addr is not None:
                return hit_addr
            stub = _materialize_ll_part(part, helpers, arch)
            return reg.store_compiled_mem(key, stub.mem)
        except (UncacheableError, LoadError):
            if hit_addr is not None:
                return hit_addr

            # Release our in-flight entry before delegating to `reg.resolve_addr` on the same thread!
            with reg._lock:  # noqa: SLF001
                reg._in_flight.pop(key, None)  # noqa: SLF001
                ev.set()

            return reg.resolve_addr(name, helpers, arch=arch)

    finally:
        with reg._lock:  # noqa: SLF001
            if reg._in_flight.get(key) == (tid, ev):  # noqa: SLF001
                reg._in_flight.pop(key, None)  # noqa: SLF001
                ev.set()


class CachingSymbolTable(SymbolTable):
    """`SymbolTable` subclass resolving `paal/llpy` stubs through `DiskCacheStore` instead of cold QBE compiles."""

    def __init__(
            self,
            initial: ta.Mapping[str, int],
            *,
            store: DiskCacheStore,
            target: Target | None = None,
            read_only: bool = False,
    ) -> None:
        super().__init__(initial)

        self._store = store
        self._target = target or get_native_target()
        self._read_only = read_only

    def __missing__(self, name: str) -> int:
        addr = ensure_cached_ll_stub(
            self._store, name, self, target=self._target, read_only=self._read_only,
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
