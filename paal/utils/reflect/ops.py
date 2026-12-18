# ruff: noqa: SLF001
from .errors import ReflectionTypeError
from .globals import or_global_mirror
from .mirror import Mirror
from .symbols import TypeInfo
from .typeops import make_union
from .types import NoneType
from .types import Type
from .types import UnionType


##


def typeof(obj: object, *, mirror: Mirror | None = None) -> Type:
    try:
        cls = obj.__orig_class__  # type: ignore[attr-defined]
    except AttributeError:
        cls = type(obj)
    return or_global_mirror(mirror).reflect_type(cls)


##


def get_runtime_object_or_none(robj: Type | TypeInfo) -> object | None:
    if not isinstance(robj, (Type, TypeInfo)):
        raise TypeError(f'Expected TypeInfo or Type, got {type(robj).__name__}')
    return robj.runtime_object


def get_runtime_object(robj: Type | TypeInfo) -> object:
    ty = get_runtime_object_or_none(robj)
    if ty is None:
        raise ReflectionTypeError(f'No runtime object available for {robj!r}')
    return ty


def get_runtime_type_or_none(robj: Type | TypeInfo) -> type | None:
    obj = get_runtime_object_or_none(robj)
    return obj if isinstance(obj, type) else None


def get_runtime_type(robj: Type | TypeInfo) -> type:
    ty = get_runtime_type_or_none(robj)
    if ty is None:
        raise ReflectionTypeError(f'No runtime type available for {robj!r}')
    return ty


##


def _is_optional(rty: UnionType) -> bool:
    return any(isinstance(item, NoneType) for item in rty._items)


def is_optional(rty: Type) -> bool:
    return isinstance(rty, UnionType) and _is_optional(rty)


def strip_optional(rty: Type) -> Type:
    if not isinstance(rty, UnionType) or not _is_optional(rty):
        return rty

    items = [item for item in rty._items if not isinstance(item, NoneType)]
    if len(items) == 1:
        return items[0]
    return make_union(items)
