# ruff: noqa: S101
"""
Tests for keyed root dispatch, C descriptor pregen bindings, guard hoisting, traits, negation, and infallible mode.
"""
import dataclasses as dc
import io
import random
import types
import typing as ta
import warnings

import pytest

from ....workers.threads import ScratchRunner
from ...ir.ops import BoxInt
from ...ir.ops import BuildList
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import IntBinary
from ...ir.ops import UnboxInt
from ...ir.traits import OpTraits
from ...ir.values import Value
from .. import IS_NONE
from .. import IS_NOT_NONE
from .. import AttrIsNot
from .. import AttrNotEq
from .. import AttrNotIn
from .. import HasTrait
from .. import PrebuiltLoader
from .. import RuleBuilder
from .. import and_pat
from .. import any_pat
from .. import attr_pat
from .. import compile_matcher
from .. import eq_pat
from .. import has_trait_pat
from .. import in_pat
from .. import is_pat
from .. import not_none_pat
from .. import not_pat
from .. import op_pat
from .. import var


##


@dc.dataclass(frozen=True, slots=True)
class _OpInfo:
    name: str


@dc.dataclass(frozen=True, slots=True)
class _Instr:
    opinfo: _OpInfo
    arg: int = 0


@dc.dataclass(frozen=True, slots=True)
class _CallSite:
    obj: ta.Any
    args: tuple[Value, ...] = ()
    kw: bool = False


# Top-level handlers for pregen roundtrip testing.


def _h_load_fast(ctx: list[str], instr: _Instr) -> None:
    ctx.append(f'lf:{instr.arg}')


def _h_store_fast(ctx: list[str], instr: _Instr) -> None:
    ctx.append(f'sf:{instr.arg}')


def _h_nop(ctx: list[str], instr: _Instr) -> None:
    ctx.append('nop')


def _h_fallback_instr(ctx: list[str], instr: _Instr) -> None:
    ctx.append(f'fb:{instr.opinfo.name}')


def _h_call_len_1(ctx: list[str], site: _CallSite, x: Value) -> str:
    ctx.append('len1')
    return f'len:{type(x).__name__}'


def _h_call_list_append(ctx: list[str], site: _CallSite) -> str:
    ctx.append('list.append')
    return 'append'


def _h_call_int_from_bytes(ctx: list[str], site: _CallSite) -> str:
    ctx.append('int.from_bytes')
    return 'from_bytes'


def _h_call_bytesio_read(ctx: list[str], site: _CallSite) -> str:
    ctx.append('BytesIO.read')
    return 'read'


def _h_call_object_new(ctx: list[str], site: _CallSite) -> str:
    ctx.append('object.__new__')
    return 'new'


def test_attr_path_keyed_dispatch_and_direct_passthrough() -> None:
    rb = RuleBuilder[list[str], None](
        name='instr_dispatch',
        dispatch_by=('opinfo', 'name'),
        infallible=True,
    )
    rb.on_key('LOAD_FAST', 'LOAD_FAST_CHECK')(_h_load_fast)
    rb.dispatch_key('STORE_FAST', _h_store_fast)
    rb.on_key('NOP')(_h_nop)
    rb.on_default(_h_fallback_instr)

    rs = rb.build()
    m = compile_matcher(rs)
    assert m.dispatch_by == ('opinfo', 'name')

    # Infallible rules with a fallback still skip `if _r is not None:` and dispatch directly!
    pregen_src = m.render_pregen_module()
    assert "DISPATCH_BY: ta.Any = ('opinfo', 'name')" in pregen_src
    assert "'LOAD_FAST': _h__h_load_fast" in pregen_src
    assert "'LOAD_FAST_CHECK': _h__h_load_fast" in pregen_src
    assert "'STORE_FAST': _h__h_store_fast" in pregen_src

    ns: dict[str, ta.Any] = {}
    exec(compile(pregen_src, '<pregen-instr>', 'exec'), ns)  # noqa: S102
    assert ns['FINGERPRINT'] == m.fingerprint

    log: list[str] = []
    m.match(log, _Instr(_OpInfo('LOAD_FAST'), arg=1))
    m.match(log, _Instr(_OpInfo('LOAD_FAST_CHECK'), arg=2))
    m.match(log, _Instr(_OpInfo('STORE_FAST'), arg=3))
    m.match(log, _Instr(_OpInfo('NOP')))
    m.match(log, _Instr(_OpInfo('UNKNOWN_OP')))
    assert log == ['lf:1', 'lf:2', 'sf:3', 'nop', 'fb:UNKNOWN_OP']

    # Direct table lookup via match_key.
    log2: list[str] = []
    m.match_key(log2, 'LOAD_FAST', _Instr(_OpInfo('LOAD_FAST'), arg=9))
    assert log2 == ['lf:9']


