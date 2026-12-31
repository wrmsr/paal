"""
Lexical bump-region allocator `Arena` for `x.llpy2`.

Marked `@struct(affine=True, region=True)` so:
- `with Arena.new(4096) as a:` binds `a` to a lexical region scope and frees its slab in O(1) on exit.
- `a.alloc(Point)` / `a.alloc_slice(u64, 16)` return `MutRef[T]` / `Slice[T]` tied to `a`'s region depth.
- Multiple allocations from the same `Arena` coexist safely (monotonic bump allocation never invalidates earlier
  pointers), while returning or storing any arena-borrowed reference/slice outside `with` is a compile-time
  `RegionError`!
"""
from ..decls import alignof
from ..decls import borrows
from ..decls import cast
from ..decls import extern_fn
from ..decls import sizeof
from ..types import MutRef
from ..types import Ptr
from ..types import Ref
from ..types import i64
from ..types import struct
from ..types import u8
from ..types import u64
from ..types import void
from .slice import Slice


##


_c_calloc = extern_fn('calloc', (u64, u64), Ptr[void])
_c_free = extern_fn('free', (Ptr[void],), void)


@struct(affine=True, region=True)
class Arena:
    """Monotonic bump-pointer lexical region allocator with O(1) RAII bulk deallocation."""

    _buf: Ptr[u8]
    _cap: i64
    _off: i64

    @staticmethod
    def new(capacity: i64) -> Arena:
        cap: i64 = capacity if capacity > 0 else 64
        buf = cast(Ptr[u8], _c_calloc(u64(cap), 1))
        return Arena(buf, cap, 0)

    def used(self: Ref[Arena]) -> i64:
        return self._off

    def remaining(self: Ref[Arena]) -> i64:
        return self._cap - self._off

    @borrows('self')
    def alloc[T](self: Ref[Arena], ty: type[T]) -> MutRef[T]:
        sz: i64 = i64(sizeof(ty))
        al: i64 = i64(alignof(ty))
        aligned: i64 = (self._off + al - 1) & ~(al - 1)
        p = cast(Ptr[T], self._buf + aligned)
        self._off = aligned + sz
        return cast(MutRef[T], p)

    @borrows('self')
    def alloc_slice[T](self: Ref[Arena], ty: type[T], count: i64) -> Slice[T]:
        sz: i64 = i64(sizeof(ty)) * count
        al: i64 = i64(alignof(ty))
        aligned: i64 = (self._off + al - 1) & ~(al - 1)
        p = cast(Ptr[T], self._buf + aligned)
        self._off = aligned + sz
        return Slice[T](p, count)

    def __enter__(self: Ref[Arena]) -> Ref[Arena]:
        return self

    def __exit__(self: Ref[Arena], *exc: object) -> void:
        if cast(u64, self._buf) != 0:
            _c_free(cast(Ptr[void], self._buf))
            self._buf = cast(Ptr[u8], 0)
            self._cap = 0
            self._off = 0
