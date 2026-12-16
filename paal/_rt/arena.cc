// Zero-naughty-write mmap VA Arena Cage, biased chunk-aligned slab refcounting, QSBR reclamation, and `paal._rt.Arena`.

#include "arena.hh"

#include "rt.hh"
#include "structs.hh"

#include "internal/pycore_interp_structs.h"
#include "internal/pycore_object.h"
#include "internal/pycore_pystate.h"
#include "internal/pycore_qsbr.h"
#include "internal/pycore_runtime_structs.h"

#include <chrono>
#include <cstring>
#include <mutex>
#include <sys/mman.h>
#include <thread>
#include <vector>


uintptr_t g_paal_arena_cage_base = 0;
size_t g_paal_arena_cage_size = 0;


namespace {

static constexpr uint32_t kSlabSealed = 1u;
static constexpr uint32_t kPerThreadReadyCap = 512;     // 32 MiB warm slabs per active thread (0 RSS on exit/reclaim)
static constexpr uint32_t kMaxOpenSlabsPerArena = 32;   // 2 MiB max unsealed slabs per streaming Arena
static constexpr size_t kBitmapWords = PAAL_ARENA_MAX_SLABS / 64;

static std::once_flag g_cage_init_once;
static PyMutex g_cage_mutex = {0};

// Protected by `g_cage_mutex`:
static uint64_t g_slab_in_use[kBitmapWords] = {0};
static uint64_t g_slab_committed[kBitmapWords] = {0};
static uint32_t g_hint_word = 0;
static uint32_t g_slabs_in_use_count = 0;
static uint64_t g_total_slabs_claimed = 0;
static uint64_t g_total_slabs_reused = 0;
static uint64_t g_total_slabs_madvise = 0;

// Global quarantine FIFO for slabs retired by exiting threads or remote threads.
static PaalArenaSlab *g_global_quarantine_head = nullptr;
static PaalArenaSlab *g_global_quarantine_tail = nullptr;
static uint32_t g_global_quarantine_count = 0;

struct PaalArenaTls;
static PaalArenaTls *g_live_tls_head = nullptr;


static inline size_t
align_obj_size(Py_ssize_t basicsize)
{
    size_t sz = static_cast<size_t>(basicsize);
#ifdef _Py_ADDRESS_SANITIZER
    // Reserve at least one 16-byte poisoned right redzone after every arena object.
    return (sz + PAAL_ARENA_OBJ_ALIGN + PAAL_ARENA_OBJ_ALIGN - 1) & ~(PAAL_ARENA_OBJ_ALIGN - 1);
#else
    return (sz + PAAL_ARENA_OBJ_ALIGN - 1) & ~(PAAL_ARENA_OBJ_ALIGN - 1);
#endif
}


static inline void
asan_poison_slab_payload(PaalArenaSlab *slab)
{
#ifdef _Py_ADDRESS_SANITIZER
    __asan_poison_memory_region(
        reinterpret_cast<char *>(slab) + PAAL_ARENA_HEADER_SIZE,
        PAAL_ARENA_SLAB_SIZE - PAAL_ARENA_HEADER_SIZE
    );
#else
    (void)slab;
#endif
}


static inline PaalArenaSlab *
slab_from_ptr(void *p)
{
    return reinterpret_cast<PaalArenaSlab *>(reinterpret_cast<uintptr_t>(p) & PAAL_ARENA_SLAB_MASK);
}


static inline bool
is_single_threaded(PyThreadState *ts)
{
    if (ts == nullptr) {
        return false;
    }
    PyInterpreterState *interp = ts->interp;
    if (interp == nullptr) {
        return false;
    }
    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    bool st = (interp->threads.head == ts && ts->next == nullptr);
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
    return st;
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


static inline uint64_t
qsbr_advance_goal(PyThreadState *ts)
{
    if (is_single_threaded(ts)) {
        return 0;
    }
    return qsbr_advance_goal_raw(ts);
}


static inline void
release_slab_pages(PaalArenaSlab *slab)
{
    // Release physical backing pages back to the OS while keeping the slab's RW protection & VA reservation intact.
#if defined(__APPLE__) && defined(MADV_FREE)
    (void)madvise(slab, PAAL_ARENA_SLAB_SIZE, MADV_FREE);
#elif defined(MADV_DONTNEED)
    (void)madvise(slab, PAAL_ARENA_SLAB_SIZE, MADV_DONTNEED);
#else
    (void)slab;
#endif
}


// Must be called with `g_cage_mutex` held! Releases a QSBR-safe slab back to the global cage bitmap.
static void
return_slab_to_cage_locked(PaalArenaSlab *slab, uint32_t idx)
{
    size_t word = idx >> 6;
    uint64_t bit = uint64_t(1) << (idx & 63);
    g_slab_in_use[word] &= ~bit;
    if (g_slabs_in_use_count > 0) {
        --g_slabs_in_use_count;
    }
    if (word < g_hint_word) {
        g_hint_word = static_cast<uint32_t>(word);
    }
    ++g_total_slabs_madvise;
    (void)slab;
}


static void
return_slab_to_cage(PaalArenaSlab *slab)
{
    uint32_t idx = slab->slab_idx;
    asan_poison_slab_payload(slab);
    release_slab_pages(slab);
    PyMutex_Lock(&g_cage_mutex);
    return_slab_to_cage_locked(slab, idx);
    PyMutex_Unlock(&g_cage_mutex);
}


static void seal_slab_on_owner(PaalArenaSlab *slab, PaalArenaTls *tls);


struct PaalArenaTls {
    uintptr_t tid = 0;
    bool registered = false;
    bool destroyed = false;

    PaalArenaSlab *ready_head = nullptr;
    uint32_t ready_count = 0;

    PaalArenaSlab *quarantine_head = nullptr;
    PaalArenaSlab *quarantine_tail = nullptr;
    uint32_t quarantine_count = 0;

    // Protected by `g_cage_mutex`: slabs whose unclosed Arena died on another thread.
    PaalArenaSlab *foreign_closed = nullptr;

    // Doubly-linked in `g_live_tls_head` under `g_cage_mutex`.
    PaalArenaTls *tls_prev = nullptr;
    PaalArenaTls *tls_next = nullptr;

    PaalArenaTls() = default;
    PaalArenaTls(const PaalArenaTls &) = delete;
    PaalArenaTls &operator=(const PaalArenaTls &) = delete;
    PaalArenaTls(PaalArenaTls &&) = delete;
    PaalArenaTls &operator=(PaalArenaTls &&) = delete;

    void ensure_registered(uintptr_t cur_tid)
    {
        if (registered || destroyed) {
            return;
        }
        tid = cur_tid;
        PyMutex_Lock(&g_cage_mutex);
        tls_prev = nullptr;
        tls_next = g_live_tls_head;
        if (g_live_tls_head != nullptr) {
            g_live_tls_head->tls_prev = this;
        }
        g_live_tls_head = this;
        registered = true;
        PyMutex_Unlock(&g_cage_mutex);
    }

    ~PaalArenaTls()
    {
        destroyed = true;
        PaalArenaSlab *fc = nullptr;
        if (registered) {
            PyMutex_Lock(&g_cage_mutex);
            if (tls_prev != nullptr) {
                tls_prev->tls_next = tls_next;
            } else if (g_live_tls_head == this) {
                g_live_tls_head = tls_next;
            }
            if (tls_next != nullptr) {
                tls_next->tls_prev = tls_prev;
            }
            tls_prev = nullptr;
            tls_next = nullptr;
            fc = __atomic_load_n(&foreign_closed, __ATOMIC_ACQUIRE);
            __atomic_store_n(&foreign_closed, nullptr, __ATOMIC_RELEASE);
            registered = false;
            PyMutex_Unlock(&g_cage_mutex);
        }

        // Seal any foreign-closed slabs that belonged to this thread (now that no other thread can run on our tid).
        while (fc != nullptr) {
            PaalArenaSlab *nxt = fc->fc_next;
            fc->fc_next = nullptr;
            if ((fc->flags & kSlabSealed) == 0) {
                seal_slab_on_owner(fc, nullptr);
            }
            fc = nxt;
        }

        // Return all warm ready slabs to the global cage.
        while (ready_head != nullptr) {
            PaalArenaSlab *s = ready_head;
            ready_head = s->next;
            s->next = nullptr;
            return_slab_to_cage(s);
        }
        ready_count = 0;

        // Move any un-reclaimed quarantine slabs to the global quarantine FIFO (no Python/interp dereference needed!).
        if (quarantine_head != nullptr) {
            PyMutex_Lock(&g_cage_mutex);
            if (g_global_quarantine_tail != nullptr) {
                g_global_quarantine_tail->next = quarantine_head;
            } else {
                g_global_quarantine_head = quarantine_head;
            }
            g_global_quarantine_tail = quarantine_tail;
            __atomic_fetch_add(&g_global_quarantine_count, quarantine_count, __ATOMIC_RELAXED);
            PyMutex_Unlock(&g_cage_mutex);
            quarantine_head = nullptr;
            quarantine_tail = nullptr;
            quarantine_count = 0;
        }
    }
};

static thread_local PaalArenaTls g_arena_tls;


static void
push_global_quarantine(PaalArenaSlab *slab)
{
    slab->next = nullptr;
    PyMutex_Lock(&g_cage_mutex);
    if (g_global_quarantine_tail != nullptr) {
        g_global_quarantine_tail->next = slab;
    } else {
        g_global_quarantine_head = slab;
    }
    g_global_quarantine_tail = slab;
    __atomic_fetch_add(&g_global_quarantine_count, uint32_t(1), __ATOMIC_RELAXED);
    PyMutex_Unlock(&g_cage_mutex);
}


static void
push_tls_ready_or_release(PaalArenaSlab *slab, PaalArenaTls *tls)
{
    asan_poison_slab_payload(slab);
    if (tls != nullptr && !tls->destroyed && tls->ready_count < kPerThreadReadyCap) {
        slab->next = tls->ready_head;
        tls->ready_head = slab;
        ++tls->ready_count;
        return;
    }
    return_slab_to_cage(slab);
}


static void
retire_dead_slab(PaalArenaSlab *slab, PaalArenaTls *tls)
{
    slab->next = nullptr;
    PyThreadState *ts = PyThreadState_GetUnchecked();
    if (ts == nullptr) {
        // Thread is already detached from Python (e.g. thread exit). Mark goal = UINT64_MAX sentinel so the next
        // attached Python thread stamps a real QSBR goal before reusing it.
        slab->qsbr_goal = UINT64_MAX;
        push_global_quarantine(slab);
        return;
    }

    uint64_t goal = qsbr_advance_goal(ts);
    slab->qsbr_goal = goal;
    if (goal == 0) {
        push_tls_ready_or_release(slab, tls);
        return;
    }

    if (tls != nullptr && !tls->destroyed) {
        if (tls->quarantine_tail != nullptr) {
            tls->quarantine_tail->next = slab;
        } else {
            tls->quarantine_head = slab;
        }
        tls->quarantine_tail = slab;
        ++tls->quarantine_count;
        return;
    }

    push_global_quarantine(slab);
}


static void
drain_tls_quarantine(PaalArenaTls *tls, bool force_poll)
{
    if (tls == nullptr || tls->destroyed || tls->quarantine_head == nullptr) {
        return;
    }
    PyThreadState *ts = PyThreadState_GetUnchecked();
    struct _qsbr_thread_state *qsbr = current_qsbr(ts);
    bool polled = false;
    while (tls->quarantine_head != nullptr) {
        PaalArenaSlab *s = tls->quarantine_head;
        bool ok = qsbr_goal_reached_fast(qsbr, s->qsbr_goal);
        if (!ok && force_poll && !polled) {
            polled = true;
            ok = qsbr_goal_reached_poll(qsbr, s->qsbr_goal);
        }
        if (!ok) {
            break;
        }
        tls->quarantine_head = s->next;
        if (tls->quarantine_head == nullptr) {
            tls->quarantine_tail = nullptr;
        }
        --tls->quarantine_count;
        s->next = nullptr;
        s->qsbr_goal = 0;
        push_tls_ready_or_release(s, tls);
    }
}


static void
drain_foreign_closed(PaalArenaTls *tls)
{
    if (tls == nullptr || tls->destroyed || !tls->registered) {
        return;
    }
    // Fast unlocked check — foreign_closed is almost always nullptr.
    if (__atomic_load_n(&tls->foreign_closed, __ATOMIC_ACQUIRE) == nullptr) [[likely]] {
        return;
    }
    PyMutex_Lock(&g_cage_mutex);
    PaalArenaSlab *fc = __atomic_load_n(&tls->foreign_closed, __ATOMIC_ACQUIRE);
    __atomic_store_n(&tls->foreign_closed, nullptr, __ATOMIC_RELEASE);
    PyMutex_Unlock(&g_cage_mutex);
    while (fc != nullptr) {
        PaalArenaSlab *nxt = fc->fc_next;
        fc->fc_next = nullptr;
        if ((fc->flags & kSlabSealed) == 0) {
            seal_slab_on_owner(fc, tls);
        }
        fc = nxt;
    }
}


static bool
seal_slab_on_owner_collect(PaalArenaSlab *slab)
{
    if ((slab->flags & kSlabSealed) != 0) {
        return false;
    }
    int64_t rem = static_cast<int64_t>(slab->local_live) - 1;
    slab->local_live = 0;
    slab->flags |= kSlabSealed;
    __atomic_store_n(&slab->owner_tid, uintptr_t(0), __ATOMIC_RELEASE);

    if (rem == 0 && __atomic_load_n(&slab->shared_live, __ATOMIC_ACQUIRE) == 0) [[likely]] {
        return true;
    }

    int64_t prev = __atomic_fetch_add(&slab->shared_live, rem, __ATOMIC_ACQ_REL);
    return (prev + rem == 0);
}


static void
seal_slab_on_owner(PaalArenaSlab *slab, PaalArenaTls *tls)
{
    if (seal_slab_on_owner_collect(slab)) {
        retire_dead_slab(slab, tls);
    }
}


static PaalArenaSlab *
drain_global_quarantine_for_slab(bool want_slab, bool force_poll)
{
    PyThreadState *ts = PyThreadState_GetUnchecked();
    struct _qsbr_thread_state *qsbr = current_qsbr(ts);
    PaalArenaSlab *stolen = nullptr;
    PaalArenaSlab *to_release = nullptr;

    PyMutex_Lock(&g_cage_mutex);
    if (g_global_quarantine_head != nullptr) {
        // First pass: stamp every detached-thread UINT64_MAX sentinel with a single QSBR goal, and find the highest
        // goal not yet reached by rd_seq so a single force_poll covers the entire queue.
        uint64_t stamped_goal = 0;
        bool has_stamped = false;
        uint64_t need_poll_goal = 0;
        bool need_poll = false;
        for (PaalArenaSlab *s = g_global_quarantine_head; s != nullptr; s = s->next) {
            if (s->qsbr_goal == UINT64_MAX) {
                if (!has_stamped) {
                    // Use raw QSBR advance here so we never nest interpreters.mutex under g_cage_mutex.
                    stamped_goal = qsbr_advance_goal_raw(ts);
                    has_stamped = true;
                }
                s->qsbr_goal = stamped_goal;
            }
            if (!qsbr_goal_reached_fast(qsbr, s->qsbr_goal)) {
                if (!need_poll || QSBR_LT(need_poll_goal, s->qsbr_goal)) {
                    need_poll_goal = s->qsbr_goal;
                    need_poll = true;
                }
            }
        }

        if (need_poll && force_poll) {
            // Drop cage lock around QSBR scan to avoid lock-order inversion with shared->mutex.
            PyMutex_Unlock(&g_cage_mutex);
            (void)qsbr_goal_reached_poll(qsbr, need_poll_goal);
            PyMutex_Lock(&g_cage_mutex);
        }

        // Second pass: unlink every slab whose QSBR goal is now satisfied (do not stop on an out-of-order head).
        PaalArenaSlab *prev = nullptr;
        PaalArenaSlab *cur = g_global_quarantine_head;
        while (cur != nullptr) {
            PaalArenaSlab *nxt = cur->next;
            if (cur->qsbr_goal != UINT64_MAX && qsbr_goal_reached_fast(qsbr, cur->qsbr_goal)) {
                if (prev != nullptr) {
                    prev->next = nxt;
                } else {
                    g_global_quarantine_head = nxt;
                }
                if (nxt == nullptr) {
                    g_global_quarantine_tail = prev;
                }
                __atomic_fetch_sub(&g_global_quarantine_count, uint32_t(1), __ATOMIC_RELAXED);
                cur->next = nullptr;
                cur->qsbr_goal = 0;
                if (want_slab && stolen == nullptr) {
                    stolen = cur;
                    __atomic_fetch_add(&g_total_slabs_reused, uint64_t(1), __ATOMIC_RELAXED);
                } else {
                    cur->next = to_release;
                    to_release = cur;
                }
            } else {
                prev = cur;
            }
            cur = nxt;
        }
    }
    PyMutex_Unlock(&g_cage_mutex);

    while (to_release != nullptr) {
        PaalArenaSlab *s = to_release;
        to_release = s->next;
        s->next = nullptr;
        return_slab_to_cage(s);
    }
    return stolen;
}


static PaalArenaSlab *
acquire_slab(PaalArenaTls *tls, uintptr_t tid)
{
    if (g_paal_arena_cage_size == 0) {
        return nullptr;
    }

    drain_foreign_closed(tls);

    // 1. Hot TLS ready freelist (0 locks, 0 syscalls, warm L2/L3 cache!).
    if (tls != nullptr && !tls->destroyed) {
        if (tls->ready_head == nullptr && tls->quarantine_head != nullptr) {
            drain_tls_quarantine(tls, true);
        }
        if (tls->ready_head != nullptr) {
            PaalArenaSlab *s = tls->ready_head;
            tls->ready_head = s->next;
            --tls->ready_count;
            __atomic_fetch_add(&g_total_slabs_reused, uint64_t(1), __ATOMIC_RELAXED);
            s->magic = PAAL_ARENA_SLAB_MAGIC;
            __atomic_store_n(&s->owner_tid, tid, __ATOMIC_RELEASE);
            s->local_live = 1;
            __atomic_store_n(&s->shared_live, int64_t(0), __ATOMIC_RELAXED);
            s->qsbr_goal = 0;
            s->next = nullptr;
            __atomic_store_n(&s->foreign_close, uint32_t(0), __ATOMIC_RELAXED);
            s->flags = 0;
            s->fc_next = nullptr;
            return s;
        }
    }

    // 2. Try reclaiming a ready slab from global quarantine before claiming fresh VA.
    if (__atomic_load_n(&g_global_quarantine_count, __ATOMIC_RELAXED) > 0) {
        PaalArenaSlab *s = drain_global_quarantine_for_slab(true, true);
        if (s != nullptr) {
            asan_poison_slab_payload(s);
            s->magic = PAAL_ARENA_SLAB_MAGIC;
            __atomic_store_n(&s->owner_tid, tid, __ATOMIC_RELEASE);
            s->local_live = 1;
            __atomic_store_n(&s->shared_live, int64_t(0), __ATOMIC_RELAXED);
            s->qsbr_goal = 0;
            s->next = nullptr;
            __atomic_store_n(&s->foreign_close, uint32_t(0), __ATOMIC_RELAXED);
            s->flags = 0;
            s->fc_next = nullptr;
            return s;
        }
    }

    // 3. Claim a fresh 64 KiB slab index from the 8192-bit cage bitmap.
    uint32_t idx = UINT32_MAX;
    bool need_mprotect = false;
    PyMutex_Lock(&g_cage_mutex);
    for (size_t step = 0; step < kBitmapWords; ++step) {
        size_t w = (g_hint_word + step) % kBitmapWords;
        uint64_t free_bits = ~g_slab_in_use[w];
        if (free_bits != 0) {
            unsigned bit = static_cast<unsigned>(__builtin_ctzll(free_bits));
            uint64_t mask = uint64_t(1) << bit;
            g_slab_in_use[w] |= mask;
            if ((g_slab_committed[w] & mask) == 0) {
                need_mprotect = true;
            }
            idx = static_cast<uint32_t>((w << 6) + bit);
            g_hint_word = static_cast<uint32_t>(w);
            ++g_slabs_in_use_count;
            ++g_total_slabs_claimed;
            break;
        }
    }
    PyMutex_Unlock(&g_cage_mutex);

    if (idx == UINT32_MAX) {
        return nullptr;  // Cage exhausted -> caller falls back to PyType_GenericAlloc!
    }

    auto *s = reinterpret_cast<PaalArenaSlab *>(g_paal_arena_cage_base + static_cast<size_t>(idx) * PAAL_ARENA_SLAB_SIZE);
    if (need_mprotect) {
        if (mprotect(s, PAAL_ARENA_SLAB_SIZE, PROT_READ | PROT_WRITE) != 0) {
            PyMutex_Lock(&g_cage_mutex);
            size_t w = idx >> 6;
            uint64_t mask = uint64_t(1) << (idx & 63);
            g_slab_in_use[w] &= ~mask;
            if (g_slabs_in_use_count > 0) {
                --g_slabs_in_use_count;
            }
            PyMutex_Unlock(&g_cage_mutex);
            return nullptr;
        }
        PyMutex_Lock(&g_cage_mutex);
        g_slab_committed[idx >> 6] |= (uint64_t(1) << (idx & 63));
        PyMutex_Unlock(&g_cage_mutex);
    }

    asan_poison_slab_payload(s);
    s->magic = PAAL_ARENA_SLAB_MAGIC;
    __atomic_store_n(&s->owner_tid, tid, __ATOMIC_RELEASE);
    s->local_live = 1;
    s->slab_idx = idx;
    __atomic_store_n(&s->shared_live, int64_t(0), __ATOMIC_RELAXED);
    s->qsbr_goal = 0;
    s->next = nullptr;
    __atomic_store_n(&s->foreign_close, uint32_t(0), __ATOMIC_RELAXED);
    s->flags = 0;
    s->fc_next = nullptr;
    return s;
}


static inline PyObject *
init_arena_object(void *mem, PyTypeObject *cls, size_t basicsize)
{
#ifdef _Py_ADDRESS_SANITIZER
    __asan_unpoison_memory_region(mem, basicsize);
#endif
    if (basicsize > sizeof(PyObject)) {
        std::memset(reinterpret_cast<char *>(mem) + sizeof(PyObject), 0, basicsize - sizeof(PyObject));
    }
    PyObject *obj = reinterpret_cast<PyObject *>(mem);
    _PyObject_Init(obj, cls);
    return obj;
}


static void
arena_close_impl(PaalArenaObject *arena, bool from_dealloc)
{
    if (arena->closed) {
        return;
    }
    uintptr_t cur_tid = _Py_ThreadId();
    PaalArenaSlab *slabs = arena->slabs;
    arena->cursor = nullptr;
    arena->limit = nullptr;
    arena->cur_slab = nullptr;
    arena->slabs = nullptr;
    arena->open_slabs = 0;
    arena->closed = 1;

    if (slabs == nullptr) {
        return;
    }

    if (cur_tid == arena->owner_tid) [[likely]] {
        PaalArenaTls *tls = &g_arena_tls;
        PaalArenaSlab *dead_head = nullptr;
        PaalArenaSlab *dead_tail = nullptr;
        uint32_t dead_count = 0;
        while (slabs != nullptr) {
            PaalArenaSlab *nxt = slabs->next;
            slabs->next = nullptr;
            if (seal_slab_on_owner_collect(slabs)) {
                if (dead_tail != nullptr) {
                    dead_tail->next = slabs;
                } else {
                    dead_head = slabs;
                }
                dead_tail = slabs;
                ++dead_count;
            }
            slabs = nxt;
        }
        if (dead_head != nullptr) {
            PyThreadState *ts = PyThreadState_GetUnchecked();
            if (ts == nullptr) {
                for (PaalArenaSlab *s = dead_head; s != nullptr; s = s->next) {
                    s->qsbr_goal = UINT64_MAX;
                }
                PyMutex_Lock(&g_cage_mutex);
                if (g_global_quarantine_tail != nullptr) {
                    g_global_quarantine_tail->next = dead_head;
                } else {
                    g_global_quarantine_head = dead_head;
                }
                g_global_quarantine_tail = dead_tail;
                __atomic_fetch_add(&g_global_quarantine_count, dead_count, __ATOMIC_RELAXED);
                PyMutex_Unlock(&g_cage_mutex);
            } else {
                uint64_t goal = qsbr_advance_goal(ts);
                if (goal == 0) {
                    while (dead_head != nullptr) {
                        PaalArenaSlab *nxt = dead_head->next;
                        dead_head->next = nullptr;
                        dead_head->qsbr_goal = 0;
                        push_tls_ready_or_release(dead_head, tls);
                        dead_head = nxt;
                    }
                } else if (!tls->destroyed) {
                    for (PaalArenaSlab *s = dead_head; s != nullptr; s = s->next) {
                        s->qsbr_goal = goal;
                    }
                    if (tls->quarantine_tail != nullptr) {
                        tls->quarantine_tail->next = dead_head;
                    } else {
                        tls->quarantine_head = dead_head;
                    }
                    tls->quarantine_tail = dead_tail;
                    tls->quarantine_count += dead_count;
                } else {
                    for (PaalArenaSlab *s = dead_head; s != nullptr; s = s->next) {
                        s->qsbr_goal = goal;
                    }
                    PyMutex_Lock(&g_cage_mutex);
                    if (g_global_quarantine_tail != nullptr) {
                        g_global_quarantine_tail->next = dead_head;
                    } else {
                        g_global_quarantine_head = dead_head;
                    }
                    g_global_quarantine_tail = dead_tail;
                    __atomic_fetch_add(&g_global_quarantine_count, dead_count, __ATOMIC_RELAXED);
                    PyMutex_Unlock(&g_cage_mutex);
                }
            }
        }
        if (tls->quarantine_count >= 4) {
            drain_tls_quarantine(tls, false);
        }
        return;
    }

    // Cross-thread teardown (from_dealloc only; explicit close() rejects foreign threads before calling here).
    (void)from_dealloc;
    PyMutex_Lock(&g_cage_mutex);
    PaalArenaTls *owner_tls = nullptr;
    for (PaalArenaTls *t = g_live_tls_head; t != nullptr; t = t->tls_next) {
        if (t->tid == arena->owner_tid) {
            owner_tls = t;
            break;
        }
    }
    if (owner_tls != nullptr) {
        while (slabs != nullptr) {
            PaalArenaSlab *nxt = slabs->next;
            slabs->next = nullptr;
            slabs->fc_next = __atomic_load_n(&owner_tls->foreign_closed, __ATOMIC_RELAXED);
            __atomic_store_n(&owner_tls->foreign_closed, slabs, __ATOMIC_RELEASE);
            __atomic_store_n(&slabs->foreign_close, uint32_t(1), __ATOMIC_RELEASE);
            slabs = nxt;
        }
        PyMutex_Unlock(&g_cage_mutex);
        return;
    }
    PyMutex_Unlock(&g_cage_mutex);

    // Owner thread has already exited and finished ~PaalArenaTls(), so nobody can touch local_live anymore.
    while (slabs != nullptr) {
        PaalArenaSlab *nxt = slabs->next;
        slabs->next = nullptr;
        seal_slab_on_owner(slabs, nullptr);
        slabs = nxt;
    }
}


// === Python `paal._rt.Arena` type ===


static PyObject *
paal_arena_new(PyTypeObject *type, PyObject *args, PyObject *kwds)
{
    if ((args != nullptr && PyTuple_GET_SIZE(args) != 0) || (kwds != nullptr && PyDict_GET_SIZE(kwds) != 0)) {
        PyErr_SetString(PyExc_TypeError, "Arena() takes no arguments");
        return nullptr;
    }
    auto *self = reinterpret_cast<PaalArenaObject *>(type->tp_alloc(type, 0));
    if (self == nullptr) {
        return nullptr;
    }
    uintptr_t tid = _Py_ThreadId();
    g_arena_tls.ensure_registered(tid);
    self->cursor = nullptr;
    self->limit = nullptr;
    self->cur_slab = nullptr;
    self->owner_tid = tid;
    self->slabs = nullptr;
    self->alloc_count = 0;
    self->slab_count = 0;
    self->open_slabs = 0;
    self->closed = 0;
    return reinterpret_cast<PyObject *>(self);
}


static void
paal_arena_dealloc(PyObject *self_obj)
{
    auto *self = reinterpret_cast<PaalArenaObject *>(self_obj);
    arena_close_impl(self, true);
    PyTypeObject *tp = Py_TYPE(self_obj);
    tp->tp_free(self_obj);
    _Py_DECREF_TYPE(tp);
}


static PyObject *
paal_arena_close(PyObject *self_obj, PyObject *Py_UNUSED(ignored))
{
    auto *self = reinterpret_cast<PaalArenaObject *>(self_obj);
    if (self->closed) {
        Py_RETURN_NONE;
    }
    if (self->slabs != nullptr && _Py_ThreadId() != self->owner_tid) {
        PyErr_SetString(PyExc_RuntimeError, "Arena.close() must be called on the thread that created the Arena");
        return nullptr;
    }
    arena_close_impl(self, false);
    Py_RETURN_NONE;
}


static PyObject *
paal_arena_enter(PyObject *self_obj, PyObject *Py_UNUSED(ignored))
{
    auto *self = reinterpret_cast<PaalArenaObject *>(self_obj);
    if (self->closed) {
        PyErr_SetString(PyExc_RuntimeError, "cannot enter a closed Arena");
        return nullptr;
    }
    return Py_NewRef(self_obj);
}


static PyObject *
paal_arena_exit(PyObject *self_obj, PyObject *const *args, Py_ssize_t nargs)
{
    (void)args;
    (void)nargs;
    if (paal_arena_close(self_obj, nullptr) == nullptr) {
        return nullptr;
    }
    Py_RETURN_FALSE;
}


static PyObject *
paal_arena_get_closed(PyObject *self_obj, void *Py_UNUSED(closure))
{
    auto *self = reinterpret_cast<PaalArenaObject *>(self_obj);
    return PyBool_FromLong(self->closed != 0);
}


static PyObject *
paal_arena_alloc_method(
    PyObject *self_obj,
    PyObject *const *args,
    Py_ssize_t nargs,
    PyObject *kwnames
) {
    auto *arena = reinterpret_cast<PaalArenaObject *>(self_obj);
    if (nargs < 1) [[unlikely]] {
        PyErr_SetString(PyExc_TypeError, "Arena.alloc() requires a class as its first argument");
        return nullptr;
    }
    PyObject *cls_obj = args[0];
    if (!PyType_Check(cls_obj)) [[unlikely]] {
        PyErr_Format(PyExc_TypeError, "Arena.alloc() first argument must be a type, got '%s'", Py_TYPE(cls_obj)->tp_name);
        return nullptr;
    }
    auto *cls = reinterpret_cast<PyTypeObject *>(cls_obj);
    if (!paal_struct_is_arena_type(cls)) [[unlikely]] {
        PyErr_Format(
            PyExc_TypeError,
            "'%s' is not an arena-enabled no_gc struct type (decorate with @dc.arena(True) and @dc.no_gc(True))",
            cls->tp_name);
        return nullptr;
    }

    PyObject *obj = nullptr;
    uintptr_t tid = _Py_ThreadId();
    size_t basicsize = static_cast<size_t>(cls->tp_basicsize);
    size_t aligned = align_obj_size(cls->tp_basicsize);

    if (
        arena->owner_tid == tid &&
        aligned <= PAAL_ARENA_MAX_OBJ_SIZE &&
        arena->cursor != nullptr &&
        static_cast<size_t>(arena->limit - arena->cursor) >= aligned
    ) [[likely]] {
        char *mem = arena->cursor;
        arena->cursor = mem + aligned;
        ++arena->cur_slab->local_live;
        ++arena->alloc_count;
        obj = init_arena_object(mem, cls, basicsize);
    } else {
        obj = paal_arena_alloc_raw_slow(arena, cls);
        if (obj == nullptr) {
            return nullptr;
        }
    }

    // Invoke __init__ cleanly (fast vectorcall for Python __init__, fallback to tp_init for C initializers).
    if (cls->tp_init != nullptr && cls->tp_init != PyBaseObject_Type.tp_init) {
        Py_ssize_t init_pos = nargs - 1;
        Py_ssize_t kw_count = (kwnames != nullptr) ? PyTuple_GET_SIZE(kwnames) : 0;
        Py_ssize_t total_init = init_pos + kw_count;

        auto *rt_state = static_cast<PaalRtState *>(PyType_GetModuleState(Py_TYPE(self_obj)));
        PyObject *init_name = (rt_state != nullptr) ? rt_state->arena_init_str : nullptr;
        PyObject *owned_init_name = nullptr;
        if (init_name == nullptr) {
            owned_init_name = PyUnicode_InternFromString("__init__");
            if (owned_init_name == nullptr) {
                Py_DECREF(obj);
                return nullptr;
            }
            init_name = owned_init_name;
        }
        PyObject *init_fn = _PyType_Lookup(cls, init_name);
        Py_XDECREF(owned_init_name);

        if (init_fn != nullptr && PyFunction_Check(init_fn)) [[likely]] {
            PyObject *small_buf[16];
            PyObject **call_args = small_buf;
            if (total_init + 1 > 16) {
                call_args = static_cast<PyObject **>(PyMem_Malloc(static_cast<size_t>(total_init + 1) * sizeof(PyObject *)));
                if (call_args == nullptr) {
                    Py_DECREF(obj);
                    return PyErr_NoMemory();
                }
            }
            call_args[0] = obj;
            for (Py_ssize_t i = 0; i < total_init; ++i) {
                call_args[i + 1] = args[i + 1];
            }
            PyObject *res = PyObject_Vectorcall(
                init_fn,
                call_args,
                static_cast<size_t>(init_pos + 1) | PY_VECTORCALL_ARGUMENTS_OFFSET,
                kwnames);
            if (call_args != small_buf) {
                PyMem_Free(call_args);
            }
            if (res == nullptr) {
                Py_DECREF(obj);
                return nullptr;
            }
            if (res != Py_None) {
                PyErr_Format(PyExc_TypeError, "__init__() should return None, not '%.200s'", Py_TYPE(res)->tp_name);
                Py_DECREF(res);
                Py_DECREF(obj);
                return nullptr;
            }
            Py_DECREF(res);
        } else {
            PyObject *arg_tuple = PyTuple_New(init_pos);
            if (arg_tuple == nullptr) {
                Py_DECREF(obj);
                return nullptr;
            }
            for (Py_ssize_t i = 0; i < init_pos; ++i) {
                PyTuple_SET_ITEM(arg_tuple, i, Py_NewRef(args[i + 1]));
            }
            PyObject *kw_dict = nullptr;
            if (kw_count > 0) {
                kw_dict = PyDict_New();
                if (kw_dict == nullptr) {
                    Py_DECREF(arg_tuple);
                    Py_DECREF(obj);
                    return nullptr;
                }
                for (Py_ssize_t i = 0; i < kw_count; ++i) {
                    if (PyDict_SetItem(kw_dict, PyTuple_GET_ITEM(kwnames, i), args[1 + init_pos + i]) < 0) {
                        Py_DECREF(kw_dict);
                        Py_DECREF(arg_tuple);
                        Py_DECREF(obj);
                        return nullptr;
                    }
                }
            }
            int rc = cls->tp_init(obj, arg_tuple, kw_dict);
            Py_XDECREF(kw_dict);
            Py_DECREF(arg_tuple);
            if (rc < 0) {
                Py_DECREF(obj);
                return nullptr;
            }
        }
    } else if (nargs > 1 || (kwnames != nullptr && PyTuple_GET_SIZE(kwnames) > 0)) {
        Py_DECREF(obj);
        PyErr_Format(PyExc_TypeError, "%s() takes no arguments", cls->tp_name);
        return nullptr;
    }

    return obj;
}


static PyObject *
paal_arena_stats_method(PyObject *self_obj, PyObject *Py_UNUSED(ignored))
{
    auto *self = reinterpret_cast<PaalArenaObject *>(self_obj);
    PyObject *d = PyDict_New();
    if (d == nullptr) {
        return nullptr;
    }
    auto set_u64 = [&](const char *k, uint64_t v) -> bool {
        PyObject *o = PyLong_FromUnsignedLongLong(v);
        if (o == nullptr) {
            return false;
        }
        int rc = PyDict_SetItemString(d, k, o);
        Py_DECREF(o);
        return rc == 0;
    };
    if (
        !set_u64("allocs", self->alloc_count) ||
        !set_u64("slabs", self->slab_count) ||
        !set_u64("open_slabs", self->open_slabs) ||
        !set_u64("closed", self->closed) ||
        !set_u64("cur_slab_live", self->cur_slab != nullptr ? self->cur_slab->local_live : 0)
    ) {
        Py_DECREF(d);
        return nullptr;
    }
    return d;
}


static PyMethodDef paal_arena_methods[] = {
    {
       "alloc",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_arena_alloc_method)),
        METH_FASTCALL | METH_KEYWORDS,
        PyDoc_STR("Allocate and initialize an arena-opted-in no_gc dataclass instance inside this Arena."),
    },
    {
        "close",
         paal_arena_close,
         METH_NOARGS,
         PyDoc_STR("Seal all slabs in this Arena and reclaim any slabs with zero surviving objects."),
    },
    {
        "__enter__",
        paal_arena_enter,
        METH_NOARGS,
        PyDoc_STR("Context manager entry returning this Arena."),
    },
    {
        "__exit__",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_arena_exit)),
        METH_FASTCALL,
        PyDoc_STR("Context manager exit closing this Arena."),
    },
    {
        "stats",
        paal_arena_stats_method,
        METH_NOARGS,
        PyDoc_STR("Return per-Arena allocation and slab statistics."),
    },
    {nullptr, nullptr, 0, nullptr},
};

