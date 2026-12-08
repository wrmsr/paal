# ruff: noqa: PT009 PT027 UP006 UP045
import typing as ta
import unittest

import pytest

from .. import dataclasses as dc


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
    assert dc.fields_by_name(Foo)['x'].metadata['__paal__']['unboxed'] == 'i32'
