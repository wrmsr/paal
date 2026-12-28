"""
Pure-Python MIR-compiled implementations of hot CPython builtins (`all`, `any`, `sum`, `list`, `tuple`, `set`,
`min`, `max`, `ord`, and `map`/`filter` fast stepping) that silently replace CPython's C loops so compiled code
avoids C-to-Python callbacks, drives compiled generators directly via `rt_gen_resume`, and invokes compiled 1-arg
Python callbacks (and 2-arg bound methods) through `fast_frameless_entry` with zero frame allocation.
"""
import array
import builtins
import ctypes as ct

from ...cpy.layout import bytearray_layout
from ..compiler import StubRegistry
from ..layouts import ENTRY
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import STOP_ITER_VALUE_OFF
from ..layouts import PyBytes
from ..layouts import PyCode
from ..layouts import PyDict
from ..layouts import PyFloat
from ..layouts import PyFunction
from ..layouts import PyList
from ..layouts import PyListIter
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyRangeIter
from ..layouts import PySet
from ..layouts import PyTuple
from ..layouts import PyTupleIter
from ..layouts import PyType
from ..layouts import PyUnicode
from ..layouts import PyVarObj
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_u8_relaxed
from ..types import atomic_load_u64_relaxed
from ..types import atomic_store_u8_relaxed
from ..types import bool_
from ..types import call_ptr
from ..types import cpy
from ..types import decref
from ..types import f64
from ..types import f64_bits
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import likely
from ..types import load_i32
from ..types import load_i64
from ..types import load_ptr
from ..types import load_u8
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import mutex_trylock
from ..types import mutex_unlock
from ..types import ptr
from ..types import rt
from ..types import sr_try_new_compare_strong
from ..types import stack_alloc
from ..types import store_ptr
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .runtime import ll_tcs_fl_enter
from .runtime import ll_tcs_fl_exit
from .runtime import ll_tcs_get
from .strbuiltins import _unbox_compact_int
from .strbuiltins import ord_fast_inline  # noqa: F401


##
# Probe internal CPython `map` / `filter` struct field offsets dynamically once at import time (no magic numbers).


def _probe_map_filter_offsets() -> tuple[int, int, int, int]:
    xs = [1, 2]
    m = map(abs, xs)
    fl = filter(abs, xs)
    fn_id = id(abs)
    listiter_type = type(iter(xs))
    map_iters_off = map_func_off = filter_func_off = filter_it_off = -1
    for off in range(24, m.__sizeof__(), 8):
        w = ct.c_uint64.from_address(id(m) + off).value
        if w == fn_id:
            map_func_off = off

        elif off >= 32 and map_iters_off < 0 and w > 0x10000:
            obj = ct.cast(w, ct.py_object).value
            if type(obj) is tuple and len(obj) == 1:
                map_iters_off = off

    for off in range(24, fl.__sizeof__(), 8):
        w = ct.c_uint64.from_address(id(fl) + off).value
        if w == fn_id:
            filter_func_off = off

        elif off >= 32 and filter_it_off < 0 and w > 0x10000:
            obj = ct.cast(w, ct.py_object).value
            if type(obj) is listiter_type:
                filter_it_off = off

    if min(map_iters_off, map_func_off, filter_func_off, filter_it_off) < 0:
        raise RuntimeError(
            f'failed to probe map/filter offsets: {(map_iters_off, map_func_off, filter_func_off, filter_it_off)}')

    return map_iters_off, map_func_off, filter_func_off, filter_it_off


MAP_ITERS_OFF, MAP_FUNC_OFF, FILTER_FUNC_OFF, FILTER_IT_OFF = _probe_map_filter_offsets()

_PINNED_CSTRS: list[ct.Array[ct.c_char]] = []


def _pin_cstr(s: bytes) -> int:
    buf = ct.create_string_buffer(s)
    _PINNED_CSTRS.append(buf)
    return ct.addressof(buf)


##
# Layout, type, and runtime constants


TRUE_ADDR: int = id(True)
FALSE_ADDR: int = id(False)
NONE_ADDR: int = LL['none_addr']
VALUE_ERROR_ADDR: int = id(ValueError)
INDEX_ERROR_ADDR: int = id(IndexError)
STOP_ITER_ADDR: int = id(StopIteration)
BUILTIN_SUM_ADDR: int = id(builtins.sum)
BUILTIN_NEXT_ADDR: int = id(builtins.next)
LIST_SORT_ADDR: int = id(list.sort)
_KW_KEY: tuple[str, ...] = ('key',)
_KW_REV: tuple[str, ...] = ('reverse',)
_KW_KEY_REV: tuple[str, ...] = ('key', 'reverse')
KW_KEY_ADDR: int = id(_KW_KEY)
KW_REV_ADDR: int = id(_KW_REV)
KW_KEY_REV_ADDR: int = id(_KW_KEY_REV)
ERR_MIN_EMPTY_ADDR: int = _pin_cstr(b'min() iterable argument is empty')
ERR_MAX_EMPTY_ADDR: int = _pin_cstr(b'max() iterable argument is empty')
ERR_LIST_MODIFIED_ADDR: int = _pin_cstr(b'list modified during sort')
INT_TYPE_ADDR: int = LONG['int_type_addr']
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
FLOAT_TYPE_ADDR: int = LL['float_type_addr']
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
BYTES_TYPE_ADDR: int = OBJ.bytes_type_addr
BYTEARRAY_TYPE_ADDR: int = OBJ.bytearray_type_addr
ARRAY_TYPE_ADDR: int = id(array.array)
RANGE_TYPE_ADDR: int = id(range)
NONE_TYPE_ADDR: int = OBJ.none_type_addr
DICT_KEYS_TYPE_ADDR: int = id(type({}.keys()))
DICT_VALUES_TYPE_ADDR: int = id(type({}.values()))
DICT_ITEMS_TYPE_ADDR: int = id(type({}.items()))
NB_BOOL_OFF: int = LL['nb_bool_offset']
MP_LENGTH_OFF: int = LL['mp_length_offset']
SQ_LENGTH_OFF: int = LL['sq_length_offset']
LIST_TYPE_ADDR: int = OBJ.list_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
FROZENDICT_TYPE_ADDR: int = OBJ.frozendict_type_addr
SENTINEL_TYPE_ADDR: int = OBJ.sentinel_type_addr
DICT_TYPE_ADDR: int = OBJ.dict_type_addr
SET_TYPE_ADDR: int = LL['set_type_addr']
FROZENSET_TYPE_ADDR: int = LL['frozenset_type_addr']
GEN_TYPE_ADDR: int = LL['gen_type_addr']
FUNC_TYPE_ADDR: int = OBJ.function_type_addr
METHOD_TYPE_ADDR: int = OBJ.method_type_addr
CFUNCTION_TYPE_ADDR: int = OBJ.builtin_function_type_addr
LISTITER_TYPE_ADDR: int = OBJ.listiter_type_addr
TUPLEITER_TYPE_ADDR: int = OBJ.tupleiter_type_addr
RANGEITER_TYPE_ADDR: int = OBJ.rangeiter_type_addr
MAP_TYPE_ADDR: int = id(map)
FILTER_TYPE_ADDR: int = id(filter)
BOTH_COMPACT_LIMIT: int = LONG['both_compact_limit']
SIGN_MASK: int = LONG['sign_mask']
SMALL_INT_ZERO_ADDR: int = OBJ.small_int_zero_addr
SMALL_INT_STRIDE: int = OBJ.small_int_stride
SMALL_INT_NEG: int = OBJ.small_int_neg_count
SMALL_INT_SPAN: int = SMALL_INT_NEG + OBJ.small_int_pos_count
BYTES_SVAL_OFF: int = LL['bytes_sval_offset']
CS_SIZE: int = LL['critical_section_size']
TYPE_ITERNEXT_OFF: int = ROTE['type_iternext_offset']
TUPLE_ITEMS_OFF: int = OBJ.tuple_items_offset
TSTATE_TID_OFF: int = ENTRY['tstate_tid_offset']
TSTATE_CURRENT_FRAME_OFF: int = LL['tstate_current_frame_offset']
TSTATE_EVAL_BREAKER_OFF: int = LL['tstate_eval_breaker_offset']
TSTATE_C_STACK_SOFT_LIMIT_OFF: int = ENTRY['tstate_c_stack_soft_limit_offset']
LIST_ITEMS_OFF: int = OBJ.list_items_offset
GC_BITS_SHARED: int = OBJ.gc_bits_shared
OB_GC_BITS_OFF: int = OBJ.ob_gc_bits_offset
GC_BITS_TRACKED: int = LL['gc_bits_tracked']
TPFLAGS_HAVE_GC: int = LL['tpflags_have_gc']
OB_MUTEX_OFF: int = LL['ob_mutex_offset']
_BA_LAY = bytearray_layout()
BA_VALID: int = 1 if _BA_LAY.valid else 0
BA_SIZE_OFF: int = _BA_LAY.ob_size_offset
BA_START_OFF: int = _BA_LAY.ob_start_offset
DEFAULT_FUNC_VC_ADDR: int = ENTRY['function_default_vectorcall_addr']
RT_FUNC_VC_ADDR: int = ENTRY['function_rt_vectorcall_addr']
CLEAN_IVERS_ADDR: int = ENTRY['clean_ivers_addr']
CODE_EXTRA_OFF: int = ENTRY['code_extra_offset']
CODE_EXTRA_INDEX_ADDR: int = ENTRY['code_extra_index_addr']
CODE_EXTRA_SIZE_OFF: int = ENTRY['code_extra_size_offset']
CODE_EXTRA_ENTRIES_OFF: int = ENTRY['code_extra_entries_offset']
CODE_STATE_FAST_DIRECT_OFF: int = ENTRY['code_state_fast_direct_offset']
CODE_STATE_FAST_FRAMELESS_OFF: int = ENTRY['code_state_fast_frameless_offset']
METHOD_FUNC_OFF: int = OBJ.method_func_offset
METHOD_SELF_OFF: int = OBJ.method_self_offset
CFUNCTION_ML_OFF: int = OBJ.cfunction_ml_offset
CFUNCTION_SELF_OFF: int = OBJ.cfunction_self_offset
METHODDEF_METH_OFF: int = OBJ.methoddef_meth_offset
METHODDEF_FLAGS_OFF: int = OBJ.methoddef_flags_offset
METH_O: int = OBJ.meth_o
RT_GEN_RESUME_ADDR: int = LL['rt_gen_resume_addr']
GEN_NOT_TAKEN: int = LL['gen_not_taken']
FRAMELESS_DEOPT: int = 2
FRAMELESS_RESUME: int = 4
PY_LT: int = 0
PY_GT: int = 4
F64_ABS_MASK: int = ScalarInt(0x7FFF_FFFF_FFFF_FFFF)
F64_INF_BITS: int = ScalarInt(0x7FF0_0000_0000_0000)


