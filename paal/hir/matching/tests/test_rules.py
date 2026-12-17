# ruff: noqa: S101
"""Tests for Layer 2C rules, `RuleSet` composition, tracing, AOT rendering, `PrebuiltLoader`, `OpTraits`, and DI."""
import sys
import types
import typing as ta

import pytest

from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import decode
from ....clean import ScratchRunner
from ...ir import ops as ir_ops
from ...ir.graphs import Block
from ...ir.graphs import Graph
from ...ir.graphs import Return
from ...ir.ops import BoxInt
from ...ir.ops import BuildDict
from ...ir.ops import BuildList
from ...ir.ops import Call
from ...ir.ops import CallBuiltin
from ...ir.ops import CallKnown
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstInt
from ...ir.ops import Dup
from ...ir.ops import IntBinary
from ...ir.ops import IsSame
from ...ir.ops import LoadLocal
from ...ir.ops import LoadMember
from ...ir.ops import Op
from ...ir.ops import StoreDictItem
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualList
from ...ir.optraits import ARRAY_ITEM_OPS
from ...ir.optraits import BORROW_ONLY_OPS
from ...ir.optraits import BORROWING_ARGS_OPS
from ...ir.optraits import BOX_UNBOX_BARRIER_OPS
from ...ir.optraits import CALL_OPS
from ...ir.optraits import CAN_LEAVE_OPS
from ...ir.optraits import DEAD_PURE_OPS
from ...ir.optraits import DEFINITELY_NON_NULL_OPS
from ...ir.optraits import FRESH_OWNED_OPS
from ...ir.optraits import FRESH_UNIQUE_ALLOC_OPS
from ...ir.optraits import INIT_PURE_OPS
from ...ir.optraits import NEEDS_STATE_OPS
from ...ir.optraits import NEVER_NONE_OPS
from ...ir.optraits import NON_NULL_DEF_OPS
from ...ir.optraits import OP_TRAITS_MAP
from ...ir.optraits import PROVES_NON_NULL_ARG0_OPS
from ...ir.optraits import VIRTUAL_COMPOSITE_OPS
from ...ir.optraits import VIRTUAL_LOOP_ITER_SET
from ...ir.optraits import VIRTUAL_OP_SET
from ...ir.optraits import VIRTUAL_REF_ITER_OPS
from ...ir.optraits import VIRTUAL_VALUE_OPS
from ...ir.optraits import op_traits
from ...ir.reps import Rep
from ...ir.traits import OpTraits
from ...ir.values import Value
from ...lowering.corerules import default_core_lower_matcher
from ...lowering.corerules import default_lower_table
from ...passes.escape.pea.steprules import default_pea_step_matcher
from ...passes.folding import FoldConstants
from ...passes.foldrules import FoldCtx
from ...passes.foldrules import default_fold_matcher
from ...passes.foldrules import default_fold_rules
from ...passes.rangerules import default_range_matcher
from ...passes.ranges import AnalyzeIntRanges
from ...profiling.recording import Record
from .. import STRIP_DUP
from .. import AttrEq
from .. import AttrIn
from .. import AttrIs
from .. import ConstOf
from .. import ObjIs
from .. import PrebuiltLoader
from .. import Pred
from .. import RepIs
from .. import RuleBuilder
from .. import RuleSet
from .. import ValEq
from .. import ValIn
from .. import compile_matcher
from .. import runtime as matching_runtime


##


_DUMMY_INSTR = ta.cast(DecodedInstr, None)


def _empty_decoded():
    def _noop() -> None:
        return None

    return decode(_noop.__code__)


def _new_empty_graph() -> tuple[Graph, Block]:
    b = Block(number=0, note='entry')
    g = Graph(decoded=_empty_decoded(), nlocalsplus=0, entry=b, blocks=[b])
    return g, b


def _is_positive_ci(ci: ConstInt) -> bool:
    return ci.value > 0


# Top-level handlers so AOT rendering can import them cleanly.
def _aot_add_zero(
        ctx: list[str],
        op: ta.Annotated[IntBinary, AttrEq('op', 'add')],
        a: Value,
        b: ta.Annotated[ConstInt, ValEq(0)],
) -> Value:
    ctx.append('add0')
    return a


def _aot_sub_self(ctx: list[str], op: ta.Annotated[IntBinary, AttrEq('op', 'sub')]) -> int | None:
    if op.args[0] is op.args[1]:
        ctx.append('sub_self')
        return 0
    return None


