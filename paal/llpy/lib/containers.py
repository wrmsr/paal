"""
Pure-Python MIR intrinsics for container builders, virtual-iterator materializers, local numeric materialization,
stack-slot cleanup, slicing, weakrefs, float pow, and small leaf helpers.

Replaces 24 C++ helpers in `paal/_rt/helpers.cc`.
"""
import array
import ctypes as ct
import sys

from ... import _rt
from ...cpy.layout import array_layout
from ...utils import check
from ..compiler import StubRegistry
from ..layouts import FLOAT
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import PyBytes
from ..layouts import PyFloat
from ..layouts import PyList
from ..layouts import PyListIter
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyRangeIter
from ..layouts import PyTuple
from ..layouts import PyTupleIter
from ..layouts import PyType
from ..layouts import PyUnicode
from ..layouts import PyVarObj
from ..types import NULL
from ..types import atomic_load_u64_acquire
from ..types import atomic_load_u64_relaxed
from ..types import atomic_store_i64_relaxed
from ..types import atomic_store_ptr_relaxed
from ..types import atomic_store_u64_relaxed
from ..types import bool_
from ..types import call_ptr
from ..types import cpy
from ..types import cstr
from ..types import f64
from ..types import f64_bits
from ..types import i32
from ..types import i64
from ..types import likely
from ..types import load_i64
from ..types import load_ptr
from ..types import load_sr
from ..types import load_u8
from ..types import load_u32
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import ptr
from ..types import sr
from ..types import sr_as_obj_borrow
from ..types import sr_as_obj_steal
from ..types import sr_steal
from ..types import stack_alloc
from ..types import store_f64
from ..types import store_i64
from ..types import store_ptr
from ..types import store_sr
from ..types import store_u8
from ..types import store_u32
from ..types import store_u64
from ..types import stub_call
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .runtime import paal_sr_as_object_steal
from .runtime import paal_sr_close


##
# Layout, type & immortal-singleton constants


NONE_ADDR: int = LL['none_addr']
TRUE_ADDR: int = LL['true_addr']
FALSE_ADDR: int = LL['false_addr']
TYPE_ERROR_ADDR: int = id(TypeError)
EMPTY_STR_ADDR: int = id('')

# Pinned immortal / module-lifetime string fragments for zero-variadic error formatting & __setstate__
_SETSTATE_NAME = sys.intern('__setstate__')
_INIT_ERR_PREFIX = "__init__() should return None, not '"
_QUOTE_STR = "'"
_NOT_A_SET_SUFFIX = "' object is not a set"
SETSTATE_NAME_ADDR: int = id(_SETSTATE_NAME)
INIT_ERR_PREFIX_ADDR: int = id(_INIT_ERR_PREFIX)
QUOTE_STR_ADDR: int = id(_QUOTE_STR)
NOT_A_SET_SUFFIX_ADDR: int = id(_NOT_A_SET_SUFFIX)

INT_TYPE_ADDR: int = LONG['int_type_addr']
FLOAT_TYPE_ADDR: int = id(float)
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
BYTES_TYPE_ADDR: int = OBJ.bytes_type_addr
BYTES_SVAL_OFF: int = LL['bytes_sval_offset']
BYTEARRAY_TYPE_ADDR: int = OBJ.bytearray_type_addr
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
NONE_TYPE_ADDR: int = OBJ.none_type_addr
COMPLEX_TYPE_ADDR: int = LL['complex_type_addr']
RANGE_TYPE_ADDR: int = LL['range_type_addr']
RANGEITER_TYPE_ADDR: int = OBJ.rangeiter_type_addr
TUPLEITER_TYPE_ADDR: int = OBJ.tupleiter_type_addr
LISTITER_TYPE_ADDR: int = OBJ.listiter_type_addr
_ARR_LAY = array_layout()
ARR_ITER_VALID: int = 1 if _ARR_LAY.valid else 0
ARR_ITER_INDEX_OFF: int = _ARR_LAY.arrayiter_index_offset
ARRAYITER_TYPE_ADDR: int = id(type(iter(array.array('i'))))
PY_SSIZE_T_MAX: int = (1 << 63) - 1
ENUM_TYPE_ADDR: int = LL['enum_type_addr']
REVERSED_TYPE_ADDR: int = LL['reversed_type_addr']
LIST_TYPE_ADDR: int = OBJ.list_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
SET_TYPE_ADDR: int = LL['set_type_addr']
SENTINEL_TYPE_ADDR: int = OBJ.sentinel_type_addr
STRUCT_DEALLOC_POD_ADDR: int = LL['struct_dealloc_pod_addr']

# Layer 2 Pillar 2: Zero-naughty-write mmap VA Arena Cage layout
ARENA_CAGE_BASE_ADDR: int = LL['arena_cage_base_addr']
ARENA_CAGE_SIZE: int = LL['arena_cage_size']
ARENA_SLAB_MASK: int = LL['arena_slab_mask']
ARENA_MAX_OBJ_SIZE: int = LL['arena_max_obj_size']
ARENA_CURSOR_OFF: int = LL['arena_cursor_offset']
ARENA_LIMIT_OFF: int = LL['arena_limit_offset']
ARENA_CUR_SLAB_OFF: int = LL['arena_cur_slab_offset']
ARENA_OWNER_TID_OFF: int = LL['arena_owner_tid_offset']
ARENA_ALLOC_COUNT_OFF: int = LL['arena_alloc_count_offset']
ARENA_SLAB_LOCAL_LIVE_OFF: int = LL['arena_slab_local_live_offset']
ARENA_SLAB_OWNER_TID_OFF: int = LL['arena_slab_owner_tid_offset']
ARENA_ALLOC_SLOW_ADDR: int = LL['arena_alloc_slow_addr']
ASAN_ENABLED: bool = bool(_rt.get_build_info()['asan'])

TPFLAGS_HAVE_GC: int = LL['tpflags_have_gc']
TPFLAGS_HEAPTYPE: int = ROTE['tpflags_heaptype']
TSTATE_REFCOUNTS_VALUES_OFF: int = LL['tstate_refcounts_values_offset']
TSTATE_REFCOUNTS_SIZE_OFF: int = LL['tstate_refcounts_size_offset']
HEAPTYPE_UNIQUE_ID_OFF: int = LL['heaptype_unique_id_offset']
IMMORTAL_LOCAL: int = OBJ.immortal_refcnt_local
STACKREF_NULL: int = OBJ.stackref_null
STACKREF_TAG_REFCNT: int = OBJ.stackref_tag_refcnt

check.state(OBJ.ob_tid_offset == 0)
check.state(OBJ.ob_ref_local_offset == 12)
check.state(OBJ.ob_ref_shared_offset == 16)
check.state(OBJ.ob_type_offset == 24)

