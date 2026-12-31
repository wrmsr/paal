#pragma once

// Design A zero-STW code memory reclamation (per-thread active-code stack + frameless zero-epoch + CPython QSBR)
// and opt-in bounded code-cache eviction (clock/second-chance cold sweeper + hard-cap compile pause; disabled when
// max_code_bytes == 0).

#include "py.h"
#include "raii.h"
#include "rt.h"
#include "vec.h"

#include "internal/pycore_pyatomic_ft_wrappers.h"


// === === === //


// === Per-thread active-code state (Design A) ===


#define TCS_FAST_SLOTS ((size_t)256)
#define TCS_INLINE_CAP UINT64_C(256)

// Packed Design A frameless state word: low 20 bits hold nesting depth (`fl_depth`, max 1,048,575 >> Python's
// recursion limit) and high 44 bits hold the monotonic zero-transition epoch (`fl_zero_epoch`). Packing both into a
// single 64-bit word cuts framed->frameless exit from 2 release stores + 1 load down to 1 release store + 0 loads
// and gives the reclaimer a single-word atomic snapshot.
#define TCS_FL_DEPTH_BITS UINT64_C(20)
#define TCS_FL_DEPTH_MASK ((UINT64_C(1) << TCS_FL_DEPTH_BITS) - 1)
#define TCS_FL_EPOCH_INC (UINT64_C(1) << TCS_FL_DEPTH_BITS)

VEC_DEFINE(PtrArrVec, void **, ptr_arr_vec)


// Cache-line-aligned per-thread execution tracker.
// Hot fields live on cache line 0 (all 64-bit aligned for uniform Ty.L / ldarl / stlrl access from MIR & llpy).
typedef struct ThreadCodeState {
    // --- Hot fields (offset 0..47, exported via layout.c) ---
    _Alignas(64) PyThreadState *tstate;  // offset 0: owning PyThreadState* (identity check in fast lookup table)
    void **slots;                 // offset 8: active framed entry addresses (initially &inline_slots[0])
    uint64_t depth;               // offset 16: active framed call depth (release store on push/pop, acquire on sweep)
    uint64_t cap;                 // offset 24: capacity of `slots`
    uint64_t fl_state;            // offset 32: packed (fl_zero_epoch << 20) | fl_depth (release store, acquire sweep)
    uint64_t thread_id;           // offset 40: unique monotonic id assigned on creation

    // --- Cold management fields ---
    int32_t fast_slot;            // slot index in g_tcs_fast[] (-1 if none)
    uint8_t unlinked;             // 1 after thread exit
    struct ThreadCodeState *prev;
    struct ThreadCodeState *next;
    PtrArrVec retired_arrays;     // superseded heap slot arrays freed only after thread exit + QSBR

    // --- Inline stack (zero heap allocation for call depth <= 256) ---
    void *inline_slots[TCS_INLINE_CAP];
} ThreadCodeState;


// Fast thread-local pointer for C entry sites (zero init guard on every access; cleanup anchored via pthread_key_t).
extern _Thread_local ThreadCodeState *tls_tcs RT_TLS_FAST;

// Process-wide fast lookup table indexed by `_PyThreadStateImpl::tlbc_index` (for MIR/LLPy stubs & Vault).
ThreadCodeState *const *
tcs_fast_table_addr(void);

// Slow-path lookup/init callable from C, MIR, and LLPy (C ABI, no Python exception raised; never returns NULL).
ThreadCodeState *
tcs_get_or_init_slow(PyThreadState *tstate);

// Rare stack growth helper when active framed call depth >= cap (C ABI; returns new `slots` pointer).
void **
tcs_grow_slots(ThreadCodeState *tcs);


__attribute__((always_inline)) static inline ThreadCodeState *
tcs_fast_get(PyThreadState *tstate)
{
    ThreadCodeState *tcs = tls_tcs;
    if (__builtin_expect(tcs != NULL && _Py_atomic_load_ptr_relaxed(&tcs->tstate) == tstate, 1)) {
        return tcs;
    }

    return tcs_get_or_init_slow(tstate);
}


// Scoped guard tracking an active framed native code entry on the current thread's stack.
// Must be constructed BEFORE any QSBR quiescent state following the load of `entry`, and released right after
// `entry(...)` returns (before deopt resume or frame teardown finalizers).
typedef struct {
    ThreadCodeState *tcs;
    uint64_t prev_depth;
    bool active;
} ActiveCodeGuard;

