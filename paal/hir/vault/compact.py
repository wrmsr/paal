"""
Non-blocking LSM packfile compaction, live `.py`/`.pyc` dead-code GC, stale-epoch pruning, and byte-budget eviction.

Compaction acquires an advisory `fcntl.flock` on `<pack_dir>/.compact.lock` (non-blocking by default so background
compiles never stall on another process compacting). Readers remain 100% lock-free: the compacted `L1` pack is
published atomically via `os.replace`, and superseded input packs are unlinked oldest-first so concurrent readers
never observe a stale version window.
"""
import fcntl
import importlib.util
import marshal
import os
import struct
import time
import types
import typing as ta
import uuid

from ...utils import dataclasses as dc
from .keys import code_digest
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


_LOCK_FILE = '.compact.lock'
_STALE_TMP_AGE_S = 3600.0
_PYC_HDR_STRUCT = struct.Struct('<III')
_INDEX_ENTRY_OVERHEAD = 96


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CompactResult:
    packs_before: int = 0
    packs_after: int = 0
    entries_kept: int = 0
    entries_deduped: int = 0
    entries_gc_dropped: int = 0
    entries_evicted: int = 0
    stale_packs_removed: int = 0
    stale_bytes_removed: int = 0
    bytes_before: int = 0
    bytes_after: int = 0
    skipped_locked: bool = False


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class _Candidate:
    reader_idx: int
    created_ns: int
    pack_id: str
    meta: PackEntryMeta
    source_mtime_ns: int
    source_size: int


##
# Live `.py` / `.pyc` code-digest discovery for compaction GC


def _walk_code_digests(root_code: types.CodeType) -> frozenset[bytes]:
    out: set[bytes] = set()
    stack: list[types.CodeType] = [root_code]
    while stack:
        c = stack.pop()
        out.add(code_digest(c))
        for item in c.co_consts:
            if type(item) is types.CodeType:
                stack.append(item)
    return frozenset(out)


def _read_file_bytes(path: str) -> bytes:
    """Read a file via raw `os.open`/`os.read` so background compaction never hits a patched `builtins.open`."""

    fd = os.open(path, os.O_RDONLY)
    try:
        chunks: list[bytes] = []
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
        return b''.join(chunks)
    finally:
        os.close(fd)


def _load_pyc_code(
        pyc_path: str,
        *,
        src_mtime: int | None,
        src_size: int | None,
        read_src: ta.Callable[[], bytes] | None,
) -> types.CodeType | None:
    try:
        data = _read_file_bytes(pyc_path)
    except OSError:
        return None

    if len(data) < 16 or data[:4] != importlib.util.MAGIC_NUMBER:
        return None

    flags, field1, field2 = _PYC_HDR_STRUCT.unpack_from(data, 4)
    if src_mtime is not None and src_size is not None:
        if flags == 0:
            if field1 != (src_mtime & 0xFFFF_FFFF) or field2 != (src_size & 0xFFFF_FFFF):
                return None
        elif flags & 1:
            if read_src is None:
                return None
            try:
                src_bytes = read_src()
            except OSError:
                return None
            if data[8:16] != importlib.util.source_hash(src_bytes):
                return None
        else:
            return None

    try:
        # Local Python bytecode cache validated against MAGIC_NUMBER and source timestamp/hash.
        obj = marshal.loads(data[16:])  # noqa: S302
    except Exception:  # noqa: BLE001
        return None

    return obj if type(obj) is types.CodeType else None


