# ruff: noqa: S101
"""Unit tests for Layer 2B patterns, `Var`, `Match`, extractors, commutativity, and fail-closed validation."""
import typing as ta

import pytest

from ....bytecode.decoding import DecodedInstr
from ...ir.ops import BoxInt
from ...ir.ops import Call
from ...ir.ops import CallBuiltin
from ...ir.ops import CallKnown
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstInt
from ...ir.ops import Dup
from ...ir.ops import IntBinary
from ...ir.ops import Op
from ...ir.ops import UnboxInt
from ...ir.values import Value
from .. import Extractor
from .. import Match
from .. import RuleBuilder
from .. import compile_matcher
from .. import eq_pat
from .. import extract_pat
from .. import in_pat
from .. import op_pat
from .. import or_pat
from .. import pred_pat
from .. import strip_dup
from .. import var


##


_DUMMY_INSTR = ta.cast(DecodedInstr, None)


def test_var_identity_and_match_container() -> None:
    x1 = var('x', ConstInt)
    x2 = var('x', ConstInt)
    x1_alias = x1
    assert x1 != x2
    assert x1 == x1_alias
    assert hash(x1) != hash(x2) or x1 is not x2

    c1 = ConstInt(value=1)
    c2 = ConstInt(value=2)
    c3 = ConstInt(value=3)
    c4 = ConstInt(value=4)
    c5 = ConstInt(value=5)

    v1 = var('v0', ConstInt)
    v2 = var('v1', ConstInt)
    v3 = var('v2', ConstInt)
    v4 = var('v3', ConstInt)
    v5 = var('v4', ConstInt)

    # Empty, 1..4 fast path, and 5+ slow path.
    m0 = Match(_keys=(), _vals=())
    assert v1 not in m0
    assert m0.get(v1, 'def') == 'def'
    with pytest.raises(KeyError):
        _ = m0[v1]

    m1 = Match(_keys=(v1,), _vals=(c1,))
    assert m1[v1] is c1
    assert v1 in m1
    assert v2 not in m1

    m4 = Match(_keys=(v1, v2, v3, v4), _vals=(c1, c2, c3, c4))
    assert m4[v1] is c1
    assert m4[v2] is c2
    assert m4[v3] is c3
    assert m4[v4] is c4
    assert m4.get(v5) is None
    with pytest.raises(KeyError):
        _ = m4[v5]

    m5 = Match(_keys=(v1, v2, v3, v4, v5), _vals=(c1, c2, c3, c4, c5))
    assert m5[v1] is c1
    assert m5[v4] is c4
    assert m5[v5] is c5
    assert v5 in m5
    assert m5.get(v5) is c5
    assert m5.get(x1, 'miss') == 'miss'


def test_layer_2b_match_object_and_repeated_var_identity() -> None:
    x = var('x', Value)
    k = var('k', ConstInt)

    rb = RuleBuilder[None, str](name='test_2b', pass_ctx=False)

    # Repeated `x` checks `args[0] is args[1]`.
    rb.add(
        op_pat(IntBinary, x, x, attrs={'op': 'sub'}),
        lambda m: f'self-sub:{m[x]}',
        name='self_sub',
    )
    rb.add(
        op_pat(IntBinary, x, k, attrs={'op': 'add'}, commutative=True),
        lambda m: f'add-const:{m[k].value}',
        name='add_const',
    )

    m = compile_matcher(rb.build())
    a = ConstInt(value=7)
    b = ConstInt(value=10)
    c0 = ConstInt(value=0)

    assert m.match_stateless(IntBinary(op='sub', args=[a, a])) == f'self-sub:{a}'
    assert m.match_stateless(IntBinary(op='sub', args=[a, b])) is None

    # Commutative matches both (non-const, const) and (const, non-const).
    nb = UnboxInt(args=[Const(obj=1, type=int)])
    assert m.match_stateless(IntBinary(op='add', args=[nb, c0])) == 'add-const:0'
    assert m.match_stateless(IntBinary(op='add', args=[c0, nb])) == 'add-const:0'
    assert m.match_stateless(IntBinary(op='mul', args=[nb, c0])) is None


