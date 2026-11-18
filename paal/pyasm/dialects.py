"""
The two assembly-text dialects pyasm speaks: the GNU/ELF one (linux) and the Mach-O one (darwin). The instruction syntax
is nearly identical; what differs is the spelling of symbol-reference operators (`:lo12:sym` vs `sym@pageoff`, `sym@plt`
vs plain, ...), so printers and parsers take a dialect.
"""
import enum

from ..utils.enum import Enum


##


class AsmDialect(Enum):
    ELF = enum.auto()
    MACHO = enum.auto()
