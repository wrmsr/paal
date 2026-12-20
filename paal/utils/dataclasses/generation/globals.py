"""
Centralized runtime global helpers referenced by generated dataclass installers.

Core stdlib/dataclass helpers are registered here; extension packages (`soa`, future packed/dense containers) register
their own helpers via `register_fn_global` so all generated globals share `IDENT_PREFIX` with zero circular imports.
"""
import collections.abc as cabc
import dataclasses as dc
import reprlib
import types
import typing as ta

from ...cached import cached_nullary
from ...check import check
from ...pygen import GlobalRef
from .. import internals as dci
from ..names import IDENT_PREFIX
from ..names import STD_GENERATED_ATTR
from ..processing.registry import SealableRegistry


##


NO_RETURN_TYPE: ta.Any = object()

IfAttrPresent: ta.TypeAlias = ta.Literal['raise', 'skip', 'replace']


def _mark_generated_and_qualname(
        owner_qualname: str,
        name: str,
        obj: ta.Any,
        *,
        set_qualname: bool,
) -> None:
    if isinstance(obj, types.FunctionType):
        if set_qualname:
            obj.__qualname__ = f'{owner_qualname}.{obj.__name__}'
        setattr(obj, STD_GENERATED_ATTR, True)

    elif isinstance(obj, property):
        if obj.fget is not None:
            if set_qualname:
                obj.fget.__qualname__ = f'{owner_qualname}.{name}'
            setattr(obj.fget, STD_GENERATED_ATTR, True)
        if obj.fset is not None:
            if set_qualname:
                obj.fset.__qualname__ = f'{owner_qualname}.{name}'
            setattr(obj.fset, STD_GENERATED_ATTR, True)
        if obj.fdel is not None:
            if set_qualname:
                obj.fdel.__qualname__ = f'{owner_qualname}.{name}'
            setattr(obj.fdel, STD_GENERATED_ATTR, True)

    elif isinstance(obj, (classmethod, staticmethod)):
        fn = obj.__func__
        if isinstance(fn, types.FunctionType):
            if set_qualname:
                fn.__qualname__ = f'{owner_qualname}.{name}'
            setattr(fn, STD_GENERATED_ATTR, True)

    elif isinstance(obj, type):
        if set_qualname:
            obj.__qualname__ = f'{owner_qualname}.{name}'
        for mname, mval in obj.__dict__.items():
            if isinstance(mval, (types.FunctionType, property, classmethod, staticmethod)):
                _mark_generated_and_qualname(
                    obj.__qualname__,
                    mname,
                    mval,
                    set_qualname=set_qualname,
                )


def set_cls_attr(
        cls: type,
        name: str,
        value: ta.Any,
        if_present: IfAttrPresent = 'skip',
        *,
        overwrite_error_suffix: str | None = None,
        set_qualname: bool = False,
        annotation_fields: tuple[str, ...] | None = None,
        return_type: ta.Any = NO_RETURN_TYPE,
) -> None:
    if name in cls.__dict__:
        if if_present == 'skip':
            return
        if if_present == 'raise':
            msg = f'Cannot overwrite attribute {name} in class {cls.__name__}'
            if overwrite_error_suffix:
                msg = f'{msg} {overwrite_error_suffix}'
            raise TypeError(msg)
        if if_present != 'replace':
            raise ValueError(if_present)

    if isinstance(value, type):
        value.__module__ = cls.__module__

    _mark_generated_and_qualname(
        cls.__qualname__,
        name,
        value,
        set_qualname=set_qualname,
    )

    if annotation_fields is not None and isinstance(value, types.FunctionType):
        rt = dc.MISSING if return_type is NO_RETURN_TYPE else return_type
        value.__annotate__ = dci.make_annotate_function(cls, name, annotation_fields, rt)

    setattr(cls, name, value)


##


_FN_GLOBALS: SealableRegistry[GlobalRef, ta.Any] = SealableRegistry()


def register_fn_global(key: str, value: ta.Any) -> GlobalRef:
    check.non_empty_str(key)
    ref = GlobalRef(key=key, ident=f'{IDENT_PREFIX}{key}__')
    _FN_GLOBALS[ref] = value
    return ref


@cached_nullary
def all_fn_globals() -> ta.Mapping[GlobalRef, ta.Any]:
    return dict(_FN_GLOBALS.items())


@cached_nullary
def fn_global_values() -> ta.Mapping[str, ta.Any]:
    return {ref.ident: val for ref, val in all_fn_globals().items()}


##
# Core shared runtime globals (all derived from `IDENT_PREFIX`).

SET_CLS_ATTR_GLOBAL = register_fn_global('set_cls_attr', set_cls_attr)

TYPE_GLOBAL = register_fn_global('type', type)
INT_GLOBAL = register_fn_global('int', int)
BOOL_GLOBAL = register_fn_global('bool', bool)
SLICE_GLOBAL = register_fn_global('slice', slice)
PROPERTY_GLOBAL = register_fn_global('property', property)
TYPE_ERROR_GLOBAL = register_fn_global('TypeError', TypeError)
INDEX_ERROR_GLOBAL = register_fn_global('IndexError', IndexError)
VALUE_ERROR_GLOBAL = register_fn_global('ValueError', ValueError)

OBJECT_NEW_GLOBAL = register_fn_global('object_new', object.__new__)
OBJECT_SETATTR_GLOBAL = register_fn_global('object_setattr', object.__setattr__)

FROZEN_INSTANCE_ERROR_GLOBAL = register_fn_global('FrozenInstanceError', dc.FrozenInstanceError)
HAS_DEFAULT_FACTORY_GLOBAL = register_fn_global('HAS_DEFAULT_FACTORY', dci.HAS_DEFAULT_FACTORY)
MISSING_GLOBAL = register_fn_global('MISSING', dc.MISSING)


def short_repr(v: ta.Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, (cabc.Mapping, cabc.Set, cabc.Sequence)):
        return f'{v.__class__.__name__}<len={len(v)}>'
    return f'{v.__class__.__name__}(...)'


RECURSIVE_REPR_GLOBAL = register_fn_global('recursive_repr', reprlib.recursive_repr)
SHORT_REPR_GLOBAL = register_fn_global('short_repr', short_repr)
