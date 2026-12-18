"""Lightweight decentralized class-decorator metadata storage."""
import typing as ta

from ... import check


T = ta.TypeVar('T')


##


ATTR_PREFIX = 'paal'


CLASS_METADATA_ATTR: ta.Final = f'__{ATTR_PREFIX}_marshal_metadata__'


def add_class_metadata(cls: type[T], item: object) -> type[T]:
    check.isinstance(cls, type)
    cur: tuple[object, ...] = cls.__dict__.get(CLASS_METADATA_ATTR, ())
    setattr(cls, CLASS_METADATA_ATTR, (*cur, item))
    return cls


def has_class_metadata(cls: type) -> bool:
    return CLASS_METADATA_ATTR in cls.__dict__


def get_class_metadata(
        cls: type,
        item_type: type[T],
        *,
        mro_merge: bool = False,
) -> tuple[T, ...]:
    if not mro_merge:
        raw: tuple[object, ...] = cls.__dict__.get(CLASS_METADATA_ATTR, ())
        if not raw:
            return ()
        return tuple(x for x in raw if isinstance(x, item_type))

    out: list[T] = []
    for base in reversed(cls.__mro__):
        raw_base: tuple[object, ...] = base.__dict__.get(CLASS_METADATA_ATTR, ())
        for x in raw_base:
            if isinstance(x, item_type):
                out.append(x)
    return tuple(out)


def get_single_class_metadata(cls: type, item_type: type[T]) -> T | None:
    items = get_class_metadata(cls, item_type, mro_merge=False)
    if not items:
        return None
    return check.single(items)
