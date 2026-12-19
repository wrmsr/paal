"""
Shared pure-key constants, predicates, hashing, equality, and dict-index helpers for `paal.llpy.lib`.
"""
from ..compiler import StubRegistry
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import PyBytes
from ..layouts import PyDict
from ..layouts import PyDictKeys
from ..layouts import PyList
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyTuple
from ..layouts import PyType
from ..layouts import PyUnicode
from ..types import NULL
from ..types import atomic_load_i8_relaxed
from ..types import atomic_load_i16_relaxed
from ..types import atomic_load_i32_relaxed
from ..types import atomic_load_i64_relaxed
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_ptr_relaxed
from ..types import atomic_load_u8_relaxed
from ..types import atomic_store_i8_relaxed
from ..types import atomic_store_i16_relaxed
from ..types import atomic_store_i32_relaxed
from ..types import atomic_store_i64_relaxed
from ..types import bool_
from ..types import call_ptr
from ..types import cpy
from ..types import i8
from ..types import i16
from ..types import i32
from ..types import i64
from ..types import likely
from ..types import load_i64
from ..types import load_ptr
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import mutex_unlock
from ..types import ptr
from ..types import stack_alloc
from ..types import store_i32
from ..types import store_i64
from ..types import stub_call
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .containers import SMALL_INT_NEG
from .containers import SMALL_INT_SPAN
from .containers import SMALL_INT_STRIDE
from .containers import SMALL_INT_ZERO_ADDR
from .containers import box_int_freelist_inline
from .ints import try_int64
from .ints import try_uint64
from .runtime import is_identity_key
from .runtime import is_plain_int_key
from .runtime import is_pure_key_leaf
from .runtime import ll_is_pure_key_tuple


##
# Specialization tags & layout constants


KEY_ANY: int = 0
KEY_STR: int = 1
KEY_INT: int = 2

NONE_ADDR: int = LL['none_addr']
TRUE_ADDR: int = LL['true_addr']
SET_DUMMY_ADDR: int = LL['set_dummy_addr']

TYPE_TYPE_ADDR: int = OBJ.type_type_addr
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
BYTES_TYPE_ADDR: int = OBJ.bytes_type_addr
BYTEARRAY_TYPE_ADDR: int = OBJ.bytearray_type_addr
INT_TYPE_ADDR: int = LONG['int_type_addr']
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
FLOAT_TYPE_ADDR: int = id(float)
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
LIST_TYPE_ADDR: int = OBJ.list_type_addr
DICT_TYPE_ADDR: int = OBJ.dict_type_addr
FROZENDICT_TYPE_ADDR: int = OBJ.frozendict_type_addr
FUNCTION_TYPE_ADDR: int = OBJ.function_type_addr
SET_TYPE_ADDR: int = LL['set_type_addr']
FROZENSET_TYPE_ADDR: int = LL['frozenset_type_addr']
SENTINEL_TYPE_ADDR: int = OBJ.sentinel_type_addr

TPFLAGS_LONG_SUBCLASS: int = LL['tpflags_long_subclass']
TPFLAGS_TYPE_SUBCLASS: int = LL['tpflags_type_subclass']
BASEOBJECT_TP_HASH: int = LL['baseobject_tp_hash_addr']
BASEOBJECT_TP_RICHCOMPARE: int = LL['baseobject_tp_richcompare_addr']
TYPE_TP_HASH: int = LL['type_tp_hash_addr']
TYPE_TP_RICHCOMPARE: int = LL['type_tp_richcompare_addr']
LONG_TP_HASH: int = LL['long_tp_hash_addr']
LONG_TP_RICHCOMPARE: int = LL['long_tp_richcompare_addr']
TUPLE_TP_HASH: int = LL['tuple_tp_hash_addr']
SET_NB_XOR: int = LL['set_nb_xor_addr']
SET_NB_INPLACE_XOR: int = LL['set_nb_inplace_xor_addr']

LONG_NON_SIZE_BITS: int = LL['long_non_size_bits']
LONG_SIGN_MASK: int = LONG['sign_mask']
LONG_BOTH_COMPACT_LIMIT: int = LONG['both_compact_limit']

OB_MUTEX_OFF: int = LL['ob_mutex_offset']
CS_SIZE: int = LL['critical_section_size']
GC_BITS_SHARED: int = OBJ.gc_bits_shared
IMMORTAL_LOCAL: int = OBJ.immortal_refcnt_local
STACKREF_NULL: int = OBJ.stackref_null


