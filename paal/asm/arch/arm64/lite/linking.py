import struct
import typing as ta

from ....lite.errors import RelocationError
from ....lite.relocations import RelocationKind
from .fields import Arm64RelocationKind


##


_PACK_I32_INTO = struct.Struct('<i').pack_into
_PACK_U32_INTO = struct.Struct('<I').pack_into
_PACK_U64_INTO = struct.Struct('<Q').pack_into
_UNPACK_U32_FROM = struct.Struct('<I').unpack_from

_ARM_CALL26 = Arm64RelocationKind.CALL26
_ARM_JUMP26 = Arm64RelocationKind.JUMP26
_ARM_CONDBR19 = Arm64RelocationKind.CONDBR19
_ARM_ADR_PAGE21 = Arm64RelocationKind.ADR_PAGE21
_ARM_ADD_LO12 = Arm64RelocationKind.ADD_LO12
_ARM_ABS64 = Arm64RelocationKind.ABS64
_ARM_ABS32 = Arm64RelocationKind.ABS32
_ARM_PREL32 = Arm64RelocationKind.PREL32
_ARM_LDST_SCALES: ta.Mapping[RelocationKind, int] = frozendict({
    Arm64RelocationKind.LDST8_LO12: 1,
    Arm64RelocationKind.LDST16_LO12: 2,
    Arm64RelocationKind.LDST32_LO12: 4,
    Arm64RelocationKind.LDST64_LO12: 8,
    Arm64RelocationKind.LDST128_LO12: 16,
})


def apply_arm64_relocation(
        buf: bytearray,
        offset: int,
        kind: RelocationKind,
        addend: int,
        symbol_addr: int,
        field_addr: int,
) -> None:
    """Apply one arm64 relocation by patching `buf` in place at `offset`."""

    if kind is _ARM_CALL26 or kind is _ARM_JUMP26:
        delta = symbol_addr + addend - field_addr
        if (delta & 3) != 0 or not (-0x8000000 <= delta < 0x8000000):
            raise ValueError('branch target out of range')
        word = _UNPACK_U32_FROM(buf, offset)[0]
        _PACK_U32_INTO(buf, offset, (word & 0xfc000000) | ((delta >> 2) & 0x03ffffff))
    elif kind is _ARM_CONDBR19:
        delta = symbol_addr + addend - field_addr
        if (delta & 3) != 0 or not (-0x100000 <= delta < 0x100000):
            raise ValueError('conditional branch target out of range')
        word = _UNPACK_U32_FROM(buf, offset)[0]
        _PACK_U32_INTO(buf, offset, (word & 0xff00001f) | (((delta >> 2) & 0x7ffff) << 5))
    elif kind is _ARM_ADR_PAGE21:
        imm = ((symbol_addr + addend) >> 12) - (field_addr >> 12)
        if not (-0x100000 <= imm < 0x100000):
            raise ValueError('adrp page offset out of range')
        field = imm & 0x1fffff
        word = _UNPACK_U32_FROM(buf, offset)[0]
        _PACK_U32_INTO(
            buf,
            offset,
            (word & 0x9f00001f) | ((field & 0b11) << 29) | ((field >> 2) << 5),
        )
    elif kind is _ARM_ADD_LO12:
        word = _UNPACK_U32_FROM(buf, offset)[0]
        _PACK_U32_INTO(buf, offset, (word & 0xffc003ff) | (((symbol_addr + addend) & 0xfff) << 10))
    elif (scale := _ARM_LDST_SCALES.get(kind)) is not None:
        lo12 = (symbol_addr + addend) & 0xfff
        if lo12 % scale != 0:
            raise ValueError('ldst lo12 offset misaligned')
        word = _UNPACK_U32_FROM(buf, offset)[0]
        _PACK_U32_INTO(buf, offset, (word & 0xffc003ff) | ((lo12 // scale) << 10))
    elif kind is _ARM_ABS64:
        _PACK_U64_INTO(buf, offset, (symbol_addr + addend) & 0xffffffffffffffff)
    elif kind is _ARM_ABS32:
        val = symbol_addr + addend
        if not (-0x80000000 <= val < 0x100000000):
            raise ValueError('abs32 address out of range')
        _PACK_U32_INTO(buf, offset, val & 0xffffffff)
    elif kind is _ARM_PREL32:
        delta = symbol_addr + addend - field_addr
        if not (-0x80000000 <= delta < 0x80000000):
            raise ValueError('prel32 displacement out of range')
        _PACK_I32_INTO(buf, offset, delta)
    else:
        raise RelocationError(f'arm64 in-memory linker cannot apply {kind}')
