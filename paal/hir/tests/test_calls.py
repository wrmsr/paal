# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Calls as instructions of the graph (paal.hir.lifting.calls, ops.Call and its kinds): the site's one function
entered through its code's runtime state, a C function called directly, a builtin whose work is one step, and the
runtime's general call for everything else - each made with the frame in order, each followed by the interpreter's
own look at the eval breaker, each held to the interpreter on every way out.
"""
import textwrap
import typing as ta
import weakref

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
import weakref


def total(xs):
    # Cellvar keeps total un-spliced so tests of CallKnown exercise an out-of-line call.
    _ = lambda: xs  # noqa: E731
    n = 0
    for x in xs:
        n += x
    return n


def scaled(xs, k=2, extra=0):
    _ = lambda: xs  # noqa: E731
    n = extra
    for x in xs:
        n += x * k
    return n


def picky(xs):
    _ = lambda: xs  # noqa: E731
    for x in xs:
        if x < 0:
            raise ValueError(x)
    return len(xs)


class Acc:
    def __init__(self, start):
        self.n = start

    def add_all(self, xs):
        for x in xs:
            self.n += x
        return self.n

    def __call__(self, xs):
        return self.add_all(xs) + 1


class Loud:
    def __init__(self, n):
        self.n = n

    def __len__(self):
        if self.n < 0:
            raise ValueError('no length')
        return self.n

    def __bool__(self):
        if self.n == 99:
            raise KeyError('no truth')
        return self.n > 0


class Base:
    def __init__(self):
        self.made = True


class Plain(Base):
    def __init__(self, x):
        super().__init__()
        self.x = x


# one known function

def known(xs):
    return total(xs) + 1


def known_twice(xs, ys):
    return total(xs) - total(ys)


def known_nested(xs):
    return scaled(xs, total(xs))


def known_defaults(xs):
    return scaled(xs) + scaled(xs, 3) + scaled(xs, 3, 1)


def known_method(acc, xs):
    return acc.add_all(xs)


def known_raises(xs):
    return picky(xs)


def known_caught(xs):
    try:
        return picky(xs)
    except ValueError as e:
        return -e.args[0]


def known_caught_with_stack(xs, base):
    try:
        return base + picky(xs)
    except ValueError:
        return base


def known_in_loop(rows):
    n = 0
    for row in rows:
        n += total(row)
    return n


# C functions

def c_len(x):
    return len(x) + 1


def c_len_caught(x):
    try:
        return len(x)
    except (TypeError, ValueError) as e:
        return type(e).__name__


def c_append(xs, x):
    out = []
    out.append(x)
    out.append(xs)
    return out


def c_get(d, k):
    return d.get(k), d.get(k, 7)


def c_str(s, p):
    return s.startswith(p), s.upper(), s.split(p)


def c_builtins(xs):
    return sorted(xs), max(xs), min(xs), sum(xs), abs(xs[0])


def c_pop(d, k):
    try:
        return d.pop(k)
    except KeyError:
        return None


def c_join(parts):
    return ', '.join(parts)


def c_bound(xs, x):
    add = xs.append
    add(x)
    add(x)
    return len(xs)


def c_any_receiver(x, k):
    return x.count(k)


# one step in C

def one_bool(x):
    return bool(x)


def one_bool_caught(x):
    try:
        return bool(x)
    except KeyError:
        return 'no truth'


def one_weakref(x):
    r = weakref.ref(x)
    return r() is x


def one_weakref_dead(r):
    return r()


def one_init(x):
    return Plain(x).made


# everything else

def general_class(x):
    return Acc(x).n


def general_instance(acc, xs):
    return acc(xs)


def general_passed(f, x):
    return f(x)


def general_closure(k):
    def inner(x):
        return x + k
    return inner(2) + inner(3)


def general_raises(f, x):
    try:
        return f(x)
    except ZeroDivisionError:
        return 'div'
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_calls'}
    exec(compile(_SRC, '<hir-calls>', 'exec'), ns)  # noqa: S102
    return ns


class _Target:
    pass


def test_calls_are_the_interpreters_on_every_way_out() -> None:
    ns = _ns()
    acc, loud = ns['Acc'], ns['Loud']
    target = _Target()
    dead = weakref.ref(_Target())
    cases: list[tuple[str, list, list]] = [
        ('known', [([1, 2, 3],)], [([],), ((1.5, 2),), (None,)]),
        ('known_twice', [([1, 2], [3])], [([], []), ([1], None)]),
        ('known_nested', [([1, 2, 3],)], [([],), ([2.5],)]),
        ('known_defaults', [([1, 2],)], [([],), (None,)]),
        ('known_method', [lambda: (acc(1), [1, 2])], [lambda: (acc(1.5), [1]), lambda: (acc(0), None)]),
        ('known_raises', [([1, 2],)], [([1, -2],), (None,)]),
        ('known_caught', [([1, 2],), ([3, -4],)], [([],), (None,)]),
        ('known_caught_with_stack', [([1, 2], 10), ([3, -4], 10)], [([], 2.5), (None, 1)]),
        ('known_in_loop', [([[1, 2], [3]],)], [([],), ([[1], None],)]),
        ('c_len', [([1, 2],), ('abc',)], [({},), ((1,),), (loud(3),), (b'xy',)]),
        ('c_len_caught', [([1, 2],)], [(3,), (loud(-1),), (loud(4),)]),
        ('c_append', [([1], 2)], [(None, None)]),
        ('c_get', [({'a': 1}, 'a')], [({}, 'a'), ({1: 2}, []), (None, 1)]),
        ('c_str', [('abcab', 'b')], [('', 'b'), ('abc', ''), ('abc', 3)]),
        ('c_builtins', [([3, 1, 2],)], [([-1.5, 2],), ([],), ([1, 'a'],)]),
        ('c_pop', [lambda: ({'a': 1}, 'a')], [lambda: ({}, 'a'), lambda: ({}, [])]),
        ('c_join', [(['a', 'b'],)], [([],), (['a', 1],)]),
        ('c_bound', [lambda: ([1], 2)], [lambda: ([], None)]),
        ('c_any_receiver', [([1, 2, 1], 1), ('abca', 'a')], [((1, 1), 1), (b'aa', b'a'), (3, 1)]),
        ('one_bool', [([1],), (0,)], [(loud(2),), (loud(0),), (None,), (loud(99),)]),
        ('one_bool_caught', [([1],)], [(loud(99),), (loud(1),)]),
        ('one_weakref', [(target,)], [(3,)]),
        ('one_weakref_dead', [(weakref.ref(target),)], [(dead,), (len,)]),
        ('one_init', [(1,)], [('s',)]),
        ('general_class', [(1,)], [(None,)]),
        ('general_instance', [lambda: (acc(1), [1, 2])], [lambda: (acc(1), None)]),
        ('general_passed', [(len, [1]), (ns['total'], [1, 2])], [(str, 3), (3, 3), (ns['general_class'], 2)]),
        ('general_closure', [(1,)], [(2.5,), ('s',)]),
        ('general_raises', [(lambda x: 1 / x, 2)], [(lambda x: 1 / x, 0), (lambda x: x.y, 0)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


@pytest.mark.parametrize(('name', 'typical', 'op'), [
    ('known', [([1, 2, 3],)], 'CallKnown'),
    ('known_defaults', [([1, 2],)], 'CallKnown'),
    ('known_caught_with_stack', [([1, 2], 10)], 'CallKnown'),
    ('c_len', [([1, 2],), ('abc',)], 'CallBuiltin len'),
    ('c_join', [(['a', 'b'],)], 'CallC'),
    ('c_builtins', [([3, 1, 2],)], 'CallBuiltin sorted1'),
    ('c_bound', [lambda: ([1], 2)], 'CallC'),
    ('one_bool', [([1],), (0,)], 'CallBuiltin bool1'),
    ('general_passed', [(len, [1]), (str, 2)], 'Call '),
])
def test_the_call_is_an_instruction_of_the_graph(name, typical, op) -> None:
    fn = _ns()[name]
    with hir_session():
        drive(fn, typical)
        graph = graph_of(fn)
    assert op in graph and 'Generic CALL ' not in graph, graph
    if name not in ('c_join', 'c_bound'):
        assert 'CheckBreaker' in graph, graph


@pytest.mark.parametrize(('name', 'typical', 'op'), [
    ('c_len', [([1, 2],)], 'Length list'),
    ('one_bool', [([1],)], 'Truth list'),
])
def test_monomorphic_len_and_bool_lower_inline(name, typical, op) -> None:
    fn = _ns()[name]
    with hir_session():
        drive(fn, typical)
        graph = graph_of(fn)
    assert op in graph and 'CallBuiltin' not in graph and 'CheckBreaker' not in graph, graph


def test_a_constant_callable_is_not_asked_what_it_is() -> None:
    # a function read off a global is a constant behind its guard: the call asks for its code - which can be
    # assigned - and nothing else; a builtin read the same way is called by its address
    ns = _ns()
    with hir_session():
        drive(ns['known'], [([1, 2, 3],)])
        known = graph_of(ns['known'])
        drive(ns['c_builtins'], [([3, 1, 2],)])
        builtins = graph_of(ns['c_builtins'])
    assert 'exact' in known, known
    assert builtins.count('known') + builtins.count('CallBuiltin ') + builtins.count('IntAbs') >= 5, builtins


def test_a_function_given_other_code_is_called_with_it() -> None:
    # (the call's guard is on the code the function runs, read at each call: docs/73's finding, for calls)
    ns = _ns()
    known, total = ns['known'], ns['total']

    def other(xs):
        return 100

    with hir_session():
        drive(known, [([1, 2, 3],)])
        assert known([1, 2, 3]) == 7
        total.__code__ = other.__code__
        assert known([1, 2, 3]) == 101
        assert known([1, 2, 3]) == 101


def test_a_signal_during_a_call_is_raised_at_the_call() -> None:
    # the interpreter looks at the eval breaker as its CALL ends: a signal that arrived inside a C function is
    # raised there, inside the `try` around the call - not at the next loop's back-edge
    import signal

    src = """
