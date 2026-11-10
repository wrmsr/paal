"""
The amd64 ModRM/SIB/displacement machinery - the part where rsp/rbp/r12/r13 hide their special cases, kept in one place
for both directions. Encoding turns an r/m operand (register or memory) into the mod/rm/sib/disp bytes plus the
rex.X/rex.B contributions and any displacement relocation; decoding reverses it.

Displacement relocations carry the x86 pc-relative addend convention: R_X86_64_PC32-style references resolve against the
end of the instruction, so the stored addend is the symbol addend minus 4 minus the count of instruction bytes trailing
the displacement field (the immediate, if any).
"""
import dataclasses as dc

from ...utils import check
from ..bits import fits_sint
from ..bits import sign_extend
from ..errors import DecodingError
from ..errors import EncodingError
from ..relocations import Relocation
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier
from .operands import RIP
from .operands import Amd64Memory
from .registers import Amd64Register
from .registers import Amd64RegisterClass
from .registers import find_register
from .relocationkinds import Amd64RelocationKind


##


@dc.dataclass(frozen=True)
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
        out = bytes([(self.mod << 6) | (reg_low3 << 3) | self.rm])
        if self.sib is not None:
            out += bytes([self.sib])
        return out + self.disp


def _log2_scale(scale: int) -> int:
    return {1: 0, 2: 1, 4: 2, 8: 3}[scale]


def encode_register_rm(reg: Amd64Register) -> EncodedRm:
    return EncodedRm(rex_x=0, rex_b=(reg.number >> 3) & 1, mod=0b11, rm=reg.number & 0b111, sib=None, disp=b'')


def _pc32_reloc(ref: SymbolRef, *, trailing: int) -> Relocation:
    if ref.modifier is SymbolRefModifier.PLAIN:
        kind = Amd64RelocationKind.PC32
    elif ref.modifier is SymbolRefModifier.GOTPCREL:
        kind = Amd64RelocationKind.GOTPCREL
    else:
        raise EncodingError(f'unsupported memory symbol modifier: {ref.modifier.name}')
    # the disp32 field follows the 1-byte ModRM (rip-relative addressing never has a SIB), so the relocation
    # applies one byte past the start of the modrm/sib/disp blob
    return Relocation(1, kind, ref.name, ref.addend - 4 - trailing)


def encode_memory_rm(m: Amd64Memory, *, trailing: int) -> EncodedRm:
    if m.is_rip_relative:
        if isinstance(m.disp, SymbolRef):
            reloc = _pc32_reloc(m.disp, trailing=trailing)
            return EncodedRm(0, 0, 0b00, 0b101, None, b'\x00\x00\x00\x00', reloc)
        return EncodedRm(0, 0, 0b00, 0b101, None, _i32(m.disp))

    if isinstance(m.disp, SymbolRef):
        raise EncodingError('symbolic displacement requires rip-relative addressing')

    disp = m.disp
    has_base = m.base is not None
    has_index = m.index is not None

    if not has_base:
        # no base: SIB with base field 0b101 and mod=00 means disp32 (+ optional scaled index)
        if has_index:
            index = check.not_none(m.index)
            index_low = index.number & 0b111
            rex_x = (index.number >> 3) & 1
            scale = _log2_scale(m.scale)
        else:
            index_low = 0b100  # no index
            rex_x = 0
            scale = 0
        sib = (scale << 6) | (index_low << 3) | 0b101
        return EncodedRm(rex_x, 0, 0b00, 0b100, sib, _i32(disp))

    if not has_index and m.base is not None and (m.base.number & 0b111) != 0b100:
        # no SIB needed (base is not rsp/r12)
        base_low = m.base.number & 0b111
        rex_b = (m.base.number >> 3) & 1
        mod, dispb = _mod_disp(disp, base_low)
        return EncodedRm(0, rex_b, mod, base_low, None, dispb)

    # SIB form (base is rsp/r12, or an index is present)
    base = check.not_none(m.base)
    base_low = base.number & 0b111
    rex_b = (base.number >> 3) & 1
    if has_index:
        index = check.not_none(m.index)
        index_low = index.number & 0b111
        rex_x = (index.number >> 3) & 1
        scale = _log2_scale(m.scale)
    else:
        index_low = 0b100  # no index
        rex_x = 0
        scale = 0
    mod, dispb = _mod_disp(disp, base_low)
    sib = (scale << 6) | (index_low << 3) | base_low
    return EncodedRm(rex_x, rex_b, mod, 0b100, sib, dispb)


def _mod_disp(disp: int, base_low: int) -> tuple[int, bytes]:
    if disp == 0 and base_low != 0b101:
        return 0b00, b''  # rbp/r13 base cannot use mod=00 (means rip/disp32), so they fall through to disp8
    if fits_sint(disp, 8):
        return 0b01, _i8(disp)
    return 0b10, _i32(disp)


def _i8(v: int) -> bytes:
    return sign_extend(v, 8).to_bytes(1, 'little', signed=True)


def _i32(v: int) -> bytes:
    # a displacement is at most 32 bits, sign-extended: a wider one is an error here, not a silent truncation (docs/50)
    if not fits_sint(v, 32):
        raise ValueError(f'displacement {v:#x} does not fit in 32 bits')
    return sign_extend(v, 32).to_bytes(4, 'little', signed=True)


##


@dc.dataclass(frozen=True)
class DecodedRm:
    rm: Amd64Register | Amd64Memory
    length: int  # bytes consumed (modrm + sib + disp)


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

    if pos >= len(data):
        raise DecodingError('truncated modrm')
    modrm = data[pos]
    mod = modrm >> 6
    rm = modrm & 0b111
    p = pos + 1

    if mod == 0b11:
        number = (rex_b << 3) | rm
        return DecodedRm(find_register(rm_class, gpr_width, number), p - pos)

    base: Amd64Register | None = None
    index: Amd64Register | None = None
    scale = 1

    if rm == 0b100:
        if p >= len(data):
            raise DecodingError('truncated sib')
        sib = data[p]
        p += 1
        sc = sib >> 6
        index_field = (rex_x << 3) | ((sib >> 3) & 0b111)
        base_field = (rex_b << 3) | (sib & 0b111)
        if (sib >> 3) & 0b111 != 0b100:
            index = find_register(Amd64RegisterClass.GPR, 64, index_field)
            scale = 1 << sc
        if (sib & 0b111) == 0b101 and mod == 0b00:
            disp, p = _read_i32(data, p)
            return DecodedRm(Amd64Memory(None, index, scale, disp), p - pos)
        base = find_register(Amd64RegisterClass.GPR, 64, base_field)
    elif rm == 0b101 and mod == 0b00:
        disp, p = _read_i32(data, p)
        return DecodedRm(Amd64Memory(RIP, None, 1, disp), p - pos)
    else:
        base = find_register(Amd64RegisterClass.GPR, 64, (rex_b << 3) | rm)

    if mod == 0b00:
        disp = 0
    elif mod == 0b01:
        if p >= len(data):
            raise DecodingError('truncated disp8')
        disp = sign_extend(data[p], 8)
        p += 1
    else:
        disp, p = _read_i32(data, p)

    return DecodedRm(Amd64Memory(base, index, scale, disp), p - pos)


def _read_i32(data: bytes, p: int) -> tuple[int, int]:
    if p + 4 > len(data):
        raise DecodingError('truncated disp32')
    return sign_extend(int.from_bytes(data[p:p + 4], 'little'), 32), p + 4
