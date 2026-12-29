_MASK64 = (1 << 64) - 1


def wrap64(x: int) -> int:
    """Reinterpret the low 64 bits of x as a signed 64-bit integer."""

    x &= _MASK64
    return x - (1 << 64) if x >> 63 else x
