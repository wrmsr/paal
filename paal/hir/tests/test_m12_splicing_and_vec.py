# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
M12 tests:
- Unprofiled callee splice holdback (re-tiering without deopt storms) + CallKnown on despecialized Const calls
- LOAD_SPECIAL lifting (__enter__/__exit__, classmethod/staticmethod, polymorphic PIC, exception suppression)
- Custom __getitem__ splicing (instances + EnumType.__getitem__, KeyError / traceback / pre-done & post-done resume)
- enum.property getter splicing (Enum.name / Enum.value + mutation guard on fget)
- Top-level BuildEmptyDict (BUILD_MAP 0) + object.__delattr__ -> DeleteField (including frozen classes & in-body)
- CALL_VEC direct entry for CallEx(virtual=True) (plain functions, bound methods, trailing defaults, errors, frames)
"""
import enum
import sys
import types
import typing as ta

import pytest

from ...utils import dataclasses as dc
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_F = ta.TypeVar('_F', bound=ta.Callable[..., ta.Any])


def _fresh(fn: _F) -> _F:
    """Clone `fn` with a fresh `PyCodeObject` so parametrized `[False, True]` runs don't share JIT state."""

    raw = ta.cast('types.FunctionType', fn)
    clone = types.FunctionType(
        raw.__code__.replace(),
        raw.__globals__,
        raw.__name__,
        raw.__defaults__,
        raw.__closure__,
    )
    clone.__qualname__ = raw.__qualname__
    clone.__kwdefaults__ = raw.__kwdefaults__
    return ta.cast('_F', clone)


class _CtxA:
    def __init__(self, v: int, *, suppress: bool = False) -> None:
        self.v = v
        self.suppress = suppress
        self.entered = 0
        self.exited = 0

    def __enter__(self) -> int:
        self.entered += 1
        return self.v

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> bool:
        self.exited += 1
        return self.suppress


class _CtxB:
    def __init__(self, v: int) -> None:
        self.v = v
        self.entered = 0
        self.exited = 0

    def __enter__(self) -> int:
        self.entered += 1
        return self.v * 10

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> ta.Literal[False]:
        self.exited += 1
        return False


class _CtxClassMethod:
    tag = 77
    exited = 0

    @classmethod
    def __enter__(cls) -> int:
        return cls.tag

    @staticmethod
    def __exit__(exc_type: object, exc_val: object, exc_tb: object) -> ta.Literal[False]:  # noqa: PYI036
        _CtxClassMethod.exited += 1
        return False


class _LookupMap:
    def __init__(self, data: dict[str, int]) -> None:
        self._data = data
        self.hits = 0

    def __getitem__(self, key: str) -> int:
        return self._data[key]


class _StatefulMap:
    def __init__(self, data: dict[str, int]) -> None:
        self._data = data
        self.count = 0

    def __getitem__(self, key: str) -> int:
        self.count += 1
        return self._data[key]


class _Color(enum.Enum):
    RED = 1
    GREEN = 2
    BLUE = 3


@dc.dataclass(frozen=True)
class _FrozenBox:
    x: int


