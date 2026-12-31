// Concurrent-GC probes (Stage 0) and Layer 1/2 side-table concurrent marker & collector.
//
// Strictly orthogonal to the JIT runtime: self-registers `gc_*` functions via `RT_METHOD`, holds zero global PyObject
// state, adds zero `RT_HELPER` entries, and is consumed only by the walled-off `paal/gc` subpackage.

#include "py.h"

#include <dlfcn.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "htab.h"
#include "raii.h"
#include "registry.h"
#include "vec.h"

#include "internal/pycore_brc.h"
#include "internal/pycore_cell.h"
#include "internal/pycore_ceval.h"
#include "internal/pycore_critical_section.h"
#include "internal/pycore_dict.h"
#include "internal/pycore_gc.h"
#include "internal/pycore_interp_structs.h"
#include "internal/pycore_list.h"
#include "internal/pycore_llist.h"
#include "internal/pycore_mimalloc.h"
#include "internal/pycore_moduleobject.h"
#include "internal/pycore_object.h"
#include "internal/pycore_object_stack.h"
#include "internal/pycore_pystate.h"
#include "internal/pycore_qsbr.h"
#include "internal/pycore_runtime.h"
#include "internal/pycore_setobject.h"
#include "internal/pycore_stackref.h"
#include "internal/pycore_tstate.h"
#include "internal/pycore_tuple.h"
#include "internal/pycore_typeobject.h"
#include "internal/pycore_uniqueid.h"


// === === === //


// === Local container types ===


VEC_DEFINE(SizeVec, size_t, size_vec)
VEC_DEFINE(SizeVecVec, SizeVec, size_vec_vec)
VEC_DEFINE(BlockVec, mi_block_t *, block_vec)
VEC_DEFINE(U64PtrVec, uint64_t *, u64ptr_vec)

HSET_DEFINE(PyObjSet, PyObject *, pyobj_set, htab_hash_ptr, HTAB_EQ_DIRECT)
HMAP_DEFINE(PyObjSsizeMap, PyObject *, Py_ssize_t, pyobj_ssize_map, htab_hash_ptr, HTAB_EQ_DIRECT)
HMAP_DEFINE(PyObjSizeMap, PyObject *, size_t, pyobj_size_map, htab_hash_ptr, HTAB_EQ_DIRECT)
HMAP_DEFINE(PageBlocksMap, const mi_page_t *, BlockVec, page_blocks_map, htab_hash_ptr, HTAB_EQ_DIRECT)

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
page_blocks_map_clear_deep(PageBlocksMap *m)
{
    for (size_t i = 0; i < m->cap; i++) {
        if (m->states[i] == HTAB_OCCUPIED) {
            block_vec_free(&m->vals[i]);
        }
    }

    page_blocks_map_clear(m);
}


static void
page_blocks_map_free_deep(PageBlocksMap *m)
{
    for (size_t i = 0; i < m->cap; i++) {
        if (m->states[i] == HTAB_OCCUPIED) {
            block_vec_free(&m->vals[i]);
        }
    }

    page_blocks_map_free(m);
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


// === Timing, stackref, and Python dict helpers ===


static inline int64_t
now_ns(void)
{
    struct timespec ts = {0, 0};
    (void)clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * INT64_C(1000000000) + (int64_t)ts.tv_nsec;
}


static inline PyObject *
stackref_to_obj_or_null(_PyStackRef sr)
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
stackref_is_deferred(_PyStackRef sr)
{
    return (sr.bits & Py_TAG_BITS) == Py_TAG_REFCNT && sr.bits > Py_TAG_BITS;
}


static inline int
dict_set_i64(PyObject *d, const char *key, int64_t val)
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
dict_set_u64(PyObject *d, const char *key, uint64_t val)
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
dict_set_steal(PyObject *d, const char *key, PyObject *val)
{
    if (val == NULL) {
        return -1;
    }

    int rc = PyDict_SetItemString(d, key, val);
    Py_DECREF(val);
    return rc;
}


// === Type classification for concurrency-safe traversal census ===


typedef enum {
    TC_IMMUTABLE_SAFE = 0,
    TC_LOCKED_SAFE = 1,
    TC_PRIV_WRITER = 2,
    TC_FRAME_GEN = 3,
    TC_FOREIGN = 4,
    TC_COUNT = 5,
} TypeClass;

static const char *const TYPE_CLASS_NAMES[TC_COUNT] = {
    "immutable_safe",
    "locked_safe",
    "priv_writer",
    "frame_gen",
    "foreign",
};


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


static KnownTypes
init_known_types(PyObject *sample_user_type, PyObject *deque_type_obj)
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


static TypeClass
classify_type(PyTypeObject *tp, const KnownTypes *kt)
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
mark_freelist_chain(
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
    __attribute__((cleanup(page_blocks_map_free_deep))) PageBlocksMap delayed_by_page = {0};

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
            page_blocks_map_clear_deep(&delayed_by_page);
            int64_t t_dl0 = now_ns();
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

            st->freelist_walk_ns += (now_ns() - t_dl0);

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

                        int64_t t_s0 = now_ns();
                        for (uint16_t i = 0; i < cap; i++) {
                            walk_record_live_block(start + (size_t)i * bsize, obj_offset, tracked_out, st);
                        }
                        st->block_scan_ns += (now_ns() - t_s0);

                        continue;
                    }

                    st->pages_bitmap_walk++;
                    int64_t t_f0 = now_ns();
                    const size_t nwords = ((size_t)cap + 63) / 64;
                    if (!u64_vec_resize(&free_bits, nwords)) {
                        continue;
                    }

                    memset(free_bits.data, 0, nwords * sizeof(uint64_t));
                    if ((cap & 63) != 0) {
                        free_bits.data[nwords - 1] = ~UINT64_C(0) << (cap & 63);
                    }

                    int64_t marked_free = 0;
                    mark_freelist_chain(
                        page,
                        page->free,
                        start,
                        bsize,
                        cap,
                        &free_bits,
                        &st->free_list_steps,
                        &marked_free
                    );
                    mark_freelist_chain(
                        page,
                        page->local_free,
                        start,
                        bsize,
                        cap,
                        &free_bits,
                        &st->free_list_steps,
                        &marked_free
                    );
                    mark_freelist_chain(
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
                    st->freelist_walk_ns += (now_ns() - t_f0);

                    int64_t t_s0 = now_ns();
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

                    st->block_scan_ns += (now_ns() - t_s0);
                }
            }
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
}


// === Root marking simulation (read-only side set, STW only) ===


typedef struct {
    PyObjSet *visited;
    PyObjVec *queue;
    int64_t edges;
} MarkWork;


static int
mark_visit_cb(PyObject *op, void *arg)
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


