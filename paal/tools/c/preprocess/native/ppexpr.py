"""C11 §6.10.1 `#if` / `#elif` 64-bit signed/unsigned integer constant expression evaluator."""
import typing as ta

from ...errors import PreprocessError
from ...errors import SourceLocation
from ...frontend.literals import parse_char_literal
from .pptok import PpKind
from .pptok import PpTok


##


_MASK64 = 0xFFFFFFFFFFFFFFFF
_SIGN64 = 0x8000000000000000


def _to_s64(v: int) -> int:
    raw = v & _MASK64
    return raw - 0x10000000000000000 if raw >= _SIGN64 else raw


def _to_u64(v: int) -> int:
    return v & _MASK64


def _norm(v: int, unsigned: bool) -> tuple[int, bool]:
    return (_to_u64(v), True) if unsigned else (_to_s64(v), False)


def _parse_pp_int(raw: str) -> tuple[int, bool]:
    s = raw.strip()
    unsigned = False
    while s and s[-1] in 'uUlL':
        if s[-1] in 'uU':
            unsigned = True
        s = s[:-1]
    s = s.replace("'", '')
    try:
        if s.startswith(('0x', '0X')):
            val = int(s, 16)
        elif s.startswith(('0b', '0B')):
            val = int(s, 2)
        elif len(s) > 1 and s.startswith('0'):
            val = int(s, 8)
        else:
            val = int(s, 10)
    except ValueError as exc:
        raise PreprocessError(f'invalid integer constant in #if: {raw!r}') from exc
    if val >= _SIGN64:
        unsigned = True
    return _norm(val, unsigned)


