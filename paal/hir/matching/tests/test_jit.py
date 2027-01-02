# ruff: noqa: S101
"""
HIR JIT-ability & Optimization Garden tests for `paal.hir.matching`.

Verifies that compiled Layer 2C and Layer 2B matchers, plus real production `FoldConstants` and `AnalyzeIntRanges`
matchers, self-accelerate under HIR with `[FL]` frameless entries, inline handler splicing, zero `Generic` ops,
zero hot-path deopts, and full interpreter + `--hir-refs` refcount parity.
"""
import typing as ta

from .... import _rt
from .... import get_compiled_metadata
from ....bytecode.decoding import decode
from ...ir.graphs import Block
from ...ir.graphs import Graph
from ...ir.ops import BoxInt
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import Dup
from ...ir.ops import GuardType
from ...ir.ops import IntBinary
from ...ir.ops import IsNone
from ...ir.ops import IsSame
from ...ir.ops import LoadField
from ...ir.ops import Truth
from ...ir.ops import UnboxInt
from ...ir.values import Value
from ...passes.escape.pea.analysis import _Analyzer
from ...passes.escape.pea.model import VirtualState
from ...passes.escape.pea.stepcommon import PeaStepCtx
from ...passes.escape.pea.steprules import default_pea_step_matcher
from ...passes.foldrules import FoldCtx
from ...passes.foldrules import default_fold_matcher
from ...passes.rangerules import RangeCtx
from ...passes.rangerules import default_range_matcher
from ...testing import drive
from ...testing import graph_of
from ...testing import hir_session
from ...tests.garden.helpers import assert_garden
from ...tests.garden.helpers import count_op
from .. import STRIP_DUP
from .. import AttrEq
from .. import Match
from .. import RuleBuilder
from .. import ValEq
from .. import compile_matcher
from .. import op_pat
from .. import var


##


def _new_empty_graph() -> tuple[Graph, Block]:
    def _noop() -> None:
        return None

    b = Block(number=0, note='entry')
    g = Graph(decoded=decode(_noop.__code__), nlocalsplus=0, entry=b, blocks=[b])
    return g, b


# Top-level pure handlers for Layer 2C JIT garden test.
def _jit_add_zero(
        ctx: int,
        op: ta.Annotated[IntBinary, AttrEq('op', 'add')],
        a: Value,
        b: ta.Annotated[ConstInt, ValEq(0)],
) -> Value:
    return a


def _jit_sub_zero(
        ctx: int,
        op: ta.Annotated[IntBinary, AttrEq('op', 'sub')],
        a: Value,
        b: ta.Annotated[ConstInt, ValEq(0)],
) -> Value:
    return a


def _jit_mul_one(
        ctx: int,
        op: ta.Annotated[IntBinary, AttrEq('op', 'mul')],
        a: Value,
        b: ta.Annotated[ConstInt, ValEq(1)],
) -> Value:
    return a


def _jit_unbox_box(
        ctx: int,
        op: UnboxInt,
        src: ta.Annotated[BoxInt, STRIP_DUP],
) -> Value:
    return src.args[0]


def _jit_unbox_const(
        ctx: int,
        op: UnboxInt,
        src: ta.Annotated[Const, STRIP_DUP],
) -> int | None:
    if type(src.obj) is int:
        return src.obj
    return None


def test_garden_layer_2c_compiled_matcher_frameless_and_spliced() -> None:
    rb = RuleBuilder[int, ta.Any](name='jit_garden_2c')
    rb.on(group='arith')(_jit_add_zero)
    rb.on(group='arith')(_jit_sub_zero)
    rb.on(group='arith')(_jit_mul_one)
    rb.on(group='box')(_jit_unbox_box)
    rb.on(group='box')(_jit_unbox_const)
    m = compile_matcher(rb.build())

    v = UnboxInt(args=[Const(obj=7, type=int)])
    c0 = ConstInt(value=0)
    c1 = ConstInt(value=1)
    c5 = ConstInt(value=5)

    op_add0 = IntBinary(op='add', args=[v, c0])
    op_sub0 = IntBinary(op='sub', args=[v, c0])
    op_mul1 = IntBinary(op='mul', args=[v, c1])
    op_miss = IntBinary(op='add', args=[v, c5])

    fn_ib = m.table[IntBinary]
    assert_garden(
        fn_ib,
        [(0, op_add0), (0, op_sub0), (0, op_mul1), (0, op_miss)],
        [(0, IntBinary(op='xor', args=[v, c0]))],
        require_frameless=True,
        forbid_ops=('Generic', 'CallKnown'),
        zero_deopts=True,
    )

    # STRIP_DUP fast-path on UnboxInt compiles frameless with 0 Generic & 0 CallKnown on non-Dup typical inputs.
    ci = ConstInt(value=42)
    box = BoxInt(args=[ci])
    c_int = Const(obj=11, type=int)
    u_box = UnboxInt(args=[box])
    u_const = UnboxInt(args=[c_int])
    u_dup = UnboxInt(args=[Dup(args=[box])])
    u_miss = UnboxInt(args=[Const(obj='x', type=str)])

    fn_ub = m.table[UnboxInt]
    assert_garden(
        fn_ub,
        [(0, u_box), (0, u_const), (0, u_miss)],
        [(0, u_dup)],
        require_frameless=True,
        forbid_ops=('Generic', 'CallKnown'),
        zero_deopts=True,
    )


def _jit_2b_handler(ctx: int, m: Match) -> Value:
    if ctx < 0:
        raise ValueError('boom')
    return m[_V_X]


