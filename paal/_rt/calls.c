// Direct native call dispatch (rt_call_py / rt_call_kw_py / rt_call_vec / rt_call_ex),
// fused `ctor(map(fn, seq))`, direct generator creation, and direct generator resume.

#include "py.h"

#include <assert.h>
#include <stdint.h>

#include "calls.h"
#include "codestate.h"
#include "eval.h"
#include "helpers.h"
#include "raii.h"
#include "reclaim.h"
#include "registry.h"
#include "rt.h"
#include "virtpool.h"

#include "internal/pycore_call.h"        // _Py_CheckFunctionResult
#include "internal/pycore_ceval.h"       // _PyEval_FrameClearAndPop, _PyEval_EvalFrameDefault
#include "internal/pycore_gc.h"          // _PyObject_GC_MAY_BE_TRACKED, _PyObject_GC_UNTRACK
#include "internal/pycore_list.h"        // _PyList_ITEMS, _PyList_GetItemRef
#include "internal/pycore_tuple.h"       // _PyTuple_ITEMS
#include "internal/pycore_typeobject.h"  // _PyType_LookupRef


// === === === //


// === Default function vectorcall & heap-instance `__call__` probe ===


vectorcallfunc default_function_vectorcall = NULL;

// Callable heap-instance `__call__` & plain-class `__init__` probes (captured once at module init):
// when `tp->tp_call == slot_tp_call` and `tp->tp_vectorcall_offset == 0`, calling an instance invokes
// `type(inst).__call__(inst, *args, **kwargs)`; when `tp->tp_init == slot_tp_init`, `tp->tp_new == object_new`,
// `tp->tp_alloc == PyType_GenericAlloc`, calling a class invokes `PyType_GenericAlloc(tp, 0)` + `__init__`.
static ternaryfunc slot_tp_call = NULL;
static initproc slot_tp_init = NULL;
static PyObject *name_call = NULL;
static PyObject *name_init = NULL;


// The vectorcall a function is made with: read off one made here, of an empty code object (see rt.hh).
int
find_default_function_vectorcall(void)
{
    if (default_function_vectorcall != NULL) {
        return 0;
    }

    PYREF code = (PyObject *)(PyCode_NewEmpty("<paal>", "<paal>", 1));
    if (!code) {
        return -1;
    }

    PYREF globals = PyDict_New();
    if (!globals) {
        return -1;
    }

    PYREF func = PyFunction_New(code, globals);
    if (!func) {
        return -1;
    }

    default_function_vectorcall = ((PyFunctionObject *)func)->vectorcall;

    if (slot_tp_call == NULL) {
        PyObject *cname = PyUnicode_InternFromString("__call__");
        if (cname == NULL) {
            return -1;
        }

        PyObject *iname = PyUnicode_InternFromString("__init__");
        if (iname == NULL) {
            Py_DECREF(cname);
            return -1;
        }

        PYREF probe = PyObject_CallFunction(
            (PyObject *)(&PyType_Type),
            "s(O){sOsO}",
            "_rt_call_probe",
            &PyBaseObject_Type,
            "__call__", Py_None,
            "__init__", Py_None
        );

        if (!probe) {
            Py_DECREF(iname);
            Py_DECREF(cname);
            return -1;
        }

        name_call = cname;
        name_init = iname;
        slot_tp_call = ((PyTypeObject *)probe)->tp_call;
        slot_tp_init = ((PyTypeObject *)probe)->tp_init;
    }

    return 0;
}


typedef struct {
    uint32_t seq;
    uint32_t version;
    PyTypeObject *tp;
    PyObject *fn;
} DunderCallEntry;

#define DUNDER_CALL_BITS 6
static DunderCallEntry dunder_call_cache[1 << DUNDER_CALL_BITS];
static DunderCallEntry ctor_init_cache[1 << DUNDER_CALL_BITS];


static inline size_t
dunder_call_slot(PyTypeObject *tp)
{
    return (size_t)(((uintptr_t)tp * UINT64_C(0x9E3779B97F4A7C15)) >> (64 - DUNDER_CALL_BITS));
}


static inline PyObject *
resolve_dunder_cached(PyTypeObject *tp, PyObject *name, DunderCallEntry *table)
{
    uint32_t ver = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
    DunderCallEntry *ce = NULL;

    if (ver != 0) {
        ce = &table[dunder_call_slot(tp)];
        uint32_t s1 = _Py_atomic_load_uint32_acquire(&ce->seq);

        if ((s1 & 1) == 0 && s1 != 0) {
            PyTypeObject *ctp = (PyTypeObject *)(_Py_atomic_load_ptr_relaxed(&ce->tp));
            uint32_t cv = _Py_atomic_load_uint32_relaxed(&ce->version);
            PyObject *cfn = (PyObject *)(_Py_atomic_load_ptr_relaxed(&ce->fn));

#ifdef _Py_THREAD_SANITIZER
            // GCC warns (-Wtsan) on atomic_thread_fence; a seq_cst load of seq orders the preceding
            // __tsan_atomic*_load calls both for the CPU and for TSan without weakening the seqlock.
            uint32_t s2 = _Py_atomic_load_uint32(&ce->seq);
#else
            atomic_thread_fence(memory_order_acquire);
            uint32_t s2 = _Py_atomic_load_uint32_relaxed(&ce->seq);
#endif

            if (
                s1 == s2 && ctp == tp && cv == ver && cfn != NULL &&
                _Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == ver &&
                function_is_plain(cfn)
            ) {
                return Py_NewRef(cfn);
            }
        }
    }

    PyObject *dunder = _PyType_LookupRef(tp, name);
    if (dunder == NULL) {
        if (PyErr_Occurred()) {
            PyErr_Clear();
        }
        return NULL;
    }

    if (Py_TYPE(dunder) == &PyFunction_Type && function_is_plain(dunder)) {
        if (
            ce != NULL &&
            _PyObject_HasDeferredRefcount(dunder) &&
            _Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == ver
        ) {
            uint32_t s = _Py_atomic_load_uint32_relaxed(&ce->seq);

            if ((s & 1) == 0 && _Py_atomic_compare_exchange_uint32(&ce->seq, &s, s + 1)) {
                _Py_atomic_store_ptr_relaxed(&ce->tp, tp);
                _Py_atomic_store_uint32_relaxed(&ce->version, ver);
                _Py_atomic_store_ptr_relaxed(&ce->fn, dunder);
                uint32_t next_s = (s + 2 == 0) ? 2u : (s + 2);
                _Py_atomic_store_uint32_release(&ce->seq, next_s);
            }
        }

        return dunder;
    }

    Py_DECREF(dunder);
    return NULL;
}


static inline PyObject *
resolve_dunder_call(PyObject *callable)
{
    ternaryfunc slot = slot_tp_call;
    if (slot == NULL) {
        return NULL;
    }

    PyTypeObject *tp = Py_TYPE(callable);
    if (tp->tp_call != slot || tp->tp_vectorcall_offset != 0) {
        return NULL;
    }

    return resolve_dunder_cached(tp, name_call, dunder_call_cache);
}


static inline PyObject *
resolve_ctor_init(PyTypeObject *tp)
{
    initproc slot = slot_tp_init;
    if (slot == NULL) {
        return NULL;
    }

    if (
        (Py_TYPE(tp) != &PyType_Type && Py_TYPE(tp)->tp_call != PyType_Type.tp_call) ||
        tp->tp_new != PyBaseObject_Type.tp_new ||
        tp->tp_alloc != PyType_GenericAlloc ||
        tp->tp_init != slot ||
        (tp->tp_flags & (Py_TPFLAGS_HEAPTYPE | Py_TPFLAGS_IS_ABSTRACT)) != Py_TPFLAGS_HEAPTYPE
    ) {
        return NULL;
    }

    return resolve_dunder_cached(tp, name_init, ctor_init_cache);
}


// === Direct-call eligibility, generator creation & frame execution helpers ===


__attribute__((always_inline)) static inline bool
can_fast_var(
    PyObject *func,
    PyCodeObject *code,
    int total_args,
    PyObject **defaults_out,
    Py_ssize_t *missing_out,
    bool *has_varargs,
    bool *has_varkw
) {
    int flags = code->co_flags;
    if ((flags & CO_OPTIMIZED) == 0 || code->co_kwonlyargcount != 0) {
        return false;
    }

    bool va = (flags & CO_VARARGS) != 0;
    bool vk = (flags & CO_VARKEYWORDS) != 0;
    if (!va && !vk) {
        return false;
    }

    int argcount = code->co_argcount;

    if (total_args < argcount) {
        PyObject *defs = ((PyFunctionObject *)func)->func_defaults;
        Py_ssize_t miss = argcount - total_args;
        if (defs == NULL || miss > PyTuple_GET_SIZE(defs)) {
            return false;
        }
        *defaults_out = defs;
        *missing_out = miss;
    }
    else if (!va && total_args != argcount) {
        return false;
    }

    *has_varargs = va;
    *has_varkw = vk;
    return true;
}


// Shared eligibility check for calling a plain Python function's compiled code directly without going through
// paal_helpers_call_{py,kw_py,ex} or PyObject_Vectorcall (docs/69, 70):
//  - thread not disabled, READY hot code state, no tier-up or call_stats, monitoring not active;
//  - argument count matches exact_args, trailing defaults, or fast *args / **kwargs;
//  - data stack, machine stack, and Python recursion depth all have room.
typedef struct {
    CodeState *code_state;
    JitEntry entry;
    PyObject *defaults;
    Py_ssize_t missing;
    bool fast_varargs;
    bool fast_varkw;
} DirectCallPlan;


__attribute__((always_inline)) static inline bool
try_direct_call_ready(
    PyThreadState *tstate,
    PyCodeObject *code,
    CodeState **code_state_out,
    JitEntry *entry_out
) {
    if (tls_disabled) {
        return false;
    }

    CodeState *code_state = find_code_state(NULL, code);
    if (code_state == NULL) {
        return false;
    }

    JitEntry entry = (JitEntry)(_Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry));
    uint64_t live_gen = _Py_atomic_load_uint64_relaxed(&live_generation);
    if (
        entry == NULL ||
        live_gen == 0 ||
        _Py_atomic_load_uint64_relaxed(&code_state->generation) != live_gen ||
        _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at) != 0 ||
        (
            !_Py_atomic_load_int_relaxed(&code_state->run_under_monitoring) &&
            monitoring_active_tstate(tstate, code)
        ) ||
        !_PyThreadState_HasStackSpace(tstate, code_state->framesize) ||
        _Py_MakeRecCheck(tstate) || tstate->py_recursion_remaining <= 0
    ) {
        return false;
    }

    *code_state_out = code_state;
    *entry_out = entry;
    return true;
}


static inline PyGenObject *
make_gen_alloc_and_init_header(
    bool borrow_func,
    PyThreadState *tstate,
    PyFunctionObject *func_obj,
    PyCodeObject *code,
    int nlocalsplus,
    _PyStackRef func_sr
) {
    if (
        _PyCode_CODE(code)[0].op.code != RETURN_GENERATOR ||
        tstate->py_recursion_remaining <= 0 ||
        tstate->coroutine_origin_tracking_depth != 0
    ) {
        return NULL;
    }

    PyGenObject *gen = (PyGenObject *)(_Py_MakeCoro(func_obj));
    if (gen == NULL) {
        PyErr_Clear();
        return NULL;
    }

    _PyInterpreterFrame *gf = &gen->gi_iframe;
    gf->f_executable = PyStackRef_MakeHeapSafe(PyStackRef_FromPyObjectNew((PyObject *)code));
    gf->previous = NULL;

    if (borrow_func) {
        (void)func_sr;
        gf->f_funcobj = PyStackRef_MakeHeapSafe(PyStackRef_FromPyObjectNew((PyObject *)func_obj));
    }
    else {
        gf->f_funcobj = PyStackRef_MakeHeapSafe(func_sr);
    }

    gf->f_globals = func_obj->func_globals;
    gf->f_builtins = func_obj->func_builtins;
    gf->f_locals = NULL;
    gf->frame_obj = NULL;

    if (((_PyThreadStateImpl *)tstate)->tlbc_index == 0) {
        gf->instr_ptr = _PyCode_CODE(code) + 1;
        gf->tlbc_index = 0;
    }
    else {
        _PyFrame_InitializeTLBC(tstate, gf, code);
        gf->instr_ptr++;
    }

    gf->return_offset = 0;
    gf->owner = FRAME_OWNED_BY_GENERATOR;
    gf->visited = 0;

#ifdef Py_DEBUG
    gf->lltrace = 0;
#endif

    gf->stackpointer = gf->localsplus + nlocalsplus;

    return gen;
}


