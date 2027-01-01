"""Mach-O 64-bit relocatable object (`MH_OBJECT`) and `.a` archive loader for `paal.tools.c.link.macholink`."""
import os

from ....asm.arch.amd64.relocationkinds import Amd64RelocationKind
from ....asm.arch.arm64.lite.fields import Arm64RelocationKind
from ....asm.arches import Arch
from ....asm.errors import ObjectFormatError
from ....asm.lite.relocations import RelocationKind
from ....asm.objfmts.ar import AR_MAGIC
from ....asm.objfmts.ar import read_ar_archive
from ....asm.objfmts.macho import consts as mc
from ....asm.objfmts.macho.reading import MachoReader
from ....asm.objfmts.macho.reading import ReadMachoSection
from ....asm.sections import SectionKind
from ....asm.symbols import SymbolBinding
from ..configs import LinkConfig
from ..errors import LinkError
from ..vfs import VirtualFs
from .elfread import LinkObject
from .elfread import LinkReloc
from .elfread import LinkSection
from .elfread import LinkSymbol


##


def _macho_section_kind(sec: ReadMachoSection) -> SectionKind | None:
    stype = sec.flags & 0xFF
    if stype == mc.S_THREAD_LOCAL_VARIABLES or sec.sectname == '__thread_vars':
        return SectionKind.TLV_VARS
    if stype == mc.S_THREAD_LOCAL_REGULAR or sec.sectname == '__thread_data':
        return SectionKind.TDATA
    if stype == mc.S_THREAD_LOCAL_ZEROFILL or sec.sectname == '__thread_bss':
        return SectionKind.TBSS
    if stype == mc.S_MOD_INIT_FUNC_POINTERS or sec.sectname == '__mod_init_func':
        return SectionKind.INIT_ARRAY
    if stype == mc.S_MOD_TERM_FUNC_POINTERS or sec.sectname == '__mod_term_func':
        return SectionKind.FINI_ARRAY
    if stype == mc.S_ZEROFILL or sec.sectname in ('__bss', '__common'):
        return SectionKind.BSS
    if sec.sectname == '__text' or (sec.flags & mc.S_ATTR_PURE_INSTRUCTIONS):
        return SectionKind.TEXT
    if sec.sectname in ('__const', '__cstring', '__literal4', '__literal8', '__literal16'):
        return SectionKind.RODATA
    if sec.sectname == '__data':
        return SectionKind.DATA
    return None


def _arm64_pageoff12_kind(insn: int) -> Arm64RelocationKind:
    # ADD (immediate): bits 28..24 = 10001
    if ((insn >> 24) & 0x1F) == 0x11:
        return Arm64RelocationKind.ADD_LO12
    size = (insn >> 30) & 3
    is_vec = (insn >> 26) & 1
    opc_hi = (insn >> 23) & 1
    if is_vec and size == 0 and opc_hi:
        return Arm64RelocationKind.LDST128_LO12
    return (
        Arm64RelocationKind.LDST8_LO12,
        Arm64RelocationKind.LDST16_LO12,
        Arm64RelocationKind.LDST32_LO12,
        Arm64RelocationKind.LDST64_LO12,
    )[size]


def _read_s32(buf: bytes | bytearray, off: int, name: str) -> int:
    if off < 0 or off + 4 > len(buf):
        raise LinkError(f'Mach-O relocation offset {off} out of bounds in {name!r}')
    return int.from_bytes(buf[off:off + 4], 'little', signed=True)


def _read_s64(buf: bytes | bytearray, off: int, name: str) -> int:
    if off < 0 or off + 8 > len(buf):
        raise LinkError(f'Mach-O relocation offset {off} out of bounds in {name!r}')
    return int.from_bytes(buf[off:off + 8], 'little', signed=True)


