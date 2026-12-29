// Eval-frame hook, hookless vectorcall & PY_START monitoring entry, deopt handoff, and pushed-frame evaluation.

#include "python.hh"

#include <stdint.h>
#include <string.h>

#include <new>
#include <vector>

#include "codestate.hh"
#include "eval.hh"
#include "raii.hh"
#include "reclaim.hh"
#include "registry.hh"
#include "rt.hh"

#include "internal/pycore_ceval.h"
#include "internal/pycore_code.h"             // _Py_Instrument
#include "internal/pycore_function.h"         // FUNC_VERSION_CLEARED, FUNC_VERSION_FIRST_VALID
#include "internal/pycore_instruments.h"
#include "internal/pycore_opcode_metadata.h"  // _PyOpcode_Deopt
#include "internal/pycore_pystate.h"          // _PyEval_StopTheWorld, _PyEval_StartTheWorld


namespace rt {


PyObject deopt_sentinel_storage;

// The installed state, published for the hook's lock-free path (release-stored by install, cleared by uninstall and
// module teardown). The state is the module state, so a reader that loaded it just before an uninstall still points at
// live memory.
RtState *hot_state = nullptr;

// Per-thread "never JIT on this thread" (the JIT compiler thread itself).
constinit thread_local bool tls_disabled RT_TLS_FAST = false;
// Per-thread "live self-acceleration mode" (enabled on ephemeral scratch threads during compiler execution).
constinit thread_local bool tls_self RT_TLS_FAST = false;
// Suppress counting/enqueuing new self-compiles and self-tier-ups while serving a self-compile job (still runs
// already-compiled compiler native code).
constinit thread_local bool tls_self_no_enqueue RT_TLS_FAST = false;

uint64_t own_monitors = 0;

// Cached clean/monitored `instrumentation_version` (high bits of `tstate->eval_breaker`, low _PY_EVAL_EVENTS_BITS zero)
// for the active session's interpreter. Any global monitoring change stops the world and advances
// `instrumentation_version` across all threads; `UINTPTR_MAX` is an impossible clean value (all low event bits set)
// used when uninitialized or switching `own_monitors`.
uintptr_t clean_ivers = UINTPTR_MAX;
uintptr_t monitored_ivers = UINTPTR_MAX;

// Sticky flag raised when any code object is marked with `@compile_under_instrumentation` or attached with
// `run_under_monitoring=True`. While zero (every normal process), `eval_frame` bypasses CodeState lookup, counting,
// and queueing completely whenever monitoring is active and tail-calls `_PyEval_EvalFrameDefault`.
int any_monitoring_mark = 0;


// === TLBC switch, yield teardown, generator creation & deopt handoff ===


// Is the frame on its thread's own copy of the bytecode (docs/43)? In the free-threaded build each thread specializes
// its own copy (thread-local bytecode, TLBC); a new frame starts on the shared copy (index 0, the main thread's) when
// this thread has none yet, and ceval moves it to the thread's copy at RESUME, creating that copy. Native code never
// executes RESUME - so a frame paal ran stayed on the shared copy, and a deopt resumed it in ceval mid-function THERE:
// two threads specializing one instruction at once tore its inline cache (a BINARY_OP_EXTEND calling through a garbage
// descriptor). So, as RESUME's _LOAD_BYTECODE does: switch the frame to the thread's copy when it exists; when it does
// not, return false - this call runs in ceval, whose RESUME creates the copy every later frame then starts on.
__attribute__((noinline)) bool
frame_to_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    _Py_CODEUNIT *bytecode = _PyCode_GetTLBCFast(tstate, _PyFrame_GetCode(frame));
    if (bytecode == nullptr) {
        return false;
    }
    ptrdiff_t off = frame->instr_ptr - _PyFrame_GetBytecode(frame);
    frame->tlbc_index = reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index;
    frame->instr_ptr = bytecode + off;
    return true;
}


// Prepare `frame` for mid-function resumption in `_PyEval_EvalFrameDefault` (bypassing RESUME's _LOAD_BYTECODE and
// _MAYBE_INSTRUMENT): sync `_co_instrumentation_version` / instrumented opcodes (mirroring ceval.c's throwflag path)
// and switch `frame` to the current thread's TLBC copy (allocating one via _PyCode_GetTLBC when this thread has never
// executed RESUME on `code`). `frame` must be linked on `tstate->current_frame` so any concurrent STW monitoring
// update also refreshes `code`. Preserves any active exception on `tstate`.
__attribute__((noinline)) bool
frame_ensure_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (!(code->co_flags & CO_NO_MONITORING_EVENTS)) {
        uintptr_t global_ver =
            _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & ~static_cast<uintptr_t>(_PY_EVAL_EVENTS_MASK);
        uintptr_t code_ver = _Py_atomic_load_uintptr_acquire(&code->_co_instrumentation_version);
        if (__builtin_expect(code_ver != global_ver, 0)) {
            PyObject *saved_exc = PyErr_GetRaisedException();
            int err = _Py_Instrument(code, tstate->interp);
            if (err < 0) {
                Py_XDECREF(saved_exc);
                return false;
            }
            if (saved_exc != nullptr) {
                PyErr_SetRaisedException(saved_exc);
            }
        }
    }
    if (frame->tlbc_index == reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index) {
        return true;
    }
    if (frame_to_thread_bytecode(tstate, frame)) {
        return true;
    }
    ptrdiff_t off = frame->instr_ptr - frame_bytecode(frame, code);
    PyObject *saved_exc = PyErr_GetRaisedException();
    _Py_CODEUNIT *bytecode = _PyCode_GetTLBC(code);
    if (bytecode == nullptr) {
        if (saved_exc != nullptr) {
            PyErr_SetRaisedException(saved_exc);
        }
        return false;
    }
    if (saved_exc != nullptr) {
        PyErr_SetRaisedException(saved_exc);
    }
    frame->tlbc_index = reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index;
    frame->instr_ptr = bytecode + off;
    return true;
}