##
# Inline building blocks & builtin stubs


# cpy: none (PAAL eval_breaker guard; reads PyThreadState.eval_breaker)
@mir_inline
def _breaker_clean(tstate: ptr) -> bool_:
    return (
        atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF)
        == atomic_load_u64_relaxed(ptr(CLEAN_IVERS_ADDR), 0)
    )


# cpy: Objects/longobject.c:PyLong_FromSsize_t
@mir_inline
def _box_i64_inline(v: i64) -> ptr:
    if u64(v + SMALL_INT_NEG) < u64(SMALL_INT_SPAN):
        return ptr(SMALL_INT_ZERO_ADDR + v * SMALL_INT_STRIDE)
    return cpy.PyLong_FromSsize_t(v)


# cpy: Objects/object.c:PyObject_IsTrue
@mir_inline
def _fast_is_true_pure(obj: ptr) -> i32:
    """Pure non-Python truthiness check: returns 0 (falsy), 1 (truthy), or 2 (custom type, call PyObject_IsTrue)."""

    if obj == TRUE_ADDR:
        return i32(1)
    if obj in (FALSE_ADDR, NONE_ADDR):
        return i32(0)
    tp: ptr = PyObj(obj).ob_type
    if tp == INT_TYPE_ADDR:
        return i32(1) if (PyLong(obj).lv_tag >> u64(3)) != u64(0) else i32(0)
    if tp == UNICODE_TYPE_ADDR:
        return i32(1) if PyUnicode(obj).length != 0 else i32(0)
    if tp in (LIST_TYPE_ADDR, TUPLE_TYPE_ADDR, BYTES_TYPE_ADDR):
        return i32(1) if PyVarObj(obj).ob_size != 0 else i32(0)
    if tp in (DICT_TYPE_ADDR, FROZENDICT_TYPE_ADDR):
        return i32(1) if PyDict(obj).ma_used != 0 else i32(0)
    if tp == SENTINEL_TYPE_ADDR:
        return i32(1)
    if tp in (SET_TYPE_ADDR, FROZENSET_TYPE_ADDR):
        return i32(1) if PySet(obj).used != 0 else i32(0)
    if tp == FLOAT_TYPE_ADDR:
        return i32(1) if PyFloat(obj).ob_fval != 0.0 else i32(0)
    return i32(2)


# cpy: Objects/object.c:PyObject_IsTrue
@mir_inline
def _fast_is_true(obj: ptr) -> i32:
    t: i32 = _fast_is_true_pure(obj)
    if likely(t != i32(2)):
        return t
    return cpy.PyObject_IsTrue(obj)


# cpy: Include/internal/pycore_list.h:_PyList_AppendTakeRef, Objects/listobject.c:_PyList_AppendTakeRefListResize
@mir_inline
def _fast_list_append_steal(res: ptr, item: ptr, tid: u64) -> i32:
    """Append stolen `item` to a freshly-allocated unshared `list` `res`; returns 0 on ok, -1 on OOM."""

    l_obj = PyList(res)
    sz: i64 = l_obj.ob_size
    if likely(sz < l_obj.allocated):
        store_ptr(l_obj.ob_item, sz * 8, item)
        l_obj.ob_size = sz + 1
        return i32(0)

    return cpy.PyList_AppendTakeRefListResize(res, item)


##
# Fast 1-arg callable dispatch (frameless Python function / bound method / METH_O C builtin / fallback)


# cpy: Objects/abstract.c:PyObject_CallOneArg, Objects/methodobject.c:cfunction_vectorcall_O
@mir_fn
def _ll_call1_fast(tstate: ptr, func: ptr, tid: u64, arg: ptr) -> ptr:
    """Call `func(arg)` through `fast_frameless_entry` (func or bound method) or direct `METH_O`, else vectorcall."""

    tp: ptr = PyObj(func).ob_type
    if tp == FUNC_TYPE_ADDR:
        fn = PyFunction(func)
        vc: ptr = fn.vectorcall
        if likely(vc in (DEFAULT_FUNC_VC_ADDR, RT_FUNC_VC_ADDR)):
            code: ptr = fn.func_code
            co = PyCode(code)
            if likely(co.co_argcount == i32(1) and co.co_kwonlyargcount == i32(0)):
                if likely(_breaker_clean(tstate)):
                    extra: ptr = atomic_load_ptr_acquire(code + CODE_EXTRA_OFF)
                    idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
                    if likely(extra != NULL and u64(idx) < load_u64(extra, CODE_EXTRA_SIZE_OFF)):
                        cs: ptr = atomic_load_ptr_acquire(extra + CODE_EXTRA_ENTRIES_OFF + idx * 8)
                        if likely(cs != NULL):
                            fl: ptr = atomic_load_ptr_acquire(cs + CODE_STATE_FAST_FRAMELESS_OFF)
                            if likely(fl != NULL and atomic_load_ptr_acquire(cs + CODE_STATE_FAST_DIRECT_OFF) != NULL):
                                fl_tcs: ptr = ll_tcs_get(tstate)
                                fl_d: u64 = ll_tcs_fl_enter(fl_tcs)
                                res: ptr = call_ptr(fl, ptr, (ptr, tstate), (ptr, func), (u64, tid), (ptr, arg))
                                ll_tcs_fl_exit(fl_tcs, fl_d)
                                if likely(u64(res) > u64(FRAMELESS_RESUME)):
                                    return res

                                if u64(res) != u64(FRAMELESS_DEOPT):
                                    return rt.hir_frameless_finish(
                                        tstate, load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF))

    elif tp == METHOD_TYPE_ADDR:
        m_func: ptr = load_ptr(func, METHOD_FUNC_OFF)
        if likely(PyObj(m_func).ob_type == FUNC_TYPE_ADDR):
            mfn = PyFunction(m_func)
            mvc: ptr = mfn.vectorcall
            if likely(mvc in (DEFAULT_FUNC_VC_ADDR, RT_FUNC_VC_ADDR)):
                mcode: ptr = mfn.func_code
                mco = PyCode(mcode)
                if likely(mco.co_argcount == i32(2) and mco.co_kwonlyargcount == i32(0)):
                    if likely(_breaker_clean(tstate)):
                        mextra: ptr = atomic_load_ptr_acquire(mcode + CODE_EXTRA_OFF)
                        midx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
                        if likely(mextra != NULL and u64(midx) < load_u64(mextra, CODE_EXTRA_SIZE_OFF)):
                            mcs: ptr = atomic_load_ptr_acquire(mextra + CODE_EXTRA_ENTRIES_OFF + midx * 8)
                            if likely(mcs != NULL):
                                mfl: ptr = atomic_load_ptr_acquire(mcs + CODE_STATE_FAST_FRAMELESS_OFF)
                                if likely(
                                        mfl != NULL and
                                        atomic_load_ptr_acquire(mcs + CODE_STATE_FAST_DIRECT_OFF) != NULL,
                                ):
                                    m_self: ptr = load_ptr(func, METHOD_SELF_OFF)
                                    mfl_tcs: ptr = ll_tcs_get(tstate)
                                    mfl_d: u64 = ll_tcs_fl_enter(mfl_tcs)
                                    mres: ptr = call_ptr(
                                        mfl,
                                        ptr,
                                        (ptr, tstate),
                                        (ptr, m_func),
                                        (u64, tid),
                                        (ptr, m_self),
                                        (ptr, arg),
                                    )
                                    ll_tcs_fl_exit(mfl_tcs, mfl_d)
                                    if likely(u64(mres) > u64(FRAMELESS_RESUME)):
                                        return mres

                                    if u64(mres) != u64(FRAMELESS_DEOPT):
                                        return rt.hir_frameless_finish(
                                            tstate, load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF))

    elif tp == CFUNCTION_TYPE_ADDR:
        ml: ptr = load_ptr(func, CFUNCTION_ML_OFF)
        here: ptr = stack_alloc(8)
        if (
                load_i32(ml, METHODDEF_FLAGS_OFF) == i32(METH_O) and
                _breaker_clean(tstate) and
                u64(here) >= load_u64(tstate, TSTATE_C_STACK_SOFT_LIMIT_OFF)
        ):
            meth: ptr = load_ptr(ml, METHODDEF_METH_OFF)
            c_self: ptr = load_ptr(func, CFUNCTION_SELF_OFF)
            return call_ptr(meth, ptr, (ptr, c_self), (ptr, arg))

    return cpy.PyObject_CallOneArg(func, arg)


