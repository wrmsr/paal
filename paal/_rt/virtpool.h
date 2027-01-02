#pragma once

// Per-thread scratch pool for short-lived VirtualEmptyDict / VirtualTuple(1..2) objects materialized into lazily
// pushed spliced callee frames (`hir_push_callee`) and direct `*args` / `**kwargs` frames (`call_py`).
// Attached to `tstate->dict` via a `PyCapsule` so thread exit and interpreter shutdown release every pooled object
// cleanly while the thread is still attached.

#include "py.h"
#include "rt.h"
#include "vec.h"

#include "internal/pycore_gc.h"     // _PyObject_GC_IS_TRACKED, _PyObject_GC_TRACK, _PyObject_GC_UNTRACK
#include "internal/pycore_tuple.h"  // _PyTuple_RESET_HASH_CACHE


// === === === //


#define VIRT_EMPTY_DICT ((uintptr_t)4)
#define VIRT_TUPLE1 ((uintptr_t)8)
#define VIRT_TUPLE2 ((uintptr_t)12)
#define VIRT_POOL_CAP 8
#define VIRT_ACTIVE_INLINE 64
#define VIRT_KIND_DICT ((uint8_t)0)
#define VIRT_KIND_TUPLE1 ((uint8_t)1)
#define VIRT_KIND_TUPLE2 ((uint8_t)2)


typedef struct {
    _PyInterpreterFrame *frame;
    PyObject *obj;
    uint8_t kind;
} ActiveVirt;

VEC_DEFINE(ActiveVirtVec, ActiveVirt, active_virt_vec)


typedef struct {
    PyThreadState *tstate;
    PyObject *empty_dicts[VIRT_POOL_CAP];
    PyObject *tuples1[VIRT_POOL_CAP];
    PyObject *tuples2[VIRT_POOL_CAP];
    int n_dicts;
    int n_tuples1;
    int n_tuples2;
    int n_active;
    ActiveVirt active_buf[VIRT_ACTIVE_INLINE];
    ActiveVirtVec active_overflow;
} VirtPool;


static inline bool
virt_pool_active_empty(const VirtPool *pool)
{
    return pool->n_active == 0 && pool->active_overflow.len == 0;
}

static inline ActiveVirt
virt_pool_active_back(const VirtPool *pool)
{
    return pool->active_overflow.len == 0
        ? pool->active_buf[pool->n_active - 1]
        : pool->active_overflow.data[pool->active_overflow.len - 1];
}

static inline bool
virt_pool_active_push(VirtPool *pool, ActiveVirt av)
{
    if (pool->n_active < VIRT_ACTIVE_INLINE && pool->active_overflow.len == 0) {
        pool->active_buf[pool->n_active++] = av;
        return true;
    }

    return active_virt_vec_push(&pool->active_overflow, av);
}

static inline void
virt_pool_active_pop(VirtPool *pool)
{
    if (pool->active_overflow.len != 0) {
        pool->active_overflow.len--;
    }
    else {
        pool->n_active--;
    }
}


extern _Thread_local VirtPool *tls_virt_pool RT_TLS_FAST;

VirtPool *
virt_pool_get_slow(PyThreadState *tstate);

void
virt_rollback(VirtPool *pool, int pushed_active);


__attribute__((always_inline)) static inline VirtPool *
virt_pool_get(PyThreadState *tstate)
{
    VirtPool *pool = tls_virt_pool;
    if (pool != NULL && pool->tstate == tstate) {
        return pool;
    }

    return virt_pool_get_slow(tstate);
}


static inline bool
virt_obj_still_unique(PyObject *obj)
{
    return (
        _Py_IsOwnedByCurrentThread(obj) &&
        obj->ob_ref_local == 1 &&
        _Py_atomic_load_ssize_relaxed(&obj->ob_ref_shared) == 0
    );
}

static inline bool
virt_dict_reusable(PyObject *obj)
{
    return (
        virt_obj_still_unique(obj) &&
        PyDict_GET_SIZE(obj) == 0 &&
        (((PyDictObject *)obj)->_ma_watcher_tag & 0xff) == 0
    );
}

static inline void
virt_untrack_for_pool(PyObject *obj)
{
    if (_PyObject_GC_IS_TRACKED(obj)) {
        _PyObject_GC_UNTRACK(obj);
    }
}

static inline void
virt_finish_tuple(PyObject *obj)
{
    // `PyTuple_New(0)` returns the immortal empty tuple singleton `()`, which must never be GC-tracked.
    if (PyTuple_GET_SIZE(obj) > 0 && !_PyObject_GC_IS_TRACKED(obj)) {
        _PyObject_GC_TRACK(obj);
    }
}


__attribute__((always_inline)) static inline PyObject *
virt_take_empty_dict(PyThreadState *tstate, VirtPool **pool_p)
{
    VirtPool *pool = *pool_p;
    if (pool == NULL) {
        pool = virt_pool_get(tstate);
        *pool_p = pool;
    }

    if (pool != NULL) {
        while (pool->n_dicts > 0) {
            PyObject *obj = pool->empty_dicts[--pool->n_dicts];
            if (virt_dict_reusable(obj)) {
                if (!_PyObject_GC_IS_TRACKED(obj)) {
                    _PyObject_GC_TRACK(obj);
                }
                return obj;
            }
            Py_DECREF(obj);
        }
    }

    return PyDict_New();
}


