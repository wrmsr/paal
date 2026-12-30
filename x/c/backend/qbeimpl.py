"""QBE + `paal.asm` code generator implementation compiling `IrModule` -> `paal.asm.modules.Module`."""
import io

from paal.asm.amd64.assembler import Amd64Assembler
from paal.asm.amd64.operands import Amd64Memory
from paal.asm.amd64.operands import Amd64Segment
from paal.asm.arm64.assembler import Arm64Assembler
from paal.asm.arm64.operands import Arm64SysReg
from paal.asm.fragments import Fragment
from paal.asm.modules import Module as AsmModule
from paal.asm.sections import SectionKind
from paal.asm.symbols import SectionSymbolDef
from paal.asm.symbols import Symbol
from paal.asm.symbols import SymbolBinding
from paal.asm.symbols import SymbolKind
from paal.asm.symbols import UndefinedSymbolDef
from paal.qbe import il
from paal.qbe import util as qbe_util
from paal.qbe.amd64 import targ as amd64_targ
from paal.qbe.arm64 import targ as arm64_targ
from paal.qbe.asmemit import AsmOut
from paal.qbe.check import nn
from paal.qbe.driver import Driver
from paal.qbe.types import Target as QbeTarget

from ..configs import OptimizeConfig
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
        if g.linkage is Linkage.WEAK:
            sname = f'{pref}{g.name}'
            if sname in asm_module.symbols:
                asm_module.set_symbol_binding(sname, SymbolBinding.WEAK)
    for fn in ir_module.functions:
        if fn.linkage is Linkage.WEAK:
            sname = f'{pref}{fn.name}'
            if sname in asm_module.symbols:
                asm_module.set_symbol_binding(sname, SymbolBinding.WEAK)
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


def _resolve_qbe_target(target: TargetSpec) -> QbeTarget:
    name = target.qbe_target
    if name == 'amd64_sysv':
        return amd64_targ.t_amd64_sysv()
    if name == 'amd64_apple':
        return amd64_targ.t_amd64_apple()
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
            emit_il_text: bool = False,
            emit_asm_text: bool = False,
    ) -> CompiledUnit:
        records = self._lowerer.lower(ir_module, pic=pic)
        il_text = il.render(records) if emit_il_text else None

        qbe_target = _resolve_qbe_target(ir_module.target)

        ctx = qbe_util.Context()
        qbe_util.set_target(ctx, qbe_target)
        if optimize.qbe_fast:
            ctx.options['fast'] = True
        if frame_pointer:
            ctx.options['no_omit_fp'] = True
        if unwind_tables:
            ctx.options['emit_eh_frame'] = True

        asm_out = AsmOut(ir_module.target.arch)
        Driver(ctx, None, asm=asm_out).build(records, ir_module.name)
        asm_module = asm_out.finish(ctx)
        _append_thread_pointer_helper(asm_module, qbe_target)
        _apply_weak_bindings(asm_module, ir_module, qbe_target)

        asm_text: str | None = None
        if emit_asm_text:
            text_ctx = qbe_util.Context()
            qbe_util.set_target(text_ctx, qbe_target)
            if optimize.qbe_fast:
                text_ctx.options['fast'] = True
            if frame_pointer:
                text_ctx.options['no_omit_fp'] = True
            buf = io.StringIO()
            Driver(text_ctx, buf).build(records, ir_module.name)
            nn(text_ctx.T.emitfin)(text_ctx, buf)
            asm_text = buf.getvalue()

        return CompiledUnit(
            name=ir_module.name,
            target=ir_module.target,
            asm_module=asm_module,
            il_text=il_text,
            asm_text=asm_text,
        )
