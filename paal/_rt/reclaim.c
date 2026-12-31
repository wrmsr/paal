// Design A zero-STW code memory reclamation and opt-in bounded code-cache eviction.

#include "py.h"

#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "codememory.h"
#include "codestate.h"
#include "noted_types.h"
#include "raii.h"
#include "reclaim.h"
#include "registry.h"
#include "rt.h"
#include "vec.h"
#include "watches.h"
#include "words.h"

#include "internal/pycore_lock.h"
#include "internal/pycore_qsbr.h"
#include "internal/pycore_tstate.h"


// === === === //


// === Monotonic clock & CPython 3.15t QSBR helpers ===


uint64_t
reclaim_now_ns(void)
{
    struct timespec ts = {0, 0};
    (void)clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)(ts.tv_sec) * UINT64_C(1000000000) + (uint64_t)(ts.tv_nsec);
}


static inline struct _qsbr_thread_state *
current_qsbr(PyThreadState *ts)
{
    if (ts == NULL) {
        return NULL;
    }

    return ((_PyThreadStateImpl *)ts)->qsbr;
}


static inline bool
qsbr_goal_reached_fast(struct _qsbr_thread_state *qsbr, uint64_t goal)
{
    if (goal == 0 || qsbr == NULL || qsbr->shared == NULL) {
        return true;
    }

    uint64_t rd = _Py_atomic_load_uint64_acquire(&qsbr->shared->rd_seq);
    return QSBR_LEQ(goal, rd);
}


