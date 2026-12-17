#include "python.hh"

#include <cerrno>
#include <iterator>
#include <new>
#include <unistd.h>

#include "helpers.hh"
#include "noted_types.hh"
#include "raii.hh"
#include "rt.hh"
#include "watches.hh"

#include "internal/pycore_call.h"              // _PY_FASTCALL_SMALL_STACK
#include "internal/pycore_ceval.h"             // _PyObjectArray_*
#include "internal/pycore_dict.h"              // PyDictValues, _PyObject_InlineValues
#include "internal/pycore_list.h"              // _PyList_AppendTakeRef
#include "internal/pycore_lock.h"              // PyMutex_LockFast
#include "internal/pycore_stackref.h"          // _PyStackRef and its ops
#include "internal/pycore_tuple.h"             // _PyTuple_ITEMS
#include "internal/pycore_typeobject.h"        // _PyType_Lookup
#include "internal/pycore_unicodeobject.h"     // _PyUnicode_Equal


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


// LOAD_GLOBAL's self-filling inline cache, the optimizing tier's (docs/42). CPython's LOAD_GLOBAL_MODULE / _BUILTIN


// ceval's STACKREFS_TO_PYOBJECTS (Python/ceval_macros.h, not an installed header), transcribed exactly: a scratch of
// MAX_STACKREF_SCRATCH + 1 entries passed directly to _PyObjectArray_FromStackRefArray, which reserves slot 0 (for
// PY_VECTORCALL_ARGUMENTS_OFFSET), returns scratch + 1 (or malloc + 1 when count > MAX_STACKREF_SCRATCH), and is
// freed from args_ - 1 against temp_.
#define PAAL_MAX_STACKREF_SCRATCH 10

class PaalStackRefArray {
public:
    PaalStackRefArray(_PyStackRef *slots, int count) noexcept
        : args_(_PyObjectArray_FromStackRefArray(slots, count, temp_))
    {
    }

    ~PaalStackRefArray()
    {
        if (args_ != nullptr) {
            _PyObjectArray_Free(args_ - 1, temp_);
        }
    }

    PaalStackRefArray(const PaalStackRefArray &) = delete;
    PaalStackRefArray &operator=(const PaalStackRefArray &) = delete;
    PaalStackRefArray(PaalStackRefArray &&) = delete;
    PaalStackRefArray &operator=(PaalStackRefArray &&) = delete;

    [[nodiscard]] PyObject **get() const noexcept { return args_; }

private:
    PyObject *temp_[PAAL_MAX_STACKREF_SCRATCH + 1] = {};
    PyObject **args_ = nullptr;
};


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

    PaalStackRefArray args_o(arguments, total_args);
    if (args_o.get() == nullptr) {
        return nullptr;
    }

    // args_o[-1] is ours to clobber (the +1 in the scratch), so let the callee use it - as ceval's CALL does; a bound
    // method then prepends self in place instead of allocating a new argument array.
    return PyObject_Vectorcall(
        callable,
        args_o.get(),
        static_cast<size_t>(total_args) | PY_VECTORCALL_ARGUMENTS_OFFSET,
        nullptr
    );
}



// Check whether `tp` has plain object.__class__ (cached or computed in pure C without running Python).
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

