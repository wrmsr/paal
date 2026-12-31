"""DWARF CFI `.eh_frame` & LSB `.eh_frame_hdr` encoding and FDE parsing (amd64 & arm64)."""
import struct
import typing as ta

from ....utils import dataclasses as dc
from ...arches import Arch
from .leb128 import decode_sleb128
from .leb128 import decode_uleb128
from .leb128 import encode_sleb128
from .leb128 import encode_uleb128


##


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
            _, p = decode_uleb128(eh_frame_bytes, p)  # code_align
            _, p = decode_sleb128(eh_frame_bytes, p)  # data_align
            if ver == 1:
                p += 1
            else:
                _, p = decode_uleb128(eh_frame_bytes, p)
            fde_enc = DW_EH_PE_ABSPTR
            if aug.startswith('z'):
                _, p = decode_uleb128(eh_frame_bytes, p)  # aug_len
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
