"""
Pure-Python MIR intrinsics for pure-key `dict`, `set`, `frozenset`, `str`/`tuple` membership & equality, managed
instance dicts, and planned `STORE_ATTR` inline-value/slot stores.

Replaces ~1,900 lines (24 C++ helpers) from `paal/_rt/helpers.cc` with type-checked pure-Python AST->MIR stubs that
also specialize by key type (`str`, `int`, general), pass `tid` in a register for inline biased refcounting, and
bypass `PyObject_Hash` for cached `str` hashes and compact `int` keys.
"""
import ctypes

from ...cpy.layout import lru_cache_layout
from ...symbols import cpython_symbol_addr
from ..compiler import StubRegistry
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import PyBytes
from ..layouts import PyDict
from ..layouts import PyDictKeys
from ..layouts import PyDictValues
from ..layouts import PyList
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PySet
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
from ..types import atomic_load_u64_acquire
from ..types import atomic_store_i8_relaxed
from ..types import atomic_store_i16_relaxed
from ..types import atomic_store_i32_relaxed
from ..types import atomic_store_i64_relaxed
from ..types import atomic_store_ptr_release
from ..types import atomic_store_u8_release
from ..types import atomic_store_u64_release
from ..types import bool_
from ..types import call_ptr
from ..types import casb
from ..types import cpy
from ..types import decref
from ..types import i8
from ..types import i16
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import likely
from ..types import load_i8
from ..types import load_i16
from ..types import load_i32
from ..types import load_i64
from ..types import load_ptr
from ..types import load_sr
from ..types import load_u8
from ..types import load_u32
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import mutex_trylock
from ..types import mutex_unlock
from ..types import ptr
from ..types import sr
from ..types import sr_as_obj_borrow
from ..types import sr_as_obj_steal
from ..types import sr_close
from ..types import sr_new
from ..types import sr_steal
from ..types import sr_try_new_compare_strong
from ..types import stack_alloc
from ..types import store_i32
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
from .containers import SMALL_INT_NEG
from .containers import SMALL_INT_SPAN
from .containers import SMALL_INT_STRIDE
from .containers import SMALL_INT_ZERO_ADDR
from .containers import box_int_freelist_inline
from .ints import try_int64
from .ints import try_uint64
from .runtime import paal_sr_as_object_steal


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
TPFLAGS_MANAGED_DICT: int = ROTE['tpflags_managed_dict']
TPFLAGS_INLINE_VALUES: int = ROTE['tpflags_inline_values']
TPFLAGS_HEAPTYPE: int = ROTE['tpflags_heaptype']
HEAPTYPE_CACHED_KEYS_OFF: int = ROTE['heaptype_cached_keys_offset']
GENERIC_GETATTR_ADDR: int = cpython_symbol_addr('PyObject_GenericGetAttr')
GC_BITS_DEFERRED: int = OBJ.gc_bits_deferred

# 1024-entry cache-line-aligned (64-byte) seqlock cache for `ll_resolve_method`:
# layout per entry (8 x u64): [seq, wlock_u8, keys, name, (keys_ver<<32)|tp_ver, tp, fn, pad]
_ABSENT_KEY_CACHE = (ctypes.c_uint64 * (1024 * 8))()
ABSENT_KEY_CACHE_ADDR: int = ctypes.addressof(_ABSENT_KEY_CACHE)
ABSENT_KEY_HASH_MULT: int = 0x9E3779B97F4A7C15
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

_LRU_LAY = lru_cache_layout()
LRU_CACHE_DICT_OFF: int = _LRU_LAY.cache_offset
LRU_CACHE_HITS_OFF: int = _LRU_LAY.hits_offset

_TUPLE_XXP1: int = 11400714785074694791
_TUPLE_XXP2: int = 14029467366897019727
_TUPLE_XXP5: int = 2870177450012600261
_TUPLE_LEN2_MIX: int = 2 ^ (_TUPLE_XXP5 ^ 3527539)
_TUPLE_HASH_NEG1_FIX: int = 1546275796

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


TSTATE_INTERP_OFF: int = LL['tstate_interp_offset']
INTERP_THREADS_HEAD_OFF: int = LL['interp_threads_head_offset']
INTERP_THREADS_HEAD_ADDR: int = LL['interp_threads_head_addr']
ST_HEAD_ADDR: int = LL['st_head_addr']
DICTVALUES_SIZE_OFF: int = LL['dictvalues_size_offset']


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


# cpy: Objects/typeobject.c:object_richcompare, Python/pyhash.c:PyObject_GenericHash
@mir_inline
def is_identity_key(obj: ptr) -> bool_:
    tp: ptr = PyObj(obj).ob_type
    if tp == TYPE_TYPE_ADDR:
        return True
    t = PyType(tp)
    if (
            (t.tp_flags & TPFLAGS_TYPE_SUBCLASS) != 0
            and t.tp_hash == TYPE_TP_HASH
            and t.tp_richcompare == TYPE_TP_RICHCOMPARE
    ):
        return True

    return t.tp_hash == BASEOBJECT_TP_HASH and t.tp_richcompare == BASEOBJECT_TP_RICHCOMPARE


# cpy: Objects/longobject.c:long_hash, Objects/longobject.c:long_richcompare
@mir_inline
def is_plain_int_key(obj: ptr) -> bool_:
    tp: ptr = PyObj(obj).ob_type
    if tp in (INT_TYPE_ADDR, BOOL_TYPE_ADDR):
        return True
    t = PyType(tp)
    return (
        (t.tp_flags & TPFLAGS_LONG_SUBCLASS) != 0
        and t.tp_hash == LONG_TP_HASH
        and t.tp_richcompare == LONG_TP_RICHCOMPARE
    )


# cpy: none (PAAL no-finalizer pure-builtin type predicate)
@mir_inline
def is_nofin_pure(k: ptr) -> bool_:
    tp: ptr = PyObj(k).ob_type
    return tp in (INT_TYPE_ADDR, UNICODE_TYPE_ADDR, BYTES_TYPE_ADDR, BOOL_TYPE_ADDR) or k == NONE_ADDR


# cpy: none (PAAL pure-key leaf type predicate)
@mir_inline
def is_pure_key_leaf(key: ptr) -> bool_:
    tp: ptr = PyObj(key).ob_type
    if tp in (INT_TYPE_ADDR, UNICODE_TYPE_ADDR, BYTES_TYPE_ADDR, BOOL_TYPE_ADDR) or key == NONE_ADDR:
        return True
    return is_plain_int_key(key) or is_identity_key(key)


# cpy: none (PAAL depth-2 pure-key tuple validator)
@mir_fn
def ll_is_pure_key_tuple_d2(key: ptr) -> i32:
    # Tuple at depth 2: elements must all be pure leaves (depth 3 refuses nested tuples).
    t = PyTuple(key)
    n: i64 = t.ob_size
    if n > 8:
        return 0
    i: i64 = 0
    while i < n:
        if not is_pure_key_leaf(t.ob_item[i]):
            return 0
        i += 1

    return 1


# cpy: none (PAAL depth-1 pure-key tuple validator)
@mir_fn
def ll_is_pure_key_tuple_d1(key: ptr) -> i32:
    t = PyTuple(key)
    n: i64 = t.ob_size
    if n > 8:
        return 0
    i: i64 = 0
    while i < n:
        el: ptr = t.ob_item[i]
        if not is_pure_key_leaf(el):
            if PyObj(el).ob_type != TUPLE_TYPE_ADDR or stub_call(ll_is_pure_key_tuple_d2, el) == 0:
                return 0

        i += 1

    return 1


# cpy: none (PAAL depth-0 pure-key tuple validator)
@mir_fn
def ll_is_pure_key_tuple(key: ptr) -> i32:
    t = PyTuple(key)
    n: i64 = t.ob_size
    if n > 8:
        return 0
    i: i64 = 0
    while i < n:
        el: ptr = t.ob_item[i]
        if not is_pure_key_leaf(el):
            if PyObj(el).ob_type != TUPLE_TYPE_ADDR or stub_call(ll_is_pure_key_tuple_d1, el) == 0:
                return 0

        i += 1

    return 1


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
# Tuple equality stubs (`paal_tuple_eq`, `paal_tuple2_eq`)


# cpy: Objects/tupleobject.c:tuple_richcompare
@mir_fn
def paal_tuple_eq(a: ptr, b: ptr) -> i32:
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
def paal_tuple2_eq(a0: ptr, a1: ptr, rhs: ptr) -> i32:
    tr = PyTuple(rhs)
    if tr.ob_size != 2:
        return 0
    eq0: i32 = pure_key_equal(a0, tr.ob_item[0])
    if eq0 <= 0:
        return eq0
    return pure_key_equal(a1, tr.ob_item[1])


##
# Dict probe helpers (owned fast path + shared QSBR + locked fallback)


# cpy: Objects/dictobject.c:unicodekeys_lookup_unicode, Objects/dictobject.c:_Py_dict_lookup
@mir_inline
def dict_probe_unicode_owned(
        keys: ptr,
        values: ptr,
        key: ptr,
        h: i64,
        out_val: ptr,
        tid: u64,
) -> i32:
    mask: u64 = (u64(1) << u64(PyDictKeys(keys).dk_log2_size)) - 1
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    entries: ptr = dictkeys_entries(keys)
    while True:
        ix: i64 = dictkeys_get_index(keys, i)
        if ix >= 0:
            ep: ptr = entries + ix * DICT_UNICODE_ENTRY_SIZE
            ek: ptr = load_ptr(ep, DICT_UNICODE_ENTRY_KEY_OFF)
            match: bool_ = ek == key
            if not match and ek != NULL and PyUnicode(ek).hash == h:
                match = cpy.PyUnicode_Equal(ek, key) != 0

            if match:
                v: ptr = load_ptr(values, DICTVALUES_VALUES_OFF + ix * 8) if values != NULL else load_ptr(
                    ep, DICT_UNICODE_ENTRY_VAL_OFF,
                )
                if v != NULL:
                    if out_val != NULL:
                        incref(v, tid)
                        store_ptr(out_val, v)

                    return 1

                return 0

        elif ix == DKIX_EMPTY:
            return 0

        perturb >>= 5
        i = mask & (i * 5 + perturb + 1)


# cpy: Objects/dictobject.c:dictkeys_generic_lookup, Objects/dictobject.c:_Py_dict_lookup
@mir_inline
def dict_probe_general_owned(key_kind: i32, keys: ptr, key: ptr, h: i64, out_val: ptr, tid: u64) -> i32:
    mask: u64 = (u64(1) << u64(PyDictKeys(keys).dk_log2_size)) - 1
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    entries: ptr = dictkeys_entries(keys)
    while True:
        ix: i64 = dictkeys_get_index(keys, i)
        if ix >= 0:
            ep: ptr = entries + ix * DICT_KEY_ENTRY_SIZE
            ek: ptr = load_ptr(ep, DICT_KEY_ENTRY_KEY_OFF)
            if ek == key:
                v0: ptr = load_ptr(ep, DICT_KEY_ENTRY_VAL_OFF)
                if v0 != NULL:
                    if out_val != NULL:
                        incref(v0, tid)
                        store_ptr(out_val, v0)

                    return 1

                return 0

            if load_i64(ep, DICT_KEY_ENTRY_HASH_OFF) == h and ek != NULL:
                eq: i32 = pure_key_equal_k(key_kind, ek, key)
                if eq == 1:
                    v1: ptr = load_ptr(ep, DICT_KEY_ENTRY_VAL_OFF)
                    if v1 != NULL:
                        if out_val != NULL:
                            incref(v1, tid)
                            store_ptr(out_val, v1)

                        return 1

                    return 0

                if eq < 0:
                    return -1

        elif ix == DKIX_EMPTY:
            return 0

        perturb >>= 5
        i = mask & (i * 5 + perturb + 1)


# cpy: Objects/dictobject.c:_Py_dict_lookup_threadsafe
# cpy: Objects/dictobject.c:unicodekeys_lookup_unicode_threadsafe
# cpy: Objects/dictobject.c:dictkeys_generic_lookup_threadsafe
@mir_fn
def ll_dict_probe_shared(mp_ptr: ptr, key: ptr, h: i64, is_str: i32, out_val: ptr, tid: u64) -> i32:
    # Returns 1=hit, 0=miss, -1=uncertain, -2=retry under lock.
    dk: ptr = atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF)
    kind: u8 = PyDictKeys(dk).dk_kind
    if kind == DICT_KEYS_UNICODE:
        if is_str == 0:
            return 0 if dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF) else -2
        mask: u64 = (u64(1) << u64(PyDictKeys(dk).dk_log2_size)) - 1
        perturb: u64 = u64(h)
        i: u64 = perturb & mask
        entries: ptr = dictkeys_entries(dk)
        while True:
            ix: i64 = dictkeys_get_index(dk, i)
            if ix >= 0:
                ep: ptr = entries + ix * DICT_UNICODE_ENTRY_SIZE
                kslot: ptr = ep + DICT_UNICODE_ENTRY_KEY_OFF
                ek: ptr = atomic_load_ptr_acquire(kslot)
                match: bool_ = False
                if ek == key:
                    match = True

                elif ek != NULL:
                    if PyObj(ek).ob_ref_local == IMMORTAL_LOCAL:
                        match = PyUnicode(ek).hash == h and cpy.PyUnicode_Equal(ek, key) != 0
                    else:
                        taken_k: ptr = sr_try_new_compare_strong(kslot, ek, tid)
                        if unlikely(taken_k == NULL):
                            return -2
                        match = PyUnicode(taken_k).hash == h and cpy.PyUnicode_Equal(taken_k, key) != 0
                        decref(taken_k, tid)

                if match:
                    vslot: ptr = ep + DICT_UNICODE_ENTRY_VAL_OFF
                    if out_val != NULL:
                        vraw: ptr = atomic_load_ptr_acquire(vslot)
                        if vraw == NULL:
                            return 0 if dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF) else -2
                        v: ptr = sr_try_new_compare_strong(vslot, vraw, tid)
                        if unlikely(v == NULL):
                            if (
                                    atomic_load_ptr_acquire(vslot) == NULL
                                    and dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF)
                            ):
                                return 0

                            return -2

                        if unlikely(dk != atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF)):
                            decref(v, tid)
                            return -2

                        store_ptr(out_val, v)
                        return 1

                    vcheck: ptr = atomic_load_ptr_acquire(vslot)
                    if unlikely(dk != atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF)):
                        return -2
                    return 1 if vcheck != NULL else 0

            elif ix == DKIX_EMPTY:
                return 0 if dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF) else -2

            perturb >>= 5
            i = mask & (i * 5 + perturb + 1)

    if kind == DICT_KEYS_GENERAL:
        gmask: u64 = (u64(1) << u64(PyDictKeys(dk).dk_log2_size)) - 1
        gperturb: u64 = u64(h)
        gi: u64 = gperturb & gmask
        gentries: ptr = dictkeys_entries(dk)
        while True:
            gix: i64 = dictkeys_get_index(dk, gi)
            if gix >= 0:
                gep: ptr = gentries + gix * DICT_KEY_ENTRY_SIZE
                gkslot: ptr = gep + DICT_KEY_ENTRY_KEY_OFF
                gek: ptr = atomic_load_ptr_acquire(gkslot)
                gmatch: bool_ = False
                if gek == key:
                    gmatch = True

                elif gek != NULL and atomic_load_i64_relaxed(gep, DICT_KEY_ENTRY_HASH_OFF) == h:
                    eq: i32 = 0
                    if PyObj(gek).ob_ref_local == IMMORTAL_LOCAL:
                        eq = pure_key_equal(gek, key)
                    else:
                        gtaken_k: ptr = sr_try_new_compare_strong(gkslot, gek, tid)
                        if unlikely(gtaken_k == NULL):
                            return -2
                        eq = pure_key_equal(gtaken_k, key)
                        decref(gtaken_k, tid)

                    if eq < 0:
                        return -1
                    gmatch = eq == 1

                if gmatch:
                    gvslot: ptr = gep + DICT_KEY_ENTRY_VAL_OFF
                    if out_val != NULL:
                        gvraw: ptr = atomic_load_ptr_acquire(gvslot)
                        if gvraw == NULL:
                            return 0 if dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF) else -2
                        gv: ptr = sr_try_new_compare_strong(gvslot, gvraw, tid)
                        if unlikely(gv == NULL):
                            if (
                                    atomic_load_ptr_acquire(gvslot) == NULL
                                    and dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF)
                            ):
                                return 0

                            return -2

                        if unlikely(dk != atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF)):
                            decref(gv, tid)
                            return -2

                        store_ptr(out_val, gv)
                        return 1

                    gvcheck: ptr = atomic_load_ptr_acquire(gvslot)
                    if unlikely(dk != atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF)):
                        return -2
                    return 1 if gvcheck != NULL else 0

            elif gix == DKIX_EMPTY:
                return 0 if dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF) else -2

            gperturb >>= 5
            gi = gmask & (gi * 5 + gperturb + 1)

    if kind == DICT_KEYS_SPLIT and is_str == 0:
        return 0 if dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF) else -2
    return -2


# cpy: Objects/dictobject.c:_PyDict_GetItemRef_KnownHash_LockHeld, Objects/dictobject.c:_Py_dict_lookup
@mir_fn
def ll_dict_probe_locked(dict_obj: ptr, key: ptr, h: i64, is_str: i32, out_val: ptr, tid: u64) -> i32:
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, dict_obj)
    mp = PyDict(dict_obj)
    status: i32 = -1
    found_buf: ptr = stack_alloc(8)
    store_ptr(found_buf, NULL)
    if mp.ma_used == 0:
        status = 0
    else:
        keys: ptr = mp.ma_keys
        kind: u8 = PyDictKeys(keys).dk_kind
        if kind in (DICT_KEYS_UNICODE, DICT_KEYS_SPLIT):
            if is_str == 0:
                status = 0
            else:
                rc: i32 = cpy.PyDict_GetItemRef_KnownHash_LockHeld(dict_obj, key, h, found_buf)
                if rc == 1:
                    status = 1

                elif rc == 0:
                    status = 0

        elif kind == DICT_KEYS_GENERAL:
            status = dict_probe_general_owned(KEY_ANY, keys, key, h, found_buf, tid)

    cpy.PyCriticalSection_End(cs)
    if status == 1:
        found: ptr = load_ptr(found_buf)
        if out_val != NULL:
            store_ptr(out_val, found)

        elif found != NULL:
            decref(found, tid)

    return status


# cpy: Objects/dictobject.c:_Py_dict_lookup, Objects/dictobject.c:_Py_dict_lookup_threadsafe
@mir_inline
def dict_probe_dispatch(key_kind: i32, dict_obj: ptr, key: ptr, h: i64, is_str: i32, out_val: ptr, tid: u64) -> i32:
    mp = PyDict(dict_obj)
    if is_dict_lockfree(dict_obj, tid):
        if mp.ma_used == 0:
            return 0
        keys: ptr = mp.ma_keys
        kind: u8 = PyDictKeys(keys).dk_kind
        if kind == DICT_KEYS_UNICODE:
            if is_str == 0:
                return 0
            return dict_probe_unicode_owned(keys, NULL, key, h, out_val, tid)

        if kind == DICT_KEYS_SPLIT:
            if is_str == 0:
                return 0
            if mp.ob_type != FROZENDICT_TYPE_ADDR and _st_fast_global():
                vals: ptr = mp.ma_values
                if vals != NULL:
                    return dict_probe_unicode_owned(keys, vals, key, h, out_val, tid)

        elif kind == DICT_KEYS_GENERAL:
            return dict_probe_general_owned(key_kind, keys, key, h, out_val, tid)

    elif mp.ob_tid == tid or (mp.ob_gc_bits & GC_BITS_SHARED) != 0:
        rc: i32 = stub_call(ll_dict_probe_shared, dict_obj, key, h, is_str, out_val, tid)
        if rc != -2:
            return rc

    return stub_call(ll_dict_probe_locked, dict_obj, key, h, is_str, out_val, tid)


