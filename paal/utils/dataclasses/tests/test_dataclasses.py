# ruff: noqa: PT009 PT027 UP006 UP045
import typing as ta

import pytest

from ... import dataclasses as dc
from ..names import CACHED_HASH_ATTR


##


def test_is_immediate():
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

    assert not dc.is_immediate_dataclass(A)
    assert dc.is_immediate_dataclass(B)
    assert not dc.is_immediate_dataclass(C)
    assert dc.is_immediate_dataclass(D)


##


def test_maybe_post_init():
    @dc.dataclass
    class A:
        l: list = dc.field(default_factory=list)

    @dc.dataclass
    class B(A):
        def __post_init__(self):
            dc.maybe_post_init(super())
            self.l.append('B')

    assert B().l == ['B']

    @dc.dataclass
    class C(B):
        def __post_init__(self):
            dc.maybe_post_init(super())
            self.l.append('C')

    assert C().l == ['B', 'C']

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

    assert E().l == ['B', 'C', 'D', 'E']


def test_maybe_post_init_bad():
    @dc.dataclass
    class Bad:
        def __post_init__(self):
            dc.maybe_post_init(self)

    with pytest.raises(TypeError):  # noqa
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
        x: int = dc.field() | dc.field_options(unboxed='i32')

    print(Foo(420))
    assert dc.get_field_options(dc.fields_by_name(Foo)['x']).unboxed == 'i32'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _PicklableNoGcFrozen:
    x: int
    y: float
    flag: bool
    tag: str = 'ok'


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _PicklableNoGcMutable:
    a: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    b: float = dc.field(default=0.0) | dc.field_options(unboxed='f64')
    tag: str = 'm'


def test_no_gc_and_unboxed_validation() -> None:
    # no_gc requires slots=True.
    with pytest.raises(TypeError, match='no_gc requires slots=True'):
        @dc.dataclass()
        @dc.class_options(no_gc=True)
        class _BadNoSlots:
            x: int

    # Explicit class-level unboxed requires slots=True.
    with pytest.raises(TypeError, match='unboxed requires slots=True'):
        @dc.dataclass()
        @dc.class_options(unboxed='auto')
        class _BadUnboxedAuto:
            x: int

    with pytest.raises(TypeError, match='unboxed requires slots=True'):
        @dc.dataclass()
        @dc.class_options(unboxed=True)
        class _BadUnboxedTrue:
            x: int = dc.field() | dc.field_options(unboxed='i32')

    # Invalid class or field options fail fast.
    with pytest.raises(TypeError):
        dc.class_options(bogus=True)  # type: ignore[call-arg]

    with pytest.raises(ValueError):  # noqa
        dc.field_options(unboxed='f128')  # type: ignore[arg-type]

    # no_gc cannot inherit from a GC-tracked base.
    class _PyGcBase:
        __slots__ = ()

    with pytest.raises(TypeError, match='GC-tracked base'):
        @dc.dataclass(slots=True)
        @dc.class_options(no_gc=True)
        class _BadBase(_PyGcBase):
            x: int


