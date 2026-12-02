# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Typed attribute reads and calls spliced in (docs/74): an attribute read where the owner's type is profiled is a guard
on the type's version and a load; a method found on the type is the function itself, and a call of it - where its
body reads, computes and returns - is that body, in the caller. Every guard's miss is the interpreter making the read
or the call itself, so whatever the program then does to its classes, it sees what the interpreter would show.
"""
import sys
import typing as ta

import pytest

from ...utils import dataclasses as dc
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


@dc.dataclass(frozen=True)
class Item:
    qty: ta.Any
    price: ta.Any

    def total(self):
        return self.qty * self.price

    def scaled(self, k):
        return self.qty * self.price * k

    def twice(self):
        return self.total() + self.total()

    def area(self):
        w = self.qty
        h = self.price
        return w * h

    def me(self):
        return self

    def first(self):
        return self.qty


class Slotted:
    __slots__ = ('a', 'b')

    def __init__(self, a, b):
        self.a = a
        self.b = b

    def sum(self):
        return self.a + self.b


class Plain:
    def __init__(self, a, name):
        self.a = a
        self.name = name

    def get(self):
        return self.a

    def label(self):
        return self.name


class Other:
    def __init__(self, qty, price):
        self.qty = qty
        self.price = price

    def total(self):
        return -1

    def get(self):
        return 'other'


def read_fields(x):
    return x.qty * x.price + x.qty


def read_slots(x):
    return x.a + x.b


def call_total(x):
    return x.total() + 1


def call_scaled(x, k):
    return x.scaled(k)


def call_twice(x):
    return x.twice()


def call_area(x):
    return x.area() - 1


def call_me(x):
    return x.me().qty


def call_first(x):
    return x.first()


def call_sum(x):
    return x.sum() * 2


def call_label(x):
    return x.label()


def sum_totals(xs):
    s = 0
    for x in xs:
        s += x.total()
    return s


def sum_floats(xs):
    s = 0.0
    for x in xs:
        s += x.qty * 0.5 + x.price
    return s


_ITEMS = [Item(i % 7 + 1, i % 5 + 2) for i in range(40)]


def _unset():
    x = Slotted(1, 2)
    del x.b
    return x


def _with_dict():
    x = Plain(3, 'p')
    # (a key that is no str: the dict is its own from here, and its values are no longer inline)
    x.__dict__[0] = 1  # type: ignore[index]
    return x


def _with_dict_object():
    x = Plain(3, 'p')
    x.__dict__  # noqa: B018  (a dict object made for it, its values still the inline ones)
    return x


def _prewarm() -> None:
    # a callee has a profile of its own before its caller is compiled
    item, slotted, plain = _ITEMS[0], Slotted(1, 2), Plain(1, 'n')
    for _ in range(60):
        item.total()
        item.scaled(3)
        item.twice()
        item.area()
        item.me()
        item.first()
        slotted.sum()
        plain.get()
        plain.label()


@pytest.mark.parametrize(('fn', 'typical', 'others'), [
    (read_fields, [(_ITEMS[3],)], [(Item(2.5, 2),), (Item('a', 2),), (Other(3, 4),), (None,), (Item(2 ** 40, 3),)]),
    (read_slots, [(Slotted(1, 2),)], [(Slotted(1.5, 2),), (Slotted('a', 'b'),), (_unset(),), (Other(1, 2),)]),
    (call_total, [(_ITEMS[3],)], [(Item(2.5, 2),), (Item('a', 2),), (Other(3, 4),), (None,), (Item(2 ** 29, 4),)]),
    (call_scaled, [(_ITEMS[3], 3)], [(_ITEMS[3], 2.5), (Item(2.5, 2), 3), (Other(3, 4), 1), (Item(2 ** 29, 4), 9)]),
    (call_twice, [(_ITEMS[3],)], [(Item(2.5, 2),), (Item('a', 2),), (Item(2 ** 29, 3),)]),
    (call_area, [(_ITEMS[3],)], [(Item(2.5, 2),), (Item([1], 2),), (Other(3, 4),)]),
    (call_me, [(_ITEMS[3],)], [(Item(2.5, 2),), (Other(3, 4),)]),
    (call_first, [(_ITEMS[3],)], [(Item(2.5, 2),), (Item(None, 2),), (Item([1, 2], 2),)]),
    (call_sum, [(Slotted(1, 2),)], [(Slotted(1.5, 2),), (Slotted('a', 'b'),), (_unset(),)]),
    (call_label, [(Plain(1, 'n'),)], [(Plain(1, None),), (Plain(1, ['x']),), (_with_dict(),), (_with_dict_object(),),
                                      (Other(1, 2),)]),
    (sum_totals, [(_ITEMS,)], [([],), ([Item(1, 2), Item(2.5, 2)],), ([Item(1, 2), Other(1, 2)],), ([Item(1, 2), 3],)]),
    (sum_floats, [(_ITEMS,)], [([],), ([Item(1.5, 2)],), ([Item(1, 2), Other(1, 2)],), ([Item(1, 'x')],)]),
], ids=lambda v: getattr(v, '__name__', None))
def test_matches_the_interpreter(fn, typical, others) -> None:
    with hir_session():
        _prewarm()
    md = check(fn, typical, others)
    assert md['kind'] == 'hir', md


def _ops(fn) -> str:
    return graph_of(fn)


def test_a_method_call_is_its_body() -> None:
    # Fresh class and functions of their own: `test_matches_the_interpreter` feeds float `Item(2.5, 2)` into the
    # module-level `Item.total`, and if `Item.total` records that under load its profile becomes polymorphic
    # `int | float` (legitimately emitting `BoxInt`/`BoxFloat` at the join).
    @dc.dataclass(frozen=True)
    class _Item:
        qty: ta.Any
        price: ta.Any

        def total(self):
            return self.qty * self.price

    def _sum_totals(xs):
        s = 0
        for x in xs:
            s += x.total()
        return s

    items = [_Item(i % 7 + 1, i % 5 + 2) for i in range(40)]
    with hir_session():
        drive(_Item.total, [(items[0],)])
        drive(_sum_totals, [(items,)])
        text = _ops(_sum_totals)
        # the read of the method, the call and the callee's two reads: guards and loads, and nothing made
        assert 'LOAD_ATTR' not in text and ' CALL ' not in text, text
        assert text.count('LoadField') == 2 and 'GuardFunction' in text, text
        assert 'BoxInt' not in text, text


# what the program does to its classes afterwards


_CLASSES = """
class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def norm1(self):
        return self.x + self.y

