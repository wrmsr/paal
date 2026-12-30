"""
Pure-Python DWARF v4 & CFI encoders (`.debug_line`, `.debug_abbrev`, `.debug_info`, `.eh_frame`, `.eh_frame_hdr`).

Produces standards-compliant DWARF v4 debug sections and System V / LSB `.eh_frame` + `.eh_frame_hdr` unwind tables
consumed by `gdb`, `lldb`, `llvm-dwarfdump`, `readelf`, `addr2line`, `perf`, `libunwind`, and glibc `backtrace()`
across `amd64` and `arm64` (ELF64 and Mach-O 64-bit).
"""
import struct
import typing as ta

from ...utils import dataclasses as dc
from ..arches import Arch


##
# LEB128 helpers.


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


def _decode_uleb128(buf: bytes, pos: int) -> tuple[int, int]:
    res = 0
    shift = 0
    while pos < len(buf):
        b = buf[pos]
        pos += 1
        res |= (b & 0x7F) << shift
        if not (b & 0x80):
            return res, pos
        shift += 7
    return res, pos


def _decode_sleb128(buf: bytes, pos: int) -> tuple[int, int]:
    res = 0
    shift = 0
    b = 0
    while pos < len(buf):
        b = buf[pos]
        pos += 1
        res |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            break
    if b & 0x40:
        res |= -(1 << shift)
    return res, pos


##
# DWARF v4 `.debug_line` (DWARF4 §6.2).


_DW_LNS_COPY = 1
_DW_LNS_ADVANCE_PC = 2
_DW_LNS_ADVANCE_LINE = 3
_DW_LNS_SET_FILE = 4
_DW_LNS_SET_COLUMN = 5
_DW_LNS_SET_PROLOGUE_END = 10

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
    prologue_end: bool = False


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
    of the `ptr_size`-byte address operand inside `DW_LNE_set_address`.
    """

    if ptr_size not in (4, 8):
        raise ValueError(f'unsupported DWARF pointer size: {ptr_size}')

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

    prog_start_offset = 4 + 2 + 4 + len(hdr_body)
    prog = bytearray()

    # DW_LNE_set_address
    prog.append(0)
    prog.extend(encode_uleb128(1 + ptr_size))
    prog.append(_DW_LNE_SET_ADDRESS)
    set_addr_offset = prog_start_offset + len(prog)
    prog.extend((base_address & ((1 << (ptr_size * 8)) - 1)).to_bytes(ptr_size, 'little'))

    cur_off = 0
    cur_file = 1
    cur_line = 1
    cur_col = 0

    for row in sorted(rows, key=lambda r: r.offset):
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
        if row.prologue_end:
            prog.append(_DW_LNS_SET_PROLOGUE_END)
        prog.append(_DW_LNS_COPY)

    if end_offset > cur_off:
        prog.append(_DW_LNS_ADVANCE_PC)
        prog.extend(encode_uleb128(end_offset - cur_off))

    prog.extend(bytes([0, 1, _DW_LNE_END_SEQUENCE]))

    unit_length = 2 + 4 + len(hdr_body) + len(prog)
    out = bytearray()
    out.extend(struct.pack('<IHI', unit_length, 4, len(hdr_body)))
    out.extend(hdr_body)
    out.extend(prog)
    return bytes(out), set_addr_offset


##
# DWARF v4 `.debug_abbrev` + `.debug_info` (`DW_TAG_compile_unit` + `DW_TAG_subprogram`).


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


##
# DWARF CFI `.eh_frame` & LSB `.eh_frame_hdr` (amd64 & arm64 unwinding!).


DW_CFA_NOP = 0x00
DW_CFA_ADVANCE_LOC1 = 0x02
DW_CFA_ADVANCE_LOC2 = 0x03
DW_CFA_ADVANCE_LOC4 = 0x04
DW_CFA_OFFSET_EXTENDED = 0x05
DW_CFA_RESTORE_EXTENDED = 0x06
DW_CFA_REMEMBER_STATE = 0x0A
DW_CFA_RESTORE_STATE = 0x0B
DW_CFA_DEF_CFA = 0x0C
DW_CFA_DEF_CFA_REGISTER = 0x0D
DW_CFA_DEF_CFA_OFFSET = 0x0E

DW_EH_PE_ABSPTR = 0x00
DW_EH_PE_UDATA4 = 0x03
DW_EH_PE_SDATA4 = 0x0B
DW_EH_PE_PCREL = 0x10
DW_EH_PE_DATAREL = 0x30
DW_EH_PE_PCREL_SDATA4 = DW_EH_PE_PCREL | DW_EH_PE_SDATA4
DW_EH_PE_DATAREL_SDATA4 = DW_EH_PE_DATAREL | DW_EH_PE_SDATA4


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CfiDefCfa:
    reg: int
    offset: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CfiDefCfaRegister:
    reg: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CfiDefCfaOffset:
    offset: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CfiOffset:
    """Register `reg` saved at `CFA - offset` (`offset` is positive byte distance, multiple of 8)."""

    reg: int
    offset: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CfiRestore:
    reg: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CfiRememberState:
    pass


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CfiRestoreState:
    pass


CfiOp = (
    CfiDefCfa |
    CfiDefCfaRegister |
    CfiDefCfaOffset |
    CfiOffset |
    CfiRestore |
    CfiRememberState |
    CfiRestoreState
)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class FdeSpec:
    """One function's unwind table description relative to function start."""

    symbol: str
    size: int
    events: ta.Sequence[tuple[int, CfiOp]] = ()  # (byte_offset_from_fn_start, CfiOp)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class EhFrameEncoded:
    """Encoded `.eh_frame` chunk (1 CIE + N FDEs, 8-byte aligned, no zero terminator for `.o` concat)."""

    data: bytes
    pc_begin_relocs: tuple[tuple[int, str], ...]  # (byte_offset_in_data, fn_symbol)
    pcrel_sdata4: bool = True


