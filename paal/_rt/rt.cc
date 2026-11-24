#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <sys/mman.h>
#include <unistd.h>

#include "codememory.hh"
#include "helpers.hh"
#include "python.hh"
#include "rt.hh"

#include "cpython/longintrepr.h"    // PyLongObject layout + _PyLong_SIGN_MASK/_NON_SIZE_BITS (int unbox fast path)
#include "internal/pycore_ceval.h"  // _PyEval_FrameClearAndPop
#include "internal/pycore_gc.h"     // _PyGC_BITS_DEFERRED (get_object_layout)
#include "internal/pycore_long.h"   // _PyLong_SMALL_INTS, _PY_NSMALLNEGINTS (get_object_layout)
#include "internal/pycore_stackref.h"  // Py_TAG_BITS, PyStackRef_NULL (get_object_layout)
#include "internal/pycore_dict.h"      // PyDictValues, DK_UNICODE_ENTRIES (plan_instance_attr)
#include "internal/pycore_typeobject.h"  // _PyType_LookupRef (plan_instance_attr)
#include "internal/pycore_pyatomic_ft_wrappers.h"  // FT_ATOMIC_LOAD_UINT_RELAXED
#include "internal/pycore_instruments.h"            // _PyCoMonitoringData, _PY_MONITORING_LOCAL_EVENTS
#include "internal/pycore_frame.h"                  // PyFrameObject::f_frame (get_frame_stack)
#include "internal/pycore_range.h"                  // _PyRangeIterObject (get_object_layout)
#include "internal/pycore_tuple.h"                  // _PyTupleIterObject (get_object_layout)
#include "internal/pycore_list.h"                   // _PyListIterObject (get_object_layout)
#include "internal/pycore_function.h"               // FUNC_VERSION_CLEARED (swap_vectorcalls)
#include "internal/pycore_pystate.h"                // _PyEval_StopTheWorld (swap_vectorcalls)

static void paal_cs_note_deopt_site(PaalCodeState *code_state, uint32_t off);  // (defined with the frame entry)


// The generated code's entry: (tstate, frame, code state, thread id, bytecode base). The last two are values the
// generated code cannot compute itself without what QBE lacks - the thread pointer (_Py_ThreadId(): the biased-
// refcount owner id the inlined incref/decref compare ob_tid against) and an acquire load (_PyFrame_GetBytecode reads
// the code's thread-local-bytecode array, which another thread may republish; frame->instr_ptr is set relative to it).
// Both are constant for the whole invocation, so the hook computes them once and passes them in registers.
typedef PyObject *(*PaalJitEntry)(PyThreadState *, _PyInterpreterFrame *, void *, uintptr_t, _Py_CODEUNIT *);


// A distinguished non-PyObject result the generated code returns to signal "I bailed to the interpreter": the frame is
// materialized at frame->instr_ptr and the eval-frame hook hands it to the default evaluator. Its unique address (a
// static, never a real object) is baked into the generated code; get_deopt_sentinel exposes it to the compiler.
static PyObject paal_deopt_sentinel_storage;
#define PAAL_DEOPT_SENTINEL (&paal_deopt_sentinel_storage)


static PyThread_type_lock paal_rt_lock = nullptr;
static PaalRtState *paal_rt_active_states = nullptr;

// A per-code-object slot (co_extra) holds this code's PaalCodeState - the PEP 523 companion mechanism for hanging JIT
// data off a code object with no co_consts pollution and no side registry. The index is registered once per process;
// the freefunc below reaps the state when the code object is collected. `generation` distinguishes install sessions.
static Py_ssize_t paal_rt_extra_index = -1;
static uint64_t paal_rt_generation_counter = 0;


static void
paal_rt_lock_runtime()
{
    PyThread_acquire_lock(paal_rt_lock, WAIT_LOCK);
}


static void
paal_rt_unlock_runtime()
{
    PyThread_release_lock(paal_rt_lock);
}


static PaalRtState *
paal_rt_find_active_state(PyInterpreterState *interp)
{
    PaalRtState *state = paal_rt_active_states;
    while (state != nullptr) {
        if (state->installed && state->interp == interp) {
            return state;
        }
        state = state->next_active;
    }

    return nullptr;
}


// The freefunc registered with the co_extra index: reap a code's PaalCodeState when the code object is collected. Runs
// on whatever thread drops the code's last reference; the code is being torn down, so nothing else references its state
// concurrently and no runtime lock is needed. `code` is borrowed (do not decref); we own code_mem/metadata/reason.
static void
paal_rt_free_code_state(void *ptr)
{
    PaalCodeState *code_state = static_cast<PaalCodeState *>(ptr);
    if (code_state == nullptr) {
        return;
    }
    Py_XDECREF(code_state->failure_reason);
    Py_XDECREF(code_state->code_mem);
    Py_XDECREF(code_state->retired_code_mem);
    Py_XDECREF(code_state->metadata);
    Py_XDECREF(code_state->retired_metadata);
    PyMem_RawFree(code_state);
}


// Reserve our per-code co_extra slot, once per process (indices are not reclaimable). Called wherever a code state can
// be created - not only by install(): the queue / disable / attach entry points work before any install too, and with
// no index they handed CPython -1 (a SystemError) - which a test order that always installed first had hidden.
static int
paal_rt_ensure_extra_index()
{
    if (paal_rt_extra_index < 0) {
        paal_rt_extra_index = PyUnstable_Eval_RequestCodeExtraIndex(paal_rt_free_code_state);
        if (paal_rt_extra_index < 0) {
            PyErr_SetString(PyExc_RuntimeError, "could not reserve a code-extra index");
            return -1;
        }
    }
    return 0;
}


// _PyCodeObjectExtra (Objects/codeobject.c, private there): co_extra's holder. Transcribed for the pinned build.
struct PaalCodeObjectExtra {
    Py_ssize_t ce_size;
    void *ce_extras[1];
};


static PaalCodeState *
paal_rt_find_code_state(PaalRtState *Py_UNUSED(state), PyCodeObject *code)
{
    // PyUnstable_Code_GetExtra, inlined (docs/43): this runs on every frame entry, and the exported function is a call
    // plus a type check of what is always a code object here. Lock-free reads pairing with SetExtra's release stores.
    Py_ssize_t index = paal_rt_extra_index;
    if (index < 0) {
        return nullptr;
    }
    PaalCodeObjectExtra *extra = static_cast<PaalCodeObjectExtra *>(FT_ATOMIC_LOAD_PTR_ACQUIRE(code->co_extra));
    if (extra == nullptr || index >= extra->ce_size) {
        return nullptr;
    }
    return static_cast<PaalCodeState *>(FT_ATOMIC_LOAD_PTR_ACQUIRE(extra->ce_extras[index]));
}


static PaalCodeState *
paal_rt_get_or_create_code_state(PaalRtState *state, PyCodeObject *code)
{
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    if (code_state != nullptr) {
        // A state from a previous install session: an already-compiled (READY) or already-failed result is
        // session-independent and reused as-is (no recompile churn). But a QUEUED state is stale - its request was
        // dropped when the prior session's queue was released - so re-count it. Adopt the current generation either way.
        uint64_t generation = _Py_atomic_load_uint64_relaxed(&code_state->generation);
        if (generation != state->generation) {
            int status = _Py_atomic_load_int_acquire(&code_state->status);
            if (generation < state->reuse_from && (status == PAAL_CODE_READY || status == PAAL_CODE_FAILED)) {
                // ... unless the session was another engine's (install's `fresh`): its code is not what this engine
                // would have made, nor its failure this engine's. Counted again, and compiled again by the engine
                // there is now. The old code stays attached until then - a frame may be running it - and is retired
                // when the new code is attached, as on any recompile; the hook enters native code only when READY.
                _Py_atomic_store_uint64_relaxed(&code_state->counter, 0);
                _Py_atomic_store_uint64_relaxed(&code_state->tier_up_at, 0);
                code_state->tier_up_queued = 0;
                _Py_atomic_store_ptr_release(&code_state->direct, nullptr);
                _Py_atomic_store_int_release(&code_state->status, PAAL_CODE_COUNTING);
            }
            else if (status == PAAL_CODE_QUEUED) {
                _Py_atomic_store_uint64_relaxed(&code_state->counter, 0);
                _Py_atomic_store_int_release(&code_state->status, PAAL_CODE_COUNTING);
            }
            // ... and so is a tier-up request that was still waiting (docs/63): it went with the prior session's
            // queue, its flag left set - holding off every later request - and its count zeroed when it was queued.
            // The code would stay at the tier it had for good. Armed again, for its next native call.
            if (code_state->tier_up_queued) {
                code_state->tier_up_queued = 0;
                _Py_atomic_store_uint64_relaxed(
                    &code_state->tier_up_at, _Py_atomic_load_uint64_relaxed(&code_state->native_calls) + 1);
            }
            _Py_atomic_store_uint64_relaxed(&code_state->generation, state->generation);
        }
        return code_state;
    }

    if (paal_rt_ensure_extra_index() < 0) {
        return nullptr;
    }

    code_state = static_cast<PaalCodeState *>(PyMem_RawMalloc(sizeof(*code_state)));
    if (code_state == nullptr) {
        PyErr_NoMemory();
        return nullptr;
    }

    code_state->code = code;  // borrowed: the state lives on this code's co_extra and is freed with it
    code_state->framesize = code->co_framesize;
    code_state->nlocalsplus = code->co_nlocalsplus;
    code_state->exact_args =
        ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) == CO_OPTIMIZED &&
            code->co_kwonlyargcount == 0) ? code->co_argcount : -1;
    code_state->direct_args =
        ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) == CO_OPTIMIZED)
            ? (code->co_argcount + code->co_kwonlyargcount) : -1;
    code_state->counter = 0;
    code_state->status = PAAL_CODE_COUNTING;
    code_state->failure_reason = nullptr;
    code_state->entry = nullptr;
    code_state->direct = nullptr;
    code_state->code_mem = nullptr;
    code_state->metadata = nullptr;
    code_state->native_calls = 0;
    code_state->deopts = 0;
    code_state->generation = state->generation;
    code_state->tier_up_at = 0;
    code_state->tier_up_queued = 0;
    code_state->run_under_monitoring = 0;
    code_state->retired_code_mem = nullptr;
    code_state->retired_metadata = nullptr;
    for (int i = 0; i < PAAL_DEOPT_SITES; i++) {
        code_state->deopt_site_off[i] = UINT32_MAX;
        code_state->deopt_site_n[i] = 0;
    }

    if (PyUnstable_Code_SetExtra(reinterpret_cast<PyObject *>(code), paal_rt_extra_index, code_state) != 0) {
        PyMem_RawFree(code_state);
        return nullptr;
    }
    return code_state;
}


// Every this many deopts of one code, its optimizing recompile is asked for (docs/50): a speculative plan that keeps
// missing - a cold-path inline body whose "cold" path is the common one - is dropped by that recompile. The runtime
// compiles at most once for it; a storm from anything else costs nothing further.
#define PAAL_DEOPT_STORM 64

// The compile queues: FIFOs of requests awaiting a compile (ring buffers of strong references). Two of them
// (docs/49): tier-ups - functions already compiled at baseline that have run hot - are served before first compiles,
// so a hot function's optimizing compile does not wait behind every function the program touched once. (A caller
// tiered up before its callees have compiled inlines nothing of them; the bounded re-tier, docs/33, recompiles it once
// they have recorded feedback.)

// What a request takes from the frame it is made for (docs/63; see PaalRequestOrigin), before the runtime lock: two
// pointers read and a weak reference made - nothing that waits on anything, the frame being one the hook has not
// linked into the thread's chain yet. A frame resumed with an exception - throw() into a generator - arrives with
// that exception set, and then nothing is done that could fail, or would have to clear it: the addresses only.
static PaalRequestOrigin
paal_rt_origin_of_frame(_PyInterpreterFrame *frame)
{
    PaalRequestOrigin origin = {nullptr, 0, 0};
    if (frame == nullptr || frame->f_globals == nullptr || frame->f_builtins == nullptr) {
        return origin;
    }
    origin.globals_addr = reinterpret_cast<uintptr_t>(frame->f_globals);
    origin.builtins_addr = reinterpret_cast<uintptr_t>(frame->f_builtins);
    if (!PyErr_Occurred() && PyStackRef_FunctionCheck(frame->f_funcobj)) {
        origin.function_ref = PyWeakref_NewRef(PyStackRef_AsPyObjectBorrow(frame->f_funcobj), nullptr);
        if (origin.function_ref == nullptr) {
            PyErr_Clear();
        }
    }
    return origin;
}


static void
paal_rt_origin_clear(PaalRequestOrigin *origin)
{
    Py_CLEAR(origin->function_ref);
    origin->globals_addr = 0;
    origin->builtins_addr = 0;
}


// `origin`'s references move into the queue (it is left empty); null, a request from outside the hook.
static int
paal_rt_queue_push(PaalCodeQueue *q, PyCodeObject *code, PaalRequestOrigin *origin)
{
    if (q->len == q->cap) {
        Py_ssize_t new_cap = q->cap == 0 ? 16 : q->cap * 2;
        PaalCompileRequest *buf = static_cast<PaalCompileRequest *>(PyMem_RawMalloc(
            static_cast<size_t>(new_cap) * sizeof(*buf)
        ));
        if (buf == nullptr) {
            PyErr_NoMemory();
            return -1;
        }

        for (Py_ssize_t i = 0; i < q->len; i++) {
            Py_ssize_t old_index = q->head + i;
            if (old_index >= q->cap) {
                old_index -= q->cap;
            }
            buf[i] = q->buf[old_index];
        }

        PyMem_RawFree(q->buf);
        q->buf = buf;
        q->head = 0;
        q->cap = new_cap;
    }

    Py_ssize_t index = q->head + q->len;
    if (index >= q->cap) {
        index -= q->cap;
    }

    Py_INCREF(code);
    q->buf[index].code = code;
    if (origin != nullptr) {
        q->buf[index].origin = *origin;
        *origin = PaalRequestOrigin{nullptr, 0, 0};
    } else {
        q->buf[index].origin = PaalRequestOrigin{nullptr, 0, 0};
    }
    q->len++;
    return 0;
}


// The hottest entry first (docs/54): a queued first compile keeps counting its calls (the hook bumps a QUEUED code's
// counter too), a queued tier-up has its native_calls; the entry with the largest count is swapped to the head and
// taken. A scan of the ring per take - a few hundred loads against a compile of hundreds of milliseconds - so the
// program's hot path compiles before the functions it touched once, and the request time falls sooner.
// ... but only by a clear margin: an entry jumps the queue when it has been called PAAL_PRIORITY_MARGIN times more
// than the head, else the order stays first-come - a function called once is not starved by the dozen a test's
// machinery touched a few times, while a serving program's hot path (thousands of calls while it waits) goes first.
#define PAAL_PRIORITY_MARGIN 64

static void
paal_rt_queue_hottest_to_head(PaalCodeQueue *q, PaalRtState *state, bool tier_up)
{
    Py_ssize_t best = 0;
    uint64_t best_count = 0;
    uint64_t head_count = 0;
    for (Py_ssize_t i = 0; i < q->len; i++) {
        Py_ssize_t index = q->head + i;
        if (index >= q->cap) {
            index -= q->cap;
        }
        PaalCodeState *code_state = paal_rt_find_code_state(state, q->buf[index].code);
        uint64_t count = code_state == nullptr ? 0 : _Py_atomic_load_uint64_relaxed(
            tier_up ? &code_state->native_calls : &code_state->counter);
        if (i == 0) {
            head_count = count;
        }
        if (i == 0 || count > best_count) {
            best = index;
            best_count = count;
        }
    }
    if (best != q->head && best_count >= head_count + PAAL_PRIORITY_MARGIN) {
        PaalCompileRequest tmp = q->buf[q->head];
        q->buf[q->head] = q->buf[best];
        q->buf[best] = tmp;
    }
}


// The head request, its references the caller's now; `code` null when the queue is empty.
static PaalCompileRequest
paal_rt_queue_take(PaalCodeQueue *q)
{
    PaalCompileRequest request = {nullptr, {nullptr, 0, 0}};
    if (q->len == 0) {
        return request;
    }

    request = q->buf[q->head];
    q->buf[q->head] = PaalCompileRequest{nullptr, {nullptr, 0, 0}};
    q->head++;
    if (q->head == q->cap) {
        q->head = 0;
    }
    q->len--;

    if (q->len == 0) {
        q->head = 0;
    }

    return request;
}


// Emptying a queue is two steps (docs/63): detached under the runtime lock - the queue left empty, what it held
// handed to the caller - and released after it. A request's reference may be the last to its code object, and what
// runs when that goes (its co_extra reaped, whatever its constants' going sets off) is not for under the lock.
static PaalCodeQueue
paal_rt_queue_detach(PaalCodeQueue *q)
{
    PaalCodeQueue detached = *q;
    q->buf = nullptr;
    q->head = 0;
    q->len = 0;
    q->cap = 0;
    return detached;
}


static void
paal_rt_queue_release(PaalCodeQueue *q)
{
    for (Py_ssize_t i = 0; i < q->len; i++) {
        Py_ssize_t index = q->head + i;
        if (index >= q->cap) {
            index -= q->cap;
        }
        Py_CLEAR(q->buf[index].code);
        paal_rt_origin_clear(&q->buf[index].origin);
    }

    PyMem_RawFree(q->buf);
    q->buf = nullptr;
    q->head = 0;
    q->len = 0;
    q->cap = 0;
}


static int
paal_rt_queue_traverse(PaalCodeQueue *q, visitproc visit, void *arg)
{
    for (Py_ssize_t i = 0; i < q->len; i++) {
        Py_ssize_t index = q->head + i;
        if (index >= q->cap) {
            index -= q->cap;
        }
        Py_VISIT(q->buf[index].code);
        Py_VISIT(q->buf[index].origin.function_ref);
    }
    return 0;
}


// A tier-up is requested from several places (the call count, a callee landing, a deopt storm; docs/50): while one
// request waits in the queue, the recompile it will get serves every other, so nothing more is queued. The flag is
// read and written under the runtime lock only; the compile thread clears it as it takes the request.
// `origin` (see paal_rt_queue_push): moved into the queue when the request is queued, the caller's still when not.
static int
paal_rt_enqueue_code_locked(
    PaalRtState *state, PaalCodeState *code_state, PyCodeObject *code, bool tier_up, PaalRequestOrigin *origin)
{
    if (!tier_up) {
        return paal_rt_queue_push(&state->compile_queue, code, origin);
    }
    if (code_state->tier_up_queued) {
        return 0;
    }
    int rc = paal_rt_queue_push(&state->tier_up_queue, code, origin);
    if (rc == 0) {
        code_state->tier_up_queued = 1;
    }
    return rc;
}


// Tier-ups first (docs/49), but not forever: after three in a row with a first compile waiting, the first compile
// goes - a program's hot path recompiles promptly, and nothing starves behind it (docs/50).
#define PAAL_TIER_UP_STREAK 3

static PaalCompileRequest
paal_rt_take_compile_request_locked(PaalRtState *state)
{
    if (state->tier_up_queue.len != 0 &&
            (state->compile_queue.len == 0 || state->tier_up_streak < PAAL_TIER_UP_STREAK)) {
        state->tier_up_streak++;
        paal_rt_queue_hottest_to_head(&state->tier_up_queue, state, true);
        PaalCompileRequest request = paal_rt_queue_take(&state->tier_up_queue);
        PaalCodeState *code_state = request.code != nullptr ? paal_rt_find_code_state(state, request.code) : nullptr;
        if (code_state != nullptr) {
            code_state->tier_up_queued = 0;
        }
        return request;
    }
    state->tier_up_streak = 0;
    paal_rt_queue_hottest_to_head(&state->compile_queue, state, false);
    return paal_rt_queue_take(&state->compile_queue);
}


// Both queues, emptied: under the runtime lock, into `detached` (two queues), which the caller releases with
// paal_rt_release_detached_queues once the lock is dropped.
static void
paal_rt_detach_compile_queues(PaalRtState *state, PaalCodeQueue detached[2])
{
    detached[0] = paal_rt_queue_detach(&state->tier_up_queue);
    detached[1] = paal_rt_queue_detach(&state->compile_queue);
}


static void
paal_rt_release_detached_queues(PaalCodeQueue detached[2])
{
    paal_rt_queue_release(&detached[0]);
    paal_rt_queue_release(&detached[1]);
}


static const char *
paal_rt_code_status_name(PaalCodeStatus status)
{
    switch (status) {
        case PAAL_CODE_COUNTING:
            return "COUNTING";
        case PAAL_CODE_QUEUED:
            return "QUEUED";
        case PAAL_CODE_DISABLED:
            return "DISABLED";
        case PAAL_CODE_FAILED:
            return "FAILED";
        case PAAL_CODE_READY:
            return "READY";
    }

    return "UNKNOWN";
}


// The Python-depth recursion count a frame takes on entering native code: the default evaluator's start_frame
// _Py_EnterRecursivePy, whose slow path (_Py_CheckRecursiveCallPy) is ceval-private and unexported - so it is mirrored
// here with the same counter, RecursionError message, and headroom/fatal behavior. The counter is decremented whether or
// not this fails, so every exit (including the failure) must undo it with paal_rt_leave_recursive_py.
static int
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


static void
paal_rt_leave_recursive_py(PyThreadState *tstate)
{
    tstate->py_recursion_remaining++;
}


// Lock-free access to the code-state fields the hook reads (see PaalCodeState in rt.hh).
static inline int
paal_cs_status(PaalCodeState *cs)
{
    return _Py_atomic_load_int_acquire(&cs->status);
}


static inline void
paal_cs_set_status(PaalCodeState *cs, int status)
{
    _Py_atomic_store_int_release(&cs->status, status);
}


// COUNTING -> QUEUED (or any from -> to), claimed by exactly one caller; returns whether this caller won.
static inline bool
paal_cs_claim_status(PaalCodeState *cs, int from, int to)
{
    int expected = from;
    return _Py_atomic_compare_exchange_int(&cs->status, &expected, to) != 0;
}


static inline uint64_t
paal_cs_bump(uint64_t *field)
{
    // an approximate counter: a relaxed load + store, not a locked RMW, so a hot function shared by threads costs no
    // atomic read-modify-write per call (lost updates under contention only delay tier-up policy a little)
    uint64_t v = _Py_atomic_load_uint64_relaxed(field) + 1;
    _Py_atomic_store_uint64_relaxed(field, v);
    return v;
}


// Enqueue under the runtime lock, after this caller claimed the transition. A session that was uninstalled meanwhile
// has released its queue: hand the state back to COUNTING rather than enqueue into a dead session.
// `frame` is the frame the request is made for: the request carries where it came from (docs/63), taken before the
// lock and - when the request was not queued after all - let go of after it.
// A request that could not be queued for want of memory is simply not made (docs/63, docs/68): a first compile's is
// asked for again by a later call - the state goes back to `revert_status` - and a tier-up's is not. Nothing here
// fails: the callers are the eval-frame hook, which goes on to run the frame, and the JIT being unable to queue a
// compile is no reason for a call to raise MemoryError where the interpreter would have run the function (nor may the
// frame be abandoned unrun: it owns its arguments). And the exception state is left as it was found - a frame being
// resumed by gen.throw() arrives with its exception set, which a MemoryError raised here would have replaced.
static void
paal_rt_enqueue_claimed(
    PaalRtState *state, PaalCodeState *code_state, PyCodeObject *code, int revert_status, bool tier_up,
    _PyInterpreterFrame *frame)
{
    PaalRequestOrigin origin = paal_rt_origin_of_frame(frame);  // (addresses only, while an exception is set)
    PyObject *resumed_with = PyErr_GetRaisedException();
    int rc = 0;
    paal_rt_lock_runtime();
    if (state->installed) {
        rc = paal_rt_enqueue_code_locked(state, code_state, code, tier_up, &origin);
    }
    if ((rc < 0 || !state->installed) && revert_status >= 0) {
        paal_cs_set_status(code_state, revert_status);
    }
    paal_rt_unlock_runtime();
    paal_rt_origin_clear(&origin);
    if (rc < 0) {
        PyErr_Clear();
    }
    PyErr_SetRaisedException(resumed_with);
}


// Is the frame on its thread's own copy of the bytecode (docs/43)? In the free-threaded build each thread specializes
// its own copy (thread-local bytecode, TLBC); a new frame starts on the shared copy (index 0, the main thread's) when
// this thread has none yet, and ceval moves it to the thread's copy at RESUME, creating that copy. Native code never
// executes RESUME - so a frame paal ran stayed on the shared copy, and a deopt resumed it in ceval mid-function THERE:
// two threads specializing one instruction at once tore its inline cache (a BINARY_OP_EXTEND calling through a garbage
// descriptor). So, as RESUME's _LOAD_BYTECODE does: switch the frame to the thread's copy when it exists; when it does
// not, return false - this call runs in ceval, whose RESUME creates the copy every later frame then starts on.
// (the test in line wherever a frame is entered - the frame is nearly always on its thread's copy already - and the
// move out of line: with a third caller the compiler stopped inlining the whole of it, and every call paid for one)
__attribute__((noinline)) static bool
paal_rt_frame_to_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame)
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

__attribute__((always_inline)) static inline bool
paal_rt_frame_on_thread_bytecode(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    if (frame->tlbc_index == reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index) {
        return true;
    }
    return paal_rt_frame_to_thread_bytecode(tstate, frame);
}


// A returned frame's teardown (docs/55): _PyEval_FrameClearAndPop, transcribed for the frame every native call ends
// with - owned by the thread, no frame object made for it. That is ceval's clear_thread_frame: _PyFrame_ClearExceptCode
// (the locals and stack closed from the top down with the stackpointer already dropped, f_locals, then the function),
// the executable, and the data-stack pop - four calls deep in CPython, once per call made. The frame is already
// unlinked from the thread, so nothing a finalizer runs here can reach it, or make it a frame object, any more. Any
// other frame (a frame object took a reference: it may outlive the call) is CPython's own to clear.
static inline void
paal_rt_clear_and_pop_frame(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    if (frame->owner != FRAME_OWNED_BY_THREAD || frame->frame_obj != nullptr) {
        _PyEval_FrameClearAndPop(tstate, frame);
        return;
    }
    _PyStackRef *sp = frame->stackpointer;
    _PyStackRef *locals = frame->localsplus;
    frame->stackpointer = locals;
    while (sp > locals) {
        sp--;
        PyStackRef_XCLOSE(*sp);
    }
    Py_CLEAR(frame->f_locals);
    PyStackRef_CLEAR(frame->f_funcobj);
    PyStackRef_CLEAR(frame->f_executable);
    // _PyThreadState_PopFrame: the frame at the base of its chunk frees the chunk (CPython's own); else the top drops
    PyObject **base = reinterpret_cast<PyObject **>(frame);
    if (base == &tstate->datastack_chunk->data[0]) {
        _PyThreadState_PopFrame(tstate, frame);
    }
    else {
        tstate->datastack_top = base;
    }
}


// A generator's native code yielded (docs/61): it left instr_ptr at the next instruction and the stackpointer below
// the value, and returned the value - an object of its own - with PAAL_YIELD_TAG set. The rest of ceval's
// YIELD_VALUE, in its order: the generator suspended, the exception state it lent the thread taken back out of the
// chain, the frame unlinked (the caller is already current again, and the Python-depth count released). What
// gen_send_ex2 asserts on return is exactly this.
#define PAAL_YIELD_TAG (static_cast<uintptr_t>(2))
#define PAAL_YIELD_FROM_TAG (static_cast<uintptr_t>(4))  // ... a `yield from`'s (YIELD_VALUE's oparg 1)

