"""A CPython executable mapping may overlap the block-count bound and Py_TPFLAGS_LONG_SUBCLASS."""
import types
import unittest.mock

import pytest

from ....mir import FunctionBuilder
from ....mir import Ty
from ....mir.nodes import Const
from ....mir.nodes import ScalarConst
from ...ir.ops import ConstInt
from ...lowering.corerules import _lower_const_int
from ...lowering.deoptemit import DeoptEmitter
from ...lowering.deoptvm import V_NULL
from ...lowering.deoptvm import DeoptTableBuilder
from .. import mirrewrite
from ..artifact import RawU64Slot
from ..artifact import RuntimeAddrSlot
from ..reloccommon import UncacheableError


##


_BOUND = 1 << 24


@pytest.mark.parametrize('compare', [True, False])
def test_scalar_mapping_collision(compare: bool) -> None:
    # Model both rega's nblk < 2**24 and an inlined tp_flags & (1 << 24). Force a collision on PIE builds too.
    lo = unittest.mock.Mock()
    lo.mir = types.SimpleNamespace(relocating=True)
    literal = _lower_const_int(lo, ConstInt(value=_BOUND))
    assert isinstance(literal, ScalarConst)
    raw = Const(_BOUND)
    fb = FunctionBuilder('test_scalar', ret=Ty.L, params=[(Ty.L, 'x')])
    fb.block('start')
    x = fb.param('x')
    a = fb.cmp('csltl', x, literal) if compare else fb.and_(x, literal)
    b = fb.cmp('csltl', x, raw) if compare else fb.and_(x, raw)
    fb.ret(fb.add(a, b))
    slot = RuntimeAddrSlot('bool_true')
    with unittest.mock.patch.object(mirrewrite, '_read_proc_maps', return_value=((_BOUND, _BOUND + 4096),)):
        # Even a known immediate with an extra numeric exemption cannot excuse the untagged operand.
        with pytest.raises(UncacheableError, match='leaked_process_address'):
            mirrewrite._rewrite_mir_with_patch_table(fb.fn, {}, {_BOUND})

        # When an address with identical bits is registered, relocate just that operand.
        fn, slots = mirrewrite._rewrite_mir_with_patch_table(fb.fn, {_BOUND: slot}, {_BOUND})
        assert slots == (slot,)
        assert any(getattr(inst, 'rhs', None) is literal for inst in fn.blocks[0].insts)
        assert all(getattr(inst, 'rhs', None) is not raw for inst in fn.blocks[0].insts)


@pytest.mark.parametrize('is_ptr', [False, True])
def test_deopt_scalar_mapping_collision(is_ptr: bool) -> None:
    table = DeoptTableBuilder()
    prog = table.new_site()
    emit = unittest.mock.Mock()
    emit._mir = types.SimpleNamespace(relocating=True)
    literal = DeoptEmitter.hir_val(emit, prog, ConstInt(value=_BOUND))
    assert literal == prog.val(ScalarConst(_BOUND))
    assert prog.val(ScalarConst(0)) == V_NULL

    # Even an explicitly pointer-valued use of a tagged constant must go through address resolution.
    if is_ptr:
        other = prog.val(ScalarConst(_BOUND), is_ptr=True)
        error = 'deopt_table_unknown_ptr'
    else:
        other = prog.val(Const(_BOUND))
        assert other == prog.const_u64(_BOUND)
        error = 'deopt_table_leaked_ptr'
    assert literal != other
    prog.ret(literal)
    table.finish_site(prog)

    slot = RuntimeAddrSlot('bool_true')
    with unittest.mock.patch.object(mirrewrite, '_read_proc_maps', return_value=((_BOUND, _BOUND + 4096),)):
        with pytest.raises(UncacheableError, match=error):
            mirrewrite._build_deopt_table_spec(table, {}, {})

        spec = mirrewrite._build_deopt_table_spec(table, {_BOUND: slot}, {})
        assert spec is not None
        assert spec.const_slots == (RawU64Slot(_BOUND), slot)