def test_no_gc_and_unboxed_all_types_packing() -> None:
    import enum  # noqa: PLC0415
    import gc  # noqa: PLC0415

    from .... import _rt  # noqa: PLC0415

    class _Code(enum.IntEnum):
        A = 1
        B = 2

    # Stackable unified `class_options` and `field_options` merge cleanly alongside compat proxies.
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True)
    @dc.class_options(unboxed=True)
    class RawAll:
        i8: int = dc.field(metadata={'keep': 123}) | dc.field_options(unboxed='i8')
        u8: int = dc.field() | dc.field_options(unboxed='u8')
        i16: int = dc.field() | dc.field_options(unboxed='i16')
        u16: int = dc.field() | dc.field_options(unboxed='u16')
        i32: int = dc.field() | dc.field_options(unboxed='i32')
        u32: int = dc.field() | dc.field_options(unboxed='u32')
        i64: int = dc.field() | dc.field_options(unboxed='i64')
        u64: int = dc.field() | dc.field_options(unboxed='u64')
        f32: float = dc.field() | dc.field_options(unboxed='f32')
        f64: float = dc.field() | dc.field_options(unboxed='f64')
        b: bool = dc.field() | dc.field_options(unboxed='bool')
        obj: str = 'hello'

    # Preserves existing field metadata keys alongside `FieldOptions`.
    f_tagged = dc.field(metadata={'other': 'yes'}) | dc.field_options(unboxed='i32')
    assert f_tagged.metadata['other'] == 'yes'
    assert dc.get_field_options(f_tagged).unboxed == 'i32'
    assert dc.fields_by_name(RawAll)['i8'].metadata['keep'] == 123

    r = RawAll(-128, 255, -32768, 65535, -(1 << 31), (1 << 32) - 1, -(1 << 63), (1 << 64) - 1, 0.5, 3.25, True, 'z')
    assert not gc.is_tracked(r)
    assert id(r) not in {id(o) for o in gc.get_objects()}
    assert (r.i8, r.u8, r.i16, r.u16, r.i32, r.u32, r.i64, r.u64, r.f32, r.f64, r.b, r.obj) == (
        -128, 255, -32768, 65535, -(1 << 31), (1 << 32) - 1, -(1 << 63), (1 << 64) - 1, 0.5, 3.25, True, 'z',
    )
    for fname, expected_kind in (
            ('i8', 'i8'),
            ('u8', 'u8'),
            ('i16', 'i16'),
            ('u16', 'u16'),
            ('i32', 'i32'),
            ('u32', 'u32'),
            ('i64', 'i64'),
            ('u64', 'u64'),
            ('f32', 'f32'),
            ('f64', 'f64'),
            ('b', 'bool'),
    ):
        pm = _rt.plan_member_attr(RawAll, fname)
        assert pm is not None and pm[2] == expected_kind, (fname, pm)
    assert _rt.plan_slot_attr(RawAll, 'obj') is not None

    # Alignment packing shrinks interleaved bool/i64/bool/i64 from 32B payload down to 24B.
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class Packed:
        a: bool
        b: int
        c: bool
        d: int

    assert Packed.__basicsize__ == object.__basicsize__ + 24

    # unboxed('auto') unboxes int/float/bool, keeps IntEnum, int|None, str, and unboxed_as(False) boxed.
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class AutoMix:
        n: int
        x: float
        flag: bool
        code: _Code
        opt: int | None
        big: int = dc.field(default=0) | dc.field_options(unboxed=False)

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
    @dc.class_options(no_gc=True, unboxed=False)
    class DisabledUnbox:
        x: int = dc.field() | dc.field_options(unboxed='i32')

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
    @dc.class_options(no_gc=True)
    class Marker:
        pass

    @dc.dataclass(frozen=True, slots=True, weakref_slot=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class Base(Marker):
        k: int
        name: str

        def describe(self) -> str:
            return f'{self.name}:{self.k}'

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class Sub(Base):
        scale: float = 2.0

        def describe(self) -> str:
            return super().describe() + f'*{self.scale}'

    @dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
    @dc.class_options(no_gc=True)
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
        @dc.class_options(unboxed='auto')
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
        @dc.class_options(no_gc=True, unboxed='auto')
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
    assert not gc.is_tracked(qbe_types.Ins(0, 0, qbe_types.make_ref(qbe_types.RTMP, 5), qbe_types.R, qbe_types.R))
    assert not gc.is_tracked(qbe_types.BSet())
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
        @dc.class_options(no_gc=True, unboxed='auto')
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
    @dc.class_options(no_gc=True)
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
    @dc.class_options(no_gc=True, unboxed='auto')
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
    @dc.class_options(cache_hash=True)
    class Foo:
        x: int
        y: int

    foo = Foo(1, 2)
    assert not hasattr(foo, CACHED_HASH_ATTR)
    h = hash(foo)
    assert h == hash(Foo(1, 2))
    assert getattr(foo, CACHED_HASH_ATTR) == h


def test_cached_hash_structs_and_inheritance():
    import copy
    import gc
    import threading

    from .... import _rt

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, arena=True, unboxed='auto', cache_hash=True)
    class PodCached:
        x: int
        y: int

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, arena=True, cache_hash=True)
    class ObjCached:
        name: str

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed='auto', cache_hash=True)
    class SubCached(PodCached):
        z: int

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class SubUncached(PodCached):
        z: int

    @dc.dataclass(frozen=True, slots=True, eq=False)
    @dc.class_options(no_gc=True, unboxed='auto')
    class SubInheritHash(PodCached):
        z: int

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, cache_hash=True)
    class EmptyCached:
        pass

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, cache_hash=True)
    class ExplicitEqCached:  # noqa: PLW1641
        x: int

        def __eq__(self, other: object) -> bool:
            return isinstance(other, ExplicitEqCached) and self.x == other.x

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(unboxed='auto', cache_hash=True)
    class StrOnlyAutoUnboxed:
        s: str

    @dc.dataclass(frozen=True, slots=True, init=False)
    @dc.class_options(cache_hash=True)
    class InitFalseCached:
        x: int

        def __init__(self, x: int) -> None:
            object.__setattr__(self, 'x', x)

    assert not _rt.is_pod_struct_type(PodCached)  # pure-Python cached-hash object slot
    assert _rt.is_arena_struct_type(PodCached)
    assert not gc.is_tracked(PodCached(1, 2))

    p = PodCached(10, 20)
    assert not hasattr(p, CACHED_HASH_ATTR)
    h = hash(p)
    assert h == hash((10, 20))
    assert getattr(p, CACHED_HASH_ATTR) == h
    assert hash(p) == h
    assert p.__hash__() == h

    with _rt.Arena() as a:
        pa = a.alloc(PodCached, 10, 20)
        assert not hasattr(pa, CACHED_HASH_ATTR)
        assert hash(pa) == h
        assert getattr(pa, CACHED_HASH_ATTR) == h

    o = ObjCached('abc')
    assert not hasattr(o, CACHED_HASH_ATTR)
    assert hash(o) == hash(('abc',))
    assert getattr(o, CACHED_HASH_ATTR) == hash(('abc',))

    ee = ExplicitEqCached(42)
    assert not hasattr(ee, CACHED_HASH_ATTR)
    assert hash(ee) == hash((42,))
    assert getattr(ee, CACHED_HASH_ATTR) == hash((42,))

    so = StrOnlyAutoUnboxed('hello')
    assert not hasattr(so, CACHED_HASH_ATTR)
    assert hash(so) == hash(('hello',))
    assert getattr(so, CACHED_HASH_ATTR) == hash(('hello',))

    ifc = InitFalseCached(7)
    assert not hasattr(ifc, CACHED_HASH_ATTR)
    assert hash(ifc) == hash((7,))
    assert getattr(ifc, CACHED_HASH_ATTR) == hash((7,))

    # Subclass reuses base's cached-hash slot rather than duplicating it.
    assert SubCached.__basicsize__ == PodCached.__basicsize__ + 8
    sc = SubCached(1, 2, 3)
    assert not hasattr(sc, CACHED_HASH_ATTR)
    assert hash(sc) == hash((1, 2, 3))
    assert getattr(sc, CACHED_HASH_ATTR) == hash((1, 2, 3))

    su = SubUncached(1, 2, 3)
    assert not hasattr(su, CACHED_HASH_ATTR)
    assert hash(su) == hash((1, 2, 3))
    assert not hasattr(su, CACHED_HASH_ATTR)

    si = SubInheritHash(1, 2, 3)
    assert not hasattr(si, CACHED_HASH_ATTR)
    assert hash(si) == hash((1, 2))
    assert getattr(si, CACHED_HASH_ATTR) == hash((1, 2))

    class PlainSub(PodCached):
        pass

    ps = PlainSub(5, 6)
    assert not hasattr(ps, CACHED_HASH_ATTR)
    assert hash(ps) == hash((5, 6))
    assert getattr(ps, CACHED_HASH_ATTR) == hash((5, 6))

    e = EmptyCached()
    assert not hasattr(e, CACHED_HASH_ATTR)
    assert hash(e) == hash(())
    assert not hasattr(e, CACHED_HASH_ATTR)

    # copy / deepcopy / replace
    p2 = copy.copy(p)
    assert p2 == p and not hasattr(p2, CACHED_HASH_ATTR) and hash(p2) == h
    p3 = copy.deepcopy(p)
    assert p3 == p and not hasattr(p3, CACHED_HASH_ATTR) and hash(p3) == h
    p4 = dc.replace(p, y=99)
    assert not hasattr(p4, CACHED_HASH_ATTR) and hash(p4) == hash((10, 99))

    # Edge case: hash values of 0 and -1 (which Python normalizes to -2).
    class HashZero:
        def __hash__(self) -> int:
            return 0

    class HashNegOne:
        def __hash__(self) -> int:
            return -1

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, cache_hash=True)
    class EdgeHash:
        v: object

    eh0 = EdgeHash(HashZero())
    assert hash(eh0) == hash((HashZero(),))
    assert getattr(eh0, CACHED_HASH_ATTR) == hash((HashZero(),))
    eh1 = EdgeHash(HashNegOne())
    assert hash(eh1) == hash((HashNegOne(),))
    assert getattr(eh1, CACHED_HASH_ATTR) == hash((HashNegOne(),))

    # Concurrent hashing under free-threading (atomic relaxed slot, no races).
    shared = [PodCached(i, i * 3) for i in range(64)]
    expected = [hash((i, i * 3)) for i in range(64)]
    errs: list[BaseException] = []

    def worker() -> None:
        try:
            for _ in range(50):
                for obj, exp in zip(shared, expected):
                    assert hash(obj) == exp
        except BaseException as exc:  # noqa: BLE001
            errs.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errs, errs


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, arena=True, unboxed=True, cache_hash=True)
class _InlineSym:
    type: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    id: int = dc.field(default=0) | dc.field_options(unboxed='i32')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, arena=True, unboxed=True)
