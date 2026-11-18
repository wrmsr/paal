"""
The package's own versions of a few standard library functions the compiler calls all the time.

Each of the originals is a Python function of the standard library: slow where the compiler leans on it (a dict
keyed by enum members called `Enum.__hash__`, a Python function, at every lookup - a hundred thousand times in a
handful of compiles), and resolving its builtins in the module the program shares, which the compile threads' code
must not (paal.isolation; `paal.tools.surface` finds the ones still called).
"""
import dataclasses as dc
import enum
import typing as ta


T = ta.TypeVar('T')


##


class Enum(enum.Enum):
    """
    `enum.Enum`, hashed as any object is: by identity, in C. (`enum`'s own `__hash__` hashes the member's name, from
    Python; members are singletons compared by identity, so the hash of the object is as good.)
    """

    __hash__ = object.__hash__


##


class _Fields(ta.NamedTuple):
    init: tuple[str, ...]  # the fields `__init__` takes
    no_init: frozenset[str]  # the fields it does not (init=False)
    all: tuple[str, ...]  # both, in order


_FIELDS: dict[type, _Fields] = {}


def _fields_of(cls: type) -> _Fields:
    try:
        return _FIELDS[cls]
    except KeyError:
        pass
    init: list[str] = []
    no_init: list[str] = []
    names: list[str] = []
    for f in cls.__dataclass_fields__.values():  # type: ignore[attr-defined]
        kind = f._field_type  # noqa: SLF001
        if kind is dc._FIELD_CLASSVAR:  # type: ignore[attr-defined]  # noqa: SLF001
            continue
        if kind is dc._FIELD_INITVAR:  # type: ignore[attr-defined]  # noqa: SLF001
            raise TypeError(f'{cls.__qualname__} has an InitVar: not a record `replace` can copy')
        names.append(f.name)
        (init if f.init else no_init).append(f.name)
    out = _FIELDS[cls] = _Fields(tuple(init), frozenset(no_init), tuple(names))
    return out


def field_names(cls: type) -> tuple[str, ...]:
    """The names of a dataclass's fields, in order (`dataclasses.fields`, less the Field objects)."""

    return _fields_of(cls).all


def replace(obj: T, /, **changes: ta.Any) -> T:
    """`dataclasses.replace`: a new object of the same class, the named fields changed."""

    cls = type(obj)
    fields = _fields_of(cls)
    if fields.no_init:
        for name in changes:
            if name in fields.no_init:
                raise TypeError(f'field {name} is declared with init=False, it cannot be specified with replace()')
    for name in fields.init:
        if name not in changes:
            changes[name] = getattr(obj, name)
    return cls(**changes)
