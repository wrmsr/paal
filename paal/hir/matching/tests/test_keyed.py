# ruff: noqa: S101
"""
Tests for keyed root dispatch, C descriptor pregen bindings, guard hoisting, traits, negation, and infallible mode.
"""
import dataclasses as dc
import io
import types
import typing as ta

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
from .. import attr_pat
from .. import compile_matcher
from .. import has_trait_pat
from .. import in_pat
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
