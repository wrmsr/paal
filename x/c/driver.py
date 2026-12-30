"""
DI-ready compiler driver orchestrating Preprocess -> Parse -> Lower -> IR Passes -> QBE/asm CodeGen -> Object/Link.

Every stage collaborator is injected via explicit keyword constructor arguments with sensible defaults and zero
transitive dependencies.
"""
import typing as ta

from paal.asm.objfmts.elf.writing import ElfWriter
from paal.asm.objfmts.macho.writing import MachoWriter
from paal.utils import dataclasses as dc

from .backend import CodeGenerator
from .backend import CompiledUnit
from .backend import QbeCodeGenerator
from .configs import CompileConfig
from .configs import CrtMode
from .configs import LinkConfig
from .configs import OptimizeConfig
from .configs import OutputKind
from .configs import PlatformBundle
from .frontend import AstLowerer
from .ir import IrModule
from .ir import IrVerifier
from .ir.passes import ConstantFoldingPass
from .ir.passes import DeadCodeElimPass
from .ir.passes import DeadGlobalStripPass
from .ir.passes import InlinePass
from .ir.passes import IrPass
from .ir.passes import PassManager
from .ir.passes import SimplifyCfgPass
from .link import ElfLinker
from .link import LinkInput
from .link import LinkOutput
from .link import MachoLinker
from .link import ObjectLinker
from .parsing import CParser
from .parsing import NativeCParser
from .preprocess import NativePreprocessor
from .preprocess import Preprocessor
from .targets import ObjFormat
from .targets import TargetSpec
from .vfs import HostFs
from .vfs import VirtualFs


##


@dc.dataclass(frozen=True, slots=True)
class SourceInput:
    filename: str
    source: str | None = None  # When None, read from VFS via `filename`.


@dc.dataclass(frozen=True, slots=True)
class CompileResult:
    ir_module: IrModule
    unit: CompiledUnit
    object_bytes: bytes


def build_default_pass_manager(
        optimize: OptimizeConfig,
        *,
        verifier: IrVerifier | None = None,
        verify_each: bool = False,
) -> PassManager:
    passes: list[IrPass] = []
    if optimize.level > 0:
        if optimize.strip_dead_globals:
            # Drop unreachable header `static inline` helpers before running per-function passes.
            passes.append(DeadGlobalStripPass())
        if optimize.inline:
            passes.append(InlinePass())
        if optimize.fold_constants:
            passes.append(ConstantFoldingPass())
        if optimize.simplify_cfg:
            passes.append(SimplifyCfgPass())
        if optimize.inline:
            # Second inlining round catches transitive `static inline` chains exposed by round 1.
            passes.append(InlinePass())
            if optimize.fold_constants:
                passes.append(ConstantFoldingPass())
            if optimize.simplify_cfg:
                passes.append(SimplifyCfgPass())
        if optimize.dce:
            passes.append(DeadCodeElimPass())
        if optimize.strip_dead_globals:
            passes.append(DeadGlobalStripPass())
    return PassManager(passes, verifier=verifier, verify_each=verify_each)


def encode_relocatable_object(unit: CompiledUnit) -> bytes:
    """Serialize a `CompiledUnit`'s `paal.asm.modules.Module` into ELF `.o` or Mach-O `.o` bytes."""

    if unit.target.obj_format is ObjFormat.ELF:
        return ElfWriter(unit.target.arch).write(unit.asm_module)
    return MachoWriter(unit.target.arch).write(unit.asm_module)