##
# Fast iterator stepping (gen, listiter, tupleiter, rangeiter, map, filter, generic)


# cpy: Objects/listobject.c:listiter_next, Objects/tupleobject.c:tupleiter_next
# cpy: Objects/rangeobject.c:rangeiter_next
@mir_fn
def _ll_iter_next_leaf(tstate: ptr, it: ptr, tid: u64) -> ptr:
    """Advance non-map/filter iterator `it` without C-to-Python callbacks; returns owned item or NULL."""

    tp: ptr = PyObj(it).ob_type
    if tp == GEN_TYPE_ADDR:
        return rt.ll_gen_next_fast(tstate, it, tid)

    elif tp == LISTITER_TYPE_ADDR:
        li = PyListIter(it)
        seq: ptr = li.it_seq
        if unlikely(seq == NULL):
            return NULL

        li_hdr = PyObj(it)
        l_seq = PyList(seq)
        if likely(
                li_hdr.ob_tid == tid and
                li_hdr.ob_ref_local == u32(1) and
                li_hdr.ob_ref_shared == 0 and
                (l_seq.ob_tid == tid or (l_seq.ob_gc_bits & u8(GC_BITS_SHARED)) != u8(0)),
        ):
            idx: i64 = li.it_index
            if likely(u64(idx) < u64(l_seq.ob_size)):
                items_l: ptr = atomic_load_ptr_acquire(seq + LIST_ITEMS_OFF)
                if likely(items_l != NULL and u64(idx) < u64(load_i64(items_l, -8))):
                    slot_l: ptr = items_l + idx * 8
                    item_l: ptr = atomic_load_ptr_acquire(slot_l)
                    if likely(item_l != NULL):
                        got_l: ptr = sr_try_new_compare_strong(slot_l, item_l, tid)
                        if likely(got_l != NULL):
                            li.it_index = idx + 1
                            return got_l

    elif tp == TUPLEITER_TYPE_ADDR:
        ti = PyTupleIter(it)
        tseq: ptr = ti.it_seq
        if unlikely(tseq == NULL):
            return NULL
        ti_hdr = PyObj(it)
        if likely(ti_hdr.ob_tid == tid and ti_hdr.ob_ref_local == u32(1) and ti_hdr.ob_ref_shared == 0):
            tidx: i64 = ti.it_index
            t_obj = PyTuple(tseq)
            if likely(u64(tidx) < u64(t_obj.ob_size)):
                ti.it_index = tidx + 1
                titem: ptr = t_obj.ob_item[tidx]
                incref(titem, tid)
                return titem

            return NULL

    elif tp == RANGEITER_TYPE_ADDR:
        ri_hdr = PyObj(it)
        if likely(ri_hdr.ob_tid == tid and ri_hdr.ob_ref_local == u32(1) and ri_hdr.ob_ref_shared == 0):
            ri = PyRangeIter(it)
            rem: i64 = ri.len
            if likely(rem > 0):
                cur: i64 = ri.start
                ri.start = cur + ri.step
                ri.len = rem - 1
                return _box_i64_inline(cur)

            return NULL

    func: ptr = load_ptr(tp, TYPE_ITERNEXT_OFF)
    if unlikely(func == NULL):
        return NULL
    nxt: ptr = call_ptr(func, ptr, (ptr, it))
    if nxt == NULL and cpy.PyErr_Occurred() != NULL and cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != i32(0):
        cpy.PyErr_Clear()
    return nxt


# cpy: Python/bltinmodule.c:map_next, Python/bltinmodule.c:filter_next, Objects/abstract.c:PyIter_Next
@mir_fn
def _ll_iter_next_fast(tstate: ptr, it: ptr, tid: u64) -> ptr:
    """Advance iterator `it` (including 1-iter `map` and `filter`) without C-to-Python callbacks."""

    tp: ptr = PyObj(it).ob_type
    if tp == MAP_TYPE_ADDR:
        iters: ptr = load_ptr(it, MAP_ITERS_OFF)
        if likely(PyTuple(iters).ob_size == 1):
            inner_it: ptr = PyTuple(iters).ob_item[0]
            raw_item: ptr = _ll_iter_next_leaf(tstate, inner_it, tid)
            if unlikely(raw_item == NULL):
                return NULL
            fn_m: ptr = load_ptr(it, MAP_FUNC_OFF)
            mapped: ptr = _ll_call1_fast(tstate, fn_m, tid, raw_item)
            decref(raw_item, tid)
            if unlikely(
                    mapped == NULL and
                    cpy.PyErr_Occurred() != NULL and
                    cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != i32(0),
            ):
                cpy.PyErr_Clear()
            return mapped

    elif tp == FILTER_TYPE_ADDR:
        fn_f: ptr = load_ptr(it, FILTER_FUNC_OFF)
        it_f: ptr = load_ptr(it, FILTER_IT_OFF)
        while True:
            fitem: ptr = _ll_iter_next_leaf(tstate, it_f, tid)
            if unlikely(fitem == NULL):
                return NULL

            if fn_f == NONE_ADDR:
                ok_n: i32 = _fast_is_true(fitem)
                if ok_n > i32(0):
                    return fitem
                decref(fitem, tid)
                if unlikely(ok_n < i32(0)):
                    if cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != i32(0):
                        cpy.PyErr_Clear()
                    return NULL
            else:
                pred: ptr = _ll_call1_fast(tstate, fn_f, tid, fitem)
                if unlikely(pred == NULL):
                    decref(fitem, tid)
                    if cpy.PyErr_Occurred() != NULL and cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != i32(0):
                        cpy.PyErr_Clear()
                    return NULL

                ok_p: i32 = _fast_is_true(pred)
                decref(pred, tid)
                if ok_p > i32(0):
                    return fitem
                decref(fitem, tid)
                if unlikely(ok_p < i32(0)):
                    if cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != i32(0):
                        cpy.PyErr_Clear()
                    return NULL

    return _ll_iter_next_leaf(tstate, it, tid)


# cpy: Python/bltinmodule.c:map_next, Python/bltinmodule.c:filter_next
@mir_fn
def ll_for_iter_map_filter(tstate: ptr, iter_o: ptr, tid: u64) -> ptr:
    """Fast `FOR_ITER` path for `map` (1-iter) and `filter` objects, avoiding C-to-Python callbacks."""

    return _ll_iter_next_fast(tstate, iter_o, tid)


##
# `all(iterable)` and `any(iterable)` (compile-time specialized via `spec={'is_any': False/True}`)


