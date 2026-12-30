"""
Unix `ar` static archive reader and writer (GNU / BSD `!<arch>\\n` format) shared by ELF and Mach-O toolchains.
"""
import typing as ta

from ..errors import ObjectFormatError


##


AR_MAGIC = b'!<arch>\n'
_AR_FMAG = b'`\n'


def read_ar_archive(data: bytes) -> tuple[tuple[str, bytes], ...]:
    """Read `(member_name, member_bytes)` pairs from a standard Unix `ar` archive (skipping symbol index tables)."""

    if not data.startswith(AR_MAGIC):
        raise ObjectFormatError('not an ar archive')
    pos = len(AR_MAGIC)
    long_names = b''
    members: list[tuple[str, bytes]] = []
    while pos + 60 <= len(data):
        hdr = data[pos:pos + 60]
        if hdr[58:60] != _AR_FMAG:
            raise ObjectFormatError(f'corrupt ar member header at offset {pos}')
        pos += 60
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


def write_ar_archive(members: ta.Sequence[tuple[str, bytes]]) -> bytes:
    """Serialize `(member_name, member_bytes)` pairs into a GNU `ar` static library archive."""

    out = bytearray(AR_MAGIC)
    long_table = bytearray()
    long_offs: dict[str, int] = {}

    for name, _ in members:
        enc = name.encode('utf-8')
        if len(enc) > 15 and name not in long_offs:
            long_offs[name] = len(long_table)
            long_table.extend(enc + b'/\n')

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