__attribute__((always_inline)) static inline PyObject *
virt_take_tuple(PyThreadState *tstate, VirtPool **pool_p, Py_ssize_t n)
{
    if (n == 1 || n == 2) {
        VirtPool *pool = *pool_p;
        if (pool == NULL) {
            pool = virt_pool_get(tstate);
            *pool_p = pool;
        }

        if (pool != NULL) {
            int *cnt = (n == 1) ? &pool->n_tuples1 : &pool->n_tuples2;
            PyObject **arr = (n == 1) ? pool->tuples1 : pool->tuples2;
            while (*cnt > 0) {
                PyObject *obj = arr[--(*cnt)];
                if (virt_obj_still_unique(obj)) {
                    if (((PyTupleObject *)obj)->ob_hash != -1) {
                        _PyTuple_RESET_HASH_CACHE(obj);
                    }
                    // Returned untracked; callers MUST call `virt_finish_tuple(obj)` after populating items.
                    return obj;
                }
                Py_DECREF(obj);
            }
        }
    }

    return PyTuple_New(n);
}


static inline bool
is_virt_tag(_PyStackRef v)
{
    uintptr_t b = v.bits;
    return b == VIRT_EMPTY_DICT || b == VIRT_TUPLE1 || b == VIRT_TUPLE2;
}


__attribute__((always_inline)) static inline PyObject *
virt_alloc(
    PyThreadState *tstate,
    VirtPool **pool_p,
    _PyInterpreterFrame *frame,
    _PyStackRef *values,
    int *extra_idx_p,
    uintptr_t tag,
    bool borrowed,
    int *pushed_active_p
) {
    VirtPool *pool = *pool_p;
    if (borrowed && pool == NULL) {
        pool = virt_pool_get(tstate);
        *pool_p = pool;
        if (pool == NULL) {
            if (!PyErr_Occurred()) {
                PyErr_NoMemory();
            }
            return NULL;
        }
    }

    PyObject *obj = NULL;
    uint8_t kind = VIRT_KIND_DICT;

    if (tag == VIRT_EMPTY_DICT) {
        if (borrowed) {
            while (pool->n_dicts > 0) {
                PyObject *cand = pool->empty_dicts[--pool->n_dicts];
                if (virt_dict_reusable(cand)) {
                    if (!_PyObject_GC_IS_TRACKED(cand)) {
                        _PyObject_GC_TRACK(cand);
                    }
                    obj = cand;
                    break;
                }
                Py_DECREF(cand);
            }
        }
        if (obj == NULL) {
            obj = PyDict_New();
            if (obj == NULL) {
                return NULL;
            }
        }

        kind = VIRT_KIND_DICT;
    }
    else {
        int k = (tag == VIRT_TUPLE1) ? 1 : 2;
        kind = (k == 1) ? VIRT_KIND_TUPLE1 : VIRT_KIND_TUPLE2;

        if (borrowed) {
            int *cnt = (k == 1) ? &pool->n_tuples1 : &pool->n_tuples2;
            PyObject **arr = (k == 1) ? pool->tuples1 : pool->tuples2;
            while (*cnt > 0) {
                PyObject *cand = arr[--(*cnt)];
                if (virt_obj_still_unique(cand)) {
                    if (((PyTupleObject *)cand)->ob_hash != -1) {
                        _PyTuple_RESET_HASH_CACHE(cand);
                    }
                    obj = cand;
                    break;
                }
                Py_DECREF(cand);
            }
        }

        if (obj == NULL) {
            obj = PyTuple_New(k);
            if (obj == NULL) {
                return NULL;
            }
        }

        for (int j = 0; j < k; j++) {
            PyObject *elem = PyStackRef_AsPyObjectBorrow(values[(*extra_idx_p)++]);
            PyTuple_SET_ITEM(obj, j, Py_NewRef(elem));
        }

        virt_finish_tuple(obj);
    }

    if (borrowed) {
        if (!virt_pool_active_push(pool, (ActiveVirt){frame, obj, kind})) {
            Py_DECREF(obj);
            PyErr_NoMemory();
            return NULL;
        }

        (*pushed_active_p)++;
    }

    return obj;
}


__attribute__((always_inline)) static inline void
virt_recycle_frame(VirtPool *pool, _PyInterpreterFrame *f)
{
    if (pool == NULL || virt_pool_active_empty(pool)) {
        return;
    }

    while (!virt_pool_active_empty(pool) && virt_pool_active_back(pool).frame == f) {
        ActiveVirt av = virt_pool_active_back(pool);
        virt_pool_active_pop(pool);
        PyObject *obj = av.obj;

        if (virt_obj_still_unique(obj)) {
            if (av.kind == VIRT_KIND_DICT) {
                if (
                    PyDict_GET_SIZE(obj) == 0 &&
                    (((PyDictObject *)obj)->_ma_watcher_tag & 0xff) == 0 &&
                    pool->n_dicts < VIRT_POOL_CAP
                ) {
                    virt_untrack_for_pool(obj);
                    pool->empty_dicts[pool->n_dicts++] = obj;
                    continue;
                }
            }
            else {
                int k = (av.kind == VIRT_KIND_TUPLE1) ? 1 : 2;
                int *cnt = (k == 1) ? &pool->n_tuples1 : &pool->n_tuples2;
                PyObject **arr = (k == 1) ? pool->tuples1 : pool->tuples2;

                if (*cnt < VIRT_POOL_CAP) {
                    virt_untrack_for_pool(obj);
                    PyObject *old0 = PyTuple_GET_ITEM(obj, 0);
                    PyTuple_SET_ITEM(obj, 0, Py_None);
                    PyObject *old1 = NULL;
                    if (k == 2) {
                        old1 = PyTuple_GET_ITEM(obj, 1);
                        PyTuple_SET_ITEM(obj, 1, Py_None);
                    }

                    arr[(*cnt)++] = obj;
                    Py_DECREF(old0);
                    if (old1 != NULL) {
                        Py_DECREF(old1);
                    }
                    continue;
                }
            }
        }

        Py_DECREF(obj);
    }
}
