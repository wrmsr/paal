"""Pure-Python MIR intrinsics for `list` operations, `len`, `bisect`, and fast type calls."""
import array
import typing as ta

from ...cpy.layout import array_layout
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import PyDict
from ..layouts import PyList
from ..layouts import PyMemoryView
from ..layouts import PyObj
from ..layouts import PySet
from ..layouts import PyTuple
from ..layouts import PyType
from ..layouts import PyUnicode
from ..layouts import PyVarObj
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_i64_relaxed
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_u8_relaxed
from ..types import atomic_store_ptr_release
from ..types import atomic_store_u8_relaxed
from ..types import bool_
from ..types import call_ptr
from ..types import cpy
from ..types import decref
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import likely
from ..types import load_f64
from ..types import load_i64
from ..types import load_ptr
from ..types import load_sr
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
from ..types import sr_xclose
from ..types import stack_alloc
from ..types import store_i64
from ..types import store_ptr
from ..types import store_sr
from ..types import stub_call
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .ints import try_int64
from .runtime import ll_sr_new


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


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
NONE_ADDR: int = LL['none_addr']
DICT_TYPE_ADDR: int = OBJ.dict_type_addr
FROZENDICT_TYPE_ADDR: int = OBJ.frozendict_type_addr
SET_TYPE_ADDR: int = LL['set_type_addr']
FROZENSET_TYPE_ADDR: int = LL['frozenset_type_addr']
MEMORYVIEW_TYPE_ADDR: int = LL['memoryview_type_addr']
OB_MUTEX_OFF: int = LL['ob_mutex_offset']
CS_SIZE: int = LL['critical_section_size']
GC_BITS_SHARED: int = OBJ.gc_bits_shared
IMMORTAL_LOCAL: int = ScalarInt(OBJ.immortal_refcnt_local)
TPFLAGS_HEAPTYPE: int = ROTE['tpflags_heaptype']
TSTATE_REFCOUNTS_SIZE_OFF: int = LL['tstate_refcounts_size_offset']
HEAPTYPE_UNIQUE_ID_OFF: int = LL['heaptype_unique_id_offset']
LIST_ITEMS_OFF: int = OBJ.list_items_offset
STACKREF_NULL: int = OBJ.stackref_null
LIST_SQ_REPEAT: int = LL['list_sq_repeat_addr']
EMPTY_TUPLE_ADDR: int = id(())
TPFLAGS_HAVE_GC: int = LL['tpflags_have_gc']
OB_GC_BITS_OFF: int = OBJ.ob_gc_bits_offset
GC_BITS_TRACKED: int = LL['gc_bits_tracked']
_ARR_LAY = array_layout()
ARR_VALID: int = 1 if _ARR_LAY.valid else 0
ARR_SIZE_OFF: int = _ARR_LAY.ob_size_offset
ARRAY_TYPE_ADDR: int = id(array.array)
MEMORYVIEW_RELEASED_FLAG: int = LL['memoryview_released_flag']


##
# List & generic sequence helpers


