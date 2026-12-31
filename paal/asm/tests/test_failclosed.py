"""
The fail-closed contract: asm must always know when it meets something it cannot handle and raise, never guess.
This exercises the raise paths across the layers - encoding, decoding, the text frontend, relocations, and the
object readers/writers.
"""
import pytest

from ..arch.amd64.encoding import encode_amd64_instruction
from ..arch.amd64.instructions import Amd64Instruction
from ..arch.amd64.operands import mem
from ..arch.amd64.registers import Amd64Registers as AR  # noqa: N814,N817
from ..arch.arm64.decoding import decode_arm64_word
from ..arch.arm64.encoding import encode_arm64_instruction
from ..arch.arm64.instructions import Arm64Instruction
from ..arch.arm64.operands import Arm64MemOffset
from ..arch.arm64.operands import Arm64RegShift
from ..arch.arm64.operands import Arm64ShiftedImmediate
from ..arch.arm64.operands import Arm64ShiftKind
from ..arch.arm64.operands import Arm64VecElem
from ..arch.arm64.operands import Arm64VecElemKind
from ..arch.arm64.operands import Arm64VecRegList
from ..arch.arm64.registers import Arm64RegisterKind
from ..arch.arm64.registers import Arm64Registers as XR  # noqa: N814,N817
from ..arches import Arch
from ..errors import AsmParseError
from ..errors import DecodingError
from ..errors import EncodingError
from ..errors import ObjectFormatError
from ..errors import UnsupportedFeatureError
from ..objfmts.elf.reading import ElfReader
from ..text.parsing import assemble_text


def test_encode_unknown_mnemonic():
    with pytest.raises(EncodingError):
        encode_amd64_instruction(Amd64Instruction('frobnicate', (AR.RAX,)))
    with pytest.raises(EncodingError):
        encode_arm64_instruction(Arm64Instruction('frobnicate', (XR.X0,)))


def test_encode_out_of_range_immediate():
    # arm64 add #imm12 cannot hold a huge immediate
    with pytest.raises(EncodingError):
        encode_arm64_instruction(Arm64Instruction('add', (XR.X0, XR.X1, 1 << 40)))
    # an arm64 branch displacement out of range
    with pytest.raises(EncodingError):
        encode_arm64_instruction(Arm64Instruction('b', (1 << 40,)))


def test_encode_wrong_operand_type():
    # movq needs a memory or register destination, not a bare float
    bad = (AR.RAX, 3.5)
    with pytest.raises((EncodingError, TypeError)):
        encode_amd64_instruction(Amd64Instruction('movq', bad))  # type: ignore[arg-type]


def test_arm64_sp_xzr_distinction():
    # a register field expecting xzr must reject sp (they share encoding 31 but mean different things)
    # `add x0, x1, x2` accepts xzr in the shifted-register source but `mov sp, ...` is a different form
    with pytest.raises(EncodingError):
        # ldr cannot take xzr as its base (only sp/x registers)
        encode_arm64_instruction(Arm64Instruction('ldr', (XR.X0, Arm64MemOffset(XR.XZR, 0))))


def test_arm64_register_shift_limits():
    for reg, amount in ((XR.W1, 32), (XR.X1, 64), (XR.X1, -1)):
        shift = Arm64RegShift(Arm64ShiftKind.LSR, amount)
        with pytest.raises(EncodingError):
            encode_arm64_instruction(Arm64Instruction('cmp', (reg, reg, shift)))
    # Word shifts require imm6<5> == 0. A shift kind of 3 is reserved for both widths.
    for word in (0x6b00801f, 0x6bc0001f, 0xebc0001f):
        with pytest.raises(DecodingError):
            decode_arm64_word(word)


def test_decode_garbage():
    from ..arch.amd64.decoding import decode_amd64_word  # noqa: PLC0415

    with pytest.raises(DecodingError):
        decode_amd64_word(b'\x06')  # 0x06 is an unallocated opcode on x86-64
    with pytest.raises(DecodingError):
        decode_arm64_word(0x00000000)  # an unallocated arm64 word


