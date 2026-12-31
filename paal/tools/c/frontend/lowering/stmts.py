"""C11 + GNU C statement lowering (control flow, loops, switch incl. GNU case ranges, labels, goto, asm barriers)."""
import typing as ta

from .....utils import check
from ...errors import LowerError
from ...ir import IR_I16
from ...ir import IR_I64
from ...ir import IR_PTR
from ...ir import IR_U32
from ...ir import IR_U64
from ...ir import AtomicFence
from ...ir import BinOp
from ...ir import BinOpKind
from ...ir import Blit
from ...ir import Branch
from ...ir import DbgLoc
from ...ir import IntConst
from ...ir import IrValue
from ...ir import Jump
from ...ir import Load
from ...ir import MemoryOrder
from ...ir import PtrAdd
from ...ir import ReadTp
from ...ir import Return
from ...ir import Store
from ...ir import Switch
from ...ir import UnaryOp
from ...ir import UnaryOpKind
from ...parsing import AsmStmt
from ...parsing import BinaryExpr
from ...parsing import BreakStmt
from ...parsing import CallExpr
from ...parsing import CaseStmt
from ...parsing import CompoundStmt
from ...parsing import ComputedGotoStmt
from ...parsing import ContinueStmt
from ...parsing import DeclGroup
from ...parsing import DefaultStmt
from ...parsing import DoWhileStmt
from ...parsing import EmptyStmt
from ...parsing import ExprNode
from ...parsing import ExprStmt
from ...parsing import ForStmt
from ...parsing import GotoStmt
from ...parsing import IdentExpr
from ...parsing import IfStmt
from ...parsing import LabelStmt
from ...parsing import LocalLabelDecl
from ...parsing import ReturnStmt
from ...parsing import StaticAssertNode
from ...parsing import StmtNode
from ...parsing import SwitchStmt
from ...parsing import UnaryExpr
from ...parsing import WhileStmt
from ...types import C_LONG
from ...types import C_UINT
from ...types import C_ULONG
from ...types import C_USHORT
from ...types import C_VOID_PTR
from ...types import RecordRefType
from ...types import VoidType
from .state import LoweringState
from .state import LValue
from .state import SwitchCtx
from .state import TypedVal


##

_TP_READ_MARKERS = (
    'fs:0',
    'fs:[0]',
    'gs:0',
    'gs:[0]',
    'tpidr_el0',
    'tpidrro_el0',
)


def _flip_expect_hint(hint: str | None) -> str | None:
    if hint == 'then_unlikely':
        return 'else_unlikely'
    if hint == 'else_unlikely':
        return 'then_unlikely'
    return None


def _unwrap_expect_cond(cond: ExprNode, state: LoweringState) -> tuple[ExprNode, str | None]:
    """Look through `__builtin_expect` wrappers in a branch condition without widening to `long`."""

    if isinstance(cond, CallExpr) and isinstance(cond.callee, IdentExpr):
        cname = cond.callee.name
        if cname in ('__builtin_expect', '__builtin_expect_with_probability') and len(cond.args) >= 2:
            inner = cond.args[0]
            # Strip common double-negation idioms `!!(x)` used by `likely(x)`/`unlikely(x)` macros.
            if (
                isinstance(inner, UnaryExpr) and
                inner.op == '!' and
                isinstance(inner.operand, UnaryExpr) and
                inner.operand.op == '!'
            ):
                inner = inner.operand.operand
            exp_val = state.const_eval.try_eval_pure_int(cond.args[1])
            if exp_val is not None:
                return inner, ('then_unlikely' if exp_val == 0 else 'else_unlikely')
            return inner, None

    if isinstance(cond, UnaryExpr) and cond.op == '!':
        inner_expr, inner_hint = _unwrap_expect_cond(cond.operand, state)
        if inner_hint is not None or inner_expr is not cond.operand:
            return UnaryExpr(op='!', operand=inner_expr, span=cond.span), _flip_expect_hint(inner_hint)

    if isinstance(cond, BinaryExpr) and cond.op in ('!=', '=='):
        if state.const_eval.try_eval_pure_int(cond.right) == 0:
            inner_expr, inner_hint = _unwrap_expect_cond(cond.left, state)
            if inner_hint is not None:
                if cond.op == '!=':
                    return inner_expr, inner_hint
                return UnaryExpr(op='!', operand=inner_expr, span=cond.span), _flip_expect_hint(inner_hint)
        elif state.const_eval.try_eval_pure_int(cond.left) == 0:
            inner_expr, inner_hint = _unwrap_expect_cond(cond.right, state)
            if inner_hint is not None:
                if cond.op == '!=':
                    return inner_expr, inner_hint
                return UnaryExpr(op='!', operand=inner_expr, span=cond.span), _flip_expect_hint(inner_hint)

    return cond, None


