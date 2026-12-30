"""C literal parsing (integers, characters, floats, and escaped string literals)."""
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


_SIMPLE_ESCAPES: ta.Mapping[str, int] = {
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
}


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
        elif esc == '\n':
            i += 1
        else:
            out.extend(esc.encode('utf-8'))
            i += 1
    return bytes(out)


def parse_string_literal(raw: str) -> bytes:
    """Parse one C string literal token (including surrounding quotes)."""

    s = raw.strip()
    if s.startswith(('L"', 'u"', 'U"')):
        s = s[1:]
    elif s.startswith('u8"'):
        s = s[2:]
    if len(s) < 2 or s[0] != '"' or s[-1] != '"':
        raise LowerError(f'malformed string literal: {raw!r}')
    return decode_c_escapes(s[1:-1])


def parse_string_parts(parts: ta.Sequence[str]) -> bytes:
    """Concatenate and decode a sequence of adjacent C string literal tokens."""

    return b''.join(parse_string_literal(p) for p in parts)


def parse_char_literal(raw: str) -> int:
    s = raw.strip()
    if s.startswith(("L'", "u'", "U'")):
        s = s[1:]
    if len(s) < 2 or s[0] != "'" or s[-1] != "'":
        raise LowerError(f'malformed char literal: {raw!r}')
    bs = decode_c_escapes(s[1:-1])
    if not bs:
        raise LowerError(f'empty char literal: {raw!r}')
    val = 0
    for b in bs:
        val = (val << 8) | b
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


def parse_float_literal(raw: str) -> tuple[float, CType]:
    s = raw.strip()
    ty: CType = C_DOUBLE
    if s.endswith(('f', 'F')):
        ty = C_FLOAT
        s = s[:-1]
    elif s.endswith(('l', 'L')):
        ty = C_LDOUBLE
        s = s[:-1]
    if s.startswith(('0x', '0X')):
        return float.fromhex(s), ty
    return float(s), ty
