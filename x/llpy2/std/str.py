"""
Zero-GC borrowed UTF-8 string view (`Str`) and owned RAII growable string builder (`StrBuf`) for `x.llpy2`.

- `Str` is `@struct(borrow=True)` (a `{ptr, len}` fat view whose lifetime is checked by `OwnershipChecker`).
- `StrBuf` is `@struct(affine=True)` with RAII `with` cleanup, NLL borrow-checked `as_str()`, and a maintained
  trailing NUL byte so `as_cstr()` is O(1) zero-copy for C FFI.
"""
import typing as ta

from ..decls import borrows
from ..decls import cast
from ..decls import extern_fn
from ..decls import zero_init
from ..types import Array
from ..types import ConstPtr
from ..types import MutRef
from ..types import Ptr
from ..types import Ref
from ..types import bool_
from ..types import c_char
from ..types import i64
from ..types import struct
from ..types import u8
from ..types import u64
from ..types import void
from .option import Option
from .slice import Slice


##


_c_malloc = extern_fn('malloc', (u64,), Ptr[void])
_c_realloc = extern_fn('realloc', (Ptr[void], u64), Ptr[void])
_c_free = extern_fn('free', (Ptr[void],), void)
_c_memcpy = extern_fn('memcpy', (Ptr[void], ConstPtr[void], u64), Ptr[void])
_c_strlen = extern_fn('strlen', (ConstPtr[c_char],), u64)


@struct(borrow=True)
class Str:
    """Region-checked borrowed UTF-8 byte view (`{ptr, len}`)."""

    _data: Ptr[u8]
    _len: i64

    @staticmethod
    def from_raw(ptr: Ptr[u8], n: i64) -> Str:
        return Str(ptr, n)

    @staticmethod
    def from_cstr(s: ConstPtr[c_char]) -> Str:
        n: i64 = i64(_c_strlen(s))
        return Str(cast(Ptr[u8], s), n)

    def len(self: Ref[Str]) -> i64:
        return self._len

    def is_empty(self: Ref[Str]) -> bool_:
        return self._len == 0

    def byte_at(self: Ref[Str], idx: i64) -> u8:
        return self._data[idx]

    def data(self: Ref[Str]) -> Ptr[u8]:
        return self._data

    def eq(self: Ref[Str], other: Str) -> bool_:
        if self._len != other._len:
            return False

        for i in range(self._len):  # noqa: SIM110
            if self._data[i] != other._data[i]:
                return False

        return True

    def starts_with(self: Ref[Str], prefix: Str) -> bool_:
        if prefix._len > self._len:
            return False

        for i in range(prefix._len):  # noqa: SIM110
            if self._data[i] != prefix._data[i]:
                return False

        return True

    def find_byte(self: Ref[Str], needle: u8) -> Option[i64]:
        for i in range(self._len):
            if self._data[i] == needle:
                return Option[i64].some(i)

        return Option[i64].none()

    @borrows('self')
    def sub(self: Ref[Str], start: i64, end: i64) -> Str:
        return Str(self._data + start, end - start)

    @borrows('self')
    def as_slice(self: Ref[Str]) -> Slice[u8]:
        return Slice[u8](self._data, self._len)


@struct(affine=True)
class StrBuf:
    """Owned, growable NUL-terminated UTF-8 string buffer with RAII `with` cleanup and NLL-checked `as_str()`."""

    _data: Ptr[u8]
    _len: i64
    _cap: i64

    @staticmethod
    def new() -> StrBuf:
        return StrBuf.with_capacity(16)

    @staticmethod
    def with_capacity(cap: i64) -> StrBuf:
        actual: i64 = 16 if cap < 16 else cap
        buf = cast(Ptr[u8], _c_malloc(u64(actual + 1)))
        buf[0] = u8(0)
        return StrBuf(buf, 0, actual)

    def len(self: Ref[StrBuf]) -> i64:
        return self._len

    def cap(self: Ref[StrBuf]) -> i64:
        return self._cap

    def is_empty(self: Ref[StrBuf]) -> bool_:
        return self._len == 0

    def reserve(self: MutRef[StrBuf], extra: i64) -> void:
        needed: i64 = self._len + extra
        if needed <= self._cap:
            return

        new_cap: i64 = 16 if self._cap == 0 else self._cap * 2
        while new_cap < needed:
            new_cap = new_cap * 2

        new_buf = cast(Ptr[u8], _c_realloc(cast(Ptr[void], self._data), u64(new_cap + 1)))
        self._data = new_buf
        self._cap = new_cap

    def clear(self: MutRef[StrBuf]) -> void:
        self._len = 0
        if cast(u64, self._data) != 0:
            self._data[0] = u8(0)

    def push_byte(self: MutRef[StrBuf], b: u8) -> void:
        self.reserve(1)
        self._data[self._len] = b
        self._len += 1
        self._data[self._len] = u8(0)

    def push_str(self: MutRef[StrBuf], s: Str) -> void:
        n: i64 = s.len()
        if n <= 0:
            return

        self.reserve(n)
        _c_memcpy(cast(Ptr[void], self._data + self._len), cast(ConstPtr[void], s.data()), u64(n))
        self._len += n
        self._data[self._len] = u8(0)

    def push_cstr(self: MutRef[StrBuf], s: ConstPtr[c_char]) -> void:
        self.push_str(Str.from_cstr(s))

    def push_i64(self: MutRef[StrBuf], val: i64) -> void:
        if val == 0:
            self.push_byte(u8(48))
            return

        neg: bool_ = val < 0
        uval: u64 = u64(0) - u64(val) if neg else u64(val)

        digits: Array[u8, ta.Literal[24]] = zero_init(Array[u8, ta.Literal[24]])
        count: i64 = 0
        while uval > 0:
            rem: u64 = uval % 10
            digits[count] = u8(48 + rem)
            count += 1
            uval = uval // 10

        self.reserve(count + (1 if neg else 0))
        if neg:
            self.push_byte(u8(45))

        idx: i64 = count - 1
        while idx >= 0:
            self.push_byte(digits[idx])
            idx -= 1

    @borrows('self')
    def as_str(self: Ref[StrBuf]) -> Str:
        return Str(self._data, self._len)

    def as_cstr(self: Ref[StrBuf]) -> ConstPtr[c_char]:
        return cast(ConstPtr[c_char], self._data)

    def __enter__(self: Ref[StrBuf]) -> Ref[StrBuf]:
        return self

    def __exit__(self: Ref[StrBuf], *exc: object) -> void:
        if cast(u64, self._data) != 0:
            _c_free(cast(Ptr[void], self._data))
            self._data = cast(Ptr[u8], 0)
            self._len = 0
            self._cap = 0
