"""
End-to-end test compiling & pure-Python linking a real free-threaded (`Py_MOD_GIL_NOT_USED`) CPython C extension
against the running interpreter's `<Python.h>`, importing it into a fresh interpreter subprocess, and exercising:
- Multi-phase initialization (`PyModuleDef_Init`, `Py_mod_exec`, `Py_mod_gil`)
- Custom `PyTypeObject` with designated initializers & `_Atomic` struct members
- Inline `Py_INCREF` / `Py_DECREF` (including CPython 3.15t `_Py_ThreadId()` via `%fs:0` and cross-thread refcounting)
- Real exceptions (`PyErr_SetString`), list iteration, tuple construction, and 4-thread free-threaded concurrency
"""
import os
import platform
import subprocess
import sys
import sysconfig

import pytest

from ....utils import dataclasses as dc
from ..configs import CompileConfig
from ..configs import CrtMode
from ..configs import LinkConfig
from ..configs import OutputKind
from ..configs import load_platform_bundle
from ..configs import save_platform_bundle
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..link import LinkInput
from ..probe import HostToolchainProber


_IS_LINUX_AMD64 = getattr(sys, 'platform') == 'linux' and platform.machine() in ('x86_64', 'amd64')


_CPYTHON_EXT_SRC = r"""
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdatomic.h>

typedef struct {
    PyObject_HEAD
    _Atomic long value;
} CounterObject;

static PyObject *counter_new(PyTypeObject *type, PyObject *args, PyObject *kwds) {
    long init = 0;
    if (!PyArg_ParseTuple(args, "|l", &init)) {
        return NULL;
    }
    CounterObject *self = (CounterObject *)type->tp_alloc(type, 0);
    if (self != NULL) {
        atomic_store(&self->value, init);
    }
    return (PyObject *)self;
}

static PyObject *counter_add(PyObject *obj, PyObject *args) {
    CounterObject *self = (CounterObject *)obj;
    long delta = 1;
    if (!PyArg_ParseTuple(args, "|l", &delta)) {
        return NULL;
    }
    long old = atomic_fetch_add(&self->value, delta);
    return PyLong_FromLong(old + delta);
}

static PyObject *counter_get(PyObject *obj, PyObject *Py_UNUSED(ignored)) {
    CounterObject *self = (CounterObject *)obj;
    return PyLong_FromLong(atomic_load(&self->value));
}

static PyMethodDef counter_methods[] = {
    {"add", counter_add, METH_VARARGS, "atomically add delta"},
    {"get", counter_get, METH_NOARGS, "read counter"},
    {NULL, NULL, 0, NULL}
};

static PyTypeObject CounterType = {
    .ob_base = PyVarObject_HEAD_INIT(NULL, 0)
    .tp_name = "paal_xc_ext.Counter",
    .tp_basicsize = sizeof(CounterObject),
    .tp_itemsize = 0,
    .tp_flags = Py_TPFLAGS_DEFAULT,
    .tp_new = counter_new,
    .tp_methods = counter_methods,
};

static PyObject *ext_make_pair(PyObject *self, PyObject *args) {
    PyObject *a, *b;
    if (!PyArg_ParseTuple(args, "OO", &a, &b)) {
        return NULL;
    }
    Py_INCREF(a);
    Py_INCREF(b);
    PyObject *tup = PyTuple_New(2);
    if (!tup) {
        Py_DECREF(a);
        Py_DECREF(b);
        return NULL;
    }
    PyTuple_SetItem(tup, 0, a);
    PyTuple_SetItem(tup, 1, b);
    return tup;
}

static PyObject *ext_bounce_ref(PyObject *self, PyObject *args) {
    PyObject *obj;
    long count = 100;
    if (!PyArg_ParseTuple(args, "O|l", &obj, &count)) {
        return NULL;
    }
    /* Stress inline Py_INCREF / Py_DECREF fast & cross-thread atomic paths, plus fresh alloc/dealloc. */
    for (long i = 0; i < count; i++) {
        Py_INCREF(obj);
        Py_DECREF(obj);
    }
    PyObject *tmp = PyLong_FromLong(123456789L + count);
    if (!tmp) {
        return NULL;
    }
    long out = PyLong_AsLong(tmp);
    Py_DECREF(tmp);
    return PyLong_FromLong(out);
}

static PyObject *ext_sum_list(PyObject *self, PyObject *args) {
    PyObject *lst;
    if (!PyArg_ParseTuple(args, "O!", &PyList_Type, &lst)) {
        return NULL;
    }
    Py_ssize_t n = PyList_Size(lst);
    long total = 0;
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *item = PyList_GetItem(lst, i);
        long v = PyLong_AsLong(item);
        if (v == -1 && PyErr_Occurred()) {
            return NULL;
        }
        total += v;
    }
    return PyLong_FromLong(total);
}

static PyObject *ext_fail_if_neg(PyObject *self, PyObject *args) {
    long x;
    if (!PyArg_ParseTuple(args, "l", &x)) {
        return NULL;
    }
    if (x < 0) {
        PyErr_SetString(PyExc_ValueError, "negative value not allowed");
        return NULL;
    }
    return PyLong_FromLong(x * x);
}

static PyMethodDef ext_methods[] = {
    {"make_pair", ext_make_pair, METH_VARARGS, "return (a, b) with Py_INCREF"},
    {"bounce_ref", ext_bounce_ref, METH_VARARGS, "stress Py_INCREF / Py_DECREF"},
    {"sum_list", ext_sum_list, METH_VARARGS, "sum a list of ints"},
    {"fail_if_neg", ext_fail_if_neg, METH_VARARGS, "square non-negative int"},
    {NULL, NULL, 0, NULL}
};

static int ext_exec(PyObject *m) {
    if (PyType_Ready(&CounterType) < 0) {
        return -1;
    }
    Py_INCREF(&CounterType);
    if (PyModule_AddObject(m, "Counter", (PyObject *)&CounterType) < 0) {
        Py_DECREF(&CounterType);
        return -1;
    }
    return 0;
}

static PyModuleDef_Slot ext_slots[] = {
    {Py_mod_exec, ext_exec},
#ifdef Py_MOD_GIL_NOT_USED
    {Py_mod_gil, Py_MOD_GIL_NOT_USED},
#endif
    {0, NULL}
};

static struct PyModuleDef ext_module = {
    PyModuleDef_HEAD_INIT,
    "paal_xc_ext",
    "Free-threaded CPython extension compiled and linked by paal.tools.c",
    0,
    ext_methods,
    ext_slots,
};

PyMODINIT_FUNC PyInit_paal_xc_ext(void) {
    return PyModuleDef_Init(&ext_module);
}
"""


