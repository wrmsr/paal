# ruff: noqa: S101
"""
LOAD_ATTR's other forms, STORE_ATTR's and LOAD_SUPER_ATTR's (docs/66) - each against the interpreter: on what it was
specialized for, which must take the fast path, and on what its guards are there to reject - another type, the type
changed since, an instance that shadows the name, a dict where there was none.
"""
import ctypes
import gc
import math
import sys
import threading
import types
import typing as ta

from ... import get_code_state
from ...testing import native_backend
from ...testing import wait_jit_idle
from ..layout import L
from ..testing import compiled
from ..testing import forms_compiled
from ..testing import outcome
from ..testing import rote_session
from ..testing import same
from ..testing import warm
from .attr_support import Change
from .attr_support import Script
from .attr_support import balanced
from .attr_support import counters
from .attr_support import fresh
from .attr_support import hammer
from .attr_support import namespace
from .attr_support import scripted
from .attr_support import sites_of


_CLASSES = """
import math, sys

class P:
    M = math

    def __init__(self, x):
        self.x = x

    def m(self):
        return ('P.m', self.x)

    def plain():
        return 'P.plain'

class Q(P):
    M = sys

    def m(self):
        return ('Q.m', self.x)

    def plain():
        return 'Q.plain'

class PSetattr(P):
    def __setattr__(self, name, value):
        object.__setattr__(self, name, ('through __setattr__', value))

class S:
    __slots__ = ('x',)
    M = math

    def __init__(self, x):
        self.x = x

    def m(self):
        return ('S.m', self.x)

class SSub(S):
    pass

class Meta(type):
    pass

class W(metaclass=Meta):
    M = math

    def plain():
        return 'W.plain'

class E(Exception):
    def m(self):
        return ('E.m', self.args)

class T(tuple):
    def m(self):
        return ('T.m', len(self))

def other_m(self):
    return ('other', self.x)

def big(o, n=40):
    for i in range(n):
        setattr(o, 'a%d' % i, i)
    return o
"""


def _world(src: str = _CLASSES) -> ta.Any:
    """The classes of a test, made anew: what a test does to one is done to no other test, nor to the other run."""

    return types.SimpleNamespace(**namespace(src))


def _set(obj: ta.Any, name: str, value: ta.Any) -> Change:
    return lambda: setattr(obj, name, value)


def _del(obj: ta.Any, name: str) -> Change:
    return lambda: delattr(obj, name)


def _module(name: str, **attrs: ta.Any) -> ta.Any:
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    return m


##
# methods


def test_a_method_of_an_instance_with_inline_values() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world()
        shadowed = w.P(4)
        with_dict = w.P(7)
        with_dict.__dict__[1] = 2  # (a key that is no str: the instance's values leave it for the dict)
        # ... a dict of its own, where a name is added without the keys the type's instances share knowing
        own = w.P(9)
        own.__dict__[1] = 2
        own.m = lambda: 'shadow in a dict of its own'
        return Script(
            fresh('def f(o):\n    return o.m()\n'),
            [(w.P(1),), (w.P('a'),)],
            [
                (w.Q(2),), (w.S(3),), (None,), (5,), (with_dict,), (own,), (w.P(1),),
                _set(shadowed, 'm', lambda: 'shadow'),  # the name now among the keys the instances share
                (shadowed,), (w.P(5),),
                _set(w.P, 'm', w.other_m),  # the type changed
                (w.P(6),), (w.Q(6),), (shadowed,),
                _del(w.P, 'm'),
                (w.P(8),), (w.Q(8),),
            ],
        )

    scripted(make, expect_forms={'LOAD_ATTR_METHOD_WITH_VALUES'})


def test_a_method_where_no_instance_has_a_dict() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world()
        return Script(
            fresh('def f(o):\n    return o.m()\n'),
            [(w.S(1),), (w.S('a'),)],
            [
                (w.P(2),), (None,), (w.S(3),),
                _set(w.S, 'm', w.other_m),
                (w.S(4),),
                _del(w.S, 'x'),  # the slot's descriptor gone from the class: the method finds no x
                (w.S.__new__(w.S),),
            ],
        )

    scripted(make, expect_forms={'LOAD_ATTR_METHOD_NO_DICT'})

    def builtin() -> Script:
        return Script(
            fresh('def f(o, sep):\n    return o.upper(), o.split(sep)\n'),
            [('a b', ' '), ('', 'x')],
            [(b'a b', b' '), (None, ' '), ('a,b', ',')],
        )

    scripted(builtin, expect_forms={'LOAD_ATTR_METHOD_NO_DICT'})


