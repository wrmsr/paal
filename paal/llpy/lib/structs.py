"""
Pure-Python MIR intrinsics for constant-format `struct` operations (`pack`, `pack_into`, `unpack`, `unpack_from`).

All `bytearray` paths are aggressively free-threaded (thread-unique fast path -> `mutex_trylock` -> cold
`PyCriticalSection` fallback).
"""
import typing as ta

from ...cpy.layout import bytearray_layout
from ..layouts import LL
from ..layouts import LONG
from ..layouts import PyObj
from ..types import atomic_load_u8_relaxed
from ..types import bool_
from ..types import cpy
from ..types import i32
from ..types import i64
from ..types import likely
from ..types import load_i64
from ..types import load_ptr
from ..types import load_u8
from ..types import load_u16
from ..types import load_u32
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import mutex_trylock
from ..types import mutex_unlock
from ..types import ptr
from ..types import stack_alloc
from ..types import store_u8
from ..types import store_u16
from ..types import store_u32
from ..types import store_u64
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .ints import try_int64
from .ints import try_uint64


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##


INT_TYPE_ADDR: int = LONG['int_type_addr']
CS_SIZE: int = LL['critical_section_size']
OB_MUTEX_OFF: int = LL['ob_mutex_offset']

_BA_LAY = bytearray_layout()
BA_VALID: int = 1 if _BA_LAY.valid else 0
BA_SIZE_OFF: int = _BA_LAY.ob_size_offset
BA_START_OFF: int = _BA_LAY.ob_start_offset


# cpy: Objects/longobject.c:PyLong_AsLongLong, Include/cpython/longintrepr.h:_PyLongValue
@mir_inline
def unbox_i64_exact_inline(obj: ptr, out: ptr) -> bool_:
    """Unbox an exact `int` covering all signed 64-bit values `[-2**63, 2**63 - 1]` into `out`."""

    if unlikely(PyObj(obj).ob_type != ptr(INT_TYPE_ADDR)):
        return False
    return try_int64(obj, out)


# cpy: Objects/longobject.c:PyLong_AsUnsignedLongLong, Include/cpython/longintrepr.h:_PyLongValue
@mir_inline
def unbox_u64_exact_inline(obj: ptr, out: ptr) -> bool_:
    """Unbox an exact `int` covering all unsigned 64-bit values `[0, 2**64 - 1]` into `out`."""

    if unlikely(PyObj(obj).ob_type != ptr(INT_TYPE_ADDR)):
        return False
    return try_uint64(obj, out)


# cpy: Objects/longobject.c:PyLong_AsLongLong, Include/cpython/longintrepr.h:_PyLongValue
@mir_fn
def ll_unbox_i64_exact(obj: ptr, out: ptr) -> i32:
    return i32(1) if unbox_i64_exact_inline(obj, out) else i32(0)


# cpy: Objects/longobject.c:PyLong_AsUnsignedLongLong, Include/cpython/longintrepr.h:_PyLongValue
@mir_fn
def ll_unbox_u64_exact(obj: ptr, out: ptr) -> i32:
    return i32(1) if unbox_u64_exact_inline(obj, out) else i32(0)


# cpy: none (fixed-size byte copy helper for constant-format struct.pack_into)
@mir_inline
def _copy_bytes_fixed(dst: ptr, src: ptr, size: i64) -> None:
    if size == 1:
        store_u8(dst, 0, load_u8(src, 0))
    elif size == 2:
        store_u16(dst, 0, load_u16(src, 0))
    elif size == 4:
        store_u32(dst, 0, load_u32(src, 0))
    elif size == 8:
        store_u64(dst, 0, load_u64(src, 0))
    else:
        i: i64 = 0
        while i + 8 <= size:
            store_u64(dst, i, load_u64(src, i))
            i += 8
        if i + 4 <= size:
            store_u32(dst, i, load_u32(src, i))
            i += 4
        if i + 2 <= size:
            store_u16(dst, i, load_u16(src, i))
            i += 2
        if i < size:
            store_u8(dst, i, load_u8(src, i))


# cpy: Modules/_struct.c:Struct_pack_into_impl, Include/cpython/bytearrayobject.h:PyByteArrayObject
@mir_inline
def bytearray_write_buf_inline(ba: ptr, off: i64, src: ptr, size: i64, non_neg: bool_, tid: u64) -> i32:
    """
    Free-threaded inline `bytearray` slice write for `StructPackInto`:
    returns `1` on hit, `-1` on out-of-bounds (leave), or `-2` on lock contention / unavailable layout (cold fallback).
    """

    if unlikely(BA_VALID == 0):
        return -2
    o = PyObj(ba)
    if (
            o.ob_ref_local == u32(1) and
            o.ob_tid == tid and
            o.ob_ref_shared == 0 and
            atomic_load_u8_relaxed(ba, OB_MUTEX_OFF) == u8(0)
    ):
        sz0: i64 = load_i64(ba, BA_SIZE_OFF)
        lim0: i64 = sz0 - size
        if unlikely(lim0 < 0):
            return -1
        if not non_neg:
            if off < 0:
                off += sz0
        if unlikely(u64(off) > u64(lim0)):
            return -1
        _copy_bytes_fixed(load_ptr(ba, BA_START_OFF) + off, src, size)
        return 1

    if unlikely(not mutex_trylock(ba)):
        return -2
    sz: i64 = load_i64(ba, BA_SIZE_OFF)
    lim: i64 = sz - size
    if unlikely(lim < 0):
        mutex_unlock(ba)
        return -1
    if not non_neg:
        if off < 0:
            off += sz
    if unlikely(u64(off) > u64(lim)):
        mutex_unlock(ba)
        return -1
    _copy_bytes_fixed(load_ptr(ba, BA_START_OFF) + off, src, size)
    mutex_unlock(ba)
    return 1


