"""
LSM packfile store (`PackStore` / `DiskCacheStore`) for `paal/hir/vault`.

Directory layout inside `<pack_dir>` (e.g. `<root_pkg>/__pycache__/__paal__/<CACHE_FORMAT_VERSION>/` or
`<cache_dir>/<CACHE_FORMAT_VERSION>/`):
    p-<arch>-<epoch>-L0-<uuid7>.pvpack    # Batched incremental delta packs
    p-<arch>-<epoch>-L1-<uuid7>.pvpack    # Compacted base pack
    .compact.lock                         # Advisory non-blocking compaction lock

Concurrency & durability guarantees:
- Readers are 100% lock-free over immutable `.pvpack` files (`os.pread` on refcounted fds); an `ENOENT` caused by
  concurrent compaction triggers one automatic directory refresh and retry.
- Writes buffer in a clean-heap-safe in-memory memtable (keyed by `(kind, key, subkey)`) and flush atomically into
  a single `L0` `.pvpack` via `tmp` + `os.replace` once batch thresholds are reached, on runtime idle, on `flush()`,
  or at process exit (`atexit`).
- `.pyc` failure semantics: permission / read-only filesystem errors degrade the store cleanly to read-only rather
  than crashing user code.
"""
import atexit
import os
import struct
import threading
import weakref

from ...targets import caps_compatible
from ...targets import get_native_target
from ...targets import host_cpu_caps
from ...utils import dataclasses as dc
from ...workers.threads import defer_clean_warm
from ...workers.threads import is_scratch_thread
from .artifact import ArtifactFormatError
from .artifact import CachedArtifact
from .artifact import decode_artifact
from .artifact import encode_artifact
from .artifact import variant_subkey
from .compact import CompactResult
from .compact import compact_pack_dir
from .epoch import CACHE_FORMAT_VERSION
from .epoch import EpochMode
from .epoch import current_epoch
from .pack import ENTRY_FLAG_HELD_BACK
from .pack import PACK_EXT
from .pack import EntryKind
from .pack import PackEntryMeta
from .pack import PackFormatError
from .pack import PackReader
from .pack import PackWriteItem
from .pack import ParsedPackName
from .pack import parse_pack_filename
from .pack import sort_packs_newest_first
from .pack import write_pack


##


_U64_PACK = struct.Struct('<Q').pack
_U64X2_PACK = struct.Struct('<QQ').pack
_ENTRY_STUBS_KEY = b'entry_stubs'

_LIVE_STORES_LOCK = threading.Lock()
_LIVE_STORES: list[weakref.ref[PackStore]] = []
_ATEXIT_REGISTERED = False


def _flush_all_live_stores() -> None:
    with _LIVE_STORES_LOCK:
        refs = list(_LIVE_STORES)
        _LIVE_STORES[:] = [r for r in refs if r() is not None]
    for r in refs:
        store = r()
        if store is None:
            continue
        try:
            store.flush(compact=False)
        except Exception:  # noqa: BLE001, S110
            pass


def _register_live_store(store: PackStore) -> None:
    global _ATEXIT_REGISTERED  # noqa: PLW0603
    with _LIVE_STORES_LOCK:
        if not _ATEXIT_REGISTERED:
            atexit.register(_flush_all_live_stores)
            _ATEXIT_REGISTERED = True
        if len(_LIVE_STORES) > 128:
            _LIVE_STORES[:] = [r for r in _LIVE_STORES if r() is not None]
        _LIVE_STORES.append(weakref.ref(store))


def _dir_sig(path: str) -> tuple[int, int, int] | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_ctime_ns, st.st_ino)


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class PackStoreIdentity:
    """Target architecture, CPU capabilities, cache epoch, and optional owning package root for a `PackStore`."""

    arch: str | None = None
    cpu_caps: int | None = None
    epoch: str | None = None
    epoch_mode: EpochMode = 'fast'
    pkg_root_dir: str | None = None


DEFAULT_PACK_STORE_IDENTITY = PackStoreIdentity()


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class PackBatchConfig:
    """Memtable flush thresholds and write durability for a `PackStore`."""

    flush_entries: int = 32
    flush_bytes: int = 262_144
    fsync: bool = False


