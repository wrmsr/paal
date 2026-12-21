// Concurrent-GC probes (Stage 0) and Layer 1 side-table concurrent marker.
//
// Strictly orthogonal to the JIT runtime: self-registers `gc_*` functions via `RT_METHOD`, holds zero global PyObject
// state, adds zero `RT_HELPER` entries, and is consumed only by the walled-off `paal/gc` subpackage.

#include "python.hh"
#include "registry.hh"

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

#include <dlfcn.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <new>
#include <string>
#include <thread>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>


namespace rt {
namespace {


using SteadyClock = std::chrono::steady_clock;

inline int64_t
now_ns() noexcept
{
    return std::chrono::duration_cast<std::chrono::nanoseconds>(SteadyClock::now().time_since_epoch()).count();
}


inline PyObject *
stackref_to_obj_or_null(_PyStackRef sr) noexcept
{
    uintptr_t bits = sr.bits;
    if (bits <= Py_TAG_BITS) {
        return nullptr;
    }
    uintptr_t tag = bits & Py_TAG_BITS;
    if (tag == Py_INT_TAG || tag == Py_TAG_INVALID) {
        return nullptr;
    }
    return reinterpret_cast<PyObject *>(bits & ~static_cast<uintptr_t>(Py_TAG_REFCNT));
}


inline bool
stackref_is_deferred(_PyStackRef sr) noexcept
{
    return (sr.bits & Py_TAG_BITS) == Py_TAG_REFCNT && sr.bits > Py_TAG_BITS;
}


inline int
dict_set_i64(PyObject *d, const char *key, int64_t val)
{
    PyObject *v = PyLong_FromLongLong(static_cast<long long>(val));
    if (v == nullptr) {
        return -1;
    }
    int rc = PyDict_SetItemString(d, key, v);
    Py_DECREF(v);
    return rc;
}


inline int
dict_set_u64(PyObject *d, const char *key, uint64_t val)
{
    PyObject *v = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(val));
    if (v == nullptr) {
        return -1;
    }
    int rc = PyDict_SetItemString(d, key, v);
    Py_DECREF(v);
    return rc;
}


inline int
dict_set_steal(PyObject *d, const char *key, PyObject *val)
{
    if (val == nullptr) {
        return -1;
    }
    int rc = PyDict_SetItemString(d, key, val);
    Py_DECREF(val);
    return rc;
}


// === Type classification for concurrency-safe traversal census ===


enum TypeClass : uint8_t {
    TC_IMMUTABLE_SAFE = 0,
    TC_LOCKED_SAFE = 1,
    TC_PRIV_WRITER = 2,
    TC_FRAME_GEN = 3,
    TC_FOREIGN = 4,
    TC_COUNT = 5,
};

static const char *const kTypeClassNames[TC_COUNT] = {
    "immutable_safe",
    "locked_safe",
    "priv_writer",
    "frame_gen",
    "foreign",
};


struct KnownTypes {
    traverseproc subtype_trav = nullptr;
    traverseproc list_trav = nullptr;
    traverseproc set_trav = nullptr;
    traverseproc dict_trav = nullptr;
    traverseproc tuple_trav = nullptr;
    traverseproc func_trav = nullptr;
    traverseproc cell_trav = nullptr;
    traverseproc method_trav = nullptr;
    traverseproc module_trav = nullptr;
    traverseproc type_trav = nullptr;
    traverseproc frame_trav = nullptr;
    traverseproc gen_trav = nullptr;
    traverseproc coro_trav = nullptr;
    traverseproc agen_trav = nullptr;
    traverseproc deque_trav = nullptr;
    PyTypeObject *deque_type = nullptr;
};


static KnownTypes
init_known_types(PyObject *sample_user_type, PyObject *deque_type_obj) noexcept
{
    KnownTypes kt;
    if (sample_user_type != nullptr && PyType_Check(sample_user_type)) {
        kt.subtype_trav = reinterpret_cast<PyTypeObject *>(sample_user_type)->tp_traverse;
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
    if (deque_type_obj != nullptr && PyType_Check(deque_type_obj)) {
        kt.deque_type = reinterpret_cast<PyTypeObject *>(deque_type_obj);
        kt.deque_trav = kt.deque_type->tp_traverse;
    }
    return kt;
}


static TypeClass
classify_type(PyTypeObject *tp, const KnownTypes &kt) noexcept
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
        (kt.deque_type != nullptr && tp == kt.deque_type)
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
    if (tr == nullptr) {
        return TC_IMMUTABLE_SAFE;
    }
    if (kt.subtype_trav != nullptr && tr == kt.subtype_trav) {
        // Check if this heap subtype inherits from a known unsafe base (list/set/gen) vs object/dict/tuple.
        if (PyType_IsSubtype(tp, &PyList_Type) || PyType_IsSubtype(tp, &PySet_Type)) {
            return TC_PRIV_WRITER;
        }
        return TC_LOCKED_SAFE;
    }
    if (tr == kt.tuple_trav || tr == kt.method_trav) {
        return TC_IMMUTABLE_SAFE;
    }
    if (tr == kt.list_trav || tr == kt.set_trav) {
        return TC_PRIV_WRITER;
    }
    if (
        tr == kt.dict_trav ||
        tr == kt.cell_trav ||
        tr == kt.func_trav ||
        tr == kt.module_trav ||
        tr == kt.type_trav ||
        (kt.deque_trav != nullptr && tr == kt.deque_trav)
    ) {
        return TC_LOCKED_SAFE;
    }
    if (tr == kt.frame_trav || tr == kt.gen_trav || tr == kt.coro_trav || tr == kt.agen_trav) {
        return TC_FRAME_GEN;
    }
    return TC_FOREIGN;
}


// === Read-only mimalloc heap walker (STW only) ===


struct HeapWalkStats {
    int64_t freelist_walk_ns = 0;
    int64_t block_scan_ns = 0;
    int64_t pages_gc = 0;
    int64_t pages_gc_pre = 0;
    int64_t pages_all_live_fast = 0;
    int64_t pages_all_free_skip = 0;
    int64_t pages_bitmap_walk = 0;
    int64_t total_capacity = 0;
    int64_t total_live_blocks = 0;
    int64_t total_free_blocks = 0;
    int64_t free_list_steps = 0;
    int64_t delayed_free_blocks = 0;
    int64_t abandoned_segments = 0;
    int64_t tracked_active = 0;
    int64_t untracked_in_gc_heaps = 0;
    int64_t frozen_count = 0;
    int64_t deferred_count = 0;
    int64_t gc_shared_bit_count = 0;
    int64_t shared_zero = 0;
    int64_t shared_init_nonzero = 0;
    int64_t shared_maybe_weakref = 0;
    int64_t shared_queued = 0;
    int64_t shared_merged = 0;
    int64_t immortal_tracked = 0;
    int64_t bitmap_mismatch_pages = 0;
};


static void
mark_freelist_chain(
    const mi_page_t *page,
    mi_block_t *head,
    const uint8_t *start,
    size_t bsize,
    uint16_t cap,
    std::vector<uint64_t> &free_bits,
    int64_t &steps,
    int64_t &marked_free
) noexcept
{
    const uintptr_t *keys = nullptr;
#if (MI_ENCODE_FREELIST || MI_PADDING)
    keys = page->keys;
#endif
    mi_block_t *blk = head;
    while (blk != nullptr) {
        steps++;
        const uint8_t *bp = reinterpret_cast<const uint8_t *>(blk);
        if (bp >= start) {
            size_t diff = static_cast<size_t>(bp - start);
            size_t idx = diff / bsize;
            if (idx < cap) {
                uint64_t mask = uint64_t{1} << (idx & 63);
                if ((free_bits[idx >> 6] & mask) == 0) {
                    free_bits[idx >> 6] |= mask;
                    marked_free++;
                }
            }
        }
        blk = mi_block_nextx(page, blk, keys);
    }
}


static void
walk_active_gc_heaps_stw(
    PyInterpreterState *interp,
    std::vector<PyObject *> &tracked_out,
    HeapWalkStats &st
)
{
    if (interp->mimalloc.subproc != nullptr) {
        st.abandoned_segments = static_cast<int64_t>(
            mi_atomic_load_relaxed(&interp->mimalloc.subproc->abandoned_count)
        );
    }

    std::vector<uint64_t> free_bits;
    std::unordered_map<const mi_page_t *, std::vector<mi_block_t *>> delayed_by_page;

    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
        if (!ts->mimalloc.initialized) {
            continue;
        }

        for (int hid = _Py_MIMALLOC_HEAP_GC; hid <= _Py_MIMALLOC_HEAP_GC_PRE; hid++) {
            mi_heap_t *heap = &ts->mimalloc.heaps[hid];
            const size_t obj_offset = (hid == _Py_MIMALLOC_HEAP_GC_PRE) ? (2 * sizeof(PyObject *)) : 0;

            // Collect thread_delayed_free blocks per page without mutating the heap.
            delayed_by_page.clear();
            int64_t t_dl0 = now_ns();
            mi_block_t *dblk = mi_atomic_load_relaxed(&heap->thread_delayed_free);
            while (dblk != nullptr) {
                st.delayed_free_blocks++;
                st.free_list_steps++;
                mi_page_t *dp = _mi_ptr_page(dblk);
                if (dp != nullptr) {
                    delayed_by_page[dp].push_back(dblk);
                }
                dblk = mi_block_nextx(heap, dblk, heap->keys);
            }
            st.freelist_walk_ns += (now_ns() - t_dl0);

            for (size_t bin = 0; bin <= MI_BIN_FULL; bin++) {
                for (mi_page_t *page = heap->pages[bin].first; page != nullptr; page = page->next) {
                    uint16_t cap = page->capacity;
                    if (cap == 0 || page->page_start == nullptr || page->block_size == 0) {
                        continue;
                    }
                    if (hid == _Py_MIMALLOC_HEAP_GC) {
                        st.pages_gc++;
                    }
                    else {
                        st.pages_gc_pre++;
                    }
                    st.total_capacity += cap;

                    const uint8_t *start = page->page_start;
                    const size_t bsize = page->block_size;
                    mi_block_t *tf = mi_page_thread_free(page);
                    auto dl_it = delayed_by_page.find(page);
                    const bool has_delayed = (dl_it != delayed_by_page.end() && !dl_it->second.empty());

                    if (page->used == 0 && tf == nullptr && !has_delayed) {
                        st.pages_all_free_skip++;
                        st.total_free_blocks += cap;
                        continue;
                    }

                    auto record_live_block = [&](const uint8_t *blk_ptr) {
                        st.total_live_blocks++;
                        PyObject *op = reinterpret_cast<PyObject *>(const_cast<uint8_t *>(blk_ptr + obj_offset));
                        uint8_t gc_bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
                        if ((gc_bits & _PyGC_BITS_TRACKED) == 0) {
                            st.untracked_in_gc_heaps++;
                            return;
                        }
                        st.tracked_active++;
                        if (gc_bits & _PyGC_BITS_FROZEN) {
                            st.frozen_count++;
                        }
                        if (gc_bits & _PyGC_BITS_DEFERRED) {
                            st.deferred_count++;
                        }
                        if (gc_bits & _PyGC_BITS_SHARED) {
                            st.gc_shared_bit_count++;
                        }
                        if (_Py_IsImmortal(op)) {
                            st.immortal_tracked++;
                        }
                        Py_ssize_t sh = _Py_atomic_load_ssize_relaxed(&op->ob_ref_shared);
                        if (sh == 0) {
                            st.shared_zero++;
                        }
                        else {
                            Py_ssize_t fl = sh & _Py_REF_SHARED_FLAG_MASK;
                            if (fl == _Py_REF_SHARED_INIT) {
                                st.shared_init_nonzero++;
                            }
                            else if (fl == _Py_REF_MAYBE_WEAKREF) {
                                st.shared_maybe_weakref++;
                            }
                            else if (fl == _Py_REF_QUEUED) {
                                st.shared_queued++;
                            }
                            else {
                                st.shared_merged++;
                            }
                        }
                        tracked_out.push_back(op);
                    };

                    if (
                        page->used == cap &&
                        page->free == nullptr &&
                        page->local_free == nullptr &&
                        tf == nullptr &&
                        !has_delayed
                    ) {
                        st.pages_all_live_fast++;
                        int64_t t_s0 = now_ns();
                        for (uint16_t i = 0; i < cap; i++) {
                            record_live_block(start + static_cast<size_t>(i) * bsize);
                        }
                        st.block_scan_ns += (now_ns() - t_s0);
                        continue;
                    }

                    st.pages_bitmap_walk++;
                    int64_t t_f0 = now_ns();
                    const size_t nwords = (static_cast<size_t>(cap) + 63) / 64;
                    free_bits.assign(nwords, 0);
                    if ((cap & 63) != 0) {
                        free_bits[nwords - 1] = ~uint64_t{0} << (cap & 63);
                    }
                    int64_t marked_free = 0;
                    mark_freelist_chain(page, page->free, start, bsize, cap, free_bits, st.free_list_steps, marked_free);
                    mark_freelist_chain(
                        page, page->local_free, start, bsize, cap, free_bits, st.free_list_steps, marked_free
                    );
                    mark_freelist_chain(page, tf, start, bsize, cap, free_bits, st.free_list_steps, marked_free);
                    if (has_delayed) {
                        for (mi_block_t *db : dl_it->second) {
                            const uint8_t *bp = reinterpret_cast<const uint8_t *>(db);
                            if (bp >= start) {
                                size_t idx = static_cast<size_t>(bp - start) / bsize;
                                if (idx < cap) {
                                    uint64_t mask = uint64_t{1} << (idx & 63);
                                    if ((free_bits[idx >> 6] & mask) == 0) {
                                        free_bits[idx >> 6] |= mask;
                                        marked_free++;
                                    }
                                }
                            }
                        }
                    }
                    st.total_free_blocks += marked_free;
                    st.freelist_walk_ns += (now_ns() - t_f0);

                    int64_t t_s0 = now_ns();
                    int64_t page_live = 0;
                    for (size_t w = 0; w < nwords; w++) {
                        uint64_t live_mask = ~free_bits[w];
                        while (live_mask != 0) {
                            unsigned bit = static_cast<unsigned>(__builtin_ctzll(live_mask));
                            live_mask &= (live_mask - 1);
                            size_t idx = (w << 6) + bit;
                            record_live_block(start + idx * bsize);
                            page_live++;
                        }
                    }
                    if (page_live + marked_free != static_cast<int64_t>(cap)) {
                        st.bitmap_mismatch_pages++;
                    }
                    st.block_scan_ns += (now_ns() - t_s0);
                }
            }
        }
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
}


// === Root marking simulation (read-only side set, STW only) ===


struct MarkWork {
    std::unordered_set<PyObject *> *visited;
    std::vector<PyObject *> *queue;
    int64_t edges = 0;
};


static int
mark_visit_cb(PyObject *op, void *arg) noexcept
{
    if (op == nullptr) {
        return 0;
    }
    auto *mw = static_cast<MarkWork *>(arg);
    mw->edges++;
    uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        return 0;
    }
    if (mw->visited->insert(op).second) {
        mw->queue->push_back(op);
    }
    return 0;
}


static void
drain_mark_queue(MarkWork &mw)
{
    size_t head = 0;
    while (head < mw.queue->size()) {
        PyObject *op = (*mw.queue)[head++];
        traverseproc trav = Py_TYPE(op)->tp_traverse;
        if (trav != nullptr) {
            trav(op, mark_visit_cb, &mw);
        }
    }
    mw.queue->clear();
}


struct EdgeCountArg {
    int64_t edges = 0;
};


static int
count_edge_cb(PyObject *op, void *arg) noexcept
{
    if (op != nullptr) {
        static_cast<EdgeCountArg *>(arg)->edges++;
    }
    return 0;
}


struct StackScanStats {
    int64_t frames = 0;
    int64_t stack_slots = 0;
    int64_t c_stack_refs = 0;
    int64_t deferred_refs = 0;
    int64_t null_sp_frames = 0;
};


static void
collect_thread_stack_roots_stw(
    PyInterpreterState *interp,
    std::vector<PyObject *> &stack_roots,
    std::unordered_map<PyObject *, Py_ssize_t> *deferred_counts,
    StackScanStats &sst
)
{
    auto note_sr = [&](_PyStackRef sr) {
        PyObject *obj = stackref_to_obj_or_null(sr);
        if (obj == nullptr) {
            return;
        }
        uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
        if (stackref_is_deferred(sr) && (bits & _PyGC_BITS_DEFERRED) != 0) {
            sst.deferred_refs++;
            if (deferred_counts != nullptr) {
                (*deferred_counts)[obj] += 1;
            }
        }
        if ((bits & _PyGC_BITS_TRACKED) != 0) {
            stack_roots.push_back(obj);
        }
    };

    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
        for (_PyInterpreterFrame *f = t->current_frame; f != nullptr; f = f->previous) {
            if (f->owner > FRAME_OWNED_BY_FRAME_OBJECT) {
                continue;
            }
            sst.frames++;
            if (f->stackpointer == nullptr) {
                sst.null_sp_frames++;
                continue;
            }
            note_sr(f->f_funcobj);
            note_sr(f->f_executable);
            for (_PyStackRef *p = f->localsplus; p < f->stackpointer; p++) {
                sst.stack_slots++;
                note_sr(*p);
            }
        }
        for (_PyCStackRef *cr = ts->c_stack_refs; cr != nullptr; cr = cr->next) {
            sst.c_stack_refs++;
            note_sr(cr->ref);
        }
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
}


