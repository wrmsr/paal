"""
Pure-Python MIR intrinsics for `isinstance`, `issubclass`, `owner.__class__`, and the ABC / `_SpecialGenericAlias` /
plain-class inline caches (`ll_load_class`, `ll_isinstance`, `ll_isinstance_remembered`, `ll_issubclass`,
`ll_issubclass_remembered`, `ll_isinstance_site4`, `ll_isinstance_abc_site`).

Cache tables live in module-pinned ctypes buffers owned directly by Python; `paal/_rt/helpers.cc` retains only the
one-time `paal_abc_setup` / `paal_sga_setup` handshake populating `PaalAbcSgaState`.
"""
import typing as ta

from ..layouts import LL
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import PyDictValues
from ..layouts import PyObj
from ..layouts import PyTuple
from ..layouts import PyType
from ..rtconsts import _ABC_BITS
from ..rtconsts import _ABC_NO_GENERATION
from ..rtconsts import _ABC_SUBMETA_BITS
from ..rtconsts import _ABC_WAYS
from ..rtconsts import _INST_BITS
from ..rtconsts import _PLAIN_CLASS_BITS
from ..rtconsts import ABC_GEN_ADDR
from ..rtconsts import ABC_MUTEX_ADDR
from ..rtconsts import ABC_NO_ADDR
from ..rtconsts import ABC_SUBMETA_CACHE_ADDR
from ..rtconsts import ABC_YES_ADDR
from ..rtconsts import INST_NO_ADDR
from ..rtconsts import INST_YES_ADDR
from ..rtconsts import OBJECT_CLASS_DESCR_ADDR
from ..rtconsts import PLAIN_CLASS_CACHE_ADDR
from ..rtconsts import STR_CLASS_ADDR
from ..rtconsts import STR_INSTANCECHECK_ADDR
from ..rtconsts import STR_ORIGIN_ADDR
from ..rtconsts import STR_SUBCLASSCHECK_ADDR
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_ptr_relaxed
from ..types import atomic_load_u32_relaxed
from ..types import atomic_load_u64_acquire
from ..types import atomic_load_u64_relaxed
from ..types import atomic_store_ptr_relaxed
from ..types import atomic_store_u32_relaxed
from ..types import atomic_store_u64_relaxed
from ..types import atomic_store_u64_release
from ..types import bool_
from ..types import cpy
from ..types import i32
from ..types import i64
from ..types import load_i64
from ..types import load_ptr
from ..types import load_u32
from ..types import mir_fn
from ..types import mir_inline
from ..types import ptr
from ..types import rt
from ..types import stack_alloc
from ..types import store_ptr
from ..types import stub_call
from ..types import u8
from ..types import u32
from ..types import u64


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Module-pinned cache tables & CPython constants


_CACHE_HASH_MUL = ScalarInt(0x9E3779B97F4A7C15)

PLAIN_CLASS_SHIFT: int = 64 - _PLAIN_CLASS_BITS
ABC_SUBMETA_SHIFT: int = 64 - _ABC_SUBMETA_BITS
ABC_SHIFT: int = 64 - _ABC_BITS
INST_SHIFT: int = 64 - _INST_BITS
ABC_SLOTS: int = _ABC_WAYS * (1 << _ABC_BITS)
ABC_BUCKET_BYTES: int = _ABC_WAYS * 8

TRUE_ADDR: int = LL['true_addr']
FALSE_ADDR: int = LL['false_addr']
TYPE_TYPE_ADDR: int = OBJ.type_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
DICT_TYPE_ADDR: int = OBJ.dict_type_addr
TPFLAGS_TYPE_SUBCLASS: int = LL['tpflags_type_subclass']
TPFLAGS_MANAGED_DICT: int = ROTE['tpflags_managed_dict']
MANAGED_DICT_OFF: int = LL['managed_dict_offset']
DICTVALUES_VALUES_OFF: int = LL['dictvalues_values_offset']
OBJECT_GENERIC_GETATTR_ADDR: int = LL['object_generic_getattr_addr']

ABC_SGA_STATE_ADDR: int = LL['abc_sga_state_addr']
ABC_SGA_META_OFF: int = LL['abc_sga_meta_offset']
ABC_SGA_META_VER_OFF: int = LL['abc_sga_meta_ver_offset']
ABC_SGA_SGA_VER_OFF: int = LL['abc_sga_sga_ver_offset']
ABC_SGA_CHECK_OFF: int = LL['abc_sga_check_offset']
ABC_SGA_INSTCHECK_OFF: int = LL['abc_sga_instcheck_offset']
ABC_SGA_SUBCHECK_OFF: int = LL['abc_sga_subcheck_offset']
ABC_SGA_COUNTER_OFF: int = LL['abc_sga_counter_offset']
ABC_SGA_SGA_TYPE_OFF: int = LL['abc_sga_sga_type_offset']
ABC_SGA_ORIGIN_IDX_OFF: int = LL['abc_sga_origin_idx_offset']