def live_code_digests_for_source(src_path: str) -> tuple[str, frozenset[bytes] | None, int, int]:
    """
    Inspect `src_path` (preferring a fresh `.pyc`, falling back to `compile()` on `.py`, and supporting sourceless
    `.pyc`-only distributions) and return `(status, live_digests, mtime_ns, size)`:
    - `('missing', None, 0, 0)`: neither `.py` nor `.pyc` exists -> cached code for this file is dead.
    - `('live', frozenset_of_digests, mtime_ns, size)`: exact set of live `code_digest`s in the module.
    - `('error', None, 0, 0)`: unreadable or `SyntaxError` (e.g. mid-save) -> keep conservatively.
    """

    try:
        st = os.stat(src_path)
    except OSError:
        st = None

    if st is not None:
        src_cache: list[bytes] = []

        def _read_src() -> bytes:
            if not src_cache:
                src_cache.append(_read_file_bytes(src_path))
            return src_cache[0]

        try:
            pyc_path = importlib.util.cache_from_source(src_path)
        except Exception:  # noqa: BLE001
            pyc_path = ''

        if pyc_path and os.path.isfile(pyc_path):
            mod_code = _load_pyc_code(
                pyc_path,
                src_mtime=int(st.st_mtime),
                src_size=st.st_size,
                read_src=_read_src,
            )
            if mod_code is not None:
                return ('live', _walk_code_digests(mod_code), st.st_mtime_ns, st.st_size)

        try:
            src_bytes = _read_src()
            mod_code = compile(src_bytes, src_path, 'exec', dont_inherit=True)
        except (OSError, SyntaxError, ValueError):
            return ('error', None, st.st_mtime_ns, st.st_size)

        return ('live', _walk_code_digests(mod_code), st.st_mtime_ns, st.st_size)

    # Source `.py` does not exist: check for sourceless `.pyc` (either in `__pycache__` or legacy `<file>c`).
    pyc_candidates: list[str] = []
    try:
        pyc_candidates.append(importlib.util.cache_from_source(src_path))
    except Exception:  # noqa: BLE001, S110
        pass
    if src_path.endswith('.py'):
        pyc_candidates.append(src_path + 'c')

    for pyc_path in pyc_candidates:
        if os.path.isfile(pyc_path):
            mod_code = _load_pyc_code(pyc_path, src_mtime=None, src_size=None, read_src=None)
            if mod_code is not None:
                return ('live', _walk_code_digests(mod_code), 0, 0)
            return ('error', None, 0, 0)

    return ('missing', None, 0, 0)


def _filter_live_sources(
        candidates: list[_Candidate],
        pkg_root_dir: str,
) -> tuple[list[_Candidate], int]:
    """Filter code/profile candidates against live `.py`/`.pyc` files under `pkg_root_dir`."""

    abs_root = os.path.abspath(pkg_root_dir)
    if not os.path.isdir(abs_root):
        return candidates, 0

    # Group candidate indices by `source_relpath`.
    by_src: dict[str, list[int]] = {}
    for idx, cand in enumerate(candidates):
        if cand.meta.kind not in (EntryKind.ARTIFACT, EntryKind.PROFILE):
            continue
        rel = cand.meta.source_relpath
        if not rel:
            continue
        by_src.setdefault(rel, []).append(idx)

    if not by_src:
        return candidates, 0

    keep_mask = [True] * len(candidates)
    updated: dict[int, tuple[int, int]] = {}
    dropped = 0

    for rel, idxs in by_src.items():
        abs_src = os.path.abspath(os.path.join(abs_root, rel))
        try:
            if os.path.commonpath([abs_root, abs_src]) != abs_root:
                continue
        except ValueError:
            continue

        # Fast path: stat `.py` first; entries whose `(mtime_ns, size)` match untouched files need zero parsing!
        try:
            st = os.stat(abs_src)
        except OSError:
            st = None

        need_check: list[int] = []
        if st is not None:
            for idx in idxs:
                c = candidates[idx]
                if c.source_mtime_ns > 0 and c.source_mtime_ns == st.st_mtime_ns and c.source_size == st.st_size:
                    continue
                need_check.append(idx)
            if not need_check:
                continue
        else:
            need_check = idxs

        status, live_digests, cur_mtime_ns, cur_size = live_code_digests_for_source(abs_src)
        if status == 'error':
            continue
        if status == 'missing':
            for idx in need_check:
                keep_mask[idx] = False
                dropped += 1
            continue

        if live_digests is None:
            continue

        for idx in need_check:
            c = candidates[idx]
            if c.meta.key in live_digests:
                if cur_mtime_ns > 0:
                    updated[idx] = (cur_mtime_ns, cur_size)
            else:
                keep_mask[idx] = False
                dropped += 1

    if dropped == 0 and not updated:
        return candidates, 0

    out: list[_Candidate] = []
    for idx, c in enumerate(candidates):
        if not keep_mask[idx]:
            continue
        upd = updated.get(idx)
        if upd is not None:
            out.append(dc.replace(c, source_mtime_ns=upd[0], source_size=upd[1]))
        else:
            out.append(c)
    return out, dropped


