"""
Cython/mypyc-style "middle language" layer (`x.llpy2.cpy.middle`) built strictly ON TOP of `x.llpy2.cpy`.

Compiles hybrid static/dynamic `@middle` Python functions directly to free-threaded CPython 3.15t `.so` extensions
with automatic owned-reference cleanup, zero-leak exception unwinding, native scalar loops, and guarded fast paths
for `list`, `dict`, and `@cpy.pyclass` objects.
"""
from .capi import (  # noqa: F401
    MIDDLE_CPYTHON_FUNCTIONS,
    MIDDLE_CPYTHON_MACROS,
    MIDDLE_CPYTHON_STRUCTS,
    CapiCatalog,
    default_capi_catalog,
    probe_middle_cpython_header,
)
from .compiler import (  # noqa: F401
    MiddleExtensionCompiler,
)
from .exprs import (  # noqa: F401
    LoweredExpr,
    MiddleExprEnv,
    MiddleExprLowerer,
)
from .lowering import (  # noqa: F401
    LoweredMiddleFn,
    MiddleAstLowerer,
)
from .refscope import (  # noqa: F401
    OwnedRefScopeTracker,
)
from .spec import (  # noqa: F401
    MiddleConfig,
    MiddleError,
    MiddleFnMeta,
    get_middle_meta,
    middle,
)
from .types import (  # noqa: F401
    DynObjMT,
    FastDictMT,
    FastListMT,
    FastStrMT,
    MiddleType,
    MiddleTypeResolver,
    NativeScalarMT,
    PyClassMT,
)