LONG_BOTH_COMPACT_LIMIT: int = LONG['both_compact_limit']
LONG_THREE_DIGIT_LIMIT: int = 3 * (LONG_BOTH_COMPACT_LIMIT // 2)
LONG_SIGN_MASK: int = LONG['sign_mask']
LONG_TAG_OFF: int = LONG['tag_offset']
LONG_DIGIT_OFF: int = LONG['digit_offset']
FLOAT_FVAL_OFF: int = FLOAT['fval_offset']
OB_REF_SHARED_OFF: int = OBJ.ob_ref_shared_offset

TSTATE_FREELISTS_FLOATS_OFF: int = LL['tstate_freelists_floats_offset']
TSTATE_FREELISTS_INTS_OFF: int = LL['tstate_freelists_ints_offset']
FREELIST_SIZE_OFF: int = LL['freelist_size_offset']
FLOATS_MAXFREELIST: int = LL['floats_maxfreelist']
INTS_MAXFREELIST: int = LL['ints_maxfreelist']
REF_TRACER_FUNC_ADDR: int = LL['ref_tracer_func_addr']

SMALL_INT_ZERO_ADDR: int = OBJ.small_int_zero_addr
SMALL_INT_STRIDE: int = OBJ.small_int_stride
SMALL_INT_NEG: int = OBJ.small_int_neg_count

ASCII_OBJECT_SIZE: int = OBJ.ascii_object_size
UNICODE_COMPACT_ASCII_MASK: int = OBJ.unicode_compact_ascii_mask
UNICODE_COMPACT_ASCII_VALUE: int = OBJ.unicode_compact_ascii_value

SMALL_INT_STR_MIN: int = -64
SMALL_INT_STR_MAX: int = 1024
SMALL_INT_STR_COUNT: int = SMALL_INT_STR_MAX - SMALL_INT_STR_MIN
_SMALL_INT_STRS: tuple[str, ...] = tuple(str(i) for i in range(SMALL_INT_STR_MIN, SMALL_INT_STR_MAX))
SMALL_INT_STRS_ITEMS_ADDR: int = id(_SMALL_INT_STRS) + OBJ.tuple_items_offset

DICT_VALUES_ADDR: int = id(dict.values)
DICT_ITEMS_ADDR: int = id(dict.items)
FROZENDICT_VALUES_ADDR: int = id(frozendict.values)
FROZENDICT_ITEMS_ADDR: int = id(frozendict.items)


def _probe_dictiter_offsets() -> tuple[int, int, int, int]:
    d = {1: 10, 2: 20, 3: 30}
    it = iter(d.items())
    sz = it.__sizeof__()
    before = {off: ct.c_int64.from_address(id(it) + off).value for off in range(24, sz, 8)}
    next(it)
    after = {off: ct.c_int64.from_address(id(it) + off).value for off in range(24, sz, 8)}
    dict_off = used_off = pos_off = len_off = -1
    for off, bv in before.items():
        av = after[off]
        if bv == id(d) and av == id(d):
            dict_off = off

        elif bv == 0 and av == 1:
            pos_off = off

        elif bv == 3 and av == 3:
            used_off = off

        elif bv == 3 and av == 2:
            len_off = off

    if min(dict_off, used_off, pos_off, len_off) < 0:
        raise RuntimeError(f'failed to probe dictiter offsets: {(dict_off, used_off, pos_off, len_off)}')
    return dict_off, used_off, pos_off, len_off


DICTITER_DICT_OFF, DICTITER_USED_OFF, DICTITER_POS_OFF, DICTITER_LEN_OFF = _probe_dictiter_offsets()


def _probe_setiter_offsets() -> tuple[int, int, int, int]:
    s = {10, 20, 30}
    it = iter(s)
    sz = it.__sizeof__()
    before = {off: ct.c_int64.from_address(id(it) + off).value for off in range(24, sz, 8)}
    next(it)
    after = {off: ct.c_int64.from_address(id(it) + off).value for off in range(24, sz, 8)}
    set_off = used_off = pos_off = len_off = -1
    for off, bv in before.items():
        av = after[off]
        if bv == id(s) and av == id(s):
            set_off = off
        elif bv == 0 and av > 0:
            pos_off = off
        elif bv == 3 and av == 3:
            used_off = off
        elif bv == 3 and av == 2:
            len_off = off

    if min(set_off, used_off, pos_off, len_off) < 0:
        raise RuntimeError(f'failed to probe setiter offsets: {(set_off, used_off, pos_off, len_off)}')
    return set_off, used_off, pos_off, len_off


SETITER_SET_OFF, SETITER_USED_OFF, SETITER_POS_OFF, SETITER_LEN_OFF = _probe_setiter_offsets()
SMALL_INT_SPAN: int = SMALL_INT_NEG + OBJ.small_int_pos_count
SMALL_INT_0_ADDR: int = OBJ.small_int_addr(0)

NAN_F64: float = float('nan')


##
# Tuple & list builders (stealing stackrefs for HIR + borrowing for generic opinfo)


# cpy: Objects/tupleobject.c:PyTuple_New, Include/cpython/tupleobject.h:PyTupleObject
@mir_fn
def ll_make_tuple_steal(values: ptr, n: i64, tid: u64) -> ptr:
    tup: ptr = cpy.PyTuple_New(n)
    if unlikely(tup == NULL):
        return NULL
    t = PyTuple(tup)
    track: bool_ = False
    i: i64 = 0
    while i < n:
        item: ptr = sr_as_obj_steal(load_sr(values, i * 8), tid)
        if (PyType(PyObj(item).ob_type).tp_flags & TPFLAGS_HAVE_GC) != 0:
            track = True
        t.ob_item[i] = item
        i += 1

    if not track and n != 0:
        cpy.PyObject_GC_UnTrack(tup)
    return tup


# cpy: Objects/tupleobject.c:PyTuple_New, Include/cpython/tupleobject.h:PyTupleObject
@mir_fn
def ll_make_tuple1_steal(a0: sr, tid: u64) -> ptr:
    tup: ptr = cpy.PyTuple_New(1)
    if unlikely(tup == NULL):
        return NULL
    i0: ptr = sr_as_obj_steal(a0, tid)
    PyTuple(tup).ob_item[0] = i0
    if (PyType(PyObj(i0).ob_type).tp_flags & TPFLAGS_HAVE_GC) == 0:
        cpy.PyObject_GC_UnTrack(tup)
    return tup


# cpy: Objects/tupleobject.c:PyTuple_New, Include/cpython/tupleobject.h:PyTupleObject
@mir_fn
def ll_make_tuple2_steal(a0: sr, a1: sr, tid: u64) -> ptr:
    tup: ptr = cpy.PyTuple_New(2)
    if unlikely(tup == NULL):
        return NULL
    t = PyTuple(tup)
    i0: ptr = sr_as_obj_steal(a0, tid)
    i1: ptr = sr_as_obj_steal(a1, tid)
    t.ob_item[0] = i0
    t.ob_item[1] = i1
    gc_flags: u64 = PyType(PyObj(i0).ob_type).tp_flags | PyType(PyObj(i1).ob_type).tp_flags
    if (gc_flags & TPFLAGS_HAVE_GC) == 0:
        cpy.PyObject_GC_UnTrack(tup)
    return tup


# cpy: Objects/tupleobject.c:PyTuple_New, Include/cpython/tupleobject.h:PyTupleObject
@mir_fn
def ll_make_tuple3_steal(a0: sr, a1: sr, a2: sr, tid: u64) -> ptr:
    tup: ptr = cpy.PyTuple_New(3)
    if unlikely(tup == NULL):
        return NULL
    t = PyTuple(tup)
    i0: ptr = sr_as_obj_steal(a0, tid)
    i1: ptr = sr_as_obj_steal(a1, tid)
    i2: ptr = sr_as_obj_steal(a2, tid)
    t.ob_item[0] = i0
    t.ob_item[1] = i1
    t.ob_item[2] = i2
    gc_flags: u64 = (
        PyType(PyObj(i0).ob_type).tp_flags
        | PyType(PyObj(i1).ob_type).tp_flags
        | PyType(PyObj(i2).ob_type).tp_flags
    )
    if (gc_flags & TPFLAGS_HAVE_GC) == 0:
        cpy.PyObject_GC_UnTrack(tup)
    return tup


# cpy: Objects/listobject.c:PyList_New, Include/cpython/listobject.h:PyListObject
@mir_fn
def ll_make_list_steal(values: ptr, n: i64, tid: u64) -> ptr:
    lst: ptr = cpy.PyList_New(n)
    if unlikely(lst == NULL):
        return NULL
    items: ptr = PyList(lst).ob_item
    i: i64 = 0
    while i < n:
        store_ptr(items, i * 8, sr_as_obj_steal(load_sr(values, i * 8), tid))
        i += 1

    return lst


# cpy: Python/bytecodes.c:BUILD_LIST, Objects/listobject.c:PyList_New
@mir_fn
def paal_build_list(values: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    lst: ptr = cpy.PyList_New(n)
    if unlikely(lst == NULL):
        return NULL
    items: ptr = PyList(lst).ob_item
    i: i64 = 0
    while i < n:
        elem: ptr = sr_as_obj_borrow(load_sr(values, i * 8))
        cpy.Py_IncRef(elem)
        store_ptr(items, i * 8, elem)
        i += 1

    return lst


# cpy: Python/bytecodes.c:BUILD_TUPLE, Objects/tupleobject.c:PyTuple_New
@mir_fn
def paal_build_tuple(values: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    tup: ptr = cpy.PyTuple_New(n)
    if unlikely(tup == NULL):
        return NULL
    t = PyTuple(tup)
    track: bool_ = False
    i: i64 = 0
    while i < n:
        elem: ptr = sr_as_obj_borrow(load_sr(values, i * 8))
        if (PyType(PyObj(elem).ob_type).tp_flags & TPFLAGS_HAVE_GC) != 0:
            track = True
        cpy.Py_IncRef(elem)
        t.ob_item[i] = elem
        i += 1

    if not track and n != 0:
        cpy.PyObject_GC_UnTrack(tup)
    return tup


# cpy: Python/bytecodes.c:BUILD_SET, Objects/setobject.c:PySet_New, Objects/setobject.c:PySet_Add
@mir_fn
def paal_build_set(values: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    s: ptr = cpy.PySet_New(NULL)
    if unlikely(s == NULL):
        return NULL
    i: i64 = 0
    while i < n:
        elem: ptr = sr_as_obj_borrow(load_sr(values, i * 8))
        if unlikely(cpy.PySet_Add(s, elem) < 0):
            cpy.Py_DecRef(s)
            return NULL

        i += 1

    return s


# cpy: Python/bytecodes.c:BUILD_MAP, Objects/dictobject.c:_PyDict_NewPresized
# cpy: Objects/dictobject.c:PyDict_SetItem
@mir_fn
def paal_build_map(values: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    m: ptr = cpy.PyDict_New()
    if unlikely(m == NULL):
        return NULL
    i: i64 = 0
    while i < n:
        k: ptr = sr_as_obj_borrow(load_sr(values, i * 16))
        v: ptr = sr_as_obj_borrow(load_sr(values, i * 16 + 8))
        if unlikely(cpy.PyDict_SetItem(m, k, v) < 0):
            cpy.Py_DecRef(m)
            return NULL

        i += 1

    return m


# cpy: Python/bytecodes.c:BUILD_SLICE, Objects/sliceobject.c:PySlice_New
@mir_fn
def paal_build_slice_obj(args: ptr, oparg: i32) -> ptr:
    start: ptr = sr_as_obj_borrow(load_sr(args, 0))
    stop: ptr = sr_as_obj_borrow(load_sr(args, 8))
    step: ptr = sr_as_obj_borrow(load_sr(args, 16)) if oparg == 3 else NULL
    return cpy.PySlice_New(start, stop, step)


# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_inline
def _copy_ascii(dst: ptr, src: ptr, n: i64) -> None:
    if likely(n <= 16):
        j: i64 = 0
        while j < n:
            store_u8(dst, j, load_u8(src, j))
            j += 1
    else:
        cpy.memcpy(dst, src, u64(n))


# cpy: Objects/longobject.c:long_to_decimal_string, Objects/unicodeobject.c:PyUnicode_New
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def paal_i64_to_str(v: i64) -> ptr:
    off: i64 = v - SMALL_INT_STR_MIN
    if likely(u64(off) < u64(SMALL_INT_STR_COUNT)):
        s: ptr = load_ptr(ptr(SMALL_INT_STRS_ITEMS_ADDR), off * 8)
        cpy.Py_IncRef(s)
        return s

    buf: ptr = stack_alloc(24)
    neg: bool_ = v < 0
    uv: u64 = u64(0) - u64(v) if neg else u64(v)
    pos: i64 = 24
    while uv != u64(0):
        pos -= 1
        q: u64 = uv // u64(10)
        rem: u64 = uv - q * u64(10)
        store_u8(buf, pos, u8(rem + u64(48)))
        uv = q

    if neg:
        pos -= 1
        store_u8(buf, pos, u8(45))

    ndigits: i64 = 24 - pos
    out: ptr = cpy.PyUnicode_New(ndigits, i32(127))
    if unlikely(out == NULL):
        return NULL
    _copy_ascii(out + ASCII_OBJECT_SIZE, buf + pos, ndigits)
    return out


# cpy: Objects/longobject.c:long_to_decimal_string, Include/cpython/longintrepr.h:_PyLongValue
@mir_inline
def _int_to_str_inline(value: ptr) -> ptr:
    tag: u64 = PyLong(value).lv_tag
    if likely(tag < u64(LONG_BOTH_COMPACT_LIMIT)):
        sign: u64 = tag & u64(LONG_SIGN_MASK)
        d0: i64 = i64(PyLong(value).ob_digit[0])
        v: i64 = 0 if sign == u64(1) else (-d0 if sign == u64(2) else d0)
        off: i64 = v - SMALL_INT_STR_MIN
        if likely(u64(off) < u64(SMALL_INT_STR_COUNT)):
            s: ptr = load_ptr(ptr(SMALL_INT_STRS_ITEMS_ADDR), off * 8)
            cpy.Py_IncRef(s)
            return s

        return stub_call(paal_i64_to_str, v)

    if tag < u64(LONG_THREE_DIGIT_LIMIT):
        sign2: u64 = tag & u64(LONG_SIGN_MASK)
        mag: i64 = i64(PyLong(value).ob_digit[0]) | (i64(PyLong(value).ob_digit[1]) << 30)
        v2: i64 = -mag if sign2 == u64(2) else mag
        return stub_call(paal_i64_to_str, v2)

    return cpy.PyObject_Str(value)


# cpy: Objects/longobject.c:long_to_decimal_string, Objects/object.c:PyObject_Str
@mir_fn
def paal_int_to_str(value: ptr) -> ptr:
    return _int_to_str_inline(value)


# cpy: Objects/unicodeobject.c:PyUnicode_Concat, Objects/unicodeobject.c:PyUnicode_New
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def paal_str_concat2(a: ptr, b: ptr) -> ptr:
    ua = PyUnicode(a)
    ub = PyUnicode(b)
    if likely(
            (ua.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
            (ub.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
    ):
        la: i64 = ua.length
        lb: i64 = ub.length
        if la == 0:
            cpy.Py_IncRef(b)
            return b

        if lb == 0:
            cpy.Py_IncRef(a)
            return a

        tot: i64 = la + lb
        if likely(tot >= 0):
            out: ptr = cpy.PyUnicode_New(tot, i32(127))
            if unlikely(out == NULL):
                return NULL
            dst: ptr = out + ASCII_OBJECT_SIZE
            _copy_ascii(dst, a + ASCII_OBJECT_SIZE, la)
            _copy_ascii(dst + la, b + ASCII_OBJECT_SIZE, lb)
            return out

    return cpy.PyUnicode_Concat(a, b)


# cpy: Objects/unicodeobject.c:PyUnicode_Concat, Objects/unicodeobject.c:PyUnicode_New
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def paal_str_concat3(a: ptr, b: ptr, c: ptr) -> ptr:
    ua = PyUnicode(a)
    ub = PyUnicode(b)
    uc = PyUnicode(c)
    if likely(
            (ua.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
            (ub.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
            (uc.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
    ):
        la: i64 = ua.length
        lb: i64 = ub.length
        lc: i64 = uc.length
        tot: i64 = la + lb + lc
        if tot == 0:
            cpy.Py_IncRef(EMPTY_STR_ADDR)
            return EMPTY_STR_ADDR

        if likely(tot > 0 and tot >= la and tot >= lb and tot >= lc):
            out: ptr = cpy.PyUnicode_New(tot, i32(127))
            if unlikely(out == NULL):
                return NULL
            dst: ptr = out + ASCII_OBJECT_SIZE
            _copy_ascii(dst, a + ASCII_OBJECT_SIZE, la)
            _copy_ascii(dst + la, b + ASCII_OBJECT_SIZE, lb)
            _copy_ascii(dst + la + lb, c + ASCII_OBJECT_SIZE, lc)
            return out

    items: ptr = stack_alloc(24)
    store_ptr(items, 0, a)
    store_ptr(items, 8, b)
    store_ptr(items, 16, c)
    return cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, items, 3)


# cpy: Objects/unicodeobject.c:_PyUnicode_JoinArray, Objects/unicodeobject.c:PyUnicode_New
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def paal_str_join_arr(items: ptr, n: i64) -> ptr:
    tot: i64 = 0
    i: i64 = 0
    all_ascii: bool_ = True
    while i < n:
        s: ptr = load_ptr(items, i * 8)
        us = PyUnicode(s)
        if unlikely((us.state & u32(UNICODE_COMPACT_ASCII_MASK)) != u32(UNICODE_COMPACT_ASCII_VALUE)):
            all_ascii = False
            break

        slen: i64 = us.length
        nxt: i64 = tot + slen
        if unlikely(nxt < tot):
            all_ascii = False
            break

        tot = nxt
        i += 1

    if likely(all_ascii):
        if tot == 0:
            cpy.Py_IncRef(EMPTY_STR_ADDR)
            return EMPTY_STR_ADDR

        out: ptr = cpy.PyUnicode_New(tot, i32(127))
        if unlikely(out == NULL):
            return NULL
        dst: ptr = out + ASCII_OBJECT_SIZE
        k: i64 = 0
        while k < n:
            s2: ptr = load_ptr(items, k * 8)
            slen2: i64 = PyUnicode(s2).length
            _copy_ascii(dst, s2 + ASCII_OBJECT_SIZE, slen2)
            dst = dst + slen2
            k += 1

        return out

    return cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, items, n)


# cpy: Python/bytecodes.c:BUILD_STRING, Objects/unicodeobject.c:_PyUnicode_JoinArray
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def paal_build_string(pieces: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    tot: i64 = 0
    i: i64 = 0
    all_ascii: bool_ = True
    while i < n:
        s: ptr = sr_as_obj_borrow(load_sr(pieces, i * 8))
        if unlikely(PyObj(s).ob_type != UNICODE_TYPE_ADDR):
            all_ascii = False
            break

        us = PyUnicode(s)
        if unlikely((us.state & u32(UNICODE_COMPACT_ASCII_MASK)) != u32(UNICODE_COMPACT_ASCII_VALUE)):
            all_ascii = False
            break

        slen: i64 = us.length
        nxt: i64 = tot + slen
        if unlikely(nxt < tot):
            all_ascii = False
            break

        tot = nxt
        i += 1

    if likely(all_ascii):
        if tot == 0:
            cpy.Py_IncRef(EMPTY_STR_ADDR)
            return EMPTY_STR_ADDR

        out: ptr = cpy.PyUnicode_New(tot, i32(127))
        if unlikely(out == NULL):
            return NULL
        dst: ptr = out + ASCII_OBJECT_SIZE
        k: i64 = 0
        while k < n:
            s2: ptr = sr_as_obj_borrow(load_sr(pieces, k * 8))
            slen2: i64 = PyUnicode(s2).length
            _copy_ascii(dst, s2 + ASCII_OBJECT_SIZE, slen2)
            dst = dst + slen2
            k += 1

        return out

    stackbuf: ptr = stack_alloc(64)
    items: ptr = stackbuf
    if unlikely(n > 8):
        items = cpy.PyMem_Malloc(u64(n) * 8)
        if unlikely(items == NULL):
            return cpy.PyErr_NoMemory()

    j: i64 = 0
    while j < n:
        store_ptr(items, j * 8, sr_as_obj_borrow(load_sr(pieces, j * 8)))
        j += 1

    res: ptr = cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, items, n)
    if unlikely(items != stackbuf):
        cpy.PyMem_Free(items)
    return res


##
# Cold deopt materialization of virtual iterators (100% non-variadic C-API calls)


# cpy: Objects/abstract.c:PyObject_GetIter, Objects/listobject.c:list_iter, Objects/tupleobject.c:tuple_iter
# cpy: Objects/bytesobject.c:PyBytes_FromStringAndSize, Modules/arraymodule.c:arrayiterobject
@mir_fn
def paal_make_seq_iter_steal(seq_ref: sr, idx: i64) -> ptr:
    seq: ptr = stub_call(paal_sr_as_object_steal, seq_ref)
    if PyObj(seq).ob_type == BYTES_TYPE_ADDR:
        sz_b: i64 = PyBytes(seq).ob_size
        rem: ptr = (
            cpy.PyBytes_FromStringAndSize(seq + BYTES_SVAL_OFF + idx, sz_b - idx)
            if (idx >= 0 and idx < sz_b) else cpy.PyBytes_FromStringAndSize(NULL, 0)
        )
        cpy.Py_DecRef(seq)
        if unlikely(rem == NULL):
            return NULL
        it_b: ptr = cpy.PyObject_GetIter(rem)
        cpy.Py_DecRef(rem)
        return it_b

    it: ptr = cpy.PyObject_GetIter(seq)
    cpy.Py_DecRef(seq)
    if unlikely(it == NULL):
        return NULL
    tp: ptr = PyObj(it).ob_type
    if tp == TUPLEITER_TYPE_ADDR:
        tit = PyTupleIter(it)
        sz: i64 = PyTuple(tit.it_seq).ob_size
        tit.it_index = sz if (idx < 0 or idx > sz) else idx

    elif tp == LISTITER_TYPE_ADDR:
        lit = PyListIter(it)
        lit.it_index = -1 if idx < 0 else idx

    elif ARR_ITER_VALID == 1 and tp == ARRAYITER_TYPE_ADDR:
        if idx < 0:
            store_i64(it, ARR_ITER_INDEX_OFF, PY_SSIZE_T_MAX)
            exhaust: ptr = cpy.PyIter_Next(it)
            if unlikely(exhaust != NULL):
                cpy.Py_DecRef(exhaust)
        else:
            store_i64(it, ARR_ITER_INDEX_OFF, idx)

    return it


# cpy: Objects/listobject.c:PyList_GetSlice, Objects/listobject.c:list_iter
# cpy: Include/internal/pycore_list.h:_PyListIterObject
@mir_fn
def paal_make_list_slice_iter_steal(seq_ref: sr, idx: i64, end: i64) -> ptr:
    seq: ptr = stub_call(paal_sr_as_object_steal, seq_ref)
    sliced: ptr = cpy.PyList_GetSlice(seq, idx, end) if (idx >= 0 and idx < end) else cpy.PyList_New(0)
    cpy.Py_DecRef(seq)
    if unlikely(sliced == NULL):
        return NULL
    it: ptr = cpy.PyObject_GetIter(sliced)
    cpy.Py_DecRef(sliced)
    return it


# cpy: Objects/bytesobject.c:PyBytes_FromStringAndSize, Objects/bytesobject.c:bytes_iter
# cpy: Objects/bytesobject.c:striterobject
@mir_fn
def paal_make_bytes_slice_iter_steal(seq_ref: sr, idx: i64, end: i64) -> ptr:
    seq: ptr = stub_call(paal_sr_as_object_steal, seq_ref)
    sz: i64 = PyBytes(seq).ob_size
    c_end: i64 = sz if end > sz else end
    c_idx: i64 = 0 if idx < 0 else idx
    sliced: ptr = (
        cpy.PyBytes_FromStringAndSize(seq + BYTES_SVAL_OFF + c_idx, c_end - c_idx)
        if c_idx < c_end else cpy.PyBytes_FromStringAndSize(NULL, 0)
    )
    cpy.Py_DecRef(seq)
    if unlikely(sliced == NULL):
        return NULL
    it: ptr = cpy.PyObject_GetIter(sliced)
    cpy.Py_DecRef(sliced)
    return it


# cpy: Objects/tupleobject.c:PyTuple_GetSlice, Objects/tupleobject.c:tuple_iter
# cpy: Include/internal/pycore_tuple.h:_PyTupleIterObject
@mir_fn
def paal_make_tuple_slice_iter_steal(seq_ref: sr, idx: i64, end: i64) -> ptr:
    seq: ptr = stub_call(paal_sr_as_object_steal, seq_ref)
    sliced: ptr = cpy.PyTuple_GetSlice(seq, idx, end) if (idx >= 0 and idx < end) else cpy.PyTuple_New(0)
    cpy.Py_DecRef(seq)
    if unlikely(sliced == NULL):
        return NULL
    it: ptr = cpy.PyObject_GetIter(sliced)
    cpy.Py_DecRef(sliced)
    return it


# cpy: Objects/enumobject.c:enum_new_impl, Objects/enumobject.c:enumobject
@mir_fn
def paal_make_enum_iter_steal(seq_ref: sr, idx: i64) -> ptr:
    seq_iter: ptr = paal_make_seq_iter_steal(seq_ref, idx)
    if unlikely(seq_iter == NULL):
        return NULL
    start: ptr = cpy.PyLong_FromSsize_t(0 if idx < 0 else idx)
    if unlikely(start == NULL):
        cpy.Py_DecRef(seq_iter)
        return NULL

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, seq_iter)
    store_ptr(args, 8, start)
    en: ptr = cpy.PyObject_Vectorcall(ENUM_TYPE_ADDR, args, 2, NULL)
    cpy.Py_DecRef(start)
    cpy.Py_DecRef(seq_iter)
    return en


# cpy: Objects/dictobject.c:dictiter_new, Objects/dictobject.c:dictiterobject
# cpy: Include/cpython/pylock.h:PyMutex_Lock
@mir_fn
def paal_make_dict_iter_steal(dict_ref: sr, mode: i32, pos: i64, start_used: i64, remaining: i64) -> ptr:
    d: ptr = stub_call(paal_sr_as_object_steal, dict_ref)
    it: ptr = NULL
    is_frozen: bool_ = (mode & i32(4)) != i32(0)
    real_mode: i32 = mode & i32(3)
    if real_mode == i32(0):
        it = cpy.PyObject_GetIter(d)
    else:
        if is_frozen:
            view_fn: ptr = ptr(FROZENDICT_VALUES_ADDR) if real_mode == i32(1) else ptr(FROZENDICT_ITEMS_ADDR)
        else:
            view_fn = ptr(DICT_VALUES_ADDR) if real_mode == i32(1) else ptr(DICT_ITEMS_ADDR)
        view: ptr = cpy.PyObject_CallOneArg(view_fn, d)
        if likely(view != NULL):
            it = cpy.PyObject_GetIter(view)
            cpy.Py_DecRef(view)

    cpy.Py_DecRef(d)
    if unlikely(it == NULL):
        return NULL

    if pos < 0:
        old_d: ptr = load_ptr(it, DICTITER_DICT_OFF)
        store_ptr(it, DICTITER_DICT_OFF, NULL)
        if old_d != NULL:
            cpy.Py_DecRef(old_d)
        store_i64(it, DICTITER_POS_OFF, -1)
        store_i64(it, DICTITER_LEN_OFF, 0)
    else:
        store_i64(it, DICTITER_USED_OFF, start_used)
        store_i64(it, DICTITER_POS_OFF, pos)
        store_i64(it, DICTITER_LEN_OFF, 0 if remaining < 0 else remaining)

    return it


# cpy: Objects/setobject.c:set_iter, Objects/setobject.c:setiterobject
# cpy: Include/cpython/pylock.h:PyMutex_Lock
@mir_fn
def paal_make_set_iter_steal(set_ref: sr, pos: i64, start_used: i64, remaining: i64) -> ptr:
    s: ptr = stub_call(paal_sr_as_object_steal, set_ref)
    it: ptr = cpy.PyObject_GetIter(s)
    cpy.Py_DecRef(s)
    if unlikely(it == NULL):
        return NULL

    if pos < 0:
        old_s: ptr = load_ptr(it, SETITER_SET_OFF)
        store_ptr(it, SETITER_SET_OFF, NULL)
        if old_s != NULL:
            cpy.Py_DecRef(old_s)
        store_i64(it, SETITER_POS_OFF, -1)
        store_i64(it, SETITER_LEN_OFF, 0)
    else:
        store_i64(it, SETITER_USED_OFF, start_used)
        store_i64(it, SETITER_POS_OFF, pos)
        store_i64(it, SETITER_LEN_OFF, 0 if remaining < 0 else remaining)

    return it


# cpy: Objects/rangeobject.c:range_iter, Include/internal/pycore_range.h:_PyRangeIterObject
@mir_fn
def paal_make_range_iter(cur: i64, rem: i64, step: i64) -> ptr:
    r: ptr = cpy.PyObject_CallOneArg(RANGE_TYPE_ADDR, SMALL_INT_0_ADDR)
    if unlikely(r == NULL):
        return NULL
    it: ptr = cpy.PyObject_GetIter(r)
    cpy.Py_DecRef(r)
    if unlikely(it == NULL):
        return NULL

    if PyObj(it).ob_type == RANGEITER_TYPE_ADDR:
        rit = PyRangeIter(it)
        rit.start = cur
        rit.step = step
        rit.len = 0 if rem < 0 else rem

    return it


# cpy: Objects/listobject.c:list___reversed___impl, Objects/listobject.c:listreviterobject
# cpy: Objects/enumobject.c:reversed_new_impl
@mir_fn
def paal_make_rev_iter_steal(seq_ref: sr, idx: i64) -> ptr:
    seq: ptr = stub_call(paal_sr_as_object_steal, seq_ref)
    stp: ptr = PyObj(seq).ob_type
    sz: i64 = PyVarObj(seq).ob_size if stp in (LIST_TYPE_ADDR, TUPLE_TYPE_ADDR) else -1
    it: ptr = cpy.PyObject_CallOneArg(REVERSED_TYPE_ADDR, seq)
    cpy.Py_DecRef(seq)
    if unlikely(it == NULL):
        return NULL
    pos: i64 = -1 if (idx < 0 or (sz >= 0 and idx >= sz)) else idx
    pos_obj: ptr = cpy.PyLong_FromSsize_t(pos)
    if unlikely(pos_obj == NULL):
        cpy.Py_DecRef(it)
        return NULL

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, it)
    store_ptr(args, 8, pos_obj)
    res: ptr = cpy.PyObject_VectorcallMethod(SETSTATE_NAME_ADDR, args, 2, NULL)
    cpy.Py_DecRef(pos_obj)
    if unlikely(res == NULL):
        cpy.Py_DecRef(it)
        return NULL

    cpy.Py_DecRef(res)
    return it


##
# Local numeric materialization, stack-slot cleanup, float pow & leaf shims


# cpy: Objects/longobject.c:PyLong_FromLongLong, Include/internal/pycore_freelist.h:_Py_FREELIST_POP
# cpy: Include/internal/pycore_long.h:_PyLong_SMALL_INTS
@mir_fn
def ll_local_int(slot: ptr, value: i64, tstate: ptr, tid: u64) -> None:
    cur: sr = load_sr(slot)
    if likely(u64(value + SMALL_INT_NEG) < u64(SMALL_INT_SPAN)):
        small_sr: sr = sr(u64(SMALL_INT_ZERO_ADDR + value * SMALL_INT_STRIDE) | u64(STACKREF_TAG_REFCNT))
        if cur == small_sr:
            return
        store_sr(slot, small_sr)
        if cur != STACKREF_NULL and (u64(cur) & STACKREF_TAG_REFCNT) == 0:
            stub_call(ll_decref_fast, tstate, sr_as_obj_borrow(cur), tid)
        return

    if cur != STACKREF_NULL:
        obj: ptr = sr_as_obj_borrow(cur)
        if PyObj(obj).ob_type == INT_TYPE_ADDR:
            v = PyLong(obj)
            tag: u64 = v.lv_tag
            if tag < LONG_BOTH_COMPACT_LIMIT:
                digit: i64 = i64(v.ob_digit[0])
                sign: i64 = 1 - i64(tag & LONG_SIGN_MASK)
                if sign * digit == value:
                    return

            elif tag < LONG_THREE_DIGIT_LIMIT:
                mag: i64 = (i64(v.ob_digit[1]) << 30) | i64(v.ob_digit[0])
                sign2: i64 = 1 - i64(tag & LONG_SIGN_MASK)
                if sign2 * mag == value:
                    return

    boxed: ptr = box_int_freelist_inline(value, tstate, tid)
    if unlikely(boxed == NULL):
        boxed = cpy.PyLong_FromSsize_t(value)
        if unlikely(boxed == NULL):
            cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))

    store_sr(slot, sr_steal(boxed))
    if cur != STACKREF_NULL and (u64(cur) & STACKREF_TAG_REFCNT) == 0:
        stub_call(ll_decref_fast, tstate, sr_as_obj_borrow(cur), tid)


# cpy: Objects/longobject.c:PyLong_FromSsize_t, Include/internal/pycore_freelist.h:_Py_FREELIST_POP
@mir_fn
def ll_box_int_nonsmall(value: i64, tstate: ptr, tid: u64) -> sr:
    boxed: ptr = box_int_freelist_inline(value, tstate, tid)
    if unlikely(boxed == NULL):
        boxed = cpy.PyLong_FromSsize_t(value)
        if unlikely(boxed == NULL):
            cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))
    return sr_steal(boxed)


# cpy: Objects/floatobject.c:PyFloat_FromDouble, Include/internal/pycore_freelist.h:_Py_FREELIST_POP
@mir_fn
def ll_box_float(value: f64, tstate: ptr, tid: u64) -> ptr:
    boxed: ptr = box_float_freelist_inline(value, tstate, tid)
    if unlikely(boxed == NULL):
        boxed = cpy.PyFloat_FromDouble(value)
        if unlikely(boxed == NULL):
            cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))
    return boxed


