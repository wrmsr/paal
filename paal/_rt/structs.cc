// Minimal C struct-type factory (`_rt.make_struct_type`) for non-GC and/or unboxed-member dataclasses.
// All dataclass/annotation/field inspection and layout ordering happens in Python; this unit validates bases,
// computes aligned C member offsets, builds the heap type via `PyType_FromMetaclass`, and provides precomputed
// flat-offset dealloc/GC slots (plus a zero-loop POD dealloc for non-GC structs with no object slots or weakrefs).

#include "structs.hh"

#include "arena.hh"

#include "internal/pycore_object.h"      // _Py_DECREF_TYPE
#include "internal/pycore_typeobject.h"  // _PyType_LookupRef

#include <climits>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <vector>


namespace {

static constexpr uint32_t kPaalStructMetaMagic = 0x50414153u;  // "PAAS"
static const char kPaalStructMetaCapName[] = "paal._rt.struct_meta";
static const char kCachedHashAttrName[] = "__paal_dataclass__cached_hash__";
static const char kComputeHashAttrName[] = "__paal_dataclass__compute_hash__";

static constexpr uint8_t kMetaNoGc = 1u << 0;
static constexpr uint8_t kMetaPod = 1u << 1;
static constexpr uint8_t kMetaArena = 1u << 2;

static PyMutex g_structs_init_mutex = {0};
static PyObject *g_compute_hash_name = nullptr;

struct PaalStructMeta {
    uint32_t magic;
    uint16_t n_obj;
    uint16_t cached_hash_offset;  // 0 if no C cached-hash slot
    uint8_t flags;
    uint8_t _pad;
    uint16_t obj_offsets[1];
};

static void
paal_struct_meta_destroy(PyObject *cap)
{
    void *p = PyCapsule_GetPointer(cap, kPaalStructMetaCapName);
    if (p == nullptr) {
        PyErr_Clear();
        return;
    }
    PyMem_RawFree(p);
}

struct MemberKindInfo {
    int py_type;
    Py_ssize_t size;
    Py_ssize_t align;
};

static bool
parse_member_kind(const char *kind, MemberKindInfo *out)
{
    if (std::strcmp(kind, "obj") == 0) {
        *out = {Py_T_OBJECT_EX, static_cast<Py_ssize_t>(sizeof(PyObject *)), static_cast<Py_ssize_t>(alignof(PyObject *))};
        return true;
    }

    if (std::strcmp(kind, "i8") == 0) {
        *out = {Py_T_BYTE, static_cast<Py_ssize_t>(sizeof(signed char)), static_cast<Py_ssize_t>(alignof(signed char))};
        return true;
    }

    if (std::strcmp(kind, "u8") == 0) {
        *out = {Py_T_UBYTE, static_cast<Py_ssize_t>(sizeof(unsigned char)), static_cast<Py_ssize_t>(alignof(unsigned char))};
        return true;
    }

    if (std::strcmp(kind, "i16") == 0) {
        static_assert(sizeof(short) == 2);
        *out = {Py_T_SHORT, static_cast<Py_ssize_t>(sizeof(short)), static_cast<Py_ssize_t>(alignof(short))};
        return true;
    }

    if (std::strcmp(kind, "u16") == 0) {
        static_assert(sizeof(unsigned short) == 2);
        *out = {Py_T_USHORT, static_cast<Py_ssize_t>(sizeof(unsigned short)), static_cast<Py_ssize_t>(alignof(unsigned short))};
        return true;
    }

    if (std::strcmp(kind, "i32") == 0) {
        static_assert(sizeof(int) == 4);
        *out = {Py_T_INT, static_cast<Py_ssize_t>(sizeof(int)), static_cast<Py_ssize_t>(alignof(int))};
        return true;
    }

    if (std::strcmp(kind, "u32") == 0) {
        static_assert(sizeof(unsigned int) == 4);
        *out = {Py_T_UINT, static_cast<Py_ssize_t>(sizeof(unsigned int)), static_cast<Py_ssize_t>(alignof(unsigned int))};
        return true;
    }

    if (std::strcmp(kind, "i64") == 0) {
        static_assert(sizeof(long long) == 8);
        *out = {Py_T_LONGLONG, static_cast<Py_ssize_t>(sizeof(long long)), static_cast<Py_ssize_t>(alignof(long long))};
        return true;
    }

    if (std::strcmp(kind, "u64") == 0) {
        static_assert(sizeof(unsigned long long) == 8);
        *out = {Py_T_ULONGLONG, static_cast<Py_ssize_t>(sizeof(unsigned long long)), static_cast<Py_ssize_t>(alignof(unsigned long long))};
        return true;
    }

    if (std::strcmp(kind, "f32") == 0) {
        static_assert(sizeof(float) == 4);
        *out = {Py_T_FLOAT, static_cast<Py_ssize_t>(sizeof(float)), static_cast<Py_ssize_t>(alignof(float))};
        return true;
    }

    if (std::strcmp(kind, "f64") == 0) {
        static_assert(sizeof(double) == 8);
        *out = {Py_T_DOUBLE, static_cast<Py_ssize_t>(sizeof(double)), static_cast<Py_ssize_t>(alignof(double))};
        return true;
    }

    if (std::strcmp(kind, "bool") == 0) {
        static_assert(sizeof(char) == 1);
        *out = {Py_T_BOOL, static_cast<Py_ssize_t>(sizeof(char)), static_cast<Py_ssize_t>(alignof(char))};
        return true;
    }

    return false;
}

static inline Py_ssize_t
align_up(Py_ssize_t value, Py_ssize_t align)
{
    return (value + align - 1) & ~(align - 1);
}

static void paal_struct_dealloc_pod(PyObject *self);
static void paal_struct_dealloc_nogc(PyObject *self);
static void paal_struct_dealloc_gc(PyObject *self);

static inline bool
is_paal_struct_dealloc(destructor fn)
{
    return fn == paal_struct_dealloc_pod || fn == paal_struct_dealloc_nogc || fn == paal_struct_dealloc_gc;
}

static inline const PaalStructMeta *
get_struct_meta(PyTypeObject *tp)
{
    if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0 || !is_paal_struct_dealloc(tp->tp_dealloc)) {
        return nullptr;
    }
    const auto *meta = static_cast<const PaalStructMeta *>(reinterpret_cast<PyHeapTypeObject *>(tp)->ht_token);
    return (meta != nullptr && meta->magic == kPaalStructMetaMagic) ? meta : nullptr;
}

