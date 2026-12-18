"""
Pure-Python MIR intrinsics for sequences (`tuple`, `list`, `str`, `bytes`, `array.array`, `len`).

Replaces `paal_tuple_item`, `paal_list_item`, `paal_str_item`, `paal_bytes_item`, `paal_str_slice`, `paal_bytes_eq`,
`paal_bytes_concat`, `paal_list_slice`, `paal_list_repeat`, `paal_list_extend_seq`, `paal_list_viter_next`,
`paal_list_append_steal`, `paal_fast_len`, `paal_array_get_double`, `paal_array_set_double`, `paal_array_get_int`,
`paal_array_set_int`, `paal_store_subscr_list_int`, `paal_store_subscr_list_int_keep`, and `paal_unpack_list` from
`helpers.cc`.
"""
import array
import ctypes as ct

from ...cpy.layout import array_layout
from ...cpy.layout import bytearray_layout
from ..compiler import StubRegistry
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import PyBuffer
from ..layouts import PyBytes
from ..layouts import PyDict
from ..layouts import PyFloat
from ..layouts import PyList
from ..layouts import PyMemoryView
from ..layouts import PyObj
from ..layouts import PySet
from ..layouts import PyTuple
from ..layouts import PyType
from ..layouts import PyUnicode
from ..layouts import PyVarObj
from ..types import NULL
from ..types import atomic_load_i64_relaxed
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_ptr_relaxed
from ..types import atomic_load_u8_relaxed
from ..types import atomic_load_u32_relaxed
from ..types import atomic_load_u64_relaxed
from ..types import atomic_store_i64_relaxed
from ..types import atomic_store_ptr_release
from ..types import bool_
from ..types import call_ptr
from ..types import cpy
from ..types import decref
from ..types import f64
from ..types import i8
from ..types import i16
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import likely
from ..types import load_f64
from ..types import load_i8
from ..types import load_i16
from ..types import load_i32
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
from ..types import sr
from ..types import sr_as_obj_steal
from ..types import sr_borrow
from ..types import sr_new
from ..types import sr_steal
from ..types import sr_try_new_compare_strong
from ..types import stack_alloc
from ..types import store_f64
from ..types import store_i8
from ..types import store_i16
from ..types import store_i32
from ..types import store_i64
from ..types import store_ptr
from ..types import store_sr
from ..types import store_u8
from ..types import store_u16
from ..types import store_u32
from ..types import stub_call
from ..types import u8
from ..types import u16
from ..types import u32
from ..types import u64
from ..types import unlikely
from .ints import try_int64
from .mappings import INTERP_THREADS_HEAD_ADDR
from .mappings import INTERP_THREADS_HEAD_OFF
from .mappings import ST_HEAD_ADDR
from .mappings import TSTATE_INTERP_OFF
from .runtime import paal_sr_new


##
# Layout & type constants


LIST_TYPE_ADDR: int = OBJ.list_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
TUPLE_ITEMS_OFF: int = OBJ.tuple_items_offset
BYTES_TYPE_ADDR: int = OBJ.bytes_type_addr
BYTEARRAY_TYPE_ADDR: int = OBJ.bytearray_type_addr
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
INT_TYPE_ADDR: int = LONG['int_type_addr']
FLOAT_TYPE_ADDR: int = LL['float_type_addr']
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
NONE_TYPE_ADDR: int = OBJ.none_type_addr
COMPLEX_TYPE_ADDR: int = LL['complex_type_addr']
RANGE_TYPE_ADDR: int = LL['range_type_addr']
RANGEITER_TYPE_ADDR: int = OBJ.rangeiter_type_addr
STRUCT_DEALLOC_POD_ADDR: int = LL['struct_dealloc_pod_addr']
FALSE_ADDR: int = LL['false_addr']
NONE_ADDR: int = LL['none_addr']
DICT_TYPE_ADDR: int = OBJ.dict_type_addr
FROZENDICT_TYPE_ADDR: int = OBJ.frozendict_type_addr
SET_TYPE_ADDR: int = LL['set_type_addr']
FROZENSET_TYPE_ADDR: int = LL['frozenset_type_addr']
MEMORYVIEW_TYPE_ADDR: int = LL['memoryview_type_addr']

OB_MUTEX_OFF: int = LL['ob_mutex_offset']
OB_TID_OFF: int = OBJ.ob_tid_offset
OB_REF_LOCAL_OFF: int = OBJ.ob_ref_local_offset
OB_REF_SHARED_OFF: int = OBJ.ob_ref_shared_offset
CS_SIZE: int = LL['critical_section_size']
GC_BITS_SHARED: int = OBJ.gc_bits_shared
IMMORTAL_LOCAL: int = OBJ.immortal_refcnt_local
LIST_ITEMS_OFF: int = OBJ.list_items_offset
STACKREF_NULL: int = OBJ.stackref_null
LIST_SQ_REPEAT: int = LL['list_sq_repeat_addr']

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
EMPTY_TUPLE_ADDR: int = id(())
TPFLAGS_HAVE_GC: int = LL['tpflags_have_gc']
TPFLAGS_HEAPTYPE: int = ROTE['tpflags_heaptype']
TSTATE_REFCOUNTS_SIZE_OFF: int = LL['tstate_refcounts_size_offset']
HEAPTYPE_UNIQUE_ID_OFF: int = LL['heaptype_unique_id_offset']

BYTES_SVAL_OFF: int = LL['bytes_sval_offset']
PY_SSIZE_T_MAX: int = (1 << 63) - 1

_BA_LAY = bytearray_layout()
BA_VALID: int = 1 if _BA_LAY.valid else 0
BA_SIZE_OFF: int = _BA_LAY.ob_size_offset
BA_ALLOC_OFF: int = _BA_LAY.ob_alloc_offset
BA_BYTES_OFF: int = _BA_LAY.ob_bytes_offset
BA_START_OFF: int = _BA_LAY.ob_start_offset
BA_EXPORTS_OFF: int = _BA_LAY.ob_exports_offset

_ARR_LAY = array_layout()
ARR_VALID: int = 1 if _ARR_LAY.valid else 0
ARR_SIZE_OFF: int = _ARR_LAY.ob_size_offset
ARR_ITEM_OFF: int = _ARR_LAY.ob_item_offset
ARR_ALLOC_OFF: int = _ARR_LAY.allocated_offset
ARR_DESCR_OFF: int = _ARR_LAY.ob_descr_offset
ARR_EXPORTS_OFF: int = _ARR_LAY.ob_exports_offset
ARR_DESCR_TC_OFF: int = _ARR_LAY.descr_typecode_offset
ARRAY_TYPE_ADDR: int = id(array.array)


def _probe_array_append_meth() -> int:
    ml = ct.c_void_p.from_address(id(array.array.append) + OBJ.method_descr_method_offset).value or 0
    if not ml:
        return 0
    flags = ct.c_int.from_address(ml + OBJ.methoddef_flags_offset).value
    if flags != OBJ.meth_o:
        return 0
    return ct.c_void_p.from_address(ml + OBJ.methoddef_meth_offset).value or 0


ARRAY_APPEND_METH: int = _probe_array_append_meth()

PYBUFFER_SIZE: int = LL['pybuffer_size']
PYBUF_FORMAT: int = LL['pybuf_format']
PYBUF_WRITABLE: int = LL['pybuf_writable']
MEMORYVIEW_RELEASED_FLAG: int = LL['memoryview_released_flag']

SIZEOF_INT: int = LL['sizeof_int']
SIZEOF_LONG: int = LL['sizeof_long']
SIZEOF_LONGLONG: int = LL['sizeof_longlong']
SIZEOF_SHORT: int = LL['sizeof_short']
INT_MIN: int = LL['int_min']
INT_MAX: int = LL['int_max']
LONG_MIN: int = LL['long_min']
LONG_MAX: int = LL['long_max']
COMPACT_INT_LIMIT: int = 1 << 59

CH_d: int = ord('d')
CH_i: int = ord('i')
CH_l: int = ord('l')
CH_q: int = ord('q')
CH_h: int = ord('h')
CH_b: int = ord('b')
CH_B: int = ord('B')
CH_H: int = ord('H')
CH_I: int = ord('I')


##
# Inline hot-path indexing helpers (emitted straight into caller MIR with zero C calls)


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


# cpy: Objects/tupleobject.c:tuple_item, Objects/tupleobject.c:tuple_subscript
@mir_inline
def tuple_item_inline(tup: ptr, idx: i64) -> ptr:
    t = PyTuple(tup)
    sz: i64 = t.ob_size
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        return NULL
    return t.ob_item[idx]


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


# cpy: none (PAAL single-threaded gate; reads PyInterpreterState.threads)
@mir_inline
def _st_fast_global() -> bool_:
    st: ptr = atomic_load_ptr_acquire(ST_HEAD_ADDR)
    return st != NULL and atomic_load_ptr_relaxed(INTERP_THREADS_HEAD_ADDR) == st


# cpy: none (PAAL single-threaded gate; reads PyInterpreterState.threads)
@mir_inline
def _st_fast_ts(tstate: ptr) -> bool_:
    st: ptr = atomic_load_ptr_acquire(ST_HEAD_ADDR)
    return st != NULL and atomic_load_ptr_relaxed(load_ptr(tstate, TSTATE_INTERP_OFF), INTERP_THREADS_HEAD_OFF) == st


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
            o.ob_ref_local == u32(1)
            and o.ob_tid == tid
            and o.ob_ref_shared == 0
            and atomic_load_u8_relaxed(ba, OB_MUTEX_OFF) == u8(0)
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
            o.ob_ref_local == u32(1)
            and o.ob_tid == tid
            and o.ob_ref_shared == 0
            and atomic_load_u8_relaxed(ba, OB_MUTEX_OFF) == u8(0)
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


# cpy: Objects/listobject.c:_PyList_GetItemRefNoLock, Include/internal/pycore_object.h:_Py_TryIncrefFast
@mir_inline
def list_item_fast_inline(lst: ptr, idx: i64, tid: u64) -> sr:
    """
    Free-threaded lock-free inline fast path matching CPython 3.15t `list_get_item_ref` + `_Py_TryIncrefFast`:
    works identically under single- and multi-threaded execution (no `ST_HEAD_ADDR` single-threaded gate).
    Returns `sr_borrow(obj)` for immortal elements (zero incref & zero Close) and `sr_steal(obj)` for
    thread-local elements; falls back to `ll_list_item` (`STACKREF_NULL`) only for cross-thread elements or OOB.
    """

    l_obj = PyList(lst)
    if unlikely(l_obj.ob_tid != tid and (l_obj.ob_gc_bits & GC_BITS_SHARED) == 0):
        return sr(STACKREF_NULL)
    sz: i64 = l_obj.ob_size
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        return sr(STACKREF_NULL)
    items: ptr = atomic_load_ptr_acquire(lst + LIST_ITEMS_OFF)
    if unlikely(items == NULL):
        return sr(STACKREF_NULL)
    cap: i64 = load_i64(items, -8)
    if unlikely(u64(idx) >= u64(cap)):
        return sr(STACKREF_NULL)
    obj: ptr = atomic_load_ptr_acquire(items + idx * 8)
    if unlikely(obj == NULL):
        return sr(STACKREF_NULL)
    o = PyObj(obj)
    nxt: u32 = o.ob_ref_local + u32(1)
    if nxt == u32(0):
        return sr_borrow(obj)
    if likely(o.ob_tid == tid):
        o.ob_ref_local = nxt
        return sr_steal(obj)
    return sr(STACKREF_NULL)


