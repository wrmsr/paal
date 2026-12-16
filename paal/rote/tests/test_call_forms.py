"""
CALL's forms for C callables (paal.rote.uops.call): a builtin function, a method of a builtin type, a builtin type -
each against the interpreter, on what the instruction was specialized for and on what its guards must turn away:
another callable at the same site, a receiver of another type or of a subclass, arguments the C function raises on,
a callee that runs Python.
"""
import _thread
import collections
import collections.abc
import functools
import math
import operator
import signal
import struct
import sys
import threading
import typing as ta

from ... import get_code_state
from ...testing import native_backend
from ...testing import recursion_limit
from ...testing import wait_jit_idle
from ...utils import dataclasses as dc
from ..testing import check
from ..testing import compiled
from ..testing import forms_compiled
from ..testing import outcome
from ..testing import rote_session
from ..testing import warm


def _fresh(src: str, **names: ta.Any) -> ta.Any:
    ns: dict = {'__builtins__': __builtins__, **names}
    exec(compile(src, '<rote-call>', 'exec'), ns)  # noqa: S102
    return ns['f']


G1 = 'def f(g, x):\n    return g(x)\n'
G2 = 'def f(g, x, y):\n    return g(x, y)\n'


class L2(list):
    pass


class L3(list):
    def append(self, item: ta.Any) -> None:
        super().append((item, item))


class D2(dict):
    pass


class S2(str):
    __slots__ = ()


class Plain:
    def __init__(self, x: ta.Any) -> None:
        self.x = x

    def __eq__(self, other: object) -> bool:
        return type(other) is type(self) and other.__dict__ == self.__dict__

    def __hash__(self) -> int:
        return 0

    def __repr__(self) -> str:
        return f'{type(self).__name__}({self.__dict__!r})'

    def twice(self, x: ta.Any) -> ta.Any:
        return x * 2


class Lookalike(Plain):
    """What the methods of builtin types are called on here, with Python methods of the same names."""

    def count(self, y: ta.Any) -> ta.Any:
        return ('count', y)

    def upper(self) -> str:
        return 'UPPER'

    def get(self, y: ta.Any) -> ta.Any:
        return ('get', y)

    def split(self, y: ta.Any) -> ta.Any:
        return ('split', y)

    def append(self, y: ta.Any) -> None:
        self.x = y


class Borrower(Plain):
    """Has builtin types' methods for its own: the descriptors are found on it, and refuse its instances."""

    count = list.count
    append = list.append
    index = list.index
    upper = str.upper
    strip = str.strip
    split = str.split
    join = str.join
    get = dict.get


@dc.dataclass(frozen=True)
class Frozen:
    """Its __init__ stores each field with object.__setattr__ - a slot wrapper, called from Python."""

    x: ta.Any
    y: ta.Any = 0


class Pair(ta.NamedTuple):
    x: ta.Any
    y: ta.Any


class Bare:
    def __eq__(self, other: object) -> bool:
        return type(other) is Bare

    def __hash__(self) -> int:
        return 1

    def __repr__(self) -> str:
        return 'Bare()'


class Called:
    def __call__(self, *args: ta.Any, **kwargs: ta.Any) -> ta.Any:
        return ('called', args, sorted(kwargs.items()))


class Sized:
    def __init__(self, n: ta.Any) -> None:
        self.n = n

    def __len__(self) -> ta.Any:
        if isinstance(self.n, Exception):
            raise self.n
        return self.n


class Worded:
    def __init__(self, s: ta.Any) -> None:
        self.s = s

    def __str__(self) -> ta.Any:
        if isinstance(self.s, Exception):
            raise self.s
        return self.s

    def __abs__(self) -> ta.Any:
        return str(self)

    def __repr__(self) -> ta.Any:
        return str(self)


class Items:
    def __init__(self, items: ta.Sequence[ta.Any], *, fail_at: int = -1) -> None:
        self.items = items
        self.fail_at = fail_at

    def __iter__(self) -> ta.Iterator[ta.Any]:
        for i, item in enumerate(self.items):
            if i == self.fail_at:
                raise KeyError(item)
            yield item


class Ordered:
    """Compared in Python: a sort of these calls back out of the C function."""

    def __init__(self, v: ta.Any) -> None:
        self.v = v

    def __lt__(self, other: ta.Any) -> bool:
        return self.v < other.v

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Ordered) and self.v == other.v

    def __hash__(self) -> int:
        return hash(self.v)

    def __repr__(self) -> str:
        return f'Ordered({self.v!r})'