##
# Inline cache & helper primitives


# cpy: Include/object.h:PyType_FastSubclass, Include/object.h:Py_TPFLAGS_TYPE_SUBCLASS
@mir_inline
def _is_type_obj(obj: ptr) -> bool_:
    return (PyType(PyObj(obj).ob_type).tp_flags & u64(TPFLAGS_TYPE_SUBCLASS)) != u64(0)


# cpy: none (PAAL plain-class cache slot addressing)
@mir_inline
def _plain_class_entry(tp: ptr) -> ptr:
    idx: u64 = (u64(tp) * u64(_CACHE_HASH_MUL)) >> u64(PLAIN_CLASS_SHIFT)
    return ptr(PLAIN_CLASS_CACHE_ADDR) + i64(idx) * 16


# cpy: Include/cpython/object.h:PyTypeObject, Objects/typeobject.c:type_cache_entry
@mir_inline
def _plain_class_cached(tp: ptr) -> bool_:
    ver: u32 = PyType(tp).tp_version_tag
    if ver == u32(0):
        return False
    e: ptr = _plain_class_entry(tp)
    return atomic_load_ptr_relaxed(e, 0) == tp and atomic_load_u32_relaxed(e, 8) == ver


# cpy: none (PAAL ABCMeta-subclass cache slot addressing)
@mir_inline
def _abc_submeta_entry(mt: ptr) -> ptr:
    idx: u64 = (u64(mt) * u64(_CACHE_HASH_MUL)) >> u64(ABC_SUBMETA_SHIFT)
    return ptr(ABC_SUBMETA_CACHE_ADDR) + i64(idx) * 16


# cpy: Include/cpython/object.h:PyTypeObject, Objects/typeobject.c:type_cache_entry
@mir_inline
def _abc_submeta_cached(mt: ptr) -> bool_:
    ver: u32 = PyType(mt).tp_version_tag
    if ver == u32(0):
        return False
    e: ptr = _abc_submeta_entry(mt)
    return atomic_load_ptr_relaxed(e, 0) == mt and atomic_load_u32_relaxed(e, 8) == ver


# cpy: none (PAAL ABC cache key hash)
@mir_inline
def _abc_key(tp: ptr, cls: ptr) -> u64:
    tv: u64 = u64(PyType(tp).tp_version_tag)
    cv: u64 = u64(PyType(cls).tp_version_tag)
    if tv == u64(0) or cv == u64(0):
        return u64(0)
    return (tv << u64(32)) | cv


# cpy: none (PAAL ABC cache slot indexing)
@mir_inline
def _abc_index(key: u64) -> i64:
    return i64((key * u64(_CACHE_HASH_MUL)) >> u64(ABC_SHIFT))


# cpy: none (PAAL ABC 4-way set-associative cache probe)
@mir_inline
def _abc_lookup(tp: ptr, cls: ptr, counter: ptr) -> i32:
    gen: u64 = atomic_load_u64_acquire(ptr(ABC_GEN_ADDR))
    if gen != atomic_load_u64_acquire(counter):
        return -1
    key: u64 = _abc_key(tp, cls)
    if key == u64(0):
        return -1
    off: i64 = _abc_index(key) * ABC_BUCKET_BYTES
    yes_b: ptr = ptr(ABC_YES_ADDR) + off
    if atomic_load_u64_relaxed(yes_b, 0) == key:
        return 1
    no_b: ptr = ptr(ABC_NO_ADDR) + off
    if atomic_load_u64_relaxed(no_b, 0) == key:
        return 0
    if (
            atomic_load_u64_relaxed(yes_b, 8) == key or
            atomic_load_u64_relaxed(yes_b, 16) == key or
            atomic_load_u64_relaxed(yes_b, 24) == key
    ):
        return 1
    if (
            atomic_load_u64_relaxed(no_b, 8) == key or
            atomic_load_u64_relaxed(no_b, 16) == key or
            atomic_load_u64_relaxed(no_b, 24) == key
    ):
        return 0
    return -1


# cpy: Include/object.h:_object, Include/cpython/object.h:PyTypeObject, Lib/abc.py:ABCMeta
@mir_inline
def _abc_is_fast(cls: ptr) -> bool_:
    meta: ptr = atomic_load_ptr_acquire(ptr(ABC_SGA_STATE_ADDR) + ABC_SGA_META_OFF)
    if meta == NULL or PyType(meta).tp_version_tag != load_u32(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_META_VER_OFF):
        return False
    mt: ptr = PyObj(cls).ob_type
    return mt == meta or _abc_submeta_cached(mt)


