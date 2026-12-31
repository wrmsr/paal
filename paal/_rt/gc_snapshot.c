// Stage 0 read-only STW GC telemetry: mimalloc heap walker, root-marking simulation, trial cycle deduction,
// `gc_measure_stw`, and `gc_snapshot`.

#include "gc.h"

#include "registry.h"

#include "internal/pycore_ceval.h"
#include "internal/pycore_gc.h"
#include "internal/pycore_interp_structs.h"
#include "internal/pycore_object.h"
#include "internal/pycore_runtime.h"
#include "internal/pycore_tstate.h"


// === === === //


// === Local container types ===


VEC_DEFINE(SizeVec, size_t, size_vec)
VEC_DEFINE(SizeVecVec, SizeVec, size_vec_vec)
HMAP_DEFINE(PyObjSsizeMap, PyObject *, Py_ssize_t, pyobj_ssize_map, htab_hash_ptr, HTAB_EQ_DIRECT)
HMAP_DEFINE(PyObjSizeMap, PyObject *, size_t, pyobj_size_map, htab_hash_ptr, HTAB_EQ_DIRECT)

typedef struct {
    int64_t count;
    int64_t edges;
} ForeignSummary;

HMAP_DEFINE(ForeignMap, char *, ForeignSummary, foreign_map, htab_hash_cstr, HTAB_EQ_CSTR)

typedef struct {
    const char *name;
    ForeignSummary summary;
} ForeignItem;

VEC_DEFINE(ForeignItemVec, ForeignItem, foreign_item_vec)


static void
size_vec_vec_free_deep(SizeVecVec *vv)
{
    for (size_t i = 0; i < vv->len; i++) {
        size_vec_free(&vv->data[i]);
    }

    size_vec_vec_free(vv);
}



static void
foreign_map_free_deep(ForeignMap *m)
{
    for (size_t i = 0; i < m->cap; i++) {
        if (m->states[i] == HTAB_OCCUPIED) {
            free(m->keys[i]);
        }
    }

    foreign_map_free(m);
}


static ForeignSummary *
foreign_map_get_or_insert_name(ForeignMap *m, const char *name)
{
    ForeignSummary *existing = foreign_map_find(m, (char *)name);
    if (existing != NULL) {
        return existing;
    }

    size_t n = strlen(name) + 1;
    char *copy = (char *)malloc(n);
    if (copy == NULL) {
        return NULL;
    }

    memcpy(copy, name, n);

    bool inserted = false;
    ForeignSummary *val = foreign_map_get_or_insert(m, copy, &inserted);
    if (val == NULL || !inserted) {
        free(copy);
    }

    return val;
}


// === Read-only mimalloc heap walker (STW only) ===


typedef struct {
    int64_t freelist_walk_ns;
    int64_t block_scan_ns;
    int64_t pages_gc;
    int64_t pages_gc_pre;
    int64_t pages_all_live_fast;
    int64_t pages_all_free_skip;
    int64_t pages_bitmap_walk;
    int64_t total_capacity;
    int64_t total_live_blocks;
    int64_t total_free_blocks;
    int64_t free_list_steps;
    int64_t delayed_free_blocks;
    int64_t abandoned_segments;
    int64_t tracked_active;
    int64_t untracked_in_gc_heaps;
    int64_t frozen_count;
    int64_t deferred_count;
    int64_t gc_shared_bit_count;
    int64_t shared_zero;
    int64_t shared_init_nonzero;
    int64_t shared_maybe_weakref;
    int64_t shared_queued;
    int64_t shared_merged;
    int64_t immortal_tracked;
    int64_t bitmap_mismatch_pages;
} HeapWalkStats;


static void
walk_record_live_block(
    const uint8_t *blk_ptr,
    size_t obj_offset,
    PyObjVec *tracked_out,
    HeapWalkStats *st
) {
    st->total_live_blocks++;

    PyObject *op = (PyObject *)((uint8_t *)(blk_ptr + obj_offset));
    uint8_t gc_bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
    if ((gc_bits & _PyGC_BITS_TRACKED) == 0) {
        st->untracked_in_gc_heaps++;
        return;
    }

    st->tracked_active++;
    if (gc_bits & _PyGC_BITS_FROZEN) {
        st->frozen_count++;
    }
    if (gc_bits & _PyGC_BITS_DEFERRED) {
        st->deferred_count++;
    }
    if (gc_bits & _PyGC_BITS_SHARED) {
        st->gc_shared_bit_count++;
    }
    if (_Py_IsImmortal(op)) {
        st->immortal_tracked++;
    }

    Py_ssize_t sh = _Py_atomic_load_ssize_relaxed(&op->ob_ref_shared);
    if (sh == 0) {
        st->shared_zero++;
    }
    else {
        Py_ssize_t fl = sh & _Py_REF_SHARED_FLAG_MASK;
        if (fl == _Py_REF_SHARED_INIT) {
            st->shared_init_nonzero++;
        }
        else if (fl == _Py_REF_MAYBE_WEAKREF) {
            st->shared_maybe_weakref++;
        }
        else if (fl == _Py_REF_QUEUED) {
            st->shared_queued++;
        }
        else {
            st->shared_merged++;
        }
    }

    (void)pyobj_vec_push(tracked_out, op);
}


