"""
ELF64 dynamic-linking helpers: SysV `.hash`, PLT stub synthesis (`amd64`/`arm64`), shared-library / GNU-ld-script
discovery, and selective fixpoint extraction of static `.a` archive members.
"""
import posixpath
import struct
import typing as ta

from paal.asm.arches import Arch
from paal.asm.objfmts.ar import AR_MAGIC
from paal.asm.objfmts.ar import read_ar_archive
from paal.asm.objfmts.elf import consts as ec
from paal.asm.objfmts.elf.structs import StringTable

from ..configs import LinkConfig
from ..errors import LinkError
from ..vfs import VirtualFs
from .elfread import LinkObject
from .elfread import SharedLibraryInfo
from .elfread import parse_gnu_ld_script_paths
from .elfread import read_elf_relocatable
from .elfread import read_elf_shared_library


##


_PACK_U16 = struct.Struct('<H').pack
_PACK_U32 = struct.Struct('<I').pack
_PACK_I32 = struct.Struct('<i').pack
_PACK_VERNEED = struct.Struct('<HHIII').pack
_PACK_VERNAUX = struct.Struct('<IHHII').pack


def elf_sysv_hash(name: str) -> int:
    h = 0
    for b in name.encode('utf-8'):
        h = ((h << 4) + b) & 0xFFFFFFFF
        g = h & 0xF0000000
        if g:
            h ^= g >> 24
        h &= ~g & 0xFFFFFFFF
    return h


def build_sysv_hash_table(sym_names: ta.Sequence[str]) -> bytes:
    """Build a classic SysV `.hash` section for `sym_names` (including index 0 null symbol)."""

    nchain = len(sym_names)
    nbucket = max(1, nchain)
    buckets = [0] * nbucket
    chains = [0] * nchain
    for idx in range(1, nchain):
        h = elf_sysv_hash(sym_names[idx]) % nbucket
        chains[idx] = buckets[h]
        buckets[h] = idx
    parts = [_PACK_U32(nbucket), _PACK_U32(nchain)]
    parts.extend(_PACK_U32(b) for b in buckets)
    parts.extend(_PACK_U32(c) for c in chains)
    return b''.join(parts)


def build_gnu_version_sections(
        dynsym_names: ta.Sequence[str],
        undef_sym_versions: ta.Mapping[str, tuple[str, str]],
        dynstr: StringTable,
) -> tuple[bytes, bytes, int]:
    """
    Build GNU ELF `.gnu.version` (`SHT_GNU_VERSYM`) and `.gnu.version_r` (`SHT_GNU_VERNEED`) tables so `ld.so`
    binds dynamic imports to each library's default `@@` symbol version (e.g., `pthread_cond_init@@GLIBC_2.3.2`).

    Returns `(versym_bytes, verneed_bytes, verneed_num)`. Adds needed version strings directly into `dynstr`.
    """

    by_soname: dict[str, list[str]] = {}
    for sname in dynsym_names[1:]:
        sv = undef_sym_versions.get(sname)
        if sv is None:
            continue
        soname, vname = sv
        vlist = by_soname.setdefault(soname, [])
        if vname not in vlist:
            vlist.append(vname)

    if not by_soname:
        return b'', b'', 0

    ver_index: dict[tuple[str, str], int] = {}
    next_idx = 2
    verneed_buf = bytearray()
    sonames = list(by_soname.keys())
    for si, soname in enumerate(sonames):
        vnames = by_soname[soname]
        soname_off = dynstr.add(soname)
        rec_size = 16 + len(vnames) * 16
        vn_next = rec_size if si + 1 < len(sonames) else 0
        verneed_buf.extend(_PACK_VERNEED(1, len(vnames), soname_off, 16, vn_next))
        for vi, vname in enumerate(vnames):
            vidx = next_idx
            next_idx += 1
            ver_index[(soname, vname)] = vidx
            vname_off = dynstr.add(vname)
            vna_next = 16 if vi + 1 < len(vnames) else 0
            verneed_buf.extend(_PACK_VERNAUX(elf_sysv_hash(vname), 0, vidx, vname_off, vna_next))

    versym_vals: list[int] = [ec.VER_NDX_LOCAL]
    for sname in dynsym_names[1:]:
        sv = undef_sym_versions.get(sname)
        if sv is not None and sv in ver_index:
            versym_vals.append(ver_index[sv])
        else:
            versym_vals.append(ec.VER_NDX_GLOBAL)
    versym_bytes = b''.join(_PACK_U16(v) for v in versym_vals)
    return versym_bytes, bytes(verneed_buf), len(sonames)


def plt_entry_size(arch: Arch) -> int:
    return 8 if arch is Arch.AMD64 else 16


