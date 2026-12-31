#pragma once

// Concurrent-GC probes (Stage 0) and Layer 1/2 side-table concurrent marker & collector.
//
// Strictly orthogonal to the JIT runtime: self-registers `gc_*` functions via `RT_METHOD`, holds zero global PyObject
// state, adds zero `RT_HELPER` entries, and is consumed only by the walled-off `paal/gc` subpackage.

#include "py.h"

#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "htab.h"
#include "vec.h"

#include "internal/pycore_mimalloc.h"
#include "internal/pycore_pystate.h"
#include "internal/pycore_stackref.h"


// === === === //


// === Shared container types ===


VEC_DEFINE(BlockVec, mi_block_t *, block_vec)
VEC_DEFINE(U64PtrVec, uint64_t *, u64ptr_vec)

HSET_DEFINE(PyObjSet, PyObject *, pyobj_set, htab_hash_ptr, HTAB_EQ_DIRECT)
HMAP_DEFINE(PageBlocksMap, const mi_page_t *, BlockVec, page_blocks_map, htab_hash_ptr, HTAB_EQ_DIRECT)

void
gc_page_blocks_map_clear_deep(PageBlocksMap *m);

void
gc_page_blocks_map_free_deep(PageBlocksMap *m);


// === Timing, stackref, and Python dict helpers ===


static inline int64_t
gc_now_ns(void)
{
    struct timespec ts = {0, 0};
    (void)clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * INT64_C(1000000000) + (int64_t)ts.tv_nsec;
}


static inline PyObject *
gc_stackref_to_obj_or_null(_PyStackRef sr)
{
    uintptr_t bits = sr.bits;
    if (bits <= Py_TAG_BITS) {
        return NULL;
    }

    uintptr_t tag = bits & Py_TAG_BITS;
    if (tag == Py_INT_TAG || tag == Py_TAG_INVALID) {
        return NULL;
    }

    return (PyObject *)(bits & ~(uintptr_t)Py_TAG_REFCNT);
}


static inline bool
gc_stackref_is_deferred(_PyStackRef sr)
{
    return (sr.bits & Py_TAG_BITS) == Py_TAG_REFCNT && sr.bits > Py_TAG_BITS;
}


static inline int
gc_dict_set_i64(PyObject *d, const char *key, int64_t val)
{
    PyObject *v = PyLong_FromLongLong((long long)val);
    if (v == NULL) {
        return -1;
    }

    int rc = PyDict_SetItemString(d, key, v);
    Py_DECREF(v);
    return rc;
}


static inline int
gc_dict_set_u64(PyObject *d, const char *key, uint64_t val)
{
    PyObject *v = PyLong_FromUnsignedLongLong((unsigned long long)val);
    if (v == NULL) {
        return -1;
    }

    int rc = PyDict_SetItemString(d, key, v);
    Py_DECREF(v);
    return rc;
}


static inline int
gc_dict_set_steal(PyObject *d, const char *key, PyObject *val)
{
    if (val == NULL) {
        return -1;
    }

    int rc = PyDict_SetItemString(d, key, val);
    Py_DECREF(val);
    return rc;
}


// === Type classification for concurrency-safe traversal census (gc.c) ===


typedef enum {
    TC_IMMUTABLE_SAFE = 0,
    TC_LOCKED_SAFE = 1,
    TC_PRIV_WRITER = 2,
    TC_FRAME_GEN = 3,
    TC_FOREIGN = 4,
    TC_COUNT = 5,
} TypeClass;

extern const char *const GC_TYPE_CLASS_NAMES[TC_COUNT];


typedef struct {
    traverseproc subtype_trav;
    traverseproc list_trav;
    traverseproc set_trav;
    traverseproc dict_trav;
    traverseproc tuple_trav;
    traverseproc func_trav;
    traverseproc cell_trav;
    traverseproc method_trav;
    traverseproc module_trav;
    traverseproc type_trav;
    traverseproc frame_trav;
    traverseproc gen_trav;
    traverseproc coro_trav;
    traverseproc agen_trav;
    traverseproc deque_trav;
    PyTypeObject *deque_type;
} KnownTypes;

KnownTypes
gc_init_known_types(PyObject *sample_user_type, PyObject *deque_type_obj);

TypeClass
gc_classify_type(PyTypeObject *tp, const KnownTypes *kt);


// === Mimalloc freelist & page-sweep primitives (gc.c) ===


typedef void (*SweepBlockFn)(const uint8_t *blk_ptr, size_t obj_offset, void *ctx);

void
gc_mark_freelist_chain(
    const mi_page_t *page,
    mi_block_t *head,
    const uint8_t *start,
    size_t bsize,
    uint16_t cap,
    U64Vec *free_bits,
    int64_t *steps,
    int64_t *marked_free
);

void
gc_sweep_page_unmarked_stw(
    mi_page_t *page,
    size_t obj_offset,
    const BlockVec *delayed_blocks,
    U64Vec *free_bits,
    SweepBlockFn inspect_block,
    void *ctx
);


// === Stage 0 STW root-marking helper (gc_snapshot.c) ===


typedef struct {
    PyObjSet *visited;
    PyObjVec *queue;
    int64_t edges;
} MarkWork;

int
gc_probe_mark_visit_cb(PyObject *op, void *arg);

void
gc_probe_drain_mark_queue(MarkWork *mw);


// === Layer 1: 2-Level Side-Table Mark Bitmap & Safe Concurrent Marker (gc_mark.c) ===


_Static_assert(sizeof(PyObject) >= 32, "MarkBitmap 32-byte address stride requires sizeof(PyObject) >= 32");

// Each bit represents a 32-byte address slot (`addr >> 5`). Since `sizeof(PyObject) >= 32` on 64-bit free-threaded
// CPython, any two distinct live `PyObject` instances satisfy `|p - q| >= 32`, guaranteeing `(p >> 5) != (q >> 5)`.
// Each 16 KB chunk holds 2048 uint64_t words (131,072 bits), covering a 4 MB virtual address region.
#define MB_ADDR_SHIFT 5u
#define MB_CHUNK_BITS_LOG2 17u
#define MB_CHUNK_KEY_SHIFT (MB_ADDR_SHIFT + MB_CHUNK_BITS_LOG2)  // 22 (4 MB per chunk)
#define MB_CHUNK_WORDS (((size_t)1) << (MB_CHUNK_BITS_LOG2 - 6))  // 2048 words = 16 KB
#define MB_CHUNK_BIT_MASK ((UINT64_C(1) << MB_CHUNK_BITS_LOG2) - 1)
#define MB_EMPTY_KEY (~UINT64_C(0))

typedef struct {
    uint64_t key;
    uint64_t *words;
} MarkDirEntry;

typedef struct {
    MarkDirEntry *entries;
    size_t entries_cap;
    U64PtrVec chunks;
    uint64_t last_key;
    uint64_t *last_words;
    int64_t bits_set;
    bool oom;
} MarkBitmap;


static inline void
gc_mark_bitmap_init(MarkBitmap *bm)
{
    memset(bm, 0, sizeof(*bm));
    bm->last_key = MB_EMPTY_KEY;
}

void
gc_mark_bitmap_free(MarkBitmap *bm);

const uint64_t *
gc_mark_bitmap_find_chunk(const MarkBitmap *bm, uint64_t key);

uint64_t *
gc_mark_bitmap_get_or_alloc_chunk(MarkBitmap *bm, uint64_t key);


static inline bool
gc_mark_bitmap_test_cached(
    const MarkBitmap *bm,
    const void *p,
    uint64_t *cache_key,
    const uint64_t **cache_words
) {
    uintptr_t addr = (uintptr_t)p;
    uint64_t key = (uint64_t)(addr >> MB_CHUNK_KEY_SHIFT);
    const uint64_t *words = (key == *cache_key) ? *cache_words : gc_mark_bitmap_find_chunk(bm, key);
    if (key != *cache_key) {
        *cache_key = key;
        *cache_words = words;
    }

    if (words == NULL) {
        return false;
    }

    uint64_t bit_idx = (uint64_t)(addr >> MB_ADDR_SHIFT) & MB_CHUNK_BIT_MASK;
    return (words[bit_idx >> 6] & (UINT64_C(1) << (bit_idx & 63))) != 0;
}


static inline bool
gc_mark_bitmap_test_and_set(MarkBitmap *bm, const void *p)
{
    uintptr_t addr = (uintptr_t)p;
    uint64_t key = (uint64_t)(addr >> MB_CHUNK_KEY_SHIFT);
    uint64_t *words = gc_mark_bitmap_get_or_alloc_chunk(bm, key);
    if (words == NULL) {
        return false;
    }

    uint64_t bit_idx = (uint64_t)(addr >> MB_ADDR_SHIFT) & MB_CHUNK_BIT_MASK;
    uint64_t *w = &words[bit_idx >> 6];
    uint64_t mask = UINT64_C(1) << (bit_idx & 63);
    if ((*w & mask) != 0) {
        return false;
    }

    *w |= mask;
    bm->bits_set++;
    return true;
}


static inline size_t
gc_mark_bitmap_bytes_used(const MarkBitmap *bm)
{
    return bm->chunks.len * MB_CHUNK_WORDS * sizeof(uint64_t) + bm->entries_cap * sizeof(MarkDirEntry);
}


typedef struct {
    int64_t stw1_enter_ns;
    int64_t stw1_roots_ns;
    int64_t stw1_exit_ns;
    int64_t mark_ns;
    int64_t stw2_enter_ns;
    int64_t stw2_sweep_ns;
    int64_t stw2_exit_ns;

    int64_t global_roots_pinned;
    int64_t stack_roots_pinned;
    int64_t stack_priv_roots_skipped;
    int64_t visited;
    int64_t max_frontier;
    int64_t edges_seen;
    int64_t skipped_untracked;
    int64_t skipped_marked;
    int64_t pins;
    int64_t locks_taken;
    int64_t type_locks_taken;
    int64_t lockfree_nodes;
    int64_t skipped_set;
    int64_t skipped_foreign;
    int64_t skipped_frame_gen;
    int64_t qsbr_reports;
    int64_t stw_yields;

    // Optional STW #2 read-only sweep verification metrics.
    int64_t sweep_pages;
    int64_t sweep_tracked;
    int64_t sweep_marked;
    int64_t sweep_frozen;
    int64_t sweep_residue;
    int64_t sweep_abandoned_segments;
    int64_t sweep_residue_by_class[TC_COUNT];
} ConcurrentMarkStats;


typedef struct {
    PyInterpreterState *interp;
    KnownTypes kt;
    MarkBitmap bitmap;
    PyObjVec worklist;
    ConcurrentMarkStats st;
    bool oom;
} ConcurrentMarker;

bool
gc_marker_init(ConcurrentMarker *m, PyInterpreterState *interp, const KnownTypes *kt);

void
gc_marker_free(ConcurrentMarker *m);

static inline bool
gc_marker_failed(const ConcurrentMarker *m)
{
    return m->oom || m->bitmap.oom;
}

void
gc_marker_snapshot_roots_stw(ConcurrentMarker *m);

void
gc_marker_drain_concurrent(ConcurrentMarker *m, long batch_qsbr);

void
gc_marker_verify_sweep_stw(ConcurrentMarker *m);


// === Layer 2: Flat-Table Trial-Deletion Verify & Concurrent Reclaim (gc_verify.c) ===


typedef struct {
    PyObject *wr;  // strong ref
    PyObject *cb;  // strong ref (stolen from wr->wr_callback)
} WeakrefCallbackItem;

VEC_DEFINE(WrCbVec, WeakrefCallbackItem, wrcb_vec)


typedef struct {
    PyObjVec delete_now;      // pinned (+1), weakrefs cleared, deferred stripped
    PyObjVec to_finalize;     // subset of finalized_set whose tp_finalize must run
    PyObjVec finalized_set;   // pinned (+1), _PyGC_BITS_FINALIZED set on to_finalize
    PyObjVec live_unpins;     // candidates to Py_DECREF outside STW (when pin_offset == 1)
    WrCbVec wr_cbs;           // live weakref callbacks to invoke outside STW
    int64_t uncollectable;
    int64_t deferred_stripped;
    int64_t brc_queued_skipped;
    int64_t resurrected;
    bool oom;
} VerifyOutcome;

void
gc_verify_outcome_free(VerifyOutcome *vo);

bool
gc_finish_stack_priv_roots_stw(PyInterpreterState *interp, MarkBitmap *bitmap, const KnownTypes *kt);

VerifyOutcome
gc_verify_candidates_stw(
    PyInterpreterState *interp,
    const PyObjVec *candidates,
    Py_ssize_t pin_offset,
    bool allow_finalize,
    bool from_finalized
);

void
gc_run_weakref_callbacks_concurrent(WrCbVec *wr_cbs);

void
gc_delete_garbage_concurrent(PyObjVec *objs);
