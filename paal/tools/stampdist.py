"""
Stamps string constants into modules inside already-built sdists and wheels.

For example, to record the git revision in every dist that ships mypkg:

    python -m stamp_dist "mypkg.__about__:__revision__=$(git rev-parse HEAD)"

Each argument is split at its first `=`, and everything after it is the new string value, taken verbatim. In every *.whl
and *.tar.gz in the dist dir that contains the module, the module-level `attr_name = None` assignment is rewritten to
assign that string instead. Only the value is replaced: the rest of the line (annotation, spacing, trailing comment) and
of the file is kept byte for byte.

An attribute that already holds the requested string is left alone, and a dist with nothing to change is not rewritten.
An attribute holding any other string is an error unless --override is given. Nothing is written unless every argument
checks out against every dist.

The archives are patched rather than repacked, so everything else in them stays as it was: member order and metadata,
and the stored bytes of every member that isn't touched. In a wheel the module's RECORD line gets its new hash and size,
and in an sdist the tar header gets its new size and checksum. Each dist is replaced atomically, by renaming a finished
temporary file over it.

Needs only the standard library.
"""
import abc
import argparse
import ast
import base64
import codecs
import csv
import dataclasses as dc
import hashlib
import io
import os.path
import posixpath
import re
import stat
import struct
import sys
import tarfile
import tempfile
import typing as ta
import zipfile
import zlib


##


class StampError(Exception):
    """A reason to refuse. These are only ever raised before any dist has been replaced."""


class StampSpecError(StampError):
    pass


class SourceError(StampError):
    pass


class SourceSyntaxError(SourceError):
    pass


class AttrNotFoundError(SourceError):
    pass


class AmbiguousAttrError(SourceError):
    pass


class UnsupportedAttrValueError(SourceError):
    pass


class AttrAlreadySetError(SourceError):
    pass


class ArchiveError(StampError):
    pass


class CorruptArchiveError(ArchiveError):
    pass


class UnsupportedArchiveError(ArchiveError):
    pass


class AmbiguousModuleError(StampError):
    pass


class UnmatchedSpecError(StampError):
    pass


class NoDistsError(StampError):
    pass


class VerificationError(StampError):
    pass


##


@dc.dataclass(frozen=True, slots=True)
class StampSpec:
    module: str
    attr: str
    value: str


def parse_stamp_spec(s: str) -> StampSpec:
    target, eq, value = s.partition('=')
    module, colon, attr = target.partition(':')

    if not (
        eq and
        colon and
        attr.isidentifier() and
        all(part.isidentifier() for part in module.split('.'))
    ):
        raise StampSpecError(f'expected module.path:attr_name=value, got {s!r}')

    return StampSpec(module=module, attr=attr, value=value)


def parse_stamp_specs(strs: ta.Sequence[str]) -> list[StampSpec]:
    specs: dict[tuple[str, str], StampSpec] = {}

    for s in strs:
        spec = parse_stamp_spec(s)
        if specs.setdefault((spec.module, spec.attr), spec) != spec:
            raise StampSpecError(f'conflicting values for {spec.module}:{spec.attr}')

    return list(specs.values())


##


def render_str_literal(value: str, *, quote: str = "'") -> str:
    """Renders a string as a single-line Python string literal delimited by the given quote character."""

    literal = repr(value)

    if (other := literal[0]) != quote:
        inner = literal[1:-1].replace('\\' + other, other).replace(quote, '\\' + quote)
        literal = quote + inner + quote

    return literal


def find_attr_literal(text: str, *, attr: str) -> ast.Constant:
    """Finds the None or single-line string literal assigned by the module's only top-level assignment to the attr."""

    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as e:
        raise SourceSyntaxError(f'cannot parse: {e}') from None

    assignments: list[ast.Assign | ast.AnnAssign | ast.AugAssign] = []
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            continue

        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if any(
            isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id == attr
            for target in targets
            for n in ast.walk(target)
        ):
            assignments.append(node)

    if not assignments:
        raise AttrNotFoundError(f'no module-level assignment to {attr}')
    if len(assignments) > 1:
        raise AmbiguousAttrError(f'{len(assignments)} module-level assignments to {attr}')

    [assignment] = assignments

    value: ast.expr | None = None
    if (
        isinstance(assignment, ast.AnnAssign) or
        (
            isinstance(assignment, ast.Assign) and
            len(assignment.targets) == 1 and
            isinstance(assignment.targets[0], ast.Name)
        )
    ):
        value = assignment.value

    if (
        not isinstance(value, ast.Constant) or
        not (value.value is None or isinstance(value.value, str)) or
        value.lineno != value.end_lineno
    ):
        raise UnsupportedAttrValueError(f'{attr} is not assigned a plain None or single-line string literal')

    return value