BYTES_SVAL_OFF: int = LL['bytes_sval_offset']
ASCII_OBJECT_SIZE: int = OBJ.ascii_object_size
UNICODE_COMPACT_ASCII_MASK: int = OBJ.unicode_compact_ascii_mask
UNICODE_COMPACT_ASCII_VALUE: int = OBJ.unicode_compact_ascii_value

DICT_KEYS_OFF: int = OBJ.dict_keys_offset
DICT_WATCHER_MASK: int = LL['dict_watcher_mask']
DICTKEYS_INDICES_OFF: int = LL['dictkeys_indices_offset']
DICT_KEYS_GENERAL: int = LL['dict_keys_general']
DICT_KEYS_UNICODE: int = LL['dict_keys_unicode']
DICT_KEYS_SPLIT: int = LL['dict_keys_split']
DKIX_EMPTY: int = LL['dkix_empty']
DKIX_DUMMY: int = LL['dkix_dummy']
DICT_KEY_ENTRY_SIZE: int = LL['dict_key_entry_size']
DICT_KEY_ENTRY_HASH_OFF: int = LL['dict_key_entry_hash_offset']
DICT_KEY_ENTRY_KEY_OFF: int = LL['dict_key_entry_key_offset']
DICT_KEY_ENTRY_VAL_OFF: int = LL['dict_key_entry_value_offset']
DICT_UNICODE_ENTRY_SIZE: int = LL['dict_unicode_entry_size']
DICT_UNICODE_ENTRY_KEY_OFF: int = LL['dict_unicode_entry_key_offset']
DICT_UNICODE_ENTRY_VAL_OFF: int = LL['dict_unicode_entry_value_offset']
DICTVALUES_VALUES_OFF: int = LL['dictvalues_values_offset']
MANAGED_DICT_OFF: int = LL['managed_dict_offset']

SETENTRY_SIZE: int = LL['setentry_size']
SETENTRY_KEY_OFF: int = LL['setentry_key_offset']
SETENTRY_HASH_OFF: int = LL['setentry_hash_offset']

U64_MAX: int = (1 << 64) - 1

TSTATE_INTERP_OFF: int = LL['tstate_interp_offset']
INTERP_THREADS_HEAD_OFF: int = LL['interp_threads_head_offset']
INTERP_THREADS_HEAD_ADDR: int = LL['interp_threads_head_addr']
ST_HEAD_ADDR: int = LL['st_head_addr']
DICTVALUES_SIZE_OFF: int = LL['dictvalues_size_offset']


##
# Inline pure-key predicates, fast hashes, and dict-index accessors


# cpy: Objects/dictobject.c:dictkeys_get_index
@mir_inline
def dictkeys_get_index(keys: ptr, i: u64) -> i64:
    log2size: u8 = PyDictKeys(keys).dk_log2_size
    base: ptr = keys + DICTKEYS_INDICES_OFF
    if log2size < 8:
        return i64(atomic_load_i8_relaxed(base, i64(i)))
    if log2size < 16:
        return i64(atomic_load_i16_relaxed(base, i64(i) * 2))
    if log2size < 32:
        return i64(atomic_load_i32_relaxed(base, i64(i) * 4))
    return atomic_load_i64_relaxed(base, i64(i) * 8)


# cpy: Objects/dictobject.c:dictkeys_set_index
@mir_inline
def dictkeys_set_index(keys: ptr, i: u64, ix: i64) -> None:
    log2size: u8 = PyDictKeys(keys).dk_log2_size
    base: ptr = keys + DICTKEYS_INDICES_OFF
    if log2size < 8:
        atomic_store_i8_relaxed(base, i64(i), i8(ix))

    elif log2size < 16:
        atomic_store_i16_relaxed(base, i64(i) * 2, i16(ix))

    elif log2size < 32:
        atomic_store_i32_relaxed(base, i64(i) * 4, i32(ix))

    else:
        atomic_store_i64_relaxed(base, i64(i) * 8, ix)


# cpy: Include/internal/pycore_dict.h:_DK_ENTRIES
@mir_inline
def dictkeys_entries(keys: ptr) -> ptr:
    return (keys + DICTKEYS_INDICES_OFF) + i64(u64(1) << u64(PyDictKeys(keys).dk_log2_index_bytes))


# cpy: none (PAAL ST gate; reads PyInterpreterState.threads)
@mir_inline
def _st_fast_global() -> bool_:
    st: ptr = atomic_load_ptr_acquire(ST_HEAD_ADDR)
    return st != NULL and atomic_load_ptr_relaxed(INTERP_THREADS_HEAD_ADDR) == st


