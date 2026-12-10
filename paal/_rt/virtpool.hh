#pragma once

// Per-thread scratch pool for short-lived VirtualEmptyDict / VirtualTuple(1..2) objects materialized into lazily
// pushed spliced callee frames (`paal_hir_push_callee`) and direct `*args` / `**kwargs` frames (`paal_rt_call_py`).
// Attached to `tstate->dict` via a `PyCapsule` so thread exit and interpreter shutdown release every pooled object
// cleanly while the thread is still attached.

#include <stdint.h>

#include <vector>

#include "python.hh"
#include "rt.hh"

#include "internal/pycore_tuple.h"  // _PyTuple_RESET_HASH_CACHE

#pragma GCC visibility push(hidden)


static constexpr uintptr_t PAAL_VIRT_EMPTY_DICT = 4;
static constexpr uintptr_t PAAL_VIRT_TUPLE1 = 8;
static constexpr uintptr_t PAAL_VIRT_TUPLE2 = 12;
static constexpr int PAAL_VIRT_POOL_CAP = 8;
static constexpr int PAAL_VIRT_ACTIVE_INLINE = 64;
static constexpr uint8_t PAAL_VIRT_KIND_DICT = 0;
static constexpr uint8_t PAAL_VIRT_KIND_TUPLE1 = 1;
static constexpr uint8_t PAAL_VIRT_KIND_TUPLE2 = 2;


struct PaalActiveVirt {
    _PyInterpreterFrame *frame;
    PyObject *obj;
    uint8_t kind;
};


struct PaalVirtPool {
    PyThreadState *tstate;
    PyObject *empty_dicts[PAAL_VIRT_POOL_CAP];
    PyObject *tuples1[PAAL_VIRT_POOL_CAP];
    PyObject *tuples2[PAAL_VIRT_POOL_CAP];
    int n_dicts;
    int n_tuples1;
    int n_tuples2;
    int n_active;
    PaalActiveVirt active_buf[PAAL_VIRT_ACTIVE_INLINE];
    std::vector<PaalActiveVirt> active_overflow;

    [[nodiscard]] bool active_empty() const
    {
        return n_active == 0 && active_overflow.empty();
    }

    [[nodiscard]] const PaalActiveVirt &active_back() const
    {
        return active_overflow.empty() ? active_buf[n_active - 1] : active_overflow.back();
    }

    void active_push(PaalActiveVirt av)
    {
        if (n_active < PAAL_VIRT_ACTIVE_INLINE && active_overflow.empty()) {
            active_buf[n_active++] = av;
        }
        else {
            active_overflow.push_back(av);
        }
    }

    void active_pop()
    {
        if (!active_overflow.empty()) {
            active_overflow.pop_back();
        }
        else {
            n_active--;
        }
    }
};


extern constinit thread_local PaalVirtPool *paal_tls_virt_pool PAAL_TLS_FAST;

PaalVirtPool *
paal_virt_pool_get_slow(PyThreadState *tstate);

void
paal_virt_rollback(PaalVirtPool *pool, int pushed_active);


__attribute__((always_inline)) static inline PaalVirtPool *
paal_virt_pool_get(PyThreadState *tstate)
{
    PaalVirtPool *pool = paal_tls_virt_pool;
    if (pool != nullptr && pool->tstate == tstate) {
        return pool;
    }
    return paal_virt_pool_get_slow(tstate);
}


__attribute__((always_inline)) static inline PyObject *
paal_virt_take_empty_dict(PyThreadState *tstate, PaalVirtPool *&pool)
{
    if (pool == nullptr) {
        pool = paal_virt_pool_get(tstate);
    }
    if (pool != nullptr && pool->n_dicts > 0) {
        return pool->empty_dicts[--pool->n_dicts];
    }
    return PyDict_New();
}


__attribute__((always_inline)) static inline PyObject *
paal_virt_take_tuple(PyThreadState *tstate, PaalVirtPool *&pool, Py_ssize_t n)
{
    if (n == 1 || n == 2) {
        if (pool == nullptr) {
            pool = paal_virt_pool_get(tstate);
        }
        if (pool != nullptr) {
            int &cnt = (n == 1) ? pool->n_tuples1 : pool->n_tuples2;
            PyObject **arr = (n == 1) ? pool->tuples1 : pool->tuples2;
            if (cnt > 0) {
                PyObject *obj = arr[--cnt];
                if (reinterpret_cast<PyTupleObject *>(obj)->ob_hash != -1) {
                    _PyTuple_RESET_HASH_CACHE(obj);
                }
                return obj;
            }
        }
    }
    return PyTuple_New(n);
}


