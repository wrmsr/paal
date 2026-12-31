"""
DI-ready compiler driver orchestrating Preprocess -> Parse -> Lower -> IR Passes -> QBE/asm CodeGen -> Object/Link.

Every stage collaborator is injected via explicit keyword constructor arguments with sensible defaults and zero
transitive dependencies.
"""
import typing as ta

from ...asm.objfmts.elf.writing import ElfWriter
from ...asm.objfmts.macho.writing import MachoWriter
from ...utils import dataclasses as dc
from .backend import CodeGenerator
from .backend import CompiledUnit
from .backend import QbeCodeGenerator
from .configs import CompileConfig
from .configs import CrtMode
from .configs import LinkConfig
from .configs import OptimizeConfig
from .configs import OutputKind
from .configs import PlatformBundle
from .configs import SymbolVisibility
from .frontend import AstLowerer
from .ir import IrModule
from .ir import IrVerifier
from .ir import link_ir_modules
from .ir import partition_ir_module
from .ir.passes import ConstantFoldingPass
from .ir.passes import DeadCodeElimPass
from .ir.passes import DeadGlobalStripPass
from .ir.passes import InlinePass
from .ir.passes import IrPass
from .ir.passes import LoopRotatePass
from .ir.passes import LoopUnrollPass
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
        if optimize.unroll:
            passes.append(LoopUnrollPass())
            if optimize.fold_constants:
                passes.append(ConstantFoldingPass())
            if optimize.simplify_cfg:
                passes.append(SimplifyCfgPass())
            if optimize.dce:
                passes.append(DeadCodeElimPass())
        if optimize.rotate_loops:
            passes.append(LoopRotatePass())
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
            run_passes: bool = True,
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
        ir_mod = AstLowerer(
            target=config.target,
            debug_info=config.debug_info,
            default_visibility=config.default_visibility,
            expand_libc_builtins=(not config.freestanding) and config.optimize.expand_libc_builtins,
            disabled_builtins=config.optimize.disabled_builtins,
        ).lower(
            ast,
            module_name=source_input.filename,
        )
        if self._verify_ir:
            self._verifier.verify_module(ir_mod)

        if not run_passes:
            return ir_mod

        pm = build_default_pass_manager(
            config.optimize,
            verifier=self._verifier,
            verify_each=self._verify_ir,
        )
        return pm.run(ir_mod)

    def compile_ir_module(
            self,
            ir_mod: IrModule,
            *,
            config: CompileConfig,
    ) -> CompileResult:
        unit = self._codegen.generate(
            ir_mod,
            optimize=config.optimize,
            frame_pointer=config.frame_pointer or config.debug_info,
            unwind_tables=config.unwind_tables,
            pic=config.pic,
            freestanding=config.freestanding,
            target_cpu_caps=config.target_cpu_caps,
            emit_il_text=config.emit_il_text,
            emit_asm_text=config.emit_asm_text,
        )
        obj_bytes = encode_relocatable_object(unit)
        return CompileResult(ir_module=ir_mod, unit=unit, object_bytes=obj_bytes)

    def compile_unit(
            self,
            source_input: SourceInput,
            *,
            config: CompileConfig,
            vfs: VirtualFs | None = None,
    ) -> CompileResult:
        ir_mod = self.compile_to_ir(source_input, config=config, vfs=vfs)
        return self.compile_ir_module(ir_mod, config=config)

    def compile_units_lto(
            self,
            sources: ta.Sequence[SourceInput],
            *,
            compile_config: CompileConfig,
            link_config: LinkConfig,
            vfs: VirtualFs | None = None,
            num_partitions: int = 1,
            keep_exported: ta.AbstractSet[str] = frozenset(),
    ) -> tuple[CompileResult, ...]:
        """Compile multiple translation units, merge at C-IR level, optimize whole-program, and lower to objects."""

        eff_vfs = vfs if vfs is not None else HostFs()
        strip_pass = (
            DeadGlobalStripPass()
            if (compile_config.optimize.level > 0 and compile_config.optimize.strip_dead_globals) else None
        )
        raw_mods: list[IrModule] = []
        for s in sources:
            m = self.compile_to_ir(s, config=compile_config, vfs=eff_vfs, run_passes=False)
            if strip_pass is not None:
                m = strip_pass.run(m)
            raw_mods.append(m)

        # When extra external objects/archives are linked alongside LTO sources, only internalize HIDDEN symbols
        # so symbols defined here remain visible to those external objects.
        internalize_all = (
            link_config.output_kind is OutputKind.EXECUTABLE
            and not link_config.export_dynamic
            and not link_config.extra_objects
        )
        pinned = set(keep_exported)
        if link_config.output_kind is OutputKind.EXECUTABLE:
            pinned.add(link_config.main_symbol)
            pinned.add(link_config.entry_symbol)

        merged = link_ir_modules(
            raw_mods,
            output_kind=link_config.output_kind,
            entry_symbol=link_config.main_symbol,
            export_dynamic=link_config.export_dynamic,
            keep_exported=pinned,
            internalize=True,
            internalize_all_non_entry=internalize_all,
        )
        if self._verify_ir:
            self._verifier.verify_module(merged)

        pm = build_default_pass_manager(
            compile_config.optimize,
            verifier=self._verifier,
            verify_each=self._verify_ir,
        )
        opt_merged = pm.run(merged)
        partitions = partition_ir_module(opt_merged, num_partitions)
        if self._verify_ir and len(partitions) > 1:
            for part in partitions:
                self._verifier.verify_module(part)

        return tuple(self.compile_ir_module(part, config=compile_config) for part in partitions)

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
        eff_compile_config = compile_config
        if (
            not compile_config.freestanding and
            link_config.crt_mode is CrtMode.BUILTIN_SYSCALL and
            not link_config.libraries
        ):
            eff_compile_config = dc.replace(compile_config, freestanding=True)

        if eff_compile_config.optimize.lto and len(sources) > 1:
            lto_results = self.compile_units_lto(
                sources,
                compile_config=eff_compile_config,
                link_config=link_config,
                vfs=eff_vfs,
            )
            link_inputs = [LinkInput(name=res.ir_module.name, asm_module=res.unit.asm_module) for res in lto_results]
            linked = self.link_units(link_inputs, config=link_config, vfs=eff_vfs)
            return lto_results, linked

        results: list[CompileResult] = []
        link_inputs = []
        for s in sources:
            res = self.compile_unit(s, config=eff_compile_config, vfs=eff_vfs)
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
            default_visibility: SymbolVisibility = SymbolVisibility.DEFAULT,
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
            default_visibility=default_visibility,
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
            default_visibility: SymbolVisibility = SymbolVisibility.DEFAULT,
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
            default_visibility=default_visibility,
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
