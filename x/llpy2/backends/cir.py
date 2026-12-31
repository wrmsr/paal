"""
Clean `SModule` -> `paal.tools.c.ir.IrModule` backend for `x.llpy2`.

Zero Python AST walking, zero type inference, zero generic resolution — purely mechanical lowering of typed,
ownership-checked semantic IR (`SModule`) into `paal.tools.c.ir` for QBE + ASM + ELF64/Mach-O AOT compilation.
"""
import typing as ta

from paal.tools.c.frontend.builder import FunctionIrBuilder
from paal.tools.c.frontend.typeconv import TypeConverter
from paal.tools.c.ir import IR_I32
from paal.tools.c.ir import IR_I64
from paal.tools.c.ir import IR_PTR
from paal.tools.c.ir import AggType
from paal.tools.c.ir import AtomicCas
from paal.tools.c.ir import AtomicFence
from paal.tools.c.ir import AtomicLoad
from paal.tools.c.ir import AtomicRmw
from paal.tools.c.ir import AtomicRmwKind
from paal.tools.c.ir import AtomicStore
from paal.tools.c.ir import BinOp
from paal.tools.c.ir import BinOpKind
from paal.tools.c.ir import Blit
from paal.tools.c.ir import Branch
from paal.tools.c.ir import Call
from paal.tools.c.ir import CallArg
from paal.tools.c.ir import Cast
from paal.tools.c.ir import CmpOp
from paal.tools.c.ir import CmpPred
from paal.tools.c.ir import DataBytes
from paal.tools.c.ir import DataFloat
from paal.tools.c.ir import DataInt
from paal.tools.c.ir import DataItem
from paal.tools.c.ir import DataZero
from paal.tools.c.ir import FloatConst
from paal.tools.c.ir import IntConst
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrGlobal
from paal.tools.c.ir import IrModule
from paal.tools.c.ir import IrParam
from paal.tools.c.ir import IrType
from paal.tools.c.ir import IrValue
from paal.tools.c.ir import Jump
from paal.tools.c.ir import Linkage
from paal.tools.c.ir import Load
from paal.tools.c.ir import MemoryOrder
from paal.tools.c.ir import PtrAdd
from paal.tools.c.ir import Reg
from paal.tools.c.ir import Return
from paal.tools.c.ir import ScalarType
from paal.tools.c.ir import Store
from paal.tools.c.ir import Switch
from paal.tools.c.ir import SymAddr
from paal.tools.c.ir import UnaryOp
from paal.tools.c.ir import UnaryOpKind
from paal.tools.c.ir import ZeroMem
from paal.tools.c.types import C_VOID_PTR
from paal.tools.c.types import CType
from paal.tools.c.types import FloatType
from paal.tools.c.types import PtrType
from paal.tools.c.types import VoidType
from paal.tools.c.types import as_int_type
from paal.tools.c.types import decay_type
from paal.tools.c.types import is_float_type
from paal.tools.c.types import is_integer_type
from paal.tools.c.types import strip_atomic
from paal.utils import check
from paal.utils import dataclasses as dc

from ..errors import LowerError
from ..sema.nodes import SAddrOf
from ..sema.nodes import SAssign
from ..sema.nodes import SAtomicKind
from ..sema.nodes import SAtomicOp
from ..sema.nodes import SAugAssign
from ..sema.nodes import SBinOp
from ..sema.nodes import SBinOpKind
from ..sema.nodes import SBoolOp
from ..sema.nodes import SBreak
from ..sema.nodes import SCall
from ..sema.nodes import SCast
from ..sema.nodes import SCmpOp
from ..sema.nodes import SCompare
from ..sema.nodes import SConst
from ..sema.nodes import SContinue
from ..sema.nodes import SCStr
from ..sema.nodes import SDeref
from ..sema.nodes import SDrop
from ..sema.nodes import SEnumMatch
from ..sema.nodes import SExpr
from ..sema.nodes import SExprStmt
from ..sema.nodes import SField
from ..sema.nodes import SFn
from ..sema.nodes import SForRange
from ..sema.nodes import SGlobal
from ..sema.nodes import SGlobalRef
from ..sema.nodes import SIf
from ..sema.nodes import SIfExp
from ..sema.nodes import SIndex
from ..sema.nodes import SIndirectCall
from ..sema.nodes import SMatch
from ..sema.nodes import SModule
from ..sema.nodes import SMove
from ..sema.nodes import SReturn
from ..sema.nodes import SStackAlloc
from ..sema.nodes import SStmt
from ..sema.nodes import SStructInit
from ..sema.nodes import SUnary
from ..sema.nodes import SUnaryOp
from ..sema.nodes import SVar
from ..sema.nodes import SVarDecl
from ..sema.nodes import SWhile
from ..sema.nodes import SWith
from ..sema.nodes import SZeroInit
from ..sema.types import S_I64
from ..sema.types import S_U32
from ..sema.types import ArraySType
from ..sema.types import AtomicSType
from ..sema.types import PtrSType
from ..sema.types import RefSType
from ..sema.types import SemaTypeSystem
from ..sema.types import StructSType
from ..sema.types import SType
from ..sema.types import VoidSType
from ..sema.types import decay_st
from ..sema.types import strip_atomic_st


##