static inline uint16_t
get_cached_hash_offset(PyTypeObject *tp)
{
    const PaalStructMeta *meta = get_struct_meta(tp);
    if (meta != nullptr) [[likely]] {
        return meta->cached_hash_offset;
    }
    for (PyTypeObject *cur = tp->tp_base; cur != nullptr && cur != &PyBaseObject_Type; cur = cur->tp_base) {
        meta = get_struct_meta(cur);
        if (meta != nullptr && meta->cached_hash_offset != 0) {
            return meta->cached_hash_offset;
        }
    }
    return 0;
}

static Py_hash_t
paal_struct_cached_hash(PyObject *self)
{
    static_assert(sizeof(Py_hash_t) == sizeof(int64_t));
    PyTypeObject *tp = Py_TYPE(self);
    uint16_t off = get_cached_hash_offset(tp);
    if (off == 0) [[unlikely]] {
        PyErr_Format(PyExc_TypeError, "unhashable type: '%s'", tp->tp_name);
        return -1;
    }
    int64_t *slot = reinterpret_cast<int64_t *>(reinterpret_cast<char *>(self) + off);
    int64_t raw = _Py_atomic_load_int64_relaxed(slot);
    if (raw != 0) [[likely]] {
        return static_cast<Py_hash_t>(~raw);
    }
    PyObject *name = static_cast<PyObject *>(_Py_atomic_load_ptr_acquire(&g_compute_hash_name));
    if (name == nullptr) [[unlikely]] {
        if (paal_structs_init() < 0) {
            return -1;
        }
        name = static_cast<PyObject *>(_Py_atomic_load_ptr_acquire(&g_compute_hash_name));
    }
    PyObject *fn = _PyType_LookupRef(tp, name);
    if (fn == nullptr) [[unlikely]] {
        PyErr_Format(PyExc_TypeError, "unhashable type: '%s'", tp->tp_name);
        return -1;
    }
    PyObject *res = PyObject_CallOneArg(fn, self);
    Py_DECREF(fn);
    if (res == nullptr) {
        return -1;
    }
    Py_hash_t h;
    if (PyLong_Check(res)) {
        h = PyLong_AsSsize_t(res);
        if (h == -1 && PyErr_Occurred()) {
            if (PyErr_ExceptionMatches(PyExc_OverflowError)) {
                PyErr_Clear();
                h = PyObject_Hash(res);
            } else {
                Py_DECREF(res);
                return -1;
            }
        } else if (h == -1) {
            h = -2;
        }
    } else {
        Py_DECREF(res);
        PyErr_SetString(PyExc_TypeError, "__hash__ method should return an integer");
        return -1;
    }
    Py_DECREF(res);
    if (h == -1) {
        return -1;
    }
    _Py_atomic_store_int64_relaxed(slot, ~static_cast<int64_t>(h));
    return h;
}

