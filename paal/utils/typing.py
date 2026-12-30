import sys
import typing as ta

from . import dataclasses as dc


T = ta.TypeVar('T')
U = ta.TypeVar('U')

A0 = ta.TypeVar('A0')
A1 = ta.TypeVar('A1')
A2 = ta.TypeVar('A2')

P = ta.ParamSpec('P')


##
# A workaround for typing deficiencies (like `Argument 2 to NewType(...) must be subclassable`).
#
# Note that this problem doesn't happen at runtime - it happens in mypy:
#
#   mypy <(echo "import typing as ta; MyCallback = ta.NewType('MyCallback', ta.Callable[[], None])")
#   /dev/fd/11:1:22: error: Argument 2 to NewType(...) must be subclassable (got "Callable[[], None]")  [valid-newtype]
#


@dc.dataclass(frozen=True, slots=True)
class AnyFunc(ta.Generic[T]):
    fn: ta.Callable[..., T]

    def __call__(self, *args: ta.Any, **kwargs: ta.Any) -> T:
        return self.fn(*args, **kwargs)


@dc.dataclass(frozen=True, slots=True)
class Func0(ta.Generic[T]):
    fn: ta.Callable[[], T]

    def __call__(self) -> T:
        return self.fn()


@dc.dataclass(frozen=True, slots=True)
class Func1(ta.Generic[A0, T]):
    fn: ta.Callable[[A0], T]

    def __call__(self, a0: A0) -> T:
        return self.fn(a0)


@dc.dataclass(frozen=True, slots=True)
class Func2(ta.Generic[A0, A1, T]):
    fn: ta.Callable[[A0, A1], T]

    def __call__(self, a0: A0, a1: A1) -> T:
        return self.fn(a0, a1)


@dc.dataclass(frozen=True, slots=True)
class Func3(ta.Generic[A0, A1, A2, T]):
    fn: ta.Callable[[A0, A1, A2], T]

    def __call__(self, a0: A0, a1: A1, a2: A2) -> T:
        return self.fn(a0, a1, a2)


##


@dc.dataclass(frozen=True, slots=True)
class CachedFunc0(ta.Generic[T]):
    fn: ta.Callable[[], T]
    _value: T = dc.field(init=False, repr=False, compare=False, hash=False)

    def __call__(self) -> T:
        try:
            return object.__getattribute__(self, '_value')
        except AttributeError:
            pass

        value = self.fn()
        object.__setattr__(self, '_value', value)
        return value


@dc.dataclass(frozen=True, slots=True)
class AsyncCachedFunc0(ta.Generic[T]):
    fn: ta.Callable[[], ta.Awaitable[T]]
    _value: T = dc.field(init=False, repr=False, compare=False, hash=False)

    async def __call__(self) -> T:
        try:
            return object.__getattribute__(self, '_value')
        except AttributeError:
            pass

        value = await self.fn()
        object.__setattr__(self, '_value', value)
        return value


##


_TYPING_ANNOTATIONS_ATTR = '__annotate__' if sys.version_info >= (3, 14) else '__annotations__'


def typing_annotations_attr() -> str:
    return _TYPING_ANNOTATIONS_ATTR


##


@ta.runtime_checkable
class CanInt(ta.Protocol):
    def __int__(self) -> int:
        ...


@ta.runtime_checkable
class CanFloat(ta.Protocol):
    def __float__(self) -> float:
        ...


##


class static_check_isinstance(ta.Generic[T]):  # noqa
    def __init__(self, *o: T) -> None:
        pass

    def __call__(self, o: T) -> T:
        return o


class static_check_issubclass(ta.Generic[T]):  # noqa
    def __init__(self, *t: type[T]) -> None:
        pass

    def __call__(self, t: type[T]) -> type[T]:
        return t


def copy_type(o: T) -> ta.Callable[[ta.Any], T]:
    """https://github.com/python/typing/issues/769#issuecomment-903760354"""

    return lambda x: x


class copy_params(ta.Generic[U]):  # noqa
    def __call__(self, o: ta.Callable[P, T]) -> ta.Callable[[ta.Any], ta.Callable[P, U]]:
        return lambda x: x


##


@ta.runtime_checkable
class ExitStackLike(ta.Protocol):
    def enter_context(self, cm: ta.ContextManager[T]) -> T: ...


@ta.runtime_checkable
class AsyncExitStackLike(ExitStackLike, ta.Protocol):
    def enter_async_context(self, cm: ta.AsyncContextManager[T]) -> ta.Awaitable[T]: ...
