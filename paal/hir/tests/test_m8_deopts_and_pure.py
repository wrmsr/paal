# ruff: noqa: S101, S102
"""
Tests for M8:
- ABCMeta subclass (e.g. DataMeta) caching in paal_abc_is / ll_isinstance + invalidation on override,
- Pure C exact int/bool/str/metaclass equality in general dicts (including id(obj) keys, 1 == True, 1 == 1.0),
- Polymorphic pure Contains across str, dict, set, frozenset (no false deopts in shared helpers like not_in),
- Pure id(x) builtin inside spliced bodies,
- _no_keywords scoping (only **kwargs parameter or VirtualEmptyDict; no false GuardEmptyDict on factory(**kw)),
- Lazy managed-dict method caching on list/dict/str subclasses (e.g. SubList.append -> ListAppend),
- KeyError Landing elision on DictItem (plus non-elidable handler and rebound KeyError),
- Nested constructor splicing inside spliced bodies (normal return, deopt mid-init, exception unwind, refcounts).
"""
import types
import typing as ta

import pytest

from ... import api
from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


def _load_module(src: str, name: str) -> dict[str, ta.Any]:
    mod = types.ModuleType(name)
    exec(compile(src, f'<{name}>', 'exec'), mod.__dict__)
    return mod.__dict__


def _ns() -> dict[str, ta.Any]:
    src = """
import abc


class SubAbcMeta(abc.ABCMeta):
    pass


class BaseAbc(metaclass=SubAbcMeta):
    pass


class ConcreteAbc(BaseAbc):
    pass


class VirtualAbc:
    pass


BaseAbc.register(VirtualAbc)


class CustomCheckMeta(abc.ABCMeta):
    def __instancecheck__(cls, inst):
        return isinstance(inst, int) and inst > 10


class SpecialAbc(metaclass=CustomCheckMeta):
    pass


def check_sub_abc(x):
    return isinstance(x, BaseAbc)


def check_sub_abc_helper(x):
    return isinstance(x, BaseAbc)


def call_check_sub_abc(x):
    return check_sub_abc_helper(x)


def check_custom_meta(x):
    return isinstance(x, SpecialAbc)


def lookup_by_id(d, obj):
    return d[id(obj)]


def call_lookup_by_id(d, obj):
    return lookup_by_id(d, obj)


def dict_general_lookup(d, k):
    return d[k]


def check_not_in(v, c):
    if v in c:
        raise ValueError('present')
    return v


def call_not_in_str(s):
    return check_not_in('\\n', s)


def call_not_in_dict(k, d):
    return check_not_in(k, d)


def call_not_in_set(k, s):
    return check_not_in(k, s)


class BadKey:
    def __init__(self, h, match=False, boom=False):
        self.h = h
        self.match = match
        self.boom = boom

    def __hash__(self):
        return self.h

    def __eq__(self, other):
        if self.boom:
            raise RuntimeError('eq boom')
        return self.match


def make_with_kw(fn, a, b):
    kw = {'x': a, 'y': b}
    return fn(**kw)


def target_kw(x=0, y=0):
    return x * 10 + y


class SubList(list):
    pass


def append_sublist(xs, v):
    xs.append(v)
    return len(xs)


def append_sublist_body(xs, v):
    if isinstance(xs, SubList):
        xs.append(v)
        return len(xs)
    return -1


def call_append_sublist(xs, v):
    return append_sublist_body(xs, v)


class SubTuple(tuple):
    pass


def subtuple_count(t, v):
    return t.count(v)


def try_dict_elide(d, k):
    try:
        return d[k]
    except KeyError:
        return 'miss'


def try_dict_bound_exc(d, k):
    try:
        return d[k]
    except KeyError as e:
        return str(e)


class InnerRef:
    def __init__(self, *, ctx, tag=0):
        self.ctx = ctx
        self.tag = tag
        if ctx is None:
            raise ValueError('none ctx')

    def __eq__(self, other):
        return type(other) is InnerRef and self.ctx.val == other.ctx.val and self.tag == other.tag

    def __repr__(self):
        return f'InnerRef({self.ctx.val!r}, {self.tag!r})'


class Holder:
    def __init__(self, val):
        self.val = val
        self._ref = None

    def make_ref(self, tag=1):
        r = InnerRef(ctx=self, tag=tag)
        self._ref = r
        return r


def call_nested_ctor(h, tag=1):
    return h.make_ref(tag)


class RaisingInit:
    def __init__(self, x, hook):
        self.x = x
        self.y = hook(x)

    def __eq__(self, other):
        return type(other) is RaisingInit and self.x == other.x and self.y == other.y

    def __repr__(self):
        return f'RaisingInit({self.x!r}, {self.y!r})'


def wrap_raising_ctor(x, hook):
    return RaisingInit(x, hook)


def call_nested_raising_ctor(x, hook):
    return wrap_raising_ctor(x, hook)
"""
    return _load_module(src, 'paal_hir_m8_deopts_and_pure')