static PyObject *
paal_struct_cached_hash_get(PyObject *self, void *closure)
{
    (void)closure;
    uint16_t off = get_cached_hash_offset(Py_TYPE(self));
    if (off == 0) {
        PyErr_Format(
            PyExc_AttributeError,
            "'%s' object has no attribute '%s'",
            Py_TYPE(self)->tp_name,
            kCachedHashAttrName
        );
        return nullptr;
    }
    int64_t *slot = reinterpret_cast<int64_t *>(reinterpret_cast<char *>(self) + off);
    int64_t raw = _Py_atomic_load_int64_relaxed(slot);
    if (raw == 0) {
        PyErr_Format(
            PyExc_AttributeError,
            "'%s' object has no attribute '%s'",
            Py_TYPE(self)->tp_name,
            kCachedHashAttrName
        );
        return nullptr;
    }
    return PyLong_FromSsize_t(static_cast<Py_ssize_t>(~raw));
}

static PyGetSetDef paal_struct_cached_hash_getset[] = {
    {
        kCachedHashAttrName,
        paal_struct_cached_hash_get,
        nullptr,
        nullptr,
        nullptr,
    },
    {nullptr, nullptr, nullptr, nullptr, nullptr},
};

static void
paal_struct_clear_slots_slow(PyObject *self, PyTypeObject *base)
{
    for (PyTypeObject *cur = base; cur != nullptr && cur != &PyBaseObject_Type; cur = cur->tp_base) {
        const PyMemberDef *m = cur->tp_members;
        if (m == nullptr) {
            continue;
        }
        for (; m->name != nullptr; ++m) {
            if (m->type == Py_T_OBJECT_EX) {
                PyObject **slot = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(self) + m->offset);
                Py_CLEAR(*slot);
            }
        }
    }
}

static void
paal_struct_dealloc_slow(PyObject *self)
{
    PyTypeObject *tp = Py_TYPE(self);
    if (is_paal_struct_dealloc(tp->tp_dealloc) && tp->tp_finalize != nullptr) {
        if (PyObject_CallFinalizerFromDealloc(self) < 0) {
            return;
        }
    }
    if (PyType_IS_GC(tp)) {
        PyObject_GC_UnTrack(self);
    }
    if (tp->tp_weaklistoffset != 0) {
        PyObject_ClearWeakRefs(self);
    }
    PyTypeObject *base = tp;
    while (base != nullptr && !is_paal_struct_dealloc(base->tp_dealloc)) {
        base = base->tp_base;
    }
    if (base != nullptr) {
        const PaalStructMeta *meta = get_struct_meta(base);
        if (meta != nullptr) {
            char *pbase = reinterpret_cast<char *>(self);
            const uint16_t *offs = meta->obj_offsets;
            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject **slot = reinterpret_cast<PyObject **>(pbase + offs[i]);
                Py_CLEAR(*slot);
            }
        } else {
            paal_struct_clear_slots_slow(self, base);
        }
    }
    if (paal_arena_in_cage(self)) {
        paal_asan_poison_obj_payload(self, tp);
        paal_arena_obj_dealloc_finish(self);
    } else {
        tp->tp_free(self);
    }
    _Py_DECREF_TYPE(tp);
}

static void
paal_struct_dealloc_pod(PyObject *self)
{
    PyTypeObject *tp = Py_TYPE(self);
    if (tp->tp_dealloc == paal_struct_dealloc_pod) [[likely]] {
        if (tp->tp_finalize != nullptr) [[unlikely]] {
            if (PyObject_CallFinalizerFromDealloc(self) < 0) {
                return;
            }
        }
        if (paal_arena_in_cage(self)) {
            paal_asan_poison_obj_payload(self, tp);
            paal_arena_obj_dealloc_fast(self);
        } else {
            PyObject_Free(self);
        }
        _Py_DECREF_TYPE(tp);
        return;
    }
    if (paal_arena_in_cage(self)) {
        paal_asan_poison_obj_payload(self, tp);
        paal_arena_obj_dealloc_fast(self);
    } else {
        tp->tp_free(self);
    }
    _Py_DECREF_TYPE(tp);
}

