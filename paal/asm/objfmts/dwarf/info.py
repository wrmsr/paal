"""DWARF v4 `.debug_abbrev` and `.debug_info` (`DW_TAG_compile_unit` + `DW_TAG_subprogram`) encoder."""
import struct
import typing as ta

from ....utils import dataclasses as dc
from .leb128 import encode_uleb128


##


_DW_TAG_COMPILE_UNIT = 0x11
_DW_TAG_SUBPROGRAM = 0x2E

_DW_CHILDREN_NO = 0x00
_DW_CHILDREN_YES = 0x01

_DW_AT_NAME = 0x03
_DW_AT_STMT_LIST = 0x10
_DW_AT_LOW_PC = 0x11
_DW_AT_HIGH_PC = 0x12
_DW_AT_LANGUAGE = 0x13
_DW_AT_COMP_DIR = 0x1B
_DW_AT_PRODUCER = 0x25
_DW_AT_DECL_FILE = 0x3A
_DW_AT_DECL_LINE = 0x3B
_DW_AT_EXTERNAL = 0x3F

_DW_FORM_ADDR = 0x01
_DW_FORM_DATA2 = 0x05
_DW_FORM_DATA4 = 0x06
_DW_FORM_STRING = 0x08
_DW_FORM_DATA1 = 0x0B
_DW_FORM_SEC_OFFSET = 0x17
_DW_FORM_FLAG_PRESENT = 0x19

_DW_LANG_C11 = 0x001D


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class SubprogramInfo:
    """One function entry for DWARF v4 `.debug_info` (`DW_TAG_subprogram`)."""

    symbol: str
    name: str
    size: int
    low_pc: int = 0
    decl_file: int = 1
    decl_line: int = 1
    is_external: bool = True


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DebugInfoEncoded:
    """Encoded `.debug_abbrev` + `.debug_info` pair with exact relocation patch offsets inside `info_bytes`."""

    abbrev_bytes: bytes
    info_bytes: bytes
    abbrev_off_patch: int
    stmt_list_patch: int
    cu_low_pc_patch: int
    subprogram_low_pc_patches: tuple[tuple[str, int], ...]


