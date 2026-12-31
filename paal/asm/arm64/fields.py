"""
The arm64 operand-field machinery: each instruction spec describes its operands as Arm64OperandField objects that know
(a) whether a candidate operand value matches the field (driving encode-time form selection), (b) how to encode a
matched value into instruction-word bits (possibly emitting a relocation), and (c) how to decode the bits back
into an operand value. Encoder and decoder are thereby two walks over the same declarations.

Every field exposes `bit_mask` - the word bits it owns - which lets specs compute their fixed-bit masks automatically:
anything no field owns must match the spec's fixed pattern exactly, so unallocated and mismatched encodings fail closed.
"""
import abc
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from ...utils.abstract import Abstract
from ..bits import fits_sint
from ..bits import sign_extend
from ..bits import to_unsigned
from ..errors import DecodingError
from ..errors import UnsupportedFeatureError
from ..lite.relocations import RelocationKind
from ..relocations import Relocation
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier
from .immediates import decode_logical_immediate
from .immediates import encode_logical_immediate
from .immediates import movz_chunk
from .lite.fields import Arm64RelocationKind
from .operands import Arm64Barrier
from .operands import Arm64BtiKind
from .operands import Arm64Condition
from .operands import Arm64MemOffset
from .operands import Arm64MemPostIndex
from .operands import Arm64MemPreIndex
from .operands import Arm64MemReg
from .operands import Arm64RegShift
from .operands import Arm64ShiftedImmediate
from .operands import Arm64ShiftKind
from .operands import Arm64SysReg
from .registers import Arm64Register
from .registers import Arm64RegisterKind
from .registers import find_register


##


_LDST_LO12_BY_SCALE: ta.Mapping[int, Arm64RelocationKind] = frozendict({
    1: Arm64RelocationKind.LDST8_LO12,
    2: Arm64RelocationKind.LDST16_LO12,
    4: Arm64RelocationKind.LDST32_LO12,
    8: Arm64RelocationKind.LDST64_LO12,
    16: Arm64RelocationKind.LDST128_LO12,
})


# What a field makes of an operand: the instruction-word bits, and the relocation a symbolic operand leaves. A plain
# pair: one is made for every operand of every instruction encoded.
EncodedOperand: ta.TypeAlias = tuple[int, Relocation | None]


def _reloc(kind: RelocationKind, ref: SymbolRef) -> Relocation:
    return Relocation(0, kind, ref.name, ref.addend)


##


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_options(no_gc=True)
class Arm64OperandField(Abstract):

    @property
    @abc.abstractmethod
    def bit_mask(self) -> int:
        raise NotImplementedError

    @abc.abstractmethod
    def matches(self, v: ta.Any) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def encode(self, v: ta.Any) -> EncodedOperand:
        raise NotImplementedError

    @abc.abstractmethod
    def decode(self, word: int) -> ta.Any:
        raise NotImplementedError


##


_GP_BASE_KINDS: ta.AbstractSet[Arm64RegisterKind] = frozenset([
    Arm64RegisterKind.X,
    Arm64RegisterKind.W,
])

