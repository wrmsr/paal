"""Pure-Python MIR intrinsics for managed instance dicts, planned `STORE_ATTR`, and `ll_resolve_method`."""
import typing as ta

from ...symbols import cpython_symbol_addr
from ..layouts import ENTRY
from ..layouts import LL
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import PyDict
from ..layouts import PyDictKeys
from ..layouts import PyDictValues
from ..layouts import PyObj
from ..layouts import PyType
from ..layouts import PyUnicode
from ..rtconsts import ABSENT_KEY_CACHE_ADDR
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_u8_relaxed
from ..types import atomic_load_u64_acquire
from ..types import atomic_load_u64_relaxed
from ..types import atomic_store_ptr_relaxed
from ..types import atomic_store_ptr_release
from ..types import atomic_store_u8_release
from ..types import atomic_store_u64_relaxed
from ..types import atomic_store_u64_release
from ..types import bool_
from ..types import casb
from ..types import cpy
from ..types import decref
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import load_ptr
from ..types import load_sr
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
from ..types import sr_steal
from ..types import sr_try_new_compare_strong
from ..types import stack_alloc
from ..types import store_ptr
from ..types import store_sr
from ..types import store_u8
from ..types import stub_call
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .dicts import dict_probe_dispatch
from .dicts import dict_store_dispatch
from .mappingcommon import DICT_KEYS_SPLIT
from .mappingcommon import DICT_TYPE_ADDR
from .mappingcommon import DICT_UNICODE_ENTRY_KEY_OFF
from .mappingcommon import DICT_UNICODE_ENTRY_SIZE
from .mappingcommon import DICT_WATCHER_MASK
from .mappingcommon import DICTVALUES_SIZE_OFF
from .mappingcommon import DICTVALUES_VALUES_OFF
from .mappingcommon import DKIX_EMPTY
from .mappingcommon import FUNCTION_TYPE_ADDR
from .mappingcommon import IMMORTAL_LOCAL
from .mappingcommon import KEY_STR
from .mappingcommon import MANAGED_DICT_OFF
from .mappingcommon import OB_MUTEX_OFF
from .mappingcommon import STACKREF_NULL
from .mappingcommon import UNICODE_TYPE_ADDR
from .mappingcommon import dictkeys_entries
from .mappingcommon import dictkeys_get_index
from .mappingcommon import is_unique_unlocked
from .mappingcommon import str_hash_fast
from .runtime import ll_sr_as_object_steal


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout constants & absent-key seqlock cache


TPFLAGS_MANAGED_DICT: int = ROTE['tpflags_managed_dict']
TPFLAGS_INLINE_VALUES: int = ROTE['tpflags_inline_values']
TPFLAGS_HEAPTYPE: int = ROTE['tpflags_heaptype']
HEAPTYPE_CACHED_KEYS_OFF: int = ROTE['heaptype_cached_keys_offset']
DICT_WATCHER_TAG_OFF: int = LL['dict_watcher_tag_offset']
GENERIC_GETATTR_ADDR: int = cpython_symbol_addr('PyObject_GenericGetAttr')
GC_BITS_DEFERRED: int = OBJ.gc_bits_deferred
METHOD_DESCR_TYPE_ADDR: int = OBJ.method_descr_type_addr
TSTATE_TID_OFF: int = ENTRY['tstate_tid_offset']
ABSENT_KEY_HASH_MULT: int = ScalarInt(0x9E3779B97F4A7C15)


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
@mir_fn
def ll_load_dict_at_offset(owner: ptr, off: i64, name: ptr, fallback: ptr, tid: u64) -> ptr:
    """
    Lock-free `tp_dictoffset > 0` instance-dict lookup (e.g. `PyFunctionObject.func_dict`, `PyModuleObject.md_dict`).
    Returns a fresh strong ref on hit, `incref(fallback)` on definite miss / NULL dict (or `ptr(1)` when
    `fallback == NULL`), or `NULL` on contention / non-exact-dict bailout.
    """

    slot: ptr = owner + off
    dict_obj: ptr = atomic_load_ptr_acquire(slot)
    if dict_obj == NULL:
        if fallback != NULL:
            incref(fallback, tid)
            return fallback
        return ptr(1)

    owned: bool_ = PyObj(owner).ob_tid == tid and is_unique_unlocked(owner, tid)
    if not owned:
        dict_obj = sr_try_new_compare_strong(slot, dict_obj, tid)
        if unlikely(dict_obj == NULL):
            return NULL

    if unlikely(PyObj(dict_obj).ob_type != DICT_TYPE_ADDR):
        if not owned:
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
def ll_store_attr_values(owner: ptr, value_bits: sr, version: u32, offset: i64) -> i32:
    if unlikely(not mutex_trylock(owner)):
        return 0

    if unlikely(
            PyType(PyObj(owner).ob_type).tp_version_tag != version or
            get_managed_dict(owner) != NULL or
            PyDictValues(get_inline_values(owner)).valid == 0,
    ):
        mutex_unlock(owner)
        return 0

    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    new_val: ptr = stub_call(ll_sr_as_object_steal, value_bits)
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
def ll_store_attr_values_fresh(owner: ptr, stolen_value: ptr, offset: i64) -> None:
    store_attr_values_fresh_inline(owner, stolen_value, offset)