def test_layer_2c_annotations_and_unions() -> None:
    rb = RuleBuilder[list[str], str](name='layer_2c')

    @rb.on(group='g1')
    def _unbox_box(
            ctx: list[str],
            op: ta.Annotated[UnboxInt, AttrEq('maybe_null', False)],
            src: ta.Annotated[BoxInt, STRIP_DUP],
    ) -> str:
        ctx.append('unbox_box')
        return f'box:{src.args[0]}'

    @rb.on(group='g1')
    def _const_int_str(
            ctx: list[str],
            op: ta.Annotated[Const, ConstOf.of(str)],
    ) -> str:
        return f'str:{op.obj}'

    @rb.on(group='g1')
    def _const_none(
            ctx: list[str],
            op: ta.Annotated[Const, ObjIs(None)],
    ) -> str:
        return 'none'

    @rb.on(group='g2')
    def _load_member_int(
            ctx: list[str],
            op: ta.Annotated[LoadMember, RepIs(Rep.INT), AttrIn('kind', ('u8', 'u16'))],
    ) -> str:
        return f'mem:{op.kind}'

    @rb.on(group='g2')
    def _pos_const(
            ctx: list[str],
            op: ta.Annotated[ConstInt, ValIn((1, 2, 3)), Pred(_is_positive_ci)],
    ) -> str:
        return f'pos:{op.value}'

    @rb.on(group='g2')
    def _union_root(
            ctx: list[str],
            op: ConstBool | Call,
    ) -> str:
        return f'union:{type(op).__name__}'

    @rb.on(group='g2', priority=10)
    def _call_ref_only(
            ctx: list[str],
            op: ta.Annotated[CallKnown, AttrIs('rep', Rep.REF)],
    ) -> str:
        return 'known:ref'

    m = compile_matcher(rb.build())
    log: list[str] = []

    ci = ConstInt(value=2)
    box = BoxInt(args=[ci])
    assert m.match(log, UnboxInt(args=[Dup(args=[box])])) == f'box:{ci}'
    assert m.match(log, UnboxInt(maybe_null=True, args=[box])) is None
    assert log == ['unbox_box']

    assert m.match(log, Const(obj='hi', type=str)) == 'str:hi'
    assert m.match(log, Const(obj=None, type=type(None))) == 'none'
    assert m.match(log, Const(obj=123, type=int)) is None

    assert m.match(log, LoadMember(kind='u8', offset=0, rep=Rep.INT, args=[])) == 'mem:u8'
    assert m.match(log, LoadMember(kind='i64', offset=0, rep=Rep.INT, args=[])) is None
    assert m.match(log, LoadMember(kind='u8', offset=0, rep=Rep.FLOAT, args=[])) is None

    assert m.match(log, ConstInt(value=2)) == 'pos:2'
    assert m.match(log, ConstInt(value=9)) is None

    assert m.match(log, ConstBool(value=False)) == 'union:ConstBool'
    assert m.match(log, CallKnown(instr=_DUMMY_INSTR, code_addr=0, state_addr=0, exact=True, args=[])) == 'known:ref'
    assert m.match(log, CallBuiltin(instr=_DUMMY_INSTR, kind='len', func_addr=0, args=[])) == 'union:CallBuiltin'


def test_ruleset_immutability_composition_and_tracing() -> None:
    rb1 = RuleBuilder[list[str], str](name='rs1')

    @rb1.on(group='arith', name='r_base', priority=0)
    def _r_base(ctx: list[str], op: ConstInt) -> str:
        return f'base:{op.value}'

    rb2 = RuleBuilder[list[str], str](name='rs2')

    @rb2.on(group='override', name='r_hi', priority=10)
    def _r_hi(ctx: list[str], op: ta.Annotated[ConstInt, ValEq(7)]) -> str:
        return 'hi:7'

    rs_base = rb1.build()
    rs_over = rb2.build()
    combined = rs_base + rs_over

    # Original RuleSets are untouched (immutable).
    assert len(rs_base) == 1
    assert len(rs_over) == 1
    assert len(combined) == 2

    m_traced = compile_matcher(combined, trace=True)
    assert m_traced.stats is not None
    log: list[str] = []
    assert m_traced.match(log, ConstInt(value=7)) == 'hi:7'
    assert m_traced.match(log, ConstInt(value=5)) == 'base:5'
    assert m_traced.stats.total_hits() == 2
    assert m_traced.stats.total_attempts() == 2
    assert 'r_hi' in m_traced.stats.format_report()
    m_traced.stats.reset()
    assert m_traced.stats.total_hits() == 0

    # Filtering by group and name.
    no_over = combined.without_group('override')
    assert len(no_over) == 1
    assert compile_matcher(no_over).match(log, ConstInt(value=7)) == 'base:7'

    no_base = combined.without_name('r_base')
    assert len(no_base) == 1
    assert compile_matcher(no_base).match(log, ConstInt(value=5)) is None