# cpy: Python/bltinmodule.c:builtin_all, Python/bltinmodule.c:builtin_any
@mir_fn
def _ll_builtin_all_any(tstate: ptr, iterable: ptr, is_any: bool_) -> i32:
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tp: ptr = PyObj(iterable).ob_type
    if tp == LIST_TYPE_ADDR:
        l_aa = PyList(iterable)
        i: i64 = 0
        while True:
            el_aa: ptr = NULL
            if likely(l_aa.ob_tid == tid or (l_aa.ob_gc_bits & u8(GC_BITS_SHARED)) != u8(0)):
                sz_aa: i64 = l_aa.ob_size
                if i >= sz_aa:
                    return i32(0) if is_any else i32(1)
                items_aa: ptr = atomic_load_ptr_acquire(iterable + LIST_ITEMS_OFF)
                if likely(items_aa != NULL and u64(i) < u64(load_i64(items_aa, -8))):
                    slot_aa: ptr = items_aa + i * 8
                    raw_aa: ptr = atomic_load_ptr_acquire(slot_aa)
                    if likely(raw_aa != NULL):
                        el_aa = sr_try_new_compare_strong(slot_aa, raw_aa, tid)
            if unlikely(el_aa == NULL):
                el_aa = cpy.PyList_GetItemRef(iterable, i)
                if el_aa == NULL:
                    if cpy.PyErr_ExceptionMatches(ptr(INDEX_ERROR_ADDR)) != i32(0):
                        cpy.PyErr_Clear()
                        return i32(0) if is_any else i32(1)

                    return i32(-1)

            i += 1
            t_pure: i32 = _fast_is_true_pure(el_aa)
            if unlikely(t_pure == i32(2)):
                t_pure = cpy.PyObject_IsTrue(el_aa)
            decref(el_aa, tid)
            if unlikely(t_pure < i32(0)):
                return i32(-1)

            if is_any:
                if t_pure != i32(0):
                    return i32(1)
            else:
                if t_pure == i32(0):
                    return i32(0)

    elif tp == TUPLE_TYPE_ADDR:
        t_obj = PyTuple(iterable)
        tsz: i64 = t_obj.ob_size
        ti: i64 = 0
        while ti < tsz:
            titem: ptr = t_obj.ob_item[ti]
            ti += 1
            tt: i32 = _fast_is_true_pure(titem)
            if unlikely(tt == i32(2)):
                tt = cpy.PyObject_IsTrue(titem)
                if unlikely(tt < i32(0)):
                    return i32(-1)

            if is_any:
                if tt != i32(0):
                    return i32(1)
            else:
                if tt == i32(0):
                    return i32(0)

        return i32(0) if is_any else i32(1)

    elif tp == BYTES_TYPE_ADDR:
        bsz: i64 = PyBytes(iterable).ob_size
        bptr: ptr = iterable + BYTES_SVAL_OFF
        bi: i64 = 0
        while bi < bsz:
            bv: u8 = load_u8(bptr, bi)
            bi += 1
            if is_any:
                if bv != u8(0):
                    return i32(1)
            else:
                if bv == u8(0):
                    return i32(0)

        return i32(0) if is_any else i32(1)

    elif tp == BYTEARRAY_TYPE_ADDR and BA_VALID != 0:
        cs: ptr = stack_alloc(CS_SIZE)
        cpy.PyCriticalSection_Begin(cs, iterable)
        basz: i64 = load_i64(iterable, BA_SIZE_OFF)
        baptr: ptr = load_ptr(iterable, BA_START_OFF)
        bai: i64 = 0
        bares: i32 = i32(0) if is_any else i32(1)
        while bai < basz:
            bav: u8 = load_u8(baptr, bai)
            bai += 1
            if is_any:
                if bav != u8(0):
                    bares = i32(1)
                    break
            else:
                if bav == u8(0):
                    bares = i32(0)
                    break

        cpy.PyCriticalSection_End(cs)
        return bares

    elif tp == GEN_TYPE_ADDR:
        while True:
            gitem: ptr = rt.ll_gen_next_fast(tstate, iterable, tid)
            if gitem == NULL:
                if unlikely(cpy.PyErr_Occurred() != NULL):
                    return i32(-1)
                return i32(0) if is_any else i32(1)
            gt: i32 = _fast_is_true(gitem)
            decref(gitem, tid)
            if unlikely(gt < i32(0)):
                return i32(-1)

            if is_any:
                if gt != i32(0):
                    return i32(1)
            else:
                if gt == i32(0):
                    return i32(0)

    it: ptr = cpy.PyObject_GetIter(iterable)
    if unlikely(it == NULL):
        return i32(-1)

    while True:
        nxt: ptr = _ll_iter_next_fast(tstate, it, tid)
        if nxt == NULL:
            decref(it, tid)
            if unlikely(cpy.PyErr_Occurred() != NULL):
                return i32(-1)
            return i32(0) if is_any else i32(1)

        nt: i32 = _fast_is_true(nxt)
        decref(nxt, tid)
        if unlikely(nt < i32(0)):
            decref(it, tid)
            return i32(-1)

        if is_any:
            if nt != i32(0):
                decref(it, tid)
                return i32(1)
        else:
            if nt == i32(0):
                decref(it, tid)
                return i32(0)


##
# `sum(iterable[, start])`


# cpy: Python/bltinmodule.c:builtin_sum_impl
@mir_fn
def _ll_sum_delegate(iterable: ptr, start: ptr) -> ptr:
    argv: ptr = stack_alloc(16)
    store_ptr(argv, 0, iterable)
    if start == NULL:
        return cpy.PyObject_Vectorcall(ptr(BUILTIN_SUM_ADDR), argv, u64(1), NULL)
    store_ptr(argv, 8, start)
    return cpy.PyObject_Vectorcall(ptr(BUILTIN_SUM_ADDR), argv, u64(2), NULL)


# cpy: none (IEEE-754 f64 abs bitmask helper for Python/bltinmodule.c:cs_add)
@mir_inline
def _f64_abs(x: f64) -> i64:
    return f64_bits(x) & F64_ABS_MASK


# cpy: Python/bltinmodule.c:cs_to_double
@mir_inline
def _cs_to_double(hi: f64, lo: f64) -> f64:
    if lo != 0.0 and (f64_bits(lo) & F64_ABS_MASK) < F64_INF_BITS:
        return hi + lo
    return hi


# cpy: Python/bltinmodule.c:builtin_sum_impl
@mir_fn
def _ll_sum_rest_boxed(tstate: ptr, it: ptr, acc_obj: ptr, first_item: ptr, tid: u64) -> ptr:
    """Continue `sum` from an owned `acc_obj` and owned `first_item` over owned iterator `it`."""

    acc: ptr = cpy.PyNumber_Add(acc_obj, first_item)
    decref(acc_obj, tid)
    decref(first_item, tid)
    if unlikely(acc == NULL):
        decref(it, tid)
        return NULL

    while True:
        nxt: ptr = _ll_iter_next_fast(tstate, it, tid)
        if nxt == NULL:
            decref(it, tid)
            if unlikely(cpy.PyErr_Occurred() != NULL):
                decref(acc, tid)
                return NULL

            return acc

        tmp: ptr = cpy.PyNumber_Add(acc, nxt)
        decref(acc, tid)
        decref(nxt, tid)
        if unlikely(tmp == NULL):
            decref(it, tid)
            return NULL

        acc = tmp


