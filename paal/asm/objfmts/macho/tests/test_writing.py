"""
Mach-O writer validation: round-trip through our reader, and a structural differential against llvm-mc objects for
equivalent source (header, sections, symbols, and relocation records must match - we cannot execute Darwin output on
Linux, so byte-level execution is left to the user's machine; here llvm-mc is the structural oracle).
"""
import random
import struct

import pytest

from ....arch.amd64.assembler import Amd64Assembler
from ....arch.amd64.operands import rip
from ....arch.amd64.relocationkinds import Amd64RelocationKind
from ....arch.arm64.assembler import Arm64Assembler
from ....arch.arm64.lite.fields import Arm64RelocationKind
from ....arch.arm64.operands import Arm64MemOffset
from ....arches import Arch
from ....errors import ObjectFormatError
from ....lite.errors import RelocationError
from ....modules import Module
from ....relocations import Relocation
from ....relocations import SymbolRef
from ....relocations import SymbolRefModifier
from ....sections import SectionKind
from ....symbols import CommonSymbolDef
from ....symbols import Symbol
from ....symbols import SymbolBinding
from ....symbols import SymbolKind
from ....symbols import SymbolVisibility
from ....tests.tools.llvmmc import assemble_object
from ..consts import ARM64_RELOC_ADDEND
from ..consts import ARM64_RELOC_BRANCH26
from ..consts import ARM64_RELOC_PAGE21
from ..consts import ARM64_RELOC_UNSIGNED
from ..consts import LC_DYSYMTAB
from ..consts import LC_SYMTAB
from ..consts import N_EXT
from ..consts import N_PEXT
from ..consts import N_UNDF
from ..consts import X86_64_RELOC_BRANCH
from ..consts import X86_64_RELOC_SIGNED
from ..reading import MachoReader
from ..structs import HEADER_SIZE
from ..structs import NLIST_SIZE
from ..structs import MachHeader
from ..structs import Nlist64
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


def test_arm64_pointer_addends_are_in_place():
    m = Module()
    addends = (16, -32, (1 << 32) + 1)
    for addend in addends:
        m.section(SectionKind.DATA).put(bytes(8), [Relocation(0, Arm64RelocationKind.ABS64, '_ext', addend)])
    obj = MachoReader().read(MachoWriter(Arch.ARM64).write(m))
    assert obj.section_bytes('__data') == b''.join(a.to_bytes(8, 'little', signed=True) for a in addends)

    def pointers(o):
        return [(r.address, r.macho_type, r.length, r.symbol) for r in o.relocations('__data')]

    assert pointers(obj) == [(off, ARM64_RELOC_UNSIGNED, 3, '_ext') for off in (16, 8, 0)]
    src = '.data\n.quad _ext+16\n.quad _ext-32\n.quad _ext+4294967297\n'
    ref = MachoReader().read(assemble_object('arm64-apple-macosx11.0.0', src))
    assert pointers(obj) == pointers(ref)
    assert obj.section_bytes('__data') == ref.section_bytes('__data')


def test_arm64_instruction_addends_are_signed_24_bit():
    for value in (-(1 << 23), (1 << 23) - 1):
        obj = MachoReader().read(MachoWriter(Arch.ARM64).write(_arm64_module(value)))
        assert [r.value for r in obj.relocations('__text') if r.macho_type == ARM64_RELOC_ADDEND] == [
            value & 0xffffff, value & 0xffffff,
        ]
    for value in (-(1 << 23) - 1, 1 << 23):
        with pytest.raises(RelocationError, match='addend out of range'):
            MachoWriter(Arch.ARM64).write(_arm64_module(value))


@pytest.mark.parametrize(('arch', 'kind'), [
    (Arch.AMD64, Amd64RelocationKind.ABS64),
    (Arch.ARM64, Arm64RelocationKind.ABS64),
])
def test_pointer_field_must_fit_in_section(arch, kind):
    m = Module()
    m.section(SectionKind.DATA).put(bytes(4), [Relocation(0, kind, '_ext', 42)])
    with pytest.raises(RelocationError, match='outside'):
        MachoWriter(arch).write(m)


def _raw_nlist_and_dysym(data: bytes) -> tuple[dict[str, Nlist64], list[int]]:
    hdr = MachHeader.unpack(data)
    off = HEADER_SIZE
    nlists: dict[str, Nlist64] = {}
    dysym: list[int] = []
    for _ in range(hdr.ncmds):
        cmd = int.from_bytes(data[off:off + 4], 'little')
        sz = int.from_bytes(data[off + 4:off + 8], 'little')
        if cmd == LC_SYMTAB:
            symoff = int.from_bytes(data[off + 8:off + 12], 'little')
            nsyms = int.from_bytes(data[off + 12:off + 16], 'little')
            stroff = int.from_bytes(data[off + 16:off + 20], 'little')
            strsize = int.from_bytes(data[off + 20:off + 24], 'little')
            strtab = data[stroff:stroff + strsize]
            for i in range(nsyms):
                nl = Nlist64.unpack_from(data, symoff + i * NLIST_SIZE)
                end = strtab.index(b'\x00', nl.n_strx)
                nlists[strtab[nl.n_strx:end].decode('utf-8')] = nl
        elif cmd == LC_DYSYMTAB:
            dysym = [int.from_bytes(data[off + 8 + 4 * k:off + 12 + 4 * k], 'little') for k in range(6)]
        off += sz
    return nlists, dysym


