# ruff: noqa: S101
# @paal-precheck-allow-any-unicode
"""
The forms over plain data (paal.rote.uops: compare, tobool, subscr, contains, unpack, and arith's str and
BINARY_OP_EXTEND forms) - each against the interpreter: on what it was specialized for, then on what its guards must
turn away or what takes its error path. And what they do to reference counts.
"""
import collections
import sys
import typing as ta

from ...testing import native_backend
from ...testing import wait_jit_idle
from ..testing import check
from ..testing import compiled
from ..testing import forms_compiled
from ..testing import outcome
from ..testing import rote_session
from ..testing import warm


Args: ta.TypeAlias = ta.Sequence[ta.Any]


def _fresh(src: str, name: str = 'f') -> ta.Any:
    ns: dict = {'__builtins__': __builtins__}
    exec(compile(src, f'<rote-{name}>', 'exec'), ns)  # noqa: S102
    return ns[name]


class MyInt(int):
    pass


class MyFloat(float):
    pass


class MyStr(str):
    __slots__ = ()


class MyList(list):
    pass


class MyTuple(tuple):
    __slots__ = ()


class MyDict(dict):
    def __missing__(self, key: ta.Any) -> ta.Any:
        return ('missing', key)


class MySet(set):
    pass


class Plain:
    pass


class Falsy:
    def __bool__(self) -> bool:
        return False


class Empty:
    def __len__(self) -> int:
        return 0


class BadBool:
    def __bool__(self) -> bool:
        raise RuntimeError('no truth')


class Iter:
    def __init__(self, items: ta.Iterable[ta.Any]) -> None:
        self.items = list(items)

    def __iter__(self) -> ta.Iterator[ta.Any]:
        return iter(self.items)


class Index:
    def __init__(self, i: int) -> None:
        self.i = i

    def __index__(self) -> int:
        return self.i


class BadHash:
    def __hash__(self) -> int:
        raise RuntimeError('no hash')


class BadEq:
    def __hash__(self) -> int:
        return 1

    def __eq__(self, other: object) -> bool:
        raise RuntimeError('no eq')


class Same:
    """Equal to anything that hashes as 1 does."""

    def __hash__(self) -> int:
        return hash(1)

    def __eq__(self, other: object) -> bool:
        return True


Point = collections.namedtuple('Point', 'x y')  # noqa: PYI024


BIG = 10 ** 30
NAN = float('nan')
INF = float('inf')


##
# COMPARE_OP


_COMPARE = 'def f(a, b):\n    return a < b, a <= b, a == b, a != b, a > b, a >= b\n'

# (the comparison as a branch's condition: the oparg's convert-to-bool bit)
_BRANCH = (
    'def f(a, b):\n'
    '    r = 0\n'
    '    if a < b: r += 1\n'
    '    if a <= b: r += 2\n'
    '    if a == b: r += 4\n'
    '    if a != b: r += 8\n'
    '    if a > b: r += 16\n'
    '    if a >= b: r += 32\n'
    '    return r\n'
)

_NOT_INTS: ta.Sequence[Args] = [
    (BIG, 1), (1, BIG), (BIG, BIG), (-BIG, BIG), (2 ** 30, 2 ** 30 - 1), (-(2 ** 30), 2 ** 30),
    (True, 1), (0, False), (True, False), (MyInt(3), 3), (3, MyInt(4)),
    (1.5, 2), (1, 2.5), ('a', 'b'), (None, 1), (1, None), ([1], [2]), (1, 'a'),
]


def test_compare_ints() -> None:
    if not native_backend():
        return
    ints = [(1, 2), (2, 1), (3, 3), (0, 0), (-5, 5), (5, -5), (-7, -7), (-1, 0), (2 ** 30 - 1, -(2 ** 30 - 1)),
            (1000, 999), (-(2 ** 30 - 1), -(2 ** 30 - 2))]
    check(_fresh(_COMPARE), ints, expect_forms={'COMPARE_OP_INT'}, then=_NOT_INTS)
    check(_fresh(_BRANCH), ints, expect_forms={'COMPARE_OP_INT'}, then=_NOT_INTS)


def test_compare_floats() -> None:
    if not native_backend():
        return
    floats = [(1.5, 2.5), (2.5, 1.5), (3.25, 3.25), (0.0, -0.0), (-0.0, 0.0), (INF, 1e308), (-INF, INF), (INF, INF),
              (NAN, 1.0), (1.0, NAN), (NAN, NAN), (NAN, INF), (5e-324, 0.0)]
    others = [(1, 2), (1.5, 2), (1, 2.5), (MyFloat(1.5), 1.5), (1.5, MyFloat(2.5)), (NAN, 1), ('a', 1.5),
              (1.5, None), (BIG, 1.5), (True, 1.0)]
    check(_fresh(_COMPARE), floats, expect_forms={'COMPARE_OP_FLOAT'}, then=others)
    check(_fresh(_BRANCH), floats, expect_forms={'COMPARE_OP_FLOAT'}, then=others)