def read_macho_relocatable(name: str, data: bytes) -> LinkObject:
    """Parse a Mach-O 64-bit `MH_OBJECT` (`.o`) byte image into a `LinkObject`."""

    try:
        obj = MachoReader().read(data)
    except (ObjectFormatError, ValueError) as exc:
        raise LinkError(f'invalid Mach-O object {name!r}: {exc}') from exc
    arch = obj.machine_arch

    sec_kinds: list[SectionKind | None] = [_macho_section_kind(s) for s in obj.sections]
    sec_addrs: list[int] = [s.addr for s in obj.sections]

    # Map 1-based section index -> (SectionKind, section-base-addr) and synthetic section-base local symbol names.
    local_sym_names = {s.name for s in obj.symbols if s.defined and s.binding is SymbolBinding.LOCAL}
    sec_base_syms: dict[int, str] = {}
    extra_local_syms: list[LinkSymbol] = []
    for idx_0, sk in enumerate(sec_kinds):
        if sk is not None:
            sname = f'$macho_sec${idx_0 + 1}'
            sec_base_syms[idx_0 + 1] = sname
            extra_local_syms.append(LinkSymbol(
                name=sname,
                section=sk,
                offset=0,
                size=0,
                alignment=1,
                is_global=False,
                is_tls=sk in (SectionKind.TDATA, SectionKind.TBSS),
            ))

    sections: dict[SectionKind, LinkSection] = {}
    for idx_0, (rsec, sk) in enumerate(zip(obj.sections, sec_kinds)):
        if sk is None:
            continue
        sec_buf = bytearray(rsec.data)
        raw_relocs = obj.relocations(rsec.sectname)
        parsed_relocs: list[LinkReloc] = []
        pending_addend: int | None = None

        for rr in raw_relocs:
            if arch is Arch.ARM64 and rr.macho_type == mc.ARM64_RELOC_ADDEND:
                raw_a = rr.value & 0xFFFFFF
                pending_addend = raw_a - 0x1000000 if (raw_a & 0x800000) else raw_a
                continue

            if rr.extern:
                sym_name = rr.symbol or ''
                is_local = sym_name in local_sym_names
            else:
                # Non-extern section-relative relocation (e.g. Mach-O L-prefixed local atom).
                target_si = rr.value
                sym_name = sec_base_syms.get(target_si, '')
                if not sym_name:
                    raise LinkError(f'Mach-O section-relative reloc references unknown section {target_si} in {name!r}')
                is_local = True

            kind: RelocationKind
            addend: int
            if arch is Arch.AMD64:
                if rr.macho_type == mc.X86_64_RELOC_UNSIGNED and rr.length == 3:
                    kind = Amd64RelocationKind.ABS64
                    addend = _read_s64(sec_buf, rr.address, name)
                    sec_buf[rr.address:rr.address + 8] = bytes(8)
                elif rr.macho_type == mc.X86_64_RELOC_BRANCH:
                    kind = Amd64RelocationKind.PLT32
                    addend = _read_s32(sec_buf, rr.address, name) - 4
                    sec_buf[rr.address:rr.address + 4] = bytes(4)
                elif rr.macho_type in (mc.X86_64_RELOC_GOT_LOAD, mc.X86_64_RELOC_GOT):
                    kind = Amd64RelocationKind.GOTPCREL
                    addend = _read_s32(sec_buf, rr.address, name) - 4
                    sec_buf[rr.address:rr.address + 4] = bytes(4)
                elif rr.macho_type == mc.X86_64_RELOC_TLV:
                    kind = Amd64RelocationKind.TLVP
                    addend = _read_s32(sec_buf, rr.address, name) - 4
                    sec_buf[rr.address:rr.address + 4] = bytes(4)
                elif rr.macho_type in (
                    mc.X86_64_RELOC_SIGNED,
                    mc.X86_64_RELOC_SIGNED_1,
                    mc.X86_64_RELOC_SIGNED_2,
                    mc.X86_64_RELOC_SIGNED_4,
                ):
                    extra_imm = {
                        mc.X86_64_RELOC_SIGNED: 0,
                        mc.X86_64_RELOC_SIGNED_1: 1,
                        mc.X86_64_RELOC_SIGNED_2: 2,
                        mc.X86_64_RELOC_SIGNED_4: 4,
                    }[rr.macho_type]
                    kind = Amd64RelocationKind.PC32
                    inplace = _read_s32(sec_buf, rr.address, name)
                    if not rr.extern:
                        # In-place holds (target_vmaddr - (field_vmaddr + 4 + extra_imm)); recover target_sec_off.
                        field_vm = sec_addrs[idx_0] + rr.address
                        target_vm = inplace + field_vm + 4 + extra_imm
                        addend = (target_vm - sec_addrs[rr.value - 1]) - 4 - extra_imm
                    else:
                        addend = inplace - 4 - extra_imm
                    sec_buf[rr.address:rr.address + 4] = bytes(4)
                else:
                    raise LinkError(f'unsupported amd64 Mach-O relocation type {rr.macho_type} in {name!r}')
            else:  # Arch.ARM64
                addend = pending_addend if pending_addend is not None else 0
                pending_addend = None
                if rr.macho_type == mc.ARM64_RELOC_UNSIGNED and rr.length == 3:
                    kind = Arm64RelocationKind.ABS64
                    inplace64 = _read_s64(sec_buf, rr.address, name)
                    if not rr.extern:
                        addend = inplace64 - sec_addrs[rr.value - 1]
                    else:
                        addend = inplace64
                    sec_buf[rr.address:rr.address + 8] = bytes(8)
                elif rr.macho_type == mc.ARM64_RELOC_BRANCH26:
                    kind = Arm64RelocationKind.CALL26
                elif rr.macho_type == mc.ARM64_RELOC_PAGE21:
                    kind = Arm64RelocationKind.ADR_PAGE21
                elif rr.macho_type == mc.ARM64_RELOC_PAGEOFF12:
                    if rr.address < 0 or rr.address + 4 > len(sec_buf):
                        raise LinkError(f'Mach-O relocation offset {rr.address} out of bounds in {name!r}')
                    insn = int.from_bytes(sec_buf[rr.address:rr.address + 4], 'little')
                    kind = _arm64_pageoff12_kind(insn)
                elif rr.macho_type == mc.ARM64_RELOC_GOT_LOAD_PAGE21:
                    kind = Arm64RelocationKind.GOT_PAGE21
                elif rr.macho_type == mc.ARM64_RELOC_GOT_LOAD_PAGEOFF12:
                    kind = Arm64RelocationKind.GOT_LO12
                elif rr.macho_type == mc.ARM64_RELOC_TLVP_LOAD_PAGE21:
                    kind = Arm64RelocationKind.TLVP_LOAD_PAGE21
                elif rr.macho_type == mc.ARM64_RELOC_TLVP_LOAD_PAGEOFF12:
                    kind = Arm64RelocationKind.TLVP_LOAD_PAGEOFF12
                else:
                    raise LinkError(f'unsupported arm64 Mach-O relocation type {rr.macho_type} in {name!r}')

            parsed_relocs.append(LinkReloc(
                offset=rr.address,
                kind=kind,
                symbol=sym_name,
                addend=addend,
                is_local_symbol=is_local,
            ))

        if rsec.align > 30:
            raise LinkError(f'Mach-O section {rsec.sectname!r} alignment 2^{rsec.align} too large in {name!r}')
        sections[sk] = LinkSection(
            kind=sk,
            data=b'' if sk.is_zerofill else bytes(sec_buf),
            size=rsec.size,
            alignment=max(1, 1 << rsec.align),
            relocs=tuple(parsed_relocs),
        )

    syms: list[LinkSymbol] = list(extra_local_syms)
    for sym in obj.symbols:
        if not sym.defined:
            if sym.binding in (SymbolBinding.GLOBAL, SymbolBinding.WEAK) and sym.value > 0:
                syms.append(LinkSymbol(
                    name=sym.name,
                    section=None,
                    offset=0,
                    size=sym.value,
                    alignment=sym.common_align if sym.common_align > 0 else 8,
                    is_global=True,
                    is_common=True,
                ))
            continue
        if sym.section_index < 1 or sym.section_index > len(sec_kinds):
            continue
        sk = sec_kinds[sym.section_index - 1]
        if sk is None:
            continue
        syms.append(LinkSymbol(
            name=sym.name,
            section=sk,
            offset=sym.value - sec_addrs[sym.section_index - 1],
            size=0,
            alignment=1,
            is_global=sym.binding in (SymbolBinding.GLOBAL, SymbolBinding.WEAK),
            is_weak=sym.binding is SymbolBinding.WEAK,
            is_func=sk is SectionKind.TEXT,
            is_tls=sk in (SectionKind.TDATA, SectionKind.TBSS),
        ))

    return LinkObject(name=name, arch=arch, sections=sections, symbols=tuple(syms))


