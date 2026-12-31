"""Addresses and bytes in a placed image, checked independently of both code emitters."""
import pytest

from ..arch.amd64.relocationkinds import Amd64RelocationKind as K  # noqa: N817
from ..arch.arm64.lite.fields import Arm64RelocationKind
from ..fragments import Fragment
from ..linking import Amd64Linker
from ..linking import Arm64Linker
from ..linking import link_module
from ..linking import resolve_fragment
from ..lite.errors import RelocationError
from ..modules import Module
from ..relocations import Relocation
from ..sections import SectionKind


@pytest.mark.parametrize(('linker', 'kind'), [(Amd64Linker(), K.ABS64), (Arm64Linker(), Arm64RelocationKind.ABS64)])
def test_patches_the_section_containing_the_pointer(linker, kind):
    m = Module()
    m.section(SectionKind.TEXT).put(b'abcdefgh')
    m.define_symbol('f', SectionKind.TEXT, 0)
    ro = m.section(SectionKind.RODATA)
    ro.align_to(16)
    ro.put(bytes(8), [Relocation(0, kind, 'f', 1)])
    m.define_symbol('table', SectionKind.RODATA, 0)
    data = m.section(SectionKind.DATA)
    data.put(b'abcd')
    data.put(bytes(8), [Relocation(0, kind, 'table')])
    # Relink at a different base. The module's relocations stay section-relative.
    for base in (0x4000, 0x4001):
        image = link_module(linker, m, base=base)
        assert image.address_of('table') == 0x4010
        assert image.data[:8] == b'abcdefgh'
        assert image.data[0x4010 - base:] == (base + 1).to_bytes(8, 'little') + b'abcd' + (0x4010).to_bytes(8, 'little')


def test_pc_relative_data_uses_the_placed_address():
    m = Module()
    m.section(SectionKind.TEXT).put(b'abcdefgh')
    m.define_symbol('f', SectionKind.TEXT, 0)
    m.section(SectionKind.DATA).put(bytes(4), [Relocation(0, K.PC32, 'f', -4)])
    image = link_module(Amd64Linker(), m, base=0x1000)
    assert image.data == b'abcdefgh' + (-12).to_bytes(4, 'little', signed=True)


def test_relocation_cannot_straddle_sections():
    m = Module()
    m.section(SectionKind.TEXT).put(bytes(4), [Relocation(0, K.ABS64, 'target')])
    m.section(SectionKind.DATA).put(bytes(8))
    with pytest.raises(RelocationError, match='outside'):
        link_module(Amd64Linker(), m, base=0, extra_symbols={'target': 1})


@pytest.mark.parametrize(('linker', 'kind', 'width'), [
    (Amd64Linker(), K.PC32, 4),
    (Amd64Linker(), K.ABS64, 8),
    (Arm64Linker(), Arm64RelocationKind.CALL26, 4),
    (Arm64Linker(), Arm64RelocationKind.ABS64, 8),
])
def test_fragment_field_bounds(linker, kind, width):
    def patch(size, offset):
        frag = Fragment(bytes(size), [Relocation(offset, kind, 'target')])
        return resolve_fragment(linker, frag, base=0, symbols={'target': 16})

    for size in (width, 12):
        end = size - width
        for offset in (0, end):
            data = patch(size, offset)
            assert len(data) == size
            assert data[:offset] == bytes(offset)
            assert any(data[offset:offset + width])
            assert data[offset + width:] == bytes(end - offset)
        for offset in (-width, -1, end + 1, size):
            with pytest.raises(RelocationError, match='outside'):
                patch(size, offset)


def test_amd64_relocation_ranges():
    def patch(kind, value):
        frag = Fragment(bytes(4), [Relocation(0, kind, 'target', 1)])
        return resolve_fragment(Amd64Linker(), frag, base=0, symbols={'target': value - 1})

    for k in (K.PC32, K.PLT32, K.ABS32S):
        assert patch(k, -(1 << 31)) == bytes.fromhex('00000080')
        assert patch(k, (1 << 31) - 1) == bytes.fromhex('ffffff7f')
        for value in (-(1 << 31) - 1, 1 << 31):
            with pytest.raises(RelocationError, match='out of range'):
                patch(k, value)
    assert patch(K.ABS32S, 0xffffffff80000000) == bytes.fromhex('00000080')
    assert patch(K.ABS32, 0xffffffff) == bytes.fromhex('ffffffff')
    for value in (-1, 1 << 32):
        with pytest.raises(RelocationError, match='out of range'):
            patch(K.ABS32, value)
    with pytest.raises(RelocationError, match='GOTPCREL'):
        patch(K.GOTPCREL, 100)


def test_arm64_extra_relocations():
    # ABS32
    frag = Fragment(bytes(4), [Relocation(0, Arm64RelocationKind.ABS32, 't', 4)])
    got = resolve_fragment(Arm64Linker(), frag, base=0, symbols={'t': 0x12345670})
    assert got == (0x12345674).to_bytes(4, 'little')

    # PREL32 (signed 32-bit PC-relative)
    frag_p = Fragment(bytes(4), [Relocation(0, Arm64RelocationKind.PREL32, 't', 0)])
    assert resolve_fragment(Arm64Linker(), frag_p, base=0x2000, symbols={'t': 0x1fc0}) == (-0x40).to_bytes(
        4, 'little', signed=True,
    )

    # CONDBR19 (e.g. `b.eq` base word 0x54000000, target +16 -> imm19 = 4 at bits [23:5])
    base_word = (0x54000000).to_bytes(4, 'little')
    frag_c = Fragment(base_word, [Relocation(0, Arm64RelocationKind.CONDBR19, 't', 0)])
    patched = int.from_bytes(resolve_fragment(Arm64Linker(), frag_c, base=0x1000, symbols={'t': 0x1010}), 'little')
    assert patched == (0x54000000 | (4 << 5))

    # CONDBR19 negative offset (-8 -> imm19 = -2 & 0x7ffff)
    patched_neg = int.from_bytes(resolve_fragment(Arm64Linker(), frag_c, base=0x1000, symbols={'t': 0x0ff8}), 'little')
    assert patched_neg == (0x54000000 | (((-2) & 0x7ffff) << 5))