##
# Compaction driver


def _cleanup_stale_tmps(pack_dir: str, *, max_age_s: float = _STALE_TMP_AGE_S) -> None:
    cutoff = time.time() - max_age_s
    try:
        with os.scandir(pack_dir) as it:
            for entry in it:
                if not entry.name.startswith('.tmp.'):
                    continue
                try:
                    st = entry.stat(follow_symlinks=False)
                    if st.st_mtime < cutoff:
                        os.unlink(entry.path)
                except OSError:
                    continue
    except OSError:
        pass


def _unlink_oldest_first(pack_dir: str, packs: ta.Sequence[ParsedPackName]) -> None:
    """
    Unlink superseded packs in reverse lookup order (`L1` oldest-first, then `L0` oldest-first) so no concurrent
    reader can ever fall back from a newly unlinked newer pack to an older superseded pack.
    """

    ordered = sorted(packs, key=lambda p: (-p.level, p.pack_id))
    for p in ordered:
        try:
            os.unlink(os.path.join(pack_dir, p.filename))
        except OSError:
            pass


def compact_pack_dir(
        pack_dir: str,
        *,
        arch: str,
        epoch: str,
        pkg_root_dir: str | None = None,
        max_variants: int = 4,
        max_bytes: int = 0,
        check_sources: bool = True,
        compress: bool = True,
        fsync: bool = False,
        force: bool = False,
        blocking: bool = False,
        prune_stale_epochs: bool = True,
        keep_epochs: tuple[str, ...] = (),
) -> CompactResult:
    """
    Compact all active `(arch, epoch)` packfiles in `pack_dir` into a single `L1` packfile, running live `.py`/`.pyc`
    GC when `pkg_root_dir` is provided, pruning stale-epoch packs for `arch`, and enforcing `max_bytes` if `> 0`.
    """

    if not os.path.isdir(pack_dir):
        return CompactResult()

    lock_path = os.path.join(pack_dir, _LOCK_FILE)
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o666)
    except OSError:
        return CompactResult(skipped_locked=True)

    try:
        mode = fcntl.LOCK_EX if blocking else (fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            fcntl.flock(lock_fd, mode)
        except BlockingIOError:
            return CompactResult(skipped_locked=True)
        except OSError:
            return CompactResult(skipped_locked=True)

        return _compact_locked(
            pack_dir,
            arch=arch,
            epoch=epoch,
            pkg_root_dir=pkg_root_dir,
            max_variants=max_variants,
            max_bytes=max_bytes,
            check_sources=check_sources,
            compress=compress,
            fsync=fsync,
            force=force,
            prune_stale_epochs=prune_stale_epochs,
            keep_epochs=keep_epochs,
        )
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(lock_fd)
        except OSError:
            pass


def _compact_locked(
        pack_dir: str,
        *,
        arch: str,
        epoch: str,
        pkg_root_dir: str | None,
        max_variants: int,
        max_bytes: int,
        check_sources: bool,
        compress: bool,
        fsync: bool,
        force: bool,
        prune_stale_epochs: bool,
        keep_epochs: tuple[str, ...],
) -> CompactResult:
    _cleanup_stale_tmps(pack_dir)

    active_parsed: list[ParsedPackName] = []
    stale_parsed: list[ParsedPackName] = []
    corrupt_paths: list[str] = []
    keep_ep = {epoch, *keep_epochs}

    try:
        with os.scandir(pack_dir) as it:
            for entry in it:
                name = entry.name
                if not name.endswith(PACK_EXT) or name.startswith('.tmp.'):
                    continue
                parsed = parse_pack_filename(name)
                if parsed is None:
                    continue
                if parsed.arch != arch:
                    continue
                if parsed.epoch == epoch:
                    active_parsed.append(parsed)
                elif prune_stale_epochs and parsed.epoch not in keep_ep:
                    stale_parsed.append(parsed)
    except OSError:
        return CompactResult()

    stale_removed = 0
    stale_bytes = 0
    for sp in stale_parsed:
        spath = os.path.join(pack_dir, sp.filename)
        try:
            stale_bytes += os.path.getsize(spath)
            os.unlink(spath)
            stale_removed += 1
        except OSError:
            pass

    if not active_parsed:
        return CompactResult(
            stale_packs_removed=stale_removed,
            stale_bytes_removed=stale_bytes,
        )

    ordered = sort_packs_newest_first(active_parsed)
    bytes_before = 0
    for p in ordered:
        try:
            bytes_before += os.path.getsize(os.path.join(pack_dir, p.filename))
        except OSError:
            pass

    over_budget = max_bytes > 0 and bytes_before > max_bytes
    if not force and len(ordered) == 1 and ordered[0].level >= 1 and not over_budget:
        return CompactResult(
            packs_before=1,
            packs_after=1,
            stale_packs_removed=stale_removed,
            stale_bytes_removed=stale_bytes,
            bytes_before=bytes_before,
            bytes_after=bytes_before,
        )

    # Open all active packs (skipping and cleaning up any corrupt files).
    readers: list[PackReader] = []
    valid_parsed: list[ParsedPackName] = []
    try:
        for p in ordered:
            ppath = os.path.join(pack_dir, p.filename)
            try:
                rdr = PackReader(ppath, parsed=p)
            except (OSError, PackFormatError):
                corrupt_paths.append(ppath)
                continue
            if rdr.header.arch != arch or rdr.header.epoch != epoch:
                rdr.close()
                corrupt_paths.append(ppath)
                continue
            readers.append(rdr)
            valid_parsed.append(p)

        # Deduplicate newest-first by `(kind, key, subkey)`, preserving non-`HELD_BACK` artifacts over `HELD_BACK`.
        chosen: dict[tuple[int, bytes, bytes], _Candidate] = {}
        deduped = 0
        for ridx, rdr in enumerate(readers):
            created_ns = rdr.header.created_ns
            pid = valid_parsed[ridx].pack_id
            for meta in rdr.entries:
                ck = (meta.kind, meta.key, meta.subkey)
                prev = chosen.get(ck)
                if prev is None:
                    chosen[ck] = _Candidate(
                        reader_idx=ridx,
                        created_ns=created_ns,
                        pack_id=pid,
                        meta=meta,
                        source_mtime_ns=meta.source_mtime_ns,
                        source_size=meta.source_size,
                    )
                    continue
                deduped += 1
                if (
                    meta.kind == EntryKind.ARTIFACT and
                    (prev.meta.flags & ENTRY_FLAG_HELD_BACK) and
                    not (meta.flags & ENTRY_FLAG_HELD_BACK)
                ):
                    chosen[ck] = _Candidate(
                        reader_idx=ridx,
                        created_ns=created_ns,
                        pack_id=pid,
                        meta=meta,
                        source_mtime_ns=meta.source_mtime_ns,
                        source_size=meta.source_size,
                    )

        # Enforce `max_variants` per `(code_digest, cpu_caps)` so different CPU tiers coexist cleanly.
        artifacts_by_key: dict[tuple[bytes, int], list[_Candidate]] = {}
        candidates: list[_Candidate] = []
        for cand in chosen.values():
            if cand.meta.kind == EntryKind.ARTIFACT:
                artifacts_by_key.setdefault((cand.meta.key, cand.meta.cpu_caps), []).append(cand)
            else:
                candidates.append(cand)

        for group in artifacts_by_key.values():
            if len(group) > max_variants:
                group.sort(key=lambda c: (bool(c.meta.flags & ENTRY_FLAG_HELD_BACK), c.reader_idx))
                deduped += len(group) - max_variants
                group = group[:max_variants]
            candidates.extend(group)

        # Live `.py`/`.pyc` dead-code GC when `pkg_root_dir` is known.
        gc_dropped = 0
        if check_sources and pkg_root_dir is not None:
            candidates, gc_dropped = _filter_live_sources(candidates, pkg_root_dir)

        # Optional per-package byte-budget eviction (drop oldest code/profile entries first; keep stubs).
        evicted = 0
        if max_bytes > 0 and candidates:
            stubs = [c for c in candidates if c.meta.kind in (EntryKind.ENTRY_STUBS, EntryKind.LL_STUB)]
            evictable = [c for c in candidates if c.meta.kind not in (EntryKind.ENTRY_STUBS, EntryKind.LL_STUB)]
            evictable.sort(key=lambda c: (c.created_ns, c.pack_id, c.meta.payload_off))
            est_total = 128 + sum(c.meta.payload_len + _INDEX_ENTRY_OVERHEAD for c in stubs) + sum(
                c.meta.payload_len + _INDEX_ENTRY_OVERHEAD for c in evictable
            )
            drop_n = 0
            while drop_n < len(evictable) and est_total > max_bytes:
                c = evictable[drop_n]
                est_total -= c.meta.payload_len + _INDEX_ENTRY_OVERHEAD
                drop_n += 1
            if drop_n:
                evicted += drop_n
                evictable = evictable[drop_n:]
            candidates = [*stubs, *evictable]

        # Stream raw stored compressed payloads directly into the compacted L1 pack (zero recompression!).
        write_items: list[PackWriteItem] = []
        evict_order: list[tuple[int, int, str, int, PackWriteItem]] = []
        for cand in candidates:
            rdr = readers[cand.reader_idx]
            try:
                stored = rdr.read_raw_stored(cand.meta)
            except (OSError, PackFormatError):
                continue
            item = PackWriteItem(
                kind=cand.meta.kind,
                key=cand.meta.key,
                subkey=cand.meta.subkey,
                raw_bytes=b'',
                flags=cand.meta.flags,
                source_relpath=cand.meta.source_relpath,
                source_mtime_ns=cand.source_mtime_ns,
                source_size=cand.source_size,
                qualname=cand.meta.qualname,
                cpu_caps=cand.meta.cpu_caps,
                precompressed_bytes=stored,
                precompressed_codec=cand.meta.codec,
                precompressed_crc=cand.meta.payload_crc,
                precompressed_raw_len=cand.meta.raw_len,
            )
            write_items.append(item)
            if max_bytes > 0:
                is_stub = 1 if cand.meta.kind in (EntryKind.ENTRY_STUBS, EntryKind.LL_STUB) else 0
                evict_order.append((is_stub, cand.created_ns, cand.pack_id, cand.meta.payload_off, item))
    finally:
        for rdr in readers:
            rdr.close()

    for cp in corrupt_paths:
        try:
            os.unlink(cp)
        except OSError:
            pass

    # If `max_bytes` is set, guarantee the exact encoded `.pvpack` size fits within `max_bytes`.
    if max_bytes > 0 and write_items:
        from .pack import encode_pack_bytes  # noqa: PLC0415

        evict_order.sort(key=lambda t: (t[0], t[1], t[2], t[3]))
        while evict_order:
            encoded_len = len(encode_pack_bytes(
                arch=arch,
                epoch=epoch,
                level=1,
                items=[t[4] for t in evict_order],
                compress=compress,
            ))
            if encoded_len <= max_bytes:
                break
            if evict_order[0][0] == 1:
                break
            evict_order.pop(0)
            evicted += 1
        write_items = [t[4] for t in evict_order]

    if not write_items:
        _unlink_oldest_first(pack_dir, valid_parsed)
        return CompactResult(
            packs_before=len(ordered),
            packs_after=0,
            entries_kept=0,
            entries_deduped=deduped,
            entries_gc_dropped=gc_dropped,
            entries_evicted=evicted,
            stale_packs_removed=stale_removed,
            stale_bytes_removed=stale_bytes,
            bytes_before=bytes_before,
            bytes_after=0,
        )

    out_path = write_pack(
        pack_dir,
        arch=arch,
        epoch=epoch,
        level=1,
        items=write_items,
        compress=compress,
        fsync=fsync,
        pack_id=uuid.uuid7().hex,
    )
    bytes_after = os.path.getsize(out_path)
    _unlink_oldest_first(pack_dir, valid_parsed)

    return CompactResult(
        packs_before=len(ordered),
        packs_after=1,
        entries_kept=len(write_items),
        entries_deduped=deduped,
        entries_gc_dropped=gc_dropped,
        entries_evicted=evicted,
        stale_packs_removed=stale_removed,
        stale_bytes_removed=stale_bytes,
        bytes_before=bytes_before,
        bytes_after=bytes_after,
    )
