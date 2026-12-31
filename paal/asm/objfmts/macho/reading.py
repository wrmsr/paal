"""
The Mach-O reader - parses the subset the writer emits (plus what llvm-mc produces for equivalent input), for the
structural differential tests and the disassembly tooling. Unknown cpu types or load commands outside the expected set
are tolerated only insofar as they are skipped by size; unsupported essentials raise.
"""
import typing as ta

from ....utils import dataclasses as dc
from ...arches import Arch
from ...errors import ObjectFormatError
from ...symbols import SymbolBinding
from ...symbols import SymbolKind
from . import consts
from .structs import HEADER_SIZE
from .structs import NLIST_SIZE
from .structs import RELOC_SIZE
from .structs import SECTION_SIZE
from .structs import SEGMENT_SIZE
from .structs import MachHeader
from .structs import Nlist64
from .structs import RelocationInfo
from .structs import Section64


##


_ARCH: ta.Mapping[int, Arch] = frozendict({
    consts.CPU_TYPE_X86_64: Arch.AMD64,
    consts.CPU_TYPE_ARM64: Arch.ARM64,
})


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ReadMachoSymbol:
    name: str
    binding: SymbolBinding
    kind: SymbolKind
    section_index: int  # 1-based, 0 if undefined
    value: int
    defined: bool
    common_align: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ReadMachoRelocation:
    address: int
    symbol: str | None
    macho_type: int
    pcrel: int
    length: int
    extern: int
    value: int  # r_symbolnum verbatim (a symbol index when extern, or a scattered/addend value)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ReadMachoSection:
    sectname: str
    segname: str
    addr: int
    size: int
    flags: int
    data: bytes = dc.field() | dc.field_options(repr_fn='short')
    align: int = 0


class MachoObject:
    def __init__(
            self,
            arch: Arch,
            sections: ta.Sequence[ReadMachoSection],
            symbols: ta.Sequence[ReadMachoSymbol],
            relocations: ta.Mapping[str, ta.Sequence[ReadMachoRelocation]],
            *,
            filetype: int = consts.MH_OBJECT,
            flags: int = 0,
            load_commands: ta.Sequence[int] = (),
    ) -> None:
        super().__init__()

        self._arch = arch
        self._sections = tuple(sections)
        self._symbols = tuple(symbols)
        self._relocations = {k: tuple(v) for k, v in relocations.items()}
        self._filetype = filetype
        self._flags = flags
        self._load_commands = tuple(load_commands)

    @property
    def machine_arch(self) -> Arch:
        return self._arch

    @property
    def filetype(self) -> int:
        return self._filetype

    @property
    def flags(self) -> int:
        return self._flags

    @property
    def load_commands(self) -> tuple[int, ...]:
        return self._load_commands

    @property
    def sections(self) -> ta.Sequence[ReadMachoSection]:
        return self._sections

    @property
    def symbols(self) -> ta.Sequence[ReadMachoSymbol]:
        return self._symbols

    def section_bytes(self, sectname: str) -> bytes:
        for s in self._sections:
            if s.sectname == sectname:
                return s.data
        raise ObjectFormatError(f'no such section: {sectname!r}')

    def relocations(self, sectname: str) -> ta.Sequence[ReadMachoRelocation]:
        return self._relocations.get(sectname, ())


