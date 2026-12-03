# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Milestone 2 tests: pure BuildTuple / BuildList / ListAppend, typed UnpackSequence (tuple & list),
inline CopyFreeVars, spliced inline list comprehensions (LOAD_FAST_AND_CLEAR), and lazy GuardNoFrameObject.
"""
import sys
import threading
import typing as ta

import pytest

from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
import sys


def make_tuple_mixed(a, b, n):
    c = n + 1
    d = n > 0
    e = n + 0.5
    return (a, b, c, d, e, a + b)


def make_list_mixed(a, b, n):
    c = n + 1
    return [a, b, c, [a, n]]


def make_big_tuple(x):
    return (x, x + 1, x + 2, x + 3, x + 4, x + 5, x + 6, x + 7, x + 8)


def _pair(x):
    return (x + 1, x * 2)


def caller_spliced_tuple_unpack(x):
    a, b = _pair(x)
    return a * 10 + b


def unpack_tuple_3(t):
    a, b, c = t
    return (c, b, a)


def unpack_list_3(xs):
    a, b, c = xs
    return [c, b, a]


def unpack_nested(p):
    (a, b), c = p
    return a + b + c


def unpack_empty(seq):
    () = seq
    return 1


def list_comp_top(xs):
    return [x * 2 for x in xs if x > 0]


def _drop_empties(parts):
    return [p for p in parts if p]


def caller_drop_empties(parts):
    kept = _drop_empties(parts)
    return len(kept), kept


def _comp_shadow_outer(xs):
    x = 'outer'
    out = [x + 1 for x in xs]
    return (x, out)


def caller_comp_shadow_outer(xs):
    return _comp_shadow_outer(xs)


def _comp_shadow_exc(xs):
    x = 'preserved'
    try:
        out = [10 // x for x in xs]
    except ZeroDivisionError:
        return (x, 'zero')
    return (x, out)


def caller_comp_shadow_exc(xs):
    return _comp_shadow_exc(xs)


def _comp_unbound_after(xs, flag):
    if flag:
        x = 99
    out = [x + 1 for x in xs]
    return x


def caller_comp_unbound_after(xs, flag):
    return _comp_unbound_after(xs, flag)


def make_adder(a, b, c):
    def add(x):
        return x + a + b + c
    return add


def make_counter(start):
    n = start

    def inc(step):
        nonlocal n
        n = n + step
        return n

    def read():
        return n

    return inc, read


def opaque_step(v):
    for _ in range(1):
        pass
    return v + 1


def chain_calls(x):
    a = opaque_step(x)
    b = opaque_step(a)
    return opaque_step(b)


def trailing_call(x):
    y = x + 1
    return opaque_step(y)


def mutate_caller(name, val):
    for _ in range(1):
        pass
    f = sys._getframe(1)
    f.f_locals[name] = val
    return 0


def read_after_call(x, fn):
    y = x + 10
    fn('y', 999)
    return y + 1


def read_pair_after_call(x, fn):
    a = x + 1
    b = x + 2
    fn('b', 500)
    return a + b


def overwrite_after_call(x, fn):
    a = x + 1
    b = x + 2
    fn('a', 100)
    a = x + 3
    return a + b


def loop_mutated_local(n, fn):
    total = 0
    k = 1
    for i in range(n):
        fn('k', i + 10)
        total += k
    return total


def noop_fn(name, val):
    for _ in range(1):
        pass
    return 0
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_containers_and_guards'}
    exec(compile(_SRC, '<paal_hir_containers_and_guards>', 'exec'), ns)  # noqa: S102
    return ns


def test_graph_shapes() -> None:
    ns = _ns()
    with hir_session():
        # 1. Pure BuildTuple / BuildList, zero Generic, zero GuardNoFrameObject.
        drive(ns['make_tuple_mixed'], [('a', 'b', 3)])
        g_t = graph_of(ns['make_tuple_mixed'])
        assert 'BuildTuple' in g_t and 'Generic BUILD_TUPLE' not in g_t and 'GuardNoFrameObject' not in g_t, g_t

        drive(ns['make_list_mixed'], [('a', 'b', 3)])
        g_l = graph_of(ns['make_list_mixed'])
        assert 'BuildList' in g_l and 'Generic BUILD_LIST' not in g_l and 'GuardNoFrameObject' not in g_l, g_l

        # 2. Pure UnpackSequence (tuple + list) and spliced tuple producer + unpacker.
        drive(ns['unpack_tuple_3'], [((1, 2, 3),)])
        g_ut = graph_of(ns['unpack_tuple_3'])
        assert 'GuardTupleLen' in g_ut and 'TupleItem' in g_ut and 'Generic UNPACK_SEQUENCE' not in g_ut, g_ut

        drive(ns['unpack_list_3'], [([1, 2, 3],)])
        g_ul = graph_of(ns['unpack_list_3'])
        assert 'UnpackList' in g_ul and 'UnpackItem' in g_ul and 'Generic UNPACK_SEQUENCE' not in g_ul, g_ul

        drive(ns['caller_spliced_tuple_unpack'], [(4,)])
        g_sp = graph_of(ns['caller_spliced_tuple_unpack'])
        assert 'GuardFunction _pair' in g_sp and 'Call ' not in g_sp and 'CallKnown' not in g_sp, g_sp
        assert 'BuildTuple' not in g_sp and 'TupleItem' in g_sp and 'Generic UNPACK_SEQUENCE' not in g_sp, g_sp

        # 3. Pure ListAppend top-level and spliced inline list comprehension (_drop_empties).
        drive(ns['list_comp_top'], [([-1, 2, 0, 5],)])
        g_lc = graph_of(ns['list_comp_top'])
        assert 'ListAppend' in g_lc and 'Generic LIST_APPEND' not in g_lc, g_lc

        drive(ns['caller_drop_empties'], [(['a', '', 'b', ''],)])
        g_de = graph_of(ns['caller_drop_empties'])
        assert 'GuardFunction _drop_empties' in g_de and 'Call ' not in g_de and 'CallKnown' not in g_de, g_de
        assert 'ListAppend' in g_de and 'Generic LIST_APPEND' not in g_de, g_de

        # 4. Inline CopyFreeVars (no Generic COPY_FREE_VARS).
        adder = ns['make_adder'](1, 2, 3)
        drive(adder, [(10,)])
        g_cl = graph_of(adder)
        assert 'CopyFreeVars' in g_cl and 'Generic COPY_FREE_VARS' not in g_cl, g_cl

        # 5. Lazy GuardNoFrameObject: 0 for back-to-back calls & trailing call; present when reading cached local.
        drive(ns['chain_calls'], [(5,)])
        g_ch = graph_of(ns['chain_calls'])
        assert 'GuardNoFrameObject' not in g_ch, g_ch

        drive(ns['trailing_call'], [(5,)])
        g_tr = graph_of(ns['trailing_call'])
        assert 'GuardNoFrameObject' not in g_tr, g_tr

        drive(ns['read_after_call'], [(5, ns['noop_fn'])])
        g_rd = graph_of(ns['read_after_call'])
        assert 'GuardNoFrameObject' in g_rd, g_rd


def test_matches_interpreter_and_refcounts(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    adder = ns['make_adder'](10, 20, 30)
    noop_fn = ns['noop_fn']
    mutate_caller = ns['mutate_caller']

    cases: list[tuple[ta.Callable[..., ta.Any], list, list]] = [
        (ns['make_tuple_mixed'], [('a', 'b', 3)], [('x', 'y', -2), ('', 'z', 0)]),
        (ns['make_list_mixed'], [('a', 'b', 3)], [('', 'z', 0), ('hi', '!', -5)]),
        (ns['make_big_tuple'], [(1,)], [(10,), (-3,)]),
        (ns['caller_spliced_tuple_unpack'], [(4,)], [(0,), (-7,), (2.5,)]),
        (
            ns['unpack_tuple_3'],
            [((1, 2, 3),)],
            [(('a', 'b', 'c'),), ([4, 5, 6],), ((1, 2),), ((1, 2, 3, 4),), lambda: (iter([7, 8, 9]),), (42,)],
        ),
        (
            ns['unpack_list_3'],
            [([1, 2, 3],)],
            [(['a', 'b', 'c'],), ((4, 5, 6),), ([1, 2],), ([1, 2, 3, 4],), lambda: (iter([7, 8, 9]),), (42,)],
        ),
        (ns['unpack_nested'], [(((1, 2), 3),)], [(([4, 5], 6),), (((1,), 2),)]),
        (ns['unpack_empty'], [((),)], [([],), ((1,),)]),
        (ns['list_comp_top'], [([-1, 2, 0, 5],)], [([],), ([-3, -2],), ((1, 2, 3),)]),
        (ns['caller_drop_empties'], [(['a', '', 'b', ''],)], [([],), (['', ''],), (('x', '', 'y'),)]),
        (ns['caller_comp_shadow_outer'], [([1, 2, 3],)], [([],), ([10],)]),
        (ns['caller_comp_shadow_exc'], [([1, 2, 5],)], [([2, 0, 5],), ([0],), ([],)]),
        (adder, [(1,)], [(0,), (-50,)]),
        (ns['chain_calls'], [(5,)], [(0,), (-3,)]),
        (ns['trailing_call'], [(5,)], [(0,), (-3,)]),
        (ns['read_after_call'], [(5, noop_fn)], [(5, mutate_caller), (0, mutate_caller)]),
        (ns['read_pair_after_call'], [(5, noop_fn)], [(5, mutate_caller), (10, mutate_caller)]),
        (ns['overwrite_after_call'], [(5, noop_fn)], [(5, mutate_caller), (10, mutate_caller)]),
        (ns['loop_mutated_local'], [(4, noop_fn)], [(4, mutate_caller), (0, mutate_caller)]),
    ]
    for fn, typical, others in cases:
        check(fn, typical, others)


def test_closure_cell_mutation_and_unbound_comp_var() -> None:
    ns = _ns()
    inc, read = ns['make_counter'](10)
    with hir_session():
        drive(inc, [(1,)])
        drive(read, [()])
        assert read() == inc(0)
        before = read()
        assert inc(5) == before + 5
        assert read() == before + 5
        assert inc(-3) == before + 2
        assert read() == before + 2

        # Spliced comprehension preserves bound outer local and leaves unbound local unbound.
        drive(ns['caller_comp_unbound_after'], [([1, 2], True)])
        assert ns['caller_comp_unbound_after']([1, 2], True) == 99
        with pytest.raises(UnboundLocalError):
            ns['caller_comp_unbound_after']([1, 2], False)


def test_spliced_comp_exception_traceback() -> None:
    def boom_comp(xs):
        return [10 // x for x in xs]

    def caller(xs):
        return boom_comp(xs)

    def tb_names(fn, arg):
        try:
            fn(arg)
        except ZeroDivisionError:
            tb = sys.exc_info()[2]
            out = []
            while tb is not None:
                out.append(tb.tb_frame.f_code.co_name)
                tb = tb.tb_next
            return out[1:]
        raise AssertionError('did not raise')

    want = tb_names(caller, [2, 0])
    with hir_session():
        drive(caller, [([1, 2, 5],)])
        assert tb_names(caller, [2, 0]) == want
    assert want == ['caller', 'boom_comp']


def test_copy_free_vars_with_cellvar_param() -> None:
    # A method with both a freevar (__class__ from super()) and a parameter cellvar (self captured by a genexpr):
    # COPY_FREE_VARS base must be nlocalsplus - oparg, not co_nlocals + len(co_cellvars).
    class Base:
        def __init__(self, xs):
            self.base = len(xs)

    class Sub(Base):
        def __init__(self, xs):
            super().__init__(xs)
            self.items = tuple(self._tag(x) for x in xs)

        def _tag(self, x):
            return x + self.base

    def make(xs):
        s = Sub(xs)
        return s.base, s.items

    check(make, [([1, 2, 3],)], [([],), ([10],)])
    with hir_session():
        drive(make, [([1, 2, 3],)])
        g = graph_of(Sub.__init__)
        assert 'CopyFreeVars' in g and 'Generic COPY_FREE_VARS' not in g, g


def test_list_extend_pure_and_fallback() -> None:
    def unpack_lists(a, b, c):
        return [0, *a, *b, *c, 9]

    def extend_method(xs, ys):
        out = [1]
        if len(xs) >= 0:
            out.extend(xs)
        out.extend(ys)
        return out

    def extend_tuple_literal(a, b):
        out = [a]
        out.extend((b, a + b))
        return out

    def _spliced_varargs(*args):
        return [0, *args]

    def call_spliced_varargs(a, b):
        return _spliced_varargs(a, b)

    check(
        unpack_lists,
        [([1, 2], (3, 4), [])],
        [([], (), [5]), lambda: ((x for x in range(3)), [7], ()), ([1], 'ab', ())],
    )
    check(
        extend_method,
        [([2, 3], (4, 5))],
        [([], ()), lambda: ([7], (x * 2 for x in range(3))), ('xy', ())],
    )
    check(extend_tuple_literal, [(3, 4)], [(0, 1), (-2, 5)])
    check(call_spliced_varargs, [(3, 4)], [(0, 1), ('x', 'y')])

    with hir_session():
        drive(unpack_lists, [([1, 2], (3, 4), [])])
        g1 = graph_of(unpack_lists)
        assert 'ListExtend' in g1 and 'Generic LIST_EXTEND' not in g1, g1
        drive(extend_method, [([2, 3], (4, 5))])
        g2 = graph_of(extend_method)
        assert 'ListExtend' in g2, g2
        drive(extend_tuple_literal, [(3, 4)])
        g3 = graph_of(extend_tuple_literal)
        assert 'ListExtend' in g3, g3
        drive(call_spliced_varargs, [(3, 4)])
        g4 = graph_of(call_spliced_varargs)
        assert 'ListAppend' in g4 and 'ListExtend' not in g4, g4


def test_store_dict_item_pure_and_fallback() -> None:
    class BadKey:
        def __init__(self, v):
            self.v = v

        def __hash__(self):
            return hash(self.v)

        def __eq__(self, other):
            return isinstance(other, BadKey) and self.v == other.v

    def fill_str_dict(n):
        d = {}
        for i in range(n):
            k = f'k{i}'
            d[k] = i
        d['k0'] = 999
        del d['k1']
        d['k_reused'] = 777
        return d

    def put_any(d, k, v):
        d[k] = v
        return d[k]

    check(fill_str_dict, [(12,), (3,)], [(2,), (25,)])
    check(
        put_any,
        [lambda: ({}, 'a', 1), lambda: ({'a': 0}, 'a', 2), lambda: ({'a': 0}, 5, 10)],
        [lambda: ({}, BadKey(1), 99), lambda: ({BadKey(1): 1}, BadKey(1), 42)],
    )

    with hir_session():
        drive(fill_str_dict, [(12,)])
        g = graph_of(fill_str_dict)
        assert 'StoreDictItem' in g, g
        assert fill_str_dict(20)['k0'] == 999
        assert fill_str_dict(20)['k_reused'] == 777

    # Also test KeyError landing returning a watched global (handler_unseen_globals), plus rebind & delete.
    src = """