def test_a_method_of_an_instance_whose_dict_is_not_made_yet() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world()
        noted = w.E(1)
        noted.note = 'has a dict now'
        shadowed = w.E(2)
        shadowed.m = lambda: 'shadow'
        return Script(
            fresh('def f(o):\n    return o.m()\n'),
            [(w.E(1),), (w.E('a', 'b'),)],
            [
                (noted,), (shadowed,), (w.T((1, 2)),), (w.P(3),), (None,), (w.E(4),),
                _set(w.E, 'm', lambda self: 'changed'),
                (w.E(5),), (shadowed,),
            ],
        )

    scripted(make, expect_forms={'LOAD_ATTR_METHOD_LAZY_DICT'})

    def sized() -> Script:  # (an object of variable size: its dict where a managed one is, made on demand)
        w = _world()
        noted = w.T((1,))
        noted.note = 'has a dict now'
        shadowed = w.T((1, 2))
        shadowed.m = lambda: 'shadow'
        return Script(
            fresh('def f(o):\n    return o.m()\n'),
            [(w.T(()),), (w.T((1, 2, 3)),)],
            [(noted,), (shadowed,), (w.E(1),), ((1, 2),), (w.T((4,)),)],
        )

    scripted(sized, expect_forms={'LOAD_ATTR_METHOD_LAZY_DICT'})

    def builtin() -> Script:
        w = _world()
        return Script(
            fresh('def f(e):\n    return e.with_traceback(None).args\n'),
            [(ValueError(1),), (ValueError('a'),)],
            [(w.E(2),), (KeyError('k'),), (None,)],
        )

    scripted(builtin, expect_forms={'LOAD_ATTR_METHOD_LAZY_DICT'})


def test_methods_leave_their_owner_as_self() -> None:
    if not native_backend():
        return
    # the owner a reference the stack owns (an item, a call's result), moved to be the method's self
    w = _world()
    p, s, e = w.P(1), w.S(2), w.E(3)
    f = fresh('def f(xs, get):\n    return xs[0].m(), get().m(), xs[1].m(), xs[2].m()\n')
    balanced(
        f, ([p, s, e], lambda: p), [p, s, e, w.P, w.S, w.E, w.P.m],
        expect_forms={'LOAD_ATTR_METHOD_WITH_VALUES', 'LOAD_ATTR_METHOD_NO_DICT', 'LOAD_ATTR_METHOD_LAZY_DICT'})


##
# what the class has for the name, and is no descriptor


def test_a_class_attribute_read_off_an_instance() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world()
        shadowed = w.P(4)
        own = w.P(9)
        own.__dict__[1] = 2  # (a dict of its own: what it adds, the keys the type's instances share do not see)
        own.M = 'shadow in a dict of its own'
        return Script(
            fresh('def f(o):\n    return o.M\n'),
            [(w.P(1),), (w.P('a'),)],
            [
                (w.Q(2),), (w.S(3),), (None,), (own,), (w.P(1),),
                _set(shadowed, 'M', 'shadow'),
                (shadowed,), (w.P(5),),
                _set(w.P, 'M', types),
                (w.P(6),), (shadowed,),
                _set(w.P, 'M', property(lambda self: ('property', self.x))),
                (w.P(7),), (shadowed,),
                _del(w.P, 'M'),
                (w.P(8),), (shadowed,),
            ],
        )

    scripted(make, expect_forms={'LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES'})

    def slots() -> Script:
        w = _world()
        return Script(
            fresh('def f(o):\n    return o.M\n'),
            [(w.S(1),), (w.S('a'),)],
            [
                (w.P(2),), (None,), (w.S(3),),
                _set(w.S, 'M', types),
                (w.S(4),),
                _del(w.S, 'M'),
                (w.S(5),),
            ],
        )

    scripted(slots, expect_forms={'LOAD_ATTR_NONDESCRIPTOR_NO_DICT'})


