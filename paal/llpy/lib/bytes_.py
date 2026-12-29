"""Pure-Python MIR intrinsics for `str`, `bytes`, and `bytearray` indexing, slicing, and concatenation."""
import typing as ta

from ...cpy.layout import bytearray_layout
from ..layouts import LL
from ..layouts import OBJ
from ..layouts import PyBytes
from ..layouts import PyObj
from ..layouts import PyUnicode
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_u8_relaxed
from ..types import atomic_store_i64_relaxed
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
from ..types import mir_fn
from ..types import mir_inline
from ..types import mutex_trylock
from ..types import mutex_unlock
from ..types import ptr
from ..types import stack_alloc
from ..types import store_u8
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout & type constants


OB_MUTEX_OFF: int = LL['ob_mutex_offset']
CS_SIZE: int = LL['critical_section_size']
ASCII_OBJECT_SIZE: int = OBJ.ascii_object_size
ASCII_STRINGS_ADDR: int = OBJ.ascii_strings_addr
ASCII_STRINGS_STRIDE: int = OBJ.ascii_strings_stride
UNICODE_COMPACT_SIZE: int = LL['unicode_compact_size']
UNICODE_COMPACT_BIT: int = LL['unicode_compact_bit']
UNICODE_ASCII_BIT: int = LL['unicode_ascii_bit']
UNICODE_COMPACT_ASCII_MASK: int = OBJ.unicode_compact_ascii_mask
UNICODE_COMPACT_ASCII_VALUE: int = OBJ.unicode_compact_ascii_value
UNICODE_KIND_MASK: int = LL['unicode_kind_mask']
UNICODE_KIND_1BYTE: int = LL['unicode_kind_1byte']
UNICODE_KIND_2BYTE: int = LL['unicode_kind_2byte']
UNICODE_KIND_4BYTE: int = LL['unicode_kind_4byte']
EMPTY_STR_ADDR: int = id('')
EMPTY_BYTES_ADDR: int = id(b'')
BYTES_SVAL_OFF: int = LL['bytes_sval_offset']
PY_SSIZE_T_MAX: int = ScalarInt((1 << 63) - 1)
_BA_LAY = bytearray_layout()
BA_VALID: int = 1 if _BA_LAY.valid else 0
BA_SIZE_OFF: int = _BA_LAY.ob_size_offset
BA_ALLOC_OFF: int = _BA_LAY.ob_alloc_offset
BA_BYTES_OFF: int = _BA_LAY.ob_bytes_offset
BA_START_OFF: int = _BA_LAY.ob_start_offset
BA_EXPORTS_OFF: int = _BA_LAY.ob_exports_offset


##
# Inline helpers & stubs