__attribute__((always_inline)) static inline PyObject *
paal_rt_finish_yield_of(PyThreadState *tstate, PyGenObject *gen, _PyInterpreterFrame *frame, PyObject *tagged)
{
    uintptr_t bits = reinterpret_cast<uintptr_t>(tagged);
    gen->gi_frame_state = (bits & PAAL_YIELD_FROM_TAG) ? FRAME_SUSPENDED_YIELD_FROM : FRAME_SUSPENDED;
    tstate->exc_info = gen->gi_exc_state.previous_item;
    gen->gi_exc_state.previous_item = nullptr;
    frame->previous = nullptr;
    return reinterpret_cast<PyObject *>(bits & ~(PAAL_YIELD_TAG | PAAL_YIELD_FROM_TAG));
}

// (out of line where any frame may be the one: the hook's path, most of whose frames are not generators')
__attribute__((noinline)) static PyObject *
paal_rt_finish_yield(PyThreadState *tstate, _PyInterpreterFrame *frame, PyObject *tagged)
{
    return paal_rt_finish_yield_of(tstate, _PyGen_GetGeneratorFromFrame(frame), frame, tagged);
}


// A generator function's own call (docs/61): RETURN_GENERATOR (bytecodes.c), when it is the code's very first
// instruction - no cells to make or free variables to copy before it - on a frame nothing has run in. The generator
// is made with the frame current, as ceval has it (a coroutine's origin is read off the frame chain), the frame copied
// into it - its references moved, the borrowed ones made its own - and the thread's frame popped, never cleared. What
// ceval does around it nets to nothing: it takes the Python-depth count at the frame's start and releases it here.
// Anything else - a prefix to run first, the depth exhausted (ceval raises), no memory (ceval tries again, and
// raises as it would) - is the interpreter's, from the frame's start.
__attribute__((noinline)) static PyObject *
paal_rt_make_generator(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (_PyCode_CODE(code)[0].op.code == RETURN_GENERATOR && frame->instr_ptr == _PyFrame_GetBytecode(frame) &&
            frame->owner == FRAME_OWNED_BY_THREAD && frame->frame_obj == nullptr &&
            tstate->py_recursion_remaining > 0 && PyStackRef_FunctionCheck(frame->f_funcobj)) {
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
            _PyThreadState_PopFrame(tstate, frame);
            return reinterpret_cast<PyObject *>(gen);
        }
        PyErr_Clear();
    }
    return _PyEval_EvalFrameDefault(tstate, frame, 0);
}


// A frame's native code returned the deopt sentinel (the slow path only: it is about to run ceval - and out of line,
// shared by everything that enters native code).
__attribute__((noinline)) static PyObject *
paal_rt_resume_in_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame, PaalCodeState *entry_code_state)
{
    uint64_t deopts = paal_cs_bump(&entry_code_state->deopts);
    // the site (docs/53): the frame's instr_ptr is the instruction the interpreter resumes at - the one that deopted
    paal_cs_note_deopt_site(
        entry_code_state,
        static_cast<uint32_t>(
            (frame->instr_ptr - paal_frame_bytecode(frame, _PyFrame_GetCode(frame))) * sizeof(_Py_CODEUNIT)));
    if (deopts % PAAL_DEOPT_STORM == 0) {
        PaalRtState *storm_state = paal_rt_find_active_state(tstate->interp);
        if (storm_state != nullptr) {
            paal_rt_enqueue_claimed(
                storm_state, entry_code_state, _PyFrame_GetCode(frame), -1, true, frame);
        }
    }
    // The JIT bailed to the interpreter: it materialized the frame (localsplus, stackpointer, instr_ptr at the
    // resume offset) and returned this sentinel instead of a value. Hand the frame to the default evaluator,
    // which resumes it from instr_ptr and owns its lifecycle from here (teardown on both return and exception),
    // so we must NOT do our own teardown.
    //
    // Unwind current_frame to our caller FIRST, matching the hook's not-compiled delegate path. The default
    // evaluator pushes a C-stack entry frame at entry whose `previous` captures tstate->current_frame, and it
    // restores current_frame FROM that capture when the frame it ran returns or unwinds - so leaving `frame`
    // current here would have ceval restore current_frame to the very frame it just cleared and popped. An
    // interpreted caller immediately re-sets current_frame after the call and masked this; a JITTED caller
    // does not, and its later traceback materialization or a GC frame scan then dereferenced the dangling
    // frame (a use-after-free segfault - found by the inline-specialization differential fuzz, docs/32).
    tstate->current_frame = frame->previous;
    return _PyEval_EvalFrameDefault(tstate, frame, 0);
}


// Run a frame on its native code. Owns the frame's lifecycle from here (teardown, or the deopt hand-off to ceval).
// (always inlined: the hook and the direct-call entry each run it on every native call - one call layer less, docs/45)
__attribute__((always_inline)) static inline PyObject *
paal_rt_run_native(
    PyThreadState *tstate, _PyInterpreterFrame *frame, PaalJitEntry entry, PaalCodeState *entry_code_state)
{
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
    // Link this frame into the thread's frame chain and make it current, exactly as the default evaluator does at
    // entry. _PyEvalFramePushAndInit does NOT set frame->previous - that is the eval function's job - so without
    // this a jitted frame's previous is garbage, which breaks the frame chain: nested traceback entries, callee
    // sys._getframe() walks, current_frame restoration, and the cycle GC's frame traversal all depend on it.
    frame->previous = tstate->current_frame;
    tstate->current_frame = frame;

    // Native code evaluates the frame and yields the result (a new reference, or NULL on exception, with
    // frame->stackpointer left at the live operand depth).
    PyObject *result = entry(
        tstate, frame, entry_code_state, _Py_ThreadId(), paal_frame_bytecode(frame, _PyFrame_GetCode(frame)));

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


// The installed state, published for the hook's lock-free path (release-stored by install, cleared by uninstall). The
// state is the module state, so a reader that loaded it just before an uninstall still points at live memory.
static PaalRtState *paal_rt_hot_state = nullptr;
// ... and that session's generation, or 0 with none installed: what a direct entry (docs/80) compares the generation
// it was made in with - one load of a word that changes at install and uninstall, and nothing to walk at either.
static uint64_t paal_rt_live_generation = 0;

// Per-thread "never JIT on this thread" (the JIT compiler thread itself): a C++ thread_local, read on every frame. In
// a dlopen'd extension the default (general-dynamic) model makes every read a __tls_get_addr call; on Linux the
// initial-exec model makes it one thread-pointer-relative load (glibc reserves static TLS for this; one byte).
#if defined(__linux__)
#define PAAL_TLS_FAST __attribute__((tls_model("initial-exec")))
#else
#define PAAL_TLS_FAST
#endif
static thread_local bool paal_rt_tls_disabled PAAL_TLS_FAST = false;


// Is any monitoring active that would want events from this code - sys.settrace / setprofile (implemented over
// sys.monitoring since 3.12), a sys.monitoring tool's global events, or local events set on this code object? Native
// code emits no LINE / CALL / RAISE / ... events, so while any is active the frame must run in the interpreter: that is
// what makes pdb, profilers and coverage see jitted functions (docs/41). Monitoring changes stop the world, so plain
// reads are race-free.
// (the local events of a code that has ever been instrumented: out of line - a code that never was has no table, and
// that is one test where it is called, not a call)
// The monitoring events that are paal's own (docs/74), as the low word of the interpreter's global monitors has them:
// PY_START for the optimizer's tool id, while a session is installed with no hook. They are no reason to keep a
// frame in the interpreter - compiled code is what the counting is for.
static uint64_t paal_rt_own_monitors = 0;
static_assert(PY_MONITORING_EVENT_PY_START == 0, "PY_START is the first monitoring event");
#define PAAL_OWN_MONITORS (static_cast<uint64_t>(1) << PY_MONITORING_OPTIMIZER_ID)


__attribute__((noinline)) static bool
paal_rt_local_monitors_active(_PyCoMonitoringData *m)
{
    for (int e = 0; e < _PY_MONITORING_LOCAL_EVENTS; e++) {
        if (m->local_monitors.tools[e] != 0) {
            return true;
        }
    }
    return false;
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
    _PyCoMonitoringData *m = code->_co_monitoring;
    return m != nullptr && paal_rt_local_monitors_active(m);
}


int
paal_rt_frame_wants_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (!paal_rt_monitoring_active(tstate->interp, code)) {
        return 0;
    }
    PaalCodeState *code_state = paal_rt_find_code_state(nullptr, code);
    return code_state == nullptr || !code_state->run_under_monitoring;
}


// The original, fully locked path: first sight of a code object (its state is created), a state from a previous install
// session (reset), or another interpreter's frames.
static PyObject *
paal_eval_frame_locked(PyThreadState *tstate, _PyInterpreterFrame *frame, int throwflag)
{
    PaalJitEntry entry = nullptr;
    PaalCodeState *entry_code_state = nullptr;
    bool enqueue_tier_up = false;
    bool enqueue_first = false;
    PaalRtState *state = nullptr;
    PyCodeObject *code = nullptr;

    paal_rt_lock_runtime();

    state = paal_rt_find_active_state(tstate->interp);
    if (state != nullptr) {
        code = _PyFrame_GetCode(frame);
        // No memory for this code object's state is the JIT's want, not the program's: the interpreter needs none to
        // run the frame, so it does (docs/68) - this returned NULL, a MemoryError out of a call the interpreter would
        // have made, with the frame left unrun and uncleared: its arguments leaked, a generator left "executing" for
        // good. (A frame resumed by gen.throw() arrives with its exception set; that one is kept.)
        PyObject *resumed_with = throwflag ? PyErr_GetRaisedException() : nullptr;
        PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
        if (code_state == nullptr) {
            PyErr_Clear();
        }
        if (resumed_with != nullptr) {
            PyErr_SetRaisedException(resumed_with);
        }
        if (code_state == nullptr) {
            paal_rt_unlock_runtime();
            return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
        }
        entry_code_state = code_state;

        // throwflag means a resume-with-exception (generators/coroutines), which the baseline never compiles; delegate
        // to the interpreter so we never enter native code with a pending throw. Monitoring: see the fast path.
        int status = paal_cs_status(code_state);
        if (status == PAAL_CODE_READY && throwflag == 0 &&
                (code_state->run_under_monitoring || !paal_rt_monitoring_active(tstate->interp, code))) {
            entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
            if (entry != nullptr) {
                // Tier-up: a feedback-compiled function that has now run hot is re-queued for a specialized recompile.
                // We keep running the (correct) baseline native code meanwhile; the recompile re-attaches when ready.
                uint64_t at = _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at);
                if (at != 0 || state->call_stats) {
                    uint64_t calls = paal_cs_bump(&code_state->native_calls);
                    if (at != 0 && calls >= at &&
                            _Py_atomic_compare_exchange_uint64(&code_state->tier_up_at, &at, 0)) {
                        enqueue_tier_up = true;
                    }
                }
            }
        }
        else if (status == PAAL_CODE_COUNTING) {
            uint64_t n = paal_cs_bump(&code_state->counter);
            if (n >= state->threshold && paal_cs_claim_status(code_state, PAAL_CODE_COUNTING, PAAL_CODE_QUEUED)) {
                enqueue_first = true;
            }
        }
        else if (status == PAAL_CODE_QUEUED) {
            paal_cs_bump(&code_state->counter);  // its place in the queue (docs/54)
        }
    }

    paal_rt_unlock_runtime();

    // The requests go in once the lock is dropped, as the lock-free path's do: each takes where it came from with it
    // (docs/63). (The transition was claimed above, so no one else queues this code meanwhile.)
    if (enqueue_tier_up) {
        paal_rt_enqueue_claimed(state, entry_code_state, code, -1, true, frame);
    }
    if (enqueue_first) {
        paal_rt_enqueue_claimed(state, entry_code_state, code, PAAL_CODE_COUNTING, false, frame);
    }

    if (entry != nullptr) {
        return paal_rt_run_native(tstate, frame, entry, entry_code_state);
    }
    return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
}


bool
paal_rt_code_monitored(PyInterpreterState *interp, PyCodeObject *code)
{
    return paal_rt_monitoring_active(interp, code);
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
    if (at != 0 || state->call_stats) {
        uint64_t calls = paal_cs_bump(&code_state->native_calls);
        if (at != 0 && calls >= at && _Py_atomic_compare_exchange_uint64(&code_state->tier_up_at, &at, 0)) {
            paal_rt_enqueue_claimed(state, code_state, code, -1, true, frame);
        }
    }
    return paal_rt_run_native(tstate, frame, entry, code_state);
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


// The eval-frame hook. Its common case - a known code object of the current session - takes no lock (docs/38): the
// hook runs on every Python frame entry of every thread, so a global mutex here serialized the whole free-threaded
// program (4 threads ran 11x slower than 1). Only enqueueing a compile request (once per code, once per tier-up) and
// the rare cases paal_eval_frame_locked handles take the runtime lock.
static PyObject *
paal_eval_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, int throwflag)
{
    if (paal_rt_tls_disabled) {
        return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
    }

    PyCodeObject *code = _PyFrame_GetCode(frame);
    PaalRtState *state = nullptr;
    PaalCodeState *code_state = paal_rt_hot_code_state(tstate, code, &state);
    if (code_state == nullptr) {
        return paal_eval_frame_locked(tstate, frame, throwflag);
    }

    int status = paal_cs_status(code_state);
    if (status == PAAL_CODE_READY && throwflag == 0 &&
            (code_state->run_under_monitoring || !paal_rt_monitoring_active(tstate->interp, code))) {
        PaalJitEntry entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
        if (entry != nullptr) {
            return paal_rt_enter_ready(tstate, frame, state, code, code_state, entry);
        }
    }
    else if (status == PAAL_CODE_COUNTING) {
        uint64_t n = paal_cs_bump(&code_state->counter);
        if (n >= _Py_atomic_load_uint64_relaxed(&state->threshold) &&
                paal_cs_claim_status(code_state, PAAL_CODE_COUNTING, PAAL_CODE_QUEUED)) {
            paal_rt_enqueue_claimed(state, code_state, code, PAAL_CODE_COUNTING, false, frame);
        }
    }
    else if (status == PAAL_CODE_QUEUED) {
        paal_cs_bump(&code_state->counter);  // its place in the queue (docs/54)
    }

    return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
}


// The entry a function is given in place of _PyFunction_Vectorcall where no eval-frame hook is installed (docs/74):
// the frame pushed as _PyEval_Vector pushes it, and evaluated by what the hook would have evaluated it with. With
// no session installed - or another's - that is the interpreter, and the function is called as it always was.
PyObject *
paal_vectorcall_entry(PyObject *func, PyObject *const *args, size_t nargsf, PyObject *kwnames)
{
    PyFunctionObject *f = reinterpret_cast<PyFunctionObject *>(func);
    size_t nargs = static_cast<size_t>(PyVectorcall_NARGS(nargsf));
    PyThreadState *tstate = _PyThreadState_GET();
    PyObject *locals =
        (reinterpret_cast<PyCodeObject *>(f->func_code)->co_flags & CO_OPTIMIZED) ? nullptr : f->func_globals;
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
    return paal_eval_frame(tstate, frame, 0);
}


// sys.monitoring's PY_START callback where no hook is installed (docs/74): the interpreter has started a frame. Its
// code is counted toward a compile, as the hook counts it. Where the code is compiled already, the function is one
// the interpreter still runs itself: it is put down to be given the entry with the next batch. A code object nothing
// will come of answers DISABLE, and the interpreter stops asking about it.
static PyObject *
paal_rt_hookless_start(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    PyThreadState *tstate = _PyThreadState_GET();
    _PyInterpreterFrame *frame = tstate->current_frame;
    if (nargs < 1 || frame == nullptr || paal_rt_tls_disabled || !PyCode_Check(args[0]) ||
            reinterpret_cast<PyObject *>(_PyFrame_GetCode(frame)) != args[0]) {
        Py_RETURN_NONE;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(args[0]);
    PaalRtState *state = nullptr;
    PaalCodeState *code_state = paal_rt_hot_code_state(tstate, code, &state);
    if (code_state == nullptr) {
        // first sight of the code object, or a state from an earlier session: the locked path, as the hook's
        paal_rt_lock_runtime();
        state = paal_rt_find_active_state(tstate->interp);
        if (state != nullptr) {
            code_state = paal_rt_get_or_create_code_state(state, code);
            if (code_state == nullptr) {
                PyErr_Clear();
            }
        }
        paal_rt_unlock_runtime();
        if (code_state == nullptr) {
            Py_RETURN_NONE;
        }
    }
    if (!state->hookless) {
        Py_RETURN_NONE;
    }

    int status = paal_cs_status(code_state);
    if (status == PAAL_CODE_COUNTING) {
        uint64_t n = paal_cs_bump(&code_state->counter);
        if (n >= _Py_atomic_load_uint64_relaxed(&state->threshold) &&
                paal_cs_claim_status(code_state, PAAL_CODE_COUNTING, PAAL_CODE_QUEUED)) {
            paal_rt_enqueue_claimed(state, code_state, code, PAAL_CODE_COUNTING, false, frame);
        }
    }
    else if (status == PAAL_CODE_QUEUED) {
        paal_cs_bump(&code_state->counter);
    }
    else if (status == PAAL_CODE_READY) {
        // (a generator's body is resumed by the interpreter whatever its function's entry is: nothing to gain)
        PyObject *func = PyStackRef_AsPyObjectBorrow(frame->f_funcobj);
        if (func != nullptr && PyFunction_Check(func) &&
                reinterpret_cast<PyFunctionObject *>(func)->vectorcall == paal_default_function_vectorcall &&
                (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) == 0) {
            // (put down weakly: a function waiting for the entry is not kept alive by the wait - nor are the
            // objects its closure holds, which the program may expect gone as soon as it drops them)
            PyObject *ref = PyWeakref_NewRef(func, nullptr);
            if (ref == nullptr) {
                PyErr_Clear();
            }
            else {
                PyMutex_Lock(&state->swap_mutex);
                if (state->swap_pending != nullptr && PySet_Add(state->swap_pending, ref) < 0) {
                    PyErr_Clear();
                }
                PyMutex_Unlock(&state->swap_mutex);
                Py_DECREF(ref);
            }
        }
    }
    else if (state->monitoring_disable != nullptr) {
        return Py_NewRef(state->monitoring_disable);
    }
    Py_RETURN_NONE;
}


// The functions put down by paal_rt_hookless_start, given the entry - all of them inside one stop-the-world, each as
// PyFunction_SetVectorcall would be given it (funcobject.c): its version cleared, so that no specialized call site
// goes on pushing its frame in line, then the entry stored. Returns how many were. (PyFunction_SetVectorcall itself
// stops the world for each function; the store is no benign race - gh-154821.)
static PyObject *
paal_rt_swap_vectorcalls(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *fresh = PySet_New(nullptr);
    if (fresh == nullptr) {
        return nullptr;
    }
    PyMutex_Lock(&state->swap_mutex);
    PyObject *taken = state->swap_pending;
    state->swap_pending = taken != nullptr ? fresh : nullptr;
    PyMutex_Unlock(&state->swap_mutex);
    if (taken == nullptr) {
        Py_DECREF(fresh);
        return PyLong_FromLong(0);
    }
    PyObject *refs = PySequence_List(taken);
    Py_DECREF(taken);
    if (refs == nullptr) {
        return nullptr;
    }
    // the functions still alive, held for the length of the batch
    PyObject *funcs = PyList_New(0);
    if (funcs == nullptr) {
        Py_DECREF(refs);
        return nullptr;
    }
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(refs); i++) {
        PyObject *func = nullptr;
        if (PyWeakref_GetRef(PyList_GET_ITEM(refs, i), &func) == 1) {
            if (PyFunction_Check(func) && PyList_Append(funcs, func) < 0) {
                PyErr_Clear();
            }
            Py_DECREF(func);
        }
        else {
            PyErr_Clear();
        }
    }
    Py_DECREF(refs);

    long swapped = 0;
    Py_ssize_t n = PyList_GET_SIZE(funcs);
    if (n > 0) {
        PyInterpreterState *interp = PyInterpreterState_Get();
        _PyEval_StopTheWorld(interp);
        for (Py_ssize_t i = 0; i < n; i++) {
            PyFunctionObject *f = reinterpret_cast<PyFunctionObject *>(PyList_GET_ITEM(funcs, i));
            if (f->vectorcall != paal_default_function_vectorcall) {
                continue;  // (given one meanwhile - by a program's own PyFunction_SetVectorcall: left as it is)
            }
            if (f->func_version >= FUNC_VERSION_FIRST_VALID) {
                f->func_version = FUNC_VERSION_CLEARED;
            }
            f->vectorcall = paal_vectorcall_entry;
            swapped++;
        }
        _PyEval_StartTheWorld(interp);
    }
    Py_DECREF(funcs);
    return PyLong_FromLong(swapped);
}


static PyObject *
paal_rt_pending_swaps(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyMutex_Lock(&state->swap_mutex);
    Py_ssize_t n = state->swap_pending != nullptr ? PySet_GET_SIZE(state->swap_pending) : 0;
    PyMutex_Unlock(&state->swap_mutex);
    return PyLong_FromSsize_t(n);
}


// A frame a jitted caller just pushed for a direct call (docs/45): the hook's fast path above, entered without the
// hook's indirection (_PyEval_EvalFrame's load of interp->eval_frame and the call through it). Any frame that path
// would not run native - not READY, monitored, the JIT off on this thread, another session - goes through
// _PyEval_EvalFrame, which takes the hook as usual.
// Count a deopt at `off` in the code state's small site table (docs/53): the slot holding `off`, else an empty one
// claimed by compare-exchange (a racing claim of the same offset is seen as the hit it is). Beyond PAAL_DEOPT_SITES
// distinct sites the rest go unrecorded; the counts are relaxed - advisory to the runtime's storm policy, never
// load-bearing.
static void
paal_cs_note_deopt_site(PaalCodeState *code_state, uint32_t off)
{
    for (int i = 0; i < PAAL_DEOPT_SITES; i++) {
        uint32_t cur = _Py_atomic_load_uint32_relaxed(&code_state->deopt_site_off[i]);
        if (cur == UINT32_MAX) {
            if (!_Py_atomic_compare_exchange_uint32(&code_state->deopt_site_off[i], &cur, off) && cur != off) {
                continue;  // another thread claimed this slot for a different site
            }
            cur = off;
        }
        if (cur == off) {
            _Py_atomic_add_uint32(&code_state->deopt_site_n[i], 1);
            return;
        }
    }
}


PyObject *
paal_rt_eval_pushed_frame(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    if (!paal_rt_tls_disabled) {
        PyCodeObject *code = _PyFrame_GetCode(frame);
        PaalRtState *state = nullptr;
        PaalCodeState *code_state = paal_rt_hot_code_state(tstate, code, &state);
        if (code_state != nullptr && paal_cs_status(code_state) == PAAL_CODE_READY &&
                (code_state->run_under_monitoring || !paal_rt_monitoring_active(tstate->interp, code))) {
            PaalJitEntry entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
            if (entry != nullptr) {
                return paal_rt_enter_ready(tstate, frame, state, code, code_state, entry);
            }
        }
    }
    return _PyEval_EvalFrame(tstate, frame, 0);
}


static inline bool
paal_can_fast_varargs(PyCodeObject *code, int total_args)
{
    return (code->co_flags & (CO_OPTIMIZED | CO_VARARGS | CO_VARKEYWORDS)) == (CO_OPTIMIZED | CO_VARARGS) &&
        code->co_kwonlyargcount == 0 && total_args >= code->co_argcount;
}


// CALL from native code (the optimizing tier's, the rote engine's), with the commonest case in one piece (docs/69):
// a plain Python function called with exactly its positional parameters, whose native code the hook would run. That
// was paal_call_py -> paal_call_function_direct -> paal_rt_eval_pushed_frame: three functions, each with its own
// prologue and its own reading of the callee, 319 instructions a call - most of what the rote engine executed that
// ceval does not. Here every test is made once, before anything is touched, and the callee is entered from here.
//
// The conditions are those three functions' own, and nothing is assumed that they check:
//  - the shape: paal_call_function_direct's exact case. A generator's function, a coroutine's, too: its frame is
//    pushed the same, and paal_rt_run_native's first act is to hand it to paal_rt_make_generator - as here;
//  - native code as paal_rt_eval_pushed_frame decides it: this thread not the compiler's, a current code state that
//    is READY and has an entry, monitoring not wanting the code's events;
//  - nothing to count (paal_rt_enter_ready: no tier-up armed, no call statistics);
//  - room: the data stack's (as before the push), the machine stack's and the Python depth's (as
//    paal_rt_run_native's guards - which raise from a frame already pushed; here nothing is pushed until they pass).
// Then paal_call_function_direct's push and paal_rt_run_native's body, in their order. Anything else - and every
// rare turn above - is the general call, untouched.
PyObject *
paal_rt_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
    // A bound method called with nothing in the self slot (docs/70) - what a method read in the plain form and then
    // called is: `check.not_none(x)` with `check` an instance bound by an import, a callback kept in an attribute.
    // ceval's _MAYBE_EXPAND_METHOD (bytecodes.c), as it does it: the method's function and its self take its place in
    // the window, each with a reference of its own, the method's reference is released, and the call is one of a
    // function with a self from here on - on the path below or, failing that, on the general one, which finds the
    // window as ceval's own expansion would have left it. (The window is on the caller's visible stack throughout;
    // the release can run a weakref's callback, and finds it whole.)
    if (Py_TYPE(callable) == &PyMethod_Type && PyStackRef_IsNull(window[1])) {
        PyObject *func = reinterpret_cast<PyMethodObject *>(callable)->im_func;
        if (Py_TYPE(func) == &PyFunction_Type) {
            _PyStackRef method = window[0];
            window[1] = PyStackRef_FromPyObjectNew(reinterpret_cast<PyMethodObject *>(callable)->im_self);
            window[0] = PyStackRef_FromPyObjectNew(func);
            PyStackRef_CLOSE(method);
            callable = func;
        }
    }
    if (Py_TYPE(callable) == &PyFunction_Type && paal_function_is_plain(callable)) {
        PyCodeObject *code = reinterpret_cast<PyCodeObject *>(
            reinterpret_cast<PyFunctionObject *>(callable)->func_code);
        int has_self = !PyStackRef_IsNull(window[1]);
        int total_args = oparg + has_self;
        PaalRtState *state = nullptr;
        PaalCodeState *code_state = nullptr;
        PaalJitEntry entry = nullptr;
        // (the shape and the frame's size are read off the code state, which has them from the code - fixed for its
        // life - and is in hand for everything else)
        // Trailing parameters left to their defaults (docs/70) - `not_none(self, v, msg=None)` called with one
        // argument - are this path's too: ceval's initialize_locals for the one shape, positional arguments only and
        // a default for every parameter not given (func_defaults read as ceval reads it).
        PyObject *defaults = nullptr;
        Py_ssize_t missing = 0;
        bool fast_varargs = false;
        if (!paal_rt_tls_disabled &&
                (code_state = paal_rt_hot_code_state(tstate, code, &state)) != nullptr &&
                (code_state->exact_args == total_args ||
                    (total_args < code_state->exact_args &&
                        (defaults = reinterpret_cast<PyFunctionObject *>(callable)->func_defaults) != nullptr &&
                        (missing = code_state->exact_args - total_args) <= PyTuple_GET_SIZE(defaults)) ||
                    (fast_varargs = paal_can_fast_varargs(code, total_args))) &&
                _PyThreadState_HasStackSpace(tstate, code_state->framesize) &&
                paal_cs_status(code_state) == PAAL_CODE_READY &&
                (code_state->run_under_monitoring || !paal_rt_monitoring_active(tstate->interp, code)) &&
                (entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry))) != nullptr &&
                _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at) == 0 && !state->call_stats &&
                !_Py_MakeRecCheck(tstate) && tstate->py_recursion_remaining > 0) {
            // the callable's reference moves to f_funcobj, each argument's to the callee's local; the window is the
            // callee's from here, so it leaves the caller's visible stack before anything can run
            _PyStackRef *args = window + 2 - has_self;
            PyObject *vargs = nullptr;
            int argcount = code->co_argcount;
            if (fast_varargs) {
                vargs = PyTuple_New(total_args - argcount);
                if (vargs == nullptr) {
                    PyErr_Clear();
                    return paal_helpers_call_py(tstate, caller, window, oparg);
                }
            }
            int init_locals = fast_varargs ? (argcount + 1) : total_args;
            _PyInterpreterFrame *frame = paal_frame_push(
                tstate, window[0], code, code_state->framesize, code_state->nlocalsplus, init_locals, caller);
            if (fast_varargs) {
                for (int i = 0; i < argcount; i++) {
                    frame->localsplus[i] = args[i];
                }
                for (int i = argcount; i < total_args; i++) {
                    PyTuple_SET_ITEM(vargs, i - argcount, PyStackRef_AsPyObjectSteal(args[i]));
                }
                frame->localsplus[argcount] = PyStackRef_FromPyObjectSteal(vargs);
            }
            else {
                for (int i = 0; i < total_args; i++) {
                    frame->localsplus[i] = args[i];
                }
                if (code_state->exact_args != total_args) {
                    Py_ssize_t first = PyTuple_GET_SIZE(defaults) - missing;
                    for (Py_ssize_t i = 0; i < missing; i++) {
                        frame->localsplus[total_args + i] = PyStackRef_FromPyObjectNew(
                            PyTuple_GET_ITEM(defaults, first + i));
                    }
                }
            }
            caller->stackpointer = window;
            if (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) {
                return paal_rt_make_generator(tstate, frame);
            }
            if (!paal_rt_frame_on_thread_bytecode(tstate, frame)) {
                return _PyEval_EvalFrameDefault(tstate, frame, 0);  // (the frame has not started: ceval takes it whole)
            }
            tstate->py_recursion_remaining--;
            frame->previous = tstate->current_frame;
            tstate->current_frame = frame;
            PyObject *result = entry(tstate, frame, code_state, _Py_ThreadId(), paal_frame_bytecode(frame, code));
            paal_rt_leave_recursive_py(tstate);
            if (result == PAAL_DEOPT_SENTINEL) {
                return paal_rt_resume_in_interpreter(tstate, frame, code_state);
            }
            tstate->current_frame = frame->previous;
            paal_rt_clear_and_pop_frame(tstate, frame);
            return result;
        }
    }
    return paal_helpers_call_py(tstate, caller, window, oparg);
}