def test_a_class_attribute_read_off_the_class() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world()
        return Script(
            fresh('def f(c):\n    return c.M, c.plain()\n'),
            [(w.P,)],
            [
                (w.Q,), (w.S,), (w.W,), (None,), (w.P(1),), (w.P,),
                _set(w.P, 'M', types),
                (w.P,), (w.Q,),
                _set(w.P, 'plain', staticmethod(lambda: 'static')),
                (w.P,),
                _del(w.P, 'M'),
                (w.P,),
            ],
        )

    scripted(make, expect_forms={'LOAD_ATTR_CLASS'})


def test_what_only_looks_like_a_class_at_that_version() -> None:
    if not native_backend():
        return
    # The version the instruction expects is read off the owner itself - once the owner is known to be a class. These
    # are bytes that have, where a class keeps its version, that very number.
    w = _world()
    f = fresh('def f(c):\n    return c.M, c.plain()\n')
    warm(f, [(w.P,)])
    version = ctypes.c_uint32.from_address(id(w.P) + L.type_version_offset).value
    assert version
    start = bytes.__basicsize__ - 1  # (where a bytes object's own bytes begin)
    lookalike = bytes(L.type_version_offset - start) + version.to_bytes(4, sys.byteorder) + bytes(16)
    assert ctypes.c_uint32.from_address(id(lookalike) + L.type_version_offset).value == version
    want = [outcome(f, (w.P,)), outcome(f, (lookalike,))]
    assert want[1].raised is not None and 'bytes' in want[1].raised, want
    warm(f, [(w.P,)])
    with rote_session():
        md = compiled(f, (w.P,))
        assert wait_jit_idle()
        assert 'LOAD_ATTR_CLASS' in forms_compiled(md), md['sites']
        for _ in range(20):
            assert same([outcome(f, (w.P,)), outcome(f, (lookalike,))], want)


def test_a_class_attribute_under_a_metaclass() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world()
        return Script(
            fresh('def f(c):\n    return c.M, c.plain()\n'),
            [(w.W,)],
            [
                (w.P,), (None,), (w.W,),
                # a data descriptor on the metaclass is in the class attribute's way
                _set(w.Meta, 'M', property(lambda cls: ('meta', cls.__name__))),
                (w.W,),
                _del(w.Meta, 'M'),
                (w.W,),
                _set(w.W, 'M', types),
                (w.W,),
                _set(w.Meta, '__getattribute__', lambda cls, name: ('hooked', name)),
                (w.W,),
            ],
        )

    scripted(make, expect_forms={'LOAD_ATTR_CLASS_WITH_METACLASS_CHECK'})


def test_what_the_class_has_is_referenced_not_taken() -> None:
    if not native_backend():
        return
    w = _world()
    p, s = w.P(1), w.S(2)
    f = fresh('def f(xs, c, d):\n    return xs[0].M, xs[1].M, c.M, c.plain(), d.M\n')
    balanced(
        f, ([p, s], w.P, w.W), [p, s, w.P, w.S, w.W, math],
        expect_forms={
            'LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES', 'LOAD_ATTR_NONDESCRIPTOR_NO_DICT', 'LOAD_ATTR_CLASS',
            'LOAD_ATTR_CLASS_WITH_METACLASS_CHECK',
        })


##
# a module's attribute; an attribute in an instance's own dict


def test_a_module_attribute() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world()
        m = _module('m', v=1, w='two', fn=lambda x: len(x) + 1)
        other = _module('other', w='other w', v='other v', fn=len)

        class Hooked(types.ModuleType):
            def __getattribute__(self, name: str) -> ta.Any:
                return ('hooked', name)

        def grow() -> None:
            for i in range(64):  # the dict's keys replaced, more than once
                setattr(m, f'n{i}', i)

        return Script(
            fresh('def f(m):\n    return m.v, m.w, m.fn([1])\n'),
            [(m,)],
            [
                (other,), (Hooked('h'),), (w.P(1),), (None,), (m,),
                _set(m, 'v', [1, 2]),  # a value replaced: the keys as they were
                (m,),
                _set(m, 'extra', 0),  # a key added
                (m,),
                grow,
                (m,),
                _del(m, 'w'),
                (m,),
                _set(m, '__getattr__', lambda name: ('module __getattr__', name)),
                (m,),
                _set(m, 'w', 'back'),
                (m,),
            ],
        )

    scripted(make, expect_forms={'LOAD_ATTR_MODULE'})

    f = fresh('def f(m):\n    return m.v, m.fn\n')
    v = [1]
    m = _module('m', v=v, fn=len)
    balanced(f, (m,), [m, v, len], expect_forms={'LOAD_ATTR_MODULE'})