def test_callable_and_descriptor_keyed_dispatch_pregen_roundtrip() -> None:
    rb = RuleBuilder[list[str], str](name='builtin_dispatch', dispatch_by='obj')
    rb.on_key(len)(_h_call_len_1)
    rb.on_key(list.append)(_h_call_list_append)
    rb.on_key(int.from_bytes)(_h_call_int_from_bytes)
    rb.on_key(io.BytesIO.read)(_h_call_bytesio_read)
    rb.on_key(object.__new__)(_h_call_object_new)

    rs = rb.build()
    m = compile_matcher(rs)
    pregen_src = m.render_pregen_module()

    mod = types.ModuleType('paal.hir.matching._test_pregen_callables')
    exec(compile(pregen_src, '<pregen-callables>', 'exec'), mod.__dict__)  # noqa: S102
    assert mod.__dict__['FINGERPRINT'] == m.fingerprint

    class _Loader(PrebuiltLoader):
        def try_load(self, name: str, fingerprint: str) -> types.ModuleType | None:
            return mod

    m_pre = compile_matcher(rs, prebuilt=_Loader())
    assert m_pre.prebuilt is True

    log: list[str] = []
    ci = ConstInt(value=1)
    assert m_pre.match(log, _CallSite(len, (ci,))) == 'len:ConstInt'
    assert m_pre.match(log, _CallSite(len, ())) is None  # wrong arity
    assert m_pre.match(log, _CallSite(list.append)) == 'append'
    assert m_pre.match(log, _CallSite(int.from_bytes)) == 'from_bytes'
    assert m_pre.match(log, _CallSite(io.BytesIO.read)) == 'read'
    assert m_pre.match(log, _CallSite(object.__new__)) == 'new'
    assert m_pre.match(log, _CallSite(abs)) is None
    assert log == ['len1', 'list.append', 'int.from_bytes', 'BytesIO.read', 'object.__new__']


def test_value_keyed_dispatch() -> None:
    rb = RuleBuilder[None, str](name='val_dispatch', pass_ctx=False, dispatch_by='value', infallible=True)

    @rb.on_key('+', '-')
    def _addsub(op: str) -> str:
        return f'addsub:{op}'

    @rb.on_key('*')
    def _mul(op: str) -> str:
        return 'mul'

    m = compile_matcher(rb.build())
    assert m.match_stateless('+') == 'addsub:+'
    assert m.match_stateless('-') == 'addsub:-'
    assert m.match_stateless('*') == 'mul'
    assert m.match_stateless('/') is None


def test_unanimous_guard_hoisting_and_frozenset_in() -> None:
    rb = RuleBuilder[None, str](name='hoist_test', pass_ctx=False)

    @rb.on()
    def _r1(op: UnboxInt, a: BoxInt) -> str:
        return 'box'

    @rb.on()
    def _r2(op: UnboxInt, a: Const) -> str:
        return 'const'

    # Both rules share `maybe_null is False` via attrs.
    rb2 = RuleBuilder[None, str](name='hoist_guard', pass_ctx=False)

    @rb2.on(attrs={'maybe_null': False})
    def _u1(op: UnboxInt, a: BoxInt) -> str:
        return 'box'

    @rb2.on(attrs={'maybe_null': False})
    def _u2(op: UnboxInt, a: Const) -> str:
        return 'const'

    m2 = compile_matcher(rb2.build())
    src = m2.source.module_source
    assert src.count('op.maybe_null') == 1

    # > 4 literal InPat uses set literal (compiled to frozenset by CPython).
    rb3 = RuleBuilder[None, str](name='in_set', pass_ctx=False)

    @rb3.match(op_pat(IntBinary, attrs={'op': in_pat('add', 'sub', 'mul', 'and', 'or', 'xor')}))
    def _arith(op: IntBinary) -> str:
        return op.op

    m3 = compile_matcher(rb3.build())
    assert "{'add', 'sub', 'mul', 'and', 'or', 'xor'}" in m3.source.module_source
    c1 = ConstInt(value=1)
    assert m3.match_stateless(IntBinary(op='xor', args=[c1, c1])) == 'xor'
    assert m3.match_stateless(IntBinary(op='floordiv', args=[c1, c1])) is None


