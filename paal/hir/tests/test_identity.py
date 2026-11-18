# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
`is`, and the jumps on True and False (docs/76): IS_OP is which objects two references are, compared, and the two
given up as the instruction gives them up; POP_JUMP_IF_TRUE / _FALSE test which of the two objects their operand
is, whatever made it. Neither is a call into the interpreter's machinery, and neither needs the frame put in order.
Held to the interpreter with objects that are counted (`REFS_CALLS`), and with ones that have finalizers.
"""
import pytest

from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class Node:
    def __init__(self, nxt=None):
        self.next = nxt


class Loud:
    """An object whose finalizer runs Python (and says so): giving one up is not nothing."""

    dropped = 0

    def __del__(self):
        Loud.dropped += 1


def same(a, b):
    return 1 if a is b else 2


def not_same(a, b):
    return 1 if a is not b else 2


def flag(a, b):
    f = a is b
    g = a is not b
    return (f, g, not f)


def owned(xs, i, j):
    return xs[i] is xs[j]


def owned_not(xs, i, j):
    if xs[i] is not xs[j]:
        return 'differ'
    return 'same'


def walk(n, stop):
    k = 0
    while n is not stop:
        n = n.next
        k += 1
    return k


def made(make):
    return make() is make()


def made_branch(make, keep):
    if make() is keep:
        return 1
    return 0


def is_type(x):
    return type(x) is int, type(x) is not str


def compared(a, b):
    if a == b:
        return 'eq'
    return 'ne'


def contained(x, xs):
    if x in xs:
        return 1
    return 0


def negated(x, xs):
    if not (x in xs):  # noqa: E713  (the two instructions - `in`, then `not` - are the point)
        return 1
    return 0


def both(a, b, xs):
    n = 0
    for x in xs:
        if x is a or x is b:
            n += 1
    return n


_A, _B = Node(), Node()
_CHAIN = Node(Node(Node(_A)))
_XS = [Node(), Node(), _A]
_STRS = ['alpha' * 3, 'beta' * 3]

_CASES = [
    (same, [(_A, _A), (_A, _B)], [(None, None), (1, 1.0)]),
    (not_same, [(_A, _A), (_A, _B)], [(None, _A)]),
    (flag, [(_A, _A), (_A, _B)], [((), ()), ('x' * 5, 'y' * 5)]),
    (owned, [(_XS, 0, 0), (_XS, 0, 1)], [(_XS, 2, 2)]),
    (owned_not, [(_XS, 0, 0), (_XS, 0, 1)], [(_XS, 1, 2)]),
    (walk, [(_CHAIN, _A)], [(_A, _A), (_CHAIN.next, _A)]),
    (is_type, [(1,), ('s' * 4,)], [(2.5,), (None,)]),
    (compared, [(_STRS[0], _STRS[0]), (_STRS[0], _STRS[1])], [(1, 1.0), (_A, _B), (_A, _A)]),
    (contained, [(_A, _XS), (_B, _XS)], [('a', 'abc'), (3, (1, 2))]),
    (negated, [(_A, _XS), (_B, _XS)], [('z', 'abc')]),
    (both, [(_A, _B, _XS)], [(None, None, [None, 1, None])]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_identity_and_the_jumps_on_it_match_the_interpreter(fn, typical, others, monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 10)
    check(fn, typical, others)


def test_operands_with_finalizers_are_given_up_as_the_instruction_gives_them_up() -> None:
    # each `make()` is a new object nobody else holds: IS_OP ends both, there and then
    keep = Loud()
    check(made, [(Loud,)], [(Node,)])
    check(made_branch, [(Loud, keep)], [(lambda: keep, keep)])
    Loud.dropped = 0
    with hir_session():
        drive(made, [(Loud,)])
        before = Loud.dropped
        for _ in range(100):
            assert made(Loud) is False
        assert Loud.dropped - before == 200


def test_the_graph_has_no_generic_identity_test_or_jump() -> None:
    with hir_session():
        drive(owned_not, [(_XS, 0, 0), (_XS, 0, 1)])
        graph = graph_of(owned_not)
        assert 'IsSame' in graph, graph
        assert 'IS_OP' not in graph and 'POP_JUMP' not in graph, graph
        drive(compared, [(_STRS[0], _STRS[0]), (_STRS[0], _STRS[1])])
        graph = graph_of(compared)
        # the compare of two strs stays the instruction it is (with the built-in tier's fast path under it); the
        # jump on its result does not
        assert 'COMPARE_OP' in graph and 'POP_JUMP' not in graph, graph


##
# the jumps on None, of a value that is the stack's own to give up


def none_or(make):
    if make() is None:
        return 'none'
    return 'some'


def not_none_or(make):
    if make() is not None:
        return 'some'
    return 'none'


def none_then_count(make):
    # (what the jump gives up is gone by the time either way goes on: a finalizer has run, or nothing was there)
    before = Loud.dropped
    if make() is None:
        return ('none', Loud.dropped - before)
    return ('some', Loud.dropped - before)


def none_in_a_loop(makes):
    n = 0
    for make in makes:
        if make() is not None:
            n += 1
    return n


def _nothing():
    return None


_NONE_CASES = [
    (none_or, [(_nothing,), (Node,)], [(Loud,), (int,), (lambda: 'x' * 3,)]),
    (not_none_or, [(_nothing,), (Node,)], [(Loud,), (float,)]),
    (none_then_count, [(_nothing,), (Loud,)], [(Node,), (int,)]),
    (none_in_a_loop, [([_nothing, Node, Loud, _nothing],)], [([],), ([int, Loud, Loud],)]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _NONE_CASES, ids=[c[0].__name__ for c in _NONE_CASES])
def test_a_jump_on_none_gives_up_what_it_tested_on_the_way_it_is_something(fn, typical, others, monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 10)
    check(fn, typical, others)


def test_a_jump_on_none_of_a_call_result_is_typed() -> None:
    with hir_session():
        drive(none_or, [(_nothing,), (Node,)])
        graph = graph_of(none_or)
    assert 'POP_JUMP_IF' not in graph, graph
    assert 'IsNone' in graph and 'Release' in graph, graph
