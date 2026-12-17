"""
Centralized runtime global helpers referenced by generated dataclass installers.

Core stdlib/dataclass helpers are registered here; extension packages (`soa`, future packed/dense containers) register
their own helpers via `register_fn_global` so all generated globals share `IDENT_PREFIX` with zero circular imports.
"""
import dataclasses as dc
import reprlib
import types
import typing as ta

from ...cached import cached_nullary
from ...check import check
from ...pygen import GlobalRef
from ...pygen import clone_attr_code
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
        clone: bool,
) -> None:
    if isinstance(obj, types.FunctionType):
        if clone:
            clone_attr_code(obj)
        if set_qualname:
            obj.__qualname__ = f'{owner_qualname}.{obj.__name__}'
        setattr(obj, STD_GENERATED_ATTR, True)

    elif isinstance(obj, property):
        if clone:
            clone_attr_code(obj)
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
        if clone:
            clone_attr_code(obj)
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
                    clone=clone,
                )


def _set_cls_attr_impl(
        cls: type,
        name: str,
        value: ta.Any,
        if_present: IfAttrPresent = 'skip',
        *,
        overwrite_error_suffix: str | None = None,
        set_qualname: bool = False,
        annotation_fields: tuple[str, ...] | None = None,
        return_type: ta.Any = NO_RETURN_TYPE,
        clone: bool = False,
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
        clone=clone,
    )

    if annotation_fields is not None and isinstance(value, types.FunctionType):
        rt = dc.MISSING if return_type is NO_RETURN_TYPE else return_type
        value.__annotate__ = dci.make_annotate_function(cls, name, annotation_fields, rt)

    setattr(cls, name, value)


def set_cls_attr_jit(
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
    _set_cls_attr_impl(
        cls,
        name,
        value,
        if_present,
        overwrite_error_suffix=overwrite_error_suffix,
        set_qualname=set_qualname,
        annotation_fields=annotation_fields,
        return_type=return_type,
        clone=False,
    )


def set_cls_attr_aot(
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
    _set_cls_attr_impl(
        cls,
        name,
        value,
        if_present,
        overwrite_error_suffix=overwrite_error_suffix,
        set_qualname=set_qualname,
        annotation_fields=annotation_fields,
        return_type=return_type,
        clone=True,
    )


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
def _fn_global_values_jit() -> ta.Mapping[str, ta.Any]:
    out = {ref.ident: val for ref, val in all_fn_globals().items()}
    out[SET_CLS_ATTR_GLOBAL.ident] = set_cls_attr_jit
    return out


@cached_nullary
def _fn_global_values_aot() -> ta.Mapping[str, ta.Any]:
    out = {ref.ident: val for ref, val in all_fn_globals().items()}
    out[SET_CLS_ATTR_GLOBAL.ident] = set_cls_attr_aot
    return out


def fn_global_values(*, clone_code: bool = False) -> ta.Mapping[str, ta.Any]:
    return _fn_global_values_aot() if clone_code else _fn_global_values_jit()


##
# Core shared runtime globals (all derived from `IDENT_PREFIX`).

SET_CLS_ATTR_GLOBAL = register_fn_global('set_cls_attr', set_cls_attr_jit)

TYPE_GLOBAL = register_fn_global('type', type)
INT_GLOBAL = register_fn_global('int', int)
BOOL_GLOBAL = register_fn_global('bool', bool)
SLICE_GLOBAL = register_fn_global('slice', slice)
PROPERTY_GLOBAL = register_fn_global('property', property)
TYPE_ERROR_GLOBAL = register_fn_global('TypeError', TypeError)
INDEX_ERROR_GLOBAL = register_fn_global('IndexError', IndexError)

OBJECT_NEW_GLOBAL = register_fn_global('object_new', object.__new__)
OBJECT_SETATTR_GLOBAL = register_fn_global('object_setattr', object.__setattr__)

FROZEN_INSTANCE_ERROR_GLOBAL = register_fn_global('FrozenInstanceError', dc.FrozenInstanceError)
HAS_DEFAULT_FACTORY_GLOBAL = register_fn_global('HAS_DEFAULT_FACTORY', dci.HAS_DEFAULT_FACTORY)
MISSING_GLOBAL = register_fn_global('MISSING', dc.MISSING)

RECURSIVE_REPR_GLOBAL = register_fn_global('recursive_repr', reprlib.recursive_repr)
