"""
Resolve a CPython 3.15+ frame or traceback to its source expression, using only the standard library.

    ex = Source.executing(sys._getframe(1))
    if isinstance(ex.node, ast.Call):
        args = [ex.source.get_text(arg) for arg in ex.node.args]

Pass a traceback directly to use its saved instruction offset. If source or debug ranges are missing, or a
position is ambiguous, node is None. Source must match the compiled code. For dynamically compiled code
use Source(filename, text).at(frame). Nodes can also be passed to tokens.Source(ex.source.text).span(node).
Source snapshots and instruction tables are cached. Treat the trees as read-only. Only the returned Executing
holds a frame, so keep the node or text instead if recording diagnostics.
"""
import ast
import bisect
import collections
import dataclasses as dc
import dis
import functools
import io
import itertools
import linecache
import os
import threading
import tokenize
import types
import typing as ta
lazy import inspect
lazy import pprint
lazy import textwrap


type Origin = types.FrameType | types.TracebackType
type _Node = ast.expr | ast.stmt


##
# Instruction lookup


_CALLS = frozenset((
    'CALL',
    'CALL_KW',
    'CALL_FUNCTION_EX',
))


@functools.lru_cache(maxsize=128)
def _instructions(code: types.CodeType) -> tuple[dis.Instruction, ...]:
    return tuple(dis.get_instructions(code))


def _applying_decorator(ops: tuple[dis.Instruction, ...], i: int) -> bool:
    # Factory invocation and actual decoration can have the very same location, even for @factory().
    while i < len(ops) and ops[i].opname == 'CALL' and ops[i].arg == 0:
        i += 1
    return i < len(ops) and ops[i].opname.startswith('STORE_')


def _positions(node: _Node) -> ta.Iterator[dis.Positions]:
    yield dis.Positions(node.lineno, node.end_lineno, node.col_offset, node.end_col_offset)

    # In a multiline chain CPython can point just at the method name, omitting its receiver.
    attr = node.func if isinstance(node, ast.Call) else node
    if isinstance(attr, ast.Attribute) and attr.lineno != attr.end_lineno and attr.end_col_offset is not None:
        start = attr.end_col_offset - len(attr.attr)
        yield dis.Positions(attr.end_lineno, node.end_lineno, start, node.end_col_offset)


def _parent(node: ast.AST) -> ast.AST | None:
    return getattr(node, 'parent', None)


##
# Source snapshots