def test_compare_strs() -> None:
    if not native_backend():
        return
    eq = 'def f(a, b):\n    return a == b, a != b\n'
    branch = 'def f(a, b):\n    r = 0\n    if a == b: r += 1\n    if a != b: r += 2\n    return r\n'
    same = ''.join(['sa', 'me'])
    strs = [('a', 'a'), ('a', 'b'), ('', ''), ('', 'a'), (same, same), (same, ''.join(['sam', 'e'])),
            ('caf\xe9', 'caf\xe9'), ('caf\xe9', 'cafe'), ('\u4e2d\u6587', '\u4e2d\u6587'), ('\U0001f600', '\u4e2d'),
            ('a' * 100, 'a' * 99 + 'b')]
    others = [(MyStr('a'), 'a'), ('a', MyStr('a')), ('a', b'a'), ('a', None), (None, 'a'), (1, 1), ('1', 1),
              (1.5, 1.5), (['a'], ['a'])]
    check(_fresh(eq), strs, expect_forms={'COMPARE_OP_STR'}, then=others)
    check(_fresh(branch), strs, expect_forms={'COMPARE_OP_STR'}, then=others)
    # the orderings of two strs are not specialized: the generic comparison, whatever the bytecode says
    check(_fresh(_COMPARE), strs, then=others)


##
# TO_BOOL


_TRUTH = 'def f(x):\n    return (1 if x else 2), not x\n'
_WHILE = 'def f(x):\n    n = 0\n    while x:\n        n += 1\n        x = x[1:] if n < 3 else type(x)()\n    return n\n'

_TRUTHS: ta.Sequence[Args] = [
    (True,), (False,), (0,), (1,), (-1,), (BIG,), (-BIG,), (MyInt(0),), (MyInt(2),), (None,), ('',), ('a',),
    ('\u4e2d',), (MyStr(''),), (MyStr('a'),), ([],), ([0],), (MyList(),), (MyList([1]),), ((),), ((0,),), ({},),
    ({1: 2},), (0.0,), (1.5,), (NAN,), (Plain(),), (Falsy(),), (Empty(),), (BadBool(),), (b'',), (range(0),),
]


def test_to_bool() -> None:
    if not native_backend():
        return
    cases: list[tuple[str, list[Args]]] = [
        ('TO_BOOL_BOOL', [(True,), (False,)]),
        ('TO_BOOL_INT', [(0,), (1,), (-1,), (7,), (BIG,), (-BIG,), (2 ** 30,)]),
        ('TO_BOOL_LIST', [([],), ([0],), ([[], []],), ([None] * 50,)]),
        ('TO_BOOL_NONE', [(None,)]),
        ('TO_BOOL_STR', [('',), ('a',), ('\u4e2d',), ('\x00',), (''.join(['x', 'y']),), (''.join([]),)]),
        ('TO_BOOL_ALWAYS_TRUE', [(Plain(),), (Plain(),)]),
    ]
    for form, argsets in cases:
        check(_fresh(_TRUTH), argsets, expect_forms={form}, then=_TRUTHS)


def test_to_bool_as_a_loop_condition() -> None:
    if not native_backend():
        return
    check(_fresh(_WHILE), [([1, 2, 3, 4],), ([],), ([0],)], expect_forms={'TO_BOOL_LIST'},
          then=[('abcd',), ('',), ((1, 2),), (MyList([1, 2]),)])
    check(_fresh(_WHILE), [('abcd',), ('',), ('\u4e2d\u6587',)], expect_forms={'TO_BOOL_STR'},
          then=[([1, 2, 3, 4],), ((),), (b'ab',)])


def test_to_bool_follows_the_type() -> None:
    if not native_backend():
        return
    # TO_BOOL_ALWAYS_TRUE holds the version of a type that says nothing about truth: a __bool__ given to the class
    # afterwards changes the version, and the guard turns its instances away

    class Late:
        pass

    f = _fresh(_TRUTH)
    o = Late()
    warm(f, [(o,)])
    with rote_session():
        md = compiled(f, (o,))
        assert 'TO_BOOL_ALWAYS_TRUE' in forms_compiled(md), md['sites']
        for _ in range(20):
            assert f(o) == (1, False)
        Late.__bool__ = lambda self: False  # type: ignore[attr-defined]
        for _ in range(200):
            assert f(o) == (2, True)
            assert f(Late()) == (2, True)
        del Late.__bool__  # type: ignore[attr-defined]
        Late.__len__ = lambda self: 0  # type: ignore[attr-defined]
        for _ in range(200):
            assert f(o) == (2, True)
        del Late.__len__  # type: ignore[attr-defined]
        for _ in range(200):
            assert f(o) == (1, False)


##
# subscripts


_SUBSCR = 'def f(c, i):\n    return c[i]\n'


def test_subscr_list_int() -> None:
    if not native_backend():
        return
    xs = [10, 'b', None, [1, 2], BIG, 2.5]
    check(_fresh(_SUBSCR), [(xs, 0), (xs, 1), (xs, 5), ([7], 0), (xs, 3)], expect_forms={'BINARY_OP_SUBSCR_LIST_INT'},
          then=[(xs, -1), (xs, -6), (xs, 6), (xs, -7), (xs, BIG), (xs, -BIG), (xs, 2 ** 30), ([], 0), (xs, True),
                (xs, False), (xs, MyInt(1)), (xs, Index(2)), (xs, 1.0), (xs, 'a'), (xs, None), (xs, slice(1, 3)),
                (MyList(xs), 1), (tuple(xs), 1), ('abc', 1), ({1: 2}, 1), (None, 0), (range(5), 2)])


