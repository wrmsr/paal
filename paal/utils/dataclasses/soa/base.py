"""
Generic Structure-of-Arrays container base (`Soa[T]`), cold shared helpers, and SoA `FnGlobal` registrations.

`dc.Soa(RowCls)` constructs an instance of `RowCls.__paal_dataclass__soa_storage__`, statically typed as `Soa[RowCls]`.
"""
import array
import copy
import typing as ta

from ...pygen import GlobalRef
from ..generation.globals import register_fn_global
from ..misc import replace
from ..names import SOA_CLS_ATTR
from ..names import SOA_SLOT_NAMES_ATTR
from ..names import SOA_STORAGE_ATTR


T = ta.TypeVar('T')


##


_OBJECT_NEW = object.__new__


def _pick_typecode(candidates: tuple[str, ...], size: int) -> str:
    for tc in candidates:
        if array.array(tc).itemsize == size:
            return tc
    raise RuntimeError(f'no array.array typecode of size {size} in {candidates!r}')


ARRAY_TYPECODES: ta.Mapping[str, str] = frozendict({
    'bool': 'B',
    'i8': 'b',
    'u8': 'B',
    'i16': _pick_typecode(('h', 'i'), 2),
    'u16': _pick_typecode(('H', 'I'), 2),
    'i32': _pick_typecode(('i', 'l'), 4),
    'u32': _pick_typecode(('I', 'L'), 4),
    'i64': _pick_typecode(('q', 'l'), 8),
    'u64': _pick_typecode(('Q', 'L'), 8),
    'f32': 'f',
    'f64': 'd',
})


##


class Soa(ta.Generic[T]):
    """
    Generic Structure-of-Arrays sequence container for a slotted dataclass marked `@dc.class_options(soa=True)`.

    `dc.Soa(RowCls)` constructs an instance of the pre-generated concrete storage subclass
    `RowCls.__paal_dataclass__soa_storage__` while exposing a standard `Generic[T]` sequence interface to static type
    checkers.
    """

    __slots__ = ()

    if ta.TYPE_CHECKING:
        def __init__(self, row_cls: type[T], items: ta.Iterable[T] = (), /) -> None: ...

        def __len__(self) -> int: ...

        def __bool__(self) -> bool: ...

        @ta.overload
        def __getitem__(self, idx: int) -> T: ...

        @ta.overload
        def __getitem__(self, idx: slice) -> Soa[T]: ...

        def __getitem__(self, idx: int | slice) -> T | Soa[T]: ...

        @ta.overload
        def __setitem__(self, idx: int, value: T) -> None: ...

        @ta.overload
        def __setitem__(self, idx: slice, value: ta.Iterable[T]) -> None: ...

        def __setitem__(self, idx: int | slice, value: T | ta.Iterable[T]) -> None: ...

        def __delitem__(self, idx: int | slice) -> None: ...

        def __iter__(self) -> ta.Iterator[T]: ...

        def __reversed__(self) -> ta.Iterator[T]: ...

        def __add__(self, other: Soa[T]) -> Soa[T]: ...

        def __iadd__(self, other: ta.Iterable[T]) -> Soa[T]: ...

        def append(self, item: T) -> None: ...

        def extend(self, items: ta.Iterable[T]) -> None: ...

        def insert(self, idx: int, item: T) -> None: ...

        def pop(self, idx: int = -1) -> T: ...

        def clear(self) -> None: ...

        def copy(self) -> Soa[T]: ...

        def reverse(self) -> None: ...

        def replace_reversed(self, src: Soa[T], n: int) -> None: ...

        def materialize(self, idx: int) -> T: ...

        def to_list(self) -> list[T]: ...

    else:
        def __new__(cls, row_cls: type[T] | None = None, items: ta.Iterable[T] = (), /) -> Soa[T]:
            if cls is Soa:
                if type(row_cls) is not type and not isinstance(row_cls, type):
                    raise TypeError('Soa() requires a dataclass type with class_options(soa=True)')
                storage_cls = getattr(row_cls, SOA_STORAGE_ATTR, None)
                if storage_cls is None or getattr(storage_cls, SOA_CLS_ATTR, None) is not row_cls:
                    raise TypeError(f'{row_cls.__qualname__} is not configured with class_options(soa=True)')
                inst = _OBJECT_NEW(storage_cls)
                inst._init_columns()  # noqa: SLF001
                if items:
                    inst.extend(items)
                return inst
            return _OBJECT_NEW(cls)

        def __iadd__(self, other: ta.Iterable[T]) -> Soa[T]:
            self.extend(other)
            return self

        def to_list(self) -> list[T]:
            return [self.materialize(i) for i in range(len(self))]

        def __repr__(self) -> str:
            row_cls = getattr(self.__class__, SOA_CLS_ATTR)
            items = ', '.join(repr(self[i]) for i in range(len(self)))
            return f'Soa({row_cls.__qualname__}, [{items}])'

        def __reduce__(self) -> tuple[ta.Any, ...]:
            row_cls = getattr(self.__class__, SOA_CLS_ATTR)
            return (_unpickle_soa, (row_cls, self.__getstate__()))


def _unpickle_soa(row_cls: type[T], cols_state: tuple[ta.Any, ...]) -> Soa[T]:
    storage_cls = row_cls.__dict__.get(SOA_STORAGE_ATTR)
    if storage_cls is None:
        raise TypeError(f'{row_cls.__qualname__} is not configured with class_options(soa=True)')
    inst = _OBJECT_NEW(storage_cls)
    inst.__setstate__(cols_state)
    return inst


def _deepcopy_view(view: ta.Any, memo: dict[int, ta.Any]) -> ta.Any:
    cls = type(view)
    target_cls = getattr(cls, SOA_CLS_ATTR, cls)
    obj = _OBJECT_NEW(target_cls)
    memo[id(view)] = obj
    storage_cls = target_cls.__dict__.get(SOA_STORAGE_ATTR)
    if storage_cls is not None:
        slot_names: tuple[tuple[str, str, bool], ...] = getattr(storage_cls, SOA_SLOT_NAMES_ATTR, ())
        soa = view._soa  # noqa: SLF001
        idx = view._idx  # noqa: SLF001
        for sname, cname, is_bool in slot_names:
            raw = getattr(soa, cname)[idx]
            val = (raw != 0) if is_bool else copy.deepcopy(raw, memo)
            object.__setattr__(obj, sname, val)
        return obj
    return copy.deepcopy(replace(view), memo)


##
# Shared SoA runtime globals (derived from `IDENT_PREFIX` via `register_fn_global`).

SOA_BASE_GLOBAL = register_fn_global('Soa', Soa)
SOA_REPLACE_GLOBAL = register_fn_global('soa_replace', replace)
SOA_DEEPCOPY_GLOBAL = register_fn_global('soa_deepcopy_view', _deepcopy_view)

SOA_EMPTY_ARRAY_GLOBALS: ta.Mapping[str, GlobalRef] = frozendict({
    tc: register_fn_global(f'soa_empty_array_{tc}', array.array(tc))
    for tc in sorted(set(ARRAY_TYPECODES.values()))
})
