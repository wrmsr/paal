"""
The Mach-O relocatable object writer (``MH_OBJECT``). One anonymous ``LC_SEGMENT_64`` holds the sections
(__text/__const/__data and a trailing __bss zerofill), followed by LC_BUILD_VERSION, LC_SYMTAB and LC_DYSYMTAB. Symbols
are ordered locals, external-defined, undefined, with LC_DYSYMTAB recording the index ranges.

Both architectures store absolute pointers' addends in place. For instructions, x86_64 carries the addend in the
instruction bytes (the linker applies the PC adjustment via r_pcrel). Arm64 carries a nonzero addend in a preceding
``ARM64_RELOC_ADDEND`` entry.
"""
import typing as ta

from ....utils import check
from ....utils import dataclasses as dc
from ...arches import Arch
from ...bits import align_up
from ...bits import fits_sint
from ...lite.errors import RelocationError
from ...modules import Module
from ...sections import SectionKind
from ...symbols import CommonSymbolDef
from ...symbols import SectionSymbolDef
from ...symbols import Symbol
from ...symbols import SymbolBinding
from ...symbols import SymbolVisibility
from ...symbols import UndefinedSymbolDef
from . import consts
from .structs import HEADER_SIZE
from .structs import NLIST_SIZE
from .structs import RELOC_SIZE
from .structs import SECTION_SIZE
from .structs import SEGMENT_SIZE
from .structs import BuildVersionCommand
from .structs import DysymtabCommand
from .structs import MachHeader
from .structs import Nlist64
from .structs import RelocationInfo
from .structs import Section64
from .structs import SegmentCommand64
from .structs import SymtabCommand
from .targets import MachoReloc
from .targets import macho_target


##


# section list order; zerofill sections (__bss, __thread_bss) must come last in the segment
_SECTION_ORDER: ta.Sequence[SectionKind] = (
    SectionKind.TEXT,
    SectionKind.RODATA,
    SectionKind.EH_FRAME,
    SectionKind.DATA,
    SectionKind.INIT_ARRAY,
    SectionKind.FINI_ARRAY,
    SectionKind.TDATA,
    SectionKind.TLV_VARS,
    SectionKind.DEBUG_LINE,
    SectionKind.DEBUG_ABBREV,
    SectionKind.DEBUG_INFO,
    SectionKind.BSS,
    SectionKind.TBSS,
)

_SECT_SEG_NAMES: ta.Mapping[SectionKind, tuple[str, str]] = frozendict({
    SectionKind.TEXT: ('__text', '__TEXT'),
    SectionKind.RODATA: ('__const', '__TEXT'),
    SectionKind.EH_FRAME: ('__eh_frame', '__TEXT'),
    SectionKind.DATA: ('__data', '__DATA'),
    SectionKind.INIT_ARRAY: ('__mod_init_func', '__DATA'),
    SectionKind.FINI_ARRAY: ('__mod_term_func', '__DATA'),
    SectionKind.TDATA: ('__thread_data', '__DATA'),
    SectionKind.TLV_VARS: ('__thread_vars', '__DATA'),
    SectionKind.DEBUG_LINE: ('__debug_line', '__DWARF'),
    SectionKind.DEBUG_ABBREV: ('__debug_abbrev', '__DWARF'),
    SectionKind.DEBUG_INFO: ('__debug_info', '__DWARF'),
    SectionKind.BSS: ('__bss', '__DATA'),
    SectionKind.TBSS: ('__thread_bss', '__DATA'),
})


def _section_flags(kind: SectionKind) -> int:
    if kind is SectionKind.TEXT:
        return consts.S_ATTR_PURE_INSTRUCTIONS | consts.S_ATTR_SOME_INSTRUCTIONS
    if kind in (SectionKind.DEBUG_LINE, SectionKind.DEBUG_ABBREV, SectionKind.DEBUG_INFO):
        return consts.S_ATTR_DEBUG
    if kind is SectionKind.BSS:
        return consts.S_ZEROFILL
    if kind is SectionKind.INIT_ARRAY:
        return consts.S_MOD_INIT_FUNC_POINTERS
    if kind is SectionKind.FINI_ARRAY:
        return consts.S_MOD_TERM_FUNC_POINTERS
    if kind is SectionKind.TDATA:
        return consts.S_THREAD_LOCAL_REGULAR
    if kind is SectionKind.TBSS:
        return consts.S_THREAD_LOCAL_ZEROFILL
    if kind is SectionKind.TLV_VARS:
        return consts.S_THREAD_LOCAL_VARIABLES
    return consts.S_REGULAR


