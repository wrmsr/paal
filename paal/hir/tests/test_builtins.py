# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Truth tests and subscripts of the builtin types as instructions of the graph (ops.Truth, ops.Item; docs/87): a
list's, a tuple's, a str's, a dict's truth a word read off the object, an int's its sign, None's a constant; `x[i]`
of a tuple, a list or a str by an int the runtime's one read. Held to the interpreter on every way out - with objects
that only look like those types and say something else when asked, indexes off either end, indexes that are no ints,
containers whose giving up runs a finalizer - and seen to stand in a body spliced into its caller.
"""
import types
import typing as ta

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session
from ..testing import wait_jit_idle


##


class Odd(list):
    def __bool__(self):
        return False

    def __getitem__(self, i):
        return 'asked'


class Empty(dict):
    def __len__(self):
        return 0


class Text(str):
    __slots__ = ()

    def __len__(self):
        return 0

    def __getitem__(self, i):
        return 'asked'


class Pair(tuple):  # noqa: SLOT001
    def __getitem__(self, i):
        return 'asked'

    def __bool__(self):
        return False


class Zero(int):
    def __bool__(self):
        return True


class Index:
    def __index__(self):
        return 1


# (how many have been dropped: in a list, not on the class - a class written to at every drop is a class at a new
# version at every drop, and after a thousand of those at none: what is planned off it then changes under the test)
_DROPPED = [0]


class Loud:
    """A value whose release runs Python."""

    def __del__(self):
        _DROPPED[0] += 1


def truths(a, b, c, d, n):
    return (1 if a else 0) + (2 if b else 0) + (4 if c else 0) + (8 if d else 0) + (16 if n else 0)


def none_or(x, y):
    if x:
        return 'x'
    if not y:
        return 'neither'
    return 'y'


def some(b):
    return 'some' if b else 'none'


def drain(xs):
    n = 0
    while xs:
        n += xs.pop()
    return n


def counted(n):
    # (a machine number asked for its truth: no object is made to ask)
    total = 0
    while n:
        total += n
        n = n - 1
    return total


def item(xs, i):
    return xs[i]


def ends(xs):
    return xs[0], xs[-1]


def commas(s):
    n = 0
    i = 0
    while i < len(s):
        c = s[i]
        if c == ',':
            n += 1
        i += 1
    return n, s[-1]


def second_of_first(xs):
    return xs[0][1]


def summed(t):
    return t[0] + t[1] * 2


def temp_truth(n):
    # (the list is nobody's but the stack's: giving it up, after its truth is read, runs its items' finalizers)
    before = _DROPPED[0]
    r = 1 if [Loud() for _ in range(n)] else 0
    return r, _DROPPED[0] - before


def temp_item(n, i):
    before = _DROPPED[0]
    x = [Loud(), n, 'kept'][i]
    return type(x).__name__, _DROPPED[0] - before


def probe(xs, i):
    try:
        return xs[i]
    except IndexError:
        return 'off the end'


_CASES: list[tuple[ta.Callable[..., ta.Any], list[ta.Any], list[ta.Any]]] = [
    (truths, [([1], (1,), 'a', {1: 2}, 5), ([], (), '', {}, 0), ([0], (None,), ' ', {None: None}, -1)], [
        (Odd([1]), (1,), 'a', {1: 2}, 5), ([1], Pair((1,)), 'a', {1: 2}, 5), ([1], (1,), Text('a'), {1: 2}, 5),
        ([1], (1,), 'a', Empty({1: 2}), 5), ([1], (1,), 'a', {1: 2}, Zero(0)), (None, None, None, None, None),
        ((1,), [1], b'a', {1}, 1.5), ([1], (1,), 'a', {1: 2}, 2 ** 70), ([], (), '', {}, True)]),
    (none_or, [(None, None)], [(None, 5), (0, []), ([1], None), ('', 'y'), (Odd([1]), Odd())]),
    (some, [(b'ab',), (b'',)], [(bytearray(b'a'),), ('',), (None,), (0,)]),
    (drain, [(lambda: ([1, 2, 3],)), (lambda: ([],))], [(lambda: (Odd([1, 2]),)), (lambda: ({1},)), (lambda: (None,))]),
    (counted, [(5,), (0,), (40,)], [(2.0,), (True,), (2 ** 40 - 2 ** 40 + 3,)]),
    (item, [((1, 'a', None), 0), ((1, 'a', None), 2), ((1, 'a', None), -1), ((1, 'a', None), -3)], [
        ((1, 2), 2), ((1, 2), -3), ((), 0), ((1, 2), 2 ** 70), ((1, 2), -(2 ** 70)), ((1, 2), True), ((1, 2), 1.0),
        ((1, 2), slice(0, 1)), ((1, 2), Index()), ([1, 2], 1), ('ab', 1), (Pair((1, 2)), 0), ({0: 'd'}, 0),
        (None, 0)]),
    (item, [([1, 'a', None], 0), ([1, 'a', None], -1)], [
        ([1], 1), ([1], -2), ([], 0), ([], -1), ([1, 2], 2 ** 70), ([1, 2], slice(None)), (Odd([1, 2]), 0),
        ((1, 2), 0), ({0: 'd'}, 0), ([1, 2], Index())]),
    (item, [('abc', 0), ('abc', -1), ('a,é中\U0001F600', 2), ('a,é中\U0001F600', 3), ('a,é中\U0001F600', 4)], [
        ('abc', 3), ('abc', -4), ('', 0), ('abc', 2 ** 70), ('abc', slice(1, 2)), (Text('abc'), 0), (b'abc', 0),
        ('abc', True), ('abc', Index()), ('\x00\x7f\x80\xff', 2), ('\x00\x7f\x80\xff', 0)]),
    (ends, [([1, 2, 3],), ([7],), ((4, 5),), ('xy',)], [([],), ((),), ('',), (Odd([1]),), ({0: 1, -1: 2},), (None,)]),
    (commas, [('a,b,,c',), (',',), ('é,中,x',)], [('',), (Text('a,b'),), ((',', 'x', ','),), ([',', 5],), (None,)]),
    (second_of_first, [([(1, 2)],), ([('a', 'b', 'c')],)], [([[1, 2]],), ([(1,)],), ([],), ([None],), (['ab'],)]),
    (summed, [((1, 2),), ((10, -4),)], [((1.5, 2),), ((1,),), (('a', 2),), ([1, 2],), ((2 ** 40, 2 ** 40),)]),
    (temp_truth, [(1,), (2,), (0,)], [(True,), (3,)]),
    (temp_item, [(1, 1), (2, 2), (3, 0), (4, -1)], [(1, 3), (1, -4), (1, 'x'), ('n', 1)]),
    (probe, [([1, 2], 0), ([1, 2], 1)], [([1, 2], 2), ([], 0), ([1], -2), ((1,), 5), ('a', 1), ({}, 0)]),
]


@pytest.mark.parametrize(
    ('fn', 'typical', 'others'), _CASES, ids=[f'{c[0].__name__}{i}' for i, c in enumerate(_CASES)])
def test_truths_and_items_are_the_interpreters_on_every_way_out(fn, typical, others) -> None:
    md = check(fn, typical, others)
    assert md['kind'] == 'hir', md


def _fresh(fn):
    # (code of its own: the cases above hand each function what makes its guards fail)
    return types.FunctionType(fn.__code__.replace(), fn.__globals__, fn.__name__)


def test_a_truth_is_read_off_the_object_and_nothing_is_called() -> None:
    fresh = _fresh(truths)
    with hir_session():
        drive(fresh, [([1], (1,), 'a', {1: 2}, 5), ([], (), '', {}, 0)])
        graph = graph_of(fresh)
    for kind in ('list', 'tuple', 'str', 'dict', 'int'):
        assert f'Truth {kind}' in graph, graph
    assert 'TO_BOOL' not in graph, graph


def test_none_is_false_by_a_guard_and_a_number_by_a_compare() -> None:
    fresh = _fresh(none_or)
    with hir_session():
        drive(fresh, [(None, None)])
        graph = graph_of(fresh)
    assert 'GuardIs' in graph and 'branch' not in graph and 'TO_BOOL' not in graph, graph
    fresh = _fresh(counted)
    with hir_session():
        drive(fresh, [(5,), (0,), (40,)])
        graph = graph_of(fresh)
    assert 'IntCompare ne' in graph and 'TO_BOOL' not in graph and 'BoxInt' not in graph, graph


@pytest.mark.parametrize(('kind', 'argsets'), [
    ('tuple', [((1, 'a', None), 0), ((1, 'a', None), -1)]),
    ('list', [([1, 'a', None], 0), ([1, 'a', None], -1)]),
    ('str', [('abc', 0), ('abc', -1)]),
])
def test_an_item_is_one_instruction_of_the_graph(kind, argsets) -> None:
    fresh = _fresh(item)
    with hir_session():
        drive(fresh, argsets)
        graph = graph_of(fresh)
    assert f'Item {kind}' in graph and 'BINARY_OP' not in graph, graph


def test_a_character_read_is_a_str_to_what_compares_it() -> None:
    fresh = _fresh(commas)
    with hir_session():
        drive(fresh, [('a,b,,c',), (',',)])
        graph = graph_of(fresh)
    assert 'Item str' in graph and 'StrEqual' in graph, graph
    # (the item is known to be a str: the comparison asks nothing of it, and s is guarded once for the whole function)
    assert graph.count('GuardType str') == 1 and 'BINARY_OP' not in graph, graph


def test_operands_that_have_been_other_things_stay_the_instruction() -> None:
    fresh = _fresh(item)
    with hir_session():
        drive(fresh, [((1, 2), 0), ([1, 2], 0), ('ab', 0)])
        graph = graph_of(fresh)
    assert 'Item' not in graph and 'BINARY_OP' in graph, graph


def test_an_index_that_keeps_being_off_the_end_stops_being_wagered_on() -> None:
    fresh = _fresh(probe)
    with hir_session():
        drive(fresh, [([1, 2], 0), ([1, 2], 1)])
        assert 'Item list' in graph_of(fresh)
        for _ in range(40):
            for _ in range(40):
                assert fresh([1, 2], 5) == 'off the end'
            assert wait_jit_idle()
            if 'Item' not in graph_of(fresh):
                break
        graph = graph_of(fresh)
    # (the site named by the storm is lifted as itself: the interpreter's subscript, which raises here)
    assert 'Item' not in graph and 'BINARY_OP' in graph, graph


_BODIES = """
class Stack:
    def __init__(self, items):
        self.items = items

    def top(self):
        if self.items:
            return self.items[-1]
        return None

    def kind(self, text):
        if text:
            return text[0]
        return ''