def extract_macho_archives(
        objects: list[LinkObject],
        archives: list[tuple[str, bytes]],
        config: LinkConfig,
        vfs: VirtualFs,
) -> list[LinkObject]:
    """Resolve `-l<name>` static archives in `config.library_dirs` and selectively extract needed Mach-O members."""

    all_archives = list(archives)
    for lib in config.libraries:
        if lib in ('c', 'System', 'm', 'pthread'):
            # Provided by `/usr/lib/libSystem.B.dylib` on Darwin.
            continue
        fname = f'lib{lib}.a'
        for d in config.library_dirs:
            cand = os.path.join(d, fname)
            if vfs.is_file(cand):
                raw = vfs.read_bytes(cand)
                if raw.startswith(AR_MAGIC):
                    all_archives.append((cand, raw))
                break

    if not all_archives:
        return objects

    parsed_members: list[tuple[LinkObject, set[str]]] = []
    for ar_name, ar_bytes in all_archives:
        for mname, mbytes in read_ar_archive(ar_bytes):
            if len(mbytes) >= 4 and int.from_bytes(mbytes[:4], 'little') == mc.MH_MAGIC_64:
                mobj = read_macho_relocatable(f'{ar_name}({mname})', mbytes)
                exported = {s.name for s in mobj.symbols if s.is_global}
                parsed_members.append((mobj, exported))

    out_objects = list(objects)
    defined: set[str] = set()
    needed: set[str] = set()

    def register(obj: LinkObject) -> None:
        locals_in_obj = {s.name for s in obj.symbols if not s.is_global}
        for s in obj.symbols:
            if s.is_global:
                defined.add(s.name)
        for sec in obj.sections.values():
            for r in sec.relocs:
                if not r.is_local_symbol and r.symbol not in locals_in_obj:
                    needed.add(r.symbol)

    for obj in out_objects:
        register(obj)

    extracted: set[int] = set()
    changed = True
    while changed:
        changed = False
        unresolved = needed - defined
        if not unresolved:
            break
        for idx, (mobj, exported) in enumerate(parsed_members):
            if idx in extracted:
                continue
            if exported & unresolved:
                extracted.add(idx)
                out_objects.append(mobj)
                register(mobj)
                changed = True

    return out_objects
