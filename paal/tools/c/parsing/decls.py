"""Recursive-descent declaration, declarator, GNU attribute, record/enum, and initializer parser for C11 + GNU C."""
import typing as ta

from ..errors import ParseError
from .ast import AlignasSpec
from .ast import ArrayDeclarator
from .ast import AtomicTypeSpec
from .ast import BuiltinTypeSpec
from .ast import DeclaratorNode
from .ast import DeclGroup
from .ast import DeclNode
from .ast import DeclSpecs
from .ast import DesignatorNode
from .ast import EnumeratorNode
from .ast import EnumSpec
from .ast import ExprNode
from .ast import FieldDeclNode
from .ast import FieldDesignator
from .ast import FuncDeclarator
from .ast import FuncDefNode
from .ast import GnuAttr
from .ast import IdentDeclarator
from .ast import IndexDesignator
from .ast import InitDeclarator
from .ast import InitItem
from .ast import InitList
from .ast import ParamDeclNode
from .ast import PtrDeclarator
from .ast import RecordSpec
from .ast import StaticAssertNode
from .ast import TopLevelAsmNode
from .ast import TypedefNameSpec
from .ast import TypeNameNode
from .ast import TypeofSpec
from .ast import TypeSpecNode
from .ast import declarator_name
from .spans import SourceSpan
from .state import ParseState
from .tokens import BUILTIN_TYPE_TOKENS
from .tokens import FUNC_SPEC_TOKENS
from .tokens import STORAGE_CLASS_TOKENS
from .tokens import TYPE_QUAL_TOKENS
from .tokens import TokenKind


##


def _splice_declarator(outer: DeclaratorNode, replacement: DeclaratorNode) -> DeclaratorNode:
    """Replace the innermost `IdentDeclarator(None)` hole inside `outer` with `replacement`."""

    if isinstance(outer, IdentDeclarator):
        return replacement if outer.name is None else outer

    if isinstance(outer, PtrDeclarator):
        return PtrDeclarator(
            inner=_splice_declarator(outer.inner, replacement),
            quals=outer.quals,
            attrs=outer.attrs,
            span=outer.span,
        )

    if isinstance(outer, ArrayDeclarator):
        return ArrayDeclarator(
            inner=_splice_declarator(outer.inner, replacement),
            size=outer.size,
            is_static=outer.is_static,
            is_vla_star=outer.is_vla_star,
            quals=outer.quals,
            span=outer.span,
        )

    if isinstance(outer, FuncDeclarator):
        return FuncDeclarator(
            inner=_splice_declarator(outer.inner, replacement),
            params=outer.params,
            vararg=outer.vararg,
            unprototyped=outer.unprototyped,
            kr_names=outer.kr_names,
            span=outer.span,
        )

    return outer