def test_text_rejects_unsupported_tls():
    src = '.text\nf:\n adrp x0, :tlsdesc:sym\n'
    with pytest.raises(UnsupportedFeatureError):
        assemble_text(src, Arch.ARM64)


def test_text_rejects_unknown_section():
    src = '.section .weird,"awx"\n.byte 0\n'
    with pytest.raises(UnsupportedFeatureError):
        assemble_text(src, Arch.AMD64)


def test_text_rejects_unknown_directive():
    with pytest.raises(UnsupportedFeatureError):
        assemble_text('.text\n.frobnicate 3\n', Arch.AMD64)


def test_text_rejects_unknown_instruction():
    with pytest.raises(AsmParseError):
        assemble_text('.text\nf:\n frobnicate %rax\n', Arch.AMD64)


def test_object_reader_rejects_non_object():
    with pytest.raises((ObjectFormatError, ValueError)):
        ElfReader().read(b'not an object file at all, just some bytes')


def test_modules_reject_duplicate_symbol():
    from ..errors import SymbolError  # noqa: PLC0415
    from ..modules import Module  # noqa: PLC0415
    from ..sections import SectionKind  # noqa: PLC0415

    m = Module()
    m.section(SectionKind.DATA).put(b'\x00' * 8)
    m.define_symbol('x', SectionKind.DATA, 0)
    with pytest.raises(SymbolError):
        m.define_symbol('x', SectionKind.DATA, 0)


def test_amd64_memory_rejects_rsp_index():
    with pytest.raises(ValueError):  # noqa: PT011
        mem(base=AR.RAX, index=AR.RSP, scale=1)


def test_amd64_memory_refuses_a_displacement_wider_than_32_bits():
    # docs/50: a 64-bit absolute address folded into an addressing mode was silently truncated to its low 32 bits
    from ..arch.amd64.addressing import encode_memory_rm

    encode_memory_rm(mem(base=AR.R8, disp=0x7FFFFFFF), trailing=0)
    with pytest.raises(ValueError, match='does not fit'):
        encode_memory_rm(mem(base=AR.R8, disp=0x7C7AFC600000), trailing=0)
    with pytest.raises(ValueError, match='does not fit'):
        encode_memory_rm(mem(disp=0x7C7AFC600000), trailing=0)


def test_amd64_sse2_fail_closed():
    from ..arch.amd64.decoding import decode_amd64_word  # noqa: PLC0415

    # movhlps / movlhps / psrlq are reg-only; memory operands must not encode or decode
    with pytest.raises(EncodingError):
        encode_amd64_instruction(Amd64Instruction('movhlps', (mem(base=AR.RDI), AR.XMM0)))
    with pytest.raises(EncodingError):
        encode_amd64_instruction(Amd64Instruction('movlhps', (mem(base=AR.RDI), AR.XMM0)))
    with pytest.raises(EncodingError):
        encode_amd64_instruction(Amd64Instruction('psrlq', (1, mem(base=AR.RDI))))
    with pytest.raises(EncodingError):
        encode_amd64_instruction(Amd64Instruction('pshufd', (256, AR.XMM1, AR.XMM0)))

    # 0f 12 07 is movlps (%rdi), %xmm0 (mod != 3), not movhlps; 0f 16 07 is movhps; 66 0f 73 17 01 is #UD;
    # 66 0f c5 00 00 is #UD (pextrw reg-only form with mod != 3)
    for bad in (b'\x0f\x12\x07', b'\x0f\x16\x07', b'\x66\x0f\x73\x17\x01', b'\x66\x0f\xc5\x00\x00'):
        with pytest.raises(DecodingError):
            decode_amd64_word(bad)


