# ruff: noqa: SLF001 I001
"""
Options involving memory layout / allocation, *possibly* later intended for use outside of this codebase.

Because this may evolve to be used outside this codebase it's stored on class and fields as an untyped dict.
"""
import builtins
import dataclasses as dc
import sys
import types
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _get_slots,  # noqa
)

from .. import check
from .fields_ import field_modifier
from .slots import _pre_add_slots
from .slots import _post_add_slots
from .slots import _get_inherited_slots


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


_STRUCT_OPTIONS_ATTR = '__paal_struct__'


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


#


def no_gc(v: bool = True) -> ta.Callable[[T], T]:
    def inner(cls):
        check.isinstance(cls, type)
        setattr(cls, _STRUCT_OPTIONS_ATTR, {
            **cls.__dict__.get(_STRUCT_OPTIONS_ATTR, {}),
            'no_gc': v,
        })
        return cls
    return inner


def arena(v: bool = True) -> ta.Callable[[T], T]:
    def inner(cls):
        check.isinstance(cls, type)
        setattr(cls, _STRUCT_OPTIONS_ATTR, {
            **cls.__dict__.get(_STRUCT_OPTIONS_ATTR, {}),
            'arena': v,
        })
        return cls
    return inner


def unboxed(v: bool | ta.Literal['auto'] = True) -> ta.Callable[[T], T]:
    def inner(cls):
        check.isinstance(cls, type)
        setattr(cls, _STRUCT_OPTIONS_ATTR, {
            **cls.__dict__.get(_STRUCT_OPTIONS_ATTR, {}),
            'unboxed': v,
        })
        return cls
    return inner


def unboxed_as(uty: UnboxedType | ta.Literal[False]) -> field_modifier:
    @field_modifier
    def inner(f: dc.Field) -> dc.Field:
        f.metadata = types.MappingProxyType({
            **f.metadata,
            _STRUCT_OPTIONS_ATTR: {
                **f.metadata.get(_STRUCT_OPTIONS_ATTR, {}),
                'unboxed': uty,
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
    raw = f.metadata.get(_STRUCT_OPTIONS_ATTR)
    if raw is None:
        return FieldStructOptions()
    if not isinstance(raw, ta.Mapping):
        raise TypeError(f'{cls.__name__}.{f.name}: metadata[{_STRUCT_OPTIONS_ATTR!r}] must be a mapping')
    return FieldStructOptions(**raw)


##


UnboxedType: ta.TypeAlias = ta.Literal[
    'bool',
    'i8',
    'u8',
    'i16',
    'u16',
    'i32',
    'u32',
    'i64',
    'u64',
    'f32',
    'f64',
]

UNBOXED_TYPES: frozenset[str] = frozenset({
    'bool',
    'i8',
    'u8',
    'i16',
    'u16',
    'i32',
    'u32',
    'i64',
    'u64',
    'f32',
    'f64',
})

_MEMBER_ALIGNS: ta.Mapping[str, int] = {
    'bool': 1,
    'i8': 1,
    'u8': 1,
    'i16': 2,
    'u16': 2,
    'i32': 4,
    'u32': 4,
    'i64': 8,
    'u64': 8,
    'f32': 4,
    'f64': 8,
    'obj': 8,
}

_AUTO_UNBOXED_BY_NAME: ta.Mapping[str, UnboxedType] = {
    'bool': 'bool',
    'int': 'i64',
    'float': 'f64',
}


def _infer_auto_unboxed(cls: type, f: dc.Field) -> str:
    ann = f.type
    if ann is bool:
        return 'bool'
    if ann is int:
        return 'i64'
    if ann is float:
        return 'f64'
    if isinstance(ann, str):
        s = ann.strip()
        if (inferred := _AUTO_UNBOXED_BY_NAME.get(s)) is not None:
            mod = sys.modules.get(cls.__module__)
            if mod is None or s not in mod.__dict__ or mod.__dict__[s] is getattr(builtins, s):
                return inferred
    return 'obj'


##


@dc.dataclass(frozen=True, kw_only=True)
class _StructPlan:
    own_names: ta.Sequence[str]
    packed_specs: ta.Sequence[tuple[str, str]]


def _plan_struct(
        cls: type,
        defined_fields: ta.Sequence[dc.Field],
        *,
        no_gc: bool,
        unboxed: bool | ta.Literal['auto'] | None,
) -> _StructPlan | None:
    fields_dict = {f.name: f for f in defined_fields}
    field_names = tuple(fields_dict)

    inherited_slots = _get_inherited_slots(cls)

    own_names = tuple(n for n in field_names if n not in inherited_slots)

    own_specs: list[tuple[str, str]] = []
    has_unboxed = False
    for name in own_names:
        f = fields_dict[name]
        f_opt = get_field_struct_options(cls, f)
        if unboxed is False or f_opt.unboxed is False:
            kind = 'obj'
        elif isinstance(f_opt.unboxed, str):
            kind = f_opt.unboxed
        elif unboxed == 'auto':
            kind = _infer_auto_unboxed(cls, f)
        else:
            kind = 'obj'
        if kind != 'obj':
            has_unboxed = True
        own_specs.append((name, kind))

    if not no_gc and not has_unboxed:
        return None

    # Pack fields stably by descending natural alignment (8 -> 4 -> 2 -> 1) to eliminate padding waste while keeping
    # layout 100% deterministic across processes for Vault reload.
    packed_specs = tuple(sorted(
        own_specs,
        key=lambda kv: _MEMBER_ALIGNS[kv[1]],
        reverse=True,
    ))

    return _StructPlan(
        own_names=own_names,
        packed_specs=packed_specs,
    )


def _make_struct_class(
        cls: type,
        slot_fields: ta.Sequence[dc.Field],
        plan: _StructPlan,
        *,
        is_frozen: bool,
        weakref_slot: bool,
        no_gc: bool = False,  # noqa
        arena: bool = False,  # noqa
        cache_hash: bool = False,
) -> type:
    (
        cls_dict,
        inherited_slots,
    ) = _pre_add_slots(
        cls,
        slot_fields,
    )

    if cache_hash:
        cls_dict.pop('__hash__', None)

    #

    from ... import _rt  # noqa: PLC0415

    add_weakref = weakref_slot and '__weakref__' not in inherited_slots

    module = cls_dict.pop('__module__', None)
    spec_name = f'{module}.{cls.__name__}' if isinstance(module, str) and module else cls.__name__

    newcls = _rt.make_struct_type(
        spec_name,
        cls.__bases__,
        type(cls),
        plan.packed_specs,
        no_gc=no_gc,
        weakref=add_weakref,
        arena=arena,
        cache_hash=cache_hash,
    )

    if module is not None:
        newcls.__module__ = module  # noqa

    setattr(newcls, '__slots__', (*plan.own_names, *(('__weakref__',) if add_weakref else ())))

    for k, v in cls_dict.items():
        setattr(newcls, k, v)
        if k != '__doc__' and (set_name := getattr(type(v), '__set_name__', None)) is not None:
            set_name(v, newcls, k)  # noqa

    #

    _post_add_slots(
        cls,
        cls_dict,
        newcls,
        is_frozen=is_frozen,
    )

    return newcls
