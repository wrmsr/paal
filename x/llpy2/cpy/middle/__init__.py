"""
Cython/mypyc-style "middle language" layer (`x.llpy2.cpy.middle`) built strictly ON TOP of `x.llpy2.cpy`.

Compiles hybrid static/dynamic `@middle` Python functions directly to free-threaded CPython 3.15t `.so` extensions
with automatic owned-reference cleanup, zero-leak exception unwinding, native scalar loops, and guarded fast paths
for `list`, `dict`, and `@cpy.pyclass` objects.
"""
from .capi import MIDDLE_CPYTHON_FUNCTIONS
from .capi import MIDDLE_CPYTHON_MACROS
from .capi import MIDDLE_CPYTHON_STRUCTS
from .capi import CapiCatalog
from .capi import default_capi_catalog
from .capi import probe_middle_cpython_header
from .compiler import MiddleExtensionCompiler
from .exprs import LoweredExpr
from .exprs import MiddleExprEnv
from .exprs import MiddleExprLowerer
from .lowering import LoweredMiddleFn
from .lowering import MiddleAstLowerer
from .refscope import OwnedRefScopeTracker
from .spec import MiddleConfig
from .spec import MiddleError
from .spec import MiddleFnMeta
from .spec import get_middle_meta
from .spec import middle
from .types import DynObjMT
from .types import FastDictMT
from .types import FastListMT
from .types import FastStrMT
from .types import MiddleType
from .types import MiddleTypeResolver
from .types import NativeScalarMT
from .types import PyClassMT
