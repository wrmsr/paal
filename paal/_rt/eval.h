#pragma once

// Eval-frame hook, hookless vectorcall & PY_START monitoring entry, recursion/TLBC/frame-teardown fast helpers,
// monitoring checks, and deopt-to-interpreter handoff.

#include "py.h"

#include <string.h>

#include "codestate.h"
#include "reclaim.h"
#include "rt.h"

#include "internal/pycore_ceval.h"        // _PyEval_FrameClearAndPop, _PyEval_EvalFrameDefault
#include "internal/pycore_frame.h"        // FRAME_CREATED, FRAME_SUSPENDED, FRAME_SUSPENDED_YIELD_FROM
#include "internal/pycore_instruments.h"  // _PyCoMonitoringData, _PY_MONITORING_UNGROUPED_EVENTS


// === === === //


// The generated code's entry: (tstate, frame, code state, thread id, bytecode base). The last two are values the
// generated code cannot compute itself without what QBE lacks - the thread pointer (_Py_ThreadId(): the biased-
// refcount owner id the inlined incref/decref compare ob_tid against) and an acquire load (_PyFrame_GetBytecode reads
// the code's thread-local-bytecode array, which another thread may republish; frame->instr_ptr is set relative to it).
// Both are constant for the whole invocation, so the hook computes them once and passes them in registers.
typedef PyObject *(*JitEntry)(PyThreadState *, _PyInterpreterFrame *, void *, uintptr_t, _Py_CODEUNIT *);


// A distinguished non-PyObject result the generated code returns to signal "I bailed to the interpreter": the frame is
// materialized at frame->instr_ptr and the eval-frame hook hands it to the default evaluator. Its unique address (a
// static, never a real object) is baked into the generated code; get_deopt_sentinel exposes it to the compiler.
extern PyObject deopt_sentinel_storage;

static inline PyObject *
deopt_sentinel(void)
{
    return &deopt_sentinel_storage;
}


// A generator's native code yielded (docs/61): it left instr_ptr at the next instruction and the stackpointer below
// the value, and returned the value - an object of its own - with YIELD_TAG set.
#define YIELD_TAG ((uintptr_t)2)
#define YIELD_FROM_TAG ((uintptr_t)4)  // ... a `yield from`'s (YIELD_VALUE's oparg 1)


// The monitoring events that are our own (docs/74), as the low word of the interpreter's global monitors has them:
// PY_START for the optimizer's tool id, while a session is installed with no hook. They are no reason to keep a
// frame in the interpreter - compiled code is what the counting is for.
_Static_assert(PY_MONITORING_EVENT_PY_START == 0, "PY_START is the first monitoring event");
#define OWN_MONITORS (UINT64_C(1) << PY_MONITORING_OPTIMIZER_ID)


// Shared state published for the hook & direct-call lock-free paths (defined in eval.c).
extern RtState *hot_state;
extern _Thread_local bool tls_disabled RT_TLS_FAST;
extern _Thread_local bool tls_self RT_TLS_FAST;
extern _Thread_local bool tls_self_no_enqueue RT_TLS_FAST;
extern uintptr_t clean_ivers;
extern uintptr_t monitored_ivers;
extern int any_monitoring_mark;


// === Out-of-line slow paths & entry points (eval.c) ===


__attribute__((noinline)) bool
frame_to_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame);

__attribute__((noinline)) bool
frame_ensure_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame);

__attribute__((noinline)) PyObject *
finish_yield(PyThreadState *tstate, _PyInterpreterFrame *frame, PyObject *tagged);

__attribute__((noinline)) PyObject *
make_generator(PyThreadState *tstate, _PyInterpreterFrame *frame);

__attribute__((noinline)) bool
is_periodic_handover(PyThreadState *tstate, CodeState *code_state, PyCodeObject *code, _PyInterpreterFrame *frame);

__attribute__((noinline)) PyObject *
resume_in_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame, CodeState *entry_code_state);

