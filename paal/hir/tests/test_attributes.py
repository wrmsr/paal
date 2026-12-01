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