# cpy: Objects/listobject.c:list_ass_item_lock_held, Objects/listobject.c:list_ass_subscript_lock_held
@mir_inline
def list_store_local_inline(lst: ptr, idx: i64, val: sr, tstate: ptr, tid: u64) -> ptr:
    l_obj = PyList(lst)
    if (
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
            and (
                (l_obj.ob_ref_local == u32(1) and l_obj.ob_tid == tid and l_obj.ob_ref_shared == 0)
                or _st_fast_ts(tstate)
            )
    ):
        sz0: i64 = l_obj.ob_size
        if idx < 0:
            idx += sz0
        if unlikely(u64(idx) >= u64(sz0)):
            return NULL
        slot0: ptr = l_obj.ob_item + idx * 8
        old0: ptr = load_ptr(slot0)
        store_ptr(slot0, sr_as_obj_steal(val, tid))
        return old0

    if unlikely(not mutex_trylock(lst)):
        return NULL
    sz: i64 = l_obj.ob_size
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        mutex_unlock(lst)
        return NULL
    slot: ptr = l_obj.ob_item + idx * 8
    old: ptr = load_ptr(slot)
    atomic_store_ptr_release(slot, sr_as_obj_steal(val, tid))
    mutex_unlock(lst)
    return old


# cpy: Include/internal/pycore_list.h:_PyList_AppendTakeRef
@mir_inline
def list_append_local_inline(lst: ptr, item: sr, tstate: ptr, tid: u64) -> i32:
    l_obj = PyList(lst)
    if (
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
            and (
                (l_obj.ob_ref_local == u32(1) and l_obj.ob_tid == tid and l_obj.ob_ref_shared == 0)
                or _st_fast_ts(tstate)
            )
    ):
        sz0: i64 = l_obj.ob_size
        if unlikely(sz0 >= l_obj.allocated):
            return 0
        store_ptr(l_obj.ob_item, sz0 * 8, sr_as_obj_steal(item, tid))
        l_obj.ob_size = sz0 + 1
        return 1

    if unlikely(not mutex_trylock(lst)):
        return 0
    sz: i64 = l_obj.ob_size
    if unlikely(sz >= l_obj.allocated):
        mutex_unlock(lst)
        return 0
    atomic_store_ptr_release(l_obj.ob_item + sz * 8, sr_as_obj_steal(item, tid))
    l_obj.ob_size = sz + 1
    mutex_unlock(lst)
    return 1


# cpy: Objects/listobject.c:list_ass_item_lock_held
@mir_inline
def list_store_unique_inline(lst: ptr, idx: i64, val: sr, tid: u64) -> ptr:
    l_obj = PyList(lst)
    if (
            l_obj.ob_ref_local == u32(1)
            and l_obj.ob_tid == tid
            and l_obj.ob_ref_shared == 0
            and atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
    ):
        if unlikely(u64(idx) >= u64(l_obj.ob_size)):
            return NULL
        slot0: ptr = l_obj.ob_item + idx * 8
        old0: ptr = load_ptr(slot0)
        store_ptr(slot0, sr_as_obj_steal(val, tid))
        return old0

    if unlikely(not mutex_trylock(lst)):
        return NULL

    if unlikely(u64(idx) >= u64(l_obj.ob_size)):
        mutex_unlock(lst)
        return NULL

    slot: ptr = l_obj.ob_item + idx * 8
    old: ptr = load_ptr(slot)
    atomic_store_ptr_release(slot, sr_as_obj_steal(val, tid))
    mutex_unlock(lst)
    return old


# cpy: Include/internal/pycore_list.h:_PyList_AppendTakeRef
@mir_inline
def list_append_unique_inline(lst: ptr, item: sr, tid: u64) -> i32:
    l_obj = PyList(lst)
    if unlikely(
            l_obj.ob_ref_local != u32(1)
            or l_obj.ob_tid != tid
            or l_obj.ob_ref_shared != 0
            or atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) != u8(0),
    ):
        return 0

    sz: i64 = l_obj.ob_size
    if unlikely(sz >= l_obj.allocated):
        return 0
    store_ptr(l_obj.ob_item, sz * 8, sr_as_obj_steal(item, tid))
    l_obj.ob_size = sz + 1
    return 1


##
# Compiled immortal stubs: indexing, slicing, bytes, list ops


# cpy: Objects/listobject.c:list_get_item_ref, Include/internal/pycore_object.h:_Py_TryIncrefCompare
@mir_fn
def ll_list_item(lst: ptr, idx: i64, tid: u64) -> ptr:
    l_obj = PyList(lst)
    if unlikely(l_obj.ob_tid != tid and (l_obj.ob_gc_bits & GC_BITS_SHARED) == 0):
        return NULL
    sz: i64 = l_obj.ob_size
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        return NULL
    items: ptr = atomic_load_ptr_acquire(lst + OBJ.list_items_offset)
    if unlikely(items == NULL):
        return NULL
    cap: i64 = load_i64(items, -8)
    if unlikely(u64(idx) >= u64(cap)):
        return NULL
    slot: ptr = items + idx * 8
    obj: ptr = atomic_load_ptr_acquire(slot)
    if unlikely(obj == NULL):
        return NULL
    return sr_try_new_compare_strong(slot, obj, tid)


# cpy: Objects/unicodeobject.c:unicode_getitem, Objects/unicodeobject.c:unicode_subscript
@mir_fn
def paal_str_item(s: ptr, idx: i64) -> ptr:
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
def paal_str_slice(s: ptr, start: i64, stop: i64) -> ptr:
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
def paal_bytes_slice(b: ptr, start: i64, stop: i64, none_mask: i32) -> ptr:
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
def paal_bytes_eq(a: ptr, b: ptr) -> i32:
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
def paal_bytes_concat(a: ptr, b: ptr) -> ptr:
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
def paal_bytes_concat3(a: ptr, b: ptr, c: ptr) -> ptr:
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
def paal_bytes_join_arr(items: ptr, n: i64) -> ptr:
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
def paal_bytearray_iadd_bytes(ba: ptr, b: ptr) -> i32:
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
        res: ptr = cpy.PyByteArray_FromStringAndSize(EMPTY_BYTES_ADDR + BYTES_SVAL_OFF, 0)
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
            likely(slen == 1 and n <= 4096)
            and likely((u.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE)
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


# cpy: Objects/tupleobject.c:tuple_slice, Objects/tupleobject.c:_PyTuple_BinarySlice
@mir_fn
def ll_tuple_slice(t: ptr, start: i64, stop: i64, none_mask: i32, tid: u64) -> ptr:
    n: i64 = PyTuple(t).ob_size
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
        return EMPTY_TUPLE_ADDR

    if lo == 0 and hi == n:
        incref(t, tid)
        return t

    out: ptr = cpy.PyTuple_New(cnt)
    if unlikely(out == NULL):
        cpy.PyErr_Clear()
        return NULL

    src: ptr = t + TUPLE_ITEMS_OFF + lo * 8
    dst: ptr = out + TUPLE_ITEMS_OFF
    gc_flags: u64 = u64(0)
    i: i64 = 0
    while i < cnt:
        item: ptr = load_ptr(src, i * 8)
        incref(item, tid)
        gc_flags |= PyType(PyObj(item).ob_type).tp_flags
        store_ptr(dst, i * 8, item)
        i += 1

    if (gc_flags & u64(TPFLAGS_HAVE_GC)) == u64(0):
        cpy.PyObject_GC_UnTrack(out)
    return out


# cpy: Objects/tupleobject.c:_PyTuple_Concat
@mir_fn
def ll_tuple_concat(a: ptr, b: ptr, tid: u64) -> ptr:
    na: i64 = PyTuple(a).ob_size
    nb: i64 = PyTuple(b).ob_size
    if na == 0:
        incref(b, tid)
        return b

    if nb == 0:
        incref(a, tid)
        return a

    if unlikely(na > PY_SSIZE_T_MAX - nb):
        return NULL

    out: ptr = cpy.PyTuple_New(na + nb)
    if unlikely(out == NULL):
        cpy.PyErr_Clear()
        return NULL

    dst: ptr = out + TUPLE_ITEMS_OFF
    src_a: ptr = a + TUPLE_ITEMS_OFF
    src_b: ptr = b + TUPLE_ITEMS_OFF
    gc_flags: u64 = u64(0)
    i: i64 = 0
    while i < na:
        item_a: ptr = load_ptr(src_a, i * 8)
        incref(item_a, tid)
        gc_flags |= PyType(PyObj(item_a).ob_type).tp_flags
        store_ptr(dst, i * 8, item_a)
        i += 1

    j: i64 = 0
    while j < nb:
        item_b: ptr = load_ptr(src_b, j * 8)
        incref(item_b, tid)
        gc_flags |= PyType(PyObj(item_b).ob_type).tp_flags
        store_ptr(dst, (na + j) * 8, item_b)
        j += 1

    if (gc_flags & u64(TPFLAGS_HAVE_GC)) == u64(0):
        cpy.PyObject_GC_UnTrack(out)
    return out


# cpy: Objects/listobject.c:PyList_AsTuple, Objects/tupleobject.c:PyTuple_FromArray
@mir_fn
def ll_list_to_tuple(lst: ptr, tid: u64) -> ptr:
    hdr = PyObj(lst)
    if likely(
            hdr.ob_ref_local == u32(1) and hdr.ob_tid == tid and
            hdr.ob_ref_shared == i64(0) and atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0),
    ):
        l_obj = PyList(lst)
        n: i64 = l_obj.ob_size
        if n == 0:
            return EMPTY_TUPLE_ADDR

        out: ptr = cpy.PyTuple_New(n)
        if unlikely(out == NULL):
            cpy.PyErr_Clear()
            return NULL

        src: ptr = l_obj.ob_item
        dst: ptr = out + TUPLE_ITEMS_OFF
        gc_flags: u64 = u64(0)
        i: i64 = 0
        while i < n:
            item: ptr = load_ptr(src, i * 8)
            incref(item, tid)
            gc_flags |= PyType(PyObj(item).ob_type).tp_flags
            store_ptr(dst, i * 8, item)
            i += 1

        if (gc_flags & u64(TPFLAGS_HAVE_GC)) == u64(0):
            cpy.PyObject_GC_UnTrack(out)
        return out

    res: ptr = cpy.PyList_AsTuple(lst)
    if unlikely(res == NULL):
        cpy.PyErr_Clear()
    return res