// Fast direct-entry call for an unpacked virtual *args buffer `vec = [callable, arg0..arg{nargs-1}]` of borrowed
// stackrefs on the C stack (`caller->stackpointer` is already popped below the call window). Does NOT consume `vec`.
PyObject *
paal_rt_call_vec(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *vec, int nargs)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(vec[0]);
    PyObject *self = nullptr;
    if (Py_TYPE(callable) == &PyMethod_Type) {
        PyObject *func = reinterpret_cast<PyMethodObject *>(callable)->im_func;
        if (Py_TYPE(func) == &PyFunction_Type) {
            self = reinterpret_cast<PyMethodObject *>(callable)->im_self;
            callable = func;
        }
    }
    int total_args = nargs + (self != nullptr ? 1 : 0);
    if (Py_TYPE(callable) == &PyFunction_Type && paal_function_is_plain(callable)) {
        PyCodeObject *code = reinterpret_cast<PyCodeObject *>(
            reinterpret_cast<PyFunctionObject *>(callable)->func_code);
        PaalRtState *state = nullptr;
        PaalCodeState *code_state = nullptr;
        PaalJitEntry entry = nullptr;
        PyObject *defaults = nullptr;
        Py_ssize_t missing = 0;
        bool fast_varargs = false;
        if (!paal_rt_tls_disabled &&
                (code_state = paal_rt_hot_code_state(tstate, code, &state)) != nullptr &&
                (code_state->exact_args == total_args ||
                    (total_args < code_state->exact_args &&
                        (defaults = reinterpret_cast<PyFunctionObject *>(callable)->func_defaults) != nullptr &&
                        (missing = code_state->exact_args - total_args) <= PyTuple_GET_SIZE(defaults)) ||
                    (fast_varargs = paal_can_fast_varargs(code, total_args))) &&
                _PyThreadState_HasStackSpace(tstate, code_state->framesize) &&
                paal_cs_status(code_state) == PAAL_CODE_READY &&
                (code_state->run_under_monitoring || !paal_rt_monitoring_active(tstate->interp, code)) &&
                (entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry))) != nullptr &&
                _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at) == 0 && !state->call_stats &&
                !_Py_MakeRecCheck(tstate) && tstate->py_recursion_remaining > 0) {
            PyObject *vargs = nullptr;
            int argcount = code->co_argcount;
            if (fast_varargs) {
                vargs = PyTuple_New(total_args - argcount);
                if (vargs == nullptr) {
                    return nullptr;
                }
            }
            int init_locals = fast_varargs ? (argcount + 1) : total_args;
            _PyInterpreterFrame *frame = paal_frame_push(
                tstate, PyStackRef_FromPyObjectNew(callable), code, code_state->framesize,
                code_state->nlocalsplus, init_locals, caller);
            if (fast_varargs) {
                int dst = 0;
                int vdst = 0;
                if (self != nullptr) {
                    if (dst < argcount) {
                        frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(self);
                    }
                    else {
                        PyTuple_SET_ITEM(vargs, vdst++, Py_NewRef(self));
                    }
                }
                for (int i = 0; i < nargs; i++) {
                    PyObject *a = PyStackRef_AsPyObjectBorrow(vec[i + 1]);
                    if (dst < argcount) {
                        frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(a);
                    }
                    else {
                        PyTuple_SET_ITEM(vargs, vdst++, Py_NewRef(a));
                    }
                }
                frame->localsplus[argcount] = PyStackRef_FromPyObjectSteal(vargs);
            }
            else {
                int dst = 0;
                if (self != nullptr) {
                    frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(self);
                }
                for (int i = 0; i < nargs; i++) {
                    frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(vec[i + 1]));
                }
                if (code_state->exact_args != total_args) {
                    Py_ssize_t first = PyTuple_GET_SIZE(defaults) - missing;
                    for (Py_ssize_t i = 0; i < missing; i++) {
                        frame->localsplus[total_args + i] = PyStackRef_FromPyObjectNew(
                            PyTuple_GET_ITEM(defaults, first + i));
                    }
                }
            }
            if (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) {
                return paal_rt_make_generator(tstate, frame);
            }
            if (!paal_rt_frame_on_thread_bytecode(tstate, frame)) {
                return _PyEval_EvalFrameDefault(tstate, frame, 0);
            }
            tstate->py_recursion_remaining--;
            frame->previous = tstate->current_frame;
            tstate->current_frame = frame;
            PyObject *result = entry(tstate, frame, code_state, _Py_ThreadId(), paal_frame_bytecode(frame, code));
            paal_rt_leave_recursive_py(tstate);
            if (result == PAAL_DEOPT_SENTINEL) {
                return paal_rt_resume_in_interpreter(tstate, frame, code_state);
            }
            tstate->current_frame = frame->previous;
            paal_rt_clear_and_pop_frame(tstate, frame);
            return result;
        }
    }
    PyObject *args_o_buf[12];
    PyObject *strong_callable = Py_NewRef(callable);
    int dst = 0;
    if (self != nullptr) {
        args_o_buf[1 + dst++] = Py_NewRef(self);
    }
    for (int i = 0; i < nargs; i++) {
        args_o_buf[1 + dst++] = Py_NewRef(PyStackRef_AsPyObjectBorrow(vec[i + 1]));
    }
    PyObject *res = PyObject_Vectorcall(
        strong_callable, args_o_buf + 1, static_cast<size_t>(total_args) | PY_VECTORCALL_ARGUMENTS_OFFSET, nullptr);
    for (int i = total_args - 1; i >= 0; i--) {
        Py_DECREF(args_o_buf[1 + i]);
    }
    Py_DECREF(strong_callable);
    return res;
}


// Fast direct-entry CALL_FUNCTION_EX on lent frame window [func, null, callargs, kwargs_or_null].
PyObject *
paal_rt_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window)
{
    PyObject *func = PyStackRef_AsPyObjectBorrow(window[0]);
    PyObject *callargs = PyStackRef_AsPyObjectBorrow(window[2]);
    PyObject *kwargs = PyStackRef_IsNull(window[3]) ? nullptr : PyStackRef_AsPyObjectBorrow(window[3]);
    if (PyTuple_CheckExact(callargs) && PyTuple_GET_SIZE(callargs) <= 8 &&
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
            int nargs = static_cast<int>(PyTuple_GET_SIZE(callargs));
            int total_args = nargs + (self != nullptr ? 1 : 0);
            PaalRtState *state = nullptr;
            PaalCodeState *code_state = nullptr;
            PaalJitEntry entry = nullptr;
            PyObject *defaults = nullptr;
            Py_ssize_t missing = 0;
            bool fast_varargs = false;
            if (!paal_rt_tls_disabled &&
                    (code_state = paal_rt_hot_code_state(tstate, code, &state)) != nullptr &&
                    (code_state->exact_args == total_args ||
                        (total_args < code_state->exact_args &&
                            (defaults = reinterpret_cast<PyFunctionObject *>(target)->func_defaults) != nullptr &&
                            (missing = code_state->exact_args - total_args) <= PyTuple_GET_SIZE(defaults)) ||
                        (fast_varargs = paal_can_fast_varargs(code, total_args))) &&
                    _PyThreadState_HasStackSpace(tstate, code_state->framesize) &&
                    paal_cs_status(code_state) == PAAL_CODE_READY &&
                    (code_state->run_under_monitoring || !paal_rt_monitoring_active(tstate->interp, code)) &&
                    (entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry))) != nullptr &&
                    _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at) == 0 && !state->call_stats &&
                    !_Py_MakeRecCheck(tstate) && tstate->py_recursion_remaining > 0) {
                PyObject *vargs = nullptr;
                int argcount = code->co_argcount;
                if (fast_varargs) {
                    vargs = PyTuple_New(total_args - argcount);
                    if (vargs == nullptr) {
                        PyErr_Clear();
                        return paal_helpers_call_ex(tstate, caller, window);
                    }
                }
                int init_locals = fast_varargs ? (argcount + 1) : total_args;
                _PyInterpreterFrame *frame = paal_frame_push(
                    tstate, PyStackRef_FromPyObjectNew(target), code, code_state->framesize,
                    code_state->nlocalsplus, init_locals, caller);
                if (fast_varargs) {
                    int dst = 0;
                    int vdst = 0;
                    if (self != nullptr) {
                        if (dst < argcount) {
                            frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(self);
                        }
                        else {
                            PyTuple_SET_ITEM(vargs, vdst++, Py_NewRef(self));
                        }
                    }
                    for (int i = 0; i < nargs; i++) {
                        PyObject *a = PyTuple_GET_ITEM(callargs, i);
                        if (dst < argcount) {
                            frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(a);
                        }
                        else {
                            PyTuple_SET_ITEM(vargs, vdst++, Py_NewRef(a));
                        }
                    }
                    frame->localsplus[argcount] = PyStackRef_FromPyObjectSteal(vargs);
                }
                else {
                    int dst = 0;
                    if (self != nullptr) {
                        frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(self);
                    }
                    for (int i = 0; i < nargs; i++) {
                        frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(callargs, i));
                    }
                    if (code_state->exact_args != total_args) {
                        Py_ssize_t first = PyTuple_GET_SIZE(defaults) - missing;
                        for (Py_ssize_t i = 0; i < missing; i++) {
                            frame->localsplus[total_args + i] = PyStackRef_FromPyObjectNew(
                                PyTuple_GET_ITEM(defaults, first + i));
                        }
                    }
                }
                if (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) {
                    return paal_rt_make_generator(tstate, frame);
                }
                if (!paal_rt_frame_on_thread_bytecode(tstate, frame)) {
                    return _PyEval_EvalFrameDefault(tstate, frame, 0);
                }
                tstate->py_recursion_remaining--;
                frame->previous = tstate->current_frame;
                tstate->current_frame = frame;
                PyObject *result = entry(tstate, frame, code_state, _Py_ThreadId(), paal_frame_bytecode(frame, code));
                paal_rt_leave_recursive_py(tstate);
                if (result == PAAL_DEOPT_SENTINEL) {
                    return paal_rt_resume_in_interpreter(tstate, frame, code_state);
                }
                tstate->current_frame = frame->previous;
                paal_rt_clear_and_pop_frame(tstate, frame);
                return result;
            }
        }
    }
    return paal_helpers_call_ex(tstate, caller, window);
}


// A generator resumed from native code (docs/72): FOR_ITER's and SEND's own way to a compiled generator's frame -
// what ceval's FOR_ITER_GEN and SEND_GEN are, and cannot be under a hook. The general way is the type's tp_iternext
// or am_send -> gen_send_ex2 -> _PyEval_EvalFrame -> the hook -> paal_rt_run_native: two hundred instructions around
// the generator's own, where the interpreter resumes one inside its loop. Here, as in paal_rt_call_py, every test is
// made once, before anything is touched; then gen_send_ex2's prologue, paal_rt_run_native's body for a resume, and
// gen_send_ex2's reading of what came back, each as it is there and in that order.
//
// The conditions - a "no" to any is PAAL_GEN_NOT_TAKEN with nothing touched, and the general way's to answer:
//  - the generator is suspended, or made and not yet started (a running or finished one is gen_send_ex2's error or
//    its StopIteration), and is not being sent a value before its first resume (its TypeError). It is read as
//    gen_send_ex2 reads it: a generator resumed by two threads at once is no safer or less safe than it was;
//  - native code as the hook decides it: this thread not the compiler's, a current code state that is READY and has
//    an entry, monitoring not wanting the code's events; nothing to count (no tier-up armed, no call statistics);
//  - nothing pending in the eval breaker: with a signal waiting, this resume is the interpreter's
//    (paal_rt_run_native says why);
//  - room on the machine stack and in the Python depth, and the frame on this thread's copy of the bytecode - or
//    moved to it, which is all paal_rt_frame_on_thread_bytecode changes, and what the hook's path would do next.
//
// `arg` is borrowed: the value sent, or nullptr for a plain __next__ (None is pushed, as gen_send_ex2 pushes it).
// 0: the generator yielded *out. 1: it returned *out - None when it simply ended. -1: it raised. *out is a new
// reference in the first two. The caller holds the generator, as tp_iternext's caller does.
int
paal_rt_gen_resume(PyThreadState *tstate, PyGenObject *gen, PyObject *arg, PyObject **out)
{
    int8_t frame_state = gen->gi_frame_state;
    if (frame_state >= FRAME_EXECUTING || (frame_state == FRAME_CREATED && arg != nullptr && arg != Py_None)) {
        return PAAL_GEN_NOT_TAKEN;
    }
    _PyInterpreterFrame *frame = &gen->gi_iframe;
    PyCodeObject *code = _PyFrame_GetCode(frame);
    PaalRtState *state = nullptr;
    PaalCodeState *code_state = nullptr;
    PaalJitEntry entry = nullptr;
    if (paal_rt_tls_disabled ||
            (code_state = paal_rt_hot_code_state(tstate, code, &state)) == nullptr ||
            paal_cs_status(code_state) != PAAL_CODE_READY ||
            !(code_state->run_under_monitoring || !paal_rt_monitoring_active(tstate->interp, code)) ||
            (entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry))) == nullptr ||
            _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at) != 0 || state->call_stats ||
            (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) != 0 ||
            _Py_MakeRecCheck(tstate) || tstate->py_recursion_remaining <= 0 ||
            !paal_rt_frame_on_thread_bytecode(tstate, frame)) {
        return PAAL_GEN_NOT_TAKEN;
    }

    // gen_send_ex2: the value pushed, the generator's exception state linked in above the thread's, the generator
    // running
    _PyFrame_StackPush(frame, PyStackRef_FromPyObjectNew(arg != nullptr ? arg : Py_None));
    gen->gi_exc_state.previous_item = tstate->exc_info;
    tstate->exc_info = &gen->gi_exc_state;
    gen->gi_frame_state = FRAME_EXECUTING;

    // paal_rt_run_native, for a resume
    _Py_qsbr_quiescent_state(reinterpret_cast<_PyThreadStateImpl *>(tstate)->qsbr);
    tstate->py_recursion_remaining--;
    frame->previous = tstate->current_frame;
    tstate->current_frame = frame;
    PyObject *result = entry(tstate, frame, code_state, _Py_ThreadId(), paal_frame_bytecode(frame, code));
    paal_rt_leave_recursive_py(tstate);
    if (result == PAAL_DEOPT_SENTINEL) {
        result = paal_rt_resume_in_interpreter(tstate, frame, code_state);
    }
    else {
        tstate->current_frame = frame->previous;
        if (reinterpret_cast<uintptr_t>(result) & PAAL_YIELD_TAG) {
            *out = paal_rt_finish_yield_of(tstate, gen, frame, result);
            return 0;
        }
        _PyEval_FrameClearAndPop(tstate, frame);  // (a generator's frame: CPython's own clear_gen_frame)
    }

    // gen_send_ex2 again: a value from a generator still suspended was yielded (the interpreter finished the resume);
    // any other value is what it returned
    *out = result;
    if (result == nullptr) {
        return -1;
    }
    return FRAME_STATE_SUSPENDED(gen->gi_frame_state) ? 0 : 1;
}


// hir: the body of a call spliced into its caller cannot go on in generated code (docs/79) - a guard inside it
// missed, or it came to an instruction the caller's code has no form for. The caller's code then gets the call's
// result another way - the call made after all, or the callee finished by the interpreter (below) - and goes on.
//
// What a wrong bet costs is counted. A body that cannot go on once in a while is the splice working (the first
// use of a lazy value); one that cannot every time is a call made the slow way. Each such ending is counted as a
// leave of the caller's code is (paal_rt_resume_in_interpreter) - though the caller does not leave - at the CALL,
// where `caller`'s instr_ptr is: PAAL_DEOPT_STORM of them and the code is made again, the engine's policy naming
// the CALL, which is then a call.
void
paal_hir_note_resume(PyThreadState *tstate, _PyInterpreterFrame *caller)
{
    PyCodeObject *caller_code = _PyFrame_GetCode(caller);
    PaalRtState *state = nullptr;
    PaalCodeState *caller_state = paal_rt_hot_code_state(tstate, caller_code, &state);
    if (caller_state == nullptr || state == nullptr) {
        return;
    }
    uint64_t deopts = paal_cs_bump(&caller_state->deopts);
    paal_cs_note_deopt_site(
        caller_state,
        static_cast<uint32_t>(
            (caller->instr_ptr - paal_frame_bytecode(caller, caller_code)) * sizeof(_Py_CODEUNIT)));
    if (deopts % PAAL_DEOPT_STORM == 0) {
        paal_rt_enqueue_claimed(state, caller_state, caller_code, -1, true, caller);
    }
}


// ... the callee finished by the interpreter: for a body that has done something that can be seen - a store - so
// that the call cannot simply be made after all. Nothing of the callee was ever a frame; here it becomes one, as
// the interpreter would have it on arriving at the instruction `offset` bytes into its code: `values` are its
// locals - every one, NULL where nothing is bound - then its operand stack, each a reference of the frame's own
// (moved in). The interpreter runs it from there to its end: what the body did before is done once, and the rest
// is the interpreter's. The result is the callee's, or NULL with its exception set - a call's.
PyObject *
paal_hir_finish_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    PyObject *func,
    _PyStackRef *values,
    uint64_t shape)
{
    int nlocals = static_cast<int>(shape & 0xFFFF);
    int nstack = static_cast<int>((shape >> 16) & 0xFFFF);
    int offset = static_cast<int>((shape >> 32) & 0x3FFFFFFF);
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(reinterpret_cast<PyFunctionObject *>(func)->func_code);
    // (bit 62: the way out is not counted - the engine has held this site's ways out against its executions, in
    // code made for that, and kept the splice: docs/81)
    if (!((shape >> 62) & 1)) {
        paal_hir_note_resume(tstate, caller);
    }

    // The frame, by the interpreter's own function for a call's (it takes another chunk of the data stack where
    // this one has no room): the callee's parameters as they now stand are its arguments - the code is one whose
    // arguments are simply its first locals, and all of them are here, so nothing is bound and nothing can be
    // missing - and the rest is filled in after it. It consumes the function's reference and the arguments'.
    int argcount = code->co_argcount;
    _PyInterpreterFrame *frame = _PyEvalFramePushAndInit(
        tstate, PyStackRef_FromPyObjectNew(func), nullptr, values, static_cast<size_t>(argcount), nullptr, caller);
    if (frame == nullptr) {
        for (int i = nlocals + nstack - 1; i >= argcount; i--) {
            PyStackRef_XCLOSE(values[i]);
        }
        return nullptr;
    }
    for (int i = argcount; i < nlocals; i++) {
        frame->localsplus[i] = values[i];
    }
    _PyStackRef *stack = frame->localsplus + code->co_nlocalsplus;
    for (int i = 0; i < nstack; i++) {
        stack[i] = values[nlocals + i];
    }
    frame->stackpointer = stack + nstack;
    frame->instr_ptr = paal_frame_bytecode(frame, code) + offset / static_cast<int>(sizeof(_Py_CODEUNIT));
    if (code->co_nfreevars > 0 && frame->instr_ptr->op.code != COPY_FREE_VARS) {
        // A closure's body (docs/87): its first instruction, COPY_FREE_VARS, puts the function's cells in the
        // frame, and the frame is entered past it - so they are put there here, as that instruction would have.
        PyObject *closure = reinterpret_cast<PyFunctionObject *>(func)->func_closure;
        int first = code->co_nlocalsplus - code->co_nfreevars;
        for (int i = 0; i < code->co_nfreevars; i++) {
            frame->localsplus[first + i] = PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(closure, i));
        }
    }
    // (the interpreter links the frame in and owns it from here: its teardown on return and on an exception)
    return _PyEval_EvalFrameDefault(tstate, frame, 0);
}


// Lazily materialize a spliced callee's physical frame on the thread's data stack before an un-inlined call-out
// (or before finishing a nested spliced chain). `values` holds `nlocals` stackrefs followed by `nstack` stackrefs;
// each non-null entry is duplicated via PyStackRef_FromPyObjectNew so the pushed frame owns its own references.
// Links `frame->previous = prev`, makes `frame` current, and takes one Python recursion-depth slot. Returns nullptr
// with an exception set (RecursionError / MemoryError) on failure, leaving `tstate->current_frame` unchanged.
_PyInterpreterFrame *
paal_hir_push_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *prev,
    PyObject *func,
    _PyStackRef *values,
    uint64_t shape)
{
    int nlocals = static_cast<int>(shape & 0xFFFF);
    int nstack = static_cast<int>((shape >> 16) & 0xFFFF);
    int offset = static_cast<int>((shape >> 32) & 0xFFFFFF);
    int take = static_cast<int>((shape >> 56) & 0xFF);
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(reinterpret_cast<PyFunctionObject *>(func)->func_code);
    _PyInterpreterFrame *frame = nullptr;
    bool borrowed = false;

    if (!_Py_MakeRecCheck(tstate) && tstate->py_recursion_remaining > 0 &&
            _PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        borrowed = true;
        tstate->py_recursion_remaining--;
        frame = reinterpret_cast<_PyInterpreterFrame *>(tstate->datastack_top);
        tstate->datastack_top += code->co_framesize;
        frame->previous = prev;
        frame->f_funcobj = PyStackRef_FromPyObjectBorrow(func);
        frame->f_executable = PyStackRef_FromPyObjectBorrow(reinterpret_cast<PyObject *>(code));
        PyFunctionObject *func_obj = reinterpret_cast<PyFunctionObject *>(func);
        frame->f_builtins = func_obj->func_builtins;
        frame->f_globals = func_obj->func_globals;
        frame->f_locals = nullptr;
        frame->frame_obj = nullptr;
        if (reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index == 0) {
            frame->instr_ptr = _PyCode_CODE(code) + offset / static_cast<int>(sizeof(_Py_CODEUNIT));
            frame->tlbc_index = 0;
        }
        else {
            _PyFrame_InitializeTLBC(tstate, frame, code);
            frame->instr_ptr = paal_frame_bytecode(frame, code) + offset / static_cast<int>(sizeof(_Py_CODEUNIT));
        }
        frame->return_offset = 0;
        frame->owner = FRAME_OWNED_BY_THREAD;
        frame->visited = 0;
        for (int i = 0; i < nlocals; i++) {
            _PyStackRef v = values[i];
            frame->localsplus[i] = PyStackRef_IsNull(v)
                ? PyStackRef_NULL
                : PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
        }
        for (int i = nlocals; i < code->co_nlocalsplus; i++) {
            frame->localsplus[i] = PyStackRef_NULL;
        }
    }
    else {
        if (_Py_EnterRecursiveCallTstate(tstate, "")) {
            return nullptr;
        }
        if (paal_rt_enter_recursive_py(tstate)) {
            paal_rt_leave_recursive_py(tstate);
            return nullptr;
        }
        int argcount = code->co_argcount;
        _PyStackRef small_args[16];
        _PyStackRef *argbuf = small_args;
        if (argcount > 16) {
            argbuf = static_cast<_PyStackRef *>(PyMem_Malloc(sizeof(_PyStackRef) * static_cast<size_t>(argcount)));
            if (argbuf == nullptr) {
                paal_rt_leave_recursive_py(tstate);
                PyErr_NoMemory();
                return nullptr;
            }
        }
        for (int i = 0; i < argcount; i++) {
            _PyStackRef v = i < nlocals ? values[i] : PyStackRef_NULL;
            argbuf[i] = PyStackRef_IsNull(v)
                ? PyStackRef_None
                : PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
        }
        frame = _PyEvalFramePushAndInit(
            tstate, PyStackRef_FromPyObjectNew(func), nullptr, argbuf,
            static_cast<size_t>(argcount), nullptr, prev);
        if (argbuf != small_args) {
            PyMem_Free(argbuf);
        }
        if (frame == nullptr) {
            paal_rt_leave_recursive_py(tstate);
            return nullptr;
        }
        for (int i = 0; i < argcount; i++) {
            if (i >= nlocals || PyStackRef_IsNull(values[i])) {
                PyStackRef_CLEAR(frame->localsplus[i]);
            }
        }
        for (int i = argcount; i < nlocals; i++) {
            _PyStackRef v = values[i];
            frame->localsplus[i] = PyStackRef_IsNull(v)
                ? PyStackRef_NULL
                : PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
        }
    }

    _PyStackRef *stack = frame->localsplus + code->co_nlocalsplus;
    int borrow_end = borrowed ? (nstack - take) : 0;
    for (int i = 0; i < borrow_end; i++) {
        _PyStackRef v = values[nlocals + i];
        stack[i] = PyStackRef_IsNull(v)
            ? PyStackRef_NULL
            : PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
    }
    for (int i = borrow_end; i < nstack; i++) {
        _PyStackRef v = values[nlocals + i];
        stack[i] = PyStackRef_IsNull(v)
            ? PyStackRef_NULL
            : PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
    }
    frame->stackpointer = stack + nstack;
    if (!borrowed) {
        frame->instr_ptr = paal_frame_bytecode(frame, code) + offset / static_cast<int>(sizeof(_Py_CODEUNIT));
    }
    if (code->co_nfreevars > 0 && frame->instr_ptr->op.code != COPY_FREE_VARS) {
        PyObject *closure = reinterpret_cast<PyFunctionObject *>(func)->func_closure;
        int first = code->co_nlocalsplus - code->co_nfreevars;
        for (int i = 0; i < code->co_nfreevars; i++) {
            PyObject *cell = PyTuple_GET_ITEM(closure, i);
            frame->localsplus[first + i] = borrowed
                ? PyStackRef_FromPyObjectBorrow(cell)
                : PyStackRef_FromPyObjectNew(cell);
        }
    }
    frame->previous = prev;
    tstate->current_frame = frame;
    return frame;
}


