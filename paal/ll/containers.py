"""
Pure-Python MIR intrinsics for container builders, virtual-iterator materializers, local numeric materialization,
stack-slot cleanup, slicing, weakrefs, float pow, and small leaf helpers.

Replaces 24 C++ helpers in `paal/_rt/helpers.cc`.
"""
import sys

from .compiler import StubRegistry
from .layouts import LL
from .layouts import LONG
from .layouts import OBJ
from .layouts import PyFloat
from .layouts import PyList
from .layouts import PyListIter
from .layouts import PyLong
from .layouts import PyObj
from .layouts import PyRangeIter
from .layouts import PyTuple
from .layouts import PyTupleIter
from .layouts import PyType
from .layouts import PyVarObj
from .runtime import paal_sr_as_object_steal
from .runtime import paal_sr_close
from .types import NULL
from .types import bool_
from .types import cpy
from .types import cstr
from .types import f64
from .types import f64_bits
from .types import i32
from .types import i64
from .types import load_ptr
from .types import load_sr
from .types import mir_fn
from .types import ptr
from .types import sr
from .types import sr_as_obj_borrow
from .types import sr_as_obj_steal
from .types import sr_steal
from .types import sr_xclose
from .types import stack_alloc
from .types import store_ptr
from .types import store_sr
from .types import stub_call
from .types import u32
from .types import u64
from .types import unlikely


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
BYTEARRAY_TYPE_ADDR: int = OBJ.bytearray_type_addr
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
NONE_TYPE_ADDR: int = OBJ.none_type_addr
COMPLEX_TYPE_ADDR: int = LL['complex_type_addr']
RANGE_TYPE_ADDR: int = LL['range_type_addr']
RANGEITER_TYPE_ADDR: int = OBJ.rangeiter_type_addr
TUPLEITER_TYPE_ADDR: int = OBJ.tupleiter_type_addr
LISTITER_TYPE_ADDR: int = OBJ.listiter_type_addr
ENUM_TYPE_ADDR: int = LL['enum_type_addr']
REVERSED_TYPE_ADDR: int = LL['reversed_type_addr']
LIST_TYPE_ADDR: int = OBJ.list_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
SET_TYPE_ADDR: int = LL['set_type_addr']

TPFLAGS_HAVE_GC: int = LL['tpflags_have_gc']
IMMORTAL_LOCAL: int = OBJ.immortal_refcnt_local
STACKREF_NULL: int = OBJ.stackref_null
STACKREF_TAG_BITS: int = OBJ.stackref_tag_bits
STACKREF_TAG_DEFERRED: int = OBJ.stackref_tag_deferred

LONG_BOTH_COMPACT_LIMIT: int = LONG['both_compact_limit']
LONG_THREE_DIGIT_LIMIT: int = 3 * (LONG_BOTH_COMPACT_LIMIT // 2)
LONG_SIGN_MASK: int = LONG['sign_mask']

SMALL_INT_ZERO_ADDR: int = OBJ.small_int_zero_addr
SMALL_INT_STRIDE: int = OBJ.small_int_stride
SMALL_INT_NEG: int = OBJ.small_int_neg_count
SMALL_INT_SPAN: int = SMALL_INT_NEG + OBJ.small_int_pos_count
SMALL_INT_0_ADDR: int = OBJ.small_int_addr(0)

NAN_F64: float = float('nan')


##
# Tuple & list builders (stealing stackrefs for HIR + borrowing for generic opinfo)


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


@mir_fn
def paal_build_slice_obj(args: ptr, oparg: i32) -> ptr:
    start: ptr = sr_as_obj_borrow(load_sr(args, 0))
    stop: ptr = sr_as_obj_borrow(load_sr(args, 8))
    step: ptr = sr_as_obj_borrow(load_sr(args, 16)) if oparg == 3 else NULL
    return cpy.PySlice_New(start, stop, step)


@mir_fn
def paal_build_string(pieces: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    stackbuf: ptr = stack_alloc(64)
    items: ptr = stackbuf
    if unlikely(n > 8):
        items = cpy.PyMem_Malloc(u64(n) * 8)
        if unlikely(items == NULL):
            return cpy.PyErr_NoMemory()
    i: i64 = 0
    while i < n:
        store_ptr(items, i * 8, sr_as_obj_borrow(load_sr(pieces, i * 8)))
        i += 1
    res: ptr = cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, items, n)
    if unlikely(items != stackbuf):
        cpy.PyMem_Free(items)
    return res


##
# Cold deopt materialization of virtual iterators (100% non-variadic C-API calls)


@mir_fn
def paal_make_seq_iter_steal(seq_ref: sr, idx: i64) -> ptr:
    seq: ptr = stub_call(paal_sr_as_object_steal, seq_ref)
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
    return it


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


@mir_fn
def ll_local_int(slot: ptr, value: i64, tid: u64) -> None:
    cur: sr = load_sr(slot)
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
    boxed: ptr = NULL
    if u64(value + SMALL_INT_NEG) < u64(SMALL_INT_SPAN):
        boxed = SMALL_INT_ZERO_ADDR + value * SMALL_INT_STRIDE
    else:
        boxed = cpy.PyLong_FromSsize_t(value)
        if unlikely(boxed == NULL):
            cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))
    store_sr(slot, sr_steal(boxed))
    sr_xclose(cur, tid)