// (out of line where any frame may be the one: the hook's path, most of whose frames are not generators')
__attribute__((noinline)) PyObject *
finish_yield(PyThreadState *tstate, _PyInterpreterFrame *frame, PyObject *tagged)
{
    return finish_yield_of(tstate, _PyGen_GetGeneratorFromFrame(frame), frame, tagged);
}


// A generator function's own call (docs/61): RETURN_GENERATOR (bytecodes.c), when it is the code's very first
// instruction - no cells to make or free variables to copy before it - on a frame nothing has run in. The generator
// is made with the frame current, as ceval has it (a coroutine's origin is read off the frame chain), the frame copied
// into it - its references moved, the borrowed ones made its own - and the thread's frame popped, never cleared. What
// ceval does around it nets to nothing: it takes the Python-depth count at the frame's start and releases it here.
// Anything else - a prefix to run first, the depth exhausted (ceval raises), no memory (ceval tries again, and
// raises as it would) - is the interpreter's, from the frame's start.
__attribute__((noinline)) PyObject *
make_generator(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (
        _PyCode_CODE(code)[0].op.code == RETURN_GENERATOR &&
        frame->instr_ptr == _PyFrame_GetBytecode(frame) &&
        frame->owner == FRAME_OWNED_BY_THREAD &&
        frame->frame_obj == nullptr &&
        tstate->py_recursion_remaining > 0 &&
        PyStackRef_FunctionCheck(frame->f_funcobj)
    ) {
        frame->previous = tstate->current_frame;
        tstate->current_frame = frame;
        PyGenObject *gen = reinterpret_cast<PyGenObject *>(
            _Py_MakeCoro(reinterpret_cast<PyFunctionObject *>(PyStackRef_AsPyObjectBorrow(frame->f_funcobj))));
        tstate->current_frame = frame->previous;
        if (gen != nullptr) {
            _PyInterpreterFrame *gen_frame = &gen->gi_iframe;
            frame->instr_ptr++;
            _PyFrame_Copy(frame, gen_frame);
            gen->gi_frame_state = FRAME_CREATED;
            gen_frame->owner = FRAME_OWNED_BY_GENERATOR;
            _PyThreadState_UpdateLastProfiledFrame(tstate, frame, tstate->current_frame);
            _PyThreadState_PopFrame(tstate, frame);
            return reinterpret_cast<PyObject *>(gen);
        }
        PyErr_Clear();
    }
    return _PyEval_EvalFrameDefault(tstate, frame, 0);
}


// Whether a native->interpreter handover was triggered by a periodic runtime event (GC scheduled, STW, refcount
// merge, signal) at a loop back-edge or by active sys.monitoring rather than a speculation guard failure.
// Counting those as speculation deopts would falsely detach hot loops and cascade StormReviewer into `observed=True`
// / Tier-1 demotion under sustained GC or multi-threaded load.
__attribute__((noinline)) bool
is_periodic_handover(
    PyThreadState *tstate,
    CodeState *code_state,
    PyCodeObject *code,
    _PyInterpreterFrame *frame
) {
    if (frame == nullptr || code_state == nullptr || frame->frame_obj != nullptr) {
        return false;
    }
    uint64_t *dep_valid = static_cast<uint64_t *>(_Py_atomic_load_ptr_acquire(&code_state->active_dep_valid));
    if (dep_valid != nullptr && _Py_atomic_load_uint64_relaxed(dep_valid) == 0) {
        return false;
    }
    if (
        monitoring_active_tstate(tstate, code) &&
        _Py_atomic_load_int_relaxed(&code_state->run_under_monitoring) == 0
    ) {
        return true;
    }
    if ((_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) == 0) {
        return false;
    }
    _Py_CODEUNIT *base = frame_bytecode(frame, code);
    _Py_CODEUNIT *end = base + Py_SIZE(code);
    _Py_CODEUNIT *ip = frame->instr_ptr;
    while (ip >= base && ip < end) {
        uint8_t op = _Py_atomic_load_uint8_relaxed(&ip->op.code);
        uint8_t base_op = _PyOpcode_Deopt[op];
        if (base_op == EXTENDED_ARG) {
            ip++;
            continue;
        }
        return (
            base_op == JUMP_BACKWARD ||
            base_op == JUMP_BACKWARD_NO_INTERRUPT ||
            op == INSTRUMENTED_JUMP_BACKWARD
        );
    }
    return false;
}


// A frame's native code returned the deopt sentinel (the slow path only: it is about to run ceval - and out of line,
// shared by everything that enters native code).
__attribute__((noinline)) PyObject *
resume_in_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame, CodeState *entry_code_state)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    // the site (docs/53): the frame's instr_ptr is the instruction the interpreter resumes at - the one that deopted
    uint32_t offset = static_cast<uint32_t>(
        (frame->instr_ptr - frame_bytecode(frame, code)) * sizeof(_Py_CODEUNIT));
    if (
        !is_periodic_handover(tstate, entry_code_state, code, frame) &&
        !note_deopt(tstate, nullptr, entry_code_state, code, frame, offset)
    ) {
        tstate->current_frame = frame->previous;
        clear_and_pop_frame(tstate, frame);
        return nullptr;
    }
    // The JIT bailed to the interpreter: it materialized the frame (localsplus, stackpointer, instr_ptr at the
    // resume offset) and returned this sentinel instead of a value. Hand the frame to the default evaluator,
    // which resumes it from instr_ptr and owns its lifecycle from here (teardown on both return and exception),
    // so we must NOT do our own teardown.
    //
    // Unwind current_frame to our caller FIRST, matching the hook's not-compiled delegate path. The default
    // evaluator pushes a C-stack entry frame at entry whose `previous` captures tstate->current_frame, and it
    // restores current_frame FROM that capture when the frame it ran returns or unwinds - so leaving `frame`
    // current here would have ceval restore current_frame to the very frame it just cleared and popped.
    int throwflag = frame_ensure_thread_bytecode(tstate, frame) ? 0 : 1;
    tstate->current_frame = frame->previous;
    return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
}


// === Monitoring checks ===