def test_amd64_vex_fail_closed():
    from ..arch.amd64.decoding import decode_amd64_word  # noqa: PLC0415
    from ..arch.amd64.operands import Amd64Segment  # noqa: PLC0415

    # lock prefix is architectural #UD on VEX across all arities (0, 2, 3, 4 operands, with or without %fs:)
    for inst in (
        Amd64Instruction('vzeroupper', (), lock=True),
        Amd64Instruction('vmovups', (AR.YMM1, AR.YMM0), lock=True),
        Amd64Instruction('vaddpd', (AR.YMM2, AR.YMM1, AR.YMM0), lock=True),
        Amd64Instruction('vaddpd', (mem(base=AR.RAX, segment=Amd64Segment.FS), AR.YMM1, AR.YMM0), lock=True),
        Amd64Instruction('vshufps', (0, AR.YMM2, AR.YMM1, AR.YMM0), lock=True),
    ):
        with pytest.raises(EncodingError):
            encode_amd64_instruction(inst)

    # Operand-width / memory restrictions on VEX instructions
    for inst in (
        Amd64Instruction('vaddpd', (AR.XMM0, AR.YMM1, AR.YMM2)),
        Amd64Instruction('vpmovmskb', (mem(base=AR.RDI), AR.EAX)),
        Amd64Instruction('vpslld', (4, mem(base=AR.RDI), AR.YMM0)),
        Amd64Instruction('vpsllw', (4, mem(base=AR.RDI), AR.YMM0)),
        Amd64Instruction('vpsrldq', (4, mem(base=AR.RDI), AR.YMM0)),
        Amd64Instruction('vcvtpd2ps', (mem(base=AR.RDI), AR.XMM0)),
        Amd64Instruction('vmovsd', (AR.XMM1, AR.XMM0)),
    ):
        with pytest.raises(EncodingError):
            encode_amd64_instruction(inst)

    # Decode rejects legacy 66/F2/F3/LOCK or REX before VEX, non-zero vvvv when unused, and mem-only violations
    for bad in (
        b'\x66\xc5\xf8\x77',          # 66 before VEX vzeroupper
        b'\xf0\xc5\xf8\x77',          # LOCK before VEX vzeroupper
        b'\x40\xc5\xf8\x77',          # REX before VEX vzeroupper
        b'\xc5\xf0\x10\xc1',          # vmovups with vvvv=1110 (non-zero unused vvvv)
        b'\xc5\xf9\xd7\x00',          # vpmovmskb with mod!=3 memory operand
        b'\xc5\xf9\xc5\x00\x00',      # vpextrw 0xc5 with mod!=3 memory operand
        b'\xc4\xe0\x78\x58\xc1',      # unsupported VEX map=0
    ):
        with pytest.raises(DecodingError):
            decode_amd64_word(bad)


