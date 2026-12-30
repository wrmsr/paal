"""Pack/unpack helpers for the ELF64 little-endian structures asm uses."""
import struct

from ....utils import dataclasses as dc
from . import consts


##


_EHDR = struct.Struct('<16sHHIQQQIHHHHHH')
_PHDR = struct.Struct('<IIQQQQQQ')
_SHDR = struct.Struct('<IIQQQQIIQQ')
_SYM = struct.Struct('<IBBHQQ')
_RELA = struct.Struct('<QQq')
_DYN = struct.Struct('<qQ')

EHDR_SIZE = _EHDR.size
PHDR_SIZE = _PHDR.size
SHDR_SIZE = _SHDR.size
SYM_SIZE = _SYM.size
RELA_SIZE = _RELA.size
DYN_SIZE = _DYN.size


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Elf64Header:
    e_type: int
    e_machine: int
    e_shoff: int
    e_shnum: int
    e_shstrndx: int
    e_entry: int = 0
    e_phoff: int = 0
    e_flags: int = 0
    e_phentsize: int = 0
    e_phnum: int = 0

    def pack(self) -> bytes:
        ident = consts.ELFMAG + bytes([consts.ELFCLASS64, consts.ELFDATA2LSB, consts.EV_CURRENT, 0, 0]) + bytes(7)
        return _EHDR.pack(
            ident,
            self.e_type,
            self.e_machine,
            consts.EV_CURRENT,
            self.e_entry,
            self.e_phoff,
            self.e_shoff,
            self.e_flags,
            EHDR_SIZE,
            self.e_phentsize,
            self.e_phnum,
            SHDR_SIZE,
            self.e_shnum,
            self.e_shstrndx,
        )

    @classmethod
    def unpack(cls, data: bytes) -> Elf64Header:
        if len(data) < EHDR_SIZE or not data.startswith(consts.ELFMAG):
            raise ValueError('not an ELF64 file')
        (
            ident,
            e_type,
            e_machine,
            _ev,
            e_entry,
            e_phoff,
            e_shoff,
            e_flags,
            _ehsize,
            e_phentsize,
            e_phnum,
            _shentsize,
            e_shnum,
            e_shstrndx,
        ) = _EHDR.unpack(data[:EHDR_SIZE])
        if ident[4] != consts.ELFCLASS64:
            raise ValueError('not a 64-bit ELF file')
        return cls(
            e_type,
            e_machine,
            e_shoff,
            e_shnum,
            e_shstrndx,
            e_entry,
            e_phoff,
            e_flags,
            e_phentsize,
            e_phnum,
        )


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Elf64ProgramHeader:
    p_type: int
    p_flags: int
    p_offset: int
    p_vaddr: int
    p_paddr: int
    p_filesz: int
    p_memsz: int
    p_align: int

    def pack(self) -> bytes:
        return _PHDR.pack(
            self.p_type,
            self.p_flags,
            self.p_offset,
            self.p_vaddr,
            self.p_paddr,
            self.p_filesz,
            self.p_memsz,
            self.p_align,
        )

    @classmethod
    def unpack_from(cls, data: bytes, off: int) -> Elf64ProgramHeader:
        return cls(*_PHDR.unpack_from(data, off))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Elf64Dyn:
    d_tag: int
    d_val: int

    def pack(self) -> bytes:
        return _DYN.pack(self.d_tag, self.d_val)

    @classmethod
    def unpack_from(cls, data: bytes, off: int) -> Elf64Dyn:
        return cls(*_DYN.unpack_from(data, off))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Elf64SectionHeader:
    sh_name: int
    sh_type: int
    sh_flags: int = 0
    sh_addr: int = 0
    sh_offset: int = 0
    sh_size: int = 0
    sh_link: int = 0
    sh_info: int = 0
    sh_addralign: int = 0
    sh_entsize: int = 0

    def pack(self) -> bytes:
        return _SHDR.pack(
            self.sh_name,
            self.sh_type,
            self.sh_flags,
            self.sh_addr,
            self.sh_offset,
            self.sh_size,
            self.sh_link,
            self.sh_info,
            self.sh_addralign,
            self.sh_entsize,
        )

    @classmethod
    def unpack_from(cls, data: bytes, off: int) -> Elf64SectionHeader:
        return cls(*_SHDR.unpack_from(data, off))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Elf64Symbol:
    st_name: int
    st_info: int
    st_other: int
    st_shndx: int
    st_value: int
    st_size: int

    def pack(self) -> bytes:
        return _SYM.pack(
            self.st_name,
            self.st_info,
            self.st_other,
            self.st_shndx,
            self.st_value,
            self.st_size,
        )

    @classmethod
    def unpack_from(cls, data: bytes, off: int) -> Elf64Symbol:
        return cls(*_SYM.unpack_from(data, off))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Elf64Rela:
    r_offset: int
    r_info: int
    r_addend: int

    def pack(self) -> bytes:
        return _RELA.pack(
            self.r_offset,
            self.r_info,
            self.r_addend,
        )

    @classmethod
    def unpack_from(cls, data: bytes, off: int) -> Elf64Rela:
        return cls(*_RELA.unpack_from(data, off))


##


class StringTable:
    """Builds an ELF string table (leading NUL, NUL-terminated entries), deduplicating identical strings."""

    def __init__(self) -> None:
        super().__init__()

        self._buf = bytearray(b'\x00')
        self._offsets: dict[str, int] = {'': 0}

    def add(self, s: str) -> int:
        if s in self._offsets:
            return self._offsets[s]
        off = len(self._buf)
        self._buf += s.encode('utf-8') + b'\x00'
        self._offsets[s] = off
        return off

    def bytes(self) -> bytes:
        return bytes(self._buf)


def read_string(data: bytes, off: int) -> str:
    end = data.index(b'\x00', off)
    return data[off:end].decode('utf-8')