# cpy: Objects/tupleobject.c:PyTuple_New, Python/bytecodes.c:BUILD_TUPLE
@mir_fn
def ll_tuple_splice(desc: ptr, nparts: i64, tid: u64) -> ptr:
    cs: ptr = stack_alloc(CS_SIZE)
    locked_lst: ptr = NULL
    total: i64 = 0
    p: i64 = 0
    while p < nparts:
        base: ptr = desc + p * 32
        kind: i64 = load_i64(base, 0)
        cnt: i64 = 1
        if kind == -2:
            obj: ptr = load_ptr(base, 8)
            tp: ptr = PyObj(obj).ob_type
            if likely(tp == TUPLE_TYPE_ADDR):
                n: i64 = PyTuple(obj).ob_size
                store_i64(base, 16, 0)
                store_i64(base, 24, n)
                cnt = n
            elif tp == LIST_TYPE_ADDR:
                hdr = PyObj(obj)
                if not (
                        hdr.ob_ref_local == u32(1) and hdr.ob_tid == tid and
                        hdr.ob_ref_shared == i64(0) and atomic_load_u8_relaxed(obj, OB_MUTEX_OFF) == u8(0)
                ):
                    if locked_lst == NULL:
                        cpy.PyCriticalSection_Begin(cs, obj)
                        locked_lst = obj
                    elif locked_lst != obj:
                        cpy.PyCriticalSection_End(cs)
                        return NULL
                n_l: i64 = PyList(obj).ob_size
                store_i64(base, 0, -3)
                store_i64(base, 24, n_l)
                cnt = n_l
            else:
                if locked_lst != NULL:
                    cpy.PyCriticalSection_End(cs)
                return NULL

        elif kind >= 0:
            obj_s: ptr = load_ptr(base, 8)
            n_s: i64 = PyTuple(obj_s).ob_size
            lo: i64 = 0 if (kind & 1) != 0 else load_i64(base, 16)
            hi: i64 = n_s if (kind & 2) != 0 else load_i64(base, 24)
            if lo < 0:
                lo += n_s
                if lo < 0:
                    lo = 0

            elif lo > n_s:
                lo = n_s

            if hi < 0:
                hi += n_s
                if hi < 0:
                    hi = 0

            elif hi > n_s:
                hi = n_s

            cnt = hi - lo
            if cnt < 0:
                cnt = 0
            store_i64(base, 16, lo)
            store_i64(base, 24, cnt)

        if unlikely(cnt > PY_SSIZE_T_MAX - total):
            if locked_lst != NULL:
                cpy.PyCriticalSection_End(cs)
            return NULL
        total += cnt
        p += 1

    if total == 0:
        if locked_lst != NULL:
            cpy.PyCriticalSection_End(cs)
        return EMPTY_TUPLE_ADDR

    out: ptr = cpy.PyTuple_New(total)
    if unlikely(out == NULL):
        if locked_lst != NULL:
            cpy.PyCriticalSection_End(cs)
        cpy.PyErr_Clear()
        return NULL

    dst: ptr = out + TUPLE_ITEMS_OFF
    pos: i64 = 0
    gc_flags: u64 = u64(0)
    p = 0
    while p < nparts:
        base2: ptr = desc + p * 32
        kind2: i64 = load_i64(base2, 0)
        obj2: ptr = load_ptr(base2, 8)
        if kind2 == -1:
            incref(obj2, tid)
            gc_flags |= PyType(PyObj(obj2).ob_type).tp_flags
            store_ptr(dst, pos * 8, obj2)
            pos += 1
        elif kind2 == -3:
            cnt_l: i64 = load_i64(base2, 24)
            src_l: ptr = PyList(obj2).ob_item
            il: i64 = 0
            while il < cnt_l:
                el_l: ptr = load_ptr(src_l, il * 8)
                incref(el_l, tid)
                gc_flags |= PyType(PyObj(el_l).ob_type).tp_flags
                store_ptr(dst, (pos + il) * 8, el_l)
                il += 1
            pos += cnt_l
        else:
            lo2: i64 = load_i64(base2, 16)
            cnt2: i64 = load_i64(base2, 24)
            src2: ptr = obj2 + TUPLE_ITEMS_OFF + lo2 * 8
            i2: i64 = 0
            while i2 < cnt2:
                el: ptr = load_ptr(src2, i2 * 8)
                incref(el, tid)
                gc_flags |= PyType(PyObj(el).ob_type).tp_flags
                store_ptr(dst, (pos + i2) * 8, el)
                i2 += 1
            pos += cnt2
        p += 1

    if locked_lst != NULL:
        cpy.PyCriticalSection_End(cs)
    if (gc_flags & u64(TPFLAGS_HAVE_GC)) == u64(0):
        cpy.PyObject_GC_UnTrack(out)
    return out


# cpy: Objects/listobject.c:list_slice_lock_held, Objects/listobject.c:_PyList_BinarySlice
@mir_fn
def paal_list_slice(lst: ptr, start: i64, stop: i64, none_mask: i32) -> ptr:
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, lst)
    l_obj = PyList(lst)
    n: i64 = l_obj.ob_size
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

    if hi < lo:
        hi = lo
    cnt: i64 = hi - lo
    res: ptr = cpy.PyList_New(cnt)
    if res != NULL and cnt > 0:
        src: ptr = l_obj.ob_item
        dst: ptr = PyList(res).ob_item
        i: i64 = 0
        while i < cnt:
            elem: ptr = load_ptr(src, (lo + i) * 8)
            cpy.Py_IncRef(elem)
            store_ptr(dst, i * 8, elem)
            i += 1

    cpy.PyCriticalSection_End(cs)
    return res


# cpy: Objects/listobject.c:list_slice_lock_held, Objects/listobject.c:_PyList_BinarySlice
@mir_fn
def ll_list_slice(lst: ptr, start: i64, stop: i64, none_mask: i32, tstate: ptr, tid: u64) -> ptr:
    st_fast: bool_ = (
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
        and _st_fast_ts(tstate)
    )
    if not st_fast:
        return stub_call(paal_list_slice, lst, start, stop, none_mask)
    l_obj = PyList(lst)
    n: i64 = l_obj.ob_size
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

    if hi < lo:
        hi = lo
    cnt: i64 = hi - lo
    res: ptr = cpy.PyList_New(cnt)
    if res != NULL and cnt > 0:
        src: ptr = l_obj.ob_item
        dst: ptr = PyList(res).ob_item
        i: i64 = 0
        while i < cnt:
            elem: ptr = load_ptr(src, (lo + i) * 8)
            incref(elem, tid)
            store_ptr(dst, i * 8, elem)
            i += 1

    return res


