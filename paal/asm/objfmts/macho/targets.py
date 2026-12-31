"""Per-architecture Mach-O specifics: cpu type/subtype and the relocation-kind -> (mach-o type, pcrel, length)."""
import typing as ta

from ....utils import dataclasses as dc
from ...arch.amd64.relocationkinds import Amd64RelocationKind
from ...arch.arm64.lite.fields import Arm64RelocationKind
from ...arches import Arch
from ...lite.relocations import RelocationKind
from . import consts


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class MachoReloc:
    macho_type: int
    pcrel: int
    length: int  # log2 of byte size (2 -> 4 bytes, 3 -> 8 bytes)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class MachoTarget:
    cputype: int
    cpusubtype: int
    relocs: ta.Mapping[RelocationKind, MachoReloc]
    # whether an addend is carried in-place in the instruction bytes (x86_64) or via an ADDEND pair entry (arm64)
    addend_in_place: bool


def _amd64() -> MachoTarget:
    k = Amd64RelocationKind
    c = consts
    return MachoTarget(c.CPU_TYPE_X86_64, c.CPU_SUBTYPE_X86_64_ALL, {
        k.ABS64: MachoReloc(c.X86_64_RELOC_UNSIGNED, 0, 3),
        k.PC32: MachoReloc(c.X86_64_RELOC_SIGNED, 1, 2),
        k.PLT32: MachoReloc(c.X86_64_RELOC_BRANCH, 1, 2),
        k.GOTPCREL: MachoReloc(c.X86_64_RELOC_GOT_LOAD, 1, 2),
        k.TLVP: MachoReloc(c.X86_64_RELOC_TLV, 1, 2),
    }, addend_in_place=True)


def _arm64() -> MachoTarget:
    k = Arm64RelocationKind
    c = consts
    ldst_off = MachoReloc(c.ARM64_RELOC_PAGEOFF12, 0, 2)
    return MachoTarget(c.CPU_TYPE_ARM64, c.CPU_SUBTYPE_ARM64_ALL, {
        k.ABS64: MachoReloc(c.ARM64_RELOC_UNSIGNED, 0, 3),
        k.CALL26: MachoReloc(c.ARM64_RELOC_BRANCH26, 1, 2),
        k.JUMP26: MachoReloc(c.ARM64_RELOC_BRANCH26, 1, 2),
        k.ADR_PAGE21: MachoReloc(c.ARM64_RELOC_PAGE21, 1, 2),
        k.ADD_LO12: ldst_off,
        k.LDST8_LO12: ldst_off,
        k.LDST16_LO12: ldst_off,
        k.LDST32_LO12: ldst_off,
        k.LDST64_LO12: ldst_off,
        k.LDST128_LO12: ldst_off,
        k.GOT_PAGE21: MachoReloc(c.ARM64_RELOC_GOT_LOAD_PAGE21, 1, 2),
        k.GOT_LO12: MachoReloc(c.ARM64_RELOC_GOT_LOAD_PAGEOFF12, 0, 2),
        k.TLVP_LOAD_PAGE21: MachoReloc(c.ARM64_RELOC_TLVP_LOAD_PAGE21, 1, 2),
        k.TLVP_LOAD_PAGEOFF12: MachoReloc(c.ARM64_RELOC_TLVP_LOAD_PAGEOFF12, 0, 2),
    }, addend_in_place=False)


_TARGETS: ta.Mapping[Arch, MachoTarget] = frozendict({
    Arch.AMD64: _amd64(),
    Arch.ARM64: _arm64(),
})


def macho_target(arch: Arch) -> MachoTarget:
    try:
        return _TARGETS[arch]
    except KeyError:
        raise ValueError(f'no Mach-O target for {arch}') from None
