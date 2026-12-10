# ruff: noqa: SLF001 I001
import dataclasses as dc
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _FIELD_CLASSVAR,  # noqa

    _FIELDS,  # noqa
)

from .. import check


T = ta.TypeVar('T')


##


def fields_by_name(class_or_instance: ta.Any) -> ta.Mapping[str, dc.Field]:
    try:
        return getattr(class_or_instance, _FIELDS)
    except AttributeError:
        raise TypeError('must be called with a dataclass type or instance') from None


##
# `dataclasses.fields` and `dataclasses.replace` without their per-call work (each walks and checks every Field object,
# in Python): the field names of a class are worked out once.


class _FieldNames(ta.NamedTuple):
    init: tuple[str, ...]  # the fields `__init__` takes
    no_init: frozenset[str]  # the fields it does not (init=False)
    all: tuple[str, ...]  # both, in order


def _build_field_names(cls: type) -> _FieldNames:
    init: list[str] = []
    no_init: list[str] = []
    all_names: list[str] = []

    for f in cls.__dataclass_fields__.values():  # type: ignore[attr-defined]
        kind = f._field_type  # noqa: SLF001
        if kind is _FIELD_CLASSVAR:
            continue
        (init if f.init else no_init).append(f.name)
        all_names.append(f.name)

    return _FieldNames(
        init=tuple(init),
        no_init=frozenset(no_init),
        all=tuple(all_names),
    )


_FIELD_NAMES_ATTR = '__paal_dataclass_field_names__'


def _field_names(cls: type) -> _FieldNames:
    try:
        return getattr(cls, _FIELD_NAMES_ATTR)
    except AttributeError:
        return _build_field_names(cls)


def field_names(cls: type) -> tuple[str, ...]:
    """The names of a dataclass's fields, in order (`dataclasses.fields`, less the Field objects)."""

    return _field_names(cls).all


##


class field_modifier:  # noqa
    def __init__(self, fn: ta.Callable[[dc.Field], dc.Field]) -> None:
        super().__init__()

        self.fn = fn

    def __ror__(self, other: T) -> T:
        return self(other)

    def __call__(self, f: T) -> T:
        return check.isinstance(self.fn(check.isinstance(f, dc.Field)), dc.Field)  # type: ignore


##


def make_field(
        name: str | None = None,
        type: ta.Any | None = None,  # noqa
        *,
        default: ta.Any = dc.MISSING,
        default_factory: ta.Any = dc.MISSING,
        init: bool = True,
        repr: bool = True,  # noqa
        hash: bool | None = None,  # noqa
        compare: bool = True,
        metadata: ta.Mapping | None = None,
        kw_only: ta.Any = dc.MISSING,
        doc: ta.Any | None = None,
) -> dc.Field:
    fld = dc.field(
        default=default,
        default_factory=default_factory,
        init=init,
        repr=repr,
        hash=hash,
        compare=compare,
        metadata=metadata,
        kw_only=kw_only,
        doc=doc,
    )

    if name is not None:
        fld.name = name
    if type is not None:
        fld.type = type

    return fld
