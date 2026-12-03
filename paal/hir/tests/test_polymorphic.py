# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Bimodal inline caches for attribute reads and method calls (IsTypeVersion + bimodal LOAD_ATTR + bimodal CALL
dispatch/splicing), typed `obj.__class__` reads, immutable built-in GuardType survival across calls, and direct
CallC on constant method descriptors after intervening calls.
"""
import sys
import textwrap
import typing as ta

import pytest

from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_POLY_SRC = """
class A:
    def __init__(self, x):
        self.pad = 0
        self.x = x

    def compute(self, k):
        return self.x + k

    def compute_kw(self, k, *, scale=1):
        return (self.x + k) * scale

    def shared(self, k):
        return self.x * k


class B:
    __slots__ = ('x',)

    def __init__(self, x):
        self.x = x

    def compute(self, k):
        return self.x * k + 1

    def compute_kw(self, k, *, scale=1):
        return (self.x * k + 1) * scale


class Sub1(A):
    pass


class Sub2(A):
    def __init__(self, x):
        self.extra = 99
        self.x = x


class C:
    def __init__(self, x):
        self.x = x

    def compute(self, k):
        return self.x - k

    def compute_kw(self, k, *, scale=1):
        return (self.x - k) * scale


class D:
    __slots__ = ('pad', 'x')

    def __init__(self, x):
        self.pad = 1
        self.x = x

    def compute(self, k):
        return self.x * 2 + k

    def compute_kw(self, k, *, scale=1):
        return (self.x * 2 + k) * scale


class E:
    def __init__(self, x):
        self.x = x

    def compute(self, k):
        return self.x + 100 + k

    def compute_kw(self, k, *, scale=1):
        return (self.x + 100 + k) * scale


class Sub3(A):
    def __init__(self, x):
        self.a = 1
        self.b = 2
        self.x = x


class Checker:
    def __init__(self, tag):
        self.tag = tag

    def not_in(self, item, seq):
        if item in seq:
            raise ValueError(self.tag)
        return len(seq)

    def scale(self, x, *, mul=2):
        return x * mul

    def big(self, x):
        # Intentionally too many statements to splice, exercising CallKnown unwrap on Const(MethodType)
        a = x + 1
        b = a + 2
        c = b + 3
        d = c + 4
        e = d + 5
        f = e + 6
        g = f + 7
        h = g + 8
        i = h + 9
        j = i + 10
        k = j + 11
        m = k + 12
        n = m + 13
        o = n + 14
        p = o + 15
        q = p + 16
        return (a, b, c, d, e, f, g, h, i, j, k, m, n, o, p, q, self.tag)


_checker = Checker('bad')
bound_not_in = _checker.not_in
bound_scale = _checker.scale
bound_big = _checker.big


def _make_falsy_bound():
    import types as _t

    def f(self, x):
        return (self == 0, x + 1)

    return _t.MethodType(f, 0)


bound_falsy = _make_falsy_bound()


def _make_closure_bound():
    m = _checker.not_in

    def inner(item, seq):
        return m(item, seq)

    return inner


closure_bound = _make_closure_bound()


def _make_mod_bound():
    import types as _t
    mod = _t.ModuleType('fake_check_mod')
    mod.not_in = _checker.not_in
    return mod


check_mod = _make_mod_bound()


def call_bound_global(item, seq):
    return bound_not_in(item, seq)


def call_bound_mod(item, seq):
    return check_mod.not_in(item, seq)


def call_bound_kw(x):
    return bound_scale(x, mul=3)


def call_bound_ex(*args, **kwargs):
    return bound_not_in(*args, **kwargs)


def call_bound_ex_caller(item, seq):
    return call_bound_ex(item, seq)


def call_bound_big(x):
    return bound_big(x)


def call_bound_falsy(x):
    return bound_falsy(x)


def call_closure_bound(item, seq):
    return closure_bound(item, seq)


def read_field_4(o):
    return o.x


def call_distinct_4(o, k):
    return o.compute(k)


def call_shared_3(o, k):
    return o.compute(k)


def call_kw_3(o, k):
    return o.compute_kw(k, scale=3)


def get_cls_4(o):
    return o.__class__


class PropHolder:
    def __init__(self, x):
        self._x = x

    @property
    def x(self):
        return self._x + 10


class CustomAppender:
    def __init__(self):
        self.items = []

    def append(self, v):
        self.items.append(v * 2)