static void
drain_mark_queue(MarkWork *mw)
{
    size_t head = 0;
    while (head < mw->queue->len) {
        PyObject *op = mw->queue->data[head++];
        traverseproc trav = Py_TYPE(op)->tp_traverse;
        if (trav != NULL) {
            trav(op, mark_visit_cb, mw);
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
    PyObject *obj = stackref_to_obj_or_null(sr);
    if (obj == NULL) {
        return;
    }

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
    if (stackref_is_deferred(sr) && (bits & _PyGC_BITS_DEFERRED) != 0) {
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

    int64_t t0 = now_ns();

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

    res.verify_residue_ns = now_ns() - t0;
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

        TypeClass tc = classify_type(Py_TYPE(unreach.data[i]), kt);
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
        int64_t t0 = now_ns();
        _PyEval_StopTheWorld(interp);
        int64_t t1 = now_ns();
        thread_count = count_interp_threads(interp);
        _PyEval_StartTheWorld(interp);
        int64_t t2 = now_ns();

        (void)i64_vec_push(&stop_ns, t1 - t0);
        (void)i64_vec_push(&start_ns, t2 - t1);
        (void)i64_vec_push(&total_ns, t2 - t0);
    }

    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    if (
        dict_set_i64(out, "iters", iters) < 0 ||
        dict_set_i64(out, "thread_count", thread_count) < 0 ||
        dict_set_steal(out, "stop_ns", i64_vec_to_py_list(&stop_ns)) < 0 ||
        dict_set_steal(out, "start_ns", i64_vec_to_py_list(&start_ns)) < 0 ||
        dict_set_steal(out, "total_ns", i64_vec_to_py_list(&total_ns)) < 0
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
        if (dict_set_i64(d, TYPE_CLASS_NAMES[i], counts[i]) < 0) {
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

    KnownTypes kt = init_known_types(sample_user_type, deque_type);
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

    int64_t t_stw0 = now_ns();
    _PyEval_StopTheWorld(interp);
    stw_enter_ns = now_ns() - t_stw0;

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

    int64_t t_mg0 = now_ns();
    if (interp->sysdict != NULL) {
        mark_visit_cb(interp->sysdict, &mw);
    }
    if (interp->builtins != NULL) {
        mark_visit_cb(interp->builtins, &mw);
    }
    if (interp->dict != NULL) {
        mark_visit_cb(interp->dict, &mw);
    }

    for (size_t i = 0; i < interp->types.builtins.num_initialized; i++) {
        managed_static_type_state *ts = &interp->types.builtins.initialized[i];
        if (ts->tp_dict != NULL) {
            mark_visit_cb(ts->tp_dict, &mw);
        }
        if (ts->tp_subclasses != NULL) {
            mark_visit_cb(ts->tp_subclasses, &mw);
        }
    }

    for (size_t i = 0; i < interp->types.for_extensions.num_initialized; i++) {
        managed_static_type_state *ts = &interp->types.for_extensions.initialized[i];
        if (ts->tp_dict != NULL) {
            mark_visit_cb(ts->tp_dict, &mw);
        }
        if (ts->tp_subclasses != NULL) {
            mark_visit_cb(ts->tp_subclasses, &mw);
        }
    }

    drain_mark_queue(&mw);
    mark_global_roots_ns = now_ns() - t_mg0;
    marked_global_roots = (int64_t)(visited.len);
    mark_global_edges = mw.edges;

    // 3. Scan thread stacks and c_stack_refs.
    (void)pyobj_vec_reserve(&stack_roots, 1024);
    int64_t t_ss0 = now_ns();
    collect_thread_stack_roots_stw(interp, &stack_roots, include_cycles ? &deferred_stack_counts : NULL, &sst);
    stack_scan_ns = now_ns() - t_ss0;

    // 3a. Mark from stack roots obeying the §9.1 private-container rule (do not descend into stack-only list/set).
    // Defer direct stack-held list/set candidates without marking them visited yet, so if any other stack root reaches
    // the same list/set through a heap edge, it is traversed normally under §9.1.
    mw.edges = 0;
    int64_t t_ms0 = now_ns();
    for (size_t i = 0; i < stack_roots.len; i++) {
        PyObject *sr_obj = stack_roots.data[i];
        if (pyobj_set_contains(&visited, sr_obj)) {
            continue;
        }

        TypeClass tc = classify_type(Py_TYPE(sr_obj), &kt);
        if (tc == TC_PRIV_WRITER) {
            (void)pyobj_vec_push(&deferred_priv_candidates, sr_obj);
            continue;
        }

        bool inserted = false;
        if (pyobj_set_insert(&visited, sr_obj, &inserted) && inserted) {
            (void)pyobj_vec_push(&queue, sr_obj);
        }
    }

    drain_mark_queue(&mw);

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

    mark_stack_rule91_ns = now_ns() - t_ms0;
    marked_with_stacks_rule91 = (int64_t)(visited.len);

    // 3b. Finish marking through stack-held private containers to match full stock mark-alive coverage.
    int64_t t_mp0 = now_ns();
    for (size_t i = 0; i < deferred_priv_roots.len; i++) {
        PyObject *pr = deferred_priv_roots.data[i];
        traverseproc trav = Py_TYPE(pr)->tp_traverse;
        if (trav != NULL) {
            trav(pr, mark_visit_cb, &mw);
        }
    }

    drain_mark_queue(&mw);
    mark_stack_priv_ns = now_ns() - t_mp0;
    marked_total = (int64_t)(visited.len);
    mark_stack_edges = mw.edges;

    // 4. Classify all tracked objects and separate unmarked non-frozen residue.
    (void)pyobj_vec_reserve(&residue, tracked_objs.len / 4 + 64);

    for (size_t i = 0; i < tracked_objs.len; i++) {
        PyObject *op = tracked_objs.data[i];
        PyTypeObject *tp = Py_TYPE(op);
        TypeClass tc = classify_type(tp, &kt);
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
    int64_t t_ra0 = now_ns();
    for (size_t i = 0; i < residue.len; i++) {
        EdgeCountArg ec = {0};
        traverseproc trav = Py_TYPE(residue.data[i])->tp_traverse;
        if (trav != NULL) {
            trav(residue.data[i], count_edge_cb, &ec);
        }
        residue_edges_all += ec.edges;
    }
    residue_traverse_all_ns = now_ns() - t_ra0;

    int64_t t_rf0 = now_ns();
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
    residue_traverse_foreign_ns = now_ns() - t_rf0;

    // 6. Optional read-only cycle deduction over residue.
    if (include_cycles) {
        cyc = analyze_residue_cycles_stw(interp, &residue, &deferred_stack_counts, sst.null_sp_frames > 0, &kt);
    }

    int64_t t_stwe0 = now_ns();
    _PyEval_StartTheWorld(interp);
    stw_exit_ns = now_ns() - t_stwe0;

    // 7. Cross-check total tracked objects via public PyUnstable_GC_VisitObjects (includes abandoned segments).
    int64_t visit_objects_total = 0;
    int64_t t_vo0 = now_ns();
    PyUnstable_GC_VisitObjects(visit_count_cb, &visit_objects_total);
    int64_t visit_objects_ns = now_ns() - t_vo0;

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
    ok = ok && dict_set_i64(timings, "stw_enter_ns", stw_enter_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw_exit_ns", stw_exit_ns) == 0;
    ok = ok && dict_set_i64(timings, "freelist_walk_ns", hst.freelist_walk_ns) == 0;
    ok = ok && dict_set_i64(timings, "block_scan_ns", hst.block_scan_ns) == 0;
    ok = ok && dict_set_i64(timings, "mark_global_roots_ns", mark_global_roots_ns) == 0;
    ok = ok && dict_set_i64(timings, "stack_scan_ns", stack_scan_ns) == 0;
    ok = ok && dict_set_i64(timings, "mark_stack_rule91_ns", mark_stack_rule91_ns) == 0;
    ok = ok && dict_set_i64(timings, "mark_stack_priv_ns", mark_stack_priv_ns) == 0;
    ok = ok && dict_set_i64(timings, "residue_traverse_all_ns", residue_traverse_all_ns) == 0;
    ok = ok && dict_set_i64(timings, "residue_traverse_foreign_ns", residue_traverse_foreign_ns) == 0;
    ok = ok && dict_set_i64(timings, "verify_residue_ns", cyc.verify_residue_ns) == 0;
    ok = ok && dict_set_i64(timings, "visit_objects_ns", visit_objects_ns) == 0;

    ok = ok && dict_set_i64(heap, "thread_count", thread_count) == 0;
    ok = ok && dict_set_i64(heap, "freeze_active", freeze_active) == 0;
    ok = ok && dict_set_i64(heap, "long_lived_total", long_lived_total) == 0;
    ok = ok && dict_set_i64(heap, "young_count", young_count) == 0;
    ok = ok && dict_set_i64(heap, "pages_gc", hst.pages_gc) == 0;
    ok = ok && dict_set_i64(heap, "pages_gc_pre", hst.pages_gc_pre) == 0;
    ok = ok && dict_set_i64(heap, "pages_all_live_fast", hst.pages_all_live_fast) == 0;
    ok = ok && dict_set_i64(heap, "pages_all_free_skip", hst.pages_all_free_skip) == 0;
    ok = ok && dict_set_i64(heap, "pages_bitmap_walk", hst.pages_bitmap_walk) == 0;
    ok = ok && dict_set_i64(heap, "total_capacity", hst.total_capacity) == 0;
    ok = ok && dict_set_i64(heap, "total_live_blocks", hst.total_live_blocks) == 0;
    ok = ok && dict_set_i64(heap, "total_free_blocks", hst.total_free_blocks) == 0;
    ok = ok && dict_set_i64(heap, "free_list_steps", hst.free_list_steps) == 0;
    ok = ok && dict_set_i64(heap, "delayed_free_blocks", hst.delayed_free_blocks) == 0;
    ok = ok && dict_set_i64(heap, "abandoned_segments", hst.abandoned_segments) == 0;
    ok = ok && dict_set_i64(heap, "tracked_active", hst.tracked_active) == 0;
    ok = ok && dict_set_i64(heap, "tracked_visit_objects", visit_objects_total) == 0;
    ok = ok && dict_set_i64(heap, "untracked_in_gc_heaps", hst.untracked_in_gc_heaps) == 0;
    ok = ok && dict_set_i64(heap, "frozen_count", hst.frozen_count) == 0;
    ok = ok && dict_set_i64(heap, "deferred_count", hst.deferred_count) == 0;
    ok = ok && dict_set_i64(heap, "gc_shared_bit_count", hst.gc_shared_bit_count) == 0;
    ok = ok && dict_set_i64(heap, "bitmap_mismatch_pages", hst.bitmap_mismatch_pages) == 0;

    ok = ok && dict_set_i64(refstate, "shared_zero", hst.shared_zero) == 0;
    ok = ok && dict_set_i64(refstate, "shared_init_nonzero", hst.shared_init_nonzero) == 0;
    ok = ok && dict_set_i64(refstate, "shared_maybe_weakref", hst.shared_maybe_weakref) == 0;
    ok = ok && dict_set_i64(refstate, "shared_queued", hst.shared_queued) == 0;
    ok = ok && dict_set_i64(refstate, "shared_merged", hst.shared_merged) == 0;
    ok = ok && dict_set_i64(refstate, "immortal_tracked", hst.immortal_tracked) == 0;

    ok = ok && dict_set_i64(marking, "marked_global_roots", marked_global_roots) == 0;
    ok = ok && dict_set_i64(marking, "marked_with_stacks_rule91", marked_with_stacks_rule91) == 0;
    ok = ok && dict_set_i64(marking, "marked_total", marked_total) == 0;
    ok = ok && dict_set_i64(marking, "only_via_stack_priv", marked_total - marked_with_stacks_rule91) == 0;
    ok = ok && dict_set_i64(marking, "stack_priv_lists_skipped", stack_priv_lists_skipped) == 0;
    ok = ok && dict_set_i64(marking, "stack_priv_sets_skipped", stack_priv_sets_skipped) == 0;
    ok = ok && dict_set_i64(marking, "mark_global_edges", mark_global_edges) == 0;
    ok = ok && dict_set_i64(marking, "mark_stack_edges", mark_stack_edges) == 0;
    ok = ok && dict_set_i64(marking, "residue_total", residue_total) == 0;
    ok = ok && dict_set_i64(marking, "residue_edges_all", residue_edges_all) == 0;
    ok = ok && dict_set_i64(marking, "residue_edges_foreign", residue_edges_foreign) == 0;

    ok = ok && dict_set_i64(stacks, "frames", sst.frames) == 0;
    ok = ok && dict_set_i64(stacks, "stack_slots", sst.stack_slots) == 0;
    ok = ok && dict_set_i64(stacks, "c_stack_refs", sst.c_stack_refs) == 0;
    ok = ok && dict_set_i64(stacks, "deferred_refs", sst.deferred_refs) == 0;
    ok = ok && dict_set_i64(stacks, "null_sp_frames", sst.null_sp_frames) == 0;

    ok = ok && dict_set_i64(cycles, "unreachable_total", cyc.unreachable_total) == 0;
    ok = ok && dict_set_i64(cycles, "components_total", cyc.components_total) == 0;
    ok = ok && dict_set_i64(cycles, "components_pure_priv", cyc.components_pure_priv) == 0;
    ok = ok && dict_set_i64(cycles, "objects_in_pure_priv_components", cyc.objects_in_pure_priv_components) == 0;
    ok = ok && dict_set_i64(cycles, "skipped_deferred", cyc.skipped_deferred ? 1 : 0) == 0;
    ok = ok && dict_set_steal(cycles, "unreachable_by_class", type_class_counts_to_dict(cyc.unreachable_by_class)) == 0;

    ok = ok && dict_set_steal(out, "timings", timings) == 0;
    ok = ok && dict_set_steal(out, "heap", heap) == 0;
    ok = ok && dict_set_steal(out, "refstate", refstate) == 0;
    ok = ok && dict_set_steal(out, "marking", marking) == 0;
    ok = ok && dict_set_steal(out, "stacks", stacks) == 0;
    ok = ok && dict_set_steal(out, "cycles", cycles) == 0;
    ok = ok && dict_set_steal(out, "all_by_class", type_class_counts_to_dict(all_by_class)) == 0;
    ok = ok && dict_set_steal(out, "marked_by_class", type_class_counts_to_dict(marked_by_class)) == 0;
    ok = ok && dict_set_steal(out, "residue_by_class", type_class_counts_to_dict(residue_by_class)) == 0;
    ok = ok && dict_set_steal(out, "top_foreign_all", foreign_map_to_top_list(&foreign_all_map, max_foreign)) == 0;
    ok = ok && dict_set_steal(out, "top_foreign_residue", foreign_map_to_top_list(&foreign_res_map, max_foreign)) == 0;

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


// === Measurement 6: Pin protocol throughput & residual refcount effects ===


typedef enum {
    PIN_STW = 0,
    PIN_TRY_INCREF_ONLY = 1,
    PIN_LOCK_PLAIN_INCREF = 2,
    PIN_LOCK_NEWREF_WITH_LOCK = 3,
} PinMode;


typedef struct {
    int64_t visited;
    int64_t edges_seen;
    int64_t skipped_untracked;
    int64_t skipped_seen;
    int64_t pins;
    int64_t pin_failed_shared_zero;
    int64_t pin_failed_other;
    int64_t locks_taken;
    int64_t qsbr_reports;
    int64_t unsupported_nodes;
    int64_t elapsed_ns;
} PinBenchStats;


typedef struct {
    const KnownTypes *kt;
    PinMode mode;
    PyObjSet *visited;
    PyObjVec *worklist;
    PinBenchStats *st;
} PinTraverseCtx;


static void
pin_handle_child_locked(PinTraverseCtx *ctx, PyObject *child)
{
    if (child == NULL) {
        return;
    }

    ctx->st->edges_seen++;

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&child->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0 || (bits & _PyGC_BITS_FROZEN) != 0) {
        ctx->st->skipped_untracked++;
        return;
    }

    if (pyobj_set_contains(ctx->visited, child)) {
        ctx->st->skipped_seen++;
        return;
    }

    if (!pyobj_vec_reserve(ctx->worklist, ctx->worklist->len + 1)) {
        return;
    }

    if (!pyobj_set_insert(ctx->visited, child, NULL)) {
        return;
    }

    if (ctx->mode == PIN_LOCK_PLAIN_INCREF) {
        Py_INCREF(child);
    }
    else {
        _Py_NewRefWithLock(child);
    }

    ctx->st->pins++;
    (void)pyobj_vec_push(ctx->worklist, child);
}


static void
pin_handle_child_try_incref(PinTraverseCtx *ctx, PyObject **slot)
{
    PyObject *child = _PyObject_CAST(_Py_atomic_load_ptr_acquire(slot));
    if (child == NULL) {
        return;
    }

    ctx->st->edges_seen++;

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&child->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0 || (bits & _PyGC_BITS_FROZEN) != 0) {
        ctx->st->skipped_untracked++;
        return;
    }

    if (pyobj_set_contains(ctx->visited, child)) {
        ctx->st->skipped_seen++;
        return;
    }

    if (!pyobj_vec_reserve(ctx->worklist, ctx->worklist->len + 1)) {
        return;
    }

    if (!_Py_TryIncrefCompare(slot, child)) {
        Py_ssize_t sh = _Py_atomic_load_ssize_relaxed(&child->ob_ref_shared);
        if (sh == 0) {
            ctx->st->pin_failed_shared_zero++;
        }
        else {
            ctx->st->pin_failed_other++;
        }
        return;
    }

    if (!pyobj_set_insert(ctx->visited, child, NULL)) {
        Py_DECREF(child);
        return;
    }

    ctx->st->pins++;
    (void)pyobj_vec_push(ctx->worklist, child);
}


static inline void
pin_visit_slot(PinTraverseCtx *ctx, PyObject **slot)
{
    if (ctx->mode == PIN_TRY_INCREF_ONLY) {
        pin_handle_child_try_incref(ctx, slot);
    }
    else {
        pin_handle_child_locked(ctx, *slot);
    }
}


static void
pin_walk_dict(PinTraverseCtx *ctx, PyObject *parent)
{
    PyDictObject *mp = (PyDictObject *)parent;
    PyDictKeysObject *dk = mp->ma_keys;
    PyDictValues *vals = mp->ma_values;
    Py_ssize_t n = dk->dk_nentries;

    if (vals != NULL) {
        for (Py_ssize_t i = 0; i < n; i++) {
            pin_visit_slot(ctx, &vals->values[i]);
        }
    }
    else if (DK_IS_UNICODE(dk)) {
        PyDictUnicodeEntry *ep = DK_UNICODE_ENTRIES(dk);
        for (Py_ssize_t i = 0; i < n; i++) {
            pin_visit_slot(ctx, &ep[i].me_value);
        }
    }
    else {
        PyDictKeyEntry *ep = DK_ENTRIES(dk);
        for (Py_ssize_t i = 0; i < n; i++) {
            pin_visit_slot(ctx, &ep[i].me_key);
            pin_visit_slot(ctx, &ep[i].me_value);
        }
    }
}


static void
pin_walk_list(PinTraverseCtx *ctx, PyObject *parent)
{
    Py_ssize_t n = Py_SIZE(parent);
    PyObject **items = _PyList_ITEMS(parent);

    if (items != NULL) {
        for (Py_ssize_t i = 0; i < n; i++) {
            pin_visit_slot(ctx, &items[i]);
        }
    }
}


static void
pin_walk_set(PinTraverseCtx *ctx, PyObject *parent)
{
    PySetObject *so = (PySetObject *)parent;
    Py_ssize_t mask = so->mask;
    setentry *tbl = so->table;

    for (Py_ssize_t i = 0; i <= mask; i++) {
        PyObject *key = tbl[i].key;
        if (key != NULL && key != _PySet_Dummy) {
            pin_visit_slot(ctx, &tbl[i].key);
        }
    }
}


static void
pin_walk_instance(PinTraverseCtx *ctx, PyObject *parent, PyTypeObject *tp)
{
    if (tp->tp_flags & Py_TPFLAGS_MANAGED_DICT) {
        PyDictObject *d = _PyObject_GetManagedDict(parent);
        if (d != NULL) {
            PyObject *dobj = (PyObject *)d;
            if (ctx->mode == PIN_TRY_INCREF_ONLY) {
                pin_handle_child_try_incref(ctx, (PyObject **)(_PyObject_ManagedDictPointer(parent)));
            }
            else {
                pin_handle_child_locked(ctx, dobj);
            }
        }
        else if (tp->tp_flags & Py_TPFLAGS_INLINE_VALUES) {
            PyDictValues *vals = _PyObject_InlineValues(parent);
            if (vals->valid) {
                uint8_t cap = vals->capacity;
                for (uint8_t i = 0; i < cap; i++) {
                    pin_visit_slot(ctx, &vals->values[i]);
                }
            }
        }
    }

    // Walk __slots__ along MRO (Py_T_OBJECT_EX / Py_T_OBJECT).
    PyObject *mro = tp->tp_mro;
    if (mro != NULL && PyTuple_Check(mro)) {
        Py_ssize_t mn = PyTuple_GET_SIZE(mro);
        for (Py_ssize_t k = 0; k < mn; k++) {
            PyTypeObject *base = (PyTypeObject *)(PyTuple_GET_ITEM(mro, k));
            PyMemberDef *mp = base->tp_members;
            if (mp == NULL) {
                continue;
            }

            for (; mp->name != NULL; mp++) {
                if (
                    (mp->type == Py_T_OBJECT_EX || mp->type == _Py_T_OBJECT) &&
                    (mp->flags & _Py_AFTER_ITEMS) == 0
                ) {
                    PyObject **slot = (PyObject **)((char *)parent + mp->offset);
                    pin_visit_slot(ctx, slot);
                }
            }
        }
    }
}


static void
traverse_safe_children_pin(PyObject *parent, PinTraverseCtx *ctx)
{
    PyTypeObject *tp = Py_TYPE(parent);

    // 1. Immutable tuple: lock-free even in lock modes!
    if (tp == &PyTuple_Type) {
        Py_ssize_t n = PyTuple_GET_SIZE(parent);
        PyObject **items = _PyTuple_ITEMS(parent);

        for (Py_ssize_t i = 0; i < n; i++) {
            pin_visit_slot(ctx, &items[i]);
        }

        return;
    }

    // 2. Immutable frozendict: lock-free, always combined table!
    if (tp == &PyFrozenDict_Type) {
        PyDictObject *mp = (PyDictObject *)parent;
        PyDictKeysObject *dk = mp->ma_keys;
        Py_ssize_t n = dk->dk_nentries;

        if (DK_IS_UNICODE(dk)) {
            PyDictUnicodeEntry *ep = DK_UNICODE_ENTRIES(dk);
            for (Py_ssize_t i = 0; i < n; i++) {
                pin_visit_slot(ctx, &ep[i].me_value);
            }
        }
        else {
            PyDictKeyEntry *ep = DK_ENTRIES(dk);
            for (Py_ssize_t i = 0; i < n; i++) {
                pin_visit_slot(ctx, &ep[i].me_key);
                pin_visit_slot(ctx, &ep[i].me_value);
            }
        }

        return;
    }

    // 3. Mutable dict.
    if (tp == &PyDict_Type) {
        if (ctx->mode == PIN_TRY_INCREF_ONLY) {
            pin_walk_dict(ctx, parent);
        }
        else {
            ctx->st->locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            pin_walk_dict(ctx, parent);
            Py_END_CRITICAL_SECTION();
        }

        return;
    }

    // 4. Mutable list.
    if (tp == &PyList_Type) {
        if (ctx->mode == PIN_TRY_INCREF_ONLY) {
            pin_walk_list(ctx, parent);
        }
        else {
            ctx->st->locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            pin_walk_list(ctx, parent);
            Py_END_CRITICAL_SECTION();
        }

        return;
    }

    // 5. Mutable set / immutable frozenset.
    if (tp == &PySet_Type || tp == &PyFrozenSet_Type) {
        if (ctx->mode == PIN_TRY_INCREF_ONLY || tp == &PyFrozenSet_Type) {
            pin_walk_set(ctx, parent);
        }
        else {
            ctx->st->locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            pin_walk_set(ctx, parent);
            Py_END_CRITICAL_SECTION();
        }

        return;
    }

    // 6. Python user class instances (subtype_traverse): inline values / managed dict + __slots__.
    if (ctx->kt->subtype_trav != NULL && tp->tp_traverse == ctx->kt->subtype_trav) {
        if (ctx->mode == PIN_TRY_INCREF_ONLY) {
            pin_walk_instance(ctx, parent, tp);
        }
        else {
            ctx->st->locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            pin_walk_instance(ctx, parent, tp);
            Py_END_CRITICAL_SECTION();
        }

        return;
    }

    ctx->st->unsupported_nodes++;
}


static PyObject *
py_gc_bench_pin(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs < 2 || nargs > 4) {
        PyErr_SetString(
            PyExc_TypeError,
            "gc_bench_pin(root, mode, sample_user_type=None, batch_qsbr=64)"
        );
        return NULL;
    }

    PyObject *root = args[0];
    const char *mode_s = PyUnicode_AsUTF8(args[1]);
    if (mode_s == NULL) {
        return NULL;
    }

    PinMode mode = PIN_STW;
    if (strcmp(mode_s, "stw") == 0) {
        mode = PIN_STW;
    }
    else if (strcmp(mode_s, "try_incref_only") == 0) {
        mode = PIN_TRY_INCREF_ONLY;
    }
    else if (strcmp(mode_s, "lock_plain_incref") == 0) {
        mode = PIN_LOCK_PLAIN_INCREF;
    }
    else if (strcmp(mode_s, "lock_newref_with_lock") == 0) {
        mode = PIN_LOCK_NEWREF_WITH_LOCK;
    }
    else {
        PyErr_Format(PyExc_ValueError, "unknown pin benchmark mode: %s", mode_s);
        return NULL;
    }

    PyObject *sample_user_type = (nargs >= 3 && args[2] != Py_None) ? args[2] : NULL;
    long batch_qsbr = 64;
    if (nargs >= 4) {
        batch_qsbr = PyLong_AsLong(args[3]);
        if (batch_qsbr == -1 && PyErr_Occurred()) {
            return NULL;
        }

        if (batch_qsbr < 1) {
            batch_qsbr = 1;
        }
    }

    KnownTypes kt = init_known_types(sample_user_type, NULL);
    PinBenchStats st = {0};

    AUTO_HSET(PyObjSet, pyobj_set) visited = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) worklist = {0};
    if (!pyobj_set_reserve(&visited, 65536) || !pyobj_vec_reserve(&worklist, 65536)) {
        return PyErr_NoMemory();
    }

    if (mode == PIN_STW) {
        PyInterpreterState *interp = PyInterpreterState_Get();
        MarkWork mw = {&visited, &worklist, 0};

        int64_t t0 = now_ns();
        _PyEval_StopTheWorld(interp);
        mark_visit_cb(root, &mw);
        drain_mark_queue(&mw);
        _PyEval_StartTheWorld(interp);

        st.elapsed_ns = now_ns() - t0;
        st.visited = (int64_t)(visited.len);
        st.edges_seen = mw.edges;
    }
    else {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)(PyThreadState_Get());
        PinTraverseCtx ctx = {&kt, mode, &visited, &worklist, &st};

        int64_t t0 = now_ns();
        if (pyobj_set_insert(&visited, root, NULL) && pyobj_vec_push(&worklist, root)) {
            Py_INCREF(root);
            st.pins++;
        }

        size_t head = 0;
        long since_qsbr = 0;
        while (head < worklist.len) {
            PyObject *cur = worklist.data[head++];
            st.visited++;
            traverse_safe_children_pin(cur, &ctx);
            Py_DECREF(cur);

            since_qsbr++;
            if (since_qsbr >= batch_qsbr) {
                since_qsbr = 0;
                if (ts->qsbr != NULL) {
                    _Py_qsbr_quiescent_state(ts->qsbr);
                    st.qsbr_reports++;
                }
            }
        }

        if (ts->qsbr != NULL) {
            _Py_qsbr_quiescent_state(ts->qsbr);
            st.qsbr_reports++;
        }

        st.elapsed_ns = now_ns() - t0;
    }

    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    bool ok = true;
    ok = ok && dict_set_i64(out, "visited", st.visited) == 0;
    ok = ok && dict_set_i64(out, "edges_seen", st.edges_seen) == 0;
    ok = ok && dict_set_i64(out, "skipped_untracked", st.skipped_untracked) == 0;
    ok = ok && dict_set_i64(out, "skipped_seen", st.skipped_seen) == 0;
    ok = ok && dict_set_i64(out, "pins", st.pins) == 0;
    ok = ok && dict_set_i64(out, "pin_failed_shared_zero", st.pin_failed_shared_zero) == 0;
    ok = ok && dict_set_i64(out, "pin_failed_other", st.pin_failed_other) == 0;
    ok = ok && dict_set_i64(out, "locks_taken", st.locks_taken) == 0;
    ok = ok && dict_set_i64(out, "qsbr_reports", st.qsbr_reports) == 0;
    ok = ok && dict_set_i64(out, "unsupported_nodes", st.unsupported_nodes) == 0;
    ok = ok && dict_set_i64(out, "elapsed_ns", st.elapsed_ns) == 0;

    if (!ok) {
        Py_DECREF(out);
        return NULL;
    }

    return out;
}
RT_METHOD(
    gc_bench_pin,
    py_gc_bench_pin,
    METH_FASTCALL,
    PyDoc_STR("Benchmark pin-and-traverse throughput and lock/shared-flag behavior.")
);


static PyObject *
py_gc_inspect_refstate(PyObject *module, PyObject *arg)
{
    (void)module;
    if (!PyList_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "gc_inspect_refstate expects a list");
        return NULL;
    }

    int64_t total = PyList_GET_SIZE(arg);
    int64_t owned_by_me = 0;
    int64_t unowned_tid0 = 0;
    int64_t uniquely_ref = 0;
    int64_t shared_zero = 0;
    int64_t shared_init_nz = 0;
    int64_t shared_maybe_wr = 0;
    int64_t shared_queued = 0;
    int64_t shared_merged = 0;
    int64_t gc_shared_bit = 0;

    for (Py_ssize_t i = 0; i < total; i++) {
        PyObject *op = PyList_GET_ITEM(arg, i);
        if (_Py_IsOwnedByCurrentThread(op)) {
            owned_by_me++;
        }
        else if (_Py_atomic_load_uintptr_relaxed(&op->ob_tid) == _Py_UNOWNED_TID) {
            unowned_tid0++;
        }

        if (_PyObject_IsUniquelyReferenced(op)) {
            uniquely_ref++;
        }
        if (_PyObject_GC_IS_SHARED(op)) {
            gc_shared_bit++;
        }

        Py_ssize_t sh = _Py_atomic_load_ssize_relaxed(&op->ob_ref_shared);
        if (sh == 0) {
            shared_zero++;
        }
        else {
            Py_ssize_t fl = sh & _Py_REF_SHARED_FLAG_MASK;
            if (fl == _Py_REF_SHARED_INIT) {
                shared_init_nz++;
            }
            else if (fl == _Py_REF_MAYBE_WEAKREF) {
                shared_maybe_wr++;
            }
            else if (fl == _Py_REF_QUEUED) {
                shared_queued++;
            }
            else {
                shared_merged++;
            }
        }
    }

    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    bool ok = true;
    ok = ok && dict_set_i64(out, "total", total) == 0;
    ok = ok && dict_set_i64(out, "owned_by_me", owned_by_me) == 0;
    ok = ok && dict_set_i64(out, "unowned_tid0", unowned_tid0) == 0;
    ok = ok && dict_set_i64(out, "uniquely_referenced", uniquely_ref) == 0;
    ok = ok && dict_set_i64(out, "gc_shared_bit", gc_shared_bit) == 0;
    ok = ok && dict_set_i64(out, "shared_zero", shared_zero) == 0;
    ok = ok && dict_set_i64(out, "shared_init_nonzero", shared_init_nz) == 0;
    ok = ok && dict_set_i64(out, "shared_maybe_weakref", shared_maybe_wr) == 0;
    ok = ok && dict_set_i64(out, "shared_queued", shared_queued) == 0;
    ok = ok && dict_set_i64(out, "shared_merged", shared_merged) == 0;

    if (!ok) {
        Py_DECREF(out);
        return NULL;
    }

    return out;
}
RT_METHOD(
    gc_inspect_refstate,
    py_gc_inspect_refstate,
    METH_O,
    PyDoc_STR("Inspect biased/shared refcount header states across a list of objects.")
);


static PyObject *
py_gc_bench_mutator_refops(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs != 2 || !PyList_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "gc_bench_mutator_refops(objs_list, rounds)");
        return NULL;
    }

    long rounds = PyLong_AsLong(args[1]);
    if (rounds == -1 && PyErr_Occurred()) {
        return NULL;
    }

    if (rounds < 1) {
        rounds = 1;
    }

    Py_ssize_t n = PyList_GET_SIZE(args[0]);
    PyObject **items = _PyList_ITEMS(args[0]);
    int64_t unique_hits = 0;

    int64_t t0 = now_ns();
    for (long r = 0; r < rounds; r++) {
        for (Py_ssize_t i = 0; i < n; i++) {
            PyObject *op = items[i];
            Py_INCREF(op);
            if (_PyObject_IsUniquelyReferenced(op)) {
                unique_hits++;
            }
            Py_DECREF(op);
        }
    }
    int64_t elapsed_ns = now_ns() - t0;

    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    if (
        dict_set_i64(out, "elapsed_ns", elapsed_ns) < 0 ||
        dict_set_i64(out, "ops", (int64_t)n * rounds) < 0 ||
        dict_set_i64(out, "unique_hits", unique_hits) < 0
    ) {
        Py_DECREF(out);
        return NULL;
    }

    return out;
}
RT_METHOD(
    gc_bench_mutator_refops,
    py_gc_bench_mutator_refops,
    METH_FASTCALL,
    PyDoc_STR("Benchmark owner-thread Py_INCREF/Py_DECREF pairs across a list of objects.")
);