def test_a_module_whose_dict_was_copied_from_another() -> None:
    if not native_backend():
        return

    # a dict cleared and updated from another takes its keys, version and all - and is not marked shared, as the
    # one the specializer saw is: the guard of that is this engine's own (attr.guard_shared)
    def make() -> Script:
        m = _module('m', v=1, w='two')
        copy = _module('copy')

        def clone() -> None:
            copy.__dict__.clear()
            copy.__dict__.update(m.__dict__)
            copy.v = 'the copy'

        return Script(
            fresh('def f(m):\n    return m.v, m.w\n'),
            [(m,)],
            [clone, (copy,), (m,), (copy,), _set(copy, 'more', 1), (copy,), (m,)],
        )

    scripted(make, expect_forms={'LOAD_ATTR_MODULE'})

    # ... and that guard is what the copy's reads miss: the interpreter's own fast path takes them
    m = _module('m', v=1, w='two')
    f = fresh('def f(m):\n    return m.v, m.w\n')
    warm(f, [(m,)])
    copy = _module('copy')
    copy.__dict__.clear()
    copy.__dict__.update(m.__dict__)
    copy.v = 'the copy'
    sites = sites_of(f, 'LOAD_ATTR')
    before = counters(f, sites)
    for _ in range(20):
        assert f(copy) == ('the copy', 'two')
    assert counters(f, sites) == before
    with rote_session():
        compiled(f, (m,))
        assert wait_jit_idle()
        state = (counters(f, sites), get_code_state(f)['deopts'])
        for _ in range(20):
            assert f(m) == (1, 'two')
        assert (counters(f, sites), get_code_state(f)['deopts']) == state
        assert f(copy) == ('the copy', 'two')
        assert (counters(f, sites), get_code_state(f)['deopts']) != state


def test_an_attribute_in_the_instance_dict() -> None:
    if not native_backend():
        return

    # (the specializer takes a name for this form only if the keys the type's instances share have it: a5 and x do)
    def make() -> Script:
        w = _world()
        o = w.big(w.P(1))
        reordered = w.P(2)
        reordered.__dict__[1] = 'a key that is no str'
        del reordered.x
        reordered.a5 = 'a5 first'
        reordered.x = 'x second'
        replaced = w.big(w.P(3))
        replaced.__dict__ = {'a5': 'replaced', 'x': 0}
        emptied = w.big(w.P(4))
        emptied.__dict__.clear()
        return Script(
            fresh('def f(o):\n    return o.a5, o.x\n'),
            [(o,), (w.big(w.P('a')),)],
            [
                (reordered,), (replaced,), (emptied,), (w.P(6),), (w.big(w.Q(7)),), (w.S(8),), (None,), (o,),
                _set(o, 'a5', 'stored'),
                (o,),
                _del(o, 'a5'),
                (o,),
                _set(o, 'a5', 'again'),  # (the name's entry is another one now)
                (o,),
                _set(w.P, 'a5', property(lambda self: 'property')),
                (o,),
            ],
        )

    scripted(make, expect_forms={'LOAD_ATTR_WITH_HINT'})

    w = _world()
    v = [1]
    o = w.big(w.P(v))
    o.a5 = v
    f = fresh('def f(xs):\n    return xs[0].a5, xs[0].x\n')
    balanced(f, ([o],), [o, v], expect_forms={'LOAD_ATTR_WITH_HINT'})


def test_an_instance_dict_of_another_thread() -> None:
    if not native_backend():
        return
    # A dict is read without its lock only if it is this thread's own, or marked shared - which the first read made
    # the long way marks it. The interpreter's guard, and it misses the same once.
    w = _world()
    o = w.big(w.P(1))
    made: list[ta.Any] = []
    ready, done = threading.Event(), threading.Event()

    def make() -> None:
        made.extend(w.big(w.P(i)) for i in (2, 3))
        ready.set()
        done.wait()  # (alive for as long as its instances are read: a thread that has exited owns nothing)

    t = threading.Thread(target=make)
    t.start()
    try:
        ready.wait()
        f = fresh('def f(o):\n    return o.a5, o.x\n')
        warm(f, [(o,)])
        sites = sites_of(f, 'LOAD_ATTR')
        before = counters(f, sites)
        assert f(made[0]) == (5, 2)
        assert counters(f, sites) != before
        before = counters(f, sites)
        assert f(made[0]) == (5, 2)
        assert counters(f, sites) == before
        warm(f, [(o,)])
        with rote_session():
            compiled(f, (o,))
            assert wait_jit_idle()
            state = (counters(f, sites), get_code_state(f)['deopts'])
            for _ in range(20):
                assert f(o) == (5, 1)
            assert (counters(f, sites), get_code_state(f)['deopts']) == state
            assert f(made[1]) == (5, 3)
            assert (counters(f, sites), get_code_state(f)['deopts']) != state
            state = (counters(f, sites), get_code_state(f)['deopts'])
            assert f(made[1]) == (5, 3)
            assert (counters(f, sites), get_code_state(f)['deopts']) == state
    finally:
        done.set()
        t.join()