##
# Out-of-line internal helpers


# cpy: Objects/typeobject.c:PyUnstable_Type_AssignVersionTag, Objects/typeobject.c:_PyType_LookupRef
# cpy: Objects/object.c:PyObject_GenericGetAttr
@mir_fn
def _ll_plain_class_version(tp: ptr) -> u32:
    ver: u32 = PyType(tp).tp_version_tag
    if ver == u32(0):
        return u32(0)
    if PyType(tp).tp_getattro != ptr(OBJECT_GENERIC_GETATTR_ADDR) and tp != ptr(TYPE_TYPE_ADDR):
        return u32(0)
    found: ptr = cpy.PyType_LookupRef(tp, ptr(STR_CLASS_ADDR))
    plain: bool_ = found == ptr(OBJECT_CLASS_DESCR_ADDR)
    if found != NULL:
        cpy.Py_DecRef(found)
    if plain and PyType(tp).tp_version_tag == ver:
        return ver
    return u32(0)


# cpy: Include/cpython/object.h:PyTypeObject, Objects/typeobject.c:object_get_class
@mir_fn
def _ll_plain_class_remember(tp: ptr) -> None:
    ver: u32 = stub_call(_ll_plain_class_version, tp)
    if ver != u32(0):
        e: ptr = _plain_class_entry(tp)
        atomic_store_ptr_relaxed(e, 0, tp)
        atomic_store_u32_relaxed(e, 8, ver)


# cpy: Objects/typeobject.c:PyUnstable_Type_AssignVersionTag, Objects/typeobject.c:_PyType_LookupRef
@mir_fn
def _ll_plain_class_check_and_remember(tp: ptr) -> i32:
    if _plain_class_cached(tp):
        return 1
    if PyType(tp).tp_version_tag == u32(0):
        cpy.PyUnstable_Type_AssignVersionTag(tp)
    ver: u32 = stub_call(_ll_plain_class_version, tp)
    if ver == u32(0):
        return 0
    e: ptr = _plain_class_entry(tp)
    atomic_store_ptr_relaxed(e, 0, tp)
    atomic_store_u32_relaxed(e, 8, ver)
    return 1


# cpy: Lib/typing.py:_SpecialGenericAlias, Objects/dictobject.c:_PyObject_TryGetInstanceAttribute
# cpy: Objects/dictobject.c:PyDict_GetItemRef, Include/internal/pycore_dict.h:PyDictValues
@mir_fn
def _ll_sga_unwrap(item: ptr) -> ptr:
    sga: ptr = atomic_load_ptr_acquire(ptr(ABC_SGA_STATE_ADDR) + ABC_SGA_SGA_TYPE_OFF)
    if sga == NULL or PyObj(item).ob_type != sga:
        return NULL
    if PyType(sga).tp_version_tag != load_u32(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_SGA_VER_OFF):
        return NULL
    origin_idx: i64 = load_i64(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_ORIGIN_IDX_OFF)
    if origin_idx >= 0:
        values: ptr = item + PyType(sga).tp_basicsize
        if PyDictValues(values).valid != u8(0) and u64(origin_idx) < u64(PyDictValues(values).capacity):
            slot: ptr = values + DICTVALUES_VALUES_OFF + origin_idx * 8
            origin: ptr = atomic_load_ptr_acquire(slot)
            if origin != NULL:
                got: ptr = rt.rt_try_incref_compare_strong(slot, origin, item)
                if got != NULL:
                    if _is_type_obj(got):
                        return got
                    cpy.Py_DecRef(got)

            return NULL

    dict_slot: ptr = NULL
    if (PyType(sga).tp_flags & u64(TPFLAGS_MANAGED_DICT)) != u64(0):
        dict_slot = item + MANAGED_DICT_OFF

    elif PyType(sga).tp_dictoffset > 0:
        dict_slot = item + PyType(sga).tp_dictoffset

    if dict_slot == NULL:
        return NULL
    dict_raw: ptr = atomic_load_ptr_acquire(dict_slot)
    if dict_raw == NULL:
        return NULL
    dict_obj: ptr = rt.rt_try_incref_compare_strong(dict_slot, dict_raw, item)
    if dict_obj == NULL:
        return NULL
    if PyObj(dict_obj).ob_type != ptr(DICT_TYPE_ADDR):
        cpy.Py_DecRef(dict_obj)
        return NULL
    out_slot: ptr = stack_alloc(8)
    store_ptr(out_slot, 0, NULL)
    rc: i32 = cpy.PyDict_GetItemRef(dict_obj, ptr(STR_ORIGIN_ADDR), out_slot)
    cpy.Py_DecRef(dict_obj)
    orig2: ptr = load_ptr(out_slot, 0)
    if rc <= 0 or orig2 == NULL:
        if cpy.PyErr_Occurred() != NULL:
            cpy.PyErr_Clear()
        if orig2 != NULL:
            cpy.Py_DecRef(orig2)
        return NULL

    if not _is_type_obj(orig2):
        cpy.Py_DecRef(orig2)
        return NULL

    return orig2


