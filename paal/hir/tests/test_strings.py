# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
`==` and `!=` of two strs as an instruction of the graph (ops.StrEqual, docs/86): a flag where the instruction
left as it was made a bool in the frame - held to the interpreter on every way out, with operands that are not
strs, that only look like them, and that say something else when asked.
"""
import typing as ta

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class Text(str):
    __slots__ = ()

    def __eq__(self, other):
        return 'asked'

    def __ne__(self, other):
        return 'asked again'

    __hash__ = str.__hash__


def same(a, b):
    return a == b, a != b


def kind(c):
    if c == '"':
        return 'quote'
    if c == '{' or c == '[':
        return 'open'
    if c != ' ' and c != '\n':
        return 'other'
    return 'space'


def scan(text):
    n = 0
    for c in text:
        if c == ',':
            n += 1
        elif c != ' ':
            n += 100
    return n


def chosen(a, b, x):
    return x if a == b else -x


_CASES: list[tuple[ta.Callable[..., ta.Any], list[ta.Any], list[ta.Any]]] = [
    (same, [('ab', 'ab'), ('ab', 'cd'), ('', 'x' * 40), ('é', 'é'), ('中', 'a')], [
        ('ab', 1), (None, 'ab'), (b'ab', 'ab'), (Text('ab'), 'ab'), ('ab', Text('ab')), (1.5, 1.5), ('ab', None)]),
    (kind, [('"',), ('{',), ('[',), (' ',), ('\n',), ('x',)], [(None,), (5,), (Text('"'),), (b'"',), ('',), ('ab',)]),
    (scan, [('a, b, c',), (', ,',), ('',)], [((',', 5, ' '),), ([Text(','), ','],), (b',,',), (None,)]),
    (chosen, [('a', 'a', 3), ('a', 'b', 3)], [('a', None, 3), (Text('a'), 'a', 2.5), (1, 1, 'x')]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_two_strs_compared_are_the_interpreters_on_every_way_out(fn, typical, others) -> None:
    md = check(fn, typical, others)
    assert md['kind'] == 'hir', md


def _fresh(fn):
    import types  # noqa: PLC0415

    return types.FunctionType(fn.__code__.replace(), fn.__globals__, fn.__name__)


def test_the_compare_is_a_flag_and_the_branch_on_it_a_branch() -> None:
    fresh = _fresh(kind)
    with hir_session():
        drive(fresh, [('"',), ('{',), ('[',), (' ',), ('\n',), ('x',)])
        graph = graph_of(fresh)
    assert 'StrEqual eq' in graph and 'StrEqual ne' in graph, graph
    assert 'Generic COMPARE_OP' not in graph and 'BoxBool' not in graph, graph
    # the constant is known to be a str: one guard, for the operand that is not
    assert graph.count('GuardType str') == 1, graph


def test_operands_that_have_been_other_things_stay_the_instruction() -> None:
    fresh = _fresh(same)
    with hir_session():
        drive(fresh, [('ab', 'ab'), ('ab', 5), (None, 'ab')])
        graph = graph_of(fresh)
    assert 'StrEqual' not in graph and 'Generic COMPARE_OP' in graph, graph


def test_str_slice() -> None:
    class TextSub(str):
        __slots__ = ()

        def __getitem__(self, item):
            return 'sub:' + super().__getitem__(item)

    def cut(s, a, b):
        return s[a:b]

    def tail(s, a):
        return s[a:]

    def head(s, b):
        return s[:b]

    check(
        cut,
        [('abcdef', 1, 4), ('abcdef', -4, -1), ('abcdef', 4, 2), ('abcdef', -100, 100), ('é中x', 0, 2)],
        [('abcdef', True, 4), ('abcdef', 0, 10**18), (TextSub('abcdef'), 1, 4), ([1, 2, 3, 4], 1, 3)],
    )
    check(tail, [('abcdef', 2), ('abcdef', -2), ('abcdef', 99)], [(TextSub('abcdef'), 1)])
    check(head, [('abcdef', 3), ('abcdef', -2), ('abcdef', 0)], [(TextSub('abcdef'), 2)])

    with hir_session():
        drive(cut, [('abcdef', 1, 4), ('abcdef', -3, -1)])
        assert 'StrSlice' in graph_of(cut)
        assert cut('hello world', 0, 5) == 'hello'
        assert cut('hello', 3, 1) == ''
        assert cut('hello', -10, 10) == 'hello'
        assert cut(TextSub('hello'), 1, 4) == 'sub:ell'

        drive(tail, [('abcdef', 2), ('abcdef', 0)])
        assert 'StrSlice' in graph_of(tail)
        assert tail('abcdef', 2) == 'cdef'

        drive(head, [('abcdef', 3), ('abcdef', 1)])
        assert 'StrSlice' in graph_of(head)
        assert head('abcdef', 3) == 'abc'


def test_str_concat() -> None:
    class TextAdd(str):
        __slots__ = ()

        def __add__(self, other):
            return 'sub:' + super().__add__(other)

    def join2(a, b):
        return a + b

    def accum(xs):
        out = ''
        for x in xs:
            out += x
        return out

    def const_join():
        a = 'foo'
        b = 'bar'
        return a + b

    check(
        join2,
        [('ab', 'cd'), ('', 'x'), ('é', '中')],
        [(TextAdd('a'), 'b'), ('a', TextAdd('b')), (1, 2), ([1], [2]), ('a', 1)],
    )
    check(accum, [(['a', 'b', 'c'],), (['', 'é', '中'],)], [([TextAdd('a'), 'b'],)])

    with hir_session():
        drive(join2, [('ab', 'cd'), ('x', 'y')])
        g = graph_of(join2)
        assert 'StrConcat' in g and 'BINARY_OP' not in g, g
        assert join2('hello ', 'world') == 'hello world'
        assert join2(TextAdd('a'), 'b') == 'sub:ab'

        drive(accum, [(['a', 'b', 'c'],)])
        ga = graph_of(accum)
        assert 'StrConcat' in ga and 'BINARY_OP' not in ga, ga
        assert accum(['x', 'y', 'z']) == 'xyz'

        drive(const_join, [()])
        gc_g = graph_of(const_join)
        assert 'StrConcat' not in gc_g and "'foobar'" in gc_g, gc_g
        assert const_join() == 'foobar'
