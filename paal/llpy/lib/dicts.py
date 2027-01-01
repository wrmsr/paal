"""Pure-Python MIR intrinsics for pure-key `dict` operations, 2-tuple lookups, and `@functools.cache` hits."""
import typing as ta

from ...cpy.layout import lru_cache_layout
from ..layouts import OBJ
from ..layouts import PyBytes
from ..layouts import PyDict
from ..layouts import PyDictKeys
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyTuple
from ..layouts import PyUnicode
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_i8_relaxed
from ..types import atomic_load_i16_relaxed
from ..types import atomic_load_i32_relaxed
from ..types import atomic_load_i64_relaxed
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_u8_relaxed
from ..types import atomic_store_i64_relaxed
from ..types import atomic_store_ptr_release
from ..types import bool_
from ..types import cpy
from ..types import decref
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import load_i32
from ..types import load_i64
from ..types import load_ptr
from ..types import load_u8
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
from ..types import store_i64
from ..types import store_ptr
from ..types import store_sr
from ..types import stub_call
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .containers import SMALL_INT_NEG
from .containers import SMALL_INT_SPAN
from .containers import SMALL_INT_STRIDE
from .containers import SMALL_INT_ZERO_ADDR
from .ints import try_int64
from .mappingcommon import BOOL_TYPE_ADDR
from .mappingcommon import BYTES_SVAL_OFF
from .mappingcommon import BYTES_TYPE_ADDR
from .mappingcommon import CS_SIZE
from .mappingcommon import DICT_KEY_ENTRY_HASH_OFF
from .mappingcommon import DICT_KEY_ENTRY_KEY_OFF
from .mappingcommon import DICT_KEY_ENTRY_SIZE
from .mappingcommon import DICT_KEY_ENTRY_VAL_OFF
from .mappingcommon import DICT_KEYS_GENERAL
from .mappingcommon import DICT_KEYS_OFF
from .mappingcommon import DICT_KEYS_SPLIT
from .mappingcommon import DICT_KEYS_UNICODE
from .mappingcommon import DICT_TYPE_ADDR
from .mappingcommon import DICT_UNICODE_ENTRY_KEY_OFF
from .mappingcommon import DICT_UNICODE_ENTRY_SIZE
from .mappingcommon import DICT_UNICODE_ENTRY_VAL_OFF
from .mappingcommon import DICT_WATCHER_MASK
from .mappingcommon import DICTKEYS_INDICES_OFF
from .mappingcommon import DICTVALUES_CAPACITY_OFF
from .mappingcommon import DICTVALUES_VALUES_OFF
from .mappingcommon import DKIX_DUMMY
from .mappingcommon import DKIX_EMPTY
from .mappingcommon import FLOAT_TYPE_ADDR
from .mappingcommon import FROZENDICT_TYPE_ADDR
from .mappingcommon import GC_BITS_SHARED
from .mappingcommon import IMMORTAL_LOCAL
from .mappingcommon import INT_TYPE_ADDR
from .mappingcommon import KEY_ANY
from .mappingcommon import KEY_INT
from .mappingcommon import KEY_STR
from .mappingcommon import LONG_NON_SIZE_BITS
from .mappingcommon import NONE_ADDR
from .mappingcommon import OB_MUTEX_OFF
from .mappingcommon import STACKREF_NULL
from .mappingcommon import TRUE_ADDR
from .mappingcommon import TUPLE_TYPE_ADDR
from .mappingcommon import U64_MAX
from .mappingcommon import UNICODE_TYPE_ADDR
from .mappingcommon import _box_s59_for_set
from .mappingcommon import compact_int_hash_fast
from .mappingcommon import dictkeys_entries
from .mappingcommon import dictkeys_get_index
from .mappingcommon import dictkeys_set_index
from .mappingcommon import int_obj_eq_i64
from .mappingcommon import is_dict_lockfree
from .mappingcommon import is_dict_unshared_locked
from .mappingcommon import is_nofin_pure
from .mappingcommon import is_unique_unlocked
from .mappingcommon import pure_key_equal
from .mappingcommon import pure_key_equal_k
from .mappingcommon import pure_key_hash_any
from .mappingcommon import str_hash_fast


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout & hash constants


_LRU_LAY = lru_cache_layout()
LRU_CACHE_DICT_OFF: int = _LRU_LAY.cache_offset
LRU_CACHE_HITS_OFF: int = _LRU_LAY.hits_offset

