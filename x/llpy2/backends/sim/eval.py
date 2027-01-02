"""
Statement and expression evaluator (`SimEvaluator`) over typed `SFn` / `SStmt` / `SExpr` for `x.llpy2.backends.sim`.
"""
import typing as ta

from paal.utils import check
from paal.utils import dataclasses as dc

from ...errors import Llpy2Error
from ...sema.nodes import SAddrOf
from ...sema.nodes import SAssign
from ...sema.nodes import SAtomicKind
from ...sema.nodes import SAtomicOp
from ...sema.nodes import SAugAssign
from ...sema.nodes import SBinOp
from ...sema.nodes import SBinOpKind
from ...sema.nodes import SBlock
from ...sema.nodes import SBoolOp
from ...sema.nodes import SBreak
from ...sema.nodes import SBreakBlock
from ...sema.nodes import SCall
from ...sema.nodes import SCast
from ...sema.nodes import SCmpOp
from ...sema.nodes import SCompare
from ...sema.nodes import SConst
from ...sema.nodes import SContinue
from ...sema.nodes import SCStr
from ...sema.nodes import SDeref
from ...sema.nodes import SDrop
from ...sema.nodes import SEnumMatch
from ...sema.nodes import SExpr
from ...sema.nodes import SExprStmt
from ...sema.nodes import SField
from ...sema.nodes import SFn
from ...sema.nodes import SForRange
from ...sema.nodes import SGlobalRef
from ...sema.nodes import SIf
from ...sema.nodes import SIfExp
from ...sema.nodes import SIndex
from ...sema.nodes import SIndirectCall
from ...sema.nodes import SMatch
from ...sema.nodes import SMove
from ...sema.nodes import SReturn
from ...sema.nodes import SStackAlloc
from ...sema.nodes import SStmt
from ...sema.nodes import SStructInit
from ...sema.nodes import SUnary
from ...sema.nodes import SUnaryOp
from ...sema.nodes import SVar
from ...sema.nodes import SVarDecl
from ...sema.nodes import SWhile
from ...sema.nodes import SWith
from ...sema.nodes import SZeroInit
from ...sema.types import S_U32
from ...sema.types import S_VOID
from ...sema.types import ArraySType
from ...sema.types import NoneSType
from ...sema.types import NullableSType
from ...sema.types import PtrSType
from ...sema.types import RefSType
from ...sema.types import SemaTypeSystem
from ...sema.types import StructSType
from ...sema.types import SType
from ...sema.types import VoidSType
from ...sema.types import decay_st
from ...sema.types import is_float_st
from ...sema.types import strip_atomic_st
from .memory import SimMemory
from .memory import SimMemoryError
from .memory import SimPtr
from .memory import SimRegion
from .memory import c_trunc_div
from .memory import c_trunc_rem
from .memory import is_truthy
from .memory import wrap_int


##


class _ReturnSignal(BaseException):
    def __init__(self, value: ta.Any) -> None:
        super().__init__()
        self.value = value


class _BreakSignal(BaseException):
    pass


class _ContinueSignal(BaseException):
    pass


class _BlockBreakSignal(BaseException):
    def __init__(self, label: str) -> None:
        super().__init__()
        self.label = label


@dc.dataclass(slots=True)
class _SimFrame:
    fn_name: str
    locals_map: dict[str, tuple[SimPtr, SType]]
    regions: list[SimRegion]


