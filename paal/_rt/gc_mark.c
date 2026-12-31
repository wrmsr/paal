// Layer 1 concurrent GC marker: 2-level 32-byte-stride side-table mark bitmap and safe concurrent object graph
// traversal (`lock_plain_incref` + lock-free immutable walkers).

#include "gc.h"

#include "registry.h"

#include "internal/pycore_cell.h"
#include "internal/pycore_ceval.h"
#include "internal/pycore_critical_section.h"
#include "internal/pycore_dict.h"
#include "internal/pycore_gc.h"
#include "internal/pycore_interp_structs.h"
#include "internal/pycore_list.h"
#include "internal/pycore_moduleobject.h"
#include "internal/pycore_object.h"
#include "internal/pycore_qsbr.h"
#include "internal/pycore_runtime.h"
#include "internal/pycore_setobject.h"
#include "internal/pycore_tstate.h"
#include "internal/pycore_tuple.h"
#include "internal/pycore_typeobject.h"


// === === === //


// === 2-Level Side-Table Mark Bitmap ===


void
gc_mark_bitmap_free(MarkBitmap *bm)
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


const uint64_t *
gc_mark_bitmap_find_chunk(const MarkBitmap *bm, uint64_t key)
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


uint64_t *
gc_mark_bitmap_get_or_alloc_chunk(MarkBitmap *bm, uint64_t key)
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


// === Safe Concurrent Marker ===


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



bool
gc_marker_init(ConcurrentMarker *m, PyInterpreterState *interp, const KnownTypes *kt)
{
    memset(m, 0, sizeof(*m));
    m->interp = interp;
    m->kt = *kt;
    gc_mark_bitmap_init(&m->bitmap);

    if (!pyobj_vec_reserve(&m->worklist, 65536)) {
        m->oom = true;
        return false;
    }

    return true;
}


void
gc_marker_free(ConcurrentMarker *m)
{
    // Release any pinned refs still on worklist (e.g. after OOM early exit).
    for (size_t i = 0; i < m->worklist.len; i++) {
        Py_DECREF(m->worklist.data[i]);
    }

    pyobj_vec_free(&m->worklist);
    gc_mark_bitmap_free(&m->bitmap);
}



