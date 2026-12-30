import typing as ta
lazy import ast

from . import dataclasses as dc
from .cached import cached_function
from .filecache import TextFileCache
lazy from . import tokens as tks
lazy from .srcheaders import PyHeaderLine
lazy from .srcheaders import get_py_header_lines


##


@dc.dataclass(frozen=True)
class AstCache:
    _tfc: TextFileCache = dc.field(repr=False)

    @cached_function
    def _get_file_ast(self, path: str) -> ast.AST | Exception:
        try:
            tfe = self._tfc.get_entry(path)
            return ast.parse(tfe.text(), path)
        except Exception as e:  # noqa
            return e

    def get_file_ast(self, path: str) -> ast.AST | Exception:
        return self._get_file_ast(self._tfc.normalize_path(path))


##


@dc.dataclass(frozen=True)
class TokensCache:
    _tfc: TextFileCache = dc.field(repr=False)

    @cached_function
    def _get_file_tokens(self, path: str) -> tks.Tokens | Exception:
        try:
            tfe = self._tfc.get_entry(path)
            return tks.src_to_tokens(tfe.text())
        except Exception as e:  # noqa
            return e

    def get_file_tokens(self, path: str) -> tks.Tokens | Exception:
        return self._get_file_tokens(self._tfc.normalize_path(path))


##


@dc.dataclass(frozen=True)
class HeadersCache:
    _tfc: TextFileCache = dc.field(repr=False)

    @cached_function
    def _get_file_headers(self, path: str) -> ta.Sequence[PyHeaderLine] | Exception:
        try:
            tfe = self._tfc.get_entry(path)
            return get_py_header_lines(tfe.text())
        except Exception as e:  # noqa
            return e

    def get_file_headers(self, path: str) -> ta.Sequence[PyHeaderLine] | Exception:
        return self._get_file_headers(self._tfc.normalize_path(path))
