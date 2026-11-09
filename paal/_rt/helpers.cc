#include <unistd.h>

#include "helpers.hh"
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
#include "internal/pycore_list.h"            // _PyList_Extend (LIST_EXTEND)
#include "internal/pycore_opcode_utils.h"    // MAKE_FUNCTION_ANNOTATE (SET_FUNCTION_ATTRIBUTE)
#include "internal/pycore_pyerrors.h"        // _PyErr_ExceptionMatches / _PyErr_Format / _PyErr_Clear (spread error rewrites)
#include "internal/pycore_setobject.h"       // _PySet_Update (SET_UPDATE)
#include "internal/pycore_qsbr.h"            // _Py_qsbr_quiescent_state
#include "internal/pycore_stackref.h"        // _PyStackRef and its ops
#include "internal/pycore_tstate.h"          // _PyThreadStateImpl (for the qsbr handle)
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


//
// Baseline-tier primitives. The JIT owns the operand stack (loads/stores against frame->localsplus in its own IR) and
// the control flow; these are the small, fixed set of leaves it calls: the _PyStackRef refcount/tag ops (too hairy to
// inline as IR under free-threaded biased refcounting), localsplus/stackpointer access, and a couple of value leaves.
// _PyStackRef is a one-word struct, so it is passed/returned in a register - ABI-compatible with the JIT treating it
// as a 64-bit value.
//


static _PyStackRef
paal_sr_dup(_PyStackRef ref)
{
    return PyStackRef_DUP(ref);
}


static _PyStackRef
paal_sr_borrow(_PyStackRef ref)
{
    return PyStackRef_Borrow(ref);
}


static _PyStackRef
paal_sr_new(PyObject *obj)
{
    return PyStackRef_FromPyObjectNew(obj);
}


static _PyStackRef
paal_sr_steal(PyObject *obj)
{
    return PyStackRef_FromPyObjectSteal(obj);
}


static void
paal_sr_close(_PyStackRef ref)
{
    PyStackRef_CLOSE(ref);
}


static _PyStackRef
paal_sr_null()
{
    return PyStackRef_NULL;
}


static void
paal_sr_xclose(_PyStackRef ref)
{
    PyStackRef_XCLOSE(ref);
}


static PyObject *
paal_sr_as_object_borrow(_PyStackRef ref)
{
    return PyStackRef_AsPyObjectBorrow(ref);
}


static PyObject *
paal_sr_as_object_steal(_PyStackRef ref)
{
    return PyStackRef_AsPyObjectSteal(ref);
}


// The observed object's type, borrowed. Used only by feedback instrumentation to record a type identity into the
// per-code feedback buffer: it touches no refcount and runs no Python (a plain field read), so it needs no safepoint.
// The stored pointer is borrowed - valid while the observed object is alive; builtin types are immortal.
static PyObject *
paal_type(PyObject *o)
{
    return reinterpret_cast<PyObject *>(Py_TYPE(o));
}


static int
paal_sr_is_null(_PyStackRef ref)
{
    return PyStackRef_IsNull(ref);
}


static int
paal_sr_is_false(_PyStackRef ref)
{
    return PyStackRef_IsFalse(ref);
}


static int
paal_sr_is_true(_PyStackRef ref)
{
    return PyStackRef_IsTrue(ref);
}


static _PyStackRef *
paal_localsplus(_PyInterpreterFrame *frame)
{
    return _PyFrame_GetLocalsArray(frame);
}


static void
paal_set_stacktop(_PyInterpreterFrame *frame, int64_t n)
{
    _PyFrame_SetStackPointer(frame, _PyFrame_GetLocalsArray(frame) + n);
}


// Point frame->instr_ptr at the bytecode instruction at `offset` (a byte offset). f_lineno/f_lasti and traceback line
// numbers all derive from instr_ptr - bytecode_base, so the JIT calls this at every may-error point to keep the frame
// honest about where it is when a helper raises (or when a callee introspects it). _PyFrame_GetBytecode resolves the
// frame's own (thread-local, under free-threading) bytecode copy.
static void
paal_set_instr_ptr(_PyInterpreterFrame *frame, uint32_t offset)
{
    frame->instr_ptr = _PyFrame_GetBytecode(frame) + offset / sizeof(_Py_CODEUNIT);
}