FALLBACK = 'default_val'


def lookup(d, k):
    try:
        return d[k]
    except KeyError:
        return FALLBACK
"""
    ns: dict = {'__name__': 'paal_hir_keyerror_global'}
    exec(compile(src, '<hir-keyerror-global>', 'exec'), ns)  # noqa: S102
    lookup = ns['lookup']
    check(lookup, [({'a': 1}, 'a'), ({'a': 1}, 'missing')], [({}, 'x')])
    with hir_session():
        drive(lookup, [({'a': 1}, 'a'), ({'a': 1}, 'missing')])
        gl = graph_of(lookup)
        assert 'DictItem or land in' in gl, gl
        assert lookup({'a': 1}, 'missing') == 'default_val'
        ns['FALLBACK'] = 'updated'
        assert lookup({'a': 1}, 'missing') == 'updated'
        del ns['FALLBACK']
        with pytest.raises(NameError) as ei:
            lookup({'a': 1}, 'missing')
        assert isinstance(ei.value.__context__, KeyError)


def test_compare_identity_const_and_in_callee_keyerror_landing() -> None:
    """
    1. `Compare(identity_side=...)`: comparing a polymorphic value with an immutable identity-eq constant (e.g. a
       sentinel class like `EndArray`, or `None`) runs an inline fast path without `PyObject_RichCompare`, while
       falling back cleanly to custom `__eq__` / `__ne__` (including raising ones).
    2. In-callee `KeyError` `Landing`: a `DictItem` inside a single-level spliced callee under the caller's
       `except KeyError:` elides the exception and closes callee drops cleanly.
    """

    c_src = """
