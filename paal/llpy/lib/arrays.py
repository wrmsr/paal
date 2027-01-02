"""Pure-Python MIR intrinsics for `array.array`, `memoryview`, and loop-invariant array buffer caching."""
import array
import ctypes as ct
import typing as ta

from ...cpy.layout import array_layout
from ..layouts import LL
from ..layouts import OBJ
from ..layouts import PyBuffer
from ..layouts import PyObj
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_u8_relaxed
from ..types import atomic_load_u32_relaxed
from ..types import atomic_load_u64_relaxed
from ..types import atomic_store_i64_relaxed
from ..types import bool_
from ..types import call_ptr
from ..types import cpy
from ..types import decref
from ..types import f32
from ..types import f64
from ..types import i8
from ..types import i16
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import likely
from ..types import load_f32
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
from ..types import mutex_trylock
from ..types import mutex_unlock
from ..types import ptr
from ..types import sr_try_new_compare_strong
from ..types import stack_alloc
from ..types import store_f32
from ..types import store_f64
from ..types import store_i8
from ..types import store_i16
from ..types import store_i32
from ..types import store_i64
from ..types import store_ptr
from ..types import store_u8
from ..types import store_u16
from ..types import store_u32
from ..types import stub_call
from ..types import u8
from ..types import u16
from ..types import u32
from ..types import u64
from ..types import unlikely


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout & type constants


OB_MUTEX_OFF: int = LL['ob_mutex_offset']
OB_TID_OFF: int = OBJ.ob_tid_offset
OB_REF_LOCAL_OFF: int = OBJ.ob_ref_local_offset
OB_REF_SHARED_OFF: int = OBJ.ob_ref_shared_offset
_ARR_LAY = array_layout()
ARR_VALID: int = 1 if _ARR_LAY.valid else 0
ARR_SIZE_OFF: int = _ARR_LAY.ob_size_offset
ARR_ITEM_OFF: int = _ARR_LAY.ob_item_offset
ARR_ALLOC_OFF: int = _ARR_LAY.allocated_offset
ARR_DESCR_OFF: int = _ARR_LAY.ob_descr_offset
ARR_EXPORTS_OFF: int = _ARR_LAY.ob_exports_offset
ARR_DESCR_TC_OFF: int = _ARR_LAY.descr_typecode_offset
ARRAY_TYPE_ADDR: int = id(array.array)
PYBUFFER_SIZE: int = LL['pybuffer_size']
PYBUF_FORMAT: int = LL['pybuf_format']
PYBUF_WRITABLE: int = LL['pybuf_writable']
SIZEOF_INT: int = LL['sizeof_int']
SIZEOF_LONG: int = LL['sizeof_long']
SIZEOF_LONGLONG: int = LL['sizeof_longlong']
SIZEOF_SHORT: int = LL['sizeof_short']
SIZEOF_FLOAT: int = _ARR_LAY.sizeof_c_float
INT_MIN: int = LL['int_min']
INT_MAX: int = LL['int_max']
LONG_MIN: int = LL['long_min']
LONG_MAX: int = LL['long_max']
COMPACT_INT_LIMIT: int = ScalarInt(1 << 59)
CH_d: int = ord('d')
CH_f: int = ord('f')
CH_i: int = ord('i')
CH_l: int = ord('l')
CH_q: int = ord('q')
CH_h: int = ord('h')
CH_b: int = ord('b')
CH_B: int = ord('B')
CH_H: int = ord('H')
CH_I: int = ord('I')


def _probe_array_append_meth() -> int:
    ml = ct.c_void_p.from_address(id(array.array.append) + OBJ.method_descr_method_offset).value or 0
    if not ml:
        return 0
    flags = ct.c_int.from_address(ml + OBJ.methoddef_flags_offset).value
    if flags != OBJ.meth_o:
        return 0
    return ct.c_void_p.from_address(ml + OBJ.methoddef_meth_offset).value or 0


ARRAY_APPEND_METH: int = _probe_array_append_meth()


##
# Array & array-cache stubs


# cpy: Modules/arraymodule.c:array_item, Modules/arraymodule.c:d_getitem
@mir_fn
def ll_array_get_double(arr: ptr, idx: i64, out: ptr) -> i32:
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR):
        if unlikely(not mutex_trylock(arr)):
            cpy.PyMutex_Lock(arr + OB_MUTEX_OFF)
        ok_f: i32 = 0
        tc_f: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
        if tc_f == CH_d or tc_f == CH_f:  # noqa: SIM109
            nf: i64 = load_i64(arr, ARR_SIZE_OFF)
            if idx < 0:
                idx += nf
            if u64(idx) < u64(nf):
                if tc_f == CH_d:
                    store_f64(out, load_f64(load_ptr(arr, ARR_ITEM_OFF), idx * 8))
                else:
                    store_f64(out, f64(load_f32(load_ptr(arr, ARR_ITEM_OFF), idx * 4)))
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
    if view.ndim == i32(1) and fmt != NULL and load_u8(fmt, 1) == 0:
        if load_u8(fmt, 0) == CH_d and view.itemsize == 8:
            n: i64 = view.len >> 3
            if idx < 0:
                idx += n

            if u64(idx) < u64(n):
                store_f64(out, load_f64(view.buf, idx * 8))
                ok = 1
        elif load_u8(fmt, 0) == CH_f and view.itemsize == 4:
            nf2: i64 = view.len >> 2
            if idx < 0:
                idx += nf2

            if u64(idx) < u64(nf2):
                store_f64(out, f64(load_f32(view.buf, idx * 4)))
                ok = 1

    cpy.PyBuffer_Release(view_p)
    return ok


