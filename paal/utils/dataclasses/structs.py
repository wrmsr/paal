# ruff: noqa: SLF001 I001
"""
Options involving memory layout / allocation, *possibly* later intended for use outside of this codebase.

Because this may evolve to be used outside this codebase it's stored on class and fields as an untyped dict.
"""
import annotationlib
import builtins
import dataclasses as dc
import inspect
import itertools
import sys
import types
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _FIELDS,  # noqa

    _get_slots,  # noqa
    _dataclass_getstate,  # noqa
    _dataclass_setstate,  # noqa
    _update_func_cell_for__class__,  # noqa
)

from .. import check
from .fields_ import field_modifier


T = ta.TypeVar('T')


##


@dc.dataclass(frozen=True, kw_only=True)
class ClassStructOptions:
    no_gc: bool | None = None
    arena: bool | None = None
    unboxed: bool | ta.Literal['auto'] | None = None  # noqa


@dc.dataclass(frozen=True, kw_only=True)
class FieldStructOptions:
    unboxed: UnboxedType | ta.Literal[False] | None = None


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
            **({'no_gc': no_gc} if no_gc is not None else {}),
            **({'arena': arena} if arena is not None else {}),
            **({'unboxed': unboxed} if unboxed is not None else {}),
        })
        return cls

    return inner