def _emit_cfa_advance(buf: bytearray, delta: int) -> None:
    if delta <= 0:
        return
    if delta <= 0x3F:
        buf.append(0x40 | delta)
    elif delta <= 0xFF:
        buf.append(DW_CFA_ADVANCE_LOC1)
        buf.append(delta)
    elif delta <= 0xFFFF:
        buf.append(DW_CFA_ADVANCE_LOC2)
        buf.extend(struct.pack('<H', delta))
    else:
        buf.append(DW_CFA_ADVANCE_LOC4)
        buf.extend(struct.pack('<I', delta))


def _emit_cfi_op(buf: bytearray, op: CfiOp) -> None:
    if isinstance(op, CfiDefCfa):
        buf.append(DW_CFA_DEF_CFA)
        buf.extend(encode_uleb128(op.reg))
        buf.extend(encode_uleb128(op.offset))
    elif isinstance(op, CfiDefCfaRegister):
        buf.append(DW_CFA_DEF_CFA_REGISTER)
        buf.extend(encode_uleb128(op.reg))
    elif isinstance(op, CfiDefCfaOffset):
        buf.append(DW_CFA_DEF_CFA_OFFSET)
        buf.extend(encode_uleb128(op.offset))
    elif isinstance(op, CfiOffset):
        factored = op.offset // 8
        if op.reg < 64:
            buf.append(0x80 | op.reg)
        else:
            buf.append(DW_CFA_OFFSET_EXTENDED)
            buf.extend(encode_uleb128(op.reg))
        buf.extend(encode_uleb128(factored))

    elif isinstance(op, CfiRestore):
        if op.reg < 64:
            buf.append(0xC0 | op.reg)
        else:
            buf.append(DW_CFA_RESTORE_EXTENDED)
            buf.extend(encode_uleb128(op.reg))

    elif isinstance(op, CfiRememberState):
        buf.append(DW_CFA_REMEMBER_STATE)
    elif isinstance(op, CfiRestoreState):
        buf.append(DW_CFA_RESTORE_STATE)
    else:
        raise TypeError(f'unsupported CFI op: {op!r}')


def _pad_eh_record(body: bytearray) -> bytes:
    """Wrap a CIE or FDE body with a 4-byte length prefix padded to 8-byte total record alignment."""

    total = 4 + len(body)
    pad = (-total) % 8
    if pad:
        body.extend(bytes(pad))  # DW_CFA_nop == 0x00
    return struct.pack('<I', len(body)) + bytes(body)