class _InlineFrozenOuter:
    tag: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    sym: _InlineSym = dc.field(default=_InlineSym()) | dc.field_options(inline=True)
    label: str = ''


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, arena=True, unboxed=True)
class _InlineMutableOuter:
    kind: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    sym: _InlineSym = dc.field(default=_InlineSym()) | dc.field_options(inline=True)
    bits: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, arena=True, unboxed=True)
class _InlineFrozenNullableOuter:
    tag: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    sym: _InlineSym | None = dc.field(default=None) | dc.field_options(inline=True)
    label: str = ''


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, arena=True, unboxed=True)
class _InlineMutableNullableOuter:
    kind: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    sym: _InlineSym | None = dc.field(default=None) | dc.field_options(inline=True)
    bits: int = 0


def test_inline_field_validation() -> None:
    @dc.dataclass(frozen=True, slots=True)
    class FrozenTarget:
        a: int
        b: str = 'x'

    @dc.dataclass(slots=True)
    class MutableTarget:
        a: int

    @dc.dataclass(frozen=True)
    class NoSlotsTarget:
        a: int

    @dc.dataclass(frozen=True, slots=True)
    class PostInitTarget:
        a: int

        def __post_init__(self) -> None:
            pass

    @dc.dataclass(frozen=True, slots=True)
    class CustomInitTarget:
        a: int

        def __init__(self, a: int) -> None:
            object.__setattr__(self, 'a', a)

    @dc.dataclass(frozen=True, slots=True)
    class InitVarTarget:
        a: int
        iv: dc.InitVar[int] = 0

    @dc.dataclass(frozen=True, slots=True)
    class NoInitFieldTarget:
        a: int
        b: int = dc.field(default=1, init=False)

    # 1. inline requires slots=True on container.
    with pytest.raises(TypeError, match='inline requires slots=True'):
        @dc.dataclass()
        class _BadContainerNoSlots:
            x: FrozenTarget = dc.field() | dc.field_options(inline=True)

    # 2. inline cannot be combined with unboxed.
    with pytest.raises(TypeError, match='inline cannot be combined with unboxed'):
        @dc.dataclass(slots=True)
        class _BadCombo:
            x: FrozenTarget = dc.field() | dc.field_options(unboxed='i32', inline=True)

    # 3. Target must be frozen=True.
    with pytest.raises(TypeError, match='must be frozen=True'):
        @dc.dataclass(slots=True)
        class _BadMutTarget:
            x: MutableTarget = dc.field() | dc.field_options(inline=True)

    # 4. Target must have slots=True and no __dict__.
    with pytest.raises(TypeError, match='must have slots=True'):
        @dc.dataclass(slots=True)
        class _BadNoSlotsTarget:
            x: NoSlotsTarget = dc.field() | dc.field_options(inline=True)

    # 5. Target must not have __post_init__, custom __init__, InitVar, or init=False fields.
    with pytest.raises(TypeError, match='must not define __post_init__'):
        @dc.dataclass(slots=True)
        class _BadPostInit:
            x: PostInitTarget = dc.field() | dc.field_options(inline=True)

    with pytest.raises(TypeError, match='default generated __init__'):
        @dc.dataclass(slots=True)
        class _BadCustomInit:
            x: CustomInitTarget = dc.field() | dc.field_options(inline=True)

    with pytest.raises(TypeError, match='must not have InitVar'):
        @dc.dataclass(slots=True)
        class _BadInitVar:
            x: InitVarTarget = dc.field() | dc.field_options(inline=True)

    with pytest.raises(TypeError, match='must have init=True'):
        @dc.dataclass(slots=True)
        class _BadNoInitField:
            x: NoInitFieldTarget = dc.field() | dc.field_options(inline=True)

    # 6. Multi-type unions and non-dataclass targets rejected (while `T | None` is allowed).
    @dc.dataclass(frozen=True, slots=True)
    class OtherFrozenTarget:
        z: int

    with pytest.raises(TypeError, match='concrete dataclass type'):
        @dc.dataclass(slots=True)
        class _BadMultiUnion:
            x: FrozenTarget | OtherFrozenTarget | None = dc.field(default=None) | dc.field_options(inline=True)

    with pytest.raises(TypeError, match='concrete dataclass type'):
        @dc.dataclass(slots=True)
        class _BadNonOptionalUnion:
            x: FrozenTarget | OtherFrozenTarget = dc.field() | dc.field_options(inline=True)

    with pytest.raises(TypeError, match='concrete dataclass type'):
        @dc.dataclass(slots=True)
        class _BadPrimitive:
            x: int = dc.field(default=0) | dc.field_options(inline=True)

    with pytest.raises(TypeError, match='concrete dataclass type'):
        @dc.dataclass(slots=True)
        class _BadOptionalPrimitive:
            x: int | None = dc.field(default=None) | dc.field_options(inline=True)

    # 7. Default value must be exact target type (or None if nullable).
    @dc.dataclass(frozen=True, slots=True)
    class SubFrozen(FrozenTarget):
        c: int = 0

    with pytest.raises(TypeError, match='inline default must be exact'):
        @dc.dataclass(slots=True)
        class _BadDefaultSub:
            x: FrozenTarget = dc.field(default=SubFrozen(1)) | dc.field_options(inline=True)

    with pytest.raises(TypeError, match='inline default must be exact'):
        @dc.dataclass(slots=True)
        class _BadDefaultNoneOnNonNull:
            x: FrozenTarget = dc.field(default=None) | dc.field_options(inline=True)  # type: ignore[assignment]

    with pytest.raises(TypeError, match='inline default must be exact'):
        @dc.dataclass(slots=True)
        class _BadDefaultSubOnNullable:
            x: FrozenTarget | None = dc.field(default=SubFrozen(1)) | dc.field_options(inline=True)

    # 8. Inherited nullability mismatch rejected.
    @dc.dataclass(slots=True)
    class _BaseNull:
        x: FrozenTarget | None = dc.field(default=None) | dc.field_options(inline=True)

    with pytest.raises(TypeError, match='different type'):
        @dc.dataclass(slots=True)
        class _SubNonNull(_BaseNull):
            x: FrozenTarget = dc.field(default=FrozenTarget(1)) | dc.field_options(inline=True)

    # 9. FieldOptions.inline must be bool | None.
    with pytest.raises(TypeError):
        _ = dc.field() | dc.field_options(inline='yes')  # type: ignore[arg-type]


