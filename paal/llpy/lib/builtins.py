"""
Pure-Python MIR-compiled implementations of hot CPython builtins (`all`, `any`, `sum`, `list`, `tuple`, `set`,
`min`, `max`, `ord`, and `map`/`filter` fast stepping) that silently replace CPython's C loops so compiled code
avoids C-to-Python callbacks, drives compiled generators directly via `rt_gen_resume`, and invokes compiled 1-arg
Python callbacks (and 2-arg bound methods) through `fast_frameless_entry` with zero frame allocation.
"""
import builtins
import ctypes as ct

from ...cpy.layout import bytearray_layout
from ..compiler import StubRegistry
from ..layouts import ENTRY
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import PyBytes
from ..layouts import PyCode
from ..layouts import PyDict
from ..layouts import PyDictKeys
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
from ..layouts import PyUnicode
from ..layouts import PyVarObj
from ..types import NULL
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_ptr_relaxed
from ..types import atomic_load_u8_relaxed
from ..types import atomic_load_u64_relaxed
from ..types import atomic_store_ptr_release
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
from ..types import load_u16
from ..types import load_u32
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import ptr
from ..types import rt
from ..types import stack_alloc
from ..types import store_ptr
from ..types import store_u8
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .runtime import ll_tcs_fl_enter
from .runtime import ll_tcs_fl_exit
from .runtime import ll_tcs_get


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
RUNTIME_ERROR_ADDR: int = id(RuntimeError)
STOP_ITER_ADDR: int = id(StopIteration)
BUILTIN_SUM_ADDR: int = id(builtins.sum)
LIST_SORT_ADDR: int = id(list.sort)
EMPTY_STR_ADDR: int = id('')
EMPTY_BYTES_ADDR: int = id(b'')
STR_STRIP_ADDR: int = id(str.strip)
STR_LSTRIP_ADDR: int = id(str.lstrip)
STR_RSTRIP_ADDR: int = id(str.rstrip)
STR_LOWER_ADDR: int = id(str.lower)
STR_UPPER_ADDR: int = id(str.upper)
STR_STARTSWITH_ADDR: int = id(str.startswith)
STR_ENDSWITH_ADDR: int = id(str.endswith)
STR_FIND_ADDR: int = id(str.find)
STR_SPLIT_ADDR: int = id(str.split)
STR_ISDIGIT_ADDR: int = id(str.isdigit)
STR_ISALPHA_ADDR: int = id(str.isalpha)
STR_ISALNUM_ADDR: int = id(str.isalnum)
STR_ISSPACE_ADDR: int = id(str.isspace)
BYTES_JOIN_ADDR: int = id(bytes.join)
INT_TO_BYTES_ADDR: int = id(int.to_bytes)
_KW_KEY: tuple[str, ...] = ('key',)
_KW_REV: tuple[str, ...] = ('reverse',)
_KW_KEY_REV: tuple[str, ...] = ('key', 'reverse')
KW_KEY_ADDR: int = id(_KW_KEY)
KW_REV_ADDR: int = id(_KW_REV)
KW_KEY_REV_ADDR: int = id(_KW_KEY_REV)

ERR_MIN_EMPTY_ADDR: int = _pin_cstr(b'min() iterable argument is empty')
ERR_MAX_EMPTY_ADDR: int = _pin_cstr(b'max() iterable argument is empty')
ERR_DICT_CHANGED_ADDR: int = _pin_cstr(b'dictionary changed size during iteration')
ERR_LIST_MODIFIED_ADDR: int = _pin_cstr(b'list modified during sort')

INT_TYPE_ADDR: int = LONG['int_type_addr']
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
FLOAT_TYPE_ADDR: int = LL['float_type_addr']
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
BYTES_TYPE_ADDR: int = OBJ.bytes_type_addr
BYTEARRAY_TYPE_ADDR: int = OBJ.bytearray_type_addr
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

ASCII_OBJECT_SIZE: int = OBJ.ascii_object_size
ASCII_STRINGS_ADDR: int = OBJ.ascii_strings_addr
ASCII_STRINGS_STRIDE: int = OBJ.ascii_strings_stride
BYTES_SVAL_OFF: int = LL['bytes_sval_offset']
CS_SIZE: int = LL['critical_section_size']
PY_SSIZE_T_MAX: int = (1 << 63) - 1
UNICODE_COMPACT_SIZE: int = LL['unicode_compact_size']
UNICODE_COMPACT_BIT: int = LL['unicode_compact_bit']
UNICODE_KIND_MASK: int = LL['unicode_kind_mask']
UNICODE_KIND_1BYTE: int = LL['unicode_kind_1byte']
UNICODE_KIND_2BYTE: int = LL['unicode_kind_2byte']
UNICODE_KIND_4BYTE: int = LL['unicode_kind_4byte']
UNICODE_COMPACT_ASCII_MASK: int = OBJ.unicode_compact_ascii_mask
UNICODE_COMPACT_ASCII_VALUE: int = OBJ.unicode_compact_ascii_value

TYPE_ITERNEXT_OFF: int = ROTE['type_iternext_offset']
TUPLE_ITEMS_OFF: int = OBJ.tuple_items_offset
LIST_ITEMS_OFF: int = OBJ.list_items_offset
TSTATE_TID_OFF: int = ENTRY['tstate_tid_offset']
TSTATE_CURRENT_FRAME_OFF: int = LL['tstate_current_frame_offset']
TSTATE_EVAL_BREAKER_OFF: int = LL['tstate_eval_breaker_offset']
TSTATE_C_STACK_SOFT_LIMIT_OFF: int = ENTRY['tstate_c_stack_soft_limit_offset']
TSTATE_INTERP_OFF: int = LL['tstate_interp_offset']
INTERP_THREADS_HEAD_OFF: int = LL['interp_threads_head_offset']
ST_HEAD_ADDR: int = LL['st_head_addr']
OB_MUTEX_OFF: int = LL['ob_mutex_offset']


# cpy: none (PAAL single-threaded gate; reads PyInterpreterState.threads)
@mir_inline
def _st_fast_ts(tstate: ptr) -> bool_:
    st: ptr = atomic_load_ptr_acquire(ST_HEAD_ADDR)
    return st != NULL and atomic_load_ptr_relaxed(load_ptr(tstate, TSTATE_INTERP_OFF), INTERP_THREADS_HEAD_OFF) == st


# cpy: none (PAAL eval_breaker guard; reads PyThreadState.eval_breaker)
@mir_inline
def _breaker_clean(tstate: ptr) -> bool_:
    return (
        atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF)
        == atomic_load_u64_relaxed(ptr(CLEAN_IVERS_ADDR), 0)
    )


_BA_LAY = bytearray_layout()
BA_VALID: int = 1 if _BA_LAY.valid else 0
BA_SIZE_OFF: int = _BA_LAY.ob_size_offset
BA_START_OFF: int = _BA_LAY.ob_start_offset

DEFAULT_FUNC_VC_ADDR: int = ENTRY['function_default_vectorcall_addr']
PAAL_FUNC_VC_ADDR: int = ENTRY['function_paal_vectorcall_addr']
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

DICTKEYS_INDICES_OFF: int = LL['dictkeys_indices_offset']
DICT_KEYS_GENERAL: int = LL['dict_keys_general']
DICT_KEYS_UNICODE: int = LL['dict_keys_unicode']
DICT_KEY_ENTRY_SIZE: int = LL['dict_key_entry_size']
DICT_KEY_ENTRY_KEY_OFF: int = LL['dict_key_entry_key_offset']
DICT_KEY_ENTRY_VAL_OFF: int = LL['dict_key_entry_value_offset']
DICT_UNICODE_ENTRY_SIZE: int = LL['dict_unicode_entry_size']
DICT_UNICODE_ENTRY_KEY_OFF: int = LL['dict_unicode_entry_key_offset']
DICT_UNICODE_ENTRY_VAL_OFF: int = LL['dict_unicode_entry_value_offset']

RT_GEN_RESUME_ADDR: int = LL['rt_gen_resume_addr']
PAAL_GEN_NOT_TAKEN: int = LL['paal_gen_not_taken']

FRAMELESS_DEOPT: int = 2
FRAMELESS_RESUME: int = 4
PY_LT: int = 0
PY_GT: int = 4
F64_ABS_MASK: int = 0x7FFF_FFFF_FFFF_FFFF
F64_INF_BITS: int = 0x7FF0_0000_0000_0000