# cpy: Objects/listobject.c:list_slice_step_lock_held, Objects/listobject.c:list_slice_wrap
@mir_fn
def ll_list_slice_step(lst: ptr, start: i64, stop: i64, step: i64, none_mask: i32, tstate: ptr, tid: u64) -> ptr:
    if unlikely(step == 0):
        return NULL
    st_fast: bool_ = (
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
        and _st_fast_ts(tstate)
    )
    if not st_fast:
        if unlikely(not mutex_trylock(lst)):
            return NULL

    l_obj = PyList(lst)
    n: i64 = l_obj.ob_size
    lo: i64 = 0
    hi: i64 = 0
    if step > 0:
        lo = 0 if (none_mask & 1) != 0 else start
        if lo < 0:
            lo += n
            if lo < 0:
                lo = 0

        elif lo > n:
            lo = n

        hi = n if (none_mask & 2) != 0 else stop
        if hi < 0:
            hi += n
            if hi < 0:
                hi = 0

        elif hi > n:
            hi = n

        cnt: i64 = ((hi - lo - 1) // step + 1) if hi > lo else 0
    else:
        lo = (n - 1) if (none_mask & 1) != 0 else start
        if lo < 0:
            lo += n
            if lo < -1:
                lo = -1

        elif lo >= n:
            lo = n - 1

        hi = -1 if (none_mask & 2) != 0 else stop
        if hi < 0:
            if (none_mask & 2) == 0:
                hi += n
                if hi < -1:
                    hi = -1

        elif hi >= n:
            hi = n - 1

        neg_step: i64 = -step
        cnt = ((lo - hi - 1) // neg_step + 1) if lo > hi else 0

    res: ptr = cpy.PyList_New(cnt)
    if unlikely(res == NULL):
        cpy.PyErr_Clear()
    elif cnt > 0:
        src: ptr = l_obj.ob_item
        dst: ptr = PyList(res).ob_item
        cur: i64 = lo
        i: i64 = 0
        while i < cnt:
            elem: ptr = load_ptr(src, cur * 8)
            incref(elem, tid)
            store_ptr(dst, i * 8, elem)
            cur += step
            i += 1

    if not st_fast:
        mutex_unlock(lst)
    return res


# cpy: Objects/listobject.c:list_ass_slice_lock_held, Objects/listobject.c:list_ass_slice
@mir_fn
def ll_list_store_slice(
        lst: ptr, start: i64, stop: i64, none_mask: i32, val: ptr, tstate: ptr, tid: u64,
) -> i32:
    if unlikely(val == lst):
        return 0
    vtp: ptr = PyObj(val).ob_type
    if unlikely(vtp != LIST_TYPE_ADDR and vtp != TUPLE_TYPE_ADDR):
        return 0
    l_obj = PyList(lst)
    st_fast: bool_ = (
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
        and _st_fast_ts(tstate)
    )
    lst_local: bool_ = (
        l_obj.ob_ref_local == u32(1)
        and l_obj.ob_tid == tid
        and l_obj.ob_ref_shared == 0
        and atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
    )
    if unlikely(not st_fast and not lst_local):
        return 0

    if vtp == LIST_TYPE_ADDR:
        v_obj = PyList(val)
        val_ok: bool_ = (
            (st_fast and atomic_load_u8_relaxed(val, OB_MUTEX_OFF) == u8(0))
            or (
                v_obj.ob_ref_local == u32(1)
                and v_obj.ob_tid == tid
                and v_obj.ob_ref_shared == 0
                and atomic_load_u8_relaxed(val, OB_MUTEX_OFF) == u8(0)
            )
        )
        if unlikely(not val_ok):
            return 0

    n: i64 = l_obj.ob_size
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

    if hi < lo:
        hi = lo
    span: i64 = hi - lo
    vn: i64 = PyList(val).ob_size if vtp == LIST_TYPE_ADDR else PyTuple(val).ob_size
    if unlikely(vn != span or span > 32):
        return 0
    if span == 0:
        return 1
    src: ptr = PyList(val).ob_item if vtp == LIST_TYPE_ADDR else (val + TUPLE_ITEMS_OFF)
    dst: ptr = l_obj.ob_item
    i: i64 = 0
    while i < span:
        oe_chk: ptr = load_ptr(dst, (lo + i) * 8)
        otp: ptr = PyObj(oe_chk).ob_type
        if unlikely(
                otp != INT_TYPE_ADDR and otp != UNICODE_TYPE_ADDR and otp != FLOAT_TYPE_ADDR
                and otp != BOOL_TYPE_ADDR and oe_chk != NONE_ADDR,
        ):
            return 0

        i += 1

    old_buf: ptr = stack_alloc(256)
    i = 0
    while i < span:
        ne: ptr = load_ptr(src, i * 8)
        incref(ne, tid)
        oe: ptr = load_ptr(dst, (lo + i) * 8)
        store_ptr(old_buf, i * 8, oe)
        store_ptr(dst, (lo + i) * 8, ne)
        i += 1

    i = 0
    while i < span:
        decref(load_ptr(old_buf, i * 8), tid)
        i += 1

    return 1


# cpy: Objects/listobject.c:reverse_slice, Objects/listobject.c:list_reverse_impl
@mir_fn
def ll_list_reverse_prefix(lst: ptr, k: i64, tstate: ptr) -> i32:
    if unlikely(k < 0):
        return 0
    st_fast: bool_ = (
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
        and _st_fast_ts(tstate)
    )
    if not st_fast:
        if unlikely(not mutex_trylock(lst)):
            return 0

    l_obj = PyList(lst)
    n: i64 = l_obj.ob_size
    if unlikely(k >= n):
        if not st_fast:
            mutex_unlock(lst)
        return 0

    items: ptr = l_obj.ob_item
    lo: i64 = 0
    hi: i64 = k
    if st_fast:
        while lo < hi:
            a: ptr = load_ptr(items, lo * 8)
            b_e: ptr = load_ptr(items, hi * 8)
            store_ptr(items, lo * 8, b_e)
            store_ptr(items, hi * 8, a)
            lo += 1
            hi -= 1
    else:
        while lo < hi:
            a2: ptr = load_ptr(items, lo * 8)
            b_e2: ptr = load_ptr(items, hi * 8)
            atomic_store_ptr_release(items + lo * 8, b_e2)
            atomic_store_ptr_release(items + hi * 8, a2)
            lo += 1
            hi -= 1

    if not st_fast:
        mutex_unlock(lst)
    return 1


# cpy: Objects/listobject.c:list_clear_impl
@mir_inline
def _is_builtin_nofin_tp(tp: ptr) -> bool_:
    return tp in (
        INT_TYPE_ADDR,
        FLOAT_TYPE_ADDR,
        UNICODE_TYPE_ADDR,
        BYTES_TYPE_ADDR,
        BYTEARRAY_TYPE_ADDR,
        BOOL_TYPE_ADDR,
        NONE_TYPE_ADDR,
        COMPLEX_TYPE_ADDR,
        RANGE_TYPE_ADDR,
        RANGEITER_TYPE_ADDR,
    )


# cpy: Objects/listobject.c:list_clear_impl
@mir_inline
def _is_list_clear_nofin_tp(tp: ptr) -> bool_:
    if _is_builtin_nofin_tp(tp):
        return True
    t = PyType(tp)
    return t.tp_dealloc == STRUCT_DEALLOC_POD_ADDR and t.tp_finalize == NULL


# cpy: Objects/listobject.c:list_clear_impl, Objects/listobject.c:free_list_items
@mir_fn
def ll_list_clear_nofin(lst: ptr, tstate: ptr, tid: u64) -> i32:
    """
    Frameless-safe `list.clear()` fast path: returns 0 if `lst` was cleared without executing any Python finalizer,
    or 1 leaving `lst` untouched (with all refcounts restored) if the caller must fall back to `PyList_Clear` / deopt.
    """

    l_obj = PyList(lst)
    if unlikely(
            l_obj.ob_type != LIST_TYPE_ADDR
            or l_obj.ob_tid != tid
            or (l_obj.ob_gc_bits & GC_BITS_SHARED) != 0,
    ):
        return i32(1)

    locked: i32 = i32(0)
    if not (
            l_obj.ob_ref_local == u32(1)
            and l_obj.ob_ref_shared == 0
            and atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
    ):
        if unlikely(not mutex_trylock(lst)):
            return i32(1)
        locked = i32(1)
        if unlikely(l_obj.ob_tid != tid or (l_obj.ob_gc_bits & GC_BITS_SHARED) != 0):
            mutex_unlock(lst)
            return i32(1)

    items: ptr = l_obj.ob_item
    if items == NULL:
        if locked != i32(0):
            mutex_unlock(lst)
        return i32(0)

    n: i64 = l_obj.ob_size
    rc_size: u64 = u64(load_i64(tstate, TSTATE_REFCOUNTS_SIZE_OFF))
    has_nofin: i32 = i32(0)
    i: i64 = 0
    while i < n:
        el: ptr = load_ptr(items, i * 8)
        if el != NULL:
            eo = PyObj(el)
            loc: u32 = eo.ob_ref_local
            if loc != u32(IMMORTAL_LOCAL):
                tp: ptr = eo.ob_type
                if _is_builtin_nofin_tp(tp):
                    has_nofin = i32(1)
                else:
                    t = PyType(tp)
                    if t.tp_dealloc == STRUCT_DEALLOC_POD_ADDR and t.tp_finalize == NULL:
                        tp_o = PyObj(tp)
                        tp_loc: u32 = tp_o.ob_ref_local
                        rc_idx: u64 = (
                            u64(load_i64(tp, HEAPTYPE_UNIQUE_ID_OFF) - 1)
                            if (t.tp_flags & u64(TPFLAGS_HEAPTYPE)) != u64(0)
                            else u64(0xFFFFFFFFFFFFFFFF)
                        )
                        if not (
                                rc_idx < rc_size
                                or tp_loc == u32(IMMORTAL_LOCAL)
                                or (tp_o.ob_tid == tid and u64(tp_loc) > u64(n) and tp_o.ob_ref_shared == 0)
                        ):
                            break
                        has_nofin = i32(1)
                    elif likely(eo.ob_tid == tid and loc > u32(1)):
                        eo.ob_ref_local = loc - u32(1)
                    else:
                        break
        i += 1

    if unlikely(i < n):
        # Bail out: restore tentative local decrefs on [0..i-1] and leave `lst` completely untouched.
        j: i64 = i - 1
        while j >= 0:
            el_u: ptr = load_ptr(items, j * 8)
            if el_u != NULL:
                eu = PyObj(el_u)
                uloc: u32 = eu.ob_ref_local
                if uloc != u32(IMMORTAL_LOCAL) and not _is_list_clear_nofin_tp(eu.ob_type):
                    eu.ob_ref_local = uloc + u32(1)
            j -= 1
        if locked != i32(0):
            mutex_unlock(lst)
        return i32(1)

    # All elements verified nofin (and non-nofin multi-ref elements already decremented).
    # Detach `items` and unlock before running any C-level nofin decrefs / `PyMem_Free`.
    l_obj.ob_size = 0
    atomic_store_ptr_release(lst + LIST_ITEMS_OFF, NULL)
    l_obj.allocated = 0
    if locked != i32(0):
        mutex_unlock(lst)

    if has_nofin != i32(0):
        k: i64 = n - 1
        while k >= 0:
            el_d: ptr = load_ptr(items, k * 8)
            if el_d != NULL:
                ed = PyObj(el_d)
                dloc: u32 = ed.ob_ref_local
                if dloc != u32(IMMORTAL_LOCAL) and _is_list_clear_nofin_tp(ed.ob_type):
                    if likely(ed.ob_tid == tid and dloc > u32(1)):
                        ed.ob_ref_local = dloc - u32(1)
                    else:
                        cpy.Py_DecRef(el_d)
            k -= 1

    cpy.PyMem_Free(ptr(u64(items) - u64(8)))
    return i32(0)


# cpy: Objects/listobject.c:PyList_Clear
@mir_fn
def ll_list_clear(lst: ptr, tstate: ptr, tid: u64) -> i32:
    if likely(ll_list_clear_nofin(lst, tstate, tid) == i32(0)):
        return i32(0)
    return cpy.PyList_Clear(lst)


# cpy: Objects/listobject.c:list_repeat_lock_held, Objects/listobject.c:list_repeat
@mir_fn
def ll_list_repeat(lst: ptr, n: i64, tid: u64) -> ptr:
    l_obj = PyList(lst)
    if unlikely(l_obj.ob_type != LIST_TYPE_ADDR):
        return NULL

    if n <= 0:
        out0: ptr = cpy.PyList_New(0)
        if unlikely(out0 == NULL):
            cpy.PyErr_Clear()
        return out0

    owned: bool_ = (
        l_obj.ob_tid == tid
        and (l_obj.ob_gc_bits & GC_BITS_SHARED) == 0
        and atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
        and (
            _st_fast_global()
            or (l_obj.ob_ref_local == u32(1) and l_obj.ob_ref_shared == 0)
        )
    )
    if not owned:
        if unlikely(not mutex_trylock(lst)):
            return NULL

    sz: i64 = l_obj.ob_size
    if sz == 1:
        elem: ptr = load_ptr(l_obj.ob_item)
        incref(elem, tid)
        if not owned:
            mutex_unlock(lst)
        out: ptr = cpy.PyList_New(n)
        if unlikely(out == NULL):
            decref(elem, tid)
            cpy.PyErr_Clear()
            return NULL

        items: ptr = PyList(out).ob_item
        if PyObj(elem).ob_ref_local == IMMORTAL_LOCAL:
            i: i64 = 0
            while i < n:
                store_ptr(items, i * 8, elem)
                i += 1
        else:
            store_ptr(items, 0, elem)
            j: i64 = 1
            while j < n:
                incref(elem, tid)
                store_ptr(items, j * 8, elem)
                j += 1

        return out

    if not owned:
        mutex_unlock(lst)
    slow: ptr = call_ptr(LIST_SQ_REPEAT, ptr, (ptr, lst), (i64, n))
    if unlikely(slow == NULL):
        cpy.PyErr_Clear()
    return slow


# cpy: Objects/listobject.c:PyList_Extend, Objects/listobject.c:list_extend_fast
@mir_fn
def paal_list_extend_seq(lst: ptr, seq: ptr) -> i32:
    tp: ptr = PyObj(seq).ob_type
    if tp in (TUPLE_TYPE_ADDR, LIST_TYPE_ADDR):
        if PyVarObj(seq).ob_size == 0:
            return 0
        return cpy.PyList_Extend(lst, seq)

    return 1


# cpy: Objects/listobject.c:listiter_next, Objects/listobject.c:list_item_impl
@mir_fn
def paal_list_viter_next(lst: ptr, idx: i64) -> ptr:
    if unlikely(idx < 0):
        return NULL
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, lst)
    l_obj = PyList(lst)
    item: ptr = NULL
    if idx < l_obj.ob_size:
        item = load_ptr(l_obj.ob_item, idx * 8)
        cpy.Py_IncRef(item)

    cpy.PyCriticalSection_End(cs)
    return item


# cpy: Include/internal/pycore_list.h:_PyList_AppendTakeRef, Objects/listobject.c:_PyList_AppendTakeRefListResize
@mir_fn
def ll_list_append_steal(lst: ptr, item: sr, tid: u64) -> i32:
    obj: ptr = sr_as_obj_steal(item, tid)
    l_obj = PyList(lst)
    if (
            l_obj.ob_ref_local == u32(1)
            and l_obj.ob_tid == tid
            and l_obj.ob_ref_shared == 0
            and atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
    ):
        # Uniquely owned by the current thread and unlocked: sole reference in the process, so no lock is needed.
        sz0: i64 = l_obj.ob_size
        if sz0 < l_obj.allocated:
            store_ptr(l_obj.ob_item, sz0 * 8, obj)
            l_obj.ob_size = sz0 + 1
            return 0

        return cpy.PyList_AppendTakeRefListResize(lst, obj)

    if mutex_trylock(lst):
        sz: i64 = l_obj.ob_size
        if sz < l_obj.allocated:
            atomic_store_ptr_release(l_obj.ob_item + sz * 8, obj)
            l_obj.ob_size = sz + 1
            mutex_unlock(lst)
            return 0

        mutex_unlock(lst)

    rc: i32 = cpy.PyList_Append(lst, obj)
    decref(obj, tid)
    return rc


# cpy: Objects/listobject.c:list_ass_item_lock_held, Objects/listobject.c:list_ass_item
@mir_fn
def paal_store_subscr_list_int(lst: ptr, idx: i64, val: ptr) -> i32:
    if unlikely(not mutex_trylock(lst)):
        return 0
    l_obj = PyList(lst)
    sz: i64 = l_obj.ob_size
    if idx < 0:
        idx += sz
    if unlikely(u64(idx) >= u64(sz)):
        mutex_unlock(lst)
        return 0

    slot: ptr = l_obj.ob_item + idx * 8
    old: ptr = load_ptr(slot)
    cpy.Py_IncRef(val)
    atomic_store_ptr_release(slot, val)
    mutex_unlock(lst)
    cpy.Py_DecRef(old)
    return 1


# cpy: Objects/listobject.c:list_ass_item_lock_held, Objects/listobject.c:list_ass_item
@mir_fn
def ll_store_subscr_list_int_keep(lst: ptr, idx: i64, val: sr, tid: u64) -> ptr:
    l_obj = PyList(lst)
    if (
            l_obj.ob_ref_local == u32(1)
            and l_obj.ob_tid == tid
            and l_obj.ob_ref_shared == 0
            and atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
    ):
        sz0: i64 = l_obj.ob_size
        if idx < 0:
            idx += sz0
        if unlikely(u64(idx) >= u64(sz0)):
            return NULL
        slot0: ptr = l_obj.ob_item + idx * 8
        old0: ptr = load_ptr(slot0)
        store_ptr(slot0, sr_as_obj_steal(val, tid))
        return old0

    if unlikely(not mutex_trylock(lst)):
        return NULL
    sz: i64 = l_obj.ob_size
    if idx < 0:
        idx += sz

    if unlikely(u64(idx) >= u64(sz)):
        mutex_unlock(lst)
        return NULL

    slot: ptr = l_obj.ob_item + idx * 8
    old: ptr = load_ptr(slot)
    new_obj: ptr = sr_as_obj_steal(val, tid)
    atomic_store_ptr_release(slot, new_obj)
    mutex_unlock(lst)
    return old


# cpy: Python/bytecodes.c:UNPACK_SEQUENCE_LIST
@mir_fn
def paal_unpack_list(lst: ptr, n: i64, out: ptr) -> i32:
    if unlikely(not mutex_trylock(lst)):
        return 0
    l_obj = PyList(lst)
    if unlikely(l_obj.ob_size != n):
        mutex_unlock(lst)
        return 0

    items: ptr = l_obj.ob_item
    i: i64 = n
    o: i64 = 0
    while i > 0:
        i -= 1
        elem: ptr = load_ptr(items, i * 8)
        store_sr(out, o * 8, stub_call(paal_sr_new, elem))
        o += 1

    mutex_unlock(lst)
    return 1


# cpy: Python/bytecodes.c:UNPACK_SEQUENCE_LIST
@mir_fn
def ll_unpack_list(lst: ptr, n: i64, out: ptr, tid: u64) -> i32:
    l_obj = PyList(lst)
    if (
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
            and (
                _st_fast_global()
                or (l_obj.ob_ref_local == u32(1) and l_obj.ob_tid == tid and l_obj.ob_ref_shared == 0)
            )
    ):
        if unlikely(l_obj.ob_size != n):
            return 0
        items0: ptr = l_obj.ob_item
        i0: i64 = n
        o0: i64 = 0
        while i0 > 0:
            i0 -= 1
            store_sr(out, o0 * 8, sr_new(load_ptr(items0, i0 * 8), tid))
            o0 += 1

        return 1

    if unlikely(not mutex_trylock(lst)):
        return 0

    if unlikely(l_obj.ob_size != n):
        mutex_unlock(lst)
        return 0

    items: ptr = l_obj.ob_item
    i: i64 = n
    o: i64 = 0
    while i > 0:
        i -= 1
        elem: ptr = load_ptr(items, i * 8)
        store_sr(out, o * 8, sr_new(elem, tid))
        o += 1

    mutex_unlock(lst)
    return 1


# cpy: Objects/abstract.c:PyObject_Size, Objects/memoryobject.c:memory_length
# cpy: Modules/arraymodule.c:array_length
@mir_fn
def paal_fast_len(obj: ptr) -> i64:
    tp: ptr = PyObj(obj).ob_type
    if tp in (LIST_TYPE_ADDR, TUPLE_TYPE_ADDR, BYTES_TYPE_ADDR, BYTEARRAY_TYPE_ADDR):
        return PyVarObj(obj).ob_size
    if tp == UNICODE_TYPE_ADDR:
        return PyUnicode(obj).length
    if tp in (DICT_TYPE_ADDR, FROZENDICT_TYPE_ADDR):
        return PyDict(obj).ma_used
    if tp in (SET_TYPE_ADDR, FROZENSET_TYPE_ADDR):
        return PySet(obj).used

    if tp == MEMORYVIEW_TYPE_ADDR:
        mv = PyMemoryView(obj)
        if (mv.flags & MEMORYVIEW_RELEASED_FLAG) == 0 and mv.ndim > 0:
            return load_i64(mv.shape)

    if ARR_VALID == 1 and tp == ARRAY_TYPE_ADDR:
        return atomic_load_i64_relaxed(obj, ARR_SIZE_OFF)

    return -1


##
# Compiled immortal stubs: `array.array` buffer-protocol fast paths


# cpy: Modules/arraymodule.c:array_item, Modules/arraymodule.c:d_getitem
@mir_fn
def paal_array_get_double(arr: ptr, idx: i64, out: ptr) -> i32:
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR):
        if unlikely(not mutex_trylock(arr)):
            cpy.PyMutex_Lock(arr + OB_MUTEX_OFF)
        ok_f: i32 = 0
        if load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF) == CH_d:
            nf: i64 = load_i64(arr, ARR_SIZE_OFF)
            if idx < 0:
                idx += nf
            if u64(idx) < u64(nf):
                store_f64(out, load_f64(load_ptr(arr, ARR_ITEM_OFF), idx * 8))
                ok_f = 1
        mutex_unlock(arr)
        return ok_f

    view_p: ptr = stack_alloc(PYBUFFER_SIZE)
    if unlikely(cpy.PyObject_GetBuffer(arr, view_p, PYBUF_FORMAT) < 0):
        cpy.PyErr_Clear()
        return 0

    view = PyBuffer(view_p)
    ok: i32 = 0
    fmt: ptr = view.format
    if view.ndim == i32(1) and fmt != NULL and load_u8(fmt, 0) == CH_d and load_u8(fmt, 1) == 0 and view.itemsize == 8:
        n: i64 = view.len >> 3
        if idx < 0:
            idx += n

        if u64(idx) < u64(n):
            store_f64(out, load_f64(view.buf, idx * 8))
            ok = 1

    cpy.PyBuffer_Release(view_p)
    return ok