static PyGetSetDef paal_arena_getset[] = {
    {
        "closed",
        paal_arena_get_closed,
        nullptr,
        PyDoc_STR("True once this Arena has been closed."),
        nullptr,
    },
    {nullptr, nullptr, nullptr, nullptr, nullptr},
};

static PyType_Slot paal_arena_slots[] = {
    {Py_tp_new, reinterpret_cast<void *>(paal_arena_new)},
    {Py_tp_dealloc, reinterpret_cast<void *>(paal_arena_dealloc)},
    {Py_tp_methods, paal_arena_methods},
    {Py_tp_getset, paal_arena_getset},
    {0, nullptr},
};

}  // namespace


PyType_Spec paal_arena_spec = {
    .name = "paal._rt.Arena",
    .basicsize = sizeof(PaalArenaObject),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = paal_arena_slots,
};


void
paal_arena_init()
{
    std::call_once(g_cage_init_once, []() {
        int flags = MAP_PRIVATE | MAP_ANON;
#ifdef MAP_NORESERVE
        flags |= MAP_NORESERVE;
#endif
        size_t total = PAAL_ARENA_CAGE_SIZE + PAAL_ARENA_SLAB_SIZE;
        void *raw = mmap(nullptr, total, PROT_NONE, flags, -1, 0);
        if (raw == MAP_FAILED) {
            g_paal_arena_cage_base = 0;
            g_paal_arena_cage_size = 0;
            return;
        }
        uintptr_t raw_addr = reinterpret_cast<uintptr_t>(raw);
        uintptr_t aligned = (raw_addr + PAAL_ARENA_SLAB_SIZE - 1) & PAAL_ARENA_SLAB_MASK;
        size_t lead = aligned - raw_addr;
        if (lead > 0) {
            (void)munmap(raw, lead);
        }
        uintptr_t end_aligned = aligned + PAAL_ARENA_CAGE_SIZE;
        uintptr_t end_raw = raw_addr + total;
        if (end_raw > end_aligned) {
            (void)munmap(reinterpret_cast<void *>(end_aligned), end_raw - end_aligned);
        }
        g_paal_arena_cage_base = aligned;
        g_paal_arena_cage_size = PAAL_ARENA_CAGE_SIZE;
    });
}