__attribute__((always_inline)) static inline ActiveCodeGuard
active_code_guard_enter(PyThreadState *tstate, void *entry)
{
    ThreadCodeState *tcs = tcs_fast_get(tstate);
    uint64_t d = _Py_atomic_load_uint64_relaxed(&tcs->depth);
    void **slots = (void **)_Py_atomic_load_ptr_relaxed(&tcs->slots);

    if (__builtin_expect(d >= _Py_atomic_load_uint64_relaxed(&tcs->cap), 0)) {
        slots = tcs_grow_slots(tcs);
    }

    _Py_atomic_store_ptr_relaxed(&slots[d], entry);
    _Py_atomic_store_uint64_release(&tcs->depth, d + 1);
    return (ActiveCodeGuard){tcs, d, true};
}

__attribute__((always_inline)) static inline void
active_code_guard_release(ActiveCodeGuard *g)
{
    if (g->active) {
        _Py_atomic_store_uint64_release(&g->tcs->depth, g->prev_depth);
        g->active = false;
    }
}

#define ACTIVE_CODE_GUARD(name, tstate, entry) \
    __attribute__((cleanup(active_code_guard_release))) \
    ActiveCodeGuard name = active_code_guard_enter((tstate), (entry))


// Scoped guard tracking a framed->frameless native transition on the current thread.
typedef struct {
    ThreadCodeState *tcs;
    uint64_t prev_state;
} FramelessGuard;

__attribute__((always_inline)) static inline FramelessGuard
frameless_guard_enter(PyThreadState *tstate)
{
    ThreadCodeState *tcs = tcs_fast_get(tstate);
    uint64_t s = _Py_atomic_load_uint64_relaxed(&tcs->fl_state);
    _Py_atomic_store_uint64_release(&tcs->fl_state, s + 1);
    return (FramelessGuard){tcs, s};
}

__attribute__((always_inline)) static inline void
frameless_guard_cleanup(FramelessGuard *g)
{
    uint64_t next_s = g->prev_state + ((g->prev_state & TCS_FL_DEPTH_MASK) == 0 ? TCS_FL_EPOCH_INC : 0);
    _Py_atomic_store_uint64_release(&g->tcs->fl_state, next_s);
}

#define FRAMELESS_GUARD(tstate) \
    __attribute__((cleanup(frameless_guard_cleanup), unused)) \
    FramelessGuard RT_CAT(_rt_flg_, __COUNTER__) = frameless_guard_enter((tstate))


// === Retired compile records & background reclamation ===


typedef struct {
    PyObject *code_mem;                   // strong ref (CodeMemory*), may be NULL (e.g. unboxed_target-only)
    PyObject *metadata;                   // strong ref (keepalive tuple / None), may be NULL
    UnboxedTarget *unboxed_target;        // owned (PyMem_RawFree), may be NULL
    uintptr_t addr_start;
    uintptr_t addr_end;
    size_t code_bytes;
    size_t deopt_bytes;
    bool has_frameless;
    bool has_unboxed;
} RetiredCompile;


void
reclaim_init(void);

uint64_t
reclaim_now_ns(void);

// Enqueue a retired compile AFTER its CodeState pointers have been overwritten/unlinked and rt_lock released.
void
reclaim_enqueue(RetiredCompile item);

// Run one reclamation sweep (must be called OUTSIDE rt_lock, on an attached Python thread).
// Returns number of retired compiles reclaimed in this pass.
size_t
reclaim_sweep(bool force_poll);

bool
reclaim_has_pending(void);

// Live active-code registry (for Stage 3 budget accounting & clock eviction).
void
live_list_update(CodeState *cs, size_t new_code_bytes, size_t new_deopt_bytes);

void
live_list_unlink(CodeState *cs);

// Called from enter_ready / eval_frame_locked when a cold-probed code is executed (CAS 1 -> 2, restores fast_*).
void
reclaim_touch_code_state(CodeState *cs);

// Budget configuration (default max_code_bytes == 0: disabled / unlimited).
extern _Atomic int g_compile_paused;

__attribute__((always_inline)) static inline bool
budget_compile_paused(void)
{
    return atomic_load_explicit(&g_compile_paused, memory_order_relaxed) != 0;
}

void
budget_configure(
    uint64_t max_code_bytes,
    uint64_t high_watermark_bytes,
    uint64_t low_watermark_bytes,
    uint64_t evict_idle_ns
);

bool
budget_sweep_needed(void);

// Stats helpers for py_code_arena_stats().
PyObject *
reclaim_build_stats_dict(uint64_t sync_core_count, uint64_t poisoned_count, bool poison_enabled);

PyObject *
budget_build_stats_dict(void);
