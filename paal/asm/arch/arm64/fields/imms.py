"""Immediate, bitmask, wide-move, and shift-amount operand fields for arm64."""
import typing as ta

from .....utils import check
from .....utils import dataclasses as dc
from ....relocations import SymbolRef
from ....relocations import SymbolRefModifier
from ..immediates import decode_logical_immediate
from ..immediates import encode_logical_immediate
from ..immediates import movz_chunk
from ..lite.fields import Arm64RelocationKind
from ..operands import Arm64ShiftedImmediate
from .base import Arm64OperandField
from .base import EncodedOperand
from .base import reloc


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class ImmField(Arm64OperandField):
    """A plain unsigned immediate field (brk #imm, hint #imm, lsr/asr shift amounts, ...)."""

    shift: int
    bits: int
    limit: int | None = None  # exclusive upper bound when tighter than the field width

    @property
    def bit_mask(self) -> int:
        return ((1 << self.bits) - 1) << self.shift

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, int) or isinstance(v, bool):
            return False
        hi = self.limit if self.limit is not None else (1 << self.bits)
        return 0 <= v < hi

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.isinstance(v, int) << self.shift, None

    def decode(self, word: int) -> ta.Any:
        return (word >> self.shift) & ((1 << self.bits) - 1)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class MovImmField(Arm64OperandField):
    """The movz/movn/movk `#imm16, lsl #hw*16` operand; hw is limited to 0..1 for 32-bit forms."""

    width: int

    @property
    def bit_mask(self) -> int:
        return (0xffff << 5) | ((0b11 if self.width == 64 else 0b01) << 21)

    def _as_shifted(self, v: ta.Any) -> Arm64ShiftedImmediate | None:
        if isinstance(v, int) and not isinstance(v, bool):
            if 0 <= v <= 0xffff:
                return Arm64ShiftedImmediate(v, 0)
            return None
        if isinstance(v, Arm64ShiftedImmediate):
            if v.value <= 0xffff and v.shift % 16 == 0 and v.shift < self.width:
                return v
            return None
        return None

    def matches(self, v: ta.Any) -> bool:
        return self._as_shifted(v) is not None

    def encode(self, v: ta.Any) -> EncodedOperand:
        si = check.not_none(self._as_shifted(v))
        return (si.value << 5) | ((si.shift // 16) << 21), None

    def decode(self, word: int) -> ta.Any:
        imm16 = (word >> 5) & 0xffff
        hw = (word >> 21) & 0b11
        if hw == 0:
            return imm16
        return Arm64ShiftedImmediate(imm16, hw * 16)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class MovWideAliasField(Arm64OperandField):
    """
    The immediate of the `mov Rd, #imm` wide-move aliases: matches plain ints representable as a single movz
    (negated=False) or movn (negated=True), encoding into imm16/hw and decoding back to the plain value.
    """

    width: int
    negated: bool

    @property
    def bit_mask(self) -> int:
        return (0xffff << 5) | ((0b11 if self.width == 64 else 0b01) << 21)

    def _match(self, v: ta.Any) -> tuple[int, int] | None:
        if not isinstance(v, int) or isinstance(v, bool):
            return None
        width = self.width
        if not -(1 << (width - 1)) <= v < (1 << width):
            return None
        masked = v & ((1 << width) - 1)  # a negative `mov #imm` means its width-masked bit pattern
        if self.negated:
            masked ^= (1 << width) - 1
        return movz_chunk(masked, width=width)

    def matches(self, v: ta.Any) -> bool:
        return self._match(v) is not None

    def encode(self, v: ta.Any) -> EncodedOperand:
        imm16, shift = check.not_none(self._match(v))
        return (imm16 << 5) | ((shift // 16) << 21), None

    def decode(self, word: int) -> ta.Any:
        imm16 = (word >> 5) & 0xffff
        hw = (word >> 21) & 0b11
        v = imm16 << (hw * 16)
        if self.negated:
            v ^= (1 << self.width) - 1
        return v


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class LogicalImmField(Arm64OperandField):
    """The 13-bit (12 for 32-bit forms, with N pinned to 0 by the spec mask) bitmask immediate."""

    width: int

    @property
    def bit_mask(self) -> int:
        return ((1 << (13 if self.width == 64 else 12)) - 1) << 10

    def _masked(self, v: ta.Any) -> int | None:
        if not isinstance(v, int) or isinstance(v, bool):
            return None
        if not -(1 << (self.width - 1)) <= v < (1 << self.width):
            return None
        return v & ((1 << self.width) - 1)  # a negative immediate means its width-masked bit pattern (gas/llvm accept)

    def matches(self, v: ta.Any) -> bool:
        m = self._masked(v)
        return m is not None and encode_logical_immediate(m, width=self.width) is not None

    def encode(self, v: ta.Any) -> EncodedOperand:
        field = check.not_none(encode_logical_immediate(check.not_none(self._masked(v)), width=self.width))
        return field << 10, None

    def decode(self, word: int) -> ta.Any:
        field = (word >> 10) & ((1 << (13 if self.width == 64 else 12)) - 1)
        return decode_logical_immediate(field, width=self.width)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class AddSubImmField(Arm64OperandField):
    """
    The add/sub 12-bit immediate with its optional `lsl #12`, also accepting `#:lo12:sym` page-offset symbol
    references (which become ADD_LO12 relocations).
    """

    @property
    def bit_mask(self) -> int:
        return (0xfff << 10) | (1 << 22)

    def matches(self, v: ta.Any) -> bool:
        if isinstance(v, SymbolRef):
            return v.modifier in (
                SymbolRefModifier.PAGEOFF,
                SymbolRefModifier.TPREL_HI12,
                SymbolRefModifier.TPREL_LO12_NC,
            )
        if isinstance(v, Arm64ShiftedImmediate):
            return v.value <= 0xfff and v.shift in (0, 12)
        if isinstance(v, int) and not isinstance(v, bool):
            return 0 <= v <= 0xfff or ((v & 0xfff) == 0 and 0 <= (v >> 12) <= 0xfff)
        return False

    def encode(self, v: ta.Any) -> EncodedOperand:
        if isinstance(v, SymbolRef):
            if v.modifier is SymbolRefModifier.TPREL_HI12:
                return 1 << 22, reloc(Arm64RelocationKind.TLSLE_ADD_TPREL_HI12, v)
            if v.modifier is SymbolRefModifier.TPREL_LO12_NC:
                return 0, reloc(Arm64RelocationKind.TLSLE_ADD_TPREL_LO12_NC, v)
            return 0, reloc(Arm64RelocationKind.ADD_LO12, v)
        if isinstance(v, Arm64ShiftedImmediate):
            return (v.value << 10) | ((1 << 22) if v.shift == 12 else 0), None
        iv = check.isinstance(v, int)
        if 0 <= iv <= 0xfff:
            return iv << 10, None
        return ((iv >> 12) << 10) | (1 << 22), None

    def decode(self, word: int) -> ta.Any:
        imm = (word >> 10) & 0xfff
        if (word >> 22) & 1:
            return Arm64ShiftedImmediate(imm, 12)
        return imm


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class ShiftAmountField(Arm64OperandField):
    """
    The shift amount of the lsl-immediate alias of ubfm: a single value spread across both immr and imms
    (immr = -shift mod width, imms = width-1-shift).
    """

    width: int

    @property
    def bit_mask(self) -> int:
        return (0x3f << 16) | (0x3f << 10)

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, int) or isinstance(v, bool):
            return False
        return 0 < v < self.width

    def encode(self, v: ta.Any) -> EncodedOperand:
        s = check.isinstance(v, int)
        return ((-s % self.width) << 16) | ((self.width - 1 - s) << 10), None

    def decode(self, word: int) -> ta.Any:
        return self.width - 1 - ((word >> 10) & 0x3f)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class BitHighField(Arm64OperandField):
    """The high half (bits 32..63) of tbz/tbnz's bit index, stored in b40 (bits 23:19) with b5 pinned to 1."""

    @property
    def bit_mask(self) -> int:
        return 0x1f << 19

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, int) and not isinstance(v, bool) and 32 <= v < 64

    def encode(self, v: ta.Any) -> EncodedOperand:
        return (check.isinstance(v, int) - 32) << 19, None

    def decode(self, word: int) -> ta.Any:
        return 32 + ((word >> 19) & 0x1f)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class VecRShiftField(Arm64OperandField):
    """NEON right-shift immediate (`1..width`), stored as `(width - shift) & (width - 1)` starting at bit 16."""

    width: int

    @property
    def bit_mask(self) -> int:
        return (self.width - 1) << 16

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= self.width

    def encode(self, v: ta.Any) -> EncodedOperand:
        s = check.isinstance(v, int)
        return ((self.width - s) & (self.width - 1)) << 16, None

    def decode(self, word: int) -> int:
        return self.width - ((word >> 16) & (self.width - 1))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class VecModImmField(Arm64OperandField):
    """
    NEON modified immediate `#imm8{, lsl #shift}` for `movi`/`mvni`: `imm8` splits across `a:b:c` (bits 18:16) and
    `d:e:f:g:h` (bits 9:5); `shifts` is 1 (`.16b`, shift 0 only), 2 (`.8h`, shift 0/8 in bit 13), or 4 (`.4s`,
    shift 0/8/16/24 in bits 14:13).
    """

    shifts: int

    def __post_init__(self) -> None:
        check.arg(self.shifts in (1, 2, 4))

    @property
    def bit_mask(self) -> int:
        shift_mask = ((self.shifts - 1) << 13) if self.shifts > 1 else 0
        return (0x7 << 16) | (0x1f << 5) | shift_mask

    def _as_parts(self, v: ta.Any) -> tuple[int, int] | None:
        if isinstance(v, int) and not isinstance(v, bool):
            if 0 <= v <= 0xff:
                return v, 0
            return None
        if isinstance(v, Arm64ShiftedImmediate):
            if 0 <= v.value <= 0xff and (v.shift & 7) == 0 and (v.shift >> 3) < self.shifts:
                return v.value, v.shift >> 3
            return None
        return None

    def matches(self, v: ta.Any) -> bool:
        return self._as_parts(v) is not None

    def encode(self, v: ta.Any) -> EncodedOperand:
        imm8, sh = check.not_none(self._as_parts(v))
        return (((imm8 >> 5) & 0x7) << 16) | ((imm8 & 0x1f) << 5) | (sh << 13), None

    def decode(self, word: int) -> int | Arm64ShiftedImmediate:
        imm8 = (((word >> 16) & 0x7) << 5) | ((word >> 5) & 0x1f)
        sh = ((word >> 13) & (self.shifts - 1)) if self.shifts > 1 else 0
        if sh == 0:
            return imm8
        return Arm64ShiftedImmediate(imm8, sh * 8)
