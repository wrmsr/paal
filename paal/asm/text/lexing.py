"""
A small line lexer for the gas dialect qbe emits. It strips comments (``#`` to end of line and ``/* ... */`` blocks,
including the C-style ``/* end function */`` markers), and yields logical lines split into a leading word (mnemonic,
directive, or label) and the remaining operand text. Statement separators (``;``) are honored.
"""
import typing as ta

from ...utils import dataclasses as dc


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, unboxed='auto')
class Line:
    text: str       # the full statement text (comments stripped)
    lineno: int     # 1-based source line, for error messages


def _strip_block_comments(src: str) -> str:
    idx = src.find('/*')
    if idx < 0:
        return src
    out: list[str] = []
    pos = 0
    while idx >= 0:
        if idx > pos:
            out.append(src[pos:idx])
        end = src.find('*/', idx + 2)
        if end < 0:
            # unterminated - drop the rest but keep newlines for line counting
            nl = src.count('\n', idx)
            if nl:
                out.append('\n' * nl)
            return ''.join(out)
        # preserve newlines inside the comment so line numbers stay accurate
        nl = src.count('\n', idx, end)
        if nl:
            out.append('\n' * nl)
        pos = end + 2
        idx = src.find('/*', pos)
    if pos < len(src):
        out.append(src[pos:])
    return ''.join(out)


def _strip_line_comment(line: str, comment: str) -> str:
    # the line-comment marker starts a comment except inside a string literal. The marker is arch-dependent: '#'
    # on amd64 (where it cannot collide with an operand) but '//' on arm64 (where '#' is the immediate prefix).
    if comment not in line:
        return line
    if '"' not in line:
        return line[:line.find(comment)]
    in_str = False
    n = len(comment)
    for i, c in enumerate(line):
        if c == '"':
            in_str = not in_str
        elif not in_str and line[i:i + n] == comment:
            return line[:i]
    return line


def lex(src: str, *, line_comment: str = '#') -> list[Line]:
    src = _strip_block_comments(src)
    out: list[Line] = []
    append = out.append
    for lineno, raw in enumerate(src.splitlines(), start=1):
        if line_comment in raw:
            raw = _strip_line_comment(raw, line_comment)
        stripped = raw.strip()
        if not stripped:
            continue
        if ';' not in stripped:
            append(Line(stripped, lineno))
        else:
            for stmt in _split_statements(stripped):
                s = stmt.strip()
                if s:
                    append(Line(s, lineno))
    return out


def _split_statements(line: str) -> ta.Iterator[str]:
    # split on ';' outside of string literals
    if ';' not in line:
        yield line
        return
    in_str = False
    start = 0
    for i, c in enumerate(line):
        if c == '"':
            in_str = not in_str
        elif c == ';' and not in_str:
            yield line[start:i]
            start = i + 1
    yield line[start:]


def split_head(text: str) -> tuple[str, str]:
    """Splits a statement into its leading word and the rest (operands). A trailing-colon label keeps its colon."""

    if not text:
        return '', ''
    if text[0].isspace():
        return '', text.strip()
    parts = text.split(None, 1)
    if len(parts) == 1:
        return parts[0], ''
    return parts[0], parts[1].strip()