# cpy: Objects/dictobject.c:lookup_threadsafe_unicode, Objects/dictobject.c:unicodekeys_lookup_unicode
@mir_inline
def dict_probe0_str_inline(dict_obj: ptr, key: ptr, h: i64, tid: u64) -> ptr:
    # Fast inline probe-0 lookup for exact `str` keys: returns owned `v`, `NULL` (guaranteed miss), or `ptr(1)` (slow).
    if unlikely(h == -1):
        return ptr(1)

    mp = PyDict(dict_obj)
    owned: bool_ = is_dict_lockfree(dict_obj, tid)
    if owned:
        if mp.ma_used == 0:
            return NULL
    elif mp.ob_tid != tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0:
        return ptr(1)

    dk: ptr = atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)
    if unlikely(PyDictKeys(dk).dk_kind != DICT_KEYS_UNICODE):
        return ptr(1)

    log2: u8 = PyDictKeys(dk).dk_log2_size
    if unlikely(log2 >= 16):
        return ptr(1)

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = i64(load_i8(idx_base, i64(i))) if log2 < 8 else i64(load_i16(idx_base, i64(i) * 2))
    if ix < 0:
        if ix == DKIX_EMPTY and (owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
            return NULL
        return ptr(1)

    ep: ptr = dictkeys_entries(dk) + ix * DICT_UNICODE_ENTRY_SIZE
    ek: ptr = atomic_load_ptr_acquire(ep + DICT_UNICODE_ENTRY_KEY_OFF)
    if ek != key:
        return ptr(1)

    vslot: ptr = ep + DICT_UNICODE_ENTRY_VAL_OFF
    if owned:
        vo: ptr = load_ptr(vslot)
        if vo == NULL:
            return NULL
        incref(vo, tid)
        return vo

    vraw: ptr = atomic_load_ptr_acquire(vslot)
    if vraw == NULL:
        return NULL if dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF) else ptr(1)
    v: ptr = sr_try_new_compare_strong(vslot, vraw, tid)
    if unlikely(v == NULL):
        return ptr(1)
    if unlikely(dk != atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
        decref(v, tid)
        return ptr(1)
    return v


# cpy: Objects/dictobject.c:_Py_dict_lookup_threadsafe, Objects/dictobject.c:dictkeys_generic_lookup
@mir_inline
def dict_probe0_gen_inline(dict_obj: ptr, key: ptr, h: i64, is_int: i32, tid: u64) -> ptr:
    # Fast inline probe-0 lookup for non-str (`int`/`type`) keys: owned `v`, `NULL` (miss), or `ptr(1)` (slow).
    if unlikely(h == -1):
        return ptr(1)

    mp = PyDict(dict_obj)
    owned: bool_ = is_dict_lockfree(dict_obj, tid)
    if owned:
        if mp.ma_used == 0:
            return NULL
    elif mp.ob_tid != tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0:
        return ptr(1)

    dk: ptr = atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)
    kind: u8 = PyDictKeys(dk).dk_kind
    if kind == DICT_KEYS_UNICODE:
        if owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF):
            return NULL
        return ptr(1)

    if unlikely(kind != DICT_KEYS_GENERAL):
        return ptr(1)

    log2: u8 = PyDictKeys(dk).dk_log2_size
    if unlikely(log2 >= 16):
        return ptr(1)

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = i64(load_i8(idx_base, i64(i))) if log2 < 8 else i64(load_i16(idx_base, i64(i) * 2))
    if ix < 0:
        if ix == DKIX_EMPTY and (owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
            return NULL
        return ptr(1)

    gep: ptr = dictkeys_entries(dk) + ix * DICT_KEY_ENTRY_SIZE
    gek: ptr = atomic_load_ptr_acquire(gep + DICT_KEY_ENTRY_KEY_OFF)
    if gek != key:
        if (
                not owned or is_int == 0 or gek == NULL or
                load_i64(gep, DICT_KEY_ENTRY_HASH_OFF) != h or
                PyObj(gek).ob_type != INT_TYPE_ADDR
        ):
            return ptr(1)

        tk: u64 = PyLong(key).lv_tag
        if PyLong(gek).lv_tag != tk:
            return ptr(1)
        nd: u64 = tk >> LONG_NON_SIZE_BITS
        if nd == 1:
            if PyLong(gek).ob_digit[0] != PyLong(key).ob_digit[0]:
                return ptr(1)

        elif nd == 2:
            if (
                    PyLong(gek).ob_digit[0] != PyLong(key).ob_digit[0] or
                    PyLong(gek).ob_digit[1] != PyLong(key).ob_digit[1]
            ):
                return ptr(1)

        elif nd != 0:
            return ptr(1)

    vslot: ptr = gep + DICT_KEY_ENTRY_VAL_OFF
    if owned:
        vo: ptr = load_ptr(vslot)
        if vo == NULL:
            return NULL
        incref(vo, tid)
        return vo

    vraw: ptr = atomic_load_ptr_acquire(vslot)
    if vraw == NULL:
        return NULL if dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF) else ptr(1)
    v: ptr = sr_try_new_compare_strong(vslot, vraw, tid)
    if unlikely(v == NULL):
        return ptr(1)
    if unlikely(dk != atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
        decref(v, tid)
        return ptr(1)
    return v


# cpy: Objects/dictobject.c:_PyDict_Contains_KnownHash
# cpy: Objects/dictobject.c:unicodekeys_lookup_unicode_threadsafe
@mir_inline
def dict_probe0_contains_str_inline(dict_obj: ptr, key: ptr, h: i64, tid: u64) -> i32:
    if unlikely(h == -1):
        return -1

    mp = PyDict(dict_obj)
    owned: bool_ = is_dict_lockfree(dict_obj, tid)
    if owned:
        if mp.ma_used == 0:
            return 0
    elif mp.ob_tid != tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0:
        return -1

    dk: ptr = atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)
    if unlikely(PyDictKeys(dk).dk_kind != DICT_KEYS_UNICODE):
        return -1

    log2: u8 = PyDictKeys(dk).dk_log2_size
    if unlikely(log2 >= 16):
        return -1

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = i64(load_i8(idx_base, i64(i))) if log2 < 8 else i64(load_i16(idx_base, i64(i) * 2))
    if ix < 0:
        if ix == DKIX_EMPTY and (owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
            return 0
        return -1

    ep: ptr = dictkeys_entries(dk) + ix * DICT_UNICODE_ENTRY_SIZE
    ek: ptr = atomic_load_ptr_acquire(ep + DICT_UNICODE_ENTRY_KEY_OFF)
    if ek != key:
        return -1

    vraw: ptr = atomic_load_ptr_acquire(ep + DICT_UNICODE_ENTRY_VAL_OFF)
    if not owned and unlikely(dk != atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
        return -1
    return 1 if vraw != NULL else 0


# cpy: Objects/dictobject.c:_PyDict_Contains_KnownHash
# cpy: Objects/dictobject.c:dictkeys_generic_lookup_threadsafe
@mir_inline
def dict_probe0_contains_gen_inline(dict_obj: ptr, key: ptr, h: i64, is_int: i32, tid: u64) -> i32:
    if unlikely(h == -1):
        return -1

    mp = PyDict(dict_obj)
    owned: bool_ = is_dict_lockfree(dict_obj, tid)
    if owned:
        if mp.ma_used == 0:
            return 0
    elif mp.ob_tid != tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0:
        return -1

    dk: ptr = atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)
    kind: u8 = PyDictKeys(dk).dk_kind
    if kind == DICT_KEYS_UNICODE:
        if owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF):
            return 0
        return -1

    if unlikely(kind != DICT_KEYS_GENERAL):
        return -1

    log2: u8 = PyDictKeys(dk).dk_log2_size
    if unlikely(log2 >= 16):
        return -1

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = i64(load_i8(idx_base, i64(i))) if log2 < 8 else i64(load_i16(idx_base, i64(i) * 2))
    if ix < 0:
        if ix == DKIX_EMPTY and (owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
            return 0
        return -1

    gep: ptr = dictkeys_entries(dk) + ix * DICT_KEY_ENTRY_SIZE
    gek: ptr = atomic_load_ptr_acquire(gep + DICT_KEY_ENTRY_KEY_OFF)
    if gek != key:
        if (
                not owned or is_int == 0 or gek == NULL or
                load_i64(gep, DICT_KEY_ENTRY_HASH_OFF) != h or
                PyObj(gek).ob_type != INT_TYPE_ADDR
        ):
            return -1

        tk: u64 = PyLong(key).lv_tag
        if PyLong(gek).lv_tag != tk:
            return -1
        nd: u64 = tk >> LONG_NON_SIZE_BITS
        if nd == 1:
            if PyLong(gek).ob_digit[0] != PyLong(key).ob_digit[0]:
                return -1

        elif nd == 2:
            if (
                    PyLong(gek).ob_digit[0] != PyLong(key).ob_digit[0] or
                    PyLong(gek).ob_digit[1] != PyLong(key).ob_digit[1]
            ):
                return -1

        elif nd != 0:
            return -1

    vraw: ptr = atomic_load_ptr_acquire(gep + DICT_KEY_ENTRY_VAL_OFF)
    if not owned and unlikely(dk != atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
        return -1
    return 1 if vraw != NULL else 0


# cpy: Objects/dictobject.c:_PyDict_Subscript
@mir_fn
def ll_dict_get_exact(key_kind: i32, dict_obj: ptr, key: ptr, tid: u64) -> ptr:
    vbuf: ptr = stack_alloc(8)
    rc: i32 = 0
    if key_kind == KEY_STR:
        rc = dict_probe_dispatch(KEY_STR, dict_obj, key, str_hash_fast(key), 1, vbuf, tid)

    elif key_kind == KEY_INT:
        rc = dict_probe_dispatch(KEY_INT, dict_obj, key, compact_int_hash_fast(key), 0, vbuf, tid)

    else:
        hbuf: ptr = stack_alloc(8)
        sbuf: ptr = stack_alloc(4)
        if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
            return NULL
        rc = dict_probe_dispatch(KEY_ANY, dict_obj, key, load_i64(hbuf), load_i32(sbuf), vbuf, tid)

    return load_ptr(vbuf) if rc == 1 else NULL


# cpy: Objects/dictobject.c:_PyDict_SubscriptKnownHash
@mir_fn
def ll_dict_get_exact_kh(key_kind: i32, dict_obj: ptr, key: ptr, h: i64, tid: u64) -> ptr:
    vbuf: ptr = stack_alloc(8)
    rc: i32 = dict_probe_dispatch(key_kind, dict_obj, key, h, 1 if key_kind == KEY_STR else 0, vbuf, tid)
    return load_ptr(vbuf) if rc == 1 else NULL


# cpy: Objects/dictobject.c:PyDict_GetItemRef
@mir_fn
def ll_dict_get_status(key_kind: i32, dict_obj: ptr, key: ptr, tid: u64) -> ptr:
    vbuf: ptr = stack_alloc(8)
    rc: i32 = 0
    if key_kind == KEY_STR:
        rc = dict_probe_dispatch(KEY_STR, dict_obj, key, str_hash_fast(key), 1, vbuf, tid)

    elif key_kind == KEY_INT:
        rc = dict_probe_dispatch(KEY_INT, dict_obj, key, compact_int_hash_fast(key), 0, vbuf, tid)

    else:
        hbuf: ptr = stack_alloc(8)
        sbuf: ptr = stack_alloc(4)
        if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
            return ptr(1)
        rc = dict_probe_dispatch(KEY_ANY, dict_obj, key, load_i64(hbuf), load_i32(sbuf), vbuf, tid)

    if rc == 1:
        return load_ptr(vbuf)
    if rc == 0:
        return NULL
    return ptr(1)


# cpy: Objects/dictobject.c:_PyDict_GetItemRef_KnownHash
@mir_fn
def ll_dict_get_status_kh(key_kind: i32, dict_obj: ptr, key: ptr, h: i64, tid: u64) -> ptr:
    vbuf: ptr = stack_alloc(8)
    rc: i32 = dict_probe_dispatch(key_kind, dict_obj, key, h, 1 if key_kind == KEY_STR else 0, vbuf, tid)
    if rc == 1:
        return load_ptr(vbuf)
    if rc == 0:
        return NULL
    return ptr(1)


# cpy: Objects/dictobject.c:dict_get_impl
@mir_fn
def ll_dict_get_default(key_kind: i32, dict_obj: ptr, key: ptr, default: ptr, tid: u64) -> ptr:
    vbuf: ptr = stack_alloc(8)
    rc: i32 = 0
    if key_kind == KEY_STR:
        rc = dict_probe_dispatch(KEY_STR, dict_obj, key, str_hash_fast(key), 1, vbuf, tid)

    elif key_kind == KEY_INT:
        rc = dict_probe_dispatch(KEY_INT, dict_obj, key, compact_int_hash_fast(key), 0, vbuf, tid)

    else:
        hbuf: ptr = stack_alloc(8)
        sbuf: ptr = stack_alloc(4)
        if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
            return NULL
        rc = dict_probe_dispatch(KEY_ANY, dict_obj, key, load_i64(hbuf), load_i32(sbuf), vbuf, tid)

    if rc == 1:
        return load_ptr(vbuf)

    if rc == 0:
        incref(default, tid)
        return default

    return NULL


# cpy: Objects/dictobject.c:dict_get_impl, Objects/dictobject.c:_PyDict_GetItemRef_KnownHash
@mir_fn
def ll_dict_get_default_kh(key_kind: i32, dict_obj: ptr, key: ptr, h: i64, default: ptr, tid: u64) -> ptr:
    vbuf: ptr = stack_alloc(8)
    rc: i32 = dict_probe_dispatch(key_kind, dict_obj, key, h, 1 if key_kind == KEY_STR else 0, vbuf, tid)
    if rc == 1:
        return load_ptr(vbuf)

    if rc == 0:
        incref(default, tid)
        return default

    return NULL


# cpy: Objects/dictobject.c:dict_contains
@mir_fn
def ll_contains_dict_exact(key_kind: i32, dict_obj: ptr, key: ptr, tid: u64) -> i32:
    if key_kind == KEY_STR:
        return dict_probe_dispatch(KEY_STR, dict_obj, key, str_hash_fast(key), 1, NULL, tid)
    if key_kind == KEY_INT:
        return dict_probe_dispatch(KEY_INT, dict_obj, key, compact_int_hash_fast(key), 0, NULL, tid)
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return -1
    return dict_probe_dispatch(KEY_ANY, dict_obj, key, load_i64(hbuf), load_i32(sbuf), NULL, tid)


# cpy: Objects/dictobject.c:_PyDict_Contains_KnownHash
@mir_fn
def ll_contains_dict_exact_kh(key_kind: i32, dict_obj: ptr, key: ptr, h: i64, tid: u64) -> i32:
    return dict_probe_dispatch(key_kind, dict_obj, key, h, 1 if key_kind == KEY_STR else 0, NULL, tid)


# cpy: Objects/dictobject.c:_PyDict_Pop_KnownHash, Objects/dictobject.c:delitem_common
@mir_inline
def dict_pop_dispatch(key_kind: i32, dict_obj: ptr, key: ptr, h: i64, is_str: i32, default: ptr, tid: u64) -> ptr:
    mp = PyDict(dict_obj)
    owned: bool_ = mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(dict_obj, tid)
    if not owned:
        if unlikely(not mutex_trylock(dict_obj)):
            return NULL

    if unlikely((mp.ma_watcher_tag & DICT_WATCHER_MASK) != 0 or mp.ma_values != NULL):
        if not owned:
            mutex_unlock(dict_obj)
        return NULL

    if mp.ma_used == 0:
        if not owned:
            mutex_unlock(dict_obj)
        if default != NULL:
            incref(default, tid)
        return default

    keys: ptr = mp.ma_keys
    dk = PyDictKeys(keys)
    if unlikely(dk.dk_refcnt != 1):
        if not owned:
            mutex_unlock(dict_obj)
        return NULL
    kind: u8 = dk.dk_kind
    if kind == DICT_KEYS_UNICODE:
        if is_str == 0:
            if not owned:
                mutex_unlock(dict_obj)
            if default != NULL:
                incref(default, tid)
            return default

        mask: u64 = (u64(1) << u64(dk.dk_log2_size)) - 1
        perturb: u64 = u64(h)
        i: u64 = perturb & mask
        entries: ptr = dictkeys_entries(keys)
        while True:
            ix: i64 = dictkeys_get_index(keys, i)
            if ix >= 0:
                ep: ptr = entries + ix * DICT_UNICODE_ENTRY_SIZE
                ek: ptr = load_ptr(ep, DICT_UNICODE_ENTRY_KEY_OFF)
                match: bool_ = ek == key
                if not match and ek != NULL and PyUnicode(ek).hash == h:
                    match = cpy.PyUnicode_Equal(ek, key) != 0

                if match:
                    old_v: ptr = load_ptr(ep, DICT_UNICODE_ENTRY_VAL_OFF)
                    if old_v == NULL:
                        if not owned:
                            mutex_unlock(dict_obj)
                        if default != NULL:
                            incref(default, tid)
                        return default

                    if not owned:
                        # Only delete directly on thread-local dicts (no concurrent lock-free readers);
                        # truly cross-thread shared dicts fall back to CPython for QSBR-safe key retirement.
                        if unlikely(not is_dict_unshared_locked(dict_obj, tid)):
                            mutex_unlock(dict_obj)
                            return NULL
                        dictkeys_set_index(keys, i, DKIX_DUMMY)
                        atomic_store_ptr_release(ep + DICT_UNICODE_ENTRY_VAL_OFF, NULL)
                        atomic_store_ptr_release(ep + DICT_UNICODE_ENTRY_KEY_OFF, NULL)
                        mp.ma_used = mp.ma_used - 1
                        dk.dk_version = u32(0)
                        mutex_unlock(dict_obj)
                        decref(ek, tid)
                        return old_v

                    dictkeys_set_index(keys, i, DKIX_DUMMY)
                    store_ptr(ep, DICT_UNICODE_ENTRY_KEY_OFF, NULL)
                    store_ptr(ep, DICT_UNICODE_ENTRY_VAL_OFF, NULL)
                    mp.ma_used = mp.ma_used - 1
                    dk.dk_version = u32(0)
                    decref(ek, tid)
                    return old_v

            elif ix == DKIX_EMPTY:
                if not owned:
                    mutex_unlock(dict_obj)
                if default != NULL:
                    incref(default, tid)
                return default

            perturb >>= 5
            i = mask & (i * 5 + perturb + 1)

    if kind == DICT_KEYS_GENERAL:
        gmask: u64 = (u64(1) << u64(dk.dk_log2_size)) - 1
        gperturb: u64 = u64(h)
        gi: u64 = gperturb & gmask
        gentries: ptr = dictkeys_entries(keys)
        while True:
            gix: i64 = dictkeys_get_index(keys, gi)
            if gix >= 0:
                gep: ptr = gentries + gix * DICT_KEY_ENTRY_SIZE
                gek: ptr = load_ptr(gep, DICT_KEY_ENTRY_KEY_OFF)
                gmatch: bool_ = gek == key
                if not gmatch and load_i64(gep, DICT_KEY_ENTRY_HASH_OFF) == h and gek != NULL:
                    eq: i32 = pure_key_equal_k(key_kind, gek, key)
                    if eq < 0:
                        if not owned:
                            mutex_unlock(dict_obj)
                        return NULL
                    gmatch = eq == 1

                if gmatch:
                    gold_v: ptr = load_ptr(gep, DICT_KEY_ENTRY_VAL_OFF)
                    if gold_v == NULL:
                        if not owned:
                            mutex_unlock(dict_obj)
                        if default != NULL:
                            incref(default, tid)
                        return default

                    if gek != key and not is_nofin_pure(gek):
                        if not owned:
                            mutex_unlock(dict_obj)
                        return NULL
                    if not owned:
                        if unlikely(not is_dict_unshared_locked(dict_obj, tid)):
                            mutex_unlock(dict_obj)
                            return NULL
                        dk.dk_version = u32(0)
                        dictkeys_set_index(keys, gi, DKIX_DUMMY)
                        atomic_store_i64_relaxed(gep, DICT_KEY_ENTRY_HASH_OFF, 0)
                        atomic_store_ptr_release(gep + DICT_KEY_ENTRY_VAL_OFF, NULL)
                        atomic_store_ptr_release(gep + DICT_KEY_ENTRY_KEY_OFF, NULL)
                        mp.ma_used = mp.ma_used - 1
                        mutex_unlock(dict_obj)
                        decref(gek, tid)
                        return gold_v

                    dk.dk_version = u32(0)
                    dictkeys_set_index(keys, gi, DKIX_DUMMY)
                    atomic_store_i64_relaxed(gep, DICT_KEY_ENTRY_HASH_OFF, 0)
                    store_ptr(gep, DICT_KEY_ENTRY_KEY_OFF, NULL)
                    store_ptr(gep, DICT_KEY_ENTRY_VAL_OFF, NULL)
                    mp.ma_used = mp.ma_used - 1
                    decref(gek, tid)
                    return gold_v

            elif gix == DKIX_EMPTY:
                if not owned:
                    mutex_unlock(dict_obj)
                if default != NULL:
                    incref(default, tid)
                return default

            gperturb >>= 5
            gi = gmask & (gi * 5 + gperturb + 1)

    if not owned:
        mutex_unlock(dict_obj)
    return NULL


# cpy: Objects/dictobject.c:dict_pop_impl, Objects/dictobject.c:_PyDict_Pop_KnownHash
@mir_fn
def ll_dict_pop_pure(key_kind: i32, dict_obj: ptr, key: ptr, default: ptr, tid: u64) -> ptr:
    if unlikely(PyObj(dict_obj).ob_type != DICT_TYPE_ADDR):
        return NULL
    if key_kind == KEY_STR:
        return dict_pop_dispatch(KEY_STR, dict_obj, key, str_hash_fast(key), 1, default, tid)
    if key_kind == KEY_INT:
        return dict_pop_dispatch(KEY_INT, dict_obj, key, compact_int_hash_fast(key), 0, default, tid)
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return NULL
    return dict_pop_dispatch(KEY_ANY, dict_obj, key, load_i64(hbuf), load_i32(sbuf), default, tid)


# cpy: Objects/dictobject.c:_PyDict_Pop_KnownHash
@mir_fn
def ll_dict_pop_pure_kh(key_kind: i32, dict_obj: ptr, key: ptr, h: i64, default: ptr, tid: u64) -> ptr:
    if unlikely(PyObj(dict_obj).ob_type != DICT_TYPE_ADDR):
        return NULL
    return dict_pop_dispatch(key_kind, dict_obj, key, h, 1 if key_kind == KEY_STR else 0, default, tid)


# cpy: Objects/dictobject.c:dictiter_iternextitem_lock_held, Objects/dictobject.c:dictiter_iternext_threadsafe
@mir_fn
def ll_dict_iter_step(
        dict_obj: ptr,
        mode: i32,
        pos_ptr: ptr,
        used_ptr: ptr,
        rem_ptr: ptr,
        next_slot: ptr,
        val_home: ptr,
        tid: u64,
) -> i32:
    if unlikely(mutex_trylock(dict_obj) == 0):
        return -1

    mp = PyDict(dict_obj)
    if unlikely(mp.ma_used != load_i64(used_ptr)):
        mutex_unlock(dict_obj)
        return -1

    keys: ptr = mp.ma_keys
    values: ptr = mp.ma_values
    dk = PyDictKeys(keys)
    nentries: i64 = dk.dk_nentries
    dk_kind: u8 = dk.dk_kind
    entries: ptr = dictkeys_entries(keys)
    pos: i64 = load_i64(pos_ptr)
    rem: i64 = load_i64(rem_ptr)

    if values == NULL:
        stride: i64 = 0
        koff: i64 = 0
        voff: i64 = 0
        if dk_kind == u8(DICT_KEYS_UNICODE):
            stride = DICT_UNICODE_ENTRY_SIZE
            koff = DICT_UNICODE_ENTRY_KEY_OFF
            voff = DICT_UNICODE_ENTRY_VAL_OFF
        elif dk_kind == u8(DICT_KEYS_GENERAL):
            stride = DICT_KEY_ENTRY_SIZE
            koff = DICT_KEY_ENTRY_KEY_OFF
            voff = DICT_KEY_ENTRY_VAL_OFF
        else:
            mutex_unlock(dict_obj)
            return -1

        while u64(pos) < u64(nentries):
            ep: ptr = entries + pos * stride
            val: ptr = load_ptr(ep + voff)
            if val != NULL:
                if unlikely(rem <= 0):
                    mutex_unlock(dict_obj)
                    return -1
                store_i64(pos_ptr, pos + 1)
                store_i64(rem_ptr, rem - 1)
                if mode == 1:
                    store_sr(next_slot, sr_new(val, tid))
                else:
                    key: ptr = load_ptr(ep + koff)
                    store_sr(next_slot, sr_new(key, tid))
                    if mode == 2:
                        store_sr(val_home, sr_new(val, tid))
                mutex_unlock(dict_obj)
                return 1
            pos += 1
    else:
        mutex_unlock(dict_obj)
        return -1

    if unlikely(rem != 0):
        mutex_unlock(dict_obj)
        return -1
    store_i64(pos_ptr, -1)
    store_i64(rem_ptr, 0)
    mutex_unlock(dict_obj)
    return 0


##
# Dict store (`ll_store_subscr_dict_pure_keep`, specialized by key type)


# cpy: Objects/dictobject.c:insertdict, Objects/dictobject.c:insert_combined_dict
# cpy: Objects/dictobject.c:replace_value
@mir_inline
def dict_store_probe_combined(
        key_kind: i32,
        mp_ptr: ptr,
        keys: ptr,
        key: ptr,
        h: i64,
        is_str: i32,
        value_bits: sr,
        shared_locked: bool_,
        old_out: ptr,
        tid: u64,
) -> i32:
    mp = PyDict(mp_ptr)
    if mp.ma_used == 0:
        return 2
    dk = PyDictKeys(keys)
    if unlikely(dk.dk_refcnt != 1):
        return 0
    kind: u8 = dk.dk_kind
    if kind == DICT_KEYS_UNICODE:
        if is_str == 0:
            return 2
        mask: u64 = (u64(1) << u64(dk.dk_log2_size)) - 1
        perturb: u64 = u64(h)
        i: u64 = perturb & mask
        first_dummy: u64 = U64_MAX
        entries: ptr = dictkeys_entries(keys)
        while True:
            ix: i64 = dictkeys_get_index(keys, i)
            if ix >= 0:
                ep: ptr = entries + ix * DICT_UNICODE_ENTRY_SIZE
                ek: ptr = load_ptr(ep, DICT_UNICODE_ENTRY_KEY_OFF)
                match: bool_ = ek == key
                if not match and ek != NULL and PyUnicode(ek).hash == h:
                    match = cpy.PyUnicode_Equal(ek, key) != 0

                if match:
                    old_v: ptr = load_ptr(ep, DICT_UNICODE_ENTRY_VAL_OFF)
                    new_v: ptr = sr_as_obj_steal(value_bits, tid)
                    if shared_locked:
                        atomic_store_ptr_release(ep + DICT_UNICODE_ENTRY_VAL_OFF, new_v)
                    else:
                        store_ptr(ep, DICT_UNICODE_ENTRY_VAL_OFF, new_v)

                    if old_v == NULL:
                        mp.ma_used = mp.ma_used + 1
                    dk.dk_version = u32(0)
                    store_sr(old_out, sr_steal(old_v) if old_v != NULL else STACKREF_NULL)
                    return 1

            elif ix == DKIX_EMPTY:
                # Holding `mp`'s mutex while `ob_tid == tid && (ob_gc_bits & GC_BITS_SHARED) == 0` guarantees no
                # concurrent lock-free readers or locked writers exist, so direct `dk_usable > 0` insert is safe.
                if (
                    (not shared_locked or (mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0))
                    and dk.dk_usable > 0
                ):
                    slot: u64 = first_dummy if first_dummy != U64_MAX else i
                    n: i64 = dk.dk_nentries
                    nep: ptr = entries + n * DICT_UNICODE_ENTRY_SIZE
                    incref(key, tid)
                    dk.dk_version = u32(0)
                    store_ptr(nep, DICT_UNICODE_ENTRY_KEY_OFF, key)
                    store_ptr(nep, DICT_UNICODE_ENTRY_VAL_OFF, sr_as_obj_steal(value_bits, tid))
                    dictkeys_set_index(keys, slot, n)
                    dk.dk_nentries = n + 1
                    dk.dk_usable = dk.dk_usable - 1
                    mp.ma_used = mp.ma_used + 1
                    store_sr(old_out, STACKREF_NULL)
                    return 1

                return 2

            elif ix == DKIX_DUMMY and first_dummy == U64_MAX:
                first_dummy = i

            perturb >>= 5
            i = mask & (i * 5 + perturb + 1)

    if kind == DICT_KEYS_GENERAL:
        gmask: u64 = (u64(1) << u64(dk.dk_log2_size)) - 1
        gperturb: u64 = u64(h)
        gi: u64 = gperturb & gmask
        gfirst_dummy: u64 = U64_MAX
        gentries: ptr = dictkeys_entries(keys)
        while True:
            gix: i64 = dictkeys_get_index(keys, gi)
            if gix >= 0:
                gep: ptr = gentries + gix * DICT_KEY_ENTRY_SIZE
                gek: ptr = load_ptr(gep, DICT_KEY_ENTRY_KEY_OFF)
                gmatch: bool_ = gek == key
                if not gmatch and load_i64(gep, DICT_KEY_ENTRY_HASH_OFF) == h and gek != NULL:
                    eq: i32 = pure_key_equal_k(key_kind, gek, key)
                    if eq < 0:
                        return 0
                    gmatch = eq == 1

                if gmatch:
                    gold_v: ptr = load_ptr(gep, DICT_KEY_ENTRY_VAL_OFF)
                    gnew_v: ptr = sr_as_obj_steal(value_bits, tid)
                    if shared_locked:
                        atomic_store_ptr_release(gep + DICT_KEY_ENTRY_VAL_OFF, gnew_v)
                    else:
                        store_ptr(gep, DICT_KEY_ENTRY_VAL_OFF, gnew_v)

                    if gold_v == NULL:
                        mp.ma_used = mp.ma_used + 1
                    dk.dk_version = u32(0)
                    store_sr(old_out, sr_steal(gold_v) if gold_v != NULL else STACKREF_NULL)
                    return 1

            elif gix == DKIX_EMPTY:
                if (
                    (not shared_locked or (mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0))
                    and dk.dk_usable > 0
                ):
                    gslot: u64 = gfirst_dummy if gfirst_dummy != U64_MAX else gi
                    gn: i64 = dk.dk_nentries
                    gne: ptr = gentries + gn * DICT_KEY_ENTRY_SIZE
                    dk.dk_version = u32(0)
                    atomic_store_i64_relaxed(gne, DICT_KEY_ENTRY_HASH_OFF, h)
                    incref(key, tid)
                    store_ptr(gne, DICT_KEY_ENTRY_KEY_OFF, key)
                    store_ptr(gne, DICT_KEY_ENTRY_VAL_OFF, sr_as_obj_steal(value_bits, tid))
                    dictkeys_set_index(keys, gslot, gn)
                    dk.dk_nentries = gn + 1
                    dk.dk_usable = dk.dk_usable - 1
                    mp.ma_used = mp.ma_used + 1
                    store_sr(old_out, STACKREF_NULL)
                    return 1

                return 2

            elif gix == DKIX_DUMMY and gfirst_dummy == U64_MAX:
                gfirst_dummy = gi

            gperturb >>= 5
            gi = gmask & (gi * 5 + gperturb + 1)

    return 0


# cpy: Objects/dictobject.c:_PyDict_SetItem_KnownHash, Objects/dictobject.c:insertdict
@mir_fn
def ll_dict_store_shared(
        dict_obj: ptr,
        key: ptr,
        h: i64,
        is_str: i32,
        value_bits: sr,
        old_out: ptr,
        tid: u64,
) -> i32:
    if unlikely(not mutex_trylock(dict_obj)):
        return 0
    mp = PyDict(dict_obj)
    if unlikely((mp.ma_watcher_tag & DICT_WATCHER_MASK) != 0 or mp.ma_values != NULL):
        mutex_unlock(dict_obj)
        return 0

    rc: i32 = dict_store_probe_combined(KEY_ANY, dict_obj, mp.ma_keys, key, h, is_str, value_bits, True, old_out, tid)
    if rc == 1:
        mutex_unlock(dict_obj)
        return 1

    if rc == 2:
        mutex_unlock(dict_obj)
        val_obj: ptr = sr_as_obj_borrow(value_bits)
        set_rc: i32 = cpy.PyDict_SetItem_KnownHash(dict_obj, key, val_obj, h)
        if unlikely(set_rc < 0):
            cpy.PyErr_Clear()
            return 0

        sr_close(value_bits, tid)
        store_sr(old_out, STACKREF_NULL)
        return 1

    mutex_unlock(dict_obj)
    return 0


# cpy: Objects/dictobject.c:_PyDict_SetItem_KnownHash, Objects/dictobject.c:insertdict
@mir_inline
def dict_store_dispatch(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        h: i64,
        is_str: i32,
        value_bits: sr,
        old_out: ptr,
        tid: u64,
) -> i32:
    mp = PyDict(dict_obj)
    if mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(dict_obj, tid):
        if unlikely((mp.ma_watcher_tag & DICT_WATCHER_MASK) != 0 or mp.ma_values != NULL):
            return 0
        rc: i32 = dict_store_probe_combined(
            key_kind, dict_obj, mp.ma_keys, key, h, is_str, value_bits, False, old_out, tid,
        )
        if rc == 1:
            return 1

        if rc == 2:
            val_obj: ptr = sr_as_obj_borrow(value_bits)
            if unlikely(cpy.PyDict_SetItem_KnownHash(dict_obj, key, val_obj, h) < 0):
                cpy.PyErr_Clear()
                return 0

            sr_close(value_bits, tid)
            store_sr(old_out, STACKREF_NULL)
            return 1

        return 0

    return stub_call(ll_dict_store_shared, dict_obj, key, h, is_str, value_bits, old_out, tid)


# cpy: Objects/dictobject.c:_PyDict_StoreSubscript, Objects/dictobject.c:PyDict_SetItem
@mir_fn
def ll_store_subscr_dict_pure_keep(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        value_bits: sr,
        old_out: ptr,
        tid: u64,
) -> i32:
    if key_kind == KEY_STR:
        return dict_store_dispatch(KEY_STR, dict_obj, key, str_hash_fast(key), 1, value_bits, old_out, tid)
    if key_kind == KEY_INT:
        return dict_store_dispatch(KEY_INT, dict_obj, key, compact_int_hash_fast(key), 0, value_bits, old_out, tid)
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return 0
    return dict_store_dispatch(KEY_ANY, dict_obj, key, load_i64(hbuf), load_i32(sbuf), value_bits, old_out, tid)


# cpy: Objects/dictobject.c:_PyDict_SetItem_KnownHash
@mir_fn
def ll_store_subscr_dict_pure_keep_kh(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        h: i64,
        value_bits: sr,
        old_out: ptr,
        tid: u64,
) -> i32:
    return dict_store_dispatch(
        key_kind, dict_obj, key, h, 1 if key_kind == KEY_STR else 0, value_bits, old_out, tid,
    )


##
# Set & frozenset ops (`probe`, `add`, `discard`, `binop`, `isdisjoint`)


# cpy: none (PAAL set element purity scan; reads PySetObject.table)
@mir_inline
def set_all_nofin_pure(so_ptr: ptr) -> bool_:
    so = PySet(so_ptr)
    n: i64 = so.mask + 1
    tbl: ptr = so.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR and not is_nofin_pure(k):
            return False
        i += 1

    return True


# cpy: Objects/setobject.c:set_do_lookup, Objects/setobject.c:set_compare_entry_lock_held
@mir_inline
def set_probe_owned_kh(key_kind: i32, so_ptr: ptr, key: ptr, h: i64, hit_out: ptr) -> i32:
    so = PySet(so_ptr)
    if so.used == 0:
        return 0
    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    while True:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                return 0

            if ek == key:
                if hit_out != NULL:
                    store_ptr(hit_out, entry)
                return 1

            if ek != SET_DUMMY_ADDR and load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = pure_key_equal_k(key_kind, ek, key)
                if eq == 1:
                    if hit_out != NULL:
                        store_ptr(hit_out, entry)
                    return 1

                if eq < 0:
                    return -1

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        perturb >>= 5
        i = (i * 5 + 1 + perturb) & mask


# cpy: Objects/setobject.c:set_add_entry_takeref, Objects/setobject.c:set_add_entry
@mir_inline
def set_add_owned_kh(so_ptr: ptr, key: ptr, h: i64, tid: u64) -> i32:
    so = PySet(so_ptr)
    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    freeslot: ptr = NULL
    while True:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                if freeslot != NULL:
                    incref(key, tid)
                    store_i64(freeslot, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(freeslot + SETENTRY_KEY_OFF, key)
                    so.used = so.used + 1
                    return 1

                if u64(so.fill) * 5 < mask * 3:
                    incref(key, tid)
                    store_i64(entry, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, key)
                    so.fill = so.fill + 1
                    so.used = so.used + 1
                    return 1

                if unlikely(cpy.PySet_Add(so_ptr, key) < 0):
                    cpy.PyErr_Clear()
                    return 0

                return 1

            if ek == key:
                return 1

            if ek == SET_DUMMY_ADDR:
                if freeslot == NULL:
                    freeslot = entry

            elif load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = pure_key_equal(ek, key)
                if eq == 1:
                    return 1
                if eq < 0:
                    return 0

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        perturb >>= 5
        i = (i * 5 + 1 + perturb) & mask


# cpy: Objects/longobject.c:long_richcompare, Include/internal/pycore_long.h:_PyLong_IsCompact
@mir_inline
def int_obj_eq_i64(ek: ptr, k: i64) -> i32:
    """Compare boxed set/dict key `ek` against s59 machine int `k` (`1`=eq, `0`=ne, `-1`=deopt)."""

    tp: ptr = PyObj(ek).ob_type
    if tp == INT_TYPE_ADDR:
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


# cpy: Objects/setobject.c:set_do_lookup, Objects/setobject.c:set_contains_entry
@mir_inline
def set_probe0_i64_inline(anyset: ptr, k: i64, frozen: i32, tid: u64) -> i32:
    """Inline single-probe fast path for `k in set|frozenset` with unboxed s59 `i64` (`0`/`1`, `-1`=slow)."""

    h: i64 = -2 if k == -1 else k
    so = PySet(anyset)
    locked: bool_ = False
    if frozen == 0:
        if not (so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)):
            if unlikely(not mutex_trylock(anyset)):
                return -1
            locked = True

    if so.used == 0:
        if locked:
            mutex_unlock(anyset)
        return 0

    idx: u64 = u64(h) & u64(so.mask)
    entry: ptr = so.table + i64(idx) * SETENTRY_SIZE
    ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
    if ek == NULL:
        if locked:
            mutex_unlock(anyset)
        return 0

    if ek != SET_DUMMY_ADDR and load_i64(entry, SETENTRY_HASH_OFF) == h:
        if int_obj_eq_i64(ek, k) == 1:
            if locked:
                mutex_unlock(anyset)
            return 1

    if locked:
        mutex_unlock(anyset)
    return -1


# cpy: Objects/setobject.c:set_do_lookup, Objects/setobject.c:set_contains_entry
@mir_inline
def set_probe0_str_inline(anyset: ptr, key: ptr, h: i64, frozen: i32, tid: u64) -> i32:
    """Inline single-probe fast path for `str in set|frozenset` (`0`/`1`, `-1`=slow)."""

    if unlikely(h == -1):
        return -1

    so = PySet(anyset)
    locked: bool_ = False
    if frozen == 0:
        if not (so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)):
            if unlikely(not mutex_trylock(anyset)):
                return -1
            locked = True

    if so.used == 0:
        if locked:
            mutex_unlock(anyset)
        return 0

    idx: u64 = u64(h) & u64(so.mask)
    entry: ptr = so.table + i64(idx) * SETENTRY_SIZE
    ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
    if ek == NULL:
        if locked:
            mutex_unlock(anyset)
        return 0

    if ek == key:
        if locked:
            mutex_unlock(anyset)
        return 1

    if locked:
        mutex_unlock(anyset)
    return -1


# cpy: Objects/setobject.c:set_do_lookup, Objects/setobject.c:set_contains_entry
@mir_inline
def set_probe0_int_inline(anyset: ptr, key: ptr, h: i64, frozen: i32, tid: u64) -> i32:
    """Inline single-probe fast path for boxed `int in set|frozenset` (`0`/`1`, `-1`=slow)."""

    if unlikely(h == -1):
        return -1

    so = PySet(anyset)
    locked: bool_ = False
    if frozen == 0:
        if not (so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)):
            if unlikely(not mutex_trylock(anyset)):
                return -1
            locked = True

    if so.used == 0:
        if locked:
            mutex_unlock(anyset)
        return 0

    idx: u64 = u64(h) & u64(so.mask)
    entry: ptr = so.table + i64(idx) * SETENTRY_SIZE
    ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
    if ek == NULL:
        if locked:
            mutex_unlock(anyset)
        return 0

    if ek == key:
        if locked:
            mutex_unlock(anyset)
        return 1

    if (
            ek != SET_DUMMY_ADDR
            and load_i64(entry, SETENTRY_HASH_OFF) == h
            and PyObj(ek).ob_type == INT_TYPE_ADDR
    ):
        tk: u64 = PyLong(key).lv_tag
        if (
                PyLong(ek).lv_tag == tk
                and tk < u64(LONG_BOTH_COMPACT_LIMIT)
                and PyLong(ek).ob_digit[0] == PyLong(key).ob_digit[0]
        ):
            if locked:
                mutex_unlock(anyset)
            return 1

    if locked:
        mutex_unlock(anyset)
    return -1