def test_inline_field_semantics_layout_recursive_inheritance_and_pickle() -> None:
    import copy  # noqa: PLC0415
    import gc  # noqa: PLC0415
    import pickle  # noqa: PLC0415

    from .... import _rt  # noqa: PLC0415
    from ....arena import Arena  # noqa: PLC0415
    from ..names import inline_slot_name  # noqa: PLC0415

    # 1. Physical layout: backing unboxed i32 slots live directly on `_InlineMutableOuter`, no `sym` slot!
    assert isinstance(_InlineMutableOuter.__dict__['sym'], property)
    pm_t = _rt.plan_member_attr(_InlineMutableOuter, inline_slot_name(('sym', 'type')))
    pm_i = _rt.plan_member_attr(_InlineMutableOuter, inline_slot_name(('sym', 'id')))
    assert pm_t is not None and pm_t[2] == 'i32'
    assert pm_i is not None and pm_i[2] == 'i32'
    assert _rt.plan_slot_attr(_InlineMutableOuter, 'sym') is None
    assert [f.name for f in dc.fields(_InlineMutableOuter)] == ['kind', 'sym', 'bits']

    m = _InlineMutableOuter(2, _InlineSym(1, 77), 12345)
    assert not gc.is_tracked(m)
    assert type(m.sym) is _InlineSym
    assert m.sym == _InlineSym(1, 77)
    assert repr(m) == '_InlineMutableOuter(kind=2, sym=_InlineSym(type=1, id=77), bits=12345)'
    assert dc.asdict(m) == {'kind': 2, 'sym': {'type': 1, 'id': 77}, 'bits': 12345}
    assert dc.astuple(m) == (2, (1, 77), 12345)
    assert dc.replace(m, sym=_InlineSym(3, 99)) == _InlineMutableOuter(2, _InlineSym(3, 99), 12345)

    # Default value works.
    m_def = _InlineMutableOuter()
    assert m_def.sym == _InlineSym(0, 0)

    # Mutable setter works and enforces exact type (rejects subclasses and wrong types!).
    m.sym = _InlineSym(4, 55)
    assert m.sym == _InlineSym(4, 55)

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed=True)
    class _SubSym(_InlineSym):
        extra: int = dc.field(default=9) | dc.field_options(unboxed='i32')

    with pytest.raises(TypeError, match='expected _InlineSym'):
        m.sym = _SubSym(1, 2, 3)
    with pytest.raises(TypeError, match='expected _InlineSym'):
        _InlineMutableOuter(1, _SubSym(1, 2, 3))
    with pytest.raises(TypeError, match='expected _InlineSym'):
        m.sym = (1, 2)  # type: ignore[assignment]

    # Arena allocation works transparently.
    arena = Arena()
    try:
        ma = arena.alloc(_InlineMutableOuter, 7, _InlineSym(2, 88), 999)
        assert ma.kind == 7 and ma.sym == _InlineSym(2, 88) and ma.bits == 999
    finally:
        arena.close()

    # 2. Frozen container + equality + exact tuple hash match + copy/deepcopy/pickle!
    fo = _InlineFrozenOuter(5, _InlineSym(2, 13), 'lbl')
    assert not gc.is_tracked(fo)
    assert fo == _InlineFrozenOuter(5, _InlineSym(2, 13), 'lbl')
    assert fo != _InlineFrozenOuter(5, _InlineSym(2, 14), 'lbl')
    # Hash MUST match the non-inlined dataclass hash `(tag, sym, label)` bit-for-bit!
    assert hash(fo) == hash((5, _InlineSym(2, 13), 'lbl'))
    with pytest.raises(dc.FrozenInstanceError):
        fo.sym = _InlineSym(0, 0)  # type: ignore[misc]
    with pytest.raises(dc.FrozenInstanceError):
        setattr(fo, inline_slot_name(('sym', 'type')), 9)
    assert copy.copy(fo) == fo
    assert copy.deepcopy(fo) == fo
    assert pickle.loads(pickle.dumps(fo)) == fo  # noqa: S301
    assert copy.copy(m) == m
    assert copy.deepcopy(m) == m
    assert pickle.loads(pickle.dumps(m)) == m  # noqa: S301

    # 3. Recursive 2-level inlining + kw_only + default_factory + order=True/False + inheritance + 0-field target!
    @dc.dataclass(frozen=True, slots=True, order=True)
    @dc.class_options(no_gc=True, unboxed=True)
    class _OrdPair:
        x: int = dc.field() | dc.field_options(unboxed='i32')
        _: dc.KW_ONLY
        y: int = dc.field(default=0) | dc.field_options(unboxed='i32')

    @dc.dataclass(frozen=True, slots=True, order=True)
    @dc.class_options(no_gc=True, unboxed=True)
    class _RecMid:
        pair: _OrdPair = dc.field() | dc.field_options(inline=True)
        z: int = dc.field(default=0) | dc.field_options(unboxed='i32')

    @dc.dataclass(frozen=True, slots=True, order=True)
    @dc.class_options(no_gc=True, unboxed=True, cache_hash=True)
    class _RecOuter:
        mid: _RecMid = dc.field(default_factory=lambda: _RecMid(_OrdPair(1, y=2), 3)) | dc.field_options(
            inline=True,
        )
        w: int = dc.field(default=0) | dc.field_options(unboxed='i32')

    ro0 = _RecOuter()
    ro1 = _RecOuter(_RecMid(_OrdPair(1, y=3), 3), 0)
    ro0_dup = _RecOuter()
    assert ro0.mid == _RecMid(_OrdPair(1, y=2), 3)
    assert ro0 < ro1 and ro1 > ro0 and ro0 <= ro0_dup and ro0 >= ro0_dup
    assert hash(ro0) == hash((_RecMid(_OrdPair(1, y=2), 3), 0))
    assert _rt.plan_member_attr(_RecOuter, inline_slot_name(('mid', 'pair', 'x')))[2] == 'i32'  # type: ignore[index]
    assert _rt.plan_member_attr(_RecOuter, inline_slot_name(('mid', 'pair', 'y')))[2] == 'i32'  # type: ignore[index]
    assert _rt.plan_member_attr(_RecOuter, inline_slot_name(('mid', 'z')))[2] == 'i32'  # type: ignore[index]

    # Ordering when target has order=False must still raise TypeError (same as ceval).
    @dc.dataclass(frozen=True, slots=True, order=True)
    class _OrdWithUnorderedTarget:
        s: _InlineSym = dc.field() | dc.field_options(inline=True)

    with pytest.raises(TypeError):
        _ = _OrdWithUnorderedTarget(_InlineSym(1, 2)) < _OrdWithUnorderedTarget(_InlineSym(1, 3))

    # Inheritance of inline field on frozen & mutable subclasses.
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed=True)
    class _InlineFrozenSub(_InlineFrozenOuter):
        extra: int = dc.field(default=42) | dc.field_options(unboxed='i32')

    fs = _InlineFrozenSub(1, _InlineSym(2, 3), 'hi', 99)
    assert fs.sym == _InlineSym(2, 3) and fs.extra == 99
    assert hash(fs) == hash((1, _InlineSym(2, 3), 'hi', 99))
    assert 'sym' not in _InlineFrozenSub.__slots__
    with pytest.raises(dc.FrozenInstanceError):
        setattr(fs, inline_slot_name(('sym', 'id')), 7)

    # Field named `type` must not shadow builtin `type()` in generated inline `__init__`.
    @dc.dataclass(slots=True)
    class _TypeNamedField:
        type: int = 0
        sym: _InlineSym = dc.field(default=_InlineSym(1, 2)) | dc.field_options(inline=True)

    tnf = _TypeNamedField(7, _InlineSym(3, 4))
    assert tnf.type == 7 and tnf.sym == _InlineSym(3, 4)
    with pytest.raises(TypeError, match='_InlineSym'):
        _TypeNamedField(7, 'bad')  # type: ignore[arg-type]

    # 0-field frozen target + custom __eq__ fallback.
    @dc.dataclass(frozen=True, slots=True)
    class _EmptyFrozen:
        pass

    @dc.dataclass(frozen=True, slots=True)
    class _CustomEqTarget:  # noqa: PLW1641
        v: int

        def __eq__(self, other: object) -> bool:
            return isinstance(other, _CustomEqTarget) and abs(self.v) == abs(other.v)

    @dc.dataclass(slots=True)
    class _EdgeHolder:
        u: _EmptyFrozen = dc.field(default=_EmptyFrozen()) | dc.field_options(inline=True)
        c: _CustomEqTarget = dc.field(default=_CustomEqTarget(1)) | dc.field_options(inline=True)

    eh1 = _EdgeHolder(_EmptyFrozen(), _CustomEqTarget(-5))
    eh2 = _EdgeHolder(_EmptyFrozen(), _CustomEqTarget(5))
    assert eh1.u == _EmptyFrozen()
    assert eh1 == eh2  # custom __eq__ respected!


