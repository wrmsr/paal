"""
In-memory linking: lay a Module (or single Fragment) out into one flat image at a chosen base address and resolve its
relocations against a symbol->address map. This is the JIT seam - the object-file writers serialize relocations for a
real linker, while this resolves them directly into executable memory. The same Relocation records drive both.

It is deliberately minimal: it lays out the closed set of sections, assigns each defined symbol its address, and patches
each relocation. Anything it cannot resolve (an undefined symbol with no provided address, an unsupported relocation
kind) raises.
"""
import abc
import struct
import typing as ta

from ..utils import dataclasses as dc
from ..utils.abstract import Abstract
from .amd64.relocationkinds import Amd64RelocationKind
from .arm64.fields import Arm64RelocationKind
from .bits import align_up
from .errors import RelocationError
from .fragments import Fragment
from .modules import Module
from .relocations import Relocation
from .relocations import RelocationKind
from .sections import SectionKind
from .symbols import SectionSymbolDef


##


_PACK_U32_INTO = struct.Struct('<I').pack_into
_PACK_U64_INTO = struct.Struct('<Q').pack_into
_UNPACK_U32_FROM = struct.Struct('<I').unpack_from

_AMD_PC32 = Amd64RelocationKind.PC32
_AMD_PLT32 = Amd64RelocationKind.PLT32
_AMD_GOTPCREL = Amd64RelocationKind.GOTPCREL
_AMD_ABS64 = Amd64RelocationKind.ABS64
_AMD_ABS32 = Amd64RelocationKind.ABS32
_AMD_ABS32S = Amd64RelocationKind.ABS32S

_ARM_CALL26 = Arm64RelocationKind.CALL26
_ARM_JUMP26 = Arm64RelocationKind.JUMP26
_ARM_ADR_PAGE21 = Arm64RelocationKind.ADR_PAGE21
_ARM_ADD_LO12 = Arm64RelocationKind.ADD_LO12
_ARM_ABS64 = Arm64RelocationKind.ABS64
_ARM_LDST_SCALES: ta.Mapping[RelocationKind, int] = frozendict({
    Arm64RelocationKind.LDST8_LO12: 1,
    Arm64RelocationKind.LDST16_LO12: 2,
    Arm64RelocationKind.LDST32_LO12: 4,
    Arm64RelocationKind.LDST64_LO12: 8,
    Arm64RelocationKind.LDST128_LO12: 16,
})


class Linker(Abstract):
    """Applies one relocation by patching `buf` in place, given the resolved symbol and field addresses."""

    @abc.abstractmethod
    def apply(self, buf: bytearray, reloc: Relocation, *, symbol_addr: int, field_addr: int) -> None:
        raise NotImplementedError


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class LinkedImage:
    data: bytes = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    base: int
    symbols: ta.Mapping[str, int] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)

    def address_of(self, name: str) -> int:
        try:
            return self.symbols[name]
        except KeyError:
            raise RelocationError(f'no such symbol in image: {name!r}') from None


_SECTION_ORDER: ta.Sequence[SectionKind] = (
    SectionKind.TEXT,
    SectionKind.RODATA,
    SectionKind.DATA,
    SectionKind.BSS,
)


def link_module(
        linker: Linker,
        module: Module,
        *,
        base: int,
        extra_symbols: ta.Mapping[str, int] | None = None,
) -> LinkedImage:
    sections = {s.kind: s for s in module.sections}

    # lay sections out, tracking each section's base offset within the image
    blob = bytearray()
    section_base: dict[SectionKind, int] = {}
    for kind in _SECTION_ORDER:
        sec = sections.get(kind)
        if sec is None:
            continue
        pad = align_up(len(blob), sec.alignment) - len(blob)
        blob += bytes(pad)
        section_base[kind] = len(blob)
        if kind.is_zerofill:
            blob += bytes(sec.size)
        else:
            blob += sec.data

    # resolve symbol addresses
    symbols: dict[str, int] = dict(extra_symbols or {})
    for name, sym in module.symbols.items():
        if isinstance(sym.defn, SectionSymbolDef):
            symbols[name] = base + section_base[sym.defn.section.kind] + sym.defn.offset

    # patch relocations
    apply = linker.apply
    for kind in _SECTION_ORDER:
        sec = sections.get(kind)
        if sec is None or kind.is_zerofill:
            continue
        sbase = section_base[kind]
        base_plus_sbase = base + sbase
        for r in sec.relocations:
            target = r.target
            if not isinstance(target, str):
                raise TypeError(f'expected str relocation target, got {type(target).__name__}')
            if (sym_addr := symbols.get(target)) is None:
                raise RelocationError(f'unresolved symbol: {target!r}')
            apply(
                blob,
                r,
                symbol_addr=sym_addr,
                field_addr=base_plus_sbase + r.offset,
            )

    return LinkedImage(bytes(blob), base, symbols)