# cpy: Modules/arraymodule.c:array_ass_item, Modules/arraymodule.c:d_setitem
@mir_fn
def paal_array_set_double(arr: ptr, idx: i64, val: f64) -> i32:
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR):
        if unlikely(not mutex_trylock(arr)):
            cpy.PyMutex_Lock(arr + OB_MUTEX_OFF)
        ok_f: i32 = 0
        if load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF) == CH_d:
            nf: i64 = load_i64(arr, ARR_SIZE_OFF)
            if idx < 0:
                idx += nf
            if u64(idx) < u64(nf):
                store_f64(load_ptr(arr, ARR_ITEM_OFF), idx * 8, val)
                ok_f = 1
        mutex_unlock(arr)
        return ok_f

    view_p: ptr = stack_alloc(PYBUFFER_SIZE)
    if unlikely(cpy.PyObject_GetBuffer(arr, view_p, PYBUF_FORMAT | PYBUF_WRITABLE) < 0):
        cpy.PyErr_Clear()
        return 0

    view = PyBuffer(view_p)
    ok: i32 = 0
    fmt: ptr = view.format
    if (
            view.ndim == i32(1)
            and view.readonly == 0
            and fmt != NULL
            and load_u8(fmt, 0) == CH_d
            and load_u8(fmt, 1) == 0
            and view.itemsize == 8
    ):
        n: i64 = view.len >> 3
        if idx < 0:
            idx += n

        if u64(idx) < u64(n):
            store_f64(view.buf, idx * 8, val)
            ok = 1

    cpy.PyBuffer_Release(view_p)
    return ok


# cpy: Modules/arraymodule.c:array_item
@mir_fn
def paal_array_get_int(arr: ptr, idx: i64, out: ptr) -> i32:
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR):
        if unlikely(not mutex_trylock(arr)):
            cpy.PyMutex_Lock(arr + OB_MUTEX_OFF)
        ok_f: i32 = 0
        nf: i64 = load_i64(arr, ARR_SIZE_OFF)
        if idx < 0:
            idx += nf
        if u64(idx) < u64(nf):
            buf_f: ptr = load_ptr(arr, ARR_ITEM_OFF)
            tc: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
            vf: i64 = 0
            matched_f: bool_ = True
            if tc == CH_i:
                vf = i64(load_i32(buf_f, idx * SIZEOF_INT))
            elif tc == CH_q:
                vf = load_i64(buf_f, idx * 8)
            elif tc == CH_l:
                if SIZEOF_LONG == 8:
                    vf = load_i64(buf_f, idx * 8)
                else:
                    vf = i64(load_i32(buf_f, idx * 4))
            elif tc == CH_h:
                vf = i64(load_i16(buf_f, idx * SIZEOF_SHORT))
            elif tc == CH_b:
                vf = i64(load_i8(buf_f, idx))
            elif tc == CH_B:
                vf = i64(load_u8(buf_f, idx))
            elif tc == CH_H:
                vf = i64(load_u16(buf_f, idx * SIZEOF_SHORT))
            elif tc == CH_I:
                vf = i64(load_u32(buf_f, idx * SIZEOF_INT))
            else:
                matched_f = False

            if matched_f and vf >= -COMPACT_INT_LIMIT and vf < COMPACT_INT_LIMIT:
                store_i64(out, vf)
                ok_f = 1
        mutex_unlock(arr)
        return ok_f

    view_p: ptr = stack_alloc(PYBUFFER_SIZE)
    if unlikely(cpy.PyObject_GetBuffer(arr, view_p, PYBUF_FORMAT) < 0):
        cpy.PyErr_Clear()
        return 0

    view = PyBuffer(view_p)
    ok: i32 = 0
    fmt: ptr = view.format
    isz: i64 = view.itemsize
    if view.ndim == i32(1) and fmt != NULL and load_u8(fmt, 1) == 0 and isz > 0:
        n: i64 = view.len // isz
        if idx < 0:
            idx += n

        if u64(idx) < u64(n):
            buf: ptr = view.buf
            ch: u8 = load_u8(fmt, 0)
            v: i64 = 0
            matched: bool_ = True
            if ch == CH_i and isz == SIZEOF_INT:
                v = i64(load_i32(buf, idx * SIZEOF_INT))

            elif ch == CH_l and isz == SIZEOF_LONG:
                if SIZEOF_LONG == 8:
                    v = load_i64(buf, idx * 8)
                else:
                    v = i64(load_i32(buf, idx * 4))

            elif ch == CH_q and isz == SIZEOF_LONGLONG:
                v = load_i64(buf, idx * 8)

            elif ch == CH_h and isz == SIZEOF_SHORT:
                v = i64(load_i16(buf, idx * SIZEOF_SHORT))

            elif ch == CH_b and isz == 1:
                v = i64(load_i8(buf, idx))

            elif ch == CH_B and isz == 1:
                v = i64(load_u8(buf, idx))

            elif ch == CH_H and isz == SIZEOF_SHORT:
                v = i64(load_u16(buf, idx * SIZEOF_SHORT))

            elif ch == CH_I and isz == SIZEOF_INT:
                v = i64(load_u32(buf, idx * SIZEOF_INT))

            else:
                matched = False

            if matched and v >= -COMPACT_INT_LIMIT and v < COMPACT_INT_LIMIT:
                store_i64(out, v)
                ok = 1

    cpy.PyBuffer_Release(view_p)
    return ok


# cpy: Modules/arraymodule.c:array_ass_item
@mir_fn
def paal_array_set_int(arr: ptr, idx: i64, val: i64) -> i32:
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR):
        if unlikely(not mutex_trylock(arr)):
            cpy.PyMutex_Lock(arr + OB_MUTEX_OFF)
        ok_f: i32 = 0
        nf: i64 = load_i64(arr, ARR_SIZE_OFF)
        if idx < 0:
            idx += nf
        if u64(idx) < u64(nf):
            buf_f: ptr = load_ptr(arr, ARR_ITEM_OFF)
            tc: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
            if tc == CH_i and val >= INT_MIN and val <= INT_MAX:
                store_i32(buf_f, idx * SIZEOF_INT, i32(val))
                ok_f = 1
            elif tc == CH_q:
                store_i64(buf_f, idx * 8, val)
                ok_f = 1
            elif tc == CH_l and val >= LONG_MIN and val <= LONG_MAX:
                if SIZEOF_LONG == 8:
                    store_i64(buf_f, idx * 8, val)
                else:
                    store_i32(buf_f, idx * 4, i32(val))
                ok_f = 1
            elif tc == CH_B and val >= 0 and val <= 255:
                store_u8(buf_f, idx, u8(val))
                ok_f = 1
            elif tc == CH_b and val >= -128 and val <= 127:
                store_i8(buf_f, idx, i8(val))
                ok_f = 1
            elif tc == CH_H and val >= 0 and val <= 65535:
                store_u16(buf_f, idx * SIZEOF_SHORT, u16(val))
                ok_f = 1
            elif tc == CH_h and val >= -32768 and val <= 32767:
                store_i16(buf_f, idx * SIZEOF_SHORT, i16(val))
                ok_f = 1
            elif tc == CH_I and val >= 0 and val <= 4294967295:
                store_u32(buf_f, idx * SIZEOF_INT, u32(val))
                ok_f = 1
            elif tc == CH_d:
                store_f64(buf_f, idx * 8, f64(val))
                ok_f = 1
        mutex_unlock(arr)
        return ok_f

    view_p: ptr = stack_alloc(PYBUFFER_SIZE)
    if unlikely(cpy.PyObject_GetBuffer(arr, view_p, PYBUF_FORMAT | PYBUF_WRITABLE) < 0):
        cpy.PyErr_Clear()
        return 0

    view = PyBuffer(view_p)
    ok: i32 = 0
    fmt: ptr = view.format
    isz: i64 = view.itemsize
    if view.ndim == i32(1) and view.readonly == 0 and fmt != NULL and load_u8(fmt, 1) == 0 and isz > 0:
        n: i64 = view.len // isz
        if idx < 0:
            idx += n

        if u64(idx) < u64(n):
            buf: ptr = view.buf
            ch: u8 = load_u8(fmt, 0)
            if ch == CH_i and isz == SIZEOF_INT and val >= INT_MIN and val <= INT_MAX:
                store_i32(buf, idx * SIZEOF_INT, i32(val))
                ok = 1

            elif ch == CH_l and isz == SIZEOF_LONG and val >= LONG_MIN and val <= LONG_MAX:
                if SIZEOF_LONG == 8:
                    store_i64(buf, idx * 8, val)
                else:
                    store_i32(buf, idx * 4, i32(val))

                ok = 1

            elif ch == CH_q and isz == SIZEOF_LONGLONG:
                store_i64(buf, idx * 8, val)
                ok = 1

            elif ch == CH_B and isz == 1 and val >= 0 and val <= 255:
                store_u8(buf, idx, u8(val))
                ok = 1

            elif ch == CH_b and isz == 1 and val >= -128 and val <= 127:
                store_i8(buf, idx, i8(val))
                ok = 1

            elif ch == CH_H and isz == SIZEOF_SHORT and val >= 0 and val <= 65535:
                store_u16(buf, idx * SIZEOF_SHORT, u16(val))
                ok = 1

            elif ch == CH_h and isz == SIZEOF_SHORT and val >= -32768 and val <= 32767:
                store_i16(buf, idx * SIZEOF_SHORT, i16(val))
                ok = 1

            elif ch == CH_I and isz == SIZEOF_INT and val >= 0 and val <= 4294967295:
                store_u32(buf, idx * SIZEOF_INT, u32(val))
                ok = 1

            elif ch == CH_d and isz == 8:
                store_f64(buf, idx * 8, f64(val))
                ok = 1

    cpy.PyBuffer_Release(view_p)
    return ok