# cpy: Modules/arraymodule.c:array_ass_item, Modules/arraymodule.c:d_setitem
@mir_fn
def ll_array_set_double(arr: ptr, idx: i64, val: f64) -> i32:
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR):
        if unlikely(not mutex_trylock(arr)):
            cpy.PyMutex_Lock(arr + OB_MUTEX_OFF)
        ok_f: i32 = 0
        tc_f: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
        if tc_f == CH_d or tc_f == CH_f:  # noqa: SIM109
            nf: i64 = load_i64(arr, ARR_SIZE_OFF)
            if idx < 0:
                idx += nf
            if u64(idx) < u64(nf):
                if tc_f == CH_d:
                    store_f64(load_ptr(arr, ARR_ITEM_OFF), idx * 8, val)
                else:
                    store_f32(load_ptr(arr, ARR_ITEM_OFF), idx * 4, f32(val))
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
    if view.ndim == i32(1) and view.readonly == 0 and fmt != NULL and load_u8(fmt, 1) == 0:
        if load_u8(fmt, 0) == CH_d and view.itemsize == 8:
            n: i64 = view.len >> 3
            if idx < 0:
                idx += n

            if u64(idx) < u64(n):
                store_f64(view.buf, idx * 8, val)
                ok = 1
        elif load_u8(fmt, 0) == CH_f and view.itemsize == 4:
            nf2: i64 = view.len >> 2
            if idx < 0:
                idx += nf2

            if u64(idx) < u64(nf2):
                store_f32(view.buf, idx * 4, f32(val))
                ok = 1

    cpy.PyBuffer_Release(view_p)
    return ok


# cpy: Modules/arraymodule.c:array_item
@mir_fn
def ll_array_get_int(arr: ptr, idx: i64, out: ptr) -> i32:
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
def ll_array_set_int(arr: ptr, idx: i64, val: i64) -> i32:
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
            elif tc == CH_f:
                store_f32(buf_f, idx * 4, f32(val))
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


# cpy: Modules/arraymodule.c:arrayiter_next
@mir_fn
def ll_array_viter_next_double(arr: ptr, idx: i64, out: ptr) -> i32:
    # Returns: 1 = item stored to `*out`, 0 = exhausted, -1 = leave to interpreter (unsupported tc / lock).
    if unlikely(idx < 0):
        return i32(0)
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR) and likely(mutex_trylock(arr)):
        nf: i64 = load_i64(arr, ARR_SIZE_OFF)
        if u64(idx) >= u64(nf):
            mutex_unlock(arr)
            return i32(0)
        buf_f: ptr = load_ptr(arr, ARR_ITEM_OFF)
        tc: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
        rc: i32 = i32(-1)
        if tc == CH_d:
            store_f64(out, load_f64(buf_f, idx * 8))
            rc = i32(1)
        elif tc == CH_f and SIZEOF_FLOAT == 4:
            store_f64(out, f64(load_f32(buf_f, idx * 4)))
            rc = i32(1)
        mutex_unlock(arr)
        return rc

    return i32(-1)