# cpy: Lib/abc.py:ABCMeta, Objects/typeobject.c:PyType_IsSubtype
# cpy: Objects/typeobject.c:PyUnstable_Type_AssignVersionTag
@mir_fn
def _ll_abc_is_or_probe(cls: ptr) -> i32:
    meta: ptr = atomic_load_ptr_acquire(ptr(ABC_SGA_STATE_ADDR) + ABC_SGA_META_OFF)
    if meta == NULL or PyType(meta).tp_version_tag != load_u32(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_META_VER_OFF):
        return 0
    mt: ptr = PyObj(cls).ob_type
    if mt == meta or _abc_submeta_cached(mt):
        return 1
    inst_fn: ptr = load_ptr(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_INSTCHECK_OFF)
    sub_fn: ptr = load_ptr(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_SUBCHECK_OFF)
    if inst_fn == NULL or sub_fn == NULL or cpy.PyType_IsSubtype(mt, meta) == 0:
        return 0
    cpy.PyUnstable_Type_AssignVersionTag(mt)
    ver: u32 = PyType(mt).tp_version_tag
    if ver == u32(0):
        return 0
    ic: ptr = cpy.PyType_LookupRef(mt, ptr(STR_INSTANCECHECK_ADDR))
    sc: ptr = cpy.PyType_LookupRef(mt, ptr(STR_SUBCLASSCHECK_ADDR))
    ok: bool_ = ic == inst_fn and sc == sub_fn
    if ic != NULL:
        cpy.Py_DecRef(ic)
    if sc != NULL:
        cpy.Py_DecRef(sc)
    if not ok or PyType(mt).tp_version_tag != ver:
        return 0
    e: ptr = _abc_submeta_entry(mt)
    atomic_store_ptr_relaxed(e, 0, mt)
    atomic_store_u32_relaxed(e, 8, ver)
    return 1


# cpy: Modules/_abc.c:_abc__abc_instancecheck_impl, Modules/_abc.c:_abc_get_cache_token_impl
@mir_fn
def _ll_abc_remember(key: u64, counter: ptr, asked_at: u64, r: i32) -> None:
    cpy.PyMutex_Lock(ptr(ABC_MUTEX_ADDR))
    if atomic_load_u64_acquire(counter) == asked_at:
        if atomic_load_u64_relaxed(ptr(ABC_GEN_ADDR), 0) != asked_at:
            atomic_store_u64_release(ptr(ABC_GEN_ADDR), u64(_ABC_NO_GENERATION))
            i: i64 = 0
            while i < ABC_SLOTS:
                off: i64 = i * 8
                atomic_store_u64_relaxed(ptr(ABC_YES_ADDR), off, u64(0))
                atomic_store_u64_relaxed(ptr(ABC_NO_ADDR), off, u64(0))
                i += 1

            atomic_store_u64_release(ptr(ABC_GEN_ADDR), asked_at)

        bucket_off: i64 = _abc_index(key) * ABC_BUCKET_BYTES
        tgt_base: ptr = ptr(ABC_YES_ADDR) if r != 0 else ptr(ABC_NO_ADDR)
        opp_base: ptr = ptr(ABC_NO_ADDR) if r != 0 else ptr(ABC_YES_ADDR)
        tgt: ptr = tgt_base + bucket_off
        opp: ptr = opp_base + bucket_off

        w: i64 = 0
        while w < ABC_BUCKET_BYTES:
            if atomic_load_u64_relaxed(opp, w) == key:
                atomic_store_u64_relaxed(opp, w, u64(0))
            w += 8

        v0: u64 = atomic_load_u64_relaxed(tgt, 0)
        if v0 != key:
            v1: u64 = atomic_load_u64_relaxed(tgt, 8)
            v2: u64 = atomic_load_u64_relaxed(tgt, 16)
            if v1 == key:
                atomic_store_u64_relaxed(tgt, 8, v0)
                atomic_store_u64_relaxed(tgt, 0, key)
            elif v2 == key:
                atomic_store_u64_relaxed(tgt, 16, v1)
                atomic_store_u64_relaxed(tgt, 8, v0)
                atomic_store_u64_relaxed(tgt, 0, key)
            else:
                atomic_store_u64_relaxed(tgt, 24, v2)
                atomic_store_u64_relaxed(tgt, 16, v1)
                atomic_store_u64_relaxed(tgt, 8, v0)
                atomic_store_u64_relaxed(tgt, 0, key)

    cpy.PyMutex_Unlock(ptr(ABC_MUTEX_ADDR))


