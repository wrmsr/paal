"""Per-architecture ELF specifics: the machine id and the relocation-kind -> ELF-relocation-type mapping."""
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
class ElfTarget:
    machine: int
    reloc_types: ta.Mapping[RelocationKind, int]


def _amd64() -> ElfTarget:
    k = Amd64RelocationKind
    c = consts
    return ElfTarget(c.EM_X86_64, {
        k.ABS64: c.R_X86_64_64,
        k.ABS32: c.R_X86_64_32,
        k.ABS32S: c.R_X86_64_32S,
        k.PC32: c.R_X86_64_PC32,
        k.PLT32: c.R_X86_64_PLT32,
        k.GOTPCREL: c.R_X86_64_GOTPCREL,
        k.TPOFF32: c.R_X86_64_TPOFF32,
        k.GOTTPOFF: c.R_X86_64_GOTTPOFF,
        k.TLSGD: c.R_X86_64_TLSGD,
        k.TLSLD: c.R_X86_64_TLSLD,
        k.DTPOFF32: c.R_X86_64_DTPOFF32,
        k.DTPOFF64: c.R_X86_64_DTPOFF64,
    })


def _arm64() -> ElfTarget:
    k = Arm64RelocationKind
    c = consts
    return ElfTarget(c.EM_AARCH64, {
        k.ABS64: c.R_AARCH64_ABS64,
        k.ABS32: c.R_AARCH64_ABS32,
        k.PREL32: c.R_AARCH64_PREL32,
        k.CALL26: c.R_AARCH64_CALL26,
        k.JUMP26: c.R_AARCH64_JUMP26,
        k.CONDBR19: c.R_AARCH64_CONDBR19,
        k.ADR_PAGE21: c.R_AARCH64_ADR_PREL_PG_HI21,
        k.ADD_LO12: c.R_AARCH64_ADD_ABS_LO12_NC,
        k.LDST8_LO12: c.R_AARCH64_LDST8_ABS_LO12_NC,
        k.LDST16_LO12: c.R_AARCH64_LDST16_ABS_LO12_NC,
        k.LDST32_LO12: c.R_AARCH64_LDST32_ABS_LO12_NC,
        k.LDST64_LO12: c.R_AARCH64_LDST64_ABS_LO12_NC,
        k.LDST128_LO12: c.R_AARCH64_LDST128_ABS_LO12_NC,
        k.GOT_PAGE21: c.R_AARCH64_ADR_GOT_PAGE,
        k.GOT_LO12: c.R_AARCH64_LD64_GOT_LO12_NC,
        k.TLSLE_ADD_TPREL_HI12: c.R_AARCH64_TLSLE_ADD_TPREL_HI12,
        k.TLSLE_ADD_TPREL_LO12_NC: c.R_AARCH64_TLSLE_ADD_TPREL_LO12_NC,
        k.TLSIE_ADR_GOTTPREL_PAGE21: c.R_AARCH64_TLSIE_ADR_GOTTPREL_PAGE21,
        k.TLSIE_LD64_GOTTPREL_LO12_NC: c.R_AARCH64_TLSIE_LD64_GOTTPREL_LO12_NC,
    })


_TARGETS: ta.Mapping[Arch, ElfTarget] = frozendict({
    Arch.AMD64: _amd64(),
    Arch.ARM64: _arm64(),
})


def elf_target(arch: Arch) -> ElfTarget:
    try:
        return _TARGETS[arch]
    except KeyError:
        raise ValueError(f'no ELF target for {arch}') from None
