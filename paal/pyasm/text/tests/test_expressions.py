"""
Integer expressions in amd64 operand text, and the sized-mov truncation gas and llvm-mc apply: together, the form pyqbe
emits to store a 64-bit constant into a stack slot (`movl $N, slot` then `movl $N>>32, 4+slot`).
"""
import pytest

from ...arches import Arch
from ...sections import SectionKind
from ...tests.tools.llvmmc import assemble_encodings
from ...tests.tools.probes import find_tool
from ..expressions import eval_int_expression
from ..parsing import assemble_text


##


@pytest.mark.parametrize(('text', 'want'), [
    ('0', 0),
    ('-8', -8),
    ('0x10', 16),
    ('4+-8', -4),
    ('81985529216486895>>32', 0x1234567),
    ('-81985529216486895>>32', -0x1234568),
    ('1+2*3', 7),
    ('1<<4+1', 17),  # (gas binds shifts tighter than addition)
    ('(1+2)*3', 9),
    ('~0', -1),
])
def test_integer_expressions(text, want):
    assert eval_int_expression(text) == want


@pytest.mark.parametrize('text', ['', 'sym', 'sym+8', '1+sym', '8(', '1 2', '1<<-1', '1<<1000', '1+'])
def test_not_integer_expressions(text):
    assert eval_int_expression(text) is None


_QBE_SLOT_STORE = [
    'movl $-81985529216486895, -8(%rbp)',
    'movl $-81985529216486895>>32, 4+-8(%rbp)',
    'movl $81985529216486895>>32, 4+16(%rsp)',
    'movw $70000, -2(%rbp)',
]

# what llvm-mc (and gas) assemble these to
_WANT = [
    bytes.fromhex('c745f811325476'),
    bytes.fromhex('c745fc98badcfe'),
    bytes.fromhex('c744241467452301'),
    bytes.fromhex('66c745fe7011'),
]


def test_pyqbes_slot_store_of_a_64_bit_constant_assembles():
    module = assemble_text('.text\nf:\n' + ''.join(f'\t{l}\n' for l in _QBE_SLOT_STORE), Arch.AMD64)
    assert module.section(SectionKind.TEXT).data == b''.join(_WANT)
    if find_tool('llvm-mc') is not None:
        assert assemble_encodings('x86_64-linux-gnu', _QBE_SLOT_STORE) == _WANT