class _ExprParser:
    def __init__(self, toks: ta.Sequence[PpTok], *, filename: str, line: int) -> None:
        super().__init__()

        self._toks = toks
        self._pos = 0
        self._filename = filename
        self._line = line
        self._skip = 0

    def _peek(self) -> PpTok | None:
        return self._toks[self._pos] if self._pos < len(self._toks) else None

    def _adv(self) -> PpTok:
        t = self._toks[self._pos]
        self._pos += 1
        return t

    def _match(self, text: str) -> bool:
        t = self._peek()
        if t is not None and t.text == text:
            self._pos += 1
            return True
        return False

    def parse(self) -> int:
        if not self._toks:
            return 0
        val, _ = self._parse_comma()
        return val

    def _parse_comma(self) -> tuple[int, bool]:
        res = self._parse_ternary()
        while self._match(','):
            res = self._parse_ternary()
        return res

    def _parse_ternary(self) -> tuple[int, bool]:
        cond, _ = self._parse_lor()
        if not self._match('?'):
            return cond, _
        if cond == 0:
            self._skip += 1
            try:
                tval, tu = self._parse_comma()
            finally:
                self._skip -= 1
        else:
            tval, tu = self._parse_comma()
        if not self._match(':'):
            raise PreprocessError('expected ":" in #if ternary', location=SourceLocation(self._filename, self._line))
        if cond != 0:
            self._skip += 1
            try:
                fval, fu = self._parse_ternary()
            finally:
                self._skip -= 1
        else:
            fval, fu = self._parse_ternary()
        u = tu or fu
        return _norm(tval if cond != 0 else fval, u)

    def _parse_lor(self) -> tuple[int, bool]:
        lv, lu = self._parse_land()
        while self._match('||'):
            if lv != 0:
                self._skip += 1
                try:
                    rv, _ = self._parse_land()
                finally:
                    self._skip -= 1
            else:
                rv, _ = self._parse_land()
            lv = 1 if (lv != 0 or rv != 0) else 0
            lu = False
        return lv, lu

    def _parse_land(self) -> tuple[int, bool]:
        lv, lu = self._parse_bor()
        while self._match('&&'):
            if lv == 0:
                self._skip += 1
                try:
                    rv, _ = self._parse_bor()
                finally:
                    self._skip -= 1
            else:
                rv, _ = self._parse_bor()
            lv = 1 if (lv != 0 and rv != 0) else 0
            lu = False
        return lv, lu

    def _parse_bor(self) -> tuple[int, bool]:
        lv, lu = self._parse_bxor()
        while self._match('|'):
            rv, ru = self._parse_bxor()
            lv, lu = _norm(_to_u64(lv) | _to_u64(rv), lu or ru)
        return lv, lu

    def _parse_bxor(self) -> tuple[int, bool]:
        lv, lu = self._parse_band()
        while self._match('^'):
            rv, ru = self._parse_band()
            lv, lu = _norm(_to_u64(lv) ^ _to_u64(rv), lu or ru)
        return lv, lu

    def _parse_band(self) -> tuple[int, bool]:
        lv, lu = self._parse_eq()
        while self._match('&'):
            rv, ru = self._parse_eq()
            lv, lu = _norm(_to_u64(lv) & _to_u64(rv), lu or ru)
        return lv, lu

    def _parse_eq(self) -> tuple[int, bool]:
        lv, lu = self._parse_rel()
        while True:
            if self._match('=='):
                rv, ru = self._parse_rel()
                u = lu or ru
                a, _ = _norm(lv, u)
                b, _ = _norm(rv, u)
                lv, lu = (1 if a == b else 0), False
            elif self._match('!='):
                rv, ru = self._parse_rel()
                u = lu or ru
                a, _ = _norm(lv, u)
                b, _ = _norm(rv, u)
                lv, lu = (1 if a != b else 0), False
            else:
                return lv, lu

    def _parse_rel(self) -> tuple[int, bool]:
        lv, lu = self._parse_shift()
        while True:
            t = self._peek()
            if t is None or t.text not in ('<', '<=', '>', '>='):
                return lv, lu
            op = self._adv().text
            rv, ru = self._parse_shift()
            u = lu or ru
            a, _ = _norm(lv, u)
            b, _ = _norm(rv, u)
            if op == '<':
                res = a < b
            elif op == '<=':
                res = a <= b
            elif op == '>':
                res = a > b
            else:
                res = a >= b
            lv, lu = (1 if res else 0), False

    def _parse_shift(self) -> tuple[int, bool]:
        lv, lu = self._parse_add()
        while True:
            if self._match('<<'):
                rv, _ = self._parse_add()
                sh = rv & 63
                lv, lu = _norm(_to_u64(lv) << sh, lu)
            elif self._match('>>'):
                rv, _ = self._parse_add()
                sh = rv & 63
                if lu:
                    lv, lu = _norm(_to_u64(lv) >> sh, True)
                else:
                    lv, lu = _norm(_to_s64(lv) >> sh, False)
            else:
                return lv, lu

    def _parse_add(self) -> tuple[int, bool]:
        lv, lu = self._parse_mul()
        while True:
            if self._match('+'):
                rv, ru = self._parse_mul()
                lv, lu = _norm(lv + rv, lu or ru)
            elif self._match('-'):
                rv, ru = self._parse_mul()
                lv, lu = _norm(lv - rv, lu or ru)
            else:
                return lv, lu

    def _parse_mul(self) -> tuple[int, bool]:
        lv, lu = self._parse_unary()
        while True:
            t = self._peek()
            if t is None or t.text not in ('*', '/', '%'):
                return lv, lu
            op = self._adv().text
            rv, ru = self._parse_unary()
            u = lu or ru
            a, _ = _norm(lv, u)
            b, _ = _norm(rv, u)
            if op == '*':
                lv, lu = _norm(a * b, u)
            elif op == '/':
                if b == 0:
                    if self._skip > 0:
                        lv, lu = _norm(0, u)
                        continue
                    raise PreprocessError(
                        'division by zero in #if',
                        location=SourceLocation(self._filename, self._line),
                    )

                if u:
                    lv, lu = _norm(a // b, True)
                else:
                    q = abs(a) // abs(b)
                    if (a < 0) != (b < 0):
                        q = -q
                    lv, lu = _norm(q, False)

            else:
                if b == 0:
                    if self._skip > 0:
                        lv, lu = _norm(0, u)
                        continue
                    raise PreprocessError('modulo by zero in #if', location=SourceLocation(self._filename, self._line))

                if u:
                    lv, lu = _norm(a % b, True)
                else:
                    q = abs(a) // abs(b)
                    if (a < 0) != (b < 0):
                        q = -q
                    lv, lu = _norm(a - q * b, False)

    def _parse_unary(self) -> tuple[int, bool]:
        if self._match('+'):
            return self._parse_unary()
        if self._match('-'):
            v, u = self._parse_unary()
            return _norm(-v, u)
        if self._match('~'):
            v, u = self._parse_unary()
            return _norm(~v, u)
        if self._match('!'):
            v, _ = self._parse_unary()
            return (1 if v == 0 else 0), False
        return self._parse_primary()

    def _parse_primary(self) -> tuple[int, bool]:
        t = self._peek()
        if t is None:
            raise PreprocessError(
                'unexpected end of #if expression',
                location=SourceLocation(self._filename, self._line),
            )
        if self._match('('):
            res = self._parse_comma()
            if not self._match(')'):
                raise PreprocessError(
                    'expected ")" in #if expression',
                    location=SourceLocation(self._filename, self._line),
                )
            return res
        self._adv()
        if t.kind is PpKind.NUMBER:
            return _parse_pp_int(t.text)
        if t.kind is PpKind.CHAR:
            return _norm(parse_char_literal(t.text), False)
        if t.kind is PpKind.IDENT:
            # Remaining undefined identifiers evaluate to 0 per C11 §6.10.1/4.
            return 0, False
        raise PreprocessError(
            f'unexpected token {t.text!r} in #if expression',
            location=SourceLocation(self._filename, self._line),
        )


def eval_pp_expr(toks: ta.Sequence[PpTok], *, filename: str, line: int) -> int:
    """Evaluate a macro-expanded `#if` / `#elif` token sequence as a 64-bit integer."""

    return _ExprParser(toks, filename=filename, line=line).parse()
