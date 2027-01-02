"""
Injectable AST source cache (`AstSourceCache`) and span helper for `x.llpy2.sema`.

Replaces process-global mutable AST caching with an explicit, constructor-injected collaborator so compilers,
simulators, and middle-language lowerers own their cache lifecycle without global state.
"""
import ast
import inspect
import textwrap
import types

from ..errors import SemaError
from .nodes import SourceSpan


##


def span_of(node: ast.AST, filename: str) -> SourceSpan:
    return SourceSpan(
        filename=filename,
        lineno=getattr(node, 'lineno', 0),
        col_offset=getattr(node, 'col_offset', 0),
    )


def parse_function_ast(fn: types.FunctionType) -> tuple[ast.FunctionDef, str]:
    """Parse `(ast.FunctionDef, filename)` for a Python function object (or return attached synthetic AST)."""

    attached = getattr(fn, '__llpy2_ast__', None)
    if attached is not None:
        return attached

    src = textwrap.dedent(inspect.getsource(fn))
    filename = inspect.getsourcefile(fn) or '<llpy2>'
    _, start_line = inspect.getsourcelines(fn)
    tree = ast.parse(src, filename=filename)
    ast.increment_lineno(tree, start_line - 1)

    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            return (node, filename)

    raise SemaError(f'could not locate FunctionDef AST for {fn.__qualname__}')


class AstSourceCache:
    """Explicit, injectable per-compiler cache of parsed `(ast.FunctionDef, filename)` pairs."""

    def __init__(self) -> None:
        super().__init__()

        self._entries: dict[types.FunctionType, tuple[ast.FunctionDef, str]] = {}

    def get(self, fn: types.FunctionType) -> tuple[ast.FunctionDef, str]:
        attached = getattr(fn, '__llpy2_ast__', None)
        if attached is not None:
            return attached

        cached = self._entries.get(fn)
        if cached is not None:
            return cached

        res = parse_function_ast(fn)
        self._entries[fn] = res
        return res

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)