def test_m8_shapes_and_zero_deopts() -> None:
    ns = _ns()
    with hir_session():
        # 1. ABCMeta subclass (SubAbcMeta) caches hits/misses in paal_abc_lookup & works in spliced IsInstanceKnown.
        c_inst = ns['ConcreteAbc']()
        v_inst = ns['VirtualAbc']()
        drive(ns['check_sub_abc'], [(c_inst,), (v_inst,), (42,)])
        drive(ns['check_sub_abc_helper'], [(c_inst,), (v_inst,), (42,)])
        drive(ns['call_check_sub_abc'], [(c_inst,), (v_inst,), (42,)])
        assert 'IsInstanceKnown' in graph_of(ns['call_check_sub_abc'])
        st = api.get_code_state(ns['call_check_sub_abc'])
        before = st['deopts'] if st else 0
        for _ in range(20):
            assert ns['call_check_sub_abc'](c_inst) is True
            assert ns['call_check_sub_abc'](v_inst) is True
            assert ns['call_check_sub_abc'](42) is False
        after = (api.get_code_state(ns['call_check_sub_abc']) or {}).get('deopts', 0)
        assert after == before, f'unexpected deopts on SubAbcMeta: {after - before}'

        # 2. Pure id(x) + exact int equality in general dict -> 0 deopts inside spliced lookup_by_id!
        objs = [object() for _ in range(5)]
        d_id: dict[ta.Any, int] = {id(o): i for i, o in enumerate(objs)}
        d_id['mixed'] = -1  # force DICT_KEYS_GENERAL
        drive(ns['lookup_by_id'], [(d_id, objs[0]), (d_id, objs[1])])
        drive(ns['call_lookup_by_id'], [(d_id, objs[0]), (d_id, objs[1])])
        g_id = graph_of(ns['call_lookup_by_id'])
        assert 'CallC 1' in g_id and 'pure' in g_id and 'DictItem' in g_id, g_id
        before = (api.get_code_state(ns['call_lookup_by_id']) or {}).get('deopts', 0)
        for i, o in enumerate(objs):
            assert ns['call_lookup_by_id'](d_id, o) == i
        after = (api.get_code_state(ns['call_lookup_by_id']) or {}).get('deopts', 0)
        assert after == before, f'unexpected deopts on id(obj) dict lookup: {after - before}'

        # 3. Polymorphic Contains in spliced check_not_in across str, dict, set -> 0 deopts!
        drive(ns['check_not_in'], [('x', {'a': 1}), ('x', {'a', 'b'}), ('\n', 'hello')])
        drive(ns['call_not_in_str'], [('hello',), ('world',)])
        drive(ns['call_not_in_dict'], [('x', {'a': 1})])
        drive(ns['call_not_in_set'], [('x', {'a', 'b'})])
        for fn_name in ('call_not_in_str', 'call_not_in_dict', 'call_not_in_set'):
            g = graph_of(ns[fn_name])
            assert ' in check_not_in@' in g and 'Contains any' in g, g
        before = (api.get_code_state(ns['call_not_in_str']) or {}).get('deopts', 0)
        for _ in range(20):
            assert ns['call_not_in_str']('plain') == '\n'
        assert (api.get_code_state(ns['call_not_in_str']) or {}).get('deopts', 0) == before

        # 4. _no_keywords does NOT emit GuardEmptyDict for non-**kwargs local dict `factory(**kw)`.
        drive(ns['make_with_kw'], [(ns['target_kw'], 2, 3)])
        g_kw = graph_of(ns['make_with_kw'])
        assert 'GuardEmptyDict' not in g_kw, g_kw
        assert (api.get_code_state(ns['make_with_kw']) or {}).get('deopts', 0) == 0

        # 5. Managed-dict method caching on list subclass SubList.append -> GuardUnshadowed + ListAppend,
        #    and lazy managed-dict (no inline values) on tuple subclass SubTuple.count -> GuardNoDict + CallC!
        drive(ns['append_sublist'], [lambda: (ns['SubList']([1]), 2)])
        g_sl = graph_of(ns['append_sublist'])
        assert 'GuardUnshadowed' in g_sl and 'ListAppend' in g_sl, g_sl
        drive(ns['append_sublist_body'], [lambda: (ns['SubList']([1]), 2)])
        drive(ns['call_append_sublist'], [lambda: (ns['SubList']([1]), 2)])
        g_slb = graph_of(ns['call_append_sublist'])
        assert ' in append_sublist_body@' in g_slb and 'ListAppend' in g_slb, g_slb
        drive(ns['subtuple_count'], [(ns['SubTuple']((1, 2, 1)), 1)])
        g_st = graph_of(ns['subtuple_count'])
        assert 'GuardNoDict' in g_st and 'CallC' in g_st, g_st

        # 6. KeyError Landing elision on DictItem (and non-elidable `except KeyError as e:` stays Leaf).
        drive(ns['try_dict_elide'], [({'a': 1}, 'a'), ({'a': 1}, 'missing')])
        g_te = graph_of(ns['try_dict_elide'])
        assert 'DictItem or land in ' in g_te, g_te
        before = (api.get_code_state(ns['try_dict_elide']) or {}).get('deopts', 0)
        for _ in range(20):
            assert ns['try_dict_elide']({'a': 1}, 'missing') == 'miss'
        assert (api.get_code_state(ns['try_dict_elide']) or {}).get('deopts', 0) == before

        drive(ns['try_dict_bound_exc'], [({'a': 1}, 'a'), ({'a': 1}, 'missing')])
        assert 'DictItem' not in graph_of(ns['try_dict_bound_exc'])

        # 7. Nested constructor splicing inside spliced Holder.make_ref -> AllocInstance InnerRef!
        drive(ns['Holder'].make_ref, [lambda: (ns['Holder'](1), 2)])
        drive(ns['call_nested_ctor'], [lambda: (ns['Holder'](1), 2)])
        g_nc = graph_of(ns['call_nested_ctor'])
        assert (
            ' in make_ref@' in g_nc and 'AllocInstance InnerRef' in g_nc and 'GuardFunction InnerRef.__init__' in g_nc
        ), g_nc


