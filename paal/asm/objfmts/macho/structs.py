"""Pack/unpack helpers for the Mach-O 64-bit little-endian structures asm uses."""
import struct

from ....utils import dataclasses as dc
from . import consts


##


_HEADER = struct.Struct('<IiiIIIII')
_SEGMENT = struct.Struct('<II16sQQQQiiII')
_SECTION = struct.Struct('<16s16sQQIIIIIIII')
_SYMTAB = struct.Struct('<IIIIII')
_DYSYMTAB = struct.Struct('<II' + 'II' * 9)
_BUILD_VERSION = struct.Struct('<IIIIII')
_ENTRY_POINT = struct.Struct('<IIQQ')
_DYLINKER_HDR = struct.Struct('<III')
_DYLIB_HDR = struct.Struct('<IIIIII')
_LINKEDIT_DATA = struct.Struct('<IIII')
_NLIST = struct.Struct('<IBBHQ')
_RELOC = struct.Struct('<iI')

HEADER_SIZE = _HEADER.size
SEGMENT_SIZE = _SEGMENT.size
SECTION_SIZE = _SECTION.size
NLIST_SIZE = _NLIST.size
RELOC_SIZE = _RELOC.size


def _align8(n: int) -> int:
    return (n + 7) & ~7


def _fixed16(s: str) -> bytes:
    b = s.encode('ascii')
    if len(b) > 16:
        raise ValueError(f'name too long for mach-o: {s!r}')
    return b + bytes(16 - len(b))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class MachHeader:
    cputype: int
    cpusubtype: int
    filetype: int
    ncmds: int
    sizeofcmds: int
    flags: int

    def pack(self) -> bytes:
        return _HEADER.pack(
            consts.MH_MAGIC_64,
            self.cputype,
            self.cpusubtype,
            self.filetype,
            self.ncmds,
            self.sizeofcmds,
            self.flags,
            0,
        )

    @classmethod
    def unpack(cls, data: bytes) -> MachHeader:
        (
            magic,
            cputype,
            cpusubtype,
            filetype,
            ncmds,
            sizeofcmds, flags, _res,
        ) = _HEADER.unpack_from(data, 0)
        if magic != consts.MH_MAGIC_64:
            raise ValueError('not a 64-bit Mach-O')
        return cls(
            cputype,
            cpusubtype,
            filetype,
            ncmds,
            sizeofcmds,
            flags,
        )


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Section64:
    sectname: str
    segname: str
    addr: int
    size: int
    offset: int
    align: int  # log2
    reloff: int
    nreloc: int
    flags: int

    def pack(self) -> bytes:
        return _SECTION.pack(
            _fixed16(self.sectname),
            _fixed16(self.segname),
            self.addr,
            self.size,
            self.offset,
            self.align,
            self.reloff,
            self.nreloc,
            self.flags,
            0,
            0,
            0,
        )

    @classmethod
    def unpack_from(cls, data: bytes, off: int) -> Section64:
        (
            sectname,
            segname,
            addr,
            size,
            offset,
            align,
            reloff,
            nreloc,
            flags,
            _r1,
            _r2,
            _r3,
        ) = _SECTION.unpack_from(data, off)
        return cls(
            _cstr(sectname),
            _cstr(segname),
            addr,
            size,
            offset,
            align,
            reloff,
            nreloc,
            flags,
        )


