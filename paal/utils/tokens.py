r"""
Lossless Python 3.15+ source edits. All positions describe the original input.

>>> s = Source('π = old( 1 )  # old\r\n')
>>> s.rewrite((t, 'new') for t in s.tokens if t.name == 'NAME' and t.src == 'old')
'π = new( 1 )  # old\r\n'
>>> call = s.tree.body[0].value
>>> s.rewrite([(call.func, 'longer'), (call.args[0], '2')])
'π = longer( 2 )  # old\r\n'

>>> s = Source('from pkg.util import (\n    x,  # keep\n)\n')
>>> ts = list(ignore_ws(s.tokens_for(s.tree.body[0]), drop_nl=True))
>>> match_toks(ts, ['from', ('NAME', None), '.', 'util', 'import'])
True
>>> s.rewrite([(s.span(ts[1], ts[3]), '.util')])
'from .util import (\n    x,  # keep\n)\n'

>>> raw = b'\xef\xbb\xbf# header\r\nx = 1 \\\r\n\t+ 2  # keep'
>>> s = Source.from_bytes(raw)
>>> join_lines(logical_lines(s.tokens)) == s.text
True
>>> s.rewrite_bytes([(s.span(s.tree.body[0]).before, '# inserted\r\n')]) == raw.replace(b'x', b'# inserted\r\nx')
True

For files, use Source.from_bytes and rewrite_bytes to retain the encoding, BOM and line endings.
For free-form splicing, edit the list returned by src_to_tokens, insert synthetic Token(name, src) objects
and join with tokens_to_src. Retokenize after editing. Only the tree property requires a parse.
"""
import ast
import bisect
import dataclasses as dc
import functools
import io
import itertools
import keyword
import re
import token
import tokenize
import typing as ta


type Tokens = ta.Sequence[Token]
type TokensIterable = ta.Iterable[Token]
type Pattern = str | tuple[str | None, str | tuple[str, ...] | None]
type Target = Token | Span | ast.AST
type Edit = tuple[Target, str]


##


class Offset(ta.NamedTuple):
    line: int | None = None
    utf8_byte_offset: int | None = None


class Span(ta.NamedTuple):
    """Half-open character indices into the original str."""

    start: int
    end: int

    @property
    def before(self) -> Span:
        return Span(self.start, self.start)

    @property
    def after(self) -> Span:
        return Span(self.end, self.end)


@dc.dataclass(frozen=True, slots=True)
class Token:
    """One original spelling. line is one-based, utf8_byte_offset is zero-based and start is a str index."""

    name: str
    src: str
    line: int | None = None
    utf8_byte_offset: int | None = None
    start: int = -1  # Synthetic tokens have no source span.

    @property
    def end(self) -> int:
        return self.start + len(self.src)

    @property
    def offset(self) -> Offset:
        return Offset(self.line, self.utf8_byte_offset)


ESCAPED_NL = 'ESCAPED_NL'

UNIMPORTANT_WS = 'UNIMPORTANT_WS'

NON_CODING_TOKENS = frozenset((
    'COMMENT',
    'NL',
    ESCAPED_NL,
    UNIMPORTANT_WS,
))

WS_NAMES = frozenset((
    'COMMENT',
    'NEWLINE',
    'INDENT',
    'DEDENT',
    'ENDMARKER',
    UNIMPORTANT_WS,
))

_NL = re.compile(r'\r\n?|\n')
_GAP = re.compile(r'[ \t\f]+|\\(?:\r\n?|\n)')


def _line_ends(text: str) -> ta.Iterator[int]:
    # str.splitlines() would also split on form feeds.
    for m in _NL.finditer(text):
        yield m.end()
    yield len(text)  # Sentinel for the implicit final newline.