// Fast-path teardown of a lazily materialized callee frame chain (`callee` down to `caller`, exclusive) after an
// un-inlined call-out succeeded. `flags`: bit 0 = check eval_breaker against `entry_breaker`; bit 1 = check
// `caller->frame_obj`. Returns 0 if every check passed and every callee frame was popped; returns 1 (leaving the
// chain pushed and current) if any frame object was created or the eval breaker moved.
int
paal_hir_leave_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    uintptr_t entry_breaker,
    int flags)
{
    if ((flags & 2) && caller->frame_obj != nullptr) {
        return 1;
    }
    for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
        if (f->frame_obj != nullptr) {
            return 1;
        }
    }
    if ((flags & 1) && _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) != entry_breaker) {
        return 1;
    }
    _PyInterpreterFrame *f = callee;
    while (f != caller) {
        _PyInterpreterFrame *prev = f->previous;
        paal_rt_leave_recursive_py(tstate);
        tstate->current_frame = prev;
        if (reinterpret_cast<PyObject **>(f) > tstate->datastack_chunk->data) {
            tstate->datastack_top = reinterpret_cast<PyObject **>(f);
        }
        else {
            paal_rt_clear_and_pop_frame(tstate, f);
        }
        f = prev;
    }
    return 0;
}


// Cold-path completion of a lazily materialized callee frame chain (`callee` down to `caller`, exclusive) in the
// interpreter: after a call-out raised (`result == nullptr`), after a frame object / eval-breaker event (`result !=
// nullptr`; `PAAL_HIR_NO_RESULT` when the instruction pushes nothing), or when finishing a nested guard miss.
// `pops`: top operand-stack slots of `callee` still holding lent inputs to close & pop before pushing `result`.
// `next_offsets[level]`: byte offset into that level's code to resume at (< 0 leaves instr_ptr unchanged; bit 30
// pushes an extra NULL after `result` for method-form LOAD_ATTR properties). `flags`: bit 0 = service pending
// eval-breaker work while `callee` is still at the CALL offset.
static PyObject *const PAAL_HIR_NO_RESULT = reinterpret_cast<PyObject *>(1);
static constexpr int64_t PAAL_HIR_DISCARD_RESULT = static_cast<int64_t>(1) << 29;
static constexpr int64_t PAAL_HIR_PUSH_NULL = static_cast<int64_t>(1) << 30;
static constexpr int64_t PAAL_HIR_OFFSET_MASK = PAAL_HIR_DISCARD_RESULT - 1;

void
paal_hir_own_pushed(
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee)
{
    // Upgrade any borrowed fast-push slots to owned heap-safe stackrefs so JIT drops can be released before running.
    for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
        f->f_funcobj = PyStackRef_MakeHeapSafe(f->f_funcobj);
        f->f_executable = PyStackRef_MakeHeapSafe(f->f_executable);
        PyCodeObject *fcode = _PyFrame_GetCode(f);
        for (int i = 0; i < fcode->co_nlocalsplus; i++) {
            if (!PyStackRef_IsNull(f->localsplus[i])) {
                f->localsplus[i] = PyStackRef_MakeHeapSafe(f->localsplus[i]);
            }
        }
        _PyStackRef *stk = f->localsplus + fcode->co_nlocalsplus;
        for (_PyStackRef *p = stk; p < f->stackpointer; p++) {
            if (!PyStackRef_IsNull(*p)) {
                *p = PyStackRef_MakeHeapSafe(*p);
            }
        }
    }
}


PyObject *
paal_hir_finish_pushed(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    PyObject *result,
    int pops,
    const int64_t *next_offsets,
    int flags)
{
    paal_hir_own_pushed(caller, callee);
    int stride = (flags & 2) ? 2 : 1;
    if (result != nullptr) {
        if (pops > 0) {
            _PyStackRef *base = callee->stackpointer - pops;
            for (int i = pops - 1; i >= 0; i--) {
                _PyStackRef tmp = base[i];
                base[i] = PyStackRef_NULL;
                PyStackRef_XCLOSE(tmp);
            }
            callee->stackpointer = base;
        }
        if (result != PAAL_HIR_NO_RESULT) {
            *callee->stackpointer++ = PyStackRef_FromPyObjectSteal(result);
        }
        if ((flags & 1) &&
                (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK)) {
            if (_Py_HandlePending(tstate) != 0) {
                result = nullptr;
            }
        }
        if (result != nullptr && next_offsets[0] >= 0) {
            int64_t raw = next_offsets[0];
            if (raw & PAAL_HIR_PUSH_NULL) {
                *callee->stackpointer++ = PyStackRef_NULL;
            }
            int off = static_cast<int>(raw & PAAL_HIR_OFFSET_MASK);
            PyCodeObject *code = _PyFrame_GetCode(callee);
            callee->instr_ptr = paal_frame_bytecode(callee, code) + off / static_cast<int>(sizeof(_Py_CODEUNIT));
        }
    }
    int level = 0;
    _PyInterpreterFrame *f = callee;
    while (f != caller) {
        _PyInterpreterFrame *prev = f->previous;
        int64_t raw = next_offsets[level * stride];
        PyObject *ctor_inst = (flags & 2) ? reinterpret_cast<PyObject *>(next_offsets[level * stride + 1]) : nullptr;
        if (level > 0 && result != nullptr) {
            if (raw & PAAL_HIR_DISCARD_RESULT) {
                Py_DECREF(result);
            }
            else {
                *f->stackpointer++ = PyStackRef_FromPyObjectSteal(result);
                if (raw & PAAL_HIR_PUSH_NULL) {
                    *f->stackpointer++ = PyStackRef_NULL;
                }
            }
            int off = static_cast<int>(raw & PAAL_HIR_OFFSET_MASK);
            PyCodeObject *code = _PyFrame_GetCode(f);
            f->instr_ptr = paal_frame_bytecode(f, code) + off / static_cast<int>(sizeof(_Py_CODEUNIT));
        }
        (void)paal_rt_frame_on_thread_bytecode(tstate, f);
        paal_rt_leave_recursive_py(tstate);
        tstate->current_frame = prev;
        result = _PyEval_EvalFrameDefault(tstate, f, result == nullptr ? 1 : 0);
        if (ctor_inst != nullptr) {
            if (result != nullptr) {
                if (result != Py_None) {
                    PyErr_Format(
                        PyExc_TypeError, "__init__() should return None, not '%.200s'", Py_TYPE(result)->tp_name);
                    Py_DECREF(result);
                    Py_DECREF(ctor_inst);
                    result = nullptr;
                }
                else {
                    Py_DECREF(result);
                    result = ctor_inst;
                }
            }
            else {
                Py_DECREF(ctor_inst);
            }
        }
        f = prev;
        level++;
    }
    return result;
}


// hir's direct entries (docs/80): what one leaves to the runtime. Its frame's native code returned the deopt sentinel:
// the interpreter takes the frame from where it stands and owns it from there - counted as any leave is. Or the
// code returned (a result, or NULL with the exception set): the frame, already unlinked, is cleared and popped.
PyObject *
paal_hir_direct_deopt(PyThreadState *tstate, _PyInterpreterFrame *frame, PaalCodeState *code_state)
{
    return paal_rt_resume_in_interpreter(tstate, frame, code_state);
}

void
paal_hir_direct_leave(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    paal_rt_clear_and_pop_frame(tstate, frame);
}


// hir's FOR_ITER stub (lowering.entries) resumed a generator's compiled code, and it came back with anything but
// a yield: `result` is what it returned - the generator's end -, NULL - it raised -, or the sentinel - its code
// handed the frame to the interpreter, which finishes the resume. paal_rt_gen_resume's ending and paal_for_iter's
// reading of it: the next value where the interpreter's resume yielded one; NULL otherwise, with the generator's
// exception set, or with none - the loop is over, and what the generator returned is dropped as the loop drops the
// StopIteration that would have carried it.
PyObject *
paal_hir_gen_ended(PyThreadState *tstate, PyGenObject *gen, PaalCodeState *code_state, PyObject *result)
{
    _PyInterpreterFrame *frame = &gen->gi_iframe;
    if (result == PAAL_DEOPT_SENTINEL) {
        result = paal_rt_resume_in_interpreter(tstate, frame, code_state);
    }
    else {
        tstate->current_frame = frame->previous;
        _PyEval_FrameClearAndPop(tstate, frame);  // (a generator's frame: CPython's own clear_gen_frame)
    }
    if (result == nullptr || FRAME_STATE_SUSPENDED(gen->gi_frame_state)) {
        return result;
    }
    Py_DECREF(result);
    return nullptr;
}


// hir's SEND stub (lowering.entries) resumed a generator's compiled code and it returned, raised, or deopted:
// finish as paal_rt_gen_resume does (0: yielded *out, 1: returned *out, -1: raised).
int
paal_hir_send_ended(
    PyThreadState *tstate,
    PyGenObject *gen,
    PaalCodeState *code_state,
    PyObject *result,
    PyObject **out)
{
    _PyInterpreterFrame *frame = &gen->gi_iframe;
    if (result == PAAL_DEOPT_SENTINEL) {
        result = paal_rt_resume_in_interpreter(tstate, frame, code_state);
    }
    else {
        tstate->current_frame = frame->previous;
        _PyEval_FrameClearAndPop(tstate, frame);
    }
    *out = result;
    if (result == nullptr) {
        return -1;
    }
    return FRAME_STATE_SUSPENDED(gen->gi_frame_state) ? 0 : 1;
}


PyObject *
paal_rt_eval_pushed_frame_known(PyThreadState *tstate, _PyInterpreterFrame *frame, PaalCodeState *code_state)
{
    if (!paal_rt_tls_disabled) {
        PaalRtState *state = static_cast<PaalRtState *>(_Py_atomic_load_ptr_acquire(&paal_rt_hot_state));
        if (state != nullptr && _Py_atomic_load_ptr_relaxed(&state->interp) == tstate->interp &&
                _Py_atomic_load_uint64_relaxed(&code_state->generation) ==
                    _Py_atomic_load_uint64_relaxed(&state->generation) &&
                paal_cs_status(code_state) == PAAL_CODE_READY) {
            PyCodeObject *code = code_state->code;
            if (code_state->run_under_monitoring || !paal_rt_monitoring_active(tstate->interp, code)) {
                PaalJitEntry entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
                if (entry != nullptr) {
                    return paal_rt_enter_ready(tstate, frame, state, code, code_state, entry);
                }
            }
        }
    }
    return _PyEval_EvalFrame(tstate, frame, 0);
}


PaalRtState *
paal_rt_get_state(PyObject *module)
{
    PaalRtState *state = static_cast<PaalRtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        PyErr_SetString(PyExc_RuntimeError, "paal._rt module state is unavailable");
        return nullptr;
    }

    return state;
}


static const char *
paal_rt_platform()
{
#if defined(__APPLE__) && defined(__MACH__)
    return "darwin";
#elif defined(__linux__)
    return "linux";
#else
    return "unknown";
#endif
}


static const char *
paal_rt_machine()
{
#if defined(__aarch64__) || defined(_M_ARM64)
    return "arm64";
#elif defined(__x86_64__) || defined(_M_X64)
    return "amd64";
#else
    return "unknown";
#endif
}


static bool
paal_rt_supports_execmem()
{
#if (defined(__APPLE__) && defined(__MACH__) && (defined(__aarch64__) || defined(_M_ARM64))) || \
        (defined(__linux__) && defined(__aarch64__))
    return true;
#else
    return false;
#endif
}


static PyObject *
paal_rt_get_build_info(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }

    return Py_BuildValue(
        "{s:s,s:s,s:O,s:s,s:s,s:O,s:s,s:s,s:k}",
        "python_version", Py_GetVersion(),
        "python_platform", Py_GetPlatform(),
        "py_gil_disabled", Py_True,  // always - python.hh refuses to build otherwise
        "platform", paal_rt_platform(),
        "machine", paal_rt_machine(),
        "supports_execmem", paal_rt_supports_execmem() ? Py_True : Py_False,
        "internal_api", "cpython-3.14",
        "pinned_python_version", PAAL_PY_VERSION,
        "pinned_python_hexversion", static_cast<unsigned long>(PAAL_PY_VERSION_HEX));
}


// The PyLongObject memory layout for this build, so the int-unbox fast path can read tag/digit and test compactness by
// baked-in offsets/constants (never hard-coded - free-threaded PyObject_HEAD differs from the default build). A compact
// int has (a->lv_tag | b->lv_tag) < both_compact_limit; its value is (1 - (lv_tag & sign_mask)) * ob_digit[0].
static PyObject *
paal_rt_get_long_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    return Py_BuildValue(
        "{s:n,s:n,s:i,s:i,s:n,s:n}",
        "tag_offset", static_cast<Py_ssize_t>(offsetof(PyLongObject, long_value.lv_tag)),
        "digit_offset", static_cast<Py_ssize_t>(offsetof(PyLongObject, long_value.ob_digit)),
        "sign_mask", static_cast<int>(_PyLong_SIGN_MASK),
        "both_compact_limit", static_cast<int>(2 << _PyLong_NON_SIZE_BITS),
        "compact_value_limit", static_cast<Py_ssize_t>(static_cast<Py_ssize_t>(1) << PyLong_SHIFT),
        "int_type_addr", static_cast<Py_ssize_t>(reinterpret_cast<uintptr_t>(&PyLong_Type)));
}


// PyFloatObject layout for this build: ob_fval (a C double) offset + PyFloat_Type's address, for the float-unbox fast
// path. A float has no "compact" concept - every float unboxes directly (loadd) into an FP register.
static PyObject *
paal_rt_get_float_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    return Py_BuildValue(
        "{s:n,s:n}",
        "fval_offset", static_cast<Py_ssize_t>(offsetof(PyFloatObject, ob_fval)),
        "float_type_addr", static_cast<Py_ssize_t>(reinterpret_cast<uintptr_t>(&PyFloat_Type)));
}


// The bits a generator's native code sets in the value it yields (see paal_rt_finish_yield): (yield, yield from).
// An object's address has its low three bits clear on every platform - and no more than those (docs/57).
static PyObject *
paal_rt_get_yield_tags(PyObject *module, PyObject *Py_UNUSED(args))
{
    static_assert(alignof(PyObject) >= 8, "the yield tags are bits 1 and 2 of an object's address");
    return Py_BuildValue("(KK)", static_cast<unsigned long long>(PAAL_YIELD_TAG),
                         static_cast<unsigned long long>(PAAL_YIELD_FROM_TAG));
}


// The address of the deopt sentinel (see PAAL_DEOPT_SENTINEL) - the generated code returns it to bail to the
// interpreter, and the eval-frame hook recognizes it. Baked into the generated code at compile time.
static PyObject *
paal_rt_get_deopt_sentinel(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    return PyLong_FromVoidPtr(PAAL_DEOPT_SENTINEL);
}


// PyTypeObject layout for the method-call inline cache: tp_version_tag's offset (the runtime guard reads a baked type's
// version and deopts on a mismatch - reassigning a method / changing the MRO bumps it) and the managed-dict flag bit
// (the compile-time resolver only caches methods on dict-less types, where no instance attribute can shadow them).
static PyObject *
paal_rt_get_type_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    return Py_BuildValue(
        "{s:n,s:k,s:k,s:n,s:n,s:k,s:n,s:n}",
        "version_offset", static_cast<Py_ssize_t>(offsetof(PyTypeObject, tp_version_tag)),
        "managed_dict_flag", static_cast<unsigned long>(Py_TPFLAGS_MANAGED_DICT),
        "inline_values_flag", static_cast<unsigned long>(Py_TPFLAGS_INLINE_VALUES),
        "managed_dict_offset", static_cast<Py_ssize_t>(MANAGED_DICT_OFFSET),
        // tp_flags and the bit that says an object is itself a type (docs/52: a class receiver's guards)
        "flags_offset", static_cast<Py_ssize_t>(offsetof(PyTypeObject, tp_flags)),
        "type_subclass_flag", static_cast<unsigned long>(Py_TPFLAGS_TYPE_SUBCLASS),
        // Py_TYPE(o) is o->ob_type - a plain load at this offset (never hard-coded; the free-threaded PyObject_HEAD
        // puts ob_type after the split refcount fields, not at offset 0). Lets the type guard inline the shim call.
        "ob_type_offset", static_cast<Py_ssize_t>(offsetof(PyObject, ob_type)),
        // The _PyStackRef tag bits: PyStackRef_AsPyObjectBorrow(ref) is (PyObject *)(ref.bits & ~Py_TAG_BITS). Baked in
        // so the unbox path inlines that borrow as one AND instead of a shim call (identical op; the shim - and thus
        // every specialized guard already shipping - assumes the operand is not a tagged int, which the suite proves).
        "stackref_tag_bits", static_cast<Py_ssize_t>(Py_TAG_BITS));
}


// Everything the inlined CPython internals (paal/cpy) need to replace the stackref / refcount / frame shims with
// plain loads, stores and compares (docs/38): the free-threaded PyObject header's biased-refcount fields, the
// _PyStackRef tag encoding, and the _PyInterpreterFrame fields the generated code maintains. All baked in at compile
// time - never hard-coded, so a layout change on a pin bump shows up here rather than as a silent miscompile.
static PyObject *
paal_rt_get_object_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *d = PyDict_New();
    if (d == nullptr) {
        return nullptr;
    }
#define PAAL_LAYOUT(name, value) \
    do { \
        PyObject *v_ = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(value)); \
        if (v_ == nullptr || PyDict_SetItemString(d, name, v_) < 0) { \
            Py_XDECREF(v_); \
            Py_DECREF(d); \
            return nullptr; \
        } \
        Py_DECREF(v_); \
    } while (0)
    // PyObject header (free-threaded): ob_tid is the owning thread's _Py_ThreadId(); ob_ref_local is the owner's
    // non-atomic count (UINT32_MAX = immortal); ob_ref_shared is everyone else's (atomic, shifted).
    PAAL_LAYOUT("ob_tid_offset", offsetof(PyObject, ob_tid));
    PAAL_LAYOUT("ob_ref_local_offset", offsetof(PyObject, ob_ref_local));
    PAAL_LAYOUT("ob_ref_shared_offset", offsetof(PyObject, ob_ref_shared));
    PAAL_LAYOUT("ob_gc_bits_offset", offsetof(PyObject, ob_gc_bits));
    PAAL_LAYOUT("ob_type_offset", offsetof(PyObject, ob_type));
    PAAL_LAYOUT("immortal_refcnt_local", _Py_IMMORTAL_REFCNT_LOCAL);
    PAAL_LAYOUT("gc_bits_deferred", _PyGC_BITS_DEFERRED);
    // _PyStackRef: the low tag bit set = deferred/borrowed (closing it is a no-op); NULL is the bare tag.
    PAAL_LAYOUT("stackref_tag_bits", Py_TAG_BITS);
    PAAL_LAYOUT("stackref_tag_deferred", Py_TAG_DEFERRED);
    PAAL_LAYOUT("stackref_null", PyStackRef_NULL.bits);
    PAAL_LAYOUT("stackref_size", sizeof(_PyStackRef));
    // tagged ints (PyStackRef_TagInt: the exception unwinder's `lasti`): i encodes as int_tag + i * int_scale
    PAAL_LAYOUT("stackref_int_tag", PyStackRef_TagInt(0).bits);
    PAAL_LAYOUT("stackref_int_scale", PyStackRef_TagInt(1).bits - PyStackRef_TagInt(0).bits);
    // _PyInterpreterFrame
    PAAL_LAYOUT("frame_localsplus_offset", offsetof(_PyInterpreterFrame, localsplus));
    PAAL_LAYOUT("frame_stackpointer_offset", offsetof(_PyInterpreterFrame, stackpointer));
    PAAL_LAYOUT("frame_instr_ptr_offset", offsetof(_PyInterpreterFrame, instr_ptr));
    PAAL_LAYOUT("frame_funcobj_offset", offsetof(_PyInterpreterFrame, f_funcobj));
    PAAL_LAYOUT("cell_ref_offset", offsetof(PyCellObject, ob_ref));
    PAAL_LAYOUT("frame_frame_obj_offset", offsetof(_PyInterpreterFrame, frame_obj));
    PAAL_LAYOUT("codeunit_size", sizeof(_Py_CODEUNIT));
    // the eval breaker (the back-edge check reads it inline; any of these bits set means pending work)
    PAAL_LAYOUT("tstate_eval_breaker_offset", offsetof(PyThreadState, eval_breaker));
    PAAL_LAYOUT("eval_events_mask", _PY_EVAL_EVENTS_MASK);
    // heap types' shared instance-dict keys, and their version (the method cache's shadowing guard)
    PAAL_LAYOUT("heaptype_cached_keys_offset", offsetof(PyHeapTypeObject, ht_cached_keys));
    PAAL_LAYOUT("dictkeys_version_offset", offsetof(PyDictKeysObject, dk_version));
    // LOAD_GLOBAL's inline cache (docs/42): the frame's globals/builtins, a dict's keys, the exact dict type, and the
    // GC bit that makes a dict free its old keys through QSBR (so a lock-free reader may hold them)
    PAAL_LAYOUT("frame_globals_offset", offsetof(_PyInterpreterFrame, f_globals));
    PAAL_LAYOUT("frame_builtins_offset", offsetof(_PyInterpreterFrame, f_builtins));
    PAAL_LAYOUT("dict_keys_offset", offsetof(PyDictObject, ma_keys));
    PAAL_LAYOUT("dict_type_addr", reinterpret_cast<uintptr_t>(&PyDict_Type));
    PAAL_LAYOUT("bytes_type_addr", reinterpret_cast<uintptr_t>(&PyBytes_Type));
    PAAL_LAYOUT("bytearray_type_addr", reinterpret_cast<uintptr_t>(&PyByteArray_Type));
    PAAL_LAYOUT("dict_used_offset", offsetof(PyDictObject, ma_used));
    PAAL_LAYOUT("set_used_offset", offsetof(PySetObject, used));
    PAAL_LAYOUT("gc_bits_shared", _PyGC_BITS_SHARED);
    // a plain function's code (CALL-site callee feedback and the inlined-call guard, docs/43)
    PAAL_LAYOUT("function_type_addr", reinterpret_cast<uintptr_t>(&PyFunction_Type));
    PAAL_LAYOUT("weakref_type_addr", reinterpret_cast<uintptr_t>(&_PyWeakref_RefType));  // weakref.ref exactly (docs/53)
    PAAL_LAYOUT("builtin_function_type_addr", reinterpret_cast<uintptr_t>(&PyCFunction_Type));
    PAAL_LAYOUT("method_type_addr", reinterpret_cast<uintptr_t>(&PyMethod_Type));
    PAAL_LAYOUT("method_func_offset", offsetof(PyMethodObject, im_func));
    PAAL_LAYOUT("method_self_offset", offsetof(PyMethodObject, im_self));
    // C callables called directly from generated code (docs/54): a builtin function or bound builtin method
    // (PyCFunctionObject), a method descriptor (PyMethodDescrObject), their PyMethodDef's function and flags, and the
    // C-stack soft limit the METH_O / METH_NOARGS shapes check as CPython's CALL_BUILTIN_O does
    PAAL_LAYOUT("method_descr_type_addr", reinterpret_cast<uintptr_t>(&PyMethodDescr_Type));
    PAAL_LAYOUT("cmethod_type_addr", reinterpret_cast<uintptr_t>(&PyCMethod_Type));
    PAAL_LAYOUT("cmethod_class_offset", offsetof(PyCMethodObject, mm_class));
    PAAL_LAYOUT("cfunction_ml_offset", offsetof(PyCFunctionObject, m_ml));
    PAAL_LAYOUT("cfunction_self_offset", offsetof(PyCFunctionObject, m_self));
    PAAL_LAYOUT("method_descr_method_offset", offsetof(PyMethodDescrObject, d_method));
    PAAL_LAYOUT("method_descr_type_offset", offsetof(PyMethodDescrObject, d_common.d_type));
    PAAL_LAYOUT("methoddef_meth_offset", offsetof(PyMethodDef, ml_meth));
    PAAL_LAYOUT("methoddef_flags_offset", offsetof(PyMethodDef, ml_flags));
    PAAL_LAYOUT("tstate_c_stack_soft_limit_offset", offsetof(_PyThreadStateImpl, c_stack_soft_limit));
    PAAL_LAYOUT("meth_o", METH_O);
    PAAL_LAYOUT("meth_noargs", METH_NOARGS);
    PAAL_LAYOUT("meth_fastcall", METH_FASTCALL);
    PAAL_LAYOUT("meth_keywords", METH_KEYWORDS);
    PAAL_LAYOUT("meth_method", METH_METHOD);
    PAAL_LAYOUT("function_code_offset", offsetof(PyFunctionObject, func_code));
    PAAL_LAYOUT("function_globals_offset", offsetof(PyFunctionObject, func_globals));
    PAAL_LAYOUT("function_defaults_offset", offsetof(PyFunctionObject, func_defaults));
    PAAL_LAYOUT("function_kwdefaults_offset", offsetof(PyFunctionObject, func_kwdefaults));
    PAAL_LAYOUT("function_closure_offset", offsetof(PyFunctionObject, func_closure));
    PAAL_LAYOUT("function_builtins_offset", offsetof(PyFunctionObject, func_builtins));
    PAAL_LAYOUT("function_version_offset", offsetof(PyFunctionObject, func_version));
    // a code object's own monitoring - sys.monitoring.set_local_events - which a body spliced into a caller must
    // step aside for, as a frame of its own would (docs/74): the data, and in it the tools by local event
    PAAL_LAYOUT("code_monitoring_offset", offsetof(PyCodeObject, _co_monitoring));
    PAAL_LAYOUT("monitoring_local_tools_offset", offsetof(_PyCoMonitoringData, local_monitors));
    PAAL_LAYOUT("type_type_addr", reinterpret_cast<uintptr_t>(&PyType_Type));
    PAAL_LAYOUT("super_type_addr", reinterpret_cast<uintptr_t>(&PySuper_Type));  // LOAD_SUPER_ATTR's guard (docs/54)
    PAAL_LAYOUT("module_type_addr", reinterpret_cast<uintptr_t>(&PyModule_Type));
    PAAL_LAYOUT("module_dict_offset", offsetof(PyModuleObject, md_dict));
    // FOR_ITER over a list, tuple or range iterator, inline (docs/43)
    PAAL_LAYOUT("listiter_type_addr", reinterpret_cast<uintptr_t>(&PyListIter_Type));
    PAAL_LAYOUT("tupleiter_type_addr", reinterpret_cast<uintptr_t>(&PyTupleIter_Type));
    PAAL_LAYOUT("rangeiter_type_addr", reinterpret_cast<uintptr_t>(&PyRangeIter_Type));
    PAAL_LAYOUT("seqiter_index_offset", offsetof(_PyListIterObject, it_index));
    PAAL_LAYOUT("seqiter_seq_offset", offsetof(_PyListIterObject, it_seq));
    PAAL_LAYOUT("tupleiter_index_offset", offsetof(_PyTupleIterObject, it_index));
    PAAL_LAYOUT("tupleiter_seq_offset", offsetof(_PyTupleIterObject, it_seq));
    PAAL_LAYOUT("rangeiter_start_offset", offsetof(_PyRangeIterObject, start));
    PAAL_LAYOUT("rangeiter_step_offset", offsetof(_PyRangeIterObject, step));
    PAAL_LAYOUT("rangeiter_len_offset", offsetof(_PyRangeIterObject, len));
    PAAL_LAYOUT("var_size_offset", offsetof(PyVarObject, ob_size));
    PAAL_LAYOUT("list_items_offset", offsetof(PyListObject, ob_item));
    PAAL_LAYOUT("tuple_items_offset", offsetof(PyTupleObject, ob_item));
    PAAL_LAYOUT("tuple_type_addr", reinterpret_cast<uintptr_t>(&PyTuple_Type));
    // TO_BOOL's specializations (docs/43)
    PAAL_LAYOUT("bool_type_addr", reinterpret_cast<uintptr_t>(&PyBool_Type));
    PAAL_LAYOUT("none_type_addr", reinterpret_cast<uintptr_t>(Py_TYPE(Py_None)));
    PAAL_LAYOUT("unicode_type_addr", reinterpret_cast<uintptr_t>(&PyUnicode_Type));
    PAAL_LAYOUT("list_type_addr", reinterpret_cast<uintptr_t>(&PyList_Type));
    PAAL_LAYOUT("unicode_length_offset", offsetof(PyASCIIObject, length));
    PAAL_LAYOUT("long_sign_mask", _PyLong_SIGN_MASK);
    PAAL_LAYOUT("long_sign_zero", 1);  // pycore_long.h's SIGN_ZERO (lv_tag's low bits: 0 positive, 1 zero, 2 negative)
    // the statically allocated small ints: LOAD_SMALL_INT's value is a compile-time constant address
    PAAL_LAYOUT("small_int_zero_addr", reinterpret_cast<uintptr_t>(&_PyLong_SMALL_INTS[_PY_NSMALLNEGINTS]));
    PAAL_LAYOUT("small_int_stride", sizeof(_PyLong_SMALL_INTS[0]));
    PAAL_LAYOUT("small_int_neg_count", _PY_NSMALLNEGINTS);
    PAAL_LAYOUT("small_int_pos_count", _PY_NSMALLPOSINTS);