def test_subscr_tuple_int() -> None:
    if not native_backend():
        return
    t = (10, 'b', None, [1, 2], BIG, 2.5)
    check(_fresh(_SUBSCR), [(t, 0), (t, 1), (t, 5), ((7,), 0), (t, 3)], expect_forms={'BINARY_OP_SUBSCR_TUPLE_INT'},
          then=[(t, -1), (t, -6), (t, 6), (t, -7), (t, BIG), (t, 2 ** 30), ((), 0), (t, True), (t, MyInt(1)),
                (t, Index(2)), (t, 1.0), (t, slice(1, 3)), (MyTuple(t), 1), (Point(1, 2), 1), (list(t), 1),
                ('abc', 1), ({1: 2}, 1)])


def test_subscr_str_int() -> None:
    if not native_backend():
        return
    s = ''.join(['he', 'llo'])
    check(_fresh(_SUBSCR), [(s, 0), (s, 4), ('a', 0), ('\x7f', 0), ('\x00', 0)],
          expect_forms={'BINARY_OP_SUBSCR_STR_INT'},
          then=[('a\u4e2d', 0), ('a\U0001f600z', 2), ('caf\xe9', 3), ('\x80', 0), ('\xff', 0), ('a\u4e2d', 1),
                ('a\U0001f600z', 1), (s, 5), (s, -1), (s, -5), (s, -6), ('', 0), (s, BIG), (s, True), (s, MyInt(1)),
                (s, Index(1)), (s, slice(1, 3)), (MyStr(s), 1), (b'abc', 1), ([1, 2], 1), ((1, 2), 1)])
    check(_fresh(_SUBSCR), [('a\u4e2d', 0), ('a\U0001f600z', 2), (s, 0)],
          expect_forms={'BINARY_OP_SUBSCR_USTR_INT'},
          then=[('caf\xe9', 3), ('\x80', 0), ('\xff', 0), ('a\u4e2d', 1), ('a\U0001f600z', 1), (s, 5), (s, -1),
                ('', 0), (s, BIG), (s, True), (MyStr(s), 1), (b'abc', 1), ([1, 2], 1)])


def test_subscr_list_slice() -> None:
    if not native_backend():
        return
    xs = [10, 'b', None, [1, 2], BIG, 2.5]
    check(_fresh(_SUBSCR),
          [(xs, slice(1, 3)), (xs, slice(None)), (xs, slice(None, None, -1)), (xs, slice(-2, None)),
           (xs, slice(0, 100, 2)), ([], slice(1, 2)), (xs, slice(Index(1), Index(4)))],
          expect_forms={'BINARY_OP_SUBSCR_LIST_SLICE'},
          then=[(xs, slice(None, None, 0)), (xs, slice('a', 2)), (xs, slice(1.5)), (xs, slice(BIG, -BIG, -1)),
                (xs, 1), (xs, (1, 2)), (MyList(xs), slice(1, 3)), (tuple(xs), slice(1, 3)), ('abc', slice(1, 3))])
    # a slice with a step, built in place; one written out whole is a constant of the function
    check(_fresh('def f(c, a, b):\n    return c[a:b:2], c[::-1], c[1:3]\n'), [(xs, 0, 5), (xs, None, None)],
          expect_forms={'BINARY_OP_SUBSCR_LIST_SLICE'}, then=[(xs, 'a', 2), ('hello', 0, 4), (tuple(xs), 1, 4)])


def test_subscr_dict() -> None:
    if not native_backend():
        return
    key = (1, 'two')
    d = {'a': 1, 'b': [2], 3: 'three', key: 4.5, None: 0, 2.0: 'two', BIG: 'big', True: 'one'}
    check(_fresh(_SUBSCR), [(d, 'a'), (d, 'b'), (d, 3), (d, (1, 'two')), (d, None), (d, 2), (d, BIG), (d, 1.0)],
          expect_forms={'BINARY_OP_SUBSCR_DICT'},
          then=[(d, 'missing'), (d, 4), (d, (1, 'three')), ({}, 'a'), (d, [1]), (d, {}), (d, BadHash()),
                ({BadEq(): 2}, BadEq()), (d, Same()), (MyDict(d), 'a'), (MyDict(d), 'missing'),
                (collections.defaultdict(list, d), 'missing'), (collections.OrderedDict(d), 'a'),
                ([1, 2], 0), ('abc', 0), (None, 'a')])