class BaseTransform:
    def apply(self, v):
        return self._transform(v)


class AddOne(BaseTransform):
    def _transform(self, v):
        return v + 1


class TimesTwo(BaseTransform):
    def _transform(self, v):
        return v * 2


class CustomClassProp:
    @property
    def __class__(self):
        return A


def read_field(o):
    return o.x


def call_distinct(o, k):
    return o.compute(k)


def call_shared(o, k):
    return o.shared(k)


def call_mixed_c(o, v):
    o.append(v)
    return o.items if type(o) is CustomAppender else o


def read_field_or_prop(o):
    return o.x + 1


def run_transform(t, v):
    return t.apply(v)


def get_cls(o):
    return o.__class__


def make_box(v):
    return (v, v + 1)


def append_after_call(xs, n):
    for i in range(n):
        xs.append(make_box(i))
    return len(xs)


def str_ops_across_call(s, f):
    return s.startswith(f())


def str_same_val_across_call(s, f, n):
    m = n + 1
    a = s.startswith('a')
    f()
    return a, s.endswith('z'), m
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_polymorphic'}
    exec(compile(_POLY_SRC, '<paal_hir_polymorphic>', 'exec'), ns)  # noqa: S102
    return ns


def test_bimodal_attr_and_call_shapes() -> None:
    ns = _ns()
    cls_a, cls_b = ns['A'], ns['B']
    sub1, sub2 = ns['Sub1'], ns['Sub2']
    prop_h = ns['PropHolder']
    custom_app = ns['CustomAppender']
    add1, mul2 = ns['AddOne'], ns['TimesTwo']
    with hir_session():
        # 1. Bimodal field read (inline dict vs __slots__) -> IsTypeVersion + LoadField, no Generic LOAD_ATTR.
        drive(ns['read_field'], [(cls_a(3),), (cls_b(4),)])
        g_field = graph_of(ns['read_field'])
        assert 'IsTypeVersion' in g_field and 'Generic LOAD_ATTR' not in g_field, g_field

        # 2. Bimodal shared inherited method -> collapses to single Const and splices directly!
        drive(ns['call_shared'], [(sub1(3), 2), (sub2(4), 2)])
        g_shared = graph_of(ns['call_shared'])
        assert 'IsTypeVersion' in g_shared and 'Generic LOAD_ATTR' not in g_shared, g_shared
        assert 'Call' not in g_shared and 'GuardFunction A.shared' in g_shared, g_shared

        # 3. Bimodal distinct methods -> both arms spliced in-line with receiver types restored!
        drive(ns['call_distinct'], [(cls_a(3), 2), (cls_b(4), 2)])
        g_distinct = graph_of(ns['call_distinct'])
        assert 'IsTypeVersion' in g_distinct and 'Generic LOAD_ATTR' not in g_distinct, g_distinct
        assert 'GuardFunction A.compute' in g_distinct and 'GuardFunction B.compute' in g_distinct, g_distinct
        assert 'Call ' not in g_distinct and 'CallKnown' not in g_distinct, g_distinct

        # 4. Bimodal field vs @property -> IsTypeVersion, no Generic LOAD_ATTR.
        drive(ns['read_field_or_prop'], [(cls_a(3),), (prop_h(4),)])
        g_prop = graph_of(ns['read_field_or_prop'])
        assert 'IsTypeVersion' in g_prop and 'Generic LOAD_ATTR' not in g_prop, g_prop

        # 5. Bimodal Python method vs C MethodDescriptorType (CustomAppender.append vs list.append -> ListAppend).
        drive(ns['call_mixed_c'], [lambda: (custom_app(), 3), lambda: ([], 3)])
        g_mixed = graph_of(ns['call_mixed_c'])
        assert 'IsTypeVersion' in g_mixed and 'Generic LOAD_ATTR' not in g_mixed, g_mixed
        assert 'ListAppend' in g_mixed, g_mixed

        # 6. Bimodal dispatch inside a spliced wrapper (`PartTransform.__call__` pattern).
        drive(ns['run_transform'], [(add1(), 5), (mul2(), 5)])
        g_tr = graph_of(ns['run_transform'])
        assert 'IsTypeVersion' in g_tr and 'Generic LOAD_ATTR' not in g_tr, g_tr
        assert 'GuardFunction AddOne._transform' in g_tr and 'GuardFunction TimesTwo._transform' in g_tr, g_tr

        # 7. Polymorphic `obj.__class__` -> direct `LoadClass`, no Generic LOAD_ATTR.
        drive(ns['get_cls'], [(cls_a(1),), (cls_b(2),)])
        g_cls = graph_of(ns['get_cls'])
        assert 'LoadClass' in g_cls and 'Generic LOAD_ATTR' not in g_cls, g_cls

        # 8. `xs.append(make_box(i))` lowers to pure `ListAppend` (immutable list type survives across call)!
        drive(ns['append_after_call'], [lambda: ([], 4)])
        g_app = graph_of(ns['append_after_call'])
        assert 'ListAppend' in g_app and 'CallC' not in g_app, g_app

        # 9. Immutable built-in GuardType on `str` survives across an intervening Python call on the same SSA value!
        ret_a = lambda: 'a'  # noqa: E731
        drive(ns['str_ops_across_call'], [('abz', ret_a)])
        g_str = graph_of(ns['str_ops_across_call'])
        assert g_str.count('GuardType str') == 1 and 'CallC 1 ' in g_str and 'method known' in g_str, g_str
        drive(ns['str_same_val_across_call'], [('abz', ret_a, 1)])
        g_same = graph_of(ns['str_same_val_across_call'])
        assert g_same.count('GuardType str') == 1, g_same