static inline bool
paal_is_virt_tag(_PyStackRef v)
{
    uintptr_t b = v.bits;
    return b == PAAL_VIRT_EMPTY_DICT || b == PAAL_VIRT_TUPLE1 || b == PAAL_VIRT_TUPLE2;
}


__attribute__((always_inline)) static inline PyObject *
paal_virt_alloc(
    PyThreadState *tstate,
    PaalVirtPool *&pool,
    _PyInterpreterFrame *frame,
    _PyStackRef *values,
    int &extra_idx,
    uintptr_t tag,
    bool borrowed,
    int &pushed_active
) {
    if (borrowed && pool == nullptr) {
        pool = paal_virt_pool_get(tstate);
        if (pool == nullptr) {
            if (!PyErr_Occurred()) {
                PyErr_NoMemory();
            }
            return nullptr;
        }
    }
    PyObject *obj = nullptr;
    uint8_t kind = PAAL_VIRT_KIND_DICT;
    if (tag == PAAL_VIRT_EMPTY_DICT) {
        if (borrowed && pool->n_dicts > 0) {
            obj = pool->empty_dicts[--pool->n_dicts];
        }
        else {
            obj = PyDict_New();
            if (obj == nullptr) {
                return nullptr;
            }
        }
        kind = PAAL_VIRT_KIND_DICT;
    }
    else {
        int k = (tag == PAAL_VIRT_TUPLE1) ? 1 : 2;
        kind = (k == 1) ? PAAL_VIRT_KIND_TUPLE1 : PAAL_VIRT_KIND_TUPLE2;
        if (borrowed) {
            int &cnt = (k == 1) ? pool->n_tuples1 : pool->n_tuples2;
            PyObject **arr = (k == 1) ? pool->tuples1 : pool->tuples2;
            if (cnt > 0) {
                obj = arr[--cnt];
                if (reinterpret_cast<PyTupleObject *>(obj)->ob_hash != -1) {
                    _PyTuple_RESET_HASH_CACHE(obj);
                }
            }
        }
        if (obj == nullptr) {
            obj = PyTuple_New(k);
            if (obj == nullptr) {
                return nullptr;
            }
        }
        for (int j = 0; j < k; j++) {
            PyObject *elem = PyStackRef_AsPyObjectBorrow(values[extra_idx++]);
            PyTuple_SET_ITEM(obj, j, Py_NewRef(elem));
        }
    }
    if (borrowed) {
        pool->active_push(PaalActiveVirt{frame, obj, kind});
        pushed_active++;
    }
    return obj;
}


__attribute__((always_inline)) static inline void
paal_virt_recycle_frame(PaalVirtPool *pool, _PyInterpreterFrame *f)
{
    if (pool == nullptr || pool->active_empty()) {
        return;
    }
    while (!pool->active_empty() && pool->active_back().frame == f) {
        PaalActiveVirt av = pool->active_back();
        pool->active_pop();
        PyObject *obj = av.obj;
        if (
            _Py_IsOwnedByCurrentThread(obj) &&
            obj->ob_ref_local == 1 &&
            _Py_atomic_load_ssize_relaxed(&obj->ob_ref_shared) == 0
        ) {
            if (av.kind == PAAL_VIRT_KIND_DICT) {
                if (PyDict_GET_SIZE(obj) == 0 && pool->n_dicts < PAAL_VIRT_POOL_CAP) {
                    pool->empty_dicts[pool->n_dicts++] = obj;
                    continue;
                }
            }
            else {
                int k = (av.kind == PAAL_VIRT_KIND_TUPLE1) ? 1 : 2;
                int &cnt = (k == 1) ? pool->n_tuples1 : pool->n_tuples2;
                PyObject **arr = (k == 1) ? pool->tuples1 : pool->tuples2;
                if (cnt < PAAL_VIRT_POOL_CAP) {
                    PyObject *old0 = PyTuple_GET_ITEM(obj, 0);
                    PyTuple_SET_ITEM(obj, 0, Py_None);
                    PyObject *old1 = nullptr;
                    if (k == 2) {
                        old1 = PyTuple_GET_ITEM(obj, 1);
                        PyTuple_SET_ITEM(obj, 1, Py_None);
                    }
                    arr[cnt++] = obj;
                    Py_DECREF(old0);
                    if (old1 != nullptr) {
                        Py_DECREF(old1);
                    }
                    continue;
                }
            }
        }
        Py_DECREF(obj);
    }
}

#pragma GCC visibility pop
