// HIR direct-entry helpers, lazy spliced-callee frame materialization / teardown / interpreter completion,
// frameless register-passing deopt stack, and FOR_ITER / SEND generator-ending helpers.

#include "py.h"

#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>

#include "codestate.h"
#include "eval.h"
#include "registry.h"
#include "rt.h"
#include "vec.h"
#include "virtpool.h"

#include "internal/pycore_ceval.h"       // _PyEval_FrameClearAndPop, _PyEval_EvalFrameDefault
#include "internal/pycore_typeobject.h"  // _PyType_LookupRef
#include "opcode.h"                      // EXTENDED_ARG


// === === === //


// === Spliced-body deopt accounting (docs/79) ===


// hir: the body of a call spliced into its caller cannot go on in generated code (docs/79) - a guard inside it
// missed, or it came to an instruction the caller's code has no form for. The caller's code then gets the call's
// result another way - the call made after all, or the callee finished by the interpreter (below) - and goes on.
//
// Each such ending is counted as a leave of the caller's code is (resume_in_interpreter) - though the caller
// does not leave - at the CALL, where `caller`'s instr_ptr is: DEOPT_STORM of them and the code is made again,
// the engine's policy naming the CALL, which is then a call.
void
hir_note_resume(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    CodeState *callee_state,
    uint32_t callee_offset
) {
    PyCodeObject *caller_code = _PyFrame_GetCode(caller);
    RtState *state = NULL;
    CodeState *caller_state = hot_code_state(tstate, caller_code, &state);
    if (caller_state == NULL || state == NULL) {
        return;
    }

    uint32_t offset = (uint32_t)((caller->instr_ptr - frame_bytecode(caller, caller_code)) * sizeof(_Py_CODEUNIT));
    note_deopt(tstate, state, caller_state, caller_code, caller, offset, false);

    if (
        callee_state != NULL &&
        callee_state != caller_state &&
        callee_state->code != NULL &&
        cs_status(callee_state) == CODE_READY
    ) {
        note_deopt(tstate, state, callee_state, callee_state->code, NULL, callee_offset, false);
    }
}

RT_HELPER("hir_note_resume", hir_note_resume);


// === Lazy spliced-callee frame push / leave / finish ===


static inline void
pop_borrowed_frame(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    PyObject **base = (PyObject **)frame;
    if (__builtin_expect(base == &tstate->datastack_chunk->data[0], 0)) {
        _PyThreadState_PopFrame(tstate, frame);
    }
    else {
        tstate->datastack_top = base;
    }
}