# cpy: Modules/arraymodule.c:array_array_append_impl
@mir_fn
def ll_array_append_int(arr: ptr, val: i64) -> i32:
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR) and likely(mutex_trylock(arr)):
        ok_f: i32 = 0
        if load_i64(arr, ARR_EXPORTS_OFF) == 0:
            sz: i64 = load_i64(arr, ARR_SIZE_OFF)
            alloc: i64 = load_i64(arr, ARR_ALLOC_OFF)
            if sz < alloc:
                buf_f: ptr = load_ptr(arr, ARR_ITEM_OFF)
                tc: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
                if tc == CH_I and val >= 0 and val <= 4294967295:
                    store_u32(buf_f, sz * SIZEOF_INT, u32(val))
                    ok_f = 1
                elif tc == CH_q:
                    store_i64(buf_f, sz * 8, val)
                    ok_f = 1
                elif tc == CH_i and val >= INT_MIN and val <= INT_MAX:
                    store_i32(buf_f, sz * SIZEOF_INT, i32(val))
                    ok_f = 1
                elif tc == CH_B and val >= 0 and val <= 255:
                    store_u8(buf_f, sz, u8(val))
                    ok_f = 1
                elif tc == CH_l and val >= LONG_MIN and val <= LONG_MAX:
                    if SIZEOF_LONG == 8:
                        store_i64(buf_f, sz * 8, val)
                    else:
                        store_i32(buf_f, sz * 4, i32(val))
                    ok_f = 1
                elif tc == CH_h and val >= -32768 and val <= 32767:
                    store_i16(buf_f, sz * SIZEOF_SHORT, i16(val))
                    ok_f = 1
                elif tc == CH_H and val >= 0 and val <= 65535:
                    store_u16(buf_f, sz * SIZEOF_SHORT, u16(val))
                    ok_f = 1
                elif tc == CH_b and val >= -128 and val <= 127:
                    store_i8(buf_f, sz, i8(val))
                    ok_f = 1
                elif tc == CH_d:
                    store_f64(buf_f, sz * 8, f64(val))
                    ok_f = 1
                if ok_f != 0:
                    atomic_store_i64_relaxed(arr, ARR_SIZE_OFF, sz + 1)
        mutex_unlock(arr)
        if ok_f != 0:
            return 1

    if ARRAY_APPEND_METH != 0 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR):
        py_val: ptr = cpy.PyLong_FromLongLong(val)
        if unlikely(py_val == NULL):
            cpy.PyErr_Clear()
            return 0
        res: ptr = call_ptr(ARRAY_APPEND_METH, ptr, (ptr, arr), (ptr, py_val))
        cpy.Py_DecRef(py_val)
        if unlikely(res == NULL):
            cpy.PyErr_Clear()
            return 0
        cpy.Py_DecRef(res)
        return 1

    return 0


# cpy: Modules/arraymodule.c:array_array_pop_impl
@mir_fn
def ll_array_pop_int(arr: ptr, out: ptr) -> i32:
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR) and likely(mutex_trylock(arr)):
        ok_f: i32 = 0
        if load_i64(arr, ARR_EXPORTS_OFF) == 0:
            sz: i64 = load_i64(arr, ARR_SIZE_OFF)
            if sz > 0:
                idx: i64 = sz - 1
                buf_f: ptr = load_ptr(arr, ARR_ITEM_OFF)
                tc: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
                vf: i64 = 0
                matched_f: bool_ = True
                if tc == CH_I:
                    vf = i64(load_u32(buf_f, idx * SIZEOF_INT))
                elif tc == CH_q:
                    vf = load_i64(buf_f, idx * 8)
                elif tc == CH_i:
                    vf = i64(load_i32(buf_f, idx * SIZEOF_INT))
                elif tc == CH_B:
                    vf = i64(load_u8(buf_f, idx))
                elif tc == CH_l:
                    if SIZEOF_LONG == 8:
                        vf = load_i64(buf_f, idx * 8)
                    else:
                        vf = i64(load_i32(buf_f, idx * 4))
                elif tc == CH_h:
                    vf = i64(load_i16(buf_f, idx * SIZEOF_SHORT))
                elif tc == CH_b:
                    vf = i64(load_i8(buf_f, idx))
                elif tc == CH_H:
                    vf = i64(load_u16(buf_f, idx * SIZEOF_SHORT))
                else:
                    matched_f = False

                if matched_f and vf >= -COMPACT_INT_LIMIT and vf < COMPACT_INT_LIMIT:
                    atomic_store_i64_relaxed(arr, ARR_SIZE_OFF, idx)
                    store_i64(out, vf)
                    ok_f = 1
        mutex_unlock(arr)
        return ok_f

    return 0


# cpy: Modules/arraymodule.c:arrayiter_next
@mir_fn
def ll_array_viter_next_int(arr: ptr, idx: i64, out: ptr) -> i32:
    # Returns: 1 = item stored to `*out`, 0 = exhausted, -1 = leave to interpreter (unsupported tc / non-s59 / lock).
    if unlikely(idx < 0):
        return 0
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR) and likely(mutex_trylock(arr)):
        nf: i64 = load_i64(arr, ARR_SIZE_OFF)
        if u64(idx) >= u64(nf):
            mutex_unlock(arr)
            return 0
        buf_f: ptr = load_ptr(arr, ARR_ITEM_OFF)
        tc: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
        vf: i64 = 0
        matched_f: bool_ = True
        if tc == CH_I:
            vf = i64(load_u32(buf_f, idx * SIZEOF_INT))
        elif tc == CH_q:
            vf = load_i64(buf_f, idx * 8)
        elif tc == CH_i:
            vf = i64(load_i32(buf_f, idx * SIZEOF_INT))
        elif tc == CH_B:
            vf = i64(load_u8(buf_f, idx))
        elif tc == CH_l:
            if SIZEOF_LONG == 8:
                vf = load_i64(buf_f, idx * 8)
            else:
                vf = i64(load_i32(buf_f, idx * 4))
        elif tc == CH_h:
            vf = i64(load_i16(buf_f, idx * SIZEOF_SHORT))
        elif tc == CH_b:
            vf = i64(load_i8(buf_f, idx))
        elif tc == CH_H:
            vf = i64(load_u16(buf_f, idx * SIZEOF_SHORT))
        else:
            matched_f = False

        rc: i32 = -1
        if matched_f and vf >= -COMPACT_INT_LIMIT and vf < COMPACT_INT_LIMIT:
            store_i64(out, vf)
            rc = 1
        mutex_unlock(arr)
        return rc

    return -1


