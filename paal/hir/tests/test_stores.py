# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Attribute stores and deletes the engine lowers itself (paal.hir.lifting.attributes): a store into an instance's own
storage is the runtime's locked store, called with the frame in order - what it replaces may have a finalizer - and
a miss of any of its guards is the interpreter's store; a delete of an instance's own value is the interpreter's
delete, behind the guards that say where the value is, and an absent one under `except AttributeError: pass` goes on
in the handler's body with no exception made. These are the first instructions lowered through the engine's own
call-out: its frame put in order by its own code, an error routed by its own landing pads.
"""
import types
import typing as ta

import pytest

from ... import get_code_state
from ... import get_compiled_metadata
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class Rec:
    def __init__(self, v):
        self.v = v
        self.w = 0

    def fill(self):
        # `cache` is stored to from a method, so every instance has a place for it from the class's making. A name
        # first stored from outside the class is given a place only while the class's shared keys still grow -
        # among its first thirty-odd instances, and one name more after that (CPython's `dk_usable`, counted down by
        # every instance made) - and an instance that gets none keeps the value in a dict of its own, which no plan
        # reads. Which name gets the last place is then the order the tests ran in (docs/87).
        self.cache = [1, 2]
        return self


class Slotted:
    __slots__ = ('v', 'w')

    def __init__(self, v):
        self.v = v
        self.w = 0


class Watched:
    def __init__(self, v):
        self._v = v

    @property
    def v(self):
        return self._v

    @v.setter
    def v(self, value):
        self._v = value * 2


class Loud:
    """A value whose release runs Python."""

    dropped = 0

    def __del__(self):
        Loud.dropped += 1


class Frozen:
    __slots__ = ('v',)

    def __setattr__(self, name, value):
        raise TypeError('frozen')


def store(x, v):
    x.v = v
    return x.v


def store_two(x, a, b):
    x.v = a
    x.w = b
    return x.v, x.w


def store_number(x, n):
    x.v = n + 1
    return x.v


def replace_loud(x):
    # (what the store replaces is a Loud nobody else holds: its finalizer runs inside the store)
    before = Loud.dropped
    x.v = Loud()
    x.v = None
    return Loud.dropped - before


def drop(x):
    del x.v
    return hasattr(x, 'v')


def clear(x):
    try:
        del x.cache
    except AttributeError:
        pass
    return getattr(x, 'cache', 'gone')


def clear_twice(x):
    n = 0
    try:
        del x.cache
        n += 1
    except AttributeError:
        pass
    try:
        del x.cache
        n += 1
    except AttributeError:
        return n, 'absent'
    return n, 'present'


def drop_named(x):
    # (a handler that sees the exception: the delete raises for real, into it)
    try:
        del x.v
    except AttributeError as e:
        return type(e).__name__, e.name
    return 'ok'


def drop_in_a_loop(xs):
    n = 0
    for x in xs:
        try:
            del x.v
        except AttributeError:
            n += 1
            continue
        n += 10
    return n


def _without_v():
    x = Rec(1)
    del x.v
    return x


def _cached():
    return Rec(1).fill()


def _frozen():
    return Frozen()


def _with_dict():
    x = Rec(1)
    # (a key that is no str: the dict is its own from here, and its values are no longer inline)
    x.__dict__[0] = 1  # type: ignore[index]
    return x


def _with_dict_object():
    x = Rec(1)
    x.__dict__  # noqa: B018  (a dict object made for it, its values still the inline ones)
    return x


CASES: list[tuple[ta.Any, list, list]] = [
    (store, [(lambda: (Rec(1), 5))], [(lambda: (Rec(1), 'x')), (lambda: (Slotted(1), 5)), (lambda: (Watched(1), 5)),
                                      (lambda: (_frozen(), 5)), (lambda: (_with_dict(), 5)),
                                      (lambda: (_with_dict_object(), 5)), (lambda: (3, 5))]),
    (store, [(lambda: (Slotted(1), 5))], [(lambda: (Rec(1), 5)), (lambda: (_frozen(), 5))]),
    (store_two, [(lambda: (Rec(1), 5, 6))], [(lambda: (Slotted(1), 5, 6)), (lambda: (Watched(1), 5, 6))]),
    (store_number, [(lambda: (Rec(1), 5))], [(lambda: (Rec(1), 2.5)), (lambda: (Rec(1), 'x')), (lambda: (None, 1))]),
    (replace_loud, [(lambda: (Rec(1),))], [(lambda: (Slotted(1),)), (lambda: (Watched(1),))]),
    (drop, [(lambda: (Rec(1),))], [(lambda: (_without_v(),)), (lambda: (Slotted(1),)), (lambda: (_with_dict(),)),
                                   (lambda: (_with_dict_object(),)), (lambda: (3,))]),
    (drop_named, [(lambda: (Rec(1),)), (lambda: (_without_v(),))], [(lambda: (Slotted(1),)), (lambda: (3,))]),
    (drop_in_a_loop, [(lambda: ([Rec(1), _without_v(), Rec(2)],))], [(lambda: ([],)), (lambda: ([Slotted(1), 3],))]),
    (clear, [(lambda: (_cached(),)), (lambda: (Rec(1),))], [(lambda: (Slotted(1),)), (lambda: (3,))]),
    (clear_twice, [(lambda: (_cached(),)), (lambda: (Rec(1),))], [(lambda: (_with_dict(),)),
                                                                  (lambda: (_with_dict_object().fill(),))]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), CASES, ids=[f'{c[0].__name__}{i}' for i, c in enumerate(CASES)])
def test_stores_and_deletes_are_the_interpreters_on_every_way_out(fn, typical, others) -> None:
    check(fn, typical, others)


def _fresh(fn):
    # (code of its own: a function the cases above have been through has their leaves counted against it - a storm
    # in the making, which gives its sites up)
    return types.FunctionType(fn.__code__.replace(), fn.__globals__, fn.__name__)


@pytest.mark.parametrize('fn', [store_two, drop, clear], ids=lambda f: f.__name__)
def test_the_instruction_is_the_engines_own(fn) -> None:
    typical = next(c[1] for c in CASES if c[0] is fn)
    fn = _fresh(fn)
    with hir_session():
        drive(fn, typical)
        graph = graph_of(fn)
    assert 'Generic STORE_ATTR' not in graph and 'Generic DELETE_ATTR' not in graph, graph
    assert 'StoreField' in graph or 'DeleteField' in graph, graph


def test_a_cache_cleared_whether_or_not_it_was_filled_makes_no_exception() -> None:
    fresh = _fresh(clear)
    with hir_session():
        drive(fresh, [(_cached(),), (Rec(1),)])
        assert 'or land in' in graph_of(fresh)
        before = get_code_state(fresh)['deopts']
        for _ in range(300):
            assert fresh(Rec(1)) == 'gone'
            assert fresh(_cached()) == 'gone'
        assert get_code_state(fresh)['deopts'] == before
        md = get_compiled_metadata(fresh) or {}
        assert md.get('kind') == 'hir' and not md.get('observed'), md


def test_polymorphic_store_attr_across_classes_and_slots() -> None:
    class Base:
        __slots__ = ('x', 'y')

        def __init__(self, x: int, y: int) -> None:
            self.x = x
            self.y = y

    class Sub(Base):
        __slots__ = ('z',)

        def __init__(self, x: int, y: int, z: int) -> None:
            super().__init__(x, y)
            self.z = z

    class Inline:
        def __init__(self, x: int, y: int) -> None:
            self.x = x
            self.y = y

    def update(obj, a, b):
        obj.x = a
        obj.y = b
        return obj.x + obj.y

    with hir_session():
        drive(update, [(Base(1, 2), 3, 4), (Sub(1, 2, 5), 6, 7), (Inline(1, 2), 8, 9)])
        graph = graph_of(update)
        assert 'STORE_ATTR' not in graph and 'StoreField' in graph, graph
        before = get_code_state(update)['deopts']
        for i in range(50):
            assert update(Base(0, 0), i, i + 1) == 2 * i + 1
            assert update(Sub(0, 0, 9), i + 2, i + 3) == 2 * i + 5
            assert update(Inline(0, 0), i + 4, i + 5) == 2 * i + 9
        assert get_code_state(update)['deopts'] == before
        # Unseen 4th class cleanly leaves to interpreter and works

        class Extra:
            x: int
            y: int
        e = Extra()
        assert update(e, 10, 20) == 30 and (e.x, e.y) == (10, 20)
