import typing as ta

from ... import check
from ... import dataclasses as dc
from ...cached import locked_cached_nullary
from ...maybes import Maybe
from ...objects import Identity
from ..api.configs import Config
from ..api.naming import NamedCasing
from ..api.naming import Naming
from ..api.vias import MarshalVia
from ..api.vias import UnmarshalVia


##


def _hash_key_safe(v: ta.Any) -> ta.Any:
    try:
        hash(v)
    except TypeError:
        return Identity(v)
    return v


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class FieldOptions:
    """Unified field options for marshaling/unmarshaling a single field."""

    name: str | None = None
    alts: tuple[str, ...] | None = None

    omit_if: ta.Callable[[ta.Any], bool] | None = None
    default: Maybe[ta.Any] | None = dc.field(default=None, compare=False)
    embed: bool | None = None
    generic_replace: bool | None = None

    no_marshal: bool | None = None
    no_unmarshal: bool | None = None

    marshal_via: MarshalVia | None = None
    unmarshal_via: UnmarshalVia | None = None

    _default_key: ta.Any = dc.field(init=False, repr=False)

    def __post_init__(self) -> None:
        check.isinstance(self.default, (Maybe, None))
        check.isinstance(self.marshal_via, (MarshalVia, None))
        check.isinstance(self.unmarshal_via, (UnmarshalVia, None))

        alts: ta.Any = self.alts
        if alts is not None and not isinstance(alts, tuple):
            object.__setattr__(self, 'alts', tuple(check.not_isinstance(alts, str)))

        if self.default is None:
            dk: ta.Any = None
        elif self.default.present:
            dk = (True, _hash_key_safe(self.default.must()))
        else:
            dk = (False,)
        object.__setattr__(self, '_default_key', dk)

    def merge(self, *overrides: FieldOptions | None) -> FieldOptions:
        kw: dict[str, ta.Any] = {}
        for obj in (self, *overrides):
            if obj is None:
                continue
            for fname in _field_options_field_names():
                if (fv := getattr(obj, fname)) is None:
                    continue
                kw[fname] = fv

        if not kw:
            return self
        return FieldOptions(**kw)

    def __bool__(self) -> ta.NoReturn:
        raise TypeError


@locked_cached_nullary
def _field_options_field_names() -> tuple[str, ...]:
    return tuple(f.name for f in dc.fields(FieldOptions) if f.init)


DEFAULT_FIELD_OPTIONS: ta.Final = FieldOptions()


##


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class ObjectSpecials:
    """Special field names for an object."""

    unknown: str | None = None
    source: str | None = None

    _set: frozenset[str] = dc.field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        s = frozenset(v for v in (self.unknown, self.source) if v is not None)
        object.__setattr__(self, '_set', s)

    @property
    def set(self) -> frozenset[str]:
        return self._set


DEFAULT_OBJECT_SPECIALS: ta.Final = ObjectSpecials()


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class ObjectOptions(Config):
    """Object-level marshaling options."""

    field_naming: Naming | NamedCasing | None = None

    ignore_unknown: bool | None = None
    unwrap_if_single_field: ta.Literal['marshal', 'unmarshal', True, None] = None

    unknown_field: str | None = None
    source_field: str | None = None

    field_defaults: FieldOptions = DEFAULT_FIELD_OPTIONS
    fields: ta.Mapping[str | None, FieldOptions] | None = None

    _specials: ObjectSpecials = dc.field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.fields is not None and not isinstance(self.fields, frozendict):
            object.__setattr__(self, 'fields', frozendict(self.fields))
        object.__setattr__(
            self,
            '_specials',
            ObjectSpecials(unknown=self.unknown_field, source=self.source_field),
        )

    @property
    def specials(self) -> ObjectSpecials:
        return self._specials

    def merge(self, *overrides: ObjectOptions | None) -> ObjectOptions:
        kw: dict[str, ta.Any] = {}
        for obj in (self, *overrides):
            if obj is None:
                continue

            for fname in _object_options_field_names():
                if (fv := getattr(obj, fname)) is None:
                    continue

                if fname == 'field_defaults':
                    fv = kw.get('field_defaults', DEFAULT_FIELD_OPTIONS).merge(fv)

                elif fname == 'fields':
                    fd: dict[str | None, FieldOptions] = dict(kw.get('fields') or {})

                    if (nfo := fv.get(None)) is not None:
                        for fn, fo in list(fd.items()):
                            if fn is None:
                                continue
                            fd[fn] = nfo.merge(fo)
                        fd[None] = xnfo.merge(nfo) if (xnfo := fd.get(None)) is not None else nfo
                    nfo = fd.get(None)

                    for fn, fo in fv.items():
                        if fn is None:
                            continue
                        if fn in fd:
                            fd[fn] = fd[fn].merge(fo)
                        else:
                            fd[fn] = nfo.merge(fo) if nfo is not None else fo

                    fv = frozendict(fd)

                kw[fname] = fv

        if not kw:
            return self
        return ObjectOptions(**kw)

    def __bool__(self) -> ta.NoReturn:
        raise TypeError


@locked_cached_nullary
def _object_options_field_names() -> tuple[str, ...]:
    return tuple(f.name for f in dc.fields(ObjectOptions) if f.init)


DEFAULT_OBJECT_OPTIONS: ta.Final = ObjectOptions()


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class ObjectOptionsMetadata:
    opts: ObjectOptions