static void
walk_active_gc_heaps_stw(
    PyInterpreterState *interp,
    PyObjVec *tracked_out,
    HeapWalkStats *st
) {
    if (interp->mimalloc.subproc != NULL) {
        st->abandoned_segments = (int64_t)(mi_atomic_load_relaxed(&interp->mimalloc.subproc->abandoned_count));
    }

    AUTO_VEC(U64Vec, u64_vec) free_bits = {0};
    __attribute__((cleanup(gc_page_blocks_map_free_deep))) PageBlocksMap delayed_by_page = {0};

    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;
        if (!ts->mimalloc.initialized) {
            continue;
        }

        for (int hid = _Py_MIMALLOC_HEAP_GC; hid <= _Py_MIMALLOC_HEAP_GC_PRE; hid++) {
            mi_heap_t *heap = &ts->mimalloc.heaps[hid];
            const size_t obj_offset = (hid == _Py_MIMALLOC_HEAP_GC_PRE) ? (2 * sizeof(PyObject *)) : 0;

            // Collect thread_delayed_free blocks per page without mutating the heap.
            gc_page_blocks_map_clear_deep(&delayed_by_page);
            int64_t t_dl0 = gc_now_ns();
            mi_block_t *dblk = mi_atomic_load_relaxed(&heap->thread_delayed_free);

            while (dblk != NULL) {
                st->delayed_free_blocks++;
                st->free_list_steps++;

                mi_page_t *dp = _mi_ptr_page(dblk);
                if (dp != NULL) {
                    BlockVec *bv = page_blocks_map_get_or_insert(&delayed_by_page, dp, NULL);
                    if (bv != NULL) {
                        (void)block_vec_push(bv, dblk);
                    }
                }

                dblk = mi_block_nextx(heap, dblk, heap->keys);
            }

            st->freelist_walk_ns += (gc_now_ns() - t_dl0);

            for (size_t bin = 0; bin <= MI_BIN_FULL; bin++) {
                for (mi_page_t *page = heap->pages[bin].first; page != NULL; page = page->next) {
                    uint16_t cap = page->capacity;
                    if (cap == 0 || page->page_start == NULL || page->block_size == 0) {
                        continue;
                    }

                    if (hid == _Py_MIMALLOC_HEAP_GC) {
                        st->pages_gc++;
                    }
                    else {
                        st->pages_gc_pre++;
                    }
                    st->total_capacity += cap;

                    const uint8_t *start = page->page_start;
                    const size_t bsize = page->block_size;
                    mi_block_t *tf = mi_page_thread_free(page);
                    BlockVec *dl_vec = page_blocks_map_find(&delayed_by_page, page);
                    const bool has_delayed = (dl_vec != NULL && dl_vec->len > 0);

                    if (page->used == 0 && tf == NULL && !has_delayed) {
                        st->pages_all_free_skip++;
                        st->total_free_blocks += cap;
                        continue;
                    }

                    if (
                        page->used == cap &&
                        page->free == NULL &&
                        page->local_free == NULL &&
                        tf == NULL &&
                        !has_delayed
                    ) {
                        st->pages_all_live_fast++;

                        int64_t t_s0 = gc_now_ns();
                        for (uint16_t i = 0; i < cap; i++) {
                            walk_record_live_block(start + (size_t)i * bsize, obj_offset, tracked_out, st);
                        }
                        st->block_scan_ns += (gc_now_ns() - t_s0);

                        continue;
                    }

                    st->pages_bitmap_walk++;
                    int64_t t_f0 = gc_now_ns();
                    const size_t nwords = ((size_t)cap + 63) / 64;
                    if (!u64_vec_resize(&free_bits, nwords)) {
                        continue;
                    }

                    memset(free_bits.data, 0, nwords * sizeof(uint64_t));
                    if ((cap & 63) != 0) {
                        free_bits.data[nwords - 1] = ~UINT64_C(0) << (cap & 63);
                    }

                    int64_t marked_free = 0;
                    gc_mark_freelist_chain(
                        page,
                        page->free,
                        start,
                        bsize,
                        cap,
                        &free_bits,
                        &st->free_list_steps,
                        &marked_free
                    );
                    gc_mark_freelist_chain(
                        page,
                        page->local_free,
                        start,
                        bsize,
                        cap,
                        &free_bits,
                        &st->free_list_steps,
                        &marked_free
                    );
                    gc_mark_freelist_chain(
                        page,
                        tf,
                        start,
                        bsize,
                        cap,
                        &free_bits,
                        &st->free_list_steps,
                        &marked_free
                    );

                    if (has_delayed) {
                        for (size_t di = 0; di < dl_vec->len; di++) {
                            const uint8_t *bp = (const uint8_t *)(dl_vec->data[di]);
                            if (bp >= start) {
                                size_t idx = (size_t)(bp - start) / bsize;
                                if (idx < cap) {
                                    uint64_t mask = UINT64_C(1) << (idx & 63);
                                    if ((free_bits.data[idx >> 6] & mask) == 0) {
                                        free_bits.data[idx >> 6] |= mask;
                                        marked_free++;
                                    }
                                }
                            }
                        }
                    }

                    st->total_free_blocks += marked_free;
                    st->freelist_walk_ns += (gc_now_ns() - t_f0);

                    int64_t t_s0 = gc_now_ns();
                    int64_t page_live = 0;

                    for (size_t w = 0; w < nwords; w++) {
                        uint64_t live_mask = ~free_bits.data[w];
                        while (live_mask != 0) {
                            unsigned bit = (unsigned)(__builtin_ctzll(live_mask));
                            live_mask &= (live_mask - 1);
                            size_t idx = (w << 6) + bit;
                            walk_record_live_block(start + idx * bsize, obj_offset, tracked_out, st);
                            page_live++;
                        }
                    }

                    if (page_live + marked_free != (int64_t)cap) {
                        st->bitmap_mismatch_pages++;
                    }

                    st->block_scan_ns += (gc_now_ns() - t_s0);
                }
            }
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
}


// === Root marking simulation (read-only side set, STW only) ===


int
gc_probe_mark_visit_cb(PyObject *op, void *arg)
{
    if (op == NULL) {
        return 0;
    }

    MarkWork *mw = (MarkWork *)arg;
    mw->edges++;

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        return 0;
    }

    bool inserted = false;
    if (pyobj_set_insert(mw->visited, op, &inserted) && inserted) {
        (void)pyobj_vec_push(mw->queue, op);
    }

    return 0;
}


void
gc_probe_drain_mark_queue(MarkWork *mw)
{
    size_t head = 0;
    while (head < mw->queue->len) {
        PyObject *op = mw->queue->data[head++];
        traverseproc trav = Py_TYPE(op)->tp_traverse;
        if (trav != NULL) {
            trav(op, gc_probe_mark_visit_cb, mw);
        }
    }

    pyobj_vec_clear(mw->queue);
}


typedef struct {
    int64_t edges;
} EdgeCountArg;


static int
count_edge_cb(PyObject *op, void *arg)
{
    if (op != NULL) {
        ((EdgeCountArg *)arg)->edges++;
    }
    return 0;
}


typedef struct {
    int64_t frames;
    int64_t stack_slots;
    int64_t c_stack_refs;
    int64_t deferred_refs;
    int64_t null_sp_frames;
} StackScanStats;