def test_traits_negation_and_none_markers() -> None:
    rb = RuleBuilder[None, str](name='extra_pats', pass_ctx=False)

    @rb.on()
    def _never_none_arg(
            op: BoxInt,
            x: ta.Annotated[Value, HasTrait(OpTraits.DEAD_PURE)],
    ) -> str:
        return f'pure:{type(x).__name__}'

    @rb.on()
    def _not_eq_op(
            op: ta.Annotated[IntBinary, AttrNotEq('op', 'div'), AttrNotIn('op', ('mod', 'pow'))],
    ) -> str:
        return f'bin:{op.op}'

    @rb.on()
    def _const_not_none(
            op: ta.Annotated[Const, AttrIsNot('obj', None)],
    ) -> str:
        return f'non_none:{op.obj}'

    @rb.match(attr_pat('obj', IS_NONE if False else not_pat(None)))
    def _unused_placeholder() -> str:
        return ''

    rb_clean = rb.build().without_name('_unused_placeholder')
    m = compile_matcher(rb_clean)

    ci = ConstInt(value=5)
    assert m.match_stateless(BoxInt(args=[ci])) == 'pure:ConstInt'
    assert m.match_stateless(BoxInt(args=[BuildList(args=[], owned=())])) is None
    assert m.match_stateless(IntBinary(op='add', args=[ci, ci])) == 'bin:add'
    assert m.match_stateless(IntBinary(op='div', args=[ci, ci])) is None
    assert m.match_stateless(IntBinary(op='pow', args=[ci, ci])) is None
    assert m.match_stateless(Const(obj=42, type=int)) == 'non_none:42'
    assert m.match_stateless(Const(obj=None, type=type(None))) is None

    # Test IS_NONE / IS_NOT_NONE / has_trait_pat / not_none_pat directly.
    x = var('x', object)
    rb_direct = RuleBuilder[None, str](name='direct_pats', pass_ctx=False)
    rb_direct.add(has_trait_pat(OpTraits.FRESH_OWNED | OpTraits.NEVER_NONE, bind=x), lambda x: f'fo:{type(x).__name__}')
    m_d = compile_matcher(rb_direct.build())
    assert m_d.match_stateless(BuildList(args=[], owned=())) == 'fo:BuildList'
    assert m_d.match_stateless(ConstInt(value=1)) is None

    rb_none = RuleBuilder[None, str](name='none_pats', pass_ctx=False)

    @rb_none.on()
    def _is_none_val(op: ta.Annotated[Const, AttrIsNot('type', None)]) -> str | None:
        return None

    @rb_none.match(op_pat(Const, attrs={'obj': not_none_pat(bind=x)}))
    def _nn(x: ta.Any) -> str:
        return f'nn:{x}'

    rb_markers = RuleBuilder[None, str](name='markers', pass_ctx=False)

    @rb_markers.on()
    def _m_none(op: ta.Annotated[Const, IS_NONE]) -> str:
        return 'none'

    @rb_markers.on()
    def _m_not_none(op: ta.Annotated[Const, IS_NOT_NONE]) -> str:
        return 'not_none'

    assert compile_matcher(rb_none.build()).match_stateless(Const(obj='ok', type=str)) == 'nn:ok'
    assert compile_matcher(rb_none.build()).match_stateless(Const(obj=None, type=type(None))) is None
    assert compile_matcher(rb_markers.build()).match_stateless(Const(obj=1, type=int)) == 'not_none'


