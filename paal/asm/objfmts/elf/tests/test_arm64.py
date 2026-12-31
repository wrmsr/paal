"""
arm64 ELF end-to-end: build a relocatable object whose code exercises the intra-object relocation types
(CALL26 for a `bl`, ADR_PAGE21 + ADD_LO12 for a data reference), link it with the cross linker, and run it under
qemu. The program's exit status is the assertion. Skips without the cross toolchain.
"""
import pytest

from ....arch.arm64.assembler import Arm64Assembler
from ....arch.arm64.operands import Arm64MemOffset
from ....arches import Arch
from ....modules import Module
from ....relocations import SymbolRef
from ....relocations import SymbolRefModifier
from ....sections import SectionKind
from ....symbols import SymbolBinding
from ....symbols import SymbolKind
from ....tests.tools.qemu import have_arm64_runner
from ....tests.tools.qemu import link_elf_and_run_arm64
from ..writing import ElfWriter


pytestmark = pytest.mark.skipif(not have_arm64_runner(), reason='arm64 cross-ld + qemu required')


def _svc0() -> bytes:
    return (0xd4000001).to_bytes(4, 'little')


def test_call_and_data_relocations():
    # _start: x0 = helper() + g; exit(x0).  helper() = 5, g = 37  -> exit 42
    start = Arm64Assembler()
    start.bl(SymbolRef('helper'))                                              # CALL26
    start.emit('adrp', start.X1, SymbolRef('g', modifier=SymbolRefModifier.PAGE))     # ADR_PAGE21
    start.emit('add', start.X1, start.X1, SymbolRef('g', modifier=SymbolRefModifier.PAGEOFF))  # ADD_LO12
    start.emit('ldr', start.W1, Arm64MemOffset(start.X1, 0))
    start.emit('add', start.W0, start.W0, start.W1)
    start.mov_imm(start.X8, 93)
    start.put_bytes(_svc0())

    helper = Arm64Assembler()
    helper.mov_imm(helper.W0, 5)
    helper.ret()

    m = Module()
    m.place_fragment('_start', start.finish(), binding=SymbolBinding.GLOBAL)
    m.place_fragment('helper', helper.finish())
    data = m.section(SectionKind.DATA)
    off = data.put((37).to_bytes(4, 'little'))
    m.define_symbol('g', SectionKind.DATA, off, kind=SymbolKind.OBJECT, size=4)

    blob = ElfWriter(Arch.ARM64).write(m)
    assert link_elf_and_run_arm64(blob) == 42
