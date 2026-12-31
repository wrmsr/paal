// Minimal C struct-type factory (`_rt.make_struct_type`) for non-GC and/or unboxed-member dataclasses.
// All dataclass/annotation/field inspection and layout ordering happens in Python; this unit validates bases,
// computes aligned C member offsets, builds the heap type via `PyType_FromMetaclass`, and provides precomputed
// flat-offset dealloc/GC slots (plus a zero-loop POD dealloc for non-GC structs with no object slots or weakrefs).

#include "structs.h"

#include "registry.h"
#include "vec.h"

#include "internal/pycore_object.h"  // _Py_DECREF_TYPE

#include <limits.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>


// === === === //


#define STRUCT_META_MAGIC 0x50414153u  // "PAAS"
static const char STRUCT_META_CAP_NAME[] = "paal._rt.struct_meta";

#define META_NO_GC ((uint8_t)(1u << 0))
#define META_POD ((uint8_t)(1u << 1))

typedef struct {
    uint32_t magic;
    uint16_t n_obj;
    uint8_t flags;
    uint8_t _pad;
    uint16_t obj_offsets[1];
} StructMeta;

VEC_DEFINE(MemberDefVec, PyMemberDef, member_def_vec)

static void
struct_meta_destroy(PyObject *cap)
{
    void *p = PyCapsule_GetPointer(cap, STRUCT_META_CAP_NAME);
    if (p == NULL) {
        PyErr_Clear();
        return;
    }

    PyMem_RawFree(p);
}

typedef struct {
    int py_type;
    Py_ssize_t size;
    Py_ssize_t align;
} MemberKindInfo;

static bool
parse_member_kind(const char *kind, MemberKindInfo *out)
{
    if (strcmp(kind, "obj") == 0) {
        *out = (MemberKindInfo){
            Py_T_OBJECT_EX,
            (Py_ssize_t)(sizeof(PyObject *)),
            (Py_ssize_t)(alignof(PyObject *)),
        };
        return true;
    }

    if (strcmp(kind, "i8") == 0) {
        *out = (MemberKindInfo){
            Py_T_BYTE,
            (Py_ssize_t)(sizeof(signed char)),
            (Py_ssize_t)(alignof(signed char)),
        };
        return true;
    }

    if (strcmp(kind, "u8") == 0) {
        *out = (MemberKindInfo){
            Py_T_UBYTE,
            (Py_ssize_t)(sizeof(unsigned char)),
            (Py_ssize_t)(alignof(unsigned char)),
        };
        return true;
    }

    if (strcmp(kind, "i16") == 0) {
        _Static_assert(sizeof(short) == 2, "short must be 2 bytes");
        *out = (MemberKindInfo){
            Py_T_SHORT,
            (Py_ssize_t)(sizeof(short)),
            (Py_ssize_t)(alignof(short)),
        };
        return true;
    }

    if (strcmp(kind, "u16") == 0) {
        _Static_assert(sizeof(unsigned short) == 2, "unsigned short must be 2 bytes");
        *out = (MemberKindInfo){
            Py_T_USHORT,
            (Py_ssize_t)(sizeof(unsigned short)),
            (Py_ssize_t)(alignof(unsigned short)),
        };
        return true;
    }

    if (strcmp(kind, "i32") == 0) {
        _Static_assert(sizeof(int) == 4, "int must be 4 bytes");
        *out = (MemberKindInfo){
            Py_T_INT,
            (Py_ssize_t)(sizeof(int)),
            (Py_ssize_t)(alignof(int)),
        };
        return true;
    }

    if (strcmp(kind, "u32") == 0) {
        _Static_assert(sizeof(unsigned int) == 4, "unsigned int must be 4 bytes");
        *out = (MemberKindInfo){
            Py_T_UINT,
            (Py_ssize_t)(sizeof(unsigned int)),
            (Py_ssize_t)(alignof(unsigned int)),
        };
        return true;
    }

    if (strcmp(kind, "i64") == 0) {
        _Static_assert(sizeof(long long) == 8, "long long must be 8 bytes");
        *out = (MemberKindInfo){
            Py_T_LONGLONG,
            (Py_ssize_t)(sizeof(long long)),
            (Py_ssize_t)(alignof(long long)),
        };
        return true;
    }

    if (strcmp(kind, "u64") == 0) {
        _Static_assert(sizeof(unsigned long long) == 8, "unsigned long long must be 8 bytes");
        *out = (MemberKindInfo){
            Py_T_ULONGLONG,
            (Py_ssize_t)(sizeof(unsigned long long)),
            (Py_ssize_t)(alignof(unsigned long long)),
        };
        return true;
    }

    if (strcmp(kind, "f32") == 0) {
        _Static_assert(sizeof(float) == 4, "float must be 4 bytes");
        *out = (MemberKindInfo){
            Py_T_FLOAT,
            (Py_ssize_t)(sizeof(float)),
            (Py_ssize_t)(alignof(float)),
        };
        return true;
    }

    if (strcmp(kind, "f64") == 0) {
        _Static_assert(sizeof(double) == 8, "double must be 8 bytes");
        *out = (MemberKindInfo){
            Py_T_DOUBLE,
            (Py_ssize_t)(sizeof(double)),
            (Py_ssize_t)(alignof(double)),
        };
        return true;
    }

    if (strcmp(kind, "bool") == 0) {
        _Static_assert(sizeof(char) == 1, "char must be 1 byte");
        *out = (MemberKindInfo){
            Py_T_BOOL,
            (Py_ssize_t)(sizeof(char)),
            (Py_ssize_t)(alignof(char)),
        };
        return true;
    }

    return false;
}

