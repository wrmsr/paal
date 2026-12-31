"""
Atomics: the starter set for the free-threaded refcount work. amd64 lock-prefixed RMW (xadd/cmpxchg/add) plus
fences, and arm64 acquire/release, exclusives, and LSE atomics - all checked byte-for-byte against llvm-mc, with the
amd64 lock prefix round-tripping through decode.
"""
import pytest

from ..arch.amd64.assembler import Amd64Assembler
from ..arch.amd64.decoding import decode_amd64_word
from ..arch.amd64.encoding import encode_amd64_instruction
from ..arch.amd64.instructions import Amd64Instruction
from ..arch.amd64.operands import Amd64Segment
from ..arch.amd64.operands import mem
from ..arch.amd64.operands import rip
from ..arch.amd64.printing import format_amd64_instruction
from ..arch.amd64.registers import Amd64Registers as AR  # noqa: N814,N817
from ..arch.arm64.decoding import decode_arm64_instruction
from ..arch.arm64.encoding import encode_arm64_instruction
from ..arch.arm64.instructions import Arm64Instruction
from ..arch.arm64.operands import Arm64Barrier
from ..arch.arm64.operands import Arm64MemOffset
from ..arch.arm64.operands import Arm64SysReg
from ..arch.arm64.printing import format_arm64_instruction
from ..arch.arm64.registers import Arm64Registers as XR  # noqa: N814,N817
from ..arches import Arch
from ..dialects import AsmDialect
from ..objfmts.elf.reading import ElfReader
from ..objfmts.elf.writing import ElfWriter
from ..objfmts.macho.reading import MachoReader
from ..objfmts.macho.writing import MachoWriter
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier
from ..text.parsing import assemble_text
from .tools.llvmmc import assemble_encodings
from .tools.llvmmc import assemble_object


def _amd64_cases():
    rdi = AR.RDI
    return [
        Amd64Instruction('xaddq', (AR.RAX, mem(base=rdi)), lock=True),
        Amd64Instruction('cmpxchgq', (AR.RCX, mem(base=rdi)), lock=True),
        Amd64Instruction('cmpxchgl', (AR.ECX, mem(base=rdi)), lock=True),
        Amd64Instruction('addq', (AR.RAX, mem(base=rdi)), lock=True),
        Amd64Instruction('xaddl', (AR.EAX, mem(base=rdi))),  # unlocked is also valid
        Amd64Instruction('mfence'),
        Amd64Instruction('lfence'),
        Amd64Instruction('sfence'),
        Amd64Instruction('pause'),
    ]


def test_amd64_atomics_match_llvm():
    cases = _amd64_cases()
    lines = [format_amd64_instruction(i) for i in cases]
    llvm = assemble_encodings('x86_64-linux-gnu', lines)
    for inst, text, ref in zip(cases, lines, llvm):
        assert encode_amd64_instruction(inst).data == ref, f'{text!r}'


def test_amd64_lock_round_trips():
    for inst in _amd64_cases():
        data = encode_amd64_instruction(inst).data
        dec = decode_amd64_word(data)
        assert dec.lock == inst.lock, f'{inst!r} lost its lock prefix'
        assert encode_amd64_instruction(dec).data == data


def test_amd64_lock_assembler_convenience():
    a = Amd64Assembler()
    a.lock('xaddq', a.RAX, mem(base=a.RDI))
    a.emit('mfence')
    a.emit('pause')
    # lock xadd (f0 48 0f c1 07), mfence (0f ae f0), pause (f3 90)
    assert a.finish().data == bytes.fromhex('f0480fc107') + bytes.fromhex('0faef0') + bytes.fromhex('f390')