// === Measurement 7: QSBR backlog telemetry & hold test ===


typedef struct {
    uint64_t wr_seq;
    uint64_t rd_seq;
    uint64_t max_lag;
    int64_t thread_count;
    int64_t attached;
    int64_t offline;
    int64_t deferred_count;
    uint64_t deferred_memory;
    uint64_t deferred_page_memory;
    int64_t delayed_pages;
    int64_t thread_free_chunks;
    int64_t interp_free_chunks;
} QsbrSnapshot;


static QsbrSnapshot
sample_qsbr_state(PyInterpreterState *interp, bool world_stopped)
{
    QsbrSnapshot qs = {0};
    qs.wr_seq = _Py_atomic_load_uint64_acquire(&interp->qsbr.wr_seq);
    qs.rd_seq = _Py_atomic_load_uint64_acquire(&interp->qsbr.rd_seq);
    qs.delayed_pages = world_stopped ? 0 : -1;
    qs.thread_free_chunks = world_stopped ? 0 : -1;

    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;
        qs.thread_count++;

        if (ts->qsbr != NULL) {
            uint64_t seq = _Py_atomic_load_uint64_relaxed(&ts->qsbr->seq);
            if (seq == QSBR_OFFLINE) {
                qs.offline++;
            }
            else {
                qs.attached++;
                if (QSBR_LT(seq, qs.wr_seq)) {
                    uint64_t lag = qs.wr_seq - seq;
                    if (lag > qs.max_lag) {
                        qs.max_lag = lag;
                    }
                }
            }

            qs.deferred_count += __atomic_load_n(&ts->qsbr->deferred_count, __ATOMIC_RELAXED);
            qs.deferred_memory += (uint64_t)(__atomic_load_n(&ts->qsbr->deferred_memory, __ATOMIC_RELAXED));
            qs.deferred_page_memory += (uint64_t)(__atomic_load_n(&ts->qsbr->deferred_page_memory, __ATOMIC_RELAXED));
        }

        if (world_stopped) {
            if (ts->mimalloc.initialized) {
                struct llist_node *node = NULL;
                llist_for_each(node, &ts->mimalloc.page_list) {
                    qs.delayed_pages++;
                }
            }

            struct llist_node *fnode = NULL;
            llist_for_each(fnode, &ts->mem_free_queue) {
                qs.thread_free_chunks++;
            }
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    PyMutex_Lock(&interp->mem_free_queue.mutex);
    {
        struct llist_node *node = NULL;
        llist_for_each(node, &interp->mem_free_queue.head) {
            qs.interp_free_chunks++;
        }
    }
    PyMutex_Unlock(&interp->mem_free_queue.mutex);

    return qs;
}


static PyObject *
qsbr_snapshot_to_dict(const QsbrSnapshot *qs)
{
    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    bool ok = true;
    ok = ok && dict_set_u64(out, "wr_seq", qs->wr_seq) == 0;
    ok = ok && dict_set_u64(out, "rd_seq", qs->rd_seq) == 0;
    ok = ok && dict_set_u64(out, "max_lag", qs->max_lag) == 0;
    ok = ok && dict_set_i64(out, "thread_count", qs->thread_count) == 0;
    ok = ok && dict_set_i64(out, "attached_threads", qs->attached) == 0;
    ok = ok && dict_set_i64(out, "offline_threads", qs->offline) == 0;
    ok = ok && dict_set_i64(out, "deferred_count", qs->deferred_count) == 0;
    ok = ok && dict_set_u64(out, "deferred_memory", qs->deferred_memory) == 0;
    ok = ok && dict_set_u64(out, "deferred_page_memory", qs->deferred_page_memory) == 0;
    ok = ok && dict_set_i64(out, "delayed_pages", qs->delayed_pages) == 0;
    ok = ok && dict_set_i64(out, "thread_free_chunks", qs->thread_free_chunks) == 0;
    ok = ok && dict_set_i64(out, "interp_free_chunks", qs->interp_free_chunks) == 0;

    if (!ok) {
        Py_DECREF(out);
        return NULL;
    }

    return out;
}


static PyObject *
py_gc_qsbr_stats(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 1) {
        PyErr_SetString(PyExc_TypeError, "gc_qsbr_stats() takes at most 1 argument (stw)");
        return NULL;
    }

    bool use_stw = false;
    if (nargs == 1) {
        int b = PyObject_IsTrue(args[0]);
        if (b < 0) {
            return NULL;
        }
        use_stw = (b != 0);
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    QsbrSnapshot qs;
    if (use_stw) {
        _PyEval_StopTheWorld(interp);
        qs = sample_qsbr_state(interp, true);
        _PyEval_StartTheWorld(interp);
    }
    else {
        qs = sample_qsbr_state(interp, false);
    }

    return qsbr_snapshot_to_dict(&qs);
}
RT_METHOD(
    gc_qsbr_stats,
    py_gc_qsbr_stats,
    METH_FASTCALL,
    PyDoc_STR("Snapshot interpreter and per-thread QSBR sequence and delayed-free backlog counters.")
);


static PyObject *
py_gc_qsbr_hold(PyObject *module, PyObject *arg)
{
    (void)module;
    double hold_ms = PyFloat_AsDouble(arg);
    if (hold_ms == -1.0 && PyErr_Occurred()) {
        return NULL;
    }

    if (hold_ms < 0.0) {
        hold_ms = 0.0;
    }

    if (hold_ms > 500.0) {
        hold_ms = 500.0;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyThreadStateImpl *ts = (_PyThreadStateImpl *)(PyThreadState_Get());

    int64_t t0 = now_ns();
    uint64_t start_seq = 0;
    if (ts->qsbr != NULL) {
        _Py_qsbr_quiescent_state(ts->qsbr);
        start_seq = _Py_atomic_load_uint64_relaxed(&ts->qsbr->seq);
    }

    if (hold_ms > 0.0) {
        int64_t total_ns = (int64_t)(hold_ms * 1000000.0);
        struct timespec req = {total_ns / INT64_C(1000000000), total_ns % INT64_C(1000000000)};
        (void)nanosleep(&req, NULL);
    }

    int64_t hold_ns = now_ns() - t0;

    // Sample exact peak QSBR backlog across all threads BEFORE releasing our held sequence!
    // Because this thread is the STW initiator, stopping the other threads cannot deadlock with our own sleep.
    _PyEval_StopTheWorld(interp);
    QsbrSnapshot peak = sample_qsbr_state(interp, true);
    _PyEval_StartTheWorld(interp);

    if (ts->qsbr != NULL) {
        _Py_qsbr_quiescent_state(ts->qsbr);
    }

    PyObject *out = qsbr_snapshot_to_dict(&peak);
    if (out == NULL) {
        return NULL;
    }

    if (
        dict_set_i64(out, "hold_ns", hold_ns) < 0 ||
        dict_set_u64(out, "start_seq", start_seq) < 0
    ) {
        Py_DECREF(out);
        return NULL;
    }

    return out;
}
RT_METHOD(
    gc_qsbr_hold,
    py_gc_qsbr_hold,
    METH_O,
    PyDoc_STR("Hold an attached QSBR read-side section for up to 500ms, sample exact peak backlog under STW, then report quiescence.")
);


// === Symbol visibility recon ===


static PyObject *
py_gc_symbol_recon(PyObject *module, PyObject *Py_UNUSED(ignored))
{
    (void)module;
    static const char *const symbols[] = {
        "_PyEval_StopTheWorld",
        "_PyEval_StartTheWorld",
        "_PyEval_StopTheWorldAll",
        "_PyEval_StartTheWorldAll",
        "_PyThreadState_New",
        "_PyGC_VisitFrameStack",
        "_PyGC_VisitStackRef",
        "_PyWeakref_ClearRef",
        "PyUnstable_GC_VisitObjects",
        "PyRefTracer_SetTracer",
        "PyCriticalSection_Begin",
        "_Py_RunGC",
        "_Py_ScheduleGC",
        "_PyGC_Collect",
        "_Py_ExplicitMergeRefcount",
        "_Py_brc_merge_refcounts",
        "_PyObject_MergePerThreadRefcounts",
        "mi_heap_visit_blocks",
        "mi_abandoned_visit_blocks",
    };

    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    for (size_t i = 0; i < sizeof(symbols) / sizeof(symbols[0]); i++) {
        void *addr = dlsym(RTLD_DEFAULT, symbols[i]);
        if (dict_set_u64(out, symbols[i], (uintptr_t)addr) < 0) {
            Py_DECREF(out);
            return NULL;
        }
    }

    return out;
}
RT_METHOD(
    gc_symbol_recon,
    py_gc_symbol_recon,
    METH_NOARGS,
    PyDoc_STR("Probe dynamic symbol visibility (dlsym RTLD_DEFAULT) of CPython GC internals.")
);


// === Layer 1: 2-Level Side-Table Mark Bitmap & Safe Concurrent Marker ===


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
mark_bitmap_init(MarkBitmap *bm)
{
    memset(bm, 0, sizeof(*bm));
    bm->last_key = MB_EMPTY_KEY;
}


static void
mark_bitmap_free(MarkBitmap *bm)
{
    for (size_t i = 0; i < bm->chunks.len; i++) {
        free(bm->chunks.data[i]);
    }

    u64ptr_vec_free(&bm->chunks);
    free(bm->entries);

    bm->entries = NULL;
    bm->entries_cap = 0;
    bm->last_key = MB_EMPTY_KEY;
    bm->last_words = NULL;
    bm->bits_set = 0;
    bm->oom = false;
}


static inline size_t
mark_bitmap_hash_key(uint64_t key, size_t mask)
{
    uint64_t h = key * UINT64_C(0x9e3779b97f4a7c15);
    h ^= (h >> 32);
    return (size_t)h & mask;
}


static const uint64_t *
mark_bitmap_find_chunk(const MarkBitmap *bm, uint64_t key)
{
    if (bm->entries_cap == 0) {
        return NULL;
    }

    const size_t mask = bm->entries_cap - 1;
    size_t idx = mark_bitmap_hash_key(key, mask);

    for (;;) {
        const MarkDirEntry *e = &bm->entries[idx];
        if (e->key == key) {
            return e->words;
        }

        if (e->key == MB_EMPTY_KEY) {
            return NULL;
        }

        idx = (idx + 1) & mask;
    }
}


static inline bool
mark_bitmap_test_cached(
    const MarkBitmap *bm,
    const void *p,
    uint64_t *cache_key,
    const uint64_t **cache_words
) {
    uintptr_t addr = (uintptr_t)p;
    uint64_t key = (uint64_t)(addr >> MB_CHUNK_KEY_SHIFT);
    const uint64_t *words = (key == *cache_key) ? *cache_words : mark_bitmap_find_chunk(bm, key);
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


static bool
mark_bitmap_grow_directory(MarkBitmap *bm, size_t new_cap)
{
    MarkDirEntry *next = (MarkDirEntry *)malloc(new_cap * sizeof(MarkDirEntry));
    if (next == NULL) {
        bm->oom = true;
        return false;
    }

    for (size_t i = 0; i < new_cap; i++) {
        next[i].key = MB_EMPTY_KEY;
        next[i].words = NULL;
    }

    const size_t mask = new_cap - 1;
    for (size_t i = 0; i < bm->entries_cap; i++) {
        const MarkDirEntry *e = &bm->entries[i];
        if (e->key == MB_EMPTY_KEY) {
            continue;
        }

        size_t idx = mark_bitmap_hash_key(e->key, mask);
        while (next[idx].key != MB_EMPTY_KEY) {
            idx = (idx + 1) & mask;
        }
        next[idx] = *e;
    }

    free(bm->entries);
    bm->entries = next;
    bm->entries_cap = new_cap;
    return true;
}


static uint64_t *
mark_bitmap_get_or_alloc_chunk(MarkBitmap *bm, uint64_t key)
{
    if (key == bm->last_key && bm->last_words != NULL) {
        return bm->last_words;
    }

    if (bm->entries_cap == 0) {
        if (!mark_bitmap_grow_directory(bm, 256)) {
            return NULL;
        }
    }
    else if ((bm->chunks.len + 1) * 2 >= bm->entries_cap) {
        if (!mark_bitmap_grow_directory(bm, bm->entries_cap * 2)) {
            return NULL;
        }
    }

    const size_t mask = bm->entries_cap - 1;
    size_t idx = mark_bitmap_hash_key(key, mask);

    for (;;) {
        MarkDirEntry *e = &bm->entries[idx];
        if (e->key == key) {
            bm->last_key = key;
            bm->last_words = e->words;
            return e->words;
        }

        if (e->key == MB_EMPTY_KEY) {
            uint64_t *words = (uint64_t *)calloc(MB_CHUNK_WORDS, sizeof(uint64_t));
            if (words == NULL) {
                bm->oom = true;
                return NULL;
            }

            if (!u64ptr_vec_push(&bm->chunks, words)) {
                free(words);
                bm->oom = true;
                return NULL;
            }

            e->key = key;
            e->words = words;
            bm->last_key = key;
            bm->last_words = words;
            return words;
        }

        idx = (idx + 1) & mask;
    }
}


static inline bool
mark_bitmap_test_and_set(MarkBitmap *bm, const void *p)
{
    uintptr_t addr = (uintptr_t)p;
    uint64_t key = (uint64_t)(addr >> MB_CHUNK_KEY_SHIFT);
    uint64_t *words = mark_bitmap_get_or_alloc_chunk(bm, key);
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
mark_bitmap_bytes_used(const MarkBitmap *bm)
{
    return bm->chunks.len * MB_CHUNK_WORDS * sizeof(uint64_t) + bm->entries_cap * sizeof(MarkDirEntry);
}


static inline PyObject **
computed_dict_ptr(PyObject *obj, PyTypeObject *tp)
{
    Py_ssize_t dictoff = tp->tp_dictoffset;
    if (dictoff == 0) {
        return NULL;
    }

    if (dictoff > 0) {
        return (PyObject **)((char *)obj + dictoff);
    }

    Py_ssize_t sz = Py_SIZE(obj);
    if (sz < 0) {
        sz = -sz;
    }

    Py_ssize_t size = (tp->tp_basicsize + sz * tp->tp_itemsize + 7) & ~(Py_ssize_t)7;
    return (PyObject **)((char *)obj + size + dictoff);
}


static inline char *
member_slot_ptr(PyObject *obj, const PyMemberDef *mp)
{
    char *addr = (char *)obj + mp->offset;
    if ((mp->flags & _Py_AFTER_ITEMS) != 0) {
        Py_ssize_t extra = Py_TYPE(obj)->tp_itemsize * Py_SIZE(obj);
        extra = (extra + 7) & ~(Py_ssize_t)7;
        addr += extra;
    }

    return addr;
}


typedef void (*SweepBlockFn)(const uint8_t *blk_ptr, size_t obj_offset, void *ctx);


static void
sweep_page_unmarked_stw(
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
    mark_freelist_chain(page, page->free, start, bsize, cap, free_bits, &steps, &mfree);
    mark_freelist_chain(page, page->local_free, start, bsize, cap, free_bits, &steps, &mfree);
    mark_freelist_chain(page, tf, start, bsize, cap, free_bits, &steps, &mfree);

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


static bool
marker_init(ConcurrentMarker *m, PyInterpreterState *interp, const KnownTypes *kt)
{
    memset(m, 0, sizeof(*m));
    m->interp = interp;
    m->kt = *kt;
    mark_bitmap_init(&m->bitmap);

    if (!pyobj_vec_reserve(&m->worklist, 65536)) {
        m->oom = true;
        return false;
    }

    return true;
}


static void
marker_free(ConcurrentMarker *m)
{
    // Release any pinned refs still on worklist (e.g. after OOM early exit).
    for (size_t i = 0; i < m->worklist.len; i++) {
        Py_DECREF(m->worklist.data[i]);
    }

    pyobj_vec_free(&m->worklist);
    mark_bitmap_free(&m->bitmap);
}


static inline bool
marker_failed(const ConcurrentMarker *m)
{
    return m->oom || m->bitmap.oom;
}


// Must be called only when `child` is guaranteed alive by STW or a held lock / immutable parent pin.
static inline void
marker_visit_child(ConcurrentMarker *m, PyObject *child)
{
    if (child == NULL || marker_failed(m)) {
        return;
    }

    m->st.edges_seen++;

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&child->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        m->st.skipped_untracked++;
        return;
    }

    if (!pyobj_vec_reserve(&m->worklist, m->worklist.len + 1)) {
        m->oom = true;
        return;
    }

    if (!mark_bitmap_test_and_set(&m->bitmap, child)) {
        if (!m->bitmap.oom) {
            m->st.skipped_marked++;
        }
        return;
    }

    Py_INCREF(child);
    m->st.pins++;
    (void)pyobj_vec_push(&m->worklist, child);
}


static inline bool
marker_enqueue_root_stw(ConcurrentMarker *m, PyObject *obj)
{
    if (obj == NULL || marker_failed(m)) {
        return false;
    }

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        return false;
    }

    if (!pyobj_vec_reserve(&m->worklist, m->worklist.len + 1)) {
        m->oom = true;
        return false;
    }

    if (!mark_bitmap_test_and_set(&m->bitmap, obj)) {
        return false;
    }

    Py_INCREF(obj);
    m->st.pins++;
    (void)pyobj_vec_push(&m->worklist, obj);
    return true;
}


static inline void
marker_pin_global(ConcurrentMarker *m, PyObject *obj)
{
    if (marker_enqueue_root_stw(m, obj)) {
        m->st.global_roots_pinned++;
    }
}


static inline void
marker_pin_stackref(ConcurrentMarker *m, _PyStackRef sr)
{
    PyObject *obj = stackref_to_obj_or_null(sr);
    if (obj == NULL) {
        return;
    }

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        return;
    }

    if (classify_type(Py_TYPE(obj), &m->kt) == TC_PRIV_WRITER) {
        // Leave unmarked during STW #1: if reachable via any heap edge it will be discovered and safely
        // traversed during concurrent mark; if strictly stack-only it stays untouched until STW #2.
        m->st.stack_priv_roots_skipped++;
        return;
    }

    if (marker_enqueue_root_stw(m, obj)) {
        m->st.stack_roots_pinned++;
    }
}


static void
marker_snapshot_roots_stw(ConcurrentMarker *m)
{
    PyInterpreterState *interp = m->interp;

    int64_t t0 = now_ns();
    _PyEval_StopTheWorld(interp);
    int64_t t1 = now_ns();
    m->st.stw1_enter_ns = t1 - t0;

    marker_pin_global(m, interp->sysdict);
    marker_pin_global(m, interp->builtins);
    marker_pin_global(m, interp->dict);

    for (size_t i = 0; i < interp->types.builtins.num_initialized; i++) {
        managed_static_type_state *mts = &interp->types.builtins.initialized[i];
        marker_pin_global(m, mts->tp_dict);
        marker_pin_global(m, mts->tp_subclasses);
    }

    for (size_t i = 0; i < interp->types.for_extensions.num_initialized; i++) {
        managed_static_type_state *mts = &interp->types.for_extensions.initialized[i];
        marker_pin_global(m, mts->tp_dict);
        marker_pin_global(m, mts->tp_subclasses);
    }

    // Pin live thread stack roots, skipping direct stack-only list/set containers per §9.1.
    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;

        for (_PyInterpreterFrame *f = t->current_frame; f != NULL; f = f->previous) {
            if (f->owner > FRAME_OWNED_BY_FRAME_OBJECT || f->stackpointer == NULL) {
                continue;
            }

            marker_pin_stackref(m, f->f_funcobj);
            marker_pin_stackref(m, f->f_executable);

            for (_PyStackRef *p = f->localsplus; p < f->stackpointer; p++) {
                marker_pin_stackref(m, *p);
            }
        }

        for (_PyCStackRef *cr = ts->c_stack_refs; cr != NULL; cr = cr->next) {
            marker_pin_stackref(m, cr->ref);
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    int64_t t2 = now_ns();
    m->st.stw1_roots_ns = t2 - t1;
    _PyEval_StartTheWorld(interp);
    m->st.stw1_exit_ns = now_ns() - t2;
}


static inline void
marker_walk_tuple_items(ConcurrentMarker *m, PyObject *parent)
{
    Py_ssize_t n = PyTuple_GET_SIZE(parent);
    PyObject **items = _PyTuple_ITEMS(parent);

    for (Py_ssize_t i = 0; i < n; i++) {
        if (i + 4 < n && items[i + 4] != NULL) {
            __builtin_prefetch(items[i + 4], 0, 1);
        }
        marker_visit_child(m, items[i]);
    }
}


static inline void
marker_walk_dict_contents(ConcurrentMarker *m, PyObject *parent)
{
    PyDictObject *mp = (PyDictObject *)parent;
    PyDictKeysObject *dk = mp->ma_keys;
    PyDictValues *vals = mp->ma_values;
    Py_ssize_t n = dk->dk_nentries;

    if (vals != NULL) {
        for (Py_ssize_t i = 0; i < n; i++) {
            if (i + 4 < n && vals->values[i + 4] != NULL) {
                __builtin_prefetch(vals->values[i + 4], 0, 1);
            }
            marker_visit_child(m, vals->values[i]);
        }
    }
    else if (DK_IS_UNICODE(dk)) {
        PyDictUnicodeEntry *ep = DK_UNICODE_ENTRIES(dk);
        for (Py_ssize_t i = 0; i < n; i++) {
            if (i + 4 < n && ep[i + 4].me_value != NULL) {
                __builtin_prefetch(ep[i + 4].me_value, 0, 1);
            }
            marker_visit_child(m, ep[i].me_value);
        }
    }
    else {
        PyDictKeyEntry *ep = DK_ENTRIES(dk);
        for (Py_ssize_t i = 0; i < n; i++) {
            marker_visit_child(m, ep[i].me_key);
            marker_visit_child(m, ep[i].me_value);
        }
    }
}


static inline void
marker_walk_list_contents(ConcurrentMarker *m, PyObject *parent)
{
    Py_ssize_t n = Py_SIZE(parent);
    PyObject **items = _PyList_ITEMS(parent);
    if (items == NULL) {
        return;
    }

    for (Py_ssize_t i = 0; i < n; i++) {
        if (i + 4 < n && items[i + 4] != NULL) {
            __builtin_prefetch(items[i + 4], 0, 1);
        }
        marker_visit_child(m, items[i]);
    }
}


static inline void
marker_walk_set_contents(ConcurrentMarker *m, PyObject *parent)
{
    PySetObject *so = (PySetObject *)parent;
    Py_ssize_t mask = so->mask;
    setentry *tbl = so->table;

    for (Py_ssize_t i = 0; i <= mask; i++) {
        PyObject *key = tbl[i].key;
        if (key != NULL && key != _PySet_Dummy) {
            marker_visit_child(m, key);
        }
    }
}


static inline void
marker_walk_object_dict_locked(ConcurrentMarker *m, PyObject *parent, PyTypeObject *tp)
{
    if ((tp->tp_flags & Py_TPFLAGS_MANAGED_DICT) != 0) {
        PyDictObject *d = _PyObject_GetManagedDict(parent);
        if (d != NULL) {
            marker_visit_child(m, (PyObject *)d);
        }
        else if ((tp->tp_flags & Py_TPFLAGS_INLINE_VALUES) != 0) {
            PyDictValues *vals = _PyObject_InlineValues(parent);
            if (vals->valid) {
                uint8_t cap = vals->capacity;
                for (uint8_t i = 0; i < cap; i++) {
                    if (i + 4 < cap && vals->values[i + 4] != NULL) {
                        __builtin_prefetch(vals->values[i + 4], 0, 1);
                    }
                    marker_visit_child(m, vals->values[i]);
                }
            }
        }
    }
    else if (tp->tp_dictoffset != 0) {
        PyObject **dp = computed_dict_ptr(parent, tp);
        if (dp != NULL) {
            PyObject *d = _PyObject_CAST(_Py_atomic_load_ptr_acquire(dp));
            marker_visit_child(m, d);
        }
    }
}


static void
marker_walk_subtype_unlocked(ConcurrentMarker *m, PyObject *parent, PyTypeObject *tp)
{
    // Exact mirror of CPython 3.15.3t `subtype_traverse`, running while `Py_BEGIN_CRITICAL_SECTION(parent)` is held.
    PyTypeObject *base = tp;
    while (base != NULL && base->tp_traverse == m->kt.subtype_trav) {
        Py_ssize_t nslots = Py_SIZE(base);
        if (nslots > 0) {
            PyMemberDef *mp = (PyMemberDef *)(PyObject_GetItemData((PyObject *)base));
            for (Py_ssize_t i = 0; i < nslots; i++) {
                if (mp[i].type == Py_T_OBJECT_EX || mp[i].type == _Py_T_OBJECT) {
                    PyObject **slot = (PyObject **)(member_slot_ptr(parent, &mp[i]));
                    marker_visit_child(m, *slot);
                }
            }
        }

        base = base->tp_base;
    }

    // Visit `__dict__` / inline values whether introduced by Python subclass or inherited from a C base (e.g. ast.AST).
    marker_walk_object_dict_locked(m, parent, tp);

    if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
        marker_visit_child(m, (PyObject *)tp);
    }

    if (base == NULL || base->tp_traverse == NULL) {
        return;
    }

    if ((base->tp_flags & Py_TPFLAGS_DICT_SUBCLASS) != 0 || base == &PyFrozenDict_Type) {
        marker_walk_dict_contents(m, parent);
    }
    else if (base == &PyList_Type) {
        marker_walk_list_contents(m, parent);
    }
    else if (base == &PySet_Type || base == &PyFrozenSet_Type) {
        marker_walk_set_contents(m, parent);
    }
    else if ((base->tp_flags & Py_TPFLAGS_TUPLE_SUBCLASS) != 0) {
        marker_walk_tuple_items(m, parent);
    }
    else {
        m->st.skipped_foreign++;
    }
}


static int
marker_dictproxy_visit_cb(PyObject *child, void *arg)
{
    marker_visit_child((ConcurrentMarker *)arg, child);
    return 0;
}


static void
marker_traverse_concurrent(ConcurrentMarker *m, PyObject *parent)
{
    PyTypeObject *tp = Py_TYPE(parent);

    // --- Strictly immutable objects: zero locks needed (parent is strongly pinned) ---

    if (tp == &PyTuple_Type) {
        m->st.lockfree_nodes++;
        marker_walk_tuple_items(m, parent);
        return;
    }

    if (tp == &PyFrozenDict_Type) {
        m->st.lockfree_nodes++;
        marker_walk_dict_contents(m, parent);
        return;
    }

    if (tp == &PyFrozenSet_Type) {
        m->st.lockfree_nodes++;
        marker_walk_set_contents(m, parent);
        return;
    }

    if (tp == &PyMethod_Type) {
        m->st.lockfree_nodes++;
        PyMethodObject *mo = (PyMethodObject *)parent;
        marker_visit_child(m, mo->im_func);
        marker_visit_child(m, mo->im_self);
        return;
    }

    if (tp == &PyCode_Type) {
        m->st.lockfree_nodes++;
        PyCodeObject *co = (PyCodeObject *)parent;
        marker_visit_child(m, co->co_consts);
        return;
    }

    if (tp == &PySlice_Type) {
        m->st.lockfree_nodes++;
        PySliceObject *sl = (PySliceObject *)parent;
        marker_visit_child(m, sl->start);
        marker_visit_child(m, sl->stop);
        marker_visit_child(m, sl->step);
        return;
    }

    if (tp == &PyCFunction_Type || tp == &PyCMethod_Type) {
        m->st.lockfree_nodes++;
        PyCFunctionObject *cf = (PyCFunctionObject *)parent;
        marker_visit_child(m, cf->m_self);
        marker_visit_child(m, cf->m_module);

        if (tp == &PyCMethod_Type) {
            PyCMethodObject *cm = (PyCMethodObject *)parent;
            marker_visit_child(m, (PyObject *)(cm->mm_class));
        }

        return;
    }

    if (
        tp == &PyMethodDescr_Type ||
        tp == &PyMemberDescr_Type ||
        tp == &PyGetSetDescr_Type ||
        tp == &PyWrapperDescr_Type ||
        tp == &PyClassMethodDescr_Type
    ) {
        m->st.lockfree_nodes++;
        PyDescrObject *d = (PyDescrObject *)parent;
        marker_visit_child(m, (PyObject *)(d->d_type));
        return;
    }

    if (tp == &PyDictProxy_Type) {
        // `mappingproxy` has no setters or lazy fields; its underlying mapping is immutable after `tp_new`.
        m->st.lockfree_nodes++;
        tp->tp_traverse(parent, marker_dictproxy_visit_cb, m);
        return;
    }

    // --- Mutable objects with verified critical-section / STW locking ---

    if (tp == &PyDict_Type) {
        m->st.locks_taken++;
        Py_BEGIN_CRITICAL_SECTION(parent);
        marker_walk_dict_contents(m, parent);
        Py_END_CRITICAL_SECTION();
        return;
    }

    if (tp == &PyList_Type) {
        m->st.locks_taken++;
        Py_BEGIN_CRITICAL_SECTION(parent);
        marker_walk_list_contents(m, parent);
        Py_END_CRITICAL_SECTION();
        return;
    }

    if (tp == &PySet_Type) {
        // CPython 3.15t PEP 649 (`__conditional_annotations__`, `Python/codegen.c:5734`) stores an exact `set`
        // into a published module/class dict and mutates it via unlocked `SET_ADD` -> `_PySet_AddTakeRef` ->
        // `set_add_entry_takeref` (including `set_table_resize`, which transiently sets `so->table = NULL` and
        // frees `oldtable` without QSBR when `!SET_IS_SHARED(so)`). Per `gh-154902`, user code can also rebind
        // `__conditional_annotations__` to any exact `set`. Defer exact `set` contents to STW #2 (`frozenset` is
        // immutable and `set` subclasses are rejected by `SET_ADD`'s `PySet_CheckExact` guard).
        m->st.skipped_set++;
        return;
    }

    if (tp == &PyCell_Type) {
        m->st.locks_taken++;
        Py_BEGIN_CRITICAL_SECTION(parent);
        PyCellObject *cell = (PyCellObject *)parent;
        PyObject *ref = _PyObject_CAST(_Py_atomic_load_ptr_acquire(&cell->ob_ref));
        marker_visit_child(m, ref);
        Py_END_CRITICAL_SECTION();
        return;
    }

    if (tp == &PyFunction_Type) {
        // `func_defaults`/`func_kwdefaults`/`func_code` mutate under STW (cannot run while we are attached);
        // `func_dict`/`func_doc`/`func_module`/`func_annotations`/`func_annotate`/`func_typeparams` lock ob_mutex.
        m->st.locks_taken++;
        Py_BEGIN_CRITICAL_SECTION(parent);
        PyFunctionObject *fn = (PyFunctionObject *)parent;
        marker_visit_child(m, fn->func_code);
        marker_visit_child(m, fn->func_globals);
        marker_visit_child(m, fn->func_builtins);
        marker_visit_child(m, fn->func_module);
        marker_visit_child(m, fn->func_defaults);
        marker_visit_child(m, fn->func_kwdefaults);
        marker_visit_child(m, fn->func_doc);
        marker_visit_child(m, fn->func_dict);
        marker_visit_child(m, fn->func_closure);
        marker_visit_child(m, fn->func_annotations);
        marker_visit_child(m, fn->func_annotate);
        marker_visit_child(m, fn->func_typeparams);
        Py_END_CRITICAL_SECTION();
        return;
    }

    if (tp == &PyModule_Type) {
        m->st.locks_taken++;
        Py_BEGIN_CRITICAL_SECTION(parent);
        PyModuleObject *mod = (PyModuleObject *)parent;
        marker_visit_child(m, mod->md_dict);
        if (mod->md_state_traverse != NULL) {
            m->st.skipped_foreign++;
        }
        Py_END_CRITICAL_SECTION();
        return;
    }

    if (PyType_Check(parent)) {
        PyTypeObject *type_obj = (PyTypeObject *)parent;
        if ((type_obj->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
            // Never nest two critical sections: lock `interp->types.mutex` first, then custom metaclass if any.
            m->st.type_locks_taken++;
            Py_BEGIN_CRITICAL_SECTION_MUTEX(&m->interp->types.mutex);
            marker_visit_child(m, type_obj->tp_dict);
            marker_visit_child(m, type_obj->tp_bases);
            marker_visit_child(m, type_obj->tp_mro);
            marker_visit_child(m, type_obj->tp_cache);
            marker_visit_child(m, (PyObject *)(type_obj->tp_base));
            marker_visit_child(m, (PyObject *)(type_obj->tp_subclasses));
            Py_END_CRITICAL_SECTION();

            if (tp != &PyType_Type && m->kt.subtype_trav != NULL && tp->tp_traverse == m->kt.subtype_trav) {
                m->st.locks_taken++;
                Py_BEGIN_CRITICAL_SECTION(parent);
                marker_walk_subtype_unlocked(m, parent, tp);
                Py_END_CRITICAL_SECTION();
            }
        }
        else {
            m->st.lockfree_nodes++;
        }

        return;
    }

    if (m->kt.subtype_trav != NULL && tp->tp_traverse == m->kt.subtype_trav) {
        m->st.locks_taken++;
        Py_BEGIN_CRITICAL_SECTION(parent);
        marker_walk_subtype_unlocked(m, parent, tp);
        Py_END_CRITICAL_SECTION();
        return;
    }

    // NamedTuple and other pure tuple subclasses sharing `tuple_traverse`.
    if (tp->tp_traverse == m->kt.tuple_trav) {
        m->st.lockfree_nodes++;
        marker_walk_tuple_items(m, parent);

        if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
            marker_visit_child(m, (PyObject *)tp);
        }

        return;
    }

    if (
        tp == &PyFrame_Type ||
        tp == &PyGen_Type ||
        tp == &PyCoro_Type ||
        tp == &PyAsyncGen_Type
    ) {
        m->st.skipped_frame_gen++;
        return;
    }

    // C-extension types that expose a standard locked `__dict__` (e.g. `ast.AST`, `SimpleNamespace`,
    // `BaseException`), or C `dict`/`tuple` subclasses (e.g. `collections.defaultdict`, `OrderedDict`,
    // `structseq`). Traversing their standard locked dict / tuple base + heap type is verified race-free; any
    // extra C fields remain conservatively unmarked for STW #2.
    const bool has_std_dict = ((tp->tp_flags & Py_TPFLAGS_MANAGED_DICT) != 0 || tp->tp_dictoffset != 0);
    const bool is_dict_sub = ((tp->tp_flags & Py_TPFLAGS_DICT_SUBCLASS) != 0);
    const bool is_tuple_sub = ((tp->tp_flags & Py_TPFLAGS_TUPLE_SUBCLASS) != 0);

    if (has_std_dict || is_dict_sub) {
        m->st.locks_taken++;
        Py_BEGIN_CRITICAL_SECTION(parent);

        if (has_std_dict) {
            marker_walk_object_dict_locked(m, parent, tp);
        }

        if (is_dict_sub) {
            marker_walk_dict_contents(m, parent);
        }

        if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
            marker_visit_child(m, (PyObject *)tp);
        }

        Py_END_CRITICAL_SECTION();
        return;
    }

    if (is_tuple_sub) {
        m->st.lockfree_nodes++;
        marker_walk_tuple_items(m, parent);

        if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
            marker_visit_child(m, (PyObject *)tp);
        }

        return;
    }

    m->st.skipped_foreign++;
}


