# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Milestone 7 tests: omcore-style frozen dataclass RecordCtor (`__dataclass__object_setattr` cell) & direct
`object.__setattr__` lowering (`StoreField`), top-level `CallRecord(pure=True)` with TypeFact propagation and
zero-warmup-deopt NamedTuple creation, pure `dict.get(k[, default])` (`DictGet`), pure `bool(x)` on typed values,
constant `type(Const)` folding, and smart inlining budget (excluding `_only_raises` blocks + folded-size cap).
"""
import sys

from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_M7_SRC = """
import dataclasses as dc
import typing as ta


class Point(ta.NamedTuple):
    x: int
    y: int


@dc.dataclass(frozen=True)
class StdFrozen:
    a: int
    b: str


def _make_omcore_frozen_init():
    _obj_setattr = object.__setattr__

    def __init__(self, a, b):
        _obj_setattr(self, 'a', a)
        _obj_setattr(self, 'b', b)

    return __init__


class OmFrozen:
    __init__ = _make_omcore_frozen_init()

    def __setattr__(self, name, value):
        raise AttributeError('frozen')


def _make_omcore_default_init():
    _obj_setattr = object.__setattr__

    def __init__(self, a, b=None):
        _obj_setattr(self, 'a', a)
        _obj_setattr(self, 'b', b)

    return __init__


class OmFrozenDefault:
    __init__ = _make_omcore_default_init()

    def __setattr__(self, name, value):
        raise AttributeError('frozen')


def _make_omcore_slots_init():
    _obj_setattr = object.__setattr__

    def __init__(self, a, b=0):
        _obj_setattr(self, 'a', a)
        _obj_setattr(self, 'b', b)

    return __init__


class OmFrozenSlots:
    __slots__ = ('a', 'b')
    __init__ = _make_omcore_slots_init()

    def __setattr__(self, name, value):
        raise AttributeError('frozen')


class PropShadow:
    @property
    def x(self):
        return 1

    def set_bad(self, v):
        object.__setattr__(self, 'x', v)


def make_point(x, y):
    p = Point(x, y)
    return p.x + p.y


def make_std_frozen(a, b):
    f = StdFrozen(a, b)
    return (f.a, f.b)


def return_std_frozen(a, b):
    return StdFrozen(a, b)


def make_om_frozen(a, b):
    f = OmFrozen(a, b)
    return (f.a, f.b)


def return_om_frozen(a, b):
    return OmFrozen(a, b)


def make_om_default(a):
    f = OmFrozenDefault(a)
    return (f.a, f.b)


def return_om_default(a):
    return OmFrozenDefault(a)


def make_om_slots(a, b):
    f = OmFrozenSlots(a, b)
    return (f.a, f.b)


def make_om_slots_default(a):
    f = OmFrozenSlots(a)
    return (f.a, f.b)


def return_om_slots_default(a):
    return OmFrozenSlots(a)


def top_object_setattr(o, v):
    object.__setattr__(o, 'a', v)
    return o.a


def call_prop_shadow(p, v):
    p.set_bad(v)


def _helper_dict_get(d, k, default):
    v = d.get(k)
    if v is not None:
        return v
    return d.get(k, default)


def use_dict_get_spliced(d, k, default):
    return _helper_dict_get(d, k, default)


def use_dict_get_top(d, k):
    a = d.get('hit')
    b = d.get('miss', 99)
    return (a, b, d.get(k, -1))


def use_bool_ops(n, flag):
    b1 = bool(n + 1)
    xs = [n] if flag else []
    b2 = bool(xs)
    b3 = bool(n > 0)
    b4 = bool(None)
    b5 = bool(b3)
    return (b1, b2, b3, b4, b5)


def _checked_isinstance(v, spec, msg=None):
    if not isinstance(
        v,
        spec if (st := type(spec)) is type or (st is tuple and all(type(x) is type for x in spec)) else (spec,),
    ):
        a1 = f'bad1:{v!r}'
        a2 = f'bad2:{spec!r}'
        a3 = f'bad3:{msg!r}'
        raise TypeError(f'{a1} {a2} {a3}')
    return v


