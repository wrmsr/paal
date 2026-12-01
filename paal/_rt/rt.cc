#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <new>
#include <vector>

#include <sys/mman.h>
#include <unistd.h>

#include "codememory.hh"
#include "helpers.hh"
#include "plans.hh"
#include "python.hh"
#include "rt.hh"

#include "cpython/longintrepr.h"    // PyLongObject layout + _PyLong_SIGN_MASK/_NON_SIZE_BITS (int unbox fast path)
#include "internal/pycore_call.h"   // _Py_CheckFunctionResult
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
#include "internal/pycore_critical_section.h"       // PyCriticalSection (get_ll_layout)
#include "internal/pycore_interp_structs.h"         // PyInterpreterState::common_consts (get_ll_layout)
#include "internal/pycore_intrinsics.h"             // _PyIntrinsics_UnaryFunctions (get_ll_layout)
#include "internal/pycore_opcode_utils.h"           // MAKE_FUNCTION_ANNOTATE (get_ll_layout)
#include "internal/pycore_setobject.h"              // _PySet_Dummy (get_ll_layout)
#include "internal/pycore_runtime_structs.h"        // _PyRuntimeState::ref_tracer (get_ll_layout)
#include "internal/pycore_freelist_state.h"         // _Py_freelists, Py_floats_MAXFREELIST (get_ll_layout)
#include "internal/pycore_qsbr.h"                   // _qsbr_thread_state, _qsbr_shared (get_ll_layout)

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
static PyMutex paal_fast_list_mutex;
static PaalCodeState *paal_fast_states_head = nullptr;
static uint64_t paal_rt_live_generation = 0;

static inline void
paal_fast_list_link(PaalCodeState *cs)
{
    PyMutex_LockFlags(&paal_fast_list_mutex, _Py_LOCK_DONT_DETACH);
    if (!cs->fast_linked) {
        cs->fast_prev = nullptr;
        cs->fast_next = paal_fast_states_head;
        if (paal_fast_states_head != nullptr) {
            paal_fast_states_head->fast_prev = cs;
        }
        paal_fast_states_head = cs;
        cs->fast_linked = 1;
    }
    PyMutex_Unlock(&paal_fast_list_mutex);
}

static inline void
paal_fast_list_unlink(PaalCodeState *cs)
{
    PyMutex_LockFlags(&paal_fast_list_mutex, _Py_LOCK_DONT_DETACH);
    if (cs->fast_linked) {
        if (cs->fast_prev != nullptr) {
            cs->fast_prev->fast_next = cs->fast_next;
        }
        else if (paal_fast_states_head == cs) {
            paal_fast_states_head = cs->fast_next;
        }
        if (cs->fast_next != nullptr) {
            cs->fast_next->fast_prev = cs->fast_prev;
        }
        cs->fast_prev = nullptr;
        cs->fast_next = nullptr;
        cs->fast_linked = 0;
    }
    PyMutex_Unlock(&paal_fast_list_mutex);
}

static inline void
paal_fast_list_clear_all()
{
    PyMutex_LockFlags(&paal_fast_list_mutex, _Py_LOCK_DONT_DETACH);
    PaalCodeState *cur = paal_fast_states_head;
    paal_fast_states_head = nullptr;
    while (cur != nullptr) {
        PaalCodeState *nxt = cur->fast_next;
        _Py_atomic_store_ptr_release(&cur->fast_gen_entry, nullptr);
        _Py_atomic_store_ptr_release(&cur->fast_direct_entry, nullptr);
        _Py_atomic_store_ptr_release(&cur->fast_frameless_entry, nullptr);
        cur->fast_prev = nullptr;
        cur->fast_next = nullptr;
        cur->fast_linked = 0;
        cur = nxt;
    }
    PyMutex_Unlock(&paal_fast_list_mutex);
}

// Non-zero (`== interp->threads.head`) only when the current interpreter has zero user background threads
// besides the main thread and zero PAAL compile workers are currently running Python. Checked in paal/ll
// inline fast paths alongside `ob_tid == tid && ob_ref_shared == 0 && ob_mutex == 0` to elide per-object
// LOCK CMPXCHG mutex_trylock/unlock while remaining 100% safe under CPython 3.14t free-threading.
static uintptr_t paal_st_head = 0;
static uintptr_t paal_st_expected_head = 0;
static Py_ssize_t paal_st_worker_count = 0;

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
    paal_fast_list_unlink(code_state);
    Py_XDECREF(code_state->failure_reason);
    Py_XDECREF(code_state->code_mem);
    for (Py_ssize_t i = 0; i < code_state->retired_code_mem_len; i++) {
        Py_XDECREF(code_state->retired_code_mem[i]);
    }
    PyMem_RawFree(code_state->retired_code_mem);
    Py_XDECREF(code_state->metadata);
    for (Py_ssize_t i = 0; i < code_state->retired_metadata_len; i++) {
        Py_XDECREF(code_state->retired_metadata[i]);
    }
    PyMem_RawFree(code_state->retired_metadata);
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


static inline void
paal_cs_refresh_fast(PaalCodeState *cs)
{
    uint64_t live = _Py_atomic_load_uint64_relaxed(&paal_rt_live_generation);
    uint64_t gen = _Py_atomic_load_uint64_relaxed(&cs->generation);
    int status = _Py_atomic_load_int_acquire(&cs->status);
    void *entry = _Py_atomic_load_ptr_acquire(&cs->entry);
    void *direct = _Py_atomic_load_ptr_acquire(&cs->direct);
    void *frameless = _Py_atomic_load_ptr_acquire(&cs->frameless);
    uint64_t tier_up_at = _Py_atomic_load_uint64_relaxed(&cs->tier_up_at);
    bool ok = (live != 0 && gen == live && status == PAAL_CODE_READY && entry != nullptr && tier_up_at == 0);
    void *fg = ok ? entry : nullptr;
    void *fd = (ok && direct != nullptr) ? entry : nullptr;
    void *ff = (ok && frameless != nullptr) ? frameless : nullptr;
    _Py_atomic_store_ptr_release(&cs->fast_gen_entry, fg);
    _Py_atomic_store_ptr_release(&cs->fast_direct_entry, fd);
    _Py_atomic_store_ptr_release(&cs->fast_frameless_entry, ff);
    if (fg != nullptr || fd != nullptr || ff != nullptr) {
        paal_fast_list_link(cs);
    }
    else {
        paal_fast_list_unlink(cs);
    }
}


