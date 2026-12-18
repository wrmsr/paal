"""
Obviously inspired by kotlin. This is intended to complement, not compete with, dependency injection: where DI replaces
kwargs, this replaces globals. Or, in more 'coarse' terms: DI is for classes, this is for functions.

Primary intended usecases:
 - logging / metrics
 - marshaling
 - typeclass-y / capability things

Possible additional usecases:
 - 'current_user' and such - at least the dep is explicit (versus just referring to a global cvar)
"""
import contextvars
import functools
import inspect
import types
import typing as ta

from .injectinspect import injection_inspect
from .reflectlite import get_optional_alias_arg
from .reflectlite import is_optional_alias


T = ta.TypeVar('T')
U = ta.TypeVar('U')

P = ta.ParamSpec('P')

CallableT = ta.TypeVar('CallableT', bound=ta.Callable)

type Params = ta.Sequence[Param]


##


_BINDINGS: contextvars.ContextVar[ta.Mapping[ta.Any, ta.Any]] = contextvars.ContextVar(
    'contextual._BINDINGS',
    default=types.MappingProxyType({}),
)


##


class UnboundError(RuntimeError):
    pass


def _raise_unbound_error(*args, **kwargs):
    raise UnboundError


@ta.final
class NO_DEFAULT:  # noqa
    def __new__(cls, *args, **kwargs):  # noqa
        raise TypeError


_DEFAULT_ATTR = '__contextual_default__'


@ta.final
class _UnboundParam:
    def __init__(self, default: ta.Any = NO_DEFAULT) -> None:
        object.__setattr__(self, _DEFAULT_ATTR, default)

    # These make a reasonable attempt to prevent misuse, but it does not attempt to cover all possible accesses (like
    # something like `wrapt` would). In practice the raising paths will only be hit when a function using
    # `param`'s is not wrapped in `@wrap()` - which is always a bug.

    def __getattribute__(self, item):
        # Needed by inspect
        if item == '__class__':
            return object.__getattribute__(self, item)

        raise UnboundError

    __setattr__ = _raise_unbound_error
    __delattr__ = _raise_unbound_error

    __call__ = _raise_unbound_error
    __bool__ = _raise_unbound_error

    __hash__ = _raise_unbound_error
    __eq__ = _raise_unbound_error
    __ne__ = _raise_unbound_error

    __lt__ = _raise_unbound_error
    __le__ = _raise_unbound_error
    __gt__ = _raise_unbound_error
    __ge__ = _raise_unbound_error

    __getstate__ = _raise_unbound_error
    __reduce__ = _raise_unbound_error
    __reduce_ex__ = _raise_unbound_error

    __str__ = _raise_unbound_error
    # __repr__ = _raise_unbound_error  # Needed by inspect
    __format__ = _raise_unbound_error


def is_unbound_param(obj: ta.Any) -> bool:
    return isinstance(obj, _UnboundParam)


#


@ta.overload
def param() -> T: ...  # type: ignore[type-var]


@ta.overload
def param(default: T, /) -> T: ...


def param(default=NO_DEFAULT, /):
    return _UnboundParam(default)


##


@ta.final
class Param:
    def __init__(
            self,
            name: str,
            key: ta.Any,
            *,
            default: ta.Any = NO_DEFAULT,
    ) -> None:
        self._name = name
        self._key = key
        self._default = default

    def __repr__(self) -> str:
        return (
            f'{self.__class__.__name__}('
            f'name={self._name!r}, '
            f'key={self._key!r}, '
            f'default={self._default!r})'
        )

    @property
    def name(self) -> str:
        return self._name

    @property
    def key(self) -> ta.Any:
        return self._key

    @property
    def default(self) -> ta.Any:
        return self._default