def test_subscr_in_a_loop() -> None:
    if not native_backend():
        return
    src = (
        'def f(xs, t, d, keys):\n'
        '    total = 0\n'
        '    for i in range(len(xs)):\n'
        '        total += xs[i] * t[i % 3] + d[keys[i % 4]]\n'
        '    return total\n'
    )
    xs = list(range(200))
    d = {'a': 1, 'b': 2, 'c': 3, 'd': 4}
    check(_fresh(src), [(xs, (1, 2, 3), d, ['a', 'b', 'c', 'd'])],
          expect_forms={'BINARY_OP_SUBSCR_LIST_INT', 'BINARY_OP_SUBSCR_TUPLE_INT', 'BINARY_OP_SUBSCR_DICT'},
          then=[(xs, (1, 2), d, ['a', 'b', 'c', 'd']), (xs, (1, 2, 3), d, ['a', 'b', 'c', 'e']),
                (xs, [1.5, 2, 3], d, ('a', 'b', 'c', 'd')), ([], (), {}, [])])


##
# STORE_SUBSCR


# (the store into a copy of the argument: every call finds the container as the first one did)
_STORE = 'import copy\n\ndef f(c, k, v):\n    c = copy.copy(c)\n    c[k] = v\n    return c\n'


def test_store_subscr_list_int() -> None:
    if not native_backend():
        return
    xs = [1, 2, 3, 4]
    check(_fresh(_STORE), [(xs, 0, 'a'), (xs, 3, None), (xs, 1, [5]), (xs, 2, BIG)],
          expect_forms={'STORE_SUBSCR_LIST_INT'},
          then=[(xs, -1, 'z'), (xs, -4, 'y'), (xs, 4, 'x'), (xs, -5, 'x'), (xs, BIG, 'x'), (xs, 2 ** 30, 'x'),
                ([], 0, 'x'), (xs, True, 'w'), (xs, MyInt(2), 'v'), (xs, Index(0), 'u'), (xs, 1.0, 'x'),
                (xs, slice(0, 1), ['s']), (MyList([1, 2]), 1, 't'), ({}, 1, 'r'), ((1, 2), 0, 'x'), ('ab', 0, 'x'),
                (None, 0, 'x')])


def test_store_subscr_dict() -> None:
    if not native_backend():
        return
    d: dict = {'a': 1, 1: 'one'}
    check(_fresh(_STORE), [(d, 'a', 2), (d, 'b', [3]), (d, 3, None), (d, (1, 2), BIG), (d, None, 'n'), (d, 1, 2)],
          expect_forms={'STORE_SUBSCR_DICT'},
          then=[(d, [1], 'x'), (d, {}, 'x'), (d, BadHash(), 'x'), ({BadEq(): 2}, BadEq(), 'x'),
                (d, 1.0, 'float'), (d, True, 'bool'), (MyDict(), 'k', 'v'), (collections.OrderedDict(), 'k', 'v'),
                ([1, 2], 0, 'x'), ([1, 2], 5, 'x'), ((1, 2), 0, 'x'), (None, 'k', 'v')])


def test_stores_in_a_loop() -> None:
    if not native_backend():
        return
    src = (
        'def f(n, keys):\n'
        '    xs = [0] * n\n'
        '    d = {}\n'
        '    for i in range(n):\n'
        '        xs[i] = i * 2\n'
        '        d[keys[i % len(keys)]] = xs[i]\n'
        '        xs[i // 2] = d\n'
        '    return xs, d\n'
    )
    check(_fresh(src), [(50, ['a', 'b', 'c']), (7, [1, 2.5, None, (1, 2)])],
          expect_forms={'STORE_SUBSCR_LIST_INT', 'STORE_SUBSCR_DICT'},
          then=[(5, [[1]]), (0, []), (3, [])])


##
# CONTAINS_OP


_CONTAINS = 'def f(k, c):\n    return k in c, k not in c, (1 if k in c else 2), (1 if k not in c else 2)\n'


def test_contains_dict() -> None:
    if not native_backend():
        return
    d = {'a': 1, 3: 'three', (1, 2): 4.5, None: 0, BIG: 'big'}
    check(_fresh(_CONTAINS), [('a', d), ('z', d), (3, d), (3.0, d), ((1, 2), d), (None, d), (BIG, d), ('a', {})],
          expect_forms={'CONTAINS_OP_DICT'},
          then=[([1], d), ({}, d), (BadHash(), d), (BadEq(), {BadEq(): 2}), (Same(), {1: 1}),
                ('a', MyDict(d)), ('z', MyDict(d)), ('a', collections.OrderedDict(d)), ('a', d.keys()),
                ('a', ['a']), ('a', 'abc'), ('a', ('b',)), ('a', {'a'}), ('a', None), (1, 5)])


def test_contains_set() -> None:
    if not native_backend():
        return
    st = {'a', 3, (1, 2), None, BIG, frozenset({7})}
    fs = frozenset(st)
    check(_fresh(_CONTAINS), [('a', st), ('z', st), (3, st), (3.0, fs), ((1, 2), fs), (None, st), (BIG, fs),
                              ('a', set()), ('a', frozenset()), (frozenset({7}), st)],
          expect_forms={'CONTAINS_OP_SET'},
          then=[([1], st), ({}, fs), ({7}, st), ({8}, st), (BadHash(), st), (BadEq(), {BadEq()}),
                (Same(), {1}), ('a', MySet(st)), ('a', {'a': 1}), ('a', ['a']), ('a', 'abc'), ('a', None)])


