#include <unistd.h>

#include "helpers.hh"
#include "python.hh"
#include "rt.hh"

#include "internal/pycore_ceval.h"     // _PyEval_BinaryOps
#include "internal/pycore_long.h"      // _PyLong_SMALL_INTS, _PY_NSMALLNEGINTS
#include "internal/pycore_stackref.h"  // _PyStackRef and its ops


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


//
// Baseline-tier primitives. The JIT owns the operand stack (loads/stores against frame->localsplus in its own IR) and
// the control flow; these are the small, fixed set of leaves it calls: the _PyStackRef refcount/tag ops (too hairy to
// inline as IR under free-threaded biased refcounting), localsplus/stackpointer access, and a couple of value leaves.
// _PyStackRef is a one-word struct, so it is passed/returned in a register - ABI-compatible with the JIT treating it
// as a 64-bit value.
//


static _PyStackRef
paal_sr_dup(_PyStackRef ref)
{
    return PyStackRef_DUP(ref);
}


static _PyStackRef
paal_sr_borrow(_PyStackRef ref)
{
    return PyStackRef_Borrow(ref);
}


static _PyStackRef
paal_sr_new(PyObject *obj)
{
    return PyStackRef_FromPyObjectNew(obj);
}


static _PyStackRef
paal_sr_steal(PyObject *obj)
{
    return PyStackRef_FromPyObjectSteal(obj);
}


static void
paal_sr_close(_PyStackRef ref)
{
    PyStackRef_CLOSE(ref);
}


static PyObject *
paal_sr_as_object_borrow(_PyStackRef ref)
{
    return PyStackRef_AsPyObjectBorrow(ref);
}


static PyObject *
paal_sr_as_object_steal(_PyStackRef ref)
{
    return PyStackRef_AsPyObjectSteal(ref);
}


static int
paal_sr_is_null(_PyStackRef ref)
{
    return PyStackRef_IsNull(ref);
}


static _PyStackRef *
paal_localsplus(_PyInterpreterFrame *frame)
{
    return _PyFrame_GetLocalsArray(frame);
}


static void
paal_set_stacktop(_PyInterpreterFrame *frame, int64_t n)
{
    _PyFrame_SetStackPointer(frame, _PyFrame_GetLocalsArray(frame) + n);
}


static PyObject *
paal_frame_const(_PyInterpreterFrame *frame, uint32_t index)
{
    PyCodeObject *code = _PyFrame_GetCode(frame);
    return PyTuple_GET_ITEM(code->co_consts, index);  // borrowed
}


static _PyStackRef
paal_small_int(uint32_t oparg)
{
    PyObject *obj = (PyObject *)&_PyLong_SMALL_INTS[_PY_NSMALLNEGINTS + oparg];
    return PyStackRef_FromPyObjectImmortal(obj);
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
        ) < 0 ||

        paal_rt_set_helper_addr(dict, "paal_sr_dup", reinterpret_cast<uintptr_t>(paal_sr_dup)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_borrow", reinterpret_cast<uintptr_t>(paal_sr_borrow)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_new", reinterpret_cast<uintptr_t>(paal_sr_new)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_steal", reinterpret_cast<uintptr_t>(paal_sr_steal)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_close", reinterpret_cast<uintptr_t>(paal_sr_close)) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "paal_sr_as_object_borrow",
            reinterpret_cast<uintptr_t>(paal_sr_as_object_borrow)
        ) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "paal_sr_as_object_steal",
            reinterpret_cast<uintptr_t>(paal_sr_as_object_steal)
        ) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_sr_is_null", reinterpret_cast<uintptr_t>(paal_sr_is_null)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_localsplus", reinterpret_cast<uintptr_t>(paal_localsplus)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_set_stacktop", reinterpret_cast<uintptr_t>(paal_set_stacktop)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_frame_const", reinterpret_cast<uintptr_t>(paal_frame_const)) < 0 ||
        paal_rt_set_helper_addr(dict, "paal_small_int", reinterpret_cast<uintptr_t>(paal_small_int)) < 0 ||
        paal_rt_set_helper_addr(dict, "_PyEval_BinaryOps", reinterpret_cast<uintptr_t>(_PyEval_BinaryOps)) < 0
    ) {
        Py_DECREF(dict);
        return nullptr;
    }

    return dict;
}
