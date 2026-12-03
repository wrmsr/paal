// Per-thread scratch pool lifecycle for short-lived virtual dicts and tuples.

#include "python.hh"

#include <new>

#include "raii.hh"
#include "virtpool.hh"


static const char PAAL_VIRT_POOL_CAP_NAME[] = "paal._rt.virt_pool";

constinit thread_local PaalVirtPool *paal_tls_virt_pool PAAL_TLS_FAST = nullptr;


static void
paal_virt_pool_destroy(PyObject *cap)
{
    PaalVirtPool *pool = static_cast<PaalVirtPool *>(PyCapsule_GetPointer(cap, PAAL_VIRT_POOL_CAP_NAME));
    if (pool == nullptr) {
        PyErr_Clear();
        return;
    }
    if (paal_tls_virt_pool == pool) {
        paal_tls_virt_pool = nullptr;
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
    for (const auto &av : pool->active_overflow) {
        Py_DECREF(av.obj);
    }
    delete pool;
}


PaalVirtPool *
paal_virt_pool_get_slow(PyThreadState *tstate)
{
    PyObject *tdict = PyThreadState_GetDict();
    if (tdict == nullptr) {
        return nullptr;
    }
    PyObject *cap = PyDict_GetItemString(tdict, "_paal_virt_pool");
    if (cap != nullptr && PyCapsule_IsValid(cap, PAAL_VIRT_POOL_CAP_NAME)) {
        PaalVirtPool *pool = static_cast<PaalVirtPool *>(PyCapsule_GetPointer(cap, PAAL_VIRT_POOL_CAP_NAME));
        paal_tls_virt_pool = pool;
        return pool;
    }
    PaalVirtPool *pool = new (std::nothrow) PaalVirtPool{};
    if (pool == nullptr) {
        return nullptr;
    }
    pool->tstate = tstate;
    paal::PyRef cap_ref = paal::PyRef::steal(PyCapsule_New(pool, PAAL_VIRT_POOL_CAP_NAME, paal_virt_pool_destroy));
    if (!cap_ref) {
        delete pool;
        PyErr_Clear();
        return nullptr;
    }
    if (PyDict_SetItemString(tdict, "_paal_virt_pool", cap_ref.get()) < 0) {
        PyErr_Clear();
        return nullptr;
    }
    paal_tls_virt_pool = pool;
    return pool;
}


void
paal_virt_rollback(PaalVirtPool *pool, int pushed_active)
{
    if (pool == nullptr) {
        return;
    }
    while (pushed_active-- > 0 && !pool->active_empty()) {
        PyObject *obj = pool->active_back().obj;
        pool->active_pop();
        Py_DECREF(obj);
    }
}