static void
marker_drain_concurrent(ConcurrentMarker *m, long batch_qsbr)
{
    PyThreadState *tstate = PyThreadState_Get();
    _PyThreadStateImpl *ts = (_PyThreadStateImpl *)tstate;
    int64_t t0 = now_ns();
    long since_qsbr = 0;

    while (m->worklist.len > 0 && !marker_failed(m)) {
        size_t frontier = m->worklist.len;
        if ((int64_t)frontier > m->st.max_frontier) {
            m->st.max_frontier = (int64_t)frontier;
        }

        if (frontier > 8) {
            __builtin_prefetch(m->worklist.data[frontier - 8], 0, 1);
        }

        PyObject *cur = pyobj_vec_pop(&m->worklist);
        m->st.visited++;
        marker_traverse_concurrent(m, cur);

        // Release our pin OUTSIDE all critical sections!
        Py_DECREF(cur);

        since_qsbr++;
        if (since_qsbr >= batch_qsbr) {
            since_qsbr = 0;
            if (ts->qsbr != NULL) {
                _Py_qsbr_quiescent_state(ts->qsbr);
                m->st.qsbr_reports++;
            }

            if (_Py_eval_breaker_bit_is_set(tstate, _PY_EVAL_PLEASE_STOP_BIT)) {
                Py_BEGIN_ALLOW_THREADS
                Py_END_ALLOW_THREADS
                m->st.stw_yields++;
            }
        }
    }

    if (ts->qsbr != NULL) {
        _Py_qsbr_quiescent_state(ts->qsbr);
        m->st.qsbr_reports++;
    }

    m->st.mark_ns = now_ns() - t0;
}


