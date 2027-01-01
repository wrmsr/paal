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
        n = len(data)
        try:
            header = Elf64Header.unpack(data)
        except Exception as exc:
            if isinstance(exc, ObjectFormatError):
                raise
            raise ObjectFormatError(f'invalid ELF64 header: {exc}') from exc
        if header.e_type != consts.ET_REL:
            raise ObjectFormatError(f'unsupported ELF type: {header.e_type}')
        arch = _MACHINE_ARCH.get(header.e_machine)
        if arch is None:
            raise ObjectFormatError(f'unsupported ELF machine: {header.e_machine}')
        if header.e_shoff + header.e_shnum * SHDR_SIZE > n:
            raise ObjectFormatError(
                f'ELF section header table out of bounds (shoff={header.e_shoff}, shnum={header.e_shnum})',
            )

        shdrs = [
            Elf64SectionHeader.unpack_from(data, header.e_shoff + i * SHDR_SIZE)
            for i in range(header.e_shnum)
        ]
        if not (0 <= header.e_shstrndx < len(shdrs)):
            raise ObjectFormatError(f'ELF e_shstrndx out of range: {header.e_shstrndx}')
        shstr_hdr = shdrs[header.e_shstrndx]
        if shstr_hdr.sh_offset + shstr_hdr.sh_size > n:
            raise ObjectFormatError('ELF section string table out of bounds')
        shstr = data[shstr_hdr.sh_offset:shstr_hdr.sh_offset + shstr_hdr.sh_size]

        def sh_name(sh: Elf64SectionHeader) -> str:
            try:
                return read_string(shstr, sh.sh_name)
            except (ValueError, UnicodeDecodeError) as exc:
                raise ObjectFormatError(f'invalid ELF section name at offset {sh.sh_name}') from exc

        names = [sh_name(sh) for sh in shdrs]

        sections: list[ReadSection] = []
        for i, sh in enumerate(shdrs):
            if i == 0:
                continue
            if sh.sh_type == consts.SHT_NOBITS:
                sdata = b''
            else:
                if sh.sh_offset + sh.sh_size > n:
                    raise ObjectFormatError(f'ELF section {names[i]!r} data out of bounds')
                sdata = data[sh.sh_offset:sh.sh_offset + sh.sh_size]
            sections.append(ReadSection(names[i], sh.sh_type, sh.sh_flags, sdata, sh.sh_addralign))

        symbols, symbol_names = self._read_symbols(data, shdrs, names)
        relocations = self._read_relocations(data, shdrs, names, symbol_names)

        return ElfObject(arch, sections, symbols, relocations)

    def _read_symbols(
            self,
            data: bytes,
            shdrs: ta.Sequence[Elf64SectionHeader],
            names: ta.Sequence[str],
    ) -> tuple[list[ReadSymbol], list[str]]:
        n = len(data)
        symtab_idx = next((i for i, sh in enumerate(shdrs) if sh.sh_type == consts.SHT_SYMTAB), None)
        if symtab_idx is None:
            return [], []
        symtab = shdrs[symtab_idx]
        if symtab.sh_offset + symtab.sh_size > n:
            raise ObjectFormatError('ELF symbol table out of bounds')
        if not (0 <= symtab.sh_link < len(shdrs)):
            raise ObjectFormatError(f'ELF symtab sh_link out of range: {symtab.sh_link}')
        strtab = shdrs[symtab.sh_link]
        if strtab.sh_offset + strtab.sh_size > n:
            raise ObjectFormatError('ELF string table out of bounds')
        strdata = data[strtab.sh_offset:strtab.sh_offset + strtab.sh_size]

        out: list[ReadSymbol] = []
        ordered_names: list[str] = []
        count = symtab.sh_size // SYM_SIZE
        for i in range(count):
            sym = Elf64Symbol.unpack_from(data, symtab.sh_offset + i * SYM_SIZE)
            stype = consts.st_type(sym.st_info)
            try:
                name = read_string(strdata, sym.st_name) if sym.st_name else ''
            except (ValueError, UnicodeDecodeError) as exc:
                raise ObjectFormatError(f'invalid ELF symbol name at offset {sym.st_name}') from exc
            if stype == consts.STT_SECTION:
                if sym.st_shndx >= len(names):
                    raise ObjectFormatError(f'ELF section symbol st_shndx out of range: {sym.st_shndx}')
                name = names[sym.st_shndx]
            ordered_names.append(name)
            if i == 0:
                continue
            section = None
            if sym.st_shndx not in (consts.SHN_UNDEF, consts.SHN_ABS, consts.SHN_COMMON):
                if sym.st_shndx >= len(names):
                    raise ObjectFormatError(f'ELF symbol st_shndx out of range: {sym.st_shndx}')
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
        n = len(data)
        out: dict[str, list[ReadRelocation]] = {}
        for sh in shdrs:
            if sh.sh_type != consts.SHT_RELA:
                continue
            if sh.sh_info >= len(names):
                raise ObjectFormatError(f'ELF rela sh_info out of range: {sh.sh_info}')
            if sh.sh_offset + sh.sh_size > n:
                raise ObjectFormatError(f'ELF rela section for {names[sh.sh_info]!r} out of bounds')
            target = names[sh.sh_info]
            relas: list[ReadRelocation] = []
            for i in range(sh.sh_size // RELA_SIZE):
                rela = Elf64Rela.unpack_from(data, sh.sh_offset + i * RELA_SIZE)
                sym_idx = consts.r_sym(rela.r_info)
                if sym_idx >= len(symbol_names):
                    raise ObjectFormatError(f'ELF rela symbol index out of range: {sym_idx}')
                relas.append(ReadRelocation(
                    offset=rela.r_offset,
                    symbol=symbol_names[sym_idx],
                    elf_type=consts.r_type(rela.r_info),
                    addend=rela.r_addend,
                ))
            out[target] = relas
        return out