# cpy: Python/bytecodes.c:_STORE_ATTR_SLOT
@mir_fn
def ll_store_attr_slot_locked(owner: ptr, value_bits: sr, version: u32, offset: i64) -> i32:
    if unlikely(
            (version != u32(0) and PyType(PyObj(owner).ob_type).tp_version_tag != version) or
            not mutex_trylock(owner),
    ):
        return 0
    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    atomic_store_ptr_release(slot, stub_call(ll_sr_as_object_steal, value_bits))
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
        owner: ptr,
        value_bits: sr,
        version: u32,
        offset: i64,
        tid: u64,
) -> sr:
    if version != u32(0) and unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version):
        return sr(0)
    if unlikely(atomic_load_u8_relaxed(owner, OB_MUTEX_OFF) != u8(0)):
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


# cpy: Python/bytecodes.c:_STORE_ATTR_INSTANCE_VALUE, Objects/dictobject.c:store_instance_attr_lock_held
@mir_inline
def store_attr_values_keep_fast_inline(
        owner: ptr, value_bits: sr, version: u32, offset: i64, tid: u64,
) -> sr:
    tp: ptr = PyObj(owner).ob_type
    if unlikely(PyType(tp).tp_version_tag != version):
        return sr(0)
    if unlikely(atomic_load_u8_relaxed(owner, OB_MUTEX_OFF) != u8(0)):
        return sr(0)
    if is_unique_unlocked(owner, tid):
        if unlikely(load_ptr(owner, MANAGED_DICT_OFF) != NULL):
            return sr(0)
        vals: ptr = owner + PyType(tp).tp_basicsize
        if unlikely(PyDictValues(vals).valid == 0):
            return sr(0)
        slot: ptr = owner + offset
        old0: ptr = load_ptr(slot)
        if unlikely(old0 == NULL):
            return sr(0)
        store_ptr(slot, sr_as_obj_steal(value_bits, tid))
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


# cpy: Python/bytecodes.c:_STORE_ATTR_SLOT
@mir_inline
def store_attr_slot_locked_inline(
        owner: ptr,
        value_bits: sr,
        version: u32,
        offset: i64,
        tid: u64,
) -> sr:
    if version != u32(0) and unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version):
        return sr(0)
    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    atomic_store_ptr_release(slot, sr_as_obj_steal(value_bits, tid))
    return sr_steal(old_val) if old_val != NULL else sr(STACKREF_NULL)


