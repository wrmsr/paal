"""
The ELF64 reader - parses exactly the subset the writer emits (plus what gas/llvm produce for equivalent input). Unknown
machines or relocation types raise; this exists for the structural differential tests and the disassembly tooling, not
as a general-purpose ELF loader.
"""
import typing as ta

from ....utils import dataclasses as dc
from ...arches import Arch
from ...errors import ObjectFormatError
from ...symbols import SymbolBinding
from ...symbols import SymbolKind
from . import consts
from .structs import RELA_SIZE
from .structs import SHDR_SIZE
from .structs import SYM_SIZE
from .structs import Elf64Header
from .structs import Elf64Rela
from .structs import Elf64SectionHeader
from .structs import Elf64Symbol
from .structs import read_string


##


_MACHINE_ARCH: ta.Mapping[int, Arch] = frozendict({
    consts.EM_X86_64: Arch.AMD64,
    consts.EM_AARCH64: Arch.ARM64,
    consts.EM_RISCV: Arch.RV64,
})

_BINDINGS: ta.Mapping[int, SymbolBinding] = frozendict({
    consts.STB_LOCAL: SymbolBinding.LOCAL,
    consts.STB_GLOBAL: SymbolBinding.GLOBAL,
    consts.STB_WEAK: SymbolBinding.WEAK,
})

_KINDS: ta.Mapping[int, SymbolKind] = frozendict({
    consts.STT_NOTYPE: SymbolKind.NONE,
    consts.STT_FUNC: SymbolKind.FUNCTION,
    consts.STT_OBJECT: SymbolKind.OBJECT,
    consts.STT_SECTION: SymbolKind.NONE,
})


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ReadSymbol:
    name: str
    binding: SymbolBinding
    kind: SymbolKind
    section: str | None  # defining section name, or None if undefined/absolute/common
    value: int
    size: int
    is_section: bool = False


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ReadRelocation:
    offset: int
    symbol: str
    elf_type: int
    addend: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ReadSection:
    name: str
    sh_type: int
    flags: int
    data: bytes = dc.field() | dc.field_options(repr_fn='short')
    addralign: int


class ElfObject:
    def __init__(
            self,
            machine_arch: Arch,
            sections: ta.Sequence[ReadSection],
            symbols: ta.Sequence[ReadSymbol],
            relocations: ta.Mapping[str, ta.Sequence[ReadRelocation]],
    ) -> None:
        super().__init__()

        self._machine_arch = machine_arch
        self._sections = tuple(sections)
        self._symbols = tuple(symbols)
        self._relocations = {k: tuple(v) for k, v in relocations.items()}

    @property
    def machine_arch(self) -> Arch:
        return self._machine_arch

    @property
    def sections(self) -> ta.Sequence[ReadSection]:
        return self._sections

    @property
    def symbols(self) -> ta.Sequence[ReadSymbol]:
        return self._symbols

    def section_bytes(self, name: str) -> bytes:
        for s in self._sections:
            if s.name == name:
                return s.data
        raise ObjectFormatError(f'no such section: {name!r}')

    def relocations(self, section_name: str) -> ta.Sequence[ReadRelocation]:
        return self._relocations.get(section_name, ())


class ElfReader:
    def read(self, data: bytes) -> ElfObject:
        header = Elf64Header.unpack(data)
        if header.e_type != consts.ET_REL:
            raise ObjectFormatError(f'unsupported ELF type: {header.e_type}')
        arch = _MACHINE_ARCH.get(header.e_machine)
        if arch is None:
            raise ObjectFormatError(f'unsupported ELF machine: {header.e_machine}')

        shdrs = [
            Elf64SectionHeader.unpack_from(data, header.e_shoff + i * SHDR_SIZE)
            for i in range(header.e_shnum)
        ]
        shstr = data[shdrs[header.e_shstrndx].sh_offset:][:shdrs[header.e_shstrndx].sh_size]

        def sh_name(sh: Elf64SectionHeader) -> str:
            return read_string(shstr, sh.sh_name)

        names = [sh_name(sh) for sh in shdrs]

        sections = [
            ReadSection(
                names[i], sh.sh_type, sh.sh_flags,
                b'' if sh.sh_type == consts.SHT_NOBITS else data[sh.sh_offset:sh.sh_offset + sh.sh_size],
                sh.sh_addralign,
            )
            for i, sh in enumerate(shdrs)
            if i != 0
        ]

        symbols, symbol_names = self._read_symbols(data, shdrs, names)
        relocations = self._read_relocations(data, shdrs, names, symbol_names)

        return ElfObject(arch, sections, symbols, relocations)

    def _read_symbols(
            self,
            data: bytes,
            shdrs: ta.Sequence[Elf64SectionHeader],
            names: ta.Sequence[str],
    ) -> tuple[list[ReadSymbol], list[str]]:
        symtab_idx = next((i for i, sh in enumerate(shdrs) if sh.sh_type == consts.SHT_SYMTAB), None)
        if symtab_idx is None:
            return [], []
        symtab = shdrs[symtab_idx]
        strtab = shdrs[symtab.sh_link]
        strdata = data[strtab.sh_offset:strtab.sh_offset + strtab.sh_size]

        out: list[ReadSymbol] = []
        ordered_names: list[str] = []
        count = symtab.sh_size // SYM_SIZE
        for i in range(count):
            sym = Elf64Symbol.unpack_from(data, symtab.sh_offset + i * SYM_SIZE)
            stype = consts.st_type(sym.st_info)
            name = read_string(strdata, sym.st_name) if sym.st_name else ''
            if stype == consts.STT_SECTION:
                name = names[sym.st_shndx]
            ordered_names.append(name)
            if i == 0:
                continue
            section = None
            if sym.st_shndx not in (consts.SHN_UNDEF, consts.SHN_ABS, consts.SHN_COMMON):
                section = names[sym.st_shndx]
            out.append(ReadSymbol(
                name=name,
                binding=_BINDINGS.get(consts.st_binding(sym.st_info), SymbolBinding.LOCAL),
                kind=_KINDS.get(stype, SymbolKind.NONE),
                section=section,
                value=sym.st_value,
                size=sym.st_size,
                is_section=stype == consts.STT_SECTION,
            ))
        return out, ordered_names

    def _read_relocations(
            self,
            data: bytes,
            shdrs: ta.Sequence[Elf64SectionHeader],
            names: ta.Sequence[str],
            symbol_names: ta.Sequence[str],
    ) -> dict[str, list[ReadRelocation]]:
        out: dict[str, list[ReadRelocation]] = {}
        for sh in shdrs:
            if sh.sh_type != consts.SHT_RELA:
                continue
            target = names[sh.sh_info]
            relas: list[ReadRelocation] = []
            for i in range(sh.sh_size // RELA_SIZE):
                rela = Elf64Rela.unpack_from(data, sh.sh_offset + i * RELA_SIZE)
                relas.append(ReadRelocation(
                    offset=rela.r_offset,
                    symbol=symbol_names[consts.r_sym(rela.r_info)],
                    elf_type=consts.r_type(rela.r_info),
                    addend=rela.r_addend,
                ))
            out[target] = relas
        return out
