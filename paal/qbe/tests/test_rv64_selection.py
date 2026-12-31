import io

import pytest

from ..arch.rv64.emit import _Rv64Emitfn
from ..arch.rv64.targ import t_rv64
from ..arch.rv64.types import A0
from ..arch.rv64.types import FA0
from ..ir.emitstate import EmitState
from ..ir.ops import O
from ..ir.strings import StringTable
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import KW
from ..ir.types import SLOT
from ..ir.types import TMP
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.util import get_con
from . import fuzz


@pytest.mark.parametrize(('cls', 'op', 'amount', 'mnemonic', 'want'), [
    ('w', 'shl', 33, 'sllw', 1),
    ('w', 'shr', 63, 'srlw', 31),
    ('w', 'sar', -1, 'sraw', 31),
    ('l', 'shl', 65, 'sll', 1),
    ('l', 'shr', -1, 'srl', 63),
    ('l', 'sar', 4095, 'sra', 63),
])
def test_immediate_shift_count_uses_the_result_width(cls, op, amount, mnemonic, want):
    asm = fuzz.compile_text(f"""
export function {cls} $f({cls} %x) {{
@start
    %y ={cls} {op} %x, {amount}
    ret %y
}}
""", 'rv64')
    line, = (ins for ins in asm.splitlines() if ins.startswith(f'\t{mnemonic} '))
    assert line.endswith(f', {want}')


def _emit(fn, i):
    out = io.StringIO()
    _Rv64Emitfn(t_rv64(), StringTable(), EmitState())._emitins(i, fn, out)
    return [line.strip() for line in out.getvalue().splitlines()]


@pytest.mark.parametrize(('cls', 'width'), [(KW, 'w'), (KL, 'd'), (KS, 'w'), (KD, 'd')])
def test_copy_between_distant_spill_slots(cls, width):
    # Computing either address needs t6. Preserve the raw bits across the second address calculation.
    fn = Fn(slot=2048)
    assert _emit(fn, Ins(O.copy, cls, SLOT(0), SLOT(2))) == [
        'li t6, -8184', 'add t6, fp, t6', f'fl{width} ft11, 0(t6)',
        'li t6, -8192', 'add t6, fp, t6', f'fs{width} ft11, 0(t6)',
    ]
    assert _emit(fn, Ins(O.copy, cls, SLOT(0), get_con(31, fn))) == [
        'li t6, 31', f'fmv.{width}.x ft11, t6',
        'li t6, -8192', 'add t6, fp, t6', f'fs{width} ft11, 0(t6)',
    ]


def test_stack_operands_at_signed_12_bit_boundary():
    fn = Fn(slot=512)
    assert _emit(fn, Ins(O.copy, KW, SLOT(0), get_con(31, fn))) == ['li t6, 31', 'sw t6, -2048(fp)']
    assert _emit(fn, Ins(O.copy, KD, SLOT(0), TMP(FA0))) == ['fsd fa0, -2048(fp)']
    assert _emit(fn, Ins(O.addr, KL, TMP(A0), SLOT(0))) == ['add a0, fp, -2048']
    assert _emit(fn, Ins(O.addr, KL, TMP(A0), SLOT(-256))) == ['li a0, 2048', 'add a0, fp, a0']