class CompilerDriver:
    """High-level DI-composed C compiler & linker driver."""

    def __init__(
            self,
            *,
            preprocessor: Preprocessor | None = None,
            parser: CParser | None = None,
            codegen: CodeGenerator | None = None,
            elf_linker: ObjectLinker | None = None,
            macho_linker: ObjectLinker | None = None,
            verifier: IrVerifier | None = None,
            verify_ir: bool = True,
    ) -> None:
        super().__init__()

        self._preprocessor = preprocessor if preprocessor is not None else NativePreprocessor()
        self._parser = parser if parser is not None else NativeCParser()
        self._codegen = codegen if codegen is not None else QbeCodeGenerator()
        self._elf_linker = elf_linker if elf_linker is not None else ElfLinker()
        self._macho_linker = macho_linker if macho_linker is not None else MachoLinker()
        self._verifier = verifier if verifier is not None else IrVerifier()
        self._verify_ir = verify_ir

    def compile_to_ir(
            self,
            source_input: SourceInput,
            *,
            config: CompileConfig,
            vfs: VirtualFs | None = None,
    ) -> IrModule:
        eff_vfs = vfs if vfs is not None else HostFs()
        src = source_input.source if source_input.source is not None else eff_vfs.read_text(source_input.filename)

        pp_res = self._preprocessor.preprocess(
            src,
            filename=source_input.filename,
            target=config.target,
            config=config.preprocess,
            vfs=eff_vfs,
        )
        ast = self._parser.parse(pp_res.source, filename=source_input.filename)
        ir_mod = AstLowerer(target=config.target, debug_info=config.debug_info).lower(
            ast,
            module_name=source_input.filename,
        )
        if self._verify_ir:
            self._verifier.verify_module(ir_mod)

        pm = build_default_pass_manager(
            config.optimize,
            verifier=self._verifier,
            verify_each=self._verify_ir,
        )
        return pm.run(ir_mod)

    def compile_unit(
            self,
            source_input: SourceInput,
            *,
            config: CompileConfig,
            vfs: VirtualFs | None = None,
    ) -> CompileResult:
        ir_mod = self.compile_to_ir(source_input, config=config, vfs=vfs)
        unit = self._codegen.generate(
            ir_mod,
            optimize=config.optimize,
            frame_pointer=config.frame_pointer or config.debug_info,
            unwind_tables=config.unwind_tables,
            pic=config.pic,
            emit_il_text=config.emit_il_text,
            emit_asm_text=config.emit_asm_text,
        )
        obj_bytes = encode_relocatable_object(unit)
        return CompileResult(ir_module=ir_mod, unit=unit, object_bytes=obj_bytes)

    def link_units(
            self,
            inputs: ta.Sequence[LinkInput],
            *,
            config: LinkConfig,
            vfs: VirtualFs | None = None,
    ) -> LinkOutput:
        eff_vfs = vfs if vfs is not None else HostFs()
        linker = self._linker_for(config.target)
        return linker.link(inputs, config=config, vfs=eff_vfs)

    def build_executable(
            self,
            sources: ta.Sequence[SourceInput],
            *,
            compile_config: CompileConfig,
            link_config: LinkConfig,
            vfs: VirtualFs | None = None,
    ) -> tuple[tuple[CompileResult, ...], LinkOutput]:
        eff_vfs = vfs if vfs is not None else HostFs()
        results: list[CompileResult] = []
        link_inputs: list[LinkInput] = []
        for s in sources:
            res = self.compile_unit(s, config=compile_config, vfs=eff_vfs)
            results.append(res)
            link_inputs.append(LinkInput(name=s.filename, asm_module=res.unit.asm_module))
        linked = self.link_units(link_inputs, config=link_config, vfs=eff_vfs)
        return tuple(results), linked

    def build_with_bundle(
            self,
            sources: ta.Sequence[SourceInput],
            *,
            bundle: PlatformBundle,
            optimize: OptimizeConfig | None = None,
            extra_defines: ta.Sequence[tuple[str, str]] = (),
            extra_include_dirs: ta.Sequence[str] = (),
            extra_libraries: ta.Sequence[str] = (),
    ) -> tuple[tuple[CompileResult, ...], LinkOutput]:
        pp_cfg = dc.replace(
            bundle.preprocess,
            include_dirs=(*bundle.preprocess.include_dirs, *extra_include_dirs),
            defines=(*bundle.preprocess.defines, *extra_defines),
        )
        compile_cfg = CompileConfig(
            target=bundle.target,
            preprocess=pp_cfg,
            optimize=optimize if optimize is not None else OptimizeConfig(),
            pic=True,
        )
        base_link = bundle.effective_link
        link_cfg = dc.replace(
            base_link,
            libraries=tuple(dict.fromkeys([*base_link.libraries, *extra_libraries])),
        )
        return self.build_executable(
            sources,
            compile_config=compile_cfg,
            link_config=link_cfg,
            vfs=bundle.build_vfs(),
        )

    def build_shared_library(
            self,
            sources: ta.Sequence[SourceInput],
            *,
            bundle: PlatformBundle,
            soname: str | None = None,
            optimize: OptimizeConfig | None = None,
            extra_defines: ta.Sequence[tuple[str, str]] = (),
            extra_include_dirs: ta.Sequence[str] = (),
            extra_libraries: ta.Sequence[str] = (),
            allow_undefined: bool = False,
    ) -> tuple[tuple[CompileResult, ...], LinkOutput]:
        pp_cfg = dc.replace(
            bundle.preprocess,
            include_dirs=(*bundle.preprocess.include_dirs, *extra_include_dirs),
            defines=(*bundle.preprocess.defines, *extra_defines),
        )
        compile_cfg = CompileConfig(
            target=bundle.target,
            preprocess=pp_cfg,
            optimize=optimize if optimize is not None else OptimizeConfig(),
            pic=True,
        )
        base_link = bundle.effective_link
        link_cfg = dc.replace(
            base_link,
            output_kind=OutputKind.SHARED_LIB,
            crt_mode=CrtMode.NONE,
            libraries=tuple(dict.fromkeys([*base_link.libraries, *extra_libraries])),
            soname=soname,
            allow_undefined=allow_undefined,
        )
        return self.build_executable(
            sources,
            compile_config=compile_cfg,
            link_config=link_cfg,
            vfs=bundle.build_vfs(),
        )

    def _linker_for(self, target: TargetSpec) -> ObjectLinker:
        if target.obj_format is ObjFormat.ELF:
            return self._elf_linker
        return self._macho_linker