uintptr_t
paal_arena_cage_base()
{
    return g_paal_arena_cage_base;
}


size_t
paal_arena_cage_size()
{
    return g_paal_arena_cage_size;
}


void
paal_arena_obj_dealloc_finish(void *p)
{
    PaalArenaSlab *slab = slab_from_ptr(p);
    uintptr_t cur_tid = _Py_ThreadId();
    if (__atomic_load_n(&slab->owner_tid, __ATOMIC_RELAXED) == cur_tid) [[likely]] {
        uint32_t nl = slab->local_live - 1;
        slab->local_live = nl;
        if (nl == 1 && __atomic_load_n(&slab->foreign_close, __ATOMIC_ACQUIRE) != 0) [[unlikely]] {
            PaalArenaTls *tls = &g_arena_tls;
            bool removed = false;
            PyMutex_Lock(&g_cage_mutex);
            PaalArenaSlab *head = __atomic_load_n(&tls->foreign_closed, __ATOMIC_RELAXED);
            if (head == slab) {
                __atomic_store_n(&tls->foreign_closed, slab->fc_next, __ATOMIC_RELEASE);
                slab->fc_next = nullptr;
                removed = true;
            } else if (head != nullptr) {
                PaalArenaSlab *prev = head;
                PaalArenaSlab *cur = head->fc_next;
                while (cur != nullptr) {
                    if (cur == slab) {
                        prev->fc_next = slab->fc_next;
                        slab->fc_next = nullptr;
                        removed = true;
                        break;
                    }
                    prev = cur;
                    cur = cur->fc_next;
                }
            }
            PyMutex_Unlock(&g_cage_mutex);
            if (removed) {
                seal_slab_on_owner(slab, tls);
            }
        }
        return;
    }

    int64_t prev = __atomic_fetch_sub(&slab->shared_live, int64_t(1), __ATOMIC_ACQ_REL);
    if (prev == 1) {
        PaalArenaTls *tls = &g_arena_tls;
        retire_dead_slab(slab, tls->destroyed ? nullptr : tls);
    }
}


