"""
Lightweight stdlib-only manifest value serialization/instantiation with lazy fallback to an isolated
`paal.utils.marshal` runtime for rich types (`Enum`, `UUID`, `datetime`, custom `@set_marshal_via`, etc.).

Keeping common manifests (`str`, `int`, `float`, `bool`, `None`, `tuple`, `list`, `set`, `frozenset`, `dict`,
`Optional`, nested dataclasses) on this fast path avoids eagerly importing `paal.utils.marshal` or `paal.utils.reflect`
at process boot or inside marshal polymorphism resolution.
"""
import collections.abc as cabc
import dataclasses as dc
import threading
import types
import typing as ta

lazy from .. import marshal as _msh


T = ta.TypeVar('T')

_MARSHAL_META_ATTR: ta.Final[str] = '__paal_marshal_metadata__'
_MARSHAL_FIELD_META_KEY: ta.Final[str] = 'paal_marshal_field_options'


##


class _FallbackToMarshalError(Exception):
    pass


_MARSHALING_LOCK = threading.Lock()
_MARSHALING: ta.Any = None


def _get_isolated_marshaling() -> ta.Any:
    global _MARSHALING
    if (m := _MARSHALING) is not None:
        return m
    with _MARSHALING_LOCK:
        if (m := _MARSHALING) is None:
            m = _MARSHALING = _msh.new_marshaling()
        return m


def _has_marshal_metadata(cls: type) -> bool:
    if hasattr(cls, _MARSHAL_META_ATTR):
        return True
    return any(_MARSHAL_FIELD_META_KEY in f.metadata for f in dc.fields(cls))


def _unwrap_optional(ann: ta.Any) -> tuple[bool, ta.Any]:
    origin = ta.get_origin(ann)
    if origin is types.UnionType or origin is ta.Union:
        args = ta.get_args(ann)
        non_none = [a for a in args if a is not type(None)]
        if len(non_none) == 1 and len(args) == 2:
            return (True, non_none[0])
    return (False, ann)


def _unmarshal_fast(val: ta.Any, ann: ta.Any) -> ta.Any:
    if ann is ta.Any:
        return val

    is_opt, inner = _unwrap_optional(ann)
    if is_opt:
        if val is None:
            return None
        return _unmarshal_fast(val, inner)

    if ann is type(None) or ann is None:
        if val is not None:
            raise TypeError(f'Expected None, got {val!r}')
        return None

    if ann is bool:
        if type(val) is not bool:
            raise TypeError(f'Expected bool, got {val!r}')
        return val

    if ann is int:
        if type(val) is not int:
            raise TypeError(f'Expected int, got {val!r}')
        return val

    if ann is float:
        if type(val) is bool or not isinstance(val, (int, float)):
            raise TypeError(f'Expected float, got {val!r}')
        return float(val)

    if ann is str:
        if type(val) is not str:
            raise TypeError(f'Expected str, got {val!r}')
        return val

    origin = ta.get_origin(ann)
    args = ta.get_args(ann)

    if origin is tuple:
        if not isinstance(val, (list, tuple)):
            raise TypeError(f'Expected sequence for {ann!r}, got {val!r}')
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_unmarshal_fast(x, args[0]) for x in val)
        if len(args) == 1 and args[0] == ():
            if val:
                raise ValueError(f'Expected empty sequence for {ann!r}, got {val!r}')
            return ()
        if len(args) == len(val):
            return tuple(_unmarshal_fast(x, a) for x, a in zip(val, args, strict=True))
        raise ValueError(f'Expected {len(args)} elements for {ann!r}, got {len(val)}')

    if origin in (list, cabc.Sequence):
        if not isinstance(val, (list, tuple)):
            raise TypeError(f'Expected sequence for {ann!r}, got {val!r}')
        elem_ann = args[0] if args else ta.Any
        seq = [_unmarshal_fast(x, elem_ann) for x in val]
        return tuple(seq) if origin is cabc.Sequence else seq

    if origin in (frozenset, set, cabc.Set):
        if not isinstance(val, (list, tuple, set, frozenset)):
            raise TypeError(f'Expected set-like sequence for {ann!r}, got {val!r}')
        elem_ann = args[0] if args else ta.Any
        items = [_unmarshal_fast(x, elem_ann) for x in val]
        return set(items) if origin is set else frozenset(items)

    if origin in (dict, cabc.Mapping):
        if not isinstance(val, cabc.Mapping):
            raise TypeError(f'Expected mapping for {ann!r}, got {val!r}')
        k_ann = args[0] if len(args) >= 1 else ta.Any
        v_ann = args[1] if len(args) >= 2 else ta.Any
        return {_unmarshal_fast(k, k_ann): _unmarshal_fast(v, v_ann) for k, v in val.items()}

    if isinstance(ann, type) and dc.is_dataclass(ann):
        return _unmarshal_dataclass_fast(val, ann)

    raise _FallbackToMarshalError(ann)