def test_keyed_dispatch_scratch_thread_safety_and_errors() -> None:
    rb = RuleBuilder[None, str](name='scratch_keyed', pass_ctx=False, dispatch_by='kind', infallible=True)

    @rb.on_key('a')
    def _a(op: ta.Any) -> str:
        return 'A'

    rs = rb.build()
    runner = ScratchRunner(name='paal-scratch-keyed-test')
    try:
        res = runner.run(lambda: compile_matcher(rs).match_key_stateless('a', object()))
        assert res == 'A'
    finally:
        runner.retire()

    # Mismatched dispatch_by fails closed.
    rb_type = RuleBuilder[None, str](name='t', pass_ctx=False)
    with pytest.raises(ValueError, match='mismatched dispatch_by'):
        _ = rs + rb_type.build()

    # Bool / int collision in keyed dispatch fails closed.
    rb_col = RuleBuilder[None, str](name='col', pass_ctx=False, dispatch_by='value')

    @rb_col.on_key(True)
    def _t(v: ta.Any) -> str:
        return 't'

    @rb_col.on_key(1)
    def _one(v: ta.Any) -> str:
        return 'one'

    with pytest.raises(ValueError, match='colliding bool and int'):
        compile_matcher(rb_col.build())


@dc.dataclass(frozen=True, slots=True)
class _Box:
    a: object
    b: object


class _EvilListMeta(type):
    def __hash__(cls) -> int:
        return hash(list)

    def __eq__(cls, other: object) -> bool:
        return other is list or other is cls


class _EvilList(metaclass=_EvilListMeta):
    pass


class _EvilFromBytesMeta(type):
    def __hash__(cls) -> int:
        return hash(int.from_bytes)

    def __eq__(cls, other: object) -> bool:
        return other == int.from_bytes or other is cls


class _EvilFromBytes(metaclass=_EvilFromBytesMeta):
    pass


class _UnhashMeta(type):
    __hash__ = None  # type: ignore[assignment]


class _UnhashCls(metaclass=_UnhashMeta):
    pass