# cpy: Objects/floatobject.c:PyFloat_FromDouble, Include/internal/pycore_freelist.h:_Py_FREELIST_POP
@mir_fn
def ll_local_float(slot: ptr, value: f64, tstate: ptr, tid: u64) -> None:
    cur: sr = load_sr(slot)
    if cur != STACKREF_NULL:
        obj: ptr = sr_as_obj_borrow(cur)
        if PyObj(obj).ob_type == FLOAT_TYPE_ADDR:
            if f64_bits(PyFloat(obj).ob_fval) == f64_bits(value):
                return

    boxed: ptr = box_float_freelist_inline(value, tstate, tid)
    if unlikely(boxed == NULL):
        boxed = cpy.PyFloat_FromDouble(value)
        if unlikely(boxed == NULL):
            cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))

    store_sr(slot, sr_steal(boxed))
    if cur != STACKREF_NULL and (u64(cur) & STACKREF_TAG_REFCNT) == 0:
        stub_call(ll_decref_fast, tstate, sr_as_obj_borrow(cur), tid)


# cpy: Include/internal/pycore_stackref.h:PyStackRef_CLOSE, Include/refcount.h:Py_DECREF
@mir_fn
def paal_close_slots(slots: ptr, n: i64) -> None:
    i: i64 = 0
    while i < n:
        ref: sr = load_sr(slots, i * 8)
        store_sr(slots, i * 8, STACKREF_NULL)
        if ref != STACKREF_NULL and (u64(ref) & STACKREF_TAG_REFCNT) == 0:
            stub_call(paal_sr_close, ref)
        i += 1


