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
paal_helper_binary_op(PyThreadState *tstate, uint32_t oparg, PyObject *lhs, PyObject *rhs)
{
    (void)tstate;

    if (oparg > NB_OPARG_LAST) {
        PyErr_SetString(PyExc_SystemError, "BINARY_OP oparg is out of range");
        return nullptr;
    }

    return _PyEval_BinaryOps[oparg](lhs, rhs);
}


static PyObject *
paal_helper_compare_op(PyThreadState *tstate, uint32_t oparg, PyObject *lhs, PyObject *rhs)
{
    (void)tstate;

    uint32_t op = oparg >> 5;
    if (op > Py_GE) {
        PyErr_SetString(PyExc_SystemError, "COMPARE_OP oparg is out of range");
        return nullptr;
    }

    PyObject *res = PyObject_RichCompare(lhs, rhs, static_cast<int>(op));
    if (res == nullptr) {
        return nullptr;
    }

    if (oparg & 16) {
        int truth = PyObject_IsTrue(res);
        Py_DECREF(res);
        if (truth < 0) {
            return nullptr;
        }
        return Py_NewRef(truth ? Py_True : Py_False);
    }

    return res;
}


static PyObject *
paal_helper_to_bool(PyThreadState *tstate, PyObject *obj)
{
    (void)tstate;

    int truth = PyObject_IsTrue(obj);
    if (truth < 0) {
        return nullptr;
    }

    return Py_NewRef(truth ? Py_True : Py_False);
}


static PyObject *
paal_helper_load_small_int(PyThreadState *tstate, uint32_t oparg)
{
    (void)tstate;

    // The interpreter reads the immortal small-int table directly; PyLong_FromLong returns the same cached objects.
    return PyLong_FromLong(static_cast<long>(oparg));
}


// Steals value, even on failure.
static int
paal_helper_store_fast_steal(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index, PyObject *value)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= static_cast<uint32_t>(code->co_nlocalsplus)) {
        Py_DECREF(value);
        PyErr_SetString(PyExc_IndexError, "local index is out of range");
        return -1;
    }

    _PyStackRef *locals = _PyFrame_GetLocalsArray(frame);
    _PyStackRef tmp = locals[index];
    locals[index] = PyStackRef_FromPyObjectSteal(value);
    PyStackRef_XCLOSE(tmp);
    return 0;
}


// The interpreter's _CHECK_PERIODIC, run on backward jumps so hot loops stay interruptible.
static int
paal_helper_check_periodic(PyThreadState *tstate)
{
#ifdef Py_GIL_DISABLED
    _Py_qsbr_quiescent_state(((_PyThreadStateImpl *)tstate)->qsbr);
#endif
    if (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) {
        return _Py_HandlePending(tstate);
    }
    return 0;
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
        ) < 0 ||
        paal_rt_set_helper_addr(dict, "binary_op", reinterpret_cast<uintptr_t>(paal_helper_binary_op)) < 0 ||
        paal_rt_set_helper_addr(dict, "compare_op", reinterpret_cast<uintptr_t>(paal_helper_compare_op)) < 0 ||
        paal_rt_set_helper_addr(dict, "to_bool", reinterpret_cast<uintptr_t>(paal_helper_to_bool)) < 0 ||
        paal_rt_set_helper_addr(dict, "load_small_int", reinterpret_cast<uintptr_t>(paal_helper_load_small_int)) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "store_fast_steal",
            reinterpret_cast<uintptr_t>(paal_helper_store_fast_steal)
        ) < 0 ||
        paal_rt_set_helper_addr(dict, "check_periodic", reinterpret_cast<uintptr_t>(paal_helper_check_periodic)) < 0 ||
        // Immortal singletons, exposed so generated code can compare by identity.
        paal_rt_set_helper_addr(dict, "py_none", reinterpret_cast<uintptr_t>(Py_None)) < 0 ||
        paal_rt_set_helper_addr(dict, "py_true", reinterpret_cast<uintptr_t>(Py_True)) < 0 ||
        paal_rt_set_helper_addr(dict, "py_false", reinterpret_cast<uintptr_t>(Py_False)) < 0
    ) {
        Py_DECREF(dict);
        return nullptr;
    }

    return dict;
}
