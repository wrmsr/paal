#include <unistd.h>

#include "helpers.hh"
#include "python.hh"
#include "rt.hh"

#include "internal/pycore_call.h"      // _PY_FASTCALL_SMALL_STACK
#include "internal/pycore_ceval.h"     // _PyEval_BinaryOps, _PY_EVAL_EVENTS_MASK, _Py_HandlePending, _PyObjectArray_*
#include "internal/pycore_long.h"      // _PyLong_SMALL_INTS, _PY_NSMALLNEGINTS
#include "internal/pycore_qsbr.h"      // _Py_qsbr_quiescent_state
#include "internal/pycore_stackref.h"  // _PyStackRef and its ops
#include "internal/pycore_tstate.h"    // _PyThreadStateImpl (for the qsbr handle)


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


// TO_BOOL's semantic core: Py_True/Py_False (immortal, so "owned" costs nothing) or NULL on error. Folding IsTrue's
// int-with-<0-error into a PyObject* leaf lets the JIT reuse the same NULL-error + Steal path it uses for binary ops
// (recall PyStackRef_NULL is NOT zero under free-threading, but a real PyObject* NULL is).
static PyObject *
paal_object_to_bool(PyObject *value)
{
    int res = PyObject_IsTrue(value);
    if (res < 0) {
        return nullptr;
    }
    return res ? Py_True : Py_False;
}


// COMPARE_OP's semantic core: RichCompare(oparg >> 5), then coerce to a bool when oparg & 16 (the per-instruction
// oparg is a compile-time constant to the JIT but not to the oparg-agnostic recipe, so this lives in C). Returns an
// owned PyObject* (bool singletons are immortal) or NULL on error, so Steal + the NULL-error path apply unchanged.
static PyObject *
paal_rich_compare(PyThreadState *tstate, PyObject *left, PyObject *right, uint32_t oparg)
{
    (void)tstate;

    PyObject *res = PyObject_RichCompare(left, right, oparg >> 5);
    if (res == nullptr) {
        return nullptr;
    }
    if (oparg & 16) {
        int is_true = PyObject_IsTrue(res);
        Py_DECREF(res);
        if (is_true < 0) {
            return nullptr;
        }
        return is_true ? Py_True : Py_False;
    }
    return res;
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


static PyObject *
paal_frame_const(_PyInterpreterFrame *frame, uint32_t index)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    return PyTuple_GET_ITEM(code->co_consts, index);  // borrowed
}


// LOAD_GLOBAL: look name (co_names[oparg>>1]) up in globals then builtins. _PyEval_LoadGlobalStackRef writes a new
// owning stackref (or PyStackRef_NULL + NameError). We hand back an owned PyObject* (or NULL on error) so the recipe's
// Steal + the NULL-error path apply unchanged.
static PyObject *
paal_load_global(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t oparg)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    PyObject *name = PyTuple_GET_ITEM(code->co_names, oparg >> 1);
    _PyStackRef ref;
    _PyEval_LoadGlobalStackRef(frame->f_globals, frame->f_builtins, name, &ref);
    if (PyStackRef_IsNull(ref)) {
        return nullptr;
    }
    return PyStackRef_AsPyObjectSteal(ref);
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


// FORMAT_WITH_SPEC: format(value, spec) for f-strings like f"{x:5}". Signature mirrors the DSL PyObject_Format call,
// so the recognizer derives the recipe with no hand-authoring - only this shim + a _LEAF_SHIMS entry are needed.
static PyObject *
paal_format(PyObject *value, PyObject *spec)
{
    return PyObject_Format(value, spec);
}


// Unary numeric ops (owned result or NULL).
static PyObject *
paal_negative(PyObject *value)
{
    return PyNumber_Negative(value);
}


static PyObject *
paal_invert(PyObject *value)
{
    return PyNumber_Invert(value);
}


// UNARY_NOT: value is guaranteed a bool (a preceding TO_BOOL ensures it); flip it. Returns an immortal bool, no error.
static PyObject *
paal_unary_not(PyObject *value)
{
    return value == Py_False ? Py_True : Py_False;
}


// IS_OP: (left is right) xor the negate bit. Identity compare, no error; returns an immortal bool.
static PyObject *
paal_is(PyObject *left, PyObject *right, uint32_t oparg)
{
    return (Py_Is(left, right) ^ static_cast<int>(oparg & 1)) ? Py_True : Py_False;
}


// CONTAINS_OP: (left in right) xor the negate bit. Returns an immortal bool or NULL on error.
static PyObject *
paal_contains(PyThreadState *tstate, PyObject *left, PyObject *right, uint32_t oparg)
{
    (void)tstate;

    int res = PySequence_Contains(right, left);
    if (res < 0) {
        return nullptr;
    }
    return (res ^ static_cast<int>(oparg & 1)) ? Py_True : Py_False;
}


// GET_ITER: PyObject_GetIter(iterable). Owned iterator or NULL. Signature mirrors the DSL call exactly (the recognizer
// translates a DSL leaf call's args directly), so no tstate.
static PyObject *
paal_get_iter(PyObject *iterable)
{
    return PyObject_GetIter(iterable);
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

    PyObject *scratch[_PY_FASTCALL_SMALL_STACK];
    PyObject **args_o = _PyObjectArray_FromStackRefArray(arguments, total_args, scratch);
    if (args_o == nullptr) {
        return nullptr;
    }

    PyObject *res = PyObject_Vectorcall(callable, args_o, static_cast<size_t>(total_args), nullptr);
    _PyObjectArray_Free(args_o, scratch);
    return res;
}