_TUPLE_XXP1: int = ScalarInt(11400714785074694791)
_TUPLE_XXP2: int = ScalarInt(14029467366897019727)
_TUPLE_XXP5: int = ScalarInt(2870177450012600261)
_TUPLE_LEN2_MIX: int = ScalarInt(2 ^ (_TUPLE_XXP5 ^ 3527539))
_TUPLE_HASH_NEG1_FIX: int = ScalarInt(1546275796)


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
                v: ptr = (
                    load_ptr(values, DICTVALUES_VALUES_OFF + ix * 8)
                    if values != NULL else
                    load_ptr(ep, DICT_UNICODE_ENTRY_VAL_OFF)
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
def dict_probe_general_owned(
        key_kind: i32,
        keys: ptr,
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
def ll_dict_probe_shared(
        mp_ptr: ptr,
        key: ptr,
        h: i64,
        is_str: i32,
        out_val: ptr,
        tid: u64,
) -> i32:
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
                                    atomic_load_ptr_acquire(vslot) == NULL and
                                    dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF)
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
                                    atomic_load_ptr_acquire(gvslot) == NULL and
                                    dk == atomic_load_ptr_acquire(mp_ptr + DICT_KEYS_OFF)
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
def ll_dict_probe_locked(
        dict_obj: ptr,
        key: ptr,
        h: i64,
        is_str: i32,
        out_val: ptr,
        tid: u64,
) -> i32:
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
def dict_probe_dispatch(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        h: i64,
        is_str: i32,
        out_val: ptr,
        tid: u64,
) -> i32:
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

        elif kind == DICT_KEYS_GENERAL:
            return dict_probe_general_owned(key_kind, keys, key, h, out_val, tid)

    elif mp.ob_tid == tid or (mp.ob_gc_bits & GC_BITS_SHARED) != 0:
        rc: i32 = stub_call(ll_dict_probe_shared, dict_obj, key, h, is_str, out_val, tid)
        if rc != -2:
            return rc

    return stub_call(ll_dict_probe_locked, dict_obj, key, h, is_str, out_val, tid)


# cpy: Objects/dictobject.c:lookup_threadsafe_unicode, Objects/dictobject.c:unicodekeys_lookup_unicode
@mir_inline
def dict_probe0_str_inline(
        dict_obj: ptr,
        key: ptr,
        h: i64,
        tid: u64,
) -> ptr:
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
    if unlikely(log2 >= 32):
        return ptr(1)

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = (
        i64(atomic_load_i8_relaxed(idx_base, i64(i))) if log2 < 8
        else (
            i64(atomic_load_i16_relaxed(idx_base, i64(i) * 2)) if log2 < 16
            else i64(atomic_load_i32_relaxed(idx_base, i64(i) * 4))
        )
    )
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
def dict_probe0_gen_inline(
        dict_obj: ptr,
        key: ptr,
        h: i64,
        is_int: i32,
        tid: u64,
) -> ptr:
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
    if unlikely(log2 >= 32):
        return ptr(1)

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = (
        i64(atomic_load_i8_relaxed(idx_base, i64(i))) if log2 < 8
        else (
            i64(atomic_load_i16_relaxed(idx_base, i64(i) * 2)) if log2 < 16
            else i64(atomic_load_i32_relaxed(idx_base, i64(i) * 4))
        )
    )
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
def dict_probe0_contains_str_inline(
        dict_obj: ptr,
        key: ptr,
        h: i64,
        tid: u64,
) -> i32:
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
    if unlikely(log2 >= 32):
        return -1

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = (
        i64(atomic_load_i8_relaxed(idx_base, i64(i))) if log2 < 8
        else (
            i64(atomic_load_i16_relaxed(idx_base, i64(i) * 2)) if log2 < 16
            else i64(atomic_load_i32_relaxed(idx_base, i64(i) * 4))
        )
    )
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
def dict_probe0_contains_gen_inline(
        dict_obj: ptr,
        key: ptr,
        h: i64,
        is_int: i32,
        tid: u64,
) -> i32:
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
    if unlikely(log2 >= 32):
        return -1

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = (
        i64(atomic_load_i8_relaxed(idx_base, i64(i))) if log2 < 8
        else (
            i64(atomic_load_i16_relaxed(idx_base, i64(i) * 2)) if log2 < 16
            else i64(atomic_load_i32_relaxed(idx_base, i64(i) * 4))
        )
    )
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
        rc = dict_probe_dispatch(
            KEY_STR,
            dict_obj,
            key,
            str_hash_fast(key),
            1,
            vbuf,
            tid,
        )

    elif key_kind == KEY_INT:
        rc = dict_probe_dispatch(
            KEY_INT,
            dict_obj,
            key,
            compact_int_hash_fast(key),
            0,
            vbuf,
            tid,
        )

    else:
        hbuf: ptr = stack_alloc(8)
        sbuf: ptr = stack_alloc(4)
        if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
            return NULL

        rc = dict_probe_dispatch(
            KEY_ANY,
            dict_obj,
            key,
            load_i64(hbuf),
            load_i32(sbuf),
            vbuf,
            tid,
        )

    return load_ptr(vbuf) if rc == 1 else NULL


# cpy: Objects/dictobject.c:_PyDict_SubscriptKnownHash
@mir_fn
def ll_dict_get_exact_kh(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        h: i64,
        tid: u64,
) -> ptr:
    vbuf: ptr = stack_alloc(8)

    rc: i32 = dict_probe_dispatch(
        key_kind,
        dict_obj,
        key,
        h,
        1 if key_kind == KEY_STR else 0,
        vbuf,
        tid,
    )

    return load_ptr(vbuf) if rc == 1 else NULL


# cpy: Objects/dictobject.c:PyDict_GetItemRef
@mir_fn
def ll_dict_get_status(key_kind: i32, dict_obj: ptr, key: ptr, tid: u64) -> ptr:
    vbuf: ptr = stack_alloc(8)
    rc: i32 = 0

    if key_kind == KEY_STR:
        rc = dict_probe_dispatch(
            KEY_STR,
            dict_obj,
            key,
            str_hash_fast(key),
            1,
            vbuf,
            tid,
        )

    elif key_kind == KEY_INT:
        rc = dict_probe_dispatch(
            KEY_INT,
            dict_obj,
            key,
            compact_int_hash_fast(key),
            0,
            vbuf,
            tid,
        )

    else:
        hbuf: ptr = stack_alloc(8)
        sbuf: ptr = stack_alloc(4)
        if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
            return ptr(1)

        rc = dict_probe_dispatch(
            KEY_ANY,
            dict_obj,
            key,
            load_i64(hbuf),
            load_i32(sbuf),
            vbuf,
            tid,
        )

    if rc == 1:
        return load_ptr(vbuf)

    if rc == 0:
        return NULL

    return ptr(1)


# cpy: Objects/dictobject.c:_PyDict_GetItemRef_KnownHash
@mir_fn
def ll_dict_get_status_kh(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        h: i64,
        tid: u64,
) -> ptr:
    vbuf: ptr = stack_alloc(8)

    rc: i32 = dict_probe_dispatch(
        key_kind,
        dict_obj,
        key,
        h,
        1 if key_kind == KEY_STR else 0,
        vbuf,
        tid,
    )

    if rc == 1:
        return load_ptr(vbuf)
    if rc == 0:
        return NULL

    return ptr(1)


# cpy: Objects/dictobject.c:dict_get_impl
@mir_fn
def ll_dict_get_default(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        default: ptr,
        tid: u64,
) -> ptr:
    vbuf: ptr = stack_alloc(8)
    rc: i32 = 0

    if key_kind == KEY_STR:
        rc = dict_probe_dispatch(
            KEY_STR,
            dict_obj,
            key,
            str_hash_fast(key),
            1,
            vbuf,
            tid,
        )

    elif key_kind == KEY_INT:
        rc = dict_probe_dispatch(
            KEY_INT,
            dict_obj,
            key,
            compact_int_hash_fast(key),
            0,
            vbuf,
            tid,
        )

    else:
        hbuf: ptr = stack_alloc(8)
        sbuf: ptr = stack_alloc(4)
        if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
            return NULL

        rc = dict_probe_dispatch(
            KEY_ANY,
            dict_obj,
            key,
            load_i64(hbuf),
            load_i32(sbuf),
            vbuf,
            tid,
        )

    if rc == 1:
        return load_ptr(vbuf)

    if rc == 0:
        incref(default, tid)
        return default

    return NULL


# cpy: Objects/dictobject.c:dict_get_impl, Objects/dictobject.c:_PyDict_GetItemRef_KnownHash
@mir_fn
def ll_dict_get_default_kh(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        h: i64,
        default: ptr,
        tid: u64,
) -> ptr:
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
        return dict_probe_dispatch(
            KEY_STR,
            dict_obj,
            key,
            str_hash_fast(key),
            1,
            NULL,
            tid,
        )

    if key_kind == KEY_INT:
        return dict_probe_dispatch(
            KEY_INT,
            dict_obj,
            key,
            compact_int_hash_fast(key),
            0,
            NULL,
            tid,
        )

    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)

    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return -1

    return dict_probe_dispatch(
        KEY_ANY,
        dict_obj,
        key,
        load_i64(hbuf),
        load_i32(sbuf),
        NULL,
        tid,
    )