import signal


def hit():
    signal.raise_signal(signal.SIGUSR1)
    return 1


def caught(n):
    try:
        n += hit()
    except RuntimeError:
        return 'inside'
    return n
"""
    ns: dict = {'__name__': 'paal_hir_calls_signal'}
    exec(compile(src, '<hir-calls-signal>', 'exec'), ns)  # noqa: S102
    fn = ns['caught']
    fired = [False]

    def handler(signum, frame):
        if fired[0]:
            raise RuntimeError('signal')

    old = signal.signal(signal.SIGUSR1, handler)
    try:
        with hir_session():
            drive(fn, [(1,)])
            assert fn(1) == 2
            fired[0] = True
            assert fn(1) == 'inside'
    finally:
        signal.signal(signal.SIGUSR1, old)


def test_arguments_and_results_keep_their_counts() -> None:
    # the window taken over by a callee, or lent to a C function and given up after: nothing leaks, nothing is
    # dropped twice (`check` holds reference counts under --hir-refs; this holds one object's here)
    import sys

    ns = _ns()
    fn = ns['c_get']
    key = 'a-key-of-its-own'
    d = {key: object()}
    with hir_session():
        drive(fn, [(d, key)])
        before = sys.getrefcount(d[key]), sys.getrefcount(key)
        for _ in range(200):
            fn(d, key)
        after = sys.getrefcount(d[key]), sys.getrefcount(key)
    assert before == after, (before, after)


def test_keyword_calls_are_the_interpreters_on_every_way_out() -> None:
    src = """
