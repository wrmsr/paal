"""
Immutable, self-indexed binary packfile format (`.pvpack`) for `paal/hir/vault`.

Every packfile holds many heterogeneous entries (compiled HIR artifacts, symbolic profiles, direct-entry stubs, and
`llpy` native stubs) plus source provenance metadata for live `.py`/`.pyc` compaction GC.

Layout:
    [Header: 28B fixed + arch_bytes + epoch_bytes]
    [Payloads: individually zstd/raw compressed entry blobs]
    [Index: zstd/raw compressed string table + sorted entry directory]
    [Footer: 40B fixed with index pointer, CRCs, format version, and magic]

Concurrency guarantees:
- Packfiles are strictly immutable once published via `tmp` + `os.replace`.
- `PackReader` uses a refcounted file descriptor with stateless `os.pread`, making concurrent free-threaded reads
  lock-free and safe even while another process compacts and unlinks older packfiles.
"""
import compression.zstd as _zstd
import enum
import os
import struct
import threading
import time
import typing as ta
import uuid
import zlib

from ...utils import dataclasses as dc
from .epoch import CACHE_FORMAT_VERSION


##


PACK_MAGIC = b'PAALPK01'
PACK_EXT = '.pvpack'

PACK_FLAG_COMPACTED = 1 << 0
PACK_FLAG_BUNDLED = 1 << 1

ENTRY_FLAG_HELD_BACK = 1 << 0

_NO_STR = 0xFFFF_FFFF

_HDR_STRUCT = struct.Struct('<8sHHBBHQQI')
_HDR_PREFIX = struct.Struct('<8sHHBBHQQ')
_ENTRY_STRUCT = struct.Struct('<BBHHHIIQQQQIII')
_FTR_STRUCT = struct.Struct('<QIIIIHHI8s')
_FTR_PREFIX = struct.Struct('<QIIIIHH')
_U32_STRUCT = struct.Struct('<I')

_TMP_SEQ = 0
_TMP_LOCK = threading.Lock()


class PackFormatError(Exception):
    """Corrupt, truncated, or incompatible `.pvpack` file."""


class EntryKind(enum.IntEnum):
    ARTIFACT = 1
    PROFILE = 2
    ENTRY_STUBS = 3
    LL_STUB = 4


class Codec(enum.IntEnum):
    RAW = 0
    ZSTD = 1
    ZLIB = 2


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ParsedPackName:
    filename: str
    arch: str
    epoch: str
    level: int
    pack_id: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class PackEntryMeta:
    kind: int
    key: bytes = dc.field() | dc.field_options(repr_fn='short')
    subkey: bytes = dc.field() | dc.field_options(repr_fn='short')
    flags: int
    codec: int
    source_relpath: str
    source_mtime_ns: int
    source_size: int
    qualname: str
    payload_off: int
    payload_len: int
    raw_len: int
    payload_crc: int
    cpu_caps: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class PackWriteItem:
    kind: int
    key: bytes = dc.field() | dc.field_options(repr_fn='short')
    subkey: bytes = dc.field() | dc.field_options(repr_fn='short')
    raw_bytes: bytes = dc.field() | dc.field_options(repr_fn='short')
    flags: int = 0
    source_relpath: str = ''
    source_mtime_ns: int = 0
    source_size: int = 0
    qualname: str = ''
    cpu_caps: int = 0
    # Optional pre-compressed payload for zero-recompress streaming during compaction.
    precompressed_bytes: bytes | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    precompressed_codec: int = 0
    precompressed_crc: int = 0
    precompressed_raw_len: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class PackHeader:
    format_ver: int
    pack_flags: int
    arch: str
    epoch: str
    created_ns: int
    entry_count: int
    file_size: int
    cpu_caps: int = 0


##
# Filenames


def pack_filename(arch: str, epoch: str, level: int, pack_id: str | None = None) -> str:
    pid = pack_id if pack_id is not None else uuid.uuid7().hex
    return f'p-{arch}-{epoch}-L{level}-{pid}{PACK_EXT}'


