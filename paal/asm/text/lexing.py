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
    out: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        if src[i] == '/' and i + 1 < n and src[i + 1] == '*':
            end = src.find('*/', i + 2)
            if end < 0:
                # unterminated - drop the rest but keep newlines for line counting
                out.append('\n' * src.count('\n', i))
                break
            # preserve newlines inside the comment so line numbers stay accurate
            out.append('\n' * src.count('\n', i, end))
            i = end + 2
        else:
            out.append(src[i])
            i += 1
    return ''.join(out)


def _strip_line_comment(line: str, comment: str) -> str:
    # the line-comment marker starts a comment except inside a string literal. The marker is arch-dependent: '#'
    # on amd64 (where it cannot collide with an operand) but '//' on arm64 (where '#' is the immediate prefix).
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
    for lineno, raw in enumerate(src.splitlines(), start=1):
        stripped = _strip_line_comment(raw, line_comment).strip()
        if not stripped:
            continue
        for stmt in _split_statements(stripped):
            s = stmt.strip()
            if s:
                out.append(Line(s, lineno))
    return out


def _split_statements(line: str) -> ta.Iterator[str]:
    # split on ';' outside of string literals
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

    i = 0
    n = len(text)
    while i < n and not text[i].isspace():
        i += 1
    return text[:i], text[i:].strip()
