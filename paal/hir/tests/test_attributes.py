# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Attribute reads the engine types itself (paal.hir.lifting.attributes), shape by shape: an instance's value behind a
class default, a NamedTuple's field, a callable kept in an attribute and called, a class's own attribute and its
methods called off the class, a class's constant read through an instance. Each is held to the interpreter - on the
typical objects, on the ones that make its guards fail, and with every guard forced to fail - and each is seen to be
typed: no LOAD_ATTR is left for the built-in tier's lowering.
"""
import enum
import sys
import types
import typing as ta

import pytest

from ... import get_code_state
from ... import get_compiled_metadata
from ...testing import wait_jit_idle
from ...utils import dataclasses as dc
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class State(enum.Enum):
    NEW = 1
    DONE = 2


class Conf:
    limit = 10  # a plain default: an instance that never set its own reads this
    state = State.NEW  # a default whose type could gain a `__set__`

    def __init__(self, limit=None, state=None):
        self.name = 'c'
        if limit is not None:
            self.limit = limit
        if state is not None:
            self.state = state


class Other:
    limit = -1
    state = None

    def __init__(self):
        self.limit = 7
        self.state = State.DONE


class Point(ta.NamedTuple):
    x: int
    y: int


class Short(tuple):  # (a tuple subclass with a field its instances may be too short for)
    __slots__ = ()
    x = Point.x
    y = Point.y


class Handler:
    LIMIT = 100

    def __init__(self, fn):
        self.fn = fn

    @classmethod
    def make(cls, k):
        return cls.LIMIT + k

    @staticmethod
    def twice(k):
        return k * 2

    def plain(self, k):
        return self.LIMIT - k

    def limited(self, k):
        return min(k, self.LIMIT)


class Sub(Handler):
    LIMIT = 5


def _neg(x):
    return -x


def _inc(x):
    return x + 1


def read_default(c):
    return c.limit + 1


def read_enum_default(c):
    return c.state


def read_tuple(p):
    return p.x * 10 + p.y


def call_value(h, k):
    return h.fn(k) + 1


def read_class_attr():
    return Handler.LIMIT + 1


def read_enum_member():
    return State.DONE


def read_off(cls):
    return cls.LIMIT


def call_classmethod(k):
    return Handler.make(k)


def call_staticmethod(k):
    return Handler.twice(k) + 1


def call_function_off_class(h, k):
    return Handler.plain(h, k)


def read_through_instance(h, k):
    return h.LIMIT + k


def _too_short():
    return Short((1,))


def _shadowing():
    h = Handler(_neg)
    h.LIMIT = 3  # (an instance value over the class's constant)
    return h


CASES = [
    (read_default, [(Conf(5),)], [(Conf(),), (Conf(2.5),), (Other(),), (None,)]),
    (read_enum_default, [(Conf(state=State.DONE),)], [(Conf(),), (Other(),), (3,)]),
    (read_tuple, [(Point(3, 4),)], [(Point(2.5, 1),), (_too_short,), ((1, 2),), (Other(),)]),  # type: ignore[arg-type]
    (call_value, [(Handler(_neg), 3)], [(Handler(_inc), 3), (Handler(len), 'ab'), (Handler(None), 1), (Other(), 1)]),
    (read_class_attr, [()], []),
    (read_enum_member, [()], []),
    (read_off, [(Handler,)], [(Sub,), (Other,), (Handler(_neg),)]),
    (call_classmethod, [(3,)], [(2.5,), ('a',)]),
    (call_staticmethod, [(3,)], [(2.5,), ('a',)]),
    (call_function_off_class, [(Handler(_neg), 3)], [(Sub(_neg), 3), (Other(), 3)]),
    (read_through_instance, [(Handler(_neg), 3)], [(Sub(_neg), 3), (_shadowing, 3), (Other(), 3)]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), CASES, ids=[c[0].__name__ for c in CASES])
def test_the_read_is_the_interpreters_on_every_way_out(fn, typical, others) -> None:
    check(fn, typical, others)


@pytest.mark.parametrize(('fn', 'typical', 'others'), CASES, ids=[c[0].__name__ for c in CASES])
def test_the_read_is_typed(fn, typical, others) -> None:
    with hir_session():
        drive(fn, typical)
        graph = graph_of(fn)
    assert 'LOAD_ATTR' not in graph, graph


def test_a_class_changed_under_a_typed_read_is_seen() -> None:
    # every guard is on what the plan read: change it, and the read is the interpreter's until a recompile
    class Box:
        size = 1

        def __init__(self, own):
            if own:
                self.size = 2

    def read(b):
        return b.size

    with hir_session():
        drive(read, [(Box(True),)])
        assert 'LOAD_ATTR' not in graph_of(read)
        own, bare = Box(True), Box(False)
        assert [read(own), read(bare)] == [2, 1]
        Box.size = 50  # (the default an instance without its own reads)
        assert [read(own), read(bare)] == [2, 50]
        # (a data descriptor: it wins over the instance's value)
        Box.size = property(lambda self: 99)  # type: ignore[assignment]
        assert [read(own), read(bare)] == [99, 99]
        del Box.size
        assert read(own) == 2
        with pytest.raises(AttributeError):
            read(bare)


def test_a_class_attribute_rebound_under_a_typed_read_is_seen() -> None:
    class K:
        LIMIT = 1

        @classmethod
        def make(cls, k):
            return k + cls.LIMIT

    def attr(cls):
        return cls.LIMIT

    def call(cls, k):
        return cls.make(k)

    with hir_session():
        drive(attr, [(K,)])
        drive(call, [(K, 1)])
        assert 'LOAD_ATTR' not in graph_of(attr)
        assert [attr(K), call(K, 1)] == [1, 2]
        K.LIMIT = 10
        assert [attr(K), call(K, 1)] == [10, 11]
        K.make = staticmethod(lambda k: -k)  # type: ignore[method-assign]
        assert call(K, 1) == -1


##
# a value made on first use and kept: its absence is expected, and is not an exception


_LAZY_SRC = """
class Lazy:
    def __init__(self, n):
        self.n = n

    def value(self):
        try:
            return self._value
        except AttributeError:
            pass
        v = self._value = self.n * 2
        return v

    def peek(self, default):
        try:
            return self._value
        except AttributeError:
            return default


def lazy_value(x):
    return x.value()


def lazy_peek(x, d):
    return x.peek(d)


def lazy_inline(x, d):
    try:
        v = x._value
    except AttributeError:
        v = d
    return v, d
"""


def _lazy():
    ns: dict = {'__name__': 'paal_hir_lazy'}
    exec(compile(_LAZY_SRC, '<hir-lazy>', 'exec'), ns)  # noqa: S102
    return ns


def _filled(ns):
    x = ns['Lazy'](3)
    x.value()
    return x


def test_an_absent_value_under_except_attribute_error_is_the_handlers_body_and_no_exception() -> None:
    ns = _lazy()
    lazy = ns['Lazy']
    cases: list[tuple[ta.Any, list, list]] = [
        (lazy.value, [(lambda: (lazy(4),)), (lambda: (_filled(ns),))], [(lambda: (lazy(2.5),)), (lambda: (object(),))]),
        (lazy.peek, [(lambda: (lazy(4), 'd')), (lambda: (_filled(ns), 'd'))], [(lambda: (lazy(1), None))]),
        (ns['lazy_inline'], [(lambda: (lazy(4), 'd')), (lambda: (_filled(ns), 'd'))], [(lambda: (3, 'd'))]),
    ]
    for fn, typical, others in cases:
        check(fn, typical, others)


def test_the_elided_raise_makes_no_exception_and_takes_no_frame_object() -> None:
    ns = _lazy()
    lazy, peek = ns['Lazy'], ns['Lazy'].peek
    with hir_session():
        drive(peek, [(lazy(1), 0), (_filled(ns), 0)])
        graph = graph_of(peek)
        assert 'LOAD_ATTR' not in graph and 'or land in' in graph, graph
        before = get_code_state(peek)['deopts']
        for _ in range(300):
            assert peek(lazy(1), 'd') == 'd'
            assert peek(_filled(ns), 'd') == 6
        # nothing left for the interpreter, and nothing made the compile give up the frame
        assert get_code_state(peek)['deopts'] == before
        md = get_compiled_metadata(peek) or {}
        assert md.get('kind') == 'hir' and not md.get('observed') and not md.get('despecialized'), md


def test_a_handler_that_can_see_the_exception_is_raised_into() -> None:
    def named(x):
        try:
            return x.missing
        except AttributeError as e:
            return type(e).__name__, e.name

    def reraised(x):
        try:
            return x.missing
        except AttributeError:
            raise ValueError('no') from None

    class Bare:
        def __init__(self):
            self.other = 1

    check(named, [(lambda: (Bare(),))], [(lambda: (3,))])
    check(reraised, [(lambda: (Bare(),))], [(lambda: (3,))])


def test_an_elided_raise_leaves_the_exception_being_handled_as_it_was_and_counts_right() -> None:
    ns = _lazy()
    lazy, peek = ns['Lazy'], ns['Lazy'].peek
    absent = lazy(1)
    with hir_session():
        drive(peek, [(lazy(1), 0), (_filled(ns), 0)])
        assert 'or land in' in graph_of(peek)
        # under an outer handled exception: that exception is still the one being handled afterwards
        seen: list = []
        try:
            raise ValueError('outer')
        except ValueError as outer:
            for _ in range(50):
                seen.append((peek(absent, 'd'), sys.exc_info()[1] is outer))
        assert seen == [('d', True)] * 50
        assert sys.exc_info()[1] is None
        # ... and with none
        for _ in range(50):
            assert peek(absent, 'd') == 'd'
            assert sys.exc_info() == (None, None, None)
        before = sys.getrefcount(absent)
        for _ in range(500):
            peek(absent, None)
        assert sys.getrefcount(absent) == before


def test_attribute_error_rebound_in_the_module_is_raised_for_real() -> None:
    ns = _lazy()
    lazy, peek = ns['Lazy'], ns['Lazy'].peek
    absent = lazy(1)
    with hir_session():
        drive(peek, [(lazy(1), 0), (_filled(ns), 0)])
        assert 'or land in' in graph_of(peek)
        ns['AttributeError'] = KeyError  # the handler's name is now another class: the raise must escape it
        with pytest.raises(AttributeError):
            peek(absent, 'd')
        del ns['AttributeError']
        for _ in range(20):
            assert peek(absent, 'd') == 'd'


##
# a name read off a module that is itself a constant: read as a global of the module's dict is


_MODULE_SRC = """
import {helper} as helper


def call_it(x):
    return helper.inc(x)


def read_value(x):
    return x * helper.SCALE


def nested(x):
    return helper.sub.double(x) + helper.sub.OFFSET


def checked(x):
    return helper.not_none(x).real
"""

_HELPER_SRC = """
import types

SCALE = 3


def inc(x):
    return x + 1


def not_none(x):
    if x is None:
        raise ValueError('none')
    return x


