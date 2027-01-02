"""
MIR expression, lvalue, memory-copy, binop, atomic, and intrinsic lowering (`MirExprEmitter`).
"""
import typing as ta

from paal.mir.nodes import CC_DEFAULT
from paal.mir.nodes import CC_PRESERVE_ALL
from paal.mir.nodes import CC_PRESERVE_GPR
from paal.mir.nodes import Const
from paal.mir.nodes import ScalarConst
from paal.mir.nodes import Temp
from paal.mir.nodes import Ty
from paal.mir.nodes import Value
from paal.tools.c.ir import MemoryOrder
from paal.utils import check

from ...decls import CALL_CC_PRESERVE_ALL
from ...decls import CALL_CC_PRESERVE_GPR
from ...errors import LowerError
from ...sema.nodes import SAddrOf
from ...sema.nodes import SAtomicKind
from ...sema.nodes import SAtomicOp
from ...sema.nodes import SBinOp
from ...sema.nodes import SBinOpKind
from ...sema.nodes import SBoolOp
from ...sema.nodes import SCall
from ...sema.nodes import SCast
from ...sema.nodes import SCompare
from ...sema.nodes import SConst
from ...sema.nodes import SCStr
from ...sema.nodes import SDeref
from ...sema.nodes import SExpr
from ...sema.nodes import SField
from ...sema.nodes import SFn
from ...sema.nodes import SGlobalRef
from ...sema.nodes import SIfExp
from ...sema.nodes import SIndex
from ...sema.nodes import SIndirectCall
from ...sema.nodes import SIntrinsicCall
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
from ...sema.types import PtrSType
from ...sema.types import RefSType
from ...sema.types import SemaTypeSystem
from ...sema.types import StructSType
from ...sema.types import SType
from ...sema.types import decay_st
from ...sema.types import is_float_st
from ...sema.types import strip_atomic_st
from .hooks import MirIntrinsicHook
from .state import MirEmitState
from .types import MirTypeHelper
from .types import pack_f32_bits
from .types import pack_f64_bits


InlineCalleeFn: ta.TypeAlias = ta.Callable[
    [SFn, MirEmitState, ta.Sequence[Value], str, ta.Mapping[str, int] | None],
    Temp | None,
]
MirSymValue: ta.TypeAlias = int | Value
MirSymResolver: ta.TypeAlias = ta.Callable[[str], MirSymValue | None]
MirCStrPinner: ta.TypeAlias = ta.Callable[[str], MirSymValue]


def _extract_exact_addr(expr: SExpr, st: MirEmitState) -> int | None:
    """Return the exact `ob_type` address if `expr` (unwrapping casts/moves) names an exact-typed var."""

    cur: SExpr = expr
    while isinstance(cur, (SCast, SMove)):
        cur = cur.value if isinstance(cur, SCast) else cur.target

    if isinstance(cur, SVar):
        return st.exact_types.get(cur.name)

    return None


def _to_mir_cc(cc: str) -> int:
    if cc == CALL_CC_PRESERVE_GPR:
        return CC_PRESERVE_GPR

    if cc == CALL_CC_PRESERVE_ALL:
        return CC_PRESERVE_ALL

    return CC_DEFAULT


##