// Lazily materialize a spliced callee's physical frame on the thread's data stack before an un-inlined call-out
// (or before finishing a nested spliced chain). `values` holds `nlocals` stackrefs followed by `nstack` stackrefs;
// locals and preserved stack entries are borrowed (upgraded by `hir_own_pushed` on cold/deopt exit), while the top
// `take` stack entries are owned for the immediately following call-out. Links `frame->previous = prev`, makes
// `frame` current, and takes one Python recursion-depth slot. Returns NULL with an exception set
// (RecursionError / MemoryError) on failure, leaving `tstate->current_frame` unchanged.
_PyInterpreterFrame *
hir_push_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *prev,
    PyObject *func,
    _PyStackRef *values,
    uint64_t shape
) {
    int nlocals = (int)(shape & 0xFFFF);
    int nstack = (int)((shape >> 16) & 0xFFFF);
    int offset = (int)((shape >> 32) & 0xFFFFFF);
    int take = (int)((shape >> 56) & 0x3F);
    bool has_virt = ((shape >> 62) & 1) != 0;
    PyCodeObject *code = (PyCodeObject *)(((PyFunctionObject *)func)->func_code);
    _PyInterpreterFrame *frame = NULL;
    VirtPool *pool = NULL;
    int extra_idx = nlocals + nstack;
    int pushed_active = 0;

    if (
        !_Py_MakeRecCheck(tstate) &&
        tstate->py_recursion_remaining > 0 &&
        _PyThreadState_HasStackSpace(tstate, code->co_framesize)
    ) {
        tstate->py_recursion_remaining--;
        frame = (_PyInterpreterFrame *)(tstate->datastack_top);
        tstate->datastack_top += code->co_framesize;
    }
    else {
        if (_Py_EnterRecursiveCallTstate(tstate, "")) {
            return NULL;
        }

        if (enter_recursive_py(tstate)) {
            leave_recursive_py(tstate);
            return NULL;
        }

        frame = _PyThreadState_PushFrame(tstate, (size_t)(code->co_framesize));
        if (frame == NULL) {
            if (!PyErr_Occurred()) {
                PyErr_NoMemory();
            }
            leave_recursive_py(tstate);
            return NULL;
        }
    }

    frame->previous = prev;
    frame->f_funcobj = PyStackRef_FromPyObjectBorrow(func);
    frame->f_executable = PyStackRef_FromPyObjectBorrow((PyObject *)code);
    PyFunctionObject *func_obj = (PyFunctionObject *)func;
    frame->f_builtins = func_obj->func_builtins;
    frame->f_globals = func_obj->func_globals;
    frame->f_locals = NULL;
    frame->frame_obj = NULL;

    if (((_PyThreadStateImpl *)tstate)->tlbc_index == 0) {
        frame->instr_ptr = _PyCode_CODE(code) + offset / (int)(sizeof(_Py_CODEUNIT));
        frame->tlbc_index = 0;
    }
    else {
        _PyFrame_InitializeTLBC(tstate, frame, code);
        frame->instr_ptr = frame_bytecode(frame, code) + offset / (int)(sizeof(_Py_CODEUNIT));
    }

    frame->return_offset = 0;
    frame->owner = FRAME_OWNED_BY_THREAD;
    frame->visited = 0;

#ifdef Py_DEBUG
    frame->lltrace = 0;
#endif

    if (!has_virt) {
        for (int i = 0; i < nlocals; i++) {
            _PyStackRef v = values[i];
            frame->localsplus[i] = PyStackRef_IsNullOrInt(v)
                ? v
                : PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
        }
    }
    else {
        for (int i = 0; i < nlocals; i++) {
            _PyStackRef v = values[i];
            if (PyStackRef_IsNullOrInt(v)) {
                frame->localsplus[i] = v;
            }
            else if (is_virt_tag(v)) {
                PyObject *vo = virt_alloc(
                    tstate,
                    &pool,
                    frame,
                    values,
                    &extra_idx,
                    v.bits,
                    true,
                    &pushed_active
                );

                if (vo == NULL) {
                    virt_rollback(pool, pushed_active);
                    pop_borrowed_frame(tstate, frame);
                    leave_recursive_py(tstate);
                    return NULL;
                }

                frame->localsplus[i] = PyStackRef_FromPyObjectBorrow(vo);
            }
            else {
                frame->localsplus[i] = PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
            }
        }
    }

    int zero_end = (code->co_nfreevars > 0 && frame->instr_ptr->op.code != COPY_FREE_VARS)
        ? (code->co_nlocalsplus - code->co_nfreevars)
        : code->co_nlocalsplus;
    for (int i = nlocals; i < zero_end; i++) {
        frame->localsplus[i] = PyStackRef_NULL;
    }

    _PyStackRef *stack = frame->localsplus + code->co_nlocalsplus;
    int borrow_end = nstack - take;
    for (int i = 0; i < borrow_end; i++) {
        _PyStackRef v = values[nlocals + i];
        if (PyStackRef_IsNullOrInt(v)) {
            stack[i] = v;
        }
        else if (is_virt_tag(v)) {
            PyObject *vo = virt_alloc(
                tstate,
                &pool,
                frame,
                values,
                &extra_idx,
                v.bits,
                true,
                &pushed_active
            );

            if (vo == NULL) {
                virt_rollback(pool, pushed_active);
                pop_borrowed_frame(tstate, frame);
                leave_recursive_py(tstate);
                return NULL;
            }

            stack[i] = PyStackRef_FromPyObjectBorrow(vo);
        }
        else {
            stack[i] = PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
        }
    }

    for (int i = borrow_end; i < nstack; i++) {
        _PyStackRef v = values[nlocals + i];
        if (PyStackRef_IsNullOrInt(v)) {
            stack[i] = v;
        }
        else if (is_virt_tag(v)) {
            PyObject *vo = virt_alloc(
                tstate,
                &pool,
                NULL,
                values,
                &extra_idx,
                v.bits,
                false,
                &pushed_active
            );

            if (vo == NULL) {
                for (int j = borrow_end; j < i; j++) {
                    PyStackRef_XCLOSE(stack[j]);
                }

                virt_rollback(pool, pushed_active);
                pop_borrowed_frame(tstate, frame);
                leave_recursive_py(tstate);
                return NULL;
            }

            stack[i] = PyStackRef_FromPyObjectSteal(vo);
        }
        else {
            stack[i] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
        }
    }

    frame->stackpointer = stack + nstack;

    if (code->co_nfreevars > 0 && frame->instr_ptr->op.code != COPY_FREE_VARS) {
        PyObject *closure = ((PyFunctionObject *)func)->func_closure;
        int first = code->co_nlocalsplus - code->co_nfreevars;
        for (int i = 0; i < code->co_nfreevars; i++) {
            PyObject *cell = PyTuple_GET_ITEM(closure, i);
            frame->localsplus[first + i] = PyStackRef_FromPyObjectBorrow(cell);
        }
    }

    frame->previous = prev;
    tstate->current_frame = frame;
    return frame;
}

