# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
A NamedTuple made in place (ops.CallRecord, docs/86): the call of the class with exactly its fields allocates
the instance and fills it, where the general call went through the class's `__new__` - a Python function - and a
tuple of the arguments on the way. Held to the interpreter on every way out: another class, a function, the wrong
number of fields, a class whose `__new__` is its own.
"""
import typing as ta

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class Token(ta.NamedTuple):
    kind: str
    value: object
    pos: int


class Span(ta.NamedTuple):
    start: int
    stop: int
    label: object


class Defaulted(ta.NamedTuple):
    a: int
    b: int = 7
    c: int = 9


class Checked(ta.NamedTuple):
    a: int
    b: int
    c: int

    def total(self):
        return self.a + self.b + self.c


class Own(tuple):
    __slots__ = ()

    def __new__(cls, a, b, c):
        return tuple.__new__(cls, (c, b, a))


def token(kind, value, pos):
    return Token(kind, value, pos)


def tokens(n, kind):
    out = []
    for i in range(n):
        t = Token(kind, i, i * 2)
        out.append(t)
    return out, out[-1].pos if out else None


def made_by(cls, a, b, c):
    made = cls(a, b, c)
    return type(made).__name__, tuple(made), made


def used(a, b, c):
    return Checked(a, b, c).total()


_CASES: list[tuple[ta.Callable[..., ta.Any], list[ta.Any], list[ta.Any]]] = [
    (token, [('a', 1, 2), ('b', None, 3)], [(None, None, None), ([], {}, ()), ('a', 'b', 'c')]),
    (tokens, [(5, 'k'), (2, 'j')], [(0, 'k'), (3, None), ('n', 'k')]),
    (made_by, [(Token, 'a', 1, 2), (Token, 'b', [], 3)], [
        (Span, 1, 2, 'x'), (Defaulted, 1, 2, 3), (Own, 1, 2, 3), (lambda a, b, c: (c, b, a), 1, 2, 3),
        (tuple, 1, 2, 3), (None, 1, 2, 3), (Checked, 1, 2, 3)]),
    (used, [(1, 2, 3), (4, 5, 6)], [(1.5, 2, 3), ('a', 'b', 'c'), (1, 2, None)]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_a_record_made_in_place_is_the_interpreters_on_every_way_out(fn, typical, others) -> None:
    md = check(fn, typical, others)
    assert md['kind'] == 'hir', md


def _fresh(fn):
    import types  # noqa: PLC0415

    return types.FunctionType(fn.__code__.replace(), fn.__globals__, fn.__name__)


def test_the_call_of_the_class_is_the_instance_made() -> None:
    fresh = _fresh(token)
    with hir_session():
        drive(fresh, [('a', 1, 2), ('b', None, 3)])
        graph = graph_of(fresh)
        made = fresh('k', [1], 5)
    assert 'CallRecord record 3' in graph, graph
    assert type(made) is Token and tuple(made) == ('k', [1], 5)
    assert made.pos == 5 and made.kind == 'k'


def test_fewer_arguments_than_fields_is_the_classes_own_call() -> None:
    def short(a):
        return Defaulted(a)

    with hir_session():
        drive(short, [(1,), (2,)])
        graph = graph_of(short)
        assert short(3) == (3, 7, 9)
    assert 'CallRecord' not in graph, graph