##
# UNPACK_SEQUENCE


def test_unpack_two_tuple() -> None:
    if not native_backend():
        return
    src = 'def f(t):\n    a, b = t\n    return b, a\n'
    check(_fresh(src), [((1, 2),), (('a', None),), (([], {}),), ((BIG, 2.5),)],
          expect_forms={'UNPACK_SEQUENCE_TWO_TUPLE'},
          then=[((1, 2, 3),), ((1,),), ((),), ([1, 2],), ([1],), ('ab',), ('abc',), (Point(1, 2),),
                (MyTuple((1, 2)),), ({1: 2, 3: 4},), (Iter([1, 2]),), (Iter([1, 2, 3]),), (None,), (5,)])
    loop = 'def f(d):\n    t = 0\n    for k, v in d.items():\n        t += k * v\n    return t\n'
    check(_fresh(loop), [({i: i + 1 for i in range(50)},), ({},)], expect_forms={'UNPACK_SEQUENCE_TWO_TUPLE'},
          then=[({1: 1.5, 2: 'a'},)])


def test_unpack_tuple() -> None:
    if not native_backend():
        return
    for n in (0, 1, 3, 4, 9, 12):
        names = ', '.join(f'v{i}' for i in range(n))
        target = f'({names},)' if n == 1 else (names or '()')
        src = f'def f(t):\n    {target} = t\n    return [{names}][::-1]\n'
        t = tuple([i, str(i)] for i in range(n))
        check(_fresh(src), [(t,), (tuple(range(n)),)], expect_forms={'UNPACK_SEQUENCE_TUPLE'},
              then=[((*t, 1),), (t[1:],), ((),) if n else ((1,),), (list(t),), (MyTuple(t),), (Iter(t),), (None,),
                    ('x' * n,)])


def test_unpack_list() -> None:
    if not native_backend():
        return
    for n in (0, 1, 2, 3, 9, 12):
        names = ', '.join(f'v{i}' for i in range(n))
        target = f'[{names}]'
        src = f'def f(t):\n    {target} = t\n    return [{names}][::-1]\n'
        xs = [[i, str(i)] for i in range(n)]
        check(_fresh(src), [(xs,), (list(range(n)),)], expect_forms={'UNPACK_SEQUENCE_LIST'},
              then=[([*xs, 1],), (xs[1:],), ([],) if n else ([1],), (tuple(xs),), (MyList(xs),), (Iter(xs),),
                    (None,), ('x' * n,)])


##
# str concatenation, BINARY_OP_EXTEND


def test_add_unicode() -> None:
    if not native_backend():
        return
    check(_fresh('def f(a, b):\n    return a + b, b + a + a\n'),
          [('a', 'b'), ('', ''), ('', 'x'), ('caf\xe9', '\u4e2d'), ('a' * 50, '\U0001f600')],
          expect_forms={'BINARY_OP_ADD_UNICODE'},
          then=[('a', 1), (1, 'a'), ('a', None), (MyStr('a'), 'b'), ('a', MyStr('b')), ('a', b'b'), (1, 2),
                ([1], [2]), (1.5, 2.5)])


def test_inplace_add_unicode() -> None:
    if not native_backend():
        return
    join = 'def f(parts):\n    s = ""\n    for p in parts:\n        s += p\n    return s\n'
    check(_fresh(join), [(['a', 'b', 'c'] * 20,), ([],), (['', 'x', ''],), (['caf\xe9', '\u4e2d', '\U0001f600'],)],
          expect_forms={'BINARY_OP_INPLACE_ADD_UNICODE'},
          then=[(['a', 1],), (['a', None, 'b'],), ([MyStr('a'), 'b'],), (['a', MyStr('b'), 'c'],), ([1, 2],),
                ([[1], [2]],), (('a', 'b'),), ('abc',)])
    plus = 'def f(parts):\n    s = "<"\n    for p in parts:\n        s = s + p\n    return s\n'
    check(_fresh(plus), [(['a', 'b', 'c'] * 20,), ([],)], expect_forms={'BINARY_OP_INPLACE_ADD_UNICODE'},
          then=[(['a', 1],), ([b'a'],)])
    # the str appended to itself: both operands the local's own value
    double = 'def f(a, n):\n    s = a + "."\n    for _ in range(n):\n        s += s\n    return s\n'
    check(_fresh(double), [('ab', 3), ('', 4), ('中', 5)], expect_forms={'BINARY_OP_INPLACE_ADD_UNICODE'},
          then=[('x', 0), (MyStr('q'), 2)])


def test_inplace_add_unicode_leaves_other_references_alone() -> None:
    if not native_backend():
        return
    # the str is extended where it is only when the local holds the one reference to it: another name for it, a
    # container's, the caller's - each must go on seeing the str it had
    src = (
        'def f(a, parts, keep):\n'
        '    s = a\n'
        '    t = s\n'
        '    for p in parts:\n'
        '        s += p\n'
        '        keep.append(s)\n'
        '        s += p\n'
        '    return s, t, a\n'
    )
    f = _fresh(src)
    a = ''.join(['st', 'art'])
    parts = [''.join(['-', str(i)]) for i in range(30)]

    def run() -> tuple[ta.Any, ...]:
        keep: list[str] = []
        return (*f(a, parts, keep), keep)

    warm(lambda: run(), [()])
    want = run()
    with rote_session():
        md = compiled(f, (a, parts, []))
        assert 'BINARY_OP_INPLACE_ADD_UNICODE' in forms_compiled(md), md['sites']
        for _ in range(50):
            assert run() == want
    assert a == 'start'