RT_HELPER("hir_push_callee", hir_push_callee);


// Fast-path teardown of a lazily materialized callee frame chain (`callee` down to `caller`, exclusive) after an
// un-inlined call-out succeeded. `flags`: bit 0 = check eval_breaker against `entry_breaker`; bit 1 = check
// `caller->frame_obj`; bit 2 = recycle pooled virtuals. Returns 0 if every check passed and every callee frame was
// popped; returns 1 (leaving the chain pushed and current) if any frame object was created or the eval breaker moved.
int
hir_leave_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    uintptr_t entry_breaker,
    int flags
) {
    if ((flags & 2) && caller->frame_obj != NULL) {
        return 1;
    }

    int depth = 0;
    _PyInterpreterFrame *outermost = callee;
    for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
        if (f->frame_obj != NULL) {
            return 1;
        }
        outermost = f;
        depth++;
    }

    if ((flags & 1) && _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) != entry_breaker) {
        if (
            !clear_stale_gil_drop_request(tstate) ||
            _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) != entry_breaker
        ) {
            return 1;
        }
    }

    VirtPool *pool = ((flags & 4) && tls_virt_pool != NULL && tls_virt_pool->tstate == tstate)
        ? tls_virt_pool : NULL;
    PyObject **chunk_data = tstate->datastack_chunk->data;

    // Fast single-shot pop when all frames in the chain live inside the current datastack chunk (99.999% of calls).
    bool same_chunk = (
        (PyObject **)outermost > chunk_data &&
        (PyObject **)callee >= (PyObject **)outermost &&
        (PyObject **)callee < tstate->datastack_top
    );

    if (same_chunk) {
        if (__builtin_expect(tstate->last_profiled_frame != NULL, 0)) {
            for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
                _PyThreadState_UpdateLastProfiledFrame(tstate, f, f->previous);
            }
        }

        if (pool != NULL && !virt_pool_active_empty(pool)) {
            for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
                virt_recycle_frame(pool, f);
            }
        }

        tstate->py_recursion_remaining += depth;
        tstate->current_frame = caller;
        tstate->datastack_top = (PyObject **)outermost;
        return 0;
    }

    _PyInterpreterFrame *f = callee;
    while (f != caller) {
        _PyInterpreterFrame *prev = f->previous;
        leave_recursive_py(tstate);
        tstate->current_frame = prev;
        _PyThreadState_UpdateLastProfiledFrame(tstate, f, prev);
        pop_borrowed_frame(tstate, f);
        if (pool != NULL) {
            virt_recycle_frame(pool, f);
        }
        f = prev;
    }

    return 0;
}

RT_HELPER("hir_leave_callee", hir_leave_callee);


// Cold-path completion of a lazily materialized callee frame chain (`callee` down to `caller`, exclusive) in the
// interpreter: after a call-out raised (`result == NULL`), after a frame object / eval-breaker event (`result !=
// NULL`; `HIR_NO_RESULT` when the instruction pushes nothing), or when finishing a nested guard miss.
static PyObject *const HIR_NO_RESULT = (PyObject *)(1);
#define HIR_CTOR_RESULT (INT64_C(1) << 28)
#define HIR_DISCARD_RESULT (INT64_C(1) << 29)
#define HIR_PUSH_NULL (INT64_C(1) << 30)
#define HIR_BOOL_RESULT (INT64_C(1) << 31)
#define HIR_BOOL_NOT_RESULT (INT64_C(1) << 32)
#define HIR_LEN_RESULT (INT64_C(1) << 33)
#define HIR_GETATTR_HOOK (INT64_C(1) << 34)
#define HIR_POST_RESULT_MASK \
    (HIR_DISCARD_RESULT | HIR_BOOL_RESULT | HIR_BOOL_NOT_RESULT | HIR_LEN_RESULT)
#define HIR_POST_POP_SHIFT 35
#define HIR_POST_POP_MASK INT64_C(7)
#define HIR_OFFSET_MASK (HIR_CTOR_RESULT - 1)
#define HIR_FINISH_ALREADY_OWNED 4
#define HIR_FINISH_POST_LEAF 8


