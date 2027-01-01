import pytest

from ....errors import DecodingError
from ..decoding import decode_arm64_word
from ..immediates import decode_logical_immediate
from ..immediates import encode_logical_immediate
from ..immediates import is_logical_immediate
from ..immediates import match_movn
from ..immediates import match_movz
from ..immediates import move_wide_preferred


def test_logical_immediate_exhaustive_round_trip():
    # every decodable 13-bit field must decode to a value that re-encodes (canonically) and decodes back
    for width in (32, 64):
        canonical: dict = {}
        n_ok = 0
        for field in range(1 << 13):
            try:
                v = decode_logical_immediate(field, width=width)
            except DecodingError:
                continue
            f2 = encode_logical_immediate(v, width=width)
            assert f2 is not None
            assert decode_logical_immediate(f2, width=width) == v
            # canonical encoding is deterministic per value
            assert canonical.setdefault(v, f2) == f2
            n_ok += 1

        # the canonical distinct-value counts for arm64 bitmask immediates
        assert len(canonical) == (1302 if width == 32 else 5334)
        assert n_ok > 0


def test_logical_immediate_knowns():
    # spot values cross-checked against the ARM ARM examples
    assert encode_logical_immediate(0xff, width=64) == (1 << 12) | 7
    assert encode_logical_immediate(0xff, width=32) == 7
    assert encode_logical_immediate(0x5555555555555555, width=64) == 0x3c
    assert encode_logical_immediate(0, width=64) is None
    assert encode_logical_immediate((1 << 64) - 1, width=64) is None
    assert encode_logical_immediate(0x12345678, width=32) is None
    assert is_logical_immediate(0xf0f0f0f0, width=32)
    assert not is_logical_immediate(-1, width=64)


def test_match_movz():
    m = match_movz(5, width=64)
    assert m is not None and m.imm.value == 5 and m.imm.shift == 0
    m = match_movz(0xbeef << 48, width=64)
    assert m is not None and m.imm.value == 0xbeef and m.imm.shift == 48
    assert match_movz(0xbeef << 48, width=32) is None
    assert match_movz(0x10001, width=64) is None
    m = match_movz(0, width=64)
    assert m is not None and m.imm.value == 0 and m.imm.shift == 0


def test_match_movn():
    m = match_movn((1 << 64) - 1, width=64)
    assert m is not None and m.imm.value == 0 and m.imm.shift == 0
    m = match_movn((1 << 64) - 6, width=64)
    assert m is not None and m.imm.value == 5 and m.imm.shift == 0
    m = match_movn(0xfffffffb, width=32)
    assert m is not None and m.imm.value == 4 and m.imm.shift == 0
    assert match_movn(5, width=64) is None


def test_move_wide_preferred():
    # 0x5555... is in no way a wide move
    assert not move_wide_preferred(0x3c, width=64)
    # 0xffff (run of 16 at bit 0) is movz-able
    f = encode_logical_immediate(0xffff, width=64)
    assert f is not None
    assert move_wide_preferred(f, width=64)


@pytest.mark.parametrize('width', [32, 64])
def test_logimm_decode_rejects_garbage(width):
    with pytest.raises(DecodingError):
        decode_logical_immediate(0x03f, width=width)  # imms all-ones at esize 64 / oversize


def test_mov_wide_32bit_rejects_hw_ge_2():
    # 32-bit MOVZ/MOVN/MOVK (sf=0) with hw >= 2 (bit 22 set -> lsl #32 or #48) is unallocated in A64.
    for word in (0x52c00000, 0x52e00000, 0x12c00000, 0x12e6ee6a, 0x72c00000, 0x72fef334):
        with pytest.raises(DecodingError):
            decode_arm64_word(word)