# cpy: Python/bltinmodule.c:builtin_sum_impl, Python/bltinmodule.c:cs_add, Python/bltinmodule.c:cs_to_double
@mir_fn
def ll_builtin_sum(tstate: ptr, iterable: ptr, start: ptr) -> ptr:
    """Fast `sum(iterable[, start])` with unboxed s59 int loop over list/tuple/gen/map/filter/iter."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    acc: i64 = 0
    ok_slot: ptr = stack_alloc(8)
    if start != NULL:
        stp: ptr = PyObj(start).ob_type
        if stp != INT_TYPE_ADDR:
            # Delegate str/bytes/bytearray (exact TypeError) and float (Neumaier/-0.0) or custom start directly.
            return _ll_sum_delegate(iterable, start)

        sval: i64 = _unbox_compact_int(start, ok_slot)
        if load_ptr(ok_slot, 0) == NULL:
            return _ll_sum_delegate(iterable, start)
        acc = sval

    tp: ptr = PyObj(iterable).ob_type
    if tp == LIST_TYPE_ADDR:
        l_obj = PyList(iterable)
        sum_uniq: bool_ = (
            atomic_load_u8_relaxed(iterable, OB_MUTEX_OFF) == u8(0) and
            l_obj.ob_ref_local == u32(1) and
            l_obj.ob_tid == tid and
            l_obj.ob_ref_shared == 0
        )
        sum_ok: bool_ = sum_uniq or mutex_trylock(iterable)
        if likely(sum_ok):
            sz: i64 = l_obj.ob_size
            items: ptr = l_obj.ob_item
            i: i64 = 0
            while i < sz:
                el: ptr = load_ptr(items, i * 8)
                v: i64 = _unbox_compact_int(el, ok_slot)
                if unlikely(load_ptr(ok_slot, 0) == NULL):
                    if not sum_uniq:
                        mutex_unlock(iterable)
                    return _ll_sum_delegate(iterable, start)
                nxt_acc: i64 = acc + v
                if unlikely(((nxt_acc << 4) >> 4) != nxt_acc):
                    if not sum_uniq:
                        mutex_unlock(iterable)
                    return _ll_sum_delegate(iterable, start)
                acc = nxt_acc
                i += 1

            if not sum_uniq:
                mutex_unlock(iterable)
            return _box_i64_inline(acc)

    elif tp == TUPLE_TYPE_ADDR:
        t_obj = PyTuple(iterable)
        tsz: i64 = t_obj.ob_size
        ti: i64 = 0
        while ti < tsz:
            tel: ptr = t_obj.ob_item[ti]
            tv: i64 = _unbox_compact_int(tel, ok_slot)
            if unlikely(load_ptr(ok_slot, 0) == NULL):
                return _ll_sum_delegate(iterable, start)
            tnxt: i64 = acc + tv
            if unlikely(((tnxt << 4) >> 4) != tnxt):
                return _ll_sum_delegate(iterable, start)
            acc = tnxt
            ti += 1

        return _box_i64_inline(acc)

    it: ptr = NULL
    first_non_int: ptr = NULL
    if tp == GEN_TYPE_ADDR:
        acc_slot: ptr = stack_alloc(8)
        st_slot: ptr = stack_alloc(8)
        gitem: ptr = rt.ll_gen_sum_int(tstate, iterable, acc, tid, acc_slot, st_slot)
        acc = load_i64(acc_slot, 0)
        gst: i32 = load_i32(st_slot, 0)
        if likely(gst == 0):
            if unlikely(cpy.PyErr_Occurred() != NULL):
                return NULL
            return _box_i64_inline(acc)
        incref(iterable, tid)
        it = iterable
        if gst == 1:
            first_non_int = gitem
    else:
        it = cpy.PyObject_GetIter(iterable)
        if unlikely(it == NULL):
            return NULL

    while True:
        item: ptr = NULL
        if unlikely(first_non_int != NULL):
            item = first_non_int
            first_non_int = NULL
        else:
            item = _ll_iter_next_fast(tstate, it, tid)
            if item == NULL:
                decref(it, tid)
                if unlikely(cpy.PyErr_Occurred() != NULL):
                    return NULL
                return _box_i64_inline(acc)

            iv: i64 = _unbox_compact_int(item, ok_slot)
            if likely(load_ptr(ok_slot, 0) != NULL):
                inxt: i64 = acc + iv
                if likely(((inxt << 4) >> 4) == inxt):
                    acc = inxt
                    decref(item, tid)
                    continue
            elif PyObj(item).ob_type == BOOL_TYPE_ADDR:
                bval: i64 = 1 if item == TRUE_ADDR else 0
                bnxt: i64 = acc + bval
                if likely(((bnxt << 4) >> 4) == bnxt):
                    acc = bnxt
                    decref(item, tid)
                    continue

        # Non-int (e.g. float, custom) or s59 overflow: switch seamlessly without losing already-yielded items.
        if PyObj(item).ob_type == FLOAT_TYPE_ADDR:
            # Match CPython builtin_sum_impl: uncompensated first add (int + float), then Neumaier cs_add loop.
            fsum: f64 = f64(acc) + PyFloat(item).ob_fval
            comp: f64 = 0.0
            decref(item, tid)
            while True:
                nxt_f: ptr = _ll_iter_next_fast(tstate, it, tid)
                if nxt_f == NULL:
                    decref(it, tid)
                    if unlikely(cpy.PyErr_Occurred() != NULL):
                        return NULL
                    return cpy.PyFloat_FromDouble(_cs_to_double(fsum, comp))

                ntp: ptr = PyObj(nxt_f).ob_type
                if likely(ntp == FLOAT_TYPE_ADDR):
                    xv: f64 = PyFloat(nxt_f).ob_fval
                    t_f: f64 = fsum + xv
                    if _f64_abs(fsum) >= _f64_abs(xv):
                        comp += (fsum - t_f) + xv
                    else:
                        comp += (xv - t_f) + fsum
                    fsum = t_f
                    decref(nxt_f, tid)
                    continue

                if ntp == INT_TYPE_ADDR:
                    iv2: i64 = _unbox_compact_int(nxt_f, ok_slot)
                    xv2: f64 = 0.0
                    if likely(load_ptr(ok_slot, 0) != NULL):
                        xv2 = f64(iv2)
                    else:
                        xv2 = cpy.PyLong_AsDouble(nxt_f)
                        if unlikely(xv2 == -1.0 and cpy.PyErr_Occurred() != NULL):
                            decref(nxt_f, tid)
                            decref(it, tid)
                            return NULL
                    t_f2: f64 = fsum + xv2
                    if _f64_abs(fsum) >= _f64_abs(xv2):
                        comp += (fsum - t_f2) + xv2
                    else:
                        comp += (xv2 - t_f2) + fsum
                    fsum = t_f2
                    decref(nxt_f, tid)
                    continue

                base_f2: ptr = cpy.PyFloat_FromDouble(_cs_to_double(fsum, comp))
                if unlikely(base_f2 == NULL):
                    decref(nxt_f, tid)
                    decref(it, tid)
                    return NULL

                return _ll_sum_rest_boxed(tstate, it, base_f2, nxt_f, tid)

        boxed_acc: ptr = _box_i64_inline(acc)
        if unlikely(boxed_acc == NULL):
            decref(item, tid)
            decref(it, tid)
            return NULL

        return _ll_sum_rest_boxed(tstate, it, boxed_acc, item, tid)


##
# `list(iterable)`, `tuple(iterable)`, `set(iterable)` — fast gen / map / filter / seq materialization


# cpy: Objects/abstract.c:PySequence_List, Objects/listobject.c:_list_extend
@mir_fn
def ll_builtin_list(tstate: ptr, iterable: ptr) -> ptr:
    """Fast `list(iterable)` driving compiled generators, `map`, `filter`, `list`, and `tuple` without C callbacks."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tp: ptr = PyObj(iterable).ob_type
    if tp == LIST_TYPE_ADDR:
        l_in = PyList(iterable)
        lst_uniq: bool_ = (
            atomic_load_u8_relaxed(iterable, OB_MUTEX_OFF) == u8(0) and
            l_in.ob_ref_local == u32(1) and
            l_in.ob_tid == tid and
            l_in.ob_ref_shared == 0
        )
        if likely(lst_uniq or mutex_trylock(iterable)):
            sz: i64 = l_in.ob_size
            res_l: ptr = cpy.PyList_New(sz)
            if unlikely(res_l == NULL):
                if not lst_uniq:
                    mutex_unlock(iterable)
                return NULL
            src: ptr = l_in.ob_item
            dst: ptr = PyList(res_l).ob_item
            i: i64 = 0
            while i < sz:
                el: ptr = load_ptr(src, i * 8)
                incref(el, tid)
                store_ptr(dst, i * 8, el)
                i += 1

            if not lst_uniq:
                mutex_unlock(iterable)
            return res_l

    elif tp == TUPLE_TYPE_ADDR:
        t_in = PyTuple(iterable)
        tsz: i64 = t_in.ob_size
        res_t: ptr = cpy.PyList_New(tsz)
        if unlikely(res_t == NULL):
            return NULL
        tdst: ptr = PyList(res_t).ob_item
        ti: i64 = 0
        while ti < tsz:
            tel: ptr = t_in.ob_item[ti]
            incref(tel, tid)
            store_ptr(tdst, ti * 8, tel)
            ti += 1

        return res_t

    elif tp == GEN_TYPE_ADDR:
        res_gen: ptr = cpy.PyList_New(0)
        if unlikely(res_gen == NULL):
            return NULL
        if unlikely(rt.ll_gen_drain_list(tstate, iterable, res_gen, tid) < i32(0)):
            decref(res_gen, tid)
            return NULL
        return res_gen

    elif tp in (MAP_TYPE_ADDR, FILTER_TYPE_ADDR):
        res_g: ptr = cpy.PyList_New(0)
        if unlikely(res_g == NULL):
            return NULL

        while True:
            item: ptr = _ll_iter_next_fast(tstate, iterable, tid)
            if item == NULL:
                if unlikely(cpy.PyErr_Occurred() != NULL):
                    decref(res_g, tid)
                    return NULL

                return res_g

            if unlikely(_fast_list_append_steal(res_g, item, tid) < i32(0)):
                decref(res_g, tid)
                return NULL

    return cpy.PySequence_List(iterable)


# cpy: Objects/tupleobject.c:_PyTuple_MaybeUntrack, Include/internal/pycore_gc.h:_PyObject_GC_MAY_BE_TRACKED
@mir_inline
def _maybe_untrack_fresh_tuple(tup: ptr) -> None:
    if tup == NULL:
        return
    n: i64 = PyVarObj(tup).ob_size
    if n == 0:
        return
    i: i64 = 0
    while i < n:
        el: ptr = load_ptr(tup, TUPLE_ITEMS_OFF + i * 8)
        etp: ptr = PyObj(el).ob_type
        if (PyType(etp).tp_flags & TPFLAGS_HAVE_GC) != 0:
            if (
                    etp != TUPLE_TYPE_ADDR or
                    (atomic_load_u8_relaxed(el, OB_GC_BITS_OFF) & u8(GC_BITS_TRACKED)) != u8(0)
            ):
                return
        i += 1
    atomic_store_u8_relaxed(
        tup,
        OB_GC_BITS_OFF,
        atomic_load_u8_relaxed(tup, OB_GC_BITS_OFF) & u8(~GC_BITS_TRACKED),
    )