// === Read-only trial cycle deduction on unmarked residue (STW only) ===


struct CycleAnalysisResult {
    int64_t verify_residue_ns = 0;
    int64_t unreachable_total = 0;
    int64_t unreachable_by_class[TC_COUNT] = {};
    int64_t components_total = 0;
    int64_t components_pure_priv = 0;
    int64_t objects_in_pure_priv_components = 0;
    bool skipped_deferred = false;
};


struct SubtractArg {
    std::unordered_map<PyObject *, Py_ssize_t> *gc_refs;
};


static int
subtract_ref_cb(PyObject *op, void *arg) noexcept
{
    if (op == nullptr) {
        return 0;
    }
    auto *sa = static_cast<SubtractArg *>(arg);
    auto it = sa->gc_refs->find(op);
    if (it != sa->gc_refs->end()) {
        it->second -= 1;
    }
    return 0;
}


struct ReachArg {
    std::unordered_map<PyObject *, Py_ssize_t> *gc_refs;
    std::unordered_set<PyObject *> *reachable;
    std::vector<PyObject *> *queue;
};


static int
reach_cb(PyObject *op, void *arg) noexcept
{
    if (op == nullptr) {
        return 0;
    }
    auto *ra = static_cast<ReachArg *>(arg);
    if (ra->gc_refs->find(op) != ra->gc_refs->end()) {
        if (ra->reachable->insert(op).second) {
            ra->queue->push_back(op);
        }
    }
    return 0;
}


struct CompEdgeArg {
    const std::unordered_map<PyObject *, size_t> *unreach_idx;
    std::vector<std::vector<size_t>> *adj;
    size_t src_idx;
};


static int
comp_edge_cb(PyObject *op, void *arg) noexcept
{
    if (op == nullptr) {
        return 0;
    }
    auto *ca = static_cast<CompEdgeArg *>(arg);
    auto it = ca->unreach_idx->find(op);
    if (it != ca->unreach_idx->end() && it->second != ca->src_idx) {
        (*ca->adj)[ca->src_idx].push_back(it->second);
        (*ca->adj)[it->second].push_back(ca->src_idx);
    }
    return 0;
}