#undef PAAL_LAYOUT
    return d;
}


// What the rote engine (paal/rote) reads of this build beyond get_object_layout: the layout the specialized
// instructions' micro-ops walk - a type's size and dict offset, an instance's inline values, a dict's keys and their
// entries, a function's version - again from offsetof/sizeof against the real headers, never hard-coded.
static PyObject *
paal_rt_get_rote_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *d = PyDict_New();
    if (d == nullptr) {
        return nullptr;
    }
#define PAAL_LAYOUT(name, value) \
    do { \
        PyObject *v_ = PyLong_FromLongLong(static_cast<long long>(value)); \
        if (v_ == nullptr || PyDict_SetItemString(d, name, v_) < 0) { \
            Py_XDECREF(v_); \
            Py_DECREF(d); \
            return nullptr; \
        } \
        Py_DECREF(v_); \
    } while (0)
    // PyTypeObject
    PAAL_LAYOUT("type_basicsize_offset", offsetof(PyTypeObject, tp_basicsize));
    PAAL_LAYOUT("type_dictoffset_offset", offsetof(PyTypeObject, tp_dictoffset));
    PAAL_LAYOUT("type_flags_offset", offsetof(PyTypeObject, tp_flags));
    PAAL_LAYOUT("type_version_offset", offsetof(PyTypeObject, tp_version_tag));
    PAAL_LAYOUT("type_iternext_offset", offsetof(PyTypeObject, tp_iternext));
    PAAL_LAYOUT("type_getattro_offset", offsetof(PyTypeObject, tp_getattro));
    PAAL_LAYOUT("tpflags_managed_dict", Py_TPFLAGS_MANAGED_DICT);
    PAAL_LAYOUT("tpflags_inline_values", Py_TPFLAGS_INLINE_VALUES);
    PAAL_LAYOUT("tpflags_heaptype", Py_TPFLAGS_HEAPTYPE);
    PAAL_LAYOUT("tpflags_method_descriptor", Py_TPFLAGS_METHOD_DESCRIPTOR);
    // an instance's inline values (PyDictValues, placed after the object: _PyObject_InlineValues) and its managed
    // dict pointer (before it: _PyObject_ManagedDictPointer)
    PAAL_LAYOUT("dictvalues_valid_offset", offsetof(PyDictValues, valid));
    PAAL_LAYOUT("dictvalues_values_offset", offsetof(PyDictValues, values));
    PAAL_LAYOUT("managed_dict_offset", MANAGED_DICT_OFFSET);
    // PyDictObject, PyDictKeysObject and its unicode entries (DK_UNICODE_ENTRIES: after dk_indices, which is
    // 1 << dk_log2_index_bytes bytes long)
    PAAL_LAYOUT("dict_keys_offset", offsetof(PyDictObject, ma_keys));
    PAAL_LAYOUT("dict_values_offset", offsetof(PyDictObject, ma_values));
    PAAL_LAYOUT("dict_used_offset", offsetof(PyDictObject, ma_used));
    PAAL_LAYOUT("dictkeys_version_offset", offsetof(PyDictKeysObject, dk_version));
    PAAL_LAYOUT("dictkeys_kind_offset", offsetof(PyDictKeysObject, dk_kind));
    PAAL_LAYOUT("dictkeys_log2_index_bytes_offset", offsetof(PyDictKeysObject, dk_log2_index_bytes));
    PAAL_LAYOUT("dictkeys_nentries_offset", offsetof(PyDictKeysObject, dk_nentries));
    PAAL_LAYOUT("dictkeys_indices_offset", offsetof(PyDictKeysObject, dk_indices));
    PAAL_LAYOUT("dictkeys_kind_unicode", DICT_KEYS_UNICODE);
    PAAL_LAYOUT("dictkeys_kind_split", DICT_KEYS_SPLIT);
    PAAL_LAYOUT("unicode_entry_size", sizeof(PyDictUnicodeEntry));
    PAAL_LAYOUT("unicode_entry_key_offset", offsetof(PyDictUnicodeEntry, me_key));
    PAAL_LAYOUT("unicode_entry_value_offset", offsetof(PyDictUnicodeEntry, me_value));
    PAAL_LAYOUT("heaptype_cached_keys_offset", offsetof(PyHeapTypeObject, ht_cached_keys));
    // PyFunctionObject, PyCodeObject
    PAAL_LAYOUT("function_version_offset", offsetof(PyFunctionObject, func_version));
    // a code object's own monitoring - sys.monitoring.set_local_events - which a body spliced into a caller must
    // step aside for, as a frame of its own would (docs/74): the data, and in it the tools by local event
    PAAL_LAYOUT("code_monitoring_offset", offsetof(PyCodeObject, _co_monitoring));
    PAAL_LAYOUT("monitoring_local_tools_offset", offsetof(_PyCoMonitoringData, local_monitors));
    PAAL_LAYOUT("function_code_offset", offsetof(PyFunctionObject, func_code));
    PAAL_LAYOUT("function_globals_offset", offsetof(PyFunctionObject, func_globals));
    PAAL_LAYOUT("function_builtins_offset", offsetof(PyFunctionObject, func_builtins));
    PAAL_LAYOUT("code_argcount_offset", offsetof(PyCodeObject, co_argcount));
    PAAL_LAYOUT("code_flags_offset", offsetof(PyCodeObject, co_flags));
    PAAL_LAYOUT("code_framesize_offset", offsetof(PyCodeObject, co_framesize));
    // PyListObject, PyTupleObject, the sequence iterators, PyMemberDescr-style slots
    PAAL_LAYOUT("list_items_offset", offsetof(PyListObject, ob_item));
    PAAL_LAYOUT("list_allocated_offset", offsetof(PyListObject, allocated));
    PAAL_LAYOUT("tuple_items_offset", offsetof(PyTupleObject, ob_item));
    PAAL_LAYOUT("var_size_offset", offsetof(PyVarObject, ob_size));
    PAAL_LAYOUT("listiter_seq_offset", offsetof(_PyListIterObject, it_seq));
    PAAL_LAYOUT("listiter_index_offset", offsetof(_PyListIterObject, it_index));
    PAAL_LAYOUT("tupleiter_seq_offset", offsetof(_PyTupleIterObject, it_seq));
    PAAL_LAYOUT("tupleiter_index_offset", offsetof(_PyTupleIterObject, it_index));
    PAAL_LAYOUT("rangeiter_start_offset", offsetof(_PyRangeIterObject, start));
    PAAL_LAYOUT("rangeiter_step_offset", offsetof(_PyRangeIterObject, step));
    PAAL_LAYOUT("rangeiter_len_offset", offsetof(_PyRangeIterObject, len));
    // the module object's dict; a builtin's and a method descriptor's PyMethodDef
    PAAL_LAYOUT("module_dict_offset", offsetof(PyModuleObject, md_dict));
    PAAL_LAYOUT("cfunction_ml_offset", offsetof(PyCFunctionObject, m_ml));
    PAAL_LAYOUT("cfunction_self_offset", offsetof(PyCFunctionObject, m_self));
    PAAL_LAYOUT("method_descr_method_offset", offsetof(PyMethodDescrObject, d_method));
    PAAL_LAYOUT("method_descr_type_offset", offsetof(PyMethodDescrObject, d_common.d_type));
    PAAL_LAYOUT("methoddef_meth_offset", offsetof(PyMethodDef, ml_meth));
    PAAL_LAYOUT("methoddef_flags_offset", offsetof(PyMethodDef, ml_flags));
    PAAL_LAYOUT("member_descr_member_offset", offsetof(PyMemberDescrObject, d_member));
    // the thread state and the frame
    PAAL_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    PAAL_LAYOUT("tstate_py_recursion_remaining_offset", offsetof(PyThreadState, py_recursion_remaining));
    PAAL_LAYOUT("tstate_c_stack_soft_limit_offset", offsetof(_PyThreadStateImpl, c_stack_soft_limit));
    PAAL_LAYOUT("frame_funcobj_offset", offsetof(_PyInterpreterFrame, f_funcobj));
    PAAL_LAYOUT("frame_globals_offset", offsetof(_PyInterpreterFrame, f_globals));
    PAAL_LAYOUT("frame_builtins_offset", offsetof(_PyInterpreterFrame, f_builtins));
    // the adaptive counter (pycore_backoff.h): value in the high bits, backoff in the low BACKOFF_BITS; a counter
    // below UNREACHABLE_BACKOFF has run out, one equal to it never does
    PAAL_LAYOUT("backoff_bits", BACKOFF_BITS);
    PAAL_LAYOUT("unreachable_backoff", UNREACHABLE_BACKOFF);
    PAAL_LAYOUT("max_backoff", MAX_BACKOFF);
    PAAL_LAYOUT("adaptive_warmup_backoff", ADAPTIVE_WARMUP_BACKOFF);
    // the code state's recompile fuse (rt.hh): the generated code arms it where it hands a frame to the interpreter
    PAAL_LAYOUT("code_state_native_calls_offset", offsetof(PaalCodeState, native_calls));
    PAAL_LAYOUT("code_state_tier_up_at_offset", offsetof(PaalCodeState, tier_up_at));
    // unicode: the state byte(s) a compact-ASCII check reads, and the latin-1 singletons
    PAAL_LAYOUT("unicode_length_offset", offsetof(PyASCIIObject, length));
    PAAL_LAYOUT("ascii_object_size", sizeof(PyASCIIObject));
    // calls
    PAAL_LAYOUT("type_vectorcall_offset", offsetof(PyTypeObject, tp_vectorcall));
    PAAL_LAYOUT("tpflags_type_subclass", Py_TPFLAGS_TYPE_SUBCLASS);
    PAAL_LAYOUT("tpflags_list_subclass", Py_TPFLAGS_LIST_SUBCLASS);
    PAAL_LAYOUT("interp_callable_len_offset", offsetof(PyInterpreterState, callable_cache.len));
    PAAL_LAYOUT("interp_callable_isinstance_offset", offsetof(PyInterpreterState, callable_cache.isinstance));
    PAAL_LAYOUT("interp_callable_list_append_offset", offsetof(PyInterpreterState, callable_cache.list_append));
    // attributes and globals: the frame's code object (a stackref: _PyFrame_GetCode) and its names (FRAME_CO_NAMES).
    // (PyType_Check's flag is tpflags_type_subclass, above.)
    PAAL_LAYOUT("frame_executable_offset", offsetof(_PyInterpreterFrame, f_executable));
    PAAL_LAYOUT("code_names_offset", offsetof(PyCodeObject, co_names));
    // data operations
    // an int's tag (pycore_long.h): _PyLong_IsNonNegativeCompact looks past the immortality bit
    PAAL_LAYOUT("long_immortality_bit_mask", IMMORTALITY_BIT_MASK);
    PAAL_LAYOUT("long_non_size_bits", NON_SIZE_BITS);
    // a list's item array (listobject.c's _PyListArray, in no header): its capacity is the word before the items
    PAAL_LAYOUT("list_array_allocated_offset", -static_cast<long long>(sizeof(Py_ssize_t)));
    PAAL_LAYOUT("set_type_addr", reinterpret_cast<uintptr_t>(&PySet_Type));
    PAAL_LAYOUT("frozenset_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenSet_Type));
    PAAL_LAYOUT("slice_type_addr", reinterpret_cast<uintptr_t>(&PySlice_Type));
    // the empty str, and the one-character strs of the ASCII range (_Py_SINGLETON(strings).ascii)
    PAAL_LAYOUT("empty_str_addr", reinterpret_cast<uintptr_t>(&_Py_STR(empty)));
    PAAL_LAYOUT("ascii_strings_addr", reinterpret_cast<uintptr_t>(&_Py_SINGLETON(strings).ascii[0]));
    PAAL_LAYOUT("ascii_strings_stride", sizeof(_Py_SINGLETON(strings).ascii[0]));
    PAAL_LAYOUT("ascii_strings_count", Py_ARRAY_LENGTH(_Py_SINGLETON(strings).ascii));
    // BINARY_OP_EXTEND's descriptor (pycore_code.h): the guard and the action its cache entry points to
    PAAL_LAYOUT("binaryop_descr_guard_offset", offsetof(_PyBinaryOpSpecializationDescr, guard));
    PAAL_LAYOUT("binaryop_descr_action_offset", offsetof(_PyBinaryOpSpecializationDescr, action));
#undef PAAL_LAYOUT
    return d;
}


// Every copy of a code object's bytecode: the code object's own (co_code_adaptive), then each thread's (co_tlbc) -
// as bytes, read while their threads may be specializing them (a reader gets some mix of before and after, which is
// all the rote engine's snapshot asks: it decides what to compile a fast path for, not what the fast path trusts).
static PyObject *
paal_rt_get_bytecode_copies(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *co = reinterpret_cast<PyCodeObject *>(arg);
    Py_ssize_t nbytes = Py_SIZE(co) * static_cast<Py_ssize_t>(sizeof(_Py_CODEUNIT));
    PyObject *copies = PyList_New(0);
    if (copies == nullptr) {
        return nullptr;
    }
    // (sized before anything is read of them: no allocation, so no pause, between loading the array and its entries)
    Py_ssize_t n = 1;
#ifdef Py_GIL_DISABLED
    _PyCodeArray *tlbc = static_cast<_PyCodeArray *>(_Py_atomic_load_ptr_acquire(&co->co_tlbc));
    if (tlbc != nullptr) {
        n = tlbc->size;
    }
#endif
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *b = PyBytes_FromStringAndSize(nullptr, nbytes);
        if (b == nullptr || PyList_Append(copies, b) < 0) {
            Py_XDECREF(b);
            Py_DECREF(copies);
            return nullptr;
        }
        Py_DECREF(b);
    }
    Py_ssize_t filled = 0;
    memcpy(PyBytes_AS_STRING(PyList_GET_ITEM(copies, filled++)), co->co_code_adaptive, static_cast<size_t>(nbytes));
#ifdef Py_GIL_DISABLED
    // (the array as it is now: replaced, not grown in place - the old one freed only once every thread has passed a
    // quiescent state, which this one does not between here and the last copy)
    tlbc = static_cast<_PyCodeArray *>(_Py_atomic_load_ptr_acquire(&co->co_tlbc));
    for (Py_ssize_t i = 1; tlbc != nullptr && i < tlbc->size && filled < n; i++) {
        char *entry = static_cast<char *>(_Py_atomic_load_ptr_acquire(&tlbc->entries[i]));
        if (entry != nullptr) {
            memcpy(PyBytes_AS_STRING(PyList_GET_ITEM(copies, filled++)), entry, static_cast<size_t>(nbytes));
        }
    }
#endif
    if (PyList_SetSlice(copies, filled, n, nullptr) < 0) {  // (the copies not there, or not there any more)
        Py_DECREF(copies);
        return nullptr;
    }
    return copies;
}


// Whether `type` resolves attributes with the generic machinery (tp_getattro == PyObject_GenericGetAttr) - the
// precondition of every attribute/method cache, exactly as specialize.c tests it. A __getattr__ hook or a
// __getattribute__ override installs a slot function instead; a builtin listing a plain slot wrapper does not.
static PyObject *
paal_rt_has_generic_getattr(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a type");
        return nullptr;
    }
    return PyBool_FromLong(reinterpret_cast<PyTypeObject *>(arg)->tp_getattro == PyObject_GenericGetAttr);
}


// Plan an attribute inline cache for `type.name` read off instances (docs/39): CPython's own LOAD_ATTR_INSTANCE_VALUE,
// whose guards the generated code repeats exactly - the type's version tag, the instance's inline values still valid,
// the value slot non-NULL. Returns (version, value_offset, valid_offset) - byte offsets from the instance - or None
// when the shape is not that one. Mirrors specialize.c's ABSENT case: generic getattr, no class attribute of that name
// anywhere in the MRO (so no descriptor can intervene), inline values, and the name present in the type's shared keys
// (its slot index is then fixed for the life of those keys; replacing them changes the version). The version is read
// before and after the lookup and must not have moved, so the absence it vouches for is the one we observed.
static PyObject *
paal_rt_plan_instance_attr(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_instance_attr", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) ||
            type->tp_getattro != PyObject_GenericGetAttr ||
            !(type->tp_flags & Py_TPFLAGS_HEAPTYPE) ||
            !(type->tp_flags & Py_TPFLAGS_INLINE_VALUES) ||
            !(type->tp_flags & Py_TPFLAGS_MANAGED_DICT)) {
        Py_RETURN_NONE;
    }
    if (!PyUnstable_Type_AssignVersionTag(type)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag);
    PyObject *cls_attr = _PyType_LookupRef(type, name);
    if (cls_attr != nullptr) {
        // CPython's classify_descriptor (specialize.c): a data descriptor - property, member, getset, anything with
        // __set__ - wins over an instance value, and a descriptor whose own type is mutable could become one without
        // this type's version moving: not this shape. Anything else - a method, a classmethod, a plain class default
        // (`_state: State = State.NEW`) - an instance value of the name shadows (the specializer's `shadow` case,
        // docs/52), and the value slot being set is this plan's guard: an instance without it misses to the generic
        // getattr, which finds the class attribute.
        PyTypeObject *dt = Py_TYPE(cls_attr);
        if (dt->tp_descr_set != nullptr) {
            Py_DECREF(cls_attr);
            Py_RETURN_NONE;
        }
        if (!(dt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) && !PyUnstable_Type_AssignVersionTag(dt)) {
            Py_DECREF(cls_attr);
            Py_RETURN_NONE;
        }
        // The default rides along (docs/52). A plain value (no __get__) is the read's answer for an instance without
        // the attribute, so the generated code pushes it when the slot is empty instead of taking the generic path
        // (`_invalidated = False`, set on a few instances). A default whose own type is mutable (an enum member:
        // `_state: State = State.NEW`) could gain a __set__ with no change to this type's version, so the plan
        // carries that type's version for the generated code to guard as well (CPython gives these up as MUTABLE).
    }
    if (PyErr_Occurred()) {
        Py_XDECREF(cls_attr);
        return nullptr;
    }
    if (version == 0 || FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag) != version) {
        Py_XDECREF(cls_attr);
        Py_RETURN_NONE;
    }

    PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
    if (keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
        Py_XDECREF(cls_attr);
        Py_RETURN_NONE;
    }
    Py_ssize_t index = -1;
    PyMutex_Lock(&keys->dk_mutex);
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
        if (entries[i].me_key == name) {  // attribute names are interned; a miss just means no cache
            index = i;
            break;
        }
    }
    PyMutex_Unlock(&keys->dk_mutex);
    if (index < 0) {
        Py_XDECREF(cls_attr);
        Py_RETURN_NONE;
    }

    Py_ssize_t values_base = type->tp_basicsize;  // _PyObject_InlineValues(obj) == (char *)obj + tp_basicsize
    Py_ssize_t value_offset = values_base + static_cast<Py_ssize_t>(offsetof(PyDictValues, values))
        + index * static_cast<Py_ssize_t>(sizeof(PyObject *));
    Py_ssize_t valid_offset = values_base + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid));
    if (cls_attr != nullptr) {
        PyTypeObject *dt = Py_TYPE(cls_attr);
        unsigned int dversion = (dt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) ? 0 : FT_ATOMIC_LOAD_UINT_RELAXED(dt->tp_version_tag);
        if (!(dt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) && dversion == 0) {
            Py_DECREF(cls_attr);
            Py_RETURN_NONE;
        }
        int fallback = dt->tp_descr_get == nullptr;  // a plain value: pushed as-is for an instance without the slot
        return Py_BuildValue("(InnNIi)", version, value_offset, valid_offset, cls_attr, dversion, fallback);
    }
    return Py_BuildValue("(Inn)", version, value_offset, valid_offset);
}


// Plan a LOAD_ATTR (plain form) on a class receiver (docs/52) - CPython's LOAD_ATTR_CLASS, and _WITH_METACLASS_CHECK
// when the metaclass is mutable: the metaclass resolves names as `type` does and has no data descriptor of the name,
// and the attribute on the class is a plain function or a non-descriptor (a nested class, a constant, an enum
// member). Where CPython gives up on an attribute whose own type is mutable - an enum member, a nested enum class -
// that type's version is returned for the generated code to guard. Returns (version, meta_version or 0, value,
// value_type_version or 0) or None.
static PyObject *
paal_rt_plan_class_attr(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *cls_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_class_attr", &PyType_Type, &cls_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *cls = reinterpret_cast<PyTypeObject *>(cls_obj);
    PyTypeObject *meta = Py_TYPE(cls);
    if (!PyUnicode_CheckExact(name) || meta->tp_getattro != PyType_Type.tp_getattro) {
        Py_RETURN_NONE;
    }
    if (!PyUnstable_Type_AssignVersionTag(cls) || !PyUnstable_Type_AssignVersionTag(meta)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(cls->tp_version_tag);
    unsigned int meta_version = FT_ATOMIC_LOAD_UINT_RELAXED(meta->tp_version_tag);
    PyObject *metadescr = _PyType_LookupRef(meta, name);
    if (metadescr != nullptr) {
        PyTypeObject *mt = Py_TYPE(metadescr);
        bool harmless = (mt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) != 0 && mt->tp_descr_set == nullptr;
        Py_DECREF(metadescr);
        if (!harmless) {
            Py_RETURN_NONE;  // a data descriptor on the metaclass (or one that could become one) wins over the class
        }
    }
    else if (PyErr_Occurred()) {
        return nullptr;
    }
    PyObject *value = _PyType_LookupRef(cls, name);
    if (value == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    PyTypeObject *vt = Py_TYPE(value);
    bool plain = vt->tp_descr_get == nullptr && vt->tp_descr_set == nullptr;
    bool function = vt == &PyFunction_Type;  // a method read on its class is the function itself
    if (!(plain || function) || version == 0 || meta_version == 0 ||
            FT_ATOMIC_LOAD_UINT_RELAXED(cls->tp_version_tag) != version ||
            FT_ATOMIC_LOAD_UINT_RELAXED(meta->tp_version_tag) != meta_version) {
        Py_DECREF(value);
        Py_RETURN_NONE;
    }
    unsigned int vversion = 0;
    if (!(vt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE)) {
        if (!PyUnstable_Type_AssignVersionTag(vt)) {
            Py_DECREF(value);
            Py_RETURN_NONE;
        }
        vversion = FT_ATOMIC_LOAD_UINT_RELAXED(vt->tp_version_tag);
        if (vversion == 0) {
            Py_DECREF(value);
            Py_RETURN_NONE;
        }
    }
    if (meta->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) {
        meta_version = 0;  // `type` itself: nothing to re-check
    }
    return Py_BuildValue("(IINI)", version, meta_version, value, vversion);
}


// Plan a STORE_ATTR for `type.name` (docs/43), as specialize.c's _Py_Specialize_StoreAttr does: generic setattr, and
// either the name in no class of the MRO with the instances' inline values holding it at a shared-keys index
// (STORE_ATTR_INSTANCE_VALUE: ("values", version, offset)) or the name resolving to a writable object member of a base
// (STORE_ATTR_SLOT: ("slot", version, offset)). The version is read before and after the lookups and must not move.
static PyObject *
paal_rt_plan_store_attr(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_store_attr", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) || type->tp_setattro != PyObject_GenericSetAttr ||
            !(type->tp_flags & Py_TPFLAGS_HEAPTYPE)) {
        Py_RETURN_NONE;
    }
    if (!PyUnstable_Type_AssignVersionTag(type)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag);
    PyObject *descr = _PyType_LookupRef(type, name);
    if (descr == nullptr && PyErr_Occurred()) {
        return nullptr;
    }
    const char *kind = nullptr;
    Py_ssize_t offset = -1;
    bool plain_class_attr = false;
    if (descr != nullptr) {
        if (Py_TYPE(descr) == &PyMemberDescr_Type) {
            PyMemberDescrObject *member = reinterpret_cast<PyMemberDescrObject *>(descr);
            PyMemberDef *dmem = member->d_member;
            if (dmem->type == Py_T_OBJECT_EX && !(dmem->flags & Py_READONLY) && dmem->offset > 0 &&
                    PyType_IsSubtype(type, member->d_common.d_type)) {
                kind = "slot";
                offset = dmem->offset;
            }
        }
        else if (Py_TYPE(descr)->tp_descr_set == nullptr) {
            // a plain value on the class (`_state = State.NEW`, a default) or a non-data descriptor (docs/54): nothing
            // of it intercepts a store - PyObject_GenericSetAttr stores into the instance - so the instance-value
            // plan holds, pinned by the type's version (a __set__ arriving later moves it). specialize.c refuses this
            // case (SPEC_FAIL_ATTR_NON_DESCRIPTOR); its guards are the same, and the program's style is this.
            plain_class_attr = true;
        }
        Py_DECREF(descr);
    }
    if (kind == nullptr && (descr == nullptr || plain_class_attr) &&
            (type->tp_flags & Py_TPFLAGS_INLINE_VALUES) && (type->tp_flags & Py_TPFLAGS_MANAGED_DICT)) {
        PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
        if (keys != nullptr && keys->dk_kind == DICT_KEYS_SPLIT) {
            Py_ssize_t index = -1;
            PyMutex_Lock(&keys->dk_mutex);
            PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
            for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
                if (entries[i].me_key == name) {  // attribute names are interned; a miss just means no plan
                    index = i;
                    break;
                }
            }
            PyMutex_Unlock(&keys->dk_mutex);
            if (index >= 0) {
                kind = "values";
                offset = type->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, values)) +
                    index * static_cast<Py_ssize_t>(sizeof(PyObject *));
            }
        }
    }
    if (kind == nullptr || version == 0 || FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag) != version) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(sIn)", kind, version, offset);
}