def test_arm64_neon_fail_closed():
    with pytest.raises(ValueError, match='index out of range'):
        Arm64VecElem(32, Arm64VecElemKind.D, 0)
    with pytest.raises(ValueError, match='index out of range'):
        Arm64VecElem(-1, Arm64VecElemKind.D, 0)
    with pytest.raises(ValueError, match='lane out of range'):
        Arm64VecElem(0, Arm64VecElemKind.D, 2)
    with pytest.raises(ValueError, match='lane out of range'):
        Arm64VecElem(0, Arm64VecElemKind.D, -1)
    with pytest.raises(ValueError, match='lane out of range'):
        Arm64VecElem(0, Arm64VecElemKind.S, 4)
    with pytest.raises(ValueError, match='lane out of range'):
        Arm64VecElem(0, Arm64VecElemKind.H, 8)
    with pytest.raises(ValueError, match='lane out of range'):
        Arm64VecElem(0, Arm64VecElemKind.B, 16)
    with pytest.raises(ValueError, match='start out of range'):
        Arm64VecRegList(32, 1, Arm64RegisterKind.V16B)
    with pytest.raises(ValueError, match='count out of range'):
        Arm64VecRegList(0, 0, Arm64RegisterKind.V16B)
    with pytest.raises(ValueError, match='count out of range'):
        Arm64VecRegList(0, 5, Arm64RegisterKind.V16B)

    # Mismatched arrangements, out-of-range shift/ext/movi immediates, or invalid lane spellings fail closed
    for inst in (
        Arm64Instruction('add', (XR.V0_2D, XR.V1_16B, XR.V2_2D)),
        Arm64Instruction('add', (XR.V0_4S, XR.V1_16B, XR.V2_4S)),
        Arm64Instruction('and', (XR.V0_2D, XR.V1_2D, XR.V2_2D)),
        Arm64Instruction('shl', (XR.V0_16B, XR.V1_16B, 8)),
        Arm64Instruction('shl', (XR.V0_8H, XR.V1_8H, 16)),
        Arm64Instruction('shl', (XR.V0_4S, XR.V1_4S, 32)),
        Arm64Instruction('shl', (XR.V0_2D, XR.V1_2D, 64)),
        Arm64Instruction('sshr', (XR.V0_16B, XR.V1_16B, 0)),
        Arm64Instruction('sshr', (XR.V0_16B, XR.V1_16B, 9)),
        Arm64Instruction('sshr', (XR.V0_8H, XR.V1_8H, 0)),
        Arm64Instruction('sshr', (XR.V0_8H, XR.V1_8H, 17)),
        Arm64Instruction('ushr', (XR.V0_4S, XR.V1_4S, 0)),
        Arm64Instruction('ushr', (XR.V0_4S, XR.V1_4S, 33)),
        Arm64Instruction('ushr', (XR.V0_2D, XR.V1_2D, 65)),
        Arm64Instruction('ext', (XR.V0_16B, XR.V1_16B, XR.V2_16B, 16)),
        Arm64Instruction('movi', (XR.V0_16B, 256)),
        Arm64Instruction('movi', (XR.V0_16B, Arm64ShiftedImmediate(1, 8))),
        Arm64Instruction('movi', (XR.V0_8H, Arm64ShiftedImmediate(1, 16))),
        Arm64Instruction('movi', (XR.V0_4S, Arm64ShiftedImmediate(1, 32))),
        Arm64Instruction('mov', (XR.W0, Arm64VecElem(1, Arm64VecElemKind.H, 0))),  # only umov/smov for .h
        Arm64Instruction('mov', (XR.W0, Arm64VecElem(1, Arm64VecElemKind.B, 0))),  # only umov/smov for .b
    ):
        with pytest.raises(EncodingError):
            encode_arm64_instruction(inst)

    for bad_text in (
        '.text\n dup v0.2d, v1.d[2]\n',
        '.text\n dup v0.4s, v1.s[4]\n',
        '.text\n dup v0.8h, v1.h[8]\n',
        '.text\n dup v0.16b, v1.b[16]\n',
        '.text\n mov x0, v32.d[0]\n',
        '.text\n add v0.2d, v1.16b, v2.2d\n',
        '.text\n mov w0, v1.h[0]\n',
        '.text\n mov w0, v1.b[0]\n',
        '.text\n tbl v0.16b, {}, v1.16b\n',
        '.text\n tbl v0.16b, {v0.16b, v2.16b}, v1.16b\n',
        '.text\n tbl v0.16b, {v0.16b, v1.4s}, v1.16b\n',
        '.text\n tbl v0.16b, {v0.16b, v1.16b, v2.16b, v3.16b, v4.16b}, v1.16b\n',
        '.text\n tbl v0.16b, {v0.16b - v4.16b}, v1.16b\n',
        '.text\n tbl v0.16b, {x0}, v1.16b\n',
        '.text\n tbl v0.16b, {v0.16b, v1.16b\n',
    ):
        with pytest.raises(AsmParseError):
            assemble_text(bad_text, Arch.ARM64)