__attribute__((noinline)) bool
local_monitors_active_locked(PyCodeObject *code);

__attribute__((noinline)) bool
global_monitors_clean_slow(PyThreadState *tstate);

__attribute__((noinline)) bool
clear_stale_gil_drop_request_slow(PyThreadState *tstate);

// CPython 3.15.3t bug (Python/ceval_gil.c): transient GIL enable/disable on C-extension import
// (_PyEval_EnableGILTransient / _PyEval_DisableGIL) can leave _PY_GIL_DROP_REQUEST_BIT set on another thread
// after gil->enabled returns to 0, and _Py_HandlePending() never clears it while the GIL is disabled. Called
// strictly on slow paths after eval_breaker has already failed a fast check.
static inline bool
clear_stale_gil_drop_request(PyThreadState *tstate)
{
#ifdef Py_GIL_DISABLED
    if ((_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_GIL_DROP_REQUEST_BIT) != 0) {
        return clear_stale_gil_drop_request_slow(tstate);
    }
#else
    (void)tstate;
#endif
    return false;
}

PyObject *
eval_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, int throwflag);

bool
hookless_queue_func_wref(RtState *state, CodeState *code_state, PyObject *wref);

void *
alloc_self_swap_pending(void);

void
free_self_swap_pending(void *vec);

int
traverse_self_swap_pending(void *vec, visitproc visit, void *arg);


// === Hot inline helpers ===


// The Python-depth recursion count a frame takes on entering native code: the default evaluator's start_frame
// _Py_EnterRecursivePy, whose slow path (_Py_CheckRecursiveCallPy) is ceval-private and unexported - so it is mirrored
// here with the same counter, RecursionError message, and headroom/fatal behavior. The counter is decremented whether or
// not this fails, so every exit (including the failure) must undo it with leave_recursive_py.
static inline int
enter_recursive_py(PyThreadState *tstate)
{
    if (tstate->py_recursion_remaining-- > 0) {
        return 0;
    }

    if (tstate->recursion_headroom) {
        // already raising a RecursionError (formatting it can recurse a little): allow it some slack, like ceval
        if (tstate->py_recursion_remaining < -50) {
            Py_FatalError("Cannot recover from Python stack overflow.");
        }
        return 0;
    }

    tstate->recursion_headroom++;
    PyErr_SetString(PyExc_RecursionError, "maximum recursion depth exceeded");
    tstate->recursion_headroom--;
    return -1;
}


static inline void
leave_recursive_py(PyThreadState *tstate)
{
    tstate->py_recursion_remaining++;
}


__attribute__((always_inline)) static inline bool
frame_on_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    if (frame->tlbc_index == ((_PyThreadStateImpl *)tstate)->tlbc_index) {
        return true;
    }

    return frame_to_thread_bytecode(tstate, frame);
}


// A returned frame's teardown (docs/55): _PyEval_FrameClearAndPop, transcribed for the frame every native call ends
// with - owned by the thread, no frame object made for it.
__attribute__((always_inline)) static inline void
clear_and_pop_frame(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    if (__builtin_expect(frame->owner != FRAME_OWNED_BY_THREAD || frame->frame_obj != NULL, 0)) {
        _PyEval_FrameClearAndPop(tstate, frame);
        return;
    }

    _PyThreadState_UpdateLastProfiledFrame(tstate, frame, tstate->current_frame);

    _PyStackRef *sp = frame->stackpointer;
    _PyStackRef *locals = frame->localsplus;
    frame->stackpointer = locals;
    while (sp > locals) {
        sp--;
        PyStackRef_XCLOSE(*sp);
    }

    if (__builtin_expect(frame->f_locals != NULL, 0)) {
        Py_CLEAR(frame->f_locals);
    }

    PyStackRef_CLEAR(frame->f_funcobj);
    PyStackRef_CLEAR(frame->f_executable);

    // _PyThreadState_PopFrame: the frame at the base of its chunk frees the chunk (CPython's own); else the top drops
    PyObject **base = (PyObject **)frame;
    if (__builtin_expect(base == &tstate->datastack_chunk->data[0], 0)) {
        _PyThreadState_PopFrame(tstate, frame);
    }
    else {
        tstate->datastack_top = base;
    }
}


