#pragma once

// Design A zero-STW code memory reclamation (per-thread active-code stack + frameless zero-epoch + CPython QSBR)
// and opt-in bounded code-cache eviction (clock/second-chance cold sweeper + hard-cap compile pause; disabled when
// max_code_bytes == 0).

#include <stddef.h>
#include <stdint.h>

#include <atomic>
#include <vector>

#include "python.hh"
#include "rt.hh"

#include "internal/pycore_pyatomic_ft_wrappers.h"


namespace rt {


// === Per-thread active-code state (Design A) ===


inline constexpr size_t TCS_FAST_SLOTS = 256;
inline constexpr uint64_t TCS_INLINE_CAP = 256;

// Packed Design A frameless state word: low 20 bits hold nesting depth (`fl_depth`, max 1,048,575 >> Python's
// recursion limit) and high 44 bits hold the monotonic zero-transition epoch (`fl_zero_epoch`). Packing both into a
// single 64-bit word cuts framed->frameless exit from 2 release stores + 1 load down to 1 release store + 0 loads
// and gives the reclaimer a single-word atomic snapshot.
inline constexpr uint64_t TCS_FL_DEPTH_BITS = 20;
inline constexpr uint64_t TCS_FL_DEPTH_MASK = (uint64_t{1} << TCS_FL_DEPTH_BITS) - 1;
inline constexpr uint64_t TCS_FL_EPOCH_INC = uint64_t{1} << TCS_FL_DEPTH_BITS;


// Cache-line-aligned per-thread execution tracker.
// Hot fields live on cache line 0 (all 64-bit aligned for uniform Ty.L / ldarl / stlrl access from MIR & llpy).
struct alignas(64) ThreadCodeState {
    // --- Hot fields (offset 0..47, exported via layout.cc) ---
    PyThreadState *tstate;        // offset 0: owning PyThreadState* (identity check in fast lookup table)
    void **slots;                 // offset 8: active framed entry addresses (initially &inline_slots[0])
    uint64_t depth;               // offset 16: active framed call depth (release store on push/pop, acquire on sweep)
    uint64_t cap;                 // offset 24: capacity of `slots`
    uint64_t fl_state;            // offset 32: packed (fl_zero_epoch << 20) | fl_depth (release store, acquire sweep)
    uint64_t thread_id;           // offset 40: unique monotonic id assigned on creation

    // --- Cold management fields ---
    int32_t fast_slot;            // slot index in g_tcs_fast[] (-1 if none)
    uint8_t unlinked;             // 1 after thread exit
    ThreadCodeState *prev;
    ThreadCodeState *next;
    std::vector<void **> *retired_arrays;  // superseded heap slot arrays freed only after thread exit + QSBR

    // --- Inline stack (zero heap allocation for call depth <= 256) ---
    void *inline_slots[TCS_INLINE_CAP];
};


// Fast thread-local pointer for C++ entry sites (zero init guard on every access; cleanup anchored separately).
extern constinit thread_local ThreadCodeState *tls_tcs RT_TLS_FAST;

// Process-wide fast lookup table indexed by `_PyThreadStateImpl::tlbc_index` (for MIR/LLPy stubs & Vault).
ThreadCodeState *const *
tcs_fast_table_addr();

// Slow-path lookup/init callable from C++, MIR, and LLPy (C ABI, no Python exception raised; never returns nullptr).
extern "C" ThreadCodeState *
tcs_get_or_init_slow(PyThreadState *tstate);

// Rare stack growth helper when active framed call depth >= cap (C ABI; returns new `slots` pointer).
extern "C" void **
tcs_grow_slots(ThreadCodeState *tcs);


__attribute__((always_inline)) inline ThreadCodeState *
tcs_fast_get(PyThreadState *tstate) noexcept
{
    ThreadCodeState *tcs = tls_tcs;
    if (__builtin_expect(tcs != nullptr && _Py_atomic_load_ptr_relaxed(&tcs->tstate) == tstate, 1)) {
        return tcs;
    }
    return tcs_get_or_init_slow(tstate);
}


// RAII guard tracking an active framed native code entry on the current thread's stack.
// Must be constructed BEFORE any QSBR quiescent state following the load of `entry`, and released right after
// `entry(...)` returns (before deopt resume or frame teardown finalizers).
class ActiveCodeGuard {
    ThreadCodeState *tcs_;
    uint64_t prev_depth_;
    bool active_;

public:
    __attribute__((always_inline)) ActiveCodeGuard(PyThreadState *tstate, void *entry) noexcept
        : tcs_(tcs_fast_get(tstate)), active_(true)
    {
        uint64_t d = _Py_atomic_load_uint64_relaxed(&tcs_->depth);
        prev_depth_ = d;
        void **slots = static_cast<void **>(_Py_atomic_load_ptr_relaxed(&tcs_->slots));
        if (__builtin_expect(d >= _Py_atomic_load_uint64_relaxed(&tcs_->cap), 0)) {
            slots = tcs_grow_slots(tcs_);
        }
        _Py_atomic_store_ptr_relaxed(&slots[d], entry);
        _Py_atomic_store_uint64_release(&tcs_->depth, d + 1);
    }