static PaalCodeState *
paal_rt_get_or_create_code_state(PaalRtState *state, PyCodeObject *code)
{
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    if (code_state != nullptr) {
        // A state from a previous install session: an already-compiled (READY) or already-failed result is
        // session-independent and reused as-is (no recompile churn). But a QUEUED state is stale - its request was
        // dropped when the prior session's queue was released - so re-count it. Adopt the current generation either way.
        uint64_t want_gen = state->generation != 0 ? state->generation : UINT64_MAX;
        uint64_t generation = _Py_atomic_load_uint64_relaxed(&code_state->generation);
        if (generation != want_gen) {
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
                _Py_atomic_store_ptr_release(&code_state->frameless, nullptr);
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
            _Py_atomic_store_uint32_relaxed(&code_state->hookless_queued, 0);
            _Py_atomic_store_uint64_relaxed(&code_state->generation, want_gen);
            paal_cs_refresh_fast(code_state);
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
    code_state->frameless = nullptr;
    code_state->fast_direct_entry = nullptr;
    code_state->fast_gen_entry = nullptr;
    code_state->fast_frameless_entry = nullptr;
    code_state->fast_prev = nullptr;
    code_state->fast_next = nullptr;
    code_state->fast_linked = 0;
    code_state->code_mem = nullptr;
    code_state->metadata = nullptr;
    code_state->native_calls = 0;
    code_state->deopts = 0;
    code_state->generation = state->generation != 0 ? state->generation : UINT64_MAX;
    code_state->tier_up_at = 0;
    code_state->tier_up_queued = 0;
    code_state->run_under_monitoring = 0;
    code_state->hookless_queued = 0;
    code_state->retired_code_mem = nullptr;
    code_state->retired_code_mem_len = 0;
    code_state->retired_code_mem_cap = 0;
    code_state->retired_metadata = nullptr;
    code_state->retired_metadata_len = 0;
    code_state->retired_metadata_cap = 0;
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

static inline bool
paal_rt_is_deopt_storm(uint64_t deopts)
{
    return (deopts % PAAL_DEOPT_STORM == 0) || (deopts % 24 == 0 && deopts <= PAAL_DEOPT_STORM * 2);
}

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
// request waits in the queue or is actively compiling on a worker thread, duplicate storm enqueues are dropped so
// multiple compile workers never race to compile stale copies of the same code object. Explicit wakeups
// (`request_tier_up`) and newly-armed `tier_up_at` thresholds arriving while in-flight transition to REQUEUE so they
// are re-enqueued atomically once the active compile finishes. The flag is read and written under the runtime lock.
// `origin` (see paal_rt_queue_push): moved into the queue when the request is queued, the caller's still when not.
enum {
    PAAL_TIER_UP_IDLE = 0,
    PAAL_TIER_UP_QUEUED = 1,
    PAAL_TIER_UP_IN_FLIGHT = 2,
    PAAL_TIER_UP_REQUEUE = 3,
};

static int
paal_rt_enqueue_code_locked(
    PaalRtState *state, PaalCodeState *code_state, PyCodeObject *code, bool tier_up, PaalRequestOrigin *origin,
    bool requeue_if_in_flight = false)
{
    if (!tier_up) {
        return paal_rt_queue_push(&state->compile_queue, code, origin);
    }
    if (code_state->tier_up_queued != PAAL_TIER_UP_IDLE) {
        if (requeue_if_in_flight && code_state->tier_up_queued == PAAL_TIER_UP_IN_FLIGHT) {
            code_state->tier_up_queued = PAAL_TIER_UP_REQUEUE;
        }
        return 0;
    }
    int rc = paal_rt_queue_push(&state->tier_up_queue, code, origin);
    if (rc == 0) {
        code_state->tier_up_queued = PAAL_TIER_UP_QUEUED;
    }
    return rc;
}


// Tier-ups first (docs/49), but not forever: after three in a row with a first compile waiting, the first compile
// goes - a program's hot path recompiles promptly, and nothing starves behind it (docs/50).
#define PAAL_TIER_UP_STREAK 3

static PaalCompileRequest
paal_rt_take_compile_request_locked(PaalRtState *state, bool mark_in_flight = false, bool *was_tier_up = nullptr)
{
    if (state->tier_up_queue.len != 0 &&
            (state->compile_queue.len == 0 || state->tier_up_streak < PAAL_TIER_UP_STREAK)) {
        state->tier_up_streak++;
        paal_rt_queue_hottest_to_head(&state->tier_up_queue, state, true);
        PaalCompileRequest request = paal_rt_queue_take(&state->tier_up_queue);
        PaalCodeState *code_state = request.code != nullptr ? paal_rt_find_code_state(state, request.code) : nullptr;
        if (code_state != nullptr) {
            code_state->tier_up_queued = mark_in_flight ? PAAL_TIER_UP_IN_FLIGHT : PAAL_TIER_UP_IDLE;
        }
        if (was_tier_up != nullptr) {
            *was_tier_up = true;
        }
        return request;
    }
    state->tier_up_streak = 0;
    paal_rt_queue_hottest_to_head(&state->compile_queue, state, false);
    if (was_tier_up != nullptr) {
        *was_tier_up = false;
    }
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
    _PyInterpreterFrame *frame, bool requeue_if_in_flight = false)
{
    PaalRequestOrigin origin = paal_rt_origin_of_frame(frame);  // (addresses only, while an exception is set)
    PyObject *resumed_with = PyErr_GetRaisedException();
    int rc = 0;
    paal_rt_lock_runtime();
    if (state->installed) {
        rc = paal_rt_enqueue_code_locked(state, code_state, code, tier_up, &origin, requeue_if_in_flight);
    }
    if ((rc < 0 || !state->installed) && revert_status >= 0) {
        paal_cs_set_status(code_state, revert_status);
    }
    paal_cs_refresh_fast(code_state);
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
__attribute__((always_inline)) static inline void
paal_rt_clear_and_pop_frame(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    if (__builtin_expect(frame->owner != FRAME_OWNED_BY_THREAD || frame->frame_obj != nullptr, 0)) {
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
    if (paal_rt_is_deopt_storm(deopts)) {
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
uint64_t paal_rt_own_monitors = 0;
static_assert(PY_MONITORING_EVENT_PY_START == 0, "PY_START is the first monitoring event");
#define PAAL_OWN_MONITORS (static_cast<uint64_t>(1) << PY_MONITORING_OPTIMIZER_ID)

// Cached clean/monitored `instrumentation_version` (high bits of `tstate->eval_breaker`, low _PY_EVAL_EVENTS_BITS zero)
// for the active session's interpreter. Any global monitoring change stops the world and advances
// `instrumentation_version` across all threads; `UINTPTR_MAX` is an impossible clean value (all low event bits set)
// used when uninitialized or switching `paal_rt_own_monitors`.
static uintptr_t paal_rt_clean_ivers = UINTPTR_MAX;
static uintptr_t paal_rt_monitored_ivers = UINTPTR_MAX;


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

__attribute__((noinline)) static bool
paal_rt_global_monitors_clean_slow(PyThreadState *tstate)
{
    static_assert(sizeof(tstate->interp->monitors) == 16, "_Py_GlobalMonitors layout changed");
    uintptr_t eb1 = _Py_atomic_load_uintptr_acquire(&tstate->eval_breaker);
    uint64_t g[2];
    memcpy(g, &tstate->interp->monitors, sizeof g);
    g[0] &= ~_Py_atomic_load_uint64_relaxed(&paal_rt_own_monitors);
    bool clean = (g[0] | g[1]) == 0;
    uintptr_t eb2 = _Py_atomic_load_uintptr_acquire(&tstate->eval_breaker);
    uintptr_t iv1 = eb1 & ~static_cast<uintptr_t>(_PY_EVAL_EVENTS_MASK);
    uintptr_t iv2 = eb2 & ~static_cast<uintptr_t>(_PY_EVAL_EVENTS_MASK);
    PaalRtState *hot = static_cast<PaalRtState *>(_Py_atomic_load_ptr_acquire(&paal_rt_hot_state));
    if (iv1 == iv2 && hot != nullptr && _Py_atomic_load_ptr_relaxed(&hot->interp) == tstate->interp) {
        if (clean) {
            _Py_atomic_store_uintptr_release(&paal_rt_clean_ivers, iv1);
        }
        else {
            _Py_atomic_store_uintptr_release(&paal_rt_monitored_ivers, iv1);
        }
    }
    return clean;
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
    _PyCoMonitoringData *m = code->_co_monitoring;
    return m != nullptr && paal_rt_local_monitors_active(m);
}


int
paal_rt_frame_wants_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (!paal_rt_monitoring_active_tstate(tstate, code)) {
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
                (code_state->run_under_monitoring || !paal_rt_monitoring_active_tstate(tstate, code))) {
            entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
            if (entry != nullptr) {
                // Tier-up: a feedback-compiled function that has now run hot is re-queued for a specialized recompile.
                // We keep running the (correct) baseline native code meanwhile; the recompile re-attaches when ready.
                uint64_t at = _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at);
                if (at != 0 || state->call_stats) {
                    uint64_t calls = paal_cs_bump(&code_state->native_calls);
                    if (at != 0 && calls >= at &&
                            _Py_atomic_compare_exchange_uint64(&code_state->tier_up_at, &at, 0)) {
                        paal_cs_refresh_fast(code_state);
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
        paal_rt_enqueue_claimed(state, entry_code_state, code, -1, true, frame, true);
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
            paal_rt_enqueue_claimed(state, code_state, code, -1, true, frame, true);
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

    bool monitored = false;
    if (__builtin_expect(throwflag == 0, 1)) {
        monitored = paal_rt_monitoring_active_tstate(tstate, code);
        if (__builtin_expect(!monitored, 1)) {
            PaalJitEntry fast = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry));
            if (__builtin_expect(fast != nullptr && !state->call_stats &&
                    _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at) == 0, 1)) {
                return paal_rt_run_native(tstate, frame, fast, code_state);
            }
        }
    }

    int status = paal_cs_status(code_state);
    if (status == PAAL_CODE_READY) {
        if (throwflag == 0 && (code_state->run_under_monitoring || !monitored)) {
            PaalJitEntry entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
            if (entry != nullptr) {
                return paal_rt_enter_ready(tstate, frame, state, code, code_state, entry);
            }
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
    PyThreadState *tstate = _PyThreadState_GET();
    if (__builtin_expect(paal_rt_tls_disabled, 0)) {
        return paal_default_function_vectorcall(func, args, nargsf, kwnames);
    }
    if (__builtin_expect(!paal_rt_global_monitors_clean(tstate), 0)) {
        PaalRtState *state = nullptr;
        PaalCodeState *cs = paal_rt_hot_code_state(
            tstate, reinterpret_cast<PyCodeObject *>(f->func_code), &state);
        if (cs == nullptr || !cs->run_under_monitoring) {
            return paal_default_function_vectorcall(func, args, nargsf, kwnames);
        }
    }
    size_t nargs = static_cast<size_t>(PyVectorcall_NARGS(nargsf));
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
        // Generators/coroutines/async generators are resumed by gen_send_ex2 (or compiled FOR_ITER/SEND stubs),
        // never through function->vectorcall, and module/class bodies have no function object at all: disable PY_START
        // so the interpreter stops firing callbacks on every call.
        PyObject *func = PyStackRef_AsPyObjectBorrow(frame->f_funcobj);
        if ((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0 ||
                func == nullptr || !PyFunction_Check(func)) {
            if (state->monitoring_disable != nullptr) {
                return Py_NewRef(state->monitoring_disable);
            }
            Py_RETURN_NONE;
        }
        if (reinterpret_cast<PyFunctionObject *>(func)->vectorcall == paal_default_function_vectorcall) {
            // Ephemeral closure factories allocate a fresh PyFunctionObject per call; stop queueing weakrefs and
            // triggering stop-the-world swaps once a single code object has already queued 64 distinct functions.
            if (_Py_atomic_load_uint32_relaxed(&code_state->hookless_queued) >= 64) {
                if (state->monitoring_disable != nullptr) {
                    return Py_NewRef(state->monitoring_disable);
                }
                Py_RETURN_NONE;
            }
            // (put down weakly: a function waiting for the entry is not kept alive by the wait - nor are the
            // objects its closure holds, which the program may expect gone as soon as it drops them)
            PyObject *ref = PyWeakref_NewRef(func, nullptr);
            if (ref == nullptr) {
                PyErr_Clear();
            }
            else {
                bool added = false;
                PyMutex_Lock(&state->swap_mutex);
                if (state->swap_pending != nullptr) {
                    Py_ssize_t before = PySet_GET_SIZE(state->swap_pending);
                    if (PySet_Add(state->swap_pending, ref) < 0) {
                        PyErr_Clear();
                    }
                    else {
                        added = PySet_GET_SIZE(state->swap_pending) > before;
                    }
                }
                PyMutex_Unlock(&state->swap_mutex);
                Py_DECREF(ref);
                if (added) {
                    _Py_atomic_add_uint32(&code_state->hookless_queued, 1);
                }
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
                (code_state->run_under_monitoring || !paal_rt_monitoring_active_tstate(tstate, code))) {
            PaalJitEntry entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->entry));
            if (entry != nullptr) {
                return paal_rt_enter_ready(tstate, frame, state, code, code_state, entry);
            }
        }
    }
    return _PyEval_EvalFrame(tstate, frame, 0);
}


__attribute__((always_inline)) static inline bool
paal_can_fast_var(
    PyObject *func,
    PyCodeObject *code,
    int total_args,
    PyObject **defaults_out,
    Py_ssize_t *missing_out,
    bool *has_varargs,
    bool *has_varkw)
{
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
        PyObject *defs = reinterpret_cast<PyFunctionObject *>(func)->func_defaults;
        Py_ssize_t miss = argcount - total_args;
        if (defs == nullptr || miss > PyTuple_GET_SIZE(defs)) {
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
// === Direct native calls (paal_rt_call_py / paal_rt_call_kw_py / paal_rt_call_vec / paal_rt_call_ex) ===

// Shared eligibility check for calling a plain Python function's compiled code directly without going through
// paal_helpers_call_{py,kw_py,ex} or PyObject_Vectorcall (docs/69, 70):
//  - thread not disabled, READY hot code state, no tier-up or call_stats, monitoring not active;
//  - argument count matches exact_args, trailing defaults, or fast *args / **kwargs;
//  - data stack, machine stack, and Python recursion depth all have room.
namespace {
struct PaalDirectCallPlan {
    PaalCodeState *code_state;
    PaalJitEntry entry;
    PyObject *defaults;
    Py_ssize_t missing;
    bool fast_varargs;
    bool fast_varkw;
};
}  // namespace

__attribute__((always_inline)) static inline bool
paal_try_direct_call_ready(
    PyThreadState *tstate,
    PyCodeObject *code,
    PaalCodeState **code_state_out,
    PaalJitEntry *entry_out)
{
    if (paal_rt_tls_disabled) {
        return false;
    }
    PaalCodeState *code_state = paal_rt_find_code_state(nullptr, code);
    if (code_state == nullptr) {
        return false;
    }
    PaalJitEntry entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry));
    uint64_t live_gen = _Py_atomic_load_uint64_relaxed(&paal_rt_live_generation);
    if (entry == nullptr || live_gen == 0 ||
            _Py_atomic_load_uint64_relaxed(&code_state->generation) != live_gen ||
            _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at) != 0 ||
            (!code_state->run_under_monitoring && paal_rt_monitoring_active_tstate(tstate, code)) ||
            !_PyThreadState_HasStackSpace(tstate, code_state->framesize) ||
            _Py_MakeRecCheck(tstate) || tstate->py_recursion_remaining <= 0) {
        return false;
    }
    *code_state_out = code_state;
    *entry_out = entry;
    return true;
}

static inline PyGenObject *
paal_make_gen_alloc_and_init_header(
    PyThreadState *tstate,
    PyFunctionObject *func_obj,
    PyCodeObject *code,
    int nlocalsplus,
    _PyStackRef func_sr)
{
    if (_PyCode_CODE(code)[0].op.code != RETURN_GENERATOR ||
            tstate->py_recursion_remaining <= 0 ||
            tstate->coroutine_origin_tracking_depth != 0) {
        return nullptr;
    }
    PyGenObject *gen = reinterpret_cast<PyGenObject *>(_Py_MakeCoro(func_obj));
    if (gen == nullptr) {
        PyErr_Clear();
        return nullptr;
    }
    _PyInterpreterFrame *gf = &gen->gi_iframe;
    gf->f_executable = PyStackRef_MakeHeapSafe(PyStackRef_FromPyObjectNew(reinterpret_cast<PyObject *>(code)));
    gf->previous = nullptr;
    gf->f_funcobj = PyStackRef_MakeHeapSafe(func_sr);
    gf->f_globals = func_obj->func_globals;
    gf->f_builtins = func_obj->func_builtins;
    gf->f_locals = nullptr;
    gf->frame_obj = nullptr;
    if (reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index == 0) {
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
paal_make_gen_in_place_window(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    _PyStackRef *args,
    int total_args,
    PyObject *defaults,
    Py_ssize_t missing,
    PyCodeObject *code,
    int nlocalsplus)
{
    PyFunctionObject *func_obj = reinterpret_cast<PyFunctionObject *>(PyStackRef_AsPyObjectBorrow(window[0]));
    PyGenObject *gen = paal_make_gen_alloc_and_init_header(tstate, func_obj, code, nlocalsplus, window[0]);
    if (gen == nullptr) {
        return nullptr;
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
    for (int i = total_args + static_cast<int>(missing); i < nlocalsplus; i++) {
        gf->localsplus[i] = PyStackRef_NULL;
    }
    gen->gi_frame_state = FRAME_CREATED;
    caller->stackpointer = window;
    return reinterpret_cast<PyObject *>(gen);
}

static inline PyObject *
paal_make_gen_in_place_borrowed(
    PyThreadState *tstate,
    PyObject *func,
    PyObject *self,
    PyObject *const *items,
    int nargs,
    PyObject *defaults,
    Py_ssize_t missing,
    PyCodeObject *code,
    int nlocalsplus)
{
    PyFunctionObject *func_obj = reinterpret_cast<PyFunctionObject *>(func);
    PyGenObject *gen = paal_make_gen_alloc_and_init_header(
        tstate, func_obj, code, nlocalsplus, PyStackRef_FromPyObjectNew(func));
    if (gen == nullptr) {
        return nullptr;
    }
    _PyInterpreterFrame *gf = &gen->gi_iframe;
    int dst = 0;
    if (self != nullptr) {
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
    return reinterpret_cast<PyObject *>(gen);
}

PyObject *
paal_rt_make_gen_direct_window(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    _PyStackRef *args,
    int total_args,
    PyObject *defaults,
    Py_ssize_t missing,
    PaalCodeState *code_state)
{
    if (paal_rt_tls_disabled ||
            _Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry) == nullptr) {
        return nullptr;
    }
    uint64_t live_gen = _Py_atomic_load_uint64_relaxed(&paal_rt_live_generation);
    PyCodeObject *code = code_state->code;
    if (live_gen == 0 || _Py_atomic_load_uint64_relaxed(&code_state->generation) != live_gen ||
            (!code_state->run_under_monitoring && paal_rt_monitoring_active_tstate(tstate, code))) {
        return nullptr;
    }
    return paal_make_gen_in_place_window(
        tstate, caller, window, args, total_args, defaults, missing, code, code_state->nlocalsplus);
}

PyObject *
paal_rt_make_gen_direct_borrowed(
    PyThreadState *tstate,
    PyObject *func,
    PyObject *self,
    PyObject *const *items,
    int nargs,
    PyObject *defaults,
    Py_ssize_t missing,
    PaalCodeState *code_state)
{
    if (paal_rt_tls_disabled ||
            _Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry) == nullptr) {
        return nullptr;
    }
    uint64_t live_gen = _Py_atomic_load_uint64_relaxed(&paal_rt_live_generation);
    PyCodeObject *code = code_state->code;
    if (live_gen == 0 || _Py_atomic_load_uint64_relaxed(&code_state->generation) != live_gen ||
            (!code_state->run_under_monitoring && paal_rt_monitoring_active_tstate(tstate, code))) {
        return nullptr;
    }
    return paal_make_gen_in_place_borrowed(
        tstate, func, self, items, nargs, defaults, missing, code, code_state->nlocalsplus);
}

__attribute__((always_inline)) static inline bool
paal_try_direct_call_plan(
    PyThreadState *tstate,
    PyObject *func,
    PyCodeObject *code,
    int total_args,
    PaalDirectCallPlan *out)
{
    PaalCodeState *code_state = nullptr;
    PaalJitEntry entry = nullptr;
    if (!paal_try_direct_call_ready(tstate, code, &code_state, &entry)) {
        return false;
    }
    PyObject *defaults = nullptr;
    Py_ssize_t missing = 0;
    bool fast_varargs = false;
    bool fast_varkw = false;
    if (!(code_state->exact_args == total_args ||
            (total_args < code_state->exact_args &&
                (defaults = reinterpret_cast<PyFunctionObject *>(func)->func_defaults) != nullptr &&
                (missing = code_state->exact_args - total_args) <= PyTuple_GET_SIZE(defaults)) ||
            paal_can_fast_var(func, code, total_args, &defaults, &missing, &fast_varargs, &fast_varkw))) {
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
paal_fill_defaults(_PyInterpreterFrame *frame, PyObject *defaults, int total_args, Py_ssize_t missing)
{
    Py_ssize_t first = PyTuple_GET_SIZE(defaults) - missing;
    for (Py_ssize_t i = 0; i < missing; i++) {
        frame->localsplus[total_args + i] = PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(defaults, first + i));
    }
}

// Per-thread scratch pool for short-lived VirtualEmptyDict / VirtualTuple(1..2) objects materialized into lazily
// pushed spliced callee frames (`paal_hir_push_callee`) and direct `*args` / `**kwargs` frames (`paal_rt_call_py`).
// Attached to `tstate->dict` via a `PyCapsule` so thread exit and interpreter shutdown release every pooled object
// cleanly while the thread is still attached.
static constexpr uintptr_t PAAL_VIRT_EMPTY_DICT = 4;
static constexpr uintptr_t PAAL_VIRT_TUPLE1 = 8;
static constexpr uintptr_t PAAL_VIRT_TUPLE2 = 12;
static constexpr int PAAL_VIRT_POOL_CAP = 8;
static constexpr int PAAL_VIRT_ACTIVE_INLINE = 64;
static constexpr uint8_t PAAL_VIRT_KIND_DICT = 0;
static constexpr uint8_t PAAL_VIRT_KIND_TUPLE1 = 1;
static constexpr uint8_t PAAL_VIRT_KIND_TUPLE2 = 2;
static const char PAAL_VIRT_POOL_CAP_NAME[] = "paal._rt.virt_pool";

struct PaalActiveVirt {
    _PyInterpreterFrame *frame;
    PyObject *obj;
    uint8_t kind;
};

struct PaalVirtPool {
    PyThreadState *tstate;
    PyObject *empty_dicts[PAAL_VIRT_POOL_CAP];
    PyObject *tuples1[PAAL_VIRT_POOL_CAP];
    PyObject *tuples2[PAAL_VIRT_POOL_CAP];
    int n_dicts;
    int n_tuples1;
    int n_tuples2;
    int n_active;
    PaalActiveVirt active_buf[PAAL_VIRT_ACTIVE_INLINE];
    std::vector<PaalActiveVirt> active_overflow;

    inline bool active_empty() const {
        return n_active == 0 && active_overflow.empty();
    }

    inline const PaalActiveVirt &active_back() const {
        return active_overflow.empty() ? active_buf[n_active - 1] : active_overflow.back();
    }

    inline void active_push(PaalActiveVirt av) {
        if (n_active < PAAL_VIRT_ACTIVE_INLINE && active_overflow.empty()) {
            active_buf[n_active++] = av;
        }
        else {
            active_overflow.push_back(av);
        }
    }

    inline void active_pop() {
        if (!active_overflow.empty()) {
            active_overflow.pop_back();
        }
        else {
            n_active--;
        }
    }
};

static thread_local PaalVirtPool *paal_tls_virt_pool PAAL_TLS_FAST = nullptr;

static void
paal_virt_pool_destroy(PyObject *cap)
{
    PaalVirtPool *pool = static_cast<PaalVirtPool *>(PyCapsule_GetPointer(cap, PAAL_VIRT_POOL_CAP_NAME));
    if (pool == nullptr) {
        PyErr_Clear();
        return;
    }
    if (paal_tls_virt_pool == pool) {
        paal_tls_virt_pool = nullptr;
    }
    for (int i = 0; i < pool->n_dicts; i++) {
        Py_DECREF(pool->empty_dicts[i]);
    }
    for (int i = 0; i < pool->n_tuples1; i++) {
        Py_DECREF(pool->tuples1[i]);
    }
    for (int i = 0; i < pool->n_tuples2; i++) {
        Py_DECREF(pool->tuples2[i]);
    }
    for (int i = 0; i < pool->n_active; i++) {
        Py_DECREF(pool->active_buf[i].obj);
    }
    for (const auto &av : pool->active_overflow) {
        Py_DECREF(av.obj);
    }
    delete pool;
}

static PaalVirtPool *
paal_virt_pool_get_slow(PyThreadState *tstate)
{
    PyObject *tdict = PyThreadState_GetDict();
    if (tdict == nullptr) {
        return nullptr;
    }
    PyObject *cap = PyDict_GetItemString(tdict, "_paal_virt_pool");
    if (cap != nullptr && PyCapsule_IsValid(cap, PAAL_VIRT_POOL_CAP_NAME)) {
        PaalVirtPool *pool = static_cast<PaalVirtPool *>(PyCapsule_GetPointer(cap, PAAL_VIRT_POOL_CAP_NAME));
        paal_tls_virt_pool = pool;
        return pool;
    }
    PaalVirtPool *pool = new (std::nothrow) PaalVirtPool{};
    if (pool == nullptr) {
        return nullptr;
    }
    pool->tstate = tstate;
    cap = PyCapsule_New(pool, PAAL_VIRT_POOL_CAP_NAME, paal_virt_pool_destroy);
    if (cap == nullptr) {
        delete pool;
        PyErr_Clear();
        return nullptr;
    }
    if (PyDict_SetItemString(tdict, "_paal_virt_pool", cap) < 0) {
        Py_DECREF(cap);
        PyErr_Clear();
        return nullptr;
    }
    Py_DECREF(cap);
    paal_tls_virt_pool = pool;
    return pool;
}

__attribute__((always_inline)) static inline PaalVirtPool *
paal_virt_pool_get(PyThreadState *tstate)
{
    PaalVirtPool *pool = paal_tls_virt_pool;
    if (pool != nullptr && pool->tstate == tstate) {
        return pool;
    }
    return paal_virt_pool_get_slow(tstate);
}

__attribute__((always_inline)) static inline PyObject *
paal_virt_take_empty_dict(PyThreadState *tstate, PaalVirtPool *&pool)
{
    if (pool == nullptr) {
        pool = paal_virt_pool_get(tstate);
    }
    if (pool != nullptr && pool->n_dicts > 0) {
        return pool->empty_dicts[--pool->n_dicts];
    }
    return PyDict_New();
}

__attribute__((always_inline)) static inline PyObject *
paal_virt_take_tuple(PyThreadState *tstate, PaalVirtPool *&pool, Py_ssize_t n)
{
    if (n == 1 || n == 2) {
        if (pool == nullptr) {
            pool = paal_virt_pool_get(tstate);
        }
        if (pool != nullptr) {
            int &cnt = (n == 1) ? pool->n_tuples1 : pool->n_tuples2;
            PyObject **arr = (n == 1) ? pool->tuples1 : pool->tuples2;
            if (cnt > 0) {
                PyObject *obj = arr[--cnt];
                if (reinterpret_cast<PyTupleObject *>(obj)->ob_hash != -1) {
                    _PyTuple_RESET_HASH_CACHE(obj);
                }
                return obj;
            }
        }
    }
    return PyTuple_New(n);
}

__attribute__((always_inline)) static inline PyObject *
paal_exec_direct_frame_var(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    PyCodeObject *code,
    PaalCodeState *code_state,
    PaalJitEntry entry,
    PaalVirtPool *pool,
    int vargs_slot,
    PyObject *vargs,
    Py_ssize_t n_vargs,
    int kwdict_slot,
    PyObject *kwdict)
{
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
        return paal_rt_make_generator(tstate, frame);
    }
    if (__builtin_expect(frame->tlbc_index != reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index, 0)) {
        if (!paal_rt_frame_to_thread_bytecode(tstate, frame)) {
            return _PyEval_EvalFrameDefault(tstate, frame, 0);
        }
    }
    _Py_CODEUNIT *bytecode = frame->instr_ptr;
    tstate->py_recursion_remaining--;
    frame->previous = tstate->current_frame;
    tstate->current_frame = frame;
    PyObject *result = entry(tstate, frame, code_state, _Py_ThreadId(), bytecode);
    paal_rt_leave_recursive_py(tstate);
    if (__builtin_expect(result == PAAL_DEOPT_SENTINEL, 0)) {
        return paal_rt_resume_in_interpreter(tstate, frame, code_state);
    }
    PyObject *drop0 = nullptr;
    PyObject *drop1 = nullptr;
    if (__builtin_expect(
            frame->owner == FRAME_OWNED_BY_THREAD && frame->frame_obj == nullptr && pool != nullptr, 1)) {
        if (kwdict != nullptr &&
                frame->localsplus[kwdict_slot].bits == reinterpret_cast<uintptr_t>(kwdict) &&
                _Py_IsOwnedByCurrentThread(kwdict) && kwdict->ob_ref_local == 1 &&
                _Py_atomic_load_ssize_relaxed(&kwdict->ob_ref_shared) == 0 &&
                PyDict_GET_SIZE(kwdict) == 0 && pool->n_dicts < PAAL_VIRT_POOL_CAP) {
            frame->localsplus[kwdict_slot] = PyStackRef_NULL;
            pool->empty_dicts[pool->n_dicts++] = kwdict;
        }
        if (vargs != nullptr && (n_vargs == 1 || n_vargs == 2) &&
                frame->localsplus[vargs_slot].bits == reinterpret_cast<uintptr_t>(vargs) &&
                _Py_IsOwnedByCurrentThread(vargs) && vargs->ob_ref_local == 1 &&
                _Py_atomic_load_ssize_relaxed(&vargs->ob_ref_shared) == 0) {
            int &cnt = (n_vargs == 1) ? pool->n_tuples1 : pool->n_tuples2;
            PyObject **arr = (n_vargs == 1) ? pool->tuples1 : pool->tuples2;
            if (cnt < PAAL_VIRT_POOL_CAP) {
                frame->localsplus[vargs_slot] = PyStackRef_NULL;
                drop0 = PyTuple_GET_ITEM(vargs, 0);
                PyTuple_SET_ITEM(vargs, 0, Py_None);
                if (n_vargs == 2) {
                    drop1 = PyTuple_GET_ITEM(vargs, 1);
                    PyTuple_SET_ITEM(vargs, 1, Py_None);
                }
                arr[cnt++] = vargs;
            }
        }
    }
    tstate->current_frame = frame->previous;
    paal_rt_clear_and_pop_frame(tstate, frame);
    if (drop0 != nullptr) {
        Py_DECREF(drop0);
        if (drop1 != nullptr) {
            Py_DECREF(drop1);
        }
    }
    return result;
}

__attribute__((always_inline)) static inline PyObject *
paal_exec_direct_frame(
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    PyCodeObject *code,
    PaalCodeState *code_state,
    PaalJitEntry entry)
{
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
        return paal_rt_make_generator(tstate, frame);
    }
    if (__builtin_expect(frame->tlbc_index != reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index, 0)) {
        if (!paal_rt_frame_to_thread_bytecode(tstate, frame)) {
            return _PyEval_EvalFrameDefault(tstate, frame, 0);  // frame has not started: ceval takes it whole
        }
    }
    _Py_CODEUNIT *bytecode = frame->instr_ptr;
    tstate->py_recursion_remaining--;
    frame->previous = tstate->current_frame;
    tstate->current_frame = frame;
    PyObject *result = entry(tstate, frame, code_state, _Py_ThreadId(), bytecode);
    paal_rt_leave_recursive_py(tstate);
    if (__builtin_expect(result == PAAL_DEOPT_SENTINEL, 0)) {
        return paal_rt_resume_in_interpreter(tstate, frame, code_state);
    }
    tstate->current_frame = frame->previous;
    paal_rt_clear_and_pop_frame(tstate, frame);
    return result;
}

// Callable heap-instance `__call__` probe (captured once at module init): when `tp->tp_call == paal_slot_tp_call`
// and `tp->tp_vectorcall_offset == 0`, calling an instance invokes `type(inst).__call__(inst, *args, **kwargs)`.
static ternaryfunc paal_slot_tp_call = nullptr;
static PyObject *paal_name_call = nullptr;

struct PaalDunderCallEntry {
    uint32_t seq;
    uint32_t version;
    PyTypeObject *tp;
    PyObject *fn;
};
static const int PAAL_DUNDER_CALL_BITS = 6;
static PaalDunderCallEntry paal_dunder_call_cache[1 << PAAL_DUNDER_CALL_BITS];

static inline size_t
paal_dunder_call_slot(PyTypeObject *tp)
{
    return static_cast<size_t>(
        (reinterpret_cast<uintptr_t>(tp) * UINT64_C(0x9E3779B97F4A7C15)) >> (64 - PAAL_DUNDER_CALL_BITS));
}


static inline PyObject *
paal_resolve_dunder_call(PyObject *callable)
{
    ternaryfunc slot = paal_slot_tp_call;
    if (slot == nullptr) {
        return nullptr;
    }
    PyTypeObject *tp = Py_TYPE(callable);
    if (tp->tp_call != slot || tp->tp_vectorcall_offset != 0) {
        return nullptr;
    }
    uint32_t ver = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
    PaalDunderCallEntry *ce = nullptr;
    if (ver != 0) {
        ce = &paal_dunder_call_cache[paal_dunder_call_slot(tp)];
        uint32_t s1 = _Py_atomic_load_uint32_acquire(&ce->seq);
        if ((s1 & 1) == 0 && s1 != 0) {
            PyTypeObject *ctp = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_relaxed(&ce->tp));
            uint32_t cv = _Py_atomic_load_uint32_relaxed(&ce->version);
            PyObject *cfn = static_cast<PyObject *>(_Py_atomic_load_ptr_relaxed(&ce->fn));
            std::atomic_thread_fence(std::memory_order_acquire);
            uint32_t s2 = _Py_atomic_load_uint32_relaxed(&ce->seq);
            if (s1 == s2 && ctp == tp && cv == ver && cfn != nullptr &&
                    _Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == ver &&
                    paal_function_is_plain(cfn)) {
                return Py_NewRef(cfn);
            }
        }
    }
    PyObject *dunder = _PyType_LookupRef(tp, paal_name_call);
    if (dunder == nullptr) {
        return nullptr;
    }
    if (Py_TYPE(dunder) == &PyFunction_Type && paal_function_is_plain(dunder)) {
        if (ce != nullptr && _PyObject_HasDeferredRefcount(dunder) &&
                _Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == ver) {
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
    return nullptr;
}


// Fast direct-entry CALL on frame window [callable, self_or_null, args...], consumed on entry (docs/69, 70).
PyObject *
paal_rt_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
    // Expand a bound method with empty self slot (ceval's _MAYBE_EXPAND_METHOD, docs/70).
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
    PyObject *dunder_ref = nullptr;
    if (Py_TYPE(callable) != &PyFunction_Type && PyStackRef_IsNull(window[1])) {
        dunder_ref = paal_resolve_dunder_call(callable);
        if (dunder_ref != nullptr) {
            callable = dunder_ref;
        }
    }
    if (Py_TYPE(callable) == &PyFunction_Type && paal_function_is_plain(callable)) {
        PyCodeObject *code = reinterpret_cast<PyCodeObject *>(
            reinterpret_cast<PyFunctionObject *>(callable)->func_code);
        int has_self = dunder_ref != nullptr ? 1 : !PyStackRef_IsNull(window[1]);
        int total_args = oparg + has_self;
        PaalDirectCallPlan plan;
        if (paal_try_direct_call_plan(tstate, callable, code, total_args, &plan)) {
            if (dunder_ref != nullptr) {
                window[1] = window[0];
                window[0] = PyStackRef_FromPyObjectSteal(dunder_ref);
                dunder_ref = nullptr;
            }
            _PyStackRef *args = window + 2 - has_self;
            if (!plan.fast_varargs && !plan.fast_varkw &&
                    __builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
                PyObject *gen = paal_make_gen_in_place_window(
                    tstate, caller, window, args, total_args, plan.defaults, plan.missing, code,
                    plan.code_state->nlocalsplus);
                if (gen != nullptr) {
                    return gen;
                }
            }
            PyObject *vargs = nullptr;
            PyObject *kwdict = nullptr;
            PaalVirtPool *pool = nullptr;
            int argcount = code->co_argcount;
            Py_ssize_t n_vargs = 0;
            bool is_gen = (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0;
            if (plan.fast_varargs) {
                n_vargs = total_args > argcount ? (total_args - argcount) : 0;
                vargs = is_gen ? PyTuple_New(n_vargs) : paal_virt_take_tuple(tstate, pool, n_vargs);
                if (vargs == nullptr) {
                    PyErr_Clear();
                    return paal_helpers_call_py(tstate, caller, window, oparg);
                }
            }
            if (plan.fast_varkw) {
                kwdict = is_gen ? PyDict_New() : paal_virt_take_empty_dict(tstate, pool);
                if (kwdict == nullptr) {
                    Py_XDECREF(vargs);
                    PyErr_Clear();
                    return paal_helpers_call_py(tstate, caller, window, oparg);
                }
            }
            int init_locals = (plan.fast_varargs || plan.fast_varkw)
                ? (argcount + (plan.fast_varargs ? 1 : 0) + (plan.fast_varkw ? 1 : 0))
                : (total_args + static_cast<int>(plan.missing));
            _PyInterpreterFrame *frame = paal_frame_push(
                tstate, window[0], code, plan.code_state->framesize, plan.code_state->nlocalsplus, init_locals, caller);
            if (plan.fast_varargs || plan.fast_varkw) {
                int pos_n = total_args < argcount ? total_args : argcount;
                for (int i = 0; i < pos_n; i++) {
                    frame->localsplus[i] = args[i];
                }
                if (plan.missing > 0) {
                    paal_fill_defaults(frame, plan.defaults, total_args, plan.missing);
                }
                int slot = argcount;
                int vargs_slot = -1;
                int kwdict_slot = -1;
                if (plan.fast_varargs) {
                    for (int i = argcount; i < total_args; i++) {
                        PyTuple_SET_ITEM(vargs, i - argcount, PyStackRef_AsPyObjectSteal(args[i]));
                    }
                    vargs_slot = slot;
                    frame->localsplus[slot++] = PyStackRef_FromPyObjectSteal(vargs);
                }
                if (plan.fast_varkw) {
                    kwdict_slot = slot;
                    frame->localsplus[slot] = PyStackRef_FromPyObjectSteal(kwdict);
                }
                caller->stackpointer = window;
                return paal_exec_direct_frame_var(
                    tstate, frame, code, plan.code_state, plan.entry, pool,
                    vargs_slot, vargs, n_vargs, kwdict_slot, kwdict);
            }
            for (int i = 0; i < total_args; i++) {
                frame->localsplus[i] = args[i];
            }
            if (plan.missing > 0) {
                paal_fill_defaults(frame, plan.defaults, total_args, plan.missing);
            }
            caller->stackpointer = window;
            return paal_exec_direct_frame(tstate, frame, code, plan.code_state, plan.entry);
        }
        // Positional call to a function with kwonly defaults (and optional *args / **kwargs, e.g. json.loads).
        if ((code->co_flags & CO_OPTIMIZED) != 0 && code->co_kwonlyargcount > 0) {
            bool has_va = (code->co_flags & CO_VARARGS) != 0;
            bool has_vk = (code->co_flags & CO_VARKEYWORDS) != 0;
            int argcount = code->co_argcount;
            if (has_va || total_args <= argcount) {
                PaalCodeState *code_state = nullptr;
                PaalJitEntry entry = nullptr;
                _PyStackRef bound[PAAL_MAX_BOUND];
                bool from_default[PAAL_MAX_BOUND];
                if (paal_try_direct_call_ready(tstate, code, &code_state, &entry)) {
                    if (dunder_ref != nullptr) {
                        window[1] = window[0];
                    }
                    _PyStackRef *args = window + 2 - has_self;
                    int pos_bind = total_args < argcount ? total_args : argcount;
                    if (paal_bind_args(
                            reinterpret_cast<PyFunctionObject *>(callable), code, args, pos_bind, nullptr,
                            bound, from_default)) {
                        int nparams = argcount + code->co_kwonlyargcount;
                        PyObject *vargs = nullptr;
                        PyObject *kwdict = nullptr;
                        PaalVirtPool *pool = nullptr;
                        Py_ssize_t n_vargs = 0;
                        bool is_gen = (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0;
                        bool alloc_ok = true;
                        if (has_va) {
                            n_vargs = total_args > argcount ? (total_args - argcount) : 0;
                            vargs = is_gen ? PyTuple_New(n_vargs) : paal_virt_take_tuple(tstate, pool, n_vargs);
                            if (vargs == nullptr) {
                                PyErr_Clear();
                                alloc_ok = false;
                            }
                        }
                        if (alloc_ok && has_vk) {
                            kwdict = is_gen ? PyDict_New() : paal_virt_take_empty_dict(tstate, pool);
                            if (kwdict == nullptr) {
                                Py_XDECREF(vargs);
                                PyErr_Clear();
                                alloc_ok = false;
                            }
                        }
                        if (alloc_ok) {
                            if (dunder_ref != nullptr) {
                                window[0] = PyStackRef_FromPyObjectSteal(dunder_ref);
                                dunder_ref = nullptr;
                            }
                            int init_locals = nparams + (has_va ? 1 : 0) + (has_vk ? 1 : 0);
                            _PyInterpreterFrame *frame = paal_frame_push(
                                tstate, window[0], code, code_state->framesize, code_state->nlocalsplus,
                                init_locals, caller);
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
                                vargs_slot = slot;
                                frame->localsplus[slot++] = PyStackRef_FromPyObjectSteal(vargs);
                            }
                            if (has_vk) {
                                kwdict_slot = slot;
                                frame->localsplus[slot] = PyStackRef_FromPyObjectSteal(kwdict);
                            }
                            caller->stackpointer = window;
                            if (has_va || has_vk) {
                                return paal_exec_direct_frame_var(
                                    tstate, frame, code, code_state, entry, pool,
                                    vargs_slot, vargs, n_vargs, kwdict_slot, kwdict);
                            }
                            return paal_exec_direct_frame(tstate, frame, code, code_state, entry);
                        }
                        for (int j = 0; j < nparams; j++) {
                            if (from_default[j]) {
                                PyStackRef_CLOSE(bound[j]);
                            }
                        }
                    }
                    if (dunder_ref != nullptr) {
                        window[1] = PyStackRef_NULL;
                    }
                }
            }
        }
    }
    if (dunder_ref == nullptr && PyStackRef_IsNull(window[1]) && oparg <= 10) {
        PyTypeObject *ctp = Py_TYPE(callable);
        if (ctp != &PyFunction_Type && ctp != &PyType_Type && ctp != &PyMethod_Type) {
            vectorcallfunc vc = PyVectorcall_Function(callable);
            if (vc != nullptr) {
                PyObject *args_o[11];
                for (int i = 0; i < oparg; i++) {
                    args_o[i + 1] = PyStackRef_AsPyObjectBorrow(window[2 + i]);
                }
                PyObject *res = vc(
                    callable, args_o + 1, static_cast<size_t>(oparg) | PY_VECTORCALL_ARGUMENTS_OFFSET, nullptr);
                res = _Py_CheckFunctionResult(tstate, callable, res, nullptr);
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
    return paal_helpers_call_py(tstate, caller, window, oparg);
}


// Fast direct-entry CALL_KW on frame window [callable, self_or_null, args..., kwnames], consumed on entry.
PyObject *
paal_rt_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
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
    PyObject *dunder_ref = nullptr;
    if (Py_TYPE(callable) != &PyFunction_Type && PyStackRef_IsNull(window[1])) {
        dunder_ref = paal_resolve_dunder_call(callable);
        if (dunder_ref != nullptr) {
            callable = dunder_ref;
        }
    }
    if (Py_TYPE(callable) == &PyFunction_Type && paal_function_is_plain(callable)) {
        PyCodeObject *code = reinterpret_cast<PyCodeObject *>(
            reinterpret_cast<PyFunctionObject *>(callable)->func_code);
        if ((code->co_flags & (CO_OPTIMIZED | CO_VARARGS | CO_VARKEYWORDS)) == CO_OPTIMIZED) {
            PaalCodeState *code_state = nullptr;
            PaalJitEntry entry = nullptr;
            if (paal_try_direct_call_ready(tstate, code, &code_state, &entry)) {
                int has_self = dunder_ref != nullptr ? 1 : !PyStackRef_IsNull(window[1]);
                if (dunder_ref != nullptr) {
                    window[1] = window[0];
                }
                int total_args = oparg + has_self;
                _PyStackRef *args = window + 2 - has_self;
                PyObject *kwnames = PyStackRef_AsPyObjectBorrow(window[2 + oparg]);
                int nkw = static_cast<int>(PyTuple_GET_SIZE(kwnames));
                _PyStackRef bound[PAAL_MAX_BOUND];
                if (paal_bind_args(
                        reinterpret_cast<PyFunctionObject *>(callable), code, args, total_args - nkw, kwnames,
                        bound, nullptr)) {
                    if (dunder_ref != nullptr) {
                        window[0] = PyStackRef_FromPyObjectSteal(dunder_ref);
                        dunder_ref = nullptr;
                    }
                    int nparams = code->co_argcount + code->co_kwonlyargcount;
                    _PyInterpreterFrame *frame = paal_frame_push(
                        tstate, window[0], code, code_state->framesize, code_state->nlocalsplus, nparams, caller);
                    for (int i = 0; i < nparams; i++) {
                        frame->localsplus[i] = bound[i];
                    }
                    caller->stackpointer = window;
                    PyStackRef_XCLOSE(window[2 + oparg]);
                    return paal_exec_direct_frame(tstate, frame, code, code_state, entry);
                }
                if (dunder_ref != nullptr) {
                    window[1] = PyStackRef_NULL;
                }
            }
        }
    }
    Py_XDECREF(dunder_ref);
    return paal_helpers_call_kw_py(tstate, caller, window, oparg);
}


// Helper to populate frame->localsplus (and optional *args tuple / **kwargs dict) from borrowed `self` + items.
__attribute__((always_inline)) static inline void
paal_fill_borrowed_args(
    _PyInterpreterFrame *frame,
    PyObject *vargs,
    PyObject *kwdict,
    int argcount,
    PyObject *self,
    PyObject *const *items,
    int nargs,
    const PaalDirectCallPlan &plan,
    int total_args)
{
    if (plan.fast_varargs || plan.fast_varkw) {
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
            if (dst < argcount) {
                frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(items[i]);
            }
            else {
                PyTuple_SET_ITEM(vargs, vdst++, Py_NewRef(items[i]));
            }
        }
        if (plan.missing > 0) {
            paal_fill_defaults(frame, plan.defaults, total_args, plan.missing);
        }
        int slot = argcount;
        if (plan.fast_varargs) {
            frame->localsplus[slot++] = PyStackRef_FromPyObjectSteal(vargs);
        }
        if (plan.fast_varkw) {
            frame->localsplus[slot] = PyStackRef_FromPyObjectSteal(kwdict);
        }
    }
    else {
        int dst = 0;
        if (self != nullptr) {
            frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(self);
        }
        for (int i = 0; i < nargs; i++) {
            frame->localsplus[dst++] = PyStackRef_FromPyObjectNew(items[i]);
        }
        if (plan.missing > 0) {
            paal_fill_defaults(frame, plan.defaults, total_args, plan.missing);
        }
    }
}


// Fast direct-entry call for an unpacked virtual *args buffer `vec = [callable, arg0..arg{nargs-1}]` of borrowed
// stackrefs on the C stack (`caller->stackpointer` is already popped below the call window). Does NOT consume `vec`.
PyObject *
paal_rt_call_vec(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *vec, int nargs)
{
    PyObject *orig_callable = PyStackRef_AsPyObjectBorrow(vec[0]);
    PyObject *callable = orig_callable;
    PyObject *self = nullptr;
    PyObject *dunder_ref = nullptr;
    if (Py_TYPE(callable) == &PyMethod_Type) {
        PyObject *func = reinterpret_cast<PyMethodObject *>(callable)->im_func;
        if (Py_TYPE(func) == &PyFunction_Type) {
            self = reinterpret_cast<PyMethodObject *>(callable)->im_self;
            callable = func;
        }
    }
    else if (Py_TYPE(callable) != &PyFunction_Type) {
        dunder_ref = paal_resolve_dunder_call(callable);
        if (dunder_ref != nullptr) {
            self = callable;
            callable = dunder_ref;
        }
    }
    int total_args = nargs + (self != nullptr ? 1 : 0);
    if (Py_TYPE(callable) == &PyFunction_Type && paal_function_is_plain(callable)) {
        PyCodeObject *code = reinterpret_cast<PyCodeObject *>(
            reinterpret_cast<PyFunctionObject *>(callable)->func_code);
        PaalDirectCallPlan plan;
        if (paal_try_direct_call_plan(tstate, callable, code, total_args, &plan)) {
            PyObject *items[12];
            for (int i = 0; i < nargs; i++) {
                items[i] = PyStackRef_AsPyObjectBorrow(vec[i + 1]);
            }
            if (!plan.fast_varargs && !plan.fast_varkw &&
                    __builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
                PyObject *gen = paal_make_gen_in_place_borrowed(
                    tstate, callable, self, items, nargs, plan.defaults, plan.missing, code,
                    plan.code_state->nlocalsplus);
                if (gen != nullptr) {
                    Py_XDECREF(dunder_ref);
                    return gen;
                }
            }
            PyObject *vargs = nullptr;
            PyObject *kwdict = nullptr;
            int argcount = code->co_argcount;
            if (plan.fast_varargs) {
                Py_ssize_t n_vargs = total_args > argcount ? (total_args - argcount) : 0;
                vargs = PyTuple_New(n_vargs);
                if (vargs == nullptr) {
                    Py_XDECREF(dunder_ref);
                    return nullptr;
                }
            }
            if (plan.fast_varkw) {
                kwdict = PyDict_New();
                if (kwdict == nullptr) {
                    Py_XDECREF(vargs);
                    Py_XDECREF(dunder_ref);
                    return nullptr;
                }
            }
            int init_locals = (plan.fast_varargs || plan.fast_varkw)
                ? (argcount + (plan.fast_varargs ? 1 : 0) + (plan.fast_varkw ? 1 : 0))
                : (total_args + static_cast<int>(plan.missing));
            _PyStackRef fn_ref = dunder_ref != nullptr
                ? PyStackRef_FromPyObjectSteal(dunder_ref)
                : PyStackRef_FromPyObjectNew(callable);
            _PyInterpreterFrame *frame = paal_frame_push(
                tstate, fn_ref, code, plan.code_state->framesize,
                plan.code_state->nlocalsplus, init_locals, caller);
            paal_fill_borrowed_args(frame, vargs, kwdict, argcount, self, items, nargs, plan, total_args);
            return paal_exec_direct_frame(tstate, frame, code, plan.code_state, plan.entry);
        }
    }
    if (dunder_ref != nullptr) {
        Py_DECREF(dunder_ref);
        callable = orig_callable;
        self = nullptr;
        total_args = nargs;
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


// Fast direct-entry CALL_FUNCTION_EX on lent frame window [func, self_or_null, callargs, kwargs_or_null].
// Accepts both exact tuple and thread-owned non-shared exact list `callargs` (e.g. `f(a, *rest)`), and optional
// `window[1]` bound self from `VirtualBoundMethod` (`CallEx(bound=True)`) without allocating a `PyMethodObject`.
PyObject *
paal_rt_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window)
{
    PyObject *func = PyStackRef_AsPyObjectBorrow(window[0]);
    PyObject *bound_self = PyStackRef_IsNull(window[1]) ? nullptr : PyStackRef_AsPyObjectBorrow(window[1]);
    PyObject *callargs = PyStackRef_AsPyObjectBorrow(window[2]);
    PyObject *kwargs = PyStackRef_IsNull(window[3]) ? nullptr : PyStackRef_AsPyObjectBorrow(window[3]);
    PyObject *const *items = nullptr;
    int nargs = -1;
    if (PyTuple_CheckExact(callargs)) {
        Py_ssize_t sz = PyTuple_GET_SIZE(callargs);
        if (sz <= 8) {
            items = _PyTuple_ITEMS(callargs);
            nargs = static_cast<int>(sz);
        }
    }
    else if (PyList_CheckExact(callargs) &&
            _Py_IsOwnedByCurrentThread(callargs) && !_PyObject_GC_IS_SHARED(callargs)) {
        Py_ssize_t sz = PyList_GET_SIZE(callargs);
        if (sz <= 8) {
            items = _PyList_ITEMS(callargs);
            nargs = static_cast<int>(sz);
        }
    }
    if (nargs >= 0 &&
            (kwargs == nullptr || (PyDict_CheckExact(kwargs) && PyDict_GET_SIZE(kwargs) == 0))) {
        PyObject *target = func;
        PyObject *self = bound_self;
        PyObject *dunder_ref = nullptr;
        if (self == nullptr && Py_TYPE(func) == &PyMethod_Type) {
            target = reinterpret_cast<PyMethodObject *>(func)->im_func;
            self = reinterpret_cast<PyMethodObject *>(func)->im_self;
        }
        else if (self == nullptr && Py_TYPE(func) != &PyFunction_Type) {
            dunder_ref = paal_resolve_dunder_call(func);
            if (dunder_ref != nullptr) {
                self = func;
                target = dunder_ref;
            }
        }
        if (Py_TYPE(target) == &PyFunction_Type && paal_function_is_plain(target)) {
            PyCodeObject *code = reinterpret_cast<PyCodeObject *>(
                reinterpret_cast<PyFunctionObject *>(target)->func_code);
            int total_args = nargs + (self != nullptr ? 1 : 0);
            PaalDirectCallPlan plan;
            if (paal_try_direct_call_plan(tstate, target, code, total_args, &plan)) {
                if (!plan.fast_varargs && !plan.fast_varkw &&
                        __builtin_expect(
                            (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
                    PyObject *gen = paal_make_gen_in_place_borrowed(
                        tstate, target, self, items, nargs, plan.defaults, plan.missing, code,
                        plan.code_state->nlocalsplus);
                    if (gen != nullptr) {
                        Py_XDECREF(dunder_ref);
                        return gen;
                    }
                }
                PyObject *vargs = nullptr;
                PyObject *kwdict = nullptr;
                int argcount = code->co_argcount;
                bool alloc_ok = true;
                if (plan.fast_varargs) {
                    Py_ssize_t n_vargs = total_args > argcount ? (total_args - argcount) : 0;
                    vargs = PyTuple_New(n_vargs);
                    if (vargs == nullptr) {
                        PyErr_Clear();
                        alloc_ok = false;
                    }
                }
                if (alloc_ok && plan.fast_varkw) {
                    kwdict = PyDict_New();
                    if (kwdict == nullptr) {
                        Py_XDECREF(vargs);
                        PyErr_Clear();
                        alloc_ok = false;
                    }
                }
                if (alloc_ok) {
                    int init_locals = (plan.fast_varargs || plan.fast_varkw)
                        ? (argcount + (plan.fast_varargs ? 1 : 0) + (plan.fast_varkw ? 1 : 0))
                        : (total_args + static_cast<int>(plan.missing));
                    _PyStackRef fn_ref = dunder_ref != nullptr
                        ? PyStackRef_FromPyObjectSteal(dunder_ref)
                        : PyStackRef_FromPyObjectNew(target);
                    _PyInterpreterFrame *frame = paal_frame_push(
                        tstate, fn_ref, code, plan.code_state->framesize,
                        plan.code_state->nlocalsplus, init_locals, caller);
                    paal_fill_borrowed_args(frame, vargs, kwdict, argcount, self, items, nargs, plan, total_args);
                    return paal_exec_direct_frame(tstate, frame, code, plan.code_state, plan.entry);
                }
            }
        }
        Py_XDECREF(dunder_ref);
    }
    if (bound_self != nullptr) {
        PyObject *method = PyMethod_New(func, bound_self);
        if (method == nullptr) {
            return nullptr;
        }
        _PyStackRef tmp[4] = {
            PyStackRef_FromPyObjectBorrow(method),
            PyStackRef_NULL,
            window[2],
            window[3],
        };
        PyObject *res = paal_helpers_call_ex(tstate, caller, tmp);
        Py_DECREF(method);
        return res;
    }
    return paal_helpers_call_ex(tstate, caller, window);
}


// Portable dynamic offset discovery for `functools.partial` (func, args, keywords) via PyMemberDescrObject.
static PyTypeObject *paal_partial_type = nullptr;
static Py_ssize_t paal_partial_func_off = -1;
static Py_ssize_t paal_partial_args_off = -1;
static Py_ssize_t paal_partial_kw_off = -1;

static Py_ssize_t
paal_member_obj_offset(PyTypeObject *tp, const char *name)
{
    PyObject *key = PyUnicode_FromString(name);
    if (key == nullptr) {
        PyErr_Clear();
        return -1;
    }
    PyObject *descr = _PyType_LookupRef(tp, key);
    Py_DECREF(key);
    if (descr == nullptr) {
        if (PyErr_Occurred()) {
            PyErr_Clear();
        }
        return -1;
    }
    Py_ssize_t off = -1;
    if (Py_TYPE(descr) == &PyMemberDescr_Type) {
        PyMemberDescrObject *md = reinterpret_cast<PyMemberDescrObject *>(descr);
        PyMemberDef *dm = md->d_member;
        if ((dm->type == Py_T_OBJECT_EX || dm->type == _Py_T_OBJECT) && dm->offset > 0 &&
                PyType_IsSubtype(tp, md->d_common.d_type)) {
            off = dm->offset;
        }
    }
    Py_DECREF(descr);
    return off;
}

bool
paal_partial_setup(PyTypeObject *partial_type)
{
    if (partial_type == nullptr) {
        return false;
    }
    if (_Py_atomic_load_ptr_acquire(&paal_partial_type) == partial_type) {
        return true;
    }
    Py_ssize_t f_off = paal_member_obj_offset(partial_type, "func");
    Py_ssize_t a_off = paal_member_obj_offset(partial_type, "args");
    Py_ssize_t k_off = paal_member_obj_offset(partial_type, "keywords");
    if (f_off <= 0 || a_off <= 0 || k_off <= 0) {
        return false;
    }
    paal_rt_lock_runtime();
    if (paal_partial_type == nullptr) {
        paal_partial_func_off = f_off;
        paal_partial_args_off = a_off;
        paal_partial_kw_off = k_off;
        Py_INCREF(partial_type);
        _Py_atomic_store_ptr_release(&paal_partial_type, partial_type);
    }
    bool ok = paal_partial_type == partial_type;
    paal_rt_unlock_runtime();
    return ok;
}


// Fused `ctor(map(fn, seq))`: `args_buf` carries 3 stackrefs [ctor, fn, seq] stolen by this helper (caller's
// stackpointer is already popped below the 6-slot window). When `ctor` is exact `list` or `tuple`, `seq` is exact
// `list` or `tuple`, and `fn` (optionally wrapped in `functools.partial` / bound method / callable instance) targets
// a compiled direct-entry function, loops directly over `seq` invoking `paal_exec_direct_frame` per element without
// allocating `map`, `list_iterator`/`tuple_iterator`, or traversing `map_next -> partial_vectorcall -> paal_eval_frame`.
PyObject *
paal_rt_call_map_ctor(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *args_buf)
{
    PyObject *ctor = PyStackRef_AsPyObjectSteal(args_buf[0]);
    PyObject *fn_obj = PyStackRef_AsPyObjectSteal(args_buf[1]);
    PyObject *seq_obj = PyStackRef_AsPyObjectSteal(args_buf[2]);

    bool is_list_ctor = (ctor == reinterpret_cast<PyObject *>(&PyList_Type));
    bool is_tuple_ctor = (ctor == reinterpret_cast<PyObject *>(&PyTuple_Type));
    bool is_seq_tuple = PyTuple_CheckExact(seq_obj);
    bool is_seq_list = !is_seq_tuple && PyList_CheckExact(seq_obj);

    if ((is_list_ctor || is_tuple_ctor) && (is_seq_tuple || is_seq_list)) {
        PyObject *inner = fn_obj;
        PyObject *p_args_ref = nullptr;
        PyObject *orig_p_func = nullptr;
        PyObject *orig_p_kw = nullptr;
        PyObject *const *prefix_items = nullptr;
        int n_prefix = 0;
        bool is_partial = false;

        PyTypeObject *pt = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_partial_type));
        if (pt != nullptr && Py_TYPE(fn_obj) == pt) {
            PyObject *pf = *reinterpret_cast<PyObject **>(reinterpret_cast<char *>(fn_obj) + paal_partial_func_off);
            PyObject *pa = *reinterpret_cast<PyObject **>(reinterpret_cast<char *>(fn_obj) + paal_partial_args_off);
            PyObject *pk = *reinterpret_cast<PyObject **>(reinterpret_cast<char *>(fn_obj) + paal_partial_kw_off);
            if (pf != nullptr && pa != nullptr && PyTuple_CheckExact(pa) && PyTuple_GET_SIZE(pa) <= 4 &&
                    (pk == nullptr || (PyDict_CheckExact(pk) && PyDict_GET_SIZE(pk) == 0))) {
                inner = pf;
                p_args_ref = Py_NewRef(pa);
                orig_p_func = pf;
                orig_p_kw = pk;
                prefix_items = _PyTuple_ITEMS(pa);
                n_prefix = static_cast<int>(PyTuple_GET_SIZE(pa));
                is_partial = true;
            }
        }

        PyObject *target = inner;
        PyObject *self_obj = nullptr;
        PyObject *dunder_ref = nullptr;
        if (Py_TYPE(inner) == &PyMethod_Type) {
            target = reinterpret_cast<PyMethodObject *>(inner)->im_func;
            self_obj = reinterpret_cast<PyMethodObject *>(inner)->im_self;
        }
        else if (Py_TYPE(inner) != &PyFunction_Type) {
            dunder_ref = paal_resolve_dunder_call(inner);
            if (dunder_ref != nullptr) {
                self_obj = inner;
                target = dunder_ref;
            }
        }

        if (Py_TYPE(target) == &PyFunction_Type && paal_function_is_plain(target)) {
            PyCodeObject *code = reinterpret_cast<PyCodeObject *>(
                reinterpret_cast<PyFunctionObject *>(target)->func_code);
            int has_self = self_obj != nullptr ? 1 : 0;
            int total_args = has_self + n_prefix + 1;
            PaalDirectCallPlan plan;
            if (paal_try_direct_call_plan(tstate, target, code, total_args, &plan) &&
                    !plan.fast_varargs && !plan.fast_varkw &&
                    (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) == 0) {
                Py_INCREF(target);
                Py_XINCREF(self_obj);
                PyObject *orig_code = reinterpret_cast<PyObject *>(code);
                PyObject *orig_defaults = plan.defaults;
                int init_locals = total_args + static_cast<int>(plan.missing);
                uintptr_t clean_ivers = _Py_atomic_load_uintptr_relaxed(&paal_rt_clean_ivers);
                bool direct_ok = true;

                auto check_direct_still_ok = [&]() -> bool {
                    if (!direct_ok) {
                        return false;
                    }
                    if (_Py_atomic_load_ptr_relaxed(&plan.code_state->fast_direct_entry) != plan.entry ||
                            reinterpret_cast<PyFunctionObject *>(target)->func_code != orig_code ||
                            reinterpret_cast<PyFunctionObject *>(target)->func_defaults != orig_defaults ||
                            !paal_function_is_plain(target) ||
                            _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) != clean_ivers ||
                            _Py_MakeRecCheck(tstate) || tstate->py_recursion_remaining <= 0) {
                        direct_ok = false;
                        return false;
                    }
                    if (is_partial) {
                        PyObject *pf = *reinterpret_cast<PyObject **>(
                            reinterpret_cast<char *>(fn_obj) + paal_partial_func_off);
                        PyObject *pa = *reinterpret_cast<PyObject **>(
                            reinterpret_cast<char *>(fn_obj) + paal_partial_args_off);
                        PyObject *pk = *reinterpret_cast<PyObject **>(
                            reinterpret_cast<char *>(fn_obj) + paal_partial_kw_off);
                        if (pf != orig_p_func || pa != p_args_ref || pk != orig_p_kw ||
                                (pk != nullptr && PyDict_GET_SIZE(pk) != 0)) {
                            direct_ok = false;
                            return false;
                        }
                    }
                    return true;
                };

                PyObject *result = nullptr;
                if (is_seq_tuple) {
                    Py_ssize_t n = PyTuple_GET_SIZE(seq_obj);
                    PyObject *out = is_list_ctor ? PyList_New(n) : PyTuple_New(n);
                    if (out != nullptr) {
                        bool ok = true;
                        for (Py_ssize_t i = 0; i < n; i++) {
                            PyObject *item = PyTuple_GET_ITEM(seq_obj, i);
                            PyObject *val = nullptr;
                            if (i == 0 || check_direct_still_ok()) {
                                _PyInterpreterFrame *frame = paal_frame_push(
                                    tstate, PyStackRef_FromPyObjectNew(target), code, plan.code_state->framesize,
                                    plan.code_state->nlocalsplus, init_locals, caller);
                                int slot = 0;
                                if (has_self) {
                                    frame->localsplus[slot++] = PyStackRef_FromPyObjectNew(self_obj);
                                }
                                for (int j = 0; j < n_prefix; j++) {
                                    frame->localsplus[slot++] = PyStackRef_FromPyObjectNew(prefix_items[j]);
                                }
                                frame->localsplus[slot] = PyStackRef_FromPyObjectNew(item);
                                if (plan.missing > 0) {
                                    paal_fill_defaults(frame, plan.defaults, total_args, plan.missing);
                                }
                                val = paal_exec_direct_frame(tstate, frame, code, plan.code_state, plan.entry);
                            }
                            else {
                                val = PyObject_Vectorcall(fn_obj, &item, 1, nullptr);
                            }
                            if (val == nullptr) {
                                Py_DECREF(out);
                                ok = false;
                                break;
                            }
                            if (is_list_ctor) {
                                PyList_SET_ITEM(out, i, val);
                            }
                            else {
                                PyTuple_SET_ITEM(out, i, val);
                            }
                        }
                        if (ok) {
                            result = out;
                        }
                    }
                }
                else {
                    PyObject *out_list = PyList_New(0);
                    if (out_list != nullptr) {
                        bool ok = true;
                        for (Py_ssize_t i = 0; ; i++) {
                            PyObject *item = nullptr;
                            Py_BEGIN_CRITICAL_SECTION(seq_obj);
                            if (i < PyList_GET_SIZE(seq_obj)) {
                                item = Py_NewRef(PyList_GET_ITEM(seq_obj, i));
                            }
                            Py_END_CRITICAL_SECTION();
                            if (item == nullptr) {
                                break;
                            }
                            PyObject *val = nullptr;
                            if (i == 0 || check_direct_still_ok()) {
                                _PyInterpreterFrame *frame = paal_frame_push(
                                    tstate, PyStackRef_FromPyObjectNew(target), code, plan.code_state->framesize,
                                    plan.code_state->nlocalsplus, init_locals, caller);
                                int slot = 0;
                                if (has_self) {
                                    frame->localsplus[slot++] = PyStackRef_FromPyObjectNew(self_obj);
                                }
                                for (int j = 0; j < n_prefix; j++) {
                                    frame->localsplus[slot++] = PyStackRef_FromPyObjectNew(prefix_items[j]);
                                }
                                frame->localsplus[slot] = PyStackRef_FromPyObjectSteal(item);
                                if (plan.missing > 0) {
                                    paal_fill_defaults(frame, plan.defaults, total_args, plan.missing);
                                }
                                val = paal_exec_direct_frame(tstate, frame, code, plan.code_state, plan.entry);
                            }
                            else {
                                val = PyObject_Vectorcall(fn_obj, &item, 1, nullptr);
                                Py_DECREF(item);
                            }
                            if (val == nullptr) {
                                Py_DECREF(out_list);
                                ok = false;
                                break;
                            }
                            if (_PyList_AppendTakeRef(reinterpret_cast<PyListObject *>(out_list), val) < 0) {
                                Py_DECREF(out_list);
                                ok = false;
                                break;
                            }
                        }
                        if (ok) {
                            if (is_tuple_ctor) {
                                result = PyList_AsTuple(out_list);
                                Py_DECREF(out_list);
                            }
                            else {
                                result = out_list;
                            }
                        }
                    }
                }
                Py_XDECREF(self_obj);
                Py_DECREF(target);
                Py_XDECREF(dunder_ref);
                Py_XDECREF(p_args_ref);
                Py_DECREF(seq_obj);
                Py_DECREF(fn_obj);
                Py_DECREF(ctor);
                return result;
            }
        }
        Py_XDECREF(dunder_ref);
        Py_XDECREF(p_args_ref);
    }

    PyObject *m = PyObject_CallFunctionObjArgs(
        reinterpret_cast<PyObject *>(&PyMap_Type), fn_obj, seq_obj, nullptr);
    Py_DECREF(seq_obj);
    Py_DECREF(fn_obj);
    if (m == nullptr) {
        Py_DECREF(ctor);
        return nullptr;
    }
    PyObject *res = PyObject_CallOneArg(ctor, m);
    Py_DECREF(m);
    Py_DECREF(ctor);
    return res;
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
    if (paal_rt_tls_disabled) {
        return PAAL_GEN_NOT_TAKEN;
    }
    PaalCodeState *code_state = paal_rt_find_code_state(nullptr, code);
    if (code_state == nullptr) {
        return PAAL_GEN_NOT_TAKEN;
    }
    PaalJitEntry entry = reinterpret_cast<PaalJitEntry>(_Py_atomic_load_ptr_acquire(&code_state->fast_gen_entry));
    uint64_t live_gen = _Py_atomic_load_uint64_relaxed(&paal_rt_live_generation);
    if (entry == nullptr || live_gen == 0 ||
            _Py_atomic_load_uint64_relaxed(&code_state->generation) != live_gen ||
            (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) != 0 ||
            (!code_state->run_under_monitoring && paal_rt_monitoring_active_tstate(tstate, code)) ||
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
    if (paal_rt_is_deopt_storm(deopts)) {
        paal_rt_enqueue_claimed(state, caller_state, caller_code, -1, true, caller);
    }
}


// Lazily materialize a spliced callee's physical frame on the thread's data stack before an un-inlined call-out
// (or before finishing a nested spliced chain). `values` holds `nlocals` stackrefs followed by `nstack` stackrefs;
// each non-null entry is duplicated via PyStackRef_FromPyObjectNew so the pushed frame owns its own references.
// Links `frame->previous = prev`, makes `frame` current, and takes one Python recursion-depth slot. Returns nullptr
// with an exception set (RecursionError / MemoryError) on failure, leaving `tstate->current_frame` unchanged.
static inline bool
paal_is_virt_tag(_PyStackRef v)
{
    uintptr_t b = v.bits;
    return b == PAAL_VIRT_EMPTY_DICT || b == PAAL_VIRT_TUPLE1 || b == PAAL_VIRT_TUPLE2;
}

__attribute__((always_inline)) static inline PyObject *
paal_virt_alloc(
    PyThreadState *tstate,
    PaalVirtPool *&pool,
    _PyInterpreterFrame *frame,
    _PyStackRef *values,
    int &extra_idx,
    uintptr_t tag,
    bool borrowed,
    int &pushed_active)
{
    if (borrowed && pool == nullptr) {
        pool = paal_virt_pool_get(tstate);
        if (pool == nullptr) {
            if (!PyErr_Occurred()) {
                PyErr_NoMemory();
            }
            return nullptr;
        }
    }
    PyObject *obj = nullptr;
    uint8_t kind = PAAL_VIRT_KIND_DICT;
    if (tag == PAAL_VIRT_EMPTY_DICT) {
        if (borrowed && pool->n_dicts > 0) {
            obj = pool->empty_dicts[--pool->n_dicts];
        }
        else {
            obj = PyDict_New();
            if (obj == nullptr) {
                return nullptr;
            }
        }
        kind = PAAL_VIRT_KIND_DICT;
    }
    else {
        int k = (tag == PAAL_VIRT_TUPLE1) ? 1 : 2;
        kind = (k == 1) ? PAAL_VIRT_KIND_TUPLE1 : PAAL_VIRT_KIND_TUPLE2;
        if (borrowed) {
            int &cnt = (k == 1) ? pool->n_tuples1 : pool->n_tuples2;
            PyObject **arr = (k == 1) ? pool->tuples1 : pool->tuples2;
            if (cnt > 0) {
                obj = arr[--cnt];
                if (reinterpret_cast<PyTupleObject *>(obj)->ob_hash != -1) {
                    _PyTuple_RESET_HASH_CACHE(obj);
                }
            }
        }
        if (obj == nullptr) {
            obj = PyTuple_New(k);
            if (obj == nullptr) {
                return nullptr;
            }
        }
        for (int j = 0; j < k; j++) {
            PyObject *elem = PyStackRef_AsPyObjectBorrow(values[extra_idx++]);
            PyTuple_SET_ITEM(obj, j, Py_NewRef(elem));
        }
    }
    if (borrowed) {
        pool->active_push(PaalActiveVirt{frame, obj, kind});
        pushed_active++;
    }
    return obj;
}

static void
paal_virt_rollback(PaalVirtPool *pool, int pushed_active)
{
    if (pool == nullptr) {
        return;
    }
    while (pushed_active-- > 0 && !pool->active_empty()) {
        PyObject *obj = pool->active_back().obj;
        pool->active_pop();
        Py_DECREF(obj);
    }
}

__attribute__((always_inline)) static inline void
paal_virt_recycle_frame(PaalVirtPool *pool, _PyInterpreterFrame *f)
{
    if (pool == nullptr || pool->active_empty()) {
        return;
    }
    while (!pool->active_empty() && pool->active_back().frame == f) {
        PaalActiveVirt av = pool->active_back();
        pool->active_pop();
        PyObject *obj = av.obj;
        if (_Py_IsOwnedByCurrentThread(obj) && obj->ob_ref_local == 1 &&
                _Py_atomic_load_ssize_relaxed(&obj->ob_ref_shared) == 0) {
            if (av.kind == PAAL_VIRT_KIND_DICT) {
                if (PyDict_GET_SIZE(obj) == 0 && pool->n_dicts < PAAL_VIRT_POOL_CAP) {
                    pool->empty_dicts[pool->n_dicts++] = obj;
                    continue;
                }
            }
            else {
                int k = (av.kind == PAAL_VIRT_KIND_TUPLE1) ? 1 : 2;
                int &cnt = (k == 1) ? pool->n_tuples1 : pool->n_tuples2;
                PyObject **arr = (k == 1) ? pool->tuples1 : pool->tuples2;
                if (cnt < PAAL_VIRT_POOL_CAP) {
                    PyObject *old0 = PyTuple_GET_ITEM(obj, 0);
                    PyTuple_SET_ITEM(obj, 0, Py_None);
                    PyObject *old1 = nullptr;
                    if (k == 2) {
                        old1 = PyTuple_GET_ITEM(obj, 1);
                        PyTuple_SET_ITEM(obj, 1, Py_None);
                    }
                    arr[cnt++] = obj;
                    Py_DECREF(old0);
                    if (old1 != nullptr) {
                        Py_DECREF(old1);
                    }
                    continue;
                }
            }
        }
        Py_DECREF(obj);
    }
}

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
    int take = static_cast<int>((shape >> 56) & 0x3F);
    bool has_virt = ((shape >> 62) & 1) != 0;
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(reinterpret_cast<PyFunctionObject *>(func)->func_code);
    _PyInterpreterFrame *frame = nullptr;
    bool borrowed = false;
    PaalVirtPool *pool = nullptr;
    int extra_idx = nlocals + nstack;
    int pushed_active = 0;

    if (!_Py_MakeRecCheck(tstate) && tstate->py_recursion_remaining > 0 &&
            _PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        borrowed = true;
        tstate->py_recursion_remaining--;
        PyObject **saved_top = tstate->datastack_top;
        frame = reinterpret_cast<_PyInterpreterFrame *>(saved_top);
        tstate->datastack_top = saved_top + code->co_framesize;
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
        if (!has_virt) {
            for (int i = 0; i < nlocals; i++) {
                _PyStackRef v = values[i];
                frame->localsplus[i] = PyStackRef_IsNull(v)
                    ? PyStackRef_NULL
                    : PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
            }
        }
        else {
            for (int i = 0; i < nlocals; i++) {
                _PyStackRef v = values[i];
                if (PyStackRef_IsNull(v)) {
                    frame->localsplus[i] = PyStackRef_NULL;
                }
                else if (paal_is_virt_tag(v)) {
                    PyObject *vo = paal_virt_alloc(
                        tstate, pool, frame, values, extra_idx, v.bits, true, pushed_active);
                    if (vo == nullptr) {
                        paal_virt_rollback(pool, pushed_active);
                        tstate->datastack_top = saved_top;
                        tstate->py_recursion_remaining++;
                        return nullptr;
                    }
                    frame->localsplus[i] = (pool != nullptr)
                        ? PyStackRef_FromPyObjectBorrow(vo)
                        : PyStackRef_FromPyObjectSteal(vo);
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
            if (PyStackRef_IsNull(v)) {
                argbuf[i] = PyStackRef_None;
            }
            else if (paal_is_virt_tag(v)) {
                PyObject *vo = paal_virt_alloc(tstate, pool, nullptr, values, extra_idx, v.bits, false, pushed_active);
                if (vo == nullptr) {
                    for (int j = 0; j < i; j++) {
                        PyStackRef_CLOSE(argbuf[j]);
                    }
                    if (argbuf != small_args) {
                        PyMem_Free(argbuf);
                    }
                    paal_rt_leave_recursive_py(tstate);
                    return nullptr;
                }
                argbuf[i] = PyStackRef_FromPyObjectSteal(vo);
            }
            else {
                argbuf[i] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
            }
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
            if (PyStackRef_IsNull(v)) {
                frame->localsplus[i] = PyStackRef_NULL;
            }
            else if (paal_is_virt_tag(v)) {
                PyObject *vo = paal_virt_alloc(tstate, pool, nullptr, values, extra_idx, v.bits, false, pushed_active);
                if (vo == nullptr) {
                    frame->stackpointer = frame->localsplus + code->co_nlocalsplus;
                    paal_rt_clear_and_pop_frame(tstate, frame);
                    paal_rt_leave_recursive_py(tstate);
                    return nullptr;
                }
                frame->localsplus[i] = PyStackRef_FromPyObjectSteal(vo);
            }
            else {
                frame->localsplus[i] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
            }
        }
    }

    _PyStackRef *stack = frame->localsplus + code->co_nlocalsplus;
    int borrow_end = borrowed ? (nstack - take) : 0;
    for (int i = 0; i < borrow_end; i++) {
        _PyStackRef v = values[nlocals + i];
        if (PyStackRef_IsNull(v)) {
            stack[i] = PyStackRef_NULL;
        }
        else if (paal_is_virt_tag(v)) {
            PyObject *vo = paal_virt_alloc(tstate, pool, frame, values, extra_idx, v.bits, true, pushed_active);
            if (vo == nullptr) {
                paal_virt_rollback(pool, pushed_active);
                tstate->datastack_top = reinterpret_cast<PyObject **>(frame);
                tstate->py_recursion_remaining++;
                return nullptr;
            }
            stack[i] = (pool != nullptr) ? PyStackRef_FromPyObjectBorrow(vo) : PyStackRef_FromPyObjectSteal(vo);
        }
        else {
            stack[i] = PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
        }
    }
    for (int i = borrow_end; i < nstack; i++) {
        _PyStackRef v = values[nlocals + i];
        if (PyStackRef_IsNull(v)) {
            stack[i] = PyStackRef_NULL;
        }
        else if (paal_is_virt_tag(v)) {
            PyObject *vo = paal_virt_alloc(tstate, pool, nullptr, values, extra_idx, v.bits, false, pushed_active);
            if (vo == nullptr) {
                for (int j = borrow_end; j < i; j++) {
                    PyStackRef_XCLOSE(stack[j]);
                }
                if (borrowed) {
                    paal_virt_rollback(pool, pushed_active);
                    tstate->datastack_top = reinterpret_cast<PyObject **>(frame);
                    tstate->py_recursion_remaining++;
                }
                else {
                    frame->stackpointer = stack;
                    paal_rt_clear_and_pop_frame(tstate, frame);
                    paal_rt_leave_recursive_py(tstate);
                }
                return nullptr;
            }
            stack[i] = PyStackRef_FromPyObjectSteal(vo);
        }
        else {
            stack[i] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
        }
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
    int depth = 0;
    _PyInterpreterFrame *outermost = callee;
    for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
        if (f->frame_obj != nullptr) {
            return 1;
        }
        outermost = f;
        depth++;
    }
    if ((flags & 1) && _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) != entry_breaker) {
        return 1;
    }
    PaalVirtPool *pool = ((flags & 4) && paal_tls_virt_pool != nullptr && paal_tls_virt_pool->tstate == tstate)
        ? paal_tls_virt_pool : nullptr;
    PyObject **chunk_data = tstate->datastack_chunk->data;
    // Fast single-shot pop when all frames in the chain live inside the current datastack chunk (99.999% of calls).
    bool same_chunk = reinterpret_cast<PyObject **>(outermost) > chunk_data &&
        reinterpret_cast<PyObject **>(callee) >= reinterpret_cast<PyObject **>(outermost) &&
        reinterpret_cast<PyObject **>(callee) < tstate->datastack_top;
    if (same_chunk) {
        if (pool != nullptr && !pool->active_empty()) {
            for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
                paal_virt_recycle_frame(pool, f);
            }
        }
        tstate->py_recursion_remaining += depth;
        tstate->current_frame = caller;
        tstate->datastack_top = reinterpret_cast<PyObject **>(outermost);
        return 0;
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
        if (pool != nullptr) {
            paal_virt_recycle_frame(pool, f);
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
    // Release pool's ownership of any virtual dicts/tuples lent to these frames (the frames now own them).
    PaalVirtPool *pool = paal_tls_virt_pool;
    if (pool != nullptr && !pool->active_empty()) {
        for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
            while (!pool->active_empty() && pool->active_back().frame == f) {
                PyObject *obj = pool->active_back().obj;
                pool->active_pop();
                Py_DECREF(obj);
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


// Cold-path lazy frame materialization stack for frameless register-passing entries (`fast_frameless_entry`).
// Untouched on the hot path; only pushed when a frameless function deopts, raises, or triggers a non-quiet Release
// finalizer, then popped & evaluated by `paal_hir_frameless_finish` on the outermost framed caller.
struct PaalSavedFrameless {
    PyObject *func;
    uint64_t shape;
    int64_t next_offset;
    _PyStackRef pending_drop;
    bool is_leaf;
    std::vector<_PyStackRef> slots;
};

static thread_local std::vector<PaalSavedFrameless> paal_tls_frameless_deopt;


void
paal_hir_frameless_push_deopt(
    PyThreadState *Py_UNUSED(tstate),
    PyObject *func,
    _PyStackRef *vals,
    uint64_t shape,
    int64_t next_offset,
    _PyStackRef pending_drop)
{
    bool is_leaf = ((shape >> 63) & 1) != 0;
    uint64_t push_shape = shape & ~(static_cast<uint64_t>(1) << 63);
    int nlocals = static_cast<int>(push_shape & 0xFFFF);
    int nstack = static_cast<int>((push_shape >> 16) & 0xFFFF);
    int total = nlocals + nstack;
    PaalSavedFrameless sf;
    sf.func = Py_NewRef(func);
    sf.shape = push_shape;
    sf.next_offset = next_offset;
    sf.pending_drop = pending_drop;
    sf.is_leaf = is_leaf;
    sf.slots.resize(static_cast<size_t>(total));
    for (int i = 0; i < total; i++) {
        _PyStackRef v = vals[i];
        sf.slots[static_cast<size_t>(i)] = PyStackRef_IsNull(v)
            ? PyStackRef_NULL
            : PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
    }
    paal_tls_frameless_deopt.push_back(std::move(sf));
}


PyObject *
paal_hir_frameless_finish(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller)
{
    size_t n_all = paal_tls_frameless_deopt.size();
    size_t leaf_idx = n_all;
    while (leaf_idx > 0) {
        leaf_idx--;
        if (paal_tls_frameless_deopt[leaf_idx].is_leaf) {
            break;
        }
    }
    size_t count = n_all - leaf_idx;
    std::vector<PaalSavedFrameless> chain;
    chain.reserve(count);
    for (size_t i = leaf_idx; i < n_all; i++) {
        chain.push_back(std::move(paal_tls_frameless_deopt[i]));
    }
    paal_tls_frameless_deopt.resize(leaf_idx);

    bool throw_leaf = (count > 0 && chain[0].next_offset == -2);
    PyObject *saved_exc = throw_leaf ? PyErr_GetRaisedException() : nullptr;
    _PyInterpreterFrame *prev = caller;
    std::vector<int64_t> next_offs;
    next_offs.reserve(count);
    bool push_failed = false;
    for (size_t k = count; k-- > 0;) {
        auto &sf = chain[k];
        _PyInterpreterFrame *f = paal_hir_push_callee(tstate, prev, sf.func, sf.slots.data(), sf.shape);
        if (f == nullptr) {
            push_failed = true;
            break;
        }
        prev = f;
        next_offs.push_back((k == 0 && throw_leaf) ? -1 : sf.next_offset);
    }
    for (size_t i = 0, j = next_offs.size(); i + 1 < j; i++, j--) {
        int64_t tmp = next_offs[i];
        next_offs[i] = next_offs[j - 1];
        next_offs[j - 1] = tmp;
    }
    if (!push_failed && prev != caller) {
        paal_hir_own_pushed(caller, prev);
    }
    _PyStackRef leaf_drop = count > 0 ? chain[0].pending_drop : PyStackRef_NULL;
    if (count > 0) {
        chain[0].pending_drop = PyStackRef_NULL;
    }
    for (auto &sf : chain) {
        for (auto &sr : sf.slots) {
            PyStackRef_XCLOSE(sr);
        }
        Py_DECREF(sf.func);
    }
    if (push_failed) {
        Py_XDECREF(saved_exc);
        PyStackRef_XCLOSE(leaf_drop);
        if (prev != caller) {
            paal_hir_own_pushed(caller, prev);
            return paal_hir_finish_pushed(tstate, caller, prev, nullptr, 0, next_offs.data(), 0);
        }
        return nullptr;
    }
    if (throw_leaf) {
        PyErr_SetRaisedException(saved_exc);
        PyStackRef_XCLOSE(leaf_drop);
        return paal_hir_finish_pushed(tstate, caller, prev, nullptr, 0, next_offs.data(), 0);
    }
    if (!PyStackRef_IsNull(leaf_drop)) {
        PyStackRef_XCLOSE(leaf_drop);
    }
    if (count > 0 && chain[0].next_offset == -1 && prev != caller) {
        // Real guard-miss deopt in leaf frameless code: note deopt site & trigger storm recompilation
        // identically to paal_rt_resume_in_interpreter so the leaf despecializes instead of looping.
        PyCodeObject *leaf_code = _PyFrame_GetCode(prev);
        PaalRtState *hot_state = static_cast<PaalRtState *>(_Py_atomic_load_ptr_acquire(&paal_rt_hot_state));
        if (hot_state != nullptr) {
            PaalCodeState *leaf_cs = paal_rt_find_code_state(hot_state, leaf_code);
            if (leaf_cs != nullptr) {
                uint64_t deopts = paal_cs_bump(&leaf_cs->deopts);
                paal_cs_note_deopt_site(
                    leaf_cs,
                    static_cast<uint32_t>(
                        (prev->instr_ptr - paal_frame_bytecode(prev, leaf_code)) * sizeof(_Py_CODEUNIT)));
                if (paal_rt_is_deopt_storm(deopts)) {
                    paal_rt_enqueue_claimed(hot_state, leaf_cs, leaf_code, -1, true, prev);
                }
            }
        }
    }
    return paal_hir_finish_pushed(tstate, caller, prev, PAAL_HIR_NO_RESULT, 0, next_offs.data(), 0);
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
            if (code_state->run_under_monitoring || !paal_rt_monitoring_active_tstate(tstate, code)) {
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
    PAAL_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    PAAL_LAYOUT("interp_monitoring_tool_names_offset", offsetof(PyInterpreterState, monitoring_tool_names));
    PAAL_LAYOUT("own_monitors_addr", reinterpret_cast<uintptr_t>(&paal_rt_own_monitors));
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
    PAAL_LAYOUT("tp_richcompare_offset", offsetof(PyTypeObject, tp_richcompare));
    PAAL_LAYOUT("object_richcompare_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_richcompare));
    PAAL_LAYOUT("unicode_length_offset", offsetof(PyASCIIObject, length));
    {
        PyASCIIObject ascii_val{};
        ascii_val.state.kind = PyUnicode_1BYTE_KIND;
        ascii_val.state.compact = 1;
        ascii_val.state.ascii = 1;
        PyASCIIObject ascii_mask{};
        ascii_mask.state.kind = 7;
        ascii_mask.state.compact = 1;
        ascii_mask.state.ascii = 1;
        uint32_t compact_ascii_val = 0;
        uint32_t compact_ascii_mask = 0;
        static_assert(sizeof(ascii_val.state) == sizeof(uint32_t), "unexpected PyASCIIObject.state size");
        memcpy(&compact_ascii_val, &ascii_val.state, sizeof(uint32_t));
        memcpy(&compact_ascii_mask, &ascii_mask.state, sizeof(uint32_t));
        PAAL_LAYOUT("unicode_state_offset", offsetof(PyASCIIObject, state));
        PAAL_LAYOUT("unicode_compact_ascii_mask", compact_ascii_mask);
        PAAL_LAYOUT("unicode_compact_ascii_value", compact_ascii_val);
        PAAL_LAYOUT("ascii_object_size", sizeof(PyASCIIObject));
        PAAL_LAYOUT("ascii_strings_addr", reinterpret_cast<uintptr_t>(&_Py_SINGLETON(strings).ascii[0]));
        PAAL_LAYOUT("ascii_strings_stride", sizeof(_Py_SINGLETON(strings).ascii[0]));
    }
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


// Static CPython struct offsets, sizes, flags, and slot-table addresses for pure-Python MIR intrinsics (paal/ll):
// computed strictly via offsetof/sizeof against the real 3.14 headers so nothing is hard-coded.
static PyObject *
paal_rt_get_ll_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    PyObject *d = PyDict_New();
    if (d == nullptr) {
        return nullptr;
    }
#define PAAL_LL(name, value) \
    do { \
        PyObject *v_ = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(value)); \
        if (v_ == nullptr || PyDict_SetItemString(d, name, v_) < 0) { \
            Py_XDECREF(v_); \
            Py_DECREF(d); \
            return nullptr; \
        } \
        Py_DECREF(v_); \
    } while (0)
#define PAAL_LL_S(name, value) \
    do { \
        PyObject *v_ = PyLong_FromLongLong(static_cast<long long>(value)); \
        if (v_ == nullptr || PyDict_SetItemString(d, name, v_) < 0) { \
            Py_XDECREF(v_); \
            Py_DECREF(d); \
            return nullptr; \
        } \
        Py_DECREF(v_); \
    } while (0)
    // PyObject / mutex / critical sections
    PAAL_LL("ob_mutex_offset", offsetof(PyObject, ob_mutex));
    PAAL_LL("critical_section_size", sizeof(PyCriticalSection));
    PAAL_LL("none_addr", reinterpret_cast<uintptr_t>(Py_None));
    PAAL_LL("true_addr", reinterpret_cast<uintptr_t>(Py_True));
    PAAL_LL("false_addr", reinterpret_cast<uintptr_t>(Py_False));
    PAAL_LL("not_implemented_addr", reinterpret_cast<uintptr_t>(Py_NotImplemented));
    // Builtin types
    PAAL_LL("set_type_addr", reinterpret_cast<uintptr_t>(&PySet_Type));
    PAAL_LL("frozenset_type_addr", reinterpret_cast<uintptr_t>(&PyFrozenSet_Type));
    PAAL_LL("complex_type_addr", reinterpret_cast<uintptr_t>(&PyComplex_Type));
    PAAL_LL("range_type_addr", reinterpret_cast<uintptr_t>(&PyRange_Type));
    PAAL_LL("enum_type_addr", reinterpret_cast<uintptr_t>(&PyEnum_Type));
    PAAL_LL("reversed_type_addr", reinterpret_cast<uintptr_t>(&PyReversed_Type));
    PAAL_LL("memoryview_type_addr", reinterpret_cast<uintptr_t>(&PyMemoryView_Type));
    // PyTypeObject / slot tables
    PAAL_LL("type_flags_offset", offsetof(PyTypeObject, tp_flags));
    PAAL_LL("type_as_number_offset", offsetof(PyTypeObject, tp_as_number));
    PAAL_LL("type_as_sequence_offset", offsetof(PyTypeObject, tp_as_sequence));
    PAAL_LL("type_alloc_offset", offsetof(PyTypeObject, tp_alloc));
    PAAL_LL("type_basicsize_offset", offsetof(PyTypeObject, tp_basicsize));
    PAAL_LL("type_hash_offset", offsetof(PyTypeObject, tp_hash));
    PAAL_LL("type_richcompare_offset", offsetof(PyTypeObject, tp_richcompare));
    PAAL_LL("type_name_offset", offsetof(PyTypeObject, tp_name));
    PAAL_LL("tpflags_long_subclass", Py_TPFLAGS_LONG_SUBCLASS);
    PAAL_LL("tpflags_type_subclass", Py_TPFLAGS_TYPE_SUBCLASS);
    PAAL_LL("tpflags_have_gc", Py_TPFLAGS_HAVE_GC);
    PAAL_LL("nb_add_offset", offsetof(PyNumberMethods, nb_add));
    PAAL_LL("nb_subtract_offset", offsetof(PyNumberMethods, nb_subtract));
    PAAL_LL("nb_multiply_offset", offsetof(PyNumberMethods, nb_multiply));
    PAAL_LL("nb_floor_divide_offset", offsetof(PyNumberMethods, nb_floor_divide));
    PAAL_LL("nb_remainder_offset", offsetof(PyNumberMethods, nb_remainder));
    PAAL_LL("nb_and_offset", offsetof(PyNumberMethods, nb_and));
    PAAL_LL("nb_or_offset", offsetof(PyNumberMethods, nb_or));
    PAAL_LL("nb_xor_offset", offsetof(PyNumberMethods, nb_xor));
    PAAL_LL("nb_lshift_offset", offsetof(PyNumberMethods, nb_lshift));
    PAAL_LL("nb_rshift_offset", offsetof(PyNumberMethods, nb_rshift));
    PAAL_LL("nb_negative_offset", offsetof(PyNumberMethods, nb_negative));
    PAAL_LL("nb_invert_offset", offsetof(PyNumberMethods, nb_invert));
    PAAL_LL("nb_index_offset", offsetof(PyNumberMethods, nb_index));
    PAAL_LL("nb_inplace_xor_offset", offsetof(PyNumberMethods, nb_inplace_xor));
    PAAL_LL("sq_length_offset", offsetof(PySequenceMethods, sq_length));
    PAAL_LL("sq_repeat_offset", offsetof(PySequenceMethods, sq_repeat));
    PAAL_LL("long_tp_as_number_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_as_number));
    PAAL_LL("long_tp_richcompare_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_richcompare));
    PAAL_LL("long_tp_hash_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_hash));
    PAAL_LL("long_nb_index_addr", reinterpret_cast<uintptr_t>(PyLong_Type.tp_as_number->nb_index));
    PAAL_LL("baseobject_tp_hash_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_hash));
    PAAL_LL("baseobject_tp_richcompare_addr", reinterpret_cast<uintptr_t>(PyBaseObject_Type.tp_richcompare));
    PAAL_LL("type_tp_hash_addr", reinterpret_cast<uintptr_t>(PyType_Type.tp_hash));
    PAAL_LL("type_tp_richcompare_addr", reinterpret_cast<uintptr_t>(PyType_Type.tp_richcompare));
    PAAL_LL("tuple_tp_hash_addr", reinterpret_cast<uintptr_t>(PyTuple_Type.tp_hash));
    PAAL_LL("list_sq_repeat_addr", reinterpret_cast<uintptr_t>(PyList_Type.tp_as_sequence->sq_repeat));
    PAAL_LL("set_nb_xor_addr", reinterpret_cast<uintptr_t>(PySet_Type.tp_as_number->nb_xor));
    PAAL_LL("set_nb_inplace_xor_addr", reinterpret_cast<uintptr_t>(PySet_Type.tp_as_number->nb_inplace_xor));
    // PyLongObject
    PAAL_LL("long_shift", PyLong_SHIFT);
    PAAL_LL("long_non_size_bits", _PyLong_NON_SIZE_BITS);
    // PyBytesObject & PyUnicodeObject
    PAAL_LL("bytes_sval_offset", offsetof(PyBytesObject, ob_sval));
    PAAL_LL("unicode_hash_offset", offsetof(PyASCIIObject, hash));
    PAAL_LL("unicode_compact_size", sizeof(PyCompactUnicodeObject));
    PAAL_LL("unicode_data_offset", offsetof(PyUnicodeObject, data.any));
    {
        PyASCIIObject kind_mask_o{};
        kind_mask_o.state.kind = 7;
        PyASCIIObject kind_1_o{};
        kind_1_o.state.kind = PyUnicode_1BYTE_KIND;
        PyASCIIObject kind_2_o{};
        kind_2_o.state.kind = PyUnicode_2BYTE_KIND;
        PyASCIIObject kind_4_o{};
        kind_4_o.state.kind = PyUnicode_4BYTE_KIND;
        PyASCIIObject compact_o{};
        compact_o.state.compact = 1;
        PyASCIIObject ascii_o{};
        ascii_o.state.ascii = 1;
        uint32_t km = 0, k1 = 0, k2 = 0, k4 = 0, cb = 0, ab = 0;
        memcpy(&km, &kind_mask_o.state, sizeof km);
        memcpy(&k1, &kind_1_o.state, sizeof k1);
        memcpy(&k2, &kind_2_o.state, sizeof k2);
        memcpy(&k4, &kind_4_o.state, sizeof k4);
        memcpy(&cb, &compact_o.state, sizeof cb);
        memcpy(&ab, &ascii_o.state, sizeof ab);
        PAAL_LL("unicode_kind_mask", km);
        PAAL_LL("unicode_kind_1byte", k1);
        PAAL_LL("unicode_kind_2byte", k2);
        PAAL_LL("unicode_kind_4byte", k4);
        PAAL_LL("unicode_compact_bit", cb);
        PAAL_LL("unicode_ascii_bit", ab);
    }
    // PyDictObject / PyDictKeysObject / PyDictValues / entries
    PAAL_LL("dict_values_offset", offsetof(PyDictObject, ma_values));
    PAAL_LL("dict_watcher_tag_offset", offsetof(PyDictObject, _ma_watcher_tag));
    PAAL_LL("dict_watcher_mask", DICT_WATCHER_MASK);
    PAAL_LL("dictkeys_refcnt_offset", offsetof(PyDictKeysObject, dk_refcnt));
    PAAL_LL("dictkeys_log2_size_offset", offsetof(PyDictKeysObject, dk_log2_size));
    PAAL_LL("dictkeys_log2_index_bytes_offset", offsetof(PyDictKeysObject, dk_log2_index_bytes));
    PAAL_LL("dictkeys_kind_offset", offsetof(PyDictKeysObject, dk_kind));
    PAAL_LL("dictkeys_usable_offset", offsetof(PyDictKeysObject, dk_usable));
    PAAL_LL("dictkeys_nentries_offset", offsetof(PyDictKeysObject, dk_nentries));
    PAAL_LL("dictkeys_indices_offset", offsetof(PyDictKeysObject, dk_indices));
    PAAL_LL("dict_keys_general", DICT_KEYS_GENERAL);
    PAAL_LL("dict_keys_unicode", DICT_KEYS_UNICODE);
    PAAL_LL("dict_keys_split", DICT_KEYS_SPLIT);
    PAAL_LL_S("dkix_empty", DKIX_EMPTY);
    PAAL_LL_S("dkix_dummy", DKIX_DUMMY);
    PAAL_LL("dict_key_entry_size", sizeof(PyDictKeyEntry));
    PAAL_LL("dict_key_entry_hash_offset", offsetof(PyDictKeyEntry, me_hash));
    PAAL_LL("dict_key_entry_key_offset", offsetof(PyDictKeyEntry, me_key));
    PAAL_LL("dict_key_entry_value_offset", offsetof(PyDictKeyEntry, me_value));
    PAAL_LL("dict_unicode_entry_size", sizeof(PyDictUnicodeEntry));
    PAAL_LL("dict_unicode_entry_key_offset", offsetof(PyDictUnicodeEntry, me_key));
    PAAL_LL("dict_unicode_entry_value_offset", offsetof(PyDictUnicodeEntry, me_value));
    PAAL_LL("dictvalues_capacity_offset", offsetof(PyDictValues, capacity));
    PAAL_LL("dictvalues_size_offset", offsetof(PyDictValues, size));
    PAAL_LL("dictvalues_valid_offset", offsetof(PyDictValues, valid));
    PAAL_LL("dictvalues_values_offset", offsetof(PyDictValues, values));
    PAAL_LL_S("managed_dict_offset", MANAGED_DICT_OFFSET);
    // PySetObject / setentry
    PAAL_LL("set_fill_offset", offsetof(PySetObject, fill));
    PAAL_LL("set_mask_offset", offsetof(PySetObject, mask));
    PAAL_LL("set_table_offset", offsetof(PySetObject, table));
    PAAL_LL("setentry_size", sizeof(setentry));
    PAAL_LL("setentry_key_offset", offsetof(setentry, key));
    PAAL_LL("setentry_hash_offset", offsetof(setentry, hash));
    PAAL_LL("set_dummy_addr", reinterpret_cast<uintptr_t>(_PySet_Dummy));
    // Py_buffer & PyMemoryViewObject
    PAAL_LL("pybuffer_size", sizeof(Py_buffer));
    PAAL_LL("pybuffer_buf_offset", offsetof(Py_buffer, buf));
    PAAL_LL("pybuffer_len_offset", offsetof(Py_buffer, len));
    PAAL_LL("pybuffer_itemsize_offset", offsetof(Py_buffer, itemsize));
    PAAL_LL("pybuffer_readonly_offset", offsetof(Py_buffer, readonly));
    PAAL_LL("pybuffer_format_offset", offsetof(Py_buffer, format));
    PAAL_LL("pybuf_format", PyBUF_FORMAT);
    PAAL_LL("pybuf_writable", PyBUF_WRITABLE);
    PAAL_LL("memoryview_flags_offset", offsetof(PyMemoryViewObject, flags));
    PAAL_LL("memoryview_released_flag", _Py_MEMORYVIEW_RELEASED);
    PAAL_LL("memoryview_ndim_offset", offsetof(PyMemoryViewObject, view.ndim));
    PAAL_LL("memoryview_shape_offset", offsetof(PyMemoryViewObject, view.shape));
    PAAL_LL("list_allocated_offset", offsetof(PyListObject, allocated));
    PAAL_LL("tuple_hash_offset", offsetof(PyTupleObject, ob_hash));
    // Frames, codes, functions, thread/exception state, descriptors & runtime tables (Wave 5A)
    PAAL_LL("frame_executable_offset", offsetof(_PyInterpreterFrame, f_executable));
    PAAL_LL("frame_locals_offset", offsetof(_PyInterpreterFrame, f_locals));
    PAAL_LL("code_consts_offset", offsetof(PyCodeObject, co_consts));
    PAAL_LL("code_names_offset", offsetof(PyCodeObject, co_names));
    PAAL_LL("code_localsplusnames_offset", offsetof(PyCodeObject, co_localsplusnames));
    PAAL_LL("code_nlocalsplus_offset", offsetof(PyCodeObject, co_nlocalsplus));
    PAAL_LL("code_flags_offset", offsetof(PyCodeObject, co_flags));
    PAAL_LL("code_version_offset", offsetof(PyCodeObject, co_version));
    PAAL_LL("function_qualname_offset", offsetof(PyFunctionObject, func_qualname));
    PAAL_LL("tstate_exc_info_offset", offsetof(PyThreadState, exc_info));
    PAAL_LL("exc_item_value_offset", offsetof(_PyErr_StackItem, exc_value));
    PAAL_LL("exc_item_prev_offset", offsetof(_PyErr_StackItem, previous_item));
    PAAL_LL("interp_common_consts_offset", offsetof(PyInterpreterState, common_consts));
    PAAL_LL("type_iter_offset", offsetof(PyTypeObject, tp_iter));
    PAAL_LL("type_as_async_offset", offsetof(PyTypeObject, tp_as_async));
    PAAL_LL("type_call_offset", offsetof(PyTypeObject, tp_call));
    PAAL_LL("async_aiter_offset", offsetof(PyAsyncMethods, am_aiter));
    PAAL_LL("async_anext_offset", offsetof(PyAsyncMethods, am_anext));
    PAAL_LL("wrapper_descr_type_addr", reinterpret_cast<uintptr_t>(&PyWrapperDescr_Type));
    PAAL_LL("wrapper_descr_owner_offset", offsetof(PyWrapperDescrObject, d_common.d_type));
    PAAL_LL("baseobject_type_addr", reinterpret_cast<uintptr_t>(&PyBaseObject_Type));
    PAAL_LL("gen_type_addr", reinterpret_cast<uintptr_t>(&PyGen_Type));
    PAAL_LL("coro_type_addr", reinterpret_cast<uintptr_t>(&PyCoro_Type));
    PAAL_LL("float_type_addr", reinterpret_cast<uintptr_t>(&PyFloat_Type));
    PAAL_LL("type_tp_call_addr", reinterpret_cast<uintptr_t>(PyType_Type.tp_call));
    PAAL_LL("tpflags_base_exc_subclass", Py_TPFLAGS_BASE_EXC_SUBCLASS);
    PAAL_LL("make_function_annotate", MAKE_FUNCTION_ANNOTATE);
    PAAL_LL("co_coro_mask", CO_COROUTINE | CO_ITERABLE_COROUTINE);
    PAAL_LL("intrinsic_func1_info_size", sizeof(intrinsic_func1_info));
    PAAL_LL("intrinsic_func1_func_offset", offsetof(intrinsic_func1_info, func));
    PAAL_LL("conversion_funcs_addr", reinterpret_cast<uintptr_t>(_PyEval_ConversionFuncs));
    PAAL_LL("intrinsics_unary_addr", reinterpret_cast<uintptr_t>(_PyIntrinsics_UnaryFunctions));
    PAAL_LL("func_attr_offsets_addr", reinterpret_cast<uintptr_t>(_Py_FunctionAttributeOffsets));
    PAAL_LL("sizeof_int", sizeof(int));
    PAAL_LL("sizeof_long", sizeof(long));
    PAAL_LL("sizeof_longlong", sizeof(long long));
    PAAL_LL("sizeof_short", sizeof(short));
    PAAL_LL_S("int_min", INT_MIN);
    PAAL_LL_S("int_max", INT_MAX);
    PAAL_LL_S("long_min", LONG_MIN);
    PAAL_LL_S("long_max", LONG_MAX);
    // Single-threaded lock-free fast path + per-thread freelists + ref_tracer
    PyInterpreterState *interp_ll = PyInterpreterState_Get();
    PAAL_LL("tstate_interp_offset", offsetof(PyThreadState, interp));
    PAAL_LL("interp_threads_head_offset", offsetof(PyInterpreterState, threads.head));
    PAAL_LL("interp_threads_head_addr", reinterpret_cast<uintptr_t>(&interp_ll->threads.head));
    PAAL_LL("st_head_addr", reinterpret_cast<uintptr_t>(&paal_st_head));
    PAAL_LL("tstate_freelists_floats_offset", offsetof(_PyThreadStateImpl, freelists.floats));
    PAAL_LL("tstate_freelists_ints_offset", offsetof(_PyThreadStateImpl, freelists.ints));
    PAAL_LL("tstate_freelists_tuples_offset", offsetof(_PyThreadStateImpl, freelists.tuples));
    PAAL_LL("tstate_freelists_lists_offset", offsetof(_PyThreadStateImpl, freelists.lists));
    PAAL_LL("tstate_freelists_slices_offset", offsetof(_PyThreadStateImpl, freelists.slices));
    PAAL_LL("freelist_size_offset", offsetof(struct _Py_freelist, size));
    PAAL_LL("freelist_struct_size", sizeof(struct _Py_freelist));
    PAAL_LL("floats_maxfreelist", Py_floats_MAXFREELIST);
    PAAL_LL("ints_maxfreelist", Py_ints_MAXFREELIST);
    PAAL_LL("tuple_maxfreelist", Py_tuple_MAXFREELIST);
    PAAL_LL("tuple_maxsavesize", PyTuple_MAXSAVESIZE);
    PAAL_LL("lists_maxfreelist", Py_lists_MAXFREELIST);
    PAAL_LL("ref_tracer_func_addr", reinterpret_cast<uintptr_t>(&interp_ll->runtime->ref_tracer.tracer_func));
    PAAL_LL("gc_bits_tracked", _PyGC_BITS_TRACKED);
    // Wave 5: direct calls, frame push, periodic/QSBR, attrs, special methods, for_iter/send, ABC/SGA state
    PAAL_LL("tstate_current_frame_offset", offsetof(PyThreadState, current_frame));
    PAAL_LL("tstate_datastack_top_offset", offsetof(PyThreadState, datastack_top));
    PAAL_LL("tstate_datastack_limit_offset", offsetof(PyThreadState, datastack_limit));
    PAAL_LL("tstate_eval_breaker_offset", offsetof(PyThreadState, eval_breaker));
    PAAL_LL("tstate_qsbr_offset", offsetof(_PyThreadStateImpl, qsbr));
    PAAL_LL("tstate_tlbc_index_offset", offsetof(_PyThreadStateImpl, tlbc_index));
    PAAL_LL("qsbr_seq_offset", offsetof(struct _qsbr_thread_state, seq));
    PAAL_LL("qsbr_shared_offset", offsetof(struct _qsbr_thread_state, shared));
    PAAL_LL("qsbr_shared_wr_seq_offset", offsetof(struct _qsbr_shared, wr_seq));
    PAAL_LL("eval_events_mask", _PY_EVAL_EVENTS_MASK);
    PAAL_LL("frame_previous_offset", offsetof(_PyInterpreterFrame, previous));
    PAAL_LL("frame_frame_obj_offset", offsetof(_PyInterpreterFrame, frame_obj));
    PAAL_LL("frame_instr_ptr_offset", offsetof(_PyInterpreterFrame, instr_ptr));
    PAAL_LL("frame_tlbc_index_offset", offsetof(_PyInterpreterFrame, tlbc_index));
    PAAL_LL("frame_return_offset_offset", offsetof(_PyInterpreterFrame, return_offset));
    PAAL_LL("frame_owner_offset", offsetof(_PyInterpreterFrame, owner));
    PAAL_LL("frame_visited_offset", offsetof(_PyInterpreterFrame, visited));
    PAAL_LL("frame_owned_by_thread", FRAME_OWNED_BY_THREAD);
    PAAL_LL("code_argcount_offset", offsetof(PyCodeObject, co_argcount));
    PAAL_LL("code_kwonlyargcount_offset", offsetof(PyCodeObject, co_kwonlyargcount));
    PAAL_LL("code_framesize_offset", offsetof(PyCodeObject, co_framesize));
    PAAL_LL("code_code_adaptive_offset", offsetof(PyCodeObject, co_code_adaptive));
    PAAL_LL("code_tlbc_offset", offsetof(PyCodeObject, co_tlbc));
    PAAL_LL("codearray_size_offset", offsetof(_PyCodeArray, size));
    PAAL_LL("codearray_entries_offset", offsetof(_PyCodeArray, entries));
    PAAL_LL("sizeof_codeunit", sizeof(_Py_CODEUNIT));
    PAAL_LL("co_gen_coro_mask", CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR);
    PAAL_LL("codestate_code_offset", offsetof(PaalCodeState, code));
    PAAL_LL("codestate_framesize_offset", offsetof(PaalCodeState, framesize));
    PAAL_LL("codestate_nlocalsplus_offset", offsetof(PaalCodeState, nlocalsplus));
    PAAL_LL("async_send_offset", offsetof(PyAsyncMethods, am_send));
    PAAL_LL("pygen_next", PYGEN_NEXT);
    PAAL_LL("pygen_return", PYGEN_RETURN);
    PAAL_LL("paal_gen_not_taken", PAAL_GEN_NOT_TAKEN);
    PAAL_LL("special_methods_addr", reinterpret_cast<uintptr_t>(_Py_SpecialMethods));
    PAAL_LL("special_method_size", sizeof(_Py_SpecialMethod));
    PAAL_LL("special_method_name_offset", offsetof(_Py_SpecialMethod, name));
    PAAL_LL("special_method_error_offset", offsetof(_Py_SpecialMethod, error));
    PAAL_LL("special_method_suggestion_offset", offsetof(_Py_SpecialMethod, error_suggestion));
    PAAL_LL("paal_attr_inline", PAAL_ATTR_INLINE);
    PAAL_LL("paal_attr_slot", PAAL_ATTR_SLOT);
    PAAL_LL("paal_max_bound", PAAL_MAX_BOUND);
    PAAL_LL("object_generic_getattr_addr", reinterpret_cast<uintptr_t>(PyObject_GenericGetAttr));
    PAAL_LL("abc_sga_state_addr", paal_abc_sga_state_addr());
    PAAL_LL("abc_sga_meta_offset", offsetof(PaalAbcSgaState, abc_meta));
    PAAL_LL("abc_sga_meta_ver_offset", offsetof(PaalAbcSgaState, abc_meta_version));
    PAAL_LL("abc_sga_sga_ver_offset", offsetof(PaalAbcSgaState, sga_version));
    PAAL_LL("abc_sga_check_offset", offsetof(PaalAbcSgaState, abc_check));
    PAAL_LL("abc_sga_instcheck_offset", offsetof(PaalAbcSgaState, abc_instcheck_fn));
    PAAL_LL("abc_sga_subcheck_offset", offsetof(PaalAbcSgaState, abc_subcheck_fn));
    PAAL_LL("abc_sga_counter_offset", offsetof(PaalAbcSgaState, abc_counter));
    PAAL_LL("abc_sga_sga_type_offset", offsetof(PaalAbcSgaState, sga_type));
    PAAL_LL("abc_sga_origin_idx_offset", offsetof(PaalAbcSgaState, sga_origin_idx));
    PAAL_LL("rt_eval_pushed_frame_known_addr", reinterpret_cast<uintptr_t>(paal_rt_eval_pushed_frame_known));
    PAAL_LL("rt_make_gen_direct_window_addr", reinterpret_cast<uintptr_t>(paal_rt_make_gen_direct_window));
    PAAL_LL("rt_make_gen_direct_borrowed_addr", reinterpret_cast<uintptr_t>(paal_rt_make_gen_direct_borrowed));
    PAAL_LL("rt_gen_resume_addr", reinterpret_cast<uintptr_t>(paal_rt_gen_resume));
    PAAL_LL("rt_frame_wants_interpreter_addr", reinterpret_cast<uintptr_t>(paal_rt_frame_wants_interpreter));
    PAAL_LL("rt_diag_attr_misses_addr", reinterpret_cast<uintptr_t>(&paal_rt_diag_attr_misses));
    PAAL_LL("rt_count_attr_miss_addr", reinterpret_cast<uintptr_t>(paal_rt_count_attr_miss));
    PAAL_LL("rt_plan_attr_site_addr", reinterpret_cast<uintptr_t>(paal_plan_attr_site));
#undef PAAL_LL_S
#undef PAAL_LL
    return d;
}


static inline uintptr_t
paal_rt_compute_st_head(Py_ssize_t worker_count)
{
    if (worker_count <= 0) {
        return 0;
    }
    PyInterpreterState *interp = PyInterpreterState_Get();
    Py_ssize_t n = 0;
    PyThreadState *head = interp->threads.head;
    for (PyThreadState *ts = head; ts != nullptr && n <= worker_count + 2; ts = ts->next) {
        n++;
    }
    return (n == 1 + worker_count) ? reinterpret_cast<uintptr_t>(head) : 0;
}


static PyObject *
paal_rt_refresh_st_head(PyObject *Py_UNUSED(module), PyObject *arg)
{
    Py_ssize_t worker_count = PyLong_AsSsize_t(arg);
    if (worker_count < 0 && PyErr_Occurred()) {
        return nullptr;
    }
    _Py_atomic_store_ssize_relaxed(&paal_st_worker_count, worker_count);
    uintptr_t expected = paal_rt_compute_st_head(worker_count);
    _Py_atomic_store_uintptr_release(&paal_st_expected_head, expected);
    _Py_atomic_store_uintptr_release(&paal_st_head, expected);
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_set_workers_busy(PyObject *Py_UNUSED(module), PyObject *arg)
{
    int busy = PyObject_IsTrue(arg);
    if (busy < 0) {
        return nullptr;
    }
    if (busy) {
        _Py_atomic_store_uintptr_release(&paal_st_head, 0);
        Py_RETURN_NONE;
    }
    uintptr_t val = _Py_atomic_load_uintptr_acquire(&paal_st_expected_head);
    if (val == 0) {
        Py_ssize_t wc = _Py_atomic_load_ssize_relaxed(&paal_st_worker_count);
        if (wc > 0) {
            val = paal_rt_compute_st_head(wc);
            if (val != 0) {
                _Py_atomic_store_uintptr_release(&paal_st_expected_head, val);
            }
        }
    }
    _Py_atomic_store_uintptr_release(&paal_st_head, val);
    Py_RETURN_NONE;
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


// === Noted types, default vectorcall probe & frame inspection ===

// The types the generated code noted as it recorded them (docs/63; helpers.cc): the live type noted at an address, or
// None - never noted, or gone.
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
    if (paal_slot_tp_call == nullptr) {
        PyObject *cname = PyUnicode_InternFromString("__call__");
        if (cname == nullptr) {
            return -1;
        }
        PyObject *probe = PyObject_CallFunction(
            reinterpret_cast<PyObject *>(&PyType_Type), "s(O){sO}", "_paal_call_probe", &PyBaseObject_Type,
            "__call__", Py_None);
        if (probe == nullptr) {
            return -1;
        }
        paal_name_call = cname;
        paal_slot_tp_call = reinterpret_cast<PyTypeObject *>(probe)->tp_call;
        Py_DECREF(probe);
    }
    return 0;
}


// A test hook (docs/42): the raw stackref bits of a frame's GC-visible slots - localsplus up to its stackpointer.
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
    _Py_atomic_store_uintptr_release(&paal_rt_clean_ivers, UINTPTR_MAX);
    _Py_atomic_store_uintptr_release(&paal_rt_monitored_ivers, UINTPTR_MAX);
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
    (void)paal_rt_global_monitors_clean(_PyThreadState_GET());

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

    if (_Py_atomic_load_ptr_acquire(&paal_rt_hot_state) == state) {
        _Py_atomic_store_uint64_release(&paal_rt_live_generation, 0);
        _Py_atomic_store_uintptr_release(&paal_rt_clean_ivers, UINTPTR_MAX);
        _Py_atomic_store_uintptr_release(&paal_rt_monitored_ivers, UINTPTR_MAX);
        _Py_atomic_store_ptr_release(&paal_rt_hot_state, nullptr);
        _Py_atomic_store_ssize_relaxed(&paal_st_worker_count, 0);
        _Py_atomic_store_uintptr_release(&paal_st_expected_head, 0);
        _Py_atomic_store_uintptr_release(&paal_st_head, 0);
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

    paal_rt_lock_runtime();
    paal_fast_list_clear_all();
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
    paal_cs_refresh_fast(code_state);
    paal_rt_unlock_runtime();
    Py_RETURN_TRUE;
}


static PyObject *
paal_rt_set_frameless_entry(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long addr = 0;
    if (!PyArg_ParseTuple(args, "O!K:set_frameless_entry", &PyCode_Type, &code_obj, &addr)) {
        return nullptr;
    }
    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_find_code_state(state, reinterpret_cast<PyCodeObject *>(code_obj));
    if (code_state == nullptr || !state->installed || paal_cs_status(code_state) != PAAL_CODE_READY) {
        paal_rt_unlock_runtime();
        Py_RETURN_FALSE;
    }
    _Py_atomic_store_ptr_release(&code_state->frameless, reinterpret_cast<void *>(static_cast<uintptr_t>(addr)));
    paal_cs_refresh_fast(code_state);
    paal_rt_unlock_runtime();
    Py_RETURN_TRUE;
}


// Quick lock-free probe of a pinned PaalCodeState's frameless readiness:
//  1: has a live fast_frameless_entry
// -1: already compiled at optimizing tier (READY, tier_up_at == 0) without a frameless entry
//  0: not yet settled (counting, queued, or first-tier)
static PyObject *
paal_rt_state_frameless_status(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    if (addr == 0) {
        return PyLong_FromLong(0);
    }
    PaalCodeState *cs = reinterpret_cast<PaalCodeState *>(static_cast<uintptr_t>(addr));
    if (_Py_atomic_load_ptr_acquire(&cs->fast_frameless_entry) != nullptr) {
        return PyLong_FromLong(1);
    }
    int status = _Py_atomic_load_int_acquire(&cs->status);
    uint64_t tier_up_at = _Py_atomic_load_uint64_relaxed(&cs->tier_up_at);
    if (status == PAAL_CODE_READY && tier_up_at == 0) {
        return PyLong_FromLong(-1);
    }
    return PyLong_FromLong(0);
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
        FRAME_SUSPENDED_YIELD_FROM == FRAME_SUSPENDED + 1,
        "branchless yield state calculation assumes FRAME_SUSPENDED_YIELD_FROM == FRAME_SUSPENDED + 1");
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
    PAAL_LAYOUT("code_state_fast_direct_offset", offsetof(PaalCodeState, fast_direct_entry));
    PAAL_LAYOUT("code_state_fast_gen_offset", offsetof(PaalCodeState, fast_gen_entry));
    PAAL_LAYOUT("code_state_fast_frameless_offset", offsetof(PaalCodeState, fast_frameless_entry));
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
    PAAL_LAYOUT("code_extra_index_addr", reinterpret_cast<uintptr_t>(&paal_rt_extra_index));
    PAAL_LAYOUT("code_extra_size_offset", offsetof(PaalCodeObjectExtra, ce_size));
    PAAL_LAYOUT("code_extra_entries_offset", offsetof(PaalCodeObjectExtra, ce_extras));
    PAAL_LAYOUT("code_bytecode_offset", offsetof(PyCodeObject, co_code_adaptive));
    PAAL_LAYOUT("code_tlbc_offset", offsetof(PyCodeObject, co_tlbc));
    PAAL_LAYOUT("tstate_interp_offset", offsetof(PyThreadState, interp));
    PAAL_LAYOUT("tstate_exc_info_offset", offsetof(PyThreadState, exc_info));
    PAAL_LAYOUT("tstate_tid_offset", offsetof(_PyThreadStateImpl, brc) + offsetof(struct _brc_thread_state, tid));
    PAAL_LAYOUT("interp_monitors_offset", offsetof(PyInterpreterState, monitors));
    PAAL_LAYOUT("own_monitors_addr", reinterpret_cast<uintptr_t>(&paal_rt_own_monitors));
    PAAL_LAYOUT("clean_ivers_addr", reinterpret_cast<uintptr_t>(&paal_rt_clean_ivers));
    PAAL_LAYOUT("gen_type_addr", reinterpret_cast<uintptr_t>(&PyGen_Type));
    PAAL_LAYOUT("coro_type_addr", reinterpret_cast<uintptr_t>(&PyCoro_Type));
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
paal_rt_deps_alloc(PyObject *module, PyObject *Py_UNUSED(args))
{
    uintptr_t addr = paal_deps_alloc();
    if (addr == 0) {
        return PyErr_NoMemory();
    }
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
}


static PyObject *
paal_rt_deps_release(PyObject *module, PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    paal_deps_release(static_cast<uintptr_t>(addr));
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_deps_watch_global(PyObject *module, PyObject *args)
{
    unsigned long long addr = 0;
    PyObject *globals = nullptr;
    PyObject *builtins = nullptr;
    PyObject *name = nullptr;
    PyObject *expected = nullptr;
    if (!PyArg_ParseTuple(args, "KOOOO:deps_watch_global", &addr, &globals, &builtins, &name, &expected)) {
        return nullptr;
    }
    return PyBool_FromLong(paal_deps_watch_global(static_cast<uintptr_t>(addr), globals, builtins, name, expected));
}


static PyObject *
paal_rt_deps_watch_type(PyObject *module, PyObject *args)
{
    unsigned long long addr = 0;
    PyObject *cls = nullptr;
    unsigned int version = 0;
    if (!PyArg_ParseTuple(args, "KOI:deps_watch_type", &addr, &cls, &version)) {
        return nullptr;
    }
    return PyBool_FromLong(paal_deps_watch_type(static_cast<uintptr_t>(addr), cls, static_cast<uint32_t>(version)));
}


static PyObject *
paal_rt_deps_watch_func(PyObject *module, PyObject *args)
{
    unsigned long long addr = 0;
    PyObject *func = nullptr;
    PyObject *code = nullptr;
    PyObject *defaults = nullptr;
    PyObject *kwdefaults = nullptr;
    unsigned int version = 0;
    if (!PyArg_ParseTuple(
            args, "KOOOOI:deps_watch_func", &addr, &func, &code, &defaults, &kwdefaults, &version)) {
        return nullptr;
    }
    return PyBool_FromLong(paal_deps_watch_func(
        static_cast<uintptr_t>(addr), func, code, defaults, kwdefaults, static_cast<uint32_t>(version)));
}


static PyObject *
paal_rt_deps_is_valid(PyObject *module, PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    return PyBool_FromLong(paal_deps_is_valid(static_cast<uintptr_t>(addr)));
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
paal_rt_abc_counter_addr(PyObject *module, PyObject *Py_UNUSED(args))
{
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(paal_abc_counter_addr()));
}


static PyObject *
paal_rt_sga_setup(PyObject *module, PyObject *args)
{
    PyObject *sga_type;
    unsigned int version;
    if (!PyArg_ParseTuple(args, "O!I:sga_setup", &PyType_Type, &sga_type, &version)) {
        return nullptr;
    }
    return PyBool_FromLong(paal_sga_setup(reinterpret_cast<PyTypeObject *>(sga_type), version));
}


static PyObject *
paal_rt_sga_origin_layout(PyObject *module, PyObject *Py_UNUSED(args))
{
    unsigned int ver = 0;
    Py_ssize_t val_off = 0;
    Py_ssize_t valid_off = 0;
    if (!paal_sga_origin_layout(&ver, &val_off, &valid_off)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(Inn)", ver, val_off, valid_off);
}


static PyObject *
paal_rt_partial_setup(PyObject *module, PyObject *arg)
{
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "partial_setup expects a type");
        return nullptr;
    }
    return PyBool_FromLong(paal_partial_setup(reinterpret_cast<PyTypeObject *>(arg)));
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
    Py_ssize_t retired = code_state != nullptr ? code_state->retired_metadata_len : 0;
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
    paal_cs_refresh_fast(code_state);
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
    paal_cs_refresh_fast(code_state);
    if (paal_rt_enqueue_code_locked(state, code_state, code, true, nullptr, true) < 0) {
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
    paal_cs_refresh_fast(code_state);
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
paal_rt_take_compile_request_for_worker(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyObject *result = PyTuple_New(5);
    if (result == nullptr) {
        return nullptr;
    }

    bool was_tier_up = false;
    paal_rt_lock_runtime();
    PaalCompileRequest request = paal_rt_take_compile_request_locked(state, true, &was_tier_up);
    paal_rt_unlock_runtime();

    if (request.code == nullptr) {
        Py_DECREF(result);
        Py_RETURN_NONE;
    }

    PyObject *globals_addr = PyLong_FromVoidPtr(reinterpret_cast<void *>(request.origin.globals_addr));
    PyObject *builtins_addr = PyLong_FromVoidPtr(reinterpret_cast<void *>(request.origin.builtins_addr));
    if (globals_addr == nullptr || builtins_addr == nullptr) {
        PyErr_Clear();
        Py_CLEAR(globals_addr);
        Py_CLEAR(builtins_addr);
        paal_rt_origin_clear(&request.origin);
    }
    PyObject *items[5] = {
        reinterpret_cast<PyObject *>(request.code),
        request.origin.function_ref,
        globals_addr != nullptr ? globals_addr : PyLong_FromLong(0),
        builtins_addr != nullptr ? builtins_addr : PyLong_FromLong(0),
        Py_NewRef(was_tier_up ? Py_True : Py_False),
    };
    for (Py_ssize_t i = 0; i < 5; i++) {
        PyTuple_SET_ITEM(result, i, items[i] != nullptr ? items[i] : Py_NewRef(Py_None));
    }
    return result;
}


// Release the in-flight tier-up lock for a code object once a worker finishes serving it; if an explicit tier-up
// request arrived while it was compiling (PAAL_TIER_UP_REQUEUE), re-enqueue it atomically.
static PyObject *
paal_rt_finish_compile_request(PyObject *module, PyObject *arg)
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
    if (code_state != nullptr) {
        if (code_state->tier_up_queued == PAAL_TIER_UP_REQUEUE &&
                state->installed && paal_cs_status(code_state) == PAAL_CODE_READY) {
            code_state->tier_up_queued = PAAL_TIER_UP_IDLE;
            if (paal_rt_enqueue_code_locked(state, code_state, code, true, nullptr, false) < 0) {
                PyErr_Clear();
            }
        }
        else if (code_state->tier_up_queued >= PAAL_TIER_UP_IN_FLIGHT) {
            code_state->tier_up_queued = PAAL_TIER_UP_IDLE;
        }
    }
    paal_rt_unlock_runtime();
    Py_RETURN_NONE;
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
    paal_cs_refresh_fast(code_state);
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
        // in raw C retirement arrays (zero GC-tracked PyList allocations on the JIT thread), retained until the code
        // object dies, when no frame can be running any of them.
        if (code_state->retired_code_mem_len == code_state->retired_code_mem_cap) {
            Py_ssize_t new_cap = code_state->retired_code_mem_cap ? code_state->retired_code_mem_cap * 2 : 4;
            PyObject **grown = static_cast<PyObject **>(
                PyMem_RawRealloc(code_state->retired_code_mem, static_cast<size_t>(new_cap) * sizeof(PyObject *)));
            if (grown == nullptr) {
                paal_rt_unlock_runtime();
                return PyErr_NoMemory();
            }
            code_state->retired_code_mem = grown;
            code_state->retired_code_mem_cap = new_cap;
        }
        if (code_state->retired_metadata_len == code_state->retired_metadata_cap) {
            Py_ssize_t new_cap = code_state->retired_metadata_cap ? code_state->retired_metadata_cap * 2 : 4;
            PyObject **grown = static_cast<PyObject **>(
                PyMem_RawRealloc(code_state->retired_metadata, static_cast<size_t>(new_cap) * sizeof(PyObject *)));
            if (grown == nullptr) {
                paal_rt_unlock_runtime();
                return PyErr_NoMemory();
            }
            code_state->retired_metadata = grown;
            code_state->retired_metadata_cap = new_cap;
        }
        // Transfer existing strong references from code_state into the retirement arrays.
        code_state->retired_code_mem[code_state->retired_code_mem_len++] = code_state->code_mem;
        code_state->retired_metadata[code_state->retired_metadata_len++] = code_state->metadata;
        code_state->code_mem = nullptr;
        code_state->metadata = nullptr;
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
    _Py_atomic_store_ptr_release(&code_state->frameless, nullptr);
    // publish: entry before status (release), so a lock-free reader that sees READY sees this entry or a newer one
    _Py_atomic_store_ptr_release(&code_state->entry, entry);
    paal_cs_set_status(code_state, PAAL_CODE_READY);
    paal_cs_refresh_fast(code_state);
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
    // Layouts & introspection
    {"get_build_info", paal_rt_get_build_info, METH_NOARGS,
     PyDoc_STR("Return build and platform information for the paal runtime.")},
    {"get_long_layout", paal_rt_get_long_layout, METH_NOARGS,
     PyDoc_STR("Return the PyLongObject memory layout (offsets/constants) for the int-unbox fast path.")},
    {"get_float_layout", paal_rt_get_float_layout, METH_NOARGS,
     PyDoc_STR("Return the PyFloatObject memory layout for the float-unbox fast path.")},
    {"get_type_layout", paal_rt_get_type_layout, METH_NOARGS,
     PyDoc_STR("Return the PyTypeObject layout (tp_version_tag offset, managed-dict flag) for the method cache.")},
    {"get_object_layout", paal_rt_get_object_layout, METH_NOARGS,
     PyDoc_STR("Return the PyObject refcount / _PyStackRef / frame layout the inlined CPython internals use.")},
    {"get_ll_layout", paal_rt_get_ll_layout, METH_NOARGS,
     PyDoc_STR("Return CPython struct offsets, sizes, and slot addresses for pure-Python MIR intrinsics (paal/ll).")},
    {"get_entry_layout", paal_rt_get_entry_layout, METH_NOARGS,
     PyDoc_STR("The offsets and constants a direct entry reads, from this build's headers (docs/80).")},
    {"get_rote_layout", paal_rt_get_rote_layout, METH_NOARGS,
     PyDoc_STR("Return the layout the rote engine's micro-ops read beyond get_object_layout.")},
    {"get_bytecode_copies", paal_rt_get_bytecode_copies, METH_O,
     PyDoc_STR("Return every copy of a code object's bytecode (its own, then each thread's), as bytes.")},
    {"get_deopt_sentinel", paal_rt_get_deopt_sentinel, METH_NOARGS,
     PyDoc_STR("Return the address of the deopt-to-interpreter sentinel result.")},
    {"get_yield_tags", paal_rt_get_yield_tags, METH_NOARGS,
     PyDoc_STR("Return the bits set in the value a generator's native code yields (docs/61): (yield, yield from).")},
    {"get_code_info", paal_rt_get_code_info, METH_O,
     PyDoc_STR("Return a stable code-object metadata snapshot.")},
    {"get_frame_stack", paal_rt_get_frame_stack, METH_O,
     PyDoc_STR("Return the raw stackref bits of a frame's GC-visible slots (a test hook).")},
    {"code_arena_stats", paal_rt_code_arena_stats, METH_NOARGS,
     PyDoc_STR("The code arena's state: {forced, chunks, used_bytes, chunk_bytes, off} (docs/56).")},

    // Session lifecycle, hookless mode & compile queue
    {"install", _PyCFunction_CAST(paal_rt_install), METH_VARARGS | METH_KEYWORDS,
     PyDoc_STR("Install the paal eval-frame hook (or hookless vectorcall session).")},
    {"uninstall", paal_rt_uninstall, METH_NOARGS,
     PyDoc_STR("Uninstall the paal eval-frame hook.")},
    {"is_installed", paal_rt_is_installed, METH_NOARGS,
     PyDoc_STR("Return whether paal is installed.")},
    {"set_thread_disabled", paal_rt_set_thread_disabled, METH_O,
     PyDoc_STR("Enable or disable paal eval-frame handling for this thread.")},
    {"entry_mode", paal_rt_entry_mode, METH_NOARGS,
     PyDoc_STR("How frames reach compiled code: 'hook', 'vectorcall', or None when nothing is installed.")},
    {"has_vectorcall_entry", paal_rt_has_vectorcall_entry, METH_O,
     PyDoc_STR("Whether a function has been given paal's vectorcall entry.")},
    {"hookless_start", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_rt_hookless_start)),
     METH_FASTCALL,
     PyDoc_STR("sys.monitoring's PY_START callback for a session installed with no eval-frame hook.")},
    {"swap_vectorcalls", paal_rt_swap_vectorcalls, METH_NOARGS,
     PyDoc_STR("Give every function put down by hookless_start the vectorcall entry, in one stop-the-world.")},
    {"pending_swaps", paal_rt_pending_swaps, METH_NOARGS,
     PyDoc_STR("How many functions are waiting for swap_vectorcalls.")},
    {"get_code_state", paal_rt_get_code_state, METH_O,
     PyDoc_STR("Return paal runtime state for a code object.")},
    {"code_state_addr", paal_rt_code_state_addr, METH_O,
     PyDoc_STR("The address of a code object's runtime state (created if need be): a known call's pin (docs/54).")},
    {"disable_code", paal_rt_disable_code, METH_O,
     PyDoc_STR("Disable paal runtime handling for a code object.")},
    {"enqueue_compile_request", paal_rt_enqueue_compile_request, METH_O,
     PyDoc_STR("Queue a code object for compilation.")},
    {"get_compile_queue_length", paal_rt_get_compile_queue_length, METH_NOARGS,
     PyDoc_STR("The number of code objects waiting in the compile queue.")},
    {"request_tier_up", paal_rt_request_tier_up, METH_O,
     PyDoc_STR("Queue an optimizing recompile of a READY code.")},
    {"arm_tier_up", paal_rt_arm_tier_up, METH_VARARGS,
     PyDoc_STR("Arm a READY code's recompile request for `threshold` native entries from now (0: disarm).")},
    {"take_compile_request", _PyCFunction_CAST(paal_rt_take_compile_request), METH_VARARGS | METH_KEYWORDS,
     PyDoc_STR("Take one queued code object for compilation, or None.")},
    {"take_compile_request_with_origin", paal_rt_take_compile_request_with_origin, METH_NOARGS, nullptr},
    {"take_compile_request_for_worker", paal_rt_take_compile_request_for_worker, METH_NOARGS, nullptr},
    {"finish_compile_request", paal_rt_finish_compile_request, METH_O, nullptr},
    {"mark_failed", paal_rt_mark_failed, METH_VARARGS,
     PyDoc_STR("Mark a code object as failed.")},
    {"attach_code", paal_rt_attach_code, METH_VARARGS,
     PyDoc_STR("Attach executable native code to a code object.")},
    {"set_direct_entry", paal_rt_set_direct_entry, METH_VARARGS,
     PyDoc_STR("Give a READY code its direct entry, by address (0 takes it away): docs/80.")},
    {"set_frameless_entry", paal_rt_set_frameless_entry, METH_VARARGS,
     PyDoc_STR("Give a READY code its frameless register-passing entry, by address (0 takes it away).")},
    {"state_frameless_status", paal_rt_state_frameless_status, METH_O,
     PyDoc_STR("Probe a pinned code state's frameless status: 1=ready, -1=opt-without-frameless, 0=unsettled.")},
    {"direct_entry_facts", paal_rt_direct_entry_facts, METH_O,
     PyDoc_STR("What a code's direct entry is made from: sizes, addresses, the session's generation (docs/80).")},

    // Diagnostics, ABC setup, global cells & noted types
    {"set_diagnostics", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(paal_rt_set_diagnostics)),
     METH_VARARGS | METH_KEYWORDS,
     PyDoc_STR("Turn the diagnostics counters on or off (attr_misses=bool).")},
    {"get_attr_misses", paal_rt_get_attr_misses, METH_VARARGS,
     PyDoc_STR("The counted LOAD_ATTR generic-path sites: {(code, offset): count}; get_attr_misses(True) resets.")},
    {"abc_setup", paal_rt_abc_setup, METH_VARARGS,
     PyDoc_STR("Pin abc.ABCMeta, _abc._abc_instancecheck and the _abc module for isinstance against ABCs (docs/60).")},
    {"abc_counter_addr", paal_rt_abc_counter_addr, METH_NOARGS,
     PyDoc_STR("Address of _abcmodule_state.abc_invalidation_counter (0 if ABC setup has not succeeded).")},
    {"sga_setup", paal_rt_sga_setup, METH_VARARGS,
     PyDoc_STR("Pin typing._SpecialGenericAlias at its unmodified version for fast isinstance/issubclass.")},
    {"sga_origin_layout", paal_rt_sga_origin_layout, METH_NOARGS,
     PyDoc_STR("Return (version, value_offset, valid_offset) for _SpecialGenericAlias.__origin__, or None.")},
    {"partial_setup", paal_rt_partial_setup, METH_O,
     PyDoc_STR("Discover member offsets of functools.partial for fused CallMapCtor fast path.")},
    {"global_cells_alloc", paal_rt_global_cells_alloc, METH_O,
     PyDoc_STR("A zeroed block of global cache cells, by size in bytes: its address (docs/55).")},
    {"global_cells_release", paal_rt_global_cells_release, METH_VARARGS,
     PyDoc_STR("Take a cell block out of the watch registry and free it (docs/55).")},
    {"global_watch_available", paal_rt_global_watch_available, METH_NOARGS,
     PyDoc_STR("Can this interpreter watch globals dicts (a dict watcher id to spare, docs/55)?")},
    {"deps_alloc", paal_rt_deps_alloc, METH_NOARGS,
     PyDoc_STR("Allocate a per-compile watcher dependency block; returns the address of its validity word.")},
    {"deps_release", paal_rt_deps_release, METH_O,
     PyDoc_STR("Unregister and free a per-compile watcher dependency block.")},
    {"deps_watch_global", paal_rt_deps_watch_global, METH_VARARGS,
     PyDoc_STR("Watch (globals, builtins, name) == expected against a dependency block.")},
    {"deps_watch_type", paal_rt_deps_watch_type, METH_VARARGS,
     PyDoc_STR("Watch type version against a dependency block.")},
    {"deps_watch_func", paal_rt_deps_watch_func, METH_VARARGS,
     PyDoc_STR("Watch function code/defaults/kwdefaults/version against a dependency block.")},
    {"deps_is_valid", paal_rt_deps_is_valid, METH_O,
     PyDoc_STR("Whether a dependency block's validity word is still non-zero.")},
    {"refresh_st_head", paal_rt_refresh_st_head, METH_O,
     PyDoc_STR("Snapshot interp->threads.head for lock-free single-threaded fast paths when no user threads exist.")},
    {"set_workers_busy", paal_rt_set_workers_busy, METH_O,
     PyDoc_STR("Disable/enable single-threaded fast-path head while compile workers are active.")},
    {"noted_type", paal_rt_noted_type, METH_O, nullptr},
    {"note_type", paal_rt_note_type, METH_O, nullptr},
    {"settle_noted_types", paal_rt_settle_noted_types, METH_NOARGS, nullptr},
    {"noted_types_count", paal_rt_noted_types_count, METH_NOARGS, nullptr},

    // Compile-time fast-path planners (plans.cc)
    {"has_generic_getattr", paal_rt_has_generic_getattr, METH_O,
     PyDoc_STR("Whether a type's tp_getattro is the generic PyObject_GenericGetAttr.")},
    {"type_version", paal_rt_type_version, METH_O,
     PyDoc_STR("A type's version tag, assigned if it had none; 0 when none can be.")},
    {"type_keys_overflowed", paal_rt_type_keys_overflowed, METH_O,
     PyDoc_STR("Whether a heap type's inline split keys have hit SHARED_KEYS_MAX_SIZE.")},
    {"code_version", paal_rt_code_version, METH_O,
     PyDoc_STR("The function version MAKE_FUNCTION gives functions of this code object, or 0.")},
    {"plan_instance_attr", paal_rt_plan_instance_attr, METH_VARARGS,
     PyDoc_STR("Plan an instance-value attribute cache: (version, value_offset, valid_offset, ...) or None.")},
    {"plan_class_attr", paal_rt_plan_class_attr, METH_VARARGS,
     PyDoc_STR("Plan a class receiver's attribute read: (version, meta_version, value, value_type_version) or None.")},
    {"plan_class_value", paal_rt_plan_class_value, METH_VARARGS,
     PyDoc_STR("Plan a class attribute read through an instance: (type_version, keys_version, valid_offset, value[, v]) or None.")},
    {"plan_instance_method", paal_rt_plan_instance_method, METH_VARARGS,
     PyDoc_STR("Plan an ordinary-class method cache: (func, type_version, keys_version, valid_offset[, is_cm]) or None.")},
    {"plan_slot_attr", paal_rt_plan_slot_attr, METH_VARARGS,
     PyDoc_STR("Plan a LOAD_ATTR_SLOT cache for type.name: (version, offset) or None.")},
    {"plan_getset_attr", paal_rt_plan_getset_attr, METH_VARARGS,
     PyDoc_STR("Plan a C getset_descriptor read for type.name: (version, getter_addr, closure_addr) or None.")},
    {"plan_tuple_field", paal_rt_plan_tuple_field, METH_VARARGS,
     PyDoc_STR("Plan a NamedTuple field read for type.name: (version, index) or None.")},
    {"plan_own_value", paal_rt_plan_own_value, METH_VARARGS,
     PyDoc_STR("Plan `obj.__dict__[name]` for instances of a type: (version, value_offset, valid_offset) or None.")},
    {"plan_store_attr", paal_rt_plan_store_attr, METH_VARARGS,
     PyDoc_STR("Plan a STORE_ATTR cache for type.name: (kind, version, offset) or None.")},
    {"plan_field_store", paal_rt_plan_field_store, METH_VARARGS,
     PyDoc_STR("Plan a dataclass field's store into a fresh instance: (kind, version, offset) or None.")},
    {"plan_ctor_alloc", paal_rt_plan_ctor_alloc, METH_O,
     PyDoc_STR("Can a constructor splice allocate this class (docs/54)?")},
    {"plan_list_subclass_alloc", paal_rt_plan_list_subclass_alloc, METH_O,
     PyDoc_STR("Can a 0-arg list subclass constructor allocate via AllocInstance?")},
    {"immutable_vectorcall", paal_rt_immutable_vectorcall, METH_O,
     PyDoc_STR("Return tp_vectorcall address for an immutable built-in type, or 0.")},

    // Helpers & low-level testing
    {"get_helper_addrs", paal_rt_get_helper_addrs, METH_NOARGS,
     PyDoc_STR("Return runtime helper addresses for generated code.")},
    {"call_u64_func", paal_rt_call_u64_func, METH_O,
     PyDoc_STR("Call a no-argument native function returning uint64_t.")},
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
