"""
Frozen catalog of CPython 3.15t C-API externs, exception globals, and header snapshot entries for `x.llpy2.cpy.middle`.

Zero global mutable state: callers construct or inject a `CapiCatalog` via `default_capi_catalog()`.
"""
import typing as ta

from paal.tools.c.configs import PlatformBundle
from paal.utils import dataclasses as dc

from ...cimport import CHeaderImporter
from ...cimport import CHeaderModule
from ...decls import ExternFn
from ...decls import GlobalVar
from ...decls import extern_fn
from ...decls import extern_var
from ...types import ConstPtr
from ...types import Ptr
from ...types import c_char
from ...types import f64
from ...types import i32
from ...types import i64
from ...types import u64
from ...types import void
from ..glue import CPYTHON_GLUE_FUNCTIONS
from ..glue import CPYTHON_GLUE_MACROS
from ..glue import CPYTHON_GLUE_STRUCTS
from ..glue import probe_cpython_header
from ..types import PyObj


##


MIDDLE_CPYTHON_MACROS: tuple[str, ...] = (
    *CPYTHON_GLUE_MACROS,
    'Py_LT',
    'Py_LE',
    'Py_EQ',
    'Py_NE',
    'Py_GT',
    'Py_GE',
)

MIDDLE_CPYTHON_STRUCTS: tuple[str, ...] = (
    *CPYTHON_GLUE_STRUCTS,
    'PyVarObject',
    'PyListObject',
)

MIDDLE_CPYTHON_FUNCTIONS: tuple[str, ...] = (
    *CPYTHON_GLUE_FUNCTIONS,
    'Py_NewRef',
    'PyObject_Length',
    'PyObject_GetItem',
    'PyObject_SetItem',
    'PyObject_GetAttrString',
    'PyObject_SetAttrString',
    'PyObject_RichCompareBool',
    'PyObject_IsTrue',
    'PyObject_Vectorcall',
    'PyNumber_Add',
    'PyNumber_Subtract',
    'PyNumber_Multiply',
    'PyNumber_TrueDivide',
    'PyNumber_FloorDivide',
    'PyNumber_Remainder',
    'PyNumber_Negative',
    'PyList_New',
    'PyList_Size',
    'PyList_GetItemRef',
    'PyList_SetItem',
    'PyList_Append',
    'PyDict_New',
    'PyDict_GetItemRef',
    'PyDict_SetItem',
    'PyDict_Contains',
    'PyUnicode_FromStringAndSize',
    'PyErr_ExceptionMatches',
    'PyErr_SetObject',
    'PyErr_Clear',
)


PY_RICH_CMP_CODES: ta.Mapping[str, int] = frozendict({
    'lt': 0,
    'le': 1,
    'eq': 2,
    'ne': 3,
    'gt': 4,
    'ge': 5,
})


@dc.dataclass(frozen=True, slots=True)
class CapiCatalog:
    """Immutable bundle of CPython C-API extern declarations injected into middle-language lowerers."""

    extern_fns: ta.Mapping[str, ExternFn]
    extern_vars: ta.Mapping[str, GlobalVar]
    exception_names: ta.Mapping[str, str]

    def fn(self, name: str) -> ExternFn:
        return self.extern_fns[name]

    def var(self, name: str) -> GlobalVar:
        return self.extern_vars[name]


