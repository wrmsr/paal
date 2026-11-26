# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
An instruction left as it is (ops.Generic), by this engine's own rule (paal.hir.lowering.generic, docs/82): the
instruction's recipe run on the frame - containers built from a window of the stack, a sequence unpacked, a
compare, `f(*args, **kwargs)`, a `with` and its exit, a handler's bookkeeping, a local deleted - each held to the
interpreter on every way out, references counted. And the two forms that came back as instructions of the graph
when the built-in tier's plans went: an instance called through its type's `__call__`, a property's getter
called where its body is not spliced, and the shortcut for unpacking an exact tuple or list.
"""
import typing as ta

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class Scale:
    def __init__(self, k):
        self.k = k

    def __call__(self, *xs, **named):
        return self.k * sum(xs) + len(named)


class Loud:
    def __call__(self, x):
        raise ValueError(x)


class Box:
    def __init__(self, items):
        self.items = items

    @property
    def total(self):  # (a cellvar: a body the lifter does not splice, exercising CallGetter)
        _ = lambda: self  # noqa: E731
        n = 0
        for x in self.items:
            n += x
        return n


class Plain:
    total = 7


class Wraps(Box):
    def __getattr__(self, name):
        return name


class Managed:
    def __init__(self, swallow):
        self.swallow = swallow
        self.seen = []

    def __enter__(self):
        self.seen.append('in')
        return self

    def __exit__(self, kind, value, tb):
        self.seen.append(kind.__name__ if kind is not None else 'out')
        return self.swallow


def called(f, a, b):
    return f(a, b) + f(a)


def summed(b):
    return b.total + b.total


def unpacked(t):
    a, b, c = t
    return a * 100 + b * 10 + c


def swapped(t):
    a, b = t
    b, a = a, b
    return a, b


def built(a, b, c):
    return [a, b], (b, c, a), {a: b, 'k': c}, {a, c}, f'{a}-{b}-{c!r}', [a, b, c][0:2]


def compared(a, b):
    return (a < b, a == b, a >= b, a is b, a in (b, 1), 'x' if a != b else 'y')


class Text(str):
    __slots__ = ()

    def __eq__(self, other):
        return 'asked'

    __hash__ = str.__hash__


def same_text(a, b):
    return a == b, a != b, 'y' if a == b else 'n'


def spread(f, args, named):
    return f(*args, **named)


def merged(a, b, c):
    return [*a, *b], {**c, 'k': 1}, (*a, 9)


def managed(m, x):
    with m:
        if x < 0:
            raise KeyError(x)
        return x + 1


def guarded(d, k):
    try:
        return d[k]
    except KeyError as e:
        return repr(e)
    finally:
        del k


def cleared(xs):
    return [x * 2 for x in xs if x]


def _named(*args, **named):
    return args, sorted(named.items())


def _managed(swallow):
    return lambda: (Managed(swallow), 1)


_CASES: list[tuple[ta.Callable[..., ta.Any], list[ta.Any], list[ta.Any]]] = [
    (called, [(Scale(2), 3, 4), (Scale(5), 1, 2)], [(Loud(), 1, 2), (lambda *a: len(a), 1, 2), (max, 3, 4)]),
    (summed, [(Box([1, 2, 3]),), (Box([]),)], [
        (Box(['a']),), (Plain(),), (Wraps([4]),), (Box(None),), (None,)]),
    (unpacked, [((1, 2, 3),), ((4, 5, 6),)], [
        ([7, 8, 9],), ('abc',), ((1, 2),), ([1, 2, 3, 4],), (lambda: (iter([1, 2, 3]),)), (5,)]),
    (swapped, [((1, 2),), (('a', 'b'),)], [([3, 4],), ({5: 0, 6: 0},), ((1, 2, 3),)]),
    (built, [(1, 2, 3), ('a', 'b', 'c')], [(1.5, 'b', None), ([], 2, 3), ((), (), ())]),
    (compared, [(1, 2), (2, 2)], [('a', 'b'), (1.5, 2), ('a', 2), (None, None), ([1], [1])]),
    (same_text, [('ab', 'ab'), ('ab', 'cd'), ('', 'x' * 40)], [
        ('ab', 1), (None, 'ab'), (b'ab', 'ab'), (Text('ab'), 'ab'), ('ab', Text('ab')), (1.5, 1.5)]),
    (spread, [(_named, (1, 2), {'a': 3}), (_named, (), {})], [
        (_named, [4, 5], {}), (max, (3, 9), {}), (_named, 5, {}), (_named, (1,), {1: 2}), (len, (), {'x': 1})]),
    (merged, [([1], [2], {'a': 1}), ([], [3, 4], {})], [((5,), 'ab', {'k': 0}), (5, [], {}), ([], [], [])]),
    (managed, [_managed(False), _managed(True)], [
        (lambda: (Managed(False), -1)), (lambda: (Managed(True), -1)), (lambda: (object(), 1))]),
    (guarded, [({'a': 1}, 'a'), ({'a': 1}, 'b')], [({}, []), ([1, 2], 1), (None, 0)]),
    (cleared, [([1, 0, 2],), ([],)], [(('a', '', 'b'),), (5,), ([None, 3],)]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_an_instruction_left_as_it_is_is_the_interpreters_on_every_way_out(fn, typical, others) -> None:
    check(fn, typical, others)


def test_an_instance_called_is_its_types_call_method_called() -> None:
    with hir_session():
        drive(called, [(Scale(2), 3, 4)])
        graph = graph_of(called)
    # the type asked after once a call; the call a call of the function, the instance its self
    assert 'GuardType Scale' in graph, graph
    assert 'Generic CALL' not in graph, graph


def test_a_property_whose_getter_is_not_spliced_is_a_call_of_the_getter() -> None:
    with hir_session():
        drive(summed, [(Box([1, 2, 3]),)])
        graph = graph_of(summed)
    assert 'CallGetter' in graph and 'Generic LOAD_ATTR' not in graph, graph


def test_what_is_left_as_it_is_is_run_by_this_engines_rule() -> None:
    # (the forms the lifter has no instruction for stay bytecode instructions - and are compiled all the same)
    with hir_session():
        for fn, typical, _ in _CASES:
            drive(fn, typical)
        graphs = {fn.__name__: graph_of(fn) for fn, _, _ in _CASES}
    assert 'Generic BUILD_SET' in graphs['built'], graphs['built']
    assert 'Generic DICT_UPDATE' in graphs['merged'] and 'ListExtend' in graphs['merged'], graphs['merged']
    assert 'Generic DICT_MERGE' in graphs['spread'] and 'CallEx' in graphs['spread'], graphs['spread']
