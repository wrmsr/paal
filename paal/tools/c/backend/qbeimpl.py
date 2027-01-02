"""QBE + `paal.asm` code generator implementation compiling `IrModule` -> `paal.asm.modules.Module`."""
import io

from ....asm.arch.amd64.assembler import Amd64Assembler
from ....asm.arch.amd64.operands import Amd64Memory
from ....asm.arch.amd64.operands import Amd64Segment
from ....asm.arch.arm64.assembler import Arm64Assembler
from ....asm.arch.arm64.operands import Arm64SysReg
from ....asm.fragments import Fragment
from ....asm.modules import Module as AsmModule
from ....asm.sections import SectionKind
from ....asm.symbols import SectionSymbolDef
from ....asm.symbols import Symbol
from ....asm.symbols import SymbolBinding
from ....asm.symbols import SymbolKind
from ....asm.symbols import SymbolVisibility as AsmSymbolVisibility
from ....asm.symbols import UndefinedSymbolDef
from ....qbe.arch.amd64 import targ as amd64_targ
from ....qbe.arch.arm64 import targ as arm64_targ
from ....qbe.driver import Driver
from ....qbe.emit.asm import AsmOut
from ....qbe.frontend import il
from ....qbe.ir.check import nn
from ....qbe.ir.options import CompileOptions
from ....qbe.ir.types import Target as QbeTarget
from ....targets import CPU_CAP_AMD64_AVX2
from ....targets import CPU_CAP_AMD64_POPCNT
from ..configs import OptimizeConfig
from ..configs import SymbolVisibility
from ..errors import CodeGenError
from ..ir import IrModule
from ..ir import Linkage
from ..targets import TargetSpec
from .interfaces import CodeGenerator
from .interfaces import CompiledUnit
from .qbelower import IrToQbeLowerer


##


def _append_thread_pointer_helper(asm_module: AsmModule, qbe_target: QbeTarget) -> None:
    """Emit a tiny local leaf helper returning the platform thread pointer when referenced."""

    sym_name = f'{qbe_target.assym}__paal_read_tp'
    if sym_name not in asm_module.undefined_symbol_names():
        return

    frag: Fragment
    if qbe_target.name == 'amd64_sysv':
        a = Amd64Assembler()
        a.emit('movq', Amd64Memory(None, None, 1, 0, Amd64Segment.FS), a.RAX)
        a.emit('ret')
        frag = a.finish()
    elif qbe_target.name == 'amd64_apple':
        a = Amd64Assembler()
        a.emit('movq', Amd64Memory(None, None, 1, 0, Amd64Segment.GS), a.RAX)
        a.emit('ret')
        frag = a.finish()
    elif qbe_target.name == 'arm64':
        a4 = Arm64Assembler()
        a4.emit('mrs', a4.X0, Arm64SysReg.TPIDR_EL0)
        a4.emit('ret')
        frag = a4.finish()
    elif qbe_target.name == 'arm64_apple':
        a4 = Arm64Assembler()
        a4.emit('mrs', a4.X0, Arm64SysReg.TPIDRRO_EL0)
        a4.emit('ret')
        frag = a4.finish()
    else:
        raise CodeGenError(f'unsupported thread pointer target: {qbe_target.name!r}')

    asm_module.place_fragment(
        sym_name,
        frag,
        section=SectionKind.TEXT,
        binding=SymbolBinding.LOCAL,
        kind=SymbolKind.FUNCTION,
    )


def _apply_weak_bindings(asm_module: AsmModule, ir_module: IrModule, qbe_target: QbeTarget) -> None:
    """Propagate `Linkage.WEAK` from C-IR globals and functions to `SymbolBinding.WEAK` on `asm_module`."""

    pref = qbe_target.assym

    for g in ir_module.globals_:
        sname = f'{pref}{g.name}'
        if g.linkage is Linkage.WEAK and sname in asm_module.symbols:
            asm_module.set_symbol_binding(sname, SymbolBinding.WEAK)
        if (
            g.linkage is not Linkage.INTERNAL
            and g.visibility is SymbolVisibility.HIDDEN
            and sname in asm_module.symbols
        ):
            asm_module.set_symbol_visibility(sname, AsmSymbolVisibility.HIDDEN)

    for fn in ir_module.functions:
        sname = f'{pref}{fn.name}'
        if fn.linkage is Linkage.WEAK and sname in asm_module.symbols:
            asm_module.set_symbol_binding(sname, SymbolBinding.WEAK)
        if (
            fn.linkage is not Linkage.INTERNAL
            and fn.visibility is SymbolVisibility.HIDDEN
            and sname in asm_module.symbols
        ):
            asm_module.set_symbol_visibility(sname, AsmSymbolVisibility.HIDDEN)

    if ir_module.weak_extern_symbols:
        undefs = set(asm_module.undefined_symbol_names())
        for wname in ir_module.weak_extern_symbols:
            sname = f'{pref}{wname}'
            if sname in undefs and sname not in asm_module.symbols:
                asm_module.add_symbol(Symbol(sname, SymbolBinding.WEAK, SymbolKind.NONE, UndefinedSymbolDef()))

    # Propagate constructor/destructor priorities onto INIT_ARRAY/FINI_ARRAY for targets (like Mach-O)
    # whose section names cannot carry a `.NNNNN` suffix.
    for fn in ir_module.functions:
        if fn.is_constructor and fn.constructor_priority is not None:
            csym = asm_module.symbols.get(f'{pref}__paal_ctor_{fn.name}')
            if csym is not None and isinstance(csym.defn, SectionSymbolDef):
                csym.defn.section.set_entry_priority(csym.defn.offset, fn.constructor_priority)

        if fn.is_destructor and fn.destructor_priority is not None:
            dsym = asm_module.symbols.get(f'{pref}__paal_dtor_{fn.name}')
            if dsym is not None and isinstance(dsym.defn, SectionSymbolDef):
                dsym.defn.section.set_entry_priority(dsym.defn.offset, fn.destructor_priority)