def use(p):
    return p.norm1() * 2

def read(p):
    return p.x
"""


def _classes():
    # (code objects of their own each time: what one test's class did to a profile is not the next one's)
    ns: dict = {}
    exec(compile(_CLASSES, '<hir-objects>', 'exec'), ns)  # noqa: S102
    return ns['Point'], ns['use'], ns['read']


def test_a_method_replaced_on_the_class_is_called() -> None:
    cls, use, _ = _classes()
    p = cls(3, 4)
    with hir_session():
        for _ in range(60):
            p.norm1()
        drive(use, [(p,)])
        assert 'GuardFunction' in _ops(use)
        assert use(p) == 14
        cls.norm1 = lambda self: 100
        assert [use(p) for _ in range(50)] == [200] * 50


def test_an_instance_attribute_shadowing_the_method_is_called() -> None:
    cls, use, _ = _classes()
    p, q = cls(3, 4), cls(5, 6)
    with hir_session():
        for _ in range(60):
            p.norm1()
        drive(use, [(p,)])
        assert 'GuardUnshadowed' in _ops(use)
        assert use(p) == 14
        q.norm1 = lambda: 7
        assert [use(q) for _ in range(50)] == [14] * 50
        assert [use(p) for _ in range(50)] == [14] * 50


def test_a_function_given_other_code_is_called_as_it_is() -> None:
    cls, use, _ = _classes()
    p = cls(3, 4)

    def other(self):
        return self.x - self.y

    with hir_session():
        for _ in range(60):
            p.norm1()
        drive(use, [(p,)])
        assert 'GuardFunction' in _ops(use)
        assert use(p) == 14
        cls.norm1.__code__ = other.__code__
        assert [use(p) for _ in range(50)] == [-2] * 50


def test_a_property_put_over_an_instance_value_is_read() -> None:
    cls, _, read = _classes()
    p = cls(3, 4)
    with hir_session():
        drive(read, [(p,)])
        assert 'LoadField' in _ops(read)
        assert read(p) == 3
        cls.x = property(lambda self: 'from the property')
        assert [read(p) for _ in range(50)] == ['from the property'] * 50


def test_an_object_given_another_class_is_read_as_that() -> None:
    cls, use, read = _classes()

    class Twin:
        def __init__(self, x, y):
            self.x = x
            self.y = y

        def norm1(self):
            return 1000

    p = cls(3, 4)
    with hir_session():
        for _ in range(60):
            p.norm1()
        drive(use, [(p,)])
        drive(read, [(p,)])
        assert 'GuardFunction' in _ops(use) and 'LoadField' in _ops(read)
        p.__class__ = Twin
        assert [use(p) for _ in range(50)] == [2000] * 50
        assert [read(p) for _ in range(50)] == [3] * 50


# references


class _Token:
    """Something whose reference count is its own business alone."""

    def __init__(self, weight):
        self.weight = weight


class Holder:
    def __init__(self, token, n):
        self.token = token
        self.n = n

    def pick(self):
        t = self.token
        u = self.token
        return self.n + t.weight + u.weight

    def give(self):
        return self.token


def weigh(h):
    return h.pick() + 1


def take(h):
    return h.give()


def test_references_are_what_they_were_however_the_code_is_left() -> None:
    token = _Token(5)
    odd = _Token(2.5)  # (the callee's arithmetic leaves on it, holding two references to the token)
    holders = [Holder(token, 1), Holder(odd, 1)]
    with hir_session():
        for _ in range(60):
            holders[0].pick()
            holders[0].give()
    before = [sys.getrefcount(token), sys.getrefcount(odd)]
    for fn in (weigh, take):
        md = check(fn, [(holders[0],)], [(holders[1],), (Holder(None, 1),), (Other(1, 2),)])
        assert md['kind'] == 'hir' and md['callee_profiles'], md
    for _ in range(3):
        assert [sys.getrefcount(token), sys.getrefcount(odd)] == before


class _ClassProp(classmethod):
    # a classmethod subclass with a __get__ of its own: read off the class it is the function's result
    def __get__(self, obj, owner=None):
        return self.__func__(owner)


class _Plus(staticmethod):
    def __get__(self, obj, owner=None):
        f = self.__func__
        return lambda *a: f(*a) + 1000


class _Described:
    @_ClassProp  # type: ignore[arg-type]
    def maker(cls):  # noqa: N805
        return lambda x: (cls.__name__, x)  # type: ignore[attr-defined]

    @_Plus
    def add(a, b):  # noqa: N805
        return a + b


def _use_maker(n):
    out = None
    for i in range(n):
        out = _Described.maker(i)
    return out


def _use_add(n):
    t = 0
    for i in range(n):
        t += _Described.add(i, 1)
    return t


def test_a_subclass_of_classmethod_is_read_through_its_own_get() -> None:
    # (docs/76: the built-in planner's class-receiver plan took anything that is a classmethod for one)
    check(_use_maker, [(5,)], [(1,), (0,)])
    check(_use_add, [(5,)], [(1,), (0,)])
