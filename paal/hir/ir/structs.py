"""
Compile-time layout planner for constant-format `struct` operations (`StructField`, `StructPlan`).

Parses standard (`=`, `<`, `>`, `!`) and native (`@` or unprefixed) scalar formats into exact byte offsets, scalar
member kinds (`i8`..`u64`, `f32`, `f64`, `bool`), endianness, and zero-filled pad offsets, cross-checked against
CPython's own `struct.calcsize`. Stateless (no global cache) so compiling on `paal-scratch` retains zero heap objects.
"""
import struct
import sys
import typing as ta


##


_MAX_STRUCT_FIELDS: int = 24
_MAX_STRUCT_SIZE: int = 64

_WHITESPACE: frozenset[str] = frozenset(' \t\n\r\v\f')

_STD_SPECS: ta.Mapping[str, tuple[str, int]] = frozendict({
    'b': ('i8', 1),
    'B': ('u8', 1),
    '?': ('bool', 1),
    'h': ('i16', 2),
    'H': ('u16', 2),
    'i': ('i32', 4),
    'I': ('u32', 4),
    'l': ('i32', 4),
    'L': ('u32', 4),
    'q': ('i64', 8),
    'Q': ('u64', 8),
    'f': ('f32', 4),
    'd': ('f64', 8),
})

_LONG_SIZE: int = struct.calcsize('@l')
_SSIZE_SIZE: int = struct.calcsize('@n')

_NATIVE_SPECS: ta.Mapping[str, tuple[str, int]] = frozendict({
    'b': ('i8', 1),
    'B': ('u8', 1),
    '?': ('bool', 1),
    'h': ('i16', 2),
    'H': ('u16', 2),
    'i': ('i32', 4),
    'I': ('u32', 4),
    'l': ('i64', 8) if _LONG_SIZE == 8 else ('i32', 4),
    'L': ('u64', 8) if _LONG_SIZE == 8 else ('u32', 4),
    'n': ('i64', 8) if _SSIZE_SIZE == 8 else ('i32', 4),
    'N': ('u64', 8) if _SSIZE_SIZE == 8 else ('u32', 4),
    'q': ('i64', 8),
    'Q': ('u64', 8),
    'f': ('f32', 4),
    'd': ('f64', 8),
})


class StructField(ta.NamedTuple):
    offset: int
    kind: str
    big_endian: bool = False


class StructPlan(ta.NamedTuple):
    size: int
    fields: tuple[StructField, ...]
    pad_offsets: tuple[int, ...] = ()


def parse_struct_format(
        fmt: object,
        *,
        max_fields: int = _MAX_STRUCT_FIELDS,
        max_size: int = _MAX_STRUCT_SIZE,
) -> StructPlan | None:
    """
    Parse a constant `str` or `bytes` `struct` format string into a `StructPlan`, or return `None` if unsupported
    (non-scalar codes like `s`/`p`/`c`/`e`/`P`, empty format, >`max_fields`, >`max_size`, or invalid syntax).
    """

    if type(fmt) is bytes:
        try:
            fmt_s = fmt.decode('ascii')
        except UnicodeDecodeError:
            return None
    elif type(fmt) is str:
        fmt_s = fmt
    else:
        return None

    if not fmt_s:
        return None

    idx = 0
    prefix = fmt_s[0]
    native_be = sys.byteorder == 'big'
    if prefix == '<':
        big_endian = False
        aligned = False
        specs = _STD_SPECS
        idx = 1
    elif prefix in ('>', '!'):
        big_endian = True
        aligned = False
        specs = _STD_SPECS
        idx = 1
    elif prefix == '=':
        big_endian = native_be
        aligned = False
        specs = _STD_SPECS
        idx = 1
    elif prefix == '@':
        big_endian = native_be
        aligned = True
        specs = _NATIVE_SPECS
        idx = 1
    else:
        big_endian = native_be
        aligned = True
        specs = _NATIVE_SPECS

    n = len(fmt_s)
    pos = 0
    fields: list[StructField] = []
    covered: set[int] = set()

    while idx < n:
        ch = fmt_s[idx]
        if ch in _WHITESPACE:
            idx += 1
            continue

        count = 1
        if '0' <= ch <= '9':
            count = 0
            while idx < n and '0' <= fmt_s[idx] <= '9':
                count = count * 10 + (ord(fmt_s[idx]) - 48)
                if count > max_size:
                    return None
                idx += 1
            if idx >= n:
                return None
            ch = fmt_s[idx]
            if count == 0:
                return None

        idx += 1
        if ch == 'x':
            pos += count
            if pos > max_size:
                return None
            continue

        spec = specs.get(ch)
        if spec is None:
            return None

        kind, width = spec
        field_be = big_endian and width > 1
        if len(fields) + count > max_fields:
            return None

        for _ in range(count):
            if aligned and width > 1:
                rem = pos % width
                if rem:
                    pos += width - rem
            if pos + width > max_size:
                return None
            fields.append(StructField(pos, kind, field_be))
            for k in range(width):
                covered.add(pos + k)
            pos += width

    if not fields or pos <= 0 or pos > max_size:
        return None

    try:
        # Use `struct.Struct(fmt_s).size` rather than `struct.calcsize(fmt_s)`: `calcsize` caches a `Struct` instance
        # in stdlib's global `struct._cache` dict, which would retain a GC-heap object in `paal-scratch`'s segment.
        expected_size = struct.Struct(fmt_s).size
    except struct.error:
        return None

    if pos != expected_size:
        return None

    pad_offsets = tuple(i for i in range(pos) if i not in covered)
    return StructPlan(pos, tuple(fields), pad_offsets)