typedef struct {
    ConcurrentMarker *m;
    uint64_t cache_key;
    const uint64_t *cache_words;
} VerifySweepCtx;


static void
verify_sweep_inspect_cb(const uint8_t *blk_ptr, size_t obj_offset, void *ctx_ptr)
{
    VerifySweepCtx *ctx = (VerifySweepCtx *)ctx_ptr;
    ConcurrentMarker *m = ctx->m;
    PyObject *op = (PyObject *)((uint8_t *)(blk_ptr + obj_offset));
    uint8_t gc_bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
    if ((gc_bits & _PyGC_BITS_TRACKED) == 0) {
        return;
    }

    m->st.sweep_tracked++;
    if (mark_bitmap_test_cached(&m->bitmap, op, &ctx->cache_key, &ctx->cache_words)) {
        m->st.sweep_marked++;
        return;
    }

    if ((gc_bits & _PyGC_BITS_FROZEN) != 0) {
        m->st.sweep_frozen++;
        return;
    }

    m->st.sweep_residue++;
    TypeClass tc = classify_type(Py_TYPE(op), &m->kt);
    m->st.sweep_residue_by_class[tc]++;
}


static void
marker_verify_sweep_stw(ConcurrentMarker *m)
{
    PyInterpreterState *interp = m->interp;
    AUTO_VEC(U64Vec, u64_vec) free_bits = {0};
    __attribute__((cleanup(page_blocks_map_free_deep))) PageBlocksMap delayed_by_page = {0};

    int64_t t0 = now_ns();
    _PyEval_StopTheWorld(interp);
    int64_t t1 = now_ns();
    m->st.stw2_enter_ns = t1 - t0;

    if (interp->mimalloc.subproc != NULL) {
        m->st.sweep_abandoned_segments = (int64_t)(mi_atomic_load_relaxed(&interp->mimalloc.subproc->abandoned_count));
    }

    VerifySweepCtx ctx = {m, MB_EMPTY_KEY, NULL};

    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;
        if (!ts->mimalloc.initialized) {
            continue;
        }

        for (int hid = _Py_MIMALLOC_HEAP_GC; hid <= _Py_MIMALLOC_HEAP_GC_PRE; hid++) {
            mi_heap_t *heap = &ts->mimalloc.heaps[hid];
            const size_t obj_offset = (hid == _Py_MIMALLOC_HEAP_GC_PRE) ? (2 * sizeof(PyObject *)) : 0;

            page_blocks_map_clear_deep(&delayed_by_page);
            mi_block_t *dblk = mi_atomic_load_relaxed(&heap->thread_delayed_free);

            while (dblk != NULL) {
                mi_page_t *dp = _mi_ptr_page(dblk);
                if (dp != NULL) {
                    BlockVec *bv = page_blocks_map_get_or_insert(&delayed_by_page, dp, NULL);
                    if (bv != NULL) {
                        (void)block_vec_push(bv, dblk);
                    }
                }

                dblk = mi_block_nextx(heap, dblk, heap->keys);
            }

            for (size_t bin = 0; bin <= MI_BIN_FULL; bin++) {
                for (mi_page_t *page = heap->pages[bin].first; page != NULL; page = page->next) {
                    if (page->capacity == 0 || page->page_start == NULL || page->block_size == 0) {
                        continue;
                    }

                    m->st.sweep_pages++;
                    const BlockVec *delayed = page_blocks_map_find(&delayed_by_page, page);
                    sweep_page_unmarked_stw(page, obj_offset, delayed, &free_bits, verify_sweep_inspect_cb, &ctx);
                }
            }
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    int64_t t2 = now_ns();
    m->st.stw2_sweep_ns = t2 - t1;
    _PyEval_StartTheWorld(interp);
    m->st.stw2_exit_ns = now_ns() - t2;
}


static PyObject *
py_gc_concurrent_mark(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 5) {
        PyErr_SetString(
            PyExc_TypeError,
            "gc_concurrent_mark(root=None, sample_user_type=None, deque_type=None, batch_qsbr=64, verify_stw=False)"
        );
        return NULL;
    }

    PyObject *root = (nargs >= 1 && args[0] != Py_None) ? args[0] : NULL;
    PyObject *sample_user_type = (nargs >= 2 && args[1] != Py_None) ? args[1] : NULL;
    PyObject *deque_type = (nargs >= 3 && args[2] != Py_None) ? args[2] : NULL;

    long batch_qsbr = 64;
    if (nargs >= 4) {
        batch_qsbr = PyLong_AsLong(args[3]);
        if (batch_qsbr == -1 && PyErr_Occurred()) {
            return NULL;
        }

        if (batch_qsbr < 1) {
            batch_qsbr = 1;
        }
    }

    bool verify_stw = false;
    if (nargs >= 5) {
        int b = PyObject_IsTrue(args[4]);
        if (b < 0) {
            return NULL;
        }
        verify_stw = (b != 0);
    }

    KnownTypes kt = init_known_types(sample_user_type, deque_type);
    PyInterpreterState *interp = PyInterpreterState_Get();

    __attribute__((cleanup(marker_free))) ConcurrentMarker marker = {0};
    if (!marker_init(&marker, interp, &kt)) {
        return PyErr_NoMemory();
    }

    if (root != NULL) {
        if (marker_enqueue_root_stw(&marker, root)) {
            marker.st.global_roots_pinned++;
        }
    }
    else {
        marker_snapshot_roots_stw(&marker);
    }

    marker_drain_concurrent(&marker, batch_qsbr);
    if (marker_failed(&marker)) {
        return PyErr_NoMemory();
    }

    if (verify_stw) {
        marker_verify_sweep_stw(&marker);
    }

    PyObject *out = PyDict_New();
    PyObject *timings = PyDict_New();
    PyObject *stats = PyDict_New();
    PyObject *bm = PyDict_New();
    if (!out || !timings || !stats || !bm) {
        Py_XDECREF(out);
        Py_XDECREF(timings);
        Py_XDECREF(stats);
        Py_XDECREF(bm);
        return NULL;
    }

    const ConcurrentMarkStats *st = &marker.st;
    bool ok = true;
    ok = ok && dict_set_i64(timings, "stw1_enter_ns", st->stw1_enter_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw1_roots_ns", st->stw1_roots_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw1_exit_ns", st->stw1_exit_ns) == 0;
    ok = ok && dict_set_i64(timings, "mark_ns", st->mark_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw2_enter_ns", st->stw2_enter_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw2_sweep_ns", st->stw2_sweep_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw2_exit_ns", st->stw2_exit_ns) == 0;

    ok = ok && dict_set_i64(stats, "global_roots_pinned", st->global_roots_pinned) == 0;
    ok = ok && dict_set_i64(stats, "stack_roots_pinned", st->stack_roots_pinned) == 0;
    ok = ok && dict_set_i64(stats, "stack_priv_roots_skipped", st->stack_priv_roots_skipped) == 0;
    ok = ok && dict_set_i64(stats, "visited", st->visited) == 0;
    ok = ok && dict_set_i64(stats, "max_frontier", st->max_frontier) == 0;
    ok = ok && dict_set_i64(stats, "edges_seen", st->edges_seen) == 0;
    ok = ok && dict_set_i64(stats, "skipped_untracked", st->skipped_untracked) == 0;
    ok = ok && dict_set_i64(stats, "skipped_marked", st->skipped_marked) == 0;
    ok = ok && dict_set_i64(stats, "pins", st->pins) == 0;
    ok = ok && dict_set_i64(stats, "locks_taken", st->locks_taken) == 0;
    ok = ok && dict_set_i64(stats, "type_locks_taken", st->type_locks_taken) == 0;
    ok = ok && dict_set_i64(stats, "lockfree_nodes", st->lockfree_nodes) == 0;
    ok = ok && dict_set_i64(stats, "skipped_set", st->skipped_set) == 0;
    ok = ok && dict_set_i64(stats, "skipped_foreign", st->skipped_foreign) == 0;
    ok = ok && dict_set_i64(stats, "skipped_frame_gen", st->skipped_frame_gen) == 0;
    ok = ok && dict_set_i64(stats, "qsbr_reports", st->qsbr_reports) == 0;
    ok = ok && dict_set_i64(stats, "stw_yields", st->stw_yields) == 0;

    ok = ok && dict_set_i64(bm, "chunks", (int64_t)(marker.bitmap.chunks.len)) == 0;
    ok = ok && dict_set_i64(bm, "bytes", (int64_t)(mark_bitmap_bytes_used(&marker.bitmap))) == 0;
    ok = ok && dict_set_i64(bm, "bits_set", marker.bitmap.bits_set) == 0;

    ok = ok && dict_set_steal(out, "timings", timings) == 0;
    ok = ok && dict_set_steal(out, "stats", stats) == 0;
    ok = ok && dict_set_steal(out, "bitmap", bm) == 0;

    if (verify_stw) {
        PyObject *sw = PyDict_New();
        PyObject *sw_cls = PyDict_New();
        if (!sw || !sw_cls) {
            Py_XDECREF(sw);
            Py_XDECREF(sw_cls);
            Py_DECREF(out);
            return NULL;
        }

        for (int i = 0; i < TC_COUNT; i++) {
            ok = ok && dict_set_i64(sw_cls, TYPE_CLASS_NAMES[i], st->sweep_residue_by_class[i]) == 0;
        }

        ok = ok && dict_set_i64(sw, "pages", st->sweep_pages) == 0;
        ok = ok && dict_set_i64(sw, "tracked", st->sweep_tracked) == 0;
        ok = ok && dict_set_i64(sw, "marked", st->sweep_marked) == 0;
        ok = ok && dict_set_i64(sw, "frozen", st->sweep_frozen) == 0;
        ok = ok && dict_set_i64(sw, "residue", st->sweep_residue) == 0;
        ok = ok && dict_set_i64(sw, "abandoned_segments", st->sweep_abandoned_segments) == 0;
        ok = ok && dict_set_steal(sw, "residue_by_class", sw_cls) == 0;
        ok = ok && dict_set_steal(out, "sweep", sw) == 0;
    }

    if (!ok) {
        Py_DECREF(out);
        return NULL;
    }

    return out;
}
RT_METHOD(
    gc_concurrent_mark,
    py_gc_concurrent_mark,
    METH_FASTCALL,
    PyDoc_STR("Layer 1 concurrent marker using a 2-level side-table bitmap and lock_plain_incref traversal.")
);


// === Layer 2: Short-STW Sweep, Flat-Table Trial-Deletion Verify & Concurrent Reclaim ===


// Flat open-addressed pointer -> dense index map (zero per-node mallocs, L2-friendly).
#define PTR_INDEX_NOT_FOUND (~(uint32_t)0)

typedef struct {
    PyObject *key;
    uint32_t idx;
} PtrIndexSlot;

typedef struct {
    PtrIndexSlot *slots;
    size_t mask;
} PtrIndexTable;


static inline size_t
ptr_index_hash(const void *p)
{
    uint64_t x = (uint64_t)((uintptr_t)p) >> 5;
    x ^= x >> 30;
    x *= UINT64_C(0xbf58476d1ce4e5b9);
    x ^= x >> 27;
    x *= UINT64_C(0x94d049bb133111eb);
    x ^= x >> 31;
    return (size_t)x;
}


static void
ptr_index_table_free(PtrIndexTable *t)
{
    free(t->slots);
    t->slots = NULL;
    t->mask = 0;
}


static bool
ptr_index_table_init(PtrIndexTable *t, const PyObjVec *objs)
{
    t->slots = NULL;
    t->mask = 0;

    size_t cap = 64;
    size_t target = objs->len * 2 + 16;
    while (cap < target) {
        if (cap > SIZE_MAX / 2) {
            return false;
        }
        cap <<= 1;
    }

    t->slots = (PtrIndexSlot *)malloc(cap * sizeof(PtrIndexSlot));
    if (t->slots == NULL) {
        return false;
    }

    for (size_t i = 0; i < cap; i++) {
        t->slots[i].key = NULL;
        t->slots[i].idx = PTR_INDEX_NOT_FOUND;
    }

    t->mask = cap - 1;
    for (size_t i = 0; i < objs->len; i++) {
        PyObject *key = objs->data[i];
        size_t idx = ptr_index_hash(key) & t->mask;
        while (t->slots[idx].key != NULL) {
            idx = (idx + 1) & t->mask;
        }
        t->slots[idx].key = key;
        t->slots[idx].idx = (uint32_t)i;
    }

    return true;
}


static inline uint32_t
ptr_index_table_find(const PtrIndexTable *t, PyObject *key)
{
    if (t->slots == NULL || key == NULL) {
        return PTR_INDEX_NOT_FOUND;
    }

    size_t idx = ptr_index_hash(key) & t->mask;
    for (;;) {
        const PtrIndexSlot *s = &t->slots[idx];
        if (s->key == key) {
            return s->idx;
        }

        if (s->key == NULL) {
            return PTR_INDEX_NOT_FOUND;
        }

        idx = (idx + 1) & t->mask;
    }
}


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


static void
verify_outcome_free(VerifyOutcome *vo)
{
    pyobj_vec_free(&vo->delete_now);
    pyobj_vec_free(&vo->to_finalize);
    pyobj_vec_free(&vo->finalized_set);
    pyobj_vec_free(&vo->live_unpins);
    wrcb_vec_free(&vo->wr_cbs);
}


typedef struct {
    const PtrIndexTable *table;
    SsizeVec *gc_refs;
} FlatSubtractArg;


#define GC_BIT_CANDIDATE ((uint8_t)(1u << 7))  // Unused by CPython 3.15; set/cleared strictly inside STW.


static int
flat_subtract_cb(PyObject *op, void *arg)
{
    if (op == NULL) {
        return 0;
    }

    if ((_Py_atomic_load_uint8_relaxed(&op->ob_gc_bits) & GC_BIT_CANDIDATE) == 0) {
        return 0;
    }

    FlatSubtractArg *fa = (FlatSubtractArg *)arg;
    uint32_t idx = ptr_index_table_find(fa->table, op);
    if (idx != PTR_INDEX_NOT_FOUND) {
        fa->gc_refs->data[idx] -= 1;
    }

    return 0;
}


typedef struct {
    const PtrIndexTable *table;
    U8Vec *flags;
    U32Vec *queue;
    uint8_t target_mask;
    uint8_t set_bit;
} FlatMarkArg;


static int
flat_propagate_cb(PyObject *op, void *arg)
{
    if (op == NULL) {
        return 0;
    }

    if ((_Py_atomic_load_uint8_relaxed(&op->ob_gc_bits) & GC_BIT_CANDIDATE) == 0) {
        return 0;
    }

    FlatMarkArg *ma = (FlatMarkArg *)arg;
    uint32_t idx = ptr_index_table_find(ma->table, op);
    if (idx == PTR_INDEX_NOT_FOUND) {
        return 0;
    }

    uint8_t f = ma->flags->data[idx];
    if ((f & ma->target_mask) == ma->target_mask && (f & ma->set_bit) == 0) {
        ma->flags->data[idx] = (uint8_t)(f | ma->set_bit);
        (void)u32_vec_push(ma->queue, idx);
    }

    return 0;
}


typedef struct {
    MarkBitmap *bitmap;
    PyObjVec *stack;
    bool oom;
} StwMarkBitmapArg;


static int
stw_mark_bitmap_cb(PyObject *op, void *arg)
{
    if (op == NULL) {
        return 0;
    }

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        return 0;
    }

    StwMarkBitmapArg *ma = (StwMarkBitmapArg *)arg;
    if (mark_bitmap_test_and_set(ma->bitmap, op)) {
        if (!pyobj_vec_push(ma->stack, op)) {
            ma->oom = true;
        }
    }

    return 0;
}