static _PyStackRef
paal_small_int(uint32_t oparg)
{
    PyObject *obj = (PyObject *)&_PyLong_SMALL_INTS[_PY_NSMALLNEGINTS + oparg];
    return PyStackRef_FromPyObjectImmortal(obj);
}


// The eval-breaker check the interpreter runs on every backedge (the _CHECK_PERIODIC half of JUMP_BACKWARD): report a
// QSBR quiescent state so free-threaded memory reclamation can make progress in tight loops, then service pending work
// (signals/KeyboardInterrupt, GIL requests, async exceptions, pending calls) if the breaker is armed. Returns a
// non-null sentinel on success and NULL when _Py_HandlePending set an exception, so the generated code routes it
// through the ordinary may_error NULL path to the error exit. This is what makes jitted loops interruptible.
static void *
paal_check_periodic(PyThreadState *tstate)
{
#ifdef Py_GIL_DISABLED
    _Py_qsbr_quiescent_state(reinterpret_cast<_PyThreadStateImpl *>(tstate)->qsbr);
#endif
    if (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) {
        if (_Py_HandlePending(tstate) != 0) {
            return nullptr;
        }
    }
    return tstate;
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
        paal_rt_set_helper_addr(
            dict,
            "load_fast_newref",
            reinterpret_cast<uintptr_t>(paal_helper_load_fast_newref)
        ) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "load_const_newref",
            reinterpret_cast<uintptr_t>(paal_helper_load_const_newref)
        ) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "code_state_matches_frame",
            reinterpret_cast<uintptr_t>(paal_helper_code_state_matches_frame)
        ) < 0 ||

        paal_rt_set_helper_addr(dict, "paal_sr_dup", reinterpret_cast<uintptr_t>(paal_sr_dup)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_borrow", reinterpret_cast<uintptr_t>(paal_sr_borrow)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_new", reinterpret_cast<uintptr_t>(paal_sr_new)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_steal", reinterpret_cast<uintptr_t>(paal_sr_steal)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_close", reinterpret_cast<uintptr_t>(paal_sr_close)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_null", reinterpret_cast<uintptr_t>(paal_sr_null)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_load_global", reinterpret_cast<uintptr_t>(paal_load_global)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_getattr", reinterpret_cast<uintptr_t>(paal_getattr)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_call", reinterpret_cast<uintptr_t>(paal_call)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_list", reinterpret_cast<uintptr_t>(paal_build_list)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_tuple", reinterpret_cast<uintptr_t>(paal_build_tuple)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_set", reinterpret_cast<uintptr_t>(paal_build_set)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_build_map", reinterpret_cast<uintptr_t>(paal_build_map)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_setitem", reinterpret_cast<uintptr_t>(paal_setitem)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_format", reinterpret_cast<uintptr_t>(paal_format)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_negative", reinterpret_cast<uintptr_t>(paal_negative)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_invert", reinterpret_cast<uintptr_t>(paal_invert)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_unary_not", reinterpret_cast<uintptr_t>(paal_unary_not)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_is", reinterpret_cast<uintptr_t>(paal_is)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_contains", reinterpret_cast<uintptr_t>(paal_contains)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_get_iter", reinterpret_cast<uintptr_t>(paal_get_iter)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_for_iter", reinterpret_cast<uintptr_t>(paal_for_iter)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_err_occurred", reinterpret_cast<uintptr_t>(paal_err_occurred)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_xclose", reinterpret_cast<uintptr_t>(paal_sr_xclose)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_is_false", reinterpret_cast<uintptr_t>(paal_sr_is_false)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_is_true", reinterpret_cast<uintptr_t>(paal_sr_is_true)) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "paal_object_to_bool",
            reinterpret_cast<uintptr_t>(paal_object_to_bool)
        ) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_rich_compare", reinterpret_cast<uintptr_t>(paal_rich_compare)) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "paal_sr_as_object_borrow",
            reinterpret_cast<uintptr_t>(paal_sr_as_object_borrow)
        ) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "paal_sr_as_object_steal",
            reinterpret_cast<uintptr_t>(paal_sr_as_object_steal)
        ) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_is_null", reinterpret_cast<uintptr_t>(paal_sr_is_null)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_localsplus", reinterpret_cast<uintptr_t>(paal_localsplus)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_set_stacktop", reinterpret_cast<uintptr_t>(paal_set_stacktop)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_set_instr_ptr", reinterpret_cast<uintptr_t>(paal_set_instr_ptr)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_frame_const", reinterpret_cast<uintptr_t>(paal_frame_const)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_small_int", reinterpret_cast<uintptr_t>(paal_small_int)) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "paal_check_periodic",
            reinterpret_cast<uintptr_t>(paal_check_periodic)
        ) < 0 ||
        paal_rt_set_helper_addr(dict, "_PyEval_BinaryOps", reinterpret_cast<uintptr_t>(_PyEval_BinaryOps)) < 0
    ) {
        Py_DECREF(dict);
        return nullptr;
    }

    return dict;
}
