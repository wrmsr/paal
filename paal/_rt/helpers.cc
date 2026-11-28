#include <atomic>
#include <cerrno>
#include <cmath>
#include <iterator>
#include <new>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#include <unistd.h>

#include "helpers.hh"
#include "plans.hh"
#include "python.hh"
#include "rt.hh"

#include "internal/pycore_call.h"            // _PY_FASTCALL_SMALL_STACK
#include "internal/pycore_cell.h"            // PyCell_GetRef (LOAD_FROM_DICT_OR_DEREF)
#include "internal/pycore_function.h"        // _PyFunction_SetVersion (MAKE_FUNCTION)
#include "internal/pycore_ceval.h"           // _PY_EVAL_EVENTS_MASK, _Py_HandlePending, _PyObjectArray_*, unpack-iterable
#include "internal/pycore_interp_structs.h"  // PyInterpreterState::common_consts (LOAD_COMMON_CONSTANT)
#include "internal/pycore_intrinsics.h"      // _PyIntrinsics_UnaryFunctions (CALL_INTRINSIC_1)
#include "internal/pycore_long.h"            // _PyLong_SMALL_INTS, _PY_NSMALLNEGINTS
#include "internal/pycore_dict.h"            // _PyDict_MergeEx (DICT_MERGE), DK_UNICODE_ENTRIES (the global cache)
#include "internal/pycore_critical_section.h"  // Py_BEGIN_CRITICAL_SECTION2 (the global cache fill)
#include "internal/pycore_lock.h"            // PyMutex_LockFast (the planned STORE_ATTRs)
#include "internal/pycore_list.h"            // _PyList_Extend (LIST_EXTEND)
#include "internal/pycore_opcode_utils.h"    // MAKE_FUNCTION_ANNOTATE (SET_FUNCTION_ATTRIBUTE)
#include "internal/pycore_pymath.h"          // _Py_ADJUST_ERANGE1 (float ** float)
#include "internal/pycore_pyerrors.h"        // _PyErr_ExceptionMatches / _PyErr_Format / _PyErr_Clear (spread error rewrites)
#include "internal/pycore_range.h"           // _PyRangeIterObject (VirtualRangeIter deopt materialization)
#include "internal/pycore_setobject.h"       // _PySet_Update (SET_UPDATE)
#include "internal/pycore_qsbr.h"            // _Py_qsbr_quiescent_state
#include "internal/pycore_stackref.h"        // _PyStackRef and its ops
#include "internal/pycore_tstate.h"          // _PyThreadStateImpl (for the qsbr handle)
#include "internal/pycore_tuple.h"          // _PyTuple_RESET_HASH_CACHE (a NamedTuple constructed directly)
#include "internal/pycore_typeobject.h"      // _PySuper_Lookup (LOAD_SUPER_ATTR)
#include "internal/pycore_unicodeobject.h"   // _PyUnicode_JoinArray (BUILD_STRING)


static uint64_t
paal_helper_return_42()
{
    return 42;
}


static void
paal_helper_incref(PyObject *obj)
{
    Py_INCREF(obj);
}


static void
paal_helper_decref(PyObject *obj)
{
    Py_DECREF(obj);
}


static PyObject *
paal_helper_binary_add(PyThreadState *tstate, PyObject *lhs, PyObject *rhs)
{
    (void)tstate;
    return PyNumber_Add(lhs, rhs);
}


static PyObject *
paal_helper_load_fast_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= static_cast<uint32_t>(code->co_nlocalsplus)) {
        PyErr_SetString(PyExc_IndexError, "local index is out of range");
        return nullptr;
    }

    _PyStackRef ref = _PyFrame_GetLocalsArray(frame)[index];
    if (PyStackRef_IsNull(ref)) {
        PyErr_SetString(PyExc_UnboundLocalError, "local is unbound");
        return nullptr;
    }

    PyObject *obj = PyStackRef_AsPyObjectBorrow(ref);
    return Py_NewRef(obj);
}


static PyObject *
paal_helper_load_const_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= static_cast<uint32_t>(PyTuple_GET_SIZE(code->co_consts))) {
        PyErr_SetString(PyExc_IndexError, "const index is out of range");
        return nullptr;
    }

    PyObject *obj = PyTuple_GET_ITEM(code->co_consts, index);
    return Py_NewRef(obj);
}


static PyObject *
paal_helper_code_state_matches_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, void *code_state_ptr)
{
    (void)tstate;
    if (code_state_ptr == nullptr) {
        Py_RETURN_FALSE;
    }

    PaalCodeState *code_state = static_cast<PaalCodeState *>(code_state_ptr);
    if (code_state->code == _PyFrame_GetCode(frame)) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


// === Stackref & weakref helpers ===


static _PyStackRef
paal_sr_dup(_PyStackRef ref)
{
    return PyStackRef_DUP(ref);
}


static _PyStackRef
paal_sr_new(PyObject *obj)
{
    return PyStackRef_FromPyObjectNew(obj);
}


static _PyStackRef
paal_sr_xnew(PyObject *obj)
{
    return obj != nullptr ? PyStackRef_FromPyObjectNew(obj) : PyStackRef_NULL;
}


static void
paal_sr_close(_PyStackRef ref)
{
    PyStackRef_CLOSE(ref);
}


static void
paal_sr_xclose(_PyStackRef ref)
{
    PyStackRef_XCLOSE(ref);
}


static PyObject *
paal_sr_as_object_steal(_PyStackRef ref)
{
    return PyStackRef_AsPyObjectSteal(ref);
}


// A reference to another thread's object given up only where that runs nothing here (docs/74): _Py_DecRefShared's
// decrement, made when it is neither the one that deallocates the object nor the one that queues it for its owner.
// 0: done. 1: nothing done, caller gives up the reference the ordinary way with its frame in order.
static intptr_t
paal_close_shared_quiet(PyObject *o)
{
    Py_ssize_t shared = _Py_atomic_load_ssize_relaxed(&o->ob_ref_shared);
    for (;;) {
        if (shared == 0 || shared == _Py_REF_MAYBE_WEAKREF) {
            return 1;
        }
        Py_ssize_t new_shared = shared - (1 << _Py_REF_SHARED_SHIFT);
        if (new_shared == _Py_REF_MERGED) {
            return 1;
        }
        if (_Py_atomic_compare_exchange_ssize(&o->ob_ref_shared, &shared, new_shared)) {
            return 0;
        }
    }
}


// Cold-path close for non-clobbering `Release(quiet=True)`: closes `ref` and returns 0 when closing it was
// guaranteed to run zero Python code (NULL, deferred/tagged/immortal, owned local refcount > 1, or a scalar
// built-in without finalizers/weakrefs/children), or 1 otherwise so the caller hands over to the interpreter
// instead of resuming past non-clobbering guard/load assumptions.
static int
paal_close_sr_check_nofin(_PyStackRef ref)
{
    if (PyStackRef_IsNull(ref) || (ref.bits & Py_TAG_BITS) != 0) {
        PyStackRef_XCLOSE(ref);
        return 0;
    }
    PyObject *obj = PyStackRef_AsPyObjectBorrow(ref);
    PyTypeObject *tp = Py_TYPE(obj);
    bool pure = (
        _Py_IsImmortal(obj) ||
        (_Py_IsOwnedByCurrentThread(obj) && obj->ob_ref_local > 1) ||
        tp == &PyLong_Type || tp == &PyFloat_Type || tp == &PyUnicode_Type ||
        tp == &PyBytes_Type || tp == &PyByteArray_Type || tp == &PyBool_Type ||
        tp == Py_TYPE(Py_None) || tp == &PyComplex_Type ||
        tp == &PyRange_Type || tp == &PyRangeIter_Type
    );
    PyStackRef_CLOSE(ref);
    return pure ? 0 : 1;
}


// Close `n` consecutive stack slots (docs/53): each slot NULLed before its value is closed (close discipline, docs/42).
static void
paal_close_slots(_PyStackRef *slots, Py_ssize_t n)
{
    for (Py_ssize_t i = 0; i < n; i++) {
        _PyStackRef ref = slots[i];
        slots[i] = PyStackRef_NULL;
        PyStackRef_XCLOSE(ref);
    }
}


static PyObject *
paal_weakref_new(PyObject *obj)
{
    return PyWeakref_NewRef(obj, nullptr);
}


// A weakref's call (docs/53): PyWeakref_GetRef - referent (new ref) or None. Runs no Python.
static PyObject *
paal_weakref_call(PyObject *wr)
{
    PyObject *obj = nullptr;
    if (PyWeakref_GetRef(wr, &obj) < 0 || obj == nullptr) {
        PyErr_Clear();
        return Py_NewRef(Py_None);
    }
    return obj;
}


// LOAD_FAST_CHECK / DELETE_FAST hit an unbound local: raise UnboundLocalError naming localsplus[oparg].
static void
paal_unbound_local(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg)
{
    PyObject *name = PyTuple_GetItem(_PyFrame_GetCode(frame)->co_localsplusnames, oparg);
    _PyEval_FormatExcCheckArg(
        tstate,
        PyExc_UnboundLocalError,
        "cannot access local variable '%s' where it is not associated with a value",
        name);
}


static PyObject *
paal_frame_const(_PyInterpreterFrame *frame, uint32_t index)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    return PyTuple_GET_ITEM(code->co_consts, index);  // borrowed
}


// UNPACK_SEQUENCE: unpack `seq` (owned, stolen off the stack) into `oparg` stackrefs written below `sp` (sp[-1] = first
// element, on top). Consumes seq. Returns nonzero on success, 0 on error (matching the DSL's ERROR_IF(res == 0)).
static int
paal_unpack_sequence(PyThreadState *tstate, PyObject *seq, int oparg, _PyStackRef *sp)
{
    int res = _PyEval_UnpackIterableStackRef(tstate, seq, oparg, -1, sp);
    Py_DECREF(seq);
    return res;
}


// BUILD_STRING: join oparg string pieces (f-string concatenation) with an empty separator into a new str, or NULL.
// Mirrors paal_build_* (a _PyStackRef window + oparg); the pieces are borrowed and the generated code closes them.
static PyObject *
paal_build_string(_PyStackRef *pieces, int oparg)
{
    PyObject *stackbuf[8];
    PyObject **items = oparg <= 8 ? stackbuf : static_cast<PyObject **>(PyMem_Malloc(static_cast<size_t>(oparg) * sizeof(PyObject *)));
    if (items == nullptr) {
        return PyErr_NoMemory();
    }
    for (int i = 0; i < oparg; i++) {
        items[i] = PyStackRef_AsPyObjectBorrow(pieces[i]);
    }
    PyObject *sep = PyUnicode_New(0, 0);  // empty separator
    PyObject *res = sep != nullptr ? _PyUnicode_JoinArray(sep, items, oparg) : nullptr;
    Py_XDECREF(sep);
    if (items != stackbuf) {
        PyMem_Free(items);
    }
    return res;
}


// FORMAT_SIMPLE: the f-string `{x}` conversion - a str passes through, anything else is format()'d. Owned / NULL.
static PyObject *
paal_format_simple(PyObject *value)
{
    if (PyUnicode_CheckExact(value)) {
        return Py_NewRef(value);
    }
    return PyObject_Format(value, nullptr);
}


// CONVERT_VALUE: the f-string `!s` / `!r` / `!a` conversion, dispatched by oparg. Owned / NULL.
static PyObject *
paal_convert_value(uint32_t oparg, PyObject *value)
{
    return _PyEval_ConversionFuncs[oparg](value);
}


// --- closures (cell variables) ---

// MAKE_CELL: wrap localsplus[oparg] (a value or empty) in a fresh cell, replacing the slot. Returns 0/-1.
static int
paal_make_cell(_PyInterpreterFrame *frame, uint32_t oparg)
{
    _PyStackRef *slot = &_PyFrame_GetLocalsArray(frame)[oparg];
    PyObject *cell = PyCell_New(PyStackRef_AsPyObjectBorrow(*slot));
    if (cell == nullptr) {
        return -1;
    }
    _PyStackRef tmp = *slot;
    *slot = PyStackRef_FromPyObjectSteal(cell);
    PyStackRef_XCLOSE(tmp);
    return 0;
}


// COPY_FREE_VARS: copy the function's oparg closure cells into the trailing free-variable slots of localsplus.
static void
paal_copy_free_vars(_PyInterpreterFrame *frame, uint32_t oparg)
{
    PyCodeObject *co = _PyFrame_GetCode(frame);
    PyFunctionObject *func = reinterpret_cast<PyFunctionObject *>(PyStackRef_AsPyObjectBorrow(frame->f_funcobj));
    PyObject *closure = func->func_closure;
    _PyStackRef *lp = _PyFrame_GetLocalsArray(frame);
    int offset = co->co_nlocalsplus - static_cast<int>(oparg);
    for (int i = 0; i < static_cast<int>(oparg); i++) {
        lp[offset + i] = PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(closure, i));
    }
}


// LOAD_DEREF: read the cell at localsplus[oparg]. Owned value, or NULL with NameError set if the cell is empty.
// As ceval's LOAD_DEREF (_PyCell_GetStackRef), the read first tries without the cell's lock (docs/56: PyCell_Get
// enters a critical section, a thread-state lookup and two calls, 150 times a request): a try-incref of the value
// against the cell's own word, which fails - for the locked read - only on an empty cell, or a value replaced or
// first shared with this thread under the read.
static PyObject *
paal_load_deref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg)
{
    PyObject *cell = PyStackRef_AsPyObjectBorrow(_PyFrame_GetLocalsArray(frame)[oparg]);
    PyObject *value = _Py_TryXGetRef(&reinterpret_cast<PyCellObject *>(cell)->ob_ref);
    if (value == nullptr) {
        value = PyCell_Get(cell);  // new ref, or NULL (empty) with no exception set
    }
    if (value == nullptr) {
        // ceval's own: UnboundLocalError for a cell of this function's, NameError for a free variable (docs/62 -
        // this raised the second for both until CPython's test_scope, under the soak, said otherwise)
        _PyEval_FormatExcUnbound(tstate, _PyFrame_GetCode(frame), static_cast<int>(oparg));
    }
    return value;
}


// STORE_DEREF: set the cell at localsplus[oparg] to v (borrowed; PyCell_Set increfs, the caller closes its ref).
static void
paal_store_deref(_PyInterpreterFrame *frame, uint32_t oparg, PyObject *v)
{
    PyCell_Set(PyStackRef_AsPyObjectBorrow(_PyFrame_GetLocalsArray(frame)[oparg]), v);
}


// MAKE_FUNCTION: build a function object from a code object + the frame's globals. Owned func or NULL.
static PyObject *
paal_make_function(_PyInterpreterFrame *frame, PyObject *codeobj)
{
    PyObject *func = PyFunction_New(codeobj, frame->f_globals);
    if (func != nullptr) {
        _PyFunction_SetVersion(reinterpret_cast<PyFunctionObject *>(func), reinterpret_cast<PyCodeObject *>(codeobj)->co_version);
    }
    return func;
}


// SET_FUNCTION_ATTRIBUTE: install attr (stolen) into func's defaults/kwdefaults/annotations/closure slot by oparg.
static void
paal_set_function_attribute(PyObject *func, uint32_t oparg, PyObject *attr)
{
    *reinterpret_cast<PyObject **>(reinterpret_cast<char *>(func) + _Py_FunctionAttributeOffsets[oparg]) = attr;
    if (oparg == MAKE_FUNCTION_ANNOTATE && PyFunction_Check(attr)) {
        // gh-137814: give the __annotate__ function the right qualname (cosmetic; skip on the rare alloc failure)
        PyObject *fq = PyUnicode_FromFormat("%U.__annotate__", reinterpret_cast<PyFunctionObject *>(func)->func_qualname);
        if (fq != nullptr) {
            Py_SETREF(reinterpret_cast<PyFunctionObject *>(attr)->func_qualname, fq);
        }
    }
}


// GETITEM(FRAME_CO_NAMES, oparg): a name from the code object's co_names (STORE_ATTR/DELETE_ATTR/STORE_GLOBAL). Borrowed.
static PyObject *
paal_frame_name(_PyInterpreterFrame *frame, uint32_t index)
{
    return PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, index);  // borrowed
}


// LOAD_COMMON_CONSTANT: a per-interpreter common constant (AssertionError / NotImplementedError) by index. Immortal, so
// New/borrow is a no-op incref. Reads interp->common_consts, which is interpreter-internal - hence a shim.
static PyObject *
paal_common_constant(PyThreadState *tstate, uint32_t oparg)
{
    return tstate->interp->common_consts[oparg];  // borrowed (immortal)
}


// STORE_GLOBAL: globals()[co_names[oparg]] = v. PyDict_SetItem borrows v (we close it separately). Returns 0/-1.
static int
paal_store_global(_PyInterpreterFrame *frame, uint32_t oparg, PyObject *v)
{
    PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, oparg);
    return PyDict_SetItem(frame->f_globals, name, v);
}


// BINARY_SLICE: container[start:stop]. Builds the slice (borrowing start/stop), subscripts, drops the slice. Owned
// result or NULL.
static PyObject *
paal_binary_slice(PyObject *container, PyObject *start, PyObject *stop)
{
    PyObject *slice = PySlice_New(start, stop, nullptr);
    if (slice == nullptr) {
        return nullptr;
    }
    PyObject *res = PyObject_GetItem(container, slice);
    Py_DECREF(slice);
    return res;
}


// STORE_SLICE: container[start:stop] = v. Returns 0/-1.
static int
paal_store_slice(PyObject *container, PyObject *start, PyObject *stop, PyObject *v)
{
    PyObject *slice = PySlice_New(start, stop, nullptr);
    if (slice == nullptr) {
        return -1;
    }
    int err = PyObject_SetItem(container, slice, v);
    Py_DECREF(slice);
    return err;
}


// CALL_INTRINSIC_1: dispatch to a unary intrinsic function (UNARY_POSITIVE, import-star, typevar, ...) by oparg. The
// intrinsics table is interpreter-internal. Owned result or NULL.
static PyObject *
paal_call_intrinsic_1(PyThreadState *tstate, uint32_t oparg, PyObject *value)
{
    return _PyIntrinsics_UnaryFunctions[oparg].func(tstate, value);
}


// LOAD_GLOBAL: look name (co_names[oparg>>1]) up in globals then builtins. _PyEval_LoadGlobalStackRef writes the value's
// stackref (or PyStackRef_NULL + NameError). We hand back the stackref's bits as-is, or 0 on error (a valid stackref is
// never 0 - even PyStackRef_NULL is the tag bit), and the recipe pushes it directly. Keeping the stackref matters
// under free threading: module-level functions and classes have deferred refcounting, so their stackref is tagged and
// pushing it touches no refcount. Converting it to an owned PyObject* (as this did) increfed the shared function
// object on every global load - an atomic add on a cache line every thread calling it contends for (docs/38).
static uintptr_t
paal_load_global(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    PyObject *name = PyTuple_GET_ITEM(code->co_names, oparg >> 1);
    _PyStackRef ref;
    _PyEval_LoadGlobalStackRef(frame->f_globals, frame->f_builtins, name, &ref);
    if (PyStackRef_IsNull(ref)) {
        return 0;
    }
    return ref.bits;
}


// LOAD_GLOBAL's self-filling inline cache, the optimizing tier's (docs/42). CPython's LOAD_GLOBAL_MODULE / _BUILTIN
// guard a dict's keys version and read the value from a cached entry index; paal compiles the same guards, reading
// the (version, entry) plan from a per-site cell that this slow path fills from the frame actually running - so no
// globals dict is needed at compile time, and a cell invalidated by a module still growing (an import in progress)
// is simply refilled. Each word is written whole, and each is self-validating: `guard` holds the versions the fast
// path compares with the live dicts, `entry` the version of the keys its offset was taken in. A keys version
// identifies one key layout, so whatever mix of old and new words a reader sees, a match on every version means the
// offset is right for the keys in hand; anything else misses.
struct PaalGlobalCell {
    // (globals keys version << 32) | builtins keys version, the latter 0 for a name found in globals; 0 = empty
    uint64_t guard;
    // (version of the keys holding the name << 32) | byte offset of its entry's me_value from those keys
    uint64_t entry;
    // refill throttle: (misses left to skip << 8) | backoff exponent
    uint64_t throttle;
    // the watched value (docs/55), 0 = none: the name's value while a dict watcher vouches for it - the object's
    // address, its two low bits its kind (1 immortal, 3 deferred refcounting, 0 any other: see "Watched globals")
    uint64_t ref;
    // the watched word's own refill throttle, encoded as `throttle`
    uint64_t watch_throttle;
};


// The entry index of `name` in a combined unicode-keyed table, or -1. Under the owning dict's critical section, so the
// entries cannot move; deleted entries have a NULL key. Comparing two exact str cannot run Python code.
static Py_ssize_t
paal_unicode_keys_index(PyDictKeysObject *keys, PyObject *name)
{
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
    Py_hash_t hash = PyObject_Hash(name);
    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
        PyObject *key = entries[i].me_key;
        if (key == name) {
            return i;
        }
        if (key != nullptr && PyUnicode_CheckExact(key) && PyObject_Hash(key) == hash &&
                PyUnicode_Compare(key, name) == 0) {
            return i;
        }
    }
    return -1;
}


static uint64_t
paal_unicode_entry_offset(PyDictKeysObject *keys, Py_ssize_t ix)
{
    return static_cast<uint64_t>(
        reinterpret_cast<char *>(&DK_UNICODE_ENTRIES(keys)[ix].me_value) - reinterpret_cast<char *>(keys));
}


// Plan a single-dict cell (used by paal_new_tuple_record for a NamedTuple __new__'s private namespace mapping
// `_tuple_new` -> `tuple.__new__`). Runs no Python: combined unicode tables only.
static void
paal_global_cell_fill(PyDictObject *dict, PyObject *name, PaalGlobalCell *cell)
{
    PyInterpreterState *interp = PyInterpreterState_Get();
    uint64_t guard = 0;
    uint64_t entry = 0;
    Py_BEGIN_CRITICAL_SECTION(reinterpret_cast<PyObject *>(dict));
    PyDictKeysObject *gk = dict->ma_keys;
    if (gk->dk_kind == DICT_KEYS_UNICODE) {
        Py_ssize_t ix = paal_unicode_keys_index(gk, name);
        if (ix >= 0) {
            uint64_t gv = paal_rt_dict_keys_version(interp, dict);
            if (gv != 0) {
                guard = gv << 32;
                entry = (gv << 32) | paal_unicode_entry_offset(gk, ix);
            }
        }
    }
    Py_END_CRITICAL_SECTION();
    PyErr_Clear();
    if (guard != 0) {
        _Py_atomic_store_uint64_relaxed(&cell->entry, entry);
        _Py_atomic_store_uint64_relaxed(&cell->guard, guard);
    }
}


// Watched globals (docs/55). The versioned cell above re-proves on every read what rarely changes: that the dicts'
// keys are the ones the entry offset was taken in. A dict watcher proves it once - CPython calls it, under the dict's
// critical section, BEFORE every change to the dict (the mechanism its own optimizer turns globals into constants
// with) - so a cell can hold the value itself: `ref`, written here under both dicts' critical sections, zeroed by the
// watcher before the name's value changes in the dict it was found in (or the name appears in the globals that
// shadowed it), before the dict is cleared, cloned over or deallocated. The generated code reads one word, whose two
// low bits (an object pointer has none) say what the value was when the cell filled:
//
//   - 1, immortal (None, a small int, an interned str - immortal for good): the word IS the stackref,
//     PyStackRef_FromPyObjectImmortal's; pushed as it stands.
//   - 3, deferred refcounting (a function, a class, a module): pushed tagged with no refcount, which is what
//     _Py_TryIncrefCompareStackRef makes of such a value - after the same test it makes, the object's deferred bit
//     read at the push. (CPython clears that bit in one place a live object can be: the collections of interpreter
//     shutdown. Read at the push, the cell depends on nothing about when that happens.) A reader that loaded the
//     word just before the watcher zeroed it holds what the name held a moment ago, and the object outlives the
//     read: a deferred object is freed only by a collection, which stops the world at a safepoint the reader has
//     not reached.
//   - 0, any other object, borrowed: the reader takes its reference by _Py_TryIncrefCompare against the cell word
//     itself - the watcher zeroes the word before the dict lets go of the object, so an increment that still finds
//     the word unchanged was taken while the dict held it (the object's memory staying valid meanwhile is QSBR's
//     guarantee, as for a dict entry read without the lock).
//
// Which dicts: the cell's code runs with exactly one globals/builtins pair - the generated code checks the frame's
// against the pair it was compiled for on entry, an inlined body names its function's - so a cell is only ever
// registered under that pair, and a registration ends with the dict (DEALLOCATED) or the cell block (released by its
// owner before it is freed: the block is allocated here for that reason).
//
// A name whose value keeps changing is not worth watching - every change costs the watcher a lookup, every read after
// it a refill: past PAAL_GLOBAL_WATCH_MAX_MUTATIONS events the name is left to the versioned cell, which a changed
// value never invalidates.
struct PaalWatchedName {
    PyObject *name;                       // an interned, immortal str: compared by identity, no reference held
    std::unordered_set<uint64_t *> refs;  // the `ref` word of every cell planned on the name in this dict
    uint32_t mutations;                   // watcher events seen for the name
};

struct PaalWatchedDict {
    std::unordered_map<Py_hash_t, std::vector<PaalWatchedName>> names;
};

struct PaalGlobalWatch {
    // never held across anything that can run Python, collect, or stop the world; taken without detaching, so a
    // holder of a dict's critical section keeps it while waiting
    PyMutex mutex;
    std::unordered_map<PyObject *, PaalWatchedDict> dicts;
};

static const uint32_t PAAL_GLOBAL_WATCH_MAX_MUTATIONS = 8;
static const uint64_t PAAL_GLOBAL_REF_IMMORTAL = 1;  // (== Py_TAG_DEFERRED: the word is the stackref)
static const uint64_t PAAL_GLOBAL_REF_DEFERRED = 3;
static_assert(PAAL_GLOBAL_REF_IMMORTAL == Py_TAG_DEFERRED, "an immortal's cell word is its stackref");
static int paal_global_watcher_id = -1;
static PaalGlobalWatch *paal_global_watch = nullptr;  // allocated once, never freed (watchers fire to the very end)


static void
paal_watched_name_clear(PaalWatchedName &wn)
{
    for (uint64_t *ref : wn.refs) {
        _Py_atomic_store_uint64(ref, 0);  // (sequentially consistent: the compare half of a reader's increment sees it)
    }
}


static int
paal_global_watcher(PyDict_WatchEvent event, PyObject *dict, PyObject *key, PyObject *Py_UNUSED(new_value))
{
    PaalGlobalWatch *w = paal_global_watch;
    if (w == nullptr) {
        return 0;
    }
    bool keyed = (event == PyDict_EVENT_ADDED || event == PyDict_EVENT_MODIFIED || event == PyDict_EVENT_DELETED) &&
        key != nullptr && PyUnicode_CheckExact(key);
    Py_hash_t hash = keyed ? PyObject_Hash(key) : 0;  // (an exact str's: cached or computed, never Python)
    PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
    auto it = w->dicts.find(dict);
    if (it != w->dicts.end()) {
        if (keyed) {
            auto names = it->second.names.find(hash);
            if (names != it->second.names.end()) {
                for (PaalWatchedName &wn : names->second) {
                    if (wn.name == key || PyUnicode_Equal(wn.name, key) == 1) {
                        paal_watched_name_clear(wn);
                        if (wn.mutations < PAAL_GLOBAL_WATCH_MAX_MUTATIONS) {
                            wn.mutations++;
                        }
                    }
                }
            }
        } else {
            // cleared, cloned over, deallocated - or a key that is not an exact str, which may equal any name
            for (auto &names : it->second.names) {
                for (PaalWatchedName &wn : names.second) {
                    paal_watched_name_clear(wn);
                }
            }
            if (event == PyDict_EVENT_DEALLOCATED) {
                w->dicts.erase(it);
            }
        }
    }
    PyMutex_Unlock(&w->mutex);
    return 0;
}


// Under the registry's mutex and `dict`'s critical section: put the cell's word among those the watcher zeroes for
// `name` in `dict` (watching the dict from now on if it was not). False: the name is no longer watched, or the
// registry could not grow.
static bool
paal_global_watch_register(PaalGlobalWatch *w, PyObject *dict, PyObject *name, Py_hash_t hash, uint64_t *ref)
{
    try {
        auto [it, fresh] = w->dicts.try_emplace(dict);
        if (fresh && PyDict_Watch(paal_global_watcher_id, dict) < 0) {
            PyErr_Clear();
            w->dicts.erase(it);
            return false;
        }
        std::vector<PaalWatchedName> &names = it->second.names[hash];
        for (PaalWatchedName &wn : names) {
            if (wn.name == name) {
                if (wn.mutations >= PAAL_GLOBAL_WATCH_MAX_MUTATIONS) {
                    return false;
                }
                wn.refs.insert(ref);
                return true;
            }
        }
        names.push_back(PaalWatchedName{name, {ref}, 0});
        return true;
    } catch (...) {
        return false;
    }
}


// Fill the cell's watched word from the live dicts (see above), as paal_global_cell_fill plans the versioned words:
// under both critical sections, str-keyed combined tables only, the name in globals or - absent there - in builtins.
// Runs no Python.
static void
paal_global_watch_fill(PyDictObject *globals, PyDictObject *builtins, PyObject *name, PaalGlobalCell *cell)
{
    PaalGlobalWatch *w = paal_global_watch;
    if (w == nullptr || paal_global_watcher_id < 0 || !PyUnicode_CHECK_INTERNED(name) || !_Py_IsImmortal(name)) {
        return;
    }
    Py_hash_t hash = PyObject_Hash(name);
    Py_BEGIN_CRITICAL_SECTION2(reinterpret_cast<PyObject *>(globals), reinterpret_cast<PyObject *>(builtins));
    PyObject *value = nullptr;
    bool from_builtins = false;
    PyDictKeysObject *gk = globals->ma_keys;
    if (gk->dk_kind == DICT_KEYS_UNICODE) {
        Py_ssize_t ix = paal_unicode_keys_index(gk, name);
        if (ix >= 0) {
            value = DK_UNICODE_ENTRIES(gk)[ix].me_value;
        } else if (globals != builtins && builtins->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
            PyDictKeysObject *bk = builtins->ma_keys;
            Py_ssize_t bix = paal_unicode_keys_index(bk, name);
            if (bix >= 0) {
                value = DK_UNICODE_ENTRIES(bk)[bix].me_value;
                from_builtins = true;
            }
        }
    }
    if (value != nullptr) {
        uint64_t bits = reinterpret_cast<uintptr_t>(value);
        if (_Py_IsImmortal(value)) {
            bits |= PAAL_GLOBAL_REF_IMMORTAL;
        }
        else if (_PyObject_HasDeferredRefcount(value)) {
            bits |= PAAL_GLOBAL_REF_DEFERRED;
        }
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        // (the builtin form is watched in both: the name appearing in globals shadows it)
        bool ok = paal_global_watch_register(w, reinterpret_cast<PyObject *>(globals), name, hash, &cell->ref) &&
            (!from_builtins ||
             paal_global_watch_register(w, reinterpret_cast<PyObject *>(builtins), name, hash, &cell->ref));
        PyMutex_Unlock(&w->mutex);
        if (ok) {
            // still under the critical sections: no change to either dict - so no watcher event - since the lookup
            _Py_atomic_store_uint64(&cell->ref, bits);
        }
    }
    Py_END_CRITICAL_SECTION2();
    PyErr_Clear();  // (as paal_global_cell_fill: the scan cannot fail, but never leak an error from it)
}


// The watched word's miss, from generated code: (re)fill it - throttled as the versioned words' refill is, so a name
// that left the watch (or dicts that never qualify) costs a countdown - and return; the generated code goes on to the
// versioned cell. Runs no Python. `_in` for explicit dicts (an inlined body's own), else the running frame's.
static void
paal_global_watch_refill_in(PyObject *globals, PyObject *builtins, PyObject *name, PaalGlobalCell *cell)
{
    uint64_t t = _Py_atomic_load_uint64_relaxed(&cell->watch_throttle);
    if ((t >> 8) != 0) {
        _Py_atomic_store_uint64_relaxed(&cell->watch_throttle, t - 256);
        return;
    }
    if (PyDict_CheckExact(globals) && PyDict_CheckExact(builtins) && PyUnicode_CheckExact(name)) {
        paal_global_watch_fill(reinterpret_cast<PyDictObject *>(globals),
                               reinterpret_cast<PyDictObject *>(builtins), name, cell);
    }
    uint64_t exp = t & 0xff;
    if (exp < 12) {
        exp++;
    }
    _Py_atomic_store_uint64_relaxed(&cell->watch_throttle, ((((uint64_t)1 << exp) - 1) << 8) | exp);
}


// A block of cells for the generated code of one compile (docs/55): zeroed, owned by the compiled metadata, and
// released through paal_global_cells_release - which first takes its words out of the watch registry, so the watcher
// never writes to freed memory. (A block never released is merely leaked.)
uintptr_t
paal_global_cells_alloc(size_t nbytes)
{
    return reinterpret_cast<uintptr_t>(PyMem_RawCalloc(1, nbytes == 0 ? 1 : nbytes));
}


void
paal_global_cells_release(uintptr_t addr, size_t nbytes)
{
    uint64_t *lo = reinterpret_cast<uint64_t *>(addr);
    uint64_t *hi = reinterpret_cast<uint64_t *>(addr + nbytes);
    PaalGlobalWatch *w = paal_global_watch;
    if (w != nullptr) {
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        for (auto &dict : w->dicts) {
            for (auto &names : dict.second.names) {
                for (PaalWatchedName &wn : names.second) {
                    for (auto ref = wn.refs.begin(); ref != wn.refs.end();) {
                        ref = (*ref >= lo && *ref < hi) ? wn.refs.erase(ref) : std::next(ref);
                    }
                }
            }
        }
        PyMutex_Unlock(&w->mutex);
    }
    PyMem_RawFree(reinterpret_cast<void *>(addr));
}


// Whether globals can be watched at all: the interpreter had a dict watcher id to spare (asked for once).
bool
paal_global_watch_available(void)
{
    static PyMutex once;
    PyMutex_LockFlags(&once, _Py_LOCK_DONT_DETACH);
    if (paal_global_watch == nullptr) {
        PaalGlobalWatch *w = new (std::nothrow) PaalGlobalWatch();
        if (w != nullptr) {
            int id = PyDict_AddWatcher(paal_global_watcher);
            if (id < 0) {
                PyErr_Clear();
            }
            paal_global_watcher_id = id;
            paal_global_watch = w;
        }
    }
    PyMutex_Unlock(&once);
    return paal_global_watch != nullptr && paal_global_watcher_id >= 0;
}


// === Watcher-driven compile dependencies (dict keys, types, functions) ===
//
// Each compiled artifact that elides invariant guards owns one PaalDepBlock whose first word (`valid`, initialized to
// 1) is registered with CPython's dict, type, and function watchers. Any mutation of a watched dict key, type (or base
// type), or function atomically zeroes `valid` to 0. Compiled code checks `*(uint64_t *)addr != 0` at entry and after
// clobbering call-outs instead of executing per-site GuardGlobal / GuardFunction / GuardClassVersion / tp_version_tag
// checks.

struct PaalTypeWatch {
    PyMutex mutex;
    std::unordered_map<PyTypeObject *, std::unordered_set<uint64_t *>> types;
};

struct PaalFuncWatch {
    PyMutex mutex;
    std::unordered_map<PyFunctionObject *, std::unordered_set<uint64_t *>> funcs;
    uintptr_t count;  // relaxed fast-path gate for MODIFY_* events when empty
};

static int paal_type_watcher_id = -1;
static PaalTypeWatch *paal_type_watch = nullptr;
static int paal_func_watcher_id = -1;
static PaalFuncWatch *paal_func_watch = nullptr;


static int
paal_type_watcher(PyTypeObject *type)
{
    PaalTypeWatch *tw = paal_type_watch;
    if (tw == nullptr) {
        return 0;
    }
    PyMutex_LockFlags(&tw->mutex, _Py_LOCK_DONT_DETACH);
    auto it = tw->types.find(type);
    if (it != tw->types.end()) {
        for (uint64_t *ref : it->second) {
            _Py_atomic_store_uint64(ref, 0);
        }
        tw->types.erase(it);
    }
    PyMutex_Unlock(&tw->mutex);
    return 0;
}


static bool
paal_type_watch_available(void)
{
    static PyMutex once;
    PyMutex_LockFlags(&once, _Py_LOCK_DONT_DETACH);
    if (paal_type_watch == nullptr) {
        PaalTypeWatch *tw = new (std::nothrow) PaalTypeWatch();
        if (tw != nullptr) {
            int id = PyType_AddWatcher(paal_type_watcher);
            if (id < 0) {
                PyErr_Clear();
            }
            paal_type_watcher_id = id;
            paal_type_watch = tw;
        }
    }
    PyMutex_Unlock(&once);
    return paal_type_watch != nullptr && paal_type_watcher_id >= 0;
}


static int
paal_func_watcher(PyFunction_WatchEvent event, PyFunctionObject *func, PyObject *Py_UNUSED(new_value))
{
    // CREATE (0) and DESTROY (1): watched functions are pinned by DepSet until unregistered, so only MODIFY_* matter.
    if (__builtin_expect(event < PyFunction_EVENT_MODIFY_CODE, 1)) {
        return 0;
    }
    PaalFuncWatch *fw = paal_func_watch;
    if (fw == nullptr || _Py_atomic_load_uintptr_relaxed(&fw->count) == 0) {
        return 0;
    }
    PyMutex_LockFlags(&fw->mutex, _Py_LOCK_DONT_DETACH);
    auto it = fw->funcs.find(func);
    if (it != fw->funcs.end()) {
        for (uint64_t *ref : it->second) {
            _Py_atomic_store_uint64(ref, 0);
        }
        fw->funcs.erase(it);
        _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
    }
    PyMutex_Unlock(&fw->mutex);
    return 0;
}


static bool
paal_func_watch_available(void)
{
    static PyMutex once;
    PyMutex_LockFlags(&once, _Py_LOCK_DONT_DETACH);
    if (paal_func_watch == nullptr) {
        PaalFuncWatch *fw = new (std::nothrow) PaalFuncWatch();
        if (fw != nullptr) {
            fw->count = 0;
            int id = PyFunction_AddWatcher(paal_func_watcher);
            if (id < 0) {
                PyErr_Clear();
            }
            paal_func_watcher_id = id;
            paal_func_watch = fw;
        }
    }
    PyMutex_Unlock(&once);
    return paal_func_watch != nullptr && paal_func_watcher_id >= 0;
}


struct PaalDepDictKey {
    PyObject *dict;
    Py_hash_t hash;
    PyObject *name;
};

struct PaalDepBlock {
    uint64_t valid;  // first field: address of block == address of valid word
    std::vector<PaalDepDictKey> dict_keys;
    std::vector<PyTypeObject *> types;
    std::vector<PyFunctionObject *> funcs;
};


uintptr_t
paal_deps_alloc(void)
{
    PaalDepBlock *b = new (std::nothrow) PaalDepBlock();
    if (b == nullptr) {
        return 0;
    }
    b->valid = 1;
    return reinterpret_cast<uintptr_t>(b);
}


void
paal_deps_release(uintptr_t addr)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    if (b == nullptr) {
        return;
    }
    uint64_t *ref = &b->valid;
    if (!b->dict_keys.empty() && paal_global_watch != nullptr) {
        PaalGlobalWatch *w = paal_global_watch;
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        for (const PaalDepDictKey &dk : b->dict_keys) {
            auto dit = w->dicts.find(dk.dict);
            if (dit == w->dicts.end()) {
                continue;
            }
            auto nit = dit->second.names.find(dk.hash);
            if (nit == dit->second.names.end()) {
                continue;
            }
            for (PaalWatchedName &wn : nit->second) {
                if (wn.name == dk.name) {
                    wn.refs.erase(ref);
                }
            }
        }
        PyMutex_Unlock(&w->mutex);
    }
    if (!b->types.empty() && paal_type_watch != nullptr) {
        PaalTypeWatch *tw = paal_type_watch;
        PyMutex_LockFlags(&tw->mutex, _Py_LOCK_DONT_DETACH);
        for (PyTypeObject *cls : b->types) {
            auto it = tw->types.find(cls);
            if (it != tw->types.end()) {
                it->second.erase(ref);
                if (it->second.empty()) {
                    tw->types.erase(it);
                }
            }
        }
        PyMutex_Unlock(&tw->mutex);
    }
    if (!b->funcs.empty() && paal_func_watch != nullptr) {
        PaalFuncWatch *fw = paal_func_watch;
        PyMutex_LockFlags(&fw->mutex, _Py_LOCK_DONT_DETACH);
        for (PyFunctionObject *fn : b->funcs) {
            auto it = fw->funcs.find(fn);
            if (it != fw->funcs.end()) {
                it->second.erase(ref);
                if (it->second.empty()) {
                    fw->funcs.erase(it);
                }
            }
        }
        _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
        PyMutex_Unlock(&fw->mutex);
    }
    delete b;
}


int
paal_deps_watch_global(uintptr_t addr, PyObject *globals, PyObject *builtins, PyObject *name, PyObject *expected)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    if (b == nullptr || !paal_global_watch_available() ||
            !PyDict_CheckExact(globals) || !PyDict_CheckExact(builtins) ||
            !PyUnicode_CheckExact(name) || !PyUnicode_CHECK_INTERNED(name) || !_Py_IsImmortal(name)) {
        return 0;
    }
    PaalGlobalWatch *w = paal_global_watch;
    Py_hash_t hash = PyObject_Hash(name);
    bool ok = false;
    bool from_builtins = false;
    Py_BEGIN_CRITICAL_SECTION2(globals, builtins);
    PyObject *value = nullptr;
    PyDictObject *gd = reinterpret_cast<PyDictObject *>(globals);
    PyDictObject *bd = reinterpret_cast<PyDictObject *>(builtins);
    if (gd->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
        Py_ssize_t ix = paal_unicode_keys_index(gd->ma_keys, name);
        if (ix >= 0) {
            value = DK_UNICODE_ENTRIES(gd->ma_keys)[ix].me_value;
        }
        else if (globals != builtins && bd->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
            Py_ssize_t bix = paal_unicode_keys_index(bd->ma_keys, name);
            if (bix >= 0) {
                value = DK_UNICODE_ENTRIES(bd->ma_keys)[bix].me_value;
                from_builtins = true;
            }
        }
    }
    if (value == expected) {
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        ok = paal_global_watch_register(w, globals, name, hash, &b->valid) &&
            (!from_builtins || paal_global_watch_register(w, builtins, name, hash, &b->valid));
        PyMutex_Unlock(&w->mutex);
    }
    Py_END_CRITICAL_SECTION2();
    PyErr_Clear();
    if (ok) {
        try {
            b->dict_keys.push_back(PaalDepDictKey{globals, hash, name});
            if (from_builtins) {
                b->dict_keys.push_back(PaalDepDictKey{builtins, hash, name});
            }
        } catch (...) {
            ok = false;
        }
    }
    return ok ? 1 : 0;
}


int
paal_deps_watch_type(uintptr_t addr, PyObject *cls_obj, uint32_t expected_version)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    if (b == nullptr || expected_version == 0 || !PyType_Check(cls_obj) || !paal_type_watch_available()) {
        return 0;
    }
    PyTypeObject *cls = reinterpret_cast<PyTypeObject *>(cls_obj);
    // Watch BEFORE locking tw->mutex to match CPython's lock order (PyType_Modified -> types.mutex -> tw->mutex).
    if (PyType_Watch(paal_type_watcher_id, cls_obj) < 0) {
        PyErr_Clear();
        return 0;
    }
    PaalTypeWatch *tw = paal_type_watch;
    bool ok = false;
    PyMutex_LockFlags(&tw->mutex, _Py_LOCK_DONT_DETACH);
    try {
        auto &refs = tw->types[cls];
        bool inserted = refs.insert(&b->valid).second;
        if (FT_ATOMIC_LOAD_UINT_RELAXED(cls->tp_version_tag) == expected_version) {
            ok = true;
            if (inserted) {
                b->types.push_back(cls);
            }
        }
        else if (inserted) {
            refs.erase(&b->valid);
            if (refs.empty()) {
                tw->types.erase(cls);
            }
        }
    } catch (...) {
        ok = false;
    }
    PyMutex_Unlock(&tw->mutex);
    return ok ? 1 : 0;
}


int
paal_deps_watch_func(
    uintptr_t addr,
    PyObject *func_obj,
    PyObject *expected_code,
    PyObject *expected_defaults,
    PyObject *expected_kwdefaults,
    uint32_t expected_version)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    if (b == nullptr || !PyFunction_Check(func_obj) || !paal_func_watch_available()) {
        return 0;
    }
    PyFunctionObject *fn = reinterpret_cast<PyFunctionObject *>(func_obj);
    PyObject *want_defs = expected_defaults == Py_None ? nullptr : expected_defaults;
    PyObject *want_kwdefs = expected_kwdefaults == Py_None ? nullptr : expected_kwdefaults;
    PaalFuncWatch *fw = paal_func_watch;
    bool ok = false;
    PyMutex_LockFlags(&fw->mutex, _Py_LOCK_DONT_DETACH);
    try {
        auto &refs = fw->funcs[fn];
        bool inserted = refs.insert(&b->valid).second;
        _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
        if (fn->func_code == expected_code &&
                fn->func_defaults == want_defs &&
                fn->func_kwdefaults == want_kwdefs &&
                paal_function_is_plain(func_obj) &&
                (expected_version == 0 || fn->func_version == expected_version)) {
            ok = true;
            if (inserted) {
                b->funcs.push_back(fn);
            }
        }
        else if (inserted) {
            refs.erase(&b->valid);
            if (refs.empty()) {
                fw->funcs.erase(fn);
                _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
            }
        }
    } catch (...) {
        ok = false;
    }
    PyMutex_Unlock(&fw->mutex);
    return ok ? 1 : 0;
}


int
paal_deps_is_valid(uintptr_t addr)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    return b != nullptr && _Py_atomic_load_uint64_relaxed(&b->valid) != 0 ? 1 : 0;
}


// BUILD_SLICE(oparg): construct a slice object from the args[oparg] window (start, stop, [step]). PySlice_New borrows
// its args (increfs into the slice), so the generated code closes the inputs afterward like the other BUILD_* ops.
static PyObject *
paal_build_slice_obj(_PyStackRef *args, int oparg)
{
    PyObject *start = PyStackRef_AsPyObjectBorrow(args[0]);
    PyObject *stop = PyStackRef_AsPyObjectBorrow(args[1]);
    PyObject *step = oparg == 3 ? PyStackRef_AsPyObjectBorrow(args[2]) : nullptr;
    return PySlice_New(start, stop, step);
}


// Class-body / module-scope name resolution: these use the frame's f_locals as a *mapping* (a real dict) rather than
// fast localsplus, so each shim folds the corresponding ceval body. NAME_ERROR_MSG is interpreter-internal; inlined.
static const char paal_name_error_msg[] = "name '%.200s' is not defined";


// LOAD_NAME: f_locals -> globals -> builtins. Owned value or NULL (with the exception set).
static PyObject *
paal_load_name(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg)
{
    PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, oparg);
    return _PyEval_LoadName(tstate, frame, name);
}


// STORE_NAME: bind name in f_locals (dict-exact fast path, else the general mapping protocol). 0 / -1. v is borrowed.
static int
paal_store_name(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg, PyObject *v)
{
    PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, oparg);
    PyObject *ns = frame->f_locals;
    if (ns == nullptr) {
        _PyErr_Format(tstate, PyExc_SystemError, "no locals found when storing %R", name);
        return -1;
    }
    return PyDict_CheckExact(ns) ? PyDict_SetItem(ns, name, v) : PyObject_SetItem(ns, name, v);
}


// DELETE_NAME: unbind name in f_locals; a missing name is a NameError. 0 / -1.
static int
paal_delete_name(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg)
{
    PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, oparg);
    PyObject *ns = frame->f_locals;
    if (ns == nullptr) {
        _PyErr_Format(tstate, PyExc_SystemError, "no locals when deleting %R", name);
        return -1;
    }
    if (PyObject_DelItem(ns, name) != 0) {
        _PyEval_FormatExcCheckArg(tstate, PyExc_NameError, paal_name_error_msg, name);
        return -1;
    }
    return 0;
}


// LOAD_LOCALS: push the frame's locals mapping. Owned (new ref) or NULL.
static PyObject *
paal_load_locals(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    PyObject *l = frame->f_locals;
    if (l == nullptr) {
        _PyErr_SetString(tstate, PyExc_SystemError, "no locals found");
        return nullptr;
    }
    return Py_NewRef(l);
}


// LOAD_FROM_DICT_OR_GLOBALS: class-body name resolution - the given mapping (class/module dict), then globals+builtins.
// mapping is borrowed. Owned value or NULL.
static PyObject *
paal_load_from_dict_or_globals(
    PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg, PyObject *mapping)
{
    PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, oparg);
    PyObject *v_o;
    if (PyMapping_GetOptionalItem(mapping, name, &v_o) < 0) {
        return nullptr;
    }
    if (v_o != nullptr) {
        return v_o;
    }
    PyObject *globals = frame->f_globals;
    PyObject *builtins = frame->f_builtins;
    if (PyDict_CheckExact(globals) && PyDict_CheckExact(builtins)) {
        _PyStackRef ref;  // the free-threaded-safe path (as in paal_load_global); sets NameError on a miss
        _PyEval_LoadGlobalStackRef(globals, builtins, name, &ref);
        return PyStackRef_IsNull(ref) ? nullptr : PyStackRef_AsPyObjectSteal(ref);
    }
    // slow path: globals then builtins are arbitrary mappings
    if (PyMapping_GetOptionalItem(globals, name, &v_o) < 0) {
        return nullptr;
    }
    if (v_o == nullptr) {
        if (PyMapping_GetOptionalItem(builtins, name, &v_o) < 0) {
            return nullptr;
        }
        if (v_o == nullptr) {
            _PyEval_FormatExcCheckArg(tstate, PyExc_NameError, paal_name_error_msg, name);
            return nullptr;
        }
    }
    return v_o;
}


// LOAD_FROM_DICT_OR_DEREF: class-body free-var resolution - the class dict, then the cell at localsplus[oparg]. The
// class_dict is borrowed; the name comes from co_localsplusnames[oparg]. Owned value or NULL.
static PyObject *
paal_load_from_dict_or_deref(
    PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg, PyObject *class_dict)
{
    PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_localsplusnames, oparg);
    PyObject *value_o;
    if (PyMapping_GetOptionalItem(class_dict, name, &value_o) < 0) {
        return nullptr;
    }
    if (value_o == nullptr) {
        PyObject *cell = PyStackRef_AsPyObjectBorrow(_PyFrame_GetLocalsArray(frame)[oparg]);
        value_o = PyCell_GetRef(reinterpret_cast<PyCellObject *>(cell));
        if (value_o == nullptr) {
            _PyEval_FormatExcUnbound(tstate, _PyFrame_GetCode(frame), static_cast<int>(oparg));
            return nullptr;
        }
    }
    return value_o;
}


// LOAD_ATTR (classic form, oparg&1 == 0): owner.name via PyObject_GetAttr. Returns an owned attribute or NULL.
static PyObject *
paal_getattr(PyThreadState *tstate, _PyInterpreterFrame *frame, PyObject *owner, uint32_t oparg)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    PyObject *name = PyTuple_GET_ITEM(code->co_names, oparg >> 1);
    PyObject *res = PyObject_GetAttr(owner, name);
    if (_Py_atomic_load_int_relaxed(&paal_rt_diag_attr_misses)) {
        // (frame->instr_ptr is this LOAD_ATTR, set before the call; the bytecode may be a thread-local copy)
        Py_ssize_t units = frame->instr_ptr - _PyFrame_GetBytecode(frame);
        paal_rt_count_attr_miss(code, units * static_cast<Py_ssize_t>(sizeof(_Py_CODEUNIT)));
    }
    return res;
}


static PyObject *paal_load_class(PyObject *owner);
static PyObject *paal_name_class = nullptr;  // '__class__'

// Cached Generic LOAD_ATTR (plain form): 8-way single-word lock-free per-site cache (`words[0..7]`) plus a refill
// budget (`words[8]`) so thrashing megamorphic sites never re-plan repeatedly. Handles inline values and __slots__.
static PyObject *
paal_getattr_site(PyThreadState *tstate, _PyInterpreterFrame *frame, PyObject *owner, uint32_t oparg, uint64_t *words)
{
    (void)tstate;
    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (_Py_atomic_load_int_relaxed(&paal_rt_diag_attr_misses)) {
        Py_ssize_t units = frame->instr_ptr - _PyFrame_GetBytecode(frame);
        paal_rt_count_attr_miss(code, units * static_cast<Py_ssize_t>(sizeof(_Py_CODEUNIT)));
    }
    PyObject *name = PyTuple_GET_ITEM(code->co_names, oparg >> 1);
    if (name == _Py_atomic_load_ptr_relaxed(&paal_name_class)) {
        PyObject *cls = paal_load_class(owner);
        if (cls != nullptr) {
            return cls;
        }
    }
    PyTypeObject *tp = Py_TYPE(owner);
    uint32_t ver = FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag);
    bool same_ver = false;
    if (ver != 0) {
        size_t idx = (ver ^ (ver >> 5)) & 7;
        uint64_t w0 = _Py_atomic_load_uint64_relaxed(&words[idx]);
        if (static_cast<uint32_t>(w0 >> 32) == ver) {
            same_ver = true;
            unsigned kind = static_cast<unsigned>(w0 & 0xf);
            Py_ssize_t val_off = static_cast<Py_ssize_t>((w0 >> 16) & 0xffff);
            if (kind == PAAL_ATTR_INLINE) {
                Py_ssize_t valid_off = static_cast<Py_ssize_t>((w0 >> 4) & 0xfff);
                if (FT_ATOMIC_LOAD_UINT8(*reinterpret_cast<uint8_t *>(reinterpret_cast<char *>(owner) + valid_off))) {
                    PyObject *v = _Py_TryXGetRef(
                        reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + val_off));
                    if (v != nullptr) {
                        return v;
                    }
                }
            }
            else if (kind == PAAL_ATTR_SLOT) {
                PyObject *v = _Py_TryXGetRef(
                    reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + val_off));
                if (v != nullptr) {
                    return v;
                }
            }
        }
    }
    PyObject *res = PyObject_GetAttr(owner, name);
    if (res != nullptr && !same_ver && Py_TYPE(owner) == tp) {
        uint64_t fills = _Py_atomic_load_uint64_relaxed(&words[8]);
        if (fills < 32) {
            _Py_atomic_store_uint64_relaxed(&words[8], fills + 1);
            uint64_t nw0 = paal_plan_attr_site(tp, name);
            if (nw0 != 0) {
                uint32_t nver = static_cast<uint32_t>(nw0 >> 32);
                size_t nidx = (nver ^ (nver >> 5)) & 7;
                _Py_atomic_store_uint64_relaxed(&words[nidx], nw0);
            }
        }
    }
    return res;
}


// Container builds (BUILD_LIST/TUPLE/SET/MAP). `values` points at the first element's operand-stack slot. Like CALL,
// these do NOT consume the input stackrefs: they build the container from borrowed values (incref'ing each in), and the
// generated code closes the inputs on success / leaves them live for teardown on error. Return an owned container or
// NULL. (This is simpler than the interpreter's steal-on-success, at the cost of a refcount round-trip per element.)
static PyObject *
paal_build_list(_PyStackRef *values, int oparg)
{
    PyObject *list = PyList_New(oparg);
    if (list == nullptr) {
        return nullptr;
    }
    for (int i = 0; i < oparg; i++) {
        PyList_SET_ITEM(list, i, Py_NewRef(PyStackRef_AsPyObjectBorrow(values[i])));
    }
    return list;
}


// BUILD_TUPLE leaves a tuple out of the collector's sight when no item's type is one the collector looks at
// (_PyTuple_FromStackRefStealOnSuccess, gh-139951): a tuple of numbers and strings is nothing to traverse, and a
// program makes them constantly. PyTuple_New tracks what it makes, so the same decision is made here, on the items'
// types as ceval makes it, before anything else can see the tuple.
static PyObject *
paal_build_tuple(_PyStackRef *values, int oparg)
{
    PyObject *tup = PyTuple_New(oparg);
    if (tup == nullptr) {
        return nullptr;
    }
    bool track = false;
    for (int i = 0; i < oparg; i++) {
        PyObject *item = PyStackRef_AsPyObjectBorrow(values[i]);
        track = track || PyType_IS_GC(Py_TYPE(item));
        PyTuple_SET_ITEM(tup, i, Py_NewRef(item));
    }
    if (!track && oparg != 0) {  // (the empty tuple is the one there is: not this call's to change)
        PyObject_GC_UnTrack(tup);
    }
    return tup;
}


// Pure HIR container builders that steal owned stackrefs directly (and incref borrowed/deferred ones) with zero
// refcount round-trips on owned items. Never run Python (GC in 3.14t is deferred to eval_breaker).
static PyObject *
paal_make_tuple_steal(_PyStackRef *values, Py_ssize_t n)
{
    PyObject *tup = PyTuple_New(n);
    if (tup == nullptr) {
        return nullptr;
    }
    bool track = false;
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *item = PyStackRef_AsPyObjectSteal(values[i]);
        track = track || PyType_IS_GC(Py_TYPE(item));
        PyTuple_SET_ITEM(tup, i, item);
    }
    if (!track && n != 0) {
        PyObject_GC_UnTrack(tup);
    }
    return tup;
}


static PyObject *
paal_make_tuple1_steal(_PyStackRef a0)
{
    PyObject *tup = PyTuple_New(1);
    if (tup == nullptr) {
        return nullptr;
    }
    PyObject *i0 = PyStackRef_AsPyObjectSteal(a0);
    PyTuple_SET_ITEM(tup, 0, i0);
    if (!PyType_IS_GC(Py_TYPE(i0))) {
        PyObject_GC_UnTrack(tup);
    }
    return tup;
}


static PyObject *
paal_make_tuple2_steal(_PyStackRef a0, _PyStackRef a1)
{
    PyObject *tup = PyTuple_New(2);
    if (tup == nullptr) {
        return nullptr;
    }
    PyObject *i0 = PyStackRef_AsPyObjectSteal(a0);
    PyObject *i1 = PyStackRef_AsPyObjectSteal(a1);
    PyTuple_SET_ITEM(tup, 0, i0);
    PyTuple_SET_ITEM(tup, 1, i1);
    if (!PyType_IS_GC(Py_TYPE(i0)) && !PyType_IS_GC(Py_TYPE(i1))) {
        PyObject_GC_UnTrack(tup);
    }
    return tup;
}


static PyObject *
paal_make_tuple3_steal(_PyStackRef a0, _PyStackRef a1, _PyStackRef a2)
{
    PyObject *tup = PyTuple_New(3);
    if (tup == nullptr) {
        return nullptr;
    }
    PyObject *i0 = PyStackRef_AsPyObjectSteal(a0);
    PyObject *i1 = PyStackRef_AsPyObjectSteal(a1);
    PyObject *i2 = PyStackRef_AsPyObjectSteal(a2);
    PyTuple_SET_ITEM(tup, 0, i0);
    PyTuple_SET_ITEM(tup, 1, i1);
    PyTuple_SET_ITEM(tup, 2, i2);
    if (!PyType_IS_GC(Py_TYPE(i0)) && !PyType_IS_GC(Py_TYPE(i1)) && !PyType_IS_GC(Py_TYPE(i2))) {
        PyObject_GC_UnTrack(tup);
    }
    return tup;
}


// Cold materialization of a VirtualSeqIter on deopt: steals `seq_ref` and constructs a real tuple_iterator or
// list_iterator positioned at `idx` (or exhausted if `idx < 0`). Runs no Python.
static PyObject *
paal_make_seq_iter_steal(_PyStackRef seq_ref, int64_t idx)
{
    PyObject *seq = PyStackRef_AsPyObjectSteal(seq_ref);
    PyObject *it = PyObject_GetIter(seq);
    Py_DECREF(seq);
    if (it == nullptr) {
        return nullptr;
    }
    if (Py_TYPE(it) == &PyTupleIter_Type) {
        _PyTupleIterObject *tit = reinterpret_cast<_PyTupleIterObject *>(it);
        // CPython 3.14t's tupleiter_next never checks it_seq == NULL (it keeps it_seq alive until dealloc and stops
        // when it_index >= PyTuple_GET_SIZE(it_seq)).
        Py_ssize_t sz = PyTuple_GET_SIZE(tit->it_seq);
        tit->it_index = (idx < 0 || idx > sz) ? sz : static_cast<Py_ssize_t>(idx);
    }
    else if (Py_TYPE(it) == &PyListIter_Type) {
        _PyListIterObject *lit = reinterpret_cast<_PyListIterObject *>(it);
        // Free-threaded list_iterator marks exhaustion via it_index = -1 while keeping it_seq valid.
        lit->it_index = (idx < 0) ? -1 : static_cast<Py_ssize_t>(idx);
    }
    return it;
}


// Cold materialization of a VirtualEnumIter on deopt: steals `seq_ref` and constructs a real `enumerate(seq_iter, idx)`
// using the public Python API (zero internal enumobject struct dependency). Runs no Python.
static PyObject *
paal_make_enum_iter_steal(_PyStackRef seq_ref, int64_t idx)
{
    PyObject *seq_iter = paal_make_seq_iter_steal(seq_ref, idx);
    if (seq_iter == nullptr) {
        return nullptr;
    }
    PyObject *start = PyLong_FromSsize_t(static_cast<Py_ssize_t>(idx < 0 ? 0 : idx));
    if (start == nullptr) {
        Py_DECREF(seq_iter);
        return nullptr;
    }
    PyObject *en = PyObject_CallFunctionObjArgs(
        reinterpret_cast<PyObject *>(&PyEnum_Type), seq_iter, start, nullptr);
    Py_DECREF(start);
    Py_DECREF(seq_iter);
    return en;
}


// Cold materialization of a VirtualRangeIter on deopt: constructs a real `range_iterator` positioned at
// (start=cur, len=max(0, rem), step=step). Runs no Python.
static PyObject *
paal_make_range_iter(int64_t cur, int64_t rem, int64_t step)
{
    PyObject *r = PyObject_CallFunction(
        reinterpret_cast<PyObject *>(&PyRange_Type), "lll", 0L, 0L, 1L);
    if (r == nullptr) {
        return nullptr;
    }
    PyObject *it = PyObject_GetIter(r);
    Py_DECREF(r);
    if (it == nullptr) {
        return nullptr;
    }
    if (Py_TYPE(it) == &PyRangeIter_Type) {
        _PyRangeIterObject *rit = reinterpret_cast<_PyRangeIterObject *>(it);
        rit->start = static_cast<long>(cur);
        rit->step = static_cast<long>(step);
        rit->len = static_cast<long>(rem < 0 ? 0 : rem);
    }
    return it;
}


// Cold materialization of a reverse VirtualSeqIter (`reversed(list|tuple)`) on deopt: steals `seq_ref` and
// positions the real reverse iterator at `idx` (or exhausted if `idx < 0` or `idx >= len(seq)`). Runs no Python.
static PyObject *
paal_make_rev_iter_steal(_PyStackRef seq_ref, int64_t idx)
{
    PyObject *seq = PyStackRef_AsPyObjectSteal(seq_ref);
    Py_ssize_t sz = (PyList_CheckExact(seq) || PyTuple_CheckExact(seq)) ? Py_SIZE(seq) : -1;
    PyObject *it = PyObject_CallOneArg(reinterpret_cast<PyObject *>(&PyReversed_Type), seq);
    Py_DECREF(seq);
    if (it == nullptr) {
        return nullptr;
    }
    Py_ssize_t pos = (idx < 0 || (sz >= 0 && idx >= sz)) ? -1 : static_cast<Py_ssize_t>(idx);
    PyObject *res = PyObject_CallMethod(it, "__setstate__", "n", pos);
    if (res == nullptr) {
        Py_DECREF(it);
        return nullptr;
    }
    Py_DECREF(res);
    return it;
}


// Cold locked fallback for VirtualSeqIter(list) (and list iteration in paal_rt_call_map_ctor) when another thread
// owns/resizes the list concurrently: returns a new ref to list[idx] if 0 <= idx < len(list), else nullptr.
PyObject *
paal_list_viter_next(PyObject *list, int64_t idx)
{
    if (idx < 0) {
        return nullptr;
    }
    PyObject *item = nullptr;
    Py_BEGIN_CRITICAL_SECTION(list);
    if (idx < PyList_GET_SIZE(list)) {
        item = Py_NewRef(PyList_GET_ITEM(list, static_cast<Py_ssize_t>(idx)));
    }
    Py_END_CRITICAL_SECTION();
    return item;
}


static PyObject *
paal_make_list_steal(_PyStackRef *values, Py_ssize_t n)
{
    PyObject *list = PyList_New(n);
    if (list == nullptr) {
        return nullptr;
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        PyList_SET_ITEM(list, i, PyStackRef_AsPyObjectSteal(values[i]));
    }
    return list;
}


static int
paal_list_append_steal(PyObject *list, _PyStackRef item)
{
    PyObject *obj = PyStackRef_AsPyObjectSteal(item);
    if (PyMutex_LockFast(&list->ob_mutex)) {
        int rc = _PyList_AppendTakeRef(reinterpret_cast<PyListObject *>(list), obj);
        PyMutex_Unlock(&list->ob_mutex);
        return rc;
    }
    int rc;
    Py_BEGIN_CRITICAL_SECTION(list);
    rc = _PyList_AppendTakeRef(reinterpret_cast<PyListObject *>(list), obj);
    Py_END_CRITICAL_SECTION();
    return rc;
}


// Pure C LIST_EXTEND / list.extend for an exact list with an exact list or tuple (zero Python callbacks, zero frame
// sync). Returns 0 on success, -1 on MemoryError, 1 if `seq` is not an exact list/tuple (leave to interpreter).
static int
paal_list_extend_seq(PyObject *list, PyObject *seq)
{
    if (PyTuple_CheckExact(seq)) {
        if (PyTuple_GET_SIZE(seq) == 0) {
            return 0;
        }
        return PyList_Extend(list, seq);
    }
    if (PyList_CheckExact(seq)) {
        if (PyList_GET_SIZE(seq) == 0) {
            return 0;
        }
        return PyList_Extend(list, seq);
    }
    return 1;
}


static PyObject *
paal_build_set(_PyStackRef *values, int oparg)
{
    PyObject *set = PySet_New(nullptr);
    if (set == nullptr) {
        return nullptr;
    }
    for (int i = 0; i < oparg; i++) {
        if (PySet_Add(set, PyStackRef_AsPyObjectBorrow(values[i])) < 0) {  // may raise (unhashable)
            Py_DECREF(set);
            return nullptr;
        }
    }
    return set;
}


static PyObject *
paal_build_map(_PyStackRef *values, int oparg)
{
    PyObject *map = PyDict_New();
    if (map == nullptr) {
        return nullptr;
    }
    for (int i = 0; i < oparg; i++) {
        PyObject *key = PyStackRef_AsPyObjectBorrow(values[2 * i]);
        PyObject *val = PyStackRef_AsPyObjectBorrow(values[2 * i + 1]);
        if (PyDict_SetItem(map, key, val) < 0) {  // may raise (unhashable key)
            Py_DECREF(map);
            return nullptr;
        }
    }
    return map;
}


// STORE_SUBSCR: container[sub] = v via PyObject_SetItem. Returns a non-null success sentinel or NULL on error, so the
// generated code's may-error NULL path applies (PyObject_SetItem itself returns int, which the recipe can't branch on).
static void *
paal_setitem(PyObject *container, PyObject *sub, PyObject *v)
{
    return PyObject_SetItem(container, sub, v) == 0 ? reinterpret_cast<void *>(1) : nullptr;
}


// The container-spread ops (`[*a]`, `{*a}`, `{**a}`, and `**kwargs` merge). Each borrows an oparg-deep target
// container plus the top iterable/mapping, updates the target in place, and returns 0 / -1. The stackrefs stay borrowed
// - the recipe closes the consumed top on success, frame teardown closes it on error (the may-error contract). Each
// shim folds in ceval's exact error-message rewrite so a bad spread raises the identical TypeError (conformance).

// LIST_EXTEND: list.extend(iterable). On a TypeError from a non-iterable, rewrite to CPython's "Value after * must be
// an iterable" message; _PyList_Extend returns None (owned) on success, which we drop.
static int
paal_list_extend(PyThreadState *tstate, PyObject *list, PyObject *iterable)
{
    PyObject *none_val = _PyList_Extend(reinterpret_cast<PyListObject *>(list), iterable);
    if (none_val == nullptr) {
        if (_PyErr_ExceptionMatches(tstate, PyExc_TypeError) &&
                Py_TYPE(iterable)->tp_iter == nullptr && !PySequence_Check(iterable)) {
            _PyErr_Clear(tstate);
            _PyErr_Format(tstate, PyExc_TypeError,
                          "Value after * must be an iterable, not %.200s", Py_TYPE(iterable)->tp_name);
        }
        return -1;
    }
    Py_DECREF(none_val);
    return 0;
}


// SET_ADD: set.add(v), borrowing both (the recipe closes v after). The DSL type-checks the operand first (gh-154902,
// new in 3.14.10): a module body's `__conditional_annotations__` is an ordinary global that user code can rebind, and
// PySet_Add alone would accept a set subclass and raise SystemError for anything else. Returns 0 / -1.
static int
paal_set_add(PyObject *set, PyObject *v)
{
    if (!PySet_CheckExact(set)) {
        PyErr_Format(PyExc_TypeError, "'%T' object is not a set", set);
        return -1;
    }
    return PySet_Add(set, v);
}


// SET_UPDATE: set.update(iterable). _PySet_Update already returns 0 / -1; no error rewrite in ceval.
static int
paal_set_update(PyObject *set, PyObject *iterable)
{
    return _PySet_Update(set, iterable);
}


// DICT_UPDATE: dict.update(mapping) (the `{**a}` / dict-display spread). On an AttributeError (no .keys()), rewrite to
// CPython's "object is not a mapping" TypeError.
static int
paal_dict_update(PyThreadState *tstate, PyObject *dict, PyObject *update)
{
    int err = PyDict_Update(dict, update);
    if (err < 0) {
        if (_PyErr_ExceptionMatches(tstate, PyExc_AttributeError)) {
            _PyErr_Format(tstate, PyExc_TypeError,
                          "'%.200s' object is not a mapping", Py_TYPE(update)->tp_name);
        }
        return -1;
    }
    return 0;
}


// DICT_MERGE: the `**kwargs` merge at a call site, which forbids duplicate keys (override==2). On error, ceval's
// _PyEval_FormatKwargsError produces the "got multiple values for keyword argument" / "keywords must be strings"
// message keyed off the callable, which the shim reproduces exactly.
static int
paal_dict_merge(PyThreadState *tstate, PyObject *callable, PyObject *dict, PyObject *update)
{
    int err = _PyDict_MergeEx(dict, update, 2);
    if (err < 0) {
        _PyEval_FormatKwargsError(tstate, callable, update);
        return -1;
    }
    return 0;
}


// UNARY_NOT: value is guaranteed a bool (a preceding TO_BOOL ensures it); flip it. Returns an immortal bool, no error.
static PyObject *
paal_unary_not(PyObject *value)
{
    return value == Py_False ? Py_True : Py_False;
}




// FOR_ITER's core: advance the iterator. Returns the next value (owned) on success. On NULL, the generated code
// distinguishes clean exhaustion from a real error by testing whether an exception is set - so here we swallow
// StopIteration (clearing it, leaving no exception = exhausted) but leave any other exception in place (= error).
// A missing tp_iternext is the not-an-iterator TypeError.
static PyObject *
paal_for_iter(PyThreadState *tstate, _PyStackRef iter)
{
    PyObject *iter_o = PyStackRef_AsPyObjectBorrow(iter);
    if (Py_TYPE(iter_o) == &PyGen_Type) {
        // a generator whose code is compiled is resumed directly (docs/72): ceval's FOR_ITER_GEN. What it returned
        // at its end is dropped, as the loop drops the StopIteration that would carry it - and none is made.
        PyObject *value;
        int how = paal_rt_gen_resume(tstate, reinterpret_cast<PyGenObject *>(iter_o), nullptr, &value);
        if (how == 0) {
            return value;
        }
        if (how != PAAL_GEN_NOT_TAKEN) {
            if (how == 1) {
                Py_DECREF(value);
            }
            return nullptr;  // exhausted with no exception set, or the generator's own error
        }
    }
    iternextfunc func = Py_TYPE(iter_o)->tp_iternext;
    if (func == nullptr) {
        PyErr_Format(PyExc_TypeError, "'%.100s' object is not an iterator", Py_TYPE(iter_o)->tp_name);
        return nullptr;
    }

    PyObject *next_o = func(iter_o);
    if (next_o == nullptr && PyErr_Occurred() && PyErr_ExceptionMatches(PyExc_StopIteration)) {
        PyErr_Clear();
    }
    return next_o;
}


// GET_YIELD_FROM_ITER (bytecodes.c, docs/61): a generator is its own iterator; so is a coroutine object, in a
// coroutine - in any other generator it cannot be yielded from; anything else is iterated. A new reference, or NULL
// with the error set.
static PyObject *
paal_get_yield_from_iter(_PyInterpreterFrame *frame, PyObject *iterable)
{
    if (PyCoro_CheckExact(iterable)) {
        if (!(_PyFrame_GetCode(frame)->co_flags & (CO_COROUTINE | CO_ITERABLE_COROUTINE))) {
            PyErr_SetString(PyExc_TypeError, "cannot 'yield from' a coroutine object in a non-coroutine generator");
            return nullptr;
        }
        return Py_NewRef(iterable);
    }
    if (PyGen_CheckExact(iterable)) {
        return Py_NewRef(iterable);
    }
    return PyObject_GetIter(iterable);
}


// GET_AWAITABLE, GET_ANEXT (bytecodes.c): CPython's own two functions. GET_AITER: its body - the type's am_aiter,
// and the result checked for an am_anext. Each a new reference, or NULL with the error set.
static PyObject *
paal_get_awaitable(PyObject *iterable, int oparg)
{
    return _PyEval_GetAwaitable(iterable, oparg);
}

static PyObject *
paal_get_anext(PyObject *aiter)
{
    return _PyEval_GetANext(aiter);
}

static PyObject *
paal_get_aiter(PyObject *obj)
{
    PyTypeObject *type = Py_TYPE(obj);
    unaryfunc getter = type->tp_as_async != nullptr ? type->tp_as_async->am_aiter : nullptr;
    if (getter == nullptr) {
        PyErr_Format(PyExc_TypeError, "'async for' requires an object with __aiter__ method, got %.100s",
                     type->tp_name);
        return nullptr;
    }
    PyObject *iter = getter(obj);
    if (iter == nullptr) {
        return nullptr;
    }
    if (Py_TYPE(iter)->tp_as_async == nullptr || Py_TYPE(iter)->tp_as_async->am_anext == nullptr) {
        PyErr_Format(PyExc_TypeError,
                     "'async for' received an object from __aiter__ that does not implement __anext__: %.100s",
                     Py_TYPE(iter)->tp_name);
        Py_DECREF(iter);
        return nullptr;
    }
    return iter;
}


// END_ASYNC_FOR (bytecodes.c): 1 - the exception ends the loop (a StopAsyncIteration); 0 - it is raised again: set
// as the thread's, a reference of its own (the operand stack keeps the one it has).
static int
paal_end_async_for(PyThreadState *tstate, PyObject *exc)
{
    if (PyErr_GivenExceptionMatches(exc, PyExc_StopAsyncIteration)) {
        return 1;
    }
    _PyErr_SetRaisedException(tstate, Py_NewRef(exc));
    return 0;
}


// SEND (bytecodes.c _SEND) as ceval runs it under an eval-frame hook - its inlined generator frame is not taken
// then: the value goes to the receiver's tp_iternext when it is None and the receiver an iterator, else to its
// `send` method (for a generator or coroutine object, to the function both of those are: below). 0: the receiver
// yielded `*out`. 1: it finished - a StopIteration, or an iterator's plain NULL - and `*out` is its return value.
// -1: it raised anything else. `*out` is a new reference in the first two.
static PyObject *paal_name_send = nullptr;  // 'send'

static int
paal_send(PyThreadState *tstate, PyObject *receiver, PyObject *v, PyObject **out)
{
    // A generator or a coroutine itself - what ceval's SEND_GEN is for, and cannot do under a hook: its am_send is
    // gen_send_ex2 behind either `send` or `__next__`, answering with a status instead of a StopIteration made,
    // raised, caught and taken apart again for every `await` that completes (a fifth of a chain of awaits). And
    // one whose code is compiled is resumed without gen_send_ex2 and the hook (docs/72).
    if (PyGen_CheckExact(receiver) || PyCoro_CheckExact(receiver)) {
        int direct = paal_rt_gen_resume(tstate, reinterpret_cast<PyGenObject *>(receiver), v, out);
        if (direct != PAAL_GEN_NOT_TAKEN) {
            return direct;
        }
        PySendResult how = Py_TYPE(receiver)->tp_as_async->am_send(receiver, v, out);
        return how == PYGEN_NEXT ? 0 : how == PYGEN_RETURN ? 1 : -1;
    }
    PyObject *res;
    if (v == Py_None && PyIter_Check(receiver)) {
        res = Py_TYPE(receiver)->tp_iternext(receiver);
    }
    else {
        PyObject *name = static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_name_send));
        if (name == nullptr) {
            name = PyUnicode_InternFromString("send");
            if (name == nullptr) {
                return -1;
            }
            PyObject *expected = nullptr;
            if (!_Py_atomic_compare_exchange_ptr(&paal_name_send, &expected, name)) {
                Py_DECREF(name);
                name = expected;
            }
        }
        res = PyObject_CallMethodOneArg(receiver, name, v);
    }
    if (res != nullptr) {
        *out = res;
        return 0;
    }
    return _PyGen_FetchStopIterationValue(out) == 0 ? 1 : -1;
}


// Non-null if an exception is set on the current thread. FOR_ITER uses it to split exhausted (no exception) from error.
static void *
paal_err_occurred(PyThreadState *tstate)
{
    (void)tstate;
    return PyErr_Occurred();
}


// RAISE_VARARGS: the `raise` statement. A faithful re-implementation of the interpreter's do_raise (static in
// ceval.c): bare `raise` re-raises the active exception; `raise X` uses X (instantiating a class); `raise X from Y`
// chains an explicit cause. Always leaves an exception set on tstate; the generated code then takes its error exit.
// exc/cause are owned (stolen off the operand stack) or NULL; this consumes them on every path. Returns 1 for a bare
// re-raise of an already-set exception (matches do_raise; the caller unwinds either way).
static int
paal_raise(PyThreadState *tstate, PyObject *exc, PyObject *cause)
{
    if (exc == nullptr) {
        // bare `raise`: re-raise the exception currently being handled (the topmost non-empty exc_info, walking the
        // handler stack - this is _PyErr_GetTopmostException inlined, since that symbol is not linkable).
        _PyErr_StackItem *exc_info = tstate->exc_info;
        while ((exc_info->exc_value == nullptr || exc_info->exc_value == Py_None) &&
               exc_info->previous_item != nullptr) {
            exc_info = exc_info->previous_item;
        }
        PyObject *value = exc_info->exc_value;
        if (value == nullptr || value == Py_None) {
            PyErr_SetString(PyExc_RuntimeError, "No active exception to re-raise");
            return 0;
        }
        Py_INCREF(value);
        PyErr_SetRaisedException(value);  // steals; a bare re-raise adds no new chaining
        return 1;
    }

    PyObject *value;  // the exception instance to raise (owned)
    if (PyExceptionClass_Check(exc)) {
        value = PyObject_CallNoArgs(exc);  // instantiate the class
        Py_DECREF(exc);
        if (value == nullptr) {
            Py_XDECREF(cause);
            return 0;
        }
        if (!PyExceptionInstance_Check(value)) {
            PyErr_Format(PyExc_TypeError, "calling %R did not return an instance of BaseException", Py_TYPE(value));
            Py_DECREF(value);
            Py_XDECREF(cause);
            return 0;
        }
    }
    else if (PyExceptionInstance_Check(exc)) {
        value = exc;  // steal
    }
    else {
        Py_DECREF(exc);
        Py_XDECREF(cause);
        PyErr_SetString(PyExc_TypeError, "exceptions must derive from BaseException");
        return 0;
    }

    if (cause != nullptr) {  // `raise value from cause`
        PyObject *fixed_cause;
        if (PyExceptionClass_Check(cause)) {
            fixed_cause = PyObject_CallNoArgs(cause);
            Py_DECREF(cause);
            if (fixed_cause == nullptr) {
                Py_DECREF(value);
                return 0;
            }
        }
        else if (PyExceptionInstance_Check(cause)) {
            fixed_cause = cause;  // steal
        }
        else if (cause == Py_None) {
            Py_DECREF(cause);
            fixed_cause = nullptr;
        }
        else {
            Py_DECREF(cause);
            Py_DECREF(value);
            PyErr_SetString(PyExc_TypeError, "exception causes must derive from BaseException");
            return 0;
        }
        PyException_SetCause(value, fixed_cause);  // steals fixed_cause, sets __suppress_context__
    }

    PyErr_SetObject((PyObject *) Py_TYPE(value), value);  // set current exception, chaining implicit __context__
    Py_DECREF(value);
    return 0;
}


// PUSH_EXC_INFO: save the current handled exception (tstate->exc_info->exc_value) and install `exc` as the new one.
// Returns the previous value (owned, to be pushed below the exception), or None when there was none. tstate->exc_info
// is the interpreter's exception-info stack (sys.exc_info() lives here) - genuinely interpreter-internal, hence a shim.
static PyObject *
paal_push_exc_info(PyThreadState *tstate, PyObject *exc)
{
    _PyErr_StackItem *exc_info = tstate->exc_info;
    PyObject *prev = exc_info->exc_value;
    exc_info->exc_value = Py_NewRef(exc);
    return prev != nullptr ? prev : Py_NewRef(Py_None);
}


// The handled exception an elided raise's handler body runs under (docs/54): what PUSH_EXC_INFO would have pushed as
// prev_exc - tstate->exc_info->exc_value, owned, or None - with exc_info itself left as it is, since no exception is
// being handled: the body's POP_EXCEPT then restores the very value that is there.
static PyObject *
paal_exc_info_value(PyThreadState *tstate)
{
    PyObject *prev = tstate->exc_info->exc_value;
    return Py_NewRef(prev != nullptr ? prev : Py_None);
}


// CHECK_EXC_MATCH: does the raised exception `left` match the except clause's type `right`? First validate that `right`
// is a legal exception type (raising TypeError otherwise, e.g. `except 5:`), then compare. Returns an immortal bool, or
// NULL on the validity error.
static PyObject *
paal_check_exc_match(PyThreadState *tstate, PyObject *left, PyObject *right)
{
    if (_PyEval_CheckExceptTypeValid(tstate, right) < 0) {
        return nullptr;
    }
    return PyErr_GivenExceptionMatches(left, right) ? Py_True : Py_False;
}


// POP_EXCEPT: restore the previous handled exception into tstate->exc_info->exc_value (interpreter-internal). The stack
// value is stolen (None means "none", stored as NULL); Py_XSETREF drops the old value.
static void
paal_pop_except(PyThreadState *tstate, PyObject *exc_value)
{
    _PyErr_StackItem *exc_info = tstate->exc_info;
    Py_XSETREF(exc_info->exc_value, exc_value == Py_None ? nullptr : exc_value);
}


// ceval's STACKREFS_TO_PYOBJECTS (Python/ceval_macros.h, not an installed header), transcribed exactly: a scratch of
// MAX_STACKREF_SCRATCH + 1 entries passed from its second entry - _PyObjectArray_FromStackRefArray fills up to
// MAX_STACKREF_SCRATCH of them in place and mallocs (returning the block + 1) beyond that - and freed from one before.
// paal used a _PY_FASTCALL_SMALL_STACK (5) scratch and freed args_o itself: a 6-10 argument call overran the C stack,
// and an 11+ argument call freed an interior pointer (docs/39).
#define PAAL_MAX_STACKREF_SCRATCH 10
#define PAAL_STACKREFS_TO_PYOBJECTS(ARGS, ARG_COUNT, NAME) \
    PyObject *NAME##_temp[PAAL_MAX_STACKREF_SCRATCH + 1]; \
    PyObject **NAME = _PyObjectArray_FromStackRefArray(ARGS, ARG_COUNT, NAME##_temp + 1)
#define PAAL_STACKREFS_TO_PYOBJECTS_CLEANUP(NAME) \
    _PyObjectArray_Free((NAME) - 1, NAME##_temp)


// CALL (positional). `slots` points at the callable's operand-stack slot; the layout is [callable, self_or_null,
// arg0..arg{oparg-1}]. A non-null self_or_null is a bound-method receiver and becomes argument 0. We convert the
// stackref args to a borrowed PyObject* array (via the interpreter's own helper, which boxes where a build needs it)
// and vectorcall. We do NOT close the inputs: the generated code closes them on the success path, and on error leaves
// them live for frame teardown (as with binary ops), which keeps ownership correct without double-closing. Returns an
// owned result or NULL. We do not inline Python callees (unlike the interpreter's fast path) - always a general call.
static PyObject *
paal_call(PyThreadState *tstate, _PyStackRef *slots, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(slots[0]);

    _PyStackRef *arguments = slots + 2;
    int total_args = oparg;
    if (!PyStackRef_IsNull(slots[1])) {
        arguments = slots + 1;  // self becomes arguments[0]
        total_args += 1;
    }

    PAAL_STACKREFS_TO_PYOBJECTS(arguments, total_args, args_o);
    if (args_o == nullptr) {
        return nullptr;
    }

    // args_o[-1] is ours to clobber (the +1 in the scratch), so let the callee use it - as ceval's CALL does; a bound
    // method then prepends self in place instead of allocating a new argument array.
    PyObject *res = PyObject_Vectorcall(
        callable, args_o, static_cast<size_t>(total_args) | PY_VECTORCALL_ARGUMENTS_OFFSET, nullptr);
    PAAL_STACKREFS_TO_PYOBJECTS_CLEANUP(args_o);
    return res;
}


// STORE_ATTR's planned stores (docs/43): CPython's STORE_ATTR_INSTANCE_VALUE and STORE_ATTR_SLOT, guard for guard, in C
// because they lock the object and publish with a release store - neither expressible in QBE on arm64. Each returns 1
// when it stored (the value's reference stolen into the object, the old one released after unlocking - which can run
// a __del__: a safepoint) or 0 on a guard miss, nothing consumed, for the generic path.
static int
paal_store_attr_values(PyObject *owner, uintptr_t value_bits, uint32_t version, Py_ssize_t offset)
{
    if (!PyMutex_LockFast(&owner->ob_mutex)) {  // LOCK_OBJECT: contended -> the generic path takes the slow lock
        return 0;
    }
    if (FT_ATOMIC_LOAD_UINT_RELAXED(Py_TYPE(owner)->tp_version_tag) != version ||  // _GUARD_TYPE_VERSION_AND_LOCK
            _PyObject_GetManagedDict(owner) != nullptr ||                         // _GUARD_DORV_NO_DICT
            !FT_ATOMIC_LOAD_UINT8(_PyObject_InlineValues(owner)->valid)) {
        PyMutex_Unlock(&owner->ob_mutex);
        return 0;
    }
    PyObject **value_ptr = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + offset);
    PyObject *old_value = *value_ptr;
    FT_ATOMIC_STORE_PTR_RELEASE(*value_ptr, PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits}));
    if (old_value == nullptr) {
        PyDictValues *values = _PyObject_InlineValues(owner);
        _PyDictValues_AddToInsertionOrder(values, value_ptr - values->values);
    }
    PyMutex_Unlock(&owner->ob_mutex);
    Py_XDECREF(old_value);
    return 1;
}


// ... and for a store made where nothing may run (hir: the body of a call spliced in, docs/79): the same store, but
// what was there is not released - a finalizer is Python - it is handed back in *old, a stack reference of the
// caller's own (the null bits where nothing was there), to give up when it can. *old is written only on a 1.
static int
paal_store_attr_values_keep(
    PyObject *owner, uintptr_t value_bits, uint32_t version, Py_ssize_t offset, _PyStackRef *old)
{
    if (!PyMutex_LockFast(&owner->ob_mutex)) {
        return 0;
    }
    if (FT_ATOMIC_LOAD_UINT_RELAXED(Py_TYPE(owner)->tp_version_tag) != version ||
            _PyObject_GetManagedDict(owner) != nullptr ||
            !FT_ATOMIC_LOAD_UINT8(_PyObject_InlineValues(owner)->valid)) {
        PyMutex_Unlock(&owner->ob_mutex);
        return 0;
    }
    PyObject **value_ptr = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + offset);
    PyObject *old_value = *value_ptr;
    FT_ATOMIC_STORE_PTR_RELEASE(*value_ptr, PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits}));
    if (old_value == nullptr) {
        PyDictValues *values = _PyObject_InlineValues(owner);
        _PyDictValues_AddToInsertionOrder(values, value_ptr - values->values);
    }
    PyMutex_Unlock(&owner->ob_mutex);
    *old = old_value != nullptr ? PyStackRef_FromPyObjectSteal(old_value) : PyStackRef_NULL;
    return 1;
}


// Lock-free inline-values store into a freshly allocated, unescaped AllocInstance whose slot is guaranteed NULL.
// `stolen_value` is already an owned PyObject* reference (stolen into the slot; never fails).
static void
paal_store_attr_values_fresh(PyObject *owner, PyObject *stolen_value, Py_ssize_t offset)
{
    PyObject **value_ptr = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + offset);
    *value_ptr = stolen_value;
    PyDictValues *values = _PyObject_InlineValues(owner);
    _PyDictValues_AddToInsertionOrder(values, value_ptr - values->values);
}


static int
paal_store_attr_slot_keep(
    PyObject *owner, uintptr_t value_bits, uint32_t version, Py_ssize_t offset, _PyStackRef *old)
{
    if (FT_ATOMIC_LOAD_UINT_RELAXED(Py_TYPE(owner)->tp_version_tag) != version ||
            !PyMutex_LockFast(&owner->ob_mutex)) {
        return 0;
    }
    PyObject **addr = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + offset);
    PyObject *old_value = *addr;
    FT_ATOMIC_STORE_PTR_RELEASE(*addr, PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits}));
    PyMutex_Unlock(&owner->ob_mutex);
    *old = old_value != nullptr ? PyStackRef_FromPyObjectSteal(old_value) : PyStackRef_NULL;
    return 1;
}


// float ** float in float_pow's plain case (floatobject.c; docs/48): both finite, the base positive and not 1, the
// exponent nonzero - libm's pow, its range error adjusted as float_pow adjusts it. Every other case, and an overflow,
// returns NaN - which the plain case never produces - for the generic op to handle.
static double
paal_float_pow(double iv, double iw)
{
    if (!(iv > 0.0) || iv == 1.0 || !std::isfinite(iv) || !std::isfinite(iw) || iw == 0.0) {
        return Py_NAN;
    }
    errno = 0;
    double ix = pow(iv, iw);
    _Py_ADJUST_ERANGE1(ix);
    if (errno != 0) {
        return Py_NAN;
    }
    return ix;
}


// isinstance's negative answer, inline (docs/50). PyObject_IsInstance says no to a plain class only after looking up
// inst.__class__ - an attribute lookup that a type may override. For a type whose __class__ is object's own (and
// whose attribute lookup is the generic one) the answer is the mro walk's, which the generated code has already done.
// Such types are remembered here by (type, version): a direct-mapped table the generated code reads inline - a hit
// needs both words to match, and a type's version is unique to one state of it, so a torn or stale pair can only
// miss. Filled by paal_isinstance, the full check, after it has said no.
struct PaalPlainClassEntry {
    PyTypeObject *tp;
    uint32_t version;
    uint32_t pad;
};

// The table's index (docs/55): type objects of one size class sit a fixed stride apart - 1024 bytes for an ordinary
// heap class - so any few low bits of the address name only a handful of slots (shifted by 4 and masked to 8 bits,
// 68 classes of one program shared 4 slots and evicted one another on every answer). A multiplicative hash spreads
// whatever the stride is; the generated code computes the same (the lowering's _PLAIN_CLASS_HASH / _SHIFT).
static const int PAAL_PLAIN_CLASS_BITS = 10;
static PaalPlainClassEntry paal_plain_class_cache[1 << PAAL_PLAIN_CLASS_BITS];

static inline size_t
paal_plain_class_index(PyTypeObject *tp)
{
    return static_cast<size_t>(
        (reinterpret_cast<uintptr_t>(tp) * UINT64_C(0x9E3779B97F4A7C15)) >> (64 - PAAL_PLAIN_CLASS_BITS));
}

static bool
paal_plain_class_cached(PyTypeObject *tp)
{
    PaalPlainClassEntry *e = &paal_plain_class_cache[paal_plain_class_index(tp)];
    return _Py_atomic_load_ptr_relaxed(&e->tp) == tp &&
        _Py_atomic_load_uint32_relaxed(&e->version) == _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
}

static PyObject *paal_object_class_descr = nullptr;  // object.__dict__['__class__']

static int paal_isinstance(PyObject *inst, PyObject *cls);  // (defined below)
static unsigned int paal_plain_class_version(PyTypeObject *tp);  // (defined below)
static PyObject *paal_dict_get_exact(PyObject *dict, PyObject *key);  // (defined below)

// Unparameterized `typing._SpecialGenericAlias` (e.g. `typing.Mapping`, `typing.Sequence`): its `__instancecheck__`
// calls `issubclass(type(obj), self.__origin__)` directly. Unwrapping to `__origin__` in pure C routes through
// `PyType_IsSubtype` / `paal_abc_lookup` instead of executing Python `typing.py`.
static PyTypeObject *paal_sga_type = nullptr;
static unsigned int paal_sga_version = 0;
static PyObject *paal_name_origin = nullptr;
static Py_ssize_t paal_sga_origin_idx = -1;

static inline PyObject *
paal_sga_unwrap(PyObject *item)
{
    PyTypeObject *sga = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_sga_type));
    if (sga == nullptr || Py_TYPE(item) != sga ||
            _Py_atomic_load_uint_relaxed(&sga->tp_version_tag) != paal_sga_version) {
        return nullptr;
    }
    if (paal_sga_origin_idx >= 0) {
        PyDictValues *values = _PyObject_InlineValues(item);
        if (_Py_atomic_load_uint8_relaxed(&values->valid)) {
            PyObject **slot = &values->values[paal_sga_origin_idx];
            PyObject *origin = static_cast<PyObject *>(_Py_atomic_load_ptr_consume(slot));
            if (origin != nullptr && _Py_TryIncrefCompare(slot, origin)) {
                if (PyType_Check(origin)) {
                    return origin;
                }
                Py_DECREF(origin);
            }
            return nullptr;
        }
    }
    PyObject *dict = nullptr;
    if (sga->tp_flags & Py_TPFLAGS_MANAGED_DICT) {
        dict = reinterpret_cast<PyObject *>(_PyObject_GetManagedDict(item));
    }
    else if (sga->tp_dictoffset > 0) {
        dict = *reinterpret_cast<PyObject **>(reinterpret_cast<char *>(item) + sga->tp_dictoffset);
    }
    if (dict == nullptr || !PyDict_CheckExact(dict)) {
        return nullptr;
    }
    PyObject *origin = paal_dict_get_exact(dict, paal_name_origin);
    if (origin == nullptr) {
        return nullptr;
    }
    if (!PyType_Check(origin)) {
        Py_DECREF(origin);
        return nullptr;
    }
    return origin;
}


// isinstance against an ABC, remembered (docs/60). `_abc._abc_instancecheck(cls, inst)` - what
// ABCMeta.__instancecheck__ returns - answers from the class's two caches: a set of weak references to the types it
// has said yes to, and one for no, the second valid while the module's `abc_invalidation_counter` (which every
// `register` bumps) is what it was when that set was last emptied. Getting there costs two attribute lookups, a weak
// reference and a set probe, with the reference counts and critical sections of each. Here the same answer is kept
// by what it depends on: the instance's type and the class, each at its version (a version is one state of one
// type, never reused: the pair is the key, and names no object that could be gone), under the counter's value.
//
//   - The type's `__class__` must be object's own, its lookup the generic one (paal_plain_class_version): then the
//     `subclass` the C function works on is the type, and its answer is the caches' or `cls.__subclasscheck__(type)`.
//   - A yes is in the class's positive cache from then on, and stays whatever the counter does; a no is in the
//     negative one while the counter stands. Both are dropped here when the counter moves (a `register` anywhere)
//     and when either version does (new bases, a new `__subclasshook__`, a rebound `_abc_impl`): the next check is
//     the C function's own again.
//   - What nothing records: `cls._abc_caches_clear()` and `cls._abc_registry_clear()`, abc's debugging helpers,
//     empty those sets and bump no counter. After one, CPython computes the answer afresh; this still has the one
//     from before - different only if what the answer hangs on changed with neither a version nor the counter
//     moving (a registry emptied by the second helper, a `__subclasshook__` reading state of its own). CAVEATS.md.
//
// Two direct-mapped tables of keys, one per answer, so an entry is one word and cannot tear. The counter's value
// their entries were computed under is `paal_abc_generation`: a writer (under the mutex) stores only at the value it
// read before asking, emptying both tables first if they were another's - emptied *before* the new value is
// published with a release store, which the reader's acquire load of it orders: having seen the generation equal to
// the counter, a reader sees no entry of an older one. (So this stays in C: generated code has no acquire load on
// arm64.)
static PyTypeObject *paal_abc_meta = nullptr;      // abc.ABCMeta - set once, last, by paal_abc_setup; never released
static unsigned int paal_abc_meta_version = 0;     // ... at the version its two check methods are the library's
static PyObject *paal_abc_check = nullptr;         // _abc._abc_instancecheck
static PyObject *paal_abc_instcheck_fn = nullptr;  // ABCMeta.__instancecheck__
static PyObject *paal_abc_subcheck_fn = nullptr;   // ABCMeta.__subclasscheck__
static PyObject *paal_name_instancecheck = nullptr;
static PyObject *paal_name_subclasscheck = nullptr;
static uint64_t *paal_abc_counter = nullptr;       // &_abcmodule_state.abc_invalidation_counter, or null: no memory

// Direct-mapped cache of ABCMeta subclasses (e.g. DataMeta) whose __instancecheck__ and __subclasscheck__
// resolve directly to ABCMeta's own methods at their recorded tp_version_tag.
static const int PAAL_ABC_SUBMETA_BITS = 8;
static PaalPlainClassEntry paal_abc_submeta_cache[1 << PAAL_ABC_SUBMETA_BITS];

static inline size_t
paal_abc_submeta_index(PyTypeObject *mt)
{
    return static_cast<size_t>(
        (reinterpret_cast<uintptr_t>(mt) * UINT64_C(0x9E3779B97F4A7C15)) >> (64 - PAAL_ABC_SUBMETA_BITS));
}

static inline bool
paal_abc_submeta_cached(PyTypeObject *mt)
{
    uint32_t ver = _Py_atomic_load_uint_relaxed(&mt->tp_version_tag);
    if (ver == 0) {
        return false;
    }
    PaalPlainClassEntry *e = &paal_abc_submeta_cache[paal_abc_submeta_index(mt)];
    return _Py_atomic_load_ptr_relaxed(&e->tp) == mt &&
        _Py_atomic_load_uint32_relaxed(&e->version) == ver;
}

static bool
paal_abc_submeta_probe(PyTypeObject *mt, PyTypeObject *meta)
{
    if (mt == meta) {
        return true;
    }
    if (paal_abc_submeta_cached(mt)) {
        return true;
    }
    if (!PyType_IsSubtype(mt, meta) || paal_abc_instcheck_fn == nullptr || paal_abc_subcheck_fn == nullptr) {
        return false;
    }
    PyUnstable_Type_AssignVersionTag(mt);
    uint32_t ver = _Py_atomic_load_uint_relaxed(&mt->tp_version_tag);
    if (ver == 0) {
        return false;
    }
    PyObject *ic = _PyType_LookupRef(mt, paal_name_instancecheck);
    PyObject *sc = _PyType_LookupRef(mt, paal_name_subclasscheck);
    bool ok = ic == paal_abc_instcheck_fn && sc == paal_abc_subcheck_fn;
    Py_XDECREF(ic);
    Py_XDECREF(sc);
    if (!ok || _Py_atomic_load_uint_relaxed(&mt->tp_version_tag) != ver) {
        return false;
    }
    PaalPlainClassEntry *e = &paal_abc_submeta_cache[paal_abc_submeta_index(mt)];
    _Py_atomic_store_ptr_relaxed(&e->tp, mt);
    _Py_atomic_store_uint32_relaxed(&e->version, ver);
    return true;
}

static const int PAAL_ABC_BITS = 10;
static uint64_t paal_abc_yes[1 << PAAL_ABC_BITS];
static uint64_t paal_abc_no[1 << PAAL_ABC_BITS];
static const uint64_t PAAL_ABC_NO_GENERATION = ~UINT64_C(0);
static uint64_t paal_abc_generation = PAAL_ABC_NO_GENERATION;
static PyMutex paal_abc_mutex;

// _abc.c's module state (CPython 3.14): the counter is its second field. paal_abc_setup checks both fields against
// what the module itself reports before the address is used.
struct PaalAbcModuleState {
    PyTypeObject *abc_data_type;
    uint64_t abc_invalidation_counter;
};

static inline uint64_t
paal_abc_key(PyTypeObject *tp, PyObject *cls)
{
    uint64_t tv = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
    uint64_t cv = _Py_atomic_load_uint_relaxed(&reinterpret_cast<PyTypeObject *>(cls)->tp_version_tag);
    return tv == 0 || cv == 0 ? 0 : (tv << 32) | cv;  // (0: no key - no stored key has a zero half)
}

static inline size_t
paal_abc_index(uint64_t key)
{
    return static_cast<size_t>((key * UINT64_C(0x9E3779B97F4A7C15)) >> (64 - PAAL_ABC_BITS));
}

// The remembered answer for an instance of `tp` against `cls`: 1, 0, or -1 for none.
static inline int
paal_abc_lookup(PyTypeObject *tp, PyObject *cls, uint64_t *counter)
{
    uint64_t generation = _Py_atomic_load_uint64_acquire(&paal_abc_generation);
    if (generation != _Py_atomic_load_uint64(counter)) {
        return -1;
    }
    uint64_t key = paal_abc_key(tp, cls);
    if (key == 0) {
        return -1;
    }
    size_t i = paal_abc_index(key);
    if (_Py_atomic_load_uint64_relaxed(&paal_abc_yes[i]) == key) {
        return 1;
    }
    if (_Py_atomic_load_uint64_relaxed(&paal_abc_no[i]) == key) {
        return 0;
    }
    return -1;
}

// Remember `r`, the C function's answer for `key`, asked while the counter read `asked_at`.
static void
paal_abc_remember(uint64_t key, uint64_t *counter, uint64_t asked_at, int r)
{
    PyMutex_Lock(&paal_abc_mutex);
    if (_Py_atomic_load_uint64(counter) == asked_at) {
        if (_Py_atomic_load_uint64_relaxed(&paal_abc_generation) != asked_at) {
            _Py_atomic_store_uint64_release(&paal_abc_generation, PAAL_ABC_NO_GENERATION);
            for (size_t i = 0; i < (size_t{1} << PAAL_ABC_BITS); i++) {
                _Py_atomic_store_uint64_relaxed(&paal_abc_yes[i], 0);
                _Py_atomic_store_uint64_relaxed(&paal_abc_no[i], 0);
            }
            _Py_atomic_store_uint64_release(&paal_abc_generation, asked_at);
        }
        size_t i = paal_abc_index(key);
        uint64_t *other = r ? paal_abc_no : paal_abc_yes;
        if (_Py_atomic_load_uint64_relaxed(&other[i]) == key) {
            _Py_atomic_store_uint64_relaxed(&other[i], 0);
        }
        _Py_atomic_store_uint64_relaxed(&(r ? paal_abc_yes : paal_abc_no)[i], key);
    }
    PyMutex_Unlock(&paal_abc_mutex);
}

// Is `cls` an ABC whose checks are the standard library's - its type the pinned ABCMeta, or a cached
// ABCMeta subclass that does not override __instancecheck__ or __subclasscheck__, unchanged?
static inline bool
paal_abc_is(PyObject *cls)
{
    PyTypeObject *meta = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_abc_meta));
    if (meta == nullptr || _Py_atomic_load_uint_relaxed(&meta->tp_version_tag) != paal_abc_meta_version) {
        return false;
    }
    PyTypeObject *mt = Py_TYPE(cls);
    return mt == meta || paal_abc_submeta_cached(mt);
}

// Slow-path variant used by paal_isinstance (which may probe and cache an ABCMeta subclass once).
static inline bool
paal_abc_is_or_probe(PyObject *cls)
{
    PyTypeObject *meta = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_abc_meta));
    if (meta == nullptr || _Py_atomic_load_uint_relaxed(&meta->tp_version_tag) != paal_abc_meta_version) {
        return false;
    }
    return paal_abc_submeta_probe(Py_TYPE(cls), meta);
}

// isinstance(inst, cls) for such a class: the remembered answer, or the C function's - then remembered.
static int
paal_abc_instance(PyObject *inst, PyObject *cls)
{
    PyTypeObject *tp = Py_TYPE(inst);
    uint64_t *counter = paal_abc_counter;
    uint64_t asked_at = 0;
    uint64_t key = 0;
    if (counter != nullptr) {
        int known = paal_abc_lookup(tp, cls, counter);
        if (known >= 0) {
            return known;
        }
        asked_at = _Py_atomic_load_uint64(counter);
        // (a type no lookup has cached yet has no version: given one now, so that the first answer has a key)
        PyUnstable_Type_AssignVersionTag(tp);
        PyUnstable_Type_AssignVersionTag(reinterpret_cast<PyTypeObject *>(cls));
        key = paal_abc_key(tp, cls);
    }
    PyObject *res = PyObject_CallFunctionObjArgs(paal_abc_check, cls, inst, nullptr);
    if (res == nullptr) {
        return -1;
    }
    bool answered = res == Py_True || res == Py_False;
    int r = PyObject_IsTrue(res);
    Py_DECREF(res);
    // (the check can run a __subclasshook__: remembered only if the instance is still of that type, and both types
    // are as they were when asked - and for a type whose __class__ is its type, at this very version)
    if (answered && key != 0 && Py_TYPE(inst) == tp && paal_abc_key(tp, cls) == key &&
            paal_plain_class_version(tp) == static_cast<unsigned int>(key >> 32)) {
        paal_abc_remember(key, counter, asked_at, r);
    }
    return r;
}

// (see helpers.hh)
bool
paal_abc_setup(
    PyTypeObject *meta,
    unsigned int version,
    PyObject *check,
    PyObject *abc_module,
    PyTypeObject *data_type,
    uint64_t token)
{
    PyMutex_Lock(&paal_abc_mutex);
    if (paal_abc_meta == nullptr) {
        PaalAbcModuleState *state = PyModule_Check(abc_module) ?
            static_cast<PaalAbcModuleState *>(PyModule_GetState(abc_module)) : nullptr;
        if (state != nullptr && state->abc_data_type == data_type &&
                _Py_atomic_load_uint64(&state->abc_invalidation_counter) == token) {
            Py_INCREF(abc_module);  // (the state is the module's: kept for good)
            paal_abc_counter = &state->abc_invalidation_counter;
        }
        paal_abc_meta_version = version;
        paal_abc_check = Py_NewRef(check);
        PyObject *ni = PyUnicode_InternFromString("__instancecheck__");
        PyObject *ns = PyUnicode_InternFromString("__subclasscheck__");
        if (ni != nullptr && ns != nullptr) {
            paal_name_instancecheck = ni;
            paal_name_subclasscheck = ns;
            paal_abc_instcheck_fn = _PyType_LookupRef(meta, ni);
            paal_abc_subcheck_fn = _PyType_LookupRef(meta, ns);
        } else {
            Py_XDECREF(ni);
            Py_XDECREF(ns);
            PyErr_Clear();
        }
        Py_INCREF(meta);
        _Py_atomic_store_ptr_release(&paal_abc_meta, meta);
    }
    bool remembering = paal_abc_counter != nullptr && paal_abc_meta == meta && paal_abc_meta_version == version &&
        paal_abc_check == check;
    PyMutex_Unlock(&paal_abc_mutex);
    return remembering;
}


uintptr_t
paal_abc_counter_addr(void)
{
    return reinterpret_cast<uintptr_t>(paal_abc_counter);
}


bool
paal_sga_setup(PyTypeObject *sga_type, unsigned int version)
{
    if (sga_type == nullptr || version == 0) {
        return false;
    }
    PyMutex_Lock(&paal_abc_mutex);
    if (paal_sga_type == nullptr) {
        PyObject *oname = PyUnicode_InternFromString("__origin__");
        if (oname != nullptr) {
            Py_ssize_t idx = -1;
            if ((sga_type->tp_flags & (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)) ==
                    (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)) {
                PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(sga_type)->ht_cached_keys;
                if (keys != nullptr && keys->dk_kind == DICT_KEYS_SPLIT) {
                    PyMutex_Lock(&keys->dk_mutex);
                    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
                    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
                        if (entries[i].me_key == oname) {
                            idx = i;
                            break;
                        }
                    }
                    PyMutex_Unlock(&keys->dk_mutex);
                }
            }
            paal_name_origin = oname;
            paal_sga_version = version;
            paal_sga_origin_idx = idx;
            Py_INCREF(sga_type);
            _Py_atomic_store_ptr_release(&paal_sga_type, sga_type);
        }
        else {
            PyErr_Clear();
        }
    }
    bool ok = paal_sga_type == sga_type && paal_sga_version == version;
    PyMutex_Unlock(&paal_abc_mutex);
    return ok;
}

bool
paal_sga_origin_layout(unsigned int *version_out, Py_ssize_t *value_off_out, Py_ssize_t *valid_off_out)
{
    PyTypeObject *sga = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_sga_type));
    if (sga == nullptr || paal_sga_origin_idx < 0 || paal_sga_version == 0) {
        return false;
    }
    if (_Py_atomic_load_uint_relaxed(&sga->tp_version_tag) != paal_sga_version) {
        return false;
    }
    *version_out = paal_sga_version;
    *value_off_out = sga->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, values))
        + paal_sga_origin_idx * static_cast<Py_ssize_t>(sizeof(PyObject *));
    *valid_off_out = sga->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid));
    return true;
}

// The version at which `tp`'s __class__ is object's own - its attribute lookup the generic one, or the type exactly
// `type` (docs/55: a class's __class__ is looked up on the metatype first, where object's descriptor is a data
// descriptor and wins), and the name resolving on it to that very descriptor - or 0.
static unsigned int
paal_plain_class_version(PyTypeObject *tp)
{
    if (tp->tp_getattro != PyObject_GenericGetAttr && tp != &PyType_Type) {
        return 0;
    }
    if (paal_object_class_descr == nullptr) {
        PyObject *name = PyUnicode_InternFromString("__class__");
        PyObject *dict = name != nullptr ? PyObject_GetAttrString(reinterpret_cast<PyObject *>(&PyBaseObject_Type), "__dict__") : nullptr;
        PyObject *descr = dict != nullptr ? PyObject_GetItem(dict, name) : nullptr;
        Py_XDECREF(dict);
        if (descr == nullptr) {
            Py_XDECREF(name);
            PyErr_Clear();
            return 0;
        }
        PyObject *expected = nullptr;
        if (!_Py_atomic_compare_exchange_ptr(&paal_name_class, &expected, name)) {
            Py_DECREF(name);
        }
        expected = nullptr;
        if (!_Py_atomic_compare_exchange_ptr(&paal_object_class_descr, &expected, descr)) {
            Py_DECREF(descr);
        }
    }
    unsigned int version = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
    if (version == 0) {
        return 0;
    }
    PyObject *found = _PyType_LookupRef(tp, static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_name_class)));
    bool plain = found == static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_object_class_descr));
    Py_XDECREF(found);
    // (the lookup may have assigned the type a version - or the type changed under it: only a version that stood
    // on both sides of it names the state that was looked at)
    return plain && _Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == version ? version : 0;
}

// Remember `tp` in isinstance's negative-answer table (see above) if its __class__ is object's own.
static void
paal_plain_class_remember(PyTypeObject *tp)
{
    unsigned int version = paal_plain_class_version(tp);
    if (version != 0) {
        PaalPlainClassEntry *e = &paal_plain_class_cache[paal_plain_class_index(tp)];
        _Py_atomic_store_ptr_relaxed(&e->tp, tp);
        _Py_atomic_store_uint32_relaxed(&e->version, version);
    }
}


// The full isinstance check, with the table filled after a "no" - and (docs/55) a tuple of classes answered as
// object_recursive_isinstance answers it, item by item in order, without what it pays per item on a miss: an item
// that is the instance's type, or a plain class it derives from, is a yes; a plain class it does not derive from is
// a no at once when the instance's type is one the table remembers (the __class__ fallback - an attribute lookup
// per item - cannot say otherwise); an ABC is its remembered answer or its C check (docs/60). From the first item
// that is anything else (a nested tuple, a union, another metaclass), or a plain class against a type the table
// does not know, the rest go to PyObject_IsInstance one by one, in order - which is what it does with the tuple.
static int
paal_isinstance(PyObject *inst, PyObject *cls)
{
    PyTypeObject *tp = Py_TYPE(inst);
    if (PyTuple_CheckExact(cls)) {
        bool plain = paal_plain_class_cached(tp);
        Py_ssize_t n = PyTuple_GET_SIZE(cls);
        Py_ssize_t i = 0;
        for (; i < n; i++) {
            PyObject *item = PyTuple_GET_ITEM(cls, i);
            if (reinterpret_cast<PyObject *>(tp) == item) {
                return 1;
            }
            if (PyType_CheckExact(item)) {
                if (PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(item))) {
                    return 1;
                }
                if (!plain) {
                    break;
                }
            }
            else if (paal_abc_is_or_probe(item)) {
                int r = paal_abc_instance(inst, item);
                if (r != 0) {
                    return r;
                }
            }
            else if (PyObject *origin = paal_sga_unwrap(item)) {
                int r = -2;
                if (PyType_CheckExact(origin)) {
                    r = PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(origin)) ? 1 : 0;
                }
                else if (paal_abc_is_or_probe(origin) && (plain || paal_plain_class_version(tp) != 0)) {
                    r = paal_abc_instance(inst, origin);
                }
                Py_DECREF(origin);
                if (r == -2) {
                    break;
                }
                if (r != 0) {
                    return r;
                }
            }
            else {
                break;
            }
        }
        for (; i < n; i++) {
            int r = PyObject_IsInstance(inst, PyTuple_GET_ITEM(cls, i));
            if (r != 0) {
                return r;
            }
        }
        paal_plain_class_remember(tp);
        return 0;
    }
    if (paal_abc_is_or_probe(cls)) {
        return paal_abc_instance(inst, cls);
    }
    if (PyObject *origin = paal_sga_unwrap(cls)) {
        if (PyType_CheckExact(origin)) {
            int r = PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(origin)) ? 1 : 0;
            Py_DECREF(origin);
            return r;
        }
        if (paal_abc_is_or_probe(origin) &&
                (paal_plain_class_cached(tp) || paal_plain_class_version(tp) != 0)) {
            int r = paal_abc_instance(inst, origin);
            Py_DECREF(origin);
            return r;
        }
        Py_DECREF(origin);
    }
    int r = PyObject_IsInstance(inst, cls);
    if (r == 0 && PyType_CheckExact(cls)) {
        paal_plain_class_remember(tp);
    }
    return r;
}


// Types noted as they are recorded (docs/63). A feedback word holds a borrowed type pointer - nothing on the recording
// path may touch a refcount - which may outlive its type, so a readout must not dereference one. It used to resolve an
// address by looking it up among every live type: the subclass graph walked from `object`, inside a stop-the-world
// pause (docs/45) - once per readout, nine readouts an optimizing compile, each as long as the program has classes.
// Instead the recording code says which types it records: on the one path that stores a type pointer into a word - a
// site seeing a type for the first time, taken once or twice per word in a code's life - it calls
// paal_feedback_note_type, and a readout resolves an address against what was noted: a type held weakly, alive or
// not. Nothing is searched for.
//
// The call is made mid-instruction, the frame not at a safepoint, so it does only what can neither collect, nor run
// Python, nor let go of the thread state: a mutex taken without detaching, a container insert, an incref - and no
// decref, not even of a reference that is not the last (see there). The weak reference - an allocation - is made
// later by a compile thread (paal_noted_types_settle), which then drops the strong one: the registry keeps a noted
// type alive for as long as that takes (the thread's poll), never longer. Immortal types - the static ones - are
// only marked.
//
// An address is a type's for as long as the type lives: an entry whose type died is another type's the next time
// that address is noted. (A word still holding a dead type's address is not noted again by a new type that landed on
// it - the recording code sees the same pointer - and reads back unresolved: a site not specialized, as with any
// type that is gone.)
struct PaalNotedType {
    PyObject *strong;  // the type, held until its weak reference is made
    PyObject *weak;    // a weakref.ref to it
    bool immortal;     // never freed: the address is the type
};

struct PaalNotedTypes {
    // never held across anything that can run Python, collect, or stop the world; taken without detaching
    PyMutex mutex;
    std::unordered_map<PyObject *, PaalNotedType> types;
    std::vector<PyObject *> unsettled;  // the addresses whose entry holds a strong reference
    std::vector<PyObject *> garbage;    // dead weak references, for a compile thread to let go of
    size_t sweep_at;                    // the size at which entries of dead types are next looked for
};

static const size_t PAAL_NOTED_TYPES_SWEEP_MIN = 1024;
static PaalNotedTypes *paal_noted_types = nullptr;  // allocated once, never freed (noted to the very end)


static PaalNotedTypes *
paal_noted_types_get(void)
{
    PaalNotedTypes *n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n != nullptr) {
        return n;
    }
    static PyMutex once;
    PyMutex_LockFlags(&once, _Py_LOCK_DONT_DETACH);
    n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n == nullptr) {
        n = new (std::nothrow) PaalNotedTypes();
        if (n != nullptr) {
            n->sweep_at = PAAL_NOTED_TYPES_SWEEP_MIN;
            _Py_atomic_store_ptr_release(&paal_noted_types, n);
        }
    }
    PyMutex_Unlock(&once);
    return n;
}


// Called by the generated code as it first stores `tagged` - a type, or a class as itself, possibly with a kind in
// its low bits (docs/43, 52, 53) - into a feedback word. The type is alive: the caller holds the object it is the
// type of. See above for what may be done here.
void
paal_feedback_note_type(PyObject *tagged)
{
    PyObject *type = reinterpret_cast<PyObject *>(reinterpret_cast<uintptr_t>(tagged) & ~static_cast<uintptr_t>(7));
    PaalNotedTypes *n = paal_noted_types_get();
    if (n == nullptr || type == nullptr) {
        return;
    }
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    try {
        auto [it, fresh] = n->types.try_emplace(type, PaalNotedType{nullptr, nullptr, false});
        PaalNotedType &e = it->second;
        bool note = fresh;
        if (!fresh && !e.immortal && e.strong == nullptr) {
            // noted before, and settled: still this type's entry if its weak reference lives (a live object at this
            // address is this one), else a dead type's whose address this one has taken. Asked without taking a
            // reference: one let go of here, by a thread that does not own the type, may have to be queued for the
            // thread that does - behind a lock that is waited for detached, and this mutex is held.
            if (e.weak != nullptr && PyWeakref_IsDead(e.weak) == 0) {
                note = false;
            } else {
                if (e.weak != nullptr) {
                    n->garbage.push_back(e.weak);
                    e.weak = nullptr;
                }
                note = true;
            }
        }
        if (note) {
            if (_Py_IsImmortal(type)) {
                e.immortal = true;
            } else {
                n->unsettled.push_back(type);
                e.strong = Py_NewRef(type);
            }
        }
    } catch (...) {
        // (no memory to note it in: the entry, if made, is empty, and the word reads back unresolved)
    }
    PyMutex_Unlock(&n->mutex);
}


// A probe's word where it changes (helpers.hh). Racing threads may each see it empty and each write: the last one
// stays, and the next execution that sees another value marks the word - a record lost for one execution, never a
// wrong one.
#define PAAL_SEEN_NUMBER 3

static void
paal_profile_seen(uint64_t *word, uintptr_t value, long a_type)
{
    uint64_t cur = _Py_atomic_load_uint64_relaxed(word);
    if (cur == 0) {
        if (a_type) {
            paal_feedback_note_type(reinterpret_cast<PyObject *>(value));
        }
        _Py_atomic_store_uint64_relaxed(word, static_cast<uint64_t>(value));
    } else if (cur != static_cast<uint64_t>(value) && cur != 1) {
        if (a_type) {
            uintptr_t long_t = reinterpret_cast<uintptr_t>(&PyLong_Type);
            uintptr_t float_t = reinterpret_cast<uintptr_t>(&PyFloat_Type);
            if ((cur == long_t || cur == float_t || cur == PAAL_SEEN_NUMBER) &&
                    (value == long_t || value == float_t)) {
                if (cur != PAAL_SEEN_NUMBER) {
                    _Py_atomic_store_uint64_relaxed(word, PAAL_SEEN_NUMBER);
                }
                return;
            }
        }
        _Py_atomic_store_uint64_relaxed(word, 1);
    }
}


static void
paal_profile_seen_six(uint64_t *words, uintptr_t value)
{
    uint64_t seen = static_cast<uint64_t>(value);
    for (int i = 0; i < 6; i++) {
        uint64_t cur = _Py_atomic_load_uint64_relaxed(&words[i]);
        if (cur == seen) {
            return;
        }
        if (cur == 0) {
            paal_feedback_note_type(reinterpret_cast<PyObject *>(value));
            _Py_atomic_store_uint64_relaxed(&words[i], seen);
            return;
        }
        if (cur == 1) {
            return;
        }
    }
    _Py_atomic_store_uint64_relaxed(&words[5], 1);
}


static void
paal_profile_callee(uint64_t *words, PyObject *callable)
{
    uintptr_t value;
    uintptr_t func_val = 0;
    long a_type = 0;
    PyTypeObject *tp = Py_TYPE(callable);
    if (tp == &PyFunction_Type) {
        value = reinterpret_cast<uintptr_t>(reinterpret_cast<PyFunctionObject *>(callable)->func_code);
        func_val = reinterpret_cast<uintptr_t>(callable);
    } else if (tp == &PyType_Type || (PyType_Check(callable) && tp->tp_call == PyType_Type.tp_call)) {
        // (a class - one whose metaclass calls it as `type` calls one: `type` itself, or a metaclass with no
        // `__call__` of its own, an ABC's among them)
        value = reinterpret_cast<uintptr_t>(callable);
        a_type = 1;
    } else if (tp == &PyCFunction_Type) {
        value = reinterpret_cast<uintptr_t>(reinterpret_cast<PyCFunctionObject *>(callable)->m_ml) | 4;
    } else if (tp == &PyMethod_Type &&
               Py_TYPE(reinterpret_cast<PyMethodObject *>(callable)->im_func) == &PyFunction_Type) {
        PyObject *func = reinterpret_cast<PyMethodObject *>(callable)->im_func;
        value = reinterpret_cast<uintptr_t>(reinterpret_cast<PyFunctionObject *>(func)->func_code) | 2;
        func_val = reinterpret_cast<uintptr_t>(func);
    } else {
        value = reinterpret_cast<uintptr_t>(tp) | 6;
        a_type = 1;
        if (tp == &PyWrapperDescr_Type &&
                reinterpret_cast<PyWrapperDescrObject *>(callable)->d_common.d_type == &PyBaseObject_Type) {
            func_val = reinterpret_cast<uintptr_t>(callable);
        }
    }
    uint64_t cur = _Py_atomic_load_uint64_relaxed(&words[0]);
    if (cur != static_cast<uint64_t>(value) && cur != 1) {
        paal_profile_seen(&words[0], value, a_type);
    }
    if (func_val != 0) {
        uint64_t cur_fn = _Py_atomic_load_uint64_relaxed(&words[1]);
        if (cur_fn != static_cast<uint64_t>(func_val) && cur_fn != 1) {
            paal_profile_seen(&words[1], func_val, tp == &PyWrapperDescr_Type ? 0 : 1);
        }
    }
}


static void
paal_profile_owner(uint64_t *words, PyObject *owner)
{
    PyTypeObject *tp = Py_TYPE(owner);
    uintptr_t seen = PyType_HasFeature(tp, Py_TPFLAGS_TYPE_SUBCLASS)
        ? (reinterpret_cast<uintptr_t>(owner) | 2)
        : reinterpret_cast<uintptr_t>(tp);
    paal_profile_seen_six(words, seen);
}


// A compile thread's part (see above), at rest: each type noted since the last call gets its weak reference and
// loses the registry's strong one - possibly the last, so outside the mutex - and what the recording threads set
// aside is let go of. Now and then, the entries of types that have died are dropped.
void
paal_noted_types_settle(void)
{
    PaalNotedTypes *n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n == nullptr) {
        return;
    }
    std::vector<PyObject *> todo;
    std::vector<PyObject *> garbage;
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    todo.swap(n->unsettled);
    garbage.swap(n->garbage);
    bool sweep = n->types.size() >= n->sweep_at;
    PyMutex_Unlock(&n->mutex);

    for (PyObject *type : todo) {
        // (alive: its entry's strong reference is let go of only below - each address is in one thread's `todo`)
        PyObject *weak = PyWeakref_NewRef(type, nullptr);
        if (weak == nullptr) {
            PyErr_Clear();  // (the entry is left empty: unresolved, and noted again when a word next first sees it)
        }
        PyObject *strong = nullptr;
        PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
        auto it = n->types.find(type);
        if (it != n->types.end() && it->second.strong != nullptr) {
            strong = it->second.strong;
            it->second.strong = nullptr;
            it->second.weak = weak;
            weak = nullptr;
        }
        PyMutex_Unlock(&n->mutex);
        Py_XDECREF(weak);
        Py_XDECREF(strong);
    }
    for (PyObject *weak : garbage) {
        Py_DECREF(weak);
    }

    if (sweep) {
        // (no reference is taken to look, and the dead weak references are let go of after the mutex)
        std::vector<PyObject *> release;
        PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
        try {
            release.reserve(n->types.size());
            for (auto it = n->types.begin(); it != n->types.end();) {
                PaalNotedType &e = it->second;
                bool dead = !e.immortal && e.strong == nullptr;
                if (dead && e.weak != nullptr) {
                    if (PyWeakref_IsDead(e.weak) == 0) {
                        dead = false;
                    } else {
                        release.push_back(e.weak);  // (reserved above: cannot fail)
                    }
                }
                if (dead) {
                    it = n->types.erase(it);
                } else {
                    ++it;
                }
            }
        } catch (...) {
            // (no memory to set the references aside in: the dead entries wait for the next sweep)
        }
        size_t twice = n->types.size() * 2;
        n->sweep_at = twice > PAAL_NOTED_TYPES_SWEEP_MIN ? twice : PAAL_NOTED_TYPES_SWEEP_MIN;
        PyMutex_Unlock(&n->mutex);
        for (PyObject *o : release) {
            Py_DECREF(o);
        }
    }
}


// The live type noted at `addr`, a new reference - or null, no error set: never noted, or gone.
PyObject *
paal_noted_type(uintptr_t addr)
{
    PaalNotedTypes *n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n == nullptr) {
        return nullptr;
    }
    PyObject *key = reinterpret_cast<PyObject *>(addr);
    PyObject *result = nullptr;
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    auto it = n->types.find(key);
    if (it != n->types.end()) {
        PaalNotedType &e = it->second;
        if (e.immortal) {
            result = Py_NewRef(key);
        } else if (e.strong != nullptr) {
            result = Py_NewRef(e.strong);
        } else if (e.weak != nullptr && PyWeakref_GetRef(e.weak, &result) < 0) {
            PyErr_Clear();
            result = nullptr;
        }
    }
    PyMutex_Unlock(&n->mutex);
    return result;
}


// How many types are noted (entries, dead or alive): observability, and the tests'.
size_t
paal_noted_types_count(void)
{
    PaalNotedTypes *n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n == nullptr) {
        return 0;
    }
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    size_t count = n->types.size();
    PyMutex_Unlock(&n->mutex);
    return count;
}


// Check whether `tp` has plain object.__class__ (cached or computed in pure C without running Python).
static inline bool
paal_plain_class_check_and_remember(PyTypeObject *tp)
{
    if (paal_plain_class_cached(tp)) {
        return true;
    }
    if (_Py_atomic_load_ptr(&paal_object_class_descr) == nullptr) {
        return false;
    }
    if (_Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == 0) {
        PyUnstable_Type_AssignVersionTag(tp);
    }
    unsigned int version = paal_plain_class_version(tp);
    if (version == 0) {
        return false;
    }
    PaalPlainClassEntry *e = &paal_plain_class_cache[paal_plain_class_index(tp)];
    _Py_atomic_store_ptr_relaxed(&e->tp, tp);
    _Py_atomic_store_uint32_relaxed(&e->version, version);
    return true;
}

// Pure C megamorphic `owner.__class__`: returns Py_NewRef(Py_TYPE(owner)) if tp has plain object.__class__
// (no custom __getattribute__ or __class__ descriptor), else nullptr (leave to interpreter).
static PyObject *
paal_load_class(PyObject *owner)
{
    PyTypeObject *tp = Py_TYPE(owner);
    if (paal_plain_class_check_and_remember(tp)) {
        return Py_NewRef(reinterpret_cast<PyObject *>(tp));
    }
    return nullptr;
}

// isinstance where it can be answered without running any Python (docs/62) - for an inlined body, which must not
// run any: the instance's exact type; a plain class it derives from (the mro scan), or does not when its type has
// plain object.__class__; an ABC's remembered answer (docs/60); an exact tuple of such items, answered in order
// up to the first that is not known. -1: not known - the body deopts, and the call it stood for is run for real.
static int
paal_isinstance_remembered(PyObject *inst, PyObject *cls)
{
    PyTypeObject *tp = Py_TYPE(inst);
    Py_ssize_t n = 1;
    PyObject *const *items = &cls;
    if (PyTuple_CheckExact(cls)) {
        n = PyTuple_GET_SIZE(cls);
        items = &PyTuple_GET_ITEM(cls, 0);
    }
    bool plain_checked = false;
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *item = items[i];
        if (reinterpret_cast<PyObject *>(tp) == item) {
            return 1;
        }
        if (PyType_CheckExact(item)) {
            if (PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(item))) {
                return 1;
            }
            if (!plain_checked) {
                if (!paal_plain_class_check_and_remember(tp)) {
                    return -1;
                }
                plain_checked = true;
            }
        }
        else if (paal_abc_is(item) && paal_abc_counter != nullptr) {
            int known = paal_abc_lookup(tp, item, paal_abc_counter);
            if (known != 0) {
                return known;
            }
        }
        else if (PyObject *origin = paal_sga_unwrap(item)) {
            int known = -1;
            if (PyType_CheckExact(origin)) {
                known = PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(origin)) ? 1 : 0;
            }
            else if (paal_abc_is(origin) && paal_abc_counter != nullptr) {
                known = paal_abc_lookup(tp, origin, paal_abc_counter);
            }
            Py_DECREF(origin);
            if (known != 0) {
                return known;
            }
        }
        else {
            return -1;
        }
    }
    return 0;
}

// issubclass where it can be answered without running any Python: `derived` is a PyTypeObject, `cls` is a plain
// `type` (exact PyType_IsSubtype), an ABC with a remembered answer, or an exact tuple of such items.
static int
paal_issubclass_remembered(PyObject *derived, PyObject *cls)
{
    if (!PyType_Check(derived)) {
        return -1;
    }
    PyTypeObject *sub = reinterpret_cast<PyTypeObject *>(derived);
    Py_ssize_t n = 1;
    PyObject *const *items = &cls;
    if (PyTuple_CheckExact(cls)) {
        n = PyTuple_GET_SIZE(cls);
        items = &PyTuple_GET_ITEM(cls, 0);
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *item = items[i];
        if (PyType_CheckExact(item)) {
            if (derived == item || PyType_IsSubtype(sub, reinterpret_cast<PyTypeObject *>(item))) {
                return 1;
            }
        }
        else if (paal_abc_is(item) && paal_abc_counter != nullptr) {
            int known = paal_abc_lookup(sub, item, paal_abc_counter);
            if (known != 0) {
                return known;
            }
        }
        else if (PyObject *origin = paal_sga_unwrap(item)) {
            int known = -1;
            if (PyType_CheckExact(origin)) {
                known = (derived == origin || PyType_IsSubtype(sub, reinterpret_cast<PyTypeObject *>(origin))) ? 1 : 0;
            }
            else if (paal_abc_is(origin) && paal_abc_counter != nullptr) {
                known = paal_abc_lookup(sub, origin, paal_abc_counter);
            }
            Py_DECREF(origin);
            if (known != 0) {
                return known;
            }
        }
        else {
            return -1;
        }
    }
    return 0;
}

static int
paal_issubclass(PyObject *derived, PyObject *cls)
{
    PyObject *unwrapped = PyType_Check(derived) ? paal_sga_unwrap(cls) : nullptr;
    PyObject *target = unwrapped != nullptr ? unwrapped : cls;
    if (PyType_Check(derived)) {
        PyTypeObject *sub = reinterpret_cast<PyTypeObject *>(derived);
        if (unwrapped != nullptr && PyType_CheckExact(unwrapped)) {
            int r = (derived == unwrapped || PyType_IsSubtype(sub, reinterpret_cast<PyTypeObject *>(unwrapped))) ? 1 : 0;
            Py_DECREF(unwrapped);
            return r;
        }
        if (paal_abc_counter != nullptr && paal_abc_is_or_probe(target)) {
            int known = paal_abc_lookup(sub, target, paal_abc_counter);
            if (known >= 0) {
                Py_XDECREF(unwrapped);
                return known;
            }
            uint64_t asked_at = _Py_atomic_load_uint64(paal_abc_counter);
            uint64_t key = paal_abc_key(sub, target);
            if (key == 0) {
                PyUnstable_Type_AssignVersionTag(sub);
                PyUnstable_Type_AssignVersionTag(reinterpret_cast<PyTypeObject *>(target));
                key = paal_abc_key(sub, target);
            }
            int r = PyObject_IsSubclass(derived, target);
            if (r >= 0 && key != 0 && paal_abc_key(sub, target) == key &&
                    paal_plain_class_version(sub) == static_cast<unsigned int>(key >> 32)) {
                paal_abc_remember(key, paal_abc_counter, asked_at, r);
            }
            Py_XDECREF(unwrapped);
            return r;
        }
    }
    Py_XDECREF(unwrapped);
    return PyObject_IsSubclass(derived, cls);
}


// ... and where the answer is one a site can keep (docs/87): `cls` a class whose metaclass is `type`, or a tuple of
// nothing but such - asked about by a constant of the site's, so always this one. What isinstance says then hangs on
// the instance's type as it is and on nothing else - its mro for yes; for no, that and its `__class__` being
// object's own (the negative table's terms) - and a type's version is unique to one state of one type. The site's
// two words: the version the answer was last no for, and the one it was last yes for; the generated code compares
// the type's version with each, in line, before it comes here. A version of 0 - none assigned - is never kept, nor
// one that moved while the answer was being found.
static int
paal_isinstance_site(PyObject *inst, PyObject *cls, uint64_t *words)
{
    PyTypeObject *tp = Py_TYPE(inst);
    uint32_t version = FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag);
    int known = paal_isinstance_remembered(inst, cls);
    if (known < 0 || version == 0) {
        return known;
    }
    Py_ssize_t n = 1;
    PyObject *const *items = &cls;
    if (PyTuple_CheckExact(cls)) {
        n = PyTuple_GET_SIZE(cls);
        items = &PyTuple_GET_ITEM(cls, 0);
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        if (!PyType_CheckExact(items[i])) {
            return known;  // (an ABC's answer is its caches', which a registration changes: not the site's to keep)
        }
    }
    if (FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag) == version) {
        _Py_atomic_store_uint64_relaxed(&words[known], version);
    }
    return known;
}

// 4-word (2-NO + 2-YES LRU) variant of paal_isinstance_site: `words` layout is [no0, no1, yes0, yes1].
static int
paal_isinstance_site4(PyObject *inst, PyObject *cls, uint64_t *words)
{
    PyTypeObject *tp = Py_TYPE(inst);
    uint32_t version = FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag);
    int known = paal_isinstance_remembered(inst, cls);
    if (known < 0 || version == 0) {
        return known;
    }
    Py_ssize_t n = 1;
    PyObject *const *items = &cls;
    if (PyTuple_CheckExact(cls)) {
        n = PyTuple_GET_SIZE(cls);
        items = &PyTuple_GET_ITEM(cls, 0);
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        if (!PyType_CheckExact(items[i])) {
            return known;
        }
    }
    if (FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag) == version) {
        int base = known ? 2 : 0;
        uint64_t prev = _Py_atomic_load_uint64_relaxed(&words[base]);
        if (prev != version) {
            _Py_atomic_store_uint64_relaxed(&words[base + 1], prev);
            _Py_atomic_store_uint64_relaxed(&words[base], version);
        }
    }
    return known;
}

// ABC / typing._SpecialGenericAlias inline site cache (3 packed 64-bit words: [yes0, no0, no1]), where each word
// atomically packs `(abc_counter << 32) | tp_version_tag`. Single-word atomic compare prevents torn reads across
// concurrent ABC.register() invalidations on free-threaded builds.
static int
paal_isinstance_abc_site(PyObject *inst, PyObject *cls, uint64_t *words)
{
    uint64_t *counter = paal_abc_counter;
    uint64_t tok0 = counter != nullptr ? _Py_atomic_load_uint64(counter) : 0;
    PyTypeObject *tp = Py_TYPE(inst);
    uint32_t version = FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag);
    int known = paal_isinstance_remembered(inst, cls);
    if (known < 0 || version == 0 || counter == nullptr || tok0 == 0 || tok0 >= (UINT64_C(1) << 31)) {
        return known;
    }
    if (FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag) == version && _Py_atomic_load_uint64(counter) == tok0) {
        uint64_t packed = (tok0 << 32) | static_cast<uint64_t>(version);
        if (known) {
            _Py_atomic_store_uint64_relaxed(&words[0], packed);
        }
        else {
            uint64_t prev = _Py_atomic_load_uint64_relaxed(&words[1]);
            if (prev != packed) {
                _Py_atomic_store_uint64_relaxed(&words[2], prev);
                _Py_atomic_store_uint64_relaxed(&words[1], packed);
            }
        }
    }
    return known;
}


// UNPACK_SEQUENCE_LIST (bytecodes.c, free-threaded; docs/48): an exact list of exactly n items, read under its lock
// taken without blocking - a new reference to each item into the window, the last item first (CPython's order). 0 -
// contended, or another size - leaves it to the generic unpack, the window untouched.
static int
paal_unpack_list(PyObject *list, Py_ssize_t n, _PyStackRef *out)
{
    if (!PyMutex_LockFast(&list->ob_mutex)) {  // LOCK_OBJECT
        return 0;
    }
    if (PyList_GET_SIZE(list) != n) {
        PyMutex_Unlock(&list->ob_mutex);
        return 0;
    }
    PyObject **items = _PyList_ITEMS(list);
    for (Py_ssize_t i = n; --i >= 0; ) {
        *out++ = PyStackRef_FromPyObjectNew(items[i]);
    }
    PyMutex_Unlock(&list->ob_mutex);
    return 1;
}


// A local held as a machine number is given its object (docs/87): hir's MaterializeLocal, and every local so held on
// every way out of its typed code - which is why this is the runtime's and not the generated code's, where it was a
// hundred and fifty bytes for each of them at each way out. The slot keeps what it has where that is already an int
// (a float) of this very value - the bits, for a float: a zero of the other sign is another float, a NaN is itself.
// Else a new object is stored, and what the slot held - a number, or nothing: closing it runs nothing - given up.
// An allocation that fails ends the process, as the generated code's own does (docs/74): the frame is by then not
// one the interpreter can take.
static void
paal_local_int(_PyStackRef *slot, Py_ssize_t value)
{
    _PyStackRef cur = *slot;
    if (!PyStackRef_IsNull(cur)) {
        PyObject *obj = PyStackRef_AsPyObjectBorrow(cur);
        if (PyLong_CheckExact(obj) && _PyLong_IsCompact(reinterpret_cast<PyLongObject *>(obj)) &&
                _PyLong_CompactValue(reinterpret_cast<PyLongObject *>(obj)) == value) {
            return;
        }
    }
    PyObject *boxed = PyLong_FromSsize_t(value);
    if (boxed == nullptr) {
        Py_FatalError("paal: out of memory in compiled code");
    }
    *slot = PyStackRef_FromPyObjectSteal(boxed);
    PyStackRef_XCLOSE(cur);
}


static void
paal_local_float(_PyStackRef *slot, double value)
{
    _PyStackRef cur = *slot;
    if (!PyStackRef_IsNull(cur)) {
        PyObject *obj = PyStackRef_AsPyObjectBorrow(cur);
        if (PyFloat_CheckExact(obj)) {
            double held = PyFloat_AS_DOUBLE(obj);
            if (memcmp(&held, &value, sizeof held) == 0) {
                return;
            }
        }
    }
    PyObject *boxed = PyFloat_FromDouble(value);
    if (boxed == nullptr) {
        Py_FatalError("paal: out of memory in compiled code");
    }
    *slot = PyStackRef_FromPyObjectSteal(boxed);
    PyStackRef_XCLOSE(cur);
}


// `x[i]` of exactly a tuple, a list or a str by a machine int - negative: from the end (docs/87). A new counted
// reference to the item, or null with no error set where there is none to give this way: the index out of range, a
// list that is another thread's and not yet marked shared, or one read while it changed. The generated code then
// leaves to the interpreter, which answers either way - with the item, taking the lock this may not wait for, or
// with the type's own IndexError. These run nothing, collect nothing and wait for nothing: called mid-instruction,
// the frame not in order (see paal_feedback_note_type).
static PyObject *
paal_tuple_item(PyObject *tuple, Py_ssize_t index)
{
    Py_ssize_t size = PyTuple_GET_SIZE(tuple);
    if (index < 0) {
        index += size;
    }
    if (static_cast<size_t>(index) >= static_cast<size_t>(size)) {
        return nullptr;
    }
    return Py_NewRef(PyTuple_GET_ITEM(tuple, index));  // (a tuple's items are its own for good)
}


// listobject.c's list_get_item_ref, as far as it goes without the list's lock (its `list_item_impl` is behind a
// critical section): the list this thread's own, or marked shared - its item arrays are then freed only once no
// thread can be reading them; the index within the size and within the capacity of the array as loaded, each read
// once; the item taken so that it cannot be one another thread has just replaced.
static PyObject *
paal_list_item(PyObject *list, Py_ssize_t index)
{
    if (!_Py_IsOwnedByCurrentThread(list) && !_PyObject_GC_IS_SHARED(list)) {
        return nullptr;
    }
    Py_ssize_t size = PyList_GET_SIZE(list);
    if (index < 0) {
        index += size;
    }
    if (static_cast<size_t>(index) >= static_cast<size_t>(size)) {
        return nullptr;
    }
    PyObject **items = static_cast<PyObject **>(
        _Py_atomic_load_ptr(&reinterpret_cast<PyListObject *>(list)->ob_item));
    if (items == nullptr) {
        return nullptr;
    }
    // (listobject.c's _PyListArray: the capacity is the word before the items)
    Py_ssize_t capacity = _Py_atomic_load_ssize_relaxed(reinterpret_cast<Py_ssize_t *>(items) - 1);
    if (static_cast<size_t>(index) >= static_cast<size_t>(capacity)) {
        return nullptr;
    }
    return _Py_TryXGetRef(&items[index]);
}


// (unicodeobject.c's unicode_getitem: one character as a str - of the ASCII range, the one str there is of it)
static PyObject *
paal_str_item(PyObject *str, Py_ssize_t index)
{
    Py_ssize_t size = PyUnicode_GET_LENGTH(str);
    if (index < 0) {
        index += size;
    }
    if (static_cast<size_t>(index) >= static_cast<size_t>(size)) {
        return nullptr;
    }
    Py_UCS4 ch = PyUnicode_READ_CHAR(str, index);
    if (ch < 128) {
        return reinterpret_cast<PyObject *>(&_Py_SINGLETON(strings).ascii[ch]);  // (immortal)
    }
    PyObject *made = PyUnicode_FromOrdinal(static_cast<int>(ch));  // (a str: its making collects nothing)
    if (made == nullptr) {
        PyErr_Clear();
    }
    return made;
}


// Pure C double read of exact `array.array('d')[index]` via public buffer protocol: returns 1 on success, 0 to leave.
static int
paal_array_get_double(PyObject *arr, Py_ssize_t index, double *out)
{
    Py_buffer view;
    if (PyObject_GetBuffer(arr, &view, PyBUF_FORMAT) < 0) {
        PyErr_Clear();
        return 0;
    }
    int ok = 0;
    if (view.format != nullptr && view.format[0] == 'd' && view.format[1] == '\0' &&
        view.itemsize == static_cast<Py_ssize_t>(sizeof(double)))
    {
        Py_ssize_t n = view.len / static_cast<Py_ssize_t>(sizeof(double));
        if (index < 0) {
            index += n;
        }
        if (static_cast<size_t>(index) < static_cast<size_t>(n)) {
            *out = static_cast<const double *>(view.buf)[index];
            ok = 1;
        }
    }
    PyBuffer_Release(&view);
    return ok;
}


// Pure C double write of exact `array.array('d')[index] = val` via public buffer protocol: returns 1 on success, 0 to leave.
static int
paal_array_set_double(PyObject *arr, Py_ssize_t index, double val)
{
    Py_buffer view;
    if (PyObject_GetBuffer(arr, &view, PyBUF_FORMAT | PyBUF_WRITABLE) < 0) {
        PyErr_Clear();
        return 0;
    }
    int ok = 0;
    if (!view.readonly && view.format != nullptr && view.format[0] == 'd' && view.format[1] == '\0' &&
        view.itemsize == static_cast<Py_ssize_t>(sizeof(double)))
    {
        Py_ssize_t n = view.len / static_cast<Py_ssize_t>(sizeof(double));
        if (index < 0) {
            index += n;
        }
        if (static_cast<size_t>(index) < static_cast<size_t>(n)) {
            static_cast<double *>(view.buf)[index] = val;
            ok = 1;
        }
    }
    PyBuffer_Release(&view);
    return ok;
}


// Pure C integer read of exact `array.array[index]` (for integer typecodes) via public buffer protocol.
// Returns 1 and writes compact int to *out on success, 0 to leave.
static int
paal_array_get_int(PyObject *arr, Py_ssize_t index, int64_t *out)
{
    Py_buffer view;
    if (PyObject_GetBuffer(arr, &view, PyBUF_FORMAT) < 0) {
        PyErr_Clear();
        return 0;
    }
    int ok = 0;
    if (view.format != nullptr && view.format[1] == '\0' && view.itemsize > 0) {
        Py_ssize_t n = view.len / view.itemsize;
        if (index < 0) {
            index += n;
        }
        if (static_cast<size_t>(index) < static_cast<size_t>(n)) {
            int64_t v = 0;
            bool matched = true;
            char fmt = view.format[0];
            if (fmt == 'i' && view.itemsize == static_cast<Py_ssize_t>(sizeof(int))) {
                v = static_cast<const int *>(view.buf)[index];
            }
            else if (fmt == 'l' && view.itemsize == static_cast<Py_ssize_t>(sizeof(long))) {
                v = static_cast<const long *>(view.buf)[index];
            }
            else if (fmt == 'q' && view.itemsize == static_cast<Py_ssize_t>(sizeof(long long))) {
                v = static_cast<const long long *>(view.buf)[index];
            }
            else if (fmt == 'h' && view.itemsize == static_cast<Py_ssize_t>(sizeof(short))) {
                v = static_cast<const short *>(view.buf)[index];
            }
            else if (fmt == 'b' && view.itemsize == 1) {
                v = static_cast<const signed char *>(view.buf)[index];
            }
            else if (fmt == 'B' && view.itemsize == 1) {
                v = static_cast<const unsigned char *>(view.buf)[index];
            }
            else if (fmt == 'H' && view.itemsize == static_cast<Py_ssize_t>(sizeof(unsigned short))) {
                v = static_cast<const unsigned short *>(view.buf)[index];
            }
            else if (fmt == 'I' && view.itemsize == static_cast<Py_ssize_t>(sizeof(unsigned int))) {
                v = static_cast<int64_t>(static_cast<const unsigned int *>(view.buf)[index]);
            }
            else {
                matched = false;
            }
            constexpr int64_t limit = int64_t{1} << 30;
            if (matched && v > -limit && v < limit) {
                *out = v;
                ok = 1;
            }
        }
    }
    PyBuffer_Release(&view);
    return ok;
}


// Pure C integer write of exact `array.array[index] = val` (for integer or 'd' typecodes) via public buffer protocol.
static int
paal_array_set_int(PyObject *arr, Py_ssize_t index, int64_t val)
{
    Py_buffer view;
    if (PyObject_GetBuffer(arr, &view, PyBUF_FORMAT | PyBUF_WRITABLE) < 0) {
        PyErr_Clear();
        return 0;
    }
    int ok = 0;
    if (!view.readonly && view.format != nullptr && view.format[1] == '\0' && view.itemsize > 0) {
        Py_ssize_t n = view.len / view.itemsize;
        if (index < 0) {
            index += n;
        }
        if (static_cast<size_t>(index) < static_cast<size_t>(n)) {
            char fmt = view.format[0];
            if (fmt == 'i' && view.itemsize == static_cast<Py_ssize_t>(sizeof(int)) &&
                val >= INT_MIN && val <= INT_MAX)
            {
                static_cast<int *>(view.buf)[index] = static_cast<int>(val);
                ok = 1;
            }
            else if (fmt == 'l' && view.itemsize == static_cast<Py_ssize_t>(sizeof(long)) &&
                     val >= LONG_MIN && val <= LONG_MAX)
            {
                static_cast<long *>(view.buf)[index] = static_cast<long>(val);
                ok = 1;
            }
            else if (fmt == 'q' && view.itemsize == static_cast<Py_ssize_t>(sizeof(long long))) {
                static_cast<long long *>(view.buf)[index] = static_cast<long long>(val);
                ok = 1;
            }
            else if (fmt == 'd' && view.itemsize == static_cast<Py_ssize_t>(sizeof(double))) {
                static_cast<double *>(view.buf)[index] = static_cast<double>(val);
                ok = 1;
            }
        }
    }
    PyBuffer_Release(&view);
    return ok;
}


// Pure C integer bitwise/shift op (`kind`: 0=and, 1=or, 2=xor, 3=lshift, 4=rshift) on exact ints.
// Fast paths for signed int64 and unsigned uint64 (including MASK64 and 1<<63), with pure-C arbitrary-precision
// PyLong_Type fallback so wide bitsets never deopt. Returns nullptr to leave on non-int or error (e.g. neg shift).
// Fast inline decoding of 1-, 2-, and 3-digit PyLongObject into signed int64_t / unsigned uint64_t.
// Avoids PyLong_AsUnsignedLongLong's OverflowError allocation on >64-bit ints (e.g. 200-bit bitmasks).
static inline bool
paal_try_int64(PyObject *x, int64_t *out)
{
#if PyLong_SHIFT == 30
    const PyLongObject *v = reinterpret_cast<const PyLongObject *>(x);
    uintptr_t tag = v->long_value.lv_tag;
    size_t nd = tag >> _PyLong_NON_SIZE_BITS;
    uintptr_t sign_bits = tag & _PyLong_SIGN_MASK;
    const digit *d = v->long_value.ob_digit;
    if (nd == 0) {
        *out = 0;
        return true;
    }
    if (nd == 1) {
        int64_t m = static_cast<int64_t>(d[0]);
        *out = (sign_bits == 2) ? -m : m;
        return true;
    }
    if (nd == 2) {
        int64_t m = (static_cast<int64_t>(d[1]) << 30) | static_cast<int64_t>(d[0]);
        *out = (sign_bits == 2) ? -m : m;
        return true;
    }
    if (nd == 3) {
        if (d[2] < 8U) {
            int64_t m = (static_cast<int64_t>(d[2]) << 60) |
                (static_cast<int64_t>(d[1]) << 30) | static_cast<int64_t>(d[0]);
            *out = (sign_bits == 2) ? -m : m;
            return true;
        }
        if (sign_bits == 2 && d[2] == 8U && d[1] == 0U && d[0] == 0U) {
            *out = INT64_MIN;
            return true;
        }
    }
    return false;
#else
    int ov = 0;
    long long val = PyLong_AsLongLongAndOverflow(x, &ov);
    if (ov != 0) {
        return false;
    }
    *out = static_cast<int64_t>(val);
    return true;
#endif
}

static inline bool
paal_try_uint64(PyObject *x, uint64_t *out)
{
#if PyLong_SHIFT == 30
    const PyLongObject *v = reinterpret_cast<const PyLongObject *>(x);
    uintptr_t tag = v->long_value.lv_tag;
    uintptr_t sign_bits = tag & _PyLong_SIGN_MASK;
    if (sign_bits == 2) {
        return false;
    }
    size_t nd = tag >> _PyLong_NON_SIZE_BITS;
    const digit *d = v->long_value.ob_digit;
    if (nd == 0) {
        *out = 0;
        return true;
    }
    if (nd == 1) {
        *out = static_cast<uint64_t>(d[0]);
        return true;
    }
    if (nd == 2) {
        *out = (static_cast<uint64_t>(d[1]) << 30) | static_cast<uint64_t>(d[0]);
        return true;
    }
    if (nd == 3 && d[2] < 16U) {
        *out = (static_cast<uint64_t>(d[2]) << 60) |
            (static_cast<uint64_t>(d[1]) << 30) | static_cast<uint64_t>(d[0]);
        return true;
    }
    return false;
#else
    int64_t sv = 0;
    if (paal_try_int64(x, &sv) && sv >= 0) {
        *out = static_cast<uint64_t>(sv);
        return true;
    }
    return false;
#endif
}


// Pure C integer bitwise/shift op (`kind`: 0=and, 1=or, 2=xor, 3=lshift, 4=rshift) on exact ints.
// Fast-paths signed 64-bit and unsigned 64-bit (MASK64, 1<<63), falling back cleanly to PyLong_Type's pure-C
// arbitrary-precision methods for >64-bit ints (e.g. bitmasks in stack.reuse_slots) with zero OverflowError allocs.
static PyObject *
paal_int_bitop(int kind, PyObject *a, PyObject *b)
{
    if (!PyLong_CheckExact(a) || !PyLong_CheckExact(b)) {
        return nullptr;
    }
    int64_t va = 0, vb = 0;
    if (paal_try_int64(a, &va) && paal_try_int64(b, &vb)) {
        int64_t res = 0;
        bool ok = true;
        switch (kind) {
            case 0:  // and
                res = va & vb;
                break;
            case 1:  // or
                res = va | vb;
                break;
            case 2:  // xor
                res = va ^ vb;
                break;
            case 3: {  // lshift
                if (vb < 0) {
                    return nullptr;
                }
                if (vb >= 63) {
                    ok = false;
                }
                else if (va != 0 && vb > 0) {
                    int64_t lim = INT64_MAX >> vb;
                    if (va > lim || va < -lim) {
                        ok = false;
                    }
                }
                if (ok) {
                    res = static_cast<int64_t>(static_cast<uint64_t>(va) << vb);
                }
                break;
            }
            case 4:  // rshift
                if (vb < 0) {
                    return nullptr;
                }
                res = (vb >= 63) ? (va < 0 ? -1LL : 0LL) : (va >> vb);
                break;
            default:
                return nullptr;
        }
        if (ok) {
            PyObject *out = PyLong_FromLongLong(res);
            if (out == nullptr) {
                PyErr_Clear();
            }
            return out;
        }
    }
    uint64_t ua = 0, ub = 0;
    if (paal_try_uint64(a, &ua) && paal_try_uint64(b, &ub)) {
        uint64_t ures = 0;
        bool uok = true;
        switch (kind) {
            case 0:
                ures = ua & ub;
                break;
            case 1:
                ures = ua | ub;
                break;
            case 2:
                ures = ua ^ ub;
                break;
            case 3:
                if (ub < 64 && (ua == 0 || ua <= (UINT64_MAX >> ub))) {
                    ures = ua << ub;
                }
                else {
                    uok = false;
                }
                break;
            case 4:
                ures = ub >= 64 ? 0ULL : (ua >> ub);
                break;
            default:
                return nullptr;
        }
        if (uok) {
            PyObject *out = PyLong_FromUnsignedLongLong(ures);
            if (out == nullptr) {
                PyErr_Clear();
            }
            return out;
        }
    }

    PyNumberMethods *nb = PyLong_Type.tp_as_number;
    binaryfunc fn = nullptr;
    switch (kind) {
        case 0: fn = nb->nb_and; break;
        case 1: fn = nb->nb_or; break;
        case 2: fn = nb->nb_xor; break;
        case 3: fn = nb->nb_lshift; break;
        case 4: fn = nb->nb_rshift; break;
        default: return nullptr;
    }
    PyObject *out = fn(a, b);
    if (out == nullptr) {
        PyErr_Clear();
    }
    return out;
}


// Pure C integer arithmetic (`kind`: 0=add, 1=sub, 2=mul, 3=floordiv, 4=mod) on exact ints,
// handling 64-bit and arbitrary-precision ints with zero deopts; returns nullptr on non-int/ZeroDivisionError/OOM.
static PyObject *
paal_int_arith(int kind, PyObject *a, PyObject *b)
{
    if (!PyLong_CheckExact(a) || !PyLong_CheckExact(b)) {
        return nullptr;
    }
    int64_t va = 0, vb = 0;
    if (paal_try_int64(a, &va) && paal_try_int64(b, &vb)) {
        int64_t res = 0;
        bool ok = false;
        switch (kind) {
            case 0:
                ok = !__builtin_add_overflow(va, vb, &res);
                break;
            case 1:
                ok = !__builtin_sub_overflow(va, vb, &res);
                break;
            case 2:
                ok = !__builtin_mul_overflow(va, vb, &res);
                break;
            case 3:  // floordiv
                if (vb == 0) {
                    return nullptr;
                }
                if (!(va == INT64_MIN && vb == -1)) {
                    int64_t q = va / vb;
                    int64_t r = va % vb;
                    if (r != 0 && ((va ^ vb) < 0)) {
                        q--;
                    }
                    res = q;
                    ok = true;
                }
                break;
            case 4:  // mod
                if (vb == 0) {
                    return nullptr;
                }
                if (!(va == INT64_MIN && vb == -1)) {
                    int64_t r = va % vb;
                    if (r != 0 && ((va ^ vb) < 0)) {
                        r += vb;
                    }
                    res = r;
                    ok = true;
                }
                break;
            default:
                return nullptr;
        }
        if (ok) {
            PyObject *out = PyLong_FromLongLong(res);
            if (out == nullptr) {
                PyErr_Clear();
            }
            return out;
        }
    }
    PyNumberMethods *nb = PyLong_Type.tp_as_number;
    binaryfunc fn = nullptr;
    switch (kind) {
        case 0: fn = nb->nb_add; break;
        case 1: fn = nb->nb_subtract; break;
        case 2: fn = nb->nb_multiply; break;
        case 3: fn = nb->nb_floor_divide; break;
        case 4: fn = nb->nb_remainder; break;
        default: return nullptr;
    }
    PyObject *out = fn(a, b);
    if (out == nullptr) {
        PyErr_Clear();
    }
    return out;
}


// Pure C unary integer op (`kind`: 0=neg, 1=invert) on exact ints, including 64-bit and arbitrary precision.
static PyObject *
paal_int_unary(int kind, PyObject *a)
{
    if (!PyLong_CheckExact(a)) {
        return nullptr;
    }
    int64_t va = 0;
    if (paal_try_int64(a, &va)) {
        if (kind == 0 && va != INT64_MIN) {
            PyObject *out = PyLong_FromLongLong(-va);
            if (out == nullptr) {
                PyErr_Clear();
            }
            return out;
        }
        if (kind == 1) {
            PyObject *out = PyLong_FromLongLong(~va);
            if (out == nullptr) {
                PyErr_Clear();
            }
            return out;
        }
    }
    PyNumberMethods *nb = PyLong_Type.tp_as_number;
    unaryfunc fn = kind == 0 ? nb->nb_negative : (kind == 1 ? nb->nb_invert : nullptr);
    if (fn == nullptr) {
        return nullptr;
    }
    PyObject *out = fn(a);
    if (out == nullptr) {
        PyErr_Clear();
    }
    return out;
}


static inline bool
paal_is_plain_int_cmp_obj(PyObject *x)
{
    PyTypeObject *tp = Py_TYPE(x);
    return tp == &PyLong_Type ||
        (PyType_FastSubclass(tp, Py_TPFLAGS_LONG_SUBCLASS) &&
         tp->tp_richcompare == PyLong_Type.tp_richcompare);
}


// Pure C integer comparison (`op`: Py_LT..Py_GE) for exact ints and unmodified int subclasses (IntEnum, bool),
// handling 64-bit, unsigned uint64, and arbitrary-precision ints with zero deopts. Returns 0, 1, or -1 (leave).
static int
paal_int_cmp(int op, PyObject *a, PyObject *b)
{
    if (!paal_is_plain_int_cmp_obj(a) || !paal_is_plain_int_cmp_obj(b)) {
        return -1;
    }
    int64_t va = 0, vb = 0;
    if (paal_try_int64(a, &va) && paal_try_int64(b, &vb)) {
        switch (op) {
            case Py_LT: return va < vb;
            case Py_LE: return va <= vb;
            case Py_EQ: return va == vb;
            case Py_NE: return va != vb;
            case Py_GT: return va > vb;
            case Py_GE: return va >= vb;
            default: return -1;
        }
    }
    uint64_t ua = 0, ub = 0;
    if (paal_try_uint64(a, &ua) && paal_try_uint64(b, &ub)) {
        switch (op) {
            case Py_LT: return ua < ub;
            case Py_LE: return ua <= ub;
            case Py_EQ: return ua == ub;
            case Py_NE: return ua != ub;
            case Py_GT: return ua > ub;
            case Py_GE: return ua >= ub;
            default: return -1;
        }
    }
    PyObject *res = PyLong_Type.tp_richcompare(a, b, op);
    if (res == nullptr) {
        PyErr_Clear();
        return -1;
    }
    if (res == Py_NotImplemented) {
        Py_DECREF(res);
        return -1;
    }
    int ans = (res == Py_True) ? 1 : 0;
    Py_DECREF(res);
    return ans;
}


// Pure C int.bit_length() / int.bit_count() returning compact int64_t (>= 0) or -1 to leave.
static int64_t
paal_int_bit_length(PyObject *a)
{
    if (!PyLong_CheckExact(a) && !PyBool_Check(a)) {
        return -1;
    }
    const PyLongObject *v = reinterpret_cast<const PyLongObject *>(a);
    size_t nd = v->long_value.lv_tag >> _PyLong_NON_SIZE_BITS;
    if (nd == 0) {
        return 0;
    }
    uint32_t top = static_cast<uint32_t>(v->long_value.ob_digit[nd - 1]);
    int64_t bits = static_cast<int64_t>(nd - 1) * PyLong_SHIFT + (32 - __builtin_clz(top));
    if (bits >= (1LL << 30)) {
        return -1;
    }
    return bits;
}

static int64_t
paal_int_bit_count(PyObject *a)
{
    if (!PyLong_CheckExact(a) && !PyBool_Check(a)) {
        return -1;
    }
    const PyLongObject *v = reinterpret_cast<const PyLongObject *>(a);
    size_t nd = v->long_value.lv_tag >> _PyLong_NON_SIZE_BITS;
    int64_t cnt = 0;
    for (size_t i = 0; i < nd; i++) {
        cnt += __builtin_popcount(static_cast<uint32_t>(v->long_value.ob_digit[i]));
    }
    if (cnt >= (1LL << 30)) {
        return -1;
    }
    return cnt;
}

static int64_t
paal_i64_bit_length(int64_t v)
{
    uint64_t u = v < 0 ? static_cast<uint64_t>(-v) : static_cast<uint64_t>(v);
    return u == 0 ? 0 : static_cast<int64_t>(64 - __builtin_clzll(u));
}

static int64_t
paal_i64_bit_count(int64_t v)
{
    uint64_t u = v < 0 ? static_cast<uint64_t>(-v) : static_cast<uint64_t>(v);
    return static_cast<int64_t>(__builtin_popcountll(u));
}


// Whether `tp` is `int` or an `int` subclass using `int.__index__` directly (e.g. enum.IntEnum, bool).
static int
paal_is_plain_int_index(PyTypeObject *tp)
{
    return (tp == &PyLong_Type ||
        (PyType_FastSubclass(tp, Py_TPFLAGS_LONG_SUBCLASS) &&
         tp->tp_as_number != nullptr &&
         tp->tp_as_number->nb_index == PyLong_Type.tp_as_number->nb_index)) ? 1 : 0;
}


// Pure C byte read of exact `bytes[index]`: returns 0..255 or -1 on out-of-bounds.
static Py_ssize_t
paal_bytes_item(PyObject *b, Py_ssize_t index)
{
    Py_ssize_t size = PyBytes_GET_SIZE(b);
    if (index < 0) {
        index += size;
    }
    if (static_cast<size_t>(index) >= static_cast<size_t>(size)) {
        return -1;
    }
    return static_cast<unsigned char>(PyBytes_AS_STRING(b)[index]);
}


// Pure C length of a built-in sized container (or -1 if not one of them): runs no Python and cannot raise.
static Py_ssize_t
paal_fast_len(PyObject *obj)
{
    PyTypeObject *tp = Py_TYPE(obj);
    if (tp == &PyList_Type || tp == &PyTuple_Type || tp == &PyBytes_Type || tp == &PyByteArray_Type) {
        return Py_SIZE(obj);
    }
    if (tp == &PyUnicode_Type) {
        return PyUnicode_GET_LENGTH(obj);
    }
    if (tp == &PyDict_Type) {
        return PyDict_GET_SIZE(obj);
    }
    if (tp == &PySet_Type || tp == &PyFrozenSet_Type) {
        return PySet_GET_SIZE(obj);
    }
    if (tp == &PyMemoryView_Type) {
        PyMemoryViewObject *mv = reinterpret_cast<PyMemoryViewObject *>(obj);
        if ((mv->flags & _Py_MEMORYVIEW_RELEASED) == 0 && mv->view.ndim > 0) {
            return mv->view.shape[0];
        }
    }
    return -1;
}


// Pure C length of an exact collections.deque (its tp_as_sequence->sq_length runs no Python and cannot raise).
static Py_ssize_t
paal_deque_len(PyObject *dq)
{
    return Py_TYPE(dq)->tp_as_sequence->sq_length(dq);
}


// Pure C dict lookup / containment for exact str keys (on unicode dicts) or pointer-identical keys (on general dicts,
// e.g. type-keyed registries). Never calls Python __hash__ or __eq__: returns nullptr / -1 on any uncertain collision
// so the caller leaves to the interpreter.
static inline Py_ssize_t
paal_dictkeys_get_index_raw(const PyDictKeysObject *keys, size_t i)
{
    int log2size = keys->dk_log2_size;
    if (log2size < 8) {
        return reinterpret_cast<const int8_t *>(keys->dk_indices)[i];
    }
    if (log2size < 16) {
        return reinterpret_cast<const int16_t *>(keys->dk_indices)[i];
    }
    if (log2size < 32) {
        return reinterpret_cast<const int32_t *>(keys->dk_indices)[i];
    }
    return reinterpret_cast<const int64_t *>(keys->dk_indices)[i];
}

static inline void
paal_dictkeys_set_index_raw(PyDictKeysObject *keys, size_t i, Py_ssize_t ix)
{
    int log2size = keys->dk_log2_size;
    if (log2size < 8) {
        reinterpret_cast<int8_t *>(keys->dk_indices)[i] = static_cast<int8_t>(ix);
    }
    else if (log2size < 16) {
        reinterpret_cast<int16_t *>(keys->dk_indices)[i] = static_cast<int16_t>(ix);
    }
    else if (log2size < 32) {
        reinterpret_cast<int32_t *>(keys->dk_indices)[i] = static_cast<int32_t>(ix);
    }
    else {
        reinterpret_cast<int64_t *>(keys->dk_indices)[i] = static_cast<int64_t>(ix);
    }
}

static inline Py_ssize_t
paal_dictkeys_get_index_atomic(const PyDictKeysObject *keys, size_t i)
{
    int log2size = keys->dk_log2_size;
    if (log2size < 8) {
        return _Py_atomic_load_int8_relaxed(&reinterpret_cast<const int8_t *>(keys->dk_indices)[i]);
    }
    if (log2size < 16) {
        return _Py_atomic_load_int16_relaxed(&reinterpret_cast<const int16_t *>(keys->dk_indices)[i]);
    }
    if (log2size < 32) {
        return _Py_atomic_load_int32_relaxed(&reinterpret_cast<const int32_t *>(keys->dk_indices)[i]);
    }
    return _Py_atomic_load_int64_relaxed(&reinterpret_cast<const int64_t *>(keys->dk_indices)[i]);
}

static inline bool
paal_is_identity_eq(PyObject *obj)
{
    PyTypeObject *tp = Py_TYPE(obj);
    if (tp == &PyType_Type) {
        return true;
    }
    if (PyType_Check(obj) && tp->tp_richcompare == PyType_Type.tp_richcompare) {
        return true;
    }
    return tp->tp_richcompare == PyBaseObject_Type.tp_richcompare;
}

static inline bool
paal_is_identity_key(PyObject *obj)
{
    PyTypeObject *tp = Py_TYPE(obj);
    if (tp == &PyType_Type) {
        return true;
    }
    if (PyType_Check(obj) && tp->tp_hash == PyType_Type.tp_hash && tp->tp_richcompare == PyType_Type.tp_richcompare) {
        return true;
    }
    return tp->tp_hash == PyBaseObject_Type.tp_hash && tp->tp_richcompare == PyBaseObject_Type.tp_richcompare;
}

static inline bool
paal_is_plain_int_key(PyObject *obj)
{
    PyTypeObject *tp = Py_TYPE(obj);
    return tp == &PyLong_Type || tp == &PyBool_Type ||
        (PyType_FastSubclass(tp, Py_TPFLAGS_LONG_SUBCLASS) &&
         tp->tp_hash == PyLong_Type.tp_hash &&
         tp->tp_richcompare == PyLong_Type.tp_richcompare);
}

static inline bool
paal_is_pure_key_elem(PyObject *key, int depth)
{
    if (PyUnicode_CheckExact(key) || PyBytes_CheckExact(key) ||
            paal_is_plain_int_key(key) || key == Py_None || paal_is_identity_key(key)) {
        return true;
    }
    if (PyTuple_CheckExact(key) && depth < 3) {
        Py_ssize_t n = PyTuple_GET_SIZE(key);
        if (n <= 8) {
            for (Py_ssize_t i = 0; i < n; i++) {
                if (!paal_is_pure_key_elem(PyTuple_GET_ITEM(key, i), depth + 1)) {
                    return false;
                }
            }
            return true;
        }
    }
    return false;
}

static inline bool
paal_pure_key_hash(PyObject *key, Py_hash_t *out, bool *is_str_out)
{
    if (PyUnicode_CheckExact(key)) {
        *is_str_out = true;
        *out = PyObject_Hash(key);
        return true;
    }
    *is_str_out = false;
    if (paal_is_plain_int_key(key) || PyBytes_CheckExact(key) ||
        key == Py_None || paal_is_identity_key(key))
    {
        *out = PyObject_Hash(key);
        return true;
    }
    if (PyTuple_CheckExact(key) && paal_is_pure_key_elem(key, 0)) {
        Py_hash_t h = PyTuple_Type.tp_hash(key);
        if (h == -1) {
            PyErr_Clear();
            return false;
        }
        *out = h;
        return true;
    }
    return false;
}

static inline bool
paal_is_builtin_non_none_eq(PyObject *x)
{
    return PyTuple_CheckExact(x) || PyList_CheckExact(x) || PyDict_CheckExact(x) ||
        PySet_CheckExact(x) || PyFrozenSet_CheckExact(x) || PyFloat_CheckExact(x) || PyByteArray_CheckExact(x);
}

// Pure C equality for two objects with matching hashes (no Python __eq__ ever invoked).
// Returns 1 if definitely equal, 0 if definitely not equal, -1 if uncertain (e.g. float/user type -> leave).
static int
paal_pure_key_equal(PyObject *a, PyObject *b, int depth = 0)
{
    if (a == b) {
        return 1;
    }
    if (a == Py_None || b == Py_None) {
        PyObject *other = (a == Py_None) ? b : a;
        if (PyUnicode_CheckExact(other) || PyBytes_CheckExact(other) ||
                paal_is_plain_int_key(other) || paal_is_identity_eq(other) ||
                paal_is_builtin_non_none_eq(other)) {
            return 0;
        }
        return -1;
    }
    bool a_str = PyUnicode_CheckExact(a);
    bool b_str = PyUnicode_CheckExact(b);
    if (a_str && b_str) {
        return _PyUnicode_Equal(a, b);
    }
    bool a_bytes = PyBytes_CheckExact(a);
    bool b_bytes = PyBytes_CheckExact(b);
    if (a_bytes && b_bytes) {
        Py_ssize_t n = PyBytes_GET_SIZE(a);
        return (n == PyBytes_GET_SIZE(b) &&
                (n == 0 || memcmp(PyBytes_AS_STRING(a), PyBytes_AS_STRING(b), static_cast<size_t>(n)) == 0)) ? 1 : 0;
    }
    bool a_int = paal_is_plain_int_key(a);
    bool b_int = paal_is_plain_int_key(b);
    if (a_int && b_int) {
        int64_t va = 0, vb = 0;
        if (paal_try_int64(a, &va) && paal_try_int64(b, &vb)) {
            return va == vb ? 1 : 0;
        }
        uint64_t ua = 0, ub = 0;
        if (paal_try_uint64(a, &ua) && paal_try_uint64(b, &ub)) {
            return ua == ub ? 1 : 0;
        }
        PyObject *r = PyLong_Type.tp_richcompare(a, b, Py_EQ);
        int eq = (r == Py_True) ? 1 : 0;
        Py_XDECREF(r);
        return eq;
    }
    bool a_tup = PyTuple_CheckExact(a);
    bool b_tup = PyTuple_CheckExact(b);
    if (a_tup && b_tup) {
        if (depth >= 3) {
            return -1;
        }
        Py_ssize_t n = PyTuple_GET_SIZE(a);
        if (n != PyTuple_GET_SIZE(b)) {
            return 0;
        }
        for (Py_ssize_t i = 0; i < n; i++) {
            int eq = paal_pure_key_equal(PyTuple_GET_ITEM(a, i), PyTuple_GET_ITEM(b, i), depth + 1);
            if (eq != 1) {
                return eq;
            }
        }
        return 1;
    }
    bool a_pure = a_str || a_bytes || a_int || a_tup || paal_is_identity_eq(a);
    bool b_pure = b_str || b_bytes || b_int || b_tup || paal_is_identity_eq(b);
    if (a_pure && b_pure) {
        return 0;
    }
    return -1;
}

// Lock-free unicode key lookup for a non-shared thread-owned dict (zero atomics, zero mutex).
static inline int
paal_dict_probe_unicode_owned(
    PyDictKeysObject *keys, PyDictValues *values, PyObject *key, Py_hash_t hash, PyObject **out_val)
{
    size_t mask = (static_cast<size_t>(1) << keys->dk_log2_size) - 1;
    size_t perturb = static_cast<size_t>(hash);
    size_t i = perturb & mask;
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
    for (;;) {
        Py_ssize_t ix = paal_dictkeys_get_index_raw(keys, i);
        if (ix >= 0) {
            PyObject *ek = entries[ix].me_key;
            if (ek == key || (ek != nullptr &&
                    reinterpret_cast<PyASCIIObject *>(ek)->hash == hash && _PyUnicode_Equal(ek, key))) {
                PyObject *v = values != nullptr ? values->values[ix] : entries[ix].me_value;
                if (v != nullptr) {
                    if (out_val != nullptr) {
                        *out_val = Py_NewRef(v);
                    }
                    return 1;
                }
                return 0;
            }
        }
        else if (ix == DKIX_EMPTY) {
            return 0;
        }
        perturb >>= 5;
        i = mask & (i * 5 + perturb + 1);
    }
}

// Lock-free general key lookup for a non-shared thread-owned dict (zero atomics, zero mutex).
static inline int
paal_dict_probe_general_owned(PyDictKeysObject *keys, PyObject *key, Py_hash_t hash, PyObject **out_val)
{
    size_t mask = (static_cast<size_t>(1) << keys->dk_log2_size) - 1;
    size_t perturb = static_cast<size_t>(hash);
    size_t i = perturb & mask;
    PyDictKeyEntry *entries = DK_ENTRIES(keys);
    for (;;) {
        Py_ssize_t ix = paal_dictkeys_get_index_raw(keys, i);
        if (ix >= 0) {
            PyDictKeyEntry *ep = &entries[ix];
            if (ep->me_key == key) {
                if (ep->me_value != nullptr) {
                    if (out_val != nullptr) {
                        *out_val = Py_NewRef(ep->me_value);
                    }
                    return 1;
                }
                return 0;
            }
            if (ep->me_hash == hash && ep->me_key != nullptr) {
                int eq = paal_pure_key_equal(ep->me_key, key);
                if (eq == 1) {
                    if (ep->me_value != nullptr) {
                        if (out_val != nullptr) {
                            *out_val = Py_NewRef(ep->me_value);
                        }
                        return 1;
                    }
                    return 0;
                }
                if (eq < 0) {
                    return -1;
                }
            }
        }
        else if (ix == DKIX_EMPTY) {
            return 0;
        }
        perturb >>= 5;
        i = mask & (i * 5 + perturb + 1);
    }
}

// Lock-free QSBR lookup for an already-shared dict (returns 1 hit, 0 miss, -1 uncertain, -2 retry under lock).
static inline int
paal_dict_probe_shared(PyDictObject *mp, PyObject *key, Py_hash_t hash, bool is_str, PyObject **out_val)
{
    PyDictKeysObject *dk = static_cast<PyDictKeysObject *>(_Py_atomic_load_ptr_acquire(&mp->ma_keys));
    DictKeysKind kind = static_cast<DictKeysKind>(dk->dk_kind);
    if (kind == DICT_KEYS_UNICODE) {
        if (!is_str) {
            return dk == _Py_atomic_load_ptr_acquire(&mp->ma_keys) ? 0 : -2;
        }
        size_t mask = (static_cast<size_t>(1) << dk->dk_log2_size) - 1;
        size_t perturb = static_cast<size_t>(hash);
        size_t i = perturb & mask;
        PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(dk);
        for (;;) {
            Py_ssize_t ix = paal_dictkeys_get_index_atomic(dk, i);
            if (ix >= 0) {
                PyObject *ek = static_cast<PyObject *>(_Py_atomic_load_ptr_consume(&entries[ix].me_key));
                bool match = false;
                if (ek == key) {
                    match = true;
                }
                else if (ek != nullptr) {
                    if (_Py_IsImmortal(ek)) {
                        match = FT_ATOMIC_LOAD_SSIZE_RELAXED(reinterpret_cast<PyASCIIObject *>(ek)->hash) == hash &&
                            _PyUnicode_Equal(ek, key);
                    }
                    else {
                        if (!_Py_TryIncrefCompare(&entries[ix].me_key, ek)) {
                            return -2;
                        }
                        match = FT_ATOMIC_LOAD_SSIZE_RELAXED(reinterpret_cast<PyASCIIObject *>(ek)->hash) == hash &&
                            _PyUnicode_Equal(ek, key);
                        Py_DECREF(ek);
                    }
                }
                if (match) {
                    if (out_val != nullptr) {
                        PyObject *v = _Py_TryXGetRef(&entries[ix].me_value);
                        if (v == nullptr) {
                            if (_Py_atomic_load_ptr(&entries[ix].me_value) == nullptr &&
                                    dk == _Py_atomic_load_ptr_acquire(&mp->ma_keys)) {
                                return 0;
                            }
                            return -2;
                        }
                        if (dk != _Py_atomic_load_ptr_acquire(&mp->ma_keys)) {
                            Py_DECREF(v);
                            return -2;
                        }
                        *out_val = v;
                        return 1;
                    }
                    PyObject *v = static_cast<PyObject *>(_Py_atomic_load_ptr(&entries[ix].me_value));
                    if (dk != _Py_atomic_load_ptr_acquire(&mp->ma_keys)) {
                        return -2;
                    }
                    return v != nullptr ? 1 : 0;
                }
            }
            else if (ix == DKIX_EMPTY) {
                return dk == _Py_atomic_load_ptr_acquire(&mp->ma_keys) ? 0 : -2;
            }
            perturb >>= 5;
            i = mask & (i * 5 + perturb + 1);
        }
    }
    if (kind == DICT_KEYS_GENERAL) {
        size_t mask = (static_cast<size_t>(1) << dk->dk_log2_size) - 1;
        size_t perturb = static_cast<size_t>(hash);
        size_t i = perturb & mask;
        PyDictKeyEntry *entries = DK_ENTRIES(dk);
        for (;;) {
            Py_ssize_t ix = paal_dictkeys_get_index_atomic(dk, i);
            if (ix >= 0) {
                PyDictKeyEntry *ep = &entries[ix];
                PyObject *ek = static_cast<PyObject *>(_Py_atomic_load_ptr_consume(&ep->me_key));
                bool match = false;
                if (ek == key) {
                    match = true;
                }
                else if (ek != nullptr && _Py_atomic_load_ssize_relaxed(&ep->me_hash) == hash) {
                    int eq;
                    if (_Py_IsImmortal(ek)) {
                        eq = paal_pure_key_equal(ek, key);
                    }
                    else {
                        if (!_Py_TryIncrefCompare(&ep->me_key, ek)) {
                            return -2;
                        }
                        eq = paal_pure_key_equal(ek, key);
                        Py_DECREF(ek);
                    }
                    if (eq < 0) {
                        return -1;
                    }
                    match = (eq == 1);
                }
                if (match) {
                    if (out_val != nullptr) {
                        PyObject *v = _Py_TryXGetRef(&ep->me_value);
                        if (v == nullptr) {
                            if (_Py_atomic_load_ptr(&ep->me_value) == nullptr &&
                                    dk == _Py_atomic_load_ptr_acquire(&mp->ma_keys)) {
                                return 0;
                            }
                            return -2;
                        }
                        if (dk != _Py_atomic_load_ptr_acquire(&mp->ma_keys)) {
                            Py_DECREF(v);
                            return -2;
                        }
                        *out_val = v;
                        return 1;
                    }
                    PyObject *v = static_cast<PyObject *>(_Py_atomic_load_ptr(&ep->me_value));
                    if (dk != _Py_atomic_load_ptr_acquire(&mp->ma_keys)) {
                        return -2;
                    }
                    return v != nullptr ? 1 : 0;
                }
            }
            else if (ix == DKIX_EMPTY) {
                return dk == _Py_atomic_load_ptr_acquire(&mp->ma_keys) ? 0 : -2;
            }
            perturb >>= 5;
            i = mask & (i * 5 + perturb + 1);
        }
    }
    if (kind == DICT_KEYS_SPLIT && !is_str) {
        return dk == _Py_atomic_load_ptr_acquire(&mp->ma_keys) ? 0 : -2;
    }
    return -2;
}

// Lookup `key` in exact `dict` without running Python. `out_val != nullptr`: stores new ref on hit.
// Returns 1 on hit, 0 on definite miss, -1 if uncertain (general dict collision or unsupported key type).
static int
paal_dict_probe_pure(PyObject *dict, PyObject *key, PyObject **out_val)
{
    Py_hash_t hash;
    bool is_str = false;
    if (!paal_pure_key_hash(key, &hash, &is_str)) {
        return -1;
    }

    PyDictObject *mp = reinterpret_cast<PyDictObject *>(dict);
    if (_Py_IsOwnedByCurrentThread(dict) && !_PyObject_GC_IS_SHARED(dict)) {
        if (mp->ma_used == 0) {
            return 0;
        }
        PyDictKeysObject *keys = mp->ma_keys;
        if (keys->dk_kind == DICT_KEYS_UNICODE) {
            return is_str ? paal_dict_probe_unicode_owned(keys, nullptr, key, hash, out_val) : 0;
        }
        if (keys->dk_kind == DICT_KEYS_SPLIT) {
            if (!is_str) {
                return 0;
            }
            if (mp->ma_values != nullptr) {
                return paal_dict_probe_unicode_owned(keys, mp->ma_values, key, hash, out_val);
            }
        }
        else if (keys->dk_kind == DICT_KEYS_GENERAL) {
            return paal_dict_probe_general_owned(keys, key, hash, out_val);
        }
    }
    else if (_PyObject_GC_IS_SHARED(dict)) {
        int rc = paal_dict_probe_shared(mp, key, hash, is_str, out_val);
        if (rc != -2) {
            return rc;
        }
    }

    int status = -1;
    PyObject *found = nullptr;
    if (!PyMutex_LockFast(&dict->ob_mutex)) {
        return -1;
    }
    if (mp->ma_used == 0) {
        status = 0;
    }
    else {
        PyDictKeysObject *keys = mp->ma_keys;
        if (DK_IS_UNICODE(keys)) {
            if (!is_str) {
                status = 0;
            }
            else {
                int rc = _PyDict_GetItemRef_KnownHash_LockHeld(mp, key, hash, &found);
                if (rc == 1) {
                    status = 1;
                }
                else if (rc == 0) {
                    status = 0;
                }
            }
        }
        else if (keys->dk_kind == DICT_KEYS_GENERAL) {
            status = paal_dict_probe_general_owned(keys, key, hash, &found);
        }
    }
    PyMutex_Unlock(&dict->ob_mutex);
    if (status == 1) {
        if (out_val != nullptr) {
            *out_val = found;
        }
        else if (found != nullptr) {
            Py_DECREF(found);
        }
    }
    return status;
}

static PyObject *
paal_dict_get_exact(PyObject *dict, PyObject *key)
{
    PyObject *val = nullptr;
    if (paal_dict_probe_pure(dict, key, &val) == 1) {
        return val;
    }
    return nullptr;
}

// Like paal_dict_get_exact, but distinguishes definite miss (nullptr -> KeyError landing) from uncertain
// (reinterpret_cast<PyObject *>(1) -> leave to interpreter).
static PyObject *
paal_dict_get_status(PyObject *dict, PyObject *key)
{
    PyObject *val = nullptr;
    int rc = paal_dict_probe_pure(dict, key, &val);
    if (rc == 1) {
        return val;
    }
    if (rc == 0) {
        return nullptr;
    }
    return reinterpret_cast<PyObject *>(1);
}

static PyObject *
paal_dict_get_default_exact(PyObject *dict, PyObject *key, PyObject *def)
{
    PyObject *val = nullptr;
    int rc = paal_dict_probe_pure(dict, key, &val);
    if (rc == 1) {
        return val;
    }
    if (rc == 0) {
        return Py_NewRef(def);
    }
    return nullptr;
}


// Pure C dict.pop(key[, default]) on a thread-owned unwatched combined exact dict with a pure key.
// `def == nullptr` means no default (miss returns nullptr -> caller leaves to raise KeyError).
// Runs zero Python callbacks and never triggers __del__ (refuses to mutate if removed key could finalize).
static PyObject *
paal_dict_pop_pure(PyObject *dict, PyObject *key, PyObject *def)
{
    if (!PyDict_CheckExact(dict) || !_Py_IsOwnedByCurrentThread(dict) || _PyObject_GC_IS_SHARED(dict)) {
        return nullptr;
    }
    Py_hash_t hash;
    bool is_str = false;
    if (!paal_pure_key_hash(key, &hash, &is_str)) {
        return nullptr;
    }
    PyDictObject *mp = reinterpret_cast<PyDictObject *>(dict);
    if ((FT_ATOMIC_LOAD_UINT64_ACQUIRE(mp->_ma_watcher_tag) & DICT_WATCHER_MASK) != 0 ||
            mp->ma_values != nullptr) {
        return nullptr;
    }
    if (mp->ma_used == 0) {
        return def != nullptr ? Py_NewRef(def) : nullptr;
    }
    PyDictKeysObject *keys = mp->ma_keys;
    if (keys->dk_refcnt != 1) {
        return nullptr;
    }
    DictKeysKind kind = static_cast<DictKeysKind>(keys->dk_kind);
    if (kind == DICT_KEYS_UNICODE) {
        if (!is_str) {
            return def != nullptr ? Py_NewRef(def) : nullptr;
        }
        size_t mask = (static_cast<size_t>(1) << keys->dk_log2_size) - 1;
        size_t perturb = static_cast<size_t>(hash);
        size_t i = perturb & mask;
        PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
        for (;;) {
            Py_ssize_t ix = paal_dictkeys_get_index_raw(keys, i);
            if (ix >= 0) {
                PyObject *ek = entries[ix].me_key;
                if (ek == key || (ek != nullptr &&
                        reinterpret_cast<PyASCIIObject *>(ek)->hash == hash && _PyUnicode_Equal(ek, key))) {
                    PyObject *old_v = entries[ix].me_value;
                    if (old_v == nullptr) {
                        return def != nullptr ? Py_NewRef(def) : nullptr;
                    }
                    paal_dictkeys_set_index_raw(keys, i, DKIX_DUMMY);
                    entries[ix].me_key = nullptr;
                    entries[ix].me_value = nullptr;
                    mp->ma_used--;
                    keys->dk_version = 0;
                    Py_DECREF(ek);  // exact str: NO_FINALIZER
                    return old_v;
                }
            }
            else if (ix == DKIX_EMPTY) {
                return def != nullptr ? Py_NewRef(def) : nullptr;
            }
            perturb >>= 5;
            i = mask & (i * 5 + perturb + 1);
        }
    }
    if (kind == DICT_KEYS_GENERAL) {
        size_t mask = (static_cast<size_t>(1) << keys->dk_log2_size) - 1;
        size_t perturb = static_cast<size_t>(hash);
        size_t i = perturb & mask;
        PyDictKeyEntry *entries = DK_ENTRIES(keys);
        for (;;) {
            Py_ssize_t ix = paal_dictkeys_get_index_raw(keys, i);
            if (ix >= 0) {
                PyDictKeyEntry *ep = &entries[ix];
                bool match = (ep->me_key == key);
                if (!match && ep->me_hash == hash && ep->me_key != nullptr) {
                    int eq = paal_pure_key_equal(ep->me_key, key);
                    if (eq < 0) {
                        return nullptr;
                    }
                    match = (eq == 1);
                }
                if (match) {
                    PyObject *old_v = ep->me_value;
                    if (old_v == nullptr) {
                        return def != nullptr ? Py_NewRef(def) : nullptr;
                    }
                    PyObject *old_k = ep->me_key;
                    if (old_k != key &&
                            !(PyLong_CheckExact(old_k) || PyUnicode_CheckExact(old_k) ||
                              PyBytes_CheckExact(old_k) || PyBool_Check(old_k) || old_k == Py_None)) {
                        return nullptr;  // leave before mutating so key __del__ cannot run here
                    }
                    paal_dictkeys_set_index_raw(keys, i, DKIX_DUMMY);
                    ep->me_key = nullptr;
                    ep->me_value = nullptr;
                    mp->ma_used--;
                    keys->dk_version = 0;
                    Py_DECREF(old_k);
                    return old_v;
                }
            }
            else if (ix == DKIX_EMPTY) {
                return def != nullptr ? Py_NewRef(def) : nullptr;
            }
            perturb >>= 5;
            i = mask & (i * 5 + perturb + 1);
        }
    }
    return nullptr;
}

static int
paal_contains_dict_exact(PyObject *dict, PyObject *key)
{
    return paal_dict_probe_pure(dict, key, nullptr);
}

static inline int
paal_contains_str_fast(PyObject *haystack, PyObject *needle)
{
    if (PyUnicode_IS_COMPACT_ASCII(needle) && PyUnicode_GET_LENGTH(needle) == 1 &&
            PyUnicode_IS_COMPACT_ASCII(haystack)) {
        Py_ssize_t hlen = PyUnicode_GET_LENGTH(haystack);
        if (hlen == 0) {
            return 0;
        }
        unsigned char c = PyUnicode_1BYTE_DATA(needle)[0];
        return memchr(PyUnicode_1BYTE_DATA(haystack), c, static_cast<size_t>(hlen)) != nullptr ? 1 : 0;
    }
    return PyUnicode_Contains(haystack, needle);
}

static int
paal_contains_str(PyObject *haystack, PyObject *needle)
{
    return paal_contains_str_fast(haystack, needle);
}

static int
paal_contains_frozenset_pure(PyObject *fset, PyObject *key)
{
    // Caller verified fset is a constant frozenset of built-in pure-eq objects and key is a built-in pure-eq type.
    return PySet_Contains(fset, key);
}

// Pure C containment probe for exact set / frozenset (mirrors CPython setobject.c:set_lookkey with LINEAR_PROBES=9).
// Returns 1 on hit, 0 on definite miss, -1 if uncertain (unsupported key, lock contended, or non-pure collision).
static int
paal_set_probe_pure(PyObject *anyset, PyObject *key)
{
    Py_hash_t hash;
    bool is_str = false;
    if (!paal_pure_key_hash(key, &hash, &is_str)) {
        return -1;
    }
    bool is_mut = PySet_CheckExact(anyset);
    if (is_mut && !PyMutex_LockFast(&anyset->ob_mutex)) {
        return -1;
    }
    PySetObject *so = reinterpret_cast<PySetObject *>(anyset);
    int status = 0;
    if (so->used > 0) {
        size_t mask = static_cast<size_t>(so->mask);
        size_t perturb = static_cast<size_t>(hash);
        size_t i = static_cast<size_t>(hash) & mask;
        for (;;) {
            setentry *entry = &so->table[i];
            int probes = (i + 9 <= mask) ? 9 : 0;
            bool done = false;
            do {
                if (entry->hash == 0 && entry->key == nullptr) {
                    status = 0;
                    done = true;
                    break;
                }
                if (entry->hash == hash) {
                    int eq = paal_pure_key_equal(entry->key, key);
                    if (eq == 1) {
                        status = 1;
                        done = true;
                        break;
                    }
                    if (eq < 0) {
                        status = -1;
                        done = true;
                        break;
                    }
                }
                entry++;
            } while (probes--);
            if (done) {
                break;
            }
            perturb >>= 5;
            i = (i * 5 + 1 + perturb) & mask;
        }
    }
    if (is_mut) {
        PyMutex_Unlock(&anyset->ob_mutex);
    }
    return status;
}


// Pure C set.add(key) on an exact set for a pure key. Returns 1 on success, 0 to leave.
// Never invokes Python __hash__, __eq__, or __del__.
static int
paal_set_add_pure(PyObject *set, PyObject *key)
{
    if (!PySet_CheckExact(set)) {
        return 0;
    }
    Py_hash_t hash;
    bool is_str = false;
    if (!paal_pure_key_hash(key, &hash, &is_str)) {
        return 0;
    }
    bool owned = _Py_IsOwnedByCurrentThread(set) && !_PyObject_GC_IS_SHARED(set);
    if (!owned && !PyMutex_LockFast(&set->ob_mutex)) {
        return 0;
    }
    PySetObject *so = reinterpret_cast<PySetObject *>(set);
    size_t mask = static_cast<size_t>(so->mask);
    size_t perturb = static_cast<size_t>(hash);
    size_t i = static_cast<size_t>(hash) & mask;
    setentry *freeslot = nullptr;
    int status = 0;  // 1=done, 2=needs_resize, 0=leave
    for (;;) {
        setentry *entry = &so->table[i];
        int probes = (i + 9 <= mask) ? 9 : 0;
        bool done = false;
        do {
            if (entry->hash == 0 && entry->key == nullptr) {
                if (freeslot != nullptr) {
                    freeslot->key = Py_NewRef(key);
                    freeslot->hash = hash;
                    so->used++;
                    status = 1;
                }
                else if (static_cast<size_t>(so->fill) * 5 < mask * 3) {
                    entry->key = Py_NewRef(key);
                    entry->hash = hash;
                    so->fill++;
                    so->used++;
                    status = 1;
                }
                else {
                    status = 2;
                }
                done = true;
                break;
            }
            if (entry->key == _PySet_Dummy) {
                if (freeslot == nullptr) {
                    freeslot = entry;
                }
            }
            else if (entry->hash == hash) {
                int eq = paal_pure_key_equal(entry->key, key);
                if (eq == 1) {
                    status = 1;
                    done = true;
                    break;
                }
                if (eq < 0) {
                    status = 0;
                    done = true;
                    break;
                }
            }
            entry++;
        } while (probes--);
        if (done) {
            break;
        }
        perturb >>= 5;
        i = (i * 5 + 1 + perturb) & mask;
    }
    if (!owned) {
        PyMutex_Unlock(&set->ob_mutex);
        return status == 1 ? 1 : 0;
    }
    if (status == 2) {
        // Thread-owned and probe verified zero non-pure collisions: PySet_Add performs pure-C resize + insert.
        if (PySet_Add(set, key) < 0) {
            PyErr_Clear();
            return 0;
        }
        return 1;
    }
    return status == 1 ? 1 : 0;
}


// Pure C set.discard(key) on an exact set for a pure key. Returns 1 on success (writing removed owned key or
// PyStackRef_NULL to *old_out so the caller releases it outside the lock), or 0 to leave.
static int
paal_set_discard_pure(PyObject *set, PyObject *key, _PyStackRef *old_out)
{
    if (!PySet_CheckExact(set)) {
        return 0;
    }
    Py_hash_t hash;
    bool is_str = false;
    if (!paal_pure_key_hash(key, &hash, &is_str)) {
        return 0;
    }
    bool owned = _Py_IsOwnedByCurrentThread(set) && !_PyObject_GC_IS_SHARED(set);
    if (!owned && !PyMutex_LockFast(&set->ob_mutex)) {
        return 0;
    }
    PySetObject *so = reinterpret_cast<PySetObject *>(set);
    int status = 1;
    *old_out = PyStackRef_NULL;
    if (so->used > 0) {
        size_t mask = static_cast<size_t>(so->mask);
        size_t perturb = static_cast<size_t>(hash);
        size_t i = static_cast<size_t>(hash) & mask;
        for (;;) {
            setentry *entry = &so->table[i];
            int probes = (i + 9 <= mask) ? 9 : 0;
            bool done = false;
            do {
                if (entry->hash == 0 && entry->key == nullptr) {
                    done = true;
                    break;
                }
                if (entry->hash == hash && entry->key != _PySet_Dummy) {
                    int eq = paal_pure_key_equal(entry->key, key);
                    if (eq == 1) {
                        PyObject *old_key = entry->key;
                        entry->key = _PySet_Dummy;
                        entry->hash = -1;
                        so->used--;
                        *old_out = PyStackRef_FromPyObjectSteal(old_key);
                        done = true;
                        break;
                    }
                    if (eq < 0) {
                        status = 0;
                        done = true;
                        break;
                    }
                }
                entry++;
            } while (probes--);
            if (done) {
                break;
            }
            perturb >>= 5;
            i = (i * 5 + 1 + perturb) & mask;
        }
    }
    if (!owned) {
        PyMutex_Unlock(&set->ob_mutex);
    }
    return status;
}


static inline bool
paal_is_nofin_pure(PyObject *k)
{
    return PyLong_CheckExact(k) || PyUnicode_CheckExact(k) || PyBytes_CheckExact(k) ||
        PyBool_Check(k) || k == Py_None;
}

static inline bool
paal_set_all_nofin_pure(PySetObject *so)
{
    Py_ssize_t n = so->mask + 1;
    setentry *tbl = so->table;
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *k = tbl[i].key;
        if (k == nullptr || k == _PySet_Dummy) {
            continue;
        }
        if (!paal_is_nofin_pure(k)) {
            return false;
        }
    }
    return true;
}

// Probe a thread-owned exact PySetObject with a known hash; returns matched setentry* in *hit_out (if non-null),
// returning 1=found, 0=not found, -1=uncertain non-pure collision.
static inline int
paal_set_probe_owned_kh(PySetObject *so, PyObject *key, Py_hash_t hash, setentry **hit_out = nullptr)
{
    if (so->used == 0) {
        return 0;
    }
    size_t mask = static_cast<size_t>(so->mask);
    size_t perturb = static_cast<size_t>(hash);
    size_t i = static_cast<size_t>(hash) & mask;
    for (;;) {
        setentry *entry = &so->table[i];
        int probes = (i + 9 <= mask) ? 9 : 0;
        do {
            if (entry->hash == 0 && entry->key == nullptr) {
                return 0;
            }
            if (entry->hash == hash && entry->key != _PySet_Dummy) {
                int eq = paal_pure_key_equal(entry->key, key);
                if (eq == 1) {
                    if (hit_out != nullptr) {
                        *hit_out = entry;
                    }
                    return 1;
                }
                if (eq < 0) {
                    return -1;
                }
            }
            entry++;
        } while (probes--);
        perturb >>= 5;
        i = (i * 5 + 1 + perturb) & mask;
    }
}

// Insert a pure key with known hash into a thread-owned exact PySetObject; returns 1 on success, 0 on uncertain/OOM.
static inline int
paal_set_add_owned_kh(PySetObject *so, PyObject *key, Py_hash_t hash)
{
    size_t mask = static_cast<size_t>(so->mask);
    size_t perturb = static_cast<size_t>(hash);
    size_t i = static_cast<size_t>(hash) & mask;
    setentry *freeslot = nullptr;
    for (;;) {
        setentry *entry = &so->table[i];
        int probes = (i + 9 <= mask) ? 9 : 0;
        do {
            if (entry->hash == 0 && entry->key == nullptr) {
                if (freeslot != nullptr) {
                    freeslot->key = Py_NewRef(key);
                    freeslot->hash = hash;
                    so->used++;
                    return 1;
                }
                if (static_cast<size_t>(so->fill) * 5 < mask * 3) {
                    entry->key = Py_NewRef(key);
                    entry->hash = hash;
                    so->fill++;
                    so->used++;
                    return 1;
                }
                if (PySet_Add(reinterpret_cast<PyObject *>(so), key) < 0) {
                    PyErr_Clear();
                    return 0;
                }
                return 1;
            }
            if (entry->key == _PySet_Dummy) {
                if (freeslot == nullptr) {
                    freeslot = entry;
                }
            }
            else if (entry->hash == hash) {
                int eq = paal_pure_key_equal(entry->key, key);
                if (eq == 1) {
                    return 1;
                }
                if (eq < 0) {
                    return 0;
                }
            }
            entry++;
        } while (probes--);
        perturb >>= 5;
        i = (i * 5 + 1 + perturb) & mask;
    }
}


// Pure C set binary ops (`kind`: 0=or, 1=and, 2=sub, 3=xor, 4=ior, 5=iand, 6=isub, 7=ixor) on thread-owned exact
// sets using O(min(|a|, |b|)) / O(|rhs|) probing with cached hashes (never scans the larger set). Zero Python
// callbacks or __del__ execution. Returns new owned set ref or nullptr to leave.
static PyObject *
paal_set_binop_pure(int kind, PyObject *a, PyObject *b)
{
    if (!PySet_CheckExact(a) || !PySet_CheckExact(b)) {
        return nullptr;
    }
    if (!(_Py_IsOwnedByCurrentThread(a) && !_PyObject_GC_IS_SHARED(a) &&
          _Py_IsOwnedByCurrentThread(b) && !_PyObject_GC_IS_SHARED(b))) {
        return nullptr;
    }
    PySetObject *sa = reinterpret_cast<PySetObject *>(a);
    PySetObject *sb = reinterpret_cast<PySetObject *>(b);

    switch (kind) {
        case 0: {  // a | b: copy larger, insert smaller
            if (sa->used == 0) {
                PyObject *out = PySet_New(b);
                if (out == nullptr) PyErr_Clear();
                return out;
            }
            if (sb->used == 0 || a == b) {
                PyObject *out = PySet_New(a);
                if (out == nullptr) PyErr_Clear();
                return out;
            }
            PySetObject *small_s = sa->mask <= sb->mask ? sa : sb;
            PyObject *big_o = small_s == sa ? b : a;
            Py_ssize_t n = small_s->mask + 1;
            setentry *tbl = small_s->table;
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k != nullptr && k != _PySet_Dummy && !paal_is_pure_key_elem(k, 0)) {
                    return nullptr;
                }
            }
            PyObject *out = PySet_New(big_o);
            if (out == nullptr) {
                PyErr_Clear();
                return nullptr;
            }
            PySetObject *sout = reinterpret_cast<PySetObject *>(out);
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k == nullptr || k == _PySet_Dummy) {
                    continue;
                }
                if (!paal_set_add_owned_kh(sout, k, tbl[i].hash)) {
                    Py_DECREF(out);
                    return nullptr;
                }
            }
            return out;
        }
        case 1: {  // a & b: iterate smaller, probe larger
            PySetObject *small_s = sa->mask <= sb->mask ? sa : sb;
            PySetObject *big_s = small_s == sa ? sb : sa;
            PyObject *out = PySet_New(nullptr);
            if (out == nullptr) {
                PyErr_Clear();
                return nullptr;
            }
            if (small_s->used == 0 || big_s->used == 0) {
                return out;
            }
            PySetObject *sout = reinterpret_cast<PySetObject *>(out);
            Py_ssize_t n = small_s->mask + 1;
            setentry *tbl = small_s->table;
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k == nullptr || k == _PySet_Dummy) {
                    continue;
                }
                if (!paal_is_pure_key_elem(k, 0)) {
                    Py_DECREF(out);
                    return nullptr;
                }
                int found = paal_set_probe_owned_kh(big_s, k, tbl[i].hash);
                if (found < 0) {
                    Py_DECREF(out);
                    return nullptr;
                }
                if (found == 1 && !paal_set_add_owned_kh(sout, k, tbl[i].hash)) {
                    Py_DECREF(out);
                    return nullptr;
                }
            }
            return out;
        }
        case 2: {  // a - b: O(min(|a|, |b|))
            if (sb->used == 0) {
                PyObject *out = PySet_New(a);
                if (out == nullptr) PyErr_Clear();
                return out;
            }
            if (sa->used == 0 || a == b) {
                PyObject *out = PySet_New(nullptr);
                if (out == nullptr) PyErr_Clear();
                return out;
            }
            if (sa->used > sb->used * 4) {
                // Copy a (pure C memcpy), then discard b's elements from out: `a` keeps every element alive so
                // Py_DECREF on elements removed from `out` can never reach refcount 0 or run __del__.
                Py_ssize_t nb = sb->mask + 1;
                setentry *btbl = sb->table;
                for (Py_ssize_t i = 0; i < nb; i++) {
                    PyObject *k = btbl[i].key;
                    if (k != nullptr && k != _PySet_Dummy && !paal_is_pure_key_elem(k, 0)) {
                        return nullptr;
                    }
                }
                PyObject *out = PySet_New(a);
                if (out == nullptr) {
                    PyErr_Clear();
                    return nullptr;
                }
                PySetObject *sout = reinterpret_cast<PySetObject *>(out);
                for (Py_ssize_t i = 0; i < nb; i++) {
                    PyObject *k = btbl[i].key;
                    if (k == nullptr || k == _PySet_Dummy) {
                        continue;
                    }
                    setentry *hit = nullptr;
                    int found = paal_set_probe_owned_kh(sout, k, btbl[i].hash, &hit);
                    if (found < 0) {
                        Py_DECREF(out);
                        return nullptr;
                    }
                    if (found == 1) {
                        PyObject *old_k = hit->key;
                        hit->key = _PySet_Dummy;
                        hit->hash = -1;
                        sout->used--;
                        Py_DECREF(old_k);
                    }
                }
                return out;
            }
            PyObject *out = PySet_New(nullptr);
            if (out == nullptr) {
                PyErr_Clear();
                return nullptr;
            }
            PySetObject *sout = reinterpret_cast<PySetObject *>(out);
            Py_ssize_t n = sa->mask + 1;
            setentry *tbl = sa->table;
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k == nullptr || k == _PySet_Dummy) {
                    continue;
                }
                if (!paal_is_pure_key_elem(k, 0)) {
                    Py_DECREF(out);
                    return nullptr;
                }
                int found = paal_set_probe_owned_kh(sb, k, tbl[i].hash);
                if (found < 0) {
                    Py_DECREF(out);
                    return nullptr;
                }
                if (found == 0 && !paal_set_add_owned_kh(sout, k, tbl[i].hash)) {
                    Py_DECREF(out);
                    return nullptr;
                }
            }
            return out;
        }
        case 4: {  // a |= b: iterate b only, insert into a (O(|b|))
            if (sb->used == 0 || a == b) {
                return Py_NewRef(a);
            }
            Py_ssize_t n = sb->mask + 1;
            setentry *tbl = sb->table;
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k != nullptr && k != _PySet_Dummy && !paal_is_pure_key_elem(k, 0)) {
                    return nullptr;
                }
            }
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k == nullptr || k == _PySet_Dummy) {
                    continue;
                }
                if (!paal_set_add_owned_kh(sa, k, tbl[i].hash)) {
                    return nullptr;
                }
            }
            return Py_NewRef(a);
        }
        case 5: {  // a &= b: iterate a only, probe b (O(|a|))
            if (sa->used == 0 || a == b) {
                return Py_NewRef(a);
            }
            Py_ssize_t n = sa->mask + 1;
            setentry *tbl = sa->table;
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k == nullptr || k == _PySet_Dummy) {
                    continue;
                }
                if (!paal_is_nofin_pure(k) || paal_set_probe_owned_kh(sb, k, tbl[i].hash) < 0) {
                    return nullptr;
                }
            }
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k == nullptr || k == _PySet_Dummy) {
                    continue;
                }
                if (paal_set_probe_owned_kh(sb, k, tbl[i].hash) == 0) {
                    tbl[i].key = _PySet_Dummy;
                    tbl[i].hash = -1;
                    sa->used--;
                    Py_DECREF(k);
                }
            }
            return Py_NewRef(a);
        }
        case 6: {  // a -= b: iterate b only, probe a (O(|b|))
            if (sa->used == 0 || sb->used == 0) {
                return Py_NewRef(a);
            }
            if (a == b) {
                if (!paal_set_all_nofin_pure(sa)) {
                    return nullptr;
                }
                PySet_Clear(a);
                return Py_NewRef(a);
            }
            Py_ssize_t n = sb->mask + 1;
            setentry *tbl = sb->table;
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k == nullptr || k == _PySet_Dummy) {
                    continue;
                }
                if (!paal_is_pure_key_elem(k, 0)) {
                    return nullptr;
                }
                setentry *hit = nullptr;
                int found = paal_set_probe_owned_kh(sa, k, tbl[i].hash, &hit);
                if (found < 0 || (found == 1 && !paal_is_nofin_pure(hit->key))) {
                    return nullptr;
                }
            }
            for (Py_ssize_t i = 0; i < n; i++) {
                PyObject *k = tbl[i].key;
                if (k == nullptr || k == _PySet_Dummy) {
                    continue;
                }
                setentry *hit = nullptr;
                if (paal_set_probe_owned_kh(sa, k, tbl[i].hash, &hit) == 1) {
                    PyObject *old_k = hit->key;
                    hit->key = _PySet_Dummy;
                    hit->hash = -1;
                    sa->used--;
                    Py_DECREF(old_k);
                }
            }
            return Py_NewRef(a);
        }
        case 3:
        case 7: {  // xor / ixor
            if (!paal_set_all_nofin_pure(sa) || !paal_set_all_nofin_pure(sb)) {
                return nullptr;
            }
            PyNumberMethods *nb = PySet_Type.tp_as_number;
            PyObject *out = (kind == 3 ? nb->nb_xor : nb->nb_inplace_xor)(a, b);
            if (out == nullptr) {
                PyErr_Clear();
            }
            return out;
        }
        default:
            return nullptr;
    }
}


// Pure C set/frozenset.isdisjoint(other) on exact sets/frozensets in O(min(|a|, |b|)) using cached hashes.
// Returns 1 if disjoint, 0 if overlapping, -1 if non-set/shared/uncertain (caller leaves to interpreter).
static int
paal_set_isdisjoint_pure(PyObject *a, PyObject *b)
{
    bool a_set = PySet_CheckExact(a);
    bool b_set = PySet_CheckExact(b);
    if ((!a_set && !PyFrozenSet_CheckExact(a)) || (!b_set && !PyFrozenSet_CheckExact(b))) {
        return -1;
    }
    if (a_set && !(_Py_IsOwnedByCurrentThread(a) && !_PyObject_GC_IS_SHARED(a))) {
        return -1;
    }
    if (b_set && !(_Py_IsOwnedByCurrentThread(b) && !_PyObject_GC_IS_SHARED(b))) {
        return -1;
    }
    PySetObject *sa = reinterpret_cast<PySetObject *>(a);
    PySetObject *sb = reinterpret_cast<PySetObject *>(b);
    if (sa->used == 0 || sb->used == 0) {
        return 1;
    }
    if (a == b) {
        return 0;
    }
    PySetObject *small_s = sa->mask <= sb->mask ? sa : sb;
    PySetObject *big_s = small_s == sa ? sb : sa;
    Py_ssize_t n = small_s->mask + 1;
    setentry *tbl = small_s->table;
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *k = tbl[i].key;
        if (k == nullptr || k == _PySet_Dummy) {
            continue;
        }
        if (!paal_is_pure_key_elem(k, 0)) {
            return -1;
        }
        int found = paal_set_probe_owned_kh(big_s, k, tbl[i].hash);
        if (found < 0) {
            return -1;
        }
        if (found == 1) {
            return 0;
        }
    }
    return 1;
}


// Pure C list * n (exact list, signed int64_t n). Fast-paths 1-element lists (e.g. [0] * n, [None] * n) with
// zero refcount traffic for immortal elements. Returns owned list or nullptr on OOM/contention to leave.
static PyObject *
paal_list_repeat(PyObject *lst, Py_ssize_t n)
{
    if (!PyList_CheckExact(lst)) {
        return nullptr;
    }
    if (n <= 0) {
        PyObject *out = PyList_New(0);
        if (out == nullptr) {
            PyErr_Clear();
        }
        return out;
    }
    bool owned = _Py_IsOwnedByCurrentThread(lst) && !_PyObject_GC_IS_SHARED(lst);
    if (!owned && !PyMutex_LockFast(&lst->ob_mutex)) {
        return nullptr;
    }
    Py_ssize_t sz = PyList_GET_SIZE(lst);
    if (sz == 1) {
        PyObject *elem = Py_NewRef(PyList_GET_ITEM(lst, 0));
        if (!owned) {
            PyMutex_Unlock(&lst->ob_mutex);
        }
        PyObject *out = PyList_New(n);
        if (out == nullptr) {
            Py_DECREF(elem);
            PyErr_Clear();
            return nullptr;
        }
        PyObject **items = _PyList_ITEMS(out);
        if (_Py_IsImmortal(elem)) {
            for (Py_ssize_t i = 0; i < n; i++) {
                items[i] = elem;
            }
        }
        else {
            items[0] = elem;
            for (Py_ssize_t i = 1; i < n; i++) {
                items[i] = Py_NewRef(elem);
            }
        }
        return out;
    }
    if (!owned) {
        PyMutex_Unlock(&lst->ob_mutex);
    }
    PyObject *out = PyList_Type.tp_as_sequence->sq_repeat(lst, n);
    if (out == nullptr) {
        PyErr_Clear();
    }
    return out;
}

// Polymorphic pure C containment for exact str, dict, set, frozenset (no Python callbacks, no type guard needed).
// Returns 1 if present, 0 if definitely absent, -1 if unsupported or uncertain (leave to interpreter).
static int
paal_contains_pure(PyObject *haystack, PyObject *needle)
{
    if (PyUnicode_CheckExact(haystack)) {
        return PyUnicode_CheckExact(needle) ? paal_contains_str_fast(haystack, needle) : -1;
    }
    if (PyDict_CheckExact(haystack)) {
        return paal_dict_probe_pure(haystack, needle, nullptr);
    }
    if (PySet_CheckExact(haystack) || PyFrozenSet_CheckExact(haystack)) {
        return paal_set_probe_pure(haystack, needle);
    }
    if (PyTuple_CheckExact(haystack)) {
        Py_ssize_t n = PyTuple_GET_SIZE(haystack);
        for (Py_ssize_t i = 0; i < n; i++) {
            int eq = paal_pure_key_equal(PyTuple_GET_ITEM(haystack, i), needle);
            if (eq != 0) {
                return eq;
            }
        }
        return 0;
    }
    return -1;
}


// STORE_SUBSCR_LIST_INT (bytecodes.c, free-threaded; docs/45): list[index] = value under the list's own lock, taken
// without blocking, the old item released after unlocking. 0 - the lock contended, or the index past the end, or
// negative (the generated code hands over a raw machine int, docs/58: one unsigned compare refuses both) - leaves
// the store to the generic path. The value is borrowed: the list takes its own reference.
static int
paal_store_subscr_list_int(PyObject *list, Py_ssize_t index, PyObject *value)
{
    if (!PyMutex_LockFast(&list->ob_mutex)) {  // LOCK_OBJECT
        return 0;
    }
    if (static_cast<size_t>(index) >= static_cast<size_t>(PyList_GET_SIZE(list))) {
        PyMutex_Unlock(&list->ob_mutex);
        return 0;
    }
    PyObject *old_value = PyList_GET_ITEM(list, index);
    FT_ATOMIC_STORE_PTR_RELEASE(_PyList_ITEMS(list)[index], Py_NewRef(value));
    PyMutex_Unlock(&list->ob_mutex);
    Py_DECREF(old_value);
    return 1;
}


// HIR's STORE_SUBSCR_LIST_INT: like paal_store_subscr_list_int, but accepts negative indices, steals an owned
// stackref (or refs a borrowed one) via PyStackRef_AsPyObjectSteal, and returns the replaced element (always
// non-NULL on success) so the caller releases it outside the lock (zero frame sync on fast path, safe in spliced
// bodies). Returns nullptr on contended lock or out-of-range index without consuming value_bits.
static PyObject *
paal_store_subscr_list_int_keep(PyObject *list, Py_ssize_t index, uintptr_t value_bits)
{
    if (!PyMutex_LockFast(&list->ob_mutex)) {
        return nullptr;
    }
    Py_ssize_t size = PyList_GET_SIZE(list);
    if (index < 0) {
        index += size;
    }
    if (static_cast<size_t>(index) >= static_cast<size_t>(size)) {
        PyMutex_Unlock(&list->ob_mutex);
        return nullptr;
    }
    PyObject *old_value = PyList_GET_ITEM(list, index);
    FT_ATOMIC_STORE_PTR_RELEASE(
        _PyList_ITEMS(list)[index], PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits}));
    PyMutex_Unlock(&list->ob_mutex);
    return old_value;
}


// Helper for paal_store_subscr_dict_pure_keep: probe combined dict `mp` for pure `key` (already hashed).
// Returns:
//   1: updated existing entry or inserted inline (value_bits consumed, *old_out set);
//   2: confirmed definite miss needing alloc/resize/conversion (dict and value_bits untouched);
//   0: uncertain collision or unsupported table kind (leave to interpreter, untouched).
static inline int
paal_dict_store_probe_combined(
    PyDictObject *mp,
    PyDictKeysObject *keys,
    PyObject *key,
    Py_hash_t hash,
    bool is_str,
    uintptr_t value_bits,
    bool shared_locked,
    _PyStackRef *old_out)
{
    if (mp->ma_used == 0) {
        return 2;
    }
    if (keys->dk_refcnt != 1) {
        return 0;
    }
    DictKeysKind kind = static_cast<DictKeysKind>(keys->dk_kind);
    if (kind == DICT_KEYS_UNICODE) {
        if (!is_str) {
            return 2;  // definite miss: all existing keys are exact str
        }
        size_t mask = (static_cast<size_t>(1) << keys->dk_log2_size) - 1;
        size_t perturb = static_cast<size_t>(hash);
        size_t i = perturb & mask;
        size_t first_dummy = SIZE_MAX;
        PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
        for (;;) {
            Py_ssize_t ix = paal_dictkeys_get_index_raw(keys, i);
            if (ix >= 0) {
                PyObject *ek = entries[ix].me_key;
                if (ek == key || (ek != nullptr &&
                        reinterpret_cast<PyASCIIObject *>(ek)->hash == hash && _PyUnicode_Equal(ek, key))) {
                    PyObject *old_val = entries[ix].me_value;
                    PyObject *new_val = PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits});
                    if (shared_locked) {
                        FT_ATOMIC_STORE_PTR_RELEASE(entries[ix].me_value, new_val);
                        if (old_val == nullptr) {
                            FT_ATOMIC_STORE_SSIZE_RELAXED(mp->ma_used, mp->ma_used + 1);
                        }
                        _Py_atomic_store_uint32_relaxed(&keys->dk_version, 0);
                    }
                    else {
                        entries[ix].me_value = new_val;
                        if (old_val == nullptr) {
                            mp->ma_used++;
                        }
                        keys->dk_version = 0;
                    }
                    *old_out = old_val != nullptr ? PyStackRef_FromPyObjectSteal(old_val) : PyStackRef_NULL;
                    return 1;
                }
            }
            else if (ix == DKIX_EMPTY) {
                if (!shared_locked && keys->dk_usable > 0) {
                    size_t slot = first_dummy != SIZE_MAX ? first_dummy : i;
                    Py_ssize_t n = keys->dk_nentries;
                    entries[n].me_key = Py_NewRef(key);
                    entries[n].me_value = PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits});
                    paal_dictkeys_set_index_raw(keys, slot, n);
                    keys->dk_nentries = n + 1;
                    keys->dk_usable--;
                    keys->dk_version = 0;
                    mp->ma_used++;
                    *old_out = PyStackRef_NULL;
                    return 1;
                }
                return 2;
            }
            else if (ix == DKIX_DUMMY && first_dummy == SIZE_MAX) {
                first_dummy = i;
            }
            perturb >>= 5;
            i = mask & (i * 5 + perturb + 1);
        }
    }
    if (kind == DICT_KEYS_GENERAL) {
        size_t mask = (static_cast<size_t>(1) << keys->dk_log2_size) - 1;
        size_t perturb = static_cast<size_t>(hash);
        size_t i = perturb & mask;
        size_t first_dummy = SIZE_MAX;
        PyDictKeyEntry *entries = DK_ENTRIES(keys);
        for (;;) {
            Py_ssize_t ix = paal_dictkeys_get_index_raw(keys, i);
            if (ix >= 0) {
                PyDictKeyEntry *ep = &entries[ix];
                bool match = (ep->me_key == key);
                if (!match && ep->me_hash == hash && ep->me_key != nullptr) {
                    int eq = paal_pure_key_equal(ep->me_key, key);
                    if (eq < 0) {
                        return 0;
                    }
                    match = (eq == 1);
                }
                if (match) {
                    PyObject *old_val = ep->me_value;
                    PyObject *new_val = PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits});
                    if (shared_locked) {
                        FT_ATOMIC_STORE_PTR_RELEASE(ep->me_value, new_val);
                        if (old_val == nullptr) {
                            FT_ATOMIC_STORE_SSIZE_RELAXED(mp->ma_used, mp->ma_used + 1);
                        }
                        _Py_atomic_store_uint32_relaxed(&keys->dk_version, 0);
                    }
                    else {
                        ep->me_value = new_val;
                        if (old_val == nullptr) {
                            mp->ma_used++;
                        }
                        keys->dk_version = 0;
                    }
                    *old_out = old_val != nullptr ? PyStackRef_FromPyObjectSteal(old_val) : PyStackRef_NULL;
                    return 1;
                }
            }
            else if (ix == DKIX_EMPTY) {
                if (!shared_locked && keys->dk_usable > 0) {
                    size_t slot = first_dummy != SIZE_MAX ? first_dummy : i;
                    Py_ssize_t n = keys->dk_nentries;
                    entries[n].me_hash = hash;
                    entries[n].me_key = Py_NewRef(key);
                    entries[n].me_value = PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits});
                    paal_dictkeys_set_index_raw(keys, slot, n);
                    keys->dk_nentries = n + 1;
                    keys->dk_usable--;
                    keys->dk_version = 0;
                    mp->ma_used++;
                    *old_out = PyStackRef_NULL;
                    return 1;
                }
                return 2;
            }
            else if (ix == DKIX_DUMMY && first_dummy == SIZE_MAX) {
                first_dummy = i;
            }
            perturb >>= 5;
            i = mask & (i * 5 + perturb + 1);
        }
    }
    return 0;
}


// HIR's STORE_SUBSCR for an exact `dict` with a pure built-in key. Runs zero Python callbacks and never invokes
// `__del__` inside the helper: returns 1 on success (consuming `value_bits` and writing the overwritten value or
// PyStackRef_NULL to `*old_out`), or 0 on any watched/split/non-pure/uncertain/contended/OOM case without touching
// the dict or `value_bits`.
static int
paal_store_subscr_dict_pure_keep(PyObject *dict, PyObject *key, uintptr_t value_bits, _PyStackRef *old_out)
{
    Py_hash_t hash;
    bool is_str = false;
    if (!paal_pure_key_hash(key, &hash, &is_str)) {
        return 0;
    }
    PyDictObject *mp = reinterpret_cast<PyDictObject *>(dict);
    if (_Py_IsOwnedByCurrentThread(dict) && !_PyObject_GC_IS_SHARED(dict)) {
        if ((FT_ATOMIC_LOAD_UINT64_ACQUIRE(mp->_ma_watcher_tag) & DICT_WATCHER_MASK) != 0 ||
                mp->ma_values != nullptr) {
            return 0;
        }
        int rc = paal_dict_store_probe_combined(
            mp, mp->ma_keys, key, hash, is_str, value_bits, /*shared_locked=*/false, old_out);
        if (rc == 1) {
            return 1;
        }
        if (rc == 2) {
            PyObject *val_obj = PyStackRef_AsPyObjectBorrow(_PyStackRef{.bits = value_bits});
            if (_PyDict_SetItem_KnownHash(dict, key, val_obj, hash) < 0) {
                PyErr_Clear();
                return 0;
            }
            // Dict just took a strong ref to val_obj, so closing value_bits cannot drop refcnt to 0.
            PyStackRef_CLOSE(_PyStackRef{.bits = value_bits});
            *old_out = PyStackRef_NULL;
            return 1;
        }
        return 0;
    }
    if (!PyMutex_LockFast(&dict->ob_mutex)) {
        return 0;
    }
    if ((FT_ATOMIC_LOAD_UINT64_ACQUIRE(mp->_ma_watcher_tag) & DICT_WATCHER_MASK) != 0 ||
            mp->ma_values != nullptr) {
        PyMutex_Unlock(&dict->ob_mutex);
        return 0;
    }
    int rc = paal_dict_store_probe_combined(
        mp, mp->ma_keys, key, hash, is_str, value_bits, /*shared_locked=*/true, old_out);
    if (rc == 1) {
        PyMutex_Unlock(&dict->ob_mutex);
        return 1;
    }
    if (rc == 2) {
        PyObject *val_obj = PyStackRef_AsPyObjectBorrow(_PyStackRef{.bits = value_bits});
        int set_rc = _PyDict_SetItem_KnownHash_LockHeld(mp, key, val_obj, hash);
        PyMutex_Unlock(&dict->ob_mutex);
        if (set_rc < 0) {
            PyErr_Clear();
            return 0;
        }
        PyStackRef_CLOSE(_PyStackRef{.bits = value_bits});
        *old_out = PyStackRef_NULL;
        return 1;
    }
    PyMutex_Unlock(&dict->ob_mutex);
    return 0;
}


// Cold fallback for LoadField when an inline-managed heap instance has materialized its `__dict__` (`valid == 0`).
// Runs zero Python (caller already guarded exact type, `tp_getattro == PyObject_GenericGetAttr`, and no data
// descriptor). Returns:
//   - owned `PyObject *` (> 1) on hit (or `Py_NewRef(fallback)` on definite miss when `fallback != nullptr`),
//   - `reinterpret_cast<PyObject *>(1)` on definite miss when `fallback == nullptr` (landing / cold_attr / deopt),
//   - `nullptr` on uncertain / contended / missing-dict case (caller leaves to interpreter).
static PyObject *
paal_load_managed_dict(PyObject *owner, PyObject *name, PyObject *fallback)
{
    PyObject *dict_obj = nullptr;
    bool owned = _Py_IsOwnedByCurrentThread(owner);
    if (owned) {
        dict_obj = reinterpret_cast<PyObject *>(_PyObject_GetManagedDict(owner));
    }
    else {
        if (!PyMutex_LockFast(&owner->ob_mutex)) {
            return nullptr;
        }
        dict_obj = Py_XNewRef(reinterpret_cast<PyObject *>(_PyObject_GetManagedDict(owner)));
        PyMutex_Unlock(&owner->ob_mutex);
    }
    if (dict_obj == nullptr || !PyDict_CheckExact(dict_obj)) {
        if (!owned) {
            Py_XDECREF(dict_obj);
        }
        return nullptr;
    }
    PyObject *val = nullptr;
    int rc = paal_dict_probe_pure(dict_obj, name, &val);
    if (!owned) {
        Py_DECREF(dict_obj);
    }
    if (rc == 1) {
        return val;
    }
    if (rc == 0) {
        return fallback != nullptr ? Py_NewRef(fallback) : reinterpret_cast<PyObject *>(1);
    }
    return nullptr;
}


// Cold fallback for GuardUnshadowed when an inline-managed heap instance has materialized its `__dict__`
// (`valid == 0`): returns 1 iff `name` is definitely absent from the instance's managed dict, else 0 (deopt).
static int
paal_managed_dict_lacks(PyObject *owner, PyObject *name)
{
    PyObject *dict_obj = nullptr;
    bool owned = _Py_IsOwnedByCurrentThread(owner);
    if (owned) {
        dict_obj = reinterpret_cast<PyObject *>(_PyObject_GetManagedDict(owner));
    }
    else {
        if (!PyMutex_LockFast(&owner->ob_mutex)) {
            return 0;
        }
        dict_obj = Py_XNewRef(reinterpret_cast<PyObject *>(_PyObject_GetManagedDict(owner)));
        PyMutex_Unlock(&owner->ob_mutex);
    }
    if (dict_obj == nullptr || !PyDict_CheckExact(dict_obj)) {
        if (!owned) {
            Py_XDECREF(dict_obj);
        }
        return 0;
    }
    int rc = paal_dict_probe_pure(dict_obj, name, nullptr);
    if (!owned) {
        Py_DECREF(dict_obj);
    }
    return rc == 0 ? 1 : 0;
}


// HIR STORE_ATTR into an inline-managed heap instance, with a pure-C combined-dict fallback when `valid == 0`
// (objects with >32 attributes whose inline values overflowed to a materialized `__dict__`).
static int
paal_store_attr_values_named(
    PyObject *owner, uintptr_t value_bits, uint32_t version, Py_ssize_t offset, PyObject *name)
{
    if (!PyMutex_LockFast(&owner->ob_mutex)) {
        return 0;
    }
    if (FT_ATOMIC_LOAD_UINT_RELAXED(Py_TYPE(owner)->tp_version_tag) != version) {
        PyMutex_Unlock(&owner->ob_mutex);
        return 0;
    }
    PyDictObject *mdict = _PyObject_GetManagedDict(owner);
    if (mdict == nullptr && FT_ATOMIC_LOAD_UINT8(_PyObject_InlineValues(owner)->valid)) {
        PyObject **value_ptr = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + offset);
        PyObject *old_value = *value_ptr;
        FT_ATOMIC_STORE_PTR_RELEASE(*value_ptr, PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits}));
        if (old_value == nullptr) {
            PyDictValues *values = _PyObject_InlineValues(owner);
            _PyDictValues_AddToInsertionOrder(values, value_ptr - values->values);
        }
        PyMutex_Unlock(&owner->ob_mutex);
        Py_XDECREF(old_value);
        return 1;
    }
    if (name != nullptr && mdict != nullptr && PyDict_CheckExact(reinterpret_cast<PyObject *>(mdict)) &&
            _Py_IsOwnedByCurrentThread(owner) && !FT_ATOMIC_LOAD_UINT8(_PyObject_InlineValues(owner)->valid)) {
        PyObject *dict_obj = Py_NewRef(reinterpret_cast<PyObject *>(mdict));
        PyMutex_Unlock(&owner->ob_mutex);
        _PyStackRef old_sr = PyStackRef_NULL;
        int rc = paal_store_subscr_dict_pure_keep(dict_obj, name, value_bits, &old_sr);
        Py_DECREF(dict_obj);
        if (rc) {
            PyStackRef_XCLOSE(old_sr);
            return 1;
        }
        return 0;
    }
    PyMutex_Unlock(&owner->ob_mutex);
    return 0;
}


static int
paal_store_attr_values_keep_named(
    PyObject *owner, uintptr_t value_bits, uint32_t version, Py_ssize_t offset, PyObject *name, _PyStackRef *old)
{
    if (!PyMutex_LockFast(&owner->ob_mutex)) {
        return 0;
    }
    if (FT_ATOMIC_LOAD_UINT_RELAXED(Py_TYPE(owner)->tp_version_tag) != version) {
        PyMutex_Unlock(&owner->ob_mutex);
        return 0;
    }
    PyDictObject *mdict = _PyObject_GetManagedDict(owner);
    if (mdict == nullptr && FT_ATOMIC_LOAD_UINT8(_PyObject_InlineValues(owner)->valid)) {
        PyObject **value_ptr = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + offset);
        PyObject *old_value = *value_ptr;
        FT_ATOMIC_STORE_PTR_RELEASE(*value_ptr, PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits}));
        if (old_value == nullptr) {
            PyDictValues *values = _PyObject_InlineValues(owner);
            _PyDictValues_AddToInsertionOrder(values, value_ptr - values->values);
        }
        PyMutex_Unlock(&owner->ob_mutex);
        *old = old_value != nullptr ? PyStackRef_FromPyObjectSteal(old_value) : PyStackRef_NULL;
        return 1;
    }
    if (name != nullptr && mdict != nullptr && PyDict_CheckExact(reinterpret_cast<PyObject *>(mdict)) &&
            _Py_IsOwnedByCurrentThread(owner) && !FT_ATOMIC_LOAD_UINT8(_PyObject_InlineValues(owner)->valid)) {
        PyObject *dict_obj = Py_NewRef(reinterpret_cast<PyObject *>(mdict));
        PyMutex_Unlock(&owner->ob_mutex);
        int rc = paal_store_subscr_dict_pure_keep(dict_obj, name, value_bits, old);
        Py_DECREF(dict_obj);
        return rc;
    }
    PyMutex_Unlock(&owner->ob_mutex);
    return 0;
}


static int
paal_store_attr_slot(PyObject *owner, uintptr_t value_bits, uint32_t version, Py_ssize_t offset)
{
    if (FT_ATOMIC_LOAD_UINT_RELAXED(Py_TYPE(owner)->tp_version_tag) != version ||  // _GUARD_TYPE_VERSION
            !PyMutex_LockFast(&owner->ob_mutex)) {
        return 0;
    }
    PyObject **addr = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + offset);
    PyObject *old_value = *addr;
    FT_ATOMIC_STORE_PTR_RELEASE(*addr, PyStackRef_AsPyObjectSteal(_PyStackRef{.bits = value_bits}));
    PyMutex_Unlock(&owner->ob_mutex);
    Py_XDECREF(old_value);
    return 1;
}


// The C-function shapes CPython calls without vectorcall (docs/43): CALL_BUILTIN_O / _FAST / _FAST_WITH_KEYWORDS on a
// builtin function, CALL_METHOD_DESCRIPTOR_O / _NOARGS / _FAST / _FAST_WITH_KEYWORDS on a method descriptor whose self
// is exactly its type - guard for guard, flags compared exactly, the machine-stack soft limit checked as CPython does
// for every non-vectorcall C call. The arguments are borrowed straight off the stack (no conversion helper, no heap
// array). Returns the result (NULL with an exception set) or PAAL_NOT_HANDLED for the general path.
static PyObject *const PAAL_NOT_HANDLED = reinterpret_cast<PyObject *>(1);
static const int PAAL_FAST_ARGS = 8;

// `object.__setattr__` - the wrapper descriptor object's dict holds for the life of the process - and CPython's
// slot_tp_setattro, the setattro of every class defining a Python-level __setattr__ (static in typeobject.c: read off a
// probe class). Set once, when the helper table is first fetched - before any generated code runs; until then the
// fast path below simply never matches.
static PyObject *paal_object_setattr = nullptr;
static setattrofunc paal_slot_tp_setattro = nullptr;
static PyObject *paal_tuple_new_builtin = nullptr;  // tuple.__new__ (tuple's dict holds it for good)
static PyObject *paal_str_tuple_new = nullptr;      // "_tuple_new", interned (immortal)

static int
paal_setattr_probe_init()
{
    if (_Py_atomic_load_ptr_acquire(&paal_object_setattr) != nullptr) {
        return 0;
    }
    PyObject *probe = PyObject_CallFunction(
        reinterpret_cast<PyObject *>(&PyType_Type), "s(O){sO}", "_paal_setattr_probe", &PyBaseObject_Type,
        "__setattr__", Py_None);
    if (probe == nullptr) {
        return -1;
    }
    paal_slot_tp_setattro = reinterpret_cast<PyTypeObject *>(probe)->tp_setattro;
    Py_DECREF(probe);
    PyObject *tuple_new = _PyType_Lookup(&PyTuple_Type, &_Py_ID(__new__));  // borrowed; tuple's dict keeps it
    PyObject *name = PyUnicode_InternFromString("_tuple_new");
    if (name == nullptr) {
        return -1;
    }
    _PyUnicode_InternImmortal(PyInterpreterState_Get(), &name);
    paal_str_tuple_new = name;
    paal_tuple_new_builtin = tuple_new;
    PyObject *cname = PyUnicode_InternFromString("__class__");
    if (cname == nullptr) {
        return -1;
    }
    _PyUnicode_InternImmortal(PyInterpreterState_Get(), &cname);
    PyObject *cdescr = _PyType_LookupRef(&PyBaseObject_Type, cname);
    if (cdescr != nullptr) {
        PyObject *expected = nullptr;
        if (!_Py_atomic_compare_exchange_ptr(&paal_name_class, &expected, cname)) {
            Py_DECREF(cname);
        }
        expected = nullptr;
        if (!_Py_atomic_compare_exchange_ptr(&paal_object_class_descr, &expected, cdescr)) {
            Py_DECREF(cdescr);
        }
    }
    else {
        Py_DECREF(cname);
        PyErr_Clear();
    }
    PyObject *descr = _PyType_Lookup(&PyBaseObject_Type, &_Py_ID(__setattr__));  // borrowed; object's dict keeps it
    if (descr == nullptr || !Py_IS_TYPE(descr, &PyWrapperDescr_Type)) {
        return 0;  // (never: leave the fast path off)
    }
    _Py_atomic_store_ptr_release(&paal_object_setattr, descr);
    return 0;
}

// wrap_setattr's hackcheck (typeobject.c) for object.__setattr__, in the case it passes plainly: every type on the
// instance's tp_base chain sets attributes generically or through a Python-level __setattr__ - a frozen dataclass, any
// ordinary class. Anything else (a C type overriding tp_setattro on the way) is left to the general path, which raises.
static bool
paal_generic_setattr_ok(PyTypeObject *tp)
{
    for (PyTypeObject *b = tp; b != nullptr; b = b->tp_base) {
        if (b->tp_setattro != PyObject_GenericSetAttr && b->tp_setattro != paal_slot_tp_setattro) {
            return false;
        }
    }
    return true;
}

bool
paal_object_setattr_plain(PyTypeObject *tp)
{
    return paal_slot_tp_setattro != nullptr && paal_generic_setattr_ok(tp);
}


static PyObject *
paal_call_c(PyThreadState *tstate, PyObject *callable, _PyStackRef *args, int total_args)
{
    PyTypeObject *tp = Py_TYPE(callable);
    if (callable == _Py_atomic_load_ptr_relaxed(&paal_object_setattr) && total_args == 3) {
        // object.__setattr__(self, name, value) - how a frozen dataclass's __init__ stores each field (docs/45): the
        // slot wrapper's own steps (wrapperdescr_call, wrap_setattr) without its argument tuple
        PyObject *self = PyStackRef_AsPyObjectBorrow(args[0]);
        if (paal_generic_setattr_ok(Py_TYPE(self)) && !_Py_ReachedRecursionLimit(tstate)) {
            if (PyObject_GenericSetAttr(
                    self, PyStackRef_AsPyObjectBorrow(args[1]), PyStackRef_AsPyObjectBorrow(args[2])) < 0) {
                return nullptr;
            }
            return Py_NewRef(Py_None);
        }
        return PAAL_NOT_HANDLED;
    }
    if (callable == tstate->interp->callable_cache.list_append && total_args == 2) {
        // CALL_LIST_APPEND (docs/45): the append itself under the list's lock, taken without blocking; contended, the
        // method descriptor's own path below (its critical section waits)
        PyObject *self = PyStackRef_AsPyObjectBorrow(args[0]);
        if (PyList_Check(self) && PyMutex_LockFast(&self->ob_mutex)) {
            int err = _PyList_AppendTakeRef(
                reinterpret_cast<PyListObject *>(self), Py_NewRef(PyStackRef_AsPyObjectBorrow(args[1])));
            PyMutex_Unlock(&self->ob_mutex);
            return err ? nullptr : Py_NewRef(Py_None);  // (a failed resize released the new reference)
        }
    }
    if (tp == &PyCFunction_Type) {
        // CALL_ISINSTANCE / CALL_LEN: the builtins themselves, known by the interpreter's own callable cache - their C
        // operation called directly, without the builtin's argument parsing or result boxing
        PyInterpreterState *interp = tstate->interp;
        if (callable == interp->callable_cache.isinstance && total_args == 2) {
            int r = PyObject_IsInstance(PyStackRef_AsPyObjectBorrow(args[0]), PyStackRef_AsPyObjectBorrow(args[1]));
            if (r < 0) {
                return nullptr;
            }
            return Py_NewRef(r ? Py_True : Py_False);
        }
        if (callable == interp->callable_cache.len && total_args == 1) {
            Py_ssize_t n = PyObject_Length(PyStackRef_AsPyObjectBorrow(args[0]));
            if (n < 0) {
                return nullptr;
            }
            return PyLong_FromSsize_t(n);
        }
        int flags = PyCFunction_GET_FLAGS(callable);
        PyObject *cself = PyCFunction_GET_SELF(callable);
        PyCFunction cfunc = PyCFunction_GET_FUNCTION(callable);
        if (flags == METH_O && total_args == 1) {
            if (_Py_ReachedRecursionLimit(tstate)) {
                return PAAL_NOT_HANDLED;
            }
            return cfunc(cself, PyStackRef_AsPyObjectBorrow(args[0]));
        }
        if ((flags == METH_FASTCALL || flags == (METH_FASTCALL | METH_KEYWORDS)) && total_args <= PAAL_FAST_ARGS) {
            PyObject *argv[PAAL_FAST_ARGS + 1];
            for (int i = 0; i < total_args; i++) {
                argv[i] = PyStackRef_AsPyObjectBorrow(args[i]);
            }
            if (flags == METH_FASTCALL) {
                return _PyCFunctionFast_CAST(cfunc)(cself, argv, total_args);
            }
            return _PyCFunctionFastWithKeywords_CAST(cfunc)(cself, argv, total_args, nullptr);
        }
        return PAAL_NOT_HANDLED;
    }
    if (PyType_Check(callable) && (reinterpret_cast<PyTypeObject *>(callable)->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) &&
            reinterpret_cast<PyTypeObject *>(callable)->tp_vectorcall != nullptr && total_args <= PAAL_FAST_ARGS) {
        // CALL_BUILTIN_CLASS: a builtin type's own vectorcall (int(x), str(x), list(it), ...)
        PyObject *argv[PAAL_FAST_ARGS + 1];
        for (int i = 0; i < total_args; i++) {
            argv[i] = PyStackRef_AsPyObjectBorrow(args[i]);
        }
        return reinterpret_cast<PyTypeObject *>(callable)->tp_vectorcall(
            callable, argv, static_cast<size_t>(total_args), nullptr);
    }
    if (tp == &PyMethodDescr_Type && total_args >= 1) {
        PyMethodDescrObject *descr = reinterpret_cast<PyMethodDescrObject *>(callable);
        PyMethodDef *meth = descr->d_method;
        PyObject *self = PyStackRef_AsPyObjectBorrow(args[0]);
        if (!Py_IS_TYPE(self, descr->d_common.d_type)) {
            return PAAL_NOT_HANDLED;  // a subclass instance, or a wrong type (the general path raises TypeError)
        }
        int flags = meth->ml_flags;
        if (flags == METH_O && total_args == 2) {
            if (_Py_ReachedRecursionLimit(tstate)) {
                return PAAL_NOT_HANDLED;
            }
            return meth->ml_meth(self, PyStackRef_AsPyObjectBorrow(args[1]));
        }
        if (flags == METH_NOARGS && total_args == 1) {
            if (_Py_ReachedRecursionLimit(tstate)) {
                return PAAL_NOT_HANDLED;
            }
            return meth->ml_meth(self, nullptr);
        }
        if ((flags == METH_FASTCALL || flags == (METH_FASTCALL | METH_KEYWORDS)) && total_args <= PAAL_FAST_ARGS + 1) {
            PyObject *argv[PAAL_FAST_ARGS + 1];
            for (int i = 1; i < total_args; i++) {
                argv[i - 1] = PyStackRef_AsPyObjectBorrow(args[i]);
            }
            if (flags == METH_FASTCALL) {
                return _PyCFunctionFast_CAST(meth->ml_meth)(self, argv, total_args - 1);
            }
            return _PyCFunctionFastWithKeywords_CAST(meth->ml_meth)(self, argv, total_args - 1, nullptr);
        }
    }
    return PAAL_NOT_HANDLED;
}


// (PAAL_MAX_BOUND and paal_bind_args are declared in helpers.hh so rt.cc shares them.)


// Instantiating a plain class (docs/43): CPython's CALL_ALLOC_AND_ENTER_INIT, without its per-site cache. The class
// must be what specialize.c's get_init_for_simple_managed_python_class accepts - metaclass exactly `type`, object's
// tp_new, the generic allocator, a heap type - and not abstract (object_new's own check, which allocating directly
// would skip); its __init__ (found through the type cache, as slot_tp_init finds it) a plain function taking exactly
// self and these arguments. Then: allocate, push __init__'s frame with self and the arguments MOVED in, evaluate it,
// insist on None (EXIT_INIT_CHECK's TypeError), return self. On success or error the window is consumed (callable
// closed, arguments moved); PAAL_NOT_HANDLED leaves it untouched for the general path.
static PyObject *
paal_call_class(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    _PyStackRef *kwnames_slot)
{
    PyTypeObject *tp = reinterpret_cast<PyTypeObject *>(PyStackRef_AsPyObjectBorrow(window[0]));
    if (!PyStackRef_IsNull(window[1]) || tp->tp_new != PyBaseObject_Type.tp_new ||
            tp->tp_alloc != PyType_GenericAlloc ||
            (tp->tp_flags & (Py_TPFLAGS_HEAPTYPE | Py_TPFLAGS_IS_ABSTRACT)) != Py_TPFLAGS_HEAPTYPE) {
        return PAAL_NOT_HANDLED;
    }
    PyObject *init = _PyType_LookupRef(tp, &_Py_ID(__init__));
    if (init == nullptr) {
        return PyErr_Occurred() ? nullptr : PAAL_NOT_HANDLED;  // (a lookup error leaves the window to the caller)
    }
    if (Py_TYPE(init) != &PyFunction_Type || !paal_function_is_plain(init)) {
        Py_DECREF(init);
        return PAAL_NOT_HANDLED;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(reinterpret_cast<PyFunctionObject *>(init)->func_code);
    if ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) != CO_OPTIMIZED ||
            (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0 ||
            !_PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        Py_DECREF(init);
        return PAAL_NOT_HANDLED;
    }
    PyObject *kwnames = kwnames_slot != nullptr ? PyStackRef_AsPyObjectBorrow(*kwnames_slot) : nullptr;
    int nkw = kwnames != nullptr ? static_cast<int>(PyTuple_GET_SIZE(kwnames)) : 0;
    int nparams = oparg + 1;
    bool exact = nkw == 0 && code->co_argcount == nparams && code->co_kwonlyargcount == 0;
    _PyStackRef bound[PAAL_MAX_BOUND];
    bool from_default[PAAL_MAX_BOUND];
    if (!exact) {
        // keywords or defaults (docs/43): bind [self, args...] - window[1], the NULL self_or_null slot, is contiguous
        // with the arguments; it holds an immortal placeholder while binding, so a keyword naming `self` is a
        // duplicate (the general path's TypeError) - and binding happens BEFORE allocating, so an abandoned
        // instance never meets its __del__ without its __init__
        window[1] = PyStackRef_None;
        bool ok = paal_bind_args(reinterpret_cast<PyFunctionObject *>(init), code, window + 1, 1 + oparg - nkw,
                                 kwnames, bound, from_default);
        window[1] = PyStackRef_NULL;
        if (!ok) {
            Py_DECREF(init);
            return PAAL_NOT_HANDLED;
        }
        nparams = code->co_argcount + code->co_kwonlyargcount;
    }

    PyObject *self = PyType_GenericAlloc(tp, 0);
    if (self == nullptr) {
        if (!exact) {
            for (int j = 1; j < nparams; j++) {
                if (from_default[j]) {
                    PyStackRef_CLOSE(bound[j]);
                }
            }
        }
        Py_DECREF(init);
        return nullptr;  // the window is still the caller's: the CALL helper closes it on this error path
    }
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, PyStackRef_FromPyObjectSteal(init), code, code->co_framesize, code->co_nlocalsplus, nparams, caller);
    callee->localsplus[0] = PyStackRef_FromPyObjectNew(self);
    for (int i = 1; i < nparams; i++) {
        callee->localsplus[i] = exact ? window[1 + i] : bound[i];
    }
    _PyStackRef cls = window[0];
    caller->stackpointer = window;  // the arguments now belong to __init__'s frame
    PyStackRef_CLOSE(cls);
    if (kwnames_slot != nullptr) {
        PyStackRef_XCLOSE(*kwnames_slot);
    }

    PyObject *res = paal_rt_eval_pushed_frame(tstate, callee);
    if (res == nullptr) {
        Py_DECREF(self);
        return nullptr;
    }
    if (res != Py_None) {
        PyErr_Format(PyExc_TypeError, "__init__() should return None, not '%.200s'", Py_TYPE(res)->tp_name);
        Py_DECREF(res);
        Py_DECREF(self);
        return nullptr;
    }
    Py_DECREF(res);
    return self;
}


// Bind a call's arguments to a plain function's parameters (docs/43): ceval's initialize_locals for the shapes with
// neither *args nor **kwargs - positional arguments in order, each keyword to its parameter (past the positional-only
// ones; interned names compare by pointer, others by value), every parameter left unfilled from __defaults__ /
// __kwdefaults__. The whole binding is planned before anything moves: `bound` gets each parameter's stackref - the
// caller's argument bits (to be moved on success) or a new reference to a default (marked in from_default_out, when
// given). Any irregularity - an unknown, duplicate or positional-only keyword, too many positional arguments, a
// parameter with no value - returns false with every default reference released and the arguments untouched, for the
// general path (which raises the interpreter's exact TypeError).

bool
paal_bind_args(
    PyFunctionObject *func,
    PyCodeObject *code,
    _PyStackRef *args,
    int npos,
    PyObject *kwnames,
    _PyStackRef *bound,
    bool *from_default_out)
{
    int argcount = code->co_argcount;
    int nparams = argcount + code->co_kwonlyargcount;
    if (nparams > PAAL_MAX_BOUND || npos > argcount) {
        return false;
    }
    bool from_default[PAAL_MAX_BOUND];
    for (int j = 0; j < nparams; j++) {
        bound[j] = PyStackRef_NULL;
        from_default[j] = false;
    }
    for (int j = 0; j < npos; j++) {
        bound[j] = args[j];
    }
    PyObject **varnames = reinterpret_cast<PyTupleObject *>(code->co_localsplusnames)->ob_item;
    Py_ssize_t nkw = kwnames != nullptr ? PyTuple_GET_SIZE(kwnames) : 0;
    for (Py_ssize_t i = 0; i < nkw; i++) {
        PyObject *keyword = PyTuple_GET_ITEM(kwnames, i);
        int found = -1;
        for (int j = code->co_posonlyargcount; j < nparams; j++) {
            if (varnames[j] == keyword) {
                found = j;
                break;
            }
        }
        if (found < 0 && PyUnicode_CheckExact(keyword)) {
            for (int j = code->co_posonlyargcount; j < nparams; j++) {
                if (PyUnicode_CheckExact(varnames[j]) && PyUnicode_Compare(varnames[j], keyword) == 0) {
                    found = j;
                    break;
                }
            }
            PyErr_Clear();  // (comparing two exact str cannot fail; never leak an error from the search)
        }
        if (found < 0 || !PyStackRef_IsNull(bound[found])) {
            goto fail;
        }
        bound[found] = args[npos + i];
    }
    if (npos < argcount) {
        PyObject *defaults = func->func_defaults;
        Py_ssize_t ndefaults = defaults != nullptr ? PyTuple_GET_SIZE(defaults) : 0;
        Py_ssize_t first_default = argcount - ndefaults;
        for (int j = npos; j < argcount; j++) {
            if (!PyStackRef_IsNull(bound[j])) {
                continue;
            }
            if (j < first_default) {
                goto fail;  // missing a required argument
            }
            bound[j] = PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(defaults, j - first_default));
            from_default[j] = true;
        }
    }
    for (int j = argcount; j < nparams; j++) {
        if (!PyStackRef_IsNull(bound[j])) {
            continue;
        }
        PyObject *def = nullptr;
        if (func->func_kwdefaults == nullptr || PyDict_GetItemRef(func->func_kwdefaults, varnames[j], &def) <= 0) {
            PyErr_Clear();
            goto fail;
        }
        bound[j] = PyStackRef_FromPyObjectSteal(def);
        from_default[j] = true;
    }
    if (from_default_out != nullptr) {
        for (int j = 0; j < nparams; j++) {
            from_default_out[j] = from_default[j];
        }
    }
    return true;
fail:
    for (int j = 0; j < nparams; j++) {
        if (from_default[j]) {
            PyStackRef_CLOSE(bound[j]);
        }
    }
    return false;
}


// A plain function called directly (docs/42, 43): its frame pushed and the arguments MOVED in - exactly its positional
// parameters (CPython's CALL_PY_EXACT_ARGS), or any binding paal_bind_args can do (keywords, defaults: CALL_KW_PY and
// CALL_PY_GENERAL). The window [callable, self_or_null, args... (, kwnames)] is consumed: the caller's stackpointer
// drops to its base before anything can run. PAAL_NOT_HANDLED (window untouched) when the shape is not one of these.
static PyObject *
paal_call_function_direct(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    _PyStackRef *args,
    int total_args,
    _PyStackRef *kwnames_slot)
{
    PyFunctionObject *func = reinterpret_cast<PyFunctionObject *>(PyStackRef_AsPyObjectBorrow(window[0]));
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(func->func_code);
    if ((code->co_flags & CO_OPTIMIZED) == 0) {
        return PAAL_NOT_HANDLED;
    }
    PyObject *kwnames = kwnames_slot != nullptr ? PyStackRef_AsPyObjectBorrow(*kwnames_slot) : nullptr;
    int nkw = kwnames != nullptr ? static_cast<int>(PyTuple_GET_SIZE(kwnames)) : 0;
    if ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS)) != 0) {
        int argcount = code->co_argcount;
        int has_varargs = (code->co_flags & CO_VARARGS) != 0 ? 1 : 0;
        int has_varkw = (code->co_flags & CO_VARKEYWORDS) != 0 ? 1 : 0;
        if (nkw == 0 && code->co_kwonlyargcount == 0 && total_args >= argcount &&
                (has_varargs || total_args == argcount) &&
                _PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
            PyObject *kwdict = has_varkw ? PyDict_New() : nullptr;
            if (!has_varkw || kwdict != nullptr) {
                Py_ssize_t n_varargs = total_args - argcount;
                PyObject *vartuple = has_varargs ? PyTuple_New(n_varargs) : nullptr;
                if (!has_varargs || vartuple != nullptr) {
                    int nfilled = argcount + has_varargs + has_varkw;
                    _PyInterpreterFrame *callee = paal_frame_push(
                        tstate, window[0], code, code->co_framesize, code->co_nlocalsplus, nfilled, caller);
                    for (int i = 0; i < argcount; i++) {
                        callee->localsplus[i] = args[i];
                    }
                    int slot = argcount;
                    if (has_varargs) {
                        for (Py_ssize_t i = 0; i < n_varargs; i++) {
                            PyTuple_SET_ITEM(vartuple, i, PyStackRef_AsPyObjectSteal(args[argcount + i]));
                        }
                        callee->localsplus[slot++] = PyStackRef_FromPyObjectSteal(vartuple);
                    }
                    if (has_varkw) {
                        callee->localsplus[slot] = PyStackRef_FromPyObjectSteal(kwdict);
                    }
                    caller->stackpointer = window;
                    return paal_rt_eval_pushed_frame(tstate, callee);
                }
                Py_XDECREF(kwdict);
            }
            PyErr_Clear();
        }
        // A callee that takes *args or **kwargs (docs/72): ceval's _PY_FRAME_GENERAL and _PY_FRAME_KW, with the
        // interpreter's own binding - _PyEvalFramePushAndInit, which pushes the frame and runs initialize_locals:
        // the tuple and the dict made, each TypeError the interpreter's. It takes the callable's reference and
        // every argument's, on success and on failure alike, while the window is still on the caller's visible
        // stack (as in ceval, whose stack pointer drops after it); then the window is gone, and the kwnames closed.
        // Before this the call went to the function's vectorcall: an argument array made, a reference taken to
        // each argument and to the function, and the frame evaluated through the hook.
        _PyInterpreterFrame *callee = _PyEvalFramePushAndInit(
            tstate, window[0], nullptr, args, static_cast<size_t>(total_args - nkw), kwnames, caller);
        caller->stackpointer = window;
        if (kwnames_slot != nullptr) {
            PyStackRef_XCLOSE(*kwnames_slot);
        }
        if (callee == nullptr) {
            return nullptr;
        }
        return paal_rt_eval_pushed_frame(tstate, callee);
    }
    if (!_PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        return PAAL_NOT_HANDLED;
    }
    if (nkw == 0 && code->co_argcount == total_args && code->co_kwonlyargcount == 0) {
        // the callable's reference moves to f_funcobj, each argument's to the callee's local
        _PyInterpreterFrame *callee = paal_frame_push(
            tstate, window[0], code, code->co_framesize, code->co_nlocalsplus, total_args, caller);
        for (int i = 0; i < total_args; i++) {
            callee->localsplus[i] = args[i];
        }
        // the window now belongs to the callee: drop it from the caller's visible stack before anything can run
        // (CPython's stack_pointer -= 2 + oparg), so no GC sees a value twice or after the callee releases it
        caller->stackpointer = window;
        if (kwnames_slot != nullptr) {
            PyStackRef_XCLOSE(*kwnames_slot);
        }
        return paal_rt_eval_pushed_frame(tstate, callee);
    }
    _PyStackRef bound[PAAL_MAX_BOUND];
    if (!paal_bind_args(func, code, args, total_args - nkw, kwnames, bound, nullptr)) {
        return PAAL_NOT_HANDLED;
    }
    int nparams = code->co_argcount + code->co_kwonlyargcount;
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, window[0], code, code->co_framesize, code->co_nlocalsplus, nparams, caller);
    for (int j = 0; j < nparams; j++) {
        callee->localsplus[j] = bound[j];
    }
    caller->stackpointer = window;
    if (kwnames_slot != nullptr) {
        PyStackRef_XCLOSE(*kwnames_slot);
    }
    return paal_rt_eval_pushed_frame(tstate, callee);
}


static PyObject *paal_call_kw(PyThreadState *tstate, _PyStackRef *slots, int oparg);  // (defined below)
static PyObject *paal_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

// A constructor splice's allocation (docs/54): the class's own tp_alloc (PyType_GenericAlloc for the classes the plan
// admits - it tracks the object for the GC), the instance fresh, nothing of __init__ run yet: the spliced body runs it.
static PyObject *
paal_alloc_instance(PyTypeObject *tp)
{
    return tp->tp_alloc(tp, 0);
}

// Cold fallback for CALL_BOUND (compile-time bound borrowed stackrefs in `bound_buf = [func, arg0..arg{nparams-1}]`,
// `caller->stackpointer` already below the original call window). Does NOT consume `bound_buf`.
static PyObject *
paal_call_bound(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *bound_buf,
    int nparams,
    PaalCodeState *code_state)
{
    PyCodeObject *code = code_state->code;
    PyObject *func_obj = PyStackRef_AsPyObjectBorrow(bound_buf[0]);
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0) &&
            paal_function_is_plain(func_obj)) {
        PyObject *items[PAAL_MAX_BOUND];
        for (int i = 0; i < nparams; i++) {
            items[i] = PyStackRef_AsPyObjectBorrow(bound_buf[i + 1]);
        }
        PyObject *gen = paal_rt_make_gen_direct_borrowed(
            tstate, func_obj, nullptr, items, nparams, nullptr, 0, code_state);
        if (gen != nullptr) {
            return gen;
        }
    }
    if (_PyThreadState_HasStackSpace(tstate, code_state->framesize)) {
        _PyStackRef func_sr = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(bound_buf[0]));
        _PyInterpreterFrame *callee = paal_frame_push(
            tstate, func_sr, code, code_state->framesize, code_state->nlocalsplus, nparams, caller);
        for (int i = 0; i < nparams; i++) {
            callee->localsplus[i] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(bound_buf[i + 1]));
        }
        return paal_rt_eval_pushed_frame_known(tstate, callee, code_state);
    }
    // Data-stack chunk boundary fallback: invoke via PyObject_Vectorcall with strong temporary refs.
    PyObject *func = Py_NewRef(PyStackRef_AsPyObjectBorrow(bound_buf[0]));
    PyObject *args_o_buf[PAAL_MAX_BOUND + 1];
    for (int i = 0; i < nparams; i++) {
        args_o_buf[i + 1] = Py_NewRef(PyStackRef_AsPyObjectBorrow(bound_buf[i + 1]));
    }
    int argcount = code->co_argcount;
    int kwonly = code->co_kwonlyargcount;
    PyObject *kwnames = nullptr;
    bool ok = true;
    if (kwonly > 0) {
        kwnames = PyTuple_New(kwonly);
        if (kwnames == nullptr) {
            ok = false;
        }
        else {
            for (int i = 0; i < kwonly; i++) {
                PyTuple_SET_ITEM(kwnames, i, Py_NewRef(PyTuple_GET_ITEM(code->co_localsplusnames, argcount + i)));
            }
        }
    }
    PyObject *res = nullptr;
    if (ok) {
        res = PyObject_Vectorcall(
            func, args_o_buf + 1, static_cast<size_t>(argcount) | PY_VECTORCALL_ARGUMENTS_OFFSET, kwnames);
    }
    Py_XDECREF(kwnames);
    for (int i = nparams - 1; i >= 0; i--) {
        Py_DECREF(args_o_buf[i + 1]);
    }
    Py_DECREF(func);
    return res;
}


// Lock-free hash probe of split unicode keys (`ht_cached_keys`, fixed table size): returns index >= 0 on hit,
// -1 on definite miss, -2 on concurrent key mutation (caller falls back to dk_mutex).
static inline Py_ssize_t
paal_unicode_keys_index_threadsafe(PyDictKeysObject *dk, PyObject *name)
{
    Py_hash_t hash = PyObject_Hash(name);
    size_t mask = (static_cast<size_t>(1) << dk->dk_log2_size) - 1;
    size_t perturb = static_cast<size_t>(hash);
    size_t i = perturb & mask;
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(dk);
    for (;;) {
        Py_ssize_t ix = paal_dictkeys_get_index_atomic(dk, i);
        if (ix >= 0) {
            PyObject *ek = static_cast<PyObject *>(_Py_atomic_load_ptr_consume(&entries[ix].me_key));
            if (ek == name) {
                return ix;
            }
            if (ek != nullptr) {
                if (_Py_IsImmortal(ek)) {
                    if (FT_ATOMIC_LOAD_SSIZE_RELAXED(reinterpret_cast<PyASCIIObject *>(ek)->hash) == hash &&
                            _PyUnicode_Equal(ek, name)) {
                        return ix;
                    }
                }
                else {
                    if (!_Py_TryIncrefCompare(&entries[ix].me_key, ek)) {
                        return -2;
                    }
                    bool eq = FT_ATOMIC_LOAD_SSIZE_RELAXED(reinterpret_cast<PyASCIIObject *>(ek)->hash) == hash &&
                        _PyUnicode_Equal(ek, name);
                    Py_DECREF(ek);
                    if (eq) {
                        return ix;
                    }
                }
            }
        }
        else if (ix == DKIX_EMPTY) {
            return -1;
        }
        perturb >>= 5;
        i = mask & (i * 5 + perturb + 1);
    }
}


// Lock-free seqlock cache of confirmed absent split-dict keys AND resolved deferred-RC PyFunctionObject methods
// (for paal_resolve_method). Only caches immortal str keys (`_Py_IsImmortal(name)`) and deferred-RC functions
// (`_PyObject_HasDeferredRefcount(fn)`, never freed while attached), keyed by unique `dk_version` + `tp_version_tag`.
struct PaalAbsentKeyEntry {
    uint32_t seq;
    uint32_t keys_version;
    uint32_t tp_version;
    PyDictKeysObject *keys;
    PyObject *name;
    PyTypeObject *tp;
    PyObject *fn;
};
static const int PAAL_ABSENT_KEY_BITS = 10;
static PaalAbsentKeyEntry paal_absent_key_cache[1 << PAAL_ABSENT_KEY_BITS];

static inline size_t
paal_absent_key_slot(PyDictKeysObject *keys, PyObject *name)
{
    return static_cast<size_t>(
        ((reinterpret_cast<uintptr_t>(keys) ^ reinterpret_cast<uintptr_t>(name)) *
            UINT64_C(0x9E3779B97F4A7C15)) >> (64 - PAAL_ABSENT_KEY_BITS));
}


// Pure C dynamic method lookup for fused `getattr(obj, name)(*args)`: returns a new ref to the plain PyFunctionObject
// method on `Py_TYPE(obj)` when `name` is an exact str, `tp` uses generic getattr, and `obj` does not shadow `name` in
// its instance dict / inline values. Returns nullptr on any miss/shadowing/descriptor/non-function (runs zero Python).
static PyObject *
paal_resolve_method(PyObject *obj, PyObject *name)
{
    if (!PyUnicode_CheckExact(name)) {
        return nullptr;
    }
    PyTypeObject *tp = Py_TYPE(obj);
    if (tp->tp_getattro != PyObject_GenericGetAttr) {
        return nullptr;
    }
    PaalAbsentKeyEntry *ae = nullptr;
    PyDictKeysObject *split_keys = nullptr;
    uint32_t keys_ver = 0;
    uint32_t tp_ver = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
    bool can_cache = false;
    if (tp->tp_flags & Py_TPFLAGS_MANAGED_DICT) {
        if ((tp->tp_flags & (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)) ==
                (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)) {
            PyDictValues *values = _PyObject_InlineValues(obj);
            if (!_Py_atomic_load_uint8_relaxed(&values->valid)) {
                return nullptr;
            }
            PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(tp)->ht_cached_keys;
            if (keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
                return nullptr;
            }
            split_keys = keys;
            keys_ver = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
            bool absent = false;
            if (keys_ver != 0 && _Py_IsImmortal(name)) {
                ae = &paal_absent_key_cache[paal_absent_key_slot(keys, name)];
                uint32_t s1 = _Py_atomic_load_uint32_acquire(&ae->seq);
                if ((s1 & 1) == 0 && s1 != 0) {
                    PyDictKeysObject *ck = static_cast<PyDictKeysObject *>(_Py_atomic_load_ptr_relaxed(&ae->keys));
                    PyObject *cn = static_cast<PyObject *>(_Py_atomic_load_ptr_relaxed(&ae->name));
                    uint32_t cv = _Py_atomic_load_uint32_relaxed(&ae->keys_version);
                    PyTypeObject *ctp = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_relaxed(&ae->tp));
                    uint32_t ctv = _Py_atomic_load_uint32_relaxed(&ae->tp_version);
                    PyObject *cfn = static_cast<PyObject *>(_Py_atomic_load_ptr_relaxed(&ae->fn));
                    std::atomic_thread_fence(std::memory_order_acquire);
                    uint32_t s2 = _Py_atomic_load_uint32_relaxed(&ae->seq);
                    if (s1 == s2 && ck == keys && cn == name && cv == keys_ver) {
                        if (!_Py_atomic_load_uint8(&values->valid) ||
                                _Py_atomic_load_uint32_relaxed(&keys->dk_version) != keys_ver) {
                            return nullptr;
                        }
                        if (cfn != nullptr && tp_ver != 0 && ctp == tp && ctv == tp_ver &&
                                _Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == tp_ver) {
                            return Py_NewRef(cfn);
                        }
                        absent = true;
                        can_cache = true;
                    }
                }
            }
            if (!absent) {
                Py_ssize_t ix = paal_unicode_keys_index_threadsafe(keys, name);
                if (ix == -2) {
                    if (!PyMutex_LockFast(&keys->dk_mutex)) {
                        return nullptr;
                    }
                    ix = paal_unicode_keys_index(keys, name);
                    PyMutex_Unlock(&keys->dk_mutex);
                }
                if (!_Py_atomic_load_uint8(&values->valid)) {
                    return nullptr;
                }
                if (ix >= 0) {
                    if (_Py_atomic_load_ptr_relaxed(&values->values[ix]) != nullptr) {
                        return nullptr;
                    }
                }
                else if (ae != nullptr && _Py_atomic_load_uint32_relaxed(&keys->dk_version) == keys_ver) {
                    can_cache = true;
                }
            }
        }
        else {
            PyDictObject *d = static_cast<PyDictObject *>(
                _Py_atomic_load_ptr_relaxed(&_PyObject_ManagedDictPointer(obj)->dict));
            if (d != nullptr) {
                return nullptr;
            }
        }
    }
    else if (tp->tp_dictoffset != 0) {
        return nullptr;
    }
    PyObject *member = _PyType_LookupRef(tp, name);
    if (member == nullptr) {
        if (PyErr_Occurred()) {
            PyErr_Clear();
        }
        return nullptr;
    }
    if (Py_TYPE(member) != &PyFunction_Type) {
        Py_DECREF(member);
        return nullptr;
    }
    if (can_cache && ae != nullptr && split_keys != nullptr) {
        uint32_t tv_now = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
        if (tv_now != 0 && tv_now == tp_ver &&
                _Py_atomic_load_uint32_relaxed(&split_keys->dk_version) == keys_ver &&
                _PyObject_HasDeferredRefcount(member)) {
            uint32_t s = _Py_atomic_load_uint32_relaxed(&ae->seq);
            if ((s & 1) == 0 && _Py_atomic_compare_exchange_uint32(&ae->seq, &s, s + 1)) {
                _Py_atomic_store_ptr_relaxed(&ae->keys, split_keys);
                _Py_atomic_store_ptr_relaxed(&ae->name, name);
                _Py_atomic_store_uint32_relaxed(&ae->keys_version, keys_ver);
                _Py_atomic_store_ptr_relaxed(&ae->tp, tp);
                _Py_atomic_store_uint32_relaxed(&ae->tp_version, tv_now);
                _Py_atomic_store_ptr_relaxed(&ae->fn, member);
                uint32_t next_s = (s + 2 == 0) ? 2u : (s + 2);
                _Py_atomic_store_uint32_release(&ae->seq, next_s);
            }
        }
    }
    return member;
}


static PyObject *
paal_str_slice(PyObject *s, int64_t start, int64_t stop)
{
    Py_ssize_t len = PyUnicode_GET_LENGTH(s);
    if (start < 0) {
        start += len;
        if (start < 0) {
            start = 0;
        }
    }
    else if (start > len) {
        start = len;
    }
    if (stop < 0) {
        stop += len;
        if (stop < 0) {
            stop = 0;
        }
    }
    else if (stop > len) {
        stop = len;
    }
    if (stop <= start) {
        return PyUnicode_New(0, 0);
    }
    return PyUnicode_Substring(s, static_cast<Py_ssize_t>(start), static_cast<Py_ssize_t>(stop));
}


// Pure C `list[start:stop]` for exact `list` (`none_mask`: bit 0 = start is None, bit 1 = stop is None).
static PyObject *
paal_list_slice(PyObject *lst, int64_t start, int64_t stop, int none_mask)
{
    PyObject *res = nullptr;
    Py_BEGIN_CRITICAL_SECTION(lst);
    Py_ssize_t len = PyList_GET_SIZE(lst);
    Py_ssize_t lo = (none_mask & 1) ? 0 : static_cast<Py_ssize_t>(start);
    Py_ssize_t hi = (none_mask & 2) ? len : static_cast<Py_ssize_t>(stop);
    if (lo < 0) {
        lo += len;
        if (lo < 0) {
            lo = 0;
        }
    }
    else if (lo > len) {
        lo = len;
    }
    if (hi < 0) {
        hi += len;
        if (hi < 0) {
            hi = 0;
        }
    }
    else if (hi > len) {
        hi = len;
    }
    if (hi < lo) {
        hi = lo;
    }
    Py_ssize_t n = hi - lo;
    res = PyList_New(n);
    if (res != nullptr) {
        for (Py_ssize_t i = 0; i < n; i++) {
            PyList_SET_ITEM(res, i, Py_NewRef(PyList_GET_ITEM(lst, lo + i)));
        }
    }
    Py_END_CRITICAL_SECTION();
    return res;
}


// Pure C `a + b` for two exact `bytes` objects.
static PyObject *
paal_bytes_concat(PyObject *a, PyObject *b)
{
    Py_ssize_t na = PyBytes_GET_SIZE(a);
    Py_ssize_t nb = PyBytes_GET_SIZE(b);
    if (na == 0) {
        return Py_NewRef(b);
    }
    if (nb == 0) {
        return Py_NewRef(a);
    }
    if (na > PY_SSIZE_T_MAX - nb) {
        return nullptr;
    }
    PyObject *out = PyBytes_FromStringAndSize(nullptr, na + nb);
    if (out == nullptr) {
        return nullptr;
    }
    char *dst = PyBytes_AS_STRING(out);
    memcpy(dst, PyBytes_AS_STRING(a), static_cast<size_t>(na));
    memcpy(dst + na, PyBytes_AS_STRING(b), static_cast<size_t>(nb));
    return out;
}


// Pure C `a == b` for two exact `bytes` objects.
static int
paal_bytes_eq(PyObject *a, PyObject *b)
{
    if (a == b) {
        return 1;
    }
    Py_ssize_t n = PyBytes_GET_SIZE(a);
    return (n == PyBytes_GET_SIZE(b) &&
            (n == 0 || memcmp(PyBytes_AS_STRING(a), PyBytes_AS_STRING(b), static_cast<size_t>(n)) == 0)) ? 1 : 0;
}


// Pure C `a == b` for two exact `tuple` objects (returns 1 equal, 0 unequal, -1 uncertain -> leave).
static int
paal_tuple_eq(PyObject *a, PyObject *b)
{
    if (a == b) {
        return 1;
    }
    Py_ssize_t n = PyTuple_GET_SIZE(a);
    if (n != PyTuple_GET_SIZE(b)) {
        return 0;
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        int eq = paal_pure_key_equal(PyTuple_GET_ITEM(a, i), PyTuple_GET_ITEM(b, i));
        if (eq <= 0) {
            return eq;
        }
    }
    return 1;
}


// Pure C `(a0, a1) == rhs` for a virtual 2-tuple and an exact `tuple` (returns 1, 0, or -1 uncertain -> leave).
static int
paal_tuple2_eq(PyObject *a0, PyObject *a1, PyObject *rhs)
{
    if (PyTuple_GET_SIZE(rhs) != 2) {
        return 0;
    }
    int eq0 = paal_pure_key_equal(a0, PyTuple_GET_ITEM(rhs, 0));
    if (eq0 <= 0) {
        return eq0;
    }
    return paal_pure_key_equal(a1, PyTuple_GET_ITEM(rhs, 1));
}


static void
paal_init_non_none_error(PyObject *res)
{
    PyErr_Format(PyExc_TypeError, "__init__() should return None, not '%.200s'", Py_TYPE(res)->tp_name);
    Py_DECREF(res);
}


static PyObject *
paal_make_gen1(PyThreadState *tstate, PyObject *func, PyObject *self, PaalCodeState *code_state)
{
    return paal_rt_make_gen_direct_borrowed(tstate, func, self, nullptr, 0, nullptr, 0, code_state);
}


// A known call (docs/54): the generated code guarded that window[0] is a function whose code is code_state->code and
// that window[1] is NULL or a self as the plan expected, so oparg plus that self is exactly the code's argcount (no
// defaults, keywords or varargs to bind). Push the frame with the arguments moved in and run it through the pinned
// code state - no dispatch, no code-state lookup. Out of machine stack, the general path raises as it always has.
static PyObject *
paal_call_known(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    PaalCodeState *code_state)
{
    PyObject *func_obj = PyStackRef_AsPyObjectBorrow(window[0]);
    if (!paal_function_is_plain(func_obj)) {
        return paal_call_py(tstate, caller, window, oparg);
    }
    int has_self = !PyStackRef_IsNull(window[1]);
    int total_args = oparg + has_self;
    _PyStackRef *args = window + 2 - has_self;
    PyCodeObject *code = code_state->code;
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
        PyObject *gen = paal_rt_make_gen_direct_window(
            tstate, caller, window, args, total_args, nullptr, 0, code_state);
        if (gen != nullptr) {
            return gen;
        }
    }
    if (!_PyThreadState_HasStackSpace(tstate, code_state->framesize)) {
        return paal_call_py(tstate, caller, window, oparg);
    }
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, window[0], code, code_state->framesize, code_state->nlocalsplus, total_args, caller);
    for (int i = 0; i < total_args; i++) {
        callee->localsplus[i] = args[i];
    }
    caller->stackpointer = window;  // the window belongs to the callee now (CPython's stack_pointer -= 2 + oparg)
    return paal_rt_eval_pushed_frame_known(tstate, callee, code_state);
}


// A known call that leaves trailing parameters to their defaults, or whose self slot is not what the exact plan
// expected (docs/55). The generated code guarded only that window[0] is a function running code_state->code - a code
// the plan admitted: no *args, **kwargs or keyword-only parameters. Whether a self is there is read here, and the
// parameters the arguments do not reach are filled from the function's __defaults__, as ceval's initialize_locals
// fills them (each a new reference; the tuple read as ceval reads it). Too many arguments, a parameter with no
// default, no room on the data stack: the general call, which raises what the interpreter raises.
static PyObject *
paal_call_known_defaults(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    PaalCodeState *code_state)
{
    PyCodeObject *code = code_state->code;
    PyFunctionObject *func = reinterpret_cast<PyFunctionObject *>(PyStackRef_AsPyObjectBorrow(window[0]));
    int has_self = !PyStackRef_IsNull(window[1]);
    int total_args = oparg + has_self;
    int argcount = code->co_argcount;
    int missing = argcount - total_args;
    PyObject *defaults = func->func_defaults;
    Py_ssize_t ndefaults = (defaults != nullptr && PyTuple_CheckExact(defaults)) ? PyTuple_GET_SIZE(defaults) : 0;
    if (missing < 0 || missing > ndefaults || code->co_kwonlyargcount != 0 ||
            !paal_function_is_plain(reinterpret_cast<PyObject *>(func))) {
        return paal_call_py(tstate, caller, window, oparg);
    }
    _PyStackRef *args = window + 2 - has_self;
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
        PyObject *gen = paal_rt_make_gen_direct_window(
            tstate, caller, window, args, total_args, defaults, missing, code_state);
        if (gen != nullptr) {
            return gen;
        }
    }
    if (!_PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        return paal_call_py(tstate, caller, window, oparg);
    }
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, window[0], code, code_state->framesize, code_state->nlocalsplus, argcount, caller);
    for (int i = 0; i < total_args; i++) {
        callee->localsplus[i] = args[i];
    }
    for (int j = 0; j < missing; j++) {
        callee->localsplus[total_args + j] =
            PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(defaults, ndefaults - missing + j));
    }
    caller->stackpointer = window;  // the window belongs to the callee now
    return paal_rt_eval_pushed_frame_known(tstate, callee, code_state);
}


// A property's getter called at the read (docs/55): CPython's LOAD_ATTR_PROPERTY. The generated code guarded the
// receiver type's version, which pins the property and so `fget`, a plain function the plan pinned; `slot` holds the
// receiver. While the getter still runs the planned code (one parameter, nothing to bind), its frame is pushed with
// the receiver MOVED in as self and run through the pinned code state. A replaced __code__, or no room on the data
// stack, is the ordinary call, the receiver closed after it. Either way the slot is consumed - the caller's
// stackpointer left at it - and the result is an owned reference, or NULL.
static PyObject *
paal_call_getter(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *slot,
    PyFunctionObject *fget,
    PaalCodeState *code_state)
{
    PyCodeObject *code = code_state->code;
    if (fget->func_code != reinterpret_cast<PyObject *>(code) ||
            !paal_function_is_plain(reinterpret_cast<PyObject *>(fget)) ||
            !_PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        _PyStackRef owner = *slot;
        PyObject *res = PyObject_CallOneArg(reinterpret_cast<PyObject *>(fget), PyStackRef_AsPyObjectBorrow(owner));
        *slot = PyStackRef_NULL;  // (the close discipline, docs/42: NULLed before its value is closed)
        caller->stackpointer = slot;
        PyStackRef_CLOSE(owner);
        return res;
    }
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, PyStackRef_FromPyObjectNew(reinterpret_cast<PyObject *>(fget)), code, code_state->framesize,
        code_state->nlocalsplus, 1, caller);
    callee->localsplus[0] = *slot;
    caller->stackpointer = slot;  // the receiver belongs to the getter's frame now
    return paal_rt_eval_pushed_frame_known(tstate, callee, code_state);
}


// CALL_KW in the optimizing tier (docs/43): like paal_call_py, the window [callable, self_or_null, args..., kwnames]
// consumed on every path - a plain function (or a bound method's) bound directly (CALL_KW_PY), anything else the
// general vectorcall with the window then closed CPython's way.
static PyObject *
paal_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
    if (Py_TYPE(callable) == &PyMethod_Type && PyStackRef_IsNull(window[1])) {
        PyMethodObject *method = reinterpret_cast<PyMethodObject *>(callable);
        _PyStackRef bound = window[0];
        window[1] = PyStackRef_FromPyObjectNew(method->im_self);
        window[0] = PyStackRef_FromPyObjectNew(method->im_func);
        PyStackRef_CLOSE(bound);
        callable = PyStackRef_AsPyObjectBorrow(window[0]);
    }
    int has_self = !PyStackRef_IsNull(window[1]);
    int total_args = oparg + has_self;
    _PyStackRef *args = window + 2 - has_self;
    if (Py_TYPE(callable) == &PyFunction_Type && paal_function_is_plain(callable)) {
        PyObject *res = paal_call_function_direct(tstate, caller, window, args, total_args, &window[2 + oparg]);
        if (res != PAAL_NOT_HANDLED) {
            return res;
        }
    }
    if (Py_TYPE(callable) == &PyType_Type) {
        PyObject *res = paal_call_class(tstate, caller, window, oparg, &window[2 + oparg]);
        if (res != PAAL_NOT_HANDLED) {
            if (res == nullptr && caller->stackpointer != window) {
                // failed before the window was consumed (allocation, lookup): close it here
                for (int i = 3 + oparg - 1; i >= 0; i--) {
                    _PyStackRef tmp = window[i];
                    window[i] = PyStackRef_NULL;
                    PyStackRef_XCLOSE(tmp);
                }
                caller->stackpointer = window;
            }
            return res;
        }
    }
    PyObject *res = paal_call_kw(tstate, window, oparg);
    for (int i = 3 + oparg - 1; i >= 0; i--) {
        _PyStackRef tmp = window[i];
        window[i] = PyStackRef_NULL;
        PyStackRef_XCLOSE(tmp);
    }
    caller->stackpointer = window;
    return res;
}


PyObject *
paal_helpers_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    return paal_call_kw_py(tstate, caller, window, oparg);
}


// CALL in the optimizing tier (docs/42). A plain Python function called with exactly its positional parameters takes
// CPython's CALL_PY_EXACT_ARGS shape: push the callee's frame on the data stack and MOVE the arguments into it - no
// argument array, no refcount traffic, no vectorcall dispatch - then evaluate it through the installed eval-frame hook
// (paal's: native code if compiled). Anything else - another callable type, a function needing defaults, keywords or
// *args, no room left in the data-stack chunk - is the general vectorcall. Either way the window [callable,
// self_or_null, args...] is CONSUMED: on return, success or error, each slot has been moved or closed and the caller's
// stackpointer is the window's base. Returns an owned result or NULL.
static PyObject *
paal_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
    if (Py_TYPE(callable) == &PyMethod_Type && PyStackRef_IsNull(window[1])) {
        // a bound method (CPython's CALL_BOUND_METHOD_EXACT_ARGS / _EXPAND_METHOD): its function becomes the callable
        // and its self the self_or_null, each slot overwritten before the method is closed (docs/42)
        PyMethodObject *method = reinterpret_cast<PyMethodObject *>(callable);
        _PyStackRef bound = window[0];
        window[1] = PyStackRef_FromPyObjectNew(method->im_self);
        window[0] = PyStackRef_FromPyObjectNew(method->im_func);
        PyStackRef_CLOSE(bound);
        callable = PyStackRef_AsPyObjectBorrow(window[0]);
    }
    int has_self = !PyStackRef_IsNull(window[1]);
    int total_args = oparg + has_self;
    _PyStackRef *args = window + 2 - has_self;

    if (Py_TYPE(callable) == &PyType_Type) {
        PyObject *res = paal_call_class(tstate, caller, window, oparg, nullptr);
        if (res != PAAL_NOT_HANDLED) {
            if (res == nullptr && caller->stackpointer != window) {
                // failed before the window was consumed (allocation, lookup): close it here
                for (int i = 2 + oparg - 1; i >= 0; i--) {
                    _PyStackRef tmp = window[i];
                    window[i] = PyStackRef_NULL;
                    PyStackRef_XCLOSE(tmp);
                }
                caller->stackpointer = window;
            }
            return res;
        }
    }

    if (Py_TYPE(callable) == &PyFunction_Type && paal_function_is_plain(callable)) {
        PyObject *res = paal_call_function_direct(tstate, caller, window, args, total_args, nullptr);
        if (res != PAAL_NOT_HANDLED) {
            return res;
        }
    }

    PyObject *res = paal_call_c(tstate, callable, args, total_args);
    if (res == PAAL_NOT_HANDLED) {
        res = paal_call(tstate, window, oparg);
    }
    // close the window CPython's way (docs/42): each slot overwritten with NULL before its value is closed, while the
    // rest stay visible; then pop it
    for (int i = 2 + oparg - 1; i >= 0; i--) {
        _PyStackRef tmp = window[i];
        window[i] = PyStackRef_NULL;
        PyStackRef_XCLOSE(tmp);
    }
    caller->stackpointer = window;
    return res;
}


PyObject *
paal_helpers_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    return paal_call_py(tstate, caller, window, oparg);
}


// Direct taking-window vectorcall for an immutable C type whose tp_vectorcall is fixed for the process's life
// (e.g. int, float, dict, list, map, enumerate, functools.partial): skips CALL_FOUND -> paal_rt_call_py ->
// paal_call_py -> paal_call_class -> paal_call_c -> paal_call dispatch layers.
static PyObject *
paal_call_vectorcall(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    vectorcallfunc vc)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
    PyObject *res = nullptr;
    PAAL_STACKREFS_TO_PYOBJECTS(window + 2, oparg, args_o);
    if (args_o != nullptr) {
        res = vc(callable, args_o, static_cast<size_t>(oparg) | PY_VECTORCALL_ARGUMENTS_OFFSET, nullptr);
        res = _Py_CheckFunctionResult(tstate, callable, res, nullptr);
        PAAL_STACKREFS_TO_PYOBJECTS_CLEANUP(args_o);
    }
    for (int i = 2 + oparg - 1; i >= 0; i--) {
        _PyStackRef tmp = window[i];
        window[i] = PyStackRef_NULL;
        PyStackRef_XCLOSE(tmp);
    }
    caller->stackpointer = window;
    return res;
}


// CALL_KW: like paal_call, but the slot after the oparg args is a kwnames tuple. The last len(kwnames) of the argument
// window are the keyword values (named by kwnames); the rest are positional. Owned result or NULL.
static PyObject *
paal_call_kw(PyThreadState *tstate, _PyStackRef *slots, int oparg)
{
    (void)tstate;
    PyObject *callable = PyStackRef_AsPyObjectBorrow(slots[0]);
    PyObject *kwnames = PyStackRef_AsPyObjectBorrow(slots[2 + oparg]);

    _PyStackRef *arguments = slots + 2;
    int total_args = oparg;
    if (!PyStackRef_IsNull(slots[1])) {
        arguments = slots + 1;  // self becomes arguments[0]
        total_args += 1;
    }

    PAAL_STACKREFS_TO_PYOBJECTS(arguments, total_args, args_o);
    if (args_o == nullptr) {
        return nullptr;
    }

    Py_ssize_t nkw = PyTuple_GET_SIZE(kwnames);
    PyObject *res = PyObject_Vectorcall(
        callable, args_o,
        static_cast<size_t>(total_args - static_cast<int>(nkw)) | PY_VECTORCALL_ARGUMENTS_OFFSET, kwnames);
    PAAL_STACKREFS_TO_PYOBJECTS_CLEANUP(args_o);
    return res;
}


// LOAD_SUPER_ATTR: super().attr / super().method (and the explicit super(cls, self) forms). When `super` is not the
// builtin (or the class not a class), builds the super object -
// zero-arg super (oparg & 2 == 0, so nargs 0) introspects tstate->current_frame, which IS this jitted frame (its
// localsplus[0] is self and __class__ is a freevar cell), so it resolves exactly as the interpreter would - then reads
// co_names[oparg >> 2] off it. Owned attribute (a bound method for the LOAD_METHOD form) or NULL. The three inputs are
// left live for the generated code to close on success / teardown on error.
static PyObject *
paal_load_super_attr(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    uint32_t oparg,
    PyObject *global_super,
    PyObject *cls,
    PyObject *self)
{
    (void)tstate;
    if (global_super == reinterpret_cast<PyObject *>(&PySuper_Type) && PyType_Check(cls)) {
        // `super` the builtin and a class (docs/55): CPython's LOAD_SUPER_ATTR_ATTR - _PySuper_Lookup, the lookup a
        // super object would make and the binding it would apply, without the super object (whose zero-argument
        // form introspects the frame to find these same two values) or the attribute protocol on it
        PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, oparg >> 2);
        return _PySuper_Lookup(reinterpret_cast<PyTypeObject *>(cls), self, name, nullptr);
    }
    PyObject *stack[] = {cls, self};
    PyObject *super = PyObject_Vectorcall(global_super, stack, oparg & 2, nullptr);
    if (super == nullptr) {
        return nullptr;
    }
    PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, oparg >> 2);
    PyObject *attr = PyObject_GetAttr(super, name);
    Py_DECREF(super);
    return attr;
}


// IMPORT_NAME: the `import x` / `from x import ...` machinery. The name comes from co_names[oparg]; _PyEval_ImportName
// runs __import__ with the given fromlist and level. Owned module (or the from-root) or NULL.
static PyObject *
paal_import_name(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    uint32_t oparg,
    PyObject *fromlist,
    PyObject *level)
{
    PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, oparg);
    return _PyEval_ImportName(tstate, frame, name, fromlist, level);
}


// IMPORT_FROM: `from module import name` - pull co_names[oparg] out of the (peeked) module. Owned attribute or NULL.
static PyObject *
paal_import_from(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg, PyObject *from)
{
    PyObject *name = PyTuple_GET_ITEM(_PyFrame_GetCode(frame)->co_names, oparg);
    return _PyEval_ImportFrom(tstate, from, name);
}


// CALL_FUNCTION_EX: f(*callargs, **kwargs). The window is a fixed four slots [func, null, callargs, kwargs]; kwargs is
// a PUSH_NULL when the call has no `**`. Folds in _MAKE_CALLARGS_A_TUPLE (coerce a non-tuple callargs to a tuple, with
// ceval's exact "argument after * must be iterable" rewrite) then PyObject_Call. Like paal_call, it leaves the input
// stackrefs live - the generated code closes them on success, frame teardown on error. Owned result or NULL.
//
// A Python function, or a bound method of one, called with a tuple and no keywords - `f(*args)`, and
// `f(*args, **kwargs)` with the dict empty - has its frame pushed here (docs/72): ceval's _PY_FRAME_EX, which ceval
// itself cannot take under an eval-frame hook, so that every such call went PyObject_Call -> the method's vectorcall
// -> the function's -> _PyEval_Vector -> the hook. The frame gets a reference of its own to the function, to a
// method's self and to each of the tuple's items (as _PyEvalFramePushAndInit_Ex gives it), bound by the
// interpreter's initialize_locals - so a callee with defaults, *args or **kwargs of its own is bound as the
// interpreter binds it, and a wrong count is its TypeError - and is evaluated as any frame we push is. The window
// is not touched: its contract with the generated code is the general path's.
static const Py_ssize_t PAAL_EX_ARGS = 8;

static PyObject *
paal_call_function_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *slots)
{
    PyObject *func = PyStackRef_AsPyObjectBorrow(slots[0]);
    PyObject *callargs = PyStackRef_AsPyObjectBorrow(slots[2]);
    PyObject *kwargs = PyStackRef_IsNull(slots[3]) ? nullptr : PyStackRef_AsPyObjectBorrow(slots[3]);

    PyObject *const *items = nullptr;
    Py_ssize_t nargs = -1;
    if (PyTuple_CheckExact(callargs)) {
        Py_ssize_t sz = PyTuple_GET_SIZE(callargs);
        if (sz <= PAAL_EX_ARGS) {
            items = _PyTuple_ITEMS(callargs);
            nargs = sz;
        }
    }
    else if (PyList_CheckExact(callargs) &&
            _Py_IsOwnedByCurrentThread(callargs) && !_PyObject_GC_IS_SHARED(callargs)) {
        Py_ssize_t sz = PyList_GET_SIZE(callargs);
        if (sz <= PAAL_EX_ARGS) {
            items = _PyList_ITEMS(callargs);
            nargs = sz;
        }
    }
    if (nargs >= 0 &&
            (kwargs == nullptr || (PyDict_CheckExact(kwargs) && PyDict_GET_SIZE(kwargs) == 0))) {
        PyObject *target = func;
        PyObject *self = nullptr;
        if (Py_TYPE(func) == &PyMethod_Type) {
            target = reinterpret_cast<PyMethodObject *>(func)->im_func;
            self = reinterpret_cast<PyMethodObject *>(func)->im_self;
        }
        if (Py_TYPE(target) == &PyFunction_Type && paal_function_is_plain(target)) {
            PyCodeObject *code = reinterpret_cast<PyCodeObject *>(
                reinterpret_cast<PyFunctionObject *>(target)->func_code);
            if ((code->co_flags & CO_OPTIMIZED) != 0) {
                _PyStackRef args[PAAL_EX_ARGS + 1];
                Py_ssize_t n = 0;
                if (self != nullptr) {
                    args[n++] = PyStackRef_FromPyObjectNew(self);
                }
                for (Py_ssize_t i = 0; i < nargs; i++) {
                    args[n++] = PyStackRef_FromPyObjectNew(items[i]);
                }
                if ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS)) == 0 && code->co_kwonlyargcount == 0 &&
                        code->co_argcount == n && _PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
                    _PyInterpreterFrame *callee = paal_frame_push(
                        tstate, PyStackRef_FromPyObjectNew(target), code, code->co_framesize, code->co_nlocalsplus,
                        static_cast<int>(n), caller);
                    for (Py_ssize_t i = 0; i < n; i++) {
                        callee->localsplus[i] = args[i];
                    }
                    return paal_rt_eval_pushed_frame(tstate, callee);
                }
                _PyInterpreterFrame *callee = _PyEvalFramePushAndInit(
                    tstate, PyStackRef_FromPyObjectNew(target), nullptr, args, static_cast<size_t>(n), nullptr,
                    caller);
                if (callee == nullptr) {
                    return nullptr;  // (every reference taken above was consumed)
                }
                return paal_rt_eval_pushed_frame(tstate, callee);
            }
        }
    }

    PyObject *tuple = nullptr;
    if (!PyTuple_CheckExact(callargs)) {
        if (_Py_Check_ArgsIterable(tstate, func, callargs) < 0) {  // ceval's "argument after * must be iterable" rewrite
            return nullptr;
        }
        tuple = PySequence_Tuple(callargs);
        if (tuple == nullptr) {
            return nullptr;
        }
        callargs = tuple;  // a local owned tuple; the original non-tuple callargs stays on the stack, closed as usual
    }

    PyObject *res = PyObject_Call(func, callargs, kwargs);
    Py_XDECREF(tuple);
    return res;
}


PyObject *
paal_helpers_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window)
{
    return paal_call_function_ex(tstate, caller, window);
}


static _PyStackRef
paal_small_int(uint32_t oparg)
{
    PyObject *obj = (PyObject *)&_PyLong_SMALL_INTS[_PY_NSMALLNEGINTS + oparg];
    return PyStackRef_FromPyObjectImmortal(obj);
}


// LOAD_SPECIAL (`with`'s __enter__ / __exit__ lookup): _INSERT_NULL + _LOAD_SPECIAL, transcribed. The generated code has
// already moved self up a slot and put a NULL below it (method_and_self = [NULL, self]); this resolves the special method
// on the type in place - [method, self] for a method descriptor, [bound, NULL] otherwise - exactly as ceval. Returns 1,
// or -1 with an exception set (the interpreter's TypeError when the method is missing). docs/41.
static int
paal_load_special(PyThreadState *tstate, _PyStackRef *method_and_self, int oparg)
{
    PyObject *name = _Py_SpecialMethods[oparg].name;
    int err = _PyObject_LookupSpecialMethod(name, method_and_self);
    if (err <= 0) {
        if (err == 0) {
            PyObject *owner = PyStackRef_AsPyObjectBorrow(method_and_self[1]);
            const char *errfmt = _PyEval_SpecialMethodCanSuggest(owner, oparg)
                ? _Py_SpecialMethods[oparg].error_suggestion
                : _Py_SpecialMethods[oparg].error;
            _PyErr_Format(tstate, PyExc_TypeError, errfmt, owner);
        }
        return -1;
    }
    return 1;
}


// WITH_EXCEPT_START, transcribed: call the context manager's __exit__(type, value, traceback) for the exception being
// handled. `window` is its five inputs: exit_func, exit_self (or NULL), lasti, the previous exception, the exception.
// Returns __exit__'s result (new reference) or NULL with an exception set. docs/41.
static PyObject *
paal_with_except_start(_PyStackRef *window)
{
    PyObject *val_o = PyStackRef_AsPyObjectBorrow(window[4]);
    PyObject *exit_func_o = PyStackRef_AsPyObjectBorrow(window[0]);
    PyObject *exc = PyExceptionInstance_Class(val_o);
    PyObject *original_tb = PyException_GetTraceback(val_o);
    PyObject *tb = original_tb != nullptr ? original_tb : Py_None;
    PyObject *stack[5] = {nullptr, PyStackRef_AsPyObjectBorrow(window[1]), exc, val_o, tb};
    int has_self = !PyStackRef_IsNull(window[1]);
    PyObject *res_o = PyObject_Vectorcall(
        exit_func_o, stack + 2 - has_self, static_cast<size_t>(3 + has_self) | PY_VECTORCALL_ARGUMENTS_OFFSET, nullptr);
    Py_XDECREF(original_tb);
    return res_o;
}


// Record this frame in the raised exception's traceback - ceval's `error:` label, which every exception raised in (or
// propagating into) a frame passes through before the handler search (docs/41). Not for a re-raise (RERAISE, a bare
// `raise`), which ceval routes past it. The line comes from frame->instr_ptr, current at every may-error point.
//
// On return an exception is set, whatever happened here: the landing pad takes "the raised exception" next and pushes
// it for the handler, and a NULL there is a segfault in PUSH_EXC_INFO. Two ways there was none (docs/68):
//  - the frame object could not be allocated. _PyFrame_MakeAndSetFrameObject then drops the exception being raised and
//    leaves the allocation's MemoryError, which is what ceval unwinds with - but PyThreadState_GetFrame, the exported
//    way to the frame object, clears that as well. CPython's test_bytes and test_str raise in a `with` block while
//    every allocation fails (_testcapi.set_nomemory), and died here once their functions were compiled;
//  - an error return with no exception set: ceval's `error:` begins by making that a SystemError, and so does this.
static void
paal_traceback_here(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    (void)frame;  // == tstate->current_frame while native code runs
    if (!PyErr_Occurred()) {
        PyErr_SetString(PyExc_SystemError, "error return without exception set");
    }
    PyFrameObject *frame_obj = PyThreadState_GetFrame(tstate);
    if (frame_obj != nullptr) {
        (void)PyTraceBack_Here(frame_obj);
        Py_DECREF(frame_obj);
    }
    if (!PyErr_Occurred()) {
        PyErr_NoMemory();
    }
}


// The eval-breaker check the interpreter runs on every backedge (the _CHECK_PERIODIC half of JUMP_BACKWARD): report a
// QSBR quiescent state so free-threaded memory reclamation can make progress in tight loops, then service pending work
// (signals/KeyboardInterrupt, GIL requests, async exceptions, pending calls) if the breaker is armed. The generated code
// calls it only when work is pending, the instrumentation version moved, or a countdown expires (docs/40, 41). Returns 0
// when _Py_HandlePending set an exception (the error path), 2 when monitoring now wants this frame's events - a debugger
// or tool attached while the loop ran (the generated code then deopts to the interpreter), else 1.
static intptr_t
paal_check_periodic(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    _Py_qsbr_quiescent_state(reinterpret_cast<_PyThreadStateImpl *>(tstate)->qsbr);
    if (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) {
        if (_Py_HandlePending(tstate) != 0) {
            return 0;
        }
    }
    return paal_rt_frame_wants_interpreter(tstate, frame) ? 2 : 1;
}


// The same after a call (docs/72), where ceval's CALL ends with its _CHECK_PERIODIC: for the frame that is running,
// which is the thread's current one - not passed, so that the generated code's passes know this call writes nothing
// in it (a call handed the frame may have moved its stackpointer, and what was known of its slots ends there).
static intptr_t
paal_check_pending(PyThreadState *tstate)
{
    return paal_check_periodic(tstate, tstate->current_frame);
}


// The slow half of _Py_TryIncrefCompareStackRef, for the attribute inline cache (docs/39): the generated code handles a
// deferred, immortal or owned-by-this-thread value inline; anything else lands here - an atomic shared-count increment
// that must then re-check the slot still holds `op` (another thread may have replaced, and freed, it). Returns the new
// stackref's bits, or 0 if the value moved (the generated code then takes the generic path).
static uintptr_t
paal_try_incref_compare(PyObject **src, PyObject *op)
{
    _PyStackRef out;
    if (!_Py_TryIncrefCompareStackRef(src, op, &out)) {
        return 0;
    }
    return out.bits;
}


// The strong variant (docs/40), for values held where the GC's frame scan cannot see them - an inlined body's scratch
// frame and registers: always an owned reference, so a deferred object is incref'd rather than pushed tagged (a tagged
// reference to it is only kept alive by being on a frame's visible stack). _Py_TryIncrefCompare: the shared-count
// increment plus the re-check that `src` still holds `op`. Returns op (owned), or 0 if the value moved.
static PyObject *
paal_try_incref_compare_strong(PyObject **src, PyObject *op)
{
    return _Py_TryIncrefCompare(src, op) ? op : nullptr;
}


static int
paal_rt_set_helper_addr(PyObject *dict, const char *name, uintptr_t addr)
{
    PyObject *value = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
    if (value == nullptr) {
        return -1;
    }

    int result = PyDict_SetItemString(dict, name, value);
    Py_DECREF(value);
    return result;
}


// A NamedTuple constructed directly (docs/45): what calling the class does - type_call, the generated
// `__new__ = lambda _cls, a, b: _tuple_new(_cls, (a, b))`, tuple.__new__'s tuple_subtype_new, object_init accepting
// the arguments - without the Python frame or the intermediate tuple. The generated code has guarded the class itself
// and its version (so its __new__ is still `new_fn`); here: the function still runs `new_code`, monitoring does not
// want that code's events, and its private namespace still maps _tuple_new to tuple.__new__ (read through `cell`, as
// a global load reads - keys version, entry, value pointer; no lookup, no Python). Any of those failing, or the cell
// not yet filled, is PAAL_NOT_HANDLED: the ordinary call. Then tuple_subtype_new's own steps. The arguments are
// borrowed.
static PyObject *
paal_new_tuple_record(
    PyThreadState *tstate,
    PyTypeObject *tp,
    _PyStackRef *args,
    Py_ssize_t n,
    PyFunctionObject *new_fn,
    PyObject *new_code,
    PaalGlobalCell *cell)
{
    if (new_fn->func_code != new_code || !PyDict_CheckExact(new_fn->func_globals) ||
            !paal_function_is_plain(reinterpret_cast<PyObject *>(new_fn)) ||
            paal_rt_code_monitored(tstate->interp, reinterpret_cast<PyCodeObject *>(new_code))) {
        return PAAL_NOT_HANDLED;
    }
    PyDictObject *ns = reinterpret_cast<PyDictObject *>(new_fn->func_globals);
    PyDictKeysObject *keys = static_cast<PyDictKeysObject *>(_Py_atomic_load_ptr_acquire(&ns->ma_keys));
    uint32_t version = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
    uint64_t guard = _Py_atomic_load_uint64_relaxed(&cell->guard);
    uint64_t entry = _Py_atomic_load_uint64_relaxed(&cell->entry);
    if (guard == 0 || (guard >> 32) != version || (entry >> 32) != version || (guard & 0xffffffff) != 0 ||
            !_PyObject_GC_IS_SHARED(ns)) {
        paal_global_cell_fill(ns, paal_str_tuple_new, cell);  // (no Python: str-keyed tables only)
        keys = static_cast<PyDictKeysObject *>(_Py_atomic_load_ptr_acquire(&ns->ma_keys));
        version = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
        guard = _Py_atomic_load_uint64_relaxed(&cell->guard);
        entry = _Py_atomic_load_uint64_relaxed(&cell->entry);
        if (guard == 0 || (guard >> 32) != version || (entry >> 32) != version || (guard & 0xffffffff) != 0 ||
                !_PyObject_GC_IS_SHARED(ns)) {
            return PAAL_NOT_HANDLED;
        }
    }
    PyObject *value = static_cast<PyObject *>(_Py_atomic_load_ptr_relaxed(
        reinterpret_cast<PyObject **>(reinterpret_cast<char *>(keys) + (entry & 0xffffffff))));
    if (value != paal_tuple_new_builtin) {  // (a pointer compare: nothing is dereferenced)
        return PAAL_NOT_HANDLED;
    }
    PyObject *obj = tp->tp_alloc(tp, n);
    if (obj == nullptr) {
        return nullptr;
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        PyTuple_SET_ITEM(obj, i, PyStackRef_AsPyObjectNew(args[i]));
    }
    _PyTuple_RESET_HASH_CACHE(obj);
    if (!_PyObject_GC_IS_TRACKED(obj)) {  // (PyType_GenericAlloc tracks already)
        _PyObject_GC_TRACK(obj);
    }
    return obj;
}


// A dataclass constructed directly (docs/45): object_new's allocation, then what its generated __init__ does - each
// field stored as PyObject_GenericSetAttr would store it in a fresh instance, planned per field as two words:
// `stores[2i]` the byte offset << 2, bit 0 set for a __slots__ member (clear: an inline value, then entered in the
// values' insertion order, as _PyObject_StoreInstanceAttribute does), bit 1 set for a constant; `stores[2i + 1]` the
// argument's index, or the constant itself (pinned by the code that holds it). The object is fresh - visible to no
// other thread - so no lock. The generated code has guarded the class and its version (so its __init__ is still `init_fn`); here: the
// function still runs `init_code`, monitoring does not want that code's events, and - the frozen form, which stores
// through `object.__setattr__` read from a closure cell - the cell still holds object. Any of those failing is
// PAAL_NOT_HANDLED: the ordinary call. The arguments are borrowed.
static PyObject *
paal_new_dataclass(
    PyThreadState *tstate,
    PyTypeObject *tp,
    _PyStackRef *args,
    Py_ssize_t n,
    const int64_t *stores,
    PyFunctionObject *init_fn,
    PyObject *init_code,
    PyObject *cell)
{
    uintptr_t cell_bits = reinterpret_cast<uintptr_t>(cell);
    PyObject *cell_obj = reinterpret_cast<PyObject *>(cell_bits & ~uintptr_t{1});
    PyObject *want_cell = (cell_bits & 1)
        ? static_cast<PyObject *>(_Py_atomic_load_ptr_relaxed(&paal_object_setattr))
        : reinterpret_cast<PyObject *>(&PyBaseObject_Type);
    if (init_fn->func_code != init_code || !paal_function_is_plain(reinterpret_cast<PyObject *>(init_fn)) ||
            paal_rt_code_monitored(tstate->interp, reinterpret_cast<PyCodeObject *>(init_code)) ||
            (cell_obj != nullptr &&  // (a pointer compare: the content is not dereferenced)
             (want_cell == nullptr ||
              _Py_atomic_load_ptr_relaxed(&reinterpret_cast<PyCellObject *>(cell_obj)->ob_ref) != want_cell))) {
        return PAAL_NOT_HANDLED;
    }
    PyObject *obj = tp->tp_alloc(tp, 0);
    if (obj == nullptr) {
        return nullptr;
    }
    PyDictValues *values = (tp->tp_flags & Py_TPFLAGS_INLINE_VALUES) ? _PyObject_InlineValues(obj) : nullptr;
    for (Py_ssize_t i = 0; i < n; i++) {
        int64_t e = stores[2 * i];
        int64_t source = stores[2 * i + 1];
        PyObject **slot = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(obj) + (e >> 2));
        PyObject *value = (e & 2) ? Py_NewRef(reinterpret_cast<PyObject *>(source)) : PyStackRef_AsPyObjectNew(args[source]);
        FT_ATOMIC_STORE_PTR_RELEASE(*slot, value);
        if (!(e & 1)) {
            _PyDictValues_AddToInsertionOrder(values, slot - values->values);
        }
    }
    return obj;
}


PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (paal_setattr_probe_init() < 0) {
        return nullptr;
    }

    PyObject *dict = PyDict_New();
    if (dict == nullptr) {
        return nullptr;
    }

    struct HelperEntry {
        const char *name;
        uintptr_t addr;
    };
#define H(name, sym) {name, reinterpret_cast<uintptr_t>(sym)}
    static const HelperEntry entries[] = {
        // Low-level unit-test helpers
        H("return_42", paal_helper_return_42),
        H("incref", paal_helper_incref),
        H("decref", paal_helper_decref),
        H("binary_add", paal_helper_binary_add),
        H("load_fast_newref", paal_helper_load_fast_newref),
        H("load_const_newref", paal_helper_load_const_newref),
        H("code_state_matches_frame", paal_helper_code_state_matches_frame),

        // Stackrefs, refcounts & weakrefs
        H("paal_sr_dup", paal_sr_dup),
        H("paal_sr_new", paal_sr_new),
        H("paal_sr_xnew", paal_sr_xnew),
        H("paal_sr_close", paal_sr_close),
        H("paal_sr_xclose", paal_sr_xclose),
        H("paal_sr_as_object_steal", paal_sr_as_object_steal),
        H("paal_close_shared_quiet", paal_close_shared_quiet),
        H("paal_close_sr_check_nofin", paal_close_sr_check_nofin),
        H("paal_close_slots", paal_close_slots),
        H("paal_try_incref_compare", paal_try_incref_compare),
        H("paal_try_incref_compare_strong", paal_try_incref_compare_strong),
        H("paal_weakref_call", paal_weakref_call),
        H("paal_weakref_new", paal_weakref_new),

        // HIR direct entries, spliced-callee frames & profiling probes
        H("paal_hir_push_callee", paal_hir_push_callee),
        H("paal_hir_leave_callee", paal_hir_leave_callee),
        H("paal_hir_own_pushed", paal_hir_own_pushed),
        H("paal_hir_finish_pushed", paal_hir_finish_pushed),
        H("paal_hir_note_resume", paal_hir_note_resume),
        H("paal_hir_direct_deopt", paal_hir_direct_deopt),
        H("paal_hir_direct_leave", paal_hir_direct_leave),
        H("paal_hir_gen_ended", paal_hir_gen_ended),
        H("paal_hir_send_ended", paal_hir_send_ended),
        H("paal_profile_seen", paal_profile_seen),
        H("paal_profile_seen_six", paal_profile_seen_six),
        H("paal_profile_callee", paal_profile_callee),
        H("paal_profile_owner", paal_profile_owner),

        // Calls & record constructors
        H("paal_call", paal_call),
        H("paal_call_vectorcall", paal_call_vectorcall),
        H("paal_call_py", paal_rt_call_py),
        H("paal_call_kw_py", paal_rt_call_kw_py),
        H("paal_call_function_ex", paal_call_function_ex),
        H("paal_rt_call_vec", paal_rt_call_vec),
        H("paal_rt_call_ex", paal_rt_call_ex),
        H("paal_rt_call_map_ctor", paal_rt_call_map_ctor),
        H("paal_call_known", paal_call_known),
        H("paal_call_known_defaults", paal_call_known_defaults),
        H("paal_call_bound", paal_call_bound),
        H("paal_call_getter", paal_call_getter),
        H("paal_make_gen1", paal_make_gen1),
        H("paal_resolve_method", paal_resolve_method),
        H("paal_str_slice", paal_str_slice),
        H("paal_init_non_none_error", paal_init_non_none_error),
        H("paal_alloc_instance", paal_alloc_instance),
        H("paal_new_tuple_record", paal_new_tuple_record),
        H("paal_new_dataclass", paal_new_dataclass),

        // Attributes, globals, scopes & imports
        H("paal_getattr", paal_getattr),
        H("paal_getattr_site", paal_getattr_site),
        H("paal_load_class", paal_load_class),
        H("paal_load_super_attr", paal_load_super_attr),
        H("paal_load_special", paal_load_special),
        H("paal_load_managed_dict", paal_load_managed_dict),
        H("paal_managed_dict_lacks", paal_managed_dict_lacks),
        H("paal_store_attr_values", paal_store_attr_values),
        H("paal_store_attr_values_keep", paal_store_attr_values_keep),
        H("paal_store_attr_values_named", paal_store_attr_values_named),
        H("paal_store_attr_values_keep_named", paal_store_attr_values_keep_named),
        H("paal_store_attr_values_fresh", paal_store_attr_values_fresh),
        H("paal_store_attr_slot", paal_store_attr_slot),
        H("paal_store_attr_slot_keep", paal_store_attr_slot_keep),
        H("paal_load_global", paal_load_global),
        H("paal_store_global", paal_store_global),
        H("paal_global_watch_refill_in", paal_global_watch_refill_in),
        H("paal_load_name", paal_load_name),
        H("paal_store_name", paal_store_name),
        H("paal_delete_name", paal_delete_name),
        H("paal_load_locals", paal_load_locals),
        H("paal_load_from_dict_or_globals", paal_load_from_dict_or_globals),
        H("paal_load_from_dict_or_deref", paal_load_from_dict_or_deref),
        H("paal_unbound_local", paal_unbound_local),
        H("paal_frame_const", paal_frame_const),
        H("paal_frame_name", paal_frame_name),
        H("paal_make_cell", paal_make_cell),
        H("paal_copy_free_vars", paal_copy_free_vars),
        H("paal_load_deref", paal_load_deref),
        H("paal_store_deref", paal_store_deref),
        H("paal_make_function", paal_make_function),
        H("paal_set_function_attribute", paal_set_function_attribute),
        H("paal_import_name", paal_import_name),
        H("paal_import_from", paal_import_from),

        // Containers, indexing, dicts, membership, strings & numbers
        H("PyList_New", PyList_New),
        H("PyDict_New", PyDict_New),
        H("paal_build_list", paal_build_list),
        H("paal_build_tuple", paal_build_tuple),
        H("paal_build_set", paal_build_set),
        H("paal_build_map", paal_build_map),
        H("paal_build_slice_obj", paal_build_slice_obj),
        H("paal_build_string", paal_build_string),
        H("paal_make_tuple_steal", paal_make_tuple_steal),
        H("paal_make_tuple1_steal", paal_make_tuple1_steal),
        H("paal_make_tuple2_steal", paal_make_tuple2_steal),
        H("paal_make_tuple3_steal", paal_make_tuple3_steal),
        H("paal_make_seq_iter_steal", paal_make_seq_iter_steal),
        H("paal_make_enum_iter_steal", paal_make_enum_iter_steal),
        H("paal_make_range_iter", paal_make_range_iter),
        H("paal_make_rev_iter_steal", paal_make_rev_iter_steal),
        H("paal_list_viter_next", paal_list_viter_next),
        H("paal_make_list_steal", paal_make_list_steal),
        H("paal_list_append_steal", paal_list_append_steal),
        H("paal_list_extend_seq", paal_list_extend_seq),
        H("paal_setitem", paal_setitem),
        H("paal_list_extend", paal_list_extend),
        H("paal_set_add", paal_set_add),
        H("paal_set_update", paal_set_update),
        H("paal_dict_update", paal_dict_update),
        H("paal_dict_merge", paal_dict_merge),
        H("paal_unpack_sequence", paal_unpack_sequence),
        H("paal_unpack_list", paal_unpack_list),
        H("paal_tuple_item", paal_tuple_item),
        H("paal_list_item", paal_list_item),
        H("paal_str_item", paal_str_item),
        H("paal_bytes_item", paal_bytes_item),
        H("paal_array_get_double", paal_array_get_double),
        H("paal_array_set_double", paal_array_set_double),
        H("paal_array_get_int", paal_array_get_int),
        H("paal_array_set_int", paal_array_set_int),
        H("paal_int_bitop", paal_int_bitop),
        H("paal_int_arith", paal_int_arith),
        H("paal_int_unary", paal_int_unary),
        H("paal_int_cmp", paal_int_cmp),
        H("paal_int_bit_length", paal_int_bit_length),
        H("paal_int_bit_count", paal_int_bit_count),
        H("paal_i64_bit_length", paal_i64_bit_length),
        H("paal_i64_bit_count", paal_i64_bit_count),
        H("paal_is_plain_int_index", paal_is_plain_int_index),
        H("paal_list_slice", paal_list_slice),
        H("paal_list_repeat", paal_list_repeat),
        H("paal_set_add_pure", paal_set_add_pure),
        H("paal_set_discard_pure", paal_set_discard_pure),
        H("paal_set_binop_pure", paal_set_binop_pure),
        H("paal_set_isdisjoint_pure", paal_set_isdisjoint_pure),
        H("paal_bytes_concat", paal_bytes_concat),
        H("paal_bytes_eq", paal_bytes_eq),
        H("paal_tuple_eq", paal_tuple_eq),
        H("paal_tuple2_eq", paal_tuple2_eq),
        H("PyObject_SetItem", PyObject_SetItem),
        H("paal_store_subscr_list_int", paal_store_subscr_list_int),
        H("paal_store_subscr_list_int_keep", paal_store_subscr_list_int_keep),
        H("paal_store_subscr_dict_pure_keep", paal_store_subscr_dict_pure_keep),
        H("paal_binary_slice", paal_binary_slice),
        H("paal_store_slice", paal_store_slice),
        H("paal_fast_len", paal_fast_len),
        H("paal_deque_len", paal_deque_len),
        H("paal_dict_get_exact", paal_dict_get_exact),
        H("paal_dict_get_status", paal_dict_get_status),
        H("paal_dict_get_default_exact", paal_dict_get_default_exact),
        H("paal_dict_pop_pure", paal_dict_pop_pure),
        H("paal_contains_dict_exact", paal_contains_dict_exact),
        H("paal_contains_str", paal_contains_str),
        H("paal_contains_frozenset_pure", paal_contains_frozenset_pure),
        H("paal_contains_pure", paal_contains_pure),
        H("paal_isinstance", paal_isinstance),
        H("paal_isinstance_remembered", paal_isinstance_remembered),
        H("paal_isinstance_site", paal_isinstance_site),
        H("paal_isinstance_site4", paal_isinstance_site4),
        H("paal_isinstance_abc_site", paal_isinstance_abc_site),
        H("paal_issubclass", paal_issubclass),
        H("paal_issubclass_remembered", paal_issubclass_remembered),
        H("paal_local_int", paal_local_int),
        H("paal_local_float", paal_local_float),
        H("paal_float_pow", paal_float_pow),
        H("paal_small_int", paal_small_int),
        H("paal_unary_not", paal_unary_not),
        H("paal_format_simple", paal_format_simple),
        H("paal_convert_value", paal_convert_value),
        H("paal_common_constant", paal_common_constant),
        H("paal_call_intrinsic_1", paal_call_intrinsic_1),

        // Iteration, generators, exceptions & periodic checks
        H("paal_for_iter", paal_for_iter),
        H("paal_get_yield_from_iter", paal_get_yield_from_iter),
        H("paal_send", paal_send),
        H("paal_get_awaitable", paal_get_awaitable),
        H("paal_get_aiter", paal_get_aiter),
        H("paal_get_anext", paal_get_anext),
        H("paal_end_async_for", paal_end_async_for),
        H("paal_with_except_start", paal_with_except_start),
        H("paal_traceback_here", paal_traceback_here),
        H("paal_err_occurred", paal_err_occurred),
        H("paal_raise", paal_raise),
        H("paal_push_exc_info", paal_push_exc_info),
        H("paal_exc_info_value", paal_exc_info_value),
        H("paal_check_exc_match", paal_check_exc_match),
        H("paal_pop_except", paal_pop_except),
        H("paal_check_periodic", paal_check_periodic),
        H("paal_check_pending", paal_check_pending),
    };
#undef H

    // NB: raw exported CPython symbols the generated code calls directly (PyObject_Format, PyNumber_Negative,
    // PyObject_GetIter, the _PyEval_BinaryOps dispatch table, ...) are NOT registered here - paal.symbols resolves
    // them via ctypes.pythonapi at compile time. The helper table holds only our own `paal_*` runtime shims.
    for (const HelperEntry &e : entries) {
        if (paal_rt_set_helper_addr(dict, e.name, e.addr) < 0) {
            Py_DECREF(dict);
            return nullptr;
        }
    }

    return dict;
}
