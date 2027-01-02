"""
Expression, lvalue, call, atomic, and type-conversion lowering (`CirExprEmitter`) for `x.llpy2.backends.cir`.
"""
import typing as ta

from paal.tools.c.frontend.typeconv import TypeConverter
from paal.tools.c.ir import IR_I32
from paal.tools.c.ir import IR_I64
from paal.tools.c.ir import IR_PTR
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
from paal.tools.c.ir import FloatConst
from paal.tools.c.ir import IntConst
from paal.tools.c.ir import IrValue
from paal.tools.c.ir import Jump
from paal.tools.c.ir import Load
from paal.tools.c.ir import MemoryOrder
from paal.tools.c.ir import PtrAdd
from paal.tools.c.ir import Reg
from paal.tools.c.ir import Store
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
from paal.tools.c.types import is_integer_type
from paal.tools.c.types import strip_atomic
from paal.utils import check

from ...errors import LowerError
from ...sema.nodes import SAddrOf
from ...sema.nodes import SAtomicKind
from ...sema.nodes import SAtomicOp
from ...sema.nodes import SBinOp
from ...sema.nodes import SBinOpKind
from ...sema.nodes import SBoolOp
from ...sema.nodes import SCall
from ...sema.nodes import SCast
from ...sema.nodes import SCmpOp
from ...sema.nodes import SCompare
from ...sema.nodes import SConst
from ...sema.nodes import SCStr
from ...sema.nodes import SDeref
from ...sema.nodes import SExpr
from ...sema.nodes import SField
from ...sema.nodes import SGlobalRef
from ...sema.nodes import SIfExp
from ...sema.nodes import SIndex
from ...sema.nodes import SIndirectCall
from ...sema.nodes import SMove
from ...sema.nodes import SStackAlloc
from ...sema.nodes import SStructInit
from ...sema.nodes import SUnary
from ...sema.nodes import SUnaryOp
from ...sema.nodes import SVar
from ...sema.nodes import SZeroInit
from ...sema.types import S_I64
from ...sema.types import ArraySType
from ...sema.types import AtomicSType
from ...sema.types import NoneSType
from ...sema.types import PtrSType
from ...sema.types import RefSType
from ...sema.types import SemaTypeSystem
from ...sema.types import StructSType
from ...sema.types import SType
from ...sema.types import VoidSType
from ...sema.types import decay_st
from ...sema.types import strip_atomic_st
from .state import CirFnState
from .state import CirModuleState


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


