"""Parser cursor state, checkpoint backtracking, and scoped C typedef-name table."""
import typing as ta

from ..errors import ParseError
from .spans import SourceSpan
from .tokens import BUILTIN_TYPE_TOKENS
from .tokens import FUNC_SPEC_TOKENS
from .tokens import STORAGE_CLASS_TOKENS
from .tokens import TYPE_QUAL_TOKENS
from .tokens import Token
from .tokens import TokenKind


##


_DEFAULT_BUILTIN_TYPEDEFS: frozenset[str] = frozenset({
    '__builtin_va_list',
    '__uint128_t',
    '__int128_t',
})


class ParseState:
    """Mutable cursor over a tokenized translation unit plus lexical typedef-name shadowing."""

    def __init__(
            self,
            tokens: ta.Sequence[Token],
            *,
            builtin_typedefs: ta.AbstractSet[str] = _DEFAULT_BUILTIN_TYPEDEFS,
            pack_aligns: ta.Mapping[int, int] | None = None,
    ) -> None:
        super().__init__()

        self._tokens = tokens
        self._pos = 0
        self._n = len(tokens)
        self._pack_aligns: ta.Mapping[int, int] = pack_aligns if pack_aligns is not None else {}
        # Each scope maps ident -> True (typedef name) or False (shadowed by non-typedef symbol).
        self._scopes: list[dict[str, bool]] = [{name: True for name in builtin_typedefs}]

    def pack_align_at(self, idx: int) -> int | None:
        return self._pack_aligns.get(idx)

    @property
    def pos(self) -> int:
        return self._pos

    def save(self) -> int:
        return self._pos

    def restore(self, saved: int) -> None:
        self._pos = saved

    def peek(self, offset: int = 0) -> Token:
        idx = self._pos + offset
        if idx >= self._n:
            return self._tokens[-1]
        return self._tokens[idx]

    def at(self, kind: TokenKind) -> bool:
        return self.peek().kind is kind

    def at_eof(self) -> bool:
        return self.peek().kind is TokenKind.EOF

    def advance(self) -> Token:
        tok = self.peek()
        if self._pos < self._n - 1:
            self._pos += 1
        return tok

    def match(self, kind: TokenKind) -> Token | None:
        if self.peek().kind is kind:
            return self.advance()
        return None

    def expect(self, kind: TokenKind, *, context: str = '') -> Token:
        tok = self.peek()
        if tok.kind is not kind:
            ctx = f' ({context})' if context else ''
            raise ParseError(
                f'expected {kind.value!r}, got {tok.kind.value!r} ({tok.text!r}){ctx}',
                location=tok.span.to_location(),
            )
        return self.advance()

    def error(self, msg: str, *, span: SourceSpan | None = None) -> ta.NoReturn:
        sp = span if span is not None else self.peek().span
        raise ParseError(msg, location=sp.to_location())

    # Scoped typedef-name tracking (C11 6.2.1 lexical shadowing).

    def push_scope(self) -> None:
        self._scopes.append({})

    def pop_scope(self) -> None:
        if len(self._scopes) > 1:
            self._scopes.pop()

    def add_typedef(self, name: str) -> None:
        self._scopes[-1][name] = True

    def add_non_typedef(self, name: str) -> None:
        self._scopes[-1][name] = False

    def is_typedef_name(self, name: str) -> bool:
        for scope in reversed(self._scopes):
            val = scope.get(name)
            if val is not None:
                return val
        return False

    def is_c23_attr_start(self, offset: int = 0) -> bool:
        return (
            self.peek(offset).kind is TokenKind.LBRACKET and
            self.peek(offset + 1).kind is TokenKind.LBRACKET
        )

    def skip_c23_attrs_offset(self, offset: int = 0) -> int:
        while self.is_c23_attr_start(offset):
            offset += 2
            depth = 2
            while depth > 0:
                tk = self.peek(offset).kind
                if tk is TokenKind.EOF:
                    return offset
                if tk is TokenKind.LBRACKET:
                    depth += 1
                elif tk is TokenKind.RBRACKET:
                    depth -= 1
                offset += 1
        return offset

    def is_type_start(self, offset: int = 0) -> bool:
        if self.is_c23_attr_start(offset):
            offset = self.skip_c23_attrs_offset(offset)
        tok = self.peek(offset)
        k = tok.kind
        if k in BUILTIN_TYPE_TOKENS or k in TYPE_QUAL_TOKENS or k in STORAGE_CLASS_TOKENS or k in FUNC_SPEC_TOKENS:
            return True
        if k in (
            TokenKind.KW_STRUCT,
            TokenKind.KW_UNION,
            TokenKind.KW_ENUM,
            TokenKind.KW_TYPEOF,
            TokenKind.KW_TYPEOF_UNQUAL,
            TokenKind.KW_ALIGNAS,
            TokenKind.KW_ATTRIBUTE,
            TokenKind.KW_EXTENSION,
        ):
            return True
        if k is TokenKind.IDENT:
            return self.is_typedef_name(tok.text)
        return False

    def is_type_name_start(self, offset: int = 0) -> bool:
        """True if token at `offset` can begin a `type-name` (no storage-class specifiers)."""

        if self.is_c23_attr_start(offset):
            offset = self.skip_c23_attrs_offset(offset)
        tok = self.peek(offset)
        k = tok.kind
        if k in BUILTIN_TYPE_TOKENS or k in TYPE_QUAL_TOKENS:
            return True
        if k in (
            TokenKind.KW_STRUCT,
            TokenKind.KW_UNION,
            TokenKind.KW_ENUM,
            TokenKind.KW_TYPEOF,
            TokenKind.KW_TYPEOF_UNQUAL,
            TokenKind.KW_ATTRIBUTE,
            TokenKind.KW_EXTENSION,
        ):
            return True
        if k is TokenKind.IDENT:
            return self.is_typedef_name(tok.text)
        return False
