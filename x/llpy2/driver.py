"""
DI-ready compiler driver for `x.llpy2` wiring:
  Python AST -> `x.c.ir.IrModule` (+ optional CPython glue) -> `x.c.ir.passes` ->
    (A) `x.c.backend.QbeCodeGenerator` -> `x.c.link.{ElfLinker, MachoLinker}` (.o / .so / .dylib / exe)
    (B) `x.llpy2.mir_backend.IrToMirEmitter` -> `paal.mir.Function` / `CodeMemory`
"""
import sysconfig
import typing as ta

from paal.asm.objfmts.elf.writing import ElfWriter
from paal.asm.objfmts.macho.writing import MachoWriter
from paal.mir.backend import assemble as mir_assemble
from paal.mir.nodes import Function as MirFunction
from paal.utils import dataclasses as dc

from ..c.backend import CodeGenerator
from ..c.backend import CompiledUnit
from ..c.backend import QbeCodeGenerator
from ..c.configs import CrtMode
from ..c.configs import LinkConfig
from ..c.configs import OptimizeConfig
from ..c.configs import OutputKind
from ..c.configs import PlatformBundle
from ..c.ir import IrModule
from ..c.ir import IrVerifier
from ..c.ir.passes import ConstantFoldingPass
from ..c.ir.passes import DeadCodeElimPass
from ..c.ir.passes import DeadGlobalStripPass
from ..c.ir.passes import InlinePass
from ..c.ir.passes import IrPass
from ..c.ir.passes import PassManager
from ..c.ir.passes import SimplifyCfgPass
from ..c.link import ElfLinker
from ..c.link import LinkInput
from ..c.link import LinkOutput
from ..c.link import MachoLinker
from ..c.link import ObjectLinker
from ..c.probe import HostToolchainProber
from ..c.targets import ObjFormat
from ..c.targets import TargetSpec
from ..c.targets import host_target
from ..c.vfs import HostFs
from ..c.vfs import VirtualFs
from .cimport import CHeaderImporter
from .cimport import CHeaderModule
from .decls import ExternFn
from .decls import FnMeta
from .decls import GlobalVar
from .decls import get_fn_meta
from .lowering import Llpy2Lowerer
from .mir_backend import IrToMirEmitter
from .pyglue import CPYTHON_GLUE_MACROS
from .pyglue import PyExtensionGlueBuilder


##


@dc.dataclass(frozen=True, slots=True)
class Llpy2CompileResult:
    ir_module: IrModule
    unit: CompiledUnit
    object_bytes: bytes