def test_nullable_inline_field_semantics_layout_recursive_refs_and_pickle() -> None:
    import copy  # noqa: PLC0415
    import gc  # noqa: PLC0415
    import pickle  # noqa: PLC0415
    import weakref  # noqa: PLC0415

    from .... import _rt  # noqa: PLC0415
    from ....arena import Arena  # noqa: PLC0415
    from ..names import inline_present_slot_name  # noqa: PLC0415
    from ..names import inline_slot_name  # noqa: PLC0415

    # 1. Physical layout: presence flag is unboxed 1-byte `bool`, leaves are unboxed `i32`.
    assert isinstance(_InlineMutableNullableOuter.__dict__['sym'], property)
    pm_p = _rt.plan_member_attr(_InlineMutableNullableOuter, inline_present_slot_name(('sym',)))
    pm_t = _rt.plan_member_attr(_InlineMutableNullableOuter, inline_slot_name(('sym', 'type')))
    pm_i = _rt.plan_member_attr(_InlineMutableNullableOuter, inline_slot_name(('sym', 'id')))
    assert pm_p is not None and pm_p[2] == 'bool'
    assert pm_t is not None and pm_t[2] == 'i32'
    assert pm_i is not None and pm_i[2] == 'i32'
    assert _rt.plan_slot_attr(_InlineMutableNullableOuter, 'sym') is None
    assert [f.name for f in dc.fields(_InlineMutableNullableOuter)] == ['kind', 'sym', 'bits']

    # 2. Default None, non-None init, mutable transitions None <-> Some, exact type enforcement.
    m0 = _InlineMutableNullableOuter()
    assert not gc.is_tracked(m0)
    assert m0.sym is None
    assert repr(m0) == '_InlineMutableNullableOuter(kind=0, sym=None, bits=0)'
    assert dc.asdict(m0) == {'kind': 0, 'sym': None, 'bits': 0}
    assert dc.astuple(m0) == (0, None, 0)

    m1 = _InlineMutableNullableOuter(2, _InlineSym(1, 77), 99)
    assert type(m1.sym) is _InlineSym and m1.sym == _InlineSym(1, 77)
    assert m1 != m0
    assert dc.replace(m1, sym=None) == _InlineMutableNullableOuter(2, None, 99)
    assert dc.replace(m0, sym=_InlineSym(3, 4)) == _InlineMutableNullableOuter(0, _InlineSym(3, 4), 0)

    m1.sym = None
    assert m1.sym is None
    assert m1 == _InlineMutableNullableOuter(2, None, 99)
    # Zeroing leaves ensures equality after None transition matches fresh None!
    assert getattr(m1, inline_slot_name(('sym', 'type'))) == 0
    assert getattr(m1, inline_slot_name(('sym', 'id'))) == 0

    m1.sym = _InlineSym(5, 6)
    assert m1.sym == _InlineSym(5, 6)

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed=True)
    class _SubSym(_InlineSym):
        extra: int = dc.field(default=9) | dc.field_options(unboxed='i32')

    with pytest.raises(TypeError, match='expected _InlineSym or None'):
        m1.sym = _SubSym(1, 2, 3)
    with pytest.raises(TypeError, match='expected _InlineSym or None'):
        _InlineMutableNullableOuter(1, _SubSym(1, 2, 3))
    with pytest.raises(TypeError, match='expected _InlineSym or None'):
        m1.sym = (1, 2)  # type: ignore[assignment]

    # Arena allocation with both None and Some.
    arena = Arena()
    try:
        ma_none = arena.alloc(_InlineMutableNullableOuter, 1, None, 2)
        ma_some = arena.alloc(_InlineMutableNullableOuter, 1, _InlineSym(3, 4), 2)
        assert ma_none.sym is None and ma_some.sym == _InlineSym(3, 4)
        assert ma_none != ma_some
    finally:
        arena.close()

    # 3. Frozen nullable container: exact hash parity, equality, FrozenInstanceError on present slot, pickle/copy.
    fn_none = _InlineFrozenNullableOuter(5, None, 'lbl')
    fn_zero = _InlineFrozenNullableOuter(5, _InlineSym(0, 0), 'lbl')
    fn_some = _InlineFrozenNullableOuter(5, _InlineSym(2, 13), 'lbl')
    assert not gc.is_tracked(fn_none)
    assert fn_none.sym is None
    assert fn_none == _InlineFrozenNullableOuter(5, None, 'lbl')
    assert fn_none != fn_zero  # None != Sym(0, 0)!
    assert fn_none != fn_some
    assert hash(fn_none) == hash((5, None, 'lbl'))
    assert hash(fn_zero) == hash((5, _InlineSym(0, 0), 'lbl'))
    assert hash(fn_some) == hash((5, _InlineSym(2, 13), 'lbl'))
    assert hash(fn_none) != hash(fn_zero)
    with pytest.raises(dc.FrozenInstanceError):
        fn_none.sym = _InlineSym(1, 2)  # type: ignore[misc]
    with pytest.raises(dc.FrozenInstanceError):
        setattr(fn_none, inline_present_slot_name(('sym',)), True)
    for obj in (fn_none, fn_zero, fn_some, m0, m1):
        assert copy.copy(obj) == obj
        assert copy.deepcopy(obj) == obj
        assert pickle.loads(pickle.dumps(obj)) == obj  # noqa: S301

    # 4. Reference release on boxed leaves when cleared to None (zero ref leaks!).
    class _TrackedObj:
        pass

    @dc.dataclass(frozen=True, slots=True)
    class _BoxedTarget:
        payload: object | None
        score: float = 0.0

    @dc.dataclass(slots=True)
    @dc.class_options(unboxed='auto')
    class _BoxedHolder:
        item: ta.Optional[_BoxedTarget] = dc.field(default=None) | dc.field_options(inline=True)  # noqa: UP045

    obj_ref_holder = _TrackedObj()
    wr = weakref.ref(obj_ref_holder)
    bh = _BoxedHolder(_BoxedTarget(obj_ref_holder, float('nan')))
    assert bh.item is not None and bh.item.payload is obj_ref_holder
    del obj_ref_holder
    gc.collect()
    assert wr() is not None  # held by bh's boxed leaf slot
    bh.item = None
    gc.collect()
    assert wr() is None  # immediately released when set to None!
    # Also verify NaN was overwritten with 0.0 so None == None is True!
    assert bh == _BoxedHolder(None)

    # Distinguishes Target(None) from None!
    bh_inner_none = _BoxedHolder(_BoxedTarget(None, 0.0))
    assert bh_inner_none.item == _BoxedTarget(None, 0.0)
    assert bh_inner_none != _BoxedHolder(None)

    # 5. All Optional annotation spellings + string/ForwardRef + unboxed=False container + field named `present`!
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class _HasPresentField:
        present: bool
        val: int

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(unboxed=False)
    class _SpellingAndPresentHolder:
        a: None | _HasPresentField = dc.field(default=None) | dc.field_options(inline=True)
        b: '_InlineSym | None' = dc.field(default=_InlineSym(7, 8)) | dc.field_options(inline=True)  # noqa: UP037
        c: ta.Optional['_InlineSym'] = dc.field(default=None) | dc.field_options(inline=True)  # noqa: UP037,UP045
        type: int = 0

    sp0 = _SpellingAndPresentHolder()
    assert sp0.a is None and sp0.b == _InlineSym(7, 8) and sp0.c is None
    sp1 = _SpellingAndPresentHolder(_HasPresentField(True, 9), None, _InlineSym(1, 2), 42)
    assert sp1.a == _HasPresentField(True, 9) and sp1.b is None and sp1.c == _InlineSym(1, 2) and sp1.type == 42
    assert hash(sp1) == hash((_HasPresentField(True, 9), None, _InlineSym(1, 2), 42))
    assert hash(sp0) == hash((None, _InlineSym(7, 8), None, 0))

    # 6. Recursive nullable combinations: (non-null -> null), (null -> non-null), (null -> null)!
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class _RecMidNull:
        sym: _InlineSym | None = dc.field(default=None) | dc.field_options(inline=True)
        z: int = 0

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed='auto', cache_hash=True)
    class _RecOuterNonNullMidNull:
        mid: _RecMidNull = dc.field() | dc.field_options(inline=True)
        w: int = 0

    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed='auto', cache_hash=True)
    class _RecOuterBothNull:
        mid: _RecMidNull | None = dc.field(default=None) | dc.field_options(inline=True)
        w: int = 0

    for mid_val in (_RecMidNull(None, 3), _RecMidNull(_InlineSym(1, 2), 3)):
        r = _RecOuterNonNullMidNull(mid_val, 9)
        assert r.mid == mid_val
        assert hash(r) == hash((mid_val, 9))
        assert r == _RecOuterNonNullMidNull(mid_val, 9)
    assert _RecOuterNonNullMidNull(_RecMidNull(None, 3), 9) != _RecOuterNonNullMidNull(
        _RecMidNull(_InlineSym(0, 0), 3), 9,
    )

    r_none = _RecOuterBothNull(None, 5)
    r_mid_none = _RecOuterBothNull(_RecMidNull(None, 0), 5)
    r_mid_sym = _RecOuterBothNull(_RecMidNull(_InlineSym(1, 2), 7), 5)
    assert r_none.mid is None
    assert r_mid_none.mid == _RecMidNull(None, 0)
    assert r_mid_sym.mid == _RecMidNull(_InlineSym(1, 2), 7)
    assert r_none != r_mid_none and r_mid_none != r_mid_sym and r_none != r_mid_sym
    assert hash(r_none) == hash((None, 5))
    assert hash(r_mid_none) == hash((_RecMidNull(None, 0), 5))
    assert hash(r_mid_sym) == hash((_RecMidNull(_InlineSym(1, 2), 7), 5))
    pm_mid = _rt.plan_member_attr(_RecOuterBothNull, inline_present_slot_name(('mid',)))
    pm_mid_sym = _rt.plan_member_attr(_RecOuterBothNull, inline_present_slot_name(('mid', 'sym')))
    assert pm_mid is not None and pm_mid[2] == 'bool'
    assert pm_mid_sym is not None and pm_mid_sym[2] == 'bool'

    # 7. 0-field nullable target, order=True TypeError on None, default_factory evaluated once, init=False.
    @dc.dataclass(frozen=True, slots=True, order=True)
    class _OrdEmpty:
        pass

    @dc.dataclass(frozen=True, slots=True, order=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class _OrdBox:
        v: int

    @dc.dataclass(frozen=True, slots=True, order=True)
    class _OrdNullHolder:
        b: _OrdBox | None = dc.field(default=None) | dc.field_options(inline=True)
        e: _OrdEmpty | None = dc.field(default=None) | dc.field_options(inline=True)

    on0 = _OrdNullHolder(None, None)
    on1 = _OrdNullHolder(None, _OrdEmpty())
    on2 = _OrdNullHolder(_OrdBox(1), None)
    on3 = _OrdNullHolder(_OrdBox(2), None)
    assert on0 != on1 and on1 == _OrdNullHolder(None, _OrdEmpty())
    assert hash(on0) == hash((None, None))
    assert hash(on1) == hash((None, _OrdEmpty()))
    assert hash(on2) == hash((_OrdBox(1), None))
    assert on2 < on3
    with pytest.raises(TypeError):
        _ = on0 < on2
    with pytest.raises(TypeError):
        _ = on0 < on1

    factory_calls = 0

    def _mk_sym() -> _InlineSym | None:
        nonlocal factory_calls
        factory_calls += 1
        return None if factory_calls % 2 == 1 else _InlineSym(factory_calls, 10)

    @dc.dataclass(slots=True)
    class _FactoryAndNoInit:
        s: _InlineSym | None = dc.field(default_factory=_mk_sym) | dc.field_options(inline=True)
        h: _InlineSym | None = dc.field(default=None, init=False) | dc.field_options(inline=True)

    fni1 = _FactoryAndNoInit()
    fni2 = _FactoryAndNoInit()
    assert factory_calls == 2
    assert fni1.s is None and fni1.h is None
    assert fni2.s == _InlineSym(2, 10) and fni2.h is None

    # Inheritance of nullable inline field (including matching redeclaration).
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed=True)
    class _InlineFrozenNullSub(_InlineFrozenNullableOuter):
        extra: int = dc.field(default=42) | dc.field_options(unboxed='i32')

    fns = _InlineFrozenNullSub(1, None, 'hi', 99)
    assert fns.sym is None and fns.extra == 99
    assert hash(fns) == hash((1, None, 'hi', 99))
    with pytest.raises(dc.FrozenInstanceError):
        setattr(fns, inline_present_slot_name(('sym',)), True)