static inline void
marker_visit_child(ConcurrentMarker *m, PyObject *child)
{
    if (child == NULL || gc_marker_failed(m)) {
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

    if (!gc_mark_bitmap_test_and_set(&m->bitmap, child)) {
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
    if (obj == NULL || gc_marker_failed(m)) {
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

    if (!gc_mark_bitmap_test_and_set(&m->bitmap, obj)) {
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
    PyObject *obj = gc_stackref_to_obj_or_null(sr);
    if (obj == NULL) {
        return;
    }

    uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        return;
    }

    if (gc_classify_type(Py_TYPE(obj), &m->kt) == TC_PRIV_WRITER) {
        // Leave unmarked during STW #1: if reachable via any heap edge it will be discovered and safely
        // traversed during concurrent mark; if strictly stack-only it stays untouched until STW #2.
        m->st.stack_priv_roots_skipped++;
        return;
    }

    if (marker_enqueue_root_stw(m, obj)) {
        m->st.stack_roots_pinned++;
    }
}


void
gc_marker_snapshot_roots_stw(ConcurrentMarker *m)
{
    PyInterpreterState *interp = m->interp;

    int64_t t0 = gc_now_ns();
    _PyEval_StopTheWorld(interp);
    int64_t t1 = gc_now_ns();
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

    int64_t t2 = gc_now_ns();
    m->st.stw1_roots_ns = t2 - t1;
    _PyEval_StartTheWorld(interp);
    m->st.stw1_exit_ns = gc_now_ns() - t2;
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


void
gc_marker_drain_concurrent(ConcurrentMarker *m, long batch_qsbr)
{
    PyThreadState *tstate = PyThreadState_Get();
    _PyThreadStateImpl *ts = (_PyThreadStateImpl *)tstate;
    int64_t t0 = gc_now_ns();
    long since_qsbr = 0;

    while (m->worklist.len > 0 && !gc_marker_failed(m)) {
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

    m->st.mark_ns = gc_now_ns() - t0;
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
    if (gc_mark_bitmap_test_cached(&m->bitmap, op, &ctx->cache_key, &ctx->cache_words)) {
        m->st.sweep_marked++;
        return;
    }

    if ((gc_bits & _PyGC_BITS_FROZEN) != 0) {
        m->st.sweep_frozen++;
        return;
    }

    m->st.sweep_residue++;
    TypeClass tc = gc_classify_type(Py_TYPE(op), &m->kt);
    m->st.sweep_residue_by_class[tc]++;
}


void
gc_marker_verify_sweep_stw(ConcurrentMarker *m)
{
    PyInterpreterState *interp = m->interp;
    AUTO_VEC(U64Vec, u64_vec) free_bits = {0};
    __attribute__((cleanup(gc_page_blocks_map_free_deep))) PageBlocksMap delayed_by_page = {0};

    int64_t t0 = gc_now_ns();
    _PyEval_StopTheWorld(interp);
    int64_t t1 = gc_now_ns();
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

            gc_page_blocks_map_clear_deep(&delayed_by_page);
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
                    gc_sweep_page_unmarked_stw(page, obj_offset, delayed, &free_bits, verify_sweep_inspect_cb, &ctx);
                }
            }
        }
    }

    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    int64_t t2 = gc_now_ns();
    m->st.stw2_sweep_ns = t2 - t1;
    _PyEval_StartTheWorld(interp);
    m->st.stw2_exit_ns = gc_now_ns() - t2;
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

    KnownTypes kt = gc_init_known_types(sample_user_type, deque_type);
    PyInterpreterState *interp = PyInterpreterState_Get();

    __attribute__((cleanup(gc_marker_free))) ConcurrentMarker marker = {0};
    if (!gc_marker_init(&marker, interp, &kt)) {
        return PyErr_NoMemory();
    }

    if (root != NULL) {
        if (marker_enqueue_root_stw(&marker, root)) {
            marker.st.global_roots_pinned++;
        }
    }
    else {
        gc_marker_snapshot_roots_stw(&marker);
    }

    gc_marker_drain_concurrent(&marker, batch_qsbr);
    if (gc_marker_failed(&marker)) {
        return PyErr_NoMemory();
    }

    if (verify_stw) {
        gc_marker_verify_sweep_stw(&marker);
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
    ok = ok && gc_dict_set_i64(timings, "stw1_enter_ns", st->stw1_enter_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw1_roots_ns", st->stw1_roots_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw1_exit_ns", st->stw1_exit_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "mark_ns", st->mark_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw2_enter_ns", st->stw2_enter_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw2_sweep_ns", st->stw2_sweep_ns) == 0;
    ok = ok && gc_dict_set_i64(timings, "stw2_exit_ns", st->stw2_exit_ns) == 0;

    ok = ok && gc_dict_set_i64(stats, "global_roots_pinned", st->global_roots_pinned) == 0;
    ok = ok && gc_dict_set_i64(stats, "stack_roots_pinned", st->stack_roots_pinned) == 0;
    ok = ok && gc_dict_set_i64(stats, "stack_priv_roots_skipped", st->stack_priv_roots_skipped) == 0;
    ok = ok && gc_dict_set_i64(stats, "visited", st->visited) == 0;
    ok = ok && gc_dict_set_i64(stats, "max_frontier", st->max_frontier) == 0;
    ok = ok && gc_dict_set_i64(stats, "edges_seen", st->edges_seen) == 0;
    ok = ok && gc_dict_set_i64(stats, "skipped_untracked", st->skipped_untracked) == 0;
    ok = ok && gc_dict_set_i64(stats, "skipped_marked", st->skipped_marked) == 0;
    ok = ok && gc_dict_set_i64(stats, "pins", st->pins) == 0;
    ok = ok && gc_dict_set_i64(stats, "locks_taken", st->locks_taken) == 0;
    ok = ok && gc_dict_set_i64(stats, "type_locks_taken", st->type_locks_taken) == 0;
    ok = ok && gc_dict_set_i64(stats, "lockfree_nodes", st->lockfree_nodes) == 0;
    ok = ok && gc_dict_set_i64(stats, "skipped_set", st->skipped_set) == 0;
    ok = ok && gc_dict_set_i64(stats, "skipped_foreign", st->skipped_foreign) == 0;
    ok = ok && gc_dict_set_i64(stats, "skipped_frame_gen", st->skipped_frame_gen) == 0;
    ok = ok && gc_dict_set_i64(stats, "qsbr_reports", st->qsbr_reports) == 0;
    ok = ok && gc_dict_set_i64(stats, "stw_yields", st->stw_yields) == 0;

    ok = ok && gc_dict_set_i64(bm, "chunks", (int64_t)(marker.bitmap.chunks.len)) == 0;
    ok = ok && gc_dict_set_i64(bm, "bytes", (int64_t)(gc_mark_bitmap_bytes_used(&marker.bitmap))) == 0;
    ok = ok && gc_dict_set_i64(bm, "bits_set", marker.bitmap.bits_set) == 0;

    ok = ok && gc_dict_set_steal(out, "timings", timings) == 0;
    ok = ok && gc_dict_set_steal(out, "stats", stats) == 0;
    ok = ok && gc_dict_set_steal(out, "bitmap", bm) == 0;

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
            ok = ok && gc_dict_set_i64(sw_cls, GC_TYPE_CLASS_NAMES[i], st->sweep_residue_by_class[i]) == 0;
        }

        ok = ok && gc_dict_set_i64(sw, "pages", st->sweep_pages) == 0;
        ok = ok && gc_dict_set_i64(sw, "tracked", st->sweep_tracked) == 0;
        ok = ok && gc_dict_set_i64(sw, "marked", st->sweep_marked) == 0;
        ok = ok && gc_dict_set_i64(sw, "frozen", st->sweep_frozen) == 0;
        ok = ok && gc_dict_set_i64(sw, "residue", st->sweep_residue) == 0;
        ok = ok && gc_dict_set_i64(sw, "abandoned_segments", st->sweep_abandoned_segments) == 0;
        ok = ok && gc_dict_set_steal(sw, "residue_by_class", sw_cls) == 0;
        ok = ok && gc_dict_set_steal(out, "sweep", sw) == 0;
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
