"""
Groundwork for exception handling: a parser for CPython 3.14's zero-cost exception table (`co_exceptiontable`).

Since 3.11 exception handling has been table-driven rather than opcode-driven, so a CFG built only from visible jumps is
incomplete - a protected bytecode range has an *invisible* edge to its handler. The baseline tier does not lower
handlers yet (it fails closed on any code with an exception table), but it is unusually well positioned to: because all
frame state lives in frame->localsplus (eager mode) and every may_error leaf already exits by returning NULL for
CPython's own exception machinery to unwind, "catching" is the same shape as a branch - route that error exit to the
handler block instead of the NULL return, with the operand stack unwound to the table-specified depth. This module is
the first concrete piece of that: a correct, inspectable table parser (validated against dis in tests). Wiring these
entries into the CFG as exceptional edges, and lowering handler blocks, are the next steps.

Table format (per entry, varints; byte offsets are stored halved): start, length, target, then a packed depth<<1|lasti.
"""
import dataclasses as dc
import types


##


class ExceptionTableError(Exception):
    """Raised when co_exceptiontable is malformed (truncated varint, inverted range)."""


@dc.dataclass(frozen=True)
class ExceptionTableEntry:
    start: int      # first protected bytecode offset (inclusive)
    end: int        # first offset past the protected range (exclusive)
    target: int     # handler entry offset
    depth: int      # operand-stack depth the handler expects on entry
    lasti: bool     # whether the handler wants the faulting instruction offset pushed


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
