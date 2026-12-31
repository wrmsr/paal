"""Pure-Python C11 + GNU C lexer with `#line` / `# N "file"` tracking and zero regex bottlenecks."""
import typing as ta

from ..errors import ParseError
from ..errors import SourceLocation
from .spans import SourceSpan
from .tokens import KEYWORDS
from .tokens import Token
from .tokens import TokenKind


##


_THREE_CHAR_OPS: ta.Mapping[str, TokenKind] = frozendict({
    '...': TokenKind.ELLIPSIS,
    '<<=': TokenKind.LSHIFT_ASSIGN,
    '>>=': TokenKind.RSHIFT_ASSIGN,
})

_TWO_CHAR_OPS: ta.Mapping[str, TokenKind] = frozendict({
    '->': TokenKind.ARROW,
    '++': TokenKind.INC,
    '--': TokenKind.DEC,
    '<<': TokenKind.LSHIFT,
    '>>': TokenKind.RSHIFT,
    '<=': TokenKind.LE,
    '>=': TokenKind.GE,
    '==': TokenKind.EQ,
    '!=': TokenKind.NE,
    '&&': TokenKind.LAND,
    '||': TokenKind.LOR,
    '*=': TokenKind.MUL_ASSIGN,
    '/=': TokenKind.DIV_ASSIGN,
    '%=': TokenKind.MOD_ASSIGN,
    '+=': TokenKind.ADD_ASSIGN,
    '-=': TokenKind.SUB_ASSIGN,
    '&=': TokenKind.AND_ASSIGN,
    '^=': TokenKind.XOR_ASSIGN,
    '|=': TokenKind.OR_ASSIGN,
})

_ONE_CHAR_OPS: ta.Mapping[str, TokenKind] = frozendict({
    '(': TokenKind.LPAREN,
    ')': TokenKind.RPAREN,
    '[': TokenKind.LBRACKET,
    ']': TokenKind.RBRACKET,
    '{': TokenKind.LBRACE,
    '}': TokenKind.RBRACE,
    '.': TokenKind.DOT,
    '&': TokenKind.AMP,
    '*': TokenKind.STAR,
    '+': TokenKind.PLUS,
    '-': TokenKind.MINUS,
    '~': TokenKind.TILDE,
    '!': TokenKind.BANG,
    '/': TokenKind.SLASH,
    '%': TokenKind.PERCENT,
    '<': TokenKind.LT,
    '>': TokenKind.GT,
    '^': TokenKind.CARET,
    '|': TokenKind.PIPE,
    '?': TokenKind.QUESTION,
    ':': TokenKind.COLON,
    ';': TokenKind.SEMI,
    '=': TokenKind.ASSIGN,
    ',': TokenKind.COMMA,
})

_HEX_DIGITS = frozenset('0123456789abcdefABCDEF')


def _is_ident_start(ch: str) -> bool:
    return ch.isalpha() or ch == '_' or ch == '$'


def _is_ident_cont(ch: str) -> bool:
    return ch.isalnum() or ch == '_' or ch == '$'


def _strip_pragma_comments(text: str) -> str:
    while '/*' in text:
        s = text.find('/*')
        e = text.find('*/', s + 2)
        if e < 0:
            text = text[:s]
            break
        text = text[:s] + ' ' + text[e + 2:]
    sl = text.find('//')
    if sl >= 0:
        text = text[:sl]
    return text.strip()


def _parse_pack_int(raw: str) -> int | None:
    try:
        v = int(raw, 0)
    except ValueError:
        return None
    if v == 0 or (v > 0 and (v & (v - 1)) == 0):
        return v
    return None