@dc.dataclass(frozen=True, slots=True)
class SetAttrResult:
    old_value: str | None
    src: bytes = dc.field(repr=False)


class SourceAttrSetter:
    """Replaces the None or string literal assigned to a module-level attr, leaving the source otherwise untouched."""

    def __init__(self, *, override: bool = False) -> None:
        super().__init__()

        self._override = override

    def set_attr(self, src: bytes, *, attr: str, value: str) -> SetAttrResult:
        bom = codecs.BOM_UTF8 if src.startswith(codecs.BOM_UTF8) else b''
        body = src[len(bom):]

        try:
            text = body.decode('utf-8')
        except UnicodeDecodeError:
            raise SourceSyntaxError('source is not UTF-8') from None

        node = find_attr_literal(text, attr=attr)
        old_value = ta.cast('str | None', node.value)

        if old_value == value:
            return SetAttrResult(old_value=old_value, src=src)

        if old_value is not None and not self._override:
            raise AttrAlreadySetError(f'{attr} is {old_value!r}, not None')

        # The ast module counts lines the way bytes.splitlines does, and columns in UTF-8 bytes.
        lines = body.splitlines(keepends=True)
        line = lines[node.lineno - 1]
        start = node.col_offset
        stop = ta.cast(int, node.end_col_offset)
        old_literal = line[start:stop]

        quote = '"' if old_literal.startswith(b'"') else "'"
        new_literal = render_str_literal(value, quote=quote).encode('utf-8')

        lines[node.lineno - 1] = line[:start] + new_literal + line[stop:]
        new_body = b''.join(lines)

        try:
            replaced_value = ast.literal_eval(old_literal.decode('utf-8'))
            new_value = find_attr_literal(new_body.decode('utf-8'), attr=attr).value
        except (SyntaxError, ValueError, SourceError) as e:
            raise VerificationError(f'editing {attr} did not round-trip: {e}') from None

        if replaced_value != old_value or new_value != value:
            raise VerificationError(f'editing {attr} did not round-trip')

        return SetAttrResult(old_value=old_value, src=bom + new_body)


##


class Archive:
    """A dist file whose members can be replaced without otherwise altering it."""

    @property
    @abc.abstractmethod
    def names(self) -> ta.Sequence[str]:
        raise NotImplementedError

    @abc.abstractmethod
    def read(self, name: str) -> bytes:
        raise NotImplementedError

    @abc.abstractmethod
    def find_module_files(self, module: str) -> list[str]:
        raise NotImplementedError

    @abc.abstractmethod
    def complete_changes(self, changes: ta.Mapping[str, bytes]) -> dict[str, bytes]:
        """Returns the changes along with any that they entail to the archive's own bookkeeping."""

        raise NotImplementedError

    @abc.abstractmethod
    def rebuild(self, changes: ta.Mapping[str, bytes]) -> bytes:
        """Returns the archive with the given members' contents replaced and all else as it was."""

        raise NotImplementedError


def get_module_file_names(module: str) -> tuple[str, str]:
    """Returns the import-root-relative archive paths a module may be at: as a plain module, and as a package."""

    path = posixpath.join(*module.split('.'))
    return (path + '.py', posixpath.join(path, '__init__.py'))


##


_ZIP_LOCAL_HEADER = struct.Struct('<4s2B4HL2L2H')
_ZIP_LOCAL_FLAGS = 3
_ZIP_LOCAL_METHOD = 4
_ZIP_LOCAL_CRC_AND_SIZES = slice(7, 10)
_ZIP_LOCAL_VARIABLE_LENS = slice(10, 12)

_ZIP_CENTRAL_HEADER = struct.Struct('<4s4B4HL2L5H2L')
_ZIP_CENTRAL_FLAGS = 5
_ZIP_CENTRAL_CRC_AND_SIZES = slice(9, 12)
_ZIP_CENTRAL_VARIABLE_LENS = slice(12, 15)
_ZIP_CENTRAL_LOCAL_OFFSET = 18

_ZIP_END_RECORD = struct.Struct('<4s4H2LH')
_ZIP_END_SIGNATURE = b'PK\x05\x06'
_ZIP_END_CENTRAL_OFFSET = 6

_ZIP_DATA_DESCRIPTOR_FLAG = 0x08

