"""Lexical scope stack tracking C ordinary identifiers, typedefs, enums, and struct/union/enum tags."""

from ....utils import dataclasses as dc
from ....utils.enum import Enum
from ..ir.ops import Reg
from ..types import CType
from ..types import EnumType
from ..types import RecordRefType


##


class SymKind(Enum):
    LOCAL = 'local'
    STATIC_LOCAL = 'static_local'
    GLOBAL = 'global'
    FUNC = 'func'
    ENUM_CONST = 'enum_const'


@dc.dataclass(frozen=True, slots=True)
class SymbolEntry:
    name: str
    ty: CType
    kind: SymKind
    ir_name: str = ''
    addr_reg: Reg | None = None
    vla_size_reg: Reg | None = None
    enum_value: int | None = None
    is_extern: bool = False
    is_static: bool = False
    is_thread_local: bool = False
    is_inline: bool = False
    is_noreturn: bool = False
    is_cold: bool = False


class Scope:
    def __init__(self, parent: Scope | None = None) -> None:
        super().__init__()

        self._parent = parent
        self._symbols: dict[str, SymbolEntry] = {}
        self._typedefs: dict[str, CType] = {}
        self._tags: dict[str, RecordRefType | EnumType] = {}

    @property
    def parent(self) -> Scope | None:
        return self._parent

    def define_symbol(self, entry: SymbolEntry) -> None:
        self._symbols[entry.name] = entry

    def define_typedef(self, name: str, ty: CType) -> None:
        self._typedefs[name] = ty

    def define_tag(self, name: str, ty: RecordRefType | EnumType) -> None:
        self._tags[name] = ty

    def lookup_symbol_local(self, name: str) -> SymbolEntry | None:
        return self._symbols.get(name)

    def lookup_typedef_local(self, name: str) -> CType | None:
        return self._typedefs.get(name)

    def lookup_tag_local(self, name: str) -> RecordRefType | EnumType | None:
        return self._tags.get(name)

    def lookup_symbol(self, name: str) -> SymbolEntry | None:
        cur: Scope | None = self
        while cur is not None:
            if (e := cur.lookup_symbol_local(name)) is not None:
                return e
            cur = cur.parent
        return None

    def lookup_typedef(self, name: str) -> CType | None:
        cur: Scope | None = self
        while cur is not None:
            if (t := cur.lookup_typedef_local(name)) is not None:
                return t
            cur = cur.parent
        return None

    def lookup_tag(self, name: str) -> RecordRefType | EnumType | None:
        cur: Scope | None = self
        while cur is not None:
            if (t := cur.lookup_tag_local(name)) is not None:
                return t
            cur = cur.parent
        return None


class ScopeStack:
    def __init__(self) -> None:
        super().__init__()

        self._global = Scope(None)
        self._current = self._global

    @property
    def global_scope(self) -> Scope:
        return self._global

    @property
    def current(self) -> Scope:
        return self._current

    @property
    def is_global(self) -> bool:
        return self._current is self._global

    def push(self) -> Scope:
        self._current = Scope(self._current)
        return self._current

    def push_existing(self, scope: Scope) -> Scope:
        self._current = scope
        return self._current

    def pop(self) -> None:
        if self._current.parent is not None:
            self._current = self._current.parent

    def define_symbol(self, entry: SymbolEntry) -> None:
        self._current.define_symbol(entry)

    def define_typedef(self, name: str, ty: CType) -> None:
        self._current.define_typedef(name, ty)

    def define_tag(self, name: str, ty: RecordRefType | EnumType) -> None:
        self._current.define_tag(name, ty)

    def lookup_symbol(self, name: str) -> SymbolEntry | None:
        return self._current.lookup_symbol(name)

    def lookup_symbol_local(self, name: str) -> SymbolEntry | None:
        return self._current.lookup_symbol_local(name)

    def lookup_typedef(self, name: str) -> CType | None:
        return self._current.lookup_typedef(name)

    def lookup_tag(self, name: str) -> RecordRefType | EnumType | None:
        return self._current.lookup_tag(name)

    def lookup_tag_local(self, name: str) -> RecordRefType | EnumType | None:
        return self._current.lookup_tag_local(name)