@mir_fn
def ll_local_float(slot: ptr, value: f64, tid: u64) -> None:
    cur: sr = load_sr(slot)
    if cur != STACKREF_NULL:
        obj: ptr = sr_as_obj_borrow(cur)
        if PyObj(obj).ob_type == FLOAT_TYPE_ADDR:
            if f64_bits(PyFloat(obj).ob_fval) == f64_bits(value):
                return
    boxed: ptr = cpy.PyFloat_FromDouble(value)
    if unlikely(boxed == NULL):
        cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))
    store_sr(slot, sr_steal(boxed))
    sr_xclose(cur, tid)


@mir_fn
def paal_close_slots(slots: ptr, n: i64) -> None:
    i: i64 = 0
    while i < n:
        ref: sr = load_sr(slots, i * 8)
        store_sr(slots, i * 8, STACKREF_NULL)
        if ref != STACKREF_NULL and (u64(ref) & STACKREF_TAG_BITS) == 0:
            stub_call(paal_sr_close, ref)
        i += 1


@mir_fn
def ll_close_sr_if_nofin(ref: sr, tid: u64) -> i32:
    if ref == STACKREF_NULL or (u64(ref) & STACKREF_TAG_BITS) != 0:
        return 0
    obj: ptr = sr_as_obj_borrow(ref)
    o = PyObj(obj)
    tp: ptr = o.ob_type
    if tp in (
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
    ):
        cpy.Py_DecRef(obj)
        return 0
    if o.ob_ref_local == IMMORTAL_LOCAL:
        return 0
    if o.ob_tid == tid and o.ob_ref_local > u32(1):
        o.ob_ref_local = o.ob_ref_local - u32(1)
        return 0
    return 1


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


@mir_fn
def paal_binary_slice(container: ptr, start: ptr, stop: ptr) -> ptr:
    sl: ptr = cpy.PySlice_New(start, stop, NULL)
    if unlikely(sl == NULL):
        return NULL
    res: ptr = cpy.PyObject_GetItem(container, sl)
    cpy.Py_DecRef(sl)
    return res


@mir_fn
def paal_store_slice(container: ptr, start: ptr, stop: ptr, v: ptr) -> i32:
    sl: ptr = cpy.PySlice_New(start, stop, NULL)
    if unlikely(sl == NULL):
        return -1
    err: i32 = cpy.PyObject_SetItem(container, sl, v)
    cpy.Py_DecRef(sl)
    return err


@mir_fn
def paal_format_simple(value: ptr) -> ptr:
    if PyObj(value).ob_type == UNICODE_TYPE_ADDR:
        cpy.Py_IncRef(value)
        return value
    return cpy.PyObject_Format(value, NULL)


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


@mir_fn
def paal_unary_not(value: ptr) -> ptr:
    return TRUE_ADDR if value == FALSE_ADDR else FALSE_ADDR


@mir_fn
def paal_small_int(oparg: u32) -> sr:
    addr: u64 = u64(SMALL_INT_ZERO_ADDR) + u64(oparg) * u64(SMALL_INT_STRIDE)
    return sr(addr | u64(STACKREF_TAG_DEFERRED))


@mir_fn
def paal_setitem(container: ptr, sub: ptr, v: ptr) -> ptr:
    return ptr(1) if cpy.PyObject_SetItem(container, sub, v) == 0 else NULL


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
    reg.register('paal_build_string', paal_build_string)
    reg.register('paal_make_seq_iter_steal', paal_make_seq_iter_steal)
    reg.register('paal_make_enum_iter_steal', paal_make_enum_iter_steal)
    reg.register('paal_make_range_iter', paal_make_range_iter)
    reg.register('paal_make_rev_iter_steal', paal_make_rev_iter_steal)
    reg.register('ll_local_int', ll_local_int)
    reg.register('ll_local_float', ll_local_float)
    reg.register('paal_close_slots', paal_close_slots)
    reg.register('ll_close_sr_if_nofin', ll_close_sr_if_nofin)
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
