# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Milestone 2 tests: pure BuildTuple / BuildList / ListAppend, typed UnpackSequence (tuple & list),
inline CopyFreeVars, spliced inline list comprehensions (LOAD_FAST_AND_CLEAR), and lazy GuardNoFrameObject.
"""
import sys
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
        assert 'BuildTuple' in g_sp and 'TupleItem' in g_sp and 'Generic UNPACK_SEQUENCE' not in g_sp, g_sp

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