static inline PyObject *
make_gen_in_place_window(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    _PyStackRef *args,
    int total_args,
    PyObject *defaults,
    Py_ssize_t missing,
    PyCodeObject *code,
    int nlocalsplus
) {
    PyFunctionObject *func_obj = (PyFunctionObject *)(PyStackRef_AsPyObjectBorrow(window[0]));

    PyGenObject *gen = make_gen_alloc_and_init_header(false, tstate, func_obj, code, nlocalsplus, window[0]);
    if (gen == NULL) {
        return NULL;
    }

    _PyInterpreterFrame *gf = &gen->gi_iframe;
    for (int i = 0; i < total_args; i++) {
        gf->localsplus[i] = PyStackRef_MakeHeapSafe(args[i]);
    }
    if (missing > 0) {
        Py_ssize_t first = PyTuple_GET_SIZE(defaults) - missing;
        for (Py_ssize_t i = 0; i < missing; i++) {
            gf->localsplus[total_args + i] =
                PyStackRef_MakeHeapSafe(PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(defaults, first + i)));
        }
    }
    for (int i = total_args + (int)missing; i < nlocalsplus; i++) {
        gf->localsplus[i] = PyStackRef_NULL;
    }

    gen->gi_frame_state = FRAME_CREATED;
    caller->stackpointer = window;
    return (PyObject *)gen;
}


static inline PyObject *
make_gen_in_place_borrowed(
    PyThreadState *tstate,
    PyObject *func,
    PyObject *self,
    PyObject *const *items,
    int nargs,
    PyObject *defaults,
    Py_ssize_t missing,
    PyCodeObject *code,
    int nlocalsplus
) {
    PyFunctionObject *func_obj = (PyFunctionObject *)func;

    PyGenObject *gen = make_gen_alloc_and_init_header(true,
        tstate,
        func_obj,
        code,
        nlocalsplus,
        PyStackRef_NULL
    );
    if (gen == NULL) {
        return NULL;
    }

    _PyInterpreterFrame *gf = &gen->gi_iframe;

    int dst = 0;
    if (self != NULL) {
        gf->localsplus[dst++] = PyStackRef_MakeHeapSafe(PyStackRef_FromPyObjectNew(self));
    }
    for (int i = 0; i < nargs; i++) {
        gf->localsplus[dst++] = PyStackRef_MakeHeapSafe(PyStackRef_FromPyObjectNew(items[i]));
    }
    if (missing > 0) {
        Py_ssize_t first = PyTuple_GET_SIZE(defaults) - missing;
        for (Py_ssize_t i = 0; i < missing; i++) {
            gf->localsplus[dst++] =
                PyStackRef_MakeHeapSafe(PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(defaults, first + i)));
        }
    }
    for (int i = dst; i < nlocalsplus; i++) {
        gf->localsplus[i] = PyStackRef_NULL;
    }

    gen->gi_frame_state = FRAME_CREATED;
    return (PyObject *)gen;
}


PyObject *
make_gen_direct_window(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    _PyStackRef *args,
    int total_args,
    PyObject *defaults,
    Py_ssize_t missing,
    CodeState *code_state
) {
    if (
        tls_disabled ||
        _Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry) == NULL
    ) {
        return NULL;
    }

    uint64_t live_gen = _Py_atomic_load_uint64_relaxed(&live_generation);
    PyCodeObject *code = code_state->code;
    if (
        live_gen == 0 || _Py_atomic_load_uint64_relaxed(&code_state->generation) != live_gen ||
        (
            !_Py_atomic_load_int_relaxed(&code_state->run_under_monitoring) &&
            monitoring_active_tstate(tstate, code)
        )
    ) {
        return NULL;
    }

    return make_gen_in_place_window(
        tstate,
        caller,
        window,
        args,
        total_args,
        defaults,
        missing,
        code,
        code_state->nlocalsplus
    );
}


PyObject *
make_gen_direct_borrowed(
    PyThreadState *tstate,
    PyObject *func,
    PyObject *self,
    PyObject *const *items,
    int nargs,
    PyObject *defaults,
    Py_ssize_t missing,
    CodeState *code_state
) {
    if (tls_disabled || _Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry) == NULL) {
        return NULL;
    }

    uint64_t live_gen = _Py_atomic_load_uint64_relaxed(&live_generation);
    PyCodeObject *code = code_state->code;
    if (
        live_gen == 0 || _Py_atomic_load_uint64_relaxed(&code_state->generation) != live_gen ||
        (
            !_Py_atomic_load_int_relaxed(&code_state->run_under_monitoring) &&
            monitoring_active_tstate(tstate, code)
        )
    ) {
        return NULL;
    }

    return make_gen_in_place_borrowed(
        tstate,
        func,
        self,
        items,
        nargs,
        defaults,
        missing,
        code,
        code_state->nlocalsplus
    );
}


__attribute__((always_inline)) static inline bool
try_direct_call_plan(
    PyThreadState *tstate,
    PyObject *func,
    PyCodeObject *code,
    int total_args,
    DirectCallPlan *out
) {
    CodeState *code_state = NULL;
    JitEntry entry = NULL;
    if (!try_direct_call_ready(tstate, code, &code_state, &entry)) {
        return false;
    }

    PyObject *defaults = NULL;
    Py_ssize_t missing = 0;
    bool fast_varargs = false;
    bool fast_varkw = false;
    bool matched = (code_state->exact_args == total_args);

    if (!matched && total_args < code_state->exact_args) {
        PyObject *cand_defaults = ((PyFunctionObject *)func)->func_defaults;
        if (cand_defaults != NULL) {
            Py_ssize_t cand_missing = code_state->exact_args - total_args;
            if (cand_missing <= PyTuple_GET_SIZE(cand_defaults)) {
                defaults = cand_defaults;
                missing = cand_missing;
                matched = true;
            }
        }
    }

    if (!matched) {
        matched = can_fast_var(
            func,
            code,
            total_args,
            &defaults,
            &missing,
            &fast_varargs,
            &fast_varkw
        );
    }

    if (!matched) {
        return false;
    }

    out->code_state = code_state;
    out->entry = entry;
    out->defaults = defaults;
    out->missing = missing;
    out->fast_varargs = fast_varargs;
    out->fast_varkw = fast_varkw;

    return true;
}


__attribute__((always_inline)) static inline void
fill_defaults(
    _PyInterpreterFrame *frame,
    PyObject *defaults,
    int total_args,
    Py_ssize_t missing
) {
    Py_ssize_t first = PyTuple_GET_SIZE(defaults) - missing;
    for (Py_ssize_t i = 0; i < missing; i++) {
        frame->localsplus[total_args + i] = PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(defaults, first + i));
    }
}


// _Py_NO_SANITIZE_FUNCTION: JIT-emitted entry points have no Clang -fsanitize=function type signature prologue.
__attribute__((always_inline)) _Py_NO_SANITIZE_FUNCTION static inline PyObject *
exec_direct_frame_var(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    PyCodeObject *code,
    CodeState *code_state,
    JitEntry entry,
    VirtPool *pool,
    int vargs_slot,
    PyObject *vargs,
    Py_ssize_t n_vargs,
    int kwdict_slot,
    PyObject *kwdict
) {
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
        return make_generator(tstate, frame);
    }

    if (__builtin_expect(frame->tlbc_index != ((_PyThreadStateImpl *)tstate)->tlbc_index, 0)) {
        if (!frame_to_thread_bytecode(tstate, frame)) {
            return _PyEval_EvalFrameDefault(tstate, frame, 0);
        }
    }

    _Py_CODEUNIT *bytecode = frame->instr_ptr;
    ACTIVE_CODE_GUARD(active_guard, tstate, (void *)entry);
    tstate->py_recursion_remaining--;
    frame->previous = tstate->current_frame;
    tstate->current_frame = frame;
    PyObject *result = entry(tstate, frame, code_state, _Py_ThreadId(), bytecode);
    active_code_guard_release(&active_guard);
    leave_recursive_py(tstate);

    if (__builtin_expect(result == deopt_sentinel(), 0)) {
        return resume_in_interpreter(tstate, frame, code_state);
    }

    PyObject *drop0 = NULL;
    PyObject *drop1 = NULL;

    if (
        __builtin_expect(
            frame->owner == FRAME_OWNED_BY_THREAD &&
            frame->frame_obj == NULL &&
            pool != NULL,
            1
        )
    ) {
        if (
            kwdict != NULL &&
            frame->localsplus[kwdict_slot].bits == (uintptr_t)kwdict &&
            virt_dict_reusable(kwdict) &&
            pool->n_dicts < VIRT_POOL_CAP
        ) {
            frame->localsplus[kwdict_slot] = PyStackRef_NULL;
            virt_untrack_for_pool(kwdict);
            pool->empty_dicts[pool->n_dicts++] = kwdict;
        }

        if (
            vargs != NULL &&
            (n_vargs == 1 || n_vargs == 2) &&
            frame->localsplus[vargs_slot].bits == (uintptr_t)vargs &&
            virt_obj_still_unique(vargs)
        ) {
            int *cnt = (n_vargs == 1) ? &pool->n_tuples1 : &pool->n_tuples2;
            PyObject **arr = (n_vargs == 1) ? pool->tuples1 : pool->tuples2;

            if (*cnt < VIRT_POOL_CAP) {
                frame->localsplus[vargs_slot] = PyStackRef_NULL;
                virt_untrack_for_pool(vargs);
                drop0 = PyTuple_GET_ITEM(vargs, 0);
                PyTuple_SET_ITEM(vargs, 0, Py_None);

                if (n_vargs == 2) {
                    drop1 = PyTuple_GET_ITEM(vargs, 1);
                    PyTuple_SET_ITEM(vargs, 1, Py_None);
                }

                arr[(*cnt)++] = vargs;
            }
        }
    }

    tstate->current_frame = frame->previous;
    clear_and_pop_frame(tstate, frame);

    if (drop0 != NULL) {
        Py_DECREF(drop0);
        if (drop1 != NULL) {
            Py_DECREF(drop1);
        }
    }

    return result;
}


__attribute__((always_inline)) _Py_NO_SANITIZE_FUNCTION static inline PyObject *
exec_direct_frame(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    PyCodeObject *code,
    CodeState *code_state,
    JitEntry entry
) {
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
        return make_generator(tstate, frame);
    }

    if (__builtin_expect(frame->tlbc_index != ((_PyThreadStateImpl *)tstate)->tlbc_index, 0)) {
        if (!frame_to_thread_bytecode(tstate, frame)) {
            return _PyEval_EvalFrameDefault(tstate, frame, 0);  // frame has not started: ceval takes it whole
        }
    }

    _Py_CODEUNIT *bytecode = frame->instr_ptr;
    ACTIVE_CODE_GUARD(active_guard, tstate, (void *)entry);
    tstate->py_recursion_remaining--;
    frame->previous = tstate->current_frame;
    tstate->current_frame = frame;
    PyObject *result = entry(tstate, frame, code_state, _Py_ThreadId(), bytecode);
    active_code_guard_release(&active_guard);
    leave_recursive_py(tstate);

    if (__builtin_expect(result == deopt_sentinel(), 0)) {
        return resume_in_interpreter(tstate, frame, code_state);
    }

    tstate->current_frame = frame->previous;
    clear_and_pop_frame(tstate, frame);
    return result;
}


// === Direct-entry CALL / CALL_KW / unpacked *args / CALL_FUNCTION_EX (docs/69, 70) ===


