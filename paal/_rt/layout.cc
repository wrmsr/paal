// Compile-time CPython ABI layout tables, build metadata, code snapshots, and frame-stack inspection.

#include "python.hh"

#include <limits.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#if defined(_Py_THREAD_SANITIZER) || defined(_Py_ADDRESS_SANITIZER)
#include <dlfcn.h>
#endif

#include "arena.hh"
#include "codestate.hh"
#include "eval.hh"
#include "helpers.hh"
#include "layout.hh"
#include "plans.hh"
#include "raii.hh"
#include "rt.hh"
#include "structs.hh"
#include "watches.hh"

#include "cpython/longintrepr.h"              // PyLongObject layout + _PyLong_SIGN_MASK/_NON_SIZE_BITS
#include "cpython/sentinelobject.h"           // PySentinel_Type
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


static inline bool
paal_dict_set_u64(PyObject *d, const char *name, unsigned long long value)
{
    paal::PyRef v = paal::PyRef::steal(PyLong_FromUnsignedLongLong(value));
    return v && PyDict_SetItemString(d, name, v.get()) == 0;
}


static inline bool
paal_dict_set_i64(PyObject *d, const char *name, long long value)
{
    paal::PyRef v = paal::PyRef::steal(PyLong_FromLongLong(value));
    return v && PyDict_SetItemString(d, name, v.get()) == 0;
}


// === Platform & build info ===


static const char *
paal_rt_platform()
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
paal_rt_machine()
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
paal_rt_supports_execmem()
{
#if (defined(__APPLE__) && defined(__MACH__) && (defined(__aarch64__) || defined(_M_ARM64))) || \
        (defined(__linux__) && defined(__aarch64__))
    return true;
#else
    return false;
#endif
}


PyObject *
paal_rt_get_build_info(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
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

    return Py_BuildValue(
        "{s:s,s:s,s:O,s:s,s:s,s:O,s:s,s:s,s:k,s:O,s:O}",
        "python_version", Py_GetVersion(),
        "python_platform", Py_GetPlatform(),
        "py_gil_disabled", Py_True,  // always - python.hh refuses to build otherwise
        "platform", paal_rt_platform(),
        "machine", paal_rt_machine(),
        "supports_execmem", paal_rt_supports_execmem() ? Py_True : Py_False,
        "internal_api", "cpython-3.15",
        "pinned_python_version", PAAL_PY_VERSION,
        "pinned_python_hexversion", static_cast<unsigned long>(PAAL_PY_VERSION_HEX),
        "tsan", tsan,
        "asan", asan
    );
}


PyObject *
paal_rt_get_tsan_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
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


PyObject *
paal_rt_get_asan_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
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


// === Scalar & sentinel layouts ===


// The PyLongObject memory layout for this build, so the int-unbox fast path can read tag/digit and test compactness by
// baked-in offsets/constants (never hard-coded - free-threaded PyObject_HEAD differs from the default build). A compact
// int has (a->lv_tag | b->lv_tag) < both_compact_limit; its value is (1 - (lv_tag & sign_mask)) * ob_digit[0].
PyObject *
paal_rt_get_long_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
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


// PyFloatObject layout for this build: ob_fval (a C double) offset + PyFloat_Type's address, for the float-unbox fast
// path. A float has no "compact" concept - every float unboxes directly (loadd) into an FP register.
PyObject *
paal_rt_get_float_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    return Py_BuildValue(
        "{s:n,s:n}",
        "fval_offset", static_cast<Py_ssize_t>(offsetof(PyFloatObject, ob_fval)),
        "float_type_addr", static_cast<Py_ssize_t>(reinterpret_cast<uintptr_t>(&PyFloat_Type))
    );
}


// The bits a generator's native code sets in the value it yields (see paal_rt_finish_yield): (yield, yield from).
// An object's address has its low three bits clear on every platform - and no more than those (docs/57).
PyObject *
paal_rt_get_yield_tags(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    static_assert(alignof(PyObject) >= 8, "the yield tags are bits 1 and 2 of an object's address");
    return Py_BuildValue(
        "(KK)",
         static_cast<unsigned long long>(PAAL_YIELD_TAG),
         static_cast<unsigned long long>(PAAL_YIELD_FROM_TAG)
     );
}


// The address of the deopt sentinel (see PAAL_DEOPT_SENTINEL) - the generated code returns it to bail to the
// interpreter, and the eval-frame hook recognizes it. Baked into the generated code at compile time.
PyObject *
paal_rt_get_deopt_sentinel(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    return PyLong_FromVoidPtr(PAAL_DEOPT_SENTINEL);
}


// PyTypeObject layout for the method-call inline cache: tp_version_tag's offset (the runtime guard reads a baked type's
// version and deopts on a mismatch - reassigning a method / changing the MRO bumps it) and the managed-dict flag bit
// (the compile-time resolver only caches methods on dict-less types, where no instance attribute can shadow them).
PyObject *
paal_rt_get_type_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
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


// === Core object, llpy, rote & direct-entry layout tables ===


// Everything the inlined CPython internals (paal/cpy) need to replace the stackref / refcount / frame shims with
// plain loads, stores and compares (docs/38): the free-threaded PyObject header's biased-refcount fields, the
// _PyStackRef tag encoding, and the _PyInterpreterFrame fields the generated code maintains. All baked in at compile
// time - never hard-coded, so a layout change on a pin bump shows up here rather than as a silent miscompile.
PyObject *
paal_rt_get_object_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    paal::PyRef d = paal::PyRef::steal(PyDict_New());
    if (!d) {
        return nullptr;
    }