def use_checked_isinstance(v):
    return _checked_isinstance(v, str)
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_m7'}
    exec(compile(_M7_SRC, '<paal_hir_m7>', 'exec'), ns)  # noqa: S102
    return ns


def test_m7_ir_shapes() -> None:
    ns = _ns()
    with hir_session():
        # 1. Top-level NamedTuple & escaping stdlib/omcore frozen dataclasses -> CallRecord pure;
        #    non-escaping frozen dataclasses -> scalar-replaced via GuardCell (zero CallRecord)!
        drive(ns['make_point'], [(1, 2)])
        g_pt = graph_of(ns['make_point'])
        assert 'CallRecord record' in g_pt and 'pure' in g_pt, g_pt

        drive(ns['return_std_frozen'], [(1, 'a')])
        g_rsf = graph_of(ns['return_std_frozen'])
        assert 'CallRecord dataclass' in g_rsf and 'pure' in g_rsf, g_rsf

        drive(ns['return_om_frozen'], [(1, 'a')])
        g_rof = graph_of(ns['return_om_frozen'])
        assert 'CallRecord dataclass' in g_rof and 'pure' in g_rof, g_rof

        drive(ns['make_std_frozen'], [(1, 'a')])
        g_sf = graph_of(ns['make_std_frozen'])
        assert 'CallRecord' not in g_sf and 'GuardCell' in g_sf and 'GuardFunction StdFrozen.__init__' in g_sf, g_sf

        drive(ns['make_om_frozen'], [(1, 'a')])
        g_of = graph_of(ns['make_om_frozen'])
        assert 'CallRecord' not in g_of and 'GuardCell' in g_of and 'GuardFunction ' in g_of, g_of

        # 2. Non-escaping frozen omcore dataclass with default arg -> scalar-replaced (zero AllocInstance);
        #    escaping frozen omcore dataclass with default arg -> AllocInstance + spliced __init__ using StoreField!
        drive(ns['make_om_default'], [(7,)])
        g_od = graph_of(ns['make_om_default'])
        assert 'AllocInstance' not in g_od and 'GuardCell' in g_od and 'GuardFunction ' in g_od, g_od
        assert 'Call ' not in g_od and 'CallC' not in g_od, g_od

        drive(ns['return_om_default'], [(7,)])
        g_rod = graph_of(ns['return_om_default'])
        assert 'AllocInstance OmFrozenDefault' in g_rod and 'StoreField' in g_rod, g_rod
        assert 'Call ' not in g_rod and 'CallC' not in g_rod, g_rod

        drive(ns['make_om_slots_default'], [(7,)])
        g_os = graph_of(ns['make_om_slots_default'])
        assert 'AllocInstance' not in g_os and 'GuardCell' in g_os and 'GuardFunction ' in g_os, g_os
        assert 'Call ' not in g_os and 'CallC' not in g_os, g_os

        drive(ns['return_om_slots_default'], [(7,)])
        g_ros = graph_of(ns['return_om_slots_default'])
        assert 'AllocInstance OmFrozenSlots' in g_ros and 'StoreField' in g_ros, g_ros
        assert 'Call ' not in g_ros and 'CallC' not in g_ros, g_ros

        # 3. Pure DictGet both top-level and inside spliced bodies!
        drive(ns['use_dict_get_spliced'], [({'a': 10}, 'a', 0), ({'a': 10}, 'b', 5)])
        g_dg = graph_of(ns['use_dict_get_spliced'])
        assert 'DictGet' in g_dg and 'GuardFunction _helper_dict_get' in g_dg and 'CallC' not in g_dg, g_dg

        drive(ns['use_dict_get_top'], [({'hit': 1}, 'hit'), ({}, 'z')])
        g_dgt = graph_of(ns['use_dict_get_top'])
        assert 'DictGet' in g_dgt, g_dgt

        # 4. Pure bool(x) on int, list, bool, None -> zero CallBuiltin bool1!
        drive(ns['use_bool_ops'], [(0, True), (-1, False)])
        g_b = graph_of(ns['use_bool_ops'])
        assert 'Truth list' in g_b and 'CallBuiltin' not in g_b and 'Call' not in g_b, g_b

        # 5. Constant type(Const(cls)) + folded-size budget splices Checks.isinstance-like helper cleanly!
        drive(ns['use_checked_isinstance'], [('hello',), ('world',)])
        g_ci = graph_of(ns['use_checked_isinstance'])
        assert 'GuardFunction _checked_isinstance' in g_ci and 'IsInstanceKnown' in g_ci, g_ci
        assert 'CallKnown' not in g_ci and 'TypeOf' not in g_ci, g_ci