# cpy: none (PAAL ST gate; reads PyThreadState.interp)
@mir_inline
def _st_fast_ts(tstate: ptr) -> bool_:
    st: ptr = atomic_load_ptr_acquire(ST_HEAD_ADDR)
    return st != NULL and atomic_load_ptr_relaxed(load_ptr(tstate, TSTATE_INTERP_OFF), INTERP_THREADS_HEAD_OFF) == st


# cpy: Include/internal/pycore_object.h:_PyObject_IsUniquelyReferenced
# cpy: Include/cpython/pylock.h:_PyMutex_IsLocked
@mir_inline
def is_unique_unlocked(obj: ptr, tid: u64) -> bool_:
    if unlikely(atomic_load_u8_relaxed(obj, OB_MUTEX_OFF) != u8(0)):
        return False
    if _st_fast_global():
        return True
    o = PyObj(obj)
    return o.ob_ref_local == u32(1) and o.ob_tid == tid and o.ob_ref_shared == 0


# cpy: Include/cpython/object.h:_Py_IsOwnedByCurrentThread
# cpy: Include/internal/pycore_gc.h:_PyObject_GC_IS_SHARED
@mir_inline
def is_thread_local_obj(obj: ptr, tid: u64) -> bool_:
    if _st_fast_global():
        return True
    o = PyObj(obj)
    return (
        o.ob_ref_local == u32(1)
        and o.ob_tid == tid
        and (o.ob_gc_bits & GC_BITS_SHARED) == 0
        and o.ob_ref_shared == 0
    )


# cpy: Objects/dictobject.c:IS_DICT_SHARED, Include/cpython/object.h:_Py_IsOwnedByCurrentThread
@mir_inline
def is_dict_unshared_locked(dict_obj: ptr, tid: u64) -> bool_:
    # Caller already holds `dict_obj`'s mutex: no non-owning thread can acquire the lock or set `GC_BITS_SHARED`
    # (`ensure_shared_on_read`) concurrently, so `ob_tid == tid && !SHARED && ob_ref_shared == 0` guarantees zero
    # concurrent lock-free readers even when `ob_ref_local > 1`.
    if _st_fast_global():
        return True
    o = PyObj(dict_obj)
    return o.ob_tid == tid and (o.ob_gc_bits & GC_BITS_SHARED) == 0 and o.ob_ref_shared == 0


# cpy: Include/cpython/pylock.h:PyMutex_Unlock
@mir_inline
def unlock_pair(need_a: bool_, a: ptr, need_b: bool_, b: ptr) -> None:
    if need_b:
        mutex_unlock(b)
    if need_a:
        mutex_unlock(a)


# cpy: Objects/dictobject.c:IS_DICT_SHARED, Include/internal/pycore_object.h:_PyObject_IsUniquelyReferenced
@mir_inline
def is_dict_lockfree(dict_obj: ptr, tid: u64) -> bool_:
    mp = PyDict(dict_obj)
    if mp.ob_type == FROZENDICT_TYPE_ADDR:
        return True
    return mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(dict_obj, tid)


# cpy: Objects/typeobject.c:object_richcompare
@mir_inline
def is_identity_eq(obj: ptr) -> bool_:
    tp: ptr = PyObj(obj).ob_type
    if tp == TYPE_TYPE_ADDR:
        return True
    t = PyType(tp)
    if (t.tp_flags & TPFLAGS_TYPE_SUBCLASS) != 0 and t.tp_richcompare == TYPE_TP_RICHCOMPARE:
        return True
    return t.tp_richcompare == BASEOBJECT_TP_RICHCOMPARE


# cpy: none (PAAL no-finalizer pure-builtin type predicate)
@mir_inline
def is_nofin_pure(k: ptr) -> bool_:
    tp: ptr = PyObj(k).ob_type
    return tp in (INT_TYPE_ADDR, UNICODE_TYPE_ADDR, BYTES_TYPE_ADDR, BOOL_TYPE_ADDR) or k == NONE_ADDR


# cpy: none (PAAL pure-key element predicate)
@mir_inline
def is_pure_key_elem(key: ptr) -> bool_:
    if is_pure_key_leaf(key):
        return True
    if PyObj(key).ob_type == TUPLE_TYPE_ADDR:
        return stub_call(ll_is_pure_key_tuple, key) != 0
    return False


# cpy: Objects/dictobject.c:hash_unicode_key, Objects/unicodeobject.c:unicode_hash
@mir_inline
def str_hash_fast(key: ptr) -> i64:
    h: i64 = PyUnicode(key).hash
    if unlikely(h == -1):
        h = cpy.PyObject_Hash(key)
    return h