# cpy: Objects/floatobject.c:PyFloat_FromDouble, Include/internal/pycore_freelist.h:_PyFreeList_Pop
# cpy: Include/object.h:_object
@mir_inline
def box_float_freelist_inline(val: f64, tstate: ptr, tid: u64) -> ptr:
    fl: ptr = tstate + TSTATE_FREELISTS_FLOATS_OFF
    obj: ptr = load_ptr(fl)
    if unlikely(obj == NULL or load_ptr(REF_TRACER_FUNC_ADDR) != NULL):
        return NULL
    nxt: ptr = load_ptr(obj)
    store_ptr(fl, nxt)
    store_i64(fl, FREELIST_SIZE_OFF, load_i64(fl, FREELIST_SIZE_OFF) - 1)
    atomic_store_u64_relaxed(obj, 0, tid)
    atomic_store_u64_relaxed(obj, 8, u64(1) << 32)
    atomic_store_i64_relaxed(obj, 16, 0)
    store_f64(obj, FLOAT_FVAL_OFF, val)
    return obj


# cpy: Objects/longobject.c:long_alloc, Include/internal/pycore_freelist.h:_PyFreeList_Pop
# cpy: Include/cpython/longintrepr.h:_PyLongValue
@mir_inline
def box_int_freelist_inline(val: i64, tstate: ptr, tid: u64) -> ptr:
    # Fast-path 1-digit ints |val| < 2**30 (val == 0 returns immortal small int 0).
    if unlikely(val == 0):
        return ptr(SMALL_INT_ZERO_ADDR)
    if unlikely(u64(val + 0x3FFFFFFF) > u64(0x7FFFFFFE)):
        return NULL
    fl: ptr = tstate + TSTATE_FREELISTS_INTS_OFF
    obj: ptr = load_ptr(fl)
    if unlikely(obj == NULL or load_ptr(REF_TRACER_FUNC_ADDR) != NULL):
        return NULL
    nxt: ptr = load_ptr(obj)
    store_ptr(fl, nxt)
    store_i64(fl, FREELIST_SIZE_OFF, load_i64(fl, FREELIST_SIZE_OFF) - 1)
    atomic_store_u64_relaxed(obj, 0, tid)
    atomic_store_u64_relaxed(obj, 8, u64(1) << 32)
    atomic_store_i64_relaxed(obj, 16, 0)
    if val < 0:
        store_u64(obj, LONG_TAG_OFF, u64(10))
        store_u32(obj, LONG_DIGIT_OFF, u32(-val))
    else:
        store_u64(obj, LONG_TAG_OFF, u64(8))
        store_u32(obj, LONG_DIGIT_OFF, u32(val))

    return obj


