import typing as ta

from ..cached import locked_cached_nullary
from .mirror import Mirror
from .mirror import MirrorImpl
from .symbols import TypeInfo
from .types import Type


##


@locked_cached_nullary
def global_mirror() -> Mirror:
    return MirrorImpl()


def or_global_mirror(mirror: Mirror | None) -> Mirror:
    return mirror if mirror is not None else global_mirror()


##


def get_type_info(obj: type | str | ta.NewType, *, mirror: Mirror | None = None) -> TypeInfo:
    return or_global_mirror(mirror).get_type_info(obj)


def can_reflect_type(obj: object, *, mirror: Mirror | None = None) -> bool:
    return or_global_mirror(mirror).can_reflect_type(obj)


def reflect_type(obj: object, *, mirror: Mirror | None = None) -> Type:
    return or_global_mirror(mirror).reflect_type(obj)
