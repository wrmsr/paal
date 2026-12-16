#pragma once

// Eval-frame hook, hookless vectorcall & PY_START monitoring entry, recursion/TLBC/frame-teardown fast helpers,
// monitoring checks, and deopt-to-interpreter handoff.

#include <stdint.h>
#include <string.h>

#include "codestate.hh"
#include "python.hh"
#include "rt.hh"

#include "internal/pycore_ceval.h"        // _PyEval_FrameClearAndPop, _PyEval_EvalFrameDefault
#include "internal/pycore_frame.h"        // FRAME_CREATED, FRAME_SUSPENDED, FRAME_SUSPENDED_YIELD_FROM
#include "internal/pycore_instruments.h"  // _PyCoMonitoringData, _PY_MONITORING_LOCAL_EVENTS

#pragma GCC visibility push(hidden)


// The generated code's entry: (tstate, frame, code state, thread id, bytecode base). The last two are values the
// generated code cannot compute itself without what QBE lacks - the thread pointer (_Py_ThreadId(): the biased-
// refcount owner id the inlined incref/decref compare ob_tid against) and an acquire load (_PyFrame_GetBytecode reads
// the code's thread-local-bytecode array, which another thread may republish; frame->instr_ptr is set relative to it).
// Both are constant for the whole invocation, so the hook computes them once and passes them in registers.
typedef PyObject *(*PaalJitEntry)(PyThreadState *, _PyInterpreterFrame *, void *, uintptr_t, _Py_CODEUNIT *);


// A distinguished non-PyObject result the generated code returns to signal "I bailed to the interpreter": the frame is
// materialized at frame->instr_ptr and the eval-frame hook hands it to the default evaluator. Its unique address (a
// static, never a real object) is baked into the generated code; get_deopt_sentinel exposes it to the compiler.
extern PyObject paal_deopt_sentinel_storage;
#define PAAL_DEOPT_SENTINEL (&paal_deopt_sentinel_storage)


// A generator's native code yielded (docs/61): it left instr_ptr at the next instruction and the stackpointer below
// the value, and returned the value - an object of its own - with PAAL_YIELD_TAG set.
#define PAAL_YIELD_TAG (static_cast<uintptr_t>(2))
#define PAAL_YIELD_FROM_TAG (static_cast<uintptr_t>(4))  // ... a `yield from`'s (YIELD_VALUE's oparg 1)


// The monitoring events that are paal's own (docs/74), as the low word of the interpreter's global monitors has them:
// PY_START for the optimizer's tool id, while a session is installed with no hook. They are no reason to keep a
// frame in the interpreter - compiled code is what the counting is for.
static_assert(PY_MONITORING_EVENT_PY_START == 0, "PY_START is the first monitoring event");
#define PAAL_OWN_MONITORS (static_cast<uint64_t>(1) << PY_MONITORING_OPTIMIZER_ID)


// Shared state published for the hook & direct-call lock-free paths (defined in eval.cc).
extern PaalRtState *paal_rt_hot_state;
extern constinit thread_local bool paal_rt_tls_disabled PAAL_TLS_FAST;
extern constinit thread_local bool paal_rt_tls_self PAAL_TLS_FAST;
extern uintptr_t paal_rt_clean_ivers;
extern uintptr_t paal_rt_monitored_ivers;


// === Out-of-line slow paths & entry points (eval.cc) ===


__attribute__((noinline)) bool
paal_rt_frame_to_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame);

__attribute__((noinline)) bool
paal_rt_frame_ensure_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame);

__attribute__((noinline)) PyObject *
paal_rt_finish_yield(PyThreadState *tstate, _PyInterpreterFrame *frame, PyObject *tagged);

__attribute__((noinline)) PyObject *
paal_rt_make_generator(PyThreadState *tstate, _PyInterpreterFrame *frame);

__attribute__((noinline)) PyObject *
paal_rt_resume_in_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame, PaalCodeState *entry_code_state);

__attribute__((noinline)) bool
paal_rt_local_monitors_active(PyCodeObject *code);

__attribute__((noinline)) bool
paal_rt_global_monitors_clean_slow(PyThreadState *tstate);

PyObject *
paal_eval_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, int throwflag);

PyObject *
paal_rt_hookless_start(PyObject *module, PyObject *const *args, Py_ssize_t nargs);

PyObject *
paal_rt_swap_vectorcalls(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_pending_swaps(PyObject *module, PyObject *Py_UNUSED(args));


// === Hot inline helpers ===


// The Python-depth recursion count a frame takes on entering native code: the default evaluator's start_frame
// _Py_EnterRecursivePy, whose slow path (_Py_CheckRecursiveCallPy) is ceval-private and unexported - so it is mirrored
// here with the same counter, RecursionError message, and headroom/fatal behavior. The counter is decremented whether or
// not this fails, so every exit (including the failure) must undo it with paal_rt_leave_recursive_py.
static inline int
paal_rt_enter_recursive_py(PyThreadState *tstate)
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
paal_rt_leave_recursive_py(PyThreadState *tstate)
{
    tstate->py_recursion_remaining++;
}


__attribute__((always_inline)) static inline bool
paal_rt_frame_on_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    if (frame->tlbc_index == reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index) {
        return true;
    }
    return paal_rt_frame_to_thread_bytecode(tstate, frame);
}