static void
paal_struct_dealloc_nogc(PyObject *self)
{
    PyTypeObject *tp = Py_TYPE(self);
    if (tp->tp_dealloc == paal_struct_dealloc_nogc) [[likely]] {
        if (tp->tp_finalize != nullptr) [[unlikely]] {
            if (PyObject_CallFinalizerFromDealloc(self) < 0) {
                return;
            }
        }
        if (tp->tp_weaklistoffset != 0) [[unlikely]] {
            PyObject_ClearWeakRefs(self);
        }
        const auto *meta = static_cast<const PaalStructMeta *>(reinterpret_cast<PyHeapTypeObject *>(tp)->ht_token);
        if (meta != nullptr) [[likely]] {
            char *pbase = reinterpret_cast<char *>(self);
            const uint16_t *offs = meta->obj_offsets;
            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject **slot = reinterpret_cast<PyObject **>(pbase + offs[i]);
                PyObject *val = *slot;
                if (val != nullptr) {
                    *slot = nullptr;
                    Py_DECREF(val);
                }
            }
        } else {
            paal_struct_clear_slots_slow(self, tp);
        }
        if (paal_arena_in_cage(self)) {
            paal_asan_poison_obj_payload(self, tp);
            paal_arena_obj_dealloc_fast(self);
        } else {
            PyObject_Free(self);
        }
        _Py_DECREF_TYPE(tp);
        return;
    }
    paal_struct_dealloc_slow(self);
}

static void
paal_struct_dealloc_gc(PyObject *self)
{
    PyTypeObject *tp = Py_TYPE(self);
    if (tp->tp_dealloc == paal_struct_dealloc_gc) [[likely]] {
        if (tp->tp_finalize != nullptr) [[unlikely]] {
            if (PyObject_CallFinalizerFromDealloc(self) < 0) {
                return;
            }
        }
        PyObject_GC_UnTrack(self);
        if (tp->tp_weaklistoffset != 0) [[unlikely]] {
            PyObject_ClearWeakRefs(self);
        }
        const auto *meta = static_cast<const PaalStructMeta *>(reinterpret_cast<PyHeapTypeObject *>(tp)->ht_token);
        if (meta != nullptr) [[likely]] {
            char *pbase = reinterpret_cast<char *>(self);
            const uint16_t *offs = meta->obj_offsets;
            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject **slot = reinterpret_cast<PyObject **>(pbase + offs[i]);
                PyObject *val = *slot;
                if (val != nullptr) {
                    *slot = nullptr;
                    Py_DECREF(val);
                }
            }
        } else {
            paal_struct_clear_slots_slow(self, tp);
        }
        tp->tp_free(self);
        _Py_DECREF_TYPE(tp);
        return;
    }
    paal_struct_dealloc_slow(self);
}

static int
paal_struct_traverse(PyObject *self, visitproc visit, void *arg)
{
    PyTypeObject *tp = Py_TYPE(self);
    Py_VISIT(tp);
    PyTypeObject *base = tp;
    while (base != nullptr && base->tp_traverse != paal_struct_traverse) {
        base = base->tp_base;
    }
    if (base != nullptr) {
        const PaalStructMeta *meta = get_struct_meta(base);
        if (meta != nullptr) {
            char *pbase = reinterpret_cast<char *>(self);
            const uint16_t *offs = meta->obj_offsets;
            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject *val = *reinterpret_cast<PyObject **>(pbase + offs[i]);
                Py_VISIT(val);
            }
            return 0;
        }
    }
    for (PyTypeObject *cur = base; cur != nullptr && cur != &PyBaseObject_Type; cur = cur->tp_base) {
        const PyMemberDef *m = cur->tp_members;
        if (m == nullptr) {
            continue;
        }
        for (; m->name != nullptr; ++m) {
            if (m->type == Py_T_OBJECT_EX) {
                PyObject *val = *reinterpret_cast<PyObject **>(reinterpret_cast<char *>(self) + m->offset);
                Py_VISIT(val);
            }
        }
    }
    return 0;
}

static int
paal_struct_clear(PyObject *self)
{
    PyTypeObject *base = Py_TYPE(self);
    while (base != nullptr && base->tp_clear != paal_struct_clear) {
        base = base->tp_base;
    }
    if (base != nullptr) {
        const PaalStructMeta *meta = get_struct_meta(base);
        if (meta != nullptr) {
            char *pbase = reinterpret_cast<char *>(self);
            const uint16_t *offs = meta->obj_offsets;
            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject **slot = reinterpret_cast<PyObject **>(pbase + offs[i]);
                Py_CLEAR(*slot);
            }
            return 0;
        }
        paal_struct_clear_slots_slow(self, base);
    }
    return 0;
}

