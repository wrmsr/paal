// Compile-time fast-path planners for paal._rt: attribute, method, slot, getset, tuple-field, store, and constructor
// plans. Each inspects CPython's internal type/dict structures, pins a type version tag before and after every lookup,
// and returns the byte offsets / versions / values that generated code guards against.

#include "python.hh"

#include <atomic>
#include <stddef.h>
#include <stdint.h>

#include "helpers.hh"
#include "plans.hh"
#include "registry.hh"
#include "rt.hh"

#include "internal/pycore_dict.h"
#include "internal/pycore_pyatomic_ft_wrappers.h"
#include "internal/pycore_typeobject.h"


namespace rt {


// === Shared internal helpers ===


// Assign a version tag if `tp` has none and return it; 0 when the version space is exhausted.
static inline unsigned int
assign_type_version(PyTypeObject *tp)
{
    if (!PyUnstable_Type_AssignVersionTag(tp)) {
        return 0;
    }
    return FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag);
}


static inline bool
type_version_matches(PyTypeObject *tp, unsigned int version)
{
    return version != 0 && FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag) == version;
}


static inline bool
is_inline_managed_heap(PyTypeObject *tp)
{
    constexpr unsigned long required = Py_TPFLAGS_HEAPTYPE | Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_MANAGED_DICT;
    return (tp->tp_flags & required) == required;
}


// CPython's `slot_tp_getattr_hook` (Objects/typeobject.c, static there) and `object.__dict__["__getattribute__"]`.
// Both are populated once during `_rt` module exec so runtime planners (including lock-free frameless
// `plan_attr_site`) can recognize `__getattr__`-only classes (`tp_getattro == slot_tp_getattr_hook` with
// unmodified `object.__getattribute__`) without executing any Python code or touching private symbols.
static std::atomic<getattrofunc> getattr_hook_fn{nullptr};
static std::atomic<PyObject *> object_getattribute_descr{nullptr};


void
init_plans(void)
{
    if (
        getattr_hook_fn.load(std::memory_order_acquire) != nullptr &&
        object_getattribute_descr.load(std::memory_order_acquire) != nullptr
    ) {
        return;
    }
    PyObject *obj_ga = _PyType_LookupRef(&PyBaseObject_Type, &_Py_ID(__getattribute__));
    if (obj_ga != nullptr) {
        // Immortal `wrapper_descriptor` owned by `object.__dict__` for the lifetime of the interpreter.
        object_getattribute_descr.store(obj_ga, std::memory_order_release);
        Py_DECREF(obj_ga);
    }
    else {
        PyErr_Clear();
    }
    PyObject *ns = PyDict_New();
    if (ns == nullptr) {
        PyErr_Clear();
        return;
    }
    PyObject *dummy = _PyType_LookupRef(&PyBaseObject_Type, &_Py_ID(__repr__));
    if (dummy == nullptr || PyDict_SetItemString(ns, "__getattr__", dummy) < 0) {
        Py_XDECREF(dummy);
        Py_DECREF(ns);
        PyErr_Clear();
        return;
    }
    Py_DECREF(dummy);
    PyObject *probe = PyObject_CallFunction(
        reinterpret_cast<PyObject *>(&PyType_Type), "s(O)O", "_rt_ga_probe", &PyBaseObject_Type, ns);
    Py_DECREF(ns);
    if (probe == nullptr) {
        PyErr_Clear();
        return;
    }
    getattrofunc fn = reinterpret_cast<PyTypeObject *>(probe)->tp_getattro;
    Py_DECREF(probe);
    if (fn != nullptr && fn != PyObject_GenericGetAttr) {
        getattr_hook_fn.store(fn, std::memory_order_release);
    }
}


// True when `tp` performs standard `PyObject_GenericGetAttr` lookup first (either directly, or via
// `slot_tp_getattr_hook` with unmodified `object.__getattribute__` where `__getattr__` runs ONLY after
// `PyObject_GenericGetAttr` raises `AttributeError`). Callers MUST assign and re-verify `tp->tp_version_tag`
// around this check so concurrent `__getattribute__` mutation invalidates any resulting plan.
static inline bool
is_generic_or_getattr_hook(PyTypeObject *tp)
{
    if (tp->tp_getattro == PyObject_GenericGetAttr) {
        return true;
    }
    getattrofunc hook = getattr_hook_fn.load(std::memory_order_acquire);
    PyObject *obj_ga = object_getattribute_descr.load(std::memory_order_acquire);
    if (hook == nullptr || obj_ga == nullptr || tp->tp_getattro != hook || tp->tp_getattr != nullptr) {
        return false;
    }
    PyObject *ga = _PyType_LookupRef(tp, &_Py_ID(__getattribute__));
    if (ga == nullptr) {
        PyErr_Clear();
        return false;
    }
    bool ok = (ga == obj_ga);
    Py_DECREF(ga);
    return ok;
}


static inline Py_ssize_t
inline_value_offset(PyTypeObject *tp, Py_ssize_t index)
{
    return tp->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, values))
        + index * static_cast<Py_ssize_t>(sizeof(PyObject *));
}


static inline Py_ssize_t
inline_valid_offset(PyTypeObject *tp)
{
    return tp->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid));
}


// get_next_dict_keys_version (Objects/dictobject.c, static there): the interpreter's next dict-keys version, or 0 when
// the space is exhausted. Transcribed for the pinned build.
static uint32_t
next_dict_keys_version(PyInterpreterState *interp)
{
    uint32_t v;
    do {
        v = _Py_atomic_load_uint32_relaxed(&interp->dict_state.next_keys_version);
        if (v == 0) {
            return 0;
        }
    } while (!_Py_atomic_compare_exchange_uint32(&interp->dict_state.next_keys_version, &v, v + 1));
    return v;
}


// Index of interned `name` in `type`'s split shared keys, or -1 if absent / keys are not split.
static Py_ssize_t
find_split_key_index(PyTypeObject *type, PyObject *name)
{
    PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
    if (keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
        return -1;
    }
    Py_ssize_t index = -1;
    PyMutex_Lock(&keys->dk_mutex);
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
        if (entries[i].me_key == name) {  // attribute names are interned; a miss just means no plan
            index = i;
            break;
        }
    }
    PyMutex_Unlock(&keys->dk_mutex);
    return index;
}