# cpy: Objects/setobject.c:set_add_entry_takeref
@mir_inline
def set_add_noresize_kh(so_ptr: ptr, key: ptr, h: i64, tid: u64) -> i32:
    """
    Insert `(key, h)` into `so_ptr` without resizing: `1` = already present or inserted,
    `2` = table load threshold reached (caller must resize unlocked), `0` = non-pure key error.
    """

    so = PySet(so_ptr)
    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    freeslot: ptr = NULL
    while True:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                if freeslot != NULL:
                    incref(key, tid)
                    store_i64(freeslot, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(freeslot + SETENTRY_KEY_OFF, key)
                    so.used = so.used + 1
                    return 1

                if u64(so.fill) * 5 < mask * 3:
                    incref(key, tid)
                    store_i64(entry, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, key)
                    so.fill = so.fill + 1
                    so.used = so.used + 1
                    return 1

                return 2

            if ek == key:
                return 1

            if ek == SET_DUMMY_ADDR:
                if freeslot == NULL:
                    freeslot = entry

            elif load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = pure_key_equal(ek, key)
                if eq == 1:
                    return 1
                if eq < 0:
                    return 0

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        perturb >>= 5
        i = (i * 5 + 1 + perturb) & mask


# cpy: Objects/setobject.c:set_contains_entry, Objects/setobject.c:set_do_lookup
@mir_fn
def ll_contains_set_int(anyset: ptr, k: i64, tid: u64) -> i32:
    h: i64 = -2 if k == -1 else k
    so = PySet(anyset)
    is_mut: bool_ = so.ob_type == SET_TYPE_ADDR
    need_lock: bool_ = is_mut and not (
        so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)
    )
    if need_lock:
        if unlikely(not mutex_trylock(anyset)):
            return -1

    res: i32 = 0
    if so.used != 0:
        mask: u64 = u64(so.mask)
        perturb: u64 = u64(h)
        i: u64 = perturb & mask
        tbl: ptr = so.table
        done: bool_ = False
        while not done:
            entry: ptr = tbl + i64(i) * SETENTRY_SIZE
            probes: i64 = 9 if i + 9 <= mask else 0
            while True:
                ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
                if ek == NULL:
                    res = 0
                    done = True
                    break

                if ek != SET_DUMMY_ADDR and load_i64(entry, SETENTRY_HASH_OFF) == h:
                    eq: i32 = int_obj_eq_i64(ek, k)
                    if eq != 0:
                        res = eq
                        done = True
                        break

                if probes == 0:
                    break
                probes -= 1
                entry += SETENTRY_SIZE

            if not done:
                perturb >>= 5
                i = (i * 5 + 1 + perturb) & mask

    if need_lock:
        mutex_unlock(anyset)
    return res


# cpy: Objects/setobject.c:set_contains_key, Objects/setobject.c:PySet_Contains
@mir_fn
def ll_set_probe_pure(anyset: ptr, key: ptr, tid: u64) -> i32:
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return -1
    h: i64 = load_i64(hbuf)
    so = PySet(anyset)
    is_mut: bool_ = so.ob_type == SET_TYPE_ADDR
    need_lock: bool_ = is_mut and not (
        so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)
    )
    if need_lock:
        if unlikely(not mutex_trylock(anyset)):
            return -1

    status: i32 = set_probe_owned_kh(KEY_ANY, anyset, key, h, NULL)
    if need_lock:
        mutex_unlock(anyset)
    return status


