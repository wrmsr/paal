"""
`SModule` -> `paal.tools.c.ir.IrModule` backend (`CirEmitter`) composing `TypeConverter` and `CirExprEmitter`.
"""
from paal.tools.c.frontend.builder import FunctionIrBuilder
from paal.tools.c.frontend.typeconv import TypeConverter
from paal.tools.c.ir import IR_I32
from paal.tools.c.ir import IR_I64
from paal.tools.c.ir import IR_PTR
from paal.tools.c.ir import AggType
from paal.tools.c.ir import BinOp
from paal.tools.c.ir import BinOpKind
from paal.tools.c.ir import Blit
from paal.tools.c.ir import Branch
from paal.tools.c.ir import Call
from paal.tools.c.ir import CallArg
from paal.tools.c.ir import CmpOp
from paal.tools.c.ir import CmpPred
from paal.tools.c.ir import DataFloat
from paal.tools.c.ir import DataInt
from paal.tools.c.ir import DataItem
from paal.tools.c.ir import DataZero
from paal.tools.c.ir import IntConst
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrGlobal
from paal.tools.c.ir import IrModule
from paal.tools.c.ir import IrParam
from paal.tools.c.ir import IrValue
from paal.tools.c.ir import Jump
from paal.tools.c.ir import Linkage
from paal.tools.c.ir import PtrAdd
from paal.tools.c.ir import Reg
from paal.tools.c.ir import Return
from paal.tools.c.ir import ScalarType
from paal.tools.c.ir import Store
from paal.tools.c.ir import Switch
from paal.tools.c.ir import SymAddr
from paal.tools.c.ir import ZeroMem
from paal.tools.c.types import is_float_type
from paal.tools.c.types import strip_atomic
from paal.utils import check

from ...errors import LowerError
from ...sema.nodes import SAssign
from ...sema.nodes import SAugAssign
from ...sema.nodes import SBlock
from ...sema.nodes import SBreak
from ...sema.nodes import SBreakBlock
from ...sema.nodes import SContinue
from ...sema.nodes import SDrop
from ...sema.nodes import SEnumMatch
from ...sema.nodes import SEnumMatchArm
from ...sema.nodes import SExprStmt
from ...sema.nodes import SFn
from ...sema.nodes import SForRange
from ...sema.nodes import SGlobal
from ...sema.nodes import SIf
from ...sema.nodes import SMatch
from ...sema.nodes import SModule
from ...sema.nodes import SReturn
from ...sema.nodes import SStmt
from ...sema.nodes import SVarDecl
from ...sema.nodes import SWhile
from ...sema.nodes import SWith
from ...sema.types import S_I64
from ...sema.types import S_U32
from ...sema.types import RefSType
from ...sema.types import SemaTypeSystem
from ...sema.types import StructSType
from ...sema.types import SType
from ...sema.types import VoidSType
from ...sema.types import strip_atomic_st
from .exprs import CirExprEmitter
from .state import CirFnState
from .state import CirModuleState
from .state import CirRaiiExit


##


