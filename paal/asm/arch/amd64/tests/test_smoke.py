import pytest

from ....dialects import AsmDialect
from ....errors import DecodingError
from ..decoding import decode_amd64_instruction as dec
from ..encoding import encode_amd64_instruction as enc
from ..instructions import Amd64Instruction as I  # noqa: N814
from ..operands import mem
from ..operands import rip
from ..printing import format_amd64_instruction
from ..registers import Amd64Registers as R  # noqa: N817


def _h(mn, *ops):
    return enc(I(mn, ops)).data.hex()


def test_known_encodings():
    # cross-checked against llvm-mc by hand
    assert _h('addq', R.RSI, R.RDI) == '4801f7'
    assert _h('addq', R.RDI, R.RAX) == '4801f8'
    assert _h('movq', R.RSP, R.RBP) == '4889e5'
    assert _h('movl', R.EAX, R.ECX) == '89c1'
    assert _h('addq', 5, R.RAX) == '4883c005'
    assert _h('subq', 0x1234, R.RAX) == '482d34120000'
    assert _h('movq', mem(base=R.RDI), R.RAX) == '488b07'
    assert _h('movq', R.RAX, mem(base=R.RDI, disp=8)) == '48894708'
    assert _h('leaq', rip(0), R.RAX) == '488d0500000000'
    assert _h('pushq', R.RBP) == '55'
    assert _h('pushq', R.R12) == '4154'
    assert _h('popq', R.RBP) == '5d'
    assert _h('ret') == 'c3'
    assert _h('leave') == 'c9'
    assert _h('endbr64') == 'f30f1efa'


def test_printing():
    assert format_amd64_instruction(I('addq', (R.RSI, R.RDI))) == 'addq %rsi, %rdi'
    assert format_amd64_instruction(I('movq', (mem(base=R.RDI, disp=8), R.RAX))) == 'movq 8(%rdi), %rax'
    assert format_amd64_instruction(I('movq', (mem(base=R.RDI, index=R.RCX, scale=4), R.RAX))) == \
        'movq (%rdi,%rcx,4), %rax'
    assert format_amd64_instruction(I('leaq', (rip(0), R.RAX)), dialect=AsmDialect.ELF) == 'leaq 0(%rip), %rax'


def test_decode_rejects_register_form_lea():
    # Opcode 0x8d (lea) requires a memory ModRM (mod != 0b11); register forms are #UD on x86-64.
    for raw in (b'\x8d\xc1', b'\x66\x8d\xc1', b'\x48\x8d\xc1', b'\x4b\x8d\xe4'):
        with pytest.raises(DecodingError):
            dec(raw)


def test_decode_rejects_legacy_high_byte_registers_without_rex():
    # Without a REX prefix, 8-bit register encodings 4..7 address ah/ch/dh/bh (unsupported), not spl/bpl/sil/dil.
    for raw in (b'\x00\xe0', b'\xb4\x05', b'\xc6\xc6\x9d', b'\x88\xe0'):
        with pytest.raises(DecodingError):
            dec(raw)
    # With a REX prefix (0x40), the same encodings validly address spl/bpl/sil/dil.
    assert dec(b'\x40\x00\xe0').inst == I('addb', (R.SPL, R.AL))
    assert dec(b'\x40\xb4\x05').inst == I('movb', (5, R.SPL))
    assert dec(b'\x40\xc6\xc6\x9d').inst == I('movb', (-99, R.SIL))
