"""Pratt / precedence-climbing recursive-descent expression parser for C11 + GNU C."""
import typing as ta

from ..errors import ParseError
from .ast import AlignofExpr
from .ast import AssignExpr
from .ast import BinaryExpr
from .ast import BuiltinOffsetofExpr
from .ast import BuiltinTypesCompatExpr
from .ast import BuiltinVaArgExpr
from .ast import CallExpr
from .ast import CastExpr
from .ast import CharLitExpr
from .ast import CommaExpr
from .ast import CompoundLitExpr
from .ast import CompoundStmt
from .ast import ExprNode
from .ast import FloatLitExpr
from .ast import GenericAssoc
from .ast import GenericExpr
from .ast import IdentExpr
from .ast import IndexExpr
from .ast import InitList
from .ast import IntLitExpr
from .ast import LabelAddrExpr
from .ast import MemberExpr
from .ast import SizeofExpr
from .ast import StmtExpr
from .ast import StringLitExpr
from .ast import TernaryExpr
from .ast import TypeNameNode
from .ast import UnaryExpr
from .state import ParseState
from .tokens import ASSIGN_TOKENS
from .tokens import TokenKind


##


# Binary operator precedence levels (C11 standard, lowest = 1 to highest = 10).
_BINOP_PREC: ta.Mapping[TokenKind, tuple[int, str]] = frozendict({
    TokenKind.LOR: (1, '||'),
    TokenKind.LAND: (2, '&&'),
    TokenKind.PIPE: (3, '|'),
    TokenKind.CARET: (4, '^'),
    TokenKind.AMP: (5, '&'),
    TokenKind.EQ: (6, '=='),
    TokenKind.NE: (6, '!='),
    TokenKind.LT: (7, '<'),
    TokenKind.GT: (7, '>'),
    TokenKind.LE: (7, '<='),
    TokenKind.GE: (7, '>='),
    TokenKind.LSHIFT: (8, '<<'),
    TokenKind.RSHIFT: (8, '>>'),
    TokenKind.PLUS: (9, '+'),
    TokenKind.MINUS: (9, '-'),
    TokenKind.STAR: (10, '*'),
    TokenKind.SLASH: (10, '/'),
    TokenKind.PERCENT: (10, '%'),
})


