// Per-thread scratch pool lifecycle for short-lived virtual dicts and tuples.

#include "python.hh"

#include <new>

#include "raii.hh"
#include "virtpool.hh"


namespace rt {


static const char VIRT_POOL_CAP_NAME[] = "paal._rt.virt_pool";

constinit thread_local VirtPool *tls_virt_pool RT_TLS_FAST = nullptr;


static void
virt_pool_destroy(PyObject *cap)
{
    VirtPool *pool = static_cast<VirtPool *>(PyCapsule_GetPointer(cap, VIRT_POOL_CAP_NAME));
    if (pool == nullptr) {
        PyErr_Clear();
        return;
    }
    if (tls_virt_pool == pool) {
        tls_virt_pool = nullptr;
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


VirtPool *
virt_pool_get_slow(PyThreadState *tstate)
{
    PyObject *tdict = PyThreadState_GetDict();
    if (tdict == nullptr) {
        PyErr_Clear();
        return nullptr;
    }
    PyObject *cap = PyDict_GetItemString(tdict, "_rt_virt_pool");
    if (cap != nullptr && PyCapsule_IsValid(cap, VIRT_POOL_CAP_NAME)) {
        VirtPool *pool = static_cast<VirtPool *>(PyCapsule_GetPointer(cap, VIRT_POOL_CAP_NAME));
        tls_virt_pool = pool;
        return pool;
    }
    VirtPool *pool = new (std::nothrow) VirtPool{};
    if (pool == nullptr) {
        return nullptr;
    }
    pool->tstate = tstate;
    PyRef cap_ref = PyRef::steal(PyCapsule_New(pool, VIRT_POOL_CAP_NAME, virt_pool_destroy));
    if (!cap_ref) {
        delete pool;
        PyErr_Clear();
        return nullptr;
    }
    if (PyDict_SetItemString(tdict, "_rt_virt_pool", cap_ref.get()) < 0) {
        PyErr_Clear();
        return nullptr;
    }
    tls_virt_pool = pool;
    return pool;
}


void
virt_rollback(VirtPool *pool, int pushed_active)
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


}  // namespace rt
