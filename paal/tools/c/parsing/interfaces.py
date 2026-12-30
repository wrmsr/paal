"""Abstract C parser interface returning native `paal.tools.c.parsing.ast.TranslationUnit`."""
import abc

from ....utils.abstract import Abstract
from .ast import TranslationUnit


##


class CParser(Abstract):
    """Parses preprocessed C11 + GNU C source into a native `TranslationUnit` AST."""

    @abc.abstractmethod
    def parse(self, source: str, *, filename: str = '<input>') -> TranslationUnit:
        raise NotImplementedError
