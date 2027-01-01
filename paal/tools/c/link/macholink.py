"""
Pure-Python Mach-O 64-bit executable (`MH_EXECUTE`) and dylib (`MH_DYLIB`) linker for Darwin `arm64` & `amd64`.

Synthesizes standard macOS segments (`__PAGEZERO`, `__TEXT`, `__DATA`, `__LINKEDIT`), load commands (`LC_MAIN` /
`LC_ID_DYLIB`, `LC_LOAD_DYLINKER`, `LC_UUID`, `LC_LOAD_DYLIB`, `LC_BUILD_VERSION`, `LC_DYLD_CHAINED_FIXUPS`,
`LC_DYLD_EXPORTS_TRIE`, `LC_SYMTAB`, `LC_DYSYMTAB`, `LC_CODE_SIGNATURE`), `__stubs` / `__got` for external dylib
imports, chained bind/rebase fixups, and an ad-hoc SHA-256 `LC_CODE_SIGNATURE` SuperBlob hashing every 4 KiB code page
(required by macOS arm64).
"""
import hashlib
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
from ....asm.objfmts.macho import consts as mc
from ....asm.objfmts.macho.structs import HEADER_SIZE
from ....asm.objfmts.macho.structs import BuildVersionCommand
from ....asm.objfmts.macho.structs import DylibCommand
from ....asm.objfmts.macho.structs import DylinkerCommand
from ....asm.objfmts.macho.structs import DysymtabCommand
from ....asm.objfmts.macho.structs import EntryPointCommand
from ....asm.objfmts.macho.structs import LinkeditDataCommand
from ....asm.objfmts.macho.structs import MachHeader
from ....asm.objfmts.macho.structs import Nlist64
from ....asm.objfmts.macho.structs import RpathCommand
from ....asm.objfmts.macho.structs import Section64
from ....asm.objfmts.macho.structs import SegmentCommand64
from ....asm.objfmts.macho.structs import SymtabCommand
from ....asm.objfmts.macho.targets import macho_target
from ....asm.objfmts.macho.writing import MachoWriter
from ....asm.relocations import Relocation
from ....asm.sections import SectionKind
from ..configs import LinkConfig
from ..configs import OutputKind
from ..errors import LinkError
from ..vfs import VirtualFs
from .elfdyn import make_plt_stub
from .elfdyn import plt_entry_size
from .elfread import LinkObject
from .elfread import LinkReloc
from .elfread import link_object_from_module
from .elfread import merge_priority_array_section
from .interfaces import LinkInput
from .interfaces import LinkOutput
from .interfaces import ObjectLinker
from .machoread import extract_macho_archives
from .machoread import read_macho_relocatable


##


_PACK_U32 = struct.Struct('<I').pack
_PACK_U64 = struct.Struct('<Q').pack

# LC_UUID load command (required by modern macOS dyld).
_LC_UUID = 0x1B
_UUID_CMD = struct.Struct('<II16s')

# Apple chained-fixups binary headers (dyld_chained_fixups_header, starts_in_image, starts_in_segment, import).
_CF_HEADER = struct.Struct('<7I')
_CF_SEG = struct.Struct('<IHHQIH')
_DYLD_CHAINED_PTR_64_OFFSET = 6
_DYLD_CHAINED_IMPORT = 1

# Apple CodeSignature SuperBlob / CodeDirectory (big-endian!).
_CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0
_CSMAGIC_CODEDIRECTORY = 0xFADE0C02
_CSSLOT_CODEDIRECTORY = 0
_CS_ADHOC = 0x00000002
_CS_LINKER_SIGNED = 0x00020000
_CS_HASHTYPE_SHA256 = 2


def _log2_align(alignment: int) -> int:
    return max(0, (alignment - 1).bit_length()) if alignment > 1 else 0


def _is_got_reloc(kind: RelocationKind) -> bool:
    return kind in (
        Amd64RelocationKind.GOTPCREL,
        Amd64RelocationKind.TLVP,
        Arm64RelocationKind.GOT_PAGE21,
        Arm64RelocationKind.GOT_LO12,
        Arm64RelocationKind.TLVP_LOAD_PAGE21,
        Arm64RelocationKind.TLVP_LOAD_PAGEOFF12,
    )


def _is_call_reloc(kind: RelocationKind) -> bool:
    return kind in (
        Amd64RelocationKind.PLT32,
        Arm64RelocationKind.CALL26,
        Arm64RelocationKind.JUMP26,
    )


def _is_abs64(kind: RelocationKind) -> bool:
    return kind in (Amd64RelocationKind.ABS64, Arm64RelocationKind.ABS64)