def _log2_align(alignment: int) -> int:
    return max(0, (alignment - 1).bit_length()) if alignment > 1 else 0


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True)
class _Sec:
    kind: SectionKind
    index: int          # 1-based
    addr: int
    size: int
    align_log2: int
    data: bytes = dc.field() | dc.field_options(repr_fn='short')  # empty for zerofill
    relocs: list[RelocationInfo] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    reloff: int = 0


class MachoWriter:
    def __init__(self, arch: Arch, *, minos: tuple[int, int, int] = (11, 0, 0)) -> None:
        super().__init__()

        self._arch = arch
        self._target = macho_target(arch)
        self._minos = (minos[0] << 16) | (minos[1] << 8) | minos[2]

    def write(self, module: Module) -> bytes:
        module_sections = {s.kind: s for s in module.sections}
        present = [k for k in _SECTION_ORDER if k in module_sections]

        secs, vmsize, filesize = self._lay_out_sections(module_sections, present)
        sec_index = {s.kind: s.index for s in secs}

        nlists, sym_index, dysym, strtab = self._build_symbols(module, secs, sec_index)

        patched_data = self._build_relocations(module, module_sections, secs, sym_index)

        return self._assemble(
            secs,
            vmsize,
            filesize,
            patched_data,
            nlists,
            dysym,
            strtab,
        )

    def _lay_out_sections(
            self,
            module_sections: ta.Mapping[SectionKind, ta.Any],
            present: ta.Sequence[SectionKind],
    ) -> tuple[list[_Sec], int, int]:
        secs: list[_Sec] = []
        cursor = 0
        nonzerofill_end = 0
        for i, k in enumerate(present):
            sec = module_sections[k]
            al = max(1, sec.alignment)
            addr = align_up(cursor, al)
            data = b'' if k.is_zerofill else sec.data
            secs.append(_Sec(k, i + 1, addr, sec.size, _log2_align(al), data))
            cursor = addr + sec.size
            if not k.is_zerofill:
                nonzerofill_end = cursor
        return secs, cursor, nonzerofill_end

    def _build_symbols(
            self,
            module: Module,
            secs: ta.Sequence[_Sec],
            sec_index: ta.Mapping[SectionKind, int],
    ) -> tuple[list[Nlist64], dict[str, int], DysymtabCommand, bytes]:
        addr_of_section = {s.kind: s.addr for s in secs}

        section_defined = [s for s in module.symbols.values() if isinstance(s.defn, SectionSymbolDef)]
        commons = [s for s in module.symbols.values() if isinstance(s.defn, CommonSymbolDef)]
        explicit_undefs = [s.name for s in module.symbols.values() if isinstance(s.defn, UndefinedSymbolDef)]
        locals_ = [s for s in section_defined if s.binding is SymbolBinding.LOCAL]
        globals_ = [s for s in section_defined if s.binding in (SymbolBinding.GLOBAL, SymbolBinding.WEAK)]
        undef_names = [
            *explicit_undefs,
            *(n for n in module.undefined_symbol_names() if n not in module.symbols),
        ]

        strtab = bytearray(b'\x00')
        str_off: dict[str, int] = {}

        def add_str(s: str) -> int:
            if s in str_off:
                return str_off[s]
            off = len(strtab)
            strtab.extend(s.encode('utf-8') + b'\x00')
            str_off[s] = off
            return off

        nlists: list[Nlist64] = []
        sym_index: dict[str, int] = {}

        def emit_section_sym(sym: Symbol, ext: bool) -> None:
            sym_index[sym.name] = len(nlists)
            defn = check.isinstance(sym.defn, SectionSymbolDef)
            pext = consts.N_PEXT if (ext and sym.visibility is SymbolVisibility.HIDDEN) else 0
            n_type = consts.N_SECT | (consts.N_EXT if ext else 0) | pext
            n_sect = sec_index[defn.section.kind]
            n_value = addr_of_section[defn.section.kind] + defn.offset
            n_desc = consts.N_WEAK_DEF if sym.binding is SymbolBinding.WEAK else 0
            nlists.append(Nlist64(add_str(sym.name), n_type, n_sect, n_desc, n_value))

        for s in locals_:
            emit_section_sym(s, ext=False)

        iextdef = len(nlists)
        for s in globals_:
            emit_section_sym(s, ext=True)

        # Mach-O encodes common symbols as external N_UNDF with nonzero n_value (size) and log2(align) in n_desc;
        # LC_DYSYMTAB requires all N_UNDF entries (both common and undefined) in the trailing undefined range.
        iundef = len(nlists)
        for s in commons:
            defn = check.isinstance(s.defn, CommonSymbolDef)
            sym_index[s.name] = len(nlists)
            pext = consts.N_PEXT if s.visibility is SymbolVisibility.HIDDEN else 0
            n_type = consts.N_UNDF | consts.N_EXT | pext
            align_log2 = min(_log2_align(defn.alignment), 0x0f)
            n_desc = align_log2 << consts.COMM_ALIGN_SHIFT
            n_value = max(1, defn.size)
            nlists.append(Nlist64(add_str(s.name), n_type, 0, n_desc, n_value))

        for n in undef_names:
            sym_index[n] = len(nlists)
            nlists.append(Nlist64(add_str(n), consts.N_UNDF | consts.N_EXT, 0, 0, 0))

        dysym = DysymtabCommand(
            0,
            iextdef,
            iextdef,
            iundef - iextdef,
            iundef,
            len(nlists) - iundef,
        )
        return nlists, sym_index, dysym, bytes(strtab)

    def _build_relocations(
            self,
            module: Module,
            module_sections: ta.Mapping[SectionKind, ta.Any],
            secs: ta.Sequence[_Sec],
            sym_index: ta.Mapping[str, int],
    ) -> dict[SectionKind, bytes]:
        section_addr = {s.kind: s.addr for s in secs}
        section_index = {s.kind: s.index for s in secs}
        # L-prefixed local symbols are atom-internal: ld64 references them section-relative with the displacement
        # baked into the instruction, rather than as external symbols. Resolve those targets to (kind, offset).
        local_atoms = self._local_atom_targets(module)

        patched: dict[SectionKind, bytes] = {}
        for sec in secs:
            if sec.kind.is_zerofill:
                continue
            data = bytearray(module_sections[sec.kind].data)
            relocs: list[RelocationInfo] = []
            # descending address order matches ld64's convention; within an address the ADDEND precedes its companion
            for r in sorted(module_sections[sec.kind].relocations, key=lambda r: r.offset, reverse=True):
                name = check.isinstance(r.target, str)
                spec = self._target.relocs.get(r.kind)
                if spec is None:
                    raise ValueError(f'no Mach-O relocation for {r.kind} on {self._arch}')
                if r.offset < 0 or r.offset + (1 << spec.length) > len(data):
                    raise RelocationError(f'{r.kind} field at {r.offset} outside {sec.kind}')

                atom = local_atoms.get(name)
                if atom is not None and self._target.addend_in_place and spec.pcrel:
                    target_kind, target_off = atom
                    target_addr = section_addr[target_kind] + target_off
                    field_addr = section_addr[sec.kind] + r.offset
                    in_place = target_addr - field_addr + r.addend
                    data[r.offset:r.offset + 4] = (in_place & 0xffffffff).to_bytes(4, 'little')
                    relocs.append(RelocationInfo(
                        r.offset,
                        section_index[target_kind],
                        spec.pcrel,
                        spec.length,
                        0,
                        spec.macho_type,
                    ))
                    continue

                if self._target.addend_in_place or spec.macho_type == consts.ARM64_RELOC_UNSIGNED:
                    self._patch_inplace(data, r.offset, r.addend, spec)
                elif r.addend != 0:
                    if not fits_sint(r.addend, 24):
                        raise RelocationError(f'arm64 Mach-O addend out of range: {r.addend}')
                    relocs.append(RelocationInfo(
                        r.offset,
                        r.addend & 0xffffff,
                        0,
                        spec.length,
                        0, consts.ARM64_RELOC_ADDEND,
                    ))
                relocs.append(RelocationInfo(
                    r.offset,
                    sym_index[name],
                    spec.pcrel,
                    spec.length,
                    1,
                    spec.macho_type,
                ))
            sec.relocs = relocs
            patched[sec.kind] = bytes(data)
        return patched

    def _local_atom_targets(self, module: Module) -> dict[str, tuple[SectionKind, int]]:
        out: dict[str, tuple[SectionKind, int]] = {}
        for name, sym in module.symbols.items():
            if (
                    name.startswith('L') and
                    sym.binding is SymbolBinding.LOCAL and
                    isinstance(sym.defn, SectionSymbolDef)
            ):
                out[name] = (sym.defn.section.kind, sym.defn.offset)
        return out

    def _patch_inplace(self, data: bytearray, offset: int, addend: int, spec: MachoReloc) -> None:
        # x86_64: store the user addend in the field. our pc-relative relocations carry the ELF-native
        # (addend - 4) form, so recover the user addend by adding 4 (the supported cases have no trailing immediate).
        if spec.pcrel:
            value = addend + 4
            data[offset:offset + 4] = (value & 0xffffffff).to_bytes(4, 'little')
        else:
            size = 1 << spec.length
            data[offset:offset + size] = (addend & ((1 << (size * 8)) - 1)).to_bytes(size, 'little')

    def _assemble(
            self,
            secs: ta.Sequence[_Sec],
            vmsize: int,
            filesize: int,
            patched_data: ta.Mapping[SectionKind, bytes],
            nlists: ta.Sequence[Nlist64],
            dysym: DysymtabCommand,
            strtab: bytes,
    ) -> bytes:
        nsects = len(secs)
        sizeofcmds = (SEGMENT_SIZE + nsects * SECTION_SIZE) + 24 + 24 + 80  # seg + build_version + symtab + dysymtab
        max_align = max((1 << s.align_log2 for s in secs), default=1)
        data_start = align_up(HEADER_SIZE + sizeofcmds, max_align)

        # section file offsets
        for s in secs:
            s.reloff = 0
        reloc_off = align_up(data_start + filesize, 4)
        total_relocs = sum(len(s.relocs) for s in secs)
        ro = reloc_off
        for s in secs:
            if s.relocs:
                s.reloff = ro
                ro += len(s.relocs) * RELOC_SIZE

        sym_off = align_up(reloc_off + total_relocs * RELOC_SIZE, 8)
        str_off = sym_off + len(nlists) * NLIST_SIZE

        # load commands
        seg = SegmentCommand64(
            nsects=nsects,
            vmaddr=0,
            vmsize=vmsize,
            fileoff=data_start,
            filesize=filesize,
        )
        section_cmds = [
            Section64(
                *_SECT_SEG_NAMES[s.kind],
                s.addr,
                s.size,
                0 if s.kind.is_zerofill else data_start + s.addr,
                s.align_log2,
                s.reloff,
                len(s.relocs),
                _section_flags(s.kind),
            )
            for s in secs
        ]
        build = BuildVersionCommand(consts.PLATFORM_MACOS, self._minos)
        symtab = SymtabCommand(sym_off, len(nlists), str_off, len(strtab))

        header = MachHeader(
            self._target.cputype,
            self._target.cpusubtype,
            consts.MH_OBJECT,
            4,
            sizeofcmds,
            0,
        )

        out = bytearray()
        out += header.pack()
        out += seg.pack()
        for sc in section_cmds:
            out += sc.pack()
        out += build.pack()
        out += symtab.pack()
        out += dysym.pack()

        check.state(len(out) <= data_start)
        out += bytes(data_start - len(out))
        for s in secs:
            if not s.kind.is_zerofill:
                # pad to the section's aligned address within the segment
                out += bytes((data_start + s.addr) - len(out))
                out += patched_data[s.kind]

        out += bytes(reloc_off - len(out))
        for s in secs:
            for r in s.relocs:
                out += r.pack()

        out += bytes(sym_off - len(out))
        for nl in nlists:
            out += nl.pack()
        out += strtab

        return bytes(out)