static void
finish_stack_priv_check_sr(_PyStackRef sr, MarkBitmap *bitmap, const KnownTypes *kt, PyObjVec *stack, bool *oom)
{
    PyObject *obj = stackref_to_obj_or_null(sr);
    if (obj == NULL) {
        return;
    }

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        return;
    }

    if (classify_type(Py_TYPE(obj), kt) == TC_PRIV_WRITER && mark_bitmap_test_and_set(bitmap, obj)) {
        if (!pyobj_vec_push(stack, obj)) {
            *oom = true;
        }
    }
}


// Fast STW finish-mark for stack-only `list`/`set` roots skipped during STW #1 per §9.1.
// Runs inside STW #2 before page sweep so large stack-held subgraphs stay out of `residue`.
static bool
finish_stack_priv_roots_stw(PyInterpreterState *interp, MarkBitmap *bitmap, const KnownTypes *kt)
{
    AUTO_VEC(PyObjVec, pyobj_vec) stack = {0};
    if (!pyobj_vec_reserve(&stack, 4096)) {
        return false;
    }

    bool oom = false;

    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;

        for (_PyInterpreterFrame *f = t->current_frame; f != NULL; f = f->previous) {
            if (f->owner > FRAME_OWNED_BY_FRAME_OBJECT || f->stackpointer == NULL) {
                continue;
            }

            for (_PyStackRef *p = f->localsplus; p < f->stackpointer; p++) {
                finish_stack_priv_check_sr(*p, bitmap, kt, &stack, &oom);
            }
        }

        for (_PyCStackRef *cr = ts->c_stack_refs; cr != NULL; cr = cr->next) {
            finish_stack_priv_check_sr(cr->ref, bitmap, kt, &stack, &oom);
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    StwMarkBitmapArg ma = {bitmap, &stack, oom};
    while (stack.len > 0 && !ma.oom && !bitmap->oom) {
        if (stack.len > 8) {
            __builtin_prefetch(stack.data[stack.len - 8], 0, 1);
        }

        PyObject *cur = pyobj_vec_pop(&stack);
        traverseproc trav = Py_TYPE(cur)->tp_traverse;
        if (trav != NULL) {
            trav(cur, stw_mark_bitmap_cb, &ma);
        }
    }

    return !ma.oom && !bitmap->oom;
}


// Flags per candidate index inside `verify_candidates_stw`.
typedef enum {
    CF_INCLUDED = 1 << 0,
    CF_REACHABLE = 1 << 1,
    CF_UNREACH = 1 << 2,
    CF_UNCOLLECTABLE = 1 << 3,
    CF_FINALIZED_SET = 1 << 4,
    CF_DELETE_NOW = 1 << 5,
} CandFlag;


static inline void
deferred_stack_note_sr(_PyStackRef sr, const PtrIndexTable *table, SsizeVec *deferred_counts)
{
    if (!stackref_is_deferred(sr)) {
        return;
    }

    PyObject *obj = stackref_to_obj_or_null(sr);
    if (obj == NULL) {
        return;
    }

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
    if ((bits & _PyGC_BITS_DEFERRED) == 0) {
        return;
    }

    uint32_t idx = ptr_index_table_find(table, obj);
    if (idx != PTR_INDEX_NOT_FOUND) {
        deferred_counts->data[idx] += 1;
    }
}


static void
add_deferred_stack_refs_to_candidates_stw(
    PyInterpreterState *interp,
    const PtrIndexTable *table,
    SsizeVec *deferred_counts,
    bool *has_null_sp
) {
    *has_null_sp = false;

    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;

        for (_PyInterpreterFrame *f = t->current_frame; f != NULL; f = f->previous) {
            if (f->owner > FRAME_OWNED_BY_FRAME_OBJECT) {
                continue;
            }

            if (f->stackpointer == NULL) {
                *has_null_sp = true;
                continue;
            }

            deferred_stack_note_sr(f->f_funcobj, table, deferred_counts);
            deferred_stack_note_sr(f->f_executable, table, deferred_counts);

            for (_PyStackRef *p = f->localsplus; p < f->stackpointer; p++) {
                deferred_stack_note_sr(*p, table, deferred_counts);
            }
        }

        for (_PyCStackRef *cr = ts->c_stack_refs; cr != NULL; cr = cr->next) {
            deferred_stack_note_sr(cr->ref, table, deferred_counts);
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
}


static void
clear_weakrefs_for_object_stw(
    PyObject *op,
    bool clear_no_callback,
    const PtrIndexTable *table,
    const U8Vec *flags,
    WrCbVec *wr_cbs
) {
    PyTypeObject *tp = Py_TYPE(op);
    if (tp->tp_weaklistoffset == 0) {
        return;
    }

    if (PyType_Check(op) && (((PyTypeObject *)op)->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0) {
        return;
    }

    PyWeakReference **listptr = _PyObject_GET_WEAKREFS_LISTPTR_FROM_OFFSET(op);
    PyWeakReference *wr = *listptr;

    while (wr != NULL) {
        PyWeakReference *next = wr->wr_next;
        PyObject *cb = wr->wr_callback;

        if (cb != NULL) {
            uint32_t wr_idx = ptr_index_table_find(table, (PyObject *)wr);
            bool wr_unreach = (wr_idx != PTR_INDEX_NOT_FOUND && (flags->data[wr_idx] & CF_UNREACH) != 0);
            _PyWeakref_ClearRef(wr);

            if (!wr_unreach && wrcb_vec_reserve(wr_cbs, wr_cbs->len + 1)) {
                // Live weakref with callback: steal `wr->wr_callback`, pin `wr`, and invoke outside STW.
                wr->wr_callback = NULL;
                Py_INCREF((PyObject *)wr);
                (void)wrcb_vec_push(wr_cbs, (WeakrefCallbackItem){(PyObject *)wr, cb});
            }
        }
        else if (clear_no_callback) {
            _PyWeakref_ClearRef(wr);
        }

        wr = next;
    }
}


// Clear an object's per-thread refcount `unique_id` and return its 1-based id (0 if none).
static Py_ssize_t
clear_object_unique_id_stw(PyObject *op)
{
    if (PyType_Check(op)) {
        PyTypeObject *tp = (PyTypeObject *)op;
        if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
            PyHeapTypeObject *ht = (PyHeapTypeObject *)op;
            Py_ssize_t uid = ht->unique_id;
            ht->unique_id = _Py_INVALID_UNIQUE_ID;
            return uid;
        }

        return _Py_INVALID_UNIQUE_ID;
    }

    if (PyCode_Check(op)) {
        PyCodeObject *co = (PyCodeObject *)op;
        Py_ssize_t uid = co->_co_unique_id;
        co->_co_unique_id = _Py_INVALID_UNIQUE_ID;
        return uid;
    }

    if (PyDict_Check(op)) {
        PyDictObject *mp = (PyDictObject *)op;
        uint64_t tag = _Py_atomic_load_uint64_relaxed(&mp->_ma_watcher_tag);
        Py_ssize_t uid = (Py_ssize_t)(tag >> DICT_UNIQUE_ID_SHIFT);
        if (uid != _Py_INVALID_UNIQUE_ID) {
            _Py_atomic_store_uint64_relaxed(
                &mp->_ma_watcher_tag,
                tag & ((UINT64_C(1) << DICT_UNIQUE_ID_SHIFT) - 1)
            );
        }

        return uid;
    }

    return _Py_INVALID_UNIQUE_ID;
}


typedef struct {
    const PyObjVec *cands;
    const U8Vec *fl;
} ClearCandidateBitGuard;


static void
clear_candidate_bit_guard_cleanup(ClearCandidateBitGuard *g)
{
    if (g->cands == NULL || g->fl == NULL) {
        return;
    }

    size_t n = g->cands->len < g->fl->len ? g->cands->len : g->fl->len;
    for (size_t i = 0; i < n; i++) {
        if ((g->fl->data[i] & CF_INCLUDED) != 0) {
            uint8_t b = _Py_atomic_load_uint8_relaxed(&g->cands->data[i]->ob_gc_bits);
            _Py_atomic_store_uint8_relaxed(&g->cands->data[i]->ob_gc_bits, (uint8_t)(b & ~GC_BIT_CANDIDATE));
        }
    }
}


// Core STW verification & partitioning used by STW #2 (fast path), STW #2b (abandoned path), and STW #3 (finalizers).
// Must be called ONLY while `_PyEval_StopTheWorld(interp)` is active!
static VerifyOutcome
verify_candidates_stw(
    PyInterpreterState *interp,
    const PyObjVec *candidates,
    Py_ssize_t pin_offset,
    bool allow_finalize,
    bool from_finalized
) {
    VerifyOutcome out = {0};
    const size_t n = candidates->len;
    if (n == 0) {
        return out;
    }

    __attribute__((cleanup(ptr_index_table_free))) PtrIndexTable table = {0};
    AUTO_VEC(SsizeVec, ssize_vec) gc_refs = {0};
    AUTO_VEC(SsizeVec, ssize_vec) per_thread_delta = {0};
    AUTO_VEC(SsizeVec, ssize_vec) deferred_stack = {0};
    AUTO_VEC(U8Vec, u8_vec) flags = {0};
    AUTO_VEC(U32Vec, u32_vec) queue = {0};
    AUTO_VEC(U32Vec, u32_vec) unreach_indices = {0};
    AUTO_VEC(U32Vec, u32_vec) delete_indices = {0};
    AUTO_VEC(U32Vec, u32_vec) fin_indices = {0};
    AUTO_VEC(SsizeVec, ssize_vec) uids_to_release = {0};

    // Pre-allocate all working and output buffers BEFORE mutating any object state so OOM rolls back cleanly.
    if (
        !ptr_index_table_init(&table, candidates) ||
        !ssize_vec_resize(&gc_refs, n) ||
        !ssize_vec_resize(&per_thread_delta, n) ||
        !ssize_vec_resize(&deferred_stack, n) ||
        !u8_vec_resize(&flags, n) ||
        !u32_vec_reserve(&queue, n) ||
        !u32_vec_reserve(&unreach_indices, n) ||
        !u32_vec_reserve(&delete_indices, n) ||
        !u32_vec_reserve(&fin_indices, n) ||
        !ssize_vec_reserve(&uids_to_release, n) ||
        !pyobj_vec_reserve(&out.delete_now, n) ||
        !pyobj_vec_reserve(&out.to_finalize, n) ||
        !pyobj_vec_reserve(&out.finalized_set, n) ||
        !pyobj_vec_reserve(&out.live_unpins, pin_offset > 0 ? n : 0)
    ) {
        verify_outcome_free(&out);
        out.oom = true;
        return out;
    }

    bool has_null_sp = false;
    add_deferred_stack_refs_to_candidates_stw(interp, &table, &deferred_stack, &has_null_sp);

    // Fold pending per-thread refcount deltas for any candidate that holds a unique_id.
    PyMutex_Lock(&interp->runtime->interpreters.mutex);

    Py_ssize_t tsz = interp->unique_ids.size;
    _Py_unique_id_entry *utbl = interp->unique_ids.table;
    uintptr_t tbeg = (uintptr_t)utbl;
    uintptr_t tend = tbeg + (uintptr_t)tsz * sizeof(_Py_unique_id_entry);

    for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;
        if (ts->refcounts.values == NULL || utbl == NULL) {
            continue;
        }

        Py_ssize_t lim = (ts->refcounts.size < tsz) ? ts->refcounts.size : tsz;
        for (Py_ssize_t tidx = 0; tidx < lim; tidx++) {
            Py_ssize_t delta = ts->refcounts.values[tidx];
            if (delta == 0) {
                continue;
            }

            PyObject *obj = utbl[tidx].obj;
            uintptr_t p = (uintptr_t)obj;
            if (obj == NULL || (p >= tbeg && p < tend)) {
                continue;
            }

            uint32_t idx = ptr_index_table_find(&table, obj);
            if (idx != PTR_INDEX_NOT_FOUND) {
                per_thread_delta.data[idx] += delta;
            }
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    // Cleanup guard ensures `GC_BIT_CANDIDATE` is always cleared on every candidate before leaving STW.
    __attribute__((cleanup(clear_candidate_bit_guard_cleanup), unused))
    ClearCandidateBitGuard clear_bit_guard = {candidates, &flags};

    // Compute exact effective refcounts and decide inclusion.
    for (size_t i = 0; i < n; i++) {
        PyObject *op = candidates->data[i];
        if (_Py_IsImmortal(op)) {
            continue;
        }

        uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
        if (has_null_sp && (bits & _PyGC_BITS_DEFERRED) != 0) {
            continue;
        }

        Py_ssize_t shared = _Py_atomic_load_ssize_relaxed(&op->ob_ref_shared);
        if ((shared & _Py_REF_SHARED_FLAG_MASK) == _Py_REF_QUEUED) {
            // Queued in a thread's BRC merge stack: conservatively treat as externally alive until BRC merges.
            out.brc_queued_skipped++;
            continue;
        }

        const bool is_def = (bits & _PyGC_BITS_DEFERRED) != 0;
        uint32_t local = _Py_atomic_load_uint32_relaxed(&op->ob_ref_local);
        Py_ssize_t rc = (Py_ssize_t)local + (shared >> _Py_REF_SHARED_SHIFT) - pin_offset;
        if (is_def) {
            rc -= _Py_REF_DEFERRED;
        }
        rc += per_thread_delta.data[i] + deferred_stack.data[i];

        if (from_finalized || is_def) {
            // In STW #3 (`pin_offset == 1`), `rc == 0` means only our pin remains (`__del__` already broke the
            // cycle). For `_PyGC_BITS_DEFERRED` objects in STW #2, `rc == 0` means zero regular refs and zero
            // deferred stack refs (deferred objects are only freed by GC, never by Py_DECREF alone).
            if (rc < 0) {
                continue;
            }
        }
        else {
            // Non-deferred object in STW #2 / #2b: `rc <= 0` means already dead / waiting on delayed free.
            if (rc <= 0) {
                continue;
            }
        }

        gc_refs.data[i] = rc;
        flags.data[i] = CF_INCLUDED;
        _Py_atomic_store_uint8_relaxed(&op->ob_gc_bits, (uint8_t)(bits | GC_BIT_CANDIDATE));
    }

    // Subtract internal edges among included candidates.
    FlatSubtractArg sa = {&table, &gc_refs};
    for (size_t i = 0; i < n; i++) {
        if ((flags.data[i] & CF_INCLUDED) == 0) {
            continue;
        }

        traverseproc trav = Py_TYPE(candidates->data[i])->tp_traverse;
        if (trav != NULL) {
            trav(candidates->data[i], flat_subtract_cb, &sa);
        }
    }

    // Propagate reachability from externally referenced candidates (`gc_refs > 0`).
    for (size_t i = 0; i < n; i++) {
        if ((flags.data[i] & CF_INCLUDED) != 0 && gc_refs.data[i] > 0) {
            flags.data[i] |= CF_REACHABLE;
            (void)u32_vec_push(&queue, (uint32_t)i);
        }
    }

    FlatMarkArg ra = {&table, &flags, &queue, CF_INCLUDED, CF_REACHABLE};
    for (size_t head = 0; head < queue.len; head++) {
        traverseproc trav = Py_TYPE(candidates->data[queue.data[head]])->tp_traverse;
        if (trav != NULL) {
            trav(candidates->data[queue.data[head]], flat_propagate_cb, &ra);
        }
    }

    // Mark unreachable candidates and count resurrected objects in STW #3.
    for (size_t i = 0; i < n; i++) {
        if ((flags.data[i] & CF_INCLUDED) != 0 && (flags.data[i] & CF_REACHABLE) == 0) {
            flags.data[i] |= CF_UNREACH;
            (void)u32_vec_push(&unreach_indices, (uint32_t)i);
        }
        else if (from_finalized) {
            out.resurrected++;
        }
    }

    if (unreach_indices.len > 0) {
        // 1. Legacy `tp_del` (without `tp_finalize`) -> uncollectable (and transitive closure inside unreach).
        u32_vec_clear(&queue);
        for (size_t ui = 0; ui < unreach_indices.len; ui++) {
            uint32_t idx = unreach_indices.data[ui];
            PyTypeObject *tp = Py_TYPE(candidates->data[idx]);
            if (tp->tp_del != NULL && tp->tp_finalize == NULL) {
                flags.data[idx] |= CF_UNCOLLECTABLE;
                (void)u32_vec_push(&queue, idx);
            }
        }

        if (queue.len > 0) {
            FlatMarkArg ua = {&table, &flags, &queue, CF_UNREACH, CF_UNCOLLECTABLE};
            for (size_t head = 0; head < queue.len; head++) {
                traverseproc trav = Py_TYPE(candidates->data[queue.data[head]])->tp_traverse;
                if (trav != NULL) {
                    trav(candidates->data[queue.data[head]], flat_propagate_cb, &ua);
                }
            }
        }

        // 2. Un-invoked `tp_finalize` -> finalized_set (and transitive closure inside unreach).
        u32_vec_clear(&queue);
        if (allow_finalize) {
            for (size_t ui = 0; ui < unreach_indices.len; ui++) {
                uint32_t idx = unreach_indices.data[ui];
                if ((flags.data[idx] & CF_UNCOLLECTABLE) != 0) {
                    continue;
                }

                PyObject *op = candidates->data[idx];
                PyTypeObject *tp = Py_TYPE(op);
                if (tp->tp_finalize != NULL && !_PyObject_HAS_GC_BITS(op, _PyGC_BITS_FINALIZED)) {
                    (void)pyobj_vec_push(&out.to_finalize, op);
                    flags.data[idx] |= CF_FINALIZED_SET;
                    (void)u32_vec_push(&queue, idx);
                }
            }

            if (queue.len > 0) {
                FlatMarkArg fa = {&table, &flags, &queue, CF_UNREACH, CF_FINALIZED_SET};
                for (size_t head = 0; head < queue.len; head++) {
                    traverseproc trav = Py_TYPE(candidates->data[queue.data[head]])->tp_traverse;
                    if (trav != NULL) {
                        trav(candidates->data[queue.data[head]], flat_propagate_cb, &fa);
                    }
                }
            }
        }

        // 3. Classify remaining unreachable objects into `delete_now`, `finalized_set`, or `uncollectable`.
        for (size_t ui = 0; ui < unreach_indices.len; ui++) {
            uint32_t idx = unreach_indices.data[ui];
            if ((flags.data[idx] & CF_UNCOLLECTABLE) != 0) {
                out.uncollectable++;
            }
            else if ((flags.data[idx] & CF_FINALIZED_SET) != 0) {
                (void)u32_vec_push(&fin_indices, idx);
                (void)pyobj_vec_push(&out.finalized_set, candidates->data[idx]);
            }
            else {
                flags.data[idx] |= CF_DELETE_NOW;
                (void)u32_vec_push(&delete_indices, idx);
                (void)pyobj_vec_push(&out.delete_now, candidates->data[idx]);
            }
        }

        // 4. Clear weakrefs inside STW before releasing mutators.
        for (size_t di = 0; di < delete_indices.len; di++) {
            clear_weakrefs_for_object_stw(
                candidates->data[delete_indices.data[di]],
                true,
                &table,
                &flags,
                &out.wr_cbs
            );
        }

        for (size_t fi = 0; fi < fin_indices.len; fi++) {
            clear_weakrefs_for_object_stw(
                candidates->data[fin_indices.data[fi]],
                false,
                &table,
                &flags,
                &out.wr_cbs
            );
        }

        // 5. Prepare `delete_now` pins, disable per-thread refcounting (folding deltas & releasing unique_ids), and
        //    strip `_PyGC_BITS_DEFERRED`.
        for (size_t di = 0; di < delete_indices.len; di++) {
            uint32_t idx = delete_indices.data[di];
            PyObject *op = candidates->data[idx];
            uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
            const bool is_def = (bits & _PyGC_BITS_DEFERRED) != 0;
            const Py_ssize_t ptd = per_thread_delta.data[idx];

            Py_ssize_t uid = clear_object_unique_id_stw(op);
            if (uid != _Py_INVALID_UNIQUE_ID) {
                (void)ssize_vec_push(&uids_to_release, uid);
            }

            if (is_def || ptd != 0) {
                uint32_t local = _Py_atomic_load_uint32_relaxed(&op->ob_ref_local);
                Py_ssize_t shared = _Py_atomic_load_ssize_relaxed(&op->ob_ref_shared);
                Py_ssize_t total_rc = (Py_ssize_t)local + (shared >> _Py_REF_SHARED_SHIFT) + ptd;

                if (is_def) {
                    total_rc -= _Py_REF_DEFERRED;
                    _Py_atomic_store_uint8_relaxed(
                        &op->ob_gc_bits,
                        (uint8_t)(bits & ~(_PyGC_BITS_DEFERRED | GC_BIT_CANDIDATE))
                    );
                    out.deferred_stripped++;
                }

                if (pin_offset == 0) {
                    total_rc += 1;  // add our +1 pin
                }

                _Py_atomic_store_uintptr_relaxed(&op->ob_tid, 0);
                _Py_atomic_store_uint32_relaxed(&op->ob_ref_local, 0);
                _Py_atomic_store_ssize_relaxed(&op->ob_ref_shared, _Py_REF_SHARED(total_rc, _Py_REF_MERGED));
            }
            else if (pin_offset == 0) {
                Py_INCREF(op);
            }
        }

        if (uids_to_release.len > 0) {
            PyMutex_Lock(&interp->runtime->interpreters.mutex);

            for (PyThreadState *t = interp->threads.head; t != NULL; t = t->next) {
                _PyThreadStateImpl *ts = (_PyThreadStateImpl *)t;
                if (ts->refcounts.values == NULL) {
                    continue;
                }

                for (size_t ui = 0; ui < uids_to_release.len; ui++) {
                    Py_ssize_t tidx = uids_to_release.data[ui] - 1;
                    if (tidx >= 0 && tidx < ts->refcounts.size) {
                        ts->refcounts.values[tidx] = 0;
                    }
                }
            }

            PyMutex_Unlock(&interp->runtime->interpreters.mutex);

            if (interp->unique_ids.table != NULL) {
                PyMutex_Lock(&interp->unique_ids.mutex);
                for (size_t ui = 0; ui < uids_to_release.len; ui++) {
                    Py_ssize_t tidx = uids_to_release.data[ui] - 1;
                    if (tidx >= 0 && tidx < interp->unique_ids.size) {
                        _Py_unique_id_entry *entry = &interp->unique_ids.table[tidx];
                        entry->next = interp->unique_ids.freelist;
                        interp->unique_ids.freelist = entry;
                    }
                }
                PyMutex_Unlock(&interp->unique_ids.mutex);
            }
        }

        // 6. Mark `_PyGC_BITS_FINALIZED` on `to_finalize` (PEP 442) and pin `finalized_set`.
        for (size_t fi = 0; fi < out.to_finalize.len; fi++) {
            _PyObject_SET_GC_BITS(out.to_finalize.data[fi], _PyGC_BITS_FINALIZED);
        }

        if (pin_offset == 0) {
            for (size_t fi = 0; fi < out.finalized_set.len; fi++) {
                Py_INCREF(out.finalized_set.data[fi]);
            }
        }
    }

    // 7. When `pin_offset == 1`, any candidate not transferred to `delete_now` or `finalized_set` must be unpinned
    //    outside STW.
    if (pin_offset > 0) {
        for (size_t i = 0; i < n; i++) {
            if ((flags.data[i] & (CF_DELETE_NOW | CF_FINALIZED_SET)) == 0) {
                (void)pyobj_vec_push(&out.live_unpins, candidates->data[i]);
            }
        }
    }

    return out;
}


static void
run_weakref_callbacks_concurrent(WrCbVec *wr_cbs)
{
    for (size_t i = 0; i < wr_cbs->len; i++) {
        WeakrefCallbackItem *item = &wr_cbs->data[i];
        PyObject *res = PyObject_CallOneArg(item->cb, item->wr);
        if (res == NULL) {
            PyErr_WriteUnraisable(item->cb);
        }
        else {
            Py_DECREF(res);
        }

        Py_DECREF(item->cb);
        Py_DECREF(item->wr);
    }

    wrcb_vec_clear(wr_cbs);
}


static void
delete_garbage_concurrent(PyObjVec *objs)
{
    // Pass 1: break all cycle edges via `tp_clear` while our +1 pins keep every element valid.
    for (size_t i = 0; i < objs->len; i++) {
        PyObject *op = objs->data[i];
        inquiry clear = Py_TYPE(op)->tp_clear;
        if (clear != NULL) {
            clear(op);
            if (PyErr_Occurred()) {
                PyErr_WriteUnraisable(op);
            }
        }
    }

    // Pass 2: drop our +1 pins so objects deallocate cleanly via refcounting.
    for (size_t i = 0; i < objs->len; i++) {
        Py_DECREF(objs->data[i]);
    }

    pyobj_vec_clear(objs);
}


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
    if (mark_bitmap_test_cached(ctx->bitmap, op, &ctx->cache_key, &ctx->cache_words)) {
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
    __attribute__((cleanup(page_blocks_map_free_deep))) PageBlocksMap delayed_by_page = {0};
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

            page_blocks_map_clear_deep(&delayed_by_page);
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
                    sweep_page_unmarked_stw(page, obj_offset, delayed, &free_bits, sweep_active_inspect_cb, &ctx);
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
                        sweep_page_unmarked_stw(page, obj_offset, NULL, &free_bits, sweep_active_inspect_cb, &ctx);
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
    int64_t t0 = now_ns();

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
    *elapsed_ns_out = now_ns() - t0;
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
        ok = ok && dict_set_i64(out, "collected", 0) == 0;
        ok = ok && dict_set_i64(out, "uncollectable", 0) == 0;
        ok = ok && dict_set_i64(out, "finalizers_run", 0) == 0;
        ok = ok && dict_set_i64(out, "resurrected", 0) == 0;
        ok = ok && dict_set_i64(out, "weakref_callbacks_run", 0) == 0;
        ok = ok && dict_set_i64(out, "used_abandoned_path", 0) == 0;
        ok = ok && dict_set_i64(out, "reentrant_skipped", 1) == 0;
        ok = ok && dict_set_steal(out, "timings", timings) == 0;
        ok = ok && dict_set_steal(out, "stats", stats) == 0;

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
        KnownTypes kt = init_known_types(sample_user_type, deque_type);

        // Phase 1: STW #1 root snapshot + concurrent LIFO DFS mark.
        __attribute__((cleanup(marker_free))) ConcurrentMarker marker = {0};
        if (!marker_init(&marker, interp, &kt)) {
            return PyErr_NoMemory();
        }

        marker_snapshot_roots_stw(&marker);
        marker_drain_concurrent(&marker, batch_qsbr);
        if (marker_failed(&marker)) {
            return PyErr_NoMemory();
        }

        mst = marker.st;
        bitmap_bytes = (int64_t)(mark_bitmap_bytes_used(&marker.bitmap));

        // Phase 2: Single STW #2 heap sweep + flat-table trial-deletion verification (zero cross-STW Py_INCREF).
        __attribute__((cleanup(verify_outcome_free))) VerifyOutcome vo = {0};
        AUTO_VEC(PyObjVec, pyobj_vec) residue = {0};
        if (!pyobj_vec_reserve(&residue, 16384)) {
            return PyErr_NoMemory();
        }

        bool late_fallback = false;
        bool stw2_oom = false;

        int64_t t0 = now_ns();
        _PyEval_StopTheWorld(interp);
        int64_t t1 = now_ns();
        stw2_enter_ns = t1 - t0;

        // Re-check abandoned counts inside STW #2 in case a thread exited during Phase 1 concurrent mark.
        read_abandoned_counts(interp, &abandoned_segments, &abandoned_os_list_segments);
        int64_t arena_abandoned =
            (abandoned_segments > abandoned_os_list_segments)
                ? (abandoned_segments - abandoned_os_list_segments)
                : 0;

        if (abandoned_mode == ABANDONED_FALLBACK && arena_abandoned > 0) {
            int64_t tx = now_ns();
            _PyEval_StartTheWorld(interp);
            stw2_exit_ns = now_ns() - tx;
            late_fallback = true;
        }
        else {
            if (marker.st.stack_priv_roots_skipped > 0) {
                if (!finish_stack_priv_roots_stw(interp, &marker.bitmap, &kt)) {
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
            int64_t t2 = now_ns();
            stw2_sweep_ns = t2 - t1;

            if (!stw2_oom) {
                vo = verify_candidates_stw(interp, &residue, 0, true, false);
                if (vo.oom) {
                    stw2_oom = true;
                }
            }

            int64_t t3 = now_ns();
            stw2_verify_ns = t3 - t2;

            _PyEval_StartTheWorld(interp);
            stw2_exit_ns = now_ns() - t3;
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
            int64_t tr0 = now_ns();
            for (size_t i = 0; i < vo.live_unpins.len; i++) {
                Py_DECREF(vo.live_unpins.data[i]);
            }
            pyobj_vec_clear(&vo.live_unpins);

            wr_callbacks_run += (int64_t)(vo.wr_cbs.len);
            run_weakref_callbacks_concurrent(&vo.wr_cbs);

            collected += (int64_t)(vo.delete_now.len);
            delete_garbage_concurrent(&vo.delete_now);
            reclaim_ns = now_ns() - tr0;

            // Phase 4 (Option a): If any unreachable objects had un-invoked `tp_finalize`, run them outside STW,
            // then run a tiny STW #3 re-verify over ONLY `finalized_set` (zero heap scan) to reclaim
            // non-resurrected objects in one call.
            if (vo.finalized_set.len > 0) {
                int64_t tf0 = now_ns();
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
                finalize_ns = now_ns() - tf0;

                int64_t t3_0 = now_ns();
                _PyEval_StopTheWorld(interp);
                int64_t t3_1 = now_ns();
                stw3_enter_ns = t3_1 - t3_0;

                __attribute__((cleanup(verify_outcome_free))) VerifyOutcome vo3 = verify_candidates_stw(
                    interp,
                    &vo.finalized_set,
                    1,
                    false,
                    true
                );

                int64_t t3_2 = now_ns();
                stw3_verify_ns = t3_2 - t3_1;

                _PyEval_StartTheWorld(interp);
                stw3_exit_ns = now_ns() - t3_2;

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

                int64_t tr3_0 = now_ns();
                wr_callbacks_run += (int64_t)(vo3.wr_cbs.len);
                run_weakref_callbacks_concurrent(&vo3.wr_cbs);

                for (size_t i = 0; i < vo3.live_unpins.len; i++) {
                    Py_DECREF(vo3.live_unpins.data[i]);
                }
                pyobj_vec_clear(&vo3.live_unpins);

                collected += (int64_t)(vo3.delete_now.len);
                delete_garbage_concurrent(&vo3.delete_now);
                reclaim_ns += (now_ns() - tr3_0);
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
    ok = ok && dict_set_i64(out, "collected", collected) == 0;
    ok = ok && dict_set_i64(out, "uncollectable", uncollectable) == 0;
    ok = ok && dict_set_i64(out, "finalizers_run", finalizers_run) == 0;
    ok = ok && dict_set_i64(out, "resurrected", resurrected) == 0;
    ok = ok && dict_set_i64(out, "weakref_callbacks_run", wr_callbacks_run) == 0;
    ok = ok && dict_set_i64(out, "used_abandoned_path", used_abandoned_path) == 0;
    ok = ok && dict_set_i64(out, "reentrant_skipped", 0) == 0;

    ok = ok && dict_set_i64(timings, "stw1_enter_ns", mst.stw1_enter_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw1_roots_ns", mst.stw1_roots_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw1_exit_ns", mst.stw1_exit_ns) == 0;
    ok = ok && dict_set_i64(timings, "mark_ns", mst.mark_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw2_enter_ns", stw2_enter_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw2_sweep_ns", stw2_sweep_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw2_verify_ns", stw2_verify_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw2_exit_ns", stw2_exit_ns) == 0;
    ok = ok && dict_set_i64(timings, "reclaim_ns", reclaim_ns) == 0;
    ok = ok && dict_set_i64(timings, "finalize_ns", finalize_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw3_enter_ns", stw3_enter_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw3_verify_ns", stw3_verify_ns) == 0;
    ok = ok && dict_set_i64(timings, "stw3_exit_ns", stw3_exit_ns) == 0;

    ok = ok && dict_set_i64(stats, "visited", mst.visited) == 0;
    ok = ok && dict_set_i64(stats, "max_frontier", mst.max_frontier) == 0;
    ok = ok && dict_set_i64(stats, "sweep_tracked", sweep_tracked) == 0;
    ok = ok && dict_set_i64(stats, "sweep_marked", sweep_marked) == 0;
    ok = ok && dict_set_i64(stats, "sweep_frozen", sweep_frozen) == 0;
    ok = ok && dict_set_i64(stats, "sweep_residue", sweep_residue) == 0;
    ok = ok && dict_set_i64(stats, "abandoned_segments", abandoned_segments) == 0;
    ok = ok && dict_set_i64(stats, "abandoned_os_list_segments", abandoned_os_list_segments) == 0;
    ok = ok && dict_set_i64(stats, "abandoned_arena_skipped", abandoned_arena_skipped) == 0;
    ok = ok && dict_set_i64(stats, "used_stock_fallback", used_stock_fallback) == 0;
    ok = ok && dict_set_i64(stats, "deferred_stripped", deferred_stripped) == 0;
    ok = ok && dict_set_i64(stats, "brc_queued_skipped", brc_queued_skipped) == 0;
    ok = ok && dict_set_i64(stats, "bitmap_bytes", bitmap_bytes) == 0;
    ok = ok && dict_set_i64(stats, "qsbr_reports", mst.qsbr_reports) == 0;
    ok = ok && dict_set_i64(stats, "stw_yields", mst.stw_yields) == 0;

    ok = ok && dict_set_steal(out, "timings", timings) == 0;
    ok = ok && dict_set_steal(out, "stats", stats) == 0;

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