__attribute__((always_inline)) static inline PyObject *
finish_yield_of(PyThreadState *tstate, PyGenObject *gen, _PyInterpreterFrame *frame, PyObject *tagged)
{
    uintptr_t bits = (uintptr_t)tagged;

    tstate->exc_info = gen->gi_exc_state.previous_item;
    gen->gi_exc_state.previous_item = NULL;
    _PyThreadState_UpdateLastProfiledFrame(tstate, frame, frame->previous);
    frame->previous = NULL;
    ((_PyThreadStateImpl *)tstate)->generator_return_kind = GENERATOR_YIELD;

    FT_ATOMIC_STORE_INT8_RELEASE(
        gen->gi_frame_state,
        (bits & YIELD_FROM_TAG) ? FRAME_SUSPENDED_YIELD_FROM : FRAME_SUSPENDED
    );

    return (PyObject *)(bits & ~(YIELD_TAG | YIELD_FROM_TAG));
}


static inline bool
local_monitors_active_tstate(PyThreadState *tstate, PyCodeObject *code, _PyCoMonitoringData *m)
{
    uintptr_t civ = _Py_atomic_load_uintptr_acquire(&code->_co_instrumentation_version);
    uintptr_t tv = _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & ~(uintptr_t)_PY_EVAL_EVENTS_MASK;

    if (__builtin_expect(civ != 0 && civ == tv, 1)) {
        _Static_assert(sizeof(m->local_monitors.tools) == 16, "_Py_LocalMonitors layout changed");
        uint64_t tools[2];
        memcpy(tools, m->local_monitors.tools, sizeof tools);
        return (tools[0] | tools[1]) != 0;
    }

    return local_monitors_active_locked(code);
}


static inline bool
monitoring_active(PyInterpreterState *interp, PyCodeObject *code)
{
    _Static_assert(sizeof(interp->monitors) == 16, "_Py_GlobalMonitors layout changed");
    uint64_t g[2];
    memcpy(g, &interp->monitors, sizeof g);
    g[0] &= ~_Py_atomic_load_uint64_relaxed(&own_monitors);  // (our own: how we count without a hook)
    if ((g[0] | g[1]) != 0) {
        return true;
    }

    _PyCoMonitoringData *m = (_PyCoMonitoringData *)_Py_atomic_load_ptr_acquire(&code->_co_monitoring);
    return m != NULL && local_monitors_active_locked(code);
}


static inline bool
global_monitors_clean(PyThreadState *tstate)
{
    uintptr_t eb = _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker);
    if (__builtin_expect(eb == _Py_atomic_load_uintptr_relaxed(&clean_ivers), 1)) {
        return true;
    }

    uintptr_t iv = eb & ~(uintptr_t)_PY_EVAL_EVENTS_MASK;
    if (iv == _Py_atomic_load_uintptr_relaxed(&monitored_ivers)) {
        return false;
    }

    return global_monitors_clean_slow(tstate);
}


static inline bool
monitoring_active_tstate(PyThreadState *tstate, PyCodeObject *code)
{
    if (!global_monitors_clean(tstate)) {
        return true;
    }

    _PyCoMonitoringData *m = (_PyCoMonitoringData *)_Py_atomic_load_ptr_acquire(&code->_co_monitoring);
    return m != NULL && local_monitors_active_tstate(tstate, code, m);
}