def _encode_uleb128(v: int) -> bytes:
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _build_chained_fixups(
        *,
        imports: ta.Sequence[str],
        data_seg_vm_off: int,
        data_page_size: int,
        data_fixups: ta.Sequence[tuple[int, int]],  # (offset_in_data_seg, raw_u64_encoded_chain_entry)
        n_segments: int,
        data_seg_index: int,
) -> tuple[bytes, dict[int, int]]:
    """
    Build a `dyld_chained_fixups` payload (`DYLD_CHAINED_PTR_64_OFFSET`) and return `(blob, patch_map)` where
    `patch_map[offset_in_data_seg]` is the final 64-bit chained-pointer word to write into `__DATA`.
    """

    # Group fixups by page inside __DATA so each page forms a valid `next`-linked chain.
    by_page: dict[int, list[tuple[int, int]]] = {}
    for off, raw in sorted(data_fixups):
        by_page.setdefault(off // data_page_size, []).append((off, raw))

    patch_map: dict[int, int] = {}
    max_page = max(by_page) + 1 if by_page else 0
    page_starts: list[int] = [0xFFFF] * max_page
    for pg, entries in by_page.items():
        if entries[0][0] % 4 != 0:
            raise LinkError(f'Mach-O chained fixup at __DATA+{entries[0][0]:#x} is not 4-byte aligned')
        page_starts[pg] = entries[0][0] % data_page_size
        for idx, (off, raw) in enumerate(entries):
            if idx + 1 < len(entries):
                diff = entries[idx + 1][0] - off
                if diff % 4 != 0:
                    raise LinkError(f'Mach-O chained fixup at __DATA+{entries[idx + 1][0]:#x} is not 4-byte aligned')
                delta = diff // 4
            else:
                delta = 0
            # `next` occupies bits 51..62 (12 bits) in both DYLD_CHAINED_PTR_64_BIND and REBASE.
            patch_map[off] = raw | ((delta & 0xFFF) << 51)

    # Build starts_in_image + starts_in_segment for __DATA.
    seg_info = bytearray()
    if page_starts:
        seg_size = align_up(_CF_SEG.size + len(page_starts) * 2, 4)
        seg_info.extend(_CF_SEG.pack(
            seg_size,
            data_page_size,
            _DYLD_CHAINED_PTR_64_OFFSET,
            data_seg_vm_off,
            0,
            len(page_starts),
        ))
        for ps in page_starts:
            seg_info.extend(struct.pack('<H', ps))
        seg_info.extend(bytes(seg_size - len(seg_info)))

    starts_hdr_size = align_up(4 + n_segments * 4, 8)
    starts_in_image = bytearray(struct.pack('<I', n_segments))
    for i in range(n_segments):
        starts_in_image.extend(struct.pack('<I', starts_hdr_size if (i == data_seg_index and seg_info) else 0))
    starts_in_image.extend(bytes(starts_hdr_size - len(starts_in_image)))
    starts_in_image.extend(seg_info)

    # Build imports table (lib_ordinal = 1 -> libSystem.B.dylib, name_offset into symbols_pool).
    sym_pool = bytearray(b'\x00')
    imp_words = bytearray()
    for name in imports:
        name_off = len(sym_pool)
        sym_pool.extend(name.encode('utf-8') + b'\x00')
        # dyld_chained_import: lib_ordinal(8) | weak_import(1) | name_offset(23)
        word = (1 & 0xFF) | ((name_off & 0x7FFFFF) << 9)
        imp_words.extend(struct.pack('<I', word))

    starts_off = align_up(_CF_HEADER.size, 8)
    imports_off = align_up(starts_off + len(starts_in_image), 4)
    symbols_off = imports_off + len(imp_words)

    hdr = _CF_HEADER.pack(
        0,  # fixups_version
        starts_off,
        imports_off,
        symbols_off,
        len(imports),
        _DYLD_CHAINED_IMPORT,
        0,  # symbols_format (uncompressed)
    )
    out = bytearray(hdr)
    out.extend(bytes(starts_off - len(out)))
    out.extend(starts_in_image)
    out.extend(bytes(imports_off - len(out)))
    out.extend(imp_words)
    out.extend(sym_pool)
    out.extend(bytes((-len(out)) % 8))
    return bytes(out), patch_map


class _TrieNode:
    __slots__ = ('children', 'offset')

    def __init__(self) -> None:
        super().__init__()
        self.offset: int | None = None
        self.children: dict[bytes, _TrieNode] = {}


def _compress_trie(node: _TrieNode) -> None:
    new_children: dict[bytes, _TrieNode] = {}
    for edge, child in node.children.items():
        _compress_trie(child)
        cur_edge = edge
        cur_node = child
        while cur_node.offset is None and len(cur_node.children) == 1:
            sub_edge, sub_node = next(iter(cur_node.children.items()))
            cur_edge += sub_edge
            cur_node = sub_node
        new_children[cur_edge] = cur_node
    node.children = new_children


def _build_exports_trie(exports: ta.Sequence[tuple[str, int]]) -> bytes:
    """Build a prefix-compressed dyld exports radix trie (handles any number of exported symbols)."""

    if not exports:
        return bytes(8)

    root = _TrieNode()
    for name, offset in exports:
        cur = root
        for b in name.encode('utf-8'):
            key = bytes((b,))
            nxt = cur.children.get(key)
            if nxt is None:
                nxt = _TrieNode()
                cur.children[key] = nxt
            cur = nxt
        cur.offset = offset
    _compress_trie(root)

    # Flatten nodes in pre-order (root at index 0) with sorted edges.
    nodes: list[_TrieNode] = []
    node_idx: dict[int, int] = {}
    stack: list[_TrieNode] = [root]
    while stack:
        n = stack.pop()
        node_idx[id(n)] = len(nodes)
        nodes.append(n)
        for _, ch in sorted(n.children.items(), reverse=True):
            stack.append(ch)

    # Precompute terminal payloads and sorted edge lists.
    terminals: list[bytes] = []
    edges_list: list[list[tuple[bytes, int]]] = []
    for n in nodes:
        if n.offset is not None:
            payload = _encode_uleb128(0) + _encode_uleb128(n.offset)
            terminals.append(_encode_uleb128(len(payload)) + payload)
        else:
            terminals.append(b'\x00')
        edges_list.append([(e, node_idx[id(ch)]) for e, ch in sorted(n.children.items())])

    # Iterate node offsets to fixpoint as ULEB128 child offsets converge monotonically.
    offsets = [0] * len(nodes)
    for _ in range(16):
        new_offsets = [0] * len(nodes)
        cur_off = 0
        for i in range(len(nodes)):
            new_offsets[i] = cur_off
            cur_off += len(terminals[i]) + 1
            for e, ch_i in edges_list[i]:
                cur_off += len(e) + 1 + len(_encode_uleb128(offsets[ch_i]))
        if new_offsets == offsets:
            break
        offsets = new_offsets

    out = bytearray()
    for i in range(len(nodes)):
        out.extend(terminals[i])
        edges = edges_list[i]
        out.append(len(edges))
        for e, ch_i in edges:
            out.extend(e)
            out.append(0)
            out.extend(_encode_uleb128(offsets[ch_i]))
    out.extend(bytes((-len(out)) % 8))
    return bytes(out)


def _pack_uuid_command(parts: ta.Sequence[bytes | bytearray]) -> bytes:
    """Build a deterministic RFC-4122 `LC_UUID` load command hashed from the linked image payloads."""

    h = hashlib.sha256()
    for p in parts:
        h.update(p)
    raw = bytearray(h.digest()[:16])
    raw[6] = (raw[6] & 0x0F) | 0x50
    raw[8] = (raw[8] & 0x3F) | 0x80
    return _UUID_CMD.pack(_LC_UUID, _UUID_CMD.size, bytes(raw))


def _build_adhoc_codesign(
        image_prefix: bytes,
        *,
        identifier: str,
        text_size: int,
        is_main: bool = True,
) -> bytes:
    """Build an Apple ad-hoc linker-signed SHA-256 `LC_CODE_SIGNATURE` SuperBlob hashing every 4 KiB page."""

    page_size = 4096
    code_limit = len(image_prefix)
    n_code_slots = (code_limit + page_size - 1) // page_size
    ident_b = identifier.encode('utf-8') + b'\x00'

    # CodeDirectory header (version 0x20400, 88 bytes with execSeg fields).
    cd_hdr_size = 88
    ident_off = cd_hdr_size
    hash_off = ident_off + len(ident_b)
    hashes = bytearray()
    for p in range(n_code_slots):
        chunk = image_prefix[p * page_size:(p + 1) * page_size]
        hashes.extend(hashlib.sha256(chunk).digest())
    cd_len = hash_off + len(hashes)

    # Exact Apple CS_CodeDirectory (88 bytes = 9*4 + 4*1 + 4*4 + 4*8 = 88 bytes):
    # magic(4), length(4), version(4), flags(4), hashOffset(4), identOffset(4), nSpecialSlots(4), nCodeSlots(4),
    # codeLimit(4), hashSize(1), hashType(1), platform(1), pageSize(1), spare2(4), scatterOffset(4), teamOffset(4),
    # spare3(4), codeLimit64(8), execSegBase(8), execSegLimit(8), execSegFlags(8)
    cd_hdr = struct.pack(
        '>9I4B4I4Q',
        _CSMAGIC_CODEDIRECTORY,
        cd_len,
        0x00020400,
        _CS_ADHOC | _CS_LINKER_SIGNED,
        hash_off,
        ident_off,
        0,
        n_code_slots,
        code_limit,
        32,
        _CS_HASHTYPE_SHA256,
        0,
        12,
        0,
        0,
        0,
        0,
        0,
        0,
        text_size,
        1 if is_main else 0,
    )
    cd_blob = cd_hdr + ident_b + bytes(hashes)

    # SuperBlob: magic(4) + total_len(4) + count(4) + BlobIndex(type(4), offset(4)) = 20 bytes header.
    sb_hdr_size = 20
    total_len = align_up(sb_hdr_size + len(cd_blob), 16)
    sb = struct.pack('>5I', _CSMAGIC_EMBEDDED_SIGNATURE, total_len, 1, _CSSLOT_CODEDIRECTORY, sb_hdr_size)
    return sb + cd_blob + bytes(total_len - sb_hdr_size - len(cd_blob))


class MachoLinker(ObjectLinker):
    """Pure-Python Mach-O 64-bit `MH_EXECUTE` / `MH_DYLIB` / `.a` linker for Darwin `arm64` & `amd64`."""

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
            writer = MachoWriter(arch)
            members: list[tuple[str, bytes]] = []
            sym_index: list[tuple[str, int]] = []
            for idx, inp in enumerate(inputs):
                name = (inp.name.rsplit('/', 1)[-1].rsplit('.', 1)[0] or f'obj{idx}') + '.o'
                if inp.asm_module is not None:
                    raw = writer.write(inp.asm_module)
                    obj = link_object_from_module(name, arch, inp.asm_module)
                elif inp.raw_bytes is not None:
                    raw = inp.raw_bytes
                    obj = read_macho_relocatable(name, raw)
                else:
                    raise LinkError(f'Mach-O archive input {inp.name!r} has no content')
                mem_idx = len(members)
                members.append((name, raw))
                for sym in obj.symbols:
                    if sym.is_global:
                        sym_index.append((sym.name, mem_idx))
            return LinkOutput(
                data=write_ar_archive(members, symbol_index=sym_index, bsd_symbol_index=True),
                entry_addr=0,
            )

        objects: list[LinkObject] = []
        archives: list[tuple[str, bytes]] = []
        for inp in inputs:
            if inp.asm_module is not None:
                objects.append(link_object_from_module(inp.name, arch, inp.asm_module))
            elif inp.raw_bytes is not None:
                if inp.raw_bytes.startswith(AR_MAGIC):
                    archives.append((inp.name, inp.raw_bytes))
                else:
                    objects.append(read_macho_relocatable(inp.name, inp.raw_bytes))
            else:
                raise LinkError(f'Mach-O link input {inp.name!r} has neither asm_module nor raw_bytes')

        for obj_path in config.extra_objects:
            if not vfs.is_file(obj_path):
                raise LinkError(f'extra object file not found: {obj_path!r}')
            raw = vfs.read_bytes(obj_path)
            if raw.startswith(AR_MAGIC):
                archives.append((obj_path, raw))
            else:
                objects.append(read_macho_relocatable(obj_path, raw))

        objects = extract_macho_archives(objects, archives, config, vfs)
        return self._link_objects(objects, config, arch, is_dylib=(config.output_kind is OutputKind.SHARED_LIB))

    def _link_objects(  # noqa: C901, PLR0912, PLR0915
            self,
            objects: ta.Sequence[LinkObject],
            config: LinkConfig,
            arch: Arch,
            *,
            is_dylib: bool,
    ) -> LinkOutput:
        mt = macho_target(arch)
        page = config.target.page_size  # 16384 for arm64, 4096 for amd64
        text_base = 0 if is_dylib else 0x100000000

        # 1. Merge sections (including Darwin TLV sections __thread_vars, __thread_data, __thread_bss).
        merged_data: dict[SectionKind, bytearray] = {
            SectionKind.TEXT: bytearray(),
            SectionKind.RODATA: bytearray(),
            SectionKind.DATA: bytearray(),
            SectionKind.INIT_ARRAY: bytearray(),
            SectionKind.FINI_ARRAY: bytearray(),
            SectionKind.TLV_VARS: bytearray(),
            SectionKind.TDATA: bytearray(),
        }
        merged_bss_size = 0
        merged_tbss_size = 0
        merged_align: dict[SectionKind, int] = {k: 1 for k in (*merged_data, SectionKind.BSS, SectionKind.TBSS)}
        obj_sec_off: dict[tuple[int, SectionKind], int] = {}

        for oi, obj in enumerate(objects):
            for sk in (*merged_data, SectionKind.BSS, SectionKind.TBSS):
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

        # 2. Symbol resolution (strong global > weak global > merged COMMON; isolated per-object locals).
        global_defs: dict[str, tuple[SectionKind, int, bool]] = {}
        common_defs: dict[str, tuple[int, int]] = {}
        local_defs: dict[tuple[int, str], tuple[SectionKind, int]] = {}
        hidden_global_syms: set[str] = set()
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
                        global_defs[sym.name] = (sym.section, sec_off, sym.is_weak)
                    elif not sym.is_weak and not existing[2]:
                        raise LinkError(f'duplicate Mach-O global symbol: {sym.name!r}')
                else:
                    local_defs[(oi, sym.name)] = (sym.section, sec_off)

        for cname, (csize, calign) in common_defs.items():
            if cname in global_defs:
                continue
            merged_align[SectionKind.BSS] = max(merged_align[SectionKind.BSS], calign)
            off = align_up(merged_bss_size, calign)
            global_defs[cname] = (SectionKind.BSS, off, False)
            merged_bss_size = off + csize

        # 3. Classify external imports (bound via __got + __stubs + chained fixups).
        all_relocs: list[tuple[int, SectionKind, int, LinkReloc]] = []
        imports: list[str] = []
        import_idx: dict[str, int] = {}
        stub_syms: list[str] = []
        stub_set: set[str] = set()
        got_keys: list[tuple[int, str]] = []
        got_key_set: set[tuple[int, str]] = set()

        def register_import(name: str) -> int:
            if name not in import_idx:
                import_idx[name] = len(imports)
                imports.append(name)
            return import_idx[name]

        def register_got(key: tuple[int, str]) -> None:
            if key not in got_key_set:
                got_key_set.add(key)
                got_keys.append(key)

        for oi, obj in enumerate(objects):
            for sk in merged_data:
                sec = obj.sections.get(sk)
                if sec is None:
                    continue
                for r in sec.relocs:
                    all_relocs.append((oi, sk, map_sec_off(oi, sk, r.offset), r))
                    is_local_def = (
                        (r.is_local_symbol and (oi, r.symbol) in local_defs) or
                        (not r.is_local_symbol and r.symbol in global_defs)
                    )
                    if not is_local_def:
                        register_import(r.symbol)
                        if _is_call_reloc(r.kind):
                            if r.symbol not in stub_set:
                                stub_set.add(r.symbol)
                                stub_syms.append(r.symbol)
                            register_got((-1, r.symbol))
                        elif _is_got_reloc(r.kind):
                            register_got((-1, r.symbol))
                    elif _is_got_reloc(r.kind):
                        is_loc = r.is_local_symbol and (oi, r.symbol) in local_defs
                        register_got((oi, r.symbol) if is_loc else (-1, r.symbol))

        # 4. Determine entry point (for MH_EXECUTE: Mach-O calls `_main` directly via LC_MAIN!).
        main_sym = '_' + config.main_symbol.lstrip('_')
        if not is_dylib and main_sym not in global_defs:
            raise LinkError(f'Mach-O executable missing entry function {main_sym!r}')

        # 5. Compute load commands header size so __text starts safely past headers.
        has_stubs = bool(stub_syms)
        has_rodata = bool(merged_data[SectionKind.RODATA])
        # Relocatable const data (containing ABS64 pointers, e.g. const string/method tables) must live in writable
        # __DATA,__const so dyld can apply chained rebase/bind fixups under ASLR; pure const data stays in __TEXT.
        rodata_in_data = has_rodata and any(
            _is_abs64(r.kind) for _, sk, _, r in all_relocs if sk is SectionKind.RODATA
        )
        has_rodata_in_text = has_rodata and not rodata_in_data
        has_rodata_in_data = has_rodata and rodata_in_data
        has_got = bool(got_keys)
        has_data = bool(merged_data[SectionKind.DATA])
        has_init = bool(merged_data[SectionKind.INIT_ARRAY])
        has_fini = bool(merged_data[SectionKind.FINI_ARRAY])
        has_tlv_vars = bool(merged_data[SectionKind.TLV_VARS])
        has_tdata = bool(merged_data[SectionKind.TDATA])
        has_tbss = merged_tbss_size > 0
        has_bss = merged_bss_size > 0

        text_nsects = 1 + int(has_stubs) + int(has_rodata_in_text)
        data_nsects = (
            int(has_got) + int(has_rodata_in_data) + int(has_data) + int(has_init) + int(has_fini)
            + int(has_tlv_vars) + int(has_tdata) + int(has_tbss) + int(has_bss)
        )

        dylinker_cmd = DylinkerCommand('/usr/lib/dyld') if not is_dylib else None
        id_dylib_cmd = DylibCommand(config.soname or 'libout.dylib', cmd=mc.LC_ID_DYLIB) if is_dylib else None
        libsystem_cmd = DylibCommand('/usr/lib/libSystem.B.dylib', cmd=mc.LC_LOAD_DYLIB)
        rpath_cmds = [RpathCommand(p) for p in config.runtime_library_dirs]
        build_ver_cmd = BuildVersionCommand(mc.PLATFORM_MACOS, (12 << 16), (12 << 16))

        # Precompute total load-command bytes to lay out __TEXT cleanly.
        cmds_size = 0
        if not is_dylib:
            cmds_size += SegmentCommand64(0, segname='__PAGEZERO').cmdsize
        cmds_size += SegmentCommand64(text_nsects, segname='__TEXT').cmdsize
        if data_nsects > 0:
            cmds_size += SegmentCommand64(data_nsects, segname='__DATA').cmdsize
        cmds_size += SegmentCommand64(0, segname='__LINKEDIT').cmdsize
        cmds_size += LinkeditDataCommand(mc.LC_DYLD_CHAINED_FIXUPS, 0, 0).cmdsize
        cmds_size += LinkeditDataCommand(mc.LC_DYLD_EXPORTS_TRIE, 0, 0).cmdsize
        cmds_size += 24 + 80  # LC_SYMTAB + LC_DYSYMTAB
        if dylinker_cmd is not None:
            cmds_size += dylinker_cmd.cmdsize
        if id_dylib_cmd is not None:
            cmds_size += id_dylib_cmd.cmdsize
        cmds_size += _UUID_CMD.size
        cmds_size += len(build_ver_cmd.pack())
        if not is_dylib:
            cmds_size += EntryPointCommand(0).cmdsize
        cmds_size += libsystem_cmd.cmdsize
        for rc in rpath_cmds:
            cmds_size += rc.cmdsize
        cmds_size += LinkeditDataCommand(mc.LC_CODE_SIGNATURE, 0, 0).cmdsize

        # 6. Lay out __TEXT and __DATA segments on `page` boundaries!
        text_cursor = align_up(HEADER_SIZE + cmds_size, max(16, merged_align[SectionKind.TEXT]))
        text_off = text_cursor
        text_cursor += len(merged_data[SectionKind.TEXT])

        stubs_stride = plt_entry_size(arch)
        stubs_off = 0
        stubs_size = len(stub_syms) * stubs_stride
        if has_stubs:
            text_cursor = align_up(text_cursor, 16)
            stubs_off = text_cursor
            text_cursor += stubs_size

        rodata_off = 0
        if has_rodata_in_text:
            text_cursor = align_up(text_cursor, max(8, merged_align[SectionKind.RODATA]))
            rodata_off = text_cursor
            text_cursor += len(merged_data[SectionKind.RODATA])

        text_seg_size = align_up(text_cursor, page)

        data_file_off = text_seg_size
        data_vmaddr = text_base + data_file_off
        dcur = 0  # offset relative to __DATA segment start

        got_doff = 0
        got_size = len(got_keys) * 8
        if has_got:
            dcur = align_up(dcur, 8)
            got_doff = dcur
            dcur += got_size

        rodata_doff = 0
        if has_rodata_in_data:
            dcur = align_up(dcur, max(8, merged_align[SectionKind.RODATA]))
            rodata_doff = dcur
            dcur += len(merged_data[SectionKind.RODATA])

        data_doff = 0
        if has_data:
            dcur = align_up(dcur, max(8, merged_align[SectionKind.DATA]))
            data_doff = dcur
            dcur += len(merged_data[SectionKind.DATA])

        init_doff = 0
        if has_init:
            dcur = align_up(dcur, 8)
            init_doff = dcur
            dcur += len(merged_data[SectionKind.INIT_ARRAY])

        fini_doff = 0
        if has_fini:
            dcur = align_up(dcur, 8)
            fini_doff = dcur
            dcur += len(merged_data[SectionKind.FINI_ARRAY])

        tlv_vars_doff = 0
        if has_tlv_vars:
            dcur = align_up(dcur, 8)
            tlv_vars_doff = dcur
            dcur += len(merged_data[SectionKind.TLV_VARS])

        tdata_doff = 0
        if has_tdata:
            dcur = align_up(dcur, max(8, merged_align[SectionKind.TDATA]))
            tdata_doff = dcur
            dcur += len(merged_data[SectionKind.TDATA])

        data_filesz = align_up(dcur, page) if data_nsects > 0 else 0
        tbss_doff = align_up(dcur, max(8, merged_align[SectionKind.TBSS]))
        bss_doff = align_up(tbss_doff + merged_tbss_size, max(8, merged_align[SectionKind.BSS]))
        data_vmsize = align_up(bss_doff + merged_bss_size, page) if data_nsects > 0 else 0

        sec_vaddr: dict[SectionKind, int] = {
            SectionKind.TEXT: text_base + text_off,
            SectionKind.RODATA: (data_vmaddr + rodata_doff) if has_rodata_in_data else (text_base + rodata_off),
            SectionKind.DATA: data_vmaddr + data_doff,
            SectionKind.INIT_ARRAY: data_vmaddr + init_doff,
            SectionKind.FINI_ARRAY: data_vmaddr + fini_doff,
            SectionKind.TLV_VARS: data_vmaddr + tlv_vars_doff,
            SectionKind.TDATA: data_vmaddr + tdata_doff,
            SectionKind.TBSS: data_vmaddr + tbss_doff,
            SectionKind.BSS: data_vmaddr + bss_doff,
        }
        tlv_template_base = (data_vmaddr + tdata_doff) if has_tdata else (data_vmaddr + tbss_doff)

        resolved_globals: dict[str, int] = {
            name: sec_vaddr[sk] + off for name, (sk, off, _weak) in global_defs.items()
        }
        resolved_locals: dict[tuple[int, str], int] = {
            key: sec_vaddr[sk] + off for key, (sk, off) in local_defs.items()
        }
        entry_off = (resolved_globals[main_sym] - text_base) if not is_dylib else 0

        # 7. Build __got, __stubs, and chained fixups for __DATA!
        got_vaddr_by_key: dict[tuple[int, str], int] = {}
        data_fixups: list[tuple[int, int]] = []  # (offset_in_DATA, raw_entry_without_next)
        for idx, gkey in enumerate(got_keys):
            doff = got_doff + idx * 8
            got_vaddr_by_key[gkey] = data_vmaddr + doff
            obj_i, name = gkey
            if obj_i >= 0 and (obj_i, name) in resolved_locals:
                data_fixups.append((doff, (resolved_locals[(obj_i, name)] - text_base) & 0xFFFFFFFFF))
            elif name in import_idx:
                # DYLD_CHAINED_PTR_64_BIND: bit 63 = 1 (bind), bits 0..23 = ordinal
                data_fixups.append((doff, (1 << 63) | (import_idx[name] & 0xFFFFFF)))
            else:
                # DYLD_CHAINED_PTR_64_REBASE (OFFSET): bit 63 = 0, bits 0..35 = target offset from text_base
                data_fixups.append((doff, (resolved_globals[name] - text_base) & 0xFFFFFFFFF))

        stub_vaddr_by_sym: dict[str, int] = {}
        stubs_buf = bytearray()
        for idx, name in enumerate(stub_syms):
            sva = text_base + stubs_off + idx * stubs_stride
            stub_vaddr_by_sym[name] = sva
            stubs_buf.extend(make_plt_stub(arch, stub_vaddr=sva, got_slot_vaddr=got_vaddr_by_key[(-1, name)]))

        # 8. Apply relocations & record __DATA ABS64 rebase/bind fixups.
        applier: Linker = Amd64Linker() if arch is Arch.AMD64 else Arm64Linker()
        sec_data_doff: dict[SectionKind, int] = {
            SectionKind.DATA: data_doff,
            SectionKind.INIT_ARRAY: init_doff,
            SectionKind.FINI_ARRAY: fini_doff,
            SectionKind.TLV_VARS: tlv_vars_doff,
            SectionKind.TDATA: tdata_doff,
        }
        if has_rodata_in_data:
            sec_data_doff[SectionKind.RODATA] = rodata_doff
        for oi, sk, m_off, r in all_relocs:
            buf = merged_data[sk]
            field_va = sec_vaddr[sk] + m_off
            if _is_got_reloc(r.kind):
                gkey = (oi, r.symbol) if (r.is_local_symbol and (oi, r.symbol) in local_defs) else (-1, r.symbol)
                gva = got_vaddr_by_key[gkey]
                if r.kind in (Amd64RelocationKind.GOTPCREL, Amd64RelocationKind.TLVP):
                    applier.apply(
                        buf, Relocation(m_off, Amd64RelocationKind.PC32, r.symbol, r.addend),
                        symbol_addr=gva, field_addr=field_va,
                    )
                elif r.kind in (Arm64RelocationKind.GOT_PAGE21, Arm64RelocationKind.TLVP_LOAD_PAGE21):
                    applier.apply(
                        buf, Relocation(m_off, Arm64RelocationKind.ADR_PAGE21, r.symbol, 0),
                        symbol_addr=gva, field_addr=field_va,
                    )
                else:
                    applier.apply(
                        buf, Relocation(m_off, Arm64RelocationKind.LDST64_LO12, r.symbol, 0),
                        symbol_addr=gva, field_addr=field_va,
                    )
                continue

            if _is_abs64(r.kind) and sk in sec_data_doff:
                doff = sec_data_doff[sk] + m_off
                if r.symbol in import_idx:
                    if not (0 <= r.addend <= 0xFF):
                        raise LinkError(
                            f'Mach-O external ABS64 bind addend {r.addend} out of 8-bit range for {r.symbol!r}',
                        )
                    bind_word = (1 << 63) | ((r.addend & 0xFF) << 24) | (import_idx[r.symbol] & 0xFFFFFF)
                    data_fixups.append((doff, bind_word))
                else:
                    if r.is_local_symbol and (oi, r.symbol) in resolved_locals:
                        sym_va = resolved_locals[(oi, r.symbol)]
                        sym_sk = local_defs[(oi, r.symbol)][0]
                    else:
                        sym_va = resolved_globals[r.symbol]
                        sym_sk = global_defs[r.symbol][0]
                    if sk is SectionKind.TLV_VARS and sym_sk in (SectionKind.TDATA, SectionKind.TBSS):
                        # Darwin __thread_vars offset field holds plain byte offset inside the TLS template (no rebase).
                        tlv_off = (sym_va + r.addend) - tlv_template_base
                        buf[m_off:m_off + 8] = _PACK_U64(tlv_off & 0xFFFFFFFFFFFFFFFF)
                    else:
                        data_fixups.append((doff, ((sym_va + r.addend) - text_base) & 0xFFFFFFFFF))
                continue

            if r.is_local_symbol and (oi, r.symbol) in resolved_locals:
                sym_va = resolved_locals[(oi, r.symbol)]
            elif r.symbol in resolved_globals:
                sym_va = resolved_globals[r.symbol]
            elif _is_call_reloc(r.kind) and r.symbol in stub_vaddr_by_sym:
                sym_va = stub_vaddr_by_sym[r.symbol]
            else:
                raise LinkError(f'cannot resolve Mach-O relocation {r.kind} for {r.symbol!r}')

            applier.apply(buf, Relocation(m_off, r.kind, r.symbol, r.addend), symbol_addr=sym_va, field_addr=field_va)

        # 9. Build __LINKEDIT tables (chained fixups, exports trie, symtab, strtab, ad-hoc code signature!).
        n_segs = (1 if not is_dylib else 0) + 1 + (1 if data_nsects > 0 else 0) + 1
        data_seg_idx = (2 if not is_dylib else 1) if data_nsects > 0 else -1
        fixups_blob, patch_map = _build_chained_fixups(
            imports=imports,
            data_seg_vm_off=data_file_off,
            data_page_size=page,
            data_fixups=data_fixups,
            n_segments=n_segs,
            data_seg_index=data_seg_idx,
        )

        # Exports trie (for dylibs or exported _main, excluding hidden symbols).
        export_list = sorted(
            (name, va - text_base)
            for name, va in resolved_globals.items()
            if name not in hidden_global_syms
        )
        exports_blob = _build_exports_trie(export_list)

        # Symbol table + string table.
        strtab = bytearray(b'\x00')
        nlists: list[Nlist64] = []
        # Map section kind -> 1-based global section index.
        sect_idx_map: dict[SectionKind, int] = {}
        cur_si = 1
        sect_idx_map[SectionKind.TEXT] = cur_si
        cur_si += 1
        if has_stubs:
            cur_si += 1
        if has_rodata_in_text:
            sect_idx_map[SectionKind.RODATA] = cur_si
            cur_si += 1
        if has_got:
            cur_si += 1
        if has_rodata_in_data:
            sect_idx_map[SectionKind.RODATA] = cur_si
            cur_si += 1
        if has_data:
            sect_idx_map[SectionKind.DATA] = cur_si
            cur_si += 1
        if has_init:
            sect_idx_map[SectionKind.INIT_ARRAY] = cur_si
            cur_si += 1
        if has_fini:
            sect_idx_map[SectionKind.FINI_ARRAY] = cur_si
            cur_si += 1
        if has_tlv_vars:
            sect_idx_map[SectionKind.TLV_VARS] = cur_si
            cur_si += 1
        if has_tdata:
            sect_idx_map[SectionKind.TDATA] = cur_si
            cur_si += 1
        if has_tbss:
            sect_idx_map[SectionKind.TBSS] = cur_si
            cur_si += 1
        if has_bss:
            sect_idx_map[SectionKind.BSS] = cur_si

        for name in sorted(global_defs):
            sk, off, is_weak = global_defs[name]
            stroff = len(strtab)
            strtab.extend(name.encode('utf-8') + b'\x00')
            ndesc = mc.N_WEAK_DEF if is_weak else 0
            pext = mc.N_PEXT if name in hidden_global_syms else 0
            nlists.append(Nlist64(stroff, mc.N_SECT | mc.N_EXT | pext, sect_idx_map[sk], ndesc, sec_vaddr[sk] + off))
        n_extdef = len(nlists)
        for name in imports:
            stroff = len(strtab)
            strtab.extend(name.encode('utf-8') + b'\x00')
            nlists.append(Nlist64(stroff, mc.N_UNDF | mc.N_EXT, 0, (1 << 8), 0))
        n_undef = len(imports)
        symtab_bytes = b''.join(nl.pack() for nl in nlists)
        strtab.extend(bytes((-len(strtab)) % 8))
        strtab_bytes = bytes(strtab)

        linkedit_file_off = data_file_off + data_filesz
        linkedit_vmaddr = text_base + data_file_off + data_vmsize

        le_cur = linkedit_file_off
        fixups_off = le_cur
        le_cur += len(fixups_blob)
        exports_off = le_cur
        le_cur += len(exports_blob)
        le_cur = align_up(le_cur, 8)
        symtab_off = le_cur
        le_cur += len(symtab_bytes)
        strtab_off = le_cur
        le_cur += len(strtab_bytes)
        codesig_off = align_up(le_cur, 16)

        # Compute exact ad-hoc code signature size (depends only on codesig_off + identifier!).
        ident_name = (config.soname or 'a.out').rsplit('/', 1)[-1]
        dummy_cs = _build_adhoc_codesign(
            bytes(codesig_off),
            identifier=ident_name,
            text_size=text_seg_size,
            is_main=not is_dylib,
        )
        codesig_size = len(dummy_cs)
        linkedit_filesz = (codesig_off + codesig_size) - linkedit_file_off
        linkedit_vmsize = align_up(linkedit_filesz, page)

        uuid_cmd_blob = _pack_uuid_command((
            merged_data[SectionKind.TEXT],
            stubs_buf,
            merged_data[SectionKind.RODATA],
            merged_data[SectionKind.DATA],
            merged_data[SectionKind.INIT_ARRAY],
            merged_data[SectionKind.FINI_ARRAY],
            merged_data[SectionKind.TLV_VARS],
            merged_data[SectionKind.TDATA],
            fixups_blob,
            exports_blob,
            symtab_bytes,
            strtab_bytes,
        ))

        # 10. Assemble load commands!
        cmd_blobs: list[bytes] = []
        if not is_dylib:
            cmd_blobs.append(SegmentCommand64(0, 0, 0x100000000, 0, 0, 0, 0, 0, '__PAGEZERO').pack())

        text_sects: list[Section64] = [
            Section64(
                '__text', '__TEXT', text_base + text_off, len(merged_data[SectionKind.TEXT]),
                text_off, _log2_align(max(16, merged_align[SectionKind.TEXT])), 0, 0,
                mc.S_ATTR_PURE_INSTRUCTIONS | mc.S_ATTR_SOME_INSTRUCTIONS,
            ),
        ]
        if has_stubs:
            text_sects.append(Section64(
                '__stubs', '__TEXT', text_base + stubs_off, stubs_size, stubs_off, 4, 0, 0,
                mc.S_SYMBOL_STUBS | mc.S_ATTR_PURE_INSTRUCTIONS | mc.S_ATTR_SOME_INSTRUCTIONS,
            ))
        if has_rodata_in_text:
            text_sects.append(Section64(
                '__const', '__TEXT', text_base + rodata_off, len(merged_data[SectionKind.RODATA]),
                rodata_off, _log2_align(max(8, merged_align[SectionKind.RODATA])), 0, 0, mc.S_REGULAR,
            ))
        cmd_blobs.append(
            SegmentCommand64(
                len(text_sects), text_base, text_seg_size, 0, text_seg_size,
                mc.VM_PROT_READ | mc.VM_PROT_EXECUTE, mc.VM_PROT_READ | mc.VM_PROT_EXECUTE, 0, '__TEXT',
            ).pack() + b''.join(s.pack() for s in text_sects),
        )

        if data_nsects > 0:
            data_sects: list[Section64] = []
            if has_got:
                data_sects.append(Section64(
                    '__got', '__DATA', data_vmaddr + got_doff, got_size, data_file_off + got_doff, 3, 0, 0,
                    mc.S_NON_LAZY_SYMBOL_POINTERS,
                ))
            if has_rodata_in_data:
                data_sects.append(Section64(
                    '__const', '__DATA', data_vmaddr + rodata_doff, len(merged_data[SectionKind.RODATA]),
                    data_file_off + rodata_doff, _log2_align(max(8, merged_align[SectionKind.RODATA])), 0, 0,
                    mc.S_REGULAR,
                ))
            if has_data:
                data_sects.append(Section64(
                    '__data', '__DATA', data_vmaddr + data_doff, len(merged_data[SectionKind.DATA]),
                    data_file_off + data_doff, _log2_align(max(8, merged_align[SectionKind.DATA])), 0, 0, mc.S_REGULAR,
                ))
            if has_init:
                data_sects.append(Section64(
                    '__mod_init_func', '__DATA', data_vmaddr + init_doff, len(merged_data[SectionKind.INIT_ARRAY]),
                    data_file_off + init_doff, 3, 0, 0, mc.S_MOD_INIT_FUNC_POINTERS,
                ))
            if has_fini:
                data_sects.append(Section64(
                    '__mod_term_func', '__DATA', data_vmaddr + fini_doff, len(merged_data[SectionKind.FINI_ARRAY]),
                    data_file_off + fini_doff, 3, 0, 0, mc.S_MOD_TERM_FUNC_POINTERS,
                ))
            if has_tlv_vars:
                data_sects.append(Section64(
                    '__thread_vars', '__DATA', data_vmaddr + tlv_vars_doff, len(merged_data[SectionKind.TLV_VARS]),
                    data_file_off + tlv_vars_doff, 3, 0, 0, mc.S_THREAD_LOCAL_VARIABLES,
                ))
            if has_tdata:
                data_sects.append(Section64(
                    '__thread_data', '__DATA', data_vmaddr + tdata_doff, len(merged_data[SectionKind.TDATA]),
                    data_file_off + tdata_doff, _log2_align(max(8, merged_align[SectionKind.TDATA])), 0, 0,
                    mc.S_THREAD_LOCAL_REGULAR,
                ))
            if has_tbss:
                data_sects.append(Section64(
                    '__thread_bss', '__DATA', data_vmaddr + tbss_doff, merged_tbss_size, 0,
                    _log2_align(max(8, merged_align[SectionKind.TBSS])), 0, 0, mc.S_THREAD_LOCAL_ZEROFILL,
                ))
            if has_bss:
                data_sects.append(Section64(
                    '__bss', '__DATA', data_vmaddr + bss_doff, merged_bss_size, 0,
                    _log2_align(max(8, merged_align[SectionKind.BSS])), 0, 0, mc.S_ZEROFILL,
                ))
            cmd_blobs.append(
                SegmentCommand64(
                    len(data_sects), data_vmaddr, data_vmsize, data_file_off, data_filesz,
                    mc.VM_PROT_READ | mc.VM_PROT_WRITE, mc.VM_PROT_READ | mc.VM_PROT_WRITE, 0, '__DATA',
                ).pack() + b''.join(s.pack() for s in data_sects),
            )

        cmd_blobs.append(SegmentCommand64(
            0, linkedit_vmaddr, linkedit_vmsize, linkedit_file_off, linkedit_filesz,
            mc.VM_PROT_READ, mc.VM_PROT_READ, 0, '__LINKEDIT',
        ).pack())
        cmd_blobs.append(LinkeditDataCommand(mc.LC_DYLD_CHAINED_FIXUPS, fixups_off, len(fixups_blob)).pack())
        cmd_blobs.append(LinkeditDataCommand(mc.LC_DYLD_EXPORTS_TRIE, exports_off, len(exports_blob)).pack())
        cmd_blobs.append(SymtabCommand(symtab_off, len(nlists), strtab_off, len(strtab_bytes)).pack())
        cmd_blobs.append(DysymtabCommand(0, 0, 0, n_extdef, n_extdef, n_undef).pack())
        if dylinker_cmd is not None:
            cmd_blobs.append(dylinker_cmd.pack())
        if id_dylib_cmd is not None:
            cmd_blobs.append(id_dylib_cmd.pack())
        cmd_blobs.append(uuid_cmd_blob)
        cmd_blobs.append(build_ver_cmd.pack())
        if not is_dylib:
            cmd_blobs.append(EntryPointCommand(entry_off).pack())
        cmd_blobs.append(libsystem_cmd.pack())
        for rc in rpath_cmds:
            cmd_blobs.append(rc.pack())
        cmd_blobs.append(LinkeditDataCommand(mc.LC_CODE_SIGNATURE, codesig_off, codesig_size).pack())

        cmds_blob = b''.join(cmd_blobs)
        mflags = (
            mc.MH_NOUNDEFS |
            mc.MH_DYLDLINK |
            mc.MH_TWOLEVEL |
            (0 if is_dylib else mc.MH_PIE) |
            (mc.MH_HAS_TLV_DESCRIPTORS if has_tlv_vars else 0)
        )
        mhdr = MachHeader(
            mt.cputype,
            mt.cpusubtype,
            mc.MH_DYLIB if is_dylib else mc.MH_EXECUTE,
            len(cmd_blobs),
            len(cmds_blob),
            mflags,
        )

        # 11. Write file image up to `codesig_off`, compute real SHA-256 ad-hoc signature, append!
        out = bytearray(codesig_off)
        out[0:HEADER_SIZE] = mhdr.pack()
        out[HEADER_SIZE:HEADER_SIZE + len(cmds_blob)] = cmds_blob

        out[text_off:text_off + len(merged_data[SectionKind.TEXT])] = merged_data[SectionKind.TEXT]
        if has_stubs:
            out[stubs_off:stubs_off + len(stubs_buf)] = stubs_buf
        if has_rodata_in_text:
            out[rodata_off:rodata_off + len(merged_data[SectionKind.RODATA])] = merged_data[SectionKind.RODATA]
        if has_rodata_in_data:
            out[data_file_off + rodata_doff:data_file_off + rodata_doff + len(merged_data[SectionKind.RODATA])] = \
                merged_data[SectionKind.RODATA]
        if has_data:
            out[data_file_off + data_doff:data_file_off + data_doff + len(merged_data[SectionKind.DATA])] = \
                merged_data[SectionKind.DATA]
        if has_init:
            out[data_file_off + init_doff:data_file_off + init_doff + len(merged_data[SectionKind.INIT_ARRAY])] = \
                merged_data[SectionKind.INIT_ARRAY]
        if has_fini:
            out[data_file_off + fini_doff:data_file_off + fini_doff + len(merged_data[SectionKind.FINI_ARRAY])] = \
                merged_data[SectionKind.FINI_ARRAY]
        if has_tlv_vars:
            out[data_file_off + tlv_vars_doff:
                data_file_off + tlv_vars_doff + len(merged_data[SectionKind.TLV_VARS])] = \
                merged_data[SectionKind.TLV_VARS]
        if has_tdata:
            out[data_file_off + tdata_doff:data_file_off + tdata_doff + len(merged_data[SectionKind.TDATA])] = \
                merged_data[SectionKind.TDATA]
        for doff, word64 in patch_map.items():
            out[data_file_off + doff:data_file_off + doff + 8] = _PACK_U64(word64)

        out[fixups_off:fixups_off + len(fixups_blob)] = fixups_blob
        out[exports_off:exports_off + len(exports_blob)] = exports_blob
        out[symtab_off:symtab_off + len(symtab_bytes)] = symtab_bytes
        out[strtab_off:strtab_off + len(strtab_bytes)] = strtab_bytes

        codesig_blob = _build_adhoc_codesign(
            bytes(out),
            identifier=ident_name,
            text_size=text_seg_size,
            is_main=not is_dylib,
        )
        out.extend(codesig_blob)

        return LinkOutput(
            data=bytes(out),
            entry_addr=text_base + entry_off if not is_dylib else 0,
            needed_libraries=('/usr/lib/libSystem.B.dylib',),
            defined_symbols=resolved_globals,
        )
