#pragma once

// Per-thread scratch pool for short-lived VirtualEmptyDict / VirtualTuple(1..2) objects materialized into lazily
// pushed spliced callee frames (`hir_push_callee`) and direct `*args` / `**kwargs` frames (`call_py`).
// Attached to `tstate->dict` via a `PyCapsule` so thread exit and interpreter shutdown release every pooled object
// cleanly while the thread is still attached.

#include <stdint.h>

#include <new>
#include <vector>

#include "python.hh"
#include "rt.hh"

#include "internal/pycore_tuple.h"  // _PyTuple_RESET_HASH_CACHE


namespace rt {


inline constexpr uintptr_t VIRT_EMPTY_DICT = 4;
inline constexpr uintptr_t VIRT_TUPLE1 = 8;
inline constexpr uintptr_t VIRT_TUPLE2 = 12;
inline constexpr int VIRT_POOL_CAP = 8;
inline constexpr int VIRT_ACTIVE_INLINE = 64;
inline constexpr uint8_t VIRT_KIND_DICT = 0;
inline constexpr uint8_t VIRT_KIND_TUPLE1 = 1;
inline constexpr uint8_t VIRT_KIND_TUPLE2 = 2;


struct ActiveVirt {
    _PyInterpreterFrame *frame;
    PyObject *obj;
    uint8_t kind;
};


struct VirtPool {
    PyThreadState *tstate;
    PyObject *empty_dicts[VIRT_POOL_CAP];
    PyObject *tuples1[VIRT_POOL_CAP];
    PyObject *tuples2[VIRT_POOL_CAP];
    int n_dicts;
    int n_tuples1;
    int n_tuples2;
    int n_active;
    ActiveVirt active_buf[VIRT_ACTIVE_INLINE];
    std::vector<ActiveVirt> active_overflow;

    [[nodiscard]] bool active_empty() const
    {
        return n_active == 0 && active_overflow.empty();
    }

    [[nodiscard]] const ActiveVirt &active_back() const
    {
        return active_overflow.empty() ? active_buf[n_active - 1] : active_overflow.back();
    }

    [[nodiscard]] bool active_push(ActiveVirt av) noexcept
    {
        if (n_active < VIRT_ACTIVE_INLINE && active_overflow.empty()) {
            active_buf[n_active++] = av;
            return true;
        }
        try {
            active_overflow.push_back(av);
            return true;
        }
        catch (const std::bad_alloc &) {
            return false;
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


extern constinit thread_local VirtPool *tls_virt_pool RT_TLS_FAST;

VirtPool *
virt_pool_get_slow(PyThreadState *tstate);

void
virt_rollback(VirtPool *pool, int pushed_active);


__attribute__((always_inline)) inline VirtPool *
virt_pool_get(PyThreadState *tstate)
{
    VirtPool *pool = tls_virt_pool;
    if (pool != nullptr && pool->tstate == tstate) {
        return pool;
    }
    return virt_pool_get_slow(tstate);
}


__attribute__((always_inline)) inline PyObject *
virt_take_empty_dict(PyThreadState *tstate, VirtPool *&pool)
{
    if (pool == nullptr) {
        pool = virt_pool_get(tstate);
    }
    if (pool != nullptr && pool->n_dicts > 0) {
        return pool->empty_dicts[--pool->n_dicts];
    }
    return PyDict_New();
}


__attribute__((always_inline)) inline PyObject *
virt_take_tuple(PyThreadState *tstate, VirtPool *&pool, Py_ssize_t n)
{
    if (n == 1 || n == 2) {
        if (pool == nullptr) {
            pool = virt_pool_get(tstate);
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


inline bool
is_virt_tag(_PyStackRef v)
{
    uintptr_t b = v.bits;
    return b == VIRT_EMPTY_DICT || b == VIRT_TUPLE1 || b == VIRT_TUPLE2;
}


__attribute__((always_inline)) inline PyObject *
virt_alloc(
    PyThreadState *tstate,
    VirtPool *&pool,
    _PyInterpreterFrame *frame,
    _PyStackRef *values,
    int &extra_idx,
    uintptr_t tag,
    bool borrowed,
    int &pushed_active
) {
    if (borrowed && pool == nullptr) {
        pool = virt_pool_get(tstate);
        if (pool == nullptr) {
            if (!PyErr_Occurred()) {
                PyErr_NoMemory();
            }
            return nullptr;
        }
    }
    PyObject *obj = nullptr;
    uint8_t kind = VIRT_KIND_DICT;
    if (tag == VIRT_EMPTY_DICT) {
        if (borrowed && pool->n_dicts > 0) {
            obj = pool->empty_dicts[--pool->n_dicts];
        }
        else {
            obj = PyDict_New();
            if (obj == nullptr) {
                return nullptr;
            }
        }
        kind = VIRT_KIND_DICT;
    }
    else {
        int k = (tag == VIRT_TUPLE1) ? 1 : 2;
        kind = (k == 1) ? VIRT_KIND_TUPLE1 : VIRT_KIND_TUPLE2;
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
        if (!pool->active_push(ActiveVirt{frame, obj, kind})) {
            Py_DECREF(obj);
            PyErr_NoMemory();
            return nullptr;
        }
        pushed_active++;
    }
    return obj;
}


__attribute__((always_inline)) inline void
virt_recycle_frame(VirtPool *pool, _PyInterpreterFrame *f)
{
    if (pool == nullptr || pool->active_empty()) {
        return;
    }
    while (!pool->active_empty() && pool->active_back().frame == f) {
        ActiveVirt av = pool->active_back();
        pool->active_pop();
        PyObject *obj = av.obj;
        if (
            _Py_IsOwnedByCurrentThread(obj) &&
            obj->ob_ref_local == 1 &&
            _Py_atomic_load_ssize_relaxed(&obj->ob_ref_shared) == 0
        ) {
            if (av.kind == VIRT_KIND_DICT) {
                if (PyDict_GET_SIZE(obj) == 0 && pool->n_dicts < VIRT_POOL_CAP) {
                    pool->empty_dicts[pool->n_dicts++] = obj;
                    continue;
                }
            }
            else {
                int k = (av.kind == VIRT_KIND_TUPLE1) ? 1 : 2;
                int &cnt = (k == 1) ? pool->n_tuples1 : pool->n_tuples2;
                PyObject **arr = (k == 1) ? pool->tuples1 : pool->tuples2;
                if (cnt < VIRT_POOL_CAP) {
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


}  // namespace rt