class Mortal:
    """Says when it dies - which is when the instruction closes it."""

    def __init__(self, log: list) -> None:
        self.log = log

    def __len__(self) -> int:
        return 3

    def __del__(self) -> None:
        self.log.append('died')


class _Even(type):
    def __instancecheck__(cls, obj: ta.Any) -> bool:
        if obj == 'boom':
            raise LookupError(obj)
        return isinstance(obj, int) and not obj % 2


class Even(metaclass=_Even):
    pass


def _bound(obj: ta.Any, **attrs: ta.Any) -> ta.Any:
    for k, v in attrs.items():
        setattr(obj, k, v)
    return obj


def _deopts_over(f: ta.Any, args: ta.Sequence[ta.Any], *, calls: int = 300) -> int:
    """
    The exits `f`'s compiled code takes to the interpreter over `calls` calls, having been specialized for `args`. A
    guard that fails hands the instruction to the head, whose counter runs down - in some fifty misses - to an exit:
    none, over these many calls, says the fast paths are what ran.
    """

    warm(f, [args])
    with rote_session():
        compiled(f, args)
        assert wait_jit_idle()
        before = get_code_state(f)['deopts']
        want = outcome(f, args)
        for _ in range(calls):
            assert outcome(f, args) == want
        return get_code_state(f)['deopts'] - before


##


def test_builtin_o() -> None:
    if not native_backend():
        return
    f = _fresh(G1)
    check(f, [(abs, -3), (abs, 2.5)], expect_forms={'CALL_BUILTIN_O'}, then=[
        (len, [1, 2]),                      # another builtin of one argument: the same fast path
        ([1, 2, 1].count, 1),               # ... and one with a self that is not a module
        (abs, 'a'), (ord, 'ab'), (chr, -1),  # the C function raises
        (lambda x: x * 2, 4),
        (Plain(0).twice, 4),
        (int, '12'),
        (str.upper, 'a'),
        (math.gcd, 4),                      # a builtin of another calling convention
        (max, 3),
        (functools.partial(abs), -1),
        (Called(), 1),
        (any, [0, 1]), (all, iter(())), (repr, 'a'), (callable, 3),
    ])
    g = _fresh('def f(x):\n    return abs(x), ord(x) if isinstance(x, str) else chr(65 + x)\n')
    check(g, [(1,), (-2,)], expect_forms={'CALL_BUILTIN_O'}, then=[('a',), (None,), (10 ** 30,), ('ab',)])


def test_builtin_fast() -> None:
    if not native_backend():
        return
    f = _fresh(G2)
    check(f, [(math.gcd, 4, 6), (math.gcd, 9, 3)], expect_forms={'CALL_BUILTIN_FAST'}, then=[
        (divmod, 7, 2), (getattr, 3, 'real'), (math.pow, 2, 5), (isinstance, 1, int), (operator.add, 'a', 'b'),
        (getattr, 3, 'nope'), (divmod, 1, 0), (math.gcd, 4, 'a'),
        (math.sqrt, 4, 2),                  # a builtin of one argument, given two
        (max, 1, 2),
        (lambda a, b: a - b, 5, 3),
        (int, '11', 2), (dict, 1, 2),
        (Called(), 1, 2),
        (next, iter(()), 'none left'),
    ])
    one = _fresh(G1)
    check(one, [(math.gcd, 4), (math.gcd, -6)], expect_forms={'CALL_BUILTIN_FAST'}, then=[
        (math.pow, 2),                      # too few for the C function: it says so itself
        (math.gcd, 'a'), (math.lcm, 7), (len, 'ab'), (str, 5), (lambda x: x, 1),
    ])
    none = _fresh('def f(g):\n    return g()\n')
    check(none, [(math.gcd,), (math.lcm,)], expect_forms={'CALL_BUILTIN_FAST'}, then=[
        (math.pow,), (dict,), (lambda: 3,), (Called(),), (globals().__len__,),
    ])


def test_builtin_fast_with_keywords() -> None:
    if not native_backend():
        return
    f = _fresh(G2)
    check(f, [(max, 4, 6), (min, 'a', 'b')], expect_forms={'CALL_BUILTIN_FAST_WITH_KEYWORDS'}, then=[
        (round, 2.567, 2), (sum, [1, 2], 10),
        (max, 4, 'a'), (sorted, [1], [2]), (sum, ['a'], 0),
        (math.gcd, 4, 6),
        (lambda a, b: (b, a), 5, 3),
        (int, '7', 8),
    ])
    one = _fresh(G1)
    check(one, [(sorted, [3, 1, 2]), (sum, [1, 2])], expect_forms={'CALL_BUILTIN_FAST_WITH_KEYWORDS'}, then=[
        (min, []), (sorted, [1, 'a']), (sum, ['a']), (max, 3),
        (sorted, [Ordered(3), Ordered(1), Ordered(2)]),  # compared in Python, from inside the C function
        (max, Items([3, 9, 4])), (min, Items([3, 9, 4], fail_at=2)),
        (abs, -1), (tuple, 'ab'), (Called(), 0),
    ])