# cpy: Modules/_abc.c:_abc__abc_instancecheck_impl, Objects/abstract.c:PyObject_IsInstance
@mir_fn
def _ll_abc_instance(inst: ptr, cls: ptr) -> i32:
    tp: ptr = PyObj(inst).ob_type
    counter: ptr = load_ptr(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_COUNTER_OFF)
    asked_at: u64 = u64(0)
    key: u64 = u64(0)
    if counter != NULL:
        known: i32 = _abc_lookup(tp, cls, counter)
        if known >= 0:
            return known
        asked_at = atomic_load_u64_acquire(counter)
        cpy.PyUnstable_Type_AssignVersionTag(tp)
        cpy.PyUnstable_Type_AssignVersionTag(cls)
        key = _abc_key(tp, cls)

    argv: ptr = stack_alloc(16)
    store_ptr(argv, 0, cls)
    store_ptr(argv, 8, inst)
    abc_check: ptr = load_ptr(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_CHECK_OFF)
    res: ptr = cpy.PyObject_Vectorcall(abc_check, argv, u64(2), NULL)
    if res == NULL:
        return -1
    answered: bool_ = res == ptr(TRUE_ADDR) or res == ptr(FALSE_ADDR)
    r: i32 = cpy.PyObject_IsTrue(res)
    cpy.Py_DecRef(res)
    if answered and key != u64(0) and PyObj(inst).ob_type == tp and _abc_key(tp, cls) == key:
        if stub_call(_ll_plain_class_version, tp) == u32(key >> u64(32)):
            stub_call(_ll_abc_remember, key, counter, asked_at, r)

    return r


##
# Registered runtime stubs


# cpy: Objects/typeobject.c:object_get_class, Objects/object.c:PyObject_GenericGetAttr
@mir_fn
def ll_load_class(owner: ptr) -> ptr:
    tp: ptr = PyObj(owner).ob_type
    if _plain_class_cached(tp):
        cpy.Py_IncRef(tp)
        return tp
    cpy.Py_IncRef(tp)
    if stub_call(_ll_plain_class_check_and_remember, tp) != 0:
        return tp
    cpy.Py_DecRef(tp)
    return NULL


# cpy: Objects/abstract.c:PyObject_IsInstance, Objects/abstract.c:object_recursive_isinstance
# cpy: Objects/typeobject.c:PyType_IsSubtype
@mir_fn
def ll_isinstance(inst: ptr, cls: ptr) -> i32:
    tp: ptr = PyObj(inst).ob_type
    if PyObj(cls).ob_type == ptr(TUPLE_TYPE_ADDR):
        tup = PyTuple(cls)
        n: i64 = tup.ob_size
        i: i64 = 0
        while i < n:
            tp = PyObj(inst).ob_type
            plain: bool_ = _plain_class_cached(tp)
            item: ptr = tup.ob_item[i]
            if tp == item:
                return 1

            if PyObj(item).ob_type == ptr(TYPE_TYPE_ADDR):
                if cpy.PyType_IsSubtype(tp, item) != 0:
                    return 1
                if not plain:
                    break

            elif stub_call(_ll_abc_is_or_probe, item) != 0:
                r_abc: i32 = stub_call(_ll_abc_instance, inst, item)
                if r_abc != 0:
                    return r_abc

            else:
                origin: ptr = stub_call(_ll_sga_unwrap, item)
                if origin == NULL:
                    break
                r_sga: i32 = -2
                if PyObj(origin).ob_type == ptr(TYPE_TYPE_ADDR):
                    r_sga = 1 if cpy.PyType_IsSubtype(tp, origin) != 0 else 0

                elif stub_call(_ll_abc_is_or_probe, origin) != 0 and (
                        plain or stub_call(_ll_plain_class_version, tp) != u32(0)
                ):
                    r_sga = stub_call(_ll_abc_instance, inst, origin)

                cpy.Py_DecRef(origin)
                if r_sga == -2:
                    break
                if r_sga != 0:
                    return r_sga

            i += 1

        while i < n:
            r_gen: i32 = cpy.PyObject_IsInstance(inst, tup.ob_item[i])
            if r_gen != 0:
                return r_gen
            i += 1

        stub_call(_ll_plain_class_remember, PyObj(inst).ob_type)
        return 0

    if tp == cls:
        return 1
    if stub_call(_ll_abc_is_or_probe, cls) != 0:
        return stub_call(_ll_abc_instance, inst, cls)
    orig: ptr = stub_call(_ll_sga_unwrap, cls)
    if orig != NULL:
        if PyObj(orig).ob_type == ptr(TYPE_TYPE_ADDR):
            r_t: i32 = 1 if cpy.PyType_IsSubtype(tp, orig) != 0 else 0
            cpy.Py_DecRef(orig)
            return r_t

        if stub_call(_ll_abc_is_or_probe, orig) != 0 and (
                _plain_class_cached(tp) or stub_call(_ll_plain_class_version, tp) != u32(0)
        ):
            r_a: i32 = stub_call(_ll_abc_instance, inst, orig)
            cpy.Py_DecRef(orig)
            return r_a

        cpy.Py_DecRef(orig)

    r: i32 = cpy.PyObject_IsInstance(inst, cls)
    if r == 0 and PyObj(cls).ob_type == ptr(TYPE_TYPE_ADDR):
        stub_call(_ll_plain_class_remember, PyObj(inst).ob_type)
    return r