// The lock-free lookup of a frame's code state, when the installed session is this interpreter's and its generation
// current; NULL otherwise (the locked path decides).
static inline CodeState *
hot_code_state(PyThreadState *tstate, PyCodeObject *code, RtState **state_out)
{
    RtState *state = (RtState *)_Py_atomic_load_ptr_acquire(&hot_state);
    if (state == NULL || _Py_atomic_load_ptr_relaxed(&state->interp) != tstate->interp) {
        return NULL;
    }

    CodeState *code_state = find_code_state(state, code);
    if (
        code_state == NULL ||
        _Py_atomic_load_uint64_relaxed(&code_state->generation) != _Py_atomic_load_uint64_relaxed(&state->generation)
    ) {
        return NULL;
    }

    *state_out = state;
    return code_state;
}


// Run a frame on its native code. Owns the frame's lifecycle from here (teardown, or the deopt hand-off to ceval).
// (always inlined: the hook and the direct-call entry each run it on every native call - one call layer less, docs/45;
// _Py_NO_SANITIZE_FUNCTION: JIT-emitted entry points have no Clang -fsanitize=function type signature prologue.)
__attribute__((always_inline)) _Py_NO_SANITIZE_FUNCTION static inline PyObject *
run_native(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    JitEntry entry,
    CodeState *entry_code_state
) {
    // A generator function's own call (docs/61) - or a coroutine's, an async generator's: its frame runs
    // RETURN_GENERATOR - the generator made, the frame copied into it - and returns it. That is the interpreter's;
    // the native code is for the generator's frame, each time it is resumed.
    bool is_gen = (_PyFrame_GetCode(frame)->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0;
    if (is_gen) {
        if (frame->owner != FRAME_OWNED_BY_GENERATOR) {
            return make_generator(tstate, frame);
        }

        // A resume. ceval's RESUME after a yield looks at the eval breaker before the generator's next instruction -
        // so a signal that came in while it was suspended is raised inside it, where its own `except` can see it
        // (test_generators' test_raise_and_yield_from: SIGINT, then send) - and after a `yield from` or an await does
        // not, which leaves it to the innermost generator's. The generated code has no such check at its resume
        // points (docs/65: the signal was delivered after the generator had gone on and returned). So with anything
        // pending this resume is the interpreter's, which does exactly that; the next one comes back here.
        if (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) {
            if (
                !clear_stale_gil_drop_request(tstate) ||
                (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) != 0
            ) {
                return _PyEval_EvalFrameDefault(tstate, frame, 0);
            }
        }
    }

    // Design A active-code stack push BEFORE any QSBR quiescent state following the load of `entry`.
    ACTIVE_CODE_GUARD(active_guard, tstate, (void *)entry);

    if (is_gen) {
        // The generated code's loops report a quiescent state - ceval's does on every back-edge - on the
        // first back-edge of an invocation and every so many after; a generator's loop, entered anew at each resume,
        // counts from the start each time and is not made to call out for it every time round (docs/69). So the
        // resume reports it: nothing above this frame holds what a quiescent state lets go of, as nothing does
        // above a frame ceval reports one from.
        _Py_qsbr_quiescent_state(((_PyThreadStateImpl *)tstate)->qsbr);
    }

    if (!frame_on_thread_bytecode(tstate, frame)) {
        return _PyEval_EvalFrameDefault(tstate, frame, 0);  // (the frame has not started: ceval takes it whole)
    }

    // Recursion guards, applied exactly as the default evaluator applies them on entry. Without them a jitted
    // frame recursing into jitted frames never hit the recursion limit and ran the machine stack out - a segfault
    // instead of a RecursionError. First the machine-stack check (_PyEval_EvalFrameDefault's entry), then the
    // Python-depth count (its start_frame). Either failure tears the frame down unlinked and with no traceback
    // entry, as ceval's does: the frame never started running.
    if (_Py_EnterRecursiveCallTstate(tstate, "")) {
        _PyEval_FrameClearAndPop(tstate, frame);
        return NULL;
    }

    if (enter_recursive_py(tstate)) {
        leave_recursive_py(tstate);
        _PyEval_FrameClearAndPop(tstate, frame);
        return NULL;
    }

    // Match the default evaluator's frame lifecycle. Make our frame the current frame while native code runs, so
    // that (a) sub-calls made from jitted code link their previous pointer to us, (b) sys._getframe()/introspection
    // sees this frame, and (c) - load-bearing - the cycle GC, which walks live frames via tstate->current_frame,
    // traces this frame's operand-stack refs during execution.
    frame->previous = tstate->current_frame;
    tstate->current_frame = frame;

    // Native code evaluates the frame and yields the result (a new reference, or NULL on exception, with
    // frame->stackpointer left at the live operand depth).
    PyObject *result = entry(
        tstate,
        frame,
        entry_code_state,
        _Py_ThreadId(),
        frame_bytecode(frame, _PyFrame_GetCode(frame))
    );
    active_code_guard_release(&active_guard);

    // The frame has finished running native code: release its Python-depth count before anything else, as ceval's
    // return and unwind paths do (ahead of the teardown, which can run finalizers). On a deopt this is load-bearing
    // too - the default evaluator takes its own count for the frame when it resumes it.
    leave_recursive_py(tstate);

    if (result == deopt_sentinel()) {
        return resume_in_interpreter(tstate, frame, entry_code_state);
    }

    // (An exception propagating out: the generated code already recorded this frame in its traceback where the error
    // arose - ceval's `error:` - so there is nothing to add on the way out; docs/41.)

    // Restore the caller as current, then tear our frame down (clear locals/stack, decref code, pop the data
    // stack) like the default's RETURN path - without this every local, arguments included, leaks.
    tstate->current_frame = frame->previous;

    if ((uintptr_t)result & YIELD_TAG) {
        return finish_yield(tstate, frame, result);
    }

    clear_and_pop_frame(tstate, frame);
    return result;
}


// The hook's step for a READY code: count the call toward a tier-up when one is armed, then run the native code.
__attribute__((always_inline)) static inline PyObject *
enter_ready(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    RtState *state,
    PyCodeObject *code,
    CodeState *code_state,
    JitEntry entry,
    bool count_tier_up
) {
    if (__builtin_expect(_Py_atomic_load_int_relaxed(&state->sync_pending) != 0, 0)) {
        if (!drain_sync_pending(state)) {
            _PyEval_FrameClearAndPop(tstate, frame);
            return NULL;
        }

        entry = (JitEntry)_Py_atomic_load_ptr_acquire(&code_state->entry);
        if (entry == NULL) {
            return _PyEval_EvalFrameDefault(tstate, frame, 0);
        }
    }

    if (__builtin_expect(_Py_atomic_load_uint8_relaxed(&code_state->cold_probe_state) == 1, 0)) {
        reclaim_touch_code_state(code_state);
    }

    uint64_t at = _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at);
    bool do_tier_up = (at != 0 && !tls_self_no_enqueue && count_tier_up);

    if (do_tier_up || _Py_atomic_load_int_relaxed(&state->call_stats)) {
        uint64_t calls = cs_bump(&code_state->native_calls);

        if (
            do_tier_up &&
            calls >= at &&
            !budget_compile_paused() &&
            _Py_atomic_compare_exchange_uint64(&code_state->tier_up_at, &at, 0)
        ) {
            bool is_self = tls_self || (_Py_atomic_load_uint8_relaxed(&code_state->self_code) == 1);

            if (!enqueue_claimed(
                state,
                code_state,
                code,
                -1,
                true,
                frame,
                true,
                false,
                NULL,
                false,
                is_self,
                true
            )) {
                _PyEval_FrameClearAndPop(tstate, frame);
                return NULL;
            }

            // enqueue_claimed may detach (PyWeakref_NewRef / rt_lock), during which a background compile +
            // reclaim_sweep can replace and reap the prior entry; always reload before entering native code.
            entry = (JitEntry)_Py_atomic_load_ptr_acquire(&code_state->entry);
            if (entry == NULL) {
                return _PyEval_EvalFrameDefault(tstate, frame, 0);
            }
        }
    }

    return run_native(tstate, frame, entry, code_state);
}