def parse_pack_filename(name: str) -> ParsedPackName | None:
    if not name.startswith('p-') or not name.endswith(PACK_EXT):
        return None
    body = name[2:-len(PACK_EXT)]
    arch, sep1, rest = body.partition('-')
    if not sep1 or not arch:
        return None
    epoch_and_lvl, sep2, pack_id = rest.rpartition('-')
    if not sep2 or len(pack_id) < 8:
        return None
    epoch, sep3, lvl_str = epoch_and_lvl.rpartition('-L')
    if not sep3 or not epoch or not lvl_str.isdigit():
        return None
    return ParsedPackName(
        filename=name,
        arch=arch,
        epoch=epoch,
        level=int(lvl_str),
        pack_id=pack_id,
    )


def pack_sort_key(parsed: ParsedPackName) -> tuple[int, str]:
    """
    Ordering key for pack precedence: `L0` before `L1` (ascending level), then newest `pack_id` first.
    Sort with `key=lambda p: (p.level,)` ascending and `pack_id` descending.
    """

    return (parsed.level, parsed.pack_id)


def sort_packs_newest_first(packs: ta.Sequence[ParsedPackName]) -> list[ParsedPackName]:
    """Sort parsed pack names in lookup precedence order: L0 newest-first, then L1 newest-first."""

    by_id_desc = sorted(packs, key=lambda p: p.pack_id, reverse=True)
    by_id_desc.sort(key=lambda p: p.level)
    return by_id_desc


##
# Compression helpers


def _compress_bytes(raw: bytes, *, compress: bool, min_size: int = 128) -> tuple[bytes, int]:
    if compress and len(raw) > min_size:
        z = _zstd.compress(raw, level=3)
        if len(z) < len(raw):
            return z, int(Codec.ZSTD)
    return raw, int(Codec.RAW)


def _decompress_bytes(stored: bytes, codec: int, expected_raw_len: int) -> bytes:
    if codec == Codec.RAW:
        out = stored
    elif codec == Codec.ZSTD:
        try:
            out = _zstd.decompress(stored)
        except Exception as e:  # noqa: BLE001
            raise PackFormatError(f'zstd decompress error: {e}') from e
    elif codec == Codec.ZLIB:
        try:
            out = zlib.decompress(stored)
        except zlib.error as e:
            raise PackFormatError(f'zlib decompress error: {e}') from e
    else:
        raise PackFormatError(f'unknown codec {codec}')
    if len(out) != expected_raw_len:
        raise PackFormatError(f'decompressed length mismatch: {len(out)} != {expected_raw_len}')
    return out


def _next_tmp_seq() -> int:
    global _TMP_SEQ  # noqa: PLW0603
    with _TMP_LOCK:
        _TMP_SEQ += 1
        return _TMP_SEQ


##
# Writer


def _encode_index(entries: ta.Sequence[PackEntryMeta], *, compress: bool) -> tuple[bytes, int, int, int]:
    str_to_id: dict[str, int] = {}
    strings: list[bytes] = []

    def intern(s: str) -> int:
        if not s:
            return _NO_STR
        sid = str_to_id.get(s)
        if sid is None:
            sid = len(strings)
            str_to_id[s] = sid
            strings.append(s.encode('utf-8', 'surrogatepass'))
        return sid

    # Build string table + entry records.
    rec_buf = bytearray()
    for e in entries:
        src_id = intern(e.source_relpath)
        qual_id = intern(e.qualname)
        rec_buf += _ENTRY_STRUCT.pack(
            e.kind,
            e.codec,
            e.flags,
            len(e.key),
            len(e.subkey),
            src_id,
            qual_id,
            e.source_mtime_ns,
            e.source_size,
            e.cpu_caps,
            e.payload_off,
            e.payload_len,
            e.raw_len,
            e.payload_crc,
        )
        rec_buf += e.key
        rec_buf += e.subkey

    raw_buf = bytearray()
    raw_buf += _U32_STRUCT.pack(len(strings))
    for sb in strings:
        raw_buf += _U32_STRUCT.pack(len(sb))
        raw_buf += sb
    raw_buf += rec_buf

    raw_bytes = bytes(raw_buf)
    stored, codec = _compress_bytes(raw_bytes, compress=compress, min_size=256)
    crc = zlib.crc32(stored) & 0xFFFF_FFFF
    return stored, codec, len(raw_bytes), crc