def test_aot_render_and_prebuilt_loader_hook() -> None:
    rb = RuleBuilder[list[str], ta.Any](name='aot_demo')
    rb.on(group='arith')(_aot_add_zero)
    rb.on(group='arith')(_aot_sub_self)
    rs = rb.build()

    m = compile_matcher(rs)
    aot_src = m.render_aot_module()
    assert '# @paal-generated' in aot_src
    assert m.fingerprint in aot_src

    mod = types.ModuleType('paal.hir.matching._test_aot_demo')
    exec(compile(aot_src, '<test-aot>', 'exec'), mod.__dict__)  # noqa: S102
    assert mod.__dict__['FINGERPRINT'] == m.fingerprint

    class _MockPrebuiltLoader(PrebuiltLoader):
        def __init__(self, target: types.ModuleType | None) -> None:
            super().__init__()
            self._target = target
            self.calls: list[tuple[str, str]] = []

        def try_load(self, name: str, fingerprint: str) -> types.ModuleType | None:
            self.calls.append((name, fingerprint))
            return self._target

    loader_hit = _MockPrebuiltLoader(mod)
    m_pre = compile_matcher(rs, prebuilt=loader_hit)
    assert m_pre.prebuilt is True
    assert m_pre.module is mod
    assert loader_hit.calls == [('aot_demo', m.fingerprint)]

    log: list[str] = []
    v = UnboxInt(args=[Const(obj=1, type=int)])
    assert m_pre.match(log, IntBinary(op='add', args=[v, ConstInt(value=0)])) is v
    assert m_pre.match(log, IntBinary(op='sub', args=[v, v])) == 0
    assert log == ['add0', 'sub_self']

    # Stale fingerprint falls back cleanly to runtime compilation.
    stale_mod = types.ModuleType('paal.hir.matching._test_aot_stale')
    stale_mod.__dict__['FINGERPRINT'] = 'deadbeef'
    stale_mod.__dict__['DISPATCH'] = frozendict()
    m_stale = compile_matcher(rs, prebuilt=_MockPrebuiltLoader(stale_mod))
    assert m_stale.prebuilt is False

    # Production matchers all render standalone AOT modules cleanly.
    for prod_m in (
            default_fold_matcher(),
            default_range_matcher(),
            default_core_lower_matcher(),
            default_pea_step_matcher(),
    ):
        psrc = prod_m.render_aot_module()
        pns: dict[str, ta.Any] = {}
        exec(compile(psrc, f'<aot-{prod_m.name}>', 'exec'), pns)  # noqa: S102
        assert pns['FINGERPRINT'] == prod_m.fingerprint
        assert set(pns['DISPATCH'].keys()) == set(prod_m.table.keys())

    # Local closure handler fails closed on render_aot_module().
    rb_loc = RuleBuilder[None, int](name='local_only', pass_ctx=False)

    @rb_loc.on()
    def _local_fn(op: ConstInt) -> int:
        return op.value

    with pytest.raises(ValueError, match='not top-level importable'):
        compile_matcher(rb_loc.build()).render_aot_module()


