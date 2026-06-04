"""
Mach-O writer validation: round-trip through our reader, and a structural differential against llvm-mc objects for
equivalent source (header, sections, symbols, and relocation records must match - we cannot execute Darwin output on
Linux, so byte-level execution is left to the user's machine; here llvm-mc is the structural oracle).
"""

from ....amd64.assembler import Amd64Assembler
from ....amd64.operands import rip
from ....arches import Arch
from ....arm64.assembler import Arm64Assembler
from ....arm64.operands import Arm64MemOffset
from ....modules import Module
from ....relocations import SymbolRef
from ....relocations import SymbolRefModifier
from ....sections import SectionKind
from ....symbols import SymbolBinding
from ....symbols import SymbolKind
from ....tests.tools.llvmmc import assemble_object
from ..consts import ARM64_RELOC_ADDEND
from ..consts import ARM64_RELOC_BRANCH26
from ..consts import ARM64_RELOC_PAGE21
from ..consts import X86_64_RELOC_BRANCH
from ..consts import X86_64_RELOC_SIGNED
from ..reading import MachoReader
from ..writing import MachoWriter


def _amd64_module():
    a = Amd64Assembler()
    a.push(a.RBX)
    a.call(SymbolRef('_callee', modifier=SymbolRefModifier.PLT))
    a.emit('leaq', rip(SymbolRef('_g')), a.RAX)
    a.pop(a.RBX)
    a.ret()
    m = Module()
    m.place_fragment('_f', a.finish(), binding=SymbolBinding.GLOBAL)
    d = m.section(SectionKind.DATA)
    m.define_symbol('_g', SectionKind.DATA, d.put((0).to_bytes(8, 'little')),
                    binding=SymbolBinding.GLOBAL, kind=SymbolKind.OBJECT, size=8)
    return m


def test_amd64_roundtrip():
    obj = MachoReader().read(MachoWriter(Arch.AMD64).write(_amd64_module()))
    assert obj.machine_arch is Arch.AMD64
    assert obj.section_bytes('__text')[0] == 0x53  # push %rbx
    names = {s.name for s in obj.symbols}
    assert names == {'_f', '_g', '_callee'}
    f = next(s for s in obj.symbols if s.name == '_f')
    assert f.binding is SymbolBinding.GLOBAL and f.defined
    callee = next(s for s in obj.symbols if s.name == '_callee')
    assert not callee.defined


def test_amd64_relocations_match_llvm():
    ours = MachoReader().read(MachoWriter(Arch.AMD64).write(_amd64_module()))
    src = ('.text\n.globl _f\n_f:\n pushq %rbx\n callq _callee\n leaq _g(%rip), %rax\n popq %rbx\n retq\n'
           '.data\n.globl _g\n_g: .quad 0\n')
    ref = MachoReader().read(assemble_object('x86_64-apple-macosx11.0.0', src))

    def reloc_view(o):
        return sorted((r.address, r.macho_type, r.pcrel, r.length, r.extern, r.symbol) for r in o.relocations('__text'))

    assert reloc_view(ours) == reloc_view(ref)
    # the instruction bytes (with in-place zeroed addends) must match too
    assert ours.section_bytes('__text') == ref.section_bytes('__text')
    assert {(X86_64_RELOC_BRANCH, '_callee'), (X86_64_RELOC_SIGNED, '_g')} == {
        (r.macho_type, r.symbol) for r in ours.relocations('__text')
    }


def _arm64_module(addend):
    a = Arm64Assembler()
    a.bl(SymbolRef('_callee'))
    a.emit('adrp', a.X0, SymbolRef('_g', addend, SymbolRefModifier.PAGE))
    a.emit('add', a.X0, a.X0, SymbolRef('_g', addend, SymbolRefModifier.PAGEOFF))
    a.emit('ldr', a.W0, Arm64MemOffset(a.X0, 0))
    a.ret()
    m = Module()
    m.place_fragment('_f', a.finish(), binding=SymbolBinding.GLOBAL)
    d = m.section(SectionKind.DATA)
    m.define_symbol('_g', SectionKind.DATA, d.put((0).to_bytes(8, 'little')),
                    binding=SymbolBinding.GLOBAL, kind=SymbolKind.OBJECT, size=8)
    return m


def test_arm64_relocations_match_llvm():
    ours = MachoReader().read(MachoWriter(Arch.ARM64).write(_arm64_module(0)))
    src = ('.text\n.globl _f\n_f:\n bl _callee\n adrp x0, _g@PAGE\n add x0, x0, _g@PAGEOFF\n ldr w0, [x0]\n ret\n'
           '.data\n.globl _g\n_g: .quad 0\n')
    ref = MachoReader().read(assemble_object('arm64-apple-macosx11.0.0', src))

    def view(o):
        return sorted((r.address, r.macho_type, r.pcrel, r.extern, r.symbol) for r in o.relocations('__text'))

    assert view(ours) == view(ref)
    assert any(r.macho_type == ARM64_RELOC_BRANCH26 and r.symbol == '_callee' for r in ours.relocations('__text'))
    assert any(r.macho_type == ARM64_RELOC_PAGE21 for r in ours.relocations('__text'))


def test_arm64_addend_pair_matches_llvm():
    ours = MachoReader().read(MachoWriter(Arch.ARM64).write(_arm64_module(16)))
    src = ('.text\n.globl _f\n_f:\n bl _callee\n adrp x0, _g@PAGE+16\n add x0, x0, _g@PAGEOFF+16\n ldr w0, [x0]\n ret\n'
           '.data\n.globl _g\n_g: .quad 0\n')
    ref = MachoReader().read(assemble_object('arm64-apple-macosx11.0.0', src))

    def view(o):
        # compare semantically: extern relocs by symbol name, ADDEND entries by their carried value (symbol
        # *indices* legitimately differ since llvm orders its symbol table differently)
        return sorted(
            (r.address, r.macho_type, r.pcrel, (r.symbol if r.extern else r.value))
            for r in o.relocations('__text')
        )

    assert view(ours) == view(ref)
    addend_relocs = [r for r in ours.relocations('__text') if r.macho_type == ARM64_RELOC_ADDEND]
    assert len(addend_relocs) == 2
    assert all(r.value == 16 for r in addend_relocs)