# cpy: Objects/longobject.c:long_hash
@mir_inline
def compact_int_hash_fast(key: ptr) -> i64:
    v = PyLong(key)
    tag: u64 = v.lv_tag
    nd: u64 = tag >> LONG_NON_SIZE_BITS
    if nd == 0:
        return 0

    if nd == 1:
        d0: i64 = i64(v.ob_digit[0])
        if (tag & LONG_SIGN_MASK) == 2:
            return -2 if d0 == 1 else -d0
        return d0

    if nd == 2:
        d01: i64 = i64(v.ob_digit[0]) | (i64(v.ob_digit[1]) << 30)
        if (tag & LONG_SIGN_MASK) == 2:
            return -d01
        return d01

    return cpy.PyObject_Hash(key)


# cpy: Objects/dictobject.c:unicode_get_hash
@mir_inline
def str_hash_inline(key: ptr) -> i64:
    return PyUnicode(key).hash


# cpy: Objects/longobject.c:long_hash
@mir_inline
def int_hash_inline(key: ptr) -> i64:
    v = PyLong(key)
    tag: u64 = v.lv_tag
    nd: u64 = tag >> LONG_NON_SIZE_BITS
    if nd == 0:
        return 0

    if nd == 1:
        d0: i64 = i64(v.ob_digit[0])
        if (tag & LONG_SIGN_MASK) == 2:
            return -2 if d0 == 1 else -d0
        return d0

    if nd == 2:
        d01: i64 = i64(v.ob_digit[0]) | (i64(v.ob_digit[1]) << 30)
        if (tag & LONG_SIGN_MASK) == 2:
            return -d01
        return d01

    return -1


# cpy: Python/pyhash.c:Py_HashPointer, Include/internal/pycore_pyhash.h:_Py_HashPointerRaw
@mir_inline
def ptr_hash_inline(key: ptr) -> i64:
    p: u64 = u64(key)
    ph: i64 = i64((p >> 4) | (p << 60))
    return -2 if ph == -1 else ph


# cpy: Objects/object.c:PyObject_Hash, Objects/tupleobject.c:tuple_hash
@mir_inline
def pure_key_hash_any(key: ptr, out_hash: ptr, out_is_str: ptr) -> bool_:
    tp: ptr = PyObj(key).ob_type
    if tp == UNICODE_TYPE_ADDR:
        store_i32(out_is_str, 1)
        store_i64(out_hash, str_hash_fast(key))
        return True

    store_i32(out_is_str, 0)
    if tp in (INT_TYPE_ADDR, BOOL_TYPE_ADDR):
        store_i64(out_hash, compact_int_hash_fast(key))
        return True

    if is_identity_key(key):
        store_i64(out_hash, ptr_hash_inline(key))
        return True

    if tp == BYTES_TYPE_ADDR or key == NONE_ADDR or is_plain_int_key(key):
        store_i64(out_hash, cpy.PyObject_Hash(key))
        return True

    if tp == TUPLE_TYPE_ADDR and stub_call(ll_is_pure_key_tuple, key) != 0:
        h: i64 = call_ptr(TUPLE_TP_HASH, i64, (ptr, key))
        if unlikely(h == -1):
            cpy.PyErr_Clear()
            return False

        store_i64(out_hash, h)
        return True

    return False


# cpy: Objects/longobject.c:long_richcompare, Include/internal/pycore_long.h:_PyLong_IsCompact
@mir_inline
def int_obj_eq_i64(ek: ptr, k: i64) -> i32:
    """Compare boxed set/dict key `ek` against s59 machine int `k` (`1`=eq, `0`=ne, `-1`=deopt)."""

    tp: ptr = PyObj(ek).ob_type
    if tp == INT_TYPE_ADDR or (
            tp != BOOL_TYPE_ADDR and
            (PyType(tp).tp_flags & TPFLAGS_LONG_SUBCLASS) != 0 and
            PyType(tp).tp_richcompare == LONG_TP_RICHCOMPARE
    ):
        lg = PyLong(ek)
        tag: u64 = lg.lv_tag
        if tag < u64(LONG_BOTH_COMPACT_LIMIT):
            sign: i64 = 1 - i64(tag & u64(LONG_SIGN_MASK))
            return 1 if sign * i64(lg.ob_digit[0]) == k else 0

        nd: u64 = tag >> u64(LONG_NON_SIZE_BITS)
        if nd == u64(2):
            mag: i64 = i64(lg.ob_digit[0]) | (i64(lg.ob_digit[1]) << 30)
            sign2: i64 = 1 - i64(tag & u64(LONG_SIGN_MASK))
            return 1 if sign2 * mag == k else 0

        # `k` is s59 (`|k| <= 2**59 < 2**60`), so any >=3-digit PyLong cannot equal `k`.
        return 0

    if tp == BOOL_TYPE_ADDR:
        bval: i64 = 1 if ek == TRUE_ADDR else 0
        return 1 if bval == k else 0

    if (
            ek == NONE_ADDR
            or tp in (UNICODE_TYPE_ADDR, BYTES_TYPE_ADDR, TYPE_TYPE_ADDR, SENTINEL_TYPE_ADDR)
    ):
        return 0

    return -1


