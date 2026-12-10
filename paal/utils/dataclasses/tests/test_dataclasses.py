# ruff: noqa: PT009 PT027 UP006 UP045
import typing as ta
import unittest

import pytest

from ... import dataclasses as dc
from ..processing import _CACHED_HASH_ATTR


##


class TestIsImmediate(unittest.TestCase):
    class A:
        pass

    @dc.dataclass()
    class B:
        pass

    class C(B):
        pass

    @dc.dataclass()
    class D(B):
        pass

    def test_is_immediate(self):
        self.assertFalse(dc.is_immediate_dataclass(self.A))
        self.assertTrue(dc.is_immediate_dataclass(self.B))
        self.assertFalse(dc.is_immediate_dataclass(self.C))
        self.assertTrue(dc.is_immediate_dataclass(self.D))


##


@dc.dataclass()
class CountingHashThing:
    hash: int = 0
    num_times_hashed: int = 0

    def __hash__(self):
        self.num_times_hashed += 1
        return self.hash


class TestCacheHash(unittest.TestCase):
    def test_cache_hash(self):
        @dc.dataclass(frozen=True)
        class Foo:
            thing: CountingHashThing = dc.field(default_factory=CountingHashThing)

        f = Foo()
        h1 = hash(f)
        self.assertEqual(f.thing.num_times_hashed, 1)
        h2 = hash(f)
        self.assertEqual(f.thing.num_times_hashed, 2)
        self.assertEqual(h1, h2)

        dc.install_cache_hash()(Foo)

        f = Foo()
        h1 = hash(f)
        self.assertEqual(f.thing.num_times_hashed, 1)
        h2 = hash(f)
        self.assertEqual(f.thing.num_times_hashed, 1)
        self.assertEqual(h1, h2)

    def test_cache_hash_rejects_unhashable(self):
        # eq=True/frozen=False dataclasses set __hash__ to None - there is nothing to cache.
        @dc.dataclass()
        class Foo:
            i: int

        with self.assertRaises(TypeError):
            dc.install_cache_hash()(Foo)

    def test_cache_hash_rejects_default_hash(self):
        @dc.dataclass(eq=False)
        class Foo:
            i: int

        with self.assertRaises(TypeError):
            dc.install_cache_hash()(Foo)


##


class TestMaybePostInit(unittest.TestCase):
    def test_maybe_post_init(self):
        @dc.dataclass
        class A:
            l: list = dc.field(default_factory=list)

        @dc.dataclass
        class B(A):
            def __post_init__(self):
                dc.maybe_post_init(super())
                self.l.append('B')

        self.assertEqual(B().l, ['B'])

        @dc.dataclass
        class C(B):
            def __post_init__(self):
                dc.maybe_post_init(super())
                self.l.append('C')

        self.assertEqual(C().l, ['B', 'C'])

        @dc.dataclass
        class D(B):
            def __post_init__(self):
                dc.maybe_post_init(super())
                self.l.append('D')

        @dc.dataclass
        class E(D, C):
            def __post_init__(self):
                dc.maybe_post_init(super())
                self.l.append('E')

        self.assertEqual(E().l, ['B', 'C', 'D', 'E'])

    def test_maybe_post_init_bad(self):
        @dc.dataclass
        class Bad:
            def __post_init__(self):
                dc.maybe_post_init(self)

        with self.assertRaises(TypeError):
            Bad()


##


def test_dc_desc():
    @dc.dataclass()
    class Foo:
        __get__ = dc.dataclass_descriptor_method('fn')

        i: int
        fn: ta.Callable

        def __call__(self, i: int) -> int:
            return self.fn(i + self.i)

    assert Foo(1, lambda i: i + 1)(1) == 3

    class Bar:
        def _fn(self, i: int) -> int:
            return i + 1

        fn = Foo(1, _fn)

    assert Bar().fn(1) == 3  # type: ignore  # FIXME


##


@dc.install_repr(filter='omit_none')
@dc.dataclass()
class WithOmitNoneRepr:
    a: ta.Optional[str] = None
    b: ta.Optional[str] = None
    c: ta.Optional[str] = None


def test_filtered_repr():
    assert repr(WithOmitNoneRepr(b='hi')) == "WithOmitNoneRepr(b='hi')"


