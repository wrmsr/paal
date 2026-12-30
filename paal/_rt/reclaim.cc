// Design A zero-STW code memory reclamation and opt-in bounded code-cache eviction.

#include "python.hh"

#include <pthread.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

#include <algorithm>
#include <atomic>
#include <utility>
#include <vector>

#include "codememory.hh"
#include "codestate.hh"
#include "noted_types.hh"
#include "raii.hh"
#include "reclaim.hh"
#include "registry.hh"
#include "rt.hh"
#include "watches.hh"
#include "words.hh"

#include "internal/pycore_lock.h"
#include "internal/pycore_qsbr.h"
#include "internal/pycore_tstate.h"


namespace rt {


// === Monotonic clock & CPython 3.15t QSBR helpers ===


uint64_t
reclaim_now_ns()
{
    struct timespec ts = {0, 0};
    (void)clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<uint64_t>(ts.tv_sec) * UINT64_C(1000000000) + static_cast<uint64_t>(ts.tv_nsec);
}


static inline struct _qsbr_thread_state *
current_qsbr(PyThreadState *ts)
{
    if (ts == nullptr) {
        return nullptr;
    }
    return reinterpret_cast<_PyThreadStateImpl *>(ts)->qsbr;
}


static inline bool
qsbr_goal_reached_fast(struct _qsbr_thread_state *qsbr, uint64_t goal)
{
    if (goal == 0 || qsbr == nullptr || qsbr->shared == nullptr) {
        return true;
    }
    uint64_t rd = _Py_atomic_load_uint64_acquire(&qsbr->shared->rd_seq);
    return QSBR_LEQ(goal, rd);
}


static bool
qsbr_goal_reached_poll(struct _qsbr_thread_state *qsbr, uint64_t goal)
{
    if (goal == 0 || qsbr == nullptr || qsbr->shared == nullptr) {
        return true;
    }
    struct _qsbr_shared *shared = qsbr->shared;
    _Py_qsbr_quiescent_state(qsbr);
    uint64_t rd = _Py_atomic_load_uint64_acquire(&shared->rd_seq);
    if (QSBR_LEQ(goal, rd)) {
        return true;
    }
    PyMutex_Lock(&shared->mutex);
    uint64_t min_seq = _Py_atomic_load_uint64_acquire(&shared->wr_seq);
    Py_ssize_t sz = shared->size;
    struct _qsbr_pad *arr = shared->array;
    for (Py_ssize_t k = 0; k < sz; ++k) {
        uint64_t s = _Py_atomic_load_uint64_acquire(&arr[k].qsbr.seq);
        if (s != QSBR_OFFLINE && QSBR_LT(s, min_seq)) {
            min_seq = s;
        }
    }
    PyMutex_Unlock(&shared->mutex);
    while (QSBR_LT(rd, min_seq) && !_Py_atomic_compare_exchange_uint64(&shared->rd_seq, &rd, min_seq)) {
    }
    return QSBR_LEQ(goal, min_seq);
}


static inline uint64_t
qsbr_advance_goal_raw(PyThreadState *ts)
{
    struct _qsbr_thread_state *qsbr = current_qsbr(ts);
    if (qsbr == nullptr || qsbr->shared == nullptr) {
        return 0;
    }
    return _Py_atomic_add_uint64(&qsbr->shared->wr_seq, QSBR_INCR) + QSBR_INCR;
}


// === Per-thread ThreadCodeState registry (leaf mutex: g_tcs_mutex) ===


constinit thread_local ThreadCodeState *tls_tcs RT_TLS_FAST = nullptr;

static PyMutex g_tcs_mutex;
static ThreadCodeState *g_tcs_fast[TCS_FAST_SLOTS] = {};
static ThreadCodeState *g_tcs_head = nullptr;
static uint64_t g_next_tcs_tid = 1;
static size_t g_live_tcs_count = 0;

struct DeadTcs {
    ThreadCodeState *tcs;
    uint64_t qsbr_goal;
};

static std::vector<DeadTcs> *g_dead_tcs = nullptr;
static std::vector<ThreadCodeState *> *g_tcs_freelist = nullptr;


ThreadCodeState *const *
tcs_fast_table_addr()
{
    return g_tcs_fast;
}


static void
tcs_detach_on_thread_exit(ThreadCodeState *tcs) noexcept
{
    if (tcs == nullptr) {
        return;
    }
    // Never call Python C-API here: PyThreadState may already be torn down at pthread_exit / _Py_Finalize.
    // Stamp UINT64_MAX sentinel so the next live attached thread's sweep assigns a real QSBR goal before recycling.
    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    if (!tcs->unlinked) {
        tcs->unlinked = 1;
        _Py_atomic_store_ptr_release(&tcs->tstate, nullptr);
        _Py_atomic_store_uint64_release(&tcs->depth, 0);
        _Py_atomic_store_uint64_release(&tcs->fl_state, 0);
        int32_t slot = tcs->fast_slot;
        if (slot >= 0 && static_cast<size_t>(slot) < TCS_FAST_SLOTS) {
            if (_Py_atomic_load_ptr_relaxed(&g_tcs_fast[slot]) == tcs) {
                _Py_atomic_store_ptr_release(&g_tcs_fast[slot], nullptr);
            }
        }
        tcs->fast_slot = -1;
        if (tcs->prev != nullptr) {
            tcs->prev->next = tcs->next;
        }
        else if (g_tcs_head == tcs) {
            g_tcs_head = tcs->next;
        }
        if (tcs->next != nullptr) {
            tcs->next->prev = tcs->prev;
        }
        tcs->prev = nullptr;
        tcs->next = nullptr;
        if (g_live_tcs_count > 0) {
            g_live_tcs_count--;
        }
        try {
            if (g_dead_tcs == nullptr) {
                g_dead_tcs = new std::vector<DeadTcs>();
            }
            g_dead_tcs->push_back(DeadTcs{tcs, UINT64_MAX});
        }
        catch (...) {
            // Best-effort at thread teardown; leaving tcs leaked on OOM is safe.
        }
    }
    PyMutex_Unlock(&g_tcs_mutex);
}


struct ThreadCodeCleanup {
    ~ThreadCodeCleanup() noexcept
    {
        ThreadCodeState *tcs = tls_tcs;
        tls_tcs = nullptr;
        if (tcs != nullptr) {
            tcs_detach_on_thread_exit(tcs);
        }
    }
};


static void
tcs_reap_dead(PyThreadState *ts)
{
    struct _qsbr_thread_state *qsbr = current_qsbr(ts);
    std::vector<void **> to_free_arrays;
    uint64_t need_poll_goal = 0;
    bool need_poll = false;

    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    if (g_dead_tcs != nullptr && !g_dead_tcs->empty()) {
        uint64_t stamped = 0;
        for (DeadTcs &d : *g_dead_tcs) {
            if (d.qsbr_goal == UINT64_MAX) {
                if (stamped == 0) {
                    stamped = qsbr_advance_goal_raw(ts);
                }
                d.qsbr_goal = stamped;
            }
            if (d.qsbr_goal != 0 && !qsbr_goal_reached_fast(qsbr, d.qsbr_goal)) {
                if (!need_poll || QSBR_LT(need_poll_goal, d.qsbr_goal)) {
                    need_poll_goal = d.qsbr_goal;
                }
                need_poll = true;
            }
        }
    }
    PyMutex_Unlock(&g_tcs_mutex);

    if (need_poll) {
        (void)qsbr_goal_reached_poll(qsbr, need_poll_goal);
    }

    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    if (g_dead_tcs != nullptr && !g_dead_tcs->empty()) {
        size_t keep = 0;
        for (size_t i = 0; i < g_dead_tcs->size(); i++) {
            DeadTcs d = (*g_dead_tcs)[i];
            if (d.qsbr_goal != UINT64_MAX && qsbr_goal_reached_fast(qsbr, d.qsbr_goal)) {
                ThreadCodeState *tcs = d.tcs;
                void **cur_slots = static_cast<void **>(_Py_atomic_load_ptr_relaxed(&tcs->slots));
                if (cur_slots != nullptr && cur_slots != tcs->inline_slots) {
                    to_free_arrays.push_back(cur_slots);
                }
                if (tcs->retired_arrays != nullptr) {
                    for (void **arr : *tcs->retired_arrays) {
                        to_free_arrays.push_back(arr);
                    }
                    delete tcs->retired_arrays;
                    tcs->retired_arrays = nullptr;
                }
                if (g_tcs_freelist == nullptr) {
                    g_tcs_freelist = new std::vector<ThreadCodeState *>();
                }
                if (g_tcs_freelist->size() < 64) {
                    g_tcs_freelist->push_back(tcs);
                }
                else {
                    delete tcs;
                }
            }
            else {
                (*g_dead_tcs)[keep++] = d;
            }
        }
        g_dead_tcs->resize(keep);
    }
    PyMutex_Unlock(&g_tcs_mutex);

    for (void **arr : to_free_arrays) {
        delete[] arr;
    }
}


extern "C" ThreadCodeState *
tcs_get_or_init_slow(PyThreadState *tstate)
{
    static thread_local ThreadCodeCleanup cleanup_anchor;
    (void)&cleanup_anchor;

    int32_t tlbc_idx = (tstate != nullptr) ? reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index : -1;

    ThreadCodeState *tcs = tls_tcs;
    if (tcs != nullptr) {
        PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
        if (_Py_atomic_load_ptr_relaxed(&tcs->tstate) != tstate) {
            _Py_atomic_store_ptr_release(&tcs->tstate, tstate);
        }
        if (tlbc_idx >= 0 && static_cast<size_t>(tlbc_idx) < TCS_FAST_SLOTS) {
            if (tcs->fast_slot != tlbc_idx) {
                if (tcs->fast_slot >= 0 && static_cast<size_t>(tcs->fast_slot) < TCS_FAST_SLOTS &&
                        _Py_atomic_load_ptr_relaxed(&g_tcs_fast[tcs->fast_slot]) == tcs) {
                    _Py_atomic_store_ptr_release(&g_tcs_fast[tcs->fast_slot], nullptr);
                }
                ThreadCodeState *prev_owner = static_cast<ThreadCodeState *>(
                    _Py_atomic_load_ptr_relaxed(&g_tcs_fast[tlbc_idx]));
                if (prev_owner != nullptr && prev_owner != tcs) {
                    prev_owner->fast_slot = -1;
                }
                tcs->fast_slot = tlbc_idx;
                _Py_atomic_store_ptr_release(&g_tcs_fast[tlbc_idx], tcs);
            }
        }
        PyMutex_Unlock(&g_tcs_mutex);
        return tcs;
    }

    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    if (g_tcs_freelist != nullptr && !g_tcs_freelist->empty()) {
        tcs = g_tcs_freelist->back();
        g_tcs_freelist->pop_back();
    }
    else {
        tcs = new ThreadCodeState();
    }
    _Py_atomic_store_ptr_relaxed(&tcs->tstate, tstate);
    _Py_atomic_store_ptr_relaxed(&tcs->slots, tcs->inline_slots);
    _Py_atomic_store_uint64_relaxed(&tcs->depth, 0);
    _Py_atomic_store_uint64_relaxed(&tcs->cap, TCS_INLINE_CAP);
    _Py_atomic_store_uint64_relaxed(&tcs->fl_state, 0);
    tcs->thread_id = g_next_tcs_tid++;
    tcs->fast_slot = -1;
    tcs->unlinked = 0;
    tcs->retired_arrays = nullptr;

    tcs->prev = nullptr;
    tcs->next = g_tcs_head;
    if (g_tcs_head != nullptr) {
        g_tcs_head->prev = tcs;
    }
    g_tcs_head = tcs;
    g_live_tcs_count++;

    if (tlbc_idx >= 0 && static_cast<size_t>(tlbc_idx) < TCS_FAST_SLOTS) {
        ThreadCodeState *prev_owner = static_cast<ThreadCodeState *>(
            _Py_atomic_load_ptr_relaxed(&g_tcs_fast[tlbc_idx]));
        if (prev_owner != nullptr) {
            prev_owner->fast_slot = -1;
        }
        tcs->fast_slot = tlbc_idx;
        _Py_atomic_store_ptr_release(&g_tcs_fast[tlbc_idx], tcs);
    }
    PyMutex_Unlock(&g_tcs_mutex);

    tls_tcs = tcs;
    return tcs;
}


extern "C" void **
tcs_grow_slots(ThreadCodeState *tcs)
{
    uint64_t old_cap = _Py_atomic_load_uint64_relaxed(&tcs->cap);
    uint64_t cur_depth = _Py_atomic_load_uint64_relaxed(&tcs->depth);
    void **old_slots = static_cast<void **>(_Py_atomic_load_ptr_relaxed(&tcs->slots));

    uint64_t new_cap = old_cap < TCS_INLINE_CAP ? TCS_INLINE_CAP : old_cap * 2;
    void **new_slots = new void *[new_cap];
    for (uint64_t i = 0; i < cur_depth; i++) {
        void *v = _Py_atomic_load_ptr_relaxed(&old_slots[i]);
        _Py_atomic_store_ptr_relaxed(&new_slots[i], v);
    }

    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    if (old_slots != tcs->inline_slots) {
        if (tcs->retired_arrays == nullptr) {
            tcs->retired_arrays = new std::vector<void **>();
        }
        tcs->retired_arrays->push_back(old_slots);
    }
    _Py_atomic_store_ptr_release(&tcs->slots, new_slots);
    _Py_atomic_store_uint64_release(&tcs->cap, new_cap);
    PyMutex_Unlock(&g_tcs_mutex);

    return new_slots;
}


// === Retirement queue & Design A two-phase sweeper (leaf mutex: g_reclaim_mutex) ===


struct FlWaiter {
    uint64_t thread_id;
    uint64_t saved_epoch;
};


struct RetiredEntry {
    RetiredCompile item;
    uint64_t qsbr_goal = 0;
    bool qsbr_passed = false;
    bool has_fl_waiters = false;
    std::vector<FlWaiter> fl_waiters;
};


static PyMutex g_reclaim_mutex;
static std::vector<RetiredEntry> *g_retired_queue = nullptr;  // never freed at exit
static std::atomic<size_t> g_retired_count{0};
static std::atomic<size_t> g_retired_code_bytes{0};
static std::atomic<size_t> g_retired_deopt_bytes{0};
static std::atomic<uint64_t> g_total_retired{0};
static std::atomic<uint64_t> g_total_reaped{0};
static std::atomic<uint64_t> g_total_reaped_code_bytes{0};
static std::atomic<uint64_t> g_total_reaped_deopt_bytes{0};
static std::atomic<uint64_t> g_reclaim_sweeps{0};


void
reclaim_enqueue(RetiredCompile item)
{
    if (item.code_mem == nullptr && item.metadata == nullptr && item.unboxed_target == nullptr) {
        return;
    }
    PyThreadState *ts = PyThreadState_GetUnchecked();
    uint64_t goal = qsbr_advance_goal_raw(ts);

    RetiredEntry ent;
    ent.item = item;
    ent.qsbr_goal = goal;
    ent.qsbr_passed = (goal == 0);
    ent.has_fl_waiters = false;

    size_t cbytes = item.code_bytes;
    size_t dbytes = item.deopt_bytes;

    PyMutex_LockFlags(&g_reclaim_mutex, _Py_LOCK_DONT_DETACH);
    try {
        if (g_retired_queue == nullptr) {
            g_retired_queue = new std::vector<RetiredEntry>();
        }
        g_retired_queue->push_back(std::move(ent));
        g_retired_count.store(g_retired_queue->size(), std::memory_order_relaxed);
        g_retired_code_bytes.fetch_add(cbytes, std::memory_order_relaxed);
        g_retired_deopt_bytes.fetch_add(dbytes, std::memory_order_relaxed);
        g_total_retired.fetch_add(1, std::memory_order_relaxed);
    }
    catch (...) {
        // Best-effort under OOM: leaking the retired bundle is safe since running threads may still execute it.
    }
    PyMutex_Unlock(&g_reclaim_mutex);
}


bool
reclaim_has_pending()
{
    return g_retired_count.load(std::memory_order_relaxed) > 0;
}


size_t
reclaim_sweep(bool force_poll)
{
    PyThreadState *ts = PyThreadState_GetUnchecked();
    if (ts == nullptr) {
        return 0;
    }
    struct _qsbr_thread_state *qsbr = current_qsbr(ts);

    // Step 0: Recycle dead ThreadCodeState records whose QSBR grace period has elapsed.
    tcs_reap_dead(ts);

    // Fast bail if nothing is retired.
    if (g_retired_count.load(std::memory_order_relaxed) == 0) {
        return 0;
    }

    g_reclaim_sweeps.fetch_add(1, std::memory_order_relaxed);

    // Step 1: Find max unpassed QSBR goal and poll QSBR BEFORE snapshotting thread stacks!
    // Ordering poll BEFORE snapshot establishes the exact happens-before barrier:
    //   unlink CodeState -> qsbr_advance_goal(G) -> qsbr_goal_reached(G) -> snapshot TLS stacks/fl_depth.
    uint64_t max_goal = 0;
    bool any_unpassed = false;
    PyMutex_LockFlags(&g_reclaim_mutex, _Py_LOCK_DONT_DETACH);
    if (g_retired_queue != nullptr) {
        for (const RetiredEntry &e : *g_retired_queue) {
            if (!e.qsbr_passed) {
                if (!any_unpassed || QSBR_LT(max_goal, e.qsbr_goal)) {
                    max_goal = e.qsbr_goal;
                }
                any_unpassed = true;
            }
        }
    }
    PyMutex_Unlock(&g_reclaim_mutex);

    if (any_unpassed && !qsbr_goal_reached_fast(qsbr, max_goal)) {
        if (force_poll || g_retired_count.load(std::memory_order_relaxed) >= 4) {
            (void)qsbr_goal_reached_poll(qsbr, max_goal);
        }
    }

    // Capture rd_seq STRICTLY BEFORE Step 2's active-stack snapshot so Step 3 never treats a QSBR
    // grace period that completed AFTER Step 2 as having passed before the snapshot.
    const bool have_qsbr = (qsbr != nullptr && qsbr->shared != nullptr);
    const uint64_t snap_rd_seq = have_qsbr ? _Py_atomic_load_uint64_acquire(&qsbr->shared->rd_seq) : 0;

    // Step 2: Snapshot all active framed PCs and any threads currently inside frameless execution (zero STW).
    std::vector<uintptr_t> active_pcs;
    struct FlSnap {
        uint64_t thread_id;
        uint64_t epoch;
    };
    std::vector<FlSnap> fl_snaps;

    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    for (ThreadCodeState *tcs = g_tcs_head; tcs != nullptr; tcs = tcs->next) {
        uint64_t d = _Py_atomic_load_uint64_acquire(&tcs->depth);
        if (d > 0) {
            void **slots = static_cast<void **>(_Py_atomic_load_ptr_acquire(&tcs->slots));
            uint64_t cap = _Py_atomic_load_uint64_acquire(&tcs->cap);
            uint64_t n = d < cap ? d : cap;
            for (uint64_t i = 0; i < n; i++) {
                uintptr_t pc = reinterpret_cast<uintptr_t>(_Py_atomic_load_ptr_relaxed(&slots[i]));
                if (pc != 0) {
                    active_pcs.push_back(pc);
                }
            }
        }
        uint64_t fls = _Py_atomic_load_uint64_acquire(&tcs->fl_state);
        if ((fls & TCS_FL_DEPTH_MASK) > 0) {
            fl_snaps.push_back(FlSnap{tcs->thread_id, fls >> TCS_FL_DEPTH_BITS});
        }
    }
    PyMutex_Unlock(&g_tcs_mutex);

    auto pc_in_range = [&active_pcs](uintptr_t start, uintptr_t end) -> bool {
        if (start >= end) {
            return false;
        }
        for (uintptr_t pc : active_pcs) {
            if (pc >= start && pc < end) {
                return true;
            }
        }
        return false;
    };

    auto find_fl_snap = [&fl_snaps](uint64_t tid) -> const FlSnap * {
        for (const FlSnap &s : fl_snaps) {
            if (s.thread_id == tid) {
                return &s;
            }
        }
        return nullptr;
    };

    // Step 3: Partition g_retired_queue into `ready` vs `still_pending` under g_reclaim_mutex.
    std::vector<RetiredCompile> ready;
    size_t reaped_cbytes = 0;
    size_t reaped_dbytes = 0;

    PyMutex_LockFlags(&g_reclaim_mutex, _Py_LOCK_DONT_DETACH);
    if (g_retired_queue != nullptr && !g_retired_queue->empty()) {
        size_t keep = 0;
        for (size_t i = 0; i < g_retired_queue->size(); i++) {
            RetiredEntry &e = (*g_retired_queue)[i];

            // Phase 1: QSBR grace period must have completed STRICTLY BEFORE Step 2 snapshot.
            if (!e.qsbr_passed) {
                if (have_qsbr && !QSBR_LEQ(e.qsbr_goal, snap_rd_seq)) {
                    if (keep != i) {
                        (*g_retired_queue)[keep] = std::move(e);
                    }
                    keep++;
                    continue;
                }
                e.qsbr_passed = true;
            }

            // Phase 2a: Check framed active-code stacks.
            if (e.item.code_mem != nullptr && pc_in_range(e.item.addr_start, e.item.addr_end)) {
                if (keep != i) {
                    (*g_retired_queue)[keep] = std::move(e);
                }
                keep++;
                continue;
            }

            // Phase 2b: Check frameless active-epoch waiters (if this compile ever published a frameless/unboxed entry).
            if (e.item.has_frameless && !fl_snaps.empty()) {
                if (!e.has_fl_waiters) {
                    e.fl_waiters.reserve(fl_snaps.size());
                    for (const FlSnap &s : fl_snaps) {
                        e.fl_waiters.push_back(FlWaiter{s.thread_id, s.epoch});
                    }
                    e.has_fl_waiters = true;
                    if (keep != i) {
                        (*g_retired_queue)[keep] = std::move(e);
                    }
                    keep++;
                    continue;
                }
                else {
                    size_t wkeep = 0;
                    for (size_t wi = 0; wi < e.fl_waiters.size(); wi++) {
                        const FlWaiter &w = e.fl_waiters[wi];
                        const FlSnap *cur = find_fl_snap(w.thread_id);
                        // Thread cleared if it exited, or currently has fl_depth == 0 (not in fl_snaps),
                        // or dropped through fl_depth == 0 at least once (epoch changed).
                        if (cur != nullptr && cur->epoch == w.saved_epoch) {
                            e.fl_waiters[wkeep++] = w;
                        }
                    }
                    e.fl_waiters.resize(wkeep);
                    if (!e.fl_waiters.empty()) {
                        if (keep != i) {
                            (*g_retired_queue)[keep] = std::move(e);
                        }
                        keep++;
                        continue;
                    }
                }
            }

            // All phases passed: safe to destroy outside all locks!
            reaped_cbytes += e.item.code_bytes;
            reaped_dbytes += e.item.deopt_bytes;
            ready.push_back(e.item);
        }
        g_retired_queue->resize(keep);
        g_retired_count.store(keep, std::memory_order_relaxed);
        g_retired_code_bytes.fetch_sub(reaped_cbytes, std::memory_order_relaxed);
        g_retired_deopt_bytes.fetch_sub(reaped_dbytes, std::memory_order_relaxed);
    }
    PyMutex_Unlock(&g_reclaim_mutex);

    if (ready.empty()) {
        return 0;
    }

    // Step 4: Destroy metadata, CodeMemory, and UnboxedTarget OUTSIDE all locks.
    for (RetiredCompile &rc : ready) {
        Py_XDECREF(rc.metadata);
        Py_XDECREF(rc.code_mem);
        if (rc.unboxed_target != nullptr) {
            PyMem_RawFree(rc.unboxed_target);
        }
    }

    g_total_reaped.fetch_add(ready.size(), std::memory_order_relaxed);
    g_total_reaped_code_bytes.fetch_add(reaped_cbytes, std::memory_order_relaxed);
    g_total_reaped_deopt_bytes.fetch_add(reaped_dbytes, std::memory_order_relaxed);
    return ready.size();
}


// === Stage 3: Live active-code registry & opt-in bounded code-cache eviction ===
// Default max_code_bytes == 0 (disabled / unlimited; zero overhead when off).


static PyMutex g_live_list_mutex;
static CodeState *g_live_head = nullptr;
static CodeState *g_clock_hand = nullptr;
static std::atomic<size_t> g_live_count{0};
static std::atomic<size_t> g_active_code_bytes{0};
static std::atomic<size_t> g_active_deopt_bytes{0};

std::atomic<int> g_compile_paused{0};
static std::atomic<uint64_t> g_max_code_bytes{0};
static std::atomic<uint64_t> g_high_watermark_bytes{0};
static std::atomic<uint64_t> g_low_watermark_bytes{0};
static std::atomic<uint64_t> g_evict_idle_ns{UINT64_C(30000000000)};  // 30s default when budget enabled
static std::atomic<uint64_t> g_total_evictions{0};
static std::atomic<uint64_t> g_eviction_sweeps{0};


static void
budget_update_pause_flag()
{
    uint64_t max_b = g_max_code_bytes.load(std::memory_order_relaxed);
    if (max_b == 0) {
        g_compile_paused.store(0, std::memory_order_relaxed);
        return;
    }
    size_t active =
        g_active_code_bytes.load(std::memory_order_relaxed) +
        g_active_deopt_bytes.load(std::memory_order_relaxed);
    if (active >= max_b) {
        g_compile_paused.store(1, std::memory_order_relaxed);
    }
    else {
        uint64_t low_b = g_low_watermark_bytes.load(std::memory_order_relaxed);
        if (active <= low_b || active < max_b) {
            if (g_compile_paused.load(std::memory_order_relaxed) != 0 && active <= low_b) {
                g_compile_paused.store(0, std::memory_order_relaxed);
            }
        }
    }
}


void
live_list_update(CodeState *cs, size_t new_code_bytes, size_t new_deopt_bytes)
{
    PyMutexNoDetachGuard guard(&g_live_list_mutex);
    size_t old_c = cs->active_code_bytes;
    size_t old_d = cs->active_deopt_bytes;
    cs->active_code_bytes = new_code_bytes;
    cs->active_deopt_bytes = new_deopt_bytes;

    if (new_code_bytes >= old_c) {
        g_active_code_bytes.fetch_add(new_code_bytes - old_c, std::memory_order_relaxed);
    }
    else {
        g_active_code_bytes.fetch_sub(old_c - new_code_bytes, std::memory_order_relaxed);
    }
    if (new_deopt_bytes >= old_d) {
        g_active_deopt_bytes.fetch_add(new_deopt_bytes - old_d, std::memory_order_relaxed);
    }
    else {
        g_active_deopt_bytes.fetch_sub(old_d - new_deopt_bytes, std::memory_order_relaxed);
    }

    if (!cs->live_linked) {
        cs->live_prev = nullptr;
        cs->live_next = g_live_head;
        if (g_live_head != nullptr) {
            g_live_head->live_prev = cs;
        }
        g_live_head = cs;
        cs->live_linked = 1;
        g_live_count.fetch_add(1, std::memory_order_relaxed);
    }
    budget_update_pause_flag();
}


void
live_list_unlink(CodeState *cs)
{
    PyMutexNoDetachGuard guard(&g_live_list_mutex);
    size_t old_c = cs->active_code_bytes;
    size_t old_d = cs->active_deopt_bytes;
    cs->active_code_bytes = 0;
    cs->active_deopt_bytes = 0;
    if (old_c > 0) {
        g_active_code_bytes.fetch_sub(old_c, std::memory_order_relaxed);
    }
    if (old_d > 0) {
        g_active_deopt_bytes.fetch_sub(old_d, std::memory_order_relaxed);
    }
    if (cs->live_linked) {
        if (g_clock_hand == cs) {
            g_clock_hand = cs->live_next;
        }
        if (cs->live_prev != nullptr) {
            cs->live_prev->live_next = cs->live_next;
        }
        else if (g_live_head == cs) {
            g_live_head = cs->live_next;
        }
        if (cs->live_next != nullptr) {
            cs->live_next->live_prev = cs->live_prev;
        }
        cs->live_prev = nullptr;
        cs->live_next = nullptr;
        cs->live_linked = 0;
        g_live_count.fetch_sub(1, std::memory_order_relaxed);
    }
    budget_update_pause_flag();
}


void
reclaim_touch_code_state(CodeState *cs)
{
    uint8_t expected = 1;
    if (_Py_atomic_compare_exchange_uint8(&cs->cold_probe_state, &expected, 2)) {
        _Py_atomic_store_uint64_relaxed(&cs->last_used_ns, reclaim_now_ns());
        cs_refresh_fast(cs);
    }
}


void
budget_configure(
    uint64_t max_code_bytes,
    uint64_t high_watermark_bytes,
    uint64_t low_watermark_bytes,
    uint64_t evict_idle_ns
)
{
    if (max_code_bytes == 0) {
        g_max_code_bytes.store(0, std::memory_order_release);
        g_high_watermark_bytes.store(0, std::memory_order_release);
        g_low_watermark_bytes.store(0, std::memory_order_release);
        g_evict_idle_ns.store(UINT64_C(30000000000), std::memory_order_release);
        g_compile_paused.store(0, std::memory_order_release);
        return;
    }
    if (high_watermark_bytes == 0 || high_watermark_bytes > max_code_bytes) {
        high_watermark_bytes = (max_code_bytes * 85) / 100;
        if (high_watermark_bytes == 0) {
            high_watermark_bytes = max_code_bytes;
        }
    }
    if (low_watermark_bytes == 0 || low_watermark_bytes > high_watermark_bytes) {
        low_watermark_bytes = (max_code_bytes * 70) / 100;
    }
    g_max_code_bytes.store(max_code_bytes, std::memory_order_release);
    g_high_watermark_bytes.store(high_watermark_bytes, std::memory_order_release);
    g_low_watermark_bytes.store(low_watermark_bytes, std::memory_order_release);
    g_evict_idle_ns.store(evict_idle_ns > 0 ? evict_idle_ns : UINT64_C(30000000000), std::memory_order_release);
    budget_update_pause_flag();
}


bool
budget_sweep_needed()
{
    uint64_t max_b = g_max_code_bytes.load(std::memory_order_relaxed);
    if (max_b == 0) {
        return false;
    }
    size_t active =
        g_active_code_bytes.load(std::memory_order_relaxed) +
        g_active_deopt_bytes.load(std::memory_order_relaxed);
    return active >= g_high_watermark_bytes.load(std::memory_order_relaxed);
}


static PyObject *
sweep_code_cache_impl(RtState *state, bool force)
{
    PyObject *evicted_list = PyList_New(0);
    if (evicted_list == nullptr) {
        return nullptr;
    }

    uint64_t max_b = g_max_code_bytes.load(std::memory_order_acquire);
    if (max_b == 0) {
        g_compile_paused.store(0, std::memory_order_relaxed);
        return evicted_list;
    }

    // 1. Reclaim any already-retired code first before evicting active code.
    (void)reclaim_sweep(true);

    uint64_t high_b = g_high_watermark_bytes.load(std::memory_order_acquire);
    uint64_t low_b = g_low_watermark_bytes.load(std::memory_order_acquire);
    uint64_t idle_ns = g_evict_idle_ns.load(std::memory_order_acquire);
    size_t active =
        g_active_code_bytes.load(std::memory_order_relaxed) +
        g_active_deopt_bytes.load(std::memory_order_relaxed);

    if (active < high_b && !force) {
        if (active <= low_b) {
            g_compile_paused.store(0, std::memory_order_relaxed);
        }
        return evicted_list;
    }

    g_eviction_sweeps.fetch_add(1, std::memory_order_relaxed);
    uint64_t now = reclaim_now_ns();

    // 2. Gather candidate PyCodeObjects safely under g_live_list_mutex using _Py_TryIncref so we never resurrect
    //    a dying code object racing with free_code_state(). When hard-capped (active >= max_b) or forced, scan the
    //    full live list so a tight budget clears stale entries from earlier sessions promptly instead of starving
    //    across many 1-second sweep intervals.
    std::vector<PyCodeObject *> candidates;
    {
        PyMutexNoDetachGuard guard(&g_live_list_mutex);
        size_t total_live = g_live_count.load(std::memory_order_relaxed);
        size_t budget_scan = (force || active >= max_b) ? total_live : std::min<size_t>(total_live, 512);
        CodeState *cur = (g_clock_hand != nullptr) ? g_clock_hand : g_live_head;
        for (size_t scanned = 0; scanned < budget_scan && cur != nullptr; scanned++) {
            PyCodeObject *co = cur->code;
            if (co != nullptr && _Py_TryIncref(reinterpret_cast<PyObject *>(co))) {
                candidates.push_back(co);
            }
            cur = cur->live_next;
            if (cur == nullptr) {
                cur = g_live_head;
            }
        }
        g_clock_hand = cur;
    }

    // 3. Process candidates in three passes:
    //    - Pass 0: dead or superseded-engine entries (`status != CODE_READY` or `generation < state->reuse_from`).
    //      Retired unconditionally so stale code from prior engines never pins budget bytes.
    //    - Pass 1: clock-hand transient Tier-1 code (`CODE_POOL_TRANSIENT`, skipping active tier-ups). Uses the same
    //      second-chance probe as Tier-2 so hot functions warming up are not livelock-evicted ahead of cold Tier-2.
    //    - Pass 2: clock-hand Tier-2 optimized code (`CODE_POOL_OPTIMIZED`).
    std::vector<RetiredCompile> to_retire;

    for (int pass = 0; pass < 3; pass++) {
        for (PyCodeObject *co : candidates) {
            if (pass > 0) {
                active =
                    g_active_code_bytes.load(std::memory_order_relaxed) +
                    g_active_deopt_bytes.load(std::memory_order_relaxed);
                if (active <= low_b) {
                    break;
                }
            }

            RetiredCompile retired;
            bool did_evict = false;
            {
                RuntimeLockGuard rguard;
                CodeState *cs = find_code_state(state, co);
                if (cs == nullptr || cs->code_mem == nullptr) {
                    continue;
                }
                int status = cs_status(cs);
                bool is_dead = (
                    status != CODE_READY ||
                    (state->installed && _Py_atomic_load_uint64_relaxed(&cs->generation) < state->reuse_from)
                );
                if (pass == 0) {
                    if (!is_dead) {
                        continue;
                    }
                    did_evict = true;
                }
                else {
                    if (is_dead) {
                        continue;
                    }
                    bool is_transient = (_Py_atomic_load_uint8_relaxed(&cs->active_pool) == CODE_POOL_TRANSIENT);
                    if ((pass == 1) != is_transient) {
                        continue;
                    }
                    if (is_transient && _Py_atomic_load_int_acquire(&cs->tier_up_queued) != TIER_UP_IDLE) {
                        continue;
                    }

                    uint8_t pstate = _Py_atomic_load_uint8_relaxed(&cs->cold_probe_state);
                    uint64_t last_ns = _Py_atomic_load_uint64_relaxed(&cs->last_used_ns);
                    bool aged_out = force || (now >= last_ns && (now - last_ns) >= idle_ns);

                    if (pstate == 0) {
                        // Arm clock second-chance probe (temporarily clears fast_* so next call touches last_used_ns).
                        _Py_atomic_store_uint64_relaxed(&cs->last_used_ns, now);
                        _Py_atomic_store_uint8_release(&cs->cold_probe_state, 1);
                        cs_refresh_fast(cs);
                        continue;
                    }
                    else if (pstate == 2) {
                        // Function was called since arming: it is hot; give it a second chance.
                        _Py_atomic_store_uint8_release(&cs->cold_probe_state, 0);
                        cs_refresh_fast(cs);
                        continue;
                    }
                    else if (pstate == 1) {
                        if (!aged_out) {
                            continue;
                        }
                        // Still untouched after idle_ns: claim eviction via CAS 1 -> 0 so concurrent touch cannot race.
                        uint8_t expected = 1;
                        if (!_Py_atomic_compare_exchange_uint8(&cs->cold_probe_state, &expected, 0)) {
                            // A thread touched it just now!
                            _Py_atomic_store_uint8_release(&cs->cold_probe_state, 0);
                            cs_refresh_fast(cs);
                            continue;
                        }
                        did_evict = true;
                    }
                }

                if (did_evict) {
                    CodeMemory *cm = reinterpret_cast<CodeMemory *>(cs->code_mem);
                    retired.code_mem = cs->code_mem;
                    retired.metadata = cs->metadata;
                    retired.unboxed_target = cs->owned_unboxed_target;
                    retired.addr_start = reinterpret_cast<uintptr_t>(cm->addr);
                    retired.addr_end = retired.addr_start + cm->size;
                    retired.code_bytes = cm->map_size;
                    retired.deopt_bytes = cs->active_deopt_bytes;
                    retired.has_frameless = (cs->had_frameless != 0);
                    retired.has_unboxed = (cs->had_unboxed != 0);

                    cs->code_mem = nullptr;
                    cs->metadata = nullptr;
                    cs->owned_unboxed_target = nullptr;
                    cs->retired_count++;
                    cs->had_frameless = 0;
                    cs->had_unboxed = 0;
                    _Py_atomic_store_uint8_release(&cs->cold_probe_state, 0);
                    _Py_atomic_store_ptr_release(&cs->saved_entry, nullptr);
                    cs->saved_direct = nullptr;
                    cs->saved_frameless = nullptr;
                    cs->saved_unboxed_target = nullptr;
                    _Py_atomic_store_ptr_release(&cs->active_dep_valid, nullptr);
                    _Py_atomic_store_ptr_release(&cs->direct, nullptr);
                    _Py_atomic_store_ptr_release(&cs->frameless, nullptr);
                    _Py_atomic_store_ptr_release(&cs->unboxed_target, nullptr);
                    _Py_atomic_store_ptr_release(&cs->entry, nullptr);
                    if (status == CODE_READY) {
                        _Py_atomic_store_uint64_relaxed(&cs->counter, 0);
                        _Py_atomic_store_uint64_relaxed(&cs->tier_up_at, 0);
                        _Py_atomic_store_int_release(&cs->tier_up_queued, TIER_UP_IDLE);
                        cs_set_status(cs, CODE_COUNTING);
                    }
                    cs_refresh_fast(cs);
                    live_list_unlink(cs);
                    g_total_evictions.fetch_add(1, std::memory_order_relaxed);
                }
            }

            if (did_evict) {
                to_retire.push_back(retired);
                if (PyList_Append(evicted_list, reinterpret_cast<PyObject *>(co)) < 0) {
                    PyErr_Clear();
                }
            }
        }
    }

    for (PyCodeObject *co : candidates) {
        Py_DECREF(co);
    }

    for (RetiredCompile &rc : to_retire) {
        reclaim_enqueue(rc);
    }

    if (!to_retire.empty()) {
        (void)reclaim_sweep(true);
    }

    // 4. Hard-cap pause check (YJIT style): if still >= max_code_bytes after eviction, pause new compiles.
    active =
        g_active_code_bytes.load(std::memory_order_relaxed) +
        g_active_deopt_bytes.load(std::memory_order_relaxed);
    if (active >= max_b) {
        g_compile_paused.store(1, std::memory_order_release);
    }
    else if (active <= low_b || active < high_b) {
        g_compile_paused.store(0, std::memory_order_release);
    }

    return evicted_list;
}


// === Fork hook & module initialization ===


static void
atfork_child()
{
    code_arena_after_fork_child();
    codestate_after_fork_child();
    watches_after_fork_child();
    noted_types_after_fork_child();
    words_after_fork_child();
    memset(&g_tcs_mutex, 0, sizeof(g_tcs_mutex));
    memset(&g_reclaim_mutex, 0, sizeof(g_reclaim_mutex));
    memset(&g_live_list_mutex, 0, sizeof(g_live_list_mutex));

    // Only the calling thread survived fork(): clear foreign ThreadCodeState entries so dead parent threads
    // never block code reclamation in the child.
    ThreadCodeState *mine = tls_tcs;
    for (size_t i = 0; i < TCS_FAST_SLOTS; i++) {
        g_tcs_fast[i] = nullptr;
    }
    if (mine != nullptr) {
        mine->prev = nullptr;
        mine->next = nullptr;
        g_tcs_head = mine;
        g_live_tcs_count = 1;
        if (mine->fast_slot >= 0 && static_cast<size_t>(mine->fast_slot) < TCS_FAST_SLOTS) {
            g_tcs_fast[mine->fast_slot] = mine;
        }
    }
    else {
        g_tcs_head = nullptr;
        g_live_tcs_count = 0;
    }
}


static std::atomic<bool> g_reclaim_inited{false};


void
reclaim_init()
{
    bool expected = false;
    if (g_reclaim_inited.compare_exchange_strong(expected, true)) {
        (void)pthread_atfork(nullptr, nullptr, atfork_child);
    }
}


// === Stats builders & Python API methods ===


PyObject *
reclaim_build_stats_dict(uint64_t sync_core_count, uint64_t poisoned_count, bool poison_enabled)
{
    size_t live_threads = 0;
    size_t active_frames = 0;
    size_t active_frameless = 0;
    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    live_threads = g_live_tcs_count;
    for (ThreadCodeState *tcs = g_tcs_head; tcs != nullptr; tcs = tcs->next) {
        active_frames += static_cast<size_t>(_Py_atomic_load_uint64_acquire(&tcs->depth));
        active_frameless += static_cast<size_t>(
            _Py_atomic_load_uint64_acquire(&tcs->fl_state) & TCS_FL_DEPTH_MASK
        );
    }
    PyMutex_Unlock(&g_tcs_mutex);

    return Py_BuildValue(
        "{s:n,s:n,s:n,s:K,s:K,s:K,s:K,s:K,s:n,s:n,s:n,s:K,s:K,s:O}",
        "retired_pending", static_cast<Py_ssize_t>(g_retired_count.load(std::memory_order_relaxed)),
        "retired_code_bytes", static_cast<Py_ssize_t>(g_retired_code_bytes.load(std::memory_order_relaxed)),
        "retired_deopt_bytes", static_cast<Py_ssize_t>(g_retired_deopt_bytes.load(std::memory_order_relaxed)),
        "total_retired", static_cast<unsigned long long>(g_total_retired.load(std::memory_order_relaxed)),
        "total_reaped", static_cast<unsigned long long>(g_total_reaped.load(std::memory_order_relaxed)),
        "total_reaped_code_bytes",
        static_cast<unsigned long long>(g_total_reaped_code_bytes.load(std::memory_order_relaxed)),
        "total_reaped_deopt_bytes",
        static_cast<unsigned long long>(g_total_reaped_deopt_bytes.load(std::memory_order_relaxed)),
        "sweeps", static_cast<unsigned long long>(g_reclaim_sweeps.load(std::memory_order_relaxed)),
        "tracked_threads", static_cast<Py_ssize_t>(live_threads),
        "active_frames", static_cast<Py_ssize_t>(active_frames),
        "active_frameless", static_cast<Py_ssize_t>(active_frameless),
        "sync_core_barriers", static_cast<unsigned long long>(sync_core_count),
        "poisoned_frees", static_cast<unsigned long long>(poisoned_count),
        "poison_enabled", poison_enabled ? Py_True : Py_False
    );
}


PyObject *
budget_build_stats_dict()
{
    return Py_BuildValue(
        "{s:K,s:K,s:K,s:K,s:n,s:n,s:n,s:K,s:K,s:O}",
        "max_code_bytes", static_cast<unsigned long long>(g_max_code_bytes.load(std::memory_order_relaxed)),
        "high_watermark_bytes",
        static_cast<unsigned long long>(g_high_watermark_bytes.load(std::memory_order_relaxed)),
        "low_watermark_bytes",
        static_cast<unsigned long long>(g_low_watermark_bytes.load(std::memory_order_relaxed)),
        "evict_idle_ns", static_cast<unsigned long long>(g_evict_idle_ns.load(std::memory_order_relaxed)),
        "live_codes", static_cast<Py_ssize_t>(g_live_count.load(std::memory_order_relaxed)),
        "active_code_bytes", static_cast<Py_ssize_t>(g_active_code_bytes.load(std::memory_order_relaxed)),
        "active_deopt_bytes", static_cast<Py_ssize_t>(g_active_deopt_bytes.load(std::memory_order_relaxed)),
        "evictions", static_cast<unsigned long long>(g_total_evictions.load(std::memory_order_relaxed)),
        "eviction_sweeps", static_cast<unsigned long long>(g_eviction_sweeps.load(std::memory_order_relaxed)),
        "compile_paused", g_compile_paused.load(std::memory_order_relaxed) ? Py_True : Py_False
    );
}


static PyObject *
py_reclaim_code_memory(PyObject *Py_UNUSED(module), PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("force_poll"),
        const_cast<char *>("release_reserve"),
        nullptr,
    };
    int force_poll = 1;
    int release_reserve = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|pp:reclaim_code_memory", kwlist, &force_poll, &release_reserve)) {
        return nullptr;
    }
    size_t reaped = reclaim_sweep(force_poll != 0);
    size_t unmapped = code_arena_reclaim_empty_chunks(release_reserve != 0);
    return Py_BuildValue(
        "{s:n,s:n,s:n}",
        "reaped", static_cast<Py_ssize_t>(reaped),
        "unmapped_chunks", static_cast<Py_ssize_t>(unmapped),
        "pending", static_cast<Py_ssize_t>(g_retired_count.load(std::memory_order_relaxed))
    );
}
RT_METHOD(
    reclaim_code_memory,
    py_reclaim_code_memory,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("Run a Design A code-memory reclamation sweep and optionally release empty reserve chunks.")
);