# cpy: Objects/abstract.c:PySequence_Tuple, Objects/listobject.c:PyList_AsTuple
@mir_fn
def ll_builtin_tuple(tstate: ptr, iterable: ptr) -> ptr:
    """Fast `tuple(iterable)` with zero-list stack buffer for <=16-item generators (`nqueens`) and fast map/filter."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tp: ptr = PyObj(iterable).ob_type
    if tp == TUPLE_TYPE_ADDR:
        incref(iterable, tid)
        return iterable

    if tp == LIST_TYPE_ADDR:
        l_in = PyList(iterable)
        tup_uniq: bool_ = (
            atomic_load_u8_relaxed(iterable, OB_MUTEX_OFF) == u8(0) and
            l_in.ob_ref_local == u32(1) and
            l_in.ob_tid == tid and
            l_in.ob_ref_shared == 0
        )
        if likely(tup_uniq or mutex_trylock(iterable)):
            sz: i64 = l_in.ob_size
            tup_l: ptr = cpy.PyTuple_New(sz)
            if unlikely(tup_l == NULL):
                if not tup_uniq:
                    mutex_unlock(iterable)
                return NULL
            src: ptr = l_in.ob_item
            track_l: bool_ = False
            i: i64 = 0
            while i < sz:
                el: ptr = load_ptr(src, i * 8)
                incref(el, tid)
                eltp: ptr = PyObj(el).ob_type
                if (PyType(eltp).tp_flags & TPFLAGS_HAVE_GC) != 0:
                    if (
                            eltp != TUPLE_TYPE_ADDR or
                            (atomic_load_u8_relaxed(el, OB_GC_BITS_OFF) & u8(GC_BITS_TRACKED)) != u8(0)
                    ):
                        track_l = True
                store_ptr(tup_l, TUPLE_ITEMS_OFF + i * 8, el)
                i += 1

            if not tup_uniq:
                mutex_unlock(iterable)
            if not track_l and sz != 0:
                atomic_store_u8_relaxed(
                    tup_l,
                    OB_GC_BITS_OFF,
                    atomic_load_u8_relaxed(tup_l, OB_GC_BITS_OFF) & u8(~GC_BITS_TRACKED),
                )
            return tup_l

    elif tp == GEN_TYPE_ADDR:
        buf_g: ptr = stack_alloc(128)  # 16 pointers
        st_g: ptr = stack_alloc(8)
        ng: i64 = rt.ll_gen_drain_buf(tstate, iterable, buf_g, i64(16), tid, st_g)
        gst: i32 = load_i32(st_g, 0)
        if unlikely(gst < i32(0)):
            kg: i64 = 0
            while kg < ng:
                decref(load_ptr(buf_g, kg * 8), tid)
                kg += 1
            return NULL

        if likely(gst == i32(0)):
            tup_g: ptr = cpy.PyTuple_New(ng)
            if unlikely(tup_g == NULL):
                kg2: i64 = 0
                while kg2 < ng:
                    decref(load_ptr(buf_g, kg2 * 8), tid)
                    kg2 += 1
                return NULL
            jg: i64 = 0
            track_g: bool_ = False
            while jg < ng:
                el_g: ptr = load_ptr(buf_g, jg * 8)
                egtp: ptr = PyObj(el_g).ob_type
                if (PyType(egtp).tp_flags & TPFLAGS_HAVE_GC) != 0:
                    if (
                            egtp != TUPLE_TYPE_ADDR or
                            (atomic_load_u8_relaxed(el_g, OB_GC_BITS_OFF) & u8(GC_BITS_TRACKED)) != u8(0)
                    ):
                        track_g = True
                store_ptr(tup_g, TUPLE_ITEMS_OFF + jg * 8, el_g)
                jg += 1
            if not track_g and ng != 0:
                atomic_store_u8_relaxed(
                    tup_g,
                    OB_GC_BITS_OFF,
                    atomic_load_u8_relaxed(tup_g, OB_GC_BITS_OFF) & u8(~GC_BITS_TRACKED),
                )
            return tup_g

        lst_g: ptr = cpy.PyList_New(ng)
        if unlikely(lst_g == NULL):
            kg3: i64 = 0
            while kg3 < ng:
                decref(load_ptr(buf_g, kg3 * 8), tid)
                kg3 += 1
            return NULL
        ldst_g: ptr = PyList(lst_g).ob_item
        jg2: i64 = 0
        while jg2 < ng:
            store_ptr(ldst_g, jg2 * 8, load_ptr(buf_g, jg2 * 8))
            jg2 += 1
        if unlikely(rt.ll_gen_drain_list(tstate, iterable, lst_g, tid) < i32(0)):
            decref(lst_g, tid)
            return NULL
        tup_gb: ptr = cpy.PyList_AsTuple(lst_g)
        decref(lst_g, tid)
        _maybe_untrack_fresh_tuple(tup_gb)
        return tup_gb

    elif tp in (MAP_TYPE_ADDR, FILTER_TYPE_ADDR):
        buf: ptr = stack_alloc(128)  # 16 pointers
        n: i64 = 0
        while n < 16:
            item: ptr = _ll_iter_next_fast(tstate, iterable, tid)
            if item == NULL:
                if unlikely(cpy.PyErr_Occurred() != NULL):
                    k: i64 = 0
                    while k < n:
                        decref(load_ptr(buf, k * 8), tid)
                        k += 1

                    return NULL

                tup_s: ptr = cpy.PyTuple_New(n)
                if unlikely(tup_s == NULL):
                    k2: i64 = 0
                    while k2 < n:
                        decref(load_ptr(buf, k2 * 8), tid)
                        k2 += 1

                    return NULL

                j: i64 = 0
                track_s: bool_ = False
                while j < n:
                    el_s: ptr = load_ptr(buf, j * 8)
                    estp: ptr = PyObj(el_s).ob_type
                    if (PyType(estp).tp_flags & TPFLAGS_HAVE_GC) != 0:
                        if (
                                estp != TUPLE_TYPE_ADDR or
                                (atomic_load_u8_relaxed(el_s, OB_GC_BITS_OFF) & u8(GC_BITS_TRACKED)) != u8(0)
                        ):
                            track_s = True
                    store_ptr(tup_s, TUPLE_ITEMS_OFF + j * 8, el_s)
                    j += 1

                if not track_s and n != 0:
                    atomic_store_u8_relaxed(
                        tup_s,
                        OB_GC_BITS_OFF,
                        atomic_load_u8_relaxed(tup_s, OB_GC_BITS_OFF) & u8(~GC_BITS_TRACKED),
                    )
                return tup_s

            store_ptr(buf, n * 8, item)
            n += 1

        # Spill >16 items into a list and continue draining.
        lst: ptr = cpy.PyList_New(16)
        if unlikely(lst == NULL):
            k3: i64 = 0
            while k3 < 16:
                decref(load_ptr(buf, k3 * 8), tid)
                k3 += 1

            return NULL

        ldst: ptr = PyList(lst).ob_item
        j2: i64 = 0
        while j2 < 16:
            store_ptr(ldst, j2 * 8, load_ptr(buf, j2 * 8))
            j2 += 1

        while True:
            item2: ptr = _ll_iter_next_fast(tstate, iterable, tid)
            if item2 == NULL:
                if unlikely(cpy.PyErr_Occurred() != NULL):
                    decref(lst, tid)
                    return NULL

                tup_b: ptr = cpy.PyList_AsTuple(lst)
                decref(lst, tid)
                _maybe_untrack_fresh_tuple(tup_b)
                return tup_b

            if unlikely(_fast_list_append_steal(lst, item2, tid) < i32(0)):
                decref(lst, tid)
                return NULL

    return cpy.PySequence_Tuple(iterable)


# cpy: Objects/setobject.c:PySet_New, Objects/setobject.c:PySet_Add
@mir_fn
def ll_builtin_set(tstate: ptr, iterable: ptr) -> ptr:
    """Fast `set(iterable)` driving compiled generators, `map`, and `filter` directly via `rt_gen_resume`."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tp: ptr = PyObj(iterable).ob_type
    if tp in (GEN_TYPE_ADDR, MAP_TYPE_ADDR, FILTER_TYPE_ADDR):
        s: ptr = cpy.PySet_New(NULL)
        if unlikely(s == NULL):
            return NULL

        while True:
            item: ptr = _ll_iter_next_fast(tstate, iterable, tid)
            if item == NULL:
                if unlikely(cpy.PyErr_Occurred() != NULL):
                    decref(s, tid)
                    return NULL

                return s

            rc: i32 = cpy.PySet_Add(s, item)
            decref(item, tid)
            if unlikely(rc < i32(0)):
                decref(s, tid)
                return NULL

    return cpy.PySet_New(iterable)


##
# `min(iterable[, key=fn])` and `max(iterable[, key=fn])`


# cpy: Python/bltinmodule.c:min_max, Objects/object.c:PyObject_RichCompareBool
@mir_inline
def _fast_better(cand: ptr, best: ptr, is_max: bool_) -> i32:
    """Returns 1 if `cand` beats `best` (`cand > best` if `is_max` else `cand < best`), 0 if not, -1 on error."""

    tp_c: ptr = PyObj(cand).ob_type
    if likely(tp_c == PyObj(best).ob_type):
        if tp_c == INT_TYPE_ADDR:
            tc: u64 = PyLong(cand).lv_tag
            tb: u64 = PyLong(best).lv_tag
            if likely(tc < u64(BOTH_COMPACT_LIMIT) and tb < u64(BOTH_COMPACT_LIMIT)):
                vc: i64 = (1 - i64(tc & u64(SIGN_MASK))) * i64(PyLong(cand).ob_digit[0])
                vb: i64 = (1 - i64(tb & u64(SIGN_MASK))) * i64(PyLong(best).ob_digit[0])
                if is_max:
                    return i32(1) if vc > vb else i32(0)
                return i32(1) if vc < vb else i32(0)

        elif tp_c == FLOAT_TYPE_ADDR:
            fc: f64 = PyFloat(cand).ob_fval
            fb: f64 = PyFloat(best).ob_fval
            if is_max:
                return i32(1) if fc > fb else i32(0)
            return i32(1) if fc < fb else i32(0)

    return cpy.PyObject_RichCompareBool(cand, best, i32(PY_GT) if is_max else i32(PY_LT))


