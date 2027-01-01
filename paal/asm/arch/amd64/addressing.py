"""
The amd64 ModRM/SIB/displacement machinery - the part where rsp/rbp/r12/r13 hide their special cases, kept in one place
for both directions. Encoding turns an r/m operand (register or memory) into the mod/rm/sib/disp bytes plus the
rex.X/rex.B contributions and any displacement relocation; decoding reverses it.

Displacement relocations carry the x86 pc-relative addend convention: R_X86_64_PC32-style references resolve against the
end of the instruction, so the stored addend is the symbol addend minus 4 minus the count of instruction bytes trailing
the displacement field (the immediate, if any).
"""
import struct
import typing as ta

from ....utils import dataclasses as dc
from ...errors import DecodingError
from ...errors import EncodingError
from ...labels import Label
from ...relocations import Relocation
from ...relocations import SymbolRef
from ...relocations import SymbolRefModifier
from .operands import RIP
from .operands import Amd64Memory
from .registers import Amd64Register
from .registers import Amd64RegisterClass
from .registers import find_register_table
from .relocationkinds import Amd64RelocationKind


##


_BYTES: tuple[bytes, ...] = tuple(bytes([b]) for b in range(256))
_PACK_I32 = struct.Struct('<i').pack
_PACK_B_I32 = struct.Struct('<Bi').pack
_PACK_BB_I32 = struct.Struct('<BBi').pack
_UNPACK_I32 = struct.Struct('<i').unpack_from
_LOG2_SCALE: tuple[int, ...] = (0, 0, 1, 0, 2, 0, 0, 0, 3)
_RIP_SYM_MODRM: tuple[bytes, ...] = tuple(bytes((0x05 | (r << 3), 0, 0, 0, 0)) for r in range(8))
_GPR64_REGS: tuple[Amd64Register, ...] = find_register_table(Amd64RegisterClass.GPR, 64)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class EncodedRm:
    rex_x: int
    rex_b: int
    mod: int
    rm: int
    sib: int | None
    disp: bytes
    # relocation for a symbolic displacement, at an offset relative to the start of the modrm byte
    relocation: Relocation | None = None

    def modrm_sib_disp(self, reg_low3: int) -> bytes:
        out = _BYTES[(self.mod << 6) | (reg_low3 << 3) | self.rm]
        if self.sib is not None:
            out += _BYTES[self.sib]
        return out + self.disp


def _log2_scale(scale: int) -> int:
    return _LOG2_SCALE[scale]


# EncodedRm's fields, as the encoder takes them: a plain tuple, which costs a fraction of the dataclass to make
MemoryRm: ta.TypeAlias = tuple[int, int, int, int, int | None, bytes, Relocation | None]


def encode_register_rm(reg: Amd64Register) -> EncodedRm:
    return EncodedRm(rex_x=0, rex_b=(reg.number >> 3) & 1, mod=0b11, rm=reg.number & 0b111, sib=None, disp=b'')


def _pc32_reloc(ref: SymbolRef, *, trailing: int) -> Relocation:
    if ref.modifier is SymbolRefModifier.PLAIN:
        kind = Amd64RelocationKind.PC32
    elif ref.modifier is SymbolRefModifier.GOTPCREL:
        kind = Amd64RelocationKind.GOTPCREL
    elif ref.modifier is SymbolRefModifier.GOTTPOFF:
        kind = Amd64RelocationKind.GOTTPOFF
    elif ref.modifier is SymbolRefModifier.TLVP:
        kind = Amd64RelocationKind.TLVP
    else:
        raise EncodingError(f'unsupported memory symbol modifier: {ref.modifier.name}')
    # the disp32 field follows the 1-byte ModRM (rip-relative addressing never has a SIB), so the relocation
    # applies one byte past the start of the modrm/sib/disp blob
    return Relocation(1, kind, ref.name, ref.addend - 4 - trailing)


def _disp32_sym_reloc(ref: SymbolRef, *, disp_offset: int) -> Relocation:
    if ref.modifier is SymbolRefModifier.TPOFF:
        return Relocation(disp_offset, Amd64RelocationKind.TPOFF32, ref.name, ref.addend)
    raise EncodingError(f'symbolic displacement requires rip-relative addressing: {ref!r}')


def encode_memory_rm(m: Amd64Memory, *, trailing: int) -> EncodedRm:
    return EncodedRm(*memory_rm(m, trailing))


