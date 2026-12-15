# ruff: noqa: UP006
import asyncio
import functools
import typing as ta

from .. import cached
from .. import dataclasses as dc


##


def test_cached_nullary_function():
    c = 0

    @cached.cached_nullary
    def f():
        nonlocal c
        c += 1
        return 'f'

    for _ in range(2):
        assert f() == 'f'
        assert c == 1


def test_cached_nullary_class_access():
    class C:
        @cached.cached_nullary
        def f(self):
            return 420

    assert C.f is C.__dict__['f']
    assert C().f() == 420


def test_cached_nullary_method():
    c = 0

    class C:
        def __init__(self, f):
            super().__init__()
            self._f = f

        @cached.cached_nullary
        def f(self):
            nonlocal c
            c += 1
            return self._f

    c0 = C('c0')
    for _ in range(2):
        assert c0.f() == 'c0'
        assert c == 1

    c1 = C('c1')
    for _ in range(2):
        assert c1.f() == 'c1'
        assert c == 2

    assert c0.f() == 'c0'
    assert c1.f() == 'c1'
    assert c == 2


def test_cached_property_frozen_dc():
    @dc.dataclass(frozen=True)
    class Foo:
        x: int = 100
        c: ta.List[int] = dc.field(default_factory=lambda: [0])

        @functools.cached_property
        def y(self):
            self.c[0] += 1
            return self.x + 1

    foo = Foo()
    assert foo.x == 100
    assert foo.c == [0]
    for _ in range(2):
        assert foo.y == 101
        assert foo.c == [1]


def test_cached_nullary_async():
    async def inner():
        c = 0

        @cached.async_cached_nullary
        async def f():
            nonlocal c
            c += 1
            return 'f'

        for _ in range(2):
            assert await f() == 'f'
            assert c == 1

    asyncio.run(inner())