def test_op_traits_and_op_ids_complete() -> None:
    op_classes: list[type[Op]] = []
    for obj in vars(ir_ops).values():
        if isinstance(obj, type) and issubclass(obj, Op) and obj is not Op:
            op_classes.append(obj)

    assert len(op_classes) >= 196
    seen_ids: set[int] = set()
    for cls in op_classes:
        assert cls.OP_ID >= 0, f'{cls.__name__} missing OP_ID'
        assert cls.OP_ID not in seen_ids, f'Duplicate OP_ID on {cls.__name__}'
        seen_ids.add(cls.OP_ID)
    assert seen_ids == set(range(len(op_classes)))

    # Verify trait table consistency, consolidated pass trait tables, and virtual container / BuildDict coverage.
    assert bool(op_traits(Record) & OpTraits.NON_CLOBBERING)
    assert BoxInt in NEVER_NONE_OPS
    assert ConstInt in DEAD_PURE_OPS
    assert UnboxInt in CAN_LEAVE_OPS
    assert BuildDict in NEVER_NONE_OPS
    assert BuildDict in DEFINITELY_NON_NULL_OPS
    assert BuildDict in BOX_UNBOX_BARRIER_OPS
    assert BuildDict in FRESH_OWNED_OPS
    assert BuildDict in FRESH_UNIQUE_ALLOC_OPS
    assert BuildDict in NON_NULL_DEF_OPS
    assert VirtualList in VIRTUAL_OP_SET and VirtualDict in VIRTUAL_OP_SET
    assert VirtualList in NEVER_NONE_OPS and VirtualDict in NEVER_NONE_OPS
    assert VirtualList in DEAD_PURE_OPS and VirtualDict in DEAD_PURE_OPS
    assert VirtualList in NON_NULL_DEF_OPS and VirtualDict in NON_NULL_DEF_OPS
    assert CallKnown in FRESH_OWNED_OPS and CallKnown in NON_NULL_DEF_OPS
    assert len(BORROW_ONLY_OPS) > 50 and len(BORROWING_ARGS_OPS) > 100
    assert len(PROVES_NON_NULL_ARG0_OPS) > 30 and len(INIT_PURE_OPS) > 30
    assert VIRTUAL_VALUE_OPS | VIRTUAL_LOOP_ITER_SET == VIRTUAL_OP_SET
    assert VIRTUAL_COMPOSITE_OPS < VIRTUAL_VALUE_OPS
    assert VIRTUAL_REF_ITER_OPS < VIRTUAL_LOOP_ITER_SET
    assert len(ARRAY_ITEM_OPS) == 4
    assert Call in CALL_OPS and CallKnown in CALL_OPS and CallBuiltin in CALL_OPS
    assert len(NEEDS_STATE_OPS) == 15
    for cls, mask in OP_TRAITS_MAP.items():
        if mask & OpTraits.NEVER_NONE:
            assert cls in NEVER_NONE_OPS
        if mask & OpTraits.CAN_LEAVE:
            assert cls in CAN_LEAVE_OPS

    # Unified lowering table covers all core + registered ops including Record, BuildDict, VirtualList, VirtualDict.
    tbl = default_lower_table()
    assert Record in tbl
    assert ConstInt in tbl
    assert Call in tbl
    assert BuildDict in tbl
    assert VirtualList in tbl
    assert VirtualDict in tbl
    assert len(tbl) >= 196


def test_injector_oblivious_pass_customization() -> None:
    # Build a tiny graph containing `IntBinary('add', [ConstInt(3), ConstInt(4)])` and verify disabling the
    # `arith` group on a custom `FoldConstants(rules=...)` leaves it unfolded while default `FoldConstants()` folds it.
    def _make_graph() -> tuple[Graph, IntBinary]:
        g, b = _new_empty_graph()
        c3: Op = g.arena.alloc(ConstInt, value=3)
        c4: Op = g.arena.alloc(ConstInt, value=4)
        add: Op = g.arena.alloc(IntBinary, op='add', args=[c3, c4])
        g.add(c3)
        g.add(c4)
        g.add(add)
        b.ops = [c3, c4, add]
        return g, ta.cast(IntBinary, add)

    g_no_arith, _ = _make_graph()
    try:
        p_custom = FoldConstants(rules=default_fold_rules().without_group('arith'))
        p_custom.run(g_no_arith)
        assert any(isinstance(o, IntBinary) for o in g_no_arith.entry.ops)
    finally:
        g_no_arith.dispose()

    g_default, _ = _make_graph()
    try:
        FoldConstants().run(g_default)
        assert not any(isinstance(o, IntBinary) for o in g_default.entry.ops)
    finally:
        g_default.dispose()

    # Custom AnalyzeIntRanges with empty ruleset runs cleanly as a no-op.
    g_empty_range, _ = _make_graph()
    try:
        r_empty = AnalyzeIntRanges(rules=RuleSet.empty('empty_range'))
        assert r_empty.run(g_empty_range) is False
    finally:
        g_empty_range.dispose()