# cpy: Objects/longobject.c:PyLong_FromSsize_t
@mir_inline
def _box_s59_for_set(k: i64, tstate: ptr, tid: u64) -> ptr:
    """Box s59 `k` into a `PyObject *` ready to store in a set entry (returns an owned/immortal ref, NULL on OOM)."""

    if u64(k + SMALL_INT_NEG) < u64(SMALL_INT_SPAN):
        return SMALL_INT_ZERO_ADDR + k * SMALL_INT_STRIDE
    boxed: ptr = box_int_freelist_inline(k, tstate, tid)
    if likely(boxed != NULL):
        return boxed
    boxed = cpy.PyLong_FromSsize_t(k)
    if unlikely(boxed == NULL):
        cpy.PyErr_Clear()
    return boxed


##
# Pure-key equality (fast inline str/compact-int + out-of-line slow stub for bytes/bigints/tuples)


# cpy: Objects/object.c:PyObject_RichCompareBool, Objects/bytesobject.c:bytes_compare_eq
# cpy: Objects/longobject.c:long_richcompare
@mir_inline
def pure_key_equal_non_tuple(a: ptr, b: ptr) -> i32:
    # Assumes a != b and neither both exact tuple; returns 1, 0, or -1 (uncertain).
    if a == NONE_ADDR or b == NONE_ADDR:
        other: ptr = b if a == NONE_ADDR else a
        otp: ptr = PyObj(other).ob_type
        if otp in (
            UNICODE_TYPE_ADDR,
            BYTES_TYPE_ADDR,
            INT_TYPE_ADDR,
            BOOL_TYPE_ADDR,
            TUPLE_TYPE_ADDR,
            LIST_TYPE_ADDR,
            DICT_TYPE_ADDR,
            FROZENDICT_TYPE_ADDR,
            SET_TYPE_ADDR,
            FROZENSET_TYPE_ADDR,
            FLOAT_TYPE_ADDR,
            BYTEARRAY_TYPE_ADDR,
        ):
            return 0

        if is_plain_int_key(other) or is_identity_eq(other):
            return 0
        return -1

    ta: ptr = PyObj(a).ob_type
    tb: ptr = PyObj(b).ob_type
    a_str: bool_ = ta == UNICODE_TYPE_ADDR
    b_str: bool_ = tb == UNICODE_TYPE_ADDR
    if a_str and b_str:
        return cpy.PyUnicode_Equal(a, b)
    a_bytes: bool_ = ta == BYTES_TYPE_ADDR
    b_bytes: bool_ = tb == BYTES_TYPE_ADDR
    if a_bytes and b_bytes:
        nb: i64 = PyBytes(a).ob_size
        if nb != PyBytes(b).ob_size:
            return 0
        if nb == 0:
            return 1
        return 1 if cpy.memcmp(a + BYTES_SVAL_OFF, b + BYTES_SVAL_OFF, u64(nb)) == 0 else 0

    a_int: bool_ = is_plain_int_key(a)
    b_int: bool_ = is_plain_int_key(b)
    if a_int and b_int:
        buf_a: ptr = stack_alloc(8)
        buf_b: ptr = stack_alloc(8)
        if try_int64(a, buf_a) and try_int64(b, buf_b):
            return 1 if load_i64(buf_a) == load_i64(buf_b) else 0
        if try_uint64(a, buf_a) and try_uint64(b, buf_b):
            return 1 if load_u64(buf_a) == load_u64(buf_b) else 0
        r: ptr = call_ptr(LONG_TP_RICHCOMPARE, ptr, (ptr, a), (ptr, b), (i32, 2))
        eq: i32 = 1 if r == TRUE_ADDR else 0
        if r != NULL:
            cpy.Py_DecRef(r)
        return eq

    a_pure: bool_ = a_str or a_bytes or a_int or ta == TUPLE_TYPE_ADDR or is_identity_eq(a)
    b_pure: bool_ = b_str or b_bytes or b_int or tb == TUPLE_TYPE_ADDR or is_identity_eq(b)
    if a_pure and b_pure:
        return 0
    return -1


