import typing as ta

from ... import check
from ... import dataclasses as dc
from ... import reflect as rfl
from ...collections.misc import make_map
from .api import DEFAULT_FIELD_OPTIONS
from .api import FieldOptions


##


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class FieldInfo:
    """Computed field metadata derived from dataclass/namedtuple introspection and merged options."""

    name: str
    type: ta.Any = dc.field(compare=False)

    marshal_name: str | None
    unmarshal_names: tuple[str, ...]

    options: FieldOptions = DEFAULT_FIELD_OPTIONS

    _type_key: ta.Any = dc.field(init=False, repr=False)

    def __post_init__(self) -> None:
        un: ta.Any = self.unmarshal_names
        if not isinstance(un, tuple):
            object.__setattr__(self, 'unmarshal_names', tuple(check.not_isinstance(un, str)))
        tk: ta.Any = self.type.type_key() if isinstance(self.type, rfl.Type) else self.type
        object.__setattr__(self, '_type_key', tk)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FieldInfos:
    """Collection of field infos with precomputed lookup indexes."""

    lst: tuple[FieldInfo, ...]

    _by_name: ta.Mapping[str, FieldInfo] = dc.field(init=False, repr=False, compare=False)
    _by_marshal_name: ta.Mapping[str, FieldInfo] = dc.field(init=False, repr=False, compare=False)
    _by_unmarshal_name: ta.Mapping[str, FieldInfo] = dc.field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        lst = tuple(self.lst)
        object.__setattr__(self, 'lst', lst)
        object.__setattr__(self, '_by_name', make_map(((fi.name, fi) for fi in lst), strict=True))
        object.__setattr__(
            self,
            '_by_marshal_name',
            make_map(((fi.marshal_name, fi) for fi in lst if fi.marshal_name is not None), strict=True),
        )
        object.__setattr__(
            self,
            '_by_unmarshal_name',
            make_map(((n, fi) for fi in lst for n in fi.unmarshal_names), strict=True),
        )

    def __iter__(self) -> ta.Iterator[FieldInfo]:
        return iter(self.lst)

    def __len__(self) -> int:
        return len(self.lst)

    @property
    def by_name(self) -> ta.Mapping[str, FieldInfo]:
        return self._by_name

    @property
    def by_marshal_name(self) -> ta.Mapping[str, FieldInfo]:
        return self._by_marshal_name

    @property
    def by_unmarshal_name(self) -> ta.Mapping[str, FieldInfo]:
        return self._by_unmarshal_name
