"""Unix `ar` static archive reader and writer (GNU / BSD `!<arch>\\n` format) shared by ELF and Mach-O toolchains."""
import struct
import typing as ta

from ..errors import ObjectFormatError


##


AR_MAGIC = b'!<arch>\n'
_AR_FMAG = b'`\n'
_AR_HDR_SIZE = 60


def read_ar_archive(data: bytes) -> tuple[tuple[str, bytes], ...]:
    """Read `(member_name, member_bytes)` pairs from a standard Unix `ar` archive (skipping symbol index tables)."""

    if not data.startswith(AR_MAGIC):
        raise ObjectFormatError('not an ar archive')
    pos = len(AR_MAGIC)
    long_names = b''
    members: list[tuple[str, bytes]] = []
    while pos + _AR_HDR_SIZE <= len(data):
        hdr = data[pos:pos + _AR_HDR_SIZE]
        if hdr[58:60] != _AR_FMAG:
            raise ObjectFormatError(f'corrupt ar member header at offset {pos}')
        pos += _AR_HDR_SIZE
        raw_name = hdr[0:16].decode('ascii', errors='replace').rstrip(' ')
        size = int(hdr[48:58].decode('ascii').strip())
        body = data[pos:pos + size]
        pos += size
        if pos & 1:
            pos += 1
        if raw_name in ('/', '/SYM64/', '__.SYMDEF', '__.SYMDEF SORTED'):
            continue
        if raw_name == '//':
            long_names = body
            continue
        if raw_name.startswith('#1/'):
            # BSD extended filename stored at the start of the member payload.
            name_len = int(raw_name[3:])
            name = body[:name_len].rstrip(b'\x00').decode('utf-8', errors='replace')
            body = body[name_len:]
        elif raw_name.startswith('/') and raw_name[1:].isdigit():
            off = int(raw_name[1:])
            end = long_names.find(b'/\n', off)
            if end < 0:
                end = long_names.find(b'\n', off)
            name = long_names[off:end].decode('utf-8', errors='replace') if end >= 0 else raw_name
        else:
            name = raw_name.rstrip('/')
        members.append((name, body))
    return tuple(members)


def _padded_member_span(body_len: int) -> int:
    return _AR_HDR_SIZE + body_len + (body_len & 1)


def _build_sysv_symtab(
        symbol_index: ta.Sequence[tuple[str, int]],
        member_offsets: ta.Sequence[int],
) -> bytes:
    """Build a System V / GNU `/` big-endian 32-bit archive symbol index payload."""

    encoded = [(name.encode('utf-8'), idx) for name, idx in symbol_index]
    buf = bytearray(struct.pack('>I', len(encoded)))
    for _, idx in encoded:
        buf.extend(struct.pack('>I', member_offsets[idx]))
    for name_b, _ in encoded:
        buf.extend(name_b)
        buf.append(0)
    return bytes(buf)


def _build_bsd_symdef(
        symbol_index: ta.Sequence[tuple[str, int]],
        member_offsets: ta.Sequence[int],
) -> bytes:
    """Build a BSD / macOS `__.SYMDEF` little-endian archive symbol index payload."""

    strtab = bytearray()
    entries: list[tuple[int, int]] = []
    for name, idx in symbol_index:
        strx = len(strtab)
        strtab.extend(name.encode('utf-8'))
        strtab.append(0)
        entries.append((strx, member_offsets[idx]))
    while len(strtab) & 3:
        strtab.append(0)

    buf = bytearray(struct.pack('<I', len(entries) * 8))
    for strx, off in entries:
        buf.extend(struct.pack('<II', strx, off))
    buf.extend(struct.pack('<I', len(strtab)))
    buf.extend(strtab)
    return bytes(buf)


def write_ar_archive(
        members: ta.Sequence[tuple[str, bytes]],
        *,
        symbol_index: ta.Sequence[tuple[str, int]] | None = None,
        bsd_symbol_index: bool = False,
) -> bytes:
    """
    Serialize `(member_name, member_bytes)` pairs into a Unix `ar` static library archive.

    When `symbol_index` is provided (a sequence of `(symbol_name, member_index)` pairs), emits a standard
    System V `/` symbol index (ELF / GNU `ld`) or BSD `__.SYMDEF` symbol index (`bsd_symbol_index=True`,
    Mach-O / Apple `ld64`) so system linkers can consume the archive without running `ranlib`.
    """

    out = bytearray(AR_MAGIC)
    if bsd_symbol_index:
        rendered: list[tuple[str, bytes]] = []
        for name, body in members:
            enc = name.encode('utf-8')
            if len(enc) > 16 or ' ' in name:
                pad_len = (len(enc) + 3) & ~3
                rendered.append((f'#1/{pad_len}', enc.ljust(pad_len, b'\x00') + body))
            else:
                rendered.append((name, body))

        sym_member_span = 0
        if symbol_index is not None:
            dummy_offs = [0] * len(rendered)
            sym_member_span = _padded_member_span(len(_build_bsd_symdef(symbol_index, dummy_offs)))

        cur = len(AR_MAGIC) + sym_member_span
        member_offs: list[int] = []
        for _, body in rendered:
            member_offs.append(cur)
            cur += _padded_member_span(len(body))

        if symbol_index is not None:
            _append_member(out, '__.SYMDEF', _build_bsd_symdef(symbol_index, member_offs))

        for hdr_name, body in rendered:
            _append_member(out, hdr_name, body)

        return bytes(out)

    long_table = bytearray()
    long_offs: dict[str, int] = {}

    for name, _ in members:
        enc = name.encode('utf-8')
        if len(enc) > 15 and name not in long_offs:
            long_offs[name] = len(long_table)
            long_table.extend(enc + b'/\n')

    long_span = _padded_member_span(len(long_table)) if long_table else 0
    sym_span = 0
    if symbol_index is not None:
        dummy_offs = [0] * len(members)
        sym_span = _padded_member_span(len(_build_sysv_symtab(symbol_index, dummy_offs)))

    cur = len(AR_MAGIC) + sym_span + long_span
    member_offs = []
    for _, body in members:
        member_offs.append(cur)
        cur += _padded_member_span(len(body))

    if symbol_index is not None:
        _append_member(out, '/', _build_sysv_symtab(symbol_index, member_offs))

    if long_table:
        _append_member(out, '//', bytes(long_table))

    for name, body in members:
        if name in long_offs:
            hdr_name = f'/{long_offs[name]}'
        else:
            hdr_name = f'{name}/'
        _append_member(out, hdr_name, body)

    return bytes(out)


def _append_member(out: bytearray, hdr_name: str, body: bytes) -> None:
    name_b = hdr_name.encode('ascii').ljust(16, b' ')[:16]
    hdr = (
        name_b +
        b'0'.ljust(12, b' ') +
        b'0'.ljust(6, b' ') +
        b'0'.ljust(6, b' ') +
        b'100644'.ljust(8, b' ') +
        str(len(body)).encode('ascii').ljust(10, b' ') +
        _AR_FMAG
    )
    out.extend(hdr)
    out.extend(body)
    if len(body) & 1:
        out.append(ord('\n'))