def inspect_params(
        fn: ta.Any,
        *,
        raw_optional: bool = False,
) -> Params:
    insp = injection_inspect(fn)

    lst: list[Param] = []

    for p in insp.signature.parameters.values():
        if (pd := p.default) is inspect.Signature.empty or not isinstance(pd, _UnboundParam):
            continue

        # 3.8 inspect.signature doesn't eval_str but typing.get_type_hints does, so prefer that.
        ann = insp.type_hints.get(p.name, p.annotation)

        if (
                not raw_optional and
                is_optional_alias(ann)
        ):
            ann = get_optional_alias_arg(ann)

        lst.append(Param(
            p.name,
            ann,
            default=object.__getattribute__(pd, _DEFAULT_ATTR),
        ))

    return tuple(lst)


##


_WRAPPER_ATTR = '__contextual_wrapper__'


@ta.final
class _Wrapper(ta.Generic[T]):
    def __init__(self, fn: ta.Callable[..., T]) -> None:
        self._fn = fn

        def _params() -> Params:
            nonlocal _params
            params = self.params()
            _params = lambda: params
            return params

        @functools.wraps(fn)
        def wrapped(*args: ta.Any, **kwargs: ta.Any) -> T:
            bindings = _BINDINGS.get()

            p: Param
            nonlocal _params  # noqa
            for p in _params():
                if (pn := p._name) in kwargs:  # noqa
                    continue
                try:
                    kwargs[pn] = bindings[p._key]  # noqa
                except KeyError:
                    if (pd := p._default) is not NO_DEFAULT:  # noqa
                        kwargs[pn] = pd
                    else:
                        raise UnboundError(fn, p) from None

            return fn(*args, **kwargs)

        setattr(wrapped, _WRAPPER_ATTR, self)

        self._wrapped = wrapped

    #

    _params: Params

    def params(self) -> Params:
        try:
            return self._params
        except AttributeError:
            pass
        self._params = params = inspect_params(self._fn)
        return params

    #

    _wrapped: ta.Callable[..., T]

    @property
    def wrapped(self) -> ta.Callable[..., T]:
        return self._wrapped


def is_wrapped(obj: ta.Any) -> bool:
    if not callable(obj):
        raise TypeError(obj)
    try:
        wa = getattr(obj, _WRAPPER_ATTR)
    except AttributeError:
        return False
    return isinstance(wa, _Wrapper)


class Wrapping(ta.Protocol):
    @ta.overload
    def __call__(self, ty: type[T]) -> type[T]: ...

    @ta.overload
    def __call__(self, fn: ta.Callable[P, T]) -> ta.Callable[P, T]: ...


def wrap() -> Wrapping:
    def inner(obj):
        if is_wrapped(obj):
            return obj

        elif isinstance(obj, type):
            wr_init = _Wrapper(getattr(obj, '__init__')).wrapped
            setattr(obj, '__init__', wr_init)
            wr_init.__qualname__ = f'{obj.__qualname__}.__init__'
            return obj

        elif callable(obj):
            return _Wrapper(obj).wrapped

        else:
            raise TypeError(f'Cannot wrap non-callable object: {obj!r}')

    return inner  # noqa


##


@ta.final
class _Binder:
    def __init__(self, bindings: ta.Mapping[ta.Any, ta.Any]) -> None:
        self._bindings = bindings

    _token: contextvars.Token

    def __enter__(self) -> None:
        self._token = _BINDINGS.set({
            **_BINDINGS.get(),
            **self._bindings,
        })

    def __exit__(self, et, e, tb) -> None:
        _BINDINGS.reset(self._token)


def bind(bindings: ta.Mapping[ta.Any, ta.Any]) -> ta.ContextManager[None]:
    return _Binder(bindings)


##


@ta.overload
def get(key: type[T], /) -> T: ...


@ta.overload
def get(key: type[T], default: T | U, /) -> T | U: ...


def get(key, default=NO_DEFAULT, /):
    try:
        return _BINDINGS.get()[key]
    except KeyError:
        if default is not NO_DEFAULT:
            return default
        raise UnboundError(key) from None