def test_arm64_atomics_match_llvm():
    cases = [
        Arm64Instruction('ldar', (XR.X0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('ldar', (XR.W0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('ldarh', (XR.W0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('ldarb', (XR.W0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('stlr', (XR.W0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('stlrh', (XR.W0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('stlrb', (XR.W0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('ldaxr', (XR.X0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('ldaxrh', (XR.W0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('stlxr', (XR.W2, XR.X0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('stlxrh', (XR.W2, XR.W0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('casal', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casal', (XR.X0, XR.X1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casb', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casab', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('caslb', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casalb', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casalb', (XR.W17, XR.WZR, Arm64MemOffset(XR.X0, 0))),
        Arm64Instruction('casalh', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('swpal', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('swpalb', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('swpalh', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('ldaddal', (XR.X0, XR.X1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('ldaddalb', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('ldaddalh', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('dmb', (Arm64Barrier.ISH,)),
        Arm64Instruction('mrs', (XR.X0, Arm64SysReg.TPIDR_EL0)),
        Arm64Instruction('mrs', (XR.X0, Arm64SysReg.TPIDRRO_EL0)),
    ]
    lines = [format_arm64_instruction(i) for i in cases]
    llvm = assemble_encodings('aarch64-linux-gnu', lines, mattr='+lse')
    for inst, text, ref in zip(cases, lines, llvm):
        data = encode_arm64_instruction(inst).data
        assert data == ref, f'{text!r}'
        assert decode_arm64_instruction(data) == inst


def test_tls_encodings_match_llvm():
    # segment override round-trips through decode & matches llvm-mc bytes
    fs0 = Amd64Instruction('movq', (mem(disp=0, segment=Amd64Segment.FS), AR.RAX))
    fs0_bytes = encode_amd64_instruction(fs0).data
    assert fs0_bytes == assemble_encodings('x86_64-linux-gnu', [format_amd64_instruction(fs0)])[0]
    assert decode_amd64_word(fs0_bytes) == fs0

    # Full ELF object byte + relocation match for amd64 TLS
    fs = Amd64Segment.FS
    amd64_src = '\n'.join([
        '.text',
        *[format_amd64_instruction(i) for i in (
            fs0,
            Amd64Instruction('movl', (mem(disp=SymbolRef('i', 0, SymbolRefModifier.TPOFF), segment=fs), AR.EAX)),
            Amd64Instruction('movb', (24, mem(disp=SymbolRef('i', 3, SymbolRefModifier.TPOFF), segment=fs))),
            Amd64Instruction('leaq', (mem(base=AR.RAX, disp=SymbolRef('x', 4, SymbolRefModifier.TPOFF)), AR.RAX)),
            Amd64Instruction('leaq', (mem(base=AR.R12, disp=SymbolRef('x', 4, SymbolRefModifier.TPOFF)), AR.R12)),
            Amd64Instruction('addq', (rip(SymbolRef('sym', 0, SymbolRefModifier.GOTTPOFF)), AR.RAX)),
        )],
    ]) + '\n'
    x64_mod = assemble_text(amd64_src, Arch.AMD64, dialect=AsmDialect.ELF)
    got_x64 = ElfReader().read(ElfWriter(Arch.AMD64).write(x64_mod))
    ref_x64 = ElfReader().read(assemble_object('x86_64-linux-gnu', amd64_src))
    assert got_x64.section_bytes('.text') == ref_x64.section_bytes('.text')
    assert got_x64.relocations('.text') == ref_x64.relocations('.text')

    # Full ELF object byte + relocation match for arm64 TLS
    got_lo = SymbolRef('sym', 0, SymbolRefModifier.GOTTPREL_LO12)
    arm64_src = '\n'.join([
        '.text',
        *[format_arm64_instruction(i, dialect=AsmDialect.ELF) for i in (
            Arm64Instruction('mrs', (XR.X0, Arm64SysReg.TPIDR_EL0)),
            Arm64Instruction('add', (XR.X0, XR.X0, SymbolRef('i', 0, SymbolRefModifier.TPREL_HI12))),
            Arm64Instruction('add', (XR.X0, XR.X0, SymbolRef('i', 0, SymbolRefModifier.TPREL_LO12_NC))),
            Arm64Instruction('adrp', (XR.X16, SymbolRef('sym', 0, SymbolRefModifier.GOTTPREL_PAGE))),
            Arm64Instruction('ldr', (XR.X16, Arm64MemOffset(XR.X16, got_lo))),
        )],
    ]) + '\n'
    arm_mod = assemble_text(arm64_src, Arch.ARM64, dialect=AsmDialect.ELF)
    got_arm = ElfReader().read(ElfWriter(Arch.ARM64).write(arm_mod))
    ref_arm = ElfReader().read(assemble_object('aarch64-linux-gnu', arm64_src))
    assert got_arm.section_bytes('.text') == ref_arm.section_bytes('.text')
    assert got_arm.relocations('.text') == ref_arm.relocations('.text')

    # Full Mach-O object byte + relocation match for amd64 & arm64 Darwin TLS
    amd64_dar_src = '.text\n' + format_amd64_instruction(
        Amd64Instruction('movq', (rip(SymbolRef('_sym', 0, SymbolRefModifier.TLVP)), AR.RAX)),
        dialect=AsmDialect.MACHO,
    ) + '\n'
    got_x64_d = MachoReader().read(
        MachoWriter(Arch.AMD64).write(assemble_text(amd64_dar_src, Arch.AMD64, dialect=AsmDialect.MACHO)),
    )
    ref_x64_d = MachoReader().read(assemble_object('x86_64-apple-darwin', amd64_dar_src))
    assert got_x64_d.section_bytes('__text') == ref_x64_d.section_bytes('__text')
    assert [(r.address, r.symbol, r.macho_type, r.pcrel, r.length) for r in got_x64_d.relocations('__text')] == [
        (r.address, r.symbol, r.macho_type, r.pcrel, r.length) for r in ref_x64_d.relocations('__text')
    ]

    tlvp_off = SymbolRef('_sym', 0, SymbolRefModifier.TLVP_PAGEOFF)
    arm64_dar_src = '\n'.join([
        '.text',
        *[format_arm64_instruction(i, dialect=AsmDialect.MACHO) for i in (
            Arm64Instruction('adrp', (XR.X0, SymbolRef('_sym', 0, SymbolRefModifier.TLVP_PAGE))),
            Arm64Instruction('ldr', (XR.X0, Arm64MemOffset(XR.X0, tlvp_off))),
        )],
    ]) + '\n'
    got_arm_d = MachoReader().read(
        MachoWriter(Arch.ARM64).write(assemble_text(arm64_dar_src, Arch.ARM64, dialect=AsmDialect.MACHO)),
    )
    ref_arm_d = MachoReader().read(assemble_object('aarch64-apple-darwin', arm64_dar_src))
    assert got_arm_d.section_bytes('__text') == ref_arm_d.section_bytes('__text')
    assert [(r.address, r.symbol, r.macho_type, r.pcrel, r.length) for r in got_arm_d.relocations('__text')] == [
        (r.address, r.symbol, r.macho_type, r.pcrel, r.length) for r in ref_arm_d.relocations('__text')
    ]


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