def encode_pack_bytes(
        *,
        arch: str,
        epoch: str,
        level: int,
        items: ta.Sequence[PackWriteItem],
        compress: bool = True,
        created_ns: int | None = None,
        pack_flags: int = 0,
) -> bytes:
    """Serialize `items` into a complete immutable `.pvpack` byte image."""

    arch_b = arch.encode('utf-8')
    epoch_b = epoch.encode('utf-8')
    if len(arch_b) > 255 or len(epoch_b) > 255:
        raise ValueError('arch and epoch must be <= 255 UTF-8 bytes')

    eff_flags = pack_flags | (PACK_FLAG_COMPACTED if level >= 1 else 0)
    ts = created_ns if created_ns is not None else time.time_ns()

    # Header `cpu_caps` stores the bitwise AND of all entries' required capability bits: if any bit set here is
    # missing from a host CPU, EVERY entry in the pack is guaranteed incompatible so readers can skip it in O(1).
    if items:
        pack_min_caps = items[0].cpu_caps
        for it in items[1:]:
            pack_min_caps &= it.cpu_caps
    else:
        pack_min_caps = 0

    hdr_prefix = _HDR_PREFIX.pack(
        PACK_MAGIC,
        CACHE_FORMAT_VERSION,
        eff_flags,
        len(arch_b),
        len(epoch_b),
        0,
        ts,
        pack_min_caps,
    )
    hdr_crc = zlib.crc32(hdr_prefix + arch_b + epoch_b) & 0xFFFF_FFFF

    buf = bytearray()
    buf += _HDR_STRUCT.pack(
        PACK_MAGIC,
        CACHE_FORMAT_VERSION,
        eff_flags,
        len(arch_b),
        len(epoch_b),
        0,
        ts,
        pack_min_caps,
        hdr_crc,
    )
    buf += arch_b
    buf += epoch_b

    sorted_items = sorted(items, key=lambda it: (it.kind, it.key, it.subkey))
    metas: list[PackEntryMeta] = []
    for it in sorted_items:
        off = len(buf)
        if it.precompressed_bytes is not None:
            stored = it.precompressed_bytes
            codec = it.precompressed_codec
            crc = it.precompressed_crc
            raw_len = it.precompressed_raw_len
        else:
            stored, codec = _compress_bytes(it.raw_bytes, compress=compress)
            crc = zlib.crc32(stored) & 0xFFFF_FFFF
            raw_len = len(it.raw_bytes)

        buf += stored
        metas.append(PackEntryMeta(
            kind=int(it.kind),
            key=it.key,
            subkey=it.subkey,
            flags=it.flags,
            codec=codec,
            source_relpath=it.source_relpath,
            source_mtime_ns=it.source_mtime_ns,
            source_size=it.source_size,
            qualname=it.qualname,
            payload_off=off,
            payload_len=len(stored),
            raw_len=raw_len,
            payload_crc=crc,
            cpu_caps=it.cpu_caps,
        ))

    index_offset = len(buf)
    idx_stored, idx_codec, idx_raw_len, idx_crc = _encode_index(metas, compress=compress)
    buf += idx_stored

    ftr_prefix = _FTR_PREFIX.pack(
        index_offset,
        len(idx_stored),
        idx_raw_len,
        idx_crc,
        len(metas),
        idx_codec,
        CACHE_FORMAT_VERSION,
    )
    ftr_crc = zlib.crc32(ftr_prefix) & 0xFFFF_FFFF
    buf += _FTR_STRUCT.pack(
        index_offset,
        len(idx_stored),
        idx_raw_len,
        idx_crc,
        len(metas),
        idx_codec,
        CACHE_FORMAT_VERSION,
        ftr_crc,
        PACK_MAGIC,
    )
    return bytes(buf)