__attribute__((noinline)) bool
local_monitors_active_locked(PyCodeObject *code)
{
    bool active = false;
    Py_BEGIN_CRITICAL_SECTION(code);
    _PyCoMonitoringData *m = static_cast<_PyCoMonitoringData *>(_Py_atomic_load_ptr_acquire(&code->_co_monitoring));
    if (m != nullptr) {
        for (uint8_t tool : m->local_monitors.tools) {
            if (tool != 0) {
                active = true;
                break;
            }
        }
    }
    Py_END_CRITICAL_SECTION();
    return active;
}


__attribute__((noinline)) bool
global_monitors_clean_slow(PyThreadState *tstate)
{
    static_assert(sizeof(tstate->interp->monitors) == 16, "_Py_GlobalMonitors layout changed");
    uintptr_t eb1 = _Py_atomic_load_uintptr_acquire(&tstate->eval_breaker);
    uint64_t g[2];
    memcpy(g, &tstate->interp->monitors, sizeof g);
    g[0] &= ~_Py_atomic_load_uint64_relaxed(&own_monitors);
    bool clean = (g[0] | g[1]) == 0;
    uintptr_t eb2 = _Py_atomic_load_uintptr_acquire(&tstate->eval_breaker);
    uintptr_t iv1 = eb1 & ~static_cast<uintptr_t>(_PY_EVAL_EVENTS_MASK);
    uintptr_t iv2 = eb2 & ~static_cast<uintptr_t>(_PY_EVAL_EVENTS_MASK);
    RtState *hot = static_cast<RtState *>(_Py_atomic_load_ptr_acquire(&hot_state));
    if (iv1 == iv2 && hot != nullptr && _Py_atomic_load_ptr_relaxed(&hot->interp) == tstate->interp) {
        if (clean) {
            _Py_atomic_store_uintptr_release(&clean_ivers, iv1);
        }
        else {
            _Py_atomic_store_uintptr_release(&monitored_ivers, iv1);
        }
    }
    return clean;
}


bool
code_monitored(PyInterpreterState *interp, PyCodeObject *code)
{
    return monitoring_active(interp, code);
}


int
frame_wants_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (!monitoring_active_tstate(tstate, code)) {
        return 0;
    }
    CodeState *code_state = find_code_state(nullptr, code);
    return code_state == nullptr || !_Py_atomic_load_int_relaxed(&code_state->run_under_monitoring);
}


// === Eval-frame hook (locked slow path + lock-free fast path) ===


// Size-scaled initial enqueue threshold: normal functions (<= 2 KB bytecode) use `state->effective_threshold`
// verbatim, while multi-kilobyte cold/import-time functions must prove proportionally hotter before spending
// compile worker time (disabled under `threshold <= 1` or `sync_mode` for deterministic tests).
static inline uint64_t
effective_threshold_for(RtState *state, PyCodeObject *code)
{
    uint64_t eff = _Py_atomic_load_uint64_relaxed(&state->effective_threshold);
    if (eff <= 1 || _Py_atomic_load_int_relaxed(&sync_mode) != 0) {
        return eff;
    }
    uint64_t bc_bytes = static_cast<uint64_t>(Py_SIZE(code)) * sizeof(_Py_CODEUNIT);
    if (bc_bytes <= 2048) {
        return eff;
    }
    uint64_t mult = 8;
    if (bc_bytes > 8192) {
        mult = 64;
    }
    else if (bc_bytes > 4096) {
        mult = 32;
    }
    return eff <= (UINT64_MAX / mult) ? (eff * mult) : UINT64_MAX;
}