static inline Py_ssize_t
align_up(Py_ssize_t value, Py_ssize_t align)
{
    return (value + align - 1) & ~(align - 1);
}

static void struct_dealloc_pod(PyObject *self);
static void struct_dealloc_nogc(PyObject *self);
static void struct_dealloc_gc(PyObject *self);

static inline bool
is_struct_dealloc(destructor fn)
{
    return fn == struct_dealloc_pod || fn == struct_dealloc_nogc || fn == struct_dealloc_gc;
}

static inline const StructMeta *
get_struct_meta(PyTypeObject *tp)
{
    if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0 || !is_struct_dealloc(tp->tp_dealloc)) {
        return NULL;
    }

    const StructMeta *meta = (const StructMeta *)(((PyHeapTypeObject *)tp)->ht_token);
    return (meta != NULL && meta->magic == STRUCT_META_MAGIC) ? meta : NULL;
}

static void
struct_clear_slots_slow(PyObject *self, PyTypeObject *base)
{
    for (PyTypeObject *cur = base; cur != NULL && cur != &PyBaseObject_Type; cur = cur->tp_base) {
        const PyMemberDef *m = cur->tp_members;
        if (m == NULL) {
            continue;
        }

        for (; m->name != NULL; ++m) {
            if (m->type == Py_T_OBJECT_EX) {
                PyObject **slot = (PyObject **)((char *)self + m->offset);
                Py_CLEAR(*slot);
            }
        }
    }
}

static void
struct_dealloc_slow(PyObject *self)
{
    PyTypeObject *tp = Py_TYPE(self);

    if (is_struct_dealloc(tp->tp_dealloc) && tp->tp_finalize != NULL) {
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
    while (base != NULL && !is_struct_dealloc(base->tp_dealloc)) {
        base = base->tp_base;
    }

    if (base != NULL) {
        const StructMeta *meta = get_struct_meta(base);
        if (meta != NULL) {
            char *pbase = (char *)self;
            const uint16_t *offs = meta->obj_offsets;

            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject **slot = (PyObject **)(pbase + offs[i]);
                Py_CLEAR(*slot);
            }
        } else {
            struct_clear_slots_slow(self, base);
        }
    }

    tp->tp_free(self);
    _Py_DECREF_TYPE(tp);
}

static void
struct_dealloc_pod(PyObject *self)
{
    PyTypeObject *tp = Py_TYPE(self);
    if (__builtin_expect(tp->tp_dealloc == struct_dealloc_pod, 1)) {
        if (__builtin_expect(tp->tp_finalize != NULL, 0)) {
            if (PyObject_CallFinalizerFromDealloc(self) < 0) {
                return;
            }
        }

        PyObject_Free(self);
        _Py_DECREF_TYPE(tp);
        return;
    }

    tp->tp_free(self);
    _Py_DECREF_TYPE(tp);
}