def make_plt_stub(arch: Arch, *, stub_vaddr: int, got_slot_vaddr: int) -> bytes:
    if arch is Arch.AMD64:
        # `jmpq *disp32(%rip)` (6 bytes) + 2 bytes NOP padding (8-byte stride).
        disp = got_slot_vaddr - (stub_vaddr + 6)
        return b'\xff\x25' + _PACK_I32(disp) + b'\x66\x90'
    if arch is Arch.ARM64:
        # `adrp x16, page(got_slot); ldr x16, [x16, lo12(got_slot)]; br x16; nop` (16-byte stride).
        page_diff = (got_slot_vaddr >> 12) - (stub_vaddr >> 12)
        immlo = page_diff & 0x3
        immhi = (page_diff >> 2) & 0x7FFFF
        adrp = 0x90000010 | (immlo << 29) | (immhi << 5)
        lo12_scaled = (got_slot_vaddr & 0xFFF) >> 3
        ldr = 0xF9400210 | (lo12_scaled << 10)
        br = 0xD61F0200
        nop = 0xD503201F
        return _PACK_U32(adrp) + _PACK_U32(ldr) + _PACK_U32(br) + _PACK_U32(nop)
    raise LinkError(f'unsupported PLT arch: {arch}')


##
# Library discovery & selective fixpoint `.a` archive extraction.


def _find_library_paths(
        lib: str,
        lib_dirs: ta.Sequence[str],
        vfs: VirtualFs,
) -> list[str]:
    candidates = (
        [lib] if '/' in lib else [
            posixpath.join(d, fname)
            for d in lib_dirs
            for fname in (f'lib{lib}.so', f'lib{lib}.so.6', f'lib{lib}.so.1', f'lib{lib}.so.0', f'lib{lib}.a')
        ]
    )
    for path in candidates:
        if not vfs.is_file(path):
            continue
        raw = vfs.read_bytes(path)
        if raw.startswith((ec.ELFMAG, AR_MAGIC)):
            return [path]
        # Handle GNU ld linker script (e.g. /usr/lib/x86_64-linux-gnu/libc.so).
        text = raw.decode('utf-8', errors='replace')
        script_paths = parse_gnu_ld_script_paths(text)
        resolved = [
            p for p in script_paths
            if vfs.is_file(p) and vfs.read_bytes(p).startswith((ec.ELFMAG, AR_MAGIC))
        ]
        if resolved:
            return resolved
    return []


def resolve_libraries_and_archives(
        objects: list[LinkObject],
        archives: list[tuple[str, bytes]],
        config: LinkConfig,
        vfs: VirtualFs,
) -> tuple[list[LinkObject], list[SharedLibraryInfo]]:
    """
    Resolve `-l<lib>` entries into shared libraries (`ET_DYN`) and static `.a` archives, then selectively extract
    archive members to fixpoint to satisfy undefined global symbol references in `objects`.
    """

    shared_libs: list[SharedLibraryInfo] = []
    seen_paths: set[str] = set()
    all_archives = list(archives)

    for lib in config.libraries:
        found_paths = _find_library_paths(lib, config.library_dirs, vfs)
        if not found_paths:
            raise LinkError(f'could not find library -l{lib} in {list(config.library_dirs)!r}')
        for p in found_paths:
            if p in seen_paths:
                continue
            seen_paths.add(p)
            raw = vfs.read_bytes(p)
            if raw.startswith(AR_MAGIC):
                all_archives.append((p, raw))
            elif raw.startswith(ec.ELFMAG):
                shared_libs.append(read_elf_shared_library(p, raw))

    # Expose the dynamic linker (e.g. ld-linux-x86-64.so.2) as a fallback provider for runtime helpers like
    # `__tls_get_addr`; `ElfLinker` only emits `DT_NEEDED` if a symbol from it is actually referenced.
    dyn_ld = config.effective_dynamic_linker
    if dyn_ld and dyn_ld not in seen_paths and vfs.is_file(dyn_ld):
        raw = vfs.read_bytes(dyn_ld)
        if raw.startswith(ec.ELFMAG):
            seen_paths.add(dyn_ld)
            shared_libs.append(read_elf_shared_library(dyn_ld, raw))

    if not all_archives:
        return objects, shared_libs

    # Pre-parse archive members once and index the global symbols each member defines.
    archive_members: list[tuple[LinkObject, frozenset[str]]] = []
    for ar_name, ar_bytes in all_archives:
        for mname, mbytes in read_ar_archive(ar_bytes):
            if not mbytes.startswith(ec.ELFMAG):
                continue
            obj = read_elf_relocatable(f'{ar_name}({mname})', mbytes)
            defs = frozenset(s.name for s in obj.symbols if s.is_global or s.is_common)
            archive_members.append((obj, defs))

    # Selective fixpoint extraction: pull in only archive members satisfying currently-undefined symbols.
    out_objects = list(objects)
    used_member = [False] * len(archive_members)

    defined: set[str] = set()
    needed: set[str] = set()

    def scan_object(obj: LinkObject) -> None:
        local_names = {s.name for s in obj.symbols if not s.is_global and not s.is_common}
        for s in obj.symbols:
            if s.is_global or s.is_common:
                defined.add(s.name)
        for sec in obj.sections.values():
            for r in sec.relocs:
                if not r.is_local_symbol and r.symbol not in local_names and r.symbol not in obj.weak_undef_symbols:
                    needed.add(r.symbol)

    for obj in out_objects:
        scan_object(obj)

    changed = True
    while changed:
        changed = False
        undef = needed - defined
        if not undef:
            break
        for idx, (mobj, mdefs) in enumerate(archive_members):
            if used_member[idx]:
                continue
            if undef & mdefs:
                used_member[idx] = True
                out_objects.append(mobj)
                scan_object(mobj)
                undef = needed - defined
                changed = True

    return out_objects, shared_libs