// Verify `name` is absent from `type`'s split shared keys and return their version (assigning one if needed), or 0 if
// `name` is already present, keys are not split, or the version space is exhausted.
static uint32_t
split_keys_absent_version(PyTypeObject *type, PyObject *name)
{
    PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
    if (keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
        return 0;
    }
    bool present = false;
    uint32_t keys_version = 0;
    PyMutex_Lock(&keys->dk_mutex);
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
        PyObject *key = entries[i].me_key;
        if (key == name || (key != nullptr && PyUnicode_Compare(key, name) == 0)) {
            present = true;
            break;
        }
    }
    if (!present) {
        // _PyDictKeys_GetVersionForCurrentState, under the keys lock so no insertion can slip between the scan and it.
        keys_version = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
        if (keys_version == 0) {
            keys_version = next_dict_keys_version(PyInterpreterState_Get());
            _Py_atomic_store_uint32_relaxed(&keys->dk_version, keys_version);
        }
    }
    PyMutex_Unlock(&keys->dk_mutex);
    PyErr_Clear();  // PyUnicode_Compare cannot fail on two str, but never leak an error from the scan
    return present ? 0 : keys_version;
}


// Byte offset of a plain object slot descriptor on `type`, or -1 if `descr` is not one.
static Py_ssize_t
member_slot_offset(
    PyTypeObject *type,
    PyObject *descr,
    bool writable_only,
    bool allow_t_object,
    bool disallow_audit
) {
    if (Py_TYPE(descr) != &PyMemberDescr_Type) {
        return -1;
    }
    PyMemberDescrObject *member = reinterpret_cast<PyMemberDescrObject *>(descr);
    PyMemberDef *dmem = member->d_member;
    bool type_ok = dmem->type == Py_T_OBJECT_EX || (allow_t_object && dmem->type == _Py_T_OBJECT);
    if (
        !type_ok ||
        (writable_only && (dmem->flags & Py_READONLY)) ||
        (disallow_audit && (dmem->flags & Py_AUDIT_READ)) ||
        (dmem->flags & (_Py_AFTER_ITEMS | Py_RELATIVE_OFFSET)) ||
        dmem->offset <= 0 ||
        !PyType_IsSubtype(type, member->d_common.d_type)
    ) {
        return -1;
    }
    return dmem->offset;
}


// Byte offset and canonical primitive kind ("i8", "u8", "i16", "u16", "i32", "u32", "i64", "u64", "f32", "f64",
// "bool") of a primitive C PyMemberDef descriptor on `type`, or -1 if `descr` is not one.
static Py_ssize_t
primitive_member_info(
    PyTypeObject *type,
    PyObject *descr,
    bool writable_only,
    bool disallow_audit,
    const char **kind_out
) {
    if (Py_TYPE(descr) != &PyMemberDescr_Type) {
        return -1;
    }
    PyMemberDescrObject *member = reinterpret_cast<PyMemberDescrObject *>(descr);
    PyMemberDef *dmem = member->d_member;
    if (
        (writable_only && (dmem->flags & Py_READONLY)) ||
        (disallow_audit && (dmem->flags & Py_AUDIT_READ)) ||
        (dmem->flags & (_Py_AFTER_ITEMS | Py_RELATIVE_OFFSET)) ||
        dmem->offset <= 0 ||
        !PyType_IsSubtype(type, member->d_common.d_type)
    ) {
        return -1;
    }
    const char *kind = nullptr;
    switch (dmem->type) {
        case Py_T_BYTE:
            kind = "i8";
            break;
        case Py_T_UBYTE:
            kind = "u8";
            break;
        case Py_T_SHORT:
            static_assert(sizeof(short) == 2);
            kind = "i16";
            break;
        case Py_T_USHORT:
            static_assert(sizeof(unsigned short) == 2);
            kind = "u16";
            break;
        case Py_T_INT:
            static_assert(sizeof(int) == 4);
            kind = "i32";
            break;
        case Py_T_UINT:
            static_assert(sizeof(unsigned int) == 4);
            kind = "u32";
            break;
        case Py_T_LONG:
            kind = sizeof(long) == 8 ? "i64" : (sizeof(long) == 4 ? "i32" : nullptr);
            break;
        case Py_T_ULONG:
            kind = sizeof(unsigned long) == 8 ? "u64" : (sizeof(unsigned long) == 4 ? "u32" : nullptr);
            break;
        case Py_T_LONGLONG:
            static_assert(sizeof(long long) == 8);
            kind = "i64";
            break;
        case Py_T_ULONGLONG:
            static_assert(sizeof(unsigned long long) == 8);
            kind = "u64";
            break;
        case Py_T_PYSSIZET:
            kind = sizeof(Py_ssize_t) == 8 ? "i64" : (sizeof(Py_ssize_t) == 4 ? "i32" : nullptr);
            break;
        case Py_T_FLOAT:
            static_assert(sizeof(float) == 4);
            kind = "f32";
            break;
        case Py_T_DOUBLE:
            static_assert(sizeof(double) == 8);
            kind = "f64";
            break;
        case Py_T_BOOL:
            static_assert(sizeof(char) == 1);
            kind = "bool";
            break;
        default:
            return -1;
    }
    if (kind == nullptr) {
        return -1;
    }
    *kind_out = kind;
    return dmem->offset;
}


// === Type & code version queries ===


// Whether `type` resolves attributes with the generic machinery (tp_getattro == PyObject_GenericGetAttr) - the
// precondition of every attribute/method cache, exactly as specialize.c tests it.
static PyObject *
py_has_generic_getattr(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a type");
        return nullptr;
    }
    return PyBool_FromLong(reinterpret_cast<PyTypeObject *>(arg)->tp_getattro == PyObject_GenericGetAttr);
}
RT_METHOD(
    has_generic_getattr,
    py_has_generic_getattr,
    METH_O,
    PyDoc_STR("Whether a type's tp_getattro is the generic PyObject_GenericGetAttr.")
);


