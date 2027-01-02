"""
DI-ready core compiler driver for `x.llpy2` (strictly CPython-agnostic!) wiring:
  Python AST -> `x.llpy2.sema` (`SemaBuilder` + `OwnershipChecker`) ->
    (A) `backends.CirEmitter` -> `paal.tools.c.ir` -> `QbeCodeGenerator` -> `ElfLinker` / `MachoLinker`
    (B) `backends.MirEmitter` -> `paal.mir.Function` / `emit_inline` -> `CodeMemory`
    (C) `backends.IrToMirEmitter` -> `paal.tools.c.ir` -> `paal.mir.Function`
"""
import typing as ta

from paal.asm.objfmts.elf.writing import ElfWriter
from paal.asm.objfmts.macho.writing import MachoWriter
from paal.mir.backend import assemble as mir_assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Function as MirFunction
from paal.mir.nodes import Temp
from paal.mir.nodes import Value
from paal.tools.c.backend import CodeGenerator
from paal.tools.c.backend import CompiledUnit
from paal.tools.c.backend import QbeCodeGenerator
from paal.tools.c.configs import LinkConfig
from paal.tools.c.configs import OptimizeConfig
from paal.tools.c.configs import PlatformBundle
from paal.tools.c.ir import IrModule
from paal.tools.c.ir import IrVerifier
from paal.tools.c.ir.passes import ConstantFoldingPass
from paal.tools.c.ir.passes import DeadCodeElimPass
from paal.tools.c.ir.passes import DeadGlobalStripPass
from paal.tools.c.ir.passes import InlinePass
from paal.tools.c.ir.passes import IrPass
from paal.tools.c.ir.passes import PassManager
from paal.tools.c.ir.passes import SimplifyCfgPass
from paal.tools.c.link import ElfLinker
from paal.tools.c.link import LinkInput
from paal.tools.c.link import LinkOutput
from paal.tools.c.link import MachoLinker
from paal.tools.c.link import ObjectLinker
from paal.tools.c.targets import ObjFormat
from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target
from paal.tools.c.vfs import HostFs
from paal.tools.c.vfs import VirtualFs
from paal.utils import dataclasses as dc

from .backends.cir import CirEmitter
from .backends.ir2mir import IrToMirEmitter
from .backends.mir import MirCStrPinner
from .backends.mir import MirEmitter
from .backends.mir import MirIntrinsicHook
from .backends.mir import MirSymResolver
from .backends.mir import MirSymValue
from .cimport import CHeaderModule
from .decls import ExternFn
from .decls import GlobalVar
from .decls import get_fn_meta
from .sema.astcache import AstSourceCache
from .sema.build import SemaBuilder
from .sema.check import OwnershipChecker
from .sema.lower import SemaLowerer
from .sema.modcache import SModuleCache
from .sema.modcache import make_smodule_cache_key
from .sema.nodes import SIntrinsicSpec
from .sema.nodes import SModule
from .sema.types import SemaTypeSystem


##


@dc.dataclass(frozen=True, slots=True)
class Llpy2CompileResult:
    ir_module: IrModule
    unit: CompiledUnit
    object_bytes: bytes