def memory_rm(m: Amd64Memory, trailing: int) -> MemoryRm:
    disp = m.disp
    base = m.base

    if base is RIP:
        if isinstance(disp, SymbolRef):
            return 0, 0, 0b00, 0b101, None, b'\x00\x00\x00\x00', _pc32_reloc(disp, trailing=trailing)
        if isinstance(disp, Label):
            raise EncodingError('unpatched label displacement')
        return 0, 0, 0b00, 0b101, None, _i32(disp), None

    sym_disp: SymbolRef | None = None
    if type(disp) is not int:
        if isinstance(disp, SymbolRef):
            sym_disp = disp
        else:
            raise EncodingError('symbolic displacement requires rip-relative addressing')

    index = m.index

    if base is None:
        # no base: SIB with base field 0b101 and mod=00 means disp32 (+ optional scaled index)
        if index is not None:
            index_low = index.number & 0b111
            rex_x = (index.number >> 3) & 1
            scale = _LOG2_SCALE[m.scale]
        else:
            index_low = 0b100  # no index
            rex_x = 0
            scale = 0
        sib = (scale << 6) | (index_low << 3) | 0b101
        if sym_disp is not None:
            return rex_x, 0, 0b00, 0b100, sib, b'\x00\x00\x00\x00', _disp32_sym_reloc(sym_disp, disp_offset=2)
        return rex_x, 0, 0b00, 0b100, sib, _i32(ta.cast(int, disp)), None

    base_low = base.number & 0b111
    rex_b = (base.number >> 3) & 1

    if index is None and base_low != 0b100:
        # no SIB needed (base is not rsp/r12)
        if sym_disp is not None:
            return 0, rex_b, 0b10, base_low, None, b'\x00\x00\x00\x00', _disp32_sym_reloc(sym_disp, disp_offset=1)
        mod, dispb = _mod_disp(ta.cast(int, disp), base_low)
        return 0, rex_b, mod, base_low, None, dispb, None

    # SIB form (base is rsp/r12, or an index is present)
    if index is not None:
        index_low = index.number & 0b111
        rex_x = (index.number >> 3) & 1
        scale = _LOG2_SCALE[m.scale]
    else:
        index_low = 0b100  # no index
        rex_x = 0
        scale = 0
    sib = (scale << 6) | (index_low << 3) | base_low
    if sym_disp is not None:
        return rex_x, rex_b, 0b10, 0b100, sib, b'\x00\x00\x00\x00', _disp32_sym_reloc(sym_disp, disp_offset=2)
    mod, dispb = _mod_disp(ta.cast(int, disp), base_low)
    return rex_x, rex_b, mod, 0b100, sib, dispb, None


def memory_rm_bytes(m: Amd64Memory, reg_low3: int, trailing: int) -> tuple[int, bytes, Relocation | None]:
    """Direct ModRM+SIB+disp byte assembly returning (rex_xb_bits, blob, optional relocation)."""

    disp = m.disp
    base = m.base
    reg_bits = reg_low3 << 3

    if base is RIP:
        if type(disp) is int:
            if -0x80000000 <= disp < 0x80000000:
                return 0, _PACK_B_I32(0x05 | reg_bits, disp), None
            raise ValueError(f'displacement {disp:#x} does not fit in 32 bits')
        if isinstance(disp, SymbolRef):
            return 0, _RIP_SYM_MODRM[reg_low3], _pc32_reloc(disp, trailing=trailing)
        if isinstance(disp, Label):
            raise EncodingError('unpatched label displacement')
        if -0x80000000 <= disp < 0x80000000:
            return 0, _PACK_B_I32(0x05 | reg_bits, disp), None
        raise ValueError(f'displacement {disp:#x} does not fit in 32 bits')

    sym_disp: SymbolRef | None = None
    if type(disp) is not int:
        if isinstance(disp, SymbolRef):
            sym_disp = disp
        else:
            raise EncodingError('symbolic displacement requires rip-relative addressing')

    index = m.index

    if base is None:
        if index is not None:
            idx_num = index.number
            rex_xb = ((idx_num >> 3) & 1) << 1
            sib = (_LOG2_SCALE[m.scale] << 6) | ((idx_num & 0b111) << 3) | 0b101
        else:
            rex_xb = 0
            sib = 0x25
        if sym_disp is not None:
            return rex_xb, _PACK_BB_I32(0x04 | reg_bits, sib, 0), _disp32_sym_reloc(sym_disp, disp_offset=2)
        idisp = ta.cast(int, disp)
        if -0x80000000 <= idisp < 0x80000000:
            return rex_xb, _PACK_BB_I32(0x04 | reg_bits, sib, idisp), None
        raise ValueError(f'displacement {idisp:#x} does not fit in 32 bits')

    base_num = base.number
    base_low = base_num & 0b111
    rex_b = (base_num >> 3) & 1

    if index is None and base_low != 0b100:
        if sym_disp is not None:
            return rex_b, _PACK_B_I32(0x80 | reg_bits | base_low, 0), _disp32_sym_reloc(sym_disp, disp_offset=1)
        idisp = ta.cast(int, disp)
        if idisp == 0 and base_low != 0b101:
            return rex_b, _BYTES[reg_bits | base_low], None
        if -0x80 <= idisp < 0x80:
            return rex_b, bytes((0x40 | reg_bits | base_low, idisp & 0xff)), None
        if -0x80000000 <= idisp < 0x80000000:
            return rex_b, _PACK_B_I32(0x80 | reg_bits | base_low, idisp), None
        raise ValueError(f'displacement {idisp:#x} does not fit in 32 bits')

    if index is not None:
        idx_num = index.number
        rex_xb = (((idx_num >> 3) & 1) << 1) | rex_b
        sib = (_LOG2_SCALE[m.scale] << 6) | ((idx_num & 0b111) << 3) | base_low
    else:
        rex_xb = rex_b
        sib = 0x20 | base_low

    if sym_disp is not None:
        return rex_xb, _PACK_BB_I32(0x84 | reg_bits, sib, 0), _disp32_sym_reloc(sym_disp, disp_offset=2)
    idisp = ta.cast(int, disp)
    if idisp == 0 and base_low != 0b101:
        return rex_xb, bytes((0x04 | reg_bits, sib)), None
    if -0x80 <= idisp < 0x80:
        return rex_xb, bytes((0x44 | reg_bits, sib, idisp & 0xff)), None
    if -0x80000000 <= idisp < 0x80000000:
        return rex_xb, _PACK_BB_I32(0x84 | reg_bits, sib, idisp), None
    raise ValueError(f'displacement {idisp:#x} does not fit in 32 bits')


