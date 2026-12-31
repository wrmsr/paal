"""
The ELF64 relocatable object writer. Produces an ``ET_REL`` object gcc and clang link identically: the allocated
sections (.text/.rodata/.data/.bss), a symbol table (a NUL entry, section symbols and other locals, then globals, with
sh_info marking the first global), `.rela.*` tables with explicit addends, the string tables, and an empty
`.note.GNU-stack` to keep modern linkers from warning about an executable stack.
"""
import typing as ta

from ....utils import check
from ....utils import dataclasses as dc
from ...arch.amd64.relocationkinds import Amd64RelocationKind
from ...arch.arm64.lite.fields import Arm64RelocationKind
from ...arches import Arch
from ...modules import Module
from ...sections import SectionKind
from ...symbols import CommonSymbolDef
from ...symbols import SectionSymbolDef
from ...symbols import Symbol
from ...symbols import SymbolBinding
from ...symbols import SymbolKind
from ...symbols import SymbolVisibility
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
    SectionKind.EH_FRAME,
    SectionKind.DATA,
    SectionKind.INIT_ARRAY,
    SectionKind.FINI_ARRAY,
    SectionKind.TDATA,
    SectionKind.BSS,
    SectionKind.TBSS,
    SectionKind.DEBUG_LINE,
    SectionKind.DEBUG_ABBREV,
    SectionKind.DEBUG_INFO,
)

_SECTION_NAMES: ta.Mapping[SectionKind, str] = frozendict({
    SectionKind.TEXT: '.text',
    SectionKind.RODATA: '.rodata',
    SectionKind.EH_FRAME: '.eh_frame',
    SectionKind.DATA: '.data',
    SectionKind.INIT_ARRAY: '.init_array',
    SectionKind.FINI_ARRAY: '.fini_array',
    SectionKind.TDATA: '.tdata',
    SectionKind.BSS: '.bss',
    SectionKind.TBSS: '.tbss',
    SectionKind.DEBUG_LINE: '.debug_line',
    SectionKind.DEBUG_ABBREV: '.debug_abbrev',
    SectionKind.DEBUG_INFO: '.debug_info',
})

