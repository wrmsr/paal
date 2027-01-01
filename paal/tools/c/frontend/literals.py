"""C literal parsing (integers, characters, floats, and escaped narrow/wide string literals)."""
import math
import struct
import typing as ta

from ..errors import LowerError
from ..targets import TargetSpec
from ..types import C_DOUBLE
from ..types import C_FLOAT
from ..types import C_INT
from ..types import C_LDOUBLE
from ..types import C_LLONG
from ..types import C_LONG
from ..types import C_UINT
from ..types import C_ULLONG
from ..types import C_ULONG
from ..types import CType


##


_SIMPLE_ESCAPES: ta.Mapping[str, int] = frozendict({
    'a': 7,
    'b': 8,
    'f': 12,
    'n': 10,
    'r': 13,
    't': 9,
    'v': 11,
    '\\': 92,
    "'": 39,
    '"': 34,
    '?': 63,
})


def decode_c_escapes(raw: str) -> bytes:
    """Decode C escape sequences inside a char or string literal body into raw bytes."""

    out = bytearray()
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch != '\\':
            out.extend(ch.encode('utf-8'))
            i += 1
            continue
        i += 1
        if i >= n:
            raise LowerError('unterminated escape sequence in literal')
        esc = raw[i]
        if esc in _SIMPLE_ESCAPES:
            out.append(_SIMPLE_ESCAPES[esc])
            i += 1
        elif esc == 'x':
            i += 1
            start = i
            while i < n and raw[i] in '0123456789abcdefABCDEF':
                i += 1
            if i == start:
                raise LowerError('invalid hex escape sequence')
            out.append(int(raw[start:i], 16) & 0xFF)
        elif '0' <= esc <= '7':
            start = i
            end = min(n, i + 3)
            while i < end and '0' <= raw[i] <= '7':
                i += 1
            out.append(int(raw[start:i], 8) & 0xFF)
        elif esc == 'u' and i + 5 <= n:
            cp = int(raw[i + 1:i + 5], 16)
            out.extend(chr(cp).encode('utf-8'))
            i += 5
        elif esc == 'U' and i + 9 <= n:
            cp = int(raw[i + 1:i + 9], 16)
            out.extend(chr(cp).encode('utf-8'))
            i += 9
        elif esc == '\n':
            i += 1
        else:
            out.extend(esc.encode('utf-8'))
            i += 1
    return bytes(out)


def decode_c_codepoints(raw: str) -> list[int]:
    """Decode C escape sequences inside a wide/UTF-16/UTF-32 literal body into Unicode code points."""

    out: list[int] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch != '\\':
            out.append(ord(ch))
            i += 1
            continue
        i += 1
        if i >= n:
            raise LowerError('unterminated escape sequence in literal')
        esc = raw[i]
        if esc in _SIMPLE_ESCAPES:
            out.append(_SIMPLE_ESCAPES[esc])
            i += 1
        elif esc == 'x':
            i += 1
            start = i
            while i < n and raw[i] in '0123456789abcdefABCDEF':
                i += 1
            if i == start:
                raise LowerError('invalid hex escape sequence')
            out.append(int(raw[start:i], 16) & 0xFFFFFFFF)
        elif '0' <= esc <= '7':
            start = i
            end = min(n, i + 3)
            while i < end and '0' <= raw[i] <= '7':
                i += 1
            out.append(int(raw[start:i], 8))
        elif esc == 'u' and i + 5 <= n:
            out.append(int(raw[i + 1:i + 5], 16))
            i += 5
        elif esc == 'U' and i + 9 <= n:
            out.append(int(raw[i + 1:i + 9], 16))
            i += 9
        elif esc == '\n':
            i += 1
        else:
            out.append(ord(esc))
            i += 1
    return out


def _strip_string_prefix(raw: str) -> tuple[str, str]:
    s = raw.strip()
    pfx = ''
    if s.startswith('u8"'):
        pfx, s = 'u8', s[2:]
    elif s.startswith(('L"', 'u"', 'U"')):
        pfx, s = s[0], s[1:]
    if len(s) < 2 or s[0] != '"' or s[-1] != '"':
        raise LowerError(f'malformed string literal: {raw!r}')
    return pfx, s[1:-1]


def parse_string_literal(raw: str) -> bytes:
    """Parse one narrow C string literal token (including surrounding quotes)."""

    _, body = _strip_string_prefix(raw)
    return decode_c_escapes(body)


def parse_string_parts(parts: ta.Sequence[str]) -> bytes:
    """Concatenate and decode a sequence of adjacent narrow C string literal tokens."""

    return b''.join(parse_string_literal(p) for p in parts)


