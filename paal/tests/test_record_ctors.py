"""
NamedTuples constructed directly (docs/45): a CALL whose callee was always one NamedTuple class, called with exactly
its fields, builds the instance as tuple_subtype_new does - no generic type call, no Python __new__ frame, no
intermediate tuple. The first step toward escape analysis (docs/46). Every way it must step aside, against the
interpreter: defaults, keywords, another class, __new__ replaced or its code swapped, the generated namespace's
_tuple_new rebound, monitoring wanting the __new__'s events.
"""
import collections
import dataclasses
import gc
import sys
import traceback
import typing as ta

import pytest

from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend


##


class Vec(ta.NamedTuple):
    x: float
    y: float


P3 = collections.namedtuple('P3', 'a b c', defaults=(0,))  # noqa: PYI024


class Custom(Vec):
    __slots__ = ()

    def __new__(cls, x, y):  # noqa: ANN001, ANN204
        return super().__new__(cls, x * 10, y * 10)


def make_vecs(n):  # noqa: ANN001, ANN201
    return [Vec(float(i), 1.0) for i in range(n)]


def make_p3(n):  # noqa: ANN001, ANN201
    return [P3(i, 'b', [i]) for i in range(n)], P3(1, 2), P3(1, b=2, c=3)


def make_any(cls, n):  # noqa: ANN001, ANN201
    return [cls(i, i) for i in range(n)]


def make_pairs(n):  # noqa: ANN001, ANN201
    return [tuple(Vec(i, -i - 1)) for i in range(n)]  # (asymmetric: swapped fields show)


def _planned(fn) -> bool:  # noqa: ANN001
    cells = (get_compiled_metadata(fn) or {}).get('global_cache')
    return cells is not None and any(isinstance(k, tuple) and k[0] == -2 for k in cells.offsets)


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_construction_matches_the_interpreter() -> None:
    expected_vecs, expected_p3 = make_vecs(20), make_p3(5)
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(make_vecs, 20)
        assert _planned(make_vecs)
        for _ in range(3):
            got = make_vecs(20)
            assert got == expected_vecs
            assert all(type(v) is Vec for v in got)
            assert [hash(v) for v in got] == [hash(v) for v in expected_vecs]
            assert repr(got[3]) == repr(expected_vecs[3]) and got[3]._fields == ('x', 'y')
        drive_to_optimized(make_p3, 5)
        assert make_p3(5) == expected_p3  # the defaults and keyword calls are never planned: the ordinary call

        shared = object()
        before = sys.getrefcount(shared)
        items = [P3(shared, shared, shared) for _ in range(1)]  # (warm the comprehension's site)
        del items
        drive_to_optimized(make_any, P3, 3)
        built = [make_any(P3, 50) for _ in range(5)]
        del built
        holder = [Vec(shared, shared) for _ in range(100)]  # type: ignore[arg-type]
        assert all(v.x is shared for v in holder)
        del holder
        assert sys.getrefcount(shared) == before


def test_every_way_it_steps_aside() -> None:
    straight = [(i, -i - 1) for i in range(3)]
    swapped = [(-i - 1, i) for i in range(3)]
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(make_any, Vec, 3)
        drive_to_optimized(make_pairs, 3)
        assert _planned(make_pairs)
        assert make_pairs(3) == straight
        assert make_any(Vec, 3) == [Vec(0, 0), Vec(1, 1), Vec(2, 2)]
        assert make_any(Custom, 2) == [Custom(0, 0), Custom(1, 1)]  # another class at the site: its own __new__
        assert make_any(Custom, 2)[1] == (10, 10)

        new = Vec.__dict__['__new__']
        fn = new.__func__
        namespace = fn.__globals__
        original = namespace['_tuple_new']
        namespace['_tuple_new'] = lambda cls, args: tuple.__new__(cls, (args[1], args[0]))  # the namespace rebound
        try:
            for _ in range(4):  # (the first call may refill the site's cell; the later ones read through it)
                assert make_pairs(3) == swapped
        finally:
            namespace['_tuple_new'] = original
        assert make_pairs(3) == straight

        saved_code = fn.__code__
        fn.__code__ = eval('lambda _cls, x, y: _tuple_new(_cls, (y, x))', {}).__code__  # noqa: S307  # another body
        try:
            assert make_pairs(3) == swapped
        finally:
            fn.__code__ = saved_code
        assert make_pairs(3) == straight

        Vec.__new__ = staticmethod(lambda cls, x, y: tuple.__new__(cls, (y, x)))  # type: ignore[assignment]
        try:
            assert make_pairs(3) == swapped  # the class's version moved
        finally:
            Vec.__new__ = new  # type: ignore[method-assign]
        assert make_pairs(3) == straight