// The types the generated code noted as it recorded them (docs/63; helpers.cc): the live type noted at an address, or
// None - never noted, or gone. What a feedback readout resolves a recorded type pointer with: it never dereferences
// one, and nothing is searched for.
static PyObject *
paal_rt_noted_type(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    void *addr = PyLong_AsVoidPtr(arg);
    if (addr == nullptr && PyErr_Occurred()) {
        return nullptr;
    }
    PyObject *type = paal_noted_type(reinterpret_cast<uintptr_t>(addr));
    if (type == nullptr) {
        Py_RETURN_NONE;
    }
    return type;
}


// Note a type as the generated code does when it first records one (the tests' and tools' way in).
static PyObject *
paal_rt_note_type(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a type");
        return nullptr;
    }
    paal_feedback_note_type(arg);
    Py_RETURN_NONE;
}


// The compile thread's upkeep of the noted types: weak references made for those noted since, the strong ones dropped.
static PyObject *
paal_rt_settle_noted_types(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    paal_noted_types_settle();
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_noted_types_count(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    return PyLong_FromSize_t(paal_noted_types_count());
}


// A dataclass field's store into a fresh instance, as PyObject_GenericSetAttr would make it (docs/45): a writable object
// member (a __slots__ field: ("slot", version, offset)), or - no data descriptor on the name - the instances' inline
// values at the name's shared-keys index (("values", version, offset)); `via_object_setattr` (a frozen class's
// object.__setattr__) also needs object.__setattr__'s hackcheck to pass plainly. The version taken before the lookups
// and re-checked after; None for anything else.
static PyObject *
paal_rt_plan_field_store(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    int via_object_setattr;
    if (!PyArg_ParseTuple(args, "O!Up:plan_field_store", &PyType_Type, &type_obj, &name, &via_object_setattr)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) || !(type->tp_flags & Py_TPFLAGS_HEAPTYPE) ||
            (via_object_setattr ? !paal_object_setattr_plain(type) : type->tp_setattro != PyObject_GenericSetAttr) ||
            !PyUnstable_Type_AssignVersionTag(type)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag);
    PyObject *descr = _PyType_LookupRef(type, name);
    if (descr == nullptr && PyErr_Occurred()) {
        return nullptr;
    }
    const char *kind = nullptr;
    Py_ssize_t offset = -1;
    if (descr != nullptr && Py_TYPE(descr) == &PyMemberDescr_Type) {
        PyMemberDescrObject *member = reinterpret_cast<PyMemberDescrObject *>(descr);
        PyMemberDef *dmem = member->d_member;
        if ((dmem->type == Py_T_OBJECT_EX || dmem->type == _Py_T_OBJECT) && !(dmem->flags & Py_READONLY) &&
                !(dmem->flags & Py_AUDIT_READ) && dmem->offset > 0 && PyType_IsSubtype(type, member->d_common.d_type)) {
            kind = "slot";
            offset = dmem->offset;
        }
    } else if ((descr == nullptr || Py_TYPE(descr)->tp_descr_set == nullptr) &&
               (type->tp_flags & Py_TPFLAGS_INLINE_VALUES) && (type->tp_flags & Py_TPFLAGS_MANAGED_DICT)) {
        PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
        if (keys != nullptr && keys->dk_kind == DICT_KEYS_SPLIT) {
            Py_ssize_t index = -1;
            PyMutex_Lock(&keys->dk_mutex);
            PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
            for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
                if (entries[i].me_key == name) {
                    index = i;
                    break;
                }
            }
            PyMutex_Unlock(&keys->dk_mutex);
            if (index >= 0) {
                kind = "values";
                offset = type->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, values)) +
                    index * static_cast<Py_ssize_t>(sizeof(PyObject *));
            }
        }
    }
    Py_XDECREF(descr);
    if (kind == nullptr || version == 0 || FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag) != version) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(sIn)", kind, version, offset);
}


// The getter of the `__dict__` attribute every class with a dict of its instances' has (typeobject.c's subtype_dict,
// static there): read off a class made for the purpose, once.
static getter paal_instance_dict_getter = nullptr;

static int
paal_rt_find_instance_dict_getter(void)
{
    if (paal_instance_dict_getter != nullptr) {
        return 0;
    }
    PyObject *probe = PyObject_CallFunction(
        reinterpret_cast<PyObject *>(&PyType_Type), "s(O){}", "_paal_dict_probe", &PyBaseObject_Type);
    if (probe == nullptr) {
        return -1;
    }
    PyObject *descr = _PyType_LookupRef(reinterpret_cast<PyTypeObject *>(probe), &_Py_ID(__dict__));
    if (descr != nullptr && Py_TYPE(descr) == &PyGetSetDescr_Type) {
        paal_instance_dict_getter = reinterpret_cast<PyGetSetDescrObject *>(descr)->d_getset->get;
    }
    Py_XDECREF(descr);
    Py_DECREF(probe);
    return PyErr_Occurred() ? -1 : 0;
}


// `obj.__dict__[name]` for instances of `type` (docs/87): the instance's own value of the name, whatever the class has
// of it - how a property that shadows its field reads the field. (version, value_offset, valid_offset), as
// plan_instance_attr's, or None: the type's attribute reads are the generic ones, its `__dict__` is the one every
// class has (so reading it gives the instance's own dict, and nothing else runs), its instances keep their values
// inline, and the name has a place among the shared keys. An instance whose values are no longer inline, or that
// has no value of the name, is the generated code's to leave for: the interpreter makes the dict, or raises KeyError.
static PyObject *
paal_rt_plan_own_value(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_own_value", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    if (paal_rt_find_instance_dict_getter() < 0) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) || paal_instance_dict_getter == nullptr ||
            type->tp_getattro != PyObject_GenericGetAttr ||
            !(type->tp_flags & Py_TPFLAGS_HEAPTYPE) ||
            !(type->tp_flags & Py_TPFLAGS_INLINE_VALUES) ||
            !(type->tp_flags & Py_TPFLAGS_MANAGED_DICT) ||
            !PyUnstable_Type_AssignVersionTag(type)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag);
    PyObject *descr = _PyType_LookupRef(type, &_Py_ID(__dict__));
    if (descr == nullptr && PyErr_Occurred()) {
        return nullptr;
    }
    bool own_dict = descr != nullptr && Py_TYPE(descr) == &PyGetSetDescr_Type &&
        reinterpret_cast<PyGetSetDescrObject *>(descr)->d_getset->get == paal_instance_dict_getter;
    Py_XDECREF(descr);
    PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
    if (!own_dict || keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
        Py_RETURN_NONE;
    }
    Py_ssize_t index = -1;
    PyMutex_Lock(&keys->dk_mutex);
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
        if (entries[i].me_key == name) {  // (attribute names are interned; a miss just means no plan)
            index = i;
            break;
        }
    }
    PyMutex_Unlock(&keys->dk_mutex);
    if (index < 0 || version == 0 || FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag) != version) {
        Py_RETURN_NONE;
    }
    Py_ssize_t values_base = type->tp_basicsize;
    return Py_BuildValue(
        "(Inn)", version,
        values_base + static_cast<Py_ssize_t>(offsetof(PyDictValues, values)) +
            index * static_cast<Py_ssize_t>(sizeof(PyObject *)),
        values_base + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid)));
}


vectorcallfunc paal_default_function_vectorcall = nullptr;

// The vectorcall a function is made with: read off one made here, of an empty code object (see rt.hh).
static int
paal_rt_find_default_function_vectorcall(void)
{
    if (paal_default_function_vectorcall != nullptr) {
        return 0;
    }
    PyCodeObject *code = PyCode_NewEmpty("<paal>", "<paal>", 1);
    if (code == nullptr) {
        return -1;
    }
    PyObject *globals = PyDict_New();
    PyObject *func = globals != nullptr ? PyFunction_New(reinterpret_cast<PyObject *>(code), globals) : nullptr;
    Py_XDECREF(globals);
    Py_DECREF(code);
    if (func == nullptr) {
        return -1;
    }
    paal_default_function_vectorcall = reinterpret_cast<PyFunctionObject *>(func)->vectorcall;
    Py_DECREF(func);
    return 0;
}


// The version a spliced body's guard compares a function's with (docs/74): the one MAKE_FUNCTION gives every function
// made from this code object, and that any change to the function - its code, its defaults, its closure, its
// vectorcall - clears for good. 0 when the code has none.
static PyObject *
paal_rt_code_version(PyObject *module, PyObject *arg)
{
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "code_version expects a code object");
        return nullptr;
    }
    uint32_t version = reinterpret_cast<PyCodeObject *>(arg)->co_version;
    return PyLong_FromUnsignedLong(version >= 2 ? version : 0);  // (pycore_function.h: FUNC_VERSION_FIRST_VALID)
}


// A type's version tag, assigned if it had none (docs/45: a planned guard's target); 0 when the version space is
// exhausted.
static PyObject *
paal_rt_type_version(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "type_version expects a type");
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(arg);
    if (!PyUnstable_Type_AssignVersionTag(type)) {
        return PyLong_FromLong(0);
    }
    return PyLong_FromUnsignedLong(FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag));
}


// A NamedTuple field read (docs/45): type.name resolving to collections' _tuplegetter on a strict tuple subclass with
// the generic getattr - (version, index), the type's version taken before the lookup and re-checked after, or None.
// The index comes from the descriptor's own __reduce__ (its struct is private to _collections).
static PyObject *
paal_rt_plan_tuple_field(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_tuple_field", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) || type == &PyTuple_Type || !PyType_IsSubtype(type, &PyTuple_Type) ||
            type->tp_getattro != PyObject_GenericGetAttr || !PyUnstable_Type_AssignVersionTag(type)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag);
    PyObject *collections = PyImport_ImportModule("_collections");
    if (collections == nullptr) {
        return nullptr;
    }
    PyObject *getter_type = PyObject_GetAttrString(collections, "_tuplegetter");
    Py_DECREF(collections);
    if (getter_type == nullptr) {
        return nullptr;
    }
    PyObject *descr = _PyType_LookupRef(type, name);
    Py_ssize_t index = -1;
    if (descr != nullptr && reinterpret_cast<PyObject *>(Py_TYPE(descr)) == getter_type) {
        PyObject *red = PyObject_CallMethod(descr, "__reduce__", nullptr);  // (type(self), (index, doc))
        if (red == nullptr) {
            Py_DECREF(descr);
            Py_DECREF(getter_type);
            return nullptr;
        }
        if (PyTuple_Check(red) && PyTuple_GET_SIZE(red) == 2 && PyTuple_Check(PyTuple_GET_ITEM(red, 1)) &&
                PyTuple_GET_SIZE(PyTuple_GET_ITEM(red, 1)) >= 1 &&
                PyLong_CheckExact(PyTuple_GET_ITEM(PyTuple_GET_ITEM(red, 1), 0))) {
            index = PyLong_AsSsize_t(PyTuple_GET_ITEM(PyTuple_GET_ITEM(red, 1), 0));
        }
        Py_DECREF(red);
    }
    Py_XDECREF(descr);
    Py_DECREF(getter_type);
    if (PyErr_Occurred()) {
        return nullptr;
    }
    if (index < 0 || version == 0 || FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag) != version) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(In)", version, index);
}


// Plan a __slots__ attribute read for `type.name` (docs/42): CPython's LOAD_ATTR_SLOT, whose guards the generated code
// repeats - the type's version tag, then the member's storage non-NULL. Returns (version, offset) - the member's byte
// offset in an instance - or None. Mirrors specialize.c's OBJECT_SLOT case: generic getattr, the name resolving in the
// MRO to an object member descriptor (Py_T_OBJECT_EX or _Py_T_OBJECT, not audited) of a class `type` derives from. A
// member descriptor is a data descriptor, so no instance __dict__ can shadow it. The version is read before and after
// the lookup and must not have moved; any later change to the MRO's attributes moves it.
static PyObject *
paal_rt_plan_slot_attr(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_slot_attr", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) || type->tp_getattro != PyObject_GenericGetAttr) {
        Py_RETURN_NONE;
    }
    if (!PyUnstable_Type_AssignVersionTag(type)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag);
    PyObject *descr = _PyType_LookupRef(type, name);
    if (descr == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    Py_ssize_t offset = -1;
    if (Py_TYPE(descr) == &PyMemberDescr_Type) {
        PyMemberDescrObject *member = reinterpret_cast<PyMemberDescrObject *>(descr);
        PyMemberDef *dmem = member->d_member;
        if ((dmem->type == Py_T_OBJECT_EX || dmem->type == _Py_T_OBJECT) && !(dmem->flags & Py_AUDIT_READ) &&
                dmem->offset > 0 && PyType_IsSubtype(type, member->d_common.d_type)) {
            offset = dmem->offset;
        }
    }
    Py_DECREF(descr);
    if (offset < 0 || version == 0 || FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag) != version) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(In)", version, offset);
}


static PyObject *
paal_rt_plan_getset_attr(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    if (!PyArg_ParseTuple(args, "O!U:plan_getset_attr", &PyType_Type, &type_obj, &name)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) || type->tp_getattro != PyObject_GenericGetAttr ||
            !PyUnstable_Type_AssignVersionTag(type)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag);
    PyObject *descr = _PyType_LookupRef(type, name);
    if (descr == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    uintptr_t getter_addr = 0;
    uintptr_t closure_addr = 0;
    if (Py_TYPE(descr) == &PyGetSetDescr_Type) {
        PyGetSetDescrObject *gs = reinterpret_cast<PyGetSetDescrObject *>(descr);
        if (gs->d_getset != nullptr && gs->d_getset->get != nullptr &&
                PyType_IsSubtype(type, gs->d_common.d_type)) {
            getter_addr = reinterpret_cast<uintptr_t>(gs->d_getset->get);
            closure_addr = reinterpret_cast<uintptr_t>(gs->d_getset->closure);
        }
    }
    Py_DECREF(descr);
    if (getter_addr == 0 || version == 0 || FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag) != version) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue(
        "(IKK)", version,
        static_cast<unsigned long long>(getter_addr),
        static_cast<unsigned long long>(closure_addr));
}


// get_next_dict_keys_version (Objects/dictobject.c, static there): the interpreter's next dict-keys version, or 0 when
// the space is exhausted. Transcribed for the pinned build.
static uint32_t
paal_rt_next_dict_keys_version(PyInterpreterState *interp)
{
    uint32_t v;
    do {
        v = _Py_atomic_load_uint32_relaxed(&interp->dict_state.next_keys_version);
        if (v == 0) {
            return 0;
        }
    } while (!_Py_atomic_compare_exchange_uint32(&interp->dict_state.next_keys_version, &v, v + 1));
    return v;
}


uint32_t
paal_rt_dict_keys_version(PyInterpreterState *interp, PyDictObject *dict)
{
    // _PyDict_GetKeysVersionForCurrentState (dictobject.c, not exported), transcribed: the caller holds the dict's
    // critical section, so no insertion or deletion (each resets dk_version) can slip in between its lookup and this.
    PyDictKeysObject *keys = dict->ma_keys;
    uint32_t v = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
    if (v == 0) {
        v = paal_rt_next_dict_keys_version(interp);
        _Py_atomic_store_uint32_relaxed(&keys->dk_version, v);
    }
    // ensure_shared_on_keys_version_assignment: a shared dict frees replaced keys through QSBR, which is what makes a
    // lock-free reader holding them (CPython's specialized LOAD_GLOBAL, and paal's) safe against a concurrent resize
    if (!_PyObject_GC_IS_SHARED(dict)) {
        _PyObject_GC_SET_SHARED(dict);
    }
    return v;
}


// Plan a method inline cache for `type.name` called on instances of an ordinary (managed-dict) class (docs/39):
// CPython's LOAD_ATTR_METHOD_WITH_VALUES. A dict-less type needs only the type-version guard; here an instance attribute
// of the same name could shadow the method, so two more guards are needed, and this plans them: the instance's inline
// values still valid (no separate dict to look in), and the type's shared keys still at the version taken here - with
// the name absent from them. Adding a key to shared keys resets their version, so the moment any instance gets an
// attribute `name`, the guard fails. Returns (func, type_version, keys_version, valid_offset) or None. Only plain Python
// functions (the inliner's input), found by a generic getattr with no __getattr__/__getattribute__ override.
static PyObject *
paal_rt_plan_instance_method(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    int allow_classmethod = 0;
    if (!PyArg_ParseTuple(args, "O!U|p:plan_instance_method", &PyType_Type, &type_obj, &name, &allow_classmethod)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) ||
            type->tp_getattro != PyObject_GenericGetAttr ||
            !(type->tp_flags & Py_TPFLAGS_HEAPTYPE) ||
            !(type->tp_flags & Py_TPFLAGS_INLINE_VALUES) ||
            !(type->tp_flags & Py_TPFLAGS_MANAGED_DICT)) {
        Py_RETURN_NONE;
    }
    if (!PyUnstable_Type_AssignVersionTag(type)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag);
    PyObject *func = _PyType_LookupRef(type, name);
    if (func == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    bool is_classmethod = false;
    if (allow_classmethod && Py_IS_TYPE(func, &PyClassMethod_Type)) {
        PyObject *inner = PyObject_GetAttrString(func, "__func__");
        Py_DECREF(func);
        if (inner == nullptr) {
            PyErr_Clear();
            Py_RETURN_NONE;
        }
        func = inner;
        is_classmethod = true;
    }
    if ((!PyFunction_Check(func) && !Py_IS_TYPE(func, &PyMethodDescr_Type) &&
            !(is_classmethod && PyCFunction_Check(func))) ||
            version == 0 || FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag) != version) {
        Py_DECREF(func);
        Py_RETURN_NONE;
    }

    PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
    if (keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
        Py_DECREF(func);
        Py_RETURN_NONE;
    }
    bool present = false;
    uint32_t keys_version = 0;
    PyMutex_Lock(&keys->dk_mutex);
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
        PyObject *key = entries[i].me_key;
        if (key == name || (key != nullptr && PyUnicode_Compare(key, name) == 0)) {
            present = true;
            break;
        }
    }
    if (!present) {
        // _PyDictKeys_GetVersionForCurrentState, under the keys lock so no insertion can slip between the scan and it
        keys_version = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
        if (keys_version == 0) {
            keys_version = paal_rt_next_dict_keys_version(PyInterpreterState_Get());
            _Py_atomic_store_uint32_relaxed(&keys->dk_version, keys_version);
        }
    }
    PyMutex_Unlock(&keys->dk_mutex);
    PyErr_Clear();  // PyUnicode_Compare cannot fail on two str, but never leak an error from the scan
    if (present || keys_version == 0) {
        Py_DECREF(func);
        Py_RETURN_NONE;  // some instance already has an attribute of this name (or the version space is exhausted)
    }

    Py_ssize_t valid_offset = type->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid));
    if (allow_classmethod) {
        return Py_BuildValue("(NIInO)", func, version, keys_version, valid_offset, is_classmethod ? Py_True : Py_False);
    }
    return Py_BuildValue("(NIIn)", func, version, keys_version, valid_offset);
}


// Plan a LOAD_ATTR (plain form) of a class attribute read through an instance (docs/52) - CPython's
// LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES: the name resolves on the type to a non-descriptor (no __get__ and no __set__,
// of an immutable type - a constant, a nested class, an enum member, a frozenset), the instances' inline values are
// their dict, and no instance has an attribute of the name (the shared keys lack it, at `keys_version` - the guards
// of the method cache, docs/39). Returns (type_version, keys_version, valid_offset, value) or None. The value is
// pinned by the compiled metadata; the generated code pushes a new reference to it.
static PyObject *
paal_rt_plan_class_value(PyObject *module, PyObject *args)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *type_obj;
    PyObject *name;
    int allow_mutable = 0;
    if (!PyArg_ParseTuple(args, "O!U|p:plan_class_value", &PyType_Type, &type_obj, &name, &allow_mutable)) {
        return nullptr;
    }
    PyTypeObject *type = reinterpret_cast<PyTypeObject *>(type_obj);
    if (!PyUnicode_CheckExact(name) ||
            type->tp_getattro != PyObject_GenericGetAttr ||
            !(type->tp_flags & Py_TPFLAGS_HEAPTYPE) ||
            !(type->tp_flags & Py_TPFLAGS_INLINE_VALUES) ||
            !(type->tp_flags & Py_TPFLAGS_MANAGED_DICT)) {
        Py_RETURN_NONE;
    }
    if (!PyUnstable_Type_AssignVersionTag(type)) {
        Py_RETURN_NONE;
    }
    unsigned int version = FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag);
    PyObject *value = _PyType_LookupRef(type, name);
    if (value == nullptr) {
        if (PyErr_Occurred()) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }
    PyTypeObject *vt = Py_TYPE(value);
    unsigned int value_version = 0;
    bool imm = (vt->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) != 0;
    if (vt->tp_descr_get != nullptr || vt->tp_descr_set != nullptr || (!imm && !allow_mutable) ||
            version == 0 || FT_ATOMIC_LOAD_UINT_RELAXED(type->tp_version_tag) != version) {
        Py_DECREF(value);
        Py_RETURN_NONE;
    }
    if (!imm) {
        if (!PyUnstable_Type_AssignVersionTag(vt)) {
            Py_DECREF(value);
            Py_RETURN_NONE;
        }
        value_version = FT_ATOMIC_LOAD_UINT_RELAXED(vt->tp_version_tag);
        if (value_version == 0 || vt->tp_descr_get != nullptr || vt->tp_descr_set != nullptr ||
                FT_ATOMIC_LOAD_UINT_RELAXED(vt->tp_version_tag) != value_version) {
            Py_DECREF(value);
            Py_RETURN_NONE;
        }
    }

    PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(type)->ht_cached_keys;
    if (keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
        Py_DECREF(value);
        Py_RETURN_NONE;
    }
    bool present = false;
    uint32_t keys_version = 0;
    PyMutex_Lock(&keys->dk_mutex);
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
        PyObject *key = entries[i].me_key;
        if (key == name || (key != nullptr && PyUnicode_Compare(key, name) == 0)) {
            present = true;
            break;
        }
    }
    if (!present) {
        keys_version = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
        if (keys_version == 0) {
            keys_version = paal_rt_next_dict_keys_version(PyInterpreterState_Get());
            _Py_atomic_store_uint32_relaxed(&keys->dk_version, keys_version);
        }
    }
    PyMutex_Unlock(&keys->dk_mutex);
    PyErr_Clear();
    if (present || keys_version == 0) {
        Py_DECREF(value);
        Py_RETURN_NONE;  // some instance already has an attribute of this name (or the version space is exhausted)
    }

    Py_ssize_t valid_offset = type->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid));
    if (allow_mutable) {
        return Py_BuildValue("(IInNI)", version, keys_version, valid_offset, value, value_version);
    }
    return Py_BuildValue("(IInN)", version, keys_version, valid_offset, value);
}


// The byte offset of a __slots__ member's storage in its instances (docs/33). The compile-time inline planner resolves
// an inlined body's `self.x` on the (guarded) receiver type; when it is a plain object slot, the generated code reads
// it as one load at this offset instead of a full getattr. PyMemberDescr's d_member is not reachable from Python, so
// this is genuinely the C layer's job. Fail-closed: anything but a writable Py_T_OBJECT_EX member descriptor raises.
static PyObject *
paal_rt_get_member_offset(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyObject_TypeCheck(arg, &PyMemberDescr_Type)) {
        PyErr_SetString(PyExc_TypeError, "expected a member descriptor");
        return nullptr;
    }
    PyMemberDef *member = reinterpret_cast<PyMemberDescrObject *>(arg)->d_member;
    if (member == nullptr || member->type != Py_T_OBJECT_EX || (member->flags & Py_READONLY)) {
        PyErr_SetString(PyExc_ValueError, "not a plain writable object-slot member");
        return nullptr;
    }
    return PyLong_FromSsize_t(member->offset);
}


// A test hook (docs/42): the raw stackref bits of a frame's GC-visible slots - localsplus up to its stackpointer, the
// window the free-threaded GC's mark-alive pass dereferences on a running frame. A test calls it from a __del__ to
// prove no value already closed (perhaps freed) is still visible while further closes run.
static PyObject *
paal_rt_get_frame_stack(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyFrame_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a frame object");
        return nullptr;
    }
    _PyInterpreterFrame *f = reinterpret_cast<PyFrameObject *>(arg)->f_frame;
    _PyStackRef *sp = f->stackpointer;
    if (sp == nullptr) {
        return PyTuple_New(0);
    }
    Py_ssize_t n = sp - f->localsplus;
    PyObject *out = PyTuple_New(n);
    if (out == nullptr) {
        return nullptr;
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *v = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(f->localsplus[i].bits));
        if (v == nullptr) {
            Py_DECREF(out);
            return nullptr;
        }
        PyTuple_SET_ITEM(out, i, v);
    }
    return out;
}