PyObject *
paal_arena_alloc_raw_slow(PaalArenaObject *arena, PyTypeObject *cls)
{
    if (arena->closed) [[unlikely]] {
        PyErr_SetString(PyExc_RuntimeError, "cannot allocate from a closed Arena");
        return nullptr;
    }

    uintptr_t tid = _Py_ThreadId();
    size_t basicsize = static_cast<size_t>(cls->tp_basicsize);
    size_t aligned = align_obj_size(cls->tp_basicsize);

    // Oversized object or cross-thread alloc on an Arena owned by another thread -> safe PyType_GenericAlloc fallback!
    if (aligned > PAAL_ARENA_MAX_OBJ_SIZE || arena->owner_tid != tid || g_paal_arena_cage_size == 0) {
        if (arena->owner_tid == tid) {
            ++arena->alloc_count;
        }
        return PyType_GenericAlloc(cls, 0);
    }

    // Re-check bump fast path (e.g. HIR inline slow call when ref-tracer was active, or slab already had space).
    if (arena->cursor != nullptr && static_cast<size_t>(arena->limit - arena->cursor) >= aligned) {
        char *mem = arena->cursor;
        arena->cursor = mem + aligned;
        ++arena->cur_slab->local_live;
        ++arena->alloc_count;
        return init_arena_object(mem, cls, basicsize);
    }

    PaalArenaTls *tls = &g_arena_tls;
    tls->ensure_registered(tid);

    // If the previous cur_slab already has zero live objects (local_live == 1 and shared_live == 0), reclaim it now!
    // Otherwise, if this streaming Arena has accumulated many open slabs, seal the oldest non-current slab so
    // long-lived streaming Arenas stay bounded in memory.
    if (
        arena->cur_slab != nullptr &&
        arena->cur_slab->local_live == 1 &&
        __atomic_load_n(&arena->cur_slab->shared_live, __ATOMIC_ACQUIRE) == 0
    ) {
        PaalArenaSlab *empty_slab = arena->cur_slab;
        if (arena->slabs == empty_slab) {
            arena->slabs = empty_slab->next;
            empty_slab->next = nullptr;
            --arena->open_slabs;
            arena->cur_slab = nullptr;
            arena->cursor = nullptr;
            arena->limit = nullptr;
            seal_slab_on_owner(empty_slab, tls);
        }
    } else if (arena->open_slabs >= kMaxOpenSlabsPerArena && arena->slabs != nullptr) {
        // Seal and detach the tail slab (oldest open slab).
        PaalArenaSlab **pp = &arena->slabs;
        while ((*pp)->next != nullptr) {
            pp = &(*pp)->next;
        }
        PaalArenaSlab *oldest = *pp;
        if (oldest != arena->cur_slab) {
            *pp = nullptr;
            --arena->open_slabs;
            seal_slab_on_owner(oldest, tls);
        }
    }

    PaalArenaSlab *slab = acquire_slab(tls, tid);
    if (slab == nullptr) {
        // Cage exhausted -> seamless fallback to normal no_gc allocator!
        ++arena->alloc_count;
        return PyType_GenericAlloc(cls, 0);
    }

    slab->next = arena->slabs;
    arena->slabs = slab;
    arena->cur_slab = slab;
    ++arena->slab_count;
    ++arena->open_slabs;

    char *base = reinterpret_cast<char *>(slab) + PAAL_ARENA_HEADER_SIZE;
    arena->cursor = base + aligned;
    arena->limit = reinterpret_cast<char *>(slab) + PAAL_ARENA_SLAB_SIZE;
    ++slab->local_live;
    ++arena->alloc_count;

    return init_arena_object(base, cls, basicsize);
}


