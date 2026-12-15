import asyncio

import pytest

from ..check import check


##


class _FooAsyncIter:
    def __init__(self, obj):
        self._it = iter(obj)

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self._it)
        except StopIteration:
            raise StopAsyncIteration from None


def test_async_single_gens():
    async def inner():
        async def f0():
            return
            yield  # noqa

        with pytest.raises(ValueError):  # noqa: PT011
            await check.async_single(f0())
        assert await check.async_opt_single(f0()) is None

        async def f1():
            yield 1

        assert await check.async_single(f1()) == 1
        assert await check.async_opt_single(f1()) == 1

        async def f2():
            yield 1
            yield 2

        with pytest.raises(ValueError):  # noqa: PT011
            await check.async_single(f2())
        with pytest.raises(ValueError):  # noqa: PT011
            await check.async_opt_single(f2())

    asyncio.run(inner())


def test_async_single_lists():
    async def inner():
        def f0():
            return _FooAsyncIter([])

        with pytest.raises(ValueError):  # noqa: PT011
            await check.async_single(f0())
        assert await check.async_opt_single(f0()) is None

        def f1():
            return _FooAsyncIter([1])

        assert await check.async_single(f1()) == 1
        assert await check.async_opt_single(f1()) == 1

        def f2():
            return _FooAsyncIter([1, 2])

        with pytest.raises(ValueError):  # noqa: PT011
            await check.async_single(f2())
        with pytest.raises(ValueError):  # noqa: PT011
            await check.async_opt_single(f2())

    asyncio.run(inner())
