import dataclasses as dc
import types

from .errors import ExceptionTableError


##


@dc.dataclass(frozen=True)
class ExceptionTableEntry:
    start: int
    end: int
    target: int
    depth: int
    lasti: bool


##


def _parse_varint(data: bytes, offset: int) -> tuple[int, int]:
    if offset >= len(data):
        msg = 'truncated exception table varint'
        raise ExceptionTableError(msg)

    b = data[offset]
    offset += 1
    val = b & 63
    while b & 64:
        if offset >= len(data):
            msg = 'truncated exception table varint continuation'
            raise ExceptionTableError(msg)
        val <<= 6
        b = data[offset]
        offset += 1
        val |= b & 63

    return val, offset


def parse_exception_table(code: types.CodeType) -> tuple[ExceptionTableEntry, ...]:
    data = code.co_exceptiontable
    entries: list[ExceptionTableEntry] = []
    offset = 0

    while offset < len(data):
        start, offset = _parse_varint(data, offset)
        length, offset = _parse_varint(data, offset)
        target, offset = _parse_varint(data, offset)
        depth_lasti, offset = _parse_varint(data, offset)

        start *= 2
        length *= 2
        target *= 2
        end = start + length
        if end < start:
            msg = f'invalid exception table range: {start}..{end}'
            raise ExceptionTableError(msg)

        entries.append(ExceptionTableEntry(
            start=start,
            end=end,
            target=target,
            depth=depth_lasti >> 1,
            lasti=bool(depth_lasti & 1),
        ))

    return tuple(entries)


def active_entries_at(entries: tuple[ExceptionTableEntry, ...], offset: int) -> tuple[ExceptionTableEntry, ...]:
    return tuple(entry for entry in entries if entry.start <= offset < entry.end)
