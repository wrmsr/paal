"""
Extra options for dataclass machinery, *not* intended for use outside the paal codebase.

Because this is for internal use only it's stored on classes and fields directly as its options dataclass.
"""
import dataclasses as dc
import types
import typing as ta

from ..check import check
from .fields_ import field_modifier


T = ta.TypeVar('T')


ReprFn: ta.TypeAlias = ta.Callable[[ta.Any], str | None]


##


@dc.dataclass(frozen=True, kw_only=True)
class ClassExtraOptions:
    cache_hash: bool | None = None
    soa: bool | None = None

    repr_id: bool | None = None
    terse_repr: bool | None = None
    default_repr_fn: ReprFn | None = None

    def __post_init__(self) -> None:
        check.isinstance(self.cache_hash, (bool, None))
        check.isinstance(self.soa, (bool, None))

        check.isinstance(self.repr_id, (bool, None))
        check.isinstance(self.terse_repr, (bool, None))
        if self.default_repr_fn is not None:
            check.callable(self.default_repr_fn)


@dc.dataclass(frozen=True, kw_only=True)
class FieldExtraOptions:
    repr_fn: ReprFn | None = None
    repr_priority: int | None = None
    inline: bool | None = None

    def __post_init__(self) -> None:
        if self.repr_fn is not None:
            check.callable(self.repr_fn)
        check.isinstance(self.repr_priority, (int, None))
        check.isinstance(self.inline, (bool, None))


##


_EXTRA_OPTIONS_ATTR = '__paal_dataclass_extra__'


def class_extra_options(
        *,
        cache_hash: bool | None = None,
        soa: bool | None = None,

        repr_id: bool | None = None,
        terse_repr: bool | None = None,
        default_repr_fn: ReprFn | None = None,
) -> ta.Callable[[T], T]:
    def inner(cls):
        check.isinstance(cls, type)
        setattr(cls, _EXTRA_OPTIONS_ATTR, dc.replace(
            cls.__dict__.get(_EXTRA_OPTIONS_ATTR, ClassExtraOptions()),
            **{k: v for k, v in (
                ('cache_hash', cache_hash),
                ('soa', soa),
                ('repr_id', repr_id),
                ('terse_repr', terse_repr),
                ('default_repr_fn', default_repr_fn),
            ) if v is not None},
        ))
        return cls

    return inner


def field_extra_options(
        *,
        repr_fn: ReprFn | None = None,
        repr_priority: int | None = None,
        inline: bool | None = None,
) -> field_modifier:
    @field_modifier
    def inner(f: dc.Field) -> dc.Field:
        f.metadata = types.MappingProxyType({
            **f.metadata,
            FieldExtraOptions: dc.replace(
                f.metadata.get(FieldExtraOptions, FieldExtraOptions()),
                **{k: v for k, v in (
                    ('repr_fn', repr_fn),
                    ('repr_priority', repr_priority),
                    ('inline', inline),
                ) if v is not None},
            ),
        })
        return f

    return inner


##


def get_class_extra_options(cls: type) -> ClassExtraOptions:
    return cls.__dict__.get(_EXTRA_OPTIONS_ATTR, ClassExtraOptions())


def get_field_extra_options(cls: type, f: dc.Field) -> FieldExtraOptions:
    if not f.metadata:
        return FieldExtraOptions()
    try:
        return f.metadata[FieldExtraOptions]
    except (KeyError, AttributeError, TypeError):
        return FieldExtraOptions()