_FP_KINDS: ta.AbstractSet[Arm64RegisterKind] = frozenset([
    Arm64RegisterKind.S,
    Arm64RegisterKind.D,
    Arm64RegisterKind.Q,
])


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class RegField(Arm64OperandField):
    """
    A 5-bit register number. `base` is the register kind for numbers 0..30 (or 0..31 for fp views); `alt31` is what
    number 31 means here (SP/WSP or XZR/WZR), or None if 31 is not allowed.
    """

    shift: int
    base: Arm64RegisterKind
    alt31: Arm64RegisterKind | None = None

    def __post_init__(self) -> None:
        check.arg(self.base in _GP_BASE_KINDS or (self.base in _FP_KINDS and self.alt31 is None))

    @property
    def bit_mask(self) -> int:
        return 0b11111 << self.shift

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, Arm64Register):
            return False
        return v.kind is self.base or (self.alt31 is not None and v.kind is self.alt31)

    def encode(self, v: ta.Any) -> EncodedOperand:
        r = check.isinstance(v, Arm64Register)
        return r.index << self.shift, None

    def decode(self, word: int) -> ta.Any:
        idx = (word >> self.shift) & 0b11111
        if idx == 31 and self.base in _GP_BASE_KINDS:
            if self.alt31 is None:
                raise DecodingError(f'register number 31 not allocated at bit {self.shift}')
            return find_register(self.alt31, 31)
        return find_register(self.base, idx)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class DupRegField(Arm64OperandField):
    """A 5-bit register encoded identically at two bit offsets (used for the `ror` alias of `extr Rd, Rn, Rn, #s`)."""

    shift1: int
    shift2: int
    base: Arm64RegisterKind
    alt31: Arm64RegisterKind | None = None

    def __post_init__(self) -> None:
        check.arg(self.base in _GP_BASE_KINDS)

    @property
    def bit_mask(self) -> int:
        return (0b11111 << self.shift1) | (0b11111 << self.shift2)

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, Arm64Register):
            return False
        return v.kind is self.base or (self.alt31 is not None and v.kind is self.alt31)

    def encode(self, v: ta.Any) -> EncodedOperand:
        r = check.isinstance(v, Arm64Register)
        return (r.index << self.shift1) | (r.index << self.shift2), None

    def decode(self, word: int) -> ta.Any:
        idx1 = (word >> self.shift1) & 0b11111
        idx2 = (word >> self.shift2) & 0b11111
        if idx1 != idx2:
            raise DecodingError('duplicated register fields disagree')
        if idx1 == 31:
            if self.alt31 is None:
                raise DecodingError(f'register number 31 not allocated at bit {self.shift1}')
            return find_register(self.alt31, 31)
        return find_register(self.base, idx1)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class RegShiftField(Arm64OperandField):
    """Add/sub shifted register. Bit 15 must be clear in the word form."""

    width: int

    @property
    def bit_mask(self) -> int:
        return (3 << 22) | ((self.width - 1) << 10)

    def matches(self, v: ta.Any) -> bool:
        return (
            isinstance(v, Arm64RegShift) and isinstance(v.kind, Arm64ShiftKind) and
            type(v.amount) is int and 0 <= v.amount < self.width
        )

    def bits(self, v: Arm64RegShift) -> int | None:
        if not self.matches(v):
            return None
        return (v.kind.value << 22) | (v.amount << 10)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.not_none(self.bits(v)), None

    def decode(self, word: int) -> Arm64RegShift:
        kind = (word >> 22) & 3
        if kind == 3:
            raise DecodingError('reserved arithmetic register shift')
        return Arm64RegShift(Arm64ShiftKind(kind), (word >> 10) & (self.width - 1))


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
        return (0xffff << 5) | (0b11 << 21)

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
        return (0xffff << 5) | (0b11 << 21)

    def _match(self, v: ta.Any) -> tuple[int, int] | None:
        # the (imm16, shift) of the movz (of the complement, for a movn) that makes v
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
                return 1 << 22, _reloc(Arm64RelocationKind.TLSLE_ADD_TPREL_HI12, v)
            if v.modifier is SymbolRefModifier.TPREL_LO12_NC:
                return 0, _reloc(Arm64RelocationKind.TLSLE_ADD_TPREL_LO12_NC, v)
            return 0, _reloc(Arm64RelocationKind.ADD_LO12, v)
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
class BranchField(Arm64OperandField):
    """
    A pc-relative branch target: an int byte delta (from the instruction itself), or - where `symbol_kind` permits -
    a plain symbol reference, which encodes as zero plus a relocation.
    """

    bits: int
    symbol_kind: Arm64RelocationKind | None = None

    @property
    def shift(self) -> int:
        return 5 if self.bits in (14, 19) else 0

    @property
    def bit_mask(self) -> int:
        return ((1 << self.bits) - 1) << self.shift

    def matches(self, v: ta.Any) -> bool:
        if isinstance(v, SymbolRef):
            return self.symbol_kind is not None and v.modifier is SymbolRefModifier.PLAIN
        if isinstance(v, int) and not isinstance(v, bool):
            return v % 4 == 0 and fits_sint(v // 4, self.bits)
        return False

    def encode(self, v: ta.Any) -> EncodedOperand:
        if isinstance(v, SymbolRef):
            return 0, _reloc(check.not_none(self.symbol_kind), v)
        delta = check.isinstance(v, int)
        return to_unsigned(delta // 4, self.bits) << self.shift, None

    def decode(self, word: int) -> ta.Any:
        return sign_extend((word >> self.shift) & ((1 << self.bits) - 1), self.bits) * 4


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class AdrField(Arm64OperandField):
    """The adr PC-relative byte offset operand (21-bit signed delta, +-1 MiB)."""

    @property
    def bit_mask(self) -> int:
        return (0b11 << 29) | (0x7ffff << 5)

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, int) and not isinstance(v, bool) and fits_sint(v, 21)

    def encode(self, v: ta.Any) -> EncodedOperand:
        imm = to_unsigned(check.isinstance(v, int), 21)
        return ((imm & 0b11) << 29) | ((imm >> 2) << 5), None

    def decode(self, word: int) -> ta.Any:
        imm = (((word >> 5) & 0x7ffff) << 2) | ((word >> 29) & 0b11)
        return sign_extend(imm, 21)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class AdrpField(Arm64OperandField):
    """
    The adrp page operand: a page/got-page symbol reference (becoming an ADR_PAGE21/GOT_PAGE21 relocation), or an
    int byte delta that must be page-aligned.
    """

    @property
    def bit_mask(self) -> int:
        return (0b11 << 29) | (0x7ffff << 5)

    def matches(self, v: ta.Any) -> bool:
        if isinstance(v, SymbolRef):
            return v.modifier in (
                SymbolRefModifier.PAGE,
                SymbolRefModifier.GOT_PAGE,
                SymbolRefModifier.GOTTPREL_PAGE,
                SymbolRefModifier.TLVP_PAGE,
            )
        if isinstance(v, int) and not isinstance(v, bool):
            return v % 4096 == 0 and fits_sint(v >> 12, 21)
        return False

    def encode(self, v: ta.Any) -> EncodedOperand:
        if isinstance(v, SymbolRef):
            if v.modifier is SymbolRefModifier.GOT_PAGE:
                if v.addend:
                    raise UnsupportedFeatureError('GOT page references cannot carry addends')
                return 0, _reloc(Arm64RelocationKind.GOT_PAGE21, v)
            if v.modifier is SymbolRefModifier.GOTTPREL_PAGE:
                if v.addend:
                    raise UnsupportedFeatureError('GOTTPREL page references cannot carry addends')
                return 0, _reloc(Arm64RelocationKind.TLSIE_ADR_GOTTPREL_PAGE21, v)
            if v.modifier is SymbolRefModifier.TLVP_PAGE:
                if v.addend:
                    raise UnsupportedFeatureError('TLVP page references cannot carry addends')
                return 0, _reloc(Arm64RelocationKind.TLVP_LOAD_PAGE21, v)
            return 0, _reloc(Arm64RelocationKind.ADR_PAGE21, v)
        imm = to_unsigned(check.isinstance(v, int) >> 12, 21)
        return ((imm & 0b11) << 29) | ((imm >> 2) << 5), None

    def decode(self, word: int) -> ta.Any:
        imm = (((word >> 5) & 0x7ffff) << 2) | ((word >> 29) & 0b11)
        return sign_extend(imm, 21) << 12


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class MemUImm12Field(Arm64OperandField):
    """
    The scaled unsigned-offset addressing mode `[base, #imm]`, also accepting `[base, #:lo12:sym]` and
    `[base, #:got_lo12:sym]` symbolic offsets (sized LDST/GOT load relocations).
    """

    scale: int

    @property
    def bit_mask(self) -> int:
        return (0b11111 << 5) | (0xfff << 10)

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, Arm64MemOffset):
            return False
        if not (v.base.kind is Arm64RegisterKind.X or v.base.kind is Arm64RegisterKind.SP):
            return False
        if isinstance(v.offset, SymbolRef):
            if v.offset.modifier is SymbolRefModifier.PAGEOFF:
                return True
            return (
                v.offset.modifier in (
                    SymbolRefModifier.GOT_PAGEOFF,
                    SymbolRefModifier.GOTTPREL_LO12,
                    SymbolRefModifier.TLVP_PAGEOFF,
                )
                and self.scale == 8
            )
        return v.offset % self.scale == 0 and 0 <= v.offset // self.scale <= 0xfff

    def encode(self, v: ta.Any) -> EncodedOperand:
        m = check.isinstance(v, Arm64MemOffset)
        base = m.base.index << 5
        if isinstance(m.offset, SymbolRef):
            if m.offset.modifier is SymbolRefModifier.GOT_PAGEOFF:
                if m.offset.addend:
                    raise UnsupportedFeatureError('GOT page-offset references cannot carry addends')
                return base, _reloc(Arm64RelocationKind.GOT_LO12, m.offset)
            if m.offset.modifier is SymbolRefModifier.GOTTPREL_LO12:
                if m.offset.addend:
                    raise UnsupportedFeatureError('GOTTPREL page-offset references cannot carry addends')
                return base, _reloc(Arm64RelocationKind.TLSIE_LD64_GOTTPREL_LO12_NC, m.offset)
            if m.offset.modifier is SymbolRefModifier.TLVP_PAGEOFF:
                if m.offset.addend:
                    raise UnsupportedFeatureError('TLVP page-offset references cannot carry addends')
                return base, _reloc(Arm64RelocationKind.TLVP_LOAD_PAGEOFF12, m.offset)
            return base, _reloc(_LDST_LO12_BY_SCALE[self.scale], m.offset)
        return base | ((m.offset // self.scale) << 10), None

    def decode(self, word: int) -> ta.Any:
        base = _decode_base(word)
        return Arm64MemOffset(base, ((word >> 10) & 0xfff) * self.scale)


def _decode_base(word: int) -> Arm64Register:
    idx = (word >> 5) & 0b11111
    if idx == 31:
        return find_register(Arm64RegisterKind.SP, 31)
    return find_register(Arm64RegisterKind.X, idx)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class MemBaseField(Arm64OperandField):
    """Base-register-only addressing `[base]` (exclusives, acquire/release, LSE atomics)."""

    @property
    def bit_mask(self) -> int:
        return 0b11111 << 5

    def matches(self, v: ta.Any) -> bool:
        return (
            isinstance(v, Arm64MemOffset) and
            (v.base.kind is Arm64RegisterKind.X or v.base.kind is Arm64RegisterKind.SP) and
            v.offset == 0
        )

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.isinstance(v, Arm64MemOffset).base.index << 5, None

    def decode(self, word: int) -> ta.Any:
        return Arm64MemOffset(_decode_base(word), 0)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class MemRegField(Arm64OperandField):
    """
    Register-offset addressing `[base, index]` or `[base, index, lsl #log2(scale)]` (LSL option=0b011).
    For `scale == 1` (`ldrb`/`strb`/`ldrsb`), shift is always 0 (bit 12 pinned to 0 in spec bits).
    """

    scale: int

    @property
    def _shift_amt(self) -> int:
        return self.scale.bit_length() - 1

    @property
    def bit_mask(self) -> int:
        m = (0b11111 << 5) | (0b11111 << 16)
        if self.scale > 1:
            m |= 1 << 12
        return m

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, Arm64MemReg):
            return False
        if not (v.base.kind is Arm64RegisterKind.X or v.base.kind is Arm64RegisterKind.SP):
            return False
        if not (v.index.kind is Arm64RegisterKind.X or v.index.kind is Arm64RegisterKind.XZR):
            return False
        return v.shift == 0 or (self.scale > 1 and v.shift == self._shift_amt)

    def encode(self, v: ta.Any) -> EncodedOperand:
        m = check.isinstance(v, Arm64MemReg)
        bits = (m.base.index << 5) | (m.index.index << 16)
        if m.shift:
            bits |= 1 << 12
        return bits, None

    def decode(self, word: int) -> ta.Any:
        base = _decode_base(word)
        idx_i = (word >> 16) & 0b11111
        index = find_register(Arm64RegisterKind.XZR if idx_i == 31 else Arm64RegisterKind.X, idx_i)
        shift = self._shift_amt if (self.scale > 1 and ((word >> 12) & 1)) else 0
        return Arm64MemReg(base, index, shift)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class MemPairField(Arm64OperandField):
    """The ldp/stp 7-bit scaled signed offset, in one of the three indexing modes."""

    scale: int
    mode: type  # Arm64MemOffset | Arm64MemPreIndex | Arm64MemPostIndex

    @property
    def bit_mask(self) -> int:
        return (0b11111 << 5) | (0x7f << 15)

    def matches(self, v: ta.Any) -> bool:
        if type(v) is not self.mode or not isinstance(v, (Arm64MemOffset, Arm64MemPreIndex, Arm64MemPostIndex)):
            return False
        if not (v.base.kind is Arm64RegisterKind.X or v.base.kind is Arm64RegisterKind.SP):
            return False
        off = v.offset
        return isinstance(off, int) and off % self.scale == 0 and fits_sint(off // self.scale, 7)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return (v.base.index << 5) | (to_unsigned(v.offset // self.scale, 7) << 15), None

    def decode(self, word: int) -> ta.Any:
        off = sign_extend((word >> 15) & 0x7f, 7) * self.scale
        return self.mode(_decode_base(word), off)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class MemSImm9Field(Arm64OperandField):
    """The single-register unscaled / pre-index / post-index 9-bit signed offset (`ldur`/`stur`, `str [sp, -16]!`)."""

    mode: type  # Arm64MemOffset | Arm64MemPreIndex | Arm64MemPostIndex

    @property
    def bit_mask(self) -> int:
        return (0b11111 << 5) | (0x1ff << 12)

    def matches(self, v: ta.Any) -> bool:
        if type(v) is not self.mode or not isinstance(v, (Arm64MemOffset, Arm64MemPreIndex, Arm64MemPostIndex)):
            return False
        if not (v.base.kind is Arm64RegisterKind.X or v.base.kind is Arm64RegisterKind.SP):
            return False
        return isinstance(v.offset, int) and fits_sint(v.offset, 9)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return (v.base.index << 5) | (to_unsigned(v.offset, 9) << 12), None

    def decode(self, word: int) -> ta.Any:
        return self.mode(_decode_base(word), sign_extend((word >> 12) & 0x1ff, 9))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class CondField(Arm64OperandField):
    """A condition-code operand (cset/csel/csinc); `invert` handles cset's inverted-condition encoding."""

    shift: int
    invert: bool = False

    @property
    def bit_mask(self) -> int:
        return 0b1111 << self.shift

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, Arm64Condition):
            return False
        return not self.invert or v.value < 14  # al/nv cannot be inverted

    def encode(self, v: ta.Any) -> EncodedOperand:
        c = check.isinstance(v, Arm64Condition)
        if self.invert:
            c = c.inverted
        return c.value << self.shift, None

    def decode(self, word: int) -> ta.Any:
        c = Arm64Condition((word >> self.shift) & 0b1111)
        if self.invert:
            if c.value >= 14:
                raise DecodingError('al/nv condition in inverted-condition alias')
            c = c.inverted
        return c


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class BarrierField(Arm64OperandField):
    @property
    def bit_mask(self) -> int:
        return 0b1111 << 8

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Arm64Barrier)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.isinstance(v, Arm64Barrier).value << 8, None

    def decode(self, word: int) -> ta.Any:
        v = (word >> 8) & 0b1111
        try:
            return Arm64Barrier(v)
        except ValueError:
            raise DecodingError(f'unsupported barrier domain: {v:#x}') from None


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class BtiField(Arm64OperandField):
    @property
    def bit_mask(self) -> int:
        return 0b11 << 6

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Arm64BtiKind)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.isinstance(v, Arm64BtiKind).value << 6, None

    def decode(self, word: int) -> ta.Any:
        return Arm64BtiKind((word >> 6) & 0b11)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class SysRegField(Arm64OperandField):
    """System register field in `mrs` (bits 19:5)."""

    @property
    def bit_mask(self) -> int:
        return 0x7fff << 5

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Arm64SysReg)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.isinstance(v, Arm64SysReg).value << 5, None

    def decode(self, word: int) -> ta.Any:
        v = (word >> 5) & 0x7fff
        try:
            return Arm64SysReg(v)
        except ValueError:
            raise DecodingError(f'unsupported system register: {v:#x}') from None
