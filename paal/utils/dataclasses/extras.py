import typing as ta


if ta.TYPE_CHECKING:
    from .structs import UnboxedType


T = ta.TypeVar('T')


##


class ExtraClassOptions(ta.NamedTuple):
    no_gc: bool | None
    unboxed: bool | ta.Literal['auto'] | None


class ExtraClassOptionsDict(ta.TypedDict, total=False):
    no_gc: bool
    unboxed: bool | ta.Literal['auto']


#


class ExtraFieldOptions(ta.NamedTuple):
    unboxed: UnboxedType | ta.Literal[False] | None


class ExtraFieldOptionsDict(ta.TypedDict, total=False):
    unboxed: UnboxedType | ta.Literal[False]


##


_EXTRAS_ATTR = '__paal__'

_EXTRAS_CLASS_KEYS = frozenset({
    'no_gc',
    'unboxed',
})

_EXTRAS_FIELD_KEYS = frozenset({
    'unboxed',
})


def extra_class_options(cls: type) -> ExtraClassOptions:
    raw = cls.__dict__.get(_EXTRAS_ATTR)
    if raw is None:
        return ExtraClassOptions(False, None)
    if not isinstance(raw, ta.Mapping):
        raise TypeError(f'{cls.__name__}: {_EXTRAS_ATTR} must be a mapping')

    unknown = set(raw) - _EXTRAS_CLASS_KEYS
    if unknown:
        raise TypeError(f'{cls.__name__}: unknown {_EXTRAS_ATTR} class option(s): {sorted(unknown)}')

    opt_no_gc = raw.get('no_gc')
    if opt_no_gc is not None and type(opt_no_gc) is not bool:
        raise TypeError(f'{cls.__name__}: {_EXTRAS_ATTR}["no_gc"] must be a bool, got {opt_no_gc!r}')

    opt_unboxed = raw.get('unboxed')
    if opt_unboxed is not None and type(opt_unboxed) is not bool and opt_unboxed != 'auto':
        raise TypeError(
            f'{cls.__name__}: {_EXTRAS_ATTR}["unboxed"] must be bool or "auto", got {opt_unboxed!r}',
        )

    return ExtraClassOptions(
        opt_no_gc,
        opt_unboxed,
    )
