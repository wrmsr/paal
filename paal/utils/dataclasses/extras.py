import dataclasses as dc
import typing as ta


if ta.TYPE_CHECKING:
    from .structs import UnboxedType


T = ta.TypeVar('T')


##


@dc.dataclass(frozen=True, kw_only=True)
class ExtraClassOptions:
    no_gc: bool | None = None
    unboxed: bool | ta.Literal['auto'] | None = None  # noqa
    arena: bool | None = None


@dc.dataclass(frozen=True, kw_only=True)
class ExtraFieldOptions:
    unboxed: UnboxedType | ta.Literal[False] | None = None


##


_EXTRAS_ATTR = '__paal__'

_EXTRAS_CLASS_KEYS = frozenset(f.name for f in dc.fields(ExtraClassOptions))
_EXTRAS_FIELD_KEYS = frozenset(f.name for f in dc.fields(ExtraFieldOptions))


def get_extra_class_options(cls: type) -> ExtraClassOptions:
    raw = cls.__dict__.get(_EXTRAS_ATTR)
    if raw is None:
        return ExtraClassOptions()
    if not isinstance(raw, ta.Mapping):
        raise TypeError(f'{cls.__name__}: {_EXTRAS_ATTR} must be a mapping')

    unknown = set(raw) - _EXTRAS_CLASS_KEYS
    if unknown:
        raise TypeError(f'{cls.__name__}: unknown {_EXTRAS_ATTR} class option(s): {sorted(unknown)}')

    no_gc = raw.get('no_gc')
    if no_gc is not None and type(no_gc) is not bool:
        raise TypeError(f'{cls.__name__}: {_EXTRAS_ATTR}["no_gc"] must be a bool, got {no_gc!r}')

    unboxed = raw.get('unboxed')
    if unboxed is not None and type(unboxed) is not bool and unboxed != 'auto':
        raise TypeError(f'{cls.__name__}: {_EXTRAS_ATTR}["unboxed"] must be bool or "auto", got {unboxed!r}')

    arena = raw.get('arena', False)
    if type(arena) is not bool:
        raise TypeError(f'{cls.__name__}: {_EXTRAS_ATTR}["arena"] must be a bool, got {arena!r}')

    return ExtraClassOptions(
        no_gc=no_gc,
        unboxed=unboxed,
        arena=arena,
    )
