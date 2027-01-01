"""
Pure-Python ELF64 linker for Linux `amd64` & `arm64`:
- Static & dynamic `ET_EXEC` executables (`PT_INTERP`, `.hash`, `.dynsym`, `.dynstr`, `.rela.dyn`, `.rela.plt`, `.plt`,
  `.got`, `.got.plt`, `.dynamic`)
- Position-independent `ET_DYN` shared libraries (`OutputKind.SHARED_LIB`) exporting `.dynsym` + `R_*_RELATIVE`
- Static `.a` archive creation (`OutputKind.STATIC_ARCHIVE`) and selective fixpoint `.a` member extraction
- Thread-local storage (`PT_TLS`, `.tdata`, `.tbss`, amd64 `TPOFF32`/`GOTTPOFF`, arm64 `TLSLE`/`TLSIE`)
- Constructors & destructors (`.init_array` / `.fini_array` + `DT_INIT_ARRAY`/`DT_FINI_ARRAY`)
"""
import struct
import typing as ta

from ....asm.arch.amd64.relocationkinds import Amd64RelocationKind
from ....asm.arch.arm64.lite.fields import Arm64RelocationKind
from ....asm.arches import Arch
from ....asm.bits import align_up
from ....asm.linking import Amd64Linker
from ....asm.linking import Arm64Linker
from ....asm.linking import Linker
from ....asm.lite.relocations import RelocationKind
from ....asm.objfmts.ar import AR_MAGIC
from ....asm.objfmts.ar import write_ar_archive
from ....asm.objfmts.dwarf import encode_eh_frame_hdr
from ....asm.objfmts.dwarf import parse_eh_frame_fdes
from ....asm.objfmts.dwarf import strip_eh_frame_terminator
from ....asm.objfmts.elf import consts as ec
from ....asm.objfmts.elf.structs import DYN_SIZE
from ....asm.objfmts.elf.structs import EHDR_SIZE
from ....asm.objfmts.elf.structs import PHDR_SIZE
from ....asm.objfmts.elf.structs import RELA_SIZE
from ....asm.objfmts.elf.structs import SYM_SIZE
from ....asm.objfmts.elf.structs import Elf64Dyn
from ....asm.objfmts.elf.structs import Elf64Header
from ....asm.objfmts.elf.structs import Elf64ProgramHeader
from ....asm.objfmts.elf.structs import Elf64Rela
from ....asm.objfmts.elf.structs import Elf64SectionHeader
from ....asm.objfmts.elf.structs import Elf64Symbol
from ....asm.objfmts.elf.structs import StringTable
from ....asm.objfmts.elf.writing import ElfWriter
from ....asm.relocations import Relocation
from ....asm.sections import SectionKind
from ..configs import LinkConfig
from ..configs import OutputKind
from ..errors import LinkError
from ..targets import TargetSpec
from ..vfs import VirtualFs
from .crt import build_crt_module
from .elfdyn import build_gnu_version_sections
from .elfdyn import build_sysv_hash_table
from .elfdyn import make_plt_stub
from .elfdyn import plt_entry_size
from .elfdyn import resolve_libraries_and_archives
from .elfread import LinkObject
from .elfread import LinkReloc
from .elfread import LinkSection
from .elfread import LinkSymbol
from .elfread import SharedLibraryInfo
from .elfread import link_object_from_module
from .elfread import merge_priority_array_section
from .elfread import read_elf_relocatable
from .interfaces import LinkInput
from .interfaces import LinkOutput
from .interfaces import ObjectLinker


##


_PACK_I32 = struct.Struct('<i').pack
_PACK_I64 = struct.Struct('<q').pack
_PACK_U32 = struct.Struct('<I').pack
_PACK_U64 = struct.Struct('<Q').pack
_UNPACK_U32 = struct.Struct('<I').unpack_from

_MERGED_DATA_KINDS: tuple[SectionKind, ...] = (
    SectionKind.TEXT,
    SectionKind.RODATA,
    SectionKind.DATA,
    SectionKind.INIT_ARRAY,
    SectionKind.FINI_ARRAY,
    SectionKind.TDATA,
)

_ALL_LINK_SECTIONS: tuple[SectionKind, ...] = (
    *_MERGED_DATA_KINDS,
    SectionKind.BSS,
    SectionKind.TBSS,
)


_LINKER_PROVIDED_SYMBOLS: frozenset[str] = frozenset((
    '__preinit_array_start',
    '__preinit_array_end',
    '__init_array_start',
    '__init_array_end',
    '__fini_array_start',
    '__fini_array_end',
    '_DYNAMIC',
    '__ehdr_start',
    '_edata',
    '__bss_start',
    '_end',
    '_GLOBAL_OFFSET_TABLE_',
))


def _is_got_reloc(kind: RelocationKind) -> bool:
    return kind in (
        Amd64RelocationKind.GOTPCREL,
        Arm64RelocationKind.GOT_PAGE21,
        Arm64RelocationKind.GOT_LO12,
    )


def _is_tls_le_reloc(kind: RelocationKind) -> bool:
    return kind in (
        Amd64RelocationKind.TPOFF32,
        Arm64RelocationKind.TLSLE_ADD_TPREL_HI12,
        Arm64RelocationKind.TLSLE_ADD_TPREL_LO12_NC,
    )


def _is_tls_ie_reloc(kind: RelocationKind) -> bool:
    return kind in (
        Amd64RelocationKind.GOTTPOFF,
        Arm64RelocationKind.TLSIE_ADR_GOTTPREL_PAGE21,
        Arm64RelocationKind.TLSIE_LD64_GOTTPREL_LO12_NC,
    )


def _is_tls_gd_reloc(kind: RelocationKind) -> bool:
    return kind is Amd64RelocationKind.TLSGD


def _is_tls_ld_reloc(kind: RelocationKind) -> bool:
    return kind is Amd64RelocationKind.TLSLD


def _is_tls_dtpoff_reloc(kind: RelocationKind) -> bool:
    return kind in (
        Amd64RelocationKind.DTPOFF32,
        Amd64RelocationKind.DTPOFF64,
    )


def _is_plt_call_reloc(kind: RelocationKind) -> bool:
    return kind in (
        Amd64RelocationKind.PLT32,
        Arm64RelocationKind.CALL26,
        Arm64RelocationKind.JUMP26,
    )


def _is_abs64_reloc(kind: RelocationKind) -> bool:
    return kind in (Amd64RelocationKind.ABS64, Arm64RelocationKind.ABS64)


def _is_abs32_reloc(kind: RelocationKind) -> bool:
    return kind in (Amd64RelocationKind.ABS32, Arm64RelocationKind.ABS32)


def _is_pcrel32_reloc(kind: RelocationKind) -> bool:
    return kind in (Amd64RelocationKind.PC32, Arm64RelocationKind.PREL32)


def _make_reloc_applier(arch: Arch) -> Linker:
    if arch is Arch.AMD64:
        return Amd64Linker()
    if arch is Arch.ARM64:
        return Arm64Linker()
    raise LinkError(f'unsupported arch for ELF linker: {arch}')


def _maybe_synthesize_dso_handle(
        objects: list[LinkObject],
        arch: Arch,
        *,
        is_shared: bool,
) -> list[LinkObject]:
    """Provide hidden `__dso_handle` (as `crtbegin*.o` does) when referenced by `atexit` / `libc_nonshared.a`."""

    if any(s.name == '__dso_handle' and (s.is_global or s.is_common) for obj in objects for s in obj.symbols):
        return objects
    if not any(
        not r.is_local_symbol and r.symbol == '__dso_handle'
        for obj in objects
        for sec in obj.sections.values()
        for r in sec.relocs
    ):
        return objects
    abs64 = Amd64RelocationKind.ABS64 if arch is Arch.AMD64 else Arm64RelocationKind.ABS64
    relocs = (LinkReloc(0, abs64, '__dso_handle', 0, is_local_symbol=False),) if is_shared else ()
    dso_obj = LinkObject(
        name='<builtin-dso-handle>',
        arch=arch,
        sections={
            SectionKind.DATA: LinkSection(
                kind=SectionKind.DATA,
                data=bytes(8),
                size=8,
                alignment=8,
                relocs=relocs,
            ),
        },
        symbols=(
            LinkSymbol(
                name='__dso_handle',
                section=SectionKind.DATA,
                offset=0,
                size=8,
                alignment=8,
                is_global=True,
            ),
        ),
    )
    return [*objects, dso_obj]