static void
struct_dealloc_nogc(PyObject *self)
{
    PyTypeObject *tp = Py_TYPE(self);
    if (__builtin_expect(tp->tp_dealloc == struct_dealloc_nogc, 1)) {
        if (__builtin_expect(tp->tp_finalize != NULL, 0)) {
            if (PyObject_CallFinalizerFromDealloc(self) < 0) {
                return;
            }
        }

        if (__builtin_expect(tp->tp_weaklistoffset != 0, 0)) {
            PyObject_ClearWeakRefs(self);
        }

        const StructMeta *meta = (const StructMeta *)(((PyHeapTypeObject *)tp)->ht_token);
        if (__builtin_expect(meta != NULL, 1)) {
            char *pbase = (char *)self;
            const uint16_t *offs = meta->obj_offsets;

            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject **slot = (PyObject **)(pbase + offs[i]);
                PyObject *val = *slot;
                if (val != NULL) {
                    *slot = NULL;
                    Py_DECREF(val);
                }
            }
        } else {
            struct_clear_slots_slow(self, tp);
        }

        PyObject_Free(self);
        _Py_DECREF_TYPE(tp);
        return;
    }

    struct_dealloc_slow(self);
}

static void
struct_dealloc_gc(PyObject *self)
{
    PyTypeObject *tp = Py_TYPE(self);
    if (__builtin_expect(tp->tp_dealloc == struct_dealloc_gc, 1)) {
        if (__builtin_expect(tp->tp_finalize != NULL, 0)) {
            if (PyObject_CallFinalizerFromDealloc(self) < 0) {
                return;
            }
        }

        PyObject_GC_UnTrack(self);

        if (__builtin_expect(tp->tp_weaklistoffset != 0, 0)) {
            PyObject_ClearWeakRefs(self);
        }

        const StructMeta *meta = (const StructMeta *)(((PyHeapTypeObject *)tp)->ht_token);
        if (__builtin_expect(meta != NULL, 1)) {
            char *pbase = (char *)self;
            const uint16_t *offs = meta->obj_offsets;

            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject **slot = (PyObject **)(pbase + offs[i]);
                PyObject *val = *slot;
                if (val != NULL) {
                    *slot = NULL;
                    Py_DECREF(val);
                }
            }
        } else {
            struct_clear_slots_slow(self, tp);
        }

        tp->tp_free(self);
        _Py_DECREF_TYPE(tp);
        return;
    }

    struct_dealloc_slow(self);
}

static int
struct_traverse(PyObject *self, visitproc visit, void *arg)
{
    PyTypeObject *tp = Py_TYPE(self);
    Py_VISIT(tp);

    PyTypeObject *base = tp;
    while (base != NULL && base->tp_traverse != struct_traverse) {
        base = base->tp_base;
    }

    if (base != NULL) {
        const StructMeta *meta = get_struct_meta(base);
        if (meta != NULL) {
            char *pbase = (char *)self;
            const uint16_t *offs = meta->obj_offsets;

            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject *val = *(PyObject **)(pbase + offs[i]);
                Py_VISIT(val);
            }

            return 0;
        }
    }

    for (PyTypeObject *cur = base; cur != NULL && cur != &PyBaseObject_Type; cur = cur->tp_base) {
        const PyMemberDef *m = cur->tp_members;
        if (m == NULL) {
            continue;
        }

        for (; m->name != NULL; ++m) {
            if (m->type == Py_T_OBJECT_EX) {
                PyObject *val = *(PyObject **)((char *)self + m->offset);
                Py_VISIT(val);
            }
        }
    }

    return 0;
}