def _cstr(b: bytes) -> str:
    return b.split(b'\x00', 1)[0].decode('ascii')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class SegmentCommand64:
    nsects: int
    vmaddr: int = 0
    vmsize: int = 0
    fileoff: int = 0
    filesize: int = 0
    maxprot: int = 7
    initprot: int = 7
    flags: int = 0
    segname: str = ''

    @property
    def cmdsize(self) -> int:
        return SEGMENT_SIZE + self.nsects * SECTION_SIZE

    def pack(self) -> bytes:
        return _SEGMENT.pack(
            consts.LC_SEGMENT_64,
            self.cmdsize,
            _fixed16(self.segname),
            self.vmaddr,
            self.vmsize,
            self.fileoff,
            self.filesize,
            self.maxprot,
            self.initprot,
            self.nsects,
            self.flags,
        )


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class EntryPointCommand:
    entryoff: int
    stacksize: int = 0

    @property
    def cmdsize(self) -> int:
        return _ENTRY_POINT.size

    def pack(self) -> bytes:
        return _ENTRY_POINT.pack(consts.LC_MAIN, _ENTRY_POINT.size, self.entryoff, self.stacksize)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DylinkerCommand:
    name: str

    @property
    def cmdsize(self) -> int:
        return _align8(_DYLINKER_HDR.size + len(self.name.encode('utf-8')) + 1)

    def pack(self) -> bytes:
        raw = self.name.encode('utf-8') + b'\x00'
        sz = _align8(_DYLINKER_HDR.size + len(raw))
        hdr = _DYLINKER_HDR.pack(consts.LC_LOAD_DYLINKER, sz, _DYLINKER_HDR.size)
        return hdr + raw + bytes(sz - _DYLINKER_HDR.size - len(raw))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class RpathCommand:
    path: str

    @property
    def cmdsize(self) -> int:
        return _align8(_DYLINKER_HDR.size + len(self.path.encode('utf-8')) + 1)

    def pack(self) -> bytes:
        raw = self.path.encode('utf-8') + b'\x00'
        sz = _align8(_DYLINKER_HDR.size + len(raw))
        hdr = _DYLINKER_HDR.pack(consts.LC_RPATH, sz, _DYLINKER_HDR.size)
        return hdr + raw + bytes(sz - _DYLINKER_HDR.size - len(raw))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DylibCommand:
    name: str
    cmd: int = consts.LC_LOAD_DYLIB
    timestamp: int = 2
    current_version: int = 0x10000
    compatibility_version: int = 0x10000

    @property
    def cmdsize(self) -> int:
        return _align8(_DYLIB_HDR.size + len(self.name.encode('utf-8')) + 1)

    def pack(self) -> bytes:
        raw = self.name.encode('utf-8') + b'\x00'
        sz = _align8(_DYLIB_HDR.size + len(raw))
        hdr = _DYLIB_HDR.pack(
            self.cmd,
            sz,
            _DYLIB_HDR.size,
            self.timestamp,
            self.current_version,
            self.compatibility_version,
        )
        return hdr + raw + bytes(sz - _DYLIB_HDR.size - len(raw))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class LinkeditDataCommand:
    cmd: int
    dataoff: int
    datasize: int

    @property
    def cmdsize(self) -> int:
        return _LINKEDIT_DATA.size

    def pack(self) -> bytes:
        return _LINKEDIT_DATA.pack(self.cmd, _LINKEDIT_DATA.size, self.dataoff, self.datasize)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class BuildVersionCommand:
    platform: int
    minos: int
    sdk: int = 0

    def pack(self) -> bytes:
        return _BUILD_VERSION.pack(
            consts.LC_BUILD_VERSION,
            _BUILD_VERSION.size,
            self.platform,
            self.minos,
            self.sdk,
            0,
        )


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class SymtabCommand:
    symoff: int
    nsyms: int
    stroff: int
    strsize: int

    def pack(self) -> bytes:
        return _SYMTAB.pack(
            consts.LC_SYMTAB,
            _SYMTAB.size,
            self.symoff,
            self.nsyms,
            self.stroff,
            self.strsize,
        )


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DysymtabCommand:
    ilocalsym: int
    nlocalsym: int
    iextdefsym: int
    nextdefsym: int
    iundefsym: int
    nundefsym: int

    def pack(self) -> bytes:
        # 6 index fields followed by 12 zeroed toc/modtab/extref/indirect/reloc fields
        return _DYSYMTAB.pack(
            consts.LC_DYSYMTAB,
            _DYSYMTAB.size,
            self.ilocalsym,
            self.nlocalsym,
            self.iextdefsym,
            self.nextdefsym,
            self.iundefsym,
            self.nundefsym,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
        )


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Nlist64:
    n_strx: int
    n_type: int
    n_sect: int
    n_desc: int
    n_value: int

    def pack(self) -> bytes:
        return _NLIST.pack(
            self.n_strx,
            self.n_type,
            self.n_sect,
            self.n_desc,
            self.n_value,
        )

    @classmethod
    def unpack_from(cls, data: bytes, off: int) -> Nlist64:
        return cls(*_NLIST.unpack_from(data, off))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class RelocationInfo:
    r_address: int
    r_symbolnum: int
    r_pcrel: int
    r_length: int
    r_extern: int
    r_type: int

    def pack(self) -> bytes:
        word = (
            (self.r_symbolnum & 0xffffff) |
            (self.r_pcrel << 24) |
            (self.r_length << 25) |
            (self.r_extern << 27) |
            (self.r_type << 28)
        )
        return _RELOC.pack(self.r_address, word)

    @classmethod
    def unpack_from(cls, data: bytes, off: int) -> RelocationInfo:
        r_address, word = _RELOC.unpack_from(data, off)
        return cls(
            r_address,
            word & 0xffffff,
            (word >> 24) & 1,
            (word >> 25) & 3,
            (word >> 27) & 1,
            (word >> 28) & 0xf,
        )