# cpy: Include/internal/pycore_freelist.h:_PyFreeList_Push, Objects/floatobject.c:float_dealloc
# cpy: Objects/longobject.c:long_dealloc
@mir_inline
def _try_push_freelist_zero(obj: ptr, tp: ptr, tstate: ptr) -> bool_:
    if unlikely(atomic_load_u64_acquire(obj + OB_REF_SHARED_OFF) != u64(0)):
        return False
    if unlikely(load_ptr(REF_TRACER_FUNC_ADDR) != NULL):
        return False

    if tp == FLOAT_TYPE_ADDR:
        fl: ptr = tstate + TSTATE_FREELISTS_FLOATS_OFF
        sz: i64 = load_i64(fl, FREELIST_SIZE_OFF)
        if likely(u64(sz) < u64(FLOATS_MAXFREELIST)):
            PyObj(obj).ob_ref_local = u32(0)
            atomic_store_ptr_relaxed(obj, 0, load_ptr(fl))
            store_ptr(fl, obj)
            store_i64(fl, FREELIST_SIZE_OFF, sz + 1)
            return True

    elif tp == INT_TYPE_ADDR:
        tag: u64 = load_u64(obj, LONG_TAG_OFF)
        if (tag & u64(4)) == u64(0) and tag <= u64(15):
            fl_i: ptr = tstate + TSTATE_FREELISTS_INTS_OFF
            sz_i: i64 = load_i64(fl_i, FREELIST_SIZE_OFF)
            if likely(u64(sz_i) < u64(INTS_MAXFREELIST)):
                PyObj(obj).ob_ref_local = u32(0)
                atomic_store_ptr_relaxed(obj, 0, load_ptr(fl_i))
                store_ptr(fl_i, obj)
                store_i64(fl_i, FREELIST_SIZE_OFF, sz_i + 1)
                return True

    return False