// Fast direct-entry CALL on frame window [callable, self_or_null, args...], consumed on entry (docs/69, 70).
PyObject *
call_py(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg
) {
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);

    // Expand a bound method with empty self slot (ceval's _MAYBE_EXPAND_METHOD, docs/70).
    if (Py_TYPE(callable) == &PyMethod_Type && PyStackRef_IsNull(window[1])) {
        PyObject *func = ((PyMethodObject *)callable)->im_func;
        if (Py_TYPE(func) == &PyFunction_Type) {
            _PyStackRef method = window[0];
            window[1] = PyStackRef_FromPyObjectNew(((PyMethodObject *)callable)->im_self);
            window[0] = PyStackRef_FromPyObjectNew(func);
            PyStackRef_CLOSE(method);
            callable = func;
        }
    }

    PyObject *dunder_ref = NULL;
    if (Py_TYPE(callable) != &PyFunction_Type && PyStackRef_IsNull(window[1])) {
        dunder_ref = resolve_dunder_call(callable);
        if (dunder_ref != NULL) {
            callable = dunder_ref;
        }
    }

    if (Py_TYPE(callable) == &PyFunction_Type && function_is_plain(callable)) {
        PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)callable)->func_code);
        int has_self = dunder_ref != NULL ? 1 : !PyStackRef_IsNull(window[1]);
        int total_args = oparg + has_self;

        DirectCallPlan plan = {0};
        if (try_direct_call_plan(tstate, callable, code, total_args, &plan)) {
            if (dunder_ref != NULL) {
                window[1] = window[0];
                window[0] = PyStackRef_FromPyObjectSteal(dunder_ref);
                dunder_ref = NULL;
            }

            _PyStackRef *args = window + 2 - has_self;

            if (
                !plan.fast_varargs &&
                !plan.fast_varkw &&
                __builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)
            ) {
                PyObject *gen = make_gen_in_place_window(
                    tstate,
                    caller,
                    window,
                    args,
                    total_args,
                    plan.defaults,
                    plan.missing,
                    code,
                    plan.code_state->nlocalsplus
                );

                if (gen != NULL) {
                    return gen;
                }
            }

            PyObject *vargs = NULL;
            PyObject *kwdict = NULL;
            VirtPool *pool = NULL;
            int argcount = code->co_argcount;
            Py_ssize_t n_vargs = 0;
            bool is_gen = (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0;

            if (plan.fast_varargs) {
                n_vargs = total_args > argcount ? (total_args - argcount) : 0;
                vargs = is_gen ? PyTuple_New(n_vargs) : virt_take_tuple(tstate, &pool, n_vargs);
                if (vargs == NULL) {
                    PyErr_Clear();
                    return helpers_call_py(tstate, caller, window, oparg);
                }
            }

            if (plan.fast_varkw) {
                kwdict = is_gen ? PyDict_New() : virt_take_empty_dict(tstate, &pool);
                if (kwdict == NULL) {
                    Py_XDECREF(vargs);
                    PyErr_Clear();
                    return helpers_call_py(tstate, caller, window, oparg);
                }
            }

            int init_locals = (plan.fast_varargs || plan.fast_varkw)
                ? (argcount + (plan.fast_varargs ? 1 : 0) + (plan.fast_varkw ? 1 : 0))
                : (total_args + (int)(plan.missing));

            _PyInterpreterFrame *frame = frame_push(
                tstate,
                window[0],
                code,
                plan.code_state->framesize,
                plan.code_state->nlocalsplus,
                init_locals,
                caller
            );

            if (plan.fast_varargs || plan.fast_varkw) {
                int pos_n = total_args < argcount ? total_args : argcount;
                for (int i = 0; i < pos_n; i++) {
                    frame->localsplus[i] = args[i];
                }

                if (plan.missing > 0) {
                    fill_defaults(frame, plan.defaults, total_args, plan.missing);
                }

                int slot = argcount;
                int vargs_slot = -1;
                int kwdict_slot = -1;

                if (plan.fast_varargs) {
                    for (int i = argcount; i < total_args; i++) {
                        PyTuple_SET_ITEM(vargs, i - argcount, PyStackRef_AsPyObjectSteal(args[i]));
                    }
                    virt_finish_tuple(vargs);
                    vargs_slot = slot;
                    frame->localsplus[slot++] = PyStackRef_FromPyObjectSteal(vargs);
                }

                if (plan.fast_varkw) {
                    kwdict_slot = slot;
                    frame->localsplus[slot] = PyStackRef_FromPyObjectSteal(kwdict);
                }

                caller->stackpointer = window;

                return exec_direct_frame_var(
                    tstate,
                    frame,
                    code,
                    plan.code_state,
                    plan.entry,
                    pool,
                    vargs_slot,
                    vargs,
                    n_vargs,
                    kwdict_slot,
                    kwdict
                );
            }

            for (int i = 0; i < total_args; i++) {
                frame->localsplus[i] = args[i];
            }

            if (plan.missing > 0) {
                fill_defaults(frame, plan.defaults, total_args, plan.missing);
            }

            caller->stackpointer = window;

            return exec_direct_frame(tstate, frame, code, plan.code_state, plan.entry);
        }

        // Positional call to a function with kwonly defaults (and optional *args / **kwargs, e.g. json.loads).
        if ((code->co_flags & CO_OPTIMIZED) != 0 && code->co_kwonlyargcount > 0) {
            bool has_va = (code->co_flags & CO_VARARGS) != 0;
            bool has_vk = (code->co_flags & CO_VARKEYWORDS) != 0;
            int argcount = code->co_argcount;

            if (has_va || total_args <= argcount) {
                CodeState *code_state = NULL;
                JitEntry entry = NULL;
                _PyStackRef bound[MAX_BOUND];
                bool from_default[MAX_BOUND];

                if (try_direct_call_ready(tstate, code, &code_state, &entry)) {
                    if (dunder_ref != NULL) {
                        window[1] = window[0];
                    }

                    _PyStackRef *args = window + 2 - has_self;
                    int pos_bind = total_args < argcount ? total_args : argcount;

                    if (
                        bind_args(
                            (PyFunctionObject *)callable,
                            code,
                            args,
                            pos_bind,
                            NULL,
                            bound,
                            from_default
                        )
                    ) {
                        int nparams = argcount + code->co_kwonlyargcount;
                        PyObject *vargs = NULL;
                        PyObject *kwdict = NULL;
                        VirtPool *pool = NULL;
                        Py_ssize_t n_vargs = 0;
                        bool is_gen = (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0;
                        bool alloc_ok = true;

                        if (has_va) {
                            n_vargs = total_args > argcount ? (total_args - argcount) : 0;
                            vargs = is_gen ? PyTuple_New(n_vargs) : virt_take_tuple(tstate, &pool, n_vargs);
                            if (vargs == NULL) {
                                PyErr_Clear();
                                alloc_ok = false;
                            }
                        }

                        if (alloc_ok && has_vk) {
                            kwdict = is_gen ? PyDict_New() : virt_take_empty_dict(tstate, &pool);
                            if (kwdict == NULL) {
                                Py_XDECREF(vargs);
                                PyErr_Clear();
                                alloc_ok = false;
                            }
                        }

                        if (alloc_ok) {
                            if (dunder_ref != NULL) {
                                window[0] = PyStackRef_FromPyObjectSteal(dunder_ref);
                                dunder_ref = NULL;
                            }

                            int init_locals = nparams + (has_va ? 1 : 0) + (has_vk ? 1 : 0);

                            _PyInterpreterFrame *frame = frame_push(
                                tstate,
                                window[0],
                                code,
                                code_state->framesize,
                                code_state->nlocalsplus,
                                init_locals,
                                caller
                            );

                            for (int i = 0; i < nparams; i++) {
                                frame->localsplus[i] = bound[i];
                            }

                            int slot = nparams;
                            int vargs_slot = -1;
                            int kwdict_slot = -1;

                            if (has_va) {
                                for (int i = argcount; i < total_args; i++) {
                                    PyTuple_SET_ITEM(vargs, i - argcount, PyStackRef_AsPyObjectSteal(args[i]));
                                }
                                virt_finish_tuple(vargs);
                                vargs_slot = slot;
                                frame->localsplus[slot++] = PyStackRef_FromPyObjectSteal(vargs);
                            }

                            if (has_vk) {
                                kwdict_slot = slot;
                                frame->localsplus[slot] = PyStackRef_FromPyObjectSteal(kwdict);
                            }

                            caller->stackpointer = window;

                            if (has_va || has_vk) {
                                return exec_direct_frame_var(
                                    tstate,
                                    frame,
                                    code,
                                    code_state,
                                    entry,
                                    pool,
                                    vargs_slot,
                                    vargs,
                                    n_vargs,
                                    kwdict_slot,
                                    kwdict
                                );
                            }

                            return exec_direct_frame(tstate, frame, code, code_state, entry);
                        }

                        for (int j = 0; j < nparams; j++) {
                            if (from_default[j]) {
                                PyStackRef_CLOSE(bound[j]);
                            }
                        }
                    }

                    if (dunder_ref != NULL) {
                        window[1] = PyStackRef_NULL;
                    }
                }
            }
        }
    }

    if (dunder_ref == NULL && PyStackRef_IsNull(window[1]) && oparg <= 10) {
        PyTypeObject *ctp = Py_TYPE(callable);
        if (ctp != &PyFunction_Type && ctp != &PyType_Type && ctp != &PyMethod_Type) {
            vectorcallfunc vc = PyVectorcall_Function(callable);
            if (vc != NULL) {
                PyObject *args_o[11];
                for (int i = 0; i < oparg; i++) {
                    args_o[i + 1] = PyStackRef_AsPyObjectBorrow(window[2 + i]);
                }

                PyObject *res = vc(
                    callable,
                    args_o + 1,
                    (size_t)oparg | PY_VECTORCALL_ARGUMENTS_OFFSET,
                    NULL
                );
                res = _Py_CheckFunctionResult(tstate, callable, res, NULL);

                for (int i = 2 + oparg - 1; i >= 0; i--) {
                    _PyStackRef tmp = window[i];
                    window[i] = PyStackRef_NULL;
                    PyStackRef_XCLOSE(tmp);
                }

                caller->stackpointer = window;
                return res;
            }
        }
    }

    Py_XDECREF(dunder_ref);
    return helpers_call_py(tstate, caller, window, oparg);
}

RT_HELPER("rt_call_py", call_py);


static inline PyObject *
finish_ctor_init_result(PyObject *self, PyObject *init_res)
{
    if (init_res == NULL) {
        Py_DECREF(self);
        return NULL;
    }

    if (__builtin_expect(init_res != Py_None, 0)) {
        PyErr_Format(PyExc_TypeError, "__init__() should return None, not '%.200s'", Py_TYPE(init_res)->tp_name);
        Py_DECREF(init_res);
        Py_DECREF(self);
        return NULL;
    }

    Py_DECREF(init_res);
    return self;
}


// Fast direct-entry CALL_KW on frame window [callable, self_or_null, args..., kwnames], consumed on entry.
__attribute__((noinline)) static bool
call_kw_ctor(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    PyTypeObject *tp,
    PyObject **out_res
) {
    PyObject *init = resolve_ctor_init(tp);
    if (init == NULL) {
        return false;
    }

    PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)init)->func_code);
    if (
        (code->co_flags & (CO_OPTIMIZED | CO_VARARGS | CO_VARKEYWORDS)) == CO_OPTIMIZED &&
        (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) == 0
    ) {
        CodeState *code_state = NULL;
        JitEntry entry = NULL;

        if (try_direct_call_ready(tstate, code, &code_state, &entry)) {
            PyObject *kwnames = PyStackRef_AsPyObjectBorrow(window[2 + oparg]);
            int nkw = (int)(PyTuple_GET_SIZE(kwnames));
            _PyStackRef bound[MAX_BOUND];
            bool from_default[MAX_BOUND];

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

            if (ok) {
                int nparams = code->co_argcount + code->co_kwonlyargcount;

                PyObject *self = PyType_GenericAlloc(tp, 0);
                if (self == NULL) {
                    for (int j = 1; j < nparams; j++) {
                        if (from_default[j]) {
                            PyStackRef_CLOSE(bound[j]);
                        }
                    }

                    Py_DECREF(init);

                    for (int i = 2 + oparg; i >= 0; i--) {
                        _PyStackRef tmp = window[i];
                        window[i] = PyStackRef_NULL;
                        PyStackRef_XCLOSE(tmp);
                    }

                    caller->stackpointer = window;
                    *out_res = NULL;
                    return true;
                }

                if (nparams <= 7) {
                    PyObject *a[7];
                    a[0] = self;
                    for (int j = 1; j < nparams; j++) {
                        a[j] = PyStackRef_AsPyObjectBorrow(bound[j]);
                    }

                    PyObject *fl_res = NULL;
                    if (invoke_frameless_raw(tstate, caller, init, code_state, a, nparams, &fl_res)) {
                        for (int j = 1; j < nparams; j++) {
                            if (from_default[j]) {
                                PyStackRef_CLOSE(bound[j]);
                            }
                        }

                        Py_DECREF(init);

                        for (int i = 2 + oparg; i >= 0; i--) {
                            _PyStackRef tmp = window[i];
                            window[i] = PyStackRef_NULL;
                            PyStackRef_XCLOSE(tmp);
                        }

                        caller->stackpointer = window;
                        *out_res = finish_ctor_init_result(self, fl_res);
                        return true;
                    }
                }

                _PyInterpreterFrame *frame = frame_push(
                    tstate,
                    PyStackRef_FromPyObjectSteal(init),
                    code,
                    code_state->framesize,
                    code_state->nlocalsplus,
                    nparams,
                    caller
                );

                frame->localsplus[0] = PyStackRef_FromPyObjectNew(self);
                for (int j = 1; j < nparams; j++) {
                    frame->localsplus[j] = bound[j];
                }

                _PyStackRef cls_ref = window[0];
                _PyStackRef kwn_ref = window[2 + oparg];
                caller->stackpointer = window;
                PyStackRef_CLOSE(cls_ref);
                PyStackRef_XCLOSE(kwn_ref);

                PyObject *init_res = exec_direct_frame(tstate, frame, code, code_state, entry);
                *out_res = finish_ctor_init_result(self, init_res);
                return true;
            }
        }
    }

    Py_DECREF(init);
    return false;
}


