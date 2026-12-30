"""
Pure-Python DWARF v4 `.debug_line` line-number program encoder (DWARF4 §6.2).

Produces standards-compliant `.debug_line` payloads consumed by `llvm-dwarfdump --debug-line`, `addr2line`,
`objdump -dl`, `gdb`, and `lldb` on both ELF64 (`.debug_line`) and Mach-O 64-bit (`__DWARF,__debug_line`).
"""
import struct
import typing as ta

from ...utils import dataclasses as dc


##


_DW_LNS_COPY = 1
_DW_LNS_ADVANCE_PC = 2
_DW_LNS_ADVANCE_LINE = 3
_DW_LNS_SET_FILE = 4
_DW_LNS_SET_COLUMN = 5

_DW_LNE_END_SEQUENCE = 1
_DW_LNE_SET_ADDRESS = 2

# Standard DWARF v4 opcode argument counts for opcodes 1..12.
_STD_OPCODE_LENGTHS = bytes([0, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0, 1])


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class LineRow:
    """One machine-code offset -> source (file, line, column) mapping entry."""

    offset: int       # Byte offset relative to the base of the code sequence
    file_index: int   # 1-based index into the DWARF file table
    line: int         # 1-based source line number
    column: int = 0   # 0 if unspecified, else 1-based column


def encode_uleb128(value: int) -> bytes:
    if value < 0:
        raise ValueError(f'ULEB128 requires non-negative integer, got {value}')
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def encode_sleb128(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        sign_bit = byte & 0x40
        if (value == 0 and not sign_bit) or (value == -1 and sign_bit):
            out.append(byte)
            return bytes(out)
        out.append(byte | 0x80)


def encode_debug_line(
        files: ta.Sequence[str],
        rows: ta.Sequence[LineRow],
        *,
        end_offset: int,
        base_address: int = 0,
        ptr_size: int = 8,
) -> tuple[bytes, int]:
    """
    Encode a complete DWARF v4 `.debug_line` compilation unit.

    Returns `(section_bytes, set_addr_offset)` where `set_addr_offset` is the byte offset inside `section_bytes`
    of the `ptr_size`-byte address operand inside `DW_LNE_set_address` (allowing callers to attach an `ABS64`
    relocation in relocatable `.o` files or leave `base_address` baked directly into final linked binaries).
    """

    if ptr_size not in (4, 8):
        raise ValueError(f'unsupported DWARF pointer size: {ptr_size}')

    # 1. Build header prologue (version 4) + directory table + file table.
    hdr_body = bytearray()
    hdr_body.append(1)  # minimum_instruction_length = 1 (supports both amd64 & arm64)
    hdr_body.append(1)  # maximum_operations_per_instruction = 1
    hdr_body.append(1)  # default_is_stmt = 1
    hdr_body.append((-5) & 0xFF)  # line_base = -5
    hdr_body.append(14)  # line_range = 14
    hdr_body.append(13)  # opcode_base = 13
    hdr_body.extend(_STD_OPCODE_LENGTHS)

    # include_directories: empty list terminated by NUL.
    hdr_body.append(0)

    # file_names: each entry is (path\0, dir_idx=0, mtime=0, length=0), list terminated by NUL.
    for path in files:
        hdr_body.extend(path.encode('utf-8') + b'\x00')
        hdr_body.extend(b'\x00\x00\x00')
    hdr_body.append(0)

    # Total bytes before the line-number program starts:
    # unit_length(4) + version(2) + header_length(4) + len(hdr_body)
    prog_start_offset = 4 + 2 + 4 + len(hdr_body)

    # 2. Build line-number program.
    prog = bytearray()

    # DW_LNE_set_address: 0x00, uleb128(1 + ptr_size), DW_LNE_set_address(2), <ptr_size-byte address>
    prog.append(0)
    prog.extend(encode_uleb128(1 + ptr_size))
    prog.append(_DW_LNE_SET_ADDRESS)
    set_addr_offset = prog_start_offset + len(prog)
    prog.extend((base_address & ((1 << (ptr_size * 8)) - 1)).to_bytes(ptr_size, 'little'))

    cur_off = 0
    cur_file = 1
    cur_line = 1
    cur_col = 0

    sorted_rows = sorted(rows, key=lambda r: r.offset)
    for row in sorted_rows:
        if row.offset < cur_off:
            continue
        if row.file_index != cur_file:
            prog.append(_DW_LNS_SET_FILE)
            prog.extend(encode_uleb128(max(1, row.file_index)))
            cur_file = row.file_index
        if row.column != cur_col:
            prog.append(_DW_LNS_SET_COLUMN)
            prog.extend(encode_uleb128(max(0, row.column)))
            cur_col = row.column
        d_pc = row.offset - cur_off
        if d_pc:
            prog.append(_DW_LNS_ADVANCE_PC)
            prog.extend(encode_uleb128(d_pc))
            cur_off = row.offset
        d_line = row.line - cur_line
        if d_line:
            prog.append(_DW_LNS_ADVANCE_LINE)
            prog.extend(encode_sleb128(d_line))
            cur_line = row.line
        prog.append(_DW_LNS_COPY)

    if end_offset > cur_off:
        prog.append(_DW_LNS_ADVANCE_PC)
        prog.extend(encode_uleb128(end_offset - cur_off))

    # DW_LNE_end_sequence
    prog.extend(bytes([0, 1, _DW_LNE_END_SEQUENCE]))

    unit_length = 2 + 4 + len(hdr_body) + len(prog)
    out = bytearray()
    out.extend(struct.pack('<IHI', unit_length, 4, len(hdr_body)))
    out.extend(hdr_body)
    out.extend(prog)
    return bytes(out), set_addr_offset