// A returned frame's teardown (docs/55): _PyEval_FrameClearAndPop, transcribed for the frame every native call ends
// with - owned by the thread, no frame object made for it.
__attribute__((always_inline)) static inline void
paal_rt_clear_and_pop_frame(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    if (__builtin_expect(frame->owner != FRAME_OWNED_BY_THREAD || frame->frame_obj != nullptr, 0)) {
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
    if (__builtin_expect(frame->f_locals != nullptr, 0)) {
        Py_CLEAR(frame->f_locals);
    }
    PyStackRef_CLEAR(frame->f_funcobj);
    PyStackRef_CLEAR(frame->f_executable);
    // _PyThreadState_PopFrame: the frame at the base of its chunk frees the chunk (CPython's own); else the top drops
    PyObject **base = reinterpret_cast<PyObject **>(frame);
    if (__builtin_expect(base == &tstate->datastack_chunk->data[0], 0)) {
        _PyThreadState_PopFrame(tstate, frame);
    }
    else {
        tstate->datastack_top = base;
    }
}


__attribute__((always_inline)) static inline PyObject *
paal_rt_finish_yield_of(PyThreadState *tstate, PyGenObject *gen, _PyInterpreterFrame *frame, PyObject *tagged)
{
    uintptr_t bits = reinterpret_cast<uintptr_t>(tagged);
    tstate->exc_info = gen->gi_exc_state.previous_item;
    gen->gi_exc_state.previous_item = nullptr;
    _PyThreadState_UpdateLastProfiledFrame(tstate, frame, frame->previous);
    frame->previous = nullptr;
    reinterpret_cast<_PyThreadStateImpl *>(tstate)->generator_return_kind = _PyThreadStateImpl::GENERATOR_YIELD;
    FT_ATOMIC_STORE_INT8_RELEASE(
        gen->gi_frame_state,
        (bits & PAAL_YIELD_FROM_TAG) ? FRAME_SUSPENDED_YIELD_FROM : FRAME_SUSPENDED
    );
    return reinterpret_cast<PyObject *>(bits & ~(PAAL_YIELD_TAG | PAAL_YIELD_FROM_TAG));
}


static inline bool
paal_rt_monitoring_active(PyInterpreterState *interp, PyCodeObject *code)
{
    static_assert(sizeof(interp->monitors) == 16, "_Py_GlobalMonitors layout changed");
    uint64_t g[2];
    memcpy(g, &interp->monitors, sizeof g);
    g[0] &= ~_Py_atomic_load_uint64_relaxed(&paal_rt_own_monitors);  // (paal's own: how it counts without a hook)
    if ((g[0] | g[1]) != 0) {
        return true;
    }
    _PyCoMonitoringData *m = static_cast<_PyCoMonitoringData *>(_Py_atomic_load_ptr_acquire(&code->_co_monitoring));
    return m != nullptr && paal_rt_local_monitors_active(code);
}


static inline bool
paal_rt_global_monitors_clean(PyThreadState *tstate)
{
    uintptr_t eb = _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker);
    if (__builtin_expect(eb == _Py_atomic_load_uintptr_relaxed(&paal_rt_clean_ivers), 1)) {
        return true;
    }
    uintptr_t iv = eb & ~static_cast<uintptr_t>(_PY_EVAL_EVENTS_MASK);
    if (iv == _Py_atomic_load_uintptr_relaxed(&paal_rt_monitored_ivers)) {
        return false;
    }
    return paal_rt_global_monitors_clean_slow(tstate);
}


static inline bool
paal_rt_monitoring_active_tstate(PyThreadState *tstate, PyCodeObject *code)
{
    if (!paal_rt_global_monitors_clean(tstate)) {
        return true;
    }
    _PyCoMonitoringData *m = static_cast<_PyCoMonitoringData *>(_Py_atomic_load_ptr_acquire(&code->_co_monitoring));
    return m != nullptr && paal_rt_local_monitors_active(code);
}


// The lock-free lookup of a frame's code state, when the installed session is this interpreter's and its generation
// current; nullptr otherwise (the locked path decides).
static inline PaalCodeState *
paal_rt_hot_code_state(PyThreadState *tstate, PyCodeObject *code, PaalRtState **state_out)
{
    PaalRtState *state = static_cast<PaalRtState *>(_Py_atomic_load_ptr_acquire(&paal_rt_hot_state));
    if (state == nullptr || _Py_atomic_load_ptr_relaxed(&state->interp) != tstate->interp) {
        return nullptr;
    }
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    if (code_state == nullptr ||
            _Py_atomic_load_uint64_relaxed(&code_state->generation) !=
                _Py_atomic_load_uint64_relaxed(&state->generation)) {
        return nullptr;
    }
    *state_out = state;
    return code_state;
}


