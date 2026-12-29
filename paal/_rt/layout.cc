// Compile-time CPython ABI layout tables, build metadata, code snapshots, and frame-stack inspection.

#include "python.hh"

#include <limits.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#if defined(_Py_THREAD_SANITIZER) || defined(_Py_ADDRESS_SANITIZER)
#include <dlfcn.h>
#endif

#include "codestate.hh"
#include "eval.hh"
#include "helpers.hh"
#include "plans.hh"
#include "raii.hh"
#include "reclaim.hh"
#include "registry.hh"
#include "rt.hh"
#include "structs.hh"
#include "watches.hh"

#include "cpython/longintrepr.h"              // PyLongObject layout + _PyLong_SIGN_MASK/_NON_SIZE_BITS
#include "cpython/sentinelobject.h"           // PySentinel_Type
#include "internal/pycore_context.h"          // _pycontexttokenobject
#include "internal/pycore_critical_section.h" // PyCriticalSection
#include "internal/pycore_dict.h"             // PyDictValues, PyDictKeysObject, PyDictKeyEntry, PyDictUnicodeEntry
#include "internal/pycore_frame.h"            // PyFrameObject::f_frame
#include "internal/pycore_freelist_state.h"   // _Py_freelists, Py_floats_MAXFREELIST
#include "internal/pycore_gc.h"               // _PyGC_BITS_DEFERRED, _PyGC_BITS_TRACKED, _PyGC_BITS_SHARED
#include "internal/pycore_instruments.h"      // _PyCoMonitoringData
#include "internal/pycore_interp_structs.h"   // PyInterpreterState::common_consts
#include "internal/pycore_intrinsics.h"       // _PyIntrinsics_UnaryFunctions
#include "internal/pycore_lazyimportobject.h" // PyLazyImport_Type
#include "internal/pycore_list.h"             // _PyListIterObject
#include "internal/pycore_long.h"             // _PyLong_SMALL_INTS, _PY_NSMALLNEGINTS
#include "internal/pycore_opcode_metadata.h"  // _PyOpcode_Caches
#include "internal/pycore_opcode_utils.h"     // MAKE_FUNCTION_ANNOTATE
#include "internal/pycore_qsbr.h"             // _qsbr_thread_state, _qsbr_shared
#include "internal/pycore_range.h"            // _PyRangeIterObject
#include "internal/pycore_runtime_structs.h"  // _PyRuntimeState::ref_tracer
#include "internal/pycore_setobject.h"        // _PySet_Dummy
#include "internal/pycore_stackref.h"         // Py_TAG_BITS, PyStackRef_NULL
#include "internal/pycore_tuple.h"            // _PyTupleIterObject

#if defined(__has_include)
#if __has_include("paal_rt_source_hash.hh")
#include "paal_rt_source_hash.hh"
#endif
#endif
#ifndef PAAL_RT_SOURCE_HASH
#define PAAL_RT_SOURCE_HASH ""
#endif


namespace rt {


static inline bool
dict_set_u64(PyObject *d, const char *name, unsigned long long value)
{
    PyRef v = PyRef::steal(PyLong_FromUnsignedLongLong(value));
    return v && PyDict_SetItemString(d, name, v.get()) == 0;
}


static inline bool
dict_set_i64(PyObject *d, const char *name, long long value)
{
    PyRef v = PyRef::steal(PyLong_FromLongLong(value));
    return v && PyDict_SetItemString(d, name, v.get()) == 0;
}


// === Platform & build info ===


static const char *
platform_name()
{
#if defined(__APPLE__) && defined(__MACH__)
    return "darwin";
#elif defined(__linux__)
    return "linux";
#else
    return "unknown";
#endif
}


static const char *
machine_name()
{
#if defined(__aarch64__) || defined(_M_ARM64)
    return "arm64";
#elif defined(__x86_64__) || defined(_M_X64)
    return "amd64";
#else
    return "unknown";
#endif
}


static bool
supports_execmem()
{
#if (defined(__APPLE__) && defined(__MACH__) && (defined(__aarch64__) || defined(_M_ARM64))) || \
        (defined(__linux__) && defined(__aarch64__))
    return true;
#else
    return false;
#endif
}


static uintptr_t
probe_subtype_dealloc_addr()
{
    static const uintptr_t addr = []() -> uintptr_t {
        PyRef ns = PyRef::steal(PyDict_New());
        if (!ns) {
            PyErr_Clear();
            return 0;
        }
        PyRef cls = PyRef::steal(PyObject_CallFunction(
            reinterpret_cast<PyObject *>(&PyType_Type), "s()O", "_paal_sub_probe", ns.get()));
        if (!cls) {
            PyErr_Clear();
            return 0;
        }
        return reinterpret_cast<uintptr_t>(reinterpret_cast<PyTypeObject *>(cls.get())->tp_dealloc);
    }();
    return addr;
}


static uintptr_t
probe_unicode_ascii_iter_type_addr()
{
    static const uintptr_t addr = []() -> uintptr_t {
        PyRef s = PyRef::steal(PyUnicode_FromString("a"));
        if (!s) {
            PyErr_Clear();
            return 0;
        }
        PyRef it = PyRef::steal(PyObject_GetIter(s.get()));
        if (!it) {
            PyErr_Clear();
            return 0;
        }
        return reinterpret_cast<uintptr_t>(Py_TYPE(it.get()));
    }();
    return addr;
}


static PyObject *
py_get_build_info(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }

#ifdef _Py_THREAD_SANITIZER
    PyObject *tsan = Py_True;
#else
    PyObject *tsan = Py_False;
#endif

#ifdef _Py_ADDRESS_SANITIZER
    PyObject *asan = Py_True;
#else
    PyObject *asan = Py_False;
#endif

#if defined(PAAL_UBSAN)
#define RT_UBSAN_ACTIVE 1
#elif defined(__has_feature)
#if __has_feature(undefined_behavior_sanitizer)
#define RT_UBSAN_ACTIVE 1
#endif
#endif

#ifdef RT_UBSAN_ACTIVE
    PyObject *ubsan = Py_True;
#undef RT_UBSAN_ACTIVE
#else
    PyObject *ubsan = Py_False;
#endif

    return Py_BuildValue(
        "{s:s,s:s,s:O,s:s,s:s,s:O,s:s,s:s,s:k,s:O,s:O,s:O,s:s}",
        "python_version", Py_GetVersion(),
        "python_platform", Py_GetPlatform(),
        "py_gil_disabled", Py_True,  // always - python.hh refuses to build otherwise
        "platform", platform_name(),
        "machine", machine_name(),
        "supports_execmem", supports_execmem() ? Py_True : Py_False,
        "internal_api", "cpython-3.15",
        "pinned_python_version", RT_PY_VERSION,
        "pinned_python_hexversion", static_cast<unsigned long>(RT_PY_VERSION_HEX),
        "tsan", tsan,
        "asan", asan,
        "ubsan", ubsan,
        "rt_source_hash", PAAL_RT_SOURCE_HASH
    );
}
RT_METHOD(
    get_build_info,
    py_get_build_info,
    METH_NOARGS,
    PyDoc_STR("Return build and platform information for the paal runtime.")
);


static PyObject *
py_get_tsan_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }

#ifndef _Py_THREAD_SANITIZER
    Py_RETURN_NONE;
#else
    static const struct {
        const char *key;
        const char *sym;
    } kSyms[] = {
        {"func_entry", "__tsan_func_entry"},
        {"func_exit", "__tsan_func_exit"},
        {"read1", "__tsan_read1"},
        {"read2", "__tsan_read2"},
        {"read4", "__tsan_read4"},
        {"read8", "__tsan_read8"},
        {"write1", "__tsan_write1"},
        {"write2", "__tsan_write2"},
        {"write4", "__tsan_write4"},
        {"write8", "__tsan_write8"},
        {"unaligned_read2", "__tsan_unaligned_read2"},
        {"unaligned_read4", "__tsan_unaligned_read4"},
        {"unaligned_read8", "__tsan_unaligned_read8"},
        {"unaligned_write2", "__tsan_unaligned_write2"},
        {"unaligned_write4", "__tsan_unaligned_write4"},
        {"unaligned_write8", "__tsan_unaligned_write8"},
        {"atomic8_load", "__tsan_atomic8_load"},
        {"atomic16_load", "__tsan_atomic16_load"},
        {"atomic32_load", "__tsan_atomic32_load"},
        {"atomic64_load", "__tsan_atomic64_load"},
        {"atomic8_store", "__tsan_atomic8_store"},
        {"atomic16_store", "__tsan_atomic16_store"},
        {"atomic32_store", "__tsan_atomic32_store"},
        {"atomic64_store", "__tsan_atomic64_store"},
        {"atomic8_cas_val", "__tsan_atomic8_compare_exchange_val"},
    };
    PyObject *dict = PyDict_New();
    if (dict == nullptr) {
        return nullptr;
    }
    for (const auto &entry : kSyms) {
        void *addr = dlsym(RTLD_DEFAULT, entry.sym);
        if (addr == nullptr) {
            Py_DECREF(dict);
            PyErr_Format(PyExc_RuntimeError, "TSan runtime symbol not found: %s", entry.sym);
            return nullptr;
        }
        PyObject *v = PyLong_FromUnsignedLongLong(
            static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(addr)));
        if (v == nullptr) {
            Py_DECREF(dict);
            return nullptr;
        }
        int rc = PyDict_SetItemString(dict, entry.key, v);
        Py_DECREF(v);
        if (rc < 0) {
            Py_DECREF(dict);
            return nullptr;
        }
    }
    return dict;
#endif
}
RT_METHOD(
    get_tsan_addrs,
    py_get_tsan_addrs,
    METH_NOARGS,
    PyDoc_STR("Return ThreadSanitizer runtime entry-point addresses when built with TSan, else None.")
);


static PyObject *
py_get_asan_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }

#ifndef _Py_ADDRESS_SANITIZER
    Py_RETURN_NONE;
#else
    static const struct {
        const char *key;
        const char *sym;
    } kSyms[] = {
        {"load1", "__asan_load1_noabort"},
        {"loadN", "__asan_loadN_noabort"},
        {"store1", "__asan_store1_noabort"},
        {"storeN", "__asan_storeN_noabort"},
        {"poison", "__asan_poison_memory_region"},
        {"unpoison", "__asan_unpoison_memory_region"},
    };
    PyObject *dict = PyDict_New();
    if (dict == nullptr) {
        return nullptr;
    }
    for (const auto &entry : kSyms) {
        void *addr = dlsym(RTLD_DEFAULT, entry.sym);
        if (addr == nullptr) {
            Py_DECREF(dict);
            PyErr_Format(PyExc_RuntimeError, "ASan runtime symbol not found: %s", entry.sym);
            return nullptr;
        }
        PyObject *v = PyLong_FromUnsignedLongLong(
            static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(addr)));
        if (v == nullptr) {
            Py_DECREF(dict);
            return nullptr;
        }
        int rc = PyDict_SetItemString(dict, entry.key, v);
        Py_DECREF(v);
        if (rc < 0) {
            Py_DECREF(dict);
            return nullptr;
        }
    }
    return dict;
#endif
}
RT_METHOD(
    get_asan_addrs,
    py_get_asan_addrs,
    METH_NOARGS,
    PyDoc_STR("Return AddressSanitizer runtime entry-point addresses when built with ASan, else None.")
);


// === Scalar & sentinel layouts ===


// The PyLongObject memory layout for this build, so the int-unbox fast path can read tag/digit and test compactness by
// baked-in offsets/constants (never hard-coded - free-threaded PyObject_HEAD differs from the default build). A compact
// int has (a->lv_tag | b->lv_tag) < both_compact_limit; its value is (1 - (lv_tag & sign_mask)) * ob_digit[0].
static PyObject *
py_get_long_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    return Py_BuildValue(
        "{s:n,s:n,s:i,s:i,s:n,s:n}",
        "tag_offset", static_cast<Py_ssize_t>(offsetof(PyLongObject, long_value.lv_tag)),
        "digit_offset", static_cast<Py_ssize_t>(offsetof(PyLongObject, long_value.ob_digit)),
        "sign_mask", _PyLong_SIGN_MASK,
        "both_compact_limit", 2 << _PyLong_NON_SIZE_BITS,
        "compact_value_limit", static_cast<Py_ssize_t>(static_cast<Py_ssize_t>(1) << PyLong_SHIFT),
        "int_type_addr", static_cast<Py_ssize_t>(reinterpret_cast<uintptr_t>(&PyLong_Type))
    );
}
RT_METHOD(
    get_long_layout,
    py_get_long_layout,
    METH_NOARGS,
    PyDoc_STR("Return the PyLongObject memory layout (offsets/constants) for the int-unbox fast path.")
);


// PyFloatObject layout for this build: ob_fval (a C double) offset + PyFloat_Type's address, for the float-unbox fast
// path. A float has no "compact" concept - every float unboxes directly (loadd) into an FP register.
static PyObject *
py_get_float_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    return Py_BuildValue(
        "{s:n,s:n}",
        "fval_offset", static_cast<Py_ssize_t>(offsetof(PyFloatObject, ob_fval)),
        "float_type_addr", static_cast<Py_ssize_t>(reinterpret_cast<uintptr_t>(&PyFloat_Type))
    );
}
RT_METHOD(
    get_float_layout,
    py_get_float_layout,
    METH_NOARGS,
    PyDoc_STR("Return the PyFloatObject memory layout for the float-unbox fast path.")
);