static int
struct_clear(PyObject *self)
{
    PyTypeObject *base = Py_TYPE(self);
    while (base != NULL && base->tp_clear != struct_clear) {
        base = base->tp_base;
    }

    if (base != NULL) {
        const StructMeta *meta = get_struct_meta(base);
        if (meta != NULL) {
            char *pbase = (char *)self;
            const uint16_t *offs = meta->obj_offsets;

            for (uint16_t i = 0, n = meta->n_obj; i < n; ++i) {
                PyObject **slot = (PyObject **)(pbase + offs[i]);
                Py_CLEAR(*slot);
            }

            return 0;
        }

        struct_clear_slots_slow(self, base);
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

    if (b->tp_basicsize > (Py_ssize_t)(sizeof(PyObject))) {
        if ((b->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0) {
            PyErr_Format(PyExc_TypeError, "struct type cannot inherit from non-heap base '%s'", b->tp_name);
            return false;
        }

        if (get_struct_meta(b) == NULL && !is_struct_dealloc(b->tp_dealloc)) {
            for (PyTypeObject *cur = b; cur != NULL && cur != &PyBaseObject_Type; cur = cur->tp_base) {
                if ((cur->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0) {
                    PyErr_Format(PyExc_TypeError, "struct type cannot inherit from non-heap base '%s'", cur->tp_name);
                    return false;
                }

                if (is_struct_dealloc(cur->tp_dealloc)) {
                    break;
                }

                if (cur->tp_basicsize > (Py_ssize_t)(sizeof(PyObject)) && cur->tp_members == NULL) {
                    PyErr_Format(PyExc_TypeError, "struct type cannot inherit from opaque base '%s'", cur->tp_name);
                    return false;
                }
            }
        }
    }

    return true;
}



uintptr_t
struct_dealloc_pod_addr()
{
    return (uintptr_t)struct_dealloc_pod;
}


static PyObject *
py_is_pod_struct_type(PyObject *module, PyObject *arg)
{
    if (!PyType_Check(arg)) {
        Py_RETURN_FALSE;
    }

    PyTypeObject *tp = (PyTypeObject *)arg;
    if (
        (tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0 &&
        tp->tp_dealloc == struct_dealloc_pod &&
        tp->tp_finalize == NULL &&
        tp->tp_del == NULL &&
        tp->tp_weaklistoffset == 0 &&
        !PyType_IS_GC(tp)
    ) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}

RT_METHOD(
    is_pod_struct_type,
    py_is_pod_struct_type,
    METH_O,
    PyDoc_STR("True if cls is a non-GC paal struct type with zero object slots, no weakrefs, and no finalizer.")
);


static PyObject *
py_make_struct_type(PyObject *module, PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        (char *)("name"),
        (char *)("bases"),
        (char *)("metaclass"),
        (char *)("members"),
        (char *)("no_gc"),
        (char *)("weakref"),
        NULL,
    };

    const char *name = NULL;
    PyObject *bases_obj = NULL;
    PyObject *meta_obj = Py_None;
    PyObject *members_obj = NULL;
    int no_gc = 0;
    int weakref = 0;

    if (!PyArg_ParseTupleAndKeywords(
        args,
        kwargs,
        "sOOO|pp:make_struct_type",
        kwlist,
        &name,
        &bases_obj,
        &meta_obj,
        &members_obj,
        &no_gc,
        &weakref
    )) {
        return NULL;
    }

    if (!PyTuple_Check(bases_obj) || PyTuple_GET_SIZE(bases_obj) == 0) {
        PyErr_SetString(PyExc_TypeError, "bases must be a non-empty tuple of types");
        return NULL;
    }

    PyTypeObject *meta = NULL;
    if (meta_obj != Py_None) {
        if (
            !PyType_Check(meta_obj) ||
            !PyType_IsSubtype((PyTypeObject *)meta_obj, &PyType_Type)
        ) {
            PyErr_SetString(PyExc_TypeError, "metaclass must be a subtype of type or None");
            return NULL;
        }

        meta = (PyTypeObject *)meta_obj;
    }

    Py_ssize_t base_size = (Py_ssize_t)(sizeof(PyObject));
    PyTypeObject *solid_base = NULL;
    bool base_has_weakref = false;
    Py_ssize_t n_bases = PyTuple_GET_SIZE(bases_obj);

    for (Py_ssize_t i = 0; i < n_bases; ++i) {
        PyObject *item = PyTuple_GET_ITEM(bases_obj, i);
        if (!PyType_Check(item)) {
            PyErr_SetString(PyExc_TypeError, "bases must contain only types");
            return NULL;
        }

        PyTypeObject *b = (PyTypeObject *)item;
        if (!is_supported_base(b, no_gc != 0)) {
            return NULL;
        }

        if (b->tp_weaklistoffset != 0) {
            base_has_weakref = true;
        }

        if (b->tp_basicsize > (Py_ssize_t)(sizeof(PyObject))) {
            if (solid_base != NULL && !PyType_IsSubtype(b, solid_base) && !PyType_IsSubtype(solid_base, b)) {
                PyErr_SetString(PyExc_TypeError, "multiple bases have incompatible instance layouts");
                return NULL;
            }

            if (solid_base == NULL || b->tp_basicsize > base_size) {
                solid_base = b;
                base_size = b->tp_basicsize;
            }
        }
    }

    PyObject *members_seq = PySequence_Fast(members_obj, "members must be a sequence of (name, kind) pairs");
    if (members_seq == NULL) {
        return NULL;
    }

    Py_ssize_t n_members = PySequence_Fast_GET_SIZE(members_seq);
    PyObject *names_tuple = n_members > 0 ? PyTuple_New(n_members) : NULL;
    if (n_members > 0 && names_tuple == NULL) {
        Py_DECREF(members_seq);
        return NULL;
    }

    AUTO_VEC(MemberDefVec, member_def_vec) defs = {0};
    AUTO_VEC(SsizeVec, ssize_vec) all_obj_offsets = {0};
    if (!member_def_vec_reserve(&defs, (size_t)n_members + 2)) {
        Py_XDECREF(names_tuple);
        Py_DECREF(members_seq);
        return PyErr_NoMemory();
    }

    if (solid_base != NULL) {
        const StructMeta *bmeta = get_struct_meta(solid_base);
        if (bmeta != NULL) {
            if (!ssize_vec_reserve(&all_obj_offsets, bmeta->n_obj + (size_t)n_members)) {
                Py_XDECREF(names_tuple);
                Py_DECREF(members_seq);
                return PyErr_NoMemory();
            }

            for (uint16_t i = 0; i < bmeta->n_obj; ++i) {
                if (!ssize_vec_push(&all_obj_offsets, bmeta->obj_offsets[i])) {
                    Py_XDECREF(names_tuple);
                    Py_DECREF(members_seq);
                    return PyErr_NoMemory();
                }
            }
        } else {
            for (PyTypeObject *cur = solid_base; cur != NULL && cur != &PyBaseObject_Type; cur = cur->tp_base) {
                const PyMemberDef *m = cur->tp_members;
                if (m == NULL) {
                    continue;
                }

                for (; m->name != NULL; ++m) {
                    if (m->type == Py_T_OBJECT_EX) {
                        if (!ssize_vec_push(&all_obj_offsets, m->offset)) {
                            Py_XDECREF(names_tuple);
                            Py_DECREF(members_seq);
                            return PyErr_NoMemory();
                        }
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
            return NULL;
        }

        PyObject *fname_obj = PyTuple_GET_ITEM(pair, 0);
        PyObject *kind_obj = PyTuple_GET_ITEM(pair, 1);
        if (!PyUnicode_CheckExact(fname_obj) || !PyUnicode_CheckExact(kind_obj)) {
            PyErr_SetString(PyExc_TypeError, "member name and kind must be str");
            Py_XDECREF(names_tuple);
            Py_DECREF(members_seq);
            return NULL;
        }

        const char *cname = PyUnicode_AsUTF8(fname_obj);
        const char *ckind = PyUnicode_AsUTF8(kind_obj);
        if (cname == NULL || ckind == NULL) {
            Py_XDECREF(names_tuple);
            Py_DECREF(members_seq);
            return NULL;
        }

        MemberKindInfo info = {0};
        if (!parse_member_kind(ckind, &info)) {
            PyErr_Format(PyExc_ValueError, "unknown struct member kind: %R", kind_obj);
            Py_XDECREF(names_tuple);
            Py_DECREF(members_seq);
            return NULL;
        }

        off = align_up(off, info.align);
        PyTuple_SET_ITEM(names_tuple, i, Py_NewRef(fname_obj));
        if (!member_def_vec_push(&defs, (PyMemberDef){cname, info.py_type, off, 0, NULL})) {
            Py_XDECREF(names_tuple);
            Py_DECREF(members_seq);
            return PyErr_NoMemory();
        }

        if (info.py_type == Py_T_OBJECT_EX) {
            if (!ssize_vec_push(&all_obj_offsets, off)) {
                Py_XDECREF(names_tuple);
                Py_DECREF(members_seq);
                return PyErr_NoMemory();
            }
        }

        off += info.size;
    }

    Py_DECREF(members_seq);

    bool has_weakref = base_has_weakref || (weakref != 0);
    if (weakref && !base_has_weakref) {
        off = align_up(off, (Py_ssize_t)(alignof(PyObject *)));
        if (!member_def_vec_push(&defs, (PyMemberDef){"__weaklistoffset__", Py_T_PYSSIZET, off, Py_READONLY, NULL})) {
            Py_XDECREF(names_tuple);
            return PyErr_NoMemory();
        }

        off += (Py_ssize_t)(sizeof(PyObject *));
    }

    off = align_up(off, (Py_ssize_t)(alignof(void *)));
    if (off > INT_MAX) {
        Py_XDECREF(names_tuple);
        PyErr_SetString(PyExc_OverflowError, "struct basicsize exceeds INT_MAX");
        return NULL;
    }

    if (!member_def_vec_push(&defs, (PyMemberDef){NULL, 0, 0, 0, NULL})) {
        Py_XDECREF(names_tuple);
        return PyErr_NoMemory();
    }

    bool can_fast_meta = all_obj_offsets.len <= UINT16_MAX && off <= UINT16_MAX;
    StructMeta *smeta = NULL;
    PyObject *meta_cap = NULL;

    if (can_fast_meta) {
        size_t n_obj = all_obj_offsets.len;
        size_t alloc_sz = sizeof(StructMeta) + (n_obj > 1 ? (n_obj - 1) * sizeof(uint16_t) : 0);
        smeta = (StructMeta *)(PyMem_RawMalloc(alloc_sz));
        if (smeta == NULL) {
            Py_XDECREF(names_tuple);
            return PyErr_NoMemory();
        }

        smeta->magic = STRUCT_META_MAGIC;
        smeta->n_obj = (uint16_t)n_obj;

        uint8_t mflags = 0;
        if (no_gc) {
            mflags |= META_NO_GC;
            if (n_obj == 0 && !has_weakref) {
                mflags |= META_POD;
            }
        }
        smeta->flags = mflags;
        smeta->_pad = 0;

        if (n_obj == 0) {
            smeta->obj_offsets[0] = 0;
        } else {
            for (size_t i = 0; i < n_obj; ++i) {
                smeta->obj_offsets[i] = (uint16_t)(all_obj_offsets.data[i]);
            }
        }

        meta_cap = PyCapsule_New(smeta, STRUCT_META_CAP_NAME, struct_meta_destroy);
        if (meta_cap == NULL) {
            PyMem_RawFree(smeta);
            Py_XDECREF(names_tuple);
            return NULL;
        }
    }

    bool is_pod = (no_gc != 0) && all_obj_offsets.len == 0 && !has_weakref;
    destructor dealloc_fn = (no_gc == 0)
        ? struct_dealloc_gc
        : (is_pod ? struct_dealloc_pod : struct_dealloc_nogc);

    PyType_Slot slots[8];
    int s = 0;
    slots[s++] = (PyType_Slot){Py_tp_dealloc, (void *)dealloc_fn};
    slots[s++] = (PyType_Slot){Py_tp_free, (void *)(no_gc ? PyObject_Free : PyObject_GC_Del)};

    if (smeta != NULL) {
        slots[s++] = (PyType_Slot){Py_tp_token, smeta};
    }

    if (!no_gc) {
        slots[s++] = (PyType_Slot){Py_tp_traverse, (void *)struct_traverse};
        slots[s++] = (PyType_Slot){Py_tp_clear, (void *)struct_clear};
    }

    if (defs.len > 1) {
        slots[s++] = (PyType_Slot){Py_tp_members, defs.data};
    }

    slots[s++] = (PyType_Slot){0, NULL};

    unsigned int flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_BASETYPE;
    if (!no_gc) {
        flags |= Py_TPFLAGS_HAVE_GC;
    }

    PyType_Spec spec = {
        .name = name,
        .basicsize = (int)off,
        .itemsize = 0,
        .flags = flags,
        .slots = slots,
    };

    PyObject *res = PyType_FromMetaclass(meta, NULL, &spec, bases_obj);
    if (res == NULL) {
        Py_XDECREF(meta_cap);
        Py_XDECREF(names_tuple);
        return NULL;
    }

    if (names_tuple != NULL || meta_cap != NULL) {
        PyHeapTypeObject *ht = (PyHeapTypeObject *)res;
        if (ht->ht_slots != NULL) {
            Py_XDECREF(meta_cap);
            Py_XDECREF(names_tuple);
            Py_DECREF(res);
            PyErr_SetString(PyExc_RuntimeError, "unexpected pre-populated ht_slots on struct type");
            return NULL;
        }

        if (names_tuple != NULL && meta_cap != NULL) {
            PyObject *pair = PyTuple_New(2);
            if (pair == NULL) {
                Py_DECREF(meta_cap);
                Py_DECREF(names_tuple);
                Py_DECREF(res);
                return NULL;
            }

            PyTuple_SET_ITEM(pair, 0, names_tuple);
            PyTuple_SET_ITEM(pair, 1, meta_cap);
            ht->ht_slots = pair;
        } else {
            ht->ht_slots = names_tuple != NULL ? names_tuple : meta_cap;
        }
    }

    if (no_gc && PyType_IS_GC((PyTypeObject *)res)) {
        Py_DECREF(res);
        PyErr_SetString(PyExc_TypeError, "failed to create non-GC struct type");
        return NULL;
    }

    return res;
}

RT_METHOD(
    make_struct_type,
    py_make_struct_type,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("Build a heap struct type with explicit PyMemberDef kinds and optional non-GC allocation.")
);
