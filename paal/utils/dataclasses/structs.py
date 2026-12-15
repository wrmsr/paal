# ruff: noqa: SLF001 I001
"""
Options involving memory layout / allocation, *possibly* later intended for use outside of this codebase.

Because this may evolve to be used outside this codebase it's stored on class and fields as an untyped dict.
"""
import dataclasses as dc
import types
import typing as ta

from .. import check
from .fields_ import field_modifier
from .names import _STRUCT_OPTIONS_ATTR
from .unboxed import UNBOXED_TYPES
from .unboxed import UnboxedType


T = ta.TypeVar('T')


##


@dc.dataclass(frozen=True, kw_only=True)
class ClassStructOptions:
    no_gc: bool | None = None
    arena: bool | None = None
    unboxed: bool | ta.Literal['auto'] | None = None  # noqa

    def __post_init__(self) -> None:
        check.isinstance(self.no_gc, (bool, None))
        check.isinstance(self.arena, (bool, None))
        if self.unboxed is not None:
            check.arg(isinstance(self.unboxed, bool) or self.unboxed == 'auto')


@dc.dataclass(frozen=True, kw_only=True)
class FieldStructOptions:
    unboxed: UnboxedType | ta.Literal[False] | None = None

    def __post_init__(self) -> None:
        if self.unboxed is not None:
            check.arg(self.unboxed is False or self.unboxed in UNBOXED_TYPES)


##


def class_struct_options(
        *,
        no_gc: bool | None = None,  # noqa
        arena: bool | None = None,  # noqa
        unboxed: bool | ta.Literal['auto'] | None = None,  # noqa
) -> ta.Callable[[T], T]:
    def inner(cls):
        check.isinstance(cls, type)
        setattr(cls, _STRUCT_OPTIONS_ATTR, {
            **cls.__dict__.get(_STRUCT_OPTIONS_ATTR, {}),
            **{k: v for k, v in (
                ('no_gc', no_gc),
                ('arena', arena),
                ('unboxed', unboxed),
            ) if v is not None},
        })
        return cls

    return inner


def field_struct_options(
        *,
        unboxed: UnboxedType | ta.Literal[False] | None = None,  # noqa
) -> field_modifier:
    @field_modifier
    def inner(f: dc.Field) -> dc.Field:
        f.metadata = types.MappingProxyType({
            **f.metadata,
            _STRUCT_OPTIONS_ATTR: {
                **f.metadata.get(_STRUCT_OPTIONS_ATTR, {}),
                **{k: v for k, v in (
                    ('unboxed', unboxed),
                ) if v is not None},
            },
        })
        return f

    return inner


##


def get_class_struct_options(cls: type) -> ClassStructOptions:
    raw = cls.__dict__.get(_STRUCT_OPTIONS_ATTR)
    if raw is None:
        return ClassStructOptions()
    if not isinstance(raw, ta.Mapping):
        raise TypeError(f'{cls.__name__}: {_STRUCT_OPTIONS_ATTR} must be a mapping')
    return ClassStructOptions(**raw)


def get_field_struct_options(cls: type, f: dc.Field) -> FieldStructOptions:
    if not f.metadata:
        return FieldStructOptions()
    try:
        raw = f.metadata[_STRUCT_OPTIONS_ATTR]
    except (KeyError, AttributeError, TypeError):
        return FieldStructOptions()
    if raw is None:
        return FieldStructOptions()
    if not isinstance(raw, ta.Mapping):
        raise TypeError(f'{cls.__name__}.{f.name}: metadata[{_STRUCT_OPTIONS_ATTR!r}] must be a mapping')
    return FieldStructOptions(**raw)