// The bits a generator's native code sets in the value it yields (see paal_rt_finish_yield): (yield, yield from).
// An object's address has its low three bits clear on every platform - and no more than those (docs/57).
static PyObject *
py_get_yield_tags(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    static_assert(alignof(PyObject) >= 8, "the yield tags are bits 1 and 2 of an object's address");
    return Py_BuildValue(
        "(KK)",
         static_cast<unsigned long long>(YIELD_TAG),
         static_cast<unsigned long long>(YIELD_FROM_TAG)
     );
}
RT_METHOD(
    get_yield_tags,
    py_get_yield_tags,
    METH_NOARGS,
    PyDoc_STR("Return the bits set in the value a generator's native code yields (docs/61): (yield, yield from).")
);


// The address of the deopt sentinel (see PAAL_DEOPT_SENTINEL) - the generated code returns it to bail to the
// interpreter, and the eval-frame hook recognizes it. Baked into the generated code at compile time.
static PyObject *
py_get_deopt_sentinel(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    return PyLong_FromVoidPtr(deopt_sentinel());
}
RT_METHOD(
    get_deopt_sentinel,
    py_get_deopt_sentinel,
    METH_NOARGS,
    PyDoc_STR("Return the address of the deopt-to-interpreter sentinel result.")
);


// PyTypeObject layout for the method-call inline cache: tp_version_tag's offset (the runtime guard reads a baked type's
// version and deopts on a mismatch - reassigning a method / changing the MRO bumps it) and the managed-dict flag bit
// (the compile-time resolver only caches methods on dict-less types, where no instance attribute can shadow them).
static PyObject *
py_get_type_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    return Py_BuildValue(
        "{s:n,s:k,s:k,s:n,s:n,s:k,s:n,s:n,s:n,s:k,s:k}",
        "version_offset", static_cast<Py_ssize_t>(offsetof(PyTypeObject, tp_version_tag)),
        "managed_dict_flag", static_cast<unsigned long>(Py_TPFLAGS_MANAGED_DICT),
        "inline_values_flag", static_cast<unsigned long>(Py_TPFLAGS_INLINE_VALUES),
        "managed_dict_offset", static_cast<Py_ssize_t>(MANAGED_DICT_OFFSET),
        // tp_flags and the bit that says an object is itself a type (docs/52: a class receiver's guards)
        "flags_offset", static_cast<Py_ssize_t>(offsetof(PyTypeObject, tp_flags)),
        "type_subclass_flag", static_cast<unsigned long>(Py_TPFLAGS_TYPE_SUBCLASS),
        // Py_TYPE(o) is o->ob_type - a plain load at this offset (never hard-coded; the free-threaded PyObject_HEAD
        // puts ob_type after the split refcount fields, not at offset 0). Lets the type guard inline the shim call.
        "ob_type_offset", static_cast<Py_ssize_t>(offsetof(PyObject, ob_type)),
        // The _PyStackRef tag bits: PyStackRef_AsPyObjectBorrow(ref) is (PyObject *)(ref.bits & ~Py_TAG_BITS).
        "stackref_tag_bits", static_cast<Py_ssize_t>(Py_TAG_BITS),
        // Heap-type subclass dict pointer + flags for zero-subclass leaf `isinstance` fast paths.
        "subclasses_offset", static_cast<Py_ssize_t>(offsetof(PyTypeObject, tp_subclasses)),
        "heaptype_flag", static_cast<unsigned long>(Py_TPFLAGS_HEAPTYPE),
        "basetype_flag", static_cast<unsigned long>(Py_TPFLAGS_BASETYPE)
    );
}
RT_METHOD(
    get_type_layout,
    py_get_type_layout,
    METH_NOARGS,
    PyDoc_STR("Return the PyTypeObject layout (tp_version_tag offset, managed-dict flag) for the method cache.")
);


// === Core object, llpy, rote & direct-entry layout tables ===


// Everything the inlined CPython internals (paal/cpy) need to replace the stackref / refcount / frame shims with
// plain loads, stores and compares (docs/38): the free-threaded PyObject header's biased-refcount fields, the
// _PyStackRef tag encoding, and the _PyInterpreterFrame fields the generated code maintains. All baked in at compile
// time - never hard-coded, so a layout change on a pin bump shows up here rather than as a silent miscompile.
static PyObject *
py_get_object_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyRef d = PyRef::steal(PyDict_New());
    if (!d) {
        return nullptr;
    }