def _expr_calls_cold_or_noreturn(expr: ExprNode, state: LoweringState) -> bool:
    if isinstance(expr, CallExpr) and isinstance(expr.callee, IdentExpr):
        cname = expr.callee.name
        if cname in ('__builtin_unreachable', '__builtin_trap'):
            return True
        sym = state.scopes.lookup_symbol(cname)
        return state.is_cold_symbol(cname, sym)
    return False


def _stmt_is_cold_or_noreturn(stmt: StmtNode, state: LoweringState) -> bool:
    """True when `stmt` directly invokes a `_Noreturn`, `__attribute__((cold))`, or trap/unreachable callee."""

    if isinstance(stmt, ExprStmt):
        return _expr_calls_cold_or_noreturn(stmt.expr, state)

    if isinstance(stmt, CompoundStmt):
        for item in stmt.items[:8]:
            if isinstance(item, ExprStmt) and _expr_calls_cold_or_noreturn(item.expr, state):
                return True
        return False

    return False


class StmtLowerer:
    """Lowers C11 + GNU C statements into basic blocks and terminators on `LoweringState.cur_fb()`."""

    def __init__(
            self,
            state: LoweringState,
            *,
            lower_expr: ta.Callable[[ExprNode], TypedVal],
            lower_lvalue: ta.Callable[[ExprNode], LValue],
            store_lvalue: ta.Callable[[LValue, TypedVal], TypedVal],
            lower_local_decl: ta.Callable[[DeclGroup], None],
            lower_static_assert: ta.Callable[[StaticAssertNode], None],
    ) -> None:
        super().__init__()

        self._s = state
        self._lower_expr = lower_expr
        self._lower_lvalue = lower_lvalue
        self._store_lvalue = store_lvalue
        self._lower_local_decl = lower_local_decl
        self._lower_static_assert = lower_static_assert

    def lower_compound(self, comp: CompoundStmt, push_scope: bool = True) -> None:
        if push_scope:
            self._s.scopes.push()
        self._s.push_cleanup_scope(id(comp))
        try:
            for item in comp.items:
                self.lower_item(item)
            if not self._s.cur_fb().is_terminated:
                self._s.emit_current_scope_cleanups()
        finally:
            self._s.pop_cleanup_scope()
            if push_scope:
                self._s.scopes.pop()

    def lower_item(self, item: ta.Any) -> None:
        if item is None or isinstance(item, (EmptyStmt, LocalLabelDecl)):
            return

        if isinstance(item, StaticAssertNode):
            self._lower_static_assert(item)
            return

        if self._s.debug_info and not isinstance(item, CompoundStmt):
            span = getattr(item, 'span', None)
            if (
                span is not None
                and span.line > 0
                and span.line != self._s.last_dbg_line
                and (not self._s.source_filename or span.filename == self._s.source_filename)
            ):
                self._s.last_dbg_line = span.line
                self._s.cur_fb().emit(DbgLoc(span.line, max(0, span.column)))

        if isinstance(item, DeclGroup):
            self._lower_local_decl(item)
            return

        if isinstance(item, CompoundStmt):
            self.lower_compound(item, push_scope=True)
            return

        if isinstance(item, ExprStmt):
            self._lower_expr(item.expr)
            return

        if isinstance(item, IfStmt):
            self._lower_if(item)
            return

        if isinstance(item, WhileStmt):
            self._lower_while(item)
            return

        if isinstance(item, DoWhileStmt):
            self._lower_dowhile(item)
            return

        if isinstance(item, ForStmt):
            self._lower_for(item)
            return

        if isinstance(item, SwitchStmt):
            self._lower_switch(item)
            return

        if isinstance(item, CaseStmt):
            self._lower_case(item)
            return

        if isinstance(item, DefaultStmt):
            self._lower_default(item)
            return

        if isinstance(item, BreakStmt):
            if not self._s.break_stack:
                raise LowerError('break statement outside loop or switch', location=item.span.to_location())
            brk_lbl, brk_depth = self._s.break_stack[-1]
            self._s.emit_cleanups_down_to(brk_depth)
            self._s.cur_fb().terminate(Jump(brk_lbl))
            return

        if isinstance(item, ContinueStmt):
            if not self._s.continue_stack:
                raise LowerError('continue statement outside loop', location=item.span.to_location())
            cnt_lbl, cnt_depth = self._s.continue_stack[-1]
            self._s.emit_cleanups_down_to(cnt_depth)
            self._s.cur_fb().terminate(Jump(cnt_lbl))
            return

        if isinstance(item, ReturnStmt):
            self._lower_return(item)
            return

        if isinstance(item, LabelStmt):
            fb = self._s.cur_fb()
            lbl = self._s.goto_labels.setdefault(item.name, fb.fresh_label(f'lbl_{item.name}_'))
            if not fb.is_terminated:
                fb.terminate(Jump(lbl))
            fb.switch_to(lbl)
            if self._s.cleanup_scopes:
                cur_sc = self._s.cleanup_scopes[-1]
                self._s.visited_label_cleanup_counts[item.name] = (cur_sc.scope_id, len(cur_sc.entries))
            self.lower_item(item.stmt)
            return

        if isinstance(item, GotoStmt):
            fb = self._s.cur_fb()
            lbl = self._s.goto_labels.setdefault(item.label, fb.fresh_label(f'lbl_{item.label}_'))
            self._s.emit_goto_cleanups(item.label)
            fb.terminate(Jump(lbl))
            return

        if isinstance(item, ComputedGotoStmt):
            fb = self._s.cur_fb()
            target_tv = self._s.convert(self._lower_expr(item.target), C_LONG)
            if self._s.computed_goto_slot is None:
                self._s.computed_goto_slot = fb.alloca(8, 8, prefix='cg_tgt_')
                self._s.computed_goto_dispatch_lbl = fb.fresh_label('cg_disp_')
            fb.emit(Store(self._s.computed_goto_slot, target_tv.val, IR_I64))
            fb.terminate(Jump(check.not_none(self._s.computed_goto_dispatch_lbl)))
            return

        if isinstance(item, AsmStmt):
            self._lower_asm_stmt(item)
            return

        raise LowerError(f'unsupported statement node: {type(item).__name__}')

    def _lower_asm_stmt(self, stmt: AsmStmt) -> None:
        # Handle pure compiler/memory barriers (`__asm__ volatile("" ::: "memory")`), pause hints, and thread-pointer
        # reads (`movq %%fs:0, %0` / `movq %%gs:0, %0` / `mrs %0, tpidr_el0` / `mrs %0, tpidrro_el0`).
        tmpl = stmt.template.strip('" \t\n')

        if not tmpl and not stmt.outputs and not stmt.inputs:
            if any('memory' in c for c in stmt.clobbers):
                self._s.cur_fb().emit(AtomicFence(MemoryOrder.ACQ_REL))
            return

        if tmpl in ('dmb ish', 'mfence') and not stmt.outputs and not stmt.inputs:
            self._s.cur_fb().emit(AtomicFence(MemoryOrder.SEQ_CST))
            return

        if tmpl in ('pause', 'rep; nop', 'yield', 'isb', 'nop') and not stmt.outputs and not stmt.inputs:
            order = MemoryOrder.ACQ_REL if any('memory' in c for c in stmt.clobbers) else MemoryOrder.RELAXED
            self._s.cur_fb().emit(AtomicFence(order))
            return

        lower_tmpl = tmpl.lower()
        if (
            len(stmt.outputs) == 1 and
            not stmt.inputs and
            any(m in lower_tmpl for m in _TP_READ_MARKERS)
        ):
            fb = self._s.cur_fb()
            reg = fb.fresh_reg(IR_PTR, prefix='tp_')
            fb.emit(ReadTp(reg))
            out_val: IrValue = reg
            if 'bic' in lower_tmpl and '#7' in lower_tmpl:
                masked = fb.fresh_reg(IR_PTR, prefix='tp_m_')
                fb.emit(BinOp(masked, BinOpKind.AND, reg, IntConst(~7 & 0xFFFFFFFFFFFFFFFF, IR_PTR)))
                out_val = masked
            lv = self._lower_lvalue(stmt.outputs[0].expr)
            self._store_lvalue(lv, TypedVal(out_val, C_VOID_PTR))
            return

        norm_tmpl = ' '.join(lower_tmpl.replace(',', ', ').split())
        if (
            len(stmt.outputs) == 1 and
            len(stmt.inputs) == 1 and
            norm_tmpl in ('movq %%fs:%1, %0', 'movq %%gs:%1, %0', 'movq %fs:%1, %0', 'movq %gs:%1, %0')
        ):
            # Read qword from thread-pointer base + byte offset (`"m" (*((void **)ofs))` -> address is `ofs`).
            fb = self._s.cur_fb()
            ofs_lv = self._lower_lvalue(stmt.inputs[0].expr)
            tp = fb.fresh_reg(IR_PTR, prefix='tp_')
            fb.emit(ReadTp(tp))
            slot_ptr = fb.fresh_reg(IR_PTR, prefix='tls_slot_')
            fb.emit(PtrAdd(slot_ptr, tp, ofs_lv.addr))
            val = fb.fresh_reg(IR_PTR, prefix='tls_val_')
            fb.emit(Load(val, slot_ptr, IR_PTR))
            lv = self._lower_lvalue(stmt.outputs[0].expr)
            self._store_lvalue(lv, TypedVal(val, C_VOID_PTR))
            return

        if (
            len(stmt.outputs) == 1 and
            len(stmt.inputs) == 1 and
            norm_tmpl in ('movq %1, %%fs:%0', 'movq %1, %%gs:%0', 'movq %1, %fs:%0', 'movq %1, %gs:%0')
        ):
            # Write qword to thread-pointer base + byte offset (`"=m" (*((void **)ofs))`).
            fb = self._s.cur_fb()
            ofs_lv = self._lower_lvalue(stmt.outputs[0].expr)
            val_tv = self._s.convert(self._lower_expr(stmt.inputs[0].expr), C_VOID_PTR)
            tp = fb.fresh_reg(IR_PTR, prefix='tp_')
            fb.emit(ReadTp(tp))
            slot_ptr = fb.fresh_reg(IR_PTR, prefix='tls_slot_')
            fb.emit(PtrAdd(slot_ptr, tp, ofs_lv.addr))
            fb.emit(Store(slot_ptr, val_tv.val, IR_PTR))
            return

        if len(stmt.outputs) == 1 and not stmt.inputs and lower_tmpl.startswith('fnstcw'):
            # QBE uses SSE2 exclusively on amd64; report standard 53-bit round-to-even x87 control word (0x027f).
            lv = self._lower_lvalue(stmt.outputs[0].expr)
            self._store_lvalue(lv, TypedVal(IntConst(0x027F, IR_I16), C_USHORT))
            return

        if not stmt.outputs and len(stmt.inputs) == 1 and lower_tmpl.startswith('fldcw'):
            # No-op on SSE2-only codegen.
            return

        if len(stmt.outputs) == 1 and len(stmt.inputs) == 1 and lower_tmpl in ('bswapl %0', 'bswap %0'):
            fb = self._s.cur_fb()
            src = self._s.convert(self._lower_expr(stmt.inputs[0].expr), C_UINT).val
            res = fb.fresh_reg(IR_U32)
            fb.emit(UnaryOp(res, UnaryOpKind.BSWAP, src))
            lv = self._lower_lvalue(stmt.outputs[0].expr)
            self._store_lvalue(lv, TypedVal(res, C_UINT))
            return

        if len(stmt.outputs) == 1 and len(stmt.inputs) == 1 and lower_tmpl == 'bswapq %0':
            fb = self._s.cur_fb()
            src = self._s.convert(self._lower_expr(stmt.inputs[0].expr), C_ULONG).val
            res = fb.fresh_reg(IR_U64)
            fb.emit(UnaryOp(res, UnaryOpKind.BSWAP, src))
            lv = self._lower_lvalue(stmt.outputs[0].expr)
            self._store_lvalue(lv, TypedVal(res, C_ULONG))
            return

        raise LowerError(f'unsupported inline asm statement: {stmt.template!r}', location=stmt.span.to_location())

    def _lower_if(self, stmt: IfStmt) -> None:
        fb = self._s.cur_fb()
        cond_expr, expect_hint = _unwrap_expect_cond(stmt.cond, self._s)
        cond = self._s.to_cond_i32(self._lower_expr(cond_expr))
        then_cold = _stmt_is_cold_or_noreturn(stmt.then_body, self._s)
        else_cold = stmt.else_body is not None and _stmt_is_cold_or_noreturn(stmt.else_body, self._s)

        then_sfx = '.cold' if then_cold else ('.unlikely' if expect_hint == 'then_unlikely' else '')
        else_sfx = '.cold' if else_cold else ('.unlikely' if expect_hint == 'else_unlikely' else '')

        then_lbl = fb.fresh_label('if_then_', suffix=then_sfx)
        end_lbl = fb.fresh_label('if_end_')
        if stmt.else_body is not None:
            else_lbl = fb.fresh_label('if_else_', suffix=else_sfx)
            fb.terminate(Branch(cond, then_lbl, else_lbl))
            fb.switch_to(then_lbl)
            self.lower_item(stmt.then_body)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))
            fb.switch_to(else_lbl)
            self.lower_item(stmt.else_body)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))
        else:
            fb.terminate(Branch(cond, then_lbl, end_lbl))
            fb.switch_to(then_lbl)
            self.lower_item(stmt.then_body)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))
        fb.switch_to(end_lbl)

    def _lower_while(self, stmt: WhileStmt) -> None:
        fb = self._s.cur_fb()
        cond_lbl = fb.fresh_label('while_cond_')
        body_lbl = fb.fresh_label('while_body_')
        end_lbl = fb.fresh_label('while_end_')

        fb.terminate(Jump(cond_lbl))
        fb.switch_to(cond_lbl)
        cond_expr, _ = _unwrap_expect_cond(stmt.cond, self._s)
        cond = self._s.to_cond_i32(self._lower_expr(cond_expr))
        fb.terminate(Branch(cond, body_lbl, end_lbl))

        loop_depth = len(self._s.cleanup_scopes)
        self._s.break_stack.append((end_lbl, loop_depth))
        self._s.continue_stack.append((cond_lbl, loop_depth))
        try:
            fb.switch_to(body_lbl)
            self.lower_item(stmt.body)
            if not fb.is_terminated:
                fb.terminate(Jump(cond_lbl))
        finally:
            self._s.break_stack.pop()
            self._s.continue_stack.pop()
        fb.switch_to(end_lbl)

    def _lower_dowhile(self, stmt: DoWhileStmt) -> None:
        fb = self._s.cur_fb()
        body_lbl = fb.fresh_label('do_body_')
        cond_lbl = fb.fresh_label('do_cond_')
        end_lbl = fb.fresh_label('do_end_')

        fb.terminate(Jump(body_lbl))
        loop_depth = len(self._s.cleanup_scopes)
        self._s.break_stack.append((end_lbl, loop_depth))
        self._s.continue_stack.append((cond_lbl, loop_depth))
        try:
            fb.switch_to(body_lbl)
            self.lower_item(stmt.body)
            if not fb.is_terminated:
                fb.terminate(Jump(cond_lbl))
        finally:
            self._s.break_stack.pop()
            self._s.continue_stack.pop()

        fb.switch_to(cond_lbl)
        cond_expr, _ = _unwrap_expect_cond(stmt.cond, self._s)
        cond = self._s.to_cond_i32(self._lower_expr(cond_expr))
        fb.terminate(Branch(cond, body_lbl, end_lbl))
        fb.switch_to(end_lbl)

    def _lower_for(self, stmt: ForStmt) -> None:
        fb = self._s.cur_fb()
        self._s.scopes.push()
        self._s.push_cleanup_scope(id(stmt))
        try:
            if isinstance(stmt.init, DeclGroup):
                self._lower_local_decl(stmt.init)
            elif stmt.init is not None:
                self._lower_expr(stmt.init)

            cond_lbl = fb.fresh_label('for_cond_')
            body_lbl = fb.fresh_label('for_body_')
            next_lbl = fb.fresh_label('for_next_')
            end_lbl = fb.fresh_label('for_end_')

            fb.terminate(Jump(cond_lbl))
            fb.switch_to(cond_lbl)
            if stmt.cond is not None:
                cond_expr, _ = _unwrap_expect_cond(stmt.cond, self._s)
                cond = self._s.to_cond_i32(self._lower_expr(cond_expr))
                fb.terminate(Branch(cond, body_lbl, end_lbl))
            else:
                fb.terminate(Jump(body_lbl))

            hdr_depth = len(self._s.cleanup_scopes)
            self._s.break_stack.append((end_lbl, hdr_depth))
            self._s.continue_stack.append((next_lbl, hdr_depth))
            try:
                fb.switch_to(body_lbl)
                self.lower_item(stmt.body)
                if not fb.is_terminated:
                    fb.terminate(Jump(next_lbl))
            finally:
                self._s.break_stack.pop()
                self._s.continue_stack.pop()

            fb.switch_to(next_lbl)
            if stmt.step is not None:
                self._lower_expr(stmt.step)
            if not fb.is_terminated:
                fb.terminate(Jump(cond_lbl))
            fb.switch_to(end_lbl)
            if not fb.is_terminated:
                self._s.emit_current_scope_cleanups()

        finally:
            self._s.pop_cleanup_scope()
            self._s.scopes.pop()

    def _collect_switch_cases(self, stmt: StmtNode, ctx: SwitchCtx) -> None:
        if isinstance(stmt, SwitchStmt):
            return

        fb = self._s.cur_fb()

        if isinstance(stmt, CaseStmt):
            lo = self._s.const_eval.eval_int(stmt.value)
            hi = self._s.const_eval.eval_int(stmt.end_value) if stmt.end_value is not None else lo
            lbl = fb.fresh_label('sw_case_')
            for v in range(lo, hi + 1):
                ctx.cases.append((v, lbl))
            ctx.case_node_labels[id(stmt)] = lbl
            self._collect_switch_cases(stmt.stmt, ctx)
            return

        if isinstance(stmt, DefaultStmt):
            lbl = fb.fresh_label('sw_default_')
            ctx.default_label = lbl
            ctx.case_node_labels[id(stmt)] = lbl
            self._collect_switch_cases(stmt.stmt, ctx)
            return

        if isinstance(stmt, CompoundStmt):
            for it in stmt.items:
                if isinstance(it, StmtNode):
                    self._collect_switch_cases(it, ctx)
            return

        if isinstance(stmt, IfStmt):
            self._collect_switch_cases(stmt.then_body, ctx)
            if stmt.else_body is not None:
                self._collect_switch_cases(stmt.else_body, ctx)
            return

        if isinstance(stmt, (WhileStmt, DoWhileStmt, ForStmt)):
            self._collect_switch_cases(stmt.body, ctx)
            return

        if isinstance(stmt, LabelStmt):
            self._collect_switch_cases(stmt.stmt, ctx)

    def _lower_switch(self, stmt: SwitchStmt) -> None:
        fb = self._s.cur_fb()
        val = self._lower_expr(stmt.cond)
        promoted = self._s.layout.promote_int(val.ty)
        scrut = self._s.convert(val, promoted)

        end_lbl = fb.fresh_label('sw_end_')
        ctx = SwitchCtx(break_label=end_lbl, cases=[])
        self._collect_switch_cases(stmt.body, ctx)

        default_target = ctx.default_label if ctx.default_label is not None else end_lbl
        fb.terminate(Switch(scrut.val, tuple(ctx.cases), default_target))

        dead_lbl = fb.fresh_label('sw_body_')
        fb.switch_to(dead_lbl)
        self._s.break_stack.append((end_lbl, len(self._s.cleanup_scopes)))
        self._s.switch_stack.append(ctx)
        try:
            self.lower_item(stmt.body)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))
        finally:
            self._s.switch_stack.pop()
            self._s.break_stack.pop()
        fb.switch_to(end_lbl)

    def _lower_case(self, stmt: CaseStmt) -> None:
        if not self._s.switch_stack:
            raise LowerError('case label outside switch', location=stmt.span.to_location())
        lbl = self._s.switch_stack[-1].case_node_labels[id(stmt)]
        fb = self._s.cur_fb()
        if not fb.is_terminated:
            fb.terminate(Jump(lbl))
        fb.switch_to(lbl)
        self.lower_item(stmt.stmt)

    def _lower_default(self, stmt: DefaultStmt) -> None:
        if not self._s.switch_stack:
            raise LowerError('default label outside switch', location=stmt.span.to_location())
        lbl = self._s.switch_stack[-1].case_node_labels[id(stmt)]
        fb = self._s.cur_fb()
        if not fb.is_terminated:
            fb.terminate(Jump(lbl))
        fb.switch_to(lbl)
        self.lower_item(stmt.stmt)

    def _lower_return(self, stmt: ReturnStmt) -> None:
        fb = self._s.cur_fb()

        if stmt.value is None:
            self._s.emit_cleanups_down_to(0)
            fb.terminate(Return(None))
            return

        val = self._lower_expr(stmt.value)

        if isinstance(self._s.cur_fn_ret, VoidType):
            self._s.emit_cleanups_down_to(0)
            fb.terminate(Return(None))
            return

        if isinstance(self._s.cur_fn_ret, RecordRefType):
            ret_val = val.val
            if self._s.has_active_cleanups():
                # Snapshot returned aggregate before running cleanups so cleanup(&local) cannot clobber it.
                sz = self._s.layout.size_of(self._s.cur_fn_ret)
                al = self._s.layout.align_of(self._s.cur_fn_ret)
                tmp = fb.alloca(sz, al, prefix='ret_tmp_')
                fb.emit(Blit(dst=tmp, src=ret_val, size=sz))
                ret_val = tmp
            self._s.emit_cleanups_down_to(0)
            fb.terminate(Return(ret_val))
            return

        conv = self._s.convert(val, self._s.cur_fn_ret)
        self._s.emit_cleanups_down_to(0)
        fb.terminate(Return(conv.val))
