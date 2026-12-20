"""
64-bit masking and small bit-twiddling helpers used throughout the backend.

Python ints are unbounded, so the C semantics of fixed-width arithmetic (wraparound, sign extension, register
bitmaps held in ``unsigned long long``) must be reproduced explicitly via masking.
"""


NBIT = 64  # CHAR_BIT * sizeof(bits); qbe's NBit
MASK64 = (1 << 64) - 1
MASK32 = (1 << 32) - 1


def fits_symbol_offset(n: int) -> bool:
    # Mach-O arm64 instruction relocations carry signed 24-bit addends. Using
    # that bound for inline offsets also leaves room for the symbol's distance
    # on targets with a 32-bit PC-relative displacement.
    return -(1 << 23) <= n < (1 << 23)


def bit(n: int) -> int:
    return 1 << n


def lo64(x: int) -> int:
    return x & MASK64


def lo32(x: int) -> int:
    return x & MASK32


def wrap64(x: int) -> int:
    """Reinterpret the low 64 bits of x as a signed 64-bit integer."""

    x &= MASK64
    return x - (1 << 64) if x >> 63 else x


def wrap32(x: int) -> int:
    """Reinterpret the low 32 bits of x as a signed 32-bit integer."""

    x &= MASK32
    return x - (1 << 32) if x >> 31 else x


def popcnt(b: int) -> int:
    return (b & MASK64).bit_count()


def firstbit(b: int) -> int:
    """Index of the lowest set bit; b must be non-zero (mirrors qbe's firstbit)."""

    b &= MASK64
    return (b & -b).bit_length() - 1


def ispow2(v: int) -> bool:
    v &= MASK64
    return v != 0 and (v & (v - 1)) == 0


_ULOG2_TAB64 = (
    63, 0, 1, 41, 37, 2, 16, 42,
    38, 29, 32, 3, 12, 17, 43, 55,
    39, 35, 30, 53, 33, 21, 4, 23,
    13, 9, 18, 6, 25, 44, 48, 56,
    62, 40, 36, 15, 28, 31, 11, 54,
    34, 52, 20, 22, 8, 5, 24, 47,
    61, 14, 27, 10, 51, 19, 7, 46,
    60, 26, 50, 45, 59, 49, 58, 57,
)


def ulog2(pow2: int) -> int:
    return _ULOG2_TAB64[((pow2 * 0x5B31AB928877A7E) & MASK64) >> 58]


def bitwidth(v: int) -> int:
    """Number of significant bits in v (qbe copy.c bitwidth); v interpreted as unsigned 64-bit."""

    return (v & MASK64).bit_length()