PyObject *
call_kw_py(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg
) {
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);

    if (Py_TYPE(callable) == &PyMethod_Type && PyStackRef_IsNull(window[1])) {
        PyObject *func = ((PyMethodObject *)callable)->im_func;
        if (Py_TYPE(func) == &PyFunction_Type) {
            _PyStackRef method = window[0];
            window[1] = PyStackRef_FromPyObjectNew(((PyMethodObject *)callable)->im_self);
            window[0] = PyStackRef_FromPyObjectNew(func);
            PyStackRef_CLOSE(method);
            callable = func;
        }
    }

    // Fast path for plain heap-class construction with keyword args: `cls(*args, **kwargs)`.
    if (PyType_Check(callable) && PyStackRef_IsNull(window[1])) {
        PyObject *ctor_res = NULL;
        if (call_kw_ctor(tstate, caller, window, oparg, (PyTypeObject *)callable, &ctor_res)) {
            return ctor_res;
        }
    }

    PyObject *dunder_ref = NULL;
    if (Py_TYPE(callable) != &PyFunction_Type && PyStackRef_IsNull(window[1])) {
        dunder_ref = resolve_dunder_call(callable);
        if (dunder_ref != NULL) {
            callable = dunder_ref;
        }
    }

    if (Py_TYPE(callable) == &PyFunction_Type && function_is_plain(callable)) {
        PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)callable)->func_code);

        if ((code->co_flags & (CO_OPTIMIZED | CO_VARARGS | CO_VARKEYWORDS)) == CO_OPTIMIZED) {
            CodeState *code_state = NULL;
            JitEntry entry = NULL;

            if (try_direct_call_ready(tstate, code, &code_state, &entry)) {
                int has_self = dunder_ref != NULL ? 1 : !PyStackRef_IsNull(window[1]);
                if (dunder_ref != NULL) {
                    window[1] = window[0];
                }

                int total_args = oparg + has_self;
                _PyStackRef *args = window + 2 - has_self;
                PyObject *kwnames = PyStackRef_AsPyObjectBorrow(window[2 + oparg]);
                int nkw = (int)(PyTuple_GET_SIZE(kwnames));
                _PyStackRef bound[MAX_BOUND];
                bool from_default[MAX_BOUND];

                if (
                    bind_args(
                        (PyFunctionObject *)callable,
                        code,
                        args,
                        total_args - nkw,
                        kwnames,
                        bound,
                        from_default
                    )
                ) {
                    int nparams = code->co_argcount + code->co_kwonlyargcount;

                    if (
                        nparams <= 7 &&
                        (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) == 0
                    ) {
                        PyObject *a[7];
                        for (int j = 0; j < nparams; j++) {
                            a[j] = PyStackRef_AsPyObjectBorrow(bound[j]);
                        }

                        PyObject *fl_res = NULL;
                        if (invoke_frameless_raw(tstate, caller, callable, code_state, a, nparams, &fl_res)) {
                            if (dunder_ref != NULL) {
                                window[1] = PyStackRef_NULL;
                            }

                            for (int j = 0; j < nparams; j++) {
                                if (from_default[j]) {
                                    PyStackRef_CLOSE(bound[j]);
                                }
                            }

                            Py_XDECREF(dunder_ref);

                            for (int i = 2 + oparg; i >= 0; i--) {
                                _PyStackRef tmp = window[i];
                                window[i] = PyStackRef_NULL;
                                PyStackRef_XCLOSE(tmp);
                            }

                            caller->stackpointer = window;
                            return fl_res;
                        }
                    }

                    if (dunder_ref != NULL) {
                        window[0] = PyStackRef_FromPyObjectSteal(dunder_ref);
                        dunder_ref = NULL;
                    }

                    _PyInterpreterFrame *frame = frame_push(
                        tstate,
                        window[0],
                        code,
                        code_state->framesize,
                        code_state->nlocalsplus,
                        nparams,
                        caller
                    );

                    for (int i = 0; i < nparams; i++) {
                        frame->localsplus[i] = bound[i];
                    }

                    caller->stackpointer = window;
                    PyStackRef_XCLOSE(window[2 + oparg]);
                    return exec_direct_frame(tstate, frame, code, code_state, entry);
                }

                if (dunder_ref != NULL) {
                    window[1] = PyStackRef_NULL;
                }
            }
        }
    }

    Py_XDECREF(dunder_ref);
    return helpers_call_kw_py(tstate, caller, window, oparg);
}

RT_HELPER("rt_call_kw_py", call_kw_py);


// Helper to invoke a callee's frameless register-passing entry (`fast_frameless_entry`) from C direct-call paths
// (`rt_call_vec` / `rt_call_ex`) with exact positional arguments (`0..7`), zero `_PyInterpreterFrame`,
// and zero argument refcount churn (borrowed `self` + `items` remain alive in caller until return).
__attribute__((always_inline)) _Py_NO_SANITIZE_FUNCTION static inline bool
try_call_frameless(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    PyObject *func,
    PyCodeObject *code,
    const DirectCallPlan *plan,
    PyObject *self,
    PyObject *const *items,
    int nargs,
    int total_args,
    PyObject **result_out
) {
    if (
        plan->fast_varargs ||
        plan->fast_varkw ||
        plan->missing != 0 ||
        total_args > 7 ||
        (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0
    ) {
        return false;
    }

    PyObject *a[7];
    int k = 0;
    if (self != NULL) {
        a[k++] = self;
    }
    for (int i = 0; i < nargs; i++) {
        a[k++] = items[i];
    }

    return invoke_frameless_raw(tstate, caller, func, plan->code_state, a, total_args, result_out);
}


// Helper to populate frame->localsplus (and optional *args tuple / **kwargs dict) from borrowed `self` + items.
__attribute__((always_inline)) static inline void
fill_borrowed_args(
    _PyInterpreterFrame *frame,
    PyObject *vargs,
    PyObject *kwdict,
    int argcount,
    PyObject *self,
    PyObject *const *items,
    int nargs,
    const DirectCallPlan *plan,
    int total_args,
    bool reuse_vargs
) {
    if (plan->fast_varargs || plan->fast_varkw) {
        if (!reuse_vargs) {
            int dst = 0;
            int vdst = 0;

            if (self != NULL) {
                if (dst < argcount) {
                    frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(self);
                }
                else {
                    assert(vargs != NULL);
                    PyTuple_SET_ITEM(vargs, vdst++, Py_NewRef(self));
                }
            }

            for (int i = 0; i < nargs; i++) {
                if (dst < argcount) {
                    frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(items[i]);
                }
                else {
                    assert(vargs != NULL);
                    PyTuple_SET_ITEM(vargs, vdst++, Py_NewRef(items[i]));
                }
            }

            if (plan->fast_varargs) {
                virt_finish_tuple(vargs);
            }

            if (plan->missing > 0) {
                fill_defaults(frame, plan->defaults, total_args, plan->missing);
            }
        }

        int slot = argcount;

        if (plan->fast_varargs) {
            frame->localsplus[slot++] = PyStackRef_FromPyObjectSteal(vargs);
        }

        if (plan->fast_varkw) {
            frame->localsplus[slot] = PyStackRef_FromPyObjectSteal(kwdict);
        }
    }
    else {
        int dst = 0;
        if (self != NULL) {
            frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(self);
        }
        for (int i = 0; i < nargs; i++) {
            frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(items[i]);
        }

        if (plan->missing > 0) {
            fill_defaults(frame, plan->defaults, total_args, plan->missing);
        }
    }
}


// Fast direct-entry call for an unpacked virtual *args buffer `vec = [callable, arg0..arg{nargs-1}]` of borrowed
// stackrefs on the C stack (`caller->stackpointer` is already popped below the call window). Does NOT consume `vec`.
PyObject *
call_vec(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *vec,
    int nargs
) {
    PyObject *orig_callable = PyStackRef_AsPyObjectBorrow(vec[0]);
    PyObject *callable = orig_callable;
    PyObject *self = NULL;
    PyObject *dunder_ref = NULL;

    if (Py_TYPE(callable) == &PyMethod_Type) {
        PyObject *func = ((PyMethodObject *)callable)->im_func;
        if (Py_TYPE(func) == &PyFunction_Type) {
            self = ((PyMethodObject *)callable)->im_self;
            callable = func;
        }
    }
    else if (Py_TYPE(callable) != &PyFunction_Type) {
        dunder_ref = resolve_dunder_call(callable);
        if (dunder_ref != NULL) {
            self = callable;
            callable = dunder_ref;
        }
    }

    int total_args = nargs + (self != NULL ? 1 : 0);

    if (Py_TYPE(callable) == &PyFunction_Type && function_is_plain(callable)) {
        PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)callable)->func_code);

        DirectCallPlan plan = {0};
        if (try_direct_call_plan(tstate, callable, code, total_args, &plan)) {
            PyObject *items[12];
            for (int i = 0; i < nargs; i++) {
                items[i] = PyStackRef_AsPyObjectBorrow(vec[i + 1]);
            }

            PyObject *fl_res = NULL;
            if (
                try_call_frameless(
                    tstate,
                    caller,
                    callable,
                    code,
                    &plan,
                    self,
                    items,
                    nargs,
                    total_args,
                    &fl_res
                )
            ) {
                Py_XDECREF(dunder_ref);
                return fl_res;
            }

            bool is_gen = (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0;
            if (!plan.fast_varargs && !plan.fast_varkw && __builtin_expect(is_gen, 0)) {
                PyObject *gen = make_gen_in_place_borrowed(
                    tstate,
                    callable,
                    self,
                    items,
                    nargs,
                    plan.defaults,
                    plan.missing,
                    code,
                    plan.code_state->nlocalsplus
                );

                if (gen != NULL) {
                    Py_XDECREF(dunder_ref);
                    return gen;
                }
            }

            PyObject *vargs = NULL;
            PyObject *kwdict = NULL;
            VirtPool *pool = NULL;
            int argcount = code->co_argcount;
            Py_ssize_t n_vargs = 0;
            bool alloc_ok = true;

            if (plan.fast_varargs) {
                n_vargs = total_args > argcount ? (total_args - argcount) : 0;
                vargs = is_gen ? PyTuple_New(n_vargs) : virt_take_tuple(tstate, &pool, n_vargs);
                if (vargs == NULL) {
                    PyErr_Clear();
                    alloc_ok = false;
                }
            }

            if (alloc_ok && plan.fast_varkw) {
                kwdict = is_gen ? PyDict_New() : virt_take_empty_dict(tstate, &pool);
                if (kwdict == NULL) {
                    Py_XDECREF(vargs);
                    PyErr_Clear();
                    alloc_ok = false;
                }
            }

            if (alloc_ok) {
                int init_locals = (plan.fast_varargs || plan.fast_varkw)
                    ? (argcount + (plan.fast_varargs ? 1 : 0) + (plan.fast_varkw ? 1 : 0))
                    : (total_args + (int)(plan.missing));

                _PyStackRef fn_ref = dunder_ref != NULL
                    ? PyStackRef_FromPyObjectSteal(dunder_ref)
                    : PyStackRef_FromPyObjectNew(callable);

                _PyInterpreterFrame *frame = frame_push(
                    tstate,
                    fn_ref,
                    code,
                    plan.code_state->framesize,
                    plan.code_state->nlocalsplus,
                    init_locals,
                    caller
                );

                fill_borrowed_args(
                    frame,
                    vargs,
                    kwdict,
                    argcount,
                    self,
                    items,
                    nargs,
                    &plan,
                    total_args,
                    false
                );

                if (plan.fast_varargs || plan.fast_varkw) {
                    int vargs_slot = plan.fast_varargs ? argcount : -1;
                    int kwdict_slot = plan.fast_varkw ? (argcount + (plan.fast_varargs ? 1 : 0)) : -1;

                    return exec_direct_frame_var(
                        tstate,
                        frame,
                        code,
                        plan.code_state,
                        plan.entry,
                        pool,
                        vargs_slot,
                        vargs,
                        n_vargs,
                        kwdict_slot,
                        kwdict
                    );
                }

                return exec_direct_frame(tstate, frame, code, plan.code_state, plan.entry);
            }
        }
    }

    if (dunder_ref != NULL) {
        Py_DECREF(dunder_ref);
        callable = orig_callable;
        self = NULL;
        total_args = nargs;
    }

    PyObject *args_o_buf[12];
    PyObject *strong_callable = Py_NewRef(callable);
    int dst = 0;

    if (self != NULL) {
        args_o_buf[1 + dst++] = Py_NewRef(self);
    }
    for (int i = 0; i < nargs; i++) {
        args_o_buf[1 + dst++] = Py_NewRef(PyStackRef_AsPyObjectBorrow(vec[i + 1]));
    }

    PyObject *res = PyObject_Vectorcall(
        strong_callable,
        args_o_buf + 1,
        (size_t)total_args | PY_VECTORCALL_ARGUMENTS_OFFSET,
        NULL
    );

    for (int i = total_args - 1; i >= 0; i--) {
        Py_DECREF(args_o_buf[1 + i]);
    }
    Py_DECREF(strong_callable);
    return res;
}

RT_HELPER("rt_call_vec", call_vec);