def _resolve_qbe_target(target: TargetSpec, *, target_cpu_caps: int = 0) -> QbeTarget:
    name = target.qbe_target
    popcnt = bool(target_cpu_caps & CPU_CAP_AMD64_POPCNT)
    avx2 = bool(target_cpu_caps & CPU_CAP_AMD64_AVX2)
    if name == 'amd64_sysv':
        return amd64_targ.t_amd64_sysv(popcnt=popcnt, avx2=avx2)
    if name == 'amd64_apple':
        return amd64_targ.t_amd64_apple(popcnt=popcnt, avx2=avx2)
    if name == 'arm64':
        return arm64_targ.t_arm64(lse=False)
    if name == 'arm64_apple':
        return arm64_targ.t_arm64_apple(lse=True)
    raise CodeGenError(f'unsupported QBE target: {name!r}')


class QbeCodeGenerator(CodeGenerator):
    """Feeds `IrToQbeLowerer` records directly into `paal.qbe.driver.Driver` + `AsmOut`."""

    def __init__(self, *, lowerer: IrToQbeLowerer | None = None) -> None:
        super().__init__()

        self._lowerer = lowerer if lowerer is not None else IrToQbeLowerer()

    def generate(
            self,
            ir_module: IrModule,
            *,
            optimize: OptimizeConfig,
            frame_pointer: bool = True,
            unwind_tables: bool = True,
            pic: bool = False,
            freestanding: bool = False,
            target_cpu_caps: int = 0,
            emit_il_text: bool = False,
            emit_asm_text: bool = False,
    ) -> CompiledUnit:
        allow_libc = (not freestanding) and optimize.expand_libc_builtins
        allow_memset_call = allow_libc and ('memset' not in optimize.disabled_builtins)
        allow_memcpy_call = allow_libc and ('memcpy' not in optimize.disabled_builtins)
        records = self._lowerer.lower(
            ir_module,
            pic=pic,
            allow_memset_call=allow_memset_call,
            allow_memcpy_call=allow_memcpy_call,
        )
        il_text = il.render(records) if emit_il_text else None

        qbe_target = _resolve_qbe_target(ir_module.target, target_cpu_caps=target_cpu_caps)

        opts = CompileOptions(
            fast=optimize.qbe_fast,
            no_omit_fp=frame_pointer,
            emit_eh_frame=unwind_tables,
            vectorize=optimize.vectorize,
            vectorize_fast_math=optimize.vectorize_fast_math,
        )

        asm_out = AsmOut(ir_module.target.arch)
        drv = Driver(qbe_target, None, asm=asm_out, options=opts)
        drv.build(records, ir_module.name)
        asm_module = asm_out.finish(qbe_target, drv.emit_state, options=opts)
        _append_thread_pointer_helper(asm_module, qbe_target)
        _apply_weak_bindings(asm_module, ir_module, qbe_target)

        asm_text: str | None = None
        if emit_asm_text:
            text_opts = CompileOptions(
                fast=optimize.qbe_fast,
                no_omit_fp=frame_pointer,
                vectorize=optimize.vectorize,
                vectorize_fast_math=optimize.vectorize_fast_math,
            )
            buf = io.StringIO()
            text_drv = Driver(qbe_target, buf, options=text_opts)
            text_drv.build(records, ir_module.name)
            nn(qbe_target.emitfin)(qbe_target, text_drv.emit_state, buf)
            asm_text = buf.getvalue()

        return CompiledUnit(
            name=ir_module.name,
            target=ir_module.target,
            asm_module=asm_module,
            il_text=il_text,
            asm_text=asm_text,
        )