# cpy: Include/internal/pycore_object.h:_PyObject_Init, Include/internal/pycore_object.h:_Py_INCREF_TYPE
# cpy: Objects/object.c:new_reference, Include/object.h:_object
@mir_fn
def ll_arena_alloc_fast(tstate: ptr, arena: ptr, cls: ptr, basicsize: i64, tid: u64) -> ptr:
    """
    Fast bump allocation from an exact `paal._rt.Arena` for an `@dc.arena(True)` `no_gc` struct type.
    Initializes the standard CPython 3.15t `PyObject` header with ZERO naughty header writes, increments
    `slab->local_live` (non-atomic on owner thread) and `_Py_INCREF_TYPE(cls)`, zeroes payload `[32, basicsize)`,
    and falls back to `paal_arena_alloc_raw_slow` on slab exhaustion, foreign thread, closed arena, or ref tracer.
    """

    if not ASAN_ENABLED:
        aligned: i64 = (basicsize + 15) & ~15
        if likely(
                aligned <= ARENA_MAX_OBJ_SIZE
                and load_u64(arena, ARENA_OWNER_TID_OFF) == tid
                and load_ptr(REF_TRACER_FUNC_ADDR) == NULL,
        ):
            cur: ptr = load_ptr(arena, ARENA_CURSOR_OFF)
            lim: ptr = load_ptr(arena, ARENA_LIMIT_OFF)
            if likely(cur != NULL and (u64(lim) - u64(cur)) >= u64(aligned)):
                store_ptr(arena, ARENA_CURSOR_OFF, cur + aligned)
                slab: ptr = load_ptr(arena, ARENA_CUR_SLAB_OFF)
                store_u32(slab, ARENA_SLAB_LOCAL_LIVE_OFF, load_u32(slab, ARENA_SLAB_LOCAL_LIVE_OFF) + u32(1))
                store_u64(arena, ARENA_ALLOC_COUNT_OFF, load_u64(arena, ARENA_ALLOC_COUNT_OFF) + u64(1))
                atomic_store_u64_relaxed(cur, 0, tid)
                atomic_store_u64_relaxed(cur, 8, u64(1) << 32)
                atomic_store_i64_relaxed(cur, 16, 0)
                store_ptr(cur, 24, cls)
                if likely((PyType(cls).tp_flags & u64(TPFLAGS_HEAPTYPE)) != u64(0)):
                    rc_idx: u64 = u64(load_i64(cls, HEAPTYPE_UNIQUE_ID_OFF) - 1)
                    if likely(rc_idx < u64(load_i64(tstate, TSTATE_REFCOUNTS_SIZE_OFF))):
                        rc_vals: ptr = load_ptr(tstate, TSTATE_REFCOUNTS_VALUES_OFF)
                        store_i64(rc_vals, i64(rc_idx) * 8, load_i64(rc_vals, i64(rc_idx) * 8) + 1)
                    else:
                        cpy._PyObject_ThreadIncrefSlow(cls, rc_idx)  # noqa: SLF001
                p: ptr = cur + 32
                end: ptr = cur + basicsize
                while u64(p) < u64(end):
                    store_i64(p, 0)
                    p = p + 8
                return cur
    return call_ptr(ptr(ARENA_ALLOC_SLOW_ADDR), ptr, (ptr, arena), (ptr, cls))