# cpy: Python/bltinmodule.c:min_max
@mir_fn
def _ll_builtin_minmax(tstate: ptr, iterable: ptr, key: ptr, is_max: bool_) -> ptr:
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    best_item: ptr = NULL
    best_key: ptr = NULL

    has_key: bool_ = key != NULL and key != NONE_ADDR
    it: ptr = cpy.PyObject_GetIter(iterable)
    if unlikely(it == NULL):
        return NULL

    while True:
        item: ptr = _ll_iter_next_fast(tstate, it, tid)
        if item == NULL:
            decref(it, tid)
            if unlikely(cpy.PyErr_Occurred() != NULL):
                if best_item != NULL:
                    decref(best_item, tid)
                    if has_key:
                        decref(best_key, tid)

                return NULL

            if unlikely(best_item == NULL):
                cpy.PyErr_SetString(
                    ptr(VALUE_ERROR_ADDR),
                    ptr(ERR_MAX_EMPTY_ADDR) if is_max else ptr(ERR_MIN_EMPTY_ADDR),
                )
                return NULL

            if has_key:
                decref(best_key, tid)
            return best_item

        cand: ptr = item
        if has_key:
            cand = _ll_call1_fast(tstate, key, tid, item)
            if unlikely(cand == NULL):
                decref(item, tid)
                decref(it, tid)
                if best_item != NULL:
                    decref(best_item, tid)
                    decref(best_key, tid)

                return NULL

        if best_item == NULL:
            best_item = item
            best_key = cand
        else:
            better: i32 = _fast_better(cand, best_key, is_max)
            if unlikely(better < i32(0)):
                decref(item, tid)
                if has_key:
                    decref(cand, tid)
                decref(best_item, tid)
                if has_key:
                    decref(best_key, tid)
                decref(it, tid)
                return NULL

            if better != i32(0):
                decref(best_item, tid)
                if has_key:
                    decref(best_key, tid)
                best_item = item
                best_key = cand
            else:
                decref(item, tid)
                if has_key:
                    decref(cand, tid)


# cpy: Objects/object.c:PyObject_IsTrue
@mir_fn
def ll_to_bool_frameless(obj: ptr) -> i32:
    """Pure non-Python truthiness check for frameless entries: returns 0, 1, or -1 (bail, no exception)."""

    t: i32 = _fast_is_true_pure(obj)
    if likely(t != i32(2)):
        return t
    tp: ptr = PyObj(obj).ob_type
    if tp in (BYTEARRAY_TYPE_ADDR, ARRAY_TYPE_ADDR):
        return i32(1) if PyVarObj(obj).ob_size != 0 else i32(0)
    nb: ptr = PyType(tp).tp_as_number
    if nb != NULL and load_ptr(nb, NB_BOOL_OFF) != NULL:
        return i32(-1)
    mp: ptr = PyType(tp).tp_as_mapping
    if mp != NULL and load_ptr(mp, MP_LENGTH_OFF) != NULL:
        return i32(-1)
    sq: ptr = PyType(tp).tp_as_sequence
    if sq != NULL and load_ptr(sq, SQ_LENGTH_OFF) != NULL:
        return i32(-1)
    return i32(1)


# cpy: Objects/abstract.c:PySequence_List
@mir_inline
def _is_frameless_pure_iterable_tp(tp: ptr) -> bool_:
    return tp in (
        UNICODE_TYPE_ADDR,
        BYTES_TYPE_ADDR,
        BYTEARRAY_TYPE_ADDR,
        RANGE_TYPE_ADDR,
        SET_TYPE_ADDR,
        FROZENSET_TYPE_ADDR,
        DICT_TYPE_ADDR,
        FROZENDICT_TYPE_ADDR,
        DICT_KEYS_TYPE_ADDR,
        DICT_VALUES_TYPE_ADDR,
        DICT_ITEMS_TYPE_ADDR,
        RANGEITER_TYPE_ADDR,
    )


# cpy: Objects/abstract.c:PySequence_List, Objects/listobject.c:_list_extend
@mir_fn
def ll_builtin_list_frameless(tstate: ptr, iterable: ptr) -> ptr:
    """Pure non-Python `list(iterable)` for frameless entries: returns owned list, ptr(1) bail, or NULL OOM."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tp: ptr = PyObj(iterable).ob_type
    if tp == LIST_TYPE_ADDR:
        l_in = PyList(iterable)
        lst_uniq: bool_ = (
            atomic_load_u8_relaxed(iterable, OB_MUTEX_OFF) == u8(0) and
            l_in.ob_ref_local == u32(1) and
            l_in.ob_tid == tid and
            l_in.ob_ref_shared == 0
        )
        if likely(lst_uniq or mutex_trylock(iterable)):
            sz: i64 = l_in.ob_size
            res_l: ptr = cpy.PyList_New(sz)
            if unlikely(res_l == NULL):
                if not lst_uniq:
                    mutex_unlock(iterable)
                return NULL
            src: ptr = l_in.ob_item
            dst: ptr = PyList(res_l).ob_item
            i: i64 = 0
            while i < sz:
                el: ptr = load_ptr(src, i * 8)
                incref(el, tid)
                store_ptr(dst, i * 8, el)
                i += 1
            if not lst_uniq:
                mutex_unlock(iterable)
            return res_l
        return cpy.PySequence_List(iterable)

    if tp == TUPLE_TYPE_ADDR:
        t_in = PyTuple(iterable)
        tsz: i64 = t_in.ob_size
        res_t: ptr = cpy.PyList_New(tsz)
        if unlikely(res_t == NULL):
            return NULL
        tdst: ptr = PyList(res_t).ob_item
        ti: i64 = 0
        while ti < tsz:
            tel: ptr = t_in.ob_item[ti]
            incref(tel, tid)
            store_ptr(tdst, ti * 8, tel)
            ti += 1
        return res_t

    if _is_frameless_pure_iterable_tp(tp):
        return cpy.PySequence_List(iterable)

    return ptr(1)


# cpy: Objects/abstract.c:PySequence_Tuple, Objects/listobject.c:PyList_AsTuple
@mir_fn
def ll_builtin_tuple_frameless(tstate: ptr, iterable: ptr) -> ptr:
    """Pure non-Python `tuple(iterable)` for frameless entries: returns owned tuple, ptr(1) bail, or NULL OOM."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tp: ptr = PyObj(iterable).ob_type
    if tp == TUPLE_TYPE_ADDR:
        incref(iterable, tid)
        return iterable

    if tp == LIST_TYPE_ADDR:
        l_in = PyList(iterable)
        tup_uniq: bool_ = (
            atomic_load_u8_relaxed(iterable, OB_MUTEX_OFF) == u8(0) and
            l_in.ob_ref_local == u32(1) and
            l_in.ob_tid == tid and
            l_in.ob_ref_shared == 0
        )
        if likely(tup_uniq or mutex_trylock(iterable)):
            sz: i64 = l_in.ob_size
            tup_l: ptr = cpy.PyTuple_New(sz)
            if unlikely(tup_l == NULL):
                if not tup_uniq:
                    mutex_unlock(iterable)
                return NULL
            src: ptr = l_in.ob_item
            track_fl: bool_ = False
            i: i64 = 0
            while i < sz:
                el: ptr = load_ptr(src, i * 8)
                incref(el, tid)
                eftp: ptr = PyObj(el).ob_type
                if (PyType(eftp).tp_flags & TPFLAGS_HAVE_GC) != 0:
                    if (
                            eftp != TUPLE_TYPE_ADDR or
                            (atomic_load_u8_relaxed(el, OB_GC_BITS_OFF) & u8(GC_BITS_TRACKED)) != u8(0)
                    ):
                        track_fl = True
                store_ptr(tup_l, TUPLE_ITEMS_OFF + i * 8, el)
                i += 1
            if not tup_uniq:
                mutex_unlock(iterable)
            if not track_fl and sz != 0:
                atomic_store_u8_relaxed(
                    tup_l,
                    OB_GC_BITS_OFF,
                    atomic_load_u8_relaxed(tup_l, OB_GC_BITS_OFF) & u8(~GC_BITS_TRACKED),
                )
            return tup_l
        return cpy.PySequence_Tuple(iterable)

    if _is_frameless_pure_iterable_tp(tp):
        return cpy.PySequence_Tuple(iterable)

    return ptr(1)


