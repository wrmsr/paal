from ....lite.relocations import RelocationKind


##


class Arm64RelocationKind(RelocationKind):
    """The arm64 relocation concepts; object-format writers map these to concrete ELF/Mach-O types."""

    ABS64 = 'abs64'              # 64-bit absolute (data)
    ABS32 = 'abs32'              # 32-bit absolute (data)
    PREL32 = 'prel32'            # 32-bit PC-relative (data / jump tables)
    CALL26 = 'call26'            # bl
    JUMP26 = 'jump26'            # b
    CONDBR19 = 'condbr19'        # b.cond / cbz / cbnz 19-bit PC-relative
    ADR_PAGE21 = 'adr_page21'    # adrp page-high bits
    ADD_LO12 = 'add_lo12'        # add :lo12:
    LDST8_LO12 = 'ldst8_lo12'    # sized load/store :lo12:
    LDST16_LO12 = 'ldst16_lo12'
    LDST32_LO12 = 'ldst32_lo12'
    LDST64_LO12 = 'ldst64_lo12'
    LDST128_LO12 = 'ldst128_lo12'
    GOT_PAGE21 = 'got_page21'    # adrp of a GOT entry
    GOT_LO12 = 'got_lo12'        # 64-bit load of a GOT entry :got_lo12:
    TLSLE_ADD_TPREL_HI12 = 'tlsle_add_tprel_hi12'        # add #:tprel_hi12:sym, lsl #12
    TLSLE_ADD_TPREL_LO12_NC = 'tlsle_add_tprel_lo12_nc'  # add #:tprel_lo12_nc:sym
    TLSIE_ADR_GOTTPREL_PAGE21 = 'tlsie_adr_gottprel_page21'        # adrp :gottprel:sym
    TLSIE_LD64_GOTTPREL_LO12_NC = 'tlsie_ld64_gottprel_lo12_nc'    # ldr [base, #:gottprel_lo12:sym]
    TLVP_LOAD_PAGE21 = 'tlvp_load_page21'          # Mach-O adrp sym@tlvppage
    TLVP_LOAD_PAGEOFF12 = 'tlvp_load_pageoff12'    # Mach-O ldr [base, sym@tlvppageoff]
