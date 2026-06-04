"""
Inline helpers to check states, raise exceptions, and do some type-casting along the way. We don't use the `assert` in
production, so these fill that gap - similar to `com.google.common.base.Preconditions`.

Generally import `from ._utils import check` and use like `x = check.isinstance(y, str)`.

This package absolutely does *not* intend to replace all cases of raising exceptions! It's only a replacement for cases
where an `assert` statement would have lazily been used to enforce correctness, or when an inline helper expr is more
convenient than an if statement.

Also, *do not use this in test code* - use `assert` statements there!

Check functions may be given additional args to override the default args passed to exception instantiation. As a
special case, if exactly one such arg is passed and it is a non-`type` callable, it is called and its result is used as
the actual args given to the exception - if that result is a `tuple` it will be passed as varargs, otherwise it will be
passed as the only arg.
"""
import typing as ta


T = ta.TypeVar('T')


_callable = callable
_isinstance = isinstance
_issubclass = issubclass


##


def _raise(
        exc_type: type[Exception],
        given_args: tuple[ta.Any, ...],
        *default_args: ta.Any,
) -> ta.NoReturn:
    args: ta.Sequence[ta.Any] = given_args
    if (
            len(args) == 1 and
            _callable(a0 := args[0]) and
            not _isinstance(a0, type)
    ):
        if _isinstance(fv := a0(), tuple):
            args = fv  # type: ignore[assignment]
        else:
            args = (fv,)
    elif not args:
        args = default_args

    exc = exc_type(*args)

    raise exc


##


def arg(b: bool, /, *args: ta.Any) -> None:
    if not b:
        _raise(ValueError, args, 'Argument condition not met')


def state(b: bool, /, *args: ta.Any) -> None:
    if not b:
        _raise(ValueError, args, 'State condition not met')


#


def none(v: ta.Any, /, *args: ta.Any) -> None:
    if v is not None:
        _raise(ValueError, args, 'Must be None', v)


def not_none(v: T | None, /, *args: ta.Any) -> T:
    if v is None:
        _raise(ValueError, args, 'Must not be None', v)

    return v


def equal(v: T, o: ta.Any, /, *args: ta.Any) -> T:
    if o != v:
        _raise(ValueError, args, 'Must be equal', v, o)

    return v


def not_equal(v: T, o: ta.Any, /, *args: ta.Any) -> T:
    if o == v:
        _raise(ValueError, args, 'Must not be equal', v, o)

    return v


def is_(v: T, o: ta.Any, /, *args: ta.Any) -> T:
    if o is not v:
        _raise(ValueError, args, 'Must be the same', v, o)

    return v


def is_not(v: T, o: ta.Any, /, *args: ta.Any) -> T:
    if o is v:
        _raise(ValueError, args, 'Must not be the same', v, o)

    return v


def callable(v: T, /, *args: ta.Any) -> T:  # noqa
    if not _callable(v):
        _raise(TypeError, args, 'Must be callable', v)

    return v


def non_empty_str(v: str | None, /, *args: ta.Any) -> str:
    if not _isinstance(v, str) or not v:
        _raise(ValueError, args, 'Must be non-empty str', v)

    return v


#


@ta.overload
def isinstance(v: ta.Any, spec: type[T], /, *args: ta.Any) -> T: ...  # noqa


@ta.overload
def isinstance(v: ta.Any, spec: ta.Any, /, *args: ta.Any) -> ta.Any: ...  # noqa


def isinstance(v, spec, *args):  # noqa
    if not _isinstance(v, spec):
        _raise(TypeError, args, 'Must be instance', v, spec)

    return v


def not_isinstance(v: T, spec: ta.Any, /, *args: ta.Any) -> T:  # noqa
    if _isinstance(v, spec):
        _raise(TypeError, args, 'Must not be instance', v, spec)

    return v


def issubclass(v: type[T], spec: ta.Any, /, *args: ta.Any) -> type[T]:  # noqa
    if not _issubclass(v, spec):
        _raise(TypeError, args, 'Must be subclass', v, spec)

    return v


def not_issubclass(v: type[T], spec: ta.Any, /, *args: ta.Any) -> type[T]:
    if _issubclass(v, spec):
        _raise(TypeError, args, 'Must not be subclass', v, spec)

    return v
