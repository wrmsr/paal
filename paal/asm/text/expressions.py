"""
Integer expressions in operand text, as gas evaluates them: integer literals combined with unary ``-`` / ``+`` / ``~``,
then ``*`` ``<<`` ``>>`` (gas binds these tighter than addition), then ``+`` / ``-``, with parentheses. qbe emits
two such forms - ``$N>>32`` and ``4+-8(%rbp)``, the halves of a 64-bit constant stored to a stack slot - and nothing
else; anything that is not a pure integer expression (a symbol, say) is not evaluated here.
"""
import re


##


_TOKEN_PAT = re.compile(r'\s*(?:([0-9][0-9A-Za-z_]*)|(<<|>>|[-+~*()]))')


class _NotAnIntExpression(Exception):  # noqa: N818
    pass


def _tokens(text: str) -> list[int | str]:
    out: list[int | str] = []
    pos = 0
    text = text.rstrip()
    while pos < len(text):
        m = _TOKEN_PAT.match(text, pos)
        if m is None:
            raise _NotAnIntExpression
        num, op = m.groups()
        if num is not None:
            try:
                out.append(int(num, 0))
            except ValueError:
                raise _NotAnIntExpression from None
        else:
            out.append(op)
        pos = m.end()
    return out


class _Evaluator:
    def __init__(self, tokens: list[int | str]) -> None:
        super().__init__()

        self._toks = tokens
        self._pos = 0

    def _peek(self) -> int | str | None:
        return self._toks[self._pos] if self._pos < len(self._toks) else None

    def _next(self) -> int | str:
        if self._pos >= len(self._toks):
            raise _NotAnIntExpression
        t = self._toks[self._pos]
        self._pos += 1
        return t

    def _unary(self) -> int:
        t = self._next()
        if t == '-':
            return -self._unary()
        if t == '+':
            return self._unary()
        if t == '~':
            return ~self._unary()
        if t == '(':
            v = self._additive()
            if self._next() != ')':
                raise _NotAnIntExpression
            return v
        if isinstance(t, int):
            return t
        raise _NotAnIntExpression

    def _multiplicative(self) -> int:
        v = self._unary()
        while (op := self._peek()) in ('*', '<<', '>>'):
            self._next()
            rhs = self._unary()
            if op == '*':
                v *= rhs
            elif not 0 <= rhs < 128:
                raise _NotAnIntExpression
            elif op == '<<':
                v <<= rhs
            else:
                v >>= rhs  # (arithmetic, as gas shifts its signed values)
        return v

    def _additive(self) -> int:
        v = self._multiplicative()
        while (op := self._peek()) in ('+', '-'):
            self._next()
            rhs = self._multiplicative()
            v = v + rhs if op == '+' else v - rhs
        return v

    def evaluate(self) -> int:
        v = self._additive()
        if self._pos != len(self._toks):
            raise _NotAnIntExpression
        return v


def eval_int_expression(text: str) -> int | None:
    """The value of an integer expression, or None when the text is not one (it names a symbol, or is malformed)."""

    s = text.strip()
    if not s:
        return None
    c0 = s[0]
    if '0' <= c0 <= '9':
        if s == '0':
            return 0
        if c0 != '0' and s.isascii() and s.isdigit():
            return int(s)
        if len(s) > 2 and c0 == '0' and s[1] in 'xXoObB':
            try:
                return int(s, 0)
            except ValueError:
                pass
    elif c0 == '-':
        if len(s) > 1 and (s[1] != '0' or len(s) == 2) and s[1:].isascii() and s[1:].isdigit():
            return -int(s[1:])
    elif c0 == '+':
        if len(s) > 1 and (s[1] != '0' or len(s) == 2) and s[1:].isascii() and s[1:].isdigit():
            return int(s[1:])
    elif c0 not in '(~':
        return None

    try:
        toks = _tokens(s)
        if not toks:
            return None
        return _Evaluator(toks).evaluate()
    except _NotAnIntExpression:
        return None