# cpy: Objects/dictobject.c:_PyDict_Contains_KnownHash
@mir_fn
def ll_contains_dict_exact_kh(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        h: i64,
        tid: u64,
) -> i32:
    return dict_probe_dispatch(
        key_kind,
        dict_obj,
        key,
        h,
        1 if key_kind == KEY_STR else 0,
        NULL,
        tid,
    )


# cpy: Objects/dictobject.c:_PyDict_Pop_KnownHash, Objects/dictobject.c:delitem_common
@mir_inline
def dict_pop_dispatch(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        h: i64,
        is_str: i32,
        default: ptr,
        tid: u64,
) -> ptr:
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
def ll_dict_pop_pure(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        default: ptr,
        tid: u64,
) -> ptr:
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
def ll_dict_pop_pure_kh(
        key_kind: i32,
        dict_obj: ptr,
        key: ptr,
        h: i64,
        default: ptr,
        tid: u64,
) -> ptr:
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
        if unlikely(dk_kind != u8(DICT_KEYS_UNICODE)):
            mutex_unlock(dict_obj)
            return -1
        cap: u64 = u64(load_u8(values + DICTVALUES_CAPACITY_OFF))
        if unlikely(u64(nentries) > cap):
            mutex_unlock(dict_obj)
            return -1
        while u64(pos) < u64(nentries):
            sval: ptr = load_ptr(values + DICTVALUES_VALUES_OFF + pos * 8)
            if sval != NULL:
                if unlikely(rem <= 0):
                    mutex_unlock(dict_obj)
                    return -1
                store_i64(pos_ptr, pos + 1)
                store_i64(rem_ptr, rem - 1)
                if mode == 1:
                    store_sr(next_slot, sr_new(sval, tid))
                else:
                    skey: ptr = load_ptr(entries + pos * DICT_UNICODE_ENTRY_SIZE + DICT_UNICODE_ENTRY_KEY_OFF)
                    store_sr(next_slot, sr_new(skey, tid))
                    if mode == 2:
                        store_sr(val_home, sr_new(sval, tid))
                mutex_unlock(dict_obj)
                return 1
            pos += 1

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
                        (not shared_locked or (mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0)) and
                        dk.dk_usable > 0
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
                        (not shared_locked or (mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0)) and
                        dk.dk_usable > 0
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

    rc: i32 = dict_store_probe_combined(
        KEY_ANY,
        dict_obj,
        mp.ma_keys,
        key,
        h,
        is_str,
        value_bits,
        True,
        old_out,
        tid,
    )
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
            key_kind,
            dict_obj,
            mp.ma_keys,
            key,
            h,
            is_str,
            value_bits,
            False,
            old_out,
            tid,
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
    if unlikely(log2 >= 32):
        return ptr(1)

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = (
        i64(atomic_load_i8_relaxed(idx_base, i64(i))) if log2 < 8
        else (
            i64(atomic_load_i16_relaxed(idx_base, i64(i) * 2)) if log2 < 16
            else i64(atomic_load_i32_relaxed(idx_base, i64(i) * 4))
        )
    )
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
    if unlikely(log2 >= 32):
        return -1

    i: u64 = u64(h) & ((u64(1) << u64(log2)) - 1)
    idx_base: ptr = dk + DICTKEYS_INDICES_OFF
    ix: i64 = (
        i64(atomic_load_i8_relaxed(idx_base, i64(i))) if log2 < 8
        else (
            i64(atomic_load_i16_relaxed(idx_base, i64(i) * 2)) if log2 < 16
            else i64(atomic_load_i32_relaxed(idx_base, i64(i) * 4))
        )
    )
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
                        (not locked or (mp.ob_tid == tid and (mp.ob_gc_bits & GC_BITS_SHARED) == 0)) and
                        dk.dk_usable > 0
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


