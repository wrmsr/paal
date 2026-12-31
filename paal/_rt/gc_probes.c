// Stage 0 GC recon & micro-benchmark probes: pin-protocol throughput, refstate inspection, mutator refop overhead,
// QSBR backlog telemetry/hold tests, and symbol visibility recon.

#include "gc.h"

#include <dlfcn.h>

#include "registry.h"

#include "internal/pycore_ceval.h"
#include "internal/pycore_critical_section.h"
#include "internal/pycore_dict.h"
#include "internal/pycore_gc.h"
#include "internal/pycore_interp_structs.h"
#include "internal/pycore_list.h"
#include "internal/pycore_llist.h"
#include "internal/pycore_object.h"
#include "internal/pycore_qsbr.h"
#include "internal/pycore_runtime.h"
#include "internal/pycore_setobject.h"
#include "internal/pycore_tstate.h"
#include "internal/pycore_tuple.h"
#include "internal/pycore_typeobject.h"


// === === === //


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

    KnownTypes kt = gc_init_known_types(sample_user_type, NULL);
    PinBenchStats st = {0};

    AUTO_HSET(PyObjSet, pyobj_set) visited = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) worklist = {0};
    if (!pyobj_set_reserve(&visited, 65536) || !pyobj_vec_reserve(&worklist, 65536)) {
        return PyErr_NoMemory();
    }

    if (mode == PIN_STW) {
        PyInterpreterState *interp = PyInterpreterState_Get();
        MarkWork mw = {&visited, &worklist, 0};

        int64_t t0 = gc_now_ns();
        _PyEval_StopTheWorld(interp);
        gc_probe_mark_visit_cb(root, &mw);
        gc_probe_drain_mark_queue(&mw);
        _PyEval_StartTheWorld(interp);

        st.elapsed_ns = gc_now_ns() - t0;
        st.visited = (int64_t)(visited.len);
        st.edges_seen = mw.edges;
    }
    else {
        _PyThreadStateImpl *ts = (_PyThreadStateImpl *)(PyThreadState_Get());
        PinTraverseCtx ctx = {&kt, mode, &visited, &worklist, &st};

        int64_t t0 = gc_now_ns();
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

        st.elapsed_ns = gc_now_ns() - t0;
    }

    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    bool ok = true;
    ok = ok && gc_dict_set_i64(out, "visited", st.visited) == 0;
    ok = ok && gc_dict_set_i64(out, "edges_seen", st.edges_seen) == 0;
    ok = ok && gc_dict_set_i64(out, "skipped_untracked", st.skipped_untracked) == 0;
    ok = ok && gc_dict_set_i64(out, "skipped_seen", st.skipped_seen) == 0;
    ok = ok && gc_dict_set_i64(out, "pins", st.pins) == 0;
    ok = ok && gc_dict_set_i64(out, "pin_failed_shared_zero", st.pin_failed_shared_zero) == 0;
    ok = ok && gc_dict_set_i64(out, "pin_failed_other", st.pin_failed_other) == 0;
    ok = ok && gc_dict_set_i64(out, "locks_taken", st.locks_taken) == 0;
    ok = ok && gc_dict_set_i64(out, "qsbr_reports", st.qsbr_reports) == 0;
    ok = ok && gc_dict_set_i64(out, "unsupported_nodes", st.unsupported_nodes) == 0;
    ok = ok && gc_dict_set_i64(out, "elapsed_ns", st.elapsed_ns) == 0;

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
    ok = ok && gc_dict_set_i64(out, "total", total) == 0;
    ok = ok && gc_dict_set_i64(out, "owned_by_me", owned_by_me) == 0;
    ok = ok && gc_dict_set_i64(out, "unowned_tid0", unowned_tid0) == 0;
    ok = ok && gc_dict_set_i64(out, "uniquely_referenced", uniquely_ref) == 0;
    ok = ok && gc_dict_set_i64(out, "gc_shared_bit", gc_shared_bit) == 0;
    ok = ok && gc_dict_set_i64(out, "shared_zero", shared_zero) == 0;
    ok = ok && gc_dict_set_i64(out, "shared_init_nonzero", shared_init_nz) == 0;
    ok = ok && gc_dict_set_i64(out, "shared_maybe_weakref", shared_maybe_wr) == 0;
    ok = ok && gc_dict_set_i64(out, "shared_queued", shared_queued) == 0;
    ok = ok && gc_dict_set_i64(out, "shared_merged", shared_merged) == 0;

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

    int64_t t0 = gc_now_ns();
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
    int64_t elapsed_ns = gc_now_ns() - t0;

    PyObject *out = PyDict_New();
    if (out == NULL) {
        return NULL;
    }

    if (
        gc_dict_set_i64(out, "elapsed_ns", elapsed_ns) < 0 ||
        gc_dict_set_i64(out, "ops", (int64_t)n * rounds) < 0 ||
        gc_dict_set_i64(out, "unique_hits", unique_hits) < 0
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
    ok = ok && gc_dict_set_u64(out, "wr_seq", qs->wr_seq) == 0;
    ok = ok && gc_dict_set_u64(out, "rd_seq", qs->rd_seq) == 0;
    ok = ok && gc_dict_set_u64(out, "max_lag", qs->max_lag) == 0;
    ok = ok && gc_dict_set_i64(out, "thread_count", qs->thread_count) == 0;
    ok = ok && gc_dict_set_i64(out, "attached_threads", qs->attached) == 0;
    ok = ok && gc_dict_set_i64(out, "offline_threads", qs->offline) == 0;
    ok = ok && gc_dict_set_i64(out, "deferred_count", qs->deferred_count) == 0;
    ok = ok && gc_dict_set_u64(out, "deferred_memory", qs->deferred_memory) == 0;
    ok = ok && gc_dict_set_u64(out, "deferred_page_memory", qs->deferred_page_memory) == 0;
    ok = ok && gc_dict_set_i64(out, "delayed_pages", qs->delayed_pages) == 0;
    ok = ok && gc_dict_set_i64(out, "thread_free_chunks", qs->thread_free_chunks) == 0;
    ok = ok && gc_dict_set_i64(out, "interp_free_chunks", qs->interp_free_chunks) == 0;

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

    int64_t t0 = gc_now_ns();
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

    int64_t hold_ns = gc_now_ns() - t0;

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
        gc_dict_set_i64(out, "hold_ns", hold_ns) < 0 ||
        gc_dict_set_u64(out, "start_seq", start_seq) < 0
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
        if (gc_dict_set_u64(out, symbols[i], (uintptr_t)addr) < 0) {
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
