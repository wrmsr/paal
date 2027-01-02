"""
Constructor-injected compiler facade (`MiddleExtensionCompiler`) compiling `@middle` hybrid functions alongside
`@cpy.pyfunc` and `@cpy.pyclass` definitions into a live free-threaded CPython 3.15t `.so` extension.
"""
import typing as ta

from paal.tools.c.configs import OptimizeConfig
from paal.tools.c.configs import PlatformBundle
from paal.tools.c.link import LinkOutput

from ...cimport import CHeaderModule
from ...decls import ExternFn
from ...decls import GlobalVar
from ...decls import global_var
from ...driver import Llpy2CompileResult
from ...sema.astcache import AstSourceCache
from ..glue import PyExtensionCompiler
from ..types import PyObj
from .capi import CapiCatalog
from .capi import default_capi_catalog
from .capi import probe_middle_cpython_header
from .lowering import MiddleAstLowerer
from .spec import MiddleConfig
from .spec import MiddleError
from .spec import get_middle_meta
from .types import MiddleTypeResolver


##


class MiddleExtensionCompiler:
    """
    Compiles `@middle` hybrid static/dynamic Python functions + `@cpy.pyclass` + `@cpy.pyfunc` into a free-threaded
    CPython `.so` extension, strictly composing `PyExtensionCompiler` via constructor injection.
    """

    def __init__(
            self,
            *,
            ext_compiler: PyExtensionCompiler | None = None,
            capi: CapiCatalog | None = None,
            config: MiddleConfig | None = None,
            ast_cache: AstSourceCache | None = None,
    ) -> None:
        super().__init__()

        self._ext_compiler = ext_compiler if ext_compiler is not None else PyExtensionCompiler()
        self._capi = capi if capi is not None else default_capi_catalog()
        self._cfg = config if config is not None else MiddleConfig()
        self._ast_cache = ast_cache if ast_cache is not None else AstSourceCache()

    def build_extension(
            self,
            *,
            py_module_name: str,
            bundle: PlatformBundle | None = None,
            py_header: CHeaderModule | None = None,
            middle_funcs: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            py_funcs: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            py_classes: ta.Sequence[type] = (),
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Sequence[ExternFn] = (),
            module_doc: str = '',
            optimize: OptimizeConfig | None = None,
            python_include_dir: str | None = None,
    ) -> tuple[Llpy2CompileResult, LinkOutput]:
        eff_hdr = (
            py_header
            if py_header is not None
            else probe_middle_cpython_header(
                bundle=bundle,
                python_include_dir=python_include_dir,
            )
        )

        resolver = MiddleTypeResolver(py_classes=py_classes)
        lowerer = MiddleAstLowerer(
            type_resolver=resolver,
            capi=self._capi,
            config=self._cfg,
            ast_cache=self._ast_cache,
        )

        # Pre-allocate shared internal global handles for `@cpy.pyclass` heap types populated in `Py_mod_exec`.
        cls_type_globals: dict[str, GlobalVar] = {
            f'__llpy2_cls_type_{cls.__name__}': global_var(f'__llpy2_cls_type_{cls.__name__}', PyObj, init=0)
            for cls in py_classes
        }

        all_funcs: list[ta.Callable[..., ta.Any]] = list(py_funcs)
        ext_fn_by_name: dict[str, ExternFn] = {ef.name: ef for ef in externs}
        gvar_by_name: dict[str, GlobalVar] = {gv.name: gv for gv in globals_}

        for fn_obj in middle_funcs:
            meta = get_middle_meta(fn_obj)
            if meta is None:
                raise MiddleError(f'{fn_obj!r} is not decorated with @middle')

            lowered = lowerer.lower_function(meta, cls_type_globals=cls_type_globals)
            all_funcs.append(lowered.pyfunc_fn)

            for ef in lowered.used_extern_fns:
                ext_fn_by_name.setdefault(ef.name, ef)

            for gv in lowered.used_globals:
                gvar_by_name.setdefault(gv.name, gv)

        return self._ext_compiler.build_extension(
            py_module_name=py_module_name,
            bundle=bundle,
            py_header=eff_hdr,
            structs=structs,
            py_classes=py_classes,
            globals_=tuple(gvar_by_name.values()),
            externs=tuple(ext_fn_by_name.values()),
            functions=tuple(all_funcs),
            module_doc=module_doc,
            optimize=optimize,
            python_include_dir=python_include_dir,
        )