@dc.install_repr(terse=True)
@dc.dataclass()
class WithTerseRepr:
    a: str
    b: str


def test_terse_repr():
    assert repr(WithTerseRepr('hi', 'there')) == "WithTerseRepr('hi', 'there')"


##


@dc.dataclass(frozen=True)
class _Rec:
    a: int
    b: str = 'x'
    c: int = dc.field(default=7, init=False)
    k: ta.ClassVar[int] = 3


def test_replace_is_dataclasses_replace() -> None:
    r = _Rec(1)
    assert dc.replace(r) == dc.replace(r) == r and dc.replace(r) is not r
    assert dc.replace(r, b='y') == dc.replace(r, b='y') == _Rec(1, 'y')
    assert dc.replace(r, a=2, b='z') == _Rec(2, 'z')
    assert dc.field_names(_Rec) == ('a', 'b', 'c') == tuple(f.name for f in dc.fields(_Rec))
    with pytest.raises(TypeError):
        dc.replace(r, c=1)  # (init=False: dataclasses.replace refuses it too)
    with pytest.raises(TypeError):
        dc.replace(r, nope=1)  # type: ignore

    @dc.dataclass
    class WithInitVar:
        a: int
        scale: dc.InitVar[int]

    assert dc.replace(WithInitVar(1, 2), scale=3) == WithInitVar(1, 3)
    with pytest.raises(TypeError):
        dc.replace(WithInitVar(1, 2))  # type: ignore
    with pytest.raises(TypeError):
        dc.replace(WithInitVar(1))  # type: ignore

    @dc.dataclass
    class WithDefaultInitVar:
        a: int
        scale: dc.InitVar[int] = 1

    dc.replace(WithDefaultInitVar(1))
    assert dc.replace(WithDefaultInitVar(1), a=2) == WithDefaultInitVar(2, 1)
    assert dc.replace(WithDefaultInitVar(1), scale=2) == WithDefaultInitVar(1, 2)


##


def test_unboxed():
    @dc.dataclass()
    class Foo:
        x: int = dc.field() | dc.unboxed_as('i32')

    print(Foo(420))
    assert dc.fields_by_name(Foo)['x'].metadata['__paal_struct__']['unboxed'] == 'i32'


@dc.dataclass(frozen=True, slots=True)
@dc.no_gc(True)
@dc.unboxed('auto')
class _PicklableNoGcFrozen:
    x: int
    y: float
    flag: bool
    tag: str = 'ok'


@dc.dataclass(slots=True)
@dc.no_gc(True)
@dc.unboxed(True)
class _PicklableNoGcMutable:
    a: int = dc.field(default=0) | dc.unboxed_as('i32')
    b: float = dc.field(default=0.0) | dc.unboxed_as('f64')
    tag: str = 'm'


def test_no_gc_and_unboxed_validation() -> None:
    # no_gc requires slots=True.
    with pytest.raises(TypeError, match='no_gc requires slots=True'):
        @dc.dataclass()
        @dc.no_gc(True)
        class _BadNoSlots:
            x: int

    # Explicit class-level unboxed requires slots=True.
    with pytest.raises(TypeError, match='unboxed requires slots=True'):
        @dc.dataclass()
        @dc.unboxed('auto')
        class _BadUnboxedAuto:
            x: int

    with pytest.raises(TypeError, match='unboxed requires slots=True'):
        @dc.dataclass()
        @dc.unboxed(True)
        class _BadUnboxedTrue:
            x: int = dc.field() | dc.unboxed_as('i32')

    # Unknown class or field __paal_struct__ keys / invalid types fail fast.
    with pytest.raises(TypeError):
        @dc.dataclass(slots=True)
        class _BadClassKey:
            __paal_struct__: ta.ClassVar[dict[str, ta.Any]] = {'bogus': True}
            x: int

    with pytest.raises(ValueError):  # noqa
        @dc.dataclass(slots=True)
        @dc.unboxed(True)
        class _BadFieldType:
            x: int = dc.field(metadata={'__paal_struct__': {'unboxed': 'f128'}})

    # no_gc cannot inherit from a GC-tracked base.
    class _PyGcBase:
        __slots__ = ()

    with pytest.raises(TypeError, match='GC-tracked base'):
        @dc.dataclass(slots=True)
        @dc.no_gc(True)
        class _BadBase(_PyGcBase):
            x: int


