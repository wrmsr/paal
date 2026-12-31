"""
Generic affine RAII growable array `Vec[T]` for `x.llpy2` (pure-Python replacement for `paal/_rt/vec.h`).

Usage:
    with Vec[u64].new() as v:
        v.push(10)
        v.push(20)
        s = v.as_slice()  # region-checked borrow tied to `v`!
"""
from ..decls import borrows
from ..decls import cast
from ..decls import extern_fn
from ..decls import sizeof
from ..types import MutRef
from ..types import Ptr
from ..types import Ref
from ..types import bool_
from ..types import i64
from ..types import struct
from ..types import u64
from ..types import void
from .slice import Slice


##


_c_calloc = extern_fn('calloc', (u64, u64), Ptr[void])
_c_realloc = extern_fn('realloc', (Ptr[void], u64), Ptr[void])
_c_free = extern_fn('free', (Ptr[void],), void)


@struct(affine=True)
class Vec[T]:
    """Owned, growable contiguous array with RAII `with` cleanup and NLL borrow-checked `as_slice()`."""

    _data: Ptr[T]
    _len: i64
    _cap: i64

    @staticmethod
    def new() -> Vec[T]:
        return Vec[T](cast(Ptr[T], 0), 0, 0)

    @staticmethod
    def with_capacity(cap: i64) -> Vec[T]:
        if cap <= 0:
            return Vec[T](cast(Ptr[T], 0), 0, 0)
        buf = cast(Ptr[T], _c_calloc(u64(cap), sizeof('T')))
        return Vec[T](buf, 0, cap)

    def len(self: Ref[Vec[T]]) -> i64:
        return self._len

    def cap(self: Ref[Vec[T]]) -> i64:
        return self._cap

    def is_empty(self: Ref[Vec[T]]) -> bool_:
        return self._len == 0

    def push(self: MutRef[Vec[T]], val: T) -> void:
        if self._len >= self._cap:
            new_cap: i64 = 8 if self._cap == 0 else self._cap * 2
            new_buf = cast(Ptr[T], _c_realloc(cast(Ptr[void], self._data), u64(new_cap) * sizeof('T')))
            self._data = new_buf
            self._cap = new_cap
        self._data[self._len] = val
        self._len += 1

    def pop(self: MutRef[Vec[T]]) -> T:
        self._len -= 1
        return self._data[self._len]

    def get(self: Ref[Vec[T]], idx: i64) -> T:
        return self._data[idx]

    def set(self: MutRef[Vec[T]], idx: i64, val: T) -> void:
        self._data[idx] = val

    def clear(self: MutRef[Vec[T]]) -> void:
        self._len = 0

    @borrows('self')
    def as_slice(self: Ref[Vec[T]]) -> Slice[T]:
        return Slice[T](self._data, self._len)

    def __enter__(self: Ref[Vec[T]]) -> Ref[Vec[T]]:
        return self

    def __exit__(self: Ref[Vec[T]], *exc: object) -> void:
        if cast(u64, self._data) != 0:
            _c_free(cast(Ptr[void], self._data))
            self._data = cast(Ptr[T], 0)
            self._len = 0
            self._cap = 0