def test_binary_op_extend() -> None:
    if not native_backend():
        return
    bits = 'def f(a, b):\n    c = a\n    c |= b\n    c &= a | 1\n    c ^= 5\n    return a | b, a & b, a ^ b, c\n'
    check(_fresh(bits), [(5, 3), (0, 0), (-1, 7), (-8, -3), (2 ** 30 - 1, 1), (255, -256)],
          expect_forms={'BINARY_OP_EXTEND'},
          then=[(BIG, 1), (1, BIG), (-BIG, BIG), (True, 2), (True, False), (MyInt(5), 3), ({1}, {2}), (1.5, 2),
                (None, 1)])
    mixed = 'def f(x, n):\n    return x + n, x - n, x * n, x / n, n + x, n - x, n * x, n / x\n'
    check(_fresh(mixed), [(1.5, 2), (-2.25, 3), (1e308, 10), (0.5, -7), (INF, 1)],
          expect_forms={'BINARY_OP_EXTEND'},
          then=[(1.5, 0), (0.0, 3), (-0.0, 3), (NAN, 2), (1.5, BIG), (1.5, True), (MyFloat(1.5), 2), (1.5, MyInt(2)),
                (2, 1.5), (1.5, 2.5), ('a', 2), (1.5, None)])


##
# with more on the stack, and with handlers


def test_errors_are_caught_where_ceval_would_catch_them() -> None:
    if not native_backend():
        return
    # each form's error leaves from inside an expression - values below it on the stack, which the handler's entry
    # must release - to a handler of the function's own
    src = (
        'def f(c, k, v):\n'
        '    out = []\n'
        '    try:\n'
        '        out.append([k, c, (v, c[k])])\n'
        '    except (KeyError, IndexError, TypeError, ValueError, RuntimeError) as e:\n'
        '        out.append((type(e).__name__, str(e)))\n'
        '    try:\n'
        '        out.append([v, (k in c, k not in c)])\n'
        '    except (TypeError, RuntimeError) as e:\n'
        '        out.append((type(e).__name__, str(e)))\n'
        '    try:\n'
        '        t = type(c)(c)\n'
        '        t[k] = v\n'
        '        out.append(t)\n'
        '    except (KeyError, IndexError, TypeError, ValueError, RuntimeError) as e:\n'
        '        out.append((type(e).__name__, str(e)))\n'
        '    try:\n'
        '        a, b = [v, k], (k, v)\n'
        '        out.append([a, b, a + b if v else b + a])\n'
        '    except TypeError as e:\n'
        '        out.append((type(e).__name__, str(e)))\n'
        '    return out\n'
    )
    d = {'a': 1, 2: 'two', (3,): [3]}
    xs = [1, 'b', None]
    check(_fresh(src), [(d, 'a', 5), (d, 2, None), (d, (3,), 'x')],
          expect_forms={'BINARY_OP_SUBSCR_DICT', 'CONTAINS_OP_DICT', 'STORE_SUBSCR_DICT'},
          then=[(d, 'missing', 0), (d, [1], 1), (d, BadHash(), 1), ({BadEq(): 1}, BadEq(), 1), (xs, 1, 'v'),
                (xs, 9, 'v'), (xs, 'a', 'v'), ((1, 2), 0, 'v'), ({1, 2}, 1, 'v'), (None, 1, 1)])
    check(_fresh(src), [(xs, 0, 5), (xs, 2, None), (xs, 1, 'x')],
          expect_forms={'BINARY_OP_SUBSCR_LIST_INT', 'STORE_SUBSCR_LIST_INT'},
          then=[(xs, 3, 0), (xs, -4, 1), (xs, 'a', 1), (xs, BIG, 1), (xs, slice(0, 2), [7]),
                (xs, slice(None, None, 0), [7]), (d, 'a', 1), (d, 'zz', 1), ((1, 2), 5, 'v'), ('abc', 1, 'v')])
    st = {1, 'a', (3,)}
    check(_fresh(src), [(st, 'a', 5), (st, 9, None)], expect_forms={'CONTAINS_OP_SET'},
          then=[(st, [1], 0), (st, {1}, 0), (frozenset(st), BadHash(), 1), ({BadEq()}, BadEq(), 1)])


##
# reference counts


class Thing:
    def __init__(self, n: int) -> None:
        self.n = n

    def __hash__(self) -> int:
        return self.n

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Thing) and other.n == self.n


def _parts(o: ta.Any) -> list[ta.Any]:
    out = [o]
    if isinstance(o, (list, tuple, set, frozenset)):
        out.extend(o)
    elif isinstance(o, dict):
        out.extend(o)
        out.extend(o.values())
    return out


