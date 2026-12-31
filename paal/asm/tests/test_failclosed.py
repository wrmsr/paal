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
from ..arch.arm64.operands import Arm64ShiftKind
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