def test_m8_semantics_edge_cases_and_refs(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    c_inst = ns['ConcreteAbc']()
    v_inst = ns['VirtualAbc']()
    bad_key = ns['BadKey']

    # SubList with instance attribute shadowing .append must deopt cleanly and call instance attr!
    def make_shadowed_sublist():
        xs = ns['SubList']([1])
        seen: list[ta.Any] = []
        xs.append = seen.append
        return (xs, 99)

    # SubTuple with instance attribute shadowing .count must deopt cleanly!
    def make_shadowed_subtuple():
        t = ns['SubTuple']((1, 2, 1))
        t.count = lambda v: 999
        return (t, 1)

    objs = [object(), object()]
    d_id = {id(objs[0]): 'zero', id(objs[1]): 'one', 's': 'str'}
    d_num = {1: 'one', 0: 'zero', 10**20: 'big', ns['BaseAbc']: 'abc', 'k': 'v'}
    d_float = {1.0: 'float_one', 'k': 'v'}
    d_bad = {bad_key(hash('a'), match=True): 'hit', 'z': 'z'}
    d_boom = {bad_key(hash('a'), boom=True): 'hit', 'z': 'z'}
    s_bad = {bad_key(hash('a'), match=True), 'z'}
    s_boom = {bad_key(hash('a'), boom=True), 'z'}

    inc = lambda x: x + 1  # noqa: E731

    def boom(x):
        raise RuntimeError(f'boom:{x}')

    cases: list[tuple[str, list, list]] = [
        ('check_sub_abc', [(c_inst,), (v_inst,), (42,)], [('abc',), (None,)]),
        ('call_check_sub_abc', [(c_inst,), (v_inst,), (42,)], [('abc',), (None,)]),
        ('check_custom_meta', [(5,), (20,)], [('no',), (11,)]),
        ('call_lookup_by_id', [(d_id, objs[0]), (d_id, objs[1])], [(d_id, object())]),
        (
            'dict_general_lookup',
            [(d_num, 1), (d_num, 10**20), (d_num, ns['BaseAbc'])],
            [(d_num, True), (d_num, False), (d_float, 1), (d_bad, 'a'), (d_boom, 'a'), (d_num, 'missing')],
        ),
        (
            'call_not_in_str',
            [('hello',), ('world',)],
            [('a\nb',), (['\n'],), (['x'],)],
        ),
        (
            'call_not_in_dict',
            [('x', {'a': 1}), ('y', d_num)],
            [('a', {'a': 1}), (True, d_num), (1, d_float), ('a', d_bad), ('a', d_boom)],
        ),
        (
            'call_not_in_set',
            [('x', {'a', 'b'}), ('y', {1, 2, 10**20})],
            [('a', {'a', 'b'}), (True, {1, 2}), (1, {1.0}), ('a', s_bad), ('a', s_boom), ('x', frozenset({'a'}))],
        ),
        ('make_with_kw', [(ns['target_kw'], 2, 3)], [(ns['target_kw'], -1, 5)]),
        (
            'append_sublist',
            [lambda: (ns['SubList']([1]), 2)],
            [make_shadowed_sublist, lambda: ([1], 2)],
        ),
        (
            'call_append_sublist',
            [lambda: (ns['SubList']([1]), 2)],
            [make_shadowed_sublist, lambda: ([1], 2)],
        ),
        (
            'subtuple_count',
            [(ns['SubTuple']((1, 2, 1)), 1)],
            [make_shadowed_subtuple, ((1, 2, 1), 1)],
        ),
        (
            'try_dict_elide',
            [({'a': 1}, 'a'), ({'a': 1}, 'z')],
            [(d_float, 1), (d_bad, 'a'), (d_boom, 'a'), ({}, 'a')],
        ),
        ('try_dict_bound_exc', [({'a': 1}, 'a'), ({'a': 1}, 'z')], [({}, 'k')]),
        (
            'call_nested_ctor',
            [lambda: (ns['Holder'](1), 5), lambda: (ns['Holder'](2), 7)],
            [lambda: (ns['Holder'](3), 'str')],
        ),
        (
            'call_nested_raising_ctor',
            [(1, inc), (2, inc)],
            [(3, boom)],
        ),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)

    # Verify ABCMeta subclass cache invalidates when __instancecheck__ is dynamically overridden!
    with hir_session():
        drive(ns['check_sub_abc'], [(c_inst,), (42,)])
        assert ns['check_sub_abc'](42) is False
        ns['SubAbcMeta'].__instancecheck__ = lambda cls, inst: inst == 42
        try:
            assert ns['check_sub_abc'](42) is True
        finally:
            del ns['SubAbcMeta'].__instancecheck__
        assert ns['check_sub_abc'](42) is False


def test_explicit_pos_with_varkw_forwarding():
    """
    `build_tuple` virtualizes `f(a, ..., **kw)` when `no_keywords` can elide empty/fresh `**kw` (both inside spliced
    callees and in root `**kw` functions), preserving exact deopt materialization, exception/side-effect semantics,
    unboxed-arg fallback, and refcount soundness.
    """

    src = """
class Box:
    __slots__ = ('v', 'seen')
    def __init__(self, v):
        self.v = v
        self.seen = 0

class Boom:
    @property
    def v(self):
        raise LookupError('boom')

def leaf(o, off=0):
    return o.v + off

def fwd1(o, **kw):
    return leaf(o, **kw)

def fwd2(o, **kw):
    return fwd1(o, **kw)

def fwd3(o, **kw):
    return fwd2(o, **kw)

def sum_fwd3(data):
    s = 0
    for o in data:
        s += fwd3(o)
    return s

def kfwd1(o, **kw):
    return leaf(o, **kw)

def kfwd2(o, **kw):
    return kfwd1(o, **kw)

def call_kfwd2_kw(o):
    return kfwd2(o, off=3)

def pair_leaf(o, x, off=0):
    return o.v + x + off

def root_fwd(o, x, **kw):
    return pair_leaf(o, x, **kw)

def big_callee(a, b=0, c=0, d=0, e=0, f=0, g=0, h=0, off=0):
    r = a + b + c + d + e + f + g + h + off
    r = r + 1 - 1
    r = r + 2 - 2
    r = r + 3 - 3
    r = r + 4 - 4
    r = r + 5 - 5
    r = r + 6 - 6
    r = r + 7 - 7
    r = r + 8 - 8
    r = r + 9 - 9
    r = r + 10 - 10
    return r

def fwd_int_unspliced(x, **kw):
    a = x + 1
    return big_callee(a, **kw)

def call_fwd_int(x):
    return fwd_int_unspliced(x)

def fwd_owned(o, **kw):
    return leaf(o, **kw) + (o.v if hasattr(o, 'v') else 0)

def mut_fwd(o, **kw):
    o.seen += 1
    return leaf(o, **kw)

def call_mut_fwd(o):
    return mut_fwd(o)

def take_dict(d, extra=0):
    return len(d) + extra

def self_kw(**kw):
    return take_dict(kw, **kw)

def call_self_kw():
    return self_kw()
"""
    ns: dict[str, ta.Any] = {}
    exec(compile(src, '<test_pos_varkw_fwd>', 'exec'), ns)
    box_cls = ns['Box']
    boom_cls = ns['Boom']
    data = [box_cls(i % 13) for i in range(64)]

    drive_cases: list[tuple[str, list[ta.Any]]] = [
        ('leaf', [(box_cls(1),)]),
        ('fwd1', [(box_cls(1),)]),
        ('fwd2', [(box_cls(1),)]),
        ('fwd3', [(box_cls(1),)]),
        ('sum_fwd3', [(data,)]),
        ('kfwd1', [(box_cls(1),)]),
        ('kfwd2', [(box_cls(1),)]),
        ('call_kfwd2_kw', [(box_cls(1),)]),
        ('pair_leaf', [(box_cls(2), 5)]),
        ('root_fwd', [(box_cls(2), 5)]),
        ('big_callee', [(10,)]),
        ('fwd_int_unspliced', [(10,)]),
        ('call_fwd_int', [(10,)]),
        ('mut_fwd', [lambda: (box_cls(3),)]),
        ('call_mut_fwd', [lambda: (box_cls(3),)]),
        ('take_dict', [({},)]),
        ('self_kw', [()]),
        ('call_self_kw', [()]),
    ]

    with hir_session():
        for name, args in drive_cases:
            drive(ns[name], args)

        # 3-layer explicit positional + **kw forwarding collapses with zero BuildTuple / CallEx / GuardEmptyDict!
        g3 = graph_of(ns['sum_fwd3'])
        assert 'BuildTuple' not in g3 and 'CallEx' not in g3 and 'GuardEmptyDict' not in g3, g3
        assert 'LoadField' in g3, g3

        # Fresh non-empty **kw forwarding through 2 layers collapses with zero BuildTuple / BuildDict / CallEx!
        g3k = graph_of(ns['call_kfwd2_kw'])
        assert 'BuildTuple' not in g3k and 'BuildDict' not in g3k and 'CallEx' not in g3k, g3k
        assert 'LoadField' in g3k, g3k

        # Root **kw function also avoids BuildTuple on empty **kw, guarding via GuardEmptyDict!
        gr = graph_of(ns['root_fwd'])
        assert 'BuildTuple' not in gr and 'GuardEmptyDict' in gr, gr

        # Runtime checks: non-empty kw deopt, invalid kwarg TypeError, Boom property exception, global rebind.
        assert ns['sum_fwd3'](data) == sum(o.v for o in data)
        assert ns['call_kfwd2_kw'](box_cls(4)) == 7
        assert ns['root_fwd'](box_cls(2), 5) == 7
        assert ns['root_fwd'](box_cls(2), 5, off=9) == 16
        assert ns['call_fwd_int'](10) == 11
        assert ns['fwd_int_unspliced'](10, off=4) == 15
        assert ns['self_kw']() == 0
        assert ns['self_kw'](extra=7) == 8
        assert ns['call_self_kw']() == 0

        with pytest.raises(TypeError):
            ns['fwd3'](box_cls(1), bad_kw=1)

        with pytest.raises(TypeError):
            ns['root_fwd'](box_cls(1), 2, bad_kw=1)

        b_ok = box_cls(4)
        assert ns['call_mut_fwd'](b_ok) == 4 and b_ok.seen == 1
        with pytest.raises(LookupError, match='boom'):
            ns['sum_fwd3']([box_cls(1), boom_cls()])

        # Global rebind invalidates spliced leaf cleanly.
        orig_leaf = ns['leaf']
        ns['leaf'] = lambda o, off=0: -o.v + off
        try:
            assert ns['sum_fwd3'](data) == -sum(o.v for o in data)
            assert ns['call_kfwd2_kw'](box_cls(4)) == -1
        finally:
            ns['leaf'] = orig_leaf
        assert ns['sum_fwd3'](data) == sum(o.v for o in data)

    # Full differential + forced-leave + observed-mode + Tier-1 verification via `check`.
    check(ns['sum_fwd3'], [(data,)], [([box_cls(1), boom_cls()],)])
    check(ns['call_kfwd2_kw'], [(box_cls(4),)], [(boom_cls(),)])
    check(ns['root_fwd'], [(box_cls(2), 5)], [(boom_cls(), 1)])
    check(ns['call_fwd_int'], [(10,), (20,)], [(10**30,)])
    check(ns['call_mut_fwd'], [lambda: (box_cls(3),)], [lambda: (boom_cls(),)])
    check(ns['call_self_kw'], [()], [])
    check(ns['self_kw'], [()], [])


def test_issubclass_tuple_abc_caching_and_invalidation():
    """
    `ll_issubclass` unpacks tuple targets so ABC / `_SpecialGenericAlias` members populate the ABC cache on fallback,
    eliminating repeated cold fallbacks and deopts on `issubclass(cls, (Sequence, list, ...))` while preserving
    custom-metaclass semantics, left-to-right short-circuiting, and `register()` invalidation.
    """

    src = """
import abc
import collections.abc
import typing as ta

class Plain:
    pass

class RegTarget:
    pass

class MyAbc(abc.ABC):
    @abc.abstractmethod
    def marker(self):
        raise NotImplementedError

SEQ_TUP = (collections.abc.Sequence, list, tuple, set, frozenset)
SGA_TUP = (ta.Sequence, list, tuple)
ABC_TUP = (MyAbc, int)

def check_seq(c):
    return issubclass(c, SEQ_TUP)

def check_sga(c):
    return issubclass(c, SGA_TUP)

def check_abc_helper(c):
    return issubclass(c, ABC_TUP)

def call_check_abc(c):
    return check_abc_helper(c)
"""
    ns: dict[str, ta.Any] = {}
    exec(compile(src, '<test_issubclass_tuple_abc>', 'exec'), ns)
    plain_cls = ns['Plain']
    reg_target = ns['RegTarget']
    my_abc = ns['MyAbc']

    with hir_session():
        drive(ns['check_seq'], [(int,), (list,), (plain_cls,)])
        drive(ns['check_sga'], [(int,), (list,), (plain_cls,)])
        drive(ns['check_abc_helper'], [(reg_target,), (int,)])
        drive(ns['call_check_abc'], [(reg_target,), (int,)])

        assert 'IsSubclassKnown' in graph_of(ns['call_check_abc'])
        # Warm once so tuple ABC entries are populated, then verify zero further deopts.
        assert ns['check_seq'](plain_cls) is False
        assert ns['check_seq'](int) is False
        assert ns['check_seq'](list) is True
        assert ns['check_sga'](plain_cls) is False
        assert ns['call_check_abc'](reg_target) is False
        assert ns['call_check_abc'](int) is True

        before_seq = (api.get_code_state(ns['check_seq']) or {}).get('deopts', 0)
        before_abc = (api.get_code_state(ns['call_check_abc']) or {}).get('deopts', 0)
        for _ in range(30):
            assert ns['check_seq'](int) is False
            assert ns['check_seq'](plain_cls) is False
            assert ns['check_seq'](list) is True
            assert ns['check_sga'](plain_cls) is False
            assert ns['call_check_abc'](reg_target) is False
            assert ns['call_check_abc'](int) is True
        after_seq = (api.get_code_state(ns['check_seq']) or {}).get('deopts', 0)
        after_abc = (api.get_code_state(ns['call_check_abc']) or {}).get('deopts', 0)
        assert after_seq == before_seq, f'unexpected deopts on check_seq: {after_seq - before_seq}'
        assert after_abc == before_abc, f'unexpected deopts on call_check_abc: {after_abc - before_abc}'

        # Dynamic ABC.register invalidates cached negative tuple answer cleanly.
        my_abc.register(reg_target)
        assert ns['call_check_abc'](reg_target) is True
        assert ns['check_abc_helper'](reg_target) is True

    check(ns['check_seq'], [(int,), (list,), (plain_cls,)], [(str,), (dict,), (42,)])
    check(ns['check_sga'], [(int,), (list,), (plain_cls,)], [(str,), (42,)])
    check(ns['call_check_abc'], [(reg_target,), (int,)], [(plain_cls,), (42,)])


def test_abc_cache_four_way_collision_does_not_deopt():
    """
    4-way set-associative `ABC_YES`/`ABC_NO` buckets hold up to 4 colliding `(type, ABC)` pairs without ping-pong
    evictions or deopt storms on spliced `IsSubclassKnown` calls, and still invalidate cleanly on `ABC.register()`.
    """

    import abc  # noqa: PLC0415
    import collections.abc  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415
    from ...llpy.lib.typechecks import _CACHE_HASH_MUL  # noqa: PLC0415
    from ...llpy.lib.typechecks import ABC_SHIFT  # noqa: PLC0415
    from ...llpy.rtconsts import ABC_NO_ADDR  # noqa: PLC0415
    from ...llpy.rtconsts import ABC_YES_ADDR  # noqa: PLC0415

    assert ABC_YES_ADDR % 64 == 0
    assert ABC_NO_ADDR % 64 == 0

    hash_mul = int(_CACHE_HASH_MUL)
    mask64 = (1 << 64) - 1

    def abc_bucket(tp: type, cls: type) -> int:
        tv = _rt.type_version(tp)
        cv = _rt.type_version(cls)
        assert tv and cv
        key = (tv << 32) | cv
        return ((key * hash_mul) & mask64) >> ABC_SHIFT

    class MyAbc(abc.ABC):
        @abc.abstractmethod
        def marker(self):
            raise NotImplementedError

    # Force 4 distinct negative `(type, ABC)` pairs into the exact same bucket as `(int, Sequence)`.
    assert issubclass(int, collections.abc.Sequence) is False
    assert issubclass(int, MyAbc) is False
    target_bucket = abc_bucket(int, collections.abc.Sequence)

    colliding_seq_classes: list[type] = []
    colliding_abc_classes: list[type] = []
    for i in range(20000):
        c = type(f'_AbcCol{i}', (), {})
        assert issubclass(c, collections.abc.Sequence) is False
        if len(colliding_seq_classes) < 1 and abc_bucket(c, collections.abc.Sequence) == target_bucket:
            colliding_seq_classes.append(c)
        if len(colliding_abc_classes) < 2 and abc_bucket(c, MyAbc) == target_bucket:
            colliding_abc_classes.append(c)
        if len(colliding_seq_classes) == 1 and len(colliding_abc_classes) == 2:
            break

    assert len(colliding_seq_classes) == 1 and len(colliding_abc_classes) == 2
    plain_col = colliding_seq_classes[0]
    reg_col_a, reg_col_b = colliding_abc_classes
    assert (
        abc_bucket(int, collections.abc.Sequence) ==
        abc_bucket(plain_col, collections.abc.Sequence) ==
        abc_bucket(reg_col_a, MyAbc) ==
        abc_bucket(reg_col_b, MyAbc) ==
        target_bucket
    )

    src = """
def check_seq(c):
    return issubclass(c, SEQ_TUP)

def check_abc_helper(c):
    return issubclass(c, ABC_TUP)

def call_check_abc(c):
    return check_abc_helper(c)
"""
    ns: dict[str, ta.Any] = {
        'SEQ_TUP': (collections.abc.Sequence, list, tuple),
        'ABC_TUP': (MyAbc, int),
    }
    exec(compile(src, '<test_abc_cache_four_way_collision>', 'exec'), ns)

    with hir_session():
        drive(ns['check_seq'], [(int,), (plain_col,)])
        drive(ns['check_abc_helper'], [(reg_col_a,), (reg_col_b,)])
        drive(ns['call_check_abc'], [(reg_col_a,), (reg_col_b,)])

        assert 'IsSubclassKnown' in graph_of(ns['call_check_abc'])
        assert ns['check_seq'](int) is False
        assert ns['check_seq'](plain_col) is False
        assert ns['call_check_abc'](reg_col_a) is False
        assert ns['call_check_abc'](reg_col_b) is False

        before_seq = (api.get_code_state(ns['check_seq']) or {}).get('deopts', 0)
        before_abc = (api.get_code_state(ns['call_check_abc']) or {}).get('deopts', 0)
        for _ in range(30):
            assert ns['check_seq'](int) is False
            assert ns['check_seq'](plain_col) is False
            assert ns['call_check_abc'](reg_col_a) is False
            assert ns['call_check_abc'](reg_col_b) is False
        after_seq = (api.get_code_state(ns['check_seq']) or {}).get('deopts', 0)
        after_abc = (api.get_code_state(ns['call_check_abc']) or {}).get('deopts', 0)
        assert after_seq == before_seq, f'unexpected deopts on check_seq: {after_seq - before_seq}'
        assert after_abc == before_abc, f'unexpected deopts on call_check_abc: {after_abc - before_abc}'

        # `register()` invalidates the bucket cleanly and flips `reg_col_a` from False to True; registering `reg_col_b`
        # too verifies colliding `ABC_YES` entries coexist in the same bucket with zero deopts.
        MyAbc.register(reg_col_a)
        assert ns['call_check_abc'](reg_col_a) is True
        assert ns['call_check_abc'](reg_col_b) is False
        assert ns['check_seq'](plain_col) is False

        MyAbc.register(reg_col_b)
        assert ns['call_check_abc'](reg_col_a) is True
        assert ns['call_check_abc'](reg_col_b) is True
        before_yes = (api.get_code_state(ns['call_check_abc']) or {}).get('deopts', 0)
        for _ in range(30):
            assert ns['call_check_abc'](reg_col_a) is True
            assert ns['call_check_abc'](reg_col_b) is True
            assert ns['check_seq'](plain_col) is False
        after_yes = (api.get_code_state(ns['call_check_abc']) or {}).get('deopts', 0)
        assert after_yes == before_yes, f'unexpected deopts on colliding ABC_YES: {after_yes - before_yes}'