sub = types.ModuleType('paal_hir_helper_sub')
sub.OFFSET = 100
sub.double = lambda x: x * 2
"""


def _module_ns(tag: str) -> tuple[ta.Any, dict]:
    name = f'paal_hir_attr_helper_{tag}'
    helper = types.ModuleType(name)
    exec(compile(_HELPER_SRC, f'<{name}>', 'exec'), helper.__dict__)  # noqa: S102
    sys.modules[name] = helper
    ns: dict = {'__name__': f'paal_hir_attr_use_{tag}'}
    exec(compile(_MODULE_SRC.format(helper=name), f'<hir-attr-use-{tag}>', 'exec'), ns)  # noqa: S102
    return helper, ns


def test_names_read_off_a_module_match_the_interpreter_on_every_way_out() -> None:
    _, ns = _module_ns('check')
    check(ns['call_it'], [(3,)], [(2.5,), ('a',)])
    check(ns['read_value'], [(4,)], [(1.5,), ('ab',), (None,)])
    check(ns['nested'], [(4,)], [(1.5,), ('ab',)])
    check(ns['checked'], [(4,)], [(None,), (2.5,)])


def test_a_modules_names_are_typed_and_a_rebinding_is_seen() -> None:
    helper, ns = _module_ns('seen')
    call_it, read_value, nested = ns['call_it'], ns['read_value'], ns['nested']
    with hir_session():
        for fn in (call_it, read_value, nested):
            drive(fn, [(4,)])
            assert 'LOAD_ATTR' not in graph_of(fn), graph_of(fn)
        assert 'Generic CALL' not in graph_of(call_it)  # (the function is a constant: its body is spliced in)
        assert [call_it(4), read_value(4), nested(4)] == [5, 12, 108]
        helper.SCALE = 10
        helper.inc = lambda x: x - 1
        helper.sub.OFFSET = 0
        assert [call_it(4), read_value(4), nested(4)] == [3, 40, 8]
        helper.sub = types.SimpleNamespace(double=lambda x: -x, OFFSET=1)
        assert nested(4) == -3
        del helper.SCALE
        with pytest.raises(AttributeError):
            read_value(4)
        helper.SCALE = 2
        assert [read_value(4) for _ in range(20)] == [8] * 20


def test_load_class_and_cached_megamorphic_getattr() -> None:
    class A:
        def __init__(self, v):
            self.val = v

    class B:
        __slots__ = ('val',)

        def __init__(self, v):
            self.val = v

    class C:
        def __init__(self, v):
            self.pad = 0
            self.val = v

    class D:
        __slots__ = ('pad', 'val')

        def __init__(self, v):
            self.pad = 0
            self.val = v

    class E:
        def __init__(self, v):
            self.a = 1
            self.b = 2
            self.val = v

    class F:
        def __init__(self, v):
            self.val = v

    class G:
        def __init__(self, v):
            self.val = v

    class Prop:
        @property
        def val(self):
            return 99

    class CustomClass:
        @property  # type: ignore[misc]
        def __class__(self):
            return int

    def get_cls(x):
        return x.__class__

    def get_val(x):
        return x.val

    objs = [A(1), B(2), C(3), D(4), E(5), F(6), G(7)]
    check(get_cls, [(o,) for o in objs], [(CustomClass(),), (123,)])
    check(get_val, [(o,) for o in objs], [(Prop(),), (object(),)])
    with hir_session():
        drive(get_cls, [(o,) for o in objs])
        gc_graph = graph_of(get_cls)
        assert 'LoadClass' in gc_graph, gc_graph
        assert get_cls(CustomClass()) is int
        drive(get_val, [(o,) for o in objs])
        assert [get_val(o) for o in objs] == [1, 2, 3, 4, 5, 6, 7]
        assert get_val(Prop()) == 99


def test_make_bound_method_and_fresh_slot_stores() -> None:
    """
    Plain-form `LOAD_ATTR` of a Python method emits `MakeBoundMethod` (monomorphic and polymorphic, including
    `@classmethod`) and respects instance shadowing & class mutation; fresh `AllocInstance` stores into `__slots__`
    are promoted to lock-free `fresh=True` direct stores.
    """

    class A:
        def __init__(self, k: int) -> None:
            self.k = k

        def op(self, x: int) -> int:
            return self.k + x

        @classmethod
        def tag(cls, x: int) -> str:
            return f'{cls.__name__}:{x}'

    class B:
        def __init__(self, k: int) -> None:
            self.k = k

        def op(self, x: int) -> int:
            return self.k * x

    def get_op(o):
        return o.op

    def get_cm(o):
        return o.tag

    ns: dict[str, object] = {}
    exec(
        'class Slotted:\n'
        '    __slots__ = ("x", "y")\n'
        '    def __init__(self, x, y):\n'
        '        self.x = x + 1\n'
        '        self.y = y\n'
        'def make_slotted(x, y):\n'
        '    return Slotted(x, y)\n',
        ns,
    )
    make_slotted: ta.Any = ns['make_slotted']

    a, b = A(10), B(3)
    a_shadow = A(10)
    a_shadow.__dict__['op'] = lambda x: x - 100

    check(get_op, [(a,), (b,)], [(a_shadow,)])
    check(get_cm, [(a,)], [(a,)])
    check(lambda x, y: (s := make_slotted(x, y), (s.x, s.y))[1], [(1, 'a'), (2, 'b')])

    with hir_session():
        drive(get_op, [(a,), (b,)])
        go_graph = graph_of(get_op)
        assert 'MakeBoundMethod' in go_graph, go_graph
        assert get_op(a)(5) == 15
        assert get_op(b)(5) == 15
        assert get_op(a_shadow)(5) == -95

        drive(get_cm, [(a,)])
        cm_graph = graph_of(get_cm)
        assert 'MakeBoundMethod' in cm_graph, cm_graph
        assert get_cm(a)(7) == 'A:7'

        drive(make_slotted, [(1, 'a'), (2, 'b')])
        ms_graph = graph_of(make_slotted)
        assert 'AllocInstance Slotted' in ms_graph and 'fresh' in ms_graph, ms_graph
        s = make_slotted(42, 'ok')
        assert (s.x, s.y) == (43, 'ok')


def test_non_data_descriptor_cold_miss_no_storm() -> None:
    """
    Non-data descriptors (e.g. `@cached_property`, instance-caching method dispatchers) whose inline slot is NULL on
    first access per fresh instance run `PyObject_GetAttr` on a cold side path without deopting or storming.
    """

    import functools  # noqa: PLC0415

    calls: list[int] = []
    seen_frames: list[int] = []
    scale = 10

    class Cached:
        def __init__(self, x: int, *, fail: bool = False, inspect_caller: bool = False) -> None:
            self.x = x
            self.fail = fail
            self.inspect_caller = inspect_caller

        @functools.cached_property
        def value(self) -> int:
            calls.append(self.x)
            if self.inspect_caller:
                seen_frames.append(sys._getframe(2).f_locals['bonus'])
            if self.fail:
                raise RuntimeError('boom')
            return self.x * 2

    class CachedMethodDescr:
        def __get__(self, obj, objtype=None):
            if obj is None:
                return self
            fn = lambda y: obj.x * scale + y  # noqa: E731
            obj.__dict__['compute'] = fn
            return fn

    class WithCachedMethod:
        compute = CachedMethodDescr()

        def __init__(self, x: int) -> None:
            self.x = x

    def read_cached(c: Cached, bonus: int) -> int:
        return c.value + bonus

    def call_cached(w: WithCachedMethod, y: int) -> int:
        return w.compute(y) + scale

    check(
        read_cached,
        [(Cached(1), 5), (Cached(2), 5)],
        [(Cached(3), 7), (Cached(4, inspect_caller=True), 9), (Cached(5, fail=True), 1)],
    )
    check(call_cached, [(WithCachedMethod(2), 3), (WithCachedMethod(4), 1)], [(WithCachedMethod(5), 6)])

    with hir_session():
        # Fresh code objects so forced-leave counts from `check(...)` above don't pollute deopt counters.
        read_fresh = types.FunctionType(read_cached.__code__.replace(), read_cached.__globals__, 'read_cached')
        call_fresh = types.FunctionType(
            call_cached.__code__.replace(), call_cached.__globals__, 'call_cached', None, call_cached.__closure__)

        # Warm on an already-cached instance so the site plans inline LoadField with cold_attr.
        warm_c = Cached(10)
        _ = warm_c.value
        md_r = drive(read_fresh, [(warm_c, 1)])
        assert md_r['kind'] == 'hir', md_r
        assert 'or getattr .value' in graph_of(read_fresh), graph_of(read_fresh)

        # 250 fresh uncached instances must NOT trigger a deopt storm or despecialize the site.
        calls.clear()
        total = 0
        for i in range(250):
            c = Cached(i)
            total += read_fresh(c, 1) + read_fresh(c, 2)
        assert len(calls) == 250
        assert total == sum(i * 4 + 3 for i in range(250))
        st_r = get_code_state(read_fresh)
        assert st_r['deopts'] == 0, st_r

        # Frame inspection & exception inside cold __get__.
        seen_frames.clear()
        assert read_fresh(Cached(7, inspect_caller=True), 11) == 25
        assert seen_frames == [11]
        with pytest.raises(RuntimeError, match='boom'):
            read_fresh(Cached(8, fail=True), 1)

        # Method-form call of a non-data descriptor + mid-__get__ global mutation.
        warm_w1, warm_w2 = WithCachedMethod(3), WithCachedMethod(4)
        _ = warm_w1.compute(0)
        _ = warm_w2.compute(0)
        md_c = drive(call_fresh, [(warm_w1, 1), (warm_w2, 2)])
        assert md_c['kind'] == 'hir', md_c
        assert 'or getattr .compute' in graph_of(call_fresh), graph_of(call_fresh)
        for i in range(200):
            w = WithCachedMethod(i)
            assert call_fresh(w, 5) == i * 10 + 5 + 10
            assert call_fresh(w, 6) == i * 10 + 6 + 10
        assert get_code_state(call_fresh)['deopts'] == 0


def test_managed_dict_overflow_attrs_and_methods_no_deopt() -> None:
    """
    Heap objects whose inline `PyDictValues` overflowed (>32 attributes, or replaced `__dict__` with `valid == 0`)
    stay on the native HIR path for `LoadField` (hit, class default, AttributeError landing, `@cached_property`),
    `StoreField` (update & insert), and `GuardUnshadowed` (unshadowed method calls stay native, while shadowing a
    specific method still deopts cleanly without conflating distinct method names).
    """

    import functools  # noqa: PLC0415

    class BigObj:
        cls_default = 77
        a0: int
        a1: int
        a35: int
        a39: int

        def __init__(self, base: int) -> None:
            for i in range(40):
                setattr(self, sys.intern(f'a{i}'), base + i)
            self.tag = ['v', base]

        @functools.cached_property
        def computed(self) -> int:
            return self.a0 + self.a39

        def m1(self, k: int) -> int:
            return self.a35 + k

        def m2(self, k: int) -> int:
            return self.m1(k) + self.a1

    class SmallObj:
        cls_default = 99

        def __init__(self, x: int) -> None:
            self.x = x
            self.y = [x]
            self.cls_default = x + 1

        def inc(self, k: int) -> int:
            return self.x + k

        def twice(self, k: int) -> int:
            return self.inc(k) + self.x

    def read_small(o: SmallObj) -> int:
        return o.x + o.cls_default

    def read_landing(o: SmallObj) -> int:
        try:
            return o.x
        except AttributeError:
            return -1

    def write_small(o: SmallObj, v: int, items: list[int]) -> int:
        o.x = v
        o.y = items
        return o.x + len(o.y)

    def read_cached(o: BigObj) -> int:
        return o.computed + o.a0

    def call_nested(o: SmallObj, k: int) -> int:
        return o.twice(k)

    def make_overflowed_small(x: int, *, del_default: bool = False, del_x: bool = False) -> SmallObj:
        o = SmallObj(x)
        for i in range(40):
            setattr(o, f'extra_{i}', i)
        if del_default:
            del o.cls_default
        if del_x:
            del o.x
        return o

    def make_replaced_small(x: int) -> SmallObj:
        o = SmallObj(x)
        o.__dict__ = {'x': x * 10, 'y': [x, x], 'cls_default': x + 5}
        return o

    check(
        read_small,
        [(SmallObj(3),), (SmallObj(5),)],
        [(make_overflowed_small(4),), (make_overflowed_small(4, del_default=True),), (make_replaced_small(2),)],
    )
    check(
        read_landing,
        [(SmallObj(3),)],
        [(make_overflowed_small(4),), (make_overflowed_small(4, del_x=True),)],
    )
    check(
        write_small,
        [lambda: (SmallObj(1), 5, [1, 2])],
        [lambda: (make_overflowed_small(2), 9, [3, 4, 5]), lambda: (make_replaced_small(2), 11, [7])],
    )
    check(
        read_cached,
        [lambda: (BigObj(1),), lambda: (BigObj(2),)],
        [lambda: (BigObj(10),)],
    )
    shadowed = make_overflowed_small(3)
    shadowed.inc = lambda k: 500 + k  # type: ignore[method-assign]
    check(
        call_nested,
        [(SmallObj(3), 2)],
        [(make_overflowed_small(4), 5), (shadowed, 5)],
    )

    with hir_session():
        # Fresh copy so `check()` forced-leave counters don't taint zero-deopt checks.
        rc = types.FunctionType(read_cached.__code__.replace(), read_cached.__globals__, 'read_cached')

        # Warm `BigObj` (40 attrs -> `type_keys_overflowed == True`): immediate `managed_dict=True`, 0 deopts!
        warm_big = BigObj(1)
        _ = warm_big.computed
        drive(rc, [(warm_big,)])
        assert 'managed' in graph_of(rc), graph_of(rc)
        for i in range(100):
            bo = BigObj(i)
            assert rc(bo) == (i + i + 39) + i
            assert rc(bo) == (i + i + 39) + i
        assert get_code_state(rc)['deopts'] == 0

        # Fresh 3-attr class (`ReplacedObj`, never overflows keys -> `type_keys_overflowed == False`): starts fast
        # straight-line (`managed_dict=False`), then promotes cleanly to `managed_dict_sites` when hammered with
        # replaced-`__dict__` (`valid == 0`) instances (never despecializes!) and settles to 0 additional deopts!
        class ReplacedObj:
            cls_default = 99

            def __init__(self, x: int) -> None:
                self.x = x
                self.y = [x]
                self.cls_default = x + 1

            def inc(self, k: int) -> int:
                return self.x + k

            def twice(self, k: int) -> int:
                return self.inc(k) + self.x

        def make_rep(x: int, *, del_default: bool = False, del_x: bool = False) -> ReplacedObj:
            o = ReplacedObj(x)
            d: dict[str, ta.Any] = {'x': x * 10, 'y': [x, x], 'cls_default': x + 5}
            if del_default:
                del d['cls_default']
            if del_x:
                del d['x']
            o.__dict__ = d
            return o

        def r_read(o: ReplacedObj) -> int:
            return o.x + o.cls_default

        def r_land(o: ReplacedObj) -> int:
            try:
                return o.x
            except AttributeError:
                return -1

        def r_write(o: ReplacedObj, v: int, items: list[int]) -> int:
            o.x = v
            o.y = items
            return o.x + len(o.y)

        def r_call(o: ReplacedObj, k: int) -> int:
            return o.twice(k)

        drive(r_read, [(ReplacedObj(3),)])
        drive(r_land, [(ReplacedObj(3),)])
        drive(r_write, [lambda: (ReplacedObj(1), 2, [1])])
        drive(r_call, [(ReplacedObj(3), 1)])
        assert 'managed' not in graph_of(r_read), graph_of(r_read)

        # Promote ReplacedObj functions to `managed_dict_sites` by exercising `valid == 0` instances.
        for _ in range(4):
            for i in range(120):
                rep = make_rep(i)
                rep_def = make_rep(i, del_default=True)
                rep_miss = make_rep(i, del_x=True)
                assert r_read(rep) == i * 10 + (i + 5)
                assert r_read(rep_def) == i * 10 + 99
                assert r_land(rep) == i * 10
                assert r_land(rep_miss) == -1
                assert r_write(rep, i + 7, [i, i + 1]) == i + 7 + 2
                assert r_call(rep, 10) == (i + 7) + 10 + (i + 7)
            assert wait_jit_idle()

        for fn in (r_read, r_land, r_write, r_call):
            md = get_compiled_metadata(fn) or {}
            assert md.get('kind') == 'hir' and not md.get('despecialized'), (fn.__name__, md)
            assert md.get('managed_dict_sites'), (fn.__name__, md)

        # Steady state after promotion: ZERO additional deopts!
        d_rs = get_code_state(r_read)['deopts']
        d_rl = get_code_state(r_land)['deopts']
        d_ws = get_code_state(r_write)['deopts']
        d_cn = get_code_state(r_call)['deopts']
        for i in range(100):
            rep = make_rep(i)
            rep_def = make_rep(i, del_default=True)
            rep_miss = make_rep(i, del_x=True)
            assert r_read(rep) == i * 10 + (i + 5)
            assert r_read(rep_def) == i * 10 + 99
            assert r_land(rep) == i * 10
            assert r_land(rep_miss) == -1
            assert r_write(rep, i + 7, [i, i + 1]) == i + 7 + 2
            assert rep.x == i + 7 and rep.y == [i, i + 1]
            assert r_call(rep, 10) == (i + 7) + 10 + (i + 7)

        assert get_code_state(r_read)['deopts'] == d_rs
        assert get_code_state(r_land)['deopts'] == d_rl
        assert get_code_state(r_write)['deopts'] == d_ws
        assert get_code_state(r_call)['deopts'] == d_cn

        # Shadowing ONLY inner method `inc` (NOT outer `twice`) on a `valid == 0` instance must still deopt and call
        # the shadowed attribute — proving `GuardUnshadowed(managed_dict=True)` is keyed per attribute name!
        sh = make_rep(4)
        sh.inc = lambda k: 500 + k  # type: ignore[method-assign]
        assert r_call(sh, 5) == 545
        assert get_code_state(r_call)['deopts'] > d_cn


def test_split_table_managed_dict_store_no_deopt() -> None:
    """
    Instances whose managed `__dict__` has been materialized while still keeping valid inline values (`mdict != NULL`
    and `values->valid != 0`, e.g. after reading `obj.__dict__` / `vars(obj)`) stay on the native fast path for both
    `StoreField` updates and initial shared-key slot fills, keeping `ma_used` and insertion order accurate with zero
    deopts.
    """

    class SplitBox:
        def __init__(self, x: int, *, set_z: bool = False) -> None:
            self.x = x
            self.y = [x]
            if set_z:
                self.z = x + 1

    def update_split(o: SplitBox, v: int, items: list[int]) -> int:
        o.x = v
        o.y = items
        o.z = v + 10
        return o.x + len(o.y) + o.z

    def make_split_box(x: int, *, set_z: bool = False) -> SplitBox:
        o = SplitBox(x, set_z=set_z)
        # Materialize the split-table managed dict while preserving `values->valid == 1`.
        _ = o.__dict__
        return o

    # Warm shared keys on SplitBox so `z` is in `CACHED_KEYS(SplitBox)`.
    _ = SplitBox(0, set_z=True)

    check(
        update_split,
        [lambda: (SplitBox(1, set_z=True), 5, [1, 2])],
        [
            lambda: (make_split_box(2, set_z=True), 9, [3, 4, 5]),
            lambda: (make_split_box(3, set_z=False), 11, [7]),
        ],
    )

    with hir_session():
        fn = types.FunctionType(update_split.__code__.replace(), update_split.__globals__, 'update_split')
        drive(fn, [(SplitBox(1, set_z=True), 5, [1, 2]), (SplitBox(2, set_z=True), 6, [3])])
        d_before = get_code_state(fn)['deopts']

        # Non-unique aliased split-table instance (held in `holder` and `d` -> locked split-mdict path), both
        # updating existing `x`/`y` and inserting previously-empty inline slot `z`.
        holder: list[SplitBox] = []
        for i in range(40):
            b = make_split_box(i, set_z=(i % 2 == 0))
            d = b.__dict__
            holder.append(b)
            assert fn(b, i + 10, [i, i + 1]) == (i + 10) + 2 + (i + 20)
            assert d is b.__dict__
            assert len(d) == 3
            assert d['x'] == i + 10 and d['y'] == [i, i + 1] and d['z'] == i + 20
            assert list(d.keys()) == ['x', 'y', 'z']

        # Unique unaliased split-table instance (unique fast path inside `ll_store_attr_values_*_named`).
        for i in range(40):
            assert fn(make_split_box(i, set_z=False), i + 5, [i]) == (i + 5) + 1 + (i + 15)

        assert get_code_state(fn)['deopts'] == d_before


def test_primitive_member_stdlib_reads_writes_forwarding_hoisting_and_errors() -> None:
    """
    Primitive C `PyMemberDef` fields (`LoadMember` / `StoreMember`) on real CPython stdlib types:
    - `complex.real` / `complex.imag` (`f64`): arithmetic, redundant-load elimination, loop hoisting, frameless.
    - `types.CodeType` (`i32`), `struct.Struct.size` (`i64`), `re.Pattern.flags` (`i32`), `re.Match.pos`/`endpos`
      (`i64`), `io.TextIOWrapper.line_buffering` (`bool`).
    - Writable `UnicodeDecodeError.start`/`end` (`i64`) and `BaseException.__suppress_context__` (`bool`):
      `STORE_ATTR`, `object.__setattr__`, store-to-load forwarding, spliced method writes, out-of-compact `i64`
      (`±2**60`) deopt fallback, strict `bool` `TypeError` on `1`/`0`, and polymorphic attr load/store mixing
      primitive members with regular Python classes.
    """

    import io  # noqa: PLC0415
    import re  # noqa: PLC0415
    import struct  # noqa: PLC0415

    def complex_mag2(zs):
        s = 0.0
        for z in zs:
            s += z.real * z.real + z.imag * z.imag
        return s

    def hoist_complex_real(z, n):
        s = 0.0
        for i in range(n):
            s += z.real + i
        return s

    def code_info_sum(co, st_obj, pat, m, tw):
        return (
            co.co_argcount + co.co_nlocals + (co.co_flags & 1) +
            st_obj.size + pat.flags + m.pos + m.endpos +
            (1 if tw.line_buffering else 0)
        )

    def bump_err(u, k):
        u.start = u.start + k
        u.end = u.end + k
        return u.end - u.start

    def read_err_start(u):
        return u.start

    def set_err_via_object_setattr(u, v):
        object.__setattr__(u, 'start', v)
        return u.start

    def set_suppress(e, flag):
        e.__suppress_context__ = flag
        return e.__suppress_context__

    def _helper_set_suppress(e, flag):
        e.__suppress_context__ = flag

    def spliced_suppress(e, flag):
        _helper_set_suppress(e, flag)
        return e.__suppress_context__

    class PyReal:
        __slots__ = ('real',)

        def __init__(self, real):
            self.real = real

    class PyStart:
        __slots__ = ('start',)

        def __init__(self, start):
            self.start = start

    def poly_real(obj):
        return obj.real

    def poly_set_start(obj, v):
        obj.start = v
        return obj.start

    zs = [complex(i, i + 1) for i in range(8)]
    st_obj = struct.Struct('<Q')
    pat = re.compile(r'\d+')
    m = pat.search('abc123def')
    assert m is not None
    tw = io.TextIOWrapper(io.BytesIO(), line_buffering=True)
    co = complex_mag2.__code__

    def make_u():
        return UnicodeDecodeError('utf-8', b'abcdef', 1, 5, 'bad')

    def make_e():
        return ValueError('boom')

    # Verify interpreter equivalence, refcounts, and forced leaves on reads & writes.
    check(complex_mag2, [(zs,)], [([PyReal(1.5)],)])
    check(hoist_complex_real, [(complex(2.5, -1.0), 6)])
    check(code_info_sum, [(co, st_obj, pat, m, tw)])
    check(bump_err, [lambda: (make_u(), 3)], [lambda: (make_u(), 1 << 61)])
    check(read_err_start, [lambda: (make_u(),)])
    check(set_err_via_object_setattr, [lambda: (make_u(), 7)], [lambda: (make_u(), 'bad')])
    check(set_suppress, [lambda: (make_e(), True), lambda: (make_e(), False)], [lambda: (make_e(), 1)])
    check(spliced_suppress, [lambda: (make_e(), True), lambda: (make_e(), False)], [lambda: (make_e(), 0)])
    check(poly_real, [(complex(3.0, 4.0),), (PyReal(5.0),)], [(123,)])
    check(poly_set_start, [lambda: (make_u(), 4), lambda: (PyStart(0), 9)], [lambda: (make_u(), 'bad')])

    with hir_session(direct_entries=True):
        drive(complex_mag2, [(zs,)])
        drive(hoist_complex_real, [(complex(2.5, -1.0), 8)])
        drive(code_info_sum, [(co, st_obj, pat, m, tw)])
        drive(bump_err, [(make_u(), 3)])
        drive(read_err_start, [(make_u(),)])
        drive(set_err_via_object_setattr, [(make_u(), 7)])
        drive(set_suppress, [(make_e(), True), (make_e(), False)])
        drive(spliced_suppress, [(make_e(), True), (make_e(), False)])
        drive(poly_real, [(complex(3.0, 4.0),), (PyReal(5.0),)])
        drive(poly_set_start, [(make_u(), 4), (PyStart(0), 9)])

        g_cm = graph_of(complex_mag2)
        assert 'LoadMember' in g_cm and 'LOAD_ATTR' not in g_cm, g_cm
        assert g_cm.count('LoadMember') == 2, g_cm  # ForwardLoads deduped z.real and z.imag!
        assert (get_compiled_metadata(complex_mag2) or {}).get('frameless_offset') is not None

        g_h = graph_of(hoist_complex_real)
        assert 'LoadMember' in g_h and 'LOAD_ATTR' not in g_h, g_h
        # LoadMember hoisted before loop header (`for_iter` / `loop`)!
        assert g_h.index('LoadMember') < g_h.index('phi'), g_h

        g_ci = graph_of(code_info_sum)
        assert g_ci.count('LoadMember') == 8 and 'LOAD_ATTR' not in g_ci, g_ci
        assert (get_compiled_metadata(code_info_sum) or {}).get('frameless_offset') is not None

        g_be = graph_of(bump_err)
        # Strict default reloads u.start after intervening StoreMember(u.end) while forwarding adjacent u.end.
        assert g_be.count('StoreMember') == 2 and g_be.count('LoadMember') == 3, g_be
        assert 'STORE_ATTR' not in g_be and 'LOAD_ATTR' not in g_be, g_be
        assert (get_compiled_metadata(bump_err) or {}).get('frameless_offset') is not None

        g_os = graph_of(set_err_via_object_setattr)
        assert 'StoreMember' in g_os and 'LoadMember' not in g_os and 'Call' not in g_os, g_os

        g_ss = graph_of(set_suppress)
        assert 'StoreMember' in g_ss and 'LoadMember' not in g_ss and 'STORE_ATTR' not in g_ss, g_ss
        assert (get_compiled_metadata(set_suppress) or {}).get('frameless_offset') is not None

        g_sp = graph_of(spliced_suppress)
        assert 'StoreMember' in g_sp and 'Call' not in g_sp, g_sp

        g_pr = graph_of(poly_real)
        assert 'LoadMember' in g_pr and 'LoadField' in g_pr and 'LOAD_ATTR' not in g_pr, g_pr

        g_ps = graph_of(poly_set_start)
        assert 'StoreMember' in g_ps and 'StoreField' in g_ps and 'STORE_ATTR' not in g_ps, g_ps

        # Out-of-compact i64 load & store (`±2**60`) must cleanly deopt to interpreter with exact values.
        u_big = make_u()
        for big in (1 << 60, -(1 << 60), (1 << 63) - 1, -(1 << 63)):
            u_big.start = big
            assert read_err_start(u_big) == big
            assert set_err_via_object_setattr(u_big, big) == big

        # Bool -> int works on i64 member; overflow and wrong type raise exact CPython errors.
        u_t = make_u()
        assert set_err_via_object_setattr(u_t, True) == 1
        with pytest.raises(OverflowError):
            set_err_via_object_setattr(u_t, 1 << 100)
        with pytest.raises(TypeError):
            set_err_via_object_setattr(u_t, 'bad')

        # Py_T_BOOL MUST strictly reject int `1`/`0`, str, and None with TypeError (never coerce!).
        e_t = make_e()
        for bad in (1, 0, 'yes', None):
            with pytest.raises(TypeError):
                set_suppress(e_t, bad)
            with pytest.raises(TypeError):
                spliced_suppress(e_t, bad)

        assert poly_real(complex(1.5, 2.0)) == 1.5
        assert poly_real(PyReal(9.25)) == 9.25
        u_p = make_u()
        p_s = PyStart(0)
        assert poly_set_start(u_p, 42) == 42 and u_p.start == 42
        assert poly_set_start(p_s, 99) == 99 and p_s.start == 99

    with hir_session(direct_entries=True, memory_model='relaxed'):
        drive(bump_err, [(make_u(), 3)])
        g_be_rel = graph_of(bump_err)
        assert g_be_rel.count('StoreMember') == 2 and g_be_rel.count('LoadMember') == 2, g_be_rel
        assert bump_err(make_u(), 3) == 4


def test_primitive_member_all_c_types_cross_arch_and_concurrency(tmp_path) -> None:
    """
    Build a tiny temporary C extension exposing a heap type with every primitive `Py_T_*` `PyMemberDef` kind
    (`i8`, `u8`, `i16`, `u16`, `i32`, `u32`, `i64`, `u64`, `f32`, `f64`, `bool`, plus `Py_READONLY` and
    `Py_AUDIT_READ`) and verify:
    - exact reads, writes, boundary values, out-of-range deopts (truncation warning / OverflowError / TypeError),
    - `f32` store-to-load rounding soundness (no raw `f64` bypass),
    - `Py_T_BOOL` non-zero raw byte normalization (`2` -> `True`) and strict `bool` type check on store,
    - `Py_READONLY` and `Py_AUDIT_READ` planner rejection,
    - `object.__setattr__` on a frozen Python subclass,
    - cross-arch (`amd64` + `arm64`) codegen of all 11 kinds (including `Ty.S` `loads`/`stores`/`exts`/`truncd`),
    - 4-thread free-threaded concurrent reads/writes.
    """

    import importlib.util  # noqa: PLC0415
    import shlex  # noqa: PLC0415
    import struct  # noqa: PLC0415
    import subprocess  # noqa: PLC0415
    import sysconfig  # noqa: PLC0415
    import threading  # noqa: PLC0415
    import warnings  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415
    from ...targets import Target  # noqa: PLC0415
    from ...utils import dataclasses as dc  # noqa: PLC0415
    from ..runtime.compiling import generate  # noqa: PLC0415
    from ..runtime.compiling import made_from  # noqa: PLC0415
    from ..runtime.compiling import plan_sites  # noqa: PLC0415

    cc_str = sysconfig.get_config_var('CC')
    if not cc_str:
        pytest.skip('no C compiler configured in sysconfig')
    cc_cmd = shlex.split(cc_str)
    inc = sysconfig.get_path('include')
    ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'
    c_src = tmp_path / '_paal_test_members.c'
    so_path = tmp_path / f'_paal_test_members{ext_suffix}'
    c_src.write_text(r"""
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    PyObject_HEAD
    signed char f_i8;
    unsigned char f_u8;
    short f_i16;
    unsigned short f_u16;
    int f_i32;
    unsigned int f_u32;
    long long f_i64;
    unsigned long long f_u64;
    float f_f32;
    double f_f64;
    char f_bool;
    int f_ro;
    int f_audit;
} RecObj;