# In a size or offset field this means the real value is in a zip64 extra record, which also repeats the sizes.
_ZIP64_SENTINEL = 0xFFFFFFFF
_ZIP64_EXTRA_TAG = 1

_UNSUPPORTED_ZIP_LAYOUT_MESSAGE = 'unsupported zip layout (zip64, multi-disk, or data before the archive)'

_WHEEL_LIB_PREFIX_PAT = re.compile(r'^[^/]+\.data/(?:purelib|platlib)/')
_WHEEL_RECORD_PAT = re.compile(r'[^/]+\.dist-info/RECORD')


@dc.dataclass(frozen=True, slots=True)
class _ZipEntry:
    name: str
    central_fields: tuple[ta.Any, ...]
    # The name, extra field and comment, as stored.
    central_variable: bytes = dc.field(repr=False)

    @property
    def local_offset(self) -> int:
        return ta.cast(int, self.central_fields[_ZIP_CENTRAL_LOCAL_OFFSET])


@dc.dataclass(frozen=True, slots=True)
class _RepackedZipMember:
    local_record: bytes = dc.field(repr=False)
    crc: int
    compressed_size: int
    size: int


def _has_zip64_extra(extra: bytes) -> bool:
    pos = 0
    while pos + 4 <= len(extra):
        tag, size = struct.unpack_from('<HH', extra, pos)
        if tag == _ZIP64_EXTRA_TAG:
            return True
        pos += 4 + size

    return False


def update_wheel_record(record: bytes, changes: ta.Mapping[str, bytes]) -> bytes:
    """Brings the hash and size on each changed file's line up to date, keeping the lines otherwise as they were."""

    lines = record.splitlines(keepends=True)
    updated: set[str] = set()

    for i, line in enumerate(lines):
        row_bytes = line.rstrip(b'\r\n')
        row = next(csv.reader([row_bytes.decode('utf-8')]), None)
        if not row or (path := row[0]) not in changes:
            continue

        data = changes[path]

        algorithm, eq, _ = row[1].partition('=') if len(row) == 3 else ('', '', '')
        try:
            digest = hashlib.new(algorithm, data).digest() if eq else None
        except ValueError:
            digest = None
        if digest is None:
            raise UnsupportedArchiveError(f'RECORD: cannot update the entry for {path}')

        # The hash and size are the last two fields, so whatever precedes and follows them is kept verbatim.
        head = row_bytes.rsplit(b',', 2)[0]
        eol = line[len(row_bytes):]
        encoded_digest = base64.urlsafe_b64encode(digest).rstrip(b'=')
        lines[i] = b'%s,%s=%s,%d%s' % (head, algorithm.encode('ascii'), encoded_digest, len(data), eol)

        updated.add(path)

    if (missing := sorted(set(changes) - updated)):
        raise UnsupportedArchiveError(f'not listed in RECORD: {", ".join(missing)}')

    return b''.join(lines)