def parse_string_parts_typed(parts: ta.Sequence[str]) -> tuple[bytes, int]:
    """
    Concatenate and decode adjacent C string literal tokens, returning `(raw_bytes_without_nul, elem_size)`.

    `L"..."` / `U"..."` encode 4-byte little-endian `wchar_t`/`char32_t` units (`elem_size = 4`),
    `u"..."` encodes 2-byte UTF-16LE units (`elem_size = 2`), and `"..."`/`u8"..."` encode 1-byte units.
    """

    elem_size = 1
    bodies: list[str] = []
    for p in parts:
        pfx, body = _strip_string_prefix(p)
        if pfx in ('L', 'U'):
            elem_size = 4
        elif pfx == 'u' and elem_size < 4:
            elem_size = 2
        bodies.append(body)

    if elem_size == 1:
        return b''.join(decode_c_escapes(b) for b in bodies), 1

    cps: list[int] = []
    for b in bodies:
        cps.extend(decode_c_codepoints(b))
    if elem_size == 4:
        return b''.join(struct.pack('<I', cp & 0xFFFFFFFF) for cp in cps), 4
    # UTF-16LE (char16_t)
    buf = bytearray()
    for cp in cps:
        if cp <= 0xFFFF:
            buf.extend(struct.pack('<H', cp))
        else:
            cp -= 0x10000
            buf.extend(struct.pack('<HH', 0xD800 | (cp >> 10), 0xDC00 | (cp & 0x3FF)))
    return bytes(buf), 2


def parse_char_literal(raw: str, *, char_signed: bool = True) -> int:
    s = raw.strip()
    is_wide = False
    if s.startswith(("L'", "u'", "U'")):
        is_wide = True
        s = s[1:]
    if len(s) < 2 or s[0] != "'" or s[-1] != "'":
        raise LowerError(f'malformed char literal: {raw!r}')
    if is_wide:
        cps = decode_c_codepoints(s[1:-1])
        if not cps:
            raise LowerError(f'empty char literal: {raw!r}')
        return cps[-1]
    bs = decode_c_escapes(s[1:-1])
    if not bs:
        raise LowerError(f'empty char literal: {raw!r}')
    if len(bs) == 1:
        b = bs[0]
        return b - 256 if (char_signed and b >= 128) else b
    val = 0
    for b in bs:
        val = (val << 8) | b
    if val >= (1 << 31):
        val -= 1 << 32
    return val


def parse_int_literal(raw: str, target: TargetSpec) -> tuple[int, CType]:
    s = raw.strip()
    unsigned = False
    long_count = 0
    while s and s[-1] in 'uUlL':
        ch = s[-1]
        s = s[:-1]
        if ch in 'uU':
            unsigned = True
        else:
            long_count += 1

    s_clean = s.replace("'", '')
    is_decimal = True
    try:
        if s_clean.startswith(('0x', '0X')):
            val = int(s_clean, 16)
            is_decimal = False
        elif s_clean.startswith(('0b', '0B')):
            val = int(s_clean, 2)
            is_decimal = False
        elif len(s_clean) > 1 and s_clean.startswith('0'):
            val = int(s_clean, 8)
            is_decimal = False
        else:
            val = int(s_clean, 10)
    except ValueError as exc:
        raise LowerError(f'invalid integer literal: {raw!r}') from exc

    # C11 6.4.4.1 integer constant typing rules for LP64.
    int_max = (1 << (target.int_size * 8 - 1)) - 1
    uint_max = (1 << (target.int_size * 8)) - 1
    long_max = (1 << (target.long_size * 8 - 1)) - 1

    if long_count >= 2:
        return val, C_ULLONG if unsigned or (not is_decimal and val > long_max) else C_LLONG
    if long_count == 1:
        return val, C_ULONG if unsigned or (not is_decimal and val > long_max) else C_LONG
    if unsigned:
        if val <= uint_max:
            return val, C_UINT
        return val, C_ULONG
    if val <= int_max:
        return val, C_INT
    if not is_decimal and val <= uint_max:
        return val, C_UINT
    if val <= long_max:
        return val, C_LONG
    return val, C_ULONG


def trunc_f32(val: float) -> float:
    """Round a Python binary64 float to IEEE-754 binary32, saturating overflow to signed infinity."""

    try:
        return struct.unpack('<f', struct.pack('<f', val))[0]
    except OverflowError:
        return math.copysign(math.inf, val)


def parse_float_literal(raw: str) -> tuple[float, CType]:
    s = raw.strip().replace("'", '')
    s_low = s.lower()
    ty: CType = C_DOUBLE
    for sfx, sty in (
        ('f128x', C_LDOUBLE),
        ('f128', C_LDOUBLE),
        ('f64x', C_LDOUBLE),
        ('f32x', C_DOUBLE),
        ('f64', C_DOUBLE),
        ('f32', C_FLOAT),
        ('f16', C_FLOAT),
        ('l', C_LDOUBLE),
        ('f', C_FLOAT),
        ('d', C_DOUBLE),
    ):
        if s_low.endswith(sfx):
            ty = sty
            s = s[:-len(sfx)]
            break
    try:
        val = float.fromhex(s) if s.startswith(('0x', '0X')) else float(s)
    except ValueError as exc:
        raise LowerError(f'invalid floating-point literal: {raw!r}') from exc
    if ty is C_FLOAT:
        val = trunc_f32(val)
    return val, ty
