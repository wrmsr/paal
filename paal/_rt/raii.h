#pragma once

#include "py.h"

#include "internal/pycore_lock.h"  // PyMutex_LockFlags, _Py_LOCK_DONT_DETACH


// === === === //


// Token-pasting helpers for anonymous scope guards.
#define RT_CAT_(a, b) a##b
#define RT_CAT(a, b) RT_CAT_(a, b)


// === Scoped owning PyObject * handle (__attribute__((cleanup))) ===


static inline void
pyref_cleanup(PyObject **p)
{
    Py_XDECREF(*p);
}

// Declare an owning PyObject * variable that automatically Py_XDECREF's on scope exit.
// Intended for setup, introspection, and cold C-API code paths; hot JIT entry/call paths manipulate raw
// `_PyStackRef` / `PyObject *` directly where tight instruction scheduling matters.
#define PYREF __attribute__((cleanup(pyref_cleanup))) PyObject *

// Transfer ownership out of a PYREF variable (nulls the variable so scope exit does not decref it).
static inline PyObject *
pyref_take(PyObject **p)
{
    PyObject *v = *p;
    *p = NULL;
    return v;
}

// Replace the owned pointer in a PYREF variable, releasing any prior reference.
static inline void
pyref_reset(PyObject **p, PyObject *owned)
{
    Py_XDECREF(*p);
    *p = owned;
}


// === Scoped mutex & lock guards (__attribute__((cleanup))) ===


typedef struct {
    PyMutex *m;
} PyMutexGuard;

static inline void
py_mutex_guard_cleanup(PyMutexGuard *g)
{
    if (g->m != NULL) {
        PyMutex_Unlock(g->m);
    }
}

static inline PyMutexGuard
py_mutex_guard_lock(PyMutex *m)
{
    PyMutex_Lock(m);
    return (PyMutexGuard){m};
}

static inline PyMutexGuard
py_mutex_guard_lock_no_detach(PyMutex *m)
{
    PyMutex_LockFlags(m, _Py_LOCK_DONT_DETACH);
    return (PyMutexGuard){m};
}

#define PY_MUTEX_GUARD(m) \
    __attribute__((cleanup(py_mutex_guard_cleanup), unused)) \
    PyMutexGuard RT_CAT(_rt_mg_, __COUNTER__) = py_mutex_guard_lock(m)

#define PY_MUTEX_NO_DETACH_GUARD(m) \
    __attribute__((cleanup(py_mutex_guard_cleanup), unused)) \
    PyMutexGuard RT_CAT(_rt_mndg_, __COUNTER__) = py_mutex_guard_lock_no_detach(m)


typedef struct {
    PyThread_type_lock lock;
} ThreadLockGuard;

static inline void
thread_lock_guard_cleanup(ThreadLockGuard *g)
{
    if (g->lock != NULL) {
        PyThread_release_lock(g->lock);
    }
}

static inline ThreadLockGuard
thread_lock_guard_acquire(PyThread_type_lock lock)
{
    PyThread_acquire_lock(lock, WAIT_LOCK);
    return (ThreadLockGuard){lock};
}

#define THREAD_LOCK_GUARD(l) \
    __attribute__((cleanup(thread_lock_guard_cleanup), unused)) \
    ThreadLockGuard RT_CAT(_rt_tlg_, __COUNTER__) = thread_lock_guard_acquire(l)