class WheelArchive(Archive):
    """A wheel, altered by patching the zip file's bytes."""

    def __init__(self, blob: bytes) -> None:
        super().__init__()

        self._blob = blob

        try:
            self._zip_file = zipfile.ZipFile(io.BytesIO(blob))
        except zipfile.BadZipFile as e:
            raise CorruptArchiveError(f'bad zip file: {e}') from None

        self._names = [info.filename for info in self._zip_file.infolist()]

        self._end_offset = len(blob) - len(self._zip_file.comment) - _ZIP_END_RECORD.size
        self._entries = self._read_central_directory()

        self._local_offsets = sorted(entry.local_offset for entry in self._entries)
        if len(set(self._local_offsets)) != len(self._local_offsets):
            raise UnsupportedArchiveError(_UNSUPPORTED_ZIP_LAYOUT_MESSAGE)

    def _read_central_directory(self) -> list[_ZipEntry]:
        """Reads the central directory raw, so that it can be written back as it was."""

        blob = self._blob
        end_offset = self._end_offset

        if end_offset < 0 or not blob.startswith(_ZIP_END_SIGNATURE, end_offset):
            raise UnsupportedArchiveError(_UNSUPPORTED_ZIP_LAYOUT_MESSAGE)

        _, disk, central_disk, count_here, count, central_size, pos, _ = _ZIP_END_RECORD.unpack_from(blob, end_offset)
        infos = self._zip_file.infolist()
        if (
            disk or
            central_disk or
            count_here != count or
            count != len(infos) or
            pos + central_size != end_offset
        ):
            raise UnsupportedArchiveError(_UNSUPPORTED_ZIP_LAYOUT_MESSAGE)

        entries: list[_ZipEntry] = []
        for info in infos:
            fields = _ZIP_CENTRAL_HEADER.unpack_from(blob, pos)
            pos += _ZIP_CENTRAL_HEADER.size

            variable = blob[pos:pos + sum(fields[_ZIP_CENTRAL_VARIABLE_LENS])]
            pos += len(variable)

            _, compressed_size, size = fields[_ZIP_CENTRAL_CRC_AND_SIZES]
            local_offset = fields[_ZIP_CENTRAL_LOCAL_OFFSET]
            if (
                local_offset != info.header_offset or
                _ZIP64_SENTINEL in (compressed_size, size, local_offset)
            ):
                raise UnsupportedArchiveError(_UNSUPPORTED_ZIP_LAYOUT_MESSAGE)

            entries.append(_ZipEntry(
                name=info.filename,
                central_fields=fields,
                central_variable=variable,
            ))

        if pos != end_offset:
            raise UnsupportedArchiveError(_UNSUPPORTED_ZIP_LAYOUT_MESSAGE)

        return entries

    def _repack_member(self, entry: _ZipEntry, data: bytes) -> _RepackedZipMember:
        blob = self._blob

        fields = list(_ZIP_LOCAL_HEADER.unpack_from(blob, entry.local_offset))
        method = fields[_ZIP_LOCAL_METHOD]
        _, compressed_size, size = fields[_ZIP_LOCAL_CRC_AND_SIZES]
        name_len, extra_len = fields[_ZIP_LOCAL_VARIABLE_LENS]

        variable_offset = entry.local_offset + _ZIP_LOCAL_HEADER.size
        variable = blob[variable_offset:variable_offset + name_len + extra_len]

        if _ZIP64_SENTINEL in (compressed_size, size) or _has_zip64_extra(variable[name_len:]):
            raise UnsupportedArchiveError(f'{entry.name}: unsupported zip entry (zip64)')

        packed: bytes
        if method == zipfile.ZIP_STORED:
            packed = data
        elif method == zipfile.ZIP_DEFLATED:
            deflater = zlib.compressobj(wbits=-zlib.MAX_WBITS)
            packed = deflater.compress(data) + deflater.flush()
        else:
            raise UnsupportedArchiveError(f'{entry.name}: unsupported zip entry (compression method {method})')

        crc = zlib.crc32(data)

        # The sizes are written into the header, so any data descriptor that followed the old data is dropped.
        fields[_ZIP_LOCAL_FLAGS] &= ~_ZIP_DATA_DESCRIPTOR_FLAG
        fields[_ZIP_LOCAL_CRC_AND_SIZES] = (crc, len(packed), len(data))

        return _RepackedZipMember(
            local_record=_ZIP_LOCAL_HEADER.pack(*fields) + variable + packed,
            crc=crc,
            compressed_size=len(packed),
            size=len(data),
        )

    @property
    def names(self) -> ta.Sequence[str]:
        return self._names

    def read(self, name: str) -> bytes:
        try:
            return self._zip_file.read(name)
        except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError) as e:
            raise CorruptArchiveError(f'{name}: {e}') from None

    def find_module_files(self, module: str) -> list[str]:
        file_names = get_module_file_names(module)
        return [name for name in self._names if _WHEEL_LIB_PREFIX_PAT.sub('', name) in file_names]

    def complete_changes(self, changes: ta.Mapping[str, bytes]) -> dict[str, bytes]:
        record_names = [name for name in self._names if _WHEEL_RECORD_PAT.fullmatch(name)]
        if len(record_names) != 1:
            raise UnsupportedArchiveError(f'expected one .dist-info/RECORD, found {len(record_names)}')
        [record_name] = record_names

        if any(name.startswith(record_name + '.') for name in self._names):
            raise UnsupportedArchiveError('wheel is signed (RECORD.jws or RECORD.p7s), and stamping would break that')

        return {
            **changes,
            record_name: update_wheel_record(self.read(record_name), changes),
        }

    def rebuild(self, changes: ta.Mapping[str, bytes]) -> bytes:
        blob = self._blob
        end_fields = list(_ZIP_END_RECORD.unpack_from(blob, self._end_offset))

        # Each member's local record runs up to the next one, or for the last one up to the central directory.
        stops = dict(zip(self._local_offsets, [*self._local_offsets[1:], end_fields[_ZIP_END_CENTRAL_OFFSET]]))
        entries_by_offset = {entry.local_offset: entry for entry in self._entries}

        out = bytearray(blob[:self._local_offsets[0]] if self._local_offsets else b'')
        central_fields_by_offset: dict[int, list[ta.Any]] = {}

        for offset in self._local_offsets:
            entry = entries_by_offset[offset]
            central_fields = list(entry.central_fields)
            central_fields[_ZIP_CENTRAL_LOCAL_OFFSET] = len(out)

            if entry.name in changes:
                repacked = self._repack_member(entry, changes[entry.name])
                central_fields[_ZIP_CENTRAL_FLAGS] &= ~_ZIP_DATA_DESCRIPTOR_FLAG
                central_fields[_ZIP_CENTRAL_CRC_AND_SIZES] = (repacked.crc, repacked.compressed_size, repacked.size)
                out += repacked.local_record

            else:
                out += blob[offset:stops[offset]]

            central_fields_by_offset[offset] = central_fields

        end_fields[_ZIP_END_CENTRAL_OFFSET] = len(out)

        for entry in self._entries:
            out += _ZIP_CENTRAL_HEADER.pack(*central_fields_by_offset[entry.local_offset])
            out += entry.central_variable

        out += _ZIP_END_RECORD.pack(*end_fields)
        out += blob[self._end_offset + _ZIP_END_RECORD.size:]

        return bytes(out)


