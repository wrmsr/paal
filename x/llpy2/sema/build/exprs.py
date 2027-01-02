"""
Expression and lvalue lowering (`ExprBuilder`) + constant-folding helpers for `x.llpy2.sema.build`.
"""
import ast
import enum as py_enum
import types as pytypes

from paal.tools.c.types import C_INT
from paal.utils import check

from ...decls import ExternFn
from ...decls import GlobalVar
from ...decls import get_fn_meta
from ...errors import SemaError
from ..astcache import AstSourceCache
from ..astcache import span_of
from ..nodes import SBinOp
from ..nodes import SBinOpKind
from ..nodes import SBoolOp
from ..nodes import SCmpOp
from ..nodes import SCompare
from ..nodes import SConst
from ..nodes import SCStr
from ..nodes import SDeref
from ..nodes import SExpr
from ..nodes import SField
from ..nodes import SGlobalRef
from ..nodes import SIfExp
from ..nodes import SIndex
from ..nodes import SourceSpan
from ..nodes import SUnary
from ..nodes import SUnaryOp
from ..nodes import SVar
from ..types import S_BOOL
from ..types import S_CSTR
from ..types import S_F64
from ..types import S_I64
from ..types import S_NONE
from ..types import FnPtrSType
from ..types import NoneSType
from ..types import NullableSType
from ..types import PtrSType
from ..types import RefSType
from ..types import ScalarSType
from ..types import SemaTypeSystem
from ..types import StructSType
from ..types import SType
from ..types import VoidSType
from ..types import decay_st
from ..types import is_int_st
from ..types import pointee_st
from ..types import strip_atomic_st
from ..unions import SumTypeRegistry
from .calls import CallBuilder
from .intrinsics import ExprLowering
from .registry import FunctionScope
from .registry import ModuleRegistry
from .sumops import build_is_none_expr
from .sumops import coerce_to_expected
from .sumops import extract_narrowing
from .sumops import narrow_variant_lval
from .typeann import TypeAnnotationResolver
from .typeann import build_fn_ns


##
# Operator translation and compile-time constant folding helpers.


def binop_kind(op: ast.operator) -> SBinOpKind:
    if isinstance(op, ast.Add):
        return SBinOpKind.ADD

    if isinstance(op, ast.Sub):
        return SBinOpKind.SUB

    if isinstance(op, ast.Mult):
        return SBinOpKind.MUL

    if isinstance(op, (ast.Div, ast.FloorDiv)):
        return SBinOpKind.DIV

    if isinstance(op, ast.Mod):
        return SBinOpKind.REM

    if isinstance(op, ast.BitAnd):
        return SBinOpKind.AND

    if isinstance(op, ast.BitOr):
        return SBinOpKind.OR

    if isinstance(op, ast.BitXor):
        return SBinOpKind.XOR

    if isinstance(op, ast.LShift):
        return SBinOpKind.SHL

    if isinstance(op, ast.RShift):
        return SBinOpKind.SHR

    raise SemaError(f'unsupported binary operator: {type(op).__name__}')


def cmp_op(op: ast.cmpop) -> SCmpOp:
    if isinstance(op, ast.Eq):
        return SCmpOp.EQ

    if isinstance(op, ast.NotEq):
        return SCmpOp.NE

    if isinstance(op, ast.Lt):
        return SCmpOp.LT

    if isinstance(op, ast.LtE):
        return SCmpOp.LE

    if isinstance(op, ast.Gt):
        return SCmpOp.GT

    if isinstance(op, ast.GtE):
        return SCmpOp.GE

    if isinstance(op, ast.Is):
        return SCmpOp.EQ

    if isinstance(op, ast.IsNot):
        return SCmpOp.NE

    raise SemaError(f'unsupported comparison operator: {type(op).__name__}')


def fold_int_binop(op: SBinOpKind, a: int, b: int) -> int | None:
    if op is SBinOpKind.ADD:
        return a + b

    if op is SBinOpKind.SUB:
        return a - b

    if op is SBinOpKind.MUL:
        return a * b

    if op is SBinOpKind.AND:
        return a & b

    if op is SBinOpKind.OR:
        return a | b

    if op is SBinOpKind.XOR:
        return a ^ b

    if op is SBinOpKind.SHL and 0 <= b < 64:
        return a << b

    if op is SBinOpKind.SHR and 0 <= b < 64:
        return a >> b

    return None