def iter_src_to_tokens(text: str) -> ta.Iterator[Token]:
    starts = [0]
    ends = _line_ends(text)

    def readline() -> str:
        start = starts[-1]
        end = next(ends, len(text))
        starts.append(end)
        return text[start:end].replace('\r\n', '\n').replace('\r', '\n')

    row = prev = byte_col = 0

    def emit(name: str, line: int, a: int, b: int) -> Token:
        nonlocal row, prev, byte_col

        if text.isascii():
            byte_col = a - starts[line - 1]
        else:
            if row != line:
                row, prev, byte_col = line, starts[line - 1], 0
            byte_col += len(text[prev:a].encode())
            prev = a
        return Token(name, text[a:b], line, byte_col, a)

    pos = 0
    middle = None
    for t in tokenize.generate_tokens(readline):
        line, col = t.start
        start = starts[line - 1] + col

        # A literal chunk runs right up to the next token. Its reported end can omit a doubled brace.
        if middle is not None:
            yield emit(token.tok_name[middle.type], middle.start[0], pos, start)
            middle = None
            pos = start

        while pos < start:
            if (m := _GAP.match(text, pos, start)) is None:
                raise ValueError('Unexpected gap in token stream', pos, start)
            name = ESCAPED_NL if text[pos] == '\\' else UNIMPORTANT_WS
            yield emit(name, bisect.bisect_right(starts, pos), pos, m.end())
            pos = m.end()

        if t.type in (token.FSTRING_MIDDLE, token.TSTRING_MIDDLE):
            middle = t
            continue

        # Only the tokenizer sees normalized newlines. Never copy its spelling into the output.
        end_line, end_col = t.end
        end = starts[line] if t.type in (token.NEWLINE, token.NL) else starts[end_line - 1] + end_col
        if pos != start or not start <= end <= len(text):
            raise ValueError('Invalid token span', t)
        yield emit(token.tok_name[t.type], line, start, end)
        pos = end

    if pos != len(text):
        raise ValueError('Incomplete token stream', pos)


def src_to_tokens(text: str) -> list[Token]:
    return list(iter_src_to_tokens(text))


def tokens_to_src(ts: TokensIterable) -> str:
    return ''.join(t.src for t in ts)


join_toks = tokens_to_src


##
# Selections


def is_ws(t: Token) -> bool:
    return t.name in WS_NAMES


def ignore_ws(
        ts: TokensIterable,
        *,
        keep: ta.Container[str] = (),
        drop_nl: bool = False,
) -> ta.Iterator[Token]:
    """Keep continuation newlines by default. Explicit keep entries always win."""

    if isinstance(keep, str):
        raise TypeError(keep)
    for t in ts:
        if t.name in keep or not (is_ws(t) or (drop_nl and t.name in ('NL', ESCAPED_NL))):
            yield t


def ignore_ws_(ts: TokensIterable, *, keep: ta.Container[str] = (), drop_nl: bool = False) -> list[Token]:
    return list(ignore_ws(ts, keep=keep, drop_nl=drop_nl))


def split_lines(ts: TokensIterable) -> list[list[Token]]:
    """Group by starting line, keeping multiline tokens intact."""

    return [list(group) for _, group in itertools.groupby(ts, key=lambda t: t.line)]


def split_lines_dense(ts: TokensIterable) -> list[list[Token]]:
    """Group by starting line, leaving empty groups for skipped lines so that line n is at index n - 1."""

    out: list[list[Token]] = []
    for t in ts:
        if t.line is None or t.line < 1:
            raise ValueError('Missing line', t)
        while len(out) < t.line:
            out.append([])
        out[t.line - 1].append(t)
    return out


def logical_lines(ts: TokensIterable) -> ta.Iterator[list[Token]]:
    """Group continuations. Standalone comments, blank lines and trailing EOF markers get separate groups."""

    line: list[Token] = []
    code = False
    for t in ts:
        line.append(t)
        if t.name == 'NEWLINE' or (t.name == 'NL' and not code):
            yield line
            line, code = [], False
        elif not is_ws(t) and t.name not in NON_CODING_TOKENS:
            code = True
    if line:
        yield line