def test_strip_dup_and_custom_extractor() -> None:
    inner = var('inner', BoxInt)
    rb = RuleBuilder[None, Value](name='test_ext', pass_ctx=False)

    @rb.match(op_pat(UnboxInt, strip_dup(inner)))
    def _unbox_box(inner: BoxInt) -> Value:
        return inner.args[0]

    m = compile_matcher(rb.build())
    ci = ConstInt(value=42)
    box = BoxInt(args=[ci])
    d1 = Dup(args=[box])
    d2 = Dup(args=[d1])

    # Non-Dup fast path + single Dup + nested Dup.
    assert m.match_stateless(UnboxInt(args=[box])) is ci
    assert m.match_stateless(UnboxInt(args=[d1])) is ci
    assert m.match_stateless(UnboxInt(args=[d2])) is ci
    assert m.match_stateless(UnboxInt(args=[Const(obj=1, type=int)])) is None

    # Custom Extractor without identity_unless_type.
    def _first_arg(v: Value) -> Value:
        return v.args[0] if isinstance(v, Op) and v.args else v

    first_ext = Extractor('first_arg', _first_arg)
    v_ci = var('ci', ConstInt)
    rb2 = RuleBuilder[None, int](name='test_custom_ext', pass_ctx=False)

    @rb2.match(op_pat(UnboxInt, extract_pat(first_ext, v_ci)))
    def _from_ext(ci: ConstInt) -> int:
        return ci.value

    m2 = compile_matcher(rb2.build())
    assert m2.match_stateless(UnboxInt(args=[box])) == 42
    assert m2.match_stateless(UnboxInt(args=[Const(obj=1, type=int)])) is None


def test_or_pat_pred_pat_in_pat_and_none_backtracking() -> None:
    x = var('x', Value)
    k = var('k', ConstInt)

    def _is_even(c: ConstInt) -> bool:
        return (c.value & 1) == 0

    pat = op_pat(
        IntBinary,
        x,
        or_pat(
            pred_pat(_is_even, k, name='even'),
            op_pat(ConstInt, attrs={'value': eq_pat(99)}, bind=k),
        ),
        attrs={'op': in_pat('add', 'sub')},
    )
    rb = RuleBuilder[None, str](name='test_or_pred', pass_ctx=False)

    @rb.match(pat, priority=10)
    def _special(x: Value, k: ConstInt) -> str | None:
        if k.value == 4:
            return None  # backtrack to fallback rule
        return f'special:{k.value}'

    @rb.match(op_pat(IntBinary, x, k, attrs={'op': 'add'}), priority=0)
    def _fallback(x: Value, k: ConstInt) -> str:
        return f'fallback:{k.value}'

    m = compile_matcher(rb.build())
    v = UnboxInt(args=[Const(obj=1, type=int)])

    assert m.match_stateless(IntBinary(op='add', args=[v, ConstInt(value=6)])) == 'special:6'
    assert m.match_stateless(IntBinary(op='sub', args=[v, ConstInt(value=99)])) == 'special:99'
    assert m.match_stateless(IntBinary(op='add', args=[v, ConstInt(value=4)])) == 'fallback:4'
    assert m.match_stateless(IntBinary(op='add', args=[v, ConstInt(value=5)])) == 'fallback:5'
    assert m.match_stateless(IntBinary(op='sub', args=[v, ConstInt(value=5)])) is None


def test_non_leaf_superclass_call_matching() -> None:
    rb = RuleBuilder[None, str](name='test_call_sub', pass_ctx=False)

    @rb.match(op_pat(CallKnown), priority=10)
    def _known() -> str:
        return 'known'

    @rb.match(op_pat(Call), priority=0)
    def _any_call() -> str:
        return 'any_call'

    m = compile_matcher(rb.build())
    ck = CallKnown(instr=_DUMMY_INSTR, code_addr=0, state_addr=0, exact=True, args=[])
    cb = CallBuiltin(instr=_DUMMY_INSTR, kind='len', func_addr=0, args=[])
    base = Call(instr=_DUMMY_INSTR, args=[])

    assert m.match_stateless(ck) == 'known'
    assert m.match_stateless(cb) == 'any_call'
    assert m.match_stateless(base) == 'any_call'
    assert m.match_stateless(ConstBool(value=True)) is None


def test_fail_closed_validation() -> None:
    # Commutative requires arity == 2.
    with pytest.raises(ValueError, match='commutative'):
        op_pat(IntBinary, var('a'), commutative=True)

    # Bad parameter name in @rb.match fails closed.
    rb = RuleBuilder[None, int](name='bad_param', pass_ctx=False)
    x = var('x', ConstInt)
    with pytest.raises(ValueError, match='does not match any Var'):
        @rb.match(op_pat(IntBinary, x, var('y', ConstInt)))
        def _bad(x: ConstInt, nonexistent: ta.Any) -> int:
            return x.value

    # Duplicate Var name across distinct Var tokens in @rb.match fails closed.
    rb2 = RuleBuilder[None, int](name='dup_var', pass_ctx=False)
    with pytest.raises(ValueError, match='duplicate name'):
        @rb2.match(op_pat(IntBinary, var('x', Value), var('x', Value)))
        def _dup(x: Value) -> int:
            return 0
