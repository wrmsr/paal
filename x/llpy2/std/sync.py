"""
Zero-dependency synchronization (`SpinMutex` + affine RAII `SpinGuard`) and POSIX `OsThread` for `x.llpy2`.

- `SpinMutex` uses C11 `Atomic[u32]` CAS + acquire/release ordering, so it works identically in standalone AOT ELF64
  binaries, free-threaded CPython `.so` extensions, and `Llpy2Simulator`.
- `OsThread` wraps `pthread_create` / `pthread_join` as an affine handle whose `@consume def join` prevents double-join
  and whose RAII `__exit__` guarantees threads are never silently leaked.
"""
from ..decls import acquire
from ..decls import addr_of
from ..decls import atomic_cas
from ..decls import atomic_load
from ..decls import atomic_store
from ..decls import cast
from ..decls import consume
from ..decls import extern_fn
from ..decls import move
from ..decls import relaxed
from ..decls import release
from ..decls import zero_init
from ..types import Atomic
from ..types import FnPtr
from ..types import MutRef
from ..types import Ptr
from ..types import Ref
from ..types import bool_
from ..types import i32
from ..types import struct
from ..types import u32
from ..types import u64
from ..types import void
from .result import Result


##


_c_pthread_create = extern_fn(
    'pthread_create',
    (Ptr[u64], Ptr[void], Ptr[void], Ptr[void]),
    i32,
)
_c_pthread_join = extern_fn('pthread_join', (u64, Ptr[Ptr[void]]), i32)
_c_sched_yield = extern_fn('sched_yield', (), i32)


@struct(affine=True)
class SpinGuard:
    """Affine RAII lock guard that releases its `SpinMutex` on every scope exit."""

    _mutex: Ptr[SpinMutex]

    def __enter__(self: Ref[SpinGuard]) -> Ref[SpinGuard]:
        return self

    def __exit__(self: Ref[SpinGuard], *exc: object) -> void:
        if cast(u64, self._mutex) != 0:
            self._mutex.deref.unlock()
            self._mutex = cast(Ptr[SpinMutex], 0)


@struct
class SpinMutex:
    """Lightweight acquire/release test-and-test-and-set spin mutex with RAII `lock()`."""

    _state: Atomic[u32]

    @staticmethod
    def new() -> SpinMutex:
        return zero_init(SpinMutex)

    def try_lock(self: MutRef[SpinMutex]) -> bool_:
        expected: u32 = u32(0)
        return atomic_cas(addr_of(self._state), addr_of(expected), u32(1), acquire, relaxed)

    def lock(self: MutRef[SpinMutex]) -> SpinGuard:
        while True:
            expected: u32 = u32(0)
            if atomic_cas(addr_of(self._state), addr_of(expected), u32(1), acquire, relaxed):
                return SpinGuard(cast(Ptr[SpinMutex], self))

            while atomic_load(addr_of(self._state), relaxed) != 0:
                _c_sched_yield()

    def unlock(self: MutRef[SpinMutex]) -> void:
        atomic_store(addr_of(self._state), u32(0), release)


@struct(affine=True)
class OsThread:
    """Affine POSIX thread handle (`pthread_create` / `pthread_join`)."""

    _handle: u64
    _joined: bool_

    @staticmethod
    def spawn(entry: FnPtr[[Ptr[void]], Ptr[void]], arg: Ptr[void]) -> Result[OsThread, i32]:
        tid: u64 = 0
        rc: i32 = _c_pthread_create(addr_of(tid), cast(Ptr[void], 0), cast(Ptr[void], entry), arg)
        if rc != 0:
            return Result[OsThread, i32].err(rc)

        th = OsThread(tid, False)
        return Result[OsThread, i32].ok(move(th))

    @consume
    def join(self: MutRef[OsThread]) -> Result[Ptr[void], i32]:
        ret_val: Ptr[void] = cast(Ptr[void], 0)
        if self._joined:
            return Result[Ptr[void], i32].ok(ret_val)

        rc: i32 = _c_pthread_join(self._handle, addr_of(ret_val))
        self._joined = True
        if rc != 0:
            return Result[Ptr[void], i32].err(rc)

        return Result[Ptr[void], i32].ok(ret_val)

    def __enter__(self: Ref[OsThread]) -> Ref[OsThread]:
        return self

    def __exit__(self: Ref[OsThread], *exc: object) -> void:
        if not self._joined:
            ret_val: Ptr[void] = cast(Ptr[void], 0)
            _c_pthread_join(self._handle, addr_of(ret_val))
            self._joined = True