##


def test_unified_options_stacking() -> None:
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(cache_hash=True)
    @dc.class_options(no_gc=True)
    @dc.class_options(gen_replace=True, repr_id=True)
    class Stacked:
        x: int = dc.field(default=1) | dc.field_options(repr_priority=2) | dc.field_options(unboxed='i32')
        y: str = dc.field(default='hi') | dc.field_options(repr_priority=-1)

    co = dc.get_class_options(Stacked)
    assert co.cache_hash is True
    assert co.no_gc is True
    assert co.gen_replace is True
    assert co.repr_id is True

    fx = dc.get_field_options(dc.fields_by_name(Stacked)['x'])
    fy = dc.get_field_options(dc.fields_by_name(Stacked)['y'])
    assert fx.unboxed == 'i32' and fx.repr_priority == 2
    assert fy.repr_priority == -1


def test_repr_options_omcore_semantics() -> None:
    # 1. repr_id appends @{id(self):x} right after qualname.
    @dc.dataclass()
    @dc.class_options(repr_id=True)
    class WithId:
        x: int

    w = WithId(7)
    assert repr(w) == f'{WithId.__qualname__}@{id(w):x}(x=7)'

    # 2. repr_priority reorders fields stably (negative first, 0 default, positive last).
    @dc.dataclass()
    class WithPriority:
        a: int
        b: int = dc.field() | dc.field_options(repr_priority=5)
        c: int = dc.field() | dc.field_options(repr_priority=-2)
        d: int = dc.field() | dc.field_options(repr_priority=-2)

    assert repr(WithPriority(1, 2, 3, 4)) == f'{WithPriority.__qualname__}(c=3, d=4, a=1, b=2)'

    # 3. terse_repr omits names on positional fields, keeps names on kw_only fields.
    @dc.dataclass()
    @dc.class_options(terse_repr=True)
    class Terse:
        a: int
        b: str
        _: dc.KW_ONLY
        c: int = 3

    assert repr(Terse(1, 'x', c=9)) == f"{Terse.__qualname__}(1, 'x', c=9)"

    # 4. repr_fn & default_repr_fn format values directly (without extra !r) and omit None results.
    @dc.dataclass()
    @dc.class_options(default_repr_fn=lambda v: repr(v) if v is not None else None)
    class CustomRepr:
        x: int | None
        y: str = dc.field() | dc.field_options(repr_fn=lambda s: s + '!')
        z: int | None = dc.field(default=None) | dc.field_options(repr_fn=lambda n: f'#{n}' if n else None)

    assert repr(CustomRepr(1, 'hi', 3)) == f'{CustomRepr.__qualname__}(x=1, y=hi!, z=#3)'
    assert repr(CustomRepr(None, 'bye', 0)) == f'{CustomRepr.__qualname__}(y=bye!)'


