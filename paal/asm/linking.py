"""
In-memory linking: lay a Module (or single Fragment) out into one flat image at a chosen base address and resolve its
relocations against a symbol->address map. This is the JIT seam - the object-file writers serialize relocations for a
real linker, while this resolves them directly into executable memory. The same Relocation records drive both.

It is deliberately minimal: it lays out the closed set of sections, assigns each defined symbol its address, and patches
each relocation. Anything it cannot resolve (an undefined symbol with no provided address, an unsupported relocation
kind) raises.
"""
import abc
import typing as ta

from ..utils import check
from ..utils import dataclasses as dc
from ..utils.abstract import Abstract
from .bits import align_up
from .bits import fits_sint
from .errors import RelocationError
from .fragments import Fragment
from .modules import Module
from .relocations import Relocation
from .sections import SectionKind
from .symbols import SectionSymbolDef


##


class Linker(Abstract):
    """Applies one relocation by patching `buf` in place, given the resolved symbol and field addresses."""

    @abc.abstractmethod
    def apply(self, buf: bytearray, reloc: Relocation, *, symbol_addr: int, field_addr: int) -> None:
        raise NotImplementedError


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class LinkedImage:
    data: bytes
    base: int
    symbols: ta.Mapping[str, int]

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
    for kind in _SECTION_ORDER:
        sec = sections.get(kind)
        if sec is None or kind.is_zerofill:
            continue
        sbase = section_base[kind]
        for r in sec.relocations:
            name = check.isinstance(r.target, str)
            if name not in symbols:
                raise RelocationError(f'unresolved symbol: {name!r}')
            linker.apply(
                blob,
                r,
                symbol_addr=symbols[name],
                field_addr=base + sbase + r.offset,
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
    for r in frag.relocations:
        name = check.isinstance(r.target, str, 'fragment still has unplaced label relocations')
        if name not in symbols:
            raise RelocationError(f'unresolved symbol: {name!r}')
        linker.apply(buf, r, symbol_addr=symbols[name], field_addr=base + r.offset)
    return bytes(buf)


##


def _patch_le(buf: bytearray, offset: int, value: int, size: int) -> None:
    buf[offset:offset + size] = (value & ((1 << (size * 8)) - 1)).to_bytes(size, 'little')


def _patch_word(buf: bytearray, offset: int, mask: int, value_bits: int) -> None:
    word = int.from_bytes(buf[offset:offset + 4], 'little')
    word = (word & ~mask) | (value_bits & mask)
    buf[offset:offset + 4] = word.to_bytes(4, 'little')


class Amd64Linker(Linker):
    def apply(self, buf: bytearray, reloc: Relocation, *, symbol_addr: int, field_addr: int) -> None:
        from .amd64.relocationkinds import Amd64RelocationKind as K  # noqa: PLC0415, N817

        k = reloc.kind
        s, a, p = symbol_addr, reloc.addend, field_addr
        if k in (K.PC32, K.PLT32, K.GOTPCREL):
            _patch_le(buf, reloc.offset, s + a - p, 4)
        elif k is K.ABS64:
            _patch_le(buf, reloc.offset, s + a, 8)
        elif k in (K.ABS32, K.ABS32S):
            _patch_le(buf, reloc.offset, s + a, 4)
        else:
            raise RelocationError(f'amd64 in-memory linker cannot apply {k}')


class Arm64Linker(Linker):
    def apply(self, buf: bytearray, reloc: Relocation, *, symbol_addr: int, field_addr: int) -> None:  # noqa: C901
        from .arm64.fields import Arm64RelocationKind as K  # noqa: PLC0415, N817

        k = reloc.kind
        s, a, p = symbol_addr, reloc.addend, field_addr
        if k in (K.CALL26, K.JUMP26):
            delta = s + a - p
            check.arg(delta % 4 == 0 and fits_sint(delta // 4, 26), 'branch target out of range')
            _patch_word(buf, reloc.offset, 0x03ffffff, (delta // 4) & 0x03ffffff)
        elif k is K.ADR_PAGE21:
            imm = ((s + a) >> 12) - (p >> 12)
            check.arg(fits_sint(imm, 21), 'adrp page offset out of range')
            field = imm & 0x1fffff
            _patch_word(buf, reloc.offset, (0b11 << 29) | (0x7ffff << 5), ((field & 0b11) << 29) | ((field >> 2) << 5))
        elif k is K.ADD_LO12:
            _patch_word(buf, reloc.offset, 0xfff << 10, ((s + a) & 0xfff) << 10)
        elif k in (K.LDST8_LO12, K.LDST16_LO12, K.LDST32_LO12, K.LDST64_LO12, K.LDST128_LO12):
            scale = {K.LDST8_LO12: 1, K.LDST16_LO12: 2, K.LDST32_LO12: 4, K.LDST64_LO12: 8, K.LDST128_LO12: 16}[k]
            off = (s + a) & 0xfff
            check.arg(off % scale == 0, 'ldst lo12 offset misaligned')
            _patch_word(buf, reloc.offset, 0xfff << 10, (off // scale) << 10)
        elif k is K.ABS64:
            _patch_le(buf, reloc.offset, s + a, 8)
        else:
            raise RelocationError(f'arm64 in-memory linker cannot apply {k}')
