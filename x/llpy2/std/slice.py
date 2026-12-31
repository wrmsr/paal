"""
Generic borrowed fat-pointer `Slice[T]` for `x.llpy2`.

Marked `@struct(borrow=True)` so every `Slice[T]` automatically carries the lexical region & owner provenance of the
`Vec[T]`, `Arena`, or stack array it borrows from — preventing dangling slices and invalidating mutations statically.
"""
from ..decls import borrows
from ..types import MutRef
from ..types import Ptr
from ..types import Ref
from ..types import bool_
from ..types import i64
from ..types import struct
from ..types import void


##


@struct(borrow=True)
class Slice[T]:
    """Borrowed contiguous view `{ptr, len}` over `T` elements."""

    ptr: Ptr[T]
    length: i64

    def len(self: Ref[Slice[T]]) -> i64:
        return self.length

    def is_empty(self: Ref[Slice[T]]) -> bool_:
        return self.length == 0

    def data(self: Ref[Slice[T]]) -> Ptr[T]:
        return self.ptr

    def get(self: Ref[Slice[T]], idx: i64) -> T:
        return self.ptr[idx]

    def set(self: MutRef[Slice[T]], idx: i64, val: T) -> void:
        self.ptr[idx] = val

    @borrows('self')
    def sub(self: Ref[Slice[T]], start: i64, end: i64) -> Slice[T]:
        n: i64 = end - start
        if n < 0:
            n = 0
        return Slice[T](self.ptr + start, n)