# cpy: Include/refcount.h:Py_DECREF, Objects/floatobject.c:float_dealloc
# cpy: Include/internal/pycore_freelist.h:_PyFreeList_Push
@mir_inline
def try_close_float_freelist_inline(ref: sr, tstate: ptr, tid: u64) -> bool_:
    """
    Inline free-threaded-safe `PyFloatObject` recycle onto `tstate->freelists.floats` after `sr_close_fast`
    has already ruled out NULL, tagged/borrowed stackrefs, immortals, and `ob_tid == tid && ob_ref_local > 1`.
    """

    obj: ptr = sr_as_obj_borrow(ref)
    o = PyObj(obj)
    if likely(o.ob_type == FLOAT_TYPE_ADDR and o.ob_tid == tid and o.ob_ref_local == u32(1)):
        if likely(
                atomic_load_u64_acquire(obj + OB_REF_SHARED_OFF) == u64(0)
                and load_ptr(REF_TRACER_FUNC_ADDR) == NULL,
        ):
            fl: ptr = tstate + TSTATE_FREELISTS_FLOATS_OFF
            sz: i64 = load_i64(fl, FREELIST_SIZE_OFF)
            if likely(u64(sz) < u64(FLOATS_MAXFREELIST)):
                o.ob_ref_local = u32(0)
                atomic_store_ptr_relaxed(obj, 0, load_ptr(fl))
                store_ptr(fl, obj)
                store_i64(fl, FREELIST_SIZE_OFF, sz + 1)
                return True

    return False


# cpy: Include/refcount.h:Py_DECREF, Include/internal/pycore_freelist.h:_PyFreeList_Push
@mir_fn
def ll_decref_fast(tstate: ptr, obj: ptr, tid: u64) -> None:
    o = PyObj(obj)
    local: u32 = o.ob_ref_local
    if unlikely(local == u32(IMMORTAL_LOCAL)):
        return

    if likely(o.ob_tid == tid):
        new_local: u32 = local - u32(1)
        if likely(new_local == u32(0)):
            if _try_push_freelist_zero(obj, o.ob_type, tstate):
                return
            o.ob_ref_local = u32(0)
            cpy._Py_MergeZeroLocalRefcount(obj)  # noqa: SLF001
            return

        o.ob_ref_local = new_local
        return

    cpy.Py_DecRef(obj)


# cpy: Include/internal/pycore_stackref.h:PyStackRef_CLOSE, Include/refcount.h:Py_DECREF
# cpy: Include/internal/pycore_freelist.h:_PyFreeList_Push, Include/internal/pycore_object.h:_Py_DECREF_TYPE
@mir_fn
def ll_close_sr_if_nofin(ref: sr, tstate: ptr, tid: u64) -> i32:
    if ref == STACKREF_NULL or (u64(ref) & STACKREF_TAG_REFCNT) != 0:
        return 0
    obj: ptr = sr_as_obj_borrow(ref)
    o = PyObj(obj)
    local: u32 = o.ob_ref_local
    if unlikely(local == u32(IMMORTAL_LOCAL)):
        return 0

    if likely(o.ob_tid == tid and local > u32(1)):
        o.ob_ref_local = local - u32(1)
        return 0

    tp: ptr = o.ob_type
    if tp == INT_TYPE_ADDR or tp == FLOAT_TYPE_ADDR:  # noqa: SIM109
        if likely(o.ob_tid == tid and local == u32(1)):
            if _try_push_freelist_zero(obj, tp, tstate):
                return 0
            o.ob_ref_local = u32(0)
            cpy._Py_MergeZeroLocalRefcount(obj)  # noqa: SLF001
            return 0

        cpy.Py_DecRef(obj)
        return 0

    if tp in (
            UNICODE_TYPE_ADDR,
            BYTES_TYPE_ADDR,
            BYTEARRAY_TYPE_ADDR,
            BOOL_TYPE_ADDR,
            NONE_TYPE_ADDR,
            COMPLEX_TYPE_ADDR,
            RANGE_TYPE_ADDR,
            RANGEITER_TYPE_ADDR,
    ):
        cpy.Py_DecRef(obj)
        return 0

    t = PyType(tp)
    if t.tp_dealloc == STRUCT_DEALLOC_POD_ADDR and t.tp_finalize == NULL:
        tp_o = PyObj(tp)
        tp_loc: u32 = tp_o.ob_ref_local
        rc_idx: u64 = (
            u64(load_i64(tp, HEAPTYPE_UNIQUE_ID_OFF) - 1)
            if (t.tp_flags & u64(TPFLAGS_HEAPTYPE)) != u64(0)
            else u64(0xFFFFFFFFFFFFFFFF)
        )
        rc_has_slot: bool_ = rc_idx < u64(load_i64(tstate, TSTATE_REFCOUNTS_SIZE_OFF))
        if rc_has_slot or tp_loc == u32(IMMORTAL_LOCAL) or (tp_o.ob_tid == tid and tp_loc > u32(1)):
            if not ASAN_ENABLED and likely(
                    o.ob_tid == tid and local == u32(1)
                    and atomic_load_u64_acquire(obj + OB_REF_SHARED_OFF) == u64(0)
                    and load_ptr(REF_TRACER_FUNC_ADDR) == NULL
                    and (u64(obj) - u64(ARENA_CAGE_BASE_ADDR)) < u64(ARENA_CAGE_SIZE),
            ):
                slab: ptr = ptr(u64(obj) & u64(ARENA_SLAB_MASK))
                if likely(atomic_load_u64_relaxed(slab + ARENA_SLAB_OWNER_TID_OFF) == tid):
                    nl: u32 = load_u32(slab, ARENA_SLAB_LOCAL_LIVE_OFF) - u32(1)
                    if likely(nl > u32(1)):
                        store_u32(slab, ARENA_SLAB_LOCAL_LIVE_OFF, nl)
                        if likely(rc_has_slot):
                            rc_vals: ptr = load_ptr(tstate, TSTATE_REFCOUNTS_VALUES_OFF)
                            store_i64(rc_vals, i64(rc_idx) * 8, load_i64(rc_vals, i64(rc_idx) * 8) - 1)
                            return 0
                        if tp_loc != u32(IMMORTAL_LOCAL):
                            tp_o.ob_ref_local = tp_loc - u32(1)
                        return 0
            cpy.Py_DecRef(obj)
            return 0

    return 1