# cpy: Objects/setobject.c:set_contains_key, Objects/setobject.c:set_contains_entry
@mir_fn
def ll_set_probe_pure_typed(key_kind: i32, anyset: ptr, key: ptr, tid: u64) -> i32:
    h: i64 = str_hash_fast(key) if key_kind == KEY_STR else compact_int_hash_fast(key)
    if unlikely(h == -1):
        return -1
    so = PySet(anyset)
    is_mut: bool_ = so.ob_type == SET_TYPE_ADDR
    need_lock: bool_ = is_mut and not (
        so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)
    )
    if need_lock:
        if unlikely(not mutex_trylock(anyset)):
            return -1

    status: i32 = set_probe_owned_kh(key_kind, anyset, key, h, NULL)
    if need_lock:
        mutex_unlock(anyset)
    return status


# cpy: Objects/setobject.c:set_contains_entry
@mir_fn
def ll_set_probe_pure_kh(key_kind: i32, anyset: ptr, key: ptr, h: i64, tid: u64) -> i32:
    so = PySet(anyset)
    is_mut: bool_ = so.ob_type == SET_TYPE_ADDR
    need_lock: bool_ = is_mut and not (
        so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)
    )
    if need_lock:
        if unlikely(not mutex_trylock(anyset)):
            return -1

    status: i32 = set_probe_owned_kh(key_kind, anyset, key, h, NULL)
    if need_lock:
        mutex_unlock(anyset)
    return status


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


# cpy: Objects/setobject.c:set_add_entry_takeref, Objects/setobject.c:PySet_Add
@mir_fn
def ll_set_add_int(s_obj: ptr, k: i64, tstate: ptr, tid: u64) -> i32:
    """Pure C `set.add(k)` for unboxed s59 `i64`: zero boxing if already present!"""

    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    h: i64 = -2 if k == -1 else k
    so = PySet(s_obj)
    owned: bool_ = so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(s_obj, tid)
    if not owned:
        if unlikely(not mutex_trylock(s_obj)):
            return 0

    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    freeslot: ptr = NULL
    status: i32 = 0
    done: bool_ = False
    while not done:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                if freeslot != NULL:
                    kobj: ptr = _box_s59_for_set(k, tstate, tid)
                    if unlikely(kobj == NULL):
                        status = 0
                    else:
                        store_i64(freeslot, SETENTRY_HASH_OFF, h)
                        atomic_store_ptr_release(freeslot + SETENTRY_KEY_OFF, kobj)
                        so.used = so.used + 1
                        status = 1

                elif u64(so.fill) * 5 < mask * 3:
                    kobj2: ptr = _box_s59_for_set(k, tstate, tid)
                    if unlikely(kobj2 == NULL):
                        status = 0
                    else:
                        store_i64(entry, SETENTRY_HASH_OFF, h)
                        atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, kobj2)
                        so.fill = so.fill + 1
                        so.used = so.used + 1
                        status = 1

                else:
                    status = 2

                done = True
                break

            if ek == SET_DUMMY_ADDR:
                if freeslot == NULL:
                    freeslot = entry

            elif load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = int_obj_eq_i64(ek, k)
                if eq == 1:
                    status = 1
                    done = True
                    break
                if eq < 0:
                    status = 0
                    done = True
                    break

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        if not done:
            perturb >>= 5
            i = (i * 5 + 1 + perturb) & mask

    if not owned:
        mutex_unlock(s_obj)

    if status == 2:
        kobj3: ptr = _box_s59_for_set(k, tstate, tid)
        if unlikely(kobj3 == NULL):
            return 0
        rc_a: i32 = cpy.PySet_Add(s_obj, kobj3)
        decref(kobj3, tid)
        if unlikely(rc_a < 0):
            cpy.PyErr_Clear()
            return 0
        return 1

    return 1 if status == 1 else 0


# cpy: Objects/setobject.c:set_discard_entry
@mir_fn
def ll_set_discard_int(s_obj: ptr, k: i64, old_out: ptr, tid: u64) -> i32:
    """Pure C `set.discard(k)` for unboxed s59 `i64`: zero boxing ever!"""

    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    h: i64 = -2 if k == -1 else k
    so = PySet(s_obj)
    owned: bool_ = so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(s_obj, tid)
    if not owned:
        if unlikely(not mutex_trylock(s_obj)):
            return 0

    store_sr(old_out, STACKREF_NULL)
    status: i32 = 1
    if so.used != 0:
        mask: u64 = u64(so.mask)
        perturb: u64 = u64(h)
        i: u64 = perturb & mask
        tbl: ptr = so.table
        done: bool_ = False
        while not done:
            entry: ptr = tbl + i64(i) * SETENTRY_SIZE
            probes: i64 = 9 if i + 9 <= mask else 0
            while True:
                ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
                if ek == NULL:
                    done = True
                    break

                if ek != SET_DUMMY_ADDR and load_i64(entry, SETENTRY_HASH_OFF) == h:
                    eq: i32 = int_obj_eq_i64(ek, k)
                    if eq == 1:
                        store_i64(entry, SETENTRY_HASH_OFF, -1)
                        so.used = so.used - 1
                        atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                        store_sr(old_out, sr_steal(ek))
                        done = True
                        break
                    if eq < 0:
                        status = 0
                        done = True
                        break

                if probes == 0:
                    break
                probes -= 1
                entry += SETENTRY_SIZE

            if not done:
                perturb >>= 5
                i = (i * 5 + 1 + perturb) & mask

    if not owned:
        mutex_unlock(s_obj)
    return status


# cpy: Objects/setobject.c:set_add_entry, Objects/setobject.c:set_add_entry_takeref
@mir_inline
def set_add_dispatch(key_kind: i32, s_obj: ptr, key: ptr, h: i64, tid: u64) -> i32:
    so = PySet(s_obj)
    owned: bool_ = so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(s_obj, tid)
    if not owned:
        if unlikely(not mutex_trylock(s_obj)):
            return 0

    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    freeslot: ptr = NULL
    status: i32 = 0
    done: bool_ = False
    while not done:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                if freeslot != NULL:
                    incref(key, tid)
                    store_i64(freeslot, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(freeslot + SETENTRY_KEY_OFF, key)
                    so.used = so.used + 1
                    status = 1

                elif u64(so.fill) * 5 < mask * 3:
                    incref(key, tid)
                    store_i64(entry, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, key)
                    so.fill = so.fill + 1
                    so.used = so.used + 1
                    status = 1

                else:
                    status = 2

                done = True
                break

            if ek == key:
                status = 1
                done = True
                break

            if ek == SET_DUMMY_ADDR:
                if freeslot == NULL:
                    freeslot = entry

            elif load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = pure_key_equal_k(key_kind, ek, key)
                if eq == 1:
                    status = 1
                    done = True
                    break

                if eq < 0:
                    status = 0
                    done = True
                    break

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        if not done:
            perturb >>= 5
            i = (i * 5 + 1 + perturb) & mask

    if not owned:
        mutex_unlock(s_obj)

    if status == 2:
        if unlikely(cpy.PySet_Add(s_obj, key) < 0):
            cpy.PyErr_Clear()
            return 0

        return 1

    return 1 if status == 1 else 0


# cpy: Objects/setobject.c:set_add_impl, Objects/setobject.c:PySet_Add
@mir_fn
def ll_set_add_pure(key_kind: i32, s_obj: ptr, key: ptr, tid: u64) -> i32:
    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    if key_kind == KEY_STR:
        return set_add_dispatch(KEY_STR, s_obj, key, str_hash_fast(key), tid)
    if key_kind == KEY_INT:
        return set_add_dispatch(KEY_INT, s_obj, key, compact_int_hash_fast(key), tid)
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return 0
    return set_add_dispatch(KEY_ANY, s_obj, key, load_i64(hbuf), tid)


# cpy: Objects/setobject.c:set_add_entry
@mir_fn
def ll_set_add_pure_kh(key_kind: i32, s_obj: ptr, key: ptr, h: i64, tid: u64) -> i32:
    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    return set_add_dispatch(key_kind, s_obj, key, h, tid)


# cpy: Objects/setobject.c:set_discard_entry
@mir_inline
def set_discard_dispatch(key_kind: i32, s_obj: ptr, key: ptr, h: i64, old_out: ptr, tid: u64) -> i32:
    so = PySet(s_obj)
    owned: bool_ = so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(s_obj, tid)
    if not owned:
        if unlikely(not mutex_trylock(s_obj)):
            return 0

    store_sr(old_out, STACKREF_NULL)
    hit_buf: ptr = stack_alloc(8)
    rc: i32 = set_probe_owned_kh(key_kind, s_obj, key, h, hit_buf)
    status: i32 = 1
    if rc == 1:
        hit: ptr = load_ptr(hit_buf)
        old_key: ptr = load_ptr(hit, SETENTRY_KEY_OFF)
        store_i64(hit, SETENTRY_HASH_OFF, -1)
        so.used = so.used - 1
        atomic_store_ptr_release(hit + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
        store_sr(old_out, sr_steal(old_key))

    elif rc < 0:
        status = 0

    if not owned:
        mutex_unlock(s_obj)
    return status


# cpy: Objects/setobject.c:set_discard_impl, Objects/setobject.c:set_discard_entry
@mir_fn
def ll_set_discard_pure(key_kind: i32, s_obj: ptr, key: ptr, old_out: ptr, tid: u64) -> i32:
    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    if key_kind == KEY_STR:
        return set_discard_dispatch(KEY_STR, s_obj, key, str_hash_fast(key), old_out, tid)
    if key_kind == KEY_INT:
        return set_discard_dispatch(KEY_INT, s_obj, key, compact_int_hash_fast(key), old_out, tid)
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return 0
    return set_discard_dispatch(KEY_ANY, s_obj, key, load_i64(hbuf), old_out, tid)


# cpy: Objects/setobject.c:set_discard_entry
@mir_fn
def ll_set_discard_pure_kh(key_kind: i32, s_obj: ptr, key: ptr, h: i64, old_out: ptr, tid: u64) -> i32:
    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    return set_discard_dispatch(key_kind, s_obj, key, h, old_out, tid)


# cpy: Objects/setobject.c:set_update_internal
@mir_inline
def _set_copy_pure_into(out: ptr, src: ptr, tid: u64) -> bool_:
    ss = PySet(src)
    n: i64 = ss.mask + 1
    tbl: ptr = ss.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k) or set_add_owned_kh(
                    out, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), tid,
            ) == 0:
                return False
        i += 1
    return True