def scaled(xs, k=2, extra=0):
    n = extra
    for x in xs:
        n += x * k
    return n


def kw(xs):
    return scaled(xs, extra=1) + scaled(xs=xs, k=3) + scaled(xs, 4, extra=2)


def kw_builtin(xs):
    return sorted(xs, reverse=True), max(xs, default=None)


def kw_wrong(xs):
    try:
        return scaled(xs, nope=1)
    except TypeError as e:
        return str(e)


def kw_class(a, b):
    return dict(a=a, b=b), int('7', base=8)
"""
    ns: dict = {'__name__': 'paal_hir_calls_kw'}
    exec(compile(src, '<hir-calls-kw>', 'exec'), ns)  # noqa: S102
    check(ns['kw'], [([1, 2],)], [([],), ([1.5],), (None,)])
    check(ns['kw_builtin'], [([3, 1, 2],)], [([],), ([1, 'a'],)])
    check(ns['kw_wrong'], [([1, 2],)], [(None,)])
    check(ns['kw_class'], [(1, 2)], [(None, [])])
    with hir_session():
        drive(ns['kw'], [([1, 2],)])
        graph = graph_of(ns['kw'])
        drive(ns['kw_builtin'], [([3, 1, 2],)])
        graph_bi = graph_of(ns['kw_builtin'])
    assert graph.count('GuardFunction scaled') == 3 and 'Generic CALL_KW' not in graph, graph
    assert graph_bi.count(' kw ') == 2 and 'Generic CALL_KW' not in graph_bi, graph_bi


_INSTANCES = """
class Scale:
    def __init__(self, k):
        self.k = k

    def __call__(self, x):
        return x * self.k