def encode_eh_frame(
        arch: Arch,
        fdes: ta.Sequence[FdeSpec],
        *,
        pcrel_sdata4: bool = True,
) -> EhFrameEncoded:
    """
    Encode a standard `.eh_frame` CIE (v1, `zR` augmentation) + per-function FDEs for `amd64` or `arm64`.

    When `pcrel_sdata4=True` (ELF default, PIC-safe for executables & `.so`s), each FDE `pc_begin` is a 4-byte
    PC-relative signed displacement (`DW_EH_PE_pcrel | DW_EH_PE_sdata4`, relocated via `PC32`/`PREL32` addend 0).
    When `pcrel_sdata4=False` (Mach-O `.o` fallback), each FDE `pc_begin` is an 8-byte `DW_EH_PE_absptr` (`ABS64`).
    """

    if not fdes:
        return EhFrameEncoded(b'', (), pcrel_sdata4=pcrel_sdata4)

    fde_enc = DW_EH_PE_PCREL_SDATA4 if pcrel_sdata4 else DW_EH_PE_ABSPTR
    ra_reg = 16 if arch is Arch.AMD64 else 30

    # 1. Common Information Entry (CIE) at offset 0.
    cie = bytearray()
    cie.extend(struct.pack('<I', 0))       # CIE_id = 0
    cie.append(1)                          # version = 1
    cie.extend(b'zR\x00')                  # augmentation string ("zR")
    cie.extend(encode_uleb128(1))          # code_alignment_factor = 1
    cie.extend(encode_sleb128(-8))         # data_alignment_factor = -8
    cie.extend(encode_uleb128(ra_reg))     # return_address_register (16=rip on amd64, 30=x30 on arm64)
    cie.extend(encode_uleb128(1))          # augmentation_data_length = 1
    cie.append(fde_enc)                    # FDE pointer encoding

    if arch is Arch.AMD64:
        # At amd64 function entry: CFA = rsp(7) + 8, rip(16) saved at CFA - 8.
        _emit_cfi_op(cie, CfiDefCfa(7, 8))
        _emit_cfi_op(cie, CfiOffset(16, 8))
    elif arch is Arch.ARM64:
        # At arm64 function entry: CFA = sp(31) + 0, x30(30) holds return address in register.
        _emit_cfi_op(cie, CfiDefCfa(31, 0))
    else:
        raise ValueError(f'unsupported arch for .eh_frame: {arch}')

    out = bytearray(_pad_eh_record(cie))
    relocs: list[tuple[int, str]] = []

    # 2. Frame Description Entries (FDEs).
    for fde in fdes:
        fde_start = len(out)
        body = bytearray()
        # CIE_pointer: backward offset from this field (`fde_start + 4`) to CIE (`0`).
        body.extend(struct.pack('<I', fde_start + 4))
        pc_begin_off = fde_start + 4 + len(body)
        relocs.append((pc_begin_off, fde.symbol))
        if pcrel_sdata4:
            body.extend(struct.pack('<i', 0))
            body.extend(struct.pack('<I', max(0, fde.size) & 0xFFFFFFFF))
        else:
            body.extend(struct.pack('<Q', 0))
            body.extend(struct.pack('<Q', max(0, fde.size)))
        body.extend(encode_uleb128(0))  # augmentation_data_length = 0

        cur_off = 0
        for ev_off, op in fde.events:
            if ev_off >= fde.size:
                break
            if ev_off > cur_off:
                _emit_cfa_advance(body, ev_off - cur_off)
                cur_off = ev_off
            _emit_cfi_op(body, op)

        out.extend(_pad_eh_record(body))

    return EhFrameEncoded(bytes(out), tuple(relocs), pcrel_sdata4=pcrel_sdata4)


def strip_eh_frame_terminator(data: bytes) -> bytes:
    """Trim any trailing 4-byte zero sentinel record from an `.eh_frame` chunk before concatenation."""

    pos = 0
    n = len(data)
    while pos + 4 <= n:
        length = struct.unpack_from('<I', data, pos)[0]
        if length == 0:
            return data[:pos]
        if length == 0xFFFFFFFF:
            # 64-bit DWARF record length (rare).
            if pos + 12 > n:
                break
            length64 = struct.unpack_from('<Q', data, pos + 4)[0]
            pos += 12 + length64
        else:
            pos += 4 + length
    return data