def test_fold_is_same_fresh_alloc_and_disjoint_types() -> None:
    fm = default_fold_matcher()
    g, _ = _new_empty_graph()
    try:
        ctx = FoldCtx(g, [], {})
        c_sentinel = Const(obj=object(), type=object)
        c_str = Const(obj='abc', type=str)
        v_list = BuildList(args=[], owned=())
        v_int = BoxInt(args=[ConstInt(value=1)])

        # Fresh unique alloc vs Const folds to False in both argument orders.
        r1 = fm.match(ctx, IsSame(args=[v_list, c_sentinel]))
        assert isinstance(r1, ConstBool) and r1.value is False
        r2 = fm.match(ctx, IsSame(args=[c_sentinel, Dup(args=[v_list])]))
        assert isinstance(r2, ConstBool) and r2.value is False

        # Disjoint immutable types fold to False.
        r3 = fm.match(ctx, IsSame(args=[v_int, c_str]))
        assert isinstance(r3, ConstBool) and r3.value is False
    finally:
        g.dispose()


def test_fold_mutated_barrier_clears_live_unboxes() -> None:
    g, b = _new_empty_graph()
    try:
        src = g.add(g.arena.alloc(LoadLocal, index=0))
        d_obj = g.add(g.arena.alloc(BuildDict, args=[], owned=()))
        u_int = g.add(g.arena.alloc(UnboxInt, args=[src]))
        c_val = g.add(g.arena.alloc(Const, obj=42, type=int))
        k_ci = g.add(g.arena.alloc(ConstInt, value=7))
        k_box = g.add(g.arena.alloc(BoxInt, args=[k_ci]))
        # `StoreDictItem` is both mutated in place (BoxInt key unwrapped -> MUTATED_OP) and a BOX_UNBOX_BARRIER!
        sdi = g.add(g.arena.alloc(StoreDictItem, args=[d_obj, k_box, c_val]))
        rebox = g.add(g.arena.alloc(BoxInt, args=[u_int]))
        b.ops = [ta.cast(Op, o) for o in (src, d_obj, u_int, c_val, k_ci, k_box, sdi, rebox)]
        b.term = g.arena.alloc(Return, value=rebox, owned=True)

        FoldConstants().run(g)
        # `StoreDictItem` unwrapped `k_box` to `ConstInt(7)`, AND `rebox` must stay `BoxInt` (not `Dup(src)`).
        sdis = [o for o in b.ops if isinstance(o, StoreDictItem)]
        assert len(sdis) == 1 and isinstance(sdis[0].args[1], ConstInt)
        assert any(isinstance(o, BoxInt) and o.args[0] is u_int for o in b.ops)
        assert not any(isinstance(o, Dup) for o in b.ops)
    finally:
        g.dispose()


def test_scratch_thread_compilation_does_not_pin_globals() -> None:
    rb = RuleBuilder[None, int](name='scratch_ephemeral_test', pass_ctx=False)

    @rb.on()
    def _ci(op: ConstInt) -> int:
        return op.value + 1

    rs = rb.build()
    runner = ScratchRunner(name='paal-scratch-match-test')
    try:
        before_mods = set(sys.modules)
        before_cache = set(matching_runtime._MOD_CACHE)  # noqa: SLF001

        def _work() -> tuple[int | None, str]:
            m = compile_matcher(rs)
            return m.match_stateless(ConstInt(value=41)), m.fingerprint

        res, fp = runner.run(_work)
        assert res == 42
        assert fp not in matching_runtime._MOD_CACHE  # noqa: SLF001
        assert set(matching_runtime._MOD_CACHE) == before_cache  # noqa: SLF001
        assert not any('scratch_ephemeral_test' in k for k in set(sys.modules) - before_mods)
    finally:
        runner.retire()


def test_dispatch_exact_root_non_leaf_concrete_op() -> None:
    """`RuleBuilder.dispatch` on a concrete non-leaf base class (`Call`) must not shadow subclasses or emit fallback."""

    rb = RuleBuilder[None, str](name='non_leaf_dispatch_test', pass_ctx=False)
    rb.dispatch(Call, lambda _op: 'plain_call')
    rb.dispatch(CallKnown, lambda _op: 'known_call')
    rb.dispatch(CallBuiltin, lambda _op: 'builtin_call')
    m = compile_matcher(rb.build())

    assert Call in m.table
    assert CallKnown in m.table
    assert CallBuiltin in m.table
    assert m.fallback is None
    assert m.match_stateless(Call(instr=_DUMMY_INSTR)) == 'plain_call'
    assert m.match_stateless(CallKnown(instr=_DUMMY_INSTR, code_addr=1, state_addr=2, exact=True)) == 'known_call'
    assert m.match_stateless(CallBuiltin(instr=_DUMMY_INSTR, kind='len', func_addr=3)) == 'builtin_call'
    assert m.match_stateless(ConstInt(value=1)) is None