def test_monitoring_the_generated_new_sees_each_call() -> None:
    mon = sys.monitoring
    tool = 3
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(make_any, Vec, 3)
        code = Vec.__dict__['__new__'].__func__.__code__
        starts: list = []
        expected = [Vec(i, i) for i in range(4)]
        mon.use_tool_id(tool, 'paal-record-ctors')
        try:
            mon.register_callback(tool, mon.events.PY_START, lambda c, off: starts.append(c))
            mon.set_local_events(tool, code, mon.events.PY_START)
            got = make_any(Vec, 4)
        finally:
            mon.set_local_events(tool, code, 0)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)
        assert got == expected
        assert starts.count(code) == 4, starts


@dataclasses.dataclass(frozen=True)
class FVec:
    x: float
    y: float
    z: float = 0.0


@dataclasses.dataclass
class Plain:
    a: object
    b: object


@dataclasses.dataclass(frozen=True, slots=True)
class Slotted:
    p: object
    q: object


@dataclasses.dataclass(frozen=True)
class Validated:
    v: int

    def __post_init__(self) -> None:
        if self.v < 0:
            raise ValueError('negative')


def build(n):  # noqa: ANN001, ANN201
    return [(FVec(float(i), -1.0, 2.0), Plain(i, [i]), Slotted(i, -i)) for i in range(n)]


def plain_pairs(n):  # noqa: ANN001, ANN201
    return [(p.a, p.b) for p in [Plain(i, -i - 1) for i in range(n)]]  # (asymmetric: swapped fields show)


def build_validated(xs):  # noqa: ANN001, ANN201
    return [Validated(x) for x in xs]


def test_dataclasses_constructed_directly_match_the_interpreter() -> None:
    expected = build(10)
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(build, 10)
        md = get_compiled_metadata(build) or {}
        assert md.get('method_cache_keepalive'), md  # (the planned stores are pinned with the code)
        gc.collect()  # anything unpinned would be freed now
        for _ in range(3):
            got = build(10)
            assert got == expected
            assert [repr(t) for t in got] == [repr(t) for t in expected]
            assert [hash(t[0]) for t in got] == [hash(t[0]) for t in expected]
            assert [list(vars(t[0])) for t in got] == [['x', 'y', 'z']] * 10  # the inline values' insertion order
            assert [list(vars(t[1])) for t in got] == [['a', 'b']] * 10
        shared = object()
        before = sys.getrefcount(shared)
        made = [build(5) for _ in range(20)]
        holder = [Plain(shared, shared) for _ in range(50)]
        del made, holder
        assert sys.getrefcount(shared) == before

        expected_v = build_validated([1, 2])
        drive_to_optimized(build_validated, [1, 2])
        assert build_validated([1, 2]) == expected_v
        with pytest.raises(ValueError, match='negative') as info:
            build_validated([1, -1])
        names = [entry.name for entry in traceback.extract_tb(info.value.__traceback__)]
        assert names[-2:] == ['__init__', '__post_init__'], names  # the ordinary path: __init__'s frame is there