static PyObject *
paal_rt_install(PyObject *module, PyObject *args, PyObject *kwargs)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    static char *kwlist[] = {
        const_cast<char *>("threshold"),
        const_cast<char *>("call_stats"),
        const_cast<char *>("fresh"),
        const_cast<char *>("hookless"),
        const_cast<char *>("monitoring_disable"),
        nullptr,
    };
    unsigned long long threshold = 10;
    int call_stats = 0;
    int fresh = 0;
    int hookless = 0;
    PyObject *monitoring_disable = nullptr;
    if (!PyArg_ParseTupleAndKeywords(
            args, kwargs, "|KpppO:install", kwlist, &threshold, &call_stats, &fresh, &hookless,
            &monitoring_disable)) {
        return nullptr;
    }
    if (threshold == 0) {
        threshold = 1;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyFrameEvalFunction current = _PyInterpreterState_GetEvalFrameFunc(interp);

    if (state->installed) {
        if (state->interp != interp || (!state->hookless && current != paal_eval_frame)) {
            PyErr_SetString(PyExc_RuntimeError, "paal eval-frame hook state is inconsistent");
            return nullptr;
        }

        Py_RETURN_NONE;
    }

    if (!hookless && current != nullptr && current != _PyEval_EvalFrameDefault) {
        PyErr_SetString(PyExc_RuntimeError, "another eval-frame hook is already installed");
        return nullptr;
    }
    PyObject *pending = nullptr;
    if (hookless) {
        pending = PySet_New(nullptr);
        if (pending == nullptr) {
            return nullptr;
        }
    }

    if (paal_rt_ensure_extra_index() < 0) {
        return nullptr;
    }

    state->installed = 1;
    state->interp = interp;
    state->previous_eval_frame = current;
    state->threshold = static_cast<uint64_t>(threshold);
    state->call_stats = call_stats;
    state->hookless = hookless;
    Py_XSETREF(state->monitoring_disable, hookless ? Py_XNewRef(monitoring_disable) : nullptr);
    PyMutex_Lock(&state->swap_mutex);
    Py_XSETREF(state->swap_pending, pending);
    PyMutex_Unlock(&state->swap_mutex);
    _Py_atomic_store_uint64_relaxed(&paal_rt_own_monitors, hookless ? PAAL_OWN_MONITORS : 0);
    state->generation = ++paal_rt_generation_counter;  // a fresh session: prior states are stale and re-count
    if (fresh) {
        state->reuse_from = state->generation;  // ... and what they compiled is another engine's
    }

    paal_rt_lock_runtime();
    state->next_active = paal_rt_active_states;
    paal_rt_active_states = state;
    paal_rt_unlock_runtime();

    // publish for the hook's lock-free path (after every field above is set)
    // (the word generated code compares a code state's generation with before entering its code directly: no
    // generation's in a session that counts every call - a direct entry counts none)
    _Py_atomic_store_uint64_release(&paal_rt_live_generation, state->call_stats ? 0 : state->generation);
    _Py_atomic_store_ptr_release(&paal_rt_hot_state, state);

    if (!hookless) {
        _PyInterpreterState_SetEvalFrameFunc(interp, paal_eval_frame);
    }

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_uninstall(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    if (!state->installed) {
        Py_RETURN_NONE;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyFrameEvalFunction current = _PyInterpreterState_GetEvalFrameFunc(interp);

    if (state->interp != interp || (!state->hookless && current != paal_eval_frame)) {
        PyErr_SetString(PyExc_RuntimeError, "paal eval-frame hook is not currently installed");
        return nullptr;
    }

    if (!state->hookless) {
        _PyInterpreterState_SetEvalFrameFunc(
            interp,
            state->previous_eval_frame != nullptr ? state->previous_eval_frame : _PyEval_EvalFrameDefault
        );
    }
    else {
        // (the functions given the entry keep it: with no session installed it runs them in the interpreter)
        _Py_atomic_store_uint64_relaxed(&paal_rt_own_monitors, 0);
        PyMutex_Lock(&state->swap_mutex);
        Py_CLEAR(state->swap_pending);
        PyMutex_Unlock(&state->swap_mutex);
        Py_CLEAR(state->monitoring_disable);
        state->hookless = 0;
    }

    if (_Py_atomic_load_ptr_acquire(&paal_rt_hot_state) == state) {
        _Py_atomic_store_uint64_release(&paal_rt_live_generation, 0);
        _Py_atomic_store_ptr_release(&paal_rt_hot_state, nullptr);
    }

    paal_rt_lock_runtime();
    PaalRtState **link = &paal_rt_active_states;
    while (*link != nullptr) {
        if (*link == state) {
            *link = (*link)->next_active;
            break;
        }
        link = &(*link)->next_active;
    }
    PaalCodeQueue detached[2];
    paal_rt_detach_compile_queues(state, detached);
    // States (including any left QUEUED with the now-released queue) are no longer enumerable - they live on their code
    // objects' co_extra. A future re-install bumps the generation, so each is reset to COUNTING on its next access.
    paal_rt_unlock_runtime();
    paal_rt_release_detached_queues(detached);
    paal_noted_types_settle();  // (docs/63: no compile thread is left to; the registry must not keep a type)

    state->installed = 0;
    _Py_atomic_store_ptr_relaxed(&state->interp, nullptr);
    state->previous_eval_frame = nullptr;
    state->next_active = nullptr;

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_is_installed(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    if (!state->installed) {
        Py_RETURN_FALSE;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    if (state->interp != interp) {
        Py_RETURN_FALSE;
    }

    if (state->hookless || _PyInterpreterState_GetEvalFrameFunc(interp) == paal_eval_frame) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


// How frames reach compiled code in the installed session (docs/74): 'hook' (the eval-frame hook), 'vectorcall' (no
// hook: each function's own entry), or None with nothing installed.
static PyObject *
paal_rt_entry_mode(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!state->installed) {
        Py_RETURN_NONE;
    }
    if (_PyInterpreterState_GetEvalFrameFunc(state->interp) == paal_eval_frame) {
        return PyUnicode_FromString("hook");
    }
    return PyUnicode_FromString(state->hookless ? "vectorcall" : "none");
}


static PyObject *
paal_rt_has_vectorcall_entry(PyObject *module, PyObject *func)
{
    if (!PyFunction_Check(func)) {
        PyErr_SetString(PyExc_TypeError, "expected a function");
        return nullptr;
    }
    return PyBool_FromLong(reinterpret_cast<PyFunctionObject *>(func)->vectorcall == paal_vectorcall_entry);
}


// Diagnostics (docs/50): LOAD_ATTR sites that took the generic path, {(code, offset): count}. Counted by the generic
// getattr helper when asked (one relaxed load otherwise); the dict is touched inside its critical section, which a
// collection or a finalizer running under it may suspend and resume - a plain mutex here could deadlock on a
// finalizer's own attribute miss.
int paal_rt_diag_attr_misses = 0;
static PyObject *paal_rt_attr_miss_counts = nullptr;

static PyObject *
paal_rt_attr_miss_dict()
{
    PyObject *counts = static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_rt_attr_miss_counts));
    if (counts == nullptr) {
        PyObject *made = PyDict_New();
        if (made == nullptr) {
            return nullptr;
        }
        PyObject *expected = nullptr;
        if (_Py_atomic_compare_exchange_ptr(&paal_rt_attr_miss_counts, &expected, made)) {
            counts = made;
        }
        else {
            Py_DECREF(made);
            counts = expected;
        }
    }
    return counts;
}

void
paal_rt_count_attr_miss(PyCodeObject *code, Py_ssize_t offset)
{
    PyObject *exc = PyErr_GetRaisedException();  // (called after a failed getattr too)
    PyObject *counts = paal_rt_attr_miss_dict();
    if (counts != nullptr) {
        PyObject *key = Py_BuildValue("(On)", code, offset);
        if (key != nullptr) {
            Py_BEGIN_CRITICAL_SECTION(counts);
            PyObject *cur = PyDict_GetItemWithError(counts, key);  // borrowed
            long long n = cur != nullptr ? PyLong_AsLongLong(cur) : 0;
            PyObject *val = PyLong_FromLongLong(n + 1);
            if (val != nullptr) {
                (void)PyDict_SetItem(counts, key, val);
                Py_DECREF(val);
            }
            Py_END_CRITICAL_SECTION();
            Py_DECREF(key);
        }
    }
    PyErr_Clear();
    PyErr_SetRaisedException(exc);
}

static PyObject *
paal_rt_set_diagnostics(PyObject *module, PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("attr_misses"),
        nullptr,
    };
    int attr_misses = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|p:set_diagnostics", kwlist, &attr_misses)) {
        return nullptr;
    }
    _Py_atomic_store_int_relaxed(&paal_rt_diag_attr_misses, attr_misses);
    Py_RETURN_NONE;
}

static PyObject *
paal_rt_get_attr_misses(PyObject *module, PyObject *args)
{
    int reset = 0;
    if (!PyArg_ParseTuple(args, "|p:get_attr_misses", &reset)) {
        return nullptr;
    }
    PyObject *counts = static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_rt_attr_miss_counts));
    if (counts == nullptr) {
        return PyDict_New();
    }
    PyObject *copy = PyDict_Copy(counts);
    if (copy != nullptr && reset) {
        PyDict_Clear(counts);
    }
    return copy;
}


// The address of a code object's PaalCodeState, creating it when the code has none yet (docs/54): the state hangs
// off the code's co_extra and lives as long as the code, which the plan that bakes the address pins. 0 when the
// runtime has no state (not installed).
static PyObject *
paal_rt_code_state_addr(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, reinterpret_cast<PyCodeObject *>(arg));
    paal_rt_unlock_runtime();
    if (code_state == nullptr) {
        return nullptr;
    }
    return PyLong_FromUnsignedLongLong(reinterpret_cast<uintptr_t>(code_state));
}


// A code's direct entry (docs/80), as the engine that made it says: the address of generated code a compiled caller
// calls with the call's window (see PaalCodeState.direct), or 0 to take it away. Only for a code that is READY; the
// memory it is in is the engine's to keep alive with the code it enters (its metadata, which is retired, never freed).
static PyObject *
paal_rt_set_direct_entry(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long addr = 0;
    if (!PyArg_ParseTuple(args, "O!K:set_direct_entry", &PyCode_Type, &code_obj, &addr)) {
        return nullptr;
    }
    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_find_code_state(state, reinterpret_cast<PyCodeObject *>(code_obj));
    if (code_state == nullptr || !state->installed || paal_cs_status(code_state) != PAAL_CODE_READY) {
        paal_rt_unlock_runtime();
        Py_RETURN_FALSE;
    }
    _Py_atomic_store_ptr_release(&code_state->direct, reinterpret_cast<void *>(static_cast<uintptr_t>(addr)));
    paal_rt_unlock_runtime();
    Py_RETURN_TRUE;
}


// What a direct entry (docs/80) is made from, of one code object: its frame's size, how many locals, how many
// arguments, where its bytecode is and where the words are that the entry reads each time - all fixed for the code's
// life - and the generation of the session that asks. `deferred`: a reference to the code needs no count (the frame's
// `f_executable` is then a constant).
static PyObject *
paal_rt_direct_entry_facts(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);
    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    paal_rt_unlock_runtime();
    if (code_state == nullptr) {
        return nullptr;
    }
    return Py_BuildValue(
        "{s:i,s:i,s:i,s:i,s:i,s:i,s:K,s:K,s:K,s:K,s:K,s:O,s:K}",
        "framesize", code->co_framesize,
        "nlocalsplus", code->co_nlocalsplus,
        "argcount", code->co_argcount,
        "kwonlyargcount", code->co_kwonlyargcount,
        "exact_args", static_cast<int>(code_state->exact_args),
        "direct_args", static_cast<int>(code_state->direct_args),
        "flags", static_cast<unsigned long long>(code->co_flags),
        "bytecode_addr", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(_PyCode_CODE(code))),
        "monitoring_addr", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(&code->_co_monitoring)),
        "tlbc_addr", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(&code->co_tlbc)),
        "code_state_addr", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(code_state)),
        "deferred", _PyObject_HasDeferredRefcount(reinterpret_cast<PyObject *>(code)) ? Py_True : Py_False,
        "generation", static_cast<unsigned long long>(state->generation));
}


// What a direct entry reads and writes of this build (docs/80), from the real headers: the thread state's data
// stack, depth and current frame; every field of a frame; a function's vectorcall; a code's thread-local bytecode
// table; the code state's words; and the addresses and constants it compares with.
static PyObject *
paal_rt_get_entry_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *d = PyDict_New();
    if (d == nullptr) {
        return nullptr;
    }
#define PAAL_LAYOUT(name, value) \
    do { \
        PyObject *v_ = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(value)); \
        if (v_ == nullptr || PyDict_SetItemString(d, name, v_) < 0) { \
            Py_XDECREF(v_); \
            Py_DECREF(d); \
            return nullptr; \
        } \
        Py_DECREF(v_); \
    } while (0)
    static_assert(FRAME_OWNED_BY_THREAD == 0, "a thread's frame is owner 0: the entry stores it with return_offset");
    static_assert(
        offsetof(_PyInterpreterFrame, return_offset) == offsetof(_PyInterpreterFrame, tlbc_index) + 4 &&
            offsetof(_PyInterpreterFrame, localsplus) == offsetof(_PyInterpreterFrame, tlbc_index) + 8,
        "tlbc_index, return_offset, owner and visited are the eight bytes before localsplus");
    PAAL_LAYOUT("tstate_datastack_top_offset", offsetof(PyThreadState, datastack_top));
    PAAL_LAYOUT("tstate_datastack_limit_offset", offsetof(PyThreadState, datastack_limit));
    PAAL_LAYOUT("tstate_py_recursion_remaining_offset", offsetof(PyThreadState, py_recursion_remaining));
    PAAL_LAYOUT("tstate_c_stack_soft_limit_offset", offsetof(_PyThreadStateImpl, c_stack_soft_limit));
    PAAL_LAYOUT("tstate_current_frame_offset", offsetof(PyThreadState, current_frame));
    PAAL_LAYOUT("tstate_tlbc_index_offset", offsetof(_PyThreadStateImpl, tlbc_index));
    PAAL_LAYOUT("tstate_eval_breaker_offset", offsetof(PyThreadState, eval_breaker));
    PAAL_LAYOUT("frame_executable_offset", offsetof(_PyInterpreterFrame, f_executable));
    PAAL_LAYOUT("frame_previous_offset", offsetof(_PyInterpreterFrame, previous));
    PAAL_LAYOUT("frame_funcobj_offset", offsetof(_PyInterpreterFrame, f_funcobj));
    PAAL_LAYOUT("frame_globals_offset", offsetof(_PyInterpreterFrame, f_globals));
    PAAL_LAYOUT("frame_builtins_offset", offsetof(_PyInterpreterFrame, f_builtins));
    PAAL_LAYOUT("frame_locals_offset", offsetof(_PyInterpreterFrame, f_locals));
    PAAL_LAYOUT("frame_frame_obj_offset", offsetof(_PyInterpreterFrame, frame_obj));
    PAAL_LAYOUT("frame_instr_ptr_offset", offsetof(_PyInterpreterFrame, instr_ptr));
    PAAL_LAYOUT("frame_stackpointer_offset", offsetof(_PyInterpreterFrame, stackpointer));
    PAAL_LAYOUT("frame_tlbc_index_offset", offsetof(_PyInterpreterFrame, tlbc_index));
    PAAL_LAYOUT("frame_localsplus_offset", offsetof(_PyInterpreterFrame, localsplus));
    PAAL_LAYOUT("function_globals_offset", offsetof(PyFunctionObject, func_globals));
    PAAL_LAYOUT("function_builtins_offset", offsetof(PyFunctionObject, func_builtins));
    PAAL_LAYOUT("function_vectorcall_offset", offsetof(PyFunctionObject, vectorcall));
    PAAL_LAYOUT("function_default_vectorcall_addr", reinterpret_cast<uintptr_t>(paal_default_function_vectorcall));
    PAAL_LAYOUT("function_paal_vectorcall_addr", reinterpret_cast<uintptr_t>(paal_vectorcall_entry));
    PAAL_LAYOUT("tlbc_size_offset", offsetof(_PyCodeArray, size));
    PAAL_LAYOUT("tlbc_entries_offset", offsetof(_PyCodeArray, entries));
    PAAL_LAYOUT("code_state_status_offset", offsetof(PaalCodeState, status));
    PAAL_LAYOUT("code_state_tier_up_at_offset", offsetof(PaalCodeState, tier_up_at));
    PAAL_LAYOUT("code_state_direct_offset", offsetof(PaalCodeState, direct));
    PAAL_LAYOUT("code_state_entry_offset", offsetof(PaalCodeState, entry));
    PAAL_LAYOUT("code_state_generation_offset", offsetof(PaalCodeState, generation));
    PAAL_LAYOUT("code_state_exact_args_offset", offsetof(PaalCodeState, exact_args));
    PAAL_LAYOUT("code_state_direct_args_offset", offsetof(PaalCodeState, direct_args));
    PAAL_LAYOUT("code_state_code_offset", offsetof(PaalCodeState, code));
    PAAL_LAYOUT("code_state_framesize_offset", offsetof(PaalCodeState, framesize));
    PAAL_LAYOUT("code_state_nlocalsplus_offset", offsetof(PaalCodeState, nlocalsplus));
    // (the stubs - lowering.entries - find a code's state as paal_rt_find_code_state does; the index is reserved
    // at the first install: -1 before it, as a great unsigned number here, which no table is long enough for)
    PAAL_LAYOUT("code_extra_offset", offsetof(PyCodeObject, co_extra));
    PAAL_LAYOUT("code_extra_index", static_cast<uint64_t>(paal_rt_extra_index));
    PAAL_LAYOUT("code_extra_size_offset", offsetof(PaalCodeObjectExtra, ce_size));
    PAAL_LAYOUT("code_extra_entries_offset", offsetof(PaalCodeObjectExtra, ce_extras));
    PAAL_LAYOUT("code_bytecode_offset", offsetof(PyCodeObject, co_code_adaptive));
    PAAL_LAYOUT("code_tlbc_offset", offsetof(PyCodeObject, co_tlbc));
    PAAL_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    PAAL_LAYOUT("tstate_exc_info_offset", offsetof(PyThreadState, exc_info));
    PAAL_LAYOUT("tstate_tid_offset", offsetof(_PyThreadStateImpl, brc) + offsetof(struct _brc_thread_state, tid));
    PAAL_LAYOUT("interp_monitors_offset", offsetof(PyInterpreterState, monitors));
    PAAL_LAYOUT("own_monitors_addr", reinterpret_cast<uintptr_t>(&paal_rt_own_monitors));
    PAAL_LAYOUT("gen_type_addr", reinterpret_cast<uintptr_t>(&PyGen_Type));
    PAAL_LAYOUT("gen_frame_state_offset", offsetof(PyGenObject, gi_frame_state));
    PAAL_LAYOUT("gen_iframe_offset", offsetof(PyGenObject, gi_iframe));
    PAAL_LAYOUT("gen_exc_state_offset", offsetof(PyGenObject, gi_exc_state));
    PAAL_LAYOUT("exc_previous_item_offset", offsetof(_PyErr_StackItem, previous_item));
    PAAL_LAYOUT("stackref_none", PyStackRef_None.bits);
    PAAL_LAYOUT("yield_tag", PAAL_YIELD_TAG);
    PAAL_LAYOUT("yield_from_tag", PAAL_YIELD_FROM_TAG);
    // (a generator's states as the byte holds them: the three it can be resumed from are the three highest)
    PAAL_LAYOUT("frame_created", static_cast<uint8_t>(FRAME_CREATED));
    PAAL_LAYOUT("frame_suspended", static_cast<uint8_t>(FRAME_SUSPENDED));
    PAAL_LAYOUT("frame_suspended_yield_from", static_cast<uint8_t>(FRAME_SUSPENDED_YIELD_FROM));
    PAAL_LAYOUT("frame_executing", static_cast<uint8_t>(FRAME_EXECUTING));
    PAAL_LAYOUT("tstate_datastack_chunk_offset", offsetof(PyThreadState, datastack_chunk));
    PAAL_LAYOUT("stack_chunk_data_offset", offsetof(_PyStackChunk, data));
    PAAL_LAYOUT("code_optimized_flags", CO_OPTIMIZED | CO_NEWLOCALS);
    PAAL_LAYOUT("code_state_ready", PAAL_CODE_READY);
    PAAL_LAYOUT("live_generation_addr", reinterpret_cast<uintptr_t>(&paal_rt_live_generation));
    PAAL_LAYOUT("deopt_sentinel", reinterpret_cast<uintptr_t>(PAAL_DEOPT_SENTINEL));
    PAAL_LAYOUT("stackref_null", PyStackRef_NULL.bits);
    PAAL_LAYOUT("stackref_tag_deferred", Py_TAG_DEFERRED);
    PAAL_LAYOUT("stackref_tag_bits", Py_TAG_BITS);
    PAAL_LAYOUT("generator_flags", CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR);
#undef PAAL_LAYOUT
    return d;
}


// Can a class be constructed by a constructor splice (docs/54)? What paal_call_class requires - metaclass exactly
// type, object's __new__, the generic allocator, a heap type, not abstract - and no finalizer (a half-built instance
// the splice's deopt discards must die silently). The class's version, which the splice guards, moves with any
// __new__ or __abstractmethods__ assignment; tp_alloc is fixed for a heap type.
static PyObject *
paal_rt_plan_ctor_alloc(PyObject *module, PyObject *arg)
{
    if (!PyType_Check(arg)) {
        Py_RETURN_FALSE;
    }
    PyTypeObject *tp = reinterpret_cast<PyTypeObject *>(arg);
    if ((Py_TYPE(tp) != &PyType_Type && Py_TYPE(tp)->tp_call != PyType_Type.tp_call) ||
            tp->tp_new != PyBaseObject_Type.tp_new || tp->tp_alloc != PyType_GenericAlloc ||
            (tp->tp_flags & (Py_TPFLAGS_HEAPTYPE | Py_TPFLAGS_IS_ABSTRACT)) != Py_TPFLAGS_HEAPTYPE ||
            tp->tp_finalize != nullptr || tp->tp_del != nullptr) {
        Py_RETURN_FALSE;
    }
    Py_RETURN_TRUE;
}


static PyObject *
paal_rt_get_generic_ops(PyObject *module, PyObject *args)
{
    int reset = 0;
    if (!PyArg_ParseTuple(args, "|p:get_generic_ops", &reset)) {
        return nullptr;
    }
    return paal_helpers_generic_ops(reset);
}


static PyObject *
paal_rt_code_arena_stats(PyObject *module, PyObject *Py_UNUSED(args))
{
    return paal_code_arena_stats();
}


static PyObject *
paal_rt_global_cells_alloc(PyObject *module, PyObject *arg)
{
    size_t nbytes = PyLong_AsSize_t(arg);
    if (nbytes == static_cast<size_t>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    uintptr_t addr = paal_global_cells_alloc(nbytes);
    if (addr == 0) {
        return PyErr_NoMemory();
    }
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
}


static PyObject *
paal_rt_global_cells_release(PyObject *module, PyObject *args)
{
    unsigned long long addr = 0;
    Py_ssize_t nbytes = 0;
    if (!PyArg_ParseTuple(args, "Kn:global_cells_release", &addr, &nbytes)) {
        return nullptr;
    }
    paal_global_cells_release(static_cast<uintptr_t>(addr), static_cast<size_t>(nbytes));
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_global_watch_available(PyObject *module, PyObject *Py_UNUSED(args))
{
    return PyBool_FromLong(paal_global_watch_available());
}


static PyObject *
paal_rt_plain_class_cached(PyObject *module, PyObject *arg)
{
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a type");
        return nullptr;
    }
    return PyBool_FromLong(paal_plain_class_cached(reinterpret_cast<PyTypeObject *>(arg)));
}


static PyObject *
paal_rt_abc_setup(PyObject *module, PyObject *args)
{
    PyObject *meta;
    unsigned int version;
    PyObject *check;
    PyObject *abc_module;
    PyObject *data_type;
    unsigned long long token;
    if (!PyArg_ParseTuple(args, "O!IOOO!K:abc_setup", &PyType_Type, &meta, &version, &check, &abc_module,
                          &PyType_Type, &data_type, &token)) {
        return nullptr;
    }
    return PyBool_FromLong(paal_abc_setup(
        reinterpret_cast<PyTypeObject *>(meta), version, check, abc_module,
        reinterpret_cast<PyTypeObject *>(data_type), token));
}


static PyObject *
paal_rt_abc_remembered(PyObject *module, PyObject *args)
{
    PyObject *tp;
    PyObject *cls;
    if (!PyArg_ParseTuple(args, "O!O!:abc_remembered", &PyType_Type, &tp, &PyType_Type, &cls)) {
        return nullptr;
    }
    int known = paal_abc_remembered(reinterpret_cast<PyTypeObject *>(tp), cls);
    if (known < 0) {
        Py_RETURN_NONE;
    }
    return PyBool_FromLong(known);
}


static PyObject *
paal_rt_get_code_state(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    uint64_t counter = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->counter) : 0;
    uint64_t native_calls = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->native_calls) : 0;
    uint64_t deopts = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->deopts) : 0;
    PaalCodeStatus status = code_state != nullptr
        ? static_cast<PaalCodeStatus>(paal_cs_status(code_state)) : PAAL_CODE_COUNTING;
    uintptr_t entry_addr = code_state != nullptr
        ? reinterpret_cast<uintptr_t>(_Py_atomic_load_ptr_acquire(&code_state->entry)) : 0;
    int has_direct = code_state != nullptr && _Py_atomic_load_ptr_relaxed(&code_state->direct) != nullptr;
    PyObject *failure_reason = code_state != nullptr && code_state->failure_reason != nullptr
        ? code_state->failure_reason
        : Py_None;
    Py_INCREF(failure_reason);
    // superseded compiles kept until the code object dies (a frame may still run them; docs/49)
    Py_ssize_t retired = code_state != nullptr && code_state->retired_metadata != nullptr
        ? PyList_GET_SIZE(code_state->retired_metadata) : 0;
    uint32_t site_off[PAAL_DEOPT_SITES];
    uint32_t site_n[PAAL_DEOPT_SITES];
    for (int i = 0; i < PAAL_DEOPT_SITES; i++) {
        site_off[i] = code_state != nullptr
            ? _Py_atomic_load_uint32_relaxed(&code_state->deopt_site_off[i]) : UINT32_MAX;
        site_n[i] = code_state != nullptr ? _Py_atomic_load_uint32_relaxed(&code_state->deopt_site_n[i]) : 0;
    }
    paal_rt_unlock_runtime();

    PyObject *sites = PyDict_New();  // {bytecode offset: deopts there} (docs/53)
    if (sites == nullptr) {
        Py_DECREF(failure_reason);
        return nullptr;
    }
    for (int i = 0; i < PAAL_DEOPT_SITES; i++) {
        if (site_off[i] == UINT32_MAX) {
            continue;
        }
        PyObject *k = PyLong_FromUnsignedLong(site_off[i]);
        PyObject *v = PyLong_FromUnsignedLong(site_n[i]);
        int rc = (k != nullptr && v != nullptr) ? PyDict_SetItem(sites, k, v) : -1;
        Py_XDECREF(k);
        Py_XDECREF(v);
        if (rc < 0) {
            Py_DECREF(sites);
            Py_DECREF(failure_reason);
            return nullptr;
        }
    }
    PyObject *result = Py_BuildValue(
        "{s:K,s:K,s:K,s:K,s:O,s:O,s:s,s:O,s:n,s:N}",
        "counter", static_cast<unsigned long long>(counter),
        "native_calls", static_cast<unsigned long long>(native_calls),
        "deopts", static_cast<unsigned long long>(deopts),
        "entry", static_cast<unsigned long long>(entry_addr),
        "direct", has_direct ? Py_True : Py_False,
        "disabled", status == PAAL_CODE_DISABLED ? Py_True : Py_False,
        "state", paal_rt_code_status_name(status),
        "failure_reason", failure_reason,
        "retired", retired,
        "deopt_sites", sites
    );
    Py_DECREF(failure_reason);
    return result;
}


static PyObject *
paal_rt_get_code_info(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }

    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    PyObject *bytecode = PyCode_GetCode(code);
    if (bytecode == nullptr) {
        return nullptr;
    }

    PyObject *varnames = PyCode_GetVarnames(code);
    if (varnames == nullptr) {
        Py_DECREF(bytecode);
        return nullptr;
    }

    PyObject *cellvars = PyCode_GetCellvars(code);
    if (cellvars == nullptr) {
        Py_DECREF(varnames);
        Py_DECREF(bytecode);
        return nullptr;
    }

    PyObject *freevars = PyCode_GetFreevars(code);
    if (freevars == nullptr) {
        Py_DECREF(cellvars);
        Py_DECREF(varnames);
        Py_DECREF(bytecode);
        return nullptr;
    }

    PyObject *result = Py_BuildValue(
        "{"
        "s:O,"  // code
        "s:i,"  // co_argcount
        "s:i,"  // co_posonlyargcount
        "s:i,"  // co_kwonlyargcount
        "s:i,"  // co_nlocals
        "s:i,"  // co_nlocalsplus
        "s:i,"  // co_co_stacksize
        "s:i,"  // co_flags
        "s:O,"  // bytecode
        "s:O,"  // co_consts
        "s:O,"  // co_names
        "s:O,"  // varnames
        "s:O,"  // cellvars
        "s:O,"  // freevars
        "s:O,"  // co_filename
        "s:O,"  // co_qualname
        "s:i,"  // co_firstlineno
        "s:O"   // co_exceptiontable
        "}",
        "code", code,
        "argcount", code->co_argcount,
        "posonlyargcount", code->co_posonlyargcount,
        "kwonlyargcount", code->co_kwonlyargcount,
        "nlocals", code->co_nlocals,
        "nlocalsplus", code->co_nlocalsplus,
        "stacksize", code->co_stacksize,
        "flags", code->co_flags,
        "bytecode", bytecode,
        "consts", code->co_consts,
        "names", code->co_names,
        "varnames", varnames,
        "cellvars", cellvars,
        "freevars", freevars,
        "filename", code->co_filename,
        "qualname", code->co_qualname,
        "firstlineno", code->co_firstlineno,
        "exceptiontable", code->co_exceptiontable
    );

    Py_DECREF(freevars);
    Py_DECREF(cellvars);
    Py_DECREF(varnames);
    Py_DECREF(bytecode);
    return result;
}