static PyObject *
py_set_code_budget(PyObject *Py_UNUSED(module), PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("max_code_bytes"),
        const_cast<char *>("high_watermark_bytes"),
        const_cast<char *>("low_watermark_bytes"),
        const_cast<char *>("evict_idle_ns"),
        nullptr,
    };
    unsigned long long max_b = 0;
    unsigned long long high_b = 0;
    unsigned long long low_b = 0;
    unsigned long long idle_ns = 0;
    if (!PyArg_ParseTupleAndKeywords(
        args, kwargs, "|KKKK:set_code_budget", kwlist, &max_b, &high_b, &low_b, &idle_ns
    )) {
        return nullptr;
    }
    budget_configure(
        static_cast<uint64_t>(max_b),
        static_cast<uint64_t>(high_b),
        static_cast<uint64_t>(low_b),
        static_cast<uint64_t>(idle_ns)
    );
    return budget_build_stats_dict();
}
RT_METHOD(
    set_code_budget,
    py_set_code_budget,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("Configure opt-in code cache budget & watermarks (max_code_bytes=0 disables eviction & cap).")
);


static PyObject *
py_sweep_code_cache(PyObject *module, PyObject *args, PyObject *kwargs)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    static char *kwlist[] = {
        const_cast<char *>("force"),
        nullptr,
    };
    int force = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|p:sweep_code_cache", kwlist, &force)) {
        return nullptr;
    }
    return sweep_code_cache_impl(state, force != 0);
}
RT_METHOD(
    sweep_code_cache,
    py_sweep_code_cache,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("Run one budget-aware clock eviction sweep; returns list of evicted code objects.")
);


}  // namespace rt