class Llpy2Compiler:
    """Unified DI-ready driver compiling `x.llpy2` modules to `x.c.ir`, native objects/exes/`.so`, or `paal.mir`."""

    def __init__(
            self,
            *,
            codegen: CodeGenerator | None = None,
            verifier: IrVerifier | None = None,
            glue_builder: PyExtensionGlueBuilder | None = None,
            mir_emitter: IrToMirEmitter | None = None,
            header_importer: CHeaderImporter | None = None,
            elf_linker: ObjectLinker | None = None,
            macho_linker: ObjectLinker | None = None,
    ) -> None:
        super().__init__()

        self._codegen = codegen if codegen is not None else QbeCodeGenerator()
        self._verifier = verifier if verifier is not None else IrVerifier()
        self._glue = glue_builder if glue_builder is not None else PyExtensionGlueBuilder()
        self._mir = mir_emitter if mir_emitter is not None else IrToMirEmitter()
        self._importer = header_importer if header_importer is not None else CHeaderImporter()
        self._elf_linker = elf_linker if elf_linker is not None else ElfLinker()
        self._macho_linker = macho_linker if macho_linker is not None else MachoLinker()

    def optimize_ir(self, ir_module: IrModule, *, optimize: OptimizeConfig | None = None) -> IrModule:
        opt = optimize if optimize is not None else OptimizeConfig()
        self._verifier.verify_module(ir_module)
        if opt.level <= 0:
            return ir_module
        passes: list[IrPass] = []
        if opt.inline:
            passes.append(InlinePass())
        if opt.fold_constants:
            passes.append(ConstantFoldingPass())
        if opt.simplify_cfg:
            passes.append(SimplifyCfgPass())
        if opt.dce:
            passes.append(DeadCodeElimPass())
        if opt.strip_dead_globals:
            passes.append(DeadGlobalStripPass())
        out = PassManager(passes).run(ir_module)
        self._verifier.verify_module(out)
        return out

    def compile_to_ir(
            self,
            *,
            module_name: str,
            target: TargetSpec | None = None,
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            specs: ta.Mapping[str, ta.Mapping[str, int | float | bool]] | None = None,
            optimize: OptimizeConfig | None = None,
    ) -> IrModule:
        lowerer = Llpy2Lowerer(target=target, cheaders=cheaders)
        ir_mod = lowerer.lower_module(
            module_name=module_name,
            structs=structs,
            globals_=globals_,
            externs=externs,
            functions=functions,
            specs=specs,
        )
        return self.optimize_ir(ir_mod, optimize=optimize)

    def compile_object(
            self,
            ir_module: IrModule,
            *,
            optimize: OptimizeConfig | None = None,
    ) -> Llpy2CompileResult:
        opt = optimize if optimize is not None else OptimizeConfig()
        unit = self._codegen.generate(ir_module, optimize=opt)
        if ir_module.target.obj_format is ObjFormat.ELF:
            obj_bytes = ElfWriter(ir_module.target.arch).write(unit.asm_module)
        else:
            obj_bytes = MachoWriter(ir_module.target.arch).write(unit.asm_module)
        return Llpy2CompileResult(ir_module=ir_module, unit=unit, object_bytes=obj_bytes)

    def link(
            self,
            inputs: ta.Sequence[LinkInput],
            *,
            config: LinkConfig,
            vfs: VirtualFs | None = None,
    ) -> LinkOutput:
        linker = self._elf_linker if config.target.obj_format is ObjFormat.ELF else self._macho_linker
        return linker.link(inputs, config=config, vfs=vfs if vfs is not None else HostFs())

    def build_executable(
            self,
            *,
            module_name: str,
            bundle: PlatformBundle,
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            specs: ta.Mapping[str, ta.Mapping[str, int | float | bool]] | None = None,
            optimize: OptimizeConfig | None = None,
            libraries: ta.Sequence[str] = ('c',),
    ) -> tuple[Llpy2CompileResult, LinkOutput]:
        ir_mod = self.compile_to_ir(
            module_name=module_name,
            target=bundle.target,
            structs=structs,
            globals_=globals_,
            externs=externs,
            functions=functions,
            cheaders=cheaders,
            specs=specs,
            optimize=optimize,
        )
        comp = self.compile_object(ir_mod, optimize=optimize)
        link_cfg = dc.replace(bundle.effective_link, libraries=tuple(libraries))
        linked = self.link(
            [LinkInput(name=f'{module_name}.o', asm_module=comp.unit.asm_module)],
            config=link_cfg,
            vfs=bundle.build_vfs(),
        )
        return comp, linked

    def build_py_extension(
            self,
            *,
            py_module_name: str,
            bundle: PlatformBundle | None = None,
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            module_doc: str = '',
            optimize: OptimizeConfig | None = None,
            python_include_dir: str | None = None,
    ) -> tuple[Llpy2CompileResult, LinkOutput]:
        """
        Compile `@ll.pyfunc` + `@ll.fn` Python functions directly into a live `dlopen()`-able CPython `.so` extension
        module (zero C codegen, zero external compiler/linker!), auto-introspecting the host `<Python.h>` ABI!
        """

        eff_bundle = bundle if bundle is not None else HostToolchainProber().probe()
        inc_py = python_include_dir or sysconfig.get_path('include')
        pp_cfg = dc.replace(
            eff_bundle.preprocess,
            include_dirs=(inc_py, *eff_bundle.preprocess.include_dirs),
        )
        vfs = eff_bundle.build_vfs()
        py_hdr = self._importer.load_header(
            '#define PY_SSIZE_T_CLEAN\n#include <Python.h>\n',
            target=eff_bundle.target,
            preprocess=pp_cfg,
            vfs=vfs,
            filename='<Python.h>',
            const_macros=CPYTHON_GLUE_MACROS,
        )

        # Lower native functions first, then attach CPython METH_FASTCALL + PyModuleDef + PyInit_* glue directly in IR.
        raw_ir = Llpy2Lowerer(target=eff_bundle.target, cheaders=(py_hdr,)).lower_module(
            module_name=py_module_name,
            structs=structs,
            globals_=globals_,
            externs=externs,
            functions=functions,
        )
        py_metas: list[FnMeta] = []
        for fn_obj in functions:
            m = get_fn_meta(fn_obj)
            if m is not None and m.is_pyfunc:
                py_metas.append(m)

        glued_ir = self._glue.attach_module_glue(
            raw_ir,
            py_module_name=py_module_name,
            py_funcs=py_metas,
            py_header=py_hdr,
            module_doc=module_doc,
        )
        opt_ir = self.optimize_ir(glued_ir, optimize=optimize)
        comp = self.compile_object(opt_ir, optimize=optimize)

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
        linked = self.link(
            [LinkInput(name=f'{py_module_name}.o', asm_module=comp.unit.asm_module)],
            config=link_cfg,
            vfs=vfs,
        )
        return comp, linked

    def compile_to_mir(
            self,
            fn_obj: ta.Callable[..., ta.Any],
            *,
            structs: ta.Sequence[type] = (),
            externs: ta.Sequence[ExternFn] = (),
            spec: ta.Mapping[str, int | float | bool] | None = None,
            syms: ta.Mapping[str, int] = (),  # type: ignore[assignment]
            target: TargetSpec | None = None,
    ) -> MirFunction:
        """Lower a `@ll.fn` through `x.c.ir` and emit a `paal.mir.Function` for JIT/CodeMemory execution."""

        eff_target = target if target is not None else host_target()
        meta = get_fn_meta(fn_obj)
        fname = (meta.symbol_name or meta.fn.__name__) if meta is not None else fn_obj.__name__
        specs = {fname: spec} if spec else None
        ir_mod = self.compile_to_ir(
            module_name=fname,
            target=eff_target,
            structs=structs,
            externs=externs,
            functions=(fn_obj,),
            specs=specs,
        )
        ir_fn = next(f for f in ir_mod.functions if f.name == fname)
        return self._mir.emit_function(ir_fn, syms=syms)

    def assemble_mir_bytes(
            self,
            fn_obj: ta.Callable[..., ta.Any],
            *,
            structs: ta.Sequence[type] = (),
            externs: ta.Sequence[ExternFn] = (),
            spec: ta.Mapping[str, int | float | bool] | None = None,
            syms: ta.Mapping[str, int] = (),  # type: ignore[assignment]
            arch: str | None = None,
    ) -> bytes:
        mir_fn = self.compile_to_mir(fn_obj, structs=structs, externs=externs, spec=spec, syms=syms)
        eff_arch = arch if arch is not None else host_target().arch.value
        return mir_assemble(mir_fn, arch=eff_arch)
