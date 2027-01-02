"""
CPython 3.15 / 3.15t ABI constants, `<Python.h>` prober, annotation classifiers, and static struct-image helpers for
`x.llpy2.cpy.glue`.
"""
import annotationlib
import sysconfig
import types
import typing as ta

from paal.tools.c.configs import PlatformBundle
from paal.tools.c.ir import DataBytes
from paal.tools.c.ir import DataInt
from paal.tools.c.ir import DataItem
from paal.tools.c.ir import DataSymRef
from paal.tools.c.ir import DataZero
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrGlobal
from paal.tools.c.ir import Linkage
from paal.tools.c.probe import HostToolchainProber
from paal.utils import dataclasses as dc

from ...cimport import CHeaderImporter
from ...cimport import CHeaderModule
from ...errors import GlueError
from ...types import ConstPtr
from ...types import Ptr
from ...types import bool_
from ...types import c_char
from ..types import PyParamSpec


##


CPYTHON_GLUE_MACROS: tuple[str, ...] = (
    'PY_VERSION_HEX',
    'METH_FASTCALL',
    'METH_KEYWORDS',
    'Py_mod_gil',
    'Py_MOD_GIL_NOT_USED',
    'Py_mod_exec',
    'Py_mod_multiple_interpreters',
    'Py_MOD_MULTIPLE_INTERPRETERS_SUPPORTED',
    'Py_GIL_DISABLED',
    '_Py_STATICALLY_ALLOCATED_FLAG',
    '_Py_IMMORTAL_REFCNT_LOCAL',
    '_Py_STATIC_IMMORTAL_INITIAL_REFCNT',
    'Py_tp_new',
    'Py_tp_dealloc',
    'Py_tp_methods',
    'Py_tp_getset',
    'Py_tp_doc',
    'Py_tp_repr',
    'Py_tp_call',
    'Py_sq_length',
    'Py_mp_subscript',
    'Py_mp_ass_subscript',
    'Py_tp_iter',
    'Py_tp_iternext',
    'Py_tp_traverse',
    'Py_tp_clear',
    'Py_TPFLAGS_DEFAULT',
    'Py_TPFLAGS_HAVE_GC',
    'PyBUF_SIMPLE',
)

CPYTHON_GLUE_STRUCTS: tuple[str, ...] = (
    'PyObject',
    'PyTypeObject',
    'PyType_Spec',
    'PyType_Slot',
    'PyGetSetDef',
    'PyMethodDef',
    'PyModuleDef',
    'PyModuleDef_Slot',
    'Py_buffer',
)

CPYTHON_GLUE_FUNCTIONS: tuple[str, ...] = (
    'PyModuleDef_Init',
    'PyModule_GetState',
    'PyType_FromSpec',
    'PyType_FromModuleAndSpec',
    'PyType_GenericAlloc',
    'PyObject_GC_UnTrack',
    'PyTuple_Size',
    'PyTuple_GetItem',
    'PyDict_GetItemString',
    'PyDict_SetItemString',
    'PyDict_Size',
    'PyModule_AddObjectRef',
    'Py_IncRef',
    'Py_DecRef',
    'PyErr_SetString',
    'PyErr_Occurred',
    'PyErr_Clear',
    'PyLong_AsLongLong',
    'PyLong_AsUnsignedLongLong',
    'PyFloat_AsDouble',
    'PyLong_FromLongLong',
    'PyLong_FromUnsignedLongLong',
    'PyFloat_FromDouble',
    'PyBool_FromLong',
    'PyUnicode_AsUTF8',
    'PyUnicode_FromString',
    'PyUnicode_CompareWithASCIIString',
    'PyBytes_FromStringAndSize',
    'PyObject_GetBuffer',
    'PyBuffer_Release',
    'PyCapsule_New',
    'PyCapsule_GetPointer',
    'PyCapsule_IsValid',
    'PyThreadState_GetDict',
)


def probe_cpython_header(
        *,
        bundle: PlatformBundle | None = None,
        python_include_dir: str | None = None,
        importer: CHeaderImporter | None = None,
        extra_macros: ta.Sequence[str] = (),
        extra_source: str = '',
) -> CHeaderModule:
    """Introspect the host (or bundled target) `<Python.h>` via `x.llpy2.cimport`."""

    eff_bundle = bundle if bundle is not None else HostToolchainProber().probe()
    inc_py = python_include_dir or sysconfig.get_path('include')
    pp_cfg = dc.replace(
        eff_bundle.preprocess,
        include_dirs=(inc_py, *eff_bundle.preprocess.include_dirs),
    )
    eff_imp = importer if importer is not None else CHeaderImporter()
    src = '#define PY_SSIZE_T_CLEAN\n#include <Python.h>\n'
    if extra_source:
        src += extra_source + '\n'
    return eff_imp.load_header(
        src,
        target=eff_bundle.target,
        preprocess=pp_cfg,
        vfs=eff_bundle.build_vfs(),
        filename='<Python.h>',
        const_macros=(*CPYTHON_GLUE_MACROS, *extra_macros),
    )