def fold_cmp(op: SCmpOp, a: float | bool, b: float | bool) -> bool:
    if op is SCmpOp.EQ:
        return a == b

    if op is SCmpOp.NE:
        return a != b

    if op is SCmpOp.LT:
        return a < b

    if op is SCmpOp.LE:
        return a <= b

    if op is SCmpOp.GT:
        return a > b

    if op is SCmpOp.GE:
        return a >= b

    raise SemaError(f'unsupported comparison op: {op!r}')


##


class ExprBuilder(ExprLowering):
    """Lowers Python AST expressions and lvalues into typed `SExpr` nodes."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            sums: SumTypeRegistry,
            registry: ModuleRegistry,
            type_ann: TypeAnnotationResolver,
            ast_cache: AstSourceCache,
            calls: CallBuilder,
    ) -> None:
        super().__init__()

        self._types = types
        self._sums = sums
        self._registry = registry
        self._type_ann = type_ann
        self._ast_cache = ast_cache
        self._calls = calls

    def build_lval(self, node: ast.expr, scope: FunctionScope) -> SExpr:
        sp = span_of(node, scope.filename)

        if isinstance(node, ast.Name):
            if node.id in scope.locals:
                orig_ty = scope.locals[node.id]
                raw_var = SVar(ty=orig_ty, span=sp, name=node.id)
                rem = scope.narrowed.get(node.id)
                if rem is not None and len(rem) == 1:
                    return narrow_variant_lval(raw_var, orig_ty, rem[0], sp, self._sums)
                return raw_var

            if node.id in self._registry.globals_map:
                sg = self._registry.globals_map[node.id]
                return SGlobalRef(
                    ty=sg.ty,
                    span=sp,
                    name=sg.name,
                    extern=sg.extern,
                    thread_local=sg.thread_local,
                )

            obj = scope.ns.get(node.id)
            if isinstance(obj, GlobalVar):
                sg = self._registry.register_global(obj, scope.ns)
                return SGlobalRef(
                    ty=sg.ty,
                    span=sp,
                    name=sg.name,
                    extern=sg.extern,
                    thread_local=sg.thread_local,
                )

            raise SemaError(f'{sp.fmt()}: undeclared lvalue variable: {node.id!r}')

        if isinstance(node, ast.Attribute):
            if node.attr == 'deref':
                pv = self.build_expr(node.value, scope)
                pt = pointee_st(pv.ty)
                if pt is None:
                    raise SemaError(f'{sp.fmt()}: .deref requires a pointer or ref, got {pv.ty!r}')
                return SDeref(ty=pt, span=sp, ptr=pv)

            base = self.build_expr(node.value, scope)
            bty = strip_atomic_st(base.ty)
            if isinstance(bty, (PtrSType, RefSType)) and isinstance(bty.elem, StructSType):
                st = bty.elem
                via_ptr = True
            elif isinstance(bty, StructSType):
                st = bty
                via_ptr = False
            else:
                raise SemaError(f'{sp.fmt()}: cannot access field {node.attr!r} on non-struct type {bty!r}')

            off, fty = self._types.field_info(st, node.attr)
            return SField(ty=fty, span=sp, base=base, field=node.attr, offset=off, via_ptr=via_ptr)

        if isinstance(node, ast.Subscript):
            base = self.build_expr(node.value, scope)
            idx = self.build_expr(node.slice, scope)
            pt = pointee_st(base.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: cannot index non-pointer/array type {base.ty!r}')
            stride = self._types.size_of(pt)
            return SIndex(ty=pt, span=sp, base=base, index=idx, stride=stride)

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'deref':
            pv = self.build_expr(node.args[0], scope)
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: deref() requires a pointer or ref')
            return SDeref(ty=pt, span=sp, ptr=pv)

        raise SemaError(f'{sp.fmt()}: expression is not assignable / addressable: {ast.dump(node)}')

    def build_expr(self, node: ast.expr, scope: FunctionScope) -> SExpr:
        sp = span_of(node, scope.filename)

        if isinstance(node, ast.Constant):
            return self._build_constant(node, sp)

        if isinstance(node, ast.Name):
            return self._build_name(node, sp, scope)

        if isinstance(node, ast.Attribute):
            if (
                isinstance(node.value, ast.Name) and
                node.value.id not in scope.locals and
                node.value.id not in self._registry.globals_map
            ):
                mod_obj = scope.ns.get(node.value.id)
                if (
                    isinstance(mod_obj, type) and
                    issubclass(mod_obj, py_enum.IntEnum) and
                    hasattr(mod_obj, node.attr)
                ):
                    member = getattr(mod_obj, node.attr)
                    if isinstance(member, py_enum.IntEnum):
                        members = tuple((m.name, int(m.value)) for m in mod_obj)
                        ety = ScalarSType(mod_obj.__name__, C_INT, enum_members=members)
                        return SConst(ty=ety, span=sp, value=int(member.value), cval=int(member.value))

                if isinstance(mod_obj, pytypes.ModuleType) and hasattr(mod_obj, node.attr):
                    attr_val = getattr(mod_obj, node.attr)
                    if isinstance(attr_val, GlobalVar):
                        sg = self._registry.register_global(attr_val, scope.ns)
                        return SGlobalRef(
                            ty=sg.ty,
                            span=sp,
                            name=sg.name,
                            extern=sg.extern,
                            thread_local=sg.thread_local,
                        )
                    if isinstance(attr_val, bool):
                        return SConst(ty=S_BOOL, span=sp, value=attr_val, cval=attr_val)
                    if isinstance(attr_val, int):
                        return SConst(ty=S_I64, span=sp, value=attr_val, cval=attr_val)
                    if isinstance(attr_val, float):
                        return SConst(ty=S_F64, span=sp, value=attr_val, cval=attr_val)

            return self.build_lval(node, scope)

        if isinstance(node, ast.Subscript):
            return self.build_lval(node, scope)

        if isinstance(node, ast.UnaryOp):
            return self._build_unary(node, sp, scope)

        if isinstance(node, ast.BinOp):
            return self._build_binop(node, sp, scope)

        if isinstance(node, ast.BoolOp):
            is_and = isinstance(node.op, ast.And)
            saved_narrow = dict(scope.narrowed)
            vals_list: list[SExpr] = []
            try:
                for v in node.values:
                    vals_list.append(self.build_expr(v, scope))
                    t_upd, f_upd = extract_narrowing(v, scope, self._sums, self._type_ann)
                    step_upd = t_upd if is_and else f_upd
                    if step_upd:
                        scope.narrowed = {**scope.narrowed, **step_upd}
            finally:
                scope.narrowed = saved_narrow
            return SBoolOp(ty=S_BOOL, span=sp, is_and=is_and, values=tuple(vals_list))

        if isinstance(node, ast.Compare):
            return self._build_compare(node, sp, scope)

        if isinstance(node, ast.IfExp):
            return self._build_ifexp(node, sp, scope)

        if isinstance(node, ast.Call):
            return self._calls.build_call(node, sp, scope, self)

        raise SemaError(f'{sp.fmt()}: unsupported Python expression in llpy2: {type(node).__name__}')

    def _build_constant(self, node: ast.Constant, sp: SourceSpan) -> SExpr:
        if isinstance(node.value, bool):
            return SConst(ty=S_BOOL, span=sp, value=node.value, cval=node.value)

        if isinstance(node.value, int):
            return SConst(ty=S_I64, span=sp, value=node.value, cval=node.value)

        if isinstance(node.value, float):
            return SConst(ty=S_F64, span=sp, value=node.value, cval=node.value)

        if node.value is None:
            return SConst(ty=S_NONE, span=sp, value=0, cval=0)

        if isinstance(node.value, str):
            return SCStr(ty=S_CSTR, span=sp, text=node.value)

        raise SemaError(f'{sp.fmt()}: unsupported constant: {node.value!r}')

    def _build_name(self, node: ast.Name, sp: SourceSpan, scope: FunctionScope) -> SExpr:
        if node.id in scope.const_locals:
            cv = scope.const_locals[node.id]
            if isinstance(cv, bool):
                return SConst(ty=S_BOOL, span=sp, value=cv, cval=cv)
            if isinstance(cv, float):
                return SConst(ty=S_F64, span=sp, value=cv, cval=cv)
            return SConst(ty=S_I64, span=sp, value=int(cv), cval=int(cv))

        if node.id in scope.locals or node.id in self._registry.globals_map:
            return self.build_lval(node, scope)

        if node.id in self._registry.c_consts:
            v = self._registry.c_consts[node.id]
            return SConst(ty=S_I64, span=sp, value=v, cval=v)

        obj = scope.ns.get(node.id)
        if isinstance(obj, GlobalVar):
            return self.build_lval(node, scope)

        if isinstance(obj, bool):
            return SConst(ty=S_BOOL, span=sp, value=obj, cval=obj)

        if isinstance(obj, int):
            return SConst(ty=S_I64, span=sp, value=obj, cval=obj)

        if isinstance(obj, float):
            return SConst(ty=S_F64, span=sp, value=obj, cval=obj)

        if isinstance(obj, pytypes.FunctionType) and (fmeta := get_fn_meta(obj)) is not None:
            ir_name = fmeta.symbol_name or fmeta.fn.__name__
            if ir_name not in self._registry.fn_sigs:
                fdef, filename = self._ast_cache.get(fmeta.fn)
                fns = build_fn_ns(fmeta.fn)
                self._registry.enqueue_fn(
                    ir_name=ir_name,
                    fn_obj=fmeta.fn,
                    fdef=fdef,
                    filename=filename,
                    ns=fns,
                    type_env={},
                    meta=fmeta,
                    fn_spec={},
                    is_method=False,
                    is_raii_exit=False,
                    default_self_ty=None,
                )
            sig = self._registry.fn_sigs[ir_name].sig
            return SGlobalRef(ty=FnPtrSType(sig), span=sp, name=ir_name, extern=False, is_function=True)

        if isinstance(obj, ExternFn):
            sig = self._registry.register_extern_fn(obj, scope.ns)
            self._registry.mark_extern_symbol(obj.name)
            return SGlobalRef(ty=FnPtrSType(sig), span=sp, name=obj.name, extern=True, is_function=True)

        raise SemaError(f'{sp.fmt()}: undeclared identifier in llpy2: {node.id!r}')

    def _build_unary(self, node: ast.UnaryOp, sp: SourceSpan, scope: FunctionScope) -> SExpr:
        v = self.build_expr(node.operand, scope)
        vty = strip_atomic_st(v.ty)

        if isinstance(node.op, ast.UAdd):
            return v

        if isinstance(node.op, ast.USub):
            if isinstance(v.cval, (int, float)) and not isinstance(v.cval, bool):
                nc = -v.cval
                return SConst(ty=vty, span=sp, value=nc, cval=nc)
            return SUnary(ty=vty, span=sp, op=SUnaryOp.NEG, operand=v)

        if isinstance(node.op, ast.Invert):
            if isinstance(v.cval, int) and not isinstance(v.cval, bool):
                ic = ~v.cval
                return SConst(ty=vty, span=sp, value=ic, cval=ic)
            return SUnary(ty=vty, span=sp, op=SUnaryOp.BITNOT, operand=v)

        if isinstance(node.op, ast.Not):
            if v.cval is not None:
                b = not bool(v.cval)
                return SConst(ty=S_BOOL, span=sp, value=b, cval=b)
            return SUnary(ty=S_BOOL, span=sp, op=SUnaryOp.NOT, operand=v)

        raise SemaError(f'{sp.fmt()}: unsupported unary op: {type(node.op).__name__}')

    def _build_binop(self, node: ast.BinOp, sp: SourceSpan, scope: FunctionScope) -> SExpr:
        lhs = self.build_expr(node.left, scope)
        rhs = self.build_expr(node.right, scope)
        op = binop_kind(node.op)
        lty = decay_st(lhs.ty)
        rty = decay_st(rhs.ty)

        if isinstance(lty, PtrSType) and op in (SBinOpKind.ADD, SBinOpKind.SUB) and is_int_st(rty):
            stride = 1 if isinstance(lty.elem, VoidSType) else self._types.size_of(lty.elem)
            return SBinOp(ty=lty, span=sp, op=op, lhs=lhs, rhs=rhs, ptr_stride=stride)

        if isinstance(lty, PtrSType) and isinstance(rty, PtrSType) and op is SBinOpKind.SUB:
            stride = 1 if isinstance(lty.elem, VoidSType) else self._types.size_of(lty.elem)
            return SBinOp(ty=S_I64, span=sp, op=op, lhs=lhs, rhs=rhs, ptr_diff_stride=stride)

        common_ty = self._types.common_arith_type(lty, rty)
        if lhs.cval is not None and rhs.cval is not None and is_int_st(common_ty):
            folded = fold_int_binop(op, int(lhs.cval), int(rhs.cval))
            if folded is not None:
                return SConst(ty=common_ty, span=sp, value=folded, cval=folded)

        return SBinOp(ty=common_ty, span=sp, op=op, lhs=lhs, rhs=rhs)

    def _build_compare(self, node: ast.Compare, sp: SourceSpan, scope: FunctionScope) -> SExpr:
        if len(node.ops) == 1 and isinstance(node.ops[0], (ast.Is, ast.IsNot, ast.Eq, ast.NotEq)):
            left_e = self.build_expr(node.left, scope)
            right_e = self.build_expr(node.comparators[0], scope)
            negated = isinstance(node.ops[0], (ast.IsNot, ast.NotEq))
            if isinstance(right_e.ty, NoneSType):
                return build_is_none_expr(left_e, negated=negated, sp=sp, sums=self._sums)
            if isinstance(left_e.ty, NoneSType):
                return build_is_none_expr(right_e, negated=negated, sp=sp, sums=self._sums)

        operands: list[SExpr] = [self.build_expr(node.left, scope)]
        ops: list[SCmpOp] = []
        common_tys: list[SType] = []

        all_const = operands[0].cval is not None
        const_ok = True

        for op_node, comp_node in zip(node.ops, node.comparators):
            right = self.build_expr(comp_node, scope)
            cop = cmp_op(op_node)
            left = operands[-1]
            lty = decay_st(left.ty)
            rty = decay_st(right.ty)
            ptr_like_types = (PtrSType, RefSType, NullableSType)
            if isinstance(lty, ptr_like_types) or isinstance(rty, ptr_like_types):
                cty: SType = lty if isinstance(lty, ptr_like_types) else rty
            else:
                cty = self._types.common_arith_type(lty, rty)

            ops.append(cop)
            common_tys.append(cty)
            operands.append(right)

            if all_const and right.cval is not None:
                if not fold_cmp(cop, check.not_none(left.cval), right.cval):
                    const_ok = False
            else:
                all_const = False

        if all_const:
            return SConst(ty=S_BOOL, span=sp, value=const_ok, cval=const_ok)

        return SCompare(
            ty=S_BOOL,
            span=sp,
            ops=tuple(ops),
            operands=tuple(operands),
            common_tys=tuple(common_tys),
        )

    def _build_ifexp(self, node: ast.IfExp, sp: SourceSpan, scope: FunctionScope) -> SExpr:
        cond = self.build_expr(node.test, scope)
        if cond.cval is not None:
            return self.build_expr(node.body if bool(cond.cval) else node.orelse, scope)

        t_upd, f_upd = extract_narrowing(node.test, scope, self._sums, self._type_ann)
        saved_narrow = dict(scope.narrowed)
        try:
            scope.narrowed = {**saved_narrow, **t_upd}
            tv = self.build_expr(node.body, scope)
            scope.narrowed = {**saved_narrow, **f_upd}
            fv = self.build_expr(node.orelse, scope)
        finally:
            scope.narrowed = saved_narrow
        res_ty = tv.ty

        if tv.ty != fv.ty:
            if (
                isinstance(tv.ty, NoneSType) or
                isinstance(fv.ty, NoneSType) or
                (isinstance(tv.ty, StructSType) and isinstance(fv.ty, StructSType))
            ):
                res_ty = self._sums.make_union((tv.ty, fv.ty))
                tv = coerce_to_expected(tv, res_ty, sp, self._sums)
                fv = coerce_to_expected(fv, res_ty, sp, self._sums)
            elif not isinstance(tv.ty, StructSType):
                if isinstance(tv.ty, (PtrSType, RefSType)):
                    res_ty = tv.ty
                elif isinstance(fv.ty, (PtrSType, RefSType)):
                    res_ty = fv.ty
                else:
                    res_ty = self._types.common_arith_type(tv.ty, fv.ty)

        return SIfExp(ty=res_ty, span=sp, cond=cond, if_true=tv, if_false=fv)