class ElfLinker(ObjectLinker):
    """Pure-Python ELF64 static/dynamic executable, shared library (`.so`), and archive (`.a`) linker."""

    def link(
            self,
            inputs: ta.Sequence[LinkInput],
            *,
            config: LinkConfig,
            vfs: VirtualFs,
    ) -> LinkOutput:
        target = config.target
        arch = target.arch

        if config.output_kind is OutputKind.STATIC_ARCHIVE:
            return self._build_archive(inputs, arch)

        is_shared = config.output_kind is OutputKind.SHARED_LIB

        objects: list[LinkObject] = []
        archives: list[tuple[str, bytes]] = []

        if not is_shared:
            crt_mod = build_crt_module(
                target,
                crt_mode=config.crt_mode,
                entry_symbol=config.entry_symbol,
                main_symbol=config.main_symbol,
            )
            if crt_mod is not None:
                objects.append(link_object_from_module('<builtin-crt>', arch, crt_mod))

        for inp in inputs:
            if inp.asm_module is not None:
                objects.append(link_object_from_module(inp.name, arch, inp.asm_module))
            elif inp.raw_bytes is not None:
                if inp.raw_bytes.startswith(AR_MAGIC):
                    archives.append((inp.name, inp.raw_bytes))
                else:
                    objects.append(read_elf_relocatable(inp.name, inp.raw_bytes))
            else:
                raise LinkError(f'link input {inp.name!r} has neither asm_module nor raw_bytes')

        for obj_path in config.extra_objects:
            if not vfs.is_file(obj_path):
                raise LinkError(f'extra object file not found: {obj_path!r}')
            raw = vfs.read_bytes(obj_path)
            if raw.startswith(AR_MAGIC):
                archives.append((obj_path, raw))
            else:
                objects.append(read_elf_relocatable(obj_path, raw))

        objects, shared_libs = resolve_libraries_and_archives(objects, archives, config, vfs)
        objects = _maybe_synthesize_dso_handle(objects, arch, is_shared=is_shared)
        return self._link_objects(objects, shared_libs, config, target, is_shared=is_shared)

    def _build_archive(self, inputs: ta.Sequence[LinkInput], arch: Arch) -> LinkOutput:
        writer = ElfWriter(arch)
        members: list[tuple[str, bytes]] = []
        sym_index: list[tuple[str, int]] = []
        for idx, inp in enumerate(inputs):
            name = inp.name.rsplit('/', 1)[-1] or f'obj{idx}.o'
            if not name.endswith('.o'):
                name = name.rsplit('.', 1)[0] + '.o'
            if inp.asm_module is not None:
                raw = writer.write(inp.asm_module)
                obj = link_object_from_module(name, arch, inp.asm_module)
            elif inp.raw_bytes is not None:
                raw = inp.raw_bytes
                obj = read_elf_relocatable(name, raw)
            else:
                raise LinkError(f'archive input {inp.name!r} has no content')
            mem_idx = len(members)
            members.append((name, raw))
            for sym in obj.symbols:
                if sym.is_global:
                    sym_index.append((sym.name, mem_idx))
        return LinkOutput(data=write_ar_archive(members, symbol_index=sym_index), entry_addr=0)

    def _link_objects(  # noqa: C901, PLR0912, PLR0915
            self,
            objects: ta.Sequence[LinkObject],
            shared_libs: ta.Sequence[SharedLibraryInfo],
            config: LinkConfig,
            target: TargetSpec,
            *,
            is_shared: bool,
    ) -> LinkOutput:
        arch = target.arch

        # 1. Merge raw section bytes across objects, recording per-(obj_idx, SectionKind) base offsets.
        merged_data: dict[SectionKind, bytearray] = {k: bytearray() for k in _MERGED_DATA_KINDS}
        merged_bss_size = 0
        merged_tbss_size = 0
        merged_align: dict[SectionKind, int] = {k: 1 for k in _ALL_LINK_SECTIONS}
        obj_sec_off: dict[tuple[int, SectionKind], int] = {}

        for oi, obj in enumerate(objects):
            for sk in _ALL_LINK_SECTIONS:
                sec = obj.sections.get(sk)
                if sec is None:
                    continue
                al = max(1, sec.alignment)
                merged_align[sk] = max(merged_align[sk], al)
                if sk is SectionKind.BSS:
                    off = align_up(merged_bss_size, al)
                    obj_sec_off[(oi, sk)] = off
                    merged_bss_size = off + sec.size
                elif sk is SectionKind.TBSS:
                    off = align_up(merged_tbss_size, al)
                    obj_sec_off[(oi, sk)] = off
                    merged_tbss_size = off + sec.size
                else:
                    buf = merged_data[sk]
                    pad = (-len(buf)) % al if al > 1 else 0
                    if pad:
                        buf.extend(bytes(pad))
                    obj_sec_off[(oi, sk)] = len(buf)
                    buf.extend(sec.data)

        priority_slot_remaps: dict[SectionKind, dict[tuple[int, int], int]] = {}
        for arr_sk in (SectionKind.INIT_ARRAY, SectionKind.FINI_ARRAY):
            if any(
                (asec := obj.sections.get(arr_sk)) is not None and asec.entry_priorities
                for obj in objects
            ):
                arr_buf, arr_al, slot_remap = merge_priority_array_section(objects, arr_sk)
                merged_data[arr_sk] = arr_buf
                merged_align[arr_sk] = max(merged_align[arr_sk], arr_al)
                priority_slot_remaps[arr_sk] = slot_remap

        def map_sec_off(oi: int, sk: SectionKind, local_off: int) -> int:
            rmap = priority_slot_remaps.get(sk)
            if rmap is not None:
                slot = (local_off // 8) * 8
                if (oi, slot) in rmap:
                    return rmap[(oi, slot)] + (local_off - slot)
            return obj_sec_off[(oi, sk)] + local_off

        # 2. Resolve global, weak, common, and per-object local symbols.
        # global_defs: name -> (section, offset, is_weak, is_func, size)
        global_defs: dict[str, tuple[SectionKind, int, bool, bool, int]] = {}
        common_defs: dict[str, tuple[int, int]] = {}
        local_defs: dict[tuple[int, str], tuple[SectionKind, int]] = {}
        hidden_global_syms: set[str] = {'__dso_handle'}

        for oi, obj in enumerate(objects):
            for sym in obj.symbols:
                if sym.is_global and sym.is_hidden:
                    hidden_global_syms.add(sym.name)
                if sym.is_common:
                    prev = common_defs.get(sym.name)
                    if prev is None:
                        common_defs[sym.name] = (sym.size, sym.alignment)
                    else:
                        common_defs[sym.name] = (max(prev[0], sym.size), max(prev[1], sym.alignment))
                    continue

                if sym.section is None or (oi, sym.section) not in obj_sec_off:
                    continue
                sec_off = map_sec_off(oi, sym.section, sym.offset)
                if sym.is_global:
                    existing = global_defs.get(sym.name)
                    if existing is None or (existing[2] and not sym.is_weak):
                        global_defs[sym.name] = (sym.section, sec_off, sym.is_weak, sym.is_func, sym.size)
                    elif not sym.is_weak and not existing[2]:
                        raise LinkError(f'duplicate global symbol definition: {sym.name!r}')
                else:
                    local_defs[(oi, sym.name)] = (sym.section, sec_off)

        for cname, (csize, calign) in common_defs.items():
            if cname in global_defs:
                continue
            merged_align[SectionKind.BSS] = max(merged_align[SectionKind.BSS], calign)
            off = align_up(merged_bss_size, calign)
            global_defs[cname] = (SectionKind.BSS, off, False, False, csize)
            merged_bss_size = off + csize

        # 3. Collect all relocations & classify GOT / TLS-GOT / PLT / dynamic / relative requirements.
        # In ET_EXEC on amd64, pre-detect canonical GCC/Clang GD/LD TLS instruction sequences so we can relax them
        # directly to LE/IE without requiring `__tls_get_addr@plt`.
        raw_relocs: list[tuple[int, SectionKind, int, LinkReloc]] = []
        tls_get_addr_plt_at: set[tuple[SectionKind, int]] = set()
        for oi, obj in enumerate(objects):
            for sk in _MERGED_DATA_KINDS:
                sec = obj.sections.get(sk)
                if sec is None:
                    continue
                for r in sec.relocs:
                    m_off = map_sec_off(oi, sk, r.offset)
                    raw_relocs.append((oi, sk, m_off, r))
                    if (
                        r.kind is Amd64RelocationKind.PLT32
                        and not r.is_local_symbol
                        and r.symbol == '__tls_get_addr'
                    ):
                        tls_get_addr_plt_at.add((sk, m_off))

        gd_relax: dict[tuple[SectionKind, int], str] = {}
        ld_relax: dict[tuple[SectionKind, int], int] = {}
        relaxed_skip: set[tuple[SectionKind, int]] = set()
        all_ld_relaxed = False
        if not is_shared and arch is Arch.AMD64:
            text_buf = merged_data[SectionKind.TEXT]
            ld_sites: list[tuple[int, int]] = []
            has_unrelaxable_ld = False
            for oi, sk, m_off, r in raw_relocs:
                if sk is not SectionKind.TEXT:
                    continue
                if r.kind is Amd64RelocationKind.TLSGD:
                    if (
                        m_off >= 4
                        and m_off + 12 <= len(text_buf)
                        and text_buf[m_off - 4:m_off] == b'\x66\x48\x8d\x3d'
                        and text_buf[m_off + 4:m_off + 8] == b'\x66\x66\x48\xe8'
                        and (sk, m_off + 8) in tls_get_addr_plt_at
                    ):
                        is_loc_def = (
                            (r.is_local_symbol and (oi, r.symbol) in local_defs) or
                            (not r.is_local_symbol and r.symbol in global_defs)
                        )
                        gd_relax[(sk, m_off)] = 'le' if is_loc_def else 'ie'
                        relaxed_skip.add((sk, m_off + 8))
                elif r.kind is Amd64RelocationKind.TLSLD:
                    if m_off >= 3 and text_buf[m_off - 3:m_off] == b'\x48\x8d\x3d':
                        if (
                            m_off + 9 <= len(text_buf)
                            and text_buf[m_off + 4] == 0xe8
                            and (sk, m_off + 5) in tls_get_addr_plt_at
                        ):
                            ld_sites.append((m_off, 12))
                            continue
                        if (
                            m_off + 10 <= len(text_buf)
                            and text_buf[m_off + 4:m_off + 6] in (b'\x66\xe8', b'\x67\xe8')
                            and (sk, m_off + 6) in tls_get_addr_plt_at
                        ):
                            ld_sites.append((m_off, 13))
                            continue
                    has_unrelaxable_ld = True
            if ld_sites and not has_unrelaxable_ld:
                all_ld_relaxed = True
                for m_off, seq_len in ld_sites:
                    ld_relax[(SectionKind.TEXT, m_off)] = seq_len
                    relaxed_skip.add((SectionKind.TEXT, m_off + (5 if seq_len == 12 else 6)))

        all_relocs: list[tuple[int, SectionKind, int, LinkReloc]] = []
        undef_dyn_syms: list[str] = []
        undef_dyn_set: set[str] = set()
        got_syms: list[str] = []
        got_sym_set: set[str] = set()
        tls_got_syms: list[tuple[int | None, str]] = []
        tls_got_sym_set: set[tuple[int | None, str]] = set()
        tls_gd_syms: list[tuple[int | None, str]] = []
        tls_gd_sym_set: set[tuple[int | None, str]] = set()
        has_tls_ld_slot = False
        plt_syms: list[str] = []
        plt_sym_set: set[str] = set()
        needed_sonames: list[str] = []
        needed_soname_set: set[str] = set()
        undef_sym_versions: dict[str, tuple[str, str]] = {}
        rodata_needs_rw = False

        def find_in_shared(sym_name: str) -> tuple[str, str | None] | None:
            for slib in shared_libs:
                if sym_name in slib.exported_symbols:
                    return slib.soname, slib.exported_symbol_versions.get(sym_name)
            return None

        def register_tls_ie(key: tuple[int | None, str]) -> None:
            if key not in tls_got_sym_set:
                tls_got_sym_set.add(key)
                tls_got_syms.append(key)

        def register_tls_gd(key: tuple[int | None, str]) -> None:
            if key not in tls_gd_sym_set:
                tls_gd_sym_set.add(key)
                tls_gd_syms.append(key)

        weak_undef_all: set[str] = set()
        strong_undef_all: set[str] = set()
        for obj in objects:
            weak_undef_all.update(obj.weak_undef_symbols)
        for oi, sk, m_off, r in raw_relocs:
            if (sk, m_off) in relaxed_skip:
                continue
            if not r.is_local_symbol and r.symbol not in global_defs and r.symbol not in objects[oi].weak_undef_symbols:
                strong_undef_all.add(r.symbol)
        unresolved_weak_syms: set[str] = set()
        used_linker_syms: set[str] = set()

        for oi, sk, m_off, r in raw_relocs:
            if (sk, m_off) in relaxed_skip:
                continue
            obj = objects[oi]
            all_relocs.append((oi, sk, m_off, r))
            is_local_def = r.is_local_symbol and (oi, r.symbol) in local_defs
            is_defined_locally = is_local_def or (not r.is_local_symbol and r.symbol in global_defs)
            tls_key: tuple[int | None, str] = (oi, r.symbol) if is_local_def else (None, r.symbol)

            if _is_tls_ld_reloc(r.kind):
                if (sk, m_off) not in ld_relax:
                    has_tls_ld_slot = True
                continue
            if _is_tls_dtpoff_reloc(r.kind):
                continue

            if is_shared and sk is SectionKind.RODATA and _is_abs64_reloc(r.kind):
                rodata_needs_rw = True

            if not is_defined_locally:
                if not r.is_local_symbol and r.symbol in _LINKER_PROVIDED_SYMBOLS:
                    used_linker_syms.add(r.symbol)
                    if _is_got_reloc(r.kind):
                        if r.symbol not in got_sym_set:
                            got_sym_set.add(r.symbol)
                            got_syms.append(r.symbol)
                    continue
                found = find_in_shared(r.symbol)
                if found is None:
                    if (
                        not r.is_local_symbol
                        and r.symbol in weak_undef_all
                        and r.symbol not in strong_undef_all
                    ):
                        unresolved_weak_syms.add(r.symbol)
                        if _is_got_reloc(r.kind):
                            if r.symbol not in got_sym_set:
                                got_sym_set.add(r.symbol)
                                got_syms.append(r.symbol)
                        continue
                    if not (is_shared and config.allow_undefined):
                        raise LinkError(f'undefined symbol {r.symbol!r} referenced by {obj.name!r}')
                else:
                    soname, ver_name = found
                    if soname not in needed_soname_set:
                        needed_soname_set.add(soname)
                        needed_sonames.append(soname)
                    if ver_name is not None and r.symbol not in undef_sym_versions:
                        undef_sym_versions[r.symbol] = (soname, ver_name)
                if r.symbol not in undef_dyn_set:
                    undef_dyn_set.add(r.symbol)
                    undef_dyn_syms.append(r.symbol)
                if _is_plt_call_reloc(r.kind):
                    if r.symbol not in plt_sym_set:
                        plt_sym_set.add(r.symbol)
                        plt_syms.append(r.symbol)
                elif _is_got_reloc(r.kind):
                    if r.symbol not in got_sym_set:
                        got_sym_set.add(r.symbol)
                        got_syms.append(r.symbol)
                elif _is_tls_ie_reloc(r.kind):
                    register_tls_ie(tls_key)
                elif _is_tls_gd_reloc(r.kind):
                    if gd_relax.get((sk, m_off)) == 'ie':
                        register_tls_ie(tls_key)
                    else:
                        register_tls_gd(tls_key)
            elif _is_got_reloc(r.kind):
                if r.symbol not in got_sym_set:
                    got_sym_set.add(r.symbol)
                    got_syms.append(r.symbol)
            elif _is_tls_ie_reloc(r.kind):
                register_tls_ie(tls_key)
            elif _is_tls_gd_reloc(r.kind):
                if gd_relax.get((sk, m_off)) is None:
                    register_tls_gd(tls_key)

        # In ET_DYN (or ET_EXEC with export_dynamic / -rdynamic), export default-visibility defined globals in .dynsym
        # (keeping hidden symbols and `__dso_handle` private to this DSO).
        exported_dyn_syms: list[str] = (
            sorted(s for s in global_defs if s not in hidden_global_syms)
            if (is_shared or config.export_dynamic) else []
        )
        is_dynamic = is_shared or bool(needed_sonames) or bool(tls_gd_syms) or has_tls_ld_slot
        if is_dynamic and not is_shared and not config.effective_dynamic_linker:
            raise LinkError('dynamic symbols require a dynamic_linker (PT_INTERP) path')

        # 4. Build dynamic string table and hash table (symbol values filled after layout!).
        dynstr = StringTable()
        soname_str_off = dynstr.add(config.soname) if (is_shared and config.soname) else None
        runpath_str_off = (
            dynstr.add(':'.join(config.runtime_library_dirs))
            if (is_dynamic and config.runtime_library_dirs) else None
        )
        needed_str_offs = [dynstr.add(s) for s in needed_sonames]
        all_dyn_syms = [*undef_dyn_syms, *exported_dyn_syms]
        dynsym_names = ['', *all_dyn_syms]
        dynsym_idx: dict[str, int] = {name: idx for idx, name in enumerate(dynsym_names) if idx > 0}
        dynsym_str_offs = {name: dynstr.add(name) for name in all_dyn_syms}
        versym_bytes, verneed_bytes, verneed_num = (
            build_gnu_version_sections(dynsym_names, undef_sym_versions, dynstr)
            if is_dynamic else (b'', b'', 0)
        )
        dynstr_bytes = dynstr.bytes()
        hash_bytes = build_sysv_hash_table(dynsym_names)
        dynsym_size = len(dynsym_names) * SYM_SIZE

        # Classify .rela.dyn entries (GLOB_DAT, TLS TPOFF64/DTPMOD64/DTPOFF64, dynamic ABS64, and ET_DYN RELATIVE).
        dyn_data_abs_relocs: list[tuple[SectionKind, int, str, int]] = []
        rel_data_abs_relocs: list[tuple[int, SectionKind, int, LinkReloc]] = []
        for oi, sk, m_off, r in all_relocs:
            if (
                r.symbol in undef_dyn_set and
                not _is_got_reloc(r.kind) and
                not _is_plt_call_reloc(r.kind) and
                not _is_tls_ie_reloc(r.kind) and
                not _is_tls_gd_reloc(r.kind) and
                not _is_tls_ld_reloc(r.kind) and
                not _is_tls_dtpoff_reloc(r.kind)
            ):
                if _is_abs64_reloc(r.kind):
                    dyn_data_abs_relocs.append((sk, m_off, r.symbol, r.addend))
                else:
                    raise LinkError(
                        f'unsupported relocation {r.kind} against dynamic symbol {r.symbol!r} in {sk.name}',
                    )
            elif is_shared and _is_abs64_reloc(r.kind) and r.symbol not in undef_dyn_set:
                rel_data_abs_relocs.append((oi, sk, m_off, r))

        dyn_got_syms = [s for s in got_syms if s in undef_dyn_set]
        local_got_syms = [s for s in got_syms if s not in undef_dyn_set]
        tls_ie_rela_count = (
            len(tls_got_syms)
            if is_shared
            else sum(1 for oi_k, s in tls_got_syms if oi_k is None and s in undef_dyn_set)
        )
        tls_gd_rela_count = sum(
            1 if (oi_k is not None or (s in global_defs and s not in dynsym_idx)) else 2
            for oi_k, s in tls_gd_syms
        )
        tls_ld_rela_count = 1 if has_tls_ld_slot else 0

        rela_dyn_count = (
            len(dyn_got_syms) +
            (len(local_got_syms) if is_shared else 0) +
            tls_ie_rela_count +
            tls_gd_rela_count +
            tls_ld_rela_count +
            len(dyn_data_abs_relocs) +
            len(rel_data_abs_relocs)
        )
        rela_plt_count = len(plt_syms)

        # 5. Compute TLS template layout (if .tdata or .tbss is present).
        has_tls = bool(merged_data[SectionKind.TDATA]) or merged_tbss_size > 0
        tls_align = max(1, merged_align[SectionKind.TDATA], merged_align[SectionKind.TBSS])
        tdata_len = len(merged_data[SectionKind.TDATA])
        tbss_tls_off = align_up(tdata_len, max(1, merged_align[SectionKind.TBSS]))
        tls_memsz = tbss_tls_off + merged_tbss_size

        has_init_array = bool(merged_data[SectionKind.INIT_ARRAY])
        has_fini_array = bool(merged_data[SectionKind.FINI_ARRAY])

        # Merge `.eh_frame` sections across input objects (stripping per-object zero sentinels) and compute
        # `.eh_frame_hdr` size ahead of virtual layout so both fit cleanly in the RX PT_LOAD segment!
        eh_frame_buf = bytearray()
        eh_chunks: list[tuple[int, int, int, tuple[LinkReloc, ...]]] = []
        for oi, obj in enumerate(objects):
            esec = obj.sections.get(SectionKind.EH_FRAME)
            if esec is None or not esec.data:
                continue
            trimmed = strip_eh_frame_terminator(esec.data)
            if not trimmed:
                continue
            pad_eh = (-len(eh_frame_buf)) % 8
            if pad_eh:
                eh_frame_buf.extend(bytes(pad_eh))
            chunk_off = len(eh_frame_buf)
            eh_frame_buf.extend(trimmed)
            eh_chunks.append((oi, chunk_off, len(trimmed), esec.relocs))
        if eh_frame_buf:
            pad_end = (-len(eh_frame_buf)) % 4
            if pad_end:
                eh_frame_buf.extend(bytes(pad_end))
            eh_frame_buf.extend(b'\x00\x00\x00\x00')
        has_eh_frame = bool(eh_frame_buf)
        eh_fde_count = len(parse_eh_frame_fdes(bytes(eh_frame_buf), 0)) if has_eh_frame else 0
        eh_frame_hdr_size = (12 + 8 * eh_fde_count) if has_eh_frame else 0

        # 6. Compute virtual address & file offset layout!
        base = 0 if is_shared else config.effective_base_addr
        page = target.page_size
        has_interp = is_dynamic and not is_shared
        interp_bytes = ((config.effective_dynamic_linker or '').encode('utf-8') + b'\x00') if has_interp else b''

        # Program headers:
        #   Dynamic ET_EXEC: PT_PHDR, PT_INTERP, PT_LOAD(RX/RW), PT_DYNAMIC, [PT_TLS], [PT_GNU_EH_FRAME], PT_GNU_STACK
        #   ET_DYN (.so):    PT_LOAD(RX/RW), PT_DYNAMIC, [PT_TLS], [PT_GNU_EH_FRAME], PT_GNU_STACK
        #   Static ET_EXEC:  PT_LOAD(RX/RW), [PT_TLS], [PT_GNU_EH_FRAME], PT_GNU_STACK
        phnum = (6 if has_interp else (4 if is_shared else 3)) + (1 if has_tls else 0) + (1 if has_eh_frame else 0)
        cursor = EHDR_SIZE + phnum * PHDR_SIZE

        interp_off = hash_off = dynsym_off = dynstr_off = versym_off = verneed_off = 0
        rela_dyn_off = rela_plt_off = plt_off = 0
        plt_size = len(plt_syms) * plt_entry_size(arch)

        if has_interp:
            interp_off = cursor
            cursor += len(interp_bytes)

        if is_dynamic:
            cursor = align_up(cursor, 4)
            hash_off = cursor
            cursor += len(hash_bytes)

            cursor = align_up(cursor, 8)
            dynsym_off = cursor
            cursor += dynsym_size

            dynstr_off = cursor
            cursor += len(dynstr_bytes)

            if versym_bytes:
                cursor = align_up(cursor, 2)
                versym_off = cursor
                cursor += len(versym_bytes)

            if verneed_bytes:
                cursor = align_up(cursor, 4)
                verneed_off = cursor
                cursor += len(verneed_bytes)

            cursor = align_up(cursor, 8)
            rela_dyn_off = cursor
            cursor += rela_dyn_count * RELA_SIZE

            cursor = align_up(cursor, 8)
            rela_plt_off = cursor
            cursor += rela_plt_count * RELA_SIZE

            cursor = align_up(cursor, 16)
            plt_off = cursor
            cursor += plt_size

        cursor = align_up(cursor, max(16, merged_align[SectionKind.TEXT]))
        text_off = cursor
        cursor += len(merged_data[SectionKind.TEXT])

        rodata_off = 0
        if not rodata_needs_rw:
            cursor = align_up(cursor, max(8, merged_align[SectionKind.RODATA]))
            rodata_off = cursor
            cursor += len(merged_data[SectionKind.RODATA])

        eh_frame_off = eh_frame_hdr_off = 0
        if has_eh_frame:
            cursor = align_up(cursor, 8)
            eh_frame_off = cursor
            cursor += len(eh_frame_buf)
            cursor = align_up(cursor, 4)
            eh_frame_hdr_off = cursor
            cursor += eh_frame_hdr_size

        rx_filesz = cursor

        # RW segment starts on the next page boundary so file_off % page == vaddr % page.
        rw_file_off = align_up(rx_filesz, page)
        rw_vaddr = base + rw_file_off
        rw_cursor = rw_file_off

        init_array_off = 0
        if has_init_array:
            rw_cursor = align_up(rw_cursor, 8)
            init_array_off = rw_cursor
            rw_cursor += len(merged_data[SectionKind.INIT_ARRAY])

        fini_array_off = 0
        if has_fini_array:
            rw_cursor = align_up(rw_cursor, 8)
            fini_array_off = rw_cursor
            rw_cursor += len(merged_data[SectionKind.FINI_ARRAY])

        tdata_off = 0
        if has_tls:
            rw_cursor = align_up(rw_cursor, tls_align)
            tdata_off = rw_cursor
            rw_cursor += tdata_len

        dynamic_off = 0
        if is_dynamic:
            dt_count = len(needed_str_offs) + 7  # HASH, STRTAB, SYMTAB, STRSZ, SYMENT, FLAGS, FLAGS_1
            if soname_str_off is not None:
                dt_count += 1
            if runpath_str_off is not None:
                dt_count += 1
            if rela_dyn_count > 0:
                dt_count += 3
            if rela_plt_count > 0:
                dt_count += 4
            if has_init_array:
                dt_count += 2
            if has_fini_array:
                dt_count += 2
            if versym_bytes:
                dt_count += 1
            if verneed_bytes:
                dt_count += 2
            dt_count += 1  # DT_NULL
            rw_cursor = align_up(rw_cursor, 8)
            dynamic_off = rw_cursor
            rw_cursor += dt_count * DYN_SIZE

        rw_cursor = align_up(rw_cursor, 8)
        got_off = rw_cursor
        got_size = (
            len(got_syms) +
            len(tls_got_syms) +
            2 * len(tls_gd_syms) +
            (2 if has_tls_ld_slot else 0)
        ) * 8
        rw_cursor += got_size

        rw_cursor = align_up(rw_cursor, 8)
        got_plt_off = rw_cursor
        got_plt_size = len(plt_syms) * 8
        rw_cursor += got_plt_size

        if rodata_needs_rw:
            rw_cursor = align_up(rw_cursor, max(8, merged_align[SectionKind.RODATA]))
            rodata_off = rw_cursor
            rw_cursor += len(merged_data[SectionKind.RODATA])

        rw_cursor = align_up(rw_cursor, max(8, merged_align[SectionKind.DATA]))
        data_off = rw_cursor
        rw_cursor += len(merged_data[SectionKind.DATA])

        rw_filesz = rw_cursor - rw_file_off

        bss_off = align_up(rw_cursor, max(8, merged_align[SectionKind.BSS]))
        rw_memsz = (bss_off + merged_bss_size) - rw_file_off

        sec_vaddr: dict[SectionKind, int] = {
            SectionKind.TEXT: base + text_off,
            SectionKind.RODATA: base + rodata_off,
            SectionKind.DATA: base + data_off,
            SectionKind.INIT_ARRAY: base + init_array_off,
            SectionKind.FINI_ARRAY: base + fini_array_off,
            SectionKind.TDATA: base + tdata_off,
            SectionKind.BSS: base + bss_off,
            SectionKind.TBSS: base + tdata_off + tbss_tls_off,
        }

        # 7. Compute symbol addresses & TLS offsets!
        def tls_offset_for(sk: SectionKind, off: int) -> int:
            return off if sk is SectionKind.TDATA else (tbss_tls_off + off)

        def tpoff_for(tls_off: int) -> int:
            if arch is Arch.AMD64:
                # Variant II (x86-64): TLS block sits directly below %fs:0.
                return tls_off - align_up(tls_memsz, tls_align)
            # Variant I (aarch64): TLS block sits above tpidr_el0 after the aligned 16-byte TCB.
            return align_up(16, tls_align) + tls_off

        resolved_globals: dict[str, int] = {
            name: (tls_offset_for(sk, off) if sk in (SectionKind.TDATA, SectionKind.TBSS) else sec_vaddr[sk] + off)
            for name, (sk, off, _weak, _is_fn, _sz) in global_defs.items()
        }
        linker_sym_addrs: dict[str, int] = {
            '__preinit_array_start': base + init_array_off,
            '__preinit_array_end': base + init_array_off,
            '__init_array_start': base + init_array_off,
            '__init_array_end': base + init_array_off + len(merged_data[SectionKind.INIT_ARRAY]),
            '__fini_array_start': base + fini_array_off,
            '__fini_array_end': base + fini_array_off + len(merged_data[SectionKind.FINI_ARRAY]),
            '_DYNAMIC': (base + dynamic_off) if is_dynamic else 0,
            '__ehdr_start': base,
            '_edata': rw_vaddr + rw_filesz,
            '__bss_start': base + bss_off,
            '_end': rw_vaddr + rw_memsz,
            '_GLOBAL_OFFSET_TABLE_': base + got_off,
        }
        for sname in used_linker_syms:
            resolved_globals.setdefault(sname, linker_sym_addrs[sname])
        for sname in unresolved_weak_syms:
            resolved_globals.setdefault(sname, 0)
        resolved_locals: dict[tuple[int, str], int] = {
            key: (tls_offset_for(sk, off) if sk in (SectionKind.TDATA, SectionKind.TBSS) else sec_vaddr[sk] + off)
            for key, (sk, off) in local_defs.items()
        }

        if is_shared:
            entry_vaddr = 0
        else:
            if config.entry_symbol not in resolved_globals:
                raise LinkError(f'entry symbol {config.entry_symbol!r} is not defined')
            entry_vaddr = resolved_globals[config.entry_symbol]

        # 8. Build GOT, TLS-GOT (IE/GD/LD), GOT.PLT, PLT, RELA.DYN, RELA.PLT.
        got_vaddr_by_sym: dict[str, int] = {}
        tls_got_vaddr_by_key: dict[tuple[int | None, str], int] = {}
        tls_gd_vaddr_by_key: dict[tuple[int | None, str], int] = {}
        tls_ld_vaddr = 0
        got_buf = bytearray(got_size)
        rela_dyn_entries: list[Elf64Rela] = []
        glob_dat_type = ec.R_X86_64_GLOB_DAT if arch is Arch.AMD64 else ec.R_AARCH64_GLOB_DAT
        jump_slot_type = ec.R_X86_64_JUMP_SLOT if arch is Arch.AMD64 else ec.R_AARCH64_JUMP_SLOT
        rel_type = ec.R_X86_64_RELATIVE if arch is Arch.AMD64 else ec.R_AARCH64_RELATIVE
        abs64_type = ec.R_X86_64_64 if arch is Arch.AMD64 else ec.R_AARCH64_ABS64
        tpoff64_type = ec.R_X86_64_TPOFF64 if arch is Arch.AMD64 else ec.R_AARCH64_TLS_TPREL

        for idx, name in enumerate(got_syms):
            slot_vaddr = base + got_off + idx * 8
            got_vaddr_by_sym[name] = slot_vaddr
            if name in resolved_globals and name not in undef_dyn_set:
                val = resolved_globals[name]
                if is_shared and val != 0:
                    rela_dyn_entries.append(Elf64Rela(
                        r_offset=slot_vaddr,
                        r_info=ec.r_info(0, rel_type),
                        r_addend=val,
                    ))
                else:
                    got_buf[idx * 8:idx * 8 + 8] = _PACK_U64(val)
            else:
                rela_dyn_entries.append(Elf64Rela(
                    r_offset=slot_vaddr,
                    r_info=ec.r_info(dynsym_idx[name], glob_dat_type),
                    r_addend=0,
                ))

        tls_got_base_idx = len(got_syms)
        for ti, tkey in enumerate(tls_got_syms):
            oi_k, name = tkey
            slot_idx = tls_got_base_idx + ti
            slot_vaddr = base + got_off + slot_idx * 8
            tls_got_vaddr_by_key[tkey] = slot_vaddr
            if is_shared:
                if oi_k is not None:
                    # Local (`static __thread`) TLS symbol in ET_DYN: sym=0 + module-relative TLS offset.
                    rela_dyn_entries.append(Elf64Rela(
                        r_offset=slot_vaddr,
                        r_info=ec.r_info(0, tpoff64_type),
                        r_addend=resolved_locals[(oi_k, name)],
                    ))
                elif name in resolved_globals and name not in dynsym_idx:
                    # Hidden global TLS symbol defined in this ET_DYN: sym=0 + module-relative TLS offset.
                    rela_dyn_entries.append(Elf64Rela(
                        r_offset=slot_vaddr,
                        r_info=ec.r_info(0, tpoff64_type),
                        r_addend=resolved_globals[name],
                    ))
                else:
                    rela_dyn_entries.append(Elf64Rela(
                        r_offset=slot_vaddr,
                        r_info=ec.r_info(dynsym_idx[name], tpoff64_type),
                        r_addend=0,
                    ))
            elif oi_k is not None:
                got_buf[slot_idx * 8:slot_idx * 8 + 8] = _PACK_I64(tpoff_for(resolved_locals[(oi_k, name)]))
            elif name in resolved_globals and name not in undef_dyn_set:
                got_buf[slot_idx * 8:slot_idx * 8 + 8] = _PACK_I64(tpoff_for(resolved_globals[name]))
            else:
                rela_dyn_entries.append(Elf64Rela(
                    r_offset=slot_vaddr,
                    r_info=ec.r_info(dynsym_idx[name], tpoff64_type),
                    r_addend=0,
                ))

        tls_gd_base_idx = tls_got_base_idx + len(tls_got_syms)
        for gi, tkey in enumerate(tls_gd_syms):
            oi_k, name = tkey
            mod_slot_idx = tls_gd_base_idx + gi * 2
            off_slot_idx = mod_slot_idx + 1
            mod_vaddr = base + got_off + mod_slot_idx * 8
            off_vaddr = base + got_off + off_slot_idx * 8
            tls_gd_vaddr_by_key[tkey] = mod_vaddr
            if oi_k is not None or (name in resolved_globals and name not in dynsym_idx):
                rela_dyn_entries.append(Elf64Rela(
                    r_offset=mod_vaddr,
                    r_info=ec.r_info(0, ec.R_X86_64_DTPMOD64),
                    r_addend=0,
                ))
                tls_off_val = resolved_locals[(oi_k, name)] if oi_k is not None else resolved_globals[name]
                got_buf[off_slot_idx * 8:off_slot_idx * 8 + 8] = _PACK_U64(tls_off_val)
            else:
                rela_dyn_entries.append(Elf64Rela(
                    r_offset=mod_vaddr,
                    r_info=ec.r_info(dynsym_idx[name], ec.R_X86_64_DTPMOD64),
                    r_addend=0,
                ))
                rela_dyn_entries.append(Elf64Rela(
                    r_offset=off_vaddr,
                    r_info=ec.r_info(dynsym_idx[name], ec.R_X86_64_DTPOFF64),
                    r_addend=0,
                ))

        if has_tls_ld_slot:
            ld_slot_idx = tls_gd_base_idx + 2 * len(tls_gd_syms)
            tls_ld_vaddr = base + got_off + ld_slot_idx * 8
            rela_dyn_entries.append(Elf64Rela(
                r_offset=tls_ld_vaddr,
                r_info=ec.r_info(0, ec.R_X86_64_DTPMOD64),
                r_addend=0,
            ))

        for sk, m_off, name, addend in dyn_data_abs_relocs:
            rela_dyn_entries.append(Elf64Rela(
                r_offset=sec_vaddr[sk] + m_off,
                r_info=ec.r_info(dynsym_idx[name], abs64_type),
                r_addend=addend,
            ))

        for oi, sk, m_off, r in rel_data_abs_relocs:
            sym_va = resolved_locals[(oi, r.symbol)] if (r.is_local_symbol and (oi, r.symbol) in resolved_locals) \
                else resolved_globals[r.symbol]
            rela_dyn_entries.append(Elf64Rela(
                r_offset=sec_vaddr[sk] + m_off,
                r_info=ec.r_info(0, rel_type),
                r_addend=sym_va + r.addend,
            ))

        plt_vaddr_by_sym: dict[str, int] = {}
        plt_buf = bytearray()
        got_plt_buf = bytearray(got_plt_size)
        rela_plt_entries: list[Elf64Rela] = []
        plt_stride = plt_entry_size(arch)
        for idx, name in enumerate(plt_syms):
            stub_va = base + plt_off + idx * plt_stride
            slot_va = base + got_plt_off + idx * 8
            plt_vaddr_by_sym[name] = stub_va
            plt_buf.extend(make_plt_stub(arch, stub_vaddr=stub_va, got_slot_vaddr=slot_va))
            rela_plt_entries.append(Elf64Rela(
                r_offset=slot_va,
                r_info=ec.r_info(dynsym_idx[name], jump_slot_type),
                r_addend=0,
            ))

        if len(rela_dyn_entries) != rela_dyn_count:
            raise LinkError(
                f'internal .rela.dyn size mismatch: expected {rela_dyn_count}, built {len(rela_dyn_entries)}',
            )

        # 9. Apply all static relocations to merged section buffers.
        applier = _make_reloc_applier(arch)
        for oi, sk, m_off, r in all_relocs:
            buf = merged_data[sk]
            field_va = sec_vaddr[sk] + m_off
            is_local_def = r.is_local_symbol and (oi, r.symbol) in resolved_locals
            tls_key = (oi, r.symbol) if is_local_def else (None, r.symbol)

            if _is_got_reloc(r.kind):
                self._apply_got_reloc(applier, buf, m_off, field_va, r, got_vaddr_by_sym[r.symbol])
                continue

            if _is_tls_ie_reloc(r.kind):
                self._apply_tls_ie_reloc(applier, buf, m_off, field_va, r, tls_got_vaddr_by_key[tls_key])
                continue

            if _is_tls_le_reloc(r.kind):
                if is_shared:
                    raise LinkError(
                        f'local-exec TLS relocation {r.kind} for {r.symbol!r} cannot be used in a shared library; '
                        f'compile with pic=True',
                    )
                tls_off = resolved_locals[(oi, r.symbol)] if is_local_def else resolved_globals[r.symbol]
                self._apply_tls_le_reloc(buf, m_off, r, tpoff_for(tls_off))
                continue

            if _is_tls_gd_reloc(r.kind):
                rmode = gd_relax.get((sk, m_off))
                if rmode == 'le':
                    tls_off = resolved_locals[(oi, r.symbol)] if is_local_def else resolved_globals[r.symbol]
                    # Relax 16-byte GD sequence -> `movq %fs:0, %rax; leaq tpoff(%rax), %rax`.
                    buf[m_off - 4:m_off + 12] = (
                        b'\x64\x48\x8b\x04\x25\x00\x00\x00\x00\x48\x8d\x80' + _PACK_I32(tpoff_for(tls_off))
                    )
                elif rmode == 'ie':
                    got_va = tls_got_vaddr_by_key[tls_key]
                    disp = got_va - (sec_vaddr[sk] + m_off + 12)
                    # Relax 16-byte GD sequence -> `movq %fs:0, %rax; addq disp(%rip), %rax`.
                    buf[m_off - 4:m_off + 12] = (
                        b'\x64\x48\x8b\x04\x25\x00\x00\x00\x00\x48\x03\x05' + _PACK_I32(disp)
                    )
                else:
                    applier.apply(
                        buf,
                        Relocation(m_off, Amd64RelocationKind.PC32, r.symbol, r.addend),
                        symbol_addr=tls_gd_vaddr_by_key[tls_key],
                        field_addr=field_va,
                    )
                continue

            if _is_tls_ld_reloc(r.kind):
                ld_seq_len = ld_relax.get((sk, m_off))
                if ld_seq_len is not None:
                    # Relax 12/13-byte LD sequence -> `data16* movq %fs:0, %rax`.
                    buf[m_off - 3:m_off - 3 + ld_seq_len] = (
                        (b'\x66' * (ld_seq_len - 9)) + b'\x64\x48\x8b\x04\x25\x00\x00\x00\x00'
                    )
                else:
                    applier.apply(
                        buf,
                        Relocation(m_off, Amd64RelocationKind.PC32, r.symbol, r.addend),
                        symbol_addr=tls_ld_vaddr,
                        field_addr=field_va,
                    )
                continue

            if _is_tls_dtpoff_reloc(r.kind):
                tls_off = resolved_locals[(oi, r.symbol)] if is_local_def else resolved_globals[r.symbol]
                val = (tpoff_for(tls_off) if all_ld_relaxed else tls_off) + r.addend
                if r.kind is Amd64RelocationKind.DTPOFF32:
                    buf[m_off:m_off + 4] = _PACK_I32(val)
                else:
                    buf[m_off:m_off + 8] = _PACK_I64(val)
                continue

            if is_shared and _is_abs64_reloc(r.kind):
                # Handled by .rela.dyn (R_*_RELATIVE or ABS64) at load time.
                continue

            if r.is_local_symbol and (oi, r.symbol) in resolved_locals:
                sym_va = resolved_locals[(oi, r.symbol)]
            elif r.symbol in resolved_globals:
                sym_va = resolved_globals[r.symbol]
            elif _is_plt_call_reloc(r.kind) and r.symbol in plt_vaddr_by_sym:
                sym_va = plt_vaddr_by_sym[r.symbol]
            elif r.symbol in undef_dyn_set and _is_abs64_reloc(r.kind):
                continue
            else:
                raise LinkError(f'cannot resolve relocation {r.kind} for {r.symbol!r}')

            applier.apply(
                buf,
                Relocation(m_off, r.kind, r.symbol, r.addend),
                symbol_addr=sym_va,
                field_addr=field_va,
            )

        # 10. Build .dynamic bytes.
        dyn_entries: list[Elf64Dyn] = []
        if is_dynamic:
            if soname_str_off is not None:
                dyn_entries.append(Elf64Dyn(ec.DT_SONAME, soname_str_off))
            for s_off in needed_str_offs:
                dyn_entries.append(Elf64Dyn(ec.DT_NEEDED, s_off))
            if runpath_str_off is not None:
                dyn_entries.append(Elf64Dyn(ec.DT_RUNPATH, runpath_str_off))
            dyn_entries.append(Elf64Dyn(ec.DT_HASH, base + hash_off))
            dyn_entries.append(Elf64Dyn(ec.DT_STRTAB, base + dynstr_off))
            dyn_entries.append(Elf64Dyn(ec.DT_SYMTAB, base + dynsym_off))
            dyn_entries.append(Elf64Dyn(ec.DT_STRSZ, len(dynstr_bytes)))
            dyn_entries.append(Elf64Dyn(ec.DT_SYMENT, SYM_SIZE))
            if rela_dyn_entries:
                dyn_entries.append(Elf64Dyn(ec.DT_RELA, base + rela_dyn_off))
                dyn_entries.append(Elf64Dyn(ec.DT_RELASZ, len(rela_dyn_entries) * RELA_SIZE))
                dyn_entries.append(Elf64Dyn(ec.DT_RELAENT, RELA_SIZE))
            if rela_plt_entries:
                dyn_entries.append(Elf64Dyn(ec.DT_PLTGOT, base + got_plt_off))
                dyn_entries.append(Elf64Dyn(ec.DT_PLTRELSZ, len(rela_plt_entries) * RELA_SIZE))
                dyn_entries.append(Elf64Dyn(ec.DT_PLTREL, ec.DT_RELA))
                dyn_entries.append(Elf64Dyn(ec.DT_JMPREL, base + rela_plt_off))
            if has_init_array:
                dyn_entries.append(Elf64Dyn(ec.DT_INIT_ARRAY, base + init_array_off))
                dyn_entries.append(Elf64Dyn(ec.DT_INIT_ARRAYSZ, len(merged_data[SectionKind.INIT_ARRAY])))
            if has_fini_array:
                dyn_entries.append(Elf64Dyn(ec.DT_FINI_ARRAY, base + fini_array_off))
                dyn_entries.append(Elf64Dyn(ec.DT_FINI_ARRAYSZ, len(merged_data[SectionKind.FINI_ARRAY])))
            if versym_bytes:
                dyn_entries.append(Elf64Dyn(ec.DT_VERSYM, base + versym_off))
            if verneed_bytes:
                dyn_entries.append(Elf64Dyn(ec.DT_VERNEED, base + verneed_off))
                dyn_entries.append(Elf64Dyn(ec.DT_VERNEEDNUM, verneed_num))
            dt_flags = ec.DF_BIND_NOW | (ec.DF_STATIC_TLS if (is_shared and tls_got_syms) else 0)
            dyn_entries.append(Elf64Dyn(ec.DT_FLAGS, dt_flags))
            dyn_entries.append(Elf64Dyn(ec.DT_FLAGS_1, ec.DF_1_NOW))
            dyn_entries.append(Elf64Dyn(ec.DT_NULL, 0))
        dynamic_bytes = b''.join(d.pack() for d in dyn_entries)

        # 11. Build section header table so we also know exact section indices for exported .dynsym symbols!
        shstr = StringTable()
        shdrs: list[Elf64SectionHeader] = [Elf64SectionHeader(0, ec.SHT_NULL)]
        sec_shndx: dict[SectionKind, int] = {}

        def add_sh(
                name: str,
                sh_type: int,
                flags: int,
                addr: int,
                off: int,
                size: int,
                *,
                align: int = 1,
                link: int = 0,
                info: int = 0,
                entsize: int = 0,
        ) -> int:
            idx = len(shdrs)
            shdrs.append(Elf64SectionHeader(
                sh_name=shstr.add(name),
                sh_type=sh_type,
                sh_flags=flags,
                sh_addr=addr,
                sh_offset=off,
                sh_size=size,
                sh_link=link,
                sh_info=info,
                sh_addralign=align,
                sh_entsize=entsize,
            ))
            return idx

        if has_interp:
            add_sh('.interp', ec.SHT_PROGBITS, ec.SHF_ALLOC, base + interp_off, interp_off, len(interp_bytes))
        if is_dynamic:
            # Reserve indices for .dynstr, .dynsym, .hash, .rela.dyn, .rela.plt, .plt cleanly.
            dynstr_sh = add_sh('.dynstr', ec.SHT_STRTAB, ec.SHF_ALLOC, base + dynstr_off, dynstr_off, len(dynstr_bytes))
            dynsym_sh = add_sh(
                '.dynsym', ec.SHT_DYNSYM, ec.SHF_ALLOC, base + dynsym_off, dynsym_off, dynsym_size,
                align=8, link=dynstr_sh, entsize=SYM_SIZE,
            )
            add_sh(
                '.hash', ec.SHT_HASH, ec.SHF_ALLOC, base + hash_off, hash_off, len(hash_bytes),
                align=4, link=dynsym_sh, entsize=4,
            )
            if versym_bytes:
                add_sh(
                    '.gnu.version', ec.SHT_GNU_VERSYM, ec.SHF_ALLOC, base + versym_off, versym_off,
                    len(versym_bytes), align=2, link=dynsym_sh, entsize=2,
                )
            if verneed_bytes:
                add_sh(
                    '.gnu.version_r', ec.SHT_GNU_VERNEED, ec.SHF_ALLOC, base + verneed_off, verneed_off,
                    len(verneed_bytes), align=4, link=dynstr_sh, info=verneed_num,
                )
            if rela_dyn_entries:
                add_sh(
                    '.rela.dyn', ec.SHT_RELA, ec.SHF_ALLOC, base + rela_dyn_off, rela_dyn_off,
                    len(rela_dyn_entries) * RELA_SIZE, align=8, link=dynsym_sh, entsize=RELA_SIZE,
                )
            if rela_plt_entries:
                add_sh(
                    '.rela.plt', ec.SHT_RELA, ec.SHF_ALLOC, base + rela_plt_off, rela_plt_off,
                    len(rela_plt_entries) * RELA_SIZE, align=8, link=dynsym_sh, entsize=RELA_SIZE,
                )
            if plt_buf:
                add_sh(
                    '.plt', ec.SHT_PROGBITS, ec.SHF_ALLOC | ec.SHF_EXECINSTR,
                    base + plt_off, plt_off, len(plt_buf), align=16,
                )
            add_sh(
                '.dynamic', ec.SHT_DYNAMIC, ec.SHF_ALLOC | ec.SHF_WRITE, base + dynamic_off, dynamic_off,
                len(dynamic_bytes), align=8, link=dynstr_sh, entsize=DYN_SIZE,
            )

        sec_shndx[SectionKind.TEXT] = add_sh(
            '.text', ec.SHT_PROGBITS, ec.SHF_ALLOC | ec.SHF_EXECINSTR,
            base + text_off, text_off, len(merged_data[SectionKind.TEXT]),
            align=max(16, merged_align[SectionKind.TEXT]),
        )
        if merged_data[SectionKind.RODATA]:
            rflags = ec.SHF_ALLOC | (ec.SHF_WRITE if rodata_needs_rw else 0)
            sec_shndx[SectionKind.RODATA] = add_sh(
                '.rodata', ec.SHT_PROGBITS, rflags, base + rodata_off, rodata_off,
                len(merged_data[SectionKind.RODATA]), align=max(8, merged_align[SectionKind.RODATA]),
            )
        if has_eh_frame:
            sec_shndx[SectionKind.EH_FRAME] = add_sh(
                '.eh_frame', ec.SHT_PROGBITS, ec.SHF_ALLOC, base + eh_frame_off, eh_frame_off,
                len(eh_frame_buf), align=8,
            )
            add_sh(
                '.eh_frame_hdr', ec.SHT_PROGBITS, ec.SHF_ALLOC, base + eh_frame_hdr_off, eh_frame_hdr_off,
                eh_frame_hdr_size, align=4,
            )
        if has_init_array:
            sec_shndx[SectionKind.INIT_ARRAY] = add_sh(
                '.init_array', ec.SHT_INIT_ARRAY, ec.SHF_ALLOC | ec.SHF_WRITE,
                base + init_array_off, init_array_off, len(merged_data[SectionKind.INIT_ARRAY]), align=8, entsize=8,
            )
        if has_fini_array:
            sec_shndx[SectionKind.FINI_ARRAY] = add_sh(
                '.fini_array', ec.SHT_FINI_ARRAY, ec.SHF_ALLOC | ec.SHF_WRITE,
                base + fini_array_off, fini_array_off, len(merged_data[SectionKind.FINI_ARRAY]), align=8, entsize=8,
            )
        if tdata_len > 0:
            sec_shndx[SectionKind.TDATA] = add_sh(
                '.tdata', ec.SHT_PROGBITS, ec.SHF_ALLOC | ec.SHF_WRITE | ec.SHF_TLS,
                base + tdata_off, tdata_off, tdata_len, align=tls_align,
            )
        if merged_tbss_size > 0:
            sec_shndx[SectionKind.TBSS] = add_sh(
                '.tbss', ec.SHT_NOBITS, ec.SHF_ALLOC | ec.SHF_WRITE | ec.SHF_TLS,
                base + tdata_off + tbss_tls_off, tdata_off + tdata_len, merged_tbss_size,
                align=max(1, merged_align[SectionKind.TBSS]),
            )
        if got_buf:
            add_sh('.got', ec.SHT_PROGBITS, ec.SHF_ALLOC | ec.SHF_WRITE, base + got_off, got_off, len(got_buf), align=8)
        if got_plt_buf:
            add_sh(
                '.got.plt', ec.SHT_PROGBITS, ec.SHF_ALLOC | ec.SHF_WRITE,
                base + got_plt_off, got_plt_off, len(got_plt_buf), align=8,
            )
        if merged_data[SectionKind.DATA]:
            sec_shndx[SectionKind.DATA] = add_sh(
                '.data', ec.SHT_PROGBITS, ec.SHF_ALLOC | ec.SHF_WRITE, base + data_off, data_off,
                len(merged_data[SectionKind.DATA]), align=max(8, merged_align[SectionKind.DATA]),
            )
        if merged_bss_size > 0:
            sec_shndx[SectionKind.BSS] = add_sh(
                '.bss', ec.SHT_NOBITS, ec.SHF_ALLOC | ec.SHF_WRITE, base + bss_off, rw_file_off + rw_filesz,
                merged_bss_size, align=max(8, merged_align[SectionKind.BSS]),
            )

        # Pack .dynsym with exact section indices & values!
        dynsym_entries: list[Elf64Symbol] = [Elf64Symbol(0, 0, 0, 0, 0, 0)]
        for name in undef_dyn_syms:
            dynsym_entries.append(Elf64Symbol(
                st_name=dynsym_str_offs[name],
                st_info=ec.st_info(ec.STB_GLOBAL, ec.STT_NOTYPE),
                st_other=0,
                st_shndx=ec.SHN_UNDEF,
                st_value=0,
                st_size=0,
            ))
        for name in exported_dyn_syms:
            sk, off, is_weak, is_func, sz = global_defs[name]
            bind = ec.STB_WEAK if is_weak else ec.STB_GLOBAL
            if sk in (SectionKind.TDATA, SectionKind.TBSS):
                stype = ec.STT_TLS
                sval = tls_offset_for(sk, off)
            else:
                stype = ec.STT_FUNC if is_func else ec.STT_OBJECT
                sval = sec_vaddr[sk] + off
            dynsym_entries.append(Elf64Symbol(
                st_name=dynsym_str_offs[name],
                st_info=ec.st_info(bind, stype),
                st_other=0,
                st_shndx=sec_shndx.get(sk, 1),
                st_value=sval,
                st_size=sz,
            ))
        dynsym_bytes = b''.join(s.pack() for s in dynsym_entries)

        # 12. Assemble final ELF64 file image!
        out = bytearray(rw_file_off + rw_filesz)

        phdrs: list[Elf64ProgramHeader] = []
        if has_interp:
            phdrs.append(Elf64ProgramHeader(
                ec.PT_PHDR, ec.PF_R, EHDR_SIZE, base + EHDR_SIZE, base + EHDR_SIZE,
                phnum * PHDR_SIZE, phnum * PHDR_SIZE, 8,
            ))
            phdrs.append(Elf64ProgramHeader(
                ec.PT_INTERP, ec.PF_R, interp_off, base + interp_off, base + interp_off,
                len(interp_bytes), len(interp_bytes), 1,
            ))
        phdrs.append(Elf64ProgramHeader(
            ec.PT_LOAD, ec.PF_R | ec.PF_X, 0, base, base, rx_filesz, rx_filesz, page,
        ))
        phdrs.append(Elf64ProgramHeader(
            ec.PT_LOAD, ec.PF_R | ec.PF_W, rw_file_off, rw_vaddr, rw_vaddr, rw_filesz, rw_memsz, page,
        ))
        if is_dynamic:
            phdrs.append(Elf64ProgramHeader(
                ec.PT_DYNAMIC, ec.PF_R | ec.PF_W, dynamic_off, base + dynamic_off, base + dynamic_off,
                len(dynamic_bytes), len(dynamic_bytes), 8,
            ))
        if has_tls:
            phdrs.append(Elf64ProgramHeader(
                ec.PT_TLS, ec.PF_R, tdata_off, base + tdata_off, base + tdata_off,
                tdata_len, tls_memsz, tls_align,
            ))
        if has_eh_frame:
            phdrs.append(Elf64ProgramHeader(
                ec.PT_GNU_EH_FRAME, ec.PF_R, eh_frame_hdr_off, base + eh_frame_hdr_off, base + eh_frame_hdr_off,
                eh_frame_hdr_size, eh_frame_hdr_size, 4,
            ))
        phdrs.append(Elf64ProgramHeader(ec.PT_GNU_STACK, ec.PF_R | ec.PF_W, 0, 0, 0, 0, 0, 16))

        phdr_blob = b''.join(p.pack() for p in phdrs)
        out[EHDR_SIZE:EHDR_SIZE + len(phdr_blob)] = phdr_blob

        if has_interp:
            out[interp_off:interp_off + len(interp_bytes)] = interp_bytes
        if is_dynamic:
            out[hash_off:hash_off + len(hash_bytes)] = hash_bytes
            out[dynsym_off:dynsym_off + len(dynsym_bytes)] = dynsym_bytes
            out[dynstr_off:dynstr_off + len(dynstr_bytes)] = dynstr_bytes
            if versym_bytes:
                out[versym_off:versym_off + len(versym_bytes)] = versym_bytes
            if verneed_bytes:
                out[verneed_off:verneed_off + len(verneed_bytes)] = verneed_bytes
            rela_dyn_blob = b''.join(r.pack() for r in rela_dyn_entries)
            out[rela_dyn_off:rela_dyn_off + len(rela_dyn_blob)] = rela_dyn_blob
            rela_plt_blob = b''.join(r.pack() for r in rela_plt_entries)
            out[rela_plt_off:rela_plt_off + len(rela_plt_blob)] = rela_plt_blob
            out[plt_off:plt_off + len(plt_buf)] = plt_buf
            out[dynamic_off:dynamic_off + len(dynamic_bytes)] = dynamic_bytes

        out[text_off:text_off + len(merged_data[SectionKind.TEXT])] = merged_data[SectionKind.TEXT]
        out[rodata_off:rodata_off + len(merged_data[SectionKind.RODATA])] = merged_data[SectionKind.RODATA]
        if has_eh_frame:
            # Relocate `.eh_frame` FDE pc_begin entries (PC32/PREL32/ABS64) and build `.eh_frame_hdr` search index!
            for oi, chunk_off, chunk_len, relocs in eh_chunks:
                for r in relocs:
                    if r.offset >= chunk_len:
                        continue
                    if r.is_local_symbol and (oi, r.symbol) in resolved_locals:
                        sym_va = resolved_locals[(oi, r.symbol)]
                    elif r.symbol in resolved_globals:
                        sym_va = resolved_globals[r.symbol]
                    else:
                        continue
                    pos = chunk_off + r.offset
                    field_va = base + eh_frame_off + pos
                    if _is_pcrel32_reloc(r.kind):
                        disp = (sym_va + r.addend) - field_va
                        eh_frame_buf[pos:pos + 4] = _PACK_I32(disp)
                    elif _is_abs64_reloc(r.kind):
                        eh_frame_buf[pos:pos + 8] = _PACK_U64((sym_va + r.addend) & 0xFFFFFFFFFFFFFFFF)
                    elif _is_abs32_reloc(r.kind):
                        eh_frame_buf[pos:pos + 4] = _PACK_U32((sym_va + r.addend) & 0xFFFFFFFF)
            fde_entries = parse_eh_frame_fdes(bytes(eh_frame_buf), base + eh_frame_off)
            eh_frame_hdr_bytes = encode_eh_frame_hdr(base + eh_frame_off, base + eh_frame_hdr_off, fde_entries)
            out[eh_frame_off:eh_frame_off + len(eh_frame_buf)] = eh_frame_buf
            out[eh_frame_hdr_off:eh_frame_hdr_off + len(eh_frame_hdr_bytes)] = eh_frame_hdr_bytes
        if has_init_array:
            out[init_array_off:init_array_off + len(merged_data[SectionKind.INIT_ARRAY])] = \
                merged_data[SectionKind.INIT_ARRAY]
        if has_fini_array:
            out[fini_array_off:fini_array_off + len(merged_data[SectionKind.FINI_ARRAY])] = \
                merged_data[SectionKind.FINI_ARRAY]
        if tdata_len > 0:
            out[tdata_off:tdata_off + tdata_len] = merged_data[SectionKind.TDATA]
        out[got_off:got_off + len(got_buf)] = got_buf
        out[got_plt_off:got_plt_off + len(got_plt_buf)] = got_plt_buf
        out[data_off:data_off + len(merged_data[SectionKind.DATA])] = merged_data[SectionKind.DATA]

        # Preserve & relocate DWARF `.debug_line`, `.debug_abbrev`, and `.debug_info` sections (non-ALLOC).
        debug_line_buf = bytearray()
        dbg_line_off_by_obj: dict[int, int] = {}
        for oi, obj in enumerate(objects):
            dsec = obj.sections.get(SectionKind.DEBUG_LINE)
            if dsec is None or not dsec.data:
                continue
            dbg_line_off_by_obj[oi] = len(debug_line_buf)
            chunk = bytearray(dsec.data)
            for r in dsec.relocs:
                if _is_abs64_reloc(r.kind):
                    if r.is_local_symbol and (oi, r.symbol) in resolved_locals:
                        sym_va = resolved_locals[(oi, r.symbol)]
                    elif r.symbol in resolved_globals:
                        sym_va = resolved_globals[r.symbol]
                    else:
                        continue
                    chunk[r.offset:r.offset + 8] = _PACK_U64((sym_va + r.addend) & 0xFFFFFFFFFFFFFFFF)
            debug_line_buf.extend(chunk)

        debug_abbrev_buf = bytearray()
        dbg_abbrev_off_by_obj: dict[int, int] = {}
        for oi, obj in enumerate(objects):
            asec = obj.sections.get(SectionKind.DEBUG_ABBREV)
            if asec is None or not asec.data:
                continue
            dbg_abbrev_off_by_obj[oi] = len(debug_abbrev_buf)
            debug_abbrev_buf.extend(asec.data)

        debug_info_buf = bytearray()
        for oi, obj in enumerate(objects):
            isec = obj.sections.get(SectionKind.DEBUG_INFO)
            if isec is None or not isec.data:
                continue
            chunk = bytearray(isec.data)
            for r in isec.relocs:
                if _is_abs64_reloc(r.kind):
                    if r.is_local_symbol and (oi, r.symbol) in resolved_locals:
                        sym_va = resolved_locals[(oi, r.symbol)]
                    elif r.symbol in resolved_globals:
                        sym_va = resolved_globals[r.symbol]
                    else:
                        continue
                    chunk[r.offset:r.offset + 8] = _PACK_U64((sym_va + r.addend) & 0xFFFFFFFFFFFFFFFF)
                elif _is_abs32_reloc(r.kind):
                    if r.symbol == '$section$DEBUG_LINE' or r.symbol.endswith('_.debug_line'):
                        sec_val = dbg_line_off_by_obj.get(oi, 0) + r.addend
                        chunk[r.offset:r.offset + 4] = _PACK_U32(sec_val & 0xFFFFFFFF)
                    elif r.symbol == '$section$DEBUG_ABBREV' or r.symbol.endswith('_.debug_abbrev'):
                        sec_val = dbg_abbrev_off_by_obj.get(oi, 0) + r.addend
                        chunk[r.offset:r.offset + 4] = _PACK_U32(sec_val & 0xFFFFFFFF)
            debug_info_buf.extend(chunk)

        if debug_line_buf:
            dbg_line_off = len(out)
            add_sh('.debug_line', ec.SHT_PROGBITS, 0, 0, dbg_line_off, len(debug_line_buf), align=1)
            out.extend(debug_line_buf)
        if debug_abbrev_buf:
            dbg_abbrev_off = len(out)
            add_sh('.debug_abbrev', ec.SHT_PROGBITS, 0, 0, dbg_abbrev_off, len(debug_abbrev_buf), align=1)
            out.extend(debug_abbrev_buf)
        if debug_info_buf:
            dbg_info_off = len(out)
            add_sh('.debug_info', ec.SHT_PROGBITS, 0, 0, dbg_info_off, len(debug_info_buf), align=1)
            out.extend(debug_info_buf)

        # Emit full `.symtab` + `.strtab` (non-ALLOC) so gdb, nm, objdump, and perf resolve ALL global & static syms!
        sym_strtab = StringTable()
        symtab_entries: list[Elf64Symbol] = [Elf64Symbol(0, 0, 0, 0, 0, 0)]
        # Local symbols MUST precede global/weak symbols (`sh_info = first_global_idx`).
        for oi, obj in enumerate(objects):
            for sym in obj.symbols:
                if sym.is_global or sym.is_common or sym.section is None:
                    continue
                if not sym.name or sym.name.startswith(('__sec_', '.L', '$section$')):
                    continue
                if sym.section not in sec_shndx or (oi, sym.name) not in resolved_locals:
                    continue
                sval = resolved_locals[(oi, sym.name)]
                if sym.section in (SectionKind.TDATA, SectionKind.TBSS):
                    stype = ec.STT_TLS
                else:
                    stype = ec.STT_FUNC if sym.is_func else ec.STT_OBJECT
                symtab_entries.append(Elf64Symbol(
                    st_name=sym_strtab.add(sym.name),
                    st_info=ec.st_info(ec.STB_LOCAL, stype),
                    st_other=0,
                    st_shndx=sec_shndx[sym.section],
                    st_value=sval,
                    st_size=sym.size,
                ))
        first_global_idx = len(symtab_entries)
        for name, (sk, off, is_weak, is_func, sz) in global_defs.items():
            if sk not in sec_shndx:
                continue
            bind = ec.STB_WEAK if is_weak else ec.STB_GLOBAL
            if sk in (SectionKind.TDATA, SectionKind.TBSS):
                stype = ec.STT_TLS
                sval = tls_offset_for(sk, off)
            else:
                stype = ec.STT_FUNC if is_func else ec.STT_OBJECT
                sval = sec_vaddr[sk] + off
            symtab_entries.append(Elf64Symbol(
                st_name=sym_strtab.add(name),
                st_info=ec.st_info(bind, stype),
                st_other=0,
                st_shndx=sec_shndx[sk],
                st_value=sval,
                st_size=sz,
            ))
        symtab_pad = (-len(out)) % 8
        if symtab_pad:
            out.extend(bytes(symtab_pad))
        symtab_bytes = b''.join(s.pack() for s in symtab_entries)
        strtab_bytes = sym_strtab.bytes()
        symtab_off = len(out)
        strtab_sh_idx = len(shdrs) + 1
        add_sh(
            '.symtab',
            ec.SHT_SYMTAB,
            0,
            0,
            symtab_off,
            len(symtab_bytes),
            align=8,
            link=strtab_sh_idx,
            info=first_global_idx,
            entsize=SYM_SIZE,
        )
        out.extend(symtab_bytes)
        strtab_off = len(out)
        add_sh('.strtab', ec.SHT_STRTAB, 0, 0, strtab_off, len(strtab_bytes), align=1)
        out.extend(strtab_bytes)

        shstrtab_off = len(out)
        shstr_idx = len(shdrs)
        shstr_name_off = shstr.add('.shstrtab')
        shstr_bytes = shstr.bytes()
        shdrs.append(Elf64SectionHeader(
            sh_name=shstr_name_off,
            sh_type=ec.SHT_STRTAB,
            sh_offset=shstrtab_off,
            sh_size=len(shstr_bytes),
            sh_addralign=1,
        ))
        out.extend(shstr_bytes)
        pad = (-len(out)) % 8
        if pad:
            out.extend(bytes(pad))
        shoff = len(out)
        for sh in shdrs:
            out.extend(sh.pack())

        e_machine = ec.EM_X86_64 if arch is Arch.AMD64 else ec.EM_AARCH64
        ehdr = Elf64Header(
            e_type=ec.ET_DYN if is_shared else ec.ET_EXEC,
            e_machine=e_machine,
            e_shoff=shoff,
            e_shnum=len(shdrs),
            e_shstrndx=shstr_idx,
            e_entry=entry_vaddr,
            e_phoff=EHDR_SIZE,
            e_phentsize=PHDR_SIZE,
            e_phnum=len(phdrs),
        )
        out[0:EHDR_SIZE] = ehdr.pack()

        return LinkOutput(
            data=bytes(out),
            entry_addr=entry_vaddr,
            needed_libraries=tuple(needed_sonames),
            defined_symbols=resolved_globals,
        )

    @staticmethod
    def _apply_got_reloc(
            applier: Linker,
            buf: bytearray,
            m_off: int,
            field_va: int,
            r: LinkReloc,
            got_va: int,
    ) -> None:
        if r.kind is Amd64RelocationKind.GOTPCREL:
            applier.apply(
                buf,
                Relocation(m_off, Amd64RelocationKind.PC32, r.symbol, r.addend),
                symbol_addr=got_va,
                field_addr=field_va,
            )
        elif r.kind is Arm64RelocationKind.GOT_PAGE21:
            applier.apply(
                buf,
                Relocation(m_off, Arm64RelocationKind.ADR_PAGE21, r.symbol, 0),
                symbol_addr=got_va,
                field_addr=field_va,
            )
        elif r.kind is Arm64RelocationKind.GOT_LO12:
            applier.apply(
                buf,
                Relocation(m_off, Arm64RelocationKind.LDST64_LO12, r.symbol, 0),
                symbol_addr=got_va,
                field_addr=field_va,
            )

    @staticmethod
    def _apply_tls_ie_reloc(
            applier: Linker,
            buf: bytearray,
            m_off: int,
            field_va: int,
            r: LinkReloc,
            got_va: int,
    ) -> None:
        if r.kind is Amd64RelocationKind.GOTTPOFF:
            applier.apply(
                buf,
                Relocation(m_off, Amd64RelocationKind.PC32, r.symbol, r.addend),
                symbol_addr=got_va,
                field_addr=field_va,
            )
        elif r.kind is Arm64RelocationKind.TLSIE_ADR_GOTTPREL_PAGE21:
            applier.apply(
                buf,
                Relocation(m_off, Arm64RelocationKind.ADR_PAGE21, r.symbol, 0),
                symbol_addr=got_va,
                field_addr=field_va,
            )
        elif r.kind is Arm64RelocationKind.TLSIE_LD64_GOTTPREL_LO12_NC:
            applier.apply(
                buf,
                Relocation(m_off, Arm64RelocationKind.LDST64_LO12, r.symbol, 0),
                symbol_addr=got_va,
                field_addr=field_va,
            )

    @staticmethod
    def _apply_tls_le_reloc(buf: bytearray, m_off: int, r: LinkReloc, tpoff: int) -> None:
        val = tpoff + r.addend
        if r.kind is Amd64RelocationKind.TPOFF32:
            buf[m_off:m_off + 4] = _PACK_I32(val)
        elif r.kind is Arm64RelocationKind.TLSLE_ADD_TPREL_HI12:
            word = _UNPACK_U32(buf, m_off)[0]
            imm12 = (val >> 12) & 0xFFF
            buf[m_off:m_off + 4] = _PACK_U32((word & 0xFFC003FF) | (imm12 << 10))
        elif r.kind is Arm64RelocationKind.TLSLE_ADD_TPREL_LO12_NC:
            word = _UNPACK_U32(buf, m_off)[0]
            imm12 = val & 0xFFF
            buf[m_off:m_off + 4] = _PACK_U32((word & 0xFFC003FF) | (imm12 << 10))
        else:
            raise LinkError(f'unsupported local-exec TLS relocation: {r.kind}')
