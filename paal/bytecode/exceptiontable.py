"""
A parser for CPython 3.15's zero-cost exception table (`co_exceptiontable`).

Since 3.11 exception handling has been table-driven rather than opcode-driven, so a CFG built only from visible jumps
is incomplete - a protected bytecode range has an *invisible* edge to its handler. The decoder (paal.bytecode
.decoding) turns these entries into each instruction's handler; this module is the table parser alone, validated
against dis in its tests.
"""
import types

from ..utils import dataclasses as dc


##


class ExceptionTableError(Exception):
    """Raised when co_exceptiontable is malformed (truncated varint, inverted range)."""


@dc.dataclass(frozen=True, slots=True)
class ExceptionTableEntry:
    start: int   # first protected bytecode offset (inclusive)
    end: int     # first offset past the protected range (exclusive)
    target: int  # handler entry offset
    depth: int   # operand-stack depth the handler expects on entry
    lasti: bool  # whether the handler wants the faulting instruction offset pushed


def _parse_varint(data: bytes, offset: int) -> tuple[int, int]:
    if offset >= len(data):
        raise ExceptionTableError('truncated exception table varint')

    b = data[offset]
    offset += 1
    val = b & 63
    while b & 64:
        if offset >= len(data):
            raise ExceptionTableError('truncated exception table varint continuation')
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
        end = start + length * 2
        if end < start:
            raise ExceptionTableError(f'invalid exception table range: {start}..{end}')

        entries.append(ExceptionTableEntry(
            start=start,
            end=end,
            target=target * 2,
            depth=depth_lasti >> 1,
            lasti=bool(depth_lasti & 1),
        ))

    return tuple(entries)