// CPython slot_tp_getattr_hook cold fallback: when a custom __getattribute__ raised AttributeError inside a
// frameless resume chain, clear it and invoke the pre-call __getattr__ descriptor without re-entering __getattribute__.
static PyObject *
getattr_hook_fallback(_PyInterpreterFrame *caller_frame, PyObject *owner, PyObject *ga)
{
    if (!PyErr_ExceptionMatches(PyExc_AttributeError)) {
        return NULL;
    }

    PyObject *saved = PyErr_GetRaisedException();
    PyCodeObject *code = _PyFrame_GetCode(caller_frame);
    const _Py_CODEUNIT *bc = frame_bytecode(caller_frame, code);
    const _Py_CODEUNIT *ip = caller_frame->instr_ptr;
    uint32_t oparg = ip->op.arg;
    int shift = 8;

    while (ip > bc && (ip - 1)->op.code == EXTENDED_ARG && shift <= 24) {
        ip--;
        oparg |= (uint32_t)(ip->op.arg) << shift;
        shift += 8;
    }

    PyObject *name = PyTuple_GET_ITEM(code->co_names, oparg >> 1);
    Py_DECREF(saved);

    PyTypeObject *tp = Py_TYPE(owner);
    PyObject *callee = Py_NewRef(ga);
    descrgetfunc dg = Py_TYPE(callee)->tp_descr_get;
    if (dg != NULL) {
        PyObject *bound = dg(callee, owner, (PyObject *)tp);
        Py_DECREF(callee);
        if (bound == NULL) {
            return NULL;
        }
        callee = bound;
    }

    PyObject *res = PyObject_CallOneArg(callee, name);
    Py_DECREF(callee);
    return res;
}


void
hir_own_pushed(
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee
) {
    // Upgrade any borrowed fast-push slots to owned heap-safe stackrefs so JIT drops can be released before running.
    for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
        f->f_funcobj = PyStackRef_MakeHeapSafe(f->f_funcobj);
        f->f_executable = PyStackRef_MakeHeapSafe(f->f_executable);

        PyCodeObject *fcode = _PyFrame_GetCode(f);
        for (int i = 0; i < fcode->co_nlocalsplus; i++) {
            if (!PyStackRef_IsNullOrInt(f->localsplus[i])) {
                f->localsplus[i] = PyStackRef_MakeHeapSafe(f->localsplus[i]);
            }
        }

        _PyStackRef *stk = f->localsplus + fcode->co_nlocalsplus;
        for (_PyStackRef *p = stk; p < f->stackpointer; p++) {
            if (!PyStackRef_IsNullOrInt(*p)) {
                *p = PyStackRef_MakeHeapSafe(*p);
            }
        }
    }

    // Release pool's ownership of any virtual dicts/tuples lent to these frames (the frames now own them).
    VirtPool *pool = tls_virt_pool;
    if (pool != NULL && !virt_pool_active_empty(pool)) {
        for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
            while (!virt_pool_active_empty(pool) && virt_pool_active_back(pool).frame == f) {
                PyObject *obj = virt_pool_active_back(pool).obj;
                virt_pool_active_pop(pool);
                Py_DECREF(obj);
            }
        }
    }
}

RT_HELPER("hir_own_pushed", hir_own_pushed);