_SECTION_FLAGS: ta.Mapping[SectionKind, int] = frozendict({
    SectionKind.TEXT: consts.SHF_ALLOC | consts.SHF_EXECINSTR,
    SectionKind.RODATA: consts.SHF_ALLOC,
    SectionKind.EH_FRAME: consts.SHF_ALLOC,
    SectionKind.DATA: consts.SHF_ALLOC | consts.SHF_WRITE,
    SectionKind.INIT_ARRAY: consts.SHF_ALLOC | consts.SHF_WRITE,
    SectionKind.FINI_ARRAY: consts.SHF_ALLOC | consts.SHF_WRITE,
    SectionKind.TDATA: consts.SHF_ALLOC | consts.SHF_WRITE | consts.SHF_TLS,
    SectionKind.BSS: consts.SHF_ALLOC | consts.SHF_WRITE,
    SectionKind.TBSS: consts.SHF_ALLOC | consts.SHF_WRITE | consts.SHF_TLS,
    SectionKind.DEBUG_LINE: 0,
    SectionKind.DEBUG_ABBREV: 0,
    SectionKind.DEBUG_INFO: 0,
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

        # Build output section descriptors: split INIT_ARRAY/FINI_ARRAY by entry priority when present so
        # `.init_array.<NNNNN>` / `.fini_array.<NNNNN>` sort accurately under both `ElfLinker` and system `ld`.
        # Each spec: (kind, sec_name, data, size, align, relocs)
        out_specs: list[tuple[SectionKind, str, bytes, int, int, tuple[ta.Any, ...]]] = []
        # Map (SectionKind, orig_offset) -> (shndx, new_offset) for split priority sections.
        split_slot_map: dict[tuple[SectionKind, int], tuple[int, int]] = {}
        alloc_index: dict[SectionKind, int] = {}

        for k in present:
            sec = sections[k]
            if k in (SectionKind.INIT_ARRAY, SectionKind.FINI_ARRAY) and sec.entry_priorities:
                by_prio: dict[int | None, list[int]] = {}
                for off in range(0, sec.size, 8):
                    prio = sec.entry_priorities.get(off)
                    by_prio.setdefault(prio, []).append(off)
                relocs_by_slot: dict[int, list[ta.Any]] = {}
                for r in sec.relocations:
                    slot = (r.offset // 8) * 8
                    relocs_by_slot.setdefault(slot, []).append(r)
                raw = sec.data
                for prio in sorted(by_prio, key=lambda p: (p is None, p or 0)):
                    shndx = len(out_specs) + 1
                    alloc_index.setdefault(k, shndx)
                    sname = _SECTION_NAMES[k] if prio is None else f'{_SECTION_NAMES[k]}.{prio:05d}'
                    buf = bytearray()
                    srelocs = []
                    for old_off in by_prio[prio]:
                        new_off = len(buf)
                        split_slot_map[(k, old_off)] = (shndx, new_off)
                        buf.extend(raw[old_off:old_off + 8])
                        for r in relocs_by_slot.get(old_off, ()):
                            srelocs.append(r.shifted(new_off - old_off))
                    out_specs.append((k, sname, bytes(buf), len(buf), max(8, sec.alignment), tuple(srelocs)))
            else:
                shndx = len(out_specs) + 1
                alloc_index[k] = shndx
                out_specs.append((
                    k,
                    _SECTION_NAMES[k],
                    b'' if k.is_zerofill else sec.data,
                    sec.size,
                    max(1, sec.alignment),
                    tuple(sec.relocations),
                ))

        # section index assignment: 0 null, allocated sections, .symtab, .strtab, .rela.*, .note.GNU-stack, .shstrtab
        idx = len(out_specs) + 1
        symtab_index = idx
        idx += 1
        strtab_index = idx
        idx += 1

        reloc_indices = [i for i, sp in enumerate(out_specs) if sp[5]]
        idx += len(reloc_indices)
        idx += 1  # .note.GNU-stack
        shstrtab_index = idx

        strtab = StringTable()
        syms, sym_index = self._build_symbols(module, out_specs, alloc_index, split_slot_map, strtab)

        blobs: list[_Blob] = []
        for k, sname, sdata, ssize, salign, _srelocs in out_specs:
            sh_type = _SECTION_TYPES.get(k, consts.SHT_NOBITS if k.is_zerofill else consts.SHT_PROGBITS)
            blobs.append(_Blob(
                sname,
                sh_type,
                _SECTION_FLAGS[k],
                sdata,
                salign,
                entsize=8 if k in (SectionKind.INIT_ARRAY, SectionKind.FINI_ARRAY) else 0,
                size_override=ssize if k.is_zerofill else None,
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
        for si in reloc_indices:
            _k, sname, _sdata, _ssize, _salign, spec_relocs = out_specs[si]
            relas = self._build_relas_from(spec_relocs, sym_index)
            blobs.append(_Blob(
                f'.rela{sname}',
                consts.SHT_RELA,
                consts.SHF_INFO_LINK,
                b''.join(r.pack() for r in relas),
                8,
                entsize=24,
                link=symtab_index,
                info=si + 1,
            ))
        blobs.append(_Blob('.note.GNU-stack', consts.SHT_PROGBITS, 0, b'', 1))

        return self._assemble(blobs, shstrtab_index)

    def _build_symbols(
            self,
            module: Module,
            out_specs: ta.Sequence[tuple[SectionKind, str, bytes, int, int, tuple[ta.Any, ...]]],
            alloc_index: ta.Mapping[SectionKind, int],
            split_slot_map: ta.Mapping[tuple[SectionKind, int], tuple[int, int]],
            strtab: StringTable,
    ) -> tuple[list[Elf64Symbol], dict[str, int]]:
        syms: list[Elf64Symbol] = [Elf64Symbol(0, 0, 0, 0, 0, 0)]
        sym_index: dict[str, int] = {}

        # section symbols (local)
        section_sym_index: dict[SectionKind, int] = {}
        for si, (k, _sname, _sd, _ss, _sa, _sr) in enumerate(out_specs):
            section_sym_index.setdefault(k, len(syms))
            syms.append(Elf64Symbol(0, consts.st_info(consts.STB_LOCAL, consts.STT_SECTION), 0, si + 1, 0, 0))

        defined = [s for s in module.symbols.values() if not isinstance(s.defn, UndefinedSymbolDef)]
        locals_ = [s for s in defined if s.binding is SymbolBinding.LOCAL]
        globals_ = [s for s in defined if s.binding in (SymbolBinding.GLOBAL, SymbolBinding.WEAK)]

        for s in locals_:
            sym_index[s.name] = len(syms)
            syms.append(self._encode_symbol(s, alloc_index, split_slot_map, strtab))
        for s in globals_:
            sym_index[s.name] = len(syms)
            syms.append(self._encode_symbol(s, alloc_index, split_slot_map, strtab))

        # Bind `$section$<KIND>` names to the local STT_SECTION symbols BEFORE collecting undefineds!
        for k, sym_idx in section_sym_index.items():
            sym_index.setdefault(f'$section${k.name}', sym_idx)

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

        return syms, sym_index

    def _encode_symbol(
            self,
            s: Symbol,
            alloc_index: ta.Mapping[SectionKind, int],
            split_slot_map: ta.Mapping[tuple[SectionKind, int], tuple[int, int]],
            strtab: StringTable,
    ) -> Elf64Symbol:
        if s.binding is SymbolBinding.LOCAL:
            binding = consts.STB_LOCAL
        elif s.binding is SymbolBinding.WEAK:
            binding = consts.STB_WEAK
        else:
            binding = consts.STB_GLOBAL
        stype = _SYMBOL_TYPES[s.kind]
        st_other = consts.STV_HIDDEN if s.visibility is SymbolVisibility.HIDDEN else consts.STV_DEFAULT
        name = strtab.add(s.name)
        if isinstance(s.defn, SectionSymbolDef):
            sec_kind = s.defn.section.kind
            if sec_kind in (SectionKind.TDATA, SectionKind.TBSS):
                stype = consts.STT_TLS
            mapped = split_slot_map.get((sec_kind, s.defn.offset))
            if mapped is not None:
                shndx, off = mapped
            else:
                shndx, off = alloc_index[sec_kind], s.defn.offset
            return Elf64Symbol(
                name,
                consts.st_info(binding, stype),
                st_other,
                shndx,
                off,
                s.size,
            )
        if isinstance(s.defn, CommonSymbolDef):
            return Elf64Symbol(
                name,
                consts.st_info(consts.STB_GLOBAL, consts.STT_OBJECT),
                st_other,
                consts.SHN_COMMON,
                s.defn.alignment,
                s.defn.size,
            )
        raise TypeError(s.defn)

    def _first_global(self, syms: ta.Sequence[Elf64Symbol]) -> int:
        for i, s in enumerate(syms):
            if i > 0 and consts.st_binding(s.st_info) != consts.STB_LOCAL:
                return i
        return len(syms)

    def _build_relas_from(self, relocations: ta.Sequence[ta.Any], sym_index: ta.Mapping[str, int]) -> list[Elf64Rela]:
        out: list[Elf64Rela] = []
        for r in relocations:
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
