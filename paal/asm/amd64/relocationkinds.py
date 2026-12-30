"""The amd64 relocation concepts; object-format writers map these onto concrete ELF/Mach-O relocation types."""
from ..lite.relocations import RelocationKind


##


class Amd64RelocationKind(RelocationKind):
    ABS64 = 'abs64'        # 64-bit absolute (data, $sym immediates into 64-bit regs)
    ABS32 = 'abs32'        # 32-bit zero-extended absolute
    ABS32S = 'abs32s'      # 32-bit sign-extended absolute
    PC32 = 'pc32'          # pc-relative 32-bit (rip-relative memory, data pc-rel)
    PLT32 = 'plt32'        # pc-relative call/jump via PLT
    GOTPCREL = 'gotpcrel'  # pc-relative load of a GOT entry
    TPOFF32 = 'tpoff32'    # ELF local-exec TLS offset from thread pointer (%fs:0)
    GOTTPOFF = 'gottpoff'  # ELF initial-exec TLS pc-relative GOT entry load
    TLVP = 'tlvp'          # Mach-O pc-relative TLV descriptor load
