"""
Unified dataclass options (`ClassOptions`, `FieldOptions`) and normalized structural specs (`ClassSpec`, `FieldSpec`).

`class_options(...)` and `field_options(...)` are stackable (every option defaults to `None` and merges non-`None`
values cleanly).
"""
import dataclasses as dc
import enum
import types
import typing as ta

from ..check import check
from .fields_ import field_modifier
from .names import CLASS_OPTIONS_ATTR
from .unboxed import UNBOXED_TYPES
from .unboxed import UnboxedType


T = ta.TypeVar('T')

ReprFn: ta.TypeAlias = ta.Callable[[ta.Any], str | None]
ReprFnKind: ta.TypeAlias = ta.Literal['or_none', 'short']
ReprFnSpec: ta.TypeAlias = ReprFn | ReprFnKind

REPR_FN_KINDS: frozenset[str] = frozenset(('or_none', 'short'))


def _check_repr_fn(fn: ta.Any) -> None:
    if isinstance(fn, str):
        check.arg(fn in REPR_FN_KINDS)
    else:
        check.callable(fn)


##


class FieldType(enum.StrEnum):
    INSTANCE = enum.auto()
    CLASS_VAR = enum.auto()
    INIT_VAR = enum.auto()


##


_NONE_TYPE = type(None)
_OPT_BOOL: tuple[type, type] = (bool, _NONE_TYPE)
_OPT_INT: tuple[type, type] = (int, _NONE_TYPE)


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class ClassOptions:
    """Stackable class-level options (all default to `None` for clean merging)."""

    # Struct / memory layout
    no_gc: bool | None = None
    unboxed: bool | ta.Literal['auto'] | None = None  # noqa

    # Codegen / behavior extensions
    cache_hash: bool | None = None
    soa: bool | None = None
    packed: bool | None = None
    gen_replace: bool | None = None

    # Repr customization
    repr_id: bool | None = None
    terse_repr: bool | None = None
    default_repr_fn: ReprFnSpec | None = None

    def __post_init__(self) -> None:
        check.isinstance(self.no_gc, _OPT_BOOL)
        if self.unboxed is not None:
            check.arg(isinstance(self.unboxed, bool) or self.unboxed == 'auto')

        check.isinstance(self.cache_hash, _OPT_BOOL)
        check.isinstance(self.soa, _OPT_BOOL)
        check.isinstance(self.packed, _OPT_BOOL)
        check.isinstance(self.gen_replace, _OPT_BOOL)

        check.isinstance(self.repr_id, _OPT_BOOL)
        check.isinstance(self.terse_repr, _OPT_BOOL)
        if self.default_repr_fn is not None:
            _check_repr_fn(self.default_repr_fn)


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class FieldOptions:
    """Stackable field-level options (all default to `None` for clean merging)."""

    unboxed: UnboxedType | ta.Literal[False] | None = None
    inline: bool | None = None
    repr_fn: ReprFnSpec | None = None
    repr_priority: int | None = None

    def __post_init__(self) -> None:
        if self.unboxed is not None:
            check.arg(self.unboxed is False or self.unboxed in UNBOXED_TYPES)
        check.isinstance(self.inline, _OPT_BOOL)
        if self.repr_fn is not None:
            _check_repr_fn(self.repr_fn)
        check.isinstance(self.repr_priority, _OPT_INT)


_EMPTY_CLASS_OPTIONS = ClassOptions()
_EMPTY_FIELD_OPTIONS = FieldOptions()


##


def class_options(
        *,
        no_gc: bool | None = None,
        unboxed: bool | ta.Literal['auto'] | None = None,

        cache_hash: bool | None = None,
        soa: bool | None = None,
        packed: bool | None = None,
        gen_replace: bool | None = None,

        repr_id: bool | None = None,
        terse_repr: bool | None = None,
        default_repr_fn: ReprFnSpec | None = None,
) -> ta.Callable[[T], T]:
    updates = {
        k: v
        for k, v in (
            ('no_gc', no_gc),
            ('unboxed', unboxed),
            ('cache_hash', cache_hash),
            ('soa', soa),
            ('packed', packed),
            ('gen_replace', gen_replace),
            ('repr_id', repr_id),
            ('terse_repr', terse_repr),
            ('default_repr_fn', default_repr_fn),
        )
        if v is not None
    }

    # Validate eagerly at decorator creation time too.
    opts = ClassOptions(
        no_gc=no_gc,
        unboxed=unboxed,
        cache_hash=cache_hash,
        soa=soa,
        packed=packed,
        gen_replace=gen_replace,
        repr_id=repr_id,
        terse_repr=terse_repr,
        default_repr_fn=default_repr_fn,
    )

    def inner(cls):
        check.isinstance(cls, type)
        cur = cls.__dict__.get(CLASS_OPTIONS_ATTR)
        if cur is None:
            setattr(cls, CLASS_OPTIONS_ATTR, opts)
        else:
            setattr(cls, CLASS_OPTIONS_ATTR, dc.replace(cur, **updates))
        return cls

    return inner