##


_GZIP_MAGIC = b'\x1f\x8b\x08'
_GZIP_MIN_SIZE = 18
_GZIP_FLAGS_OFFSET = 3
_GZIP_XFL_OFFSET = 8
_GZIP_FIXED_HEADER_SIZE = 10

_GZIP_FHCRC = 0x02
_GZIP_FEXTRA = 0x04
_GZIP_FNAME = 0x08
_GZIP_FCOMMENT = 0x10

# The header's XFL byte records whether the best or the fastest compression was used.
_GZIP_LEVELS_BY_XFL: ta.Mapping[int, int] = frozendict({2: 9, 4: 1})
_GZIP_DEFAULT_LEVEL = 6

_TAR_BLOCK_SIZE = 512
_TAR_RECORD_SIZE = 20 * _TAR_BLOCK_SIZE  # Tar writers conventionally pad the file to a multiple of this.
_TAR_END_SIZE = 2 * _TAR_BLOCK_SIZE  # A tar file ends with two zero blocks.

_TAR_SIZE_FIELD = slice(124, 136)
_TAR_SIZE_LAYOUTS: ta.Sequence[bytes] = (b'%011o\0', b'%011o ', b'%012o')

_TAR_CHECKSUM_FIELD = slice(148, 156)
_TAR_CHECKSUM_LAYOUTS: ta.Sequence[bytes] = (b'%06o\0 ', b'%07o\0', b'%06o \0', b'%07o ')


@dc.dataclass(frozen=True, slots=True)
class _GzipFile:
    # Kept verbatim, through any extra field, name, comment and header checksum.
    header: bytes = dc.field(repr=False)
    payload: bytes = dc.field(repr=False)


def _make_gzip_trailer(payload: bytes) -> bytes:
    return struct.pack('<LL', zlib.crc32(payload), len(payload) & 0xFFFFFFFF)


def _read_gzip_file(blob: bytes) -> _GzipFile:
    if len(blob) < _GZIP_MIN_SIZE or not blob.startswith(_GZIP_MAGIC):
        raise CorruptArchiveError('bad gzip file: not a gzip file')

    flags = blob[_GZIP_FLAGS_OFFSET]
    pos = _GZIP_FIXED_HEADER_SIZE

    try:
        if flags & _GZIP_FEXTRA:
            pos += 2 + int.from_bytes(blob[pos:pos + 2], 'little')
        for flag in (_GZIP_FNAME, _GZIP_FCOMMENT):
            if flags & flag:
                pos = blob.index(b'\0', pos) + 1
        if flags & _GZIP_FHCRC:
            pos += 2

        inflater = zlib.decompressobj(-zlib.MAX_WBITS)
        payload = inflater.decompress(blob[pos:]) + inflater.flush()

    except (ValueError, zlib.error) as e:
        raise CorruptArchiveError(f'bad gzip file: {e}') from None

    if not inflater.eof or inflater.unused_data != _make_gzip_trailer(payload):
        raise CorruptArchiveError('bad gzip file: truncated, corrupt, or has more than one member')

    return _GzipFile(header=blob[:pos], payload=payload)