def write_pack(
        dest_dir: str,
        *,
        arch: str,
        epoch: str,
        level: int,
        items: ta.Sequence[PackWriteItem],
        compress: bool = True,
        fsync: bool = False,
        pack_id: str | None = None,
        created_ns: int | None = None,
        pack_flags: int = 0,
) -> str:
    """Atomically write a new `.pvpack` file in `dest_dir` via temp file + `os.replace`."""

    os.makedirs(dest_dir, exist_ok=True)
    data = encode_pack_bytes(
        arch=arch,
        epoch=epoch,
        level=level,
        items=items,
        compress=compress,
        created_ns=created_ns,
        pack_flags=pack_flags,
    )
    final_name = pack_filename(arch, epoch, level, pack_id=pack_id)
    dest = os.path.join(dest_dir, final_name)
    tmp = os.path.join(dest_dir, f'.tmp.{os.getpid()}.{threading.get_ident()}.{_next_tmp_seq()}{PACK_EXT}')
    try:
        # Use raw `os.open`/`os.write` so background vault saves never trip a patched `builtins.open`.
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o666)
        try:
            view = memoryview(data)
            written = 0
            total = len(view)
            while written < total:
                n = os.write(fd, view[written:])
                if n <= 0:
                    raise OSError('short write while writing pack file')
                written += n
            if fsync:
                os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return dest


##
# Thread-safe `os.pread` Reader


def _pread_exact(fd: int, size: int, offset: int) -> bytes:
    if size == 0:
        return b''
    chunks: list[bytes] = []
    remaining = size
    pos = offset
    while remaining > 0:
        chunk = os.pread(fd, remaining, pos)
        if not chunk:
            raise PackFormatError(f'unexpected EOF at offset {pos}')
        chunks.append(chunk)
        remaining -= len(chunk)
        pos += len(chunk)
    return chunks[0] if len(chunks) == 1 else b''.join(chunks)


def _decode_index(raw: bytes, entry_count: int, payload_limit: int) -> tuple[PackEntryMeta, ...]:
    mv = memoryview(raw)
    n = len(raw)
    if n < 4:
        raise PackFormatError('truncated index string table')
    (n_strings,) = _U32_STRUCT.unpack_from(mv, 0)
    pos = 4
    strings: list[str] = []
    for _ in range(n_strings):
        if pos + 4 > n:
            raise PackFormatError('truncated string length in index')
        (slen,) = _U32_STRUCT.unpack_from(mv, pos)
        pos += 4
        if pos + slen > n:
            raise PackFormatError('truncated string bytes in index')
        strings.append(bytes(mv[pos:pos + slen]).decode('utf-8', 'surrogatepass'))
        pos += slen

    entries: list[PackEntryMeta] = []
    esize = _ENTRY_STRUCT.size
    for _ in range(entry_count):
        if pos + esize > n:
            raise PackFormatError('truncated entry record in index')
        (
            kind,
            codec,
            flags,
            key_len,
            subkey_len,
            src_id,
            qual_id,
            src_mtime_ns,
            src_size,
            cpu_caps,
            payload_off,
            payload_len,
            raw_len,
            payload_crc,
        ) = _ENTRY_STRUCT.unpack_from(mv, pos)
        pos += esize
        if pos + key_len + subkey_len > n:
            raise PackFormatError('truncated entry key/subkey in index')
        key = bytes(mv[pos:pos + key_len])
        pos += key_len
        subkey = bytes(mv[pos:pos + subkey_len])
        pos += subkey_len

        if src_id == _NO_STR:
            src_rel = ''
        elif src_id < n_strings:
            src_rel = strings[src_id]
        else:
            raise PackFormatError(f'bad source_str_id {src_id}')

        if qual_id == _NO_STR:
            qual = ''
        elif qual_id < n_strings:
            qual = strings[qual_id]
        else:
            raise PackFormatError(f'bad qual_str_id {qual_id}')

        if payload_off < _HDR_STRUCT.size or payload_off + payload_len > payload_limit:
            raise PackFormatError('entry payload out of pack bounds')

        entries.append(PackEntryMeta(
            kind=kind,
            key=key,
            subkey=subkey,
            flags=flags,
            codec=codec,
            source_relpath=src_rel,
            source_mtime_ns=src_mtime_ns,
            source_size=src_size,
            qualname=qual,
            payload_off=payload_off,
            payload_len=payload_len,
            raw_len=raw_len,
            payload_crc=payload_crc,
            cpu_caps=cpu_caps,
        ))

    if pos != n:
        raise PackFormatError('trailing bytes in pack index')
    return tuple(entries)