# cpy: Objects/object.c:PyObject_RichCompareBool
@mir_fn
def ll_pure_key_equal_d3(a: ptr, b: ptr) -> i32:
    if a == b:
        return 1
    if PyObj(a).ob_type == TUPLE_TYPE_ADDR and PyObj(b).ob_type == TUPLE_TYPE_ADDR:
        return -1
    return pure_key_equal_non_tuple(a, b)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_pure_key_equal_d2(a: ptr, b: ptr) -> i32:
    if a == b:
        return 1

    if PyObj(a).ob_type == TUPLE_TYPE_ADDR and PyObj(b).ob_type == TUPLE_TYPE_ADDR:
        ta = PyTuple(a)
        tb = PyTuple(b)
        n: i64 = ta.ob_size
        if n != tb.ob_size:
            return 0
        i: i64 = 0
        while i < n:
            eq: i32 = stub_call(ll_pure_key_equal_d3, ta.ob_item[i], tb.ob_item[i])
            if eq != 1:
                return eq
            i += 1

        return 1

    return pure_key_equal_non_tuple(a, b)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_pure_key_equal_d1(a: ptr, b: ptr) -> i32:
    if a == b:
        return 1

    if PyObj(a).ob_type == TUPLE_TYPE_ADDR and PyObj(b).ob_type == TUPLE_TYPE_ADDR:
        ta = PyTuple(a)
        tb = PyTuple(b)
        n: i64 = ta.ob_size
        if n != tb.ob_size:
            return 0
        i: i64 = 0
        while i < n:
            eq: i32 = stub_call(ll_pure_key_equal_d2, ta.ob_item[i], tb.ob_item[i])
            if eq != 1:
                return eq
            i += 1

        return 1

    return pure_key_equal_non_tuple(a, b)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_pure_key_equal_slow(a: ptr, b: ptr) -> i32:
    if a == b:
        return 1

    if PyObj(a).ob_type == TUPLE_TYPE_ADDR and PyObj(b).ob_type == TUPLE_TYPE_ADDR:
        ta = PyTuple(a)
        tb = PyTuple(b)
        n: i64 = ta.ob_size
        if n != tb.ob_size:
            return 0
        i: i64 = 0
        while i < n:
            eq: i32 = stub_call(ll_pure_key_equal_d1, ta.ob_item[i], tb.ob_item[i])
            if eq != 1:
                return eq
            i += 1

        return 1

    return pure_key_equal_non_tuple(a, b)


# cpy: Objects/object.c:PyObject_RichCompareBool, Objects/unicodeobject.c:PyUnicode_Equal
# cpy: Objects/longobject.c:long_richcompare
@mir_inline
def pure_key_equal(a: ptr, b: ptr) -> i32:
    if a == b:
        return 1
    ta: ptr = PyObj(a).ob_type
    tb: ptr = PyObj(b).ob_type
    if ta == UNICODE_TYPE_ADDR and tb == UNICODE_TYPE_ADDR:
        return cpy.PyUnicode_Equal(a, b)

    if ta in (INT_TYPE_ADDR, BOOL_TYPE_ADDR) and tb in (INT_TYPE_ADDR, BOOL_TYPE_ADDR):
        la = PyLong(a)
        lb = PyLong(b)
        taga: u64 = la.lv_tag
        tagb: u64 = lb.lv_tag
        if taga < LONG_BOTH_COMPACT_LIMIT and tagb < LONG_BOTH_COMPACT_LIMIT:
            return (
                1
                if ((taga & LONG_SIGN_MASK) == (tagb & LONG_SIGN_MASK) and la.ob_digit[0] == lb.ob_digit[0])
                else 0
            )

    return stub_call(ll_pure_key_equal_slow, a, b)


# cpy: Objects/object.c:PyObject_RichCompareBool, Objects/unicodeobject.c:PyUnicode_Equal
# cpy: Objects/longobject.c:long_richcompare
@mir_inline
def pure_key_equal_k(key_kind: i32, a: ptr, b: ptr) -> i32:
    if a == b:
        return 1

    if key_kind == KEY_INT:
        ta: ptr = PyObj(a).ob_type
        if ta in (INT_TYPE_ADDR, BOOL_TYPE_ADDR):
            la = PyLong(a)
            lb = PyLong(b)
            taga: u64 = la.lv_tag
            tagb: u64 = lb.lv_tag
            if taga < LONG_BOTH_COMPACT_LIMIT and tagb < LONG_BOTH_COMPACT_LIMIT:
                return (
                    1
                    if ((taga & LONG_SIGN_MASK) == (tagb & LONG_SIGN_MASK) and la.ob_digit[0] == lb.ob_digit[0])
                    else 0
                )

        return stub_call(ll_pure_key_equal_slow, a, b)

    if key_kind == KEY_STR:
        if PyObj(a).ob_type == UNICODE_TYPE_ADDR:
            return cpy.PyUnicode_Equal(a, b)
        return stub_call(ll_pure_key_equal_slow, a, b)

    return pure_key_equal(a, b)