// Extract up to 8 `(exact str key, val)` pairs from an exact `PyDictObject` for `call_ex` fast paths.
// Returns count `0..8` (owned strong refs in `out_k`/`out_v` when `owned_out` is set), or `-1` on bailout.
static inline int
extract_kwargs_dict(PyObject *kwargs, PyObject **out_k, PyObject **out_v, bool *owned_out)
{
    if (kwargs == NULL) {
        *owned_out = false;
        return 0;
    }

    if (!PyDict_CheckExact(kwargs)) {
        return -1;
    }

    bool priv =
        _Py_IsOwnedByCurrentThread(kwargs) &&
        kwargs->ob_ref_local == 1 &&
        _Py_atomic_load_ssize_relaxed(&kwargs->ob_ref_shared) == 0 &&
        !PyMutex_IsLocked(&kwargs->ob_mutex);
    int n = 0;

    if (priv) {
        Py_ssize_t sz = PyDict_GET_SIZE(kwargs);
        if (sz > 8) {
            return -1;
        }

        if (sz == 0) {
            *owned_out = false;
            return 0;
        }

        Py_ssize_t pos = 0;
        PyObject *k = NULL;
        PyObject *v = NULL;
        while (PyDict_Next(kwargs, &pos, &k, &v)) {
            if (!PyUnicode_CheckExact(k) || n >= 8) {
                return -1;
            }
            out_k[n] = k;
            out_v[n] = v;
            n++;
        }

        *owned_out = false;
        return n;
    }

    bool ok = true;

    Py_BEGIN_CRITICAL_SECTION(kwargs);
    Py_ssize_t sz = PyDict_GET_SIZE(kwargs);
    if (sz > 8) {
        ok = false;
    }
    else if (sz > 0) {
        Py_ssize_t pos = 0;
        PyObject *k = NULL;
        PyObject *v = NULL;
        while (PyDict_Next(kwargs, &pos, &k, &v)) {
            if (!PyUnicode_CheckExact(k) || n >= 8) {
                ok = false;
                break;
            }
            out_k[n] = Py_NewRef(k);
            out_v[n] = Py_NewRef(v);
            n++;
        }
    }
    Py_END_CRITICAL_SECTION();

    if (!ok) {
        for (int i = 0; i < n; i++) {
            Py_DECREF(out_k[i]);
            Py_DECREF(out_v[i]);
        }
        return -1;
    }

    *owned_out = (n > 0);
    return n;
}


// Bind borrowed `(self_or_null, items[0..nargs-1], kw_k[0..nkw-1], kw_v[0..nkw-1])` into new strong stackrefs
// `bound[0..nparams-1]`, plus extra-kw indices in `extra_idx[0..*n_extra-1]` when `CO_VARKEYWORDS` is set.
// If `reserve_self_slot` is true (constructor `__init__`), slot 0 is reserved (left NULL for the caller's newly
// allocated `self`) so keywords naming `self` fail cleanly as duplicates.
static inline bool
bind_borrowed_dict_args(
    PyFunctionObject *func,
    PyCodeObject *code,
    PyObject *self,
    bool reserve_self_slot,
    PyObject *const *items,
    int nargs,
    PyObject *const *kw_k,
    PyObject *const *kw_v,
    int nkw,
    _PyStackRef *bound,
    int *extra_idx,
    int *n_extra_out
) {
    int flags = code->co_flags;
    if ((flags & CO_OPTIMIZED) == 0) {
        return false;
    }

    bool has_va = (flags & CO_VARARGS) != 0;
    bool has_vk = (flags & CO_VARKEYWORDS) != 0;
    int argcount = code->co_argcount;
    int nparams = argcount + code->co_kwonlyargcount;
    if (nparams > MAX_BOUND) {
        return false;
    }

    int has_self = (self != NULL || reserve_self_slot) ? 1 : 0;
    int npos = has_self + nargs;
    if (!has_va && npos > argcount) {
        return false;
    }

    if (reserve_self_slot && argcount < 1) {
        return false;
    }

    for (int j = 0; j < nparams; j++) {
        bound[j] = PyStackRef_NULL;
    }

    int dst = 0;
    if (reserve_self_slot) {
        bound[dst++] = PyStackRef_None;  // sentinel placeholder so kwarg 'self' triggers duplicate check
    }
    else if (self != NULL && dst < argcount) {
        bound[dst++] = PyStackRef_FromPyObjectNew(self);
    }

    for (int i = 0; i < nargs && dst < argcount; i++) {
        bound[dst++] = PyStackRef_FromPyObjectNew(items[i]);
    }

    PyObject **varnames = ((PyTupleObject *)(code->co_localsplusnames))->ob_item;
    int posonly = code->co_posonlyargcount;
    int n_extra = 0;

    for (int i = 0; i < nkw; i++) {
        PyObject *keyword = kw_k[i];
        int found = -1;

        for (int j = posonly; j < nparams; j++) {
            if (varnames[j] == keyword) {
                found = j;
                break;
            }
        }

        if (found < 0) {
            bool kw_str = PyUnicode_CheckExact(keyword);
            bool kw_interned = kw_str && PyUnicode_CHECK_INTERNED(keyword) != 0;
            Py_ssize_t kw_len = kw_str ? PyUnicode_GET_LENGTH(keyword) : -1;

            for (int j = posonly; j < nparams; j++) {
                PyObject *vn = varnames[j];
                if (!PyUnicode_CheckExact(vn)) {
                    continue;
                }
                if (kw_interned && PyUnicode_CHECK_INTERNED(vn) != 0) {
                    continue;
                }
                if (kw_len >= 0 && PyUnicode_GET_LENGTH(vn) != kw_len) {
                    continue;
                }
                if (PyUnicode_Compare(vn, keyword) == 0) {
                    found = j;
                    break;
                }
            }

            PyErr_Clear();
        }

        if (found >= 0) {
            if (!PyStackRef_IsNull(bound[found])) {
                goto fail;
            }
            bound[found] = PyStackRef_FromPyObjectNew(kw_v[i]);
        }
        else if (has_vk) {
            extra_idx[n_extra++] = i;
        }
        else {
            goto fail;
        }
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
                goto fail;
            }
            bound[j] = PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(defaults, j - first_default));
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
    }

    if (reserve_self_slot) {
        bound[0] = PyStackRef_NULL;
    }

    *n_extra_out = n_extra;
    return true;

fail:
    for (int j = (reserve_self_slot ? 1 : 0); j < nparams; j++) {
        if (!PyStackRef_IsNull(bound[j])) {
            PyStackRef_CLOSE(bound[j]);
        }
    }
    return false;
}


static inline void
release_kw_refs_opt(PyObject *const *kw_k, PyObject *const *kw_v, int nkw, bool *kw_owned_io)
{
    if (kw_owned_io != NULL && *kw_owned_io) {
        *kw_owned_io = false;
        for (int i = 0; i < nkw; i++) {
            Py_DECREF(kw_k[i]);
            Py_DECREF(kw_v[i]);
        }
    }
}


__attribute__((noinline)) static bool
call_ex_ctor(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    PyTypeObject *tp,
    PyObject *const *items,
    int nargs,
    PyObject *const *kw_k,
    PyObject *const *kw_v,
    int nkw,
    bool *kw_owned_io,
    PyObject **out_res
) {
    PyObject *init = resolve_ctor_init(tp);
    if (init == NULL) {
        return false;
    }

    PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)init)->func_code);
    if (
        (code->co_flags & (CO_OPTIMIZED | CO_VARARGS | CO_VARKEYWORDS)) == CO_OPTIMIZED &&
        (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) == 0
    ) {
        CodeState *code_state = NULL;
        JitEntry entry = NULL;

        if (try_direct_call_ready(tstate, code, &code_state, &entry)) {
            _PyStackRef bound[MAX_BOUND];
            int extra_idx[8];
            int n_extra = 0;

            if (
                bind_borrowed_dict_args(
                    (PyFunctionObject *)init,
                    code,
                    NULL,
                    /*reserve_self_slot=*/true,
                    items,
                    nargs,
                    kw_k,
                    kw_v,
                    nkw,
                    bound,
                    extra_idx,
                    &n_extra
                )
            ) {
                int nparams = code->co_argcount + code->co_kwonlyargcount;
                release_kw_refs_opt(kw_k, kw_v, nkw, kw_owned_io);

                PyObject *self = PyType_GenericAlloc(tp, 0);
                if (self == NULL) {
                    for (int j = 1; j < nparams; j++) {
                        PyStackRef_CLOSE(bound[j]);
                    }
                    Py_DECREF(init);
                    *out_res = NULL;
                    return true;
                }

                if (nparams <= 7) {
                    PyObject *a[7];
                    a[0] = self;
                    for (int j = 1; j < nparams; j++) {
                        a[j] = PyStackRef_AsPyObjectBorrow(bound[j]);
                    }

                    PyObject *fl_res = NULL;
                    if (invoke_frameless_raw(tstate, caller, init, code_state, a, nparams, &fl_res)) {
                        for (int j = 1; j < nparams; j++) {
                            PyStackRef_CLOSE(bound[j]);
                        }
                        Py_DECREF(init);
                        *out_res = finish_ctor_init_result(self, fl_res);
                        return true;
                    }
                }

                _PyInterpreterFrame *frame = frame_push(
                    tstate,
                    PyStackRef_FromPyObjectSteal(init),
                    code,
                    code_state->framesize,
                    code_state->nlocalsplus,
                    nparams,
                    caller
                );

                frame->localsplus[0] = PyStackRef_FromPyObjectNew(self);
                for (int j = 1; j < nparams; j++) {
                    frame->localsplus[j] = bound[j];
                }

                PyObject *init_res = exec_direct_frame(tstate, frame, code, code_state, entry);
                *out_res = finish_ctor_init_result(self, init_res);
                return true;
            }
        }
    }

    Py_DECREF(init);
    return false;
}


__attribute__((noinline)) static bool
call_ex_c_vectorcall(
    PyThreadState *tstate,
    PyObject *func,
    PyObject *const *items,
    int nargs,
    bool is_exact_tuple,
    PyObject **out_res
) {
    vectorcallfunc vc = PyVectorcall_Function(func);
    if (vc == NULL) {
        return false;
    }

    PyObject *res = NULL;
    if (is_exact_tuple) {
        res = vc(func, items, (size_t)nargs, NULL);
    }
    else {
        PyObject *strong_args[8];
        for (int i = 0; i < nargs; i++) {
            strong_args[i] = Py_NewRef(items[i]);
        }

        res = vc(func, strong_args, (size_t)nargs, NULL);

        for (int i = nargs - 1; i >= 0; i--) {
            Py_DECREF(strong_args[i]);
        }
    }

    *out_res = _Py_CheckFunctionResult(tstate, func, res, NULL);
    return true;
}