# cpy: Objects/dictobject.c:dict_contains
@mir_fn
def ll_dict_probe_any_noout(dict_obj: ptr, key: ptr, tid: u64) -> i32:
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return -1
    return dict_probe_dispatch(
        KEY_ANY,
        dict_obj,
        key,
        load_i64(hbuf),
        load_i32(sbuf),
        NULL,
        tid,
    )


# cpy: Objects/dictobject.c:PyDict_Copy, Objects/dictobject.c:copy_lock_held_untracked
@mir_fn
def ll_dict_copy(d_obj: ptr) -> ptr:
    """
    Free-threaded `dict.copy()` bypassing CPython 3.15.3t's `PyDict_Copy` nested-critical-section `sched_yield` storm
    when `ma_used < (dk_nentries * 2) // 3` (dictobject.c:4505-4636): fast-copy compact dicts via `PyDict_Copy`, and
    merge sparse/non-compact dicts into a fresh dict via `PyDict_Merge` without an outer critical section.
    """

    if unlikely(not mutex_trylock(d_obj)):
        return cpy.PyDict_Copy(d_obj)
    mp = PyDict(d_obj)
    vals: ptr = mp.ma_values
    if vals != NULL:
        mutex_unlock(d_obj)
        return cpy.PyDict_Copy(d_obj)
    used: i64 = mp.ma_used
    keys: ptr = atomic_load_ptr_acquire(d_obj + OBJ.dict_keys_offset)
    dk = PyDictKeys(keys)
    nentries: i64 = dk.dk_nentries
    kind: u8 = dk.dk_kind
    mutex_unlock(d_obj)
    if used * 3 >= nentries * 2:
        return cpy.PyDict_Copy(d_obj)
    out: ptr = (
        cpy.PyDict_New()
        if kind == u8(DICT_KEYS_UNICODE)
        else cpy._PyDict_NewPresized(used)  # noqa: SLF001
    )
    if unlikely(out == NULL):
        return NULL
    if unlikely(cpy.PyDict_Merge(out, d_obj, 1) < 0):
        cpy.Py_DecRef(out)
        return NULL
    return out


