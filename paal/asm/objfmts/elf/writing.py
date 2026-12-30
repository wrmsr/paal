"""
The ELF64 relocatable object writer. Produces an ``ET_REL`` object gcc and clang link identically: the allocated
sections (.text/.rodata/.data/.bss), a symbol table (a NUL entry, section symbols and other locals, then globals, with
sh_info marking the first global), `.rela.*` tables with explicit addends, the string tables, and an empty
`.note.GNU-stack` to keep modern linkers from warning about an executable stack.
"""
import typing as ta

from ....utils import check
from ....utils import dataclasses as dc
from ...amd64.relocationkinds import Amd64RelocationKind
from ...arches import Arch
from ...arm64.lite.fields import Arm64RelocationKind
from ...modules import Module
from ...sections import Section
from ...sections import SectionKind
from ...symbols import CommonSymbolDef
from ...symbols import SectionSymbolDef
from ...symbols import Symbol
from ...symbols import SymbolBinding
from ...symbols import SymbolKind
from ...symbols import UndefinedSymbolDef
from . import consts
from .structs import Elf64Header
from .structs import Elf64Rela
from .structs import Elf64SectionHeader
from .structs import Elf64Symbol
from .structs import StringTable
from .targets import elf_target


##


_ALLOC_ORDER: ta.Sequence[SectionKind] = (
    SectionKind.TEXT,
    SectionKind.RODATA,
    SectionKind.DATA,
    SectionKind.INIT_ARRAY,
    SectionKind.FINI_ARRAY,
    SectionKind.TDATA,
    SectionKind.BSS,
    SectionKind.TBSS,
    SectionKind.DEBUG_LINE,
)

_SECTION_NAMES: ta.Mapping[SectionKind, str] = frozendict({
    SectionKind.TEXT: '.text',
    SectionKind.RODATA: '.rodata',
    SectionKind.DATA: '.data',
    SectionKind.INIT_ARRAY: '.init_array',
    SectionKind.FINI_ARRAY: '.fini_array',
    SectionKind.TDATA: '.tdata',
    SectionKind.BSS: '.bss',
    SectionKind.TBSS: '.tbss',
    SectionKind.DEBUG_LINE: '.debug_line',
})

_SECTION_FLAGS: ta.Mapping[SectionKind, int] = frozendict({
    SectionKind.TEXT: consts.SHF_ALLOC | consts.SHF_EXECINSTR,
    SectionKind.RODATA: consts.SHF_ALLOC,
    SectionKind.DATA: consts.SHF_ALLOC | consts.SHF_WRITE,
    SectionKind.INIT_ARRAY: consts.SHF_ALLOC | consts.SHF_WRITE,
    SectionKind.FINI_ARRAY: consts.SHF_ALLOC | consts.SHF_WRITE,
    SectionKind.TDATA: consts.SHF_ALLOC | consts.SHF_WRITE | consts.SHF_TLS,
    SectionKind.BSS: consts.SHF_ALLOC | consts.SHF_WRITE,
    SectionKind.TBSS: consts.SHF_ALLOC | consts.SHF_WRITE | consts.SHF_TLS,
    SectionKind.DEBUG_LINE: 0,
})

_SECTION_TYPES: ta.Mapping[SectionKind, int] = frozendict({
    SectionKind.INIT_ARRAY: consts.SHT_INIT_ARRAY,
    SectionKind.FINI_ARRAY: consts.SHT_FINI_ARRAY,
})

_TLS_RELOC_KINDS: ta.AbstractSet[ta.Any] = frozenset((
    Amd64RelocationKind.TPOFF32,
    Amd64RelocationKind.GOTTPOFF,
    Arm64RelocationKind.TLSLE_ADD_TPREL_HI12,
    Arm64RelocationKind.TLSLE_ADD_TPREL_LO12_NC,
    Arm64RelocationKind.TLSIE_ADR_GOTTPREL_PAGE21,
    Arm64RelocationKind.TLSIE_LD64_GOTTPREL_LO12_NC,
))

_SYMBOL_TYPES: ta.Mapping[SymbolKind, int] = frozendict({
    SymbolKind.NONE: consts.STT_NOTYPE,
    SymbolKind.FUNCTION: consts.STT_FUNC,
    SymbolKind.OBJECT: consts.STT_OBJECT,
})


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True)
class _Blob:
    name: str
    sh_type: int
    flags: int
    data: bytes = dc.field() | dc.field_options(repr_fn='short')
    addralign: int
    entsize: int = 0
    link: int = 0
    info: int = 0
    size_override: int | None = None  # for NOBITS