class Walk:
    def __init__(self):
        self.seen = []

    def __call__(self, part):
        _ = lambda: part  # noqa: E731  (cellvar keeps Walk.__call__ un-spliced to exercise CallKnown)
        for p in part:
            self.seen.append(p)
        return len(self.seen)


def scaled(s, x):
    return s(x) + 1


def walked(w, part):
    return w(part)
"""


def test_an_instance_called_is_its_types_function_known_to_the_call() -> None:
    # (docs/87: the type's guard makes the callable the type's `__call__`, a constant - and a call whose callable is
    # a constant function knows it, whatever the site was seen to call: its body, or the known call)
    ns: dict = {'__name__': 'paal_hir_calls_instances'}
    exec(compile(_INSTANCES, '<hir-calls-instances>', 'exec'), ns)  # noqa: S102
    scale, walk, scaled, walked = ns['Scale'], ns['Walk'], ns['scaled'], ns['walked']
    check(scaled, [(scale(2), 3), (scale(5), 1)], [(scale(2.5), 3), (scale('a'), 2), (len, 'ab'), (None, 1)])
    check(walked, [(lambda: (walk(), [1, 2]))], [
        (lambda: (walk(), ())), (lambda: (len, 'ab')), (lambda: (walk(), None))])
    ns = {'__name__': 'paal_hir_calls_instances'}
    exec(compile(_INSTANCES, '<hir-calls-instances>', 'exec'), ns)  # noqa: S102
    scale, walk, scaled, walked = ns['Scale'], ns['Walk'], ns['scaled'], ns['walked']
    with hir_session():
        s, w = scale(2), walk()
        for _ in range(300):
            s(1)
            w([1])
        drive(scaled, [(s, 3)])
        graph = graph_of(scaled)
        for _ in range(30):
            if 'Call' not in graph:
                break
            for _ in range(80):
                scaled(s, 3)
            graph = graph_of(scaled)
        assert 'GuardType Scale' in graph and 'Call' not in graph, graph  # (the body)
        drive(walked, [(w, [1, 2])])
        graph = graph_of(walked)
        assert 'CallKnown' in graph and 'Call ' not in graph, graph  # (a loop: a call, of what it knows)


def test_direct_entry_varargs_varkwargs_kwonly_and_list_ex() -> None:
    src = """
def vkw(a, b=10, *args, **kwargs):
    _ = lambda: a  # noqa: E731  (cellvar prevents splicing so direct-entry call path runs)
    s = a + b
    for x in args:
        s += x
    for k in kwargs:
        s += kwargs[k]
    return s


def kwonly(a, b=2, *, k=10, m=1):
    _ = lambda: a  # noqa: E731
    return a * 100 + b * 10 + k + m


def kwonly_req(a, *, k):
    _ = lambda: a  # noqa: E731
    return a + k


def fixed(a, b, c):
    _ = lambda: a  # noqa: E731
    return a * 100 + b * 10 + c


def call_vkw(fn, x, y):
    return fn(x) + fn(x, y, 1, 2) + fn(x, z=3, w=4)


def call_kwonly(fn1, fn2, x):
    return fn1(x) + fn1(x, 3, k=20) + fn1(a=x, m=5) + fn2(x, k=7)


def call_ex_list(fn_fixed, fn_vkw, a, rest, kw):
    return fn_fixed(a, *rest) + fn_vkw(a, *rest, **kw) + fn_vkw(*rest, **kw)