@dc.dataclass(frozen=True, slots=True)
class PyCallableSpec:
    ir_name: str
    py_name: str
    doc: str
    ir_func: IrFunction
    ret_is_bool: bool = False
    ret_is_cstr: bool = False
    pass_self: bool = False
    use_keywords: bool = False
    params: tuple[PyParamSpec, ...] = ()
    param_is_cstr: tuple[bool, ...] = ()


@dc.dataclass(frozen=True, slots=True)
class PyModuleStateSpec:
    """PEP-3121 per-module state & lifecycle hooks for `PyModuleDef`."""

    state_size: int
    traverse_sym: str | None = None
    clear_sym: str | None = None
    free_sym: str | None = None
    exec_hook_sym: str | None = None


class StructImage:
    """Sparse static-struct byte/reloc builder producing flat `paal.tools.c.ir.DataItem` sequences."""

    def __init__(self, size: int) -> None:
        super().__init__()

        self._size = size
        self._writes: list[tuple[int, int, DataItem]] = []

    def put_int(self, offset: int, size: int, value: int) -> None:
        self._writes.append((offset, size, DataInt(size, value)))

    def put_sym(self, offset: int, symbol: str, addend: int = 0) -> None:
        self._writes.append((offset, 8, DataSymRef(symbol, addend)))

    def build(self) -> tuple[DataItem, ...]:
        self._writes.sort(key=lambda w: w[0])
        items: list[DataItem] = []
        cursor = 0

        for off, sz, item in self._writes:
            if off < cursor:
                raise GlueError(f'overlapping static struct write at offset {off} < {cursor}')
            if off > cursor:
                items.append(DataZero(off - cursor))
            items.append(item)
            cursor = off + sz

        if cursor < self._size:
            items.append(DataZero(self._size - cursor))

        return tuple(items)


class GlueStringPool:
    """Deduplicating `.rodata` NUL-terminated C-string interner for extension glue tables."""

    def __init__(self, extra_globals: list[IrGlobal], *, prefix: str = '.Lpyglue_str_') -> None:
        super().__init__()

        self._extra_globals = extra_globals
        self._prefix = prefix
        self._pool: dict[bytes, str] = {}

    def intern(self, text: str) -> str:
        raw = text.encode('utf-8') + b'\x00'
        existing = self._pool.get(raw)
        if existing is not None:
            return existing

        sym = f'{self._prefix}{len(self._pool)}'
        self._pool[raw] = sym
        self._extra_globals.append(IrGlobal(
            name=sym,
            align=1,
            linkage=Linkage.INTERNAL,
            readonly=True,
            items=(DataBytes(raw),),
        ))
        return sym


def is_cstr_ann(ann: ta.Any) -> bool:
    if isinstance(ann, str):
        compact = ann.replace(' ', '')
        return compact in ('ConstPtr[c_char]', 'Ptr[c_char]', 'PyCStr')

    origin = ta.get_origin(ann)
    args = ta.get_args(ann)
    if origin in (ConstPtr, Ptr) and len(args) == 1 and args[0] is c_char:
        return True

    # Runtime `ConstPtr[c_char]` / `Ptr[c_char]` descriptor from `x.llpy2.types`.
    elem = getattr(ann, 'elem', None)
    if elem is c_char and type(ann).__name__ == 'LlPtrType':
        return True

    return False


def _fn_annotations(fn_obj: ta.Callable[..., ta.Any]) -> dict[str, ta.Any]:
    try:
        return dict(annotationlib.get_annotations(fn_obj, format=annotationlib.Format.VALUE))
    except Exception:  # noqa: BLE001
        try:
            return dict(annotationlib.get_annotations(fn_obj, format=annotationlib.Format.STRING))
        except Exception:  # noqa: BLE001
            return {}


def ret_ann_is_bool(fn_obj: ta.Callable[..., ta.Any]) -> bool:
    ret_ann = _fn_annotations(fn_obj).get('return')
    return ret_ann in (bool_, bool, 'bool_', 'bool')


def ret_ann_is_cstr(fn_obj: ta.Callable[..., ta.Any]) -> bool:
    return is_cstr_ann(_fn_annotations(fn_obj).get('return'))


def param_anns_is_cstr(fn_obj: ta.Callable[..., ta.Any], *, skip_first: bool = False) -> tuple[bool, ...]:
    anns = _fn_annotations(fn_obj)
    if isinstance(fn_obj, types.FunctionType):
        code = fn_obj.__code__
        params = list(code.co_varnames[:code.co_argcount])
    else:
        params = []
    if skip_first and params:
        params = params[1:]
    return tuple(is_cstr_ann(anns.get(pname)) for pname in params)
