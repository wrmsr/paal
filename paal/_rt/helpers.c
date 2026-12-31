#include "py.h"

#include <errno.h>
#include <string.h>
#include <unistd.h>

#include "helpers.h"
#include "raii.h"
#include "registry.h"
#include "rt.h"

#include "internal/pycore_call.h"              // _PY_FASTCALL_SMALL_STACK
#include "internal/pycore_ceval.h"             // _PyObjectArray_*
#include "internal/pycore_dict.h"              // PyDictValues, _PyObject_InlineValues
#include "internal/pycore_list.h"              // _PyList_AppendTakeRef
#include "internal/pycore_lock.h"              // PyMutex_LockFast
#include "internal/pycore_stackref.h"          // _PyStackRef and its ops
#include "internal/pycore_tuple.h"             // _PyTuple_ITEMS
#include "internal/pycore_typeobject.h"        // _PyType_Lookup
#include "internal/pycore_unicodeobject.h"     // _PyUnicode_Equal


// === === === //


static uint64_t
helper_return_42()
{
    return 42;
}

RT_HELPER("return_42", helper_return_42);


static void
helper_incref(PyObject *obj)
{
    Py_INCREF(obj);
}

RT_HELPER("incref", helper_incref);


static void
helper_decref(PyObject *obj)
{
    Py_DECREF(obj);
}

RT_HELPER("decref", helper_decref);


static PyObject *
helper_binary_add(PyThreadState *tstate, PyObject *lhs, PyObject *rhs)
{
    (void)tstate;
    return PyNumber_Add(lhs, rhs);
}

RT_HELPER("binary_add", helper_binary_add);


static PyObject *
helper_load_fast_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= (uint32_t)(code->co_nlocalsplus)) {
        PyErr_SetString(PyExc_IndexError, "local index is out of range");
        return NULL;
    }

    _PyStackRef ref = _PyFrame_GetLocalsArray(frame)[index];
    if (PyStackRef_IsNull(ref)) {
        PyErr_SetString(PyExc_UnboundLocalError, "local is unbound");
        return NULL;
    }

    PyObject *obj = PyStackRef_AsPyObjectBorrow(ref);
    return Py_NewRef(obj);
}

RT_HELPER("load_fast_newref", helper_load_fast_newref);


static PyObject *
helper_load_const_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= (uint32_t)(PyTuple_GET_SIZE(code->co_consts))) {
        PyErr_SetString(PyExc_IndexError, "const index is out of range");
        return NULL;
    }

    PyObject *obj = PyTuple_GET_ITEM(code->co_consts, index);
    return Py_NewRef(obj);
}

RT_HELPER("load_const_newref", helper_load_const_newref);


static PyObject *
helper_code_state_matches_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, void *code_state_ptr)
{
    (void)tstate;
    if (code_state_ptr == NULL) {
        Py_RETURN_FALSE;
    }

    CodeState *code_state = (CodeState *)code_state_ptr;
    if (code_state->code == _PyFrame_GetCode(frame)) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}

RT_HELPER("code_state_matches_frame", helper_code_state_matches_frame);


// === Stackref & weakref helpers ===


// A reference to another thread's object given up only where that runs nothing here (docs/74): _Py_DecRefShared's
// decrement, made when it is neither the one that deallocates the object nor the one that queues it for its owner.
// 0: done. 1: nothing done, caller gives up the reference the ordinary way with its frame in order.
static intptr_t
close_shared_quiet(PyObject *o)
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

RT_HELPER("rt_close_shared_quiet", close_shared_quiet);


// LOAD_GLOBAL's self-filling inline cache, the optimizing tier's (docs/42). CPython's LOAD_GLOBAL_MODULE / _BUILTIN


// ceval's STACKREFS_TO_PYOBJECTS (Python/ceval_macros.h, not an installed header), transcribed exactly: a scratch of
// MAX_STACKREF_SCRATCH + 1 entries passed directly to _PyObjectArray_FromStackRefArray, which reserves slot 0 (for
// PY_VECTORCALL_ARGUMENTS_OFFSET), returns scratch + 1 (or malloc + 1 when count > MAX_STACKREF_SCRATCH), and is
// freed from args_ - 1 against temp_.
#define MAX_STACKREF_SCRATCH 10

typedef struct {
    PyObject *temp[MAX_STACKREF_SCRATCH + 1];
    PyObject **args;
} StackRefArray;

static inline void
stackref_array_cleanup(StackRefArray *s)
{
    if (s->args != NULL) {
        _PyObjectArray_Free(s->args - 1, s->temp);
        s->args = NULL;
    }
}

static inline void
stackref_array_init(StackRefArray *s, _PyStackRef *slots, int count)
{
    s->args = _PyObjectArray_FromStackRefArray(slots, count, s->temp);
}

#define STACKREF_ARRAY(name, slots, count) \
    __attribute__((cleanup(stackref_array_cleanup))) StackRefArray name = {.args = NULL}; \
    stackref_array_init(&name, (slots), (count))


