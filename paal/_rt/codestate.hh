#pragma once

// Per-code runtime state (co_extra), runtime lock, active session list, fast-entry registry, single-threaded
// fast-path head, and compile/tier-up request queues.

#include <stdint.h>

#include "python.hh"
#include "rt.hh"

#include "internal/pycore_pyatomic_ft_wrappers.h"

#pragma GCC visibility push(hidden)


// Every this many deopts of one code, its optimizing recompile is asked for (docs/50): a speculative plan that keeps
// missing - a cold-path inline body whose "cold" path is the common one - is dropped by that recompile. The runtime
// compiles at most once for it; a storm from anything else costs nothing further.
#define PAAL_DEOPT_STORM 64
#define PAAL_DEOPT_WINDOW_DEFAULT_NS 5000000000LL    // 5 seconds
#define PAAL_DEOPT_COOLDOWN_NS       30000000000LL   // 30 seconds
#define PAAL_BACKPRESSURE_QUEUE_SOFT 64


// _PyCodeObjectExtra (Objects/codeobject.c, private there): co_extra's holder. Transcribed for the pinned build.
struct PaalCodeObjectExtra {
    Py_ssize_t ce_size;
    void *ce_extras[1];
};


enum {
    PAAL_TIER_UP_IDLE = 0,
    PAAL_TIER_UP_QUEUED = 1,
    PAAL_TIER_UP_IN_FLIGHT = 2,
    PAAL_TIER_UP_REQUEUE = 3,
};


// Shared runtime state globals (defined in codestate.cc; hidden visibility for PC-relative access).
extern PaalRtState *paal_rt_active_states;
extern uint64_t paal_rt_live_generation;
extern Py_ssize_t paal_rt_extra_index;
extern uint64_t paal_rt_generation_counter;

// Non-zero (`== interp->threads.head`) only when the current interpreter has zero user background threads
// besides the main thread and zero PAAL compile workers are currently running Python. Checked in paal/llpy
// inline fast paths alongside `ob_tid == tid && ob_ref_shared == 0 && ob_mutex == 0` to elide per-object
// LOCK CMPXCHG mutex_trylock/unlock while remaining 100% safe under CPython 3.15t free-threading.
extern uintptr_t paal_st_head;
extern uintptr_t paal_st_expected_head;
extern Py_ssize_t paal_st_worker_count;


// === Runtime lock ===


int
paal_rt_ensure_lock();

void
paal_rt_lock_runtime();

void
paal_rt_unlock_runtime();

namespace paal {

class RuntimeLockGuard {
public:
    RuntimeLockGuard() noexcept { paal_rt_lock_runtime(); }
    ~RuntimeLockGuard() { paal_rt_unlock_runtime(); }
    RuntimeLockGuard(const RuntimeLockGuard &) = delete;
    RuntimeLockGuard &operator=(const RuntimeLockGuard &) = delete;
    RuntimeLockGuard(RuntimeLockGuard &&) = delete;
    RuntimeLockGuard &operator=(RuntimeLockGuard &&) = delete;
};

}  // namespace paal


// === Active session lookup & fast-entry registry ===


PaalRtState *
paal_rt_find_active_state(PyInterpreterState *interp);

void
paal_fast_list_link(PaalCodeState *cs);

void
paal_fast_list_unlink(PaalCodeState *cs);

void
paal_fast_list_clear_all();


// === Per-code co_extra state ===


int
paal_rt_ensure_extra_index();

static inline PaalCodeState *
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

void
paal_cs_refresh_fast(PaalCodeState *cs);

PaalCodeState *
paal_rt_get_or_create_code_state(PaalRtState *state, PyCodeObject *code);

void
paal_cs_detach_for_recompile_locked(PaalCodeState *cs, bool for_storm = false);

void
paal_cs_restore_detached_locked(PaalCodeState *cs);

void
paal_cs_note_deopt_site(PaalCodeState *code_state, uint32_t off);

const char *
paal_rt_code_status_name(PaalCodeStatus status);

static inline bool
paal_rt_is_deopt_storm(uint64_t delta, uint32_t backoff_shift = 0)
{
    if (delta == 0) {
        return false;
    }
    if (backoff_shift > 0) {
        uint64_t stride = static_cast<uint64_t>(PAAL_DEOPT_STORM) << backoff_shift;
        return (delta % stride) == 0;
    }
    return (
        (delta % PAAL_DEOPT_STORM == 0) ||
        delta == 24 ||
        delta == (PAAL_DEOPT_STORM / 2) ||
        delta == (PAAL_DEOPT_STORM * 3 / 4)
    );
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


// === Compile & tier-up queues ===


PaalRequestOrigin
paal_rt_origin_of_frame(_PyInterpreterFrame *frame);

void
paal_rt_origin_clear(PaalRequestOrigin *origin);

int
paal_rt_queue_traverse(PaalCodeQueue *q, visitproc visit, void *arg);

int
paal_rt_parse_self_prefixes(PyObject *prefixes_obj, void **out);

void *
paal_rt_swap_self_prefixes_locked(PaalRtState *state, void *prefixes);

void
paal_rt_free_self_prefixes(void *prefixes);

bool
paal_cs_is_self_eligible_locked(PaalRtState *state, PaalCodeState *cs, PyCodeObject *code);

bool
paal_cs_is_self_eligible(PaalRtState *state, PaalCodeState *cs, PyCodeObject *code);

int
paal_rt_enqueue_code_locked(
    PaalRtState *state,
    PaalCodeState *code_state,
    PyCodeObject *code,
    bool tier_up,
    PaalRequestOrigin *origin,
    bool requeue_if_in_flight = false,
    bool is_self = false
);

PaalCompileRequest
paal_rt_take_compile_request_locked(PaalRtState *state, bool mark_in_flight = false, bool *was_tier_up = nullptr);

void
paal_rt_detach_compile_queues(PaalRtState *state, PaalCodeQueue detached[4]);

void
paal_rt_release_detached_queues(PaalCodeQueue detached[4]);

void
paal_rt_enqueue_claimed(
    PaalRtState *state,
    PaalCodeState *code_state,
    PyCodeObject *code,
    int revert_status,
    bool tier_up,
    _PyInterpreterFrame *frame,
    bool requeue_if_in_flight = false,
    bool detach_entry = false,
    void *expected_entry = nullptr,
    bool for_storm = false,
    bool is_self = false
);

void
paal_rt_note_deopt(
    PyThreadState *tstate,
    PaalRtState *state,
    PaalCodeState *code_state,
    PyCodeObject *code,
    _PyInterpreterFrame *frame,
    uint32_t offset
);


// === Single-threaded fast-path head (Python API) ===


PyObject *
paal_rt_refresh_st_head(PyObject *Py_UNUSED(module), PyObject *arg);

PyObject *
paal_rt_set_workers_busy(PyObject *Py_UNUSED(module), PyObject *arg);

#pragma GCC visibility pop