def tops(stacks):
    out = []
    for s in stacks:
        out.append(s.top())
    return out


def kinds(s, texts):
    n = 0
    for text in texts:
        if s.kind(text) == '{':
            n += 1
    return n
"""


def test_a_body_that_asks_a_truth_and_reads_an_item_is_spliced() -> None:
    # (code of this test's own: what a method's profile has seen is what decides whether it is spliced)
    ns: dict = {'__name__': 'paal_hir_builtins_fresh'}
    exec(compile(_BODIES, '<hir-builtins-fresh>', 'exec'), ns)  # noqa: S102
    stack, tops, kinds = ns['Stack'], ns['tops'], ns['kinds']
    full, empty = stack([1, 2, 3]), stack([])
    texts = ['{a', '', '[b', '{']

    def spliced(fn, argsets) -> str:
        drive(fn, argsets)
        text = graph_of(fn)
        for _ in range(30):
            if ' CALL ' not in text and 'CallKnown' not in text:
                break
            # (on a busy machine the first compile can come before the callee's profile: it asks to be made again)
            for _ in range(80):
                for args in argsets:
                    fn(*args)
            assert wait_jit_idle()
            text = graph_of(fn)
        return text

    with hir_session():
        for _ in range(300):
            full.top()
            empty.top()
            for text in texts:
                full.kind(text)
        graph = spliced(tops, [([full, empty, full],)])
        assert 'Truth list' in graph and 'Item list' in graph and 'CallKnown' not in graph, graph
        assert tops([full, empty, stack([7])]) == [3, None, 7]
        assert tops([stack((1, 2)), stack('ab'), stack(None)]) == [2, 'b', None]
        graph = spliced(kinds, [(full, texts)])
        assert 'Truth str' in graph and 'Item str' in graph and 'CallKnown' not in graph, graph
        assert kinds(full, texts) == 2 and kinds(full, ['{', ('{',), [], None]) == 2


def test_inline_ascii_str_ops() -> None:
    def scan_str(s, c, k):
        ch = s[0]
        a = (ch == '"') + (ch != ',') + (s == '') + (s == 'hello') + (s == k)
        b = (c in ' \t\r\n') + (c in 'abcdef') + (c in ' \t0123456789abcdef?') + (c not in 'xyz') + (c in 'é中')
        return ch, a, b

    check(
        scan_str,
        [('hello', ' ', 'hello'), ('"abc"', 'a', 'other'), (',xyz', '9', ',xyz')],
        [
            ('é中\U0001F600', 'é', 'é中\U0001F600'),
            ('abc', '', 'abc'),
            ('abc', 'ab', 'abc'),
            ('abc', 'x', 'abc'),
            ('abc', '?', 'abc'),
            ('abc', '\x7f', 'abc'),
            ('abc', '\x80', 'abc'),
            ('abc', '中', 'abc'),
            ('', 'a', ''),
            ('"', '"', '"'),
        ],
    )


def test_always_true_to_bool_pure_iters_and_pure_callc_types() -> None:
    import io  # noqa: PLC0415

    class PlainObj:
        def __init__(self, x: int) -> None:
            self.x = x

    def check_truth(o: PlainObj) -> int:
        return o.x if o else -1

    def iter_helpers(xs: list[int], ys: list[int]) -> int:
        total = 0
        for i, v in enumerate(xs):
            total += i + v
        for a, b in zip(xs, ys):
            total += a * b
        for v in reversed(xs):
            total += v
        return total

    def write_buf(s: str) -> str:
        buf = io.StringIO()
        buf.write(s)
        buf.write('!')
        return buf.getvalue()

    check(check_truth, [(PlainObj(3),), (PlainObj(0),)], [(None,), (0,), ([],)])
    check(iter_helpers, [([1, 2, 3], [4, 5, 6]), ([], [])], [((1, 2), (3, 4))])
    check(write_buf, [('abc',), ('',)])

    with hir_session():
        drive(check_truth, [(PlainObj(5),), (PlainObj(0),)])
        gt = graph_of(check_truth)
        assert 'TO_BOOL' not in gt and 'Truth' not in gt, gt
        assert check_truth(PlainObj(7)) == 7

        # Dynamically adding __bool__ bumps PlainObj's type version, invalidating the GuardType!
        setattr(PlainObj, '__bool__', lambda self: self.x > 0)
        assert check_truth(PlainObj(0)) == -1
        assert check_truth(PlainObj(4)) == 4

        drive(iter_helpers, [([1, 2, 3], [4, 5, 6])])
        gi = graph_of(iter_helpers)
        assert 'GetIter' not in gi and 'GET_ITER' not in gi, gi
        assert iter_helpers([1, 2, 3], [4, 5, 6]) == 47

        drive(write_buf, [('hello',)])
        gw = graph_of(write_buf)
        assert 'CallC' in gw and 'pure' in gw, gw
        assert write_buf('world') == 'world!'