def test_no_gc_and_unboxed_all_types_packing_and_raw_dict() -> None:
    import enum  # noqa: PLC0415
    import gc  # noqa: PLC0415

    from .... import _rt  # noqa: PLC0415

    class _Code(enum.IntEnum):
        A = 1
        B = 2

    # Source-of-truth raw __paal_struct__ dicts work identically without importing decorators.
    @dc.dataclass(frozen=True, slots=True)
    class RawAll:
        __paal_struct__: ta.ClassVar = {'no_gc': True, 'unboxed': True}

        i8: int = dc.field(metadata={'__paal_struct__': {'unboxed': 'i8'}, 'keep': 123})
        u8: int = dc.field() | dc.unboxed_as('u8')
        i16: int = dc.field() | dc.unboxed_as('i16')
        u16: int = dc.field() | dc.unboxed_as('u16')
        i32: int = dc.field() | dc.unboxed_as('i32')
        u32: int = dc.field() | dc.unboxed_as('u32')
        i64: int = dc.field() | dc.unboxed_as('i64')
        u64: int = dc.field() | dc.unboxed_as('u64')
        f32: float = dc.field() | dc.unboxed_as('f32')
        f64: float = dc.field() | dc.unboxed_as('f64')
        b: bool = dc.field() | dc.unboxed_as('bool')
        obj: str = 'hello'

    # Preserves existing field metadata keys alongside '__paal_struct__'.
    f_tagged = dc.field(metadata={'other': 'yes'}) | dc.unboxed_as('i32')
    assert f_tagged.metadata['other'] == 'yes'
    assert f_tagged.metadata['__paal_struct__']['unboxed'] == 'i32'
    assert dc.fields_by_name(RawAll)['i8'].metadata['keep'] == 123

    r = RawAll(-128, 255, -32768, 65535, -(1 << 31), (1 << 32) - 1, -(1 << 63), (1 << 64) - 1, 0.5, 3.25, True, 'z')
    assert not gc.is_tracked(r)
    assert id(r) not in {id(o) for o in gc.get_objects()}
    assert (r.i8, r.u8, r.i16, r.u16, r.i32, r.u32, r.i64, r.u64, r.f32, r.f64, r.b, r.obj) == (
        -128, 255, -32768, 65535, -(1 << 31), (1 << 32) - 1, -(1 << 63), (1 << 64) - 1, 0.5, 3.25, True, 'z',
    )
    for fname, expected_kind in (
            ('i8', 'i8'), ('u8', 'u8'), ('i16', 'i16'), ('u16', 'u16'),
            ('i32', 'i32'), ('u32', 'u32'), ('i64', 'i64'), ('u64', 'u64'),
            ('f32', 'f32'), ('f64', 'f64'), ('b', 'bool'),
    ):
        pm = _rt.plan_member_attr(RawAll, fname)
        assert pm is not None and pm[2] == expected_kind, (fname, pm)
    assert _rt.plan_slot_attr(RawAll, 'obj') is not None

    # Alignment packing shrinks interleaved bool/i64/bool/i64 from 32B payload down to 24B.
    @dc.dataclass(frozen=True, slots=True)
    @dc.no_gc(True)
    @dc.unboxed('auto')
    class Packed:
        a: bool
        b: int
        c: bool
        d: int

    assert Packed.__basicsize__ == object.__basicsize__ + 24

    # unboxed('auto') unboxes int/float/bool, keeps IntEnum, int|None, str, and unboxed_as(False) boxed.
    @dc.dataclass(frozen=True, slots=True)
    @dc.no_gc(True)
    @dc.unboxed('auto')
    class AutoMix:
        n: int
        x: float
        flag: bool
        code: _Code
        opt: int | None
        big: int = dc.field(default=0) | dc.unboxed_as(False)

    am = AutoMix(10, 2.5, True, _Code.B, None, 1 << 200)
    assert not gc.is_tracked(am)
    assert type(am.code) is _Code and am.code is _Code.B
    assert am.opt is None and am.big == (1 << 200)
    assert (_rt.plan_member_attr(AutoMix, 'n') or (0, 0, ''))[2] == 'i64'
    assert (_rt.plan_member_attr(AutoMix, 'x') or (0, 0, ''))[2] == 'f64'
    assert (_rt.plan_member_attr(AutoMix, 'flag') or (0, 0, ''))[2] == 'bool'
    assert _rt.plan_slot_attr(AutoMix, 'code') is not None
    assert _rt.plan_slot_attr(AutoMix, 'opt') is not None
    assert _rt.plan_slot_attr(AutoMix, 'big') is not None

    # unboxed(False) explicitly disables field-level unboxing.
    @dc.dataclass(frozen=True, slots=True)
    @dc.no_gc(True)
    @dc.unboxed(False)
    class DisabledUnbox:
        x: int = dc.field() | dc.unboxed_as('i32')

    du = DisabledUnbox(1 << 100)
    assert not gc.is_tracked(du)
    assert du.x == (1 << 100)
    assert _rt.plan_member_attr(DisabledUnbox, 'x') is None
    assert _rt.plan_slot_attr(DisabledUnbox, 'x') is not None