def _write_gzip_file(gzip_file: _GzipFile) -> bytes:
    level = _GZIP_LEVELS_BY_XFL.get(gzip_file.header[_GZIP_XFL_OFFSET], _GZIP_DEFAULT_LEVEL)
    deflater = zlib.compressobj(level=level, wbits=-zlib.MAX_WBITS)

    return b''.join([
        gzip_file.header,
        deflater.compress(gzip_file.payload),
        deflater.flush(),
        _make_gzip_trailer(gzip_file.payload),
    ])


def _round_up_to_tar_blocks(size: int) -> int:
    return size + -size % _TAR_BLOCK_SIZE


def _rerender_tar_field(
        field: bytes,
        *,
        old: int,
        new: int,
        layouts: ta.Sequence[bytes],
) -> bytes:
    """Renders the new value of an octal tar header field in the layout that its old value was written in."""

    for layout in layouts:
        if layout % old == field:
            return layout % new

    raise UnsupportedArchiveError('unsupported tar header layout')


class SdistArchive(Archive):
    """An sdist, altered by patching the tar stream's bytes and compressing it again."""

    def __init__(self, blob: bytes) -> None:
        super().__init__()

        self._gzip_file = _read_gzip_file(blob)
        self._tar = self._gzip_file.payload

        try:
            with tarfile.open(fileobj=io.BytesIO(self._tar), mode='r:') as tar_file:
                members = tar_file.getmembers()
        except tarfile.TarError as e:
            raise CorruptArchiveError(f'bad tar file: {e}') from None

        self._names = [member.name for member in members]
        self._files = {member.name: member for member in members if member.isreg()}

        # Everything after the last member should be the archive's zero-filled trailer.
        self._members_end = max(
            (
                member.offset_data + (_round_up_to_tar_blocks(member.size) if member.isreg() else 0)
                for member in members
            ),
            default=0,
        )
        if self._tar[self._members_end:].strip(b'\0'):
            raise UnsupportedArchiveError('unsupported tar layout (data after the last member)')

    def _rebuild_header(self, member: tarfile.TarInfo, *, new_size: int) -> bytes:
        if 'size' in member.pax_headers:
            # This would override the header's size field, which is the only one updated here.
            raise UnsupportedArchiveError('unsupported tar header layout')

        # The member's own header block is the one right before its data, after any extended headers.
        header = bytearray(self._tar[member.offset_data - _TAR_BLOCK_SIZE:member.offset_data])

        # The checksum is summed with its own field blanked.
        old_checksum_field = bytes(header[_TAR_CHECKSUM_FIELD])
        header[_TAR_CHECKSUM_FIELD] = b' ' * len(old_checksum_field)
        old_checksum = sum(header)

        header[_TAR_SIZE_FIELD] = _rerender_tar_field(
            bytes(header[_TAR_SIZE_FIELD]),
            old=member.size,
            new=new_size,
            layouts=_TAR_SIZE_LAYOUTS,
        )
        header[_TAR_CHECKSUM_FIELD] = _rerender_tar_field(
            old_checksum_field,
            old=old_checksum,
            new=sum(header),
            layouts=_TAR_CHECKSUM_LAYOUTS,
        )

        return bytes(header)

    @property
    def names(self) -> ta.Sequence[str]:
        return self._names

    def read(self, name: str) -> bytes:
        if (member := self._files.get(name)) is None:
            # Directories, links and the like have no contents.
            return b''

        return self._tar[member.offset_data:member.offset_data + member.size]

    def find_module_files(self, module: str) -> list[str]:
        # An sdist does not say where its import root is, so the module is accepted under any directory (the top level,
        # src/, ...) that is not itself a package.
        found: list[str] = []
        for name in self._files:
            for file_name in get_module_file_names(module):
                if not name.endswith('/' + file_name):
                    continue

                root = name[:-len(file_name)]
                if root + '__init__.py' not in self._files:
                    found.append(name)

        return found

    def complete_changes(self, changes: ta.Mapping[str, bytes]) -> dict[str, bytes]:
        # Nothing in an sdist records the hashes or sizes of its files.
        return dict(changes)

    def rebuild(self, changes: ta.Mapping[str, bytes]) -> bytes:
        tar = self._tar
        out = bytearray()
        pos = 0

        for name in sorted(changes, key=lambda n: self._files[n].offset_data):
            member = self._files[name]
            data = changes[name]

            try:
                header = self._rebuild_header(member, new_size=len(data))
            except StampError as e:
                e.add_note(name)
                raise

            out += tar[pos:member.offset_data - _TAR_BLOCK_SIZE]
            out += header
            out += data
            out += bytes(_round_up_to_tar_blocks(len(data)) - len(data))

            pos = member.offset_data + _round_up_to_tar_blocks(member.size)

        out += tar[pos:self._members_end]

        trailer = tar[self._members_end:]
        if len(out) != self._members_end and len(tar) % _TAR_RECORD_SIZE == 0:
            # The block count changed and the file was padded to whole records, so it is padded to them again.
            trailer = bytes(_TAR_END_SIZE + -(len(out) + _TAR_END_SIZE) % _TAR_RECORD_SIZE)

        return _write_gzip_file(dc.replace(self._gzip_file, payload=bytes(out + trailer)))