class DeclParser:
    """Parses C11 + GNU declarations, declarators, type-names, attributes, records/enums, and initializers."""

    def __init__(
            self,
            state: ParseState,
            *,
            parse_expr: ta.Callable[[], ExprNode],
            parse_assignment: ta.Callable[[], ExprNode],
            parse_conditional: ta.Callable[[], ExprNode],
            parse_compound_stmt: ta.Callable[[], ta.Any],
    ) -> None:
        super().__init__()

        self._s = state
        self._parse_expr = parse_expr
        self._parse_assignment = parse_assignment
        self._parse_conditional = parse_conditional
        self._parse_compound_stmt = parse_compound_stmt

    ##
    # GNU `__attribute__((...))` and asm label parsing.

    def _at_attr(self) -> bool:
        return self._s.at(TokenKind.KW_ATTRIBUTE) or self._s.is_c23_attr_start()

    def _parse_c23_attr_specifier(self) -> list[GnuAttr]:
        attrs: list[GnuAttr] = []
        lb = self._s.expect(TokenKind.LBRACKET)
        self._s.expect(TokenKind.LBRACKET, context='C23 attribute')
        while not self._s.at_eof():
            if self._s.at(TokenKind.RBRACKET) and self._s.peek(1).kind is TokenKind.RBRACKET:
                break
            if self._s.match(TokenKind.COMMA) is not None:
                continue

            name_tok = self._s.advance()
            raw_first = name_tok.text
            if len(raw_first) > 4 and raw_first.startswith('__') and raw_first.endswith('__'):
                first_norm = raw_first[2:-2]
            else:
                first_norm = raw_first

            end_span = name_tok.span
            if self._s.at(TokenKind.COLON) and self._s.peek(1).kind is TokenKind.COLON:
                self._s.advance()
                self._s.advance()
                second_tok = self._s.advance()
                raw_second = second_tok.text
                if len(raw_second) > 4 and raw_second.startswith('__') and raw_second.endswith('__'):
                    second_norm = raw_second[2:-2]
                else:
                    second_norm = raw_second
                end_span = second_tok.span
                norm_name = second_norm if first_norm == 'gnu' else f'{first_norm}::{second_norm}'
            elif first_norm == 'maybe_unused':
                norm_name = 'unused'
            elif first_norm == 'nodiscard':
                norm_name = 'warn_unused_result'
            elif first_norm == '_Noreturn':
                norm_name = 'noreturn'
            else:
                norm_name = first_norm

            attr_args: list[ExprNode | str] = []
            if self._s.match(TokenKind.LPAREN) is not None:
                if not self._s.at(TokenKind.RPAREN):
                    attr_args.append(self._parse_attr_arg())
                    while self._s.match(TokenKind.COMMA) is not None:
                        attr_args.append(self._parse_attr_arg())
                end_span = self._s.expect(TokenKind.RPAREN, context='C23 attribute args').span

            attrs.append(GnuAttr(norm_name, tuple(attr_args), span=lb.span.merge(end_span)))
            if self._s.match(TokenKind.COMMA) is None:
                break

        self._s.expect(TokenKind.RBRACKET, context='C23 attribute')
        self._s.expect(TokenKind.RBRACKET, context='C23 attribute')
        return attrs

    def parse_gnu_attrs(self) -> tuple[GnuAttr, ...]:
        attrs: list[GnuAttr] = []
        while self._at_attr():
            if self._s.is_c23_attr_start():
                attrs.extend(self._parse_c23_attr_specifier())
                continue
            kw = self._s.advance()
            self._s.expect(TokenKind.LPAREN, context='__attribute__')
            self._s.expect(TokenKind.LPAREN, context='__attribute__')
            while not self._s.at(TokenKind.RPAREN) and not self._s.at_eof():
                if self._s.match(TokenKind.COMMA) is not None:
                    continue
                name_tok = self._s.advance()
                raw_name = name_tok.text
                # Normalize `__aligned__` -> `aligned`.
                if len(raw_name) > 4 and raw_name.startswith('__') and raw_name.endswith('__'):
                    norm_name = raw_name[2:-2]
                else:
                    norm_name = raw_name
                attr_args: list[ExprNode | str] = []
                end_span = name_tok.span
                if self._s.match(TokenKind.LPAREN) is not None:
                    if not self._s.at(TokenKind.RPAREN):
                        attr_args.append(self._parse_attr_arg())
                        while self._s.match(TokenKind.COMMA) is not None:
                            attr_args.append(self._parse_attr_arg())
                    end_span = self._s.expect(TokenKind.RPAREN, context='__attribute__ args').span
                attrs.append(GnuAttr(norm_name, tuple(attr_args), span=kw.span.merge(end_span)))
                if self._s.match(TokenKind.COMMA) is None:
                    break
            self._s.expect(TokenKind.RPAREN, context='__attribute__')
            self._s.expect(TokenKind.RPAREN, context='__attribute__')
        return tuple(attrs)

    def _parse_attr_arg(self) -> ExprNode | str:
        # Handle identifier-only args (e.g. `__printf__`, `__QI__`, `default`) and general constant expressions.
        tok = self._s.peek()
        if tok.kind is TokenKind.IDENT and self._s.peek(1).kind in (TokenKind.COMMA, TokenKind.RPAREN):
            self._s.advance()
            return tok.text
        if tok.kind is TokenKind.STR_LIT and self._s.peek(1).kind in (TokenKind.COMMA, TokenKind.RPAREN):
            self._s.advance()
            return tok.text
        saved = self._s.save()
        try:
            expr = self._parse_assignment()
            if self._s.peek().kind in (TokenKind.COMMA, TokenKind.RPAREN):
                return expr
            self._s.restore(saved)
        except ParseError:
            self._s.restore(saved)
        # Fall back to balanced raw token capture for exotic GNU/Clang attribute arguments
        # (e.g. macOS SDK `availability(macos, introduced=10.12.1)`).
        depth = 0
        parts: list[str] = []
        while not self._s.at_eof():
            t = self._s.peek()
            if depth == 0 and t.kind in (TokenKind.COMMA, TokenKind.RPAREN):
                break
            if t.kind is TokenKind.LPAREN:
                depth += 1
            elif t.kind is TokenKind.RPAREN:
                depth -= 1
            parts.append(self._s.advance().text)
        return ' '.join(parts)

    def _parse_decl_suffix_asm_and_attrs(self) -> tuple[str | None, tuple[GnuAttr, ...]]:
        asm_label: str | None = None
        attrs: list[GnuAttr] = []
        while True:
            if self._s.at(TokenKind.KW_ASM):
                asm_label = self.parse_optional_asm_label()
            elif self._at_attr():
                attrs.extend(self.parse_gnu_attrs())
            else:
                break
        return asm_label, tuple(attrs)

    def parse_optional_asm_label(self) -> str | None:
        if not self._s.at(TokenKind.KW_ASM):
            return None
        self._s.advance()
        self._s.expect(TokenKind.LPAREN, context='asm label')
        parts: list[str] = []
        while self._s.at(TokenKind.STR_LIT):
            parts.append(self._s.advance().text)
        self._s.expect(TokenKind.RPAREN, context='asm label')
        return ''.join(p[1:-1] for p in parts if len(p) >= 2)

    ##
    # Top-level and block declarations.

    def parse_external_decl(self) -> DeclNode:
        while self._s.match(TokenKind.SEMI) is not None:
            if self._s.at_eof():
                return DeclGroup(DeclSpecs(), ())
        while self._s.match(TokenKind.KW_EXTENSION) is not None:
            pass

        if self._s.at(TokenKind.KW_STATIC_ASSERT):
            return self.parse_static_assert()

        if self._s.at(TokenKind.KW_ASM):
            return self._parse_top_level_asm()

        return self.parse_decl_or_funcdef(allow_funcdef=True)

    def _parse_top_level_asm(self) -> TopLevelAsmNode:
        kw = self._s.expect(TokenKind.KW_ASM)
        self._s.expect(TokenKind.LPAREN, context='top-level asm')
        parts: list[str] = []
        while self._s.at(TokenKind.STR_LIT):
            parts.append(self._s.advance().text)
        end = self._s.expect(TokenKind.RPAREN, context='top-level asm')
        self._s.expect(TokenKind.SEMI, context='top-level asm')
        return TopLevelAsmNode(''.join(parts), span=kw.span.merge(end.span))

    def parse_static_assert(self) -> StaticAssertNode:
        kw = self._s.expect(TokenKind.KW_STATIC_ASSERT)
        self._s.expect(TokenKind.LPAREN, context='_Static_assert')
        cond = self._parse_conditional()
        msg: str | None = None
        if self._s.match(TokenKind.COMMA) is not None:
            parts: list[str] = []
            while self._s.at(TokenKind.STR_LIT):
                parts.append(self._s.advance().text)
            msg = ''.join(parts)
        end = self._s.expect(TokenKind.RPAREN, context='_Static_assert')
        self._s.expect(TokenKind.SEMI, context='_Static_assert')
        return StaticAssertNode(cond, msg, span=kw.span.merge(end.span))

    def parse_decl_or_funcdef(self, *, allow_funcdef: bool) -> DeclNode:
        while self._s.match(TokenKind.KW_EXTENSION) is not None:
            pass
        start_span = self._s.peek().span
        specs = self.parse_decl_specs()
        if self._s.match(TokenKind.SEMI) is not None:
            return DeclGroup(specs, (), span=start_span)

        is_typedef = 'typedef' in specs.storage
        first_decl = self.parse_declarator(allow_abstract=False)
        first_asm, first_attrs = self._parse_decl_suffix_asm_and_attrs()

        # Check for function definition (`specs declarator [kr_decls] { ... }`).
        if allow_funcdef and not is_typedef and first_asm is None:
            if self._s.at(TokenKind.LBRACE) or (
                isinstance(self._innermost_func_decl(first_decl), FuncDeclarator) and
                self._s.is_type_start() and
                not self._s.at(TokenKind.SEMI) and
                not self._s.at(TokenKind.COMMA) and
                not self._s.at(TokenKind.ASSIGN)
            ):
                kr_decls: list[DeclGroup] = []
                while not self._s.at(TokenKind.LBRACE) and not self._s.at_eof():
                    d = self.parse_decl_or_funcdef(allow_funcdef=False)
                    if isinstance(d, DeclGroup):
                        kr_decls.append(d)
                # Register function name in enclosing scope, then open parameter scope for body.
                fname = declarator_name(first_decl)
                if fname:
                    self._s.add_non_typedef(fname)
                self._s.push_scope()
                try:
                    self._register_func_param_names(first_decl, kr_decls)
                    body = self._parse_compound_stmt()
                finally:
                    self._s.pop_scope()
                return FuncDefNode(
                    specs=specs,
                    declarator=first_decl,
                    body=body,
                    kr_decls=tuple(kr_decls),
                    attrs=first_attrs,
                    span=start_span.merge(body.span),
                )

        # Regular declaration list (with optional initializers).
        declarators: list[InitDeclarator] = []
        cur_decl: DeclaratorNode = first_decl
        cur_asm: str | None = first_asm
        cur_attrs: tuple[GnuAttr, ...] = first_attrs

        while True:
            dname = declarator_name(cur_decl)
            # Register typedef/variable name immediately so self-referential initializers & subsequent declarators work.
            if dname:
                if is_typedef:
                    self._s.add_typedef(dname)
                else:
                    self._s.add_non_typedef(dname)

            init_val: InitList | ExprNode | None = None
            if self._s.match(TokenKind.ASSIGN) is not None:
                init_val = self.parse_initializer()
            end_attrs = self.parse_gnu_attrs()
            all_attrs = (*cur_attrs, *end_attrs)
            declarators.append(InitDeclarator(
                declarator=cur_decl,
                init=init_val,
                asm_label=cur_asm,
                attrs=all_attrs,
                span=cur_decl.span,  # type: ignore[attr-defined]
            ))
            if self._s.match(TokenKind.COMMA) is None:
                break
            lead_attrs = self.parse_gnu_attrs()
            cur_decl = self.parse_declarator(allow_abstract=False)
            cur_asm, tail_attrs = self._parse_decl_suffix_asm_and_attrs()
            cur_attrs = (*lead_attrs, *tail_attrs)

        end_tok = self._s.expect(TokenKind.SEMI, context='declaration')
        return DeclGroup(specs, tuple(declarators), span=start_span.merge(end_tok.span))

    def _innermost_func_decl(self, decl: DeclaratorNode) -> FuncDeclarator | None:
        cur: DeclaratorNode = decl
        found: FuncDeclarator | None = None
        while True:
            if isinstance(cur, FuncDeclarator):
                found = cur
                cur = cur.inner
            elif isinstance(cur, (PtrDeclarator, ArrayDeclarator)):
                cur = cur.inner
            else:
                return found

    def _register_func_param_names(self, decl: DeclaratorNode, kr_decls: ta.Sequence[DeclGroup]) -> None:
        fdecl = self._innermost_func_decl(decl)
        if fdecl is not None:
            for p in fdecl.params:
                pname = declarator_name(p.declarator)
                if pname:
                    self._s.add_non_typedef(pname)
            for kname in fdecl.kr_names:
                self._s.add_non_typedef(kname)
        for kd in kr_decls:
            for d in kd.declarators:
                pname = declarator_name(d.declarator)
                if pname:
                    self._s.add_non_typedef(pname)

    ##
    # Declaration specifiers (`storage`, `quals`, `type_specs`, `_Alignas`, `__attribute__`).

    def parse_decl_specs(self, *, allow_storage: bool = True) -> DeclSpecs:
        start_span = self._s.peek().span
        storage: list[str] = []
        quals: list[str] = []
        func_specs: list[str] = []
        type_specs: list[TypeSpecNode] = []
        alignas: list[AlignasSpec] = []
        attrs: list[GnuAttr] = []
        has_type_spec = False

        while not self._s.at_eof():
            tok = self._s.peek()
            k = tok.kind

            if k is TokenKind.KW_EXTENSION:
                self._s.advance()
                continue

            if self._at_attr():
                attrs.extend(self.parse_gnu_attrs())
                continue

            if allow_storage and k in STORAGE_CLASS_TOKENS:
                self._s.advance()
                storage.append(k.value)
                continue

            if k in FUNC_SPEC_TOKENS:
                self._s.advance()
                func_specs.append(k.value)
                continue

            if k is TokenKind.KW_ALIGNAS:
                alignas.append(self._parse_alignas())
                continue

            if k is TokenKind.KW_ATOMIC and self._s.peek(1).kind is TokenKind.LPAREN:
                self._s.advance()
                self._s.expect(TokenKind.LPAREN, context='_Atomic(type)')
                tname = self.parse_type_name()
                end = self._s.expect(TokenKind.RPAREN, context='_Atomic(type)')
                type_specs.append(AtomicTypeSpec(tname, span=tok.span.merge(end.span)))
                has_type_spec = True
                continue

            if k in TYPE_QUAL_TOKENS:
                self._s.advance()
                quals.append(k.value)
                continue

            if k in BUILTIN_TYPE_TOKENS:
                self._s.advance()
                type_specs.append(BuiltinTypeSpec(k.value, span=tok.span))
                has_type_spec = True
                continue

            if k in (TokenKind.KW_STRUCT, TokenKind.KW_UNION):
                if has_type_spec:
                    break
                type_specs.append(self._parse_record_spec())
                has_type_spec = True
                continue

            if k is TokenKind.KW_ENUM:
                if has_type_spec:
                    break
                type_specs.append(self._parse_enum_spec())
                has_type_spec = True
                continue

            if k in (TokenKind.KW_TYPEOF, TokenKind.KW_TYPEOF_UNQUAL):
                if has_type_spec:
                    break
                type_specs.append(self._parse_typeof_spec())
                has_type_spec = True
                continue

            if k is TokenKind.IDENT and not has_type_spec and self._s.is_typedef_name(tok.text):
                self._s.advance()
                type_specs.append(TypedefNameSpec(tok.text, span=tok.span))
                has_type_spec = True
                continue

            break

        return DeclSpecs(
            storage=tuple(storage),
            quals=tuple(quals),
            func_specs=tuple(func_specs),
            type_specs=tuple(type_specs),
            alignas=tuple(alignas),
            attrs=tuple(attrs),
            span=start_span,
        )

    def _parse_alignas(self) -> AlignasSpec:
        kw = self._s.expect(TokenKind.KW_ALIGNAS)
        self._s.expect(TokenKind.LPAREN, context='_Alignas')
        target: TypeNameNode | ExprNode
        if self._s.is_type_name_start():
            target = self.parse_type_name()
        else:
            target = self._parse_conditional()
        end = self._s.expect(TokenKind.RPAREN, context='_Alignas')
        return AlignasSpec(target, span=kw.span.merge(end.span))

    def _parse_typeof_spec(self) -> TypeofSpec:
        kw = self._s.advance()
        unqual = kw.kind is TokenKind.KW_TYPEOF_UNQUAL
        self._s.expect(TokenKind.LPAREN, context='typeof_unqual' if unqual else 'typeof')
        target: TypeNameNode | ExprNode
        if self._s.is_type_name_start():
            saved = self._s.save()
            try:
                tname = self.parse_type_name()
                if self._s.at(TokenKind.RPAREN):
                    target = tname
                else:
                    self._s.restore(saved)
                    target = self._parse_expr()
            except ParseError:
                self._s.restore(saved)
                target = self._parse_expr()
        else:
            target = self._parse_expr()
        end = self._s.expect(TokenKind.RPAREN, context='typeof_unqual' if unqual else 'typeof')
        return TypeofSpec(target, unqual=unqual, span=kw.span.merge(end.span))

    def _parse_record_spec(self) -> RecordSpec:
        tok_idx = self._s.pos
        kw = self._s.advance()
        pack_align = self._s.pack_align_at(tok_idx)
        is_union = kw.kind is TokenKind.KW_UNION
        attrs: list[GnuAttr] = list(self.parse_gnu_attrs())
        tag: str | None = None
        if self._s.at(TokenKind.IDENT):
            tag = self._s.advance().text
        members: list[FieldDeclNode | StaticAssertNode] | None = None
        end_span = kw.span
        if self._s.match(TokenKind.LBRACE) is not None:
            members = []
            while not self._s.at(TokenKind.RBRACE) and not self._s.at_eof():
                if self._s.match(TokenKind.SEMI) is not None:
                    continue
                while self._s.match(TokenKind.KW_EXTENSION) is not None:
                    pass
                if self._s.at(TokenKind.KW_STATIC_ASSERT):
                    members.append(self.parse_static_assert())
                    continue
                fspecs = self.parse_decl_specs(allow_storage=False)
                if self._s.match(TokenKind.SEMI) is not None:
                    # Anonymous struct/union member.
                    members.append(FieldDeclNode(fspecs, None, None, (), span=fspecs.span))
                    continue
                while True:
                    fdecl: DeclaratorNode | None = None
                    if not self._s.at(TokenKind.COLON):
                        fdecl = self.parse_declarator(allow_abstract=False)
                    pre_attrs = self.parse_gnu_attrs()
                    bwidth: ExprNode | None = None
                    if self._s.match(TokenKind.COLON) is not None:
                        bwidth = self._parse_conditional()
                    fattrs = (*pre_attrs, *self.parse_gnu_attrs())
                    members.append(FieldDeclNode(fspecs, fdecl, bwidth, fattrs, span=fspecs.span))
                    if self._s.match(TokenKind.COMMA) is None:
                        break
                self._s.expect(TokenKind.SEMI, context='struct/union member')
            end_span = self._s.expect(TokenKind.RBRACE, context='struct/union body').span
            attrs.extend(self.parse_gnu_attrs())
        return RecordSpec(
            is_union=is_union,
            tag=tag,
            members=tuple(members) if members is not None else None,
            attrs=tuple(attrs),
            pack_align=pack_align if members is not None else None,
            span=kw.span.merge(end_span),
        )

    def _parse_enum_spec(self) -> EnumSpec:
        kw = self._s.expect(TokenKind.KW_ENUM)
        attrs: list[GnuAttr] = list(self.parse_gnu_attrs())
        tag: str | None = None
        if self._s.at(TokenKind.IDENT):
            tag = self._s.advance().text
        underlying: TypeNameNode | None = None
        end_span = kw.span
        if self._s.at(TokenKind.COLON) and self._s.is_type_name_start(1):
            self._s.advance()
            underlying = self.parse_type_name()
            end_span = underlying.span
        enumerators: list[EnumeratorNode] | None = None
        if self._s.match(TokenKind.LBRACE) is not None:
            enumerators = []
            while not self._s.at(TokenKind.RBRACE) and not self._s.at_eof():
                ename = self._s.expect(TokenKind.IDENT, context='enumerator')
                # Enumerators live in the ordinary identifier namespace and shadow typedefs.
                self._s.add_non_typedef(ename.text)
                eattrs = self.parse_gnu_attrs()
                eval_expr: ExprNode | None = None
                if self._s.match(TokenKind.ASSIGN) is not None:
                    eval_expr = self._parse_conditional()
                eattrs = (*eattrs, *self.parse_gnu_attrs())
                enumerators.append(EnumeratorNode(ename.text, eval_expr, eattrs, span=ename.span))
                if self._s.match(TokenKind.COMMA) is None:
                    break
            end_span = self._s.expect(TokenKind.RBRACE, context='enum body').span
            attrs.extend(self.parse_gnu_attrs())
        return EnumSpec(
            tag=tag,
            enumerators=tuple(enumerators) if enumerators is not None else None,
            attrs=tuple(attrs),
            underlying=underlying,
            span=kw.span.merge(end_span),
        )

    ##
    # Type names & inside-out declarators.

    def parse_type_name(self, *, allow_storage: bool = False) -> TypeNameNode:
        specs = self.parse_decl_specs(allow_storage=allow_storage)
        decl: DeclaratorNode | None = None
        if self._s.at(TokenKind.STAR) or self._s.at(TokenKind.LPAREN) or self._s.at(TokenKind.LBRACKET):
            decl = self.parse_declarator(allow_abstract=True)
        return TypeNameNode(specs, decl, span=specs.span)

    def parse_declarator(self, *, allow_abstract: bool) -> DeclaratorNode:
        # 1. Collect leading `* [quals/attrs]` pointers (first `*` is outermost, applying to base type first).
        ptr_specs: list[tuple[tuple[str, ...], tuple[GnuAttr, ...], SourceSpan]] = []
        while True:
            self.parse_gnu_attrs()
            if self._s.at(TokenKind.STAR):
                st = self._s.advance()
                pquals: list[str] = []
                pattrs: list[GnuAttr] = []
                while True:
                    if self._s.peek().kind in TYPE_QUAL_TOKENS:
                        pquals.append(self._s.advance().kind.value)
                    elif self._at_attr():
                        pattrs.extend(self.parse_gnu_attrs())
                    else:
                        break
                ptr_specs.append((tuple(pquals), tuple(pattrs), st.span))
            else:
                break

        # 2. Parse core direct-declarator (identifier, parenthesized nested declarator, or abstract hole).
        core: DeclaratorNode = IdentDeclarator(None, span=self._s.peek().span)
        if self._s.at(TokenKind.IDENT):
            id_tok = self._s.advance()
            core = IdentDeclarator(id_tok.text, span=id_tok.span)
        elif self._s.at(TokenKind.LPAREN):
            if allow_abstract and self._looks_like_abstract_param_list():
                core = IdentDeclarator(None, span=self._s.peek().span)
            else:
                self._s.advance()
                core = self.parse_declarator(allow_abstract=allow_abstract)
                self._s.expect(TokenKind.RPAREN, context='parenthesized declarator')
        elif not allow_abstract:
            tok = self._s.peek()
            self._s.error(f'expected declarator name, got {tok.kind.value!r} ({tok.text!r})')

        # 3. Collect postfix array `[...]` and function `(...)` suffixes (skipping C23 `[[...]]` attrs).
        suffixes: list[ta.Callable[[DeclaratorNode], DeclaratorNode]] = []
        while True:
            if self._s.is_c23_attr_start():
                self.parse_gnu_attrs()
            elif self._s.at(TokenKind.LBRACKET):
                suffixes.append(self._parse_array_suffix())
            elif self._s.at(TokenKind.LPAREN):
                suffixes.append(self._parse_func_suffix())
            else:
                break

        # 4. Assemble root-to-leaf: outermost pointers -> reversed suffixes -> core.
        chain: DeclaratorNode = IdentDeclarator(None, span=self._s.peek().span)
        for make_suf in suffixes:
            chain = make_suf(chain)
        for pq_t, pa_t, pspan in reversed(ptr_specs):
            chain = PtrDeclarator(inner=chain, quals=pq_t, attrs=pa_t, span=pspan)
        return _splice_declarator(chain, core)

    def _looks_like_abstract_param_list(self) -> bool:
        """Disambiguate `int (int)` (function parameter list) vs `int (*)(int)` (parenthesized abstract declarator)."""

        nxt = self._s.peek(1).kind
        if nxt in (TokenKind.RPAREN, TokenKind.ELLIPSIS):
            return True
        if self._s.is_type_start(1):
            # Guard against `int (__attribute__((...)) *)(int)` where attrs precede `*`.
            if nxt is TokenKind.KW_ATTRIBUTE:
                saved = self._s.save()
                self._s.advance()
                self.parse_gnu_attrs()
                after = self._s.peek().kind
                self._s.restore(saved)
                return after not in (TokenKind.STAR, TokenKind.LBRACKET, TokenKind.LPAREN)
            return True
        return False

    def _parse_array_suffix(self) -> ta.Callable[[DeclaratorNode], DeclaratorNode]:
        lb = self._s.expect(TokenKind.LBRACKET)
        quals: list[str] = []
        is_static = False
        while True:
            if self._s.match(TokenKind.KW_STATIC) is not None:
                is_static = True
            elif self._s.peek().kind in TYPE_QUAL_TOKENS:
                quals.append(self._s.advance().kind.value)
            else:
                break
        is_vla_star = False
        size_expr: ExprNode | None = None
        if self._s.at(TokenKind.STAR) and self._s.peek(1).kind is TokenKind.RBRACKET:
            self._s.advance()
            is_vla_star = True
        elif not self._s.at(TokenKind.RBRACKET):
            size_expr = self._parse_assignment()
        rb = self._s.expect(TokenKind.RBRACKET, context='array declarator')
        span = lb.span.merge(rb.span)
        quals_t = tuple(quals)
        return lambda inner: ArrayDeclarator(
            inner=inner,
            size=size_expr,
            is_static=is_static,
            is_vla_star=is_vla_star,
            quals=quals_t,
            span=span,
        )

    def _parse_func_suffix(self) -> ta.Callable[[DeclaratorNode], DeclaratorNode]:
        lp = self._s.expect(TokenKind.LPAREN)
        if self._s.at(TokenKind.RPAREN):
            rp = self._s.advance()
            span = lp.span.merge(rp.span)
            return lambda inner: FuncDeclarator(inner=inner, params=(), vararg=False, unprototyped=True, span=span)

        # K&R identifier list (`int f(a, b) int a; int b; { ... }`).
        if self._s.at(TokenKind.IDENT) and not self._s.is_typedef_name(self._s.peek().text):
            kr_names = [self._s.advance().text]
            while self._s.match(TokenKind.COMMA) is not None:
                kr_names.append(self._s.expect(TokenKind.IDENT, context='K&R parameter name').text)
            rp = self._s.expect(TokenKind.RPAREN, context='K&R parameter list')
            span = lp.span.merge(rp.span)
            kr_t = tuple(kr_names)
            return lambda inner: FuncDeclarator(
                inner=inner,
                params=(),
                vararg=False,
                unprototyped=True,
                kr_names=kr_t,
                span=span,
            )

        # ANSI / C11 typed parameter list.
        params: list[ParamDeclNode] = []
        vararg = False
        self._s.push_scope()
        try:
            while not self._s.at(TokenKind.RPAREN) and not self._s.at_eof():
                if self._s.match(TokenKind.ELLIPSIS) is not None:
                    vararg = True
                    break
                pspecs = self.parse_decl_specs(allow_storage=True)
                pdecl: DeclaratorNode | None = None
                if not self._s.at(TokenKind.COMMA) and not self._s.at(TokenKind.RPAREN):
                    pdecl = self.parse_declarator(allow_abstract=True)
                pattrs = self.parse_gnu_attrs()
                pname = declarator_name(pdecl)
                if pname:
                    self._s.add_non_typedef(pname)
                params.append(ParamDeclNode(pspecs, pdecl, pattrs, span=pspecs.span))
                if self._s.match(TokenKind.COMMA) is None:
                    break
        finally:
            self._s.pop_scope()
        rp = self._s.expect(TokenKind.RPAREN, context='parameter list')
        span = lp.span.merge(rp.span)
        params_t = tuple(params)
        return lambda inner: FuncDeclarator(
            inner=inner,
            params=params_t,
            vararg=vararg,
            unprototyped=False,
            span=span,
        )

    ##
    # Initializers (with nested & GNU range designators).

    def parse_initializer(self) -> InitList | ExprNode:
        if self._s.at(TokenKind.LBRACE):
            return self.parse_init_list()
        return self._parse_assignment()

    def parse_init_list(self) -> InitList:
        lb = self._s.expect(TokenKind.LBRACE)
        items: list[InitItem] = []
        while not self._s.at(TokenKind.RBRACE) and not self._s.at_eof():
            item_span = self._s.peek().span
            designators: list[DesignatorNode] = []
            while self._s.at(TokenKind.DOT) or self._s.at(TokenKind.LBRACKET):
                if self._s.match(TokenKind.DOT) is not None:
                    ftok = self._s.expect(TokenKind.IDENT, context='field designator')
                    designators.append(FieldDesignator(ftok.text, span=ftok.span))
                else:
                    bl = self._s.expect(TokenKind.LBRACKET)
                    lo = self._parse_conditional()
                    hi: ExprNode | None = None
                    if self._s.match(TokenKind.ELLIPSIS) is not None:
                        hi = self._parse_conditional()
                    br = self._s.expect(TokenKind.RBRACKET, context='array designator')
                    designators.append(IndexDesignator(lo, hi, span=bl.span.merge(br.span)))
            if designators:
                self._s.expect(TokenKind.ASSIGN, context='designated initializer')
            elif self._s.at(TokenKind.IDENT) and self._s.peek(1).kind is TokenKind.COLON:
                # Obsolete GNU `field: value` designator syntax.
                ftok = self._s.advance()
                self._s.advance()
                designators.append(FieldDesignator(ftok.text, span=ftok.span))

            val = self.parse_initializer()
            items.append(InitItem(val, tuple(designators), span=item_span.merge(val.node_span())))
            if self._s.match(TokenKind.COMMA) is None:
                break
        rb = self._s.expect(TokenKind.RBRACE, context='initializer list')
        return InitList(tuple(items), span=lb.span.merge(rb.span))