# An argument read from its local is on the stack as a borrowed reference - the frame holds the object - and closing
# one of those does nothing: a close left out, or made twice, would not show. Through `own` every operand is a
# reference of the stack's own, which the instruction must release exactly once.
_OWN = 'def own(x):\n    return x\n\n\n'


def _steady(body: str, hot: ta.Sequence[Args], cold: ta.Sequence[Args], form: str) -> None:
    """
    Under the engine, with a fast path for `form` (the interpreter specialized over `hot`): calls of the function of
    `body` leave every argument - and every item of an argument that is a container - with the reference count it
    had. Over `hot` first, the fast path's own; then with `cold` among them: its misses, its errors.
    """

    params = ', '.join('abc'[:len(hot[0])])
    f = _fresh(f'{_OWN}def f({params}):\n    {body}\n')
    warm(f, hot)
    with rote_session():
        md = compiled(f, hot[0])
        assert form in forms_compiled(md), (form, md['sites'])
        for argsets in (hot, [*hot, *cold]):
            for _ in range(60):
                for args in argsets:
                    outcome(f, args)
            assert wait_jit_idle()
            objs = [p for args in argsets for o in args for p in _parts(o)]
            before = [sys.getrefcount(o) for o in objs]
            for _ in range(200):
                for args in argsets:
                    outcome(f, args)
            after = [sys.getrefcount(o) for o in objs]
            assert before == after, (form, [(repr(o)[:40], x, y) for o, x, y in zip(objs, before, after) if x != y])


def test_reference_counts() -> None:
    if not native_backend():
        return
    t1, t2, t3 = Thing(1), Thing(2), Thing(3)
    big, big2 = int('1' + '0' * 20), int('1' + '0' * 20)
    n1, n2 = int('1000'), int('1001')  # (compact, and not the interpreter's small ints - nor is the index `far`)
    x1, x2 = float('1.5'), float('2.5')
    s1, s2 = ''.join(['ab', 'cd']), ''.join(['ab', 'cd'])
    xs = [t1, t2, t3, big]
    tup = (t1, t2, t3, s1)
    far = int('280')
    many = [t1, t2, t3] * 100
    many_t = tuple(many)
    long = ''.join(['abc'] * 100)
    d = {t1: t2, s1: t3, n1: big}
    st = {t1, s1, n1}
    fs = frozenset(st)
    absent = Thing(99)

    compare = 'return ' + ', '.join(f'own(a) {op} own(b)' for op in ('<', '<=', '==', '!=', '>', '>='))
    equal = 'return own(a) == own(b), own(a) != own(b)'
    truth = 'return (1 if own(a) else 2), not own(a)'
    subscr = 'return own(a)[own(b)]'
    store = 'own(a)[own(b)] = own(c)'
    contains = 'return own(a) in own(b), own(a) not in own(b)'
    two = 'x, y = own(a)\n    return y, x'
    four = 'w, x, y, z = own(a)\n    return z, w'
    inplace = 's = own(a)\n    s += own(b)\n    s += own(b)\n    return s'
    # (the left operand a reference of the stack's own to the str the local holds)
    inplace_own = 's = own(a)\n    s = own(s) + own(b)\n    s = own(s) + own(b)\n    return s'
    bits = 'return own(a) | own(b), own(a) & own(b), own(a) ^ own(b)'
    mixed = 'return own(a) + own(b), own(a) * own(b), own(a) / own(b), own(b) - own(a)'

    cases: list[tuple[str, list[Args], list[Args], str]] = [
        (compare, [(n1, n2), (n2, n1), (n1, n1)], [(big, n1), (n1, big2), (n1, x1), (n1, s1)], 'COMPARE_OP_INT'),
        (compare, [(x1, x2), (x2, x1), (x1, x1)], [(x1, n1), (x1, s1)], 'COMPARE_OP_FLOAT'),
        (equal, [(s1, s2), (s1, 'x'), (s1, s1)], [(s1, n1), (t1, s1)], 'COMPARE_OP_STR'),
        (truth, [(n1,), (big,)], [(t1,), (s1,), (xs,)], 'TO_BOOL_INT'),
        (truth, [(xs,), ([],)], [(tup,), (t1,), (BadBool(),)], 'TO_BOOL_LIST'),
        (truth, [(s1,), ('',)], [(xs,), (n1,)], 'TO_BOOL_STR'),
        (truth, [(t1,), (t2,)], [(xs,), (BadBool(),), (Falsy(),)], 'TO_BOOL_ALWAYS_TRUE'),
        (subscr, [(xs, 0), (xs, 3), (many, far)], [(xs, n1), (xs, -1), (xs, big), (tup, 1), (d, t1)],
         'BINARY_OP_SUBSCR_LIST_INT'),
        (subscr, [(tup, 0), (tup, 3), (many_t, far)], [(tup, n1), (tup, -1), (xs, 1)], 'BINARY_OP_SUBSCR_TUPLE_INT'),
        (subscr, [(s1, 0), (s1, 3), (long, far)], [(s1, n1), (s1, -1), ('caf\xe9', 3), (xs, 1)],
         'BINARY_OP_SUBSCR_STR_INT'),
        (subscr, [(xs, slice(1, 3)), (xs, slice(Index(0), Index(2)))],
         [(xs, slice(t1, t2)), (xs, slice(None, None, 0)), (tup, slice(1, 3))], 'BINARY_OP_SUBSCR_LIST_SLICE'),
        (subscr, [(d, t1), (d, s2), (d, n1)], [(d, absent), (d, xs), (d, BadHash()), (xs, 1)],
         'BINARY_OP_SUBSCR_DICT'),
        (store, [(xs, 0, t1), (xs, 1, t2), (xs, 2, t3), (xs, 3, big), (xs, 0, t3), (xs, 0, t1), (many, far, t3)],
         [(xs, 9, t1), (xs, -3, t2), (xs, big, t1), (tup, 0, t1), (d, t1, t2)], 'STORE_SUBSCR_LIST_INT'),
        (store, [(d, t1, t2), (d, s2, t3), (d, n1, big), (d, t1, t3), (d, t1, t2)],
         [(d, xs, t1), (d, BadHash(), t1), (xs, 0, t1), (tup, 0, t1)], 'STORE_SUBSCR_DICT'),
        (contains, [(t1, d), (absent, d), (s2, d)], [(xs, d), (BadHash(), d), (t1, xs)], 'CONTAINS_OP_DICT'),
        (contains, [(t1, st), (absent, fs), (s2, st)], [(xs, st), (st, st), (BadHash(), fs), (t1, xs)],
         'CONTAINS_OP_SET'),
        (two, [((t1, t2),), ((s1, big),)], [(tup,), ([t1, t2],), (t1,)], 'UNPACK_SEQUENCE_TWO_TUPLE'),
        (four, [(tup,)], [((t1, t2),), (xs,), (t1,)], 'UNPACK_SEQUENCE_TUPLE'),
        (four, [(xs,)], [([t1, t2],), (tup,), (t1,)], 'UNPACK_SEQUENCE_LIST'),
        ('return own(a) + own(b)', [(s1, s2), (s1, '')], [(s1, n1), (xs, xs)], 'BINARY_OP_ADD_UNICODE'),
        (inplace, [(s1, s2), (s1, ''), ('', s1)], [(s1, n1), (tup, tup)], 'BINARY_OP_INPLACE_ADD_UNICODE'),
        (inplace_own, [(s1, s2), (s1, ''), ('', s1)], [(s1, n1), (tup, tup)], 'BINARY_OP_INPLACE_ADD_UNICODE'),
        (bits, [(n1, n2)], [(n1, big), (big, big2), (st, fs)], 'BINARY_OP_EXTEND'),
        (mixed, [(x1, n1), (x2, n2)], [(x1, 0), (x1, big)], 'BINARY_OP_EXTEND'),
    ]
    for body, hot, cold, form in cases:
        _steady(body, hot, cold, form)