##


_ARCHIVE_TYPES_BY_SUFFIX: ta.Mapping[str, ta.Callable[[bytes], Archive]] = frozendict({
    '.whl': WheelArchive,
    '.tar.gz': SdistArchive,
})


def is_dist_file_name(file_name: str) -> bool:
    return file_name.endswith(tuple(_ARCHIVE_TYPES_BY_SUFFIX))


def open_archive(file_name: str, blob: bytes) -> Archive:
    for suffix, archive_type in _ARCHIVE_TYPES_BY_SUFFIX.items():
        if file_name.endswith(suffix):
            return archive_type(blob)

    raise UnsupportedArchiveError(f'not a wheel or an sdist: {file_name}')


##


@dc.dataclass(frozen=True, slots=True)
class AttrStamp:
    spec: StampSpec
    member: str
    old_value: str | None


@dc.dataclass(frozen=True, slots=True)
class DistStampResult:
    attr_stamps: ta.Sequence[AttrStamp]
    # None if the dist is fine as it is.
    new_blob: bytes | None = dc.field(default=None, repr=False)


class DistStamper:
    """Applies specs to the modules they name in a single dist."""

    def __init__(self, *, attr_setter: SourceAttrSetter | None = None) -> None:
        super().__init__()

        if attr_setter is None:
            attr_setter = SourceAttrSetter()
        self._attr_setter = attr_setter

    def _verify(
            self,
            new_archive: Archive,
            *,
            old_archive: Archive,
            changes: ta.Mapping[str, bytes],
    ) -> None:
        """Checks that the new archive has the same members in the same order, with only the intended changes."""

        if list(new_archive.names) != list(old_archive.names):
            raise VerificationError('the rebuilt archive does not list the same members')

        for name in old_archive.names:
            expected = changes[name] if name in changes else old_archive.read(name)
            if new_archive.read(name) != expected:
                raise VerificationError(f'the rebuilt archive has the wrong contents for {name}')

    def stamp(self, file_name: str, blob: bytes, specs: ta.Sequence[StampSpec]) -> DistStampResult:
        archive = open_archive(file_name, blob)

        attr_stamps: list[AttrStamp] = []
        changes: dict[str, bytes] = {}

        for spec in specs:
            members = archive.find_module_files(spec.module)
            if not members:
                continue
            if len(members) > 1:
                raise AmbiguousModuleError(f'module {spec.module} is ambiguous: {", ".join(members)}')
            [member] = members

            try:
                src = changes[member] if member in changes else archive.read(member)
                result = self._attr_setter.set_attr(src, attr=spec.attr, value=spec.value)
            except StampError as e:
                e.add_note(member)
                raise

            if result.old_value != spec.value:
                changes[member] = result.src

            attr_stamps.append(AttrStamp(
                spec=spec,
                member=member,
                old_value=result.old_value,
            ))

        if not changes:
            return DistStampResult(attr_stamps=attr_stamps)

        changes = archive.complete_changes(changes)
        new_blob = archive.rebuild(changes)

        self._verify(
            open_archive(file_name, new_blob),
            old_archive=archive,
            changes=changes,
        )

        return DistStampResult(attr_stamps=attr_stamps, new_blob=new_blob)


##


class FileStager:
    """Durably writes a file's new contents to a temporary file beside it, ready to be renamed over it."""

    def stage(self, path: str, data: bytes) -> str:
        fd, tmp_path = tempfile.mkstemp(
            dir=os.path.dirname(path) or os.curdir,
            prefix=f'.{os.path.basename(path)}.',
            suffix='.tmp',
        )

        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())

            os.chmod(tmp_path, stat.S_IMODE(os.stat(path).st_mode))

        except BaseException:
            os.unlink(tmp_path)
            raise

        return tmp_path


@dc.dataclass(frozen=True, slots=True)
class StampedDist:
    path: str
    attr_stamps: ta.Sequence[AttrStamp]
    rewritten: bool = False