#define RT_LAYOUT(name, value) \
    do { \
        if (!dict_set_u64(d.get(), name, static_cast<unsigned long long>(value))) { \
            return nullptr; \
        } \
    } while (0)
    // PyObject header (free-threaded): ob_tid is the owning thread's _Py_ThreadId(); ob_ref_local is the owner's
    // non-atomic count (UINT32_MAX = immortal); ob_ref_shared is everyone else's (atomic, shifted).
    RT_LAYOUT("ob_tid_offset", offsetof(PyObject, ob_tid));
    RT_LAYOUT("ob_ref_local_offset", offsetof(PyObject, ob_ref_local));
    RT_LAYOUT("ob_ref_shared_offset", offsetof(PyObject, ob_ref_shared));
    RT_LAYOUT("ob_gc_bits_offset", offsetof(PyObject, ob_gc_bits));
    RT_LAYOUT("ob_type_offset", offsetof(PyObject, ob_type));
    RT_LAYOUT("immortal_refcnt_local", _Py_IMMORTAL_REFCNT_LOCAL);
    RT_LAYOUT("gc_bits_deferred", _PyGC_BITS_DEFERRED);
    // _PyStackRef: bit 0 set (Py_TAG_REFCNT) = borrowed/deferred/immortal/NULL/tagged-int (closing is a no-op).
    static_assert(sizeof(_Py_LocalMonitors) == 16, "_Py_LocalMonitors layout changed");
    static_assert(offsetof(PyFrozenDictObject, ob_base) == 0, "PyFrozenDictObject must begin with PyDictObject");
    RT_LAYOUT("stackref_tag_bits", Py_TAG_BITS);
    RT_LAYOUT("stackref_tag_refcnt", Py_TAG_REFCNT);
    RT_LAYOUT("stackref_null", PyStackRef_NULL.bits);
    RT_LAYOUT("stackref_error", PyStackRef_ERROR.bits);
    RT_LAYOUT("stackref_size", sizeof(_PyStackRef));
    // tagged ints (PyStackRef_TagInt: the exception unwinder's `lasti`): i encodes as int_tag + i * int_scale
    RT_LAYOUT("stackref_int_tag", PyStackRef_TagInt(0).bits);
    RT_LAYOUT("stackref_int_scale", PyStackRef_TagInt(1).bits - PyStackRef_TagInt(0).bits);
    // _PyInterpreterFrame
    RT_LAYOUT("frame_localsplus_offset", offsetof(_PyInterpreterFrame, localsplus));
    RT_LAYOUT("frame_stackpointer_offset", offsetof(_PyInterpreterFrame, stackpointer));
    RT_LAYOUT("frame_instr_ptr_offset", offsetof(_PyInterpreterFrame, instr_ptr));
    RT_LAYOUT("frame_funcobj_offset", offsetof(_PyInterpreterFrame, f_funcobj));
    RT_LAYOUT("cell_ref_offset", offsetof(PyCellObject, ob_ref));
    RT_LAYOUT("frame_frame_obj_offset", offsetof(_PyInterpreterFrame, frame_obj));
    RT_LAYOUT("codeunit_size", sizeof(_Py_CODEUNIT));
    // the eval breaker (the back-edge check reads it inline; any of these bits set means pending work)
    RT_LAYOUT("tstate_eval_breaker_offset", offsetof(PyThreadState, eval_breaker));
    RT_LAYOUT("eval_events_mask", _PY_EVAL_EVENTS_MASK);
    // heap types' shared instance-dict keys, and their version (the method cache's shadowing guard)
    RT_LAYOUT("heaptype_cached_keys_offset", offsetof(PyHeapTypeObject, ht_cached_keys));
    RT_LAYOUT("dictkeys_version_offset", offsetof(PyDictKeysObject, dk_version));
    // LOAD_GLOBAL's inline cache (docs/42): the frame's globals/builtins, a dict's keys, the exact dict type, and the
    // GC bit that makes a dict free its old keys through QSBR (so a lock-free reader may hold them)
    RT_LAYOUT("frame_globals_offset", offsetof(_PyInterpreterFrame, f_globals));
    RT_LAYOUT("frame_builtins_offset", offsetof(_PyInterpreterFrame, f_builtins));
    RT_LAYOUT("dict_keys_offset", offsetof(PyDictObject, ma_keys));
    RT_LAYOUT("dict_type_addr", reinterpret_cast<uintptr_t>(&PyDict_Type));
    RT_LAYOUT("frozendict_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenDict_Type));
    RT_LAYOUT("lazy_import_type_addr", reinterpret_cast<uintptr_t>(&PyLazyImport_Type));
    RT_LAYOUT("sentinel_type_addr", reinterpret_cast<uintptr_t>(&PySentinel_Type));
    RT_LAYOUT("bytes_type_addr", reinterpret_cast<uintptr_t>(&PyBytes_Type));
    RT_LAYOUT("bytearray_type_addr", reinterpret_cast<uintptr_t>(&PyByteArray_Type));
    RT_LAYOUT("dict_used_offset", offsetof(PyDictObject, ma_used));
    RT_LAYOUT("set_used_offset", offsetof(PySetObject, used));
    RT_LAYOUT("gc_bits_shared", _PyGC_BITS_SHARED);
    // a plain function's code (CALL-site callee feedback and the inlined-call guard, docs/43)
    RT_LAYOUT("function_type_addr", reinterpret_cast<uintptr_t>(&PyFunction_Type));
    RT_LAYOUT("weakref_type_addr", reinterpret_cast<uintptr_t>(&_PyWeakref_RefType));  // weakref.ref exactly (docs/53)
    RT_LAYOUT("builtin_function_type_addr", reinterpret_cast<uintptr_t>(&PyCFunction_Type));
    RT_LAYOUT("method_type_addr", reinterpret_cast<uintptr_t>(&PyMethod_Type));
    RT_LAYOUT("method_func_offset", offsetof(PyMethodObject, im_func));
    RT_LAYOUT("method_self_offset", offsetof(PyMethodObject, im_self));
    // C callables called directly from generated code (docs/54): a builtin function or bound builtin method
    // (PyCFunctionObject), a method descriptor (PyMethodDescrObject), their PyMethodDef's function and flags, and the
    // C-stack soft limit the METH_O / METH_NOARGS shapes check as CPython's CALL_BUILTIN_O does
    RT_LAYOUT("method_descr_type_addr", reinterpret_cast<uintptr_t>(&PyMethodDescr_Type));
    RT_LAYOUT("cmethod_type_addr", reinterpret_cast<uintptr_t>(&PyCMethod_Type));
    RT_LAYOUT("cmethod_class_offset", offsetof(PyCMethodObject, mm_class));
    RT_LAYOUT("cfunction_ml_offset", offsetof(PyCFunctionObject, m_ml));
    RT_LAYOUT("cfunction_self_offset", offsetof(PyCFunctionObject, m_self));
    RT_LAYOUT("method_descr_method_offset", offsetof(PyMethodDescrObject, d_method));
    RT_LAYOUT("method_descr_type_offset", offsetof(PyMethodDescrObject, d_common.d_type));
    RT_LAYOUT("methoddef_meth_offset", offsetof(PyMethodDef, ml_meth));
    RT_LAYOUT("methoddef_flags_offset", offsetof(PyMethodDef, ml_flags));
    RT_LAYOUT("tstate_c_stack_soft_limit_offset", offsetof(_PyThreadStateImpl, c_stack_soft_limit));
    RT_LAYOUT("meth_o", METH_O);
    RT_LAYOUT("meth_noargs", METH_NOARGS);
    RT_LAYOUT("meth_fastcall", METH_FASTCALL);
    RT_LAYOUT("meth_keywords", METH_KEYWORDS);
    RT_LAYOUT("meth_method", METH_METHOD);
    RT_LAYOUT("function_code_offset", offsetof(PyFunctionObject, func_code));
    RT_LAYOUT("function_globals_offset", offsetof(PyFunctionObject, func_globals));
    RT_LAYOUT("function_defaults_offset", offsetof(PyFunctionObject, func_defaults));
    RT_LAYOUT("function_kwdefaults_offset", offsetof(PyFunctionObject, func_kwdefaults));
    RT_LAYOUT("function_closure_offset", offsetof(PyFunctionObject, func_closure));
    RT_LAYOUT("function_builtins_offset", offsetof(PyFunctionObject, func_builtins));
    RT_LAYOUT("function_version_offset", offsetof(PyFunctionObject, func_version));
    // a code object's own monitoring - sys.monitoring.set_local_events - which a body spliced into a caller must
    // step aside for, as a frame of its own would (docs/74): the data, its instrumentation version, and in it the
    // tools by local event
    RT_LAYOUT("code_monitoring_offset", offsetof(PyCodeObject, _co_monitoring));
    RT_LAYOUT("code_instrumentation_version_offset", offsetof(PyCodeObject, _co_instrumentation_version));
    RT_LAYOUT("monitoring_local_tools_offset", offsetof(_PyCoMonitoringData, local_monitors));
    RT_LAYOUT("monitoring_local_size", sizeof(_Py_LocalMonitors));
    RT_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    RT_LAYOUT("interp_monitoring_tool_names_offset", offsetof(PyInterpreterState, monitoring_tool_names));
    RT_LAYOUT("own_monitors_addr", reinterpret_cast<uintptr_t>(&own_monitors));
    RT_LAYOUT("type_type_addr", reinterpret_cast<uintptr_t>(&PyType_Type));
    RT_LAYOUT("super_type_addr", reinterpret_cast<uintptr_t>(&PySuper_Type));  // LOAD_SUPER_ATTR's guard (docs/54)
    RT_LAYOUT("module_type_addr", reinterpret_cast<uintptr_t>(&PyModule_Type));
    RT_LAYOUT("module_dict_offset", offsetof(PyModuleObject, md_dict));
    // FOR_ITER over a list, tuple or range iterator, inline (docs/43)
    RT_LAYOUT("listiter_type_addr", reinterpret_cast<uintptr_t>(&PyListIter_Type));
    RT_LAYOUT("tupleiter_type_addr", reinterpret_cast<uintptr_t>(&PyTupleIter_Type));
    RT_LAYOUT("rangeiter_type_addr", reinterpret_cast<uintptr_t>(&PyRangeIter_Type));
    RT_LAYOUT("seqiter_index_offset", offsetof(_PyListIterObject, it_index));
    RT_LAYOUT("seqiter_seq_offset", offsetof(_PyListIterObject, it_seq));
    RT_LAYOUT("tupleiter_index_offset", offsetof(_PyTupleIterObject, it_index));
    RT_LAYOUT("tupleiter_seq_offset", offsetof(_PyTupleIterObject, it_seq));
    RT_LAYOUT("rangeiter_start_offset", offsetof(_PyRangeIterObject, start));
    RT_LAYOUT("rangeiter_step_offset", offsetof(_PyRangeIterObject, step));
    RT_LAYOUT("rangeiter_len_offset", offsetof(_PyRangeIterObject, len));
    RT_LAYOUT("var_size_offset", offsetof(PyVarObject, ob_size));
    RT_LAYOUT("list_items_offset", offsetof(PyListObject, ob_item));
    RT_LAYOUT("tuple_items_offset", offsetof(PyTupleObject, ob_item));
    RT_LAYOUT("tuple_type_addr", reinterpret_cast<uintptr_t>(&PyTuple_Type));
    // TO_BOOL's specializations (docs/43)
    RT_LAYOUT("bool_type_addr", reinterpret_cast<uintptr_t>(&PyBool_Type));
    RT_LAYOUT("none_type_addr", reinterpret_cast<uintptr_t>(Py_TYPE(Py_None)));
    RT_LAYOUT("unicode_type_addr", reinterpret_cast<uintptr_t>(&PyUnicode_Type));
    RT_LAYOUT("list_type_addr", reinterpret_cast<uintptr_t>(&PyList_Type));
    RT_LAYOUT("tp_richcompare_offset", offsetof(PyTypeObject, tp_richcompare));
    RT_LAYOUT("object_richcompare_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_richcompare));
    RT_LAYOUT("unicode_length_offset", offsetof(PyASCIIObject, length));
    {
        PyASCIIObject ascii_val{};
        ascii_val.state.kind = PyUnicode_1BYTE_KIND;
        ascii_val.state.compact = 1;
        ascii_val.state.ascii = 1;
        PyASCIIObject ascii_mask{};
        ascii_mask.state.kind = 7;
        ascii_mask.state.compact = 1;
        ascii_mask.state.ascii = 1;
        uint32_t compact_ascii_val = 0;
        uint32_t compact_ascii_mask = 0;
        static_assert(sizeof(ascii_val.state) == sizeof(uint32_t), "unexpected PyASCIIObject.state size");
        memcpy(&compact_ascii_val, &ascii_val.state, sizeof(uint32_t));
        memcpy(&compact_ascii_mask, &ascii_mask.state, sizeof(uint32_t));
        RT_LAYOUT("unicode_state_offset", offsetof(PyASCIIObject, state));
        RT_LAYOUT("unicode_compact_ascii_mask", compact_ascii_mask);
        RT_LAYOUT("unicode_compact_ascii_value", compact_ascii_val);
        RT_LAYOUT("ascii_object_size", sizeof(PyASCIIObject));
        RT_LAYOUT("ascii_strings_addr", reinterpret_cast<uintptr_t>(&_Py_SINGLETON(strings).ascii[0]));
        RT_LAYOUT("ascii_strings_stride", sizeof(_Py_SINGLETON(strings).ascii[0]));
    }
    RT_LAYOUT("long_sign_mask", _PyLong_SIGN_MASK);
    RT_LAYOUT("long_sign_zero", 1);  // pycore_long.h's SIGN_ZERO (lv_tag's low bits: 0 positive, 1 zero, 2 negative)
    // the statically allocated small ints: LOAD_SMALL_INT's value is a compile-time constant address
    RT_LAYOUT("small_int_zero_addr", reinterpret_cast<uintptr_t>(&_PyLong_SMALL_INTS[_PY_NSMALLNEGINTS]));
    RT_LAYOUT("small_int_stride", sizeof(_PyLong_SMALL_INTS[0]));
    RT_LAYOUT("small_int_neg_count", _PY_NSMALLNEGINTS);
    RT_LAYOUT("small_int_pos_count", _PY_NSMALLPOSINTS);
#undef RT_LAYOUT
    return d.release();
}
RT_METHOD(
    get_object_layout,
    py_get_object_layout,
    METH_NOARGS,
    PyDoc_STR("Return the PyObject refcount / _PyStackRef / frame layout the inlined CPython internals use.")
);


// Static CPython struct offsets, sizes, flags, and slot-table addresses for pure-Python MIR intrinsics (paal/llpy):
// computed strictly via offsetof/sizeof against the real 3.15 headers so nothing is hard-coded.
static PyObject *
py_get_ll_layout(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    PyRef d = PyRef::steal(PyDict_New());
    if (!d) {
        return nullptr;
    }
#define RT_LL(name, value) \
    do { \
        if (!dict_set_u64(d.get(), name, static_cast<unsigned long long>(value))) { \
            return nullptr; \
        } \
    } while (0)
#define RT_LL_S(name, value) \
    do { \
        if (!dict_set_i64(d.get(), name, static_cast<long long>(value))) { \
            return nullptr; \
        } \
    } while (0)
    // PyObject / mutex / critical sections
    RT_LL("ob_mutex_offset", offsetof(PyObject, ob_mutex));
    RT_LL("critical_section_size", sizeof(PyCriticalSection));
    RT_LL("none_addr", reinterpret_cast<uintptr_t>(Py_None));
    RT_LL("true_addr", reinterpret_cast<uintptr_t>(Py_True));
    RT_LL("false_addr", reinterpret_cast<uintptr_t>(Py_False));
    RT_LL("not_implemented_addr", reinterpret_cast<uintptr_t>(Py_NotImplemented));
    // Builtin types
    RT_LL("set_type_addr", reinterpret_cast<uintptr_t>(&PySet_Type));
    RT_LL("frozenset_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenSet_Type));
    RT_LL("complex_type_addr", reinterpret_cast<uintptr_t>(&PyComplex_Type));
    RT_LL("range_type_addr", reinterpret_cast<uintptr_t>(&PyRange_Type));
    RT_LL("enum_type_addr", reinterpret_cast<uintptr_t>(&PyEnum_Type));
    RT_LL("reversed_type_addr", reinterpret_cast<uintptr_t>(&PyReversed_Type));
    RT_LL("list_reviter_type_addr", reinterpret_cast<uintptr_t>(&PyListRevIter_Type));
    RT_LL("calliter_type_addr", reinterpret_cast<uintptr_t>(&PyCallIter_Type));
    RT_LL("memoryview_type_addr", reinterpret_cast<uintptr_t>(&PyMemoryView_Type));
    // PyTypeObject / slot tables
    RT_LL("object_size", sizeof(PyObject));
    RT_LL("tuple_basicsize", static_cast<size_t>(PyTuple_Type.tp_basicsize));
    RT_LL("list_basicsize", static_cast<size_t>(PyList_Type.tp_basicsize));
    RT_LL("dict_basicsize", static_cast<size_t>(PyDict_Type.tp_basicsize));
    RT_LL("unicode_basicsize", static_cast<size_t>(PyUnicode_Type.tp_basicsize));
    RT_LL("bytes_basicsize", static_cast<size_t>(PyBytes_Type.tp_basicsize));
    RT_LL("int_basicsize", static_cast<size_t>(PyLong_Type.tp_basicsize));
    RT_LL("float_basicsize", static_cast<size_t>(PyFloat_Type.tp_basicsize));
    RT_LL("type_flags_offset", offsetof(PyTypeObject, tp_flags));
    RT_LL("type_as_number_offset", offsetof(PyTypeObject, tp_as_number));
    RT_LL("type_as_sequence_offset", offsetof(PyTypeObject, tp_as_sequence));
    RT_LL("type_as_mapping_offset", offsetof(PyTypeObject, tp_as_mapping));
    RT_LL("type_alloc_offset", offsetof(PyTypeObject, tp_alloc));
    RT_LL("type_free_offset", offsetof(PyTypeObject, tp_free));
    RT_LL("type_dealloc_offset", offsetof(PyTypeObject, tp_dealloc));
    RT_LL("type_finalize_offset", offsetof(PyTypeObject, tp_finalize));
    RT_LL("type_del_offset", offsetof(PyTypeObject, tp_del));
    RT_LL("type_weaklistoffset_offset", offsetof(PyTypeObject, tp_weaklistoffset));
    RT_LL("type_base_offset", offsetof(PyTypeObject, tp_base));
    RT_LL("struct_dealloc_pod_addr", struct_dealloc_pod_addr());
    RT_LL("baseobject_tp_dealloc_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_dealloc));
    RT_LL("baseobject_tp_free_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_free));
    RT_LL("tuple_tp_free_addr", reinterpret_cast<uintptr_t>(PyTuple_Type.tp_free));
    RT_LL("subtype_dealloc_addr", probe_subtype_dealloc_addr());
    RT_LL("type_basicsize_offset", offsetof(PyTypeObject, tp_basicsize));
    RT_LL("type_itemsize_offset", offsetof(PyTypeObject, tp_itemsize));
    RT_LL("type_hash_offset", offsetof(PyTypeObject, tp_hash));
    RT_LL("type_richcompare_offset", offsetof(PyTypeObject, tp_richcompare));
    RT_LL("type_descr_get_offset", offsetof(PyTypeObject, tp_descr_get));
    RT_LL("type_name_offset", offsetof(PyTypeObject, tp_name));
    RT_LL("tpflags_long_subclass", Py_TPFLAGS_LONG_SUBCLASS);
    RT_LL("tpflags_type_subclass", Py_TPFLAGS_TYPE_SUBCLASS);
    RT_LL("tpflags_have_gc", Py_TPFLAGS_HAVE_GC);
    RT_LL("tpflags_items_at_end", Py_TPFLAGS_ITEMS_AT_END);
    static_assert(sizeof(PyMemberDef::type) == sizeof(int32_t), "unexpected PyMemberDef::type size");
    static_assert(sizeof(PyMemberDef::flags) == sizeof(int32_t), "unexpected PyMemberDef::flags size");
    RT_LL("memberdef_size", sizeof(PyMemberDef));
    RT_LL("memberdef_type_offset", offsetof(PyMemberDef, type));
    RT_LL("memberdef_offset_offset", offsetof(PyMemberDef, offset));
    RT_LL("memberdef_flags_offset", offsetof(PyMemberDef, flags));
    RT_LL("py_t_object_ex", Py_T_OBJECT_EX);
    RT_LL("py_readonly", Py_READONLY);
    RT_LL("py_relative_offset", Py_RELATIVE_OFFSET);
    RT_LL("py_after_items", _Py_AFTER_ITEMS);
    RT_LL("nb_add_offset", offsetof(PyNumberMethods, nb_add));
    RT_LL("nb_subtract_offset", offsetof(PyNumberMethods, nb_subtract));
    RT_LL("nb_bool_offset", offsetof(PyNumberMethods, nb_bool));
    RT_LL("nb_multiply_offset", offsetof(PyNumberMethods, nb_multiply));
    RT_LL("nb_floor_divide_offset", offsetof(PyNumberMethods, nb_floor_divide));
    RT_LL("nb_remainder_offset", offsetof(PyNumberMethods, nb_remainder));
    RT_LL("nb_and_offset", offsetof(PyNumberMethods, nb_and));
    RT_LL("nb_or_offset", offsetof(PyNumberMethods, nb_or));
    RT_LL("nb_xor_offset", offsetof(PyNumberMethods, nb_xor));
    RT_LL("nb_lshift_offset", offsetof(PyNumberMethods, nb_lshift));
    RT_LL("nb_rshift_offset", offsetof(PyNumberMethods, nb_rshift));
    RT_LL("nb_negative_offset", offsetof(PyNumberMethods, nb_negative));
    RT_LL("nb_invert_offset", offsetof(PyNumberMethods, nb_invert));
    RT_LL("nb_index_offset", offsetof(PyNumberMethods, nb_index));
    RT_LL("nb_inplace_xor_offset", offsetof(PyNumberMethods, nb_inplace_xor));
    RT_LL("sq_length_offset", offsetof(PySequenceMethods, sq_length));
    RT_LL("mp_length_offset", offsetof(PyMappingMethods, mp_length));
    RT_LL("sq_repeat_offset", offsetof(PySequenceMethods, sq_repeat));
    RT_LL("long_tp_as_number_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_as_number));
    RT_LL("long_tp_richcompare_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_richcompare));
    RT_LL("long_tp_hash_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_hash));
    RT_LL("long_nb_index_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_as_number->nb_index));
    RT_LL("baseobject_tp_hash_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_hash));
    RT_LL("baseobject_tp_richcompare_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_richcompare));
    RT_LL("type_tp_hash_addr", reinterpret_cast<uintptr_t>(PyType_Type.tp_hash));
    RT_LL("type_tp_richcompare_addr", reinterpret_cast<uintptr_t>(PyType_Type.tp_richcompare));
    RT_LL("tuple_tp_hash_addr", reinterpret_cast<uintptr_t>(PyTuple_Type.tp_hash));
    RT_LL("list_sq_repeat_addr", reinterpret_cast<uintptr_t>(PyList_Type.tp_as_sequence->sq_repeat));
    RT_LL("set_nb_xor_addr", reinterpret_cast<uintptr_t>(PySet_Type.tp_as_number->nb_xor));
    RT_LL("set_nb_inplace_xor_addr", reinterpret_cast<uintptr_t>(PySet_Type.tp_as_number->nb_inplace_xor));
    // PyLongObject
    RT_LL("long_shift", PyLong_SHIFT);
    RT_LL("long_non_size_bits", _PyLong_NON_SIZE_BITS);
    // PyBytesObject & PyUnicodeObject
    RT_LL("bytes_sval_offset", offsetof(PyBytesObject, ob_sval));
    RT_LL("unicode_hash_offset", offsetof(PyASCIIObject, hash));
    RT_LL("unicode_compact_size", sizeof(PyCompactUnicodeObject));
    RT_LL("unicode_data_offset", offsetof(PyUnicodeObject, data.any));
    {
        PyASCIIObject kind_mask_o{};
        kind_mask_o.state.kind = 7;
        PyASCIIObject kind_1_o{};
        kind_1_o.state.kind = PyUnicode_1BYTE_KIND;
        PyASCIIObject kind_2_o{};
        kind_2_o.state.kind = PyUnicode_2BYTE_KIND;
        PyASCIIObject kind_4_o{};
        kind_4_o.state.kind = PyUnicode_4BYTE_KIND;
        PyASCIIObject compact_o{};
        compact_o.state.compact = 1;
        PyASCIIObject ascii_o{};
        ascii_o.state.ascii = 1;
        uint32_t km = 0, k1 = 0, k2 = 0, k4 = 0, cb = 0, ab = 0;
        memcpy(&km, &kind_mask_o.state, sizeof km);
        memcpy(&k1, &kind_1_o.state, sizeof k1);
        memcpy(&k2, &kind_2_o.state, sizeof k2);
        memcpy(&k4, &kind_4_o.state, sizeof k4);
        memcpy(&cb, &compact_o.state, sizeof cb);
        memcpy(&ab, &ascii_o.state, sizeof ab);
        RT_LL("unicode_kind_mask", km);
        RT_LL("unicode_kind_1byte", k1);
        RT_LL("unicode_kind_2byte", k2);
        RT_LL("unicode_kind_4byte", k4);
        RT_LL("unicode_compact_bit", cb);
        RT_LL("unicode_ascii_bit", ab);
    }
    // PyDictObject / PyDictKeysObject / PyDictValues / entries
    RT_LL("dict_values_offset", offsetof(PyDictObject, ma_values));
    RT_LL("dict_watcher_tag_offset", offsetof(PyDictObject, _ma_watcher_tag));
    RT_LL("dict_watcher_mask", DICT_WATCHER_MASK);
    RT_LL("dictkeys_refcnt_offset", offsetof(PyDictKeysObject, dk_refcnt));
    RT_LL("dictkeys_log2_size_offset", offsetof(PyDictKeysObject, dk_log2_size));
    RT_LL("dictkeys_log2_index_bytes_offset", offsetof(PyDictKeysObject, dk_log2_index_bytes));
    RT_LL("dictkeys_kind_offset", offsetof(PyDictKeysObject, dk_kind));
    RT_LL("dictkeys_usable_offset", offsetof(PyDictKeysObject, dk_usable));
    RT_LL("dictkeys_nentries_offset", offsetof(PyDictKeysObject, dk_nentries));
    RT_LL("dictkeys_indices_offset", offsetof(PyDictKeysObject, dk_indices));
    RT_LL("dict_keys_general", DICT_KEYS_GENERAL);
    RT_LL("dict_keys_unicode", DICT_KEYS_UNICODE);
    RT_LL("dict_keys_split", DICT_KEYS_SPLIT);
    RT_LL_S("dkix_empty", DKIX_EMPTY);
    RT_LL_S("dkix_dummy", DKIX_DUMMY);
    RT_LL("dict_key_entry_size", sizeof(PyDictKeyEntry));
    RT_LL("dict_key_entry_hash_offset", offsetof(PyDictKeyEntry, me_hash));
    RT_LL("dict_key_entry_key_offset", offsetof(PyDictKeyEntry, me_key));
    RT_LL("dict_key_entry_value_offset", offsetof(PyDictKeyEntry, me_value));
    RT_LL("dict_unicode_entry_size", sizeof(PyDictUnicodeEntry));
    RT_LL("dict_unicode_entry_key_offset", offsetof(PyDictUnicodeEntry, me_key));
    RT_LL("dict_unicode_entry_value_offset", offsetof(PyDictUnicodeEntry, me_value));
    RT_LL("dictvalues_capacity_offset", offsetof(PyDictValues, capacity));
    RT_LL("dictvalues_size_offset", offsetof(PyDictValues, size));
    RT_LL("dictvalues_embedded_offset", offsetof(PyDictValues, embedded));
    RT_LL("dictvalues_valid_offset", offsetof(PyDictValues, valid));
    RT_LL("dictvalues_values_offset", offsetof(PyDictValues, values));
    RT_LL_S("managed_dict_offset", MANAGED_DICT_OFFSET);
    RT_LL("dictview_dict_offset", offsetof(_PyDictViewObject, dv_dict));
    RT_LL("dict_keys_type_addr", reinterpret_cast<uintptr_t>(&PyDictKeys_Type));
    RT_LL("dict_items_type_addr", reinterpret_cast<uintptr_t>(&PyDictItems_Type));
    RT_LL("dict_values_type_addr", reinterpret_cast<uintptr_t>(&PyDictValues_Type));
    RT_LL("dict_keyiter_type_addr", reinterpret_cast<uintptr_t>(&PyDictIterKey_Type));
    RT_LL("dict_valueiter_type_addr", reinterpret_cast<uintptr_t>(&PyDictIterValue_Type));
    RT_LL("dict_itemiter_type_addr", reinterpret_cast<uintptr_t>(&PyDictIterItem_Type));
    RT_LL("unicodeiter_type_addr", reinterpret_cast<uintptr_t>(&PyUnicodeIter_Type));
    RT_LL("unicode_ascii_iter_type_addr", probe_unicode_ascii_iter_type_addr());
    // PySetObject / setentry
    RT_LL("set_fill_offset", offsetof(PySetObject, fill));
    RT_LL("set_mask_offset", offsetof(PySetObject, mask));
    RT_LL("set_table_offset", offsetof(PySetObject, table));
    RT_LL("set_weakreflist_offset", offsetof(PySetObject, weakreflist));
    // PyMethodObject / PyCFunctionObject / PyWeakReference / PySliceObject / PyGenObject
    RT_LL("method_weakreflist_offset", offsetof(PyMethodObject, im_weakreflist));
    RT_LL("cfunction_module_offset", offsetof(PyCFunctionObject, m_module));
    RT_LL("cfunction_weakreflist_offset", offsetof(PyCFunctionObject, m_weakreflist));
    RT_LL("weakref_callback_offset", offsetof(PyWeakReference, wr_callback));
    RT_LL("weakref_lock_offset", offsetof(PyWeakReference, weakrefs_lock));
    RT_LL("slice_start_offset", offsetof(PySliceObject, start));
    RT_LL("slice_stop_offset", offsetof(PySliceObject, stop));
    RT_LL("slice_step_offset", offsetof(PySliceObject, step));
    RT_LL("gen_weakreflist_offset", offsetof(PyGenObject, gi_weakreflist));
    RT_LL("gen_name_offset", offsetof(PyGenObject, gi_name));
    RT_LL("gen_qualname_offset", offsetof(PyGenObject, gi_qualname));
    RT_LL("gen_origin_offset", offsetof(PyGenObject, gi_origin_or_finalizer));
    RT_LL("gen_frame_state_offset", offsetof(PyGenObject, gi_frame_state));
    RT_LL("gen_iframe_offset", offsetof(PyGenObject, gi_iframe));
    RT_LL("gen_exc_state_offset", offsetof(PyGenObject, gi_exc_state));
    RT_LL("cell_type_addr", reinterpret_cast<uintptr_t>(&PyCell_Type));
    RT_LL("context_token_type_addr", reinterpret_cast<uintptr_t>(&PyContextToken_Type));
    RT_LL("token_ctx_offset", offsetof(_pycontexttokenobject, tok_ctx));
    RT_LL("token_var_offset", offsetof(_pycontexttokenobject, tok_var));
    RT_LL("token_oldval_offset", offsetof(_pycontexttokenobject, tok_oldval));
    RT_LL("function_name_offset", offsetof(PyFunctionObject, func_name));
    RT_LL("function_doc_offset", offsetof(PyFunctionObject, func_doc));
    RT_LL("function_dict_offset", offsetof(PyFunctionObject, func_dict));
    RT_LL("function_weakreflist_offset", offsetof(PyFunctionObject, func_weakreflist));
    RT_LL("function_module_offset", offsetof(PyFunctionObject, func_module));
    RT_LL("function_annotations_offset", offsetof(PyFunctionObject, func_annotations));
    RT_LL("function_annotate_offset", offsetof(PyFunctionObject, func_annotate));
    RT_LL("function_typeparams_offset", offsetof(PyFunctionObject, func_typeparams));
    RT_LL("interp_active_func_watchers_offset", offsetof(PyInterpreterState, active_func_watchers));
    RT_LL("paal_func_watcher_mask_addr", paal_func_watcher_mask_addr());
    RT_LL("frame_cleared", static_cast<uint8_t>(FRAME_CLEARED));
    RT_LL("setentry_size", sizeof(setentry));
    RT_LL("setentry_key_offset", offsetof(setentry, key));
    RT_LL("setentry_hash_offset", offsetof(setentry, hash));
    RT_LL("set_dummy_addr", reinterpret_cast<uintptr_t>(_PySet_Dummy));
    // Py_buffer & PyMemoryViewObject
    RT_LL("pybuffer_size", sizeof(Py_buffer));
    RT_LL("pybuffer_buf_offset", offsetof(Py_buffer, buf));
    RT_LL("pybuffer_len_offset", offsetof(Py_buffer, len));
    RT_LL("pybuffer_itemsize_offset", offsetof(Py_buffer, itemsize));
    RT_LL("pybuffer_readonly_offset", offsetof(Py_buffer, readonly));
    RT_LL("pybuffer_ndim_offset", offsetof(Py_buffer, ndim));
    RT_LL("pybuffer_format_offset", offsetof(Py_buffer, format));
    RT_LL("pybuf_format", PyBUF_FORMAT);
    RT_LL("pybuf_writable", PyBUF_WRITABLE);
    RT_LL("memoryview_flags_offset", offsetof(PyMemoryViewObject, flags));
    RT_LL("memoryview_released_flag", _Py_MEMORYVIEW_RELEASED);
    RT_LL("memoryview_ndim_offset", offsetof(PyMemoryViewObject, view.ndim));
    RT_LL("memoryview_shape_offset", offsetof(PyMemoryViewObject, view.shape));
    RT_LL("list_allocated_offset", offsetof(PyListObject, allocated));
    RT_LL("tuple_hash_offset", offsetof(PyTupleObject, ob_hash));
    // Frames, codes, functions, thread/exception state, descriptors & runtime tables (Wave 5A)
    RT_LL("frame_executable_offset", offsetof(_PyInterpreterFrame, f_executable));
    RT_LL("frame_locals_offset", offsetof(_PyInterpreterFrame, f_locals));
    RT_LL("code_consts_offset", offsetof(PyCodeObject, co_consts));
    RT_LL("code_names_offset", offsetof(PyCodeObject, co_names));
    RT_LL("code_localsplusnames_offset", offsetof(PyCodeObject, co_localsplusnames));
    RT_LL("code_nlocalsplus_offset", offsetof(PyCodeObject, co_nlocalsplus));
    RT_LL("code_flags_offset", offsetof(PyCodeObject, co_flags));
    RT_LL("code_version_offset", offsetof(PyCodeObject, co_version));
    RT_LL("function_qualname_offset", offsetof(PyFunctionObject, func_qualname));
    RT_LL("tstate_exc_info_offset", offsetof(PyThreadState, exc_info));
    RT_LL("exc_item_value_offset", offsetof(_PyErr_StackItem, exc_value));
    RT_LL("exc_item_prev_offset", offsetof(_PyErr_StackItem, previous_item));
    RT_LL("interp_common_consts_offset", offsetof(PyInterpreterState, common_consts));
    RT_LL("type_iter_offset", offsetof(PyTypeObject, tp_iter));
    RT_LL("type_iteritem_offset", offsetof(PyTypeObject, _tp_iteritem));
    RT_LL("type_as_async_offset", offsetof(PyTypeObject, tp_as_async));
    RT_LL("type_call_offset", offsetof(PyTypeObject, tp_call));
    RT_LL("frozendict_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenDict_Type));
    RT_LL("lazy_import_type_addr", reinterpret_cast<uintptr_t>(&PyLazyImport_Type));
    RT_LL("sentinel_type_addr", reinterpret_cast<uintptr_t>(&PySentinel_Type));
    RT_LL("num_common_consts", NUM_COMMON_CONSTANTS);
    RT_LL("monitoring_local_size", sizeof(_Py_LocalMonitors));
    RT_LL("tstate_generator_return_kind_offset", offsetof(_PyThreadStateImpl, generator_return_kind));
    RT_LL("generator_return", _PyThreadStateImpl::GENERATOR_RETURN);
    RT_LL("generator_yield", _PyThreadStateImpl::GENERATOR_YIELD);
    RT_LL("tstate_last_profiled_frame_offset", offsetof(PyThreadState, last_profiled_frame));
    RT_LL("tstate_last_profiled_frame_seq_offset", offsetof(PyThreadState, last_profiled_frame_seq));
    RT_LL("async_aiter_offset", offsetof(PyAsyncMethods, am_aiter));
    RT_LL("async_anext_offset", offsetof(PyAsyncMethods, am_anext));
    RT_LL("wrapper_descr_type_addr", reinterpret_cast<uintptr_t>(&PyWrapperDescr_Type));
    RT_LL("wrapper_descr_owner_offset", offsetof(PyWrapperDescrObject, d_common.d_type));
    RT_LL("baseobject_type_addr", reinterpret_cast<uintptr_t>(&PyBaseObject_Type));
    RT_LL("gen_type_addr", reinterpret_cast<uintptr_t>(&PyGen_Type));
    RT_LL("coro_type_addr", reinterpret_cast<uintptr_t>(&PyCoro_Type));
    RT_LL("float_type_addr", reinterpret_cast<uintptr_t>(&PyFloat_Type));
    RT_LL("type_tp_call_addr", reinterpret_cast<uintptr_t>(PyType_Type.tp_call));
    RT_LL("tpflags_base_exc_subclass", Py_TPFLAGS_BASE_EXC_SUBCLASS);
    RT_LL("make_function_annotate", MAKE_FUNCTION_ANNOTATE);
    RT_LL("co_coro_mask", CO_COROUTINE | CO_ITERABLE_COROUTINE);
    RT_LL("intrinsic_func1_info_size", sizeof(intrinsic_func1_info));
    RT_LL("intrinsic_func1_func_offset", offsetof(intrinsic_func1_info, func));
    RT_LL("conversion_funcs_addr", reinterpret_cast<uintptr_t>(_PyEval_ConversionFuncs));
    RT_LL("intrinsics_unary_addr", reinterpret_cast<uintptr_t>(_PyIntrinsics_UnaryFunctions));
    RT_LL("func_attr_offsets_addr", reinterpret_cast<uintptr_t>(_Py_FunctionAttributeOffsets));
    RT_LL("sizeof_int", sizeof(int));
    RT_LL("sizeof_long", sizeof(long));
    RT_LL("sizeof_longlong", sizeof(long long));
    RT_LL("sizeof_short", sizeof(short));
    RT_LL_S("int_min", INT_MIN);
    RT_LL_S("int_max", INT_MAX);
    RT_LL_S("long_min", LONG_MIN);
    RT_LL_S("long_max", LONG_MAX);
    // Per-thread freelists + ref_tracer
    PyInterpreterState *interp_ll = PyInterpreterState_Get();
    RT_LL("tstate_interp_offset", offsetof(PyThreadState, interp));
    RT_LL("tstate_freelists_floats_offset", offsetof(_PyThreadStateImpl, freelists.floats));
    RT_LL("tstate_freelists_ints_offset", offsetof(_PyThreadStateImpl, freelists.ints));
    RT_LL("tstate_freelists_tuples_offset", offsetof(_PyThreadStateImpl, freelists.tuples));
    RT_LL("tstate_freelists_lists_offset", offsetof(_PyThreadStateImpl, freelists.lists));
    RT_LL("tstate_freelists_dicts_offset", offsetof(_PyThreadStateImpl, freelists.dicts));
    RT_LL("tstate_freelists_slices_offset", offsetof(_PyThreadStateImpl, freelists.slices));
    RT_LL("freelist_size_offset", offsetof(struct _Py_freelist, size));
    RT_LL("freelist_struct_size", sizeof(struct _Py_freelist));
    RT_LL("floats_maxfreelist", Py_floats_MAXFREELIST);
    RT_LL("ints_maxfreelist", Py_ints_MAXFREELIST);
    RT_LL("tuple_maxfreelist", Py_tuple_MAXFREELIST);
    RT_LL("tuple_maxsavesize", PyTuple_MAXSAVESIZE);
    RT_LL("lists_maxfreelist", Py_lists_MAXFREELIST);
    RT_LL("dicts_maxfreelist", Py_dicts_MAXFREELIST);
    {
        PyRef empty_d = PyRef::steal(PyDict_New());
        if (empty_d) {
            RT_LL("dict_empty_keys_addr", reinterpret_cast<uintptr_t>(reinterpret_cast<PyDictObject *>(empty_d.get())->ma_keys));
        }
    }
#if !defined(Py_REF_DEBUG) && !defined(Py_TRACE_REFS) && !defined(Py_STATS)
    RT_LL("freelist_fast_ok", 1);
#else
    RT_LL("freelist_fast_ok", 0);
#endif
    RT_LL("ref_tracer_func_addr", reinterpret_cast<uintptr_t>(&interp_ll->runtime->ref_tracer.tracer_func));
    RT_LL("gc_bits_tracked", _PyGC_BITS_TRACKED);
    // Wave 5: direct calls, frame push, periodic/QSBR, attrs, special methods, for_iter/send, ABC/SGA state
    RT_LL("tstate_current_frame_offset", offsetof(PyThreadState, current_frame));
    RT_LL("tstate_datastack_top_offset", offsetof(PyThreadState, datastack_top));
    RT_LL("tstate_datastack_limit_offset", offsetof(PyThreadState, datastack_limit));
    RT_LL("tstate_eval_breaker_offset", offsetof(PyThreadState, eval_breaker));
    RT_LL("tstate_qsbr_offset", offsetof(_PyThreadStateImpl, qsbr));
    RT_LL("tstate_tlbc_index_offset", offsetof(_PyThreadStateImpl, tlbc_index));
    RT_LL("tstate_refcounts_values_offset", offsetof(_PyThreadStateImpl, refcounts.values));
    RT_LL("tstate_refcounts_size_offset", offsetof(_PyThreadStateImpl, refcounts.size));
    RT_LL("heaptype_unique_id_offset", offsetof(PyHeapTypeObject, unique_id));
    RT_LL("qsbr_seq_offset", offsetof(struct _qsbr_thread_state, seq));
    RT_LL("qsbr_shared_offset", offsetof(struct _qsbr_thread_state, shared));
    RT_LL("qsbr_shared_wr_seq_offset", offsetof(struct _qsbr_shared, wr_seq));
    RT_LL("eval_events_mask", _PY_EVAL_EVENTS_MASK);
    RT_LL("frame_previous_offset", offsetof(_PyInterpreterFrame, previous));
    RT_LL("frame_frame_obj_offset", offsetof(_PyInterpreterFrame, frame_obj));
    RT_LL("frame_instr_ptr_offset", offsetof(_PyInterpreterFrame, instr_ptr));
    RT_LL("frame_tlbc_index_offset", offsetof(_PyInterpreterFrame, tlbc_index));
    RT_LL("frame_return_offset_offset", offsetof(_PyInterpreterFrame, return_offset));
    RT_LL("frame_owner_offset", offsetof(_PyInterpreterFrame, owner));
    RT_LL("frame_visited_offset", offsetof(_PyInterpreterFrame, visited));
    RT_LL("frame_owned_by_thread", FRAME_OWNED_BY_THREAD);
    RT_LL("code_argcount_offset", offsetof(PyCodeObject, co_argcount));
    RT_LL("code_kwonlyargcount_offset", offsetof(PyCodeObject, co_kwonlyargcount));
    RT_LL("code_framesize_offset", offsetof(PyCodeObject, co_framesize));
    RT_LL("code_code_adaptive_offset", offsetof(PyCodeObject, co_code_adaptive));
    RT_LL("code_tlbc_offset", offsetof(PyCodeObject, co_tlbc));
    RT_LL("codearray_size_offset", offsetof(_PyCodeArray, size));
    RT_LL("codearray_entries_offset", offsetof(_PyCodeArray, entries));
    RT_LL("sizeof_codeunit", sizeof(_Py_CODEUNIT));
    RT_LL("co_gen_coro_mask", CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR);
    RT_LL("codestate_code_offset", offsetof(CodeState, code));
    RT_LL("codestate_framesize_offset", offsetof(CodeState, framesize));
    RT_LL("codestate_nlocalsplus_offset", offsetof(CodeState, nlocalsplus));
    RT_LL("async_send_offset", offsetof(PyAsyncMethods, am_send));
    RT_LL("pygen_next", PYGEN_NEXT);
    RT_LL("pygen_return", PYGEN_RETURN);
    RT_LL("gen_not_taken", GEN_NOT_TAKEN);
    RT_LL("special_methods_addr", reinterpret_cast<uintptr_t>(_Py_SpecialMethods));
    RT_LL("special_method_size", sizeof(_Py_SpecialMethod));
    RT_LL("special_method_name_offset", offsetof(_Py_SpecialMethod, name));
    RT_LL("special_method_error_offset", offsetof(_Py_SpecialMethod, error));
    RT_LL("special_method_suggestion_offset", offsetof(_Py_SpecialMethod, error_suggestion));
    RT_LL("attr_inline", ATTR_INLINE);
    RT_LL("attr_slot", ATTR_SLOT);
    RT_LL("attr_dict", ATTR_DICT);
    RT_LL("attr_class", ATTR_CLASS);
    RT_LL("attr_absent", ATTR_ABSENT);
    RT_LL("plan_attr_allow_absent", PLAN_ATTR_ALLOW_ABSENT);
    RT_LL("plan_attr_direct_generic", PLAN_ATTR_DIRECT_GENERIC);
    RT_LL("plan_attr_require_immortal_name", PLAN_ATTR_REQUIRE_IMMORTAL_NAME);
    RT_LL("max_bound", MAX_BOUND);
    RT_LL("object_generic_getattr_addr", reinterpret_cast<uintptr_t>(PyObject_GenericGetAttr));
    RT_LL("abc_sga_state_addr", abc_sga_state_addr());
    RT_LL("abc_sga_meta_offset", offsetof(AbcSgaState, abc_meta));
    RT_LL("abc_sga_meta_ver_offset", offsetof(AbcSgaState, abc_meta_version));
    RT_LL("abc_sga_sga_ver_offset", offsetof(AbcSgaState, sga_version));
    RT_LL("abc_sga_check_offset", offsetof(AbcSgaState, abc_check));
    RT_LL("abc_sga_instcheck_offset", offsetof(AbcSgaState, abc_instcheck_fn));
    RT_LL("abc_sga_subcheck_offset", offsetof(AbcSgaState, abc_subcheck_fn));
    RT_LL("abc_sga_counter_offset", offsetof(AbcSgaState, abc_counter));
    RT_LL("abc_sga_sga_type_offset", offsetof(AbcSgaState, sga_type));
    RT_LL("abc_sga_origin_idx_offset", offsetof(AbcSgaState, sga_origin_idx));
    RT_LL("rt_eval_pushed_frame_known_addr", reinterpret_cast<uintptr_t>(eval_pushed_frame_known));
    RT_LL("rt_make_gen_direct_window_addr", reinterpret_cast<uintptr_t>(make_gen_direct_window));
    RT_LL("rt_make_gen_direct_borrowed_addr", reinterpret_cast<uintptr_t>(make_gen_direct_borrowed));
    RT_LL("rt_gen_resume_addr", reinterpret_cast<uintptr_t>(gen_resume));
    RT_LL("rt_frame_wants_interpreter_addr", reinterpret_cast<uintptr_t>(frame_wants_interpreter));
    RT_LL("rt_diag_attr_misses_addr", reinterpret_cast<uintptr_t>(&diag_attr_misses));
    RT_LL("rt_count_attr_miss_addr", reinterpret_cast<uintptr_t>(count_attr_miss));
    RT_LL("rt_plan_attr_site_addr", reinterpret_cast<uintptr_t>(plan_attr_site));
    RT_LL("rt_plan_attr_site_ex_addr", reinterpret_cast<uintptr_t>(plan_attr_site_ex));
    // Design A per-thread active-code & frameless tracking (reclaim.hh)
    RT_LL("tcs_fast_table_addr", reinterpret_cast<uintptr_t>(tcs_fast_table_addr()));
    RT_LL("tcs_fast_slots", TCS_FAST_SLOTS);
    RT_LL("tcs_get_slow_addr", reinterpret_cast<uintptr_t>(tcs_get_or_init_slow));
    RT_LL("tcs_grow_addr", reinterpret_cast<uintptr_t>(tcs_grow_slots));
    RT_LL("tcs_tstate_offset", offsetof(ThreadCodeState, tstate));
    RT_LL("tcs_slots_offset", offsetof(ThreadCodeState, slots));
    RT_LL("tcs_depth_offset", offsetof(ThreadCodeState, depth));
    RT_LL("tcs_cap_offset", offsetof(ThreadCodeState, cap));
    RT_LL("tcs_fl_state_offset", offsetof(ThreadCodeState, fl_state));
    RT_LL("tcs_fl_depth_mask", TCS_FL_DEPTH_MASK);
    RT_LL("tcs_fl_epoch_shift", TCS_FL_DEPTH_BITS);
#undef RT_LL_S
#undef RT_LL
    return d.release();
}
RT_METHOD(
    get_ll_layout,
    py_get_ll_layout,
    METH_NOARGS,
    PyDoc_STR("Return CPython struct offsets, sizes, and slot addresses for pure-Python MIR intrinsics (paal/llpy).")
);


// What the rote engine (paal/rote) reads of this build beyond get_object_layout: the layout the specialized
// instructions' micro-ops walk - a type's size and dict offset, an instance's inline values, a dict's keys and their
// entries, a function's version - again from offsetof/sizeof against the real headers, never hard-coded.
static PyObject *
py_get_rote_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyRef d = PyRef::steal(PyDict_New());
    if (!d) {
        return nullptr;
    }
#define RT_LAYOUT(name, value) \
    do { \
        if (!dict_set_i64(d.get(), name, static_cast<long long>(value))) { \
            return nullptr; \
        } \
    } while (0)
    // PyTypeObject
    RT_LAYOUT("type_basicsize_offset", offsetof(PyTypeObject, tp_basicsize));
    RT_LAYOUT("type_dictoffset_offset", offsetof(PyTypeObject, tp_dictoffset));
    RT_LAYOUT("type_flags_offset", offsetof(PyTypeObject, tp_flags));
    RT_LAYOUT("type_version_offset", offsetof(PyTypeObject, tp_version_tag));
    RT_LAYOUT("type_iternext_offset", offsetof(PyTypeObject, tp_iternext));
    RT_LAYOUT("type_iteritem_offset", offsetof(PyTypeObject, _tp_iteritem));
    RT_LAYOUT("type_getattro_offset", offsetof(PyTypeObject, tp_getattro));
    RT_LAYOUT("type_as_mapping_offset", offsetof(PyTypeObject, tp_as_mapping));
    RT_LAYOUT("mapping_subscript_offset", offsetof(PyMappingMethods, mp_subscript));
    RT_LAYOUT("mapping_ass_subscript_offset", offsetof(PyMappingMethods, mp_ass_subscript));
    RT_LAYOUT("frozendict_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenDict_Type));
    RT_LAYOUT("lazy_import_type_addr", reinterpret_cast<uintptr_t>(&PyLazyImport_Type));
    RT_LAYOUT("tpflags_managed_dict", Py_TPFLAGS_MANAGED_DICT);
    RT_LAYOUT("tpflags_inline_values", Py_TPFLAGS_INLINE_VALUES);
    RT_LAYOUT("tpflags_heaptype", Py_TPFLAGS_HEAPTYPE);
    RT_LAYOUT("tpflags_method_descriptor", Py_TPFLAGS_METHOD_DESCRIPTOR);
    // an instance's inline values (PyDictValues, placed after the object: _PyObject_InlineValues) and its managed
    // dict pointer (before it: _PyObject_ManagedDictPointer)
    RT_LAYOUT("dictvalues_valid_offset", offsetof(PyDictValues, valid));
    RT_LAYOUT("dictvalues_values_offset", offsetof(PyDictValues, values));
    RT_LAYOUT("managed_dict_offset", MANAGED_DICT_OFFSET);
    // PyDictObject, PyDictKeysObject and its unicode entries (DK_UNICODE_ENTRIES: after dk_indices, which is
    // 1 << dk_log2_index_bytes bytes long)
    RT_LAYOUT("dict_keys_offset", offsetof(PyDictObject, ma_keys));
    RT_LAYOUT("dict_values_offset", offsetof(PyDictObject, ma_values));
    RT_LAYOUT("dict_used_offset", offsetof(PyDictObject, ma_used));
    RT_LAYOUT("dictkeys_version_offset", offsetof(PyDictKeysObject, dk_version));
    RT_LAYOUT("dictkeys_kind_offset", offsetof(PyDictKeysObject, dk_kind));
    RT_LAYOUT("dictkeys_log2_index_bytes_offset", offsetof(PyDictKeysObject, dk_log2_index_bytes));
    RT_LAYOUT("dictkeys_nentries_offset", offsetof(PyDictKeysObject, dk_nentries));
    RT_LAYOUT("dictkeys_indices_offset", offsetof(PyDictKeysObject, dk_indices));
    RT_LAYOUT("dictkeys_kind_unicode", DICT_KEYS_UNICODE);
    RT_LAYOUT("dictkeys_kind_split", DICT_KEYS_SPLIT);
    RT_LAYOUT("unicode_entry_size", sizeof(PyDictUnicodeEntry));
    RT_LAYOUT("unicode_entry_key_offset", offsetof(PyDictUnicodeEntry, me_key));
    RT_LAYOUT("unicode_entry_value_offset", offsetof(PyDictUnicodeEntry, me_value));
    RT_LAYOUT("heaptype_cached_keys_offset", offsetof(PyHeapTypeObject, ht_cached_keys));
    // PyFunctionObject, PyCodeObject
    RT_LAYOUT("function_version_offset", offsetof(PyFunctionObject, func_version));
    // a code object's own monitoring - sys.monitoring.set_local_events - which a body spliced into a caller must
    // step aside for, as a frame of its own would (docs/74): the data, its instrumentation version, and in it the
    // tools by local event
    RT_LAYOUT("code_monitoring_offset", offsetof(PyCodeObject, _co_monitoring));
    RT_LAYOUT("code_instrumentation_version_offset", offsetof(PyCodeObject, _co_instrumentation_version));
    RT_LAYOUT("monitoring_local_tools_offset", offsetof(_PyCoMonitoringData, local_monitors));
    RT_LAYOUT("monitoring_local_size", sizeof(_Py_LocalMonitors));
    RT_LAYOUT("function_code_offset", offsetof(PyFunctionObject, func_code));
    RT_LAYOUT("function_globals_offset", offsetof(PyFunctionObject, func_globals));
    RT_LAYOUT("function_builtins_offset", offsetof(PyFunctionObject, func_builtins));
    RT_LAYOUT("code_argcount_offset", offsetof(PyCodeObject, co_argcount));
    RT_LAYOUT("code_flags_offset", offsetof(PyCodeObject, co_flags));
    RT_LAYOUT("code_framesize_offset", offsetof(PyCodeObject, co_framesize));
    // PyListObject, PyTupleObject, the sequence iterators, PyMemberDescr-style slots
    RT_LAYOUT("list_items_offset", offsetof(PyListObject, ob_item));
    RT_LAYOUT("list_allocated_offset", offsetof(PyListObject, allocated));
    RT_LAYOUT("tuple_items_offset", offsetof(PyTupleObject, ob_item));
    RT_LAYOUT("var_size_offset", offsetof(PyVarObject, ob_size));
    RT_LAYOUT("listiter_seq_offset", offsetof(_PyListIterObject, it_seq));
    RT_LAYOUT("listiter_index_offset", offsetof(_PyListIterObject, it_index));
    RT_LAYOUT("tupleiter_seq_offset", offsetof(_PyTupleIterObject, it_seq));
    RT_LAYOUT("tupleiter_index_offset", offsetof(_PyTupleIterObject, it_index));
    RT_LAYOUT("rangeiter_start_offset", offsetof(_PyRangeIterObject, start));
    RT_LAYOUT("rangeiter_step_offset", offsetof(_PyRangeIterObject, step));
    RT_LAYOUT("rangeiter_len_offset", offsetof(_PyRangeIterObject, len));
    // the module object's dict; a builtin's and a method descriptor's PyMethodDef
    RT_LAYOUT("module_dict_offset", offsetof(PyModuleObject, md_dict));
    RT_LAYOUT("cfunction_ml_offset", offsetof(PyCFunctionObject, m_ml));
    RT_LAYOUT("cfunction_self_offset", offsetof(PyCFunctionObject, m_self));
    RT_LAYOUT("method_descr_method_offset", offsetof(PyMethodDescrObject, d_method));
    RT_LAYOUT("method_descr_type_offset", offsetof(PyMethodDescrObject, d_common.d_type));
    RT_LAYOUT("methoddef_meth_offset", offsetof(PyMethodDef, ml_meth));
    RT_LAYOUT("methoddef_flags_offset", offsetof(PyMethodDef, ml_flags));
    RT_LAYOUT("member_descr_member_offset", offsetof(PyMemberDescrObject, d_member));
    // the thread state and the frame
    RT_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    RT_LAYOUT("tstate_py_recursion_remaining_offset", offsetof(PyThreadState, py_recursion_remaining));
    RT_LAYOUT("tstate_c_stack_soft_limit_offset", offsetof(_PyThreadStateImpl, c_stack_soft_limit));
    RT_LAYOUT("frame_funcobj_offset", offsetof(_PyInterpreterFrame, f_funcobj));
    RT_LAYOUT("frame_globals_offset", offsetof(_PyInterpreterFrame, f_globals));
    RT_LAYOUT("frame_builtins_offset", offsetof(_PyInterpreterFrame, f_builtins));
    // the adaptive counter (pycore_backoff.h): value in the high bits, backoff in the low BACKOFF_BITS; a counter
    // below UNREACHABLE_BACKOFF has run out, one equal to it never does
    RT_LAYOUT("backoff_bits", BACKOFF_BITS);
    RT_LAYOUT("unreachable_backoff", UNREACHABLE_BACKOFF);
    RT_LAYOUT("max_backoff", MAX_BACKOFF);
    RT_LAYOUT("adaptive_warmup_backoff", ADAPTIVE_WARMUP_BACKOFF);
    RT_LAYOUT(
        "longest_backoff",
        restart_backoff_counter(make_backoff_counter(0, MAX_BACKOFF)).value_and_backoff
    );
    // the code state's recompile fuse (rt.hh): the generated code arms it where it hands a frame to the interpreter
    RT_LAYOUT("code_state_native_calls_offset", offsetof(CodeState, native_calls));
    RT_LAYOUT("code_state_tier_up_at_offset", offsetof(CodeState, tier_up_at));
    // unicode: the state byte(s) a compact-ASCII check reads, and the latin-1 singletons
    RT_LAYOUT("unicode_length_offset", offsetof(PyASCIIObject, length));
    RT_LAYOUT("ascii_object_size", sizeof(PyASCIIObject));
    // calls
    RT_LAYOUT("type_vectorcall_offset", offsetof(PyTypeObject, tp_vectorcall));
    RT_LAYOUT("tpflags_type_subclass", Py_TPFLAGS_TYPE_SUBCLASS);
    RT_LAYOUT("tpflags_list_subclass", Py_TPFLAGS_LIST_SUBCLASS);
    RT_LAYOUT("interp_callable_len_offset", offsetof(PyInterpreterState, callable_cache.len));
    RT_LAYOUT("interp_callable_isinstance_offset", offsetof(PyInterpreterState, callable_cache.isinstance));
    RT_LAYOUT("interp_callable_list_append_offset", offsetof(PyInterpreterState, callable_cache.list_append));
    // attributes and globals: the frame's code object (a stackref: _PyFrame_GetCode) and its names (FRAME_CO_NAMES).
    RT_LAYOUT("frame_executable_offset", offsetof(_PyInterpreterFrame, f_executable));
    RT_LAYOUT("code_names_offset", offsetof(PyCodeObject, co_names));
    // data operations
    // an int's tag (pycore_long.h): _PyLong_IsNonNegativeCompact looks past the immortality bit
    RT_LAYOUT("long_immortality_bit_mask", IMMORTALITY_BIT_MASK);
    RT_LAYOUT("long_non_size_bits", NON_SIZE_BITS);
    // a list's item array (listobject.c's _PyListArray, in no header): its capacity is the word before the items
    RT_LAYOUT("list_array_allocated_offset", -static_cast<long long>(sizeof(Py_ssize_t)));
    RT_LAYOUT("set_type_addr", reinterpret_cast<uintptr_t>(&PySet_Type));
    RT_LAYOUT("frozenset_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenSet_Type));
    RT_LAYOUT("slice_type_addr", reinterpret_cast<uintptr_t>(&PySlice_Type));
    // the empty str, and the one-character strs of the ASCII range (_Py_SINGLETON(strings).ascii)
    RT_LAYOUT("empty_str_addr", reinterpret_cast<uintptr_t>(&_Py_STR(empty)));
    RT_LAYOUT("ascii_strings_addr", reinterpret_cast<uintptr_t>(&_Py_SINGLETON(strings).ascii[0]));
    RT_LAYOUT("ascii_strings_stride", sizeof(_Py_SINGLETON(strings).ascii[0]));
    RT_LAYOUT("ascii_strings_count", Py_ARRAY_LENGTH(_Py_SINGLETON(strings).ascii));
    // BINARY_OP_EXTEND's descriptor (pycore_code.h): the guard, action, and operand types its cache entry points to
    RT_LAYOUT("binaryop_descr_guard_offset", offsetof(_PyBinaryOpSpecializationDescr, guard));
    RT_LAYOUT("binaryop_descr_action_offset", offsetof(_PyBinaryOpSpecializationDescr, action));
    RT_LAYOUT("binaryop_descr_lhs_type_offset", offsetof(_PyBinaryOpSpecializationDescr, lhs_type));
    RT_LAYOUT("binaryop_descr_rhs_type_offset", offsetof(_PyBinaryOpSpecializationDescr, rhs_type));
#undef RT_LAYOUT
    return d.release();
}
RT_METHOD(
    get_rote_layout,
    py_get_rote_layout,
    METH_NOARGS,
    PyDoc_STR("Return the layout the rote engine's micro-ops read beyond get_object_layout.")
);


// What a direct entry reads and writes of this build (docs/80), from the real headers: the thread state's data
// stack, depth and current frame; every field of a frame; a function's vectorcall; a code's thread-local bytecode
// table; the code state's words; and the addresses and constants it compares with.
static PyObject *
py_get_entry_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    PyRef d = PyRef::steal(PyDict_New());
    if (!d) {
        return nullptr;
    }
#define RT_LAYOUT(name, value) \
    do { \
        if (!dict_set_u64(d.get(), name, static_cast<unsigned long long>(value))) { \
            return nullptr; \
        } \
    } while (0)
    static_assert(FRAME_OWNED_BY_THREAD == 0, "a thread's frame is owner 0: the entry stores it with return_offset");
    static_assert(
        FRAME_SUSPENDED_YIELD_FROM == FRAME_SUSPENDED + 1,
        "branchless yield state calculation assumes FRAME_SUSPENDED_YIELD_FROM == FRAME_SUSPENDED + 1");
    static_assert(
        offsetof(_PyInterpreterFrame, return_offset) == offsetof(_PyInterpreterFrame, tlbc_index) + 4 &&
        offsetof(_PyInterpreterFrame, localsplus) == offsetof(_PyInterpreterFrame, tlbc_index) + 8,
        "tlbc_index, return_offset, owner and visited are the eight bytes before localsplus"
    );
    RT_LAYOUT("tstate_datastack_top_offset", offsetof(PyThreadState, datastack_top));
    RT_LAYOUT("tstate_datastack_limit_offset", offsetof(PyThreadState, datastack_limit));
    RT_LAYOUT("tstate_py_recursion_remaining_offset", offsetof(PyThreadState, py_recursion_remaining));
    RT_LAYOUT("tstate_c_stack_soft_limit_offset", offsetof(_PyThreadStateImpl, c_stack_soft_limit));
    RT_LAYOUT("tstate_current_frame_offset", offsetof(PyThreadState, current_frame));
    RT_LAYOUT("tstate_tlbc_index_offset", offsetof(_PyThreadStateImpl, tlbc_index));
    RT_LAYOUT("tstate_eval_breaker_offset", offsetof(PyThreadState, eval_breaker));
    RT_LAYOUT("frame_executable_offset", offsetof(_PyInterpreterFrame, f_executable));
    RT_LAYOUT("frame_previous_offset", offsetof(_PyInterpreterFrame, previous));
    RT_LAYOUT("frame_funcobj_offset", offsetof(_PyInterpreterFrame, f_funcobj));
    RT_LAYOUT("frame_globals_offset", offsetof(_PyInterpreterFrame, f_globals));
    RT_LAYOUT("frame_builtins_offset", offsetof(_PyInterpreterFrame, f_builtins));
    RT_LAYOUT("frame_locals_offset", offsetof(_PyInterpreterFrame, f_locals));
    RT_LAYOUT("frame_frame_obj_offset", offsetof(_PyInterpreterFrame, frame_obj));
    RT_LAYOUT("frame_instr_ptr_offset", offsetof(_PyInterpreterFrame, instr_ptr));
    RT_LAYOUT("frame_stackpointer_offset", offsetof(_PyInterpreterFrame, stackpointer));
    RT_LAYOUT("frame_tlbc_index_offset", offsetof(_PyInterpreterFrame, tlbc_index));
    RT_LAYOUT("frame_localsplus_offset", offsetof(_PyInterpreterFrame, localsplus));
    RT_LAYOUT("function_globals_offset", offsetof(PyFunctionObject, func_globals));
    RT_LAYOUT("function_builtins_offset", offsetof(PyFunctionObject, func_builtins));
    RT_LAYOUT("function_vectorcall_offset", offsetof(PyFunctionObject, vectorcall));
    RT_LAYOUT("function_default_vectorcall_addr", reinterpret_cast<uintptr_t>(default_function_vectorcall));
    RT_LAYOUT("function_rt_vectorcall_addr", reinterpret_cast<uintptr_t>(vectorcall_entry));
    RT_LAYOUT("tlbc_size_offset", offsetof(_PyCodeArray, size));
    RT_LAYOUT("tlbc_entries_offset", offsetof(_PyCodeArray, entries));
    RT_LAYOUT("code_state_status_offset", offsetof(CodeState, status));
    RT_LAYOUT("code_state_tier_up_at_offset", offsetof(CodeState, tier_up_at));
    RT_LAYOUT("code_state_direct_offset", offsetof(CodeState, direct));
    RT_LAYOUT("code_state_entry_offset", offsetof(CodeState, entry));
    RT_LAYOUT("code_state_fast_direct_offset", offsetof(CodeState, fast_direct_entry));
    RT_LAYOUT("code_state_fast_gen_offset", offsetof(CodeState, fast_gen_entry));
    RT_LAYOUT("code_state_fast_frameless_offset", offsetof(CodeState, fast_frameless_entry));
    RT_LAYOUT("code_state_fast_unboxed_offset", offsetof(CodeState, fast_unboxed_target));
    RT_LAYOUT("unboxed_target_entry_offset", offsetof(UnboxedTarget, entry));
    RT_LAYOUT("unboxed_target_sig_offset", offsetof(UnboxedTarget, sig));
    RT_LAYOUT("code_state_generation_offset", offsetof(CodeState, generation));
    RT_LAYOUT("code_state_exact_args_offset", offsetof(CodeState, exact_args));
    RT_LAYOUT("code_state_direct_args_offset", offsetof(CodeState, direct_args));
    RT_LAYOUT("code_state_code_offset", offsetof(CodeState, code));
    RT_LAYOUT("code_state_framesize_offset", offsetof(CodeState, framesize));
    RT_LAYOUT("code_state_nlocalsplus_offset", offsetof(CodeState, nlocalsplus));
    // (the stubs - lowering.entries - find a code's state as paal_rt_find_code_state does; the index is reserved
    // at the first install: -1 before it, as a great unsigned number here, which no table is long enough for)
    RT_LAYOUT("code_extra_offset", offsetof(PyCodeObject, co_extra));
    RT_LAYOUT("code_extra_index", static_cast<uint64_t>(extra_index));
    RT_LAYOUT("code_extra_index_addr", reinterpret_cast<uintptr_t>(&extra_index));
    RT_LAYOUT("code_extra_size_offset", offsetof(CodeObjectExtra, ce_size));
    RT_LAYOUT("code_extra_entries_offset", offsetof(CodeObjectExtra, ce_extras));
    RT_LAYOUT("code_bytecode_offset", offsetof(PyCodeObject, co_code_adaptive));
    RT_LAYOUT("code_tlbc_offset", offsetof(PyCodeObject, co_tlbc));
    RT_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    RT_LAYOUT("tstate_exc_info_offset", offsetof(PyThreadState, exc_info));
    RT_LAYOUT("tstate_tid_offset", offsetof(_PyThreadStateImpl, brc) + offsetof(struct _brc_thread_state, tid));
    RT_LAYOUT("interp_monitors_offset", offsetof(PyInterpreterState, monitors));
    RT_LAYOUT("own_monitors_addr", reinterpret_cast<uintptr_t>(&own_monitors));
    RT_LAYOUT("clean_ivers_addr", reinterpret_cast<uintptr_t>(&clean_ivers));
    RT_LAYOUT("gen_type_addr", reinterpret_cast<uintptr_t>(&PyGen_Type));
    RT_LAYOUT("coro_type_addr", reinterpret_cast<uintptr_t>(&PyCoro_Type));
    RT_LAYOUT("gen_frame_state_offset", offsetof(PyGenObject, gi_frame_state));
    RT_LAYOUT("gen_iframe_offset", offsetof(PyGenObject, gi_iframe));
    RT_LAYOUT("gen_exc_state_offset", offsetof(PyGenObject, gi_exc_state));
    RT_LAYOUT("exc_previous_item_offset", offsetof(_PyErr_StackItem, previous_item));
    RT_LAYOUT("stackref_none", PyStackRef_None.bits);
    RT_LAYOUT("yield_tag", YIELD_TAG);
    RT_LAYOUT("yield_from_tag", YIELD_FROM_TAG);
    // (a generator's states as the byte holds them: 0..2 are resumable; 3 is yield-from locked; 4 executing; 5 cleared)
    RT_LAYOUT("frame_created", static_cast<uint8_t>(FRAME_CREATED));
    RT_LAYOUT("frame_suspended", static_cast<uint8_t>(FRAME_SUSPENDED));
    RT_LAYOUT("frame_suspended_yield_from", static_cast<uint8_t>(FRAME_SUSPENDED_YIELD_FROM));
    RT_LAYOUT("frame_suspended_yield_from_locked", static_cast<uint8_t>(FRAME_SUSPENDED_YIELD_FROM_LOCKED));
    RT_LAYOUT("frame_executing", static_cast<uint8_t>(FRAME_EXECUTING));
    RT_LAYOUT("frame_cleared", static_cast<uint8_t>(FRAME_CLEARED));
    RT_LAYOUT("tstate_generator_return_kind_offset", offsetof(_PyThreadStateImpl, generator_return_kind));
    RT_LAYOUT("generator_return", _PyThreadStateImpl::GENERATOR_RETURN);
    RT_LAYOUT("generator_yield", _PyThreadStateImpl::GENERATOR_YIELD);
    RT_LAYOUT("tstate_last_profiled_frame_offset", offsetof(PyThreadState, last_profiled_frame));
    RT_LAYOUT("tstate_last_profiled_frame_seq_offset", offsetof(PyThreadState, last_profiled_frame_seq));
    RT_LAYOUT("monitoring_local_size", sizeof(_Py_LocalMonitors));
    RT_LAYOUT("tstate_datastack_chunk_offset", offsetof(PyThreadState, datastack_chunk));
    RT_LAYOUT("stack_chunk_data_offset", offsetof(_PyStackChunk, data));
    RT_LAYOUT("code_optimized_flags", CO_OPTIMIZED | CO_NEWLOCALS);
    RT_LAYOUT("code_state_ready", CODE_READY);
    RT_LAYOUT("code_state_failed", CODE_FAILED);
    RT_LAYOUT("live_generation_addr", reinterpret_cast<uintptr_t>(&live_generation));
    RT_LAYOUT("deopt_sentinel", reinterpret_cast<uintptr_t>(deopt_sentinel()));
    RT_LAYOUT("stackref_null", PyStackRef_NULL.bits);
    RT_LAYOUT("stackref_tag_refcnt", Py_TAG_REFCNT);
    RT_LAYOUT("stackref_tag_bits", Py_TAG_BITS);
    RT_LAYOUT("generator_flags", CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR);
    // Design A per-thread active-code & frameless tracking (reclaim.hh)
    RT_LAYOUT("tcs_fast_table_addr", reinterpret_cast<uintptr_t>(tcs_fast_table_addr()));
    RT_LAYOUT("tcs_fast_slots", TCS_FAST_SLOTS);
    RT_LAYOUT("tcs_get_slow_addr", reinterpret_cast<uintptr_t>(tcs_get_or_init_slow));
    RT_LAYOUT("tcs_grow_addr", reinterpret_cast<uintptr_t>(tcs_grow_slots));
    RT_LAYOUT("tcs_tstate_offset", offsetof(ThreadCodeState, tstate));
    RT_LAYOUT("tcs_slots_offset", offsetof(ThreadCodeState, slots));
    RT_LAYOUT("tcs_depth_offset", offsetof(ThreadCodeState, depth));
    RT_LAYOUT("tcs_cap_offset", offsetof(ThreadCodeState, cap));
    RT_LAYOUT("tcs_fl_state_offset", offsetof(ThreadCodeState, fl_state));
    RT_LAYOUT("tcs_fl_depth_mask", TCS_FL_DEPTH_MASK);
    RT_LAYOUT("tcs_fl_epoch_shift", TCS_FL_DEPTH_BITS);
#undef RT_LAYOUT
    return d.release();
}
RT_METHOD(
    get_entry_layout,
    py_get_entry_layout,
    METH_NOARGS,
    PyDoc_STR("The offsets and constants a direct entry reads, from this build's headers (docs/80).")
);


// === Bytecode, code metadata & frame-stack inspection ===


// Every copy of a code object's bytecode: the code object's own (co_code_adaptive), then each thread's (co_tlbc) -
// as bytes, read while their threads may be specializing them (a reader gets some mix of before and after, which is
// all the rote engine's snapshot asks: it decides what to compile a fast path for, not what the fast path trusts).
static _Py_CODEUNIT
safe_base_code_unit(PyCodeObject *co, Py_ssize_t i)
{
    // Atomically inspect the raw code unit before delegating to `_Py_GetBaseCodeUnit`: untrusted/malformed synthetic
    // `CodeType` objects can embed raw `ENTER_EXECUTOR` / `INSTRUMENTED_*` bytes (with `co_executors` or
    // `_co_monitoring` NULL -> SIGSEGV inside `_Py_GetBaseCodeUnit`) or reserved/undefined specialized opcodes
    // (tripping `assert(inst.op.code < MIN_SPECIALIZED_OPCODE)` on `--with-assertions` builds).
    const _Py_CODEUNIT *src = _PyCode_CODE(co) + i;
    _Py_CODEUNIT raw;
    raw.cache = _Py_atomic_load_uint16_relaxed(reinterpret_cast<const uint16_t *>(src));
    uint8_t op = raw.op.code;
    if (op < MIN_INSTRUMENTED_OPCODE) {
        uint8_t deopt = _PyOpcode_Deopt[op];
        if (deopt < MIN_SPECIALIZED_OPCODE) {
            raw.op.code = deopt;
        }
        return raw;
    }
    if (op == ENTER_EXECUTOR) {
        _PyExecutorArray *execs = static_cast<_PyExecutorArray *>(
            _Py_atomic_load_ptr_acquire(&co->co_executors)
        );
        if (execs == nullptr || raw.op.arg >= execs->size || execs->executors[raw.op.arg] == nullptr) {
            return raw;
        }
        return _Py_GetBaseCodeUnit(co, static_cast<int>(i));
    }
    if (op > INSTRUMENTED_LINE) {
        return raw;
    }
    _PyCoMonitoringData *mon = static_cast<_PyCoMonitoringData *>(
        _Py_atomic_load_ptr_acquire(&co->_co_monitoring)
    );
    if (mon == nullptr) {
        return raw;
    }
    if (op == INSTRUMENTED_LINE && mon->lines == nullptr) {
        return raw;
    }
    if (op == INSTRUMENTED_INSTRUCTION && mon->per_instruction_opcodes == nullptr) {
        return raw;
    }
    return _Py_GetBaseCodeUnit(co, static_cast<int>(i));
}


static void
copy_opcodes_atomic(PyCodeObject *co, char *dst, const char *src, Py_ssize_t len)
{
    // Read only instruction-head opcodes (written atomically via _Py_atomic_compare_exchange_uint8 in
    // specialize.c / instrumentation.c) and immutable opargs; zero out inline-cache slots (which the owning
    // thread mutates non-atomically via ADVANCE_ADAPTIVE_COUNTER in thread-local bytecode).
    const _Py_CODEUNIT *s = reinterpret_cast<const _Py_CODEUNIT *>(src);
    _Py_CODEUNIT *d = reinterpret_cast<_Py_CODEUNIT *>(dst);
    for (Py_ssize_t i = 0; i < len; i++) {
        uint8_t op = _Py_atomic_load_uint8_relaxed(&s[i].op.code);
        uint8_t base = safe_base_code_unit(co, i).op.code;
        int caches = _PyOpcode_Caches[base];
        d[i].op.code = op;
        d[i].op.arg = s[i].op.arg;
        for (int j = 1; j <= caches && i + j < len; j++) {
            d[i + j].cache = 0;
        }
        i += caches;
    }
}


static void
copy_codeunits_relaxed(char *dst, const char *src, Py_ssize_t nbytes)
{
    const uint16_t *s = reinterpret_cast<const uint16_t *>(src);
    Py_ssize_t nunits = nbytes / static_cast<Py_ssize_t>(sizeof(uint16_t));
    for (Py_ssize_t i = 0; i < nunits; i++) {
        uint16_t v = _Py_atomic_load_uint16_relaxed(&s[i]);
        memcpy(dst + i * static_cast<Py_ssize_t>(sizeof(uint16_t)), &v, sizeof(uint16_t));
    }
}


static PyObject *
code_get_code_atomic(PyCodeObject *co)
{
    // Matches _PyCode_GetCode without CPython's redundant non-atomic memcpy of
    // co_code_adaptive before deopt_code() (which races with concurrent specialization
    // on free-threaded builds). Also avoids populating co->_co_cached on scratch threads.
    _PyCoCached *cached = static_cast<_PyCoCached *>(_Py_atomic_load_ptr_acquire(&co->_co_cached));
    if (cached != nullptr) {
        PyObject *code = static_cast<PyObject *>(_Py_atomic_load_ptr_acquire(&cached->_co_code));
        if (code != nullptr) {
            return Py_NewRef(code);
        }
    }
    Py_ssize_t len = Py_SIZE(co);
    Py_ssize_t nbytes = len * static_cast<Py_ssize_t>(sizeof(_Py_CODEUNIT));
    PyRef b = PyRef::steal(PyBytes_FromStringAndSize(nullptr, nbytes));
    if (!b) {
        return nullptr;
    }
    _Py_CODEUNIT *dst = reinterpret_cast<_Py_CODEUNIT *>(PyBytes_AS_STRING(b.get()));
    for (Py_ssize_t i = 0; i < len; i++) {
        _Py_CODEUNIT inst = safe_base_code_unit(co, i);
        int caches = _PyOpcode_Caches[inst.op.code];
        dst[i] = inst;
        for (int j = 1; j <= caches && i + j < len; j++) {
            dst[i + j].cache = 0;
        }
        i += caches;
    }
    return b.release();
}


static PyObject *
py_get_code_bytes(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    return code_get_code_atomic(reinterpret_cast<PyCodeObject *>(arg));
}
RT_METHOD(
    get_code_bytes,
    py_get_code_bytes,
    METH_O,
    PyDoc_STR("Return deoptimized canonical bytecode bytes for a code object without racing on specialization.")
);


static PyObject *
py_get_bytecode_copies(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    if (nargs < 1 || nargs > 2) {
        PyErr_SetString(PyExc_TypeError, "get_bytecode_copies() takes 1 or 2 arguments");
        return nullptr;
    }
    PyObject *arg = args[0];
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    bool include_caches = false;
    if (nargs == 2) {
        int v = PyObject_IsTrue(args[1]);
        if (v < 0) {
            return nullptr;
        }
        include_caches = (v != 0);
    }
    PyCodeObject *co = reinterpret_cast<PyCodeObject *>(arg);
    Py_ssize_t len = Py_SIZE(co);
    Py_ssize_t nbytes = len * static_cast<Py_ssize_t>(sizeof(_Py_CODEUNIT));
    PyRef copies = PyRef::steal(PyList_New(0));
    if (!copies) {
        return nullptr;
    }
    // (sized before anything is read of them: no allocation, so no pause, between loading the array and its entries)
    Py_ssize_t n = 1;
#ifdef Py_GIL_DISABLED
    Py_BEGIN_CRITICAL_SECTION(co);
    _PyCodeArray *tlbc = co->co_tlbc;
    if (tlbc != nullptr) {
        n = tlbc->size;
    }
    Py_END_CRITICAL_SECTION();
#endif
    for (Py_ssize_t i = 0; i < n; i++) {
        PyRef b = PyRef::steal(PyBytes_FromStringAndSize(nullptr, nbytes));
        if (!b || PyList_Append(copies.get(), b.get()) < 0) {
            return nullptr;
        }
    }
    Py_ssize_t filled = 0;
    char *dst0 = PyBytes_AS_STRING(PyList_GET_ITEM(copies.get(), filled++));
    if (include_caches) {
        copy_codeunits_relaxed(dst0, co->co_code_adaptive, nbytes);
    } else {
        copy_opcodes_atomic(co, dst0, co->co_code_adaptive, len);
    }
#ifdef Py_GIL_DISABLED
    // CPython's `create_tlbc_lock_held` publishes `tlbc->entries[idx] = bc` non-atomically while holding `co`'s
    // critical section (`Objects/codeobject.c`); acquire `Py_BEGIN_CRITICAL_SECTION(co)` here (all output `bytes`
    // buffers are pre-allocated outside so the critical section cannot suspend) to synchronize `co_tlbc` and
    // `tlbc->entries[i]` cleanly against concurrent thread-local bytecode creation.
    Py_BEGIN_CRITICAL_SECTION(co);
    _PyCodeArray *tlbc = co->co_tlbc;
    for (Py_ssize_t i = 1; tlbc != nullptr && i < tlbc->size && filled < n; i++) {
        char *entry = tlbc->entries[i];
        if (entry != nullptr) {
            char *dst = PyBytes_AS_STRING(PyList_GET_ITEM(copies.get(), filled++));
            if (include_caches) {
                copy_codeunits_relaxed(dst, entry, nbytes);
            } else {
                copy_opcodes_atomic(co, dst, entry, len);
            }
        }
    }
    Py_END_CRITICAL_SECTION();
#endif
    if (PyList_SetSlice(copies.get(), filled, n, nullptr) < 0) {  // (the copies not there, or not there any more)
        return nullptr;
    }
    return copies.release();
}
RT_METHOD(
    get_bytecode_copies,
    py_get_bytecode_copies,
    METH_FASTCALL,
    PyDoc_STR("Return every copy of a code object's bytecode (its own, then each thread's), as bytes.")
);


static PyObject *
py_get_code_info(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    PyRef bytecode = PyRef::steal(code_get_code_atomic(code));
    if (!bytecode) {
        return nullptr;
    }
    PyRef varnames = PyRef::steal(PyCode_GetVarnames(code));
    if (!varnames) {
        return nullptr;
    }
    PyRef cellvars = PyRef::steal(PyCode_GetCellvars(code));
    if (!cellvars) {
        return nullptr;
    }
    PyRef freevars = PyRef::steal(PyCode_GetFreevars(code));
    if (!freevars) {
        return nullptr;
    }

    return Py_BuildValue(
        "{"
        "s:O,"  // code
        "s:i,"  // co_argcount
        "s:i,"  // co_posonlyargcount
        "s:i,"  // co_kwonlyargcount
        "s:i,"  // co_nlocals
        "s:i,"  // co_nlocalsplus
        "s:i,"  // co_stacksize
        "s:i,"  // co_flags
        "s:O,"  // bytecode
        "s:O,"  // co_consts
        "s:O,"  // co_names
        "s:O,"  // varnames
        "s:O,"  // cellvars
        "s:O,"  // freevars
        "s:O,"  // co_filename
        "s:O,"  // co_qualname
        "s:i,"  // co_firstlineno
        "s:O"   // co_exceptiontable
        "}",
        "code", code,
        "argcount", code->co_argcount,
        "posonlyargcount", code->co_posonlyargcount,
        "kwonlyargcount", code->co_kwonlyargcount,
        "nlocals", code->co_nlocals,
        "nlocalsplus", code->co_nlocalsplus,
        "stacksize", code->co_stacksize,
        "flags", code->co_flags,
        "bytecode", bytecode.get(),
        "consts", code->co_consts,
        "names", code->co_names,
        "varnames", varnames.get(),
        "cellvars", cellvars.get(),
        "freevars", freevars.get(),
        "filename", code->co_filename,
        "qualname", code->co_qualname,
        "firstlineno", code->co_firstlineno,
        "exceptiontable", code->co_exceptiontable
    );
}
RT_METHOD(
    get_code_info,
    py_get_code_info,
    METH_O,
    PyDoc_STR("Return a stable code-object metadata snapshot.")
);


// A test hook (docs/42): the raw stackref bits of a frame's GC-visible slots - localsplus up to its stackpointer.
static PyObject *
py_get_frame_stack(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyFrame_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a frame object");
        return nullptr;
    }
    _PyInterpreterFrame *f = reinterpret_cast<PyFrameObject *>(arg)->f_frame;
    _PyStackRef *sp = f->stackpointer;
    if (sp == nullptr) {
        return PyTuple_New(0);
    }
    Py_ssize_t n = sp - f->localsplus;
    PyRef out = PyRef::steal(PyTuple_New(n));
    if (!out) {
        return nullptr;
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *v = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(f->localsplus[i].bits));
        if (v == nullptr) {
            return nullptr;
        }
        PyTuple_SET_ITEM(out.get(), i, v);
    }
    return out.release();
}
RT_METHOD(
    get_frame_stack,
    py_get_frame_stack,
    METH_O,
    PyDoc_STR("Return the raw stackref bits of a frame's GC-visible slots (a test hook).")
);


}  // namespace rt