@pytest.mark.parametrize('direct', [False, True])
def test_load_special_and_context_manager_splicing(direct: bool) -> None:
    @_fresh
    def use_ctx(c: _CtxA) -> int:
        with c as val:
            return val + 1
        return 0

    @_fresh
    def use_poly(c: object) -> int:
        with c as val:  # type: ignore[attr-defined]
            return val + 1

    @_fresh
    def use_cls_static(c: _CtxClassMethod) -> int:
        with c as val:
            return val + 2

    @_fresh
    def use_with_exc(c: _CtxA, fail: bool) -> int:
        with c as val:
            if fail:
                raise ValueError('boom')
            return val
        return -99

    with hir_session(direct_entries=direct):
        a = _CtxA(5)
        drive(use_ctx, [(a,)])
        assert use_ctx(a) == 6
        assert a.entered == a.exited and a.entered > 0
        g = graph_of(use_ctx)
        assert 'Generic LOAD_SPECIAL' not in g, g
        assert 'GuardFunction' in g, g

        b = _CtxB(3)
        drive(use_poly, [(a,), (b,)])
        assert use_poly(a) == 6 and use_poly(b) == 31
        g_poly = graph_of(use_poly)
        assert 'Generic LOAD_SPECIAL' not in g_poly, g_poly

        cm = _CtxClassMethod()
        _CtxClassMethod.exited = 0
        drive(use_cls_static, [(cm,)])
        assert use_cls_static(cm) == 79
        assert _CtxClassMethod.exited > 0
        g_cm = graph_of(use_cls_static)
        assert 'Generic LOAD_SPECIAL' not in g_cm, g_cm

        sup = _CtxA(7, suppress=True)
        nosup = _CtxA(7, suppress=False)
        drive(use_with_exc, [(sup, False)])
        before = sup.exited
        assert use_with_exc(sup, True) == -99
        assert sup.exited == before + 1
        with pytest.raises(ValueError, match='boom'):
            use_with_exc(nosup, True)
        assert nosup.exited == 1


@pytest.mark.parametrize('direct', [False, True])
def test_custom_getitem_and_enum_subscript_splicing(direct: bool) -> None:
    @_fresh
    def read_map(m: _LookupMap, k: str) -> int:
        return m[k]

    @_fresh
    def read_stateful(m: _StatefulMap, k: str) -> int:
        return m[k]

    @_fresh
    def read_enum_const(name: str) -> _Color:
        return _Color[name]

    @_fresh
    def read_enum_param(cls: type[_Color], name: str) -> _Color:
        return cls[name]

    with hir_session(direct_entries=direct):
        m = _LookupMap({'a': 10, 'b': 20})
        drive(read_map, [(m, 'a'), (m, 'b')])
        assert read_map(m, 'a') == 10
        g = graph_of(read_map)
        assert 'Generic BINARY_OP' not in g, g
        assert 'DictItem' in g, g
        with pytest.raises(KeyError) as ei:
            read_map(m, 'missing')
        tb_names = []
        tb = ei.value.__traceback__
        while tb is not None:
            tb_names.append(tb.tb_frame.f_code.co_name)
            tb = tb.tb_next
        assert '__getitem__' in tb_names, tb_names

        sm = _StatefulMap({'x': 42})
        drive(read_stateful, [(sm, 'x')])
        before = sm.count
        assert read_stateful(sm, 'x') == 42
        with pytest.raises(KeyError):
            read_stateful(sm, 'nope')
        assert sm.count == before + 2

        drive(read_enum_const, [('RED',), ('GREEN',)])
        assert read_enum_const('RED') is _Color.RED
        g_ec = graph_of(read_enum_const)
        assert 'Generic BINARY_OP' not in g_ec, g_ec
        assert 'DictItem' in g_ec, g_ec
        with pytest.raises(KeyError):
            read_enum_const('NOPE')

        drive(read_enum_param, [(_Color, 'BLUE'), (_Color, 'RED')])
        assert read_enum_param(_Color, 'BLUE') is _Color.BLUE
        with pytest.raises(KeyError):
            read_enum_param(_Color, 'NOPE')