PyObject *
hir_finish_pushed(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    PyObject *result,
    int pops,
    const int64_t *next_offsets,
    int flags
) {
    if (!(flags & HIR_FINISH_ALREADY_OWNED)) {
        hir_own_pushed(caller, callee);
    }

    int stride = (flags & 2) ? 2 : 1;

    if (result != NULL && !(flags & HIR_FINISH_POST_LEAF)) {
        if (pops > 0) {
            _PyStackRef *base = callee->stackpointer - pops;
            for (int i = pops - 1; i >= 0; i--) {
                _PyStackRef tmp = base[i];
                base[i] = PyStackRef_NULL;
                PyStackRef_XCLOSE(tmp);
            }
            callee->stackpointer = base;
        }

        if (result != HIR_NO_RESULT) {
            *callee->stackpointer++ = PyStackRef_FromPyObjectSteal(result);
        }

        if (
            (flags & 1) &&
            (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK)
        ) {
            if (_Py_HandlePending(tstate) != 0) {
                result = NULL;
            } else {
                clear_stale_gil_drop_request(tstate);
            }
        }

        if (result != NULL && next_offsets[0] >= 0) {
            int64_t raw = next_offsets[0];
            if (raw & HIR_PUSH_NULL) {
                *callee->stackpointer++ = PyStackRef_NULL;
            }
            int off = (int)(raw & HIR_OFFSET_MASK);
            PyCodeObject *code = _PyFrame_GetCode(callee);
            callee->instr_ptr = frame_bytecode(callee, code) + off / (int)(sizeof(_Py_CODEUNIT));
        }
    }

    int level = 0;
    _PyInterpreterFrame *f = callee;
    while (f != caller) {
        _PyInterpreterFrame *prev = f->previous;
        ptrdiff_t off_idx = (ptrdiff_t)level * stride;
        int64_t raw = next_offsets[off_idx];
        PyObject *aux_obj = (flags & 2) ? (PyObject *)(next_offsets[off_idx + 1]) : NULL;
        bool post_leaf = (level == 0) && ((flags & HIR_FINISH_POST_LEAF) != 0);
        int post_pops = ((level > 0 || post_leaf || result == NULL) && raw >= 0)
            ? (int)((raw >> HIR_POST_POP_SHIFT) & HIR_POST_POP_MASK)
            : 0;

        if ((level > 0 || post_leaf) && result != NULL) {
            if (raw & HIR_DISCARD_RESULT) {
                Py_DECREF(result);
                result = HIR_NO_RESULT;
            }
            else if (raw & (HIR_BOOL_RESULT | HIR_BOOL_NOT_RESULT)) {
                int truth = PyObject_IsTrue(result);
                Py_DECREF(result);
                if (truth < 0) {
                    result = NULL;
                }
                else {
                    bool bval = (raw & HIR_BOOL_NOT_RESULT) ? (truth == 0) : (truth != 0);
                    result = Py_NewRef(bval ? Py_True : Py_False);
                }
            }
            else if (raw & HIR_LEN_RESULT) {
                PyObject *idx = PyNumber_Index(result);
                Py_DECREF(result);
                if (idx == NULL) {
                    result = NULL;
                }
                else {
                    Py_ssize_t len_val = PyNumber_AsSsize_t(idx, PyExc_OverflowError);
                    Py_DECREF(idx);
                    if (len_val == -1 && PyErr_Occurred()) {
                        result = NULL;
                    }
                    else if (len_val < 0) {
                        PyErr_SetString(PyExc_ValueError, "__len__() should return >= 0");
                        result = NULL;
                    }
                    else {
                        result = PyLong_FromSsize_t(len_val);
                    }
                }
            }
        }

        if (post_pops > 0) {
            _PyStackRef *base = f->stackpointer - post_pops;
            for (int i = post_pops - 1; i >= 0; i--) {
                _PyStackRef tmp = base[i];
                base[i] = PyStackRef_NULL;
                PyStackRef_XCLOSE(tmp);
            }
            f->stackpointer = base;
        }

        if ((level > 0 || post_leaf) && result != NULL) {
            if (result != HIR_NO_RESULT) {
                *f->stackpointer++ = PyStackRef_FromPyObjectSteal(result);
                result = HIR_NO_RESULT;
                if (raw & HIR_PUSH_NULL) {
                    *f->stackpointer++ = PyStackRef_NULL;
                }
            }

            int off = (int)(raw & HIR_OFFSET_MASK);
            PyCodeObject *code = _PyFrame_GetCode(f);
            f->instr_ptr = frame_bytecode(f, code) + off / (int)(sizeof(_Py_CODEUNIT));
        }

        if (!frame_ensure_thread_bytecode(tstate, f)) {
            if (result != NULL && result != HIR_NO_RESULT) {
                Py_DECREF(result);
            }
            result = NULL;
        }

        leave_recursive_py(tstate);
        tstate->current_frame = prev;
        result = _PyEval_EvalFrameDefault(tstate, f, result == NULL ? 1 : 0);

        if (aux_obj != NULL) {
            bool is_getattr_hook = (prev != caller) &&
                ((next_offsets[((ptrdiff_t)level + 1) * stride] & HIR_GETATTR_HOOK) != 0);
            if (is_getattr_hook) {
                if (result == NULL) {
                    PyObject *owner = PyStackRef_AsPyObjectBorrow(*(prev->stackpointer - 1));
                    result = getattr_hook_fallback(prev, owner, aux_obj);
                }
                Py_DECREF(aux_obj);
            }
            else if (result != NULL) {
                if (result != Py_None) {
                    PyErr_Format(
                        PyExc_TypeError,
                        "__init__() should return None, not '%.200s'",
                        Py_TYPE(result)->tp_name
                    );
                    Py_DECREF(result);
                    Py_DECREF(aux_obj);
                    result = NULL;
                }
                else {
                    Py_DECREF(result);
                    result = aux_obj;
                }
            }
            else {
                Py_DECREF(aux_obj);
            }
        }

        f = prev;
        level++;
    }

    return result;
}

RT_HELPER("hir_finish_pushed", hir_finish_pushed);


// === Frameless register-passing lazy deopt stack ===


// Cold-path lazy frame materialization stack for frameless register-passing entries (`fast_frameless_entry`).
// Untouched on the hot path; only pushed when a frameless function deopts, raises, or triggers a non-quiet Release
// finalizer, then popped & evaluated by `hir_frameless_finish` on the outermost framed caller.
typedef struct {
    PyObject *func;
    uint64_t shape;
    int64_t next_offset;
    _PyStackRef pending_drop;
    bool is_leaf;
    StackRefVec slots;
} SavedFrameless;