# cpy: Objects/unicodeobject.c:unicode_getitem, Include/cpython/unicodeobject.h:PyASCIIObject
@mir_inline
def str_item_fast_inline(s: ptr, idx: i64) -> ptr:
    u = PyUnicode(s)
    if unlikely(u64(idx) >= u64(u.length)):
        return NULL
    st: u32 = u.state
    if (st & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE:
        ch: i64 = i64(load_u8(s + ASCII_OBJECT_SIZE, idx))
        return ASCII_STRINGS_ADDR + ch * ASCII_STRINGS_STRIDE

    if (st & UNICODE_COMPACT_BIT) != u32(0):
        kind: u32 = st & UNICODE_KIND_MASK
        ch2: u32 = u32(256)
        if kind == UNICODE_KIND_1BYTE:
            ch2 = u32(load_u8(s + UNICODE_COMPACT_SIZE, idx))

        elif kind == UNICODE_KIND_2BYTE:
            ch2 = u32(load_u16(s + UNICODE_COMPACT_SIZE, idx * 2))

        elif kind == UNICODE_KIND_4BYTE:
            ch2 = load_u32(s + UNICODE_COMPACT_SIZE, idx * 4)

        if ch2 < u32(128):
            return ASCII_STRINGS_ADDR + i64(ch2) * ASCII_STRINGS_STRIDE

    return NULL


# cpy: Objects/bytesobject.c:bytes_item, Objects/bytesobject.c:bytes_subscript
@mir_inline
def bytes_item_inline(b_obj: ptr, idx: i64) -> i64:
    b = PyBytes(b_obj)
    sz: i64 = b.ob_size
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        return -1
    return i64(b.ob_sval[idx])


# cpy: Objects/bytearrayobject.c:bytearray_subscript_lock_held
# cpy: Include/cpython/bytearrayobject.h:PyByteArrayObject
@mir_inline
def bytearray_item_inline(ba: ptr, idx: i64, tid: u64) -> i64:
    """
    Free-threaded inline `bytearray[idx]`: returns `0..255` on hit, `-1` on out-of-bounds (leave),
    or `-2` on lock contention / unavailable layout (cold fallback to `ll_bytearray_item`).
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
        if idx < 0:
            idx += sz0
        if unlikely(u64(idx) >= u64(sz0)):
            return -1
        return i64(load_u8(load_ptr(ba, BA_START_OFF), idx))

    if unlikely(not mutex_trylock(ba)):
        return -2
    sz: i64 = load_i64(ba, BA_SIZE_OFF)
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        mutex_unlock(ba)
        return -1
    val: i64 = i64(load_u8(load_ptr(ba, BA_START_OFF), idx))
    mutex_unlock(ba)
    return val


# cpy: Objects/bytearrayobject.c:bytearray_setitem_lock_held
# cpy: Include/cpython/bytearrayobject.h:PyByteArrayObject
@mir_inline
def bytearray_store_inline(ba: ptr, idx: i64, val: i64, tid: u64) -> i32:
    """
    Free-threaded inline `bytearray[idx] = val`: returns `1` on hit, `-1` on out-of-bounds or
    `val` outside `0..255` (leave), or `-2` on lock contention / unavailable layout (cold fallback).
    """

    if unlikely(u64(val) >= u64(256)):
        return -1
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
        if idx < 0:
            idx += sz0
        if unlikely(u64(idx) >= u64(sz0)):
            return -1
        store_u8(load_ptr(ba, BA_START_OFF), idx, u8(val))
        return 1

    if unlikely(not mutex_trylock(ba)):
        return -2
    sz: i64 = load_i64(ba, BA_SIZE_OFF)
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        mutex_unlock(ba)
        return -1
    store_u8(load_ptr(ba, BA_START_OFF), idx, u8(val))
    mutex_unlock(ba)
    return 1


# cpy: Objects/unicodeobject.c:unicode_getitem, Python/bltinmodule.c:builtin_ord
@mir_inline
def str_ord_item_inline(s: ptr, idx: i64) -> i64:
    u = PyUnicode(s)
    sz: i64 = u.length
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        return -1

    st: u32 = u.state
    if likely((st & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE):
        return i64(load_u8(s + ASCII_OBJECT_SIZE, idx))

    data: ptr = (s + UNICODE_COMPACT_SIZE) if (st & UNICODE_COMPACT_BIT) != u32(0) else u.data_any
    kind: u32 = st & UNICODE_KIND_MASK
    if kind == UNICODE_KIND_1BYTE:
        return i64(load_u8(data, idx))

    if kind == UNICODE_KIND_2BYTE:
        return i64(load_u16(data, idx * 2))

    return i64(load_u32(data, idx * 4))


# cpy: Objects/longobject.c:int_from_bytes_impl, Objects/longobject.c:_PyLong_FromByteArray
@mir_inline
def bytes_to_int_inline(b_obj: ptr, big_endian: bool_) -> i64:
    n: i64 = PyBytes(b_obj).ob_size
    if unlikely(u64(n) > u64(7)):
        return -1

    data: ptr = b_obj + BYTES_SVAL_OFF
    acc: i64 = 0
    if big_endian:
        i: i64 = 0
        while i < n:
            acc = (acc << 8) | i64(load_u8(data, i))
            i += 1
    else:
        i2: i64 = n - 1
        while i2 >= 0:
            acc = (acc << 8) | i64(load_u8(data, i2))
            i2 -= 1

    return acc


# cpy: Objects/longobject.c:_PyLong_FromByteArray, Objects/sliceobject.c:PySlice_AdjustIndices
@mir_inline
def bytes_slice_to_int_inline(b_obj: ptr, start: i64, stop: i64, none_mask: i32, big_endian: bool_) -> i64:
    n: i64 = PyBytes(b_obj).ob_size
    lo: i64 = 0 if (none_mask & 1) != 0 else start
    hi: i64 = n if (none_mask & 2) != 0 else stop

    if lo < 0:
        lo += n
        if lo < 0:
            lo = 0

    elif lo > n:
        lo = n

    if hi < 0:
        hi += n
        if hi < 0:
            hi = 0

    elif hi > n:
        hi = n

    cnt: i64 = hi - lo
    if cnt <= 0:
        return 0
    if unlikely(cnt > 7):
        return -1

    data: ptr = b_obj + BYTES_SVAL_OFF + lo
    acc: i64 = 0
    if big_endian:
        i: i64 = 0
        while i < cnt:
            acc = (acc << 8) | i64(load_u8(data, i))
            i += 1
    else:
        i2: i64 = cnt - 1
        while i2 >= 0:
            acc = (acc << 8) | i64(load_u8(data, i2))
            i2 -= 1

    return acc


# cpy: Objects/unicodeobject.c:unicode_getitem, Objects/unicodeobject.c:unicode_subscript
@mir_fn
def ll_str_item(s: ptr, idx: i64) -> ptr:
    u = PyUnicode(s)
    sz: i64 = u.length
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        return NULL
    st: u32 = u.state
    data: ptr = NULL
    if (st & UNICODE_COMPACT_BIT) != 0:
        if (st & UNICODE_ASCII_BIT) != 0:
            data = s + ASCII_OBJECT_SIZE
        else:
            data = s + UNICODE_COMPACT_SIZE
    else:
        data = u.data_any

    kind: u32 = st & UNICODE_KIND_MASK
    ch: u32 = 0
    if kind == UNICODE_KIND_1BYTE:
        ch = u32(load_u8(data, idx))

    elif kind == UNICODE_KIND_2BYTE:
        ch = u32(load_u16(data, idx * 2))

    else:
        ch = load_u32(data, idx * 4)

    if ch < 128:
        return ASCII_STRINGS_ADDR + i64(ch) * ASCII_STRINGS_STRIDE
    made: ptr = cpy.PyUnicode_FromOrdinal(i32(ch))
    if unlikely(made == NULL):
        cpy.PyErr_Clear()
    return made


# cpy: Objects/unicodeobject.c:PyUnicode_Substring, Objects/unicodeobject.c:_PyUnicode_BinarySlice
@mir_fn
def ll_str_slice(s: ptr, start: i64, stop: i64) -> ptr:
    u = PyUnicode(s)
    n: i64 = u.length
    if start < 0:
        start += n
        if start < 0:
            start = 0

    elif start > n:
        start = n

    if stop < 0:
        stop += n
        if stop < 0:
            stop = 0

    elif stop > n:
        stop = n

    if stop <= start:
        return EMPTY_STR_ADDR

    if start == 0 and stop == n:
        cpy.Py_IncRef(s)
        return s

    if likely((u.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
        src: ptr = s + ASCII_OBJECT_SIZE + start
        nlen: i64 = stop - start
        if nlen == 1:
            return ASCII_STRINGS_ADDR + i64(load_u8(src, 0)) * ASCII_STRINGS_STRIDE

        out: ptr = cpy.PyUnicode_New(nlen, i32(127))
        if unlikely(out == NULL):
            return NULL
        dst: ptr = out + ASCII_OBJECT_SIZE
        if nlen <= 16:
            j: i64 = 0
            while j < nlen:
                store_u8(dst, j, load_u8(src, j))
                j += 1
        else:
            cpy.memcpy(dst, src, u64(nlen))
        return out

    return cpy.PyUnicode_Substring(s, start, stop)


# cpy: Objects/bytesobject.c:bytes_subscript, Objects/sliceobject.c:PySlice_AdjustIndices
@mir_fn
def ll_bytes_slice(b: ptr, start: i64, stop: i64, none_mask: i32) -> ptr:
    n: i64 = PyBytes(b).ob_size
    lo: i64 = 0 if (none_mask & 1) != 0 else start
    hi: i64 = n if (none_mask & 2) != 0 else stop

    if lo < 0:
        lo += n
        if lo < 0:
            lo = 0

    elif lo > n:
        lo = n

    if hi < 0:
        hi += n
        if hi < 0:
            hi = 0

    elif hi > n:
        hi = n

    if hi <= lo:
        return EMPTY_BYTES_ADDR

    if lo == 0 and hi == n:
        cpy.Py_IncRef(b)
        return b

    return cpy.PyBytes_FromStringAndSize(b + BYTES_SVAL_OFF + lo, hi - lo)


# cpy: Objects/bytesobject.c:bytes_compare_eq
@mir_fn
def ll_bytes_eq(a: ptr, b: ptr) -> i32:
    if a == b:
        return 1
    n: i64 = PyBytes(a).ob_size
    if n != PyBytes(b).ob_size:
        return 0
    if n == 0:
        return 1
    return 1 if cpy.memcmp(a + BYTES_SVAL_OFF, b + BYTES_SVAL_OFF, u64(n)) == 0 else 0


# cpy: Objects/bytesobject.c:_PyBytes_Concat
@mir_fn
def ll_bytes_concat(a: ptr, b: ptr) -> ptr:
    na: i64 = PyBytes(a).ob_size
    nb: i64 = PyBytes(b).ob_size
    if na == 0:
        cpy.Py_IncRef(b)
        return b

    if nb == 0:
        cpy.Py_IncRef(a)
        return a

    if unlikely(na > PY_SSIZE_T_MAX - nb):
        return NULL
    out: ptr = cpy.PyBytes_FromStringAndSize(NULL, na + nb)
    if unlikely(out == NULL):
        return NULL
    dst: ptr = out + BYTES_SVAL_OFF
    cpy.memcpy(dst, a + BYTES_SVAL_OFF, u64(na))
    cpy.memcpy(dst + na, b + BYTES_SVAL_OFF, u64(nb))
    return out


# cpy: Objects/bytesobject.c:_PyBytes_Concat
@mir_fn
def ll_bytes_concat3(a: ptr, b: ptr, c: ptr) -> ptr:
    na: i64 = PyBytes(a).ob_size
    nb: i64 = PyBytes(b).ob_size
    nc: i64 = PyBytes(c).ob_size
    if unlikely(na > PY_SSIZE_T_MAX - nb):
        return NULL
    nab: i64 = na + nb
    if unlikely(nab > PY_SSIZE_T_MAX - nc):
        return NULL
    total: i64 = nab + nc
    if total == 0:
        return EMPTY_BYTES_ADDR

    out: ptr = cpy.PyBytes_FromStringAndSize(NULL, total)
    if unlikely(out == NULL):
        return NULL
    dst: ptr = out + BYTES_SVAL_OFF
    if na > 0:
        cpy.memcpy(dst, a + BYTES_SVAL_OFF, u64(na))
    if nb > 0:
        cpy.memcpy(dst + na, b + BYTES_SVAL_OFF, u64(nb))
    if nc > 0:
        cpy.memcpy(dst + nab, c + BYTES_SVAL_OFF, u64(nc))
    return out


# cpy: Objects/bytesobject.c:_PyBytes_Concat, Objects/stringlib/join.h:bytes_join_lock_held
@mir_fn
def ll_bytes_join_arr(items: ptr, n: i64) -> ptr:
    total: i64 = 0
    i: i64 = 0
    while i < n:
        it: ptr = load_ptr(items, i * 8)
        sz: i64 = PyBytes(it).ob_size
        if unlikely(sz > PY_SSIZE_T_MAX - total):
            return NULL
        total += sz
        i += 1

    if total == 0:
        return EMPTY_BYTES_ADDR

    out: ptr = cpy.PyBytes_FromStringAndSize(NULL, total)
    if unlikely(out == NULL):
        return NULL

    dst: ptr = out + BYTES_SVAL_OFF
    i = 0
    while i < n:
        it2: ptr = load_ptr(items, i * 8)
        sz2: i64 = PyBytes(it2).ob_size
        if sz2 > 0:
            if sz2 <= 8:
                k: i64 = 0
                src: ptr = it2 + BYTES_SVAL_OFF
                while k < sz2:
                    store_u8(dst, k, load_u8(src, k))
                    k += 1
            else:
                cpy.memcpy(dst, it2 + BYTES_SVAL_OFF, u64(sz2))
            dst += sz2
        i += 1

    return out


# cpy: Objects/bytearrayobject.c:bytearray_iconcat_lock_held, Objects/bytearrayobject.c:bytearray_iconcat
@mir_fn
def ll_bytearray_iadd_bytes(ba: ptr, b: ptr) -> i32:
    nb: i64 = PyBytes(b).ob_size
    if nb == 0:
        return 1

    if BA_VALID != 0:
        cs: ptr = stack_alloc(CS_SIZE)
        cpy.PyCriticalSection_Begin(cs, ba)
        exports: i64 = load_i64(ba, BA_EXPORTS_OFF)
        if likely(exports == 0):
            old: i64 = load_i64(ba, BA_SIZE_OFF)
            alloc: i64 = load_i64(ba, BA_ALLOC_OFF)
            base: ptr = load_ptr(ba, BA_BYTES_OFF)
            start: ptr = load_ptr(ba, BA_START_OFF)
            if likely(base != NULL and start != NULL):
                head: i64 = i64(start) - i64(base)
                avail: i64 = alloc - head
                if likely(head >= 0 and nb < avail - old):
                    dst: ptr = start + old
                    src: ptr = b + BYTES_SVAL_OFF
                    if likely(nb <= 16):
                        j: i64 = 0
                        while j < nb:
                            store_u8(dst, j, load_u8(src, j))
                            j += 1
                    else:
                        cpy.memcpy(dst, src, u64(nb))

                    new_sz: i64 = old + nb
                    store_u8(start, new_sz, u8(0))
                    atomic_store_i64_relaxed(ba, BA_SIZE_OFF, new_sz)
                    cpy.PyCriticalSection_End(cs)
                    return 1

        cpy.PyCriticalSection_End(cs)

    res: ptr = cpy.PyNumber_InPlaceAdd(ba, b)
    if unlikely(res == NULL):
        return 0
    cpy.Py_DecRef(res)
    return 1


# cpy: Objects/bytearrayobject.c:PyByteArray_FromStringAndSize
@mir_fn
def ll_bytearray_new_zero(n: i64) -> ptr:
    if unlikely(n < 0 or BA_VALID == 0):
        return NULL
    if n == 0:
        res0: ptr = cpy.PyByteArray_FromStringAndSize(ptr(EMPTY_BYTES_ADDR) + BYTES_SVAL_OFF, 0)
        if unlikely(res0 == NULL):
            cpy.PyErr_Clear()
        return res0
    res: ptr = cpy.PyByteArray_FromStringAndSize(NULL, n)
    if unlikely(res == NULL):
        cpy.PyErr_Clear()
        return NULL
    cpy.memset(load_ptr(res, BA_START_OFF), i32(0), u64(n))
    return res


# cpy: Objects/bytesobject.c:PyBytes_FromStringAndSize
@mir_fn
def ll_bytes_new_zero(n: i64) -> ptr:
    if unlikely(n < 0):
        return NULL
    if n == 0:
        return EMPTY_BYTES_ADDR
    res: ptr = cpy.PyBytes_FromStringAndSize(NULL, n)
    if unlikely(res == NULL):
        cpy.PyErr_Clear()
        return NULL
    cpy.memset(res + BYTES_SVAL_OFF, i32(0), u64(n))
    return res


# cpy: Objects/bytearrayobject.c:PyByteArray_Resize, Python/critical_section.c:_PyCriticalSection_BeginSlow
@mir_fn
def ll_bytearray_extend_zero(ba: ptr, n: i64) -> i32:
    if unlikely(n < 0 or BA_VALID == 0):
        return 0
    if n == 0:
        return 1
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, ba)
    exports: i64 = load_i64(ba, BA_EXPORTS_OFF)
    if unlikely(exports != 0):
        cpy.PyCriticalSection_End(cs)
        return 0
    old: i64 = load_i64(ba, BA_SIZE_OFF)
    if unlikely(n > PY_SSIZE_T_MAX - old):
        cpy.PyCriticalSection_End(cs)
        return 0
    new_sz: i64 = old + n
    alloc: i64 = load_i64(ba, BA_ALLOC_OFF)
    base: ptr = load_ptr(ba, BA_BYTES_OFF)
    start: ptr = load_ptr(ba, BA_START_OFF)
    if likely(base != NULL and start != NULL):
        head: i64 = i64(start) - i64(base)
        avail: i64 = alloc - head
        if likely(head >= 0 and n < avail - old):
            cpy.memset(start + old, i32(0), u64(n))
            store_u8(start, new_sz, u8(0))
            atomic_store_i64_relaxed(ba, BA_SIZE_OFF, new_sz)
            cpy.PyCriticalSection_End(cs)
            return 1
    if unlikely(cpy.PyByteArray_Resize(ba, new_sz) < i32(0)):
        cpy.PyErr_Clear()
        cpy.PyCriticalSection_End(cs)
        return 0
    cpy.memset(load_ptr(ba, BA_START_OFF) + old, i32(0), u64(n))
    cpy.PyCriticalSection_End(cs)
    return 1


# cpy: Objects/bytearrayobject.c:bytearray_subscript_lock_held, Objects/bytearrayobject.c:bytearray_subscript
@mir_fn
def ll_bytearray_item(ba: ptr, idx: i64) -> i64:
    if unlikely(BA_VALID == 0):
        return -1
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, ba)
    sz: i64 = load_i64(ba, BA_SIZE_OFF)
    if idx < 0:
        idx += sz
    out: i64 = -1
    if likely(u64(idx) < u64(sz)):
        out = i64(load_u8(load_ptr(ba, BA_START_OFF), idx))
    cpy.PyCriticalSection_End(cs)
    return out


# cpy: Objects/bytearrayobject.c:bytearray_setitem_lock_held, Objects/bytearrayobject.c:bytearray_setitem
@mir_fn
def ll_bytearray_store(ba: ptr, idx: i64, val: i64) -> i32:
    if unlikely(u64(val) >= u64(256) or BA_VALID == 0):
        return 0
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, ba)
    sz: i64 = load_i64(ba, BA_SIZE_OFF)
    if idx < 0:
        idx += sz
    ok: i32 = 0
    if likely(u64(idx) < u64(sz)):
        store_u8(load_ptr(ba, BA_START_OFF), idx, u8(val))
        ok = 1
    cpy.PyCriticalSection_End(cs)
    return ok


# cpy: Objects/bytearrayobject.c:bytearray_subscript_lock_held, Objects/sliceobject.c:PySlice_AdjustIndices
@mir_fn
def ll_bytearray_slice(ba: ptr, start: i64, stop: i64, none_mask: i32) -> ptr:
    if unlikely(BA_VALID == 0):
        return NULL
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, ba)
    n: i64 = load_i64(ba, BA_SIZE_OFF)
    lo: i64 = 0 if (none_mask & 1) != 0 else start
    hi: i64 = n if (none_mask & 2) != 0 else stop
    if lo < 0:
        lo += n
        if lo < 0:
            lo = 0

    elif lo > n:
        lo = n

    if hi < 0:
        hi += n
        if hi < 0:
            hi = 0

    elif hi > n:
        hi = n

    cnt: i64 = hi - lo
    if cnt <= 0:
        res: ptr = cpy.PyByteArray_FromStringAndSize(ptr(EMPTY_BYTES_ADDR) + BYTES_SVAL_OFF, 0)
    else:
        res = cpy.PyByteArray_FromStringAndSize(load_ptr(ba, BA_START_OFF) + lo, cnt)
    cpy.PyCriticalSection_End(cs)
    if unlikely(res == NULL):
        cpy.PyErr_Clear()
    return res


# cpy: Objects/unicodeobject.c:unicode_repeat
@mir_fn
def ll_str_repeat(s: ptr, n: i64) -> ptr:
    if n <= 0:
        return EMPTY_STR_ADDR
    u = PyUnicode(s)
    slen: i64 = u.length
    if slen == 0:
        return EMPTY_STR_ADDR
    if n == 1:
        cpy.Py_IncRef(s)
        return s
    if (
            likely(slen == 1 and n <= 4096) and
            likely((u.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE)
    ):
        ch: i32 = i32(load_u8(s + ASCII_OBJECT_SIZE, 0))
        out: ptr = cpy.PyUnicode_New(n, i32(127))
        if unlikely(out == NULL):
            cpy.PyErr_Clear()
            return NULL
        cpy.memset(out + ASCII_OBJECT_SIZE, ch, u64(n))
        return out
    res: ptr = cpy.PySequence_Repeat(s, n)
    if unlikely(res == NULL):
        cpy.PyErr_Clear()
    return res


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_str_item', ll_str_item)
    reg.register('ll_str_slice', ll_str_slice)
    reg.register('ll_str_repeat', ll_str_repeat)
    reg.register('ll_bytes_slice', ll_bytes_slice)
    reg.register('ll_bytes_eq', ll_bytes_eq)
    reg.register('ll_bytes_concat', ll_bytes_concat)
    reg.register('ll_bytes_concat3', ll_bytes_concat3)
    reg.register('ll_bytes_join_arr', ll_bytes_join_arr)
    reg.register('ll_bytearray_iadd_bytes', ll_bytearray_iadd_bytes)
    reg.register('ll_bytearray_new_zero', ll_bytearray_new_zero)
    reg.register('ll_bytes_new_zero', ll_bytes_new_zero)
    reg.register('ll_bytearray_extend_zero', ll_bytearray_extend_zero)
    reg.register('ll_bytearray_item', ll_bytearray_item)
    reg.register('ll_bytearray_store', ll_bytearray_store)
    reg.register('ll_bytearray_slice', ll_bytearray_slice)