@pytest.mark.parametrize(('arch', 'triple'), [
    (Arch.ARM64, 'arm64-apple-macosx11.0.0'),
    (Arch.AMD64, 'x86_64-apple-macosx11.0.0'),
])
def test_common_symbols_match_llvm(arch, triple):
    m = Module()
    if arch is Arch.ARM64:
        a64 = Arm64Assembler()
        a64.emit('adrp', a64.X0, SymbolRef('_a', 0, SymbolRefModifier.PAGE))
        a64.emit('add', a64.X0, a64.X0, SymbolRef('_a', 0, SymbolRefModifier.PAGEOFF))
        a64.ret()
        frag = a64.finish()
        ref_text = 'adrp x0, _a@PAGE\n add x0, x0, _a@PAGEOFF\n ret\n'
    else:
        x64 = Amd64Assembler()
        x64.emit('leaq', rip(SymbolRef('_a')), x64.RAX)
        x64.ret()
        frag = x64.finish()
        ref_text = 'leaq _a(%rip), %rax\n retq\n'

    m.place_fragment('_f', frag, binding=SymbolBinding.GLOBAL)
    m.define_common_symbol('_a', 4, alignment=4)
    m.define_common_symbol('_b', 64, alignment=16)
    m.add_symbol(Symbol(
        name='_h',
        binding=SymbolBinding.GLOBAL,
        kind=SymbolKind.OBJECT,
        defn=CommonSymbolDef(8, 8),
        size=8,
        visibility=SymbolVisibility.HIDDEN,
    ))

    ours_bytes = MachoWriter(arch).write(m)
    ref_src = (
        f'.text\n.globl _f\n_f:\n {ref_text}'
        '.comm _a, 4, 2\n'
        '.comm _b, 64, 4\n'
        '.private_extern _h\n.comm _h, 8, 3\n'
    )
    ref_bytes = assemble_object(triple, ref_src)

    ours_nl, ours_dysym = _raw_nlist_and_dysym(ours_bytes)
    ref_nl, _ = _raw_nlist_and_dysym(ref_bytes)

    for sym_name in ('_a', '_b', '_h'):
        onl = ours_nl[sym_name]
        rnl = ref_nl[sym_name]
        assert (onl.n_type, onl.n_sect, onl.n_desc, onl.n_value) == (rnl.n_type, rnl.n_sect, rnl.n_desc, rnl.n_value)

    assert ours_nl['_a'].n_type == (N_UNDF | N_EXT)
    assert ours_nl['_h'].n_type == (N_UNDF | N_EXT | N_PEXT)
    # All 3 common symbols must reside in LC_DYSYMTAB's undefined range [iundefsym, iundefsym + nundefsym).
    assert ours_dysym[5] == 3

    obj = MachoReader().read(ours_bytes)
    syms = {s.name: s for s in obj.symbols}
    assert not syms['_a'].defined and syms['_a'].value == 4 and syms['_a'].common_align == 4
    assert not syms['_b'].defined and syms['_b'].value == 64 and syms['_b'].common_align == 16
    assert not syms['_h'].defined and syms['_h'].value == 8 and syms['_h'].common_align == 8
    assert any(r.symbol == '_a' for r in obj.relocations('__text'))


def test_corrupted_macho_raises_object_format_error():
    a = Amd64Assembler()
    a.ret()
    m = Module()
    m.place_fragment('_f', a.finish(), binding=SymbolBinding.GLOBAL)
    blob = MachoWriter(Arch.AMD64).write(m)
    reader = MachoReader()

    for bad in (b'', b'\xcf\xfa\xed\xfe', blob[:16], b'\x00' * 64):
        with pytest.raises(ObjectFormatError):
            reader.read(bad)

    # Corrupted ncmds=0xFFFFFFFF must not hang or OOM.
    bad_ncmds = bytearray(blob)
    struct.pack_into('<I', bad_ncmds, 16, 0xFFFFFFFF)
    with pytest.raises(ObjectFormatError):
        reader.read(bytes(bad_ncmds))

    # Corrupted cmdsize=0 must not infinite-loop.
    bad_cmdsize = bytearray(blob)
    struct.pack_into('<I', bad_cmdsize, HEADER_SIZE + 4, 0)
    with pytest.raises(ObjectFormatError):
        reader.read(bytes(bad_cmdsize))

    rng = random.Random(4802)
    for _ in range(150):
        buf = bytearray(blob)
        for _ in range(rng.randint(1, 4)):
            idx = rng.randrange(len(buf))
            buf[idx] ^= 1 << rng.randrange(8)
        try:
            reader.read(bytes(buf))
        except ObjectFormatError:
            pass