def field_struct_options(
        *,
        unboxed: UnboxedType | ta.Literal[False] | None = None,  # noqa
) -> field_modifier:
    if unboxed is not None and unboxed is not False and unboxed not in UNBOXED_TYPES:
        raise ValueError(f'unknown unboxed type: {unboxed!r}')

    @field_modifier
    def inner(f: dc.Field) -> dc.Field:
        f.metadata = types.MappingProxyType({
            **f.metadata,
            _STRUCT_OPTIONS_ATTR: {
                **f.metadata.get(_STRUCT_OPTIONS_ATTR, {}),
                **({'unboxed': unboxed} if unboxed is not None else {}),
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
    if uty is not False and uty not in UNBOXED_TYPES:
        raise ValueError(f'unknown unboxed type: {uty!r}')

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


_CLASS_STRUCT_OPTIONS_KEYS = frozenset(f.name for f in dc.fields(ClassStructOptions))
_FIELD_STRUCT_OPTIONS_KEYS = frozenset(f.name for f in dc.fields(FieldStructOptions))


def get_class_struct_options(cls: type) -> ClassStructOptions:
    raw = cls.__dict__.get(_STRUCT_OPTIONS_ATTR)
    if raw is None:
        return ClassStructOptions()
    if not isinstance(raw, ta.Mapping):
        raise TypeError(f'{cls.__name__}: {_STRUCT_OPTIONS_ATTR} must be a mapping')

    unknown = set(raw) - _CLASS_STRUCT_OPTIONS_KEYS
    if unknown:
        raise TypeError(f'{cls.__name__}: unknown {_STRUCT_OPTIONS_ATTR} class option(s): {sorted(unknown)}')

    no_gc = raw.get('no_gc')
    if no_gc is not None and type(no_gc) is not bool:
        raise TypeError(f'{cls.__name__}: {_STRUCT_OPTIONS_ATTR}["no_gc"] must be a bool, got {no_gc!r}')

    unboxed = raw.get('unboxed')
    if unboxed is not None and type(unboxed) is not bool and unboxed != 'auto':
        raise TypeError(
            f'{cls.__name__}: {_STRUCT_OPTIONS_ATTR}["unboxed"] must be bool or "auto", got {unboxed!r}',
        )

    arena = raw.get('arena', False)
    if type(arena) is not bool:
        raise TypeError(f'{cls.__name__}: {_STRUCT_OPTIONS_ATTR}["arena"] must be a bool, got {arena!r}')

    return ClassStructOptions(
        no_gc=no_gc,
        unboxed=unboxed,
        arena=arena,
    )


def get_field_struct_options(cls: type, f: dc.Field) -> FieldStructOptions:
    raw = f.metadata.get(_STRUCT_OPTIONS_ATTR)
    if raw is None:
        return FieldStructOptions()
    if not isinstance(raw, ta.Mapping):
        raise TypeError(f'{cls.__name__}.{f.name}: metadata[{_STRUCT_OPTIONS_ATTR!r}] must be a mapping')

    unknown = set(raw) - _FIELD_STRUCT_OPTIONS_KEYS
    if unknown:
        raise TypeError(
            f'{cls.__name__}.{f.name}: unknown {_STRUCT_OPTIONS_ATTR} field option(s): {sorted(unknown)}',
        )

    unboxed = raw.get('unboxed')
    if unboxed is not None and unboxed is not False and not (isinstance(unboxed, str) and unboxed in UNBOXED_TYPES):
        raise TypeError(f'{cls.__name__}.{f.name}: invalid unboxed field type {unboxed!r}')

    return FieldStructOptions(
        unboxed=unboxed,  # type: ignore
    )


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


def _plan_paal_struct(
        cls: type,
        defined_fields: ta.Mapping[str, dc.Field],
        *,
        no_gc: bool,
        unboxed: bool | ta.Literal['auto'] | None,
) -> tuple[tuple[str, ...], tuple[tuple[str, str], ...]] | None:
    field_names = tuple(f.name for f in dc.fields(cls))
    inherited_slots = set(
        itertools.chain.from_iterable(map(_get_slots, cls.__mro__[1:-1])),
    )
    own_names = tuple(n for n in field_names if n not in inherited_slots)

    own_specs: list[tuple[str, str]] = []
    has_unboxed = False
    for name in own_names:
        f = defined_fields[name]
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
    packed_specs = tuple(sorted(own_specs, key=lambda kv: _MEMBER_ALIGNS[kv[1]], reverse=True))
    return (own_names, packed_specs)


def _make_struct_class(
        cls: type,
        is_frozen: bool,
        weakref_slot: bool,
        plan: tuple[tuple[str, ...], tuple[tuple[str, str], ...]],
        *,
        no_gc: bool = False,  # noqa
        arena: bool = False,  # noqa
) -> type:
    from ... import _rt  # noqa: PLC0415

    if '__slots__' in cls.__dict__:
        raise TypeError(f'{cls.__name__} already specifies __slots__')

    own_names, packed_specs = plan
    inherited_slots = set(
        itertools.chain.from_iterable(map(_get_slots, cls.__mro__[1:-1])),
    )
    add_weakref = weakref_slot and '__weakref__' not in inherited_slots

    cls_dict = dict(cls.__dict__)
    for field_name in tuple(f.name for f in dc.fields(cls)):
        cls_dict.pop(field_name, None)
    cls_dict.pop('__dict__', None)
    cls_dict.pop('__weakref__', None)
    cls_dict.pop('__slots__', None)

    module = cls_dict.pop('__module__', None)
    qualname = cls.__qualname__
    spec_name = f'{module}.{cls.__name__}' if isinstance(module, str) and module else cls.__name__

    newcls = _rt.make_struct_type(
        spec_name,
        cls.__bases__,
        type(cls),
        packed_specs,
        no_gc=no_gc,
        weakref=add_weakref,
    )

    if module is not None:
        newcls.__module__ = module
    if qualname is not None:
        newcls.__qualname__ = qualname

    setattr(newcls, '__slots__', (*own_names, *(('__weakref__',) if add_weakref else ())))

    for k, v in cls_dict.items():
        setattr(newcls, k, v)
        if k != '__doc__' and (set_name := getattr(type(v), '__set_name__', None)) is not None:
            set_name(v, newcls, k)

    if is_frozen:
        if '__getstate__' not in cls_dict:
            setattr(newcls, '__getstate__', _dataclass_getstate)
        if '__setstate__' not in cls_dict:
            setattr(newcls, '__setstate__', _dataclass_setstate)

    for member in newcls.__dict__.values():
        if isinstance(member, (classmethod, staticmethod)):
            member = member.__func__
        if not isinstance(member, type) and hasattr(member, '__wrapped__'):
            member = inspect.unwrap(member)
        if isinstance(member, types.FunctionType):
            if _update_func_cell_for__class__(member, cls, newcls):
                break
        elif isinstance(member, property):
            if (
                    _update_func_cell_for__class__(member.fget, cls, newcls) or
                    _update_func_cell_for__class__(member.fset, cls, newcls) or
                    _update_func_cell_for__class__(member.fdel, cls, newcls)
            ):
                break

    newcls_ann = annotationlib.get_annotations(newcls, format=annotationlib.Format.FORWARDREF)
    for f in getattr(newcls, _FIELDS).values():
        try:
            ann = newcls_ann[f.name]
        except KeyError:
            pass
        else:
            f.type = ann

    init = getattr(newcls, '__init__', None)
    if (init_annotate := getattr(init, '__annotate__', None)) is not None:
        if getattr(init_annotate, '__generated_by_dataclasses__', False):
            _update_func_cell_for__class__(init_annotate, cls, newcls)

    return newcls