static bool
is_supported_base(PyTypeObject *b, bool no_gc)
{
    if (b == &PyBaseObject_Type) {
        return true;
    }
    if (b->tp_itemsize != 0) {
        PyErr_Format(PyExc_TypeError, "struct type cannot inherit from variable-size base '%s'", b->tp_name);
        return false;
    }
    if (b->tp_dictoffset != 0 || (b->tp_flags & (Py_TPFLAGS_MANAGED_DICT | Py_TPFLAGS_INLINE_VALUES)) != 0) {
        PyErr_Format(PyExc_TypeError, "struct type cannot inherit from __dict__ base '%s'", b->tp_name);
        return false;
    }
    if (b->tp_new != PyBaseObject_Type.tp_new || b->tp_alloc != PyType_GenericAlloc) {
        PyErr_Format(PyExc_TypeError, "struct type cannot inherit from custom-allocator base '%s'", b->tp_name);
        return false;
    }
    if (no_gc && PyType_IS_GC(b)) {
        PyErr_Format(PyExc_TypeError, "no_gc struct type cannot inherit from GC-tracked base '%s'", b->tp_name);
        return false;
    }
    if (b->tp_basicsize > static_cast<Py_ssize_t>(sizeof(PyObject))) {
        if ((b->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0) {
            PyErr_Format(PyExc_TypeError, "struct type cannot inherit from non-heap base '%s'", b->tp_name);
            return false;
        }
        if (get_struct_meta(b) == nullptr && !is_paal_struct_dealloc(b->tp_dealloc)) {
            for (PyTypeObject *cur = b; cur != nullptr && cur != &PyBaseObject_Type; cur = cur->tp_base) {
                if ((cur->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0) {
                    PyErr_Format(PyExc_TypeError, "struct type cannot inherit from non-heap base '%s'", cur->tp_name);
                    return false;
                }
                if (is_paal_struct_dealloc(cur->tp_dealloc)) {
                    break;
                }
                if (cur->tp_basicsize > static_cast<Py_ssize_t>(sizeof(PyObject)) && cur->tp_members == nullptr) {
                    PyErr_Format(PyExc_TypeError, "struct type cannot inherit from opaque base '%s'", cur->tp_name);
                    return false;
                }
            }
        }
    }
    return true;
}

}  // namespace


uintptr_t
paal_struct_dealloc_pod_addr()
{
    return reinterpret_cast<uintptr_t>(paal_struct_dealloc_pod);
}


destructor
paal_struct_pod_dealloc_fn()
{
    return paal_struct_dealloc_pod;
}


destructor
paal_struct_nogc_dealloc_fn()
{
    return paal_struct_dealloc_nogc;
}


void
paal_struct_clear_nogc_slots(PyObject *self, PyTypeObject *tp)
{
    const auto *meta = static_cast<const PaalStructMeta *>(reinterpret_cast<PyHeapTypeObject *>(tp)->ht_token);
    if (meta != nullptr) [[likely]] {
        char *pbase = reinterpret_cast<char *>(self);
        const uint16_t *offs = meta->obj_offsets;
        for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
            PyObject **slot = reinterpret_cast<PyObject **>(pbase + offs[i]);
            PyObject *val = *slot;
            if (val != nullptr) {
                *slot = nullptr;
                Py_DECREF(val);
            }
        }
    } else {
        paal_struct_clear_slots_slow(self, tp);
    }
}