# cpy: Objects/abstract.c:PyObject_IsInstance, Modules/_abc.c:_abc__abc_instancecheck_impl
# cpy: Objects/typeobject.c:PyType_IsSubtype
@mir_fn
def ll_isinstance_remembered(inst: ptr, cls: ptr) -> i32:
    tp: ptr = PyObj(inst).ob_type
    one_slot: ptr = stack_alloc(8)
    store_ptr(one_slot, 0, cls)
    n: i64 = 1
    items: ptr = one_slot
    if PyObj(cls).ob_type == ptr(TUPLE_TYPE_ADDR):
        n = PyTuple(cls).ob_size
        items = cls + OBJ.tuple_items_offset

    plain_checked: bool_ = False
    i: i64 = 0
    while i < n:
        item: ptr = load_ptr(items, i * 8)
        if tp == item:
            return 1

        if PyObj(item).ob_type == ptr(TYPE_TYPE_ADDR):
            if cpy.PyType_IsSubtype(tp, item) != 0:
                return 1

            if not plain_checked:
                if not _plain_class_cached(tp) and stub_call(_ll_plain_class_check_and_remember, tp) == 0:
                    return -1
                plain_checked = True

        elif _abc_is_fast(item):
            counter: ptr = load_ptr(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_COUNTER_OFF)
            if counter == NULL:
                return -1
            known_abc: i32 = _abc_lookup(tp, item, counter)
            if known_abc != 0:
                return known_abc

        else:
            origin: ptr = stub_call(_ll_sga_unwrap, item)
            if origin == NULL:
                return -1
            known_sga: i32 = -1
            if PyObj(origin).ob_type == ptr(TYPE_TYPE_ADDR):
                known_sga = 1 if cpy.PyType_IsSubtype(tp, origin) != 0 else 0

            elif _abc_is_fast(origin):
                counter_s: ptr = load_ptr(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_COUNTER_OFF)
                if counter_s != NULL:
                    known_sga = _abc_lookup(tp, origin, counter_s)

            cpy.Py_DecRef(origin)
            if known_sga != 0:
                return known_sga

        i += 1

    return 0


# cpy: Objects/abstract.c:PyObject_IsSubclass, Modules/_abc.c:_abc__abc_subclasscheck_impl
# cpy: Objects/typeobject.c:PyType_IsSubtype
@mir_fn
def ll_issubclass_remembered(derived: ptr, cls: ptr) -> i32:
    if not _is_type_obj(derived):
        return -1
    one_slot: ptr = stack_alloc(8)
    store_ptr(one_slot, 0, cls)
    n: i64 = 1
    items: ptr = one_slot
    if PyObj(cls).ob_type == ptr(TUPLE_TYPE_ADDR):
        n = PyTuple(cls).ob_size
        items = cls + OBJ.tuple_items_offset

    i: i64 = 0
    while i < n:
        item: ptr = load_ptr(items, i * 8)
        if PyObj(item).ob_type == ptr(TYPE_TYPE_ADDR):
            if derived == item or cpy.PyType_IsSubtype(derived, item) != 0:
                return 1

        elif _abc_is_fast(item):
            counter: ptr = load_ptr(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_COUNTER_OFF)
            if counter == NULL:
                return -1
            known_abc: i32 = _abc_lookup(derived, item, counter)
            if known_abc != 0:
                return known_abc

        else:
            origin: ptr = stub_call(_ll_sga_unwrap, item)
            if origin == NULL:
                return -1
            known_sga: i32 = -1
            if PyObj(origin).ob_type == ptr(TYPE_TYPE_ADDR):
                known_sga = 1 if (derived == origin or cpy.PyType_IsSubtype(derived, origin) != 0) else 0

            elif _abc_is_fast(origin):
                counter_s: ptr = load_ptr(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_COUNTER_OFF)
                if counter_s != NULL:
                    known_sga = _abc_lookup(derived, origin, counter_s)

            cpy.Py_DecRef(origin)
            if known_sga != 0:
                return known_sga

        i += 1

    return 0


