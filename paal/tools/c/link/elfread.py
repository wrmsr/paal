"""
ELF64 and archive readers for pure-Python linking, built directly on `paal.asm.objfmts.elf` and `paal.asm.objfmts.ar`:
- Relocatable object (`ET_REL`) loader preserving local/global/weak/common/TLS symbols, init/fini arrays, and relocs
- Shared library (`ET_DYN`) dynamic symbol & `DT_SONAME` reader
- GNU ld linker script `GROUP(...)` / `INPUT(...)` parser (e.g. `/usr/lib/x86_64-linux-gnu/libc.so`)
"""
import re
import struct
import typing as ta

from ....asm.arch.amd64.relocationkinds import Amd64RelocationKind
from ....asm.arch.arm64.lite.fields import Arm64RelocationKind
from ....asm.arches import Arch
from ....asm.lite.relocations import RelocationKind
from ....asm.modules import Module
from ....asm.objfmts.elf import consts as ec
from ....asm.objfmts.elf.structs import DYN_SIZE
from ....asm.objfmts.elf.structs import RELA_SIZE
from ....asm.objfmts.elf.structs import SHDR_SIZE
from ....asm.objfmts.elf.structs import SYM_SIZE
from ....asm.objfmts.elf.structs import Elf64Dyn
from ....asm.objfmts.elf.structs import Elf64Header
from ....asm.objfmts.elf.structs import Elf64Rela
from ....asm.objfmts.elf.structs import Elf64SectionHeader
from ....asm.objfmts.elf.structs import Elf64Symbol
from ....asm.objfmts.elf.structs import read_string
from ....asm.sections import SectionKind
from ....asm.symbols import CommonSymbolDef
from ....asm.symbols import SectionSymbolDef
from ....asm.symbols import SymbolBinding
from ....asm.symbols import SymbolKind
from ....asm.symbols import SymbolVisibility
from ....asm.symbols import UndefinedSymbolDef
from ....utils import dataclasses as dc
from ..errors import LinkError


##
# Linker-internal unified object representation.


@dc.dataclass(frozen=True, slots=True)
class LinkReloc:
    offset: int
    kind: RelocationKind
    symbol: str
    addend: int
    is_local_symbol: bool = False


@dc.dataclass(frozen=True, slots=True)
class LinkSection:
    kind: SectionKind
    data: bytes
    size: int
    alignment: int
    relocs: tuple[LinkReloc, ...] = ()
    entry_priorities: ta.Mapping[int, int] = dc.field(default_factory=dict)


@dc.dataclass(frozen=True, slots=True)
class LinkSymbol:
    name: str
    section: SectionKind | None  # None for COMMON
    offset: int
    size: int
    alignment: int
    is_global: bool
    is_weak: bool = False
    is_common: bool = False
    is_func: bool = False
    is_tls: bool = False
    is_hidden: bool = False


@dc.dataclass(frozen=True, slots=True)
class LinkObject:
    name: str
    arch: Arch
    sections: ta.Mapping[SectionKind, LinkSection]
    symbols: tuple[LinkSymbol, ...]
    weak_undef_symbols: frozenset[str] = frozenset()


@dc.dataclass(frozen=True, slots=True)
class SharedLibraryInfo:
    path: str
    soname: str
    exported_symbols: frozenset[str]
    exported_symbol_versions: ta.Mapping[str, str] = dc.field(default_factory=dict)


##


_ELF_AMD64_RELOC_MAP: ta.Mapping[int, RelocationKind] = frozendict({
    ec.R_X86_64_64: Amd64RelocationKind.ABS64,
    ec.R_X86_64_PC32: Amd64RelocationKind.PC32,
    ec.R_X86_64_PLT32: Amd64RelocationKind.PLT32,
    ec.R_X86_64_GOTPCREL: Amd64RelocationKind.GOTPCREL,
    ec.R_X86_64_GOTPCRELX: Amd64RelocationKind.GOTPCREL,
    ec.R_X86_64_REX_GOTPCRELX: Amd64RelocationKind.GOTPCREL,
    ec.R_X86_64_32: Amd64RelocationKind.ABS32,
    ec.R_X86_64_32S: Amd64RelocationKind.ABS32S,
    ec.R_X86_64_TPOFF32: Amd64RelocationKind.TPOFF32,
    ec.R_X86_64_GOTTPOFF: Amd64RelocationKind.GOTTPOFF,
    ec.R_X86_64_TLSGD: Amd64RelocationKind.TLSGD,
    ec.R_X86_64_TLSLD: Amd64RelocationKind.TLSLD,
    ec.R_X86_64_DTPOFF32: Amd64RelocationKind.DTPOFF32,
    ec.R_X86_64_DTPOFF64: Amd64RelocationKind.DTPOFF64,
})