// CALL (positional). `slots` points at the callable's operand-stack slot; the layout is [callable, self_or_null,
// arg0..arg{oparg-1}]. A non-null self_or_null is a bound-method receiver and becomes argument 0. We convert the
// stackref args to a borrowed PyObject* array (via the interpreter's own helper, which boxes where a build needs it)
// and vectorcall. We do NOT close the inputs: the generated code closes them on the success path, and on error leaves
// them live for frame teardown (as with binary ops), which keeps ownership correct without double-closing. Returns an
// owned result or NULL. We do not inline Python callees (unlike the interpreter's fast path) - always a general call.
static PyObject *
call(PyThreadState *tstate, _PyStackRef *slots, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(slots[0]);

    _PyStackRef *arguments = slots + 2;
    int total_args = oparg;
    if (!PyStackRef_IsNull(slots[1])) {
        arguments = slots + 1;  // self becomes arguments[0]
        total_args += 1;
    }

    STACKREF_ARRAY(args_o, arguments, total_args);
    if (args_o.args == NULL) {
        return NULL;
    }

    // args_o[-1] is ours to clobber (the +1 in the scratch), so let the callee use it - as ceval's CALL does; a bound
    // method then prepends self in place instead of allocating a new argument array.
    return PyObject_Vectorcall(
        callable,
        args_o.args,
        (size_t)total_args | PY_VECTORCALL_ARGUMENTS_OFFSET,
        NULL
    );
}



// Check whether `tp` has plain object.__class__ (cached or computed in pure C without running Python).
// The C-function shapes CPython calls without vectorcall (docs/43): CALL_BUILTIN_O / _FAST / _FAST_WITH_KEYWORDS on a
// builtin function, CALL_METHOD_DESCRIPTOR_O / _NOARGS / _FAST / _FAST_WITH_KEYWORDS on a method descriptor whose self
// is exactly its type - guard for guard, flags compared exactly, the machine-stack soft limit checked as CPython does
// for every non-vectorcall C call. The arguments are borrowed straight off the stack (no conversion helper, no heap
// array). Returns the result (NULL with an exception set) or PAAL_NOT_HANDLED for the general path.
static PyObject *const NOT_HANDLED = (PyObject *)(1);
#define FAST_ARGS 8

// `object.__setattr__` - the wrapper descriptor object's dict holds for the life of the process - and CPython's
// slot_tp_setattro, the setattro of every class defining a Python-level __setattr__ (static in typeobject.c: read off a
// probe class). Set once, when the helper table is first fetched - before any generated code runs; until then the
// fast path below simply never matches.
static PyObject *object_setattr = NULL;
static setattrofunc slot_tp_setattro = NULL;

static int
setattr_probe_init(void)
{
    if (_Py_atomic_load_ptr_acquire(&object_setattr) != NULL) {
        return 0;
    }

    PyObject *probe = PyObject_CallFunction(
        (PyObject *)(&PyType_Type),
        "s(O){sO}",
        "_rt_setattr_probe", &PyBaseObject_Type,
        "__setattr__", Py_None
    );

    if (probe == NULL) {
        return -1;
    }

    slot_tp_setattro = ((PyTypeObject *)probe)->tp_setattro;
    Py_DECREF(probe);

    PyObject *descr = _PyType_Lookup(&PyBaseObject_Type, &_Py_ID(__setattr__));  // borrowed; object's dict keeps it
    if (descr == NULL || !Py_IS_TYPE(descr, &PyWrapperDescr_Type)) {
        return 0;  // (never: leave the fast path off)
    }

    _Py_atomic_store_ptr_release(&object_setattr, descr);
    return 0;
}

// wrap_setattr's hackcheck (typeobject.c) for object.__setattr__, in the case it passes plainly: every type on the
// instance's tp_base chain sets attributes generically or through a Python-level __setattr__ - a frozen dataclass, any
// ordinary class. Anything else (a C type overriding tp_setattro on the way) is left to the general path, which raises.
static bool
generic_setattr_ok(PyTypeObject *tp)
{
    for (PyTypeObject *b = tp; b != NULL; b = b->tp_base) {
        if (b->tp_setattro != PyObject_GenericSetAttr && b->tp_setattro != slot_tp_setattro) {
            return false;
        }
    }
    return true;
}

bool
object_setattr_plain(PyTypeObject *tp)
{
    return slot_tp_setattro != NULL && generic_setattr_ok(tp);
}


