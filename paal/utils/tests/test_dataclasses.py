# ruff: noqa: PT009 PT027 UP006 UP045
import dataclasses as dc
import typing as ta
import unittest

import pytest

from ..dataclasses import dataclass_descriptor_method
from ..dataclasses import dataclass_maybe_post_init
from ..dataclasses import field_names
from ..dataclasses import install_dataclass_cache_hash
from ..dataclasses import install_dataclass_kw_only_init
from ..dataclasses import install_dataclass_repr
from ..dataclasses import is_immediate_dataclass
from ..dataclasses import replace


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
        self.assertFalse(is_immediate_dataclass(self.A))
        self.assertTrue(is_immediate_dataclass(self.B))
        self.assertFalse(is_immediate_dataclass(self.C))
        self.assertTrue(is_immediate_dataclass(self.D))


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

        install_dataclass_cache_hash()(Foo)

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
            install_dataclass_cache_hash()(Foo)

    def test_cache_hash_rejects_default_hash(self):
        @dc.dataclass(eq=False)
        class Foo:
            i: int

        with self.assertRaises(TypeError):
            install_dataclass_cache_hash()(Foo)


##


class TestMaybePostInit(unittest.TestCase):
    def test_maybe_post_init(self):
        @dc.dataclass
        class A:
            l: list = dc.field(default_factory=list)

        @dc.dataclass
        class B(A):
            def __post_init__(self):
                dataclass_maybe_post_init(super())
                self.l.append('B')

        self.assertEqual(B().l, ['B'])

        @dc.dataclass
        class C(B):
            def __post_init__(self):
                dataclass_maybe_post_init(super())
                self.l.append('C')

        self.assertEqual(C().l, ['B', 'C'])

        @dc.dataclass
        class D(B):
            def __post_init__(self):
                dataclass_maybe_post_init(super())
                self.l.append('D')

        @dc.dataclass
        class E(D, C):
            def __post_init__(self):
                dataclass_maybe_post_init(super())
                self.l.append('E')

        self.assertEqual(E().l, ['B', 'C', 'D', 'E'])

    def test_maybe_post_init_bad(self):
        @dc.dataclass
        class Bad:
            def __post_init__(self):
                dataclass_maybe_post_init(self)

        with self.assertRaises(TypeError):
            Bad()


##


class TestKwOnlyInit(unittest.TestCase):
    def test_kw_only_init(self):
        @install_dataclass_kw_only_init()
        @dc.dataclass()
        class Foo:
            i: int
            s: str = 'barf'

        f = Foo(i=1, s='2')
        self.assertEqual(f.i, 1)
        self.assertEqual(f.s, '2')

        f = Foo(i=2)
        self.assertEqual(f.i, 2)
        self.assertEqual(f.s, 'barf')

        with self.assertRaises(TypeError):
            Foo(1, '2')

    def test_kw_only_init_default_factory(self):
        @install_dataclass_kw_only_init()
        @dc.dataclass()
        class Foo:
            i: int
            l: ta.List[int] = dc.field(default_factory=list)

        f = Foo(i=1)
        self.assertEqual(f.l, [])
        self.assertIsNot(f.l, Foo(i=2).l)

        f = Foo(i=1, l=[3])
        self.assertEqual(f.l, [3])

    def test_kw_only_init_non_init_field(self):
        @install_dataclass_kw_only_init()
        @dc.dataclass()
        class Foo:
            i: int
            j: int = dc.field(default=2, init=False)

        f = Foo(i=1)
        self.assertEqual(f.j, 2)

        with self.assertRaises(TypeError):
            Foo(i=1, j=3)  # type: ignore[call-arg]

    def test_kw_only_init_init_var(self):
        @install_dataclass_kw_only_init()
        @dc.dataclass()
        class Foo:
            i: int
            iv: dc.InitVar[int] = 3

            def __post_init__(self, iv):
                self.i += iv

        self.assertEqual(Foo(i=1).i, 4)
        self.assertEqual(Foo(i=1, iv=10).i, 11)

    def test_kw_only_init_rejects_non_dataclass(self):
        with self.assertRaises(TypeError):
            install_dataclass_kw_only_init()(int)

        with self.assertRaises(TypeError):
            install_dataclass_kw_only_init()(42)  # type: ignore[arg-type]


##


def test_dc_desc():
    @dc.dataclass()
    class Foo:
        __get__ = dataclass_descriptor_method('fn')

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


@install_dataclass_repr(filter='omit_none')
@dc.dataclass()
class WithOmitNoneRepr:
    a: ta.Optional[str] = None
    b: ta.Optional[str] = None
    c: ta.Optional[str] = None


def test_filtered_repr():
    assert repr(WithOmitNoneRepr(b='hi')) == "WithOmitNoneRepr(b='hi')"


@install_dataclass_repr(terse=True)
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
    assert replace(r) == dc.replace(r) == r and replace(r) is not r
    assert replace(r, b='y') == dc.replace(r, b='y') == _Rec(1, 'y')
    assert replace(r, a=2, b='z') == _Rec(2, 'z')
    assert field_names(_Rec) == ('a', 'b', 'c') == tuple(f.name for f in dc.fields(_Rec))
    with pytest.raises(TypeError):
        replace(r, c=1)  # (init=False: dataclasses.replace refuses it too)
    with pytest.raises(TypeError):
        replace(r, nope=1)

    @dc.dataclass
    class WithInitVar:
        a: int
        scale: dc.InitVar[int] = 1

    with pytest.raises(TypeError):
        replace(WithInitVar(1))