class ElfWriter:
    def __init__(self, arch: Arch) -> None:
        super().__init__()

        self._arch = arch
        self._target = elf_target(arch)

    def write(self, module: Module) -> bytes:
        present = [k for k in _ALLOC_ORDER if any(s.kind is k for s in module.sections)]
        sections = {s.kind: s for s in module.sections}

        # section index assignment: 0 null, allocated sections, .symtab, .strtab, .rela.*, .note.GNU-stack, .shstrtab
        alloc_index: dict[SectionKind, int] = {}
        idx = 1
        for k in present:
            alloc_index[k] = idx
            idx += 1
        symtab_index = idx
        idx += 1
        strtab_index = idx
        idx += 1

        reloc_present = [k for k in present if sections[k].relocations]
        rela_index: dict[SectionKind, int] = {}
        for k in reloc_present:
            rela_index[k] = idx
            idx += 1
        idx += 1  # .note.GNU-stack
        shstrtab_index = idx

        strtab = StringTable()
        syms, sym_index = self._build_symbols(module, present, alloc_index, strtab)

        blobs: list[_Blob] = []
        for k in present:
            sec = sections[k]
            sh_type = _SECTION_TYPES.get(k, consts.SHT_NOBITS if k.is_zerofill else consts.SHT_PROGBITS)
            blobs.append(_Blob(
                _SECTION_NAMES[k],
                sh_type,
                _SECTION_FLAGS[k],
                b'' if k.is_zerofill else sec.data,
                max(1, sec.alignment),
                entsize=8 if k in (SectionKind.INIT_ARRAY, SectionKind.FINI_ARRAY) else 0,
                size_override=sec.size if k.is_zerofill else None,
            ))
        blobs.append(_Blob(
            '.symtab',
            consts.SHT_SYMTAB,
            0,
            b''.join(s.pack() for s in syms),
            8,
            entsize=24,
            link=strtab_index,
            info=self._first_global(syms),
        ))
        blobs.append(_Blob('.strtab', consts.SHT_STRTAB, 0, strtab.bytes(), 1))
        for k in reloc_present:
            relas = self._build_relas(sections[k], sym_index)
            blobs.append(_Blob(
                f'.rela{_SECTION_NAMES[k]}',
                consts.SHT_RELA,
                consts.SHF_INFO_LINK,
                b''.join(r.pack() for r in relas),
                8,
                entsize=24,
                link=symtab_index,
                info=alloc_index[k],
            ))
        blobs.append(_Blob('.note.GNU-stack', consts.SHT_PROGBITS, 0, b'', 1))

        return self._assemble(blobs, shstrtab_index)

    def _build_symbols(
            self,
            module: Module,
            present: ta.Sequence[SectionKind],
            alloc_index: ta.Mapping[SectionKind, int],
            strtab: StringTable,
    ) -> tuple[list[Elf64Symbol], dict[str, int]]:
        syms: list[Elf64Symbol] = [Elf64Symbol(0, 0, 0, 0, 0, 0)]
        sym_index: dict[str, int] = {}

        # section symbols (local)
        section_sym_index: dict[SectionKind, int] = {}
        for k in present:
            section_sym_index[k] = len(syms)
            syms.append(Elf64Symbol(0, consts.st_info(consts.STB_LOCAL, consts.STT_SECTION), 0, alloc_index[k], 0, 0))

        defined = [s for s in module.symbols.values() if not isinstance(s.defn, UndefinedSymbolDef)]
        locals_ = [s for s in defined if s.binding is SymbolBinding.LOCAL]
        globals_ = [s for s in defined if s.binding in (SymbolBinding.GLOBAL, SymbolBinding.WEAK)]

        for s in locals_:
            sym_index[s.name] = len(syms)
            syms.append(self._encode_symbol(s, alloc_index, strtab))
        for s in globals_:
            sym_index[s.name] = len(syms)
            syms.append(self._encode_symbol(s, alloc_index, strtab))

        # undefined symbols referenced by relocations (including explicit UndefinedSymbolDef entries)
        tls_undefs: set[str] = set()
        for sec in module.sections:
            for r in sec.relocations:
                if r.kind in _TLS_RELOC_KINDS and isinstance(r.target, str):
                    tls_undefs.add(r.target)
        for s in module.symbols.values():
            if not isinstance(s.defn, UndefinedSymbolDef) or s.name in sym_index:
                continue
            sym_index[s.name] = len(syms)
            binding = consts.STB_WEAK if s.binding is SymbolBinding.WEAK else consts.STB_GLOBAL
            stype = consts.STT_TLS if s.name in tls_undefs else _SYMBOL_TYPES[s.kind]
            syms.append(Elf64Symbol(strtab.add(s.name), consts.st_info(binding, stype), 0, 0, 0, 0))
        for name in module.undefined_symbol_names():
            if name in sym_index:
                continue
            sym_index[name] = len(syms)
            stype = consts.STT_TLS if name in tls_undefs else consts.STT_NOTYPE
            syms.append(Elf64Symbol(strtab.add(name), consts.st_info(consts.STB_GLOBAL, stype), 0, 0, 0, 0))

        # let section-relative relocations (rare for us) also resolve to section symbols by name if needed
        for k in present:
            sym_index.setdefault(f'$section${k.name}', section_sym_index[k])

        return syms, sym_index

    def _encode_symbol(
            self,
            s: Symbol,
            alloc_index: ta.Mapping[SectionKind, int],
            strtab: StringTable,
    ) -> Elf64Symbol:
        if s.binding is SymbolBinding.LOCAL:
            binding = consts.STB_LOCAL
        elif s.binding is SymbolBinding.WEAK:
            binding = consts.STB_WEAK
        else:
            binding = consts.STB_GLOBAL
        stype = _SYMBOL_TYPES[s.kind]
        name = strtab.add(s.name)
        if isinstance(s.defn, SectionSymbolDef):
            sec_kind = s.defn.section.kind
            if sec_kind in (SectionKind.TDATA, SectionKind.TBSS):
                stype = consts.STT_TLS
            return Elf64Symbol(
                name,
                consts.st_info(binding, stype),
                0,
                alloc_index[sec_kind],
                s.defn.offset,
                s.size,
            )
        if isinstance(s.defn, CommonSymbolDef):
            return Elf64Symbol(
                name,
                consts.st_info(consts.STB_GLOBAL, consts.STT_OBJECT),
                0,
                consts.SHN_COMMON,
                s.defn.alignment,
                s.defn.size,
            )
        raise TypeError(s.defn)

    def _first_global(self, syms: ta.Sequence[Elf64Symbol]) -> int:
        for i, s in enumerate(syms):
            if consts.st_binding(s.st_info) == consts.STB_GLOBAL:
                return i
        return len(syms)

    def _build_relas(self, section: Section, sym_index: ta.Mapping[str, int]) -> list[Elf64Rela]:
        out: list[Elf64Rela] = []
        for r in section.relocations:
            name = check.isinstance(r.target, str)
            try:
                rtype = self._target.reloc_types[r.kind]
            except KeyError:
                raise ValueError(f'no ELF relocation type for {r.kind} on {self._arch}') from None
            si = sym_index[name]
            out.append(Elf64Rela(r.offset, consts.r_info(si, rtype), r.addend))
        return out

    def _assemble(self, blobs: ta.Sequence[_Blob], shstrtab_index: int) -> bytes:
        shstrtab = StringTable()
        name_offs = [shstrtab.add('')] + [shstrtab.add(b.name) for b in blobs] + [shstrtab.add('.shstrtab')]

        # file layout: header, then each blob's data (NOBITS occupy no space), then shstrtab, then section headers
        from .structs import EHDR_SIZE  # noqa: PLC0415

        offset = EHDR_SIZE
        data_parts: list[bytes] = []
        blob_offsets: list[int] = []
        for b in blobs:
            align = b.addralign
            pad = (-offset) % align if align > 1 else 0
            if pad:
                data_parts.append(bytes(pad))
                offset += pad
            blob_offsets.append(offset)
            if b.sh_type != consts.SHT_NOBITS:
                data_parts.append(b.data)
                offset += len(b.data)

        shstr_offset = offset
        shstr_bytes = shstrtab.bytes()
        data_parts.append(shstr_bytes)
        offset += len(shstr_bytes)

        pad = (-offset) % 8
        if pad:
            data_parts.append(bytes(pad))
            offset += pad
        shoff = offset

        shdrs: list[Elf64SectionHeader] = [Elf64SectionHeader(0, consts.SHT_NULL)]
        for b, noff, blob_off in zip(blobs, name_offs[1:-1], blob_offsets):
            size = b.size_override if b.size_override is not None else len(b.data)
            shdrs.append(Elf64SectionHeader(
                sh_name=noff,
                sh_type=b.sh_type,
                sh_flags=b.flags,
                sh_offset=blob_off,
                sh_size=size,
                sh_link=b.link,
                sh_info=b.info,
                sh_addralign=b.addralign,
                sh_entsize=b.entsize,
            ))
        shdrs.append(Elf64SectionHeader(
            sh_name=name_offs[-1],
            sh_type=consts.SHT_STRTAB,
            sh_offset=shstr_offset,
            sh_size=len(shstr_bytes),
            sh_addralign=1,
        ))

        header = Elf64Header(
            e_type=consts.ET_REL,
            e_machine=self._target.machine,
            e_shoff=shoff,
            e_shnum=len(shdrs),
            e_shstrndx=shstrtab_index,
        )
        check.state(shstrtab_index == len(shdrs) - 1)

        return header.pack() + b''.join(data_parts) + b''.join(sh.pack() for sh in shdrs)
