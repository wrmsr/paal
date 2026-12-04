"""
Symbols name positions (or extents) in a Module. The definition is a small closed family: defined at a section+offset, a
'common' block (gas `.comm` - merged by the linker), or undefined (an external reference). Names are stored verbatim -
asm never applies platform decoration like Mach-O's leading underscore; callers say exactly what they mean.
"""
import enum

from ..utils import dataclasses as dc
from ..utils.abstract import Abstract
from ..utils.enum import Enum
from .sections import Section


##


class SymbolBinding(Enum):
    LOCAL = enum.auto()
    GLOBAL = enum.auto()


class SymbolKind(Enum):
    NONE = enum.auto()
    FUNCTION = enum.auto()
    OBJECT = enum.auto()


##


class SymbolDef(Abstract):
    __slots__ = ()


@dc.dataclass(frozen=True, slots=True)
class SectionSymbolDef(SymbolDef):
    section: Section
    offset: int


@dc.dataclass(frozen=True, slots=True)
class CommonSymbolDef(SymbolDef):
    size: int
    alignment: int


@dc.dataclass(frozen=True, slots=True)
class UndefinedSymbolDef(SymbolDef):
    pass


##


@dc.dataclass(frozen=True, slots=True)
class Symbol:
    name: str
    binding: SymbolBinding
    kind: SymbolKind
    defn: SymbolDef
    size: int = 0