PyObject *
paal_rt_arena_cage_stats(PyObject *module, PyObject *Py_UNUSED(ignored))
{
    (void)module;
    PyObject *d = PyDict_New();
    if (d == nullptr) {
        return nullptr;
    }
    auto set_u64 = [&](const char *k, uint64_t v) -> bool {
        PyObject *o = PyLong_FromUnsignedLongLong(v);
        if (o == nullptr) {
            return false;
        }
        int rc = PyDict_SetItemString(d, k, o);
        Py_DECREF(o);
        return rc == 0;
    };

    uint32_t in_use = 0;
    uint32_t gq = 0;
    uint64_t claimed = 0;
    uint64_t reused = 0;
    uint64_t madvised = 0;
    PyMutex_Lock(&g_cage_mutex);
    in_use = g_slabs_in_use_count;
    gq = __atomic_load_n(&g_global_quarantine_count, __ATOMIC_RELAXED);
    claimed = g_total_slabs_claimed;
    reused = __atomic_load_n(&g_total_slabs_reused, __ATOMIC_RELAXED);
    madvised = g_total_slabs_madvise;
    PyMutex_Unlock(&g_cage_mutex);

    PaalArenaTls *tls = &g_arena_tls;
    if (
        !set_u64("cage_base", g_paal_arena_cage_base) ||
        !set_u64("cage_size", g_paal_arena_cage_size) ||
        !set_u64("slabs_in_use", in_use) ||
        !set_u64("tls_ready", tls->ready_count) ||
        !set_u64("tls_quarantine", tls->quarantine_count) ||
        !set_u64("global_quarantine", gq) ||
        !set_u64("total_slabs_claimed", claimed) ||
        !set_u64("total_slabs_reused", reused) ||
        !set_u64("total_slabs_madvise", madvised)
    ) {
        Py_DECREF(d);
        return nullptr;
    }
    return d;
}