def test_bimodal_matches_interpreter_on_all_paths(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    cls_a, cls_b, cls_c = ns['A'], ns['B'], ns['C']
    sub1, sub2 = ns['Sub1'], ns['Sub2']
    prop_h = ns['PropHolder']
    custom_app = ns['CustomAppender']
    add1, mul2 = ns['AddOne'], ns['TimesTwo']
    custom_cls = ns['CustomClassProp']
    ret_a = lambda: 'a'  # noqa: E731

    cases: list[tuple[str, list, list]] = [
        ('read_field', [(cls_a(3),), (cls_b(4),)], [(cls_c(5),), (prop_h(6),), (None,)]),
        ('call_distinct', [(cls_a(3), 2), (cls_b(4), 2)], [(cls_c(5), 2), (cls_a('x'), 2), (None, 1)]),
        ('call_shared', [(sub1(3), 2), (sub2(4), 2)], [(cls_a(5), 2), (cls_c(5), 2), (sub1(2.5), 2)]),
        ('read_field_or_prop', [(cls_a(3),), (prop_h(4),)], [(cls_b(5),), (cls_c(5),), (None,)]),
        (
            'call_mixed_c',
            [lambda: (custom_app(), 3), lambda: ([], 3)],
            [lambda: (custom_app(), 'a'), lambda: ([1], None)],
        ),
        ('run_transform', [(add1(), 5), (mul2(), 5)], [(add1(), 2.5), (mul2(), 'a'), (None, 1)]),
        ('get_cls', [(cls_a(1),), (cls_b(2),)], [(cls_c(3),), (custom_cls(),), (42,)]),
        ('append_after_call', [lambda: ([], 4)], [lambda: ([], 0), lambda: (custom_app(), 3)]),
        ('str_ops_across_call', [('abz', ret_a)], [('', ret_a), ('xyz', ret_a)]),
        ('str_same_val_across_call', [('abz', ret_a, 1)], [('', ret_a, 2), ('xyz', ret_a, 0)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_bimodal_class_mutation_and_tracebacks() -> None:
    ns = _ns()
    cls_a, cls_b = ns['A'], ns['B']
    call_distinct = ns['call_distinct']

    def frames(fn, *args):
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

    want_a = frames(call_distinct, cls_a('s'), 1)
    want_b = frames(call_distinct, cls_b('s'), 1)
    with hir_session():
        drive(call_distinct, [(cls_a(3), 2), (cls_b(4), 2)])
        assert frames(call_distinct, cls_a('s'), 1) == want_a
        assert frames(call_distinct, cls_b('s'), 1) == want_b
        # Mutating one arm's class invalidates its version check immediately.
        cls_b.compute = lambda self, k: 999
        assert call_distinct(cls_a(3), 2) == 5
        assert call_distinct(cls_b(4), 2) == 999
        assert call_distinct(cls_b(4), 2) == 999
    assert [n for n, _ in want_a] == ['call_distinct', 'compute']
    assert [n for n, _ in want_b] == ['call_distinct', 'compute']


def test_custom_class_property_not_folded() -> None:
    ns = _ns()
    custom_cls = ns['CustomClassProp']
    get_cls = ns['get_cls']
    with hir_session():
        drive(get_cls, [(custom_cls(),)])
        assert get_cls(custom_cls()) is ns['A']
        with pytest.raises(AttributeError):
            ns['read_field'](object())


def test_four_way_polymorphic_and_bound_methods(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    cls_a, cls_b, cls_c, cls_d, cls_e = ns['A'], ns['B'], ns['C'], ns['D'], ns['E']
    sub1, sub2, sub3 = ns['Sub1'], ns['Sub2'], ns['Sub3']

    with hir_session():
        # 4-way field read (inline dict, __slots__, inline dict, __slots__ with pad) -> IsTypeVersion chain.
        drive(ns['read_field_4'], [(cls_a(1),), (cls_b(2),), (cls_c(3),), (cls_d(4),)])
        g_f4 = graph_of(ns['read_field_4'])
        assert g_f4.count('IsTypeVersion') == 3 and 'Generic LOAD_ATTR' not in g_f4, g_f4

        # 4-way distinct method calls -> all 4 arms spliced in-line!
        drive(ns['call_distinct_4'], [(cls_a(1), 2), (cls_b(2), 2), (cls_c(3), 2), (cls_d(4), 2)])
        g_c4 = graph_of(ns['call_distinct_4'])
        assert g_c4.count('IsTypeVersion') == 3 and 'Generic LOAD_ATTR' not in g_c4, g_c4
        for cname in ('A.compute', 'B.compute', 'C.compute', 'D.compute'):
            assert f'GuardFunction {cname}' in g_c4, g_c4
        assert 'Call ' not in g_c4 and 'CallKnown' not in g_c4, g_c4

        # 3-way where Sub1 and Sub2 share A.compute (different x layouts!) and B overrides compute:
        # must NOT assign a single TypeFact to self inside A.compute!
        drive(ns['call_shared_3'], [(sub1(10), 2), (sub2(20), 2), (cls_b(30), 2)])
        g_s3 = graph_of(ns['call_shared_3'])
        assert g_s3.count('IsTypeVersion') >= 2 and 'Generic LOAD_ATTR' not in g_s3, g_s3
        assert 'GuardFunction A.compute' in g_s3 and 'GuardFunction B.compute' in g_s3, g_s3
        assert ns['call_shared_3'](sub1(10), 2) == 12
        assert ns['call_shared_3'](sub2(20), 2) == 22
        assert ns['call_shared_3'](cls_b(30), 2) == 61
        assert ns['call_shared_3'](sub3(40), 2) == 42

        # 3-way polymorphic CALL_KW -> spliced across all 3 arms!
        drive(ns['call_kw_3'], [(cls_a(1), 2), (cls_b(2), 2), (cls_c(3), 2)])
        g_kw3 = graph_of(ns['call_kw_3'])
        assert g_kw3.count('IsTypeVersion') == 2 and 'Generic LOAD_ATTR' not in g_kw3, g_kw3
        assert 'Call kw' not in g_kw3, g_kw3

        # 4-way obj.__class__ -> direct `LoadClass`, no Generic LOAD_ATTR.
        drive(ns['get_cls_4'], [(cls_a(1),), (cls_b(2),), (cls_c(3),), (cls_d(4),)])
        g_cl4 = graph_of(ns['get_cls_4'])
        assert 'LoadClass' in g_cl4 and 'Generic LOAD_ATTR' not in g_cl4, g_cl4

        # Constant bound Python methods (module global, module attr, closure cell, CALL_KW, CALL_FUNCTION_EX, None self)
        drive(ns['call_bound_global'], [('\n', 'abc')])
        g_bg = graph_of(ns['call_bound_global'])
        assert 'GuardFunction Checker.not_in' in g_bg and 'Call' not in g_bg, g_bg

        drive(ns['call_bound_mod'], [('\n', 'abc')])
        g_bm = graph_of(ns['call_bound_mod'])
        assert 'GuardFunction Checker.not_in' in g_bm and 'Call' not in g_bm, g_bm

        drive(ns['call_bound_kw'], [(7,)])
        g_bkw = graph_of(ns['call_bound_kw'])
        assert 'GuardFunction Checker.scale' in g_bkw and 'Call' not in g_bkw, g_bkw

        drive(ns['call_bound_ex_caller'], [('\n', 'abc')])
        g_bex = graph_of(ns['call_bound_ex_caller'])
        assert 'GuardFunction Checker.not_in' in g_bex and 'Call' not in g_bex, g_bex

        drive(ns['call_closure_bound'], [('\n', 'abc')])
        g_cb = graph_of(ns['call_closure_bound'])
        assert 'GuardCell' in g_cb and 'GuardFunction Checker.not_in' in g_cb and 'Call' not in g_cb, g_cb

        drive(ns['call_bound_falsy'], [(5,)])
        g_bn = graph_of(ns['call_bound_falsy'])
        assert 'Call' not in g_bn and ns['call_bound_falsy'](5) == (True, 6), g_bn

        # Non-spliced constant bound method unwraps to CallKnown exact with (func, self).
        drive(ns['call_bound_big'], [(1,)])
        g_bb = graph_of(ns['call_bound_big'])
        assert 'CallKnown 1' in g_bb and 'exact' in g_bb and 'Const <function Checker.big>' in g_bb, g_bb

    # Full interpreter-equivalence & refcount checks across all new shapes (including 5th-type deopt & exceptions).
    cases: list[tuple[str, list, list]] = [
        ('read_field_4', [(cls_a(1),), (cls_b(2),), (cls_c(3),), (cls_d(4),)], [(cls_e(5),), (None,)]),
        (
            'call_distinct_4',
            [(cls_a(1), 2), (cls_b(2), 2), (cls_c(3), 2), (cls_d(4), 2)],
            [(cls_e(5), 2), (cls_d('x'), 2), (None, 1)],
        ),
        (
            'call_shared_3',
            [(sub1(10), 2), (sub2(20), 2), (cls_b(30), 2)],
            [(sub3(40), 2), (cls_e(50), 2), (sub2('x'), 2)],
        ),
        (
            'call_kw_3',
            [(cls_a(1), 2), (cls_b(2), 2), (cls_c(3), 2)],
            [(cls_d(4), 2), (cls_e(5), 2), (cls_a('x'), 2)],
        ),
        ('get_cls_4', [(cls_a(1),), (cls_b(2),), (cls_c(3),), (cls_d(4),)], [(cls_e(5),), (42,)]),
        ('call_bound_global', [('\n', 'abc')], [('\n', 'a\nb'), (1, [2, 3]), (1, [1, 2])]),
        ('call_bound_mod', [('\n', 'abc')], [('\n', 'a\nb')]),
        ('call_bound_kw', [(7,)], [(0,), ('ab',)]),
        ('call_bound_ex_caller', [('\n', 'abc')], [('\n', 'a\nb')]),
        ('call_closure_bound', [('\n', 'abc')], [('\n', 'a\nb')]),
        ('call_bound_falsy', [(5,)], [(-1,), ('bad',)]),
        ('call_bound_big', [(1,)], [(10,)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_bound_method_spliced_traceback() -> None:
    ns = _ns()
    fn = ns['call_bound_mod']

    def frames(item, seq):
        try:
            fn(item, seq)
        except ValueError:
            tb = sys.exc_info()[2]
            out = []
            while tb is not None:
                out.append((tb.tb_frame.f_code.co_name, tb.tb_lineno))
                tb = tb.tb_next
            return out[1:]
        raise AssertionError('did not raise')

    want = frames('\n', 'a\nb')
    with hir_session():
        drive(fn, [('\n', 'abc')])
        assert frames('\n', 'a\nb') == want
    assert [n for n, _ in want] == ['call_bound_mod', 'not_in']


def test_polymorphic_shared_inherited_method_splices() -> None:
    ns: dict[str, ta.Any] = {}
    exec(
        textwrap.dedent("""
            class Base:
                def __init__(self, x: int) -> None:
                    self.x = x

                def check(self) -> bool:
                    return self.x > 0

            class S1(Base):
                pass

            class S2(Base):
                pass

            class S3(Base):
                pass

            class S4(Base):
                pass

            def count_pos(items: list[Base]) -> int:
                n = 0
                for item in items:
                    if item.check():
                        n += 1
                return n
        """),
        ns,
    )
    fn = ns['count_pos']
    items = [ns['S1'](1), ns['S2'](0), ns['S3'](2), ns['S4'](-1)]
    with hir_session(direct_entries=True):
        drive(ns['Base'].check, [(it,) for it in items])
        drive(fn, [(items,)] * 4)
        gtxt = graph_of(fn)
        assert 'CallKnown' not in gtxt, gtxt
        assert fn(items) == 2
        assert fn([ns['S1'](-5), ns['S2'](3), ns['S3'](0), ns['S4'](9)]) == 2
