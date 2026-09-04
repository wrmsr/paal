"""Small integer/bit helpers used throughout: range checks, sign manipulation, alignment."""
from .._utils import check


##


def fits_uint(v: int, bits: int) -> bool:
    return 0 <= v < (1 << bits)


def fits_sint(v: int, bits: int) -> bool:
    h = 1 << (bits - 1)
    return -h <= v < h


def sign_extend(v: int, bits: int) -> int:
    """Reinterprets the low `bits` bits of `v` as a signed value."""

    h = 1 << (bits - 1)
    return ((v & ((1 << bits) - 1)) ^ h) - h


def to_unsigned(v: int, bits: int) -> int:
    """Two's-complement encodes a (range-checked) signed value into `bits` bits."""

    check.arg(fits_sint(v, bits) or fits_uint(v, bits), lambda: f'value {v} does not fit in {bits} bits')

    return v & ((1 << bits) - 1)


def is_power_of_two(v: int) -> bool:
    return v > 0 and (v & (v - 1)) == 0


def is_aligned(v: int, alignment: int) -> bool:
    check.arg(alignment > 0)

    return v % alignment == 0


def align_up(v: int, alignment: int) -> int:
    check.arg(v >= 0)
    check.arg(alignment > 0)

    return ((v + alignment - 1) // alignment) * alignment