def encode_debug_info(
        main_file: str,
        *,
        cu_size: int,
        subprograms: ta.Sequence[SubprogramInfo],
        cu_low_pc: int = 0,
        comp_dir: str = '',
        producer: str = 'paal-cc',
        ptr_size: int = 8,
) -> DebugInfoEncoded:
    """
    Encode a minimal DWARF v4 `.debug_abbrev` + `.debug_info` compilation unit containing `DW_TAG_compile_unit`
    (linking `.debug_line` via `DW_AT_stmt_list`) and one `DW_TAG_subprogram` per function.

    This enables `gdb` and `lldb` to load `.debug_line`, resolve source file/line breakpoints, step line-by-line,
    and print `file.c:line` backtraces.
    """

    if ptr_size not in (4, 8):
        raise ValueError(f'unsupported DWARF pointer size: {ptr_size}')

    # 1. Encode `.debug_abbrev` table (3 entries: CU, external subprogram, internal/static subprogram).
    abbrev = bytearray()

    def add_abbrev(code: int, tag: int, has_children: int, attrs: ta.Sequence[tuple[int, int]]) -> None:
        abbrev.extend(encode_uleb128(code))
        abbrev.extend(encode_uleb128(tag))
        abbrev.append(has_children)
        for at, form in attrs:
            abbrev.extend(encode_uleb128(at))
            abbrev.extend(encode_uleb128(form))
        abbrev.extend(b'\x00\x00')

    add_abbrev(1, _DW_TAG_COMPILE_UNIT, _DW_CHILDREN_YES, (
        (_DW_AT_PRODUCER, _DW_FORM_STRING),
        (_DW_AT_LANGUAGE, _DW_FORM_DATA2),
        (_DW_AT_NAME, _DW_FORM_STRING),
        (_DW_AT_COMP_DIR, _DW_FORM_STRING),
        (_DW_AT_LOW_PC, _DW_FORM_ADDR),
        (_DW_AT_HIGH_PC, _DW_FORM_DATA4),
        (_DW_AT_STMT_LIST, _DW_FORM_SEC_OFFSET),
    ))
    add_abbrev(2, _DW_TAG_SUBPROGRAM, _DW_CHILDREN_NO, (
        (_DW_AT_NAME, _DW_FORM_STRING),
        (_DW_AT_DECL_FILE, _DW_FORM_DATA1),
        (_DW_AT_DECL_LINE, _DW_FORM_DATA4),
        (_DW_AT_LOW_PC, _DW_FORM_ADDR),
        (_DW_AT_HIGH_PC, _DW_FORM_DATA4),
        (_DW_AT_EXTERNAL, _DW_FORM_FLAG_PRESENT),
    ))
    add_abbrev(3, _DW_TAG_SUBPROGRAM, _DW_CHILDREN_NO, (
        (_DW_AT_NAME, _DW_FORM_STRING),
        (_DW_AT_DECL_FILE, _DW_FORM_DATA1),
        (_DW_AT_DECL_LINE, _DW_FORM_DATA4),
        (_DW_AT_LOW_PC, _DW_FORM_ADDR),
        (_DW_AT_HIGH_PC, _DW_FORM_DATA4),
    ))
    abbrev.append(0)  # End of abbreviation table.

    # 2. Encode `.debug_info` CU header + DIE tree.
    # Header: unit_length(4), version(2)=4, debug_abbrev_offset(4), address_size(1)=ptr_size -> 11 bytes.
    body = bytearray()
    header_len = 11
    abbrev_off_patch = 6  # Immediately after unit_length(4) + version(2).

    # DW_TAG_compile_unit (abbrev 1).
    body.extend(encode_uleb128(1))
    body.extend(producer.encode('utf-8') + b'\x00')
    body.extend(struct.pack('<H', _DW_LANG_C11))
    body.extend(main_file.encode('utf-8') + b'\x00')
    body.extend(comp_dir.encode('utf-8') + b'\x00')
    cu_low_pc_patch = header_len + len(body)
    body.extend((cu_low_pc & ((1 << (ptr_size * 8)) - 1)).to_bytes(ptr_size, 'little'))
    body.extend(struct.pack('<I', max(0, cu_size) & 0xFFFFFFFF))
    stmt_list_patch = header_len + len(body)
    body.extend(struct.pack('<I', 0))

    # Child `DW_TAG_subprogram` DIEs.
    sub_patches: list[tuple[str, int]] = []
    for sp in subprograms:
        body.extend(encode_uleb128(2 if sp.is_external else 3))
        body.extend(sp.name.encode('utf-8') + b'\x00')
        body.append(max(1, sp.decl_file) & 0xFF)
        body.extend(struct.pack('<I', max(0, sp.decl_line) & 0xFFFFFFFF))
        sub_patches.append((sp.symbol, header_len + len(body)))
        body.extend((sp.low_pc & ((1 << (ptr_size * 8)) - 1)).to_bytes(ptr_size, 'little'))
        body.extend(struct.pack('<I', max(0, sp.size) & 0xFFFFFFFF))

    # Terminate CU children list.
    body.append(0)

    unit_length = 2 + 4 + 1 + len(body)
    info = bytearray()
    info.extend(struct.pack('<IHIB', unit_length, 4, 0, ptr_size))
    info.extend(body)

    return DebugInfoEncoded(
        abbrev_bytes=bytes(abbrev),
        info_bytes=bytes(info),
        abbrev_off_patch=abbrev_off_patch,
        stmt_list_patch=stmt_list_patch,
        cu_low_pc_patch=cu_low_pc_patch,
        subprogram_low_pc_patches=tuple(sub_patches),
    )
