# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
A record made in place (ops.CallRecord): the call of the class with exactly its fields allocates the instance and
fills it. A NamedTuple (docs/86), where the general call went through the class's `__new__` - a Python function -
and a tuple of the arguments on the way; a dataclass (docs/87), where it went through `type`'s call, `object`'s
allocation and a frame for the generated `__init__`. Held to the interpreter on every way out: another class, a
function, the wrong number of fields, a class whose `__new__` or `__init__` is its own.
"""
import typing as ta

import pytest

from ...utils import dataclasses as dc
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


@dc.dataclass()
class Point:
    x: int
    y: int


@dc.dataclass(frozen=True)
class Frozen:
    name: str
    value: object
    tags: tuple = ()


@dc.dataclass(slots=True)
class Slotted:
    a: object
    b: object


@dc.dataclass()
class Posted:
    a: int
    b: int

    def __post_init__(self):
        self.total = self.a + self.b


class Plain:
    # (no dataclass, and an `__init__` of the same shape: stores of its arguments, and nothing else)
    def __init__(self, a, b):
        self.a = a
        self.b = b
        self.c = None


class Busy:
    def __init__(self, a, b):
        self.a = a
        self.b = b + 1


@dc.dataclass()
class Sub(Point):
    z: int = 0


def point(x, y):
    p = Point(x, y)
    return p.x, p.y, type(p).__name__, p == Point(x, y)


def frozen(name, value, tags):
    f = Frozen(name, value, tags)
    return f.name, f.value, f.tags, hash(f) == hash(Frozen(name, value, tags))


def slotted(a, b):
    s = Slotted(a, b)
    return s.a, s.b


def plain(a, b):
    p = Plain(a, b)
    return p.a, p.b, p.c, sorted(vars(p))


def made_of(cls, a, b):
    made = cls(a, b)
    return type(made).__name__, [getattr(made, n, 'no') for n in ('x', 'y', 'a', 'b', 'c', 'total', 'z')]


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
    (point, [(1, 2), ('a', None)], [([], {}), (2.5, 2 ** 70)]),
    (frozen, [('n', 1, ()), ('m', 'v', ('t',))], [(None, None, None), ('n', 2.5, ('a', 'b'))]),
    (slotted, [(1, 2), ('a', [])], [(None, None), (2.5, ())]),
    (plain, [(1, 2), ('a', None)], [([], {}), (None, None)]),
    (made_of, [(Point, 1, 2), (Point, 'a', None)], [
        (Posted, 1, 2), (Plain, 1, 2), (Busy, 1, 2), (Sub, 1, 2), (Slotted, 1, 2), (Frozen, 'n', 1),
        (lambda a, b: (b, a), 1, 2), (dict, (), ()), (None, 1, 2), (Posted, 'a', None)]),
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


@pytest.mark.parametrize(('fn', 'argsets'), [
    (point, [(1, 2), ('a', None)]),
    (frozen, [('n', 1, ()), ('m', 'v', ('t',))]),
    (slotted, [(1, 2), ('a', [])]),
    (plain, [(1, 2), ('a', None)]),
], ids=lambda v: getattr(v, '__name__', None))
def test_the_call_of_a_class_that_only_stores_its_fields_is_the_instance_made(fn, argsets) -> None:
    fresh = _fresh(fn)
    with hir_session():
        drive(fresh, argsets)
        graph = graph_of(fresh)
        assert fresh(*argsets[0]) == fn(*argsets[0])
    assert (
        'CallRecord dataclass' in graph or
        ('GuardClassVersion' in graph and 'GuardFunction' in graph and 'CallKnown' not in graph)
    ), graph


def test_a_class_that_does_more_than_store_is_called() -> None:
    def posted(a, b):
        return Posted(a, b).total

    def busy(a, b):
        return Busy(a, b).b

    with hir_session():
        for fn in (posted, busy):
            drive(fn, [(1, 2), (3, 4)])
            assert 'CallRecord' not in graph_of(fn), graph_of(fn)
        assert posted(1, 2) == 3 and busy(1, 2) == 3


def test_a_class_given_another_init_is_seen() -> None:
    ns: dict = {'__name__': 'paal_hir_records_fresh', 'dc': dc}
    exec(  # noqa: S102
        '@dc.dataclass()\nclass Pair:\n    a: object\n    b: object\n\n\n'
        'def pair(a, b):\n    p = Pair(a, b)\n    return p.a, p.b\n', ns)
    pair, cls = ns['pair'], ns['Pair']
    with hir_session():
        drive(pair, [(1, 2), ('a', None)])
        g = graph_of(pair)
        assert (
            'CallRecord dataclass' in g or
            ('GuardClassVersion' in g and 'GuardFunction' in g and 'CallKnown' not in g)
        ), g
        for _ in range(50):
            assert pair(1, 2) == (1, 2)

        def swapped(self, a, b):
            self.a, self.b = b, a

        cls.__init__ = swapped  # (the class is at another version: the call is the class's own)
        for _ in range(50):
            assert pair(1, 2) == (2, 1)


_BY_DICT = """
import abc