// A type's version tag, assigned if it had none (docs/45: a planned guard's target); 0 when the version space is
// exhausted.
static PyObject *
py_type_version(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "type_version expects a type");
        return nullptr;
    }
    return PyLong_FromUnsignedLong(assign_type_version(reinterpret_cast<PyTypeObject *>(arg)));
}
RT_METHOD(
    type_version,
    py_type_version,
    METH_O,
    PyDoc_STR("A type's version tag, assigned if it had none; 0 when none can be.")
);


// Whether a heap type's split inline shared keys have reached CPython's SHARED_KEYS_MAX_SIZE ceiling (instances with
// more attributes materialize a managed __dict__ with valid == 0).
static PyObject *
py_type_keys_overflowed(PyObject *module, PyObject *arg)
{
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "type_keys_overflowed expects a type");
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(arg);
    if (!is_inline_managed_heap(type)) {
        Py_RETURN_FALSE;
    }
    PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
    if (keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
        Py_RETURN_FALSE;
    }
    Py_ssize_t usable = FT_ATOMIC_LOAD_SSIZE_ACQUIRE(keys->dk_usable);
    Py_ssize_t nentries = FT_ATOMIC_LOAD_SSIZE_ACQUIRE(keys->dk_nentries);
    return PyBool_FromLong(usable == 0 && nentries >= 20);
}
RT_METHOD(
    type_keys_overflowed,
    py_type_keys_overflowed,
    METH_O,
    PyDoc_STR("Whether a heap type's inline split keys have hit SHARED_KEYS_MAX_SIZE.")
);


// Ordered tuple of interned attribute names currently in a heap type's split inline shared keys, or None when the type
// has no inline shared keys (not inline-managed, uninitialized, or empty).
static PyObject *
py_type_inline_keys(PyObject *module, PyObject *arg)
{
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "type_inline_keys expects a type");
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(arg);
    if (!is_inline_managed_heap(type)) {
        Py_RETURN_NONE;
    }
    PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
    if (keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
        Py_RETURN_NONE;
    }
    constexpr Py_ssize_t kMaxInline = 64;
    PyObject *buf[kMaxInline];
    Py_ssize_t count = 0;
    bool ok = true;
    PyMutex_Lock(&keys->dk_mutex);
    Py_ssize_t nentries = keys->dk_nentries;
    if (nentries > 0 && nentries <= kMaxInline) {
        PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
        for (Py_ssize_t i = 0; i < nentries; i++) {
            PyObject *k = entries[i].me_key;
            if (k == nullptr || !PyUnicode_CheckExact(k)) {
                ok = false;
                break;
            }
            buf[count++] = Py_NewRef(k);
        }
    }
    else {
        ok = false;
    }
    PyMutex_Unlock(&keys->dk_mutex);
    if (!ok || count == 0) {
        for (Py_ssize_t i = 0; i < count; i++) {
            Py_DECREF(buf[i]);
        }
        Py_RETURN_NONE;
    }
    PyObject *tup = PyTuple_New(count);
    if (tup == nullptr) {
        for (Py_ssize_t i = 0; i < count; i++) {
            Py_DECREF(buf[i]);
        }
        return nullptr;
    }
    for (Py_ssize_t i = 0; i < count; i++) {
        PyTuple_SET_ITEM(tup, i, buf[i]);
    }
    return tup;
}
RT_METHOD(
    type_inline_keys,
    py_type_inline_keys,
    METH_O,
    PyDoc_STR("Ordered tuple of attribute names in a heap type's inline split shared keys, or None.")
);


// The version a spliced body's guard compares a function's with (docs/74): the one MAKE_FUNCTION gives every function
// made from this code object, and that any change to the function - its code, its defaults, its closure, its
// vectorcall - clears for good. 0 when the code has none.
static PyObject *
py_code_version(PyObject *module, PyObject *arg)
{
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "code_version expects a code object");
        return nullptr;
    }
    uint32_t version = reinterpret_cast<PyCodeObject *>(arg)->co_version;
    return PyLong_FromUnsignedLong(version >= 2 ? version : 0);  // (pycore_function.h: FUNC_VERSION_FIRST_VALID)
}
RT_METHOD(
    code_version,
    py_code_version,
    METH_O,
    PyDoc_STR("The function version MAKE_FUNCTION gives functions of this code object, or 0.")
);


// === Attribute read planners ===


// Plan an attribute inline cache for `type.name` read off instances (docs/39, 52): CPython's LOAD_ATTR_INSTANCE_VALUE.
// Returns (version, value_offset, valid_offset) or (version, value_offset, valid_offset, cls_attr, dversion, fallback),
// or None when the shape does not qualify.
static PyObject *
py_plan_instance_attr(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_instance_attr", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (
        !PyUnicode_CheckExact(name) ||
        !is_inline_managed_heap(type)
    ) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0 || !is_generic_or_getattr_hook(type)) {
        Py_RETURN_NONE;
    }
    PyObject *cls_attr = _PyType_LookupRef(type, name);
    if (cls_attr != nullptr) {
        // CPython's classify_descriptor (specialize.c): a data descriptor wins over an instance value. Anything else
        // (method, class default) is shadowed by a populated instance slot; a plain class default rides along as the
        // empty-slot fallback (docs/52), carrying its own type's version if mutable.
        PyTypeObject *dt = Py_TYPE(cls_attr);
        if (
            dt->tp_descr_set != nullptr ||
            (!(dt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) && !PyUnstable_Type_AssignVersionTag(dt))
        ) {
            Py_DECREF(cls_attr);
            Py_RETURN_NONE;
        }
    }
    if (PyErr_Occurred()) {
        Py_XDECREF(cls_attr);
        return nullptr;
    }
    if (!type_version_matches(type, version)) {
        Py_XDECREF(cls_attr);
        Py_RETURN_NONE;
    }
    Py_ssize_t index = find_split_key_index(type, name);
    if (index < 0) {
        Py_XDECREF(cls_attr);
        Py_RETURN_NONE;
    }
    Py_ssize_t value_offset = inline_value_offset(type, index);
    Py_ssize_t valid_offset = inline_valid_offset(type);
    if (cls_attr != nullptr) {
        PyTypeObject *dt = Py_TYPE(cls_attr);
        unsigned int dversion = (dt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE)
            ? 0
            : FT_ATOMIC_LOAD_UINT_RELAXED(dt->tp_version_tag);
        if (!(dt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) && dversion == 0) {
            Py_DECREF(cls_attr);
            Py_RETURN_NONE;
        }
        int fallback = dt->tp_descr_get == nullptr;
        return Py_BuildValue(
            "(InnNIi)",
            version,
            value_offset,
            valid_offset,
            cls_attr,
            dversion,
            fallback
        );
    }
    return Py_BuildValue("(Inn)", version, value_offset, valid_offset);
}
RT_METHOD(
    plan_instance_attr,
    py_plan_instance_attr,
    METH_VARARGS,
    PyDoc_STR("Plan an instance-value attribute cache: (version, value_offset, valid_offset, ...) or None.")
);