// The original, fully locked path: first sight of a code object (its state is created), a state from a previous install
// session (reset), or another interpreter's frames.
static PyObject *
eval_frame_locked(PyThreadState *tstate, _PyInterpreterFrame *frame, int throwflag)
{
    JitEntry entry = nullptr;
    CodeState *entry_code_state = nullptr;
    bool enqueue_tier_up = false;
    bool enqueue_first = false;
    RtState *state = nullptr;
    PyCodeObject *code = nullptr;

    code = _PyFrame_GetCode(frame);
    bool monitored = (throwflag == 0) && monitoring_active_tstate(tstate, code);

    bool oom_fallback = false;
    {
        RuntimeLockGuard guard;

        state = find_active_state(tstate->interp);
        if (state != nullptr) {
            // No memory for this code object's state is the JIT's want, not the program's: the interpreter needs none to
            // run the frame, so it does (docs/68). (A frame resumed by gen.throw() arrives with its exception set; that
            // one is kept.)
            PyObject *resumed_with = throwflag ? PyErr_GetRaisedException() : nullptr;
            CodeState *code_state = get_or_create_code_state(state, code);
            if (code_state == nullptr) {
                PyErr_Clear();
            }
            if (resumed_with != nullptr) {
                PyErr_SetRaisedException(resumed_with);
            }
            if (code_state == nullptr) {
                oom_fallback = true;
            }
            else {
                entry_code_state = code_state;

                // throwflag means a resume-with-exception (generators/coroutines), which the baseline never compiles;
                // delegate to the interpreter so we never enter native code with a pending throw.
                int status = cs_status(code_state);
                if (
                    status == CODE_READY &&
                    throwflag == 0 &&
                    (_Py_atomic_load_int_relaxed(&code_state->run_under_monitoring) || !monitored)
                ) {
                    entry = reinterpret_cast<JitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
                    if (entry != nullptr) {
                        if (__builtin_expect(_Py_atomic_load_uint8_relaxed(&code_state->cold_probe_state) == 1, 0)) {
                            reclaim_touch_code_state(code_state);
                        }
                        // Tier-up: a feedback-compiled function that has now run hot is re-queued for a specialized
                        // recompile. We keep running the (correct) baseline native code meanwhile.
                        uint64_t at = _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at);
                        if ((at != 0 && !tls_self_no_enqueue) || _Py_atomic_load_int_relaxed(&state->call_stats)) {
                            uint64_t calls = cs_bump(&code_state->native_calls);
                            if (
                                at != 0 &&
                                !tls_self_no_enqueue &&
                                calls >= at &&
                                !budget_compile_paused() &&
                                _Py_atomic_compare_exchange_uint64(&code_state->tier_up_at, &at, 0)
                            ) {
                                cs_refresh_fast(code_state);
                                enqueue_tier_up = true;
                            }
                        }
                    }
                    else if (_Py_atomic_load_ptr_relaxed(&code_state->saved_entry) != nullptr) {
                        cs_bump(&code_state->detached_calls);
                    }
                }
                else if (status == CODE_COUNTING) {
                    if (__builtin_expect(tls_self, 0)) {
                        if (!tls_self_no_enqueue && cs_is_self_eligible_locked(state, code_state, code)) {
                            uint64_t n = cs_bump(&code_state->counter);
                            if (
                                n >= _Py_atomic_load_uint64_relaxed(&state->self_threshold) &&
                                !budget_compile_paused() &&
                                cs_claim_status(code_state, CODE_COUNTING, CODE_QUEUED)
                            ) {
                                enqueue_first = true;
                            }
                        }
                    }
                    else {
                        uint64_t n = cs_bump(&code_state->counter);
                        if (
                            n >= effective_threshold_for(state, code) &&
                            !budget_compile_paused() &&
                            cs_claim_status(code_state, CODE_COUNTING, CODE_QUEUED)
                        ) {
                            enqueue_first = true;
                        }
                    }
                }
                else if (status == CODE_QUEUED) {
                    if (!tls_self || (!tls_self_no_enqueue && cs_is_self_eligible_locked(state, code_state, code))) {
                        cs_bump(&code_state->counter);  // its place in the queue (docs/54)
                    }
                }
            }
        }
    }

    if (oom_fallback) {
        return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
    }

    // The requests go in once the lock is dropped, as the lock-free path's do: each takes where it came from with it
    // (docs/63). (The transition was claimed above, so no one else queues this code meanwhile.)
    if (enqueue_tier_up) {
        bool is_self = tls_self || (_Py_atomic_load_uint8_relaxed(&entry_code_state->self_code) == 1);
        if (!enqueue_claimed(
            state, entry_code_state, code, -1, true, frame, true, false, nullptr, false, is_self)) {
            _PyEval_FrameClearAndPop(tstate, frame);
            return nullptr;
        }
        entry = reinterpret_cast<JitEntry>(_Py_atomic_load_ptr_acquire(&entry_code_state->entry));
    }
    if (enqueue_first) {
        bool is_self = tls_self;
        if (!enqueue_claimed(
            state, entry_code_state, code, CODE_COUNTING, false, frame, false, false, nullptr, false, is_self)) {
            _PyEval_FrameClearAndPop(tstate, frame);
            return nullptr;
        }
    }
    if (state != nullptr && __builtin_expect(_Py_atomic_load_int_relaxed(&state->sync_pending) != 0, 0)) {
        if (!drain_sync_pending(state)) {
            _PyEval_FrameClearAndPop(tstate, frame);
            return nullptr;
        }
        if (entry != nullptr && entry_code_state != nullptr) {
            entry = reinterpret_cast<JitEntry>(_Py_atomic_load_ptr_acquire(&entry_code_state->entry));
        }
    }

    if (entry != nullptr) {
        return run_native(tstate, frame, entry, entry_code_state);
    }
    return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
}


// The eval-frame hook. Its common case - a known code object of the current session - takes no lock (docs/38): the
// hook runs on every Python frame entry of every thread, so a global mutex here serialized the whole free-threaded
// program (4 threads ran 11x slower than 1). Only enqueueing a compile request (once per code, once per tier-up) and
// the rare cases eval_frame_locked handles take the runtime lock.
PyObject *
eval_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, int throwflag)
{
    if (tls_disabled) {
        return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
    }

    PyCodeObject *code = _PyFrame_GetCode(frame);
    bool monitored = false;
    if (__builtin_expect(throwflag == 0, 1)) {
        monitored = monitoring_active_tstate(tstate, code);
        if (__builtin_expect(monitored, 0)) {
            if (
                __builtin_expect(
                    _Py_atomic_load_int_relaxed(&any_monitoring_mark) == 0 &&
                    _Py_atomic_load_int_relaxed(&sync_mode) == 0 &&
                    !tls_self,
                    1
                )
            ) {
                RtState *hot = static_cast<RtState *>(_Py_atomic_load_ptr_acquire(&hot_state));
                if (
                    __builtin_expect(
                        hot == nullptr || _Py_atomic_load_int_relaxed(&hot->monitoring_override) == 0,
                        1
                    )
                ) {
                    return _PyEval_EvalFrameDefault(tstate, frame, 0);
                }
            }
        }
    }

    RtState *state = nullptr;
    CodeState *code_state = hot_code_state(tstate, code, &state);
    if (code_state == nullptr) {
        return eval_frame_locked(tstate, frame, throwflag);
    }

    if (__builtin_expect(throwflag == 0 && !monitored, 1)) {
        JitEntry fast = reinterpret_cast<JitEntry>(_Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry));
        if (
            __builtin_expect(fast != nullptr &&
            !_Py_atomic_load_int_relaxed(&state->call_stats) &&
            _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at) == 0, 1)
        ) {
            return run_native(tstate, frame, fast, code_state);
        }
    }

    if (__builtin_expect(_Py_atomic_load_int_relaxed(&state->sync_pending) != 0, 0)) {
        if (!drain_sync_pending(state)) {
            _PyEval_FrameClearAndPop(tstate, frame);
            return nullptr;
        }
    }

    int status = cs_status(code_state);
    if (status == CODE_READY) {
        if (throwflag == 0 && (_Py_atomic_load_int_relaxed(&code_state->run_under_monitoring) || !monitored)) {
            JitEntry entry = reinterpret_cast<JitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
            if (entry != nullptr) {
                return enter_ready(tstate, frame, state, code, code_state, entry);
            }
            if (_Py_atomic_load_ptr_relaxed(&code_state->saved_entry) != nullptr) {
                cs_bump(&code_state->detached_calls);
            }
        }
    }
    else if (status == CODE_COUNTING) {
        if (__builtin_expect(tls_self, 0)) {
            if (!tls_self_no_enqueue && cs_is_self_eligible(state, code_state, code)) {
                uint64_t n = cs_bump(&code_state->counter);
                if (
                    n >= _Py_atomic_load_uint64_relaxed(&state->self_threshold) &&
                    !budget_compile_paused() &&
                    cs_claim_status(code_state, CODE_COUNTING, CODE_QUEUED)
                ) {
                    if (!enqueue_claimed(
                        state, code_state, code, CODE_COUNTING, false, frame,
                        false, false, nullptr, false, true)) {
                        _PyEval_FrameClearAndPop(tstate, frame);
                        return nullptr;
                    }
                }
            }
        }
        else {
            uint64_t n = cs_bump(&code_state->counter);
            if (
                n >= effective_threshold_for(state, code) &&
                !budget_compile_paused() &&
                cs_claim_status(code_state, CODE_COUNTING, CODE_QUEUED)
            ) {
                if (!enqueue_claimed(state, code_state, code, CODE_COUNTING, false, frame)) {
                    _PyEval_FrameClearAndPop(tstate, frame);
                    return nullptr;
                }
            }
        }
    }
    else if (status == CODE_QUEUED) {
        if (!tls_self || (!tls_self_no_enqueue && cs_is_self_eligible(state, code_state, code))) {
            cs_bump(&code_state->counter);  // its place in the queue (docs/54)
        }
    }

    return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
}


