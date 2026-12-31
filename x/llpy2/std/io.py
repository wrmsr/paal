"""
Affine POSIX `File` descriptor wrapper returning `Result[File, i32]` / `Result[i64, i32]` with RAII `close()`.

Because `File` is `@struct(affine=True)`, `Result[File, i32]` is automatically affine: callers must move/extract
the `File` out via `match move(res):` and manage it via `with move(f) as file:` or `drop(f)`.
"""
import typing as ta

from ..decls import cast
from ..decls import extern_fn
from ..decls import move
from ..decls import zero_init
from ..types import Array
from ..types import ConstPtr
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
from .result import Result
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


@struct(affine=True)
class File:
    """Owned POSIX file descriptor with automatic `close()` on RAII `with` exit."""

    _fd: i32

    @staticmethod
    def open_read(path: ConstPtr[c_char]) -> Result[File, i32]:
        fd: i32 = _c_open(path, _O_RDONLY)
        if fd < 0:
            return Result[File, i32].err(fd)

        f = File(fd)
        return Result[File, i32].ok(move(f))

    @staticmethod
    def create(path: ConstPtr[c_char]) -> Result[File, i32]:
        flags: i32 = _O_WRONLY | _O_CREAT | _O_TRUNC
        fd: i32 = _c_open(path, flags, _MODE_0644)
        if fd < 0:
            return Result[File, i32].err(fd)

        f = File(fd)
        return Result[File, i32].ok(move(f))

    def fd(self: Ref[File]) -> i32:
        return self._fd

    def write_bytes(self: MutRef[File], data: Slice[u8]) -> Result[i64, i32]:
        total: i64 = 0
        rem: i64 = data.len()
        base: Ptr[u8] = data.data()

        while rem > 0:
            wrote: i64 = _c_write(self._fd, cast(ConstPtr[void], base + total), u64(rem))
            if wrote < 0:
                return Result[i64, i32].err(i32(wrote))

            total += wrote
            rem -= wrote

        return Result[i64, i32].ok(total)

    def write_str(self: MutRef[File], s: Str) -> Result[i64, i32]:
        return self.write_bytes(s.as_slice())

    def read_into(self: MutRef[File], buf: Slice[u8]) -> Result[i64, i32]:
        got: i64 = _c_read(self._fd, cast(Ptr[void], buf.data()), u64(buf.len()))
        if got < 0:
            return Result[i64, i32].err(i32(got))

        return Result[i64, i32].ok(got)

    def read_all(self: MutRef[File], dst: MutRef[StrBuf]) -> Result[i64, i32]:
        chunk: Array[u8, ta.Literal[512]] = zero_init(Array[u8, ta.Literal[512]])
        total: i64 = 0

        while True:
            got: i64 = _c_read(self._fd, cast(Ptr[void], chunk), u64(512))
            if got < 0:
                return Result[i64, i32].err(i32(got))

            if got == 0:
                break

            dst.push_str(Str.from_raw(cast(Ptr[u8], chunk), got))
            total += got

        return Result[i64, i32].ok(total)

    def __enter__(self: Ref[File]) -> Ref[File]:
        return self

    def __exit__(self: Ref[File], *exc: object) -> void:
        if self._fd >= 0:
            _c_close(self._fd)
            self._fd = -1