PyObject *
paal_rt_is_pod_struct_type(PyObject *module, PyObject *arg)
{
    if (!PyType_Check(arg)) {
        Py_RETURN_FALSE;
    }
    PyTypeObject *tp = reinterpret_cast<PyTypeObject *>(arg);
    if (
        (tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0 &&
        tp->tp_dealloc == paal_struct_dealloc_pod &&
        tp->tp_finalize == nullptr &&
        tp->tp_del == nullptr &&
        tp->tp_weaklistoffset == 0 &&
        !PyType_IS_GC(tp)
    ) {
        Py_RETURN_TRUE;
    }
    Py_RETURN_FALSE;
}


bool
paal_struct_is_arena_type(PyTypeObject *tp)
{
    if (tp == nullptr || (tp->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0) {
        return false;
    }
    if (PyType_IS_GC(tp) || tp->tp_itemsize != 0) {
        return false;
    }
    if (tp->tp_new != PyBaseObject_Type.tp_new || tp->tp_alloc != PyType_GenericAlloc) {
        return false;
    }
    if (tp->tp_dealloc != paal_struct_dealloc_pod && tp->tp_dealloc != paal_struct_dealloc_nogc) {
        return false;
    }
    const PaalStructMeta *meta = get_struct_meta(tp);
    return meta != nullptr && (meta->flags & (kMetaNoGc | kMetaArena)) == (kMetaNoGc | kMetaArena);
}


PyObject *
paal_rt_is_arena_struct_type(PyObject *module, PyObject *arg)
{
    (void)module;
    if (!PyType_Check(arg)) {
        Py_RETURN_FALSE;
    }
    if (paal_struct_is_arena_type(reinterpret_cast<PyTypeObject *>(arg))) {
        Py_RETURN_TRUE;
    }
    Py_RETURN_FALSE;
}


int
paal_structs_init()
{
    if (_Py_atomic_load_ptr_acquire(&g_compute_hash_name) != nullptr) {
        return 0;
    }
    PyMutex_Lock(&g_structs_init_mutex);
    if (_Py_atomic_load_ptr_relaxed(&g_compute_hash_name) == nullptr) {
        PyObject *s = PyUnicode_InternFromString(kComputeHashAttrName);
        if (s == nullptr) {
            PyMutex_Unlock(&g_structs_init_mutex);
            return -1;
        }
        _Py_atomic_store_ptr_release(&g_compute_hash_name, s);
    }
    PyMutex_Unlock(&g_structs_init_mutex);
    return 0;
}


PyObject *
paal_rt_make_struct_type(PyObject *module, PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("name"),
        const_cast<char *>("bases"),
        const_cast<char *>("metaclass"),
        const_cast<char *>("members"),
        const_cast<char *>("no_gc"),
        const_cast<char *>("weakref"),
        const_cast<char *>("arena"),
        const_cast<char *>("cache_hash"),
        nullptr,
    };
    const char *name = nullptr;
    PyObject *bases_obj = nullptr;
    PyObject *meta_obj = Py_None;
    PyObject *members_obj = nullptr;
    int no_gc = 0;
    int weakref = 0;
    int arena = 0;
    int cache_hash = 0;
    if (!PyArg_ParseTupleAndKeywords(
        args,
        kwargs,
        "sOOO|pppp:make_struct_type",
        kwlist,
        &name,
        &bases_obj,
        &meta_obj,
        &members_obj,
        &no_gc,
        &weakref,
        &arena,
        &cache_hash
    )) {
        return nullptr;
    }
    if (arena && !no_gc) {
        PyErr_SetString(PyExc_TypeError, "arena=True requires no_gc=True");
        return nullptr;
    }

    if (!PyTuple_Check(bases_obj) || PyTuple_GET_SIZE(bases_obj) == 0) {
        PyErr_SetString(PyExc_TypeError, "bases must be a non-empty tuple of types");
        return nullptr;
    }

    PyTypeObject *meta = nullptr;
    if (meta_obj != Py_None) {
        if (
            !PyType_Check(meta_obj) ||
            !PyType_IsSubtype(reinterpret_cast<PyTypeObject *>(meta_obj), &PyType_Type)
        ) {
            PyErr_SetString(PyExc_TypeError, "metaclass must be a subtype of type or None");
            return nullptr;
        }
        meta = reinterpret_cast<PyTypeObject *>(meta_obj);
    }

    Py_ssize_t base_size = static_cast<Py_ssize_t>(sizeof(PyObject));
    PyTypeObject *solid_base = nullptr;
    bool base_has_weakref = false;
    Py_ssize_t n_bases = PyTuple_GET_SIZE(bases_obj);
    for (Py_ssize_t i = 0; i < n_bases; ++i) {
        PyObject *item = PyTuple_GET_ITEM(bases_obj, i);
        if (!PyType_Check(item)) {
            PyErr_SetString(PyExc_TypeError, "bases must contain only types");
            return nullptr;
        }
        PyTypeObject *b = reinterpret_cast<PyTypeObject *>(item);
        if (!is_supported_base(b, no_gc != 0)) {
            return nullptr;
        }
        if (b->tp_weaklistoffset != 0) {
            base_has_weakref = true;
        }
        if (b->tp_basicsize > static_cast<Py_ssize_t>(sizeof(PyObject))) {
            if (solid_base != nullptr && !PyType_IsSubtype(b, solid_base) && !PyType_IsSubtype(solid_base, b)) {
                PyErr_SetString(PyExc_TypeError, "multiple bases have incompatible instance layouts");
                return nullptr;
            }
            if (solid_base == nullptr || b->tp_basicsize > base_size) {
                solid_base = b;
                base_size = b->tp_basicsize;
            }
        }
    }

    PyObject *members_seq = PySequence_Fast(members_obj, "members must be a sequence of (name, kind) pairs");
    if (members_seq == nullptr) {
        return nullptr;
    }
    Py_ssize_t n_members = PySequence_Fast_GET_SIZE(members_seq);
    PyObject *names_tuple = n_members > 0 ? PyTuple_New(n_members) : nullptr;
    if (n_members > 0 && names_tuple == nullptr) {
        Py_DECREF(members_seq);
        return nullptr;
    }

    std::vector<PyMemberDef> defs;
    defs.reserve(static_cast<size_t>(n_members) + 2);
    std::vector<Py_ssize_t> all_obj_offsets;

    uint16_t base_cached_hash_offset = 0;
    if (solid_base != nullptr) {
        base_cached_hash_offset = get_cached_hash_offset(solid_base);
        const PaalStructMeta *bmeta = get_struct_meta(solid_base);
        if (bmeta != nullptr) {
            all_obj_offsets.reserve(bmeta->n_obj + static_cast<size_t>(n_members));
            for (uint16_t i = 0; i < bmeta->n_obj; ++i) {
                all_obj_offsets.push_back(bmeta->obj_offsets[i]);
            }
        } else {
            for (PyTypeObject *cur = solid_base; cur != nullptr && cur != &PyBaseObject_Type; cur = cur->tp_base) {
                const PyMemberDef *m = cur->tp_members;
                if (m == nullptr) {
                    continue;
                }
                for (; m->name != nullptr; ++m) {
                    if (m->type == Py_T_OBJECT_EX) {
                        all_obj_offsets.push_back(m->offset);
                    }
                }
            }
        }
    }

    Py_ssize_t off = base_size;

    for (Py_ssize_t i = 0; i < n_members; ++i) {
        PyObject *pair = PySequence_Fast_GET_ITEM(members_seq, i);
        if (!PyTuple_Check(pair) || PyTuple_GET_SIZE(pair) != 2) {
            PyErr_SetString(PyExc_TypeError, "each member spec must be a (name, kind) 2-tuple");
            Py_XDECREF(names_tuple);
            Py_DECREF(members_seq);
            return nullptr;
        }
        PyObject *fname_obj = PyTuple_GET_ITEM(pair, 0);
        PyObject *kind_obj = PyTuple_GET_ITEM(pair, 1);
        if (!PyUnicode_CheckExact(fname_obj) || !PyUnicode_CheckExact(kind_obj)) {
            PyErr_SetString(PyExc_TypeError, "member name and kind must be str");
            Py_XDECREF(names_tuple);
            Py_DECREF(members_seq);
            return nullptr;
        }
        const char *cname = PyUnicode_AsUTF8(fname_obj);
        const char *ckind = PyUnicode_AsUTF8(kind_obj);
        if (cname == nullptr || ckind == nullptr) {
            Py_XDECREF(names_tuple);
            Py_DECREF(members_seq);
            return nullptr;
        }
        MemberKindInfo info{};
        if (!parse_member_kind(ckind, &info)) {
            PyErr_Format(PyExc_ValueError, "unknown struct member kind: %R", kind_obj);
            Py_XDECREF(names_tuple);
            Py_DECREF(members_seq);
            return nullptr;
        }
        off = align_up(off, info.align);
        PyTuple_SET_ITEM(names_tuple, i, Py_NewRef(fname_obj));
        defs.push_back(PyMemberDef{cname, info.py_type, off, 0, nullptr});
        if (info.py_type == Py_T_OBJECT_EX) {
            all_obj_offsets.push_back(off);
        }
        off += info.size;
    }
    Py_DECREF(members_seq);

    uint16_t cached_hash_offset = base_cached_hash_offset;
    if (cache_hash && cached_hash_offset == 0) {
        off = align_up(off, static_cast<Py_ssize_t>(alignof(int64_t)));
        if (off + static_cast<Py_ssize_t>(sizeof(int64_t)) > UINT16_MAX) {
            Py_XDECREF(names_tuple);
            PyErr_SetString(PyExc_OverflowError, "cached_hash struct basicsize exceeds UINT16_MAX");
            return nullptr;
        }
        cached_hash_offset = static_cast<uint16_t>(off);
        off += static_cast<Py_ssize_t>(sizeof(int64_t));
    }

    bool has_weakref = base_has_weakref || (weakref != 0);
    if (weakref && !base_has_weakref) {
        off = align_up(off, static_cast<Py_ssize_t>(alignof(PyObject *)));
        defs.push_back(PyMemberDef{"__weaklistoffset__", Py_T_PYSSIZET, off, Py_READONLY, nullptr});
        off += static_cast<Py_ssize_t>(sizeof(PyObject *));
    }

    off = align_up(off, static_cast<Py_ssize_t>(alignof(void *)));
    if (off > INT_MAX) {
        Py_XDECREF(names_tuple);
        PyErr_SetString(PyExc_OverflowError, "struct basicsize exceeds INT_MAX");
        return nullptr;
    }
    defs.push_back(PyMemberDef{nullptr, 0, 0, 0, nullptr});

    bool can_fast_meta = all_obj_offsets.size() <= UINT16_MAX && off <= UINT16_MAX;
    if ((cache_hash || cached_hash_offset != 0) && !can_fast_meta) {
        Py_XDECREF(names_tuple);
        PyErr_SetString(PyExc_OverflowError, "cached_hash struct basicsize exceeds UINT16_MAX");
        return nullptr;
    }
    PaalStructMeta *smeta = nullptr;
    PyObject *meta_cap = nullptr;
    if (can_fast_meta) {
        size_t n_obj = all_obj_offsets.size();
        size_t alloc_sz = sizeof(PaalStructMeta) + (n_obj > 1 ? (n_obj - 1) * sizeof(uint16_t) : 0);
        smeta = static_cast<PaalStructMeta *>(PyMem_RawMalloc(alloc_sz));
        if (smeta == nullptr) {
            Py_XDECREF(names_tuple);
            return PyErr_NoMemory();
        }
        smeta->magic = kPaalStructMetaMagic;
        smeta->n_obj = static_cast<uint16_t>(n_obj);
        smeta->cached_hash_offset = cached_hash_offset;
        uint8_t mflags = 0;
        if (no_gc) {
            mflags |= kMetaNoGc;
            if (n_obj == 0 && !has_weakref) {
                mflags |= kMetaPod;
            }
            if (arena) {
                mflags |= kMetaArena;
            }
        }
        smeta->flags = mflags;
        smeta->_pad = 0;
        if (n_obj == 0) {
            smeta->obj_offsets[0] = 0;
        } else {
            for (size_t i = 0; i < n_obj; ++i) {
                smeta->obj_offsets[i] = static_cast<uint16_t>(all_obj_offsets[i]);
            }
        }
        meta_cap = PyCapsule_New(smeta, kPaalStructMetaCapName, paal_struct_meta_destroy);
        if (meta_cap == nullptr) {
            PyMem_RawFree(smeta);
            Py_XDECREF(names_tuple);
            return nullptr;
        }
    }

    bool is_pod = (no_gc != 0) && all_obj_offsets.empty() && !has_weakref;
    destructor dealloc_fn = (no_gc == 0)
        ? paal_struct_dealloc_gc
        : (is_pod ? paal_struct_dealloc_pod : paal_struct_dealloc_nogc);

    PyType_Slot slots[10];
    int s = 0;
    slots[s++] = {Py_tp_dealloc, reinterpret_cast<void *>(dealloc_fn)};
    slots[s++] = {Py_tp_free, reinterpret_cast<void *>(no_gc ? PyObject_Free : PyObject_GC_Del)};
    if (smeta != nullptr) {
        slots[s++] = {Py_tp_token, smeta};
    }
    if (!no_gc) {
        slots[s++] = {Py_tp_traverse, reinterpret_cast<void *>(paal_struct_traverse)};
        slots[s++] = {Py_tp_clear, reinterpret_cast<void *>(paal_struct_clear)};
    }
    if (defs.size() > 1) {
        slots[s++] = {Py_tp_members, defs.data()};
    }
    if (cache_hash) {
        slots[s++] = {Py_tp_hash, reinterpret_cast<void *>(paal_struct_cached_hash)};
        if (base_cached_hash_offset == 0) {
            slots[s++] = {Py_tp_getset, paal_struct_cached_hash_getset};
        }
    }
    slots[s++] = {0, nullptr};

    unsigned int flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_BASETYPE;
    if (!no_gc) {
        flags |= Py_TPFLAGS_HAVE_GC;
    }

    PyType_Spec spec = {
        .name = name,
        .basicsize = static_cast<int>(off),
        .itemsize = 0,
        .flags = flags,
        .slots = slots,
    };

    PyObject *res = PyType_FromMetaclass(meta, nullptr, &spec, bases_obj);
    if (res == nullptr) {
        Py_XDECREF(meta_cap);
        Py_XDECREF(names_tuple);
        return nullptr;
    }

    if (names_tuple != nullptr || meta_cap != nullptr) {
        auto *ht = reinterpret_cast<PyHeapTypeObject *>(res);
        if (ht->ht_slots != nullptr) {
            Py_XDECREF(meta_cap);
            Py_XDECREF(names_tuple);
            Py_DECREF(res);
            PyErr_SetString(PyExc_RuntimeError, "unexpected pre-populated ht_slots on struct type");
            return nullptr;
        }
        if (names_tuple != nullptr && meta_cap != nullptr) {
            PyObject *pair = PyTuple_New(2);
            if (pair == nullptr) {
                Py_DECREF(meta_cap);
                Py_DECREF(names_tuple);
                Py_DECREF(res);
                return nullptr;
            }
            PyTuple_SET_ITEM(pair, 0, names_tuple);
            PyTuple_SET_ITEM(pair, 1, meta_cap);
            ht->ht_slots = pair;
        } else {
            ht->ht_slots = names_tuple != nullptr ? names_tuple : meta_cap;
        }
    }

    if (no_gc && PyType_IS_GC(reinterpret_cast<PyTypeObject *>(res))) {
        Py_DECREF(res);
        PyErr_SetString(PyExc_TypeError, "failed to create non-GC struct type");
        return nullptr;
    }

    return res;
}