// === Hookless vectorcall mode (docs/74) ===


// The entry a function is given in place of _PyFunction_Vectorcall where no eval-frame hook is installed (docs/74):
// the frame pushed as _PyEval_Vector pushes it, and evaluated by what the hook would have evaluated it with. With
// no session installed - or another's - that is the interpreter, and the function is called as it always was.
PyObject *
vectorcall_entry(PyObject *func, PyObject *const *args, size_t nargsf, PyObject *kwnames)
{
    PyFunctionObject *f = reinterpret_cast<PyFunctionObject *>(func);
    PyThreadState *tstate = _PyThreadState_GET();
    if (__builtin_expect(tls_disabled, 0)) {
        return default_function_vectorcall(func, args, nargsf, kwnames);
    }
    if (
        __builtin_expect(
            _Py_atomic_load_ptr_acquire(&hot_state) == nullptr &&
            _Py_atomic_load_ptr_acquire(&active_states) == nullptr,
            0
        )
    ) {
        return default_function_vectorcall(func, args, nargsf, kwnames);
    }
    if (__builtin_expect(!global_monitors_clean(tstate), 0)) {
        if (__builtin_expect(_Py_atomic_load_int_relaxed(&any_monitoring_mark) == 0, 1)) {
            return default_function_vectorcall(func, args, nargsf, kwnames);
        }
        RtState *state = nullptr;
        CodeState *cs = hot_code_state(
            tstate, reinterpret_cast<PyCodeObject *>(f->func_code), &state);
        if (cs == nullptr || !_Py_atomic_load_int_relaxed(&cs->run_under_monitoring)) {
            return default_function_vectorcall(func, args, nargsf, kwnames);
        }
    }
    size_t nargs = static_cast<size_t>(PyVectorcall_NARGS(nargsf));
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(f->func_code);
    if (
        __builtin_expect(
            kwnames == nullptr &&
            nargs <= 7 &&
            tstate->current_frame != nullptr &&
            code->co_kwonlyargcount == 0 &&
            static_cast<size_t>(code->co_argcount) == nargs &&
            (code->co_flags & (
                CO_OPTIMIZED | CO_VARARGS | CO_VARKEYWORDS |
                CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR
            )) == CO_OPTIMIZED &&
            _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) ==
                _Py_atomic_load_uintptr_relaxed(&clean_ivers),
            1
        )
    ) {
        RtState *vstate = nullptr;
        CodeState *vcs = hot_code_state(tstate, code, &vstate);
        _PyCoMonitoringData *cm = static_cast<_PyCoMonitoringData *>(
            _Py_atomic_load_ptr_acquire(&code->_co_monitoring));
        if (
            vcs != nullptr &&
            vstate != nullptr &&
            !_Py_atomic_load_int_relaxed(&vstate->call_stats) &&
            _Py_atomic_load_int_relaxed(&vstate->sync_pending) == 0 &&
            (cm == nullptr || !local_monitors_active_tstate(tstate, code, cm))
        ) {
            if (__builtin_expect(_Py_atomic_load_uint8_relaxed(&vcs->cold_probe_state) == 1, 0)) {
                reclaim_touch_code_state(vcs);
            }
            PyObject *fl_res = nullptr;
            if (invoke_frameless_raw(
                tstate, tstate->current_frame, func, vcs, args, static_cast<int>(nargs), &fl_res
            )) {
                return fl_res;
            }
        }
    }
    PyObject *locals = (code->co_flags & CO_OPTIMIZED) ? nullptr : f->func_globals;
    size_t total_args = nargs + (kwnames != nullptr ? static_cast<size_t>(PyTuple_GET_SIZE(kwnames)) : 0);
    _PyStackRef stack_array[8];
    _PyStackRef *arguments = stack_array;
    if (total_args > 8) {
        arguments = static_cast<_PyStackRef *>(PyMem_Malloc(sizeof(_PyStackRef) * total_args));
        if (arguments == nullptr) {
            return PyErr_NoMemory();
        }
    }
    // (_PyEvalFramePushAndInit consumes the references to the function, the locals and every argument)
    Py_XINCREF(locals);
    for (size_t i = 0; i < total_args; i++) {
        arguments[i] = PyStackRef_FromPyObjectNew(args[i]);
    }
    _PyInterpreterFrame *frame = _PyEvalFramePushAndInit(
        tstate, PyStackRef_FromPyObjectNew(func), locals, arguments, nargs, kwnames, nullptr);
    if (total_args > 8) {
        PyMem_Free(arguments);
    }
    if (frame == nullptr) {
        return nullptr;
    }
    return eval_frame(tstate, frame, 0);
}