__attribute__((noinline)) static bool
call_ex_dict_fn(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    PyObject *target,
    PyCodeObject *code,
    PyObject *self,
    PyObject **dunder_ref_io,
    PyObject *const *items,
    int nargs,
    PyObject *const *kw_k,
    PyObject *const *kw_v,
    int nkw,
    bool *kw_owned_io,
    PyObject **out_res
) {
    CodeState *code_state = NULL;
    JitEntry entry = NULL;
    if (!try_direct_call_ready(tstate, code, &code_state, &entry)) {
        return false;
    }

    _PyStackRef bound[MAX_BOUND];
    int extra_idx[8];
    int n_extra = 0;

    if (
        !bind_borrowed_dict_args(
            (PyFunctionObject *)target,
            code,
            self,
            /*reserve_self_slot=*/false,
            items,
            nargs,
            kw_k,
            kw_v,
            nkw,
            bound,
            extra_idx,
            &n_extra
        )
    ) {
        return false;
    }

    int argcount = code->co_argcount;
    int nparams = argcount + code->co_kwonlyargcount;
    int total_args = nargs + (self != NULL ? 1 : 0);
    bool has_va = (code->co_flags & CO_VARARGS) != 0;
    bool has_vk = (code->co_flags & CO_VARKEYWORDS) != 0;
    bool is_gen = (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0;

    if (!has_va && !has_vk && !is_gen && nparams <= 7) {
        release_kw_refs_opt(kw_k, kw_v, nkw, kw_owned_io);

        PyObject *a[7];
        for (int j = 0; j < nparams; j++) {
            a[j] = PyStackRef_AsPyObjectBorrow(bound[j]);
        }

        PyObject *fl_res = NULL;
        if (invoke_frameless_raw(tstate, caller, target, code_state, a, nparams, &fl_res)) {
            for (int j = 0; j < nparams; j++) {
                PyStackRef_CLOSE(bound[j]);
            }

            Py_XDECREF(*dunder_ref_io);
            *dunder_ref_io = NULL;
            *out_res = fl_res;
            return true;
        }
    }

    PyObject *vargs = NULL;
    PyObject *kwdict = NULL;
    VirtPool *pool = NULL;
    Py_ssize_t n_vargs = 0;
    bool alloc_ok = true;

    if (has_va) {
        n_vargs = total_args > argcount ? (total_args - argcount) : 0;
        vargs = is_gen ? PyTuple_New(n_vargs) : virt_take_tuple(tstate, &pool, n_vargs);
        if (vargs == NULL) {
            PyErr_Clear();
            alloc_ok = false;
        }
    }

    if (alloc_ok && has_vk) {
        if (n_extra == 0) {
            kwdict = is_gen ? PyDict_New() : virt_take_empty_dict(tstate, &pool);
        }
        else {
            kwdict = _PyDict_NewPresized(n_extra);
            if (kwdict != NULL) {
                for (int ei = 0; ei < n_extra; ei++) {
                    int idx = extra_idx[ei];
                    if (PyDict_SetItem(kwdict, kw_k[idx], kw_v[idx]) < 0) {
                        Py_CLEAR(kwdict);
                        break;
                    }
                }
            }
        }

        if (kwdict == NULL) {
            Py_XDECREF(vargs);
            PyErr_Clear();
            alloc_ok = false;
        }
    }

    if (alloc_ok) {
        int init_locals = nparams + (has_va ? 1 : 0) + (has_vk ? 1 : 0);
        PyObject *dunder_ref = *dunder_ref_io;
        *dunder_ref_io = NULL;
        _PyStackRef fn_ref = dunder_ref != NULL
            ? PyStackRef_FromPyObjectSteal(dunder_ref)
            : PyStackRef_FromPyObjectNew(target);

        _PyInterpreterFrame *frame = frame_push(
            tstate,
            fn_ref,
            code,
            code_state->framesize,
            code_state->nlocalsplus,
            init_locals,
            caller
        );

        for (int j = 0; j < nparams; j++) {
            frame->localsplus[j] = bound[j];
        }

        int slot = nparams;
        int vargs_slot = -1;
        int kwdict_slot = -1;

        if (has_va) {
            int vdst = 0;
            int pos_skip = (self != NULL) ? 1 : 0;
            if (self != NULL && argcount == 0) {
                PyTuple_SET_ITEM(vargs, vdst++, Py_NewRef(self));
            }

            int start_i = argcount > pos_skip ? (argcount - pos_skip) : 0;
            for (int i = start_i; i < nargs; i++) {
                PyTuple_SET_ITEM(vargs, vdst++, Py_NewRef(items[i]));
            }
            virt_finish_tuple(vargs);

            vargs_slot = slot;
            frame->localsplus[slot++] = PyStackRef_FromPyObjectSteal(vargs);
        }

        if (has_vk) {
            kwdict_slot = slot;
            frame->localsplus[slot] = PyStackRef_FromPyObjectSteal(kwdict);
        }

        release_kw_refs_opt(kw_k, kw_v, nkw, kw_owned_io);

        if (has_va || has_vk) {
            *out_res = exec_direct_frame_var(
                tstate,
                frame,
                code,
                code_state,
                entry,
                pool,
                vargs_slot,
                vargs,
                n_vargs,
                kwdict_slot,
                n_extra == 0 ? kwdict : NULL
            );
        }
        else {
            *out_res = exec_direct_frame(tstate, frame, code, code_state, entry);
        }

        return true;
    }

    for (int j = 0; j < nparams; j++) {
        PyStackRef_CLOSE(bound[j]);
    }
    return false;
}


__attribute__((noinline)) static bool
call_ex_with_kwargs(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    PyObject *func,
    PyObject *bound_self,
    PyObject *const *items,
    int nargs,
    bool is_exact_tuple,
    PyObject *kwargs,
    PyObject **out_res
) {
    PyObject *kw_k[8];
    PyObject *kw_v[8];
    bool kw_owned = false;
    int nkw = extract_kwargs_dict(kwargs, kw_k, kw_v, &kw_owned);
    if (nkw < 0) {
        return false;
    }

    if (bound_self == NULL && PyType_Check(func)) {
        bool ok = call_ex_ctor(
            tstate,
            caller,
            (PyTypeObject *)func,
            items,
            nargs,
            kw_k,
            kw_v,
            nkw,
            &kw_owned,
            out_res
        );
        release_kw_refs_opt(kw_k, kw_v, nkw, &kw_owned);
        return ok;
    }

    if (
        nkw == 0 &&
        bound_self == NULL &&
        Py_TYPE(func) != &PyFunction_Type &&
        Py_TYPE(func) != &PyMethod_Type
    ) {
        bool ok = call_ex_c_vectorcall(tstate, func, items, nargs, is_exact_tuple, out_res);
        release_kw_refs_opt(kw_k, kw_v, nkw, &kw_owned);
        return ok;
    }

    PyObject *target = func;
    PyObject *self = bound_self;
    PyObject *dunder_ref = NULL;

    if (self == NULL && Py_TYPE(func) == &PyMethod_Type) {
        target = ((PyMethodObject *)func)->im_func;
        self = ((PyMethodObject *)func)->im_self;
    }
    else if (self == NULL && Py_TYPE(func) != &PyFunction_Type) {
        dunder_ref = resolve_dunder_call(func);
        if (dunder_ref != NULL) {
            self = func;
            target = dunder_ref;
        }
    }

    bool ok = false;
    if (Py_TYPE(target) == &PyFunction_Type && function_is_plain(target)) {
        PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)target)->func_code);
        ok = call_ex_dict_fn(
            tstate,
            caller,
            target,
            code,
            self,
            &dunder_ref,
            items,
            nargs,
            kw_k,
            kw_v,
            nkw,
            &kw_owned,
            out_res
        );
    }

    Py_XDECREF(dunder_ref);
    release_kw_refs_opt(kw_k, kw_v, nkw, &kw_owned);
    return ok;
}


typedef struct {
    PyObject **arr;
    int n;
} CallsListCopyGuard;

static inline void
calls_list_copy_clear(CallsListCopyGuard *g)
{
    int count = g->n;
    g->n = 0;
    for (int i = 0; i < count; i++) {
        Py_DECREF(g->arr[i]);
    }
}


// Fast direct-entry CALL_FUNCTION_EX on lent frame window [func, self_or_null, callargs, kwargs_or_null].
// Accepts both exact tuple and critical-section-snapshotted exact list `callargs` (e.g. `f(a, *rest)`), optional
// `window[1]` bound self from `VirtualBoundMethod` (`CallEx(bound=True)`) without allocating a `PyMethodObject`,
// small exact-`str` `kwargs` dicts (<= 8 entries), plain heap-class constructors (`cls(*args, **kwargs)`),
// keyword-only default functions, and C vectorcall targets.
PyObject *
call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window)
{
    PyObject *func = PyStackRef_AsPyObjectBorrow(window[0]);
    PyObject *bound_self = PyStackRef_IsNull(window[1]) ? NULL : PyStackRef_AsPyObjectBorrow(window[1]);
    PyObject *callargs = PyStackRef_AsPyObjectBorrow(window[2]);
    PyObject *kwargs = PyStackRef_IsNull(window[3]) ? NULL : PyStackRef_AsPyObjectBorrow(window[3]);
    PyObject *const *items = NULL;
    int nargs = -1;
    PyObject *list_copy[8];
    __attribute__((cleanup(calls_list_copy_clear))) CallsListCopyGuard list_guard = {list_copy, 0};

    bool kwargs_ok = kwargs == NULL || PyDict_CheckExact(kwargs);
    bool is_exact_tuple = PyTuple_CheckExact(callargs);

    if (kwargs_ok) {
        if (is_exact_tuple) {
            Py_ssize_t sz = PyTuple_GET_SIZE(callargs);
            if (sz <= 8) {
                items = _PyTuple_ITEMS(callargs);
                nargs = (int)sz;
            }
        }
        else if (PyList_CheckExact(callargs)) {
            Py_BEGIN_CRITICAL_SECTION(callargs);
            Py_ssize_t sz = PyList_GET_SIZE(callargs);
            if (sz <= 8) {
                PyObject *const *src = _PyList_ITEMS(callargs);
                for (Py_ssize_t i = 0; i < sz; i++) {
                    list_copy[i] = Py_NewRef(src[i]);
                }
                list_guard.n = (int)sz;
                items = list_copy;
                nargs = (int)sz;
            }
            Py_END_CRITICAL_SECTION();
        }
    }

    if (nargs >= 0) {
        if (__builtin_expect(kwargs != NULL, 0)) {
            PyObject *kw_res = NULL;
            if (
                call_ex_with_kwargs(
                    tstate,
                    caller,
                    func,
                    bound_self,
                    items,
                    nargs,
                    is_exact_tuple,
                    kwargs,
                    &kw_res
                )
            ) {
                return kw_res;
            }
        }
        else {
            PyObject *target = func;
            PyObject *self = bound_self;
            PyObject *dunder_ref = NULL;

            if (self == NULL && Py_TYPE(func) != &PyFunction_Type) {
                if (Py_TYPE(func) == &PyMethod_Type) {
                    target = ((PyMethodObject *)func)->im_func;
                    self = ((PyMethodObject *)func)->im_self;
                }
                else if (PyType_Check(func)) {
                    PyObject *ctor_res = NULL;
                    if (
                        call_ex_ctor(
                            tstate,
                            caller,
                            (PyTypeObject *)func,
                            items,
                            nargs,
                            NULL,
                            NULL,
                            0,
                            NULL,
                            &ctor_res
                        )
                    ) {
                        return ctor_res;
                    }
                }
                else {
                    PyObject *vc_res = NULL;
                    if (call_ex_c_vectorcall(tstate, func, items, nargs, is_exact_tuple, &vc_res)) {
                        return vc_res;
                    }

                    dunder_ref = resolve_dunder_call(func);
                    if (dunder_ref != NULL) {
                        self = func;
                        target = dunder_ref;
                    }
                }
            }

            if (Py_TYPE(target) == &PyFunction_Type && function_is_plain(target)) {
                PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)target)->func_code);
                int total_args = nargs + (self != NULL ? 1 : 0);

                DirectCallPlan plan = {0};
                if (try_direct_call_plan(tstate, target, code, total_args, &plan)) {
                    if (is_exact_tuple) {
                        PyObject *fl_res = NULL;
                        if (
                            try_call_frameless(
                                tstate,
                                caller,
                                target,
                                code,
                                &plan,
                                self,
                                items,
                                nargs,
                                total_args,
                                &fl_res
                            )
                        ) {
                            Py_XDECREF(dunder_ref);
                            return fl_res;
                        }
                    }

                    bool is_gen = (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0;
                    if (!plan.fast_varargs && !plan.fast_varkw && __builtin_expect(is_gen, 0)) {
                        PyObject *gen = make_gen_in_place_borrowed(
                            tstate,
                            target,
                            self,
                            items,
                            nargs,
                            plan.defaults,
                            plan.missing,
                            code,
                            plan.code_state->nlocalsplus
                        );

                        if (gen != NULL) {
                            Py_XDECREF(dunder_ref);
                            return gen;
                        }
                    }

                    PyObject *vargs = NULL;
                    PyObject *kwdict = NULL;
                    VirtPool *pool = NULL;
                    int argcount = code->co_argcount;
                    Py_ssize_t n_vargs = 0;
                    bool reuse_callargs = false;
                    bool alloc_ok = true;

                    if (plan.fast_varargs) {
                        if (!is_gen && argcount == 0 && self == NULL && is_exact_tuple) {
                            vargs = Py_NewRef(callargs);
                            reuse_callargs = true;
                        }
                        else {
                            n_vargs = total_args > argcount ? (total_args - argcount) : 0;
                            vargs = is_gen ? PyTuple_New(n_vargs) : virt_take_tuple(tstate, &pool, n_vargs);
                            if (vargs == NULL) {
                                PyErr_Clear();
                                alloc_ok = false;
                            }
                        }
                    }

                    if (alloc_ok && plan.fast_varkw) {
                        kwdict = is_gen ? PyDict_New() : virt_take_empty_dict(tstate, &pool);
                        if (kwdict == NULL) {
                            Py_XDECREF(vargs);
                            PyErr_Clear();
                            alloc_ok = false;
                        }
                    }

                    if (alloc_ok) {
                        int init_locals = (plan.fast_varargs || plan.fast_varkw)
                            ? (argcount + (plan.fast_varargs ? 1 : 0) + (plan.fast_varkw ? 1 : 0))
                            : (total_args + (int)(plan.missing));

                        _PyStackRef fn_ref = dunder_ref != NULL
                            ? PyStackRef_FromPyObjectSteal(dunder_ref)
                            : PyStackRef_FromPyObjectNew(target);

                        _PyInterpreterFrame *frame = frame_push(
                            tstate,
                            fn_ref,
                            code,
                            plan.code_state->framesize,
                            plan.code_state->nlocalsplus,
                            init_locals,
                            caller
                        );

                        fill_borrowed_args(
                            frame,
                            vargs,
                            kwdict,
                            argcount,
                            self,
                            items,
                            nargs,
                            &plan,
                            total_args,
                            reuse_callargs
                        );

                        calls_list_copy_clear(&list_guard);

                        if (plan.fast_varargs || plan.fast_varkw) {
                            int vargs_slot = (plan.fast_varargs && !reuse_callargs) ? argcount : -1;
                            int kwdict_slot = plan.fast_varkw ? (argcount + (plan.fast_varargs ? 1 : 0)) : -1;

                            return exec_direct_frame_var(
                                tstate,
                                frame,
                                code,
                                plan.code_state,
                                plan.entry,
                                pool,
                                vargs_slot,
                                reuse_callargs ? NULL : vargs,
                                n_vargs,
                                kwdict_slot,
                                kwdict
                            );
                        }

                        return exec_direct_frame(
                            tstate,
                            frame,
                            code,
                            plan.code_state,
                            plan.entry
                        );
                    }
                }
                else if (code->co_kwonlyargcount > 0) {
                    PyObject *kwo_res = NULL;
                    if (
                        call_ex_dict_fn(
                            tstate,
                            caller,
                            target,
                            code,
                            self,
                            &dunder_ref,
                            items,
                            nargs,
                            NULL,
                            NULL,
                            0,
                            NULL,
                            &kwo_res
                        )
                    ) {
                        return kwo_res;
                    }
                }
            }

            Py_XDECREF(dunder_ref);
        }
    }

    calls_list_copy_clear(&list_guard);

    if (bound_self != NULL) {
        PYREF method = (PyMethod_New(func, bound_self));
        if (!method) {
            return NULL;
        }

        _PyStackRef tmp[4] = {
            PyStackRef_FromPyObjectBorrow(method),
            PyStackRef_NULL,
            window[2],
            window[3],
        };

        return helpers_call_ex(tstate, caller, tmp);
    }

    return helpers_call_ex(tstate, caller, window);
}