class MirExprEmitter:
    """Stateless collaborator emitting `paal.mir` instructions for typed `SExpr` nodes."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            mir_types: MirTypeHelper,
            syms: ta.Mapping[str, MirSymValue] | None = None,
            sym_resolver: MirSymResolver | None = None,
            cstr_pinner: MirCStrPinner | None = None,
            hooks: ta.Sequence[MirIntrinsicHook] = (),
    ) -> None:
        super().__init__()

        self._types = types
        self._mir_types = mir_types
        self._syms: dict[str, MirSymValue] = dict(syms) if syms else {}
        self._sym_resolver = sym_resolver
        self._cstr_pinner = cstr_pinner
        self._hook_by_name: dict[str, MirIntrinsicHook] = {}

        for h in hooks:
            for iname in h.specs():
                self._hook_by_name[iname] = h

    def _resolve_sym_value(self, name: str) -> Value | None:
        raw = self._syms.get(name)
        if raw is None and self._sym_resolver is not None:
            raw = self._sym_resolver(name)

        if raw is None:
            return None

        return raw if isinstance(raw, Value) else Const(raw)

    def emit_lval_addr(
            self,
            expr: SExpr,
            st: MirEmitState,
            inline_fn: InlineCalleeFn,
    ) -> tuple[Value, SType]:
        b = st.b

        if isinstance(expr, SVar):
            slot, ty = st.locals[expr.name]
            return slot, ty

        if isinstance(expr, SField):
            if expr.via_ptr or not isinstance(expr.base, (SVar, SField, SIndex, SDeref)):
                base_addr = self.emit_expr(expr.base, st, inline_fn)
            else:
                base_addr, _ = self.emit_lval_addr(expr.base, st, inline_fn)
            if expr.offset == 0:
                return base_addr, expr.ty
            return b.add(base_addr, ScalarConst(expr.offset), ty=Ty.L), expr.ty

        if isinstance(expr, SIndex):
            base_v = self.emit_expr(expr.base, st, inline_fn)
            idx_v = self._mir_types.convert(b, self.emit_expr(expr.index, st, inline_fn), expr.index.ty, S_I64)
            off: Value = idx_v if expr.stride == 1 else b.mul(idx_v, ScalarConst(expr.stride), ty=Ty.L)
            return b.add(base_v, off, ty=Ty.L), expr.ty

        if isinstance(expr, SDeref):
            return self.emit_expr(expr.ptr, st, inline_fn), expr.ty

        raise LowerError(f'expression not addressable in MirEmitter: {type(expr).__name__}')

    def load_from_addr(self, addr: Value, ty: SType, st: MirEmitState) -> Value:
        b = st.b
        if isinstance(ty, (StructSType, ArraySType)):
            return addr

        is_atom = isinstance(ty, AtomicSType)
        raw = strip_atomic_st(ty)
        mty = check.not_none(self._mir_types.mir_ty(raw))

        if is_atom:
            return b.load(addr, ty=mty, op=self._mir_types.load_op(raw), atomic='acquire')

        return b.load(addr, ty=mty, op=self._mir_types.load_op(raw))

    def store_to_addr(
            self,
            addr: Value,
            dst_ty: SType,
            val: Value,
            src_ty: SType,
            st: MirEmitState,
    ) -> None:
        b = st.b
        if isinstance(dst_ty, StructSType):
            self.emit_copy_bytes(addr, val, self._types.size_of(dst_ty), st)
            return

        is_atom = isinstance(dst_ty, AtomicSType)
        raw = strip_atomic_st(dst_ty)
        conv = self._mir_types.convert(b, val, src_ty, raw)
        mty = check.not_none(self._mir_types.mir_ty(raw))

        if is_atom:
            b.store(conv, addr, ty=mty, op=self._mir_types.store_op(raw), atomic='release')
        else:
            b.store(conv, addr, ty=mty, op=self._mir_types.store_op(raw))

    def emit_zero(self, dst: Value, size: int, st: MirEmitState) -> None:
        b = st.b
        off = 0

        while off + 8 <= size:
            a = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            b.store(ScalarConst(0), a, ty=Ty.L)
            off += 8

        while off < size:
            a = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            b.store(ScalarConst(0), a, ty=Ty.W, op='storeb')
            off += 1

    def emit_copy_bytes(self, dst: Value, src: Value, size: int, st: MirEmitState) -> None:
        b = st.b
        off = 0

        while off + 8 <= size:
            da = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            sa = src if off == 0 else b.add(src, ScalarConst(off), ty=Ty.L)
            w = b.load(sa, ty=Ty.L)
            b.store(w, da, ty=Ty.L)
            off += 8

        while off < size:
            da = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            sa = src if off == 0 else b.add(src, ScalarConst(off), ty=Ty.L)
            bv = b.load(sa, ty=Ty.W, op='loadub')
            b.store(bv, da, ty=Ty.W, op='storeb')
            off += 1

    def emit_expr(self, expr: SExpr, st: MirEmitState, inline_fn: InlineCalleeFn) -> Value:
        b = st.b

        if isinstance(expr, SConst):
            if isinstance(expr.value, float):
                mty = self._mir_types.mir_ty(expr.ty)
                if mty is Ty.S:
                    return b.from_bits32(Const(pack_f32_bits(expr.value)))
                return b.from_bits(Const(pack_f64_bits(expr.value)))
            iv = 1 if (isinstance(expr.value, bool) and expr.value) else int(expr.value or 0)
            return Const(iv) if expr.is_addr else ScalarConst(iv)

        # Callsite `exact=` static-type provenance folding: `param.ob_type` -> constant type address.
        if (
            isinstance(expr, SField) and
            expr.field == 'ob_type' and
            (exact_addr := _extract_exact_addr(expr.base, st)) is not None
        ):
            return Const(exact_addr)

        if isinstance(expr, (SVar, SField, SIndex, SDeref)):
            addr, ty = self.emit_lval_addr(expr, st, inline_fn)
            return self.load_from_addr(addr, ty, st)

        if isinstance(expr, SAddrOf):
            if isinstance(expr.target, (SVar, SField, SIndex, SDeref)):
                addr, _ = self.emit_lval_addr(expr.target, st, inline_fn)
                return addr
            return self.emit_expr(expr.target, st, inline_fn)

        if isinstance(expr, SMove):
            return self.emit_expr(expr.target, st, inline_fn)

        if isinstance(expr, SUnary):
            ov = self.emit_expr(expr.operand, st, inline_fn)
            if expr.op is SUnaryOp.NOT:
                c = self._mir_types.to_cond(b, ov, expr.operand.ty)
                return b.cmp('ceqw', c, ScalarConst(0), ty=Ty.W)
            mty = check.not_none(self._mir_types.mir_ty(expr.ty))
            if expr.op is SUnaryOp.NEG:
                return b.sub(ScalarConst(0), ov, ty=mty)
            return b.xor(ov, ScalarConst(-1), ty=mty)

        if isinstance(expr, SBinOp):
            lv = self.emit_expr(expr.lhs, st, inline_fn)
            rv = self.emit_expr(expr.rhs, st, inline_fn)
            return self.emit_binop_values(
                expr.op,
                lv,
                expr.lhs.ty,
                rv,
                expr.rhs.ty,
                expr.ty,
                expr.ptr_stride,
                expr.ptr_diff_stride,
                st,
            )

        if isinstance(expr, SBoolOp):
            return self._emit_boolop(expr, st, inline_fn)

        if isinstance(expr, SCompare):
            return self._emit_compare(expr, st, inline_fn)

        if isinstance(expr, SIfExp):
            return self._emit_ifexp(expr, st, inline_fn)

        if isinstance(expr, SCall):
            return self._emit_call(expr, st, inline_fn)

        if isinstance(expr, SIndirectCall):
            return self._emit_indirect_call(expr, st, inline_fn)

        if isinstance(expr, SStructInit):
            sz = self._types.size_of(expr.ty)
            slot = st.alloc_entry(sz)
            self.emit_zero(slot, sz, st)
            for fi in expr.field_inits:
                fv = self.emit_expr(fi.value, st, inline_fn)
                faddr: Value = slot if fi.offset == 0 else b.add(slot, ScalarConst(fi.offset), ty=Ty.L)
                self.store_to_addr(faddr, fi.ty, fv, fi.value.ty, st)
            return slot

        if isinstance(expr, SCast):
            return self._mir_types.convert(b, self.emit_expr(expr.value, st, inline_fn), expr.value.ty, expr.ty)

        if isinstance(expr, SZeroInit):
            sz = self._types.size_of(expr.ty)
            slot = st.alloc_entry(sz)
            self.emit_zero(slot, sz, st)
            if isinstance(expr.ty, (StructSType, ArraySType)):
                return slot
            return self.load_from_addr(slot, expr.ty, st)

        if isinstance(expr, SStackAlloc):
            return st.alloc_entry(expr.size)

        if isinstance(expr, SAtomicOp):
            return self._emit_atomic(expr, st, inline_fn)

        if isinstance(expr, SIntrinsicCall):
            hook = self._hook_by_name.get(expr.name)
            if hook is None:
                raise LowerError(f'no MirIntrinsicHook registered for intrinsic {expr.name!r}')
            arg_vs = [self.emit_expr(a, st, inline_fn) for a in expr.args]
            hres = hook.emit(b, expr.name, arg_vs, expr.const_args)
            return hres if hres is not None else ScalarConst(0)

        if isinstance(expr, SCStr):
            if self._cstr_pinner is None:
                raise LowerError('cstr(...) in MirEmitter requires an injected cstr_pinner')
            pinned = self._cstr_pinner(expr.text)
            return pinned if isinstance(pinned, Value) else Const(pinned)

        if isinstance(expr, SGlobalRef):
            sym_val = self._resolve_sym_value(expr.name)
            if sym_val is None:
                raise LowerError(f'unresolved global symbol {expr.name!r} in MirEmitter')
            return sym_val

        raise LowerError(f'unsupported semantic expression in MirEmitter: {type(expr).__name__}')

    def _emit_boolop(self, expr: SBoolOp, st: MirEmitState, inline_fn: InlineCalleeFn) -> Value:
        b = st.b
        slot = st.alloc_entry(4)
        end_lbl = st.fresh_lbl('bo_e_')

        for idx, v_expr in enumerate(expr.values):
            c = self._mir_types.to_cond(b, self.emit_expr(v_expr, st, inline_fn), v_expr.ty)
            b.store(c, slot, ty=Ty.W)
            if idx + 1 < len(expr.values):
                nxt_lbl = st.fresh_lbl('bo_n_')
                b.jnz(c, nxt_lbl, end_lbl) if expr.is_and else b.jnz(c, end_lbl, nxt_lbl)
                st.switch(nxt_lbl)

        b.jmp(end_lbl)
        st.switch(end_lbl)
        return b.load(slot, ty=Ty.W)

    def _emit_compare(self, expr: SCompare, st: MirEmitState, inline_fn: InlineCalleeFn) -> Value:
        b = st.b
        left_v = self.emit_expr(expr.operands[0], st, inline_fn)
        left_ty = expr.operands[0].ty
        acc: Value | None = None

        for op, r_expr, cty in zip(expr.ops, expr.operands[1:], expr.common_tys):
            right_v = self.emit_expr(r_expr, st, inline_fn)
            lc = self._mir_types.convert(b, left_v, left_ty, cty)
            rc = self._mir_types.convert(b, right_v, r_expr.ty, cty)
            r = b.cmp(self._mir_types.cmp_op(op, cty), lc, rc, ty=Ty.W)
            acc = r if acc is None else b.and_(acc, r, ty=Ty.W)
            left_v = right_v
            left_ty = r_expr.ty

        return check.not_none(acc)

    def _emit_ifexp(self, expr: SIfExp, st: MirEmitState, inline_fn: InlineCalleeFn) -> Value:
        b = st.b
        cond = self._mir_types.to_cond(b, self.emit_expr(expr.cond, st, inline_fn), expr.cond.ty)
        t_lbl = st.fresh_lbl('ix_t_')
        f_lbl = st.fresh_lbl('ix_f_')
        e_lbl = st.fresh_lbl('ix_e_')
        slot = st.alloc_entry(self._types.size_of(expr.ty))

        b.jnz(cond, t_lbl, f_lbl)
        st.switch(t_lbl)
        tv = self.emit_expr(expr.if_true, st, inline_fn)
        self.store_to_addr(slot, expr.ty, tv, expr.if_true.ty, st)
        b.jmp(e_lbl)

        st.switch(f_lbl)
        fv = self.emit_expr(expr.if_false, st, inline_fn)
        self.store_to_addr(slot, expr.ty, fv, expr.if_false.ty, st)
        b.jmp(e_lbl)

        st.switch(e_lbl)
        return self.load_from_addr(slot, expr.ty, st)

    def _emit_call(self, expr: SCall, st: MirEmitState, inline_fn: InlineCalleeFn) -> Value:
        b = st.b
        if not expr.is_extern and expr.callee_name in st.mod_fns:
            callee_fn = st.mod_fns[expr.callee_name]
            arg_vs = [
                self._mir_types.convert(b, self.emit_expr(a, st, inline_fn), a.ty, expr.callee_sig.params[i][1])
                if i < len(expr.callee_sig.params) else self.emit_expr(a, st, inline_fn)
                for i, a in enumerate(expr.args)
            ]
            child_exact: dict[str, int] = {}
            if st.exact_types:
                for p, arg_expr in zip(callee_fn.params, expr.args):
                    if (ea := _extract_exact_addr(arg_expr, st)) is not None:
                        child_exact[p.name] = ea

            res = inline_fn(
                callee_fn,
                st,
                arg_vs,
                st.fresh_lbl(f'in_{expr.callee_name}_'),
                child_exact or None,
            )
            return res if res is not None else ScalarConst(0)

        target_val = self._resolve_sym_value(expr.callee_name)
        if target_val is None:
            raise LowerError(f'unresolved external symbol {expr.callee_name!r} in MirEmitter')

        cargs: list[tuple[Ty, Value]] = []
        for idx, a in enumerate(expr.args):
            av = self.emit_expr(a, st, inline_fn)
            pty = expr.callee_sig.params[idx][1] if idx < len(expr.callee_sig.params) else decay_st(a.ty)
            cv = self._mir_types.convert(b, av, a.ty, pty)
            cargs.append((check.not_none(self._mir_types.mir_ty(pty)), cv))

        rty = self._mir_types.mir_ty(expr.callee_sig.ret)
        res = b.call(target_val, cargs, ty=rty, cc=_to_mir_cc(expr.cc))
        return res if res is not None else ScalarConst(0)

    def _emit_indirect_call(
            self,
            expr: SIndirectCall,
            st: MirEmitState,
            inline_fn: InlineCalleeFn,
    ) -> Value:
        b = st.b
        callee_v = self.emit_expr(expr.callee, st, inline_fn)
        cargs: list[tuple[Ty, Value]] = []

        for idx, a in enumerate(expr.args):
            av = self.emit_expr(a, st, inline_fn)
            pty = expr.callee_sig.params[idx][1] if idx < len(expr.callee_sig.params) else decay_st(a.ty)
            cv = self._mir_types.convert(b, av, a.ty, pty)
            cargs.append((check.not_none(self._mir_types.mir_ty(pty)), cv))

        rty = self._mir_types.mir_ty(expr.callee_sig.ret)
        res = b.call(callee_v, cargs, ty=rty)
        return res if res is not None else ScalarConst(0)

    def emit_binop_values(
            self,
            op: SBinOpKind,
            lv: Value,
            lty: SType,
            rv: Value,
            rty: SType,
            out_ty: SType,
            ptr_stride: int,
            ptr_diff_stride: int,
            st: MirEmitState,
    ) -> Value:
        b = st.b

        if ptr_stride:
            idx = self._mir_types.convert(b, rv, rty, S_I64)
            scaled: Value = idx if ptr_stride == 1 else b.mul(idx, ScalarConst(ptr_stride), ty=Ty.L)
            return b.sub(lv, scaled, ty=Ty.L) if op is SBinOpKind.SUB else b.add(lv, scaled, ty=Ty.L)

        if ptr_diff_stride:
            diff = b.sub(lv, rv, ty=Ty.L)
            return diff if ptr_diff_stride == 1 else b.div(diff, ScalarConst(ptr_diff_stride), ty=Ty.L)

        lc = self._mir_types.convert(b, lv, lty, out_ty)
        rc = self._mir_types.convert(b, rv, rty, out_ty)
        mty = check.not_none(self._mir_types.mir_ty(out_ty))
        signed = self._mir_types.is_signed(out_ty)

        if op is SBinOpKind.ADD:
            return b.add(lc, rc, ty=mty)

        if op is SBinOpKind.SUB:
            return b.sub(lc, rc, ty=mty)

        if op is SBinOpKind.MUL:
            return b.mul(lc, rc, ty=mty)

        if op is SBinOpKind.DIV:
            return b.div(lc, rc, ty=mty) if (signed or is_float_st(out_ty)) else b.udiv(lc, rc, ty=mty)

        if op is SBinOpKind.REM:
            return b.rem(lc, rc, ty=mty) if signed else b.urem(lc, rc, ty=mty)

        if op is SBinOpKind.AND:
            return b.and_(lc, rc, ty=mty)

        if op is SBinOpKind.OR:
            return b.or_(lc, rc, ty=mty)

        if op is SBinOpKind.XOR:
            return b.xor(lc, rc, ty=mty)

        if op is SBinOpKind.SHL:
            return b.shl(lc, rc, ty=mty)

        if op is SBinOpKind.SHR:
            return b.sar(lc, rc, ty=mty) if signed else b.shr(lc, rc, ty=mty)

        raise LowerError(f'unsupported binop in MirEmitter: {op}')

    def _emit_atomic(self, expr: SAtomicOp, st: MirEmitState, inline_fn: InlineCalleeFn) -> Value:
        b = st.b

        if expr.kind is SAtomicKind.LOAD:
            pv = self.emit_expr(check.not_none(expr.ptr), st, inline_fn)
            mty = check.not_none(self._mir_types.mir_ty(expr.ty))
            amode: ta.Literal['relaxed', 'acquire'] = 'relaxed' if expr.order is MemoryOrder.RELAXED else 'acquire'
            return b.load(pv, ty=mty, op=self._mir_types.load_op(expr.ty), atomic=amode)

        if expr.kind is SAtomicKind.STORE:
            pe = check.not_none(expr.ptr)
            ve = check.not_none(expr.value)
            pv = self.emit_expr(pe, st, inline_fn)
            pt = decay_st(pe.ty)
            elem = strip_atomic_st(pt.elem) if isinstance(pt, (PtrSType, RefSType)) else ve.ty
            vv = self._mir_types.convert(b, self.emit_expr(ve, st, inline_fn), ve.ty, elem)
            mty = check.not_none(self._mir_types.mir_ty(elem))
            smode: ta.Literal['relaxed', 'release'] = 'relaxed' if expr.order is MemoryOrder.RELAXED else 'release'
            b.store(vv, pv, ty=mty, op=self._mir_types.store_op(elem), atomic=smode)
            return ScalarConst(0)

        raise LowerError(f'atomic op {expr.kind.value!r} not yet supported directly in MirEmitter (use CirEmitter)')