##
# stores


def test_a_store_to_an_inline_value() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world()
        with_dict = w.P(1)
        vars(with_dict)  # (its dict made: the values still the instance's, a store goes through the dict)
        detached = w.P(2)
        detached.__dict__[1] = 2

        def setter(self: ta.Any, v: ta.Any) -> None:
            self.__dict__['the setter got'] = v

        return Script(
            # (`look` makes the instance's dict, after which its stores are no longer this form's)
            fresh('def f(o, v, look=True):\n    o.y = (v, v)\n    o.x = v\n'
                  '    return o.x, o.y, list(vars(o).items()) if look else None\n'),
            [(w.P(1), 2, False), (w.P('a'), None, False), (w.P(3), [1], False)],
            [
                (w.Q(4), 5), (with_dict, 6), (detached, 7), (w.big(w.Q(8)), 9), (w.S(10), 11), (None, 12),
                (w.PSetattr(13), 14),
                # no value there yet: the names join the instance's insertion order, y before x
                (w.P.__new__(w.P), 15), (w.P(1), 16),
                _set(w.P, 'x', property(lambda self: 'property', setter)),
                (w.P.__new__(w.P), 17),
                _del(w.P, 'x'),
                (w.P(18), 19),
            ],
        )

    scripted(make, expect_forms={'STORE_ATTR_INSTANCE_VALUE'})


_DATACLASSES = """
import dataclasses as dc

@dc.dataclass
class D:
    x: int
    y: int = 0

@dc.dataclass(frozen=True)
class F:
    x: int
    y: int = 0

@dc.dataclass(slots=True)
class DS:
    x: int
    y: int = 0
"""


def test_a_store_to_a_dataclass_field() -> None:
    if not native_backend():
        return
    # (x: the specializer takes no store to a name the class has a value for - a field's default)
    src = 'def f(o, v):\n    o.x = o.y + v\n    return o.x, o.y, repr(o)\n'

    def make() -> Script:
        w = _world(_DATACLASSES)
        return Script(
            fresh(src),
            [(w.D(1), 2), (w.D(3, 4), 5)],
            [(w.F(1), 2), (w.DS(1), 2), (w.D('a', 'b'), 'c'), (w.D(1), None)],
        )

    scripted(make, expect_forms={'STORE_ATTR_INSTANCE_VALUE', 'LOAD_ATTR_INSTANCE_VALUE'})

    def slots() -> Script:
        w = _world(_DATACLASSES)
        return Script(
            fresh(src),
            [(w.DS(1), 2), (w.DS(3, 4), 5)],
            [(w.F(1), 2), (w.D(1), 2), (w.DS('a', 'b'), 'c'), (w.DS(1), None)],
        )

    scripted(slots, expect_forms={'STORE_ATTR_SLOT', 'LOAD_ATTR_SLOT'})


def test_a_store_to_a_slot() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world()
        unset = w.S.__new__(w.S)
        got: list[ta.Any] = []
        return Script(
            fresh('def f(o, v):\n    o.x = v\n    return o.x\n'),
            [(w.S(1), 2), (w.S('a'), None), (w.S(3), [1])],
            [
                (unset, 4), (w.SSub(5), 6), (w.P(7), 8), (None, 9), (w.S(10), 11),
                _set(w.S, 'x', property(lambda self: ('property', tuple(got)), lambda self, v: got.append(v))),
                (w.S.__new__(w.S), 12), (w.S.__new__(w.S), 13),
            ],
        )

    scripted(make, expect_forms={'STORE_ATTR_SLOT'})