VEC_DEFINE(SavedFramelessVec, SavedFrameless, saved_frameless_vec)

static pthread_once_t g_frameless_key_once = PTHREAD_ONCE_INIT;
static pthread_key_t g_frameless_key;
static _Thread_local SavedFramelessVec *tls_frameless_deopt = NULL;
static _Thread_local bool tls_frameless_oom = false;
static _Thread_local bool tls_frameless_oom_has_leaf = false;


static void
release_saved_frameless(SavedFrameless *sf)
{
    PyStackRef_XCLOSE(sf->pending_drop);
    sf->pending_drop = PyStackRef_NULL;

    for (size_t i = 0; i < sf->slots.len; i++) {
        PyStackRef_XCLOSE(sf->slots.data[i]);
    }
    stackref_vec_free(&sf->slots);

    Py_XDECREF(sf->func);
    sf->func = NULL;
}


static void
frameless_tls_destroy(void *ptr)
{
    SavedFramelessVec *v = (SavedFramelessVec *)ptr;
    if (v != NULL) {
        for (size_t i = 0; i < v->len; i++) {
            stackref_vec_free(&v->data[i].slots);
        }

        saved_frameless_vec_free(v);
        free(v);
    }
}


static void
frameless_key_init(void)
{
    (void)pthread_key_create(&g_frameless_key, frameless_tls_destroy);
}


static SavedFramelessVec *
frameless_deopt_stack(void)
{
    SavedFramelessVec *v = tls_frameless_deopt;
    if (v != NULL) {
        return v;
    }

    pthread_once(&g_frameless_key_once, frameless_key_init);

    v = (SavedFramelessVec *)calloc(1, sizeof(SavedFramelessVec));
    if (v == NULL) {
        return NULL;
    }

    tls_frameless_deopt = v;
    (void)pthread_setspecific(g_frameless_key, v);
    return v;
}


void
hir_frameless_push_deopt(
    PyThreadState *Py_UNUSED(tstate),
    PyObject *func,
    _PyStackRef *vals,
    uint64_t shape,
    int64_t next_offset,
    _PyStackRef pending_drop
) {
    if (tls_frameless_oom) {
        PyStackRef_XCLOSE(pending_drop);
        return;
    }

    bool is_leaf = ((shape >> 63) & 1) != 0;
    uint64_t push_shape = shape & ~((uint64_t)(1) << 63);
    int nlocals = (int)(push_shape & 0xFFFF);
    int nstack = (int)((push_shape >> 16) & 0xFFFF);
    int total = nlocals + nstack;

    SavedFramelessVec *stack = frameless_deopt_stack();
    SavedFrameless sf = {
        .func = NULL,
        .shape = 0,
        .next_offset = 0,
        .pending_drop = PyStackRef_NULL,
        .is_leaf = false,
        .slots = {0},
    };

    if (
        stack == NULL ||
        !stackref_vec_resize(&sf.slots, (size_t)total) ||
        !saved_frameless_vec_reserve(stack, stack->len + 1)
    ) {
        stackref_vec_free(&sf.slots);
        PyStackRef_XCLOSE(pending_drop);
        tls_frameless_oom = true;
        tls_frameless_oom_has_leaf = !is_leaf;
        return;
    }

    sf.func = Py_NewRef(func);
    sf.shape = push_shape;
    sf.next_offset = next_offset;
    sf.pending_drop = pending_drop;
    sf.is_leaf = is_leaf;

    for (int i = 0; i < total; i++) {
        _PyStackRef v = vals[i];
        sf.slots.data[i] = PyStackRef_IsNullOrInt(v)
            ? v
            : PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
    }

    (void)saved_frameless_vec_push(stack, sf);
}

RT_HELPER("hir_frameless_push_deopt", hir_frameless_push_deopt);