def test_no_gc_inheritance_copy_pickle_weakref_cycles_and_compiler_nodes() -> None:
    import copy  # noqa: PLC0415
    import gc  # noqa: PLC0415
    import pickle  # noqa: PLC0415
    import weakref  # noqa: PLC0415

    from ....asm.amd64.registers import Amd64Registers  # noqa: PLC0415
    from ....bytecode.decoding import HandlerInfo  # noqa: PLC0415
    from ....mir import nodes as mir  # noqa: PLC0415
    from ....qbe import il  # noqa: PLC0415
    from ....qbe import types as qbe_types  # noqa: PLC0415

    # Pickling, copy, deepcopy, FrozenInstanceError, hash, replace.
    pf = _PicklableNoGcFrozen(42, 1.5, True, 'tag')
    assert not gc.is_tracked(pf)
    assert copy.copy(pf) == pf
    assert copy.deepcopy(pf) == pf
    assert pickle.loads(pickle.dumps(pf)) == pf  # noqa: S301
    assert hash(pf) == hash(_PicklableNoGcFrozen(42, 1.5, True, 'tag'))
    assert dc.replace(pf, x=99) == _PicklableNoGcFrozen(99, 1.5, True, 'tag')
    with pytest.raises(dc.FrozenInstanceError):
        pf.x = 1  # type: ignore[misc]  # noqa

    pm = _PicklableNoGcMutable(7, 2.25, 'mut')
    assert not gc.is_tracked(pm)
    pm.a = 11
    assert copy.copy(pm) == pm
    assert copy.deepcopy(pm) == pm
    assert pickle.loads(pickle.dumps(pm)) == pm  # noqa: S301

    # Weakrefs + inheritance + super() + empty leaf + plain Python subclass.
    @dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
    @dc.no_gc(True)
    class Marker:
        pass

    @dc.dataclass(frozen=True, slots=True, weakref_slot=True)
    @dc.no_gc(True)
    @dc.unboxed('auto')
    class Base(Marker):
        k: int
        name: str

        def describe(self) -> str:
            return f'{self.name}:{self.k}'

    @dc.dataclass(frozen=True, slots=True)
    @dc.no_gc(True)
    @dc.unboxed('auto')
    class Sub(Base):
        scale: float = 2.0

        def describe(self) -> str:
            return super().describe() + f'*{self.scale}'

    @dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
    @dc.no_gc(True)
    class EmptyLeaf(Base):
        pass

    class PySub(Sub):
        __slots__ = ('extra',)

    s = Sub(3, 'a', 4.5)
    wr = weakref.ref(s)
    assert wr() is s and not gc.is_tracked(s)
    assert s.describe() == 'a:3*4.5'
    del s
    assert wr() is None

    el = EmptyLeaf(5, 'leaf')
    assert not gc.is_tracked(el)
    assert EmptyLeaf.__init__ is Base.__init__
    assert el != Base(5, 'leaf')

    ps = PySub(1, 'py', 3.0)
    object.__setattr__(ps, 'extra', [1, 2])
    assert gc.is_tracked(ps)
    del ps

    # GC-tracked unboxed struct breaks cycles cleanly via tp_traverse/tp_clear.
    def make_gc_cycle() -> weakref.ref[ta.Any]:
        @dc.dataclass(slots=True, weakref_slot=True)
        @dc.unboxed('auto')
        class GcNode:
            val: int
            nxt: ta.Any = None

        a = GcNode(1)
        b = GcNode(2, a)
        a.nxt = b
        assert gc.is_tracked(a)
        return weakref.ref(a)

    wrg = make_gc_cycle()
    gc.collect()
    assert wrg() is None

    # Local no_gc struct class itself collects cleanly (no C/ht_slots leak).
    def make_local_cls() -> weakref.ref[type]:
        @dc.dataclass(frozen=True, slots=True)
        @dc.no_gc(True)
        @dc.unboxed('auto')
        class Tmp:
            x: int
            s: str

        _ = Tmp(1, 'z')
        return weakref.ref(Tmp)

    wrt = make_local_cls()
    gc.collect()
    assert wrt() is None

    # Verify strictly-acyclic compiler nodes are non-GC.
    t = mir.Temp('v0')
    c = mir.Const(42)
    add = mir.Add(t, mir.Ty.L, t, c)
    assert not gc.is_tracked(qbe_types.Ref(qbe_types.RTMP, 5))
    assert not gc.is_tracked(qbe_types.Sym(qbe_types.SGLO, 1))
    assert not gc.is_tracked(t)
    assert not gc.is_tracked(c)
    assert not gc.is_tracked(add)
    assert not gc.is_tracked(il.Temp('t0'))
    assert not gc.is_tracked(Amd64Registers.RAX)
    assert not gc.is_tracked(HandlerInfo(10, 0, False))