##
# Inline building blocks


# cpy: Python/bltinmodule.c:builtin_ord, Include/cpython/unicodeobject.h:PyASCIIObject
@mir_inline
def ord_fast_inline(obj: ptr) -> i64:
    """Inline `ord(c)` for 1-char compact `str` (ASCII/UCS1/UCS2/UCS4) and 1-byte `bytes`; returns -1 on miss."""

    tp: ptr = PyObj(obj).ob_type
    if likely(tp == UNICODE_TYPE_ADDR):
        u = PyUnicode(obj)
        if unlikely(u.length != 1):
            return -1
        st: u32 = u.state
        if likely((st & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE):
            return i64(load_u8(obj + ASCII_OBJECT_SIZE, 0))

        if (st & UNICODE_COMPACT_BIT) != u32(0):
            kind: u32 = st & UNICODE_KIND_MASK
            if kind == UNICODE_KIND_1BYTE:
                return i64(load_u8(obj + UNICODE_COMPACT_SIZE, 0))
            if kind == UNICODE_KIND_2BYTE:
                return i64(load_u16(obj + UNICODE_COMPACT_SIZE, 0))
            if kind == UNICODE_KIND_4BYTE:
                return i64(load_u32(obj + UNICODE_COMPACT_SIZE, 0))

        return -1

    if tp == BYTES_TYPE_ADDR:
        b = PyBytes(obj)
        if unlikely(b.ob_size != 1):
            return -1
        return i64(b.ob_sval[0])

    return -1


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


# cpy: Include/internal/pycore_dict.h:_DK_ENTRIES, Include/internal/pycore_dict.h:DK_ENTRIES
@mir_inline
def _dictkeys_entries(keys: ptr) -> ptr:
    return (keys + DICTKEYS_INDICES_OFF) + i64(u64(1) << u64(PyDictKeys(keys).dk_log2_index_bytes))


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
        if likely(vc in (DEFAULT_FUNC_VC_ADDR, PAAL_FUNC_VC_ADDR)):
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
                                    return rt.paal_hir_frameless_finish(
                                        tstate, load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF))

    elif tp == METHOD_TYPE_ADDR:
        m_func: ptr = load_ptr(func, METHOD_FUNC_OFF)
        if likely(PyObj(m_func).ob_type == FUNC_TYPE_ADDR):
            mfn = PyFunction(m_func)
            mvc: ptr = mfn.vectorcall
            if likely(mvc in (DEFAULT_FUNC_VC_ADDR, PAAL_FUNC_VC_ADDR)):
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
                                        mfl != NULL
                                        and atomic_load_ptr_acquire(mcs + CODE_STATE_FAST_DIRECT_OFF) != NULL,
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
                                        return rt.paal_hir_frameless_finish(
                                            tstate, load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF))

    elif tp == CFUNCTION_TYPE_ADDR:
        ml: ptr = load_ptr(func, CFUNCTION_ML_OFF)
        here: ptr = stack_alloc(8)
        if (
                load_i32(ml, METHODDEF_FLAGS_OFF) == i32(METH_O)
                and _breaker_clean(tstate)
                and u64(here) >= load_u64(tstate, TSTATE_C_STACK_SOFT_LIMIT_OFF)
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
        return rt.paal_gen_next_fast(tstate, it, tid)

    elif tp == LISTITER_TYPE_ADDR:
        li = PyListIter(it)
        seq: ptr = li.it_seq
        if unlikely(seq == NULL):
            return NULL

        if likely(_st_fast_ts(tstate)):
            idx: i64 = li.it_index
            l_seq = PyList(seq)
            if likely(u64(idx) < u64(l_seq.ob_size)):
                li.it_index = idx + 1
                item: ptr = load_ptr(l_seq.ob_item, idx * 8)
                incref(item, tid)
                return item

            li.it_index = -1
            return NULL

    elif tp == TUPLEITER_TYPE_ADDR:
        ti = PyTupleIter(it)
        tseq: ptr = ti.it_seq
        if unlikely(tseq == NULL):
            return NULL
        tidx: i64 = ti.it_index
        t_obj = PyTuple(tseq)
        if likely(u64(tidx) < u64(t_obj.ob_size)):
            ti.it_index = tidx + 1
            titem: ptr = t_obj.ob_item[tidx]
            incref(titem, tid)
            return titem

        return NULL

    elif tp == RANGEITER_TYPE_ADDR:
        if likely(_st_fast_ts(tstate)):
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
                    mapped == NULL
                    and cpy.PyErr_Occurred() != NULL
                    and cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != i32(0),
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
def paal_for_iter_map_filter(tstate: ptr, iter_o: ptr, tid: u64) -> ptr:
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
        if likely(_st_fast_ts(tstate)):
            i: i64 = 0
            while True:
                if unlikely(not _st_fast_ts(tstate)):
                    # Multi-threading became active mid-iteration (custom __bool__ spawned a thread): finish safely.
                    while True:
                        el_s: ptr = cpy.PyList_GetItemRef(iterable, i)
                        if el_s == NULL:
                            if cpy.PyErr_ExceptionMatches(ptr(INDEX_ERROR_ADDR)) != i32(0):
                                cpy.PyErr_Clear()
                                return i32(0) if is_any else i32(1)

                            return i32(-1)

                        i += 1
                        ts: i32 = _fast_is_true(el_s)
                        decref(el_s, tid)
                        if unlikely(ts < i32(0)):
                            return i32(-1)

                        if is_any:
                            if ts != i32(0):
                                return i32(1)
                        else:
                            if ts == i32(0):
                                return i32(0)

                sz: i64 = PyList(iterable).ob_size
                if i >= sz:
                    return i32(0) if is_any else i32(1)
                item: ptr = load_ptr(PyList(iterable).ob_item, i * 8)
                i += 1
                t_pure: i32 = _fast_is_true_pure(item)
                if likely(t_pure != i32(2)):
                    if is_any:
                        if t_pure != i32(0):
                            return i32(1)
                    else:
                        if t_pure == i32(0):
                            return i32(0)
                else:
                    incref(item, tid)
                    t_c: i32 = cpy.PyObject_IsTrue(item)
                    decref(item, tid)
                    if unlikely(t_c < i32(0)):
                        return i32(-1)

                    if is_any:
                        if t_c != i32(0):
                            return i32(1)
                    else:
                        if t_c == i32(0):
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
        out_slot: ptr = stack_alloc(8)
        while True:
            how: i32 = call_ptr(
                ptr(RT_GEN_RESUME_ADDR),
                i32,
                (ptr, tstate),
                (ptr, iterable),
                (ptr, NULL),
                (ptr, out_slot),
            )
            if how == i32(0):
                gitem: ptr = load_ptr(out_slot, 0)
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

            elif how == i32(1):
                decref(load_ptr(out_slot, 0), tid)
                return i32(0) if is_any else i32(1)

            elif how == i32(PAAL_GEN_NOT_TAKEN):
                break

            else:
                return i32(-1)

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


# cpy: Include/internal/pycore_long.h:_PyLong_IsCompact, Include/internal/pycore_long.h:_PyLong_CompactValue
@mir_inline
def _unbox_compact_int(obj: ptr, out_ok: ptr) -> i64:
    """If `obj` is an exact 1-digit `int`, writes 1 to `*out_ok` and returns its i64 value; else writes 0."""

    if likely(PyObj(obj).ob_type == INT_TYPE_ADDR):
        tag: u64 = PyLong(obj).lv_tag
        if likely(tag < u64(BOTH_COMPACT_LIMIT)):
            store_ptr(out_ok, 0, ptr(1))
            digit: i64 = i64(PyLong(obj).ob_digit[0])
            sign: i64 = 1 - i64(tag & u64(SIGN_MASK))
            return sign * digit

    store_ptr(out_ok, 0, NULL)
    return 0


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
def paal_builtin_sum(tstate: ptr, iterable: ptr, start: ptr) -> ptr:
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
        if likely(_st_fast_ts(tstate)):
            l_obj = PyList(iterable)
            sz: i64 = l_obj.ob_size
            items: ptr = l_obj.ob_item
            i: i64 = 0
            while i < sz:
                el: ptr = load_ptr(items, i * 8)
                v: i64 = _unbox_compact_int(el, ok_slot)
                if unlikely(load_ptr(ok_slot, 0) == NULL):
                    return _ll_sum_delegate(iterable, start)
                nxt_acc: i64 = acc + v
                if unlikely(((nxt_acc << 4) >> 4) != nxt_acc):
                    return _ll_sum_delegate(iterable, start)
                acc = nxt_acc
                i += 1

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
        gitem: ptr = rt.paal_gen_sum_int(tstate, iterable, acc, tid, acc_slot, st_slot)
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
def paal_builtin_list(tstate: ptr, iterable: ptr) -> ptr:
    """Fast `list(iterable)` driving compiled generators, `map`, `filter`, `list`, and `tuple` without C callbacks."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tp: ptr = PyObj(iterable).ob_type
    if tp == LIST_TYPE_ADDR:
        if likely(_st_fast_ts(tstate)):
            l_in = PyList(iterable)
            sz: i64 = l_in.ob_size
            res_l: ptr = cpy.PyList_New(sz)
            if unlikely(res_l == NULL):
                return NULL
            src: ptr = l_in.ob_item
            dst: ptr = PyList(res_l).ob_item
            i: i64 = 0
            while i < sz:
                el: ptr = load_ptr(src, i * 8)
                incref(el, tid)
                store_ptr(dst, i * 8, el)
                i += 1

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

    elif tp in (GEN_TYPE_ADDR, MAP_TYPE_ADDR, FILTER_TYPE_ADDR):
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


# cpy: Objects/abstract.c:PySequence_Tuple, Objects/listobject.c:PyList_AsTuple
@mir_fn
def paal_builtin_tuple(tstate: ptr, iterable: ptr) -> ptr:
    """Fast `tuple(iterable)` with zero-list stack buffer for <=16-item generators (`nqueens`) and fast map/filter."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tp: ptr = PyObj(iterable).ob_type
    if tp == TUPLE_TYPE_ADDR:
        incref(iterable, tid)
        return iterable

    if tp == LIST_TYPE_ADDR:
        if likely(_st_fast_ts(tstate)):
            l_in = PyList(iterable)
            sz: i64 = l_in.ob_size
            tup_l: ptr = cpy.PyTuple_New(sz)
            if unlikely(tup_l == NULL):
                return NULL
            src: ptr = l_in.ob_item
            i: i64 = 0
            while i < sz:
                el: ptr = load_ptr(src, i * 8)
                incref(el, tid)
                store_ptr(tup_l, TUPLE_ITEMS_OFF + i * 8, el)
                i += 1

            return tup_l

    elif tp in (GEN_TYPE_ADDR, MAP_TYPE_ADDR, FILTER_TYPE_ADDR):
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
                while j < n:
                    store_ptr(tup_s, TUPLE_ITEMS_OFF + j * 8, load_ptr(buf, j * 8))
                    j += 1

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
                return tup_b

            if unlikely(_fast_list_append_steal(lst, item2, tid) < i32(0)):
                decref(lst, tid)
                return NULL

    return cpy.PySequence_Tuple(iterable)


# cpy: Objects/setobject.c:PySet_New, Objects/setobject.c:PySet_Add
@mir_fn
def paal_builtin_set(tstate: ptr, iterable: ptr) -> ptr:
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


# cpy: Python/bltinmodule.c:min_max, Objects/dictobject.c:dictiter_iternextkey_lock_held
@mir_fn
def _ll_builtin_minmax(tstate: ptr, iterable: ptr, key: ptr, is_max: bool_) -> ptr:
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tp: ptr = PyObj(iterable).ob_type
    best_item: ptr = NULL
    best_key: ptr = NULL

    if tp == DICT_TYPE_ADDR and key != NULL and key != NONE_ADDR:
        d = PyDict(iterable)
        if likely(
                d.ob_tid == tid
                and d.ma_values == NULL
                and atomic_load_u8_relaxed(iterable, OB_MUTEX_OFF) == u8(0)
                and _st_fast_ts(tstate),
        ):
            dk: ptr = d.ma_keys
            kind: u8 = PyDictKeys(dk).dk_kind
            if likely(kind == u8(DICT_KEYS_GENERAL) or kind == u8(DICT_KEYS_UNICODE)):
                used0: i64 = d.ma_used
                if used0 == 0:
                    cpy.PyErr_SetString(
                        ptr(VALUE_ERROR_ADDR),
                        ptr(ERR_MAX_EMPTY_ADDR) if is_max else ptr(ERR_MIN_EMPTY_ADDR),
                    )
                    return NULL

                nentries: i64 = PyDictKeys(dk).dk_nentries
                entries: ptr = _dictkeys_entries(dk)
                stride: i64 = DICT_KEY_ENTRY_SIZE if kind == u8(DICT_KEYS_GENERAL) else DICT_UNICODE_ENTRY_SIZE
                koff: i64 = DICT_KEY_ENTRY_KEY_OFF if kind == u8(DICT_KEYS_GENERAL) else DICT_UNICODE_ENTRY_KEY_OFF
                voff: i64 = DICT_KEY_ENTRY_VAL_OFF if kind == u8(DICT_KEYS_GENERAL) else DICT_UNICODE_ENTRY_VAL_OFF
                di: i64 = 0
                while di < nentries:
                    if unlikely(d.ma_keys != dk or d.ma_used != used0 or PyDictKeys(dk).dk_nentries != nentries):
                        if best_item != NULL:
                            decref(best_item, tid)
                            decref(best_key, tid)

                        cpy.PyErr_SetString(ptr(RUNTIME_ERROR_ADDR), ptr(ERR_DICT_CHANGED_ADDR))
                        return NULL

                    ep: ptr = entries + di * stride
                    di += 1
                    dk_k: ptr = load_ptr(ep, koff)
                    if dk_k == NULL:
                        continue
                    dk_v: ptr = load_ptr(ep, voff)
                    if dk_v == NULL:
                        continue
                    incref(dk_k, tid)
                    cand_k: ptr = _ll_call1_fast(tstate, key, tid, dk_k)
                    if unlikely(cand_k == NULL):
                        decref(dk_k, tid)
                        if best_item != NULL:
                            decref(best_item, tid)
                            decref(best_key, tid)

                        return NULL

                    if best_item == NULL:
                        best_item = dk_k
                        best_key = cand_k
                    else:
                        better_d: i32 = _fast_better(cand_k, best_key, is_max)
                        if unlikely(better_d < i32(0)):
                            decref(dk_k, tid)
                            decref(cand_k, tid)
                            decref(best_item, tid)
                            decref(best_key, tid)
                            return NULL

                        if better_d != i32(0):
                            decref(best_item, tid)
                            decref(best_key, tid)
                            best_item = dk_k
                            best_key = cand_k
                        else:
                            decref(dk_k, tid)
                            decref(cand_k, tid)

                if unlikely(d.ma_keys != dk or d.ma_used != used0 or PyDictKeys(dk).dk_nentries != nentries):
                    if best_item != NULL:
                        decref(best_item, tid)
                        decref(best_key, tid)

                    cpy.PyErr_SetString(ptr(RUNTIME_ERROR_ADDR), ptr(ERR_DICT_CHANGED_ADDR))
                    return NULL

                if best_item != NULL:
                    decref(best_key, tid)
                    return best_item

                cpy.PyErr_SetString(
                    ptr(VALUE_ERROR_ADDR),
                    ptr(ERR_MAX_EMPTY_ADDR) if is_max else ptr(ERR_MIN_EMPTY_ADDR),
                )
                return NULL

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


##
# `list.sort(*, key=None, reverse=False)` and `sorted(iterable, *, key=None, reverse=False)`


# cpy: Objects/listobject.c:unsafe_long_compare, Objects/listobject.c:unsafe_float_compare
@mir_inline
def _fast_cmp_scalar_3way(a: ptr, b: ptr) -> i32:
    """
    Fast 3-way compare for compact `int`, `bool`, and `float` elements inside sort keys.
    Returns: 0 (a < b), 1 (a == b), 2 (a > b), or 3 (fallback to PyObject_RichCompareBool).
    """

    ta: ptr = PyObj(a).ob_type
    tb: ptr = PyObj(b).ob_type
    if ta == tb:
        if ta == INT_TYPE_ADDR:
            la: u64 = PyLong(a).lv_tag
            lb: u64 = PyLong(b).lv_tag
            if likely(la < u64(BOTH_COMPACT_LIMIT) and lb < u64(BOTH_COMPACT_LIMIT)):
                va: i64 = (1 - i64(la & u64(SIGN_MASK))) * i64(PyLong(a).ob_digit[0])
                vb: i64 = (1 - i64(lb & u64(SIGN_MASK))) * i64(PyLong(b).ob_digit[0])
                if va < vb:
                    return i32(0)
                if va > vb:
                    return i32(2)
                return i32(1)

        elif ta == BOOL_TYPE_ADDR:
            if a == b:
                return i32(1)
            return i32(0) if a == FALSE_ADDR else i32(2)

        elif ta == FLOAT_TYPE_ADDR:
            fa: f64 = PyFloat(a).ob_fval
            fb: f64 = PyFloat(b).ob_fval
            if fa < fb:
                return i32(0)
            if fa > fb:
                return i32(2)
            if fa == fb:
                return i32(1)

    return i32(3)


# cpy: Objects/listobject.c:unsafe_tuple_compare, Objects/object.c:PyObject_RichCompareBool
@mir_inline
def _fast_lt(a: ptr, b: ptr) -> i32:
    """Fast `a < b` for sort keys: compact `int`, `bool`, `float`, and 2/3-tuples of scalars; else RichCompareBool."""

    if a == b:
        ta0: ptr = PyObj(a).ob_type
        if ta0 in (INT_TYPE_ADDR, BOOL_TYPE_ADDR):
            return i32(0)

    c0: i32 = _fast_cmp_scalar_3way(a, b)
    if likely(c0 != i32(3)):
        return i32(1) if c0 == i32(0) else i32(0)
    ta: ptr = PyObj(a).ob_type
    if ta == TUPLE_TYPE_ADDR and PyObj(b).ob_type == TUPLE_TYPE_ADDR:
        na: i64 = PyTuple(a).ob_size
        if na == PyTuple(b).ob_size and na in (2, 3):
            e0: i32 = _fast_cmp_scalar_3way(PyTuple(a).ob_item[0], PyTuple(b).ob_item[0])
            if e0 == i32(0):
                return i32(1)
            if e0 == i32(2):
                return i32(0)

            if e0 == i32(1):
                e1: i32 = _fast_cmp_scalar_3way(PyTuple(a).ob_item[1], PyTuple(b).ob_item[1])
                if e1 == i32(0):
                    return i32(1)
                if e1 == i32(2):
                    return i32(0)

                if e1 == i32(1):
                    if na == 2:
                        return i32(0)
                    e2: i32 = _fast_cmp_scalar_3way(PyTuple(a).ob_item[2], PyTuple(b).ob_item[2])
                    if e2 != i32(3):
                        return i32(1) if e2 == i32(0) else i32(0)

    return cpy.PyObject_RichCompareBool(a, b, i32(PY_LT))


# cpy: Objects/listobject.c:list_sort_impl
@mir_fn
def _ll_list_sort_delegate(lst: ptr, key: ptr, reverse: ptr) -> i32:
    argv: ptr = stack_alloc(24)
    store_ptr(argv, 0, lst)
    res: ptr = NULL
    if key != NULL and reverse != NULL:
        store_ptr(argv, 8, key)
        store_ptr(argv, 16, reverse)
        res = cpy.PyObject_Vectorcall(ptr(LIST_SORT_ADDR), argv, u64(1), ptr(KW_KEY_REV_ADDR))

    elif key != NULL:
        store_ptr(argv, 8, key)
        res = cpy.PyObject_Vectorcall(ptr(LIST_SORT_ADDR), argv, u64(1), ptr(KW_KEY_ADDR))

    elif reverse != NULL:
        store_ptr(argv, 8, reverse)
        res = cpy.PyObject_Vectorcall(ptr(LIST_SORT_ADDR), argv, u64(1), ptr(KW_REV_ADDR))

    else:
        res = cpy.PyObject_Vectorcall(ptr(LIST_SORT_ADDR), argv, u64(1), NULL)

    if unlikely(res == NULL):
        return i32(-1)
    return i32(0)


# cpy: Objects/listobject.c:binarysort
@mir_fn
def _ll_sort_insertion_range(keys: ptr, items: ptr, lo: i64, hi: i64, has_keys: bool_) -> i32:
    """Stable ascending insertion sort on `[lo, hi)` of `items` (and parallel `keys` if `has_keys`)."""

    i: i64 = lo + 1
    while i < hi:
        ki: ptr = load_ptr(keys, i * 8) if has_keys else load_ptr(items, i * 8)
        vi: ptr = load_ptr(items, i * 8)
        prev_k: ptr = load_ptr(keys, (i - 1) * 8) if has_keys else load_ptr(items, (i - 1) * 8)
        lt0: i32 = _fast_lt(ki, prev_k)
        if unlikely(lt0 < i32(0)):
            return i32(-1)

        if lt0 != i32(0):
            j: i64 = i - 1
            store_ptr(items, (j + 1) * 8, load_ptr(items, j * 8))
            if has_keys:
                store_ptr(keys, (j + 1) * 8, prev_k)
            j -= 1
            while j >= lo:
                kj: ptr = load_ptr(keys, j * 8) if has_keys else load_ptr(items, j * 8)
                ltj: i32 = _fast_lt(ki, kj)
                if unlikely(ltj < i32(0)):
                    store_ptr(items, (j + 1) * 8, vi)
                    if has_keys:
                        store_ptr(keys, (j + 1) * 8, ki)
                    return i32(-1)

                if ltj == i32(0):
                    break
                store_ptr(items, (j + 1) * 8, load_ptr(items, j * 8))
                if has_keys:
                    store_ptr(keys, (j + 1) * 8, kj)
                j -= 1

            store_ptr(items, (j + 1) * 8, vi)
            if has_keys:
                store_ptr(keys, (j + 1) * 8, ki)

        i += 1

    return i32(0)


# cpy: Objects/listobject.c:list_sort_impl, Objects/listobject.c:merge_at
@mir_fn
def _ll_sort_merge_runs(keys: ptr, items: ptr, tmp_keys: ptr, tmp_items: ptr, n: i64, has_keys: bool_) -> i32:
    """Stable O(n log n) bottom-up merge sort (O(n) on already-sorted input) over `items` (and `keys`)."""

    run: i64 = 16
    pos: i64 = 0
    while pos < n:
        end: i64 = pos + run
        if end > n:
            end = n
        if unlikely(_ll_sort_insertion_range(keys, items, pos, end, has_keys) < i32(0)):
            return i32(-1)
        pos = end

    width: i64 = run
    while width < n:
        left: i64 = 0
        while left < n:
            mid: i64 = left + width
            if mid >= n:
                break
            right: i64 = mid + width
            if right > n:
                right = n
            # Already-ordered run boundary check (O(n) best case on sorted/nearly-sorted input).
            k_mid: ptr = load_ptr(keys, mid * 8) if has_keys else load_ptr(items, mid * 8)
            k_prev: ptr = load_ptr(keys, (mid - 1) * 8) if has_keys else load_ptr(items, (mid - 1) * 8)
            need: i32 = _fast_lt(k_mid, k_prev)
            if unlikely(need < i32(0)):
                return i32(-1)

            if need != i32(0):
                a: i64 = left
                b_i: i64 = mid
                out: i64 = left
                while a < mid and b_i < right:
                    ka: ptr = load_ptr(keys, a * 8) if has_keys else load_ptr(items, a * 8)
                    kb: ptr = load_ptr(keys, b_i * 8) if has_keys else load_ptr(items, b_i * 8)
                    # Strict `<` preserves stability: equal keys take from the left run first.
                    r_lt_l: i32 = _fast_lt(kb, ka)
                    if unlikely(r_lt_l < i32(0)):
                        # Copy remaining elements cleanly back before propagating exception.
                        while a < mid:
                            store_ptr(tmp_items, out * 8, load_ptr(items, a * 8))
                            if has_keys:
                                store_ptr(tmp_keys, out * 8, load_ptr(keys, a * 8))
                            a += 1
                            out += 1

                        while b_i < right:
                            store_ptr(tmp_items, out * 8, load_ptr(items, b_i * 8))
                            if has_keys:
                                store_ptr(tmp_keys, out * 8, load_ptr(keys, b_i * 8))
                            b_i += 1
                            out += 1

                        cpy.memcpy(items + left * 8, tmp_items + left * 8, u64((right - left) * 8))
                        if has_keys:
                            cpy.memcpy(keys + left * 8, tmp_keys + left * 8, u64((right - left) * 8))
                        return i32(-1)

                    if r_lt_l != i32(0):
                        store_ptr(tmp_items, out * 8, load_ptr(items, b_i * 8))
                        if has_keys:
                            store_ptr(tmp_keys, out * 8, kb)
                        b_i += 1
                    else:
                        store_ptr(tmp_items, out * 8, load_ptr(items, a * 8))
                        if has_keys:
                            store_ptr(tmp_keys, out * 8, ka)
                        a += 1

                    out += 1

                while a < mid:
                    store_ptr(tmp_items, out * 8, load_ptr(items, a * 8))
                    if has_keys:
                        store_ptr(tmp_keys, out * 8, load_ptr(keys, a * 8))
                    a += 1
                    out += 1

                while b_i < right:
                    store_ptr(tmp_items, out * 8, load_ptr(items, b_i * 8))
                    if has_keys:
                        store_ptr(tmp_keys, out * 8, load_ptr(keys, b_i * 8))
                    b_i += 1
                    out += 1

                cpy.memcpy(items + left * 8, tmp_items + left * 8, u64((right - left) * 8))
                if has_keys:
                    cpy.memcpy(keys + left * 8, tmp_keys + left * 8, u64((right - left) * 8))

            left = right

        width += width

    return i32(0)


# cpy: Objects/listobject.c:reverse_slice
@mir_inline
def _reverse_ptrs(arr: ptr, n: i64) -> None:
    lo: i64 = 0
    hi: i64 = n - 1
    while lo < hi:
        a: ptr = load_ptr(arr, lo * 8)
        b_v: ptr = load_ptr(arr, hi * 8)
        store_ptr(arr, lo * 8, b_v)
        store_ptr(arr, hi * 8, a)
        lo += 1
        hi -= 1


# cpy: Objects/listobject.c:list_sort_impl
@mir_fn
def paal_builtin_list_sort(tstate: ptr, lst: ptr, key: ptr, reverse: ptr) -> i32:
    """
    Pure-Python `paal/llpy` `list.sort(*, key=None, reverse=False)`: evaluates `key` via `_ll_call1_fast`
    (`fast_frameless_entry`, zero frame push / zero C callbacks) and compares compact int/bool/float/tuple keys inline.
    """

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    if unlikely(PyObj(lst).ob_type != LIST_TYPE_ADDR):
        return _ll_list_sort_delegate(lst, key, reverse)
    l_obj = PyList(lst)
    if unlikely(
            l_obj.ob_tid != tid
            or atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) != u8(0)
            or not _st_fast_ts(tstate),
    ):
        return _ll_list_sort_delegate(lst, key, reverse)

    # Hold a critical section on `lst` (suspends across Python key/comparison callbacks, matching CPython).
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, lst)

    rev_flag: i32 = i32(0)
    if reverse != NULL:
        rev_flag = _fast_is_true(reverse)
        if unlikely(rev_flag < i32(0)):
            cpy.PyCriticalSection_End(cs)
            return i32(-1)

    n: i64 = l_obj.ob_size
    if n == 0:
        cpy.PyCriticalSection_End(cs)
        return i32(0)

    has_key: bool_ = key != NULL and key != NONE_ADDR
    if not has_key and n > 32:
        # For large key-less sorts, only stay in paal/llpy if all elements are homogeneous compact int or float;
        # otherwise let CPython's Timsort handle strings/objects/custom comparators.
        items_chk: ptr = l_obj.ob_item
        tp0: ptr = PyObj(load_ptr(items_chk, 0)).ob_type
        if tp0 not in (INT_TYPE_ADDR, FLOAT_TYPE_ADDR):
            cpy.PyCriticalSection_End(cs)
            return _ll_list_sort_delegate(lst, key, reverse)
        ci: i64 = 0
        while ci < n:
            el_c: ptr = load_ptr(items_chk, ci * 8)
            if PyObj(el_c).ob_type != tp0:
                cpy.PyCriticalSection_End(cs)
                return _ll_list_sort_delegate(lst, key, reverse)
            if tp0 == INT_TYPE_ADDR and PyLong(el_c).lv_tag >= u64(BOTH_COMPACT_LIMIT):
                cpy.PyCriticalSection_End(cs)
                return _ll_list_sort_delegate(lst, key, reverse)
            ci += 1

    # Steal list buffer during key computation and sort (identical to CPython `list_sort_impl`, `allocated = -1`).
    saved_items: ptr = l_obj.ob_item
    saved_alloc: i64 = l_obj.allocated
    atomic_store_ptr_release(lst + LIST_ITEMS_OFF, NULL)
    l_obj.ob_size = 0
    l_obj.allocated = -1

    stack_keys: ptr = stack_alloc(256)  # 32 pointers (zero malloc for n <= 32!)
    heap_buf: ptr = NULL
    keys: ptr = NULL
    tmp_keys: ptr = NULL
    tmp_items: ptr = NULL
    computed: i64 = 0
    err: i32 = i32(0)

    if has_key:
        if n <= 32:
            keys = stack_keys
        else:
            heap_buf = cpy.PyMem_Malloc(u64(n * 24))
            if unlikely(heap_buf == NULL):
                cpy.PyErr_NoMemory()
                err = i32(-1)
            else:
                keys = heap_buf
                tmp_keys = heap_buf + n * 8
                tmp_items = heap_buf + n * 16

        if likely(err == i32(0)):
            while computed < n:
                kv: ptr = _ll_call1_fast(tstate, key, tid, load_ptr(saved_items, computed * 8))
                if unlikely(kv == NULL):
                    err = i32(-1)
                    break

                store_ptr(keys, computed * 8, kv)
                computed += 1

    elif n > 32:
        heap_buf = cpy.PyMem_Malloc(u64(n * 8))
        if unlikely(heap_buf == NULL):
            cpy.PyErr_NoMemory()
            err = i32(-1)
        else:
            tmp_items = heap_buf

    if likely(err == i32(0) and n > 1):
        if rev_flag != i32(0):
            _reverse_ptrs(saved_items, n)
            if has_key:
                _reverse_ptrs(keys, n)

        if n <= 32:
            err = _ll_sort_insertion_range(keys, saved_items, 0, n, has_key)
        else:
            err = _ll_sort_merge_runs(keys, saved_items, tmp_keys, tmp_items, n, has_key)

        if rev_flag != i32(0):
            _reverse_ptrs(saved_items, n)

    if has_key:
        di: i64 = 0
        while di < computed:
            decref(load_ptr(keys, di * 8), tid)
            di += 1

    if heap_buf != NULL:
        cpy.PyMem_Free(heap_buf)

    if unlikely(l_obj.allocated != -1):
        # Move any mutated items into a temporary list first so `lst` already holds `saved_items` before
        # element finalizers run (matching CPython `list_sort_impl`) and `_PyListArray` frees via QSBR.
        mut_items: ptr = l_obj.ob_item
        mut_sz: i64 = l_obj.ob_size
        mut_alloc: i64 = l_obj.allocated
        atomic_store_ptr_release(lst + LIST_ITEMS_OFF, saved_items)
        l_obj.ob_size = n
        l_obj.allocated = saved_alloc
        if mut_items != NULL:
            tmp_l: ptr = cpy.PyList_New(0)
            if tmp_l != NULL:
                tl = PyList(tmp_l)
                atomic_store_ptr_release(tmp_l + LIST_ITEMS_OFF, mut_items)
                tl.ob_size = mut_sz
                tl.allocated = mut_alloc
                cpy.Py_DecRef(tmp_l)
        if cpy.PyErr_Occurred() == NULL:
            cpy.PyErr_SetString(ptr(VALUE_ERROR_ADDR), ptr(ERR_LIST_MODIFIED_ADDR))
        cpy.PyCriticalSection_End(cs)
        return i32(-1)

    atomic_store_ptr_release(lst + LIST_ITEMS_OFF, saved_items)
    l_obj.ob_size = n
    l_obj.allocated = saved_alloc
    cpy.PyCriticalSection_End(cs)
    return err


