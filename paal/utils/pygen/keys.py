"""
Conservative structural keying utilities supporting two explicit strategies:

1. `repr_key(value)`: fast literal-tuple `repr` key (zero cryptographic hashing on hot import paths; for dataclasses).
2. `sha256_key(value)`: fixed-width SHA-256 hex digest over normalized structural literals (for large decision trees /
   matchers).

Opaque runtime objects fail fast with `UncacheableKeyError` rather than silently disappearing from keys.
"""
import dataclasses as dc
import enum
import hashlib
import math
import typing as ta

from ..reflectlite import type_form_repr


##


class UncacheableKeyError(Exception):
    pass


LITERAL_VALUE_TYPES = (
    str,
    int,
    bool,
    type(None),
    bytes,
)

LITERAL_SEQUENCE_TYPES = (
    tuple,
    list,
)

_LITERAL_VALUE_TYPE_SET: frozenset[type] = frozenset(LITERAL_VALUE_TYPES)
_DC_FIELD_NAMES_CACHE: dict[type, tuple[str, ...]] = {}


def literal_key(value: ta.Any) -> ta.Any:
    tp = type(value)
    lit = _LITERAL_VALUE_TYPE_SET
    if tp in lit:
        return value

    if tp is tuple:
        for v in value:
            if type(v) not in lit:
                return tuple([x if type(x) in lit else literal_key(x) for x in value])
        return value

    if tp is list:
        return tuple([x if type(x) in lit else literal_key(x) for x in value])

    if tp is float:
        if math.isfinite(value):
            return ('float', value)
        raise UncacheableKeyError(value)

    if tp is frozenset:
        return ('frozenset', tuple(sorted([x if type(x) in lit else literal_key(x) for x in value])))

    if isinstance(value, enum.Enum):
        cls = type(value)
        return ('enum', cls.__module__, cls.__qualname__, value.name)

    if dc.is_dataclass(value) and not isinstance(value, type):
        fnames = _DC_FIELD_NAMES_CACHE.get(tp)
        if fnames is None:
            fnames = tuple(f.name for f in dc.fields(tp))
            _DC_FIELD_NAMES_CACHE[tp] = fnames
        return tuple([
            v if type(v := getattr(value, n)) in lit else literal_key(v)
            for n in fnames
        ])

    raise UncacheableKeyError(tp)


def repr_key(value: ta.Any) -> str:
    """Fast literal-tuple `repr` cache key (no cryptographic hashing)."""

    return repr(literal_key(value))


def sha256_key(value: ta.Any) -> str:
    """Fixed-width SHA-256 structural cache key."""

    return hashlib.sha256(repr(literal_key(value)).encode('utf-8')).hexdigest()


##


def schema_stamp(ty: type) -> tuple[ta.Any, ...]:
    """Structural schema stamp for a dataclass type and any nested dataclass definitions."""

    return (
        f'{ty.__module__}.{ty.__qualname__}',
        tuple(
            (f.name, type_form_repr(f.type))
            for f in dc.fields(ty)
        ),
        tuple(
            schema_stamp(v)
            for v in vars(ty).values()
            if isinstance(v, type) and dc.is_dataclass(v)
        ),
    )


def implementation_key(*parts: ta.Any) -> str:
    """Compute a SHA-256 stamp over generator/compiler versions and schemas."""

    return hashlib.sha256(repr(parts).encode('utf-8')).hexdigest()