def test_stores_move_one_reference() -> None:
    if not native_backend():
        return
    w = _world()
    p, s = w.P(1), w.S(2)
    a, b = [1], [2]
    # the value stored: one the stack owns (an item), and one it borrows (an argument); the old value released
    f = fresh('def f(xs, vs, v):\n    xs[0].x = vs[0]\n    xs[1].x = vs[1]\n    xs[0].x = v\n    xs[1].x = v\n')
    balanced(f, ([p, s], [a, b], a), [p, s, a, b], expect_forms={'STORE_ATTR_INSTANCE_VALUE', 'STORE_ATTR_SLOT'})


def test_a_store_whose_old_value_stores_again_as_it_dies() -> None:
    if not native_backend():
        return

    # The old value's __del__ runs inside the store. Here it stores to the same attribute - dropping the object's
    # reference to the value just stored - and collects: nothing the frame still shows may have been freed by then.
    def make() -> Script:
        log: list[ta.Any] = []

        class Loud:
            def __init__(self, owner: ta.Any, tag: ta.Any) -> None:
                self.owner = owner
                self.tag = tag

            def __del__(self) -> None:
                log.append(('del', self.tag))
                self.owner.x = ('from __del__', self.tag)
                gc.collect()

        w = _world()

        def arm(o: ta.Any, tag: ta.Any) -> ta.Any:
            o.x = Loud(o, tag)
            return o

        def told(_p: ta.Any, _s: ta.Any, _n: ta.Any) -> None:
            raise RuntimeError(list(log))  # (what the two worlds' finalizers did, where the script compares it)

        return Script(
            fresh('def f(p, s, n, tell=None):\n    if tell:\n        tell(p, s, n)\n    p.x = [n]\n    s.x = [n, n]\n'
                  '    return p.x, s.x\n'),
            [(w.P(1), w.S(1), 1)],
            [
                (arm(w.P(0), 'p1'), arm(w.S(0), 's1'), 3), (arm(w.P(0), 'p2'), arm(w.S(0), 's2'), 4),
                (w.P(0), w.S(0), 5),
                (None, None, 6, told),
            ],
        )

    scripted(make, expect_forms={'STORE_ATTR_INSTANCE_VALUE', 'STORE_ATTR_SLOT'})


##
# super


_SUPER = """
import sys

class A:
    a = 1

    @property
    def p(self):
        return ('A.p', self.tag)

    @property
    def line(self):
        return sys._getframe(1).f_lineno

    def m(self):
        return ('A.m', self.tag)

class B(A):
    a = 2

    def __init__(self, tag):
        self.tag = tag

    def get(self, missing=False):
        if missing:
            return super().nothing
        return super().a, super().p, super().m()

    def where(self):
        before = self.tag
        here = super().line
        return before, here

class C(B):
    a = 3

class Mid(A):
    a = 'mid'

class D(B, Mid):
    pass

def explicit(cls, xs):
    return super(cls, xs[0]).a
"""


def test_an_attribute_through_super() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world(_SUPER)

        def shadow_super() -> None:
            w.B.get.__globals__['super'] = lambda *args: types.SimpleNamespace(a='not super', p=0, m=lambda: 0)

        return Script(
            w.B.get,
            [(w.B(1),), (w.B('a'),), (w.B(2), True)],  # (the lookup that raises is specialized like the others)
            [
                (w.C(2),), (w.D(3),), (w.D(3), True), (5,), (w.B(5),),
                _set(w.A, 'a', 'changed'),
                (w.B(6),), (w.D(7),),
                _set(w.A, 'p', 'no property now'),
                (w.B(8),),
                _set(w.A, 'nothing', 'something'),
                (w.B(9), True),
                shadow_super,
                (w.B(10),),
            ],
        )

    scripted(make, expect_forms={'LOAD_SUPER_ATTR_ATTR'})

    def where() -> Script:  # what the lookup runs sees the frame at this instruction: the getter reads its line
        w = _world(_SUPER)
        return Script(w.B.where, [(w.B(1),), (w.B('a'),)], [(w.C(2),)])

    scripted(where, expect_forms={'LOAD_SUPER_ATTR_ATTR'})

    def explicit() -> Script:  # super(cls, obj): the class any object, the instance a reference the stack owns
        w = _world(_SUPER)
        return Script(
            w.explicit,
            [(w.B, [w.B(1)]), (w.B, [w.C(2)])],
            [(5, [w.B(3)]), (w.B, [5]), (w.A, [w.B(4)]), (w.C, [w.C(5)]), (w.C, [w.B(6)]), (w.B, [w.D(7)])],
        )

    scripted(explicit, expect_forms={'LOAD_SUPER_ATTR_ATTR'})

    w = _world('class A:\n    a = [1]\nclass B(A):\n    def get(self):\n        return super().a\n')
    b = w.B()
    balanced(w.B.get, (b,), [b, w.A.a, w.A, w.B], expect_forms={'LOAD_SUPER_ATTR_ATTR'})
    w = _world(_SUPER)
    b = w.B(1)
    balanced(w.explicit, (w.B, [b]), [b, w.B, w.A], expect_forms={'LOAD_SUPER_ATTR_ATTR'})