def test_paal_struct_type_refcount_balanced_and_nested_qualname_and_abstract():
    import abc  # noqa: PLC0415
    import gc  # noqa: PLC0415
    import sys  # noqa: PLC0415

    from ...abstract import Abstract  # noqa: PLC0415
    from ...abstract import AbstractTypeError  # noqa: PLC0415

    # Nested no_gc dataclass preserves outer qualname.
    class Outer:
        @dc.dataclass(frozen=True, slots=True)
        @dc.no_gc(True)
        @dc.unboxed('auto')
        class Inner:
            x: int = 0

    assert Outer.Inner.__qualname__.endswith('Outer.Inner')

    # Per-thread type refcount stays strictly balanced without GC on direct struct and plain Python subclass.
    class PySub(Outer.Inner):
        pass

    for cls in (Outer.Inner, PySub):
        r0 = sys.getrefcount(cls)
        for _ in range(50):
            o = cls(7)
            del o
        assert sys.getrefcount(cls) == r0

    # no_gc dataclasses can inherit from Abstract while preserving abstract-method enforcement.
    @dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
    @dc.no_gc(True)
    class NoGcRole(Abstract):
        @abc.abstractmethod
        def compute(self) -> int:
            raise NotImplementedError

    with pytest.raises(TypeError):
        NoGcRole()  # type: ignore[abstract]

    with pytest.raises(AbstractTypeError):
        class MissingMethod(NoGcRole):
            pass

    @dc.dataclass(frozen=True, slots=True)
    @dc.no_gc(True)
    @dc.unboxed('auto')
    class ConcreteRole(NoGcRole):
        n: int

        def compute(self) -> int:
            return self.n * 2

    inst = ConcreteRole(21)
    assert inst.compute() == 42
    assert not gc.is_tracked(inst)
    assert not (ConcreteRole.__flags__ & (1 << 14))


@pytest.mark.parametrize('slots', [False, True])
def test_cached_hash_new(slots):
    @dc.dataclass(frozen=True, slots=slots)  # type: ignore
    @dc.class_extra_options(cache_hash=True)
    class Foo:
        x: int
        y: int

    foo = Foo(1, 2)
    assert not hasattr(foo, _CACHED_HASH_ATTR)
    h = hash(foo)
    assert h == hash(Foo(1, 2))
    assert getattr(foo, _CACHED_HASH_ATTR) == h