class MachoReader:
    def read(self, data: bytes) -> MachoObject:
        header = MachHeader.unpack(data)
        if header.filetype not in (consts.MH_OBJECT, consts.MH_EXECUTE, consts.MH_DYLIB):
            raise ObjectFormatError(f'unsupported Mach-O filetype: {header.filetype}')
        arch = _ARCH.get(header.cputype)
        if arch is None:
            raise ObjectFormatError(f'unsupported Mach-O cpu type: {header.cputype:#x}')

        sections: list[Section64] = []
        symbols: list[ReadMachoSymbol] = []
        sym_names: list[str] = []
        load_cmds: list[int] = []

        off = HEADER_SIZE
        for _ in range(header.ncmds):
            cmd, cmdsize = int.from_bytes(data[off:off + 4], 'little'), int.from_bytes(data[off + 4:off + 8], 'little')
            load_cmds.append(cmd)
            if cmd == consts.LC_SEGMENT_64:
                nsects = int.from_bytes(data[off + 64:off + 68], 'little')
                for i in range(nsects):
                    sections.append(Section64.unpack_from(data, off + SEGMENT_SIZE + i * SECTION_SIZE))
            elif cmd == consts.LC_SYMTAB:
                symbols, sym_names = self._read_symbols(data, off)
            off += cmdsize

        read_sections = [
            ReadMachoSection(
                s.sectname,
                s.segname,
                s.addr,
                s.size,
                s.flags,
                b'' if (s.flags & 0xff) in (consts.S_ZEROFILL, consts.S_THREAD_LOCAL_ZEROFILL)
                else data[s.offset:s.offset + s.size],
                s.align,
            )
            for s in sections
        ]
        relocations = self._read_relocations(data, sections, sym_names)
        return MachoObject(
            arch,
            read_sections,
            symbols,
            relocations,
            filetype=header.filetype,
            flags=header.flags,
            load_commands=load_cmds,
        )

    def _read_symbols(self, data: bytes, off: int) -> tuple[list[ReadMachoSymbol], list[str]]:
        symoff = int.from_bytes(data[off + 8:off + 12], 'little')
        nsyms = int.from_bytes(data[off + 12:off + 16], 'little')
        stroff = int.from_bytes(data[off + 16:off + 20], 'little')
        strsize = int.from_bytes(data[off + 20:off + 24], 'little')
        strtab = data[stroff:stroff + strsize]

        out: list[ReadMachoSymbol] = []
        names: list[str] = []
        for i in range(nsyms):
            nl = Nlist64.unpack_from(data, symoff + i * NLIST_SIZE)
            name = _cstr(strtab, nl.n_strx)
            names.append(name)
            n_type_kind = nl.n_type & consts.N_TYPE
            defined = n_type_kind == consts.N_SECT
            is_ext = bool(nl.n_type & consts.N_EXT)
            if is_ext:
                binding = SymbolBinding.WEAK if (nl.n_desc & consts.N_WEAK_DEF) else SymbolBinding.GLOBAL
            else:
                binding = SymbolBinding.LOCAL

            common_align = 0
            if n_type_kind == consts.N_UNDF and is_ext and nl.n_value > 0:
                align_log2 = (nl.n_desc & consts.COMM_ALIGN_MASK) >> consts.COMM_ALIGN_SHIFT
                common_align = 1 << align_log2

            out.append(ReadMachoSymbol(
                name=name,
                binding=binding,
                kind=SymbolKind.NONE,
                section_index=nl.n_sect,
                value=nl.n_value,
                defined=defined,
                common_align=common_align,
            ))
        return out, names

    def _read_relocations(
            self,
            data: bytes,
            sections: ta.Sequence[Section64],
            sym_names: ta.Sequence[str],
    ) -> dict[str, list[ReadMachoRelocation]]:
        out: dict[str, list[ReadMachoRelocation]] = {}
        for s in sections:
            if s.nreloc == 0:
                continue
            relocs: list[ReadMachoRelocation] = []
            for i in range(s.nreloc):
                ri = RelocationInfo.unpack_from(data, s.reloff + i * RELOC_SIZE)
                symbol = sym_names[ri.r_symbolnum] if ri.r_extern else None
                relocs.append(ReadMachoRelocation(
                    address=ri.r_address,
                    symbol=symbol,
                    macho_type=ri.r_type,
                    pcrel=ri.r_pcrel,
                    length=ri.r_length,
                    extern=ri.r_extern,
                    value=ri.r_symbolnum,
                ))
            out[s.sectname] = relocs
        return out


def _cstr(strtab: bytes, off: int) -> str:
    if off == 0 or off >= len(strtab):
        return ''
    end = strtab.index(b'\x00', off)
    return strtab[off:end].decode('utf-8')