class PackReader:
    """
    Read-only handle to one immutable `.pvpack` file.

    Keeps one open fd shared across threads using stateless `os.pread` with a lightweight refcount so `close()` waits
    for any in-flight read without racing into `EBADF`.
    """

    def __init__(self, path: str, *, parsed: ParsedPackName | None = None) -> None:
        super().__init__()

        self._path = path
        self._parsed = parsed if parsed is not None else parse_pack_filename(os.path.basename(path))
        self._fd_lock = threading.Lock()
        self._fd: int = -1
        self._in_flight = 0
        self._closing = False

        fd = os.open(path, os.O_RDONLY)
        try:
            st = os.fstat(fd)
            fsize = st.st_size
            if fsize < _HDR_STRUCT.size + _FTR_STRUCT.size:
                raise PackFormatError('packfile too small')

            ftr_raw = _pread_exact(fd, _FTR_STRUCT.size, fsize - _FTR_STRUCT.size)
            (
                index_offset,
                index_len,
                index_raw_len,
                index_crc,
                entry_count,
                index_codec,
                ftr_ver,
                ftr_crc,
                ftr_magic,
            ) = _FTR_STRUCT.unpack(ftr_raw)
            if ftr_magic != PACK_MAGIC:
                raise PackFormatError('bad footer magic')
            if ftr_ver != CACHE_FORMAT_VERSION:
                raise PackFormatError(f'unsupported pack format version {ftr_ver}')
            if (zlib.crc32(ftr_raw[:_FTR_PREFIX.size]) & 0xFFFF_FFFF) != ftr_crc:
                raise PackFormatError('footer CRC32 mismatch')
            if index_offset < _HDR_STRUCT.size or index_offset + index_len != fsize - _FTR_STRUCT.size:
                raise PackFormatError('bad index bounds')

            hdr_raw = _pread_exact(fd, _HDR_STRUCT.size, 0)
            (
                hdr_magic,
                hdr_ver,
                pack_flags,
                arch_len,
                epoch_len,
                _reserved,
                created_ns,
                pack_cpu_caps,
                hdr_crc,
            ) = _HDR_STRUCT.unpack(hdr_raw)
            if hdr_magic != PACK_MAGIC:
                raise PackFormatError('bad header magic')
            if hdr_ver != CACHE_FORMAT_VERSION:
                raise PackFormatError(f'unsupported header format version {hdr_ver}')
            meta_end = _HDR_STRUCT.size + arch_len + epoch_len
            if meta_end > index_offset:
                raise PackFormatError('header meta overflows payload region')
            meta_raw = _pread_exact(fd, arch_len + epoch_len, _HDR_STRUCT.size)
            if (zlib.crc32(hdr_raw[:_HDR_PREFIX.size] + meta_raw) & 0xFFFF_FFFF) != hdr_crc:
                raise PackFormatError('header CRC32 mismatch')
            try:
                arch = meta_raw[:arch_len].decode('utf-8')
                epoch = meta_raw[arch_len:].decode('utf-8')
            except UnicodeDecodeError as exc:
                raise PackFormatError(f'invalid UTF-8 in pack header metadata: {exc}') from exc

            idx_stored = _pread_exact(fd, index_len, index_offset)
            if (zlib.crc32(idx_stored) & 0xFFFF_FFFF) != index_crc:
                raise PackFormatError('index CRC32 mismatch')
            idx_raw = _decompress_bytes(idx_stored, index_codec, index_raw_len)
            entries = _decode_index(idx_raw, entry_count, index_offset)
        except BaseException:
            os.close(fd)
            raise

        self._fd = fd
        self._header = PackHeader(
            format_ver=hdr_ver,
            pack_flags=pack_flags,
            arch=arch,
            epoch=epoch,
            created_ns=created_ns,
            entry_count=entry_count,
            file_size=fsize,
            cpu_caps=pack_cpu_caps,
        )
        self._entries = entries
        by_key: dict[tuple[int, bytes], list[PackEntryMeta]] = {}
        for e in entries:
            k = (e.kind, e.key)
            lst = by_key.get(k)
            if lst is None:
                by_key[k] = [e]
            else:
                lst.append(e)
        self._by_key: dict[tuple[int, bytes], tuple[PackEntryMeta, ...]] = {
            k: tuple(v) for k, v in by_key.items()
        }

    @property
    def path(self) -> str:
        return self._path

    @property
    def parsed(self) -> ParsedPackName | None:
        return self._parsed

    @property
    def header(self) -> PackHeader:
        return self._header

    @property
    def entries(self) -> tuple[PackEntryMeta, ...]:
        return self._entries

    def lookup(self, kind: int, key: bytes) -> tuple[PackEntryMeta, ...]:
        return self._by_key.get((kind, key), ())

    def has_key(self, kind: int, key: bytes) -> bool:
        return (kind, key) in self._by_key

    def keys_of_kind(self, kind: int) -> list[bytes]:
        return [k for (ek, k) in self._by_key if ek == kind]

    def _acquire_fd(self) -> int:
        with self._fd_lock:
            if self._closing or self._fd < 0:
                raise OSError('pack reader is closed')
            self._in_flight += 1
            return self._fd

    def _release_fd(self) -> None:
        close_fd = -1
        with self._fd_lock:
            self._in_flight -= 1
            if self._closing and self._in_flight == 0 and self._fd >= 0:
                close_fd = self._fd
                self._fd = -1
        if close_fd >= 0:
            try:
                os.close(close_fd)
            except OSError:
                pass

    def read_raw_stored(self, meta: PackEntryMeta) -> bytes:
        """Read and CRC-verify the stored (possibly compressed) payload bytes for `meta`."""

        fd = self._acquire_fd()
        try:
            stored = _pread_exact(fd, meta.payload_len, meta.payload_off)
        finally:
            self._release_fd()
        if (zlib.crc32(stored) & 0xFFFF_FFFF) != meta.payload_crc:
            raise PackFormatError('payload CRC32 mismatch')
        return stored

    def read_payload(self, meta: PackEntryMeta) -> bytes:
        """Read, CRC-verify, and decompress the raw entry bytes for `meta`."""

        stored = self.read_raw_stored(meta)
        return _decompress_bytes(stored, meta.codec, meta.raw_len)

    def close(self) -> None:
        close_fd = -1
        with self._fd_lock:
            self._closing = True
            if self._in_flight == 0 and self._fd >= 0:
                close_fd = self._fd
                self._fd = -1
        if close_fd >= 0:
            try:
                os.close(close_fd)
            except OSError:
                pass

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:  # noqa: BLE001, S110
            pass