_BINOP_MAP: ta.Mapping[SBinOpKind, BinOpKind] = frozendict({
    SBinOpKind.ADD: BinOpKind.ADD,
    SBinOpKind.SUB: BinOpKind.SUB,
    SBinOpKind.MUL: BinOpKind.MUL,
    SBinOpKind.DIV: BinOpKind.DIV,
    SBinOpKind.REM: BinOpKind.REM,
    SBinOpKind.AND: BinOpKind.AND,
    SBinOpKind.OR: BinOpKind.OR,
    SBinOpKind.XOR: BinOpKind.XOR,
    SBinOpKind.SHL: BinOpKind.SHL,
    SBinOpKind.SHR: BinOpKind.SHR,
})

_CMP_MAP: ta.Mapping[SCmpOp, CmpPred] = frozendict({
    SCmpOp.EQ: CmpPred.EQ,
    SCmpOp.NE: CmpPred.NE,
    SCmpOp.LT: CmpPred.LT,
    SCmpOp.LE: CmpPred.LE,
    SCmpOp.GT: CmpPred.GT,
    SCmpOp.GE: CmpPred.GE,
})


@dc.dataclass(frozen=True, slots=True)
class _RaiiExit:
    guard_slot: Reg
    exit_fn: str
    ret_ir: IrType


