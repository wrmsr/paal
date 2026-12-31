"""
CPython C-API layer (`x.llpy2.cpy`) built strictly ON TOP of core `x.llpy2`.

Zero CPython knowledge leaks into core `x.llpy2`: this subpackage composes `Llpy2Compiler`, `CHeaderImporter` /
`CHeaderModule` snapshots, `MirIntrinsicHook`, and `paal.tools.c.ir` to emit native free-threaded CPython 3.15t `.so`
extensions and JIT-inlined CPython MIR helpers.
"""
from .glue import CPYTHON_GLUE_FUNCTIONS
from .glue import CPYTHON_GLUE_MACROS
from .glue import CPYTHON_GLUE_STRUCTS
from .glue import PyExtensionCompiler
from .glue import PyExtensionGlueBuilder
from .glue import probe_cpython_header
from .middle import MIDDLE_CPYTHON_FUNCTIONS
from .middle import MIDDLE_CPYTHON_MACROS
from .middle import MIDDLE_CPYTHON_STRUCTS
from .middle import MiddleConfig
from .middle import MiddleError
from .middle import MiddleExtensionCompiler
from .middle import middle
from .middle import probe_middle_cpython_header
from .mir_intrinsics import CpyMirIntrinsicHook
from .mir_intrinsics import cpy_decref
from .mir_intrinsics import cpy_incref
from .mir_intrinsics import cpy_sr_as_obj_borrow
from .mir_intrinsics import cpy_sr_borrow
from .mir_intrinsics import cpy_sr_close
from .mir_intrinsics import cpy_sr_dup
from .mir_intrinsics import cpy_sr_new
from .mir_intrinsics import cpy_sr_try_new_compare
from .types import Py_DecRef
from .types import Py_IncRef
from .types import PyClassMeta
from .types import PyErr_SetString
from .types import PyExc_IndexError
from .types import PyExc_RuntimeError
from .types import PyExc_TypeError
from .types import PyExc_ValueError
from .types import PyFuncMeta
from .types import PyLong_FromLongLong
from .types import PyMethodMeta
from .types import PyObj
from .types import PyPropMeta
from .types import PyRef
from .types import pyclass
from .types import pyfunc
from .types import pymethod
from .types import pyprop
