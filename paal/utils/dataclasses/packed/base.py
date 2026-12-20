"""
Generic contiguous AoS (`bytearray` + `struct.Struct`) container base (`Packed[T]`), cold shared helpers, and
`FnGlobal` registrations.

`dc.Packed(RowCls)` constructs an instance of `RowCls.__dc_gen__packed_storage__`, statically typed as
`Packed[RowCls]`. Scalar / inline-flattened fields are packed into a single non-GC `bytearray`; any boxed `obj`
fields live in parallel `list` columns (zero lists for POD rows).
"""
import copy
import struct
import typing as ta

from ...pygen import GlobalRef
from ..generation.globals import register_fn_global
from ..misc import replace
from ..names import PACKED_CLS_ATTR
from ..names import PACKED_META_ATTR
from ..names import PACKED_STORAGE_ATTR


T = ta.TypeVar('T')


##


_OBJECT_NEW = object.__new__


# Mapping from unboxed kind -> (little-endian struct format char, byte size, natural alignment).
PACKED_STRUCT_SPECS: ta.Mapping[str, tuple[str, int, int]] = frozendict({
    'bool': ('?', 1, 1),
    'i8': ('b', 1, 1),
    'u8': ('B', 1, 1),
    'i16': ('h', 2, 2),
    'u16': ('H', 2, 2),
    'i32': ('i', 4, 4),
    'u32': ('I', 4, 4),
    'i64': ('q', 8, 8),
    'u64': ('Q', 8, 8),
    'f32': ('f', 4, 4),
    'f64': ('d', 8, 8),
})

_SCALAR_STRUCTS: ta.Mapping[str, struct.Struct] = frozendict({
    kind: struct.Struct(f'<{ch}')
    for kind, (ch, _, _) in PACKED_STRUCT_SPECS.items()
})


##


class Packed(ta.Generic[T]):
    """
    Generic contiguous Array-of-Structs (`bytearray` + `struct.Struct`) sequence container for a slotted dataclass
    marked `@dc.class_options(packed=True)`.

    `dc.Packed(RowCls)` constructs an instance of the pre-generated concrete storage subclass
    `RowCls.__dc_gen__packed_storage__` while exposing a standard `Generic[T]` sequence interface to static type
    checkers.
    """

    __slots__ = ()

    if ta.TYPE_CHECKING:
        def __init__(self, row_cls: type[T], items: ta.Iterable[T] = (), /, *, cap: int = 4) -> None: ...

        def __len__(self) -> int: ...

        def __bool__(self) -> bool: ...

        @ta.overload
        def __getitem__(self, idx: int) -> T: ...

        @ta.overload
        def __getitem__(self, idx: slice) -> Packed[T]: ...

        def __getitem__(self, idx: int | slice) -> T | Packed[T]: ...

        @ta.overload
        def __setitem__(self, idx: int, value: T) -> None: ...

        @ta.overload
        def __setitem__(self, idx: slice, value: ta.Iterable[T]) -> None: ...

        def __setitem__(self, idx: int | slice, value: T | ta.Iterable[T]) -> None: ...

        def __delitem__(self, idx: int | slice) -> None: ...

        def __iter__(self) -> ta.Iterator[T]: ...

        def __reversed__(self) -> ta.Iterator[T]: ...

        def __add__(self, other: Packed[T]) -> Packed[T]: ...

        def __iadd__(self, other: ta.Iterable[T]) -> Packed[T]: ...

        def append(self, item: T) -> None: ...

        def extend(self, items: ta.Iterable[T]) -> None: ...

        def insert(self, idx: int, item: T) -> None: ...

        def pop(self, idx: int = -1) -> T: ...

        def clear(self) -> None: ...

        def copy(self) -> Packed[T]: ...

        def reverse(self) -> None: ...

        def replace_reversed(self, src: Packed[T], n: int) -> None: ...

        def materialize(self, idx: int) -> T: ...

        def to_list(self) -> list[T]: ...

    else:
        def __new__(
                cls,
                row_cls: type[T] | None = None,
                items: ta.Iterable[T] = (),
                /,
                *,
                cap: int = 4,
        ) -> Packed[T]:
            if cls is Packed:
                if type(row_cls) is not type and not isinstance(row_cls, type):
                    raise TypeError('Packed() requires a dataclass type with class_options(packed=True)')
                storage_cls = getattr(row_cls, PACKED_STORAGE_ATTR, None)
                if storage_cls is None or getattr(storage_cls, PACKED_CLS_ATTR, None) is not row_cls:
                    raise TypeError(f'{row_cls.__qualname__} is not configured with class_options(packed=True)')
                if cap < 0:
                    raise ValueError('Packed cap must be non-negative')
                inst = _OBJECT_NEW(storage_cls)
                inst._init_storage(cap)  # noqa: SLF001
                if items:
                    inst.extend(items)
                return inst
            return _OBJECT_NEW(cls)

        def __iadd__(self, other: ta.Iterable[T]) -> Packed[T]:
            self.extend(other)
            return self

        def to_list(self) -> list[T]:
            return [self.materialize(i) for i in range(len(self))]

        def __repr__(self) -> str:
            row_cls = getattr(self.__class__, PACKED_CLS_ATTR)
            items = ', '.join(repr(self[i]) for i in range(len(self)))
            return f'Packed({row_cls.__qualname__}, [{items}])'

        def __reduce__(self) -> tuple[ta.Any, ...]:
            row_cls = getattr(self.__class__, PACKED_CLS_ATTR)
            return (_unpickle_packed, (row_cls, self.__getstate__()))


