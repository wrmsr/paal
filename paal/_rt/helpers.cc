#include <unistd.h>

#include "helpers.hh"
#include "python.hh"
#include "rt.hh"


static uint64_t
paal_helper_return_42()
{
    return 42;
}


static void
paal_helper_incref(PyObject *obj)
{
    Py_INCREF(obj);
}


static void
paal_helper_decref(PyObject *obj)
{
    Py_DECREF(obj);
}


static PyObject *
paal_helper_binary_add(PyThreadState *tstate, PyObject *lhs, PyObject *rhs)
{
    (void)tstate;
    return PyNumber_Add(lhs, rhs);
}


static PyObject *
paal_helper_load_fast_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= static_cast<uint32_t>(code->co_nlocalsplus)) {
        PyErr_SetString(PyExc_IndexError, "local index is out of range");
        return nullptr;
    }

    _PyStackRef ref = _PyFrame_GetLocalsArray(frame)[index];
    if (PyStackRef_IsNull(ref)) {
        PyErr_SetString(PyExc_UnboundLocalError, "local is unbound");
        return nullptr;
    }

    PyObject *obj = PyStackRef_AsPyObjectBorrow(ref);
    return Py_NewRef(obj);
}


static PyObject *
paal_helper_load_const_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= static_cast<uint32_t>(PyTuple_GET_SIZE(code->co_consts))) {
        PyErr_SetString(PyExc_IndexError, "const index is out of range");
        return nullptr;
    }

    PyObject *obj = PyTuple_GET_ITEM(code->co_consts, index);
    return Py_NewRef(obj);
}


static PyObject *
paal_helper_code_state_matches_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, void *code_state_ptr)
{
    (void)tstate;
    if (code_state_ptr == nullptr) {
        Py_RETURN_FALSE;
    }

    PaalCodeState *code_state = static_cast<PaalCodeState *>(code_state_ptr);
    if (code_state->code == _PyFrame_GetCode(frame)) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


static int
paal_rt_set_helper_addr(PyObject *dict, const char *name, uintptr_t addr)
{
    PyObject *value = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
    if (value == nullptr) {
        return -1;
    }

    int result = PyDict_SetItemString(dict, name, value);
    Py_DECREF(value);
    return result;
}


PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }

    PyObject *dict = PyDict_New();
    if (dict == nullptr) {
        return nullptr;
    }

    if (
        paal_rt_set_helper_addr(dict, "return_42", reinterpret_cast<uintptr_t>(paal_helper_return_42)) < 0 ||
        paal_rt_set_helper_addr(dict, "incref", reinterpret_cast<uintptr_t>(paal_helper_incref)) < 0 ||
        paal_rt_set_helper_addr(dict, "decref", reinterpret_cast<uintptr_t>(paal_helper_decref)) < 0 ||
        paal_rt_set_helper_addr(dict, "binary_add", reinterpret_cast<uintptr_t>(paal_helper_binary_add)) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "load_fast_newref",
            reinterpret_cast<uintptr_t>(paal_helper_load_fast_newref)
        ) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "load_const_newref",
            reinterpret_cast<uintptr_t>(paal_helper_load_const_newref)
        ) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "code_state_matches_frame",
            reinterpret_cast<uintptr_t>(paal_helper_code_state_matches_frame)
        ) < 0
    ) {
        Py_DECREF(dict);
        return nullptr;
    }

    return dict;
}
