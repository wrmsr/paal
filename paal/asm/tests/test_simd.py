"""
128-bit / 64-bit-lane SIMD (SSE2 on amd64, NEON on arm64): encoding against llvm-mc, decode & disassembly round-trips,
canonical alias disassembly, and full text-assembly -> disassemble -> reassemble parity across ELF and Mach-O.
"""
from ..arch.amd64.assembler import Amd64Assembler
from ..arch.amd64.decoding import decode_amd64_word
from ..arch.amd64.encoding import encode_amd64_instruction
from ..arch.amd64.instructions import Amd64Instruction
from ..arch.amd64.operands import mem
from ..arch.amd64.printing import format_amd64_instruction
from ..arch.amd64.registers import Amd64Registers as AR  # noqa: N814,N817
from ..arch.arm64.assembler import Arm64Assembler
from ..arch.arm64.decoding import decode_arm64_instruction
from ..arch.arm64.encoding import encode_arm64_instruction
from ..arch.arm64.instructions import Arm64Instruction
from ..arch.arm64.operands import Arm64MemOffset
from ..arch.arm64.operands import Arm64MemPostIndex
from ..arch.arm64.operands import Arm64MemPreIndex
from ..arch.arm64.operands import Arm64MemReg
from ..arch.arm64.operands import Arm64VecElem
from ..arch.arm64.operands import Arm64VecElemKind
from ..arch.arm64.printing import format_arm64_instruction
from ..arch.arm64.registers import Arm64Registers as XR  # noqa: N814,N817
from ..arches import Arch
from ..dialects import AsmDialect
from ..disasm.listings import disassemble_listing
from ..disasm.sweeps import disassemble
from ..objfmts.elf.reading import ElfReader
from ..objfmts.elf.writing import ElfWriter
from ..objfmts.macho.reading import MachoReader
from ..objfmts.macho.writing import MachoWriter
from ..sections import SectionKind
from ..text.parsing import assemble_text
from .tools.llvmmc import assemble_encodings
from .tools.llvmmc import assemble_object


def _amd64_sse2_cases():
    rdi = AR.RDI
    m0 = mem(base=rdi)
    m16 = mem(base=AR.RBP, disp=-32)
    m_sib = mem(base=AR.R8, index=AR.R9, scale=8, disp=16)
    return [
        # 128-bit moves (aligned & unaligned, float & integer)
        Amd64Instruction('movups', (m0, AR.XMM0)),
        Amd64Instruction('movups', (AR.XMM15, m16)),
        Amd64Instruction('movups', (AR.XMM8, AR.XMM1)),
        Amd64Instruction('movupd', (m_sib, AR.XMM2)),
        Amd64Instruction('movupd', (AR.XMM2, m_sib)),
        Amd64Instruction('movdqa', (m16, AR.XMM3)),
        Amd64Instruction('movdqa', (AR.XMM3, m16)),
        Amd64Instruction('movdqa', (AR.XMM12, AR.XMM4)),
        Amd64Instruction('movdqu', (m0, AR.XMM5)),
        Amd64Instruction('movdqu', (AR.XMM5, m0)),

        # packed f64 arithmetic & bitwise
        Amd64Instruction('addpd', (AR.XMM1, AR.XMM0)),
        Amd64Instruction('addpd', (m0, AR.XMM9)),
        Amd64Instruction('subpd', (AR.XMM15, AR.XMM2)),
        Amd64Instruction('mulpd', (AR.XMM3, AR.XMM10)),
        Amd64Instruction('divpd', (AR.XMM4, AR.XMM11)),
        Amd64Instruction('sqrtpd', (AR.XMM5, AR.XMM12)),
        Amd64Instruction('minpd', (AR.XMM6, AR.XMM13)),
        Amd64Instruction('maxpd', (AR.XMM7, AR.XMM14)),
        Amd64Instruction('andpd', (AR.XMM0, AR.XMM1)),
        Amd64Instruction('andnpd', (AR.XMM2, AR.XMM3)),
        Amd64Instruction('orpd', (AR.XMM4, AR.XMM5)),

        # packed i64 arithmetic, bitwise, & shift
        Amd64Instruction('paddq', (AR.XMM1, AR.XMM0)),
        Amd64Instruction('paddq', (m_sib, AR.XMM8)),
        Amd64Instruction('psubq', (AR.XMM9, AR.XMM2)),
        Amd64Instruction('pand', (AR.XMM3, AR.XMM4)),
        Amd64Instruction('pandn', (AR.XMM5, AR.XMM6)),
        Amd64Instruction('por', (AR.XMM7, AR.XMM8)),
        Amd64Instruction('pxor', (AR.XMM15, AR.XMM15)),
        Amd64Instruction('psrlq', (32, AR.XMM10)),

        # broadcast, unpack, lane-move, & shuffle
        Amd64Instruction('punpcklqdq', (AR.XMM0, AR.XMM0)),
        Amd64Instruction('punpckhqdq', (AR.XMM8, AR.XMM9)),
        Amd64Instruction('unpcklpd', (AR.XMM1, AR.XMM1)),
        Amd64Instruction('unpckhpd', (m0, AR.XMM10)),
        Amd64Instruction('movhlps', (AR.XMM1, AR.XMM15)),
        Amd64Instruction('movlhps', (AR.XMM14, AR.XMM2)),
        Amd64Instruction('pshufd', (238, AR.XMM0, AR.XMM15)),
        Amd64Instruction('pshufd', (0x4e, m16, AR.XMM8)),
        Amd64Instruction('shufpd', (1, AR.XMM1, AR.XMM2)),
        Amd64Instruction('shufpd', (3, m0, AR.XMM12)),
    ]