class CirEmitter:
    """Emits a `paal.tools.c.ir.IrModule` mechanically from a typed `SModule`."""

    def __init__(self, type_sys: SemaTypeSystem) -> None:
        super().__init__()

        self._types = type_sys
        self._layout = type_sys.layout
        self._typeconv = TypeConverter(layout=self._layout, records=type_sys.records)

        self._globals_list: list[IrGlobal] = []
        self._string_pool: dict[bytes, str] = {}
        self._extern_syms: set[str] = set()

        self._fb: FunctionIrBuilder | None = None
        self._cur_ret_ty: SType = StructSType('', record_ref=None)  # type: ignore[arg-type]
        self._locals: dict[str, tuple[Reg, SType]] = {}
        self._break_stack: list[tuple[str, int]] = []
        self._continue_stack: list[tuple[str, int]] = []
        self._raii_scopes: list[list[_RaiiExit]] = []

    @property
    def typeconv(self) -> TypeConverter:
        return self._typeconv

    def emit_module(self, mod: SModule) -> IrModule:
        self._globals_list = []
        self._string_pool = {}
        self._extern_syms = set(mod.extern_symbols)

        for sg in mod.globals_:
            self._emit_global(sg)

        ir_fns: list[IrFunction] = []
        defined_names: set[str] = set()
        for fn in mod.functions:
            ir_fns.append(self._emit_function(fn))
            defined_names.add(fn.name)

        return IrModule(
            name=mod.name,
            target=mod.target,
            typedefs=self._typeconv.typedefs(),
            globals_=tuple(self._globals_list),
            functions=tuple(ir_fns),
            extern_symbols=frozenset(self._extern_syms - defined_names),
        )

    def _ctype(self, ty: SType) -> CType:
        return self._types.to_ctype(ty)

    def _emit_global(self, sg: SGlobal) -> None:
        if sg.extern:
            self._extern_syms.add(sg.name)
            return

        cty = self._ctype(sg.ty)
        al = max(self._layout.align_of(cty), sg.align or 1)
        sz = self._layout.size_of(cty)
        items: tuple[DataItem, ...]

        if sg.init is None or sg.init == 0:
            items = (DataZero(sz),)
        elif is_float_type(strip_atomic(cty)):
            items = (DataFloat(sz, float(sg.init)),)
        else:
            items = (DataInt(sz, int(sg.init)),)

        self._globals_list.append(IrGlobal(
            name=sg.name,
            align=al,
            linkage=Linkage.EXTERNAL if sg.export else Linkage.INTERNAL,
            readonly=sg.const and not sg.thread_local,
            thread_local=sg.thread_local,
            items=items,
        ))

    def _emit_function(self, fn: SFn) -> IrFunction:
        ret_ir = self._typeconv.to_ir_type(self._ctype(fn.ret_ty))
        ir_params: list[IrParam] = []
        for idx, p in enumerate(fn.params):
            pname = f'p_{p.name}_{idx}'
            ir_params.append(IrParam(pname, self._typeconv.to_ir_type(self._ctype(p.ty))))

        fb = FunctionIrBuilder(
            name=fn.name,
            ret_ty=ret_ir,
            params=ir_params,
            linkage=Linkage.EXTERNAL if fn.export else Linkage.INTERNAL,
            vararg=False,
            is_inline=fn.inline,
            is_constructor=fn.constructor,
            constructor_priority=fn.constructor_priority,
            is_destructor=fn.destructor,
            destructor_priority=fn.destructor_priority,
        )

        self._fb = fb
        self._cur_ret_ty = fn.ret_ty
        self._locals = {}
        self._break_stack = []
        self._continue_stack = []
        self._raii_scopes = [[]]

        try:
            for idx, p in enumerate(fn.params):
                ir_p = ir_params[idx]
                cty = self._ctype(p.ty)
                slot = fb.alloca(self._layout.size_of(cty), self._layout.align_of(cty), prefix=f'a_{p.name}_')
                if isinstance(ir_p.ty, AggType):
                    fb.emit(Blit(dst=slot, src=Reg(ir_p.name, ir_p.ty), size=ir_p.ty.size))
                else:
                    sty = check.isinstance(ir_p.ty, ScalarType)
                    fb.emit(Store(addr=slot, value=Reg(ir_p.name, sty), store_ty=sty))
                self._locals[p.name] = (slot, p.ty)

            for stmt in fn.body:
                if fb.is_terminated:
                    break
                self._emit_stmt(stmt)

            if not fb.is_terminated:
                self._emit_raii_down_to(0)
        finally:
            self._raii_scopes.clear()
            self._fb = None

        return fb.finish(implicit_zero_return=(fn.name == 'main'))

    def _cur_fb(self) -> FunctionIrBuilder:
        return check.not_none(self._fb)

    ##
    # RAII cleanup emission.

    def _emit_raii_down_to(self, depth: int) -> None:
        fb = self._cur_fb()
        for sc in reversed(self._raii_scopes[depth:]):
            for entry in reversed(sc):
                if fb.is_terminated:
                    return
                res = None if isinstance(entry.ret_ir, ScalarType) and entry.ret_ir.kind.value == 'void' else fb.fresh_reg(entry.ret_ir, prefix='raii_')  # noqa: E501
                fb.emit(Call(
                    res,
                    SymAddr(entry.exit_fn, extern=False),
                    (CallArg(entry.guard_slot, IR_PTR),),
                    entry.ret_ir,
                ))

    def _has_active_raii(self) -> bool:
        return any(self._raii_scopes)

    ##
    # Statements.

    def _emit_stmt(self, stmt: SStmt) -> None:
        fb = self._cur_fb()

        if isinstance(stmt, SExprStmt):
            self._emit_expr(stmt.expr)
            return

        if isinstance(stmt, SVarDecl):
            cty = self._ctype(stmt.ty)
            slot = fb.alloca(self._layout.size_of(cty), self._layout.align_of(cty), prefix=f'v_{stmt.name}_')
            self._locals[stmt.name] = (slot, stmt.ty)
            if stmt.init is None:
                fb.emit(ZeroMem(slot, self._layout.size_of(cty)))
            else:
                v = self._emit_expr(stmt.init)
                self._store_to_addr(slot, stmt.ty, v, stmt.init.ty)
            return

        if isinstance(stmt, SAssign):
            v = self._emit_expr(stmt.value)
            addr, l_ty = self._emit_lval_addr(stmt.target)
            self._store_to_addr(addr, l_ty, v, stmt.value.ty)
            return

        if isinstance(stmt, SAugAssign):
            addr, l_ty = self._emit_lval_addr(stmt.target)
            cur = self._load_from_addr(addr, l_ty)
            rhs = self._emit_expr(stmt.value)
            res = self._emit_binop_values(
                stmt.op,
                cur,
                strip_atomic_st(l_ty),
                rhs,
                stmt.value.ty,
                stmt.common_ty,
                stmt.ptr_stride,
                0,
            )
            self._store_to_addr(addr, l_ty, res, stmt.common_ty)
            return

        if isinstance(stmt, SDrop):
            if stmt.exit_fn is not None and stmt.exit_sig is not None:
                slot, vty = self._locals[stmt.var_name]
                ptr_arg: IrValue = self._load_from_addr(slot, vty) if isinstance(vty, RefSType) else slot
                ret_ir = self._typeconv.to_ir_type(self._ctype(stmt.exit_sig.ret))
                drop_res: Reg | None = (
                    None if isinstance(stmt.exit_sig.ret, VoidSType) else fb.fresh_reg(ret_ir, prefix='drop_')
                )
                fb.emit(Call(drop_res, SymAddr(stmt.exit_fn, extern=False), (CallArg(ptr_arg, IR_PTR),), ret_ir))
            return

        if isinstance(stmt, SReturn):
            if stmt.value is None or isinstance(self._cur_ret_ty, VoidSType):
                if stmt.value is not None:
                    self._emit_expr(stmt.value)
                self._emit_raii_down_to(0)
                fb.terminate(Return(None))
                return

            val = self._emit_expr(stmt.value)
            if isinstance(self._cur_ret_ty, StructSType):
                ret_v = val
                if self._has_active_raii():
                    sz = self._types.size_of(self._cur_ret_ty)
                    al = self._types.align_of(self._cur_ret_ty)
                    tmp = fb.alloca(sz, al, prefix='ret_tmp_')
                    fb.emit(Blit(dst=tmp, src=ret_v, size=sz))
                    ret_v = tmp
                self._emit_raii_down_to(0)
                fb.terminate(Return(ret_v))
                return

            conv = self._convert(val, stmt.value.ty, self._cur_ret_ty)
            self._emit_raii_down_to(0)
            fb.terminate(Return(conv))
            return

        if isinstance(stmt, SIf):
            cond = self._to_cond_i32(self._emit_expr(stmt.cond), stmt.cond.ty)
            t_suf = '.unlikely' if stmt.hint == 'unlikely' else ''
            f_suf = '.unlikely' if stmt.hint == 'likely' else ''
            then_lbl = fb.fresh_label('if_t_') + t_suf
            end_lbl = fb.fresh_label('if_e_')
            if stmt.orelse:
                else_lbl = fb.fresh_label('if_f_') + f_suf
                fb.terminate(Branch(cond, then_lbl, else_lbl))
                fb.switch_to(then_lbl)
                for s in stmt.body:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s)
                if not fb.is_terminated:
                    fb.terminate(Jump(end_lbl))
                fb.switch_to(else_lbl)
                for s in stmt.orelse:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s)
                if not fb.is_terminated:
                    fb.terminate(Jump(end_lbl))
            else:
                fb.terminate(Branch(cond, then_lbl, end_lbl))
                fb.switch_to(then_lbl)
                for s in stmt.body:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s)
                if not fb.is_terminated:
                    fb.terminate(Jump(end_lbl))
            fb.switch_to(end_lbl)
            return

        if isinstance(stmt, SWhile):
            cond_lbl = fb.fresh_label('wh_c_')
            body_lbl = fb.fresh_label('wh_b_')
            end_lbl = fb.fresh_label('wh_e_')
            fb.terminate(Jump(cond_lbl))
            fb.switch_to(cond_lbl)
            cond = self._to_cond_i32(self._emit_expr(stmt.cond), stmt.cond.ty)
            fb.terminate(Branch(cond, body_lbl, end_lbl))
            depth = len(self._raii_scopes)
            self._break_stack.append((end_lbl, depth))
            self._continue_stack.append((cond_lbl, depth))
            try:
                fb.switch_to(body_lbl)
                for s in stmt.body:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s)
                if not fb.is_terminated:
                    fb.terminate(Jump(cond_lbl))
            finally:
                self._break_stack.pop()
                self._continue_stack.pop()
            fb.switch_to(end_lbl)
            return

        if isinstance(stmt, SForRange):
            start_v = self._convert(self._emit_expr(stmt.start), stmt.start.ty, S_I64)
            stop_v = self._convert(self._emit_expr(stmt.stop), stmt.stop.ty, S_I64)
            step_v = self._convert(self._emit_expr(stmt.step), stmt.step.ty, S_I64)

            if stmt.var_name in self._locals:
                islot, ity = self._locals[stmt.var_name]
            else:
                ity = stmt.var_ty
                islot = fb.alloca(8, 8, prefix=f'v_{stmt.var_name}_')
                self._locals[stmt.var_name] = (islot, ity)
            self._store_to_addr(islot, ity, start_v, S_I64)

            cond_lbl = fb.fresh_label('for_c_')
            body_lbl = fb.fresh_label('for_b_')
            step_lbl = fb.fresh_label('for_s_')
            end_lbl = fb.fresh_label('for_e_')

            fb.terminate(Jump(cond_lbl))
            fb.switch_to(cond_lbl)
            cur_i = self._convert(self._load_from_addr(islot, ity), ity, S_I64)
            cmp_r = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(cmp_r, CmpPred.GT if stmt.step_negative else CmpPred.LT, cur_i, stop_v))
            fb.terminate(Branch(cmp_r, body_lbl, end_lbl))

            depth = len(self._raii_scopes)
            self._break_stack.append((end_lbl, depth))
            self._continue_stack.append((step_lbl, depth))
            try:
                fb.switch_to(body_lbl)
                for s in stmt.body:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s)
                if not fb.is_terminated:
                    fb.terminate(Jump(step_lbl))
            finally:
                self._break_stack.pop()
                self._continue_stack.pop()

            fb.switch_to(step_lbl)
            cur_i2 = self._convert(self._load_from_addr(islot, ity), ity, S_I64)
            nxt = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(nxt, BinOpKind.ADD, cur_i2, step_v))
            self._store_to_addr(islot, ity, nxt, S_I64)
            fb.terminate(Jump(cond_lbl))
            fb.switch_to(end_lbl)
            return

        if isinstance(stmt, SMatch):
            subj = self._convert(self._emit_expr(stmt.subject), stmt.subject.ty, S_I64)
            end_lbl = fb.fresh_label('m_end_')
            default_lbl = fb.fresh_label('m_def_') if stmt.default_body is not None else end_lbl
            cases: list[tuple[int, str]] = []
            arm_labels: list[tuple[str, tuple[SStmt, ...]]] = []
            for c in stmt.cases:
                lbl = fb.fresh_label('m_case_')
                for cv in c.values:
                    cases.append((cv, lbl))
                arm_labels.append((lbl, c.body))
            if stmt.default_body is not None:
                arm_labels.append((default_lbl, stmt.default_body))
            fb.terminate(Switch(subj, tuple(cases), default_lbl))
            for lbl, body in arm_labels:
                fb.switch_to(lbl)
                for s in body:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s)
                if not fb.is_terminated:
                    fb.terminate(Jump(end_lbl))
            fb.switch_to(end_lbl)
            return

        if isinstance(stmt, SEnumMatch):
            self._emit_enum_match(stmt)
            return

        if isinstance(stmt, SWith):
            self._raii_scopes.append([])
            saved_vars: dict[str, tuple[Reg, SType] | None] = {}
            try:
                for it in stmt.items:
                    gv = self._emit_expr(it.guard_expr)
                    sz = self._types.size_of(it.guard_ty)
                    al = self._types.align_of(it.guard_ty)
                    gslot = fb.alloca(sz, al, prefix='guard_')
                    fb.emit(Blit(dst=gslot, src=gv, size=sz))

                    if it.enter_fn is not None and it.enter_sig is not None:
                        er_ir = self._typeconv.to_ir_type(self._ctype(it.enter_sig.ret))
                        eres = None if isinstance(it.enter_sig.ret, VoidSType) else fb.fresh_reg(er_ir, prefix='ent_')
                        fb.emit(Call(eres, SymAddr(it.enter_fn, extern=False), (CallArg(gslot, IR_PTR),), er_ir))

                    if it.var_name is not None and it.var_ty is not None:
                        saved_vars[it.var_name] = self._locals.get(it.var_name)
                        pslot = fb.alloca(8, 8, prefix=f'v_{it.var_name}_')
                        fb.emit(Store(pslot, gslot, IR_PTR))
                        self._locals[it.var_name] = (pslot, it.var_ty)

                    if it.exit_fn is not None and it.exit_sig is not None:
                        ex_ret = self._typeconv.to_ir_type(self._ctype(it.exit_sig.ret))
                        self._raii_scopes[-1].append(_RaiiExit(
                            guard_slot=gslot,
                            exit_fn=it.exit_fn,
                            ret_ir=ex_ret,
                        ))

                for s in stmt.body:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s)

                if not fb.is_terminated:
                    self._emit_raii_down_to(len(self._raii_scopes) - 1)
            finally:
                self._raii_scopes.pop()
                for vn, prev in saved_vars.items():
                    if prev is None:
                        self._locals.pop(vn, None)
                    else:
                        self._locals[vn] = prev
            return

        if isinstance(stmt, SBreak):
            lbl, depth = self._break_stack[-1]
            self._emit_raii_down_to(depth)
            fb.terminate(Jump(lbl))
            return

        if isinstance(stmt, SContinue):
            lbl, depth = self._continue_stack[-1]
            self._emit_raii_down_to(depth)
            fb.terminate(Jump(lbl))
            return

        raise LowerError(f'unsupported semantic statement in CirEmitter: {type(stmt).__name__}')

    def _emit_enum_match(self, stmt: SEnumMatch) -> None:
        fb = self._cur_fb()
        subj_ptr = self._emit_expr(stmt.subject)
        tag_val = self._convert(self._load_from_addr(subj_ptr, S_U32), S_U32, S_I64)

        end_lbl = fb.fresh_label('em_end_')
        default_lbl = fb.fresh_label('em_def_') if stmt.default_body is not None else end_lbl

        cases: list[tuple[int, str]] = []
        arm_labels: list[tuple[str, ta.Any]] = []
        for arm in stmt.arms:
            lbl = fb.fresh_label(f'em_{arm.variant_name}_')
            cases.append((arm.tag, lbl))
            arm_labels.append((lbl, arm))

        fb.terminate(Switch(tag_val, tuple(cases), default_lbl))

        for lbl, arm in arm_labels:
            fb.switch_to(lbl)
            saved_binding: tuple[Reg, SType] | None = None

            if arm.binding_name is not None and arm.binding_ty is not None:
                saved_binding = self._locals.get(arm.binding_name)
                b_cty = self._ctype(arm.binding_ty)
                bslot = fb.alloca(
                    self._layout.size_of(b_cty),
                    self._layout.align_of(b_cty),
                    prefix=f'v_{arm.binding_name}_',
                )
                if arm.payload_offset == 0:
                    paddr: IrValue = subj_ptr
                else:
                    paddr = fb.fresh_reg(IR_PTR)
                    fb.emit(PtrAdd(paddr, subj_ptr, IntConst(arm.payload_offset, IR_I64)))
                pval = self._load_from_addr(paddr, arm.binding_ty)
                self._store_to_addr(bslot, arm.binding_ty, pval, arm.binding_ty)
                self._locals[arm.binding_name] = (bslot, arm.binding_ty)

            for s in arm.body:
                if fb.is_terminated:
                    break
                self._emit_stmt(s)

            if arm.binding_name is not None:
                if saved_binding is None:
                    self._locals.pop(arm.binding_name, None)
                else:
                    self._locals[arm.binding_name] = saved_binding

            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))

        if stmt.default_body is not None:
            fb.switch_to(default_lbl)
            for s in stmt.default_body:
                if fb.is_terminated:
                    break
                self._emit_stmt(s)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))

        fb.switch_to(end_lbl)

    ##
    # Expressions & lvalues.

    def _emit_lval_addr(self, expr: SExpr) -> tuple[IrValue, SType]:
        fb = self._cur_fb()

        if isinstance(expr, SVar):
            slot, ty = self._locals[expr.name]
            return slot, ty

        if isinstance(expr, SGlobalRef):
            return SymAddr(expr.name, extern=expr.extern, thread_local=expr.thread_local), expr.ty

        if isinstance(expr, SField):
            if expr.via_ptr:
                base_addr = self._emit_expr(expr.base)
            else:
                base_addr, _ = self._emit_lval_addr(expr.base)
            if expr.offset == 0:
                return base_addr, expr.ty
            faddr = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(faddr, base_addr, IntConst(expr.offset, IR_I64)))
            return faddr, expr.ty

        if isinstance(expr, SIndex):
            base_v = self._emit_expr(expr.base)
            idx_v = self._convert(self._emit_expr(expr.index), expr.index.ty, S_I64)
            off: IrValue = idx_v
            if expr.stride != 1:
                sc = fb.fresh_reg(IR_I64)
                fb.emit(BinOp(sc, BinOpKind.MUL, idx_v, IntConst(expr.stride, IR_I64)))
                off = sc
            eaddr = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(eaddr, base_v, off))
            return eaddr, expr.ty

        if isinstance(expr, SDeref):
            return self._emit_expr(expr.ptr), expr.ty

        raise LowerError(f'expression is not addressable in CirEmitter: {type(expr).__name__}')

    def _load_from_addr(self, addr: IrValue, ty: SType) -> IrValue:
        fb = self._cur_fb()
        if isinstance(ty, (StructSType, ArraySType)):
            return addr
        is_atom = isinstance(ty, AtomicSType)
        raw = strip_atomic_st(ty)
        ir_ty = self._typeconv.to_ir_scalar(self._ctype(raw))
        res = fb.fresh_reg(ir_ty)
        if is_atom:
            fb.emit(AtomicLoad(res, addr, ir_ty, MemoryOrder.SEQ_CST))
        else:
            fb.emit(Load(res, addr, ir_ty))
        return res

    def _store_to_addr(self, addr: IrValue, dst_ty: SType, val: IrValue, src_ty: SType) -> None:
        fb = self._cur_fb()
        if isinstance(dst_ty, StructSType):
            fb.emit(Blit(dst=addr, src=val, size=self._types.size_of(dst_ty)))
            return
        is_atom = isinstance(dst_ty, AtomicSType)
        raw = strip_atomic_st(dst_ty)
        conv = self._convert(val, src_ty, raw)
        ir_ty = self._typeconv.to_ir_scalar(self._ctype(raw))
        if is_atom:
            fb.emit(AtomicStore(addr, conv, ir_ty, MemoryOrder.SEQ_CST))
        else:
            fb.emit(Store(addr, conv, ir_ty))

    def _emit_expr(self, expr: SExpr) -> IrValue:
        fb = self._cur_fb()

        if isinstance(expr, SConst):
            ir_ty = self._typeconv.to_ir_scalar(self._ctype(expr.ty))
            if isinstance(expr.value, float):
                return FloatConst(expr.value, ir_ty)
            if isinstance(expr.value, bool):
                return IntConst(1 if expr.value else 0, ir_ty)
            return IntConst(int(expr.value or 0), ir_ty)

        if isinstance(expr, SCStr):
            raw = expr.text.encode('utf-8') + b'\x00'
            sym = self._string_pool.get(raw)
            if sym is None:
                sym = f'.Lllstr_{len(self._string_pool)}'
                self._string_pool[raw] = sym
                self._globals_list.append(IrGlobal(
                    name=sym,
                    align=1,
                    linkage=Linkage.INTERNAL,
                    readonly=True,
                    items=(DataBytes(raw),),
                ))
            return SymAddr(sym, extern=False)

        if isinstance(expr, SGlobalRef) and expr.is_function:
            if expr.extern:
                self._extern_syms.add(expr.name)
            return SymAddr(expr.name, extern=expr.extern)

        if isinstance(expr, (SVar, SGlobalRef, SField, SIndex, SDeref)):
            addr, ty = self._emit_lval_addr(expr)
            return self._load_from_addr(addr, ty)

        if isinstance(expr, SAddrOf):
            if isinstance(expr.target, (SVar, SGlobalRef, SField, SIndex, SDeref)):
                addr, _ = self._emit_lval_addr(expr.target)
                return addr
            # Temporary struct value (e.g. `Foo(1).method()`): already represented as stack slot address.
            return self._emit_expr(expr.target)

        if isinstance(expr, SMove):
            return self._emit_expr(expr.target)

        if isinstance(expr, SUnary):
            ov = self._emit_expr(expr.operand)
            if expr.op is SUnaryOp.NOT:
                c32 = self._to_cond_i32(ov, expr.operand.ty)
                res = fb.fresh_reg(IR_I32)
                fb.emit(CmpOp(res, CmpPred.EQ, c32, IntConst(0, IR_I32)))
                return res
            ir_ty = self._typeconv.to_ir_scalar(self._ctype(expr.ty))
            res = fb.fresh_reg(ir_ty)
            kind = UnaryOpKind.NEG if expr.op is SUnaryOp.NEG else UnaryOpKind.BITNOT
            fb.emit(UnaryOp(res, kind, ov))
            return res

        if isinstance(expr, SBinOp):
            lv = self._emit_expr(expr.lhs)
            rv = self._emit_expr(expr.rhs)
            return self._emit_binop_values(
                expr.op,
                lv,
                expr.lhs.ty,
                rv,
                expr.rhs.ty,
                expr.ty,
                expr.ptr_stride,
                expr.ptr_diff_stride,
            )

        if isinstance(expr, SBoolOp):
            slot = fb.alloca(4, 4, prefix='bo_')
            end_lbl = fb.fresh_label('bo_end_')
            for idx, v_expr in enumerate(expr.values):
                c = self._to_cond_i32(self._emit_expr(v_expr), v_expr.ty)
                fb.emit(Store(slot, c, IR_I32))
                if idx + 1 < len(expr.values):
                    nxt_lbl = fb.fresh_label('bo_nxt_')
                    fb.terminate(Branch(c, nxt_lbl, end_lbl) if expr.is_and else Branch(c, end_lbl, nxt_lbl))
                    fb.switch_to(nxt_lbl)
            fb.terminate(Jump(end_lbl))
            fb.switch_to(end_lbl)
            res = fb.fresh_reg(IR_I32)
            fb.emit(Load(res, slot, IR_I32))
            return res

        if isinstance(expr, SCompare):
            left_v = self._emit_expr(expr.operands[0])
            left_ty = expr.operands[0].ty
            acc: IrValue | None = None
            for op, r_expr, cty in zip(expr.ops, expr.operands[1:], expr.common_tys):
                right_v = self._emit_expr(r_expr)
                lc = self._convert(left_v, left_ty, cty)
                rc = self._convert(right_v, r_expr.ty, cty)
                r = fb.fresh_reg(IR_I32)
                fb.emit(CmpOp(r, _CMP_MAP[op], lc, rc))
                if acc is None:
                    acc = r
                else:
                    r2 = fb.fresh_reg(IR_I32)
                    fb.emit(BinOp(r2, BinOpKind.AND, acc, r))
                    acc = r2
                left_v = right_v
                left_ty = r_expr.ty
            return check.not_none(acc)

        if isinstance(expr, SIfExp):
            cond = self._to_cond_i32(self._emit_expr(expr.cond), expr.cond.ty)
            t_lbl = fb.fresh_label('ix_t_')
            f_lbl = fb.fresh_label('ix_f_')
            e_lbl = fb.fresh_label('ix_e_')
            ix_cty = self._ctype(expr.ty)
            slot = fb.alloca(self._layout.size_of(ix_cty), self._layout.align_of(ix_cty), prefix='ix_')
            fb.terminate(Branch(cond, t_lbl, f_lbl))
            fb.switch_to(t_lbl)
            tv = self._emit_expr(expr.if_true)
            self._store_to_addr(slot, expr.ty, tv, expr.if_true.ty)
            fb.terminate(Jump(e_lbl))
            fb.switch_to(f_lbl)
            fv = self._emit_expr(expr.if_false)
            self._store_to_addr(slot, expr.ty, fv, expr.if_false.ty)
            fb.terminate(Jump(e_lbl))
            fb.switch_to(e_lbl)
            return self._load_from_addr(slot, expr.ty)

        if isinstance(expr, SCall):
            if expr.is_extern:
                self._extern_syms.add(expr.callee_name)
            return self._emit_call(
                SymAddr(expr.callee_name, extern=expr.is_extern),
                expr.args,
                expr.callee_sig.params,
                expr.callee_sig.ret,
                expr.callee_sig.vararg,
            )

        if isinstance(expr, SIndirectCall):
            callee_v = self._emit_expr(expr.callee)
            return self._emit_call(
                callee_v,
                expr.args,
                expr.callee_sig.params,
                expr.callee_sig.ret,
                expr.callee_sig.vararg,
            )

        if isinstance(expr, SStructInit):
            sz = self._types.size_of(expr.ty)
            al = self._types.align_of(expr.ty)
            slot = fb.alloca(sz, al, prefix=f'st_{expr.struct_name}_')
            fb.emit(ZeroMem(slot, sz))
            for fi in expr.field_inits:
                fv = self._emit_expr(fi.value)
                if fi.offset == 0:
                    faddr: IrValue = slot
                else:
                    faddr = fb.fresh_reg(IR_PTR)
                    fb.emit(PtrAdd(faddr, slot, IntConst(fi.offset, IR_I64)))
                self._store_to_addr(faddr, fi.ty, fv, fi.value.ty)
            return slot

        if isinstance(expr, SCast):
            v = self._emit_expr(expr.value)
            return self._convert(v, expr.value.ty, expr.ty)

        if isinstance(expr, SZeroInit):
            z_cty = self._ctype(expr.ty)
            sz = self._layout.size_of(z_cty)
            al = self._layout.align_of(z_cty)
            slot = fb.alloca(sz, al, prefix='z_')
            fb.emit(ZeroMem(slot, sz))
            if isinstance(expr.ty, (StructSType, ArraySType)):
                return slot
            return self._load_from_addr(slot, expr.ty)

        if isinstance(expr, SStackAlloc):
            return fb.alloca(expr.size, expr.align, prefix='sa_')

        if isinstance(expr, SAtomicOp):
            return self._emit_atomic(expr)

        raise LowerError(f'unsupported semantic expression in CirEmitter: {type(expr).__name__}')

    def _emit_binop_values(
            self,
            op: SBinOpKind,
            lv: IrValue,
            lty: SType,
            rv: IrValue,
            rty: SType,
            out_ty: SType,
            ptr_stride: int,
            ptr_diff_stride: int,
    ) -> IrValue:
        fb = self._cur_fb()

        if ptr_stride:
            idx = self._convert(rv, rty, S_I64)
            if ptr_stride != 1:
                sc = fb.fresh_reg(IR_I64)
                fb.emit(BinOp(sc, BinOpKind.MUL, idx, IntConst(ptr_stride, IR_I64)))
                idx = sc
            if op is SBinOpKind.SUB:
                neg = fb.fresh_reg(IR_I64)
                fb.emit(UnaryOp(neg, UnaryOpKind.NEG, idx))
                idx = neg
            res = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(res, lv, idx))
            return res

        if ptr_diff_stride:
            li = self._convert(lv, lty, S_I64)
            ri = self._convert(rv, rty, S_I64)
            diff = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(diff, BinOpKind.SUB, li, ri))
            if ptr_diff_stride == 1:
                return diff
            q = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(q, BinOpKind.DIV, diff, IntConst(ptr_diff_stride, IR_I64)))
            return q

        lc = self._convert(lv, lty, out_ty)
        rc = self._convert(rv, rty, out_ty)
        ir_ty = self._typeconv.to_ir_scalar(self._ctype(out_ty))
        res = fb.fresh_reg(ir_ty)
        fb.emit(BinOp(res, _BINOP_MAP[op], lc, rc))
        return res

    def _emit_call(
            self,
            callee: IrValue,
            args: tuple[SExpr, ...],
            param_specs: tuple[tuple[str | None, SType], ...],
            ret_ty: SType,
            vararg: bool,
    ) -> IrValue:
        fb = self._cur_fb()
        cargs: list[CallArg] = []
        for idx, arg_expr in enumerate(args):
            av = self._emit_expr(arg_expr)
            if idx < len(param_specs):
                pty = param_specs[idx][1]
                cv = self._convert(av, arg_expr.ty, pty)
                cargs.append(CallArg(cv, self._typeconv.to_ir_type(self._ctype(pty))))
            else:
                dty = decay_st(arg_expr.ty)
                cargs.append(CallArg(av, self._typeconv.to_ir_type(self._ctype(dty))))

        ret_ir = self._typeconv.to_ir_type(self._ctype(ret_ty))
        res = None if isinstance(ret_ty, VoidSType) else fb.fresh_reg(ret_ir, prefix='call_')
        va_start = len(param_specs) if vararg else None
        fb.emit(Call(res, callee, tuple(cargs), ret_ir, vararg_start=va_start))
        return res if res is not None else IntConst(0, IR_I32)

    def _emit_atomic(self, expr: SAtomicOp) -> IrValue:
        fb = self._cur_fb()

        if expr.kind is SAtomicKind.FENCE:
            fb.emit(AtomicFence(expr.order))
            return IntConst(0, IR_I32)

        ptr_expr = check.not_none(expr.ptr)
        pv = self._emit_expr(ptr_expr)

        if expr.kind is SAtomicKind.LOAD:
            vir = self._typeconv.to_ir_scalar(self._ctype(expr.ty))
            res = fb.fresh_reg(vir)
            fb.emit(AtomicLoad(res, pv, vir, expr.order))
            return res

        pt = check.not_none(decay_st(ptr_expr.ty))
        elem_ty = strip_atomic_st(pt.elem) if isinstance(pt, (PtrSType, RefSType)) else expr.ty
        vir = self._typeconv.to_ir_scalar(self._ctype(elem_ty))

        if expr.kind is SAtomicKind.STORE:
            ve = check.not_none(expr.value)
            vv = self._convert(self._emit_expr(ve), ve.ty, elem_ty)
            fb.emit(AtomicStore(pv, vv, vir, expr.order))
            return IntConst(0, IR_I32)

        if expr.kind in (SAtomicKind.ADD, SAtomicKind.SUB, SAtomicKind.XCHG):
            ve = check.not_none(expr.value)
            vv = self._convert(self._emit_expr(ve), ve.ty, elem_ty)
            rmw_kind = {
                SAtomicKind.ADD: AtomicRmwKind.ADD,
                SAtomicKind.SUB: AtomicRmwKind.SUB,
                SAtomicKind.XCHG: AtomicRmwKind.XCHG,
            }[expr.kind]
            res = fb.fresh_reg(vir)
            fb.emit(AtomicRmw(res, rmw_kind, pv, vv, vir, expr.order))
            return res

        if expr.kind is SAtomicKind.CAS:
            exp_e = check.not_none(expr.expected_ptr)
            des_e = check.not_none(expr.value)
            exp_v = self._emit_expr(exp_e)
            des_v = self._convert(self._emit_expr(des_e), des_e.ty, elem_ty)
            res = fb.fresh_reg(IR_I32)
            fb.emit(AtomicCas(res, pv, exp_v, des_v, vir, False, expr.order, expr.fail_order))
            return res

        raise LowerError(f'unsupported atomic op: {expr.kind}')

    ##
    # Type conversion helpers.

    def _to_cond_i32(self, val: IrValue, ty: SType) -> IrValue:
        fb = self._cur_fb()
        ir_ty = self._typeconv.to_ir_scalar(decay_type(self._ctype(ty)))
        zero: IrValue = FloatConst(0.0, ir_ty) if ir_ty.is_float else IntConst(0, ir_ty)
        res = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(res, CmpPred.NE, val, zero))
        return res

    def _convert(self, val: IrValue, src_ty: SType, dst_ty: SType) -> IrValue:
        clean_src = strip_atomic_st(decay_st(src_ty))
        clean_dst = strip_atomic_st(dst_ty)

        if isinstance(clean_dst, StructSType):
            return val

        src_cty = strip_atomic(decay_type(self._ctype(clean_src)))
        dst_cty = strip_atomic(self._ctype(clean_dst))

        if isinstance(dst_cty, VoidType):
            return val

        dst_ir = self._typeconv.to_ir_scalar(dst_cty)
        cur_ir = val.ty if isinstance(val, (Reg, IntConst, FloatConst)) else IR_PTR

        if src_cty == dst_cty and cur_ir == dst_ir:
            return val

        if isinstance(val, IntConst):
            dst_int = as_int_type(dst_cty)
            if isinstance(dst_cty, FloatType):
                return FloatConst(float(val.value), dst_ir)
            if dst_int is not None and dst_int.is_bool:
                return IntConst(1 if val.value != 0 else 0, dst_ir)
            if is_integer_type(dst_cty) or isinstance(dst_cty, PtrType):
                return IntConst(val.value, dst_ir)

        if isinstance(val, FloatConst):
            if isinstance(dst_cty, FloatType):
                return FloatConst(val.value, dst_ir)

        src_ir = self._typeconv.to_ir_scalar(src_cty if not isinstance(src_cty, VoidType) else C_VOID_PTR)
        dst_int = as_int_type(dst_cty)
        fb = self._cur_fb()

        if dst_int is not None and dst_int.is_bool:
            res = fb.fresh_reg(dst_ir)
            fb.emit(Cast(res, val, dst_ir, to_bool=True))
            return res

        if src_ir == dst_ir:
            return val

        res = fb.fresh_reg(dst_ir)
        fb.emit(Cast(res, val, dst_ir, to_bool=False))
        return res