def test_every_way_dataclass_construction_steps_aside() -> None:
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(make_any, Plain, 3)
        assert [vars(p) for p in make_any(Plain, 2)] == [{'a': 0, 'b': 0}, {'a': 1, 'b': 1}]

        init = Plain.__dict__['__init__']
        saved = init.__code__

        def swapped(self, a, b):  # noqa: ANN001, ANN202
            self.a, self.b = b, a

        drive_to_optimized(plain_pairs, 3)
        assert plain_pairs(3) == [(0, -1), (1, -2), (2, -3)]
        init.__code__ = swapped.__code__  # the same function, another body
        try:
            assert plain_pairs(3) == [(-1, 0), (-2, 1), (-3, 2)]
        finally:
            init.__code__ = saved
        assert plain_pairs(3) == [(0, -1), (1, -2), (2, -3)]

        drive_to_optimized(build, 3)
        finit = FVec.__dict__['__init__']
        cell = dict(zip(finit.__code__.co_freevars, finit.__closure__))['__dataclass_builtins_object__']

        class Recording:
            seen: ta.ClassVar[list] = []

            @staticmethod
            def __setattr__(obj, name, value):  # type: ignore[override]  # noqa: ANN001, ANN205, PLE0302
                Recording.seen.append(name)
                object.__setattr__(obj, name, value)

        cell.cell_contents = Recording  # the frozen form's object.__setattr__ comes from this cell
        try:
            build(2)
            assert Recording.seen[:3] == ['x', 'y', 'z'], Recording.seen
        finally:
            cell.cell_contents = object
        Recording.seen.clear()
        assert build(2) == [(FVec(0.0, -1.0, 2.0), Plain(0, [0]), Slotted(0, 0)),
                            (FVec(1.0, -1.0, 2.0), Plain(1, [1]), Slotted(1, -1))]
        assert not Recording.seen

        replaced = Plain.__init__

        def other_init(self, a, b):  # noqa: ANN001, ANN202
            self.a = self.b = 'r'

        Plain.__init__ = other_init  # type: ignore[method-assign]
        try:
            assert [vars(p) for p in make_any(Plain, 1)] == [{'a': 'r', 'b': 'r'}]  # the class's version moved
        finally:
            Plain.__init__ = replaced  # type: ignore[method-assign]


def test_monitoring_a_dataclass_init_sees_each_call() -> None:
    mon = sys.monitoring
    tool = 3
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(make_any, Plain, 3)
        code = Plain.__dict__['__init__'].__code__
        starts: list = []
        expected = [Plain(i, i) for i in range(4)]
        mon.use_tool_id(tool, 'paal-dataclass-ctors')
        try:
            mon.register_callback(tool, mon.events.PY_START, lambda c, off: starts.append(c))
            mon.set_local_events(tool, code, mon.events.PY_START)
            got = make_any(Plain, 4)
        finally:
            mon.set_local_events(tool, code, 0)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)
        assert got == expected
        assert starts.count(code) == 4, starts


class HandWritten:
    def __init__(self, a, b):  # noqa: ANN001
        self.a = a
        self.b = b


class WithLogic:
    def __init__(self, a, b):  # noqa: ANN001
        self.a = a
        self.b = b * 2  # not the generated shape


def build_classes(n):  # noqa: ANN001, ANN201
    return [(vars(HandWritten(i, -i)), vars(WithLogic(i, -i))) for i in range(n)]


def test_only_the_generated_shape_is_constructed_directly() -> None:
    # recognition is by structure: a hand-written __init__ of exactly the generated shape counts, one doing anything
    # more does not - both against the interpreter
    expected = build_classes(5)
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(build_classes, 5)
        assert sorted((md.get('record_ctors') or {}).values()) == ['dataclass'], md
        for _ in range(3):
            assert build_classes(5) == expected


class WithConstants:
    def __init__(self, a, b):  # noqa: ANN001
        self.b = b               # (out of parameter order)
        self.link = None
        self.count = 0
        self.pair = (1, 'two')   # a code constant (immortal in the free-threaded build)
        self.a = a


def build_with_constants(n):  # noqa: ANN001, ANN201
    return [WithConstants(i, -i) for i in range(n)]


def test_constant_fields_and_any_order() -> None:
    expected = [vars(w) for w in build_with_constants(6)]
    consts = WithConstants.__init__.__code__.co_consts
    pair = next(c for c in consts if type(c) is tuple)
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(build_with_constants, 6)
        assert (md.get('record_ctors') or {}) != {}, md
        for _ in range(3):
            got = build_with_constants(6)
            assert [vars(w) for w in got] == expected
            assert [list(vars(w)) for w in got] == [['b', 'link', 'count', 'pair', 'a']] * 6  # insertion order
            assert all(w.pair is pair for w in got)
