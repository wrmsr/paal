// Minimal C struct-type factory (`_rt.make_struct_type`) for non-GC and/or unboxed-member dataclasses.
// All dataclass/annotation/field inspection and layout ordering happens in Python; this unit only validates bases,
// computes aligned C member offsets, builds the heap type via `PyType_FromMetaclass`, and provides dealloc/GC slots.

#include "structs.hh"

#include "internal/pycore_object.h"  // _Py_DECREF_TYPE

#include <climits>
#include <cstddef>
#include <cstring>
#include <vector>


namespace {

static char kPaalStructToken = 0;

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

static void
paal_struct_clear_slots(PyObject *self, PyTypeObject *base)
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
paal_struct_dealloc(PyObject *self)
{
    PyTypeObject *tp = Py_TYPE(self);
    if (tp->tp_dealloc == paal_struct_dealloc && tp->tp_finalize != nullptr) {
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
    while (base != nullptr && base->tp_dealloc != paal_struct_dealloc) {
        base = base->tp_base;
    }
    if (base != nullptr) {
        paal_struct_clear_slots(self, base);
    }
    tp->tp_free(self);
    _Py_DECREF_TYPE(tp);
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
        paal_struct_clear_slots(self, base);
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
        auto *ht = reinterpret_cast<PyHeapTypeObject *>(b);
        if (ht->ht_token != &kPaalStructToken) {
            // Allow pure-slots Python heap bases (only when !no_gc, already checked above) whose own slots are plain
            // Py_T_OBJECT_EX members; reject unknown C heap types with custom struct payloads.
            for (PyTypeObject *cur = b; cur != nullptr && cur != &PyBaseObject_Type; cur = cur->tp_base) {
                if ((cur->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0) {
                    PyErr_Format(PyExc_TypeError, "struct type cannot inherit from non-heap base '%s'", cur->tp_name);
                    return false;
                }
                auto *cur_ht = reinterpret_cast<PyHeapTypeObject *>(cur);
                if (cur_ht->ht_token == &kPaalStructToken) {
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
        nullptr,
    };
    const char *name = nullptr;
    PyObject *bases_obj = nullptr;
    PyObject *meta_obj = Py_None;
    PyObject *members_obj = nullptr;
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
            &weakref)) {
        return nullptr;
    }

    if (!PyTuple_Check(bases_obj) || PyTuple_GET_SIZE(bases_obj) == 0) {
        PyErr_SetString(PyExc_TypeError, "bases must be a non-empty tuple of types");
        return nullptr;
    }

    PyTypeObject *meta = nullptr;
    if (meta_obj != Py_None) {
        if (!PyType_Check(meta_obj) || !PyType_IsSubtype(reinterpret_cast<PyTypeObject *>(meta_obj), &PyType_Type)) {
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
        off += info.size;
    }
    Py_DECREF(members_seq);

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

    PyType_Slot slots[8];
    int s = 0;
    slots[s++] = {Py_tp_dealloc, reinterpret_cast<void *>(paal_struct_dealloc)};
    slots[s++] = {Py_tp_free, reinterpret_cast<void *>(no_gc ? PyObject_Free : PyObject_GC_Del)};
    slots[s++] = {Py_tp_token, &kPaalStructToken};
    if (!no_gc) {
        slots[s++] = {Py_tp_traverse, reinterpret_cast<void *>(paal_struct_traverse)};
        slots[s++] = {Py_tp_clear, reinterpret_cast<void *>(paal_struct_clear)};
    }
    if (defs.size() > 1) {
        slots[s++] = {Py_tp_members, defs.data()};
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
        Py_XDECREF(names_tuple);
        return nullptr;
    }

    if (names_tuple != nullptr) {
        auto *ht = reinterpret_cast<PyHeapTypeObject *>(res);
        if (ht->ht_slots != nullptr) {
            Py_DECREF(names_tuple);
            Py_DECREF(res);
            PyErr_SetString(PyExc_RuntimeError, "unexpected pre-populated ht_slots on struct type");
            return nullptr;
        }
        // Keep the str objects backing PyMemberDef.name alive for the exact lifetime of the PyHeapTypeObject.
        ht->ht_slots = names_tuple;
    }

    if (no_gc && PyType_IS_GC(reinterpret_cast<PyTypeObject *>(res))) {
        Py_DECREF(res);
        PyErr_SetString(PyExc_TypeError, "failed to create non-GC struct type");
        return nullptr;
    }

    return res;
}
