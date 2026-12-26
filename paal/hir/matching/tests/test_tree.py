# ruff: noqa: S101
"""Tests for Maranget decision-tree compilation, factoring, priority preservation, and deterministic fingerprints."""
import typing as ta

from ...ir.ops import BoxInt
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstInt
from ...ir.ops import IntBinary
from ...ir.ops import Op
from ...ir.ops import UnboxInt
from ...ir.values import Value
from ...lowering.corerules import default_core_lower_matcher
from ...passes.escape.pea.steprules import default_pea_step_matcher
from ...passes.foldrules import default_fold_rules
from ...passes.rangerules import default_range_matcher
from .. import STRIP_DUP
from .. import AttrEq
from .. import DecisionNode
from .. import GuardNode
from .. import RuleBuilder
from .. import SwitchNode
from .. import ValEq
from .. import compile_matcher
from .. import compile_ruleset
from .. import generate_source


##


def _walk_nodes(node: DecisionNode) -> list[DecisionNode]:
    out: list[DecisionNode] = [node]
    if isinstance(node, GuardNode):
        out.extend(_walk_nodes(node.body))
        out.extend(_walk_nodes(node.fallthrough))
    elif isinstance(node, SwitchNode):
        for br in node.branches:
            out.extend(_walk_nodes(br.body))
        out.extend(_walk_nodes(node.fallthrough))
    return out


def test_switch_factoring_on_shared_discriminators() -> None:
    rb = RuleBuilder[None, str](name='switch_demo', pass_ctx=False)

    @rb.on()
    def _add(op: ta.Annotated[IntBinary, AttrEq('op', 'add')], a: Value, b: ta.Annotated[ConstInt, ValEq(0)]) -> str:
        return 'add0'

    @rb.on()
    def _sub(op: ta.Annotated[IntBinary, AttrEq('op', 'sub')], a: Value, b: ta.Annotated[ConstInt, ValEq(0)]) -> str:
        return 'sub0'

    @rb.on()
    def _mul(op: ta.Annotated[IntBinary, AttrEq('op', 'mul')], a: Value, b: ta.Annotated[ConstInt, ValEq(1)]) -> str:
        return 'mul1'

    tree = compile_ruleset(rb.build())
    root_map = dict(tree.root_trees)
    assert IntBinary in root_map

    nodes = _walk_nodes(root_map[IntBinary])
    switches = [n for n in nodes if isinstance(n, SwitchNode) and n.kind == 'val_eq']
    assert len(switches) >= 1
    assert {br.key for br in switches[0].branches} == {'add', 'sub', 'mul'}


def test_type_switch_and_strip_dup_hoisting() -> None:
    rb = RuleBuilder[None, str](name='type_switch', pass_ctx=False)

    @rb.on()
    def _box(op: UnboxInt, src: ta.Annotated[BoxInt, STRIP_DUP]) -> str:
        return 'box'

    @rb.on()
    def _const(op: UnboxInt, src: ta.Annotated[Const, STRIP_DUP]) -> str:
        return 'const'

    rs = rb.build()
    tree = compile_ruleset(rs)
    src = generate_source(tree)

    root_map = dict(tree.root_trees)
    nodes = _walk_nodes(root_map[UnboxInt])
    type_switches = [n for n in nodes if isinstance(n, SwitchNode) and n.kind == 'type_is']
    assert len(type_switches) == 1
    assert {br.key for br in type_switches[0].branches} == {BoxInt, Const}

    # Verify STRIP_DUP identity_unless_type fast-path appears in generated Python source.
    assert 'if type(' in src.module_source


def test_wildcard_and_exact_priority_order_preserved() -> None:
    rb = RuleBuilder[None, str](name='prio_mix', pass_ctx=False)

    @rb.on(priority=20)
    def _high_wild(op: Op) -> str | None:
        if isinstance(op, ConstInt) and op.value == 99:
            return 'wild99'
        return None

    @rb.on(priority=10)
    def _mid_exact(op: ConstInt) -> str | None:
        if op.value == 50:
            return None
        return f'exact:{op.value}'

    @rb.on(priority=0)
    def _low_wild(op: Op) -> str:
        return f'low:{type(op).__name__}'

    m = compile_matcher(rb.build())

    # Priority 20 wildcard fires before priority 10 exact rule!
    assert m.match_stateless(ConstInt(value=99)) == 'wild99'
    # Priority 20 returns None -> falls through to priority 10 exact rule!
    assert m.match_stateless(ConstInt(value=42)) == 'exact:42'
    # Priority 10 returns None -> falls through to priority 0 wildcard rule!
    assert m.match_stateless(ConstInt(value=50)) == 'low:ConstInt'
    # Non-ConstInt goes to fallback wildcard!
    assert m.match_stateless(ConstBool(value=True)) == 'low:ConstBool'


def test_deterministic_fingerprint_and_direct_passthrough() -> None:
    rs1 = default_fold_rules()
    rs2 = default_fold_rules()
    m1 = compile_matcher(rs1)
    m2 = compile_matcher(rs2)
    assert m1.fingerprint == m2.fingerprint
    assert m1.source.module_source == m2.source.module_source

    # Mutating the ruleset changes the fingerprint.
    m3 = compile_matcher(rs1.without_group('guard'))
    assert m3.fingerprint != m1.fingerprint

    # Direct passthrough optimization: 61/61 core lower rules, 54/54 PEA step rules, and >=24/28 range rules emit
    # zero wrapper functions.
    ml = default_core_lower_matcher()
    assert len(ml.source.root_specs) == 61
    assert all(s.direct_sym is not None for s in ml.source.root_specs)

    mp = default_pea_step_matcher()
    assert len(mp.source.root_specs) == 54
    assert all(s.direct_sym is not None for s in mp.source.root_specs)

    mr = default_range_matcher()
    direct_range = sum(1 for s in mr.source.root_specs if s.direct_sym is not None)
    assert direct_range >= 24