// Plan a LOAD_ATTR (plain form) on a class receiver (docs/52): CPython's LOAD_ATTR_CLASS / _WITH_METACLASS_CHECK.
// Returns (version, meta_version or 0, value, value_type_version or 0) or None.
static PyObject *
py_plan_class_attr(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *cls_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_class_attr", &PyType_Type, &cls_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *cls = reinterpret_cast<PyTypeObject *>(cls_obj);
    PyTypeObject *meta = Py_TYPE(cls);
    if (!PyUnicode_CheckExact(name) || meta->tp_getattro != PyType_Type.tp_getattro) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(cls);
    unsigned int meta_version = assign_type_version(meta);
    if (version == 0 || meta_version == 0) {
        Py_RETURN_NONE;
    }
    PyObject *metadescr = _PyType_LookupRef(meta, name);
    if (metadescr != nullptr) {
        PyTypeObject *mt = Py_TYPE(metadescr);
        bool harmless = (mt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) != 0 && mt->tp_descr_set == nullptr;
        Py_DECREF(metadescr);
        if (!harmless) {
            Py_RETURN_NONE;
        }
    }
    else if (PyErr_Occurred()) {
        return nullptr;
    }
    PyObject *value = _PyType_LookupRef(cls, name);
    if (value == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    PyTypeObject *vt = Py_TYPE(value);
    bool plain = vt->tp_descr_get == nullptr && vt->tp_descr_set == nullptr;
    bool function = vt == &PyFunction_Type;
    if (
        !(plain || function) ||
        !type_version_matches(cls, version) ||
        !type_version_matches(meta, meta_version)
    ) {
        Py_DECREF(value);
        Py_RETURN_NONE;
    }
    unsigned int vversion = 0;
    if (!(vt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE)) {
        vversion = assign_type_version(vt);
        if (vversion == 0) {
            Py_DECREF(value);
            Py_RETURN_NONE;
        }
    }
    if (meta->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) {
        meta_version = 0;  // `type` itself: nothing to re-check
    }
    return Py_BuildValue("(IINI)", version, meta_version, value, vversion);
}
RT_METHOD(
    plan_class_attr,
    py_plan_class_attr,
    METH_VARARGS,
    PyDoc_STR("Plan a class receiver's attribute read: (version, meta_version, value, value_type_version) or None.")
);


// Plan a LOAD_ATTR (plain form) of a class attribute read through an instance (docs/52): CPython's
// LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES. Returns (type_version, keys_version, valid_offset, value[, value_version]) or None.
static PyObject *
py_plan_class_value(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    int allow_mutable = 0;
    if (!PyArg_ParseTuple(
        args,
        "O!U|p:plan_class_value",
        &PyType_Type,
        &type_obj,
        &name,
        &allow_mutable
    )) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    bool no_dict = (
        (type->tp_flags & Py_TPFLAGS_MANAGED_DICT) == 0 &&
        type->tp_dictoffset == 0
    );
    if (
        !PyUnicode_CheckExact(name) ||
        (!no_dict && !is_inline_managed_heap(type))
    ) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0 || !is_generic_or_getattr_hook(type)) {
        Py_RETURN_NONE;
    }
    PyObject *value = _PyType_LookupRef(type, name);
    if (value == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    PyTypeObject *vt = Py_TYPE(value);
    unsigned int value_version = 0;
    bool imm = (vt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) != 0;
    if (
        vt->tp_descr_get != nullptr ||
        vt->tp_descr_set != nullptr ||
        (!imm && !allow_mutable) ||
        !type_version_matches(type, version)
    ) {
        Py_DECREF(value);
        Py_RETURN_NONE;
    }
    if (!imm) {
        value_version = assign_type_version(vt);
        if (
            vt->tp_descr_get != nullptr ||
            vt->tp_descr_set != nullptr ||
            !type_version_matches(vt, value_version)
        ) {
            Py_DECREF(value);
            Py_RETURN_NONE;
        }
    }
    uint32_t keys_version = 0;
    Py_ssize_t valid_offset = 0;
    if (!no_dict) {
        keys_version = split_keys_absent_version(type, name);
        if (keys_version == 0) {
            Py_DECREF(value);
            Py_RETURN_NONE;
        }
        valid_offset = inline_valid_offset(type);
    }
    if (allow_mutable) {
        return Py_BuildValue(
            "(IInNI)",
            version,
            keys_version,
            valid_offset,
            value,
            value_version
        );
    }
    return Py_BuildValue("(IInN)", version, keys_version, valid_offset, value);
}
RT_METHOD(
    plan_class_value,
    py_plan_class_value,
    METH_VARARGS,
    PyDoc_STR("Plan a class attribute read through an instance: (type_version, keys_version, valid_offset, value[, v]) or None.")
);


// Plan a method inline cache for `type.name` called on instances of an ordinary (managed-dict) class (docs/39):
// CPython's LOAD_ATTR_METHOD_WITH_VALUES. Returns (func, type_version, keys_version, valid_offset[, is_classmethod]) or None.
static PyObject *
py_plan_instance_method(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    int allow_classmethod = 0;
    if (!PyArg_ParseTuple(
        args,
        "O!U|p:plan_instance_method",
        &PyType_Type,
        &type_obj,
        &name,
        &allow_classmethod
    )) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (
        !PyUnicode_CheckExact(name) ||
        !is_inline_managed_heap(type)
    ) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0 || !is_generic_or_getattr_hook(type)) {
        Py_RETURN_NONE;
    }
    PyObject *func = _PyType_LookupRef(type, name);
    if (func == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    bool is_classmethod = false;
    if (allow_classmethod && Py_IS_TYPE(func, &PyClassMethod_Type)) {
        PyObject *inner = PyObject_GetAttrString(func, "__func__");
        Py_DECREF(func);
        if (inner == nullptr) {
            PyErr_Clear();
            Py_RETURN_NONE;
        }
        func = inner;
        is_classmethod = true;
    }
    if (
        (
            !PyFunction_Check(func) &&
            !Py_IS_TYPE(func, &PyMethodDescr_Type) &&
            !(is_classmethod && PyCFunction_Check(func))
        ) ||
        !type_version_matches(type, version)
    ) {
        Py_DECREF(func);
        Py_RETURN_NONE;
    }
    uint32_t keys_version = split_keys_absent_version(type, name);
    if (keys_version == 0) {
        Py_DECREF(func);
        Py_RETURN_NONE;
    }
    Py_ssize_t valid_offset = inline_valid_offset(type);
    if (allow_classmethod) {
        return Py_BuildValue(
            "(NIInO)",
            func,
            version,
            keys_version,
            valid_offset,
            is_classmethod ? Py_True : Py_False
        );
    }
    return Py_BuildValue("(NIIn)", func, version, keys_version, valid_offset);
}
RT_METHOD(
    plan_instance_method,
    py_plan_instance_method,
    METH_VARARGS,
    PyDoc_STR("Plan an ordinary-class method cache: (func, type_version, keys_version, valid_offset[, is_cm]) or None.")
);


// Plan a __slots__ attribute read for `type.name` (docs/42): CPython's LOAD_ATTR_SLOT. Returns (version, offset) or None.
static PyObject *
py_plan_slot_attr(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_slot_attr", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name)) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0 || !is_generic_or_getattr_hook(type)) {
        Py_RETURN_NONE;
    }
    PyObject *descr = _PyType_LookupRef(type, name);
    if (descr == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    Py_ssize_t offset = member_slot_offset(
        type,
        descr,
        /*writable_only=*/false,
        /*allow_t_object=*/true,
        /*disallow_audit=*/true
    );
    Py_DECREF(descr);
    if (offset < 0 || !type_version_matches(type, version)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(In)", version, offset);
}
RT_METHOD(
    plan_slot_attr,
    py_plan_slot_attr,
    METH_VARARGS,
    PyDoc_STR("Plan a LOAD_ATTR_SLOT cache for type.name: (version, offset) or None.")
);


// Plan a primitive C PyMemberDef read for `type.name`: returns (version, offset, kind) or None.
static PyObject *
py_plan_member_attr(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_member_attr", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name)) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0 || !is_generic_or_getattr_hook(type)) {
        Py_RETURN_NONE;
    }
    PyObject *descr = _PyType_LookupRef(type, name);
    if (descr == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    const char *kind = nullptr;
    Py_ssize_t offset = primitive_member_info(
        type,
        descr,
        /*writable_only=*/false,
        /*disallow_audit=*/true,
        &kind
    );
    Py_DECREF(descr);
    if (offset < 0 || kind == nullptr || !type_version_matches(type, version)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(Ins)", version, offset, kind);
}
RT_METHOD(
    plan_member_attr,
    py_plan_member_attr,
    METH_VARARGS,
    PyDoc_STR("Plan a primitive C PyMemberDef read for type.name: (version, offset, kind) or None.")
);


// Plan a C getset_descriptor read for `type.name`: returns (version, getter_addr, closure_addr) or None.
static PyObject *
py_plan_getset_attr(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_getset_attr", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) || type->tp_getattro != PyObject_GenericGetAttr) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0) {
        Py_RETURN_NONE;
    }
    PyObject *descr = _PyType_LookupRef(type, name);
    if (descr == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    uintptr_t getter_addr = 0;
    uintptr_t closure_addr = 0;
    if (Py_TYPE(descr) == &PyGetSetDescr_Type) {
        PyGetSetDescrObject *gs = reinterpret_cast<PyGetSetDescrObject *>(descr);
        if (
            gs->d_getset != nullptr &&
            gs->d_getset->get != nullptr &&
            PyType_IsSubtype(type, gs->d_common.d_type)
        ) {
            getter_addr = reinterpret_cast<uintptr_t>(gs->d_getset->get);
            closure_addr = reinterpret_cast<uintptr_t>(gs->d_getset->closure);
        }
    }
    Py_DECREF(descr);
    if (getter_addr == 0 || !type_version_matches(type, version)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue(
        "(IKK)", version,
        static_cast<unsigned long long>(getter_addr),
        static_cast<unsigned long long>(closure_addr)
    );
}
RT_METHOD(
    plan_getset_attr,
    py_plan_getset_attr,
    METH_VARARGS,
    PyDoc_STR("Plan a C getset_descriptor read for type.name: (version, getter_addr, closure_addr) or None.")
);


// A NamedTuple field read (docs/45): type.name resolving to collections' _tuplegetter on a strict tuple subclass with
// the generic getattr. Returns (version, index) or None.
static PyObject *
py_plan_tuple_field(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_tuple_field", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) || type == &PyTuple_Type || !PyType_IsSubtype(type, &PyTuple_Type) ||
            type->tp_getattro != PyObject_GenericGetAttr) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0) {
        Py_RETURN_NONE;
    }
    PyObject *collections = PyImport_ImportModule("_collections");
    if (collections == nullptr) {
        return nullptr;
    }
    PyObject *getter_type = PyObject_GetAttrString(collections, "_tuplegetter");
    Py_DECREF(collections);
    if (getter_type == nullptr) {
        return nullptr;
    }
    PyObject *descr = _PyType_LookupRef(type, name);
    Py_ssize_t index = -1;
    if (descr != nullptr && reinterpret_cast<PyObject *>(Py_TYPE(descr)) == getter_type) {
        PyObject *red = PyObject_CallMethod(descr, "__reduce__", nullptr);  // (type(self), (index, doc))
        if (red == nullptr) {
            Py_DECREF(descr);
            Py_DECREF(getter_type);
            return nullptr;
        }
        if (
            PyTuple_Check(red) &&
            PyTuple_GET_SIZE(red) == 2 &&
            PyTuple_Check(PyTuple_GET_ITEM(red, 1)) &&
            PyTuple_GET_SIZE(PyTuple_GET_ITEM(red, 1)) >= 1 &&
            PyLong_CheckExact(PyTuple_GET_ITEM(PyTuple_GET_ITEM(red, 1), 0))
        ) {
            index = PyLong_AsSsize_t(PyTuple_GET_ITEM(PyTuple_GET_ITEM(red, 1), 0));
        }
        Py_DECREF(red);
    }
    Py_XDECREF(descr);
    Py_DECREF(getter_type);
    if (PyErr_Occurred()) {
        return nullptr;
    }
    if (index < 0 || !type_version_matches(type, version)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(In)", version, index);
}
RT_METHOD(
    plan_tuple_field,
    py_plan_tuple_field,
    METH_VARARGS,
    PyDoc_STR("Plan a NamedTuple field read for type.name: (version, index) or None.")
);


// The getter of `__dict__` every class with a dict of its instances has (typeobject.c's subtype_dict, static there).
static std::atomic<getter> instance_dict_getter{nullptr};

static int
find_instance_dict_getter(void)
{
    if (instance_dict_getter.load(std::memory_order_acquire) != nullptr) {
        return 0;
    }
    PyObject *probe = PyObject_CallFunction(
        reinterpret_cast<PyObject *>(&PyType_Type), "s(O){}", "_rt_dict_probe", &PyBaseObject_Type);
    if (probe == nullptr) {
        return -1;
    }
    PyObject *descr = _PyType_LookupRef(reinterpret_cast<PyTypeObject *>(probe), &_Py_ID(__dict__));
    if (descr != nullptr && Py_TYPE(descr) == &PyGetSetDescr_Type) {
        instance_dict_getter.store(
            reinterpret_cast<PyGetSetDescrObject *>(descr)->d_getset->get, std::memory_order_release);
    }
    Py_XDECREF(descr);
    Py_DECREF(probe);
    return PyErr_Occurred() ? -1 : 0;
}


// `obj.__dict__[name]` for instances of `type` (docs/87): returns (version, value_offset, valid_offset) or None.
static PyObject *
py_plan_own_value(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_own_value", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    if (find_instance_dict_getter() < 0) {
        return nullptr;
    }
    getter dict_getter = instance_dict_getter.load(std::memory_order_acquire);
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (
        !PyUnicode_CheckExact(name) ||
        dict_getter == nullptr ||
        !is_inline_managed_heap(type)
    ) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0 || !is_generic_or_getattr_hook(type)) {
        Py_RETURN_NONE;
    }
    PyObject *descr = _PyType_LookupRef(type, &_Py_ID(__dict__));
    if (descr == nullptr && PyErr_Occurred()) {
        return nullptr;
    }
    bool own_dict = descr != nullptr && Py_TYPE(descr) == &PyGetSetDescr_Type &&
        reinterpret_cast<PyGetSetDescrObject *>(descr)->d_getset->get == dict_getter;
    Py_XDECREF(descr);
    if (!own_dict) {
        Py_RETURN_NONE;
    }
    Py_ssize_t index = find_split_key_index(type, name);
    if (index < 0 || !type_version_matches(type, version)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(Inn)", version, inline_value_offset(type, index), inline_valid_offset(type));
}
RT_METHOD(
    plan_own_value,
    py_plan_own_value,
    METH_VARARGS,
    PyDoc_STR("Plan `obj.__dict__[name]` for instances of a type: (version, value_offset, valid_offset) or None.")
);


// === Attribute store & constructor planners ===


// Shared planner body for STORE_ATTR (`via_object_setattr=false`) and dataclass field stores (`via_object_setattr` may
// be true, allowing `_Py_T_OBJECT` slots without `Py_AUDIT_READ`).
static PyObject *
plan_attr_store_impl(
    PyTypeObject *type,
    PyObject *name,
    bool via_object_setattr,
    bool allow_t_object,
    bool disallow_audit
) {
    if (
        !PyUnicode_CheckExact(name) ||
        !(type->tp_flags & Py_TPFLAGS_HEAPTYPE) ||
        (via_object_setattr ? !object_setattr_plain(type) : type->tp_setattro != PyObject_GenericSetAttr)
    ) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0) {
        Py_RETURN_NONE;
    }
    PyObject *descr = _PyType_LookupRef(type, name);
    if (descr == nullptr && PyErr_Occurred()) {
        return nullptr;
    }
    const char *kind = nullptr;
    Py_ssize_t offset = -1;
    if (descr != nullptr && Py_TYPE(descr) == &PyMemberDescr_Type) {
        offset = member_slot_offset(
            type,
            descr,
            /*writable_only=*/true,
            allow_t_object,
            disallow_audit
        );
        if (offset >= 0) {
            kind = "slot";
        }
    }
    else if ((descr == nullptr || Py_TYPE(descr)->tp_descr_set == nullptr) && is_inline_managed_heap(type)) {
        Py_ssize_t index = find_split_key_index(type, name);
        if (index >= 0) {
            kind = "values";
            offset = inline_value_offset(type, index);
        }
    }
    Py_XDECREF(descr);
    if (kind == nullptr || !type_version_matches(type, version)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(sIn)", kind, version, offset);
}


// Plan a STORE_ATTR for `type.name` (docs/43, 54): ("values", version, offset) or ("slot", version, offset) or None.
static PyObject *
py_plan_store_attr(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_store_attr", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    return plan_attr_store_impl(
        reinterpret_cast<PyTypeObject *>(type_obj), name,
        /*via_object_setattr=*/false, /*allow_t_object=*/false, /*disallow_audit=*/false);
}
RT_METHOD(
    plan_store_attr,
    py_plan_store_attr,
    METH_VARARGS,
    PyDoc_STR("Plan a STORE_ATTR cache for type.name: (kind, version, offset) or None.")
);


// Plan a dataclass field's store into a fresh instance (docs/45): ("slot"|"values", version, offset) or None.
static PyObject *
py_plan_field_store(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    int via_object_setattr;
    if (!PyArg_ParseTuple(
        args,
        "O!Up:plan_field_store",
        &PyType_Type,
        &type_obj,
        &name,
        &via_object_setattr
    )) {
        return nullptr;
    }
    return plan_attr_store_impl(
        reinterpret_cast<PyTypeObject *>(type_obj), name,
        /*via_object_setattr=*/via_object_setattr != 0, /*allow_t_object=*/true, /*disallow_audit=*/true);
}
RT_METHOD(
    plan_field_store,
    py_plan_field_store,
    METH_VARARGS,
    PyDoc_STR("Plan a dataclass field's store into a fresh instance: (kind, version, offset) or None.")
);


// Plan a primitive C PyMemberDef write for `type.name`: returns (version, offset, kind) or None.
static PyObject *
py_plan_member_store(PyObject *module, PyObject *args)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    int via_object_setattr;
    if (!PyArg_ParseTuple(
        args,
        "O!Up:plan_member_store",
        &PyType_Type,
        &type_obj,
        &name,
        &via_object_setattr
    )) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (
        !PyUnicode_CheckExact(name) ||
        (via_object_setattr ? !object_setattr_plain(type) : type->tp_setattro != PyObject_GenericSetAttr)
    ) {
        Py_RETURN_NONE;
    }
    unsigned int version = assign_type_version(type);
    if (version == 0) {
        Py_RETURN_NONE;
    }
    PyObject *descr = _PyType_LookupRef(type, name);
    if (descr == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    const char *kind = nullptr;
    Py_ssize_t offset = primitive_member_info(
        type,
        descr,
        /*writable_only=*/true,
        /*disallow_audit=*/false,
        &kind
    );
    Py_DECREF(descr);
    if (offset < 0 || kind == nullptr || !type_version_matches(type, version)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(Ins)", version, offset, kind);
}
RT_METHOD(
    plan_member_store,
    py_plan_member_store,
    METH_VARARGS,
    PyDoc_STR("Plan a primitive C PyMemberDef write for type.name: (version, offset, kind) or None.")
);


// Can a class be constructed by a constructor splice (docs/54)? Generic allocator, object.__new__, heap type, not
// abstract, no finalizer.
static PyObject *
py_plan_ctor_alloc(PyObject *module, PyObject *arg)
{
    if (!PyType_Check(arg)) {
        Py_RETURN_FALSE;
    }
    PyTypeObject *tp = reinterpret_cast<PyTypeObject *>(arg);
    if (
        (Py_TYPE(tp) != &PyType_Type && Py_TYPE(tp)->tp_call != PyType_Type.tp_call) ||
        tp->tp_new != PyBaseObject_Type.tp_new ||
        tp->tp_alloc != PyType_GenericAlloc ||
        (tp->tp_flags & (Py_TPFLAGS_HEAPTYPE | Py_TPFLAGS_IS_ABSTRACT)) != Py_TPFLAGS_HEAPTYPE ||
        tp->tp_finalize != nullptr ||
        tp->tp_del != nullptr
    ) {
        Py_RETURN_FALSE;
    }
    Py_RETURN_TRUE;
}
RT_METHOD(
    plan_ctor_alloc,
    py_plan_ctor_alloc,
    METH_O,
    PyDoc_STR("Can a constructor splice allocate this class (docs/54)?")
);


static PyObject *
py_plan_list_subclass_alloc(PyObject *module, PyObject *arg)
{
    if (!PyType_Check(arg)) {
        Py_RETURN_FALSE;
    }
    PyTypeObject *tp = reinterpret_cast<PyTypeObject *>(arg);
    if (
        (Py_TYPE(tp) != &PyType_Type && Py_TYPE(tp)->tp_call != PyType_Type.tp_call) ||
        tp == &PyList_Type ||
        !PyType_IsSubtype(tp, &PyList_Type) ||
        tp->tp_new != PyList_Type.tp_new ||
        tp->tp_init != PyList_Type.tp_init ||
        tp->tp_alloc != PyType_GenericAlloc ||
        tp->tp_itemsize != 0 ||
        (tp->tp_flags & (Py_TPFLAGS_HEAPTYPE | Py_TPFLAGS_IS_ABSTRACT)) != Py_TPFLAGS_HEAPTYPE ||
        tp->tp_finalize != nullptr ||
        tp->tp_del != nullptr
    ) {
        Py_RETURN_FALSE;
    }
    Py_RETURN_TRUE;
}
RT_METHOD(
    plan_list_subclass_alloc,
    py_plan_list_subclass_alloc,
    METH_O,
    PyDoc_STR("Can a 0-arg list subclass constructor allocate via AllocInstance?")
);


// True when `descr` is a non-descriptor class attribute whose type is immutable and whose lifetime is
// immortal or deferred-RC (safe to read from a write-once per-site cache guarded by `tp_version_tag`).
static inline bool
can_cache_class_val(PyObject *descr, bool &is_immortal)
{
    if (descr == nullptr) {
        return false;
    }
    PyTypeObject *vt = Py_TYPE(descr);
    if (
        vt->tp_descr_get != nullptr ||
        vt->tp_descr_set != nullptr ||
        (vt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) == 0
    ) {
        return false;
    }
    is_immortal = _Py_IsImmortal(descr);
    return is_immortal || _PyObject_HasDeferredRefcount(descr);
}


// Populate a per-site lock-free cache entry for LOAD_ATTR / 3-arg getattr / object.__getattribute__:
//   ATTR_SLOT   : __slots__ member at fixed offset
//   ATTR_INLINE : inline PyDictValues slot (+ optional immortal/deferred class default in out_w1/out_w2)
//   ATTR_CLASS  : immortal/deferred non-descriptor class attribute (no_dict or unshadowed inline-managed-heap)
//   ATTR_ABSENT : proven-absent attribute on strict PyObject_GenericGetAttr types (no_dict, inline_heap, or lazy dict)
//   ATTR_DICT   : overflowed managed-dict attribute (not in tp's split keys, no data descriptor)
uint64_t
plan_attr_site_ex(
    PyTypeObject *tp,
    PyObject *name,
    unsigned flags,
    uint64_t *out_w1,
    uint64_t *out_w2
) {
    *out_w1 = 0;
    *out_w2 = 0;
    if (!PyUnicode_CheckExact(name)) {
        return 0;
    }
    if ((flags & PLAN_ATTR_REQUIRE_IMMORTAL_NAME) != 0 && !_Py_IsImmortal(name)) {
        return 0;
    }
    unsigned int ver = assign_type_version(tp);
    if (ver == 0) {
        return 0;
    }
    bool direct_generic = (flags & PLAN_ATTR_DIRECT_GENERIC) != 0;
    if (!direct_generic && !is_generic_or_getattr_hook(tp)) {
        return 0;
    }
    PyObject *descr = _PyType_LookupRef(tp, name);
    if (PyErr_Occurred()) {
        PyErr_Clear();
        Py_XDECREF(descr);
        return 0;
    }
    if (descr != nullptr) {
        Py_ssize_t slot_off = member_slot_offset(
            tp,
            descr,
            /*writable_only=*/false,
            /*allow_t_object=*/false,
            /*disallow_audit=*/true
        );
        if (slot_off > 0 && slot_off <= 0xffff && type_version_matches(tp, ver)) {
            Py_DECREF(descr);
            return (static_cast<uint64_t>(ver) << 32) | (static_cast<uint64_t>(slot_off) << 16) | ATTR_SLOT;
        }
    }
    bool inline_heap = is_inline_managed_heap(tp);
    bool no_data_descr = (descr == nullptr || Py_TYPE(descr)->tp_descr_set == nullptr);
    bool is_imm = false;
    bool cacheable_class = can_cache_class_val(descr, is_imm);
    if (inline_heap && no_data_descr) {
        Py_ssize_t index = find_split_key_index(tp, name);
        if (index >= 0) {
            Py_ssize_t val_off = inline_value_offset(tp, index);
            Py_ssize_t valid_off = inline_valid_offset(tp);
            if (
                val_off >= 0 &&
                val_off <= 0xffff &&
                valid_off >= 0 &&
                valid_off <= 0xfff &&
                type_version_matches(tp, ver)
            ) {
                if (cacheable_class) {
                    *out_w1 = reinterpret_cast<uint64_t>(descr);
                    *out_w2 = is_imm ? 1 : 0;
                }
                Py_XDECREF(descr);
                return (static_cast<uint64_t>(ver) << 32) |
                    (static_cast<uint64_t>(val_off) << 16) |
                    (static_cast<uint64_t>(valid_off) << 4) |
                    ATTR_INLINE;
            }
        }
    }
    bool no_dict = (
        (tp->tp_flags & Py_TPFLAGS_MANAGED_DICT) == 0 &&
        tp->tp_dictoffset == 0
    );
    if (cacheable_class) {
        if (no_dict) {
            if (type_version_matches(tp, ver)) {
                *out_w1 = reinterpret_cast<uint64_t>(descr);
                *out_w2 = 0;
                Py_DECREF(descr);
                return (static_cast<uint64_t>(ver) << 32) |
                    (is_imm ? ATTR_CLASS_IMMORTAL_BIT : 0) |
                    ATTR_CLASS;
            }
        } else if (inline_heap) {
            uint32_t kver = split_keys_absent_version(tp, name);
            Py_ssize_t valid_off = inline_valid_offset(tp);
            if (
                kver != 0 &&
                valid_off > 0 &&
                valid_off <= 0xfff &&
                type_version_matches(tp, ver)
            ) {
                *out_w1 = reinterpret_cast<uint64_t>(descr);
                *out_w2 = kver;
                Py_DECREF(descr);
                return (static_cast<uint64_t>(ver) << 32) |
                    (is_imm ? ATTR_CLASS_IMMORTAL_BIT : 0) |
                    (static_cast<uint64_t>(valid_off) << 4) |
                    ATTR_CLASS;
            }
        }
    }
    if (
        (flags & PLAN_ATTR_ALLOW_ABSENT) != 0 &&
        descr == nullptr &&
        tp->tp_getattro == PyObject_GenericGetAttr
    ) {
        if (no_dict) {
            if (type_version_matches(tp, ver)) {
                return (static_cast<uint64_t>(ver) << 32) | ATTR_ABSENT;
            }
        } else if (inline_heap) {
            uint32_t kver = split_keys_absent_version(tp, name);
            Py_ssize_t valid_off = inline_valid_offset(tp);
            if (
                kver != 0 &&
                valid_off > 0 &&
                valid_off <= 0xfff &&
                type_version_matches(tp, ver)
            ) {
                *out_w1 = 0;
                *out_w2 = kver;
                return (static_cast<uint64_t>(ver) << 32) |
                    (static_cast<uint64_t>(valid_off) << 4) |
                    ATTR_ABSENT;
            }
        } else if (
            (tp->tp_flags & Py_TPFLAGS_MANAGED_DICT) == 0 &&
            tp->tp_dictoffset > 0 &&
            tp->tp_dictoffset <= 0xfff &&
            type_version_matches(tp, ver)
        ) {
            return (static_cast<uint64_t>(ver) << 32) |
                ATTR_ABSENT_LAZY_DICT_BIT |
                (static_cast<uint64_t>(tp->tp_dictoffset) << 4) |
                ATTR_ABSENT;
        }
    }
    if (inline_heap && no_data_descr) {
        Py_ssize_t valid_off = inline_valid_offset(tp);
        if (valid_off > 0 && valid_off <= 0xfff && type_version_matches(tp, ver)) {
            Py_XDECREF(descr);
            return (static_cast<uint64_t>(ver) << 32) |
                (static_cast<uint64_t>(valid_off) << 4) |
                ATTR_DICT;
        }
    }
    Py_XDECREF(descr);
    return 0;
}


uint64_t
plan_attr_site(PyTypeObject *tp, PyObject *name, uint64_t *out_w1, uint64_t *out_w2)
{
    return plan_attr_site_ex(tp, name, 0, out_w1, out_w2);
}


static PyObject *
py_immutable_vectorcall(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    if (Py_TYPE(arg) == &PyType_Type) {
        PyTypeObject *tp = reinterpret_cast<PyTypeObject *>(arg);
        if ((tp->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) != 0 && tp->tp_vectorcall != nullptr) {
            return PyLong_FromUnsignedLongLong(reinterpret_cast<uintptr_t>(tp->tp_vectorcall));
        }
    }
    return PyLong_FromUnsignedLongLong(0);
}
RT_METHOD(
    immutable_vectorcall,
    py_immutable_vectorcall,
    METH_O,
    PyDoc_STR("Return tp_vectorcall address for an immutable built-in type, or 0.")
);


}  // namespace rt