class FieldOptionsModifier(field_modifier):
    def __init__(self, options: FieldOptions, fn: ta.Callable[[dc.Field], dc.Field]) -> None:
        super().__init__(fn)

        self.options = options
        self._metadata = types.MappingProxyType({FieldOptions: options})

    @property
    def metadata(self) -> ta.Mapping[ta.Any, ta.Any]:
        return self._metadata


def field_options(
        *,
        unboxed: UnboxedType | ta.Literal[False] | None = None,
        inline: bool | None = None,
        repr_fn: ReprFnSpec | None = None,
        repr_priority: int | None = None,
) -> FieldOptionsModifier:
    updates = {
        k: v
        for k, v in (
            ('unboxed', unboxed),
            ('inline', inline),
            ('repr_fn', repr_fn),
            ('repr_priority', repr_priority),
        )
        if v is not None
    }

    # Validate eagerly at modifier creation time too.
    opts = FieldOptions(
        unboxed=unboxed,
        inline=inline,
        repr_fn=repr_fn,
        repr_priority=repr_priority,
    )

    def inner(f: dc.Field) -> dc.Field:
        md = f.metadata
        if not md:
            f.metadata = types.MappingProxyType({FieldOptions: opts})
        elif (cur := md.get(FieldOptions)) is None:
            f.metadata = types.MappingProxyType({**md, FieldOptions: opts})
        else:
            f.metadata = types.MappingProxyType({
                **md,
                FieldOptions: dc.replace(cur, **updates),
            })
        return f

    return FieldOptionsModifier(opts, inner)


##


def get_class_options(cls: type) -> ClassOptions:
    return cls.__dict__.get(CLASS_OPTIONS_ATTR, _EMPTY_CLASS_OPTIONS)


def get_field_options(f: dc.Field) -> FieldOptions:
    md = f.metadata
    if not md:
        return _EMPTY_FIELD_OPTIONS
    try:
        return md[FieldOptions]
    except (KeyError, AttributeError, TypeError):
        return _EMPTY_FIELD_OPTIONS


##
# Normalized immutable specs (structural inputs + opaque runtime bindings separated for pregen keying).

@dc.dataclass(frozen=True, kw_only=True, eq=False, slots=True)
class FieldSpec:
    name: str
    annotation: ta.Any

    default: ta.Any = dc.MISSING
    default_factory: ta.Any = dc.MISSING

    # std
    init: bool = True
    repr: bool = True
    hash: bool | None = None
    compare: bool = True
    metadata: ta.Mapping[ta.Any, ta.Any] | None = None
    kw_only: bool = False
    doc: ta.Any = None

    # ext
    unboxed: UnboxedType | ta.Literal[False] | None = None
    inline: bool = False
    repr_fn: ReprFnSpec | None = None
    repr_priority: int | None = None

    # derived
    field_type: FieldType = FieldType.INSTANCE


@dc.dataclass(frozen=True, kw_only=True, eq=False, slots=True)
class ClassSpec:
    fields: tuple[FieldSpec, ...]

    # std
    init: bool = True
    repr: bool = True
    eq: bool = True
    order: bool = False
    unsafe_hash: bool = False
    frozen: bool = False
    match_args: bool = True
    kw_only: bool = False
    slots: bool = False
    weakref_slot: bool = False

    # ext
    no_gc: bool = False
    unboxed: bool | ta.Literal['auto'] | None = None
    cache_hash: bool = False
    soa: bool = False
    packed: bool = False
    gen_replace: bool = False
    repr_id: bool = False
    terse_repr: bool = False
    default_repr_fn: ReprFnSpec | None = None

    # derived
    fields_by_name: ta.Mapping[str, FieldSpec] = dc.field(init=False)
    field_indexes_by_name: ta.Mapping[str, int] = dc.field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, 'fields_by_name', {f.name: f for f in self.fields})
        object.__setattr__(self, 'field_indexes_by_name', {f.name: i for i, f in enumerate(self.fields)})
