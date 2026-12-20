#pragma once

// Per-code runtime state (co_extra), runtime lock, active session list, fast-entry registry, single-threaded
// fast-path head, and compile/tier-up request queues.

#include <stdint.h>

#include "python.hh"
#include "rt.hh"

#include "internal/pycore_pyatomic_ft_wrappers.h"


namespace rt {


// Every this many deopts of one code, its optimizing recompile is asked for (docs/50): a speculative plan that keeps
// missing - a cold-path inline body whose "cold" path is the common one - is dropped by that recompile. The runtime
// compiles at most once for it; a storm from anything else costs nothing further.
inline constexpr uint64_t DEOPT_STORM = 64;
inline constexpr int64_t DEOPT_WINDOW_DEFAULT_NS = 5000000000LL;   // 5 seconds
inline constexpr int64_t DEOPT_COOLDOWN_NS = 30000000000LL;        // 30 seconds
inline constexpr Py_ssize_t BACKPRESSURE_QUEUE_SOFT = 64;


// _PyCodeObjectExtra (Objects/codeobject.c, private there): co_extra's holder. Transcribed for the pinned build.
struct CodeObjectExtra {
    Py_ssize_t ce_size;
    void *ce_extras[1];
};


enum {
    TIER_UP_IDLE = 0,
    TIER_UP_QUEUED = 1,
    TIER_UP_IN_FLIGHT = 2,
    TIER_UP_REQUEUE = 3,
};


// Shared runtime state globals (defined in codestate.cc; hidden visibility for PC-relative access).
extern RtState *active_states;
extern uint64_t live_generation;
extern Py_ssize_t extra_index;
extern uint64_t generation_counter;
extern int sync_mode;

// Non-zero (`== interp->threads.head`) only when the current interpreter has zero user background threads
// besides the main thread and zero compile workers are currently running Python. Checked in llpy inline fast paths
// alongside `ob_tid == tid && ob_ref_shared == 0 && ob_mutex == 0` to elide per-object LOCK CMPXCHG
// mutex_trylock/unlock while remaining 100% safe under CPython 3.15t free-threading.
extern uintptr_t st_head;
extern uintptr_t st_expected_head;
extern Py_ssize_t st_worker_count;


// === Runtime lock ===


int
ensure_lock();

void
lock_runtime();

void
unlock_runtime();

class RuntimeLockGuard {
public:
    RuntimeLockGuard() noexcept { lock_runtime(); }
    ~RuntimeLockGuard() { unlock_runtime(); }
    RuntimeLockGuard(const RuntimeLockGuard &) = delete;
    RuntimeLockGuard &operator=(const RuntimeLockGuard &) = delete;
    RuntimeLockGuard(RuntimeLockGuard &&) = delete;
    RuntimeLockGuard &operator=(RuntimeLockGuard &&) = delete;
};


// === Active session lookup & fast-entry registry ===


RtState *
find_active_state(PyInterpreterState *interp);

void
fast_list_link(CodeState *cs);

void
fast_list_unlink(CodeState *cs);

void
fast_list_clear_all();


// === Per-code co_extra state ===


int
ensure_extra_index();

inline CodeState *
find_code_state(RtState *Py_UNUSED(state), PyCodeObject *code)
{
    // PyUnstable_Code_GetExtra, inlined (docs/43): this runs on every frame entry, and the exported function is a call
    // plus a type check of what is always a code object here. Lock-free reads pairing with SetExtra's release stores.
    Py_ssize_t index = extra_index;
    if (index < 0) {
        return nullptr;
    }
    CodeObjectExtra *extra = static_cast<CodeObjectExtra *>(FT_ATOMIC_LOAD_PTR_ACQUIRE(code->co_extra));
    if (extra == nullptr || index >= extra->ce_size) {
        return nullptr;
    }
    return static_cast<CodeState *>(FT_ATOMIC_LOAD_PTR_ACQUIRE(extra->ce_extras[index]));
}

void
cs_refresh_fast(CodeState *cs);

CodeState *
get_or_create_code_state(RtState *state, PyCodeObject *code);

void
cs_detach_for_recompile_locked(CodeState *cs, bool for_storm = false);

void
cs_restore_detached_locked(CodeState *cs);

void
cs_note_deopt_site(CodeState *code_state, uint32_t off);

const char *
code_status_name(CodeStatus status);

inline bool
is_deopt_storm(uint64_t delta, uint32_t backoff_shift = 0)
{
    if (delta == 0) {
        return false;
    }
    if (backoff_shift > 0) {
        uint64_t stride = DEOPT_STORM << backoff_shift;
        return (delta % stride) == 0;
    }
    return (
        (delta % DEOPT_STORM == 0) ||
        delta == 24 ||
        delta == (DEOPT_STORM / 2) ||
        delta == (DEOPT_STORM * 3 / 4)
    );
}

// Lock-free access to the code-state fields the hook reads (see CodeState in rt.hh).
inline int
cs_status(CodeState *cs)
{
    return _Py_atomic_load_int_acquire(&cs->status);
}

inline void
cs_set_status(CodeState *cs, int status)
{
    _Py_atomic_store_int_release(&cs->status, status);
}

// COUNTING -> QUEUED (or any from -> to), claimed by exactly one caller; returns whether this caller won.
inline bool
cs_claim_status(CodeState *cs, int from, int to)
{
    int expected = from;
    return _Py_atomic_compare_exchange_int(&cs->status, &expected, to) != 0;
}

inline uint64_t
cs_bump(uint64_t *field)
{
    // an approximate counter: a relaxed load + store, not a locked RMW, so a hot function shared by threads costs no
    // atomic read-modify-write per call (lost updates under contention only delay tier-up policy a little)
    uint64_t v = _Py_atomic_load_uint64_relaxed(field) + 1;
    _Py_atomic_store_uint64_relaxed(field, v);
    return v;
}


// === Compile & tier-up queues ===


RequestOrigin
origin_of_frame(_PyInterpreterFrame *frame);

void
origin_clear(RequestOrigin *origin);

int
queue_traverse(CodeQueue *q, visitproc visit, void *arg);

int
parse_self_prefixes(PyObject *prefixes_obj, void **out);

void *
swap_self_prefixes_locked(RtState *state, void *prefixes);

void
free_self_prefixes(void *prefixes);

bool
cs_is_self_eligible_locked(RtState *state, CodeState *cs, PyCodeObject *code);

bool
cs_is_self_eligible(RtState *state, CodeState *cs, PyCodeObject *code);

int
enqueue_code_locked(
    RtState *state,
    CodeState *code_state,
    PyCodeObject *code,
    bool tier_up,
    RequestOrigin *origin,
    bool requeue_if_in_flight = false,
    bool is_self = false
);

CompileRequest
take_compile_request_locked(RtState *state, bool mark_in_flight = false, bool *was_tier_up = nullptr);

void
detach_compile_queues(RtState *state, CodeQueue detached[4]);

void
release_detached_queues(CodeQueue detached[4]);

bool
sync_eval_event_pending();

bool
invoke_sync_callback(PyObject *sync_cb);

bool
drain_sync_pending(RtState *state);

bool
enqueue_claimed(
    RtState *state,
    CodeState *code_state,
    PyCodeObject *code,
    int revert_status,
    bool tier_up,
    _PyInterpreterFrame *frame,
    bool requeue_if_in_flight = false,
    bool detach_entry = false,
    void *expected_entry = nullptr,
    bool for_storm = false,
    bool is_self = false,
    bool allow_sync = true
);

bool
note_deopt(
    PyThreadState *tstate,
    RtState *state,
    CodeState *code_state,
    PyCodeObject *code,
    _PyInterpreterFrame *frame,
    uint32_t offset,
    bool allow_sync = true
);


}  // namespace rt