class Source:
    def __init__(self, filename: str, lines: str | ta.Iterable[str]) -> None:
        super().__init__()

        self.filename = filename
        self.text = lines if isinstance(lines, str) else ''.join(lines)
        rows = io.StringIO(self.text, newline='').readlines()
        self.lines = [s.rstrip('\r\n') for s in rows]
        self._starts = tuple(itertools.accumulate(map(len, rows), initial=0))
        self._nodes: dict[dis.Positions, _Node | None] = {}
        self._statements: list[ast.stmt] = []
        self.tree: ast.Module | None = None

        if not self.text:
            return
        try:
            self.tree = ast.parse(self.text, filename)
        except (SyntaxError, ValueError, RecursionError):
            return

        for node in ast.walk(self.tree):
            for child in ast.iter_child_nodes(node):
                # Operators and expression contexts are shared singletons across parses.
                if not isinstance(child, (ast.operator, ast.unaryop, ast.boolop, ast.cmpop, ast.expr_context)):
                    child.parent = node  # type: ignore[attr-defined]

            if isinstance(node, ast.stmt):
                self._statements.append(node)
            if isinstance(node, (ast.expr, ast.stmt)) and not isinstance(node, ast.Expr):
                for pos in _positions(node):
                    if self._nodes.setdefault(pos, node) is not node:
                        self._nodes[pos] = None

    @classmethod
    def for_filename(cls, filename: str | os.PathLike[str], module_globals: dict[str, ta.Any] | None = None) -> ta.Self:
        name = os.fspath(filename)
        try:
            linecache.checkcache(name)
            lines = linecache.getlines(name, module_globals)
        except Exception:  # noqa
            # A module loader can fail while reporting an unrelated exception.
            lines = []

        # Concurrent cold reads can yield distinct line lists with identical contents.
        key = cls, name
        with _cache_lock:
            cached = _sources.get(key)
            if cached is not None and (cached[0] is lines or cached[0] == lines):
                source = ta.cast(ta.Self, cached[1])
            else:
                source = cls(name, lines)
            _sources[key] = lines, source
            _sources.move_to_end(key)
            if len(_sources) > 32:
                _sources.popitem(last=False)
            return source

    @classmethod
    def for_frame(cls, frame: types.FrameType) -> ta.Self:
        return cls.for_filename(frame.f_code.co_filename, frame.f_globals)

    @staticmethod
    def code_qualname(code: types.CodeType) -> str:
        return code.co_qualname

    def statements_at_line(self, lineno: int) -> set[ast.stmt]:
        """Return the innermost statements spanning a line, including semicolon-separated siblings."""

        statements = {s for s in self._statements if s.lineno <= lineno <= (s.end_lineno or s.lineno)}
        for stmt in tuple(statements):
            parent = _parent(stmt)
            while parent is not None:
                if isinstance(parent, ast.stmt):
                    statements.discard(parent)
                parent = _parent(parent)
        return statements

    def _column(self, line: int, byte: int) -> int:
        row = self.lines[line - 1]
        return byte if row.isascii() else len(row.encode()[:byte].decode())

    def start(self, node: ast.AST) -> tuple[int, int]:
        """One-based line and zero-based character column, as in tokenize.TokenInfo.start."""

        line, byte = getattr(node, 'lineno', None), getattr(node, 'col_offset', None)
        if line is None or byte is None:
            raise ValueError('Missing AST location', node)
        return line, self._column(line, byte)

    def get_text_range(self, node: ast.AST | None, padded: bool = False) -> tuple[int, int]:
        """Half-open character offsets into text, with optional leading indentation on multiline nodes."""

        last = getattr(node, 'end_lineno', None)
        end_byte = getattr(node, 'end_col_offset', None)
        if node is None or last is None or end_byte is None:
            return 0, 0
        line, col = self.start(node)
        end = self._column(last, end_byte)
        if padded and last != line and not self.lines[line - 1][:col].strip():
            col = 0
        return self._starts[line - 1] + col, self._starts[last - 1] + end

    def get_text(self, node: ast.AST | None, padded: bool = False) -> str:
        start, end = self.get_text_range(node, padded)
        return self.text[start:end]

    @functools.cached_property
    def _tokens(self) -> _Tokens:
        return _Tokens(self)

    def asttokens(self) -> _Tokens:
        """Small compatibility interface for get_text, get_text_range and first_token/last_token."""

        return self._tokens

    def _resolve(self, code: types.CodeType, lasti: int) -> tuple[_Node | None, ast.expr | None]:
        if lasti < 0 or not self._nodes:
            return None, None

        ops = _instructions(code)
        i = bisect.bisect_right(ops, lasti, key=lambda op: op.start_offset) - 1
        if i < 0 or lasti >= ops[i].end_offset:
            return None, None

        op = ops[i]
        pos = op.positions
        if pos is None or None in pos:
            return None, None
        node = self._nodes.get(pos)
        if node is None:
            return None, None

        parent = _parent(node)
        if op.opname in _CALLS:
            if (
                    isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and
                    isinstance(node, ast.expr) and node in parent.decorator_list and
                    _applying_decorator(ops, i)
            ):
                return parent, node

            # __enter__ and __exit__ reuse the location of the with-item, including a possible factory call.
            if isinstance(parent, ast.withitem) and (
                    not isinstance(node, ast.Call) or
                    (i and ops[i - 1].opname == 'LOAD_SPECIAL') or
                    (op.arg == 3 and i >= 3 and all(p.positions == pos and p.argval is None for p in ops[i - 3:i]))
            ):
                owner = _parent(parent)
                return (owner if isinstance(owner, (ast.With, ast.AsyncWith)) else None), None

            if not isinstance(node, (ast.Call, ast.ClassDef, ast.GeneratorExp)):
                return None, None

        elif isinstance(node, ast.Call):
            # Truth tests, iteration and other implicit operations can share a preceding call's position.
            return None, None

        return node, None

    def at(self, origin: Origin) -> Executing:
        if isinstance(origin, types.TracebackType):
            frame, lasti, line = origin.tb_frame, origin.tb_lasti, origin.tb_lineno
        elif isinstance(origin, types.FrameType):
            frame, lasti, line = origin, origin.f_lasti, origin.f_lineno
        else:
            raise TypeError(origin)
        node, decorator = self._resolve(frame.f_code, lasti)
        return Executing(frame, self, node, decorator, line, lasti)

    @classmethod
    def executing(cls, frame_or_tb: Origin) -> Executing:
        frame = frame_or_tb.tb_frame if isinstance(frame_or_tb, types.TracebackType) else frame_or_tb
        if not isinstance(frame, types.FrameType):
            raise TypeError(frame_or_tb)
        return cls.for_frame(frame).at(frame_or_tb)


