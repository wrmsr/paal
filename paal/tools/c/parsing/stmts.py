"""Recursive-descent C11 + GNU C statement parser (including inline `__asm__` and computed gotos)."""
import typing as ta

from .ast import AsmOperand
from .ast import AsmStmt
from .ast import BreakStmt
from .ast import CaseStmt
from .ast import CompoundStmt
from .ast import ComputedGotoStmt
from .ast import ContinueStmt
from .ast import DeclGroup
from .ast import DeclNode
from .ast import DefaultStmt
from .ast import DoWhileStmt
from .ast import EmptyStmt
from .ast import ExprNode
from .ast import ExprStmt
from .ast import ForStmt
from .ast import GotoStmt
from .ast import IfStmt
from .ast import LabelStmt
from .ast import LocalLabelDecl
from .ast import ReturnStmt
from .ast import StaticAssertNode
from .ast import StmtNode
from .ast import SwitchStmt
from .ast import WhileStmt
from .state import ParseState
from .tokens import TokenKind


##


class StmtParser:
    """Parses C11 + GNU C statements with injected expression and declaration callbacks."""

    def __init__(
            self,
            state: ParseState,
            *,
            parse_expr: ta.Callable[[], ExprNode],
            parse_assignment: ta.Callable[[], ExprNode],
            parse_conditional: ta.Callable[[], ExprNode],
            parse_decl: ta.Callable[[], DeclNode],
            parse_static_assert: ta.Callable[[], StaticAssertNode],
    ) -> None:
        super().__init__()

        self._s = state
        self._parse_expr = parse_expr
        self._parse_assignment = parse_assignment
        self._parse_conditional = parse_conditional
        self._parse_decl = parse_decl
        self._parse_static_assert = parse_static_assert

    def parse_compound_stmt(self) -> CompoundStmt:
        lb = self._s.expect(TokenKind.LBRACE)
        items: list[DeclNode | StmtNode] = []
        self._s.push_scope()
        try:
            while not self._s.at(TokenKind.RBRACE) and not self._s.at_eof():
                if self._s.at(TokenKind.KW_LABEL):
                    items.append(self._parse_local_label_decl())
                elif self._s.at(TokenKind.KW_STATIC_ASSERT):
                    items.append(self._parse_static_assert())
                elif self._is_block_decl_start():
                    items.append(self._parse_decl())
                else:
                    items.append(self.parse_stmt())
        finally:
            self._s.pop_scope()
        rb = self._s.expect(TokenKind.RBRACE, context='compound statement')
        return CompoundStmt(tuple(items), span=lb.span.merge(rb.span))

    def _is_block_decl_start(self) -> bool:
        # Careful: `label:` where `label` happens to be a typedef name is a label statement, NOT a declaration!
        if self._s.at(TokenKind.IDENT) and self._s.peek(1).kind is TokenKind.COLON:
            return False
        if self._s.at(TokenKind.KW_EXTENSION):
            # `__extension__` can prefix either a declaration or an expression!
            return self._s.is_type_start(1)
        return self._s.is_type_start(0)

    def _parse_local_label_decl(self) -> LocalLabelDecl:
        kw = self._s.expect(TokenKind.KW_LABEL)
        names = [self._s.expect(TokenKind.IDENT, context='__label__').text]
        while self._s.match(TokenKind.COMMA) is not None:
            names.append(self._s.expect(TokenKind.IDENT, context='__label__').text)
        end = self._s.expect(TokenKind.SEMI, context='__label__')
        return LocalLabelDecl(tuple(names), span=kw.span.merge(end.span))

    def parse_stmt(self) -> StmtNode:
        while self._s.is_c23_attr_start():
            self._s.advance()
            self._s.advance()
            depth = 2
            while depth > 0 and not self._s.at_eof():
                tk = self._s.advance().kind
                if tk is TokenKind.LBRACKET:
                    depth += 1
                elif tk is TokenKind.RBRACKET:
                    depth -= 1

        tok = self._s.peek()
        k = tok.kind

        if k is TokenKind.SEMI:
            self._s.advance()
            return EmptyStmt(span=tok.span)

        if k is TokenKind.LBRACE:
            return self.parse_compound_stmt()

        if k is TokenKind.KW_IF:
            return self._parse_if()

        if k is TokenKind.KW_WHILE:
            return self._parse_while()

        if k is TokenKind.KW_DO:
            return self._parse_dowhile()

        if k is TokenKind.KW_FOR:
            return self._parse_for()

        if k is TokenKind.KW_SWITCH:
            return self._parse_switch()

        if k is TokenKind.KW_CASE:
            return self._parse_case()

        if k is TokenKind.KW_DEFAULT:
            self._s.advance()
            self._s.expect(TokenKind.COLON, context='default')
            sub = EmptyStmt(span=tok.span) if self._s.at(TokenKind.RBRACE) else self.parse_stmt()
            return DefaultStmt(sub, span=tok.span.merge(sub.span))  # type: ignore[attr-defined]

        if k is TokenKind.KW_BREAK:
            self._s.advance()
            end = self._s.expect(TokenKind.SEMI, context='break')
            return BreakStmt(span=tok.span.merge(end.span))

        if k is TokenKind.KW_CONTINUE:
            self._s.advance()
            end = self._s.expect(TokenKind.SEMI, context='continue')
            return ContinueStmt(span=tok.span.merge(end.span))

        if k is TokenKind.KW_RETURN:
            self._s.advance()
            val: ExprNode | None = None
            if not self._s.at(TokenKind.SEMI):
                val = self._parse_expr()
            end = self._s.expect(TokenKind.SEMI, context='return')
            return ReturnStmt(val, span=tok.span.merge(end.span))

        if k is TokenKind.KW_GOTO:
            self._s.advance()
            if self._s.match(TokenKind.STAR) is not None:
                target = self._parse_expr()
                end = self._s.expect(TokenKind.SEMI, context='computed goto')
                return ComputedGotoStmt(target, span=tok.span.merge(end.span))
            lbl = self._s.expect(TokenKind.IDENT, context='goto label')
            end = self._s.expect(TokenKind.SEMI, context='goto')
            return GotoStmt(lbl.text, span=tok.span.merge(end.span))

        if k is TokenKind.KW_ASM:
            return self._parse_asm_stmt()

        if k is TokenKind.IDENT and self._s.peek(1).kind is TokenKind.COLON:
            self._s.advance()
            self._s.advance()
            # C23 / GNU allows label before `}` or before a declaration.
            if self._s.at(TokenKind.RBRACE) or self._is_block_decl_start():
                lbl_sub: StmtNode = EmptyStmt(span=tok.span)
            else:
                lbl_sub = self.parse_stmt()
            return LabelStmt(tok.text, lbl_sub, span=tok.span.merge(lbl_sub.node_span()))

        expr = self._parse_expr()
        end = self._s.expect(TokenKind.SEMI, context='expression statement')
        return ExprStmt(expr, span=expr.span.merge(end.span))  # type: ignore[attr-defined]

    def _parse_if(self) -> IfStmt:
        kw = self._s.expect(TokenKind.KW_IF)
        self._s.expect(TokenKind.LPAREN, context='if')
        cond = self._parse_expr()
        self._s.expect(TokenKind.RPAREN, context='if')
        then_body = self.parse_stmt()
        else_body: StmtNode | None = None
        if self._s.match(TokenKind.KW_ELSE) is not None:
            else_body = self.parse_stmt()
        end_span = else_body.span if else_body is not None else then_body.span  # type: ignore[attr-defined]
        return IfStmt(cond, then_body, else_body, span=kw.span.merge(end_span))

    def _parse_while(self) -> WhileStmt:
        kw = self._s.expect(TokenKind.KW_WHILE)
        self._s.expect(TokenKind.LPAREN, context='while')
        cond = self._parse_expr()
        self._s.expect(TokenKind.RPAREN, context='while')
        body = self.parse_stmt()
        return WhileStmt(cond, body, span=kw.span.merge(body.span))  # type: ignore[attr-defined]

    def _parse_dowhile(self) -> DoWhileStmt:
        kw = self._s.expect(TokenKind.KW_DO)
        body = self.parse_stmt()
        self._s.expect(TokenKind.KW_WHILE, context='do-while')
        self._s.expect(TokenKind.LPAREN, context='do-while')
        cond = self._parse_expr()
        self._s.expect(TokenKind.RPAREN, context='do-while')
        end = self._s.expect(TokenKind.SEMI, context='do-while')
        return DoWhileStmt(body, cond, span=kw.span.merge(end.span))

    def _parse_for(self) -> ForStmt:
        kw = self._s.expect(TokenKind.KW_FOR)
        self._s.expect(TokenKind.LPAREN, context='for')
        self._s.push_scope()
        try:
            init: DeclGroup | ExprNode | None = None
            if self._s.match(TokenKind.SEMI) is not None:
                init = None
            elif self._is_block_decl_start():
                d = self._parse_decl()
                if isinstance(d, DeclGroup):
                    init = d
            else:
                init = self._parse_expr()
                self._s.expect(TokenKind.SEMI, context='for init')

            cond: ExprNode | None = None
            if not self._s.at(TokenKind.SEMI):
                cond = self._parse_expr()
            self._s.expect(TokenKind.SEMI, context='for cond')

            step: ExprNode | None = None
            if not self._s.at(TokenKind.RPAREN):
                step = self._parse_expr()
            self._s.expect(TokenKind.RPAREN, context='for step')

            body = self.parse_stmt()
        finally:
            self._s.pop_scope()
        return ForStmt(init, cond, step, body, span=kw.span.merge(body.span))  # type: ignore[attr-defined]

    def _parse_switch(self) -> SwitchStmt:
        kw = self._s.expect(TokenKind.KW_SWITCH)
        self._s.expect(TokenKind.LPAREN, context='switch')
        cond = self._parse_expr()
        self._s.expect(TokenKind.RPAREN, context='switch')
        body = self.parse_stmt()
        return SwitchStmt(cond, body, span=kw.span.merge(body.span))  # type: ignore[attr-defined]

    def _parse_case(self) -> CaseStmt:
        kw = self._s.expect(TokenKind.KW_CASE)
        val = self._parse_conditional()
        end_val: ExprNode | None = None
        if self._s.match(TokenKind.ELLIPSIS) is not None:
            end_val = self._parse_conditional()
        self._s.expect(TokenKind.COLON, context='case')
        sub: StmtNode = EmptyStmt(span=kw.span) if self._s.at(TokenKind.RBRACE) else self.parse_stmt()
        return CaseStmt(val, sub, end_val, span=kw.span.merge(sub.span))  # type: ignore[attr-defined]

    def _parse_asm_stmt(self) -> AsmStmt:
        kw = self._s.expect(TokenKind.KW_ASM)
        is_volatile = False
        is_goto = False
        while True:
            if self._s.match(TokenKind.KW_VOLATILE) is not None:
                is_volatile = True
            elif self._s.match(TokenKind.KW_INLINE) is not None:
                pass
            elif self._s.match(TokenKind.KW_GOTO) is not None:
                is_goto = True
            else:
                break
        self._s.expect(TokenKind.LPAREN, context='asm statement')
        tmpl_parts: list[str] = []
        while self._s.at(TokenKind.STR_LIT):
            tmpl_parts.append(self._s.advance().text)

        outputs: list[AsmOperand] = []
        inputs: list[AsmOperand] = []
        clobbers: list[str] = []
        goto_labels: list[str] = []

        if self._s.match(TokenKind.COLON) is not None:
            outputs = self._parse_asm_operands()
            if self._s.match(TokenKind.COLON) is not None:
                inputs = self._parse_asm_operands()
                if self._s.match(TokenKind.COLON) is not None:
                    while self._s.at(TokenKind.STR_LIT):
                        clobbers.append(self._s.advance().text)
                        if self._s.match(TokenKind.COMMA) is None:
                            break
                    if is_goto and self._s.match(TokenKind.COLON) is not None:
                        while self._s.at(TokenKind.IDENT):
                            goto_labels.append(self._s.advance().text)
                            if self._s.match(TokenKind.COMMA) is None:
                                break

        self._s.expect(TokenKind.RPAREN, context='asm statement')
        end = self._s.expect(TokenKind.SEMI, context='asm statement')
        return AsmStmt(
            template=''.join(tmpl_parts),
            is_volatile=is_volatile,
            is_goto=is_goto,
            outputs=tuple(outputs),
            inputs=tuple(inputs),
            clobbers=tuple(clobbers),
            goto_labels=tuple(goto_labels),
            span=kw.span.merge(end.span),
        )

    def _parse_asm_operands(self) -> list[AsmOperand]:
        out: list[AsmOperand] = []
        while not self._s.at(TokenKind.COLON) and not self._s.at(TokenKind.RPAREN) and not self._s.at_eof():
            sym_name: str | None = None
            if self._s.match(TokenKind.LBRACKET) is not None:
                sym_name = self._s.expect(TokenKind.IDENT, context='asm symbolic operand').text
                self._s.expect(TokenKind.RBRACKET, context='asm symbolic operand')
            cparts: list[str] = []
            while self._s.at(TokenKind.STR_LIT):
                cparts.append(self._s.advance().text)
            self._s.expect(TokenKind.LPAREN, context='asm operand expr')
            expr = self._parse_expr()
            self._s.expect(TokenKind.RPAREN, context='asm operand expr')
            out.append(AsmOperand(''.join(cparts), expr, sym_name))
            if self._s.match(TokenKind.COMMA) is None:
                break
        return out
