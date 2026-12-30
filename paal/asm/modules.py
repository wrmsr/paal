"""
A Module is the arch-neutral meeting point: sections, symbols, and (inside the sections) relocations. It is what the
object-file writers serialize and what the in-memory resolver links for JIT use.

Symbols referenced by relocations but never defined become undefined (external) symbols at write/link time -
`undefined_symbol_names` enumerates them. Defining a symbol twice is an error.
"""
import typing as ta

from ..utils import check
from .errors import SymbolError
from .fragments import Fragment
from .labels import Label
from .lite.errors import RelocationError
from .relocations import Relocation
from .sections import Section
from .sections import SectionKind
from .symbols import CommonSymbolDef
from .symbols import SectionSymbolDef
from .symbols import Symbol
from .symbols import SymbolBinding
from .symbols import SymbolKind
from .symbols import SymbolVisibility
from .symbols import UndefinedSymbolDef


##


class Module:
    def __init__(self) -> None:
        super().__init__()

        self._sections: dict[SectionKind, Section] = {}
        self._symbols: dict[str, Symbol] = {}

    #

    def section(self, kind: SectionKind) -> Section:
        try:
            return self._sections[kind]
        except KeyError:
            sec = Section(kind)
            self._sections[kind] = sec
            return sec

    @property
    def sections(self) -> ta.Sequence[Section]:
        return tuple(self._sections[k] for k in SectionKind if k in self._sections)

    @property
    def symbols(self) -> ta.Mapping[str, Symbol]:
        return self._symbols

    #

    def add_symbol(self, sym: Symbol) -> Symbol:
        if sym.name in self._symbols:
            raise SymbolError(f'symbol already defined: {sym.name!r}')
        if isinstance(sym.defn, SectionSymbolDef):
            check.arg(
                self._sections.get(sym.defn.section.kind) is sym.defn.section,
                lambda: f'symbol {sym.name!r} defined against a foreign section',
            )
        self._symbols[sym.name] = sym
        return sym

    def set_symbol_binding(self, name: str, binding: SymbolBinding) -> Symbol:
        sym = self._symbols.get(name)
        if sym is None:
            raise SymbolError(f'symbol not defined: {name!r}')
        updated = Symbol(sym.name, binding, sym.kind, sym.defn, sym.size, sym.visibility)
        self._symbols[name] = updated
        return updated

    def set_symbol_visibility(self, name: str, visibility: SymbolVisibility) -> Symbol:
        sym = self._symbols.get(name)
        if sym is None:
            raise SymbolError(f'symbol not defined: {name!r}')
        updated = Symbol(sym.name, sym.binding, sym.kind, sym.defn, sym.size, visibility)
        self._symbols[name] = updated
        return updated

    def define_symbol(
            self,
            name: str,
            section: SectionKind,
            offset: int,
            *,
            binding: SymbolBinding = SymbolBinding.LOCAL,
            kind: SymbolKind = SymbolKind.NONE,
            size: int = 0,
    ) -> Symbol:
        sec = self.section(section)
        check.arg(0 <= offset <= sec.size, lambda: f'symbol offset {offset} outside section')

        return self.add_symbol(Symbol(
            name=name,
            binding=binding,
            kind=kind,
            defn=SectionSymbolDef(sec, offset),
            size=size,
        ))

    def define_common_symbol(self, name: str, size: int, *, alignment: int = 1) -> Symbol:
        check.arg(size > 0)
        check.arg(alignment > 0)

        return self.add_symbol(Symbol(
            name=name,
            binding=SymbolBinding.GLOBAL,
            kind=SymbolKind.OBJECT,
            defn=CommonSymbolDef(size, alignment),
            size=size,
        ))

    def place_fragment(
            self,
            name: str,
            frag: Fragment,
            *,
            section: SectionKind = SectionKind.TEXT,
            binding: SymbolBinding = SymbolBinding.LOCAL,
            kind: SymbolKind = SymbolKind.FUNCTION,
            fill: bytes = b'\x00',
    ) -> Symbol:
        """
        Appends a Fragment's bytes to a section, rebasing its relocations and rewriting fragment-local Label targets
        into symbol-plus-addend form against the new symbol, which is defined at the placement offset.
        """

        sec = self.section(section)
        sec.align_to(frag.alignment, fill=fill)

        relocations: list[Relocation] = []
        for r in frag.relocations:
            if isinstance(r.target, Label):
                try:
                    lo = frag.label_offsets[r.target]
                except KeyError:
                    raise RelocationError(f'relocation targets label unknown to fragment: {r.target!r}') from None
                r = r.retargeted(name, addend_delta=lo)
            relocations.append(r)

        off = sec.put(frag.data, relocations)

        return self.add_symbol(Symbol(
            name=name,
            binding=binding,
            kind=kind,
            defn=SectionSymbolDef(sec, off),
            size=len(frag.data),
        ))

    #

    def undefined_symbol_names(self) -> ta.Sequence[str]:
        out: set[str] = set()
        for sec in self.sections:
            for r in sec.relocations:
                tgt = check.isinstance(r.target, str)
                if tgt not in self._symbols:
                    out.add(tgt)
        return sorted(out)

    def undefined_symbols(self) -> ta.Sequence[Symbol]:
        return tuple(
            Symbol(
                name=n,
                binding=SymbolBinding.GLOBAL,
                kind=SymbolKind.NONE,
                defn=UndefinedSymbolDef(),
            )
            for n in self.undefined_symbol_names()
        )
