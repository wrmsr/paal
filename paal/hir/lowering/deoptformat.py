"""
Binary layout constants and Vault materializer for the C HIR deopt mini-VM (`paal/_rt/hir_deopt_vm.c`).

Kept free of `mir` and `qbe` imports so Vault artifact loading (`paal.hir.vault.loader`) can materialize serialized
deopt tables into `_rt.RawWords` without importing the compiler backend.
"""
import struct
import typing as ta

from ... import _rt
from ...utils import check


##


DEOPT_MAGIC: int = 0x5044564D  # "PDVM"
DEOPT_VERSION: int = 2

HEADER_STRUCT = struct.Struct('<10IQ')  # 48 bytes
SITE_STRUCT = struct.Struct('<IIHH')  # 12 bytes
LOC_STRUCT = struct.Struct('<I')  # 4 bytes: bits 0..1=cls, bits 2..4=kind, bits 5..31=signed 27-bit val
U64_STRUCT = struct.Struct('<Q')
U16_STRUCT = struct.Struct('<H')
I16_STRUCT = struct.Struct('<h')
U32_STRUCT = struct.Struct('<I')

check.state(HEADER_STRUCT.size == 48)
check.state(SITE_STRUCT.size == 12)
check.state(LOC_STRUCT.size == 4)


def materialize_deopt_raw_words(
        const_values: ta.Sequence[int],
        n_sites: int,
        n_locs: int,
        sites_bytes: bytes,
        locs_bytes: bytes,
        code_bytes: bytes,
) -> _rt.RawWords:
    """Materialize a Vault `DeoptTableSpec` with freshly resolved `consts[]` into a live `_rt.RawWords`."""

    n_consts = len(const_values)
    sites_off = HEADER_STRUCT.size + n_consts * 8
    locs_off = sites_off + n_sites * SITE_STRUCT.size
    # Align `locs_off` to 8 bytes if `locs_bytes` carries trailing 8-byte-aligned `wide_consts[]`.
    raw_locs_len = n_locs * LOC_STRUCT.size
    has_wide = len(locs_bytes) > raw_locs_len
    if has_wide:
        locs_off = ((locs_off + 7) // 8) * 8
        wide_off = locs_off + ((raw_locs_len + 7) // 8) * 8
    else:
        wide_off = 0
    code_off = locs_off + len(locs_bytes)
    total_bytes = ((code_off + len(code_bytes) + 7) // 8) * 8

    rw = _rt.RawWords(total_bytes // 8)
    hdr = HEADER_STRUCT.pack(
        DEOPT_MAGIC,
        DEOPT_VERSION,
        n_consts,
        n_sites,
        n_locs,
        len(code_bytes),
        sites_off,
        locs_off,
        code_off,
        wide_off,
        0,
    )
    rw.write_bytes(0, hdr)
    if n_consts:
        cbuf = bytearray(n_consts * 8)
        for i, v in enumerate(const_values):
            U64_STRUCT.pack_into(cbuf, i * 8, v & 0xFFFFFFFFFFFFFFFF)
        rw.write_bytes(HEADER_STRUCT.size, cbuf)
    if sites_bytes:
        rw.write_bytes(sites_off, sites_bytes)
    if locs_bytes:
        rw.write_bytes(locs_off, locs_bytes)
    if code_bytes:
        rw.write_bytes(code_off, code_bytes)
    return rw