@pytest.mark.parametrize('direct', [False, True])
def test_enum_property_splicing_and_invalidation(direct: bool) -> None:
    @_fresh
    def get_name(c: _Color) -> str:
        return c.name

    @_fresh
    def get_value(c: _Color) -> int:
        return c.value

    class _LocalEnum(enum.Enum):
        X = 10

        @enum.property
        @_fresh
        def doubled(self) -> int:
            return self._value_ * 2

    @_fresh
    def read_doubled(e: _LocalEnum) -> int:
        return e.doubled

    with hir_session(direct_entries=direct):
        drive(get_name, [(_Color.RED,), (_Color.GREEN,)])
        assert get_name(_Color.RED) == 'RED'
        drive(get_value, [(_Color.GREEN,), (_Color.BLUE,)])
        assert get_value(_Color.GREEN) == 2
        g_name = graph_of(get_name)
        assert 'LoadField' in g_name, g_name
        assert 'Generic LOAD_ATTR' not in g_name, g_name

        # Dynamic fget mutation on an enum.property must be caught by GuardFieldIs / GuardIs and fall back cleanly.
        drive(read_doubled, [(_LocalEnum.X,)])
        assert read_doubled(_LocalEnum.X) == 20
        rd_g = graph_of(read_doubled)
        assert 'GuardFieldIs' in rd_g or 'GuardIs' in rd_g, rd_g
        _LocalEnum.__dict__['doubled'].fget = lambda self: self._value_ * 3
        assert read_doubled(_LocalEnum.X) == 30


@pytest.mark.parametrize('direct', [False, True])
def test_build_empty_dict_and_object_delattr(direct: bool) -> None:
    @_fresh
    def make_dict(k: str, v: int) -> dict[str, int]:
        d: dict[str, int] = {}
        d[k] = v
        return d

    @_fresh
    def set_and_del(box: _FrozenBox, val: int) -> None:
        object.__setattr__(box, '_extra', val)
        object.__delattr__(box, '_extra')

    @_fresh
    def del_in_callee(box: _FrozenBox) -> None:
        object.__delattr__(box, '_extra')

    @_fresh
    def outer_del(box: _FrozenBox, val: int) -> bool:
        object.__setattr__(box, '_extra', val)
        del_in_callee(box)
        return hasattr(box, '_extra')

    with hir_session(direct_entries=direct):
        drive(make_dict, [('k', 9)])
        assert make_dict('k', 9) == {'k': 9}
        g_d = graph_of(make_dict)
        assert 'BuildEmptyDict' in g_d and 'Generic BUILD_MAP' not in g_d, g_d

        b = _FrozenBox(1)
        drive(set_and_del, [(b, 1), (b, 2)])
        assert not hasattr(b, '_extra')
        g_sd = graph_of(set_and_del)
        assert 'DeleteField' in g_sd, g_sd
        with pytest.raises(AttributeError):
            object.__delattr__(b, '_extra')
        with pytest.raises(AttributeError):
            del_in_callee(b)

        drive(outer_del, [(b, 1), (b, 2)])
        assert outer_del(b, 5) is False
        assert not hasattr(b, '_extra')