def _read_eh_ptr(buf: bytes, pos: int, enc: int, field_vaddr: int) -> tuple[int, int]:
    fmt = enc & 0x0F
    rel = enc & 0x70
    if fmt == DW_EH_PE_ABSPTR or fmt == 0x04:  # absptr / udata8
        val = struct.unpack_from('<Q', buf, pos)[0]
        pos += 8
    elif fmt == 0x0C:  # sdata8
        val = struct.unpack_from('<q', buf, pos)[0]
        pos += 8
    elif fmt == DW_EH_PE_UDATA4:
        val = struct.unpack_from('<I', buf, pos)[0]
        pos += 4
    elif fmt == DW_EH_PE_SDATA4:
        val = struct.unpack_from('<i', buf, pos)[0]
        pos += 4
    else:
        raise ValueError(f'unsupported DW_EH_PE encoding: {enc:#x}')

    if rel == DW_EH_PE_PCREL:
        return (field_vaddr + val) & 0xFFFFFFFFFFFFFFFF, pos
    return val & 0xFFFFFFFFFFFFFFFF, pos


def parse_eh_frame_fdes(eh_frame_bytes: bytes, eh_frame_vaddr: int) -> list[tuple[int, int]]:
    """
    Walk a linked, relocated `.eh_frame` section and extract `(initial_loc_vaddr, fde_vaddr)` for every FDE so
    `.eh_frame_hdr` can build its binary-search unwind index.
    """

    cie_fde_enc: dict[int, int] = {}
    out: list[tuple[int, int]] = []
    pos = 0
    n = len(eh_frame_bytes)
    while pos + 4 <= n:
        rec_start = pos
        length = struct.unpack_from('<I', eh_frame_bytes, pos)[0]
        if length == 0:
            break
        rec_end = pos + 4 + length
        if rec_end > n or length < 4:
            break
        cie_id = struct.unpack_from('<I', eh_frame_bytes, pos + 4)[0]
        if cie_id == 0:
            # Parse CIE to discover the FDE pointer encoding ('R' augmentation).
            p = pos + 8
            ver = eh_frame_bytes[p]
            p += 1
            aug_end = eh_frame_bytes.index(0, p)
            aug = eh_frame_bytes[p:aug_end].decode('ascii', errors='replace')
            p = aug_end + 1
            if ver >= 4:
                p += 2  # address_size + segment_size
            _, p = _decode_uleb128(eh_frame_bytes, p)  # code_align
            _, p = _decode_sleb128(eh_frame_bytes, p)  # data_align
            if ver == 1:
                p += 1
            else:
                _, p = _decode_uleb128(eh_frame_bytes, p)
            fde_enc = DW_EH_PE_ABSPTR
            if aug.startswith('z'):
                _, p = _decode_uleb128(eh_frame_bytes, p)  # aug_len
                for ch in aug[1:]:
                    if ch == 'R':
                        fde_enc = eh_frame_bytes[p]
                        p += 1
                    elif ch == 'L':
                        p += 1
                    elif ch == 'P':
                        p_enc = eh_frame_bytes[p]
                        p += 1
                        _, p = _read_eh_ptr(eh_frame_bytes, p, p_enc, eh_frame_vaddr + p)
            cie_fde_enc[rec_start] = fde_enc
        else:
            cie_off = (pos + 4) - cie_id
            fde_enc = cie_fde_enc.get(cie_off, DW_EH_PE_PCREL_SDATA4)
            pc_field_off = pos + 8
            init_loc, _ = _read_eh_ptr(eh_frame_bytes, pc_field_off, fde_enc, eh_frame_vaddr + pc_field_off)
            out.append((init_loc, eh_frame_vaddr + rec_start))
        pos = rec_end
    return out


def encode_eh_frame_hdr(
        eh_frame_vaddr: int,
        eh_frame_hdr_vaddr: int,
        fde_entries: ta.Sequence[tuple[int, int]],
) -> bytes:
    """
    Encode the LSB `.eh_frame_hdr` v1 binary-search index (`PT_GNU_EH_FRAME`) for `libgcc_s` / `libunwind` / `gdb`.
    """

    sorted_fdes = sorted(fde_entries, key=lambda pair: pair[0])
    out = bytearray()
    # version=1, eh_frame_ptr_enc=pcrel|sdata4, fde_count_enc=udata4, table_enc=datarel|sdata4
    out.extend(bytes([1, DW_EH_PE_PCREL_SDATA4, DW_EH_PE_UDATA4, DW_EH_PE_DATAREL_SDATA4]))
    eh_ptr_rel = eh_frame_vaddr - (eh_frame_hdr_vaddr + 4)
    out.extend(struct.pack('<iI', eh_ptr_rel, len(sorted_fdes)))
    for init_loc, fde_va in sorted_fdes:
        out.extend(struct.pack('<ii', init_loc - eh_frame_hdr_vaddr, fde_va - eh_frame_hdr_vaddr))
    return bytes(out)