# cpy: Objects/floatobject.c:float_pow, Include/internal/pycore_pymath.h:_Py_ADJUST_ERANGE1
@mir_fn
def paal_float_pow(iv: f64, iw: f64) -> f64:
    if unlikely(not (iv > 0.0) or iv == 1.0 or iw == 0.0):
        return NAN_F64
    if unlikely(((f64_bits(iv) >> 52) & 0x7FF) == 0x7FF or ((f64_bits(iw) >> 52) & 0x7FF) == 0x7FF):
        return NAN_F64
    ix: f64 = cpy.pow(iv, iw)
    if unlikely(((f64_bits(ix) >> 52) & 0x7FF) == 0x7FF):
        return NAN_F64
    return ix


# cpy: Python/bytecodes.c:BINARY_SLICE, Objects/sliceobject.c:PySlice_New
# cpy: Objects/abstract.c:PyObject_GetItem
@mir_fn
def paal_binary_slice(container: ptr, start: ptr, stop: ptr) -> ptr:
    sl: ptr = cpy.PySlice_New(start, stop, NULL)
    if unlikely(sl == NULL):
        return NULL
    res: ptr = cpy.PyObject_GetItem(container, sl)
    cpy.Py_DecRef(sl)
    return res


# cpy: Python/bytecodes.c:STORE_SLICE, Objects/sliceobject.c:PySlice_New
# cpy: Objects/abstract.c:PyObject_SetItem
@mir_fn
def paal_store_slice(container: ptr, start: ptr, stop: ptr, v: ptr) -> i32:
    sl: ptr = cpy.PySlice_New(start, stop, NULL)
    if unlikely(sl == NULL):
        return -1
    err: i32 = cpy.PyObject_SetItem(container, sl, v)
    cpy.Py_DecRef(sl)
    return err


# cpy: Python/bytecodes.c:FORMAT_SIMPLE, Objects/abstract.c:PyObject_Format
@mir_fn
def paal_format_simple(value: ptr) -> ptr:
    tp: ptr = PyObj(value).ob_type
    if tp == UNICODE_TYPE_ADDR:
        cpy.Py_IncRef(value)
        return value

    if tp == INT_TYPE_ADDR:
        return _int_to_str_inline(value)
    return cpy.PyObject_Format(value, NULL)


# cpy: Objects/weakrefobject.c:weakref_vectorcall, Objects/weakrefobject.c:PyWeakref_GetRef
@mir_fn
def paal_weakref_call(wr: ptr) -> ptr:
    out: ptr = stack_alloc(8)
    store_ptr(out, NULL)
    rc: i32 = cpy.PyWeakref_GetRef(wr, out)
    obj: ptr = load_ptr(out)
    if rc < 0 or obj == NULL:
        cpy.PyErr_Clear()
        return NONE_ADDR

    return obj


# cpy: Python/bytecodes.c:UNARY_NOT, Objects/object.c:PyObject_IsTrue
@mir_fn
def paal_unary_not(value: ptr) -> ptr:
    return TRUE_ADDR if value == FALSE_ADDR else FALSE_ADDR


# cpy: Include/internal/pycore_long.h:_PyLong_SMALL_INTS, Objects/longobject.c:PyLong_FromLongLong
@mir_fn
def paal_small_int(oparg: u32) -> sr:
    addr: u64 = u64(SMALL_INT_ZERO_ADDR) + u64(oparg) * u64(SMALL_INT_STRIDE)
    return sr(addr | u64(STACKREF_TAG_REFCNT))


# cpy: Objects/abstract.c:PyObject_SetItem
@mir_fn
def paal_setitem(container: ptr, sub: ptr, v: ptr) -> ptr:
    return ptr(1) if cpy.PyObject_SetItem(container, sub, v) == 0 else NULL


# cpy: Python/bytecodes.c:SET_ADD, Objects/setobject.c:PySet_Add
@mir_fn
def paal_set_add(s: ptr, v: ptr) -> i32:
    tp: ptr = PyObj(s).ob_type
    if unlikely(tp != SET_TYPE_ADDR):
        name: ptr = cpy.PyUnicode_FromString(PyType(tp).tp_name)
        if name != NULL:
            parts: ptr = stack_alloc(24)
            store_ptr(parts, 0, QUOTE_STR_ADDR)
            store_ptr(parts, 8, name)
            store_ptr(parts, 16, NOT_A_SET_SUFFIX_ADDR)
            msg: ptr = cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, parts, 3)
            cpy.Py_DecRef(name)
            if msg != NULL:
                cpy.PyErr_SetObject(TYPE_ERROR_ADDR, msg)
                cpy.Py_DecRef(msg)

        return -1

    return cpy.PySet_Add(s, v)


# cpy: Objects/typeobject.c:slot_tp_init
@mir_fn
def paal_init_non_none_error(res: ptr) -> None:
    tp: ptr = PyObj(res).ob_type
    raw_name: ptr = cpy.PyUnicode_FromString(PyType(tp).tp_name)
    if raw_name != NULL:
        short_name: ptr = cpy.PyUnicode_Substring(raw_name, 0, 200)
        cpy.Py_DecRef(raw_name)
        if short_name != NULL:
            parts: ptr = stack_alloc(24)
            store_ptr(parts, 0, INIT_ERR_PREFIX_ADDR)
            store_ptr(parts, 8, short_name)
            store_ptr(parts, 16, QUOTE_STR_ADDR)
            msg: ptr = cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, parts, 3)
            cpy.Py_DecRef(short_name)
            if msg != NULL:
                cpy.PyErr_SetObject(TYPE_ERROR_ADDR, msg)
                cpy.Py_DecRef(msg)

    cpy.Py_DecRef(res)


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_make_tuple_steal', ll_make_tuple_steal)
    reg.register('ll_make_tuple1_steal', ll_make_tuple1_steal)
    reg.register('ll_make_tuple2_steal', ll_make_tuple2_steal)
    reg.register('ll_make_tuple3_steal', ll_make_tuple3_steal)
    reg.register('ll_make_list_steal', ll_make_list_steal)
    reg.register('paal_build_list', paal_build_list)
    reg.register('paal_build_tuple', paal_build_tuple)
    reg.register('paal_build_set', paal_build_set)
    reg.register('paal_build_map', paal_build_map)
    reg.register('paal_build_slice_obj', paal_build_slice_obj)
    reg.register('paal_i64_to_str', paal_i64_to_str)
    reg.register('paal_int_to_str', paal_int_to_str)
    reg.register('paal_str_concat2', paal_str_concat2)
    reg.register('paal_str_concat3', paal_str_concat3)
    reg.register('paal_str_join_arr', paal_str_join_arr)
    reg.register('paal_build_string', paal_build_string)
    reg.register('paal_make_seq_iter_steal', paal_make_seq_iter_steal)
    reg.register('paal_make_list_slice_iter_steal', paal_make_list_slice_iter_steal)
    reg.register('paal_make_bytes_slice_iter_steal', paal_make_bytes_slice_iter_steal)
    reg.register('paal_make_tuple_slice_iter_steal', paal_make_tuple_slice_iter_steal)
    reg.register('paal_make_enum_iter_steal', paal_make_enum_iter_steal)
    reg.register('paal_make_dict_iter_steal', paal_make_dict_iter_steal)
    reg.register('paal_make_set_iter_steal', paal_make_set_iter_steal)
    reg.register('paal_make_range_iter', paal_make_range_iter)
    reg.register('paal_make_rev_iter_steal', paal_make_rev_iter_steal)
    reg.register('ll_local_int', ll_local_int)
    reg.register('ll_local_float', ll_local_float)
    reg.register('ll_box_int_nonsmall', ll_box_int_nonsmall)
    reg.register('ll_box_float', ll_box_float)
    reg.register('paal_close_slots', paal_close_slots)
    reg.register('ll_decref_fast', ll_decref_fast)
    reg.register('ll_close_sr_if_nofin', ll_close_sr_if_nofin)
    reg.register('ll_arena_alloc_fast', ll_arena_alloc_fast)
    reg.register('paal_float_pow', paal_float_pow)
    reg.register('paal_binary_slice', paal_binary_slice)
    reg.register('paal_store_slice', paal_store_slice)
    reg.register('paal_format_simple', paal_format_simple)
    reg.register('paal_weakref_call', paal_weakref_call)
    reg.register('paal_unary_not', paal_unary_not)
    reg.register('paal_small_int', paal_small_int)
    reg.register('paal_setitem', paal_setitem)
    reg.register('paal_set_add', paal_set_add)
    reg.register('paal_init_non_none_error', paal_init_non_none_error)