def test_keyed_identity_dispatch_switch_and_unhashable_keys() -> None:
    t1 = (1, 2, 3)
    t2 = tuple(range(1, 4))
    t3 = tuple(range(1, 4))
    assert t1 is not t2 and t2 is not t3 and t1 == t2 == t3

    with warnings.catch_warnings():
        warnings.simplefilter('error', SyntaxWarning)

        # 1. Identity keyed dispatch: `is_pat(True)` rejects `1`/`1.0`; distinct equal tuples stay distinct.
        rb = RuleBuilder[None, str](name='id_keyed', pass_ctx=False, dispatch_by='a')
        rb.match(attr_pat('a', is_pat(True)))(lambda op: 'is_true')
        rb.match(attr_pat('a', is_pat(t1)))(lambda op: 'is_t1')
        rb.match(attr_pat('a', is_pat(t2)))(lambda op: 'is_t2')
        rb.match(any_pat())(lambda op: 'fb')
        m = compile_matcher(rb.build())
        assert m.match_stateless(_Box(True, 0)) == 'is_true'
        assert m.match_stateless(_Box(1, 0)) == 'fb'
        assert m.match_stateless(_Box(1.0, 0)) == 'fb'
        assert m.match_stateless(_Box(t1, 0)) == 'is_t1'
        assert m.match_stateless(_Box(t2, 0)) == 'is_t2'
        assert m.match_stateless(_Box(t3, 0)) == 'fb'
        assert m.match_stateless(_Box([1, 2], 0)) == 'fb'
        assert m.match_stateless(_Box(_UnhashCls, 0)) == 'fb'
        assert m.dispatch_for([1, 2]) is None

        # 2. Multi-key `on_key(list, dict, set)` and bound C classmethod `on_key(int.from_bytes)` reject spoofing.
        rb2 = RuleBuilder[None, str](name='ctor_keyed', pass_ctx=False, dispatch_by='a')

        @rb2.on_key(list, dict, set)
        def _h_c(op: _Box) -> str:
            return f'ctor:{op.a.__name__}'  # type: ignore[attr-defined]

        @rb2.on_key(int.from_bytes)
        def _h_fb(op: _Box) -> str:
            return 'from_bytes'

        m2 = compile_matcher(rb2.build())
        assert m2.match_stateless(_Box(list, 0)) == 'ctor:list'
        assert m2.match_stateless(_Box(dict, 0)) == 'ctor:dict'
        assert m2.match_stateless(_Box(_EvilList, 0)) is None
        assert m2.match_stateless(_Box(_UnhashCls, 0)) is None
        assert m2.match_stateless(_Box(int.from_bytes, 0)) == 'from_bytes'
        assert m2.match_stateless(_Box(_EvilFromBytes, 0)) is None

        # 3. `SwitchNode` `val_is` distinguishes `True` vs `1` and distinct equal tuples without collapsing.
        rb3 = RuleBuilder[None, str](name='sw_is', pass_ctx=False)
        rb3.match(op_pat(_Box, attrs={'a': is_pat(True), 'b': eq_pat(1)}))(lambda op: 'true_1')
        rb3.match(op_pat(_Box, attrs={'a': is_pat(1), 'b': eq_pat(2)}))(lambda op: 'int1_2')
        rb3.match(op_pat(_Box, attrs={'a': is_pat(t1), 'b': eq_pat(1)}))(lambda op: 't1_1')
        rb3.match(op_pat(_Box, attrs={'a': is_pat(t2), 'b': eq_pat(1)}))(lambda op: 't2_1')
        m3 = compile_matcher(rb3.build())
        assert m3.match_stateless(_Box(True, 1)) == 'true_1'
        assert m3.match_stateless(_Box(1, 1)) is None
        assert m3.match_stateless(_Box(1, 2)) == 'int1_2'
        assert m3.match_stateless(_Box(True, 2)) is None
        assert m3.match_stateless(_Box(t1, 1)) == 't1_1'
        assert m3.match_stateless(_Box(t2, 1)) == 't2_1'
        assert m3.match_stateless(_Box(t3, 1)) is None

        # 4. `SwitchNode` `val_eq` with fallible rule on `1` falls through to `1.0` and `True`.
        rb4 = RuleBuilder[None, str](name='sw_eq_fall', pass_ctx=False)
        rb4.match(op_pat(_Box, attrs={'a': eq_pat(1)}))(lambda op: 'r1' if op.b == 10 else None)
        rb4.match(op_pat(_Box, attrs={'a': eq_pat(1.0)}))(lambda op: 'r1f' if op.b == 20 else None)
        rb4.match(op_pat(_Box, attrs={'a': eq_pat(True)}))(lambda op: 'rT')
        rb4.match(op_pat(_Box, attrs={'a': eq_pat(2)}))(lambda op: 'r2')
        m4 = compile_matcher(rb4.build())
        assert m4.match_stateless(_Box(1, 10)) == 'r1'
        assert m4.match_stateless(_Box(1, 20)) == 'r1f'
        assert m4.match_stateless(_Box(1, 30)) == 'rT'
        assert m4.match_stateless(_Box(1.0, 20)) == 'r1f'
        assert m4.match_stateless(_Box(True, 30)) == 'rT'
        assert m4.match_stateless(_Box(2, 0)) == 'r2'

        # 5. Unhashable rule keys in a keyed ruleset work via fallback without crashing compile.
        lst_obj = [1, 2]
        rb5 = RuleBuilder[None, str](name='unhash_rule', pass_ctx=False, dispatch_by='a')
        rb5.match(attr_pat('a', is_pat(lst_obj)))(lambda op: 'exact_list')
        rb5.match(attr_pat('a', eq_pat([1, 2])))(lambda op: 'eq_list')
        rb5.match(attr_pat('a', eq_pat('ok')))(lambda op: 'ok')
        m5 = compile_matcher(rb5.build())
        assert m5.match_stateless(_Box(lst_obj, 0)) == 'exact_list'
        assert m5.match_stateless(_Box([1, 2], 0)) == 'eq_list'
        assert m5.match_stateless(_Box([3], 0)) is None
        assert m5.match_stateless(_Box('ok', 0)) == 'ok'


