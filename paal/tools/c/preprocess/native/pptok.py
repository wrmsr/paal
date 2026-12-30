"""Fast, paal-JIT-friendly C11 preprocessing tokenizer (`PpTok`, line splicing, comment stripping)."""
import enum
import typing as ta

from .....utils import dataclasses as dc
from .....utils.enum import Enum


##


class PpKind(Enum):
    IDENT = enum.auto()
    NUMBER = enum.auto()
    STRING = enum.auto()
    CHAR = enum.auto()
    PUNCT = enum.auto()
    NEWLINE = enum.auto()
    OTHER = enum.auto()


@dc.dataclass(frozen=True, slots=True)
class PpTok:
    kind: PpKind
    text: str
    line: int
    space: bool = False
    hide: frozenset[str] = frozenset()


_PUNCT_3 = frozenset({
    '...',
    '<<=',
    '>>=',
})

_PUNCT_2 = frozenset({
    '##',
    '<=',
    '>=',
    '==',
    '!=',
    '&&',
    '||',
    '++',
    '--',
    '->',
    '<<',
    '>>',
    '+=',
    '-=',
    '*=',
    '/=',
    '%=',
    '&=',
    '|=',
    '^=',
    '<:',
    ':>',
    '<%',
    '%>',
    '%:',
})


def _is_ident_start(ch: str) -> bool:
    return ('a' <= ch <= 'z') or ('A' <= ch <= 'Z') or ch == '_' or ch == '$'


def _is_ident_cont(ch: str) -> bool:
    return ('a' <= ch <= 'z') or ('A' <= ch <= 'Z') or ('0' <= ch <= '9') or ch == '_' or ch == '$'


def _splice_lines(source: str) -> tuple[str, list[int]]:
    """
    Normalize CRLF and perform C11 translation phase 2 backslash-newline splicing while preserving a mapping
    from logical character index to physical 1-based line number (only allocated when splices exist).
    """

    if '\r' in source:
        source = source.replace('\r\n', '\n').replace('\r', '\n')
    if '\\\n' not in source:
        return source, []

    out: list[str] = []
    line_map: list[int] = []
    line = 1
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        if ch == '\\' and i + 1 < n and source[i + 1] == '\n':
            i += 2
            line += 1
            continue
        out.append(ch)
        line_map.append(line)
        if ch == '\n':
            line += 1
        i += 1
    return ''.join(out), line_map