static CycleAnalysisResult
analyze_residue_cycles_stw(
    PyInterpreterState *interp,
    const std::vector<PyObject *> &residue,
    const std::unordered_map<PyObject *, Py_ssize_t> &deferred_stack_counts,
    bool has_null_sp,
    const KnownTypes &kt
)
{
    CycleAnalysisResult res;
    res.skipped_deferred = has_null_sp;
    if (residue.empty()) {
        return res;
    }

    int64_t t0 = now_ns();

    std::unordered_map<PyObject *, Py_ssize_t> gc_refs;
    gc_refs.reserve(residue.size() * 2);
    for (PyObject *op : residue) {
        if (_Py_IsImmortal(op)) {
            continue;
        }
        uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
        if (has_null_sp && (bits & _PyGC_BITS_DEFERRED) != 0) {
            continue;
        }
        uint32_t local = _Py_atomic_load_uint32_relaxed(&op->ob_ref_local);
        Py_ssize_t shared = _Py_atomic_load_ssize_relaxed(&op->ob_ref_shared);
        Py_ssize_t rc = static_cast<Py_ssize_t>(local) + (shared >> _Py_REF_SHARED_SHIFT);
        if ((bits & _PyGC_BITS_DEFERRED) != 0) {
            rc -= _Py_REF_DEFERRED;
        }
        gc_refs.emplace(op, rc);
    }

    // Account for pending per-thread refcount deltas and BRC merge queues (read-only).
    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);

        // Per-thread refcounts indexed by unique_id.
        Py_ssize_t rsz = ts->refcounts.size;
        Py_ssize_t tsz = interp->unique_ids.size;
        Py_ssize_t lim = (rsz < tsz) ? rsz : tsz;
        if (ts->refcounts.values != nullptr && interp->unique_ids.table != nullptr) {
            for (Py_ssize_t i = 0; i < lim; i++) {
                Py_ssize_t delta = ts->refcounts.values[i];
                if (delta == 0) {
                    continue;
                }
                PyObject *obj = interp->unique_ids.table[i].obj;
                // Free-list entries point back into `table`; only real objects sit outside `table`.
                uintptr_t p = reinterpret_cast<uintptr_t>(obj);
                uintptr_t tbeg = reinterpret_cast<uintptr_t>(interp->unique_ids.table);
                uintptr_t tend = tbeg + static_cast<uintptr_t>(tsz) * sizeof(_Py_unique_id_entry);
                if (obj == nullptr || (p >= tbeg && p < tend)) {
                    continue;
                }
                auto it = gc_refs.find(obj);
                if (it != gc_refs.end()) {
                    it->second += delta;
                }
            }
        }

        // BRC queued objects already have their decrements reflected in `ob_ref_shared`; queueing only requests that
        // the owning thread merge `ob_ref_local` and `ob_ref_shared` (and dealloc if the sum reaches 0).
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    // Add deferred stack references.
    for (const auto &kv : deferred_stack_counts) {
        auto it = gc_refs.find(kv.first);
        if (it != gc_refs.end()) {
            it->second += kv.second;
        }
    }

    // Subtract internal edges among residue objects.
    SubtractArg sa{&gc_refs};
    for (const auto &kv : gc_refs) {
        traverseproc trav = Py_TYPE(kv.first)->tp_traverse;
        if (trav != nullptr) {
            trav(kv.first, subtract_ref_cb, &sa);
        }
    }

    // Propagate reachability from externally referenced residue objects (gc_refs > 0).
    std::unordered_set<PyObject *> reachable;
    std::vector<PyObject *> queue;
    for (const auto &kv : gc_refs) {
        if (kv.second > 0) {
            if (reachable.insert(kv.first).second) {
                queue.push_back(kv.first);
            }
        }
    }
    ReachArg ra{&gc_refs, &reachable, &queue};
    size_t head = 0;
    while (head < queue.size()) {
        PyObject *op = queue[head++];
        traverseproc trav = Py_TYPE(op)->tp_traverse;
        if (trav != nullptr) {
            trav(op, reach_cb, &ra);
        }
    }

    // Collect unreachable objects.
    std::vector<PyObject *> unreach;
    for (const auto &kv : gc_refs) {
        if (reachable.find(kv.first) == reachable.end()) {
            unreach.push_back(kv.first);
        }
    }
    res.verify_residue_ns = now_ns() - t0;
    res.unreachable_total = static_cast<int64_t>(unreach.size());

    if (unreach.empty()) {
        return res;
    }

    std::unordered_map<PyObject *, size_t> unreach_idx;
    unreach_idx.reserve(unreach.size() * 2);
    std::vector<TypeClass> unreach_tc(unreach.size());
    for (size_t i = 0; i < unreach.size(); i++) {
        unreach_idx.emplace(unreach[i], i);
        TypeClass tc = classify_type(Py_TYPE(unreach[i]), kt);
        unreach_tc[i] = tc;
        res.unreachable_by_class[tc]++;
    }

    // Weakly connected components of the unreachable subgraph to classify pure private-container cycles.
    std::vector<std::vector<size_t>> adj(unreach.size());
    for (size_t i = 0; i < unreach.size(); i++) {
        CompEdgeArg ca{&unreach_idx, &adj, i};
        traverseproc trav = Py_TYPE(unreach[i])->tp_traverse;
        if (trav != nullptr) {
            trav(unreach[i], comp_edge_cb, &ca);
        }
    }
    std::vector<uint8_t> seen(unreach.size(), 0);
    std::vector<size_t> comp_q;
    for (size_t i = 0; i < unreach.size(); i++) {
        if (seen[i]) {
            continue;
        }
        res.components_total++;
        bool all_priv = true;
        int64_t comp_size = 0;
        seen[i] = 1;
        comp_q.clear();
        comp_q.push_back(i);
        size_t ch = 0;
        while (ch < comp_q.size()) {
            size_t u = comp_q[ch++];
            comp_size++;
            if (unreach_tc[u] != TC_PRIV_WRITER) {
                all_priv = false;
            }
            for (size_t v : adj[u]) {
                if (!seen[v]) {
                    seen[v] = 1;
                    comp_q.push_back(v);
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
visit_count_cb(PyObject *op, void *arg) noexcept
{
    (void)op;
    (*static_cast<int64_t *>(arg))++;
    return 1;
}


// === Python entrypoints ===


static int64_t
count_interp_threads(PyInterpreterState *interp) noexcept
{
    int64_t n = 0;
    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
        n++;
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
    return n;
}


static PyObject *
py_gc_measure_stw(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 1) {
        PyErr_SetString(PyExc_TypeError, "gc_measure_stw() takes at most 1 argument (iters)");
        return nullptr;
    }
    long iters = 20;
    if (nargs == 1) {
        iters = PyLong_AsLong(args[0]);
        if (iters == -1 && PyErr_Occurred()) {
            return nullptr;
        }
        if (iters < 1) {
            iters = 1;
        }
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    std::vector<int64_t> stop_ns;
    std::vector<int64_t> start_ns;
    std::vector<int64_t> total_ns;
    stop_ns.reserve(static_cast<size_t>(iters));
    start_ns.reserve(static_cast<size_t>(iters));
    total_ns.reserve(static_cast<size_t>(iters));
    int64_t thread_count = 0;

    for (long i = 0; i < iters; i++) {
        int64_t t0 = now_ns();
        _PyEval_StopTheWorld(interp);
        int64_t t1 = now_ns();
        thread_count = count_interp_threads(interp);
        _PyEval_StartTheWorld(interp);
        int64_t t2 = now_ns();
        stop_ns.push_back(t1 - t0);
        start_ns.push_back(t2 - t1);
        total_ns.push_back(t2 - t0);
    }

    auto to_py_list = [](const std::vector<int64_t> &v) -> PyObject * {
        PyObject *lst = PyList_New(static_cast<Py_ssize_t>(v.size()));
        if (lst == nullptr) {
            return nullptr;
        }
        for (size_t i = 0; i < v.size(); i++) {
            PyObject *x = PyLong_FromLongLong(static_cast<long long>(v[i]));
            if (x == nullptr) {
                Py_DECREF(lst);
                return nullptr;
            }
            PyList_SET_ITEM(lst, static_cast<Py_ssize_t>(i), x);
        }
        return lst;
    };

    PyObject *out = PyDict_New();
    if (out == nullptr) {
        return nullptr;
    }
    if (
        dict_set_i64(out, "iters", iters) < 0 ||
        dict_set_i64(out, "thread_count", static_cast<int64_t>(thread_count)) < 0 ||
        dict_set_steal(out, "stop_ns", to_py_list(stop_ns)) < 0 ||
        dict_set_steal(out, "start_ns", to_py_list(start_ns)) < 0 ||
        dict_set_steal(out, "total_ns", to_py_list(total_ns)) < 0
    ) {
        Py_DECREF(out);
        return nullptr;
    }
    return out;
}
RT_METHOD(
    gc_measure_stw,
    py_gc_measure_stw,
    METH_FASTCALL,
    PyDoc_STR("Measure _PyEval_StopTheWorld / _PyEval_StartTheWorld latency.")
);


struct ForeignSummary {
    int64_t count = 0;
    int64_t edges = 0;
};


static PyObject *
py_gc_snapshot(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 4) {
        PyErr_SetString(
            PyExc_TypeError,
            "gc_snapshot() takes at most 4 arguments (sample_user_type, deque_type, include_cycles, max_foreign)"
        );
        return nullptr;
    }
    PyObject *sample_user_type = (nargs >= 1 && args[0] != Py_None) ? args[0] : nullptr;
    PyObject *deque_type = (nargs >= 2 && args[1] != Py_None) ? args[1] : nullptr;
    bool include_cycles = true;
    if (nargs >= 3) {
        int b = PyObject_IsTrue(args[2]);
        if (b < 0) {
            return nullptr;
        }
        include_cycles = (b != 0);
    }
    long max_foreign = 20;
    if (nargs >= 4) {
        max_foreign = PyLong_AsLong(args[3]);
        if (max_foreign == -1 && PyErr_Occurred()) {
            return nullptr;
        }
        if (max_foreign < 0) {
            max_foreign = 0;
        }
    }

    KnownTypes kt = init_known_types(sample_user_type, deque_type);
    PyInterpreterState *interp = PyInterpreterState_Get();

    HeapWalkStats hst;
    StackScanStats sst;
    CycleAnalysisResult cyc;
    std::vector<PyObject *> tracked_objs;
    tracked_objs.reserve(65536);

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

    int64_t all_by_class[TC_COUNT] = {};
    int64_t marked_by_class[TC_COUNT] = {};
    int64_t residue_by_class[TC_COUNT] = {};
    std::unordered_map<std::string, ForeignSummary> foreign_all_map;
    std::unordered_map<std::string, ForeignSummary> foreign_res_map;

    int64_t t_stw0 = now_ns();
    _PyEval_StopTheWorld(interp);
    stw_enter_ns = now_ns() - t_stw0;

    thread_count = count_interp_threads(interp);
    freeze_active = static_cast<int64_t>(interp->gc.freeze_active);
    long_lived_total = static_cast<int64_t>(interp->gc.long_lived_total);
    young_count = static_cast<int64_t>(interp->gc.young.count);

    // 1. Walk active threads' GC and GC_PRE mimalloc heaps.
    walk_active_gc_heaps_stw(interp, tracked_objs, hst);

    // 2. Mark-alive from stock global roots (without thread stacks).
    std::unordered_set<PyObject *> visited;
    visited.reserve(tracked_objs.size() + 1024);
    std::vector<PyObject *> queue;
    queue.reserve(8192);
    MarkWork mw{&visited, &queue, 0};

    int64_t t_mg0 = now_ns();
    if (interp->sysdict != nullptr) {
        mark_visit_cb(interp->sysdict, &mw);
    }
    if (interp->builtins != nullptr) {
        mark_visit_cb(interp->builtins, &mw);
    }
    if (interp->dict != nullptr) {
        mark_visit_cb(interp->dict, &mw);
    }
    for (size_t i = 0; i < interp->types.builtins.num_initialized; i++) {
        managed_static_type_state &ts = interp->types.builtins.initialized[i];
        if (ts.tp_dict != nullptr) {
            mark_visit_cb(ts.tp_dict, &mw);
        }
        if (ts.tp_subclasses != nullptr) {
            mark_visit_cb(ts.tp_subclasses, &mw);
        }
    }
    for (size_t i = 0; i < interp->types.for_extensions.num_initialized; i++) {
        managed_static_type_state &ts = interp->types.for_extensions.initialized[i];
        if (ts.tp_dict != nullptr) {
            mark_visit_cb(ts.tp_dict, &mw);
        }
        if (ts.tp_subclasses != nullptr) {
            mark_visit_cb(ts.tp_subclasses, &mw);
        }
    }
    drain_mark_queue(mw);
    mark_global_roots_ns = now_ns() - t_mg0;
    marked_global_roots = static_cast<int64_t>(visited.size());
    mark_global_edges = mw.edges;

    // 3. Scan thread stacks and c_stack_refs.
    std::vector<PyObject *> stack_roots;
    stack_roots.reserve(1024);
    std::unordered_map<PyObject *, Py_ssize_t> deferred_stack_counts;
    int64_t t_ss0 = now_ns();
    collect_thread_stack_roots_stw(interp, stack_roots, include_cycles ? &deferred_stack_counts : nullptr, sst);
    stack_scan_ns = now_ns() - t_ss0;

    // 3a. Mark from stack roots obeying the §9.1 private-container rule (do not descend into stack-only list/set).
    // Defer direct stack-held list/set candidates without marking them visited yet, so if any other stack root reaches
    // the same list/set through a heap edge, it is traversed normally under §9.1.
    std::vector<PyObject *> deferred_priv_candidates;
    mw.edges = 0;
    int64_t t_ms0 = now_ns();
    for (PyObject *sr_obj : stack_roots) {
        if (visited.find(sr_obj) != visited.end()) {
            continue;
        }
        TypeClass tc = classify_type(Py_TYPE(sr_obj), kt);
        if (tc == TC_PRIV_WRITER) {
            deferred_priv_candidates.push_back(sr_obj);
            continue;
        }
        if (visited.insert(sr_obj).second) {
            queue.push_back(sr_obj);
        }
    }
    drain_mark_queue(mw);

    // Any remaining candidate still not in `visited` is reachable ONLY directly from a stack slot (not globals or any
    // heap edge). The container itself is known alive on the stack, but its contents cannot be traversed concurrently.
    std::vector<PyObject *> deferred_priv_roots;
    for (PyObject *pr : deferred_priv_candidates) {
        if (visited.insert(pr).second) {
            deferred_priv_roots.push_back(pr);
            if (PyType_IsSubtype(Py_TYPE(pr), &PyList_Type)) {
                stack_priv_lists_skipped++;
            }
            else {
                stack_priv_sets_skipped++;
            }
        }
    }
    mark_stack_rule91_ns = now_ns() - t_ms0;
    marked_with_stacks_rule91 = static_cast<int64_t>(visited.size());

    // 3b. Finish marking through stack-held private containers to match full stock mark-alive coverage.
    int64_t t_mp0 = now_ns();
    for (PyObject *pr : deferred_priv_roots) {
        traverseproc trav = Py_TYPE(pr)->tp_traverse;
        if (trav != nullptr) {
            trav(pr, mark_visit_cb, &mw);
        }
    }
    drain_mark_queue(mw);
    mark_stack_priv_ns = now_ns() - t_mp0;
    marked_total = static_cast<int64_t>(visited.size());
    mark_stack_edges = mw.edges;

    // 4. Classify all tracked objects and separate unmarked non-frozen residue.
    std::vector<PyObject *> residue;
    std::vector<PyObject *> residue_foreign;
    residue.reserve(tracked_objs.size() / 4 + 64);

    for (PyObject *op : tracked_objs) {
        PyTypeObject *tp = Py_TYPE(op);
        TypeClass tc = classify_type(tp, kt);
        all_by_class[tc]++;
        bool is_marked = (visited.find(op) != visited.end());
        if (is_marked) {
            marked_by_class[tc]++;
        }
        else {
            uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
            if ((bits & _PyGC_BITS_FROZEN) == 0) {
                residue.push_back(op);
                residue_by_class[tc]++;
                if (tc == TC_FOREIGN) {
                    residue_foreign.push_back(op);
                }
            }
        }
        if (tc == TC_FOREIGN) {
            const char *tname = (tp->tp_name != nullptr) ? tp->tp_name : "<unknown>";
            foreign_all_map[tname].count++;
        }
    }
    residue_total = static_cast<int64_t>(residue.size());

    // 5. Time tp_traverse on all unmarked residue (update_refs traversal cost) and on foreign residue only (Phase 3).
    int64_t t_ra0 = now_ns();
    for (PyObject *op : residue) {
        EdgeCountArg ec;
        traverseproc trav = Py_TYPE(op)->tp_traverse;
        if (trav != nullptr) {
            trav(op, count_edge_cb, &ec);
        }
        residue_edges_all += ec.edges;
    }
    residue_traverse_all_ns = now_ns() - t_ra0;

    int64_t t_rf0 = now_ns();
    for (PyObject *op : residue_foreign) {
        EdgeCountArg ec;
        PyTypeObject *tp = Py_TYPE(op);
        traverseproc trav = tp->tp_traverse;
        if (trav != nullptr) {
            trav(op, count_edge_cb, &ec);
        }
        residue_edges_foreign += ec.edges;
        const char *tname = (tp->tp_name != nullptr) ? tp->tp_name : "<unknown>";
        auto &fs = foreign_res_map[tname];
        fs.count++;
        fs.edges += ec.edges;
    }
    residue_traverse_foreign_ns = now_ns() - t_rf0;

    // 6. Optional read-only cycle deduction over residue.
    if (include_cycles) {
        cyc = analyze_residue_cycles_stw(interp, residue, deferred_stack_counts, sst.null_sp_frames > 0, kt);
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
    auto class_dict = [](const int64_t counts[TC_COUNT]) -> PyObject * {
        PyObject *d = PyDict_New();
        if (d == nullptr) {
            return nullptr;
        }
        for (int i = 0; i < TC_COUNT; i++) {
            if (dict_set_i64(d, kTypeClassNames[i], counts[i]) < 0) {
                Py_DECREF(d);
                return nullptr;
            }
        }
        return d;
    };

    auto top_foreign_list = [max_foreign](const std::unordered_map<std::string, ForeignSummary> &m) -> PyObject * {
        std::vector<std::pair<std::string, ForeignSummary>> items(m.begin(), m.end());
        std::sort(items.begin(), items.end(), [](const auto &a, const auto &b) {
            if (a.second.count != b.second.count) {
                return a.second.count > b.second.count;
            }
            return a.first < b.first;
        });
        size_t limit = std::min(items.size(), static_cast<size_t>(max_foreign));
        PyObject *lst = PyList_New(static_cast<Py_ssize_t>(limit));
        if (lst == nullptr) {
            return nullptr;
        }
        for (size_t i = 0; i < limit; i++) {
            PyObject *tup = Py_BuildValue(
                "(sLL)",
                items[i].first.c_str(),
                static_cast<long long>(items[i].second.count),
                static_cast<long long>(items[i].second.edges)
            );
            if (tup == nullptr) {
                Py_DECREF(lst);
                return nullptr;
            }
            PyList_SET_ITEM(lst, static_cast<Py_ssize_t>(i), tup);
        }
        return lst;
    };

    PyObject *out = PyDict_New();
    if (out == nullptr) {
        return nullptr;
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
        return nullptr;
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
    ok = ok && dict_set_steal(cycles, "unreachable_by_class", class_dict(cyc.unreachable_by_class)) == 0;

    ok = ok && dict_set_steal(out, "timings", timings) == 0;
    ok = ok && dict_set_steal(out, "heap", heap) == 0;
    ok = ok && dict_set_steal(out, "refstate", refstate) == 0;
    ok = ok && dict_set_steal(out, "marking", marking) == 0;
    ok = ok && dict_set_steal(out, "stacks", stacks) == 0;
    ok = ok && dict_set_steal(out, "cycles", cycles) == 0;
    ok = ok && dict_set_steal(out, "all_by_class", class_dict(all_by_class)) == 0;
    ok = ok && dict_set_steal(out, "marked_by_class", class_dict(marked_by_class)) == 0;
    ok = ok && dict_set_steal(out, "residue_by_class", class_dict(residue_by_class)) == 0;
    ok = ok && dict_set_steal(out, "top_foreign_all", top_foreign_list(foreign_all_map)) == 0;
    ok = ok && dict_set_steal(out, "top_foreign_residue", top_foreign_list(foreign_res_map)) == 0;

    if (!ok) {
        Py_DECREF(out);
        return nullptr;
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


enum PinMode : int {
    PIN_STW = 0,
    PIN_TRY_INCREF_ONLY = 1,
    PIN_LOCK_PLAIN_INCREF = 2,
    PIN_LOCK_NEWREF_WITH_LOCK = 3,
};


struct PinBenchStats {
    int64_t visited = 0;
    int64_t edges_seen = 0;
    int64_t skipped_untracked = 0;
    int64_t skipped_seen = 0;
    int64_t pins = 0;
    int64_t pin_failed_shared_zero = 0;
    int64_t pin_failed_other = 0;
    int64_t locks_taken = 0;
    int64_t qsbr_reports = 0;
    int64_t unsupported_nodes = 0;
    int64_t elapsed_ns = 0;
};


static void
traverse_safe_children_pin(
    PyObject *parent,
    const KnownTypes &kt,
    PinMode mode,
    std::unordered_set<PyObject *> &visited,
    std::vector<PyObject *> &worklist,
    PinBenchStats &st
)
{
    auto handle_child_locked = [&](PyObject *child) {
        if (child == nullptr) {
            return;
        }
        st.edges_seen++;
        uint8_t bits = _Py_atomic_load_uint8_relaxed(&child->ob_gc_bits);
        if ((bits & _PyGC_BITS_TRACKED) == 0 || (bits & _PyGC_BITS_FROZEN) != 0) {
            st.skipped_untracked++;
            return;
        }
        if (visited.find(child) != visited.end()) {
            st.skipped_seen++;
            return;
        }
        if (mode == PIN_LOCK_PLAIN_INCREF) {
            Py_INCREF(child);
        }
        else {
            _Py_NewRefWithLock(child);
        }
        st.pins++;
        visited.insert(child);
        worklist.push_back(child);
    };

    auto handle_child_try_incref = [&](PyObject **slot) {
        PyObject *child = _PyObject_CAST(_Py_atomic_load_ptr_acquire(slot));
        if (child == nullptr) {
            return;
        }
        st.edges_seen++;
        uint8_t bits = _Py_atomic_load_uint8_relaxed(&child->ob_gc_bits);
        if ((bits & _PyGC_BITS_TRACKED) == 0 || (bits & _PyGC_BITS_FROZEN) != 0) {
            st.skipped_untracked++;
            return;
        }
        if (visited.find(child) != visited.end()) {
            st.skipped_seen++;
            return;
        }
        if (!_Py_TryIncrefCompare(slot, child)) {
            Py_ssize_t sh = _Py_atomic_load_ssize_relaxed(&child->ob_ref_shared);
            if (sh == 0) {
                st.pin_failed_shared_zero++;
            }
            else {
                st.pin_failed_other++;
            }
            return;
        }
        st.pins++;
        visited.insert(child);
        worklist.push_back(child);
    };

    auto visit_slot = [&](PyObject **slot) {
        if (mode == PIN_TRY_INCREF_ONLY) {
            handle_child_try_incref(slot);
        }
        else {
            handle_child_locked(*slot);
        }
    };

    PyTypeObject *tp = Py_TYPE(parent);

    // 1. Immutable tuple: lock-free even in lock modes!
    if (tp == &PyTuple_Type) {
        Py_ssize_t n = PyTuple_GET_SIZE(parent);
        PyObject **items = _PyTuple_ITEMS(parent);
        for (Py_ssize_t i = 0; i < n; i++) {
            visit_slot(&items[i]);
        }
        return;
    }

    // 2. Immutable frozendict: lock-free, always combined table!
    if (tp == &PyFrozenDict_Type) {
        auto *mp = reinterpret_cast<PyDictObject *>(parent);
        PyDictKeysObject *dk = mp->ma_keys;
        Py_ssize_t n = dk->dk_nentries;
        if (DK_IS_UNICODE(dk)) {
            PyDictUnicodeEntry *ep = DK_UNICODE_ENTRIES(dk);
            for (Py_ssize_t i = 0; i < n; i++) {
                visit_slot(&ep[i].me_value);
            }
        }
        else {
            PyDictKeyEntry *ep = DK_ENTRIES(dk);
            for (Py_ssize_t i = 0; i < n; i++) {
                visit_slot(&ep[i].me_key);
                visit_slot(&ep[i].me_value);
            }
        }
        return;
    }

    // 3. Mutable dict.
    if (tp == &PyDict_Type) {
        auto walk_dict = [&]() {
            auto *mp = reinterpret_cast<PyDictObject *>(parent);
            PyDictKeysObject *dk = mp->ma_keys;
            PyDictValues *vals = mp->ma_values;
            Py_ssize_t n = dk->dk_nentries;
            if (vals != nullptr) {
                for (Py_ssize_t i = 0; i < n; i++) {
                    visit_slot(&vals->values[i]);
                }
            }
            else if (DK_IS_UNICODE(dk)) {
                PyDictUnicodeEntry *ep = DK_UNICODE_ENTRIES(dk);
                for (Py_ssize_t i = 0; i < n; i++) {
                    visit_slot(&ep[i].me_value);
                }
            }
            else {
                PyDictKeyEntry *ep = DK_ENTRIES(dk);
                for (Py_ssize_t i = 0; i < n; i++) {
                    visit_slot(&ep[i].me_key);
                    visit_slot(&ep[i].me_value);
                }
            }
        };
        if (mode == PIN_TRY_INCREF_ONLY) {
            walk_dict();
        }
        else {
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            walk_dict();
            Py_END_CRITICAL_SECTION();
        }
        return;
    }

    // 4. Mutable list.
    if (tp == &PyList_Type) {
        auto walk_list = [&]() {
            Py_ssize_t n = Py_SIZE(parent);
            PyObject **items = _PyList_ITEMS(parent);
            if (items != nullptr) {
                for (Py_ssize_t i = 0; i < n; i++) {
                    visit_slot(&items[i]);
                }
            }
        };
        if (mode == PIN_TRY_INCREF_ONLY) {
            walk_list();
        }
        else {
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            walk_list();
            Py_END_CRITICAL_SECTION();
        }
        return;
    }

    // 5. Mutable set / immutable frozenset.
    if (tp == &PySet_Type || tp == &PyFrozenSet_Type) {
        auto walk_set = [&]() {
            auto *so = reinterpret_cast<PySetObject *>(parent);
            Py_ssize_t mask = so->mask;
            setentry *tbl = so->table;
            for (Py_ssize_t i = 0; i <= mask; i++) {
                PyObject *key = tbl[i].key;
                if (key != nullptr && key != _PySet_Dummy) {
                    visit_slot(&tbl[i].key);
                }
            }
        };
        if (mode == PIN_TRY_INCREF_ONLY || tp == &PyFrozenSet_Type) {
            walk_set();
        }
        else {
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            walk_set();
            Py_END_CRITICAL_SECTION();
        }
        return;
    }

    // 6. Python user class instances (subtype_traverse): inline values / managed dict + __slots__.
    if (kt.subtype_trav != nullptr && tp->tp_traverse == kt.subtype_trav) {
        auto walk_instance = [&]() {
            if (tp->tp_flags & Py_TPFLAGS_MANAGED_DICT) {
                PyDictObject *d = _PyObject_GetManagedDict(parent);
                if (d != nullptr) {
                    PyObject *dobj = reinterpret_cast<PyObject *>(d);
                    if (mode == PIN_TRY_INCREF_ONLY) {
                        handle_child_try_incref(reinterpret_cast<PyObject **>(_PyObject_ManagedDictPointer(parent)));
                    }
                    else {
                        handle_child_locked(dobj);
                    }
                }
                else if (tp->tp_flags & Py_TPFLAGS_INLINE_VALUES) {
                    PyDictValues *vals = _PyObject_InlineValues(parent);
                    if (vals->valid) {
                        uint8_t cap = vals->capacity;
                        for (uint8_t i = 0; i < cap; i++) {
                            visit_slot(&vals->values[i]);
                        }
                    }
                }
            }
            // Walk __slots__ along MRO (Py_T_OBJECT_EX / Py_T_OBJECT).
            PyObject *mro = tp->tp_mro;
            if (mro != nullptr && PyTuple_Check(mro)) {
                Py_ssize_t mn = PyTuple_GET_SIZE(mro);
                for (Py_ssize_t k = 0; k < mn; k++) {
                    auto *base = reinterpret_cast<PyTypeObject *>(PyTuple_GET_ITEM(mro, k));
                    PyMemberDef *mp = base->tp_members;
                    if (mp == nullptr) {
                        continue;
                    }
                    for (; mp->name != nullptr; mp++) {
                        if (
                            (mp->type == Py_T_OBJECT_EX || mp->type == _Py_T_OBJECT) &&
                            (mp->flags & _Py_AFTER_ITEMS) == 0
                        ) {
                            PyObject **slot = reinterpret_cast<PyObject **>(
                                reinterpret_cast<char *>(parent) + mp->offset
                            );
                            visit_slot(slot);
                        }
                    }
                }
            }
        };
        if (mode == PIN_TRY_INCREF_ONLY) {
            walk_instance();
        }
        else {
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            walk_instance();
            Py_END_CRITICAL_SECTION();
        }
        return;
    }

    st.unsupported_nodes++;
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
        return nullptr;
    }
    PyObject *root = args[0];
    const char *mode_s = PyUnicode_AsUTF8(args[1]);
    if (mode_s == nullptr) {
        return nullptr;
    }
    PinMode mode = PIN_STW;
    if (std::strcmp(mode_s, "stw") == 0) {
        mode = PIN_STW;
    }
    else if (std::strcmp(mode_s, "try_incref_only") == 0) {
        mode = PIN_TRY_INCREF_ONLY;
    }
    else if (std::strcmp(mode_s, "lock_plain_incref") == 0) {
        mode = PIN_LOCK_PLAIN_INCREF;
    }
    else if (std::strcmp(mode_s, "lock_newref_with_lock") == 0) {
        mode = PIN_LOCK_NEWREF_WITH_LOCK;
    }
    else {
        PyErr_Format(PyExc_ValueError, "unknown pin benchmark mode: %s", mode_s);
        return nullptr;
    }

    PyObject *sample_user_type = (nargs >= 3 && args[2] != Py_None) ? args[2] : nullptr;
    long batch_qsbr = 64;
    if (nargs >= 4) {
        batch_qsbr = PyLong_AsLong(args[3]);
        if (batch_qsbr == -1 && PyErr_Occurred()) {
            return nullptr;
        }
        if (batch_qsbr < 1) {
            batch_qsbr = 1;
        }
    }

    KnownTypes kt = init_known_types(sample_user_type, nullptr);
    PinBenchStats st;

    std::unordered_set<PyObject *> visited;
    visited.reserve(65536);
    std::vector<PyObject *> worklist;
    worklist.reserve(65536);

    if (mode == PIN_STW) {
        PyInterpreterState *interp = PyInterpreterState_Get();
        MarkWork mw{&visited, &worklist, 0};
        int64_t t0 = now_ns();
        _PyEval_StopTheWorld(interp);
        mark_visit_cb(root, &mw);
        drain_mark_queue(mw);
        _PyEval_StartTheWorld(interp);
        st.elapsed_ns = now_ns() - t0;
        st.visited = static_cast<int64_t>(visited.size());
        st.edges_seen = mw.edges;
    }
    else {
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(PyThreadState_Get());
        int64_t t0 = now_ns();
        Py_INCREF(root);
        st.pins++;
        visited.insert(root);
        worklist.push_back(root);

        size_t head = 0;
        long since_qsbr = 0;
        while (head < worklist.size()) {
            PyObject *cur = worklist[head++];
            st.visited++;
            traverse_safe_children_pin(cur, kt, mode, visited, worklist, st);
            Py_DECREF(cur);
            since_qsbr++;
            if (since_qsbr >= batch_qsbr) {
                since_qsbr = 0;
                if (ts->qsbr != nullptr) {
                    _Py_qsbr_quiescent_state(ts->qsbr);
                    st.qsbr_reports++;
                }
            }
        }
        if (ts->qsbr != nullptr) {
            _Py_qsbr_quiescent_state(ts->qsbr);
            st.qsbr_reports++;
        }
        st.elapsed_ns = now_ns() - t0;
    }

    PyObject *out = PyDict_New();
    if (out == nullptr) {
        return nullptr;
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
        return nullptr;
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
        return nullptr;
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
    if (out == nullptr) {
        return nullptr;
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
        return nullptr;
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
        return nullptr;
    }
    long rounds = PyLong_AsLong(args[1]);
    if (rounds == -1 && PyErr_Occurred()) {
        return nullptr;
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
    if (out == nullptr) {
        return nullptr;
    }
    if (
        dict_set_i64(out, "elapsed_ns", elapsed_ns) < 0 ||
        dict_set_i64(out, "ops", static_cast<int64_t>(n) * rounds) < 0 ||
        dict_set_i64(out, "unique_hits", unique_hits) < 0
    ) {
        Py_DECREF(out);
        return nullptr;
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


struct QsbrSnapshot {
    uint64_t wr_seq = 0;
    uint64_t rd_seq = 0;
    uint64_t max_lag = 0;
    int64_t thread_count = 0;
    int64_t attached = 0;
    int64_t offline = 0;
    int64_t deferred_count = 0;
    uint64_t deferred_memory = 0;
    uint64_t deferred_page_memory = 0;
    int64_t delayed_pages = -1;
    int64_t thread_free_chunks = -1;
    int64_t interp_free_chunks = 0;
};


static QsbrSnapshot
sample_qsbr_state(PyInterpreterState *interp, bool world_stopped)
{
    QsbrSnapshot qs;
    qs.wr_seq = _Py_atomic_load_uint64_acquire(&interp->qsbr.wr_seq);
    qs.rd_seq = _Py_atomic_load_uint64_acquire(&interp->qsbr.rd_seq);
    if (world_stopped) {
        qs.delayed_pages = 0;
        qs.thread_free_chunks = 0;
    }

    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
        qs.thread_count++;
        if (ts->qsbr != nullptr) {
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
            qs.deferred_memory += static_cast<uint64_t>(__atomic_load_n(&ts->qsbr->deferred_memory, __ATOMIC_RELAXED));
            qs.deferred_page_memory += static_cast<uint64_t>(
                __atomic_load_n(&ts->qsbr->deferred_page_memory, __ATOMIC_RELAXED)
            );
        }
        if (world_stopped) {
            if (ts->mimalloc.initialized) {
                struct llist_node *node = nullptr;
                llist_for_each(node, &ts->mimalloc.page_list) {
                    qs.delayed_pages++;
                }
            }
            struct llist_node *fnode = nullptr;
            llist_for_each(fnode, &ts->mem_free_queue) {
                qs.thread_free_chunks++;
            }
        }
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    PyMutex_Lock(&interp->mem_free_queue.mutex);
    {
        struct llist_node *node = nullptr;
        llist_for_each(node, &interp->mem_free_queue.head) {
            qs.interp_free_chunks++;
        }
    }
    PyMutex_Unlock(&interp->mem_free_queue.mutex);

    return qs;
}


static PyObject *
qsbr_snapshot_to_dict(const QsbrSnapshot &qs)
{
    PyObject *out = PyDict_New();
    if (out == nullptr) {
        return nullptr;
    }
    bool ok = true;
    ok = ok && dict_set_u64(out, "wr_seq", qs.wr_seq) == 0;
    ok = ok && dict_set_u64(out, "rd_seq", qs.rd_seq) == 0;
    ok = ok && dict_set_u64(out, "max_lag", qs.max_lag) == 0;
    ok = ok && dict_set_i64(out, "thread_count", qs.thread_count) == 0;
    ok = ok && dict_set_i64(out, "attached_threads", qs.attached) == 0;
    ok = ok && dict_set_i64(out, "offline_threads", qs.offline) == 0;
    ok = ok && dict_set_i64(out, "deferred_count", qs.deferred_count) == 0;
    ok = ok && dict_set_u64(out, "deferred_memory", qs.deferred_memory) == 0;
    ok = ok && dict_set_u64(out, "deferred_page_memory", qs.deferred_page_memory) == 0;
    ok = ok && dict_set_i64(out, "delayed_pages", qs.delayed_pages) == 0;
    ok = ok && dict_set_i64(out, "thread_free_chunks", qs.thread_free_chunks) == 0;
    ok = ok && dict_set_i64(out, "interp_free_chunks", qs.interp_free_chunks) == 0;
    if (!ok) {
        Py_DECREF(out);
        return nullptr;
    }
    return out;
}


static PyObject *
py_gc_qsbr_stats(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 1) {
        PyErr_SetString(PyExc_TypeError, "gc_qsbr_stats() takes at most 1 argument (stw)");
        return nullptr;
    }
    bool use_stw = false;
    if (nargs == 1) {
        int b = PyObject_IsTrue(args[0]);
        if (b < 0) {
            return nullptr;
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
    return qsbr_snapshot_to_dict(qs);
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
        return nullptr;
    }
    if (hold_ms < 0.0) {
        hold_ms = 0.0;
    }
    if (hold_ms > 500.0) {
        hold_ms = 500.0;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    auto *ts = reinterpret_cast<_PyThreadStateImpl *>(PyThreadState_Get());
    int64_t t0 = now_ns();
    uint64_t start_seq = 0;
    if (ts->qsbr != nullptr) {
        _Py_qsbr_quiescent_state(ts->qsbr);
        start_seq = _Py_atomic_load_uint64_relaxed(&ts->qsbr->seq);
    }
    if (hold_ms > 0.0) {
        std::this_thread::sleep_for(std::chrono::microseconds(static_cast<int64_t>(hold_ms * 1000.0)));
    }
    int64_t hold_ns = now_ns() - t0;

    // Sample exact peak QSBR backlog across all threads BEFORE releasing our held sequence!
    // Because this thread is the STW initiator, stopping the other threads cannot deadlock with our own sleep.
    _PyEval_StopTheWorld(interp);
    QsbrSnapshot peak = sample_qsbr_state(interp, true);
    _PyEval_StartTheWorld(interp);

    if (ts->qsbr != nullptr) {
        _Py_qsbr_quiescent_state(ts->qsbr);
    }

    PyObject *out = qsbr_snapshot_to_dict(peak);
    if (out == nullptr) {
        return nullptr;
    }
    if (
        dict_set_i64(out, "hold_ns", hold_ns) < 0 ||
        dict_set_u64(out, "start_seq", start_seq) < 0
    ) {
        Py_DECREF(out);
        return nullptr;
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
    static const char *const kSymbols[] = {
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
    if (out == nullptr) {
        return nullptr;
    }
    for (const char *sym : kSymbols) {
        void *addr = dlsym(RTLD_DEFAULT, sym);
        if (dict_set_u64(out, sym, reinterpret_cast<uintptr_t>(addr)) < 0) {
            Py_DECREF(out);
            return nullptr;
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


static_assert(sizeof(PyObject) >= 32, "MarkBitmap 32-byte address stride requires sizeof(PyObject) >= 32");


class MarkBitmap {
public:
    // Each bit represents a 32-byte address slot (`addr >> 5`). Since `sizeof(PyObject) >= 32` on 64-bit free-threaded
    // CPython, any two distinct live `PyObject` instances satisfy `|p - q| >= 32`, guaranteeing `(p >> 5) != (q >> 5)`.
    // Each 16 KB chunk holds 2048 uint64_t words (131,072 bits), covering a 4 MB virtual address region.
    static constexpr unsigned kAddrShift = 5;
    static constexpr unsigned kChunkBitsLog2 = 17;
    static constexpr unsigned kChunkKeyShift = kAddrShift + kChunkBitsLog2;  // 22 (4 MB per chunk)
    static constexpr size_t kChunkWords = size_t{1} << (kChunkBitsLog2 - 6);  // 2048 words = 16 KB
    static constexpr uint64_t kChunkBitMask = (uint64_t{1} << kChunkBitsLog2) - 1;
    static constexpr uint64_t kEmptyKey = ~uint64_t{0};

    MarkBitmap() = default;
    MarkBitmap(const MarkBitmap &) = delete;
    MarkBitmap &operator=(const MarkBitmap &) = delete;

    ~MarkBitmap()
    {
        for (uint64_t *chunk : chunks_) {
            std::free(chunk);
        }
    }

    void
    clear() noexcept
    {
        for (uint64_t *chunk : chunks_) {
            std::memset(chunk, 0, kChunkWords * sizeof(uint64_t));
        }
        bits_set_ = 0;
    }

    inline bool
    test(const void *p) const noexcept
    {
        uintptr_t addr = reinterpret_cast<uintptr_t>(p);
        uint64_t key = static_cast<uint64_t>(addr >> kChunkKeyShift);
        const uint64_t *words = find_chunk_cached(key);
        if (words == nullptr) {
            return false;
        }
        uint64_t bit_idx = static_cast<uint64_t>(addr >> kAddrShift) & kChunkBitMask;
        return (words[bit_idx >> 6] & (uint64_t{1} << (bit_idx & 63))) != 0;
    }

    inline bool
    test_cached(const void *p, uint64_t &cache_key, const uint64_t *&cache_words) const noexcept
    {
        uintptr_t addr = reinterpret_cast<uintptr_t>(p);
        uint64_t key = static_cast<uint64_t>(addr >> kChunkKeyShift);
        const uint64_t *words = (key == cache_key) ? cache_words : find_chunk(key);
        if (key != cache_key) {
            cache_key = key;
            cache_words = words;
        }
        if (words == nullptr) {
            return false;
        }
        uint64_t bit_idx = static_cast<uint64_t>(addr >> kAddrShift) & kChunkBitMask;
        return (words[bit_idx >> 6] & (uint64_t{1} << (bit_idx & 63))) != 0;
    }

    inline bool
    test_and_set(const void *p)
    {
        uintptr_t addr = reinterpret_cast<uintptr_t>(p);
        uint64_t key = static_cast<uint64_t>(addr >> kChunkKeyShift);
        uint64_t *words = get_or_alloc_chunk(key);
        uint64_t bit_idx = static_cast<uint64_t>(addr >> kAddrShift) & kChunkBitMask;
        uint64_t &w = words[bit_idx >> 6];
        uint64_t mask = uint64_t{1} << (bit_idx & 63);
        if ((w & mask) != 0) {
            return false;
        }
        w |= mask;
        bits_set_++;
        return true;
    }

    size_t
    chunk_count() const noexcept
    {
        return chunks_.size();
    }

    size_t
    bytes_used() const noexcept
    {
        return chunks_.size() * kChunkWords * sizeof(uint64_t) + entries_.size() * sizeof(DirEntry);
    }

    int64_t
    bits_set() const noexcept
    {
        return bits_set_;
    }

private:
    struct DirEntry {
        uint64_t key = kEmptyKey;
        uint64_t *words = nullptr;
    };

    static inline size_t
    hash_key(uint64_t key, size_t mask) noexcept
    {
        uint64_t h = key * 0x9e3779b97f4a7c15ULL;
        h ^= (h >> 32);
        return static_cast<size_t>(h) & mask;
    }

    const uint64_t *
    find_chunk(uint64_t key) const noexcept
    {
        if (entries_.empty()) {
            return nullptr;
        }
        const size_t mask = entries_.size() - 1;
        size_t idx = hash_key(key, mask);
        for (;;) {
            const DirEntry &e = entries_[idx];
            if (e.key == key) {
                return e.words;
            }
            if (e.key == kEmptyKey) {
                return nullptr;
            }
            idx = (idx + 1) & mask;
        }
    }

    const uint64_t *
    find_chunk_cached(uint64_t key) const noexcept
    {
        if (key == last_key_) {
            return last_words_;
        }
        const uint64_t *w = find_chunk(key);
        last_key_ = key;
        last_words_ = const_cast<uint64_t *>(w);
        return w;
    }

    void
    grow_directory(size_t new_cap)
    {
        std::vector<DirEntry> next(new_cap);
        const size_t mask = new_cap - 1;
        for (const DirEntry &e : entries_) {
            if (e.key == kEmptyKey) {
                continue;
            }
            size_t idx = hash_key(e.key, mask);
            while (next[idx].key != kEmptyKey) {
                idx = (idx + 1) & mask;
            }
            next[idx] = e;
        }
        entries_.swap(next);
    }

    uint64_t *
    get_or_alloc_chunk(uint64_t key)
    {
        if (key == last_key_ && last_words_ != nullptr) {
            return last_words_;
        }
        if (entries_.empty()) {
            grow_directory(256);
        }
        else if ((chunks_.size() + 1) * 2 >= entries_.size()) {
            grow_directory(entries_.size() * 2);
        }
        const size_t mask = entries_.size() - 1;
        size_t idx = hash_key(key, mask);
        for (;;) {
            DirEntry &e = entries_[idx];
            if (e.key == key) {
                last_key_ = key;
                last_words_ = e.words;
                return e.words;
            }
            if (e.key == kEmptyKey) {
                auto *words = static_cast<uint64_t *>(std::calloc(kChunkWords, sizeof(uint64_t)));
                if (words == nullptr) {
                    throw std::bad_alloc();
                }
                e.key = key;
                e.words = words;
                chunks_.push_back(words);
                last_key_ = key;
                last_words_ = words;
                return words;
            }
            idx = (idx + 1) & mask;
        }
    }

    std::vector<DirEntry> entries_;
    std::vector<uint64_t *> chunks_;
    mutable uint64_t last_key_ = kEmptyKey;
    mutable uint64_t *last_words_ = nullptr;
    int64_t bits_set_ = 0;
};


inline PyObject **
computed_dict_ptr(PyObject *obj, PyTypeObject *tp) noexcept
{
    Py_ssize_t dictoff = tp->tp_dictoffset;
    if (dictoff == 0) {
        return nullptr;
    }
    if (dictoff > 0) {
        return reinterpret_cast<PyObject **>(reinterpret_cast<char *>(obj) + dictoff);
    }
    Py_ssize_t sz = Py_SIZE(obj);
    if (sz < 0) {
        sz = -sz;
    }
    Py_ssize_t size = (tp->tp_basicsize + sz * tp->tp_itemsize + 7) & ~Py_ssize_t{7};
    return reinterpret_cast<PyObject **>(reinterpret_cast<char *>(obj) + size + dictoff);
}


inline char *
member_slot_ptr(PyObject *obj, const PyMemberDef *mp) noexcept
{
    char *addr = reinterpret_cast<char *>(obj) + mp->offset;
    if ((mp->flags & _Py_AFTER_ITEMS) != 0) {
        Py_ssize_t extra = Py_TYPE(obj)->tp_itemsize * Py_SIZE(obj);
        extra = (extra + 7) & ~Py_ssize_t{7};
        addr += extra;
    }
    return addr;
}


struct ConcurrentMarkStats {
    int64_t stw1_enter_ns = 0;
    int64_t stw1_roots_ns = 0;
    int64_t stw1_exit_ns = 0;
    int64_t mark_ns = 0;
    int64_t stw2_enter_ns = 0;
    int64_t stw2_sweep_ns = 0;
    int64_t stw2_exit_ns = 0;

    int64_t global_roots_pinned = 0;
    int64_t stack_roots_pinned = 0;
    int64_t stack_priv_roots_skipped = 0;
    int64_t visited = 0;
    int64_t max_frontier = 0;
    int64_t edges_seen = 0;
    int64_t skipped_untracked = 0;
    int64_t skipped_marked = 0;
    int64_t pins = 0;
    int64_t locks_taken = 0;
    int64_t type_locks_taken = 0;
    int64_t lockfree_nodes = 0;
    int64_t skipped_set = 0;
    int64_t skipped_foreign = 0;
    int64_t skipped_frame_gen = 0;
    int64_t qsbr_reports = 0;
    int64_t stw_yields = 0;

    // Optional STW #2 read-only sweep verification metrics.
    int64_t sweep_pages = 0;
    int64_t sweep_tracked = 0;
    int64_t sweep_marked = 0;
    int64_t sweep_frozen = 0;
    int64_t sweep_residue = 0;
    int64_t sweep_abandoned_segments = 0;
    int64_t sweep_residue_by_class[TC_COUNT] = {};
};


struct ConcurrentMarker {
    PyInterpreterState *interp;
    KnownTypes kt;
    MarkBitmap bitmap;
    std::vector<PyObject *> worklist;
    ConcurrentMarkStats st;

    ConcurrentMarker(PyInterpreterState *interp_, const KnownTypes &kt_) : interp(interp_), kt(kt_)
    {
        worklist.reserve(65536);
    }

    // Must be called only when `child` is guaranteed alive by STW or a held lock / immutable parent pin.
    inline void
    visit_child(PyObject *child)
    {
        if (child == nullptr) {
            return;
        }
        st.edges_seen++;
        uint8_t bits = _Py_atomic_load_uint8_relaxed(&child->ob_gc_bits);
        if ((bits & _PyGC_BITS_TRACKED) == 0) {
            st.skipped_untracked++;
            return;
        }
        if (!bitmap.test_and_set(child)) {
            st.skipped_marked++;
            return;
        }
        Py_INCREF(child);
        st.pins++;
        worklist.push_back(child);
    }

    inline bool
    enqueue_root_stw(PyObject *obj)
    {
        if (obj == nullptr) {
            return false;
        }
        uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
        if ((bits & _PyGC_BITS_TRACKED) == 0) {
            return false;
        }
        if (!bitmap.test_and_set(obj)) {
            return false;
        }
        Py_INCREF(obj);
        st.pins++;
        worklist.push_back(obj);
        return true;
    }

    void
    snapshot_roots_stw()
    {
        int64_t t0 = now_ns();
        _PyEval_StopTheWorld(interp);
        int64_t t1 = now_ns();
        st.stw1_enter_ns = t1 - t0;

        auto pin_global = [&](PyObject *obj) {
            if (enqueue_root_stw(obj)) {
                st.global_roots_pinned++;
            }
        };

        pin_global(interp->sysdict);
        pin_global(interp->builtins);
        pin_global(interp->dict);

        for (size_t i = 0; i < interp->types.builtins.num_initialized; i++) {
            managed_static_type_state &mts = interp->types.builtins.initialized[i];
            pin_global(mts.tp_dict);
            pin_global(mts.tp_subclasses);
        }
        for (size_t i = 0; i < interp->types.for_extensions.num_initialized; i++) {
            managed_static_type_state &mts = interp->types.for_extensions.initialized[i];
            pin_global(mts.tp_dict);
            pin_global(mts.tp_subclasses);
        }

        // Pin live thread stack roots, skipping direct stack-only list/set containers per §9.1.
        auto pin_stackref = [&](_PyStackRef sr) {
            PyObject *obj = stackref_to_obj_or_null(sr);
            if (obj == nullptr) {
                return;
            }
            uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
            if ((bits & _PyGC_BITS_TRACKED) == 0) {
                return;
            }
            if (classify_type(Py_TYPE(obj), kt) == TC_PRIV_WRITER) {
                // Leave unmarked during STW #1: if reachable via any heap edge it will be discovered and safely
                // traversed during concurrent mark; if strictly stack-only it stays untouched until STW #2.
                st.stack_priv_roots_skipped++;
                return;
            }
            if (enqueue_root_stw(obj)) {
                st.stack_roots_pinned++;
            }
        };

        PyMutex_Lock(&interp->runtime->interpreters.mutex);
        for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
            auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
            for (_PyInterpreterFrame *f = t->current_frame; f != nullptr; f = f->previous) {
                if (f->owner > FRAME_OWNED_BY_FRAME_OBJECT || f->stackpointer == nullptr) {
                    continue;
                }
                pin_stackref(f->f_funcobj);
                pin_stackref(f->f_executable);
                for (_PyStackRef *p = f->localsplus; p < f->stackpointer; p++) {
                    pin_stackref(*p);
                }
            }
            for (_PyCStackRef *cr = ts->c_stack_refs; cr != nullptr; cr = cr->next) {
                pin_stackref(cr->ref);
            }
        }
        PyMutex_Unlock(&interp->runtime->interpreters.mutex);

        int64_t t2 = now_ns();
        st.stw1_roots_ns = t2 - t1;
        _PyEval_StartTheWorld(interp);
        st.stw1_exit_ns = now_ns() - t2;
    }

    inline void
    walk_tuple_items(PyObject *parent)
    {
        Py_ssize_t n = PyTuple_GET_SIZE(parent);
        PyObject **items = _PyTuple_ITEMS(parent);
        for (Py_ssize_t i = 0; i < n; i++) {
            if (i + 4 < n && items[i + 4] != nullptr) {
                __builtin_prefetch(items[i + 4], 0, 1);
            }
            visit_child(items[i]);
        }
    }

    inline void
    walk_dict_contents(PyObject *parent)
    {
        auto *mp = reinterpret_cast<PyDictObject *>(parent);
        PyDictKeysObject *dk = mp->ma_keys;
        PyDictValues *vals = mp->ma_values;
        Py_ssize_t n = dk->dk_nentries;
        if (vals != nullptr) {
            for (Py_ssize_t i = 0; i < n; i++) {
                if (i + 4 < n && vals->values[i + 4] != nullptr) {
                    __builtin_prefetch(vals->values[i + 4], 0, 1);
                }
                visit_child(vals->values[i]);
            }
        }
        else if (DK_IS_UNICODE(dk)) {
            PyDictUnicodeEntry *ep = DK_UNICODE_ENTRIES(dk);
            for (Py_ssize_t i = 0; i < n; i++) {
                if (i + 4 < n && ep[i + 4].me_value != nullptr) {
                    __builtin_prefetch(ep[i + 4].me_value, 0, 1);
                }
                visit_child(ep[i].me_value);
            }
        }
        else {
            PyDictKeyEntry *ep = DK_ENTRIES(dk);
            for (Py_ssize_t i = 0; i < n; i++) {
                visit_child(ep[i].me_key);
                visit_child(ep[i].me_value);
            }
        }
    }

    inline void
    walk_list_contents(PyObject *parent)
    {
        Py_ssize_t n = Py_SIZE(parent);
        PyObject **items = _PyList_ITEMS(parent);
        if (items == nullptr) {
            return;
        }
        for (Py_ssize_t i = 0; i < n; i++) {
            if (i + 4 < n && items[i + 4] != nullptr) {
                __builtin_prefetch(items[i + 4], 0, 1);
            }
            visit_child(items[i]);
        }
    }

    inline void
    walk_set_contents(PyObject *parent)
    {
        auto *so = reinterpret_cast<PySetObject *>(parent);
        Py_ssize_t mask = so->mask;
        setentry *tbl = so->table;
        for (Py_ssize_t i = 0; i <= mask; i++) {
            PyObject *key = tbl[i].key;
            if (key != nullptr && key != _PySet_Dummy) {
                visit_child(key);
            }
        }
    }

    inline void
    walk_object_dict_locked(PyObject *parent, PyTypeObject *tp)
    {
        if ((tp->tp_flags & Py_TPFLAGS_MANAGED_DICT) != 0) {
            PyDictObject *d = _PyObject_GetManagedDict(parent);
            if (d != nullptr) {
                visit_child(reinterpret_cast<PyObject *>(d));
            }
            else if ((tp->tp_flags & Py_TPFLAGS_INLINE_VALUES) != 0) {
                PyDictValues *vals = _PyObject_InlineValues(parent);
                if (vals->valid) {
                    uint8_t cap = vals->capacity;
                    for (uint8_t i = 0; i < cap; i++) {
                        if (i + 4 < cap && vals->values[i + 4] != nullptr) {
                            __builtin_prefetch(vals->values[i + 4], 0, 1);
                        }
                        visit_child(vals->values[i]);
                    }
                }
            }
        }
        else if (tp->tp_dictoffset != 0) {
            PyObject **dp = computed_dict_ptr(parent, tp);
            if (dp != nullptr) {
                PyObject *d = _PyObject_CAST(_Py_atomic_load_ptr_acquire(dp));
                visit_child(d);
            }
        }
    }

    void
    walk_subtype_unlocked(PyObject *parent, PyTypeObject *tp)
    {
        // Exact mirror of CPython 3.15.3t `subtype_traverse`, running while `Py_BEGIN_CRITICAL_SECTION(parent)` is held.
        PyTypeObject *base = tp;
        while (base != nullptr && base->tp_traverse == kt.subtype_trav) {
            Py_ssize_t nslots = Py_SIZE(base);
            if (nslots > 0) {
                auto *mp = static_cast<PyMemberDef *>(PyObject_GetItemData(reinterpret_cast<PyObject *>(base)));
                for (Py_ssize_t i = 0; i < nslots; i++) {
                    if (mp[i].type == Py_T_OBJECT_EX || mp[i].type == _Py_T_OBJECT) {
                        PyObject **slot = reinterpret_cast<PyObject **>(member_slot_ptr(parent, &mp[i]));
                        visit_child(*slot);
                    }
                }
            }
            base = base->tp_base;
        }

        // Visit `__dict__` / inline values whether introduced by Python subclass or inherited from a C base (e.g. ast.AST).
        walk_object_dict_locked(parent, tp);

        if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
            visit_child(reinterpret_cast<PyObject *>(tp));
        }

        if (base == nullptr || base->tp_traverse == nullptr) {
            return;
        }
        if ((base->tp_flags & Py_TPFLAGS_DICT_SUBCLASS) != 0 || base == &PyFrozenDict_Type) {
            walk_dict_contents(parent);
        }
        else if (base == &PyList_Type) {
            walk_list_contents(parent);
        }
        else if (base == &PySet_Type || base == &PyFrozenSet_Type) {
            walk_set_contents(parent);
        }
        else if ((base->tp_flags & Py_TPFLAGS_TUPLE_SUBCLASS) != 0) {
            walk_tuple_items(parent);
        }
        else {
            st.skipped_foreign++;
        }
    }

    void
    traverse_concurrent(PyObject *parent)
    {
        PyTypeObject *tp = Py_TYPE(parent);

        // --- Strictly immutable objects: zero locks needed (parent is strongly pinned) ---

        if (tp == &PyTuple_Type) {
            st.lockfree_nodes++;
            walk_tuple_items(parent);
            return;
        }
        if (tp == &PyFrozenDict_Type) {
            st.lockfree_nodes++;
            walk_dict_contents(parent);
            return;
        }
        if (tp == &PyFrozenSet_Type) {
            st.lockfree_nodes++;
            walk_set_contents(parent);
            return;
        }
        if (tp == &PyMethod_Type) {
            st.lockfree_nodes++;
            auto *mo = reinterpret_cast<PyMethodObject *>(parent);
            visit_child(mo->im_func);
            visit_child(mo->im_self);
            return;
        }
        if (tp == &PyCode_Type) {
            st.lockfree_nodes++;
            auto *co = reinterpret_cast<PyCodeObject *>(parent);
            visit_child(co->co_consts);
            return;
        }
        if (tp == &PySlice_Type) {
            st.lockfree_nodes++;
            auto *sl = reinterpret_cast<PySliceObject *>(parent);
            visit_child(sl->start);
            visit_child(sl->stop);
            visit_child(sl->step);
            return;
        }
        if (tp == &PyCFunction_Type || tp == &PyCMethod_Type) {
            st.lockfree_nodes++;
            auto *cf = reinterpret_cast<PyCFunctionObject *>(parent);
            visit_child(cf->m_self);
            visit_child(cf->m_module);
            if (tp == &PyCMethod_Type) {
                auto *cm = reinterpret_cast<PyCMethodObject *>(parent);
                visit_child(reinterpret_cast<PyObject *>(cm->mm_class));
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
            st.lockfree_nodes++;
            auto *d = reinterpret_cast<PyDescrObject *>(parent);
            visit_child(reinterpret_cast<PyObject *>(d->d_type));
            return;
        }
        if (tp == &PyDictProxy_Type) {
            // `mappingproxy` has no setters or lazy fields; its underlying mapping is immutable after `tp_new`.
            st.lockfree_nodes++;
            tp->tp_traverse(
                parent,
                [](PyObject *child, void *arg) noexcept -> int {
                    static_cast<ConcurrentMarker *>(arg)->visit_child(child);
                    return 0;
                },
                this
            );
            return;
        }

        // --- Mutable objects with verified critical-section / STW locking ---

        if (tp == &PyDict_Type) {
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            walk_dict_contents(parent);
            Py_END_CRITICAL_SECTION();
            return;
        }
        if (tp == &PyList_Type) {
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            walk_list_contents(parent);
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
            st.skipped_set++;
            return;
        }
        if (tp == &PyCell_Type) {
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            auto *cell = reinterpret_cast<PyCellObject *>(parent);
            PyObject *ref = _PyObject_CAST(_Py_atomic_load_ptr_acquire(&cell->ob_ref));
            visit_child(ref);
            Py_END_CRITICAL_SECTION();
            return;
        }
        if (tp == &PyFunction_Type) {
            // `func_defaults`/`func_kwdefaults`/`func_code` mutate under STW (cannot run while we are attached);
            // `func_dict`/`func_doc`/`func_module`/`func_annotations`/`func_annotate`/`func_typeparams` lock ob_mutex.
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            auto *fn = reinterpret_cast<PyFunctionObject *>(parent);
            visit_child(fn->func_code);
            visit_child(fn->func_globals);
            visit_child(fn->func_builtins);
            visit_child(fn->func_module);
            visit_child(fn->func_defaults);
            visit_child(fn->func_kwdefaults);
            visit_child(fn->func_doc);
            visit_child(fn->func_dict);
            visit_child(fn->func_closure);
            visit_child(fn->func_annotations);
            visit_child(fn->func_annotate);
            visit_child(fn->func_typeparams);
            Py_END_CRITICAL_SECTION();
            return;
        }
        if (tp == &PyModule_Type) {
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            auto *mod = reinterpret_cast<PyModuleObject *>(parent);
            visit_child(mod->md_dict);
            if (mod->md_state_traverse != nullptr) {
                st.skipped_foreign++;
            }
            Py_END_CRITICAL_SECTION();
            return;
        }
        if (PyType_Check(parent)) {
            auto *type_obj = reinterpret_cast<PyTypeObject *>(parent);
            if ((type_obj->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
                // Never nest two critical sections: lock `interp->types.mutex` first, then custom metaclass if any.
                st.type_locks_taken++;
                Py_BEGIN_CRITICAL_SECTION_MUTEX(&interp->types.mutex);
                visit_child(type_obj->tp_dict);
                visit_child(type_obj->tp_bases);
                visit_child(type_obj->tp_mro);
                visit_child(type_obj->tp_cache);
                visit_child(reinterpret_cast<PyObject *>(type_obj->tp_base));
                visit_child(static_cast<PyObject *>(type_obj->tp_subclasses));
                Py_END_CRITICAL_SECTION();

                if (tp != &PyType_Type && kt.subtype_trav != nullptr && tp->tp_traverse == kt.subtype_trav) {
                    st.locks_taken++;
                    Py_BEGIN_CRITICAL_SECTION(parent);
                    walk_subtype_unlocked(parent, tp);
                    Py_END_CRITICAL_SECTION();
                }
            }
            else {
                st.lockfree_nodes++;
            }
            return;
        }
        if (kt.subtype_trav != nullptr && tp->tp_traverse == kt.subtype_trav) {
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            walk_subtype_unlocked(parent, tp);
            Py_END_CRITICAL_SECTION();
            return;
        }
        // NamedTuple and other pure tuple subclasses sharing `tuple_traverse`.
        if (tp->tp_traverse == kt.tuple_trav) {
            st.lockfree_nodes++;
            walk_tuple_items(parent);
            if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
                visit_child(reinterpret_cast<PyObject *>(tp));
            }
            return;
        }

        if (
            tp == &PyFrame_Type ||
            tp == &PyGen_Type ||
            tp == &PyCoro_Type ||
            tp == &PyAsyncGen_Type
        ) {
            st.skipped_frame_gen++;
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
            st.locks_taken++;
            Py_BEGIN_CRITICAL_SECTION(parent);
            if (has_std_dict) {
                walk_object_dict_locked(parent, tp);
            }
            if (is_dict_sub) {
                walk_dict_contents(parent);
            }
            if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
                visit_child(reinterpret_cast<PyObject *>(tp));
            }
            Py_END_CRITICAL_SECTION();
            return;
        }
        if (is_tuple_sub) {
            st.lockfree_nodes++;
            walk_tuple_items(parent);
            if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
                visit_child(reinterpret_cast<PyObject *>(tp));
            }
            return;
        }

        st.skipped_foreign++;
    }

    void
    drain_concurrent(long batch_qsbr)
    {
        PyThreadState *tstate = PyThreadState_Get();
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(tstate);
        int64_t t0 = now_ns();
        long since_qsbr = 0;

        while (!worklist.empty()) {
            size_t frontier = worklist.size();
            if (static_cast<int64_t>(frontier) > st.max_frontier) {
                st.max_frontier = static_cast<int64_t>(frontier);
            }
            if (frontier > 8) {
                __builtin_prefetch(worklist[frontier - 8], 0, 1);
            }

            PyObject *cur = worklist.back();
            worklist.pop_back();
            st.visited++;
            traverse_concurrent(cur);

            // Release our pin OUTSIDE all critical sections!
            Py_DECREF(cur);

            since_qsbr++;
            if (since_qsbr >= batch_qsbr) {
                since_qsbr = 0;
                if (ts->qsbr != nullptr) {
                    _Py_qsbr_quiescent_state(ts->qsbr);
                    st.qsbr_reports++;
                }
                if (_Py_eval_breaker_bit_is_set(tstate, _PY_EVAL_PLEASE_STOP_BIT)) {
                    Py_BEGIN_ALLOW_THREADS
                    Py_END_ALLOW_THREADS
                    st.stw_yields++;
                }
            }
        }
        if (ts->qsbr != nullptr) {
            _Py_qsbr_quiescent_state(ts->qsbr);
            st.qsbr_reports++;
        }
        worklist.clear();
        st.mark_ns = now_ns() - t0;
    }

    void
    verify_sweep_stw()
    {
        std::vector<uint64_t> free_bits;
        std::unordered_map<const mi_page_t *, std::vector<mi_block_t *>> delayed_by_page;

        int64_t t0 = now_ns();
        _PyEval_StopTheWorld(interp);
        int64_t t1 = now_ns();
        st.stw2_enter_ns = t1 - t0;

        if (interp->mimalloc.subproc != nullptr) {
            st.sweep_abandoned_segments = static_cast<int64_t>(
                mi_atomic_load_relaxed(&interp->mimalloc.subproc->abandoned_count)
            );
        }

        uint64_t cache_key = MarkBitmap::kEmptyKey;
        const uint64_t *cache_words = nullptr;

        auto inspect_block = [&](const uint8_t *blk_ptr, size_t obj_offset) {
            PyObject *op = reinterpret_cast<PyObject *>(const_cast<uint8_t *>(blk_ptr + obj_offset));
            uint8_t gc_bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
            if ((gc_bits & _PyGC_BITS_TRACKED) == 0) {
                return;
            }
            st.sweep_tracked++;
            if (bitmap.test_cached(op, cache_key, cache_words)) {
                st.sweep_marked++;
                return;
            }
            if ((gc_bits & _PyGC_BITS_FROZEN) != 0) {
                st.sweep_frozen++;
                return;
            }
            st.sweep_residue++;
            TypeClass tc = classify_type(Py_TYPE(op), kt);
            st.sweep_residue_by_class[tc]++;
        };

        PyMutex_Lock(&interp->runtime->interpreters.mutex);
        for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
            auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
            if (!ts->mimalloc.initialized) {
                continue;
            }
            for (int hid = _Py_MIMALLOC_HEAP_GC; hid <= _Py_MIMALLOC_HEAP_GC_PRE; hid++) {
                mi_heap_t *heap = &ts->mimalloc.heaps[hid];
                const size_t obj_offset = (hid == _Py_MIMALLOC_HEAP_GC_PRE) ? (2 * sizeof(PyObject *)) : 0;

                delayed_by_page.clear();
                mi_block_t *dblk = mi_atomic_load_relaxed(&heap->thread_delayed_free);
                while (dblk != nullptr) {
                    mi_page_t *dp = _mi_ptr_page(dblk);
                    if (dp != nullptr) {
                        delayed_by_page[dp].push_back(dblk);
                    }
                    dblk = mi_block_nextx(heap, dblk, heap->keys);
                }

                for (size_t bin = 0; bin <= MI_BIN_FULL; bin++) {
                    for (mi_page_t *page = heap->pages[bin].first; page != nullptr; page = page->next) {
                        uint16_t cap = page->capacity;
                        if (cap == 0 || page->page_start == nullptr || page->block_size == 0) {
                            continue;
                        }
                        st.sweep_pages++;
                        const uint8_t *start = page->page_start;
                        const size_t bsize = page->block_size;
                        mi_block_t *tf = mi_page_thread_free(page);
                        auto dl_it = delayed_by_page.find(page);
                        const bool has_delayed = (dl_it != delayed_by_page.end() && !dl_it->second.empty());

                        if (page->used == 0 && tf == nullptr && !has_delayed) {
                            continue;
                        }
                        if (
                            page->used == cap &&
                            page->free == nullptr &&
                            page->local_free == nullptr &&
                            tf == nullptr &&
                            !has_delayed
                        ) {
                            for (uint16_t i = 0; i < cap; i++) {
                                inspect_block(start + static_cast<size_t>(i) * bsize, obj_offset);
                            }
                            continue;
                        }

                        const size_t nwords = (static_cast<size_t>(cap) + 63) / 64;
                        free_bits.assign(nwords, 0);
                        if ((cap & 63) != 0) {
                            free_bits[nwords - 1] = ~uint64_t{0} << (cap & 63);
                        }
                        int64_t steps = 0;
                        int64_t mfree = 0;
                        mark_freelist_chain(page, page->free, start, bsize, cap, free_bits, steps, mfree);
                        mark_freelist_chain(page, page->local_free, start, bsize, cap, free_bits, steps, mfree);
                        mark_freelist_chain(page, tf, start, bsize, cap, free_bits, steps, mfree);
                        if (has_delayed) {
                            for (mi_block_t *db : dl_it->second) {
                                const uint8_t *bp = reinterpret_cast<const uint8_t *>(db);
                                if (bp >= start) {
                                    size_t idx = static_cast<size_t>(bp - start) / bsize;
                                    if (idx < cap) {
                                        free_bits[idx >> 6] |= (uint64_t{1} << (idx & 63));
                                    }
                                }
                            }
                        }

                        for (size_t w = 0; w < nwords; w++) {
                            uint64_t live_mask = ~free_bits[w];
                            while (live_mask != 0) {
                                unsigned bit = static_cast<unsigned>(__builtin_ctzll(live_mask));
                                live_mask &= (live_mask - 1);
                                size_t idx = (w << 6) + bit;
                                inspect_block(start + idx * bsize, obj_offset);
                            }
                        }
                    }
                }
            }
        }
        PyMutex_Unlock(&interp->runtime->interpreters.mutex);

        int64_t t2 = now_ns();
        st.stw2_sweep_ns = t2 - t1;
        _PyEval_StartTheWorld(interp);
        st.stw2_exit_ns = now_ns() - t2;
    }
};


static PyObject *
py_gc_concurrent_mark(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 5) {
        PyErr_SetString(
            PyExc_TypeError,
            "gc_concurrent_mark(root=None, sample_user_type=None, deque_type=None, batch_qsbr=64, verify_stw=False)"
        );
        return nullptr;
    }

    PyObject *root = (nargs >= 1 && args[0] != Py_None) ? args[0] : nullptr;
    PyObject *sample_user_type = (nargs >= 2 && args[1] != Py_None) ? args[1] : nullptr;
    PyObject *deque_type = (nargs >= 3 && args[2] != Py_None) ? args[2] : nullptr;
    long batch_qsbr = 64;
    if (nargs >= 4) {
        batch_qsbr = PyLong_AsLong(args[3]);
        if (batch_qsbr == -1 && PyErr_Occurred()) {
            return nullptr;
        }
        if (batch_qsbr < 1) {
            batch_qsbr = 1;
        }
    }
    bool verify_stw = false;
    if (nargs >= 5) {
        int b = PyObject_IsTrue(args[4]);
        if (b < 0) {
            return nullptr;
        }
        verify_stw = (b != 0);
    }

    KnownTypes kt = init_known_types(sample_user_type, deque_type);
    PyInterpreterState *interp = PyInterpreterState_Get();

    try {
        ConcurrentMarker marker(interp, kt);
        if (root != nullptr) {
            if (marker.enqueue_root_stw(root)) {
                marker.st.global_roots_pinned++;
            }
        }
        else {
            marker.snapshot_roots_stw();
        }
        marker.drain_concurrent(batch_qsbr);
        if (verify_stw) {
            marker.verify_sweep_stw();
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
            return nullptr;
        }

        const ConcurrentMarkStats &st = marker.st;
        bool ok = true;
        ok = ok && dict_set_i64(timings, "stw1_enter_ns", st.stw1_enter_ns) == 0;
        ok = ok && dict_set_i64(timings, "stw1_roots_ns", st.stw1_roots_ns) == 0;
        ok = ok && dict_set_i64(timings, "stw1_exit_ns", st.stw1_exit_ns) == 0;
        ok = ok && dict_set_i64(timings, "mark_ns", st.mark_ns) == 0;
        ok = ok && dict_set_i64(timings, "stw2_enter_ns", st.stw2_enter_ns) == 0;
        ok = ok && dict_set_i64(timings, "stw2_sweep_ns", st.stw2_sweep_ns) == 0;
        ok = ok && dict_set_i64(timings, "stw2_exit_ns", st.stw2_exit_ns) == 0;

        ok = ok && dict_set_i64(stats, "global_roots_pinned", st.global_roots_pinned) == 0;
        ok = ok && dict_set_i64(stats, "stack_roots_pinned", st.stack_roots_pinned) == 0;
        ok = ok && dict_set_i64(stats, "stack_priv_roots_skipped", st.stack_priv_roots_skipped) == 0;
        ok = ok && dict_set_i64(stats, "visited", st.visited) == 0;
        ok = ok && dict_set_i64(stats, "max_frontier", st.max_frontier) == 0;
        ok = ok && dict_set_i64(stats, "edges_seen", st.edges_seen) == 0;
        ok = ok && dict_set_i64(stats, "skipped_untracked", st.skipped_untracked) == 0;
        ok = ok && dict_set_i64(stats, "skipped_marked", st.skipped_marked) == 0;
        ok = ok && dict_set_i64(stats, "pins", st.pins) == 0;
        ok = ok && dict_set_i64(stats, "locks_taken", st.locks_taken) == 0;
        ok = ok && dict_set_i64(stats, "type_locks_taken", st.type_locks_taken) == 0;
        ok = ok && dict_set_i64(stats, "lockfree_nodes", st.lockfree_nodes) == 0;
        ok = ok && dict_set_i64(stats, "skipped_set", st.skipped_set) == 0;
        ok = ok && dict_set_i64(stats, "skipped_foreign", st.skipped_foreign) == 0;
        ok = ok && dict_set_i64(stats, "skipped_frame_gen", st.skipped_frame_gen) == 0;
        ok = ok && dict_set_i64(stats, "qsbr_reports", st.qsbr_reports) == 0;
        ok = ok && dict_set_i64(stats, "stw_yields", st.stw_yields) == 0;

        ok = ok && dict_set_i64(bm, "chunks", static_cast<int64_t>(marker.bitmap.chunk_count())) == 0;
        ok = ok && dict_set_i64(bm, "bytes", static_cast<int64_t>(marker.bitmap.bytes_used())) == 0;
        ok = ok && dict_set_i64(bm, "bits_set", marker.bitmap.bits_set()) == 0;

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
                return nullptr;
            }
            for (int i = 0; i < TC_COUNT; i++) {
                ok = ok && dict_set_i64(sw_cls, kTypeClassNames[i], st.sweep_residue_by_class[i]) == 0;
            }
            ok = ok && dict_set_i64(sw, "pages", st.sweep_pages) == 0;
            ok = ok && dict_set_i64(sw, "tracked", st.sweep_tracked) == 0;
            ok = ok && dict_set_i64(sw, "marked", st.sweep_marked) == 0;
            ok = ok && dict_set_i64(sw, "frozen", st.sweep_frozen) == 0;
            ok = ok && dict_set_i64(sw, "residue", st.sweep_residue) == 0;
            ok = ok && dict_set_i64(sw, "abandoned_segments", st.sweep_abandoned_segments) == 0;
            ok = ok && dict_set_steal(sw, "residue_by_class", sw_cls) == 0;
            ok = ok && dict_set_steal(out, "sweep", sw) == 0;
        }

        if (!ok) {
            Py_DECREF(out);
            return nullptr;
        }
        return out;
    }
    catch (const std::bad_alloc &) {
        return PyErr_NoMemory();
    }
}
RT_METHOD(
    gc_concurrent_mark,
    py_gc_concurrent_mark,
    METH_FASTCALL,
    PyDoc_STR("Layer 1 concurrent marker using a 2-level side-table bitmap and lock_plain_incref traversal.")
);


// === Layer 2: Short-STW Sweep, Flat-Table Trial-Deletion Verify & Concurrent Reclaim ===


// Flat open-addressed pointer -> dense index map (zero per-node mallocs, L2-friendly).
class PtrIndexTable {
public:
    static constexpr uint32_t kNotFound = ~uint32_t{0};

    void
    init(const std::vector<PyObject *> &objs)
    {
        size_t cap = 64;
        size_t target = objs.size() * 2 + 16;
        while (cap < target) {
            cap <<= 1;
        }
        slots_.assign(cap, Slot{nullptr, kNotFound});
        mask_ = cap - 1;
        for (size_t i = 0; i < objs.size(); i++) {
            PyObject *key = objs[i];
            size_t idx = hash_ptr(key) & mask_;
            while (slots_[idx].key != nullptr) {
                idx = (idx + 1) & mask_;
            }
            slots_[idx] = Slot{key, static_cast<uint32_t>(i)};
        }
    }

    inline uint32_t
    find(PyObject *key) const noexcept
    {
        if (slots_.empty() || key == nullptr) {
            return kNotFound;
        }
        size_t idx = hash_ptr(key) & mask_;
        for (;;) {
            const Slot &s = slots_[idx];
            if (s.key == key) {
                return s.idx;
            }
            if (s.key == nullptr) {
                return kNotFound;
            }
            idx = (idx + 1) & mask_;
        }
    }

private:
    struct Slot {
        PyObject *key;
        uint32_t idx;
    };

    static inline size_t
    hash_ptr(const void *p) noexcept
    {
        uint64_t x = static_cast<uint64_t>(reinterpret_cast<uintptr_t>(p)) >> 5;
        x ^= x >> 30;
        x *= 0xbf58476d1ce4e5b9ULL;
        x ^= x >> 27;
        x *= 0x94d049bb133111ebULL;
        x ^= x >> 31;
        return static_cast<size_t>(x);
    }

    std::vector<Slot> slots_;
    size_t mask_ = 0;
};


struct WeakrefCallbackItem {
    PyObject *wr;  // strong ref
    PyObject *cb;  // strong ref (stolen from wr->wr_callback)
};


struct VerifyOutcome {
    std::vector<PyObject *> delete_now;        // pinned (+1), weakrefs cleared, deferred stripped
    std::vector<PyObject *> to_finalize;       // subset of finalized_set whose tp_finalize must run
    std::vector<PyObject *> finalized_set;     // pinned (+1), _PyGC_BITS_FINALIZED set on to_finalize
    std::vector<PyObject *> live_unpins;       // candidates to Py_DECREF outside STW (when pin_offset == 1)
    std::vector<WeakrefCallbackItem> wr_cbs;   // live weakref callbacks to invoke outside STW
    int64_t uncollectable = 0;
    int64_t deferred_stripped = 0;
    int64_t brc_queued_skipped = 0;
    int64_t resurrected = 0;
};


struct FlatSubtractArg {
    const PtrIndexTable *table;
    std::vector<Py_ssize_t> *gc_refs;
};


static constexpr uint8_t kGcBitCandidate = 1u << 7;  // Unused by CPython 3.15; set/cleared strictly inside STW.


static int
flat_subtract_cb(PyObject *op, void *arg) noexcept
{
    if (op == nullptr) {
        return 0;
    }
    if ((_Py_atomic_load_uint8_relaxed(&op->ob_gc_bits) & kGcBitCandidate) == 0) {
        return 0;
    }
    auto *fa = static_cast<FlatSubtractArg *>(arg);
    uint32_t idx = fa->table->find(op);
    if (idx != PtrIndexTable::kNotFound) {
        (*fa->gc_refs)[idx] -= 1;
    }
    return 0;
}


struct FlatMarkArg {
    const PtrIndexTable *table;
    std::vector<uint8_t> *flags;
    std::vector<uint32_t> *queue;
    uint8_t target_mask;
    uint8_t set_bit;
};


static int
flat_propagate_cb(PyObject *op, void *arg) noexcept
{
    if (op == nullptr) {
        return 0;
    }
    if ((_Py_atomic_load_uint8_relaxed(&op->ob_gc_bits) & kGcBitCandidate) == 0) {
        return 0;
    }
    auto *ma = static_cast<FlatMarkArg *>(arg);
    uint32_t idx = ma->table->find(op);
    if (idx == PtrIndexTable::kNotFound) {
        return 0;
    }
    uint8_t f = (*ma->flags)[idx];
    if ((f & ma->target_mask) == ma->target_mask && (f & ma->set_bit) == 0) {
        (*ma->flags)[idx] = static_cast<uint8_t>(f | ma->set_bit);
        ma->queue->push_back(idx);
    }
    return 0;
}


struct StwMarkBitmapArg {
    MarkBitmap *bitmap;
    std::vector<PyObject *> *stack;
};


static int
stw_mark_bitmap_cb(PyObject *op, void *arg) noexcept
{
    if (op == nullptr) {
        return 0;
    }
    uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
    if ((bits & _PyGC_BITS_TRACKED) == 0) {
        return 0;
    }
    auto *ma = static_cast<StwMarkBitmapArg *>(arg);
    if (ma->bitmap->test_and_set(op)) {
        ma->stack->push_back(op);
    }
    return 0;
}


// Fast STW finish-mark for stack-only `list`/`set` roots skipped during STW #1 per §9.1.
// Runs inside STW #2 before page sweep so large stack-held subgraphs stay out of `residue`.
static void
finish_stack_priv_roots_stw(PyInterpreterState *interp, MarkBitmap &bitmap, const KnownTypes &kt)
{
    std::vector<PyObject *> stack;
    stack.reserve(4096);
    StwMarkBitmapArg ma{&bitmap, &stack};

    auto check_sr = [&](_PyStackRef sr) {
        PyObject *obj = stackref_to_obj_or_null(sr);
        if (obj == nullptr) {
            return;
        }
        uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
        if ((bits & _PyGC_BITS_TRACKED) == 0) {
            return;
        }
        if (classify_type(Py_TYPE(obj), kt) == TC_PRIV_WRITER && bitmap.test_and_set(obj)) {
            stack.push_back(obj);
        }
    };

    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
        for (_PyInterpreterFrame *f = t->current_frame; f != nullptr; f = f->previous) {
            if (f->owner > FRAME_OWNED_BY_FRAME_OBJECT || f->stackpointer == nullptr) {
                continue;
            }
            for (_PyStackRef *p = f->localsplus; p < f->stackpointer; p++) {
                check_sr(*p);
            }
        }
        for (_PyCStackRef *cr = ts->c_stack_refs; cr != nullptr; cr = cr->next) {
            check_sr(cr->ref);
        }
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    while (!stack.empty()) {
        if (stack.size() > 8) {
            __builtin_prefetch(stack[stack.size() - 8], 0, 1);
        }
        PyObject *cur = stack.back();
        stack.pop_back();
        traverseproc trav = Py_TYPE(cur)->tp_traverse;
        if (trav != nullptr) {
            trav(cur, stw_mark_bitmap_cb, &ma);
        }
    }
}


// Flags per candidate index inside `verify_candidates_stw`.
enum CandFlag : uint8_t {
    CF_INCLUDED = 1 << 0,
    CF_REACHABLE = 1 << 1,
    CF_UNREACH = 1 << 2,
    CF_UNCOLLECTABLE = 1 << 3,
    CF_FINALIZED_SET = 1 << 4,
    CF_DELETE_NOW = 1 << 5,
};


static void
add_deferred_stack_refs_to_candidates_stw(
    PyInterpreterState *interp,
    const PtrIndexTable &table,
    std::vector<Py_ssize_t> &deferred_counts,
    bool &has_null_sp
) noexcept
{
    has_null_sp = false;
    auto note_sr = [&](_PyStackRef sr) {
        if (!stackref_is_deferred(sr)) {
            return;
        }
        PyObject *obj = stackref_to_obj_or_null(sr);
        if (obj == nullptr) {
            return;
        }
        uint8_t bits = _Py_atomic_load_uint8_relaxed(&obj->ob_gc_bits);
        if ((bits & _PyGC_BITS_DEFERRED) == 0) {
            return;
        }
        uint32_t idx = table.find(obj);
        if (idx != PtrIndexTable::kNotFound) {
            deferred_counts[idx] += 1;
        }
    };

    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
        for (_PyInterpreterFrame *f = t->current_frame; f != nullptr; f = f->previous) {
            if (f->owner > FRAME_OWNED_BY_FRAME_OBJECT) {
                continue;
            }
            if (f->stackpointer == nullptr) {
                has_null_sp = true;
                continue;
            }
            note_sr(f->f_funcobj);
            note_sr(f->f_executable);
            for (_PyStackRef *p = f->localsplus; p < f->stackpointer; p++) {
                note_sr(*p);
            }
        }
        for (_PyCStackRef *cr = ts->c_stack_refs; cr != nullptr; cr = cr->next) {
            note_sr(cr->ref);
        }
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
}


static void
clear_weakrefs_for_object_stw(
    PyObject *op,
    bool clear_no_callback,
    const PtrIndexTable &table,
    const std::vector<uint8_t> &flags,
    std::vector<WeakrefCallbackItem> &wr_cbs
)
{
    PyTypeObject *tp = Py_TYPE(op);
    if (tp->tp_weaklistoffset == 0) {
        return;
    }
    if (PyType_Check(op) && (reinterpret_cast<PyTypeObject *>(op)->tp_flags & Py_TPFLAGS_HEAPTYPE) == 0) {
        return;
    }
    PyWeakReference **listptr = _PyObject_GET_WEAKREFS_LISTPTR_FROM_OFFSET(op);
    PyWeakReference *wr = *listptr;
    while (wr != nullptr) {
        PyWeakReference *next = wr->wr_next;
        PyObject *cb = wr->wr_callback;
        if (cb != nullptr) {
            uint32_t wr_idx = table.find(reinterpret_cast<PyObject *>(wr));
            bool wr_unreach = (wr_idx != PtrIndexTable::kNotFound && (flags[wr_idx] & CF_UNREACH) != 0);
            _PyWeakref_ClearRef(wr);
            if (!wr_unreach) {
                // Live weakref with callback: steal `wr->wr_callback`, pin `wr`, and invoke outside STW.
                wr->wr_callback = nullptr;
                Py_INCREF(reinterpret_cast<PyObject *>(wr));
                wr_cbs.push_back(WeakrefCallbackItem{reinterpret_cast<PyObject *>(wr), cb});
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
clear_object_unique_id_stw(PyObject *op) noexcept
{
    if (PyType_Check(op)) {
        auto *tp = reinterpret_cast<PyTypeObject *>(op);
        if ((tp->tp_flags & Py_TPFLAGS_HEAPTYPE) != 0) {
            auto *ht = reinterpret_cast<PyHeapTypeObject *>(op);
            Py_ssize_t uid = ht->unique_id;
            ht->unique_id = _Py_INVALID_UNIQUE_ID;
            return uid;
        }
        return _Py_INVALID_UNIQUE_ID;
    }
    if (PyCode_Check(op)) {
        auto *co = reinterpret_cast<PyCodeObject *>(op);
        Py_ssize_t uid = co->_co_unique_id;
        co->_co_unique_id = _Py_INVALID_UNIQUE_ID;
        return uid;
    }
    if (PyDict_Check(op)) {
        auto *mp = reinterpret_cast<PyDictObject *>(op);
        uint64_t tag = _Py_atomic_load_uint64_relaxed(&mp->_ma_watcher_tag);
        Py_ssize_t uid = static_cast<Py_ssize_t>(tag >> DICT_UNIQUE_ID_SHIFT);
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


// Core STW verification & partitioning used by STW #2 (fast path), STW #2b (abandoned path), and STW #3 (finalizers).
// Must be called ONLY while `_PyEval_StopTheWorld(interp)` is active!
static VerifyOutcome
verify_candidates_stw(
    PyInterpreterState *interp,
    const std::vector<PyObject *> &candidates,
    Py_ssize_t pin_offset,
    bool allow_finalize,
    bool from_finalized
)
{
    VerifyOutcome out;
    const size_t n = candidates.size();
    if (n == 0) {
        return out;
    }

    PtrIndexTable table;
    table.init(candidates);

    std::vector<Py_ssize_t> gc_refs(n, 0);
    std::vector<Py_ssize_t> per_thread_delta(n, 0);
    std::vector<Py_ssize_t> deferred_stack(n, 0);
    std::vector<uint8_t> flags(n, 0);

    bool has_null_sp = false;
    add_deferred_stack_refs_to_candidates_stw(interp, table, deferred_stack, has_null_sp);

    // Fold pending per-thread refcount deltas for any candidate that holds a unique_id.
    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    Py_ssize_t tsz = interp->unique_ids.size;
    _Py_unique_id_entry *utbl = interp->unique_ids.table;
    uintptr_t tbeg = reinterpret_cast<uintptr_t>(utbl);
    uintptr_t tend = tbeg + static_cast<uintptr_t>(tsz) * sizeof(_Py_unique_id_entry);
    for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
        if (ts->refcounts.values == nullptr || utbl == nullptr) {
            continue;
        }
        Py_ssize_t lim = (ts->refcounts.size < tsz) ? ts->refcounts.size : tsz;
        for (Py_ssize_t tidx = 0; tidx < lim; tidx++) {
            Py_ssize_t delta = ts->refcounts.values[tidx];
            if (delta == 0) {
                continue;
            }
            PyObject *obj = utbl[tidx].obj;
            uintptr_t p = reinterpret_cast<uintptr_t>(obj);
            if (obj == nullptr || (p >= tbeg && p < tend)) {
                continue;
            }
            uint32_t idx = table.find(obj);
            if (idx != PtrIndexTable::kNotFound) {
                per_thread_delta[idx] += delta;
            }
        }
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    // Compute exact effective refcounts and decide inclusion.
    for (size_t i = 0; i < n; i++) {
        PyObject *op = candidates[i];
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
        Py_ssize_t rc = static_cast<Py_ssize_t>(local) + (shared >> _Py_REF_SHARED_SHIFT) - pin_offset;
        if (is_def) {
            rc -= _Py_REF_DEFERRED;
        }
        rc += per_thread_delta[i] + deferred_stack[i];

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
        gc_refs[i] = rc;
        flags[i] = CF_INCLUDED;
        _Py_atomic_store_uint8_relaxed(&op->ob_gc_bits, static_cast<uint8_t>(bits | kGcBitCandidate));
    }

    // RAII guard ensures `kGcBitCandidate` is always cleared on every candidate before leaving STW.
    struct ClearCandidateBitGuard {
        const std::vector<PyObject *> &cands;
        const std::vector<uint8_t> &fl;

        ~ClearCandidateBitGuard() noexcept
        {
            for (size_t i = 0; i < cands.size(); i++) {
                if ((fl[i] & CF_INCLUDED) != 0) {
                    uint8_t b = _Py_atomic_load_uint8_relaxed(&cands[i]->ob_gc_bits);
                    _Py_atomic_store_uint8_relaxed(&cands[i]->ob_gc_bits, static_cast<uint8_t>(b & ~kGcBitCandidate));
                }
            }
        }
    } clear_bit_guard{candidates, flags};

    // Subtract internal edges among included candidates.
    FlatSubtractArg sa{&table, &gc_refs};
    for (size_t i = 0; i < n; i++) {
        if ((flags[i] & CF_INCLUDED) == 0) {
            continue;
        }
        traverseproc trav = Py_TYPE(candidates[i])->tp_traverse;
        if (trav != nullptr) {
            trav(candidates[i], flat_subtract_cb, &sa);
        }
    }

    // Propagate reachability from externally referenced candidates (`gc_refs > 0`).
    std::vector<uint32_t> queue;
    queue.reserve(n / 2 + 16);
    for (size_t i = 0; i < n; i++) {
        if ((flags[i] & CF_INCLUDED) != 0 && gc_refs[i] > 0) {
            flags[i] |= CF_REACHABLE;
            queue.push_back(static_cast<uint32_t>(i));
        }
    }
    FlatMarkArg ra{&table, &flags, &queue, CF_INCLUDED, CF_REACHABLE};
    for (size_t head = 0; head < queue.size(); head++) {
        traverseproc trav = Py_TYPE(candidates[queue[head]])->tp_traverse;
        if (trav != nullptr) {
            trav(candidates[queue[head]], flat_propagate_cb, &ra);
        }
    }

    // Mark unreachable candidates and count resurrected objects in STW #3.
    std::vector<uint32_t> unreach_indices;
    unreach_indices.reserve(n);
    for (size_t i = 0; i < n; i++) {
        if ((flags[i] & CF_INCLUDED) != 0 && (flags[i] & CF_REACHABLE) == 0) {
            flags[i] |= CF_UNREACH;
            unreach_indices.push_back(static_cast<uint32_t>(i));
        }
        else if (from_finalized) {
            out.resurrected++;
        }
    }

    if (!unreach_indices.empty()) {
        // 1. Legacy `tp_del` (without `tp_finalize`) -> uncollectable (and transitive closure inside unreach).
        queue.clear();
        for (uint32_t idx : unreach_indices) {
            PyTypeObject *tp = Py_TYPE(candidates[idx]);
            if (tp->tp_del != nullptr && tp->tp_finalize == nullptr) {
                flags[idx] |= CF_UNCOLLECTABLE;
                queue.push_back(idx);
            }
        }
        if (!queue.empty()) {
            FlatMarkArg ua{&table, &flags, &queue, CF_UNREACH, CF_UNCOLLECTABLE};
            for (size_t head = 0; head < queue.size(); head++) {
                traverseproc trav = Py_TYPE(candidates[queue[head]])->tp_traverse;
                if (trav != nullptr) {
                    trav(candidates[queue[head]], flat_propagate_cb, &ua);
                }
            }
        }

        // 2. Un-invoked `tp_finalize` -> finalized_set (and transitive closure inside unreach).
        queue.clear();
        if (allow_finalize) {
            for (uint32_t idx : unreach_indices) {
                if ((flags[idx] & CF_UNCOLLECTABLE) != 0) {
                    continue;
                }
                PyObject *op = candidates[idx];
                PyTypeObject *tp = Py_TYPE(op);
                if (tp->tp_finalize != nullptr && !_PyObject_HAS_GC_BITS(op, _PyGC_BITS_FINALIZED)) {
                    out.to_finalize.push_back(op);
                    flags[idx] |= CF_FINALIZED_SET;
                    queue.push_back(idx);
                }
            }
            if (!queue.empty()) {
                FlatMarkArg fa{&table, &flags, &queue, CF_UNREACH, CF_FINALIZED_SET};
                for (size_t head = 0; head < queue.size(); head++) {
                    traverseproc trav = Py_TYPE(candidates[queue[head]])->tp_traverse;
                    if (trav != nullptr) {
                        trav(candidates[queue[head]], flat_propagate_cb, &fa);
                    }
                }
            }
        }

        // 3. Classify remaining unreachable objects into `delete_now`, `finalized_set`, or `uncollectable`.
        std::vector<uint32_t> delete_indices;
        std::vector<uint32_t> fin_indices;
        delete_indices.reserve(unreach_indices.size());
        for (uint32_t idx : unreach_indices) {
            if ((flags[idx] & CF_UNCOLLECTABLE) != 0) {
                out.uncollectable++;
            }
            else if ((flags[idx] & CF_FINALIZED_SET) != 0) {
                fin_indices.push_back(idx);
                out.finalized_set.push_back(candidates[idx]);
            }
            else {
                flags[idx] |= CF_DELETE_NOW;
                delete_indices.push_back(idx);
                out.delete_now.push_back(candidates[idx]);
            }
        }

        // 4. Clear weakrefs inside STW before releasing mutators.
        for (uint32_t idx : delete_indices) {
            clear_weakrefs_for_object_stw(candidates[idx], /*clear_no_callback=*/true, table, flags, out.wr_cbs);
        }
        for (uint32_t idx : fin_indices) {
            clear_weakrefs_for_object_stw(candidates[idx], /*clear_no_callback=*/false, table, flags, out.wr_cbs);
        }

        // 5. Prepare `delete_now` pins, disable per-thread refcounting (folding deltas & releasing unique_ids), and
        //    strip `_PyGC_BITS_DEFERRED`.
        std::vector<Py_ssize_t> uids_to_release;
        for (uint32_t idx : delete_indices) {
            PyObject *op = candidates[idx];
            uint8_t bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
            const bool is_def = (bits & _PyGC_BITS_DEFERRED) != 0;
            const Py_ssize_t ptd = per_thread_delta[idx];
            Py_ssize_t uid = clear_object_unique_id_stw(op);
            if (uid != _Py_INVALID_UNIQUE_ID) {
                uids_to_release.push_back(uid);
            }

            if (is_def || ptd != 0) {
                uint32_t local = _Py_atomic_load_uint32_relaxed(&op->ob_ref_local);
                Py_ssize_t shared = _Py_atomic_load_ssize_relaxed(&op->ob_ref_shared);
                Py_ssize_t total_rc = static_cast<Py_ssize_t>(local) + (shared >> _Py_REF_SHARED_SHIFT) + ptd;
                if (is_def) {
                    total_rc -= _Py_REF_DEFERRED;
                    _Py_atomic_store_uint8_relaxed(
                        &op->ob_gc_bits,
                        static_cast<uint8_t>(bits & ~(_PyGC_BITS_DEFERRED | kGcBitCandidate))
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

        if (!uids_to_release.empty()) {
            PyMutex_Lock(&interp->runtime->interpreters.mutex);
            for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
                auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
                if (ts->refcounts.values == nullptr) {
                    continue;
                }
                for (Py_ssize_t uid : uids_to_release) {
                    Py_ssize_t tidx = uid - 1;
                    if (tidx >= 0 && tidx < ts->refcounts.size) {
                        ts->refcounts.values[tidx] = 0;
                    }
                }
            }
            PyMutex_Unlock(&interp->runtime->interpreters.mutex);

            if (interp->unique_ids.table != nullptr) {
                PyMutex_Lock(&interp->unique_ids.mutex);
                for (Py_ssize_t uid : uids_to_release) {
                    Py_ssize_t tidx = uid - 1;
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
        for (PyObject *op : out.to_finalize) {
            _PyObject_SET_GC_BITS(op, _PyGC_BITS_FINALIZED);
        }
        if (pin_offset == 0) {
            for (PyObject *op : out.finalized_set) {
                Py_INCREF(op);
            }
        }
    }

    // 7. When `pin_offset == 1`, any candidate not transferred to `delete_now` or `finalized_set` must be unpinned
    //    outside STW.
    if (pin_offset > 0) {
        for (size_t i = 0; i < n; i++) {
            if ((flags[i] & (CF_DELETE_NOW | CF_FINALIZED_SET)) == 0) {
                out.live_unpins.push_back(candidates[i]);
            }
        }
    }

    return out;
}


static void
run_weakref_callbacks_concurrent(std::vector<WeakrefCallbackItem> &wr_cbs)
{
    for (WeakrefCallbackItem &item : wr_cbs) {
        PyObject *res = PyObject_CallOneArg(item.cb, item.wr);
        if (res == nullptr) {
            PyErr_WriteUnraisable(item.cb);
        }
        else {
            Py_DECREF(res);
        }
        Py_DECREF(item.cb);
        Py_DECREF(item.wr);
    }
    wr_cbs.clear();
}


static void
delete_garbage_concurrent(std::vector<PyObject *> &objs)
{
    // Pass 1: break all cycle edges via `tp_clear` while our +1 pins keep every element valid.
    for (PyObject *op : objs) {
        inquiry clear = Py_TYPE(op)->tp_clear;
        if (clear != nullptr) {
            clear(op);
            if (PyErr_Occurred()) {
                PyErr_WriteUnraisable(op);
            }
        }
    }
    // Pass 2: drop our +1 pins so objects deallocate cleanly via refcounting.
    for (PyObject *op : objs) {
        Py_DECREF(op);
    }
    objs.clear();
}


template <typename InspectFn>
static void
sweep_page_unmarked_stw(
    mi_page_t *page,
    size_t obj_offset,
    const std::vector<mi_block_t *> *delayed_blocks,
    std::vector<uint64_t> &free_bits,
    InspectFn &&inspect_block
)
{
    uint16_t cap = page->capacity;
    if (cap == 0 || page->page_start == nullptr || page->block_size == 0) {
        return;
    }
    const uint8_t *start = page->page_start;
    const size_t bsize = page->block_size;
    mi_block_t *tf = mi_page_thread_free(page);
    const bool has_delayed = (delayed_blocks != nullptr && !delayed_blocks->empty());

    if (page->used == 0 && tf == nullptr && !has_delayed) {
        return;
    }
    if (
        page->used == cap &&
        page->free == nullptr &&
        page->local_free == nullptr &&
        tf == nullptr &&
        !has_delayed
    ) {
        for (uint16_t i = 0; i < cap; i++) {
            inspect_block(start + static_cast<size_t>(i) * bsize, obj_offset);
        }
        return;
    }

    const size_t nwords = (static_cast<size_t>(cap) + 63) / 64;
    free_bits.assign(nwords, 0);
    if ((cap & 63) != 0) {
        free_bits[nwords - 1] = ~uint64_t{0} << (cap & 63);
    }
    int64_t steps = 0;
    int64_t mfree = 0;
    mark_freelist_chain(page, page->free, start, bsize, cap, free_bits, steps, mfree);
    mark_freelist_chain(page, page->local_free, start, bsize, cap, free_bits, steps, mfree);
    mark_freelist_chain(page, tf, start, bsize, cap, free_bits, steps, mfree);
    if (has_delayed) {
        for (mi_block_t *db : *delayed_blocks) {
            const uint8_t *bp = reinterpret_cast<const uint8_t *>(db);
            if (bp >= start) {
                size_t idx = static_cast<size_t>(bp - start) / bsize;
                if (idx < cap) {
                    free_bits[idx >> 6] |= (uint64_t{1} << (idx & 63));
                }
            }
        }
    }

    for (size_t w = 0; w < nwords; w++) {
        uint64_t live_mask = ~free_bits[w];
        while (live_mask != 0) {
            unsigned bit = static_cast<unsigned>(__builtin_ctzll(live_mask));
            live_mask &= (live_mask - 1);
            size_t idx = (w << 6) + bit;
            inspect_block(start + idx * bsize, obj_offset);
        }
    }
}


static void
sweep_unmarked_active_heaps_stw(
    PyInterpreterState *interp,
    const MarkBitmap &bitmap,
    std::vector<PyObject *> &residue_out,
    int64_t &tracked_out,
    int64_t &marked_out,
    int64_t &frozen_out,
    bool sweep_abandoned_os_list
)
{
    std::vector<uint64_t> free_bits;
    std::unordered_map<const mi_page_t *, std::vector<mi_block_t *>> delayed_by_page;
    uint64_t cache_key = MarkBitmap::kEmptyKey;
    const uint64_t *cache_words = nullptr;

    auto inspect_block = [&](const uint8_t *blk_ptr, size_t obj_offset) {
        PyObject *op = reinterpret_cast<PyObject *>(const_cast<uint8_t *>(blk_ptr + obj_offset));
        uint8_t gc_bits = _Py_atomic_load_uint8_relaxed(&op->ob_gc_bits);
        if ((gc_bits & _PyGC_BITS_TRACKED) == 0) {
            return;
        }
        tracked_out++;
        if (bitmap.test_cached(op, cache_key, cache_words)) {
            marked_out++;
            return;
        }
        if ((gc_bits & _PyGC_BITS_FROZEN) != 0) {
            frozen_out++;
            return;
        }
        residue_out.push_back(op);
    };

    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    for (PyThreadState *t = interp->threads.head; t != nullptr; t = t->next) {
        auto *ts = reinterpret_cast<_PyThreadStateImpl *>(t);
        if (!ts->mimalloc.initialized) {
            continue;
        }
        for (int hid = _Py_MIMALLOC_HEAP_GC; hid <= _Py_MIMALLOC_HEAP_GC_PRE; hid++) {
            mi_heap_t *heap = &ts->mimalloc.heaps[hid];
            const size_t obj_offset = (hid == _Py_MIMALLOC_HEAP_GC_PRE) ? (2 * sizeof(PyObject *)) : 0;

            delayed_by_page.clear();
            mi_block_t *dblk = mi_atomic_load_relaxed(&heap->thread_delayed_free);
            while (dblk != nullptr) {
                mi_page_t *dp = _mi_ptr_page(dblk);
                if (dp != nullptr) {
                    delayed_by_page[dp].push_back(dblk);
                }
                dblk = mi_block_nextx(heap, dblk, heap->keys);
            }

            for (size_t bin = 0; bin <= MI_BIN_FULL; bin++) {
                for (mi_page_t *page = heap->pages[bin].first; page != nullptr; page = page->next) {
                    auto dl_it = delayed_by_page.find(page);
                    const std::vector<mi_block_t *> *delayed =
                        (dl_it != delayed_by_page.end()) ? &dl_it->second : nullptr;
                    sweep_page_unmarked_stw(page, obj_offset, delayed, free_bits, inspect_block);
                }
            }
        }
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);

    // Walk OS-allocated abandoned segments directly inside STW #2 (public fields on `mi_subproc_t`, zero hidden
    // symbols, zero cross-STW `Py_INCREF`). Abandoned pages have `MI_NEVER_DELAYED_FREE`, so no delayed-free list.
    if (sweep_abandoned_os_list && interp->mimalloc.subproc != nullptr) {
        mi_subproc_t *subproc = interp->mimalloc.subproc;
        for (mi_segment_t *seg = subproc->abandoned_os_list; seg != nullptr; seg = seg->abandoned_os_next) {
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
                        sweep_page_unmarked_stw(page, obj_offset, nullptr, free_bits, inspect_block);
                    }
                }
                if (slice->slice_count == 0) {
                    break;
                }
                slice += slice->slice_count;
            }
        }
    }
}


static bool
run_stock_gc_collect_fallback(int64_t &collected_out, int64_t &elapsed_ns_out)
{
    int64_t t0 = now_ns();
    PyObject *gc_mod = PyImport_ImportModule("gc");
    if (gc_mod == nullptr) {
        return false;
    }
    PyObject *res = PyObject_CallMethod(gc_mod, "collect", "i", 2);
    Py_DECREF(gc_mod);
    if (res == nullptr) {
        return false;
    }
    long long n = PyLong_AsLongLong(res);
    Py_DECREF(res);
    if (n == -1 && PyErr_Occurred()) {
        return false;
    }
    collected_out = static_cast<int64_t>(n);
    elapsed_ns_out = now_ns() - t0;
    return true;
}


enum AbandonedMode : int {
    ABANDONED_FALLBACK = 0,
    ABANDONED_ACTIVE_ONLY = 1,
    ABANDONED_FORCE_FALLBACK = 2,
};


static std::atomic<bool> g_collect_in_progress{false};


struct CollectGuard {
    bool acquired = false;

    CollectGuard() noexcept
    {
        bool expected = false;
        acquired = g_collect_in_progress.compare_exchange_strong(expected, true, std::memory_order_acq_rel);
    }

    ~CollectGuard() noexcept
    {
        if (acquired) {
            g_collect_in_progress.store(false, std::memory_order_release);
        }
    }
};


static PyObject *
py_gc_collect(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    (void)module;
    if (nargs > 4) {
        PyErr_SetString(
            PyExc_TypeError,
            "gc_collect(sample_user_type=None, deque_type=None, batch_qsbr=64, abandoned_mode=0)"
        );
        return nullptr;
    }

    PyObject *sample_user_type = (nargs >= 1 && args[0] != Py_None) ? args[0] : nullptr;
    PyObject *deque_type = (nargs >= 2 && args[1] != Py_None) ? args[1] : nullptr;
    long batch_qsbr = 64;
    if (nargs >= 3) {
        batch_qsbr = PyLong_AsLong(args[2]);
        if (batch_qsbr == -1 && PyErr_Occurred()) {
            return nullptr;
        }
        if (batch_qsbr < 1) {
            batch_qsbr = 1;
        }
    }
    long abandoned_mode = ABANDONED_FALLBACK;
    if (nargs >= 4) {
        abandoned_mode = PyLong_AsLong(args[3]);
        if (abandoned_mode == -1 && PyErr_Occurred()) {
            return nullptr;
        }
        if (abandoned_mode < ABANDONED_FALLBACK || abandoned_mode > ABANDONED_FORCE_FALLBACK) {
            PyErr_SetString(PyExc_ValueError, "abandoned_mode must be 0 (fallback), 1 (active_only), or 2 (force_fallback)");
            return nullptr;
        }
    }

    CollectGuard guard;
    if (!guard.acquired) {
        PyObject *out = PyDict_New();
        PyObject *timings = PyDict_New();
        PyObject *stats = PyDict_New();
        if (!out || !timings || !stats) {
            Py_XDECREF(out);
            Py_XDECREF(timings);
            Py_XDECREF(stats);
            return nullptr;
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
            return nullptr;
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

    auto read_abandoned_counts = [&]() {
        if (interp->mimalloc.subproc != nullptr) {
            abandoned_segments = static_cast<int64_t>(
                mi_atomic_load_relaxed(&interp->mimalloc.subproc->abandoned_count)
            );
            abandoned_os_list_segments = static_cast<int64_t>(
                mi_atomic_load_relaxed(&interp->mimalloc.subproc->abandoned_os_list_count)
            );
        }
        else {
            abandoned_segments = 0;
            abandoned_os_list_segments = 0;
        }
    };

    try {
        read_abandoned_counts();
        bool early_fallback =
            (abandoned_mode == ABANDONED_FORCE_FALLBACK) ||
            (abandoned_mode == ABANDONED_FALLBACK && abandoned_segments > abandoned_os_list_segments);

        ConcurrentMarkStats mst{};
        int64_t bitmap_bytes = 0;

        if (early_fallback) {
            // Arena-backed abandoned segments cannot be walked inside our single STW #2 without hidden CPython
            // symbols, and pinning live unmarked objects across `PyUnstable_GC_VisitObjects`'s STW release violates
            // CPython 3.15t's unique-owner unlocked-resize invariant (`ensure_shared_on_resize`). Delegate cleanly to
            // stock `gc.collect(2)` without paying for Phase 1 concurrent marking.
            used_abandoned_path = 1;
            used_stock_fallback = 1;
            if (!run_stock_gc_collect_fallback(collected, stw2_sweep_ns)) {
                return nullptr;
            }
        }
        else {
            KnownTypes kt = init_known_types(sample_user_type, deque_type);

            // Phase 1: STW #1 root snapshot + concurrent LIFO DFS mark.
            ConcurrentMarker marker(interp, kt);
            marker.snapshot_roots_stw();
            marker.drain_concurrent(batch_qsbr);
            mst = marker.st;
            bitmap_bytes = static_cast<int64_t>(marker.bitmap.bytes_used());

            // Phase 2: Single STW #2 heap sweep + flat-table trial-deletion verification (zero cross-STW Py_INCREF).
            VerifyOutcome vo;
            std::vector<PyObject *> residue;
            residue.reserve(16384);
            bool late_fallback = false;

            int64_t t0 = now_ns();
            _PyEval_StopTheWorld(interp);
            int64_t t1 = now_ns();
            stw2_enter_ns = t1 - t0;

            // Re-check abandoned counts inside STW #2 in case a thread exited during Phase 1 concurrent mark.
            read_abandoned_counts();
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
                    finish_stack_priv_roots_stw(interp, marker.bitmap, kt);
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
                sweep_unmarked_active_heaps_stw(
                    interp,
                    marker.bitmap,
                    residue,
                    sweep_tracked,
                    sweep_marked,
                    sweep_frozen,
                    walk_os_list
                );
                sweep_residue = static_cast<int64_t>(residue.size());
                int64_t t2 = now_ns();
                stw2_sweep_ns = t2 - t1;

                vo = verify_candidates_stw(
                    interp, residue, /*pin_offset=*/0, /*allow_finalize=*/true, /*from_finalized=*/false
                );
                int64_t t3 = now_ns();
                stw2_verify_ns = t3 - t2;

                _PyEval_StartTheWorld(interp);
                stw2_exit_ns = now_ns() - t3;
            }

            if (late_fallback) {
                used_abandoned_path = 1;
                used_stock_fallback = 1;
                int64_t stock_ns = 0;
                if (!run_stock_gc_collect_fallback(collected, stock_ns)) {
                    return nullptr;
                }
                stw2_sweep_ns += stock_ns;
            }
            else {
                uncollectable += vo.uncollectable;
                deferred_stripped += vo.deferred_stripped;
                brc_queued_skipped += vo.brc_queued_skipped;

                // Phase 3: Outside STW — fire weakref callbacks and reclaim `delete_now`.
                int64_t tr0 = now_ns();
                for (PyObject *op : vo.live_unpins) {
                    Py_DECREF(op);
                }
                vo.live_unpins.clear();

                wr_callbacks_run += static_cast<int64_t>(vo.wr_cbs.size());
                run_weakref_callbacks_concurrent(vo.wr_cbs);

                collected += static_cast<int64_t>(vo.delete_now.size());
                delete_garbage_concurrent(vo.delete_now);
                reclaim_ns = now_ns() - tr0;

                // Phase 4 (Option a): If any unreachable objects had un-invoked `tp_finalize`, run them outside STW,
                // then run a tiny STW #3 re-verify over ONLY `finalized_set` (zero heap scan) to reclaim
                // non-resurrected objects in one call.
                if (!vo.finalized_set.empty()) {
                    int64_t tf0 = now_ns();
                    for (PyObject *op : vo.to_finalize) {
                        destructor fin = Py_TYPE(op)->tp_finalize;
                        if (fin != nullptr) {
                            fin(op);
                            if (PyErr_Occurred()) {
                                PyErr_WriteUnraisable(op);
                            }
                            finalizers_run++;
                        }
                    }
                    vo.to_finalize.clear();
                    finalize_ns = now_ns() - tf0;

                    int64_t t3_0 = now_ns();
                    _PyEval_StopTheWorld(interp);
                    int64_t t3_1 = now_ns();
                    stw3_enter_ns = t3_1 - t3_0;

                    VerifyOutcome vo3 = verify_candidates_stw(
                        interp, vo.finalized_set, /*pin_offset=*/1, /*allow_finalize=*/false, /*from_finalized=*/true
                    );
                    int64_t t3_2 = now_ns();
                    stw3_verify_ns = t3_2 - t3_1;

                    _PyEval_StartTheWorld(interp);
                    stw3_exit_ns = now_ns() - t3_2;

                    resurrected += vo3.resurrected;
                    uncollectable += vo3.uncollectable;
                    deferred_stripped += vo3.deferred_stripped;
                    brc_queued_skipped += vo3.brc_queued_skipped;

                    int64_t tr3_0 = now_ns();
                    wr_callbacks_run += static_cast<int64_t>(vo3.wr_cbs.size());
                    run_weakref_callbacks_concurrent(vo3.wr_cbs);

                    for (PyObject *op : vo3.live_unpins) {
                        Py_DECREF(op);
                    }
                    vo3.live_unpins.clear();

                    collected += static_cast<int64_t>(vo3.delete_now.size());
                    delete_garbage_concurrent(vo3.delete_now);
                    reclaim_ns += (now_ns() - tr3_0);
                }
            }
        }

        // Report quiescence after reclamation work.
        auto *cur_ts = reinterpret_cast<_PyThreadStateImpl *>(PyThreadState_Get());
        if (cur_ts->qsbr != nullptr) {
            _Py_qsbr_quiescent_state(cur_ts->qsbr);
        }

        PyObject *out = PyDict_New();
        PyObject *timings = PyDict_New();
        PyObject *stats = PyDict_New();
        if (!out || !timings || !stats) {
            Py_XDECREF(out);
            Py_XDECREF(timings);
            Py_XDECREF(stats);
            return nullptr;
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
            return nullptr;
        }
        return out;
    }
    catch (const std::bad_alloc &) {
        return PyErr_NoMemory();
    }
}
RT_METHOD(
    gc_collect,
    py_gc_collect,
    METH_FASTCALL,
    PyDoc_STR("Layer 2 end-to-end concurrent cycle collection (concurrent mark + short-STW verify + concurrent reclaim).")
);


}  // namespace
}  // namespace rt