##
# an operand the instruction before pushed as a constant: its type is not tested (Host.constant_operand, docs/69)


def test_a_constant_operand_is_not_guarded_and_the_other_still_is() -> None:
    if not native_backend():
        return
    cases: list[tuple[str, list[Args], str, list[Args]]] = [
        # (source, what it was specialized for, the form, what the remaining guard must turn away)
        ('def f(x):\n    return x + 1\n', [(1,), (0,), (-3,), (2 ** 40,)], 'BINARY_OP_ADD_INT',
         [(1.5,), (MyInt(2),), ('a',), (None,), (True,)]),
        ('def f(x):\n    return 3 * x\n', [(1,), (0,), (-3,)], 'BINARY_OP_MULTIPLY_INT',
         [(1.5,), ('ab',), ([1],), (MyInt(2),)]),
        ('def f(x):\n    return x - 2.5\n', [(1.5,), (0.0,), (-3.25,)], 'BINARY_OP_SUBTRACT_FLOAT',
         [(1,), (MyFloat(2.0),), ('a',)]),
        ("def f(x):\n    return x + '!'\n", [('a',), ('',)], 'BINARY_OP_ADD_UNICODE',
         [(1,), (MyStr('b'),), (None,)]),
        ('def f(x):\n    r = 0\n    if x < 100:\n        r = 1\n    return r\n', [(1,), (100,), (1000,)],
         'COMPARE_OP_INT', [(1.5,), (MyInt(2),), ('a',), (2 ** 80,)]),
        ("def f(d):\n    return d['k']\n", [({'k': 1},), ({'k': 2, 'j': 3},)], 'BINARY_OP_SUBSCR_DICT',
         [(MyDict(),), ({},), (['k'],)]),
    ]
    for src, args, form, others in cases:
        check(_fresh(src), args, expect_forms={form}, then=others)


def test_a_constant_operand_is_told_only_from_its_own_block() -> None:
    # the constant is pushed in one arm of a conditional expression: the instruction before the operator, in its
    # block, is not what pushed its operand
    if not native_backend():
        return
    src = 'def f(x, c):\n    return x + (1 if c else 2.5)\n'
    check(_fresh(src), [(1, True), (2, True)], expect_forms={'BINARY_OP_ADD_INT'},
          then=[(1, False), (1.5, False), (1.5, True), ('a', True)])
