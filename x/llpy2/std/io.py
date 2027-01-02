"""
Affine POSIX `File` descriptor wrapper using zero-cost typed `@raises(OsError)` and automatic RAII `close()`.

`OsError` is a plain 4-byte `@struct` inheriting `Error` (zero heap allocation, zero DWARF/libunwind),
and `File` automatically closes its descriptor on scope exit (normal return, `break`, `continue`, or `raise`),
as well as supporting explicit `with File.open_read(path) as f:` blocks.
"""
import typing as ta

from ..decls import cast
from ..decls import extern_fn
from ..decls import raises
from ..decls import zero_init
from ..types import Array
from ..types import ConstPtr
from ..types import Error
from ..types import MutRef
from ..types import Ptr
from ..types import Ref
from ..types import c_char
from ..types import i32
from ..types import i64
from ..types import struct
from ..types import u8
from ..types import u64
from ..types import void
from .slice import Slice
from .str import Str
from .str import StrBuf


##


_O_RDONLY = 0
_O_WRONLY = 1
_O_CREAT = 64
_O_TRUNC = 512
_MODE_0644 = 420

_c_open = extern_fn('open', (ConstPtr[c_char], i32), i32, vararg=True)
_c_read = extern_fn('read', (i32, Ptr[void], u64), i64)
_c_write = extern_fn('write', (i32, ConstPtr[void], u64), i64)
_c_close = extern_fn('close', (i32,), i32)


@struct
class OsError(Error):
    """Zero-cost value-based OS/POSIX error carrying a signed status/errno code."""

    code: i32


@struct(affine=True)
class File:
    """Owned POSIX file descriptor with automatic scope-exit `close()` and `@raises(OsError)`."""

    _fd: i32

    @staticmethod
    @raises(OsError)
    def open_read(path: ConstPtr[c_char]) -> File:
        fd: i32 = _c_open(path, _O_RDONLY)
        if fd < 0:
            raise OsError(fd)

        return File(fd)

    @staticmethod
    @raises(OsError)
    def create(path: ConstPtr[c_char]) -> File:
        flags: i32 = _O_WRONLY | _O_CREAT | _O_TRUNC
        fd: i32 = _c_open(path, flags, _MODE_0644)
        if fd < 0:
            raise OsError(fd)

        return File(fd)

    def fd(self: Ref[File]) -> i32:
        return self._fd

    @raises(OsError)
    def write_bytes(self: MutRef[File], data: Slice[u8]) -> i64:
        total: i64 = 0
        rem: i64 = data.len()
        base: Ptr[u8] = data.data()

        while rem > 0:
            wrote: i64 = _c_write(self._fd, cast(ConstPtr[void], base + total), u64(rem))
            if wrote < 0:
                raise OsError(i32(wrote))

            total += wrote
            rem -= wrote

        return total

    @raises(OsError)
    def write_str(self: MutRef[File], s: Str) -> i64:
        return self.write_bytes(s.as_slice())

    @raises(OsError)
    def read_into(self: MutRef[File], buf: Slice[u8]) -> i64:
        got: i64 = _c_read(self._fd, cast(Ptr[void], buf.data()), u64(buf.len()))
        if got < 0:
            raise OsError(i32(got))

        return got

    @raises(OsError)
    def read_all(self: MutRef[File], dst: MutRef[StrBuf]) -> i64:
        chunk: Array[u8, ta.Literal[512]] = zero_init(Array[u8, ta.Literal[512]])
        total: i64 = 0

        while True:
            got: i64 = _c_read(self._fd, cast(Ptr[void], chunk), u64(512))
            if got < 0:
                raise OsError(i32(got))

            if got == 0:
                break

            dst.push_str(Str.from_raw(cast(Ptr[u8], chunk), got))
            total += got

        return total

    def __enter__(self: Ref[File]) -> Ref[File]:
        return self

    def __exit__(self: Ref[File], *exc: object) -> void:
        if self._fd >= 0:
            _c_close(self._fd)
            self._fd = -1
