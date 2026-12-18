import types
import typing as ta

from ... import check
from ... import dataclasses as dc
from ...maybes import Maybe
from ..api.metadata import add_class_metadata
from ..api.naming import NamedCasing
from ..api.naming import Naming
from ..api.vias import MarshalVia
from ..api.vias import UnmarshalVia
from .api import DEFAULT_FIELD_OPTIONS
from .api import FieldOptions
from .api import ObjectOptions
from .api import ObjectOptionsMetadata


T = ta.TypeVar('T')


##


def dc_field_options(
        *,
        name: str | None = None,
        alts: ta.Iterable[str] | None = None,
        omit_if: ta.Callable[[ta.Any], bool] | None = None,
        default: Maybe[ta.Any] | None = None,
        embed: bool | None = None,
        generic_replace: bool | None = None,
        no_marshal: bool | None = None,
        no_unmarshal: bool | None = None,
        marshal_via: MarshalVia | None = None,
        unmarshal_via: UnmarshalVia | None = None,
) -> dc.field_modifier:
    updates = FieldOptions(
        name=name,
        alts=tuple(check.not_isinstance(alts, str)) if alts is not None else None,
        omit_if=omit_if,
        default=default,
        embed=embed,
        generic_replace=generic_replace,
        no_marshal=no_marshal,
        no_unmarshal=no_unmarshal,
        marshal_via=marshal_via,
        unmarshal_via=unmarshal_via,
    )

    @dc.field_modifier
    def inner(f: dc.Field[ta.Any]) -> dc.Field[ta.Any]:
        existing = f.metadata.get(FieldOptions, DEFAULT_FIELD_OPTIONS) if f.metadata else DEFAULT_FIELD_OPTIONS
        merged = existing.merge(updates)
        f.metadata = types.MappingProxyType({
            **(f.metadata or {}),
            FieldOptions: merged,
        })
        return f

    return inner


def update_field_options(
        field: str | ta.Iterable[str] | None = None,
        *,
        name: str | None = None,
        alts: ta.Iterable[str] | None = None,
        omit_if: ta.Callable[[ta.Any], bool] | None = None,
        default: Maybe[ta.Any] | None = None,
        embed: bool | None = None,
        generic_replace: bool | None = None,
        no_marshal: bool | None = None,
        no_unmarshal: bool | None = None,
        marshal_via: MarshalVia | None = None,
        unmarshal_via: UnmarshalVia | None = None,
) -> ta.Callable[[type[T]], type[T]]:
    fo = FieldOptions(
        name=name,
        alts=tuple(check.not_isinstance(alts, str)) if alts is not None else None,
        omit_if=omit_if,
        default=default,
        embed=embed,
        generic_replace=generic_replace,
        no_marshal=no_marshal,
        no_unmarshal=no_unmarshal,
        marshal_via=marshal_via,
        unmarshal_via=unmarshal_via,
    )

    if field is None or isinstance(field, str):
        fd: dict[str | None, FieldOptions] = {field: fo}
    else:
        fd = {f: fo for f in field}

    md = ObjectOptionsMetadata(ObjectOptions(fields=fd))

    def inner(cls: type[T]) -> type[T]:
        return add_class_metadata(cls, md)

    return inner


def update_object_options(
        *,
        field_naming: Naming | NamedCasing | None = None,
        ignore_unknown: bool | None = None,
        unwrap_if_single_field: ta.Literal['marshal', 'unmarshal', True, None] = None,
        unknown_field: str | None = None,
        source_field: str | None = None,
        field_defaults: FieldOptions = DEFAULT_FIELD_OPTIONS,
) -> ta.Callable[[type[T]], type[T]]:
    md = ObjectOptionsMetadata(ObjectOptions(
        field_naming=field_naming,
        ignore_unknown=ignore_unknown,
        unwrap_if_single_field=unwrap_if_single_field,
        unknown_field=unknown_field,
        source_field=source_field,
        field_defaults=field_defaults,
    ))

    def inner(cls: type[T]) -> type[T]:
        return add_class_metadata(cls, md)

    return inner