static int
paal_setattr_probe_init()
{
    if (_Py_atomic_load_ptr_acquire(&paal_object_setattr) != nullptr) {
        return 0;
    }
    PyObject *probe = PyObject_CallFunction(
        reinterpret_cast<PyObject *>(&PyType_Type),
        "s(O){sO}",
        "_paal_setattr_probe", &PyBaseObject_Type,
        "__setattr__", Py_None
    );
    if (probe == nullptr) {
        return -1;
    }
    paal_slot_tp_setattro = reinterpret_cast<PyTypeObject *>(probe)->tp_setattro;
    Py_DECREF(probe);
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
                self,
                PyStackRef_AsPyObjectBorrow(args[1]),
                PyStackRef_AsPyObjectBorrow(args[2])
            ) < 0) {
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
                reinterpret_cast<PyListObject *>(self),
                Py_NewRef(PyStackRef_AsPyObjectBorrow(args[1]))
            );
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
    if (
        PyType_Check(callable) &&
        (reinterpret_cast<PyTypeObject *>(callable)->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) &&
        reinterpret_cast<PyTypeObject *>(callable)->tp_vectorcall != nullptr &&
        total_args <= PAAL_FAST_ARGS
    ) {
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
        if (
            (flags == METH_FASTCALL || flags == (METH_FASTCALL | METH_KEYWORDS)) &&
            total_args <= PAAL_FAST_ARGS + 1
        ) {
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
    _PyStackRef *kwnames_slot
) {
    PyTypeObject *tp = reinterpret_cast<PyTypeObject *>(PyStackRef_AsPyObjectBorrow(window[0]));
    if (
        !PyStackRef_IsNull(window[1]) ||
        tp->tp_new != PyBaseObject_Type.tp_new ||
        tp->tp_alloc != PyType_GenericAlloc ||
        (tp->tp_flags & (Py_TPFLAGS_HEAPTYPE | Py_TPFLAGS_IS_ABSTRACT)) != Py_TPFLAGS_HEAPTYPE
    ) {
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
    if (
        (code->co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) != CO_OPTIMIZED ||
        (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0 ||
        !_PyThreadState_HasStackSpace(tstate, code->co_framesize)
    ) {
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
        bool ok = paal_bind_args(
            reinterpret_cast<PyFunctionObject *>(init),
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
    bool *from_default_out
) {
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
    _PyStackRef *kwnames_slot
) {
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
        if (
            nkw == 0 &&
            code->co_kwonlyargcount == 0 &&
            total_args >= argcount &&
            (has_varargs || total_args == argcount) &&
            _PyThreadState_HasStackSpace(tstate, code->co_framesize)
        ) {
            PyObject *kwdict = has_varkw ? PyDict_New() : nullptr;
            if (!has_varkw || kwdict != nullptr) {
                Py_ssize_t n_varargs = total_args - argcount;
                PyObject *vartuple = has_varargs ? PyTuple_New(n_varargs) : nullptr;
                if (!has_varargs || vartuple != nullptr) {
                    int nfilled = argcount + has_varargs + has_varkw;
                    _PyInterpreterFrame *callee = paal_frame_push(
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
            tstate,
            window[0],
            nullptr,
            args,
            static_cast<size_t>(total_args - nkw),
            kwnames,
            caller
        );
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
    if (kwnames_slot != nullptr) {
        PyStackRef_XCLOSE(*kwnames_slot);
    }
    return paal_rt_eval_pushed_frame(tstate, callee);
}


static PyObject *paal_call_kw(PyThreadState *tstate, _PyStackRef *slots, int oparg);  // (defined below)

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

    PaalStackRefArray args_o(arguments, total_args);
    if (args_o.get() == nullptr) {
        return nullptr;
    }

    Py_ssize_t nkw = PyTuple_GET_SIZE(kwnames);
    return PyObject_Vectorcall(
        callable,
        args_o.get(),
        static_cast<size_t>(total_args - static_cast<int>(nkw)) | PY_VECTORCALL_ARGUMENTS_OFFSET,
        kwnames
    );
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
    else if (
        PyList_CheckExact(callargs) &&
        _Py_IsOwnedByCurrentThread(callargs) &&
        !_PyObject_GC_IS_SHARED(callargs)
    ) {
        Py_ssize_t sz = PyList_GET_SIZE(callargs);
        if (sz <= PAAL_EX_ARGS) {
            items = _PyList_ITEMS(callargs);
            nargs = sz;
        }
    }
    if (
        nargs >= 0 &&
        (kwargs == nullptr || (PyDict_CheckExact(kwargs) && PyDict_GET_SIZE(kwargs) == 0))
    ) {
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
                if (
                    (code->co_flags & (CO_VARARGS | CO_VARKEYWORDS)) == 0 &&
                    code->co_kwonlyargcount == 0 &&
                    code->co_argcount == n &&
                    _PyThreadState_HasStackSpace(tstate, code->co_framesize)
                ) {
                    _PyInterpreterFrame *callee = paal_frame_push(
                        tstate,
                        PyStackRef_FromPyObjectNew(target),
                        code,
                        code->co_framesize,
                        code->co_nlocalsplus,
                        static_cast<int>(n),
                        caller
                    );
                    for (Py_ssize_t i = 0; i < n; i++) {
                        callee->localsplus[i] = args[i];
                    }
                    return paal_rt_eval_pushed_frame(tstate, callee);
                }
                _PyInterpreterFrame *callee = _PyEvalFramePushAndInit(
                    tstate,
                    PyStackRef_FromPyObjectNew(target),
                    nullptr,
                    args,
                    static_cast<size_t>(n),
                    nullptr,
                    caller
                );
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
//
// When `owner != nullptr` (a slot/inline-value/tuple field owned by `owner`), a cold miss on a cross-thread mortal
// object whose `ob_ref_shared == 0` (no `_Py_REF_MAYBE_WEAKREF` bit yet) acquires `owner`'s critical section once,
// re-checks inline validity and `*src == op`, and takes a reference with `_Py_NewRefWithLock` (setting
// `_Py_REF_MAYBE_WEAKREF` so all subsequent cross-thread reads succeed lock-free in `_Py_TryIncrefCompare`).
static PyObject *
paal_try_incref_compare_strong(PyObject **src, PyObject *op, PyObject *owner)
{
    if (_Py_TryIncrefCompare(src, op)) {
        return op;
    }
    if (owner == nullptr) {
        return nullptr;
    }
    PyObject *res = nullptr;
    Py_BEGIN_CRITICAL_SECTION(owner);
    bool ok = true;
    PyTypeObject *tp = Py_TYPE(owner);
    if ((tp->tp_flags & Py_TPFLAGS_INLINE_VALUES) != 0) {
        char *iv_base = reinterpret_cast<char *>(owner) + tp->tp_basicsize;
        if (reinterpret_cast<char *>(src) >= iv_base) {
            PyDictValues *values = _PyObject_InlineValues(owner);
            ok = values != nullptr && FT_ATOMIC_LOAD_UINT8_RELAXED(values->valid) != 0;
        }
    }
    if (ok) {
        PyObject *cur = static_cast<PyObject *>(_Py_atomic_load_ptr_acquire(src));
        if (cur != nullptr && cur == op) {
            res = _Py_NewRefWithLock(cur);
        }
    }
    Py_END_CRITICAL_SECTION();
    return res;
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

        // Refcounts
        H("paal_close_shared_quiet", paal_close_shared_quiet),
        H("paal_try_incref_compare", paal_try_incref_compare),
        H("paal_try_incref_compare_strong", paal_try_incref_compare_strong),

        // HIR direct entries, spliced-callee frames & noted-types primitive
        H("paal_hir_push_callee", paal_hir_push_callee),
        H("paal_hir_leave_callee", paal_hir_leave_callee),
        H("paal_hir_own_pushed", paal_hir_own_pushed),
        H("paal_hir_finish_pushed", paal_hir_finish_pushed),
        H("paal_hir_frameless_push_deopt", paal_hir_frameless_push_deopt),
        H("paal_hir_frameless_finish", paal_hir_frameless_finish),
        H("paal_hir_note_resume", paal_hir_note_resume),
        H("paal_hir_direct_deopt", paal_hir_direct_deopt),
        H("paal_hir_direct_leave", paal_hir_direct_leave),
        H("paal_hir_gen_ended", paal_hir_gen_ended),
        H("paal_hir_send_ended", paal_hir_send_ended),
        H("paal_hir_deopt_vm", paal_hir_deopt_vm),
        H("paal_feedback_note_type", paal_feedback_note_type),

        // Calls (general fallback shims shared with rt.cc)
        H("paal_call_py", paal_rt_call_py),
        H("paal_call_kw_py", paal_rt_call_kw_py),
        H("paal_call_function_ex", paal_call_function_ex),
        H("paal_rt_call_vec", paal_rt_call_vec),
        H("paal_rt_call_ex", paal_rt_call_ex),
        H("paal_rt_call_map_ctor", paal_rt_call_map_ctor),

        // Watched globals refill (touches C++ PaalGlobalWatch bloom/watcher registry)
        H("paal_global_watch_refill_in", paal_global_watch_refill_in),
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