# cpy: Modules/_abc.c:_abc__abc_subclasscheck_impl, Objects/abstract.c:PyObject_IsSubclass
@mir_fn
def _ll_abc_subclass(derived: ptr, cls: ptr) -> i32:
    counter: ptr = load_ptr(ptr(ABC_SGA_STATE_ADDR), ABC_SGA_COUNTER_OFF)
    asked_at: u64 = u64(0)
    key: u64 = u64(0)
    if counter != NULL:
        known: i32 = _abc_lookup(derived, cls, counter)
        if known >= 0:
            return known
        asked_at = atomic_load_u64_acquire(counter)
        key = _abc_key(derived, cls)
        if key == u64(0):
            cpy.PyUnstable_Type_AssignVersionTag(derived)
            cpy.PyUnstable_Type_AssignVersionTag(cls)
            key = _abc_key(derived, cls)

    r_sub: i32 = cpy.PyObject_IsSubclass(derived, cls)
    if r_sub >= 0 and key != u64(0) and _abc_key(derived, cls) == key:
        if stub_call(_ll_plain_class_version, derived) == u32(key >> u64(32)):
            stub_call(_ll_abc_remember, key, counter, asked_at, r_sub)

    return r_sub


# cpy: Objects/abstract.c:PyObject_IsSubclass, Objects/abstract.c:abstract_issubclass
# cpy: Objects/typeobject.c:PyType_IsSubtype
@mir_fn
def ll_issubclass(derived: ptr, cls: ptr) -> i32:
    is_tp: bool_ = _is_type_obj(derived)
    if is_tp and PyObj(cls).ob_type == ptr(TUPLE_TYPE_ADDR):
        tup = PyTuple(cls)
        n: i64 = tup.ob_size
        i: i64 = 0
        while i < n:
            item: ptr = tup.ob_item[i]
            if PyObj(item).ob_type == ptr(TYPE_TYPE_ADDR):
                if derived == item or cpy.PyType_IsSubtype(derived, item) != 0:
                    return 1

            elif stub_call(_ll_abc_is_or_probe, item) != 0:
                r_abc: i32 = stub_call(_ll_abc_subclass, derived, item)
                if r_abc != 0:
                    return r_abc

            else:
                origin: ptr = stub_call(_ll_sga_unwrap, item)
                handled: bool_ = False
                if origin != NULL:
                    r_sga: i32 = -2
                    if PyObj(origin).ob_type == ptr(TYPE_TYPE_ADDR):
                        r_sga = 1 if (derived == origin or cpy.PyType_IsSubtype(derived, origin) != 0) else 0
                    elif stub_call(_ll_abc_is_or_probe, origin) != 0:
                        r_sga = stub_call(_ll_abc_subclass, derived, origin)
                    cpy.Py_DecRef(origin)
                    if r_sga != -2:
                        if r_sga != 0:
                            return r_sga
                        handled = True

                if not handled:
                    r_gen: i32 = cpy.PyObject_IsSubclass(derived, item)
                    if r_gen != 0:
                        return r_gen

            i += 1

        return 0

    unwrapped: ptr = stub_call(_ll_sga_unwrap, cls) if is_tp else NULL
    target: ptr = unwrapped if unwrapped != NULL else cls
    if is_tp:
        if unwrapped != NULL and PyObj(unwrapped).ob_type == ptr(TYPE_TYPE_ADDR):
            r_t: i32 = 1 if (derived == unwrapped or cpy.PyType_IsSubtype(derived, unwrapped) != 0) else 0
            cpy.Py_DecRef(unwrapped)
            return r_t

        if stub_call(_ll_abc_is_or_probe, target) != 0:
            r_sub: i32 = stub_call(_ll_abc_subclass, derived, target)
            if unwrapped != NULL:
                cpy.Py_DecRef(unwrapped)
            return r_sub

    if unwrapped != NULL:
        cpy.Py_DecRef(unwrapped)
    return cpy.PyObject_IsSubclass(derived, cls)


