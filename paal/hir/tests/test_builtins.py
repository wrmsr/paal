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
        assert 'IntBitop' in gaes and 'Generic BINARY_OP' not in gaes and 'Leaf BINARY_OP' not in gaes, gaes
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