_ELF_ARM64_RELOC_MAP: ta.Mapping[int, RelocationKind] = frozendict({
    ec.R_AARCH64_ABS64: Arm64RelocationKind.ABS64,
    ec.R_AARCH64_ABS32: Arm64RelocationKind.ABS32,
    ec.R_AARCH64_PREL32: Arm64RelocationKind.PREL32,
    ec.R_AARCH64_CALL26: Arm64RelocationKind.CALL26,
    ec.R_AARCH64_JUMP26: Arm64RelocationKind.JUMP26,
    ec.R_AARCH64_CONDBR19: Arm64RelocationKind.CONDBR19,
    ec.R_AARCH64_ADR_PREL_PG_HI21: Arm64RelocationKind.ADR_PAGE21,
    ec.R_AARCH64_ADD_ABS_LO12_NC: Arm64RelocationKind.ADD_LO12,
    ec.R_AARCH64_LDST8_ABS_LO12_NC: Arm64RelocationKind.LDST8_LO12,
    ec.R_AARCH64_LDST16_ABS_LO12_NC: Arm64RelocationKind.LDST16_LO12,
    ec.R_AARCH64_LDST32_ABS_LO12_NC: Arm64RelocationKind.LDST32_LO12,
    ec.R_AARCH64_LDST64_ABS_LO12_NC: Arm64RelocationKind.LDST64_LO12,
    ec.R_AARCH64_LDST128_ABS_LO12_NC: Arm64RelocationKind.LDST128_LO12,
    ec.R_AARCH64_ADR_GOT_PAGE: Arm64RelocationKind.GOT_PAGE21,
    ec.R_AARCH64_LD64_GOT_LO12_NC: Arm64RelocationKind.GOT_LO12,
    ec.R_AARCH64_TLSLE_ADD_TPREL_HI12: Arm64RelocationKind.TLSLE_ADD_TPREL_HI12,
    ec.R_AARCH64_TLSLE_ADD_TPREL_LO12_NC: Arm64RelocationKind.TLSLE_ADD_TPREL_LO12_NC,
    ec.R_AARCH64_TLSIE_ADR_GOTTPREL_PAGE21: Arm64RelocationKind.TLSIE_ADR_GOTTPREL_PAGE21,
    ec.R_AARCH64_TLSIE_LD64_GOTTPREL_LO12_NC: Arm64RelocationKind.TLSIE_LD64_GOTTPREL_LO12_NC,
})


