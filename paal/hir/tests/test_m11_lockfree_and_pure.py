# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""M11: lock-free pure dict/method probes, cold IsInstanceKnown, property setters, bytes[i], Enum ==/in, issubclass."""
import abc
import enum
import threading
import typing as ta
import weakref

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class _Color(enum.Enum):
    RED = 'r'
    GREEN = 'g'
    BLUE = 'b'


class _Base:
    pass


class _Sub(_Base):
    pass


class _CustomAbc(abc.ABC):
    @abc.abstractmethod
    def marker(self):
        raise NotImplementedError

    @classmethod
    def __subclasshook__(cls, sub):
        if cls is _CustomAbc and hasattr(sub, '_marker'):
            return True
        return NotImplemented


class _VirtualSub:
    _marker = True


class _PropBox:
    def __init__(self, target=None):
        self._ref = None
        self._log = []
        if target is not None:
            self.target = target

    @property
    def target(self):
        return self._ref() if self._ref is not None else None

    @target.setter
    def target(self, obj):
        if obj is None:
            raise ValueError('none target')
        self._ref = weakref.ref(obj)
        self._log.append(1)


class _Holder:
    pass


class _ClassValAndMethod:
    MODE = _Color.RED

    class Inner:
        def __init__(self, x):
            self.x = x

    @classmethod
    def make_pair(cls, v):
        return (cls.__name__, v)


class _FrozenBox:
    a: ta.Any
    b: ta.Any

    def __init__(self, a, b):
        object.__setattr__(self, 'a', a)
        object.__setattr__(self, 'b', b)

    def __setattr__(self, name, value):
        raise AttributeError('frozen')


class _ListSub(list):
    pass


def _inner_isinstance(x):
    if isinstance(x, _Holder):
        return 1
    if isinstance(x, list):
        return 2
    return 0


def test_lockfree_dict_and_cold_isinstance_known() -> None:
    d_str = {'a': 10, 'b': 20}
    d_type = {int: 1, str: 2, _Base: 3}
    # Share dicts across threads so _PyObject_GC_IS_SHARED is set on them.
    shared_str: dict[str, int] = {'x': 42, 'y': 99}
    shared_type: dict[type, int] = {int: 7, _Sub: 8}

    def reader() -> None:
        assert shared_str['x'] == 42
        assert shared_type[int] == 7

    t = threading.Thread(target=reader)
    t.start()
    t.join()

    def probe_dicts(d, k):
        return (k in d, d.get(k, -1))

    def call_spliced_isinstance(x):
        return _inner_isinstance(x)

    check(
        probe_dicts,
        [(d_str, 'a'), (d_str, 'z'), (d_str, 1), (shared_str, 'x'), (shared_str, 'z'),
         (d_type, int), (d_type, float), (shared_type, _Sub), (shared_type, float)],
    )
    check(call_spliced_isinstance, [(_Holder(),), ([1, 2],), (_ListSub([3]),), ('other',)])
    with hir_session():
        drive(call_spliced_isinstance, [(_Holder(),), ([1, 2],), (_ListSub([3]),), ('other',)])
        g = graph_of(call_spliced_isinstance)
        assert 'IsInstanceKnown' in g and 'Call ' not in g, g


def test_property_setter_bytes_enum_classval_classmethod_and_setattr() -> None:
    def set_prop(box, obj):
        box.target = obj
        return box.target is obj

    def set_prop_nested_inner(box, obj):
        box.target = obj
        return len(box._log)

    def set_prop_nested(box, obj):
        try:
            return set_prop_nested_inner(box, obj)
        except ValueError:
            return -1

    def byte_at(b, i):
        return b[i] + b[-1]

    def enum_eq_and_in(c1, c2):
        return (c1 == c2, c1 != c2, c1 in (_Color.RED, _Color.BLUE), c2 not in (_Color.GREEN, _Color.BLUE))

    def class_val_and_cm(obj, x):
        return (obj.MODE, obj.Inner(x).x, obj.make_pair(x))

    def dict_items_sum(d):
        total = 0
        for k, v in d.items():
            total += len(k) + v
        return total

    def make_frozen_standalone(a, b):
        inst = object.__new__(_FrozenBox)
        _FrozenBox.__init__(inst, a, b)
        return (inst.a, inst.b)

    h1, h2 = _Holder(), _Holder()
    check(set_prop, [lambda: (_PropBox(), h1), lambda: (_PropBox(), h2), lambda: (_PropBox(), None)])
    check(set_prop_nested, [lambda: (_PropBox(), h1), lambda: (_PropBox(), None)])
    check(byte_at, [(b'abc', 0), (b'abc', 2), (b'abc', 10)])
    check(enum_eq_and_in, [
        (_Color.RED, _Color.RED), (_Color.RED, _Color.GREEN), (_Color.BLUE, _Color.GREEN),
    ])
    check(class_val_and_cm, [(_ClassValAndMethod(), 5), (_ClassValAndMethod(), 9)])
    check(dict_items_sum, [({'a': 1, 'b': 2},), ({},)])
    check(make_frozen_standalone, [(3, 4), ('x', 'y')])

    with hir_session():
        drive(set_prop, [lambda: (_PropBox(), h1), lambda: (_PropBox(), h2)])
        g_set = graph_of(set_prop)
        assert 'StoreField' in g_set and 'Generic STORE_ATTR' not in g_set, g_set

        drive(byte_at, [(b'abc', 0), (b'abc', 1)])
        g_byte = graph_of(byte_at)
        assert 'BytesItem' in g_byte, g_byte

        drive(enum_eq_and_in, [(_Color.RED, _Color.RED), (_Color.RED, _Color.GREEN)])
        g_enum = graph_of(enum_eq_and_in)
        assert 'IsSame' in g_enum and 'Contains' in g_enum and 'Generic COMPARE_OP' not in g_enum, g_enum

        drive(class_val_and_cm, [(_ClassValAndMethod(), 5)])
        g_cv = graph_of(class_val_and_cm)
        assert 'Generic LOAD_ATTR' not in g_cv, g_cv

        drive(dict_items_sum, [({'a': 1, 'b': 2},)])
        g_di = graph_of(dict_items_sum)
        assert 'VirtualDictIter' in g_di and 'DictIterVal' in g_di, g_di

        drive(make_frozen_standalone, [(1, 2), (3, 4)], until=_FrozenBox.__init__)
        g_init = graph_of(_FrozenBox.__init__)
        assert 'StoreField' in g_init and 'Call ' not in g_init, g_init


def test_issubclass_top_level_and_spliced() -> None:
    def checked_sub(sub, spec):
        if not issubclass(sub, spec):
            raise TypeError('bad')
        return sub

    def caller(sub, spec):
        try:
            return checked_sub(sub, spec)
        except TypeError:
            return None

    def direct(sub, spec):
        return issubclass(sub, spec)

    check(direct, [
        (_Sub, _Base), (_Base, _Sub), (_Sub, (_Base, int)), (int, (_Base, str)),
        (_VirtualSub, _CustomAbc), (_Base, _CustomAbc), (123, _Base),
    ])
    check(caller, [
        (_Sub, _Base), (_Base, _Sub), (_VirtualSub, _CustomAbc), (_Base, _CustomAbc), (123, _Base),
    ])
    with hir_session():
        drive(caller, [(_Sub, _Base), (_VirtualSub, _CustomAbc)])
        g_call = graph_of(caller)
        assert 'IsSubclassKnown' in g_call, g_call