##
# Specialized inline 2-tuple dict lookup & unbounded `@functools.cache` hit path (free-threaded)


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
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_dict_probe_shared', ll_dict_probe_shared)
    reg.register('ll_dict_probe_locked', ll_dict_probe_locked)
    reg.register('ll_dict_store_shared', ll_dict_store_shared)
    reg.register('ll_dict_probe_any_noout', ll_dict_probe_any_noout)
    reg.register('ll_dict_iter_step', ll_dict_iter_step)
    reg.register('ll_contains_dict_int', ll_contains_dict_int)
    reg.register('ll_dict_get_exact_i64', ll_dict_get_exact_i64)
    reg.register('ll_dict_get_status_i64', ll_dict_get_status_i64)
    reg.register('ll_dict_get_default_i64', ll_dict_get_default_i64)
    reg.register('ll_store_subscr_dict_int_keep', ll_store_subscr_dict_int_keep)

    for suf, kk in (('', KEY_ANY), ('_str', KEY_STR), ('_int', KEY_INT)):
        reg.register(f'll_dict_get_exact{suf}', ll_dict_get_exact, spec={'key_kind': kk})
        reg.register(f'll_dict_get_status{suf}', ll_dict_get_status, spec={'key_kind': kk})
        reg.register(f'll_dict_get_default{suf}', ll_dict_get_default, spec={'key_kind': kk})
        reg.register(f'll_contains_dict_exact{suf}', ll_contains_dict_exact, spec={'key_kind': kk})
        reg.register(f'll_store_subscr_dict_pure_keep{suf}', ll_store_subscr_dict_pure_keep, spec={'key_kind': kk})
        reg.register(f'll_dict_pop_pure{suf}', ll_dict_pop_pure, spec={'key_kind': kk})

    for suf, kk in (('_str_kh', KEY_STR), ('_int_kh', KEY_INT)):
        reg.register(f'll_dict_get_exact{suf}', ll_dict_get_exact_kh, spec={'key_kind': kk})
        reg.register(f'll_dict_get_status{suf}', ll_dict_get_status_kh, spec={'key_kind': kk})
        reg.register(f'll_dict_get_default{suf}', ll_dict_get_default_kh, spec={'key_kind': kk})
        reg.register(f'll_contains_dict_exact{suf}', ll_contains_dict_exact_kh, spec={'key_kind': kk})
        reg.register(f'll_store_subscr_dict_pure_keep{suf}', ll_store_subscr_dict_pure_keep_kh, spec={'key_kind': kk})
        reg.register(f'll_dict_pop_pure{suf}', ll_dict_pop_pure_kh, spec={'key_kind': kk})

    reg.register('ll_dict_copy', ll_dict_copy)
    reg.register('ll_dict_lookup_tuple2_locked', ll_dict_lookup_tuple2_locked)
    reg.register('ll_lru_cache_hit_locked', ll_lru_cache_hit_locked)