using SelfSwapVec = std::vector<PyObject *>;


void *
alloc_self_swap_pending()
{
    auto *vec = new (std::nothrow) SelfSwapVec();
    if (vec == nullptr) {
        PyErr_NoMemory();
        return nullptr;
    }
    return vec;
}


void
free_self_swap_pending(void *vec)
{
    auto *items = static_cast<SelfSwapVec *>(vec);
    if (items == nullptr) {
        return;
    }
    for (PyObject *fn : *items) {
        Py_XDECREF(fn);
    }
    delete items;
}


int
traverse_self_swap_pending(void *vec, visitproc visit, void *arg)
{
    auto *items = static_cast<SelfSwapVec *>(vec);
    if (items == nullptr) {
        return 0;
    }
    for (PyObject *fn : *items) {
        Py_VISIT(fn);
    }
    return 0;
}


static bool
hookless_queue_self_func(RtState *state, CodeState *code_state, PyObject *func)
{
    if (func == nullptr || _Py_atomic_load_uint32_relaxed(&code_state->hookless_queued) >= 64) {
        return false;
    }
    uint8_t expected = 0;
    if (!_Py_atomic_compare_exchange_uint8(&code_state->hookless_self_queued, &expected, 1)) {
        return false;
    }
    bool added = false;
    {
        PyMutexGuard guard(&state->swap_mutex);
        auto *items = static_cast<SelfSwapVec *>(state->self_swap_pending);
        if (items != nullptr) {
            try {
                items->push_back(func);
                Py_INCREF(func);
                added = true;
            }
            catch (...) {
                // Best-effort under OOM; reset the dedup flag below so a later call can retry.
                added = false;
            }
        }
    }
    if (added) {
        _Py_atomic_add_uint32(&code_state->hookless_queued, 1);
    }
    else {
        _Py_atomic_store_uint8_release(&code_state->hookless_self_queued, 0);
    }
    return added;
}


bool
hookless_queue_func_wref(RtState *state, CodeState *code_state, PyObject *wref)
{
    if (wref == nullptr || _Py_atomic_load_uint32_relaxed(&code_state->hookless_queued) >= 64) {
        return false;
    }
    bool added = false;
    {
        PyMutexGuard guard(&state->swap_mutex);
        if (state->swap_pending != nullptr) {
            Py_ssize_t before = PySet_GET_SIZE(state->swap_pending);
            if (PySet_Add(state->swap_pending, wref) < 0) {
                PyErr_Clear();
            }
            else {
                added = PySet_GET_SIZE(state->swap_pending) > before;
            }
        }
    }
    if (added) {
        _Py_atomic_add_uint32(&code_state->hookless_queued, 1);
    }
    return added;
}