PyObject *
paal_rt_arena_reclaim(PyObject *module, PyObject *Py_UNUSED(ignored))
{
    (void)module;
    PaalArenaTls *tls = &g_arena_tls;
    drain_foreign_closed(tls);
    drain_tls_quarantine(tls, true);

    // Move any still-unreclaimed TLS quarantine slabs into the global quarantine FIFO so idle/exiting threads never
    // trap slabs in private TLS quarantine (another thread can drain them as soon as QSBR advances).
    if (tls->quarantine_head != nullptr) {
        PyMutex_Lock(&g_cage_mutex);
        if (g_global_quarantine_tail != nullptr) {
            g_global_quarantine_tail->next = tls->quarantine_head;
        } else {
            g_global_quarantine_head = tls->quarantine_head;
        }
        g_global_quarantine_tail = tls->quarantine_tail;
        __atomic_fetch_add(&g_global_quarantine_count, tls->quarantine_count, __ATOMIC_RELAXED);
        PyMutex_Unlock(&g_cage_mutex);
        tls->quarantine_head = nullptr;
        tls->quarantine_tail = nullptr;
        tls->quarantine_count = 0;
    }

    (void)drain_global_quarantine_for_slab(false, true);

    // If any slabs remain in global quarantine or pending in an exiting thread's foreign_closed list (e.g. an exiting
    // thread's `PyThreadState_DeleteCurrent()` or `~PaalArenaTls()` raced slightly past `t.join()`), detach briefly
    // and re-poll up to a few times.
    for (int attempt = 0; attempt < 20; ++attempt) {
        PyMutex_Lock(&g_cage_mutex);
        uint32_t gq = __atomic_load_n(&g_global_quarantine_count, __ATOMIC_RELAXED);
        bool has_fc = false;
        for (PaalArenaTls *t = g_live_tls_head; t != nullptr; t = t->tls_next) {
            if (__atomic_load_n(&t->foreign_closed, __ATOMIC_RELAXED) != nullptr) {
                has_fc = true;
                break;
            }
        }
        PyMutex_Unlock(&g_cage_mutex);
        if (gq == 0 && !has_fc) {
            break;
        }
        Py_BEGIN_ALLOW_THREADS
        std::this_thread::sleep_for(std::chrono::microseconds(250));
        Py_END_ALLOW_THREADS
        drain_foreign_closed(tls);
        drain_tls_quarantine(tls, true);
        (void)drain_global_quarantine_for_slab(false, true);
    }

    uint64_t released = 0;
    while (tls->ready_head != nullptr) {
        PaalArenaSlab *s = tls->ready_head;
        tls->ready_head = s->next;
        s->next = nullptr;
        --tls->ready_count;
        return_slab_to_cage(s);
        ++released;
    }

    // Advance this thread's QSBR sequence past every slab goal just retired so exiting threads never block
    // subsequent callers' arena_reclaim() before pthread teardown completes.
    struct _qsbr_thread_state *qsbr = current_qsbr(PyThreadState_GetUnchecked());
    if (qsbr != nullptr) {
        _Py_qsbr_quiescent_state(qsbr);
    }
    return PyLong_FromUnsignedLongLong(released);
}