def tokenize_pp(source: str, *, start_line: int = 1) -> list[PpTok]:
    """Tokenize C source into preprocessing tokens (`PpTok`), stripping comments and preserving newlines."""

    text, line_map = _splice_lines(source)
    toks: list[PpTok] = []
    i = 0
    n = len(text)
    line = start_line
    has_space = False
    line_off = start_line - 1

    while i < n:
        ch = text[i]

        if ch == ' ' or ch == '\t' or ch == '\f' or ch == '\v':
            has_space = True
            i += 1
            continue

        if ch == '\n':
            cur_line = (line_map[i] + line_off) if line_map else line
            toks.append(PpTok(PpKind.NEWLINE, '\n', cur_line, space=False))
            line += 1
            has_space = False
            i += 1
            continue

        # Comments.
        if ch == '/' and i + 1 < n:
            nxt = text[i + 1]
            if nxt == '/':
                has_space = True
                i += 2
                while i < n and text[i] != '\n':
                    i += 1
                continue

            if nxt == '*':
                has_space = True
                i += 2
                while i + 1 < n and not (text[i] == '*' and text[i + 1] == '/'):
                    if text[i] == '\n':
                        line += 1
                    i += 1
                i = i + 2 if i + 1 < n else n
                continue

        cur_line = (line_map[i] + line_off) if line_map else line

        # Wide / UTF string or char literals (`L"..."`, `u8"..."`, `u'...'`, `U'...'`).
        if ch in ('L', 'u', 'U'):
            pref_len = 0
            if ch == 'u' and i + 2 < n and text[i + 1] == '8' and text[i + 2] in ('"', "'"):
                pref_len = 2
            elif i + 1 < n and text[i + 1] in ('"', "'"):
                pref_len = 1

            if pref_len:
                quote = text[i + pref_len]
                start = i
                i += pref_len + 1
                while i < n and text[i] != quote and text[i] != '\n':
                    if text[i] == '\\' and i + 1 < n:
                        i += 2
                    else:
                        i += 1
                if i < n and text[i] == quote:
                    i += 1
                kind = PpKind.STRING if quote == '"' else PpKind.CHAR
                toks.append(PpTok(kind, text[start:i], cur_line, space=has_space))
                has_space = False
                continue

        # String or character literal.
        if ch == '"' or ch == "'":
            quote = ch
            start = i
            i += 1
            while i < n and text[i] != quote and text[i] != '\n':
                if text[i] == '\\' and i + 1 < n:
                    i += 2
                else:
                    i += 1
            if i < n and text[i] == quote:
                i += 1
            kind = PpKind.STRING if quote == '"' else PpKind.CHAR
            toks.append(PpTok(kind, text[start:i], cur_line, space=has_space))
            has_space = False
            continue

        # Identifier.
        if _is_ident_start(ch):
            start = i
            i += 1
            while i < n and _is_ident_cont(text[i]):
                i += 1
            toks.append(PpTok(PpKind.IDENT, text[start:i], cur_line, space=has_space))
            has_space = False
            continue

        # C11 pp-number (`[0-9]` or `.[0-9]`).
        if ('0' <= ch <= '9') or (ch == '.' and i + 1 < n and '0' <= text[i + 1] <= '9'):
            start = i
            i += 1
            while i < n:
                c = text[i]
                if c in ('e', 'E', 'p', 'P') and i + 1 < n and text[i + 1] in ('+', '-'):
                    i += 2
                elif _is_ident_cont(c) or c == '.':
                    i += 1
                elif c == "'" and i + 1 < n and _is_ident_cont(text[i + 1]):
                    i += 2
                else:
                    break
            toks.append(PpTok(PpKind.NUMBER, text[start:i], cur_line, space=has_space))
            has_space = False
            continue

        # Multi-character punctuators.
        if i + 3 <= n and text[i:i + 3] in _PUNCT_3:
            toks.append(PpTok(PpKind.PUNCT, text[i:i + 3], cur_line, space=has_space))
            has_space = False
            i += 3
            continue
        if i + 2 <= n and text[i:i + 2] in _PUNCT_2:
            toks.append(PpTok(PpKind.PUNCT, text[i:i + 2], cur_line, space=has_space))
            has_space = False
            i += 2
            continue

        toks.append(PpTok(PpKind.PUNCT, ch, cur_line, space=has_space))
        has_space = False
        i += 1

    return toks


def tokens_need_space(prev: PpTok, cur: PpTok) -> bool:
    """Return True if emitting `prev.text + cur.text` without a space would accidentally fuse into a different token."""

    if cur.space:
        return True
    pk, ck = prev.kind, cur.kind
    if pk in (PpKind.IDENT, PpKind.NUMBER) and ck in (PpKind.IDENT, PpKind.NUMBER):
        return True
    pt, ct = prev.text, cur.text
    if pk is PpKind.IDENT and ck in (PpKind.STRING, PpKind.CHAR) and pt in ('L', 'u', 'U', 'u8'):
        return True
    if pk is PpKind.NUMBER and ct in ('.', '+', '-'):
        return True
    if pt == '.' and (ck is PpKind.NUMBER or ct.startswith('.')):
        return True
    if pk is PpKind.PUNCT and ck is PpKind.PUNCT:
        comb2 = pt[-1] + ct[0]
        if comb2 in _PUNCT_2 or comb2 in ('/*', '//'):
            return True
        if pt + ct in _PUNCT_3:
            return True
    return False


def render_pp_tokens(toks: ta.Sequence[PpTok]) -> str:
    """Render a sequence of same-line preprocessing tokens back into C source text."""

    if not toks:
        return ''
    out: list[str] = []
    prev: PpTok | None = None
    for t in toks:
        if prev is not None and tokens_need_space(prev, t):
            out.append(' ')
        out.append(t.text)
        prev = t
    return ''.join(out)
