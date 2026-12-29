import enum

import pytest

from ..errors import SymbolError
from ..fragments import Fragment
from ..labels import Label
from ..lite.relocations import RelocationKind
from ..modules import Module
from ..relocations import Relocation
from ..sections import Section
from ..sections import SectionKind
from ..symbols import CommonSymbolDef
from ..symbols import SectionSymbolDef
from ..symbols import SymbolBinding
from ..symbols import SymbolKind


class DummyRelocationKind(RelocationKind):
    ABS = enum.auto()
    PC = enum.auto()


def test_place_fragment():
    m = Module()
    l = Label('local_target')
    frag = Fragment(
        data=b'\x90' * 16,
        relocations=(
            Relocation(0, DummyRelocationKind.PC, 'extern_fn', -4),
            Relocation(8, DummyRelocationKind.ABS, l, 0),
        ),
        label_offsets={l: 12},
        alignment=4,
    )

    m.section(SectionKind.TEXT).put(b'\xcc' * 3)  # offset the placement
    sym = m.place_fragment('my_func', frag, binding=SymbolBinding.GLOBAL)

    sec = m.section(SectionKind.TEXT)
    assert sec.size == 4 + 16  # 3 bytes, padded to 4, then 16
    assert sec.data[4:] == b'\x90' * 16

    assert sym.name == 'my_func'
    assert sym.binding is SymbolBinding.GLOBAL
    assert sym.kind is SymbolKind.FUNCTION
    assert isinstance(sym.defn, SectionSymbolDef)
    assert sym.defn.section is sec
    assert sym.defn.offset == 4
    assert sym.size == 16

    rs = sec.relocations
    assert len(rs) == 2
    assert rs[0].offset == 4
    assert rs[0].target == 'extern_fn'
    assert rs[0].addend == -4
    # the label-targeted relocation was rewritten to symbol+addend
    assert rs[1].offset == 12
    assert rs[1].target == 'my_func'
    assert rs[1].addend == 12

    assert m.undefined_symbol_names() == ['extern_fn']


def test_duplicate_symbol_fails():
    m = Module()
    m.define_symbol('x', SectionKind.DATA, 0)
    with pytest.raises(SymbolError):
        m.define_symbol('x', SectionKind.DATA, 0)


def test_foreign_section_symbol_fails():
    m = Module()
    other = Section(SectionKind.TEXT)
    from ..symbols import Symbol  # noqa: PLC0415

    with pytest.raises(ValueError):  # noqa: PT011
        m.add_symbol(Symbol('f', SymbolBinding.LOCAL, SymbolKind.NONE, SectionSymbolDef(other, 0)))


def test_bss():
    m = Module()
    bss = m.section(SectionKind.BSS)
    assert bss.reserve(10) == 0
    assert bss.reserve(4, alignment=8) == 16
    assert bss.size == 20
    with pytest.raises(ValueError):  # noqa: PT011
        bss.put(b'\x00')
    with pytest.raises(ValueError):  # noqa: PT011
        _ = bss.data


def test_data_section():
    m = Module()
    data = m.section(SectionKind.DATA)
    assert data.put(b'\x01\x02') == 0
    assert data.align_to(8) == 8
    assert data.put(b'\x03') == 8
    assert data.data == b'\x01\x02\x00\x00\x00\x00\x00\x00\x03'
    assert data.alignment == 8
    with pytest.raises(ValueError):  # noqa: PT011
        data.reserve(4)


def test_align_fill_cycles():
    sec = Section(SectionKind.TEXT)
    sec.put(b'\xcc')
    sec.align_to(8, fill=b'\xab\xcd')
    assert sec.data == b'\xcc' + b'\xab\xcd\xab\xcd\xab\xcd\xab'


def test_common_symbol():
    m = Module()
    sym = m.define_common_symbol('buf', 4096, alignment=16)
    assert isinstance(sym.defn, CommonSymbolDef)
    assert sym.defn.size == 4096
    assert sym.defn.alignment == 16
    assert sym.binding is SymbolBinding.GLOBAL


def test_sections_ordered():
    m = Module()
    m.section(SectionKind.BSS)
    m.section(SectionKind.TEXT)
    m.section(SectionKind.DATA)
    assert [s.kind for s in m.sections] == [SectionKind.TEXT, SectionKind.DATA, SectionKind.BSS]