"""
    ns: dict = {'__name__': 'paal_hir_direct_vkw'}
    exec(compile(src, '<hir-direct-vkw>', 'exec'), ns)  # noqa: S102
    vkw, kwonly, kwonly_req, fixed = ns['vkw'], ns['kwonly'], ns['kwonly_req'], ns['fixed']
    check(ns['call_vkw'], [(vkw, 1, 2)], [(vkw, 0, 0)])
    check(ns['call_kwonly'], [(kwonly, kwonly_req, 1)], [(kwonly, kwonly_req, 0)])
    check(
        ns['call_ex_list'],
        [(fixed, vkw, 1, [2, 3], {'z': 4}), (fixed, vkw, 2, (3, 4), {})],
        [(fixed, vkw, 5, [1, 0], {'x': 2, 'y': 3})],
    )

    # Also exercise compiled callees entered directly via paal_rt_call_{py,kw_py,ex} inside one hir_session
    with hir_session():
        drive(vkw, [(1,), (1, 2, 3, 4)])
        drive(kwonly, [(1,)])
        for _ in range(300):
            kwonly_req(1, k=7)
        drive(fixed, [(1, 2, 3)])
        drive(ns['call_vkw'], [(vkw, 1, 2)])
        drive(ns['call_kwonly'], [(kwonly, kwonly_req, 1)])
        drive(ns['call_ex_list'], [(fixed, vkw, 1, [2, 3], {'z': 4}), (fixed, vkw, 2, [3, 4], {})])
        assert ns['call_vkw'](vkw, 2, 3) == (2 + 10) + (2 + 3 + 1 + 2) + (2 + 10 + 3 + 4)
        assert ns['call_kwonly'](kwonly, kwonly_req, 2) == 231 + 251 + 235 + 9
        assert ns['call_ex_list'](fixed, vkw, 1, [2, 3], {'z': 4}) == 123 + (1 + 2 + 3 + 4) + (2 + 3 + 4)
        assert ns['call_ex_list'](fixed, vkw, 2, [3, 4], {}) == 234 + (2 + 3 + 4) + (3 + 4)
        for bad in (
            lambda: kwonly_req(1),
            lambda: kwonly(1, nope=1),
            lambda: kwonly(1, a=2),
            lambda: vkw(1, a=2),
        ):
            with pytest.raises(TypeError):
                bad()


def test_call_found_vec_and_ex_frameless_dispatch() -> None:
    ns: dict[str, ta.Any] = {}
    exec(
        textwrap.dedent("""
            class Box:
                def __init__(self, base: int) -> None:
                    self.base = base

                def add2(self, x: int, y: int) -> int:
                    if x < 0:
                        raise ValueError('neg')
                    return self.base + x + y

                def add_def(self, x: int, y: int = 5) -> int:
                    return self.base + x + y

            def pure3(a: int, b: int, c: int) -> int:
                if a < 0:
                    raise ValueError('neg3')
                return a * 100 + b * 10 + c

            def var_sum(*args: int) -> int:
                return len(args) + args[0] + args[-1]

            def call_dynamic(fn, a, b):
                return fn(a, b)

            def call_vec(fn, a, b, c):
                return fn(*(a, b, c))

            def call_ex_tup(fn, tup):
                return fn(*tup)
        """),
        ns,
    )
    box = ns['Box'](10)
    with hir_session(direct_entries=True):
        drive(ns['Box'].add2, [(box, 1, 2)] * 4)
        drive(ns['Box'].add_def, [(box, 1, 2)] * 4)
        drive(ns['pure3'], [(1, 2, 3)] * 4)
        drive(ns['var_sum'], [(1, 2, 3)] * 4)
        drive(ns['call_dynamic'], [(box.add2, 1, 2), (box.add_def, 3, 4)])
        drive(ns['call_vec'], [(ns['pure3'], 1, 2, 3)])
        drive(ns['call_ex_tup'], [(ns['pure3'], (1, 2, 3)), (ns['var_sum'], (4, 5, 6)), (box.add2, (2, 3))])
        assert ns['call_dynamic'](box.add2, 2, 3) == 15
        assert ns['call_dynamic'](box.add_def, 2, 3) == 15
        assert ns['call_vec'](ns['pure3'], 2, 3, 4) == 234
        assert ns['call_ex_tup'](ns['pure3'], (2, 3, 4)) == 234
        assert ns['call_ex_tup'](ns['var_sum'], (4, 5, 6)) == 13
        assert ns['call_ex_tup'](box.add2, (2, 3)) == 15
        # Verify frameless deopt & exception propagation through CALL_FOUND, CALL_VEC, and paal_rt_call_ex.
        assert ns['call_dynamic'](box.add2, 2.5, 3) == 15.5
        assert ns['call_vec'](ns['pure3'], 2.5, 3, 4) == 284.0
        assert ns['call_ex_tup'](ns['pure3'], (2.5, 3, 4)) == 284.0
        for bad in (
            lambda: ns['call_dynamic'](box.add2, -1, 2),
            lambda: ns['call_vec'](ns['pure3'], -1, 2, 3),
            lambda: ns['call_ex_tup'](ns['pure3'], (-1, 2, 3)),
            lambda: ns['call_ex_tup'](box.add2, (-1, 2)),
        ):
            with pytest.raises(ValueError, match='neg'):
                bad()