// LOAD_FAST_CHECK / DELETE_FAST hit an unbound local: raise UnboundLocalError naming localsplus[oparg], exactly as the
// interpreter does. The name lives in the code object (co_localsplusnames) and the formatting is interpreter-internal,
// so this is a shim; the message string matches CPython's UNBOUNDLOCAL_ERROR_MSG (not exported).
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


// POP_JUMP_IF_NONE / POP_JUMP_IF_NOT_NONE: is the value the None singleton? 0/1 words for the branch flag.
static int
paal_sr_is_none(_PyStackRef ref)
{
    return PyStackRef_IsNone(ref);
}


static int
paal_sr_is_not_none(_PyStackRef ref)
{
    return !PyStackRef_IsNone(ref);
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
static PyObject *
paal_load_deref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg)
{
    PyObject *cell = PyStackRef_AsPyObjectBorrow(_PyFrame_GetLocalsArray(frame)[oparg]);
    PyObject *value = PyCell_Get(cell);  // new ref, or NULL (empty) with no exception set
    if (value == nullptr) {
        PyObject *name = PyTuple_GetItem(_PyFrame_GetCode(frame)->co_localsplusnames, oparg);
        _PyEval_FormatExcCheckArg(
            tstate, PyExc_NameError,
            "cannot access free variable '%s' where it is not associated with a value in enclosing scope", name);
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


// Plan the cell from the live dicts, as specialize.c's specialize_load_global_lock_held does: under both dicts'
// critical sections, find the name in globals (the module form) or, absent there, in builtins (the builtin form), and
// take each keys version - with the name absent from globals for the builtin form, so adding it there (which resets
// globals' version) makes the cell miss. Only combined unicode tables: a split or general table is never planned.
static void
paal_global_cell_fill(PyDictObject *globals, PyDictObject *builtins, PyObject *name, PaalGlobalCell *cell)
{
    PyInterpreterState *interp = PyInterpreterState_Get();
    uint64_t guard = 0;
    uint64_t entry = 0;
    Py_BEGIN_CRITICAL_SECTION2(reinterpret_cast<PyObject *>(globals), reinterpret_cast<PyObject *>(builtins));
    PyDictKeysObject *gk = globals->ma_keys;
    if (gk->dk_kind == DICT_KEYS_UNICODE) {
        Py_ssize_t ix = paal_unicode_keys_index(gk, name);
        if (ix >= 0) {
            uint64_t gv = paal_rt_dict_keys_version(interp, globals);
            if (gv != 0) {
                guard = gv << 32;
                entry = (gv << 32) | paal_unicode_entry_offset(gk, ix);
            }
        } else if (globals != builtins && builtins->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
            PyDictKeysObject *bk = builtins->ma_keys;
            Py_ssize_t bix = paal_unicode_keys_index(bk, name);
            if (bix >= 0) {
                uint64_t gv = paal_rt_dict_keys_version(interp, globals);
                uint64_t bv = paal_rt_dict_keys_version(interp, builtins);
                if (gv != 0 && bv != 0) {
                    guard = (gv << 32) | bv;
                    entry = (bv << 32) | paal_unicode_entry_offset(bk, bix);
                }
            }
        }
    }
    Py_END_CRITICAL_SECTION2();
    PyErr_Clear();  // the scan's hash/compare of two str cannot fail, but never leak an error from it
    if (guard != 0) {
        _Py_atomic_store_uint64_relaxed(&cell->entry, entry);
        _Py_atomic_store_uint64_relaxed(&cell->guard, guard);
    }
}


// LOAD_GLOBAL's cache miss: (re)fill the cell - throttled with exponential backoff, so a site whose dicts keep
// changing under it (two globals dicts alternating, a module adding names in a loop) costs at most an occasional scan -
// then the ordinary load, exactly paal_load_global's. Returns the value's stackref bits, or 0 with NameError set.
static uintptr_t
paal_load_global_cached(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg, PaalGlobalCell *cell)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    PyObject *name = PyTuple_GET_ITEM(code->co_names, oparg >> 1);
    if (PyDict_CheckExact(frame->f_globals) && PyDict_CheckExact(frame->f_builtins) && PyUnicode_CheckExact(name)) {
        uint64_t t = _Py_atomic_load_uint64_relaxed(&cell->throttle);
        if ((t >> 8) == 0) {
            paal_global_cell_fill(reinterpret_cast<PyDictObject *>(frame->f_globals),
                                  reinterpret_cast<PyDictObject *>(frame->f_builtins), name, cell);
            uint64_t exp = t & 0xff;
            if (exp < 12) {
                exp++;
            }
            _Py_atomic_store_uint64_relaxed(&cell->throttle, ((((uint64_t)1 << exp) - 1) << 8) | exp);
        } else {
            _Py_atomic_store_uint64_relaxed(&cell->throttle, t - 256);
        }
    }
    return paal_load_global(tstate, frame, oparg);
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
    return PyObject_GetAttr(owner, name);
}


// Like paal_getattr but taking the attribute name object directly (baked from the *callee's* co_names) rather than
// looking it up in the running frame's code - used when a method body is inlined into a caller of a different code
// object, where the frame's co_names is the caller's, not the inlined callee's.
static PyObject *
paal_getattr_name(PyObject *owner, PyObject *name)
{
    return PyObject_GetAttr(owner, name);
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


static PyObject *
paal_build_tuple(_PyStackRef *values, int oparg)
{
    PyObject *tup = PyTuple_New(oparg);
    if (tup == nullptr) {
        return nullptr;
    }
    for (int i = 0; i < oparg; i++) {
        PyTuple_SET_ITEM(tup, i, Py_NewRef(PyStackRef_AsPyObjectBorrow(values[i])));
    }
    return tup;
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
    (void)tstate;

    PyObject *iter_o = PyStackRef_AsPyObjectBorrow(iter);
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

    if (Py_TYPE(callable) == &PyFunction_Type) {
        PyCodeObject *code = reinterpret_cast<PyCodeObject *>(reinterpret_cast<PyFunctionObject *>(callable)->func_code);
        if (code->co_argcount == total_args && code->co_kwonlyargcount == 0 &&
                (code->co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) == CO_OPTIMIZED &&
                _PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
            // the callable's reference moves to f_funcobj, each argument's to the callee's local
            _PyInterpreterFrame *callee = _PyFrame_PushUnchecked(tstate, window[0], total_args, caller);
            for (int i = 0; i < total_args; i++) {
                callee->localsplus[i] = args[i];
            }
            // the window now belongs to the callee: drop it from the caller's visible stack before anything can run
            // (CPython's stack_pointer -= 2 + oparg), so no GC sees a value twice or after the callee releases it
            caller->stackpointer = window;
            return _PyEval_EvalFrame(tstate, callee, 0);
        }
    }

    PyObject *res = paal_call(tstate, window, oparg);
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


// LOAD_SUPER_ATTR: super().attr / super().method (and the explicit super(cls, self) forms). Builds the super object -
// zero-arg super (oparg & 2 == 0, so nargs 0) introspects tstate->current_frame, which IS this jitted frame (its
// localsplus[0] is self and __class__ is a freevar cell), so it resolves exactly as the interpreter would - then reads
// co_names[oparg >> 2] off it. Owned attribute (a bound method for the LOAD_METHOD form) or NULL. The three inputs are
// left live for the generated code to close on success / teardown on error.
static PyObject *
paal_load_super_attr(
    PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg,
    PyObject *global_super, PyObject *cls, PyObject *self)
{
    (void)tstate;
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
    PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg, PyObject *fromlist, PyObject *level)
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
static PyObject *
paal_call_function_ex(PyThreadState *tstate, _PyStackRef *slots)
{
    PyObject *func = PyStackRef_AsPyObjectBorrow(slots[0]);
    PyObject *callargs = PyStackRef_AsPyObjectBorrow(slots[2]);
    PyObject *kwargs = PyStackRef_IsNull(slots[3]) ? nullptr : PyStackRef_AsPyObjectBorrow(slots[3]);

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
static void
paal_traceback_here(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    (void)frame;  // == tstate->current_frame while native code runs
    PyFrameObject *frame_obj = PyThreadState_GetFrame(tstate);
    if (frame_obj != nullptr) {
        (void)PyTraceBack_Here(frame_obj);
        Py_DECREF(frame_obj);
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


PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }

    PyObject *dict = PyDict_New();
    if (dict == nullptr) {
        return nullptr;
    }

    if (
        paal_rt_set_helper_addr(dict, "return_42", reinterpret_cast<uintptr_t>(paal_helper_return_42)) < 0 ||
        paal_rt_set_helper_addr(dict, "incref", reinterpret_cast<uintptr_t>(paal_helper_incref)) < 0 ||
        paal_rt_set_helper_addr(dict, "decref", reinterpret_cast<uintptr_t>(paal_helper_decref)) < 0 ||
        paal_rt_set_helper_addr(dict, "binary_add", reinterpret_cast<uintptr_t>(paal_helper_binary_add)) < 0 ||
        paal_rt_set_helper_addr(dict, "load_fast_newref", reinterpret_cast<uintptr_t>(paal_helper_load_fast_newref)) < 0 ||
        paal_rt_set_helper_addr(dict, "load_const_newref", reinterpret_cast<uintptr_t>(paal_helper_load_const_newref)) < 0 ||
        paal_rt_set_helper_addr(dict, "code_state_matches_frame", reinterpret_cast<uintptr_t>(paal_helper_code_state_matches_frame)) < 0 ||

        paal_rt_set_helper_addr(dict, "paal_sr_dup", reinterpret_cast<uintptr_t>(paal_sr_dup)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_borrow", reinterpret_cast<uintptr_t>(paal_sr_borrow)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_new", reinterpret_cast<uintptr_t>(paal_sr_new)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_steal", reinterpret_cast<uintptr_t>(paal_sr_steal)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_close", reinterpret_cast<uintptr_t>(paal_sr_close)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_null", reinterpret_cast<uintptr_t>(paal_sr_null)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_load_global", reinterpret_cast<uintptr_t>(paal_load_global)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_call_py", reinterpret_cast<uintptr_t>(paal_call_py)) < 0 ||
        paal_rt_set_helper_addr(
            dict, "paal_load_global_cached", reinterpret_cast<uintptr_t>(paal_load_global_cached)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_load_name", reinterpret_cast<uintptr_t>(paal_load_name)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_store_name", reinterpret_cast<uintptr_t>(paal_store_name)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_delete_name", reinterpret_cast<uintptr_t>(paal_delete_name)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_load_locals", reinterpret_cast<uintptr_t>(paal_load_locals)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_load_from_dict_or_globals", reinterpret_cast<uintptr_t>(paal_load_from_dict_or_globals)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_load_from_dict_or_deref", reinterpret_cast<uintptr_t>(paal_load_from_dict_or_deref)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_getattr", reinterpret_cast<uintptr_t>(paal_getattr)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_getattr_name", reinterpret_cast<uintptr_t>(paal_getattr_name)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_call", reinterpret_cast<uintptr_t>(paal_call)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_call_kw", reinterpret_cast<uintptr_t>(paal_call_kw)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_call_function_ex", reinterpret_cast<uintptr_t>(paal_call_function_ex)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_load_super_attr", reinterpret_cast<uintptr_t>(paal_load_super_attr)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_import_name", reinterpret_cast<uintptr_t>(paal_import_name)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_import_from", reinterpret_cast<uintptr_t>(paal_import_from)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_list", reinterpret_cast<uintptr_t>(paal_build_list)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_tuple", reinterpret_cast<uintptr_t>(paal_build_tuple)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_set", reinterpret_cast<uintptr_t>(paal_build_set)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_map", reinterpret_cast<uintptr_t>(paal_build_map)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_slice_obj", reinterpret_cast<uintptr_t>(paal_build_slice_obj)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_setitem", reinterpret_cast<uintptr_t>(paal_setitem)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_list_extend", reinterpret_cast<uintptr_t>(paal_list_extend)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_set_add", reinterpret_cast<uintptr_t>(paal_set_add)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_set_update", reinterpret_cast<uintptr_t>(paal_set_update)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_dict_update", reinterpret_cast<uintptr_t>(paal_dict_update)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_dict_merge", reinterpret_cast<uintptr_t>(paal_dict_merge)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_unary_not", reinterpret_cast<uintptr_t>(paal_unary_not)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_for_iter", reinterpret_cast<uintptr_t>(paal_for_iter)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_try_incref_compare", reinterpret_cast<uintptr_t>(paal_try_incref_compare)) < 0 ||
        paal_rt_set_helper_addr(
            dict, "paal_try_incref_compare_strong", reinterpret_cast<uintptr_t>(paal_try_incref_compare_strong)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_load_special", reinterpret_cast<uintptr_t>(paal_load_special)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_with_except_start", reinterpret_cast<uintptr_t>(paal_with_except_start)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_traceback_here", reinterpret_cast<uintptr_t>(paal_traceback_here)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_err_occurred", reinterpret_cast<uintptr_t>(paal_err_occurred)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_raise", reinterpret_cast<uintptr_t>(paal_raise)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_push_exc_info", reinterpret_cast<uintptr_t>(paal_push_exc_info)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_check_exc_match", reinterpret_cast<uintptr_t>(paal_check_exc_match)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_pop_except", reinterpret_cast<uintptr_t>(paal_pop_except)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_xclose", reinterpret_cast<uintptr_t>(paal_sr_xclose)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_is_false", reinterpret_cast<uintptr_t>(paal_sr_is_false)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_is_true", reinterpret_cast<uintptr_t>(paal_sr_is_true)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_as_object_borrow", reinterpret_cast<uintptr_t>(paal_sr_as_object_borrow)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_as_object_steal", reinterpret_cast<uintptr_t>(paal_sr_as_object_steal)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_type", reinterpret_cast<uintptr_t>(paal_type)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_is_null", reinterpret_cast<uintptr_t>(paal_sr_is_null)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_localsplus", reinterpret_cast<uintptr_t>(paal_localsplus)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_set_stacktop", reinterpret_cast<uintptr_t>(paal_set_stacktop)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_set_instr_ptr", reinterpret_cast<uintptr_t>(paal_set_instr_ptr)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_unbound_local", reinterpret_cast<uintptr_t>(paal_unbound_local)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_frame_const", reinterpret_cast<uintptr_t>(paal_frame_const)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_frame_name", reinterpret_cast<uintptr_t>(paal_frame_name)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_make_cell", reinterpret_cast<uintptr_t>(paal_make_cell)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_copy_free_vars", reinterpret_cast<uintptr_t>(paal_copy_free_vars)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_load_deref", reinterpret_cast<uintptr_t>(paal_load_deref)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_store_deref", reinterpret_cast<uintptr_t>(paal_store_deref)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_make_function", reinterpret_cast<uintptr_t>(paal_make_function)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_set_function_attribute", reinterpret_cast<uintptr_t>(paal_set_function_attribute)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_string", reinterpret_cast<uintptr_t>(paal_build_string)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_unpack_sequence", reinterpret_cast<uintptr_t>(paal_unpack_sequence)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_is_none", reinterpret_cast<uintptr_t>(paal_sr_is_none)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_is_not_none", reinterpret_cast<uintptr_t>(paal_sr_is_not_none)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_format_simple", reinterpret_cast<uintptr_t>(paal_format_simple)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_convert_value", reinterpret_cast<uintptr_t>(paal_convert_value)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_common_constant", reinterpret_cast<uintptr_t>(paal_common_constant)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_store_global", reinterpret_cast<uintptr_t>(paal_store_global)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_binary_slice", reinterpret_cast<uintptr_t>(paal_binary_slice)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_store_slice", reinterpret_cast<uintptr_t>(paal_store_slice)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_call_intrinsic_1", reinterpret_cast<uintptr_t>(paal_call_intrinsic_1)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_small_int", reinterpret_cast<uintptr_t>(paal_small_int)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_check_periodic", reinterpret_cast<uintptr_t>(paal_check_periodic)) < 0
        // NB: raw exported CPython symbols the generated code calls directly (PyObject_Format, PyNumber_Negative,
        // PyObject_GetIter, the _PyEval_BinaryOps dispatch table, ...) are NOT registered here - paal.symbols resolves
        // them via ctypes.pythonapi at compile time. The helper table holds only our own `paal_*` runtime shims.
    ) {
        Py_DECREF(dict);
        return nullptr;
    }

    return dict;
}
