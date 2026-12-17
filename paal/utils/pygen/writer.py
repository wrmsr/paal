"""
Line-oriented Python source writer (`PyWriter`) and formatting helpers.

Operates strictly in terms of Python source lines (not AST construction) with context-managed auto-indentation,
automatic empty-block `pass`, clean blank-line collapsing, readable multi-line parameter/tuple formatting, and
120-column string literal wrapping.
"""
import contextlib
import typing as ta

from ..check import check


##


DEFAULT_INDENT = '    '
DEFAULT_LINE_WIDTH = 120


def textwrap_repr(value: str, width: int) -> list[str]:
    """Wrap `repr(value)` into quote-delimited Python string literal chunks of at most `width` characters."""

    check.arg(width >= 8)

    if not value:
        return ["''"]

    out: list[str] = []
    cur_chars: list[str] = []
    cur_len = 2  # opening + closing quote

    # Pick consistent quote style matching repr() when possible.
    quote = "'" if ("'" not in value or '"' in value) else '"'

    for ch in value:
        if ch == quote:
            piece = f'\\{quote}'
        elif ch == "'" or ch == '"':
            piece = ch
        else:
            piece = repr(ch)[1:-1]

        if cur_chars and cur_len + len(piece) > width:
            out.append(f'{quote}{"".join(cur_chars)}{quote}')
            cur_chars = [piece]
            cur_len = 2 + len(piece)
        else:
            cur_chars.append(piece)
            cur_len += len(piece)

    if cur_chars:
        out.append(f'{quote}{"".join(cur_chars)}{quote}')

    return out


def string_literal_lines(
        value: str,
        *,
        indent: int = 0,
        width: int = DEFAULT_LINE_WIDTH,
        suffix: str = '',
) -> list[str]:
    """Format a Python string literal, wrapping cleanly inside parentheses when it exceeds `width`."""

    prefix = ' ' * indent
    literal = repr(value)
    if indent + len(literal) + len(suffix) <= width:
        return [f'{prefix}{literal}{suffix}']

    inner_width = max(16, width - indent - 4)
    return [
        f'{prefix}(',
        *[
            f'{prefix}    {chunk}'
            for chunk in textwrap_repr(value, inner_width)
        ],
        f'{prefix}){suffix}',
    ]


##


class PyWriter:
    """Line-oriented auto-indenting writer for readable, deterministic Python source code."""

    DEFAULT_INDENT: ta.ClassVar[str] = DEFAULT_INDENT

    def __init__(
            self,
            *,
            indent_str: str = DEFAULT_INDENT,
            level: int = 0,
    ) -> None:
        super().__init__()

        self._indent_str = check.isinstance(indent_str, str)
        self._level = level
        self._lines: list[str] = []
        self._indent_cache: dict[int, str] = {}
        self._just_opened_block = False

    @property
    def level(self) -> int:
        return self._level

    def _pad(self, extra: int = 0) -> str:
        lvl = self._level + extra
        try:
            return self._indent_cache[lvl]
        except KeyError:
            pad = self._indent_str * lvl
            self._indent_cache[lvl] = pad
            return pad

    def line(self, text: str = '') -> None:
        if not text:
            self._lines.append('')
            return

        self._just_opened_block = False
        self._lines.append(f'{self._pad()}{text}')

    def raw_line(self, text: str) -> None:
        if text:
            self._just_opened_block = False
        self._lines.append(text)

    def lines(self, items: ta.Iterable[str]) -> None:
        for item in items:
            if '\n' in item:
                for sub in item.splitlines():
                    self.line(sub)
            else:
                self.line(item)

    def blank(self) -> None:
        """Emit a single blank line unless at start of output, right after a block header, or already blank."""

        if not self._lines or self._just_opened_block or self._lines[-1] == '':
            return
        self._lines.append('')

    def blanks(self, count: int = 2) -> None:
        """Ensure at least `count` blank lines separate the previous content from the next."""

        if not self._lines:
            return
        trailing = 0
        for ln in reversed(self._lines):
            if ln == '':
                trailing += 1
            else:
                break
        for _ in range(max(0, count - trailing)):
            self._lines.append('')

    def divider(self, title: str | None = None) -> None:
        """Emit a `##` section divider with two blank lines around it per CODESTYLE."""

        self.blanks(2)
        self.line(f'## {title}' if title else '##')
        self.blanks(2)

    @contextlib.contextmanager
    def indent(self, levels: int = 1) -> ta.Iterator[None]:
        self._level += levels
        try:
            yield
        finally:
            self._level -= levels

    @contextlib.contextmanager
    def block(
            self,
            header: str,
            *,
            allow_empty: bool = False,
    ) -> ta.Iterator[None]:
        self.line(header)
        start = len(self._lines)
        self._level += 1
        self._just_opened_block = True
        try:
            yield
            if not allow_empty and len(self._lines) == start:
                self.line('pass')
        finally:
            self._just_opened_block = False
            self._level -= 1

    @contextlib.contextmanager
    def parens(
            self,
            open_line: str,
            close_line: str = ')',
    ) -> ta.Iterator[None]:
        self.line(open_line)
        self._level += 1
        self._just_opened_block = True
        try:
            yield
        finally:
            self._just_opened_block = False
            self._level -= 1
        self.line(close_line)

    @contextlib.contextmanager
    def def_(
            self,
            name: str,
            params: ta.Sequence[str] = (),
            *,
            ret: str | None = None,
            decorators: ta.Sequence[str] = (),
            multiline_threshold: int = 2,
            allow_empty: bool = False,
    ) -> ta.Iterator[None]:
        for dec in decorators:
            self.line(dec if dec.startswith('@') else f'@{dec}')

        ret_s = f' -> {ret}' if ret is not None else ''
        if len(params) < multiline_threshold:
            header = f'def {name}({", ".join(params)}){ret_s}:'
            with self.block(header, allow_empty=allow_empty):
                yield
            return

        self.line(f'def {name}(')
        with self.indent():
            for p in params:
                self.line(f'{p},')
        with self.block(f'){ret_s}:', allow_empty=allow_empty):
            yield

    @contextlib.contextmanager
    def class_(
            self,
            name: str,
            bases: ta.Sequence[str] = (),
            *,
            decorators: ta.Sequence[str] = (),
            allow_empty: bool = False,
    ) -> ta.Iterator[None]:
        for dec in decorators:
            self.line(dec if dec.startswith('@') else f'@{dec}')

        if bases:
            header = f'class {name}({", ".join(bases)}):'
        else:
            header = f'class {name}:'
        with self.block(header, allow_empty=allow_empty):
            yield

    def embed(self, other: PyWriter | ta.Sequence[str]) -> None:
        """Splice lines from another `PyWriter` or sequence at the current indentation level."""

        src_lines = other.get_lines() if isinstance(other, PyWriter) else other
        pad = self._pad()
        for ln in src_lines:
            if ln:
                self._just_opened_block = False
                self._lines.append(f'{pad}{ln}')
            else:
                self._lines.append('')

    def get_lines(self) -> list[str]:
        return list(self._lines)

    def render(self) -> str:
        return '\n'.join(self._lines)