static void
stack_roots_note_sr(
    _PyStackRef sr,
    PyObjVec *stack_roots,
    PyObjSsizeMap *deferred_counts,
    StackScanStats *sst
) {
    PyObject *obj = gc_stackref_to_obj_or_null(sr);
    if (obj == NULL) {
        return;
    }

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
    if (gc_stackref_is_deferred(sr) && (bits & _PyGC_BITS_DEFERRED) != 0) {
        sst->deferred_refs++;
        if (deferred_counts != NULL) {
            Py_ssize_t *cnt = pyobj_ssize_map_get_or_insert(deferred_counts, obj, NULL);
            if (cnt != NULL) {
                (*cnt) += 1;
            }
        }
    }

    if ((bits & _PyGC_BITS_TRACKED) != 0) {
        (void)pyobj_vec_push(stack_roots, obj);
    }
}


static void
collect_thread_stack_roots_stw(
    PyInterpreterState *interp,
    PyObjVec *stack_roots,
    PyObjSsizeMap *deferred_counts,
    StackScanStats *sst
) {
    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;

        for (_PyInterpreterFrame *f = t->current_frame; f != NULL; f = f->previous) {
            if (f->owner > FRAME_OWNED_BY_FRAME_OBJECT) {
                continue;
            }

            sst->frames++;
            if (f->stackpointer == NULL) {
                sst->null_sp_frames++;
                continue;
            }

            stack_roots_note_sr(f->f_funcobj, stack_roots, deferred_counts, sst);
            stack_roots_note_sr(f->f_executable, stack_roots, deferred_counts, sst);

            for (_PyStackRef *p = f->localsplus; p < f->stackpointer; p++) {
                sst->stack_slots++;
                stack_roots_note_sr(*p, stack_roots, deferred_counts, sst);
            }
        }

        for (_PyCStackRef *cr = ts->c_stack_refs; cr != NULL; cr = cr->next) {
            sst->c_stack_refs++;
            stack_roots_note_sr(cr->ref, stack_roots, deferred_counts, sst);
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
}


// === Read-only trial cycle deduction on unmarked residue (STW only) ===


typedef struct {
    int64_t verify_residue_ns;
    int64_t unreachable_total;
    int64_t unreachable_by_class[TC_COUNT];
    int64_t components_total;
    int64_t components_pure_priv;
    int64_t objects_in_pure_priv_components;
    bool skipped_deferred;
} CycleAnalysisResult;


typedef struct {
    PyObjSsizeMap *gc_refs;
} SubtractArg;


static int
subtract_ref_cb(PyObject *op, void *arg)
{
    if (op == NULL) {
        return 0;
    }

    SubtractArg *sa = (SubtractArg *)arg;
    Py_ssize_t *rc = pyobj_ssize_map_find(sa->gc_refs, op);
    if (rc != NULL) {
        (*rc) -= 1;
    }

    return 0;
}


typedef struct {
    PyObjSsizeMap *gc_refs;
    PyObjSet *reachable;
    PyObjVec *queue;
} ReachArg;


static int
reach_cb(PyObject *op, void *arg)
{
    if (op == NULL) {
        return 0;
    }

    ReachArg *ra = (ReachArg *)arg;
    if (pyobj_ssize_map_find(ra->gc_refs, op) != NULL) {
        bool inserted = false;
        if (pyobj_set_insert(ra->reachable, op, &inserted) && inserted) {
            (void)pyobj_vec_push(ra->queue, op);
        }
    }

    return 0;
}


typedef struct {
    const PyObjSizeMap *unreach_idx;
    SizeVecVec *adj;
    size_t src_idx;
} CompEdgeArg;


static int
comp_edge_cb(PyObject *op, void *arg)
{
    if (op == NULL) {
        return 0;
    }

    CompEdgeArg *ca = (CompEdgeArg *)arg;
    const size_t *dst = pyobj_size_map_find(ca->unreach_idx, op);
    if (dst != NULL && *dst != ca->src_idx) {
        (void)size_vec_push(&ca->adj->data[ca->src_idx], *dst);
        (void)size_vec_push(&ca->adj->data[*dst], ca->src_idx);
    }

    return 0;
}


static CycleAnalysisResult
analyze_residue_cycles_stw(
    PyInterpreterState *interp,
    const PyObjVec *residue,
    const PyObjSsizeMap *deferred_stack_counts,
    bool has_null_sp,
    const KnownTypes *kt
) {
    CycleAnalysisResult res = {0};
    res.skipped_deferred = has_null_sp;
    if (residue->len == 0) {
        return res;
    }

    int64_t t0 = gc_now_ns();

    AUTO_HMAP(PyObjSsizeMap, pyobj_ssize_map) gc_refs = {0};
    (void)pyobj_ssize_map_reserve(&gc_refs, residue->len * 2);

    for (size_t i = 0; i < residue->len; i++) {
        PyObject *op = residue->data[i];
        if (_Py_IsImmortal(op)) {
            continue;
        }

        uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
        if (has_null_sp && (bits & _PyGC_BITS_DEFERRED) != 0) {
            continue;
        }

        uint32_t local = _Py_atomic_load_uint32_relaxed(&op->ob_ref_local);
        Py_ssize_t shared = _Py_atomic_load_ssize_relaxed(&op->ob_ref_shared);
        Py_ssize_t rc = (Py_ssize_t)local + (shared >> _Py_REF_SHARED_SHIFT);
        if ((bits & _PyGC_BITS_DEFERRED) != 0) {
            rc -= _Py_REF_DEFERRED;
        }

        bool inserted = false;
        Py_ssize_t *slot = pyobj_ssize_map_get_or_insert(&gc_refs, op, &inserted);
        if (slot != NULL && inserted) {
            *slot = rc;
        }
    }

    // Account for pending per-thread refcount deltas and BRC merge queues (read-only).
    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;

        // Per-thread refcounts indexed by unique_id.
        Py_ssize_t rsz = ts->refcounts.size;
        Py_ssize_t tsz = interp->unique_ids.size;
        Py_ssize_t lim = (rsz < tsz) ? rsz : tsz;

        if (ts->refcounts.values != NULL && interp->unique_ids.table != NULL) {
            for (Py_ssize_t i = 0; i < lim; i++) {
                Py_ssize_t delta = ts->refcounts.values[i];
                if (delta == 0) {
                    continue;
                }

                PyObject *obj = interp->unique_ids.table[i].obj;
                // Free-list entries point back into `table`; only real objects sit outside `table`.
                uintptr_t p = (uintptr_t)obj;
                uintptr_t tbeg = (uintptr_t)(interp->unique_ids.table);
                uintptr_t tend = tbeg + (uintptr_t)tsz * sizeof(_Py_unique_id_entry);
                if (obj == NULL || (p >= tbeg && p < tend)) {
                    continue;
                }

                Py_ssize_t *slot = pyobj_ssize_map_find(&gc_refs, obj);
                if (slot != NULL) {
                    *slot += delta;
                }
            }
        }

        // BRC queued objects already have their decrements reflected in `ob_ref_shared`; queueing only requests that
        // the owning thread merge `ob_ref_local` and `ob_ref_shared` (and dealloc if the sum reaches 0).
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    // Add deferred stack references.
    for (size_t i = 0; i < deferred_stack_counts->cap; i++) {
        if (deferred_stack_counts->states[i] != HTAB_OCCUPIED) {
            continue;
        }

        Py_ssize_t *slot = pyobj_ssize_map_find(&gc_refs, deferred_stack_counts->keys[i]);
        if (slot != NULL) {
            *slot += deferred_stack_counts->vals[i];
        }
    }

    // Subtract internal edges among residue objects.
    SubtractArg sa = {&gc_refs};
    for (size_t i = 0; i < gc_refs.cap; i++) {
        if (gc_refs.states[i] != HTAB_OCCUPIED) {
            continue;
        }

        PyObject *op = gc_refs.keys[i];
        traverseproc trav = Py_TYPE(op)->tp_traverse;
        if (trav != NULL) {
            trav(op, subtract_ref_cb, &sa);
        }
    }

    // Propagate reachability from externally referenced residue objects (gc_refs > 0).
    AUTO_HSET(PyObjSet, pyobj_set) reachable = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) queue = {0};

    for (size_t i = 0; i < gc_refs.cap; i++) {
        if (gc_refs.states[i] == HTAB_OCCUPIED && gc_refs.vals[i] > 0) {
            bool inserted = false;
            if (pyobj_set_insert(&reachable, gc_refs.keys[i], &inserted) && inserted) {
                (void)pyobj_vec_push(&queue, gc_refs.keys[i]);
            }
        }
    }

    ReachArg ra = {&gc_refs, &reachable, &queue};
    size_t head = 0;
    while (head < queue.len) {
        PyObject *op = queue.data[head++];
        traverseproc trav = Py_TYPE(op)->tp_traverse;
        if (trav != NULL) {
            trav(op, reach_cb, &ra);
        }
    }

    // Collect unreachable objects.
    AUTO_VEC(PyObjVec, pyobj_vec) unreach = {0};
    for (size_t i = 0; i < gc_refs.cap; i++) {
        if (gc_refs.states[i] == HTAB_OCCUPIED && !pyobj_set_contains(&reachable, gc_refs.keys[i])) {
            (void)pyobj_vec_push(&unreach, gc_refs.keys[i]);
        }
    }

    res.verify_residue_ns = gc_now_ns() - t0;
    res.unreachable_total = (int64_t)(unreach.len);

    if (unreach.len == 0) {
        return res;
    }

    AUTO_HMAP(PyObjSizeMap, pyobj_size_map) unreach_idx = {0};
    (void)pyobj_size_map_reserve(&unreach_idx, unreach.len * 2);

    AUTO_VEC(U8Vec, u8_vec) unreach_tc = {0};
    if (!u8_vec_resize(&unreach_tc, unreach.len)) {
        return res;
    }

    for (size_t i = 0; i < unreach.len; i++) {
        size_t *slot = pyobj_size_map_get_or_insert(&unreach_idx, unreach.data[i], NULL);
        if (slot != NULL) {
            *slot = i;
        }

        TypeClass tc = gc_classify_type(Py_TYPE(unreach.data[i]), kt);
        unreach_tc.data[i] = (uint8_t)tc;
        res.unreachable_by_class[tc]++;
    }

    // Weakly connected components of the unreachable subgraph to classify pure private-container cycles.
    __attribute__((cleanup(size_vec_vec_free_deep))) SizeVecVec adj = {0};
    if (!size_vec_vec_resize(&adj, unreach.len)) {
        return res;
    }

    for (size_t i = 0; i < unreach.len; i++) {
        CompEdgeArg ca = {&unreach_idx, &adj, i};
        traverseproc trav = Py_TYPE(unreach.data[i])->tp_traverse;
        if (trav != NULL) {
            trav(unreach.data[i], comp_edge_cb, &ca);
        }
    }

    AUTO_VEC(U8Vec, u8_vec) seen = {0};
    if (!u8_vec_resize(&seen, unreach.len)) {
        return res;
    }

    AUTO_VEC(SizeVec, size_vec) comp_q = {0};

    for (size_t i = 0; i < unreach.len; i++) {
        if (seen.data[i]) {
            continue;
        }

        res.components_total++;
        bool all_priv = true;
        int64_t comp_size = 0;
        seen.data[i] = 1;
        size_vec_clear(&comp_q);
        (void)size_vec_push(&comp_q, i);

        size_t ch = 0;
        while (ch < comp_q.len) {
            size_t u = comp_q.data[ch++];
            comp_size++;
            if (unreach_tc.data[u] != TC_PRIV_WRITER) {
                all_priv = false;
            }

            const SizeVec *nbrs = &adj.data[u];
            for (size_t ni = 0; ni < nbrs->len; ni++) {
                size_t v = nbrs->data[ni];
                if (!seen.data[v]) {
                    seen.data[v] = 1;
                    (void)size_vec_push(&comp_q, v);
                }
            }
        }

        if (all_priv) {
            res.components_pure_priv++;
            res.objects_in_pure_priv_components += comp_size;
        }
    }

    return res;
}