def _apply_pragma_pack(
        directive_line: str,
        cur_pack: int | None,
        pack_stack: list[tuple[str | None, int | None]],
) -> int | None:
    cleaned = _strip_pragma_comments(directive_line)
    rest = cleaned[len('pragma'):].lstrip()
    if not rest.startswith('pack'):
        return cur_pack

    after_pack = rest[len('pack'):].lstrip()
    if not after_pack.startswith('('):
        return cur_pack

    close = after_pack.rfind(')')
    if close < 0:
        return cur_pack

    inner = after_pack[1:close].strip()
    if not inner:
        return None

    args = [p.strip() for p in inner.split(',') if p.strip()]
    if not args:
        return None

    if len(args) == 1:
        a = args[0]
        if a == 'push':
            pack_stack.append((None, cur_pack))
            return cur_pack

        if a == 'pop':
            return pack_stack.pop()[1] if pack_stack else None

        if a == 'show':
            return cur_pack

        n = _parse_pack_int(a)
        if n is not None:
            return None if n == 0 else n
        return cur_pack

    cmd = args[0]
    if cmd == 'push':
        if len(args) == 2:
            n = _parse_pack_int(args[1])
            if n is not None:
                pack_stack.append((None, cur_pack))
                return None if n == 0 else n
            pack_stack.append((args[1], cur_pack))
            return cur_pack

        ident = args[1]
        n = _parse_pack_int(args[2])
        pack_stack.append((ident, cur_pack))
        if n is not None:
            return None if n == 0 else n
        return cur_pack

    if cmd == 'pop':
        if len(args) == 2:
            n = _parse_pack_int(args[1])
            if n is not None:
                if pack_stack:
                    pack_stack.pop()
                return None if n == 0 else n

            ident = args[1]
            for i in range(len(pack_stack) - 1, -1, -1):
                if pack_stack[i][0] == ident:
                    restored = pack_stack[i][1]
                    del pack_stack[i:]
                    return restored
            return cur_pack

        ident = args[1]
        n = _parse_pack_int(args[2])
        for i in range(len(pack_stack) - 1, -1, -1):
            if pack_stack[i][0] == ident:
                del pack_stack[i:]
                break
        if n is not None:
            return None if n == 0 else n
        return cur_pack

    return cur_pack


