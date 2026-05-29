#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <stdbool.h>


typedef struct {
    int reserved;
} PaalRtState;


static const char *
paal_rt_platform(void)
{
#if defined(__APPLE__) && defined(__MACH__)
    return "darwin";
#elif defined(__linux__)
    return "linux";
#else
    return "unknown";
#endif
}


static const char *
paal_rt_machine(void)
{
#if defined(__aarch64__) || defined(_M_ARM64)
    return "arm64";
#elif defined(__x86_64__) || defined(_M_X64)
    return "amd64";
#else
    return "unknown";
#endif
}


static bool
paal_rt_supports_execmem(void)
{
#if (defined(__APPLE__) && defined(__MACH__) && (defined(__aarch64__) || defined(_M_ARM64))) || \
        (defined(__linux__) && defined(__aarch64__))
    return true;
#else
    return false;
#endif
}


static PyObject *
paal_rt_get_build_info(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (PyModule_GetState(module) == NULL) {
        return NULL;
    }

#ifdef Py_GIL_DISABLED
    const int py_gil_disabled = 1;
#else
    const int py_gil_disabled = 0;
#endif

    return Py_BuildValue(
        "{s:s,s:s,s:O,s:s,s:s,s:O,s:s}",
        "python_version", Py_GetVersion(),
        "python_platform", Py_GetPlatform(),
        "py_gil_disabled", py_gil_disabled ? Py_True : Py_False,
        "platform", paal_rt_platform(),
        "machine", paal_rt_machine(),
        "supports_execmem", paal_rt_supports_execmem() ? Py_True : Py_False,
        "internal_api", "cpython-3.14");
}


static PyMethodDef paal_rt_methods[] = {
    {
        "get_build_info",
        paal_rt_get_build_info,
        METH_NOARGS,
        PyDoc_STR("Return build and platform information for the paal runtime."),
    },
    {NULL, NULL, 0, NULL},
};


static int
paal_rt_exec(PyObject *module)
{
    if (PyModule_GetState(module) == NULL) {
        return -1;
    }

    return 0;
}


static PyModuleDef_Slot paal_rt_slots[] = {
    {Py_mod_exec, paal_rt_exec},
    {Py_mod_multiple_interpreters, Py_MOD_MULTIPLE_INTERPRETERS_SUPPORTED},
    {Py_mod_gil, Py_MOD_GIL_NOT_USED},
    {0, NULL},
};


static struct PyModuleDef paal_rt_module = {
    PyModuleDef_HEAD_INIT,
    .m_name = "paal._rt._rt",
    .m_doc = "Internal native runtime for paal.",
    .m_size = sizeof(PaalRtState),
    .m_methods = paal_rt_methods,
    .m_slots = paal_rt_slots,
};


PyMODINIT_FUNC
PyInit__rt(void)
{
    return PyModuleDef_Init(&paal_rt_module);
}