PyObject *
paal_rt_arena_clear_list(PyObject *module, PyObject *arg)
{
    (void)module;
    if (!PyList_CheckExact(arg)) {
        if (!PyList_Check(arg)) {
            PyErr_SetString(PyExc_TypeError, "arena_clear_list expected a list");
            return nullptr;
        }
        if (PyList_SetSlice(arg, 0, PyList_GET_SIZE(arg), nullptr) < 0) {
            return nullptr;
        }
        Py_RETURN_NONE;
    }

#if !defined(Py_REF_DEBUG) && !defined(Py_TRACE_REFS) && defined(Py_GIL_DISABLED)
    PyListObject *lst = reinterpret_cast<PyListObject *>(arg);
    if (
        PyRefTracer_GetTracer(nullptr) == nullptr &&
        _Py_IsOwnedByCurrentThread(arg) &&
        !_PyObject_GC_IS_SHARED(arg)
    ) [[likely]] {
        PyObject *stack_buf[256];
        PyObject **items = stack_buf;
        std::vector<PyObject *> heap_buf;
        Py_ssize_t n = 0;

        Py_BEGIN_CRITICAL_SECTION(lst);
        if (_Py_IsOwnedByCurrentThread(arg) && !_PyObject_GC_IS_SHARED(arg)) [[likely]] {
            n = Py_SIZE(lst);
            if (n > 0) {
                PyObject **src = lst->ob_item;
                if (src != nullptr) {
                    if (n > 256) {
                        heap_buf.resize(static_cast<size_t>(n));
                        items = heap_buf.data();
                    }
                    std::memcpy(items, src, static_cast<size_t>(n) * sizeof(PyObject *));
                    Py_SET_SIZE(lst, 0);
                } else {
                    n = 0;
                }
            }
        } else {
            n = -1;
        }
        Py_END_CRITICAL_SECTION();

        if (n < 0) {
            if (PyList_SetSlice(arg, 0, PyList_GET_SIZE(arg), nullptr) < 0) {
                return nullptr;
            }
            Py_RETURN_NONE;
        }
        if (n == 0) {
            Py_RETURN_NONE;
        }

        uintptr_t cur_tid = _Py_ThreadId();
        _PyThreadStateImpl *tstate = reinterpret_cast<_PyThreadStateImpl *>(_PyThreadState_GET());
        destructor pod_dealloc = paal_struct_pod_dealloc_fn();
        destructor nogc_dealloc = paal_struct_nogc_dealloc_fn();

        PaalArenaSlab *run_slab = nullptr;
        PyTypeObject *run_tp = nullptr;
        uint32_t run_count = 0;

        auto flush_run = [&]() {
            if (run_count == 0 || run_slab == nullptr || run_tp == nullptr) {
                return;
            }
            if (
                __atomic_load_n(&run_slab->owner_tid, __ATOMIC_RELAXED) == cur_tid &&
                run_slab->local_live > run_count + 1
            ) [[likely]] {
                run_slab->local_live -= run_count;
            } else {
                for (uint32_t j = 0; j < run_count; ++j) {
                    paal_arena_obj_dealloc_finish(run_slab);
                }
            }
            if ((run_tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) [[likely]] {
                Py_ssize_t uid = reinterpret_cast<PyHeapTypeObject *>(run_tp)->unique_id;
                size_t idx = static_cast<size_t>(uid - 1);
                if (idx < static_cast<size_t>(tstate->refcounts.size)) [[likely]] {
                    tstate->refcounts.values[idx] -= static_cast<Py_ssize_t>(run_count);
                } else {
                    for (uint32_t j = 0; j < run_count; ++j) {
                        Py_DECREF(run_tp);
                    }
                }
            }
            run_count = 0;
        };

        for (Py_ssize_t i = n - 1; i >= 0; --i) {
            PyObject *obj = items[i];
            if (obj == nullptr) {
                continue;
            }
            if (
                _Py_atomic_load_uintptr_relaxed(&obj->ob_tid) == cur_tid &&
                _Py_atomic_load_uint32_relaxed(&obj->ob_ref_local) == 1 &&
                __atomic_load_n(&obj->ob_ref_shared, __ATOMIC_ACQUIRE) == 0 &&
                paal_arena_in_cage(obj)
            ) [[likely]] {
                PyTypeObject *tp = Py_TYPE(obj);
                destructor d = tp->tp_dealloc;
                if (
                    (d == pod_dealloc || d == nogc_dealloc) &&
                    tp->tp_finalize == nullptr &&
                    tp->tp_weaklistoffset == 0
                ) [[likely]] {
                    _Py_atomic_store_uint32_relaxed(&obj->ob_ref_local, 0);
                    if (d == nogc_dealloc) {
                        if (run_count > 0) {
                            flush_run();
                        }
                        paal_struct_clear_nogc_slots(obj, tp);
                    }
                    paal_asan_poison_obj_payload(obj, tp);
                    PaalArenaSlab *slab = slab_from_ptr(obj);
                    if (run_count > 0 && slab == run_slab && tp == run_tp) [[likely]] {
                        ++run_count;
                    } else {
                        flush_run();
                        run_slab = slab;
                        run_tp = tp;
                        run_count = 1;
                    }
                    continue;
                }
            }
            if (run_count > 0) {
                flush_run();
            }
            Py_DECREF(obj);
        }
        flush_run();
        Py_RETURN_NONE;
    }
#endif

    if (PyList_SetSlice(arg, 0, PyList_GET_SIZE(arg), nullptr) < 0) {
        return nullptr;
    }
    Py_RETURN_NONE;
}