RT_HELPER("rt_call_ex", call_ex);


// === Fused `ctor(map(fn, seq))` & `functools.partial` offset discovery ===


static PyTypeObject *partial_type = NULL;
static PyObject *partial_placeholder = NULL;
static Py_ssize_t partial_func_off = -1;
static Py_ssize_t partial_args_off = -1;
static Py_ssize_t partial_kw_off = -1;


static Py_ssize_t
member_obj_offset(PyTypeObject *tp, const char *name)
{
    PYREF key = (PyUnicode_FromString(name));
    if (!key) {
        PyErr_Clear();
        return -1;
    }

    PYREF descr = _PyType_LookupRef(tp, key);
    if (!descr) {
        if (PyErr_Occurred()) {
            PyErr_Clear();
        }
        return -1;
    }

    Py_ssize_t off = -1;
    if (Py_TYPE(descr) == &PyMemberDescr_Type) {
        PyMemberDescrObject *md = (PyMemberDescrObject *)descr;
        PyMemberDef *dm = md->d_member;
        if (
            (dm->type == Py_T_OBJECT_EX || dm->type == _Py_T_OBJECT) &&
            dm->offset > 0 &&
            PyType_IsSubtype(tp, md->d_common.d_type)
        ) {
            off = dm->offset;
        }
    }

    return off;
}


static bool
partial_setup(PyTypeObject *type)
{
    if (type == NULL) {
        return false;
    }

    if (_Py_atomic_load_ptr_acquire(&partial_type) == type) {
        return true;
    }

    Py_ssize_t f_off = member_obj_offset(type, "func");
    Py_ssize_t a_off = member_obj_offset(type, "args");
    Py_ssize_t k_off = member_obj_offset(type, "keywords");
    if (f_off <= 0 || a_off <= 0 || k_off <= 0) {
        return false;
    }

    PYREF ft_mod = PyImport_ImportModule("_functools");
    if (ft_mod == NULL) {
        PyErr_Clear();
        return false;
    }

    PYREF ph = PyObject_GetAttrString(ft_mod, "Placeholder");
    if (ph == NULL) {
        PyErr_Clear();
        return false;
    }

    RUNTIME_LOCK_GUARD();
    if (partial_type == NULL) {
        partial_func_off = f_off;
        partial_args_off = a_off;
        partial_kw_off = k_off;
        partial_placeholder = Py_NewRef(ph);
        Py_INCREF(type);
        _Py_atomic_store_ptr_release(&partial_type, type);
    }

    return partial_type == type;
}


static PyObject *
py_partial_setup(PyObject *Py_UNUSED(module), PyObject *arg)
{
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "partial_setup expects a type");
        return NULL;
    }

    return PyBool_FromLong(partial_setup((PyTypeObject *)arg));
}

RT_METHOD(
    partial_setup,
    py_partial_setup,
    METH_O,
    PyDoc_STR("Discover member offsets of functools.partial for fused CallMapCtor fast path.")
);


// Fused `ctor(map(fn, seq))`: `args_buf` carries 3 stackrefs [ctor, fn, seq] stolen by this helper (caller's
// stackpointer is already popped below the 6-slot window). When `ctor` is exact `list` or `tuple`, `seq` is exact
// `list` or `tuple`, and `fn` (optionally wrapped in `functools.partial` / bound method / callable instance) targets
// a compiled direct-entry function, loops directly over `seq` invoking `exec_direct_frame` per element without
// allocating `map`, `list_iterator`/`tuple_iterator`, or traversing `map_next -> partial_vectorcall -> eval_frame`.
static inline void
maybe_untrack_fresh_tuple(PyObject *op)
{
    if (op == NULL || !PyTuple_CheckExact(op) || !_PyObject_GC_IS_TRACKED(op)) {
        return;
    }

    Py_ssize_t n = PyTuple_GET_SIZE(op);
    if (n == 0) {
        return;
    }

    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *el = PyTuple_GET_ITEM(op, i);
        if (el == NULL || _PyObject_GC_MAY_BE_TRACKED(el)) {
            return;
        }
    }

    _PyObject_GC_UNTRACK(op);
}


typedef struct {
    PyThreadState *tstate;
    const DirectCallPlan *plan;
    PyObject *target;
    PyObject *orig_code;
    PyObject *orig_defaults;
    uintptr_t expected_ivers;
    bool is_partial;
    PyObject *fn_obj;
    PyObject *orig_p_func;
    PyObject *p_args;
    PyObject *orig_p_kw;
    PyObject *dunder_inst;
    PyTypeObject *orig_call_tp;
    uint32_t orig_call_ver;
    bool direct_ok;
} MapCtorDirectCtx;

static inline bool
map_ctor_direct_still_ok(MapCtorDirectCtx *c)
{
    if (!c->direct_ok) {
        return false;
    }

    if (
        _Py_atomic_load_ptr_relaxed(&c->plan->code_state->fast_direct_entry) != c->plan->entry ||
        ((PyFunctionObject *)c->target)->func_code != c->orig_code ||
        ((PyFunctionObject *)c->target)->func_defaults != c->orig_defaults ||
        !function_is_plain(c->target) ||
        _Py_atomic_load_uintptr_relaxed(&c->tstate->eval_breaker) != c->expected_ivers ||
        _Py_MakeRecCheck(c->tstate) ||
        c->tstate->py_recursion_remaining <= 0
    ) {
        c->direct_ok = false;
        return false;
    }

    if (c->dunder_inst != NULL) {
        if (
            c->orig_call_ver == 0 ||
            Py_TYPE(c->dunder_inst) != c->orig_call_tp ||
            _Py_atomic_load_uint_relaxed(&c->orig_call_tp->tp_version_tag) != c->orig_call_ver
        ) {
            c->direct_ok = false;
            return false;
        }
    }

    if (c->is_partial) {
        PyObject *pf = *(PyObject **)((char *)c->fn_obj + partial_func_off);
        PyObject *pa = *(PyObject **)((char *)c->fn_obj + partial_args_off);
        PyObject *pk = *(PyObject **)((char *)c->fn_obj + partial_kw_off);

        if (
            pf != c->orig_p_func ||
            pa != c->p_args ||
            pk != c->orig_p_kw ||
            (pk != NULL && PyDict_GET_SIZE(pk) != 0)
        ) {
            c->direct_ok = false;
            return false;
        }
    }

    return true;
}


