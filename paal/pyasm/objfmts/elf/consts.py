"""ELF64 constants - only the subset pyasm emits and reads. Anything outside it is rejected by the reader."""


##
# e_type

ET_REL = 1

# e_machine
EM_X86_64 = 62
EM_AARCH64 = 183
EM_RISCV = 243

# identification
ELFMAG = b'\x7fELF'
ELFCLASS64 = 2
ELFDATA2LSB = 1
EV_CURRENT = 1

# section types
SHT_NULL = 0
SHT_PROGBITS = 1
SHT_SYMTAB = 2
SHT_STRTAB = 3
SHT_RELA = 4
SHT_NOBITS = 8

# section flags
SHF_WRITE = 0x1
SHF_ALLOC = 0x2
SHF_EXECINSTR = 0x4
SHF_INFO_LINK = 0x40

# special section indices
SHN_UNDEF = 0
SHN_ABS = 0xfff1
SHN_COMMON = 0xfff2

# symbol binding / type (st_info)
STB_LOCAL = 0
STB_GLOBAL = 1
STT_NOTYPE = 0
STT_OBJECT = 1
STT_FUNC = 2
STT_SECTION = 3


def st_info(binding: int, sym_type: int) -> int:
    return (binding << 4) | (sym_type & 0xf)


def st_binding(info: int) -> int:
    return info >> 4


def st_type(info: int) -> int:
    return info & 0xf


def r_info(sym: int, rtype: int) -> int:
    return (sym << 32) | (rtype & 0xffffffff)


def r_sym(info: int) -> int:
    return info >> 32


def r_type(info: int) -> int:
    return info & 0xffffffff


##
# amd64 (EM_X86_64) relocation types

R_X86_64_64 = 1
R_X86_64_PC32 = 2
R_X86_64_PLT32 = 4
R_X86_64_GOTPCREL = 9
R_X86_64_32 = 10
R_X86_64_32S = 11
R_X86_64_REX_GOTPCRELX = 42

# arm64 (EM_AARCH64) relocation types
R_AARCH64_ABS64 = 257
R_AARCH64_ADR_PREL_PG_HI21 = 275
R_AARCH64_ADD_ABS_LO12_NC = 277
R_AARCH64_LDST8_ABS_LO12_NC = 278
R_AARCH64_LDST16_ABS_LO12_NC = 284
R_AARCH64_LDST32_ABS_LO12_NC = 285
R_AARCH64_LDST64_ABS_LO12_NC = 286
R_AARCH64_LDST128_ABS_LO12_NC = 299
R_AARCH64_JUMP26 = 282
R_AARCH64_CALL26 = 283
R_AARCH64_ADR_GOT_PAGE = 311
R_AARCH64_LD64_GOT_LO12_NC = 312