def link_object_from_module(name: str, arch: Arch, mod: Module) -> LinkObject:
    """Convert an in-memory `paal.asm.modules.Module` into a `LinkObject`."""

    local_names = {
        s.name for s in mod.symbols.values()
        if s.binding is SymbolBinding.LOCAL and isinstance(s.defn, SectionSymbolDef)
    } | {f'$section${sec.kind.name}' for sec in mod.sections}

    sections: dict[SectionKind, LinkSection] = {}
    for sec in mod.sections:
        relocs = tuple(
            LinkReloc(
                offset=r.offset,
                kind=r.kind,
                symbol=str(r.target),
                addend=r.addend,
                is_local_symbol=str(r.target) in local_names,
            )
            for r in sec.relocations
        )
        sections[sec.kind] = LinkSection(
            kind=sec.kind,
            data=b'' if sec.kind.is_zerofill else sec.data,
            size=sec.size,
            alignment=max(1, sec.alignment),
            relocs=relocs,
            entry_priorities=dict(sec.entry_priorities),
        )

    syms: list[LinkSymbol] = [
        LinkSymbol(
            name=f'$section${sec.kind.name}',
            section=sec.kind,
            offset=0,
            size=0,
            alignment=1,
            is_global=False,
            is_weak=False,
            is_func=False,
            is_tls=sec.kind in (SectionKind.TDATA, SectionKind.TBSS),
            is_hidden=True,
        )
        for sec in mod.sections
    ]
    for sym in mod.symbols.values():
        if isinstance(sym.defn, SectionSymbolDef):
            sk = sym.defn.section.kind
            syms.append(LinkSymbol(
                name=sym.name,
                section=sk,
                offset=sym.defn.offset,
                size=sym.size,
                alignment=1,
                is_global=sym.binding in (SymbolBinding.GLOBAL, SymbolBinding.WEAK),
                is_weak=sym.binding is SymbolBinding.WEAK,
                is_func=sym.kind is SymbolKind.FUNCTION,
                is_tls=sk in (SectionKind.TDATA, SectionKind.TBSS),
                is_hidden=sym.visibility is SymbolVisibility.HIDDEN,
            ))
        elif isinstance(sym.defn, CommonSymbolDef):
            syms.append(LinkSymbol(
                name=sym.name,
                section=None,
                offset=0,
                size=sym.defn.size,
                alignment=sym.defn.alignment,
                is_global=True,
                is_common=True,
                is_hidden=sym.visibility is SymbolVisibility.HIDDEN,
            ))

    weak_undefs = frozenset(
        s.name for s in mod.symbols.values()
        if s.binding is SymbolBinding.WEAK and isinstance(s.defn, UndefinedSymbolDef)
    )
    return LinkObject(name=name, arch=arch, sections=sections, symbols=tuple(syms), weak_undef_symbols=weak_undefs)


def _elf_section_kind(name: str, flags: int, sh_type: int) -> SectionKind | None:
    if name == '.debug_line':
        return SectionKind.DEBUG_LINE
    if name == '.debug_abbrev':
        return SectionKind.DEBUG_ABBREV
    if name == '.debug_info':
        return SectionKind.DEBUG_INFO
    if name == '.eh_frame':
        return SectionKind.EH_FRAME
    if not (flags & ec.SHF_ALLOC):
        return None
    if name.startswith('.note.'):
        return None
    if flags & ec.SHF_TLS:
        return SectionKind.TBSS if sh_type == ec.SHT_NOBITS else SectionKind.TDATA
    if sh_type == ec.SHT_INIT_ARRAY or name.startswith('.init_array'):
        return SectionKind.INIT_ARRAY
    if sh_type == ec.SHT_FINI_ARRAY or name.startswith('.fini_array'):
        return SectionKind.FINI_ARRAY
    if sh_type == ec.SHT_NOBITS or name.startswith('.bss'):
        return SectionKind.BSS
    if flags & ec.SHF_EXECINSTR:
        return SectionKind.TEXT
    if flags & ec.SHF_WRITE:
        return SectionKind.DATA
    return SectionKind.RODATA


def _elf_array_priority(name: str, sk: SectionKind) -> int | None:
    if sk is SectionKind.INIT_ARRAY and name.startswith('.init_array.'):
        tail = name[len('.init_array.'):]
        if tail.isdigit():
            return int(tail)
    if sk is SectionKind.FINI_ARRAY and name.startswith('.fini_array.'):
        tail = name[len('.fini_array.'):]
        if tail.isdigit():
            return int(tail)
    return None