##
# Tuple equality stubs (`ll_tuple_eq`, `ll_tuple2_eq`)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple_eq(a: ptr, b: ptr) -> i32:
    if a == b:
        return 1
    ta = PyTuple(a)
    tb = PyTuple(b)
    n: i64 = ta.ob_size
    if n != tb.ob_size:
        return 0
    i: i64 = 0
    while i < n:
        eq: i32 = pure_key_equal(ta.ob_item[i], tb.ob_item[i])
        if eq <= 0:
            return eq
        i += 1

    return 1


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def ll_tuple2_eq(a0: ptr, a1: ptr, rhs: ptr) -> i32:
    tr = PyTuple(rhs)
    if tr.ob_size != 2:
        return 0
    eq0: i32 = pure_key_equal(a0, tr.ob_item[0])
    if eq0 <= 0:
        return eq0
    return pure_key_equal(a1, tr.ob_item[1])


##
# Fast polymorphic equality (`==` / `!=`) & unallocated empty-list / empty-dict comparisons


# cpy: none (PAAL disjoint builtin equality-family classifier)
@mir_inline
def _obj_eq_family(obj: ptr) -> i32:
    """
    Classify `obj` into a mutually-disjoint equality family for fast `==` / `!=`:
      0 = NoneType
      1 = str
      2 = list
      3 = tuple
      4 = dict | frozendict
      5 = int | bool | float (numeric tower)
      6 = bytes (only compares equal to bytes/bytearray/memoryview, never to object.__eq__ types)
      7 = set | frozenset
      8 = identity-eq (object.__eq__ / type.__eq__: equal ONLY to self, never to 0..7 or other 8)
     -1 = unknown / custom __eq__ / bytearray (buffer-protocol objects can equal bytearray; fall back to CPython)
    """

    if obj == NONE_ADDR:
        return 0
    tp: ptr = PyObj(obj).ob_type
    if tp == UNICODE_TYPE_ADDR:
        return 1
    if tp == LIST_TYPE_ADDR:
        return 2
    if tp == TUPLE_TYPE_ADDR:
        return 3
    if tp in (DICT_TYPE_ADDR, FROZENDICT_TYPE_ADDR):
        return 4
    if tp in (INT_TYPE_ADDR, BOOL_TYPE_ADDR, FLOAT_TYPE_ADDR):
        return 5
    if tp == BYTES_TYPE_ADDR:
        return 6
    if tp in (SET_TYPE_ADDR, FROZENSET_TYPE_ADDR):
        return 7
    if is_identity_eq(obj):
        return 8
    return -1