static PyObject *
hookless_eligible_func(PyCodeObject *code, _PyInterpreterFrame *frame) noexcept
{
    // Generators/coroutines/async generators are resumed by gen_send_ex2 (or compiled FOR_ITER/SEND stubs),
    // never through function->vectorcall, and module/class bodies have no function object at all.
    if ((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0) {
        return nullptr;
    }
    PyObject *func = PyStackRef_AsPyObjectBorrow(frame->f_funcobj);
    if (func == nullptr || !PyFunction_Check(func)) {
        return nullptr;
    }
    return func;
}


// sys.monitoring's PY_START callback where no hook is installed (docs/74): the interpreter has started a frame. Its
// code is counted toward a compile, as the hook counts it. Where the code is compiled already, the function is one
// the interpreter still runs itself: it is put down to be given the entry with the next batch. A code object nothing
// will come of answers DISABLE, and the interpreter stops asking about it.
static PyObject *
py_hookless_start(PyObject *Py_UNUSED(module), PyObject *const *args, Py_ssize_t nargs)
{
    PyThreadState *tstate = _PyThreadState_GET();
    _PyInterpreterFrame *frame = tstate->current_frame;
    if (
        nargs < 1 ||
        frame == nullptr ||
        tls_disabled ||
        !PyCode_Check(args[0]) ||
        reinterpret_cast<PyObject *>(_PyFrame_GetCode(frame)) != args[0]
    ) {
        Py_RETURN_NONE;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(args[0]);
    RtState *state = nullptr;
    CodeState *code_state = hot_code_state(tstate, code, &state);
    if (code_state == nullptr) {
        // first sight of the code object, or a state from an earlier session: the locked path, as the hook's
        RuntimeLockGuard guard;
        state = find_active_state(tstate->interp);
        if (state != nullptr) {
            code_state = get_or_create_code_state(state, code);
            if (code_state == nullptr) {
                PyErr_Clear();
            }
        }
        if (code_state == nullptr) {
            Py_RETURN_NONE;
        }
    }
    if (!_Py_atomic_load_int_relaxed(&state->hookless)) {
        Py_RETURN_NONE;
    }

    int status = cs_status(code_state);
    if (status == CODE_COUNTING) {
        if (__builtin_expect(tls_self, 0)) {
            if (!tls_self_no_enqueue && cs_is_self_eligible(state, code_state, code)) {
                uint64_t n = cs_bump(&code_state->counter);
                if (
                    n >= _Py_atomic_load_uint64_relaxed(&state->self_threshold) &&
                    !budget_compile_paused() &&
                    cs_claim_status(code_state, CODE_COUNTING, CODE_QUEUED)
                ) {
                    // Skip allocating a GC-tracked PyWeakref_NewRef on `paal-scratch`; the first call after
                    // attach_code will queue `func` via the raw-pointer `self_swap_pending` vector.
                    if (!enqueue_claimed(
                        state, code_state, code, CODE_COUNTING, false, frame,
                        false, false, nullptr, false, true)) {
                        return nullptr;
                    }
                    status = cs_status(code_state);
                }
            }
            else {
                // Ineligible or enqueue-suppressed code seen on `paal-scratch`: leave COUNTING untouched and never
                // return `monitoring_disable` (user threads still need PY_START on stdlib functions).
                Py_RETURN_NONE;
            }
        }
        else {
            uint64_t n = cs_bump(&code_state->counter);
            if (
                n >= effective_threshold_for(state, code) &&
                !budget_compile_paused() &&
                cs_claim_status(code_state, CODE_COUNTING, CODE_QUEUED)
            ) {
                // Capture a weakref to the triggering PyFunctionObject now so `attach_code` can immediately enqueue it
                // for `swap_vectorcalls` when Tier-1 lands, avoiding an extra `ceval` round-trip and delayed entry.
                PyObject *func = hookless_eligible_func(code, frame);
                if (
                    func != nullptr &&
                    reinterpret_cast<PyFunctionObject *>(func)->vectorcall == default_function_vectorcall &&
                    _Py_atomic_load_uint32_relaxed(&code_state->hookless_queued) < 64
                ) {
                    PyRef wref = PyRef::steal(PyWeakref_NewRef(func, nullptr));
                    if (!wref) {
                        PyErr_Clear();
                    }
                    else {
                        RuntimeLockGuard guard;
                        Py_XSETREF(code_state->hookless_func_wref, wref.release());
                    }
                }
                if (!enqueue_claimed(state, code_state, code, CODE_COUNTING, false, frame)) {
                    return nullptr;
                }
                status = cs_status(code_state);
            }
        }
    }
    else if (status == CODE_QUEUED) {
        if (!tls_self || (!tls_self_no_enqueue && cs_is_self_eligible(state, code_state, code))) {
            cs_bump(&code_state->counter);
        }
    }

    if (status == CODE_READY) {
        if (__builtin_expect(_Py_atomic_load_uint8_relaxed(&code_state->cold_probe_state) == 1, 0)) {
            reclaim_touch_code_state(code_state);
        }
        PyObject *func = hookless_eligible_func(code, frame);
        if (func == nullptr) {
            if (!tls_self && state->monitoring_disable != nullptr) {
                return Py_NewRef(state->monitoring_disable);
            }
            Py_RETURN_NONE;
        }
        if (reinterpret_cast<PyFunctionObject *>(func)->vectorcall == default_function_vectorcall) {
            // Ephemeral closure factories allocate a fresh PyFunctionObject per call; stop queueing weakrefs and
            // triggering stop-the-world swaps once a single code object has already queued 64 distinct functions.
            if (_Py_atomic_load_uint32_relaxed(&code_state->hookless_queued) >= 64) {
                if (!tls_self && state->monitoring_disable != nullptr) {
                    return Py_NewRef(state->monitoring_disable);
                }
                Py_RETURN_NONE;
            }
            bool queued = false;
            if (__builtin_expect(tls_self, 0)) {
                queued = hookless_queue_self_func(state, code_state, func);
            }
            else {
                // (put down weakly: a function waiting for the entry is not kept alive by the wait - nor are the
                // objects its closure holds, which the program may expect gone as soon as it drops them)
                PyRef ref = PyRef::steal(PyWeakref_NewRef(func, nullptr));
                if (!ref) {
                    PyErr_Clear();
                }
                else {
                    queued = hookless_queue_func_wref(state, code_state, ref.get());
                }
            }
            if (queued && __builtin_expect(_Py_atomic_load_int_relaxed(&sync_mode) != 0, 0)) {
                if (sync_eval_event_pending()) {
                    _Py_atomic_store_int_release(&state->sync_pending, 1);
                }
                else {
                    PyObject *sync_cb = nullptr;
                    {
                        RuntimeLockGuard guard;
                        if (state->installed && state->sync_callback != nullptr) {
                            sync_cb = Py_NewRef(state->sync_callback);
                        }
                    }
                    if (sync_cb != nullptr && !invoke_sync_callback(sync_cb)) {
                        return nullptr;
                    }
                }
            }
        }
    }
    else if (status != CODE_COUNTING && status != CODE_QUEUED && !tls_self && state->monitoring_disable != nullptr) {
        return Py_NewRef(state->monitoring_disable);
    }
    Py_RETURN_NONE;
}
RT_METHOD(
    hookless_start,
    py_hookless_start,
    METH_FASTCALL,
    PyDoc_STR("sys.monitoring's PY_START callback for a session installed with no eval-frame hook.")
);


// The functions put down by hookless_start, given the entry - all of them inside one stop-the-world, each as
// PyFunction_SetVectorcall would be given it (funcobject.c): its version cleared, so that no specialized call site
// goes on pushing its frame in line, then the entry stored. Returns how many were. (PyFunction_SetVectorcall itself
// stops the world for each function; the store is no benign race - gh-154821.)
static PyObject *
py_swap_vectorcalls(PyObject *module, PyObject *Py_UNUSED(args))
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyRef fresh = PyRef::steal(PySet_New(nullptr));
    if (!fresh) {
        return nullptr;
    }
    void *fresh_self = alloc_self_swap_pending();
    if (fresh_self == nullptr) {
        return nullptr;
    }
    PyRef taken;
    SelfSwapVec *taken_self = nullptr;
    {
        PyMutexGuard guard(&state->swap_mutex);
        taken = PyRef::steal(state->swap_pending);
        state->swap_pending = taken ? fresh.release() : nullptr;
        taken_self = static_cast<SelfSwapVec *>(state->self_swap_pending);
        if (taken_self != nullptr) {
            state->self_swap_pending = fresh_self;
            fresh_self = nullptr;
        }
    }
    free_self_swap_pending(fresh_self);
    if (!taken && (taken_self == nullptr || taken_self->empty())) {
        free_self_swap_pending(taken_self);
        return PyLong_FromLong(0);
    }

    auto reset_self_flags = [state, taken_self]() {
        if (taken_self == nullptr || taken_self->empty()) {
            return;
        }
        RuntimeLockGuard guard;
        for (PyObject *fn_obj : *taken_self) {
            if (fn_obj != nullptr && PyFunction_Check(fn_obj)) {
                PyObject *co = reinterpret_cast<PyFunctionObject *>(fn_obj)->func_code;
                if (co != nullptr && PyCode_Check(co)) {
                    CodeState *cs = find_code_state(state, reinterpret_cast<PyCodeObject *>(co));
                    if (cs != nullptr) {
                        _Py_atomic_store_uint8_release(&cs->hookless_self_queued, 0);
                    }
                }
            }
        }
    };

    // the functions still alive, held for the length of the batch
    PyRef funcs = PyRef::steal(PyList_New(0));
    if (!funcs) {
        reset_self_flags();
        free_self_swap_pending(taken_self);
        return nullptr;
    }
    if (taken) {
        PyRef refs = PyRef::steal(PySequence_List(taken.get()));
        taken.reset();
        if (!refs) {
            reset_self_flags();
            free_self_swap_pending(taken_self);
            return nullptr;
        }
        for (Py_ssize_t i = 0; i < PyList_GET_SIZE(refs.get()); i++) {
            PyObject *func = nullptr;
            if (PyWeakref_GetRef(PyList_GET_ITEM(refs.get(), i), &func) == 1) {
                if (PyFunction_Check(func) && PyList_Append(funcs.get(), func) < 0) {
                    PyErr_Clear();
                }
                Py_DECREF(func);
            }
            else {
                PyErr_Clear();
            }
        }
    }
    if (taken_self != nullptr) {
        for (PyObject *func : *taken_self) {
            if (func != nullptr && PyFunction_Check(func) && PyList_Append(funcs.get(), func) < 0) {
                PyErr_Clear();
            }
        }
    }

    long swapped = 0;
    Py_ssize_t n = PyList_GET_SIZE(funcs.get());
    if (n > 0) {
        PyInterpreterState *interp = PyInterpreterState_Get();
        _PyEval_StopTheWorld(interp);
        for (Py_ssize_t i = 0; i < n; i++) {
            PyFunctionObject *f = reinterpret_cast<PyFunctionObject *>(PyList_GET_ITEM(funcs.get(), i));
            if (f->vectorcall != default_function_vectorcall) {
                continue;  // (given one meanwhile - by a program's own PyFunction_SetVectorcall: left as it is)
            }
            if (f->func_version >= FUNC_VERSION_FIRST_VALID) {
                f->func_version = FUNC_VERSION_CLEARED;
            }
            f->vectorcall = vectorcall_entry;
            swapped++;
        }
        _PyEval_StartTheWorld(interp);
    }
    reset_self_flags();
    free_self_swap_pending(taken_self);
    return PyLong_FromLong(swapped);
}
RT_METHOD(
    swap_vectorcalls,
    py_swap_vectorcalls,
    METH_NOARGS,
    PyDoc_STR("Give every function put down by hookless_start the vectorcall entry, in one stop-the-world.")
);


static PyObject *
py_pending_swaps(PyObject *module, PyObject *args, PyObject *kwargs)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    static char *kwlist[] = {
        const_cast<char *>("user_only"),
        nullptr,
    };
    int user_only = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|$p:pending_swaps", kwlist, &user_only)) {
        return nullptr;
    }
    PyMutexGuard guard(&state->swap_mutex);
    Py_ssize_t n = state->swap_pending != nullptr ? PySet_GET_SIZE(state->swap_pending) : 0;
    if (!user_only) {
        auto *self_vec = static_cast<SelfSwapVec *>(state->self_swap_pending);
        if (self_vec != nullptr) {
            n += static_cast<Py_ssize_t>(self_vec->size());
        }
    }
    return PyLong_FromSsize_t(n);
}
RT_METHOD(
    pending_swaps,
    py_pending_swaps,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("How many functions are waiting for swap_vectorcalls (optionally user_only=True).")
);