class CirExprEmitter:
    """Stateless collaborator emitting `paal.tools.c.ir` expressions, lvalues, calls, and atomics."""

    def __init__(self, *, types: SemaTypeSystem, typeconv: TypeConverter) -> None:
        super().__init__()

        self._types = types
        self._layout = types.layout
        self._typeconv = typeconv

    def _ctype(self, ty: SType) -> CType:
        return self._types.to_ctype(ty)

    def emit_lval_addr(
            self,
            expr: SExpr,
            fn_st: CirFnState,
            mod_st: CirModuleState,
    ) -> tuple[IrValue, SType]:
        fb = fn_st.fb

        if isinstance(expr, SVar):
            slot, ty = fn_st.locals[expr.name]
            return slot, ty

        if isinstance(expr, SGlobalRef):
            return SymAddr(expr.name, extern=expr.extern, thread_local=expr.thread_local), expr.ty

        if isinstance(expr, SField):
            if expr.via_ptr or not isinstance(expr.base, (SVar, SGlobalRef, SField, SIndex, SDeref)):
                base_addr = self.emit_expr(expr.base, fn_st, mod_st)
            else:
                base_addr, _ = self.emit_lval_addr(expr.base, fn_st, mod_st)

            if expr.offset == 0:
                return base_addr, expr.ty

            faddr = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(faddr, base_addr, IntConst(expr.offset, IR_I64)))
            return faddr, expr.ty

        if isinstance(expr, SIndex):
            base_v = self.emit_expr(expr.base, fn_st, mod_st)
            idx_v = self.convert(self.emit_expr(expr.index, fn_st, mod_st), expr.index.ty, S_I64, fn_st)
            off: IrValue = idx_v
            if expr.stride != 1:
                sc = fb.fresh_reg(IR_I64)
                fb.emit(BinOp(sc, BinOpKind.MUL, idx_v, IntConst(expr.stride, IR_I64)))
                off = sc
            eaddr = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(eaddr, base_v, off))
            return eaddr, expr.ty

        if isinstance(expr, SDeref):
            return self.emit_expr(expr.ptr, fn_st, mod_st), expr.ty

        raise LowerError(f'expression is not addressable in CirEmitter: {type(expr).__name__}')

    def load_from_addr(self, addr: IrValue, ty: SType, fn_st: CirFnState) -> IrValue:
        fb = fn_st.fb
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

    def store_to_addr(
            self,
            addr: IrValue,
            dst_ty: SType,
            val: IrValue,
            src_ty: SType,
            fn_st: CirFnState,
    ) -> None:
        fb = fn_st.fb
        if isinstance(dst_ty, StructSType):
            fb.emit(Blit(dst=addr, src=val, size=self._types.size_of(dst_ty)))
            return

        is_atom = isinstance(dst_ty, AtomicSType)
        raw = strip_atomic_st(dst_ty)
        conv = self.convert(val, src_ty, raw, fn_st)
        ir_ty = self._typeconv.to_ir_scalar(self._ctype(raw))

        if is_atom:
            fb.emit(AtomicStore(addr, conv, ir_ty, MemoryOrder.SEQ_CST))
        else:
            fb.emit(Store(addr, conv, ir_ty))

    def emit_expr(self, expr: SExpr, fn_st: CirFnState, mod_st: CirModuleState) -> IrValue:
        fb = fn_st.fb

        if isinstance(expr, SConst):
            if isinstance(expr.ty, (VoidSType, NoneSType)):
                return IntConst(0, IR_PTR)
            ir_ty = self._typeconv.to_ir_scalar(self._ctype(expr.ty))
            if isinstance(expr.value, float):
                return FloatConst(expr.value, ir_ty)
            if isinstance(expr.value, bool):
                return IntConst(1 if expr.value else 0, ir_ty)
            return IntConst(int(expr.value or 0), ir_ty)

        if isinstance(expr, SCStr):
            return SymAddr(mod_st.intern_cstr(expr.text), extern=False)

        if isinstance(expr, SGlobalRef) and expr.is_function:
            if expr.extern:
                mod_st.extern_syms.add(expr.name)
            return SymAddr(expr.name, extern=expr.extern)

        if isinstance(expr, (SVar, SGlobalRef, SField, SIndex, SDeref)):
            addr, ty = self.emit_lval_addr(expr, fn_st, mod_st)
            return self.load_from_addr(addr, ty, fn_st)

        if isinstance(expr, SAddrOf):
            if isinstance(expr.target, (SVar, SGlobalRef, SField, SIndex, SDeref)):
                addr, _ = self.emit_lval_addr(expr.target, fn_st, mod_st)
                return addr
            return self.emit_expr(expr.target, fn_st, mod_st)

        if isinstance(expr, SMove):
            return self.emit_expr(expr.target, fn_st, mod_st)

        if isinstance(expr, SUnary):
            return self._emit_unary(expr, fn_st, mod_st)

        if isinstance(expr, SBinOp):
            lv = self.emit_expr(expr.lhs, fn_st, mod_st)
            rv = self.emit_expr(expr.rhs, fn_st, mod_st)
            return self.emit_binop_values(
                expr.op,
                lv,
                expr.lhs.ty,
                rv,
                expr.rhs.ty,
                expr.ty,
                expr.ptr_stride,
                expr.ptr_diff_stride,
                fn_st,
            )

        if isinstance(expr, SBoolOp):
            return self._emit_boolop(expr, fn_st, mod_st)

        if isinstance(expr, SCompare):
            return self._emit_compare(expr, fn_st, mod_st)

        if isinstance(expr, SIfExp):
            return self._emit_ifexp(expr, fn_st, mod_st)

        if isinstance(expr, SCall):
            if expr.is_extern:
                mod_st.extern_syms.add(expr.callee_name)
            return self._emit_call(
                SymAddr(expr.callee_name, extern=expr.is_extern),
                expr.args,
                expr.callee_sig.params,
                expr.callee_sig.ret,
                expr.callee_sig.vararg,
                fn_st,
                mod_st,
            )

        if isinstance(expr, SIndirectCall):
            callee_v = self.emit_expr(expr.callee, fn_st, mod_st)
            return self._emit_call(
                callee_v,
                expr.args,
                expr.callee_sig.params,
                expr.callee_sig.ret,
                expr.callee_sig.vararg,
                fn_st,
                mod_st,
            )

        if isinstance(expr, SStructInit):
            return self._emit_struct_init(expr, fn_st, mod_st)

        if isinstance(expr, SCast):
            return self.convert(self.emit_expr(expr.value, fn_st, mod_st), expr.value.ty, expr.ty, fn_st)

        if isinstance(expr, SZeroInit):
            z_cty = self._ctype(expr.ty)
            sz = self._layout.size_of(z_cty)
            al = self._layout.align_of(z_cty)
            slot = fb.alloca(sz, al, prefix='z_')
            fb.emit(ZeroMem(slot, sz))
            if isinstance(expr.ty, (StructSType, ArraySType)):
                return slot
            return self.load_from_addr(slot, expr.ty, fn_st)

        if isinstance(expr, SStackAlloc):
            return fb.alloca(expr.size, expr.align, prefix='sa_')

        if isinstance(expr, SAtomicOp):
            return self._emit_atomic(expr, fn_st, mod_st)

        raise LowerError(f'unsupported semantic expression in CirEmitter: {type(expr).__name__}')

    def _emit_unary(self, expr: SUnary, fn_st: CirFnState, mod_st: CirModuleState) -> IrValue:
        fb = fn_st.fb
        ov = self.emit_expr(expr.operand, fn_st, mod_st)

        if expr.op is SUnaryOp.NOT:
            c32 = self.to_cond_i32(ov, expr.operand.ty, fn_st)
            res = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(res, CmpPred.EQ, c32, IntConst(0, IR_I32)))
            return res

        ir_ty = self._typeconv.to_ir_scalar(self._ctype(expr.ty))
        res = fb.fresh_reg(ir_ty)
        kind = UnaryOpKind.NEG if expr.op is SUnaryOp.NEG else UnaryOpKind.BITNOT
        fb.emit(UnaryOp(res, kind, ov))
        return res

    def _emit_boolop(self, expr: SBoolOp, fn_st: CirFnState, mod_st: CirModuleState) -> IrValue:
        fb = fn_st.fb
        slot = fb.alloca(4, 4, prefix='bo_')
        end_lbl = fb.fresh_label('bo_end_')

        for idx, v_expr in enumerate(expr.values):
            c = self.to_cond_i32(self.emit_expr(v_expr, fn_st, mod_st), v_expr.ty, fn_st)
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

    def _emit_compare(self, expr: SCompare, fn_st: CirFnState, mod_st: CirModuleState) -> IrValue:
        fb = fn_st.fb
        left_v = self.emit_expr(expr.operands[0], fn_st, mod_st)
        left_ty = expr.operands[0].ty
        acc: IrValue | None = None

        for op, r_expr, cty in zip(expr.ops, expr.operands[1:], expr.common_tys):
            right_v = self.emit_expr(r_expr, fn_st, mod_st)
            lc = self.convert(left_v, left_ty, cty, fn_st)
            rc = self.convert(right_v, r_expr.ty, cty, fn_st)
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

    def _emit_ifexp(self, expr: SIfExp, fn_st: CirFnState, mod_st: CirModuleState) -> IrValue:
        fb = fn_st.fb
        cond = self.to_cond_i32(self.emit_expr(expr.cond, fn_st, mod_st), expr.cond.ty, fn_st)
        t_lbl = fb.fresh_label('ix_t_')
        f_lbl = fb.fresh_label('ix_f_')
        e_lbl = fb.fresh_label('ix_e_')
        ix_cty = self._ctype(expr.ty)
        slot = fb.alloca(self._layout.size_of(ix_cty), self._layout.align_of(ix_cty), prefix='ix_')

        fb.terminate(Branch(cond, t_lbl, f_lbl))
        fb.switch_to(t_lbl)
        tv = self.emit_expr(expr.if_true, fn_st, mod_st)
        self.store_to_addr(slot, expr.ty, tv, expr.if_true.ty, fn_st)
        fb.terminate(Jump(e_lbl))

        fb.switch_to(f_lbl)
        fv = self.emit_expr(expr.if_false, fn_st, mod_st)
        self.store_to_addr(slot, expr.ty, fv, expr.if_false.ty, fn_st)
        fb.terminate(Jump(e_lbl))

        fb.switch_to(e_lbl)
        return self.load_from_addr(slot, expr.ty, fn_st)

    def _emit_struct_init(self, expr: SStructInit, fn_st: CirFnState, mod_st: CirModuleState) -> IrValue:
        fb = fn_st.fb
        sz = self._types.size_of(expr.ty)
        al = self._types.align_of(expr.ty)
        slot = fb.alloca(sz, al, prefix=f'st_{expr.struct_name}_')
        fb.emit(ZeroMem(slot, sz))

        for fi in expr.field_inits:
            fv = self.emit_expr(fi.value, fn_st, mod_st)
            if fi.offset == 0:
                faddr: IrValue = slot
            else:
                faddr = fb.fresh_reg(IR_PTR)
                fb.emit(PtrAdd(faddr, slot, IntConst(fi.offset, IR_I64)))
            self.store_to_addr(faddr, fi.ty, fv, fi.value.ty, fn_st)

        return slot

    def emit_binop_values(
            self,
            op: SBinOpKind,
            lv: IrValue,
            lty: SType,
            rv: IrValue,
            rty: SType,
            out_ty: SType,
            ptr_stride: int,
            ptr_diff_stride: int,
            fn_st: CirFnState,
    ) -> IrValue:
        fb = fn_st.fb

        if ptr_stride:
            idx = self.convert(rv, rty, S_I64, fn_st)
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
            li = self.convert(lv, lty, S_I64, fn_st)
            ri = self.convert(rv, rty, S_I64, fn_st)
            diff = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(diff, BinOpKind.SUB, li, ri))
            if ptr_diff_stride == 1:
                return diff
            q = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(q, BinOpKind.DIV, diff, IntConst(ptr_diff_stride, IR_I64)))
            return q

        lc = self.convert(lv, lty, out_ty, fn_st)
        rc = self.convert(rv, rty, out_ty, fn_st)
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
            fn_st: CirFnState,
            mod_st: CirModuleState,
    ) -> IrValue:
        fb = fn_st.fb
        cargs: list[CallArg] = []

        for idx, arg_expr in enumerate(args):
            av = self.emit_expr(arg_expr, fn_st, mod_st)
            if idx < len(param_specs):
                pty = param_specs[idx][1]
                cv = self.convert(av, arg_expr.ty, pty, fn_st)
                cargs.append(CallArg(cv, self._typeconv.to_ir_type(self._ctype(pty))))
            else:
                dty = decay_st(arg_expr.ty)
                cargs.append(CallArg(av, self._typeconv.to_ir_type(self._ctype(dty))))

        ret_ir = self._typeconv.to_ir_type(self._ctype(ret_ty))
        res = None if isinstance(ret_ty, VoidSType) else fb.fresh_reg(ret_ir, prefix='call_')
        va_start = len(param_specs) if vararg else None
        fb.emit(Call(res, callee, tuple(cargs), ret_ir, vararg_start=va_start))
        return res if res is not None else IntConst(0, IR_I32)

    def _emit_atomic(self, expr: SAtomicOp, fn_st: CirFnState, mod_st: CirModuleState) -> IrValue:
        fb = fn_st.fb

        if expr.kind is SAtomicKind.FENCE:
            fb.emit(AtomicFence(expr.order))
            return IntConst(0, IR_I32)

        ptr_expr = check.not_none(expr.ptr)
        pv = self.emit_expr(ptr_expr, fn_st, mod_st)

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
            vv = self.convert(self.emit_expr(ve, fn_st, mod_st), ve.ty, elem_ty, fn_st)
            fb.emit(AtomicStore(pv, vv, vir, expr.order))
            return IntConst(0, IR_I32)

        if expr.kind in (SAtomicKind.ADD, SAtomicKind.SUB, SAtomicKind.XCHG):
            ve = check.not_none(expr.value)
            vv = self.convert(self.emit_expr(ve, fn_st, mod_st), ve.ty, elem_ty, fn_st)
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
            exp_v = self.emit_expr(exp_e, fn_st, mod_st)
            des_v = self.convert(self.emit_expr(des_e, fn_st, mod_st), des_e.ty, elem_ty, fn_st)
            res = fb.fresh_reg(IR_I32)
            fb.emit(AtomicCas(res, pv, exp_v, des_v, vir, False, expr.order, expr.fail_order))
            return res

        raise LowerError(f'unsupported atomic op: {expr.kind}')

    ##
    # Type conversion helpers.

    def to_cond_i32(self, val: IrValue, ty: SType, fn_st: CirFnState) -> IrValue:
        fb = fn_st.fb
        ir_ty = self._typeconv.to_ir_scalar(decay_type(self._ctype(ty)))
        zero: IrValue = FloatConst(0.0, ir_ty) if ir_ty.is_float else IntConst(0, ir_ty)
        res = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(res, CmpPred.NE, val, zero))
        return res

    def convert(self, val: IrValue, src_ty: SType, dst_ty: SType, fn_st: CirFnState) -> IrValue:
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

        if isinstance(val, FloatConst) and isinstance(dst_cty, FloatType):
            return FloatConst(val.value, dst_ir)

        src_ir = self._typeconv.to_ir_scalar(src_cty if not isinstance(src_cty, VoidType) else C_VOID_PTR)
        dst_int = as_int_type(dst_cty)
        fb = fn_st.fb

        if dst_int is not None and dst_int.is_bool:
            res = fb.fresh_reg(dst_ir)
            fb.emit(Cast(res, val, dst_ir, to_bool=True))
            return res

        if src_ir == dst_ir:
            return val

        res = fb.fresh_reg(dst_ir)
        fb.emit(Cast(res, val, dst_ir, to_bool=False))
        return res