_SUPER_CALLS = """
class A:
    def m(self, x=0):
        return ('A.m', self.tag, x)

    @staticmethod
    def s(x=0):
        return ('A.s', x)

    @classmethod
    def c(cls, x=0):
        return ('A.c', cls.__name__, x)

    @property
    def p(self):
        return lambda x=0: ('A.p', self.tag, x)

    data = len

class B(A):
    def __init__(self, tag):
        self.tag = tag

    def m(self, x=0):
        return super().m(x), super().s(x), super().c(x), super().p(x), super().data('abc')

    def missing(self):
        return super().nothing()

    def chain(self, xs):
        return [super().m(x) for x in xs]

class C(B):
    pass

class Own(B):
    # reads its attributes its own way: the lookup is not asked whether it found a method, and binds what it found
    def __getattribute__(self, name):
        return object.__getattribute__(self, name)

def explicit(cls, xs):
    return super(cls, xs[0]).m(xs[1])
"""


def test_a_method_called_through_super() -> None:
    if not native_backend():
        return

    def make() -> Script:
        w = _world(_SUPER_CALLS)

        def shadow_super() -> None:
            w.B.m.__globals__['super'] = lambda *args: types.SimpleNamespace(
                m=lambda x: 'not super', s=lambda x: 0, c=lambda x: 0, p=lambda x: 0, data=len)

        return Script(
            w.B.m,
            # a method (self kept as its self), a static method, a class method, a property's value, a builtin: of
            # the five only the first is found as a method
            [(w.B(1),), (w.B('a'), 5)],
            [
                (w.C(2), 3), (w.Own(4), 5), (5,), (w.B(6),),
                _set(w.A, 'm', lambda self, x=0: ('rebound', x)),
                (w.B(7), 8),
                _set(w.A, 's', 'no method now'),
                (w.B(9),),
                shadow_super,
                (w.B(10), 11),
            ],
        )

    scripted(make, expect_forms={'LOAD_SUPER_ATTR_METHOD'})

    def missing() -> Script:  # the lookup that raises leaves with the three of them still on the stack
        w = _world(_SUPER_CALLS)
        return Script(
            w.B.missing,
            [(w.B(1),), (w.B(2),)],
            [(w.C(3),), _set(w.A, 'nothing', lambda self: 'now'), (w.B(4),)],
        )

    scripted(missing, expect_forms={'LOAD_SUPER_ATTR_METHOD'})

    def explicit() -> Script:  # super(cls, obj).m(x): the class any object, the instance a reference the stack owns
        w = _world(_SUPER_CALLS)
        return Script(
            w.explicit,
            [(w.B, [w.B(1), 2]), (w.B, [w.C(3), 4])],
            [(5, [w.B(3), 0]), (w.B, [5, 0]), (w.A, [w.B(4), 0]), (w.C, [w.Own(5), 6]), (w.C, [w.B(6), 0])],
        )

    scripted(explicit, expect_forms={'LOAD_SUPER_ATTR_METHOD'})

    # the references: self moved to the method's self or closed, the class and super closed, the method owned
    w = _world(_SUPER_CALLS)
    b = w.B(1)
    balanced(w.B.m, (b, 2), [b, w.A.m, w.A.__dict__['s'], w.A, w.B], expect_forms={'LOAD_SUPER_ATTR_METHOD'})
    w = _world(_SUPER_CALLS)
    b, own = w.B(1), w.Own(2)
    balanced(w.explicit, (w.B, [b, 3]), [b, w.B, w.A, w.A.m], expect_forms={'LOAD_SUPER_ATTR_METHOD'})
    balanced(w.explicit, (w.B, [own, 3]), [own, w.B, w.A, w.A.m], expect_forms={'LOAD_SUPER_ATTR_METHOD'})
    w = _world(_SUPER_CALLS)
    b = w.B(1)
    balanced(w.B.chain, (b, [1, 2, 3]), [b, w.A.m, w.A, w.B], expect_forms={'LOAD_SUPER_ATTR_METHOD'})