def test_repr_fn_or_none_and_short() -> None:
    import array  # noqa: PLC0415

    from ..generation.globals import SHORT_REPR_GLOBAL  # noqa: PLC0415
    from ..generation.globals import short_repr  # noqa: PLC0415
    from ..generation.keys import spec_key  # noqa: PLC0415
    from ..names import CLASS_SPEC_ATTR  # noqa: PLC0415

    class _Box:
        def __repr__(self) -> str:
            raise AssertionError('_Box.__repr__ must not be called by short_repr')

    # Direct helper checks
    assert short_repr(None) is None
    assert short_repr([1, 2, 3]) == 'list<len=3>'
    assert short_repr((1, 2)) == 'tuple<len=2>'
    assert short_repr({'a': 1, 'b': 2}) == 'dict<len=2>'
    assert short_repr({1, 2, 3, 4}) == 'set<len=4>'
    assert short_repr(frozenset([1])) == 'frozenset<len=1>'
    assert short_repr(b'abcde') == 'bytes<len=5>'
    assert short_repr(bytearray(3)) == 'bytearray<len=3>'
    assert short_repr(array.array('i', [10, 20])) == 'array<len=2>'
    assert short_repr(_Box()) == '_Box(...)'

    # Dataclass using both 'or_none' and 'short' (including .metadata form on required positional fields)
    @dc.dataclass(slots=True)
    class Rec:
        name: str
        node: object = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
        items: list[int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
        mapping: dict[str, int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
        tags: set[str] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
        note: str | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')

    r0 = Rec('a', _Box())
    assert repr(r0) == f"{Rec.__qualname__}(name='a', node=_Box(...))"

    r1 = Rec('b', _Box(), items=[1, 2], mapping={'x': 1}, tags={'t'}, note='hi')
    assert repr(r1) == (
        f"{Rec.__qualname__}(name='b', node=_Box(...), items=list<len=2>, mapping=dict<len=1>, "
        f"tags=set<len=1>, note='hi')"
    )

    r2 = Rec('c', None)
    assert repr(r2) == f"{Rec.__qualname__}(name='c')"

    # Class-level default_repr_fn supports 'or_none' and 'short' too.
    @dc.dataclass(slots=True)
    @dc.class_options(default_repr_fn='or_none')
    class Opts:
        a: int | None = None
        b: str | None = None
        c: list[int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    assert repr(Opts()) == f'{Opts.__qualname__}()'
    assert repr(Opts(a=1, c=[10, 20])) == f'{Opts.__qualname__}(a=1, c=list<len=2>)'

    # Validation rejects bogus strings and non-callables.
    with pytest.raises(ValueError):  # noqa: PT011
        dc.field_options(repr_fn='bogus')  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        dc.field_options(repr_fn=123)  # type: ignore[arg-type]
    with pytest.raises(ValueError):  # noqa: PT011
        dc.class_options(default_repr_fn='bogus')  # type: ignore[arg-type]

    # Spec keys distinguish None, 'or_none', 'short', and callable repr_fn.
    @dc.dataclass()
    class KNone:
        x: object = None

    @dc.dataclass()
    class KOrNone:
        x: object = dc.field(default=None) | dc.field_options(repr_fn='or_none')

    @dc.dataclass()
    class KShort:
        x: object = dc.field(default=None) | dc.field_options(repr_fn='short')

    @dc.dataclass()
    class KCallable:
        x: object = dc.field(default=None) | dc.field_options(repr_fn=lambda o: repr(o))

    keys = {spec_key(getattr(c, CLASS_SPEC_ATTR)) for c in (KNone, KOrNone, KShort, KCallable)}
    assert len(keys) == 4

    # Verify 'short' calls out to external helper (not inlined) and 'or_none' is inlined (no SpecVal/helper call).
    from ..codegen.dumping import _capture_dataclass  # noqa: PLC0415
    from ..generation.processor import Codegen  # noqa: PLC0415
    from ..processing.driving import processing_options_context  # noqa: PLC0415

    dumped = []
    with processing_options_context(
            Codegen(force=True, callback=lambda c, p, m: dumped.append(_capture_dataclass(c, p, m))),
    ):
        @dc.dataclass()
        class CodegenCheck:
            a: int | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
            b: object = dc.field(default=None) | dc.field_options(repr_fn='short')

    src = '\n'.join(dumped[0].fn_lines)
    assert 'if (v := self.a) is not None:' in src
    assert f'if (s := {SHORT_REPR_GLOBAL.ident}(self.b)) is not None:' in src
    assert 'repr.fn.' not in src


def test_gen_replace_opt_in_and_semantics() -> None:
    import copy  # noqa: PLC0415

    from ..names import STD_GENERATED_ATTR  # noqa: PLC0415

    # Default off: uses shared generic misc.replace, NOT a generated method.
    @dc.dataclass(frozen=True, slots=True)
    class DefaultOff:
        x: int
        y: int = 2

    assert not getattr(DefaultOff.__dict__['__replace__'], STD_GENERATED_ATTR, False)

    # Opt-in gen_replace=True: generates direct keyword-only __replace__ method.
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(gen_replace=True)
    class GenRep:
        x: int
        y: int = 2
        z: int = dc.field(init=False, default=99)

    assert getattr(GenRep.__dict__['__replace__'], STD_GENERATED_ATTR, False) is True

    g = GenRep(1, 5)
    assert dc.replace(g) == GenRep(1, 5)
    assert dc.replace(g, x=10) == GenRep(10, 5)
    assert copy.replace(g, y=20) == GenRep(1, 20)
    assert g.__replace__(x=7, y=8) == GenRep(7, 8)
    with pytest.raises(TypeError, match='init=False'):
        dc.replace(g, z=1)
    with pytest.raises(TypeError, match='unexpected keyword'):
        dc.replace(g, bogus=1)  # type: ignore[call-arg]

    # InitVar without default (required) and with default (optional) on gen_replace=True.
    @dc.dataclass(slots=True)
    @dc.class_options(gen_replace=True)
    class GenRepInitVar:
        x: int
        req: dc.InitVar[int]
        opt: dc.InitVar[int] = 10

        def __post_init__(self, req: int, opt: int) -> None:
            self.x = self.x * req + opt

    gi = GenRepInitVar(2, 3)
    assert gi.x == 16
    with pytest.raises(TypeError, match="InitVar 'req' must be specified"):
        dc.replace(gi, x=5)  # type: ignore[call-arg]
    gi2 = dc.replace(gi, x=5, req=4)
    assert gi2.x == 30
    gi3 = dc.replace(gi, x=5, req=4, opt=1)
    assert gi3.x == 21

    # Field named `self` with gen_replace=True works without collision.
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(gen_replace=True)
    class SelfField:
        self: int
        other: int

    sf = SelfField(1, 2)
    assert dc.replace(sf, self=9) == SelfField(9, 2)
    assert dc.replace(sf, other=8) == SelfField(1, 8)