// Invoke a callee's frameless register-passing entry (`fast_frameless_entry`) with already-prepared borrowed
// argument pointers `a[0..total_args-1]` (0..7). Caller keeps all `a[i]` alive across the call.
__attribute__((always_inline)) _Py_NO_SANITIZE_FUNCTION static inline bool
invoke_frameless_raw(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    PyObject *func,
    CodeState *code_state,
    PyObject *const *a,
    int total_args,
    PyObject **result_out
) {
    if (total_args > 7) {
        return false;
    }

    void *fl = _Py_atomic_load_ptr_acquire(&code_state->fast_frameless_entry);
    if (fl == NULL) {
        return false;
    }

    if (__builtin_expect(
        _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) != _Py_atomic_load_uintptr_relaxed(&clean_ivers),
        0
    )) {
        if (
            !clear_stale_gil_drop_request(tstate) ||
            _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) != _Py_atomic_load_uintptr_relaxed(&clean_ivers)
        ) {
            return false;
        }
    }

    uintptr_t tid = _Py_ThreadId();
    PyObject *res = NULL;

    {
        FRAMELESS_GUARD(tstate);

        switch (total_args) {
            case 0:
                res = ((PyObject *(*)(
                    PyThreadState *, PyObject *, uintptr_t
                ))fl)(tstate, func, tid);
                break;

            case 1:
                res = ((PyObject *(*)(
                    PyThreadState *, PyObject *, uintptr_t, PyObject *
                ))fl)(tstate, func, tid, a[0]);
                break;

            case 2:
                res = ((PyObject *(*)(
                    PyThreadState *, PyObject *, uintptr_t, PyObject *, PyObject *
                ))fl)(tstate, func, tid, a[0], a[1]);
                break;

            case 3:
                res = ((PyObject *(*)(
                    PyThreadState *, PyObject *, uintptr_t, PyObject *, PyObject *, PyObject *
                ))fl)(tstate, func, tid, a[0], a[1], a[2]);
                break;

            case 4:
                res = ((PyObject *(*)(
                    PyThreadState *, PyObject *, uintptr_t, PyObject *, PyObject *, PyObject *, PyObject *
                ))fl)(tstate, func, tid, a[0], a[1], a[2], a[3]);
                break;

            case 5:
                res = ((PyObject *(*)(
                    PyThreadState *, PyObject *, uintptr_t,
                    PyObject *, PyObject *, PyObject *, PyObject *, PyObject *
                ))fl)(tstate, func, tid, a[0], a[1], a[2], a[3], a[4]);
                break;

            case 6:
                res = ((PyObject *(*)(
                    PyThreadState *, PyObject *, uintptr_t,
                    PyObject *, PyObject *, PyObject *, PyObject *, PyObject *, PyObject *
                ))fl)(tstate, func, tid, a[0], a[1], a[2], a[3], a[4], a[5]);
                break;

            case 7:
                res = ((PyObject *(*)(
                    PyThreadState *, PyObject *, uintptr_t,
                    PyObject *, PyObject *, PyObject *, PyObject *, PyObject *, PyObject *, PyObject *
                ))fl)(tstate, func, tid, a[0], a[1], a[2], a[3], a[4], a[5], a[6]);
                break;

            default:
                return false;
        }
    }

    uintptr_t rv = (uintptr_t)res;
    if (__builtin_expect(rv > 4u, 1)) {
        *result_out = res;
        return true;
    }

    if (rv == 2u) {
        return false;  // FRAMELESS_DEOPT: fall through to framed path
    }

    *result_out = hir_frameless_finish(tstate, caller);
    return true;
}