def _mod_disp(disp: int, base_low: int) -> tuple[int, bytes]:
    if disp == 0 and base_low != 0b101:
        return 0b00, b''  # rbp/r13 base cannot use mod=00 (means rip/disp32), so they fall through to disp8
    if -0x80 <= disp < 0x80:
        return 0b01, _BYTES[disp & 0xff]
    return 0b10, _i32(disp)


def _i32(v: int) -> bytes:
    # a displacement is at most 32 bits, sign-extended: a wider one is an error here, not a silent truncation (docs/50)
    if -0x80000000 <= v < 0x80000000:
        return _PACK_I32(v)
    raise ValueError(f'displacement {v:#x} does not fit in 32 bits')


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class DecodedRm:
    rm: Amd64Register | Amd64Memory
    length: int  # bytes consumed (modrm + sib + disp)


def decode_rm_fast(
        data: bytes,
        pos: int,
        n: int,
        rex_x: int,
        rex_b: int,
        rm_regs: tuple[Amd64Register, ...],
) -> tuple[Amd64Register | Amd64Memory, int]:
    """Decode ModRM+SIB+disp starting at data[pos], returning (operand, next_pos)."""

    if pos >= n:
        raise DecodingError('truncated modrm')
    modrm = data[pos]
    mod = modrm >> 6
    rm = modrm & 0b111
    p = pos + 1

    if mod == 0b11:
        return rm_regs[(rex_b << 3) | rm], p

    base: Amd64Register | None = None
    index: Amd64Register | None = None
    scale = 1

    if rm == 0b100:
        if p >= n:
            raise DecodingError('truncated sib')
        sib = data[p]
        p += 1
        idx_num = (rex_x << 3) | ((sib >> 3) & 0b111)
        if idx_num != 0b100:
            index = _GPR64_REGS[idx_num]
            scale = 1 << (sib >> 6)
        base_low = sib & 0b111
        if base_low == 0b101 and mod == 0b00:
            if p + 4 > n:
                raise DecodingError('truncated disp32')
            return Amd64Memory(None, index, scale, _UNPACK_I32(data, p)[0]), p + 4
        base = _GPR64_REGS[(rex_b << 3) | base_low]
    elif rm == 0b101 and mod == 0b00:
        if p + 4 > n:
            raise DecodingError('truncated disp32')
        return Amd64Memory(RIP, None, 1, _UNPACK_I32(data, p)[0]), p + 4
    else:
        base = _GPR64_REGS[(rex_b << 3) | rm]

    if mod == 0b00:
        disp = 0
    elif mod == 0b01:
        if p >= n:
            raise DecodingError('truncated disp8')
        b = data[p]
        disp = b - 256 if b >= 128 else b
        p += 1
    else:
        if p + 4 > n:
            raise DecodingError('truncated disp32')
        disp = _UNPACK_I32(data, p)[0]
        p += 4

    return Amd64Memory(base, index, scale, disp), p


def decode_rm(
        data: bytes,
        pos: int,
        *,
        rex_x: int,
        rex_b: int,
        gpr_width: int,
        rm_class: Amd64RegisterClass,
) -> DecodedRm:
    """Decodes the modrm byte at data[pos] (and any sib/disp) into an r/m operand."""

    rm, next_pos = decode_rm_fast(
        data,
        pos,
        len(data),
        rex_x,
        rex_b,
        find_register_table(rm_class, gpr_width),
    )
    return DecodedRm(rm, next_pos - pos)