# cpy: Python/bltinmodule.c:builtin_sorted
@mir_fn
def paal_builtin_sorted(tstate: ptr, iterable: ptr, key: ptr, reverse: ptr) -> ptr:
    """Fast `sorted(iterable, *, key=None, reverse=False)` built on `paal_builtin_list` + `paal_builtin_list_sort`."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    res: ptr = paal_builtin_list(tstate, iterable)
    if unlikely(res == NULL):
        return NULL

    if unlikely(paal_builtin_list_sort(tstate, res, key, reverse) < i32(0)):
        decref(res, tid)
        return NULL

    return res


# cpy: none (inline short-buffer byte copy helper)
@mir_inline
def _copy_ascii_bytes(dst: ptr, src: ptr, n: i64) -> None:
    if likely(n <= 16):
        j: i64 = 0
        while j < n:
            store_u8(dst, j, load_u8(src, j))
            j += 1
    else:
        cpy.memcpy(dst, src, u64(n))


# cpy: Objects/unicodeobject.c:_Py_ascii_whitespace
@mir_inline
def _is_ascii_space(c: u8) -> bool_:
    if c == u8(32):
        return True
    if likely(c > u8(32)):
        return False
    return (c >= u8(9) and c <= u8(13)) or c >= u8(28)


# cpy: Objects/unicodeobject.c:do_strip, Objects/unicodeobject.c:unicode_strip_impl
@mir_fn
def _ll_str_strip0(s: ptr, do_left: bool_, do_right: bool_) -> ptr:
    u = PyUnicode(s)
    if likely((u.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
        n: i64 = u.length
        data: ptr = s + ASCII_OBJECT_SIZE
        lo: i64 = 0
        hi: i64 = n
        if do_left:
            while lo < hi and _is_ascii_space(load_u8(data, lo)):
                lo += 1

        if do_right:
            while hi > lo and _is_ascii_space(load_u8(data, hi - 1)):
                hi -= 1

        if lo == 0 and hi == n:
            cpy.Py_IncRef(s)
            return s

        if lo >= hi:
            return ptr(EMPTY_STR_ADDR)

        nlen: i64 = hi - lo
        if nlen == 1:
            return ptr(ASCII_STRINGS_ADDR) + i64(load_u8(data, lo)) * ASCII_STRINGS_STRIDE

        out: ptr = cpy.PyUnicode_New(nlen, i32(127))
        if unlikely(out == NULL):
            return NULL
        _copy_ascii_bytes(out + ASCII_OBJECT_SIZE, data + lo, nlen)
        return out

    return cpy.PyObject_CallOneArg(
        ptr(STR_STRIP_ADDR if (do_left and do_right) else (STR_LSTRIP_ADDR if do_left else STR_RSTRIP_ADDR)),
        s,
    )


# cpy: Objects/unicodeobject.c:ascii_upper_or_lower, Objects/unicodeobject.c:unicode_lower_impl
@mir_fn
def _ll_str_case(s: ptr, to_upper: bool_) -> ptr:
    u = PyUnicode(s)
    if likely((u.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
        n: i64 = u.length
        data: ptr = s + ASCII_OBJECT_SIZE
        lo_ch: u8 = u8(97 if to_upper else 65)
        hi_ch: u8 = u8(122 if to_upper else 90)
        first: i64 = 0
        while first < n:
            ch: u8 = load_u8(data, first)
            if ch >= lo_ch and ch <= hi_ch:
                break
            first += 1

        if first == n:
            cpy.Py_IncRef(s)
            return s

        if n == 1:
            c1: u8 = load_u8(data, 0) ^ u8(32)
            return ptr(ASCII_STRINGS_ADDR) + i64(c1) * ASCII_STRINGS_STRIDE

        out: ptr = cpy.PyUnicode_New(n, i32(127))
        if unlikely(out == NULL):
            return NULL
        dst: ptr = out + ASCII_OBJECT_SIZE
        if first > 0:
            _copy_ascii_bytes(dst, data, first)
        i: i64 = first
        while i < n:
            c: u8 = load_u8(data, i)
            if c >= lo_ch and c <= hi_ch:
                c = c ^ u8(32)
            store_u8(dst, i, c)
            i += 1

        return out

    return cpy.PyObject_CallOneArg(ptr(STR_UPPER_ADDR if to_upper else STR_LOWER_ADDR), s)


# cpy: Objects/unicodeobject.c:tailmatch, Objects/unicodeobject.c:unicode_startswith_impl
@mir_fn
def _ll_str_affix1(s: ptr, sub: ptr, is_end: bool_) -> ptr:
    if likely(PyObj(sub).ob_type == UNICODE_TYPE_ADDR):
        us = PyUnicode(s)
        up = PyUnicode(sub)
        if likely(
                (us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                (up.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
        ):
            slen: i64 = us.length
            plen: i64 = up.length
            if plen > slen:
                return ptr(FALSE_ADDR)
            src: ptr = (s + ASCII_OBJECT_SIZE + (slen - plen)) if is_end else (s + ASCII_OBJECT_SIZE)
            pat: ptr = sub + ASCII_OBJECT_SIZE
            i: i64 = 0
            while i < plen:
                if load_u8(src, i) != load_u8(pat, i):
                    return ptr(FALSE_ADDR)
                i += 1

            return ptr(TRUE_ADDR)

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, s)
    store_ptr(args, 8, sub)
    return cpy.PyObject_Vectorcall(
        ptr(STR_ENDSWITH_ADDR if is_end else STR_STARTSWITH_ADDR),
        args,
        u64(2),
        NULL,
    )


# cpy: Objects/unicodeobject.c:PyUnicode_Join, Objects/unicodeobject.c:_PyUnicode_JoinArray
@mir_fn
def paal_str_join(sep: ptr, seq: ptr) -> ptr:
    us = PyUnicode(sep)
    if likely((us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
        tp: ptr = PyObj(seq).ob_type
        is_list: bool_ = tp == LIST_TYPE_ADDR
        if likely(is_list or tp == TUPLE_TYPE_ADDR):
            cs: ptr = stack_alloc(CS_SIZE)
            if is_list:
                cpy.PyCriticalSection_Begin(cs, seq)

            cnt: i64 = PyVarObj(seq).ob_size
            if cnt == 0:
                if is_list:
                    cpy.PyCriticalSection_End(cs)
                return ptr(EMPTY_STR_ADDR)

            items: ptr = PyList(seq).ob_item if is_list else (seq + TUPLE_ITEMS_OFF)
            if cnt == 1:
                it0: ptr = load_ptr(items, 0)
                if likely(PyObj(it0).ob_type == UNICODE_TYPE_ADDR):
                    cpy.Py_IncRef(it0)
                    if is_list:
                        cpy.PyCriticalSection_End(cs)
                    return it0

                if is_list:
                    cpy.PyCriticalSection_End(cs)
                return cpy.PyUnicode_Join(sep, seq)

            sep_len: i64 = us.length
            total: i64 = 0
            ok: i32 = 1
            i: i64 = 0
            while i < cnt:
                it: ptr = load_ptr(items, i * 8)
                if unlikely(PyObj(it).ob_type != UNICODE_TYPE_ADDR):
                    ok = 0
                    break
                ui = PyUnicode(it)
                if unlikely((ui.state & u32(UNICODE_COMPACT_ASCII_MASK)) != u32(UNICODE_COMPACT_ASCII_VALUE)):
                    ok = 0
                    break
                ilen: i64 = ui.length
                if unlikely(ilen > PY_SSIZE_T_MAX - total):
                    ok = 0
                    break
                total += ilen
                i += 1

            if likely(ok != 0):
                if likely(sep_len == 0 or (cnt - 1) <= (PY_SSIZE_T_MAX - total) // sep_len):
                    total_out: i64 = total + (sep_len * (cnt - 1) if sep_len > 0 else 0)
                    if total_out == 0:
                        if is_list:
                            cpy.PyCriticalSection_End(cs)
                        return ptr(EMPTY_STR_ADDR)

                    out: ptr = cpy.PyUnicode_New(total_out, i32(127))
                    if unlikely(out == NULL):
                        if is_list:
                            cpy.PyCriticalSection_End(cs)
                        return NULL

                    dst: ptr = out + ASCII_OBJECT_SIZE
                    sep_data: ptr = sep + ASCII_OBJECT_SIZE
                    i = 0
                    while i < cnt:
                        if i > 0 and sep_len > 0:
                            _copy_ascii_bytes(dst, sep_data, sep_len)
                            dst += sep_len
                        it2: ptr = load_ptr(items, i * 8)
                        ilen2: i64 = PyUnicode(it2).length
                        if ilen2 > 0:
                            _copy_ascii_bytes(dst, it2 + ASCII_OBJECT_SIZE, ilen2)
                            dst += ilen2
                        i += 1

                    if is_list:
                        cpy.PyCriticalSection_End(cs)
                    return out

            if is_list:
                cpy.PyCriticalSection_End(cs)

    return cpy.PyUnicode_Join(sep, seq)


# cpy: Objects/bytesobject.c:bytes_join_impl, Objects/stringlib/join.h:bytes_join_lock_held
@mir_fn
def paal_bytes_join(sep: ptr, seq: ptr) -> ptr:
    tp: ptr = PyObj(seq).ob_type
    is_list: bool_ = tp == LIST_TYPE_ADDR
    if likely(is_list or tp == TUPLE_TYPE_ADDR):
        cs: ptr = stack_alloc(CS_SIZE)
        if is_list:
            cpy.PyCriticalSection_Begin(cs, seq)

        cnt: i64 = PyVarObj(seq).ob_size
        if cnt == 0:
            if is_list:
                cpy.PyCriticalSection_End(cs)
            return ptr(EMPTY_BYTES_ADDR)

        items: ptr = PyList(seq).ob_item if is_list else (seq + TUPLE_ITEMS_OFF)
        if cnt == 1:
            it0: ptr = load_ptr(items, 0)
            if likely(PyObj(it0).ob_type == BYTES_TYPE_ADDR):
                cpy.Py_IncRef(it0)
                if is_list:
                    cpy.PyCriticalSection_End(cs)
                return it0

            if is_list:
                cpy.PyCriticalSection_End(cs)
            args1: ptr = stack_alloc(16)
            store_ptr(args1, 0, sep)
            store_ptr(args1, 8, seq)
            return cpy.PyObject_Vectorcall(ptr(BYTES_JOIN_ADDR), args1, u64(2), NULL)

        sep_len: i64 = PyBytes(sep).ob_size
        total: i64 = 0
        ok: i32 = 1
        i: i64 = 0
        while i < cnt:
            it: ptr = load_ptr(items, i * 8)
            if unlikely(PyObj(it).ob_type != BYTES_TYPE_ADDR):
                ok = 0
                break
            ilen: i64 = PyBytes(it).ob_size
            if unlikely(ilen > PY_SSIZE_T_MAX - total):
                ok = 0
                break
            total += ilen
            i += 1

        if likely(ok != 0):
            if likely(sep_len == 0 or (cnt - 1) <= (PY_SSIZE_T_MAX - total) // sep_len):
                total_out: i64 = total + (sep_len * (cnt - 1) if sep_len > 0 else 0)
                if total_out == 0:
                    if is_list:
                        cpy.PyCriticalSection_End(cs)
                    return ptr(EMPTY_BYTES_ADDR)

                out: ptr = cpy.PyBytes_FromStringAndSize(NULL, total_out)
                if unlikely(out == NULL):
                    if is_list:
                        cpy.PyCriticalSection_End(cs)
                    return NULL

                dst: ptr = out + BYTES_SVAL_OFF
                sep_data: ptr = sep + BYTES_SVAL_OFF
                i = 0
                while i < cnt:
                    if i > 0 and sep_len > 0:
                        _copy_ascii_bytes(dst, sep_data, sep_len)
                        dst += sep_len
                    it2: ptr = load_ptr(items, i * 8)
                    ilen2: i64 = PyBytes(it2).ob_size
                    if ilen2 > 0:
                        _copy_ascii_bytes(dst, it2 + BYTES_SVAL_OFF, ilen2)
                        dst += ilen2
                    i += 1

                if is_list:
                    cpy.PyCriticalSection_End(cs)
                return out

        if is_list:
            cpy.PyCriticalSection_End(cs)

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, sep)
    store_ptr(args, 8, seq)
    return cpy.PyObject_Vectorcall(ptr(BYTES_JOIN_ADDR), args, u64(2), NULL)


# cpy: Objects/unicodeobject.c:unicode_isdigit_impl, Objects/unicodeobject.c:unicode_isalpha_impl
@mir_fn
def _ll_str_ctype(s: ptr, mode: i32) -> ptr:
    u = PyUnicode(s)
    if likely((u.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE)):
        n: i64 = u.length
        if n == 0:
            return ptr(FALSE_ADDR)
        data: ptr = s + ASCII_OBJECT_SIZE
        i: i64 = 0
        while i < n:
            c: u8 = load_u8(data, i)
            if mode == 0:
                if c < u8(48) or c > u8(57):
                    return ptr(FALSE_ADDR)

            elif mode == 1:
                lc: u8 = c | u8(32)
                if lc < u8(97) or lc > u8(122):
                    return ptr(FALSE_ADDR)

            elif mode == 2:
                lc2: u8 = c | u8(32)
                if not ((lc2 >= u8(97) and lc2 <= u8(122)) or (c >= u8(48) and c <= u8(57))):
                    return ptr(FALSE_ADDR)

            else:
                if not _is_ascii_space(c):
                    return ptr(FALSE_ADDR)

            i += 1

        return ptr(TRUE_ADDR)

    return cpy.PyObject_CallOneArg(
        ptr(
            STR_ISDIGIT_ADDR if mode == 0 else
            STR_ISALPHA_ADDR if mode == 1 else
            STR_ISALNUM_ADDR if mode == 2 else
            STR_ISSPACE_ADDR,
        ),
        s,
    )


# cpy: Objects/longobject.c:PyLong_FromLongLong
@mir_inline
def _box_small_or_long(v: i64) -> ptr:
    shifted: u64 = u64(v + SMALL_INT_NEG)
    if likely(shifted < u64(SMALL_INT_SPAN)):
        return ptr(SMALL_INT_ZERO_ADDR) + v * SMALL_INT_STRIDE
    return cpy.PyLong_FromLongLong(v)


# cpy: Objects/unicodeobject.c:any_find_slice, Objects/stringlib/find.h:find_slice
@mir_inline
def _ascii_find_core(sdata: ptr, slen: i64, pdata: ptr, plen: i64, start: i64) -> i64:
    lo: i64 = start
    if lo < 0:
        lo += slen
        if lo < 0:
            lo = 0

    if plen == 0:
        return lo if lo <= slen else -1

    if lo > slen - plen:
        return -1

    first: i32 = i32(load_u8(pdata, 0))
    if plen == 1:
        hit: ptr = cpy.memchr(sdata + lo, first, u64(slen - lo))
        if hit == NULL:
            return -1
        return i64(hit) - i64(sdata)

    limit: i64 = slen - plen + 1
    pos: i64 = lo
    while pos < limit:
        hit2: ptr = cpy.memchr(sdata + pos, first, u64(limit - pos))
        if hit2 == NULL:
            return -1
        idx: i64 = i64(hit2) - i64(sdata)
        if cpy.memcmp(hit2 + 1, pdata + 1, u64(plen - 1)) == 0:
            return idx
        pos = idx + 1

    return -1


# cpy: Objects/unicodeobject.c:unicode_find_impl, Objects/unicodeobject.c:any_find_slice
@mir_fn
def paal_str_find1(s: ptr, sub: ptr) -> ptr:
    if likely(PyObj(sub).ob_type == UNICODE_TYPE_ADDR):
        us = PyUnicode(s)
        up = PyUnicode(sub)
        if likely(
                (us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                (up.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
        ):
            idx: i64 = _ascii_find_core(
                s + ASCII_OBJECT_SIZE, us.length,
                sub + ASCII_OBJECT_SIZE, up.length,
                0,
            )
            return _box_small_or_long(idx)

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, s)
    store_ptr(args, 8, sub)
    return cpy.PyObject_Vectorcall(ptr(STR_FIND_ADDR), args, u64(2), NULL)


# cpy: Objects/unicodeobject.c:unicode_find_impl, Objects/unicodeobject.c:any_find_slice
@mir_fn
def paal_str_find2(s: ptr, sub: ptr, start_obj: ptr) -> ptr:
    if likely(PyObj(sub).ob_type == UNICODE_TYPE_ADDR):
        us = PyUnicode(s)
        up = PyUnicode(sub)
        if likely(
                (us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                (up.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
        ):
            ok_slot: ptr = stack_alloc(8)
            start: i64 = 0
            start_ok: bool_ = start_obj == ptr(NONE_ADDR)
            if not start_ok:
                start = _unbox_compact_int(start_obj, ok_slot)
                start_ok = load_ptr(ok_slot, 0) != NULL

            if likely(start_ok):
                idx: i64 = _ascii_find_core(
                    s + ASCII_OBJECT_SIZE, us.length,
                    sub + ASCII_OBJECT_SIZE, up.length,
                    start,
                )
                return _box_small_or_long(idx)

    args: ptr = stack_alloc(24)
    store_ptr(args, 0, s)
    store_ptr(args, 8, sub)
    store_ptr(args, 16, start_obj)
    return cpy.PyObject_Vectorcall(ptr(STR_FIND_ADDR), args, u64(3), NULL)


# cpy: Objects/unicodeobject.c:unicode_split_impl, Objects/stringlib/split.h:split_char
@mir_fn
def paal_str_split1(s: ptr, sep: ptr) -> ptr:
    if likely(PyObj(sep).ob_type == UNICODE_TYPE_ADDR):
        us = PyUnicode(s)
        up = PyUnicode(sep)
        if likely(
                (us.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                (up.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
                up.length == 1,
        ):
            slen: i64 = us.length
            sdata: ptr = s + ASCII_OBJECT_SIZE
            delim: i32 = i32(load_u8(sep + ASCII_OBJECT_SIZE, 0))

            # Pass 1: count delimiter occurrences.
            cnt: i64 = 0
            pos: i64 = 0
            while pos < slen:
                hit: ptr = cpy.memchr(sdata + pos, delim, u64(slen - pos))
                if hit == NULL:
                    break
                cnt += 1
                pos = i64(hit) - i64(sdata) + 1

            res: ptr = cpy.PyList_New(cnt + 1)
            if unlikely(res == NULL):
                return NULL
            out_items: ptr = PyList(res).ob_item

            if cnt == 0:
                cpy.Py_IncRef(s)
                store_ptr(out_items, 0, s)
                return res

            # Pass 2: materialize substrings.
            idx: i64 = 0
            pos = 0
            while idx < cnt:
                hit2: ptr = cpy.memchr(sdata + pos, delim, u64(slen - pos))
                end: i64 = i64(hit2) - i64(sdata)
                plen: i64 = end - pos
                part: ptr = NULL
                if plen == 0:
                    part = ptr(EMPTY_STR_ADDR)

                elif plen == 1:
                    part = ptr(ASCII_STRINGS_ADDR) + i64(load_u8(sdata, pos)) * ASCII_STRINGS_STRIDE

                else:
                    part = cpy.PyUnicode_New(plen, i32(127))
                    if unlikely(part == NULL):
                        cpy.Py_DecRef(res)
                        return NULL
                    _copy_ascii_bytes(part + ASCII_OBJECT_SIZE, sdata + pos, plen)

                store_ptr(out_items, idx * 8, part)
                idx += 1
                pos = end + 1

            tail_len: i64 = slen - pos
            tail: ptr = NULL
            if tail_len == 0:
                tail = ptr(EMPTY_STR_ADDR)

            elif tail_len == 1:
                tail = ptr(ASCII_STRINGS_ADDR) + i64(load_u8(sdata, pos)) * ASCII_STRINGS_STRIDE

            else:
                tail = cpy.PyUnicode_New(tail_len, i32(127))
                if unlikely(tail == NULL):
                    cpy.Py_DecRef(res)
                    return NULL
                _copy_ascii_bytes(tail + ASCII_OBJECT_SIZE, sdata + pos, tail_len)

            store_ptr(out_items, cnt * 8, tail)
            return res

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, s)
    store_ptr(args, 8, sep)
    return cpy.PyObject_Vectorcall(ptr(STR_SPLIT_ADDR), args, u64(2), NULL)


# cpy: Objects/longobject.c:int_to_bytes_impl, Objects/longobject.c:_PyLong_AsByteArray
@mir_fn
def paal_int_to_bytes1(val_obj: ptr, len_obj: ptr) -> ptr:
    ok_slot: ptr = stack_alloc(8)
    length: i64 = _unbox_compact_int(len_obj, ok_slot)
    if likely(load_ptr(ok_slot, 0) != NULL and length >= 0 and length <= 8):
        tag: u64 = PyLong(val_obj).lv_tag
        nd: u64 = tag >> u64(3)
        if likely((tag & u64(2)) == u64(0) and nd <= u64(2)):
            uval: u64 = u64(0)
            if nd == u64(1):
                uval = u64(PyLong(val_obj).ob_digit[0])

            elif nd == u64(2):
                uval = u64(PyLong(val_obj).ob_digit[0]) | (u64(PyLong(val_obj).ob_digit[1]) << u64(30))

            if length == 0:
                if uval == u64(0):
                    return ptr(EMPTY_BYTES_ADDR)

            elif length == 8 or uval < (u64(1) << u64(length * 8)):
                out: ptr = cpy.PyBytes_FromStringAndSize(NULL, length)
                if unlikely(out == NULL):
                    return NULL
                dst: ptr = out + BYTES_SVAL_OFF
                k: i64 = length - 1
                while k >= 0:
                    store_u8(dst, k, u8(uval & u64(255)))
                    uval = uval >> u64(8)
                    k -= 1
                return out

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, val_obj)
    store_ptr(args, 8, len_obj)
    return cpy.PyObject_Vectorcall(ptr(INT_TO_BYTES_ADDR), args, u64(2), NULL)


##


def register(reg: StubRegistry) -> None:
    reg.register('_ll_call1_fast', _ll_call1_fast)
    reg.register('_ll_iter_next_leaf', _ll_iter_next_leaf)
    reg.register('_ll_iter_next_fast', _ll_iter_next_fast)
    reg.register('paal_for_iter_map_filter', paal_for_iter_map_filter)
    reg.register('paal_builtin_all', _ll_builtin_all_any, spec={'is_any': False})
    reg.register('paal_builtin_any', _ll_builtin_all_any, spec={'is_any': True})
    reg.register('_ll_sum_delegate', _ll_sum_delegate, fast=True)
    reg.register('_ll_sum_rest_boxed', _ll_sum_rest_boxed, fast=True)
    reg.register('paal_builtin_sum', paal_builtin_sum)
    reg.register('paal_builtin_list', paal_builtin_list)
    reg.register('paal_builtin_tuple', paal_builtin_tuple)
    reg.register('paal_builtin_set', paal_builtin_set)
    reg.register('paal_builtin_min', _ll_builtin_minmax, spec={'is_max': False})
    reg.register('paal_builtin_max', _ll_builtin_minmax, spec={'is_max': True})
    reg.register('_ll_list_sort_delegate', _ll_list_sort_delegate, fast=True)
    reg.register('_ll_sort_insertion_range', _ll_sort_insertion_range)
    reg.register('_ll_sort_merge_runs', _ll_sort_merge_runs)
    reg.register('paal_builtin_list_sort', paal_builtin_list_sort)
    reg.register('paal_builtin_sorted', paal_builtin_sorted)
    reg.register('paal_str_strip0', _ll_str_strip0, spec={'do_left': True, 'do_right': True})
    reg.register('paal_str_lstrip0', _ll_str_strip0, spec={'do_left': True, 'do_right': False})
    reg.register('paal_str_rstrip0', _ll_str_strip0, spec={'do_left': False, 'do_right': True})
    reg.register('paal_str_lower', _ll_str_case, spec={'to_upper': False})
    reg.register('paal_str_upper', _ll_str_case, spec={'to_upper': True})
    reg.register('paal_str_startswith1', _ll_str_affix1, spec={'is_end': False})
    reg.register('paal_str_endswith1', _ll_str_affix1, spec={'is_end': True})
    reg.register('paal_str_join', paal_str_join)
    reg.register('paal_bytes_join', paal_bytes_join)
    reg.register('paal_str_isdigit', _ll_str_ctype, spec={'mode': 0})
    reg.register('paal_str_isalpha', _ll_str_ctype, spec={'mode': 1})
    reg.register('paal_str_isalnum', _ll_str_ctype, spec={'mode': 2})
    reg.register('paal_str_isspace', _ll_str_ctype, spec={'mode': 3})
    reg.register('paal_str_find1', paal_str_find1)
    reg.register('paal_str_find2', paal_str_find2)
    reg.register('paal_str_split1', paal_str_split1)
    reg.register('paal_int_to_bytes1', paal_int_to_bytes1)