    __attribute__((always_inline)) void
    release() noexcept
    {
        if (active_) {
            _Py_atomic_store_uint64_release(&tcs_->depth, prev_depth_);
            active_ = false;
        }
    }

    __attribute__((always_inline)) ~ActiveCodeGuard() noexcept
    {
        release();
    }

    ActiveCodeGuard(const ActiveCodeGuard &) = delete;
    ActiveCodeGuard &operator=(const ActiveCodeGuard &) = delete;
};


// RAII guard tracking a framed->frameless native transition on the current thread.
class FramelessGuard {
    ThreadCodeState *tcs_;
    uint64_t prev_state_;

public:
    __attribute__((always_inline)) explicit FramelessGuard(PyThreadState *tstate) noexcept
        : tcs_(tcs_fast_get(tstate))
    {
        uint64_t s = _Py_atomic_load_uint64_relaxed(&tcs_->fl_state);
        prev_state_ = s;
        _Py_atomic_store_uint64_release(&tcs_->fl_state, s + 1);
    }

    __attribute__((always_inline)) ~FramelessGuard() noexcept
    {
        uint64_t next_s = prev_state_ + ((prev_state_ & TCS_FL_DEPTH_MASK) == 0 ? TCS_FL_EPOCH_INC : 0);
        _Py_atomic_store_uint64_release(&tcs_->fl_state, next_s);
    }

    FramelessGuard(const FramelessGuard &) = delete;
    FramelessGuard &operator=(const FramelessGuard &) = delete;
};


// === Retired compile records & background reclamation ===


struct RetiredCompile {
    PyObject *code_mem = nullptr;         // strong ref (CodeMemory*), may be nullptr (e.g. unboxed_target-only)
    PyObject *metadata = nullptr;         // strong ref (keepalive tuple / None), may be nullptr
    UnboxedTarget *unboxed_target = nullptr;  // owned (PyMem_RawFree), may be nullptr
    uintptr_t addr_start = 0;
    uintptr_t addr_end = 0;
    size_t code_bytes = 0;
    size_t deopt_bytes = 0;
    bool has_frameless = false;
    bool has_unboxed = false;
};


void
reclaim_init();

uint64_t
reclaim_now_ns();

// Enqueue a retired compile AFTER its CodeState pointers have been overwritten/unlinked and rt_lock released.
void
reclaim_enqueue(RetiredCompile item);

// Run one reclamation sweep (must be called OUTSIDE rt_lock, on an attached Python thread).
// Returns number of retired compiles reclaimed in this pass.
size_t
reclaim_sweep(bool force_poll);

bool
reclaim_has_pending();

// Live active-code registry (for Stage 3 budget accounting & clock eviction).
void
live_list_update(CodeState *cs, size_t new_code_bytes, size_t new_deopt_bytes);

void
live_list_unlink(CodeState *cs);

// Called from enter_ready / eval_frame_locked when a cold-probed code is executed (CAS 1 -> 2, restores fast_*).
void
reclaim_touch_code_state(CodeState *cs);

// Budget configuration (default max_code_bytes == 0: disabled / unlimited).
extern std::atomic<int> g_compile_paused;

__attribute__((always_inline)) inline bool
budget_compile_paused() noexcept
{
    return g_compile_paused.load(std::memory_order_relaxed) != 0;
}

void
budget_configure(
    uint64_t max_code_bytes,
    uint64_t high_watermark_bytes,
    uint64_t low_watermark_bytes,
    uint64_t evict_idle_ns
);

bool
budget_sweep_needed();

// Stats helpers for py_code_arena_stats().
PyObject *
reclaim_build_stats_dict(uint64_t sync_core_count, uint64_t poisoned_count, bool poison_enabled);

PyObject *
budget_build_stats_dict();


}  // namespace rt