class Meta(abc.ABCMeta):
    pass


class Calling(abc.ABCMeta):
    calls = []

    def __call__(cls, *args):
        Calling.calls.append(cls.__name__)
        return super().__call__(*args)


class Part(metaclass=Meta):
    # (a dataclass library's generated shape: fields stored through the instance's dict, read back by properties)
    def __init__(self, parts, tag):
        d = self.__dict__
        d['parts'] = parts
        d['tag'] = tag

    @property
    def parts(self):
        return self.__dict__['parts']

    @property
    def tag(self):
        return self.__dict__['tag']


class Counted(metaclass=Calling):
    def __init__(self, parts, tag):
        d = self.__dict__
        d['parts'] = parts
        d['tag'] = tag


class Checking(metaclass=Meta):
    def __init__(self, parts, tag):
        d = self.__dict__
        d['parts'] = list(parts)
        d['tag'] = tag


def part(parts, tag):
    p = Part(parts, tag)
    return p.parts, p.tag, sorted(p.__dict__), type(p).__name__


def made(cls, parts, tag):
    p = cls(parts, tag)
    return type(p).__name__, p.__dict__['parts'], p.__dict__['tag']
"""


def _by_dict() -> dict:
    ns: dict = {'__name__': 'paal_hir_records_by_dict'}
    exec(compile(_BY_DICT, '<hir-records-by-dict>', 'exec'), ns)  # noqa: S102
    return ns


def test_a_class_of_a_plain_metaclass_that_stores_through_its_dict_is_made_in_place() -> None:
    # (docs/87: the metaclass has no `__call__` of its own - an ABC's - so calling the class is `type`'s call of
    # it; the `__init__` is `d = self.__dict__` and a store of each argument, which is each field's own place)
    ns = _by_dict()
    check(ns['part'], [([1], 't'), ((), None)], [(None, None), ('ab', 2.5)])
    check(ns['made'], [(ns['Part'], [1], 't')], [
        (ns['Counted'], [1], 't'), (ns['Checking'], (1, 2), 't'), (dict, (), ()), (None, 1, 2),
        (ns['Checking'], None, 't')])
    assert ns['Calling'].calls and set(ns['Calling'].calls) == {'Counted'}  # (its metaclass's call was made)
    ns = _by_dict()
    part, cls, meta = ns['part'], ns['Part'], ns['Meta']
    with hir_session():
        drive(part, [([1], 't'), ((), None)])
        assert 'CallRecord dataclass' in graph_of(part), graph_of(part)
        for _ in range(50):
            assert part('p', 'q') == ('p', 'q', ['parts', 'tag'], 'Part')
        seen: list = []

        def call(cls, *args):
            seen.append(args)
            return type.__call__(cls, *args)

        meta.__call__ = call  # (the metaclass calls its classes its own way now: the class's call is its)
        for _ in range(50):
            assert part('p', 'q') == ('p', 'q', ['parts', 'tag'], 'Part')
        assert len(seen) == 50 and seen[0] == ('p', 'q')
        assert type(cls('a', 'b')) is cls