# cpy: Python/bytecodes.c:_STORE_ATTR_INSTANCE_VALUE, Objects/dictobject.c:store_instance_attr_lock_held
@mir_inline
def store_attr_values_locked_inline(
        owner: ptr,
        value_bits: sr,
        version: u32,
        offset: i64,
        tid: u64,
) -> sr:
    tp: ptr = PyObj(owner).ob_type
    if unlikely(PyType(tp).tp_version_tag != version or load_ptr(owner, MANAGED_DICT_OFF) != NULL):
        return sr(0)
    vals: ptr = owner + PyType(tp).tp_basicsize
    if unlikely(PyDictValues(vals).valid == 0):
        return sr(0)
    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    if unlikely(old_val == NULL):
        return sr(0)
    atomic_store_ptr_release(slot, sr_as_obj_steal(value_bits, tid))
    return sr_steal(old_val)


# cpy: Python/bytecodes.c:_STORE_ATTR_SLOT
@mir_fn
def ll_store_attr_slot_keep(
        owner: ptr,
        value_bits: sr,
        version: u32,
        offset: i64,
        old_out: ptr,
        tid: u64,
) -> i32:
    res: sr = store_attr_slot_keep_inline(owner, value_bits, version, offset, tid)
    if unlikely(u64(res) == u64(0)):
        return 0
    store_sr(old_out, res)
    return 1


# cpy: Objects/dictobject.c:store_instance_attr_dict, Objects/dictobject.c:store_instance_attr_lock_held
@mir_inline
def _store_attr_split_mdict_locked(
        owner: ptr,
        mdict: ptr,
        values: ptr,
        value_bits: sr,
        version: u32,
        offset: i64,
        tid: u64,
) -> sr:
    if unlikely(not mutex_trylock(mdict)):
        decref(mdict, tid)
        return sr(0)

    if (
            unlikely(PyType(PyObj(owner).ob_type).tp_version_tag != version) or
            unlikely(get_managed_dict(owner) != mdict) or
            unlikely(PyDict(mdict).ma_values != values) or
            unlikely(PyDictValues(values).valid == 0) or
            unlikely((atomic_load_u64_acquire(mdict + DICT_WATCHER_TAG_OFF) & u64(DICT_WATCHER_MASK)) != u64(0))
    ):
        mutex_unlock(mdict)
        decref(mdict, tid)
        return sr(0)

    slot: ptr = owner + offset
    old_val: ptr = load_ptr(slot)
    atomic_store_ptr_release(slot, sr_as_obj_steal(value_bits, tid))
    if old_val == NULL:
        ix: i64 = (slot - (values + DICTVALUES_VALUES_OFF)) >> 3
        dictvalues_add_to_insertion_order(values, ix)
        PyDict(mdict).ma_used = PyDict(mdict).ma_used + 1

    mutex_unlock(mdict)
    decref(mdict, tid)
    return sr_steal(old_val) if old_val != NULL else sr(STACKREF_NULL)