# cpy: Objects/setobject.c:PySet_New, Objects/setobject.c:PySet_Add
@mir_fn
def ll_builtin_set_frameless(tstate: ptr, iterable: ptr) -> ptr:
    """Pure non-Python `set(iterable)` for frameless entries: returns owned set, ptr(1) bail, or NULL OOM."""

    tp: ptr = PyObj(iterable).ob_type
    if tp in (
            SET_TYPE_ADDR,
            FROZENSET_TYPE_ADDR,
            UNICODE_TYPE_ADDR,
            BYTES_TYPE_ADDR,
            BYTEARRAY_TYPE_ADDR,
            RANGE_TYPE_ADDR,
    ):
        return cpy.PySet_New(iterable)

    if tp == TUPLE_TYPE_ADDR:
        t_in = PyTuple(iterable)
        tsz: i64 = t_in.ob_size
        ti: i64 = 0
        while ti < tsz:
            etp: ptr = PyObj(t_in.ob_item[ti]).ob_type
            if unlikely(
                    etp not in (
                        INT_TYPE_ADDR,
                        UNICODE_TYPE_ADDR,
                        BYTES_TYPE_ADDR,
                        FLOAT_TYPE_ADDR,
                        BOOL_TYPE_ADDR,
                        NONE_TYPE_ADDR,
                    ),
            ):
                return ptr(1)
            ti += 1
        return cpy.PySet_New(iterable)

    if tp == LIST_TYPE_ADDR:
        tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
        l_in = PyList(iterable)
        set_uniq: bool_ = (
            atomic_load_u8_relaxed(iterable, OB_MUTEX_OFF) == u8(0) and
            l_in.ob_ref_local == u32(1) and
            l_in.ob_tid == tid and
            l_in.ob_ref_shared == 0
        )
        if likely(set_uniq or mutex_trylock(iterable)):
            sz: i64 = l_in.ob_size
            src: ptr = l_in.ob_item
            i: i64 = 0
            while i < sz:
                etp_l: ptr = PyObj(load_ptr(src, i * 8)).ob_type
                if unlikely(
                        etp_l not in (
                            INT_TYPE_ADDR,
                            UNICODE_TYPE_ADDR,
                            BYTES_TYPE_ADDR,
                            FLOAT_TYPE_ADDR,
                            BOOL_TYPE_ADDR,
                            NONE_TYPE_ADDR,
                        ),
                ):
                    if not set_uniq:
                        mutex_unlock(iterable)
                    return ptr(1)
                i += 1
            res_s: ptr = cpy.PySet_New(NULL)
            if unlikely(res_s == NULL):
                if not set_uniq:
                    mutex_unlock(iterable)
                return NULL
            j: i64 = 0
            while j < sz:
                if unlikely(cpy.PySet_Add(res_s, load_ptr(src, j * 8)) < i32(0)):
                    if not set_uniq:
                        mutex_unlock(iterable)
                    decref(res_s, tid)
                    return NULL
                j += 1
            if not set_uniq:
                mutex_unlock(iterable)
            return res_s

    return ptr(1)


# cpy: Python/bltinmodule.c:builtin_next
@mir_fn
def ll_builtin_next1(tstate: ptr, it: ptr) -> ptr:
    """Fast `next(it)` driving compiled generators and builtin iterators directly without C-to-Python callbacks."""

    tp: ptr = PyObj(it).ob_type
    if tp == GEN_TYPE_ADDR:
        return rt.ll_gen_send(tstate, it, ptr(NONE_ADDR))

    if tp in (LISTITER_TYPE_ADDR, TUPLEITER_TYPE_ADDR, RANGEITER_TYPE_ADDR):
        tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
        res: ptr = _ll_iter_next_leaf(tstate, it, tid)
        if likely(res != NULL):
            return res
        if cpy.PyErr_Occurred() == NULL:
            cpy.PyErr_SetNone(ptr(STOP_ITER_ADDR))
        return NULL

    argv: ptr = stack_alloc(8)
    store_ptr(argv, 0, it)
    return cpy.PyObject_Vectorcall(ptr(BUILTIN_NEXT_ADDR), argv, u64(1), NULL)


# cpy: Python/bltinmodule.c:builtin_next, Include/cpython/pyerrors.h:PyStopIterationObject
@mir_fn
def ll_builtin_next1_val(tstate: ptr, it: ptr, out_slot: ptr) -> i32:
    """
    Zero-allocation `StopIteration` variant of `ll_builtin_next1`: returns 0 on item (`*out_slot`), 1 on
    `StopIteration` (`*out_slot` = owned `.value`, no `StopIteration` or traceback allocated), or -1 on error.
    """

    tp: ptr = PyObj(it).ob_type
    if tp == GEN_TYPE_ADDR:
        return rt.ll_gen_send_val(tstate, it, ptr(NONE_ADDR), out_slot)

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    if tp in (LISTITER_TYPE_ADDR, TUPLEITER_TYPE_ADDR, RANGEITER_TYPE_ADDR):
        res: ptr = _ll_iter_next_leaf(tstate, it, tid)
        if likely(res != NULL):
            store_ptr(out_slot, 0, res)
            return i32(0)
        if cpy.PyErr_Occurred() == NULL:
            store_ptr(out_slot, 0, ptr(NONE_ADDR))
            return i32(1)
        return i32(-1)

    argv: ptr = stack_alloc(8)
    store_ptr(argv, 0, it)
    res2: ptr = cpy.PyObject_Vectorcall(ptr(BUILTIN_NEXT_ADDR), argv, u64(1), NULL)
    if res2 != NULL:
        store_ptr(out_slot, 0, res2)
        return i32(0)

    if STOP_ITER_VALUE_OFF != 0 and cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != 0:
        exc: ptr = cpy.PyErr_GetRaisedException()
        if likely(PyObj(exc).ob_type == ptr(STOP_ITER_ADDR)):
            val: ptr = load_ptr(exc, STOP_ITER_VALUE_OFF)
            if val == NULL:
                val = ptr(NONE_ADDR)
            incref(val, tid)
            decref(exc, tid)
            store_ptr(out_slot, 0, val)
            return i32(1)
        cpy.PyErr_SetRaisedException(exc)
    return i32(-1)


# cpy: Python/bltinmodule.c:builtin_next
@mir_fn
def ll_builtin_next2(tstate: ptr, it: ptr, default: ptr) -> ptr:
    """Fast `next(it, default)` returning `default` with zero `StopIteration` allocation on exhaustion."""

    tp: ptr = PyObj(it).ob_type
    if tp == GEN_TYPE_ADDR:
        tid_g: u64 = load_u64(tstate, TSTATE_TID_OFF)
        res_g: ptr = rt.ll_gen_next_fast(tstate, it, tid_g)
        if likely(res_g != NULL):
            return res_g
        if unlikely(cpy.PyErr_Occurred() != NULL):
            return NULL
        incref(default, tid_g)
        return default

    if tp in (
            LISTITER_TYPE_ADDR,
            TUPLEITER_TYPE_ADDR,
            RANGEITER_TYPE_ADDR,
            MAP_TYPE_ADDR,
            FILTER_TYPE_ADDR,
    ):
        tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
        res: ptr = _ll_iter_next_fast(tstate, it, tid)
        if likely(res != NULL):
            return res
        if unlikely(cpy.PyErr_Occurred() != NULL):
            return NULL
        incref(default, tid)
        return default

    argv: ptr = stack_alloc(16)
    store_ptr(argv, 0, it)
    store_ptr(argv, 8, default)
    return cpy.PyObject_Vectorcall(ptr(BUILTIN_NEXT_ADDR), argv, u64(2), NULL)


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('_ll_call1_fast', _ll_call1_fast)
    reg.register('_ll_iter_next_leaf', _ll_iter_next_leaf)
    reg.register('_ll_iter_next_fast', _ll_iter_next_fast)
    reg.register('ll_for_iter_map_filter', ll_for_iter_map_filter)
    reg.register('ll_builtin_all', _ll_builtin_all_any, spec={'is_any': False})
    reg.register('ll_builtin_any', _ll_builtin_all_any, spec={'is_any': True})
    reg.register('_ll_sum_delegate', _ll_sum_delegate, fast=True)
    reg.register('_ll_sum_rest_boxed', _ll_sum_rest_boxed, fast=True)
    reg.register('ll_builtin_sum', ll_builtin_sum)
    reg.register('ll_builtin_list', ll_builtin_list)
    reg.register('ll_builtin_tuple', ll_builtin_tuple)
    reg.register('ll_builtin_set', ll_builtin_set)
    reg.register('ll_to_bool_frameless', ll_to_bool_frameless)
    reg.register('ll_builtin_list_frameless', ll_builtin_list_frameless)
    reg.register('ll_builtin_tuple_frameless', ll_builtin_tuple_frameless)
    reg.register('ll_builtin_set_frameless', ll_builtin_set_frameless)
    reg.register('ll_builtin_min', _ll_builtin_minmax, spec={'is_max': False})
    reg.register('ll_builtin_max', _ll_builtin_minmax, spec={'is_max': True})
    reg.register('ll_builtin_next1', ll_builtin_next1)
    reg.register('ll_builtin_next1_val', ll_builtin_next1_val)
    reg.register('ll_builtin_next2', ll_builtin_next2)