class SimEvaluator:
    """Pure-Python AST-free evaluator executing `SFn` bodies against a `SimMemory` instance."""

    def __init__(
            self,
            *,
            memory: SimMemory,
            types: SemaTypeSystem,
            fns: ta.Mapping[str, SFn],
            extern_hooks: ta.Mapping[str, ta.Callable[..., ta.Any]],
    ) -> None:
        super().__init__()

        self._mem = memory
        self._types = types
        self._fns = fns
        self._extern_hooks = extern_hooks

    def exec_fn(self, fn: SFn, args: list[ta.Any]) -> ta.Any:
        frame = _SimFrame(fn_name=fn.name, locals_map={}, regions=[])

        for p, av in zip(fn.params, args):
            slot = self._alloc_local(frame, p.name, p.ty)
            self._mem.write_value(slot, p.ty, self._mem.convert(av, p.ty, p.ty))

        try:
            self._exec_stmts(fn.body, frame)
            if fn.name == 'main' and not isinstance(fn.ret_ty, VoidSType):
                return 0
            return None

        except _ReturnSignal as sig:
            ret_val = sig.value
            if isinstance(fn.ret_ty, StructSType) and isinstance(ret_val, SimPtr):
                ret_val = self._mem.read_value(ret_val, fn.ret_ty)
            return ret_val

        finally:
            for reg in frame.regions:
                reg.alive = False

    def _alloc_local(self, frame: _SimFrame, name: str, ty: SType) -> SimPtr:
        sz = self._types.size_of(ty)
        reg = self._mem.alloc_region(sz, name=f'{frame.fn_name}:{name}')
        frame.regions.append(reg)
        p = SimPtr(reg, 0, ty)
        frame.locals_map[name] = (p, ty)
        return p

    ##
    # Statement execution.

    def _exec_stmts(self, stmts: tuple[SStmt, ...], frame: _SimFrame) -> None:
        for stmt in stmts:
            self._exec_stmt(stmt, frame)

    def _exec_stmt(self, stmt: SStmt, frame: _SimFrame) -> None:
        if isinstance(stmt, SExprStmt):
            self._eval_expr(stmt.expr, frame)
            return

        if isinstance(stmt, SVarDecl):
            slot = self._alloc_local(frame, stmt.name, stmt.ty)
            if stmt.init is not None:
                v = self._eval_expr(stmt.init, frame)
                self._mem.write_value(slot, stmt.ty, self._mem.convert(v, stmt.init.ty, stmt.ty))
            return

        if isinstance(stmt, SAssign):
            v = self._eval_expr(stmt.value, frame)
            ptr, lty = self._eval_lval(stmt.target, frame)
            self._mem.write_value(ptr, lty, self._mem.convert(v, stmt.value.ty, lty))
            return

        if isinstance(stmt, SAugAssign):
            ptr, lty = self._eval_lval(stmt.target, frame)
            cur = self._mem.read_value(ptr, lty)
            rhs = self._eval_expr(stmt.value, frame)
            res = self._eval_binop(
                stmt.op,
                cur,
                strip_atomic_st(lty),
                rhs,
                stmt.value.ty,
                stmt.common_ty,
                stmt.ptr_stride,
                0,
            )
            self._mem.write_value(ptr, lty, self._mem.convert(res, stmt.common_ty, lty))
            return

        if isinstance(stmt, SDrop):
            if stmt.exit_fn is not None and stmt.exit_fn in self._fns:
                slot, vty = frame.locals_map[stmt.var_name]
                arg = self._mem.read_value(slot, vty) if isinstance(vty, RefSType) else slot
                self.exec_fn(self._fns[stmt.exit_fn], [arg])
            return

        if isinstance(stmt, SReturn):
            val = self._eval_expr(stmt.value, frame) if stmt.value is not None else None
            raise _ReturnSignal(val)

        if isinstance(stmt, SIf):
            cond = self._eval_expr(stmt.cond, frame)
            self._exec_stmts(stmt.body if is_truthy(cond) else stmt.orelse, frame)
            return

        if isinstance(stmt, SWhile):
            while is_truthy(self._eval_expr(stmt.cond, frame)):
                try:
                    self._exec_stmts(stmt.body, frame)
                except _BreakSignal:
                    break
                except _ContinueSignal:
                    continue
            return

        if isinstance(stmt, SForRange):
            self._exec_for_range(stmt, frame)
            return

        if isinstance(stmt, SMatch):
            self._exec_match(stmt, frame)
            return

        if isinstance(stmt, SEnumMatch):
            self._exec_enum_match(stmt, frame)
            return

        if isinstance(stmt, SWith):
            self._exec_with(stmt, frame)
            return

        if isinstance(stmt, SBlock):
            try:
                self._exec_stmts(stmt.body, frame)
            except _BlockBreakSignal as sig:
                if sig.label != stmt.label:
                    raise
            return

        if isinstance(stmt, SBreakBlock):
            raise _BlockBreakSignal(stmt.label)

        if isinstance(stmt, SBreak):
            raise _BreakSignal

        if isinstance(stmt, SContinue):
            raise _ContinueSignal

        raise Llpy2Error(f'unsupported statement in Llpy2Simulator: {type(stmt).__name__}')

    def _exec_for_range(self, stmt: SForRange, frame: _SimFrame) -> None:
        start_v = int(self._eval_expr(stmt.start, frame))
        stop_v = int(self._eval_expr(stmt.stop, frame))
        step_v = int(self._eval_expr(stmt.step, frame))

        if stmt.var_name in frame.locals_map:
            islot, ity = frame.locals_map[stmt.var_name]
        else:
            ity = stmt.var_ty
            islot = self._alloc_local(frame, stmt.var_name, ity)

        self._mem.write_value(islot, ity, start_v)
        while True:
            cur_i = int(self._mem.read_value(islot, ity))
            if (cur_i <= stop_v) if stmt.step_negative else (cur_i >= stop_v):
                break
            try:
                self._exec_stmts(stmt.body, frame)
            except _BreakSignal:
                break
            except _ContinueSignal:
                pass
            nxt = int(self._mem.read_value(islot, ity)) + step_v
            self._mem.write_value(islot, ity, nxt)

    def _exec_match(self, stmt: SMatch, frame: _SimFrame) -> None:
        raw_subj = self._eval_expr(stmt.subject, frame)
        subj = int(raw_subj)
        matched = False

        for c in stmt.cases:
            if subj in c.values:
                if c.guard is not None and not is_truthy(self._eval_expr(c.guard, frame)):
                    continue
                self._exec_stmts(c.body, frame)
                matched = True
                break

        if not matched and stmt.default_body is not None:
            saved: tuple[SimPtr, SType] | None = None
            if stmt.default_binding_name is not None:
                saved = frame.locals_map.get(stmt.default_binding_name)
                bslot = self._alloc_local(frame, stmt.default_binding_name, stmt.subject.ty)
                self._mem.write_value(bslot, stmt.subject.ty, raw_subj)
                frame.locals_map[stmt.default_binding_name] = (bslot, stmt.subject.ty)
            try:
                self._exec_stmts(stmt.default_body, frame)
            finally:
                if stmt.default_binding_name is not None:
                    if saved is None:
                        frame.locals_map.pop(stmt.default_binding_name, None)
                    else:
                        frame.locals_map[stmt.default_binding_name] = saved

    def _exec_enum_match(self, stmt: SEnumMatch, frame: _SimFrame) -> None:
        subj_p = check.isinstance(self._eval_expr(stmt.subject, frame), SimPtr)
        tag_val = int(self._mem.read_scalar(subj_p, S_U32))
        matched = False

        for arm in stmt.arms:
            if tag_val != arm.tag and tag_val not in arm.extra_tags:
                continue

            saved_bindings: dict[str, tuple[SimPtr, SType] | None] = {}
            try:
                if arm.binding_name is not None and arm.binding_ty is not None:
                    saved_bindings[arm.binding_name] = frame.locals_map.get(arm.binding_name)
                    pptr = SimPtr(
                        subj_p.region,
                        subj_p.offset + arm.payload_offset,
                        arm.binding_ty,
                        bound_lo=subj_p.bound_lo,
                        bound_hi=subj_p.bound_hi,
                    )
                    bslot = self._alloc_local(frame, arm.binding_name, arm.binding_ty)
                    if arm.by_ref:
                        self._mem.write_value(bslot, arm.binding_ty, pptr)
                    else:
                        pval = self._mem.read_value(pptr, arm.binding_ty)
                        self._mem.write_value(bslot, arm.binding_ty, pval)
                    frame.locals_map[arm.binding_name] = (bslot, arm.binding_ty)

                for sname, sty_, foff in arm.sub_bindings:
                    saved_bindings.setdefault(sname, frame.locals_map.get(sname))
                    fptr = SimPtr(
                        subj_p.region,
                        subj_p.offset + foff,
                        sty_,
                        bound_lo=subj_p.bound_lo,
                        bound_hi=subj_p.bound_hi,
                    )
                    fval = self._mem.read_value(fptr, sty_)
                    sslot = self._alloc_local(frame, sname, sty_)
                    self._mem.write_value(sslot, sty_, fval)
                    frame.locals_map[sname] = (sslot, sty_)

                if arm.guard is not None and not is_truthy(self._eval_expr(arm.guard, frame)):
                    continue

                matched = True
                self._exec_stmts(arm.body, frame)
            finally:
                for bname, prev in saved_bindings.items():
                    if prev is None:
                        frame.locals_map.pop(bname, None)
                    else:
                        frame.locals_map[bname] = prev

            if matched:
                break

        if not matched and stmt.default_body is not None:
            self._exec_stmts(stmt.default_body, frame)

    def _exec_with(self, stmt: SWith, frame: _SimFrame) -> None:
        entered: list[tuple[SimPtr, str | None]] = []
        saved_vars: dict[str, tuple[SimPtr, SType] | None] = {}

        try:
            for it in stmt.items:
                gv = self._eval_expr(it.guard_expr, frame)
                sz = self._types.size_of(it.guard_ty)
                greg = self._mem.alloc_region(sz, name=f'guard:{it.guard_ty.name}')
                frame.regions.append(greg)
                gptr = SimPtr(greg, 0, it.guard_ty)
                self._mem.write_value(gptr, it.guard_ty, gv)

                if it.enter_fn is not None and it.enter_fn in self._fns:
                    self.exec_fn(self._fns[it.enter_fn], [gptr])

                if it.var_name is not None and it.var_ty is not None:
                    saved_vars[it.var_name] = frame.locals_map.get(it.var_name)
                    pslot = self._alloc_local(frame, f'__with_{it.var_name}', it.var_ty)
                    self._mem.write_value(pslot, it.var_ty, gptr)
                    frame.locals_map[it.var_name] = (pslot, it.var_ty)

                entered.append((gptr, it.exit_fn))

            self._exec_stmts(stmt.body, frame)
        finally:
            for gptr, exit_fn in reversed(entered):
                if exit_fn is not None and exit_fn in self._fns:
                    self.exec_fn(self._fns[exit_fn], [gptr])

            for vn, prev in saved_vars.items():
                if prev is None:
                    frame.locals_map.pop(vn, None)
                else:
                    frame.locals_map[vn] = prev

    ##
    # Expression & lvalue evaluation.

    def _eval_lval(self, expr: SExpr, frame: _SimFrame) -> tuple[SimPtr, SType]:
        if isinstance(expr, SVar):
            return frame.locals_map[expr.name]

        if isinstance(expr, SGlobalRef):
            reg = self._mem.get_tls_region(expr.name) if expr.thread_local else self._mem.get_global_region(expr.name)
            return SimPtr(reg, 0, expr.ty), expr.ty

        if isinstance(expr, SField):
            if expr.via_ptr or not isinstance(expr.base, (SVar, SGlobalRef, SField, SIndex, SDeref)):
                base_p = check.isinstance(self._eval_expr(expr.base, frame), SimPtr)
            else:
                base_p, _ = self._eval_lval(expr.base, frame)

            if base_p.is_null:
                raise SimMemoryError(f'NULL pointer dereference accessing field {expr.field!r}')

            fld_ptr = SimPtr(
                base_p.region,
                base_p.offset + expr.offset,
                expr.ty,
                bound_lo=base_p.bound_lo,
                bound_hi=base_p.bound_hi,
            )
            return fld_ptr, expr.ty

        if isinstance(expr, SIndex):
            base_p = check.isinstance(self._eval_expr(expr.base, frame), SimPtr)
            idx = int(self._eval_expr(expr.index, frame))
            if base_p.is_null:
                raise SimMemoryError('NULL pointer dereference in indexing')

            elem_p = SimPtr(
                base_p.region,
                base_p.offset + idx * expr.stride,
                expr.ty,
                bound_lo=base_p.bound_lo,
                bound_hi=base_p.bound_hi,
            )
            return elem_p, expr.ty

        if isinstance(expr, SDeref):
            p = check.isinstance(self._eval_expr(expr.ptr, frame), SimPtr)
            return SimPtr(p.region, p.offset, expr.ty, bound_lo=p.bound_lo, bound_hi=p.bound_hi), expr.ty

        raise Llpy2Error(f'expression not addressable in Llpy2Simulator: {type(expr).__name__}')

    def _eval_expr(self, expr: SExpr, frame: _SimFrame) -> ta.Any:
        if isinstance(expr, SConst):
            if isinstance(expr.ty, NoneSType):
                return None
            if isinstance(expr.ty, NullableSType):
                return self._mem.int_to_ptr(int(expr.value or 0), expr.ty.elem.elem)
            if isinstance(expr.ty, (PtrSType, RefSType)):
                return self._mem.int_to_ptr(int(expr.value or 0), expr.ty.elem)
            return expr.value

        if isinstance(expr, SCStr):
            elem_ty = expr.ty.elem if isinstance(expr.ty, PtrSType) else S_VOID
            return self._mem.intern_cstr(expr.text, elem_ty)

        if isinstance(expr, (SVar, SGlobalRef, SField, SIndex, SDeref)):
            ptr, ty = self._eval_lval(expr, frame)
            return self._mem.read_value(ptr, ty)

        if isinstance(expr, SAddrOf):
            if isinstance(expr.target, (SVar, SGlobalRef, SField, SIndex, SDeref)):
                ptr, _ = self._eval_lval(expr.target, frame)
                return ptr
            return self._eval_expr(expr.target, frame)

        if isinstance(expr, SMove):
            return self._eval_expr(expr.target, frame)

        if isinstance(expr, SUnary):
            v = self._eval_expr(expr.operand, frame)
            if expr.op is SUnaryOp.NOT:
                return not is_truthy(v)
            if expr.op is SUnaryOp.NEG:
                return -float(v) if is_float_st(expr.ty) else wrap_int(-int(v), expr.ty, self._types)
            return wrap_int(~int(v), expr.ty, self._types)

        if isinstance(expr, SBinOp):
            lv = self._eval_expr(expr.lhs, frame)
            rv = self._eval_expr(expr.rhs, frame)
            return self._eval_binop(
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
            for v_expr in expr.values:
                b = is_truthy(self._eval_expr(v_expr, frame))
                if expr.is_and and not b:
                    return False
                if not expr.is_and and b:
                    return True
            return expr.is_and

        if isinstance(expr, SCompare):
            return self._eval_compare(expr, frame)

        if isinstance(expr, SIfExp):
            cond = self._eval_expr(expr.cond, frame)
            chosen = expr.if_true if is_truthy(cond) else expr.if_false
            return self._mem.convert(self._eval_expr(chosen, frame), chosen.ty, expr.ty)

        if isinstance(expr, SCall):
            arg_vs = [self._eval_expr(a, frame) for a in expr.args]
            if not expr.is_extern and expr.callee_name in self._fns:
                return self.exec_fn(self._fns[expr.callee_name], arg_vs)
            hook = self._extern_hooks.get(expr.callee_name)
            if hook is None:
                raise Llpy2Error(f'extern function {expr.callee_name!r} has no hook in Llpy2Simulator')
            return hook(*arg_vs)

        if isinstance(expr, SIndirectCall):
            callee = self._eval_expr(expr.callee, frame)
            arg_vs = [self._eval_expr(a, frame) for a in expr.args]
            if callable(callee):
                return callee(*arg_vs)
            raise Llpy2Error(f'indirect call target is not callable in Llpy2Simulator: {callee!r}')

        if isinstance(expr, SStructInit):
            sz = self._types.size_of(expr.ty)
            reg = self._mem.alloc_region(sz, name=f'tmp:{expr.struct_name}')
            frame.regions.append(reg)
            base = SimPtr(reg, 0, expr.ty)
            for fi in expr.field_inits:
                fv = self._eval_expr(fi.value, frame)
                self._mem.write_value(SimPtr(reg, fi.offset, fi.ty), fi.ty, self._mem.convert(fv, fi.value.ty, fi.ty))
            return base

        if isinstance(expr, SCast):
            return self._mem.convert(self._eval_expr(expr.value, frame), expr.value.ty, expr.ty)

        if isinstance(expr, SZeroInit):
            sz = self._types.size_of(expr.ty)
            if isinstance(expr.ty, (StructSType, ArraySType)):
                reg = self._mem.alloc_region(sz, name='zero_init')
                frame.regions.append(reg)
                return SimPtr(reg, 0, expr.ty)
            if isinstance(expr.ty, (PtrSType, RefSType)):
                return SimPtr(None, 0, expr.ty.elem)
            return 0.0 if is_float_st(expr.ty) else 0

        if isinstance(expr, SStackAlloc):
            reg = self._mem.alloc_region(expr.size, name='stack_alloc')
            frame.regions.append(reg)
            return SimPtr(reg, 0, S_VOID)

        if isinstance(expr, SAtomicOp):
            return self._eval_atomic(expr, frame)

        raise Llpy2Error(f'unsupported expression in Llpy2Simulator: {type(expr).__name__}')

    def _eval_compare(self, expr: SCompare, frame: _SimFrame) -> bool:
        left_v = self._eval_expr(expr.operands[0], frame)
        left_ty = expr.operands[0].ty

        for op, r_expr, cty in zip(expr.ops, expr.operands[1:], expr.common_tys):
            right_v = self._eval_expr(r_expr, frame)
            lc = self._mem.convert(left_v, left_ty, cty)
            rc = self._mem.convert(right_v, r_expr.ty, cty)
            if isinstance(lc, SimPtr) or isinstance(rc, SimPtr):
                la = self._mem.ptr_to_int(lc) if isinstance(lc, SimPtr) else int(lc)
                ra = self._mem.ptr_to_int(rc) if isinstance(rc, SimPtr) else int(rc)
                ok = self._cmp_vals(op, la, ra)
            else:
                ok = self._cmp_vals(op, lc, rc)
            if not ok:
                return False
            left_v = right_v
            left_ty = r_expr.ty

        return True

    def _eval_binop(
            self,
            op: SBinOpKind,
            lv: ta.Any,
            lty: SType,
            rv: ta.Any,
            rty: SType,
            out_ty: SType,
            ptr_stride: int,
            ptr_diff_stride: int,
    ) -> ta.Any:
        if ptr_stride:
            lp = check.isinstance(lv, SimPtr)
            delta = int(rv) * ptr_stride
            if op is SBinOpKind.SUB:
                delta = -delta
            return SimPtr(lp.region, lp.offset + delta, lp.elem_ty, bound_lo=lp.bound_lo, bound_hi=lp.bound_hi)

        if ptr_diff_stride:
            la = self._mem.ptr_to_int(check.isinstance(lv, SimPtr))
            ra = self._mem.ptr_to_int(check.isinstance(rv, SimPtr))
            return c_trunc_div(la - ra, ptr_diff_stride)

        if is_float_st(out_ty):
            a, b = float(lv), float(rv)
            if op is SBinOpKind.ADD:
                return a + b
            if op is SBinOpKind.SUB:
                return a - b
            if op is SBinOpKind.MUL:
                return a * b
            if op is SBinOpKind.DIV:
                return a / b
            raise Llpy2Error(f'unsupported float binop: {op}')

        a_i = wrap_int(int(self._mem.convert(lv, lty, out_ty)), out_ty, self._types)
        b_i = wrap_int(int(self._mem.convert(rv, rty, out_ty)), out_ty, self._types)

        if op is SBinOpKind.ADD:
            res = a_i + b_i
        elif op is SBinOpKind.SUB:
            res = a_i - b_i
        elif op is SBinOpKind.MUL:
            res = a_i * b_i
        elif op is SBinOpKind.DIV:
            res = c_trunc_div(a_i, b_i)
        elif op is SBinOpKind.REM:
            res = c_trunc_rem(a_i, b_i)
        elif op is SBinOpKind.AND:
            res = a_i & b_i
        elif op is SBinOpKind.OR:
            res = a_i | b_i
        elif op is SBinOpKind.XOR:
            res = a_i ^ b_i
        elif op is SBinOpKind.SHL:
            res = a_i << (b_i & 63)
        elif op is SBinOpKind.SHR:
            res = a_i >> (b_i & 63)
        else:
            raise Llpy2Error(f'unsupported int binop: {op}')

        return wrap_int(res, out_ty, self._types)

    def _cmp_vals(self, op: SCmpOp, a: ta.Any, b: ta.Any) -> bool:
        if op is SCmpOp.EQ:
            return bool(a == b)

        if op is SCmpOp.NE:
            return bool(a != b)

        if op is SCmpOp.LT:
            return bool(a < b)

        if op is SCmpOp.LE:
            return bool(a <= b)

        if op is SCmpOp.GT:
            return bool(a > b)

        if op is SCmpOp.GE:
            return bool(a >= b)

        raise Llpy2Error(f'unsupported compare op: {op}')

    def _eval_atomic(self, expr: SAtomicOp, frame: _SimFrame) -> ta.Any:
        if expr.kind is SAtomicKind.FENCE:
            with self._mem.atomic_lock:
                return None

        pe = check.not_none(expr.ptr)
        ptr = check.isinstance(self._eval_expr(pe, frame), SimPtr)
        pt = decay_st(pe.ty)
        elem_ty = strip_atomic_st(pt.elem) if isinstance(pt, (PtrSType, RefSType)) else expr.ty

        with self._mem.atomic_lock:
            if expr.kind is SAtomicKind.LOAD:
                return self._mem.read_scalar(ptr, elem_ty)

            if expr.kind is SAtomicKind.STORE:
                ve = check.not_none(expr.value)
                v = self._mem.convert(self._eval_expr(ve, frame), ve.ty, elem_ty)
                self._mem.write_scalar(ptr, elem_ty, v)
                return None

            if expr.kind in (SAtomicKind.ADD, SAtomicKind.SUB, SAtomicKind.XCHG):
                ve = check.not_none(expr.value)
                old = self._mem.read_scalar(ptr, elem_ty)
                dv = self._mem.convert(self._eval_expr(ve, frame), ve.ty, elem_ty)
                if expr.kind is SAtomicKind.ADD:
                    nxt = wrap_int(int(old) + int(dv), elem_ty, self._types)
                elif expr.kind is SAtomicKind.SUB:
                    nxt = wrap_int(int(old) - int(dv), elem_ty, self._types)
                else:
                    nxt = dv
                self._mem.write_scalar(ptr, elem_ty, nxt)
                return old

            if expr.kind is SAtomicKind.CAS:
                exp_p = check.isinstance(self._eval_expr(check.not_none(expr.expected_ptr), frame), SimPtr)
                des_e = check.not_none(expr.value)
                des = self._mem.convert(self._eval_expr(des_e, frame), des_e.ty, elem_ty)
                cur = self._mem.read_scalar(ptr, elem_ty)
                exp = self._mem.read_scalar(exp_p, elem_ty)
                if cur == exp:
                    self._mem.write_scalar(ptr, elem_ty, des)
                    return True
                self._mem.write_scalar(exp_p, elem_ty, cur)
                return False

        raise Llpy2Error(f'unsupported atomic op in Llpy2Simulator: {expr.kind}')