PyObject *
hir_frameless_finish(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller
) {
    SavedFramelessVec *stack = tls_frameless_deopt;
    if (tls_frameless_oom) {
        bool has_leaf = tls_frameless_oom_has_leaf;
        tls_frameless_oom = false;
        tls_frameless_oom_has_leaf = false;

        if (has_leaf && stack != NULL && stack->len > 0) {
            size_t n_all = stack->len;
            size_t leaf_idx = n_all;
            while (leaf_idx > 0) {
                leaf_idx--;
                if (stack->data[leaf_idx].is_leaf) {
                    break;
                }
            }

            for (size_t i = leaf_idx; i < n_all; i++) {
                release_saved_frameless(&stack->data[i]);
            }

            stack->len = leaf_idx;
        }

        if (!PyErr_Occurred()) {
            PyErr_NoMemory();
        }

        return NULL;
    }

    size_t n_all = (stack != NULL) ? stack->len : 0;
    if (n_all == 0) {
        if (!PyErr_Occurred()) {
            PyErr_SetString(PyExc_RuntimeError, "hir_frameless_finish called with empty deopt stack");
        }
        return NULL;
    }

    size_t leaf_idx = n_all;
    while (leaf_idx > 0) {
        leaf_idx--;
        if (stack->data[leaf_idx].is_leaf) {
            break;
        }
    }

    size_t count = n_all - leaf_idx;
    AUTO_VEC(SavedFramelessVec, saved_frameless_vec) chain = {0};
    int64_t small_offs[32];
    AUTO_VEC(I64Vec, i64_vec) heap_offs = {0};
    int64_t *next_offs = small_offs;

    bool has_ctors = false;
    for (size_t i = leaf_idx + 1; i < n_all; i++) {
        if (
            stack->data[i].next_offset >= 0 &&
            (stack->data[i].next_offset & (HIR_CTOR_RESULT | HIR_GETATTR_HOOK)) != 0
        ) {
            has_ctors = true;
            break;
        }
    }

    size_t stride = has_ctors ? 2 : 1;
    bool alloc_ok = saved_frameless_vec_reserve(&chain, count);
    if (alloc_ok && count * stride > 32) {
        alloc_ok = i64_vec_resize(&heap_offs, count * stride);
        if (alloc_ok) {
            next_offs = heap_offs.data;
        }
    }

    if (!alloc_ok) {
        for (size_t i = leaf_idx; i < n_all; i++) {
            release_saved_frameless(&stack->data[i]);
        }
        stack->len = leaf_idx;

        if (!PyErr_Occurred()) {
            PyErr_NoMemory();
        }

        return NULL;
    }

    for (size_t i = leaf_idx; i < n_all; i++) {
        (void)saved_frameless_vec_push(&chain, stack->data[i]);
    }
    stack->len = leaf_idx;

    bool throw_leaf = (chain.data[0].next_offset == -2);
    bool soft_deopt = (chain.data[0].next_offset == -3);
    PyObject *saved_exc = throw_leaf ? PyErr_GetRaisedException() : NULL;
    _PyInterpreterFrame *prev = caller;
    size_t n_offs = 0;
    bool push_failed = false;

    for (size_t k = count; k-- > 0;) {
        SavedFrameless *sf = &chain.data[k];
        _PyInterpreterFrame *f = hir_push_callee(tstate, prev, sf->func, sf->slots.data, sf->shape);
        if (f == NULL) {
            push_failed = true;
            break;
        }

        prev = f;
        int64_t raw_next = (k == 0 && (throw_leaf || soft_deopt))
            ? -1
            : (sf->next_offset >= 0 ? (sf->next_offset & ~HIR_CTOR_RESULT) : sf->next_offset);
        next_offs[n_offs * stride] = raw_next;
        if (has_ctors) {
            next_offs[n_offs * stride + 1] = 0;
        }
        n_offs++;
    }

    for (size_t i = 0, j = n_offs; i + 1 < j; i++, j--) {
        int64_t tmp = next_offs[i * stride];
        next_offs[i * stride] = next_offs[(j - 1) * stride];
        next_offs[(j - 1) * stride] = tmp;
    }

    if (has_ctors && n_offs >= 2) {
        size_t base_k = count - n_offs;
        for (size_t j = 0; j + 1 < n_offs; j++) {
            SavedFrameless *parent_sf = &chain.data[base_k + j + 1];
            if (
                parent_sf->next_offset >= 0 &&
                (parent_sf->next_offset & (HIR_CTOR_RESULT | HIR_GETATTR_HOOK)) != 0
            ) {
                _PyStackRef inst_sr = parent_sf->pending_drop;
                parent_sf->pending_drop = PyStackRef_NULL;
                PyObject *inst_obj = PyStackRef_IsNull(inst_sr) ? NULL : PyStackRef_AsPyObjectSteal(inst_sr);
                next_offs[j * 2 + 1] = (int64_t)inst_obj;
            }
        }
    }

    int finish_flags = HIR_FINISH_ALREADY_OWNED | (has_ctors ? 2 : 0);
    if (!push_failed && prev != caller) {
        hir_own_pushed(caller, prev);
    }

    _PyStackRef leaf_drop = chain.data[0].pending_drop;
    chain.data[0].pending_drop = PyStackRef_NULL;
    int64_t leaf_next_offset = chain.data[0].next_offset;

    for (size_t i = 0; i < chain.len; i++) {
        release_saved_frameless(&chain.data[i]);
    }

    if (push_failed) {
        Py_XDECREF(saved_exc);
        PyStackRef_XCLOSE(leaf_drop);

        if (prev != caller) {
            hir_own_pushed(caller, prev);
            return hir_finish_pushed(
                tstate,
                caller,
                prev,
                NULL,
                0,
                next_offs,
                finish_flags
            );
        }

        return NULL;
    }

    if (throw_leaf) {
        PyErr_SetRaisedException(saved_exc);
        PyStackRef_XCLOSE(leaf_drop);

        return hir_finish_pushed(
            tstate,
            caller,
            prev,
            NULL,
            0,
            next_offs,
            finish_flags
        );
    }

    if (
        prev != caller &&
        !PyStackRef_IsNull(leaf_drop) &&
        leaf_next_offset >= 0 &&
        (leaf_next_offset & HIR_POST_RESULT_MASK) != 0
    ) {
        PyObject *leaf_res = PyStackRef_AsPyObjectSteal(leaf_drop);
        return hir_finish_pushed(
            tstate,
            caller,
            prev,
            leaf_res,
            0,
            next_offs,
            finish_flags | HIR_FINISH_POST_LEAF
        );
    }

    if (!PyStackRef_IsNull(leaf_drop)) {
        PyStackRef_XCLOSE(leaf_drop);
    }

    if (leaf_next_offset == -1 && prev != caller) {
        // Real guard-miss deopt in leaf frameless code: note deopt site & trigger storm recompilation
        // identically to resume_in_interpreter so the leaf despecializes instead of looping.
        PyCodeObject *leaf_code = _PyFrame_GetCode(prev);
        RtState *state = (RtState *)(_Py_atomic_load_ptr_acquire(&hot_state));
        if (state != NULL) {
            CodeState *leaf_cs = find_code_state(state, leaf_code);
            if (leaf_cs != NULL && !is_periodic_handover(tstate, leaf_cs, leaf_code, prev)) {
                uint32_t offset = (uint32_t)((prev->instr_ptr - frame_bytecode(prev, leaf_code)) * sizeof(_Py_CODEUNIT));
                note_deopt(tstate, state, leaf_cs, leaf_code, prev, offset, false);
            }
        }
    }

    return hir_finish_pushed(
        tstate,
        caller,
        prev,
        HIR_NO_RESULT,
        0,
        next_offs,
        finish_flags
    );
}