class CirEmitter:
    """Emits a `paal.tools.c.ir.IrModule` mechanically from a typed `SModule`."""

    def __init__(
            self,
            type_sys: SemaTypeSystem,
            *,
            typeconv: TypeConverter | None = None,
            expr_emitter: CirExprEmitter | None = None,
    ) -> None:
        super().__init__()

        self._types = type_sys
        self._layout = type_sys.layout
        self._typeconv = (
            typeconv
            if typeconv is not None
            else TypeConverter(layout=self._layout, records=type_sys.records)
        )
        self._exprs = (
            expr_emitter
            if expr_emitter is not None
            else CirExprEmitter(types=self._types, typeconv=self._typeconv)
        )

    @property
    def typeconv(self) -> TypeConverter:
        return self._typeconv

    def emit_module(self, mod: SModule) -> IrModule:
        mod_st = CirModuleState(
            globals_list=[],
            string_pool={},
            extern_syms=set(mod.extern_symbols),
        )

        for sg in mod.globals_:
            self._emit_global(sg, mod_st)

        ir_fns: list[IrFunction] = []
        defined_names: set[str] = set()
        for fn in mod.functions:
            ir_fns.append(self._emit_function(fn, mod_st))
            defined_names.add(fn.name)

        return IrModule(
            name=mod.name,
            target=mod.target,
            typedefs=self._typeconv.typedefs(),
            globals_=tuple(mod_st.globals_list),
            functions=tuple(ir_fns),
            extern_symbols=frozenset(mod_st.extern_syms - defined_names),
        )

    def _emit_global(self, sg: SGlobal, mod_st: CirModuleState) -> None:
        if sg.extern:
            mod_st.extern_syms.add(sg.name)
            return

        cty = self._types.to_ctype(sg.ty)
        al = max(self._layout.align_of(cty), sg.align or 1)
        sz = self._layout.size_of(cty)
        items: tuple[DataItem, ...]

        if sg.init is None or sg.init == 0:
            items = (DataZero(sz),)
        elif is_float_type(strip_atomic(cty)):
            items = (DataFloat(sz, float(sg.init)),)
        else:
            items = (DataInt(sz, int(sg.init)),)

        mod_st.globals_list.append(IrGlobal(
            name=sg.name,
            align=al,
            linkage=Linkage.EXTERNAL if sg.export else Linkage.INTERNAL,
            readonly=sg.const and not sg.thread_local,
            thread_local=sg.thread_local,
            items=items,
        ))

    def _emit_function(self, fn: SFn, mod_st: CirModuleState) -> IrFunction:
        ret_ir = self._typeconv.to_ir_type(self._types.to_ctype(fn.ret_ty))
        ir_params = [
            IrParam(f'p_{p.name}_{idx}', self._typeconv.to_ir_type(self._types.to_ctype(p.ty)))
            for idx, p in enumerate(fn.params)
        ]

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

        fn_st = CirFnState(
            fb=fb,
            ret_ty=fn.ret_ty,
            locals={},
            break_stack=[],
            continue_stack=[],
            raii_scopes=[[]],
        )

        for idx, p in enumerate(fn.params):
            ir_p = ir_params[idx]
            cty = self._types.to_ctype(p.ty)
            slot = fb.alloca(self._layout.size_of(cty), self._layout.align_of(cty), prefix=f'a_{p.name}_')
            if isinstance(ir_p.ty, AggType):
                fb.emit(Blit(dst=slot, src=Reg(ir_p.name, ir_p.ty), size=ir_p.ty.size))
            else:
                sty = check.isinstance(ir_p.ty, ScalarType)
                fb.emit(Store(addr=slot, value=Reg(ir_p.name, sty), store_ty=sty))
            fn_st.locals[p.name] = (slot, p.ty)

        for stmt in fn.body:
            if fb.is_terminated:
                break
            self._emit_stmt(stmt, fn_st, mod_st)

        if not fb.is_terminated:
            self._emit_raii_down_to(0, fn_st)

        return fb.finish(implicit_zero_return=(fn.name == 'main'))

    def _emit_raii_down_to(self, depth: int, fn_st: CirFnState) -> None:
        fb = fn_st.fb
        for sc in reversed(fn_st.raii_scopes[depth:]):
            for entry in reversed(sc):
                if fb.is_terminated:
                    return
                res = (
                    None
                    if isinstance(entry.ret_ir, ScalarType) and entry.ret_ir.kind.value == 'void'
                    else fb.fresh_reg(entry.ret_ir, prefix='raii_')
                )
                fb.emit(Call(
                    res,
                    SymAddr(entry.exit_fn, extern=False),
                    (CallArg(entry.guard_slot, IR_PTR),),
                    entry.ret_ir,
                ))

    ##
    # Statements.

    def _emit_stmt(self, stmt: SStmt, fn_st: CirFnState, mod_st: CirModuleState) -> None:
        fb = fn_st.fb

        if isinstance(stmt, SExprStmt):
            self._exprs.emit_expr(stmt.expr, fn_st, mod_st)
            return

        if isinstance(stmt, SVarDecl):
            cty = self._types.to_ctype(stmt.ty)
            slot = fb.alloca(self._layout.size_of(cty), self._layout.align_of(cty), prefix=f'v_{stmt.name}_')
            fn_st.locals[stmt.name] = (slot, stmt.ty)
            if stmt.init is None:
                fb.emit(ZeroMem(slot, self._layout.size_of(cty)))
            else:
                v = self._exprs.emit_expr(stmt.init, fn_st, mod_st)
                self._exprs.store_to_addr(slot, stmt.ty, v, stmt.init.ty, fn_st)
            return

        if isinstance(stmt, SAssign):
            v = self._exprs.emit_expr(stmt.value, fn_st, mod_st)
            addr, l_ty = self._exprs.emit_lval_addr(stmt.target, fn_st, mod_st)
            self._exprs.store_to_addr(addr, l_ty, v, stmt.value.ty, fn_st)
            return

        if isinstance(stmt, SAugAssign):
            addr, l_ty = self._exprs.emit_lval_addr(stmt.target, fn_st, mod_st)
            cur = self._exprs.load_from_addr(addr, l_ty, fn_st)
            rhs = self._exprs.emit_expr(stmt.value, fn_st, mod_st)
            res = self._exprs.emit_binop_values(
                stmt.op,
                cur,
                strip_atomic_st(l_ty),
                rhs,
                stmt.value.ty,
                stmt.common_ty,
                stmt.ptr_stride,
                0,
                fn_st,
            )
            self._exprs.store_to_addr(addr, l_ty, res, stmt.common_ty, fn_st)
            return

        if isinstance(stmt, SDrop):
            if stmt.exit_fn is not None and stmt.exit_sig is not None:
                slot, vty = fn_st.locals[stmt.var_name]
                ptr_arg: IrValue = self._exprs.load_from_addr(slot, vty, fn_st) if isinstance(vty, RefSType) else slot
                ret_ir = self._typeconv.to_ir_type(self._types.to_ctype(stmt.exit_sig.ret))
                drop_res: Reg | None = (
                    None if isinstance(stmt.exit_sig.ret, VoidSType) else fb.fresh_reg(ret_ir, prefix='drop_')
                )
                fb.emit(Call(drop_res, SymAddr(stmt.exit_fn, extern=False), (CallArg(ptr_arg, IR_PTR),), ret_ir))
            return

        if isinstance(stmt, SReturn):
            self._emit_return(stmt, fn_st, mod_st)
            return

        if isinstance(stmt, SIf):
            self._emit_if(stmt, fn_st, mod_st)
            return

        if isinstance(stmt, SWhile):
            self._emit_while(stmt, fn_st, mod_st)
            return

        if isinstance(stmt, SForRange):
            self._emit_for_range(stmt, fn_st, mod_st)
            return

        if isinstance(stmt, SMatch):
            self._emit_match(stmt, fn_st, mod_st)
            return

        if isinstance(stmt, SEnumMatch):
            self._emit_enum_match(stmt, fn_st, mod_st)
            return

        if isinstance(stmt, SWith):
            self._emit_with(stmt, fn_st, mod_st)
            return

        if isinstance(stmt, SBlock):
            self._emit_block(stmt, fn_st, mod_st)
            return

        if isinstance(stmt, SBreakBlock):
            for lbl_name, end_lbl, depth in reversed(fn_st.block_stack):
                if lbl_name == stmt.label:
                    self._emit_raii_down_to(depth, fn_st)
                    fb.terminate(Jump(end_lbl))
                    return
            raise LowerError(f'unknown SBlock label in CirEmitter: {stmt.label!r}')

        if isinstance(stmt, SBreak):
            lbl, depth = fn_st.break_stack[-1]
            self._emit_raii_down_to(depth, fn_st)
            fb.terminate(Jump(lbl))
            return

        if isinstance(stmt, SContinue):
            lbl, depth = fn_st.continue_stack[-1]
            self._emit_raii_down_to(depth, fn_st)
            fb.terminate(Jump(lbl))
            return

        raise LowerError(f'unsupported semantic statement in CirEmitter: {type(stmt).__name__}')

    def _emit_return(self, stmt: SReturn, fn_st: CirFnState, mod_st: CirModuleState) -> None:
        fb = fn_st.fb
        if stmt.value is None or isinstance(fn_st.ret_ty, VoidSType):
            if stmt.value is not None:
                self._exprs.emit_expr(stmt.value, fn_st, mod_st)
            self._emit_raii_down_to(0, fn_st)
            fb.terminate(Return(None))
            return

        val = self._exprs.emit_expr(stmt.value, fn_st, mod_st)
        if isinstance(fn_st.ret_ty, StructSType):
            ret_v = val
            if fn_st.has_active_raii():
                sz = self._types.size_of(fn_st.ret_ty)
                al = self._types.align_of(fn_st.ret_ty)
                tmp = fb.alloca(sz, al, prefix='ret_tmp_')
                fb.emit(Blit(dst=tmp, src=ret_v, size=sz))
                ret_v = tmp
            self._emit_raii_down_to(0, fn_st)
            fb.terminate(Return(ret_v))
            return

        conv = self._exprs.convert(val, stmt.value.ty, fn_st.ret_ty, fn_st)
        self._emit_raii_down_to(0, fn_st)
        fb.terminate(Return(conv))

    def _emit_if(self, stmt: SIf, fn_st: CirFnState, mod_st: CirModuleState) -> None:
        fb = fn_st.fb
        cond = self._exprs.to_cond_i32(self._exprs.emit_expr(stmt.cond, fn_st, mod_st), stmt.cond.ty, fn_st)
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
                self._emit_stmt(s, fn_st, mod_st)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))

            fb.switch_to(else_lbl)
            for s in stmt.orelse:
                if fb.is_terminated:
                    break
                self._emit_stmt(s, fn_st, mod_st)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))
        else:
            fb.terminate(Branch(cond, then_lbl, end_lbl))
            fb.switch_to(then_lbl)
            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._emit_stmt(s, fn_st, mod_st)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))

        fb.switch_to(end_lbl)

    def _emit_while(self, stmt: SWhile, fn_st: CirFnState, mod_st: CirModuleState) -> None:
        fb = fn_st.fb
        cond_lbl = fb.fresh_label('wh_c_')
        body_lbl = fb.fresh_label('wh_b_')
        end_lbl = fb.fresh_label('wh_e_')

        fb.terminate(Jump(cond_lbl))
        fb.switch_to(cond_lbl)
        cond = self._exprs.to_cond_i32(self._exprs.emit_expr(stmt.cond, fn_st, mod_st), stmt.cond.ty, fn_st)
        fb.terminate(Branch(cond, body_lbl, end_lbl))

        depth = len(fn_st.raii_scopes)
        fn_st.break_stack.append((end_lbl, depth))
        fn_st.continue_stack.append((cond_lbl, depth))
        try:
            fb.switch_to(body_lbl)
            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._emit_stmt(s, fn_st, mod_st)
            if not fb.is_terminated:
                fb.terminate(Jump(cond_lbl))
        finally:
            fn_st.break_stack.pop()
            fn_st.continue_stack.pop()

        fb.switch_to(end_lbl)

    def _emit_for_range(self, stmt: SForRange, fn_st: CirFnState, mod_st: CirModuleState) -> None:
        fb = fn_st.fb
        start_v = self._exprs.convert(self._exprs.emit_expr(stmt.start, fn_st, mod_st), stmt.start.ty, S_I64, fn_st)
        stop_v = self._exprs.convert(self._exprs.emit_expr(stmt.stop, fn_st, mod_st), stmt.stop.ty, S_I64, fn_st)
        step_v = self._exprs.convert(self._exprs.emit_expr(stmt.step, fn_st, mod_st), stmt.step.ty, S_I64, fn_st)

        if stmt.var_name in fn_st.locals:
            islot, ity = fn_st.locals[stmt.var_name]
        else:
            ity = stmt.var_ty
            islot = fb.alloca(8, 8, prefix=f'v_{stmt.var_name}_')
            fn_st.locals[stmt.var_name] = (islot, ity)

        self._exprs.store_to_addr(islot, ity, start_v, S_I64, fn_st)

        cond_lbl = fb.fresh_label('for_c_')
        body_lbl = fb.fresh_label('for_b_')
        step_lbl = fb.fresh_label('for_s_')
        end_lbl = fb.fresh_label('for_e_')

        fb.terminate(Jump(cond_lbl))
        fb.switch_to(cond_lbl)
        cur_i = self._exprs.convert(self._exprs.load_from_addr(islot, ity, fn_st), ity, S_I64, fn_st)
        cmp_r = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(cmp_r, CmpPred.GT if stmt.step_negative else CmpPred.LT, cur_i, stop_v))
        fb.terminate(Branch(cmp_r, body_lbl, end_lbl))

        depth = len(fn_st.raii_scopes)
        fn_st.break_stack.append((end_lbl, depth))
        fn_st.continue_stack.append((step_lbl, depth))
        try:
            fb.switch_to(body_lbl)
            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._emit_stmt(s, fn_st, mod_st)
            if not fb.is_terminated:
                fb.terminate(Jump(step_lbl))
        finally:
            fn_st.break_stack.pop()
            fn_st.continue_stack.pop()

        fb.switch_to(step_lbl)
        cur_i2 = self._exprs.convert(self._exprs.load_from_addr(islot, ity, fn_st), ity, S_I64, fn_st)
        nxt = fb.fresh_reg(IR_I64)
        fb.emit(BinOp(nxt, BinOpKind.ADD, cur_i2, step_v))
        self._exprs.store_to_addr(islot, ity, nxt, S_I64, fn_st)
        fb.terminate(Jump(cond_lbl))
        fb.switch_to(end_lbl)

    def _emit_block(self, stmt: SBlock, fn_st: CirFnState, mod_st: CirModuleState) -> None:
        fb = fn_st.fb
        end_lbl = fb.fresh_label(f'blk_{stmt.label}_end_')
        fn_st.block_stack.append((stmt.label, end_lbl, len(fn_st.raii_scopes)))
        try:
            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._emit_stmt(s, fn_st, mod_st)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))
        finally:
            fn_st.block_stack.pop()
        fb.switch_to(end_lbl)

    def _emit_match(self, stmt: SMatch, fn_st: CirFnState, mod_st: CirModuleState) -> None:
        fb = fn_st.fb
        raw_subj = self._exprs.emit_expr(stmt.subject, fn_st, mod_st)
        subj = self._exprs.convert(raw_subj, stmt.subject.ty, S_I64, fn_st)
        end_lbl = fb.fresh_label('m_end_')
        has_guards = any(c.guard is not None for c in stmt.cases)

        if not has_guards:
            default_lbl = fb.fresh_label('m_def_') if stmt.default_body is not None else end_lbl
            cases: list[tuple[int, str]] = []
            arm_labels: list[tuple[str, tuple[SStmt, ...]]] = []

            for c in stmt.cases:
                lbl = fb.fresh_label('m_case_')
                for cv in c.values:
                    cases.append((cv, lbl))
                arm_labels.append((lbl, c.body))

            fb.terminate(Switch(subj, tuple(cases), default_lbl))
            for lbl, body in arm_labels:
                fb.switch_to(lbl)
                for s in body:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s, fn_st, mod_st)
                if not fb.is_terminated:
                    fb.terminate(Jump(end_lbl))

            if stmt.default_body is not None:
                fb.switch_to(default_lbl)
                self._emit_match_default(stmt, raw_subj, fn_st, mod_st, end_lbl)
            fb.switch_to(end_lbl)
            return

        for c in stmt.cases:
            body_lbl = fb.fresh_label('m_case_')
            next_lbl = fb.fresh_label('m_next_')
            for vi, cv in enumerate(c.values):
                cm = fb.fresh_reg(IR_I32)
                fb.emit(CmpOp(cm, CmpPred.EQ, subj, IntConst(cv, IR_I64)))
                if vi + 1 < len(c.values):
                    sub_next = fb.fresh_label('m_or_')
                    fb.terminate(Branch(cm, body_lbl, sub_next))
                    fb.switch_to(sub_next)
                else:
                    fb.terminate(Branch(cm, body_lbl, next_lbl))

            fb.switch_to(body_lbl)
            if c.guard is not None:
                gv = self._exprs.to_cond_i32(self._exprs.emit_expr(c.guard, fn_st, mod_st), c.guard.ty, fn_st)
                ok_lbl = fb.fresh_label('m_gok_')
                fb.terminate(Branch(gv, ok_lbl, next_lbl))
                fb.switch_to(ok_lbl)
            for s in c.body:
                if fb.is_terminated:
                    break
                self._emit_stmt(s, fn_st, mod_st)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))
            fb.switch_to(next_lbl)

        if stmt.default_body is not None:
            self._emit_match_default(stmt, raw_subj, fn_st, mod_st, end_lbl)
        elif not fb.is_terminated:
            fb.terminate(Jump(end_lbl))

        fb.switch_to(end_lbl)

    def _emit_match_default(
            self,
            stmt: SMatch,
            raw_subj: IrValue,
            fn_st: CirFnState,
            mod_st: CirModuleState,
            end_lbl: str,
    ) -> None:
        fb = fn_st.fb
        saved: tuple[Reg, SType] | None = None
        if stmt.default_binding_name is not None:
            saved = fn_st.locals.get(stmt.default_binding_name)
            bty = stmt.subject.ty
            b_cty = self._types.to_ctype(bty)
            bslot = fb.alloca(self._layout.size_of(b_cty), self._layout.align_of(b_cty), prefix=f'v_{stmt.default_binding_name}_')  # noqa: E501
            self._exprs.store_to_addr(bslot, bty, raw_subj, bty, fn_st)
            fn_st.locals[stmt.default_binding_name] = (bslot, bty)
        try:
            for s in check.not_none(stmt.default_body):
                if fb.is_terminated:
                    break
                self._emit_stmt(s, fn_st, mod_st)
        finally:
            if stmt.default_binding_name is not None:
                if saved is None:
                    fn_st.locals.pop(stmt.default_binding_name, None)
                else:
                    fn_st.locals[stmt.default_binding_name] = saved
        if not fb.is_terminated:
            fb.terminate(Jump(end_lbl))

    def _bind_enum_arm(
            self,
            arm: SEnumMatchArm,
            subj_ptr: IrValue,
            fn_st: CirFnState,
    ) -> dict[str, tuple[Reg, SType] | None]:
        fb = fn_st.fb
        saved: dict[str, tuple[Reg, SType] | None] = {}

        if arm.binding_name is not None and arm.binding_ty is not None:
            saved[arm.binding_name] = fn_st.locals.get(arm.binding_name)
            b_cty = self._types.to_ctype(arm.binding_ty)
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
            if arm.by_ref:
                fb.emit(Store(bslot, paddr, IR_PTR))
            else:
                pval = self._exprs.load_from_addr(paddr, arm.binding_ty, fn_st)
                self._exprs.store_to_addr(bslot, arm.binding_ty, pval, arm.binding_ty, fn_st)
            fn_st.locals[arm.binding_name] = (bslot, arm.binding_ty)

        for sname, sty_, foff in arm.sub_bindings:
            saved.setdefault(sname, fn_st.locals.get(sname))
            s_cty = self._types.to_ctype(sty_)
            sslot = fb.alloca(self._layout.size_of(s_cty), self._layout.align_of(s_cty), prefix=f'v_{sname}_')
            if foff == 0:
                faddr: IrValue = subj_ptr
            else:
                faddr = fb.fresh_reg(IR_PTR)
                fb.emit(PtrAdd(faddr, subj_ptr, IntConst(foff, IR_I64)))
            fval = self._exprs.load_from_addr(faddr, sty_, fn_st)
            self._exprs.store_to_addr(sslot, sty_, fval, sty_, fn_st)
            fn_st.locals[sname] = (sslot, sty_)

        return saved

    def _restore_enum_arm(self, saved: dict[str, tuple[Reg, SType] | None], fn_st: CirFnState) -> None:
        for bname, prev in saved.items():
            if prev is None:
                fn_st.locals.pop(bname, None)
            else:
                fn_st.locals[bname] = prev

    def _emit_enum_match(self, stmt: SEnumMatch, fn_st: CirFnState, mod_st: CirModuleState) -> None:
        fb = fn_st.fb
        subj_ptr = self._exprs.emit_expr(stmt.subject, fn_st, mod_st)
        tag_val = self._exprs.convert(self._exprs.load_from_addr(subj_ptr, S_U32, fn_st), S_U32, S_I64, fn_st)
        end_lbl = fb.fresh_label('em_end_')
        has_guards = any(arm.guard is not None for arm in stmt.arms)

        if not has_guards:
            default_lbl = fb.fresh_label('em_def_') if stmt.default_body is not None else end_lbl
            cases: list[tuple[int, str]] = []
            arm_labels: list[tuple[str, SEnumMatchArm]] = []

            for arm in stmt.arms:
                lbl = fb.fresh_label(f'em_{arm.variant_name}_')
                cases.append((arm.tag, lbl))
                for etg in arm.extra_tags:
                    cases.append((etg, lbl))
                arm_labels.append((lbl, arm))

            fb.terminate(Switch(tag_val, tuple(cases), default_lbl))

            for lbl, arm in arm_labels:
                fb.switch_to(lbl)
                saved = self._bind_enum_arm(arm, subj_ptr, fn_st)
                try:
                    for s in arm.body:
                        if fb.is_terminated:
                            break
                        self._emit_stmt(s, fn_st, mod_st)
                finally:
                    self._restore_enum_arm(saved, fn_st)
                if not fb.is_terminated:
                    fb.terminate(Jump(end_lbl))

            if stmt.default_body is not None:
                fb.switch_to(default_lbl)
                for s in stmt.default_body:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s, fn_st, mod_st)
                if not fb.is_terminated:
                    fb.terminate(Jump(end_lbl))

            fb.switch_to(end_lbl)
            return

        for arm in stmt.arms:
            all_tags = (arm.tag, *arm.extra_tags)
            arm_lbl = fb.fresh_label(f'em_{arm.variant_name}_')
            next_lbl = fb.fresh_label('em_next_')
            for ti, tg in enumerate(all_tags):
                cm = fb.fresh_reg(IR_I32)
                fb.emit(CmpOp(cm, CmpPred.EQ, tag_val, IntConst(tg, IR_I64)))
                if ti + 1 < len(all_tags):
                    sub_next = fb.fresh_label('em_or_')
                    fb.terminate(Branch(cm, arm_lbl, sub_next))
                    fb.switch_to(sub_next)
                else:
                    fb.terminate(Branch(cm, arm_lbl, next_lbl))

            fb.switch_to(arm_lbl)
            saved = self._bind_enum_arm(arm, subj_ptr, fn_st)
            try:
                if arm.guard is not None:
                    gv = self._exprs.to_cond_i32(self._exprs.emit_expr(arm.guard, fn_st, mod_st), arm.guard.ty, fn_st)
                    ok_lbl = fb.fresh_label('em_gok_')
                    fb.terminate(Branch(gv, ok_lbl, next_lbl))
                    fb.switch_to(ok_lbl)
                for s in arm.body:
                    if fb.is_terminated:
                        break
                    self._emit_stmt(s, fn_st, mod_st)
            finally:
                self._restore_enum_arm(saved, fn_st)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))
            fb.switch_to(next_lbl)

        if stmt.default_body is not None:
            for s in stmt.default_body:
                if fb.is_terminated:
                    break
                self._emit_stmt(s, fn_st, mod_st)
        if not fb.is_terminated:
            fb.terminate(Jump(end_lbl))

        fb.switch_to(end_lbl)

    def _emit_with(self, stmt: SWith, fn_st: CirFnState, mod_st: CirModuleState) -> None:
        fb = fn_st.fb
        fn_st.raii_scopes.append([])
        saved_vars: dict[str, tuple[Reg, SType] | None] = {}

        try:
            for it in stmt.items:
                gv = self._exprs.emit_expr(it.guard_expr, fn_st, mod_st)
                sz = self._types.size_of(it.guard_ty)
                al = self._types.align_of(it.guard_ty)
                gslot = fb.alloca(sz, al, prefix='guard_')
                fb.emit(Blit(dst=gslot, src=gv, size=sz))

                if it.enter_fn is not None and it.enter_sig is not None:
                    er_ir = self._typeconv.to_ir_type(self._types.to_ctype(it.enter_sig.ret))
                    eres = None if isinstance(it.enter_sig.ret, VoidSType) else fb.fresh_reg(er_ir, prefix='ent_')
                    fb.emit(Call(eres, SymAddr(it.enter_fn, extern=False), (CallArg(gslot, IR_PTR),), er_ir))

                if it.var_name is not None and it.var_ty is not None:
                    saved_vars[it.var_name] = fn_st.locals.get(it.var_name)
                    pslot = fb.alloca(8, 8, prefix=f'v_{it.var_name}_')
                    fb.emit(Store(pslot, gslot, IR_PTR))
                    fn_st.locals[it.var_name] = (pslot, it.var_ty)

                if it.exit_fn is not None and it.exit_sig is not None:
                    ex_ret = self._typeconv.to_ir_type(self._types.to_ctype(it.exit_sig.ret))
                    fn_st.raii_scopes[-1].append(CirRaiiExit(
                        guard_slot=gslot,
                        exit_fn=it.exit_fn,
                        ret_ir=ex_ret,
                    ))

            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._emit_stmt(s, fn_st, mod_st)

            if not fb.is_terminated:
                self._emit_raii_down_to(len(fn_st.raii_scopes) - 1, fn_st)
        finally:
            fn_st.raii_scopes.pop()
            for vn, prev in saved_vars.items():
                if prev is None:
                    fn_st.locals.pop(vn, None)
                else:
                    fn_st.locals[vn] = prev
