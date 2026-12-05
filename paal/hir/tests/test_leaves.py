# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
The instructions that are one call in the interpreter, lifted from their recipes (paal.hir.lifting.leaves, ops.Leaf):
an operator on objects, `x in y`, `x[k] = v`, `iter(x)`, the steps of a comprehension - each the graph's own
instruction on the graph's values, with the frame in order for the Python it may run, and held to the interpreter on
every way out.
"""
import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
class Odd:
    def __init__(self, n):
        self.n = n

    def __contains__(self, x):
        if x is None:
            raise ValueError('none')
        return x == self.n

    def __bool__(self):
        if self.n < 0:
            raise KeyError('no truth')
        return bool(self.n)

    def __neg__(self):
        return Odd(-self.n)

    def __invert__(self):
        return self.n ^ 1

    def __add__(self, other):
        return self.n + other

    def __getitem__(self, k):
        if k == 'missing':
            raise KeyError(k)
        return (self.n, k)

    def __setitem__(self, k, v):
        if k is None:
            raise TypeError('no key')
        self.n = v

    def __delitem__(self, k):
        self.n = 0

    def __iter__(self):
        return iter(range(self.n))

    def __format__(self, spec):
        return f'<{self.n}:{spec}>'

    def __eq__(self, other):
        return isinstance(other, Odd) and other.n == self.n

    def __hash__(self):
        return self.n


def contains(x, xs):
    if x in xs:
        return 'in'
    return 'out'


def not_contains(x, xs):
    return x not in xs


def contains_caught(x, xs):
    try:
        return x in xs
    except (ValueError, TypeError) as e:
        return type(e).__name__


def truth(x):
    if x:
        return 1
    return 0


def truth_kept(x, y):
    return (not x), (x and y), (x or y)


def unary(x):
    return (-x).n, ~x


def operator(x, y):
    return x + y


def subscript(x, k):
    try:
        return x[k]
    except KeyError:
        return 'missing'


def store(x, k, v):
    x[k] = v
    return x


def delete(x, k):
    del x[k]
    return x


def iterate(x):
    n = 0
    for v in x:
        n += v
    return n


def listcomp(xs, k):
    return [x + k for x in xs]


def setcomp(xs):
    return {x for x in xs}


def dictcomp(xs):
    return {x: -x for x in xs}


def spread(a, b):
    return [*a, *b], {**b}


def keywords(d):
    return dict(**d)


def formatted(x, y):
    return f'{x:>4}|{y!r}|{x!s:5}'


def matched(f, x):
    try:
        return f(x)
    except (KeyError, ValueError):
        return 'caught'
    except Exception as e:
        return type(e).__name__
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_leaves'}
    exec(compile(_SRC, '<hir-leaves>', 'exec'), ns)  # noqa: S102
    return ns


def test_leaves_are_the_interpreters_on_every_way_out() -> None:
    ns = _ns()
    odd = ns['Odd']
    cases: list[tuple[str, list, list]] = [
        ('contains', [(1, [1, 2]), ('a', 'abc')], [(3, {1: 2}), (2, odd(2)), (None, odd(1)), (1, 3)]),
        ('not_contains', [(1, [1, 2])], [(3, (1, 2)), (2, odd(3)), (None, odd(1))]),
        ('contains_caught', [(1, [1, 2])], [(None, odd(1)), (1, 3), ([], {1: 2})]),
        ('truth', [([1],), ('',)], [(odd(1),), (odd(0),), (odd(-1),), (None,), (0.0,)]),
        ('truth_kept', [([1], 'y'), ('', 0)], [(odd(1), odd(0)), (odd(-1), 1), (None, None)]),
        ('unary', [(odd(3),)], [(odd(0),), (3,)]),
        ('operator', [(odd(3), 4), ('a', 'b')], [([1], [2]), (odd(1), None), (1, 'a'), (None, 1)]),
        ('subscript', [({'a': 1}, 'a'), ('abc', 1)], [({}, 'a'), (odd(1), 2), (odd(1), 'missing'), ([1], 5)]),
        ('store', [lambda: ({}, 'a', 1)], [lambda: ([0], 0, 2), lambda: (odd(1), 'k', 5), lambda: (odd(1), None, 5)]),
        ('delete', [lambda: ({'a': 1}, 'a')], [lambda: ({}, 'a'), lambda: (odd(1), 0), lambda: ([1], 0)]),
        ('iterate', [(odd(4),), ({1: 2, 3: 4},)], [(odd(0),), ((1.5, 2),), (3,), ('ab',)]),
        ('listcomp', [([1, 2], 3)], [([], 1), ((1.5,), 2), (odd(2), 1), ([1], 'a')]),
        ('setcomp', [([1, 2, 1],)], [([],), ('aab',), ([[]],)]),
        ('dictcomp', [([1, 2],)], [([],), ((1.5,),), (['a'],)]),
        ('spread', [([1], {'a': 2})], [((), {}), (3, {}), ([1], 4)]),
        ('keywords', [({'a': 1},)], [({},), ({1: 2},), (3,)]),
        ('formatted', [(3, 'x'), ('ab', 2)], [(odd(2), None), (None, None), (2.5, [1])]),
        ('matched', [(lambda x: {}[x], 1), (int, '3')], [(int, 'x'), (lambda x: 1 / x, 0), (lambda x: x, 2)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


@pytest.mark.parametrize(('name', 'typical', 'what'), [
    ('contains', [(1, [1, 2]), ('a', 'abc')], 'Leaf CONTAINS_OP'),
    ('store', [lambda: (memoryview(bytearray(b'abc')), 0, 65)], 'Leaf STORE_SUBSCR'),
    ('setcomp', [([1, 2, 1],)], 'Leaf SET_ADD'),
    ('dictcomp', [([1, 2],)], 'Leaf MAP_ADD'),
    ('iterate', [({1: 2},), ((1, 2),)], 'Leaf GET_ITER'),
    ('operator', [('a', 'b'), ([1], [2])], 'Leaf BINARY_OP'),
])
def test_the_instruction_is_a_leaf_of_the_graph(name, typical, what) -> None:
    fn = _ns()[name]
    with hir_session():
        drive(fn, typical)
        graph = graph_of(fn)
    assert what in graph and f'Generic {what.split()[1]}' not in graph, graph


def test_a_membership_test_feeds_its_branch_as_a_flag() -> None:
    # `if x in xs:` - the helper's int is the branch's flag: no True or False is made of it and asked again
    fn = _ns()['contains']
    with hir_session():
        drive(fn, [(1, [1, 2]), ('a', 'abc')])
        graph = graph_of(fn)
    assert ':bool = Leaf CONTAINS_OP' in graph and 'TO_BOOL' not in graph and 'IsTrue' not in graph, graph