static PyObject *
paal_rt_disable_code(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        paal_rt_unlock_runtime();
        return nullptr;
    }
    paal_cs_set_status(code_state, PAAL_CODE_DISABLED);
    _Py_atomic_store_ptr_release(&code_state->entry, nullptr);
    paal_rt_unlock_runtime();

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_enqueue_compile_request(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        paal_rt_unlock_runtime();
        return nullptr;
    }

    if (!paal_cs_claim_status(code_state, PAAL_CODE_COUNTING, PAAL_CODE_QUEUED)) {
        paal_rt_unlock_runtime();
        Py_RETURN_FALSE;
    }

    if (paal_rt_enqueue_code_locked(state, nullptr, code, false, nullptr) < 0) {
        paal_rt_unlock_runtime();
        return nullptr;
    }
    paal_rt_unlock_runtime();

    Py_RETURN_TRUE;
}


// The number of code objects waiting in the compile queue (observability: e.g. waiting for the JIT to go idle).
static PyObject *
paal_rt_get_compile_queue_length(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    paal_rt_lock_runtime();
    Py_ssize_t n = state->compile_queue.len + state->tier_up_queue.len;
    paal_rt_unlock_runtime();
    return PyLong_FromSsize_t(n);
}


// A tier-up asked for from outside the hook (docs/50): the runtime re-queues an optimized caller when a callee its
// plans waited on has compiled. Only a READY code; any armed natural tier-up is disarmed, this one standing in for it.
static PyObject *
paal_rt_request_tier_up(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);
    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    if (code_state == nullptr || !state->installed || paal_cs_status(code_state) != PAAL_CODE_READY) {
        paal_rt_unlock_runtime();
        Py_RETURN_FALSE;
    }
    _Py_atomic_store_uint64_relaxed(&code_state->tier_up_at, 0);
    if (paal_rt_enqueue_code_locked(state, code_state, code, true, nullptr) < 0) {
        paal_rt_unlock_runtime();
        return nullptr;
    }
    paal_rt_unlock_runtime();
    Py_RETURN_TRUE;
}


// Arm (or, with 0, disarm) a READY code's recompile request without attaching anything: it is queued once the code
// has been entered natively `threshold` more times. For an engine that looked at a code again and found nothing to
// recompile it for yet (paal.engines) - attach_code arms the same counter for one it does recompile.
static PyObject *
paal_rt_arm_tier_up(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long threshold = 0;
    if (!PyArg_ParseTuple(args, "O!K:arm_tier_up", &PyCode_Type, &code_obj, &threshold)) {
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(code_obj);
    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    if (code_state == nullptr || !state->installed || paal_cs_status(code_state) != PAAL_CODE_READY) {
        paal_rt_unlock_runtime();
        Py_RETURN_FALSE;
    }
    _Py_atomic_store_uint64_relaxed(
        &code_state->tier_up_at,
        threshold ? _Py_atomic_load_uint64_relaxed(&code_state->native_calls) + threshold : 0);
    paal_rt_unlock_runtime();
    Py_RETURN_TRUE;
}


static PyObject *
paal_rt_take_compile_request(PyObject *module, PyObject *args, PyObject *kwargs)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    static char *kwlist[] = {
        const_cast<char *>("timeout"),
        nullptr,
    };
    PyObject *timeout = Py_None;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|O:take_compile_request", kwlist, &timeout)) {
        return nullptr;
    }
    (void)timeout;

    paal_rt_lock_runtime();
    PaalCompileRequest request = paal_rt_take_compile_request_locked(state);
    paal_rt_unlock_runtime();
    paal_rt_origin_clear(&request.origin);

    if (request.code == nullptr) {
        Py_RETURN_NONE;
    }

    return reinterpret_cast<PyObject *>(request.code);
}


// The next request with where it came from (docs/63): (code, function_ref, globals_addr, builtins_addr) - a weak
// reference to the function of the frame it was made for, and the addresses of that frame's globals and builtins;
// None, 0, 0 for a request made from outside the hook - or None with nothing queued. Everything that can fail is made
// before the request is taken: a request is never lost to a failed allocation.
static PyObject *
paal_rt_take_compile_request_with_origin(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyObject *result = PyTuple_New(4);
    if (result == nullptr) {
        return nullptr;
    }

    paal_rt_lock_runtime();
    PaalCompileRequest request = paal_rt_take_compile_request_locked(state);
    paal_rt_unlock_runtime();

    if (request.code == nullptr) {
        Py_DECREF(result);
        Py_RETURN_NONE;
    }

    PyObject *globals_addr = PyLong_FromVoidPtr(reinterpret_cast<void *>(request.origin.globals_addr));
    PyObject *builtins_addr = PyLong_FromVoidPtr(reinterpret_cast<void *>(request.origin.builtins_addr));
    if (globals_addr == nullptr || builtins_addr == nullptr) {
        // (no memory for two ints: the request is handed over all the same, as one from outside the hook)
        PyErr_Clear();
        Py_CLEAR(globals_addr);
        Py_CLEAR(builtins_addr);
        paal_rt_origin_clear(&request.origin);
    }
    PyObject *items[4] = {
        reinterpret_cast<PyObject *>(request.code),
        request.origin.function_ref,
        globals_addr != nullptr ? globals_addr : PyLong_FromLong(0),
        builtins_addr != nullptr ? builtins_addr : PyLong_FromLong(0),
    };
    for (Py_ssize_t i = 0; i < 4; i++) {
        PyTuple_SET_ITEM(result, i, items[i] != nullptr ? items[i] : Py_NewRef(Py_None));  // (the references move)
    }
    return result;
}


static PyObject *
paal_rt_mark_failed(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyObject *code_obj;
    PyObject *reason = Py_None;
    if (!PyArg_ParseTuple(args, "O|O:mark_failed", &code_obj, &reason)) {
        return nullptr;
    }
    if (!PyCode_Check(code_obj)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(code_obj);

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        paal_rt_unlock_runtime();
        return nullptr;
    }

    Py_INCREF(reason);
    Py_XSETREF(code_state->failure_reason, reason);
    paal_cs_set_status(code_state, PAAL_CODE_FAILED);
    _Py_atomic_store_ptr_release(&code_state->entry, nullptr);
    paal_rt_unlock_runtime();

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_attach_code(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyObject *code_obj;
    PyObject *mem_obj;
    unsigned long long entry_offset = 0;
    PyObject *metadata = Py_None;
    unsigned long long tier_up_threshold = 0;
    int run_under_monitoring = 0;
    if (!PyArg_ParseTuple(
            args, "OOK|OKp:attach_code",
            &code_obj, &mem_obj, &entry_offset, &metadata, &tier_up_threshold, &run_under_monitoring)) {
        return nullptr;
    }
    if (!PyCode_Check(code_obj)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    if (!PyObject_TypeCheck(mem_obj, state->code_memory_type)) {
        PyErr_SetString(PyExc_TypeError, "expected a CodeMemory object");
        return nullptr;
    }

    PaalCodeMemory *mem = reinterpret_cast<PaalCodeMemory *>(mem_obj);
    if (!mem->executable) {
        PyErr_SetString(PyExc_RuntimeError, "CodeMemory must be executable before attach");
        return nullptr;
    }
    if (entry_offset >= mem->size) {
        PyErr_SetString(PyExc_ValueError, "entry offset exceeds CodeMemory bounds");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(code_obj);
    void *entry = static_cast<char *>(mem->addr) + static_cast<size_t>(entry_offset);

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        paal_rt_unlock_runtime();
        return nullptr;
    }
    if (code_state->code_mem != nullptr) {
        // A re-attach (tier-up, or the bounded re-tier - docs/33 - so this can happen more than once). Retire the old
        // code + metadata rather than freeing them: a concurrent call on another thread may still be executing the old
        // native code (and writing to the feedback buffer its metadata holds). Every superseded generation is chained
        // in retirement lists, retained until the code object dies, when no frame can be running any of them.
        if (code_state->retired_code_mem == nullptr &&
                (code_state->retired_code_mem = PyList_New(0)) == nullptr) {
            paal_rt_unlock_runtime();
            return nullptr;  // old code stays attached and running; nothing was disturbed
        }
        if (code_state->retired_metadata == nullptr &&
                (code_state->retired_metadata = PyList_New(0)) == nullptr) {
            paal_rt_unlock_runtime();
            return nullptr;
        }
        if (PyList_Append(code_state->retired_code_mem, code_state->code_mem) < 0 ||
                PyList_Append(code_state->retired_metadata, code_state->metadata) < 0) {
            paal_rt_unlock_runtime();
            return nullptr;
        }
        Py_CLEAR(code_state->code_mem);
        Py_CLEAR(code_state->metadata);
    }

    Py_INCREF(mem_obj);
    Py_INCREF(metadata);
    code_state->code_mem = mem_obj;
    code_state->metadata = metadata;
    Py_CLEAR(code_state->failure_reason);
    // arm tier-up: recompile-with-specialization once native_calls climbs by `tier_up_threshold` from here (0 = never,
    // e.g. the specialized recompile itself, which must not re-tier).
    _Py_atomic_store_uint64_relaxed(
        &code_state->tier_up_at,
        tier_up_threshold ? _Py_atomic_load_uint64_relaxed(&code_state->native_calls) + tier_up_threshold : 0);
    code_state->run_under_monitoring = run_under_monitoring;
    // (the direct entry was the replaced code's own: the engine gives this code its own, if it makes one)
    _Py_atomic_store_ptr_release(&code_state->direct, nullptr);
    // publish: entry before status (release), so a lock-free reader that sees READY sees this entry or a newer one
    _Py_atomic_store_ptr_release(&code_state->entry, entry);
    paal_cs_set_status(code_state, PAAL_CODE_READY);
    paal_rt_unlock_runtime();

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_set_thread_disabled(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }

    int disabled = PyObject_IsTrue(arg);
    if (disabled < 0) {
        return nullptr;
    }

    paal_rt_tls_disabled = disabled != 0;

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_call_u64_func(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }

    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    if (addr == 0) {
        PyErr_SetString(PyExc_ValueError, "function address must be nonzero");
        return nullptr;
    }

    typedef uint64_t (*paal_u64_func_t)();
    paal_u64_func_t func = reinterpret_cast<paal_u64_func_t>(static_cast<uintptr_t>(addr));
    uint64_t result = func();
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(result));
}


static PyMethodDef paal_rt_methods[] = {
    {
        "get_build_info",
        paal_rt_get_build_info,
        METH_NOARGS,
        PyDoc_STR("Return build and platform information for the paal runtime."),
    },
    {
        "get_long_layout",
        paal_rt_get_long_layout,
        METH_NOARGS,
        PyDoc_STR("Return the PyLongObject memory layout (offsets/constants) for the int-unbox fast path."),
    },
    {
        "get_float_layout",
        paal_rt_get_float_layout,
        METH_NOARGS,
        PyDoc_STR("Return the PyFloatObject memory layout for the float-unbox fast path."),
    },
    {
        "get_type_layout",
        paal_rt_get_type_layout,
        METH_NOARGS,
        PyDoc_STR("Return the PyTypeObject layout (tp_version_tag offset, managed-dict flag) for the method cache."),
    },
    {
        "get_object_layout",
        paal_rt_get_object_layout,
        METH_NOARGS,
        PyDoc_STR("Return the PyObject refcount / _PyStackRef / frame layout the inlined CPython internals use."),
    },
    {
        "arm_tier_up",
        paal_rt_arm_tier_up,
        METH_VARARGS,
        PyDoc_STR("Arm a READY code's recompile request for `threshold` native entries from now (0: disarm)."),
    },
    {
        "get_rote_layout",
        paal_rt_get_rote_layout,
        METH_NOARGS,
        PyDoc_STR("Return the layout the rote engine's micro-ops read beyond get_object_layout."),
    },
    {
        "get_bytecode_copies",
        paal_rt_get_bytecode_copies,
        METH_O,
        PyDoc_STR("Return every copy of a code object's bytecode (its own, then each thread's), as bytes."),
    },
    {
        "get_deopt_sentinel",
        paal_rt_get_deopt_sentinel,
        METH_NOARGS,
        PyDoc_STR("Return the address of the deopt-to-interpreter sentinel result."),
    },
    {
        "get_yield_tags",
        paal_rt_get_yield_tags,
        METH_NOARGS,
        PyDoc_STR("Return the bits set in the value a generator's native code yields (docs/61): (yield, yield from)."),
    },
    {
        "has_generic_getattr",
        paal_rt_has_generic_getattr,
        METH_O,
        PyDoc_STR("Whether a type's tp_getattro is the generic PyObject_GenericGetAttr."),
    },
    {
        "plan_instance_attr",
        paal_rt_plan_instance_attr,
        METH_VARARGS,
        PyDoc_STR("Plan an instance-value attribute cache: (version, value_offset, valid_offset) or None."),
    },
    {
        "plan_instance_method",
        paal_rt_plan_instance_method,
        METH_VARARGS,
        PyDoc_STR("Plan an ordinary-class method cache: (func, type_version, keys_version, valid_offset) or None."),
    },
    {
        "plan_class_attr",
        paal_rt_plan_class_attr,
        METH_VARARGS,
        PyDoc_STR("Plan a class receiver's attribute read: (version, meta_version, value, value_type_version) or "
                  "None."),
    },
    {
        "plan_class_value",
        paal_rt_plan_class_value,
        METH_VARARGS,
        PyDoc_STR("Plan a class attribute read through an instance: (type_version, keys_version, valid_offset, value) "
                  "or None."),
    },
    {
        "get_member_offset",
        paal_rt_get_member_offset,
        METH_O,
        PyDoc_STR("Return a __slots__ member descriptor's instance byte offset (plain object slots only)."),
    },
    {
        "install",
        _PyCFunction_CAST(paal_rt_install),
        METH_VARARGS | METH_KEYWORDS,
        PyDoc_STR("Install the paal eval-frame hook."),
    },
    {
        "uninstall",
        paal_rt_uninstall,
        METH_NOARGS,
        PyDoc_STR("Uninstall the paal eval-frame hook."),
    },
    {
        "is_installed",
        paal_rt_is_installed,
        METH_NOARGS,
        PyDoc_STR("Return whether the paal eval-frame hook is installed."),
    },
    {
        "request_tier_up",
        paal_rt_request_tier_up,
        METH_O,
        PyDoc_STR("Queue an optimizing recompile of a READY code (a callee its plans waited on has compiled)."),
    },
    {
        "set_diagnostics",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(paal_rt_set_diagnostics)),
        METH_VARARGS | METH_KEYWORDS,
        PyDoc_STR("Turn the diagnostics counters on or off (attr_misses=bool)."),
    },
    {
        "get_attr_misses",
        paal_rt_get_attr_misses,
        METH_VARARGS,
        PyDoc_STR("The counted LOAD_ATTR generic-path sites: {(code, offset): count}; get_attr_misses(True) resets."),
    },
    {
        "get_code_state",
        paal_rt_get_code_state,
        METH_O,
        PyDoc_STR("Return paal runtime state for a code object."),
    },
    {
        "plan_ctor_alloc",
        paal_rt_plan_ctor_alloc,
        METH_O,
        PyDoc_STR("Can a constructor splice allocate this class (docs/54)?"),
    },
    {
        "code_arena_stats",
        paal_rt_code_arena_stats,
        METH_NOARGS,
        PyDoc_STR("The code arena's state: {forced, chunks, used_bytes, chunk_bytes, off} (docs/56)."),
    },
    {
        "global_cells_alloc",
        paal_rt_global_cells_alloc,
        METH_O,
        PyDoc_STR("A zeroed block of global cache cells, by size in bytes: its address (docs/55)."),
    },
    {
        "global_cells_release",
        paal_rt_global_cells_release,
        METH_VARARGS,
        PyDoc_STR("Take a cell block out of the watch registry and free it (docs/55)."),
    },
    {
        "global_watch_available",
        paal_rt_global_watch_available,
        METH_NOARGS,
        PyDoc_STR("Can this interpreter watch globals dicts (a dict watcher id to spare, docs/55)?"),
    },
    {
        "plain_class_cached",
        paal_rt_plain_class_cached,
        METH_O,
        PyDoc_STR("Is this type remembered in isinstance's negative-answer table (docs/55)?"),
    },
    {
        "abc_setup",
        paal_rt_abc_setup,
        METH_VARARGS,
        PyDoc_STR("Pin abc.ABCMeta (at a version), _abc._abc_instancecheck and the _abc module - with the type of an "
                  "_abc_impl and the cache token, which its state must show - for isinstance against ABCs (docs/60). "
                  "True if answers are remembered for this pin."),
    },
    {
        "abc_remembered",
        paal_rt_abc_remembered,
        METH_VARARGS,
        PyDoc_STR("The answer remembered for an instance of a type against an ABC (docs/60), or None."),
    },
    {
        "get_generic_ops",
        paal_rt_get_generic_ops,
        METH_VARARGS,
        PyDoc_STR("The generic-op census: {(code, offset): count}; reset=True clears it (docs/54)."),
    },
    {
        "set_direct_entry",
        paal_rt_set_direct_entry,
        METH_VARARGS,
        PyDoc_STR("Give a READY code its direct entry, by address (0 takes it away): docs/80."),
    },
    {
        "direct_entry_facts",
        paal_rt_direct_entry_facts,
        METH_O,
        PyDoc_STR("What a code's direct entry is made from: sizes, addresses, the session's generation (docs/80)."),
    },
    {
        "get_entry_layout",
        paal_rt_get_entry_layout,
        METH_NOARGS,
        PyDoc_STR("The offsets and constants a direct entry reads, from this build's headers (docs/80)."),
    },
    {
        "code_state_addr",
        paal_rt_code_state_addr,
        METH_O,
        PyDoc_STR("The address of a code object's runtime state (created if need be): a known call's pin (docs/54)."),
    },
    {
        "plan_store_attr",
        paal_rt_plan_store_attr,
        METH_VARARGS,
        PyDoc_STR("Plan a STORE_ATTR cache for type.name: (kind, version, offset) or None."),
    },
    {
        "plan_slot_attr",
        paal_rt_plan_slot_attr,
        METH_VARARGS,
        PyDoc_STR("Plan a LOAD_ATTR_SLOT cache for type.name: (version, offset) or None."),
    },
    {
        "plan_getset_attr",
        paal_rt_plan_getset_attr,
        METH_VARARGS,
        PyDoc_STR("Plan a C getset_descriptor read for type.name: (version, getter_addr, closure_addr) or None."),
    },
    {
        "plan_field_store",
        paal_rt_plan_field_store,
        METH_VARARGS,
        PyDoc_STR("Plan a dataclass field's store into a fresh instance: (kind, version, offset) or None."),
    },
    {
        "plan_own_value",
        paal_rt_plan_own_value,
        METH_VARARGS,
        PyDoc_STR("Plan `obj.__dict__[name]` for instances of a type: (version, value_offset, valid_offset) or None."),
    },
    {
        "noted_type",
        paal_rt_noted_type,
        METH_O,
        nullptr,
    },
    {
        "note_type",
        paal_rt_note_type,
        METH_O,
        nullptr,
    },
    {
        "settle_noted_types",
        paal_rt_settle_noted_types,
        METH_NOARGS,
        nullptr,
    },
    {
        "noted_types_count",
        paal_rt_noted_types_count,
        METH_NOARGS,
        nullptr,
    },
    {
        "code_version",
        paal_rt_code_version,
        METH_O,
        PyDoc_STR("The function version MAKE_FUNCTION gives functions of this code object, or 0."),
    },
    {
        "type_version",
        paal_rt_type_version,
        METH_O,
        PyDoc_STR("A type's version tag, assigned if it had none; 0 when none can be."),
    },
    {
        "plan_tuple_field",
        paal_rt_plan_tuple_field,
        METH_VARARGS,
        PyDoc_STR("Plan a NamedTuple field read for type.name: (version, index) or None."),
    },
    {
        "get_frame_stack",
        paal_rt_get_frame_stack,
        METH_O,
        PyDoc_STR("Return the raw stackref bits of a frame's GC-visible slots (a test hook)."),
    },
    {
        "get_code_info",
        paal_rt_get_code_info,
        METH_O,
        PyDoc_STR("Return a stable code-object metadata snapshot."),
    },
    {
        "disable_code",
        paal_rt_disable_code,
        METH_O,
        PyDoc_STR("Disable paal runtime handling for a code object."),
    },
    {
        "entry_mode",
        paal_rt_entry_mode,
        METH_NOARGS,
        PyDoc_STR("How frames reach compiled code: 'hook', 'vectorcall', or None when nothing is installed."),
    },
    {
        "has_vectorcall_entry",
        paal_rt_has_vectorcall_entry,
        METH_O,
        PyDoc_STR("Whether a function has been given paal's vectorcall entry."),
    },
    {
        "hookless_start",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_rt_hookless_start)),
        METH_FASTCALL,
        PyDoc_STR("sys.monitoring's PY_START callback for a session installed with no eval-frame hook."),
    },
    {
        "swap_vectorcalls",
        paal_rt_swap_vectorcalls,
        METH_NOARGS,
        PyDoc_STR("Give every function put down by hookless_start the vectorcall entry, in one stop-the-world."),
    },
    {
        "pending_swaps",
        paal_rt_pending_swaps,
        METH_NOARGS,
        PyDoc_STR("How many functions are waiting for swap_vectorcalls."),
    },
    {
        "enqueue_compile_request",
        paal_rt_enqueue_compile_request,
        METH_O,
        PyDoc_STR("Queue a code object for compilation."),
    },
    {
        "get_compile_queue_length",
        paal_rt_get_compile_queue_length,
        METH_NOARGS,
        PyDoc_STR("The number of code objects waiting in the compile queue."),
    },
    {
        "take_compile_request_with_origin",
        paal_rt_take_compile_request_with_origin,
        METH_NOARGS,
        nullptr,
    },
    {
        "take_compile_request",
        _PyCFunction_CAST(paal_rt_take_compile_request),
        METH_VARARGS | METH_KEYWORDS,
        PyDoc_STR("Take one queued code object for compilation, or None."),
    },
    {
        "mark_failed",
        paal_rt_mark_failed,
        METH_VARARGS,
        PyDoc_STR("Mark a code object as failed."),
    },
    {
        "attach_code",
        paal_rt_attach_code,
        METH_VARARGS,
        PyDoc_STR("Attach executable native code to a code object."),
    },
    {
        "set_thread_disabled",
        paal_rt_set_thread_disabled,
        METH_O,
        PyDoc_STR("Enable or disable paal eval-frame handling for this thread."),
    },
    {
        "call_u64_func",
        paal_rt_call_u64_func,
        METH_O,
        PyDoc_STR("Call a no-argument native function returning uint64_t."),
    },
    {
        "get_helper_addrs",
        paal_rt_get_helper_addrs,
        METH_NOARGS,
        PyDoc_STR("Return runtime helper addresses for generated code."),
    },
    {nullptr, nullptr, 0, nullptr},
};


static int
paal_rt_exec(PyObject *module)
{
    // python.hh pins the headers we build against, but not the interpreter that loads us: the extension's ABI tag
    // (cpython-314t) is shared by every 3.14.x free-threaded release, whose internal layouts may differ. Refuse to load
    // anywhere but the pinned release rather than misread its structs.
    if (Py_Version != PAAL_PY_VERSION_HEX) {
        PyErr_Format(
            PyExc_ImportError,
            "paal._rt is pinned to CPython " PAAL_PY_VERSION " (free-threaded) but is being loaded by %s",
            Py_GetVersion());
        return -1;
    }

    if (paal_rt_find_default_function_vectorcall() < 0) {
        return -1;
    }

    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return -1;
    }

    state->installed = 0;
    _Py_atomic_store_ptr_relaxed(&state->interp, nullptr);
    state->previous_eval_frame = nullptr;
    state->generation = 0;
    state->compile_queue = PaalCodeQueue{};
    state->tier_up_queue = PaalCodeQueue{};
    state->tier_up_streak = 0;
    state->threshold = 10;
    state->call_stats = 0;
    state->code_memory_type = nullptr;
    state->next_active = nullptr;

    state->code_memory_type = reinterpret_cast<PyTypeObject *>(PyType_FromModuleAndSpec(
        module,
        &paal_code_memory_spec,
        nullptr
    ));
    if (state->code_memory_type == nullptr) {
        return -1;
    }

    if (
        PyModule_AddObjectRef(
            module,
            "CodeMemory",
            reinterpret_cast<PyObject *>(state->code_memory_type)
        ) < 0
    ) {
        return -1;
    }

    return 0;
}


static int
paal_rt_traverse(PyObject *module, visitproc visit, void *arg)
{
    PaalRtState *state = static_cast<PaalRtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        return 0;
    }

    // Per-code states live on their code objects' co_extra, not on the module - the code owns them, so the module does
    // not visit them here (and holds no reference to the codes: no leak). Only the compile queue holds code refs.
    if (paal_rt_queue_traverse(&state->tier_up_queue, visit, arg) < 0 ||
            paal_rt_queue_traverse(&state->compile_queue, visit, arg) < 0) {
        return -1;
    }

    Py_VISIT(state->code_memory_type);
    Py_VISIT(state->monitoring_disable);
    Py_VISIT(state->swap_pending);

    return 0;
}


static int
paal_rt_clear(PyObject *module)
{
    PaalRtState *state = static_cast<PaalRtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        return 0;
    }

    PaalCodeQueue detached[2];
    paal_rt_lock_runtime();
    paal_rt_detach_compile_queues(state, detached);
    // Per-code states are reaped by the co_extra freefunc when their code objects are collected, not here.
    paal_rt_unlock_runtime();
    paal_rt_release_detached_queues(detached);
    Py_CLEAR(state->code_memory_type);
    Py_CLEAR(state->monitoring_disable);
    Py_CLEAR(state->swap_pending);

    return 0;
}


static void
paal_rt_free(void *module)
{
    (void)paal_rt_clear(static_cast<PyObject *>(module));
}


static PyModuleDef_Slot paal_rt_slots[] = {
    {
        .slot = Py_mod_exec,
        .value = reinterpret_cast<void *>(paal_rt_exec),
    },
    {
        .slot = Py_mod_multiple_interpreters,
        .value = Py_MOD_MULTIPLE_INTERPRETERS_SUPPORTED,
    },
    {
        .slot = Py_mod_gil,
        .value = Py_MOD_GIL_NOT_USED,
    },
    {
        .slot = 0,
        .value = nullptr,
    },
};


static PyModuleDef paal_rt_module = {
    .m_base = PyModuleDef_HEAD_INIT,
    .m_name = "paal._rt",
    .m_doc = "Internal native runtime for paal.",
    .m_size = sizeof(PaalRtState),
    .m_methods = paal_rt_methods,
    .m_slots = paal_rt_slots,
    .m_traverse = paal_rt_traverse,
    .m_clear = paal_rt_clear,
    .m_free = paal_rt_free,
};


PyMODINIT_FUNC
PyInit__rt(void)
{
    if (paal_rt_lock == nullptr) {
        paal_rt_lock = PyThread_allocate_lock();
        if (paal_rt_lock == nullptr) {
            PyErr_SetString(PyExc_RuntimeError, "failed to allocate paal runtime lock");
            return nullptr;
        }
    }

    return PyModuleDef_Init(&paal_rt_module);
}