##
# several threads, and one changing what the guards read


def test_threads_reading_while_the_class_changes() -> None:
    if not native_backend():
        return
    w = _world()
    f = fresh(
        'def f(p, s, e, c):\n'
        '    return p.m(), s.m(), e.m(), p.M, s.M, c.M, c.plain()\n')
    p, s, e = w.P(1), w.S(2), w.E(3)
    p_m, s_m, other_m = w.P.m, w.S.m, w.other_m
    p_plain = w.P.plain

    def other_plain() -> str:
        return 'other plain'

    def work() -> None:
        got = f(p, s, e, w.P)
        assert got[0] in {('P.m', 1), ('other', 1), 'shadow'}, got
        assert got[1] in {('S.m', 2), ('other', 2)}, got
        assert got[2] in {('E.m', (3,)), 'shadow'}, got
        assert got[3] in {math, sys, 'shadow M'}, got
        assert got[4] in {math, sys}, got
        assert got[5] in {math, sys}, got
        assert got[6] in {'P.plain', 'other plain'}, got

    n = 0

    def mutate() -> None:
        nonlocal n
        n += 1
        k = n % 8
        if k == 0:
            w.P.m = other_m
            w.S.m = other_m
        elif k == 1:
            w.P.M = sys
            w.S.M = sys
        elif k == 2:
            p.m = lambda: 'shadow'
            e.m = lambda: 'shadow'
        elif k == 3:
            w.P.plain = other_plain
            p.M = 'shadow M'
        elif k == 4:
            w.P.m = p_m
            w.S.m = s_m
        elif k == 5:
            w.P.M = math
            w.S.M = math
            del p.M
        elif k == 6:
            del p.m
            del e.m
        else:
            w.P.plain = p_plain

    for _ in range(40):
        work()
    with rote_session():
        hammer(work, mutate)


def test_threads_reading_and_storing_while_the_instance_changes() -> None:
    if not native_backend():
        return
    w = _world()
    m = _module('m', v=0)
    f = fresh(
        'def f(h, m, v):\n'
        '    p = h[0]\n'
        '    s = h[1]\n'
        '    d = h[2]\n'
        '    p.x = v\n'
        '    s.x = v\n'
        '    d.a5 = v\n'
        '    return p.x, s.x, d.a5, m.v\n')
    held = [w.P(0), w.S(0), w.big(w.P(0))]
    values = [(i, str(i)) for i in range(16)]  # (objects with reference counts, not immortal small ints)
    ok = {*values, 0, 5}

    k = 0

    def work() -> None:
        nonlocal k
        k += 1
        try:
            got = f(held, m, values[k % len(values)])
        except AttributeError:
            return  # (a name deleted between the store and the read)
        for g in got:
            assert g in ok, got

    def clear() -> None:
        held[:] = [w.P(0), w.S(0), w.big(w.P(0))]
        m.v = 0
        gc.collect()

    n = 0

    def mutate() -> None:
        nonlocal n
        n += 1
        j = n % 8
        if j == 0:
            vars(held[0])  # the instance's dict made: its stores are the dict's from here
        elif j == 1:
            try:
                del held[0].x
            except AttributeError:
                pass
        elif j == 2:
            try:
                del held[1].x
            except AttributeError:
                pass
        elif j == 3:
            m.v = values[n % len(values)]
            setattr(m, f'n{n % 97}', n)  # the module's keys, and now and then their size
        elif j == 4:
            try:
                del held[2].a5
            except AttributeError:
                pass
            try:
                delattr(m, f'n{(n + 50) % 97}')
            except AttributeError:
                pass
        elif j == 5:
            held[2].a5 = values[n % len(values)]
            setattr(held[2], f'b{n % 13}', n)
        elif j == 6:
            held[0] = w.P(0)  # an instance with inline values again
        else:
            held[1] = w.S(0)

    for _ in range(40):
        work()
    clear()
    before = [sys.getrefcount(v) for v in values]
    with rote_session():
        hammer(work, mutate)
    clear()
    after = [sys.getrefcount(v) for v in values]
    assert after == before, (before, after)
