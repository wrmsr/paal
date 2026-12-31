#pragma once

// Per-code runtime state (co_extra), runtime lock, active session list, fast-entry registry, and compile/tier-up
// request queues.

#include "py.h"
#include "raii.h"
#include "rt.h"

#include "internal/pycore_pyatomic_ft_wrappers.h"


// === === === //


// Every this many deopts of one code, its optimizing recompile is asked for (docs/50): a speculative plan that keeps
// missing - a cold-path inline body whose "cold" path is the common one - is dropped by that recompile. The runtime
// compiles at most once for it; a storm from anything else costs nothing further.
#define DEOPT_STORM UINT64_C(64)
#define DEOPT_WINDOW_DEFAULT_NS INT64_C(5000000000)   // 5 seconds
#define DEOPT_COOLDOWN_NS INT64_C(30000000000)        // 30 seconds
#define BACKPRESSURE_QUEUE_SOFT ((Py_ssize_t)64)


// _PyCodeObjectExtra (Objects/codeobject.c, private there): co_extra's holder. Transcribed for the pinned build.
typedef struct {
    Py_ssize_t ce_size;
    void *ce_extras[1];
} CodeObjectExtra;


enum {
    TIER_UP_IDLE = 0,
    TIER_UP_QUEUED = 1,
    TIER_UP_IN_FLIGHT = 2,
    TIER_UP_REQUEUE = 3,
};


// Shared runtime state globals (defined in codestate.c; hidden visibility for PC-relative access).
extern RtState *active_states;
extern uint64_t live_generation;
extern Py_ssize_t extra_index;
extern uint64_t generation_counter;
extern int sync_mode;


// === Runtime lock ===


int
ensure_lock(void);

void
lock_runtime(void);

void
unlock_runtime(void);

typedef struct {
    int locked;
} RuntimeLockGuard;

static inline void
runtime_lock_guard_cleanup(RuntimeLockGuard *g)
{
    if (g->locked) {
        unlock_runtime();
    }
}

static inline RuntimeLockGuard
runtime_lock_guard_acquire(void)
{
    lock_runtime();
    return (RuntimeLockGuard){1};
}

#define RUNTIME_LOCK_GUARD() \
    __attribute__((cleanup(runtime_lock_guard_cleanup), unused)) \
    RuntimeLockGuard RT_CAT(_rt_rlg_, __COUNTER__) = runtime_lock_guard_acquire()


// === Active session lookup & fast-entry registry ===


RtState *
find_active_state(PyInterpreterState *interp);

void
fast_list_link(CodeState *cs);

void
fast_list_unlink(CodeState *cs);

void
fast_list_clear_all(void);

void
codestate_after_fork_child(void);


// === Per-code co_extra state ===


int
ensure_extra_index(void);

static inline CodeState *
find_code_state(RtState *Py_UNUSED(state), PyCodeObject *code)
{
    // PyUnstable_Code_GetExtra, inlined (docs/43): this runs on every frame entry, and the exported function is a call
    // plus a type check of what is always a code object here. Lock-free reads pairing with SetExtra's release stores.
    Py_ssize_t index = extra_index;
    if (index < 0) {
        return NULL;
    }

    CodeObjectExtra *extra = (CodeObjectExtra *)FT_ATOMIC_LOAD_PTR_ACQUIRE(code->co_extra);
    if (extra == NULL || index >= extra->ce_size) {
        return NULL;
    }

    return (CodeState *)FT_ATOMIC_LOAD_PTR_ACQUIRE(extra->ce_extras[index]);
}

void
cs_refresh_fast(CodeState *cs);

CodeState *
get_or_create_code_state(RtState *state, PyCodeObject *code);

void
cs_detach_for_recompile_locked(CodeState *cs, bool for_storm);

void
cs_restore_detached_locked(CodeState *cs);

void
cs_note_deopt_site(CodeState *code_state, uint32_t off);

const char *
code_status_name(CodeStatus status);

static inline bool
is_deopt_storm(uint64_t delta, uint32_t backoff_shift)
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

// Lock-free access to the code-state fields the hook reads (see CodeState in rt.h).
static inline int
cs_status(CodeState *cs)
{
    return _Py_atomic_load_int_acquire(&cs->status);
}

static inline void
cs_set_status(CodeState *cs, int status)
{
    _Py_atomic_store_int_release(&cs->status, status);
}

// COUNTING -> QUEUED (or any from -> to), claimed by exactly one caller; returns whether this caller won.
static inline bool
cs_claim_status(CodeState *cs, int from, int to)
{
    int expected = from;
    return _Py_atomic_compare_exchange_int(&cs->status, &expected, to) != 0;
}

static inline uint64_t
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
    bool requeue_if_in_flight,
    bool is_self
);

CompileRequest
take_compile_request_locked(
    RtState *state,
    bool mark_in_flight,
    bool *was_tier_up,
    bool *was_self
);

void
detach_compile_queues(RtState *state, CodeQueue detached[4]);

void
release_detached_queues(CodeQueue detached[4]);

bool
sync_eval_event_pending(void);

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
    bool requeue_if_in_flight,
    bool detach_entry,
    void *expected_entry,
    bool for_storm,
    bool is_self,
    bool allow_sync
);

bool
note_deopt(
    PyThreadState *tstate,
    RtState *state,
    CodeState *code_state,
    PyCodeObject *code,
    _PyInterpreterFrame *frame,
    uint32_t offset,
    bool allow_sync
);