class ExprParser:
    """Parses C11 + GNU C expressions with narrow callbacks for type-names, init-lists, and compound statements."""

    def __init__(
            self,
            state: ParseState,
            *,
            parse_type_name: ta.Callable[..., TypeNameNode],
            parse_init_list: ta.Callable[[], InitList],
            parse_compound_stmt: ta.Callable[[], CompoundStmt],
    ) -> None:
        super().__init__()

        self._s = state
        self._parse_type_name = parse_type_name
        self._parse_init_list = parse_init_list
        self._parse_compound_stmt = parse_compound_stmt

    def parse_expr(self) -> ExprNode:
        """Parse a full comma-separated expression."""

        first = self.parse_assignment()
        if not self._s.at(TokenKind.COMMA):
            return first
        exprs = [first]
        while self._s.match(TokenKind.COMMA) is not None:
            exprs.append(self.parse_assignment())
        return CommaExpr(tuple(exprs), span=first.span.merge(exprs[-1].span))  # type: ignore[attr-defined]

    def parse_assignment(self) -> ExprNode:
        lhs = self.parse_conditional()
        tok = self._s.peek()
        op = ASSIGN_TOKENS.get(tok.kind)
        if op is not None:
            self._s.advance()
            rhs = self.parse_assignment()
            return AssignExpr(op, lhs, rhs, span=lhs.span.merge(rhs.span))  # type: ignore[attr-defined]
        return lhs

    def parse_conditional(self) -> ExprNode:
        cond = self._parse_binary(1)
        if self._s.match(TokenKind.QUESTION) is None:
            return cond
        if self._s.match(TokenKind.COLON) is not None:
            # GNU Elvis operator `cond ?: fallback`.
            if_false = self.parse_conditional()
            return TernaryExpr(cond, None, if_false, span=cond.span.merge(if_false.span))  # type: ignore[attr-defined]
        if_true = self.parse_expr()
        self._s.expect(TokenKind.COLON, context='ternary expression')
        if_false = self.parse_conditional()
        return TernaryExpr(cond, if_true, if_false, span=cond.span.merge(if_false.span))  # type: ignore[attr-defined]

    def _parse_binary(self, min_prec: int) -> ExprNode:
        lhs = self.parse_cast()
        while True:
            info = _BINOP_PREC.get(self._s.peek().kind)
            if info is None:
                break
            prec, op = info
            if prec < min_prec:
                break
            self._s.advance()
            rhs = self._parse_binary(prec + 1)
            lhs = BinaryExpr(op, lhs, rhs, span=lhs.span.merge(rhs.span))  # type: ignore[attr-defined]
        return lhs

    def parse_cast(self) -> ExprNode:
        while self._s.match(TokenKind.KW_EXTENSION) is not None:
            pass
        if self._s.at(TokenKind.LPAREN) and self._s.is_type_start(1):
            is_plain_type = self._s.is_type_name_start(1)
            saved = self._s.save()
            open_tok = self._s.advance()
            try:
                tname = self._parse_type_name(allow_storage=not is_plain_type)
                close_tok = self._s.expect(TokenKind.RPAREN, context='cast')
            except ParseError:
                self._s.restore(saved)
            else:
                if self._s.at(TokenKind.LBRACE):
                    init = self._parse_init_list()
                    expr: ExprNode = CompoundLitExpr(tname, init, span=open_tok.span.merge(init.span))
                    return self._parse_postfix_tail(expr)
                if not is_plain_type:
                    # Storage-class specifier is only legal in C23 compound literals `(static T){...}`, not casts.
                    self._s.restore(saved)
                else:
                    operand = self.parse_cast()
                    return CastExpr(
                        tname,
                        operand,
                        span=open_tok.span.merge(getattr(operand, 'span', close_tok.span)),
                    )
        return self.parse_unary()

    def parse_unary(self) -> ExprNode:
        while self._s.match(TokenKind.KW_EXTENSION) is not None:
            pass
        tok = self._s.peek()
        k = tok.kind

        if k in (TokenKind.INC, TokenKind.DEC):
            self._s.advance()
            op_node = self.parse_unary()
            return UnaryExpr(tok.text, op_node, span=tok.span.merge(op_node.span))  # type: ignore[attr-defined]

        if k in (TokenKind.AMP, TokenKind.STAR, TokenKind.PLUS, TokenKind.MINUS, TokenKind.TILDE, TokenKind.BANG):
            self._s.advance()
            op_node = self.parse_cast()
            return UnaryExpr(tok.text, op_node, span=tok.span.merge(op_node.span))  # type: ignore[attr-defined]

        if k is TokenKind.LAND:
            # GNU label address `&&label`.
            self._s.advance()
            lbl = self._s.expect(TokenKind.IDENT, context='label address &&label')
            return LabelAddrExpr(lbl.text, span=tok.span.merge(lbl.span))

        if k is TokenKind.KW_SIZEOF:
            self._s.advance()
            return self._parse_sizeof_or_alignof(tok, is_alignof=False)

        if k is TokenKind.KW_ALIGNOF:
            self._s.advance()
            return self._parse_sizeof_or_alignof(tok, is_alignof=True)

        return self.parse_postfix()

    def _parse_sizeof_or_alignof(self, kw_tok: ta.Any, *, is_alignof: bool) -> ExprNode:
        if self._s.at(TokenKind.LPAREN) and self._s.is_type_name_start(1):
            saved = self._s.save()
            self._s.advance()
            try:
                tname = self._parse_type_name()
                close_tok = self._s.expect(TokenKind.RPAREN)
            except ParseError:
                self._s.restore(saved)
            else:
                if not is_alignof and self._s.at(TokenKind.LBRACE):
                    # `sizeof (T){...}` -> sizeof of compound literal expression!
                    self._s.restore(saved)
                else:
                    span = kw_tok.span.merge(close_tok.span)
                    return AlignofExpr(tname, span=span) if is_alignof else SizeofExpr(tname, span=span)

        if is_alignof and self._s.match(TokenKind.LPAREN) is not None:
            # GNU `__alignof__(expr)`
            inner = self.parse_expr()
            close_tok = self._s.expect(TokenKind.RPAREN, context='alignof')
            return AlignofExpr(inner, span=kw_tok.span.merge(close_tok.span))

        operand = self.parse_unary()
        span = kw_tok.span.merge(operand.span)  # type: ignore[attr-defined]
        return AlignofExpr(operand, span=span) if is_alignof else SizeofExpr(operand, span=span)

    def parse_postfix(self) -> ExprNode:
        expr = self.parse_primary()
        return self._parse_postfix_tail(expr)

    def _parse_postfix_tail(self, expr: ExprNode) -> ExprNode:
        while True:
            tok = self._s.peek()
            k = tok.kind
            if k is TokenKind.LBRACKET:
                self._s.advance()
                idx = self.parse_expr()
                end = self._s.expect(TokenKind.RBRACKET, context='array subscript')
                expr = IndexExpr(expr, idx, span=expr.span.merge(end.span))  # type: ignore[attr-defined]
            elif k is TokenKind.LPAREN:
                self._s.advance()
                args: list[ExprNode] = []
                if not self._s.at(TokenKind.RPAREN):
                    args.append(self.parse_assignment())
                    while self._s.match(TokenKind.COMMA) is not None:
                        args.append(self.parse_assignment())
                end = self._s.expect(TokenKind.RPAREN, context='function call')
                expr = CallExpr(expr, tuple(args), span=expr.span.merge(end.span))  # type: ignore[attr-defined]
            elif k in (TokenKind.DOT, TokenKind.ARROW):
                self._s.advance()
                mem = self._s.expect(TokenKind.IDENT, context='member access')
                expr = MemberExpr(
                    expr,
                    mem.text,
                    via_ptr=(k is TokenKind.ARROW),
                    span=expr.span.merge(mem.span),  # type: ignore[attr-defined]
                )
            elif k is TokenKind.INC:
                self._s.advance()
                expr = UnaryExpr('post++', expr, span=expr.span.merge(tok.span))  # type: ignore[attr-defined]
            elif k is TokenKind.DEC:
                self._s.advance()
                expr = UnaryExpr('post--', expr, span=expr.span.merge(tok.span))  # type: ignore[attr-defined]
            else:
                break
        return expr

    def parse_primary(self) -> ExprNode:
        tok = self._s.peek()
        k = tok.kind

        if k is TokenKind.IDENT:
            self._s.advance()
            return IdentExpr(tok.text, span=tok.span)

        if k is TokenKind.INT_LIT:
            self._s.advance()
            return IntLitExpr(tok.text, span=tok.span)

        if k is TokenKind.FLOAT_LIT:
            self._s.advance()
            return FloatLitExpr(tok.text, span=tok.span)

        if k is TokenKind.CHAR_LIT:
            self._s.advance()
            return CharLitExpr(tok.text, span=tok.span)

        if k is TokenKind.STR_LIT:
            parts = [self._s.advance().text]
            end_span = tok.span
            while self._s.at(TokenKind.STR_LIT):
                nxt = self._s.advance()
                parts.append(nxt.text)
                end_span = nxt.span
            return StringLitExpr(tuple(parts), span=tok.span.merge(end_span))

        if k is TokenKind.LPAREN:
            if self._s.is_type_start(1):
                saved = self._s.save()
                self._s.advance()
                try:
                    tname = self._parse_type_name(allow_storage=not self._s.is_type_name_start(0))
                    self._s.expect(TokenKind.RPAREN, context='compound literal')
                except ParseError:
                    self._s.restore(saved)
                else:
                    if self._s.at(TokenKind.LBRACE):
                        init = self._parse_init_list()
                        return CompoundLitExpr(tname, init, span=tok.span.merge(init.span))
                    self._s.restore(saved)
            self._s.advance()
            if self._s.at(TokenKind.LBRACE):
                body = self._parse_compound_stmt()
                end = self._s.expect(TokenKind.RPAREN, context='statement expression')
                return StmtExpr(body, span=tok.span.merge(end.span))
            inner = self.parse_expr()
            self._s.expect(TokenKind.RPAREN, context='parenthesized expression')
            return inner

        if k is TokenKind.KW_GENERIC:
            return self._parse_generic()

        if k is TokenKind.KW_BUILTIN_VA_ARG:
            self._s.advance()
            self._s.expect(TokenKind.LPAREN, context='__builtin_va_arg')
            ap = self.parse_assignment()
            self._s.expect(TokenKind.COMMA, context='__builtin_va_arg')
            tname = self._parse_type_name()
            end = self._s.expect(TokenKind.RPAREN, context='__builtin_va_arg')
            return BuiltinVaArgExpr(ap, tname, span=tok.span.merge(end.span))

        if k is TokenKind.KW_BUILTIN_OFFSETOF:
            return self._parse_builtin_offsetof()

        if k is TokenKind.KW_BUILTIN_TYPES_COMPAT:
            self._s.advance()
            self._s.expect(TokenKind.LPAREN, context='__builtin_types_compatible_p')
            ta_node = self._parse_type_name()
            self._s.expect(TokenKind.COMMA, context='__builtin_types_compatible_p')
            tb_node = self._parse_type_name()
            end = self._s.expect(TokenKind.RPAREN, context='__builtin_types_compatible_p')
            return BuiltinTypesCompatExpr(ta_node, tb_node, span=tok.span.merge(end.span))

        raise ParseError(f'expected expression, got {tok.kind.value!r} ({tok.text!r})', location=tok.span.to_location())

    def _parse_generic(self) -> GenericExpr:
        kw = self._s.expect(TokenKind.KW_GENERIC)
        self._s.expect(TokenKind.LPAREN, context='_Generic')
        ctrl = self.parse_assignment()
        self._s.expect(TokenKind.COMMA, context='_Generic')
        assocs: list[GenericAssoc] = []
        while True:
            if self._s.at(TokenKind.KW_DEFAULT):
                dtok = self._s.advance()
                self._s.expect(TokenKind.COLON, context='_Generic default')
                val = self.parse_assignment()
                assocs.append(GenericAssoc(None, val, span=dtok.span.merge(val.span)))  # type: ignore[attr-defined]
            else:
                tn = self._parse_type_name()
                self._s.expect(TokenKind.COLON, context='_Generic association')
                val = self.parse_assignment()
                assocs.append(GenericAssoc(tn, val, span=tn.span.merge(val.span)))  # type: ignore[attr-defined]
            if self._s.match(TokenKind.COMMA) is None:
                break
        end = self._s.expect(TokenKind.RPAREN, context='_Generic')
        return GenericExpr(ctrl, tuple(assocs), span=kw.span.merge(end.span))

    def _parse_builtin_offsetof(self) -> BuiltinOffsetofExpr:
        kw = self._s.expect(TokenKind.KW_BUILTIN_OFFSETOF)
        self._s.expect(TokenKind.LPAREN, context='__builtin_offsetof')
        tname = self._parse_type_name()
        self._s.expect(TokenKind.COMMA, context='__builtin_offsetof')
        path: list[str | ExprNode] = [self._s.expect(TokenKind.IDENT, context='__builtin_offsetof field').text]
        while True:
            if self._s.match(TokenKind.DOT) is not None:
                path.append(self._s.expect(TokenKind.IDENT, context='__builtin_offsetof nested field').text)
            elif self._s.match(TokenKind.LBRACKET) is not None:
                idx = self.parse_expr()
                self._s.expect(TokenKind.RBRACKET, context='__builtin_offsetof index')
                path.append(idx)
            else:
                break
        end = self._s.expect(TokenKind.RPAREN, context='__builtin_offsetof')
        return BuiltinOffsetofExpr(tname, tuple(path), span=kw.span.merge(end.span))