def default_capi_catalog() -> CapiCatalog:
    """Construct the standard frozen CPython 3.15t C-API catalog for `@middle` lowering."""

    fns: dict[str, ExternFn] = {
        'Py_IncRef': extern_fn('Py_IncRef', (PyObj,), void),
        'Py_DecRef': extern_fn('Py_DecRef', (PyObj,), void),
        'Py_NewRef': extern_fn('Py_NewRef', (PyObj,), PyObj),
        'PyErr_Occurred': extern_fn('PyErr_Occurred', (), PyObj),
        'PyErr_SetString': extern_fn('PyErr_SetString', (PyObj, ConstPtr[c_char]), void),
        'PyErr_SetObject': extern_fn('PyErr_SetObject', (PyObj, PyObj), void),
        'PyErr_ExceptionMatches': extern_fn('PyErr_ExceptionMatches', (PyObj,), i32),
        'PyErr_Clear': extern_fn('PyErr_Clear', (), void),
        'PyLong_FromLongLong': extern_fn('PyLong_FromLongLong', (i64,), PyObj),
        'PyLong_FromUnsignedLongLong': extern_fn('PyLong_FromUnsignedLongLong', (u64,), PyObj),
        'PyLong_AsLongLong': extern_fn('PyLong_AsLongLong', (PyObj,), i64),
        'PyFloat_FromDouble': extern_fn('PyFloat_FromDouble', (f64,), PyObj),
        'PyFloat_AsDouble': extern_fn('PyFloat_AsDouble', (PyObj,), f64),
        'PyBool_FromLong': extern_fn('PyBool_FromLong', (i64,), PyObj),
        'PyUnicode_FromStringAndSize': extern_fn('PyUnicode_FromStringAndSize', (ConstPtr[c_char], i64), PyObj),
        'PyObject_IsTrue': extern_fn('PyObject_IsTrue', (PyObj,), i32),
        'PyObject_Length': extern_fn('PyObject_Length', (PyObj,), i64),
        'PyObject_GetItem': extern_fn('PyObject_GetItem', (PyObj, PyObj), PyObj),
        'PyObject_SetItem': extern_fn('PyObject_SetItem', (PyObj, PyObj, PyObj), i32),
        'PyObject_GetAttrString': extern_fn('PyObject_GetAttrString', (PyObj, ConstPtr[c_char]), PyObj),
        'PyObject_SetAttrString': extern_fn('PyObject_SetAttrString', (PyObj, ConstPtr[c_char], PyObj), i32),
        'PyObject_RichCompareBool': extern_fn('PyObject_RichCompareBool', (PyObj, PyObj, i32), i32),
        'PyObject_Vectorcall': extern_fn('PyObject_Vectorcall', (PyObj, Ptr[PyObj], u64, PyObj), PyObj),
        'PyNumber_Add': extern_fn('PyNumber_Add', (PyObj, PyObj), PyObj),
        'PyNumber_Subtract': extern_fn('PyNumber_Subtract', (PyObj, PyObj), PyObj),
        'PyNumber_Multiply': extern_fn('PyNumber_Multiply', (PyObj, PyObj), PyObj),
        'PyNumber_TrueDivide': extern_fn('PyNumber_TrueDivide', (PyObj, PyObj), PyObj),
        'PyNumber_FloorDivide': extern_fn('PyNumber_FloorDivide', (PyObj, PyObj), PyObj),
        'PyNumber_Remainder': extern_fn('PyNumber_Remainder', (PyObj, PyObj), PyObj),
        'PyNumber_Negative': extern_fn('PyNumber_Negative', (PyObj,), PyObj),
        'PyList_New': extern_fn('PyList_New', (i64,), PyObj),
        'PyList_Size': extern_fn('PyList_Size', (PyObj,), i64),
        'PyList_GetItemRef': extern_fn('PyList_GetItemRef', (PyObj, i64), PyObj),
        'PyList_SetItem': extern_fn('PyList_SetItem', (PyObj, i64, PyObj), i32),
        'PyList_Append': extern_fn('PyList_Append', (PyObj, PyObj), i32),
        'PyDict_New': extern_fn('PyDict_New', (), PyObj),
        'PyDict_GetItemRef': extern_fn('PyDict_GetItemRef', (PyObj, PyObj, Ptr[PyObj]), i32),
        'PyDict_SetItem': extern_fn('PyDict_SetItem', (PyObj, PyObj, PyObj), i32),
        'PyDict_Contains': extern_fn('PyDict_Contains', (PyObj, PyObj), i32),
    }

    exc_map: dict[str, str] = {
        'TypeError': 'PyExc_TypeError',
        'ValueError': 'PyExc_ValueError',
        'IndexError': 'PyExc_IndexError',
        'KeyError': 'PyExc_KeyError',
        'ZeroDivisionError': 'PyExc_ZeroDivisionError',
        'RuntimeError': 'PyExc_RuntimeError',
        'AttributeError': 'PyExc_AttributeError',
    }

    gvars: dict[str, GlobalVar] = {
        '_Py_NoneStruct': extern_var('_Py_NoneStruct', 'PyObject'),
        'PyList_Type': extern_var('PyList_Type', 'PyTypeObject'),
        'PyDict_Type': extern_var('PyDict_Type', 'PyTypeObject'),
        'PyLong_Type': extern_var('PyLong_Type', 'PyTypeObject'),
        'PyFloat_Type': extern_var('PyFloat_Type', 'PyTypeObject'),
        'PyUnicode_Type': extern_var('PyUnicode_Type', 'PyTypeObject'),
    }
    for c_sym in exc_map.values():
        gvars[c_sym] = extern_var(c_sym, PyObj)

    return CapiCatalog(
        extern_fns=frozendict(fns),
        extern_vars=frozendict(gvars),
        exception_names=frozendict(exc_map),
    )


def probe_middle_cpython_header(
        *,
        bundle: PlatformBundle | None = None,
        python_include_dir: str | None = None,
        importer: CHeaderImporter | None = None,
) -> CHeaderModule:
    """Probe `<Python.h>` including the extra comparison macros needed by `x.llpy2.cpy.middle`."""

    return probe_cpython_header(
        bundle=bundle,
        python_include_dir=python_include_dir,
        importer=importer,
        extra_macros=('Py_LT', 'Py_LE', 'Py_EQ', 'Py_NE', 'Py_GT', 'Py_GE'),
    )