# cpy: Modules/_struct.c:Struct_pack_into_impl, Include/cpython/bytearrayobject.h:PyByteArrayObject
@mir_fn
def ll_bytearray_write_buf(ba: ptr, off: i64, src: ptr, size: i64) -> i32:
    """Cold `PyCriticalSection`-protected `bytearray` buffer write for `StructPackInto`."""

    if unlikely(BA_VALID == 0 or size <= 0):
        return 0
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, ba)
    sz: i64 = load_i64(ba, BA_SIZE_OFF)
    lim: i64 = sz - size
    ok: i32 = 0
    if likely(lim >= 0):
        if off < 0:
            off += sz
        if likely(u64(off) <= u64(lim)):
            dst: ptr = load_ptr(ba, BA_START_OFF) + off
            i: i64 = 0
            while i + 8 <= size:
                store_u64(dst, i, load_u64(src, i))
                i += 8
            while i < size:
                store_u8(dst, i, load_u8(src, i))
                i += 1
            ok = 1
    cpy.PyCriticalSection_End(cs)
    return ok


# cpy: none (fixed-width raw scalar read helper for constant-format struct.unpack/unpack_from)
@mir_inline
def _read_scalar_fixed(src: ptr, width: i64) -> u64:
    if width == 1:
        return u64(load_u8(src, 0))
    if width == 2:
        return u64(load_u16(src, 0))
    if width == 4:
        return u64(load_u32(src, 0))
    return load_u64(src, 0)


# cpy: Modules/_struct.c:s_unpack_internal, Include/cpython/bytearrayobject.h:PyByteArrayObject
@mir_inline
def bytearray_read_scalar_inline(
        ba: ptr,
        off: i64,
        out: ptr,
        total_size: i64,
        field_off: i64,
        width: i64,
        exact: bool_,
        non_neg: bool_,
        tid: u64,
) -> i32:
    """
    Free-threaded inline atomic bounds check + scalar read from `bytearray` for `StructUnpackByteArray`:
    stores zero-extended raw little-endian bytes into `out`; returns `1` on hit, `-1` on OOB (leave), `-2` on
    lock contention / unavailable layout (cold fallback).
    """

    if unlikely(BA_VALID == 0):
        return -2
    o = PyObj(ba)
    if (
            o.ob_ref_local == u32(1) and
            o.ob_tid == tid and
            o.ob_ref_shared == 0 and
            atomic_load_u8_relaxed(ba, OB_MUTEX_OFF) == u8(0)
    ):
        sz0: i64 = load_i64(ba, BA_SIZE_OFF)
        if exact:
            if unlikely(sz0 != total_size):
                return -1
            eff0: i64 = 0
        else:
            lim0: i64 = sz0 - total_size
            if unlikely(lim0 < 0):
                return -1
            if not non_neg:
                if off < 0:
                    off += sz0
            if unlikely(u64(off) > u64(lim0)):
                return -1
            eff0 = off
        store_u64(out, 0, _read_scalar_fixed(load_ptr(ba, BA_START_OFF) + eff0 + field_off, width))
        return 1

    if unlikely(not mutex_trylock(ba)):
        return -2
    sz: i64 = load_i64(ba, BA_SIZE_OFF)
    if exact:
        if unlikely(sz != total_size):
            mutex_unlock(ba)
            return -1
        eff: i64 = 0
    else:
        lim: i64 = sz - total_size
        if unlikely(lim < 0):
            mutex_unlock(ba)
            return -1
        if not non_neg:
            if off < 0:
                off += sz
        if unlikely(u64(off) > u64(lim)):
            mutex_unlock(ba)
            return -1
        eff = off
    raw: u64 = _read_scalar_fixed(load_ptr(ba, BA_START_OFF) + eff + field_off, width)
    mutex_unlock(ba)
    store_u64(out, 0, raw)
    return 1


# cpy: Modules/_struct.c:s_unpack_internal, Include/cpython/bytearrayobject.h:PyByteArrayObject
@mir_fn
def ll_bytearray_read_scalar(
        ba: ptr,
        off: i64,
        out: ptr,
        total_size: i64,
        field_off: i64,
        width: i64,
        exact: i32,
) -> i32:
    """Cold `PyCriticalSection`-protected scalar `bytearray` read for `StructUnpackByteArray`."""

    if unlikely(BA_VALID == 0):
        return 0
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, ba)
    sz: i64 = load_i64(ba, BA_SIZE_OFF)
    ok: i32 = 0
    eff: i64 = 0
    if exact != 0:
        if likely(sz == total_size):
            ok = 1
    else:
        lim: i64 = sz - total_size
        if likely(lim >= 0):
            if off < 0:
                off += sz
            if likely(u64(off) <= u64(lim)):
                eff = off
                ok = 1
    if likely(ok != 0):
        src: ptr = load_ptr(ba, BA_START_OFF) + eff + field_off
        raw: u64 = u64(0)
        if width == 1:
            raw = u64(load_u8(src, 0))
        elif width == 2:
            raw = u64(load_u16(src, 0))
        elif width == 4:
            raw = u64(load_u32(src, 0))
        else:
            raw = load_u64(src, 0)
        store_u64(out, 0, raw)
    cpy.PyCriticalSection_End(cs)
    return ok


##


def register(reg: StubRegistry) -> None:
    reg.register('ll_unbox_i64_exact', ll_unbox_i64_exact)
    reg.register('ll_unbox_u64_exact', ll_unbox_u64_exact)
    reg.register('ll_bytearray_write_buf', ll_bytearray_write_buf)
    reg.register('ll_bytearray_read_scalar', ll_bytearray_read_scalar)
