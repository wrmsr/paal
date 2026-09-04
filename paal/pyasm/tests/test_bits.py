import pytest

from ..bits import align_up
from ..bits import fits_sint
from ..bits import fits_uint
from ..bits import is_aligned
from ..bits import is_power_of_two
from ..bits import sign_extend
from ..bits import to_unsigned


def test_fits_uint():
    assert fits_uint(0, 8)
    assert fits_uint(255, 8)
    assert not fits_uint(256, 8)
    assert not fits_uint(-1, 8)
    assert fits_uint((1 << 64) - 1, 64)
    assert not fits_uint(1 << 64, 64)


def test_fits_sint():
    assert fits_sint(0, 8)
    assert fits_sint(127, 8)
    assert not fits_sint(128, 8)
    assert fits_sint(-128, 8)
    assert not fits_sint(-129, 8)
    assert fits_sint(-(1 << 63), 64)
    assert not fits_sint(1 << 63, 64)


def test_sign_extend():
    assert sign_extend(0xff, 8) == -1
    assert sign_extend(0x7f, 8) == 127
    assert sign_extend(0x80, 8) == -128
    assert sign_extend(0x1ff, 8) == -1  # high bits ignored
    assert sign_extend(0, 8) == 0
    assert sign_extend(0xffffffff, 32) == -1


def test_to_unsigned():
    assert to_unsigned(-1, 8) == 0xff
    assert to_unsigned(-128, 8) == 0x80
    assert to_unsigned(127, 8) == 0x7f
    assert to_unsigned(255, 8) == 0xff  # unsigned values pass through
    with pytest.raises(ValueError):  # noqa: PT011
        to_unsigned(256, 8)
    with pytest.raises(ValueError):  # noqa: PT011
        to_unsigned(-129, 8)


def test_powers_and_alignment():
    assert is_power_of_two(1)
    assert is_power_of_two(64)
    assert not is_power_of_two(0)
    assert not is_power_of_two(3)
    assert not is_power_of_two(-4)

    assert is_aligned(0, 8)
    assert is_aligned(16, 8)
    assert not is_aligned(12, 8)

    assert align_up(0, 8) == 0
    assert align_up(1, 8) == 8
    assert align_up(8, 8) == 8
    assert align_up(9, 8) == 16
    assert align_up(5, 3) == 6