def test_m7_matches_interpreter_and_refs(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()

    class BadHash:
        def __hash__(self):
            return 1

        def __eq__(self, other):
            return False

    class Collide:
        def __hash__(self):
            return hash('a')

        def __eq__(self, other):
            return other == 'a'

    cases: list[tuple[str, list, list]] = [
        ('make_point', [(1, 2)], [(10, -3), ('a', 'b')]),
        ('make_std_frozen', [(1, 'a')], [(0, None)]),
        ('make_om_frozen', [(1, 'a')], [(0, None), ([1], {2: 3})]),
        ('make_om_default', [(7,)], [('x',), (None,)]),
        ('make_om_slots', [(1, 2)], [('a', 'b')]),
        ('make_om_slots_default', [(7,)], [('x',)]),
        ('use_dict_get_spliced', [({'a': 10}, 'a', 0), ({'a': 10}, 'b', 5)], [
            ({Collide(): 99}, 'a', -1),
            ({'a': 1}, BadHash(), 7),
            ({}, None, 42),
            ({1: 'one'}, 1, 'miss'),
        ]),
        ('use_dict_get_top', [({'hit': 1}, 'hit'), ({}, 'z')], [
            ({'hit': 2, 'k': 3}, BadHash()),
            ({Collide(): 7}, 'a'),
        ]),
        ('use_bool_ops', [(0, True), (-1, False)], [(5, False), (-1, True)]),
        ('use_checked_isinstance', [('hello',)], [('',), (123,), (None,)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_m7_mutation_property_and_traceback() -> None:
    ns = _ns()
    om_frozen = ns['OmFrozen']
    make_om_frozen = ns['make_om_frozen']
    top_object_setattr = ns['top_object_setattr']
    call_prop_shadow = ns['call_prop_shadow']
    prop_shadow = ns['PropShadow']
    use_checked = ns['use_checked_isinstance']

    def tb_names(fn, *args):
        try:
            fn(*args)
        except TypeError:
            tb = sys.exc_info()[2]
            out = []
            while tb is not None:
                out.append((tb.tb_frame.f_code.co_name, tb.tb_lineno))
                tb = tb.tb_next
            return out[1:]
        raise AssertionError('did not raise')

    want_tb = tb_names(use_checked, 123)
    with hir_session():
        # 1. Exact traceback preserved when folded Checks.isinstance-like helper raises!
        drive(use_checked, [('a',)])
        assert tb_names(use_checked, 123) == want_tb

        # 2. Property-shadowed object.__setattr__ must still raise AttributeError (never overwrite slot/values).
        p = prop_shadow()
        for _ in range(40):
            try:
                call_prop_shadow(p, 99)
                raise AssertionError('expected AttributeError')
            except AttributeError:
                pass
        assert p.x == 1

        # 3. Top-level object.__setattr__ updates frozen instance cleanly.
        o = om_frozen(1, 'x')
        drive(top_object_setattr, [(o, 2), (o, 3)])
        assert top_object_setattr(o, 42) == 42
        assert o.a == 42

        # 4. Mutating closure cell holding object.__setattr__ invalidates CallRecord immediately!
        drive(make_om_frozen, [(1, 'a')])
        assert make_om_frozen(5, 'b') == (5, 'b')
        seen: list[tuple] = []

        def custom_setattr(self, name, value):
            seen.append((name, value))
            object.__setattr__(self, name, value)

        om_frozen.__init__.__closure__[0].cell_contents = custom_setattr
        assert make_om_frozen(9, 'z') == (9, 'z')
        assert seen == [('a', 9), ('b', 'z')]
