"""PC-relative branch and page-addressing operand fields for arm64."""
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
from .base import Arm64OperandField
from .base import EncodedOperand
from .base import reloc


##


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
            return 0, reloc(check.not_none(self.symbol_kind), v)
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
                return 0, reloc(Arm64RelocationKind.GOT_PAGE21, v)
            if v.modifier is SymbolRefModifier.GOTTPREL_PAGE:
                if v.addend:
                    raise UnsupportedFeatureError('GOTTPREL page references cannot carry addends')
                return 0, reloc(Arm64RelocationKind.TLSIE_ADR_GOTTPREL_PAGE21, v)
            if v.modifier is SymbolRefModifier.TLVP_PAGE:
                if v.addend:
                    raise UnsupportedFeatureError('TLVP page references cannot carry addends')
                return 0, reloc(Arm64RelocationKind.TLVP_LOAD_PAGE21, v)
            return 0, reloc(Arm64RelocationKind.ADR_PAGE21, v)
        imm = to_unsigned(check.isinstance(v, int) >> 12, 21)
        return ((imm & 0b11) << 29) | ((imm >> 2) << 5), None

    def decode(self, word: int) -> ta.Any:
        imm = (((word >> 5) & 0x7ffff) << 2) | ((word >> 29) & 0b11)
        return sign_extend(imm, 21) << 12