def test_decision_tree_randomized_differential_fuzz() -> None:
    """Differential fuzz compiled Maranget decision trees against a linear reference interpreter."""

    rng = random.Random(60601)
    t_a, t_b = (7, 8), tuple(range(7, 9))
    vals: list[object] = [
        True, False, 0, 1, 2, 0.0, 1.0, 'x', 'y', None, t_a, t_b, list, dict, _EvilList, _UnhashCls, [1, 2],
    ]

    def _eval_atom(val: object, kind: str, target: object) -> bool:
        if kind == 'is':
            return val is target
        if kind == 'eq':
            return val == target
        return True

    def _mk_val_h(r_i: int, fb: object) -> ta.Callable[[ta.Any], str | None]:
        return lambda op: f'r{r_i}' if (fb is None or op == fb) else None

    def _mk_box_h(r_i: int, fb: object) -> ta.Callable[[ta.Any], str | None]:
        return lambda op: f'r{r_i}' if (fb is None or op.b == fb) else None

    def _mk_val_pred(k: str, t: object) -> ta.Callable[[ta.Any], bool]:
        return lambda op: _eval_atom(op, k, t)

    def _mk_box_pred(k1: str, v1: object, k2: str, v2: object) -> ta.Callable[[ta.Any], bool]:
        return lambda op: _eval_atom(op.a, k1, v1) and _eval_atom(op.b, k2, v2)

    with warnings.catch_warnings():
        warnings.simplefilter('error', SyntaxWarning)
        for seed in range(60):
            db: ta.Any = rng.choice(('type', 'a', 'value'))
            rb_f = RuleBuilder[None, str](name=f'fuzz_{seed}', pass_ctx=False, dispatch_by=db)
            ref_rules: list[tuple[int, int, ta.Callable[[ta.Any], bool], ta.Callable[[ta.Any], str | None]]] = []
            used_bi: set[tuple[str, int]] = set()
            for ri in range(rng.randint(2, 8)):
                prio = rng.randint(-2, 3)
                fall_b = rng.choice((None, 0, 1, 'x'))
                if db == 'value':
                    kind = rng.choice(('is', 'eq', 'any'))
                    target = rng.choice(vals)
                    if kind != 'any' and isinstance(target, (bool, int)):
                        iv = int(target)
                        if ('b', iv) in used_bi and type(target) is int:
                            continue
                        if ('i', iv) in used_bi and type(target) is bool:
                            continue
                        used_bi.add(('b' if type(target) is bool else 'i', iv))
                    pat: ta.Any = any_pat() if kind == 'any' else (is_pat(target) if kind == 'is' else eq_pat(target))
                    h_fn = _mk_val_h(ri, fall_b)
                    rb_f.match(pat, priority=prio)(h_fn)
                    ref_rules.append((prio, ri, _mk_val_pred(kind, target), h_fn))
                else:
                    ka = rng.choice(('is', 'eq', 'any'))
                    ta_v = rng.choice(vals)
                    kb = rng.choice(('is', 'eq', 'any'))
                    tb_v = rng.choice(vals)
                    if db == 'a' and ka != 'any' and isinstance(ta_v, (bool, int)):
                        iv = int(ta_v)
                        if ('b', iv) in used_bi and type(ta_v) is int:
                            continue
                        if ('i', iv) in used_bi and type(ta_v) is bool:
                            continue
                        used_bi.add(('b' if type(ta_v) is bool else 'i', iv))
                    pa = any_pat() if ka == 'any' else (is_pat(ta_v) if ka == 'is' else eq_pat(ta_v))
                    pb = any_pat() if kb == 'any' else (is_pat(tb_v) if kb == 'is' else eq_pat(tb_v))
                    pat = (
                        and_pat(attr_pat('a', pa), attr_pat('b', pb))
                        if db == 'a' else
                        op_pat(_Box, attrs={'a': pa, 'b': pb})
                    )
                    h_fn2 = _mk_box_h(ri, fall_b)
                    rb_f.match(pat, priority=prio)(h_fn2)
                    ref_rules.append((prio, ri, _mk_box_pred(ka, ta_v, kb, tb_v), h_fn2))
            try:
                cm = compile_matcher(rb_f.build())
            except ValueError as e:
                if 'colliding bool and int' in str(e):
                    continue
                raise
            ordered_ref = sorted(ref_rules, key=lambda x: (-x[0], x[1]))
            for _ in range(120):
                inp: ta.Any = rng.choice(vals) if db == 'value' else _Box(rng.choice(vals), rng.choice(vals))
                got = cm.match_stateless(inp)
                want: str | None = None
                for _, _, pred_fn, h_call in ordered_ref:
                    if pred_fn(inp):
                        res = h_call(inp)
                        if res is not None:
                            want = res
                            break
                assert got == want, f'seed={seed} db={db} inp={inp!r}: got={got!r} want={want!r}'