def resolve_fragment(
        linker: Linker,
        frag: Fragment,
        *,
        base: int,
        symbols: ta.Mapping[str, int],
) -> bytes:
    """Resolves a single fragment's relocations against `symbols` (every target must already be a named symbol)."""

    buf = bytearray(frag.data)
    apply = linker.apply
    sym_get = symbols.get
    for r in frag.relocations:
        target = r.target
        if not isinstance(target, str):
            raise TypeError('fragment still has unplaced label relocations')
        if (sym_addr := sym_get(target)) is None:
            raise RelocationError(f'unresolved symbol: {target!r}')
        apply(buf, r, symbol_addr=sym_addr, field_addr=base + r.offset)
    return bytes(buf)


##


class Amd64Linker(Linker):
    def apply(self, buf: bytearray, reloc: Relocation, *, symbol_addr: int, field_addr: int) -> None:
        k = reloc.kind
        if k is _AMD_PC32 or k is _AMD_PLT32 or k is _AMD_GOTPCREL:
            _PACK_U32_INTO(buf, reloc.offset, (symbol_addr + reloc.addend - field_addr) & 0xffffffff)
        elif k is _AMD_ABS64:
            _PACK_U64_INTO(buf, reloc.offset, (symbol_addr + reloc.addend) & 0xffffffffffffffff)
        elif k is _AMD_ABS32 or k is _AMD_ABS32S:
            _PACK_U32_INTO(buf, reloc.offset, (symbol_addr + reloc.addend) & 0xffffffff)
        else:
            raise RelocationError(f'amd64 in-memory linker cannot apply {k}')


class Arm64Linker(Linker):
    def apply(self, buf: bytearray, reloc: Relocation, *, symbol_addr: int, field_addr: int) -> None:
        k = reloc.kind
        off = reloc.offset
        if k is _ARM_CALL26 or k is _ARM_JUMP26:
            delta = symbol_addr + reloc.addend - field_addr
            if (delta & 3) != 0 or not (-0x8000000 <= delta < 0x8000000):
                raise ValueError('branch target out of range')
            word = _UNPACK_U32_FROM(buf, off)[0]
            _PACK_U32_INTO(buf, off, (word & 0xfc000000) | ((delta >> 2) & 0x03ffffff))
        elif k is _ARM_ADR_PAGE21:
            imm = ((symbol_addr + reloc.addend) >> 12) - (field_addr >> 12)
            if not (-0x100000 <= imm < 0x100000):
                raise ValueError('adrp page offset out of range')
            field = imm & 0x1fffff
            word = _UNPACK_U32_FROM(buf, off)[0]
            _PACK_U32_INTO(
                buf,
                off,
                (word & 0x9f00001f) | ((field & 0b11) << 29) | ((field >> 2) << 5),
            )
        elif k is _ARM_ADD_LO12:
            word = _UNPACK_U32_FROM(buf, off)[0]
            _PACK_U32_INTO(buf, off, (word & 0xffc003ff) | (((symbol_addr + reloc.addend) & 0xfff) << 10))
        elif (scale := _ARM_LDST_SCALES.get(k)) is not None:
            lo12 = (symbol_addr + reloc.addend) & 0xfff
            if lo12 % scale != 0:
                raise ValueError('ldst lo12 offset misaligned')
            word = _UNPACK_U32_FROM(buf, off)[0]
            _PACK_U32_INTO(buf, off, (word & 0xffc003ff) | ((lo12 // scale) << 10))
        elif k is _ARM_ABS64:
            _PACK_U64_INTO(buf, off, (symbol_addr + reloc.addend) & 0xffffffffffffffff)
        else:
            raise RelocationError(f'arm64 in-memory linker cannot apply {k}')