#define PAAL_LAYOUT(name, value) \
    do { \
        if (!paal_dict_set_u64(d.get(), name, static_cast<unsigned long long>(value))) { \
            return nullptr; \
        } \
    } while (0)
    // PyObject header (free-threaded): ob_tid is the owning thread's _Py_ThreadId(); ob_ref_local is the owner's
    // non-atomic count (UINT32_MAX = immortal); ob_ref_shared is everyone else's (atomic, shifted).
    PAAL_LAYOUT("ob_tid_offset", offsetof(PyObject, ob_tid));
    PAAL_LAYOUT("ob_ref_local_offset", offsetof(PyObject, ob_ref_local));
    PAAL_LAYOUT("ob_ref_shared_offset", offsetof(PyObject, ob_ref_shared));
    PAAL_LAYOUT("ob_gc_bits_offset", offsetof(PyObject, ob_gc_bits));
    PAAL_LAYOUT("ob_type_offset", offsetof(PyObject, ob_type));
    PAAL_LAYOUT("immortal_refcnt_local", _Py_IMMORTAL_REFCNT_LOCAL);
    PAAL_LAYOUT("gc_bits_deferred", _PyGC_BITS_DEFERRED);
    // _PyStackRef: bit 0 set (Py_TAG_REFCNT) = borrowed/deferred/immortal/NULL/tagged-int (closing is a no-op).
    static_assert(sizeof(_Py_LocalMonitors) == 16, "_Py_LocalMonitors layout changed");
    static_assert(offsetof(PyFrozenDictObject, ob_base) == 0, "PyFrozenDictObject must begin with PyDictObject");
    PAAL_LAYOUT("stackref_tag_bits", Py_TAG_BITS);
    PAAL_LAYOUT("stackref_tag_refcnt", Py_TAG_REFCNT);
    PAAL_LAYOUT("stackref_null", PyStackRef_NULL.bits);
    PAAL_LAYOUT("stackref_error", PyStackRef_ERROR.bits);
    PAAL_LAYOUT("stackref_size", sizeof(_PyStackRef));
    // tagged ints (PyStackRef_TagInt: the exception unwinder's `lasti`): i encodes as int_tag + i * int_scale
    PAAL_LAYOUT("stackref_int_tag", PyStackRef_TagInt(0).bits);
    PAAL_LAYOUT("stackref_int_scale", PyStackRef_TagInt(1).bits - PyStackRef_TagInt(0).bits);
    // _PyInterpreterFrame
    PAAL_LAYOUT("frame_localsplus_offset", offsetof(_PyInterpreterFrame, localsplus));
    PAAL_LAYOUT("frame_stackpointer_offset", offsetof(_PyInterpreterFrame, stackpointer));
    PAAL_LAYOUT("frame_instr_ptr_offset", offsetof(_PyInterpreterFrame, instr_ptr));
    PAAL_LAYOUT("frame_funcobj_offset", offsetof(_PyInterpreterFrame, f_funcobj));
    PAAL_LAYOUT("cell_ref_offset", offsetof(PyCellObject, ob_ref));
    PAAL_LAYOUT("frame_frame_obj_offset", offsetof(_PyInterpreterFrame, frame_obj));
    PAAL_LAYOUT("codeunit_size", sizeof(_Py_CODEUNIT));
    // the eval breaker (the back-edge check reads it inline; any of these bits set means pending work)
    PAAL_LAYOUT("tstate_eval_breaker_offset", offsetof(PyThreadState, eval_breaker));
    PAAL_LAYOUT("eval_events_mask", _PY_EVAL_EVENTS_MASK);
    // heap types' shared instance-dict keys, and their version (the method cache's shadowing guard)
    PAAL_LAYOUT("heaptype_cached_keys_offset", offsetof(PyHeapTypeObject, ht_cached_keys));
    PAAL_LAYOUT("dictkeys_version_offset", offsetof(PyDictKeysObject, dk_version));
    // LOAD_GLOBAL's inline cache (docs/42): the frame's globals/builtins, a dict's keys, the exact dict type, and the
    // GC bit that makes a dict free its old keys through QSBR (so a lock-free reader may hold them)
    PAAL_LAYOUT("frame_globals_offset", offsetof(_PyInterpreterFrame, f_globals));
    PAAL_LAYOUT("frame_builtins_offset", offsetof(_PyInterpreterFrame, f_builtins));
    PAAL_LAYOUT("dict_keys_offset", offsetof(PyDictObject, ma_keys));
    PAAL_LAYOUT("dict_type_addr", reinterpret_cast<uintptr_t>(&PyDict_Type));
    PAAL_LAYOUT("frozendict_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenDict_Type));
    PAAL_LAYOUT("lazy_import_type_addr", reinterpret_cast<uintptr_t>(&PyLazyImport_Type));
    PAAL_LAYOUT("sentinel_type_addr", reinterpret_cast<uintptr_t>(&PySentinel_Type));
    PAAL_LAYOUT("bytes_type_addr", reinterpret_cast<uintptr_t>(&PyBytes_Type));
    PAAL_LAYOUT("bytearray_type_addr", reinterpret_cast<uintptr_t>(&PyByteArray_Type));
    PAAL_LAYOUT("dict_used_offset", offsetof(PyDictObject, ma_used));
    PAAL_LAYOUT("set_used_offset", offsetof(PySetObject, used));
    PAAL_LAYOUT("gc_bits_shared", _PyGC_BITS_SHARED);
    // a plain function's code (CALL-site callee feedback and the inlined-call guard, docs/43)
    PAAL_LAYOUT("function_type_addr", reinterpret_cast<uintptr_t>(&PyFunction_Type));
    PAAL_LAYOUT("weakref_type_addr", reinterpret_cast<uintptr_t>(&_PyWeakref_RefType));  // weakref.ref exactly (docs/53)
    PAAL_LAYOUT("builtin_function_type_addr", reinterpret_cast<uintptr_t>(&PyCFunction_Type));
    PAAL_LAYOUT("method_type_addr", reinterpret_cast<uintptr_t>(&PyMethod_Type));
    PAAL_LAYOUT("method_func_offset", offsetof(PyMethodObject, im_func));
    PAAL_LAYOUT("method_self_offset", offsetof(PyMethodObject, im_self));
    // C callables called directly from generated code (docs/54): a builtin function or bound builtin method
    // (PyCFunctionObject), a method descriptor (PyMethodDescrObject), their PyMethodDef's function and flags, and the
    // C-stack soft limit the METH_O / METH_NOARGS shapes check as CPython's CALL_BUILTIN_O does
    PAAL_LAYOUT("method_descr_type_addr", reinterpret_cast<uintptr_t>(&PyMethodDescr_Type));
    PAAL_LAYOUT("cmethod_type_addr", reinterpret_cast<uintptr_t>(&PyCMethod_Type));
    PAAL_LAYOUT("cmethod_class_offset", offsetof(PyCMethodObject, mm_class));
    PAAL_LAYOUT("cfunction_ml_offset", offsetof(PyCFunctionObject, m_ml));
    PAAL_LAYOUT("cfunction_self_offset", offsetof(PyCFunctionObject, m_self));
    PAAL_LAYOUT("method_descr_method_offset", offsetof(PyMethodDescrObject, d_method));
    PAAL_LAYOUT("method_descr_type_offset", offsetof(PyMethodDescrObject, d_common.d_type));
    PAAL_LAYOUT("methoddef_meth_offset", offsetof(PyMethodDef, ml_meth));
    PAAL_LAYOUT("methoddef_flags_offset", offsetof(PyMethodDef, ml_flags));
    PAAL_LAYOUT("tstate_c_stack_soft_limit_offset", offsetof(_PyThreadStateImpl, c_stack_soft_limit));
    PAAL_LAYOUT("meth_o", METH_O);
    PAAL_LAYOUT("meth_noargs", METH_NOARGS);
    PAAL_LAYOUT("meth_fastcall", METH_FASTCALL);
    PAAL_LAYOUT("meth_keywords", METH_KEYWORDS);
    PAAL_LAYOUT("meth_method", METH_METHOD);
    PAAL_LAYOUT("function_code_offset", offsetof(PyFunctionObject, func_code));
    PAAL_LAYOUT("function_globals_offset", offsetof(PyFunctionObject, func_globals));
    PAAL_LAYOUT("function_defaults_offset", offsetof(PyFunctionObject, func_defaults));
    PAAL_LAYOUT("function_kwdefaults_offset", offsetof(PyFunctionObject, func_kwdefaults));
    PAAL_LAYOUT("function_closure_offset", offsetof(PyFunctionObject, func_closure));
    PAAL_LAYOUT("function_builtins_offset", offsetof(PyFunctionObject, func_builtins));
    PAAL_LAYOUT("function_version_offset", offsetof(PyFunctionObject, func_version));
    // a code object's own monitoring - sys.monitoring.set_local_events - which a body spliced into a caller must
    // step aside for, as a frame of its own would (docs/74): the data, and in it the tools by local event
    PAAL_LAYOUT("code_monitoring_offset", offsetof(PyCodeObject, _co_monitoring));
    PAAL_LAYOUT("monitoring_local_tools_offset", offsetof(_PyCoMonitoringData, local_monitors));
    PAAL_LAYOUT("monitoring_local_size", sizeof(_Py_LocalMonitors));
    PAAL_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    PAAL_LAYOUT("interp_monitoring_tool_names_offset", offsetof(PyInterpreterState, monitoring_tool_names));
    PAAL_LAYOUT("own_monitors_addr", reinterpret_cast<uintptr_t>(&paal_rt_own_monitors));
    PAAL_LAYOUT("type_type_addr", reinterpret_cast<uintptr_t>(&PyType_Type));
    PAAL_LAYOUT("super_type_addr", reinterpret_cast<uintptr_t>(&PySuper_Type));  // LOAD_SUPER_ATTR's guard (docs/54)
    PAAL_LAYOUT("module_type_addr", reinterpret_cast<uintptr_t>(&PyModule_Type));
    PAAL_LAYOUT("module_dict_offset", offsetof(PyModuleObject, md_dict));
    // FOR_ITER over a list, tuple or range iterator, inline (docs/43)
    PAAL_LAYOUT("listiter_type_addr", reinterpret_cast<uintptr_t>(&PyListIter_Type));
    PAAL_LAYOUT("tupleiter_type_addr", reinterpret_cast<uintptr_t>(&PyTupleIter_Type));
    PAAL_LAYOUT("rangeiter_type_addr", reinterpret_cast<uintptr_t>(&PyRangeIter_Type));
    PAAL_LAYOUT("seqiter_index_offset", offsetof(_PyListIterObject, it_index));
    PAAL_LAYOUT("seqiter_seq_offset", offsetof(_PyListIterObject, it_seq));
    PAAL_LAYOUT("tupleiter_index_offset", offsetof(_PyTupleIterObject, it_index));
    PAAL_LAYOUT("tupleiter_seq_offset", offsetof(_PyTupleIterObject, it_seq));
    PAAL_LAYOUT("rangeiter_start_offset", offsetof(_PyRangeIterObject, start));
    PAAL_LAYOUT("rangeiter_step_offset", offsetof(_PyRangeIterObject, step));
    PAAL_LAYOUT("rangeiter_len_offset", offsetof(_PyRangeIterObject, len));
    PAAL_LAYOUT("var_size_offset", offsetof(PyVarObject, ob_size));
    PAAL_LAYOUT("list_items_offset", offsetof(PyListObject, ob_item));
    PAAL_LAYOUT("tuple_items_offset", offsetof(PyTupleObject, ob_item));
    PAAL_LAYOUT("tuple_type_addr", reinterpret_cast<uintptr_t>(&PyTuple_Type));
    // TO_BOOL's specializations (docs/43)
    PAAL_LAYOUT("bool_type_addr", reinterpret_cast<uintptr_t>(&PyBool_Type));
    PAAL_LAYOUT("none_type_addr", reinterpret_cast<uintptr_t>(Py_TYPE(Py_None)));
    PAAL_LAYOUT("unicode_type_addr", reinterpret_cast<uintptr_t>(&PyUnicode_Type));
    PAAL_LAYOUT("list_type_addr", reinterpret_cast<uintptr_t>(&PyList_Type));
    PAAL_LAYOUT("tp_richcompare_offset", offsetof(PyTypeObject, tp_richcompare));
    PAAL_LAYOUT("object_richcompare_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_richcompare));
    PAAL_LAYOUT("unicode_length_offset", offsetof(PyASCIIObject, length));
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
        PAAL_LAYOUT("unicode_state_offset", offsetof(PyASCIIObject, state));
        PAAL_LAYOUT("unicode_compact_ascii_mask", compact_ascii_mask);
        PAAL_LAYOUT("unicode_compact_ascii_value", compact_ascii_val);
        PAAL_LAYOUT("ascii_object_size", sizeof(PyASCIIObject));
        PAAL_LAYOUT("ascii_strings_addr", reinterpret_cast<uintptr_t>(&_Py_SINGLETON(strings).ascii[0]));
        PAAL_LAYOUT("ascii_strings_stride", sizeof(_Py_SINGLETON(strings).ascii[0]));
    }
    PAAL_LAYOUT("long_sign_mask", _PyLong_SIGN_MASK);
    PAAL_LAYOUT("long_sign_zero", 1);  // pycore_long.h's SIGN_ZERO (lv_tag's low bits: 0 positive, 1 zero, 2 negative)
    // the statically allocated small ints: LOAD_SMALL_INT's value is a compile-time constant address
    PAAL_LAYOUT("small_int_zero_addr", reinterpret_cast<uintptr_t>(&_PyLong_SMALL_INTS[_PY_NSMALLNEGINTS]));
    PAAL_LAYOUT("small_int_stride", sizeof(_PyLong_SMALL_INTS[0]));
    PAAL_LAYOUT("small_int_neg_count", _PY_NSMALLNEGINTS);
    PAAL_LAYOUT("small_int_pos_count", _PY_NSMALLPOSINTS);
#undef PAAL_LAYOUT
    return d.release();
}