def _unpickle_packed(row_cls: type[T], state: tuple[ta.Any, ...]) -> Packed[T]:
    storage_cls = row_cls.__dict__.get(PACKED_STORAGE_ATTR)
    if storage_cls is None:
        raise TypeError(f'{row_cls.__qualname__} is not configured with class_options(packed=True)')
    inst = _OBJECT_NEW(storage_cls)
    inst.__setstate__(state)
    return inst


def _deepcopy_packed_view(view: ta.Any, memo: dict[int, ta.Any]) -> ta.Any:
    cls = type(view)
    target_cls = getattr(cls, PACKED_CLS_ATTR, cls)
    obj = _OBJECT_NEW(target_cls)
    memo[id(view)] = obj
    storage_cls = target_cls.__dict__.get(PACKED_STORAGE_ATTR)
    if storage_cls is not None:
        meta = getattr(storage_cls, PACKED_META_ATTR, None)
        if meta is not None:
            stride, scalar_meta, obj_meta = meta
            if stride > 0:
                vec = view._vec  # noqa: SLF001
                buf = vec._buf  # noqa: SLF001
                off = view._off  # noqa: SLF001
                for sname, kind, foff in scalar_meta:
                    val = _SCALAR_STRUCTS[kind].unpack_from(buf, off + foff)[0]
                    object.__setattr__(obj, sname, val)
                if obj_meta:
                    idx = off // stride
                    for sname, cname in obj_meta:
                        object.__setattr__(obj, sname, copy.deepcopy(getattr(vec, cname)[idx], memo))
            else:
                vec = view._vec  # noqa: SLF001
                idx = view._idx  # noqa: SLF001
                for sname, cname in obj_meta:
                    object.__setattr__(obj, sname, copy.deepcopy(getattr(vec, cname)[idx], memo))
            return obj
    return copy.deepcopy(replace(view), memo)


##
# Shared Packed runtime globals (derived from `IDENT_PREFIX` via `register_fn_global`).

PACKED_BASE_GLOBAL = register_fn_global('Packed', Packed)
PACKED_DEEPCOPY_GLOBAL = register_fn_global('packed_deepcopy_view', _deepcopy_packed_view)
PACKED_PACK_INTO_GLOBAL = register_fn_global('packed_pack_into', struct.pack_into)

PACKED_PACK_GLOBALS: ta.Mapping[str, GlobalRef] = frozendict({
    kind: register_fn_global(f'packed_pack_{kind}', st.pack_into)
    for kind, st in _SCALAR_STRUCTS.items()
})

PACKED_UNPACK_GLOBALS: ta.Mapping[str, GlobalRef] = frozendict({
    kind: register_fn_global(f'packed_unpack_{kind}', st.unpack_from)
    for kind, st in _SCALAR_STRUCTS.items()
})