class CLexer:
    """Scans preprocessed C11 + GNU C source into `Token`s with accurate `SourceSpan`s."""

    def tokenize(self, source: str, *, filename: str = '<input>') -> list[Token]:
        tokens, _ = self.tokenize_with_pragmas(source, filename=filename)
        return tokens

    def tokenize_with_pragmas(
            self,
            source: str,
            *,
            filename: str = '<input>',
    ) -> tuple[list[Token], dict[int, int]]:
        tokens: list[Token] = []
        pack_aligns: dict[int, int] = {}
        cur_pack: int | None = None
        pack_stack: list[tuple[str | None, int | None]] = []
        src = source
        n = len(src)
        pos = 0
        line = 1
        col = 1
        cur_file = filename
        at_line_start = True

        while pos < n:
            ch = src[pos]

            # Whitespace & newlines.
            if ch == ' ' or ch == '\t' or ch == '\r' or ch == '\f' or ch == '\v':
                pos += 1
                col += 1
                continue
            if ch == '\n':
                pos += 1
                line += 1
                col = 1
                at_line_start = True
                continue

            # Line continuation backslash-newline.
            if ch == '\\' and pos + 1 < n and src[pos + 1] == '\n':
                pos += 2
                line += 1
                col = 1
                continue

            # Preprocessor line directives (`#line N "file"` or `# N "file" ...` or `#pragma ...`).
            if ch == '#' and at_line_start:
                end = src.find('\n', pos)
                if end < 0:
                    end = n

                directive_line = src[pos + 1:end].strip()
                new_line, new_file = self._parse_line_directive(directive_line)
                if new_line is not None:
                    line = new_line
                    if new_file is not None:
                        cur_file = new_file
                    pos = end + 1 if end < n else n
                    col = 1
                    at_line_start = True
                    continue

                if directive_line.startswith('pragma') and (
                    len(directive_line) == 6 or directive_line[6].isspace()
                ):
                    cur_pack = _apply_pragma_pack(directive_line, cur_pack, pack_stack)

                # Skip `#pragma`, `#ident`, etc.
                pos = end + 1 if end < n else n
                line += 1
                col = 1
                at_line_start = True
                continue

            # Comments (in case un-preprocessed source is fed directly).
            if ch == '/' and pos + 1 < n:
                nxt = src[pos + 1]

                if nxt == '/':
                    end = src.find('\n', pos + 2)
                    if end < 0:
                        pos = n
                    else:
                        pos = end
                    continue

                if nxt == '*':
                    close = src.find('*/', pos + 2)
                    if close < 0:
                        raise ParseError('unterminated block comment', location=SourceLocation(cur_file, line, col))
                    segment = src[pos:close + 2]
                    nl = segment.count('\n')
                    if nl:
                        line += nl
                        col = len(segment) - segment.rfind('\n')
                    else:
                        col += len(segment)
                    pos = close + 2
                    continue

            at_line_start = False
            start_line = line
            start_col = col

            # String & char literals with optional encoding prefix (`L`, `u`, `U`, `u8`).
            if (
                ch in ('"', "'") or
                (ch in ('L', 'u', 'U') and pos + 1 < n and src[pos + 1] in ('"', "'")) or
                (ch == 'u' and pos + 2 < n and src[pos + 1] == '8' and src[pos + 2] in ('"', "'"))
            ):
                tok, pos, line, col = self._scan_quoted(src, pos, cur_file, line, col)
                tokens.append(tok)
                continue

            # Identifiers and keywords.
            if _is_ident_start(ch):
                start = pos
                pos += 1
                while pos < n and _is_ident_cont(src[pos]):
                    pos += 1
                text = src[start:pos]
                col += pos - start
                kind = KEYWORDS.get(text, TokenKind.IDENT)
                if cur_pack is not None and kind in (TokenKind.KW_STRUCT, TokenKind.KW_UNION):
                    pack_aligns[len(tokens)] = cur_pack
                tokens.append(Token(kind, text, SourceSpan(cur_file, start_line, start_col, line, col)))
                continue

            # Numeric literals (decimal, hex, octal, binary, decimal/hex floats including `.5`).
            if ch.isdigit() or (ch == '.' and pos + 1 < n and src[pos + 1].isdigit()):
                tok, pos, col = self._scan_number(src, pos, cur_file, line, col)
                tokens.append(tok)
                continue

            # 3-char, 2-char, 1-char punctuators.
            if pos + 3 <= n:
                op3 = _THREE_CHAR_OPS.get(src[pos:pos + 3])
                if op3 is not None:
                    text = src[pos:pos + 3]
                    pos += 3
                    col += 3
                    tokens.append(Token(op3, text, SourceSpan(cur_file, start_line, start_col, line, col)))
                    continue

            if pos + 2 <= n:
                op2 = _TWO_CHAR_OPS.get(src[pos:pos + 2])
                if op2 is not None:
                    text = src[pos:pos + 2]
                    pos += 2
                    col += 2
                    tokens.append(Token(op2, text, SourceSpan(cur_file, start_line, start_col, line, col)))
                    continue

            op1 = _ONE_CHAR_OPS.get(ch)
            if op1 is not None:
                pos += 1
                col += 1
                tokens.append(Token(op1, ch, SourceSpan(cur_file, start_line, start_col, line, col)))
                continue

            raise ParseError(f'unexpected character {ch!r}', location=SourceLocation(cur_file, line, col))

        tokens.append(Token(TokenKind.EOF, '', SourceSpan(cur_file, line, col, line, col)))
        return tokens, pack_aligns

    def _parse_line_directive(self, body: str) -> tuple[int | None, str | None]:
        parts = body.split()
        if not parts:
            return None, None

        idx = 0
        if parts[0] == 'line':
            idx = 1
        if idx >= len(parts) or not parts[idx].isdigit():
            return None, None

        new_line = int(parts[idx])
        new_file: str | None = None
        if idx + 1 < len(parts) and parts[idx + 1].startswith('"'):
            qstart = body.find('"')
            qend = body.find('"', qstart + 1)
            if qstart >= 0 and qend > qstart:
                new_file = body[qstart + 1:qend]

        return new_line, new_file

    def _scan_quoted(
            self,
            src: str,
            pos: int,
            cur_file: str,
            line: int,
            col: int,
    ) -> tuple[Token, int, int, int]:
        n = len(src)
        start = pos
        start_line = line
        start_col = col

        if src[pos] == 'u' and pos + 1 < n and src[pos + 1] == '8':
            pos += 2
            col += 2
        elif src[pos] in ('L', 'u', 'U'):
            pos += 1
            col += 1

        quote = src[pos]
        pos += 1
        col += 1
        while pos < n:
            ch = src[pos]

            if ch == '\\':
                if pos + 1 >= n:
                    break

                if src[pos + 1] == '\n':
                    pos += 2
                    line += 1
                    col = 1
                else:
                    pos += 2
                    col += 2

                continue

            if ch == quote:
                pos += 1
                col += 1
                text = src[start:pos]
                kind = TokenKind.STR_LIT if quote == '"' else TokenKind.CHAR_LIT
                return Token(kind, text, SourceSpan(cur_file, start_line, start_col, line, col)), pos, line, col

            if ch == '\n':
                raise ParseError('unterminated literal', location=SourceLocation(cur_file, start_line, start_col))

            pos += 1
            col += 1

        raise ParseError('unterminated literal at EOF', location=SourceLocation(cur_file, start_line, start_col))

    def _scan_number(
            self,
            src: str,
            pos: int,
            cur_file: str,
            line: int,
            col: int,
    ) -> tuple[Token, int, int]:
        n = len(src)
        start = pos
        start_col = col
        is_float = False
        is_hex = False

        if src[pos] == '0' and pos + 1 < n and src[pos + 1] in ('x', 'X'):
            is_hex = True

            pos += 2
            while pos < n and (src[pos] in _HEX_DIGITS or src[pos] == "'"):
                pos += 1

            if pos < n and src[pos] == '.':
                is_float = True
                pos += 1
                while pos < n and (src[pos] in _HEX_DIGITS or src[pos] == "'"):
                    pos += 1

            if pos < n and src[pos] in ('p', 'P'):
                is_float = True
                pos += 1
                if pos < n and src[pos] in ('+', '-'):
                    pos += 1
                while pos < n and (src[pos].isdigit() or src[pos] == "'"):
                    pos += 1

        elif src[pos] == '0' and pos + 1 < n and src[pos + 1] in ('b', 'B'):
            pos += 2
            while pos < n and src[pos] in ('0', '1', "'"):
                pos += 1

        else:
            while pos < n and (src[pos].isdigit() or src[pos] == "'"):
                pos += 1

            if pos < n and src[pos] == '.':
                is_float = True
                pos += 1
                while pos < n and (src[pos].isdigit() or src[pos] == "'"):
                    pos += 1

            if pos < n and src[pos] in ('e', 'E'):
                is_float = True
                pos += 1
                if pos < n and src[pos] in ('+', '-'):
                    pos += 1
                while pos < n and (src[pos].isdigit() or src[pos] == "'"):
                    pos += 1

        # Consume integer/float suffixes (`u`, `l`, `ll`, `f`, `d`, `f32`, `f64`, `f128`, `i`, `j`).
        while pos < n and (src[pos].isalnum() or src[pos] == '_'):
            if not is_hex and src[pos] in ('f', 'F') and is_float:
                pos += 1
                continue
            pos += 1

        text = src[start:pos]
        col += pos - start
        kind = TokenKind.FLOAT_LIT if is_float else TokenKind.INT_LIT
        return Token(kind, text, SourceSpan(cur_file, line, start_col, line, col)), pos, col