static int
visit_count_cb(PyObject *op, void *arg)
{
    (void)op;
    (*(int64_t *)arg)++;
    return 1;
}


// === Python entrypoints ===


static int64_t
count_interp_threads(PyInterpreterState *interp)
{
    int64_t n = 0;

    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        n++;
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    return n;
}


static PyObject *
i64_vec_to_py_list(const I64Vec *v)
{
    PyObject *lst = PyList_New((Py_ssize_t)(v->len));
    if (lst == NULL) {
        return NULL;
    }

    for (size_t i = 0; i < v->len; i++) {
        PyObject *x = PyLong_FromLongLong((long long)(v->data[i]));
        if (x == NULL) {
            Py_DECREF(lst);
            return NULL;
        }
        PyList_SET_ITEM(lst, (Py_ssize_t)i, x);
    }

    return lst;
}


static PyObject *
py_gc_measure_stw(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 1) {
        PyErr_SetString(PyExc_TypeError, "gc_measure_stw() takes at most 1 argument (iters)");
        return NULL;
    }

    long iters = 20;
    if (nargs == 1) {
        iters = PyLong_AsLong(args[0]);
        if (iters == -1 && PyErr_Occurred()) {
            return NULL;
        }

        if (iters < 1) {
            iters = 1;
        }
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    AUTO_VEC(I64Vec, i64_vec) stop_ns = {0};
    AUTO_VEC(I64Vec, i64_vec) start_ns = {0};
    AUTO_VEC(I64Vec, i64_vec) total_ns = {0};
    if (
        !i64_vec_reserve(&stop_ns, (size_t)iters) ||
        !i64_vec_reserve(&start_ns, (size_t)iters) ||
        !i64_vec_reserve(&total_ns, (size_t)iters)
    ) {
        return PyErr_NoMemory();
    }

    int64_t thread_count = 0;

    for (long i = 0; i < iters; i++) {
        int64_t t0 = gc_now_ns();
        _PyEval_StopTheWorld(interp);
        int64_t t1 = gc_now_ns();
        thread_count = count_interp_threads(interp);
        _PyEval_StartTheWorld(interp);
        int64_t t2 = gc_now_ns();

        (void)i64_vec_push(&stop_ns, t1 - t0);
        (void)i64_vec_push(&start_ns, t2 - t1);
        (void)i64_vec_push(&total_ns, t2 - t0);
    }

    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    if (
        gc_dict_set_i64(out, "iters", iters) < 0 ||
        gc_dict_set_i64(out, "thread_count", thread_count) < 0 ||
        gc_dict_set_steal(out, "stop_ns", i64_vec_to_py_list(&stop_ns)) < 0 ||
        gc_dict_set_steal(out, "start_ns", i64_vec_to_py_list(&start_ns)) < 0 ||
        gc_dict_set_steal(out, "total_ns", i64_vec_to_py_list(&total_ns)) < 0
    ) {
        Py_DECREF(out);
        return NULL;
    }

    return out;
}

