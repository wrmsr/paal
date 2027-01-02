"""
DI-ready CPython extension compiler facade (`PyExtensionCompiler`) strictly composing core `Llpy2Compiler`.
"""
import sysconfig
import typing as ta

from paal.tools.c.configs import CrtMode
from paal.tools.c.configs import LinkConfig
from paal.tools.c.configs import OptimizeConfig
from paal.tools.c.configs import OutputKind
from paal.tools.c.configs import PlatformBundle
from paal.tools.c.link import LinkInput
from paal.tools.c.link import LinkOutput
from paal.tools.c.probe import HostToolchainProber
from paal.utils import check

from ...backends.cir import CirEmitter
from ...cimport import CHeaderImporter
from ...cimport import CHeaderModule
from ...decls import ExternFn
from ...decls import GlobalVar
from ...decls import get_fn_meta
from ...driver import Llpy2Compiler
from ...driver import Llpy2CompileResult
from ...errors import GlueError
from ..types import PyBufferGuard
from ..types import PyClassMeta
from ..types import PyFuncMeta
from ..types import PyRef
from ..types import get_pyclass_meta
from ..types import get_pyfunc_meta
from .abi import PyModuleStateSpec
from .abi import probe_cpython_header
from .builder import PyExtensionGlueBuilder


##


def _ir_sym_of(fn_obj: ta.Callable[..., ta.Any]) -> str:
    meta = get_fn_meta(fn_obj)
    return (meta.symbol_name or meta.fn.__name__) if meta is not None else fn_obj.__name__


class PyExtensionCompiler:
    """
    Compiles `@cpy.pyfunc` + `@cpy.pyclass` + PEP-3121 state + core `@ll.fn`/`@ll.struct` into a live
    `dlopen()`-able free-threaded CPython `.so` extension module, strictly layered ON TOP of core `Llpy2Compiler`.
    """

    def __init__(
            self,
            *,
            compiler: Llpy2Compiler | None = None,
            glue_builder: PyExtensionGlueBuilder | None = None,
            header_importer: CHeaderImporter | None = None,
    ) -> None:
        super().__init__()

        self._compiler = compiler if compiler is not None else Llpy2Compiler()
        self._glue = glue_builder if glue_builder is not None else PyExtensionGlueBuilder()
        self._importer = header_importer if header_importer is not None else CHeaderImporter()

    def build_extension(
            self,
            *,
            py_module_name: str,
            bundle: PlatformBundle | None = None,
            py_header: CHeaderModule | None = None,
            structs: ta.Sequence[type] = (),
            py_classes: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            module_doc: str = '',
            state_struct: type | None = None,
            module_traverse: ta.Callable[..., ta.Any] | None = None,
            module_clear: ta.Callable[..., ta.Any] | None = None,
            module_free: ta.Callable[..., ta.Any] | None = None,
            module_exec: ta.Callable[..., ta.Any] | None = None,
            multiple_interpreters: bool = True,
            optimize: OptimizeConfig | None = None,
            python_include_dir: str | None = None,
    ) -> tuple[Llpy2CompileResult, LinkOutput]:
        eff_bundle = bundle if bundle is not None else HostToolchainProber().probe()
        vfs = eff_bundle.build_vfs()

        eff_hdr = (
            py_header
            if py_header is not None
            else probe_cpython_header(
                bundle=eff_bundle,
                python_include_dir=python_include_dir,
                importer=self._importer,
            )
        )

        all_structs: list[type] = list(structs)
        if PyRef not in all_structs:
            all_structs.append(PyRef)
        if (
            PyBufferGuard not in all_structs and
            ('Py_buffer' in eff_hdr.typedefs or 'Py_buffer' in eff_hdr.struct_tags)
        ):
            all_structs.append(PyBufferGuard)
        if state_struct is not None and state_struct not in all_structs:
            all_structs.append(state_struct)

        cls_metas: list[PyClassMeta] = []
        for cls in py_classes:
            cm = get_pyclass_meta(cls)
            if cm is None:
                raise GlueError(f'{cls!r} is not decorated with @cpy.pyclass')
            cls_metas.append(cm)
            if cls not in all_structs:
                all_structs.append(cls)

        all_functions: list[ta.Callable[..., ta.Any]] = list(functions)
        for hook_fn in (module_traverse, module_clear, module_free, module_exec):
            if hook_fn is not None and hook_fn not in all_functions:
                all_functions.append(hook_fn)

        smod, type_sys = self._compiler.build_sema(
            module_name=py_module_name,
            target=eff_bundle.target,
            structs=all_structs,
            globals_=globals_,
            externs=externs,
            functions=all_functions,
            cheaders=(eff_hdr,),
        )
        raw_ir = CirEmitter(type_sys).emit_module(smod)

        cls_with_sizes: list[tuple[PyClassMeta, int]] = []
        for cm in cls_metas:
            st = check.not_none(type_sys.lookup_struct(cm.cls.__name__))
            cls_with_sizes.append((cm, type_sys.size_of(st)))

        py_metas: list[PyFuncMeta] = []
        for fn_obj in functions:
            if (pm := get_pyfunc_meta(fn_obj)) is not None:
                py_metas.append(pm)

        mod_state_spec: PyModuleStateSpec | None = None
        if (
            state_struct is not None or
            module_traverse is not None or
            module_clear is not None or
            module_free is not None or
            module_exec is not None
        ):
            state_sz = 0
            if state_struct is not None:
                st_type = check.not_none(type_sys.lookup_struct(state_struct.__name__))
                state_sz = type_sys.size_of(st_type)
            mod_state_spec = PyModuleStateSpec(
                state_size=state_sz,
                traverse_sym=_ir_sym_of(module_traverse) if module_traverse is not None else None,
                clear_sym=_ir_sym_of(module_clear) if module_clear is not None else None,
                free_sym=_ir_sym_of(module_free) if module_free is not None else None,
                exec_hook_sym=_ir_sym_of(module_exec) if module_exec is not None else None,
            )

        glued_ir = self._glue.attach_module_glue(
            raw_ir,
            py_module_name=py_module_name,
            py_funcs=py_metas,
            py_classes=cls_with_sizes,
            py_header=eff_hdr,
            module_doc=module_doc,
            module_state=mod_state_spec,
            multiple_interpreters=multiple_interpreters,
        )
        opt_ir = self._compiler.optimize_ir(glued_ir, optimize=optimize)
        comp = self._compiler.compile_object(opt_ir, optimize=optimize, pic=True)

        ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'
        so_name = f'{py_module_name}{ext_suffix}'
        link_cfg = LinkConfig(
            target=eff_bundle.target,
            output_kind=OutputKind.SHARED_LIB,
            library_dirs=eff_bundle.effective_link.library_dirs,
            libraries=('c',),
            crt_mode=CrtMode.NONE,
            soname=so_name,
            allow_undefined=True,
        )
        linked = self._compiler.link(
            [LinkInput(name=f'{py_module_name}.o', asm_module=comp.unit.asm_module)],
            config=link_cfg,
            vfs=vfs,
        )
        return comp, linked