static bool
qsbr_goal_reached_poll(struct _qsbr_thread_state *qsbr, uint64_t goal)
{
    if (goal == 0 || qsbr == NULL || qsbr->shared == NULL) {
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
    if (qsbr == NULL || qsbr->shared == NULL) {
        return 0;
    }

    return _Py_atomic_add_uint64(&qsbr->shared->wr_seq, QSBR_INCR) + QSBR_INCR;
}


// === Per-thread ThreadCodeState registry (leaf mutex: g_tcs_mutex) ===


_Thread_local ThreadCodeState *tls_tcs RT_TLS_FAST = NULL;

static PyMutex g_tcs_mutex;
static ThreadCodeState *g_tcs_fast[TCS_FAST_SLOTS];
static ThreadCodeState *g_tcs_head = NULL;
static uint64_t g_next_tcs_tid = 1;
static size_t g_live_tcs_count = 0;

typedef struct {
    ThreadCodeState *tcs;
    uint64_t qsbr_goal;
} DeadTcs;

VEC_DEFINE(DeadTcsVec, DeadTcs, dead_tcs_vec)
VEC_DEFINE(TcsVec, ThreadCodeState *, tcs_vec)

static DeadTcsVec g_dead_tcs;
static TcsVec g_tcs_freelist;


ThreadCodeState *const *
tcs_fast_table_addr(void)
{
    return g_tcs_fast;
}


static void
tcs_detach_on_thread_exit(ThreadCodeState *tcs)
{
    if (tcs == NULL) {
        return;
    }

    // Never call Python C-API here: PyThreadState may already be torn down at pthread_exit / _Py_Finalize.
    // Stamp UINT64_MAX sentinel so the next live attached thread's sweep assigns a real QSBR goal before recycling.
    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    if (!tcs->unlinked) {
        tcs->unlinked = 1;
        _Py_atomic_store_ptr_release(&tcs->tstate, NULL);
        _Py_atomic_store_uint64_release(&tcs->depth, 0);
        _Py_atomic_store_uint64_release(&tcs->fl_state, 0);

        int32_t slot = tcs->fast_slot;
        if (slot >= 0 && (size_t)slot < TCS_FAST_SLOTS) {
            if (_Py_atomic_load_ptr_relaxed(&g_tcs_fast[slot]) == tcs) {
                _Py_atomic_store_ptr_release(&g_tcs_fast[slot], NULL);
            }
        }
        tcs->fast_slot = -1;

        if (tcs->prev != NULL) {
            tcs->prev->next = tcs->next;
        }
        else if (g_tcs_head == tcs) {
            g_tcs_head = tcs->next;
        }

        if (tcs->next != NULL) {
            tcs->next->prev = tcs->prev;
        }

        tcs->prev = NULL;
        tcs->next = NULL;

        if (g_live_tcs_count > 0) {
            g_live_tcs_count--;
        }

        // Best-effort at thread teardown; leaving tcs leaked on OOM is safe.
        (void)dead_tcs_vec_push(&g_dead_tcs, (DeadTcs){tcs, UINT64_MAX});
    }
    PyMutex_Unlock(&g_tcs_mutex);
}


static pthread_once_t g_tcs_key_once = PTHREAD_ONCE_INIT;
static pthread_key_t g_tcs_key;

static void
tcs_tls_destructor(void *ptr)
{
    ThreadCodeState *tcs = (ThreadCodeState *)ptr;
    if (tls_tcs == tcs) {
        tls_tcs = NULL;
    }

    if (tcs != NULL) {
        tcs_detach_on_thread_exit(tcs);
    }
}

static void
tcs_key_init(void)
{
    (void)pthread_key_create(&g_tcs_key, tcs_tls_destructor);
}


static ThreadCodeState *
tcs_alloc(void)
{
    void *ptr = NULL;
    if (posix_memalign(&ptr, 64, sizeof(ThreadCodeState)) != 0 || ptr == NULL) {
        abort();
    }

    memset(ptr, 0, sizeof(ThreadCodeState));
    return (ThreadCodeState *)ptr;
}


static void
tcs_reap_dead(PyThreadState *ts)
{
    struct _qsbr_thread_state *qsbr = current_qsbr(ts);
    AUTO_VEC(PtrArrVec, ptr_arr_vec) to_free_arrays = {0};
    uint64_t need_poll_goal = 0;
    bool need_poll = false;

    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    if (g_dead_tcs.len > 0) {
        uint64_t stamped = 0;

        for (size_t i = 0; i < g_dead_tcs.len; i++) {
            DeadTcs *d = &g_dead_tcs.data[i];
            if (d->qsbr_goal == UINT64_MAX) {
                if (stamped == 0) {
                    stamped = qsbr_advance_goal_raw(ts);
                }
                d->qsbr_goal = stamped;
            }

            if (d->qsbr_goal != 0 && !qsbr_goal_reached_fast(qsbr, d->qsbr_goal)) {
                if (!need_poll || QSBR_LT(need_poll_goal, d->qsbr_goal)) {
                    need_poll_goal = d->qsbr_goal;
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
    if (g_dead_tcs.len > 0) {
        size_t keep = 0;

        for (size_t i = 0; i < g_dead_tcs.len; i++) {
            DeadTcs d = g_dead_tcs.data[i];
            if (d.qsbr_goal != UINT64_MAX && qsbr_goal_reached_fast(qsbr, d.qsbr_goal)) {
                ThreadCodeState *tcs = d.tcs;
                void **cur_slots = (void **)(_Py_atomic_load_ptr_relaxed(&tcs->slots));
                if (cur_slots != NULL && cur_slots != tcs->inline_slots) {
                    (void)ptr_arr_vec_push(&to_free_arrays, cur_slots);
                }

                for (size_t ri = 0; ri < tcs->retired_arrays.len; ri++) {
                    (void)ptr_arr_vec_push(&to_free_arrays, tcs->retired_arrays.data[ri]);
                }
                ptr_arr_vec_free(&tcs->retired_arrays);

                if (g_tcs_freelist.len < 64 && tcs_vec_push(&g_tcs_freelist, tcs)) {
                    // recycled
                }
                else {
                    free(tcs);
                }
            }
            else {
                g_dead_tcs.data[keep++] = d;
            }
        }

        g_dead_tcs.len = keep;
    }
    PyMutex_Unlock(&g_tcs_mutex);

    for (size_t i = 0; i < to_free_arrays.len; i++) {
        free(to_free_arrays.data[i]);
    }
}


ThreadCodeState *
tcs_get_or_init_slow(PyThreadState *tstate)
{
    int32_t tlbc_idx = (tstate != NULL) ? ((_PyThreadStateImpl *)tstate)->tlbc_index : -1;

    ThreadCodeState *tcs = tls_tcs;
    if (tcs != NULL) {
        PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
        if (_Py_atomic_load_ptr_relaxed(&tcs->tstate) != tstate) {
            _Py_atomic_store_ptr_release(&tcs->tstate, tstate);
        }

        if (tlbc_idx >= 0 && (size_t)tlbc_idx < TCS_FAST_SLOTS) {
            if (tcs->fast_slot != tlbc_idx) {
                if (
                    tcs->fast_slot >= 0 &&
                    (size_t)(tcs->fast_slot) < TCS_FAST_SLOTS &&
                    _Py_atomic_load_ptr_relaxed(&g_tcs_fast[tcs->fast_slot]) == tcs
                ) {
                    _Py_atomic_store_ptr_release(&g_tcs_fast[tcs->fast_slot], NULL);
                }

                ThreadCodeState *prev_owner = (ThreadCodeState *)(_Py_atomic_load_ptr_relaxed(&g_tcs_fast[tlbc_idx]));
                if (prev_owner != NULL && prev_owner != tcs) {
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
    if (g_tcs_freelist.len > 0) {
        tcs = tcs_vec_pop(&g_tcs_freelist);
    }
    else {
        tcs = tcs_alloc();
    }

    _Py_atomic_store_ptr_relaxed(&tcs->tstate, tstate);
    _Py_atomic_store_ptr_relaxed(&tcs->slots, tcs->inline_slots);
    _Py_atomic_store_uint64_relaxed(&tcs->depth, 0);
    _Py_atomic_store_uint64_relaxed(&tcs->cap, TCS_INLINE_CAP);
    _Py_atomic_store_uint64_relaxed(&tcs->fl_state, 0);
    tcs->thread_id = g_next_tcs_tid++;
    tcs->fast_slot = -1;
    tcs->unlinked = 0;
    tcs->retired_arrays = (PtrArrVec){0};

    tcs->prev = NULL;
    tcs->next = g_tcs_head;
    if (g_tcs_head != NULL) {
        g_tcs_head->prev = tcs;
    }
    g_tcs_head = tcs;
    g_live_tcs_count++;

    if (tlbc_idx >= 0 && (size_t)tlbc_idx < TCS_FAST_SLOTS) {
        ThreadCodeState *prev_owner = (ThreadCodeState *)(_Py_atomic_load_ptr_relaxed(&g_tcs_fast[tlbc_idx]));
        if (prev_owner != NULL) {
            prev_owner->fast_slot = -1;
        }

        tcs->fast_slot = tlbc_idx;
        _Py_atomic_store_ptr_release(&g_tcs_fast[tlbc_idx], tcs);
    }
    PyMutex_Unlock(&g_tcs_mutex);

    tls_tcs = tcs;
    pthread_once(&g_tcs_key_once, tcs_key_init);
    (void)pthread_setspecific(g_tcs_key, tcs);
    return tcs;
}


void **
tcs_grow_slots(ThreadCodeState *tcs)
{
    uint64_t old_cap = _Py_atomic_load_uint64_relaxed(&tcs->cap);
    uint64_t cur_depth = _Py_atomic_load_uint64_relaxed(&tcs->depth);
    void **old_slots = (void **)(_Py_atomic_load_ptr_relaxed(&tcs->slots));

    uint64_t new_cap = old_cap < TCS_INLINE_CAP ? TCS_INLINE_CAP : old_cap * 2;
    void **new_slots = (void **)malloc((size_t)new_cap * sizeof(void *));
    if (new_slots == NULL) {
        abort();
    }

    for (uint64_t i = 0; i < cur_depth; i++) {
        void *v = _Py_atomic_load_ptr_relaxed(&old_slots[i]);
        _Py_atomic_store_ptr_relaxed(&new_slots[i], v);
    }

    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    if (old_slots != tcs->inline_slots) {
        (void)ptr_arr_vec_push(&tcs->retired_arrays, old_slots);
    }

    _Py_atomic_store_ptr_release(&tcs->slots, new_slots);
    _Py_atomic_store_uint64_release(&tcs->cap, new_cap);
    PyMutex_Unlock(&g_tcs_mutex);

    return new_slots;
}


// === Retirement queue & Design A two-phase sweeper (leaf mutex: g_reclaim_mutex) ===


typedef struct {
    uint64_t thread_id;
    uint64_t saved_epoch;
} FlWaiter;

VEC_DEFINE(FlWaiterVec, FlWaiter, fl_waiter_vec)

typedef struct {
    RetiredCompile item;
    uint64_t qsbr_goal;
    bool qsbr_passed;
    bool has_fl_waiters;
    FlWaiterVec fl_waiters;
} RetiredEntry;

VEC_DEFINE(RetiredEntryVec, RetiredEntry, retired_entry_vec)

typedef struct {
    uint64_t thread_id;
    uint64_t epoch;
} FlSnap;

VEC_DEFINE(FlSnapVec, FlSnap, fl_snap_vec)
VEC_DEFINE(RetiredCompileVec, RetiredCompile, retired_compile_vec)
VEC_DEFINE(CodePtrVec, PyCodeObject *, code_ptr_vec)


static PyMutex g_reclaim_mutex;
static RetiredEntryVec g_retired_queue;  // never freed at exit
static _Atomic size_t g_retired_count = 0;
static _Atomic size_t g_retired_code_bytes = 0;
static _Atomic size_t g_retired_deopt_bytes = 0;
static _Atomic uint64_t g_total_retired = 0;
static _Atomic uint64_t g_total_reaped = 0;
static _Atomic uint64_t g_total_reaped_code_bytes = 0;
static _Atomic uint64_t g_total_reaped_deopt_bytes = 0;
static _Atomic uint64_t g_reclaim_sweeps = 0;


void
reclaim_enqueue(RetiredCompile item)
{
    if (item.code_mem == NULL && item.metadata == NULL && item.unboxed_target == NULL) {
        return;
    }

    PyThreadState *ts = PyThreadState_GetUnchecked();
    uint64_t goal = qsbr_advance_goal_raw(ts);

    RetiredEntry ent = {0};
    ent.item = item;
    ent.qsbr_goal = goal;
    ent.qsbr_passed = (goal == 0);
    ent.has_fl_waiters = false;

    size_t cbytes = item.code_bytes;
    size_t dbytes = item.deopt_bytes;

    PyMutex_LockFlags(&g_reclaim_mutex, _Py_LOCK_DONT_DETACH);
    // Best-effort under OOM: leaking the retired bundle is safe since running threads may still execute it.
    if (retired_entry_vec_push(&g_retired_queue, ent)) {
        atomic_store_explicit(&g_retired_count, g_retired_queue.len, memory_order_relaxed);
        atomic_fetch_add_explicit(&g_retired_code_bytes, cbytes, memory_order_relaxed);
        atomic_fetch_add_explicit(&g_retired_deopt_bytes, dbytes, memory_order_relaxed);
        atomic_fetch_add_explicit(&g_total_retired, 1, memory_order_relaxed);
    }
    PyMutex_Unlock(&g_reclaim_mutex);
}


bool
reclaim_has_pending(void)
{
    return atomic_load_explicit(&g_retired_count, memory_order_relaxed) > 0;
}


static bool
pc_in_range(const UptrVec *active_pcs, uintptr_t start, uintptr_t end)
{
    if (start >= end) {
        return false;
    }

    for (size_t i = 0; i < active_pcs->len; i++) {
        uintptr_t pc = active_pcs->data[i];
        if (pc >= start && pc < end) {
            return true;
        }
    }

    return false;
}


static const FlSnap *
find_fl_snap(const FlSnapVec *fl_snaps, uint64_t tid)
{
    for (size_t i = 0; i < fl_snaps->len; i++) {
        if (fl_snaps->data[i].thread_id == tid) {
            return &fl_snaps->data[i];
        }
    }

    return NULL;
}


size_t
reclaim_sweep(bool force_poll)
{
    PyThreadState *ts = PyThreadState_GetUnchecked();
    if (ts == NULL) {
        return 0;
    }

    struct _qsbr_thread_state *qsbr = current_qsbr(ts);

    // Step 0: Recycle dead ThreadCodeState records whose QSBR grace period has elapsed.
    tcs_reap_dead(ts);

    // Fast bail if nothing is retired.
    if (atomic_load_explicit(&g_retired_count, memory_order_relaxed) == 0) {
        return 0;
    }

    atomic_fetch_add_explicit(&g_reclaim_sweeps, 1, memory_order_relaxed);

    // Step 1: Find max unpassed QSBR goal and poll QSBR BEFORE snapshotting thread stacks!
    // Ordering poll BEFORE snapshot establishes the exact happens-before barrier:
    //   unlink CodeState -> qsbr_advance_goal(G) -> qsbr_goal_reached(G) -> snapshot TLS stacks/fl_depth.
    uint64_t max_goal = 0;
    bool any_unpassed = false;

    PyMutex_LockFlags(&g_reclaim_mutex, _Py_LOCK_DONT_DETACH);
    for (size_t i = 0; i < g_retired_queue.len; i++) {
        const RetiredEntry *e = &g_retired_queue.data[i];
        if (!e->qsbr_passed) {
            if (!any_unpassed || QSBR_LT(max_goal, e->qsbr_goal)) {
                max_goal = e->qsbr_goal;
            }
            any_unpassed = true;
        }
    }
    PyMutex_Unlock(&g_reclaim_mutex);

    if (any_unpassed && !qsbr_goal_reached_fast(qsbr, max_goal)) {
        if (force_poll || atomic_load_explicit(&g_retired_count, memory_order_relaxed) >= 4) {
            (void)qsbr_goal_reached_poll(qsbr, max_goal);
        }
    }

    // Capture rd_seq STRICTLY BEFORE Step 2's active-stack snapshot so Step 3 never treats a QSBR
    // grace period that completed AFTER Step 2 as having passed before the snapshot.
    const bool have_qsbr = (qsbr != NULL && qsbr->shared != NULL);
    const uint64_t snap_rd_seq = have_qsbr ? _Py_atomic_load_uint64_acquire(&qsbr->shared->rd_seq) : 0;

    // Step 2: Snapshot all active framed PCs and any threads currently inside frameless execution (zero STW).
    AUTO_VEC(UptrVec, uptr_vec) active_pcs = {0};
    AUTO_VEC(FlSnapVec, fl_snap_vec) fl_snaps = {0};
    bool snapshot_ok = true;

    PyMutex_LockFlags(&g_tcs_mutex, _Py_LOCK_DONT_DETACH);
    for (ThreadCodeState *tcs = g_tcs_head; tcs != NULL; tcs = tcs->next) {
        uint64_t d = _Py_atomic_load_uint64_acquire(&tcs->depth);
        if (d > 0) {
            void **slots = (void **)(_Py_atomic_load_ptr_acquire(&tcs->slots));
            uint64_t cap = _Py_atomic_load_uint64_acquire(&tcs->cap);
            uint64_t n = d < cap ? d : cap;

            for (uint64_t i = 0; i < n; i++) {
                uintptr_t pc = (uintptr_t)(_Py_atomic_load_ptr_relaxed(&slots[i]));
                if (pc != 0 && !uptr_vec_push(&active_pcs, pc)) {
                    snapshot_ok = false;
                }
            }
        }

        uint64_t fls = _Py_atomic_load_uint64_acquire(&tcs->fl_state);
        if ((fls & TCS_FL_DEPTH_MASK) > 0) {
            if (!fl_snap_vec_push(&fl_snaps, (FlSnap){tcs->thread_id, fls >> TCS_FL_DEPTH_BITS})) {
                snapshot_ok = false;
            }
        }
    }
    PyMutex_Unlock(&g_tcs_mutex);

    if (!snapshot_ok) {
        // Under OOM we cannot guarantee a complete active-code snapshot, so skip reaping on this pass.
        return 0;
    }

    // Step 3: Partition g_retired_queue into `ready` vs `still_pending` under g_reclaim_mutex.
    AUTO_VEC(RetiredCompileVec, retired_compile_vec) ready = {0};
    size_t reaped_cbytes = 0;
    size_t reaped_dbytes = 0;

    PyMutex_LockFlags(&g_reclaim_mutex, _Py_LOCK_DONT_DETACH);
    if (g_retired_queue.len > 0) {
        size_t keep = 0;

        for (size_t i = 0; i < g_retired_queue.len; i++) {
            RetiredEntry *e = &g_retired_queue.data[i];

            // Phase 1: QSBR grace period must have completed STRICTLY BEFORE Step 2 snapshot.
            if (!e->qsbr_passed) {
                if (have_qsbr && !QSBR_LEQ(e->qsbr_goal, snap_rd_seq)) {
                    if (keep != i) {
                        g_retired_queue.data[keep] = *e;
                    }
                    keep++;
                    continue;
                }

                e->qsbr_passed = true;
            }

            // Phase 2a: Check framed active-code stacks.
            if (e->item.code_mem != NULL && pc_in_range(&active_pcs, e->item.addr_start, e->item.addr_end)) {
                if (keep != i) {
                    g_retired_queue.data[keep] = *e;
                }
                keep++;
                continue;
            }

            // Phase 2b: Check frameless active-epoch waiters (if this compile ever published a frameless/unboxed entry).
            if (e->item.has_frameless && fl_snaps.len > 0) {
                if (!e->has_fl_waiters) {
                    if (fl_waiter_vec_reserve(&e->fl_waiters, fl_snaps.len)) {
                        for (size_t si = 0; si < fl_snaps.len; si++) {
                            (void)fl_waiter_vec_push(
                                &e->fl_waiters,
                                (FlWaiter){fl_snaps.data[si].thread_id, fl_snaps.data[si].epoch}
                            );
                        }
                        e->has_fl_waiters = true;
                    }

                    if (keep != i) {
                        g_retired_queue.data[keep] = *e;
                    }
                    keep++;
                    continue;
                }

                size_t wkeep = 0;
                for (size_t wi = 0; wi < e->fl_waiters.len; wi++) {
                    FlWaiter w = e->fl_waiters.data[wi];
                    const FlSnap *cur = find_fl_snap(&fl_snaps, w.thread_id);
                    // Thread cleared if it exited, or currently has fl_depth == 0 (not in fl_snaps),
                    // or dropped through fl_depth == 0 at least once (epoch changed).
                    if (cur != NULL && cur->epoch == w.saved_epoch) {
                        e->fl_waiters.data[wkeep++] = w;
                    }
                }
                e->fl_waiters.len = wkeep;

                if (e->fl_waiters.len > 0) {
                    if (keep != i) {
                        g_retired_queue.data[keep] = *e;
                    }
                    keep++;
                    continue;
                }
            }

            // All phases passed: safe to destroy outside all locks!
            if (!retired_compile_vec_push(&ready, e->item)) {
                if (keep != i) {
                    g_retired_queue.data[keep] = *e;
                }
                keep++;
                continue;
            }

            reaped_cbytes += e->item.code_bytes;
            reaped_dbytes += e->item.deopt_bytes;
            fl_waiter_vec_free(&e->fl_waiters);
        }

        g_retired_queue.len = keep;
        atomic_store_explicit(&g_retired_count, keep, memory_order_relaxed);
        atomic_fetch_sub_explicit(&g_retired_code_bytes, reaped_cbytes, memory_order_relaxed);
        atomic_fetch_sub_explicit(&g_retired_deopt_bytes, reaped_dbytes, memory_order_relaxed);
    }
    PyMutex_Unlock(&g_reclaim_mutex);

    if (ready.len == 0) {
        return 0;
    }

    // Step 4: Destroy metadata, CodeMemory, and UnboxedTarget OUTSIDE all locks.
    for (size_t i = 0; i < ready.len; i++) {
        RetiredCompile *rc = &ready.data[i];
        Py_XDECREF(rc->metadata);
        Py_XDECREF(rc->code_mem);
        if (rc->unboxed_target != NULL) {
            PyMem_RawFree(rc->unboxed_target);
        }
    }

    atomic_fetch_add_explicit(&g_total_reaped, ready.len, memory_order_relaxed);
    atomic_fetch_add_explicit(&g_total_reaped_code_bytes, reaped_cbytes, memory_order_relaxed);
    atomic_fetch_add_explicit(&g_total_reaped_deopt_bytes, reaped_dbytes, memory_order_relaxed);
    return ready.len;
}


// === Stage 3: Live active-code registry & opt-in bounded code-cache eviction ===
// Default max_code_bytes == 0 (disabled / unlimited; zero overhead when off).


static PyMutex g_live_list_mutex;
static CodeState *g_live_head = NULL;
static CodeState *g_clock_hand = NULL;
static _Atomic size_t g_live_count = 0;
static _Atomic size_t g_active_code_bytes = 0;
static _Atomic size_t g_active_deopt_bytes = 0;

_Atomic int g_compile_paused = 0;
static _Atomic uint64_t g_max_code_bytes = 0;
static _Atomic uint64_t g_high_watermark_bytes = 0;
static _Atomic uint64_t g_low_watermark_bytes = 0;
static _Atomic uint64_t g_evict_idle_ns = UINT64_C(30000000000);  // 30s default when budget enabled
static _Atomic uint64_t g_total_evictions = 0;
static _Atomic uint64_t g_eviction_sweeps = 0;


static void
budget_update_pause_flag(void)
{
    uint64_t max_b = atomic_load_explicit(&g_max_code_bytes, memory_order_relaxed);
    if (max_b == 0) {
        atomic_store_explicit(&g_compile_paused, 0, memory_order_relaxed);
        return;
    }

    size_t active =
        atomic_load_explicit(&g_active_code_bytes, memory_order_relaxed) +
        atomic_load_explicit(&g_active_deopt_bytes, memory_order_relaxed);

    if (active >= max_b) {
        atomic_store_explicit(&g_compile_paused, 1, memory_order_relaxed);
    }
    else {
        uint64_t low_b = atomic_load_explicit(&g_low_watermark_bytes, memory_order_relaxed);
        if (active <= low_b || active < max_b) {
            if (atomic_load_explicit(&g_compile_paused, memory_order_relaxed) != 0 && active <= low_b) {
                atomic_store_explicit(&g_compile_paused, 0, memory_order_relaxed);
            }
        }
    }
}


void
live_list_update(CodeState *cs, size_t new_code_bytes, size_t new_deopt_bytes)
{
    PY_MUTEX_NO_DETACH_GUARD(&g_live_list_mutex);

    size_t old_c = cs->active_code_bytes;
    size_t old_d = cs->active_deopt_bytes;
    cs->active_code_bytes = new_code_bytes;
    cs->active_deopt_bytes = new_deopt_bytes;

    if (new_code_bytes >= old_c) {
        atomic_fetch_add_explicit(&g_active_code_bytes, new_code_bytes - old_c, memory_order_relaxed);
    }
    else {
        atomic_fetch_sub_explicit(&g_active_code_bytes, old_c - new_code_bytes, memory_order_relaxed);
    }

    if (new_deopt_bytes >= old_d) {
        atomic_fetch_add_explicit(&g_active_deopt_bytes, new_deopt_bytes - old_d, memory_order_relaxed);
    }
    else {
        atomic_fetch_sub_explicit(&g_active_deopt_bytes, old_d - new_deopt_bytes, memory_order_relaxed);
    }

    if (!cs->live_linked) {
        cs->live_prev = NULL;
        cs->live_next = g_live_head;
        if (g_live_head != NULL) {
            g_live_head->live_prev = cs;
        }
        g_live_head = cs;
        cs->live_linked = 1;
        atomic_fetch_add_explicit(&g_live_count, 1, memory_order_relaxed);
    }

    budget_update_pause_flag();
}


void
live_list_unlink(CodeState *cs)
{
    PY_MUTEX_NO_DETACH_GUARD(&g_live_list_mutex);

    size_t old_c = cs->active_code_bytes;
    size_t old_d = cs->active_deopt_bytes;
    cs->active_code_bytes = 0;
    cs->active_deopt_bytes = 0;

    if (old_c > 0) {
        atomic_fetch_sub_explicit(&g_active_code_bytes, old_c, memory_order_relaxed);
    }

    if (old_d > 0) {
        atomic_fetch_sub_explicit(&g_active_deopt_bytes, old_d, memory_order_relaxed);
    }

    if (cs->live_linked) {
        if (g_clock_hand == cs) {
            g_clock_hand = cs->live_next;
        }

        if (cs->live_prev != NULL) {
            cs->live_prev->live_next = cs->live_next;
        }
        else if (g_live_head == cs) {
            g_live_head = cs->live_next;
        }

        if (cs->live_next != NULL) {
            cs->live_next->live_prev = cs->live_prev;
        }

        cs->live_prev = NULL;
        cs->live_next = NULL;
        cs->live_linked = 0;
        atomic_fetch_sub_explicit(&g_live_count, 1, memory_order_relaxed);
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
) {
    if (max_code_bytes == 0) {
        atomic_store_explicit(&g_max_code_bytes, 0, memory_order_release);
        atomic_store_explicit(&g_high_watermark_bytes, 0, memory_order_release);
        atomic_store_explicit(&g_low_watermark_bytes, 0, memory_order_release);
        atomic_store_explicit(&g_evict_idle_ns, UINT64_C(30000000000), memory_order_release);
        atomic_store_explicit(&g_compile_paused, 0, memory_order_release);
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

    atomic_store_explicit(&g_max_code_bytes, max_code_bytes, memory_order_release);
    atomic_store_explicit(&g_high_watermark_bytes, high_watermark_bytes, memory_order_release);
    atomic_store_explicit(&g_low_watermark_bytes, low_watermark_bytes, memory_order_release);
    atomic_store_explicit(
        &g_evict_idle_ns,
        evict_idle_ns > 0 ? evict_idle_ns : UINT64_C(30000000000),
        memory_order_release
    );

    budget_update_pause_flag();
}


bool
budget_sweep_needed(void)
{
    uint64_t max_b = atomic_load_explicit(&g_max_code_bytes, memory_order_relaxed);
    if (max_b == 0) {
        return false;
    }

    size_t active =
        atomic_load_explicit(&g_active_code_bytes, memory_order_relaxed) +
        atomic_load_explicit(&g_active_deopt_bytes, memory_order_relaxed);
    return active >= atomic_load_explicit(&g_high_watermark_bytes, memory_order_relaxed);
}


static PyObject *
sweep_code_cache_impl(RtState *state, bool force)
{
    PyObject *evicted_list = PyList_New(0);
    if (evicted_list == NULL) {
        return NULL;
    }

    uint64_t max_b = atomic_load_explicit(&g_max_code_bytes, memory_order_acquire);
    if (max_b == 0) {
        atomic_store_explicit(&g_compile_paused, 0, memory_order_relaxed);
        return evicted_list;
    }

    // 1. Reclaim any already-retired code first before evicting active code.
    (void)reclaim_sweep(true);

    uint64_t high_b = atomic_load_explicit(&g_high_watermark_bytes, memory_order_acquire);
    uint64_t low_b = atomic_load_explicit(&g_low_watermark_bytes, memory_order_acquire);
    uint64_t idle_ns = atomic_load_explicit(&g_evict_idle_ns, memory_order_acquire);
    size_t active =
        atomic_load_explicit(&g_active_code_bytes, memory_order_relaxed) +
        atomic_load_explicit(&g_active_deopt_bytes, memory_order_relaxed);

    if (active < high_b && !force) {
        if (active <= low_b) {
            atomic_store_explicit(&g_compile_paused, 0, memory_order_relaxed);
        }

        return evicted_list;
    }

    atomic_fetch_add_explicit(&g_eviction_sweeps, 1, memory_order_relaxed);
    uint64_t now = reclaim_now_ns();

    // 2. Gather candidate PyCodeObjects safely under g_live_list_mutex using _Py_TryIncref so we never resurrect
    //    a dying code object racing with free_code_state(). When hard-capped (active >= max_b) or forced, scan the
    //    full live list so a tight budget clears stale entries from earlier sessions promptly instead of starving
    //    across many 1-second sweep intervals.
    AUTO_VEC(CodePtrVec, code_ptr_vec) candidates = {0};
    PyCodeObject *oom_drop = NULL;

    {
        PY_MUTEX_NO_DETACH_GUARD(&g_live_list_mutex);

        size_t total_live = atomic_load_explicit(&g_live_count, memory_order_relaxed);
        size_t budget_scan = (force || active >= max_b) ? total_live : (total_live < 512 ? total_live : 512);
        CodeState *cur = (g_clock_hand != NULL) ? g_clock_hand : g_live_head;

        for (size_t scanned = 0; scanned < budget_scan && cur != NULL; scanned++) {
            PyCodeObject *co = cur->code;
            if (co != NULL && _Py_TryIncref((PyObject *)co)) {
                if (!code_ptr_vec_push(&candidates, co)) {
                    // Defer Py_DECREF until after releasing non-detaching g_live_list_mutex so
                    // free_code_state() -> live_list_unlink() cannot self-deadlock.
                    oom_drop = co;
                    break;
                }
            }

            cur = cur->live_next;
            if (cur == NULL) {
                cur = g_live_head;
            }
        }

        g_clock_hand = cur;
    }
    Py_XDECREF(oom_drop);

    // 3. Process candidates in three passes:
    //    - Pass 0: dead or superseded-engine entries (`status != CODE_READY` or `generation < state->reuse_from`).
    //      Retired unconditionally so stale code from prior engines never pins budget bytes.
    //    - Pass 1: clock-hand transient Tier-1 code (`CODE_POOL_TRANSIENT`, skipping active tier-ups). Uses the same
    //      second-chance probe as Tier-2 so hot functions warming up are not livelock-evicted ahead of cold Tier-2.
    //    - Pass 2: clock-hand Tier-2 optimized code (`CODE_POOL_OPTIMIZED`).
    AUTO_VEC(RetiredCompileVec, retired_compile_vec) to_retire = {0};

    for (int pass = 0; pass < 3; pass++) {
        for (size_t ci = 0; ci < candidates.len; ci++) {
            PyCodeObject *co = candidates.data[ci];
            if (pass > 0) {
                active =
                    atomic_load_explicit(&g_active_code_bytes, memory_order_relaxed) +
                    atomic_load_explicit(&g_active_deopt_bytes, memory_order_relaxed);
                if (active <= low_b) {
                    break;
                }
            }

            RetiredCompile retired = {0};
            bool did_evict = false;

            {
                RUNTIME_LOCK_GUARD();

                CodeState *cs = find_code_state(state, co);
                if (cs == NULL || cs->code_mem == NULL) {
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

                    if (pstate == 2) {
                        // Function was called since arming: it is hot; give it a second chance.
                        _Py_atomic_store_uint8_release(&cs->cold_probe_state, 0);
                        cs_refresh_fast(cs);
                        continue;
                    }

                    if (pstate == 1) {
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
                    CodeMemory *cm = (CodeMemory *)(cs->code_mem);
                    retired.code_mem = cs->code_mem;
                    retired.metadata = cs->metadata;
                    retired.unboxed_target = cs->owned_unboxed_target;
                    retired.addr_start = (uintptr_t)(cm->addr);
                    retired.addr_end = retired.addr_start + cm->size;
                    retired.code_bytes = cm->map_size;
                    retired.deopt_bytes = cs->active_deopt_bytes;
                    retired.has_frameless = (cs->had_frameless != 0);
                    retired.has_unboxed = (cs->had_unboxed != 0);

                    cs->code_mem = NULL;
                    cs->metadata = NULL;
                    cs->owned_unboxed_target = NULL;
                    cs->retired_count++;
                    cs->had_frameless = 0;
                    cs->had_unboxed = 0;
                    _Py_atomic_store_uint8_release(&cs->cold_probe_state, 0);
                    _Py_atomic_store_ptr_release(&cs->saved_entry, NULL);
                    cs->saved_direct = NULL;
                    cs->saved_frameless = NULL;
                    cs->saved_unboxed_target = NULL;
                    _Py_atomic_store_ptr_release(&cs->active_dep_valid, NULL);
                    _Py_atomic_store_ptr_release(&cs->direct, NULL);
                    _Py_atomic_store_ptr_release(&cs->frameless, NULL);
                    _Py_atomic_store_ptr_release(&cs->unboxed_target, NULL);
                    _Py_atomic_store_ptr_release(&cs->entry, NULL);

                    if (status == CODE_READY) {
                        _Py_atomic_store_uint64_relaxed(&cs->counter, 0);
                        _Py_atomic_store_uint64_relaxed(&cs->tier_up_at, 0);
                        _Py_atomic_store_int_release(&cs->tier_up_queued, TIER_UP_IDLE);
                        cs_set_status(cs, CODE_COUNTING);
                    }

                    cs_refresh_fast(cs);
                    live_list_unlink(cs);
                    atomic_fetch_add_explicit(&g_total_evictions, 1, memory_order_relaxed);
                }
            }

            if (did_evict) {
                if (!retired_compile_vec_push(&to_retire, retired)) {
                    // Best-effort under OOM: enqueue immediately outside rt_lock.
                    reclaim_enqueue(retired);
                }

                if (PyList_Append(evicted_list, (PyObject *)co) < 0) {
                    PyErr_Clear();
                }
            }
        }
    }

    for (size_t i = 0; i < candidates.len; i++) {
        Py_DECREF(candidates.data[i]);
    }

    for (size_t i = 0; i < to_retire.len; i++) {
        reclaim_enqueue(to_retire.data[i]);
    }

    if (to_retire.len > 0) {
        (void)reclaim_sweep(true);
    }

    // 4. Hard-cap pause check (YJIT style): if still >= max_code_bytes after eviction, pause new compiles.
    active =
        atomic_load_explicit(&g_active_code_bytes, memory_order_relaxed) +
        atomic_load_explicit(&g_active_deopt_bytes, memory_order_relaxed);

    if (active >= max_b) {
        atomic_store_explicit(&g_compile_paused, 1, memory_order_release);
    }
    else if (active <= low_b || active < high_b) {
        atomic_store_explicit(&g_compile_paused, 0, memory_order_release);
    }

    return evicted_list;
}


// === Fork hook & module initialization ===


static void
atfork_child(void)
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
        g_tcs_fast[i] = NULL;
    }

    if (mine != NULL) {
        mine->prev = NULL;
        mine->next = NULL;
        g_tcs_head = mine;
        g_live_tcs_count = 1;

        if (mine->fast_slot >= 0 && (size_t)(mine->fast_slot) < TCS_FAST_SLOTS) {
            g_tcs_fast[mine->fast_slot] = mine;
        }
    }
    else {
        g_tcs_head = NULL;
        g_live_tcs_count = 0;
    }
}


static _Atomic bool g_reclaim_inited = false;


void
reclaim_init(void)
{
    bool expected = false;
    if (atomic_compare_exchange_strong(&g_reclaim_inited, &expected, true)) {
        (void)pthread_atfork(NULL, NULL, atfork_child);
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

    for (ThreadCodeState *tcs = g_tcs_head; tcs != NULL; tcs = tcs->next) {
        active_frames += (size_t)(_Py_atomic_load_uint64_acquire(&tcs->depth));
        active_frameless += (size_t)(_Py_atomic_load_uint64_acquire(&tcs->fl_state) & TCS_FL_DEPTH_MASK);
    }
    PyMutex_Unlock(&g_tcs_mutex);

    return Py_BuildValue(
        "{s:n,s:n,s:n,s:K,s:K,s:K,s:K,s:K,s:n,s:n,s:n,s:K,s:K,s:O}",
        "retired_pending", (Py_ssize_t)(atomic_load_explicit(&g_retired_count, memory_order_relaxed)),
        "retired_code_bytes", (Py_ssize_t)(atomic_load_explicit(&g_retired_code_bytes, memory_order_relaxed)),
        "retired_deopt_bytes", (Py_ssize_t)(atomic_load_explicit(&g_retired_deopt_bytes, memory_order_relaxed)),
        "total_retired", (unsigned long long)(atomic_load_explicit(&g_total_retired, memory_order_relaxed)),
        "total_reaped", (unsigned long long)(atomic_load_explicit(&g_total_reaped, memory_order_relaxed)),
        "total_reaped_code_bytes",
        (unsigned long long)(atomic_load_explicit(&g_total_reaped_code_bytes, memory_order_relaxed)),
        "total_reaped_deopt_bytes",
        (unsigned long long)(atomic_load_explicit(&g_total_reaped_deopt_bytes, memory_order_relaxed)),
        "sweeps", (unsigned long long)(atomic_load_explicit(&g_reclaim_sweeps, memory_order_relaxed)),
        "tracked_threads", (Py_ssize_t)live_threads,
        "active_frames", (Py_ssize_t)active_frames,
        "active_frameless", (Py_ssize_t)active_frameless,
        "sync_core_barriers", (unsigned long long)sync_core_count,
        "poisoned_frees", (unsigned long long)poisoned_count,
        "poison_enabled", poison_enabled ? Py_True : Py_False
    );
}


PyObject *
budget_build_stats_dict(void)
{
    return Py_BuildValue(
        "{s:K,s:K,s:K,s:K,s:n,s:n,s:n,s:K,s:K,s:O}",
        "max_code_bytes", (unsigned long long)(atomic_load_explicit(&g_max_code_bytes, memory_order_relaxed)),
        "high_watermark_bytes",
        (unsigned long long)(atomic_load_explicit(&g_high_watermark_bytes, memory_order_relaxed)),
        "low_watermark_bytes",
        (unsigned long long)(atomic_load_explicit(&g_low_watermark_bytes, memory_order_relaxed)),
        "evict_idle_ns", (unsigned long long)(atomic_load_explicit(&g_evict_idle_ns, memory_order_relaxed)),
        "live_codes", (Py_ssize_t)(atomic_load_explicit(&g_live_count, memory_order_relaxed)),
        "active_code_bytes", (Py_ssize_t)(atomic_load_explicit(&g_active_code_bytes, memory_order_relaxed)),
        "active_deopt_bytes", (Py_ssize_t)(atomic_load_explicit(&g_active_deopt_bytes, memory_order_relaxed)),
        "evictions", (unsigned long long)(atomic_load_explicit(&g_total_evictions, memory_order_relaxed)),
        "eviction_sweeps", (unsigned long long)(atomic_load_explicit(&g_eviction_sweeps, memory_order_relaxed)),
        "compile_paused", atomic_load_explicit(&g_compile_paused, memory_order_relaxed) ? Py_True : Py_False
    );
}


static PyObject *
py_reclaim_code_memory(PyObject *Py_UNUSED(module), PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        (char *)("force_poll"),
        (char *)("release_reserve"),
        NULL,
    };

    int force_poll = 1;
    int release_reserve = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|pp:reclaim_code_memory", kwlist, &force_poll, &release_reserve)) {
        return NULL;
    }

    size_t reaped = reclaim_sweep(force_poll != 0);
    size_t unmapped = code_arena_reclaim_empty_chunks(release_reserve != 0);
    return Py_BuildValue(
        "{s:n,s:n,s:n}",
        "reaped", (Py_ssize_t)reaped,
        "unmapped_chunks", (Py_ssize_t)unmapped,
        "pending", (Py_ssize_t)(atomic_load_explicit(&g_retired_count, memory_order_relaxed))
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
        (char *)("max_code_bytes"),
        (char *)("high_watermark_bytes"),
        (char *)("low_watermark_bytes"),
        (char *)("evict_idle_ns"),
        NULL,
    };

    unsigned long long max_b = 0;
    unsigned long long high_b = 0;
    unsigned long long low_b = 0;
    unsigned long long idle_ns = 0;
    if (!PyArg_ParseTupleAndKeywords(
        args,
        kwargs,
        "|KKKK:set_code_budget",
        kwlist,
        &max_b,
        &high_b,
        &low_b,
        &idle_ns
    )) {
        return NULL;
    }

    budget_configure(
        (uint64_t)max_b,
        (uint64_t)high_b,
        (uint64_t)low_b,
        (uint64_t)idle_ns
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
    if (state == NULL) {
        return NULL;
    }

    static char *kwlist[] = {
        (char *)("force"),
        NULL,
    };

    int force = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|p:sweep_code_cache", kwlist, &force)) {
        return NULL;
    }

    return sweep_code_cache_impl(state, force != 0);
}

RT_METHOD(
    sweep_code_cache,
    py_sweep_code_cache,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("Run one budget-aware clock eviction sweep; returns list of evicted code objects.")
);