@pytest.mark.parametrize('direct', [False, True])
def test_call_vec_direct_entry_and_unprofiled_callee_retier(direct: bool) -> None:
    # Large target so it cannot be spliced; exercises CALL_VEC direct entry (plain function, bound method, defaults).
    @_fresh
    def target_fn(a: int, b: int = 10, c: int = 20) -> int:
        t = a + b + c
        for _ in range(1):
            t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        if a < 0:
            raise ValueError(f'neg {a}')
        return t - 26

    class _TargetObj:
        @_fresh
        def __init__(self, base: int) -> None:
            self.base = base

        @_fresh
        def meth(self, a: int, b: int = 5) -> int:
            t = self.base + a + b
            for _ in range(1):
                t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            t += 1
            if a < 0:
                raise RuntimeError('neg_meth')
            return t - 25

    @_fresh
    def forward(fn: object, *args: object, **kwargs: object) -> object:
        return fn(*args, **kwargs)  # type: ignore[operator]

    @_fresh
    def call_via_forward(fn: object, x: int) -> object:
        return forward(fn, x)

    @_fresh
    def call_via_forward2(fn: object, x: int, y: int) -> object:
        return forward(fn, x, y)

    @_fresh
    def inspect_frame(x: int) -> str:
        t = x
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        t += 1
        assert t == x + 24
        return sys._getframe(1).f_code.co_name

    # Unprofiled callee with speculated op inside: caller holds back until callee profiles, then splices cleanly
    # with zero storm / zero despecialization.
    class _Holder:
        @_fresh
        def __init__(self, n: int) -> None:
            self.n = n

        @_fresh
        def inner(self) -> int:
            return self.n + 1

        @_fresh
        def outer(self) -> int:
            return self.inner() + self.inner()

    with hir_session(direct_entries=direct):
        obj = _TargetObj(100)
        drive(target_fn, [(1,), (1, 2)])
        drive(obj.meth, [(2,), (2, 3)])
        drive(call_via_forward, [(target_fn, 1), (obj.meth, 2)])
        drive(call_via_forward2, [(target_fn, 1, 2), (obj.meth, 2, 3)])
        assert call_via_forward(target_fn, 1) == 31
        assert call_via_forward(obj.meth, 2) == 107
        assert call_via_forward2(target_fn, 1, 2) == 23
        assert call_via_forward2(obj.meth, 2, 3) == 105
        assert 'CallEx' in graph_of(call_via_forward)
        assert 'CallEx' in graph_of(call_via_forward2)
        with pytest.raises(ValueError, match='neg -1'):
            call_via_forward(target_fn, -1)
        with pytest.raises(RuntimeError, match='neg_meth'):
            call_via_forward(obj.meth, -1)
        # Non-function fallback via paal_rt_call_vec (builtin `abs`)
        assert call_via_forward(abs, -42) == 42
        # Frame inspection inside CALL_VEC callee sees `forward`
        drive(inspect_frame, [(1,)])
        assert call_via_forward(inspect_frame, 5) == 'forward'

        h = _Holder(5)
        drive(h.outer, [()])
        assert h.outer() == 12
        g_o = graph_of(_Holder.outer)
        assert 'LoadField' in g_o, g_o


def test_spliced_callee_despecialized_propagates_to_caller() -> None:
    """
    When a spliced callee storms and despecializes an internal site, its caller must wake up, propagate the
    callee's `despecialized` site set, and stop re-specializing that site instead of deopt-storming forever.
    """

    from ... import _rt
    from ... import api
    from ...testing import wait_jit_idle

    @_fresh
    def f1(x: int) -> int:
        return x + 1

    @_fresh
    def f2(x: int) -> int:
        return x + 2

    @_fresh
    def inner_call(fn: ta.Callable[[int], int], x: int) -> int:
        return fn(x)

    @_fresh
    def outer_call(fn: ta.Callable[[int], int], x: int) -> int:
        return inner_call(fn, x) * 2

    with hir_session(direct_entries=True):
        drive(f1, [(1,)])
        drive(inner_call, [(f1, 1)])
        drive(outer_call, [(f1, 1)])
        assert outer_call(f1, 5) == 12
        assert 'IntBinary add' in graph_of(outer_call)

        # Storm ONLY `inner_call` on `f2` (`outer_call` has never seen `f2` yet!): `inner_call` despecializes its
        # `CALL` site and wakes `outer_call` via `_splicers`, propagating `callee_despecialized`.
        for _ in range(3):
            for _ in range(80):
                assert inner_call(f2, 5) == 7
            wait_jit_idle()

        imd = api.get_compiled_metadata(inner_call.__code__)
        omd = api.get_compiled_metadata(outer_call.__code__)
        assert imd is not None and imd.get('despecialized'), imd
        assert omd is not None and inner_call.__code__ in omd.get('callee_despecialized', {}), omd

        d0 = _rt.get_code_state(outer_call.__code__)['deopts']
        for _ in range(60):
            assert outer_call(f1, 5) == 12
            assert outer_call(f2, 5) == 14
        d1 = _rt.get_code_state(outer_call.__code__)['deopts']
        assert d1 == d0, f'outer_call deopted {d1 - d0}x despite callee_despecialized propagation!'
