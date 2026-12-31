"""Top-level pure-Python C11 + GNU C recursive-descent parser composing lexer, expr, decl, and stmt parsers."""
from .ast import DeclNode
from .ast import TranslationUnit
from .decls import DeclParser
from .exprs import ExprParser
from .interfaces import CParser
from .lexer import CLexer
from .state import ParseState
from .stmts import StmtParser
from .tokens import TokenKind


##


class NativeCParser(CParser):
    """DI-ready native pure-Python C11 + GNU C parser producing `TranslationUnit` ASTs."""

    def __init__(self, *, lexer: CLexer | None = None) -> None:
        super().__init__()

        self._lexer = lexer if lexer is not None else CLexer()

    def parse(self, source: str, *, filename: str = '<input>') -> TranslationUnit:
        tokens, pack_aligns = self._lexer.tokenize_with_pragmas(source, filename=filename)
        state = ParseState(tokens, pack_aligns=pack_aligns)

        # Wire mutually recursive sub-parsers via late-bound lambdas (zero circular import or state leaks).
        expr_parser: ExprParser
        decl_parser: DeclParser
        stmt_parser: StmtParser

        expr_parser = ExprParser(
            state,
            parse_type_name=lambda *, allow_storage=False: decl_parser.parse_type_name(allow_storage=allow_storage),
            parse_init_list=lambda: decl_parser.parse_init_list(),
            parse_compound_stmt=lambda: stmt_parser.parse_compound_stmt(),
        )
        decl_parser = DeclParser(
            state,
            parse_expr=expr_parser.parse_expr,
            parse_assignment=expr_parser.parse_assignment,
            parse_conditional=expr_parser.parse_conditional,
            parse_compound_stmt=lambda: stmt_parser.parse_compound_stmt(),
        )
        stmt_parser = StmtParser(
            state,
            parse_expr=expr_parser.parse_expr,
            parse_assignment=expr_parser.parse_assignment,
            parse_conditional=expr_parser.parse_conditional,
            parse_decl=lambda: decl_parser.parse_decl_or_funcdef(allow_funcdef=False),
            parse_static_assert=decl_parser.parse_static_assert,
        )

        decls: list[DeclNode] = []
        while not state.at_eof():
            if state.match(TokenKind.SEMI) is not None:
                continue
            decls.append(decl_parser.parse_external_decl())

        return TranslationUnit(filename=filename, decls=tuple(decls))
