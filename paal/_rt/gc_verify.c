// Layer 2 STW verification & concurrent reclaim: flat pointer-index table, trial-deletion cycle verification,
// deferred stackref accounting, weakref & per-thread unique-id teardown, and concurrent cycle breaking.

#include "gc.h"

#include "internal/pycore_brc.h"
#include "internal/pycore_dict.h"
#include "internal/pycore_gc.h"
#include "internal/pycore_interp_structs.h"
#include "internal/pycore_object.h"
#include "internal/pycore_object_stack.h"
#include "internal/pycore_runtime.h"
#include "internal/pycore_tstate.h"
#include "internal/pycore_typeobject.h"
#include "internal/pycore_uniqueid.h"


// === === === //


// === Flat-Table Trial-Deletion Verify & Concurrent Reclaim ===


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


void
gc_verify_outcome_free(VerifyOutcome *vo)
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
    if (gc_mark_bitmap_test_and_set(ma->bitmap, op)) {
        if (!pyobj_vec_push(ma->stack, op)) {
            ma->oom = true;
        }
    }

    return 0;
}


static void
finish_stack_priv_check_sr(_PyStackRef sr, MarkBitmap *bitmap, const KnownTypes *kt, PyObjVec *stack, bool *oom)
{
    PyObject *obj = gc_stackref_to_obj_or_null(sr);
    if (obj == NULL) {
        return;
    }

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        return;
    }

    if (gc_classify_type(Py_TYPE(obj), kt) == TC_PRIV_WRITER && gc_mark_bitmap_test_and_set(bitmap, obj)) {
        if (!pyobj_vec_push(stack, obj)) {
            *oom = true;
        }
    }
}


// Fast STW finish-mark for stack-only `list`/`set` roots skipped during STW #1 per §9.1.
// Runs inside STW #2 before page sweep so large stack-held subgraphs stay out of `residue`.
bool
gc_finish_stack_priv_roots_stw(PyInterpreterState *interp, MarkBitmap *bitmap, const KnownTypes *kt)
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


// Flags per candidate index inside `gc_verify_candidates_stw`.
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
    if (!gc_stackref_is_deferred(sr)) {
        return;
    }

    PyObject *obj = gc_stackref_to_obj_or_null(sr);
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
VerifyOutcome
gc_verify_candidates_stw(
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
        gc_verify_outcome_free(&out);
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


void
gc_run_weakref_callbacks_concurrent(WrCbVec *wr_cbs)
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


void
gc_delete_garbage_concurrent(PyObjVec *objs)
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