# cpy: Modules/arraymodule.c:arrayiter_next, Objects/floatobject.c:PyFloat_FromDouble
# cpy: Objects/longobject.c:PyLong_FromSsize_t
@mir_fn
def ll_array_viter_next_obj(arr: ptr, idx: i64, out: ptr) -> i32:
    # Returns: 1 = owned PyObject* stored to `*out`, 0 = exhausted, -1 = leave to interpreter.
    if unlikely(idx < 0):
        return i32(0)
    if ARR_VALID == 1 and likely(PyObj(arr).ob_type == ARRAY_TYPE_ADDR) and likely(mutex_trylock(arr)):
        nf: i64 = load_i64(arr, ARR_SIZE_OFF)
        if u64(idx) >= u64(nf):
            mutex_unlock(arr)
            return i32(0)
        buf_f: ptr = load_ptr(arr, ARR_ITEM_OFF)
        tc: u8 = load_u8(load_ptr(arr, ARR_DESCR_OFF), ARR_DESCR_TC_OFF)
        if tc == CH_d or (tc == CH_f and SIZEOF_FLOAT == 4):
            dv: f64 = load_f64(buf_f, idx * 8) if tc == CH_d else f64(load_f32(buf_f, idx * 4))
            mutex_unlock(arr)
            fobj: ptr = cpy.PyFloat_FromDouble(dv)
            if unlikely(fobj == NULL):
                cpy.PyErr_Clear()
                return i32(-1)
            store_ptr(out, 0, fobj)
            return i32(1)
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
        mutex_unlock(arr)
        if not matched_f:
            return i32(-1)
        iobj: ptr = cpy.PyLong_FromSsize_t(vf)
        if unlikely(iobj == NULL):
            cpy.PyErr_Clear()
            return i32(-1)
        store_ptr(out, 0, iobj)
        return i32(1)

    return i32(-1)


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
            atomic_load_u8_relaxed(arr, OB_MUTEX_OFF) == u8(0) and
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
            atomic_load_u8_relaxed(arr, OB_MUTEX_OFF) == u8(0) and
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
        tid: u64,
) -> None:
    """
    Populate `n_specs` reloadable `ArrayCache` entries in `cache_buf` from `specs_buf` (`[owner, owner_cls, packed]`
    per 24-byte entry where `packed = slot | (tc << 8) | (field_off << 16)`). Never raises or deopts; sets
    `(buf=NULL, eff_len=0)` on any mismatch or contention so consumers take their cold fallback cleanly.
    """

    if ARR_VALID == 0 or n_specs <= 0:
        return

    # Defensive: if any target slot still holds a locked/owned ref, clear the target slot span first.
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

    # Free-threaded path: acquire owned ref + deduplicated `ob_mutex` per target `array.array`.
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
        return stub_call(ll_array_get_int, owner, idx, out)
    if unlikely(owner == NULL or PyObj(owner).ob_type != owner_cls):
        return i32(0)
    slot_addr: ptr = owner + field_off
    v: ptr = atomic_load_ptr_acquire(slot_addr)
    if unlikely(v == NULL):
        return i32(0)
    arr: ptr = sr_try_new_compare_strong(slot_addr, v, tid)
    if unlikely(arr == NULL):
        return i32(0)
    ok: i32 = stub_call(ll_array_get_int, arr, idx, out)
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
        return stub_call(ll_array_set_int, owner, idx, val)
    if unlikely(owner == NULL or PyObj(owner).ob_type != owner_cls):
        return i32(0)
    slot_addr: ptr = owner + field_off
    v: ptr = atomic_load_ptr_acquire(slot_addr)
    if unlikely(v == NULL):
        return i32(0)
    arr: ptr = sr_try_new_compare_strong(slot_addr, v, tid)
    if unlikely(arr == NULL):
        return i32(0)
    ok: i32 = stub_call(ll_array_set_int, arr, idx, val)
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
        return stub_call(ll_array_get_double, owner, idx, out)
    if unlikely(owner == NULL or PyObj(owner).ob_type != owner_cls):
        return i32(0)
    slot_addr: ptr = owner + field_off
    v: ptr = atomic_load_ptr_acquire(slot_addr)
    if unlikely(v == NULL):
        return i32(0)
    arr: ptr = sr_try_new_compare_strong(slot_addr, v, tid)
    if unlikely(arr == NULL):
        return i32(0)
    ok: i32 = stub_call(ll_array_get_double, arr, idx, out)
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
        return stub_call(ll_array_set_double, owner, idx, val)
    if unlikely(owner == NULL or PyObj(owner).ob_type != owner_cls):
        return i32(0)
    slot_addr: ptr = owner + field_off
    v: ptr = atomic_load_ptr_acquire(slot_addr)
    if unlikely(v == NULL):
        return i32(0)
    arr: ptr = sr_try_new_compare_strong(slot_addr, v, tid)
    if unlikely(arr == NULL):
        return i32(0)
    ok: i32 = stub_call(ll_array_set_double, arr, idx, val)
    decref(arr, tid)
    return ok


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_array_get_double', ll_array_get_double)
    reg.register('ll_array_set_double', ll_array_set_double)
    reg.register('ll_array_get_int', ll_array_get_int)
    reg.register('ll_array_set_int', ll_array_set_int)
    reg.register('ll_array_append_int', ll_array_append_int)
    reg.register('ll_array_pop_int', ll_array_pop_int)
    reg.register('ll_array_viter_next_int', ll_array_viter_next_int)
    reg.register('ll_array_viter_next_double', ll_array_viter_next_double)
    reg.register('ll_array_viter_next_obj', ll_array_viter_next_obj)
    reg.register('ll_lock_array_slot', ll_lock_array_slot)
    reg.register('ll_acquire_array_inline', ll_acquire_array_inline)
    reg.register('ll_unlock_array_slots', ll_unlock_array_slots)
    reg.register('ll_array_cache_clear', ll_array_cache_clear)
    reg.register('ll_array_cache_load_batch', ll_array_cache_load_batch)
    reg.register('ll_array_cache_slow_get_int', ll_array_cache_slow_get_int)
    reg.register('ll_array_cache_slow_set_int', ll_array_cache_slow_set_int)
    reg.register('ll_array_cache_slow_get_double', ll_array_cache_slow_get_double)
    reg.register('ll_array_cache_slow_set_double', ll_array_cache_slow_set_double)