class MarkerMeta(type):
    pass


class Sentinel(metaclass=MarkerMeta):
    pass


class OtherSentinel(metaclass=MarkerMeta):
    pass


def is_not_sentinel(x):
    return 1 if x != Sentinel else 0


def is_sentinel_left(x):
    return 1 if Sentinel == x else 0
"""
    c_ns: dict = {'__name__': 'paal_hir_compare_id'}
    exec(compile(c_src, '<hir-compare-id>', 'exec'), c_ns)  # noqa: S102
    sentinel_cls = c_ns['Sentinel']
    other_sentinel = c_ns['OtherSentinel']
    is_not_sentinel = c_ns['is_not_sentinel']
    is_sentinel_left = c_ns['is_sentinel_left']

    class CustomEq:
        __hash__ = None  # type: ignore[assignment]

        def __init__(self, match: bool, boom: bool = False) -> None:
            self.match = match
            self.boom = boom

        def __eq__(self, other: object) -> bool:
            if self.boom:
                raise RuntimeError('eq boom')
            return self.match

        def __ne__(self, other: object) -> bool:
            if self.boom:
                raise RuntimeError('ne boom')
            return not self.match

    check(
        is_not_sentinel,
        [(sentinel_cls,), (other_sentinel,), ('abc',), (42,), (3.5,), (True,), (None,), (CustomEq(False),)],
        [(CustomEq(True),), (CustomEq(False, boom=True),)],
    )
    check(
        is_sentinel_left,
        [(sentinel_cls,), (other_sentinel,), ('abc',), (42,), (CustomEq(False),)],
        [(CustomEq(True),), (CustomEq(False, boom=True),)],
    )

    with hir_session():
        drive(is_not_sentinel, [(sentinel_cls,), ('abc',), (42,), (other_sentinel,)])
        g_ne = graph_of(is_not_sentinel)
        assert 'Compare 3 bool id' in g_ne, g_ne
        assert is_not_sentinel(sentinel_cls) == 0
        assert is_not_sentinel('abc') == 1
        assert is_not_sentinel(other_sentinel) == 1
        assert is_not_sentinel(CustomEq(True)) == 0
        assert is_not_sentinel(CustomEq(False)) == 1
        with pytest.raises(RuntimeError, match='ne boom'):
            is_not_sentinel(CustomEq(False, boom=True))

        drive(is_sentinel_left, [(sentinel_cls,), ('abc',), (42,)])
        g_eq = graph_of(is_sentinel_left)
        assert 'Compare 2 bool id' in g_eq, g_eq
        assert is_sentinel_left(sentinel_cls) == 1
        assert is_sentinel_left('abc') == 0
        assert is_sentinel_left(CustomEq(True)) == 1
        with pytest.raises(RuntimeError, match='eq boom'):
            is_sentinel_left(CustomEq(False, boom=True))

    # 2. In-callee KeyError Landing inside a spliced helper with owned callee temporaries.
    class Holder:
        def __init__(self, d: dict) -> None:
            self._dct = d

        def _get_raw(self, k):
            tmp = (k, 1)
            return self._dct[tmp[0]]

        def get(self, k, default=None):
            try:
                return self._get_raw(k)
            except KeyError:
                return default

    h = Holder({'a': 10, 'b': 20})
    check(h.get, [('a', -1), ('missing', -1), ('b', -1)], [(123, -1)])
    with hir_session():
        drive(h._get_raw, [('a',), ('b',)])  # noqa: SLF001
        drive(h.get, [('a', -1), ('missing', -1), ('b', -1)])
        g_get = graph_of(h.get)
        assert ' in _get_raw@' in g_get and 'DictItem or land in' in g_get, g_get
        assert h.get('a', -1) == 10
        assert h.get('missing', -1) == -1
        assert h.get('b', -1) == 20


def test_immutable_type_vectorcall_direct() -> None:
    """Calls to immutable built-in C types (`int`, `float`, `dict`, `list`, `enumerate`) dispatch directly via vc."""

    def parse_and_build(s, pairs):
        n = int(s)
        f = float(s)
        d = dict(pairs)
        items = list(enumerate(d))
        return n, f, d, items

    check(
        parse_and_build,
        [('42', [('a', 1), ('b', 2)]), ('0', [('x', 9)])],
        [('not_an_int', [('a', 1)]), ('3', 123)],
    )
    with hir_session(direct_entries=True):
        drive(parse_and_build, [('42', [('a', 1), ('b', 2)]), ('7', [('x', 9)])])
        g = graph_of(parse_and_build)
        assert ' vc' in g, g
        assert parse_and_build('15', [('k', 3)]) == (15, 15.0, {'k': 3}, [(0, 'k')])
        with pytest.raises(ValueError, match='invalid literal'):
            parse_and_build('bad', [])


def test_wave5_keyerror_landing_int_update_and_scalar_store_soundness() -> None:
    """
    Wave 5: `handler_unseen_info` allows pure int local updates (`except KeyError: n -= 1`) and single-write
    finalizer-free local stores (`except KeyError: x = default`) to elide `KeyError` via `Landing` while preserving
    outer `sys.exc_info()`, big-int overflow semantics, and `__context__` when operands are not `int`.
    """

    src = """
