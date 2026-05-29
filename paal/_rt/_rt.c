#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <stdbool.h>


typedef struct {
    int installed;
    PyInterpreterState *interp;
    _PyFrameEvalFunction previous_eval_frame;
} PaalRtState;


static PyObject *
paal_eval_frame(PyThreadState *tstate, struct _PyInterpreterFrame *frame, int throwflag)
{
    return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
}


static PaalRtState *
paal_rt_get_state(PyObject *module)
{
    PaalRtState *state = PyModule_GetState(module);
    if (state == NULL) {
        PyErr_SetString(PyExc_RuntimeError, "paal._rt module state is unavailable");
        return NULL;
    }

    return state;
}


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
    if (paal_rt_get_state(module) == NULL) {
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


static PyObject *
paal_rt_install(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == NULL) {
        return NULL;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyFrameEvalFunction current = _PyInterpreterState_GetEvalFrameFunc(interp);

    if (state->installed) {
        if (state->interp != interp || current != paal_eval_frame) {
            PyErr_SetString(PyExc_RuntimeError, "paal eval-frame hook state is inconsistent");
            return NULL;
        }

        Py_RETURN_NONE;
    }

    if (current != NULL && current != _PyEval_EvalFrameDefault) {
        PyErr_SetString(PyExc_RuntimeError, "another eval-frame hook is already installed");
        return NULL;
    }

    state->installed = 1;
    state->interp = interp;
    state->previous_eval_frame = current;
    _PyInterpreterState_SetEvalFrameFunc(interp, paal_eval_frame);

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_uninstall(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == NULL) {
        return NULL;
    }

    if (!state->installed) {
        Py_RETURN_NONE;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyFrameEvalFunction current = _PyInterpreterState_GetEvalFrameFunc(interp);

    if (state->interp != interp || current != paal_eval_frame) {
        PyErr_SetString(PyExc_RuntimeError, "paal eval-frame hook is not currently installed");
        return NULL;
    }

    _PyInterpreterState_SetEvalFrameFunc(
        interp,
        state->previous_eval_frame != NULL ? state->previous_eval_frame : _PyEval_EvalFrameDefault);

    state->installed = 0;
    state->interp = NULL;
    state->previous_eval_frame = NULL;

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_is_installed(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == NULL) {
        return NULL;
    }

    if (!state->installed) {
        Py_RETURN_FALSE;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    if (state->interp != interp) {
        Py_RETURN_FALSE;
    }

    if (_PyInterpreterState_GetEvalFrameFunc(interp) == paal_eval_frame) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


static PyMethodDef paal_rt_methods[] = {
    {
        "get_build_info",
        paal_rt_get_build_info,
        METH_NOARGS,
        PyDoc_STR("Return build and platform information for the paal runtime."),
    },
    {
        "install",
        paal_rt_install,
        METH_NOARGS,
        PyDoc_STR("Install the paal eval-frame hook."),
    },
    {
        "uninstall",
        paal_rt_uninstall,
        METH_NOARGS,
        PyDoc_STR("Uninstall the paal eval-frame hook."),
    },
    {
        "is_installed",
        paal_rt_is_installed,
        METH_NOARGS,
        PyDoc_STR("Return whether the paal eval-frame hook is installed."),
    },
    {NULL, NULL, 0, NULL},
};


static int
paal_rt_exec(PyObject *module)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == NULL) {
        return -1;
    }

    state->installed = 0;
    state->interp = NULL;
    state->previous_eval_frame = NULL;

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
