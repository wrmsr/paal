from ...lite.relocations import RelocationKind


##


class Arm64RelocationKind(RelocationKind):
    """The arm64 relocation concepts; object-format writers map these to concrete ELF/Mach-O types."""

    ABS64 = 'abs64'              # 64-bit absolute (data)
    CALL26 = 'call26'            # bl
    JUMP26 = 'jump26'            # b
    ADR_PAGE21 = 'adr_page21'    # adrp page-high bits
    ADD_LO12 = 'add_lo12'        # add :lo12:
    LDST8_LO12 = 'ldst8_lo12'    # sized load/store :lo12:
    LDST16_LO12 = 'ldst16_lo12'
    LDST32_LO12 = 'ldst32_lo12'
    LDST64_LO12 = 'ldst64_lo12'
    LDST128_LO12 = 'ldst128_lo12'
    GOT_PAGE21 = 'got_page21'    # adrp of a GOT entry
    GOT_LO12 = 'got_lo12'        # 64-bit load of a GOT entry :got_lo12:
