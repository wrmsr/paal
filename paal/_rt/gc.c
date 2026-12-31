// Concurrent cycle collector core: type classification, mimalloc page/freelist sweeping, and the Layer 2
// `gc_collect` coordinator.
//
// Strictly orthogonal to the JIT runtime: self-registers `gc_*` functions via `RT_METHOD`, holds zero global PyObject
// state, adds zero `RT_HELPER` entries, and is consumed only by the walled-off `paal/gc` subpackage.

#include "gc.h"

#include <stdatomic.h>

#include "raii.h"
#include "registry.h"

#include "internal/pycore_ceval.h"
#include "internal/pycore_gc.h"
#include "internal/pycore_interp_structs.h"
#include "internal/pycore_object.h"
#include "internal/pycore_runtime.h"
#include "internal/pycore_tstate.h"


// === === === //


// === Shared container helpers ===


void
gc_page_blocks_map_clear_deep(PageBlocksMap *m)
{
    for (size_t i = 0; i < m->cap; i++) {
        if (m->states[i] == HTAB_OCCUPIED) {
            block_vec_free(&m->vals[i]);
        }
    }

    page_blocks_map_clear(m);
}


void
gc_page_blocks_map_free_deep(PageBlocksMap *m)
{
    for (size_t i = 0; i < m->cap; i++) {
        if (m->states[i] == HTAB_OCCUPIED) {
            block_vec_free(&m->vals[i]);
        }
    }

    page_blocks_map_free(m);
}


// === Type classification for concurrency-safe traversal census ===


const char *const GC_TYPE_CLASS_NAMES[TC_COUNT] = {
    "immutable_safe",
    "locked_safe",
    "priv_writer",
    "frame_gen",
    "foreign",
};


KnownTypes
gc_init_known_types(PyObject *sample_user_type, PyObject *deque_type_obj)
{
    KnownTypes kt = {0};
    if (sample_user_type != NULL && PyType_Check(sample_user_type)) {
        kt.subtype_trav = ((PyTypeObject *)sample_user_type)->tp_traverse;
    }

    kt.list_trav = PyList_Type.tp_traverse;
    kt.set_trav = PySet_Type.tp_traverse;
    kt.dict_trav = PyDict_Type.tp_traverse;
    kt.tuple_trav = PyTuple_Type.tp_traverse;
    kt.func_trav = PyFunction_Type.tp_traverse;
    kt.cell_trav = PyCell_Type.tp_traverse;
    kt.method_trav = PyMethod_Type.tp_traverse;
    kt.module_trav = PyModule_Type.tp_traverse;
    kt.type_trav = PyType_Type.tp_traverse;
    kt.frame_trav = PyFrame_Type.tp_traverse;
    kt.gen_trav = PyGen_Type.tp_traverse;
    kt.coro_trav = PyCoro_Type.tp_traverse;
    kt.agen_trav = PyAsyncGen_Type.tp_traverse;

    if (deque_type_obj != NULL && PyType_Check(deque_type_obj)) {
        kt.deque_type = (PyTypeObject *)deque_type_obj;
        kt.deque_trav = kt.deque_type->tp_traverse;
    }

    return kt;
}


TypeClass
gc_classify_type(PyTypeObject *tp, const KnownTypes *kt)
{
    if (
        tp == &PyTuple_Type ||
        tp == &PyFrozenDict_Type ||
        tp == &PyFrozenSet_Type ||
        tp == &PyMethod_Type ||
        tp == &PyCode_Type ||
        tp == &PySlice_Type
    ) {
        return TC_IMMUTABLE_SAFE;
    }

    if (tp == &PyList_Type || tp == &PySet_Type || (tp->tp_flags & Py_TPFLAGS_LIST_SUBCLASS) != 0) {
        return TC_PRIV_WRITER;
    }

    if (
        tp == &PyDict_Type ||
        tp == &PyCell_Type ||
        tp == &PyFunction_Type ||
        tp == &PyModule_Type ||
        tp == &PyType_Type ||
        tp == &PyProperty_Type ||
        tp == &PyClassMethod_Type ||
        tp == &PyStaticMethod_Type ||
        tp == &PySuper_Type ||
        (kt->deque_type != NULL && tp == kt->deque_type)
    ) {
        return TC_LOCKED_SAFE;
    }

    if (
        tp == &PyFrame_Type ||
        tp == &PyGen_Type ||
        tp == &PyCoro_Type ||
        tp == &PyAsyncGen_Type
    ) {
        return TC_FRAME_GEN;
    }

    traverseproc tr = tp->tp_traverse;
    if (tr == NULL) {
        return TC_IMMUTABLE_SAFE;
    }

    if (kt->subtype_trav != NULL && tr == kt->subtype_trav) {
        // Check if this heap subtype inherits from a known unsafe base (list/set/gen) vs object/dict/tuple.
        if (PyType_IsSubtype(tp, &PyList_Type) || PyType_IsSubtype(tp, &PySet_Type)) {
            return TC_PRIV_WRITER;
        }
        return TC_LOCKED_SAFE;
    }

    if (tr == kt->tuple_trav || tr == kt->method_trav) {
        return TC_IMMUTABLE_SAFE;
    }

    if (tr == kt->list_trav || tr == kt->set_trav) {
        return TC_PRIV_WRITER;
    }

    if (
        tr == kt->dict_trav ||
        tr == kt->cell_trav ||
        tr == kt->func_trav ||
        tr == kt->module_trav ||
        tr == kt->type_trav ||
        (kt->deque_trav != NULL && tr == kt->deque_trav)
    ) {
        return TC_LOCKED_SAFE;
    }

    if (tr == kt->frame_trav || tr == kt->gen_trav || tr == kt->coro_trav || tr == kt->agen_trav) {
        return TC_FRAME_GEN;
    }

    return TC_FOREIGN;
}


// === Mimalloc freelist & page-sweep primitives (STW only) ===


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
) {
    const uintptr_t *keys = NULL;

#if (MI_ENCODE_FREELIST || MI_PADDING)
    keys = page->keys;
#endif

    mi_block_t *blk = head;
    while (blk != NULL) {
        (*steps)++;

        const uint8_t *bp = (const uint8_t *)blk;
        if (bp >= start) {
            size_t diff = (size_t)(bp - start);
            size_t idx = diff / bsize;
            if (idx < cap) {
                uint64_t mask = UINT64_C(1) << (idx & 63);
                if ((free_bits->data[idx >> 6] & mask) == 0) {
                    free_bits->data[idx >> 6] |= mask;
                    (*marked_free)++;
                }
            }
        }

        blk = mi_block_nextx(page, blk, keys);
    }
}



void
gc_sweep_page_unmarked_stw(
    mi_page_t *page,
    size_t obj_offset,
    const BlockVec *delayed_blocks,
    U64Vec *free_bits,
    SweepBlockFn inspect_block,
    void *ctx
) {
    uint16_t cap = page->capacity;
    if (cap == 0 || page->page_start == NULL || page->block_size == 0) {
        return;
    }

    const uint8_t *start = page->page_start;
    const size_t bsize = page->block_size;
    mi_block_t *tf = mi_page_thread_free(page);
    const bool has_delayed = (delayed_blocks != NULL && delayed_blocks->len > 0);

    if (page->used == 0 && tf == NULL && !has_delayed) {
        return;
    }

    if (
        page->used == cap &&
        page->free == NULL &&
        page->local_free == NULL &&
        tf == NULL &&
        !has_delayed
    ) {
        for (uint16_t i = 0; i < cap; i++) {
            inspect_block(start + (size_t)i * bsize, obj_offset, ctx);
        }

        return;
    }

    const size_t nwords = ((size_t)cap + 63) / 64;
    if (!u64_vec_resize(free_bits, nwords)) {
        return;
    }

    memset(free_bits->data, 0, nwords * sizeof(uint64_t));
    if ((cap & 63) != 0) {
        free_bits->data[nwords - 1] = ~UINT64_C(0) << (cap & 63);
    }

    int64_t steps = 0;
    int64_t mfree = 0;
    gc_mark_freelist_chain(page, page->free, start, bsize, cap, free_bits, &steps, &mfree);
    gc_mark_freelist_chain(page, page->local_free, start, bsize, cap, free_bits, &steps, &mfree);
    gc_mark_freelist_chain(page, tf, start, bsize, cap, free_bits, &steps, &mfree);

    if (has_delayed) {
        for (size_t di = 0; di < delayed_blocks->len; di++) {
            const uint8_t *bp = (const uint8_t *)(delayed_blocks->data[di]);
            if (bp >= start) {
                size_t idx = (size_t)(bp - start) / bsize;
                if (idx < cap) {
                    free_bits->data[idx >> 6] |= (UINT64_C(1) << (idx & 63));
                }
            }
        }
    }

    for (size_t w = 0; w < nwords; w++) {
        uint64_t live_mask = ~free_bits->data[w];
        while (live_mask != 0) {
            unsigned bit = (unsigned)(__builtin_ctzll(live_mask));
            live_mask &= (live_mask - 1);
            size_t idx = (w << 6) + bit;
            inspect_block(start + idx * bsize, obj_offset, ctx);
        }
    }
}


// === Layer 2: Short-STW Active-Heap Sweep, Fallback & `gc_collect` ===


typedef struct {
    const MarkBitmap *bitmap;
    PyObjVec *residue_out;
    int64_t *tracked_out;
    int64_t *marked_out;
    int64_t *frozen_out;
    uint64_t cache_key;
    const uint64_t *cache_words;
    bool oom;
} SweepActiveCtx;


static void
sweep_active_inspect_cb(const uint8_t *blk_ptr, size_t obj_offset, void *ctx_ptr)
{
    SweepActiveCtx *ctx = (SweepActiveCtx *)ctx_ptr;
    PyObject *op = (PyObject *)((uint8_t *)(blk_ptr + obj_offset));
    uint8_t gc_bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
    if ((gc_bits & _PyGC_BITS_TRACKED) == 0) {
        return;
    }

    (*ctx->tracked_out)++;
    if (gc_mark_bitmap_test_cached(ctx->bitmap, op, &ctx->cache_key, &ctx->cache_words)) {
        (*ctx->marked_out)++;
        return;
    }

    if ((gc_bits & _PyGC_BITS_FROZEN) != 0) {
        (*ctx->frozen_out)++;
        return;
    }

    if (!pyobj_vec_push(ctx->residue_out, op)) {
        ctx->oom = true;
    }
}


static bool
sweep_unmarked_active_heaps_stw(
    PyInterpreterState *interp,
    const MarkBitmap *bitmap,
    PyObjVec *residue_out,
    int64_t *tracked_out,
    int64_t *marked_out,
    int64_t *frozen_out,
    bool sweep_abandoned_os_list
) {
    AUTO_VEC(U64Vec, u64_vec) free_bits = {0};
    __attribute__((cleanup(gc_page_blocks_map_free_deep))) PageBlocksMap delayed_by_page = {0};
    SweepActiveCtx ctx = {
        bitmap,
        residue_out,
        tracked_out,
        marked_out,
        frozen_out,
        MB_EMPTY_KEY,
        NULL,
        false,
    };

    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;
        if (!ts->mimalloc.initialized) {
            continue;
        }

        for (int hid = _Py_MIMALLOC_HEAP_GC; hid <= _Py_MIMALLOC_HEAP_GC_PRE; hid++) {
            mi_heap_t *heap = &ts->mimalloc.heaps[hid];
            const size_t obj_offset = (hid == _Py_MIMALLOC_HEAP_GC_PRE) ? (2 * sizeof(PyObject *)) : 0;

            gc_page_blocks_map_clear_deep(&delayed_by_page);
            mi_block_t *dblk = mi_atomic_load_relaxed(&heap->thread_delayed_free);

            while (dblk != NULL) {
                mi_page_t *dp = _mi_ptr_page(dblk);
                if (dp != NULL) {
                    BlockVec *bv = page_blocks_map_get_or_insert(&delayed_by_page, dp, NULL);
                    if (bv == NULL || !block_vec_push(bv, dblk)) {
                        ctx.oom = true;
                    }
                }

                dblk = mi_block_nextx(heap, dblk, heap->keys);
            }

            for (size_t bin = 0; bin <= MI_BIN_FULL; bin++) {
                for (mi_page_t *page = heap->pages[bin].first; page != NULL; page = page->next) {
                    const BlockVec *delayed = page_blocks_map_find(&delayed_by_page, page);
                    gc_sweep_page_unmarked_stw(page, obj_offset, delayed, &free_bits, sweep_active_inspect_cb, &ctx);
                }
            }
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    // Walk OS-allocated abandoned segments directly inside STW #2 (public fields on `mi_subproc_t`, zero hidden
    // symbols, zero cross-STW `Py_INCREF`). Abandoned pages have `MI_NEVER_DELAYED_FREE`, so no delayed-free list.
    if (sweep_abandoned_os_list && interp->mimalloc.subproc != NULL) {
        mi_subproc_t *subproc = interp->mimalloc.subproc;
        for (mi_segment_t *seg = subproc->abandoned_os_list; seg != NULL; seg = seg->abandoned_os_next) {
            if (seg->slice_entries == 0) {
                continue;
            }

            mi_slice_t *slice = &seg->slices[0];
            const mi_slice_t *end = &seg->slices[seg->slice_entries];
            if (slice->slice_count == 0) {
                continue;
            }

            slice += slice->slice_count;  // skip segment-info slices (matches `mi_slices_start_iterate`)

            while (slice < end) {
                if (slice->block_size > 0) {
                    mi_page_t *page = mi_slice_to_page(slice);
                    if (
                        page->heap_tag == _Py_MIMALLOC_HEAP_GC ||
                        page->heap_tag == _Py_MIMALLOC_HEAP_GC_PRE
                    ) {
                        const size_t obj_offset =
                            (page->heap_tag == _Py_MIMALLOC_HEAP_GC_PRE) ? (2 * sizeof(PyObject *)) : 0;
                        gc_sweep_page_unmarked_stw(page, obj_offset, NULL, &free_bits, sweep_active_inspect_cb, &ctx);
                    }
                }

                if (slice->slice_count == 0) {
                    break;
                }

                slice += slice->slice_count;
            }
        }
    }

    return !ctx.oom;
}


static bool
run_stock_gc_collect_fallback(int64_t *collected_out, int64_t *elapsed_ns_out)
{
    int64_t t0 = gc_now_ns();

    PyObject *gc_mod = PyImport_ImportModule("gc");
    if (gc_mod == NULL) {
        return false;
    }

    PyObject *res = PyObject_CallMethod(gc_mod, "collect", "i", 2);
    Py_DECREF(gc_mod);
    if (res == NULL) {
        return false;
    }

    long long n = PyLong_AsLongLong(res);
    Py_DECREF(res);
    if (n == -1 && PyErr_Occurred()) {
        return false;
    }

    *collected_out = (int64_t)n;
    *elapsed_ns_out = gc_now_ns() - t0;
    return true;
}


typedef enum {
    ABANDONED_FALLBACK = 0,
    ABANDONED_ACTIVE_ONLY = 1,
    ABANDONED_FORCE_FALLBACK = 2,
} AbandonedMode;


static _Atomic bool g_collect_in_progress = false;


typedef struct {
    bool acquired;
} CollectGuard;


static CollectGuard
collect_guard_enter(void)
{
    bool expected = false;
    bool ok = atomic_compare_exchange_strong_explicit(
        &g_collect_in_progress,
        &expected,
        true,
        memory_order_acq_rel,
        memory_order_acquire
    );

    return (CollectGuard){ok};
}


static void
collect_guard_cleanup(CollectGuard *g)
{
    if (g->acquired) {
        atomic_store_explicit(&g_collect_in_progress, false, memory_order_release);
        g->acquired = false;
    }
}


static void
read_abandoned_counts(
    PyInterpreterState *interp,
    int64_t *abandoned_segments,
    int64_t *abandoned_os_list_segments
) {
    if (interp->mimalloc.subproc != NULL) {
        *abandoned_segments = (int64_t)(mi_atomic_load_relaxed(&interp->mimalloc.subproc->abandoned_count));
        *abandoned_os_list_segments =
            (int64_t)(mi_atomic_load_relaxed(&interp->mimalloc.subproc->abandoned_os_list_count));
    }
    else {
        *abandoned_segments = 0;
        *abandoned_os_list_segments = 0;
    }
}


static PyObject *
py_gc_collect(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 4) {
        PyErr_SetString(
            PyExc_TypeError,
            "gc_collect(sample_user_type=None, deque_type=None, batch_qsbr=64, abandoned_mode=0)"
        );
        return NULL;
    }

    PyObject *sample_user_type = (nargs >= 1 && args[0] != Py_None) ? args[0] : NULL;
    PyObject *deque_type = (nargs >= 2 && args[1] != Py_None) ? args[1] : NULL;

    long batch_qsbr = 64;
    if (nargs >= 3) {
        batch_qsbr = PyLong_AsLong(args[2]);
        if (batch_qsbr == -1 && PyErr_Occurred()) {
            return NULL;
        }

        if (batch_qsbr < 1) {
            batch_qsbr = 1;
        }
    }

    long abandoned_mode = ABANDONED_FALLBACK;
    if (nargs >= 4) {
        abandoned_mode = PyLong_AsLong(args[3]);
        if (abandoned_mode == -1 && PyErr_Occurred()) {
            return NULL;
        }

        if (abandoned_mode < ABANDONED_FALLBACK || abandoned_mode > ABANDONED_FORCE_FALLBACK) {
            PyErr_SetString(
                PyExc_ValueError,
                "abandoned_mode must be 0 (fallback), 1 (active_only), or 2 (force_fallback)"
            );
            return NULL;
        }
    }

    __attribute__((cleanup(collect_guard_cleanup))) CollectGuard guard = collect_guard_enter();
    if (!guard.acquired) {
        PyObject *out = PyDict_New();
        PyObject *timings = PyDict_New();
        PyObject *stats = PyDict_New();
        if (!out || !timings || !stats) {
            Py_XDECREF(out);
            Py_XDECREF(timings);
            Py_XDECREF(stats);
            return NULL;
        }

        bool ok = true;
        ok = ok && gc_dict_set_i64(out, "collected", 0) == 0;
        ok = ok && gc_dict_set_i64(out, "uncollectable", 0) == 0;
        ok = ok && gc_dict_set_i64(out, "finalizers_run", 0) == 0;
        ok = ok && gc_dict_set_i64(out, "resurrected", 0) == 0;
        ok = ok && gc_dict_set_i64(out, "weakref_callbacks_run", 0) == 0;
        ok = ok && gc_dict_set_i64(out, "used_abandoned_path", 0) == 0;
        ok = ok && gc_dict_set_i64(out, "reentrant_skipped", 1) == 0;
        ok = ok && gc_dict_set_steal(out, "timings", timings) == 0;
        ok = ok && gc_dict_set_steal(out, "stats", stats) == 0;

        if (!ok) {
            Py_DECREF(out);
            return NULL;
        }

        return out;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();

    int64_t collected = 0;
    int64_t uncollectable = 0;
    int64_t finalizers_run = 0;
    int64_t resurrected = 0;
    int64_t wr_callbacks_run = 0;
    int64_t used_abandoned_path = 0;
    int64_t used_stock_fallback = 0;

    int64_t stw2_enter_ns = 0;
    int64_t stw2_sweep_ns = 0;
    int64_t stw2_verify_ns = 0;
    int64_t stw2_exit_ns = 0;
    int64_t reclaim_ns = 0;
    int64_t finalize_ns = 0;
    int64_t stw3_enter_ns = 0;
    int64_t stw3_verify_ns = 0;
    int64_t stw3_exit_ns = 0;

    int64_t sweep_tracked = 0;
    int64_t sweep_marked = 0;
    int64_t sweep_frozen = 0;
    int64_t sweep_residue = 0;
    int64_t abandoned_segments = 0;
    int64_t abandoned_os_list_segments = 0;
    int64_t abandoned_arena_skipped = 0;
    int64_t deferred_stripped = 0;
    int64_t brc_queued_skipped = 0;

    read_abandoned_counts(interp, &abandoned_segments, &abandoned_os_list_segments);
    bool early_fallback =
        (abandoned_mode == ABANDONED_FORCE_FALLBACK) ||
        (abandoned_mode == ABANDONED_FALLBACK && abandoned_segments > abandoned_os_list_segments);

    ConcurrentMarkStats mst = {0};
    int64_t bitmap_bytes = 0;

    if (early_fallback) {
        // Arena-backed abandoned segments cannot be walked inside our single STW #2 without hidden CPython
        // symbols, and pinning live unmarked objects across `PyUnstable_GC_VisitObjects`'s STW release violates
        // CPython 3.15t's unique-owner unlocked-resize invariant (`ensure_shared_on_resize`). Delegate cleanly to
        // stock `gc.collect(2)` without paying for Phase 1 concurrent marking.
        used_abandoned_path = 1;
        used_stock_fallback = 1;

        if (!run_stock_gc_collect_fallback(&collected, &stw2_sweep_ns)) {
            return NULL;
        }
    }
    else {
        KnownTypes kt = gc_init_known_types(sample_user_type, deque_type);

        // Phase 1: STW #1 root snapshot + concurrent LIFO DFS mark.
        __attribute__((cleanup(gc_marker_free))) ConcurrentMarker marker = {0};
        if (!gc_marker_init(&marker, interp, &kt)) {
            return PyErr_NoMemory();
        }

        gc_marker_snapshot_roots_stw(&marker);
        gc_marker_drain_concurrent(&marker, batch_qsbr);
        if (gc_marker_failed(&marker)) {
            return PyErr_NoMemory();
        }

        mst = marker.st;
        bitmap_bytes = (int64_t)(gc_mark_bitmap_bytes_used(&marker.bitmap));

        // Phase 2: Single STW #2 heap sweep + flat-table trial-deletion verification (zero cross-STW Py_INCREF).
        __attribute__((cleanup(gc_verify_outcome_free))) VerifyOutcome vo = {0};
        AUTO_VEC(PyObjVec, pyobj_vec) residue = {0};
        if (!pyobj_vec_reserve(&residue, 16384)) {
            return PyErr_NoMemory();
        }

        bool late_fallback = false;
        bool stw2_oom = false;

        int64_t t0 = gc_now_ns();
        _PyEval_StopTheWorld(interp);
        int64_t t1 = gc_now_ns();
        stw2_enter_ns = t1 - t0;

        // Re-check abandoned counts inside STW #2 in case a thread exited during Phase 1 concurrent mark.
        read_abandoned_counts(interp, &abandoned_segments, &abandoned_os_list_segments);
        int64_t arena_abandoned =
            (abandoned_segments > abandoned_os_list_segments)
                ? (abandoned_segments - abandoned_os_list_segments)
                : 0;

        if (abandoned_mode == ABANDONED_FALLBACK && arena_abandoned > 0) {
            int64_t tx = gc_now_ns();
            _PyEval_StartTheWorld(interp);
            stw2_exit_ns = gc_now_ns() - tx;
            late_fallback = true;
        }
        else {
            if (marker.st.stack_priv_roots_skipped > 0) {
                if (!gc_finish_stack_priv_roots_stw(interp, &marker.bitmap, &kt)) {
                    stw2_oom = true;
                }
            }

            bool walk_os_list = (abandoned_os_list_segments > 0);
            if (walk_os_list) {
                used_abandoned_path = 1;
            }

            if (arena_abandoned > 0) {
                // `ABANDONED_ACTIVE_ONLY`: conservatively skip arena-backed abandoned segments. Any active-heap
                // object referenced from an unvisited abandoned segment keeps `gc_refs >= 1` and is spared.
                abandoned_arena_skipped = arena_abandoned;
            }

            if (
                !stw2_oom &&
                !sweep_unmarked_active_heaps_stw(
                    interp,
                    &marker.bitmap,
                    &residue,
                    &sweep_tracked,
                    &sweep_marked,
                    &sweep_frozen,
                    walk_os_list
                )
            ) {
                stw2_oom = true;
            }

            sweep_residue = (int64_t)(residue.len);
            int64_t t2 = gc_now_ns();
            stw2_sweep_ns = t2 - t1;

            if (!stw2_oom) {
                vo = gc_verify_candidates_stw(interp, &residue, 0, true, false);
                if (vo.oom) {
                    stw2_oom = true;
                }
            }

            int64_t t3 = gc_now_ns();
            stw2_verify_ns = t3 - t2;

            _PyEval_StartTheWorld(interp);
            stw2_exit_ns = gc_now_ns() - t3;
        }

        if (stw2_oom) {
            return PyErr_NoMemory();
        }

        if (late_fallback) {
            used_abandoned_path = 1;
            used_stock_fallback = 1;

            int64_t stock_ns = 0;
            if (!run_stock_gc_collect_fallback(&collected, &stock_ns)) {
                return NULL;
            }

            stw2_sweep_ns += stock_ns;
        }
        else {
            uncollectable += vo.uncollectable;
            deferred_stripped += vo.deferred_stripped;
            brc_queued_skipped += vo.brc_queued_skipped;

            // Phase 3: Outside STW - fire weakref callbacks and reclaim `delete_now`.
            int64_t tr0 = gc_now_ns();
            for (size_t i = 0; i < vo.live_unpins.len; i++) {
                Py_DECREF(vo.live_unpins.data[i]);
            }
            pyobj_vec_clear(&vo.live_unpins);

            wr_callbacks_run += (int64_t)(vo.wr_cbs.len);
            gc_run_weakref_callbacks_concurrent(&vo.wr_cbs);

            collected += (int64_t)(vo.delete_now.len);
            gc_delete_garbage_concurrent(&vo.delete_now);
            reclaim_ns = gc_now_ns() - tr0;

            // Phase 4 (Option a): If any unreachable objects had un-invoked `tp_finalize`, run them outside STW,
            // then run a tiny STW #3 re-verify over ONLY `finalized_set` (zero heap scan) to reclaim
            // non-resurrected objects in one call.
            if (vo.finalized_set.len > 0) {
                int64_t tf0 = gc_now_ns();
                for (size_t i = 0; i < vo.to_finalize.len; i++) {
                    PyObject *op = vo.to_finalize.data[i];
                    destructor fin = Py_TYPE(op)->tp_finalize;
                    if (fin != NULL) {
                        fin(op);
                        if (PyErr_Occurred()) {
                            PyErr_WriteUnraisable(op);
                        }
                        finalizers_run++;
                    }
                }

                pyobj_vec_clear(&vo.to_finalize);
                finalize_ns = gc_now_ns() - tf0;

                int64_t t3_0 = gc_now_ns();
                _PyEval_StopTheWorld(interp);
                int64_t t3_1 = gc_now_ns();
                stw3_enter_ns = t3_1 - t3_0;

                __attribute__((cleanup(gc_verify_outcome_free))) VerifyOutcome vo3 = gc_verify_candidates_stw(
                    interp,
                    &vo.finalized_set,
                    1,
                    false,
                    true
                );

                int64_t t3_2 = gc_now_ns();
                stw3_verify_ns = t3_2 - t3_1;

                _PyEval_StartTheWorld(interp);
                stw3_exit_ns = gc_now_ns() - t3_2;

                if (vo3.oom) {
                    for (size_t i = 0; i < vo.finalized_set.len; i++) {
                        Py_DECREF(vo.finalized_set.data[i]);
                    }
                    return PyErr_NoMemory();
                }

                resurrected += vo3.resurrected;
                uncollectable += vo3.uncollectable;
                deferred_stripped += vo3.deferred_stripped;
                brc_queued_skipped += vo3.brc_queued_skipped;

                int64_t tr3_0 = gc_now_ns();
                wr_callbacks_run += (int64_t)(vo3.wr_cbs.len);
                gc_run_weakref_callbacks_concurrent(&vo3.wr_cbs);

                for (size_t i = 0; i < vo3.live_unpins.len; i++) {
                    Py_DECREF(vo3.live_unpins.data[i]);
                }
                pyobj_vec_clear(&vo3.live_unpins);

                collected += (int64_t)(vo3.delete_now.len);
                gc_delete_garbage_concurrent(&vo3.delete_now);
                reclaim_ns += (gc_now_ns() - tr3_0);
            }
        }
    }

    // Report quiescence after reclamation work.
    _PyThreadStateImpl *cur_ts = (_PyThreadStateImpl *)(PyThreadState_Get());
    if (cur_ts->qsbr != NULL) {
        _Py_qsbr_quiescent_state(cur_ts->qsbr);
    }

    PyObject *out = PyDict_New();
    PyObject *timings = PyDict_New();
    PyObject *stats = PyDict_New();
    if (!out || !timings || !stats) {
        Py_XDECREF(out);
        Py_XDECREF(timings);
        Py_XDECREF(stats);
        return NULL;
    }

    bool ok = true;
    ok = ok && gc_dict_set_i64(out, "collected", collected) == 0;
    ok = ok && gc_dict_set_i64(out, "uncollectable", uncollectable) == 0;
    ok = ok && gc_dict_set_i64(out, "finalizers_run", finalizers_run) == 0;
    ok = ok && gc_dict_set_i64(out, "resurrected", resurrected) == 0;
    ok = ok && gc_dict_set_i64(out, "weakref_callbacks_run", wr_callbacks_run) == 0;
    ok = ok && gc_dict_set_i64(out, "used_abandoned_path", used_abandoned_path) == 0;
    ok = ok && gc_dict_set_i64(out, "reentrant_skipped", 0) == 0;

    ok = ok && gc_dict_set_i64(timings, "stw1_enter_ns", mst.stw1_enter_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw1_roots_ns", mst.stw1_roots_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw1_exit_ns", mst.stw1_exit_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "mark_ns", mst.mark_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw2_enter_ns", stw2_enter_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw2_sweep_ns", stw2_sweep_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw2_verify_ns", stw2_verify_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw2_exit_ns", stw2_exit_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "reclaim_ns", reclaim_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "finalize_ns", finalize_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw3_enter_ns", stw3_enter_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw3_verify_ns", stw3_verify_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw3_exit_ns", stw3_exit_ns) == 0;

    ok = ok && gc_dict_set_i64(stats, "visited", mst.visited) == 0;
    ok = ok && gc_dict_set_i64(stats, "max_frontier", mst.max_frontier) == 0;
    ok = ok && gc_dict_set_i64(stats, "sweep_tracked", sweep_tracked) == 0;
    ok = ok && gc_dict_set_i64(stats, "sweep_marked", sweep_marked) == 0;
    ok = ok && gc_dict_set_i64(stats, "sweep_frozen", sweep_frozen) == 0;
    ok = ok && gc_dict_set_i64(stats, "sweep_residue", sweep_residue) == 0;
    ok = ok && gc_dict_set_i64(stats, "abandoned_segments", abandoned_segments) == 0;
    ok = ok && gc_dict_set_i64(stats, "abandoned_os_list_segments", abandoned_os_list_segments) == 0;
    ok = ok && gc_dict_set_i64(stats, "abandoned_arena_skipped", abandoned_arena_skipped) == 0;
    ok = ok && gc_dict_set_i64(stats, "used_stock_fallback", used_stock_fallback) == 0;
    ok = ok && gc_dict_set_i64(stats, "deferred_stripped", deferred_stripped) == 0;
    ok = ok && gc_dict_set_i64(stats, "brc_queued_skipped", brc_queued_skipped) == 0;
    ok = ok && gc_dict_set_i64(stats, "bitmap_bytes", bitmap_bytes) == 0;
    ok = ok && gc_dict_set_i64(stats, "qsbr_reports", mst.qsbr_reports) == 0;
    ok = ok && gc_dict_set_i64(stats, "stw_yields", mst.stw_yields) == 0;

    ok = ok && gc_dict_set_steal(out, "timings", timings) == 0;
    ok = ok && gc_dict_set_steal(out, "stats", stats) == 0;

    if (!ok) {
        Py_DECREF(out);
        return NULL;
    }

    return out;
}

RT_METHOD(
    gc_collect,
    py_gc_collect,
    METH_FASTCALL,
    PyDoc_STR("Layer 2 end-to-end concurrent cycle collection (concurrent mark + short-STW verify + concurrent reclaim).")
);
