import functools
import threading
import typing as ta


T = ta.TypeVar('T')

CallableT = ta.TypeVar('CallableT', bound=ta.Callable)


##


_MISSING = sentinel('_MISSING')


class _AbstractBareCached:
    __slots__ = (
        '_fn',
    )

    def __init__(self, fn):
        super().__init__()

        self._fn = fn

    def __get__(self, instance, owner=None):  # noqa
        if instance is None:
            return self
        bound = instance.__dict__[self._fn.__name__] = self.__class__(self._fn.__get__(instance, owner))
        return bound


class _AbstractCached(_AbstractBareCached):
    def __init__(self, fn):
        super().__init__(fn)

        functools.update_wrapper(self, fn)  # type: ignore[arg-type]


##


class _AbstractBareCachedNullary(_AbstractBareCached):
    __slots__ = (
        '_value',
    )

    def __init__(self, fn):
        super().__init__(fn)

        self._value: ta.Any = _MISSING

    def __call__(self):  # noqa
        raise TypeError


class _AbstractCachedNullary(_AbstractCached, _AbstractBareCachedNullary):
    pass


#


class _BareCachedNullary(_AbstractBareCachedNullary):
    def __call__(self):  # noqa
        if self._value is _MISSING:
            self._value = self._fn()
        return self._value


def bare_cached_nullary(fn: CallableT) -> CallableT:
    return _BareCachedNullary(fn)  # type: ignore


class _CachedNullary(_BareCachedNullary, _AbstractCachedNullary):
    pass


def cached_nullary(fn: CallableT) -> CallableT:
    return _CachedNullary(fn)  # type: ignore


def static_init(fn: CallableT) -> CallableT:
    fn = cached_nullary(fn)
    fn()
    return fn


#


class _LockedBareCachedNullary(_AbstractBareCachedNullary):
    __slots__ = ('_lock',)

    def __init__(self, fn):
        super().__init__(fn)

        self._lock = threading.RLock()

    def __call__(self):  # noqa
        if (value := self._value) is not _MISSING:
            return value
        with self._lock:
            if (value := self._value) is not _MISSING:
                return value
            value = self._fn()
            self._value = value
            return value


def locked_bare_cached_nullary(fn: CallableT) -> CallableT:
    return _LockedBareCachedNullary(fn)  # type: ignore


class _LockedCachedNullary(_LockedBareCachedNullary, _AbstractCachedNullary):
    pass


def locked_cached_nullary(fn: CallableT) -> CallableT:
    return _LockedCachedNullary(fn)  # type: ignore


#


class _AsyncBareCachedNullary(_AbstractBareCachedNullary):
    async def __call__(self):
        if self._value is _MISSING:
            self._value = await self._fn()
        return self._value


def async_bare_cached_nullary(fn):  # ta.Callable[..., T]) -> ta.Callable[..., T]:
    return _AsyncBareCachedNullary(fn)


class _AsyncCachedNullary(_AsyncBareCachedNullary, _AbstractCachedNullary):
    pass


def async_cached_nullary(fn):  # ta.Callable[..., T]) -> ta.Callable[..., T]:
    return _AsyncCachedNullary(fn)


##


class _AbstractBareCachedFunction(_AbstractBareCached):
    __slots__ = (
        '_values',
    )

    def __init__(self, fn):
        super().__init__(fn)

        self._values: dict[tuple, ta.Any] = {}

    def __call__(self, *args, **kwargs):  # noqa
        raise TypeError


class _AbstractCachedFunction(_AbstractCached, _AbstractBareCachedFunction):
    pass


#


class _BareCachedFunction(_AbstractBareCachedFunction):
    def __call__(self, *args, **kwargs):  # noqa
        key = (args, tuple(sorted(kwargs.items())))
        try:
            return self._values[key]
        except KeyError:
            pass
        value = self._fn(*args, **kwargs)
        self._values[key] = value
        return value


def bare_cached_function(fn: CallableT) -> CallableT:
    return _BareCachedFunction(fn)  # type: ignore


class _CachedFunction(_BareCachedFunction, _AbstractCachedFunction):
    pass


def cached_function(fn: CallableT) -> CallableT:
    return _CachedFunction(fn)  # type: ignore