// Run a frame on its native code. Owns the frame's lifecycle from here (teardown, or the deopt hand-off to ceval).
// (always inlined: the hook and the direct-call entry each run it on every native call - one call layer less, docs/45)
__attribute__((always_inline)) static inline PyObject *
paal_rt_run_native(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    PaalJitEntry entry,
    PaalCodeState *entry_code_state
) {
    // A generator function's own call (docs/61) - or a coroutine's, an async generator's: its frame runs
    // RETURN_GENERATOR - the generator made, the frame copied into it - and returns it. That is the interpreter's;
    // the native code is for the generator's frame, each time it is resumed.
    if (_PyFrame_GetCode(frame)->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) {
        if (frame->owner != FRAME_OWNED_BY_GENERATOR) {
            return paal_rt_make_generator(tstate, frame);
        }
        // A resume. ceval's RESUME after a yield looks at the eval breaker before the generator's next instruction -
        // so a signal that came in while it was suspended is raised inside it, where its own `except` can see it
        // (test_generators' test_raise_and_yield_from: SIGINT, then send) - and after a `yield from` or an await does
        // not, which leaves it to the innermost generator's. The generated code has no such check at its resume
        // points (docs/65: the signal was delivered after the generator had gone on and returned). So with anything
        // pending this resume is the interpreter's, which does exactly that; the next one comes back here.
        if (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) {
            return _PyEval_EvalFrameDefault(tstate, frame, 0);
        }
        // The generated code's loops report a quiescent state - ceval's does on every back-edge - on the
        // first back-edge of an invocation and every so many after; a generator's loop, entered anew at each resume,
        // counts from the start each time and is not made to call out for it every time round (docs/69). So the
        // resume reports it: nothing above this frame holds what a quiescent state lets go of, as nothing does
        // above a frame ceval reports one from.
        _Py_qsbr_quiescent_state(reinterpret_cast<_PyThreadStateImpl *>(tstate)->qsbr);
    }

    if (!paal_rt_frame_on_thread_bytecode(tstate, frame)) {
        return _PyEval_EvalFrameDefault(tstate, frame, 0);  // (the frame has not started: ceval takes it whole)
    }

    // Recursion guards, applied exactly as the default evaluator applies them on entry. Without them a jitted
    // frame recursing into jitted frames never hit the recursion limit and ran the machine stack out - a segfault
    // instead of a RecursionError. First the machine-stack check (_PyEval_EvalFrameDefault's entry), then the
    // Python-depth count (its start_frame). Either failure tears the frame down unlinked and with no traceback
    // entry, as ceval's does: the frame never started running.
    if (_Py_EnterRecursiveCallTstate(tstate, "")) {
        _PyEval_FrameClearAndPop(tstate, frame);
        return nullptr;
    }
    if (paal_rt_enter_recursive_py(tstate)) {
        paal_rt_leave_recursive_py(tstate);
        _PyEval_FrameClearAndPop(tstate, frame);
        return nullptr;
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
        paal_frame_bytecode(frame, _PyFrame_GetCode(frame))
    );

    // The frame has finished running native code: release its Python-depth count before anything else, as ceval's
    // return and unwind paths do (ahead of the teardown, which can run finalizers). On a deopt this is load-bearing
    // too - the default evaluator takes its own count for the frame when it resumes it.
    paal_rt_leave_recursive_py(tstate);

    if (result == PAAL_DEOPT_SENTINEL) {
        return paal_rt_resume_in_interpreter(tstate, frame, entry_code_state);
    }

    // (An exception propagating out: the generated code already recorded this frame in its traceback where the error
    // arose - ceval's `error:` - so there is nothing to add on the way out; docs/41.)

    // Restore the caller as current, then tear our frame down (clear locals/stack, decref code, pop the data
    // stack) like the default's RETURN path - without this every local, arguments included, leaks.
    tstate->current_frame = frame->previous;
    if (reinterpret_cast<uintptr_t>(result) & PAAL_YIELD_TAG) {
        return paal_rt_finish_yield(tstate, frame, result);
    }
    paal_rt_clear_and_pop_frame(tstate, frame);
    return result;
}


// The hook's step for a READY code: count the call toward a tier-up when one is armed, then run the native code.
__attribute__((always_inline)) static inline PyObject *
paal_rt_enter_ready(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    PaalRtState *state,
    PyCodeObject *code,
    PaalCodeState *code_state,
    PaalJitEntry entry)
{
    uint64_t at = _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at);
    if (at != 0 || _Py_atomic_load_int_relaxed(&state->call_stats)) {
        uint64_t calls = paal_cs_bump(&code_state->native_calls);
        if (at != 0 && calls >= at && _Py_atomic_compare_exchange_uint64(&code_state->tier_up_at, &at, 0)) {
            bool is_self = paal_rt_tls_self || (_Py_atomic_load_uint8_relaxed(&code_state->self_code) == 1);
            paal_rt_enqueue_claimed(
                state, code_state, code, -1, true, frame, true, false, nullptr, false, is_self);
        }
    }
    return paal_rt_run_native(tstate, frame, entry, code_state);
}

#pragma GCC visibility pop