RT_METHOD(
    gc_measure_stw,
    py_gc_measure_stw,
    METH_FASTCALL,
    PyDoc_STR("Measure _PyEval_StopTheWorld / _PyEval_StartTheWorld latency.")
);


static PyObject *
type_class_counts_to_dict(const int64_t counts[TC_COUNT])
{
    PyObject *d = PyDict_New();
    if (d == NULL) {
        return NULL;
    }

    for (int i = 0; i < TC_COUNT; i++) {
        if (gc_dict_set_i64(d, GC_TYPE_CLASS_NAMES[i], counts[i]) < 0) {
            Py_DECREF(d);
            return NULL;
        }
    }

    return d;
}


static int
cmp_foreign_item(const void *pa, const void *pb)
{
    const ForeignItem *a = (const ForeignItem *)pa;
    const ForeignItem *b = (const ForeignItem *)pb;
    if (a->summary.count != b->summary.count) {
        return (a->summary.count > b->summary.count) ? -1 : 1;
    }

    return strcmp(a->name, b->name);
}


static PyObject *
foreign_map_to_top_list(const ForeignMap *m, long max_foreign)
{
    AUTO_VEC(ForeignItemVec, foreign_item_vec) items = {0};
    if (!foreign_item_vec_reserve(&items, m->len)) {
        return PyErr_NoMemory();
    }

    for (size_t i = 0; i < m->cap; i++) {
        if (m->states[i] == HTAB_OCCUPIED) {
            (void)foreign_item_vec_push(&items, (ForeignItem){m->keys[i], m->vals[i]});
        }
    }

    if (items.len > 1) {
        qsort(items.data, items.len, sizeof(ForeignItem), cmp_foreign_item);
    }

    size_t limit = items.len < (size_t)max_foreign ? items.len : (size_t)max_foreign;
    PyObject *lst = PyList_New((Py_ssize_t)limit);
    if (lst == NULL) {
        return NULL;
    }

    for (size_t i = 0; i < limit; i++) {
        PyObject *tup = Py_BuildValue(
            "(sLL)",
            items.data[i].name,
            (long long)(items.data[i].summary.count),
            (long long)(items.data[i].summary.edges)
        );

        if (tup == NULL) {
            Py_DECREF(lst);
            return NULL;
        }

        PyList_SET_ITEM(lst, (Py_ssize_t)i, tup);
    }

    return lst;
}


