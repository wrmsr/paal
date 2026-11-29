"""
Disk caching for `paal`'s 6 process-wide direct-entry & generator-resume stubs (`paal.hir.lowering.entries`).

Normally, the very first time a session enables direct entries, `entries.stubs()` invokes QBE + asm 6 times to
compile `_direct_entry` (`known`, `found`, `bound`, `vec`), `_for_iter_stub`, and `_send_stub` (~200-400ms of pure
Python compilation!).

By compiling those 6 stubs once through our `$__pt` relocatable pipeline (`_rewrite_mir_with_patch_table` +
`_assemble_relocatable`) and persisting them under `<cache_dir>/<epoch>/stubs_<arch>.pcc`, a warm-cache cold boot
can load, patch, and attach ALL 6 entry stubs in `< 1 ms` with ZERO QBE invocations!
"""
import dataclasses as dc
import json
import os
import struct
import threading
import typing as ta
import zlib

from paal import _rt
from paal.hir.lowering import entries as _entries
from paal.symbols import SymbolTable
from paal.targets import Target
from paal.targets import get_native_target

from .artifact import Arm64RelocSpec
from .artifact import HelperSlot
from .artifact import PatchSlot
from .artifact import RuntimeAddrSlot
from .epoch import current_epoch
from .loader import LoadError
from .loader import _resolve_runtime_addr
from .loader import patch_arm64_raw
from .reloc import _assemble_relocatable
from .reloc import _build_runtime_addr_map
from .reloc import _rewrite_mir_with_patch_table
from .store import DiskCacheStore


##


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
    raise TypeError(f'unexpected stub PatchSlot: {s!r}')


def _decode_slot(raw: list[ta.Any]) -> PatchSlot:
    if raw[0] == 'H':
        return HelperSlot(str(raw[1]), int(raw[2]))
    if raw[0] == 'R':
        return RuntimeAddrSlot(str(raw[1]), int(raw[2]), int(raw[3]))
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

    mem = _rt.CodeMemory(size)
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
            pt_bytes = struct.pack(f'<{len(pt_words)}Q', *pt_words)
            mem.write(start + p.pt_offset, pt_bytes)
    mem.make_executable()
    return _entries.Stubs(mem, *(mem.addr + s for s in starts))


def ensure_cached_entry_stubs(
        store: DiskCacheStore,
        *,
        target: Target | None = None,
        read_only: bool = False,
        disable_hook: bool = False,
) -> tuple[_entries.Stubs, bool]:
    """
    Populate `paal.hir.lowering.entries._STUBS` from disk cache if present (or build relocatable stubs and save to
    disk if missing). Returns `(stubs, from_disk_cache)`.
    Pass `disable_hook=True` when calling from an application thread while `paal.install()` is active.
    """

    tgt = target or get_native_target()
    if disable_hook:
        _rt.set_thread_disabled(True)
    try:
        with _entries._STUBS_LOCK:  # noqa: SLF001
            if _entries._STUBS:  # noqa: SLF001
                return _entries._STUBS[0], False  # noqa: SLF001

            path = os.path.join(store.epoch_dir, f'stubs_{tgt.arch}.pcc')
            helpers = SymbolTable(_rt.get_helper_addrs())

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

            # Cache miss: build relocatable stubs once, persist atomically, and install!
            bundle = build_relocatable_stubs(helpers, tgt, epoch=store.epoch)
            st = materialize_stub_bundle(bundle, helpers, tgt, expected_epoch=store.epoch)
            _entries._STUBS.append(st)  # noqa: SLF001
            if not read_only:
                try:
                    os.makedirs(store.epoch_dir, exist_ok=True)
                    tmp = f'{path}.tmp.{os.getpid()}.{threading.get_ident()}'
                    with open(tmp, 'wb') as f:
                        f.write(encode_stub_bundle(bundle))
                        f.flush()
                    os.replace(tmp, path)
                except OSError:
                    pass
            return st, False
    finally:
        if disable_hook:
            _rt.set_thread_disabled(False)
