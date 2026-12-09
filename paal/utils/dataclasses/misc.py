# ruff: noqa: SLF001 I001
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    MISSING,

    _FIELD_INITVAR,  # noqa

    _FIELDS,  # noqa

    InitVar,

    Field,
    field,

    fields,
    _is_dataclass_instance,  # noqa
    is_dataclass,
)

from .fields_ import _field_names


T = ta.TypeVar('T')


##


def replace(obj: T, /, **changes: ta.Any) -> T:
    """`dataclasses.replace`: a new object of the same class, the named fields changed."""

    if not _is_dataclass_instance(obj):
        raise TypeError('replace() should be called on dataclass instances')

    cls = type(obj)
    fns = _field_names(cls)
    if fns.no_init:
        for name in changes:
            if name in fns.no_init:
                raise TypeError(f'field {name} is declared with init=False, it cannot be specified with replace()')
    for name in fns.init:
        if name not in changes:
            f = cls.__dataclass_fields__[name]  # type: ignore[attr-defined]
            if f._field_type is _FIELD_INITVAR and f.default is MISSING:
                raise TypeError(f'InitVar {name!r} must be specified with replace()')
            changes[name] = getattr(obj, name)
    return cls(**changes)


def replace_(obj: T, /, **changes: ta.Any) -> T:
    """Just `replace` but bypassing static checks for `obj` being a dataclass."""

    return replace(obj, **changes)


##


def shallow_astuple(o: ta.Any) -> tuple[ta.Any, ...]:
    return tuple(getattr(o, f.name) for f in fields(o))


def shallow_asdict(o: ta.Any) -> dict[str, ta.Any]:
    return {f.name: getattr(o, f.name) for f in fields(o)}


##


def is_immediate_dataclass(cls: type) -> bool:
    if not isinstance(cls, type):
        raise TypeError(cls)
    return _FIELDS in cls.__dict__


##


def _install_dataclass_fn(cls: type, fn: ta.Any, fn_name: str | None = None) -> None:
    if fn_name is None:
        fn_name = str(fn.__name__)
    setattr(cls, fn_name, fn)
    fn.__qualname__ = f'{cls.__qualname__}.{fn_name}'


##


def install_cache_hash(
        *,
        cached_hash_attr: str = '__dataclass_hash__',
) -> ta.Callable[[type[T]], type[T]]:
    def inner(cls: type[T]) -> type[T]:
        if not (isinstance(cls, type) and is_dataclass(cls)):
            raise TypeError(cls)

        # dict lookup, not attribute - an eq=True/frozen=False dataclass sets __hash__ to None in the class dict, which
        # is just as unusable here as an absent or inherited one.
        if (
                (real_hash := cls.__dict__.get('__hash__')) is None or
                real_hash is object.__hash__
        ):
            raise TypeError(cls)

        def cached_hash(self) -> int:
            try:
                return object.__getattribute__(self, cached_hash_attr)
            except AttributeError:
                object.__setattr__(self, cached_hash_attr, h := real_hash(self))
            return h

        _install_dataclass_fn(cls, cached_hash, '__hash__')

        return cls

    return inner


##


def maybe_post_init(sup: ta.Any) -> bool:
    if not isinstance(sup, super):
        raise TypeError(sup)
    try:
        fn = sup.__post_init__  # type: ignore
    except AttributeError:
        return False
    fn()
    return True


##


def dataclass_repr(
        obj: ta.Any,
        *,
        terse: bool = False,
        filter: ta.Union[  # noqa
            ta.Callable[[ta.Any, Field, ta.Any], bool],
            ta.Literal['omit_none', 'omit_falsey'],
            None,
        ] = None,
) -> str:
    if filter == 'omit_none':
        filter = lambda o, f, v: v is not None  # noqa
    elif filter == 'omit_falsey':
        filter = lambda o, f, v: bool(v)  # noqa

    lst: list[str] = [
        f'{obj.__class__.__qualname__}(',
    ]

    i = 0
    for f in fields(obj):
        if not f.repr:
            continue

        v = getattr(obj, f.name)

        if filter is not None and not filter(obj, f, v):
            continue

        if i:
            lst.append(', ')
        i += 1

        if not terse:
            lst.append(f.name)
            lst.append('=')

        lst.append(repr(v))

    lst.append(')')

    return ''.join(lst)


def dataclass_repr_omit_none(obj: ta.Any) -> str:
    return dataclass_repr(obj, filter='omit_none')


def dataclass_repr_omit_falsey(obj: ta.Any) -> str:
    return dataclass_repr(obj, filter='omit_falsey')


def install_repr(
        *,
        terse: bool = False,
        filter: ta.Union[  # noqa
            ta.Callable[[ta.Any, Field, ta.Any], bool],
            ta.Literal['omit_none', 'omit_falsey'],
            None,
        ] = None,
) -> ta.Callable[[type[T]], type[T]]:
    def inner(cls: type[T]) -> type[T]:
        if not (isinstance(cls, type) and is_dataclass(cls)):
            raise TypeError(cls)

        def repr_impl(self) -> str:
            return dataclass_repr(
                self,
                terse=terse,
                filter=filter,
            )

        _install_dataclass_fn(cls, repr_impl, '__repr__')

        return cls

    return inner


##


def dataclass_descriptor_method(*bind_attrs: str, bind_owner: bool = False) -> ta.Callable:
    if not bind_attrs:
        def __get__(self, instance, owner=None):  # noqa
            return self

    elif bind_owner:
        def __get__(self, instance, owner=None):  # noqa
            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    else:
        def __get__(self, instance, owner=None):  # noqa
            if instance is None:
                return self

            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    return __get__


##


class DataclassFieldRequiredError(Exception):
    pass


def dataclass_field_required(name: str) -> ta.Callable[[], ta.Any]:
    def inner() -> ta.NoReturn:
        raise DataclassFieldRequiredError(name)
    return inner