class DistDirStamper:
    """Stamps the dists in a directory, replacing each one atomically, and none of them unless all can be stamped."""

    def __init__(
            self,
            *,
            dist_stamper: DistStamper | None = None,
            file_stager: FileStager | None = None,
            dry_run: bool = False,
    ) -> None:
        super().__init__()

        if dist_stamper is None:
            dist_stamper = DistStamper()
        self._dist_stamper = dist_stamper

        if file_stager is None:
            file_stager = FileStager()
        self._file_stager = file_stager

        self._dry_run = dry_run

    def _list_dist_paths(self, dist_dir: str) -> list[str]:
        paths = [
            os.path.join(dist_dir, file_name)
            for file_name in sorted(os.listdir(dist_dir))
            if is_dist_file_name(file_name)
        ]

        return [path for path in paths if os.path.isfile(path)]

    def stamp(self, dist_dir: str, specs: ta.Sequence[StampSpec]) -> list[StampedDist]:
        paths = self._list_dist_paths(dist_dir)
        if not paths:
            raise NoDistsError(f'no *.whl or *.tar.gz files in {dist_dir}')

        results: dict[str, DistStampResult] = {}
        staged_paths: dict[str, str] = {}

        try:
            for path in paths:
                with open(path, 'rb') as f:
                    blob = f.read()

                try:
                    result = self._dist_stamper.stamp(os.path.basename(path), blob, specs)
                except StampError as e:
                    e.add_note(path)
                    raise

                results[path] = result
                if result.new_blob is not None and not self._dry_run:
                    staged_paths[path] = self._file_stager.stage(path, result.new_blob)

            matched = {attr_stamp.spec for result in results.values() for attr_stamp in result.attr_stamps}
            if (unmatched := [spec for spec in specs if spec not in matched]):
                unmatched_str = ', '.join(sorted(f'{spec.module}:{spec.attr}' for spec in unmatched))
                raise UnmatchedSpecError(f'no dist in {dist_dir} contains the module for: {unmatched_str}')

            for path, staged_path in staged_paths.items():
                os.replace(staged_path, path)

        finally:
            for staged_path in staged_paths.values():
                try:
                    os.unlink(staged_path)
                except FileNotFoundError:
                    pass

        return [
            StampedDist(
                path=path,
                attr_stamps=result.attr_stamps,
                rewritten=path in staged_paths,
            )
            for path, result in results.items()
        ]


##


def _main() -> None:
    parser = argparse.ArgumentParser(
        description=(__doc__ or '').strip(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        'specs',
        nargs='*',
        metavar='module.path:attr_name=value',
    )
    parser.add_argument(
        '-d',
        '--dist-dir',
        default='dist',
        help='where the dists are (default: dist)',
    )
    parser.add_argument(
        '--override',
        action='store_true',
        help='replace values that are already a different string',
    )
    parser.add_argument(
        '-n',
        '--dry-run',
        action='store_true',
        help='check and report, but write nothing',
    )
    args = parser.parse_args()

    try:
        specs = parse_stamp_specs(args.specs)
    except StampSpecError as e:
        parser.error(str(e))

    dist_dir_stamper = DistDirStamper(
        dist_stamper=DistStamper(
            attr_setter=SourceAttrSetter(override=args.override),
        ),
        dry_run=args.dry_run,
    )

    try:
        stamped_dists = dist_dir_stamper.stamp(args.dist_dir, specs)

    except StampError as e:
        # Each layer notes where it was as the error passes through it, innermost first.
        message = ': '.join([*reversed(getattr(e, '__notes__', [])), str(e)])
        if isinstance(e, AttrAlreadySetError):
            message += ' (use --override to replace it)'

        print(f'error: {message}\nno dist was modified', file=sys.stderr)
        sys.exit(1)

    except OSError as e:
        print(f'error: {e}', file=sys.stderr)
        sys.exit(1)

    for stamped_dist in stamped_dists:
        for attr_stamp in stamped_dist.attr_stamps:
            spec = attr_stamp.spec
            where = f'{stamped_dist.path}: {attr_stamp.member}: {spec.attr}'
            if attr_stamp.old_value == spec.value:
                print(f'{where} is already {spec.value!r}')
            else:
                print(f'{where} = {spec.value!r} (was {attr_stamp.old_value!r})')

    for stamped_dist in stamped_dists:
        if stamped_dist.rewritten:
            print(f'rewrote {stamped_dist.path}')

    if args.dry_run:
        print('dry run: no dist was modified')


if __name__ == '__main__':
    _main()