// === Direct pushed-frame evaluation (docs/45, docs/54) ===


// A frame a jitted caller just pushed for a direct call (docs/45): the hook's fast path above, entered without the
// hook's indirection (_PyEval_EvalFrame's load of interp->eval_frame and the call through it). Any frame that path
// would not run native - not READY, monitored, the JIT off on this thread, another session - goes through
// _PyEval_EvalFrame, which takes the hook as usual.
PyObject *
eval_pushed_frame(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    if (!tls_disabled) {
        PyCodeObject *code = _PyFrame_GetCode(frame);
        RtState *state = nullptr;
        CodeState *code_state = hot_code_state(tstate, code, &state);
        if (
            code_state != nullptr &&
            cs_status(code_state) == CODE_READY &&
            (
                _Py_atomic_load_int_relaxed(&code_state->run_under_monitoring) ||
                !monitoring_active_tstate(tstate, code)
            )
        ) {
            JitEntry entry = reinterpret_cast<JitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
            if (entry != nullptr) {
                return enter_ready(tstate, frame, state, code, code_state, entry);
            }
        }
    }
    return _PyEval_EvalFrame(tstate, frame, 0);
}


PyObject *
eval_pushed_frame_known(PyThreadState *tstate, _PyInterpreterFrame *frame, CodeState *code_state)
{
    if (!tls_disabled) {
        RtState *state = static_cast<RtState *>(_Py_atomic_load_ptr_acquire(&hot_state));
        if (state != nullptr && _Py_atomic_load_ptr_relaxed(&state->interp) == tstate->interp &&
                _Py_atomic_load_uint64_relaxed(&code_state->generation) ==
                    _Py_atomic_load_uint64_relaxed(&state->generation) &&
                cs_status(code_state) == CODE_READY) {
            PyCodeObject *code = code_state->code;
            if (_Py_atomic_load_int_relaxed(&code_state->run_under_monitoring) ||
                    !monitoring_active_tstate(tstate, code)) {
                JitEntry entry = reinterpret_cast<JitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
                if (entry != nullptr) {
                    return enter_ready(tstate, frame, state, code, code_state, entry);
                }
            }
        }
    }
    return _PyEval_EvalFrame(tstate, frame, 0);
}


}  // namespace rt