def merge_priority_array_section(
        objects: ta.Sequence[LinkObject],
        sk: SectionKind,
) -> tuple[bytearray, int, dict[tuple[int, int], int]]:
    """
    Merge 8-byte pointer entries in `SectionKind.INIT_ARRAY` or `SectionKind.FINI_ARRAY` across `objects`,
    sorted in ascending priority order (`0..65535` first, unprioritized last, stable within equal priority).
    Returns `(merged_bytes, alignment, slot_remap)` where `slot_remap[(obj_idx, old_off)] = new_off`.
    """

    entries: list[tuple[tuple[bool, int], int, int, bytes]] = []
    max_align = 8
    for oi, obj in enumerate(objects):
        sec = obj.sections.get(sk)
        if sec is None or not sec.data:
            continue
        max_align = max(max_align, sec.alignment)
        for off in range(0, len(sec.data), 8):
            prio = sec.entry_priorities.get(off)
            entries.append(((prio is None, prio or 0), oi, off, sec.data[off:off + 8]))

    entries.sort(key=lambda e: e[0])
    out = bytearray()
    slot_remap: dict[tuple[int, int], int] = {}
    for _key, oi, old_off, chunk in entries:
        slot_remap[(oi, old_off)] = len(out)
        out.extend(chunk)
    return out, max_align, slot_remap


def _safe_elf_string(buf: bytes, off: int, name: str) -> str:
    try:
        return read_string(buf, off)
    except (ValueError, UnicodeDecodeError) as exc:
        raise LinkError(f'{name}: invalid ELF string table entry at offset {off}') from exc


def _unpack_elf_header_and_shdrs(
        name: str,
        data: bytes,
) -> tuple[Elf64Header, list[Elf64SectionHeader]]:
    n = len(data)
    try:
        hdr = Elf64Header.unpack(data)
    except Exception as exc:
        raise LinkError(f'{name}: invalid ELF64 header: {exc}') from exc
    if hdr.e_shoff + hdr.e_shnum * SHDR_SIZE > n:
        raise LinkError(f'{name}: ELF section header table out of bounds')
    shdrs = [Elf64SectionHeader.unpack_from(data, hdr.e_shoff + i * SHDR_SIZE) for i in range(hdr.e_shnum)]
    return hdr, shdrs