# cpy: Objects/listobject.c:_PyList_GetItemRefNoLock, Include/internal/pycore_object.h:_Py_TryIncrefFast
@mir_inline
def list_item_fast_inline(lst: ptr, idx: i64, tid: u64) -> sr:
    """
    Free-threaded lock-free inline fast path matching CPython 3.15t `list_get_item_ref` + `_Py_TryIncrefFast`:
    works identically under single- and multi-threaded execution (pure lock-free QSBR).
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
def list_store_local_inline(lst: ptr, idx: i64, val: sr, tid: u64) -> ptr:
    l_obj = PyList(lst)
    if (
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0) and
            l_obj.ob_ref_local == u32(1) and
            l_obj.ob_tid == tid and
            l_obj.ob_ref_shared == 0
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
def list_append_local_inline(lst: ptr, item: sr, tid: u64) -> i32:
    l_obj = PyList(lst)
    if (
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0) and
            l_obj.ob_ref_local == u32(1) and
            l_obj.ob_tid == tid and
            l_obj.ob_ref_shared == 0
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
            l_obj.ob_ref_local == u32(1) and
            l_obj.ob_tid == tid and
            l_obj.ob_ref_shared == 0 and
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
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
            l_obj.ob_ref_local != u32(1) or
            l_obj.ob_tid != tid or
            l_obj.ob_ref_shared != 0 or
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) != u8(0),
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


# cpy: Objects/listobject.c:list_subscript, Include/cpython/critical_section.h:PyCriticalSection_Begin
@mir_fn
def ll_list_item_status(lst: ptr, idx: i64, tid: u64) -> ptr:
    """
    Exact `list[idx]` for `IndexError` landings: returns a new ref on hit, or `NULL` strictly on out-of-bounds
    (never on contention - falls back to `PyCriticalSection` for shared lists).
    """

    hdr = PyObj(lst)
    if likely(
            hdr.ob_ref_local == u32(1) and
            hdr.ob_tid == tid and
            hdr.ob_ref_shared == i64(0) and
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0),
    ):
        l_obj = PyList(lst)
        sz: i64 = l_obj.ob_size
        if idx < 0:
            idx += sz
        if unlikely(u64(idx) >= u64(sz)):
            return NULL
        item: ptr = load_ptr(l_obj.ob_item, idx * 8)
        incref(item, tid)
        return item

    if likely(hdr.ob_tid == tid or (hdr.ob_gc_bits & GC_BITS_SHARED) != u8(0)):
        l_obj_lf = PyList(lst)
        sz_lf: i64 = l_obj_lf.ob_size
        idx_lf: i64 = idx + sz_lf if idx < 0 else idx
        if likely(u64(idx_lf) < u64(sz_lf)):
            items_lf: ptr = atomic_load_ptr_acquire(lst + LIST_ITEMS_OFF)
            if likely(items_lf != NULL and u64(idx_lf) < u64(load_i64(items_lf, -8))):
                slot_lf: ptr = items_lf + idx_lf * 8
                obj_lf: ptr = atomic_load_ptr_acquire(slot_lf)
                if likely(obj_lf != NULL):
                    got_lf: ptr = sr_try_new_compare_strong(slot_lf, obj_lf, tid)
                    if likely(got_lf != NULL):
                        return got_lf

    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, lst)
    l_obj2 = PyList(lst)
    sz2: i64 = l_obj2.ob_size
    if idx < 0:
        idx += sz2
    out: ptr = NULL
    if likely(u64(idx) < u64(sz2)):
        out = load_ptr(l_obj2.ob_item, idx * 8)
        incref(out, tid)
    cpy.PyCriticalSection_End(cs)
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
        track: bool_ = False
        i: i64 = 0
        while i < n:
            item: ptr = load_ptr(src, i * 8)
            incref(item, tid)
            itp: ptr = PyObj(item).ob_type
            if (PyType(itp).tp_flags & TPFLAGS_HAVE_GC) != 0:
                if (
                        itp != TUPLE_TYPE_ADDR or
                        (atomic_load_u8_relaxed(item, OB_GC_BITS_OFF) & u8(GC_BITS_TRACKED)) != u8(0)
                ):
                    track = True
            store_ptr(dst, i * 8, item)
            i += 1

        if not track:
            atomic_store_u8_relaxed(
                out,
                OB_GC_BITS_OFF,
                atomic_load_u8_relaxed(out, OB_GC_BITS_OFF) & u8(~GC_BITS_TRACKED),
            )
        return out

    res: ptr = cpy.PyList_AsTuple(lst)
    if unlikely(res == NULL):
        cpy.PyErr_Clear()
    return res


# cpy: Objects/listobject.c:list_slice_lock_held, Objects/listobject.c:_PyList_BinarySlice
@mir_fn
def ll_list_slice_locked(lst: ptr, start: i64, stop: i64, none_mask: i32) -> ptr:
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
def ll_list_slice(lst: ptr, start: i64, stop: i64, none_mask: i32, tid: u64) -> ptr:
    l_obj = PyList(lst)
    is_uniq: bool_ = (
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0) and
        l_obj.ob_ref_local == u32(1) and
        l_obj.ob_tid == tid and
        l_obj.ob_ref_shared == 0
    )
    if not is_uniq:
        if unlikely(not mutex_trylock(lst)):
            return stub_call(ll_list_slice_locked, lst, start, stop, none_mask)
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

    if not is_uniq:
        mutex_unlock(lst)
    return res


# cpy: Objects/listobject.c:list_slice_step_lock_held, Objects/listobject.c:list_slice_wrap
@mir_fn
def ll_list_slice_step(lst: ptr, start: i64, stop: i64, step: i64, none_mask: i32, tid: u64) -> ptr:
    if unlikely(step == 0):
        return NULL
    l_obj = PyList(lst)
    is_uniq: bool_ = (
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0) and
        l_obj.ob_ref_local == u32(1) and
        l_obj.ob_tid == tid and
        l_obj.ob_ref_shared == 0
    )
    if not is_uniq:
        if unlikely(not mutex_trylock(lst)):
            return NULL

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

    if not is_uniq:
        mutex_unlock(lst)
    return res


# cpy: Objects/listobject.c:list_ass_slice_lock_held, Objects/listobject.c:list_ass_slice
@mir_fn
def ll_list_store_slice(
        lst: ptr,
        start: i64,
        stop: i64,
        none_mask: i32,
        val: ptr,
        tid: u64,
) -> i32:
    if unlikely(val == lst):
        return 0
    vtp: ptr = PyObj(val).ob_type
    if unlikely(vtp != LIST_TYPE_ADDR and vtp != TUPLE_TYPE_ADDR):
        return 0
    l_obj = PyList(lst)
    lst_local: bool_ = (
        l_obj.ob_ref_local == u32(1) and
        l_obj.ob_tid == tid and
        l_obj.ob_ref_shared == 0 and
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
    )
    locked_lst: bool_ = False
    if not lst_local:
        if unlikely(not mutex_trylock(lst)):
            return 0
        locked_lst = True

    locked_val: bool_ = False
    if vtp == LIST_TYPE_ADDR:
        v_obj = PyList(val)
        val_local: bool_ = (
            v_obj.ob_ref_local == u32(1) and
            v_obj.ob_tid == tid and
            v_obj.ob_ref_shared == 0 and
            atomic_load_u8_relaxed(val, OB_MUTEX_OFF) == u8(0)
        )
        if not val_local:
            if unlikely(not mutex_trylock(val)):
                if locked_lst:
                    mutex_unlock(lst)
                return 0
            locked_val = True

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
        if locked_val:
            mutex_unlock(val)
        if locked_lst:
            mutex_unlock(lst)
        return 0
    if span == 0:
        if locked_val:
            mutex_unlock(val)
        if locked_lst:
            mutex_unlock(lst)
        return 1
    src: ptr = PyList(val).ob_item if vtp == LIST_TYPE_ADDR else (val + TUPLE_ITEMS_OFF)
    dst: ptr = l_obj.ob_item
    i: i64 = 0
    while i < span:
        oe_chk: ptr = load_ptr(dst, (lo + i) * 8)
        otp: ptr = PyObj(oe_chk).ob_type
        if unlikely(
                otp != INT_TYPE_ADDR and
                otp != UNICODE_TYPE_ADDR and
                otp != FLOAT_TYPE_ADDR and
                otp != BOOL_TYPE_ADDR and oe_chk != NONE_ADDR,
        ):
            if locked_val:
                mutex_unlock(val)
            if locked_lst:
                mutex_unlock(lst)
            return 0

        i += 1

    old_buf: ptr = stack_alloc(256)
    i = 0
    while i < span:
        ne: ptr = load_ptr(src, i * 8)
        incref(ne, tid)
        oe: ptr = load_ptr(dst, (lo + i) * 8)
        store_ptr(old_buf, i * 8, oe)
        if locked_lst:
            atomic_store_ptr_release(dst + (lo + i) * 8, ne)
        else:
            store_ptr(dst, (lo + i) * 8, ne)
        i += 1

    if locked_val:
        mutex_unlock(val)
    if locked_lst:
        mutex_unlock(lst)

    i = 0
    while i < span:
        decref(load_ptr(old_buf, i * 8), tid)
        i += 1

    return 1


# cpy: Objects/listobject.c:reverse_slice, Objects/listobject.c:list_reverse_impl
@mir_fn
def ll_list_reverse_prefix(lst: ptr, k: i64, tid: u64) -> i32:
    if unlikely(k < 0):
        return 0
    l_obj = PyList(lst)
    is_uniq: bool_ = (
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0) and
        l_obj.ob_ref_local == u32(1) and
        l_obj.ob_tid == tid and
        l_obj.ob_ref_shared == 0
    )
    if not is_uniq:
        if unlikely(not mutex_trylock(lst)):
            return 0

    n: i64 = l_obj.ob_size
    if unlikely(k >= n):
        if not is_uniq:
            mutex_unlock(lst)
        return 0

    items: ptr = l_obj.ob_item
    lo: i64 = 0
    hi: i64 = k
    if is_uniq:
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

    if not is_uniq:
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
            l_obj.ob_type != LIST_TYPE_ADDR or
            l_obj.ob_tid != tid or
            (l_obj.ob_gc_bits & GC_BITS_SHARED) != 0,
    ):
        return i32(1)

    locked: i32 = i32(0)
    if not (
            l_obj.ob_ref_local == u32(1) and
            l_obj.ob_ref_shared == 0 and
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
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
                                rc_idx < rc_size or
                                tp_loc == u32(IMMORTAL_LOCAL) or
                                (tp_o.ob_tid == tid and u64(tp_loc) > u64(n) and tp_o.ob_ref_shared == 0)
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
        l_obj.ob_tid == tid and
        (l_obj.ob_gc_bits & GC_BITS_SHARED) == 0 and
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0) and
        l_obj.ob_ref_local == u32(1) and
        l_obj.ob_ref_shared == 0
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
def ll_list_extend_seq(lst: ptr, seq: ptr) -> i32:
    tp: ptr = PyObj(seq).ob_type
    if tp in (TUPLE_TYPE_ADDR, LIST_TYPE_ADDR):
        if PyVarObj(seq).ob_size == 0:
            return 0
        return cpy.PyList_Extend(lst, seq)

    return 1


# cpy: Objects/listobject.c:listiter_next, Objects/listobject.c:list_item_impl
@mir_fn
def ll_list_viter_next(lst: ptr, idx: i64) -> ptr:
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
            l_obj.ob_ref_local == u32(1) and
            l_obj.ob_tid == tid and
            l_obj.ob_ref_shared == 0 and
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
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
def ll_store_subscr_list_int(lst: ptr, idx: i64, val: ptr) -> i32:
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
            l_obj.ob_ref_local == u32(1) and
            l_obj.ob_tid == tid and
            l_obj.ob_ref_shared == 0 and
            atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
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
def ll_unpack_list_locked(lst: ptr, n: i64, out: ptr) -> i32:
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
        store_sr(out, o * 8, stub_call(ll_sr_new, elem))
        o += 1

    mutex_unlock(lst)
    return 1


# cpy: Python/bytecodes.c:UNPACK_SEQUENCE_LIST, Objects/listobject.c:_PyList_GetItemRefNoLock
@mir_fn
def ll_unpack_list(lst: ptr, n: i64, out: ptr, tid: u64) -> i32:
    l_obj = PyList(lst)
    if unlikely(n == 0):
        return 1 if l_obj.ob_size == 0 else 0

    # Lock-free QSBR path matching CPython 3.15t `_PyList_GetItemRefNoLock`: works for aliased thread-owned
    # (`ob_tid == tid`) and shared (`GC_BITS_SHARED`) lists without taking `ob_mutex`.
    if likely(l_obj.ob_tid == tid or (l_obj.ob_gc_bits & GC_BITS_SHARED) != u8(0)):
        if unlikely(l_obj.ob_size != n):
            return 0
        items0: ptr = atomic_load_ptr_acquire(lst + LIST_ITEMS_OFF)
        if likely(items0 != NULL and load_i64(items0, -8) >= n):
            i0: i64 = n
            o0: i64 = 0
            ok0: bool_ = True
            while i0 > 0:
                i0 -= 1
                slot0: ptr = items0 + i0 * 8
                elem0: ptr = atomic_load_ptr_acquire(slot0)
                if unlikely(elem0 == NULL):
                    ok0 = False
                    break
                eo = PyObj(elem0)
                nxt: u32 = eo.ob_ref_local + u32(1)
                if nxt == u32(0):
                    store_sr(out, o0 * 8, sr_borrow(elem0))
                elif likely(eo.ob_tid == tid):
                    eo.ob_ref_local = nxt
                    store_sr(out, o0 * 8, sr_steal(elem0))
                else:
                    got0: ptr = sr_try_new_compare_strong(slot0, elem0, tid)
                    if unlikely(got0 == NULL):
                        ok0 = False
                        break
                    store_sr(out, o0 * 8, sr_steal(got0))
                o0 += 1

            if likely(ok0):
                return 1
            while o0 > 0:
                o0 -= 1
                sr_xclose(load_sr(out, o0 * 8), tid)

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
def ll_fast_len(obj: ptr) -> i64:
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


# cpy: Objects/call.c:PyObject_CallOneArg
@mir_fn
def ll_type_call1(cls: ptr, a0: ptr) -> ptr:
    """Invoke a 1-arg pure immutable C type constructor (e.g. `array.array(tc)`, `range(stop)`)."""

    return cpy.PyObject_CallOneArg(cls, a0)


# cpy: Objects/call.c:PyObject_Vectorcall
@mir_fn
def ll_type_call2(cls: ptr, a0: ptr, a1: ptr) -> ptr:
    """Invoke a 2-arg pure immutable C type constructor (e.g. `array.array(tc, init)`, `range(start, stop)`)."""

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, a0)
    store_ptr(args, 8, a1)
    return cpy.PyObject_Vectorcall(cls, args, u64(2), NULL)


# cpy: Objects/call.c:PyObject_Vectorcall
@mir_fn
def ll_type_call3(cls: ptr, a0: ptr, a1: ptr, a2: ptr) -> ptr:
    """Invoke a 3-arg pure immutable C type constructor (e.g. `range(start, stop, step)`)."""

    args: ptr = stack_alloc(24)
    store_ptr(args, 0, a0)
    store_ptr(args, 8, a1)
    store_ptr(args, 16, a2)
    return cpy.PyObject_Vectorcall(cls, args, u64(3), NULL)


# Raw unboxed local `list[int]` buffer helpers (layout: data(0), len(8), cap(16), inline_buf[64](24), total=536B).
# cpy: none (PAAL stack-inline RawIntList buffer growth via PyMem_Malloc/PyMem_Free)
@mir_fn
def ll_raw_int_list_grow(hdr: ptr) -> i32:
    old_data: ptr = load_ptr(hdr, 0)
    length: i64 = load_i64(hdr, 8)
    cap: i64 = load_i64(hdr, 16)
    new_cap: i64 = cap * 2
    if unlikely(new_cap <= cap):
        return i32(0)
    new_data: ptr = cpy.PyMem_Malloc(u64(new_cap * 8))
    if unlikely(new_data == NULL):
        return i32(0)
    i: i64 = 0
    while i < length:
        store_i64(new_data, i * 8, load_i64(old_data, i * 8))
        i += 1
    if old_data != hdr + 24:
        cpy.PyMem_Free(old_data)
    store_ptr(hdr, 0, new_data)
    store_i64(hdr, 16, new_cap)
    return i32(1)


# cpy: none (PAAL stack-inline RawIntList buffer cleanup via PyMem_Free)
@mir_fn
def ll_raw_int_list_free_all(buf: ptr, count: i64) -> None:
    i: i64 = 0
    while i < count:
        hdr: ptr = buf + i * 536
        data: ptr = load_ptr(hdr, 0)
        inl: ptr = hdr + 24
        if data != NULL and data != inl:
            store_ptr(hdr, 0, inl)
            store_i64(hdr, 8, 0)
            store_i64(hdr, 16, 64)
            cpy.PyMem_Free(data)
        i += 1


# cpy: none (PAAL stack-inline RawIntList/RawFloatList repeat initialization via PyMem_Malloc/PyMem_Free)
@mir_fn
def ll_raw_int_list_repeat(hdr: ptr, val: i64, n: i64) -> i32:
    if n <= 0:
        store_i64(hdr, 8, 0)
        return i32(1)
    if unlikely(n > 268435456):
        return i32(0)
    cap: i64 = load_i64(hdr, 16)
    data: ptr = load_ptr(hdr, 0)
    if n > cap:
        new_data: ptr = cpy.PyMem_Malloc(u64(n) * 8)
        if unlikely(new_data == NULL):
            return i32(0)
        if data != hdr + 24:
            cpy.PyMem_Free(data)
        store_ptr(hdr, 0, new_data)
        store_i64(hdr, 16, n)
        data = new_data
    i: i64 = 0
    while i < n:
        store_i64(data, i * 8, val)
        i += 1
    store_i64(hdr, 8, n)
    return i32(1)


# cpy: Objects/listobject.c:PyList_New, Objects/longobject.c:PyLong_FromSsize_t
@mir_fn
def ll_raw_int_list_mat(hdr: ptr) -> sr:
    if hdr == NULL or u64(hdr) == u64(STACKREF_NULL):
        return sr(STACKREF_NULL)
    n: i64 = load_i64(hdr, 8)
    lst: ptr = cpy.PyList_New(n)
    if unlikely(lst == NULL):
        return sr(0)
    data: ptr = load_ptr(hdr, 0)
    dst: ptr = PyList(lst).ob_item
    i: i64 = 0
    while i < n:
        obj: ptr = cpy.PyLong_FromSsize_t(load_i64(data, i * 8))
        if unlikely(obj == NULL):
            cpy.Py_DecRef(lst)
            return sr(0)
        store_ptr(dst, i * 8, obj)
        i += 1
    return sr_steal(lst)


# cpy: Objects/listobject.c:PyList_New, Objects/floatobject.c:PyFloat_FromDouble
@mir_fn
def ll_raw_float_list_mat(hdr: ptr) -> sr:
    if hdr == NULL or u64(hdr) == u64(STACKREF_NULL):
        return sr(STACKREF_NULL)
    n: i64 = load_i64(hdr, 8)
    lst: ptr = cpy.PyList_New(n)
    if unlikely(lst == NULL):
        return sr(0)
    data: ptr = load_ptr(hdr, 0)
    dst: ptr = PyList(lst).ob_item
    i: i64 = 0
    while i < n:
        obj: ptr = cpy.PyFloat_FromDouble(load_f64(data, i * 8))
        if unlikely(obj == NULL):
            cpy.Py_DecRef(lst)
            return sr(0)
        store_ptr(dst, i * 8, obj)
        i += 1
    return sr_steal(lst)


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_list_item', ll_list_item)
    reg.register('ll_list_item_status', ll_list_item_status)
    reg.register('ll_list_to_tuple', ll_list_to_tuple)
    reg.register('ll_list_slice_locked', ll_list_slice_locked)
    reg.register('ll_list_slice', ll_list_slice)
    reg.register('ll_list_slice_step', ll_list_slice_step)
    reg.register('ll_list_store_slice', ll_list_store_slice)
    reg.register('ll_list_reverse_prefix', ll_list_reverse_prefix)
    reg.register('ll_list_clear_nofin', ll_list_clear_nofin)
    reg.register('ll_list_clear', ll_list_clear)
    reg.register('ll_list_repeat', ll_list_repeat)
    reg.register('ll_list_extend_seq', ll_list_extend_seq)
    reg.register('ll_list_viter_next', ll_list_viter_next)
    reg.register('ll_list_append_steal', ll_list_append_steal)
    reg.register('ll_store_subscr_list_int', ll_store_subscr_list_int)
    reg.register('ll_store_subscr_list_int_keep', ll_store_subscr_list_int_keep)
    reg.register('ll_unpack_list_locked', ll_unpack_list_locked)
    reg.register('ll_unpack_list', ll_unpack_list)
    reg.register('ll_fast_len', ll_fast_len)
    reg.register('ll_bisect_int', ll_bisect_int)
    reg.register('ll_type_call1', ll_type_call1)
    reg.register('ll_type_call2', ll_type_call2)
    reg.register('ll_type_call3', ll_type_call3)
    reg.register('ll_raw_int_list_grow', ll_raw_int_list_grow)
    reg.register('ll_raw_int_list_free_all', ll_raw_int_list_free_all)
    reg.register('ll_raw_int_list_repeat', ll_raw_int_list_repeat)
    reg.register('ll_raw_int_list_mat', ll_raw_int_list_mat)
    reg.register('ll_raw_float_list_mat', ll_raw_float_list_mat)