static PyObject *
rec_set_raw_bool(PyObject *self, PyObject *arg)
{
    long v = PyLong_AsLong(arg);
    if (v == -1 && PyErr_Occurred()) {
        return NULL;
    }
    ((RecObj *)self)->f_bool = (char)v;
    Py_RETURN_NONE;
}

static PyMethodDef rec_methods[] = {
    {"set_raw_bool", rec_set_raw_bool, METH_O, NULL},
    {NULL, NULL, 0, NULL}
};

static PyMemberDef rec_members[] = {
    {"i8", Py_T_BYTE, offsetof(RecObj, f_i8), 0, NULL},
    {"u8", Py_T_UBYTE, offsetof(RecObj, f_u8), 0, NULL},
    {"i16", Py_T_SHORT, offsetof(RecObj, f_i16), 0, NULL},
    {"u16", Py_T_USHORT, offsetof(RecObj, f_u16), 0, NULL},
    {"i32", Py_T_INT, offsetof(RecObj, f_i32), 0, NULL},
    {"u32", Py_T_UINT, offsetof(RecObj, f_u32), 0, NULL},
    {"i64", Py_T_LONGLONG, offsetof(RecObj, f_i64), 0, NULL},
    {"u64", Py_T_ULONGLONG, offsetof(RecObj, f_u64), 0, NULL},
    {"f32", Py_T_FLOAT, offsetof(RecObj, f_f32), 0, NULL},
    {"f64", Py_T_DOUBLE, offsetof(RecObj, f_f64), 0, NULL},
    {"b", Py_T_BOOL, offsetof(RecObj, f_bool), 0, NULL},
    {"ro", Py_T_INT, offsetof(RecObj, f_ro), Py_READONLY, NULL},
    {"audit", Py_T_INT, offsetof(RecObj, f_audit), Py_AUDIT_READ, NULL},
    {NULL, 0, 0, 0, NULL}
};

