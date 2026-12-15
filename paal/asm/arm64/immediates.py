"""
arm64 immediate encoders: the 13-bit logical ('bitmask') immediates used by and/orr/eor/tst, and the wide-move
(movz/movn) match helpers behind the single-instruction `mov Rd, #imm` alias.

A logical immediate is a power-of-two-sized element (2..64 bits) that is a rotated run of ones, replicated to the
register width. The field is N:immr:imms - N and the leading-ones prefix of ~imms select the element size, imms's low
bits hold the run length minus one, and immr holds the right-rotation count.
"""
from ...utils import check
from ...utils import dataclasses as dc
from ..errors import DecodingError
from .operands import Arm64ShiftedImmediate


##


def _rotate_right(v: int, n: int, width: int) -> int:
    n %= width
    m = (1 << width) - 1
    return ((v >> n) | (v << (width - n))) & m


def encode_logical_immediate(value: int, *, width: int) -> int | None:
    """Returns the 13-bit N:immr:imms field encoding `value` at the given register width, or None if unencodable."""

    if width == 64:
        if value <= 0 or value >= 0xffff_ffff_ffff_ffff:
            return None
        v = value
    elif width == 32:
        if value <= 0 or value >= 0xffff_ffff:
            return None
        v = value | (value << 32)
    else:
        raise ValueError(f'invalid logical immediate width: {width}')

    # find the smallest repeating element size
    esize = 64
    if (v & 0xffff_ffff) == (v >> 32):
        esize = 32
        v &= 0xffff_ffff
        if (v & 0xffff) == (v >> 16):
            esize = 16
            v &= 0xffff
            if (v & 0xff) == (v >> 8):
                esize = 8
                v &= 0xff
                if (v & 0xf) == (v >> 4):
                    esize = 4
                    v &= 0xf
                    if (v & 0x3) == (v >> 2):
                        esize = 2
                        v &= 0x3

    ones = v.bit_count()
    tz = (v & -v).bit_length() - 1
    if (v >> tz) == (1 << ones) - 1:
        immr = (-tz) & (esize - 1)
    elif v & 1:
        inv = (~v) & ((1 << esize) - 1)
        tz0 = (inv & -inv).bit_length() - 1
        if (inv >> tz0) != (1 << (esize - ones)) - 1:
            return None
        immr = ones - tz0
    else:
        return None

    if esize == 64:
        return (1 << 12) | (immr << 6) | (ones - 1)
    return (immr << 6) | (((0x3f ^ ((esize << 1) - 1)) | (ones - 1)) & 0x3f)


def decode_logical_immediate(field: int, *, width: int) -> int:
    """Decodes a 13-bit N:immr:imms field to its value at the given register width."""

    check.arg(width in (32, 64))
    check.arg(0 <= field < (1 << 13))

    n = (field >> 12) & 1
    immr = (field >> 6) & 0x3f
    imms = field & 0x3f

    length = ((n << 6) | (~imms & 0x3f)).bit_length() - 1
    if length < 1:
        raise DecodingError(f'invalid logical immediate field: {field:#x}')
    esize = 1 << length
    if esize > width:
        raise DecodingError(f'logical immediate element size {esize} exceeds width {width}')

    levels = esize - 1
    s = imms & levels
    r = immr & levels
    if s == levels:
        raise DecodingError(f'invalid logical immediate field (all-ones run): {field:#x}')

    element = _rotate_right((1 << (s + 1)) - 1, r, esize)
    v = 0
    for off in range(0, width, esize):
        v |= element << off
    return v


def is_logical_immediate(value: int, *, width: int) -> bool:
    return encode_logical_immediate(value, width=width) is not None


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class WideMovMatch:
    mnemonic: str  # 'movz' or 'movn'
    imm: Arm64ShiftedImmediate


def movz_chunk(value: int, *, width: int) -> tuple[int, int] | None:
    """`match_movz`, as the bare (imm16, shift) of the match: what an encoder wants of it."""

    if width == 64:
        if value < 0 or value >= 0x1_0000_0000_0000_0000:
            return None
        if value <= 0xffff:
            return value, 0
        if (value & 0xffff) == 0:
            if value <= 0xffff_ffff:
                return value >> 16, 16
            if (value & 0xffff_ffff) == 0:
                if value <= 0xffff_ffff_ffff:
                    return value >> 32, 32
                if (value & 0xffff_ffff_ffff) == 0:
                    return value >> 48, 48
        return None

    if width == 32:
        if value < 0 or value >= 0x1_0000_0000:
            return None
        if value <= 0xffff:
            return value, 0
        if (value & 0xffff) == 0:
            return value >> 16, 16
        return None

    raise ValueError(f'invalid movz width: {width}')


def match_movz(value: int, *, width: int) -> WideMovMatch | None:
    """Matches values representable as a single movz: a 16-bit chunk at a 16-aligned shift, zeros elsewhere."""

    if (chunk := movz_chunk(value, width=width)) is not None:
        return WideMovMatch('movz', Arm64ShiftedImmediate(*chunk))
    return None


def match_movn(value: int, *, width: int) -> WideMovMatch | None:
    """Matches values representable as a single movn (movz of the complement)."""

    check.arg(width in (32, 64))
    if not 0 <= value < (1 << width):
        return None

    inv = value ^ ((1 << width) - 1)
    if (m := match_movz(inv, width=width)) is not None:
        return WideMovMatch('movn', m.imm)
    return None


def move_wide_preferred(field: int, *, width: int) -> bool:
    """
    True when a logical-immediate field's value could have been a single wide move (movz or movn), in which case
    `orr Rd, zr, #imm` does *not* disassemble as `mov` - assembling that `mov` spelling would pick the wide move and
    produce different bytes. This is llvm's value-level `isAnyMOVWMovAlias`, deliberately not the ARM ARM's
    field-arithmetic `MoveWidePreferred`, whose movn arm misses some rotations (e.g. 32-bit 0xfffffff0, S=27/R=28)
    and would break the print->reassemble byte round-trip; llvm-mc is the canonical oracle.
    """

    check.arg(width in (32, 64))

    try:
        value = decode_logical_immediate(field, width=width)
    except DecodingError:
        return False
    return match_movz(value, width=width) is not None or match_movn(value, width=width) is not None
