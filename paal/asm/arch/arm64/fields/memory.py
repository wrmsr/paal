"""Memory addressing operand fields for arm64 (unsigned scaled, base-only, register-offset, pair, signed-9)."""
import typing as ta

from .....utils import check
from .....utils import dataclasses as dc
from ....bits import fits_sint
from ....bits import sign_extend
from ....bits import to_unsigned
from ....errors import UnsupportedFeatureError
from ....relocations import SymbolRef
from ....relocations import SymbolRefModifier
from ..lite.fields import Arm64RelocationKind
from ..operands import Arm64MemOffset
from ..operands import Arm64MemPostIndex
from ..operands import Arm64MemPreIndex
from ..operands import Arm64MemReg
from ..registers import Arm64Register
from ..registers import Arm64RegisterKind
from ..registers import find_register
from .base import Arm64OperandField
from .base import EncodedOperand
from .base import reloc


##


_LDST_LO12_BY_SCALE: ta.Mapping[int, Arm64RelocationKind] = frozendict({
    1: Arm64RelocationKind.LDST8_LO12,
    2: Arm64RelocationKind.LDST16_LO12,
    4: Arm64RelocationKind.LDST32_LO12,
    8: Arm64RelocationKind.LDST64_LO12,
    16: Arm64RelocationKind.LDST128_LO12,
})


def _decode_base(word: int) -> Arm64Register:
    idx = (word >> 5) & 0b11111
    if idx == 31:
        return find_register(Arm64RegisterKind.SP, 31)
    return find_register(Arm64RegisterKind.X, idx)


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
                ) and
                self.scale == 8
            )
        return v.offset % self.scale == 0 and 0 <= v.offset // self.scale <= 0xfff

    def encode(self, v: ta.Any) -> EncodedOperand:
        m = check.isinstance(v, Arm64MemOffset)
        base = m.base.index << 5
        if isinstance(m.offset, SymbolRef):
            if m.offset.modifier is SymbolRefModifier.GOT_PAGEOFF:
                if m.offset.addend:
                    raise UnsupportedFeatureError('GOT page-offset references cannot carry addends')
                return base, reloc(Arm64RelocationKind.GOT_LO12, m.offset)
            if m.offset.modifier is SymbolRefModifier.GOTTPREL_LO12:
                if m.offset.addend:
                    raise UnsupportedFeatureError('GOTTPREL page-offset references cannot carry addends')
                return base, reloc(Arm64RelocationKind.TLSIE_LD64_GOTTPREL_LO12_NC, m.offset)
            if m.offset.modifier is SymbolRefModifier.TLVP_PAGEOFF:
                if m.offset.addend:
                    raise UnsupportedFeatureError('TLVP page-offset references cannot carry addends')
                return base, reloc(Arm64RelocationKind.TLVP_LOAD_PAGEOFF12, m.offset)
            return base, reloc(_LDST_LO12_BY_SCALE[self.scale], m.offset)
        return base | ((m.offset // self.scale) << 10), None

    def decode(self, word: int) -> ta.Any:
        base = _decode_base(word)
        return Arm64MemOffset(base, ((word >> 10) & 0xfff) * self.scale)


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