static PyType_Slot rec_slots[] = {
    {Py_tp_members, rec_members},
    {Py_tp_methods, rec_methods},
    {Py_tp_new, (void *)PyType_GenericNew},
    {0, NULL}
};

static PyType_Spec rec_spec = {
    "_paal_test_members.Rec",
    sizeof(RecObj),
    0,
    Py_TPFLAGS_DEFAULT | Py_TPFLAGS_BASETYPE,
    rec_slots,
};

static int
mod_exec(PyObject *m)
{
    PyObject *rec_type = PyType_FromSpec(&rec_spec);
    if (rec_type == NULL) {
        return -1;
    }
    if (PyModule_AddObject(m, "Rec", rec_type) < 0) {
        Py_DECREF(rec_type);
        return -1;
    }
    return 0;
}

static PyModuleDef_Slot mod_slots[] = {
    {Py_mod_exec, (void *)mod_exec},
#ifdef Py_MOD_GIL_NOT_USED
    {Py_mod_gil, Py_MOD_GIL_NOT_USED},
#endif
    {0, NULL}
};

static PyModuleDef mod_def = {
    .m_base = PyModuleDef_HEAD_INIT,
    .m_name = "_paal_test_members",
    .m_size = 0,
    .m_slots = mod_slots,
};

PyMODINIT_FUNC
PyInit__paal_test_members(void)
{
    return PyModuleDef_Init(&mod_def);
}
""", encoding='utf-8')

    cflags = ['-O2', '-fPIC', f'-I{inc}']
    if sys.platform == 'darwin':
        link_flags = ['-bundle', '-undefined', 'dynamic_lookup']
    else:
        link_flags = ['-shared']
    if getattr(sys, '_is_gil_enabled', lambda: True)() is False:
        cflags.append('-DPy_GIL_DISABLED=1')
    res = subprocess.run(  # noqa: S603
        [*cc_cmd, *cflags, *link_flags, str(c_src), '-o', str(so_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        pytest.skip(f'C compiler failed to build temp member test extension: {res.stderr[:300]}')

    spec = importlib.util.spec_from_file_location('_paal_test_members', str(so_path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    Rec = mod.Rec  # noqa: N806

    # Planner checks for all 11 kinds + Py_READONLY + Py_AUDIT_READ.
    for attr, want_k in (
        ('i8', 'i8'), ('u8', 'u8'), ('i16', 'i16'), ('u16', 'u16'),
        ('i32', 'i32'), ('u32', 'u32'), ('i64', 'i64'), ('u64', 'u64'),
        ('f32', 'f32'), ('f64', 'f64'), ('b', 'bool'),
    ):
        pr = _rt.plan_member_attr(Rec, attr)
        pw = _rt.plan_member_store(Rec, attr, False)
        assert pr is not None and pr[2] == want_k, (attr, pr)
        assert pw is not None and pw[2] == want_k and pw[1] == pr[1], (attr, pw)

    pr_ro = _rt.plan_member_attr(Rec, 'ro')
    assert pr_ro is not None and pr_ro[2] == 'i32', pr_ro
    assert _rt.plan_member_store(Rec, 'ro', False) is None
    assert _rt.plan_member_store(Rec, 'ro', True) is None
    assert _rt.plan_member_attr(Rec, 'audit') is None

    def rw_all(r, v_i8, v_u8, v_i16, v_u16, v_i32, v_u32, v_i64, v_u64, v_f32, v_f64, v_b):
        r.i8 = v_i8
        r.u8 = v_u8
        r.i16 = v_i16
        r.u16 = v_u16
        r.i32 = v_i32
        r.u32 = v_u32
        r.i64 = v_i64
        r.u64 = v_u64
        r.f32 = v_f32
        r.f64 = v_f64
        r.b = v_b
        return (
            r.i8, r.u8, r.i16, r.u16, r.i32, r.u32, r.i64, r.u64, r.f32, r.f64, r.b, r.ro,
        )

    def read_all(r):
        return (r.i8, r.u8, r.i16, r.u16, r.i32, r.u32, r.i64, r.u64, r.f32, r.f64, r.b)

    def f32_roundtrip(r, x):
        r.f32 = x
        return r.f32

    def read_bool(r):
        return r.b

    def set_field(r, attr, v):
        if attr == 'i8':
            r.i8 = v
        elif attr == 'u8':
            r.u8 = v
        elif attr == 'i16':
            r.i16 = v
        elif attr == 'u16':
            r.u16 = v
        elif attr == 'i32':
            r.i32 = v
        elif attr == 'u32':
            r.u32 = v
        elif attr == 'i64':
            r.i64 = v
        elif attr == 'u64':
            r.u64 = v
        elif attr == 'b':
            r.b = v

    class FrozenRec(Rec):  # type: ignore[misc,valid-type]
        __slots__ = ()

        def __setattr__(self, k, v):
            raise AttributeError('frozen')

    def init_frozen(r, x, y, fl):
        object.__setattr__(r, 'i32', x)
        object.__setattr__(r, 'f64', y)
        object.__setattr__(r, 'b', fl)
        return (r.i32, r.f64, r.b)

    with hir_session(direct_entries=True):
        r = Rec()
        drive(rw_all, [
            (r, -128, 0, -32768, 0, -(1 << 31), 0, -100, 0, 1.5, -2.25, False),
            (r, 127, 255, 32767, 65535, (1 << 31) - 1, (1 << 32) - 1, 100, 999, -0.25, 3.5, True),
        ])
        drive(read_all, [(r,)])
        drive(f32_roundtrip, [(r, 0.1), (r, 1.5)])
        drive(read_bool, [(r,)])
        drive(set_field, [
            (r, 'i8', 1), (r, 'u8', 1), (r, 'i16', 1), (r, 'u16', 1),
            (r, 'i32', 1), (r, 'u32', 1), (r, 'i64', 1), (r, 'u64', 1), (r, 'b', True),
        ])
        fr = FrozenRec()
        drive(init_frozen, [(fr, 10, 2.5, True), (fr, -7, 3, False)])

        g_rw = graph_of(rw_all)
        assert g_rw.count('StoreMember') == 11, g_rw
        # f32 MUST NOT forward raw f64; ro is read-only; all other 10 forwarded!
        assert 'LoadMember' in g_rw and 'STORE_ATTR' not in g_rw and 'LOAD_ATTR' not in g_rw, g_rw
        g_rd = graph_of(read_all)
        assert g_rd.count('LoadMember') == 11 and 'LOAD_ATTR' not in g_rd, g_rd
        assert (get_compiled_metadata(f32_roundtrip) or {}).get('frameless_offset') is not None
        assert (get_compiled_metadata(read_bool) or {}).get('frameless_offset') is not None
        assert (get_compiled_metadata(init_frozen) or {}).get('frameless_offset') is not None

        g_f32 = graph_of(f32_roundtrip)
        assert 'StoreMember' in g_f32 and 'LoadMember' in g_f32, g_f32

        g_fr = graph_of(init_frozen)
        assert g_fr.count('StoreMember') == 3 and 'Call' not in g_fr, g_fr

        # Cross-arch codegen check (amd64 + arm64) for all 11 LoadMember + StoreMember kinds (incl. Ty.S)!
        for fn in (rw_all, read_all, f32_roundtrip, init_frozen):
            md = get_compiled_metadata(fn)
            assert md is not None
            made = made_from(md)
            made = dc.replace(made, site_plans=plan_sites(fn.__code__, made.profile))
            for arch in ('amd64', 'arm64'):
                gen = generate(fn.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, (fn.__name__, arch)

        # Exact min/max boundary values.
        expected_lo = (-128, 0, -32768, 0, -(1 << 31), 0, -(1 << 59) + 1, 0, 1.5, -0.0, False, 0)
        assert rw_all(r, *expected_lo[:-1]) == expected_lo
        assert read_all(r) == expected_lo[:-1]
        expected_hi = (
            127, 255, 32767, 65535, (1 << 31) - 1, (1 << 32) - 1, (1 << 59) - 1, (1 << 59) - 1, -0.25, 3.5, True, 0,
        )
        assert rw_all(r, *expected_hi[:-1]) == expected_hi
        assert read_all(r) == expected_hi[:-1]

        # f32 rounding soundness: 0.1 rounded to IEEE float32 != 0.1 (float64)!
        f32_01 = struct.unpack('f', struct.pack('f', 0.1))[0]
        assert f32_roundtrip(r, 0.1) == f32_01 and f32_roundtrip(r, 0.1) != 0.1
        assert f32_roundtrip(r, 3) == 3.0
        assert f32_roundtrip(r, True) == 1.0

        # Non-zero raw char byte in Py_T_BOOL must normalize to exact True!
        r.set_raw_bool(2)
        assert read_bool(r) is True
        r.set_raw_bool(0)
        assert read_bool(r) is False

        # Out-of-range integer stores cleanly deopt to CPython's PyMember_SetOne.
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', RuntimeWarning)
            set_field(r, 'i8', 128)
            assert r.i8 == -128
            set_field(r, 'i8', -129)
            assert r.i8 == 127
            set_field(r, 'u8', 256)
            assert r.u8 == 0
            set_field(r, 'i16', 32768)
            assert r.i16 == -32768
            set_field(r, 'u16', 65536)
            assert r.u16 == 0
            set_field(r, 'i32', 1 << 31)
            assert r.i32 == -(1 << 31)
            set_field(r, 'u32', 1 << 32)
            assert r.u32 == 0

        # Out-of-compact i64 / u64 reads & writes cleanly deopt with exact 64-bit values!
        set_field(r, 'i64', -(1 << 63))
        assert read_all(r)[6] == -(1 << 63)
        set_field(r, 'u64', (1 << 64) - 1)
        assert read_all(r)[7] == (1 << 64) - 1
        with pytest.warns(RuntimeWarning, match='negative'):
            set_field(r, 'u64', -1)
        assert r.u64 == (1 << 64) - 1
        with pytest.raises(OverflowError):
            set_field(r, 'u64', 1 << 100)
        with pytest.raises(TypeError):
            set_field(r, 'b', 1)

        # Frozen subclass via object.__setattr__ works; direct setattr still raises AttributeError.
        assert init_frozen(fr, -42, 6.25, True) == (-42, 6.25, True)
        with pytest.raises(AttributeError):
            fr.i32 = 5

        # 4-thread free-threaded concurrent reads & writes on shared Rec.
        shared = Rec()
        errs: list[BaseException] = []

        def worker(tid: int) -> None:
            try:
                for step in range(2000):
                    v = (tid * 17 + step) & 127
                    shared.i8 = v
                    shared.i32 = step
                    shared.i64 = step * 10
                    shared.f64 = float(v)
                    shared.b = (step & 1) == 0
                    got = read_all(shared)
                    assert -128 <= got[0] <= 127
                    assert type(got[10]) is bool
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        assert not errs, errs


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _TestNoGcVec:
    x: float
    y: float
    tag: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    active: bool = True


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True)
class _TestNoGcPair:
    a: object
    b: object


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _TestNoGcCounter:
    total: float = 0.0
    n: int = 0
    done: bool = False


def test_no_gc_unboxed_dataclass_jit_ctor_splice_frameless_and_concurrency() -> None:
    """
    Verify `@dc.no_gc(True)` + `@dc.unboxed(...)` dataclasses end-to-end under HIR JIT:
    - Frozen unboxed dataclass construction splices to `AllocInstance` + `StoreMember` (zero `Call`, zero boxing).
    - Reads compile to `LoadMember`, frameless entries attach (`frameless_offset is not None`).
    - Pure-object `no_gc` dataclass uses `CallRecord` + `VirtualRecord` escape analysis.
    - Matches interpreter & refcounts (`--hir-refs`), and survives 4-thread free-threaded stress.
    """

    import gc  # noqa: PLC0415
    import threading  # noqa: PLC0415

    def make_and_dot(x: float, y: float, k: int) -> float:
        v = _TestNoGcVec(x + 1.0, y * 2.0, k, True)
        return v.x * v.x + v.y * v.y + (v.tag if v.active else 0)

    def make_vec(x: float, y: float, k: int) -> _TestNoGcVec:
        return _TestNoGcVec(x, y, k, k > 0)

    def step_counter(c: _TestNoGcCounter, dx: float) -> float:
        c.total = c.total + dx
        c.n = c.n + 1
        c.done = c.n >= 5
        return c.total + c.n

    def virtual_pair(a: int, b: int) -> int:
        p = _TestNoGcPair(a, b)
        return p.a + p.b  # type: ignore[operator]

    check(make_and_dot, [(1.5, 2.5, 3), (-1.0, 0.5, -2)])
    check(make_vec, [(1.5, 2.5, 3), (0.0, -1.0, 0)])
    check(step_counter, [lambda: (_TestNoGcCounter(1.0, 0, False), 2.5)])
    check(virtual_pair, [(3, 4), (10, -5)])

    with hir_session(direct_entries=True):
        drive(make_and_dot, [(1.5, 2.5, 3)])
        drive(make_vec, [(1.5, 2.5, 3)])
        drive(step_counter, [lambda: (_TestNoGcCounter(1.0, 0, False), 2.5)])
        drive(virtual_pair, [(3, 4)])

        g_md = graph_of(make_and_dot)
        assert 'AllocInstance _TestNoGcVec' not in g_md and 'VirtualRecord _TestNoGcVec' in g_md, g_md
        assert 'LOAD_ATTR' not in g_md and 'STORE_ATTR' not in g_md, g_md
        assert (get_compiled_metadata(make_and_dot) or {}).get('frameless_offset') is not None

        g_mv = graph_of(make_vec)
        assert 'AllocInstance _TestNoGcVec' in g_mv and 'StoreMember' in g_mv, g_mv
        assert (get_compiled_metadata(make_vec) or {}).get('frameless_offset') is not None

        v_out = make_vec(3.0, 4.0, 7)
        assert not gc.is_tracked(v_out)
        assert v_out == _TestNoGcVec(3.0, 4.0, 7, True)

        g_sc = graph_of(step_counter)
        assert 'LoadMember' in g_sc and 'StoreMember' in g_sc, g_sc
        assert 'LOAD_ATTR' not in g_sc and 'STORE_ATTR' not in g_sc, g_sc
        assert (get_compiled_metadata(step_counter) or {}).get('frameless_offset') is not None

        g_vp = graph_of(virtual_pair)
        assert 'CallRecord' not in g_vp and 'AllocInstance' not in g_vp, g_vp

        # 4-thread free-threaded stress constructing & mutating no_gc unboxed dataclasses.
        errs: list[BaseException] = []

        def worker(tid: int) -> None:
            try:
                c = _TestNoGcCounter()
                for i in range(500):
                    v = make_vec(float(tid), float(i), tid + i)
                    assert not gc.is_tracked(v)
                    assert v.tag == tid + i
                    _ = make_and_dot(float(tid), float(i), i)
                    _ = step_counter(c, 0.5)
                assert c.n == 500 and c.done is True
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        assert not errs, errs


class _TestIntOp(enum.IntEnum):
    NOP = 0
    ADD = 1
    SUB = 2
    MUL = 3


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _TestWideMemberNode:
    op: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    cost: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    offset: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    mask: int = dc.field(default=0) | dc.field_options(unboxed='u64')


def test_unboxed_member_s59_and_intenum_store_and_compare() -> None:
    """
    Verify unboxed `PyMemberDef` fields with wide `s59` values and `IntEnum` operands:
    - `LoadMember(i64/u64)` and `StoreMember` handle 2-digit `s59` values (`2**31-1`, `0xFFFFFFFF`, `±2**58`)
      with zero deopts, while `>= 2**59` cleanly falls back via deopt.
    - `StoreMember(i32)` accepts `IntEnum` constants (`ConstInt`), typed `IntEnum` values, and polymorphic
      `int | IntEnum` values (`UnboxIntIndex`) with zero deopts.
    - Comparing an unboxed `LoadMember(i32)` (both direct and via a lazy local) against `IntEnum` constants
      or runtime `IntEnum` values lowers straight to `IntCompare` + `GuardClassVersion` (zero `Generic COMPARE_OP`,
      zero `BoxInt`, zero deopts), and invalidates cleanly if the `int` subclass overrides `__eq__`.
    """

    def roundtrip_wide(n: _TestWideMemberNode, off: int, msk: int, c: int) -> int:
        n.offset = off
        n.mask = msk
        n.cost = c
        return n.offset + n.mask + n.cost

    def set_op_const(n: _TestWideMemberNode) -> int:
        n.op = _TestIntOp.ADD
        return n.op

    def set_op_poly(n: _TestWideMemberNode, op: int) -> int:
        n.op = op
        return n.op

    def cmp_op_const(n: _TestWideMemberNode) -> int:
        op = n.op
        if op == _TestIntOp.ADD:
            return 10
        if n.op != _TestIntOp.SUB:
            return 20
        return 30

    def cmp_op_var(n: _TestWideMemberNode, target: int) -> bool:
        return n.op == target

    def make_node_poly(op: int) -> _TestWideMemberNode:
        return _TestWideMemberNode(op=op, cost=0xFFFF_FFFF, offset=(1 << 40) + 7, mask=(1 << 45) + 3)

    s59_pos = (1 << 58) - 1
    s59_neg = -(1 << 58)
    u32_max = 0xFFFF_FFFF
    i32_max = (1 << 31) - 1

    check(
        roundtrip_wide,
        [
            lambda: (_TestWideMemberNode(), i32_max, u32_max, u32_max),
            lambda: (_TestWideMemberNode(), s59_pos, (1 << 50) + 1, 42),
            lambda: (_TestWideMemberNode(), s59_neg, 0, 0),
        ],
        [
            lambda: (_TestWideMemberNode(), 1 << 60, 1 << 60, 0),
        ],
    )
    check(set_op_const, [lambda: (_TestWideMemberNode(),)])
    check(
        set_op_poly,
        [
            lambda: (_TestWideMemberNode(), _TestIntOp.MUL),
            lambda: (_TestWideMemberNode(), 2),
        ],
        [
            lambda: (_TestWideMemberNode(), 'bad'),
        ],
    )
    check(
        cmp_op_const,
        [
            (_TestWideMemberNode(op=_TestIntOp.ADD),),
            (_TestWideMemberNode(op=_TestIntOp.SUB),),
            (_TestWideMemberNode(op=_TestIntOp.MUL),),
            (_TestWideMemberNode(op=1),),
        ],
    )
    check(
        cmp_op_var,
        [
            (_TestWideMemberNode(op=_TestIntOp.ADD), _TestIntOp.ADD),
            (_TestWideMemberNode(op=_TestIntOp.SUB), _TestIntOp.ADD),
        ],
        [
            (_TestWideMemberNode(op=2), 2),
        ],
    )
    check(make_node_poly, [(_TestIntOp.ADD,), (3,)])

    with hir_session(direct_entries=True):
        drive(roundtrip_wide, [
            lambda: (_TestWideMemberNode(), i32_max, u32_max, u32_max),
            lambda: (_TestWideMemberNode(), s59_pos, (1 << 50) + 1, 42),
            lambda: (_TestWideMemberNode(), s59_neg, 0, 0),
        ])
        drive(set_op_const, [lambda: (_TestWideMemberNode(),)])
        drive(set_op_poly, [
            lambda: (_TestWideMemberNode(), _TestIntOp.MUL),
            lambda: (_TestWideMemberNode(), 2),
        ])
        drive(cmp_op_const, [
            (_TestWideMemberNode(op=_TestIntOp.ADD),),
            (_TestWideMemberNode(op=_TestIntOp.SUB),),
            (_TestWideMemberNode(op=_TestIntOp.MUL),),
        ])
        drive(cmp_op_var, [
            (_TestWideMemberNode(op=_TestIntOp.ADD), _TestIntOp.ADD),
            (_TestWideMemberNode(op=_TestIntOp.SUB), _TestIntOp.MUL),
        ])
        drive(make_node_poly, [(_TestIntOp.ADD,), (3,)])

        # Zero deopts on wide s59 roundtrip!
        d_rt = get_code_state(roundtrip_wide)['deopts']
        n_rt = _TestWideMemberNode()
        assert roundtrip_wide(n_rt, s59_pos, (1 << 50) + 1, u32_max) == s59_pos + (1 << 50) + 1 + u32_max
        assert roundtrip_wide(n_rt, s59_neg, 0, i32_max) == s59_neg + i32_max
        assert get_code_state(roundtrip_wide)['deopts'] == d_rt

        # StoreMember(i32) with IntEnum const and polymorphic int | IntEnum: zero Generic STORE_ATTR, zero deopts!
        g_sc = graph_of(set_op_const)
        assert 'StoreMember' in g_sc and 'STORE_ATTR' not in g_sc, g_sc
        g_sp = graph_of(set_op_poly)
        assert 'StoreMember' in g_sp and 'UnboxIntIndex' in g_sp and 'STORE_ATTR' not in g_sp, g_sp
        d_sp = get_code_state(set_op_poly)['deopts']
        assert set_op_poly(n_rt, _TestIntOp.SUB) == 2
        assert set_op_poly(n_rt, 3) == 3
        assert get_code_state(set_op_poly)['deopts'] == d_sp

        # Unboxed LoadMember(i32) compared to IntEnum const & var: straight-line IntCompare, zero BoxInt/Generic!
        g_cc = graph_of(cmp_op_const)
        assert 'LoadMember' in g_cc and 'IntCompare' in g_cc, g_cc
        assert 'Generic COMPARE_OP' not in g_cc and 'BoxInt' not in g_cc, g_cc
        d_cc = get_code_state(cmp_op_const)['deopts']
        assert cmp_op_const(_TestWideMemberNode(op=_TestIntOp.ADD)) == 10
        assert cmp_op_const(_TestWideMemberNode(op=_TestIntOp.SUB)) == 30
        assert cmp_op_const(_TestWideMemberNode(op=99)) == 20
        assert get_code_state(cmp_op_const)['deopts'] == d_cc

        g_cv = graph_of(cmp_op_var)
        assert 'LoadMember' in g_cv and 'IntCompare' in g_cv and 'UnboxIntIndex' in g_cv, g_cv
        assert 'Generic COMPARE_OP' not in g_cv, g_cv
        d_cv = get_code_state(cmp_op_var)['deopts']
        assert cmp_op_var(_TestWideMemberNode(op=_TestIntOp.ADD), _TestIntOp.ADD) is True
        assert cmp_op_var(_TestWideMemberNode(op=_TestIntOp.ADD), 1) is True
        assert cmp_op_var(_TestWideMemberNode(op=_TestIntOp.SUB), _TestIntOp.ADD) is False
        assert get_code_state(cmp_op_var)['deopts'] == d_cv

        # Dynamic monkey-patch of __eq__ on a plain int subclass must invalidate GuardClassVersion.
        class _MutInt(int):
            pass

        mi_one = _MutInt(1)

        def cmp_mut(n: _TestWideMemberNode) -> bool:
            return n.op == mi_one

        drive(cmp_mut, [(_TestWideMemberNode(op=1),), (_TestWideMemberNode(op=2),)])
        assert cmp_mut(_TestWideMemberNode(op=1)) is True
        _MutInt.__eq__ = lambda self, other: False  # type: ignore[method-assign]
        assert cmp_mut(_TestWideMemberNode(op=1)) is False


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _W5Base:
    tag: object
    num: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    weight: float = 0.0
    mark: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    note: object = None

    def score(self, k: int) -> int:
        return self.num + k


class _W5EmptyBase:
    __slots__ = ()


def test_wave5_guard_version_set_megamorphic_slots_members_methods_and_invalidation() -> None:
    """
    Wave 5A (`GuardVersionSet`): O(1) direct-mapped `tp_version_tag` guard across 10+ subclasses (megamorphic):
    - Inherited `__slots__` ref reads/writes, unboxed `PyMemberDef` reads/writes, and inherited method calls.
    - Empty abstract base (`_W5EmptyBase`) whose subclasses share the same slot offset.
    - CSE of multiple `GuardVersionSet` ops with identical version sets on the same receiver into 1 guard.
    - Frameless entry support, cross-arch (`amd64` + `arm64`) codegen, zero steady-state deopts.
    - Dynamic runtime subclass creation, runtime descriptor override invalidation, and custom `__getattribute__`
      exclusion all leave cleanly to the interpreter.
    """

    from ...targets import Target  # noqa: PLC0415
    from ..runtime.compiling import generate  # noqa: PLC0415
    from ..runtime.compiling import made_from  # noqa: PLC0415
    from ..runtime.compiling import plan_sites  # noqa: PLC0415

    # Build 10 distinct subclasses of _W5Base (true megamorphic > 6) plus 1 with custom __getattribute__.
    subs: list[type] = []
    for i in range(10):
        @dc.dataclass(slots=True)
        @dc.class_options(no_gc=True)
        class _Sub(_W5Base):
            extra: int = i

        _Sub.__name__ = f'_W5Sub{i}'
        _Sub.__qualname__ = f'_W5Sub{i}'
        subs.append(_Sub)

    class _CustomGetattrSub(_W5Base):
        __slots__ = ()

        def __getattribute__(self, name: str) -> ta.Any:
            if name == 'tag':
                return 'custom'
            return super().__getattribute__(name)

    # Build 10 distinct subclasses of empty abstract base _W5EmptyBase sharing `val` at the same offset.
    empty_subs: list[type] = []
    for i in range(10):
        class _ESub(_W5EmptyBase):
            __slots__ = ('val', f'e{i}')

            def __init__(self, val: int) -> None:
                self.val = val

        _ESub.__name__ = f'_W5ESub{i}'
        _ESub.__qualname__ = f'_W5ESub{i}'
        empty_subs.append(_ESub)

    def sum_nodes(nodes: list[_W5Base]) -> float:
        acc = 0.0
        for n in nodes:
            acc += len(n.tag) + n.num + n.weight  # type: ignore[arg-type]
        return acc

    def call_method_mega(nodes: list[_W5Base], k: int) -> int:
        acc = 0
        for n in nodes:
            acc += n.score(k)
        return acc

    def mutate_nodes(nodes: list[_W5Base], delta: int, label: str) -> int:
        acc = 0
        for n in nodes:
            n.mark = n.num + delta
            n.note = label
            acc += n.mark + len(n.note)
        return acc

    def sum_empty_base(items: list[_W5EmptyBase]) -> int:
        acc = 0
        for it in items:
            acc += it.val  # type: ignore[attr-defined]
        return acc

    def hoist_vset(nodes: list[_W5Base], k: int) -> int:
        s = 0
        for n in nodes:
            for i in range(k):
                s += n.num + i
        return s

    def make_nodes() -> list[_W5Base]:
        return [cls(f't{i}', i + 1, float(i) * 0.5) for i, cls in enumerate(subs)]

    def make_empty_items() -> list[_W5EmptyBase]:
        return [cls(i * 3 + 1) for i, cls in enumerate(empty_subs)]

    check(sum_nodes, [lambda: (make_nodes(),)], [lambda: ([_CustomGetattrSub('ab', 5, 1.5)],)])
    check(call_method_mega, [lambda: (make_nodes(), 4)])
    check(mutate_nodes, [lambda: (make_nodes(), 7, 'ok')])
    check(sum_empty_base, [lambda: (make_empty_items(),)])
    check(hoist_vset, [lambda: (make_nodes(), 6)])

    with hir_session(direct_entries=True):
        nodes = make_nodes()
        eitems = make_empty_items()
        drive(sum_nodes, [(nodes,)])
        drive(call_method_mega, [(nodes, 4)])
        drive(mutate_nodes, [(nodes, 7, 'ok')])
        drive(sum_empty_base, [(eitems,)])
        drive(hoist_vset, [(nodes, 6)])

        g_sn = graph_of(sum_nodes)
        assert 'GuardVersionSet' in g_sn and 'LOAD_ATTR' not in g_sn, g_sn
        assert 'IsTypeVersion' not in g_sn, g_sn
        # All 3 reads (`tag`, `num`, `weight`) share the exact same version set -> CSE'd into ONE GuardVersionSet!
        assert g_sn.count('GuardVersionSet') == 1, g_sn
        assert (get_compiled_metadata(sum_nodes) or {}).get('frameless_offset') is not None

        g_cm = graph_of(call_method_mega)
        assert 'GuardVersionSet' in g_cm and 'LOAD_ATTR' not in g_cm, g_cm
        assert (get_compiled_metadata(call_method_mega) or {}).get('frameless_offset') is not None

        g_mn = graph_of(mutate_nodes)
        assert 'GuardVersionSet' in g_mn and 'StoreMember' in g_mn and 'StoreField' in g_mn, g_mn
        assert 'STORE_ATTR' not in g_mn and 'LOAD_ATTR' not in g_mn, g_mn
        assert (get_compiled_metadata(mutate_nodes) or {}).get('frameless_offset') is not None

        g_eb = graph_of(sum_empty_base)
        assert 'GuardVersionSet _W5EmptyBase.val' in g_eb and 'LOAD_ATTR' not in g_eb, g_eb
        assert (get_compiled_metadata(sum_empty_base) or {}).get('frameless_offset') is not None

        g_hv = graph_of(hoist_vset)
        assert 'GuardVersionSet' in g_hv and 'LoadMember' in g_hv, g_hv
        # Hoisted out of the inner `for i in range(k)` loop (appears before `for_iter range`)!
        assert g_hv.index('GuardVersionSet') < g_hv.index('for_iter range'), g_hv
        assert g_hv.index('LoadMember') < g_hv.index('for_iter range'), g_hv

        # Cross-arch codegen (`amd64` + `arm64`) for all GuardVersionSet forms.
        for fn in (sum_nodes, call_method_mega, mutate_nodes, sum_empty_base):
            md = get_compiled_metadata(fn)
            assert md is not None
            made = made_from(md)
            made = dc.replace(made, site_plans=plan_sites(fn.__code__, made.profile))
            for arch in ('amd64', 'arm64'):
                gen = generate(fn.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, (fn.__name__, arch)

        # Steady-state ZERO deopts across all 10 subclasses!
        d_sn = get_code_state(sum_nodes)['deopts']
        d_cm = get_code_state(call_method_mega)['deopts']
        d_mn = get_code_state(mutate_nodes)['deopts']
        d_eb = get_code_state(sum_empty_base)['deopts']
        for _ in range(20):
            assert sum_nodes(nodes) == sum(
                len(ta.cast(str, n.tag)) + n.num + n.weight for n in nodes
            )
            assert call_method_mega(nodes, 3) == sum(n.num + 3 for n in nodes)
            assert mutate_nodes(nodes, 2, 'hi') == sum((n.num + 2) + 2 for n in nodes)
            assert sum_empty_base(eitems) == sum(i * 3 + 1 for i in range(10))
        assert get_code_state(sum_nodes)['deopts'] == d_sn
        assert get_code_state(call_method_mega)['deopts'] == d_cm
        assert get_code_state(mutate_nodes)['deopts'] == d_mn
        assert get_code_state(sum_empty_base)['deopts'] == d_eb

        # Custom __getattribute__ subclass must NOT be in the version set and must invoke its hook!
        csub = _CustomGetattrSub('x', 10, 2.0)
        assert sum_nodes([csub]) == len('custom') + 10 + 2.0
        assert get_code_state(sum_nodes)['deopts'] > d_sn

        # Dynamic runtime subclass created AFTER compilation leaves cleanly with exact result.
        @dc.dataclass(slots=True)
        @dc.class_options(no_gc=True)
        class _LateSub(_W5Base):
            late: int = 99

        assert sum_nodes([_LateSub('hello', 7, 0.5)]) == 5 + 7 + 0.5

        # Dynamic descriptor override on one subclass invalidates its tp_version_tag -> leaves cleanly!
        d_before_mut = get_code_state(sum_nodes)['deopts']
        subs[3].tag = property(lambda self: 'overridden!')  # type: ignore[attr-defined]
        assert sum_nodes([nodes[3]]) == len('overridden!') + nodes[3].num + nodes[3].weight
        assert get_code_state(sum_nodes)['deopts'] > d_before_mut
        # Unmutated subclasses still hit the fast path with zero additional deopts!
        d_after_mut = get_code_state(sum_nodes)['deopts']
        assert sum_nodes([nodes[0], nodes[1], nodes[2]]) == sum(
            len(ta.cast(str, n.tag)) + n.num + n.weight for n in (nodes[0], nodes[1], nodes[2])
        )
        assert get_code_state(sum_nodes)['deopts'] == d_after_mut


def test_s5_compact_straight_line_and_loop_store_field_gating() -> None:
    """
    S5 footprint gating verification:
    - Straight-line `StoreField` sequences (like multi-field `__init__`) stay compact via shared `ll_store_attr_*`
      helpers rather than inlining ~1 KB per store.
    - Loop-body `StoreField` uses the trimmed `store_attr_values_keep_fast_inline` fast path for overwrites while
      falling back cleanly when `old0 == NULL` (maintaining inline insertion order with zero deopts).
    - Cross-arch (`amd64` + `arm64`) codegen succeeds cleanly.
    """

    from ...targets import Target  # noqa: PLC0415
    from ..runtime.compiling import generate  # noqa: PLC0415
    from ..runtime.compiling import made_from  # noqa: PLC0415
    from ..runtime.compiling import plan_sites  # noqa: PLC0415

    class BigInit:
        def __init__(self, x: int) -> None:
            self.f0 = x
            self.f1 = x + 1
            self.f2 = x + 2
            self.f3 = x + 3
            self.f4 = x + 4
            self.f5 = x + 5
            self.f6 = x + 6
            self.f7 = x + 7
            self.f8 = x + 8
            self.f9 = x + 9
            self.f10 = x + 10
            self.f11 = x + 11

    class LoopBox:
        def __init__(self, x: int, *, set_y: bool = True) -> None:
            self.x = x
            if set_y:
                self.y = x + 1

        def bump(self, d: int) -> int:
            self.x = self.x + d
            return self.x

    # Warm shared keys so `y` is in LoopBox's cached split keys.
    _ = LoopBox(0, set_y=True)

    def loop_store_fresh_and_overwrite(n: int) -> tuple[int, list[str]]:
        acc = 0
        last_keys: list[str] = []
        for i in range(n):
            b = LoopBox(i, set_y=False)
            # First write in loop hits `old0 == NULL` on a unique instance -> fallback updates insertion order.
            b.y = i * 2
            # Second write overwrites existing slot on the unique inline fast path.
            b.y = i * 3 + 1
            acc += b.bump(1) + b.y
            if i == n - 1:
                last_keys = list(b.__dict__.keys())
        return acc, last_keys

    check(loop_store_fresh_and_overwrite, [(4,), (6,)], [(1,), (8,)])

    with hir_session():
        drive(lambda i: BigInit(i), [(i,) for i in range(10)], until=BigInit.__init__)
        drive(loop_store_fresh_and_overwrite, [(4,), (5,)], until=loop_store_fresh_and_overwrite)
        assert wait_jit_idle()

        md_init = get_compiled_metadata(BigInit.__init__)
        assert md_init is not None and md_init.get('tier') == 'optimizing', md_init
        # 12 straight-line StoreFields in `__init__` must stay compact (used to inflate past 14 KB).
        assert md_init['code_bytes'] < 12000, md_init['code_bytes']

        d_init = get_code_state(BigInit.__init__)['deopts']
        d_loop = get_code_state(loop_store_fresh_and_overwrite)['deopts']
        for i in range(20):
            o = BigInit(i)
            assert o.f0 == i and o.f11 == i + 11
            assert list(o.__dict__.keys()) == [f'f{k}' for k in range(12)]
        acc, keys = loop_store_fresh_and_overwrite(10)
        assert acc == sum((i + 1) + (i * 3 + 1) for i in range(10))
        assert keys == ['x', 'y']
        assert get_code_state(BigInit.__init__)['deopts'] == d_init
        assert get_code_state(loop_store_fresh_and_overwrite)['deopts'] == d_loop

        for fn in (BigInit.__init__, LoopBox.bump, loop_store_fresh_and_overwrite):
            md = get_compiled_metadata(fn)
            assert md is not None
            made = made_from(md)
            made = dc.replace(made, site_plans=plan_sites(fn.__code__, made.profile))
            for arch in ('amd64', 'arm64'):
                gen = generate(fn.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, (fn.__name__, arch)


def test_getattr_hook_specialization_and_soundness() -> None:
    """
    Classes defining `__getattr__` without overriding `__getattribute__` (`slot_tp_getattr_hook` with
    `object.__getattribute__`) specialize present inline/slot/method/class-value/own-value reads and
    polymorphic `ll_getattr_site` caches, while ALWAYS preserving `__getattr__` fallback on absent slots
    (never using a direct `AttributeError` landing), preserving `__getattr__` after `@property` `AttributeError`,
    never bypassing custom `__getattribute__`, and invalidating immediately if `__getattribute__` is added later.
    """

    from ... import _rt  # noqa: PLC0415

    class HookBox:
        TAG = 77

        def __init__(self, x: int | None = 1) -> None:
            self.ga_calls = 0
            if x is not None:
                self.x = x

        def compute(self, d: int) -> int:
            return self.x + d

        @property
        def maybe_prop(self) -> int:
            if self.x < 0:
                raise AttributeError('maybe_prop')
            return self.x * 10

        def __getattr__(self, name: str) -> object:
            self.ga_calls += 1
            if name == 'x':
                return 'from_getattr_x'
            if name == 'maybe_prop':
                return 'from_getattr_prop'
            raise AttributeError(name)

    class SlottedHook:
        __slots__ = ('a', 'ga_calls')

        def __init__(self, a: int | None = 1) -> None:
            self.ga_calls = 0
            if a is not None:
                self.a = a

        def __getattr__(self, name: str) -> object:
            self.ga_calls += 1
            if name == 'a':
                return 'from_slot_getattr'
            raise AttributeError(name)

    class CustomGetAttribute:
        def __init__(self, x: int) -> None:
            object.__setattr__(self, 'x', x)
            object.__setattr__(self, 'ga_hits', 0)

        def __getattribute__(self, name: str) -> object:
            if name == 'x':
                hits = object.__getattribute__(self, 'ga_hits')
                object.__setattr__(self, 'ga_hits', hits + 1)
                return object.__getattribute__(self, 'x') + 1000
            return object.__getattribute__(self, name)

    # Extra plain classes so polymorphic `read_poly_x` exercises `ll_getattr_site` (> 4 types).
    class P1:
        def __init__(self, x: int) -> None:
            self.x = x

    class P2:
        def __init__(self, x: int) -> None:
            self.x = x

    class P3:
        def __init__(self, x: int) -> None:
            self.x = x

    class P4:
        def __init__(self, x: int) -> None:
            self.x = x

    def read_hook_x(o: HookBox) -> object:
        return o.x

    def read_hook_x_caught(o: HookBox) -> object:
        try:
            return o.x
        except AttributeError:
            return 'caught'

    def read_hook_missing_caught(o: HookBox) -> object:
        try:
            return o.no_such_attr
        except AttributeError:
            return 'caught'

    def read_hook_method_and_tag(o: HookBox, d: int) -> int:
        return o.compute(d) + o.TAG

    def read_hook_prop(o: HookBox) -> object:
        return o.maybe_prop

    def read_slot_caught(o: SlottedHook) -> object:
        try:
            return o.a
        except AttributeError:
            return 'caught'

    def read_poly_x(o: object) -> object:
        return o.x  # type: ignore[attr-defined]

    def read_custom_ga(o: CustomGetAttribute) -> object:
        return o.x

    h1 = HookBox(5)
    h_absent = HookBox(None)
    s1 = SlottedHook(9)
    s_absent = SlottedHook(None)
    c1 = CustomGetAttribute(7)

    assert _rt.has_generic_getattr(HookBox) is False
    assert _rt.plan_instance_attr(HookBox, 'x') is not None
    assert _rt.plan_instance_method(HookBox, 'compute') is not None
    assert _rt.plan_class_value(HookBox, 'TAG') is not None
    assert _rt.plan_slot_attr(SlottedHook, 'a') is not None
    assert _rt.plan_instance_attr(CustomGetAttribute, 'x') is None

    with hir_session(direct_entries=True):
        drive(read_hook_x, [(h1,)])
        drive(read_hook_x_caught, [(h1,)])
        drive(read_hook_missing_caught, [(h1,)])
        drive(read_hook_method_and_tag, [(h1, 3)])
        drive(read_hook_prop, [(h1,)])
        drive(read_slot_caught, [(s1,)])
        drive(read_poly_x, [(P1(1),), (P2(2),), (P3(3),), (P4(4),), (h1,), (c1,)])
        drive(read_custom_ga, [(c1,)])

        # 1. Present attributes emit LoadField (with NO AttributeError landing on HookBox/SlottedHook!).
        g_hx = graph_of(read_hook_x)
        g_hxc = graph_of(read_hook_x_caught)
        g_sc = graph_of(read_slot_caught)
        g_hm = graph_of(read_hook_method_and_tag)
        assert 'LoadField' in g_hx, g_hx
        lf_hxc = [ln for ln in g_hxc.splitlines() if 'LoadField' in ln]
        lf_sc = [ln for ln in g_sc.splitlines() if 'LoadField' in ln]
        assert lf_hxc and all('land' not in ln for ln in lf_hxc), g_hxc
        assert lf_sc and all('land' not in ln for ln in lf_sc), g_sc
        assert 'GuardUnshadowed' in g_hm, g_hm

        # 2. Present reads hit fast path with 0 deopts and 0 `__getattr__` calls.
        d_before = get_code_state(read_hook_x)['deopts']
        ga_before = h1.ga_calls
        assert [read_hook_x(h1) for _ in range(20)] == [5] * 20
        assert get_code_state(read_hook_x)['deopts'] == d_before
        assert h1.ga_calls == ga_before
        assert read_hook_method_and_tag(h1, 3) == 5 + 3 + 77

        # 3. Absent inline/slot attrs MUST invoke `__getattr__`, NEVER jump directly to `except AttributeError:`!
        assert read_hook_x(h_absent) == 'from_getattr_x'
        assert read_hook_x_caught(h_absent) == 'from_getattr_x'
        assert read_slot_caught(s_absent) == 'from_slot_getattr'
        assert read_hook_missing_caught(h1) == 'caught'

        # 4. `@property` raising `AttributeError` on `__getattr__` class MUST still run `__getattr__`!
        assert read_hook_prop(HookBox(4)) == 40
        assert read_hook_prop(HookBox(-1)) == 'from_getattr_prop'

        # 5. Polymorphic `ll_getattr_site`: fast path for HookBox present, `__getattr__` on absent, custom GA intact.
        assert read_poly_x(h1) == 5
        assert read_poly_x(h_absent) == 'from_getattr_x'
        c_hits_before = object.__getattribute__(c1, 'ga_hits')
        assert read_poly_x(c1) == 1007
        assert read_custom_ga(c1) == 1007
        assert object.__getattribute__(c1, 'ga_hits') == c_hits_before + 2

        # 6. Dynamically adding `__getattribute__` to HookBox invalidates compiled fast path immediately!
        def dynamic_getattribute(self: HookBox, name: str) -> object:
            if name == 'x':
                return 'intercepted'
            return object.__getattribute__(self, name)

        HookBox.__getattribute__ = dynamic_getattribute  # type: ignore[method-assign, assignment]
        try:
            assert _rt.plan_instance_attr(HookBox, 'x') is None
            assert read_hook_x(h1) == 'intercepted'
            assert read_poly_x(h1) == 'intercepted'
        finally:
            del HookBox.__getattribute__
        assert read_hook_x(h1) == 5

    # 7. Vault validation: `FieldPlanCheck(require_generic_getattr=True)` fails closed if class gains `__getattr__`.
    from ..vault.refs import ResolveContext  # noqa: PLC0415
    from ..vault.refs import SingletonRef  # noqa: PLC0415
    from ..vault.validation import FieldPlanCheck  # noqa: PLC0415
    from ..vault.validation import ValidationError  # noqa: PLC0415
    from ..vault.validation import validate_record  # noqa: PLC0415

    plan_x = _rt.plan_instance_attr(HookBox, 'x')
    assert plan_x is not None
    vctx = ResolveContext(read_hook_x.__code__)
    ref_hb = SingletonRef('__test_hookbox__')
    vctx.cache[ref_hb] = HookBox
    validate_record(FieldPlanCheck(ref_hb, 'x', 'instance', plan_x[1], plan_x[2], require_generic_getattr=False), vctx)
    with pytest.raises(ValidationError, match='PyObject_GenericGetAttr'):
        validate_record(
            FieldPlanCheck(ref_hb, 'x', 'instance', plan_x[1], plan_x[2], require_generic_getattr=True),
            vctx,
        )


def test_getattr3_default_and_attr_absent_cache(tmp_path) -> None:
    """
    3-arg `getattr(obj, const_name, default)` lowers to `GetAttrDefault` with lock-free positive and negative
    (`ATTR_ABSENT`) per-site caching across no-dict, inline-heap, and lazy-dict (`PyFunction_Type`) types,
    while never caching `ATTR_ABSENT` for `__getattr__`-hook classes and surviving Vault reload cleanly.
    """

    class PlainObj:
        def __init__(self, **kw) -> None:
            for k, v in kw.items():
                setattr(self, k, v)

    class SlottedObj:
        __slots__ = ('present',)

        def __init__(self, v) -> None:
            self.present = v

    class HookObj:
        def __init__(self, v) -> None:
            self.real = v

        def __getattr__(self, name: str):
            if name == '_mask_wrapped':
                return False
            raise AttributeError(name)

    class PropObj:
        @property
        def _mask_wrapped(self):
            raise AttributeError('missing prop')

    class ErrPropObj:
        @property
        def _mask_wrapped(self):
            raise ValueError('boom')

    def normal_fn():
        return 1

    def masked_fn():
        return 2

    masked_fn._mask_wrapped = False  # type: ignore[attr-defined]

    def probe_mask(obj, default=True):
        return getattr(obj, '_mask_wrapped', default)

    def probe_int_default(obj):
        return getattr(obj, '_mask_wrapped', 42)

    p_absent = PlainObj(a=1)
    p_present = PlainObj(_mask_wrapped=False)
    p_overflow = PlainObj(**{f'k{i}': i for i in range(30)})
    p_overflow_set = PlainObj(**{f'k{i}': i for i in range(30)}, _mask_wrapped='ov')
    sl_obj = SlottedObj(1)
    hook_obj = HookObj(9)
    prop_obj = PropObj()
    err_prop_obj = ErrPropObj()

    with hir_session(direct_entries=True):
        drive(probe_mask, [(p_absent, True), (123, True), ('s', True), (normal_fn, True)])
        g = graph_of(probe_mask)
        assert 'GetAttrDefault' in g, g

        drive(probe_int_default, [(p_absent,), (123,), (normal_fn,)])
        assert 'GetAttrDefault' in graph_of(probe_int_default)

        # Positive & negative fast paths across polymorphic types:
        for _ in range(50):
            # no-dict types (ATTR_ABSENT valid_off==0)
            assert probe_mask(123) is True
            assert probe_mask('abc') is True
            assert probe_mask(None) is True
            assert probe_mask([1, 2]) is True
            assert probe_mask(sl_obj) is True
            assert probe_int_default(123) == 42
            # inline-heap absent + present + overflowed managed dict
            assert probe_mask(p_absent) is True
            assert probe_mask(p_present) is False
            assert probe_mask(p_overflow) is True
            assert probe_mask(p_overflow_set) == 'ov'
            # lazy-dict PyFunction_Type: func_dict == NULL (fast ATTR_ABSENT) vs func_dict != NULL (slow hit)
            assert probe_mask(normal_fn) is True
            assert probe_mask(masked_fn) is False
            # __getattr__ hook MUST NOT be cached as ATTR_ABSENT — __getattr__ must still run!
            assert probe_mask(hook_obj) is False
            # @property raising AttributeError returns default; ValueError propagates!
            assert probe_mask(prop_obj) is True
            with pytest.raises(ValueError, match='boom'):
                probe_mask(err_prop_obj)

        # Dynamic mutations must invalidate cached ATTR_ABSENT immediately!
        # 1) Mutate inline-heap instance that previously hit ATTR_ABSENT:
        p_mut = PlainObj(a=2)
        assert probe_mask(p_mut) is True
        setattr(p_mut, '_mask_wrapped', 'now-set')
        assert probe_mask(p_mut) == 'now-set'
        delattr(p_mut, '_mask_wrapped')
        assert probe_mask(p_mut) is True

        # 2) Mutate normal_fn.__dict__ lazily:
        assert probe_mask(normal_fn) is True
        setattr(normal_fn, '_mask_wrapped', False)
        try:
            assert probe_mask(normal_fn) is False
        finally:
            delattr(normal_fn, '_mask_wrapped')
        assert probe_mask(normal_fn) is True

        # 3) Add class attribute to PlainObj:
        setattr(PlainObj, '_mask_wrapped', 'from-cls')
        try:
            assert probe_mask(p_absent) == 'from-cls'
        finally:
            delattr(PlainObj, '_mask_wrapped')
        assert probe_mask(p_absent) is True

        # 4) Dynamically attach __getattr__ to a previously plain class:
        class LaterHook:
            pass

        lh = LaterHook()
        assert probe_mask(lh) is True

        def _later_getattr(self: object, name: str) -> object:
            return 'hooked' if name == '_mask_wrapped' else None

        LaterHook.__getattr__ = _later_getattr  # type: ignore[attr-defined]
        assert probe_mask(lh) == 'hooked'

    # Vault relocation + reload round-trip for GetAttrDefault
    from ...config import VaultConfig  # noqa: PLC0415

    vdir = str(tmp_path / 'vault_ga3')
    with hir_session(
        vault=VaultConfig(cache_dir=vdir, use_bundled=False),
        direct_entries=True,
        fresh=True,
    ):
        drive(probe_mask, [(p_absent, True), (123, True), (normal_fn, True)])
        assert probe_mask(p_absent) is True
        assert probe_mask(p_present) is False
        assert probe_mask(masked_fn) is False
    with hir_session(
        vault=VaultConfig(cache_dir=vdir, use_bundled=False, read_only=True),
        direct_entries=True,
        fresh=True,
    ):
        assert probe_mask(123) is True
        assert probe_mask(p_absent) is True
        assert probe_mask(p_present) is False
        assert probe_mask(masked_fn) is False
        assert probe_mask(hook_obj) is False