_VERIFY_SUBPROC_CODE = """
import importlib.util
import sys
import threading

so_path = sys.argv[1]
spec = importlib.util.spec_from_file_location('paal_xc_ext', so_path)
assert spec is not None and spec.loader is not None
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

assert mod.__doc__ == 'Free-threaded CPython extension compiled and linked by paal.tools.c'
if hasattr(sys, '_is_gil_enabled'):
    # Free-threaded build must keep GIL disabled after importing our Py_MOD_GIL_NOT_USED module.
    assert not sys._is_gil_enabled()

assert mod.make_pair('hi', [1, 2, 3]) == ('hi', [1, 2, 3])
assert mod.sum_list([10, 20, 30, 40]) == 100
assert mod.fail_if_neg(9) == 81

try:
    mod.fail_if_neg(-5)
except ValueError as exc:
    assert 'negative value' in str(exc)
else:
    raise AssertionError('expected ValueError')

shared_obj = {'k': 'v'}
c = mod.Counter(100)
errs = []

def worker():
    try:
        for _ in range(2500):
            c.add(1)
        assert mod.bounce_ref(shared_obj, 500) == 123456789 + 500
    except BaseException as exc:
        errs.append(exc)

threads = [threading.Thread(target=worker) for _ in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()

assert not errs, errs
assert c.get() == 10100
print('OK')
"""


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native CPython extension execution test requires Linux amd64')
def test_build_and_import_cpython_c_extension(tmp_path):
    """Compile and pure-Python link a real `<Python.h>` C extension and execute it in a live interpreter."""

    py_inc = sysconfig.get_path('include')
    if not py_inc or not os.path.isfile(os.path.join(py_inc, 'Python.h')):
        pytest.skip('CPython development headers (<Python.h>) not available')

    bundle = HostToolchainProber().probe()
    _, linked = CompilerDriver().build_shared_library(
        [SourceInput('paal_xc_ext.c', _CPYTHON_EXT_SRC)],
        bundle=bundle,
        soname='paal_xc_ext.so',
        extra_include_dirs=(py_inc,),
        allow_undefined=True,
    )
    so_path = os.path.join(str(tmp_path), 'paal_xc_ext.so')
    with open(so_path, 'wb') as f:
        f.write(linked.data)

    proc = subprocess.run(
        [sys.executable, '-c', _VERIFY_SUBPROC_CODE, so_path],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f'rc={proc.returncode}\nstdout={proc.stdout!r}\nstderr={proc.stderr!r}'
    assert proc.stdout.strip() == 'OK'


@pytest.mark.skipif(not _IS_LINUX_AMD64, reason='native CPython extension execution test requires Linux amd64')
def test_multifile_cpython_extension_with_zip_sdk_and_static_archive(tmp_path):
    """
    Package a custom C header + pure-Python `.a` static library inside a `.zip` `PlatformBundle` overlay VFS,
    compile & link a multi-file CPython C extension against `<Python.h>` + the zip bundle, and import it live!
    """

    py_inc = sysconfig.get_path('include')
    if not py_inc or not os.path.isfile(os.path.join(py_inc, 'Python.h')):
        pytest.skip('CPython development headers (<Python.h>) not available')

    bundle = HostToolchainProber().probe()
    drv = CompilerDriver()

    # 1. Build a pure-Python `.a` static library `libpoly.a`.
    poly_h = 'long eval_poly(long x, const long *coeffs, int n);\n'
    poly_c = """
    long eval_poly(long x, const long *coeffs, int n) {
        long acc = 0;
        for (int i = n - 1; i >= 0; i--) {
            acc = acc * x + coeffs[i];
        }
        return acc;
    }
    """
    poly_obj = drv.compile_unit(
        SourceInput('poly.c', poly_c),
        config=CompileConfig(target=bundle.target, preprocess=bundle.preprocess),
        vfs=bundle.build_vfs(),
    )
    ar_out = drv.link_units(
        [LinkInput('poly.o', raw_bytes=poly_obj.object_bytes)],
        config=LinkConfig(target=bundle.target, output_kind=OutputKind.STATIC_ARCHIVE, crt_mode=CrtMode.NONE),
    )

    # 2. Bundle header + `.a` archive into a portable `.zip` PlatformBundle with overlay VFS!
    zip_path = os.path.join(str(tmp_path), 'sdk.zip')
    sdk_bundle = dc.replace(
        bundle,
        name='host-with-poly-sdk',
        preprocess=dc.replace(
            bundle.preprocess,
            include_dirs=('/sdk/include', py_inc, *bundle.preprocess.include_dirs),
        ),
        link=dc.replace(
            bundle.effective_link,
            library_dirs=('/sdk/lib', *bundle.effective_link.library_dirs),
            libraries=('poly', *bundle.effective_link.libraries),
        ),
    )
    save_platform_bundle(
        sdk_bundle,
        zip_path,
        overlay_files={
            'sdk/include/poly.h': poly_h.encode('utf-8'),
            'sdk/lib/libpoly.a': ar_out.data,
        },
    )
    loaded_bundle = load_platform_bundle(zip_path)

    # 3. Compile & link a multi-file CPython C extension against the loaded `.zip` bundle!
    helper_c = """
    #include "poly.h"
    long cubic_val(long x) {
        static const long c[4] = { 5, -2, 3, 1 }; /* 5 - 2x + 3x^2 + x^3 */
        return eval_poly(x, c, 4);
    }
    """
    mod_c = r"""
    #define PY_SSIZE_T_CLEAN
    #include <Python.h>
    extern long cubic_val(long x);
    static PyObject *ext_cubic(PyObject *self, PyObject *args) {
        long x;
        if (!PyArg_ParseTuple(args, "l", &x)) return NULL;
        return PyLong_FromLong(cubic_val(x));
    }
    static PyMethodDef methods[] = {
        {"cubic", ext_cubic, METH_VARARGS, "5 - 2x + 3x^2 + x^3"},
        {NULL, NULL, 0, NULL}
    };
    static PyModuleDef_Slot slots[] = {
    #ifdef Py_MOD_GIL_NOT_USED
        {Py_mod_gil, Py_MOD_GIL_NOT_USED},
    #endif
        {0, NULL}
    };
    static struct PyModuleDef moddef = {
        PyModuleDef_HEAD_INIT, "paal_sdk_ext", NULL, 0, methods, slots
    };
    PyMODINIT_FUNC PyInit_paal_sdk_ext(void) {
        return PyModuleDef_Init(&moddef);
    }
    """
    _, linked = drv.build_shared_library(
        [SourceInput('helper.c', helper_c), SourceInput('mod.c', mod_c)],
        bundle=loaded_bundle,
        soname='paal_sdk_ext.so',
        allow_undefined=True,
    )
    so_path = os.path.join(str(tmp_path), 'paal_sdk_ext.so')
    with open(so_path, 'wb') as f:
        f.write(linked.data)

    check_code = (
        'import importlib.util, sys\n'
        'spec = importlib.util.spec_from_file_location("paal_sdk_ext", sys.argv[1])\n'
        'm = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n'
        'assert m.cubic(4) == 5 - 8 + 48 + 64 == 109\n'
        'print("SDK_OK")\n'
    )
    proc = subprocess.run(
        [sys.executable, '-c', check_code, so_path],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f'rc={proc.returncode} stderr={proc.stderr!r}'
    assert proc.stdout.strip() == 'SDK_OK'