def _unmarshal_dataclass_fast(val: ta.Any, cls: type[T]) -> T:
    if not isinstance(val, cabc.Mapping):
        raise TypeError(f'Expected mapping for {cls!r}, got {val!r}')
    if _has_marshal_metadata(cls):
        raise _FallbackToMarshalError(cls)

    try:
        hints = ta.get_type_hints(cls)
    except Exception as e:  # noqa: BLE001
        raise _FallbackToMarshalError(cls) from e

    fields = dc.fields(ta.cast(ta.Any, cls))
    field_names = {f.name for f in fields if f.init}
    unknown = set(val.keys()) - field_names
    if unknown:
        raise KeyError(f'Unknown fields for {cls.__qualname__}: {sorted(unknown)!r}')

    kw: dict[str, ta.Any] = {}
    for f in fields:
        if not f.init:
            continue
        if f.name in val:
            f_ann = hints.get(f.name, ta.Any)
            kw[f.name] = _unmarshal_fast(val[f.name], f_ann)
        elif f.default is dc.MISSING and f.default_factory is dc.MISSING:
            raise KeyError(f'Missing required field {f.name!r} for {cls.__qualname__}')

    return cls(**kw)


def _marshal_fast(val: ta.Any, ann: ta.Any) -> ta.Any:
    if val is None:
        return None

    if ann is ta.Any:
        if type(val) in (bool, int, float, str):
            return val
        if isinstance(val, (list, tuple)):
            return [_marshal_fast(x, ta.Any) for x in val]
        if isinstance(val, cabc.Mapping):
            return {k: _marshal_fast(v, ta.Any) for k, v in val.items()}
        raise _FallbackToMarshalError(type(val))

    is_opt, inner = _unwrap_optional(ann)
    if is_opt:
        return _marshal_fast(val, inner)

    if ann in (bool, int, float, str):
        if ann is float and type(val) is int:
            return float(val)
        if type(val) is not ann:
            raise TypeError(f'Expected {ann!r}, got {val!r}')
        return val

    origin = ta.get_origin(ann)
    args = ta.get_args(ann)

    if origin is tuple:
        if not isinstance(val, tuple):
            raise TypeError(f'Expected tuple, got {val!r}')
        if len(args) == 2 and args[1] is Ellipsis:
            return [_marshal_fast(x, args[0]) for x in val]
        if len(args) == 1 and args[0] == ():
            return []
        return [_marshal_fast(x, a) for x, a in zip(val, args, strict=True)]

    if origin in (list, cabc.Sequence):
        if isinstance(val, str) or not isinstance(val, cabc.Sequence):
            raise TypeError(f'Expected sequence, got {val!r}')
        elem_ann = args[0] if args else ta.Any
        return [_marshal_fast(x, elem_ann) for x in val]

    if origin in (frozenset, set, cabc.Set):
        if not isinstance(val, (set, frozenset)):
            raise TypeError(f'Expected set/frozenset, got {val!r}')
        elem_ann = args[0] if args else ta.Any
        items = [_marshal_fast(x, elem_ann) for x in val]
        try:
            items.sort()
        except TypeError:
            pass
        return items

    if origin in (dict, cabc.Mapping):
        if not isinstance(val, cabc.Mapping):
            raise TypeError(f'Expected mapping, got {val!r}')
        k_ann = args[0] if len(args) >= 1 else ta.Any
        v_ann = args[1] if len(args) >= 2 else ta.Any
        return {_marshal_fast(k, k_ann): _marshal_fast(v, v_ann) for k, v in val.items()}

    if isinstance(ann, type) and dc.is_dataclass(ann):
        return _marshal_dataclass_fast(val, ann)

    raise _FallbackToMarshalError(ann)


def _marshal_dataclass_fast(obj: ta.Any, cls: type) -> dict[str, ta.Any]:
    if type(obj) is not cls:
        raise TypeError(f'Expected {cls!r}, got {obj!r}')
    if _has_marshal_metadata(cls):
        raise _FallbackToMarshalError(cls)

    try:
        hints = ta.get_type_hints(cls)
    except Exception as e:  # noqa: BLE001
        raise _FallbackToMarshalError(cls) from e

    out: dict[str, ta.Any] = {}
    for f in dc.fields(cls):
        if not f.init:
            continue
        f_ann = hints.get(f.name, ta.Any)
        out[f.name] = _marshal_fast(getattr(obj, f.name), f_ann)
    return out


##


def instantiate_manifest_value(cls: type[T], raw: ta.Mapping[str, ta.Any]) -> T:
    """Instantiate a manifest dataclass `cls` from a serialized JSON mapping."""

    if not dc.is_dataclass(cls):
        raise TypeError(f'Manifest class must be a dataclass: {cls!r}')

    try:
        return _unmarshal_dataclass_fast(raw, cls)
    except _FallbackToMarshalError:
        return _get_isolated_marshaling().unmarshal(raw, cls)


def serialize_manifest_value(obj: ta.Any) -> dict[str, ta.Any]:
    """Serialize a manifest dataclass instance into a JSON-compatible mapping."""

    cls = type(obj)
    if not dc.is_dataclass(cls):
        raise TypeError(f'Manifest value must be a dataclass instance: {obj!r}')

    try:
        return _marshal_dataclass_fast(obj, cls)
    except _FallbackToMarshalError:
        res = _get_isolated_marshaling().marshal(obj, cls)
        if not isinstance(res, dict):
            raise TypeError(f'Serialized manifest must be a dict, got {res!r}') from None
        return res


def strip_null_default_fields(cls: type, data: ta.Mapping[str, ta.Any]) -> dict[str, ta.Any]:
    """Omit fields whose value is `None` when the dataclass field default is `None` (so omission is lossless)."""

    null_default_fields = {f.name for f in dc.fields(cls) if f.default is None}
    return {
        k: v
        for k, v in data.items()
        if not (v is None and k in null_default_fields)
    }
