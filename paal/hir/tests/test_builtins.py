# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
# @paal-precheck-allow-any-unicode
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

from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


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
    # Locally caught `IndexError` (`probe`) lands natively with zero deopts and stays specialized (`Item list or land`).
    fresh_probe = _fresh(probe)
    with hir_session():
        drive(fresh_probe, [([1, 2], 0), ([1, 2], 1)])
        assert 'Item list' in graph_of(fresh_probe)
        for _ in range(40):
            assert fresh_probe([1, 2], 5) == 'off the end'
        assert wait_jit_idle()
        assert 'Item list or land' in graph_of(fresh_probe), graph_of(fresh_probe)

    # Uncaught `IndexError` (`item`, caught by caller) deopts and stops being wagered on after a deopt storm.
    fresh = _fresh(item)
    with hir_session():
        drive(fresh, [([1, 2], 0), ([1, 2], 1)])
        assert 'Item list' in graph_of(fresh)
        for _ in range(40):
            for _ in range(40):
                with pytest.raises(IndexError):
                    fresh([1, 2], 5)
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


def test_polymorphic_truth_identity_ctors_make_gen1_and_end_send() -> None:
    class Tree:
        def __init__(self, val: int, left: Tree | None = None, right: Tree | None = None) -> None:
            self.val = val
            self.left = left
            self.right = right

        def __iter__(self):
            if self.left:
                yield from self.left
            yield self.val
            if self.right:
                yield from self.right

    def walk_sum(root: Tree) -> int:
        total = 0
        for x in root:
            total += x
        return total

    def ident_ctors(s, n, f):
        return (str(s), int(n), float(f), float(n))

    def make_adder(k: int):
        def add(x: int = 5, *, bias: int = 1) -> int:
            return x + k + bias

        return add() + add(3, bias=2)

    t = Tree(2, Tree(1), Tree(3, None, Tree(4)))
    check(walk_sum, [(t,)], [(Tree(9),)])
    check(ident_ctors, [('hi', 3, 1.5)], [(123, '4', 2)])
    check(make_adder, [(10,)], [(-3,)])

    with hir_session():
        drive(walk_sum, [(t,)], until=Tree.__iter__)
        gt = graph_of(Tree.__iter__)
        assert 'Generic END_SEND' not in gt, gt
        assert 'Leaf TO_BOOL' not in gt, gt
        assert 'MakeGen1' in gt, gt
        assert walk_sum(t) == 10

        drive(ident_ctors, [('abc', 7, 2.5)])
        gi = graph_of(ident_ctors)
        assert 'Call ' not in gi and 'IntToFloat' in gi, gi
        assert ident_ctors('xy', 4, 0.5) == ('xy', 4, 0.5, 4.0)
        assert ident_ctors(99, '5', 2) == ('99', 5, 2.0, 5.0)

        drive(make_adder, [(10,)])
        gm = graph_of(make_adder)
        assert 'SetFuncAttr' in gm and 'Generic SET_FUNCTION_ATTRIBUTE' not in gm, gm
        assert make_adder(7) == 25


def test_polymorphic_number_arith_compare_array_double_and_setitem_splicing() -> None:
    import array as _array  # noqa: PLC0415

    def mix_ops(a, b):
        s = a + b
        d = a - b
        p = a * b
        q = a / b
        lt = a < b
        eq = a == b
        return (s, type(s) is int, d, p, q, lt, eq)

    class Array2D:
        def __init__(self, w: int, h: int) -> None:
            self.w = w
            self.h = h
            self.data = _array.array('d', [0.0]) * (w * h)

        def _idx(self, idx):
            i, j = idx
            return i * self.w + j

        def __getitem__(self, idx):
            return self.data[self._idx(idx)]

        def __setitem__(self, idx, val):
            self.data[self._idx(idx)] = val

    def sor_step(g: Array2D, omega: float) -> float:
        om4 = omega * 0.25
        om1 = 1.0 - omega
        for i in range(1, g.h - 1):
            for j in range(1, g.w - 1):
                g[i, j] = om4 * (g[i - 1, j] + g[i + 1, j] + g[i, j - 1] + g[i, j + 1]) + om1 * g[i, j]
        return g[1, 1]

    def make_grid() -> tuple[Array2D, float]:
        g = Array2D(4, 4)
        for i in range(4):
            for j in range(4):
                g[i, j] = float(i * 4 + j)
        return (g, 1.25)

    def raw_array(arr, idx: int, val) -> float:
        arr[idx] = val
        return arr[idx]

    check(
        mix_ops,
        [(2, 3), (2.5, 4), (3, 1.5), (1.25, 2.5)],
        [(float('nan'), 1.0), (1 << 40, 2), (True, 1), (3, 3.0)],
    )
    check(sor_step, [make_grid], [make_grid])
    check(
        raw_array,
        [lambda: (_array.array('d', [1.0, 2.0, 3.0]), 1, 4.5), lambda: (_array.array('d', [1.0, 2.0, 3.0]), -1, 7)],
        [lambda: (_array.array('i', [1, 2, 3]), 1, 9), lambda: (_array.array('d', [1.0]), 5, 1.0)],
    )

    with hir_session():
        drive(mix_ops, [(2, 3), (2.5, 4), (3, 1.5), (1.25, 2.5)])
        gm = graph_of(mix_ops)
        assert 'UnboxNumber' in gm and 'FloatCompare' in gm, gm
        assert 'Generic BINARY_OP' not in gm and 'Generic COMPARE_OP' not in gm, gm
        assert mix_ops(2, 3)[:2] == (5, True)
        assert mix_ops(2, 3.0)[:2] == (5.0, False)
        assert mix_ops(2.0, 3)[:2] == (5.0, False)

        g0 = make_grid()[0]
        drive(Array2D._idx, [(g0, (1, 1))])
        drive(Array2D.__getitem__, [(g0, (1, 1))])
        drive(Array2D.__setitem__, [(g0, (1, 1), 2.5)])
        drive(sor_step, [make_grid])
        gs = graph_of(sor_step)
        assert 'ArrayDoubleItem' in gs and 'StoreArrayDouble' in gs, gs
        assert 'Generic STORE_SUBSCR' not in gs and 'Generic BINARY_OP' not in gs, gs
        assert 'BuildTuple' not in gs, gs


def test_array_int_bytes_pure_keys_concat_eq_list_slice_tuple2_eq_and_unboxed_copy() -> None:
    import array as _array  # noqa: PLC0415

    def sparse_step(row, col, val, x, y, m: int) -> float:
        for r in range(m):
            sa = 0.0
            for i in range(row[r], row[r + 1]):
                sa += x[col[i]] * val[i]
            y[r] = sa
        return y[0] + y[m - 1]

    def bpe_merge_and_lookup(word: list[bytes], pair: tuple[bytes, bytes], ranks: dict[bytes, int]) -> list[int]:
        merged: list[bytes] = []
        i = 0
        while i < len(word) - 1:
            if (word[i], word[i + 1]) == pair:
                merged.append(word[i] + word[i + 1])
                i += 2
            else:
                merged.append(word[i])
                i += 1
        if i == len(word) - 1:
            merged.append(word[i])
        head = merged[:-1]
        tail = merged[1:]
        copy_all = merged[:]
        out = [ranks[b] for b in copy_all]
        if merged and merged[0] == pair[0] + pair[1]:
            out.append(len(head) + len(tail))
        return out

    def chained_bounds(x: int, w: int) -> bool:
        return 0 <= x < w

    def make_sparse():
        row = _array.array('i', [0, 2, 4])
        col = _array.array('i', [0, 1, 1, 0])
        val = _array.array('d', [1.5, 2.5, 3.0, 4.0])
        x = _array.array('d', [2.0, 5.0])
        y = _array.array('d', [0.0, 0.0])
        return (row, col, val, x, y, 2)

    ranks = {b'a': 1, b'b': 2, b'c': 3, b'ab': 4, b'bc': 5}
    check(sparse_step, [make_sparse], [make_sparse])
    check(
        bpe_merge_and_lookup,
        [([b'a', b'b', b'c', b'a', b'b'], (b'a', b'b'), ranks), ([b'b', b'c'], (b'a', b'b'), ranks)],
        [([b'a'], (b'a', b'b'), ranks), ([b'a', b'b'], (b'a', b'b', b'c'), ranks)],
    )
    check(chained_bounds, [(3, 10), (-1, 10), (10, 10)], [(0, 1)])

    with hir_session():
        drive(sparse_step, [make_sparse])
        gsp = graph_of(sparse_step)
        assert 'ArrayIntItem' in gsp and 'ArrayDoubleItem' in gsp and 'StoreArrayDouble' in gsp, gsp
        assert 'Leaf BINARY_OP' not in gsp, gsp

        drive(bpe_merge_and_lookup, [([b'a', b'b', b'c', b'a', b'b'], (b'a', b'b'), ranks)])
        gb = graph_of(bpe_merge_and_lookup)
        assert 'Tuple2Eq' in gb and 'BytesConcat' in gb and 'BytesEqual' in gb and 'ListSlice' in gb, gb
        assert 'BuildTuple 2' not in gb, gb
        assert 'Generic COMPARE_OP' not in gb, gb

        drive(chained_bounds, [(3, 10), (-1, 10)])
        gc = graph_of(chained_bounds)
        assert 'BoxInt' not in gc and 'Dup' not in gc, gc


