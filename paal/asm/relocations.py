"""
Relocations are asm's lingua franca: an instruction (or data) field whose final value depends on where something else
ends up. The same records drive the object-file writers (which serialize them for the system linker) and the in-memory
resolver (the JIT path).

A relocation kind is a per-arch *concept* ('26-bit call branch', 'page-relative high 21 bits', ...); the per-format
writers map concepts onto concrete ELF/Mach-O relocation types. Targets are either symbol names (resolved by a linker or
an address map) or - transiently, inside a not-yet-placed Fragment - fragment-local Labels, which are rewritten to
symbol-plus-addend form when the fragment is placed into a Module.
"""
import enum
import typing as ta

from ..utils import dataclasses as dc
from ..utils.enum import Enum
from .labels import Label
from .lite.relocations import RelocationKind


RelocationTarget: ta.TypeAlias = str | Label


##


class SymbolRefModifier(Enum):
    """
    How an instruction operand refers to a symbol - the arch-textual `@page` / `:lo12:` / `@plt` style operators.
    Which modifiers are legal where is the per-arch encoders' business; they map (modifier, instruction context) to
    a concrete RelocationKind, and reject anything else.
    """

    PLAIN = enum.auto()          # direct reference (calls, jumps, data)
    PAGE = enum.auto()           # arm64 adrp page-high bits
    PAGEOFF = enum.auto()        # arm64 :lo12: / @pageoff low 12 bits
    GOT_PAGE = enum.auto()       # arm64 GOT entry page
    GOT_PAGEOFF = enum.auto()    # arm64 GOT entry page offset
    GOTPCREL = enum.auto()       # amd64 pc-relative GOT entry load
    PLT = enum.auto()            # amd64 @plt call
    TPOFF = enum.auto()          # amd64 ELF @tpoff thread-pointer offset
    GOTTPOFF = enum.auto()       # amd64 ELF @gottpoff initial-exec TLS GOT offset
    TLVP = enum.auto()           # amd64 Mach-O @tlvp thread-local variable pointer
    TPREL_HI12 = enum.auto()     # arm64 ELF #:tprel_hi12:sym, lsl #12
    TPREL_LO12_NC = enum.auto()  # arm64 ELF #:tprel_lo12_nc:sym
    GOTTPREL_PAGE = enum.auto()  # arm64 ELF :gottprel:sym
    GOTTPREL_LO12 = enum.auto()  # arm64 ELF #:gottprel_lo12:sym
    TLVP_PAGE = enum.auto()      # arm64 Mach-O @tlvppage
    TLVP_PAGEOFF = enum.auto()   # arm64 Mach-O @tlvppageoff


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class SymbolRef:
    """An operand-level reference to a symbol by name (verbatim - no platform decoration is ever applied)."""

    name: str
    addend: int = 0
    modifier: SymbolRefModifier = SymbolRefModifier.PLAIN


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Relocation:
    offset: int
    kind: RelocationKind
    target: RelocationTarget
    addend: int = 0

    def shifted(self, delta: int) -> Relocation:
        return dc.replace_(self, offset=self.offset + delta)

    def retargeted(self, target: RelocationTarget, *, addend_delta: int = 0) -> Relocation:
        return dc.replace_(self, target=target, addend=self.addend + addend_delta)
