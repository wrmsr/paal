import functools
import typing as ta


T = ta.TypeVar('T')

CallableT = ta.TypeVar('CallableT', bound=ta.Callable)


##


class _AbstractBareCachedNullary:
    __slots__ = (
        '_fn',
        '_value',
        '_missing',
    )

    def __init__(self, fn):
        super().__init__()

        self._fn = fn
        self._value = self._missing = object()

    def __call__(self, *args, **kwargs):  # noqa
        raise TypeError

    def __get__(self, instance, owner=None):  # noqa
        if instance is None:
            return self
        bound = instance.__dict__[self._fn.__name__] = self.__class__(self._fn.__get__(instance, owner))
        return bound


class _AbstractCachedNullary(_AbstractBareCachedNullary):
    def __init__(self, fn):
        super().__init__(fn)

        functools.update_wrapper(self, fn)


##


class _BareCachedNullary(_AbstractBareCachedNullary):
    def __call__(self, *args, **kwargs):  # noqa
        if self._value is self._missing:
            self._value = self._fn()
        return self._value


def bare_cached_nullary(fn: CallableT) -> CallableT:
    return _BareCachedNullary(fn)  # type: ignore


#


class _CachedNullary(_BareCachedNullary, _AbstractCachedNullary):
    pass


def cached_nullary(fn: CallableT) -> CallableT:
    return _CachedNullary(fn)  # type: ignore


#


def static_init(fn: CallableT) -> CallableT:
    fn = cached_nullary(fn)
    fn()
    return fn


##


class _AsyncBareCachedNullary(_AbstractBareCachedNullary):
    async def __call__(self, *args, **kwargs):
        if self._value is self._missing:
            self._value = await self._fn()
        return self._value


def async_bare_cached_nullary(fn):  # ta.Callable[..., T]) -> ta.Callable[..., T]:
    return _AsyncBareCachedNullary(fn)


#


class _AsyncCachedNullary(_AsyncBareCachedNullary, _AbstractCachedNullary):
    pass


def async_cached_nullary(fn):  # ta.Callable[..., T]) -> ta.Callable[..., T]:
    return _AsyncCachedNullary(fn)
