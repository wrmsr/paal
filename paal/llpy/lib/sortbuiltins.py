"""
Pure-Python MIR intrinsics for `list.sort` and `sorted` (inline scalar comparison + merge sort).
"""
from ..compiler import StubRegistry
from ..layouts import ENTRY
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import PyFloat
from ..layouts import PyList
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyTuple
from ..types import NULL
from ..types import atomic_load_u8_relaxed
from ..types import atomic_store_ptr_release
from ..types import bool_
from ..types import cpy
from ..types import decref
from ..types import f64
from ..types import i32
from ..types import i64
from ..types import likely
from ..types import load_ptr
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import ptr
from ..types import stack_alloc
from ..types import store_ptr
from ..types import u8
from ..types import u64
from ..types import unlikely
from .builtins import ERR_LIST_MODIFIED_ADDR
from .builtins import KW_KEY_ADDR
from .builtins import KW_KEY_REV_ADDR
from .builtins import KW_REV_ADDR
from .builtins import LIST_SORT_ADDR
from .builtins import _fast_is_true
from .builtins import _ll_call1_fast
from .builtins import _st_fast_ts
from .builtins import ll_builtin_list


##
# Layout & type constants


FALSE_ADDR: int = id(False)
NONE_ADDR: int = LL['none_addr']
VALUE_ERROR_ADDR: int = id(ValueError)
INT_TYPE_ADDR: int = LONG['int_type_addr']
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
FLOAT_TYPE_ADDR: int = LL['float_type_addr']
LIST_TYPE_ADDR: int = OBJ.list_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
BOTH_COMPACT_LIMIT: int = LONG['both_compact_limit']
SIGN_MASK: int = LONG['sign_mask']
CS_SIZE: int = LL['critical_section_size']
LIST_ITEMS_OFF: int = OBJ.list_items_offset
TSTATE_TID_OFF: int = ENTRY['tstate_tid_offset']
OB_MUTEX_OFF: int = LL['ob_mutex_offset']
PY_LT: int = 0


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
def ll_builtin_list_sort(tstate: ptr, lst: ptr, key: ptr, reverse: ptr) -> i32:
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
def ll_builtin_sorted(tstate: ptr, iterable: ptr, key: ptr, reverse: ptr) -> ptr:
    """Fast `sorted(iterable, *, key=None, reverse=False)` built on `ll_builtin_list` + `ll_builtin_list_sort`."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    res: ptr = ll_builtin_list(tstate, iterable)
    if unlikely(res == NULL):
        return NULL

    if unlikely(ll_builtin_list_sort(tstate, res, key, reverse) < i32(0)):
        decref(res, tid)
        return NULL

    return res


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('_ll_list_sort_delegate', _ll_list_sort_delegate, fast=True)
    reg.register('_ll_sort_insertion_range', _ll_sort_insertion_range)
    reg.register('_ll_sort_merge_runs', _ll_sort_merge_runs)
    reg.register('ll_builtin_list_sort', ll_builtin_list_sort)
    reg.register('ll_builtin_sorted', ll_builtin_sorted)
