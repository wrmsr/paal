// Per-thread scratch pool lifecycle for short-lived virtual dicts and tuples.

#include "py.h"

#include <stdlib.h>

#include "raii.h"
#include "virtpool.h"


// === === === //


static const char VIRT_POOL_CAP_NAME[] = "paal._rt.virt_pool";

_Thread_local VirtPool *tls_virt_pool RT_TLS_FAST = NULL;


static void
virt_pool_destroy(PyObject *cap)
{
    VirtPool *pool = (VirtPool *)PyCapsule_GetPointer(cap, VIRT_POOL_CAP_NAME);
    if (pool == NULL) {
        PyErr_Clear();
        return;
    }

    if (tls_virt_pool == pool) {
        tls_virt_pool = NULL;
    }

    for (int i = 0; i < pool->n_dicts; i++) {
        Py_DECREF(pool->empty_dicts[i]);
    }
    for (int i = 0; i < pool->n_tuples1; i++) {
        Py_DECREF(pool->tuples1[i]);
    }
    for (int i = 0; i < pool->n_tuples2; i++) {
        Py_DECREF(pool->tuples2[i]);
    }
    for (int i = 0; i < pool->n_active; i++) {
        Py_DECREF(pool->active_buf[i].obj);
    }
    for (size_t i = 0; i < pool->active_overflow.len; i++) {
        Py_DECREF(pool->active_overflow.data[i].obj);
    }

    active_virt_vec_free(&pool->active_overflow);
    free(pool);
}


VirtPool *
virt_pool_get_slow(PyThreadState *tstate)
{
    PyObject *tdict = PyThreadState_GetDict();
    if (tdict == NULL) {
        PyErr_Clear();
        return NULL;
    }

    PyObject *cap = PyDict_GetItemString(tdict, "_rt_virt_pool");
    if (cap != NULL && PyCapsule_IsValid(cap, VIRT_POOL_CAP_NAME)) {
        VirtPool *pool = (VirtPool *)PyCapsule_GetPointer(cap, VIRT_POOL_CAP_NAME);
        tls_virt_pool = pool;
        return pool;
    }

    VirtPool *pool = (VirtPool *)calloc(1, sizeof(VirtPool));
    if (pool == NULL) {
        return NULL;
    }

    pool->tstate = tstate;
    PYREF cap_ref = PyCapsule_New(pool, VIRT_POOL_CAP_NAME, virt_pool_destroy);
    if (!cap_ref) {
        free(pool);
        PyErr_Clear();
        return NULL;
    }

    if (PyDict_SetItemString(tdict, "_rt_virt_pool", cap_ref) < 0) {
        PyErr_Clear();
        return NULL;
    }

    tls_virt_pool = pool;
    return pool;
}


void
virt_rollback(VirtPool *pool, int pushed_active)
{
    if (pool == NULL) {
        return;
    }

    while (pushed_active-- > 0 && !virt_pool_active_empty(pool)) {
        PyObject *obj = virt_pool_active_back(pool).obj;
        virt_pool_active_pop(pool);
        Py_DECREF(obj);
    }
}
