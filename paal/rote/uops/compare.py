"""
COMPARE_OP's forms: both operands exactly int (and compact), exactly float, or exactly str (== and != only).

The instruction's oparg carries, in its low four bits, a mask of the ways the operands may stand for the comparison to
hold - COMPARISON_BIT(left, right) is one bit: unordered, less, greater or equal (pycore_code.h) - and the result is
whether the mask has that bit: always a bool, so the oparg's "convert to bool" bit asks nothing more of these forms.
The oparg is the instruction's own, known when it is compiled: so is the mask, and the test is one machine comparison.
"""
import typing as ta

from ...bytecode.decoding import UnsupportedError
from ...mir.nodes import Ty
from ..layout import L
from ..site import Site
from ..site import uop
from .operands import compact_value
from .operands import int_tag
from .operands import truth


##


_UNORDERED, _LESS, _GREATER, _EQUAL = 1, 2, 4, 8  # COMPARISON_BIT's values
_MASK = 15

# the masks the compiler emits, one per operator (codegen.c's compare_masks: != is every way but equal)
_LT = _LESS
_LE = _LESS | _EQUAL
_EQ = _EQUAL
_NE = _UNORDERED | _LESS | _GREATER
_GT = _GREATER
_GE = _GREATER | _EQUAL

_INT_TESTS: ta.Mapping[int, str] = frozendict({
    _LT: 'csltl',
    _LE: 'cslel',
    _EQ: 'ceql',
    _NE: 'cnel',
    _GT: 'csgtl',
    _GE: 'csgel',
})
# (a NaN operand is the unordered bit: only != has it, and only cned holds of a NaN)
_FLOAT_TESTS: ta.Mapping[int, str] = frozendict({
    _LT: 'cltd',
    _LE: 'cled',
    _EQ: 'ceqd',
    _NE: 'cned',
    _GT: 'cgtd',
    _GE: 'cged',
})
# (of _PyUnicode_Equal's 0 or 1: the specializer takes two strs for == and != alone)
_STR_TESTS: ta.Mapping[int, str] = frozendict({
    _EQ: 'cnew',
    _NE: 'ceqw',
})


def _test(s: Site, tests: ta.Mapping[int, str]) -> str:
    try:
        return tests[s.oparg & _MASK]
    except KeyError:
        raise UnsupportedError(
            'compare_mask', f'{s.form.name}: a mask no operator has ({s.oparg & _MASK:#x})') from None


@uop('_COMPARE_OP_INT')
def _compare_op_int(s: Site) -> None:
    # (left, right -- res, l, r): two compact ints (guarded by _GUARD_{TOS,NOS}_INT), compared as machine values
    test = _test(s, _INT_TESTS)
    right = s.pop()
    left = s.pop()
    left_o = s.obj(left)
    right_o = s.obj(right)
    holds = s.b.cmp(
        test,
        compact_value(s, left_o, int_tag(s, left_o)),
        compact_value(s, right_o, int_tag(s, right_o)),
        ty=Ty.L,
    )
    s.push(truth(s, holds))
    s.push(left)
    s.push(right)


@uop('_COMPARE_OP_FLOAT')
def _compare_op_float(s: Site) -> None:
    # (left, right -- res, l, r): the two doubles compared
    test = _test(s, _FLOAT_TESTS)
    right = s.pop()
    left = s.pop()
    dleft = s.b.load(s.b.add(s.obj(left), L.fval_offset), ty=Ty.D)
    dright = s.b.load(s.b.add(s.obj(right), L.fval_offset), ty=Ty.D)
    s.push(truth(s, s.b.cmp(test, dleft, dright, ty=Ty.L)))
    s.push(left)
    s.push(right)


@uop('_COMPARE_OP_STR')
def _compare_op_str(s: Site) -> None:
    # (left, right -- res, l, r): _PyUnicode_Equal, which runs nothing
    test = _test(s, _STR_TESTS)
    right = s.pop()
    left = s.pop()
    eq = s.lo.call('_PyUnicode_Equal', [(Ty.L, s.obj(left)), (Ty.L, s.obj(right))], ty=Ty.W)
    s.push(truth(s, s.b.cmp(test, eq, 0, ty=Ty.L)))
    s.push(left)
    s.push(right)