def read_elf_relocatable(name: str, data: bytes) -> LinkObject:
    """Parse an ELF64 `ET_REL` `.o` object into a `LinkObject`."""

    n = len(data)
    hdr, shdrs = _unpack_elf_header_and_shdrs(name, data)
    if hdr.e_type != ec.ET_REL:
        raise LinkError(f'{name}: expected ET_REL object, got e_type={hdr.e_type}')
    if hdr.e_machine == ec.EM_X86_64:
        arch = Arch.AMD64
        rmap = _ELF_AMD64_RELOC_MAP
    elif hdr.e_machine == ec.EM_AARCH64:
        arch = Arch.ARM64
        rmap = _ELF_ARM64_RELOC_MAP
    else:
        raise LinkError(f'{name}: unsupported ELF e_machine={hdr.e_machine}')

    if not (0 <= hdr.e_shstrndx < len(shdrs)):
        raise LinkError(f'{name}: ELF e_shstrndx out of range: {hdr.e_shstrndx}')
    shstr_sh = shdrs[hdr.e_shstrndx]
    if shstr_sh.sh_offset + shstr_sh.sh_size > n:
        raise LinkError(f'{name}: ELF section string table out of bounds')
    shstr = data[shstr_sh.sh_offset:shstr_sh.sh_offset + shstr_sh.sh_size]
    sh_names = [_safe_elf_string(shstr, sh.sh_name, name) for sh in shdrs]

    kind_bufs: dict[SectionKind, bytearray] = {}
    kind_sizes: dict[SectionKind, int] = {}
    kind_aligns: dict[SectionKind, int] = {}
    kind_relocs: dict[SectionKind, list[LinkReloc]] = {}
    kind_prios: dict[SectionKind, dict[int, int]] = {}
    shndx_placement: dict[int, tuple[SectionKind, int]] = {}

    for idx, sh in enumerate(shdrs):
        if idx == 0:
            continue
        sk = _elf_section_kind(sh_names[idx], sh.sh_flags, sh.sh_type)
        if sk is None:
            continue
        al = max(1, sh.sh_addralign)
        if al > (1 << 24):
            raise LinkError(f'{name}: section {sh_names[idx]!r} alignment too large: {al}')
        cur_sz = kind_sizes.get(sk, 0)
        pad = (-cur_sz) % al if al > 1 else 0
        off = cur_sz + pad
        shndx_placement[idx] = (sk, off)
        kind_aligns[sk] = max(kind_aligns.get(sk, 1), al)
        if sk.is_zerofill:
            kind_sizes[sk] = off + sh.sh_size
        else:
            if sh.sh_offset + sh.sh_size > n:
                raise LinkError(f'{name}: section {sh_names[idx]!r} data out of bounds')
            buf = kind_bufs.setdefault(sk, bytearray())
            buf.extend(bytes(pad))
            buf.extend(data[sh.sh_offset:sh.sh_offset + sh.sh_size])
            kind_sizes[sk] = len(buf)
            prio = _elf_array_priority(sh_names[idx], sk)
            if prio is not None:
                pmap = kind_prios.setdefault(sk, {})
                for slot in range(0, sh.sh_size, 8):
                    pmap[off + slot] = prio

    symtab_idx = next((i for i, sh in enumerate(shdrs) if sh.sh_type == ec.SHT_SYMTAB), None)
    raw_syms: list[tuple[str, Elf64Symbol]] = []
    out_syms: list[LinkSymbol] = []
    weak_undefs: set[str] = set()
    if symtab_idx is not None:
        symtab = shdrs[symtab_idx]
        if symtab.sh_offset + symtab.sh_size > n:
            raise LinkError(f'{name}: ELF symbol table out of bounds')
        if not (0 <= symtab.sh_link < len(shdrs)):
            raise LinkError(f'{name}: ELF symtab sh_link out of range: {symtab.sh_link}')
        strtab = shdrs[symtab.sh_link]
        if strtab.sh_offset + strtab.sh_size > n:
            raise LinkError(f'{name}: ELF string table out of bounds')
        strdata = data[strtab.sh_offset:strtab.sh_offset + strtab.sh_size]
        count = symtab.sh_size // SYM_SIZE
        for i in range(count):
            es = Elf64Symbol.unpack_from(data, symtab.sh_offset + i * SYM_SIZE)
            stype = ec.st_type(es.st_info)
            binding = ec.st_binding(es.st_info)
            sname = _safe_elf_string(strdata, es.st_name, name) if es.st_name else ''
            if stype == ec.STT_SECTION and es.st_shndx < len(sh_names):
                sname = f'__sec_{es.st_shndx}_{sh_names[es.st_shndx]}'
            raw_syms.append((sname, es))
            if i == 0:
                continue
            if es.st_shndx == ec.SHN_UNDEF:
                if binding == ec.STB_WEAK and sname:
                    weak_undefs.add(sname)
                continue
            if es.st_shndx == ec.SHN_COMMON:
                out_syms.append(LinkSymbol(
                    name=sname,
                    section=None,
                    offset=0,
                    size=es.st_size,
                    alignment=max(1, es.st_value),
                    is_global=True,
                    is_common=True,
                    is_hidden=ec.st_visibility(es.st_other) in (ec.STV_HIDDEN, ec.STV_INTERNAL),
                ))
            elif es.st_shndx in shndx_placement:
                sk, base_off = shndx_placement[es.st_shndx]
                out_syms.append(LinkSymbol(
                    name=sname,
                    section=sk,
                    offset=base_off + es.st_value,
                    size=es.st_size,
                    alignment=1,
                    is_global=binding in (ec.STB_GLOBAL, ec.STB_WEAK),
                    is_weak=binding == ec.STB_WEAK,
                    is_func=stype == ec.STT_FUNC,
                    is_tls=(stype == ec.STT_TLS or sk in (SectionKind.TDATA, SectionKind.TBSS)),
                    is_hidden=ec.st_visibility(es.st_other) in (ec.STV_HIDDEN, ec.STV_INTERNAL),
                ))

    for sh in shdrs:
        if sh.sh_type != ec.SHT_RELA:
            continue
        placed = shndx_placement.get(sh.sh_info)
        if placed is None:
            continue
        if sh.sh_offset + sh.sh_size > n:
            raise LinkError(f'{name}: ELF relocation section out of bounds')
        sk, base_off = placed
        rlist = kind_relocs.setdefault(sk, [])
        skip_eh_section = False
        for i in range(sh.sh_size // RELA_SIZE):
            rela = Elf64Rela.unpack_from(data, sh.sh_offset + i * RELA_SIZE)
            rtype = ec.r_type(rela.r_info)
            sym_i = ec.r_sym(rela.r_info)
            rkind = rmap.get(rtype)
            if rkind is None:
                if sk in (SectionKind.EH_FRAME, SectionKind.DEBUG_LINE, SectionKind.DEBUG_ABBREV, SectionKind.DEBUG_INFO):  # noqa: E501
                    skip_eh_section = True
                    break
                raise LinkError(f'{name}: unsupported ELF relocation type {rtype}')
            if sym_i >= len(raw_syms):
                raise LinkError(f'{name}: ELF relocation symbol index out of range: {sym_i}')
            sname, es = raw_syms[sym_i]
            is_loc = ec.st_binding(es.st_info) == ec.STB_LOCAL
            rlist.append(LinkReloc(
                offset=base_off + rela.r_offset,
                kind=rkind,
                symbol=sname,
                addend=rela.r_addend,
                is_local_symbol=is_loc,
            ))
        if skip_eh_section:
            kind_sizes.pop(sk, None)
            kind_bufs.pop(sk, None)
            kind_relocs.pop(sk, None)

    sections = {
        sk: LinkSection(
            kind=sk,
            data=b'' if sk.is_zerofill else bytes(kind_bufs.get(sk, b'')),
            size=kind_sizes[sk],
            alignment=kind_aligns.get(sk, 1),
            relocs=tuple(kind_relocs.get(sk, ())),
            entry_priorities=kind_prios.get(sk, {}),
        )
        for sk in kind_sizes
    }
    return LinkObject(
        name=name,
        arch=arch,
        sections=sections,
        symbols=tuple(out_syms),
        weak_undef_symbols=frozenset(weak_undefs),
    )


def read_elf_shared_library(path: str, data: bytes) -> SharedLibraryInfo:
    """Read `DT_SONAME` and exported dynamic symbols from an ELF64 `ET_DYN` `.so` file."""

    n = len(data)
    hdr, shdrs = _unpack_elf_header_and_shdrs(path, data)
    if hdr.e_type != ec.ET_DYN:
        raise LinkError(f'{path}: expected ET_DYN shared library, got e_type={hdr.e_type}')

    dynsym_sh = next((sh for sh in shdrs if sh.sh_type == ec.SHT_DYNSYM), None)
    if dynsym_sh is None:
        return SharedLibraryInfo(path=path, soname=path.rsplit('/', 1)[-1], exported_symbols=frozenset())

    if dynsym_sh.sh_offset + dynsym_sh.sh_size > n:
        raise LinkError(f'{path}: ELF dynsym section out of bounds')
    if not (0 <= dynsym_sh.sh_link < len(shdrs)):
        raise LinkError(f'{path}: ELF dynsym sh_link out of range: {dynsym_sh.sh_link}')
    dynstr_sh = shdrs[dynsym_sh.sh_link]
    if dynstr_sh.sh_offset + dynstr_sh.sh_size > n:
        raise LinkError(f'{path}: ELF dynstr section out of bounds')
    dynstr = data[dynstr_sh.sh_offset:dynstr_sh.sh_offset + dynstr_sh.sh_size]

    soname = path.rsplit('/', 1)[-1]
    dyn_sh = next((sh for sh in shdrs if sh.sh_type == ec.SHT_DYNAMIC), None)
    if dyn_sh is not None:
        if dyn_sh.sh_offset + dyn_sh.sh_size > n:
            raise LinkError(f'{path}: ELF dynamic section out of bounds')
        off = dyn_sh.sh_offset
        end = off + dyn_sh.sh_size
        while off + DYN_SIZE <= end:
            dyn = Elf64Dyn.unpack_from(data, off)
            off += DYN_SIZE
            if dyn.d_tag == ec.DT_NULL:
                break
            if dyn.d_tag == ec.DT_SONAME:
                soname = _safe_elf_string(dynstr, dyn.d_val, path)
                break

    # Parse GNU symbol version definitions (SHT_GNU_VERDEF + SHT_GNU_VERSYM) so we bind to default `@@` versions.
    verdef_names: dict[int, str] = {}
    verdef_sh = next((sh for sh in shdrs if sh.sh_type == ec.SHT_GNU_VERDEF), None)
    if verdef_sh is not None and verdef_sh.sh_size > 0:
        if verdef_sh.sh_offset + verdef_sh.sh_size > n:
            raise LinkError(f'{path}: ELF verdef section out of bounds')
        if not (0 <= verdef_sh.sh_link < len(shdrs)):
            raise LinkError(f'{path}: ELF verdef sh_link out of range: {verdef_sh.sh_link}')
        vd_str_sh = shdrs[verdef_sh.sh_link]
        if vd_str_sh.sh_offset + vd_str_sh.sh_size > n:
            raise LinkError(f'{path}: ELF verdef string table out of bounds')
        vd_str = data[vd_str_sh.sh_offset:vd_str_sh.sh_offset + vd_str_sh.sh_size]
        vd_off = verdef_sh.sh_offset
        vd_end = vd_off + verdef_sh.sh_size
        while vd_off + 20 <= vd_end:
            _vd_ver, _vd_flags, vd_ndx, vd_cnt, _vd_hash, vd_aux, vd_next = struct.unpack_from('<HHHHIII', data, vd_off)
            if vd_cnt > 0 and vd_off + vd_aux + 8 <= vd_end:
                vda_name, _vda_next = struct.unpack_from('<II', data, vd_off + vd_aux)
                verdef_names[vd_ndx] = _safe_elf_string(vd_str, vda_name, path)
            if vd_next < 20:
                break
            vd_off += vd_next

    versym_sh = next((sh for sh in shdrs if sh.sh_type == ec.SHT_GNU_VERSYM), None)
    versym_ok = (
        versym_sh is not None and
        versym_sh.sh_offset + versym_sh.sh_size <= n and
        versym_sh.sh_size >= dynsym_sh.sh_size // SYM_SIZE * 2
    )
    versym_off = versym_sh.sh_offset if (versym_ok and versym_sh is not None) else -1

    exported: set[str] = set()
    exported_versions: dict[str, str] = {}
    count = dynsym_sh.sh_size // SYM_SIZE
    for i in range(1, count):
        sym = Elf64Symbol.unpack_from(data, dynsym_sh.sh_offset + i * SYM_SIZE)
        if sym.st_shndx == ec.SHN_UNDEF:
            continue
        binding = ec.st_binding(sym.st_info)
        if binding not in (ec.STB_GLOBAL, ec.STB_WEAK):
            continue
        if sym.st_name:
            sname = _safe_elf_string(dynstr, sym.st_name, path)
            exported.add(sname)
            if versym_off >= 0:
                ver_raw = struct.unpack_from('<H', data, versym_off + i * 2)[0]
                if (ver_raw & ec.VERSYM_HIDDEN) == 0:
                    vname = verdef_names.get(ver_raw & 0x7FFF)
                    if vname:
                        exported_versions[sname] = vname

    return SharedLibraryInfo(
        path=path,
        soname=soname,
        exported_symbols=frozenset(exported),
        exported_symbol_versions=exported_versions,
    )


_LD_SCRIPT_GROUP_RE = re.compile(r'\b(?:GROUP|INPUT)\s*\(([^)]*)\)', re.DOTALL)


def parse_gnu_ld_script_paths(text: str) -> tuple[str, ...]:
    """Extract library paths referenced in a GNU ld script like `/usr/lib/x86_64-linux-gnu/libc.so`."""

    cleaned = re.sub(r'/\*.*?\*/', ' ', text, flags=re.DOTALL)
    out: list[str] = []
    for m in _LD_SCRIPT_GROUP_RE.finditer(cleaned):
        body = re.sub(r'\bAS_NEEDED\s*\(([^)]*)\)', r' \1 ', m.group(1))
        for tok in body.replace(',', ' ').split():
            tok = tok.strip('"').strip("'")
            if tok and (tok.startswith('/') or tok.endswith(('.so', '.a')) or '.so.' in tok):
                out.append(tok)
    return tuple(out)