static PyObject *
py_gc_snapshot(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 4) {
        PyErr_SetString(
            PyExc_TypeError,
            "gc_snapshot() takes at most 4 arguments (sample_user_type, deque_type, include_cycles, max_foreign)"
        );
        return NULL;
    }

    PyObject *sample_user_type = (nargs >= 1 && args[0] != Py_None) ? args[0] : NULL;
    PyObject *deque_type = (nargs >= 2 && args[1] != Py_None) ? args[1] : NULL;

    bool include_cycles = true;
    if (nargs >= 3) {
        int b = PyObject_IsTrue(args[2]);
        if (b < 0) {
            return NULL;
        }
        include_cycles = (b != 0);
    }

    long max_foreign = 20;
    if (nargs >= 4) {
        max_foreign = PyLong_AsLong(args[3]);
        if (max_foreign == -1 && PyErr_Occurred()) {
            return NULL;
        }

        if (max_foreign < 0) {
            max_foreign = 0;
        }
    }

    KnownTypes kt = gc_init_known_types(sample_user_type, deque_type);
    PyInterpreterState *interp = PyInterpreterState_Get();

    HeapWalkStats hst = {0};
    StackScanStats sst = {0};
    CycleAnalysisResult cyc = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) tracked_objs = {0};
    (void)pyobj_vec_reserve(&tracked_objs, 65536);

    int64_t stw_enter_ns = 0;
    int64_t stw_exit_ns = 0;
    int64_t mark_global_roots_ns = 0;
    int64_t stack_scan_ns = 0;
    int64_t mark_stack_rule91_ns = 0;
    int64_t mark_stack_priv_ns = 0;
    int64_t residue_traverse_all_ns = 0;
    int64_t residue_traverse_foreign_ns = 0;

    int64_t marked_global_roots = 0;
    int64_t marked_with_stacks_rule91 = 0;
    int64_t marked_total = 0;
    int64_t mark_global_edges = 0;
    int64_t mark_stack_edges = 0;
    int64_t stack_priv_lists_skipped = 0;
    int64_t stack_priv_sets_skipped = 0;
    int64_t residue_total = 0;
    int64_t residue_edges_all = 0;
    int64_t residue_edges_foreign = 0;
    int64_t thread_count = 0;
    int64_t freeze_active = 0;
    int64_t long_lived_total = 0;
    int64_t young_count = 0;

    int64_t all_by_class[TC_COUNT] = {0};
    int64_t marked_by_class[TC_COUNT] = {0};
    int64_t residue_by_class[TC_COUNT] = {0};
    __attribute__((cleanup(foreign_map_free_deep))) ForeignMap foreign_all_map = {0};
    __attribute__((cleanup(foreign_map_free_deep))) ForeignMap foreign_res_map = {0};

    AUTO_HSET(PyObjSet, pyobj_set) visited = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) queue = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) stack_roots = {0};
    AUTO_HMAP(PyObjSsizeMap, pyobj_ssize_map) deferred_stack_counts = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) deferred_priv_candidates = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) deferred_priv_roots = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) residue = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) residue_foreign = {0};

    int64_t t_stw0 = gc_now_ns();
    _PyEval_StopTheWorld(interp);
    stw_enter_ns = gc_now_ns() - t_stw0;

    thread_count = count_interp_threads(interp);
    freeze_active = (int64_t)(interp->gc.freeze_active);
    long_lived_total = (int64_t)(interp->gc.long_lived_total);
    young_count = (int64_t)(interp->gc.young.count);

    // 1. Walk active threads' GC and GC_PRE mimalloc heaps.
    walk_active_gc_heaps_stw(interp, &tracked_objs, &hst);

    // 2. Mark-alive from stock global roots (without thread stacks).
    (void)pyobj_set_reserve(&visited, tracked_objs.len + 1024);
    (void)pyobj_vec_reserve(&queue, 8192);
    MarkWork mw = {&visited, &queue, 0};

    int64_t t_mg0 = gc_now_ns();
    if (interp->sysdict != NULL) {
        gc_probe_mark_visit_cb(interp->sysdict, &mw);
    }
    if (interp->builtins != NULL) {
        gc_probe_mark_visit_cb(interp->builtins, &mw);
    }
    if (interp->dict != NULL) {
        gc_probe_mark_visit_cb(interp->dict, &mw);
    }

    for (size_t i = 0; i < interp->types.builtins.num_initialized; i++) {
        managed_static_type_state *ts = &interp->types.builtins.initialized[i];
        if (ts->tp_dict != NULL) {
            gc_probe_mark_visit_cb(ts->tp_dict, &mw);
        }
        if (ts->tp_subclasses != NULL) {
            gc_probe_mark_visit_cb(ts->tp_subclasses, &mw);
        }
    }

    for (size_t i = 0; i < interp->types.for_extensions.num_initialized; i++) {
        managed_static_type_state *ts = &interp->types.for_extensions.initialized[i];
        if (ts->tp_dict != NULL) {
            gc_probe_mark_visit_cb(ts->tp_dict, &mw);
        }
        if (ts->tp_subclasses != NULL) {
            gc_probe_mark_visit_cb(ts->tp_subclasses, &mw);
        }
    }

    gc_probe_drain_mark_queue(&mw);
    mark_global_roots_ns = gc_now_ns() - t_mg0;
    marked_global_roots = (int64_t)(visited.len);
    mark_global_edges = mw.edges;

    // 3. Scan thread stacks and c_stack_refs.
    (void)pyobj_vec_reserve(&stack_roots, 1024);
    int64_t t_ss0 = gc_now_ns();
    collect_thread_stack_roots_stw(interp, &stack_roots, include_cycles ? &deferred_stack_counts : NULL, &sst);
    stack_scan_ns = gc_now_ns() - t_ss0;

    // 3a. Mark from stack roots obeying the §9.1 private-container rule (do not descend into stack-only list/set).
    // Defer direct stack-held list/set candidates without marking them visited yet, so if any other stack root reaches
    // the same list/set through a heap edge, it is traversed normally under §9.1.
    mw.edges = 0;
    int64_t t_ms0 = gc_now_ns();
    for (size_t i = 0; i < stack_roots.len; i++) {
        PyObject *sr_obj = stack_roots.data[i];
        if (pyobj_set_contains(&visited, sr_obj)) {
            continue;
        }

        TypeClass tc = gc_classify_type(Py_TYPE(sr_obj), &kt);
        if (tc == TC_PRIV_WRITER) {
            (void)pyobj_vec_push(&deferred_priv_candidates, sr_obj);
            continue;
        }

        bool inserted = false;
        if (pyobj_set_insert(&visited, sr_obj, &inserted) && inserted) {
            (void)pyobj_vec_push(&queue, sr_obj);
        }
    }

    gc_probe_drain_mark_queue(&mw);

    // Any remaining candidate still not in `visited` is reachable ONLY directly from a stack slot (not globals or any
    // heap edge). The container itself is known alive on the stack, but its contents cannot be traversed concurrently.
    for (size_t i = 0; i < deferred_priv_candidates.len; i++) {
        PyObject *pr = deferred_priv_candidates.data[i];
        bool inserted = false;
        if (pyobj_set_insert(&visited, pr, &inserted) && inserted) {
            (void)pyobj_vec_push(&deferred_priv_roots, pr);
            if (PyType_IsSubtype(Py_TYPE(pr), &PyList_Type)) {
                stack_priv_lists_skipped++;
            }
            else {
                stack_priv_sets_skipped++;
            }
        }
    }

    mark_stack_rule91_ns = gc_now_ns() - t_ms0;
    marked_with_stacks_rule91 = (int64_t)(visited.len);

    // 3b. Finish marking through stack-held private containers to match full stock mark-alive coverage.
    int64_t t_mp0 = gc_now_ns();
    for (size_t i = 0; i < deferred_priv_roots.len; i++) {
        PyObject *pr = deferred_priv_roots.data[i];
        traverseproc trav = Py_TYPE(pr)->tp_traverse;
        if (trav != NULL) {
            trav(pr, gc_probe_mark_visit_cb, &mw);
        }
    }

    gc_probe_drain_mark_queue(&mw);
    mark_stack_priv_ns = gc_now_ns() - t_mp0;
    marked_total = (int64_t)(visited.len);
    mark_stack_edges = mw.edges;

    // 4. Classify all tracked objects and separate unmarked non-frozen residue.
    (void)pyobj_vec_reserve(&residue, tracked_objs.len / 4 + 64);

    for (size_t i = 0; i < tracked_objs.len; i++) {
        PyObject *op = tracked_objs.data[i];
        PyTypeObject *tp = Py_TYPE(op);
        TypeClass tc = gc_classify_type(tp, &kt);
        all_by_class[tc]++;

        bool is_marked = pyobj_set_contains(&visited, op);
        if (is_marked) {
            marked_by_class[tc]++;
        }
        else {
            uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
            if ((bits & _PyGC_BITS_FROZEN) == 0) {
                (void)pyobj_vec_push(&residue, op);
                residue_by_class[tc]++;
                if (tc == TC_FOREIGN) {
                    (void)pyobj_vec_push(&residue_foreign, op);
                }
            }
        }

        if (tc == TC_FOREIGN) {
            const char *tname = (tp->tp_name != NULL) ? tp->tp_name : "<unknown>";
            ForeignSummary *fs = foreign_map_get_or_insert_name(&foreign_all_map, tname);
            if (fs != NULL) {
                fs->count++;
            }
        }
    }

    residue_total = (int64_t)(residue.len);

    // 5. Time tp_traverse on all unmarked residue (update_refs traversal cost) and on foreign residue only (Phase 3).
    int64_t t_ra0 = gc_now_ns();
    for (size_t i = 0; i < residue.len; i++) {
        EdgeCountArg ec = {0};
        traverseproc trav = Py_TYPE(residue.data[i])->tp_traverse;
        if (trav != NULL) {
            trav(residue.data[i], count_edge_cb, &ec);
        }
        residue_edges_all += ec.edges;
    }
    residue_traverse_all_ns = gc_now_ns() - t_ra0;

    int64_t t_rf0 = gc_now_ns();
    for (size_t i = 0; i < residue_foreign.len; i++) {
        PyObject *op = residue_foreign.data[i];
        EdgeCountArg ec = {0};
        PyTypeObject *tp = Py_TYPE(op);
        traverseproc trav = tp->tp_traverse;
        if (trav != NULL) {
            trav(op, count_edge_cb, &ec);
        }
        residue_edges_foreign += ec.edges;

        const char *tname = (tp->tp_name != NULL) ? tp->tp_name : "<unknown>";
        ForeignSummary *fs = foreign_map_get_or_insert_name(&foreign_res_map, tname);
        if (fs != NULL) {
            fs->count++;
            fs->edges += ec.edges;
        }
    }
    residue_traverse_foreign_ns = gc_now_ns() - t_rf0;

    // 6. Optional read-only cycle deduction over residue.
    if (include_cycles) {
        cyc = analyze_residue_cycles_stw(interp, &residue, &deferred_stack_counts, sst.null_sp_frames > 0, &kt);
    }

    int64_t t_stwe0 = gc_now_ns();
    _PyEval_StartTheWorld(interp);
    stw_exit_ns = gc_now_ns() - t_stwe0;

    // 7. Cross-check total tracked objects via public PyUnstable_GC_VisitObjects (includes abandoned segments).
    int64_t visit_objects_total = 0;
    int64_t t_vo0 = gc_now_ns();
    PyUnstable_GC_VisitObjects(visit_count_cb, &visit_objects_total);
    int64_t visit_objects_ns = gc_now_ns() - t_vo0;

    // Build Python result dictionary outside STW.
    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    PyObject *timings = PyDict_New();
    PyObject *heap = PyDict_New();
    PyObject *refstate = PyDict_New();
    PyObject *marking = PyDict_New();
    PyObject *stacks = PyDict_New();
    PyObject *cycles = PyDict_New();
    if (!timings || !heap || !refstate || !marking || !stacks || !cycles) {
        Py_XDECREF(timings);
        Py_XDECREF(heap);
        Py_XDECREF(refstate);
        Py_XDECREF(marking);
        Py_XDECREF(stacks);
        Py_XDECREF(cycles);
        Py_DECREF(out);
        return NULL;
    }

    bool ok = true;
    ok = ok && gc_dict_set_i64(timings, "stw_enter_ns", stw_enter_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw_exit_ns", stw_exit_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "freelist_walk_ns", hst.freelist_walk_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "block_scan_ns", hst.block_scan_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "mark_global_roots_ns", mark_global_roots_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stack_scan_ns", stack_scan_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "mark_stack_rule91_ns", mark_stack_rule91_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "mark_stack_priv_ns", mark_stack_priv_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "residue_traverse_all_ns", residue_traverse_all_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "residue_traverse_foreign_ns", residue_traverse_foreign_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "verify_residue_ns", cyc.verify_residue_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "visit_objects_ns", visit_objects_ns) == 0;

    ok = ok && gc_dict_set_i64(heap, "thread_count", thread_count) == 0;
    ok = ok && gc_dict_set_i64(heap, "freeze_active", freeze_active) == 0;
    ok = ok && gc_dict_set_i64(heap, "long_lived_total", long_lived_total) == 0;
    ok = ok && gc_dict_set_i64(heap, "young_count", young_count) == 0;
    ok = ok && gc_dict_set_i64(heap, "pages_gc", hst.pages_gc) == 0;
    ok = ok && gc_dict_set_i64(heap, "pages_gc_pre", hst.pages_gc_pre) == 0;
    ok = ok && gc_dict_set_i64(heap, "pages_all_live_fast", hst.pages_all_live_fast) == 0;
    ok = ok && gc_dict_set_i64(heap, "pages_all_free_skip", hst.pages_all_free_skip) == 0;
    ok = ok && gc_dict_set_i64(heap, "pages_bitmap_walk", hst.pages_bitmap_walk) == 0;
    ok = ok && gc_dict_set_i64(heap, "total_capacity", hst.total_capacity) == 0;
    ok = ok && gc_dict_set_i64(heap, "total_live_blocks", hst.total_live_blocks) == 0;
    ok = ok && gc_dict_set_i64(heap, "total_free_blocks", hst.total_free_blocks) == 0;
    ok = ok && gc_dict_set_i64(heap, "free_list_steps", hst.free_list_steps) == 0;
    ok = ok && gc_dict_set_i64(heap, "delayed_free_blocks", hst.delayed_free_blocks) == 0;
    ok = ok && gc_dict_set_i64(heap, "abandoned_segments", hst.abandoned_segments) == 0;
    ok = ok && gc_dict_set_i64(heap, "tracked_active", hst.tracked_active) == 0;
    ok = ok && gc_dict_set_i64(heap, "tracked_visit_objects", visit_objects_total) == 0;
    ok = ok && gc_dict_set_i64(heap, "untracked_in_gc_heaps", hst.untracked_in_gc_heaps) == 0;
    ok = ok && gc_dict_set_i64(heap, "frozen_count", hst.frozen_count) == 0;
    ok = ok && gc_dict_set_i64(heap, "deferred_count", hst.deferred_count) == 0;
    ok = ok && gc_dict_set_i64(heap, "gc_shared_bit_count", hst.gc_shared_bit_count) == 0;
    ok = ok && gc_dict_set_i64(heap, "bitmap_mismatch_pages", hst.bitmap_mismatch_pages) == 0;

    ok = ok && gc_dict_set_i64(refstate, "shared_zero", hst.shared_zero) == 0;
    ok = ok && gc_dict_set_i64(refstate, "shared_init_nonzero", hst.shared_init_nonzero) == 0;
    ok = ok && gc_dict_set_i64(refstate, "shared_maybe_weakref", hst.shared_maybe_weakref) == 0;
    ok = ok && gc_dict_set_i64(refstate, "shared_queued", hst.shared_queued) == 0;
    ok = ok && gc_dict_set_i64(refstate, "shared_merged", hst.shared_merged) == 0;
    ok = ok && gc_dict_set_i64(refstate, "immortal_tracked", hst.immortal_tracked) == 0;

    ok = ok && gc_dict_set_i64(marking, "marked_global_roots", marked_global_roots) == 0;
    ok = ok && gc_dict_set_i64(marking, "marked_with_stacks_rule91", marked_with_stacks_rule91) == 0;
    ok = ok && gc_dict_set_i64(marking, "marked_total", marked_total) == 0;
    ok = ok && gc_dict_set_i64(marking, "only_via_stack_priv", marked_total - marked_with_stacks_rule91) == 0;
    ok = ok && gc_dict_set_i64(marking, "stack_priv_lists_skipped", stack_priv_lists_skipped) == 0;
    ok = ok && gc_dict_set_i64(marking, "stack_priv_sets_skipped", stack_priv_sets_skipped) == 0;
    ok = ok && gc_dict_set_i64(marking, "mark_global_edges", mark_global_edges) == 0;
    ok = ok && gc_dict_set_i64(marking, "mark_stack_edges", mark_stack_edges) == 0;
    ok = ok && gc_dict_set_i64(marking, "residue_total", residue_total) == 0;
    ok = ok && gc_dict_set_i64(marking, "residue_edges_all", residue_edges_all) == 0;
    ok = ok && gc_dict_set_i64(marking, "residue_edges_foreign", residue_edges_foreign) == 0;

    ok = ok && gc_dict_set_i64(stacks, "frames", sst.frames) == 0;
    ok = ok && gc_dict_set_i64(stacks, "stack_slots", sst.stack_slots) == 0;
    ok = ok && gc_dict_set_i64(stacks, "c_stack_refs", sst.c_stack_refs) == 0;
    ok = ok && gc_dict_set_i64(stacks, "deferred_refs", sst.deferred_refs) == 0;
    ok = ok && gc_dict_set_i64(stacks, "null_sp_frames", sst.null_sp_frames) == 0;

    ok = ok && gc_dict_set_i64(cycles, "unreachable_total", cyc.unreachable_total) == 0;
    ok = ok && gc_dict_set_i64(cycles, "components_total", cyc.components_total) == 0;
    ok = ok && gc_dict_set_i64(cycles, "components_pure_priv", cyc.components_pure_priv) == 0;
    ok = ok && gc_dict_set_i64(cycles, "objects_in_pure_priv_components", cyc.objects_in_pure_priv_components) == 0;
    ok = ok && gc_dict_set_i64(cycles, "skipped_deferred", cyc.skipped_deferred ? 1 : 0) == 0;
    ok = ok && gc_dict_set_steal(cycles, "unreachable_by_class", type_class_counts_to_dict(cyc.unreachable_by_class)) == 0;

    ok = ok && gc_dict_set_steal(out, "timings", timings) == 0;
    ok = ok && gc_dict_set_steal(out, "heap", heap) == 0;
    ok = ok && gc_dict_set_steal(out, "refstate", refstate) == 0;
    ok = ok && gc_dict_set_steal(out, "marking", marking) == 0;
    ok = ok && gc_dict_set_steal(out, "stacks", stacks) == 0;
    ok = ok && gc_dict_set_steal(out, "cycles", cycles) == 0;
    ok = ok && gc_dict_set_steal(out, "all_by_class", type_class_counts_to_dict(all_by_class)) == 0;
    ok = ok && gc_dict_set_steal(out, "marked_by_class", type_class_counts_to_dict(marked_by_class)) == 0;
    ok = ok && gc_dict_set_steal(out, "residue_by_class", type_class_counts_to_dict(residue_by_class)) == 0;
    ok = ok && gc_dict_set_steal(out, "top_foreign_all", foreign_map_to_top_list(&foreign_all_map, max_foreign)) == 0;
    ok = ok && gc_dict_set_steal(out, "top_foreign_residue", foreign_map_to_top_list(&foreign_res_map, max_foreign)) == 0;

    if (!ok) {
        Py_DECREF(out);
        return NULL;
    }

    return out;
}

RT_METHOD(
    gc_snapshot,
    py_gc_snapshot,
    METH_FASTCALL,
    PyDoc_STR("Read-only STW Stage 0 snapshot: heap/mimalloc stats, pause breakdown, mark coverage, foreign types, and cycles.")
);