# cpy: Objects/abstract.c:PyObject_IsInstance, Objects/typeobject.c:PyType_IsSubtype
# cpy: Include/cpython/object.h:PyTypeObject
@mir_fn
def ll_isinstance_pair_cache(inst: ptr, cls: ptr) -> i32:
    """
    Cold miss path for single non-leaf plain-class `isinstance(inst, cls)`: validates and caches
    `(tp_version_tag << 32) | cls_version_tag` into the lock-free 1024-entry `INST_YES`/`INST_NO` tables.
    """

    tp: ptr = PyObj(inst).ob_type
    tv: u32 = PyType(tp).tp_version_tag
    if tv == u32(0):
        cpy.PyUnstable_Type_AssignVersionTag(tp)
        tv = PyType(tp).tp_version_tag
    cv: u32 = u32(0)
    if PyObj(cls).ob_type == ptr(TYPE_TYPE_ADDR):
        cv = PyType(cls).tp_version_tag
        if cv == u32(0):
            cpy.PyUnstable_Type_AssignVersionTag(cls)
            cv = PyType(cls).tp_version_tag

    known: i32 = stub_call(ll_isinstance_remembered, inst, cls)
    if known < 0 or PyObj(cls).ob_type != ptr(TYPE_TYPE_ADDR) or tv == u32(0) or cv == u32(0):
        return known

    if PyType(tp).tp_version_tag == tv and PyType(cls).tp_version_tag == cv:
        key: u64 = (u64(tv) << u64(32)) | u64(cv)
        off: i64 = i64((key * u64(_CACHE_HASH_MUL)) >> u64(INST_SHIFT)) * 8
        if known != 0:
            atomic_store_u64_relaxed(ptr(INST_YES_ADDR), off, key)
        else:
            atomic_store_u64_relaxed(ptr(INST_NO_ADDR), off, key)

    return known


# cpy: Objects/abstract.c:PyObject_IsInstance, Objects/typeobject.c:PyType_IsSubtype
# cpy: Include/object.h:_object
@mir_fn
def ll_isinstance_site4(inst: ptr, cls: ptr, words: ptr) -> i32:
    tp: ptr = PyObj(inst).ob_type
    version: u32 = PyType(tp).tp_version_tag
    known: i32 = stub_call(ll_isinstance_remembered, inst, cls)
    if known < 0 or version == u32(0):
        return known

    if PyObj(cls).ob_type == ptr(TUPLE_TYPE_ADDR):
        t = PyTuple(cls)
        n: i64 = t.ob_size
        i: i64 = 0
        while i < n:
            if PyObj(t.ob_item[i]).ob_type != ptr(TYPE_TYPE_ADDR):
                return known
            i += 1

    elif PyObj(cls).ob_type != ptr(TYPE_TYPE_ADDR):
        return known

    if PyType(tp).tp_version_tag == version:
        base: i64 = 16 if known != 0 else 0
        ver64: u64 = u64(version)
        prev: u64 = atomic_load_u64_relaxed(words, base)
        if prev != ver64:
            atomic_store_u64_relaxed(words, base + 8, prev)
            atomic_store_u64_relaxed(words, base, ver64)

    return known


# cpy: Modules/_abc.c:_abc__abc_instancecheck_impl, Lib/typing.py:_SpecialGenericAlias
# cpy: Include/cpython/object.h:PyTypeObject
@mir_fn
def ll_isinstance_abc_site(inst: ptr, cls: ptr, words: ptr, counter: ptr) -> i32:
    tok0: u64 = atomic_load_u64_acquire(counter) if counter != NULL else u64(0)
    tp: ptr = PyObj(inst).ob_type
    version: u32 = PyType(tp).tp_version_tag
    known: i32 = stub_call(ll_isinstance_remembered, inst, cls)
    if (
            known < 0 or
            version == u32(0) or
            counter == NULL or
            tok0 == u64(0) or
            tok0 >= (u64(1) << u64(31))
    ):
        return known

    if PyType(tp).tp_version_tag == version and atomic_load_u64_acquire(counter) == tok0:
        packed: u64 = (tok0 << u64(32)) | u64(version)
        if known != 0:
            atomic_store_u64_relaxed(words, 0, packed)
        else:
            prev: u64 = atomic_load_u64_relaxed(words, 8)
            if prev != packed:
                atomic_store_u64_relaxed(words, 16, prev)
                atomic_store_u64_relaxed(words, 8, packed)

    return known


# cpy: Objects/typeobject.c:type_name, Include/cpython/object.h:PyTypeObject
@mir_fn
def ll_type_name(cls: ptr, qualname: i32) -> ptr:
    if qualname != 0:
        return cpy.PyType_GetQualName(cls)
    return cpy.PyType_GetName(cls)


##
# Registration


def register(reg: StubRegistry) -> None:
    for fn in (
            ll_load_class,
            ll_isinstance,
            ll_isinstance_remembered,
            ll_issubclass,
            ll_issubclass_remembered,
            ll_isinstance_pair_cache,
            ll_isinstance_site4,
            ll_isinstance_abc_site,
            ll_type_name,
    ):
        reg.register(fn.__name__, fn)