def join_lines(lines: ta.Iterable[TokensIterable]) -> str:
    return tokens_to_src(itertools.chain.from_iterable(lines))


def match_toks(ts: TokensIterable, pat: ta.Iterable[Pattern], *, full: bool = False) -> bool:
    """Match a prefix of spellings or (kind, spelling) pairs. None is a wildcard, a tuple gives alternatives."""

    it = iter(ts)
    for part in pat:
        t = next(it, None)
        if t is None:
            return False
        name, src = (None, part) if isinstance(part, str) else part
        if name is not None and name != t.name:
            return False
        if src is not None and (t.src not in src if isinstance(src, tuple) else t.src != src):
            return False
    return not full or next(it, None) is None


def reversed_enumerate(ts: Tokens) -> ta.Iterator[tuple[int, Token]]:
    for i in reversed(range(len(ts))):
        yield i, ts[i]


##
# Literals


def parse_string_literal(text: str) -> tuple[str, str]:
    """Return the prefix and the still-quoted spelling."""

    if (m := re.match(r"""[a-zA-Z]*(?=['"])""", text)) is None:
        raise ValueError(text)
    return m[0], text[m.end():]


def split_string_literal(text: str) -> tuple[str, str, str]:
    """Return prefix, opening delimiter and raw body, without parsing escapes."""

    prefix, quoted = parse_string_literal(text)
    quote = quoted[0] * (3 if quoted.startswith(quoted[0] * 3) else 1)
    if len(quoted) < 2 * len(quote) or not quoted.endswith(quote):
        raise ValueError(text)
    return prefix, quote, quoted[len(quote):-len(quote)]


def curly_escape(text: str, *, raw: bool = False) -> str:
    r"""Escape braces in a literal's source body for f/t strings. Preserve active \N{...} escapes."""

    if raw:
        return text.replace('{', '{{').replace('}', '}}')
    return re.sub(r'\\\\|\\N\{[^}]*\}|[{}]', lambda m: m[0] * 2 if len(m[0]) == 1 else m[0], text)


def rfind_string_parts(ts: Tokens, i: int) -> tuple[int, ...]:
    """
    Indices of adjacent literal starts ending at i, possibly inside grouping parens. Skip nested interpolations.

    >>> rfind_string_parts(src_to_tokens('("a" "b").strip()'), 4)
    (1, 3)
    """

    def skip(j: int) -> int:
        while j >= 0 and ts[j].name in NON_CODING_TOKENS:
            j -= 1
        return j

    if not 0 <= i < len(ts):
        return ()
    i = skip(i)
    parens = 0
    while i >= 0 and ts[i].name == 'OP' and ts[i].src == ')':
        parens += 1
        i = skip(i - 1)

    parts = []
    while i >= 0:
        if ts[i].name in ('FSTRING_END', 'TSTRING_END'):
            depth = 1
            while depth:
                i -= 1
                if i < 0:
                    return ()
                name = ts[i].name
                depth += (name in ('FSTRING_END', 'TSTRING_END')) - (name in ('FSTRING_START', 'TSTRING_START'))
        elif ts[i].name != 'STRING':
            break
        parts.append(i)
        i = skip(i - 1)

    for _ in range(parens):
        if i < 0 or ts[i].name != 'OP' or ts[i].src != '(':
            return ()
        i = skip(i - 1)
        if i >= 0:
            t = ts[i]
            if (
                    (t.name == 'NAME' and not keyword.iskeyword(t.src)) or
                    t.src in (')', ']', '}', '...', 'True', 'False', 'None') or
                    t.name in ('STRING', 'FSTRING_END', 'TSTRING_END', 'NUMBER')
            ):
                return ()
    return tuple(reversed(parts))


##
# Source edits


