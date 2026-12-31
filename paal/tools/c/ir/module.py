"""Module, function, basic-block, type-definition, and global-data containers for `paal.tools.c`'s C-IR."""
from ....utils import dataclasses as dc
from ....utils.abstract import Abstract
from ....utils.enum import Enum
from ..configs import SymbolVisibility
from ..targets import TargetSpec
from .ops import IrInst
from .ops import IrTerm
from .types import IrType


##


class Linkage(Enum):
    INTERNAL = 'internal'
    EXTERNAL = 'external'
    COMMON = 'common'
    WEAK = 'weak'


##
# Global data initializer items.


class DataItem(Abstract):
    pass


@dc.dataclass(frozen=True, slots=True)
class DataZero(DataItem):
    size: int


@dc.dataclass(frozen=True, slots=True)
class DataBytes(DataItem):
    data: bytes


@dc.dataclass(frozen=True, slots=True)
class DataInt(DataItem):
    size: int  # 1, 2, 4, or 8
    value: int


@dc.dataclass(frozen=True, slots=True)
class DataFloat(DataItem):
    size: int  # 4 or 8
    value: float


@dc.dataclass(frozen=True, slots=True)
class DataSymRef(DataItem):
    symbol: str
    offset: int = 0


##
# Module-level declarations.


@dc.dataclass(frozen=True, slots=True)
class IrTypeField:
    ty: IrType
    count: int = 1


@dc.dataclass(frozen=True, slots=True)
class IrTypeDef:
    name: str
    align: int
    size: int
    fields: tuple[IrTypeField, ...] = ()
    variants: tuple[tuple[IrTypeField, ...], ...] = ()
    is_union: bool = False


@dc.dataclass(frozen=True, slots=True)
class IrGlobal:
    name: str
    align: int
    linkage: Linkage = Linkage.EXTERNAL
    visibility: SymbolVisibility = SymbolVisibility.DEFAULT
    readonly: bool = False
    thread_local: bool = False
    section: str | None = None
    items: tuple[DataItem, ...] = ()


@dc.dataclass(frozen=True, slots=True)
class IrParam:
    name: str
    ty: IrType


@dc.dataclass(frozen=True, slots=True)
class IrBlock:
    label: str
    insts: tuple[IrInst, ...]
    term: IrTerm


@dc.dataclass(frozen=True, slots=True)
class IrFunction:
    name: str
    ret_ty: IrType
    params: tuple[IrParam, ...]
    blocks: tuple[IrBlock, ...]
    linkage: Linkage = Linkage.EXTERNAL
    visibility: SymbolVisibility = SymbolVisibility.DEFAULT
    vararg: bool = False
    is_inline: bool = False
    is_always_inline: bool = False
    is_noinline: bool = False
    is_noreturn: bool = False
    is_cold: bool = False
    is_constructor: bool = False
    constructor_priority: int | None = None
    is_destructor: bool = False
    destructor_priority: int | None = None
    section: str | None = None


@dc.dataclass(frozen=True, slots=True)
class IrModule:
    name: str
    target: TargetSpec
    typedefs: tuple[IrTypeDef, ...] = ()
    globals_: tuple[IrGlobal, ...] = ()
    functions: tuple[IrFunction, ...] = ()
    extern_symbols: frozenset[str] = frozenset()
    weak_extern_symbols: frozenset[str] = frozenset()