# cpy: Objects/object.c:do_richcompare, Objects/listobject.c:list_richcompare_impl
# cpy: Objects/dictobject.c:dict_richcompare
@mir_inline
def poly_eq_inline(a: ptr, b: ptr) -> i32:
    """
    Fast pure-C polymorphic `a == b` returning `1` (equal), `0` (not equal), or `-1` (uncertain -> CPython).
    Callsite-specializable via `emit_inline(..., exact={'b': str})` etc.
    """

    if a == b:
        if a == NONE_ADDR:
            return 1
        ta_id: ptr = PyObj(a).ob_type
        if ta_id in (
            UNICODE_TYPE_ADDR,
            INT_TYPE_ADDR,
            BOOL_TYPE_ADDR,
            LIST_TYPE_ADDR,
            TUPLE_TYPE_ADDR,
            DICT_TYPE_ADDR,
            FROZENDICT_TYPE_ADDR,
            BYTES_TYPE_ADDR,
            BYTEARRAY_TYPE_ADDR,
            SET_TYPE_ADDR,
            FROZENSET_TYPE_ADDR,
        ):
            return 1
        if is_identity_eq(a):
            return 1
        return -1

    ta: ptr = PyObj(a).ob_type
    tb: ptr = PyObj(b).ob_type
    if ta == UNICODE_TYPE_ADDR and tb == UNICODE_TYPE_ADDR:
        return cpy.PyUnicode_Equal(a, b)

    if ta in (INT_TYPE_ADDR, BOOL_TYPE_ADDR) and tb in (INT_TYPE_ADDR, BOOL_TYPE_ADDR):
        buf_a: ptr = stack_alloc(8)
        buf_b: ptr = stack_alloc(8)
        if try_int64(a, buf_a) and try_int64(b, buf_b):
            return 1 if load_i64(buf_a) == load_i64(buf_b) else 0
        if try_uint64(a, buf_a) and try_uint64(b, buf_b):
            return 1 if load_u64(buf_a) == load_u64(buf_b) else 0
        return -1

    if ta == BYTES_TYPE_ADDR and tb == BYTES_TYPE_ADDR:
        nb: i64 = PyBytes(a).ob_size
        if nb != PyBytes(b).ob_size:
            return 0
        if nb == 0:
            return 1
        return 1 if cpy.memcmp(a + BYTES_SVAL_OFF, b + BYTES_SVAL_OFF, u64(nb)) == 0 else 0

    fa: i32 = _obj_eq_family(a)
    if fa < 0:
        return -1
    fb: i32 = _obj_eq_family(b)
    if fb < 0:
        return -1
    if fa != fb or fa == 8:
        return 0
    if fa == 2:
        sa: i64 = PyList(a).ob_size
        sb: i64 = PyList(b).ob_size
        if sa == 0 or sb == 0:
            return 1 if sa == sb else 0
    elif fa == 4:
        da: i64 = PyDict(a).ma_used
        db: i64 = PyDict(b).ma_used
        if da == 0 or db == 0:
            return 1 if da == db else 0
    return -1


# cpy: Objects/object.c:do_richcompare
@mir_fn
def ll_poly_eq_obj(a: ptr, b: ptr) -> i32:
    return poly_eq_inline(a, b)


# cpy: Objects/unicodeobject.c:PyUnicode_RichCompare, Objects/unicodeobject.c:PyUnicode_Equal
@mir_fn
def ll_poly_eq_str(a: ptr, s: ptr) -> i32:
    """Fast `a == s` where `s` is proven exact `str`."""

    if a == s:
        return 1
    if PyObj(a).ob_type == UNICODE_TYPE_ADDR:
        return cpy.PyUnicode_Equal(a, s)
    if _obj_eq_family(a) >= 0:
        return 0
    return -1


# cpy: Objects/object.c:do_richcompare
@mir_fn
def ll_poly_eq_none(a: ptr) -> i32:
    """Fast `a == None`."""

    if a == NONE_ADDR:
        return 1
    if _obj_eq_family(a) >= 0:
        return 0
    return -1


# cpy: Objects/listobject.c:list_richcompare_impl
@mir_fn
def ll_poly_eq_empty_list(a: ptr) -> i32:
    """Fast `a == []` without allocating `[]`."""

    if PyObj(a).ob_type == LIST_TYPE_ADDR:
        return 1 if PyList(a).ob_size == 0 else 0
    if _obj_eq_family(a) >= 0:
        return 0
    return -1


# cpy: Objects/dictobject.c:dict_richcompare, Objects/dictobject.c:dict_equal
@mir_fn
def ll_poly_eq_empty_dict(a: ptr) -> i32:
    """Fast `a == {}` (handles both `dict` and `frozendict`) without allocating `{}`."""

    tp: ptr = PyObj(a).ob_type
    if tp in (DICT_TYPE_ADDR, FROZENDICT_TYPE_ADDR):
        return 1 if PyDict(a).ma_used == 0 else 0
    if _obj_eq_family(a) >= 0:
        return 0
    return -1


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_pure_key_equal_d3', ll_pure_key_equal_d3)
    reg.register('ll_pure_key_equal_d2', ll_pure_key_equal_d2)
    reg.register('ll_pure_key_equal_d1', ll_pure_key_equal_d1)
    reg.register('ll_pure_key_equal_slow', ll_pure_key_equal_slow)
    reg.register('ll_tuple_eq', ll_tuple_eq)
    reg.register('ll_tuple2_eq', ll_tuple2_eq)
    reg.register('ll_poly_eq_obj', ll_poly_eq_obj)
    reg.register('ll_poly_eq_str', ll_poly_eq_str)
    reg.register('ll_poly_eq_none', ll_poly_eq_none)
    reg.register('ll_poly_eq_empty_list', ll_poly_eq_empty_list)
    reg.register('ll_poly_eq_empty_dict', ll_poly_eq_empty_dict)