@dc.dataclass(frozen=True)
class Source:
    """One snapshot. Tokenization and parsing are independent and lazy. Treat the cached AST as read-only."""

    text: str
    encoding: str = 'utf-8'

    @classmethod
    def from_bytes(cls, data: bytes) -> ta.Self:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(re.sub(rb'\r\n?', b'\n', data)).readline)
        text = data.decode(encoding)
        if text.encode(encoding) != data:
            raise ValueError('Source encoding does not round-trip', encoding)
        return cls(text, encoding)

    @functools.cached_property
    def _starts(self) -> tuple[int, ...]:
        return (0, *_line_ends(self.text))

    @functools.cached_property
    def tokens(self) -> tuple[Token, ...]:
        return tuple(iter_src_to_tokens(self.text))

    @functools.cached_property
    def tree(self) -> ast.Module:
        return ast.parse(self.text)

    def _index(self, node: ast.AST, prefix: str) -> int:
        line = getattr(node, prefix + 'lineno', None)
        col = getattr(node, prefix + 'col_offset', None)
        if not isinstance(line, int) or not isinstance(col, int) or not 1 <= line < len(self._starts) or col < 0:
            raise ValueError('Missing or invalid AST location', node)

        start, end = self._starts[line - 1:line + 1]
        if not self.text.isascii():
            raw = self.text[start:end].encode()
            if col > len(raw):
                raise ValueError(line, col)
            col = len(raw[:col].decode())
        if start + col > end:
            raise ValueError(line, col)
        return start + col

    def span(self, first: Target, last: Target | None = None, *, whole_lines: bool = False) -> Span:
        """
        Cover first through last inclusive, including intervening trivia. AST bounds are exactly CPython's.
        whole_lines expands to physical lines, including indentation, trailing comments and any other statements.
        """

        if isinstance(first, Token):
            a, b = first.start, first.end
            if a < 0 or self.text[a:b] != first.src:
                raise ValueError('Synthetic or stale token', first)
        elif isinstance(first, Span):
            a, b = first
        elif isinstance(first, ast.AST):
            a, b = self._index(first, ''), self._index(first, 'end_')
        else:
            raise TypeError(first)

        if not 0 <= a <= b <= len(self.text):
            raise ValueError(a, b)
        if last is not None:
            c, d = self.span(last)
            if c < a or d < b:
                raise ValueError('Reversed range', first, last)
            b = d
        if whole_lines:
            starts = self._starts
            b = starts[bisect.bisect_right(starts, max(a, b - 1), hi=len(starts) - 1)]
            a = starts[bisect.bisect_right(starts, a) - 1]
        return Span(a, b)

    def segment(self, target: Target) -> str:
        a, b = self.span(target)
        return self.text[a:b]

    def tokens_for(self, target: Target) -> tuple[Token, ...]:
        """Return intersecting tokens, including trivia between the boundaries."""

        a, b = self.span(target)
        if a == b:
            return ()
        lo = bisect.bisect_right(self.tokens, a, key=lambda t: t.end)
        hi = bisect.bisect_left(self.tokens, b, key=lambda t: t.start)
        return self.tokens[lo:hi]

    def rewrite(self, edits: ta.Iterable[Edit]) -> str:
        """
        Replace disjoint original spans. Use '' to delete, span.before or span.after to insert.
        Insertions at a shared boundary retain input order. An insertion inside a replacement is an error.
        """

        ordered = [(self.span(target), text) for target, text in edits]
        ordered.sort(key=lambda item: item[0])
        out = []
        pos = 0
        for (a, b), text in ordered:
            if a < pos:
                raise ValueError('Overlapping edits', (a, b), pos)
            out.append(self.text[pos:a])
            out.append(text)
            pos = b
        out.append(self.text[pos:])
        return ''.join(out)

    def rewrite_bytes(self, edits: ta.Iterable[Edit]) -> bytes:
        return self.rewrite(edits).encode(self.encoding)
