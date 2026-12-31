"""
Structural differential: assemble the same program text through llvm-mc (-filetype=obj) and through asm (text ->
... is stage G; here we build the module directly and compare relocation *types* and symbol shapes our writer emits
against what llvm-mc produces for an equivalent source), reading both with our ElfReader.
"""
from ....arch.amd64.assembler import Amd64Assembler
from ....arch.amd64.operands import rip
from ....arches import Arch
from ....modules import Module
from ....relocations import SymbolRef
from ....relocations import SymbolRefModifier
from ....sections import SectionKind
from ....symbols import SymbolBinding
from ....symbols import SymbolKind
from ....tests.tools.llvmmc import assemble_object
from ..consts import R_X86_64_64
from ..consts import R_X86_64_PC32
from ..consts import R_X86_64_PLT32
from ..reading import ElfReader
from ..writing import ElfWriter


def test_amd64_reloc_types_match_llvm():
    # ours
    a = Amd64Assembler()
    a.call(SymbolRef('callee', modifier=SymbolRefModifier.PLT))
    a.emit('leaq', rip(SymbolRef('gd')), a.RAX)
    a.ret()
    m = Module()
    m.place_fragment('f', a.finish(), binding=SymbolBinding.GLOBAL)
    data = m.section(SectionKind.DATA)
    m.define_symbol('gd', SectionKind.DATA, data.put(b'\x00' * 8), binding=SymbolBinding.GLOBAL,
                    kind=SymbolKind.OBJECT, size=8)
    ours = ElfReader().read(ElfWriter(Arch.AMD64).write(m))

    # reference
    src = '.text\n.globl f\nf:\n call callee@plt\n leaq gd(%rip), %rax\n ret\n.data\n.globl gd\ngd: .quad 0\n'
    ref = ElfReader().read(assemble_object('x86_64-linux-gnu', src))

    our_types = sorted(r.elf_type for r in ours.relocations('.text'))
    ref_types = sorted(r.elf_type for r in ref.relocations('.text'))
    assert our_types == ref_types == sorted([R_X86_64_PLT32, R_X86_64_PC32])

    # our reloc offsets land on the right field bytes (same as llvm's)
    our_offs = sorted(r.offset for r in ours.relocations('.text'))
    ref_offs = sorted(r.offset for r in ref.relocations('.text'))
    assert our_offs == ref_offs


def test_data_abs64_reloc_type():
    # a pointer-sized data slot holding the address of a function -> R_X86_64_64
    from ....arch.amd64.relocationkinds import Amd64RelocationKind  # noqa: PLC0415
    from ....relocations import Relocation  # noqa: PLC0415

    m = Module()
    a = Amd64Assembler()
    a.ret()
    m.place_fragment('fn', a.finish(), binding=SymbolBinding.GLOBAL)
    data = m.section(SectionKind.DATA)
    data.put(b'\x00' * 8, [Relocation(0, Amd64RelocationKind.ABS64, 'fn', 0)])
    m.define_symbol('ptr', SectionKind.DATA, 0, binding=SymbolBinding.GLOBAL, kind=SymbolKind.OBJECT, size=8)

    obj = ElfReader().read(ElfWriter(Arch.AMD64).write(m))
    relocs = obj.relocations('.data')
    assert len(relocs) == 1
    assert relocs[0].elf_type == R_X86_64_64
    assert relocs[0].symbol == 'fn'