# cpy: Python/bytecodes.c:_STORE_ATTR_INSTANCE_VALUE, Objects/dictobject.c:_PyObject_StoreInstanceAttribute
@mir_fn
def ll_store_attr_values_named(
        owner: ptr,
        value_bits: sr,
        version: u32,
        offset: i64,
        name: ptr,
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
            else:
                decref(old0, tid)

            return 1

        if (
                md0 != NULL and
                PyObj(md0).ob_type == DICT_TYPE_ADDR and
                is_unique_unlocked(md0, tid) and
                PyDict(md0).ma_values == vals0 and
                PyDictValues(vals0).valid != 0 and
                (atomic_load_u64_acquire(md0 + DICT_WATCHER_TAG_OFF) & u64(DICT_WATCHER_MASK)) == u64(0)
        ):
            slot_s: ptr = owner + offset
            old_s: ptr = load_ptr(slot_s)
            store_ptr(slot_s, sr_as_obj_steal(value_bits, tid))
            if old_s == NULL:
                ix_s: i64 = (slot_s - (vals0 + DICTVALUES_VALUES_OFF)) >> 3
                dictvalues_add_to_insertion_order(vals0, ix_s)
                PyDict(md0).ma_used = PyDict(md0).ma_used + 1
            else:
                decref(old_s, tid)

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

    if mdict != NULL and valid != 0 and PyObj(mdict).ob_type == DICT_TYPE_ADDR:
        incref(mdict, tid)
        mutex_unlock(owner)
        old_split: sr = _store_attr_split_mdict_locked(owner, mdict, values, value_bits, version, offset, tid)
        if u64(old_split) == u64(0):
            return 0
        if old_split != STACKREF_NULL:
            sr_close(old_split, tid)
        return 1

    if (
            name != NULL and
            mdict != NULL and
            PyObj(mdict).ob_type == DICT_TYPE_ADDR and
            valid == 0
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

        if (
                md0 != NULL and
                PyObj(md0).ob_type == DICT_TYPE_ADDR and
                is_unique_unlocked(md0, tid) and
                PyDict(md0).ma_values == vals0 and
                PyDictValues(vals0).valid != 0 and
                (atomic_load_u64_acquire(md0 + DICT_WATCHER_TAG_OFF) & u64(DICT_WATCHER_MASK)) == u64(0)
        ):
            slot_s: ptr = owner + offset
            old_s: ptr = load_ptr(slot_s)
            store_ptr(slot_s, sr_as_obj_steal(value_bits, tid))
            if old_s == NULL:
                ix_s: i64 = (slot_s - (vals0 + DICTVALUES_VALUES_OFF)) >> 3
                dictvalues_add_to_insertion_order(vals0, ix_s)
                PyDict(md0).ma_used = PyDict(md0).ma_used + 1

            store_sr(old_out, sr_steal(old_s) if old_s != NULL else STACKREF_NULL)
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

    if mdict != NULL and valid != 0 and PyObj(mdict).ob_type == DICT_TYPE_ADDR:
        incref(mdict, tid)
        mutex_unlock(owner)
        old_split: sr = _store_attr_split_mdict_locked(owner, mdict, values, value_bits, version, offset, tid)
        if u64(old_split) == u64(0):
            return 0
        store_sr(old_out, old_split)
        return 1

    if (
            name != NULL and
            mdict != NULL and
            PyObj(mdict).ob_type == DICT_TYPE_ADDR and
            valid == 0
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
@mir_inline
def _resolve_method_impl(obj: ptr, name: ptr, tid: u64, allow_descr: bool_) -> ptr:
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
                                cfn != NULL and
                                tp_ver != u32(0) and
                                ctp == tp and
                                (cvers & u64(0xFFFFFFFF)) == u64(tp_ver) and
                                t.tp_version_tag == tp_ver
                        ):
                            if cfn == ptr(1) or (not allow_descr and PyObj(cfn).ob_type != FUNCTION_TYPE_ADDR):
                                return NULL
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

    else:
        # Dict-less type (slotted class or builtin type): key cache by (tp, name, keys_ver=1, tp_ver).
        if tp_ver != u32(0) and PyObj(name).ob_ref_local == u32(IMMORTAL_LOCAL):
            slot_d: u64 = ((u64(tp) ^ u64(name)) * u64(ABSENT_KEY_HASH_MULT)) >> u64(54)
            ae = ptr(ABSENT_KEY_CACHE_ADDR) + i64(slot_d) * 64
            s1_d: u64 = atomic_load_u64_acquire(ae)
            if (s1_d & u64(1)) == u64(0) and s1_d != u64(0):
                ck_d: ptr = atomic_load_ptr_acquire(ae + 16)
                cn_d: ptr = atomic_load_ptr_acquire(ae + 24)
                cvers_d: u64 = atomic_load_u64_acquire(ae + 32)
                ctp_d: ptr = atomic_load_ptr_acquire(ae + 40)
                cfn_d: ptr = atomic_load_ptr_acquire(ae + 48)
                s2_d: u64 = atomic_load_u64_acquire(ae)
                if (
                        s1_d == s2_d and
                        ck_d == tp and
                        cn_d == name and
                        ctp_d == tp and
                        cvers_d == ((u64(1) << u64(32)) | u64(tp_ver)) and
                        cfn_d != NULL and
                        t.tp_version_tag == tp_ver
                ):
                    if cfn_d == ptr(1) or (not allow_descr and PyObj(cfn_d).ob_type != FUNCTION_TYPE_ADDR):
                        return NULL
                    incref(cfn_d, tid)
                    return cfn_d
            split_keys = tp
            keys_ver = u32(1)
            can_cache = True

    member: ptr = cpy.PyType_LookupRef(tp, name)
    cache_val: ptr = NULL
    ret_val: ptr = NULL
    if member == NULL:
        if cpy.PyErr_Occurred() != NULL:
            cpy.PyErr_Clear()
            return NULL
        cache_val = ptr(1)
    else:
        mtp: ptr = PyObj(member).ob_type
        if mtp == FUNCTION_TYPE_ADDR or mtp == METHOD_DESCR_TYPE_ADDR:  # noqa: SIM109
            mo = PyObj(member)
            if mo.ob_ref_local == u32(IMMORTAL_LOCAL) or (mo.ob_gc_bits & u8(GC_BITS_DEFERRED)) != u8(0):
                cache_val = member
            if allow_descr or mtp == FUNCTION_TYPE_ADDR:
                ret_val = member
            else:
                decref(member, tid)
        else:
            decref(member, tid)
            cache_val = ptr(1)

    if cache_val != NULL and can_cache and ae != NULL and split_keys != NULL:
        tv_now: u32 = t.tp_version_tag
        kv_ok: bool_ = split_keys == tp or PyDictKeys(split_keys).dk_version == keys_ver
        if tv_now != u32(0) and tv_now == tp_ver and kv_ok:
            if casb(ae + 8, 0, 1):
                s: u64 = atomic_load_u64_relaxed(ae, 0)
                atomic_store_u64_release(ae, s + u64(1))
                # STLR -> LDAR pair orders subsequent payload writes strictly after the odd-seq publication on arm64.
                atomic_load_u64_acquire(ae)
                atomic_store_ptr_relaxed(ae, 16, split_keys)
                atomic_store_ptr_relaxed(ae, 24, name)
                atomic_store_u64_relaxed(ae, 32, (u64(keys_ver) << u64(32)) | u64(tv_now))
                atomic_store_ptr_relaxed(ae, 40, tp)
                atomic_store_ptr_relaxed(ae, 48, cache_val)
                next_s: u64 = u64(2) if s + u64(2) == u64(0) else s + u64(2)
                atomic_store_u64_release(ae, next_s)
                casb(ae + 8, 1, 0)

    return ret_val


# cpy: Objects/object.c:_PyObject_GetMethod, Objects/dictobject.c:_PyObject_TryGetInstanceAttribute
@mir_fn
def ll_resolve_method(obj: ptr, name: ptr, tid: u64) -> ptr:
    return _resolve_method_impl(obj, name, tid, False)


# cpy: Python/bytecodes.c:LOAD_ATTR, Python/ceval.c:_Py_LoadAttr_StackRefSteal
@mir_fn
def ll_load_method_cached(tstate: ptr, owner_sr: sr, name: ptr, self_out: ptr) -> sr:
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    fn: ptr = _resolve_method_impl(sr_as_obj_borrow(owner_sr), name, tid, True)
    if fn != NULL:
        store_sr(self_out, owner_sr)
        return sr_steal(fn)
    return cpy._Py_LoadAttr_StackRefSteal(tstate, owner_sr, name, self_out)  # noqa: SLF001


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_load_managed_dict', ll_load_managed_dict)
    reg.register('ll_load_dict_at_offset', ll_load_dict_at_offset)
    reg.register('ll_managed_dict_lacks', ll_managed_dict_lacks)
    reg.register('ll_store_attr_values', ll_store_attr_values)
    reg.register('ll_store_attr_values_fresh', ll_store_attr_values_fresh)
    reg.register('ll_store_attr_slot_locked', ll_store_attr_slot_locked)
    reg.register('ll_store_attr_slot', ll_store_attr_slot)
    reg.register('ll_store_attr_slot_keep', ll_store_attr_slot_keep)
    reg.register('ll_store_attr_values_named', ll_store_attr_values_named)
    reg.register('ll_store_attr_values_keep_named', ll_store_attr_values_keep_named)
    reg.register('ll_resolve_method', ll_resolve_method)
    reg.register('ll_load_method_cached', ll_load_method_cached)