class Llpy2Compiler:
    """Unified DI-ready driver compiling `x.llpy2` modules via `sema` to native binaries or `paal.mir`."""

    def __init__(
            self,
            *,
            codegen: CodeGenerator | None = None,
            verifier: IrVerifier | None = None,
            mir_emitter: IrToMirEmitter | None = None,
            elf_linker: ObjectLinker | None = None,
            macho_linker: ObjectLinker | None = None,
            ast_cache: AstSourceCache | None = None,
            smodule_cache: SModuleCache | None = None,
            check_ownership: bool = True,
            strict_raw_ptrs: bool = False,
    ) -> None:
        super().__init__()

        self._codegen = codegen if codegen is not None else QbeCodeGenerator()
        self._verifier = verifier if verifier is not None else IrVerifier()
        self._mir = mir_emitter if mir_emitter is not None else IrToMirEmitter()
        self._elf_linker = elf_linker if elf_linker is not None else ElfLinker()
        self._macho_linker = macho_linker if macho_linker is not None else MachoLinker()
        self._ast_cache = ast_cache if ast_cache is not None else AstSourceCache()
        self._smodule_cache = smodule_cache if smodule_cache is not None else SModuleCache()
        self._check_ownership = check_ownership
        self._strict_raw_ptrs = strict_raw_ptrs

    @property
    def ast_cache(self) -> AstSourceCache:
        return self._ast_cache

    @property
    def smodule_cache(self) -> SModuleCache:
        return self._smodule_cache

    def build_sema(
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
            hooks: ta.Sequence[MirIntrinsicHook] = (),
            check_ownership: bool | None = None,
            strict_raw_ptrs: bool | None = None,
            use_cache: bool = False,
    ) -> tuple[SModule, SemaTypeSystem]:
        """Build and statically verify a typed, monomorphized `SModule`."""

        eff_target = target if target is not None else host_target()
        intr_specs: dict[str, SIntrinsicSpec] = {}
        for h in hooks:
            intr_specs.update(h.specs())

        do_check = self._check_ownership if check_ownership is None else check_ownership
        strict_raw = self._strict_raw_ptrs if strict_raw_ptrs is None else strict_raw_ptrs

        cache_key = None
        if use_cache:
            cache_key = make_smodule_cache_key(
                module_name=module_name,
                target=eff_target,
                structs=structs,
                globals_=globals_,
                externs=externs,
                functions=functions,
                cheaders=cheaders,
                specs=specs,
                intrinsics=intr_specs,
                check_ownership=do_check,
                strict_raw_ptrs=strict_raw,
            )
            hit = self._smodule_cache.get(cache_key)
            if hit is not None:
                return hit

        builder = SemaBuilder(
            target=eff_target,
            cheaders=cheaders,
            intrinsics=intr_specs,
            ast_cache=self._ast_cache,
        )
        smod = builder.build_module(
            module_name=module_name,
            structs=structs,
            globals_=globals_,
            externs=externs,
            functions=functions,
            specs=specs,
        )

        if do_check:
            OwnershipChecker(strict_raw_ptrs=strict_raw).check_module(
                smod,
                sum_variants={
                    si.name: tuple(v.ty for v in si.variants)
                    for si in builder.sums.instantiated_sums
                },
                enum_payloads={
                    ei.name: tuple(v.payload_ty for v in ei.variants if v.payload_ty is not None)
                    for ei in builder.enums.instantiated_enums
                },
            )

        smod = SemaLowerer(
            types=builder.types,
            sums=builder.sums,
            enums=builder.enums,
        ).lower_module(smod)

        if cache_key is not None:
            self._smodule_cache.put(cache_key, smod, builder.types, cheaders=cheaders)

        return smod, builder.types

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

    def lower_to_ir(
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
            check_ownership: bool | None = None,
    ) -> IrModule:
        """Build `SModule`, check ownership/regions, and emit unoptimized `paal.tools.c.ir.IrModule`."""

        smod, type_sys = self.build_sema(
            module_name=module_name,
            target=target,
            structs=structs,
            globals_=globals_,
            externs=externs,
            functions=functions,
            cheaders=cheaders,
            specs=specs,
            check_ownership=check_ownership,
        )
        return CirEmitter(type_sys).emit_module(smod)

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
            check_ownership: bool | None = None,
    ) -> IrModule:
        ir_mod = self.lower_to_ir(
            module_name=module_name,
            target=target,
            structs=structs,
            globals_=globals_,
            externs=externs,
            functions=functions,
            cheaders=cheaders,
            specs=specs,
            check_ownership=check_ownership,
        )
        return self.optimize_ir(ir_mod, optimize=optimize)

    def compile_object(
            self,
            ir_module: IrModule,
            *,
            optimize: OptimizeConfig | None = None,
            pic: bool = False,
    ) -> Llpy2CompileResult:
        opt = optimize if optimize is not None else OptimizeConfig()
        unit = self._codegen.generate(ir_module, optimize=opt, pic=pic)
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
            check_ownership: bool | None = None,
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
            check_ownership=check_ownership,
        )
        comp = self.compile_object(ir_mod, optimize=optimize)
        link_cfg = dc.replace(bundle.effective_link, libraries=tuple(libraries))
        linked = self.link(
            [LinkInput(name=f'{module_name}.o', asm_module=comp.unit.asm_module)],
            config=link_cfg,
            vfs=bundle.build_vfs(),
        )
        return comp, linked

    def compile_to_mir_fast(
            self,
            fn_obj: ta.Callable[..., ta.Any],
            *,
            structs: ta.Sequence[type] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
            spec: ta.Mapping[str, int | float | bool] | None = None,
            syms: ta.Mapping[str, MirSymValue] | None = None,
            sym_resolver: MirSymResolver | None = None,
            cstr_pinner: MirCStrPinner | None = None,
            exact: ta.Mapping[str, int] | None = None,
            hooks: ta.Sequence[MirIntrinsicHook] = (),
            target: TargetSpec | None = None,
            check_ownership: bool | None = None,
            use_cache: bool = True,
    ) -> MirFunction:
        """Direct `sema` -> `paal.mir.Function` fast-path (skips `paal.tools.c.ir` construction + passes)."""

        meta = get_fn_meta(fn_obj)
        fname = (meta.symbol_name or meta.fn.__name__) if meta is not None else fn_obj.__name__
        specs = {fname: spec} if spec else None

        smod, type_sys = self.build_sema(
            module_name=fname,
            target=target,
            structs=structs,
            externs=externs,
            functions=(fn_obj,),
            cheaders=cheaders,
            specs=specs,
            hooks=hooks,
            check_ownership=check_ownership,
            use_cache=use_cache,
        )
        return MirEmitter(
            type_sys,
            syms=syms,
            sym_resolver=sym_resolver,
            cstr_pinner=cstr_pinner,
            hooks=hooks,
        ).emit_function(smod, fname, exact=exact)

    def emit_mir_inline(
            self,
            fn_obj: ta.Callable[..., ta.Any],
            b: FunctionBuilder,
            args: ta.Sequence[Value],
            *,
            structs: ta.Sequence[type] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
            spec: ta.Mapping[str, int | float | bool] | None = None,
            syms: ta.Mapping[str, MirSymValue] | None = None,
            sym_resolver: MirSymResolver | None = None,
            cstr_pinner: MirCStrPinner | None = None,
            exact: ta.Mapping[str, int] | None = None,
            hooks: ta.Sequence[MirIntrinsicHook] = (),
            label_prefix: str = 'll2_',
            target: TargetSpec | None = None,
            check_ownership: bool | None = None,
            use_cache: bool = True,
    ) -> Temp | None:
        """Emit `fn_obj` inline directly into an active `paal.mir.FunctionBuilder` via `sema` -> `MirEmitter`."""

        meta = get_fn_meta(fn_obj)
        fname = (meta.symbol_name or meta.fn.__name__) if meta is not None else fn_obj.__name__
        specs = {fname: spec} if spec else None

        smod, type_sys = self.build_sema(
            module_name=fname,
            target=target,
            structs=structs,
            externs=externs,
            functions=(fn_obj,),
            cheaders=cheaders,
            specs=specs,
            hooks=hooks,
            check_ownership=check_ownership,
            use_cache=use_cache,
        )
        return MirEmitter(
            type_sys,
            syms=syms,
            sym_resolver=sym_resolver,
            cstr_pinner=cstr_pinner,
            hooks=hooks,
        ).emit_inline(
            smod,
            fname,
            b,
            args,
            label_prefix=label_prefix,
            exact=exact,
        )

    def assemble_mir_fast_bytes(
            self,
            fn_obj: ta.Callable[..., ta.Any],
            *,
            structs: ta.Sequence[type] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
            spec: ta.Mapping[str, int | float | bool] | None = None,
            syms: ta.Mapping[str, MirSymValue] | None = None,
            sym_resolver: MirSymResolver | None = None,
            cstr_pinner: MirCStrPinner | None = None,
            exact: ta.Mapping[str, int] | None = None,
            hooks: ta.Sequence[MirIntrinsicHook] = (),
            arch: str | None = None,
            use_cache: bool = True,
    ) -> bytes:
        mir_fn = self.compile_to_mir_fast(
            fn_obj,
            structs=structs,
            cheaders=cheaders,
            externs=externs,
            spec=spec,
            syms=syms,
            sym_resolver=sym_resolver,
            cstr_pinner=cstr_pinner,
            exact=exact,
            hooks=hooks,
            use_cache=use_cache,
        )
        eff_arch = arch if arch is not None else host_target().arch.value
        return mir_assemble(mir_fn, arch=eff_arch)

    def compile_to_mir(
            self,
            fn_obj: ta.Callable[..., ta.Any],
            *,
            structs: ta.Sequence[type] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
            spec: ta.Mapping[str, int | float | bool] | None = None,
            syms: ta.Mapping[str, int] = (),  # type: ignore[assignment]
            target: TargetSpec | None = None,
    ) -> MirFunction:
        """Lower a `@ll.fn` through `paal.tools.c.ir` and emit a `paal.mir.Function` for JIT/CodeMemory execution."""

        eff_target = target if target is not None else host_target()
        meta = get_fn_meta(fn_obj)
        fname = (meta.symbol_name or meta.fn.__name__) if meta is not None else fn_obj.__name__
        specs = {fname: spec} if spec else None
        ir_mod = self.compile_to_ir(
            module_name=fname,
            target=eff_target,
            structs=structs,
            cheaders=cheaders,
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
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
            spec: ta.Mapping[str, int | float | bool] | None = None,
            syms: ta.Mapping[str, int] = (),  # type: ignore[assignment]
            arch: str | None = None,
    ) -> bytes:
        mir_fn = self.compile_to_mir(
            fn_obj,
            structs=structs,
            cheaders=cheaders,
            externs=externs,
            spec=spec,
            syms=syms,
        )
        eff_arch = arch if arch is not None else host_target().arch.value
        return mir_assemble(mir_fn, arch=eff_arch)