# cpy: Objects/setobject.c:set_or, Objects/setobject.c:set_and, Objects/setobject.c:set_sub
# cpy: Objects/setobject.c:set_xor, Objects/setobject.c:set_ior, Objects/setobject.c:set_iand
# cpy: Objects/setobject.c:set_isub, Objects/setobject.c:set_ixor
@mir_fn
def ll_set_binop_pure(kind: i32, a: ptr, b: ptr, tid: u64) -> ptr:
    sa = PySet(a)
    sb = PySet(b)
    sb_tp: ptr = sb.ob_type
    if unlikely(sa.ob_type != SET_TYPE_ADDR or (sb_tp != SET_TYPE_ADDR and sb_tp != FROZENSET_TYPE_ADDR)):
        return NULL

    need_a: bool_ = not (
        sa.ob_tid == tid and (sa.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(a, tid)
    )
    need_b: bool_ = sb_tp == SET_TYPE_ADDR and a != b and not (
        sb.ob_tid == tid and (sb.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(b, tid)
    )
    if need_a:
        if unlikely(not mutex_trylock(a)):
            return NULL
    if need_b:
        if unlikely(not mutex_trylock(b)):
            if need_a:
                mutex_unlock(a)
            return NULL

    if kind == 0:
        if not need_a and not need_b:
            if sa.used == 0:
                out0: ptr = cpy.PySet_New(b)
                if unlikely(out0 == NULL):
                    cpy.PyErr_Clear()
                return out0

            if sb.used == 0 or a == b:
                out1: ptr = cpy.PySet_New(a)
                if unlikely(out1 == NULL):
                    cpy.PyErr_Clear()
                return out1

            small_p: ptr = a if sa.mask <= sb.mask else b
            big_o: ptr = b if small_p == a else a
            out: ptr = cpy.PySet_New(big_o)
            if unlikely(out == NULL):
                cpy.PyErr_Clear()
                return NULL

            if not _set_copy_pure_into(out, small_p, tid):
                decref(out, tid)
                return NULL
            return out

        out_l: ptr = cpy.PySet_New(NULL)
        if unlikely(out_l == NULL):
            cpy.PyErr_Clear()
            unlock_pair(need_a, a, need_b, b)
            return NULL
        if not _set_copy_pure_into(out_l, a, tid) or (a != b and not _set_copy_pure_into(out_l, b, tid)):
            unlock_pair(need_a, a, need_b, b)
            decref(out_l, tid)
            return NULL
        unlock_pair(need_a, a, need_b, b)
        return out_l

    if kind == 1:
        small_p = a if sa.mask <= sb.mask else b
        big_p: ptr = b if small_p == a else a
        out = cpy.PySet_New(NULL)
        if unlikely(out == NULL):
            cpy.PyErr_Clear()
            unlock_pair(need_a, a, need_b, b)
            return NULL

        small_s = PySet(small_p)
        if small_s.used == 0 or PySet(big_p).used == 0:
            unlock_pair(need_a, a, need_b, b)
            return out
        n: i64 = small_s.mask + 1
        tbl: ptr = small_s.table
        i: i64 = 0
        while i < n:
            k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if not is_pure_key_elem(k):
                    unlock_pair(need_a, a, need_b, b)
                    decref(out, tid)
                    return NULL

                eh: i64 = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                found: i32 = set_probe_owned_kh(KEY_ANY, big_p, k, eh, NULL)
                if found < 0:
                    unlock_pair(need_a, a, need_b, b)
                    decref(out, tid)
                    return NULL

                if found == 1 and set_add_owned_kh(out, k, eh, tid) == 0:
                    unlock_pair(need_a, a, need_b, b)
                    decref(out, tid)
                    return NULL

            i += 1

        unlock_pair(need_a, a, need_b, b)
        return out

    if kind == 2:
        if sa.used == 0 or a == b:
            unlock_pair(need_a, a, need_b, b)
            out_e: ptr = cpy.PySet_New(NULL)
            if unlikely(out_e == NULL):
                cpy.PyErr_Clear()
            return out_e

        if not need_a and not need_b:
            if sb.used == 0:
                out_a: ptr = cpy.PySet_New(a)
                if unlikely(out_a == NULL):
                    cpy.PyErr_Clear()
                return out_a

            if sa.used > sb.used * 4:
                out = cpy.PySet_New(a)
                if unlikely(out == NULL):
                    cpy.PyErr_Clear()
                    return NULL

                sout = PySet(out)
                hit_buf: ptr = stack_alloc(8)
                nb: i64 = sb.mask + 1
                btbl: ptr = sb.table
                i = 0
                while i < nb:
                    k = load_ptr(btbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
                    if k != NULL and k != SET_DUMMY_ADDR:
                        if not is_pure_key_elem(k):
                            decref(out, tid)
                            return NULL

                        found = set_probe_owned_kh(
                            KEY_ANY, out, k, load_i64(btbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), hit_buf,
                        )
                        if found < 0:
                            decref(out, tid)
                            return NULL

                        if found == 1:
                            hit: ptr = load_ptr(hit_buf)
                            old_k: ptr = load_ptr(hit, SETENTRY_KEY_OFF)
                            store_i64(hit, SETENTRY_HASH_OFF, -1)
                            sout.used = sout.used - 1
                            atomic_store_ptr_release(hit + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                            decref(old_k, tid)

                    i += 1

                return out

        out = cpy.PySet_New(NULL)
        if unlikely(out == NULL):
            cpy.PyErr_Clear()
            unlock_pair(need_a, a, need_b, b)
            return NULL

        if sb.used == 0:
            if not _set_copy_pure_into(out, a, tid):
                unlock_pair(need_a, a, need_b, b)
                decref(out, tid)
                return NULL
            unlock_pair(need_a, a, need_b, b)
            return out

        n = sa.mask + 1
        tbl = sa.table
        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if not is_pure_key_elem(k):
                    unlock_pair(need_a, a, need_b, b)
                    decref(out, tid)
                    return NULL

                eh = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                found = set_probe_owned_kh(KEY_ANY, b, k, eh, NULL)
                if found < 0:
                    unlock_pair(need_a, a, need_b, b)
                    decref(out, tid)
                    return NULL

                if found == 0 and set_add_owned_kh(out, k, eh, tid) == 0:
                    unlock_pair(need_a, a, need_b, b)
                    decref(out, tid)
                    return NULL

            i += 1

        unlock_pair(need_a, a, need_b, b)
        return out

    if kind == 4:
        if sb.used == 0 or a == b:
            unlock_pair(need_a, a, need_b, b)
            incref(a, tid)
            return a

        # Empty target + >=5 source entries on thread-local sets: let CPython pre-size `a` once in
        # `set_update_internal` instead of triggering repeated 8 -> 32 -> 128 incremental resizes.
        if (
            sa.used == 0
            and sb.used >= 5
            and is_thread_local_obj(a, tid)
            and is_thread_local_obj(b, tid)
        ):
            unlock_pair(need_a, a, need_b, b)
            ior_empty: ptr = cpy.PyNumber_InPlaceOr(a, b)
            if unlikely(ior_empty == NULL):
                cpy.PyErr_Clear()
            return ior_empty

        # Validate pure keys in `b` and buffer up to 128 live slot indices so Pass 2 skips empty/dummy slots.
        n = sb.mask + 1
        tbl = sb.table
        live_idx: ptr = stack_alloc(512)
        live_cnt: i64 = 0
        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if not is_pure_key_elem(k):
                    unlock_pair(need_a, a, need_b, b)
                    return NULL
                if live_cnt < 128:
                    store_u32(live_idx, live_cnt * 4, u32(i))
                live_cnt += 1
            i += 1

        if live_cnt <= 128:
            j_ior: i64 = 0
            while j_ior < live_cnt:
                slot_i: i64 = i64(load_u32(live_idx, j_ior * 4))
                k = load_ptr(tbl, slot_i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
                if unlikely(k in (NULL, SET_DUMMY_ADDR)):
                    j_ior += 1
                    continue
                eh_ior: i64 = load_i64(tbl, slot_i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                arc: i32 = set_add_noresize_kh(a, k, eh_ior, tid)
                if unlikely(arc == 0):
                    unlock_pair(need_a, a, need_b, b)
                    return NULL

                if unlikely(arc == 2):
                    if not need_a:
                        if unlikely(cpy.PySet_Add(a, k) < 0):
                            cpy.PyErr_Clear()
                            unlock_pair(need_a, a, need_b, b)
                            return NULL
                    else:
                        both_local: bool_ = is_thread_local_obj(a, tid) and is_thread_local_obj(b, tid)
                        unlock_pair(need_a, a, need_b, b)
                        if not both_local:
                            return NULL
                        if unlikely(cpy.PySet_Add(a, k) < 0):
                            cpy.PyErr_Clear()
                            return NULL
                        if need_a and unlikely(not mutex_trylock(a)):
                            ior_fb: ptr = cpy.PyNumber_InPlaceOr(a, b)
                            if unlikely(ior_fb == NULL):
                                cpy.PyErr_Clear()
                            return ior_fb
                        if need_b and unlikely(not mutex_trylock(b)):
                            if need_a:
                                mutex_unlock(a)
                            ior_fb2: ptr = cpy.PyNumber_InPlaceOr(a, b)
                            if unlikely(ior_fb2 == NULL):
                                cpy.PyErr_Clear()
                            return ior_fb2
                        if unlikely(sb.table != tbl or sb.mask + 1 != n):
                            unlock_pair(need_a, a, need_b, b)
                            ior_fb3: ptr = cpy.PyNumber_InPlaceOr(a, b)
                            if unlikely(ior_fb3 == NULL):
                                cpy.PyErr_Clear()
                            return ior_fb3

                j_ior += 1

            unlock_pair(need_a, a, need_b, b)
            incref(a, tid)
            return a

        # Large `b` (>128 live entries): scan `b.table` directly; fall back to `PyNumber_InPlaceOr` on resize.
        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                eh_ior = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                arc = set_add_noresize_kh(a, k, eh_ior, tid)
                if unlikely(arc == 0):
                    unlock_pair(need_a, a, need_b, b)
                    return NULL

                if unlikely(arc == 2):
                    if not need_a:
                        if unlikely(cpy.PySet_Add(a, k) < 0):
                            cpy.PyErr_Clear()
                            unlock_pair(need_a, a, need_b, b)
                            return NULL
                    else:
                        both_local = is_thread_local_obj(a, tid) and is_thread_local_obj(b, tid)
                        unlock_pair(need_a, a, need_b, b)
                        if not both_local:
                            return NULL
                        ior_res: ptr = cpy.PyNumber_InPlaceOr(a, b)
                        if unlikely(ior_res == NULL):
                            cpy.PyErr_Clear()
                        return ior_res

            i += 1

        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    if kind == 5:
        if sa.used == 0 or a == b:
            unlock_pair(need_a, a, need_b, b)
            incref(a, tid)
            return a

        n = sa.mask + 1
        tbl = sa.table
        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if not is_nofin_pure(k) or set_probe_owned_kh(
                        KEY_ANY, b, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), NULL,
                ) < 0:
                    unlock_pair(need_a, a, need_b, b)
                    return NULL

            i += 1

        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if set_probe_owned_kh(KEY_ANY, b, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), NULL) == 0:
                    store_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF, -1)
                    sa.used = sa.used - 1
                    atomic_store_ptr_release(tbl + i * SETENTRY_SIZE + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                    decref(k, tid)

            i += 1

        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    if kind == 6:
        if sa.used == 0 or sb.used == 0:
            unlock_pair(need_a, a, need_b, b)
            incref(a, tid)
            return a

        if a == b:
            if not set_all_nofin_pure(a):
                unlock_pair(need_a, a, need_b, b)
                return NULL
            if need_a:
                a_local: bool_ = is_thread_local_obj(a, tid)
                unlock_pair(need_a, a, need_b, b)
                if not a_local:
                    return NULL
                cpy.PySet_Clear(a)
                incref(a, tid)
                return a
            cpy.PySet_Clear(a)
            incref(a, tid)
            return a

        n = sb.mask + 1
        tbl = sb.table
        hit_buf2: ptr = stack_alloc(8)
        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if not is_pure_key_elem(k):
                    unlock_pair(need_a, a, need_b, b)
                    return NULL
                found = set_probe_owned_kh(
                    KEY_ANY, a, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), hit_buf2,
                )
                if found < 0:
                    unlock_pair(need_a, a, need_b, b)
                    return NULL
                if found == 1 and not is_nofin_pure(load_ptr(load_ptr(hit_buf2), SETENTRY_KEY_OFF)):
                    unlock_pair(need_a, a, need_b, b)
                    return NULL

            i += 1

        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if set_probe_owned_kh(
                        KEY_ANY, a, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), hit_buf2,
                ) == 1:
                    hit2: ptr = load_ptr(hit_buf2)
                    old_k2: ptr = load_ptr(hit2, SETENTRY_KEY_OFF)
                    store_i64(hit2, SETENTRY_HASH_OFF, -1)
                    sa.used = sa.used - 1
                    atomic_store_ptr_release(hit2 + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                    decref(old_k2, tid)

            i += 1

        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    if kind == 3:
        if a == b:
            unlock_pair(need_a, a, need_b, b)
            out_xe: ptr = cpy.PySet_New(NULL)
            if unlikely(out_xe == NULL):
                cpy.PyErr_Clear()
            return out_xe

        out_x: ptr = cpy.PySet_New(NULL)
        if unlikely(out_x == NULL):
            cpy.PyErr_Clear()
            unlock_pair(need_a, a, need_b, b)
            return NULL

        n = sa.mask + 1
        tbl = sa.table
        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if not is_pure_key_elem(k):
                    unlock_pair(need_a, a, need_b, b)
                    decref(out_x, tid)
                    return NULL
                eh = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                found = set_probe_owned_kh(KEY_ANY, b, k, eh, NULL)
                if found < 0:
                    unlock_pair(need_a, a, need_b, b)
                    decref(out_x, tid)
                    return NULL
                if found == 0 and set_add_owned_kh(out_x, k, eh, tid) == 0:
                    unlock_pair(need_a, a, need_b, b)
                    decref(out_x, tid)
                    return NULL
            i += 1

        n = sb.mask + 1
        tbl = sb.table
        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if not is_pure_key_elem(k):
                    unlock_pair(need_a, a, need_b, b)
                    decref(out_x, tid)
                    return NULL
                eh = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                found = set_probe_owned_kh(KEY_ANY, a, k, eh, NULL)
                if found < 0:
                    unlock_pair(need_a, a, need_b, b)
                    decref(out_x, tid)
                    return NULL
                if found == 0 and set_add_owned_kh(out_x, k, eh, tid) == 0:
                    unlock_pair(need_a, a, need_b, b)
                    decref(out_x, tid)
                    return NULL
            i += 1

        unlock_pair(need_a, a, need_b, b)
        return out_x

    if kind == 7:
        if sb.used == 0:
            unlock_pair(need_a, a, need_b, b)
            incref(a, tid)
            return a

        if a == b:
            if not set_all_nofin_pure(a):
                unlock_pair(need_a, a, need_b, b)
                return NULL
            if not need_a:
                cpy.PySet_Clear(a)
                incref(a, tid)
                return a
            n = sa.mask + 1
            tbl = sa.table
            i = 0
            while i < n:
                k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
                if k != NULL and k != SET_DUMMY_ADDR:
                    store_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF, -1)
                    sa.used = sa.used - 1
                    atomic_store_ptr_release(tbl + i * SETENTRY_SIZE + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                    decref(k, tid)
                i += 1
            unlock_pair(need_a, a, need_b, b)
            incref(a, tid)
            return a

        # Pass 1: validate all keys in `b` (and matching keys in `a` to be removed) before any mutation.
        n = sb.mask + 1
        tbl = sb.table
        hit_buf_x: ptr = stack_alloc(8)
        to_add_x: i64 = 0
        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                if not is_pure_key_elem(k):
                    unlock_pair(need_a, a, need_b, b)
                    return NULL
                eh = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                found = set_probe_owned_kh(KEY_ANY, a, k, eh, hit_buf_x)
                if found < 0:
                    unlock_pair(need_a, a, need_b, b)
                    return NULL
                if found == 1:
                    if not is_nofin_pure(load_ptr(load_ptr(hit_buf_x), SETENTRY_KEY_OFF)):
                        unlock_pair(need_a, a, need_b, b)
                        return NULL
                else:
                    to_add_x += 1
            i += 1

        if need_a and to_add_x > 0 and (u64(sa.fill) + u64(to_add_x)) * u64(5) >= u64(sa.mask) * u64(3):
            unlock_pair(need_a, a, need_b, b)
            return NULL

        # Pass 2: toggle every key in `b` in-place on `a`.
        i = 0
        while i < n:
            k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                eh = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                found = set_probe_owned_kh(KEY_ANY, a, k, eh, hit_buf_x)
                if found == 1:
                    hit_x: ptr = load_ptr(hit_buf_x)
                    old_kx: ptr = load_ptr(hit_x, SETENTRY_KEY_OFF)
                    store_i64(hit_x, SETENTRY_HASH_OFF, -1)
                    sa.used = sa.used - 1
                    atomic_store_ptr_release(hit_x + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                    decref(old_kx, tid)
                else:
                    arc_x: i32 = set_add_noresize_kh(a, k, eh, tid)
                    if unlikely(arc_x == 2):
                        if unlikely(cpy.PySet_Add(a, k) < 0):
                            cpy.PyErr_Clear()
                            unlock_pair(need_a, a, need_b, b)
                            return NULL
            i += 1

        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    unlock_pair(need_a, a, need_b, b)
    return NULL


# cpy: Include/cpython/pylock.h:PyMutex_Unlock
@mir_inline
def _unlock_three(n0: bool_, p0: ptr, n1: bool_, p1: ptr, n2: bool_, p2: ptr) -> None:
    if n2:
        mutex_unlock(p2)
    if n1:
        mutex_unlock(p1)
    if n0:
        mutex_unlock(p0)


# cpy: Objects/setobject.c:set_ior, Objects/setobject.c:set_difference_untracked
@mir_fn
def ll_set_ior_sub(dst: ptr, a: ptr, b: ptr, tid: u64) -> ptr:
    """Fused zero-allocation `dst |= a - b` for exact `set`/`frozenset` pure keys; returns `dst` or NULL on deopt."""

    sd = PySet(dst)
    sa = PySet(a)
    sb = PySet(b)
    sa_tp: ptr = sa.ob_type
    sb_tp: ptr = sb.ob_type
    if unlikely(
        sd.ob_type != SET_TYPE_ADDR
        or (sa_tp != SET_TYPE_ADDR and sa_tp != FROZENSET_TYPE_ADDR)
        or (sb_tp != SET_TYPE_ADDR and sb_tp != FROZENSET_TYPE_ADDR),
    ):
        return NULL

    if a == b or dst == a:
        incref(dst, tid)
        return dst

    need_d: bool_ = not (
        sd.ob_tid == tid and (sd.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(dst, tid)
    )
    need_a: bool_ = sa_tp == SET_TYPE_ADDR and not (
        sa.ob_tid == tid and (sa.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(a, tid)
    )
    need_b: bool_ = sb_tp == SET_TYPE_ADDR and (b != dst) and not (
        sb.ob_tid == tid and (sb.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(b, tid)
    )

    # Lock distinct needed sets in ascending pointer order to avoid deadlock/livelock.
    p0: ptr = dst
    n0: bool_ = need_d
    p1: ptr = a
    n1: bool_ = need_a
    p2: ptr = b
    n2: bool_ = need_b
    if u64(p0) > u64(p1):
        tp_s: ptr = p0
        tn_s: bool_ = n0
        p0 = p1
        n0 = n1
        p1 = tp_s
        n1 = tn_s
    if u64(p1) > u64(p2):
        tp_s = p1
        tn_s = n1
        p1 = p2
        n1 = n2
        p2 = tp_s
        n2 = tn_s
    if u64(p0) > u64(p1):
        tp_s = p0
        tn_s = n0
        p0 = p1
        n0 = n1
        p1 = tp_s
        n1 = tn_s

    if n0:
        if unlikely(not mutex_trylock(p0)):
            return NULL
    if n1:
        if unlikely(not mutex_trylock(p1)):
            if n0:
                mutex_unlock(p0)
            return NULL
    if n2:
        if unlikely(not mutex_trylock(p2)):
            if n1:
                mutex_unlock(p1)
            if n0:
                mutex_unlock(p0)
            return NULL

    if sa.used == 0:
        _unlock_three(n0, p0, n1, p1, n2, p2)
        incref(dst, tid)
        return dst

    # Phase 1: validate all keys in `a` (zero mutation to `dst`), probe `b` and `dst` ONCE, and buffer up to 128
    # genuinely-new slot indices so Phase 2 never re-probes `b` or re-scans empty slots of `a`.
    na: i64 = sa.mask + 1
    atbl: ptr = sa.table
    new_idx: ptr = stack_alloc(512)
    to_add: i64 = 0
    b_skip: bool_ = (sb.used == 0) or (dst == b)
    i: i64 = 0
    while i < na:
        k: ptr = load_ptr(atbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                _unlock_three(n0, p0, n1, p1, n2, p2)
                return NULL
            eh: i64 = load_i64(atbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            in_b: i32 = 0 if b_skip else set_probe_owned_kh(KEY_ANY, b, k, eh, NULL)
            if in_b < 0:
                _unlock_three(n0, p0, n1, p1, n2, p2)
                return NULL
            if in_b == 0:
                in_d: i32 = set_probe_owned_kh(KEY_ANY, dst, k, eh, NULL)
                if in_d < 0:
                    _unlock_three(n0, p0, n1, p1, n2, p2)
                    return NULL
                if in_d == 0:
                    if to_add < 128:
                        store_u32(new_idx, to_add * 4, u32(i))
                    to_add += 1
        i += 1

    if to_add == 0:
        _unlock_three(n0, p0, n1, p1, n2, p2)
        incref(dst, tid)
        return dst

    # Phase 2: insert ONLY genuinely new elements of `a - b` into `dst`.
    will_resize: bool_ = need_d and (u64(sd.fill) + u64(to_add)) * 5 >= u64(sd.mask) * 3
    if will_resize and not (is_thread_local_obj(dst, tid) and is_thread_local_obj(a, tid)):
        _unlock_three(n0, p0, n1, p1, n2, p2)
        return NULL

    if to_add <= 128:
        j_sub: i64 = 0
        while j_sub < to_add:
            si_sub: i64 = i64(load_u32(new_idx, j_sub * 4))
            k = load_ptr(atbl, si_sub * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if unlikely(k in (NULL, SET_DUMMY_ADDR)):
                j_sub += 1
                continue
            eh = load_i64(atbl, si_sub * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            arc_sub: i32 = set_add_noresize_kh(dst, k, eh, tid)
            if unlikely(arc_sub == 0):
                _unlock_three(n0, p0, n1, p1, n2, p2)
                return NULL
            if unlikely(arc_sub == 2):
                if not need_d:
                    if unlikely(cpy.PySet_Add(dst, k) < 0):
                        cpy.PyErr_Clear()
                        _unlock_three(n0, p0, n1, p1, n2, p2)
                        return NULL
                else:
                    # Unlock, grow `dst` once via `PySet_Add`, then re-lock and continue directly.
                    _unlock_three(n0, p0, n1, p1, n2, p2)
                    if unlikely(cpy.PySet_Add(dst, k) < 0):
                        cpy.PyErr_Clear()
                        return NULL
                    if n0 and unlikely(not mutex_trylock(p0)):
                        return NULL
                    if n1 and unlikely(not mutex_trylock(p1)):
                        if n0:
                            mutex_unlock(p0)
                        return NULL
                    if n2 and unlikely(not mutex_trylock(p2)):
                        if n1:
                            mutex_unlock(p1)
                        if n0:
                            mutex_unlock(p0)
                        return NULL
                    if unlikely(sa.table != atbl or sa.mask + 1 != na):
                        _unlock_three(n0, p0, n1, p1, n2, p2)
                        return NULL
            j_sub += 1

        _unlock_three(n0, p0, n1, p1, n2, p2)
        incref(dst, tid)
        return dst

    if not will_resize:
        i = 0
        while i < na:
            k = load_ptr(atbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                eh = load_i64(atbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                if b_skip or set_probe_owned_kh(KEY_ANY, b, k, eh, NULL) == 0:
                    if set_add_owned_kh(dst, k, eh, tid) == 0:
                        _unlock_three(n0, p0, n1, p1, n2, p2)
                        return NULL
            i += 1

        _unlock_three(n0, p0, n1, p1, n2, p2)
        incref(dst, tid)
        return dst

    # Large resize (>128 new items): unlock and grow via `PySet_Add` (all 3 sets must be thread-local).
    all_local: bool_ = is_thread_local_obj(dst, tid) and is_thread_local_obj(a, tid) and is_thread_local_obj(b, tid)
    _unlock_three(n0, p0, n1, p1, n2, p2)
    if not all_local:
        return NULL

    i = 0
    while i < na:
        k = load_ptr(atbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            eh = load_i64(atbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            if b_skip or set_probe_owned_kh(KEY_ANY, b, k, eh, NULL) == 0:
                if unlikely(cpy.PySet_Add(dst, k) < 0):
                    cpy.PyErr_Clear()
                    return NULL
        i += 1

    incref(dst, tid)
    return dst


# cpy: Objects/setobject.c:set_intersection
@mir_fn
def ll_set_and_len(a: ptr, b: ptr, tid: u64) -> i64:
    """Fused zero-allocation `len(a & b)` for exact `set`/`frozenset` pure keys; returns count >= 0 or -1 on deopt."""

    sa = PySet(a)
    sb = PySet(b)
    sa_tp: ptr = sa.ob_type
    sb_tp: ptr = sb.ob_type
    if unlikely(
        (sa_tp != SET_TYPE_ADDR and sa_tp != FROZENSET_TYPE_ADDR)
        or (sb_tp != SET_TYPE_ADDR and sb_tp != FROZENSET_TYPE_ADDR),
    ):
        return -1

    need_a: bool_ = sa_tp == SET_TYPE_ADDR and not (
        sa.ob_tid == tid and (sa.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(a, tid)
    )
    need_b: bool_ = sb_tp == SET_TYPE_ADDR and a != b and not (
        sb.ob_tid == tid and (sb.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(b, tid)
    )
    if need_a:
        if unlikely(not mutex_trylock(a)):
            return -1
    if need_b:
        if unlikely(not mutex_trylock(b)):
            if need_a:
                mutex_unlock(a)
            return -1

    if a == b:
        cnt_eq: i64 = sa.used
        unlock_pair(need_a, a, need_b, b)
        return cnt_eq

    if sa.used == 0 or sb.used == 0:
        unlock_pair(need_a, a, need_b, b)
        return 0

    small_p: ptr = a if sa.mask <= sb.mask else b
    big_p: ptr = b if small_p == a else a
    small_s = PySet(small_p)
    n: i64 = small_s.mask + 1
    tbl: ptr = small_s.table
    cnt: i64 = 0
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                unlock_pair(need_a, a, need_b, b)
                return -1
            eh: i64 = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            found: i32 = set_probe_owned_kh(KEY_ANY, big_p, k, eh, NULL)
            if found < 0:
                unlock_pair(need_a, a, need_b, b)
                return -1
            if found == 1:
                cnt += 1
        i += 1

    unlock_pair(need_a, a, need_b, b)
    return cnt


# cpy: Objects/setobject.c:setiter_iternext
@mir_inline
def set_iter_step_inline(
        set_obj: ptr,
        pos_ptr: ptr,
        used_ptr: ptr,
        rem_ptr: ptr,
        next_slot: ptr,
        tid: u64,
) -> i32:
    """
    Inline free-threaded step for `VirtualSetIter` on mutable `set` (`1`=hit, `0`=exhausted, `-1`=deopt).
    Lock-free when uniquely owned/ST; inline `mutex_trylock`/`mutex_unlock` otherwise (zero stub-call overhead).
    """

    so = PySet(set_obj)
    locked: bool_ = False
    if not (so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(set_obj, tid)):
        if unlikely(not mutex_trylock(set_obj)):
            return -1
        locked = True

    start_used: i64 = load_i64(used_ptr)
    if unlikely(so.used != start_used):
        if locked:
            mutex_unlock(set_obj)
        return -1

    if start_used == 0:
        store_i64(pos_ptr, -1)
        store_i64(rem_ptr, 0)
        if locked:
            mutex_unlock(set_obj)
        return 0

    mask: i64 = so.mask
    tbl: ptr = so.table
    pos: i64 = load_i64(pos_ptr)
    rem: i64 = load_i64(rem_ptr)
    while u64(pos) <= u64(mask):
        k: ptr = load_ptr(tbl, pos * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            store_i64(pos_ptr, pos + 1)
            store_i64(rem_ptr, rem - 1)
            store_sr(next_slot, sr_new(k, tid))
            if locked:
                mutex_unlock(set_obj)
            return 1
        pos += 1

    store_i64(pos_ptr, -1)
    store_i64(rem_ptr, 0)
    if locked:
        mutex_unlock(set_obj)
    return 0


# cpy: Objects/setobject.c:setiter_iternext
@mir_fn
def ll_set_iter_step(
        set_obj: ptr,
        pos_ptr: ptr,
        used_ptr: ptr,
        rem_ptr: ptr,
        next_slot: ptr,
        tid: u64,
) -> i32:
    """Free-threaded locked step for `VirtualSetIter` on mutable `set` (`1`=hit, `0`=exhausted, `-1`=deopt)."""

    if unlikely(not mutex_trylock(set_obj)):
        return -1

    so = PySet(set_obj)
    start_used: i64 = load_i64(used_ptr)
    if unlikely(so.used != start_used):
        mutex_unlock(set_obj)
        return -1

    if start_used == 0:
        store_i64(pos_ptr, -1)
        store_i64(rem_ptr, 0)
        mutex_unlock(set_obj)
        return 0

    mask: i64 = so.mask
    tbl: ptr = so.table
    pos: i64 = load_i64(pos_ptr)
    rem: i64 = load_i64(rem_ptr)
    while u64(pos) <= u64(mask):
        k: ptr = load_ptr(tbl, pos * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            store_i64(pos_ptr, pos + 1)
            store_i64(rem_ptr, rem - 1)
            store_sr(next_slot, sr_new(k, tid))
            mutex_unlock(set_obj)
            return 1
        pos += 1

    store_i64(pos_ptr, -1)
    store_i64(rem_ptr, 0)
    mutex_unlock(set_obj)
    return 0


# cpy: Objects/dictobject.c:_Py_dict_lookup_threadsafe, Objects/dictobject.c:dictkeys_generic_lookup
@mir_inline
def dict_probe0_i64_inline(dict_obj: ptr, k: i64, tid: u64) -> ptr:
    """
    Fast inline probe-0 lookup for exact `dict`/`frozendict` with unboxed s59 `i64` key `k`:
    returns owned `val`, `NULL` (guaranteed miss), or `ptr(1)` (slow stub). Zero `BoxInt`!
    """

    h: i64 = -2 if k == -1 else k
    mp = PyDict(dict_obj)
    owned: bool_ = is_dict_lockfree(dict_obj, tid)
    if owned:
        if mp.ma_used == 0:
            return NULL
    elif mp.ob_tid != tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0:
        return ptr(1)

    dk: ptr = atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)
    kind: u8 = PyDictKeys(dk).dk_kind
    if kind in (DICT_KEYS_UNICODE, DICT_KEYS_SPLIT):
        if owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF):
            return NULL
        return ptr(1)

    if unlikely(kind != DICT_KEYS_GENERAL):
        return ptr(1)

    log2: u8 = PyDictKeys(dk).dk_log2_size
    if unlikely(log2 >= 16):
        return ptr(1)

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = i64(load_i8(idx_base, i64(i))) if log2 < 8 else i64(load_i16(idx_base, i64(i) * 2))
    if ix < 0:
        if ix == DKIX_EMPTY and (owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
            return NULL
        return ptr(1)

    gep: ptr = dictkeys_entries(dk) + ix * DICT_KEY_ENTRY_SIZE
    gek: ptr = atomic_load_ptr_acquire(gep + DICT_KEY_ENTRY_KEY_OFF)
    if unlikely(gek == NULL):
        return ptr(1)

    if owned:
        if load_i64(gep, DICT_KEY_ENTRY_HASH_OFF) != h or int_obj_eq_i64(gek, k) != 1:
            return ptr(1)
        vo: ptr = load_ptr(gep, DICT_KEY_ENTRY_VAL_OFF)
        if vo == NULL:
            return NULL
        incref(vo, tid)
        return vo

    # Shared dict: lock-free pointer match against immortal small-int singleton without dereferencing `gek`.
    if u64(k + SMALL_INT_NEG) >= u64(SMALL_INT_SPAN) or gek != (SMALL_INT_ZERO_ADDR + k * SMALL_INT_STRIDE):
        return ptr(1)

    vslot: ptr = gep + DICT_KEY_ENTRY_VAL_OFF
    vraw: ptr = atomic_load_ptr_acquire(vslot)
    if vraw == NULL:
        return NULL if dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF) else ptr(1)
    v: ptr = sr_try_new_compare_strong(vslot, vraw, tid)
    if unlikely(v == NULL):
        return ptr(1)
    if unlikely(dk != atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
        decref(v, tid)
        return ptr(1)
    return v


# cpy: Objects/dictobject.c:_PyDict_Contains_KnownHash
# cpy: Objects/dictobject.c:dictkeys_generic_lookup_threadsafe
@mir_inline
def dict_probe0_i64_contains_inline(dict_obj: ptr, k: i64, tid: u64) -> i32:
    """
    Fast inline probe-0 membership test for exact `dict`/`frozendict` with unboxed s59 `i64` key `k`:
    returns `1` (hit), `0` (guaranteed miss), or `-1` (slow stub). Zero `BoxInt`!
    """

    h: i64 = -2 if k == -1 else k
    mp = PyDict(dict_obj)
    owned: bool_ = is_dict_lockfree(dict_obj, tid)
    if owned:
        if mp.ma_used == 0:
            return 0
    elif mp.ob_tid != tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0:
        return -1

    dk: ptr = atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)
    kind: u8 = PyDictKeys(dk).dk_kind
    if kind in (DICT_KEYS_UNICODE, DICT_KEYS_SPLIT):
        if owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF):
            return 0
        return -1

    if unlikely(kind != DICT_KEYS_GENERAL):
        return -1

    log2: u8 = PyDictKeys(dk).dk_log2_size
    if unlikely(log2 >= 16):
        return -1

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = i64(load_i8(idx_base, i64(i))) if log2 < 8 else i64(load_i16(idx_base, i64(i) * 2))
    if ix < 0:
        if ix == DKIX_EMPTY and (owned or dk == atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
            return 0
        return -1

    gep: ptr = dictkeys_entries(dk) + ix * DICT_KEY_ENTRY_SIZE
    gek: ptr = atomic_load_ptr_acquire(gep + DICT_KEY_ENTRY_KEY_OFF)
    if unlikely(gek == NULL):
        return -1

    if owned:
        if load_i64(gep, DICT_KEY_ENTRY_HASH_OFF) != h or int_obj_eq_i64(gek, k) != 1:
            return -1
        return 1 if load_ptr(gep, DICT_KEY_ENTRY_VAL_OFF) != NULL else 0

    if u64(k + SMALL_INT_NEG) >= u64(SMALL_INT_SPAN) or gek != (SMALL_INT_ZERO_ADDR + k * SMALL_INT_STRIDE):
        return -1
    vraw: ptr = atomic_load_ptr_acquire(gep + DICT_KEY_ENTRY_VAL_OFF)
    if unlikely(dk != atomic_load_ptr_acquire(dict_obj + DICT_KEYS_OFF)):
        return -1
    return 1 if vraw != NULL else 0


# cpy: Objects/dictobject.c:_Py_dict_lookup, Objects/dictobject.c:dictkeys_generic_lookup
@mir_inline
def dict_probe_i64_inner(dict_obj: ptr, k: i64, out_val: ptr, tid: u64) -> i32:
    """
    Full-chain lookup for exact `dict`/`frozendict` with unboxed s59 `i64` key `k`:
    returns `1` (hit; writes owned value to `out_val` if non-NULL), `0` (definite miss), or `-1` (deopt).
    """

    mp = PyDict(dict_obj)
    locked: bool_ = False
    if not is_dict_lockfree(dict_obj, tid):
        if unlikely(not mutex_trylock(dict_obj)):
            return -1
        locked = True

    if mp.ma_used == 0:
        if locked:
            mutex_unlock(dict_obj)
        return 0

    keys: ptr = mp.ma_keys
    dk = PyDictKeys(keys)
    kind: u8 = dk.dk_kind
    if kind in (DICT_KEYS_UNICODE, DICT_KEYS_SPLIT):
        if locked:
            mutex_unlock(dict_obj)
        return 0

    if unlikely(kind != DICT_KEYS_GENERAL):
        if locked:
            mutex_unlock(dict_obj)
        return -1

    h: i64 = -2 if k == -1 else k
    mask: u64 = (u64(1) << u64(dk.dk_log2_size)) - 1
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    entries: ptr = dictkeys_entries(keys)
    while True:
        ix: i64 = dictkeys_get_index(keys, i)
        if ix >= 0:
            gep: ptr = entries + ix * DICT_KEY_ENTRY_SIZE
            if load_i64(gep, DICT_KEY_ENTRY_HASH_OFF) == h:
                gek: ptr = load_ptr(gep, DICT_KEY_ENTRY_KEY_OFF)
                if gek != NULL:
                    eq: i32 = int_obj_eq_i64(gek, k)
                    if eq == 1:
                        val: ptr = load_ptr(gep, DICT_KEY_ENTRY_VAL_OFF)
                        if val == NULL:
                            if locked:
                                mutex_unlock(dict_obj)
                            return 0
                        if out_val != NULL:
                            incref(val, tid)
                            store_ptr(out_val, val)
                        if locked:
                            mutex_unlock(dict_obj)
                        return 1
                    if eq < 0:
                        if locked:
                            mutex_unlock(dict_obj)
                        return -1

        elif ix == DKIX_EMPTY:
            if locked:
                mutex_unlock(dict_obj)
            return 0

        perturb >>= 5
        i = mask & (i * 5 + perturb + 1)


# cpy: Objects/dictobject.c:dict_contains, Objects/dictobject.c:_PyDict_Contains_KnownHash
@mir_fn
def ll_contains_dict_int(dict_obj: ptr, k: i64, tid: u64) -> i32:
    return dict_probe_i64_inner(dict_obj, k, NULL, tid)


# cpy: Objects/dictobject.c:_PyDict_Subscript
@mir_fn
def ll_dict_get_exact_i64(dict_obj: ptr, k: i64, tid: u64) -> ptr:
    out: ptr = stack_alloc(8)
    rc: i32 = dict_probe_i64_inner(dict_obj, k, out, tid)
    if rc == 1:
        return load_ptr(out)
    return NULL


# cpy: Objects/dictobject.c:PyDict_GetItemRef
@mir_fn
def ll_dict_get_status_i64(dict_obj: ptr, k: i64, tid: u64) -> ptr:
    out: ptr = stack_alloc(8)
    rc: i32 = dict_probe_i64_inner(dict_obj, k, out, tid)
    if rc == 1:
        return load_ptr(out)
    if rc == 0:
        return NULL
    return ptr(1)


# cpy: Objects/dictobject.c:dict_get_impl
@mir_fn
def ll_dict_get_default_i64(dict_obj: ptr, k: i64, default: ptr, tid: u64) -> ptr:
    out: ptr = stack_alloc(8)
    rc: i32 = dict_probe_i64_inner(dict_obj, k, out, tid)
    if rc == 1:
        return load_ptr(out)
    if rc == 0:
        incref(default, tid)
        return default
    return NULL


# cpy: Objects/dictobject.c:_PyDict_StoreSubscript, Objects/dictobject.c:insertdict
@mir_fn
def ll_store_subscr_dict_int_keep(
        dict_obj: ptr,
        k: i64,
        value_bits: sr,
        old_out: ptr,
        tstate: ptr,
        tid: u64,
) -> i32:
    """
    Pure C `d[k] = val` for exact `dict` and unboxed s59 `i64` key `k`: zero `BoxInt` on overwrite hit;
    small-int / freelist boxing on insert; returns 1 on success (`old_out` holds overwritten ref or NULL), 0 on deopt.
    """

    h: i64 = -2 if k == -1 else k
    mp = PyDict(dict_obj)
    locked: bool_ = False
    if not (mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(dict_obj, tid)):
        if unlikely(not mutex_trylock(dict_obj)):
            return 0
        locked = True

    if unlikely((mp.ma_watcher_tag & DICT_WATCHER_MASK) != 0 or mp.ma_values != NULL):
        if locked:
            mutex_unlock(dict_obj)
        return 0

    keys: ptr = mp.ma_keys
    dk = PyDictKeys(keys)
    kind: u8 = dk.dk_kind
    if mp.ma_used > 0 and kind == DICT_KEYS_GENERAL:
        if unlikely(dk.dk_refcnt != 1):
            if locked:
                mutex_unlock(dict_obj)
            return 0

        gmask: u64 = (u64(1) << u64(dk.dk_log2_size)) - 1
        gperturb: u64 = u64(h)
        gi: u64 = gperturb & gmask
        gfirst_dummy: u64 = U64_MAX
        gentries: ptr = dictkeys_entries(keys)
        while True:
            gix: i64 = dictkeys_get_index(keys, gi)
            if gix >= 0:
                gep: ptr = gentries + gix * DICT_KEY_ENTRY_SIZE
                if load_i64(gep, DICT_KEY_ENTRY_HASH_OFF) == h:
                    gek: ptr = load_ptr(gep, DICT_KEY_ENTRY_KEY_OFF)
                    if gek != NULL:
                        eq: i32 = int_obj_eq_i64(gek, k)
                        if eq < 0:
                            if locked:
                                mutex_unlock(dict_obj)
                            return 0
                        if eq == 1:
                            gold_v: ptr = load_ptr(gep, DICT_KEY_ENTRY_VAL_OFF)
                            gnew_v: ptr = sr_as_obj_steal(value_bits, tid)
                            if locked:
                                atomic_store_ptr_release(gep + DICT_KEY_ENTRY_VAL_OFF, gnew_v)
                            else:
                                store_ptr(gep, DICT_KEY_ENTRY_VAL_OFF, gnew_v)
                            if gold_v == NULL:
                                mp.ma_used = mp.ma_used + 1
                            dk.dk_version = u32(0)
                            if locked:
                                mutex_unlock(dict_obj)
                            store_sr(old_out, sr_steal(gold_v) if gold_v != NULL else STACKREF_NULL)
                            return 1

            elif gix == DKIX_EMPTY:
                if (
                    (not locked or (mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0))
                    and dk.dk_usable > 0
                ):
                    new_k: ptr = _box_s59_for_set(k, tstate, tid)
                    if unlikely(new_k == NULL):
                        if locked:
                            mutex_unlock(dict_obj)
                        return 0
                    gslot: u64 = gfirst_dummy if gfirst_dummy != U64_MAX else gi
                    gn: i64 = dk.dk_nentries
                    gne: ptr = gentries + gn * DICT_KEY_ENTRY_SIZE
                    dk.dk_version = u32(0)
                    atomic_store_i64_relaxed(gne, DICT_KEY_ENTRY_HASH_OFF, h)
                    store_ptr(gne, DICT_KEY_ENTRY_KEY_OFF, new_k)
                    store_ptr(gne, DICT_KEY_ENTRY_VAL_OFF, sr_as_obj_steal(value_bits, tid))
                    dictkeys_set_index(keys, gslot, gn)
                    dk.dk_nentries = gn + 1
                    dk.dk_usable = dk.dk_usable - 1
                    mp.ma_used = mp.ma_used + 1
                    if locked:
                        mutex_unlock(dict_obj)
                    store_sr(old_out, STACKREF_NULL)
                    return 1
                break

            elif gix == DKIX_DUMMY and gfirst_dummy == U64_MAX:
                gfirst_dummy = gi

            gperturb >>= 5
            gi = gmask & (gi * 5 + gperturb + 1)

    elif mp.ma_used > 0 and kind != DICT_KEYS_UNICODE:
        if locked:
            mutex_unlock(dict_obj)
        return 0

    # Key is definitely absent (empty dict, unicode-only dict, or DKIX_EMPTY above): insert via CPython API.
    ins_k: ptr = _box_s59_for_set(k, tstate, tid)
    if unlikely(ins_k == NULL):
        if locked:
            mutex_unlock(dict_obj)
        return 0
    val_obj: ptr = sr_as_obj_borrow(value_bits)
    if locked:
        mutex_unlock(dict_obj)
    set_rc: i32 = cpy.PyDict_SetItem_KnownHash(dict_obj, ins_k, val_obj, h)
    decref(ins_k, tid)
    if unlikely(set_rc < 0):
        cpy.PyErr_Clear()
        return 0
    sr_close(value_bits, tid)
    store_sr(old_out, STACKREF_NULL)
    return 1


# cpy: Objects/setobject.c:set_isdisjoint_impl
@mir_fn
def ll_set_isdisjoint_pure(a: ptr, b: ptr, tid: u64) -> i32:
    sa = PySet(a)
    sb = PySet(b)
    ta: ptr = sa.ob_type
    tb: ptr = sb.ob_type
    a_set: bool_ = ta == SET_TYPE_ADDR
    b_set: bool_ = tb == SET_TYPE_ADDR
    if unlikely((not a_set and ta != FROZENSET_TYPE_ADDR) or (not b_set and tb != FROZENSET_TYPE_ADDR)):
        return -1
    need_a: bool_ = a_set and not (
        sa.ob_tid == tid and (sa.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(a, tid)
    )
    need_b: bool_ = b_set and a != b and not (
        sb.ob_tid == tid and (sb.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(b, tid)
    )
    if need_a:
        if unlikely(not mutex_trylock(a)):
            return -1
    if need_b:
        if unlikely(not mutex_trylock(b)):
            if need_a:
                mutex_unlock(a)
            return -1
    if sa.used == 0 or sb.used == 0:
        unlock_pair(need_a, a, need_b, b)
        return 1
    if a == b:
        unlock_pair(need_a, a, need_b, b)
        return 0
    small_p: ptr = a if sa.mask <= sb.mask else b
    big_p: ptr = b if small_p == a else a
    small_s = PySet(small_p)
    n: i64 = small_s.mask + 1
    tbl: ptr = small_s.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                unlock_pair(need_a, a, need_b, b)
                return -1
            found: i32 = set_probe_owned_kh(
                KEY_ANY, big_p, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), NULL,
            )
            if found < 0:
                unlock_pair(need_a, a, need_b, b)
                return -1
            if found == 1:
                unlock_pair(need_a, a, need_b, b)
                return 0

        i += 1

    unlock_pair(need_a, a, need_b, b)
    return 1


##
# String & polymorphic pure containment


# cpy: Objects/unicodeobject.c:PyUnicode_Contains
@mir_inline
def contains_str_fast(haystack: ptr, needle: ptr) -> i32:
    nu = PyUnicode(needle)
    hu = PyUnicode(haystack)
    if (
            nu.length == 1
            and (nu.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE
            and (hu.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE
    ):
        hlen: i64 = hu.length
        if hlen == 0:
            return 0
        ch: i32 = i32(load_u8(needle, ASCII_OBJECT_SIZE))
        return 1 if cpy.memchr(haystack + ASCII_OBJECT_SIZE, ch, u64(hlen)) != NULL else 0

    return cpy.PyUnicode_Contains(haystack, needle)


# cpy: Objects/unicodeobject.c:PyUnicode_Contains
@mir_fn
def paal_contains_str(haystack: ptr, needle: ptr) -> i32:
    return contains_str_fast(haystack, needle)


# cpy: Objects/abstract.c:PySequence_Contains, Objects/tupleobject.c:tuple_contains
# cpy: Objects/listobject.c:list_contains
@mir_fn
def ll_contains_pure(haystack: ptr, needle: ptr, tid: u64) -> i32:
    htp: ptr = PyObj(haystack).ob_type
    if htp == UNICODE_TYPE_ADDR:
        return contains_str_fast(haystack, needle) if PyObj(needle).ob_type == UNICODE_TYPE_ADDR else -1
    if htp in (DICT_TYPE_ADDR, FROZENDICT_TYPE_ADDR):
        return stub_call(ll_dict_probe_any_noout, haystack, needle, tid)
    if htp in (SET_TYPE_ADDR, FROZENSET_TYPE_ADDR):
        return stub_call(ll_set_probe_pure, haystack, needle, tid)

    if htp == TUPLE_TYPE_ADDR:
        t = PyTuple(haystack)
        n: i64 = t.ob_size
        i: i64 = 0
        while i < n:
            eq: i32 = pure_key_equal(t.ob_item[i], needle)
            if eq != 0:
                return eq
            i += 1

        return 0

    if htp == LIST_TYPE_ADDR:
        if unlikely(not mutex_trylock(haystack)):
            return -1
        l_obj = PyList(haystack)
        n_l: i64 = l_obj.ob_size
        items_l: ptr = l_obj.ob_item
        i_l: i64 = 0
        res_l: i32 = 0
        while i_l < n_l:
            eq_l: i32 = pure_key_equal(load_ptr(items_l, i_l * 8), needle)
            if eq_l != 0:
                res_l = eq_l
                break

            i_l += 1

        mutex_unlock(haystack)
        return res_l

    return -1


# cpy: Objects/listobject.c:list_contains
@mir_fn
def ll_contains_list_int(lst: ptr, needle: i64, tstate: ptr) -> i32:
    st_fast: bool_ = (
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
        and _st_fast_ts(tstate)
    )
    if not st_fast:
        if unlikely(not mutex_trylock(lst)):
            return -1

    l_obj = PyList(lst)
    n: i64 = l_obj.ob_size
    items: ptr = l_obj.ob_item
    i: i64 = 0
    res: i32 = 0
    while i < n:
        item: ptr = load_ptr(items, i * 8)
        tp: ptr = PyObj(item).ob_type
        if tp == INT_TYPE_ADDR:
            lg = PyLong(item)
            tag: u64 = lg.lv_tag
            if tag < u64(LONG_BOTH_COMPACT_LIMIT):
                sign: i64 = 1 - i64(tag & u64(LONG_SIGN_MASK))
                val: i64 = sign * i64(lg.ob_digit[0])
                if val == needle:
                    res = 1
                    break
            else:
                res = -1
                break

        elif tp == BOOL_TYPE_ADDR:
            bval: i64 = 1 if item == TRUE_ADDR else 0
            if bval == needle:
                res = 1
                break

        elif item == NONE_ADDR or tp == UNICODE_TYPE_ADDR:
            pass

        else:
            res = -1
            break

        i += 1

    if not st_fast:
        mutex_unlock(lst)
    return res


# cpy: Objects/listobject.c:list_contains
@mir_fn
def ll_contains_list_pure(lst: ptr, needle: ptr, tstate: ptr) -> i32:
    st_fast: bool_ = (
        atomic_load_u8_relaxed(lst, OB_MUTEX_OFF) == u8(0)
        and _st_fast_ts(tstate)
    )
    if not st_fast:
        if unlikely(not mutex_trylock(lst)):
            return -1

    l_obj = PyList(lst)
    n: i64 = l_obj.ob_size
    items: ptr = l_obj.ob_item
    i: i64 = 0
    res: i32 = 0
    while i < n:
        eq: i32 = pure_key_equal(load_ptr(items, i * 8), needle)
        if eq != 0:
            res = eq
            break

        i += 1

    if not st_fast:
        mutex_unlock(lst)
    return res


# cpy: Objects/dictobject.c:dict_contains
@mir_fn
def ll_dict_probe_any_noout(dict_obj: ptr, key: ptr, tid: u64) -> i32:
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return -1
    return dict_probe_dispatch(KEY_ANY, dict_obj, key, load_i64(hbuf), load_i32(sbuf), NULL, tid)


##
# Managed instance dicts & planned STORE_ATTR helpers


# cpy: Include/internal/pycore_object.h:_PyObject_GetManagedDict
@mir_inline
def get_managed_dict(obj: ptr) -> ptr:
    return atomic_load_ptr_acquire(obj + MANAGED_DICT_OFF)


# cpy: Include/internal/pycore_object.h:_PyObject_InlineValues
@mir_inline
def get_inline_values(obj: ptr) -> ptr:
    return obj + PyType(PyObj(obj).ob_type).tp_basicsize


# cpy: Include/internal/pycore_dict.h:_PyDictValues_AddToInsertionOrder
@mir_inline
def dictvalues_add_to_insertion_order(values: ptr, ix: i64) -> None:
    dv = PyDictValues(values)
    cap: i64 = i64(dv.capacity)
    sz: i64 = i64(dv.size)
    store_u8(values + DICTVALUES_VALUES_OFF + cap * 8 + sz, u8(ix))
    atomic_store_u8_release(values + DICTVALUES_SIZE_OFF, u8(sz + 1))


# cpy: Python/bytecodes.c:_STORE_ATTR_INSTANCE_VALUE, Objects/dictobject.c:store_instance_attr_lock_held
@mir_inline
def store_attr_values_fresh_inline(owner: ptr, stolen_value: ptr, offset: i64) -> None:
    slot: ptr = owner + offset
    store_ptr(slot, stolen_value)
    values: ptr = get_inline_values(owner)
    ix: i64 = (slot - (values + DICTVALUES_VALUES_OFF)) >> 3
    dictvalues_add_to_insertion_order(values, ix)


# cpy: Objects/object.c:_PyObject_GenericGetAttrWithDict
# cpy: Include/internal/pycore_object.h:_PyObject_GetManagedDict
@mir_fn
def ll_load_managed_dict(owner: ptr, name: ptr, fallback: ptr, tid: u64) -> ptr:
    owned: bool_ = PyObj(owner).ob_tid == tid and is_unique_unlocked(owner, tid)
    dict_obj: ptr = NULL
    if owned:
        dict_obj = get_managed_dict(owner)
    else:
        if unlikely(not mutex_trylock(owner)):
            return NULL
        dict_obj = get_managed_dict(owner)
        if dict_obj != NULL:
            incref(dict_obj, tid)
        mutex_unlock(owner)

    if unlikely(dict_obj == NULL or PyObj(dict_obj).ob_type != DICT_TYPE_ADDR):
        if not owned and dict_obj != NULL:
            decref(dict_obj, tid)
        return NULL

    vbuf: ptr = stack_alloc(8)
    rc: i32 = dict_probe_dispatch(KEY_STR, dict_obj, name, str_hash_fast(name), 1, vbuf, tid)
    if not owned:
        decref(dict_obj, tid)
    if rc == 1:
        return load_ptr(vbuf)

    if rc == 0:
        if fallback != NULL:
            incref(fallback, tid)
            return fallback

        return ptr(1)

    return NULL


# cpy: Objects/object.c:_PyObject_GenericGetAttrWithDict
# cpy: Include/internal/pycore_object.h:_PyObject_GetManagedDict
@mir_fn
def ll_managed_dict_lacks(owner: ptr, name: ptr, tid: u64) -> i32:
    owned: bool_ = PyObj(owner).ob_tid == tid and is_unique_unlocked(owner, tid)
    dict_obj: ptr = NULL
    if owned:
        dict_obj = get_managed_dict(owner)
    else:
        if unlikely(not mutex_trylock(owner)):
            return 0
        dict_obj = get_managed_dict(owner)
        if dict_obj != NULL:
            incref(dict_obj, tid)
        mutex_unlock(owner)

    if unlikely(dict_obj == NULL or PyObj(dict_obj).ob_type != DICT_TYPE_ADDR):
        if not owned and dict_obj != NULL:
            decref(dict_obj, tid)
        return 0

    rc: i32 = dict_probe_dispatch(KEY_STR, dict_obj, name, str_hash_fast(name), 1, NULL, tid)
    if not owned:
        decref(dict_obj, tid)
    return 1 if rc == 0 else 0


# cpy: Python/bytecodes.c:_STORE_ATTR_INSTANCE_VALUE, Objects/dictobject.c:store_instance_attr_lock_held
@mir_fn
def paal_store_attr_values(owner: ptr, value_bits: sr, version: u32, offset: i64) -> i32:
    if unlikely(not mutex_trylock(owner)):
        return 0

    if unlikely(
            PyType(PyObj(owner).ob_type).tp_version_tag != version
            or get_managed_dict(owner) != NULL
            or PyDictValues(get_inline_values(owner)).valid == 0,
    ):
        mutex_unlock(owner)
        return 0

    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    new_val: ptr = stub_call(paal_sr_as_object_steal, value_bits)
    atomic_store_ptr_release(slot, new_val)
    if old_val == NULL:
        values: ptr = get_inline_values(owner)
        ix: i64 = (slot - (values + DICTVALUES_VALUES_OFF)) >> 3
        dictvalues_add_to_insertion_order(values, ix)

    mutex_unlock(owner)
    if old_val != NULL:
        cpy.Py_DecRef(old_val)
    return 1


# cpy: Python/bytecodes.c:_STORE_ATTR_INSTANCE_VALUE
@mir_fn
def paal_store_attr_values_fresh(owner: ptr, stolen_value: ptr, offset: i64) -> None:
    store_attr_values_fresh_inline(owner, stolen_value, offset)


# cpy: Python/bytecodes.c:_STORE_ATTR_SLOT
@mir_fn
def paal_store_attr_slot(owner: ptr, value_bits: sr, version: u32, offset: i64) -> i32:
    if unlikely(
            (version != u32(0) and PyType(PyObj(owner).ob_type).tp_version_tag != version)
            or not mutex_trylock(owner),
    ):
        return 0
    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    atomic_store_ptr_release(slot, stub_call(paal_sr_as_object_steal, value_bits))
    mutex_unlock(owner)
    if old_val != NULL:
        cpy.Py_DecRef(old_val)
    return 1


# cpy: Python/bytecodes.c:_STORE_ATTR_SLOT
@mir_fn
def ll_store_attr_slot(owner: ptr, value_bits: sr, version: u32, offset: i64, tid: u64) -> i32:
    if version != u32(0) and unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version):
        return 0

    if is_unique_unlocked(owner, tid):
        slot0: ptr = owner + offset
        old0: ptr = load_ptr(slot0)
        store_ptr(slot0, sr_as_obj_steal(value_bits, tid))
        if old0 != NULL:
            decref(old0, tid)
        return 1

    if unlikely(not mutex_trylock(owner)):
        return 0
    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    atomic_store_ptr_release(slot, sr_as_obj_steal(value_bits, tid))
    mutex_unlock(owner)
    if old_val != NULL:
        decref(old_val, tid)
    return 1


# cpy: Python/bytecodes.c:_STORE_ATTR_SLOT
@mir_inline
def store_attr_slot_keep_inline(owner: ptr, value_bits: sr, version: u32, offset: i64, tid: u64) -> sr:
    if version != u32(0) and unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version):
        return sr(0)

    if is_unique_unlocked(owner, tid):
        slot0: ptr = owner + offset
        old0: ptr = load_ptr(slot0)
        store_ptr(slot0, sr_as_obj_steal(value_bits, tid))
        return sr_steal(old0) if old0 != NULL else sr(STACKREF_NULL)

    if unlikely(not mutex_trylock(owner)):
        return sr(0)
    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    atomic_store_ptr_release(slot, sr_as_obj_steal(value_bits, tid))
    mutex_unlock(owner)
    return sr_steal(old_val) if old_val != NULL else sr(STACKREF_NULL)


# cpy: Python/bytecodes.c:_STORE_ATTR_SLOT
@mir_inline
def store_attr_slot_keep_fast_inline(
        owner: ptr, value_bits: sr, version: u32, offset: i64, tstate: ptr, tid: u64,
) -> sr:
    if version != u32(0) and unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version):
        return sr(0)
    if unlikely(atomic_load_u8_relaxed(owner, OB_MUTEX_OFF) != u8(0)):
        return sr(0)
    if _st_fast_ts(tstate) or is_unique_unlocked(owner, tid):
        slot0: ptr = owner + offset
        old0: ptr = load_ptr(slot0)
        store_ptr(slot0, sr_as_obj_steal(value_bits, tid))
        return sr_steal(old0) if old0 != NULL else sr(STACKREF_NULL)
    if unlikely(not mutex_trylock(owner)):
        return sr(0)
    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    atomic_store_ptr_release(slot, sr_as_obj_steal(value_bits, tid))
    mutex_unlock(owner)
    return sr_steal(old_val) if old_val != NULL else sr(STACKREF_NULL)


# cpy: Python/bytecodes.c:_STORE_ATTR_INSTANCE_VALUE, Objects/dictobject.c:store_instance_attr_lock_held
@mir_inline
def store_attr_values_keep_fast_inline(
        owner: ptr, value_bits: sr, version: u32, offset: i64, tstate: ptr, tid: u64,
) -> sr:
    tp: ptr = PyObj(owner).ob_type
    if unlikely(PyType(tp).tp_version_tag != version):
        return sr(0)
    if unlikely(atomic_load_u8_relaxed(owner, OB_MUTEX_OFF) != u8(0)):
        return sr(0)
    if _st_fast_ts(tstate) or is_unique_unlocked(owner, tid):
        if unlikely(load_ptr(owner, MANAGED_DICT_OFF) != NULL):
            return sr(0)
        vals: ptr = owner + PyType(tp).tp_basicsize
        if unlikely(PyDictValues(vals).valid == 0):
            return sr(0)
        slot: ptr = owner + offset
        old0: ptr = load_ptr(slot)
        store_ptr(slot, sr_as_obj_steal(value_bits, tid))
        if unlikely(old0 == NULL):
            ix: i64 = (slot - (vals + DICTVALUES_VALUES_OFF)) >> 3
            dv = PyDictValues(vals)
            cap: i64 = i64(dv.capacity)
            sz: i64 = i64(dv.size)
            store_u8(vals + DICTVALUES_VALUES_OFF + cap * 8 + sz, u8(ix))
            atomic_store_u8_release(vals + DICTVALUES_SIZE_OFF, u8(sz + 1))
            return sr(STACKREF_NULL)

        return sr_steal(old0)

    if unlikely(not mutex_trylock(owner)):
        return sr(0)
    tp_mt: ptr = PyObj(owner).ob_type
    if unlikely(PyType(tp_mt).tp_version_tag != version or load_ptr(owner, MANAGED_DICT_OFF) != NULL):
        mutex_unlock(owner)
        return sr(0)
    vals_mt: ptr = owner + PyType(tp_mt).tp_basicsize
    if unlikely(PyDictValues(vals_mt).valid == 0):
        mutex_unlock(owner)
        return sr(0)
    slot_mt: ptr = owner + offset
    old_mt: ptr = load_ptr(slot_mt)
    if unlikely(old_mt == NULL):
        mutex_unlock(owner)
        return sr(0)
    atomic_store_ptr_release(slot_mt, sr_as_obj_steal(value_bits, tid))
    mutex_unlock(owner)
    return sr_steal(old_mt)


# cpy: Objects/dictobject.c:PyDict_Copy, Objects/dictobject.c:copy_lock_held_untracked
@mir_fn
def ll_dict_copy(d_obj: ptr) -> ptr:
    """
    Free-threaded `dict.copy()` bypassing CPython 3.15.3t's `PyDict_Copy` nested-critical-section `sched_yield` storm
    when `ma_used < (dk_nentries * 2) // 3` (dictobject.c:4505-4636): fast-copy compact dicts via `PyDict_Copy`, and
    merge sparse/non-compact dicts into a fresh dict via `PyDict_Merge` without an outer critical section.
    """

    mp = PyDict(d_obj)
    if unlikely(not _st_fast_global() and (mp.ob_gc_bits & GC_BITS_SHARED) == 0):
        return cpy.PyDict_Copy(d_obj)
    used: i64 = mp.ma_used
    vals: ptr = mp.ma_values
    keys: ptr = atomic_load_ptr_acquire(d_obj + OBJ.dict_keys_offset)
    dk = PyDictKeys(keys)
    if vals != NULL or used * 3 >= dk.dk_nentries * 2:
        return cpy.PyDict_Copy(d_obj)
    out: ptr = (
        cpy.PyDict_New()
        if dk.dk_kind == u8(DICT_KEYS_UNICODE)
        else cpy._PyDict_NewPresized(used)  # noqa: SLF001
    )
    if unlikely(out == NULL):
        return NULL
    if unlikely(cpy.PyDict_Merge(out, d_obj, 1) < 0):
        cpy.Py_DecRef(out)
        return NULL
    return out


# cpy: Python/bytecodes.c:_STORE_ATTR_SLOT
@mir_fn
def ll_store_attr_slot_keep(owner: ptr, value_bits: sr, version: u32, offset: i64, old_out: ptr, tid: u64) -> i32:
    res: sr = store_attr_slot_keep_inline(owner, value_bits, version, offset, tid)
    if unlikely(u64(res) == u64(0)):
        return 0
    store_sr(old_out, res)
    return 1


# cpy: Python/bytecodes.c:_STORE_ATTR_INSTANCE_VALUE, Objects/dictobject.c:_PyObject_StoreInstanceAttribute
@mir_fn
def ll_store_attr_values_named(owner: ptr, value_bits: sr, version: u32, offset: i64, name: ptr, tid: u64) -> i32:
    if is_unique_unlocked(owner, tid):
        if unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version):
            return 0
        md0: ptr = load_ptr(owner, MANAGED_DICT_OFF)
        vals0: ptr = get_inline_values(owner)
        if md0 == NULL and PyDictValues(vals0).valid != 0:
            slot0: ptr = owner + offset
            old0: ptr = load_ptr(slot0)
            store_ptr(slot0, sr_as_obj_steal(value_bits, tid))
            if old0 == NULL:
                ix0: i64 = (slot0 - (vals0 + DICTVALUES_VALUES_OFF)) >> 3
                dictvalues_add_to_insertion_order(vals0, ix0)
            else:
                decref(old0, tid)

            return 1

    if unlikely(not mutex_trylock(owner)):
        return 0

    if unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version):
        mutex_unlock(owner)
        return 0

    mdict: ptr = get_managed_dict(owner)
    values: ptr = get_inline_values(owner)
    valid: u8 = PyDictValues(values).valid
    if mdict == NULL and valid != 0:
        slot: ptr = owner + offset
        old_val: ptr = load_ptr(slot)
        atomic_store_ptr_release(slot, sr_as_obj_steal(value_bits, tid))
        if old_val == NULL:
            ix: i64 = (slot - (values + DICTVALUES_VALUES_OFF)) >> 3
            dictvalues_add_to_insertion_order(values, ix)

        mutex_unlock(owner)
        if old_val != NULL:
            decref(old_val, tid)
        return 1

    if (
            name != NULL
            and mdict != NULL
            and PyObj(mdict).ob_type == DICT_TYPE_ADDR
            and PyObj(owner).ob_tid == tid
            and valid == 0
    ):
        incref(mdict, tid)
        mutex_unlock(owner)
        old_buf: ptr = stack_alloc(8)
        store_sr(old_buf, STACKREF_NULL)
        rc: i32 = dict_store_dispatch(KEY_STR, mdict, name, str_hash_fast(name), 1, value_bits, old_buf, tid)
        decref(mdict, tid)
        if rc != 0:
            old_sr: sr = load_sr(old_buf)
            if old_sr != STACKREF_NULL:
                sr_close(old_sr, tid)
            return 1

        return 0

    mutex_unlock(owner)
    return 0


# cpy: Python/bytecodes.c:_STORE_ATTR_INSTANCE_VALUE, Objects/dictobject.c:_PyObject_StoreInstanceAttribute
@mir_fn
def ll_store_attr_values_keep_named(
        owner: ptr,
        value_bits: sr,
        version: u32,
        offset: i64,
        name: ptr,
        old_out: ptr,
        tid: u64,
) -> i32:
    if is_unique_unlocked(owner, tid):
        if unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version):
            return 0
        md0: ptr = load_ptr(owner, MANAGED_DICT_OFF)
        vals0: ptr = get_inline_values(owner)
        if md0 == NULL and PyDictValues(vals0).valid != 0:
            slot0: ptr = owner + offset
            old0: ptr = load_ptr(slot0)
            store_ptr(slot0, sr_as_obj_steal(value_bits, tid))
            if old0 == NULL:
                ix0: i64 = (slot0 - (vals0 + DICTVALUES_VALUES_OFF)) >> 3
                dictvalues_add_to_insertion_order(vals0, ix0)

            store_sr(old_out, sr_steal(old0) if old0 != NULL else STACKREF_NULL)
            return 1

    if unlikely(not mutex_trylock(owner)):
        return 0

    if unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version):
        mutex_unlock(owner)
        return 0

    mdict: ptr = get_managed_dict(owner)
    values: ptr = get_inline_values(owner)
    valid: u8 = PyDictValues(values).valid
    if mdict == NULL and valid != 0:
        slot: ptr = owner + offset
        old_val: ptr = load_ptr(slot)
        atomic_store_ptr_release(slot, sr_as_obj_steal(value_bits, tid))
        if old_val == NULL:
            ix: i64 = (slot - (values + DICTVALUES_VALUES_OFF)) >> 3
            dictvalues_add_to_insertion_order(values, ix)

        mutex_unlock(owner)
        store_sr(old_out, sr_steal(old_val) if old_val != NULL else STACKREF_NULL)
        return 1

    if (
            name != NULL
            and mdict != NULL
            and PyObj(mdict).ob_type == DICT_TYPE_ADDR
            and PyObj(owner).ob_tid == tid
            and valid == 0
    ):
        incref(mdict, tid)
        mutex_unlock(owner)
        rc: i32 = dict_store_dispatch(KEY_STR, mdict, name, str_hash_fast(name), 1, value_bits, old_out, tid)
        decref(mdict, tid)
        return rc

    mutex_unlock(owner)
    return 0


##
# Dynamic method resolution for fused `getattr(obj, name)(*args)` (seqlock absent-key + deferred-RC method cache)


# cpy: Objects/object.c:_PyObject_GetMethod, Objects/dictobject.c:_PyObject_TryGetInstanceAttribute
@mir_fn
def ll_resolve_method(obj: ptr, name: ptr, tid: u64) -> ptr:
    if unlikely(PyObj(name).ob_type != UNICODE_TYPE_ADDR):
        return NULL
    tp: ptr = PyObj(obj).ob_type
    t = PyType(tp)
    if unlikely(t.tp_getattro != GENERIC_GETATTR_ADDR):
        return NULL
    ae: ptr = NULL
    split_keys: ptr = NULL
    keys_ver: u32 = u32(0)
    tp_ver: u32 = t.tp_version_tag
    can_cache: bool_ = False
    flags: u64 = t.tp_flags
    if (flags & u64(TPFLAGS_MANAGED_DICT)) != u64(0):
        inline_heap: u64 = u64(TPFLAGS_INLINE_VALUES | TPFLAGS_HEAPTYPE)
        if (flags & inline_heap) == inline_heap:
            values: ptr = obj + t.tp_basicsize
            if unlikely(PyDictValues(values).valid == u8(0)):
                return NULL
            keys: ptr = load_ptr(tp, HEAPTYPE_CACHED_KEYS_OFF)
            if unlikely(keys == NULL or PyDictKeys(keys).dk_kind != u8(DICT_KEYS_SPLIT)):
                return NULL
            split_keys = keys
            keys_ver = PyDictKeys(keys).dk_version
            absent: bool_ = False
            if keys_ver != u32(0) and PyObj(name).ob_ref_local == u32(IMMORTAL_LOCAL):
                slot_idx: u64 = ((u64(keys) ^ u64(name)) * u64(ABSENT_KEY_HASH_MULT)) >> u64(54)
                ae = ptr(ABSENT_KEY_CACHE_ADDR) + i64(slot_idx) * 64
                s1: u64 = atomic_load_u64_acquire(ae)
                if (s1 & u64(1)) == u64(0) and s1 != u64(0):
                    ck: ptr = atomic_load_ptr_acquire(ae + 16)
                    cn: ptr = atomic_load_ptr_acquire(ae + 24)
                    cvers: u64 = atomic_load_u64_acquire(ae + 32)
                    ctp: ptr = atomic_load_ptr_acquire(ae + 40)
                    cfn: ptr = atomic_load_ptr_acquire(ae + 48)
                    s2: u64 = atomic_load_u64_acquire(ae)
                    if s1 == s2 and ck == keys and cn == name and (cvers >> u64(32)) == u64(keys_ver):
                        if unlikely(PyDictValues(values).valid == u8(0) or PyDictKeys(keys).dk_version != keys_ver):
                            return NULL

                        if (
                                cfn != NULL
                                and tp_ver != u32(0)
                                and ctp == tp
                                and (cvers & u64(0xFFFFFFFF)) == u64(tp_ver)
                                and t.tp_version_tag == tp_ver
                        ):
                            incref(cfn, tid)
                            return cfn

                        absent = True
                        can_cache = True

            if not absent:
                nentries0: i64 = PyDictKeys(keys).dk_nentries
                h: i64 = str_hash_fast(name)
                mask: u64 = (u64(1) << u64(PyDictKeys(keys).dk_log2_size)) - u64(1)
                perturb: u64 = u64(h)
                pi: u64 = perturb & mask
                entries: ptr = dictkeys_entries(keys)
                found_ix: i64 = -1
                while True:
                    ix: i64 = dictkeys_get_index(keys, pi)
                    if ix >= 0:
                        ep: ptr = entries + ix * DICT_UNICODE_ENTRY_SIZE
                        kslot: ptr = ep + DICT_UNICODE_ENTRY_KEY_OFF
                        ek: ptr = atomic_load_ptr_acquire(kslot)
                        if ek == name:
                            found_ix = ix
                            break

                        if ek == NULL:
                            return NULL
                        if PyObj(ek).ob_ref_local == u32(IMMORTAL_LOCAL):
                            if PyUnicode(ek).hash == h and cpy.PyUnicode_Equal(ek, name) != 0:
                                found_ix = ix
                                break
                        else:
                            taken_k: ptr = sr_try_new_compare_strong(kslot, ek, tid)
                            if unlikely(taken_k == NULL):
                                return NULL
                            eq: bool_ = PyUnicode(taken_k).hash == h and cpy.PyUnicode_Equal(taken_k, name) != 0
                            decref(taken_k, tid)
                            if eq:
                                found_ix = ix
                                break

                    elif ix == DKIX_EMPTY:
                        found_ix = -1
                        break

                    perturb >>= 5
                    pi = mask & (pi * 5 + perturb + 1)

                if unlikely(PyDictValues(values).valid == u8(0)):
                    return NULL

                if found_ix >= 0:
                    if atomic_load_ptr_acquire(values + DICTVALUES_VALUES_OFF + found_ix * 8) != NULL:
                        return NULL
                    if unlikely(PyDictValues(values).valid == u8(0)):
                        return NULL

                else:
                    if unlikely(PyDictKeys(keys).dk_nentries != nentries0 or PyDictKeys(keys).dk_version != keys_ver):
                        return NULL
                    if ae != NULL:
                        can_cache = True
        else:
            if get_managed_dict(obj) != NULL:
                return NULL

    elif t.tp_dictoffset != 0:
        return NULL

    member: ptr = cpy.PyType_LookupRef(tp, name)
    if member == NULL:
        if cpy.PyErr_Occurred() != NULL:
            cpy.PyErr_Clear()
        return NULL

    if PyObj(member).ob_type != FUNCTION_TYPE_ADDR:
        decref(member, tid)
        return NULL

    if can_cache and ae != NULL and split_keys != NULL:
        tv_now: u32 = t.tp_version_tag
        if (
                tv_now != u32(0)
                and tv_now == tp_ver
                and PyDictKeys(split_keys).dk_version == keys_ver
                and (PyObj(member).ob_gc_bits & u8(GC_BITS_DEFERRED)) != u8(0)
        ):
            if casb(ae + 8, 0, 1):
                s: u64 = load_u64(ae, 0)
                atomic_store_u64_release(ae, s + u64(1))
                # STLR -> LDAR pair orders subsequent payload writes strictly after the odd-seq publication on arm64.
                atomic_load_u64_acquire(ae)
                store_ptr(ae, 16, split_keys)
                store_ptr(ae, 24, name)
                store_u64(ae, 32, (u64(keys_ver) << u64(32)) | u64(tv_now))
                store_ptr(ae, 40, tp)
                store_ptr(ae, 48, member)
                next_s: u64 = u64(2) if s + u64(2) == u64(0) else s + u64(2)
                atomic_store_u64_release(ae, next_s)
                casb(ae + 8, 1, 0)

    return member


##
# Specialized inline 2-tuple dict lookup & unbounded `@functools.cache` hit path (free-threaded, zero ST_HEAD_ADDR)


# cpy: none (PAAL 2-tuple scalar key predicate)
@mir_inline
def _t2_is_pure_scalar(obj: ptr) -> bool_:
    tp: ptr = PyObj(obj).ob_type
    return tp in (UNICODE_TYPE_ADDR, INT_TYPE_ADDR, BYTES_TYPE_ADDR, BOOL_TYPE_ADDR) or obj == NONE_ADDR


# cpy: Objects/object.c:PyObject_Hash, Objects/longobject.c:long_hash, Objects/dictobject.c:hash_unicode_key
@mir_inline
def _t2_scalar_hash(obj: ptr) -> i64:
    tp: ptr = PyObj(obj).ob_type
    if tp == UNICODE_TYPE_ADDR:
        return str_hash_fast(obj)
    if tp == INT_TYPE_ADDR:
        return compact_int_hash_fast(obj)
    if tp == BOOL_TYPE_ADDR:
        return 1 if obj == TRUE_ADDR else 0
    return cpy.PyObject_Hash(obj)


# cpy: Objects/tupleobject.c:tuple_hash, Include/internal/pycore_tuple.h:_PyTuple_HASH_XXPRIME_1
@mir_inline
def _t2_mix_hash(h0: i64, h1: i64) -> i64:
    acc: u64 = u64(_TUPLE_XXP5)
    acc = acc + u64(h0) * u64(_TUPLE_XXP2)
    acc = (acc << u64(31)) | (acc >> u64(33))
    acc = acc * u64(_TUPLE_XXP1)
    acc = acc + u64(h1) * u64(_TUPLE_XXP2)
    acc = (acc << u64(31)) | (acc >> u64(33))
    acc = acc * u64(_TUPLE_XXP1)
    acc = acc + u64(_TUPLE_LEN2_MIX)
    if unlikely(acc == u64(U64_MAX)):
        return i64(_TUPLE_HASH_NEG1_FIX)
    return i64(acc)


# cpy: Objects/object.c:PyObject_RichCompareBool, Objects/unicodeobject.c:PyUnicode_Equal
# cpy: Objects/bytesobject.c:bytes_compare_eq
@mir_inline
def _t2_elem_eq(stored: ptr, probe: ptr, ibuf: ptr) -> i32:
    # Returns 1 (equal), 0 (not equal), or -1 (uncertain -> bail to interpreter).
    # `ibuf` is a 16-byte stack scratch buffer allocated OUTSIDE any enclosing loop.
    if stored == probe:
        return 1
    tp: ptr = PyObj(probe).ob_type
    stp: ptr = PyObj(stored).ob_type
    if tp == UNICODE_TYPE_ADDR:
        if stp == UNICODE_TYPE_ADDR:
            return cpy.PyUnicode_Equal(stored, probe)
        if (
                stp in (INT_TYPE_ADDR, BYTES_TYPE_ADDR, BOOL_TYPE_ADDR, TUPLE_TYPE_ADDR, FLOAT_TYPE_ADDR) or
                stored == NONE_ADDR
        ):
            return 0
        return -1

    if tp in (INT_TYPE_ADDR, BOOL_TYPE_ADDR):
        if stp in (INT_TYPE_ADDR, BOOL_TYPE_ADDR):
            if try_int64(stored, ibuf) and try_int64(probe, ibuf + 8):
                return 1 if load_i64(ibuf) == load_i64(ibuf + 8) else 0
            return -1
        if stp in (UNICODE_TYPE_ADDR, BYTES_TYPE_ADDR, TUPLE_TYPE_ADDR) or stored == NONE_ADDR:
            return 0
        return -1

    if tp == BYTES_TYPE_ADDR:
        if stp == BYTES_TYPE_ADDR:
            nb: i64 = PyBytes(probe).ob_size
            if nb != PyBytes(stored).ob_size:
                return 0
            if nb == 0:
                return 1
            return 1 if cpy.memcmp(stored + BYTES_SVAL_OFF, probe + BYTES_SVAL_OFF, u64(nb)) == 0 else 0
        if (
                stp in (UNICODE_TYPE_ADDR, INT_TYPE_ADDR, BOOL_TYPE_ADDR, TUPLE_TYPE_ADDR, FLOAT_TYPE_ADDR) or
                stored == NONE_ADDR
        ):
            return 0
        return -1

    if probe == NONE_ADDR:
        if stp in (UNICODE_TYPE_ADDR, INT_TYPE_ADDR, BYTES_TYPE_ADDR, BOOL_TYPE_ADDR, TUPLE_TYPE_ADDR, FLOAT_TYPE_ADDR):
            return 0
        return -1

    return -1


# cpy: Objects/dictobject.c:dictkeys_generic_lookup, Objects/tupleobject.c:tuple_richcompare
@mir_inline
def _dict_probe_tuple2_lock_held(
        dict_obj: ptr, k0: ptr, k1: ptr, default: ptr, mode: i32, tid: u64,
) -> ptr:
    mp = PyDict(dict_obj)
    if mp.ma_used == 0:
        if mode == 0:
            incref(default, tid)
            return default
        if mode == 2:
            return NONE_ADDR
        return NULL

    keys: ptr = mp.ma_keys
    dk = PyDictKeys(keys)
    if dk.dk_kind != DICT_KEYS_GENERAL:
        if mode == 0:
            incref(default, tid)
            return default
        if mode == 2:
            return NONE_ADDR
        return NULL

    h0: i64 = _t2_scalar_hash(k0)
    h1: i64 = _t2_scalar_hash(k1)
    if unlikely(h0 == -1 or h1 == -1):
        return NULL
    h: i64 = _t2_mix_hash(h0, h1)
    ibuf: ptr = stack_alloc(16)
    mask: u64 = (u64(1) << u64(dk.dk_log2_size)) - 1
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    entries: ptr = dictkeys_entries(keys)
    while True:
        ix: i64 = dictkeys_get_index(keys, i)
        if ix == DKIX_EMPTY:
            if mode == 0:
                incref(default, tid)
                return default
            if mode == 2:
                return NONE_ADDR
            return NULL

        if ix >= 0:
            ep: ptr = entries + ix * DICT_KEY_ENTRY_SIZE
            ek: ptr = load_ptr(ep, DICT_KEY_ENTRY_KEY_OFF)
            if ek != NULL and load_i64(ep, DICT_KEY_ENTRY_HASH_OFF) == h:
                ektp: ptr = PyObj(ek).ob_type
                if ektp == TUPLE_TYPE_ADDR and PyTuple(ek).ob_size == 2:
                    t0: ptr = PyTuple(ek).ob_item[0]
                    e0: i32 = _t2_elem_eq(t0, k0, ibuf)
                    if e0 < 0:
                        return NULL
                    if e0 == 1:
                        t1: ptr = PyTuple(ek).ob_item[1]
                        e1: i32 = _t2_elem_eq(t1, k1, ibuf)
                        if e1 < 0:
                            return NULL
                        if e1 == 1:
                            val: ptr = load_ptr(ep, DICT_KEY_ENTRY_VAL_OFF)
                            if val == NULL:
                                if mode == 0:
                                    incref(default, tid)
                                    return default
                                if mode == 2:
                                    return NONE_ADDR
                                return NULL
                            if mode == 2:
                                return TRUE_ADDR
                            incref(val, tid)
                            return val
                elif (
                        ektp not in (
                            UNICODE_TYPE_ADDR, INT_TYPE_ADDR, BYTES_TYPE_ADDR,
                            BOOL_TYPE_ADDR, FLOAT_TYPE_ADDR, TUPLE_TYPE_ADDR,
                        ) and ek != NONE_ADDR
                ):
                    return NULL

        perturb = perturb >> u64(5)
        i = (i * u64(5) + perturb + u64(1)) & mask


# cpy: Objects/dictobject.c:_Py_dict_lookup, Objects/dictobject.c:dict_get_impl
@mir_fn
def ll_dict_lookup_tuple2_locked(
        dict_obj: ptr, k0: ptr, k1: ptr, default: ptr, mode: i32, tid: u64,
) -> ptr:
    cs: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs, dict_obj)
    res: ptr = _dict_probe_tuple2_lock_held(dict_obj, k0, k1, default, mode, tid)
    cpy.PyCriticalSection_End(cs)
    return res


# cpy: Objects/dictobject.c:_Py_dict_lookup, Objects/dictobject.c:dict_get_impl
@mir_inline
def dict_lookup_tuple2_inline(
        dict_obj: ptr, k0: ptr, k1: ptr, default: ptr, mode: i32, tid: u64,
) -> ptr:
    if unlikely(not _t2_is_pure_scalar(k0) or not _t2_is_pure_scalar(k1)):
        return NULL
    if PyObj(dict_obj).ob_type == FROZENDICT_TYPE_ADDR:
        return _dict_probe_tuple2_lock_held(dict_obj, k0, k1, default, mode, tid)
    o = PyObj(dict_obj)
    if (
            o.ob_ref_local == u32(1) and o.ob_tid == tid and o.ob_ref_shared == 0 and
            atomic_load_u8_relaxed(dict_obj, OB_MUTEX_OFF) == u8(0)
    ):
        return _dict_probe_tuple2_lock_held(dict_obj, k0, k1, default, mode, tid)
    if mutex_trylock(dict_obj):
        res: ptr = _dict_probe_tuple2_lock_held(dict_obj, k0, k1, default, mode, tid)
        mutex_unlock(dict_obj)
        return res
    return ptr(1)


# cpy: Modules/_functoolsmodule.c:infinite_lru_cache_wrapper, Objects/dictobject.c:_Py_dict_lookup
@mir_inline
def _lru_cache_probe_lock_held(cache: ptr, key: ptr, h: i64, tid: u64) -> ptr:
    mp = PyDict(cache)
    if mp.ma_used == 0:
        return NULL
    keys: ptr = mp.ma_keys
    dk = PyDictKeys(keys)
    kind: u8 = dk.dk_kind
    mask: u64 = (u64(1) << u64(dk.dk_log2_size)) - 1
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    entries: ptr = dictkeys_entries(keys)
    if kind == DICT_KEYS_UNICODE:
        if PyObj(key).ob_type != UNICODE_TYPE_ADDR:
            return NULL
        while True:
            ix: i64 = dictkeys_get_index(keys, i)
            if ix == DKIX_EMPTY:
                return NULL
            if ix >= 0:
                ep: ptr = entries + ix * DICT_UNICODE_ENTRY_SIZE
                ek: ptr = load_ptr(ep, DICT_UNICODE_ENTRY_KEY_OFF)
                if ek == key or (ek != NULL and PyUnicode(ek).hash == h and cpy.PyUnicode_Equal(ek, key) != 0):
                    val: ptr = load_ptr(ep, DICT_UNICODE_ENTRY_VAL_OFF)
                    if val == NULL:
                        return NULL
                    incref(val, tid)
                    return val
            perturb = perturb >> u64(5)
            i = (i * u64(5) + perturb + u64(1)) & mask

    if kind == DICT_KEYS_GENERAL:
        ibuf: ptr = stack_alloc(16)
        while True:
            gix: i64 = dictkeys_get_index(keys, i)
            if gix == DKIX_EMPTY:
                return NULL
            if gix >= 0:
                gep: ptr = entries + gix * DICT_KEY_ENTRY_SIZE
                gek: ptr = load_ptr(gep, DICT_KEY_ENTRY_KEY_OFF)
                if gek != NULL and load_i64(gep, DICT_KEY_ENTRY_HASH_OFF) == h:
                    eq: i32 = _t2_elem_eq(gek, key, ibuf)
                    if eq < 0:
                        return NULL
                    if eq == 1:
                        gval: ptr = load_ptr(gep, DICT_KEY_ENTRY_VAL_OFF)
                        if gval == NULL:
                            return NULL
                        incref(gval, tid)
                        return gval
            perturb = perturb >> u64(5)
            i = (i * u64(5) + perturb + u64(1)) & mask

    return NULL


# cpy: Modules/_functoolsmodule.c:infinite_lru_cache_wrapper
@mir_fn
def ll_lru_cache_hit_locked(wrapper: ptr, key: ptr, tid: u64) -> ptr:
    tp: ptr = PyObj(key).ob_type
    h: i64 = 0
    if tp == UNICODE_TYPE_ADDR:
        h = str_hash_fast(key)
    elif tp == INT_TYPE_ADDR:
        h = compact_int_hash_fast(key)
    else:
        return NULL
    if unlikely(h == -1):
        return NULL
    cs1: ptr = stack_alloc(CS_SIZE)
    cs2: ptr = stack_alloc(CS_SIZE)
    cpy.PyCriticalSection_Begin(cs1, wrapper)
    cache: ptr = load_ptr(wrapper, LRU_CACHE_DICT_OFF)
    val: ptr = NULL
    if cache != NULL:
        cpy.PyCriticalSection_Begin(cs2, cache)
        val = _lru_cache_probe_lock_held(cache, key, h, tid)
        cpy.PyCriticalSection_End(cs2)
        if val != NULL:
            atomic_store_i64_relaxed(
                wrapper, LRU_CACHE_HITS_OFF, atomic_load_i64_relaxed(wrapper, LRU_CACHE_HITS_OFF) + 1,
            )
    cpy.PyCriticalSection_End(cs1)
    return val


# cpy: Modules/_functoolsmodule.c:infinite_lru_cache_wrapper
@mir_inline
def lru_cache_hit_inline(wrapper: ptr, key: ptr, tid: u64) -> ptr:
    tp: ptr = PyObj(key).ob_type
    h: i64 = 0
    if tp == UNICODE_TYPE_ADDR:
        h = str_hash_fast(key)
    elif tp == INT_TYPE_ADDR:
        h = compact_int_hash_fast(key)
    else:
        return NULL

    if unlikely(h == -1):
        return NULL
    if mutex_trylock(wrapper):
        cache: ptr = load_ptr(wrapper, LRU_CACHE_DICT_OFF)
        if unlikely(cache == NULL):
            mutex_unlock(wrapper)
            return NULL
        if mutex_trylock(cache):
            val: ptr = _lru_cache_probe_lock_held(cache, key, h, tid)
            if val != NULL:
                atomic_store_i64_relaxed(
                    wrapper, LRU_CACHE_HITS_OFF, atomic_load_i64_relaxed(wrapper, LRU_CACHE_HITS_OFF) + 1,
                )
            mutex_unlock(cache)
            mutex_unlock(wrapper)
            return val
        mutex_unlock(wrapper)
    return ptr(1)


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
    # Internal shared helper stubs (resolved via stub_call)
    reg.register('ll_is_pure_key_tuple_d2', ll_is_pure_key_tuple_d2)
    reg.register('ll_is_pure_key_tuple_d1', ll_is_pure_key_tuple_d1)
    reg.register('ll_is_pure_key_tuple', ll_is_pure_key_tuple)
    reg.register('ll_pure_key_equal_d3', ll_pure_key_equal_d3)
    reg.register('ll_pure_key_equal_d2', ll_pure_key_equal_d2)
    reg.register('ll_pure_key_equal_d1', ll_pure_key_equal_d1)
    reg.register('ll_pure_key_equal_slow', ll_pure_key_equal_slow)
    reg.register('ll_dict_probe_shared', ll_dict_probe_shared)
    reg.register('ll_dict_probe_locked', ll_dict_probe_locked)
    reg.register('ll_dict_store_shared', ll_dict_store_shared)
    reg.register('ll_dict_probe_any_noout', ll_dict_probe_any_noout)
    reg.register('ll_dict_iter_step', ll_dict_iter_step)
    reg.register('ll_set_iter_step', ll_set_iter_step)
    reg.register('ll_set_probe_pure', ll_set_probe_pure)
    reg.register('ll_contains_set_int', ll_contains_set_int)
    reg.register('ll_set_add_int', ll_set_add_int)
    reg.register('ll_set_discard_int', ll_set_discard_int)
    reg.register('ll_set_ior_sub', ll_set_ior_sub)
    reg.register('ll_set_and_len', ll_set_and_len)
    reg.register('ll_contains_dict_int', ll_contains_dict_int)
    reg.register('ll_dict_get_exact_i64', ll_dict_get_exact_i64)
    reg.register('ll_dict_get_status_i64', ll_dict_get_status_i64)
    reg.register('ll_dict_get_default_i64', ll_dict_get_default_i64)
    reg.register('ll_store_subscr_dict_int_keep', ll_store_subscr_dict_int_keep)

    # Tuple equality
    reg.register('paal_tuple_eq', paal_tuple_eq)
    reg.register('paal_tuple2_eq', paal_tuple2_eq)

    # Specialized dict & set entrypoints (any / str / int + compile-time known-hash _kh)
    for suf, kk in (('', KEY_ANY), ('_str', KEY_STR), ('_int', KEY_INT)):
        reg.register(f'll_dict_get_exact{suf}', ll_dict_get_exact, spec={'key_kind': kk})
        reg.register(f'll_dict_get_status{suf}', ll_dict_get_status, spec={'key_kind': kk})
        reg.register(f'll_dict_get_default{suf}', ll_dict_get_default, spec={'key_kind': kk})
        reg.register(f'll_contains_dict_exact{suf}', ll_contains_dict_exact, spec={'key_kind': kk})
        reg.register(f'll_store_subscr_dict_pure_keep{suf}', ll_store_subscr_dict_pure_keep, spec={'key_kind': kk})
        reg.register(f'll_dict_pop_pure{suf}', ll_dict_pop_pure, spec={'key_kind': kk})
        reg.register(f'll_set_add_pure{suf}', ll_set_add_pure, spec={'key_kind': kk})
        reg.register(f'll_set_discard_pure{suf}', ll_set_discard_pure, spec={'key_kind': kk})

    for suf, kk in (('_str', KEY_STR), ('_int', KEY_INT)):
        reg.register(f'll_set_probe_pure{suf}', ll_set_probe_pure_typed, spec={'key_kind': kk})

    for suf, kk in (('_str_kh', KEY_STR), ('_int_kh', KEY_INT)):
        reg.register(f'll_set_probe_pure{suf}', ll_set_probe_pure_kh, spec={'key_kind': kk})
        reg.register(f'll_dict_get_exact{suf}', ll_dict_get_exact_kh, spec={'key_kind': kk})
        reg.register(f'll_dict_get_status{suf}', ll_dict_get_status_kh, spec={'key_kind': kk})
        reg.register(f'll_dict_get_default{suf}', ll_dict_get_default_kh, spec={'key_kind': kk})
        reg.register(f'll_contains_dict_exact{suf}', ll_contains_dict_exact_kh, spec={'key_kind': kk})
        reg.register(f'll_store_subscr_dict_pure_keep{suf}', ll_store_subscr_dict_pure_keep_kh, spec={'key_kind': kk})
        reg.register(f'll_dict_pop_pure{suf}', ll_dict_pop_pure_kh, spec={'key_kind': kk})
        reg.register(f'll_set_add_pure{suf}', ll_set_add_pure_kh, spec={'key_kind': kk})
        reg.register(f'll_set_discard_pure{suf}', ll_set_discard_pure_kh, spec={'key_kind': kk})

    for op_name, kind in (
            ('or', 0),
            ('and', 1),
            ('sub', 2),
            ('xor', 3),
            ('ior', 4),
            ('iand', 5),
            ('isub', 6),
            ('ixor', 7),
    ):
        reg.register(f'll_set_binop_{op_name}', ll_set_binop_pure, spec={'kind': kind})

    reg.register('ll_set_isdisjoint_pure', ll_set_isdisjoint_pure)
    reg.register('ll_dict_copy', ll_dict_copy)

    # Containment
    reg.register('paal_contains_str', paal_contains_str)
    reg.register('ll_contains_pure', ll_contains_pure)
    reg.register('ll_contains_list_int', ll_contains_list_int)
    reg.register('ll_contains_list_pure', ll_contains_list_pure)

    # Managed dicts & planned STORE_ATTR
    reg.register('ll_load_managed_dict', ll_load_managed_dict)
    reg.register('ll_managed_dict_lacks', ll_managed_dict_lacks)
    reg.register('paal_store_attr_values', paal_store_attr_values)
    reg.register('paal_store_attr_values_fresh', paal_store_attr_values_fresh)
    reg.register('paal_store_attr_slot', paal_store_attr_slot)
    reg.register('ll_store_attr_slot', ll_store_attr_slot)
    reg.register('ll_store_attr_slot_keep', ll_store_attr_slot_keep)
    reg.register('ll_store_attr_values_named', ll_store_attr_values_named)
    reg.register('ll_store_attr_values_keep_named', ll_store_attr_values_keep_named)
    reg.register('ll_resolve_method', ll_resolve_method)
    reg.register('ll_dict_lookup_tuple2_locked', ll_dict_lookup_tuple2_locked)
    reg.register('ll_lru_cache_hit_locked', ll_lru_cache_hit_locked)
    reg.register('ll_poly_eq_obj', ll_poly_eq_obj)
    reg.register('ll_poly_eq_str', ll_poly_eq_str)
    reg.register('ll_poly_eq_none', ll_poly_eq_none)
    reg.register('ll_poly_eq_empty_list', ll_poly_eq_empty_list)
    reg.register('ll_poly_eq_empty_dict', ll_poly_eq_empty_dict)