def test_int_bitwise_shift_divmod_const_slice_and_large_int_const_float() -> None:
    class BigHolder:
        m1 = (1 << 31) - 1  # > compact 2**30 limit, exact in float

        def __init__(self, x: float) -> None:
            self.x = x

    def bit_ops(a: int, b: int, s: int) -> tuple[int, int, int, int, int, int, int]:
        a1 = a + 0
        b1 = b + 0
        return (a1 & b1, a1 | b1, a1 ^ b1, a1 << 2, a1 >> s, a1 // b1, a1 % b1)

    def bit32_aes(s0: int, s1: int, k: int) -> int:
        return ((s0 >> 24) << 24) ^ ((s1 >> 16) & 0xff) ^ k

    def const_slices(xs: list[int], txt: str) -> tuple[list[int], list[int], str]:
        return (xs[1:], xs[:], txt[1:])

    def big_int_add(h: BigHolder, x: float) -> float:
        return x + h.m1 + 2147483647

    h0 = BigHolder(1.0)
    with hir_session():
        drive(bit_ops, [(100, 7, 2), (255, 13, 3)])
        gb = graph_of(bit_ops)
        assert 'Generic BINARY_OP' not in gb and 'Leaf BINARY_OP' not in gb, gb
        assert 'IntBinary and' in gb and 'IntBinary xor' in gb and 'IntBinary lshift' in gb, gb
        assert 'IntBinary rshift' in gb and 'IntBinary floordiv' in gb and 'IntBinary mod' in gb, gb

        drive(bit32_aes, [(0xDEADBEEF, 0xCAFEBABE, 0x87654321)])
        gaes = graph_of(bit32_aes)
        assert 'IntBinary rshift' in gaes and 'IntBinary lshift' in gaes and 'IntBinary xor' in gaes, gaes
        assert 'IntBitop' not in gaes and 'Generic BINARY_OP' not in gaes and 'Leaf BINARY_OP' not in gaes, gaes
        assert bit32_aes(0xDEADBEEF, 0xCAFEBABE, 0x87654321) == ((0xDE << 24) ^ 0xFE ^ 0x87654321)

        drive(const_slices, [([1, 2, 3, 4], 'hello')])
        gs = graph_of(const_slices)
        assert gs.count('ListSlice') == 2 and 'StrSlice' in gs and 'Leaf BINARY_OP' not in gs, gs

        drive(big_int_add, [(h0, 1.5), (h0, -10.0)])
        gbig = graph_of(big_int_add)
        assert 'UnboxInt' not in gbig and 'ConstFloat' in gbig, gbig

    check(
        bit_ops,
        [(100, 7, 2), (255, 13, 3), (1000, 16, 4)],
        [(-5, 3, 2), (5, -2, 2), (10, 0, 1), (10, 3, -1), (1 << 29, 3, 2), (-(1 << 30) + 1, -2, 0)],
    )
    check(
        bit32_aes,
        [(0xDEADBEEF, 0xCAFEBABE, 0x87654321), (0x12345678, 0x9ABCDEF0, 0xFFFFFFFF)],
        [(1 << 70, 0x1234, 5)],
    )
    check(const_slices, [([1, 2, 3, 4], 'hello'), ([], '')], [([9], 'a')])
    check(big_int_add, [(h0, 1.5), (h0, -10.0)], [(h0, 0.0)])


def test_wave2a_load_fast_check_unary_bool_bitop_big_int_and_int_enum() -> None:
    import enum as _enum  # noqa: PLC0415
    import math as _math  # noqa: PLC0415

    class OpCode(_enum.IntEnum):
        NOP = 0
        ADD = 1
        CALL = 2
        RET = 3

    class WeirdCmpInt(int):
        __hash__ = None  # type: ignore[assignment]

        def __eq__(self, other: object) -> bool:
            return False

        def __lt__(self, other: object) -> bool:
            return True

    class WeirdIndexInt(int):
        def __index__(self) -> int:
            return 0

    table = ('nop', 'add', 'call', 'ret')
    mask64 = 0xFFFFFFFFFFFFFFFF
    big200 = (1 << 190) | (1 << 63) | (1 << 5)

    def load_fast_check_fn(flag: bool, x: int) -> int:
        if flag:
            y = x + 1
        return y

    def big_bit_and_unary(m: int, k: int) -> tuple[int, int, int, int]:
        low = m & -m
        inv = ~k
        masked = (m ^ (1 << 63)) & mask64
        shifted = (k << 1) | 1
        return (low, inv, masked, shifted)

    def float_neg_fn(x: float) -> tuple[float, float]:
        y = -x
        return (y, _math.copysign(1.0, y))

    def bool_bitop_fn(a: bool, b: bool) -> tuple[bool, bool, bool]:
        x = a & b
        y = a | b
        z = a ^ b
        return (x, y, z)

    def enum_and_big_cmp(op: int, big: int) -> tuple[bool, bool, bool, str]:
        is_call = op == OpCode.CALL
        is_lt = op < OpCode.RET
        big_nz = big > mask64
        name = table[op]
        return (is_call, is_lt, big_nz, name)

    def poly_index(xs: list[str], idx: int) -> str:
        return xs[idx]

    with hir_session():
        drive(load_fast_check_fn, [(True, 3), (True, 10)])
        glfc = graph_of(load_fast_check_fn)
        assert 'GuardNonNull' in glfc and 'Generic LOAD_FAST_CHECK' not in glfc, glfc

        drive(big_bit_and_unary, [(big200, mask64), (1 << 63, (1 << 130) + 7)])
        gbb = graph_of(big_bit_and_unary)
        assert 'IntBitop' in gbb and 'IntUnary' in gbb, gbb
        assert 'Generic BINARY_OP' not in gbb and 'Generic UNARY_NEGATIVE' not in gbb, gbb
        assert 'Generic UNARY_INVERT' not in gbb, gbb

        drive(float_neg_fn, [(1.5,), (-2.25,), (0.0,), (-0.0,)])
        gfn = graph_of(float_neg_fn)
        assert 'FloatNeg' in gfn and 'Generic UNARY_NEGATIVE' not in gfn, gfn

        drive(bool_bitop_fn, [(True, False), (True, True), (False, False)])
        gbool = graph_of(bool_bitop_fn)
        assert 'BoolBitop' in gbool and 'Generic BINARY_OP' not in gbool, gbool

        drive(enum_and_big_cmp, [(OpCode.CALL, big200), (OpCode.ADD, mask64)])
        ge = graph_of(enum_and_big_cmp)
        assert 'IntCompareObj' in ge and 'UnboxIntIndex' in ge, ge
        assert 'Generic COMPARE_OP' not in ge and 'Generic BINARY_SUBSCR' not in ge, ge

        lst = ['a', 'b', 'c', 'd']
        drive(poly_index, [(lst, 1), (lst, OpCode.CALL)])
        gpi = graph_of(poly_index)
        assert 'UnboxIntIndex' in gpi and 'Generic BINARY_SUBSCR' not in gpi, gpi

    check(load_fast_check_fn, [(True, 1), (True, 5)], [(False, 1)])
    check(
        big_bit_and_unary,
        [(big200, mask64), (1 << 63, (1 << 130) + 7), (42, -9)],
        [(0, 0), (-big200, -mask64), (1, -(1 << 100))],
    )
    check(
        float_neg_fn,
        [(1.5,), (-2.25,), (0.0,), (-0.0,)],
        [(float('inf'),), (float('-inf'),)],
    )
    check(
        bool_bitop_fn,
        [(True, False), (True, True), (False, False), (False, True)],
        [(3, 5), (True, 2)],
    )
    check(
        enum_and_big_cmp,
        [(OpCode.CALL, big200), (OpCode.ADD, mask64), (OpCode.NOP, 0)],
        [
            (OpCode.RET, -big200),
            (2, big200),
            (WeirdCmpInt(2), big200),
            (WeirdIndexInt(2), mask64),
            (OpCode.CALL, None),
        ],
    )
    lst = ['a', 'b', 'c', 'd']
    check(
        poly_index,
        [(lst, 1), (lst, OpCode.CALL), (lst, OpCode.NOP)],
        [(lst, -1), (lst, WeirdIndexInt(2)), (lst, 99), (lst, True)],
    )


def test_wave2b_big_int_arith_bit_methods_set_ops_list_repeat_and_tuple_keys() -> None:
    import enum as _enum  # noqa: PLC0415

    class Op(_enum.IntEnum):
        MOV = 1
        ADD = 2
        CALL = 3

    class CustomKey:
        def __init__(self, v: int) -> None:
            self.v = v

        def __hash__(self) -> int:
            return hash(self.v)

        def __eq__(self, other: object) -> bool:
            return isinstance(other, CustomKey) and self.v == other.v

    mask64 = (1 << 64) - 1
    big200 = (1 << 190) | (1 << 63) | 13

    def mask_and_wrap(w: int, x: int) -> tuple[int, int, int, int]:
        m = ((1 << (8 * w - 1)) * 2 - 1) & mask64
        x64 = x & mask64
        s64 = x64 - (1 << 64) if x64 >> 63 else x64
        q = (x64 + (1 << 64)) // 7
        r = (x64 - (1 << 64)) % 7
        return (m, s64, q, r)

    def bit_methods(m: int, small: int) -> tuple[int, int, int, int]:
        a = m.bit_length()
        b = m.bit_count()
        s1 = small + 1
        c = s1.bit_length()
        d = s1.bit_count()
        return (a, b, c, d)

    def set_ops_fn(xs: list[int], ys: list[int]) -> tuple[int, int, int, int]:
        s: set[int] = set()
        for x in xs:
            s.add(x)
        t: set[int] = set()
        for y in ys:
            t.add(y)
        u = s | t
        d = u - t
        sc = s.copy()
        sc |= t
        sc &= u
        sc -= d
        s.discard(xs[0] if xs else -1)
        s.discard(99999)
        return (len(s), len(u), len(d), len(sc))

    def set_discard_loud() -> int:
        before = _DROPPED[0]
        obj = Loud()
        s = {obj}
        s.discard(obj)
        del obj
        return _DROPPED[0] - before

    def list_repeat_fn(n: int, x: object) -> tuple[list[int], list[object], list[int]]:
        a = [0] * n
        b = [x] * n
        c = n * [1, 2]
        ac = a.copy()
        return (ac, b, c)

    def memo_tuple_keys(memo: dict[tuple[ta.Any, ...], bytes], key: tuple[ta.Any, ...], val: bytes) -> bytes | None:
        if None in key:
            return None
        hit = memo.get(key)
        if hit is not None:
            return hit
        memo[key] = val
        return memo[key]

    with hir_session():
        drive(mask_and_wrap, [(8, mask64), (4, 1 << 63), (8, big200)])
        gmw = graph_of(mask_and_wrap)
        assert 'IntArithObj' in gmw and 'IntBitop' in gmw, gmw
        assert 'Generic BINARY_OP' not in gmw, gmw

        drive(bit_methods, [(big200, 15), (mask64, 0), (-big200, -9)])
        gbm = graph_of(bit_methods)
        assert 'IntBitLength obj' in gbm and 'IntBitCount obj' in gbm, gbm
        assert 'IntBitLength i64' in gbm and 'IntBitCount i64' in gbm, gbm
        assert 'CallC' not in gbm, gbm

        drive(set_ops_fn, [([1, 2, 3, 4, 5, 6, 7, 8], [5, 6, 9, 10]), ([1, 2], [2, 3])])
        gso = graph_of(set_ops_fn)
        assert 'SetAdd' in gso and 'SetDiscard' in gso and 'SetBinop' in gso, gso
        assert 'Generic BINARY_OP' not in gso, gso

        drive(list_repeat_fn, [(5, None), (3, 'hi'), (0, 1)])
        glr = graph_of(list_repeat_fn)
        assert glr.count('ListRepeat') == 3 and 'Generic BINARY_OP' not in glr, glr

        k1 = (Op.MOV, 1, (2, 1234567890123))
        k2 = (Op.ADD, 2, None)
        drive(memo_tuple_keys, [lambda: ({}, k1, b'ab'), lambda: ({k1: b'ab'}, k1, b'ab'), lambda: ({}, k2, b'cd')])
        gmt = graph_of(memo_tuple_keys)
        assert 'Contains' in gmt and 'DictGet' in gmt and 'StoreDictItem' in gmt and 'DictItem' in gmt, gmt
        assert 'Generic STORE_SUBSCR' not in gmt and 'Generic CONTAINS_OP' not in gmt, gmt

    check(
        mask_and_wrap,
        [(8, mask64), (4, 1 << 63), (8, big200), (1, 0)],
        [(8, -1), (2, -big200), (8, 42)],
    )
    check(
        bit_methods,
        [(big200, 15), (mask64, 0), (-big200, -9)],
        [(0, -1), (True, 7), (False, 0)],
    )
    check(
        set_ops_fn,
        [([1, 2, 3, 4, 5, 6, 7, 8], [5, 6, 9, 10]), ([1, 2], [2, 3]), ([], [])],
        [([CustomKey(1), CustomKey(2)], [CustomKey(2), CustomKey(3)])],
    )
    check(set_discard_loud, [(), ()], [()])
    check(
        list_repeat_fn,
        [(5, None), (3, 'hi'), (0, 1)],
        [(-2, 'neg'), (4, Loud())],
    )
    k_custom = (Op.CALL, CustomKey(7))
    check(
        memo_tuple_keys,
        [
            lambda: ({}, (Op.MOV, 1, (2, 999999999999)), b'xy'),
            lambda: ({(Op.MOV, 1, (2, 999999999999)): b'hit'}, (Op.MOV, 1, (2, 999999999999)), b'xy'),
            lambda: ({}, (Op.ADD, None, (2, 1)), b'no'),
        ],
        [
            lambda: ({}, k_custom, b'ck'),
            lambda: ({k_custom: b'old'}, k_custom, b'ck'),
            lambda: ({}, (CustomKey(1), None), b'cn'),
        ],
    )


def test_wave3b_dict_pop_set_isdisjoint_and_big_const_cmp() -> None:
    class _WeirdKey:
        def __init__(self, v: int) -> None:
            self.v = v

        def __hash__(self) -> int:
            return hash(self.v)

        def __eq__(self, other: object) -> bool:
            return isinstance(other, _WeirdKey) and self.v == other.v

    def dict_pop_ops(d: dict[ta.Any, int], k: ta.Any, k2: ta.Any) -> tuple[int, int]:
        a = d.pop(k, -1)
        b = d.pop(k2)
        return (a, b)

    def dict_pop_unboxed_int(d: dict[int, int], n: int) -> int:
        total = 0
        for i in range(n):
            total += d.pop(i, -1)
        return total

    def set_disjoint_fn(a: set[int] | frozenset[int], b: ta.Any) -> bool:
        return a.isdisjoint(b)

    def saturate_and_big_loop(n: int, step: int) -> tuple[int, int]:
        cost = 0
        for _ in range(n):
            c = cost + step
            cost = 0x7FFFFFFF if c > 0x7FFFFFFF else c
        ip = (1 << 31) - 2
        for _ in range(n):
            ip -= 1
        return (cost, ip)

    with hir_session():
        drive(dict_pop_ops, [lambda: ({1: 10, 2: 20}, 1, 2), lambda: ({'a': 5, 'b': 6}, 'x', 'b')])
        gdp = graph_of(dict_pop_ops)
        assert 'DictPop default' in gdp and 'DictPop ' in gdp, gdp
        assert 'CallC' not in gdp, gdp

        drive(dict_pop_unboxed_int, [lambda: ({0: 10, 2: 30}, 4), lambda: ({1: 5}, 3)])
        gdpu = graph_of(dict_pop_unboxed_int)
        assert 'DictPop default' in gdpu and 'VirtualRangeIter' in gdpu, gdpu

        drive(set_disjoint_fn, [({1, 2}, {3, 4}), ({1, 2}, {2, 3})])
        gsd = graph_of(set_disjoint_fn)
        assert 'SetIsDisjoint' in gsd and 'CallC' not in gsd, gsd

        drive(saturate_and_big_loop, [(4, 100), (5, 50)])
        gsb = graph_of(saturate_and_big_loop)
        # 59-bit 2-digit Rep.INT handles 2**31 - 2 completely unboxed with zero deopts!
        assert 'IntBinary sub' in gsb and 'IntArithObj' not in gsb, gsb
        # Zero deopts on the saturated > 0x7FFFFFFF comparison and big loop counter!
        from ... import _rt  # noqa: PLC0415
        d0 = _rt.get_code_state(saturate_and_big_loop.__code__)['deopts']
        assert saturate_and_big_loop(5, 100) == (500, (1 << 31) - 7)
        assert _rt.get_code_state(saturate_and_big_loop.__code__)['deopts'] == d0

    check(
        dict_pop_ops,
        [
            lambda: ({1: 10, 2: 20}, 1, 2),
            lambda: ({1: 10, 2: 20}, 9, 2),
            lambda: ({'a': 3, 'b': 4}, 'a', 'b'),
            lambda: ({'a': 3, 'b': 4}, 'z', 'b'),
        ],
        [
            lambda: ({1: 10}, 1, 99),
            lambda: ({_WeirdKey(1): 7, _WeirdKey(2): 8}, _WeirdKey(1), _WeirdKey(2)),
        ],
    )
    check(
        dict_pop_unboxed_int,
        [lambda: ({0: 10, 2: 30}, 4), lambda: ({}, 3)],
        [lambda: ({1: 100}, 2)],
    )
    check(
        set_disjoint_fn,
        [
            ({1, 2}, {3, 4}),
            ({1, 2}, {2, 3}),
            (set(), {1}),
            ({1, 2}, frozenset({3})),
            (frozenset({1, 2}), {2, 4}),
        ],
        [
            ({1, 2}, [2, 3]),
            ({1, 2}, [3, 4]),
            ({_WeirdKey(1)}, {_WeirdKey(1)}),
        ],
    )
    check(
        saturate_and_big_loop,
        [(4, 100), (5, 0x10000000)],
        [(10, 0x40000000), (0, 1)],
    )


def test_wave5d1_s59_int_and_inline_list_ops() -> None:
    """
    Wave 5D-1:
    - 59-bit (<= 2-digit PyLong) `Rep.INT` unboxing, arithmetic (`add`, `sub`, `mul`, `lshift`, `rshift`,
      `and`, `or`, `xor`, `floordiv`, `mod`), `UnboxNumber`, and overflow deopt past `[-2**59, 2**59 - 1]`.
    - Loop entry guard when a loop-local enters as an `IntEnum` and is reassigned a plain `int` inside the loop.
    - Inline `paal/llpy` fast paths for `Item(list)`, `StoreListInt` (unique + shared/multi-ref), and `ListAppend`.
    """

    import enum  # noqa: PLC0415

    class _Op(enum.IntEnum):
        A = 10
        B = 20

    def s59_ops(a: int, b: int, sh: int) -> tuple[int, int, int, int, int, int, float]:
        s = a + b
        d = a - b
        m = a * b
        ls = (a & 0xFF) << sh
        rs = a >> 3
        xo = (a ^ b) | (a & b)
        fl = a + 1.5
        return (s, d, m, ls, rs, xo, fl)

    def enum_loop(n: int, flag: bool) -> int:
        al: int = _Op.A
        tot = 0
        for i in range(n):
            tot += al
            if flag:
                al = i + 5
        return tot

    def list_ops_loop(shared: list[int], n: int) -> tuple[int, list[int]]:
        local_l = [0] * n
        out: list[int] = []
        tot = 0
        for i in range(n):
            v = shared[i]
            local_l[i] = v + 1
            shared[i] = v + 2
            out.append(local_l[i])
            tot += local_l[i]
        return (tot, out)

    with hir_session():
        from ... import _rt  # noqa: PLC0415

        drive(s59_ops, [(100, 7, 4), (1 << 40, 3, 20)])
        d0 = _rt.get_code_state(s59_ops.__code__)['deopts']
        assert s59_ops(1 << 48, 9, 40) == (
            (1 << 48) + 9,
            (1 << 48) - 9,
            (1 << 48) * 9,
            0,
            1 << 45,
            ((1 << 48) ^ 9) | ((1 << 48) & 9),
            float(1 << 48) + 1.5,
        )
        assert s59_ops(-(1 << 50), 1 << 8, 50) == (
            -(1 << 50) + (1 << 8),
            -(1 << 50) - (1 << 8),
            -(1 << 58),
            0,
            -(1 << 47),
            ((-(1 << 50)) ^ (1 << 8)) | ((-(1 << 50)) & (1 << 8)),
            float(-(1 << 50)) + 1.5,
        )
        assert _rt.get_code_state(s59_ops.__code__)['deopts'] == d0

        drive(enum_loop, [(4, True), (4, False)])
        d_e = _rt.get_code_state(enum_loop.__code__)['deopts']
        assert enum_loop(6, True) == 10 + 5 + 6 + 7 + 8 + 9
        assert _rt.get_code_state(enum_loop.__code__)['deopts'] == d_e

        sh_box = [1, 2, 3, 4]
        drive(list_ops_loop, [lambda: (sh_box[:], 4), lambda: ([10, 20, 30, 40], 4)])
        d_l = _rt.get_code_state(list_ops_loop.__code__)['deopts']
        holder = [sh_box]  # keeps ob_ref_local > 1 to exercise mutex_trylock path
        res_tot, res_out = list_ops_loop(holder[0], 4)
        assert res_tot == 14 and res_out == [2, 3, 4, 5] and sh_box == [3, 4, 5, 6]
        assert _rt.get_code_state(list_ops_loop.__code__)['deopts'] == d_l

    check(
        s59_ops,
        [(10, 3, 2), (1 << 35, 1 << 20, 30)],
        [
            ((1 << 59) - 1, 0, 0),
            (-(1 << 59), 0, 0),
            ((1 << 59) - 1, 1, 0),    # add overflow > 59 bits -> deopt fallback
            (-(1 << 59), 1, 0),       # sub overflow < -2**59 -> deopt fallback
            (1 << 35, 1 << 30, 0),    # mul overflow > 59 bits -> deopt fallback
            (1, 2, 58),               # lshift edge
            (1, 2, 59),               # lshift overflow -> deopt fallback
            (1 << 70, 5, 2),          # 3-digit int -> deopt fallback
        ],
    )
    check(enum_loop, [(5, True), (5, False)], [(0, True), (10, True)])
    check(
        list_ops_loop,
        [lambda: ([1, 2, 3], 3), lambda: ([5, 6, 7, 8], 4)],
        [lambda: ([1], 1), lambda: ([1, 2], 5)],  # OOB -> IndexError
    )


def test_wave5d2_unboxed_bitops_big_int_promotion_and_callee_propagation() -> None:
    """
    Wave 5D-2:
    - 59-bit unboxed bitwise/shift ops (`1 << r`, `(m >> r) & 1`, `m |= 1 << r`, `m &= ~(1 << r)`, `~x`)
      emit pure `IntBinary` with zero boxing and zero deopts across 32-bit/58-bit bitmasks.
    - Constant shifts outside 0..58 (`x >> 63`, `1 << 63`) emit `IntBitop` immediately without guaranteed deopts.
    - Runtime >59-bit overflows (`1 << 62`, `~(1 << 70)`) promote cleanly to `big_ints` -> `IntBitop`/`IntUnary`/
      `IntArithObj` (even when `observed=True`) and propagate into spliced callers with zero steady deopts.
    """

    def reg_mask_ops(n: int) -> int:
        m = 0
        for r in range(n):
            m |= 1 << r
        for r in range(0, n, 2):
            if (m >> r) & 1:
                m &= ~(1 << r)
        return m ^ (~m & 0xff)

    def shift_63(x: int) -> tuple[int, int]:
        return (x >> 63, x << 63)

    def set_bit_helper(mask: int, r: int) -> int:
        return mask | (1 << r)

    def caller_splicing_big_bit(r: int) -> int:
        return set_bit_helper(0, r) - 1

    def invert_big(x: int) -> int:
        return ~x

    with hir_session():
        from ... import _rt  # noqa: PLC0415

        drive(reg_mask_ops, [(16,), (32,), (58,)])
        grm = graph_of(reg_mask_ops)
        assert 'IntBinary lshift' in grm and 'IntBinary rshift' in grm and 'IntBinary xor' in grm, grm
        assert 'IntBitop' not in grm and 'IntUnary' not in grm, grm
        d_rm = _rt.get_code_state(reg_mask_ops.__code__)['deopts']
        assert reg_mask_ops(58) == (
            sum(1 << r for r in range(1, 58, 2)) ^ (~sum(1 << r for r in range(1, 58, 2)) & 0xff)
        )
        assert _rt.get_code_state(reg_mask_ops.__code__)['deopts'] == d_rm

        drive(shift_63, [(1 << 63,), (42,)])
        gs63 = graph_of(shift_63)
        assert gs63.count('IntBitop') >= 2, gs63

        # Warm helper with small r, then storm with r=62 (>59-bit) -> promotes helper's big_int_sites,
        # then drive caller -> splices helper with propagated big_int_sites -> zero steady deopts!
        drive(set_bit_helper, [(0, 5), (1, 10)])
        for _ in range(120):
            assert set_bit_helper(0, 62) == (1 << 62)
            wait_jit_idle(timeout=5.0)
        d_h = _rt.get_code_state(set_bit_helper.__code__)['deopts']
        for _ in range(20):
            assert set_bit_helper(0, 62) == (1 << 62)
        assert _rt.get_code_state(set_bit_helper.__code__)['deopts'] == d_h

        drive(caller_splicing_big_bit, [(62,), (63,)])
        for _ in range(120):
            assert caller_splicing_big_bit(62) == (1 << 62) - 1
            wait_jit_idle(timeout=5.0)
        d_c = _rt.get_code_state(caller_splicing_big_bit.__code__)['deopts']
        for _ in range(20):
            assert caller_splicing_big_bit(62) == (1 << 62) - 1
        assert _rt.get_code_state(caller_splicing_big_bit.__code__)['deopts'] == d_c

        # Promote UNARY_INVERT on >59-bit ints to IntUnary with zero steady deopts
        drive(invert_big, [(7,), (42,)])
        for _ in range(120):
            assert invert_big(1 << 70) == ~(1 << 70)
            wait_jit_idle(timeout=5.0)
        d_i = _rt.get_code_state(invert_big.__code__)['deopts']
        for _ in range(20):
            assert invert_big(1 << 70) == ~(1 << 70)
        assert _rt.get_code_state(invert_big.__code__)['deopts'] == d_i

    check(reg_mask_ops, [(8,), (32,)], [(0,), (58,), (63,)])
    check(shift_63, [(1 << 63,), (0,)], [(-1,), (1 << 70,)])
    check(invert_big, [(0,), (42,)], [(-(1 << 59),), (1 << 70,)])


def test_layer1_dict_copy_set_resize_array_q_u64_invert_and_leaf_isinstance() -> None:
    """
    Layer 1 regression suite:
    - `dict.copy()` (`ll_dict_copy`) on compact + sparse (post-deletion) dicts with zero deopts.
    - `set.add()` resize while held by a list (`ob_ref_local > 1`) with zero deopts.
    - Inlined `DictItem` inside a callee `try/except KeyError` (hit + miss, zero deopts).
    - Leaf-class exact `isinstance` fast path: dynamic subclassing after compilation + custom `__class__` proxy.
    - `array('q')` hoisted `ArrayBuf`/`ArrayLen`/`ArrayIntItem`/`StoreArrayInt` + inline `len(array)` +
      out-of-compact-range `array('q')` fallback + `u64 & ~u64` with bit 63 set in `ll_int_bitop`.
    """

    import array as _array  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415

    def copy_sparse_dict(d: dict[int, int]) -> dict[int, int]:
        return d.copy()

    def grow_shared_set(holder: list[set[int]], n: int) -> int:
        s = holder[0]
        for i in range(n):
            s.add(i)
        return len(s)

    def lookup_or_default(d: dict[str, int], k: str) -> int:
        try:
            return d[k]
        except KeyError:
            return -1

    def caller_dict_try(d: dict[str, int], keys: list[str]) -> int:
        tot = 0
        for k in keys:
            tot += lookup_or_default(d, k)
        return tot

    class LeafA:
        __slots__ = ('v',)

        def __init__(self, v: int) -> None:
            self.v = v

    class LeafB:
        __slots__ = ('v',)

        def __init__(self, v: int) -> None:
            self.v = v

    class FakeProxy:
        @property  # type: ignore[misc]
        def __class__(self):
            return LeafA

    def classify_leaf(x: object) -> int:
        if isinstance(x, LeafA):
            return 1
        if isinstance(x, LeafB):
            return 2
        return 0

    def or_words_q(dst: _array.array, src: _array.array) -> int:
        n = len(dst)
        changed = 0
        for i in range(n):
            old = dst[i]
            nv = old | src[i]
            if nv != old:
                dst[i] = nv
                changed = 1
        return changed

    def bit_and_not_u64(a: int, b: int) -> int:
        return a & ~b

    # Build a sparse dict (many deletions) that previously triggered CPython 3.15t's PyDict_Copy spin.
    sparse: dict[int, int] = {i: i * 3 for i in range(100)}
    for i in range(0, 100, 2):
        del sparse[i]

    with hir_session():
        # 1. ll_dict_copy
        drive(copy_sparse_dict, [(sparse,), ({1: 10, 2: 20},), ({},)])
        d_dc = _rt.get_code_state(copy_sparse_dict.__code__)['deopts']
        c_sp = copy_sparse_dict(sparse)
        assert c_sp == sparse and c_sp is not sparse
        assert copy_sparse_dict({}) == {}
        assert _rt.get_code_state(copy_sparse_dict.__code__)['deopts'] == d_dc

        # 2. SetAdd shared resize
        drive(grow_shared_set, [lambda: ([set()], 40), lambda: ([set()], 80)])
        d_gs = _rt.get_code_state(grow_shared_set.__code__)['deopts']
        shared_holder: list[set[int]] = [set()]
        assert grow_shared_set(shared_holder, 200) == 200
        assert len(shared_holder[0]) == 200
        assert _rt.get_code_state(grow_shared_set.__code__)['deopts'] == d_gs

        # 3. Inlined DictItem inside callee try/except KeyError
        drive(lookup_or_default, [({'a': 10, 'b': 20}, 'a'), ({'a': 10}, 'missing')])
        drive(caller_dict_try, [({'a': 10, 'b': 20}, ['a', 'x', 'b', 'y'])])
        d_dt = _rt.get_code_state(caller_dict_try.__code__)['deopts']
        assert caller_dict_try({'a': 10, 'b': 20}, ['a', 'z', 'b']) == 29
        assert _rt.get_code_state(caller_dict_try.__code__)['deopts'] == d_dt

        # 4. Leaf IsInstance fast path + dynamic subclassing + __class__ property proxy
        la, lb = LeafA(1), LeafB(2)
        drive(classify_leaf, [(la,), (lb,), (42,)])
        assert classify_leaf(la) == 1
        assert classify_leaf(lb) == 2
        assert classify_leaf('other') == 0
        # Custom __class__ proxy must still satisfy isinstance(FakeProxy(), LeafA) == True!
        assert classify_leaf(FakeProxy()) == 1

        # Dynamically subclass LeafA AFTER classify_leaf is already compiled!
        class SubLeafA(LeafA):
            pass

        assert classify_leaf(SubLeafA(9)) == 1
        assert classify_leaf(la) == 1
        assert classify_leaf(lb) == 2

        # 5. array('q') hoisted ArrayBuf + ArrayLen + ArrayIntItem + StoreArrayInt + len(array)
        a_dst = _array.array('q', [0, 1, 0, 1 << 50])
        a_src = _array.array('q', [1 << 57, 1, 1 << 40, 1 << 50])
        drive(or_words_q, [lambda: (_array.array('q', [0, 1, 0, 1 << 50]), a_src)])
        gq = graph_of(or_words_q)
        assert "ArrayBuf 'i'" in gq and 'ArrayIntItem' in gq and 'StoreArrayInt' in gq, gq
        assert 'Length array' in gq, gq
        d_q = _rt.get_code_state(or_words_q.__code__)['deopts']
        assert or_words_q(a_dst, a_src) == 1
        assert list(a_dst) == [1 << 57, 1, 1 << 40, 1 << 50]
        assert or_words_q(a_dst, a_src) == 0
        assert _rt.get_code_state(or_words_q.__code__)['deopts'] == d_q

        # Out-of-compact-range array('q') values (>= 2**59 or <= -2**59) fall back cleanly!
        big_dst = _array.array('q', [1 << 61, -(1 << 62)])
        big_src = _array.array('q', [7, 1])
        assert or_words_q(big_dst, big_src) == 1
        assert list(big_dst) == [(1 << 61) | 7, (-(1 << 62)) | 1]

        # 6. u64 & ~u64 with bit 63 set in ll_int_bitop
        mask63 = 1 << 63
        full64 = (1 << 64) - 1
        drive(bit_and_not_u64, [(full64, mask63), (mask63 | 0xFF, 0x0F)])
        assert bit_and_not_u64(full64, mask63) == (1 << 63) - 1
        assert bit_and_not_u64(full64, full64) == 0
        assert bit_and_not_u64(mask63 | 0xF0, 0xFF) == mask63

    check(copy_sparse_dict, [(sparse,), ({1: 10, 2: 20},), ({},)], [({'a': 1},)])
    check(grow_shared_set, [lambda: ([set()], 30)], [lambda: ([{1, 2}], 100)])
    check(caller_dict_try, [({'a': 1, 'b': 2}, ['a', 'x', 'b'])], [({}, ['z'])])
    check(
        or_words_q,
        [lambda: (_array.array('q', [0, 3, 1 << 45]), _array.array('q', [1 << 57, 3, 1]))],
        [
            lambda: (_array.array('q', [1 << 61, -(1 << 62)]), _array.array('q', [3, 5])),
            lambda: (_array.array('i', [0, 1]), _array.array('i', [2, 1])),
        ],
    )
    check(
        bit_and_not_u64,
        [((1 << 64) - 1, 1 << 63), ((1 << 63) | 0xFF, 0x0F)],
        [((1 << 64) - 1, 0), (0, 1 << 63), (1 << 70, 1 << 63)],
    )


def test_wave6_ft_set_dict_bit_unfold_and_isinstance_pair_cache() -> None:
    """
    Verify Wave 6A + 6B optimizations:
    1. Non-leaf single-base `isinstance(x, Base)` lock-free `INST_YES`/`INST_NO` pair cache across 16 subclasses +
       unrelated types, dynamic `__bases__` mutation invalidation, and dynamic `__class__` property override.
    2. Stack-buffered single-pass `ll_set_ior_sub` (incl. `dst == b` shortcut & resize-and-resume) and
       `ll_set_binop_ior` (incl. empty-target fast path & resize-and-resume), plus inline `set_iter_step_inline`
       and locked thread-local direct dict insert under 4 concurrent threads.
    3. `FoldConstants` unfolding `BoxInt` into `IntBitLength`/`IntBitCount`.
    """

    class BaseNode:
        pass

    class OtherBase:
        pass

    subs = [type(f'W6Sub{i}', (BaseNode,), {}) for i in range(16)]
    others = [type(f'W6Oth{i}', (OtherBase,), {}) for i in range(8)]

    class DynamicChild(OtherBase):
        pass

    class FakeBase:
        @property  # type: ignore[misc]
        def __class__(self):
            return BaseNode

    def count_base_nodes(items: list[object]) -> int:
        n = 0
        for x in items:
            if isinstance(x, BaseNode):
                n += 1
        return n

    def set_and_dict_kernel(seed: int) -> int:
        # Exercise empty-target ior (>=5), resize-and-resume ior, ior_sub (`dst == b` and resize), VirtualSetIter,
        # and direct locked dict inserts (both int and str keys) with refcnt >= 2 so `is_unique_unlocked` is False.
        d_int: dict[int, int] = {}
        d_str: dict[str, int] = {}
        s_a: set[int] = set()
        s_b: set[int] = set()
        s_src = {seed + i for i in range(30)}
        s_kill = {seed + i for i in range(0, 30, 3)}
        # Keep aliases so refcnt >= 2 under MT!
        keep = (d_int, d_str, s_a, s_b)
        s_a |= s_src  # empty target + >=5
        s_b |= {seed, seed + 1}
        s_b |= s_src - s_kill  # resize-and-resume ior_sub
        s_b |= s_src - s_b  # `dst == b` shortcut!
        acc = 0
        for v in s_b:
            d_int[v] = v * 2
            d_str[f'k{v}'] = v + 1
            acc += v
        for v in s_a:
            acc += d_int[v] + d_str[f'k{v}']
        assert len(keep) == 4
        return acc

    def bit_unfold_loop(n: int) -> int:
        s = 0
        for i in range(1, n):
            v = i * 3 + 1
            s += v.bit_length() + v.bit_count()
        return s

    with hir_session(direct_entries=True):
        mixed: list[object] = [c() for c in subs] + [c() for c in others] + [1, 'x', None, BaseNode()]
        drive(count_base_nodes, [(mixed,)])
        assert count_base_nodes(mixed) == len(subs) + 1
        assert 'IsInstance' in graph_of(count_base_nodes)

        # Dynamic __class__ property override must still return True!
        assert count_base_nodes([FakeBase(), others[0]()]) == 1

        # Dynamic __bases__ mutation on DynamicChild must invalidate INST_NO!
        dc_inst = DynamicChild()
        assert count_base_nodes([dc_inst]) == 0
        DynamicChild.__bases__ = (BaseNode,)
        assert count_base_nodes([dc_inst]) == 1
        DynamicChild.__bases__ = (OtherBase,)
        assert count_base_nodes([dc_inst]) == 0

        # FoldConstants unfolding BoxInt -> IntBitLength/IntBitCount i64
        drive(bit_unfold_loop, [(12,), (20,)])
        gb = graph_of(bit_unfold_loop)
        assert 'IntBitLength i64' in gb and 'IntBitCount i64' in gb, gb
        assert bit_unfold_loop(30) == sum((i * 3 + 1).bit_length() + (i * 3 + 1).bit_count() for i in range(1, 30))

        # Multithreaded free-threaded exercise of set_iter_step_inline, ll_set_ior_sub, ll_set_binop_ior,
        # and locked thread-local direct dict insert.
        expected_10 = sum(10 + i for i in range(30)) * 4 + 30
        drive(set_and_dict_kernel, [(0,), (10,)])
        assert set_and_dict_kernel(10) == expected_10

        import threading  # noqa: PLC0415

        errs: list[BaseException] = []
        bar = threading.Barrier(4)

        def worker(base: int) -> None:
            try:
                bar.wait(timeout=10.0)
                exp = sum(base + i for i in range(30)) * 4 + 30
                for _ in range(40):
                    got = set_and_dict_kernel(base)
                    if got != exp:
                        raise AssertionError(f'expected {exp}, got {got}')
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        ts = [threading.Thread(target=worker, args=(i * 100,)) for i in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(timeout=30.0)
        assert not errs, errs

    check(count_base_nodes, [([subs[0](), others[0](), BaseNode()],)], [([FakeBase(), 1, subs[-1]()],)])
    check(set_and_dict_kernel, [(0,), (5,)], [(1000,)])
    check(bit_unfold_loop, [(10,), (25,)], [(1,), (50,)])


def test_cold_exc_handler_spliced_dict_item() -> None:
    """
    `is_cold_exc_handler`: a spliced `try: return cache[k] except KeyError:` whose `except` branch recorded zero
    executions during first-tier profiling specializes to `DictItem` (enabling loop hoisting, as in
    `logging.Logger.isEnabledFor`), while still deopting cleanly if a previously unseen key arrives later.
    """

    class CachedLookup:
        __slots__ = ('cache',)

        def __init__(self) -> None:
            self.cache: dict[int, int] = {10: 42}

        def get_val(self, k: int) -> int:
            try:
                return self.cache[k]
            except KeyError:
                v = k * 3 + 1
                self.cache[k] = v
                return v

    def loop_cached(obj: CachedLookup, n: int) -> int:
        s = 0
        for _ in range(n):
            s += obj.get_val(10)
        return s

    def one_cached(obj: CachedLookup, k: int) -> int:
        return obj.get_val(k)

    c = CachedLookup()
    with hir_session():
        drive(loop_cached, [(c, 20), (c, 30)])
        g = graph_of(loop_cached)
        assert 'DictItem' in g, g
        assert 'Leaf BINARY_OP' not in g, g
        assert loop_cached(c, 50) == 2100

        # Late cache miss must deopt cleanly, populate `cache[7]`, and succeed on subsequent calls.
        drive(one_cached, [(c, 10), (c, 10)])
        assert one_cached(c, 7) == 22
        assert c.cache[7] == 22
        assert one_cached(c, 7) == 22

    check(loop_cached, [lambda: (CachedLookup(), 15)], [lambda: (CachedLookup(), 0)])
    check(one_cached, [lambda: (CachedLookup(), 10)], [lambda: (CachedLookup(), 99)])


def test_layer2_p1a_array_u32_u8_append_pop_and_viter() -> None:
    """
    Layer 2 Wave P1-A:
    - 2-bit tagged `ArrayBuf` / `ArrayIntItem` / `StoreArrayInt` inline fast paths for `'I'` (u32), `'B'` (u8),
      `'i'`, `'q'`, `'l'` (both hoisted and non-hoisted).
    - Unboxed `ArrayAppendInt` (zero deopts across growth, exact `OverflowError`/`BufferError`, blocks `ArrayBuf`
      hoisting when in-loop) and `ArrayPopInt` (exact `IndexError`/`BufferError`, non-s59 `'q'` no-corruption deopt).
    - Zero-alloc unboxed `VirtualSeqIter(array.array, unboxed_int=True)` with `RangeIdx` box elision + cold deopt
      materialization on non-s59 `'q'` and `'d'` arrays.
    - Free-threaded multithreaded safety.
    """

    import array as _array  # noqa: PLC0415
    import threading  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415

    def bitset_or_u32(dst: _array.array, src: _array.array) -> int:
        n = len(dst)
        tot = 0
        for i in range(n):
            v = dst[i] | src[i]
            dst[i] = v
            tot += v.bit_count()
        return tot

    def probe_u8_u32(states: _array.array, words: _array.array, i: int) -> int:
        if states[i] == 1:
            return words[i]
        states[i] = 1
        words[i] = 0xDEADBEEF
        return 0

    def push_and_grow(arr: _array.array, n: int) -> int:
        for i in range(n):
            arr.append(i * 3 + 1)
        return len(arr)

    def push_and_read_same_loop(arr: _array.array, n: int) -> int:
        s = 0
        for i in range(n):
            arr.append(i + 1)
            s += arr[i]
        return s

    def pop_all(arr: _array.array) -> int:
        s = 0
        while arr:
            s += arr.pop()
        return s

    def pop_one(arr: _array.array) -> int:
        return arr.pop()

    def sum_array_viter(arr: _array.array) -> int:
        s = 0
        for x in arr:
            s += x
        return s

    with hir_session():
        # 1. Hoisted 'I' (u32, including bit 31 set!) and 'B' (u8)
        d_u32 = _array.array('I', [0x80000001, 0, 0xFFFF0000, 7])
        s_u32 = _array.array('I', [0x7FFFFFFE, 0xFFFFFFFF, 0x0000FFFF, 8])
        drive(bitset_or_u32, [lambda: (_array.array('I', [0x80000001, 0, 0xFFFF0000, 7]), s_u32)])
        g_or = graph_of(bitset_or_u32)
        assert "ArrayBuf 'i'" in g_or and 'ArrayIntItem' in g_or and 'StoreArrayInt' in g_or, g_or
        d0 = _rt.get_code_state(bitset_or_u32.__code__)['deopts']
        assert bitset_or_u32(d_u32, s_u32) == 32 + 32 + 32 + 4
        assert list(d_u32) == [0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 15]
        # Same compiled function works on 'B' and 'i' with zero deopts too!
        d_u8 = _array.array('B', [0x0F, 0x80, 0])
        s_u8 = _array.array('B', [0xF0, 0x7F, 0xAA])
        assert bitset_or_u32(d_u8, s_u8) == 8 + 8 + 4
        assert list(d_u8) == [0xFF, 0xFF, 0xAA]
        assert _rt.get_code_state(bitset_or_u32.__code__)['deopts'] == d0

        # 2. Non-hoisted 'B' + 'I'
        drive(
            probe_u8_u32,
            [
                lambda: (_array.array('B', [0, 1, 0]), _array.array('I', [10, 0xCAFEBABE, 30]), 1),
                lambda: (_array.array('B', [0, 1, 0]), _array.array('I', [10, 0xCAFEBABE, 30]), 0),
            ],
        )
        g_pr = graph_of(probe_u8_u32)
        assert 'ArrayIntItem' in g_pr and 'StoreArrayInt' in g_pr, g_pr
        st_b = _array.array('B', [0, 1])
        wd_i = _array.array('I', [0, 0xCAFEBABE])
        assert probe_u8_u32(st_b, wd_i, 1) == 0xCAFEBABE
        assert probe_u8_u32(st_b, wd_i, 0) == 0
        assert st_b[0] == 1 and wd_i[0] == 0xDEADBEEF

        # 3. ArrayAppendInt: zero deopts across multiple reallocations!
        drive(push_and_grow, [lambda: (_array.array('I'), 16), lambda: (_array.array('q'), 16)])
        g_pg = graph_of(push_and_grow)
        assert 'ArrayAppendInt' in g_pg, g_pg
        d_pg = _rt.get_code_state(push_and_grow.__code__)['deopts']
        a_grow = _array.array('I')
        assert push_and_grow(a_grow, 500) == 500
        assert a_grow[0] == 1 and a_grow[499] == 499 * 3 + 1
        a_grow_b = _array.array('B')
        assert push_and_grow(a_grow_b, 80) == 80
        assert a_grow_b[79] == 79 * 3 + 1
        assert _rt.get_code_state(push_and_grow.__code__)['deopts'] == d_pg

        # OverflowError & BufferError on ArrayAppendInt
        with pytest.raises(OverflowError):
            push_and_grow(_array.array('B'), 100)
        a_exp = _array.array('I', [1, 2, 3])
        a_exp.append(4)  # ensure slack capacity (len < allocated)
        mv = memoryview(a_exp)
        try:
            with pytest.raises(BufferError):
                push_and_grow(a_exp, 1)
            assert list(a_exp) == [1, 2, 3, 4]
        finally:
            mv.release()

        # 4. Soundness: ArrayAppendInt in loop MUST block ArrayBuf hoisting!
        drive(push_and_read_same_loop, [lambda: (_array.array('I'), 32)])
        g_prl = graph_of(push_and_read_same_loop)
        assert 'ArrayAppendInt' in g_prl and 'ArrayBuf' not in g_prl, g_prl
        a_prl = _array.array('I')
        assert push_and_read_same_loop(a_prl, 200) == 200 * 201 // 2

        # 5. ArrayPopInt: inline fast path + Truth array + exceptions + non-s59 'q' no-corruption deopt
        drive(pop_all, [lambda: (_array.array('I', [1, 2, 3, 0x80000000]),), lambda: (_array.array('B', [10, 20]),)])
        g_pa = graph_of(pop_all)
        assert 'ArrayPopInt' in g_pa and 'Truth array' in g_pa, g_pa
        d_pa = _rt.get_code_state(pop_all.__code__)['deopts']
        assert pop_all(_array.array('I', [0xFFFFFFFF, 1, 2])) == 0xFFFFFFFF + 3
        assert pop_all(_array.array('q', [-5, 100, 1 << 50])) == (1 << 50) + 95
        assert _rt.get_code_state(pop_all.__code__)['deopts'] == d_pa

        drive(pop_one, [lambda: (_array.array('q', [1, 2]),)])
        with pytest.raises(IndexError):
            pop_one(_array.array('I'))
        a_big = _array.array('q', [7, 1 << 62])
        assert pop_one(a_big) == 1 << 62
        assert list(a_big) == [7]
        a_exp2 = _array.array('I', [10, 20])
        mv2 = memoryview(a_exp2)
        try:
            with pytest.raises(BufferError):
                pop_one(a_exp2)
            assert list(a_exp2) == [10, 20]
        finally:
            mv2.release()

        # 6. Zero-alloc unboxed VirtualSeqIter(array.array, unboxed_int=True) + RangeIdx box elision
        drive(sum_array_viter, [(_array.array('I', [1, 2, 3, 0x80000000]),), (_array.array('B', [10, 20, 30]),)])
        g_vi = graph_of(sum_array_viter)
        assert 'VirtualSeqIter array int' in g_vi and 'RangeIdx' in g_vi, g_vi
        assert 'BoxInt' not in g_vi and 'GetIter' not in g_vi, g_vi
        d_vi = _rt.get_code_state(sum_array_viter.__code__)['deopts']
        assert sum_array_viter(_array.array('I', [0xFFFFFFFF, 1, 2, 3])) == 0xFFFFFFFF + 6
        assert sum_array_viter(_array.array('B', range(256))) == 255 * 256 // 2
        assert sum_array_viter(_array.array('i', [-10, 20, -30, 40])) == 20
        assert sum_array_viter(_array.array('q', [1 << 50, -(1 << 49), 5])) == (1 << 49) + 5
        assert sum_array_viter(_array.array('I')) == 0
        assert _rt.get_code_state(sum_array_viter.__code__)['deopts'] == d_vi
        # Cold mid-loop deopt materializing real arrayiterator at exact index (non-s59 'q' & float 'd'):
        assert sum_array_viter(_array.array('q', [1, 2, 1 << 61, 3])) == (1 << 61) + 6
        assert sum_array_viter(_array.array('d', [1.5, 2.5, 3.0])) == 7.0

        # 7. Multithreaded FT safety under 4 threads
        errs: list[BaseException] = []

        def worker(tid: int) -> None:
            try:
                for _ in range(30):
                    arr = _array.array('I')
                    push_and_grow(arr, 40)
                    tot = sum_array_viter(arr)
                    assert tot == sum(i * 3 + 1 for i in range(40))
                    popped = pop_all(arr)
                    assert popped == tot and len(arr) == 0
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        ts = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(timeout=30.0)
        assert not errs, errs

    check(bitset_or_u32, [lambda: (_array.array('I', [1, 2]), _array.array('I', [3, 4]))],
          [lambda: (_array.array('B', [1, 2]), _array.array('B', [4, 8]))])
    check(push_and_grow, [lambda: (_array.array('I'), 20)], [lambda: (_array.array('q'), 50)])
    check(pop_all, [lambda: (_array.array('I', [10, 20, 30]),)], [lambda: (_array.array('q', [-1, 1 << 50]),)])
    check(sum_array_viter, [(_array.array('I', [1, 2, 3]),)], [(_array.array('q', [1, 1 << 61, 2]),)])


def test_int_mask_narrow_big_ints_and_classmethod_descriptors() -> None:
    """
    - Narrow `big_ints` promotion: overflowing `a << 30` promotes only that single site (not unrelated 32-bit bitops
      in the same function), and `IntMask` breaks big-int contagion back to `Rep.INT` at `& mask` (both operand
      orders), folding `Const` and `BoxInt` inputs cleanly.
    - `types.ClassMethodDescriptorType`: `int.from_bytes(b[i:i+4], 'big'|'little')` plans without `Generic LOAD_ATTR`
      and fuses to `BytesSliceToInt`; subclasses preserve subclass type and override/monkeypatch invalidation;
      `dict.fromkeys`, `bytes.fromhex`, and `float.fromhex` compile directly without `Generic LOAD_ATTR`.
    """

    import enum  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415
    from ... import get_compiled_metadata  # noqa: PLC0415

    class SubInt(int):
        pass

    class OverrideInt(int):
        @classmethod
        def from_bytes(cls, b, byteorder='big', *, signed=False):
            return cls(super().from_bytes(b, byteorder, signed=signed) + 1000)

    class MutInt(int):
        pass

    class MyFlag(enum.IntEnum):
        X = 7

    class CustomAnd:
        def __and__(self, other):
            return other ^ 0x55

        def __rand__(self, other):
            return other ^ 0xAA

    def sha_like(a, b, n):
        mask = 0xFFFFFFFF
        acc = 0
        # Loop 1: pure 32-bit bitops - must stay unboxed Rep.INT even though Loop 2 has a >59-bit shift.
        for i in range(n):
            acc = (acc ^ ((i << 7) | (i >> 1))) & mask
        # Loop 2: single >59-bit shift `a << 30`, masked back via `IntMask` (both `expr & mask` and `mask & expr`).
        x = a
        y = b
        for _ in range(n):
            wide = (x << 30) | (x >> 2)
            x = (wide + y) & mask
            y = mask & ((y << 30) ^ x)
        return (acc + x + y) & mask

    def mask_sym_and_neg(x):
        return (0xFFFF & (x << 40)) + (((x << 40) - 5) & 0xFFFFFFFF)

    def mask_const_and_box(x):
        c_folded = ((1 << 100) + 0xDEADBEEF) & 0xFFFFFFFF
        y = x << 40
        z = (y & 0xFF) + c_folded
        return z

    def from_bytes_direct(buf):
        s = 0
        for i in range(0, len(buf), 4):
            s += int.from_bytes(buf[i:i + 4], 'big')
        return s

    def from_bytes_little(buf):
        s = 0
        for i in range(0, len(buf), 4):
            s += int.from_bytes(buf[i:i + 4], 'little')
        return s

    def classmethod_misc(ks, v, hx, fhx):
        d = dict.fromkeys(ks, v)
        raw = bytes.fromhex(hx)
        flt = float.fromhex(fhx)
        return len(d), d[ks[0]], raw, flt

    def subint_from_bytes(cls, raw):
        return cls.from_bytes(raw, 'big')

    def mutint_from_bytes(raw):
        return MutInt.from_bytes(raw, 'big')

    def storm_only_shift(a, n):
        mask = 0xFFFFFFFF
        acc = 0
        # Unrelated 32-bit loop: must stay unboxed `IntBinary` when `a << 30` storms.
        for i in range(n):
            acc = (acc ^ ((i << 7) | (i >> 1))) & mask
        # Returned directly without an `OperandTypes`-watched consumer, exercising `_promote_big_ints`.
        return acc, a << 30

    def _spliced_rot_hi(x, y):
        return (((x << 30) | (x >> 2)) + y) & 0xFFFFFFFF

    def call_spliced_rot(a, b, n):
        for _ in range(n):
            a, b = _spliced_rot_hi(a, b), a
        return a

    ref_r1 = sha_like(0xDEADBEEF, 0xCAFEBABE, 16)
    ref_r2 = sha_like(0xFFFFFFFF, 0x80000000, 16)
    ref_st = storm_only_shift(0xDEADBEEF, 12)
    ref_sp = call_spliced_rot(0xDEADBEEF, 0xCAFEBABE, 16)

    with hir_session(direct_entries=True):
        # 1a. Tier-1 `OperandTypes` back-propagation promotes both `<< 30` sites on compile #1 (0 deopts, 0 storms)
        drive(sha_like, [(0x80000001, 0xCAFEBABE, 8), (0xFFFFFFFF, 0x12345678, 8)])
        g_sha = graph_of(sha_like)
        md_sha = get_compiled_metadata(sha_like.__code__) or {}
        assert md_sha.get('storms', 0) == 0, md_sha
        assert _rt.get_code_state(sha_like.__code__)['deopts'] == 0
        assert (
            ('IntBitop lshift' in g_sha and 'IntMask 0xffffffff' in g_sha) or
            ('IntWideChain exact_i64' in g_sha and 'IntWideChain wrap_u64' in g_sha)
        ), g_sha
        assert 'IntBinary lshift' in g_sha or 'IntWideChain wrap_u64' in g_sha, g_sha
        assert sha_like(0xDEADBEEF, 0xCAFEBABE, 16) == ref_r1
        assert sha_like(0xFFFFFFFF, 0x80000000, 16) == ref_r2
        assert _rt.get_code_state(sha_like.__code__)['deopts'] == 0

        # 1b. Spliced callee also infers `big_ints` from Tier-1 profile with 0 deopts
        drive(call_spliced_rot, [(0x80000001, 0xCAFEBABE, 8), (0xFFFFFFFF, 0x12345678, 8)])
        assert call_spliced_rot(0xDEADBEEF, 0xCAFEBABE, 16) == ref_sp
        assert _rt.get_code_state(call_spliced_rot.__code__)['deopts'] == 0
        g_sp = graph_of(call_spliced_rot)
        assert 'IntMask 0xffffffff' in g_sp or 'IntWideChain wrap_u64' in g_sp, g_sp

        # 1c. Narrow storm promotion when an overflowing shift has no watched consumer: promotes only that 1 site
        drive(storm_only_shift, [(0x80000001, 8), (0xFFFFFFFF, 8)])
        for _ in range(40):
            assert storm_only_shift(0xDEADBEEF, 12) == ref_st
            assert wait_jit_idle()
            if (get_compiled_metadata(storm_only_shift.__code__) or {}).get('big_int_sites'):
                break
        md_st = get_compiled_metadata(storm_only_shift.__code__) or {}
        g_st = graph_of(storm_only_shift)
        assert len(md_st.get('big_int_sites', ())) == 1, (md_st.get('big_int_sites'), g_st)
        assert ('IntBinary lshift' in g_st or 'IntWideChain wrap_u64' in g_st) and 'IntBitop lshift' in g_st, g_st
        d_st = _rt.get_code_state(storm_only_shift.__code__)['deopts']
        assert storm_only_shift(0xDEADBEEF, 12) == ref_st
        assert _rt.get_code_state(storm_only_shift.__code__)['deopts'] == d_st

        # Negative big ints, bool, IntEnum, and custom __and__ deopt cleanly
        drive(mask_sym_and_neg, [(1 << 30,), (-(1 << 30),)])
        g_msn = graph_of(mask_sym_and_neg)
        assert 'IntMask' in g_msn or 'IntWideChain wrap_u64' in g_msn, g_msn
        assert mask_sym_and_neg(-1) == (0xFFFF & (-1 << 40)) + (((-1 << 40) - 5) & 0xFFFFFFFF)
        assert mask_sym_and_neg(0) == ((-5) & 0xFFFFFFFF)
        assert mask_sym_and_neg(MyFlag.X) == (0xFFFF & (7 << 40)) + (((7 << 40) - 5) & 0xFFFFFFFF)

        drive(mask_const_and_box, [(1 << 30,), (1 << 35,)])
        g_mcb = graph_of(mask_const_and_box)
        assert 'IntMask 0xff' in g_mcb, g_mcb
        assert mask_const_and_box(3) == (((3 << 40) & 0xFF) + 0xDEADBEEF)

        # 2. ClassMethodDescriptorType: int.from_bytes -> BytesSliceToInt
        sample = bytes(range(32))
        drive(from_bytes_direct, [(sample,), (sample[:16],)])
        g_fb = graph_of(from_bytes_direct)
        assert 'BytesSliceToInt' in g_fb, g_fb
        assert 'Generic LOAD_ATTR' not in g_fb and 'BytesSlice ' not in g_fb, g_fb
        assert from_bytes_direct(sample) == sum(int.from_bytes(sample[i:i + 4], 'big') for i in range(0, 32, 4))

        drive(from_bytes_little, [(sample,), (sample[:16],)])
        g_fbl = graph_of(from_bytes_little)
        assert 'BytesSliceToInt' in g_fbl and 'Generic LOAD_ATTR' not in g_fbl, g_fbl

        # 3. Other ClassMethodDescriptorType builtins: dict.fromkeys, bytes.fromhex, float.fromhex
        drive(classmethod_misc, [(('a', 'b'), 7, '0a0b', '0x1.8p+1'), (('x',), 9, 'ff', '0x1.0p+2')])
        g_cm = graph_of(classmethod_misc)
        assert 'Generic LOAD_ATTR' not in g_cm, g_cm
        assert classmethod_misc(('k1', 'k2'), 5, 'deadbeef', '0x1.0p+3') == (2, 5, b'\xde\xad\xbe\xef', 8.0)

        # 4. int subclass preservation + override + GuardClassVersion invalidation on monkeypatch
        drive(subint_from_bytes, [(SubInt, b'\x01\x02'), (SubInt, b'\x00\x05')])
        out_sub = subint_from_bytes(SubInt, b'\x01\x02')
        assert type(out_sub) is SubInt and out_sub == 0x0102
        out_ov = subint_from_bytes(OverrideInt, b'\x00\x05')
        assert type(out_ov) is OverrideInt and out_ov == 1005

        drive(mutint_from_bytes, [(b'\x00\x07',), (b'\x00\x08',)])
        assert type(mutint_from_bytes(b'\x00\x07')) is MutInt and mutint_from_bytes(b'\x00\x07') == 7
        setattr(MutInt, 'from_bytes', classmethod(lambda cls, b, bo='big': cls(999)))
        try:
            out_mut = mutint_from_bytes(b'\x00\x07')
            assert type(out_mut) is MutInt and out_mut == 999
        finally:
            delattr(MutInt, 'from_bytes')

    def custom_and_fn(x):
        return (x & 0xFF) + (0xFF & x)

    check(
        sha_like,
        [(0x80000001, 0xCAFEBABE, 8), (0xFFFFFFFF, 0x12345678, 6)],
        [(0, 0, 4), (-1, -5, 4), (1 << 70, -(1 << 80), 4), (MyFlag.X, 1, 4)],
    )
    check(
        mask_sym_and_neg,
        [(1 << 30,), (1 << 35,)],
        [(0,), (-1,), (-(1 << 60) - 5,), (True,), (MyFlag.X,)],
    )
    check(
        custom_and_fn,
        [(1 << 70,), (-(1 << 70),)],
        [(CustomAnd(),), (True,), (MyFlag.X,)],
    )
    check(
        from_bytes_direct,
        [(bytes(range(16)),), (bytes(range(8)),)],
        [(b'',), (b'\x01\x02',), (bytearray(b'\x01\x02\x03\x04'),)],
    )
    check(
        from_bytes_little,
        [(bytes(range(16)),), (bytes(range(8)),)],
        [(b'',), (b'\x01\x02\x03',)],
    )
    check(
        classmethod_misc,
        [(('a', 'b'), 7, '0a0b', '0x1.8p+1'), (('x',), 9, 'ff', '0x1.0p+2')],
        [(['p', 'q'], None, '00ff', '-0x1.4p+0')],
    )
    check(
        subint_from_bytes,
        [(SubInt, b'\x01\x02'), (SubInt, b'\x00\x05')],
        [(int, b'\x01\x02'), (OverrideInt, b'\x00\x05')],
    )


def test_unboxed_divmod_virtual_tuple() -> None:
    """
    `divmod(a, b)` on exact `int` operands lowers to `IntBinary floordiv` + `IntBinary mod` wrapped in
    `VirtualTuple` (zero tuple allocation and zero `CallC` when unpacked or indexed), while cleanly
    materializing on escape and falling back on `b <= 0`, `ZeroDivisionError`, big ints, floats, and custom
    `__divmod__`.
    """

    class CustomDivmod:
        def __divmod__(self, other):
            return ('q', other)

    def unpack_dyn(a: int, b: int) -> int:
        q, r = divmod(a, b)
        return q * 100 + r

    def unpack_const9(place: int) -> int:
        row, col = divmod(place, 9)
        return row * 10 + col

    def unpack_pow2(x: int) -> int:
        q, r = divmod(x, 8)
        return q * 16 + r

    def escaping_pair(a: int, b: int) -> tuple[int, int]:
        return divmod(a, b)

    def index_only(a: int, b: int) -> int:
        return divmod(a, b)[0] + divmod(a, b)[1] * 3

    def const_neg_div(a: int) -> tuple[int, int]:
        return divmod(a, -9)

    def owned_operands(xs: list[int], b: int) -> int:
        tot = 0
        for x in xs:
            q, r = divmod(x, b)
            tot += q + r
        return tot

    with hir_session():
        from ... import _rt  # noqa: PLC0415

        drive(unpack_dyn, [(47, 9), (100, 7)])
        gd = graph_of(unpack_dyn)
        assert 'IntBinary floordiv' in gd and 'IntBinary mod' in gd, gd
        assert 'CallC' not in gd and 'BuildTuple' not in gd and 'TupleItem' not in gd, gd
        d0 = _rt.get_code_state(unpack_dyn.__code__)['deopts']
        assert unpack_dyn(47, 9) == 502
        assert unpack_dyn(-1, 9) == -92
        assert unpack_dyn(-(1 << 50), 9) == (-(1 << 50) // 9) * 100 + (-(1 << 50) % 9)
        assert _rt.get_code_state(unpack_dyn.__code__)['deopts'] == d0

        drive(unpack_const9, [(0,), (47,), (80,)])
        g9 = graph_of(unpack_const9)
        assert 'IntBinary floordiv' in g9 and 'IntBinary mod' in g9, g9
        assert 'CallC' not in g9 and 'BuildTuple' not in g9, g9
        assert unpack_const9(47) == 52
        assert unpack_const9(-10) == -12

        drive(unpack_pow2, [(19,), (-19,)])
        g8 = graph_of(unpack_pow2)
        assert 'IntBinary floordiv' in g8 and 'IntBinary mod' in g8, g8
        assert 'CallC' not in g8, g8
        assert unpack_pow2(19) == 2 * 16 + 3
        assert unpack_pow2(-19) == (-3) * 16 + 5

        drive(escaping_pair, [(47, 9), (100, 7)])
        ge = graph_of(escaping_pair)
        assert 'IntBinary floordiv' in ge and 'IntBinary mod' in ge and 'BuildTuple' in ge, ge
        assert 'CallC' not in ge, ge
        assert escaping_pair(47, 9) == (5, 2)

        drive(index_only, [(47, 9), (100, 7)])
        gi = graph_of(index_only)
        assert 'CallC' not in gi and 'BuildTuple' not in gi, gi
        assert index_only(47, 9) == 5 + 2 * 3

        drive(const_neg_div, [(47,), (-47,)])
        assert const_neg_div(47) == divmod(47, -9)
        assert const_neg_div(-47) == divmod(-47, -9)

        drive(owned_operands, [([10, 20, 30], 7), ([1, 2, 3], 2)])
        go = graph_of(owned_operands)
        assert 'CallC' not in go and 'BuildTuple' not in go, go
        assert owned_operands([10, 20, 30, -5], 7) == sum(sum(divmod(x, 7)) for x in [10, 20, 30, -5])

    check(
        unpack_dyn,
        [(47, 9), (100, 7)],
        [
            (0, 9),
            (-1, 9),
            (-9, 9),
            (-10, 9),
            (10, -3),
            (-10, -3),
            (10, 0),
            (-(1 << 59), 9),
            ((1 << 59) - 1, 9),
            (-(1 << 59), -1),
            (1 << 70, 9),
            (-(1 << 70), 9),
            (7.5, 2.0),
            (True, 2),
        ],
    )
    check(
        escaping_pair,
        [(47, 9), (100, 7)],
        [
            (-1, 9),
            (10, -3),
            (10, 0),
            (1 << 70, 1 << 20),
            (7.5, 2.0),
            (CustomDivmod(), 3),
        ],
    )
    check(
        unpack_const9,
        [(0,), (47,)],
        [(-1,), (-9,), (-10,), (1 << 70,), (7.5,)],
    )
    check(
        unpack_pow2,
        [(19,), (-19,)],
        [(0,), (-1,), (-8,), (-(1 << 59),), (1 << 70,)],
    )
    check(
        index_only,
        [(47, 9), (100, 7)],
        [(-1, 9), (10, -3), (10, 0), (1 << 70, 9)],
    )


def test_frozenset_binops_gc_track_non_tuple_tracked_keys() -> None:
    """
    Regression test: `set_add_owned_kh` (`paal/llpy/lib/sets.py`) previously only called `PyObject_GC_Track` on a
    freshly allocated untracked `frozenset` when inserting a tracked `tuple`, skipping other GC-tracked pure keys
    such as user class instances (`is_identity_key`) or tracked `int` subclasses. Resulting `frozenset`s from
    `|`, `&`, `-`, `^` stayed untracked so reference cycles through them leaked forever.
    """

    import gc  # noqa: PLC0415
    import weakref  # noqa: PLC0415

    class _CycleNode:
        def __init__(self) -> None:
            self.ref: ta.Any = None

    class _TrackedInt(int):
        pass

    def fs_or(a, b):
        r = None
        for _ in range(3):
            r = a | b
        return r

    def fs_and(a, b):
        r = None
        for _ in range(3):
            r = a & b
        return r

    def fs_sub(a, b):
        r = None
        for _ in range(3):
            r = a - b
        return r

    def fs_xor(a, b):
        r = None
        for _ in range(3):
            r = a ^ b
        return r

    with hir_session():
        n0 = _CycleNode()
        drive(fs_or, [(frozenset({1, 2}), frozenset({n0}))])
        drive(fs_and, [(frozenset({n0, 1}), frozenset({n0, 2}))])
        drive(fs_sub, [(frozenset({n0, 1}), frozenset({1}))])
        drive(fs_xor, [(frozenset({n0, 1}), frozenset({1, 2}))])

        for op_fn, mk_pair in (
                (fs_or, lambda node: (frozenset(range(24)), frozenset({node}))),
                (fs_and, lambda node: (frozenset({node, 1, 2}), frozenset({node, 2, 3}))),
                (fs_sub, lambda node: (frozenset({node, 1, 2}), frozenset({1}))),
                (fs_xor, lambda node: (frozenset({node, 1}), frozenset({1, 2}))),
        ):
            node = _CycleNode()
            a, b = mk_pair(node)
            res = op_fn(a, b)
            assert type(res) is frozenset
            assert node in res
            assert gc.is_tracked(res), f'{op_fn.__name__} returned untracked frozenset containing _CycleNode'
            node.ref = res
            wr = weakref.ref(node)
            del node, a, b, res
            gc.collect()
            assert wr() is None, f'{op_fn.__name__} leaked reference cycle via untracked frozenset'

        # Tracked `int` subclass (`is_plain_int_key`) and pure atomic frozensets (must remain untracked).
        ti = _TrackedInt(77)
        res_ti = fs_and(frozenset({ti, 1}), frozenset({ti, 2}))
        assert type(res_ti) is frozenset and ti in res_ti and gc.is_tracked(res_ti)

        res_atom = fs_and(frozenset({1, 2, 3}), frozenset({2, 3, 4}))
        assert res_atom == frozenset({2, 3}) and not gc.is_tracked(res_atom)