PyObject *
call_map_ctor(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *args_buf)
{
    PYREF ctor = PyStackRef_AsPyObjectSteal(args_buf[0]);
    PYREF fn_obj = PyStackRef_AsPyObjectSteal(args_buf[1]);
    PYREF seq_obj = PyStackRef_AsPyObjectSteal(args_buf[2]);

    bool is_list_ctor = (ctor == (PyObject *)(&PyList_Type));
    bool is_tuple_ctor = (ctor == (PyObject *)(&PyTuple_Type));
    bool is_seq_tuple = PyTuple_CheckExact(seq_obj);
    bool is_seq_list = !is_seq_tuple && PyList_CheckExact(seq_obj);

    if ((is_list_ctor || is_tuple_ctor) && (is_seq_tuple || is_seq_list)) {
        PyObject *inner = fn_obj;
        PYREF p_args_ref = NULL;
        PyObject *orig_p_func = NULL;
        PyObject *orig_p_kw = NULL;
        PyObject *const *prefix_items = NULL;
        int n_prefix = 0;
        bool is_partial = false;

        PyTypeObject *pt = (PyTypeObject *)(_Py_atomic_load_ptr_acquire(&partial_type));
        if (pt != NULL && Py_TYPE(fn_obj) == pt) {
            PyObject *pf = *(PyObject **)((char *)fn_obj + partial_func_off);
            PyObject *pa = *(PyObject **)((char *)fn_obj + partial_args_off);
            PyObject *pk = *(PyObject **)((char *)fn_obj + partial_kw_off);

            if (
                pf != NULL &&
                pa != NULL &&
                PyTuple_CheckExact(pa) &&
                PyTuple_GET_SIZE(pa) <= 4 &&
                (pk == NULL || (PyDict_CheckExact(pk) && PyDict_GET_SIZE(pk) == 0))
            ) {
                PyObject *const *pa_items = _PyTuple_ITEMS(pa);
                Py_ssize_t pa_n = PyTuple_GET_SIZE(pa);
                PyObject *ph = partial_placeholder;
                bool has_placeholder = false;

                for (Py_ssize_t j = 0; j < pa_n; j++) {
                    if (pa_items[j] == ph) {
                        has_placeholder = true;
                        break;
                    }
                }

                if (!has_placeholder) {
                    inner = pf;
                    pyref_reset(&p_args_ref, Py_XNewRef(pa));
                    orig_p_func = pf;
                    orig_p_kw = pk;
                    prefix_items = pa_items;
                    n_prefix = (int)(pa_n);
                    is_partial = true;
                }
            }
        }

        PyObject *target = inner;
        PyObject *self_obj = NULL;
        PYREF dunder_ref = NULL;
        PyObject *dunder_inst = NULL;
        PyTypeObject *orig_call_tp = NULL;
        uint32_t orig_call_ver = 0;

        if (Py_TYPE(inner) == &PyMethod_Type) {
            target = ((PyMethodObject *)inner)->im_func;
            self_obj = ((PyMethodObject *)inner)->im_self;
        }
        else if (Py_TYPE(inner) != &PyFunction_Type) {
            pyref_reset(&dunder_ref, resolve_dunder_call(inner));
            if (dunder_ref) {
                self_obj = inner;
                target = dunder_ref;
                dunder_inst = inner;
                orig_call_tp = Py_TYPE(inner);
                orig_call_ver = _Py_atomic_load_uint_relaxed(&orig_call_tp->tp_version_tag);
            }
        }

        if (Py_TYPE(target) == &PyFunction_Type && function_is_plain(target)) {
            PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)target)->func_code);
            int has_self = self_obj != NULL ? 1 : 0;
            int total_args = has_self + n_prefix + 1;
            DirectCallPlan plan = {0};

            if (
                try_direct_call_plan(tstate, target, code, total_args, &plan) &&
                !plan.fast_varargs &&
                !plan.fast_varkw &&
                (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) == 0
            ) {
                PYREF target_ref = Py_XNewRef(target);
                PYREF self_ref = Py_XNewRef(self_obj);
                (void)target_ref;
                (void)self_ref;

                int init_locals = total_args + (int)(plan.missing);
                MapCtorDirectCtx dctx = {
                    .tstate = tstate,
                    .plan = &plan,
                    .target = target,
                    .orig_code = (PyObject *)code,
                    .orig_defaults = ((PyFunctionObject *)target)->func_defaults,
                    .expected_ivers = _Py_atomic_load_uintptr_relaxed(&clean_ivers),
                    .is_partial = is_partial,
                    .fn_obj = fn_obj,
                    .orig_p_func = orig_p_func,
                    .p_args = p_args_ref,
                    .orig_p_kw = orig_p_kw,
                    .dunder_inst = dunder_inst,
                    .orig_call_tp = orig_call_tp,
                    .orig_call_ver = orig_call_ver,
                    .direct_ok = true,
                };

                PyObject *result = NULL;
                bool can_fl = (total_args <= 7 && plan.missing == 0);

                // Buffer mapped values outside any GC-tracked container while user callbacks run. Pre-allocating a
                // GC-tracked list/tuple before running `fn_obj` exposes NULL slots or an unlocked list to
                // `gc.get_objects()` (and violates CPython 3.15t's `ensure_shared_on_resize` invariant on resize).
                PyObject *stack_buf[32];
                PyObject **vals = stack_buf;
                Py_ssize_t count = 0;
                Py_ssize_t cap = (Py_ssize_t)(sizeof(stack_buf) / sizeof(stack_buf[0]));
                bool ok = true;

                if (is_seq_tuple) {
                    Py_ssize_t n = PyTuple_GET_SIZE(seq_obj);
                    if (n > cap) {
                        if ((size_t)n > (size_t)PY_SSIZE_T_MAX / sizeof(PyObject *)) {
                            PyErr_NoMemory();
                            ok = false;
                        }
                        else {
                            vals = (PyObject **)PyMem_Malloc((size_t)n * sizeof(PyObject *));
                            if (vals == NULL) {
                                PyErr_NoMemory();
                                ok = false;
                            }
                            else {
                                cap = n;
                            }
                        }
                    }

                    if (ok) {
                        for (Py_ssize_t i = 0; i < n; i++) {
                            PyObject *item = PyTuple_GET_ITEM(seq_obj, i);
                            PyObject *val = NULL;

                            if (i == 0 || map_ctor_direct_still_ok(&dctx)) {
                                bool ran_fl = false;

                                if (can_fl) {
                                    PyObject *a[7];
                                    int k = 0;
                                    if (has_self) {
                                        a[k++] = self_obj;
                                    }
                                    for (int j = 0; j < n_prefix; j++) {
                                        a[k++] = prefix_items[j];
                                    }
                                    a[k++] = item;

                                    ran_fl = invoke_frameless_raw(
                                        tstate,
                                        caller,
                                        target,
                                        plan.code_state,
                                        a,
                                        k,
                                        &val
                                    );
                                }

                                if (!ran_fl) {
                                    _PyInterpreterFrame *frame = frame_push(
                                        tstate,
                                        PyStackRef_FromPyObjectNew(target),
                                        code,
                                        plan.code_state->framesize,
                                        plan.code_state->nlocalsplus,
                                        init_locals,
                                        caller
                                    );

                                    int slot = 0;
                                    if (has_self) {
                                        frame->localsplus[slot++] = PyStackRef_FromPyObjectNew(self_obj);
                                    }
                                    for (int j = 0; j < n_prefix; j++) {
                                        frame->localsplus[slot++] = PyStackRef_FromPyObjectNew(prefix_items[j]);
                                    }
                                    frame->localsplus[slot] = PyStackRef_FromPyObjectNew(item);

                                    if (plan.missing > 0) {
                                        fill_defaults(frame, plan.defaults, total_args, plan.missing);
                                    }

                                    val = exec_direct_frame(
                                        tstate,
                                        frame,
                                        code,
                                        plan.code_state,
                                        plan.entry
                                    );
                                }
                            }
                            else {
                                val = PyObject_Vectorcall(fn_obj, &item, 1, NULL);
                            }

                            if (val == NULL) {
                                ok = false;
                                break;
                            }

                            vals[count++] = val;
                        }
                    }
                }
                else {
                    for (Py_ssize_t i = 0; ; i++) {
                        PyObject *item = _PyList_GetItemRef((PyListObject *)seq_obj, i);
                        if (item == NULL) {
                            break;
                        }

                        PyObject *val = NULL;

                        if (i == 0 || map_ctor_direct_still_ok(&dctx)) {
                            bool ran_fl = false;

                            if (can_fl) {
                                PyObject *a[7];
                                int k = 0;
                                if (has_self) {
                                    a[k++] = self_obj;
                                }
                                for (int j = 0; j < n_prefix; j++) {
                                    a[k++] = prefix_items[j];
                                }
                                a[k++] = item;

                                ran_fl = invoke_frameless_raw(
                                    tstate,
                                    caller,
                                    target,
                                    plan.code_state,
                                    a,
                                    k,
                                    &val
                                );

                                if (ran_fl) {
                                    Py_DECREF(item);
                                }
                            }

                            if (!ran_fl) {
                                _PyInterpreterFrame *frame = frame_push(
                                    tstate,
                                    PyStackRef_FromPyObjectNew(target),
                                    code,
                                    plan.code_state->framesize,
                                    plan.code_state->nlocalsplus,
                                    init_locals,
                                    caller
                                );

                                int slot = 0;
                                if (has_self) {
                                    frame->localsplus[slot++] = PyStackRef_FromPyObjectNew(self_obj);
                                }
                                for (int j = 0; j < n_prefix; j++) {
                                    frame->localsplus[slot++] = PyStackRef_FromPyObjectNew(prefix_items[j]);
                                }
                                frame->localsplus[slot] = PyStackRef_FromPyObjectSteal(item);

                                if (plan.missing > 0) {
                                    fill_defaults(frame, plan.defaults, total_args, plan.missing);
                                }

                                val = exec_direct_frame(tstate, frame, code, plan.code_state, plan.entry);
                            }
                        }
                        else {
                            val = PyObject_Vectorcall(fn_obj, &item, 1, NULL);
                            Py_DECREF(item);
                        }

                        if (val == NULL) {
                            ok = false;
                            break;
                        }

                        if (count == cap) {
                            Py_ssize_t grow = cap < 128 ? cap : (cap >> 1);
                            if (
                                cap > PY_SSIZE_T_MAX - grow ||
                                (size_t)(cap + grow) > (size_t)PY_SSIZE_T_MAX / sizeof(PyObject *)
                            ) {
                                Py_DECREF(val);
                                PyErr_NoMemory();
                                ok = false;
                                break;
                            }

                            Py_ssize_t new_cap = cap + grow;
                            PyObject **new_vals;
                            if (vals == stack_buf) {
                                new_vals = (PyObject **)PyMem_Malloc((size_t)new_cap * sizeof(PyObject *));
                                if (new_vals != NULL) {
                                    memcpy(new_vals, stack_buf, (size_t)count * sizeof(PyObject *));
                                }
                            }
                            else {
                                new_vals = (PyObject **)PyMem_Realloc(vals, (size_t)new_cap * sizeof(PyObject *));
                            }

                            if (new_vals == NULL) {
                                Py_DECREF(val);
                                PyErr_NoMemory();
                                ok = false;
                                break;
                            }

                            vals = new_vals;
                            cap = new_cap;
                        }

                        vals[count++] = val;
                    }
                }

                if (ok) {
                    result = is_list_ctor ? PyList_New(count) : PyTuple_New(count);
                    if (result != NULL) {
                        if (is_list_ctor) {
                            for (Py_ssize_t j = 0; j < count; j++) {
                                PyList_SET_ITEM(result, j, vals[j]);
                            }
                        }
                        else {
                            for (Py_ssize_t j = 0; j < count; j++) {
                                PyTuple_SET_ITEM(result, j, vals[j]);
                            }
                        }
                        count = 0;
                    }
                }

                for (Py_ssize_t j = 0; j < count; j++) {
                    Py_DECREF(vals[j]);
                }

                if (vals != stack_buf) {
                    PyMem_Free(vals);
                }

                if (is_tuple_ctor) {
                    maybe_untrack_fresh_tuple(result);
                }

                return result;
            }
        }
    }

    PYREF m = PyObject_CallFunctionObjArgs(
        (PyObject *)(&PyMap_Type),
        fn_obj,
        seq_obj,
        NULL
    );

    if (!m) {
        return NULL;
    }

    PyObject *fallback_res = PyObject_CallOneArg(ctor, m);
    if (is_tuple_ctor) {
        maybe_untrack_fresh_tuple(fallback_res);
    }

    return fallback_res;
}

RT_HELPER("rt_call_map_ctor", call_map_ctor);


// === Direct generator resume (docs/72) ===


// A generator resumed from native code (docs/72): FOR_ITER's and SEND's own way to a compiled generator's frame -
// what ceval's FOR_ITER_GEN and SEND_GEN are, and cannot be under a hook.
//
// `arg` is borrowed: the value sent, or NULL for a plain __next__ (None is pushed, as gen_send_ex2 pushes it).
// 0: the generator yielded *out. 1: it returned *out - None when it simply ended. -1: it raised. *out is a new
// reference in the first two. The caller holds the generator, as tp_iternext's caller does.
_Py_NO_SANITIZE_FUNCTION int
gen_resume(PyThreadState *tstate, PyGenObject *gen, PyObject *arg, PyObject **out)
{
    int8_t frame_state = FT_ATOMIC_LOAD_INT8_RELAXED(gen->gi_frame_state);
    if (
        frame_state >= FRAME_SUSPENDED_YIELD_FROM_LOCKED ||
        (frame_state == FRAME_CREATED && arg != NULL && arg != Py_None)
    ) {
        return GEN_NOT_TAKEN;
    }

    _PyInterpreterFrame *frame = &gen->gi_iframe;
    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (tls_disabled) {
        return GEN_NOT_TAKEN;
    }

    CodeState *code_state = find_code_state(NULL, code);
    if (code_state == NULL) {
        return GEN_NOT_TAKEN;
    }

    JitEntry entry = (JitEntry)(_Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry));
    uint64_t live_gen = _Py_atomic_load_uint64_relaxed(&live_generation);
    if (
        live_gen == 0 ||
        _Py_atomic_load_uint64_relaxed(&code_state->generation) != live_gen ||
        (
            (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) != 0 &&
            (
                !clear_stale_gil_drop_request(tstate) ||
                (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) != 0
            )
        ) ||
        (
            !_Py_atomic_load_int_relaxed(&code_state->run_under_monitoring) &&
            monitoring_active_tstate(tstate, code)
        ) ||
        _Py_MakeRecCheck(tstate) ||
        tstate->py_recursion_remaining <= 0
    ) {
        return GEN_NOT_TAKEN;
    }

    if (entry == NULL) {
        // Tier-1 (`hir_first`), `sync_mode`, or `cold_probe_state == 1`: run through `enter_ready` so hookless
        // sessions still execute compiled generators/coroutines, record profiles, and tier up to Tier-2.
        RtState *state = (RtState *)(_Py_atomic_load_ptr_acquire(&hot_state));
        if (
            state == NULL ||
            _Py_atomic_load_ptr_relaxed(&state->interp) != tstate->interp ||
            cs_status(code_state) != CODE_READY
        ) {
            return GEN_NOT_TAKEN;
        }

        JitEntry ready_entry = (JitEntry)(_Py_atomic_load_ptr_acquire(&code_state->entry));
        if (ready_entry == NULL) {
            return GEN_NOT_TAKEN;
        }

        int8_t orig_state = frame_state;
        if (!_Py_atomic_compare_exchange_int8(&gen->gi_frame_state, &frame_state, FRAME_EXECUTING)) {
            return GEN_NOT_TAKEN;
        }

        if (!frame_on_thread_bytecode(tstate, frame)) {
            FT_ATOMIC_STORE_INT8_RELEASE(gen->gi_frame_state, orig_state);
            return GEN_NOT_TAKEN;
        }

        _PyFrame_StackPush(frame, PyStackRef_FromPyObjectNew(arg != NULL ? arg : Py_None));
        gen->gi_exc_state.previous_item = tstate->exc_info;
        tstate->exc_info = &gen->gi_exc_state;

        // Count toward Tier-2 tier-up once per generator/coroutine lifecycle (on FRAME_CREATED), not on every
        // intermediate yield resume, so multi-yield generators profile all yield sites before tiering up.
        PyObject *result = enter_ready(
            tstate,
            frame,
            state,
            code,
            code_state,
            ready_entry,
            orig_state == FRAME_CREATED
        );

        *out = result;
        if (result == NULL) {
            return -1;
        }

        return ((_PyThreadStateImpl *)tstate)->generator_return_kind == GENERATOR_YIELD
            ? 0 : 1;
    }

    // Claim FRAME_EXECUTING atomically before touching the generator's frame (including TLBC switch) or exception
    // state.
    if (!_Py_atomic_compare_exchange_int8(&gen->gi_frame_state, &frame_state, FRAME_EXECUTING)) {
        return GEN_NOT_TAKEN;
    }

    if (!frame_on_thread_bytecode(tstate, frame)) {
        FT_ATOMIC_STORE_INT8_RELEASE(gen->gi_frame_state, frame_state);
        return GEN_NOT_TAKEN;
    }

    // gen_send_ex2: the value pushed, the generator's exception state linked in above the thread's, the generator
    // running
    _PyFrame_StackPush(frame, PyStackRef_FromPyObjectNew(arg != NULL ? arg : Py_None));
    gen->gi_exc_state.previous_item = tstate->exc_info;
    tstate->exc_info = &gen->gi_exc_state;

    // run_native, for a resume (push active-code guard BEFORE qsbr quiescent state)
    ACTIVE_CODE_GUARD(active_guard, tstate, (void *)entry);
    _Py_qsbr_quiescent_state(((_PyThreadStateImpl *)tstate)->qsbr);
    tstate->py_recursion_remaining--;
    frame->previous = tstate->current_frame;
    tstate->current_frame = frame;
    PyObject *result = entry(
        tstate,
        frame,
        code_state,
        _Py_ThreadId(),
        frame_bytecode(frame, code)
    );
    active_code_guard_release(&active_guard);
    leave_recursive_py(tstate);

    if (result == deopt_sentinel()) {
        result = resume_in_interpreter(tstate, frame, code_state);
    }
    else {
        tstate->current_frame = frame->previous;
        if ((uintptr_t)result & YIELD_TAG) {
            *out = finish_yield_of(tstate, gen, frame, result);
            return 0;
        }
        _PyEval_FrameClearAndPop(tstate, frame);  // (a generator's frame: CPython's own clear_gen_frame)
    }

    // gen_send_ex2 again (3.15): distinguish yield from return via thread-local generator_return_kind.
    *out = result;
    if (result == NULL) {
        return -1;
    }

    return ((_PyThreadStateImpl *)tstate)->generator_return_kind == GENERATOR_YIELD
        ? 0 : 1;
}
