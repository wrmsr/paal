import typing as ta


if ta.TYPE_CHECKING:
    from .structs import UnboxedType


T = ta.TypeVar('T')


##


_EXTRAS_ATTR = '__paal__'

_EXTRAS_CLASS_KEYS = frozenset({
    'no_gc',
    'unboxed',
})

_EXTRAS_FIELD_KEYS = frozenset({
    'unboxed',
})


class ExtraClassOptions(ta.TypedDict, total=False):
    no_gc: bool
    unboxed: bool | ta.Literal['auto']


class ExtraFieldOptions(ta.TypedDict, total=False):
    unboxed: UnboxedType | ta.Literal[False]