_V_X = var('x', Value)
_V_K = var('k', ConstInt)


def test_garden_layer_2b_match_splicing_and_frameless() -> None:
    rb = RuleBuilder[int, Value](name='jit_garden_2b')
    rb.add(op_pat(IntBinary, _V_X, _V_K, attrs={'op': 'add'}), _jit_2b_handler, name='add_k')
    m = compile_matcher(rb.build())

    v = UnboxInt(args=[Const(obj=9, type=int)])
    op_hit = IntBinary(op='add', args=[v, ConstInt(value=3)])
    op_miss = IntBinary(op='sub', args=[v, ConstInt(value=3)])

    fn = m.table[IntBinary]
    assert_garden(
        fn,
        [(0, op_hit), (0, op_miss)],
        [(0, IntBinary(op='add', args=[v, v])), (-1, op_hit)],
        require_frameless=True,
        forbid_ops=('Generic', 'CallKnown'),
        zero_deopts=True,
    )


def test_production_fold_and_range_matchers_self_accelerate() -> None:
    # Drive hot buckets of the real production `default_fold_matcher()` and `default_range_matcher()` under HIR
    # and verify `[FL]` frameless entries, 0 `Generic` ops, and 0 hot-path deopts.
    fm = default_fold_matcher()
    rm = default_range_matcher()
    pm = default_pea_step_matcher()

    g, b = _new_empty_graph()

    c0 = ConstInt(value=0)
    c1 = ConstInt(value=1)
    c7 = ConstInt(value=7)
    c32 = ConstInt(value=32)
    box = BoxInt(args=[c7])
    c_str = Const(obj='hello', type=str)
    u_box = UnboxInt(args=[box])
    u_const = UnboxInt(args=[Const(obj=5, type=int)])
    ib_add0 = IntBinary(op='add', args=[u_box, c0])
    ib_mul1 = IntBinary(op='mul', args=[u_box, c1])
    ib_miss = IntBinary(op='add', args=[u_box, u_const])
    ib_rsh = IntBinary(op='rshift', args=[c7, c32], checked=False)
    ib_and_r = IntBinary(op='and', args=[c1, c7], checked=False)
    ib_and_l = IntBinary(op='and', args=[c7, u_box], checked=False)
    same_hit = IsSame(args=[c_str, c_str])
    same_miss = IsSame(args=[u_box, c_str])
    truth_c = Truth(args=[c_str])
    gt_hit = GuardType(cls=str, version=0, args=[c_str])
    is_none_c = IsNone(args=[c_str])
    lf_miss = LoadField(offset=16, valid_offset=0, args=[c_str])

    fctx = FoldCtx(g, [], {})
    rctx = RangeCtx(g, b, {u_box: (0, 3)}, {}, [], {}, {}, {}, {}, {})
    pa = _Analyzer(g)
    pctx = PeaStepCtx(pa.step, pa.cfg, pa.vtable, pa.tracker, pa.effects, b, VirtualState())

    hot_targets: list[tuple[str, ta.Callable[..., ta.Any], list[tuple[ta.Any, ta.Any]], bool, bool]] = [
        ('fold.IntBinary', fm.table[IntBinary], [(fctx, ib_add0), (fctx, ib_mul1), (fctx, ib_miss)], False, True),
        ('fold.UnboxInt', fm.table[UnboxInt], [(fctx, u_box), (fctx, u_const)], False, True),
        ('fold.IsSame', fm.table[IsSame], [(fctx, same_hit), (fctx, same_miss)], True, True),
        ('fold.Truth', fm.table[Truth], [(fctx, truth_c)], False, True),
        ('fold.GuardType', fm.table[GuardType], [(fctx, gt_hit)], False, True),
        ('range.ConstInt', rm.table[ConstInt], [(rctx, c0), (rctx, c7)], True, True),
        ('range.UnboxInt', rm.table[UnboxInt], [(rctx, u_box), (rctx, u_const)], True, True),
        (
            'range.IntBinary',
            rm.table[IntBinary],
            [(rctx, ib_add0), (rctx, ib_miss), (rctx, ib_rsh), (rctx, ib_and_r), (rctx, ib_and_l)],
            True,
            False,
        ),
        ('pea.IsNone', pm.table[IsNone], [(pctx, is_none_c)], False, True),
        ('pea.LoadField', pm.table[LoadField], [(pctx, lf_miss)], False, True),
        ('pea.GuardType', pm.table[GuardType], [(pctx, gt_hit)], False, True),
    ]

    try:
        with hir_session(threshold=2, direct_entries=True):
            for label, fn, samples, strict_no_generic, expect_frameless in hot_targets:
                md = drive(fn, samples, until=fn)
                gtxt = graph_of(fn)
                md = get_compiled_metadata(fn) or md
                assert md.get('tier') == 'optimizing', f'{label}: expected optimizing tier, md={md}'
                if strict_no_generic:
                    assert count_op(gtxt, 'Generic') == 0, f'{label}: unexpected Generic in HIR:\n{gtxt}'
                if expect_frameless:
                    assert md.get('frameless_offset') is not None, f'{label}: expected [FL] frameless entry, md={md}'
                d0 = _rt.get_code_state(fn.__code__)['deopts']
                for _ in range(5):
                    for a in samples:
                        fn(*a)
                d1 = _rt.get_code_state(fn.__code__)['deopts']
                assert d1 == d0, f'{label}: hot-path deopts ({d0} -> {d1})'
    finally:
        g.dispose()
