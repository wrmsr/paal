"""
Direct `SModule` / `SFn` -> `paal.mir.FunctionBuilder` fast-path backend (`MirEmitter`).

Composes `MirTypeHelper`, `MirExprEmitter`, and explicit `MirEmitState` frames (zero mutable instance save/restore).
"""
import typing as ta

from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Const
from paal.mir.nodes import Function as MirFunction
from paal.mir.nodes import Phi as MirPhi
from paal.mir.nodes import ScalarConst
from paal.mir.nodes import Temp
from paal.mir.nodes import Ty
from paal.mir.nodes import Value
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
from ...sema.types import SType
from ...sema.types import VoidSType
from ...sema.types import strip_atomic_st
from .exprs import MirCStrPinner
from .exprs import MirExprEmitter
from .exprs import MirSymResolver
from .exprs import MirSymValue
from .hooks import MirIntrinsicHook
from .state import MirEmitState
from .state import MirRaiiEntry
from .types import MirTypeHelper


##


class MirEmitter:
    """Emits `paal.mir.Function` or inline MIR directly from a typed `SModule` / `SFn`."""

    def __init__(
            self,
            type_sys: SemaTypeSystem,
            *,
            syms: ta.Mapping[str, MirSymValue] | None = None,
            sym_resolver: MirSymResolver | None = None,
            cstr_pinner: MirCStrPinner | None = None,
            hooks: ta.Sequence[MirIntrinsicHook] = (),
            mir_types: MirTypeHelper | None = None,
            expr_emitter: MirExprEmitter | None = None,
    ) -> None:
        super().__init__()

        self._types = type_sys
        self._mir_types = mir_types if mir_types is not None else MirTypeHelper(types=type_sys)
        self._exprs = (
            expr_emitter
            if expr_emitter is not None
            else MirExprEmitter(
                types=type_sys,
                mir_types=self._mir_types,
                syms=syms,
                sym_resolver=sym_resolver,
                cstr_pinner=cstr_pinner,
                hooks=hooks,
            )
        )

    def emit_function(
            self,
            mod: SModule,
            fn_name: str,
            *,
            exact: ta.Mapping[str, int] | None = None,
    ) -> MirFunction:
        """Emit `fn_name` from `mod` as a standalone `paal.mir.Function`."""

        mod_fns = {f.name: f for f in mod.functions}
        fn = mod_fns[fn_name]

        ret_mty = self._mir_types.mir_ty(fn.ret_ty)
        params = [(check.not_none(self._mir_types.mir_ty(p.ty)), p.name) for p in fn.params]
        b = FunctionBuilder(fn.name, ret=ret_mty, params=params)
        b.block('entry')

        st = MirEmitState(
            b=b,
            mod_fns=mod_fns,
            lbl_prefix='',
            cur_lbl='entry',
            ret_ty=fn.ret_ty,
            inline_exit=None,
            exact_types=dict(exact) if exact else {},
        )

        for p in fn.params:
            slot = st.alloc_entry(self._types.size_of(p.ty))
            self._exprs.store_to_addr(slot, p.ty, b.param(p.name), p.ty, st)
            st.locals[p.name] = (slot, p.ty)

        for stmt in fn.body:
            if st.terminated:
                break
            self._emit_stmt(stmt, st)

        if not st.terminated:
            self._emit_raii_down_to(0, st)
            b.ret(None if ret_mty is None else ScalarConst(0))

        return b.fn

    def emit_inline(
            self,
            mod: SModule,
            fn_name: str,
            b: FunctionBuilder,
            args: ta.Sequence[Value],
            *,
            label_prefix: str = 'll2_',
            exact: ta.Mapping[str, int] | None = None,
    ) -> Temp | None:
        """Emit `fn_name` from `mod` inline directly into an active caller `FunctionBuilder`."""

        mod_fns = {f.name: f for f in mod.functions}
        fn = mod_fns[fn_name]

        if len(args) != len(fn.params):
            raise LowerError(f'inline call to {fn.name!r} expected {len(fn.params)} args, got {len(args)}')

        return self._emit_inline_sfn(
            fn,
            b=b,
            mod_fns=mod_fns,
            args=args,
            label_prefix=label_prefix,
            exact=exact,
            caller_state=None,
        )

    def _inline_nested(
            self,
            fn: SFn,
            caller_st: MirEmitState,
            args: ta.Sequence[Value],
            label_prefix: str,
            exact: ta.Mapping[str, int] | None = None,
    ) -> Temp | None:
        return self._emit_inline_sfn(
            fn,
            b=caller_st.b,
            mod_fns=caller_st.mod_fns,
            args=args,
            label_prefix=label_prefix,
            exact=exact,
            caller_state=caller_st,
        )

    def _emit_inline_sfn(
            self,
            fn: SFn,
            *,
            b: FunctionBuilder,
            mod_fns: ta.Mapping[str, SFn],
            args: ta.Sequence[Value],
            label_prefix: str,
            exact: ta.Mapping[str, int] | None,
            caller_state: MirEmitState | None,
    ) -> Temp | None:
        entry_lbl = f'{label_prefix}entry'
        exit_lbl = f'{label_prefix}exit'
        b.jmp(entry_lbl)
        b.block(entry_lbl)

        st = MirEmitState(
            b=b,
            mod_fns=mod_fns,
            lbl_prefix=label_prefix,
            cur_lbl=entry_lbl,
            ret_ty=fn.ret_ty,
            inline_exit=exit_lbl,
            exact_types=dict(exact) if exact else {},
        )

        for p, av in zip(fn.params, args):
            slot = st.alloc_entry(self._types.size_of(p.ty))
            self._exprs.store_to_addr(slot, p.ty, av, p.ty, st)
            st.locals[p.name] = (slot, p.ty)

        for stmt in fn.body:
            if st.terminated:
                break
            self._emit_stmt(stmt, st)

        if not st.terminated:
            self._emit_raii_down_to(0, st)
            ret_mty_fall = self._mir_types.mir_ty(fn.ret_ty)
            if ret_mty_fall is not None and st.inline_rets:
                zero_v: Value = (
                    b.from_bits(Const(0))
                    if ret_mty_fall in (Ty.S, Ty.D)
                    else ScalarConst(0)
                )
                st.inline_rets.append((st.cur_lbl, zero_v))
            b.jmp(exit_lbl)

        b.block(exit_lbl)
        if caller_state is not None:
            caller_state.cur_lbl = exit_lbl
            caller_state.terminated = False

        ret_mty = self._mir_types.mir_ty(fn.ret_ty)
        if ret_mty is None or not st.inline_rets:
            return None

        if len(st.inline_rets) == 1:
            return b.copy(st.inline_rets[0][1], ty=ret_mty)

        res = b.tmp()
        b.emit(MirPhi(res, ret_mty, tuple(st.inline_rets)))
        return res

    def _emit_raii_down_to(self, depth: int, st: MirEmitState) -> None:
        for sc in reversed(st.raii_scopes[depth:]):
            for entry in reversed(sc):
                if st.terminated:
                    return
                exit_sfn = st.mod_fns.get(entry.exit_fn)
                if exit_sfn is not None:
                    self._inline_nested(exit_sfn, st, [entry.guard_slot], st.fresh_lbl('raii_'))

    ##
    # Statements.

    def _emit_stmt(self, stmt: SStmt, st: MirEmitState) -> None:
        b = st.b

        if isinstance(stmt, SExprStmt):
            self._exprs.emit_expr(stmt.expr, st, self._inline_nested)
            return

        if isinstance(stmt, SVarDecl):
            sz = self._types.size_of(stmt.ty)
            slot = st.alloc_entry(sz)
            st.locals[stmt.name] = (slot, stmt.ty)
            if stmt.init is None:
                self._exprs.emit_zero(slot, sz, st)
            else:
                v = self._exprs.emit_expr(stmt.init, st, self._inline_nested)
                self._exprs.store_to_addr(slot, stmt.ty, v, stmt.init.ty, st)
            return

        if isinstance(stmt, SAssign):
            v = self._exprs.emit_expr(stmt.value, st, self._inline_nested)
            addr, l_ty = self._exprs.emit_lval_addr(stmt.target, st, self._inline_nested)
            self._exprs.store_to_addr(addr, l_ty, v, stmt.value.ty, st)
            return

        if isinstance(stmt, SAugAssign):
            addr, l_ty = self._exprs.emit_lval_addr(stmt.target, st, self._inline_nested)
            cur = self._exprs.load_from_addr(addr, l_ty, st)
            rhs = self._exprs.emit_expr(stmt.value, st, self._inline_nested)
            res = self._exprs.emit_binop_values(
                stmt.op,
                cur,
                strip_atomic_st(l_ty),
                rhs,
                stmt.value.ty,
                stmt.common_ty,
                stmt.ptr_stride,
                0,
                st,
            )
            self._exprs.store_to_addr(addr, l_ty, res, stmt.common_ty, st)
            return

        if isinstance(stmt, SDrop):
            if stmt.exit_fn is not None and stmt.exit_fn in st.mod_fns:
                slot, vty = st.locals[stmt.var_name]
                ptr_arg: Value = self._exprs.load_from_addr(slot, vty, st) if isinstance(vty, RefSType) else slot
                self._inline_nested(st.mod_fns[stmt.exit_fn], st, [ptr_arg], st.fresh_lbl('drop_'))
            return

        if isinstance(stmt, SReturn):
            ret_v: Value | None = None
            if stmt.value is not None:
                ev = self._exprs.emit_expr(stmt.value, st, self._inline_nested)
                if not isinstance(st.ret_ty, VoidSType):
                    ret_v = self._mir_types.convert(b, ev, stmt.value.ty, st.ret_ty)
            self._emit_raii_down_to(0, st)
            if st.inline_exit is not None:
                if ret_v is not None:
                    st.inline_rets.append((st.cur_lbl, ret_v))
                b.jmp(st.inline_exit)
            else:
                b.ret(ret_v)
            st.terminated = True
            return

        if isinstance(stmt, SIf):
            self._emit_if(stmt, st)
            return

        if isinstance(stmt, SWhile):
            self._emit_while(stmt, st)
            return

        if isinstance(stmt, SForRange):
            self._emit_for_range(stmt, st)
            return

        if isinstance(stmt, SMatch):
            self._emit_match(stmt, st)
            return

        if isinstance(stmt, SEnumMatch):
            self._emit_enum_match(stmt, st)
            return

        if isinstance(stmt, SWith):
            self._emit_with(stmt, st)
            return

        if isinstance(stmt, SBlock):
            self._emit_block(stmt, st)
            return

        if isinstance(stmt, SBreakBlock):
            for lbl_name, end_lbl, depth in reversed(st.block_stack):
                if lbl_name == stmt.label:
                    self._emit_raii_down_to(depth, st)
                    b.jmp(end_lbl)
                    st.terminated = True
                    return
            raise LowerError(f'unknown SBlock label in MirEmitter: {stmt.label!r}')

        if isinstance(stmt, SBreak):
            lbl, depth = st.break_stack[-1]
            self._emit_raii_down_to(depth, st)
            b.jmp(lbl)
            st.terminated = True
            return

        if isinstance(stmt, SContinue):
            lbl, depth = st.continue_stack[-1]
            self._emit_raii_down_to(depth, st)
            b.jmp(lbl)
            st.terminated = True
            return

        raise LowerError(f'unsupported semantic statement in MirEmitter: {type(stmt).__name__}')

    def _emit_if(self, stmt: SIf, st: MirEmitState) -> None:
        b = st.b
        cond = self._mir_types.to_cond(b, self._exprs.emit_expr(stmt.cond, st, self._inline_nested), stmt.cond.ty)
        then_lbl = st.fresh_lbl('if_t_')
        end_lbl = st.fresh_lbl('if_e_')

        if stmt.orelse:
            else_lbl = st.fresh_lbl('if_f_')
            b.jnz(cond, then_lbl, else_lbl)
            st.switch(then_lbl, cold=(stmt.hint == 'unlikely'))
            for s in stmt.body:
                if st.terminated:
                    break
                self._emit_stmt(s, st)
            if not st.terminated:
                b.jmp(end_lbl)

            st.switch(else_lbl, cold=(stmt.hint == 'likely'))
            for s in stmt.orelse:
                if st.terminated:
                    break
                self._emit_stmt(s, st)
            if not st.terminated:
                b.jmp(end_lbl)
        else:
            b.jnz(cond, then_lbl, end_lbl)
            st.switch(then_lbl, cold=(stmt.hint == 'unlikely'))
            for s in stmt.body:
                if st.terminated:
                    break
                self._emit_stmt(s, st)
            if not st.terminated:
                b.jmp(end_lbl)

        st.switch(end_lbl)

    def _emit_while(self, stmt: SWhile, st: MirEmitState) -> None:
        b = st.b
        cond_lbl = st.fresh_lbl('wh_c_')
        body_lbl = st.fresh_lbl('wh_b_')
        end_lbl = st.fresh_lbl('wh_e_')

        b.jmp(cond_lbl)
        st.switch(cond_lbl)
        cond = self._mir_types.to_cond(b, self._exprs.emit_expr(stmt.cond, st, self._inline_nested), stmt.cond.ty)
        b.jnz(cond, body_lbl, end_lbl)

        depth = len(st.raii_scopes)
        st.break_stack.append((end_lbl, depth))
        st.continue_stack.append((cond_lbl, depth))
        try:
            st.switch(body_lbl)
            for s in stmt.body:
                if st.terminated:
                    break
                self._emit_stmt(s, st)
            if not st.terminated:
                b.jmp(cond_lbl)
        finally:
            st.break_stack.pop()
            st.continue_stack.pop()

        st.switch(end_lbl)

    def _emit_for_range(self, stmt: SForRange, st: MirEmitState) -> None:
        b = st.b
        start_v = self._mir_types.convert(b, self._exprs.emit_expr(stmt.start, st, self._inline_nested), stmt.start.ty, S_I64)  # noqa: E501
        stop_v = self._mir_types.convert(b, self._exprs.emit_expr(stmt.stop, st, self._inline_nested), stmt.stop.ty, S_I64)  # noqa: E501
        step_v = self._mir_types.convert(b, self._exprs.emit_expr(stmt.step, st, self._inline_nested), stmt.step.ty, S_I64)  # noqa: E501

        if stmt.var_name in st.locals:
            islot, ity = st.locals[stmt.var_name]
        else:
            ity = stmt.var_ty
            islot = st.alloc_entry(8)
            st.locals[stmt.var_name] = (islot, ity)

        self._exprs.store_to_addr(islot, ity, start_v, S_I64, st)

        cond_lbl = st.fresh_lbl('for_c_')
        body_lbl = st.fresh_lbl('for_b_')
        step_lbl = st.fresh_lbl('for_s_')
        end_lbl = st.fresh_lbl('for_e_')

        b.jmp(cond_lbl)
        st.switch(cond_lbl)
        cur_i = self._mir_types.convert(b, self._exprs.load_from_addr(islot, ity, st), ity, S_I64)
        cmp_r = b.cmp('csgtl' if stmt.step_negative else 'csltl', cur_i, stop_v, ty=Ty.W)
        b.jnz(cmp_r, body_lbl, end_lbl)

        depth = len(st.raii_scopes)
        st.break_stack.append((end_lbl, depth))
        st.continue_stack.append((step_lbl, depth))
        try:
            st.switch(body_lbl)
            for s in stmt.body:
                if st.terminated:
                    break
                self._emit_stmt(s, st)
            if not st.terminated:
                b.jmp(step_lbl)
        finally:
            st.break_stack.pop()
            st.continue_stack.pop()

        st.switch(step_lbl)
        cur_i2 = self._mir_types.convert(b, self._exprs.load_from_addr(islot, ity, st), ity, S_I64)
        nxt = b.add(cur_i2, step_v, ty=Ty.L)
        self._exprs.store_to_addr(islot, ity, nxt, S_I64, st)
        b.jmp(cond_lbl)
        st.switch(end_lbl)

    def _emit_block(self, stmt: SBlock, st: MirEmitState) -> None:
        end_lbl = st.fresh_lbl(f'blk_{stmt.label}_e_')
        st.block_stack.append((stmt.label, end_lbl, len(st.raii_scopes)))
        try:
            for s in stmt.body:
                if st.terminated:
                    break
                self._emit_stmt(s, st)
            if not st.terminated:
                st.b.jmp(end_lbl)
        finally:
            st.block_stack.pop()
        st.switch(end_lbl)

    def _emit_match(self, stmt: SMatch, st: MirEmitState) -> None:
        b = st.b
        raw_subj = self._exprs.emit_expr(stmt.subject, st, self._inline_nested)
        subj = self._mir_types.convert(b, raw_subj, stmt.subject.ty, S_I64)
        end_lbl = st.fresh_lbl('m_end_')
        has_guards = any(c.guard is not None for c in stmt.cases)

        if not has_guards:
            def_lbl = st.fresh_lbl('m_def_') if stmt.default_body is not None else end_lbl
            arms: list[tuple[str, tuple[SStmt, ...]]] = []
            checks: list[tuple[int, str]] = []

            for c in stmt.cases:
                lbl = st.fresh_lbl('m_c_')
                arms.append((lbl, c.body))
                for cv in c.values:
                    checks.append((cv, lbl))

            if not checks:
                b.jmp(def_lbl)
            else:
                for ci, (cv, tgt_lbl) in enumerate(checks):
                    nxt_lbl = def_lbl if ci + 1 == len(checks) else st.fresh_lbl('m_sw_')
                    cm = b.cmp('ceql', subj, ScalarConst(cv), ty=Ty.W)
                    b.jnz(cm, tgt_lbl, nxt_lbl)
                    if ci + 1 < len(checks):
                        st.switch(nxt_lbl)

            for lbl, body in arms:
                st.switch(lbl)
                for s in body:
                    if st.terminated:
                        break
                    self._emit_stmt(s, st)
                if not st.terminated:
                    b.jmp(end_lbl)

            if stmt.default_body is not None:
                st.switch(def_lbl)
                self._emit_match_default(stmt, raw_subj, st, end_lbl)
            st.switch(end_lbl)
            return

        for c in stmt.cases:
            body_lbl = st.fresh_lbl('m_c_')
            next_lbl = st.fresh_lbl('m_nxt_')
            for vi, cv in enumerate(c.values):
                cm = b.cmp('ceql', subj, ScalarConst(cv), ty=Ty.W)
                if vi + 1 < len(c.values):
                    sub_next = st.fresh_lbl('m_or_')
                    b.jnz(cm, body_lbl, sub_next)
                    st.switch(sub_next)
                else:
                    b.jnz(cm, body_lbl, next_lbl)

            st.switch(body_lbl)
            if c.guard is not None:
                gv = self._mir_types.to_cond(b, self._exprs.emit_expr(c.guard, st, self._inline_nested), c.guard.ty)
                ok_lbl = st.fresh_lbl('m_gok_')
                b.jnz(gv, ok_lbl, next_lbl)
                st.switch(ok_lbl)
            for s in c.body:
                if st.terminated:
                    break
                self._emit_stmt(s, st)
            if not st.terminated:
                b.jmp(end_lbl)
            st.switch(next_lbl)

        if stmt.default_body is not None:
            self._emit_match_default(stmt, raw_subj, st, end_lbl)
        elif not st.terminated:
            b.jmp(end_lbl)
        st.switch(end_lbl)

    def _emit_match_default(self, stmt: SMatch, raw_subj: Value, st: MirEmitState, end_lbl: str) -> None:
        saved: tuple[Temp, SType] | None = None
        if stmt.default_binding_name is not None:
            saved = st.locals.get(stmt.default_binding_name)
            bty = stmt.subject.ty
            bslot = st.alloc_entry(self._types.size_of(bty))
            self._exprs.store_to_addr(bslot, bty, raw_subj, bty, st)
            st.locals[stmt.default_binding_name] = (bslot, bty)
        try:
            for s in check.not_none(stmt.default_body):
                if st.terminated:
                    break
                self._emit_stmt(s, st)
        finally:
            if stmt.default_binding_name is not None:
                if saved is None:
                    st.locals.pop(stmt.default_binding_name, None)
                else:
                    st.locals[stmt.default_binding_name] = saved
        if not st.terminated:
            st.b.jmp(end_lbl)

    def _bind_enum_arm(
            self,
            arm: SEnumMatchArm,
            subj_ptr: Value,
            st: MirEmitState,
    ) -> dict[str, tuple[Temp, SType] | None]:
        b = st.b
        saved: dict[str, tuple[Temp, SType] | None] = {}

        if arm.binding_name is not None and arm.binding_ty is not None:
            saved[arm.binding_name] = st.locals.get(arm.binding_name)
            bslot = st.alloc_entry(self._types.size_of(arm.binding_ty))
            paddr = (
                subj_ptr if arm.payload_offset == 0
                else b.add(subj_ptr, ScalarConst(arm.payload_offset), ty=Ty.L)
            )
            if arm.by_ref:
                b.store(paddr, bslot, ty=Ty.L)
            else:
                pval = self._exprs.load_from_addr(paddr, arm.binding_ty, st)
                self._exprs.store_to_addr(bslot, arm.binding_ty, pval, arm.binding_ty, st)
            st.locals[arm.binding_name] = (bslot, arm.binding_ty)

        for sname, sty_, foff in arm.sub_bindings:
            saved.setdefault(sname, st.locals.get(sname))
            sslot = st.alloc_entry(self._types.size_of(sty_))
            faddr = subj_ptr if foff == 0 else b.add(subj_ptr, ScalarConst(foff), ty=Ty.L)
            fval = self._exprs.load_from_addr(faddr, sty_, st)
            self._exprs.store_to_addr(sslot, sty_, fval, sty_, st)
            st.locals[sname] = (sslot, sty_)

        return saved

    def _restore_enum_arm(self, saved: dict[str, tuple[Temp, SType] | None], st: MirEmitState) -> None:
        for bname, prev in saved.items():
            if prev is None:
                st.locals.pop(bname, None)
            else:
                st.locals[bname] = prev

    def _emit_enum_match(self, stmt: SEnumMatch, st: MirEmitState) -> None:
        b = st.b
        subj_ptr = self._exprs.emit_expr(stmt.subject, st, self._inline_nested)
        tag_val = self._mir_types.convert(b, self._exprs.load_from_addr(subj_ptr, S_U32, st), S_U32, S_I64)
        end_lbl = st.fresh_lbl('em_end_')
        has_guards = any(arm.guard is not None for arm in stmt.arms)

        if not has_guards:
            def_lbl = st.fresh_lbl('em_def_') if stmt.default_body is not None else end_lbl
            arm_entries: list[tuple[str, SEnumMatchArm]] = []
            checks: list[tuple[int, str]] = []
            for arm in stmt.arms:
                lbl = st.fresh_lbl(f'em_{arm.variant_name}_')
                arm_entries.append((lbl, arm))
                checks.append((arm.tag, lbl))
                for etg in arm.extra_tags:
                    checks.append((etg, lbl))

            if not checks:
                b.jmp(def_lbl)
            else:
                for ci, (tv, tgt_lbl) in enumerate(checks):
                    nxt_lbl = def_lbl if ci + 1 == len(checks) else st.fresh_lbl('em_sw_')
                    cm = b.cmp('ceql', tag_val, ScalarConst(tv), ty=Ty.W)
                    b.jnz(cm, tgt_lbl, nxt_lbl)
                    if ci + 1 < len(checks):
                        st.switch(nxt_lbl)

            for lbl, arm in arm_entries:
                st.switch(lbl)
                saved = self._bind_enum_arm(arm, subj_ptr, st)
                try:
                    for s in arm.body:
                        if st.terminated:
                            break
                        self._emit_stmt(s, st)
                finally:
                    self._restore_enum_arm(saved, st)
                if not st.terminated:
                    b.jmp(end_lbl)

            if stmt.default_body is not None:
                st.switch(def_lbl)
                for s in stmt.default_body:
                    if st.terminated:
                        break
                    self._emit_stmt(s, st)
                if not st.terminated:
                    b.jmp(end_lbl)

            st.switch(end_lbl)
            return

        for arm in stmt.arms:
            all_tags = (arm.tag, *arm.extra_tags)
            arm_lbl = st.fresh_lbl(f'em_{arm.variant_name}_')
            next_lbl = st.fresh_lbl('em_nxt_')
            for ti, tg in enumerate(all_tags):
                cm = b.cmp('ceql', tag_val, ScalarConst(tg), ty=Ty.W)
                if ti + 1 < len(all_tags):
                    sub_next = st.fresh_lbl('em_or_')
                    b.jnz(cm, arm_lbl, sub_next)
                    st.switch(sub_next)
                else:
                    b.jnz(cm, arm_lbl, next_lbl)

            st.switch(arm_lbl)
            saved = self._bind_enum_arm(arm, subj_ptr, st)
            try:
                if arm.guard is not None:
                    gv = self._mir_types.to_cond(b, self._exprs.emit_expr(arm.guard, st, self._inline_nested), arm.guard.ty)  # noqa: E501
                    ok_lbl = st.fresh_lbl('em_gok_')
                    b.jnz(gv, ok_lbl, next_lbl)
                    st.switch(ok_lbl)
                for s in arm.body:
                    if st.terminated:
                        break
                    self._emit_stmt(s, st)
            finally:
                self._restore_enum_arm(saved, st)
            if not st.terminated:
                b.jmp(end_lbl)
            st.switch(next_lbl)

        if stmt.default_body is not None:
            for s in stmt.default_body:
                if st.terminated:
                    break
                self._emit_stmt(s, st)
        if not st.terminated:
            b.jmp(end_lbl)
        st.switch(end_lbl)

    def _emit_with(self, stmt: SWith, st: MirEmitState) -> None:
        b = st.b
        st.raii_scopes.append([])
        saved_vars: dict[str, tuple[Temp, SType] | None] = {}

        try:
            for it in stmt.items:
                gv = self._exprs.emit_expr(it.guard_expr, st, self._inline_nested)
                sz = self._types.size_of(it.guard_ty)
                gslot = st.alloc_entry(sz)
                self._exprs.emit_copy_bytes(gslot, gv, sz, st)

                if it.enter_fn is not None and it.enter_fn in st.mod_fns:
                    self._inline_nested(st.mod_fns[it.enter_fn], st, [gslot], st.fresh_lbl('ent_'))

                if it.var_name is not None and it.var_ty is not None:
                    saved_vars[it.var_name] = st.locals.get(it.var_name)
                    pslot = st.alloc_entry(8)
                    b.store(gslot, pslot, ty=Ty.L)
                    st.locals[it.var_name] = (pslot, it.var_ty)

                if it.exit_fn is not None:
                    st.raii_scopes[-1].append(MirRaiiEntry(guard_slot=gslot, exit_fn=it.exit_fn))

            for s in stmt.body:
                if st.terminated:
                    break
                self._emit_stmt(s, st)

            if not st.terminated:
                self._emit_raii_down_to(len(st.raii_scopes) - 1, st)
        finally:
            st.raii_scopes.pop()
            for vn, prev in saved_vars.items():
                if prev is None:
                    st.locals.pop(vn, None)
                else:
                    st.locals[vn] = prev