DEFAULT_PACK_BATCH_CONFIG = PackBatchConfig()


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class PackCompactionConfig:
    """LSM pack compaction trigger, size cap, and multi-variant retention limits."""

    compact_threshold: int = 6
    auto_compact: bool = True
    max_bytes: int = 0
    max_variants: int = 4


DEFAULT_PACK_COMPACTION_CONFIG = PackCompactionConfig()


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class PackStoreConfig:
    """Grouped configuration for `PackStore` and `DiskCacheStore`."""

    identity: PackStoreIdentity = DEFAULT_PACK_STORE_IDENTITY
    batch: PackBatchConfig = DEFAULT_PACK_BATCH_CONFIG
    compaction: PackCompactionConfig = DEFAULT_PACK_COMPACTION_CONFIG
    read_only: bool = False
    compress: bool = True


DEFAULT_PACK_STORE_CONFIG = PackStoreConfig()


class PackStore:
    """
    Single-directory LSM packfile store for one `(pack_dir, arch, epoch)`.

    Reads search the in-memory memtable first, then `L0` packs newest-first, then `L1` packs newest-first.
    """

    def __init__(
            self,
            pack_dir: str,
            config: PackStoreConfig = DEFAULT_PACK_STORE_CONFIG,
    ) -> None:
        super().__init__()

        ident = config.identity
        batch = config.batch
        comp = config.compaction
        native = get_native_target()
        self._pack_dir = os.path.abspath(pack_dir)
        self._arch = ident.arch if ident.arch is not None else native.arch
        if ident.cpu_caps is not None:
            self._cpu_caps = int(ident.cpu_caps)
        elif self._arch == native.arch:
            self._cpu_caps = native.effective_cpu_caps
        else:
            self._cpu_caps = host_cpu_caps(self._arch)
        self._epoch = ident.epoch if ident.epoch is not None else current_epoch(mode=ident.epoch_mode)
        self._pkg_root_dir = os.path.abspath(ident.pkg_root_dir) if ident.pkg_root_dir is not None else None
        self._read_only = bool(config.read_only)
        self._compress = bool(config.compress)
        self._max_variants = max(1, int(comp.max_variants))
        self._flush_entries = max(1, int(batch.flush_entries))
        self._flush_bytes = max(1, int(batch.flush_bytes))
        self._compact_threshold = max(2, int(comp.compact_threshold))
        self._auto_compact = bool(comp.auto_compact)
        self._max_bytes = max(0, int(comp.max_bytes))
        self._fsync = bool(batch.fsync)

        self._lock = threading.Lock()
        self._pending: dict[tuple[int, bytes, bytes], PackWriteItem] = {}
        self._pending_bytes = 0
        self._readers_by_name: dict[str, PackReader] = {}
        self._readers: tuple[PackReader, ...] = ()
        self._dir_sig: tuple[int, int, int] | None = None
        self._scanned = False

        _register_live_store(self)

    @property
    def pack_dir(self) -> str:
        return self._pack_dir

    @property
    def root(self) -> str:
        return self._pack_dir

    @property
    def epoch_dir(self) -> str:
        return self._pack_dir

    @property
    def arch(self) -> str:
        return self._arch

    @property
    def cpu_caps(self) -> int:
        return self._cpu_caps

    @property
    def epoch(self) -> str:
        return self._epoch

    @property
    def pkg_root_dir(self) -> str | None:
        return self._pkg_root_dir

    @property
    def read_only(self) -> bool:
        return self._read_only

    @property
    def stubs_read_only(self) -> bool:
        return self._read_only

    @property
    def is_scanned(self) -> bool:
        return self._scanned

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)

    @property
    def cache_key(self) -> str:
        return f'{self._pack_dir}:{self._arch}:{self._cpu_caps:x}:{self._epoch}'

    def stubs_store(self) -> PackStore:
        return self

    ##
    # Pack discovery & reader management

    def _scan_active_pack_names(self) -> list[ParsedPackName]:
        found: list[ParsedPackName] = []
        try:
            with os.scandir(self._pack_dir) as it:
                for entry in it:
                    name = entry.name
                    if not name.endswith(PACK_EXT) or name.startswith('.tmp.'):
                        continue
                    parsed = parse_pack_filename(name)
                    if parsed is None:
                        continue
                    if parsed.arch == self._arch and parsed.epoch == self._epoch:
                        found.append(parsed)
        except OSError:
            return []
        return sort_packs_newest_first(found)

    def _refresh_deferred(self) -> None:
        self.refresh(force=True)

    def _put_item_deferred(self, item: PackWriteItem) -> None:
        self._put_item(item)

    def refresh(self, *, force: bool = False) -> tuple[PackReader, ...]:
        """Refresh open `PackReader`s if the directory changed (or `force=True`). Clean-heap safe."""

        sig = _dir_sig(self._pack_dir)
        with self._lock:
            if not force and self._scanned and sig == self._dir_sig:
                return self._readers

        if is_scratch_thread():
            # Never allocate and store long-lived `PackReader` dicts on a disposable `paal-scratch` heap.
            defer_clean_warm(self._refresh_deferred)
            with self._lock:
                return self._readers

        if sig is None:
            to_close: list[PackReader] = []
            with self._lock:
                to_close = list(self._readers_by_name.values())
                self._readers_by_name.clear()
                self._readers = ()
                self._dir_sig = None
                self._scanned = True
            for r in to_close:
                r.close()
            return ()

        parsed_list = self._scan_active_pack_names()
        want_names = {p.filename for p in parsed_list}

        with self._lock:
            existing = dict(self._readers_by_name)

        opened: dict[str, PackReader] = {}
        new_readers: list[PackReader] = []
        for p in parsed_list:
            rdr = existing.get(p.filename)
            if rdr is not None:
                opened[p.filename] = rdr
                new_readers.append(rdr)
                continue
            ppath = os.path.join(self._pack_dir, p.filename)
            try:
                rdr = PackReader(ppath, parsed=p)
            except (OSError, PackFormatError):
                continue
            if (
                rdr.header.arch != self._arch or
                rdr.header.epoch != self._epoch or
                not caps_compatible(rdr.header.cpu_caps, self._cpu_caps)
            ):
                rdr.close()
                continue
            opened[p.filename] = rdr
            new_readers.append(rdr)

        removed: list[PackReader] = []
        with self._lock:
            for name, old_r in list(self._readers_by_name.items()):
                if name not in want_names:
                    removed.append(old_r)
            # Re-close any concurrently opened duplicate reader for the same filename.
            for name, rdr in opened.items():
                prev = self._readers_by_name.get(name)
                if prev is not None and prev is not rdr:
                    removed.append(rdr)
                    opened[name] = prev
            self._readers_by_name = opened
            self._readers = tuple(opened[p.filename] for p in parsed_list if p.filename in opened)
            self._dir_sig = sig
            self._scanned = True
            snap = self._readers

        for r in removed:
            r.close()
        return snap

    def _scratch_scan_read(
            self,
            kind: int,
            key: bytes,
            *,
            avail_caps: int,
    ) -> list[tuple[bytes, int, int, bytes]]:
        """Fallback transient read when `is_scratch_thread()` sees an unrefreshed directory."""

        out: list[tuple[bytes, int, int, bytes]] = []
        seen_sub: dict[bytes, int] = {}
        for p in self._scan_active_pack_names():
            ppath = os.path.join(self._pack_dir, p.filename)
            try:
                rdr = PackReader(ppath, parsed=p)
            except (OSError, PackFormatError):
                continue
            try:
                if (
                    rdr.header.arch != self._arch or
                    rdr.header.epoch != self._epoch or
                    not caps_compatible(rdr.header.cpu_caps, avail_caps)
                ):
                    continue
                for meta in rdr.lookup(kind, key):
                    if not caps_compatible(meta.cpu_caps, avail_caps):
                        continue
                    prev_flags = seen_sub.get(meta.subkey)
                    if prev_flags is not None:
                        if not (
                            kind == EntryKind.ARTIFACT and
                            (prev_flags & ENTRY_FLAG_HELD_BACK) and
                            not (meta.flags & ENTRY_FLAG_HELD_BACK)
                        ):
                            continue
                    try:
                        raw = rdr.read_payload(meta)
                    except (OSError, PackFormatError):
                        continue
                    seen_sub[meta.subkey] = meta.flags
                    out.append((meta.subkey, meta.flags, meta.cpu_caps, raw))
            finally:
                rdr.close()
        return out

    def _read_entries(
            self,
            kind: int,
            key: bytes,
            *,
            max_cpu_caps: int | None = None,
    ) -> list[tuple[bytes, int, int, bytes]]:
        """
        Return `[(subkey, flags, cpu_caps, raw_bytes), ...]` for `(kind, key)` across memtable + active packs,
        filtered to `caps_compatible(entry_caps, avail_caps)` and deduplicated by `subkey` in newest-first order
        (preferring non-`HELD_BACK` over `HELD_BACK` for `ARTIFACT`).
        """

        avail_caps = self._cpu_caps if max_cpu_caps is None else max_cpu_caps
        chosen: dict[bytes, tuple[int, int, bytes]] = {}
        order: list[bytes] = []

        def _consider(subkey: bytes, flags: int, ecaps: int, raw: bytes) -> None:
            if not caps_compatible(ecaps, avail_caps):
                return
            prev = chosen.get(subkey)
            if prev is None:
                chosen[subkey] = (flags, ecaps, raw)
                order.append(subkey)
                return
            if (
                kind == EntryKind.ARTIFACT and
                (prev[0] & ENTRY_FLAG_HELD_BACK) and
                not (flags & ENTRY_FLAG_HELD_BACK)
            ):
                chosen[subkey] = (flags, ecaps, raw)

        # 1. Memtable first (read-your-own-writes).
        with self._lock:
            for (pk, pkey, psub), item in self._pending.items():
                if pk == kind and pkey == key:
                    _consider(psub, item.flags, item.cpu_caps, item.raw_bytes)

        # 2. Active on-disk packs (retry once on ENOENT from concurrent compaction).
        for attempt in range(2):
            if is_scratch_thread():
                sig = _dir_sig(self._pack_dir)
                with self._lock:
                    stale = not self._scanned or sig != self._dir_sig
                    readers = self._readers
                if stale:
                    for sub, fl, ecaps, raw in self._scratch_scan_read(kind, key, avail_caps=avail_caps):
                        _consider(sub, fl, ecaps, raw)
                    break
            else:
                readers = self.refresh(force=(attempt > 0))

            need_retry = False
            for rdr in readers:
                if not caps_compatible(rdr.header.cpu_caps, avail_caps):
                    continue
                metas = rdr.lookup(kind, key)
                if not metas:
                    continue
                for meta in metas:
                    if not caps_compatible(meta.cpu_caps, avail_caps):
                        continue
                    prev = chosen.get(meta.subkey)
                    if prev is not None and not (
                        kind == EntryKind.ARTIFACT and
                        (prev[0] & ENTRY_FLAG_HELD_BACK) and
                        not (meta.flags & ENTRY_FLAG_HELD_BACK)
                    ):
                        continue
                    try:
                        raw = rdr.read_payload(meta)
                    except OSError:
                        need_retry = True
                        break
                    except PackFormatError:
                        continue
                    _consider(meta.subkey, meta.flags, meta.cpu_caps, raw)
                if need_retry:
                    break

            if not need_retry:
                break

        return [(sub, chosen[sub][0], chosen[sub][1], chosen[sub][2]) for sub in order]

    def _read_single(self, kind: int, key: bytes, subkey: bytes = b'') -> bytes | None:
        with self._lock:
            item = self._pending.get((kind, key, subkey))
            if item is not None:
                return item.raw_bytes

        for attempt in range(2):
            if is_scratch_thread():
                sig = _dir_sig(self._pack_dir)
                with self._lock:
                    stale = not self._scanned or sig != self._dir_sig
                    readers = self._readers
                if stale:
                    for sub, _fl, _ecaps, raw in self._scratch_scan_read(kind, key, avail_caps=self._cpu_caps):
                        if sub == subkey:
                            return raw
                    return None
            else:
                readers = self.refresh(force=(attempt > 0))

            need_retry = False
            for rdr in readers:
                for meta in rdr.lookup(kind, key):
                    if meta.subkey != subkey:
                        continue
                    try:
                        return rdr.read_payload(meta)
                    except OSError:
                        need_retry = True
                        break
                    except PackFormatError:
                        continue
                if need_retry:
                    break
            if not need_retry:
                break
        return None

    ##
    # Memtable writes, flushing, & compaction

    def _put_item(self, item: PackWriteItem) -> str | None:
        if self._read_only:
            return None
        if is_scratch_thread():
            defer_clean_warm(self._put_item_deferred, item)
            return None

        ck = (item.kind, item.key, item.subkey)
        should_flush = False
        with self._lock:
            prev = self._pending.get(ck)
            if (
                prev is not None and
                item.kind == EntryKind.ARTIFACT and
                (item.flags & ENTRY_FLAG_HELD_BACK) and
                not (prev.flags & ENTRY_FLAG_HELD_BACK)
            ):
                return None
            if prev is not None:
                self._pending_bytes -= len(prev.raw_bytes)
            self._pending[ck] = item
            self._pending_bytes += len(item.raw_bytes)
            should_flush = (
                len(self._pending) >= self._flush_entries or
                self._pending_bytes >= self._flush_bytes
            )

        if should_flush:
            return self.flush()
        return None

    def flush(self, *, compact: bool | None = None) -> str | None:
        """
        Flush buffered memtable entries into one new immutable `L0` `.pvpack` file.
        Returns the published pack path, or `None` if nothing was pending or the store is read-only.
        """

        if self._read_only:
            return None
        with self._lock:
            if self._read_only or not self._pending:
                return None
            items = list(self._pending.values())
            self._pending.clear()
            self._pending_bytes = 0

        try:
            dest = write_pack(
                self._pack_dir,
                arch=self._arch,
                epoch=self._epoch,
                level=0,
                items=items,
                compress=self._compress,
                fsync=self._fsync,
            )
        except OSError:
            # `.pyc` semantics: silently degrade to read-only if the directory cannot be created or written.
            with self._lock:
                self._read_only = True
            return None

        readers = self.refresh(force=True)
        do_compact = self._auto_compact if compact is None else compact
        if do_compact and len(readers) >= self._compact_threshold:
            self.compact(force=False, blocking=False)
        return dest

    def compact(
            self,
            *,
            force: bool = False,
            blocking: bool = False,
            check_sources: bool = True,
            max_bytes: int | None = None,
            prune_stale_epochs: bool = True,
            keep_epochs: tuple[str, ...] = (),
    ) -> CompactResult:
        """Compact active packs into a single `L1` pack, running live `.py`/`.pyc` GC and stale-epoch pruning."""

        if self._read_only:
            return CompactResult(skipped_locked=True)
        self.flush(compact=False)
        cap = self._max_bytes if max_bytes is None else max_bytes
        res = compact_pack_dir(
            self._pack_dir,
            arch=self._arch,
            epoch=self._epoch,
            pkg_root_dir=self._pkg_root_dir,
            max_variants=self._max_variants,
            max_bytes=cap,
            check_sources=check_sources,
            compress=self._compress,
            fsync=self._fsync,
            force=force,
            blocking=blocking,
            prune_stale_epochs=prune_stale_epochs,
            keep_epochs=keep_epochs,
        )
        self.refresh(force=True)
        return res

    ##
    # Typed artifact / profile / stub operations

    def load_variants(self, key_hex: str, *, cpu_caps: int | None = None) -> tuple[CachedArtifact, ...]:
        """
        Read all compatible cached variants for `key_hex`, ordered by highest matching `cpu_caps` first, then
        non-`HELD_BACK`, then newest-first. Returns `()` on miss or corruption.
        """

        try:
            digest = bytes.fromhex(key_hex)
        except ValueError:
            return ()

        avail_caps = self._cpu_caps if cpu_caps is None else cpu_caps
        rows = self._read_entries(EntryKind.ARTIFACT, digest, max_cpu_caps=avail_caps)
        if not rows:
            return ()

        rows.sort(key=lambda r: (-r[2].bit_count(), -r[2], bool(r[1] & ENTRY_FLAG_HELD_BACK)))

        out: list[CachedArtifact] = []
        for _sub, _fl, _ecaps, raw in rows:
            try:
                art = decode_artifact(raw)
            except ArtifactFormatError:
                continue
            if art.epoch == self._epoch and caps_compatible(art.variant.cpu_caps, avail_caps):
                out.append(art)
                if len(out) >= self._max_variants:
                    break
        return tuple(out)

    def save_artifact(
            self,
            artifact: CachedArtifact,
            *,
            source_relpath: str = '',
            source_mtime_ns: int = 0,
            source_size: int = 0,
    ) -> str | None:
        """Buffer (and flush when batch threshold is reached) `artifact` into the LSM pack store."""

        if self._read_only:
            return None
        # Store raw artifact bytes inside the pack so the packfile compresses once with zstd (no double compression).
        raw = encode_artifact(artifact, compress=False)
        sub = variant_subkey(artifact)
        flags = ENTRY_FLAG_HELD_BACK if artifact.hir_meta.held_back else 0
        item = PackWriteItem(
            kind=int(EntryKind.ARTIFACT),
            key=artifact.code_digest,
            subkey=sub,
            raw_bytes=raw,
            flags=flags,
            source_relpath=source_relpath,
            source_mtime_ns=source_mtime_ns,
            source_size=source_size,
            qualname=artifact.hir_meta.qualname,
            cpu_caps=artifact.variant.cpu_caps,
        )
        return self._put_item(item)

    def load_profile_bytes(self, key_hex: str) -> bytes | None:
        try:
            digest = bytes.fromhex(key_hex)
        except ValueError:
            return None
        return self._read_single(EntryKind.PROFILE, digest, b'')

    def save_profile_bytes(
            self,
            key_hex: str,
            data: bytes,
            *,
            source_relpath: str = '',
            source_mtime_ns: int = 0,
            source_size: int = 0,
            qualname: str = '',
    ) -> str | None:
        if self._read_only:
            return None
        digest = bytes.fromhex(key_hex)
        item = PackWriteItem(
            kind=int(EntryKind.PROFILE),
            key=digest,
            subkey=b'',
            raw_bytes=data,
            source_relpath=source_relpath,
            source_mtime_ns=source_mtime_ns,
            source_size=source_size,
            qualname=qualname,
        )
        return self._put_item(item)

    def load_entry_stubs_with_caps(
            self,
            code_extra_index: int,
            *,
            cpu_caps: int | None = None,
    ) -> tuple[bytes, int] | None:
        avail_caps = self._cpu_caps if cpu_caps is None else cpu_caps
        prefix = _U64_PACK(code_extra_index)
        rows = self._read_entries(EntryKind.ENTRY_STUBS, _ENTRY_STUBS_KEY, max_cpu_caps=avail_caps)
        best: tuple[bytes, int] | None = None
        best_rank = (-1, -1)
        for sub, _fl, ecaps, raw in rows:
            if sub[:8] != prefix:
                continue
            rank = (ecaps.bit_count(), ecaps)
            if rank > best_rank:
                best = (raw, ecaps)
                best_rank = rank
        return best

    def load_entry_stubs(self, code_extra_index: int, *, cpu_caps: int | None = None) -> bytes | None:
        hit = self.load_entry_stubs_with_caps(code_extra_index, cpu_caps=cpu_caps)
        return hit[0] if hit is not None else None

    def save_entry_stubs(
            self,
            code_extra_index: int,
            data: bytes,
            *,
            cpu_caps: int | None = None,
    ) -> str | None:
        if self._read_only:
            return None
        eff_caps = self._cpu_caps if cpu_caps is None else int(cpu_caps)
        item = PackWriteItem(
            kind=int(EntryKind.ENTRY_STUBS),
            key=_ENTRY_STUBS_KEY,
            subkey=_U64X2_PACK(code_extra_index, eff_caps),
            raw_bytes=data,
            qualname='entry_stubs',
            cpu_caps=eff_caps,
        )
        return self._put_item(item)

    def load_ll_stub_with_caps(
            self,
            name: str,
            *,
            cpu_caps: int | None = None,
    ) -> tuple[bytes, int] | None:
        avail_caps = self._cpu_caps if cpu_caps is None else cpu_caps
        rows = self._read_entries(EntryKind.LL_STUB, name.encode('utf-8'), max_cpu_caps=avail_caps)
        best: tuple[bytes, int] | None = None
        best_rank = (-1, -1)
        for _sub, _fl, ecaps, raw in rows:
            rank = (ecaps.bit_count(), ecaps)
            if rank > best_rank:
                best = (raw, ecaps)
                best_rank = rank
        return best

    def load_ll_stub(self, name: str, *, cpu_caps: int | None = None) -> bytes | None:
        hit = self.load_ll_stub_with_caps(name, cpu_caps=cpu_caps)
        return hit[0] if hit is not None else None

    def has_ll_stub(self, name: str, *, cpu_caps: int | None = None) -> bool:
        avail_caps = self._cpu_caps if cpu_caps is None else cpu_caps
        key = name.encode('utf-8')
        with self._lock:
            for (pk, pkey, _psub), item in self._pending.items():
                if pk == EntryKind.LL_STUB and pkey == key and caps_compatible(item.cpu_caps, avail_caps):
                    return True
            if is_scratch_thread():
                readers = self._readers
            else:
                readers = ()
        if not is_scratch_thread():
            readers = self.refresh()
        for rdr in readers:
            if not caps_compatible(rdr.header.cpu_caps, avail_caps):
                continue
            for meta in rdr.lookup(EntryKind.LL_STUB, key):
                if caps_compatible(meta.cpu_caps, avail_caps):
                    return True
        return False

    def save_ll_stub(
            self,
            name: str,
            data: bytes,
            *,
            cpu_caps: int | None = None,
    ) -> str | None:
        if self._read_only:
            return None
        eff_caps = self._cpu_caps if cpu_caps is None else int(cpu_caps)
        item = PackWriteItem(
            kind=int(EntryKind.LL_STUB),
            key=name.encode('utf-8'),
            subkey=_U64_PACK(eff_caps),
            raw_bytes=data,
            qualname=name,
            cpu_caps=eff_caps,
        )
        return self._put_item(item)

    ##
    # Introspection, pruning, & lifecycle

    def list_code_keys(self, *, cpu_caps: int | None = None) -> list[str]:
        keys, _ = self.list_code_keys_and_qualnames(cpu_caps=cpu_caps)
        return sorted(keys)

    def list_code_keys_and_qualnames(
            self,
            *,
            cpu_caps: int | None = None,
    ) -> tuple[set[str], set[str] | None]:
        """
        Return `(hex_keys, qualnames_or_none)` for compatible `ARTIFACT` entries.
        `qualnames_or_none` is `None` if any artifact entry has an empty `qualname` (so callers must not skip
        `code_digest` by qualname pre-filter).
        """

        avail_caps = self._cpu_caps if cpu_caps is None else cpu_caps
        keys: set[bytes] = set()
        qnames: set[str] | None = set()
        with self._lock:
            for (kind, key, _sub), item in self._pending.items():
                if kind == EntryKind.ARTIFACT and caps_compatible(item.cpu_caps, avail_caps):
                    keys.add(key)
                    if qnames is not None:
                        if item.qualname:
                            qnames.add(item.qualname)
                        else:
                            qnames = None
        for rdr in self.refresh():
            if not caps_compatible(rdr.header.cpu_caps, avail_caps):
                continue
            for meta in rdr.entries:
                if meta.kind == EntryKind.ARTIFACT and caps_compatible(meta.cpu_caps, avail_caps):
                    keys.add(meta.key)
                    if qnames is not None:
                        if meta.qualname:
                            qnames.add(meta.qualname)
                        else:
                            qnames = None
        return {k.hex() for k in keys}, qnames

    def list_ll_stub_names(self) -> list[str]:
        names: set[str] = set()
        with self._lock:
            for (kind, key, _sub) in self._pending:
                if kind == EntryKind.LL_STUB:
                    names.add(key.decode('utf-8', 'replace'))
        for rdr in self.refresh():
            for k in rdr.keys_of_kind(EntryKind.LL_STUB):
                names.add(k.decode('utf-8', 'replace'))
        return sorted(names)

    def list_entries(self) -> list[PackEntryMeta]:
        """Return deduplicated on-disk `PackEntryMeta` records after flushing pending writes."""

        self.flush(compact=False)
        seen: set[tuple[int, bytes, bytes]] = set()
        out: list[PackEntryMeta] = []
        for rdr in self.refresh():
            for meta in rdr.entries:
                ck = (meta.kind, meta.key, meta.subkey)
                if ck not in seen:
                    seen.add(ck)
                    out.append(meta)
        return out

    def disk_usage(self) -> dict[str, int]:
        """Flush pending writes and report pack counts, entry counts, and byte sizes for `(arch, epoch)`."""

        self.flush(compact=False)
        readers = self.refresh(force=True)
        l0_packs = l1_packs = total_bytes = 0
        code_entries = prof_entries = stub_entries = 0
        code_bytes = prof_bytes = stub_bytes = 0
        seen: set[tuple[int, bytes, bytes]] = set()
        for rdr in readers:
            total_bytes += rdr.header.file_size
            lvl = rdr.parsed.level if rdr.parsed is not None else 0
            if lvl == 0:
                l0_packs += 1
            else:
                l1_packs += 1
            for meta in rdr.entries:
                ck = (meta.kind, meta.key, meta.subkey)
                if ck in seen:
                    continue
                seen.add(ck)
                if meta.kind == EntryKind.ARTIFACT:
                    code_entries += 1
                    code_bytes += meta.payload_len
                elif meta.kind == EntryKind.PROFILE:
                    prof_entries += 1
                    prof_bytes += meta.payload_len
                else:
                    stub_entries += 1
                    stub_bytes += meta.payload_len

        return {
            'pack_files': len(readers),
            'l0_packs': l0_packs,
            'l1_packs': l1_packs,
            'code_files': len(readers),
            'code_entries': code_entries,
            'code_bytes': code_bytes,
            'profile_files': prof_entries,
            'profile_entries': prof_entries,
            'profile_bytes': prof_bytes,
            'stub_entries': stub_entries,
            'stub_bytes': stub_bytes,
            'total_bytes': total_bytes,
        }

    def clear_epoch(self) -> int:
        """Remove all packfiles for `(arch, epoch)` in `pack_dir` and discard pending writes."""

        with self._lock:
            self._pending.clear()
            self._pending_bytes = 0
        self.close()
        removed = 0
        for p in self._scan_active_pack_names():
            try:
                os.unlink(os.path.join(self._pack_dir, p.filename))
                removed += 1
            except OSError:
                pass
        self.refresh(force=True)
        return removed

    def prune_stale_epochs(self, *, keep_epochs: tuple[str, ...] = ()) -> dict[str, int]:
        """Remove stale-epoch `.pvpack` files for `self.arch` in `self.pack_dir`."""

        keep = {self._epoch, *keep_epochs}
        removed_packs = 0
        removed_bytes = 0
        removed_epochs: set[str] = set()
        if not os.path.isdir(self._pack_dir):
            return {'removed_epochs': 0, 'removed_packs': 0, 'removed_bytes': 0}

        try:
            with os.scandir(self._pack_dir) as it:
                for entry in it:
                    name = entry.name
                    if not name.endswith(PACK_EXT) or name.startswith('.tmp.'):
                        continue
                    parsed = parse_pack_filename(name)
                    if parsed is None or parsed.arch != self._arch or parsed.epoch in keep:
                        continue
                    try:
                        removed_bytes += entry.stat(follow_symlinks=False).st_size
                        os.unlink(entry.path)
                        removed_packs += 1
                        removed_epochs.add(parsed.epoch)
                    except OSError:
                        pass
        except OSError:
            pass

        return {
            'removed_epochs': len(removed_epochs),
            'removed_packs': removed_packs,
            'removed_bytes': removed_bytes,
        }

    def enforce_max_bytes(self, max_bytes: int) -> dict[str, int]:
        """Compact active packs and evict oldest code/profile entries until total pack size <= `max_bytes`."""

        if max_bytes < 0:
            raise ValueError('max_bytes must be >= 0')
        self.flush(compact=False)
        res = self.compact(
            force=True,
            blocking=True,
            check_sources=False,
            max_bytes=max_bytes if max_bytes > 0 else 1,
        )
        if max_bytes == 0 and res.packs_after > 0:
            self.clear_epoch()
            return {
                'removed_entries': res.entries_evicted + res.entries_kept,
                'removed_bytes': res.bytes_before,
                'remaining_bytes': 0,
            }
        return {
            'removed_entries': res.entries_evicted,
            'removed_bytes': max(0, res.bytes_before - res.bytes_after),
            'remaining_bytes': res.bytes_after,
        }

    def close(self) -> None:
        with self._lock:
            readers = list(self._readers_by_name.values())
            self._readers_by_name.clear()
            self._readers = ()
            self._dir_sig = None
            self._scanned = False
        for r in readers:
            r.close()


class DiskCacheStore(PackStore):
    """
    Backward-compatible single-root LSM `PackStore` storing versioned packs under `<root>/<CACHE_FORMAT_VERSION>/`.
    """

    def __init__(
            self,
            root: str,
            config: PackStoreConfig = DEFAULT_PACK_STORE_CONFIG,
    ) -> None:
        self._base_root = os.path.abspath(root)
        pack_dir = os.path.join(self._base_root, str(CACHE_FORMAT_VERSION))
        super().__init__(pack_dir, config)

    @property
    def root(self) -> str:
        return self._base_root