static PyObject *
call_c(PyThreadState *tstate, PyObject *callable, _PyStackRef *args, int total_args)
{
    PyTypeObject *tp = Py_TYPE(callable);

    if (callable == _Py_atomic_load_ptr_relaxed(&object_setattr) && total_args == 3) {
        // object.__setattr__(self, name, value) - how a frozen dataclass's __init__ stores each field (docs/45): the
        // slot wrapper's own steps (wrapperdescr_call, wrap_setattr) without its argument tuple
        PyObject *self = PyStackRef_AsPyObjectBorrow(args[0]);
        if (generic_setattr_ok(Py_TYPE(self)) && !_Py_ReachedRecursionLimit(tstate)) {
            if (PyObject_GenericSetAttr(
                self,
                PyStackRef_AsPyObjectBorrow(args[1]),
                PyStackRef_AsPyObjectBorrow(args[2])
            ) < 0) {
                return NULL;
            }

            return Py_NewRef(Py_None);
        }

        return NOT_HANDLED;
    }

    if (callable == tstate->interp->callable_cache.list_append && total_args == 2) {
        // CALL_LIST_APPEND (docs/45): the append itself under the list's lock, taken without blocking; contended, the
        // method descriptor's own path below (its critical section waits)
        PyObject *self = PyStackRef_AsPyObjectBorrow(args[0]);
        if (PyList_Check(self) && PyMutex_LockFast(&self->ob_mutex)) {
            int err = _PyList_AppendTakeRef(
                (PyListObject *)self,
                Py_NewRef(PyStackRef_AsPyObjectBorrow(args[1]))
            );
            PyMutex_Unlock(&self->ob_mutex);
            return err ? NULL : Py_NewRef(Py_None);  // (a failed resize released the new reference)
        }
    }

    if (tp == &PyCFunction_Type) {
        // CALL_ISINSTANCE / CALL_LEN: the builtins themselves, known by the interpreter's own callable cache - their C
        // operation called directly, without the builtin's argument parsing or result boxing
        PyInterpreterState *interp = tstate->interp;

        if (callable == interp->callable_cache.isinstance && total_args == 2) {
            int r = PyObject_IsInstance(PyStackRef_AsPyObjectBorrow(args[0]), PyStackRef_AsPyObjectBorrow(args[1]));
            if (r < 0) {
                return NULL;
            }
            return Py_NewRef(r ? Py_True : Py_False);
        }

        if (callable == interp->callable_cache.len && total_args == 1) {
            Py_ssize_t n = PyObject_Length(PyStackRef_AsPyObjectBorrow(args[0]));
            if (n < 0) {
                return NULL;
            }
            return PyLong_FromSsize_t(n);
        }

        int flags = PyCFunction_GET_FLAGS(callable);
        PyObject *cself = PyCFunction_GET_SELF(callable);
        PyCFunction cfunc = PyCFunction_GET_FUNCTION(callable);

        if (flags == METH_O && total_args == 1) {
            if (_Py_ReachedRecursionLimit(tstate)) {
                return NOT_HANDLED;
            }
            return cfunc(cself, PyStackRef_AsPyObjectBorrow(args[0]));
        }

        if ((flags == METH_FASTCALL || flags == (METH_FASTCALL | METH_KEYWORDS)) && total_args <= FAST_ARGS) {
            PyObject *argv[FAST_ARGS + 1];
            for (int i = 0; i < total_args; i++) {
                argv[i] = PyStackRef_AsPyObjectBorrow(args[i]);
            }
            if (flags == METH_FASTCALL) {
                return _PyCFunctionFast_CAST(cfunc)(cself, argv, total_args);
            }
            return _PyCFunctionFastWithKeywords_CAST(cfunc)(cself, argv, total_args, NULL);
        }

        return NOT_HANDLED;
    }

    if (
        PyType_Check(callable) &&
        (((PyTypeObject *)callable)->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) &&
        ((PyTypeObject *)callable)->tp_vectorcall != NULL &&
        total_args <= FAST_ARGS
    ) {
        // CALL_BUILTIN_CLASS: a builtin type's own vectorcall (int(x), str(x), list(it), ...)
        PyObject *argv[FAST_ARGS + 1];
        for (int i = 0; i < total_args; i++) {
            argv[i] = PyStackRef_AsPyObjectBorrow(args[i]);
        }
        return ((PyTypeObject *)callable)->tp_vectorcall(callable, argv, (size_t)total_args, NULL);
    }

    if (tp == &PyMethodDescr_Type && total_args >= 1) {
        PyMethodDescrObject *descr = (PyMethodDescrObject *)callable;
        PyMethodDef *meth = descr->d_method;
        PyObject *self = PyStackRef_AsPyObjectBorrow(args[0]);

        if (!Py_IS_TYPE(self, descr->d_common.d_type)) {
            return NOT_HANDLED;  // a subclass instance, or a wrong type (the general path raises TypeError)
        }

        int flags = meth->ml_flags;

        if (flags == METH_O && total_args == 2) {
            if (_Py_ReachedRecursionLimit(tstate)) {
                return NOT_HANDLED;
            }
            return meth->ml_meth(self, PyStackRef_AsPyObjectBorrow(args[1]));
        }

        if (flags == METH_NOARGS && total_args == 1) {
            if (_Py_ReachedRecursionLimit(tstate)) {
                return NOT_HANDLED;
            }
            return meth->ml_meth(self, NULL);
        }

        if (
            (flags == METH_FASTCALL || flags == (METH_FASTCALL | METH_KEYWORDS)) &&
            total_args <= FAST_ARGS + 1
        ) {
            PyObject *argv[FAST_ARGS + 1];
            for (int i = 1; i < total_args; i++) {
                argv[i - 1] = PyStackRef_AsPyObjectBorrow(args[i]);
            }
            if (flags == METH_FASTCALL) {
                return _PyCFunctionFast_CAST(meth->ml_meth)(self, argv, total_args - 1);
            }
            return _PyCFunctionFastWithKeywords_CAST(meth->ml_meth)(self, argv, total_args - 1, NULL);
        }
    }

    return NOT_HANDLED;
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
call_class(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    _PyStackRef *kwnames_slot
) {
    PyTypeObject *tp = (PyTypeObject *)(PyStackRef_AsPyObjectBorrow(window[0]));
    if (
        !PyStackRef_IsNull(window[1]) ||
        tp->tp_new != PyBaseObject_Type.tp_new ||
        tp->tp_alloc != PyType_GenericAlloc ||
        (tp->tp_flags & (Py_TPFLAGS_HEAPTYPE | Py_TPFLAGS_IS_ABSTRACT)) != Py_TPFLAGS_HEAPTYPE
    ) {
        return NOT_HANDLED;
    }

    PyObject *init = _PyType_LookupRef(tp, &_Py_ID(__init__));
    if (init == NULL) {
        return PyErr_Occurred() ? NULL : NOT_HANDLED;  // (a lookup error leaves the window to the caller)
    }
    if (Py_TYPE(init) != &PyFunction_Type || !function_is_plain(init)) {
        Py_DECREF(init);
        return NOT_HANDLED;
    }

    PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)init)->func_code);
    if (
        (code->co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) != CO_OPTIMIZED ||
        (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0 ||
        !_PyThreadState_HasStackSpace(tstate, code->co_framesize)
    ) {
        Py_DECREF(init);
        return NOT_HANDLED;
    }

    PyObject *kwnames = kwnames_slot != NULL ? PyStackRef_AsPyObjectBorrow(*kwnames_slot) : NULL;
    int nkw = kwnames != NULL ? (int)(PyTuple_GET_SIZE(kwnames)) : 0;
    int nparams = oparg + 1;
    bool exact = nkw == 0 && code->co_argcount == nparams && code->co_kwonlyargcount == 0;
    _PyStackRef bound[MAX_BOUND];
    bool from_default[MAX_BOUND];

    if (!exact) {
        // keywords or defaults (docs/43): bind [self, args...] - window[1], the NULL self_or_null slot, is contiguous
        // with the arguments; it holds an immortal placeholder while binding, so a keyword naming `self` is a
        // duplicate (the general path's TypeError) - and binding happens BEFORE allocating, so an abandoned
        // instance never meets its __del__ without its __init__
        window[1] = PyStackRef_None;
        bool ok = bind_args(
            (PyFunctionObject *)init,
            code,
            window + 1,
            1 + oparg - nkw,
            kwnames,
            bound,
            from_default
        );
        window[1] = PyStackRef_NULL;
        if (!ok) {
            Py_DECREF(init);
            return NOT_HANDLED;
        }
        nparams = code->co_argcount + code->co_kwonlyargcount;
    }

    PyObject *self = PyType_GenericAlloc(tp, 0);
    if (self == NULL) {
        if (!exact) {
            for (int j = 1; j < nparams; j++) {
                if (from_default[j]) {
                    PyStackRef_CLOSE(bound[j]);
                }
            }
        }
        Py_DECREF(init);
        return NULL;  // the window is still the caller's: the CALL helper closes it on this error path
    }

    _PyInterpreterFrame *callee = frame_push(
        tstate,
        PyStackRef_FromPyObjectSteal(init),
        code,
        code->co_framesize,
        code->co_nlocalsplus,
        nparams,
        caller
    );
    callee->localsplus[0] = PyStackRef_FromPyObjectNew(self);
    for (int i = 1; i < nparams; i++) {
        callee->localsplus[i] = exact ? window[1 + i] : bound[i];
    }

    _PyStackRef cls = window[0];
    caller->stackpointer = window;  // the arguments now belong to __init__'s frame

    PyStackRef_CLOSE(cls);
    if (kwnames_slot != NULL) {
        PyStackRef_XCLOSE(*kwnames_slot);
    }

    PyObject *res = eval_pushed_frame(tstate, callee);

    if (res == NULL) {
        Py_DECREF(self);
        return NULL;
    }

    if (res != Py_None) {
        PyErr_Format(PyExc_TypeError, "__init__() should return None, not '%.200s'", Py_TYPE(res)->tp_name);
        Py_DECREF(res);
        Py_DECREF(self);
        return NULL;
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
bind_args(
    PyFunctionObject *func,
    PyCodeObject *code,
    _PyStackRef *args,
    int npos,
    PyObject *kwnames,
    _PyStackRef *bound,
    bool *from_default_out
) {
    int argcount = code->co_argcount;
    int nparams = argcount + code->co_kwonlyargcount;
    if (nparams > MAX_BOUND || npos > argcount) {
        return false;
    }

    bool from_default[MAX_BOUND];
    for (int j = 0; j < nparams; j++) {
        bound[j] = PyStackRef_NULL;
        from_default[j] = false;
    }
    for (int j = 0; j < npos; j++) {
        bound[j] = args[j];
    }

    PyObject **varnames = ((PyTupleObject *)(code->co_localsplusnames))->ob_item;
    Py_ssize_t nkw = kwnames != NULL ? PyTuple_GET_SIZE(kwnames) : 0;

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
        Py_ssize_t ndefaults = defaults != NULL ? PyTuple_GET_SIZE(defaults) : 0;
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

        PyObject *def = NULL;
        if (func->func_kwdefaults == NULL || PyDict_GetItemRef(func->func_kwdefaults, varnames[j], &def) <= 0) {
            PyErr_Clear();
            goto fail;
        }

        bound[j] = PyStackRef_FromPyObjectSteal(def);
        from_default[j] = true;
    }

    if (from_default_out != NULL) {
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
call_function_direct(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    _PyStackRef *args,
    int total_args,
    _PyStackRef *kwnames_slot
) {
    PyFunctionObject *func = (PyFunctionObject *)(PyStackRef_AsPyObjectBorrow(window[0]));
    PyCodeObject *code = (PyCodeObject *)(func->func_code);

    if ((code->co_flags & CO_OPTIMIZED) == 0) {
        return NOT_HANDLED;
    }

    PyObject *kwnames = kwnames_slot != NULL ? PyStackRef_AsPyObjectBorrow(*kwnames_slot) : NULL;
    int nkw = kwnames != NULL ? (int)(PyTuple_GET_SIZE(kwnames)) : 0;

    if ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS)) != 0) {
        int argcount = code->co_argcount;
        int has_varargs = (code->co_flags & CO_VARARGS) != 0 ? 1 : 0;
        int has_varkw = (code->co_flags & CO_VARKEYWORDS) != 0 ? 1 : 0;

        if (
            nkw == 0 &&
            code->co_kwonlyargcount == 0 &&
            total_args >= argcount &&
            (has_varargs || total_args == argcount) &&
            _PyThreadState_HasStackSpace(tstate, code->co_framesize)
        ) {
            PyObject *kwdict = has_varkw ? PyDict_New() : NULL;

            if (!has_varkw || kwdict != NULL) {
                Py_ssize_t n_varargs = total_args - argcount;
                PyObject *vartuple = has_varargs ? PyTuple_New(n_varargs) : NULL;

                if (!has_varargs || vartuple != NULL) {
                    int nfilled = argcount + has_varargs + has_varkw;

                    _PyInterpreterFrame *callee = frame_push(
                        tstate,
                        window[0],
                        code,
                        code->co_framesize,
                        code->co_nlocalsplus,
                        nfilled,
                        caller
                    );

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
                    return eval_pushed_frame(tstate, callee);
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
            tstate,
            window[0],
            NULL,
            args,
            (size_t)(total_args - nkw),
            kwnames,
            caller
        );
        caller->stackpointer = window;
        if (kwnames_slot != NULL) {
            PyStackRef_XCLOSE(*kwnames_slot);
        }

        if (callee == NULL) {
            return NULL;
        }

        return eval_pushed_frame(tstate, callee);
    }

    if (!_PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        return NOT_HANDLED;
    }

    if (nkw == 0 && code->co_argcount == total_args && code->co_kwonlyargcount == 0) {
        // the callable's reference moves to f_funcobj, each argument's to the callee's local
        _PyInterpreterFrame *callee = frame_push(
            tstate,
            window[0],
            code,
            code->co_framesize,
            code->co_nlocalsplus,
            total_args,
            caller
        );

        for (int i = 0; i < total_args; i++) {
            callee->localsplus[i] = args[i];
        }

        // the window now belongs to the callee: drop it from the caller's visible stack before anything can run
        // (CPython's stack_pointer -= 2 + oparg), so no GC sees a value twice or after the callee releases it
        caller->stackpointer = window;
        if (kwnames_slot != NULL) {
            PyStackRef_XCLOSE(*kwnames_slot);
        }

        return eval_pushed_frame(tstate, callee);
    }

    _PyStackRef bound[MAX_BOUND];

    if (!bind_args(func, code, args, total_args - nkw, kwnames, bound, NULL)) {
        return NOT_HANDLED;
    }

    int nparams = code->co_argcount + code->co_kwonlyargcount;

    _PyInterpreterFrame *callee = frame_push(
        tstate,
        window[0],
        code,
        code->co_framesize,
        code->co_nlocalsplus,
        nparams,
        caller
    );

    for (int j = 0; j < nparams; j++) {
        callee->localsplus[j] = bound[j];
    }

    caller->stackpointer = window;

    if (kwnames_slot != NULL) {
        PyStackRef_XCLOSE(*kwnames_slot);
    }

    return eval_pushed_frame(tstate, callee);
}


static PyObject *call_kw(PyThreadState *tstate, _PyStackRef *slots, int oparg);  // (defined below)

// CALL_KW in the optimizing tier (docs/43): like rt_call_py, the window [callable, self_or_null, args..., kwnames]
// consumed on every path - a plain function (or a bound method's) bound directly (CALL_KW_PY), anything else the
// general vectorcall with the window then closed CPython's way.
static PyObject *
call_kw_py_fallback(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);

    if (Py_TYPE(callable) == &PyMethod_Type && PyStackRef_IsNull(window[1])) {
        PyMethodObject *method = (PyMethodObject *)callable;
        _PyStackRef bound = window[0];
        window[1] = PyStackRef_FromPyObjectNew(method->im_self);
        window[0] = PyStackRef_FromPyObjectNew(method->im_func);
        PyStackRef_CLOSE(bound);
        callable = PyStackRef_AsPyObjectBorrow(window[0]);
    }

    int has_self = !PyStackRef_IsNull(window[1]);
    int total_args = oparg + has_self;
    _PyStackRef *args = window + 2 - has_self;

    if (Py_TYPE(callable) == &PyFunction_Type && function_is_plain(callable)) {
        PyObject *res = call_function_direct(tstate, caller, window, args, total_args, &window[2 + oparg]);
        if (res != NOT_HANDLED) {
            return res;
        }
    }

    if (Py_TYPE(callable) == &PyType_Type) {
        PyObject *res = call_class(tstate, caller, window, oparg, &window[2 + oparg]);

        if (res != NOT_HANDLED) {
            if (res == NULL && caller->stackpointer != window) {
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

    PyObject *res = call_kw(tstate, window, oparg);

    for (int i = 3 + oparg - 1; i >= 0; i--) {
        _PyStackRef tmp = window[i];
        window[i] = PyStackRef_NULL;
        PyStackRef_XCLOSE(tmp);
    }

    caller->stackpointer = window;
    return res;
}


PyObject *
helpers_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    return call_kw_py_fallback(tstate, caller, window, oparg);
}


// CALL in the optimizing tier (docs/42). A plain Python function called with exactly its positional parameters takes
// CPython's CALL_PY_EXACT_ARGS shape: push the callee's frame on the data stack and MOVE the arguments into it - no
// argument array, no refcount traffic, no vectorcall dispatch - then evaluate it through the installed eval-frame hook
// (paal's: native code if compiled). Anything else - another callable type, a function needing defaults, keywords or
// *args, no room left in the data-stack chunk - is the general vectorcall. Either way the window [callable,
// self_or_null, args...] is CONSUMED: on return, success or error, each slot has been moved or closed and the caller's
// stackpointer is the window's base. Returns an owned result or NULL.
static PyObject *
call_py_fallback(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
    if (Py_TYPE(callable) == &PyMethod_Type && PyStackRef_IsNull(window[1])) {
        // a bound method (CPython's CALL_BOUND_METHOD_EXACT_ARGS / _EXPAND_METHOD): its function becomes the callable
        // and its self the self_or_null, each slot overwritten before the method is closed (docs/42)
        PyMethodObject *method = (PyMethodObject *)callable;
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
        PyObject *res = call_class(tstate, caller, window, oparg, NULL);
        if (res != NOT_HANDLED) {
            if (res == NULL && caller->stackpointer != window) {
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

    if (Py_TYPE(callable) == &PyFunction_Type && function_is_plain(callable)) {
        PyObject *res = call_function_direct(tstate, caller, window, args, total_args, NULL);
        if (res != NOT_HANDLED) {
            return res;
        }
    }

    PyObject *res = call_c(tstate, callable, args, total_args);
    if (res == NOT_HANDLED) {
        res = call(tstate, window, oparg);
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
helpers_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    return call_py_fallback(tstate, caller, window, oparg);
}


// CALL_KW: like ll_call, but the slot after the oparg args is a kwnames tuple. The last len(kwnames) of the argument
// window are the keyword values (named by kwnames); the rest are positional. Owned result or NULL.
static PyObject *
call_kw(PyThreadState *tstate, _PyStackRef *slots, int oparg)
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

    STACKREF_ARRAY(args_o, arguments, total_args);
    if (args_o.args == NULL) {
        return NULL;
    }

    Py_ssize_t nkw = PyTuple_GET_SIZE(kwnames);
    return PyObject_Vectorcall(
        callable,
        args_o.args,
        (size_t)(total_args - (int)nkw) | PY_VECTORCALL_ARGUMENTS_OFFSET,
        kwnames
    );
}


#define EX_ARGS 8

typedef struct {
    PyObject **arr;
    Py_ssize_t n;
} HelpersListCopyGuard;

static inline void
helpers_list_copy_clear(HelpersListCopyGuard *g)
{
    Py_ssize_t count = g->n;
    g->n = 0;
    for (Py_ssize_t i = 0; i < count; i++) {
        Py_DECREF(g->arr[i]);
    }
}

static PyObject *
call_function_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *slots)
{
    PyObject *func = PyStackRef_AsPyObjectBorrow(slots[0]);
    PyObject *callargs = PyStackRef_AsPyObjectBorrow(slots[2]);
    PyObject *kwargs = PyStackRef_IsNull(slots[3]) ? NULL : PyStackRef_AsPyObjectBorrow(slots[3]);

    PyObject *const *items = NULL;
    Py_ssize_t nargs = -1;
    PyObject *list_copy[EX_ARGS];
    __attribute__((cleanup(helpers_list_copy_clear))) HelpersListCopyGuard list_guard = {list_copy, 0};

    bool empty_kwargs = kwargs == NULL || (PyDict_CheckExact(kwargs) && PyDict_GET_SIZE(kwargs) == 0);
    if (empty_kwargs) {
        if (PyTuple_CheckExact(callargs)) {
            Py_ssize_t sz = PyTuple_GET_SIZE(callargs);
            if (sz <= EX_ARGS) {
                items = _PyTuple_ITEMS(callargs);
                nargs = sz;
            }
        }

        else if (PyList_CheckExact(callargs)) {
            Py_BEGIN_CRITICAL_SECTION(callargs);
            Py_ssize_t sz = PyList_GET_SIZE(callargs);
            if (sz <= EX_ARGS) {
                PyObject *const *src = _PyList_ITEMS(callargs);
                for (Py_ssize_t i = 0; i < sz; i++) {
                    list_copy[i] = Py_NewRef(src[i]);
                }
                list_guard.n = sz;
                items = list_copy;
                nargs = sz;
            }
            Py_END_CRITICAL_SECTION();
        }
    }

    if (nargs >= 0) {
        PyObject *target = func;
        PyObject *self = NULL;

        if (Py_TYPE(func) == &PyMethod_Type) {
            target = ((PyMethodObject *)func)->im_func;
            self = ((PyMethodObject *)func)->im_self;
        }

        if (Py_TYPE(target) == &PyFunction_Type && function_is_plain(target)) {
            PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)target)->func_code);
            if ((code->co_flags & CO_OPTIMIZED) != 0) {
                _PyStackRef args[EX_ARGS + 1];
                Py_ssize_t n = 0;

                if (self != NULL) {
                    args[n++] = PyStackRef_FromPyObjectNew(self);
                }

                for (Py_ssize_t i = 0; i < nargs; i++) {
                    args[n++] = PyStackRef_FromPyObjectNew(items[i]);
                }

                helpers_list_copy_clear(&list_guard);

                if (
                    (code->co_flags & (CO_VARARGS | CO_VARKEYWORDS)) == 0 &&
                    code->co_kwonlyargcount == 0 &&
                    code->co_argcount == n &&
                    _PyThreadState_HasStackSpace(tstate, code->co_framesize)
                ) {
                    _PyInterpreterFrame *callee = frame_push(
                        tstate,
                        PyStackRef_FromPyObjectNew(target),
                        code,
                        code->co_framesize,
                        code->co_nlocalsplus,
                        (int)n,
                        caller
                    );

                    for (Py_ssize_t i = 0; i < n; i++) {
                        callee->localsplus[i] = args[i];
                    }

                    return eval_pushed_frame(tstate, callee);
                }

                _PyInterpreterFrame *callee = _PyEvalFramePushAndInit(
                    tstate,
                    PyStackRef_FromPyObjectNew(target),
                    NULL,
                    args,
                    (size_t)n,
                    NULL,
                    caller
                );

                if (callee == NULL) {
                    return NULL;  // (every reference taken above was consumed)
                }

                return eval_pushed_frame(tstate, callee);
            }
        }
    }

    helpers_list_copy_clear(&list_guard);

    PyObject *tuple = NULL;
    if (!PyTuple_CheckExact(callargs)) {
        if (_Py_Check_ArgsIterable(tstate, func, callargs) < 0) {  // ceval's "argument after * must be iterable" rewrite
            return NULL;
        }

        tuple = PySequence_Tuple(callargs);
        if (tuple == NULL) {
            return NULL;
        }

        callargs = tuple;  // a local owned tuple; the original non-tuple callargs stays on the stack, closed as usual
    }

    PyObject *res = PyObject_Call(func, callargs, kwargs);
    Py_XDECREF(tuple);
    return res;
}

RT_HELPER("rt_call_function_ex", call_function_ex);


PyObject *
helpers_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window)
{
    return call_function_ex(tstate, caller, window);
}


// The slow half of _Py_TryIncrefCompareStackRef, for the attribute inline cache (docs/39): the generated code handles a
// deferred, immortal or owned-by-this-thread value inline; anything else lands here - an atomic shared-count increment
// that must then re-check the slot still holds `op` (another thread may have replaced, and freed, it). Returns the new
// stackref's bits, or 0 if the value moved (the generated code then takes the generic path).
static uintptr_t
try_incref_compare(PyObject **src, PyObject *op)
{
    _PyStackRef out;
    if (!_Py_TryIncrefCompareStackRef(src, op, &out)) {
        return 0;
    }
    return out.bits;
}

RT_HELPER("rt_try_incref_compare", try_incref_compare);


// Shared check + `_Py_NewRefWithLock` body called while `owner->ob_mutex` is held.
static inline PyObject *
try_incref_compare_strong_locked(PyObject **src, PyObject *op, PyObject *owner)
{
    bool ok = true;
    PyTypeObject *tp = Py_TYPE(owner);

    if ((tp->tp_flags & Py_TPFLAGS_INLINE_VALUES) != 0) {
        char *iv_base = (char *)owner + tp->tp_basicsize;
        if ((char *)src >= iv_base) {
            PyDictValues *values = _PyObject_InlineValues(owner);
            ok = values != NULL && FT_ATOMIC_LOAD_UINT8_RELAXED(values->valid) != 0;
        }
    }

    if (ok) {
        PyObject *cur = (PyObject *)(_Py_atomic_load_ptr_acquire(src));
        if (cur != NULL && cur == op) {
            return _Py_NewRefWithLock(cur);
        }
    }

    return NULL;
}


// The strong variant (docs/40), for values held where the GC's frame scan cannot see them - an inlined body's scratch
// frame and registers: always an owned reference, so a deferred object is incref'd rather than pushed tagged (a tagged
// reference to it is only kept alive by being on a frame's visible stack). _Py_TryIncrefCompare: the shared-count
// increment plus the re-check that `src` still holds `op`. Returns op (owned), or 0 if the value moved.
//
// When `owner != NULL` (a slot/inline-value/tuple field owned by `owner`), a cold miss on a cross-thread mortal
// object whose `ob_ref_shared == 0` (no `_Py_REF_MAYBE_WEAKREF` bit yet) validates inline validity and `*src == op`
// under `owner->ob_mutex` and takes a reference with `_Py_NewRefWithLock` (setting `_Py_REF_MAYBE_WEAKREF` so all
// subsequent cross-thread reads succeed lock-free in `_Py_TryIncrefCompare`).
//
// Low-2-bit tag protocol on `owner` (PyObject* is >= 8-byte aligned):
//   0: no loop locks held on this frame -> blocking `Py_BEGIN_CRITICAL_SECTION(owner)`.
//   1: caller ALREADY holds `owner->ob_mutex` (e.g. loop-scoped `ObjectLock`) -> do not re-lock/unlock (`PyMutex` is
//      non-reentrant; re-locking would self-deadlock!).
//   2: caller may hold another `ObjectLock`/`ArrayBuf` lock -> non-blocking `PyMutex_LockFast(&owner->ob_mutex)`,
//      returning NULL on contention so the caller deopts and unlocks all held locks (prevents AB-BA deadlock).
static PyObject *
try_incref_compare_strong(PyObject **src, PyObject *op, PyObject *owner)
{
    if (_Py_TryIncrefCompare(src, op)) {
        return op;
    }
    if (owner == NULL) {
        return NULL;
    }

    uintptr_t raw_owner = (uintptr_t)owner;
    uintptr_t lock_mode = raw_owner & (uintptr_t)3u;
    owner = (PyObject *)(raw_owner & ~(uintptr_t)3u);

    if (lock_mode == 1u) {
        return try_incref_compare_strong_locked(src, op, owner);
    }

    if (lock_mode == 2u) {
        if (!PyMutex_LockFast(&owner->ob_mutex)) {
            return NULL;
        }
        PyObject *res = try_incref_compare_strong_locked(src, op, owner);
        PyMutex_Unlock(&owner->ob_mutex);
        return res;
    }

    PyObject *res = NULL;
    Py_BEGIN_CRITICAL_SECTION(owner);
    res = try_incref_compare_strong_locked(src, op, owner);
    Py_END_CRITICAL_SECTION();
    return res;
}

RT_HELPER("rt_try_incref_compare_strong", try_incref_compare_strong);


static int
set_helper_addr(PyObject *dict, const char *name, uintptr_t addr)
{
    PyObject *value = PyLong_FromUnsignedLongLong((unsigned long long)addr);
    if (value == NULL) {
        return -1;
    }

    int result = PyDict_SetItemString(dict, name, value);
    Py_DECREF(value);
    return result;
}


// NB: raw exported CPython symbols the generated code calls directly (PyObject_Format, PyNumber_Negative,
// PyObject_GetIter, the _PyEval_BinaryOps dispatch table, ...) are NOT registered here - paal.symbols resolves
// them via ctypes.pythonapi at compile time. The helper table holds only our own runtime shims, auto-registered
// via RT_HELPER in each translation unit.
static PyObject *
py_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == NULL) {
        return NULL;
    }
    if (setattr_probe_init() < 0) {
        return NULL;
    }

    PYREF dict = PyDict_New();
    if (dict == NULL) {
        return NULL;
    }

    for (size_t i = 0; i < rt_helper_count; i++) {
        const RtHelperReg *r = rt_helper_regs[i];
        if (set_helper_addr(dict, r->name, (uintptr_t)r->fn) < 0) {
            return NULL;
        }
    }

    return pyref_take(&dict);
}

RT_METHOD(
    get_helper_addrs,
    py_get_helper_addrs,
    METH_NOARGS,
    PyDoc_STR("Return runtime helper addresses for generated code.")
);