def test_builtin_class() -> None:
    if not native_backend():
        return
    f = _fresh(G1)
    check(f, [(int, '4'), (int, 9.5), (float, '1.5'), (list, (1, 2))], expect_forms={'CALL_BUILTIN_CLASS'}, then=[
        (dict, [(1, 2)]), (set, 'abc'), (bool, []), (frozenset, 'ab'), (range, 3), (bytes, 3), (str, 5), (type, 3),
        (int, 'a'), (int, None), (float, 'x'), (dict, 3), (list, 3),
        (list, Items('abc')), (list, Items('abc', fail_at=1)),  # the type's constructor runs a Python generator
        (Plain, 1),                         # a class with no vectorcall of its own
        (abs, -1), (lambda x: x, 1), (Called(), 2), (Plain(0).twice, 'ab'),
    ])
    two = _fresh(G2)
    check(two, [(range, 1, 5), (int, 'ff', 16)], expect_forms={'CALL_BUILTIN_CLASS'}, then=[
        (range, 1, 'a'), (int, 'zz', 16), (dict, 1, 2), (str, b'abc', 'ascii'), (complex, 1, 2), (slice, 1, 2),
        (divmod, 7, 2), (lambda a, b: a, 1, 2),
    ])
    none = _fresh('def f(g):\n    return g()\n')
    check(none, [(list,), (dict,)], expect_forms={'CALL_BUILTIN_CLASS'}, then=[(int,), (str,), (lambda: 1,)])
    mapped = _fresh('def f(g, xs):\n    return list(map(g, xs))\n')
    check(mapped, [(abs, [1, -2]), (str, (1, 2))], expect_forms={'CALL_BUILTIN_CLASS'}, then=[
        (lambda x: x + 1, [1, 2]), (lambda x: 1 // x, [1, 0]), (Called(), 'ab'), (abs, 3),
    ])


def test_method_descriptor_o() -> None:
    if not native_backend():
        return
    f = _fresh('def f(x, y):\n    return x.count(y)\n')
    check(f, [([1, 2, 1], 1), ([], 'a')], expect_forms={'CALL_METHOD_DESCRIPTOR_O'}, then=[
        ((1, 2, 1), 1),                     # the same method of another type: its descriptor, its receiver
        ('banana', 'a'),                    # ... of another calling convention
        (L2([1, 1, 2]), 1),                 # a subclass: not the descriptor's own type
        (_bound(Plain(0), count=[1, 2, 1].count), 1),  # a builtin with a self of its own, no receiver below it
        (Lookalike(0), 1),
        (Borrower(0), 1),                   # list.count itself, on what is no list
        (3, 1), ('a', 3),
    ])
    unbound = _fresh('def f(x, y):\n    return list.count(x, y)\n')
    check(unbound, [([1, 1], 1), ([], 2)], expect_forms={'CALL_METHOD_DESCRIPTOR_O'}, then=[
        ((1, 1), 1),                        # not a list: the descriptor refuses it
        (L2([1, 1, 2]), 1), (3, 1),
    ])
    raising = _fresh('def f(x, y):\n    c = set(x)\n    c.remove(y)\n    return c, x.isdisjoint(y if y else ())\n')
    check(raising, [({1, 2}, 1), ({(), 3}, ())], expect_forms={'CALL_METHOD_DESCRIPTOR_O'}, then=[
        ({1, 2}, 5), ({1, 2}, []), ({1, 2}, 2), (frozenset({1}), 1), ([1], 1),
    ])
    joined = _fresh('def f(x, y):\n    return x.join(y)\n')
    check(joined, [(',', ['a', 'b']), ('', 'abc')], expect_forms={'CALL_METHOD_DESCRIPTOR_O'}, then=[
        ('-', Items('abc')), ('-', Items('abc', fail_at=2)), ('-', [1]), (b'-', [b'a', b'b']), (S2('+'), 'ab'),
        (Borrower(0), 'ab'),
    ])
    # a METH_COEXIST method: the specializer picks the form for it, and the form's own guard on the flags then never
    # holds - in ceval as here
    item = _fresh('def f(x, y):\n    return x.__getitem__(y)\n')
    check(item, [([1, 2], 0), ([3], -1)], expect_forms={'CALL_METHOD_DESCRIPTOR_O'}, then=[
        ([1], 5), ({1: 2}, 1), ({}, 1), ('abc', 1),
    ])


def test_method_descriptor_noargs() -> None:
    if not native_backend():
        return
    f = _fresh('def f(x):\n    return x.upper()\n')
    check(f, [('a',), ('bc',)], expect_forms={'CALL_METHOD_DESCRIPTOR_NOARGS'}, then=[
        (b'a',), (S2('q'),), (Lookalike(0),), (_bound(Plain(0), upper='z'.upper),), (Borrower(0),), ([1],), (None,),
    ])
    unbound = _fresh('def f(x):\n    return str.upper(x)\n')
    check(unbound, [('a',), ('bc',)], expect_forms={'CALL_METHOD_DESCRIPTOR_NOARGS'}, then=[(3,), (S2('q'),), (b'a',)])
    raising = _fresh('def f(x):\n    return dict(x).popitem(), x.keys(), x.copy()\n')
    check(raising, [({1: 2},), ({'a': None, 'b': 1},)], expect_forms={'CALL_METHOD_DESCRIPTOR_NOARGS'}, then=[
        ({},), (D2({3: 4}),), ([(1, 2)],),
    ])


def test_method_descriptor_fast() -> None:
    if not native_backend():
        return
    f = _fresh('def f(x, y):\n    return x.get(y)\n')
    check(f, [({1: 2}, 1), ({}, 'a')], expect_forms={'CALL_METHOD_DESCRIPTOR_FAST'}, then=[
        ({}, []), (D2({1: 5}), 1), (Lookalike(0), 1), (_bound(Plain(0), get={7: 8}.get), 7), (Borrower(0), 1), (3, 1),
    ])
    three = _fresh('def f(x, y, z):\n    return x.get(y, z), x.index(y) if z else x.index(y, 1, 3)\n')
    check(three, [({1: 2}, 1, 0), ({3: 4}, 5, None)], then=[({}, 1, 1)])
    index = _fresh('def f(x, y):\n    return x.index(y)\n')
    check(index, [([1, 2], 2), (['a'], 'a')], expect_forms={'CALL_METHOD_DESCRIPTOR_FAST'}, then=[
        ([1], 5), ('abc', 'c'), ((1, 2), 2), ('abc', 'z'), (L2([4, 5]), 5), ('abc', 3), (Borrower(0), 1),
    ])
    none = _fresh('def f(x):\n    return x.strip()\n')
    check(none, [('  a ',), ('b',)], expect_forms={'CALL_METHOD_DESCRIPTOR_FAST'}, then=[
        (b' a ',), (S2(' q '),), (Borrower(0),), (3,),
    ])
    unbound = _fresh('def f(x, y):\n    return str.startswith(x, y), dict.get({x: y}, x)\n')
    check(unbound, [('abc', 'a'), ('abc', 'b')], expect_forms={'CALL_METHOD_DESCRIPTOR_FAST'}, then=[
        (3, 'a'), ('abc', 3), (S2('abc'), 'ab'), ('abc', ('x', 'a')),
    ])


def test_method_descriptor_fast_with_keywords() -> None:
    if not native_backend():
        return
    f = _fresh('def f(x, y):\n    return x.split(y)\n')
    check(f, [('a b', ' '), ('abc', 'b')], expect_forms={'CALL_METHOD_DESCRIPTOR_FAST_WITH_KEYWORDS'}, then=[
        ('a', 3), ('a', ''), (b'a b', b' '), (S2('a b'), ' '), (Lookalike(0), 1), ('a b c', None), (3, 1),
        (Borrower(0), ' '),
    ])
    encode = _fresh('def f(x, y):\n    return x.encode(y), x.split()\n')
    check(encode, [('a b', 'utf-8'), ('', 'ascii')], expect_forms={'CALL_METHOD_DESCRIPTOR_FAST_WITH_KEYWORDS'}, then=[
        ('a', 'bogus'), ('\udcff', 'utf-8'), ('\xe9', 'ascii'), (S2('a b'), 'utf-8'),
    ])
    # a sort whose comparisons are Python's, and one that gives up among them
    sort = _fresh('def f(x):\n    c = list(x)\n    c.sort()\n    return c\n')
    check(sort, [([3, 1, 2],), (['b', 'a'],)], expect_forms={'CALL_METHOD_DESCRIPTOR_FAST_WITH_KEYWORDS'}, then=[
        ([Ordered(3), Ordered(1), Ordered(2)],), ([1, 'a'],), ((2, 1),), ([Ordered(1), 2],),
    ])


def test_len() -> None:
    if not native_backend():
        return
    f = _fresh(G1)
    check(f, [(len, [1]), (len, 'abc'), (len, {})], expect_forms={'CALL_LEN'}, then=[
        (len, Sized(5)),                    # a Python __len__, called from the C function
        (len, Sized(-1)), (len, Sized('x')), (len, Sized(ZeroDivisionError('in __len__'))), (len, Sized(1 << 80)),
        (len, 3), (len, None), (len, range(10 ** 12)), (len, range(10 ** 30)),
        (abs, -2), (lambda x: 7, 0), (str, 1), (Called(), 1),
    ])
    g = _fresh('def f(x):\n    return len(x), len(x) + 1\n')
    check(g, [([1],), ('abc',)], expect_forms={'CALL_LEN'}, then=[(Sized(4),), (3,), (Sized(KeyError(1)),)])
    # the argument is closed after the call - its last reference here - and what that runs is done by the next line
    dying = _fresh('def f(mk):\n    log = []\n    n = len(mk(log))\n    return n, log\n')
    check(dying, [(Mortal,)], expect_forms={'CALL_LEN'}, then=[(lambda log: (1, 2),)])


def test_isinstance() -> None:
    if not native_backend():
        return
    f = _fresh('def f(x, y):\n    return isinstance(x, y)\n')
    check(f, [(1, int), ('a', int), (1.5, float)], expect_forms={'CALL_ISINSTANCE'}, then=[
        (1, (str, int)), (1, (str, bytes)), (1, int | str), (True, int),
        ([], collections.abc.Sized), (3, collections.abc.Sized), (Sized(1), collections.abc.Sized),
        (4, Even), (5, Even), ('boom', Even),  # a Python __instancecheck__, and one that raises
        (1, 3), (1, (int, 3)), (1, ()),
    ])
    g = _fresh(G2)
    check(g, [(isinstance, 1, int), (isinstance, 'a', int)], expect_forms={'CALL_ISINSTANCE'}, then=[
        (issubclass, bool, int), (issubclass, 1, int), (lambda a, b: 5, 1, 2), (divmod, 7, 2), (isinstance, 1, 'a'),
    ])


def test_type_1() -> None:
    if not native_backend():
        return
    f = _fresh(G1)
    check(f, [(type, 1), (type, 'a'), (type, None)], expect_forms={'CALL_TYPE_1'}, then=[
        (type, Plain(1)), (type, type), (type, Even), (type, Sized),
        (str, 5), (len, 'ab'), (lambda x: x, 1), (int, '3'),
    ])
    # the argument's last reference, and its type's: the result is a reference of its own before the argument goes
    dying = _fresh(
        'def f(mk):\n'
        '    log = []\n'
        '    t = type(mk(log))\n'
        '    return t.__name__, t.__mro__[-1] is object, log\n',
    )
    check(dying, [(Mortal,)], expect_forms={'CALL_TYPE_1'}, then=[
        (lambda log: type('Passing', (Mortal,), {})(log),),
        (lambda log: 1.5,),
    ])


def test_str_1_and_tuple_1() -> None:
    if not native_backend():
        return
    f = _fresh(G1)
    check(f, [(str, 1), (str, 'a'), (str, None)], expect_forms={'CALL_STR_1'}, then=[
        (str, Worded('in Python')),         # a Python __str__, called from the C function
        (str, Worded(3)), (str, Worded(LookupError('no word'))), (str, Sized), (str, 1.5), (str, [Worded('x')]),
        (repr, 'a'), (tuple, [1]), (lambda x: x, 1), (abs, Worded('abs')),
    ])
    g = _fresh(G1)
    check(g, [(tuple, [1, 2]), (tuple, 'ab'), (tuple, (1,))], expect_forms={'CALL_TUPLE_1'}, then=[
        (tuple, Items([1, 2, 3])),          # a Python generator, run from the C function
        (tuple, Items([1, 2, 3], fail_at=1)), (tuple, 3), (tuple, None), (tuple, {1: 2}),
        (list, 'ab'), (str, 5), (lambda x: x, 1),
    ])


def test_list_append() -> None:
    if not native_backend():
        return
    f = _fresh(
        'def f(n, y):\n'
        '    x = []\n'
        '    for i in range(n):\n'
        '        x.append(y)\n'
        '        x.append(i)\n'
        '    return x\n',
    )
    check(f, [(3, 'a'), (0, None), (40, 1.5)], expect_forms={'CALL_LIST_APPEND'}, then=[(5000, 'b'), (1, [])])
    g = _fresh('def f(mk, y):\n    x = mk()\n    x.append(y)\n    x.append(x is y)\n    return x\n')
    sink: list = []
    check(g, [(list, 1), (list, 'a')], expect_forms={'CALL_LIST_APPEND'}, then=[
        (L2, 5),                            # a list subclass: list.append all the same
        (L3, 5),                            # ... with an append of its own
        (collections.deque, 5),
        (lambda: Lookalike(0), 5),
        (lambda: Borrower(0), 5),           # list.append itself, on what is no list
        (lambda: _bound(Plain(0), append=sink.append), 5),
        (set, 5), (tuple, 5),
    ])


def test_non_py_general() -> None:
    if not native_backend():
        return
    f = _fresh(G1)
    check(f, [(functools.partial(abs), -1), (operator.itemgetter(0), [5])], expect_forms={'CALL_NON_PY_GENERAL'}, then=[
        (Called(), 1),                      # a Python __call__
        (abs, -1), (int, '5'), (functools.partial(int, base=2), '101'), (Plain, 3), (Worded, 'w'),
        (operator.itemgetter(3), [1]), (functools.partial(int, base=2), '9'), (Lookalike, None),
        (lambda x: x, 1), (Plain(0).twice, 4), (operator.methodcaller('upper'), 'a'),
    ])
    g = _fresh('def f(x, y):\n    return x.format(y), x.__len__(), x.__contains__(y)\n')
    check(g, [('{}', 'a'), ('a{}', 'b')], expect_forms={'CALL_NON_PY_GENERAL'}, then=[
        ('{', 'a'), ('{}{}', 'a'), (3, 1),
    ])
    # classes the specializer has no better form for - a NamedTuple, one with no __init__ - and the fields of a frozen
    # dataclass, each stored by a call of object.__setattr__
    made = _fresh(
        'def f(x, y):\n    return Pair(x, y), Bare(), Frozen(x, y), Frozen(y)\n', Pair=Pair, Bare=Bare, Frozen=Frozen)
    check(made, [(1, 2), ('a', None)], expect_forms={'CALL_NON_PY_GENERAL'}, then=[([], {}), (made, made)])
    assert not _deopts_over(made, (1, 2))
    # more arguments than ceval - or the runtime's call - converts on its C stack
    many = _fresh('def f(x, a):\n    return x.format(a, a, a, a, a, a, a, a, a, a, a, a)\n')
    check(many, [('{}{}', 1), ('{11}', 'z')], expect_forms={'CALL_NON_PY_GENERAL'}, then=[('{12}', 1), (3, 1)])


def test_kw_non_py() -> None:
    if not native_backend():
        return
    f = _fresh('def f(g, x, y):\n    return g(x, key=y)\n')
    check(f, [(sorted, [2, -3, 1], abs), (max, [2, -3], abs)], expect_forms={'CALL_KW_NON_PY'}, then=[
        (sorted, [3, 1, 2], lambda v: -v),  # the key is Python's
        (sorted, [3, 0], lambda v: 1 // v),
        (min, [], abs), (sorted, [1, 'a'], None), (int, '5', 3),
        (lambda x, key: (x, key), 1, 2), (Plain(0).twice, 1, 2), (dict, [(1, 2)], 5), (Called(), 1, 2),
    ])
    g = _fresh('def f(x, y):\n    c = list(x)\n    c.sort(key=y)\n    return c, dict(a=x, b=y), "{a}".format(a=y)\n')
    check(g, [([2, -3, 1], abs), ([], None)], expect_forms={'CALL_KW_NON_PY'}, then=[
        ([3, 1, 2], lambda v: -v), ([1, 'a'], None), ((1, 2), None), ([1, 2], 3),
    ])


def test_callees_that_run_python() -> None:
    if not native_backend():
        return
    f = _fresh(
        'def f(g, xs):\n'
        '    it = (g(x) for x in xs)\n'
        '    return any(it), list(it), sorted(xs, key=g), max(map(g, xs), default=None), functools.reduce(g2, xs, 0)\n',
        functools=functools,
        g2=lambda a, b: a + b,
    )
    check(f, [(abs, [1, -2, 0]), (lambda x: -x, [3, 1, 2])], then=[  # type: ignore
        (lambda x: 1 // x, [1, 0, 2]), (lambda x: x, []), (abs, ['a']), (None, [1]),
    ])


class _Wide(ta.NamedTuple):
    call: str  # of many arguments, each `a`
    arg: ta.Any
    form: str
    fits: bool


def test_more_arguments_than_the_scratch_holds() -> None:
    if not native_backend():
        return
    # nine arguments and a receiver - or the place of one: the most the call's vector has room for
    nine, ten = struct.Struct('9i'), struct.Struct('10i')
    args9, args10 = ', '.join(['a'] * 9), ', '.join(['a'] * 10)
    cases = [
        _Wide(f'math.hypot({args9})', 1.0, 'CALL_BUILTIN_FAST', fits=True),
        _Wide(f'math.hypot({args10})', 1.0, 'CALL_BUILTIN_FAST', fits=False),
        _Wide(f'max({args9})', 1.0, 'CALL_BUILTIN_FAST_WITH_KEYWORDS', fits=True),
        _Wide(f'max({args10}, a, a)', 1.0, 'CALL_BUILTIN_FAST_WITH_KEYWORDS', fits=False),
        _Wide(f's.pack({args9})', 1, 'CALL_METHOD_DESCRIPTOR_FAST', fits=True),
        _Wide(f't.pack({args10})', 1, 'CALL_METHOD_DESCRIPTOR_FAST', fits=False),
    ]
    for case in cases:
        f = _fresh(f'def f(a):\n    return {case.call}\n', math=math, s=nine, t=ten)
        check(f, [(case.arg,), (2,)], expect_forms={case.form}, then=[('a',), (None,)])
        # one more than fits is the head's every time: its counter runs out, and the code exits to the interpreter -
        # the few times the site's ration lets it (paal.rote.site)
        exits = _deopts_over(f, (case.arg,))
        assert (not exits) if case.fits else (1 <= exits <= 8), (case, exits)


def test_the_fast_paths_are_what_runs() -> None:
    if not native_backend():
        return
    cases: list[tuple[str, tuple[ta.Any, ...]]] = [
        ('def f(x):\n    return abs(x)\n', (3,)),
        ('def f(x, y):\n    return math.gcd(x, y), math.gcd()\n', (4, 6)),
        ('def f(x, y):\n    return max(x, y), sorted(x)\n', ([4], [6])),
        ('def f(x):\n    return int(x), list(), range(1, x)\n', (4,)),
        ('def f(x, y):\n    return x.count(y), list.count(x, y)\n', ([1], 1)),
        ('def f(x):\n    return x.upper(), str.upper(x)\n', ('a',)),
        ('def f(x, y):\n    return x.get(y), x.get(y, y), dict.get(x, y), "a".strip()\n', ({}, 1)),
        ('def f(x, y):\n    return x.split(y), x.split(), str.split(x, y)\n', ('a b', ' ')),
        ('def f(x):\n    return len(x)\n', ([1],)),
        ('def f(x, y):\n    return isinstance(x, y)\n', (1, int)),
        ('def f(x):\n    return type(x), str(x), tuple(str(x))\n', (1,)),
        ('def f(y):\n    x = []\n    x.append(y)\n    return x\n', (1,)),
        ('def f(x, y):\n    return x.format(y), x.__len__()\n', ('{}', 1)),
        ('def f(x, y):\n    return sorted(x, key=y), dict(a=y)\n', ([2, 1], abs)),
    ]
    for src, args in cases:
        f = _fresh(src, math=math)
        assert _deopts_over(f, args) == 0, src


def test_deep_recursion_through_a_c_call() -> None:
    if not native_backend():
        return
    # every level of f is under a C function - abs, a method of str - that called back into Python
    src = (
        'class R:\n'
        '    def __init__(self, n):\n'
        '        self.n = n\n'
        '    def __abs__(self):\n'
        '        return f(self.n - 1) + 1\n'
        '    def __iter__(self):\n'
        '        yield str(f(self.n - 1) + 1)\n'
        'def f(n):\n'
        '    return 0 if n <= 0 else abs(R(n)) if n % 2 else int("".join(R(n)))\n'
    )
    f = _fresh(src)
    with recursion_limit(1000):
        check(f, [(3,), (40,)], expect_forms={'CALL_BUILTIN_O', 'CALL_METHOD_DESCRIPTOR_O'}, then=[(100,), (5000,)])
    warm(f, [(3,), (40,)])
    with rote_session():
        md = compiled(f, (3,))
        assert {'CALL_BUILTIN_O', 'CALL_METHOD_DESCRIPTOR_O'} <= forms_compiled(md)
        assert wait_jit_idle()
        # past the Python limit it is the C stack that runs out: an error, twice over, and the code as good after
        with recursion_limit(10 ** 7):
            assert f(1500) == 1500
            for _ in range(2):
                o = outcome(f, (10 ** 7,))
                assert o.raised is not None and o.raised.startswith('RecursionError'), o
            assert f(1500) == 1500
        assert f(41) == 41
        assert get_code_state(f)['state'] == 'READY'


def test_several_threads() -> None:
    if not native_backend():
        return
    f = _fresh(
        'def f(shared, table, n, tag):\n'
        '    out = []\n'
        '    for i in range(n):\n'
        '        shared.append((tag, i))\n'
        '        word = str(i).zfill(3)\n'
        '        out.append((table.get(i % 7), len(word), word.upper().count("0"), isinstance(i, int), type(word),\n'
        '                    tuple(word), max(i, 3), math.gcd(i, 12), int(word), sorted(word, key=ord)))\n'
        '    return out\n',
        math=math,
    )
    table = {i: str(i) for i in range(5)}
    want = f([], table, 50, 'x')
    warm(f, [([], table, 50, 'x')], rounds=5)
    n_threads, rounds = 6, 20
    shared: list = []
    failures: list = []
    start = threading.Barrier(n_threads)

    def work(tag: int) -> None:
        start.wait()
        for _ in range(rounds):
            if f(shared, table, 50, tag) != want:
                failures.append(tag)

    with rote_session():
        md = compiled(f, ([], table, 50, 'x'))
        assert {'CALL_LIST_APPEND', 'CALL_METHOD_DESCRIPTOR_FAST', 'CALL_LEN', 'CALL_ISINSTANCE'} <= forms_compiled(md)
        threads = [threading.Thread(target=work, args=(t,)) for t in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not failures
        # every append of every thread is in the one list, once
        assert sorted(shared) == sorted((t, i) for t in range(n_threads) for i in range(50) for _ in range(rounds))
        assert f([], table, 50, 'x') == want


def test_monitoring_that_arrives_in_a_call() -> None:
    if not native_backend():
        return
    # A tool asks for this code's line events from inside a call the fast path made: the rest of the frame is the
    # interpreter's, which reports the lines after the call - native code would have reported none.
    tool = sys.monitoring.PROFILER_ID
    if sys.monitoring.get_tool(tool) is not None:
        return
    lines: list[int] = []

    def on_line(code: ta.Any, line: int) -> None:
        if code.co_filename == '<rote-call>':
            lines.append(line)

    f = _fresh('def f(g, a, b):\n    g(a, b)\n    x = a\n    y = x\n    return y\n')
    sys.monitoring.use_tool_id(tool, 'rote-call-forms')
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, on_line)

        def run() -> list[int]:
            del lines[:]
            assert f(sys.monitoring.set_events, tool, sys.monitoring.events.LINE) == tool
            sys.monitoring.set_events(tool, 0)
            return list(lines)

        warm(f, [(math.gcd, 4, 6)])
        want = run()
        assert want == [3, 4, 5]
        warm(f, [(math.gcd, 4, 6)])
        with rote_session():
            for _ in range(3):
                md = compiled(f, (math.gcd, 4, 6))
                assert 'CALL_BUILTIN_FAST' in forms_compiled(md), md['sites']
                assert f(math.gcd, 4, 6) == 4
                assert run() == want
                assert wait_jit_idle()
    finally:
        sys.monitoring.set_events(tool, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, None)
        sys.monitoring.free_tool_id(tool)


def test_the_eval_breaker_after_a_call() -> None:
    if not native_backend() or threading.current_thread() is not threading.main_thread():
        return
    # A signal that arrives during a call is handled when the call's instruction is done, before the next - and what
    # its handler raises is the instruction's to route. (interrupt_main only marks the signal as arrived.)
    log: list[ta.Any] = []
    raising = [False]

    def handler(signum: int, frame: ta.Any) -> None:
        log.append(('handled at line', frame.f_lineno))
        if raising[0]:
            raise ValueError('from the handler')

    f = _fresh(
        'def f(g, a, log):\n'
        '    try:\n'
        '        g(a)\n'
        '        log.append("after the call")\n'
        '    except ValueError as e:\n'
        '        log.append(str(e))\n'
        '    return list(log)\n',
    )

    def run(*, fail: bool) -> list[ta.Any]:
        del log[:]
        raising[0] = fail
        try:
            return f(_thread.interrupt_main, signal.SIGUSR1, log)
        finally:
            raising[0] = False

    args = (_thread.interrupt_main, signal.SIGUSR1, log)
    prev = signal.signal(signal.SIGUSR1, handler)
    try:
        warm(f, [args])
        want = [run(fail=False), run(fail=True)]
        assert want == [[('handled at line', 3), 'after the call'], [('handled at line', 3), 'from the handler']]
        warm(f, [args])
        with rote_session():
            md = compiled(f, args)
            assert 'CALL_NON_PY_GENERAL' in forms_compiled(md), md['sites']
            for _ in range(3):
                assert [run(fail=False), run(fail=True)] == want
    finally:
        signal.signal(signal.SIGUSR1, prev)