import sys

SPARSE = {i: i for i in range(0, 40, 2)}


def sum_sparse(ks, init=0):
    n = init
    for k in ks:
        try:
            n += SPARSE[k]
        except KeyError:
            n -= 1
    return n


def lookup_or_default(d, k):
    x = None
    try:
        x = d[k]
    except KeyError:
        x = -1
    return x


def nested_outer_exc(d, ks):
    try:
        raise ValueError('outer')
    except ValueError:
        n = 0
        for k in ks:
            try:
                n += d[k]
            except KeyError:
                n -= 1
        return n, sys.exc_info()[0]
"""
    ns: dict = {'__name__': 'paal_hir_wave5_keyerror_landing'}
    exec(compile(src, '<hir-wave5-keyerror-landing>', 'exec'), ns)  # noqa: S102
    sum_sparse = ns['sum_sparse']
    lookup_or_default = ns['lookup_or_default']
    nested_outer_exc = ns['nested_outer_exc']

    keys = list(range(40))
    check(sum_sparse, [(keys,), (keys, 10)], [(keys, -(1 << 60)), ([1], 'not_an_int')])
    check(lookup_or_default, [({'a': 1}, 'a'), ({'a': 1}, 'b')], [({}, 'z')])
    check(nested_outer_exc, [({0: 5, 2: 7}, [0, 1, 2, 3])], [({}, [9])])

    with hir_session(direct_entries=True):
        drive(sum_sparse, [(keys,), (keys, 5)])
        gs = graph_of(sum_sparse)
        assert 'DictItem or land in' in gs, gs
        assert sum_sparse(keys) == sum(i if i % 2 == 0 else -1 for i in keys)
        # Big-int overflow inside elided handler must produce exact result.
        big = -(1 << 60)
        assert sum_sparse([1, 3, 5], big) == big - 3
        # Non-int `init`: must NOT unsafely elide; TypeError must preserve KeyError as __context__.
        with pytest.raises(TypeError) as ei:
            sum_sparse([1], 'bad')
        assert isinstance(ei.value.__context__, KeyError)

        drive(lookup_or_default, [({'a': 1}, 'a'), ({'a': 1}, 'b')])
        gl = graph_of(lookup_or_default)
        assert 'DictItem or land in' in gl, gl
        assert lookup_or_default({'a': 1}, 'b') == -1

        drive(nested_outer_exc, [({0: 5, 2: 7}, [0, 1, 2, 3])])
        assert nested_outer_exc({0: 5, 2: 7}, [0, 1, 2, 3]) == (10, ValueError)
        # Also run elided `sum_sparse` inside an active `except ValueError:` to prove outer `sys.exc_info()` survives.
        try:
            raise ValueError('outer')
        except ValueError:
            got = sum_sparse([0, 1, 2, 3])
            assert got == 0
            assert sys.exc_info()[0] is ValueError


def test_truth_float_and_polymorphic_number_truth() -> None:
    """
    `Truth(float)` and `Rep.FLOAT` truthiness: +0.0 and -0.0 are False, while finite non-zero,
    subnormal, +/-inf, and NaN are all True; polymorphic `int | float` and `float | None` TO_BOOL
    must lower without `Leaf TO_BOOL`.
    """

    def is_nonzero_float(x: float) -> bool:
        return bool(x)

    def branch_num(x: object) -> int:
        if x:
            return 1
        return 0

    def branch_unboxed_float(a: float, b: float) -> int:
        d = a - b
        if d:
            return 1
        return 0

    with hir_session(direct_entries=True):
        drive(is_nonzero_float, [(1.5,), (0.0,)])
        gf = graph_of(is_nonzero_float)
        assert 'Truth float' in gf and 'Leaf ' not in gf, gf
        assert is_nonzero_float(0.0) is False
        assert is_nonzero_float(-0.0) is False
        assert is_nonzero_float(1.5) is True
        assert is_nonzero_float(-1.5) is True
        assert is_nonzero_float(5e-324) is True
        assert is_nonzero_float(float('inf')) is True
        assert is_nonzero_float(float('-inf')) is True
        assert is_nonzero_float(float('nan')) is True

        drive(branch_num, [(1.5,), (0.0,), (1,), (0,)])
        gn = graph_of(branch_num)
        assert 'Truth float' in gn and 'Truth int' in gn and 'Leaf TO_BOOL' not in gn, gn
        for val, exp in (
                (0, 0), (1, 1), (-5, 1), (0.0, 0), (-0.0, 0),
                (5e-324, 1), (float('nan'), 1), (float('inf'), 1),
        ):
            assert branch_num(val) == exp

        drive(branch_unboxed_float, [(2.0, 1.0), (1.0, 1.0)])
        assert branch_unboxed_float(1.0, 1.0) == 0
        assert branch_unboxed_float(-0.0, 0.0) == 0
        assert branch_unboxed_float(float('nan'), 0.0) == 1
        assert branch_unboxed_float(1.0, 2.0) == 1


def test_contains_set_empty_fastpath_and_ft_lockfree_dict_reads() -> None:
    """
    `Contains(set)` inline empty-set fast path (scalar pure keys only — unhashable tuples must still raise
    TypeError even on an empty set), plus multithreaded free-threaded lock-free owned-dict reads (`ob_tid == tid`
    with `GC_BITS_SHARED == 0` while multiple threads run concurrently).
    """

    def in_set_int(x: int, s: set[int]) -> tuple[bool, bool]:
        return (x in s), (x not in s)

    def in_set_any(x: object, s: set[object]) -> bool:
        return x in s

    def lookup_owned_dict(d: dict[str, int], keys: tuple[str, ...]) -> int:
        acc = 0
        for k in keys:
            if k in d:
                acc += d[k]
        return acc

    with hir_session(direct_entries=True):
        drive(in_set_int, [(1, set()), (2, {1, 2, 3})])
        gs = graph_of(in_set_int)
        assert 'Contains set' in gs and 'Contains not set' in gs, gs
        assert in_set_int(1, set()) == (False, True)
        assert in_set_int(2, {1, 2, 3}) == (True, False)
        assert in_set_int(9, {1, 2, 3}) == (False, True)

        drive(in_set_any, [((1, 2), set()), ((1, 2), {(1, 2)})])
        assert in_set_any((1, 2), set()) is False
        assert in_set_any((1, 2), {(1, 2)}) is True
        with pytest.raises(TypeError):
            in_set_any(([1],), set())

        # Multithreaded free-threaded test: each thread creates its own non-shared dict (`refcnt >= 2`,
        # `ob_tid == tid`, `GC_BITS_SHARED == 0`) while other threads run concurrently (`st_head == 0`).
        keys = ('alpha', 'beta', 'gamma', 'delta', 'missing')
        drive(lookup_owned_dict, [({'alpha': 1, 'beta': 2, 'gamma': 3}, keys)])

        errors: list[BaseException] = []
        barrier = threading.Barrier(4)

        def worker(tid_i: int) -> None:
            try:
                local_d = {'alpha': tid_i, 'beta': tid_i + 1, 'gamma': tid_i + 2, 'delta': tid_i + 3}
                alias_d = local_d  # keep refcnt >= 2 so `is_unique_unlocked` is False under MT
                barrier.wait(timeout=10.0)
                expected = 4 * tid_i + 6
                for _ in range(500):
                    got = lookup_owned_dict(local_d, keys)
                    if got != expected:
                        raise AssertionError(f'expected {expected}, got {got}')
                assert alias_d is local_d
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30.0)
        assert not errors, errors