# cpy: Objects/tupleobject.c:tuple_richcompare, Objects/unicodeobject.c:PyUnicode_Compare
@mir_inline
def _elem_order_cmp(a: ptr, b: ptr) -> i32:
    # Returns: -2 = bail/slow, -1 = a < b, 0 = a == b, 1 = a > b, 2 = unordered (NaN).
    if a == b:
        return 0
    ta: ptr = PyObj(a).ob_type
    tb: ptr = PyObj(b).ob_type
    if ta == BOOL_TYPE_ADDR and tb == BOOL_TYPE_ADDR:
        return -1 if a == FALSE_ADDR else 1

    if (ta == INT_TYPE_ADDR or ta == BOOL_TYPE_ADDR) and (tb == INT_TYPE_ADDR or tb == BOOL_TYPE_ADDR):  # noqa: SIM109
        buf: ptr = stack_alloc(16)
        if not try_int64(a, buf) or not try_int64(b, buf + 8):
            return -2
        ai: i64 = load_i64(buf)
        bi: i64 = load_i64(buf + 8)
        if ai < bi:
            return -1
        if ai > bi:
            return 1
        return 0

    if ta == UNICODE_TYPE_ADDR and tb == UNICODE_TYPE_ADDR:
        ua = PyUnicode(a)
        ub = PyUnicode(b)
        if (
                (ua.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE and
                (ub.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE
        ):
            la: i64 = ua.length
            lb: i64 = ub.length
            mn: i64 = la if la < lb else lb
            if mn > 0:
                c: i32 = cpy.memcmp(a + ASCII_OBJECT_SIZE, b + ASCII_OBJECT_SIZE, u64(mn))
                if c != 0:
                    return -1 if c < 0 else 1
            if la < lb:
                return -1
            if la > lb:
                return 1
            return 0
        uc: i32 = cpy.PyUnicode_Compare(a, b)
        if uc < 0:
            return -1
        if uc > 0:
            return 1
        return 0

    if ta == FLOAT_TYPE_ADDR and tb == FLOAT_TYPE_ADDR:
        af: f64 = PyFloat(a).ob_fval
        bf: f64 = PyFloat(b).ob_fval
        if af < bf:
            return -1
        if af > bf:
            return 1
        if af == bf:
            return 0
        return 2

    if ta == BYTES_TYPE_ADDR and tb == BYTES_TYPE_ADDR:
        bla: i64 = PyBytes(a).ob_size
        blb: i64 = PyBytes(b).ob_size
        bmn: i64 = bla if bla < blb else blb
        if bmn > 0:
            bc: i32 = cpy.memcmp(a + BYTES_SVAL_OFF, b + BYTES_SVAL_OFF, u64(bmn))
            if bc != 0:
                return -1 if bc < 0 else 1
        if bla < blb:
            return -1
        if bla > blb:
            return 1
        return 0

    return -2


# cpy: none (pure order-op dispatch helper for tuple_richcompare)
@mir_inline
def _apply_order_op(op_code: i32, cmp_res: i32) -> i32:
    # op_code: 0 = lt, 1 = le, 2 = gt, 3 = ge
    if cmp_res == -2:
        return -1
    if cmp_res == 2:
        return 0
    if op_code == 0:
        return 1 if cmp_res < 0 else 0
    if op_code == 1:
        return 1 if cmp_res <= 0 else 0
    if op_code == 2:
        return 1 if cmp_res > 0 else 0
    return 1 if cmp_res >= 0 else 0


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple_order_cmp(op_code: i32, a: ptr, b: ptr) -> i32:
    na: i64 = PyTuple(a).ob_size
    nb: i64 = PyTuple(b).ob_size
    n: i64 = na if na < nb else nb
    ia: ptr = a + TUPLE_ITEMS_OFF
    ib: ptr = b + TUPLE_ITEMS_OFF
    i: i64 = 0
    while i < n:
        c: i32 = _elem_order_cmp(load_ptr(ia, i * 8), load_ptr(ib, i * 8))
        if c != 0:
            return _apply_order_op(op_code, c)
        i = i + 1
    lc: i32 = -1 if na < nb else (1 if na > nb else 0)
    return _apply_order_op(op_code, lc)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple2_vs_tuple_order_cmp(op_code: i32, a0: ptr, a1: ptr, other: ptr, swapped: i32) -> i32:
    nb: i64 = PyTuple(other).ob_size
    if nb == 0:
        lc0: i32 = -1 if swapped != 0 else 1
        return _apply_order_op(op_code, lc0)
    ib: ptr = other + TUPLE_ITEMS_OFF
    b0: ptr = load_ptr(ib, 0)
    c0: i32 = _elem_order_cmp(b0, a0) if swapped != 0 else _elem_order_cmp(a0, b0)
    if c0 != 0:
        return _apply_order_op(op_code, c0)
    if nb == 1:
        lc1: i32 = -1 if swapped != 0 else 1
        return _apply_order_op(op_code, lc1)
    b1: ptr = load_ptr(ib, 8)
    c1: i32 = _elem_order_cmp(b1, a1) if swapped != 0 else _elem_order_cmp(a1, b1)
    if c1 != 0:
        return _apply_order_op(op_code, c1)
    if nb == 2:
        return _apply_order_op(op_code, 0)
    lc2: i32 = 1 if swapped != 0 else -1
    return _apply_order_op(op_code, lc2)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple2_pair_order_cmp(op_code: i32, a0: ptr, a1: ptr, b0: ptr, b1: ptr) -> i32:
    c0: i32 = _elem_order_cmp(a0, b0)
    if c0 != 0:
        return _apply_order_op(op_code, c0)
    c1: i32 = _elem_order_cmp(a1, b1)
    return _apply_order_op(op_code, c1)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple3_pair_order_cmp(op_code: i32, a0: ptr, a1: ptr, a2: ptr, b0: ptr, b1: ptr, b2: ptr) -> i32:
    c0: i32 = _elem_order_cmp(a0, b0)
    if c0 != 0:
        return _apply_order_op(op_code, c0)
    c1: i32 = _elem_order_cmp(a1, b1)
    if c1 != 0:
        return _apply_order_op(op_code, c1)
    c2: i32 = _elem_order_cmp(a2, b2)
    return _apply_order_op(op_code, c2)


# cpy: Modules/_bisectmodule.c:internal_bisect_right, Modules/_bisectmodule.c:internal_bisect_left
@mir_fn
def ll_bisect_int(seq: ptr, x: i64, is_right: i32, tid: u64) -> i64:
    # Free-threaded pure binary search for `bisect.bisect_right` / `bisect.bisect_left` on `tuple[int, ...]` or
    # `list[int]`. Returns insertion index `>= 0`, or `-1` to bail cleanly on other types, lock contention, or
    # non-compact-int elements.
    o = PyObj(seq)
    tp: ptr = o.ob_type
    locked: i32 = 0
    hi: i64 = 0
    items: ptr = NULL
    if tp == TUPLE_TYPE_ADDR:
        hi = PyTuple(seq).ob_size
        items = seq + TUPLE_ITEMS_OFF
    elif tp == LIST_TYPE_ADDR:
        if not (
                o.ob_ref_local == u32(1) and o.ob_tid == tid and o.ob_ref_shared == 0 and
                atomic_load_u8_relaxed(seq, OB_MUTEX_OFF) == u8(0)
        ):
            if not mutex_trylock(seq):
                return -1
            locked = 1
        hi = PyList(seq).ob_size
        items = PyList(seq).ob_item
    else:
        return -1

    lo: i64 = 0
    ibuf: ptr = stack_alloc(8)
    while lo < hi:
        mid: i64 = (lo + hi) >> 1
        elem: ptr = load_ptr(items, mid * 8)
        if unlikely(elem == NULL or PyObj(elem).ob_type != INT_TYPE_ADDR or not try_int64(elem, ibuf)):
            if locked != 0:
                mutex_unlock(seq)
            return -1
        ev: i64 = load_i64(ibuf)
        if is_right != 0:
            if x < ev:
                hi = mid
            else:
                lo = mid + 1
        elif ev < x:
            lo = mid + 1
        else:
            hi = mid

    if locked != 0:
        mutex_unlock(seq)
    return lo


# cpy: Python/lock.c:PyMutex_Lock, Include/cpython/pylock.h:_PyMutex_Lock
@mir_fn
def ll_lock_array_slot(
        arr: ptr,
        tid: u64,
        slots: ptr,
        count: i64,
        slot: i64,
        cache_buf: ptr,
        cache_count: i64,
) -> i32:
    """
    Multi-threaded slow path for loop-scoped `ArrayBuf`:
    - Return 1 without locking if `arr` is thread-unique or already held in `slots[0..count-1]` or `cache_buf`.
    - Otherwise try non-blocking `mutex_trylock(arr)`; on success store `slots[slot] = arr` and return 1.
    - Return 0 on contention.
    """

    if (
            atomic_load_u64_relaxed(arr, OB_TID_OFF) == tid and
            atomic_load_u32_relaxed(arr, OB_REF_LOCAL_OFF) == u32(1) and
            atomic_load_u64_relaxed(arr, OB_REF_SHARED_OFF) == u64(0)
    ):
        return i32(1)
    j: i64 = 0
    while j < count:
        if load_ptr(slots, j << 3) == arr:
            return i32(1)
        j += 1
    k: i64 = 0
    while k < cache_count:
        raw_c: ptr = load_ptr(cache_buf + 8 + k * 24, 16)
        if raw_c != NULL and (u64(raw_c) & ~u64(1)) == u64(arr) and (u64(raw_c) & u64(1)) != u64(0):
            return i32(1)
        k += 1
    if mutex_trylock(arr):
        store_ptr(slots, slot << 3, arr)
        return i32(1)
    return i32(0)


# cpy: Python/lock.c:PyMutex_Lock, Include/cpython/pylock.h:_PyMutex_Lock
@mir_fn
def ll_acquire_array_inline(
        arr: ptr,
        tid: u64,
        slots: ptr,
        count: i64,
        cache_buf: ptr,
        cache_count: i64,
) -> i32:
    """
    Multi-threaded slow path for single-op unhoisted array access:
    - Return 0 (no unlock needed) if `arr` is thread-unique or already held in `slots[0..count-1]` or `cache_buf`.
    - Return 1 (caller must unlock) if `mutex_trylock(arr)` succeeded.
    - Return -1 on contention.
    """

    if (
            atomic_load_u64_relaxed(arr, OB_TID_OFF) == tid and
            atomic_load_u32_relaxed(arr, OB_REF_LOCAL_OFF) == u32(1) and
            atomic_load_u64_relaxed(arr, OB_REF_SHARED_OFF) == u64(0)
    ):
        return i32(0)
    j: i64 = 0
    while j < count:
        if load_ptr(slots, j << 3) == arr:
            return i32(0)
        j += 1
    k: i64 = 0
    while k < cache_count:
        raw_c: ptr = load_ptr(cache_buf + 8 + k * 24, 16)
        if raw_c != NULL and (u64(raw_c) & ~u64(1)) == u64(arr) and (u64(raw_c) & u64(1)) != u64(0):
            return i32(0)
        k += 1
    if mutex_trylock(arr):
        return i32(1)
    return i32(-1)


# cpy: Python/lock.c:PyMutex_Unlock, Include/cpython/pylock.h:_PyMutex_Unlock
@mir_fn
def ll_unlock_array_slots(slots: ptr, n: i64) -> None:
    """Release any non-NULL `array.array` pointers stored in `slots[0..n-1]` (reverse order)."""

    i: i64 = n - 1
    while i >= 0:
        arr: ptr = load_ptr(slots, i << 3)
        if arr != NULL:
            store_ptr(slots, i << 3, NULL)
            mutex_unlock(arr)
        i -= 1


# cpy: Python/lock.c:PyMutex_Unlock, Include/cpython/pylock.h:_PyMutex_Unlock
@mir_fn
def ll_array_cache_clear(cache_buf: ptr, lo: i64, count: i64, tid: u64) -> None:
    """
    Clear reloadable `ArrayCache` slots `[lo .. lo + count - 1]` in `cache_buf`:
    - Pass 1 unlocks every mutex-locked `array.array` (bit 0 set on `locked_arr`) while all refs stay alive.
    - Pass 2 zeroes `(buf, eff_len, locked_arr)`, decrements `cache_buf->any_locked`, and decrefs each owned ref.
    """

    i: i64 = lo + count - 1
    while i >= lo:
        ent: ptr = cache_buf + 8 + i * 24
        raw: ptr = load_ptr(ent, 16)
        if raw != NULL and (u64(raw) & u64(1)) != u64(0):
            mutex_unlock(ptr(u64(raw) & ~u64(1)))
        i -= 1

    i = lo + count - 1
    while i >= lo:
        ent2: ptr = cache_buf + 8 + i * 24
        raw2: ptr = load_ptr(ent2, 16)
        store_ptr(ent2, 0, NULL)
        store_i64(ent2, 8, 0)
        if raw2 != NULL:
            store_ptr(ent2, 16, NULL)
            store_i64(cache_buf, 0, load_i64(cache_buf, 0) - 1)
            decref(ptr(u64(raw2) & ~u64(1)), tid)
        i -= 1


# cpy: Modules/arraymodule.c:array_item, Python/lock.c:PyMutex_Lock, Include/cpython/pylock.h:_PyMutex_Lock
@mir_fn
def ll_array_cache_load_batch(
        cache_buf: ptr,
        total_slots: i64,
        specs_buf: ptr,
        n_specs: i64,
        tstate: ptr,
        tid: u64,
) -> None:
    """
    Populate `n_specs` reloadable `ArrayCache` entries in `cache_buf` from `specs_buf` (`[owner, owner_cls, packed]`
    per 24-byte entry where `packed = slot | (tc << 8) | (field_off << 16)`). Never raises or deopts; sets
    `(buf=NULL, eff_len=0)` on any mismatch or MT contention so consumers take their cold fallback cleanly.
    """

    if ARR_VALID == 0 or n_specs <= 0:
        return

    # Defensive: if any target slot still holds a locked/owned MT ref, clear the target slot span first.
    if unlikely(load_i64(cache_buf, 0) != 0):
        min_s: i64 = total_slots
        max_s: i64 = -1
        has_stale: i32 = 0
        k: i64 = 0
        while k < n_specs:
            pk: i64 = load_i64(specs_buf + k * 24, 16)
            sk: i64 = pk & 0xFF
            if sk < min_s:
                min_s = sk
            if sk > max_s:
                max_s = sk
            if load_ptr(cache_buf + 8 + sk * 24, 16) != NULL:
                has_stale = 1
            k += 1
        if has_stale != 0 and max_s >= min_s:
            stub_call(ll_array_cache_clear, cache_buf, min_s, max_s - min_s + 1, tid)

    st: ptr = atomic_load_ptr_acquire(ST_HEAD_ADDR)
    is_st: bool_ = (
        st != NULL and
        atomic_load_ptr_relaxed(load_ptr(tstate, TSTATE_INTERP_OFF), INTERP_THREADS_HEAD_OFF) == st
    )

    if likely(is_st):
        i: i64 = 0
        while i < n_specs:
            ent: ptr = specs_buf + i * 24
            owner: ptr = load_ptr(ent, 0)
            owner_cls: ptr = load_ptr(ent, 8)
            packed: i64 = load_i64(ent, 16)
            slot: i64 = packed & 0xFF
            want_tc: u8 = u8((packed >> 8) & 0xFF)
            field_off: i64 = packed >> 16
            dst: ptr = cache_buf + 8 + slot * 24
            arr: ptr = owner
            if field_off >= 0:
                if unlikely(owner == NULL or PyObj(owner).ob_type != owner_cls):
                    store_ptr(dst, 0, NULL)
                    store_i64(dst, 8, 0)
                    i += 1
                    continue
                arr = load_ptr(owner, field_off)
            if likely(arr != NULL) and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR):
                tc: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
                if likely(tc == want_tc or (SIZEOF_LONG == 8 and want_tc == u8(CH_q) and tc == u8(CH_l))):
                    buf: ptr = load_ptr(arr, ARR_ITEM_OFF)
                    if likely(buf != NULL):
                        store_ptr(dst, 0, buf)
                        store_i64(dst, 8, load_i64(arr, ARR_SIZE_OFF))
                        i += 1
                        continue
            store_ptr(dst, 0, NULL)
            store_i64(dst, 8, 0)
            i += 1
        return

    # Multi-threaded path: acquire owned ref + deduplicated `ob_mutex` per target `array.array`.
    mi: i64 = 0
    while mi < n_specs:
        ment: ptr = specs_buf + mi * 24
        mowner: ptr = load_ptr(ment, 0)
        mowner_cls: ptr = load_ptr(ment, 8)
        mpacked: i64 = load_i64(ment, 16)
        mslot: i64 = mpacked & 0xFF
        mwant_tc: u8 = u8((mpacked >> 8) & 0xFF)
        mfield_off: i64 = mpacked >> 16
        mdst: ptr = cache_buf + 8 + mslot * 24
        marr: ptr = NULL
        if mfield_off >= 0:
            if mowner != NULL and PyObj(mowner).ob_type == mowner_cls:
                mslot_addr: ptr = mowner + mfield_off
                mv: ptr = atomic_load_ptr_acquire(mslot_addr)
                if mv != NULL:
                    marr = sr_try_new_compare_strong(mslot_addr, mv, tid)
        elif mowner != NULL:
            marr = mowner
            incref(marr, tid)

        if marr == NULL:
            store_ptr(mdst, 0, NULL)
            store_i64(mdst, 8, 0)
            mi += 1
            continue

        if PyObj(marr).ob_type != ARRAY_TYPE_ADDR:
            decref(marr, tid)
            store_ptr(mdst, 0, NULL)
            store_i64(mdst, 8, 0)
            mi += 1
            continue

        mtc: u8 = load_u8(load_ptr(marr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
        if not (mtc == mwant_tc or (SIZEOF_LONG == 8 and mwant_tc == u8(CH_q) and mtc == u8(CH_l))):
            decref(marr, tid)
            store_ptr(mdst, 0, NULL)
            store_i64(mdst, 8, 0)
            mi += 1
            continue

        already: i32 = 0
        mj: i64 = 0
        while mj < total_slots:
            r_j: ptr = load_ptr(cache_buf + 8 + mj * 24, 16)
            if r_j != NULL and (u64(r_j) & ~u64(1)) == u64(marr) and (u64(r_j) & u64(1)) != u64(0):
                already = 1
                break
            mj += 1

        mraw: ptr = NULL
        if already != 0:
            mraw = marr
        elif mutex_trylock(marr):
            mraw = ptr(u64(marr) | u64(1))
        else:
            decref(marr, tid)
            store_ptr(mdst, 0, NULL)
            store_i64(mdst, 8, 0)
            mi += 1
            continue

        mbuf: ptr = load_ptr(marr, ARR_ITEM_OFF)
        mn: i64 = load_i64(marr, ARR_SIZE_OFF)
        if mbuf != NULL:
            store_ptr(mdst, 0, mbuf)
            store_i64(mdst, 8, mn)
        else:
            store_ptr(mdst, 0, NULL)
            store_i64(mdst, 8, 0)
        store_ptr(mdst, 16, mraw)
        store_i64(cache_buf, 0, load_i64(cache_buf, 0) + 1)
        mi += 1


# cpy: Modules/arraymodule.c:array_item
@mir_fn
def ll_array_cache_slow_get_int(
        owner: ptr,
        field_off: i64,
        owner_cls: ptr,
        idx: i64,
        out: ptr,
        tid: u64,
) -> i32:
    if field_off < 0:
        return stub_call(paal_array_get_int, owner, idx, out)
    if unlikely(owner == NULL or PyObj(owner).ob_type != owner_cls):
        return i32(0)
    slot_addr: ptr = owner + field_off
    v: ptr = atomic_load_ptr_acquire(slot_addr)
    if unlikely(v == NULL):
        return i32(0)
    arr: ptr = sr_try_new_compare_strong(slot_addr, v, tid)
    if unlikely(arr == NULL):
        return i32(0)
    ok: i32 = stub_call(paal_array_get_int, arr, idx, out)
    decref(arr, tid)
    return ok


# cpy: Modules/arraymodule.c:array_ass_subscr
@mir_fn
def ll_array_cache_slow_set_int(
        owner: ptr,
        field_off: i64,
        owner_cls: ptr,
        idx: i64,
        val: i64,
        tid: u64,
) -> i32:
    if field_off < 0:
        return stub_call(paal_array_set_int, owner, idx, val)
    if unlikely(owner == NULL or PyObj(owner).ob_type != owner_cls):
        return i32(0)
    slot_addr: ptr = owner + field_off
    v: ptr = atomic_load_ptr_acquire(slot_addr)
    if unlikely(v == NULL):
        return i32(0)
    arr: ptr = sr_try_new_compare_strong(slot_addr, v, tid)
    if unlikely(arr == NULL):
        return i32(0)
    ok: i32 = stub_call(paal_array_set_int, arr, idx, val)
    decref(arr, tid)
    return ok


# cpy: Modules/arraymodule.c:array_item
@mir_fn
def ll_array_cache_slow_get_double(
        owner: ptr,
        field_off: i64,
        owner_cls: ptr,
        idx: i64,
        out: ptr,
        tid: u64,
) -> i32:
    if field_off < 0:
        return stub_call(paal_array_get_double, owner, idx, out)
    if unlikely(owner == NULL or PyObj(owner).ob_type != owner_cls):
        return i32(0)
    slot_addr: ptr = owner + field_off
    v: ptr = atomic_load_ptr_acquire(slot_addr)
    if unlikely(v == NULL):
        return i32(0)
    arr: ptr = sr_try_new_compare_strong(slot_addr, v, tid)
    if unlikely(arr == NULL):
        return i32(0)
    ok: i32 = stub_call(paal_array_get_double, arr, idx, out)
    decref(arr, tid)
    return ok


# cpy: Modules/arraymodule.c:array_ass_subscr
@mir_fn
def ll_array_cache_slow_set_double(
        owner: ptr,
        field_off: i64,
        owner_cls: ptr,
        idx: i64,
        val: f64,
        tid: u64,
) -> i32:
    if field_off < 0:
        return stub_call(paal_array_set_double, owner, idx, val)
    if unlikely(owner == NULL or PyObj(owner).ob_type != owner_cls):
        return i32(0)
    slot_addr: ptr = owner + field_off
    v: ptr = atomic_load_ptr_acquire(slot_addr)
    if unlikely(v == NULL):
        return i32(0)
    arr: ptr = sr_try_new_compare_strong(slot_addr, v, tid)
    if unlikely(arr == NULL):
        return i32(0)
    ok: i32 = stub_call(paal_array_set_double, arr, idx, val)
    decref(arr, tid)
    return ok


# cpy: Objects/call.c:PyObject_CallOneArg
@mir_fn
def paal_type_call1(cls: ptr, a0: ptr) -> ptr:
    """Invoke a 1-arg pure immutable C type constructor (e.g. `array.array(tc)`, `range(stop)`)."""

    return cpy.PyObject_CallOneArg(cls, a0)


# cpy: Objects/call.c:PyObject_Vectorcall
@mir_fn
def paal_type_call2(cls: ptr, a0: ptr, a1: ptr) -> ptr:
    """Invoke a 2-arg pure immutable C type constructor (e.g. `array.array(tc, init)`, `range(start, stop)`)."""

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, a0)
    store_ptr(args, 8, a1)
    return cpy.PyObject_Vectorcall(cls, args, u64(2), NULL)


# cpy: Objects/call.c:PyObject_Vectorcall
@mir_fn
def paal_type_call3(cls: ptr, a0: ptr, a1: ptr, a2: ptr) -> ptr:
    """Invoke a 3-arg pure immutable C type constructor (e.g. `range(start, stop, step)`)."""

    args: ptr = stack_alloc(24)
    store_ptr(args, 0, a0)
    store_ptr(args, 8, a1)
    store_ptr(args, 16, a2)
    return cpy.PyObject_Vectorcall(cls, args, u64(3), NULL)


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_list_item', ll_list_item)
    reg.register('ll_bisect_int', ll_bisect_int)
    reg.register('paal_str_item', paal_str_item)
    reg.register('paal_str_slice', paal_str_slice)
    reg.register('paal_bytes_slice', paal_bytes_slice)
    reg.register('paal_bytes_eq', paal_bytes_eq)
    reg.register('paal_bytes_concat', paal_bytes_concat)
    reg.register('paal_bytes_concat3', paal_bytes_concat3)
    reg.register('paal_bytes_join_arr', paal_bytes_join_arr)
    reg.register('paal_bytearray_iadd_bytes', paal_bytearray_iadd_bytes)
    reg.register('ll_bytearray_item', ll_bytearray_item)
    reg.register('ll_bytearray_store', ll_bytearray_store)
    reg.register('ll_bytearray_slice', ll_bytearray_slice)
    reg.register('ll_str_repeat', ll_str_repeat)
    reg.register('ll_tuple_slice', ll_tuple_slice)
    reg.register('ll_tuple_concat', ll_tuple_concat)
    reg.register('ll_list_to_tuple', ll_list_to_tuple)
    reg.register('ll_tuple_splice', ll_tuple_splice)
    reg.register('ll_tuple_order_cmp', ll_tuple_order_cmp)
    reg.register('ll_tuple2_vs_tuple_order_cmp', ll_tuple2_vs_tuple_order_cmp)
    reg.register('ll_tuple2_pair_order_cmp', ll_tuple2_pair_order_cmp)
    reg.register('ll_tuple3_pair_order_cmp', ll_tuple3_pair_order_cmp)
    reg.register('paal_list_slice', paal_list_slice)
    reg.register('ll_list_slice', ll_list_slice)
    reg.register('ll_list_slice_step', ll_list_slice_step)
    reg.register('ll_list_store_slice', ll_list_store_slice)
    reg.register('ll_list_reverse_prefix', ll_list_reverse_prefix)
    reg.register('ll_list_clear_nofin', ll_list_clear_nofin)
    reg.register('ll_list_clear', ll_list_clear)
    reg.register('ll_list_repeat', ll_list_repeat)
    reg.register('paal_list_extend_seq', paal_list_extend_seq)
    reg.register('paal_list_viter_next', paal_list_viter_next)
    reg.register('ll_list_append_steal', ll_list_append_steal)
    reg.register('paal_store_subscr_list_int', paal_store_subscr_list_int)
    reg.register('ll_store_subscr_list_int_keep', ll_store_subscr_list_int_keep)
    reg.register('paal_unpack_list', paal_unpack_list)
    reg.register('ll_unpack_list', ll_unpack_list)
    reg.register('paal_fast_len', paal_fast_len)
    reg.register('paal_array_get_double', paal_array_get_double)
    reg.register('paal_array_set_double', paal_array_set_double)
    reg.register('paal_array_get_int', paal_array_get_int)
    reg.register('paal_array_set_int', paal_array_set_int)
    reg.register('ll_array_append_int', ll_array_append_int)
    reg.register('ll_array_pop_int', ll_array_pop_int)
    reg.register('ll_array_viter_next_int', ll_array_viter_next_int)
    reg.register('ll_lock_array_slot', ll_lock_array_slot)
    reg.register('ll_acquire_array_inline', ll_acquire_array_inline)
    reg.register('ll_unlock_array_slots', ll_unlock_array_slots)
    reg.register('ll_array_cache_clear', ll_array_cache_clear)
    reg.register('ll_array_cache_load_batch', ll_array_cache_load_batch)
    reg.register('ll_array_cache_slow_get_int', ll_array_cache_slow_get_int)
    reg.register('ll_array_cache_slow_set_int', ll_array_cache_slow_set_int)
    reg.register('ll_array_cache_slow_get_double', ll_array_cache_slow_get_double)
    reg.register('ll_array_cache_slow_set_double', ll_array_cache_slow_set_double)
    reg.register('paal_type_call1', paal_type_call1)
    reg.register('paal_type_call2', paal_type_call2)
    reg.register('paal_type_call3', paal_type_call3)