_cache_lock = threading.RLock()
_sources: collections.OrderedDict[tuple[type[Source], str], tuple[list[str], Source]] = collections.OrderedDict()


def clear_cache() -> None:
    """Release our bounded caches. Leave the interpreter's linecache alone."""

    with _cache_lock:
        _sources.clear()
        _instructions.cache_clear()


##
# Results


@dc.dataclass(frozen=True, slots=True)
class Executing:
    frame: types.FrameType
    source: Source
    node: _Node | None
    decorator: ast.expr | None
    lineno: int
    lasti: int

    @property
    def statements(self) -> set[ast.stmt]:
        node: ast.AST | None = self.node
        while node is not None:
            if isinstance(node, ast.stmt):
                return {node}
            node = _parent(node)
        return self.source.statements_at_line(self.lineno)

    def text(self) -> str:
        return self.source.get_text(self.node)

    def text_range(self) -> tuple[int, int]:
        return self.source.get_text_range(self.node)

    def code_qualname(self) -> str:
        return self.source.code_qualname(self.frame.f_code)


class _Tokens:
    def __init__(self, source: Source) -> None:
        super().__init__()

        self.text = source.text
        self.tree = source.tree
        self.get_text = source.get_text
        self.get_text_range = source.get_text_range
        self.tokens: list[tokenize.TokenInfo] = []
        if self.tree is None:
            return

        self.tokens = list(tokenize.generate_tokens(io.StringIO(self.text, newline=None).readline))
        starts = {t.start: t for t in self.tokens if t.string}
        ends = {t.end: t for t in self.tokens if t.string}
        for node in ast.walk(self.tree):
            if not isinstance(node, (ast.stmt, ast.expr)) or node.end_lineno is None or node.end_col_offset is None:
                continue
            if (first := starts.get(source.start(node))) is not None:
                node.first_token = first  # type: ignore[union-attr]
            end = node.end_lineno, source._column(node.end_lineno, node.end_col_offset)  # noqa
            if (last := ends.get(end)) is not None:
                node.last_token = last  # type: ignore[union-attr]


##


class ArgsRenderer:
    def __init__(
            self,
            origin: types.TracebackType | types.FrameType | None = None,
            back: int = 1,
    ) -> None:
        super().__init__()

        if origin is None:
            frame = inspect.currentframe()
            for _ in range(back + 1):
                if frame is None:
                    break
                frame = frame.f_back
            origin = frame
        elif not isinstance(origin, (types.FrameType, types.TracebackType)):
            raise TypeError(origin)

        self._origin = origin

    @staticmethod
    def _get_indented_text(source: Source, node: ast.expr) -> str:
        text = source.get_text(node)
        if '\n' in text:
            _, col = source.start(node)
            text = textwrap.dedent(' ' * col + text)
        return text.strip()

    @staticmethod
    def _is_literal_expr(expr: str) -> bool:
        try:
            ast.literal_eval(expr)
        except (ValueError, SyntaxError, TypeError, RecursionError):
            return False
        return True

    @dc.dataclass(frozen=True)
    class RenderedArg:
        val: str
        expr: str
        is_literal_expr: bool

        def __str__(self) -> str:
            return self.val if self.is_literal_expr else f'({self.expr} = {self.val})'

    def render_args(self, *vals: ta.Any) -> ta.Sequence[RenderedArg] | None:
        if self._origin is None:
            return None

        ex = Source.executing(self._origin)
        if not isinstance(ex.node, ast.Call) or len(ex.node.args) != len(vals):
            return None
        if any(isinstance(arg, ast.Starred) for arg in ex.node.args):
            return None

        result = []
        for arg, val in zip(ex.node.args, vals, strict=True):
            expr = self._get_indented_text(ex.source, arg)
            result.append(self.RenderedArg(
                val=pprint.pformat(val).replace('\\n', '\n'),
                expr=expr,
                is_literal_expr=self._is_literal_expr(expr),
            ))
        return result

    @classmethod
    def smoketest(cls) -> bool:
        def bar(z: int) -> int:
            return z + 1

        def foo(x: int, y: int) -> ta.Sequence[ArgsRenderer.RenderedArg] | None:
            return cls().render_args(x, y)

        return foo(1, bar(2)) == [
            cls.RenderedArg(val='1', expr='1', is_literal_expr=True),
            cls.RenderedArg(val='3', expr='bar(2)', is_literal_expr=False),
        ]
