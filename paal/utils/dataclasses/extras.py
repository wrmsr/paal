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


##


@dc.dataclass(frozen=True, kw_only=True)
class ClassExtraOptions:
    cache_hash: bool | None = None


@dc.dataclass(frozen=True, kw_only=True)
class FieldExtraOptions:
    pass


##


_EXTRA_OPTIONS_ATTR = '__paal_dataclass_extra__'


def class_extra_options(
        *,
        cache_hash: bool | None = None,
) -> ta.Callable[[T], T]:
    def inner(cls):
        check.isinstance(cls, type)
        setattr(cls, _EXTRA_OPTIONS_ATTR, dc.replace(
            cls.__dict__.get(_EXTRA_OPTIONS_ATTR, ClassExtraOptions()),
            **({'cache_hash': cache_hash} if cache_hash is not None else {}),
        ))
        return cls

    return inner


def field_extra_options() -> field_modifier:
    @field_modifier
    def inner(f: dc.Field) -> dc.Field:
        f.metadata = types.MappingProxyType({
            **f.metadata,
            FieldExtraOptions: dc.replace(
                f.metadata.get(FieldExtraOptions, FieldExtraOptions()),
            ),
        })
        return f

    return inner