def _arm64_neon_cases():
    d0 = Arm64VecElem(1, Arm64VecElemKind.D, 0)
    d1 = Arm64VecElem(31, Arm64VecElemKind.D, 1)
    d0_dst = Arm64VecElem(0, Arm64VecElemKind.D, 0)
    d1_dst = Arm64VecElem(15, Arm64VecElemKind.D, 1)
    return [
        # 128-bit q loads/stores
        Arm64Instruction('ldr', (XR.Q0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('str', (XR.Q31, Arm64MemOffset(XR.SP, 16))),
        Arm64Instruction('ldr', (XR.Q2, Arm64MemReg(XR.X1, XR.X2, 0))),
        Arm64Instruction('ldr', (XR.Q3, Arm64MemReg(XR.X1, XR.X2, 4))),
        Arm64Instruction('str', (XR.Q4, Arm64MemReg(XR.X1, XR.X2, 4))),
        Arm64Instruction('stp', (XR.Q0, XR.Q1, Arm64MemOffset(XR.X2, -32))),
        Arm64Instruction('ldp', (XR.Q8, XR.Q9, Arm64MemOffset(XR.SP, 32))),
        Arm64Instruction('stp', (XR.Q2, XR.Q3, Arm64MemPreIndex(XR.SP, -32))),
        Arm64Instruction('ldp', (XR.Q2, XR.Q3, Arm64MemPostIndex(XR.SP, 32))),

        # 128-bit bitwise & vector copy
        Arm64Instruction('mov', (XR.V0_16B, XR.V1_16B)),
        Arm64Instruction('mov', (XR.V31_16B, XR.V15_16B)),
        Arm64Instruction('orr', (XR.V0_16B, XR.V1_16B, XR.V2_16B)),
        Arm64Instruction('and', (XR.V3_16B, XR.V4_16B, XR.V5_16B)),
        Arm64Instruction('eor', (XR.V6_16B, XR.V7_16B, XR.V8_16B)),
        Arm64Instruction('bic', (XR.V9_16B, XR.V10_16B, XR.V11_16B)),
        Arm64Instruction('mvn', (XR.V12_16B, XR.V13_16B)),

        # 2x64-bit integer & floating-point ops
        Arm64Instruction('add', (XR.V0_2D, XR.V1_2D, XR.V2_2D)),
        Arm64Instruction('sub', (XR.V3_2D, XR.V4_2D, XR.V5_2D)),
        Arm64Instruction('neg', (XR.V6_2D, XR.V7_2D)),
        Arm64Instruction('addp', (XR.D0, XR.V1_2D)),
        Arm64Instruction('fadd', (XR.V8_2D, XR.V9_2D, XR.V10_2D)),
        Arm64Instruction('fsub', (XR.V11_2D, XR.V12_2D, XR.V13_2D)),
        Arm64Instruction('fmul', (XR.V14_2D, XR.V15_2D, XR.V16_2D)),
        Arm64Instruction('fdiv', (XR.V17_2D, XR.V18_2D, XR.V19_2D)),
        Arm64Instruction('fneg', (XR.V20_2D, XR.V21_2D)),
        Arm64Instruction('fsqrt', (XR.V22_2D, XR.V23_2D)),
        Arm64Instruction('fmin', (XR.V24_2D, XR.V25_2D, XR.V26_2D)),
        Arm64Instruction('fmax', (XR.V27_2D, XR.V28_2D, XR.V29_2D)),
        Arm64Instruction('fmla', (XR.V0_2D, XR.V1_2D, XR.V2_2D)),
        Arm64Instruction('fmls', (XR.V3_2D, XR.V4_2D, XR.V5_2D)),
        Arm64Instruction('faddp', (XR.D7, XR.V31_2D)),

        # 64-bit broadcasts & lane moves
        Arm64Instruction('dup', (XR.V0_2D, XR.X1)),
        Arm64Instruction('dup', (XR.V31_2D, XR.XZR)),
        Arm64Instruction('dup', (XR.V2_2D, d0)),
        Arm64Instruction('dup', (XR.V3_2D, d1)),
        Arm64Instruction('mov', (XR.X0, d0)),
        Arm64Instruction('mov', (XR.X17, d1)),
        Arm64Instruction('mov', (XR.XZR, d0)),
        Arm64Instruction('mov', (d0_dst, XR.X1)),
        Arm64Instruction('mov', (d1_dst, XR.X30)),
        Arm64Instruction('mov', (d0_dst, XR.XZR)),
    ]


def test_amd64_sse2_encode_decode_and_llvm():
    cases = _amd64_sse2_cases()
    lines = [format_amd64_instruction(i) for i in cases]
    llvm = assemble_encodings('x86_64-linux-gnu', lines)

    for inst, text, ref in zip(cases, lines, llvm):
        data = encode_amd64_instruction(inst).data
        assert data == ref, f'{text!r}: ours={data.hex()} llvm={ref.hex()}'
        dec = decode_amd64_word(data)
        assert dec == inst, f'{text!r}: decoded {dec!r} != {inst!r}'


def test_arm64_neon_encode_decode_and_llvm():
    cases = _arm64_neon_cases()
    lines = [format_arm64_instruction(i) for i in cases]
    llvm = assemble_encodings('aarch64-linux-gnu', lines)

    for inst, text, ref in zip(cases, lines, llvm):
        data = encode_arm64_instruction(inst).data
        assert data == ref, f'{text!r}: ours={data.hex()} llvm={ref.hex()}'
        dec = decode_arm64_instruction(data)
        assert dec == inst, f'{text!r}: decoded {dec!r} != {inst!r}'


def test_arm64_neon_preferred_aliases():
    # `orr vd.16b, vn.16b, vn.16b` disassembles as `mov vd.16b, vn.16b`
    orr_same = encode_arm64_instruction(Arm64Instruction('orr', (XR.V0_16B, XR.V3_16B, XR.V3_16B))).data
    assert decode_arm64_instruction(orr_same) == Arm64Instruction('mov', (XR.V0_16B, XR.V3_16B))

    # `not` disassembles as `mvn`
    not_bytes = encode_arm64_instruction(Arm64Instruction('not', (XR.V4_16B, XR.V5_16B))).data
    assert decode_arm64_instruction(not_bytes) == Arm64Instruction('mvn', (XR.V4_16B, XR.V5_16B))

    # `umov` and `ins` for `.d[lane]` disassemble as `mov`
    elem = Arm64VecElem(7, Arm64VecElemKind.D, 1)
    umov_bytes = encode_arm64_instruction(Arm64Instruction('umov', (XR.X2, elem))).data
    assert decode_arm64_instruction(umov_bytes) == Arm64Instruction('mov', (XR.X2, elem))

    ins_bytes = encode_arm64_instruction(Arm64Instruction('ins', (elem, XR.X2))).data
    assert decode_arm64_instruction(ins_bytes) == Arm64Instruction('mov', (elem, XR.X2))


def test_amd64_sse2_text_parse_disasm_and_objects():
    lines = [format_amd64_instruction(i) for i in _amd64_sse2_cases()]
    src = '.text\n.globl sse2_fn\nsse2_fn:\n' + '\n'.join(f'  {line}' for line in lines) + '\n  ret\n'

    mod_elf = assemble_text(src, Arch.AMD64, dialect=AsmDialect.ELF)
    got_elf = ElfReader().read(ElfWriter(Arch.AMD64).write(mod_elf)).section_bytes('.text')
    ref_elf = ElfReader().read(assemble_object('x86_64-linux-gnu', src)).section_bytes('.text')
    assert got_elf == ref_elf

    mod_macho = assemble_text(src, Arch.AMD64, dialect=AsmDialect.MACHO)
    got_macho = MachoReader().read(MachoWriter(Arch.AMD64).write(mod_macho)).section_bytes('__text')
    ref_macho = MachoReader().read(assemble_object('x86_64-apple-darwin', src)).section_bytes('__text')
    assert got_macho == ref_macho

    # Full disassemble -> re-parse -> byte-identical check
    dis = disassemble(Arch.AMD64, mod_elf.section(SectionKind.TEXT).data)
    rebuilt = assemble_text('.text\n' + '\n'.join(d.text for d in dis) + '\n', Arch.AMD64)
    assert rebuilt.section(SectionKind.TEXT).data == mod_elf.section(SectionKind.TEXT).data

    listing = disassemble_listing(Arch.AMD64, mod_elf.section(SectionKind.TEXT).data)
    assert 'pshufd $238, %xmm0, %xmm15' in listing
    assert 'movhlps %xmm1, %xmm15' in listing


def test_arm64_neon_text_parse_disasm_and_objects():
    # Include both canonical aliases (`mov`, `mvn`) and underlying spellings (`umov`, `ins`, `not`)
    lines = [
        *[format_arm64_instruction(i) for i in _arm64_neon_cases()],
        'not v2.16b, v3.16b',
        'umov x4, v5.d[0]',
        'umov x5, v6.d[1]',
        'ins v7.d[0], x8',
        'ins v9.d[1], x10',
    ]
    src = '.text\n.globl neon_fn\nneon_fn:\n' + '\n'.join(f'  {line}' for line in lines) + '\n  ret\n'

    mod_elf = assemble_text(src, Arch.ARM64, dialect=AsmDialect.ELF)
    got_elf = ElfReader().read(ElfWriter(Arch.ARM64).write(mod_elf)).section_bytes('.text')
    ref_elf = ElfReader().read(assemble_object('aarch64-linux-gnu', src)).section_bytes('.text')
    assert got_elf == ref_elf

    mod_macho = assemble_text(src, Arch.ARM64, dialect=AsmDialect.MACHO)
    got_macho = MachoReader().read(MachoWriter(Arch.ARM64).write(mod_macho)).section_bytes('__text')
    ref_macho = MachoReader().read(assemble_object('aarch64-apple-darwin', src)).section_bytes('__text')
    assert got_macho == ref_macho

    # Full disassemble -> re-parse -> byte-identical check
    dis = disassemble(Arch.ARM64, mod_elf.section(SectionKind.TEXT).data)
    rebuilt = assemble_text('.text\n' + '\n'.join(d.text for d in dis) + '\n', Arch.ARM64)
    assert rebuilt.section(SectionKind.TEXT).data == mod_elf.section(SectionKind.TEXT).data

    listing = disassemble_listing(Arch.ARM64, mod_elf.section(SectionKind.TEXT).data)
    assert 'faddp d7, v31.2d' in listing
    assert 'dup v2.2d, v1.d[0]' in listing
    assert 'mov x17, v31.d[1]' in listing


def test_fluent_assemblers_emit_simd():
    # Exercises the exact instruction sequences x/vect generates on both targets
    a64 = Amd64Assembler()
    a64.emit('movups', mem(base=a64.RDI), a64.XMM0)
    a64.emit('movups', mem(base=a64.RSI), a64.XMM1)
    a64.emit('unpcklpd', a64.XMM2, a64.XMM2)
    a64.emit('mulpd', a64.XMM1, a64.XMM0)
    a64.emit('addpd', a64.XMM2, a64.XMM0)
    a64.emit('movups', a64.XMM0, mem(base=a64.RDX))
    a64.emit('movhlps', a64.XMM0, a64.XMM15)
    a64.emit('addsd', a64.XMM15, a64.XMM0)
    a64.emit('pshufd', 238, a64.XMM0, a64.XMM15)
    a64.emit('paddq', a64.XMM0, a64.XMM15)
    a64.emit('movq', a64.XMM15, a64.RAX)
    a64.ret()
    dis_x64 = disassemble(Arch.AMD64, a64.finish().data)
    assert [d.mnemonic for d in dis_x64] == [
        'movups', 'movups', 'unpcklpd', 'mulpd', 'addpd', 'movups',
        'movhlps', 'addsd', 'pshufd', 'paddq', 'movq', 'ret',
    ]

    arm = Arm64Assembler()
    arm.emit('ldr', arm.Q0, Arm64MemOffset(arm.X0, 0))
    arm.emit('ldr', arm.Q1, Arm64MemOffset(arm.X1, 0))
    arm.emit('dup', arm.V2_2D, Arm64VecElem(2, Arm64VecElemKind.D, 0))
    arm.emit('fmul', arm.V0_2D, arm.V0_2D, arm.V1_2D)
    arm.emit('fadd', arm.V0_2D, arm.V0_2D, arm.V2_2D)
    arm.emit('str', arm.Q0, Arm64MemOffset(arm.X2, 0))
    arm.emit('faddp', arm.D0, arm.V0_2D)
    arm.emit('dup', arm.V3_2D, arm.X3)
    arm.emit('add', arm.V3_2D, arm.V3_2D, arm.V0_2D)
    arm.emit('mov', arm.V4_16B, arm.V3_16B)
    arm.emit('mov', arm.X0, Arm64VecElem(4, Arm64VecElemKind.D, 0))
    arm.emit('mov', arm.X17, Arm64VecElem(4, Arm64VecElemKind.D, 1))
    arm.emit('add', arm.X0, arm.X0, arm.X17)
    arm.ret()
    dis_arm = disassemble(Arch.ARM64, arm.finish().data)
    assert [d.mnemonic for d in dis_arm] == [
        'ldr', 'ldr', 'dup', 'fmul', 'fadd', 'str',
        'faddp', 'dup', 'add', 'mov', 'mov', 'mov', 'add', 'ret',
    ]