RT_HELPER("hir_frameless_finish", hir_frameless_finish);


// === Direct entries & generator / send ending helpers (docs/80) ===


static PyObject *
hir_direct_deopt(PyThreadState *tstate, _PyInterpreterFrame *frame, CodeState *code_state)
{
    return resume_in_interpreter(tstate, frame, code_state);
}

RT_HELPER("hir_direct_deopt", hir_direct_deopt);


static void
hir_direct_leave(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    clear_and_pop_frame(tstate, frame);
}

RT_HELPER("hir_direct_leave", hir_direct_leave);


// hir's FOR_ITER stub (lowering.entries) resumed a generator's compiled code, and it came back with anything but
// a yield: `result` is what it returned - the generator's end -, NULL - it raised -, or the sentinel - its code
// handed the frame to the interpreter, which finishes the resume.
static PyObject *
hir_gen_ended(PyThreadState *tstate, PyGenObject *gen, CodeState *code_state, PyObject *result)
{
    _PyInterpreterFrame *frame = &gen->gi_iframe;
    if (result == deopt_sentinel()) {
        result = resume_in_interpreter(tstate, frame, code_state);
    }
    else {
        tstate->current_frame = frame->previous;
        _PyEval_FrameClearAndPop(tstate, frame);  // (a generator's frame: CPython's own clear_gen_frame)
    }

    if (
        result == NULL ||
        ((_PyThreadStateImpl *)tstate)->generator_return_kind == GENERATOR_YIELD
    ) {
        return result;
    }

    Py_DECREF(result);
    return NULL;
}

RT_HELPER("hir_gen_ended", hir_gen_ended);


// hir's SEND stub (lowering.entries) resumed a generator's compiled code and it returned, raised, or deopted:
// finish as gen_resume does (0: yielded *out, 1: returned *out, -1: raised).
static int
hir_send_ended(
    PyThreadState *tstate,
    PyGenObject *gen,
    CodeState *code_state,
    PyObject *result,
    PyObject **out
) {
    _PyInterpreterFrame *frame = &gen->gi_iframe;
    if (result == deopt_sentinel()) {
        result = resume_in_interpreter(tstate, frame, code_state);
    }
    else {
        tstate->current_frame = frame->previous;
        _PyEval_FrameClearAndPop(tstate, frame);
    }

    *out = result;
    if (result == NULL) {
        return -1;
    }

    return ((_PyThreadStateImpl *)tstate)->generator_return_kind == GENERATOR_YIELD
        ? 0 : 1;
}

RT_HELPER("hir_send_ended", hir_send_ended);