// Static CPython struct offsets, sizes, flags, and slot-table addresses for pure-Python MIR intrinsics (paal/llpy):
// computed strictly via offsetof/sizeof against the real 3.15 headers so nothing is hard-coded.
PyObject *
paal_rt_get_ll_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *st_ll = paal_rt_get_state(module);
    if (st_ll == nullptr) {
        return nullptr;
    }
    paal::PyRef d = paal::PyRef::steal(PyDict_New());
    if (!d) {
        return nullptr;
    }
#define PAAL_LL(name, value) \
    do { \
        if (!paal_dict_set_u64(d.get(), name, static_cast<unsigned long long>(value))) { \
            return nullptr; \
        } \
    } while (0)
#define PAAL_LL_S(name, value) \
    do { \
        if (!paal_dict_set_i64(d.get(), name, static_cast<long long>(value))) { \
            return nullptr; \
        } \
    } while (0)
    // PyObject / mutex / critical sections
    PAAL_LL("ob_mutex_offset", offsetof(PyObject, ob_mutex));
    PAAL_LL("critical_section_size", sizeof(PyCriticalSection));
    PAAL_LL("none_addr", reinterpret_cast<uintptr_t>(Py_None));
    PAAL_LL("true_addr", reinterpret_cast<uintptr_t>(Py_True));
    PAAL_LL("false_addr", reinterpret_cast<uintptr_t>(Py_False));
    PAAL_LL("not_implemented_addr", reinterpret_cast<uintptr_t>(Py_NotImplemented));
    // Builtin types
    PAAL_LL("set_type_addr", reinterpret_cast<uintptr_t>(&PySet_Type));
    PAAL_LL("frozenset_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenSet_Type));
    PAAL_LL("complex_type_addr", reinterpret_cast<uintptr_t>(&PyComplex_Type));
    PAAL_LL("range_type_addr", reinterpret_cast<uintptr_t>(&PyRange_Type));
    PAAL_LL("enum_type_addr", reinterpret_cast<uintptr_t>(&PyEnum_Type));
    PAAL_LL("reversed_type_addr", reinterpret_cast<uintptr_t>(&PyReversed_Type));
    PAAL_LL("memoryview_type_addr", reinterpret_cast<uintptr_t>(&PyMemoryView_Type));
    // PyTypeObject / slot tables
    PAAL_LL("type_flags_offset", offsetof(PyTypeObject, tp_flags));
    PAAL_LL("type_as_number_offset", offsetof(PyTypeObject, tp_as_number));
    PAAL_LL("type_as_sequence_offset", offsetof(PyTypeObject, tp_as_sequence));
    PAAL_LL("type_alloc_offset", offsetof(PyTypeObject, tp_alloc));
    PAAL_LL("type_dealloc_offset", offsetof(PyTypeObject, tp_dealloc));
    PAAL_LL("type_finalize_offset", offsetof(PyTypeObject, tp_finalize));
    PAAL_LL("type_base_offset", offsetof(PyTypeObject, tp_base));
    PAAL_LL("struct_dealloc_pod_addr", paal_struct_dealloc_pod_addr());
    PAAL_LL("type_basicsize_offset", offsetof(PyTypeObject, tp_basicsize));
    PAAL_LL("type_hash_offset", offsetof(PyTypeObject, tp_hash));
    PAAL_LL("type_richcompare_offset", offsetof(PyTypeObject, tp_richcompare));
    PAAL_LL("type_name_offset", offsetof(PyTypeObject, tp_name));
    PAAL_LL("tpflags_long_subclass", Py_TPFLAGS_LONG_SUBCLASS);
    PAAL_LL("tpflags_type_subclass", Py_TPFLAGS_TYPE_SUBCLASS);
    PAAL_LL("tpflags_have_gc", Py_TPFLAGS_HAVE_GC);
    PAAL_LL("nb_add_offset", offsetof(PyNumberMethods, nb_add));
    PAAL_LL("nb_subtract_offset", offsetof(PyNumberMethods, nb_subtract));
    PAAL_LL("nb_multiply_offset", offsetof(PyNumberMethods, nb_multiply));
    PAAL_LL("nb_floor_divide_offset", offsetof(PyNumberMethods, nb_floor_divide));
    PAAL_LL("nb_remainder_offset", offsetof(PyNumberMethods, nb_remainder));
    PAAL_LL("nb_and_offset", offsetof(PyNumberMethods, nb_and));
    PAAL_LL("nb_or_offset", offsetof(PyNumberMethods, nb_or));
    PAAL_LL("nb_xor_offset", offsetof(PyNumberMethods, nb_xor));
    PAAL_LL("nb_lshift_offset", offsetof(PyNumberMethods, nb_lshift));
    PAAL_LL("nb_rshift_offset", offsetof(PyNumberMethods, nb_rshift));
    PAAL_LL("nb_negative_offset", offsetof(PyNumberMethods, nb_negative));
    PAAL_LL("nb_invert_offset", offsetof(PyNumberMethods, nb_invert));
    PAAL_LL("nb_index_offset", offsetof(PyNumberMethods, nb_index));
    PAAL_LL("nb_inplace_xor_offset", offsetof(PyNumberMethods, nb_inplace_xor));
    PAAL_LL("sq_length_offset", offsetof(PySequenceMethods, sq_length));
    PAAL_LL("sq_repeat_offset", offsetof(PySequenceMethods, sq_repeat));
    PAAL_LL("long_tp_as_number_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_as_number));
    PAAL_LL("long_tp_richcompare_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_richcompare));
    PAAL_LL("long_tp_hash_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_hash));
    PAAL_LL("long_nb_index_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_as_number->nb_index));
    PAAL_LL("baseobject_tp_hash_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_hash));
    PAAL_LL("baseobject_tp_richcompare_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_richcompare));
    PAAL_LL("type_tp_hash_addr", reinterpret_cast<uintptr_t>(PyType_Type.tp_hash));
    PAAL_LL("type_tp_richcompare_addr", reinterpret_cast<uintptr_t>(PyType_Type.tp_richcompare));
    PAAL_LL("tuple_tp_hash_addr", reinterpret_cast<uintptr_t>(PyTuple_Type.tp_hash));
    PAAL_LL("list_sq_repeat_addr", reinterpret_cast<uintptr_t>(PyList_Type.tp_as_sequence->sq_repeat));
    PAAL_LL("set_nb_xor_addr", reinterpret_cast<uintptr_t>(PySet_Type.tp_as_number->nb_xor));
    PAAL_LL("set_nb_inplace_xor_addr", reinterpret_cast<uintptr_t>(PySet_Type.tp_as_number->nb_inplace_xor));
    // PyLongObject
    PAAL_LL("long_shift", PyLong_SHIFT);
    PAAL_LL("long_non_size_bits", _PyLong_NON_SIZE_BITS);
    // PyBytesObject & PyUnicodeObject
    PAAL_LL("bytes_sval_offset", offsetof(PyBytesObject, ob_sval));
    PAAL_LL("unicode_hash_offset", offsetof(PyASCIIObject, hash));
    PAAL_LL("unicode_compact_size", sizeof(PyCompactUnicodeObject));
    PAAL_LL("unicode_data_offset", offsetof(PyUnicodeObject, data.any));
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
        PAAL_LL("unicode_kind_mask", km);
        PAAL_LL("unicode_kind_1byte", k1);
        PAAL_LL("unicode_kind_2byte", k2);
        PAAL_LL("unicode_kind_4byte", k4);
        PAAL_LL("unicode_compact_bit", cb);
        PAAL_LL("unicode_ascii_bit", ab);
    }
    // PyDictObject / PyDictKeysObject / PyDictValues / entries
    PAAL_LL("dict_values_offset", offsetof(PyDictObject, ma_values));
    PAAL_LL("dict_watcher_tag_offset", offsetof(PyDictObject, _ma_watcher_tag));
    PAAL_LL("dict_watcher_mask", DICT_WATCHER_MASK);
    PAAL_LL("dictkeys_refcnt_offset", offsetof(PyDictKeysObject, dk_refcnt));
    PAAL_LL("dictkeys_log2_size_offset", offsetof(PyDictKeysObject, dk_log2_size));
    PAAL_LL("dictkeys_log2_index_bytes_offset", offsetof(PyDictKeysObject, dk_log2_index_bytes));
    PAAL_LL("dictkeys_kind_offset", offsetof(PyDictKeysObject, dk_kind));
    PAAL_LL("dictkeys_usable_offset", offsetof(PyDictKeysObject, dk_usable));
    PAAL_LL("dictkeys_nentries_offset", offsetof(PyDictKeysObject, dk_nentries));
    PAAL_LL("dictkeys_indices_offset", offsetof(PyDictKeysObject, dk_indices));
    PAAL_LL("dict_keys_general", DICT_KEYS_GENERAL);
    PAAL_LL("dict_keys_unicode", DICT_KEYS_UNICODE);
    PAAL_LL("dict_keys_split", DICT_KEYS_SPLIT);
    PAAL_LL_S("dkix_empty", DKIX_EMPTY);
    PAAL_LL_S("dkix_dummy", DKIX_DUMMY);
    PAAL_LL("dict_key_entry_size", sizeof(PyDictKeyEntry));
    PAAL_LL("dict_key_entry_hash_offset", offsetof(PyDictKeyEntry, me_hash));
    PAAL_LL("dict_key_entry_key_offset", offsetof(PyDictKeyEntry, me_key));
    PAAL_LL("dict_key_entry_value_offset", offsetof(PyDictKeyEntry, me_value));
    PAAL_LL("dict_unicode_entry_size", sizeof(PyDictUnicodeEntry));
    PAAL_LL("dict_unicode_entry_key_offset", offsetof(PyDictUnicodeEntry, me_key));
    PAAL_LL("dict_unicode_entry_value_offset", offsetof(PyDictUnicodeEntry, me_value));
    PAAL_LL("dictvalues_capacity_offset", offsetof(PyDictValues, capacity));
    PAAL_LL("dictvalues_size_offset", offsetof(PyDictValues, size));
    PAAL_LL("dictvalues_valid_offset", offsetof(PyDictValues, valid));
    PAAL_LL("dictvalues_values_offset", offsetof(PyDictValues, values));
    PAAL_LL_S("managed_dict_offset", MANAGED_DICT_OFFSET);
    // PySetObject / setentry
    PAAL_LL("set_fill_offset", offsetof(PySetObject, fill));
    PAAL_LL("set_mask_offset", offsetof(PySetObject, mask));
    PAAL_LL("set_table_offset", offsetof(PySetObject, table));
    PAAL_LL("setentry_size", sizeof(setentry));
    PAAL_LL("setentry_key_offset", offsetof(setentry, key));
    PAAL_LL("setentry_hash_offset", offsetof(setentry, hash));
    PAAL_LL("set_dummy_addr", reinterpret_cast<uintptr_t>(_PySet_Dummy));
    // Py_buffer & PyMemoryViewObject
    PAAL_LL("pybuffer_size", sizeof(Py_buffer));
    PAAL_LL("pybuffer_buf_offset", offsetof(Py_buffer, buf));
    PAAL_LL("pybuffer_len_offset", offsetof(Py_buffer, len));
    PAAL_LL("pybuffer_itemsize_offset", offsetof(Py_buffer, itemsize));
    PAAL_LL("pybuffer_readonly_offset", offsetof(Py_buffer, readonly));
    PAAL_LL("pybuffer_ndim_offset", offsetof(Py_buffer, ndim));
    PAAL_LL("pybuffer_format_offset", offsetof(Py_buffer, format));
    PAAL_LL("pybuf_format", PyBUF_FORMAT);
    PAAL_LL("pybuf_writable", PyBUF_WRITABLE);
    PAAL_LL("memoryview_flags_offset", offsetof(PyMemoryViewObject, flags));
    PAAL_LL("memoryview_released_flag", _Py_MEMORYVIEW_RELEASED);
    PAAL_LL("memoryview_ndim_offset", offsetof(PyMemoryViewObject, view.ndim));
    PAAL_LL("memoryview_shape_offset", offsetof(PyMemoryViewObject, view.shape));
    PAAL_LL("list_allocated_offset", offsetof(PyListObject, allocated));
    PAAL_LL("tuple_hash_offset", offsetof(PyTupleObject, ob_hash));
    // Frames, codes, functions, thread/exception state, descriptors & runtime tables (Wave 5A)
    PAAL_LL("frame_executable_offset", offsetof(_PyInterpreterFrame, f_executable));
    PAAL_LL("frame_locals_offset", offsetof(_PyInterpreterFrame, f_locals));
    PAAL_LL("code_consts_offset", offsetof(PyCodeObject, co_consts));
    PAAL_LL("code_names_offset", offsetof(PyCodeObject, co_names));
    PAAL_LL("code_localsplusnames_offset", offsetof(PyCodeObject, co_localsplusnames));
    PAAL_LL("code_nlocalsplus_offset", offsetof(PyCodeObject, co_nlocalsplus));
    PAAL_LL("code_flags_offset", offsetof(PyCodeObject, co_flags));
    PAAL_LL("code_version_offset", offsetof(PyCodeObject, co_version));
    PAAL_LL("function_qualname_offset", offsetof(PyFunctionObject, func_qualname));
    PAAL_LL("tstate_exc_info_offset", offsetof(PyThreadState, exc_info));
    PAAL_LL("exc_item_value_offset", offsetof(_PyErr_StackItem, exc_value));
    PAAL_LL("exc_item_prev_offset", offsetof(_PyErr_StackItem, previous_item));
    PAAL_LL("interp_common_consts_offset", offsetof(PyInterpreterState, common_consts));
    PAAL_LL("type_iter_offset", offsetof(PyTypeObject, tp_iter));
    PAAL_LL("type_iteritem_offset", offsetof(PyTypeObject, _tp_iteritem));
    PAAL_LL("type_as_async_offset", offsetof(PyTypeObject, tp_as_async));
    PAAL_LL("type_call_offset", offsetof(PyTypeObject, tp_call));
    PAAL_LL("frozendict_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenDict_Type));
    PAAL_LL("lazy_import_type_addr", reinterpret_cast<uintptr_t>(&PyLazyImport_Type));
    PAAL_LL("sentinel_type_addr", reinterpret_cast<uintptr_t>(&PySentinel_Type));
    PAAL_LL("num_common_consts", NUM_COMMON_CONSTANTS);
    PAAL_LL("monitoring_local_size", sizeof(_Py_LocalMonitors));
    PAAL_LL("tstate_generator_return_kind_offset", offsetof(_PyThreadStateImpl, generator_return_kind));
    PAAL_LL("generator_return", _PyThreadStateImpl::GENERATOR_RETURN);
    PAAL_LL("generator_yield", _PyThreadStateImpl::GENERATOR_YIELD);
    PAAL_LL("tstate_last_profiled_frame_offset", offsetof(PyThreadState, last_profiled_frame));
    PAAL_LL("tstate_last_profiled_frame_seq_offset", offsetof(PyThreadState, last_profiled_frame_seq));
    PAAL_LL("async_aiter_offset", offsetof(PyAsyncMethods, am_aiter));
    PAAL_LL("async_anext_offset", offsetof(PyAsyncMethods, am_anext));
    PAAL_LL("wrapper_descr_type_addr", reinterpret_cast<uintptr_t>(&PyWrapperDescr_Type));
    PAAL_LL("wrapper_descr_owner_offset", offsetof(PyWrapperDescrObject, d_common.d_type));
    PAAL_LL("baseobject_type_addr", reinterpret_cast<uintptr_t>(&PyBaseObject_Type));
    PAAL_LL("gen_type_addr", reinterpret_cast<uintptr_t>(&PyGen_Type));
    PAAL_LL("coro_type_addr", reinterpret_cast<uintptr_t>(&PyCoro_Type));
    PAAL_LL("float_type_addr", reinterpret_cast<uintptr_t>(&PyFloat_Type));
    PAAL_LL("type_tp_call_addr", reinterpret_cast<uintptr_t>(PyType_Type.tp_call));
    PAAL_LL("tpflags_base_exc_subclass", Py_TPFLAGS_BASE_EXC_SUBCLASS);
    PAAL_LL("make_function_annotate", MAKE_FUNCTION_ANNOTATE);
    PAAL_LL("co_coro_mask", CO_COROUTINE | CO_ITERABLE_COROUTINE);
    PAAL_LL("intrinsic_func1_info_size", sizeof(intrinsic_func1_info));
    PAAL_LL("intrinsic_func1_func_offset", offsetof(intrinsic_func1_info, func));
    PAAL_LL("conversion_funcs_addr", reinterpret_cast<uintptr_t>(_PyEval_ConversionFuncs));
    PAAL_LL("intrinsics_unary_addr", reinterpret_cast<uintptr_t>(_PyIntrinsics_UnaryFunctions));
    PAAL_LL("func_attr_offsets_addr", reinterpret_cast<uintptr_t>(_Py_FunctionAttributeOffsets));
    PAAL_LL("sizeof_int", sizeof(int));
    PAAL_LL("sizeof_long", sizeof(long));
    PAAL_LL("sizeof_longlong", sizeof(long long));
    PAAL_LL("sizeof_short", sizeof(short));
    PAAL_LL_S("int_min", INT_MIN);
    PAAL_LL_S("int_max", INT_MAX);
    PAAL_LL_S("long_min", LONG_MIN);
    PAAL_LL_S("long_max", LONG_MAX);
    // Single-threaded lock-free fast path + per-thread freelists + ref_tracer
    PyInterpreterState *interp_ll = PyInterpreterState_Get();
    PAAL_LL("tstate_interp_offset", offsetof(PyThreadState, interp));
    PAAL_LL("interp_threads_head_offset", offsetof(PyInterpreterState, threads.head));
    PAAL_LL("interp_threads_head_addr", reinterpret_cast<uintptr_t>(&interp_ll->threads.head));
    PAAL_LL("st_head_addr", reinterpret_cast<uintptr_t>(&paal_st_head));
    PAAL_LL("tstate_freelists_floats_offset", offsetof(_PyThreadStateImpl, freelists.floats));
    PAAL_LL("tstate_freelists_ints_offset", offsetof(_PyThreadStateImpl, freelists.ints));
    PAAL_LL("tstate_freelists_tuples_offset", offsetof(_PyThreadStateImpl, freelists.tuples));
    PAAL_LL("tstate_freelists_lists_offset", offsetof(_PyThreadStateImpl, freelists.lists));
    PAAL_LL("tstate_freelists_slices_offset", offsetof(_PyThreadStateImpl, freelists.slices));
    PAAL_LL("freelist_size_offset", offsetof(struct _Py_freelist, size));
    PAAL_LL("freelist_struct_size", sizeof(struct _Py_freelist));
    PAAL_LL("floats_maxfreelist", Py_floats_MAXFREELIST);
    PAAL_LL("ints_maxfreelist", Py_ints_MAXFREELIST);
    PAAL_LL("tuple_maxfreelist", Py_tuple_MAXFREELIST);
    PAAL_LL("tuple_maxsavesize", PyTuple_MAXSAVESIZE);
    PAAL_LL("lists_maxfreelist", Py_lists_MAXFREELIST);
    PAAL_LL("ref_tracer_func_addr", reinterpret_cast<uintptr_t>(&interp_ll->runtime->ref_tracer.tracer_func));
    PAAL_LL("gc_bits_tracked", _PyGC_BITS_TRACKED);
    // Wave 5: direct calls, frame push, periodic/QSBR, attrs, special methods, for_iter/send, ABC/SGA state
    PAAL_LL("tstate_current_frame_offset", offsetof(PyThreadState, current_frame));
    PAAL_LL("tstate_datastack_top_offset", offsetof(PyThreadState, datastack_top));
    PAAL_LL("tstate_datastack_limit_offset", offsetof(PyThreadState, datastack_limit));
    PAAL_LL("tstate_eval_breaker_offset", offsetof(PyThreadState, eval_breaker));
    PAAL_LL("tstate_qsbr_offset", offsetof(_PyThreadStateImpl, qsbr));
    PAAL_LL("tstate_tlbc_index_offset", offsetof(_PyThreadStateImpl, tlbc_index));
    PAAL_LL("tstate_refcounts_values_offset", offsetof(_PyThreadStateImpl, refcounts.values));
    PAAL_LL("tstate_refcounts_size_offset", offsetof(_PyThreadStateImpl, refcounts.size));
    PAAL_LL("heaptype_unique_id_offset", offsetof(PyHeapTypeObject, unique_id));
    PAAL_LL("qsbr_seq_offset", offsetof(struct _qsbr_thread_state, seq));
    PAAL_LL("qsbr_shared_offset", offsetof(struct _qsbr_thread_state, shared));
    PAAL_LL("qsbr_shared_wr_seq_offset", offsetof(struct _qsbr_shared, wr_seq));
    PAAL_LL("eval_events_mask", _PY_EVAL_EVENTS_MASK);
    PAAL_LL("frame_previous_offset", offsetof(_PyInterpreterFrame, previous));
    PAAL_LL("frame_frame_obj_offset", offsetof(_PyInterpreterFrame, frame_obj));
    PAAL_LL("frame_instr_ptr_offset", offsetof(_PyInterpreterFrame, instr_ptr));
    PAAL_LL("frame_tlbc_index_offset", offsetof(_PyInterpreterFrame, tlbc_index));
    PAAL_LL("frame_return_offset_offset", offsetof(_PyInterpreterFrame, return_offset));
    PAAL_LL("frame_owner_offset", offsetof(_PyInterpreterFrame, owner));
    PAAL_LL("frame_visited_offset", offsetof(_PyInterpreterFrame, visited));
    PAAL_LL("frame_owned_by_thread", FRAME_OWNED_BY_THREAD);
    PAAL_LL("code_argcount_offset", offsetof(PyCodeObject, co_argcount));
    PAAL_LL("code_kwonlyargcount_offset", offsetof(PyCodeObject, co_kwonlyargcount));
    PAAL_LL("code_framesize_offset", offsetof(PyCodeObject, co_framesize));
    PAAL_LL("code_code_adaptive_offset", offsetof(PyCodeObject, co_code_adaptive));
    PAAL_LL("code_tlbc_offset", offsetof(PyCodeObject, co_tlbc));
    PAAL_LL("codearray_size_offset", offsetof(_PyCodeArray, size));
    PAAL_LL("codearray_entries_offset", offsetof(_PyCodeArray, entries));
    PAAL_LL("sizeof_codeunit", sizeof(_Py_CODEUNIT));
    PAAL_LL("co_gen_coro_mask", CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR);
    PAAL_LL("codestate_code_offset", offsetof(PaalCodeState, code));
    PAAL_LL("codestate_framesize_offset", offsetof(PaalCodeState, framesize));
    PAAL_LL("codestate_nlocalsplus_offset", offsetof(PaalCodeState, nlocalsplus));
    PAAL_LL("async_send_offset", offsetof(PyAsyncMethods, am_send));
    PAAL_LL("pygen_next", PYGEN_NEXT);
    PAAL_LL("pygen_return", PYGEN_RETURN);
    PAAL_LL("paal_gen_not_taken", PAAL_GEN_NOT_TAKEN);
    PAAL_LL("special_methods_addr", reinterpret_cast<uintptr_t>(_Py_SpecialMethods));
    PAAL_LL("special_method_size", sizeof(_Py_SpecialMethod));
    PAAL_LL("special_method_name_offset", offsetof(_Py_SpecialMethod, name));
    PAAL_LL("special_method_error_offset", offsetof(_Py_SpecialMethod, error));
    PAAL_LL("special_method_suggestion_offset", offsetof(_Py_SpecialMethod, error_suggestion));
    PAAL_LL("paal_attr_inline", PAAL_ATTR_INLINE);
    PAAL_LL("paal_attr_slot", PAAL_ATTR_SLOT);
    PAAL_LL("paal_max_bound", PAAL_MAX_BOUND);
    PAAL_LL("object_generic_getattr_addr", reinterpret_cast<uintptr_t>(PyObject_GenericGetAttr));
    PAAL_LL("abc_sga_state_addr", paal_abc_sga_state_addr());
    PAAL_LL("abc_sga_meta_offset", offsetof(PaalAbcSgaState, abc_meta));
    PAAL_LL("abc_sga_meta_ver_offset", offsetof(PaalAbcSgaState, abc_meta_version));
    PAAL_LL("abc_sga_sga_ver_offset", offsetof(PaalAbcSgaState, sga_version));
    PAAL_LL("abc_sga_check_offset", offsetof(PaalAbcSgaState, abc_check));
    PAAL_LL("abc_sga_instcheck_offset", offsetof(PaalAbcSgaState, abc_instcheck_fn));
    PAAL_LL("abc_sga_subcheck_offset", offsetof(PaalAbcSgaState, abc_subcheck_fn));
    PAAL_LL("abc_sga_counter_offset", offsetof(PaalAbcSgaState, abc_counter));
    PAAL_LL("abc_sga_sga_type_offset", offsetof(PaalAbcSgaState, sga_type));
    PAAL_LL("abc_sga_origin_idx_offset", offsetof(PaalAbcSgaState, sga_origin_idx));
    PAAL_LL("rt_eval_pushed_frame_known_addr", reinterpret_cast<uintptr_t>(paal_rt_eval_pushed_frame_known));
    PAAL_LL("rt_make_gen_direct_window_addr", reinterpret_cast<uintptr_t>(paal_rt_make_gen_direct_window));
    PAAL_LL("rt_make_gen_direct_borrowed_addr", reinterpret_cast<uintptr_t>(paal_rt_make_gen_direct_borrowed));
    PAAL_LL("rt_gen_resume_addr", reinterpret_cast<uintptr_t>(paal_rt_gen_resume));
    PAAL_LL("rt_frame_wants_interpreter_addr", reinterpret_cast<uintptr_t>(paal_rt_frame_wants_interpreter));
    PAAL_LL("rt_diag_attr_misses_addr", reinterpret_cast<uintptr_t>(&paal_rt_diag_attr_misses));
    PAAL_LL("rt_count_attr_miss_addr", reinterpret_cast<uintptr_t>(paal_rt_count_attr_miss));
    PAAL_LL("rt_plan_attr_site_addr", reinterpret_cast<uintptr_t>(paal_plan_attr_site));
    // Layer 2 Pillar 2: Zero-naughty-write mmap VA Arena Cage
    PAAL_LL("arena_type_addr", reinterpret_cast<uintptr_t>(st_ll->arena_type));
    PAAL_LL("arena_cage_base_addr", paal_arena_cage_base());
    PAAL_LL("arena_cage_size", paal_arena_cage_size());
    PAAL_LL("arena_slab_mask", PAAL_ARENA_SLAB_MASK);
    PAAL_LL("arena_max_obj_size", PAAL_ARENA_MAX_OBJ_SIZE);
    PAAL_LL("arena_cursor_offset", offsetof(PaalArenaObject, cursor));
    PAAL_LL("arena_limit_offset", offsetof(PaalArenaObject, limit));
    PAAL_LL("arena_cur_slab_offset", offsetof(PaalArenaObject, cur_slab));
    PAAL_LL("arena_owner_tid_offset", offsetof(PaalArenaObject, owner_tid));
    PAAL_LL("arena_alloc_count_offset", offsetof(PaalArenaObject, alloc_count));
    PAAL_LL("arena_slab_local_live_offset", offsetof(PaalArenaSlab, local_live));
    PAAL_LL("arena_slab_owner_tid_offset", offsetof(PaalArenaSlab, owner_tid));
    PAAL_LL("arena_alloc_slow_addr", reinterpret_cast<uintptr_t>(paal_arena_alloc_raw_slow));
    PAAL_LL("arena_obj_dealloc_finish_addr", reinterpret_cast<uintptr_t>(paal_arena_obj_dealloc_finish));
#undef PAAL_LL_S
#undef PAAL_LL
    return d.release();
}


// What the rote engine (paal/rote) reads of this build beyond get_object_layout: the layout the specialized
// instructions' micro-ops walk - a type's size and dict offset, an instance's inline values, a dict's keys and their
// entries, a function's version - again from offsetof/sizeof against the real headers, never hard-coded.
PyObject *
paal_rt_get_rote_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    paal::PyRef d = paal::PyRef::steal(PyDict_New());
    if (!d) {
        return nullptr;
    }
#define PAAL_LAYOUT(name, value) \
    do { \
        if (!paal_dict_set_i64(d.get(), name, static_cast<long long>(value))) { \
            return nullptr; \
        } \
    } while (0)
    // PyTypeObject
    PAAL_LAYOUT("type_basicsize_offset", offsetof(PyTypeObject, tp_basicsize));
    PAAL_LAYOUT("type_dictoffset_offset", offsetof(PyTypeObject, tp_dictoffset));
    PAAL_LAYOUT("type_flags_offset", offsetof(PyTypeObject, tp_flags));
    PAAL_LAYOUT("type_version_offset", offsetof(PyTypeObject, tp_version_tag));
    PAAL_LAYOUT("type_iternext_offset", offsetof(PyTypeObject, tp_iternext));
    PAAL_LAYOUT("type_iteritem_offset", offsetof(PyTypeObject, _tp_iteritem));
    PAAL_LAYOUT("type_getattro_offset", offsetof(PyTypeObject, tp_getattro));
    PAAL_LAYOUT("type_as_mapping_offset", offsetof(PyTypeObject, tp_as_mapping));
    PAAL_LAYOUT("mapping_subscript_offset", offsetof(PyMappingMethods, mp_subscript));
    PAAL_LAYOUT("mapping_ass_subscript_offset", offsetof(PyMappingMethods, mp_ass_subscript));
    PAAL_LAYOUT("frozendict_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenDict_Type));
    PAAL_LAYOUT("lazy_import_type_addr", reinterpret_cast<uintptr_t>(&PyLazyImport_Type));
    PAAL_LAYOUT("tpflags_managed_dict", Py_TPFLAGS_MANAGED_DICT);
    PAAL_LAYOUT("tpflags_inline_values", Py_TPFLAGS_INLINE_VALUES);
    PAAL_LAYOUT("tpflags_heaptype", Py_TPFLAGS_HEAPTYPE);
    PAAL_LAYOUT("tpflags_method_descriptor", Py_TPFLAGS_METHOD_DESCRIPTOR);
    // an instance's inline values (PyDictValues, placed after the object: _PyObject_InlineValues) and its managed
    // dict pointer (before it: _PyObject_ManagedDictPointer)
    PAAL_LAYOUT("dictvalues_valid_offset", offsetof(PyDictValues, valid));
    PAAL_LAYOUT("dictvalues_values_offset", offsetof(PyDictValues, values));
    PAAL_LAYOUT("managed_dict_offset", MANAGED_DICT_OFFSET);
    // PyDictObject, PyDictKeysObject and its unicode entries (DK_UNICODE_ENTRIES: after dk_indices, which is
    // 1 << dk_log2_index_bytes bytes long)
    PAAL_LAYOUT("dict_keys_offset", offsetof(PyDictObject, ma_keys));
    PAAL_LAYOUT("dict_values_offset", offsetof(PyDictObject, ma_values));
    PAAL_LAYOUT("dict_used_offset", offsetof(PyDictObject, ma_used));
    PAAL_LAYOUT("dictkeys_version_offset", offsetof(PyDictKeysObject, dk_version));
    PAAL_LAYOUT("dictkeys_kind_offset", offsetof(PyDictKeysObject, dk_kind));
    PAAL_LAYOUT("dictkeys_log2_index_bytes_offset", offsetof(PyDictKeysObject, dk_log2_index_bytes));
    PAAL_LAYOUT("dictkeys_nentries_offset", offsetof(PyDictKeysObject, dk_nentries));
    PAAL_LAYOUT("dictkeys_indices_offset", offsetof(PyDictKeysObject, dk_indices));
    PAAL_LAYOUT("dictkeys_kind_unicode", DICT_KEYS_UNICODE);
    PAAL_LAYOUT("dictkeys_kind_split", DICT_KEYS_SPLIT);
    PAAL_LAYOUT("unicode_entry_size", sizeof(PyDictUnicodeEntry));
    PAAL_LAYOUT("unicode_entry_key_offset", offsetof(PyDictUnicodeEntry, me_key));
    PAAL_LAYOUT("unicode_entry_value_offset", offsetof(PyDictUnicodeEntry, me_value));
    PAAL_LAYOUT("heaptype_cached_keys_offset", offsetof(PyHeapTypeObject, ht_cached_keys));
    // PyFunctionObject, PyCodeObject
    PAAL_LAYOUT("function_version_offset", offsetof(PyFunctionObject, func_version));
    // a code object's own monitoring - sys.monitoring.set_local_events - which a body spliced into a caller must
    // step aside for, as a frame of its own would (docs/74): the data, and in it the tools by local event
    PAAL_LAYOUT("code_monitoring_offset", offsetof(PyCodeObject, _co_monitoring));
    PAAL_LAYOUT("monitoring_local_tools_offset", offsetof(_PyCoMonitoringData, local_monitors));
    PAAL_LAYOUT("monitoring_local_size", sizeof(_Py_LocalMonitors));
    PAAL_LAYOUT("function_code_offset", offsetof(PyFunctionObject, func_code));
    PAAL_LAYOUT("function_globals_offset", offsetof(PyFunctionObject, func_globals));
    PAAL_LAYOUT("function_builtins_offset", offsetof(PyFunctionObject, func_builtins));
    PAAL_LAYOUT("code_argcount_offset", offsetof(PyCodeObject, co_argcount));
    PAAL_LAYOUT("code_flags_offset", offsetof(PyCodeObject, co_flags));
    PAAL_LAYOUT("code_framesize_offset", offsetof(PyCodeObject, co_framesize));
    // PyListObject, PyTupleObject, the sequence iterators, PyMemberDescr-style slots
    PAAL_LAYOUT("list_items_offset", offsetof(PyListObject, ob_item));
    PAAL_LAYOUT("list_allocated_offset", offsetof(PyListObject, allocated));
    PAAL_LAYOUT("tuple_items_offset", offsetof(PyTupleObject, ob_item));
    PAAL_LAYOUT("var_size_offset", offsetof(PyVarObject, ob_size));
    PAAL_LAYOUT("listiter_seq_offset", offsetof(_PyListIterObject, it_seq));
    PAAL_LAYOUT("listiter_index_offset", offsetof(_PyListIterObject, it_index));
    PAAL_LAYOUT("tupleiter_seq_offset", offsetof(_PyTupleIterObject, it_seq));
    PAAL_LAYOUT("tupleiter_index_offset", offsetof(_PyTupleIterObject, it_index));
    PAAL_LAYOUT("rangeiter_start_offset", offsetof(_PyRangeIterObject, start));
    PAAL_LAYOUT("rangeiter_step_offset", offsetof(_PyRangeIterObject, step));
    PAAL_LAYOUT("rangeiter_len_offset", offsetof(_PyRangeIterObject, len));
    // the module object's dict; a builtin's and a method descriptor's PyMethodDef
    PAAL_LAYOUT("module_dict_offset", offsetof(PyModuleObject, md_dict));
    PAAL_LAYOUT("cfunction_ml_offset", offsetof(PyCFunctionObject, m_ml));
    PAAL_LAYOUT("cfunction_self_offset", offsetof(PyCFunctionObject, m_self));
    PAAL_LAYOUT("method_descr_method_offset", offsetof(PyMethodDescrObject, d_method));
    PAAL_LAYOUT("method_descr_type_offset", offsetof(PyMethodDescrObject, d_common.d_type));
    PAAL_LAYOUT("methoddef_meth_offset", offsetof(PyMethodDef, ml_meth));
    PAAL_LAYOUT("methoddef_flags_offset", offsetof(PyMethodDef, ml_flags));
    PAAL_LAYOUT("member_descr_member_offset", offsetof(PyMemberDescrObject, d_member));
    // the thread state and the frame
    PAAL_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    PAAL_LAYOUT("tstate_py_recursion_remaining_offset", offsetof(PyThreadState, py_recursion_remaining));
    PAAL_LAYOUT("tstate_c_stack_soft_limit_offset", offsetof(_PyThreadStateImpl, c_stack_soft_limit));
    PAAL_LAYOUT("frame_funcobj_offset", offsetof(_PyInterpreterFrame, f_funcobj));
    PAAL_LAYOUT("frame_globals_offset", offsetof(_PyInterpreterFrame, f_globals));
    PAAL_LAYOUT("frame_builtins_offset", offsetof(_PyInterpreterFrame, f_builtins));
    // the adaptive counter (pycore_backoff.h): value in the high bits, backoff in the low BACKOFF_BITS; a counter
    // below UNREACHABLE_BACKOFF has run out, one equal to it never does
    PAAL_LAYOUT("backoff_bits", BACKOFF_BITS);
    PAAL_LAYOUT("unreachable_backoff", UNREACHABLE_BACKOFF);
    PAAL_LAYOUT("max_backoff", MAX_BACKOFF);
    PAAL_LAYOUT("adaptive_warmup_backoff", ADAPTIVE_WARMUP_BACKOFF);
    PAAL_LAYOUT(
        "longest_backoff",
        restart_backoff_counter(make_backoff_counter(0, MAX_BACKOFF)).value_and_backoff
    );
    // the code state's recompile fuse (rt.hh): the generated code arms it where it hands a frame to the interpreter
    PAAL_LAYOUT("code_state_native_calls_offset", offsetof(PaalCodeState, native_calls));
    PAAL_LAYOUT("code_state_tier_up_at_offset", offsetof(PaalCodeState, tier_up_at));
    // unicode: the state byte(s) a compact-ASCII check reads, and the latin-1 singletons
    PAAL_LAYOUT("unicode_length_offset", offsetof(PyASCIIObject, length));
    PAAL_LAYOUT("ascii_object_size", sizeof(PyASCIIObject));
    // calls
    PAAL_LAYOUT("type_vectorcall_offset", offsetof(PyTypeObject, tp_vectorcall));
    PAAL_LAYOUT("tpflags_type_subclass", Py_TPFLAGS_TYPE_SUBCLASS);
    PAAL_LAYOUT("tpflags_list_subclass", Py_TPFLAGS_LIST_SUBCLASS);
    PAAL_LAYOUT("interp_callable_len_offset", offsetof(PyInterpreterState, callable_cache.len));
    PAAL_LAYOUT("interp_callable_isinstance_offset", offsetof(PyInterpreterState, callable_cache.isinstance));
    PAAL_LAYOUT("interp_callable_list_append_offset", offsetof(PyInterpreterState, callable_cache.list_append));
    // attributes and globals: the frame's code object (a stackref: _PyFrame_GetCode) and its names (FRAME_CO_NAMES).
    PAAL_LAYOUT("frame_executable_offset", offsetof(_PyInterpreterFrame, f_executable));
    PAAL_LAYOUT("code_names_offset", offsetof(PyCodeObject, co_names));
    // data operations
    // an int's tag (pycore_long.h): _PyLong_IsNonNegativeCompact looks past the immortality bit
    PAAL_LAYOUT("long_immortality_bit_mask", IMMORTALITY_BIT_MASK);
    PAAL_LAYOUT("long_non_size_bits", NON_SIZE_BITS);
    // a list's item array (listobject.c's _PyListArray, in no header): its capacity is the word before the items
    PAAL_LAYOUT("list_array_allocated_offset", -static_cast<long long>(sizeof(Py_ssize_t)));
    PAAL_LAYOUT("set_type_addr", reinterpret_cast<uintptr_t>(&PySet_Type));
    PAAL_LAYOUT("frozenset_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenSet_Type));
    PAAL_LAYOUT("slice_type_addr", reinterpret_cast<uintptr_t>(&PySlice_Type));
    // the empty str, and the one-character strs of the ASCII range (_Py_SINGLETON(strings).ascii)
    PAAL_LAYOUT("empty_str_addr", reinterpret_cast<uintptr_t>(&_Py_STR(empty)));
    PAAL_LAYOUT("ascii_strings_addr", reinterpret_cast<uintptr_t>(&_Py_SINGLETON(strings).ascii[0]));
    PAAL_LAYOUT("ascii_strings_stride", sizeof(_Py_SINGLETON(strings).ascii[0]));
    PAAL_LAYOUT("ascii_strings_count", Py_ARRAY_LENGTH(_Py_SINGLETON(strings).ascii));
    // BINARY_OP_EXTEND's descriptor (pycore_code.h): the guard, action, and operand types its cache entry points to
    PAAL_LAYOUT("binaryop_descr_guard_offset", offsetof(_PyBinaryOpSpecializationDescr, guard));
    PAAL_LAYOUT("binaryop_descr_action_offset", offsetof(_PyBinaryOpSpecializationDescr, action));
    PAAL_LAYOUT("binaryop_descr_lhs_type_offset", offsetof(_PyBinaryOpSpecializationDescr, lhs_type));
    PAAL_LAYOUT("binaryop_descr_rhs_type_offset", offsetof(_PyBinaryOpSpecializationDescr, rhs_type));
#undef PAAL_LAYOUT
    return d.release();
}


// What a direct entry reads and writes of this build (docs/80), from the real headers: the thread state's data
// stack, depth and current frame; every field of a frame; a function's vectorcall; a code's thread-local bytecode
// table; the code state's words; and the addresses and constants it compares with.
PyObject *
paal_rt_get_entry_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    paal::PyRef d = paal::PyRef::steal(PyDict_New());
    if (!d) {
        return nullptr;
    }
#define PAAL_LAYOUT(name, value) \
    do { \
        if (!paal_dict_set_u64(d.get(), name, static_cast<unsigned long long>(value))) { \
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
    PAAL_LAYOUT("tstate_datastack_top_offset", offsetof(PyThreadState, datastack_top));
    PAAL_LAYOUT("tstate_datastack_limit_offset", offsetof(PyThreadState, datastack_limit));
    PAAL_LAYOUT("tstate_py_recursion_remaining_offset", offsetof(PyThreadState, py_recursion_remaining));
    PAAL_LAYOUT("tstate_c_stack_soft_limit_offset", offsetof(_PyThreadStateImpl, c_stack_soft_limit));
    PAAL_LAYOUT("tstate_current_frame_offset", offsetof(PyThreadState, current_frame));
    PAAL_LAYOUT("tstate_tlbc_index_offset", offsetof(_PyThreadStateImpl, tlbc_index));
    PAAL_LAYOUT("tstate_eval_breaker_offset", offsetof(PyThreadState, eval_breaker));
    PAAL_LAYOUT("frame_executable_offset", offsetof(_PyInterpreterFrame, f_executable));
    PAAL_LAYOUT("frame_previous_offset", offsetof(_PyInterpreterFrame, previous));
    PAAL_LAYOUT("frame_funcobj_offset", offsetof(_PyInterpreterFrame, f_funcobj));
    PAAL_LAYOUT("frame_globals_offset", offsetof(_PyInterpreterFrame, f_globals));
    PAAL_LAYOUT("frame_builtins_offset", offsetof(_PyInterpreterFrame, f_builtins));
    PAAL_LAYOUT("frame_locals_offset", offsetof(_PyInterpreterFrame, f_locals));
    PAAL_LAYOUT("frame_frame_obj_offset", offsetof(_PyInterpreterFrame, frame_obj));
    PAAL_LAYOUT("frame_instr_ptr_offset", offsetof(_PyInterpreterFrame, instr_ptr));
    PAAL_LAYOUT("frame_stackpointer_offset", offsetof(_PyInterpreterFrame, stackpointer));
    PAAL_LAYOUT("frame_tlbc_index_offset", offsetof(_PyInterpreterFrame, tlbc_index));
    PAAL_LAYOUT("frame_localsplus_offset", offsetof(_PyInterpreterFrame, localsplus));
    PAAL_LAYOUT("function_globals_offset", offsetof(PyFunctionObject, func_globals));
    PAAL_LAYOUT("function_builtins_offset", offsetof(PyFunctionObject, func_builtins));
    PAAL_LAYOUT("function_vectorcall_offset", offsetof(PyFunctionObject, vectorcall));
    PAAL_LAYOUT("function_default_vectorcall_addr", reinterpret_cast<uintptr_t>(paal_default_function_vectorcall));
    PAAL_LAYOUT("function_paal_vectorcall_addr", reinterpret_cast<uintptr_t>(paal_vectorcall_entry));
    PAAL_LAYOUT("tlbc_size_offset", offsetof(_PyCodeArray, size));
    PAAL_LAYOUT("tlbc_entries_offset", offsetof(_PyCodeArray, entries));
    PAAL_LAYOUT("code_state_status_offset", offsetof(PaalCodeState, status));
    PAAL_LAYOUT("code_state_tier_up_at_offset", offsetof(PaalCodeState, tier_up_at));
    PAAL_LAYOUT("code_state_direct_offset", offsetof(PaalCodeState, direct));
    PAAL_LAYOUT("code_state_entry_offset", offsetof(PaalCodeState, entry));
    PAAL_LAYOUT("code_state_fast_direct_offset", offsetof(PaalCodeState, fast_direct_entry));
    PAAL_LAYOUT("code_state_fast_gen_offset", offsetof(PaalCodeState, fast_gen_entry));
    PAAL_LAYOUT("code_state_fast_frameless_offset", offsetof(PaalCodeState, fast_frameless_entry));
    PAAL_LAYOUT("code_state_fast_unboxed_offset", offsetof(PaalCodeState, fast_unboxed_target));
    PAAL_LAYOUT("unboxed_target_entry_offset", offsetof(PaalUnboxedTarget, entry));
    PAAL_LAYOUT("unboxed_target_sig_offset", offsetof(PaalUnboxedTarget, sig));
    PAAL_LAYOUT("code_state_generation_offset", offsetof(PaalCodeState, generation));
    PAAL_LAYOUT("code_state_exact_args_offset", offsetof(PaalCodeState, exact_args));
    PAAL_LAYOUT("code_state_direct_args_offset", offsetof(PaalCodeState, direct_args));
    PAAL_LAYOUT("code_state_code_offset", offsetof(PaalCodeState, code));
    PAAL_LAYOUT("code_state_framesize_offset", offsetof(PaalCodeState, framesize));
    PAAL_LAYOUT("code_state_nlocalsplus_offset", offsetof(PaalCodeState, nlocalsplus));
    // (the stubs - lowering.entries - find a code's state as paal_rt_find_code_state does; the index is reserved
    // at the first install: -1 before it, as a great unsigned number here, which no table is long enough for)
    PAAL_LAYOUT("code_extra_offset", offsetof(PyCodeObject, co_extra));
    PAAL_LAYOUT("code_extra_index", static_cast<uint64_t>(paal_rt_extra_index));
    PAAL_LAYOUT("code_extra_index_addr", reinterpret_cast<uintptr_t>(&paal_rt_extra_index));
    PAAL_LAYOUT("code_extra_size_offset", offsetof(PaalCodeObjectExtra, ce_size));
    PAAL_LAYOUT("code_extra_entries_offset", offsetof(PaalCodeObjectExtra, ce_extras));
    PAAL_LAYOUT("code_bytecode_offset", offsetof(PyCodeObject, co_code_adaptive));
    PAAL_LAYOUT("code_tlbc_offset", offsetof(PyCodeObject, co_tlbc));
    PAAL_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    PAAL_LAYOUT("tstate_exc_info_offset", offsetof(PyThreadState, exc_info));
    PAAL_LAYOUT("tstate_tid_offset", offsetof(_PyThreadStateImpl, brc) + offsetof(struct _brc_thread_state, tid));
    PAAL_LAYOUT("interp_monitors_offset", offsetof(PyInterpreterState, monitors));
    PAAL_LAYOUT("own_monitors_addr", reinterpret_cast<uintptr_t>(&paal_rt_own_monitors));
    PAAL_LAYOUT("clean_ivers_addr", reinterpret_cast<uintptr_t>(&paal_rt_clean_ivers));
    PAAL_LAYOUT("gen_type_addr", reinterpret_cast<uintptr_t>(&PyGen_Type));
    PAAL_LAYOUT("coro_type_addr", reinterpret_cast<uintptr_t>(&PyCoro_Type));
    PAAL_LAYOUT("gen_frame_state_offset", offsetof(PyGenObject, gi_frame_state));
    PAAL_LAYOUT("gen_iframe_offset", offsetof(PyGenObject, gi_iframe));
    PAAL_LAYOUT("gen_exc_state_offset", offsetof(PyGenObject, gi_exc_state));
    PAAL_LAYOUT("exc_previous_item_offset", offsetof(_PyErr_StackItem, previous_item));
    PAAL_LAYOUT("stackref_none", PyStackRef_None.bits);
    PAAL_LAYOUT("yield_tag", PAAL_YIELD_TAG);
    PAAL_LAYOUT("yield_from_tag", PAAL_YIELD_FROM_TAG);
    // (a generator's states as the byte holds them: 0..2 are resumable; 3 is yield-from locked; 4 executing; 5 cleared)
    PAAL_LAYOUT("frame_created", static_cast<uint8_t>(FRAME_CREATED));
    PAAL_LAYOUT("frame_suspended", static_cast<uint8_t>(FRAME_SUSPENDED));
    PAAL_LAYOUT("frame_suspended_yield_from", static_cast<uint8_t>(FRAME_SUSPENDED_YIELD_FROM));
    PAAL_LAYOUT("frame_suspended_yield_from_locked", static_cast<uint8_t>(FRAME_SUSPENDED_YIELD_FROM_LOCKED));
    PAAL_LAYOUT("frame_executing", static_cast<uint8_t>(FRAME_EXECUTING));
    PAAL_LAYOUT("frame_cleared", static_cast<uint8_t>(FRAME_CLEARED));
    PAAL_LAYOUT("tstate_generator_return_kind_offset", offsetof(_PyThreadStateImpl, generator_return_kind));
    PAAL_LAYOUT("generator_return", _PyThreadStateImpl::GENERATOR_RETURN);
    PAAL_LAYOUT("generator_yield", _PyThreadStateImpl::GENERATOR_YIELD);
    PAAL_LAYOUT("tstate_last_profiled_frame_offset", offsetof(PyThreadState, last_profiled_frame));
    PAAL_LAYOUT("tstate_last_profiled_frame_seq_offset", offsetof(PyThreadState, last_profiled_frame_seq));
    PAAL_LAYOUT("monitoring_local_size", sizeof(_Py_LocalMonitors));
    PAAL_LAYOUT("tstate_datastack_chunk_offset", offsetof(PyThreadState, datastack_chunk));
    PAAL_LAYOUT("stack_chunk_data_offset", offsetof(_PyStackChunk, data));
    PAAL_LAYOUT("code_optimized_flags", CO_OPTIMIZED | CO_NEWLOCALS);
    PAAL_LAYOUT("code_state_ready", PAAL_CODE_READY);
    PAAL_LAYOUT("live_generation_addr", reinterpret_cast<uintptr_t>(&paal_rt_live_generation));
    PAAL_LAYOUT("deopt_sentinel", reinterpret_cast<uintptr_t>(PAAL_DEOPT_SENTINEL));
    PAAL_LAYOUT("stackref_null", PyStackRef_NULL.bits);
    PAAL_LAYOUT("stackref_tag_refcnt", Py_TAG_REFCNT);
    PAAL_LAYOUT("stackref_tag_bits", Py_TAG_BITS);
    PAAL_LAYOUT("generator_flags", CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR);
#undef PAAL_LAYOUT
    return d.release();
}


// === Bytecode, code metadata & frame-stack inspection ===


// Every copy of a code object's bytecode: the code object's own (co_code_adaptive), then each thread's (co_tlbc) -
// as bytes, read while their threads may be specializing them (a reader gets some mix of before and after, which is
// all the rote engine's snapshot asks: it decides what to compile a fast path for, not what the fast path trusts).
static void
paal_copy_opcodes_atomic(PyCodeObject *co, char *dst, const char *src, Py_ssize_t len)
{
    // Read only instruction-head opcodes (written atomically via _Py_atomic_compare_exchange_uint8 in
    // specialize.c / instrumentation.c) and immutable opargs; zero out inline-cache slots (which the owning
    // thread mutates non-atomically via ADVANCE_ADAPTIVE_COUNTER in thread-local bytecode).
    const _Py_CODEUNIT *s = reinterpret_cast<const _Py_CODEUNIT *>(src);
    _Py_CODEUNIT *d = reinterpret_cast<_Py_CODEUNIT *>(dst);
    for (Py_ssize_t i = 0; i < len; i++) {
        uint8_t op = _Py_atomic_load_uint8_relaxed(&s[i].op.code);
        uint8_t base = _Py_GetBaseCodeUnit(co, static_cast<int>(i)).op.code;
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
paal_copy_codeunits_relaxed(char *dst, const char *src, Py_ssize_t nbytes)
{
    const uint16_t *s = reinterpret_cast<const uint16_t *>(src);
    Py_ssize_t nunits = nbytes / static_cast<Py_ssize_t>(sizeof(uint16_t));
    for (Py_ssize_t i = 0; i < nunits; i++) {
        uint16_t v = _Py_atomic_load_uint16_relaxed(&s[i]);
        memcpy(dst + i * static_cast<Py_ssize_t>(sizeof(uint16_t)), &v, sizeof(uint16_t));
    }
}


static PyObject *
paal_code_get_code_atomic(PyCodeObject *co)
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
    paal::PyRef b = paal::PyRef::steal(PyBytes_FromStringAndSize(nullptr, nbytes));
    if (!b) {
        return nullptr;
    }
    _Py_CODEUNIT *dst = reinterpret_cast<_Py_CODEUNIT *>(PyBytes_AS_STRING(b.get()));
    for (Py_ssize_t i = 0; i < len; i++) {
        _Py_CODEUNIT inst = _Py_GetBaseCodeUnit(co, static_cast<int>(i));
        int caches = _PyOpcode_Caches[inst.op.code];
        dst[i] = inst;
        for (int j = 1; j <= caches && i + j < len; j++) {
            dst[i + j].cache = 0;
        }
        i += caches;
    }
    return b.release();
}


PyObject *
paal_rt_get_code_bytes(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    return paal_code_get_code_atomic(reinterpret_cast<PyCodeObject *>(arg));
}


PyObject *
paal_rt_get_bytecode_copies(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    if (paal_rt_get_state(module) == nullptr) {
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
    paal::PyRef copies = paal::PyRef::steal(PyList_New(0));
    if (!copies) {
        return nullptr;
    }
    // (sized before anything is read of them: no allocation, so no pause, between loading the array and its entries)
    Py_ssize_t n = 1;
#ifdef Py_GIL_DISABLED
    _PyCodeArray *tlbc = static_cast<_PyCodeArray *>(_Py_atomic_load_ptr_acquire(&co->co_tlbc));
    if (tlbc != nullptr) {
        n = tlbc->size;
    }
#endif
    for (Py_ssize_t i = 0; i < n; i++) {
        paal::PyRef b = paal::PyRef::steal(PyBytes_FromStringAndSize(nullptr, nbytes));
        if (!b || PyList_Append(copies.get(), b.get()) < 0) {
            return nullptr;
        }
    }
    Py_ssize_t filled = 0;
    char *dst0 = PyBytes_AS_STRING(PyList_GET_ITEM(copies.get(), filled++));
    if (include_caches) {
        paal_copy_codeunits_relaxed(dst0, co->co_code_adaptive, nbytes);
    } else {
        paal_copy_opcodes_atomic(co, dst0, co->co_code_adaptive, len);
    }
#ifdef Py_GIL_DISABLED
    // (the array as it is now: replaced, not grown in place - the old one freed only once every thread has passed a
    // quiescent state, which this one does not between here and the last copy)
    tlbc = static_cast<_PyCodeArray *>(_Py_atomic_load_ptr_acquire(&co->co_tlbc));
    for (Py_ssize_t i = 1; tlbc != nullptr && i < tlbc->size && filled < n; i++) {
        char *entry = static_cast<char *>(_Py_atomic_load_ptr_acquire(&tlbc->entries[i]));
        if (entry != nullptr) {
            char *dst = PyBytes_AS_STRING(PyList_GET_ITEM(copies.get(), filled++));
            if (include_caches) {
                paal_copy_codeunits_relaxed(dst, entry, nbytes);
            } else {
                paal_copy_opcodes_atomic(co, dst, entry, len);
            }
        }
    }
#endif
    if (PyList_SetSlice(copies.get(), filled, n, nullptr) < 0) {  // (the copies not there, or not there any more)
        return nullptr;
    }
    return copies.release();
}


PyObject *
paal_rt_get_code_info(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    paal::PyRef bytecode = paal::PyRef::steal(paal_code_get_code_atomic(code));
    if (!bytecode) {
        return nullptr;
    }
    paal::PyRef varnames = paal::PyRef::steal(PyCode_GetVarnames(code));
    if (!varnames) {
        return nullptr;
    }
    paal::PyRef cellvars = paal::PyRef::steal(PyCode_GetCellvars(code));
    if (!cellvars) {
        return nullptr;
    }
    paal::PyRef freevars = paal::PyRef::steal(PyCode_GetFreevars(code));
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


// A test hook (docs/42): the raw stackref bits of a frame's GC-visible slots - localsplus up to its stackpointer.
PyObject *
paal_rt_get_frame_stack(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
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
    paal::PyRef out = paal::PyRef::steal(PyTuple_New(n));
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
