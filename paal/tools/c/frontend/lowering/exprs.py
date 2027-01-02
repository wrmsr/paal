"""C11 + GNU C expression, lvalue, call, `_Generic`, and C11 atomic builtin lowering."""
import typing as ta

from .....asm.arches import Arch
from .....utils import check
from ...errors import LowerError
from ...errors import TypeCheckError
from ...ir import IR_I32
from ...ir import IR_I64
from ...ir import IR_PTR
from ...ir import IR_U8
from ...ir import IR_U16
from ...ir import IR_U32
from ...ir import IR_U64
from ...ir import IR_VOID
from ...ir import AtomicLoad
from ...ir import AtomicRmw
from ...ir import AtomicRmwKind
from ...ir import AtomicStore
from ...ir import BinOp
from ...ir import BinOpKind
from ...ir import Blit
from ...ir import Branch
from ...ir import Call
from ...ir import CallArg
from ...ir import Cast
from ...ir import CmpOp
from ...ir import CmpPred
from ...ir import FloatConst
from ...ir import IntConst
from ...ir import IrValue
from ...ir import Jump
from ...ir import Load
from ...ir import MemoryOrder
from ...ir import Phi
from ...ir import PtrAdd
from ...ir import ScalarType
from ...ir import Store
from ...ir import SymAddr
from ...ir import UnaryOp
from ...ir import UnaryOpKind
from ...ir import Unreachable
from ...ir import VaArg
from ...parsing import AlignofExpr
from ...parsing import AssignExpr
from ...parsing import BinaryExpr
from ...parsing import BuiltinOffsetofExpr
from ...parsing import BuiltinTypesCompatExpr
from ...parsing import BuiltinTypeSpec
from ...parsing import BuiltinVaArgExpr
from ...parsing import CallExpr
from ...parsing import CastExpr
from ...parsing import CharLitExpr
from ...parsing import CommaExpr
from ...parsing import CompoundLitExpr
from ...parsing import DeclGroup
from ...parsing import ExprNode
from ...parsing import ExprStmt
from ...parsing import FloatLitExpr
from ...parsing import GenericExpr
from ...parsing import IdentExpr
from ...parsing import IndexExpr
from ...parsing import IntLitExpr
from ...parsing import LabelAddrExpr
from ...parsing import MemberExpr
from ...parsing import SizeofExpr
from ...parsing import SourceSpan
from ...parsing import StmtExpr
from ...parsing import StringLitExpr
from ...parsing import TernaryExpr
from ...parsing import UnaryExpr
from ...parsing import declarator_name
from ...targets import TargetOs
from ...types import C_INT
from ...types import C_LONG
from ...types import C_USHORT
from ...types import C_VOID
from ...types import C_VOID_PTR
from ...types import ArrayType
from ...types import CType
from ...types import FloatKind
from ...types import FloatType
from ...types import FuncType
from ...types import PtrType
from ...types import RecordRefType
from ...types import VoidType
from ...types import decay_type
from ...types import is_arithmetic_type
from ...types import is_atomic_type
from ...types import is_const_type
from ...types import is_integer_type
from ...types import is_volatile_type
from ...types import make_atomic
from ...types import make_const
from ...types import make_volatile
from ...types import strip_atomic
from ...types import strip_quals
from ...types import types_compatible
from ..literals import parse_char_literal
from ..literals import parse_float_literal
from ..literals import parse_int_literal
from ..literals import parse_string_parts_typed
from ..literals import trunc_f32
from ..scopes import SymbolEntry
from ..scopes import SymKind
from .builtins import BuiltinLowerer
from .state import LoweringState
from .state import LValue
from .state import TypedVal


##


def _unsigned_ir_for_bytes(n: int) -> ScalarType:
    if n == 1:
        return IR_U8
    if n == 2:
        return IR_U16
    if n == 4:
        return IR_U32
    return IR_U64


_BINOP_MAP: ta.Mapping[str, BinOpKind] = frozendict({
    '+': BinOpKind.ADD,
    '-': BinOpKind.SUB,
    '*': BinOpKind.MUL,
    '/': BinOpKind.DIV,
    '%': BinOpKind.REM,
    '&': BinOpKind.AND,
    '|': BinOpKind.OR,
    '^': BinOpKind.XOR,
    '<<': BinOpKind.SHL,
    '>>': BinOpKind.SHR,
})

_CMP_MAP: ta.Mapping[str, CmpPred] = frozendict({
    '==': CmpPred.EQ,
    '!=': CmpPred.NE,
    '<': CmpPred.LT,
    '<=': CmpPred.LE,
    '>': CmpPred.GT,
    '>=': CmpPred.GE,
})

_ATOMIC_COMPOUND_RMW: ta.Mapping[str, AtomicRmwKind] = frozendict({
    '+': AtomicRmwKind.ADD,
    '-': AtomicRmwKind.SUB,
    '&': AtomicRmwKind.AND,
    '|': AtomicRmwKind.OR,
    '^': AtomicRmwKind.XOR,
})


class ExprLowerer:
    """Lowers C11 + GNU C expressions, lvalues, calls, `_Generic`, and builtins into C-IR."""

    def __init__(
            self,
            state: LoweringState,
            *,
            emit_local_init: ta.Callable[[IrValue, CType, ta.Any], None],
            infer_array_length: ta.Callable[[ArrayType, ta.Any], ArrayType],
            emit_static_compound_lit: ta.Callable[[CType, ta.Any], str],
            lower_stmt: ta.Callable[[ta.Any], None],
    ) -> None:
        super().__init__()

        self._s = state
        self._emit_local_init = emit_local_init
        self._infer_array_length = infer_array_length
        self._emit_static_compound_lit = emit_static_compound_lit
        self._lower_stmt = lower_stmt
        self._builtins = BuiltinLowerer(
            state,
            lower_expr=self.lower_expr,
            lower_lvalue=self.lower_lvalue,
            infer_expr_type=self.infer_expr_type,
        )

    def _resolve_compound_lit_type(self, node: CompoundLitExpr) -> CType:
        ty = self._s.type_resolver.resolve_type_name(node.type_name)
        if isinstance(ty, ArrayType) and ty.length is None:
            ty = self._infer_array_length(ty, node.init)
        return ty

    def _lower_compound_lit_lvalue(self, node: CompoundLitExpr) -> LValue:
        ty = self._resolve_compound_lit_type(node)
        if 'static' in node.type_name.specs.storage:
            ir_name = self._emit_static_compound_lit(ty, node.init)
            return LValue(SymAddr(ir_name, extern=False), ty)
        slot = self._s.cur_fb().alloca(self._s.layout.size_of(ty), self._s.layout.align_of(ty), prefix='clit_')
        self._emit_local_init(slot, ty, node.init)
        return LValue(slot, ty)

    ##
    # Pure expression type inference (for `sizeof(expr)`, `typeof(expr)`, `_Generic`).

    def _expr_bit_width(self, node: ExprNode) -> int | None:
        """Return the bit-field width of `node` when it directly denotes a bit-field lvalue, else `None`."""

        if isinstance(node, MemberExpr):
            base = self.infer_expr_type(node.base)
            if node.via_ptr:
                base = decay_type(base)
                if not isinstance(base, PtrType):
                    return None
                base = base.pointee
            if not isinstance(base, RecordRefType):
                return None
            fl = self._s.layout.record_layout(base.record_id).by_name.get(node.member)
            return fl.bit_width if fl is not None else None

        if isinstance(node, AssignExpr):
            return self._expr_bit_width(node.target)

        if isinstance(node, CommaExpr):
            return self._expr_bit_width(node.exprs[-1])

        if isinstance(node, GenericExpr):
            return self._expr_bit_width(self.select_generic(node))

        return None

    def _is_null_pointer_constant(self, node: ExprNode) -> bool:
        """C11 §6.3.2.3 ¶3: integer constant expression with value 0, or such an expression cast to `(void *)`."""

        if isinstance(node, CastExpr):
            cty = self._s.type_resolver.resolve_type_name(node.type_name)
            if (
                isinstance(cty, PtrType) and
                isinstance(cty.pointee, VoidType) and
                not is_const_type(cty.pointee) and
                not is_volatile_type(cty.pointee) and
                not is_atomic_type(cty.pointee)
            ):
                return (
                    is_integer_type(self.infer_expr_type(node.expr)) and
                    self._s.const_eval.try_eval_pure_int(node.expr) == 0
                )
            if is_integer_type(cty):
                return self._s.const_eval.try_eval_pure_int(node) == 0
            return False

        return (
            is_integer_type(self.infer_expr_type(node)) and
            self._s.const_eval.try_eval_pure_int(node) == 0
        )

    def _merge_ternary_types(
            self,
            t_node: ExprNode,
            f_node: ExprNode,
            lt: CType,
            rt: CType,
            *,
            l_bw: int | None = None,
            r_bw: int | None = None,
    ) -> CType:
        """Compute the result type of `cond ? t_node : f_node` per C11 §6.5.15."""

        lt = strip_quals(decay_type(lt))
        rt = strip_quals(decay_type(rt))
        if isinstance(lt, VoidType) or isinstance(rt, VoidType):
            return C_VOID

        if is_arithmetic_type(lt) and is_arithmetic_type(rt):
            return self._s.layout.usual_arith_type(lt, rt, lhs_bit_width=l_bw, rhs_bit_width=r_bw)

        if isinstance(lt, PtrType) and self._is_null_pointer_constant(f_node):
            return lt

        if isinstance(rt, PtrType) and self._is_null_pointer_constant(t_node):
            return rt

        if isinstance(lt, PtrType) and isinstance(rt, PtrType):
            # C11 §6.5.15 ¶6: pointer + `void *` yields `void *`; otherwise composite pointee type;
            # pointee qualifiers are the union of both pointees' qualifiers.
            l_raw = strip_quals(lt.pointee)
            r_raw = strip_quals(rt.pointee)
            if isinstance(l_raw, VoidType) or isinstance(r_raw, VoidType):
                pt: CType = C_VOID
            elif (
                isinstance(l_raw, ArrayType) and
                isinstance(r_raw, ArrayType) and
                l_raw.length is None and
                r_raw.length is not None
            ):
                pt = r_raw
            else:
                pt = l_raw
            if is_const_type(lt.pointee) or is_const_type(rt.pointee):
                pt = make_const(pt)
            if is_volatile_type(lt.pointee) or is_volatile_type(rt.pointee):
                pt = make_volatile(pt)
            if is_atomic_type(lt.pointee) or is_atomic_type(rt.pointee):
                pt = make_atomic(pt)
            return PtrType(pt)

        if isinstance(rt, PtrType) and is_integer_type(lt):
            return rt

        return lt

    def infer_expr_type(self, node: ExprNode) -> CType:
        if isinstance(node, IntLitExpr):
            _, ity = parse_int_literal(node.raw, self._s.target)
            return ity

        if isinstance(node, FloatLitExpr):
            _, fty = parse_float_literal(node.raw)
            return fty

        if isinstance(node, CharLitExpr):
            return C_INT

        if isinstance(node, StringLitExpr):
            raw, esz = parse_string_parts_typed(node.parts)
            elem_ty = C_INT if esz == 4 else (C_USHORT if esz == 2 else self._s.layout.char_type())
            return ArrayType(elem_ty, len(raw) // esz + 1)

        if isinstance(node, IdentExpr):
            if node.name in ('__func__', '__FUNCTION__', '__PRETTY_FUNCTION__'):
                return ArrayType(
                    make_const(self._s.layout.char_type()),
                    len(self._s.cur_fn_name.encode('utf-8')) + 1,
                )
            sym = self._s.scopes.lookup_symbol(node.name)
            if sym is None:
                raise TypeCheckError(f'undeclared identifier: {node.name!r}', location=node.span.to_location())
            return sym.ty

        if isinstance(node, IndexExpr):
            bt = decay_type(self.infer_expr_type(node.base))
            if isinstance(bt, PtrType):
                return bt.pointee
            it = decay_type(self.infer_expr_type(node.index))
            if isinstance(it, PtrType):
                return it.pointee
            raise TypeCheckError('subscripted value is not a pointer or array', location=node.span.to_location())

        if isinstance(node, MemberExpr):
            base = self.infer_expr_type(node.base)
            if node.via_ptr:
                base = decay_type(base)
                if not isinstance(base, PtrType):
                    raise TypeCheckError('-> requires pointer to struct/union', location=node.span.to_location())
                base = base.pointee
            if not isinstance(base, RecordRefType):
                raise TypeCheckError('member access on non-record type', location=node.span.to_location())
            fl = self._s.layout.record_layout(base.record_id).by_name.get(node.member)
            if fl is None:
                raise TypeCheckError(f'unknown member {node.member!r}', location=node.span.to_location())
            fty = fl.ty
            if is_const_type(base):
                fty = make_const(fty)
            if is_volatile_type(base):
                fty = make_volatile(fty)
            return fty

        if isinstance(node, UnaryExpr):
            if node.op == '*':
                pty = decay_type(self.infer_expr_type(node.operand))
                if not isinstance(pty, PtrType):
                    raise TypeCheckError('dereference of non-pointer', location=node.span.to_location())
                return pty.pointee
            if node.op == '&':
                return PtrType(self.infer_expr_type(node.operand))
            if node.op == '!':
                return C_INT
            op_ty = self.infer_expr_type(node.operand)
            if node.op in ('+', '-', '~') and is_integer_type(op_ty):
                return self._s.layout.promote_int(op_ty, bit_width=self._expr_bit_width(node.operand))
            return op_ty

        if isinstance(node, (SizeofExpr, AlignofExpr, BuiltinOffsetofExpr)):
            return self._s.layout.size_t()

        if isinstance(node, BuiltinTypesCompatExpr):
            return C_INT

        if isinstance(node, BuiltinVaArgExpr):
            return self._s.type_resolver.resolve_type_name(node.type_name)

        if isinstance(node, CastExpr):
            return self._s.type_resolver.resolve_type_name(node.type_name)

        if isinstance(node, CompoundLitExpr):
            return self._resolve_compound_lit_type(node)

        if isinstance(node, CallExpr):
            if isinstance(node.callee, IdentExpr):
                bty = self._builtins.infer_builtin_return_type(node.callee.name, node.args)
                if bty is not None:
                    return bty
            fty = decay_type(self.infer_expr_type(node.callee))
            if isinstance(fty, PtrType) and isinstance(fty.pointee, FuncType):
                return fty.pointee.ret
            return C_INT

        if isinstance(node, LabelAddrExpr):
            return C_VOID_PTR

        if isinstance(node, BinaryExpr):
            if node.op in ('==', '!=', '<', '<=', '>', '>=', '&&', '||'):
                return C_INT
            lt = strip_quals(decay_type(self.infer_expr_type(node.left)))
            rt = strip_quals(decay_type(self.infer_expr_type(node.right)))
            if isinstance(lt, PtrType) and isinstance(rt, PtrType):
                return self._s.layout.ptrdiff_t()
            if isinstance(lt, PtrType):
                return lt
            if isinstance(rt, PtrType):
                return rt
            if node.op in ('<<', '>>'):
                return self._s.layout.promote_int(lt, bit_width=self._expr_bit_width(node.left))
            return self._s.layout.usual_arith_type(
                lt,
                rt,
                lhs_bit_width=self._expr_bit_width(node.left),
                rhs_bit_width=self._expr_bit_width(node.right),
            )

        if isinstance(node, AssignExpr):
            return strip_quals(self.infer_expr_type(node.target))

        if isinstance(node, TernaryExpr):
            t_node = node.if_true if node.if_true is not None else node.cond
            lt = self.infer_expr_type(t_node)
            rt = self.infer_expr_type(node.if_false)
            return self._merge_ternary_types(
                t_node,
                node.if_false,
                lt,
                rt,
                l_bw=self._expr_bit_width(t_node),
                r_bw=self._expr_bit_width(node.if_false),
            )

        if isinstance(node, CommaExpr):
            return self.infer_expr_type(node.exprs[-1])

        if isinstance(node, GenericExpr):
            return self.infer_expr_type(self.select_generic(node))

        if isinstance(node, StmtExpr):
            if not node.body.items or not isinstance(node.body.items[-1], ExprStmt):
                return C_VOID
            self._s.scopes.push()
            try:
                for item in node.body.items[:-1]:
                    if not isinstance(item, DeclGroup):
                        continue
                    specs = item.specs
                    is_auto = (
                        len(specs.type_specs) == 1 and
                        isinstance(specs.type_specs[0], BuiltinTypeSpec) and
                        specs.type_specs[0].name == '__auto_type'
                    )
                    base_ty: CType | None = None if is_auto else self._s.type_resolver.resolve_specs(specs)
                    is_typedef = 'typedef' in specs.storage
                    for decl_item in item.declarators:
                        cname = declarator_name(decl_item.declarator)
                        if not cname:
                            continue
                        if is_auto:
                            if decl_item.init is None or not isinstance(decl_item.init, ExprNode):
                                continue
                            eff_base = strip_quals(decay_type(self.infer_expr_type(decl_item.init)))
                        else:
                            if base_ty is None:
                                continue
                            eff_base = base_ty
                        ty = self._s.type_resolver.apply_declarator(eff_base, decl_item.declarator)
                        if isinstance(ty, ArrayType) and ty.length is None and decl_item.init is not None:
                            ty = self._infer_array_length(ty, decl_item.init)
                        if is_typedef:
                            self._s.scopes.define_typedef(cname, ty)
                        else:
                            self._s.scopes.define_symbol(SymbolEntry(name=cname, ty=ty, kind=SymKind.LOCAL))
                return self.infer_expr_type(node.body.items[-1].expr)
            finally:
                self._s.scopes.pop()

        return C_INT

    ##
    # Main expression lowering.

    def _try_lower_long_double_lit_as(self, node: ExprNode, target_ty: CType) -> TypedVal | None:
        """
        Compile-time conversion of a `long double` literal (e.g. `Py_MATH_TAU = 6.283...L`) directly to `float` or
        `double` without requiring a 16-byte runtime `long double` ABI.
        """

        clean_dst = strip_quals(target_ty)
        if not isinstance(clean_dst, FloatType) or clean_dst.kind not in (FloatKind.FLOAT, FloatKind.DOUBLE):
            return None

        sign = 1.0
        cur: ExprNode = node
        while isinstance(cur, UnaryExpr) and cur.op in ('+', '-'):
            if cur.op == '-':
                sign = -sign
            cur = cur.operand

        if not isinstance(cur, FloatLitExpr):
            return None

        fval, fty = parse_float_literal(cur.raw)
        if not isinstance(fty, FloatType) or fty.kind is not FloatKind.LONG_DOUBLE:
            return None

        ir_ty = self._s.typeconv.to_ir_scalar(clean_dst)
        val = sign * fval
        if clean_dst.kind is FloatKind.FLOAT:
            val = trunc_f32(val)
        return TypedVal(FloatConst(val, ir_ty), clean_dst)

    def lower_expr(self, node: ExprNode) -> TypedVal:
        if isinstance(node, IntLitExpr):
            ival, ity = parse_int_literal(node.raw, self._s.target)
            return TypedVal(IntConst(ival, self._s.typeconv.to_ir_scalar(ity)), ity)

        if isinstance(node, FloatLitExpr):
            fval, fty = parse_float_literal(node.raw)
            ir_ty = self._s.typeconv.to_ir_scalar(fty)
            return TypedVal(FloatConst(fval, ir_ty), fty)

        if isinstance(node, CharLitExpr):
            return TypedVal(
                IntConst(parse_char_literal(node.raw, char_signed=self._s.target.char_signed), IR_I32),
                C_INT,
            )

        if isinstance(node, StringLitExpr):
            raw, esz = parse_string_parts_typed(node.parts)
            sym = self._s.intern_string(raw, elem_size=esz)
            elem_ty = C_INT if esz == 4 else (C_USHORT if esz == 2 else self._s.layout.char_type())
            return TypedVal(SymAddr(sym, extern=False), PtrType(elem_ty))

        if isinstance(node, IdentExpr):
            return self._lower_ident(node)

        if isinstance(node, UnaryExpr):
            return self._lower_unary(node)

        if isinstance(node, SizeofExpr):
            if isinstance(node.target, IdentExpr):
                vla_sym = self._s.scopes.lookup_symbol(node.target.name)
                if vla_sym is not None and vla_sym.vla_size_reg is not None:
                    return TypedVal(vla_sym.vla_size_reg, self._s.layout.size_t())
            val = self._s.const_eval.eval_int(node)
            st = self._s.layout.size_t()
            return TypedVal(IntConst(val, self._s.typeconv.to_ir_scalar(st)), st)

        if isinstance(node, (AlignofExpr, BuiltinOffsetofExpr)):
            val = self._s.const_eval.eval_int(node)
            st = self._s.layout.size_t()
            return TypedVal(IntConst(val, self._s.typeconv.to_ir_scalar(st)), st)

        if isinstance(node, BuiltinTypesCompatExpr):
            val = self._s.const_eval.eval_int(node)
            return TypedVal(IntConst(val, IR_I32), C_INT)

        if isinstance(node, BuiltinVaArgExpr):
            ap_val = self._lower_va_list_ptr(node.ap)
            arg_cty = self._s.type_resolver.resolve_type_name(node.type_name)
            if isinstance(arg_cty, RecordRefType):
                return self._lower_va_arg_record(ap_val, arg_cty)
            ir_ty = self._s.typeconv.to_ir_scalar(arg_cty)
            res = self._s.cur_fb().fresh_reg(ir_ty)
            self._s.cur_fb().emit(VaArg(res, ap_val, ir_ty))
            return TypedVal(res, arg_cty)

        if isinstance(node, BinaryExpr):
            return self._lower_binary(node)

        if isinstance(node, AssignExpr):
            return self._lower_assign(node)

        if isinstance(node, TernaryExpr):
            return self._lower_ternary(node)

        if isinstance(node, CastExpr):
            dst_ty = self._s.type_resolver.resolve_type_name(node.type_name)
            if isinstance(dst_ty, VoidType):
                self.lower_expr(node.expr)
                return TypedVal(IntConst(0, IR_I32), C_VOID)
            if (ld_conv := self._try_lower_long_double_lit_as(node.expr, dst_ty)) is not None:
                return ld_conv
            cast_val = self.lower_expr(node.expr)
            return self._s.convert(cast_val, dst_ty)

        if isinstance(node, (IndexExpr, MemberExpr)):
            return self.load_lvalue(self.lower_lvalue(node))

        if isinstance(node, CallExpr):
            return self._lower_call(node)

        if isinstance(node, CommaExpr):
            comma_res = TypedVal(IntConst(0, IR_I32), C_VOID)
            for e in node.exprs:
                comma_res = self.lower_expr(e)
            return comma_res

        if isinstance(node, CompoundLitExpr):
            return self.load_lvalue(self._lower_compound_lit_lvalue(node))

        if isinstance(node, StmtExpr):
            return self._lower_stmt_expr(node)

        if isinstance(node, GenericExpr):
            return self.lower_expr(self.select_generic(node))

        if isinstance(node, LabelAddrExpr):
            lid = self._s.get_label_addr_id(node.label)
            return TypedVal(IntConst(lid, IR_PTR), C_VOID_PTR)

        raise LowerError(f'unsupported expression node: {type(node).__name__}')

    def select_generic(self, node: GenericExpr) -> ExprNode:
        """Select the matching C11 6.5.1.1 `_Generic` association without evaluating the controlling expression."""

        ctrl_ty = strip_quals(decay_type(self.infer_expr_type(node.control)))
        default_expr: ExprNode | None = None
        seen_types: list[CType] = []
        matched: ExprNode | None = None

        for assoc in node.assocs:
            if assoc.type_name is None:
                if default_expr is not None:
                    raise TypeCheckError('duplicate default association in _Generic', location=assoc.span.to_location())
                default_expr = assoc.expr
            else:
                cand_ty = self._s.type_resolver.resolve_type_name(assoc.type_name)
                for prev in seen_types:
                    if types_compatible(prev, cand_ty):
                        raise TypeCheckError(
                            f'duplicate compatible type {cand_ty!r} in _Generic',
                            location=assoc.span.to_location(),
                        )
                seen_types.append(cand_ty)
                if matched is None and types_compatible(ctrl_ty, cand_ty):
                    matched = assoc.expr

        if matched is not None:
            return matched
        if default_expr is not None:
            return default_expr
        raise TypeCheckError(f'no matching _Generic association for {ctrl_ty!r}', location=node.span.to_location())

    def _lower_stmt_expr(self, node: StmtExpr) -> TypedVal:
        items = node.body.items
        if not items:
            return TypedVal(IntConst(0, IR_I32), C_VOID)
        fb = self._s.cur_fb()
        self._s.scopes.push()
        self._s.push_cleanup_scope(id(node.body))
        try:
            for item in items[:-1]:
                self._lower_stmt(item)
            last = items[-1]
            if isinstance(last, ExprStmt):
                res = self.lower_expr(last.expr)
                if (
                    isinstance(res.ty, RecordRefType) and
                    not fb.is_terminated and
                    self._s.has_active_cleanups(len(self._s.cleanup_scopes) - 1)
                ):
                    sz = self._s.layout.size_of(res.ty)
                    al = self._s.layout.align_of(res.ty)
                    tmp = fb.alloca(sz, al, prefix='se_tmp_')
                    fb.emit(Blit(dst=tmp, src=res.val, size=sz))
                    res = TypedVal(tmp, res.ty)
            else:
                self._lower_stmt(last)
                res = TypedVal(IntConst(0, IR_I32), C_VOID)
            if not fb.is_terminated:
                self._s.emit_current_scope_cleanups()
            return res
        finally:
            self._s.pop_cleanup_scope()
            self._s.scopes.pop()

    def _lower_ident(self, node: IdentExpr) -> TypedVal:
        if node.name in ('__func__', '__FUNCTION__', '__PRETTY_FUNCTION__'):
            raw = self._s.cur_fn_name.encode('utf-8')
            sym_name = self._s.intern_string(raw)
            return TypedVal(SymAddr(sym_name, extern=False), PtrType(make_const(self._s.layout.char_type())))
        sym = self._s.scopes.lookup_symbol(node.name)
        if sym is None:
            raise TypeCheckError(f'undeclared identifier: {node.name!r}', location=node.span.to_location())
        if sym.kind is SymKind.ENUM_CONST and sym.enum_value is not None:
            ir_ty = self._s.typeconv.to_ir_scalar(sym.ty)
            return TypedVal(IntConst(sym.enum_value, ir_ty), sym.ty)
        if sym.kind is SymKind.FUNC:
            is_ext = sym.is_extern and sym.ir_name not in self._s.defined_symbols
            return TypedVal(SymAddr(sym.ir_name, extern=is_ext), PtrType(sym.ty))
        return self.load_lvalue(self.lower_lvalue(node))

    ##
    # LValues & load/store.

    def lower_lvalue(self, node: ExprNode) -> LValue:
        if isinstance(node, IdentExpr):
            if node.name in ('__func__', '__FUNCTION__', '__PRETTY_FUNCTION__'):
                raw = self._s.cur_fn_name.encode('utf-8')
                sym_name = self._s.intern_string(raw)
                return LValue(SymAddr(sym_name, extern=False), ArrayType(self._s.layout.char_type(), len(raw) + 1))

            sym = self._s.scopes.lookup_symbol(node.name)

            if sym is None:
                raise TypeCheckError(f'undeclared identifier: {node.name!r}', location=node.span.to_location())

            if sym.kind is SymKind.LOCAL and sym.addr_reg is not None:
                return LValue(sym.addr_reg, sym.ty)

            if sym.kind in (SymKind.GLOBAL, SymKind.STATIC_LOCAL, SymKind.FUNC):
                is_ext = sym.is_extern and sym.ir_name not in self._s.defined_symbols
                return LValue(SymAddr(sym.ir_name, extern=is_ext, thread_local=sym.is_thread_local), sym.ty)

            raise LowerError(f'identifier {node.name!r} is not an lvalue', location=node.span.to_location())

        if isinstance(node, UnaryExpr) and node.op == '*':
            ptr_val = self.lower_expr(node.operand)
            ptr_ty = decay_type(ptr_val.ty)
            if not isinstance(ptr_ty, PtrType):
                raise TypeCheckError('cannot dereference non-pointer', location=node.span.to_location())
            return LValue(ptr_val.val, ptr_ty.pointee)

        if isinstance(node, IndexExpr):
            left = self.lower_expr(node.base)
            right = self.lower_expr(node.index)
            lt = decay_type(left.ty)
            rt = decay_type(right.ty)

            if isinstance(lt, PtrType):
                elem_addr = self._s.emit_ptr_index(left.val, lt, right)
                return LValue(elem_addr, lt.pointee)

            if isinstance(rt, PtrType):
                elem_addr = self._s.emit_ptr_index(right.val, rt, left)
                return LValue(elem_addr, rt.pointee)

            raise TypeCheckError('array subscript requires pointer and integer', location=node.span.to_location())

        if isinstance(node, MemberExpr):
            if node.via_ptr:
                base_tv = self.lower_expr(node.base)
                bty = decay_type(base_tv.ty)
                if not isinstance(bty, PtrType) or not isinstance(bty.pointee, RecordRefType):
                    raise TypeCheckError('-> requires pointer to struct or union', location=node.span.to_location())
                base_addr = base_tv.val
                rec_ty = bty.pointee

            else:
                is_lv_base = (
                    isinstance(node.base, (IdentExpr, IndexExpr, MemberExpr, CompoundLitExpr, GenericExpr)) or
                    (isinstance(node.base, UnaryExpr) and node.base.op == '*')
                )

                if is_lv_base:
                    base_lv = self.lower_lvalue(node.base)
                    if not isinstance(base_lv.ty, RecordRefType):
                        raise TypeCheckError('. requires struct or union lvalue', location=node.span.to_location())
                    base_addr = base_lv.addr
                    rec_ty = base_lv.ty

                else:
                    base_tv = self.lower_expr(node.base)
                    if not isinstance(base_tv.ty, RecordRefType):
                        raise TypeCheckError('. requires struct or union value', location=node.span.to_location())
                    base_addr = base_tv.val
                    rec_ty = base_tv.ty

            rl = self._s.layout.record_layout(rec_ty.record_id)
            fl = rl.by_name.get(node.member)
            if fl is None:
                raise TypeCheckError(
                    f'no member named {node.member!r} in record {rec_ty.tag or "<anon>"}',
                    location=node.span.to_location(),
                )

            return LValue(
                self._s.ptr_add_const(base_addr, fl.offset),
                fl.ty,
                bit_offset=fl.bit_offset,
                bit_width=fl.bit_width,
                bit_storage_bytes=fl.bit_storage_bytes,
            )

        if isinstance(node, GenericExpr):
            return self.lower_lvalue(self.select_generic(node))

        if isinstance(node, StringLitExpr):
            raw, esz = parse_string_parts_typed(node.parts)
            str_sym = self._s.intern_string(raw, elem_size=esz)
            elem_ty = C_INT if esz == 4 else (C_USHORT if esz == 2 else self._s.layout.char_type())
            arr_ty = ArrayType(elem_ty, len(raw) // esz + 1)
            return LValue(SymAddr(str_sym, extern=False), arr_ty)

        if isinstance(node, CompoundLitExpr):
            return self._lower_compound_lit_lvalue(node)

        raise LowerError(f'expression is not a valid lvalue: {type(node).__name__}')

    def load_lvalue(self, lv: LValue) -> TypedVal:
        if isinstance(lv.ty, ArrayType):
            return TypedVal(lv.addr, PtrType(lv.ty.elem))

        if isinstance(lv.ty, FuncType):
            return TypedVal(lv.addr, PtrType(lv.ty))

        if isinstance(lv.ty, RecordRefType):
            return TypedVal(lv.addr, lv.ty)

        fb = self._s.cur_fb()
        ir_ty = self._s.typeconv.to_ir_scalar(lv.ty)
        if lv.bit_width is not None and lv.bit_offset is not None:
            stor_bytes = lv.bit_storage_bytes if lv.bit_storage_bytes is not None else ir_ty.byte_size
            stor_ty = _unsigned_ir_for_bytes(stor_bytes)
            raw = fb.fresh_reg(stor_ty)
            fb.emit(Load(raw, lv.addr, stor_ty, volatile=is_volatile_type(lv.ty)))
            reg_bits = 64 if (ir_ty.bit_width == 64 or stor_bytes == 8) else 32
            if ir_ty.is_signed:
                wide_ty = IR_I64 if reg_bits == 64 else IR_I32
                wide_val: IrValue = raw
                if stor_ty != wide_ty:
                    wide_val = fb.fresh_reg(wide_ty)
                    fb.emit(Cast(wide_val, raw, wide_ty))
                shl_amt = reg_bits - lv.bit_offset - lv.bit_width
                shr_amt = reg_bits - lv.bit_width
                t1 = fb.fresh_reg(wide_ty)
                fb.emit(BinOp(t1, BinOpKind.SHL, wide_val, IntConst(shl_amt, wide_ty)))
                t2 = fb.fresh_reg(wide_ty)
                fb.emit(BinOp(t2, BinOpKind.SHR, t1, IntConst(shr_amt, wide_ty)))
                out_val: IrValue = t2
                if ir_ty != wide_ty:
                    out_val = fb.fresh_reg(ir_ty)
                    fb.emit(Cast(out_val, t2, ir_ty))
                return TypedVal(out_val, strip_atomic(lv.ty), bit_width=lv.bit_width)
            uwide_ty = IR_U64 if reg_bits == 64 else IR_U32
            uval: IrValue = raw
            if stor_ty != uwide_ty:
                uval = fb.fresh_reg(uwide_ty)
                fb.emit(Cast(uval, raw, uwide_ty))
            shifted: IrValue = uval
            if lv.bit_offset > 0:
                shifted = fb.fresh_reg(uwide_ty)
                fb.emit(BinOp(shifted, BinOpKind.SHR, uval, IntConst(lv.bit_offset, uwide_ty)))
            mask = (1 << lv.bit_width) - 1
            masked = fb.fresh_reg(uwide_ty)
            fb.emit(BinOp(masked, BinOpKind.AND, shifted, IntConst(mask, uwide_ty)))
            out_uval: IrValue = masked
            if ir_ty != uwide_ty:
                out_uval = fb.fresh_reg(ir_ty)
                fb.emit(Cast(out_uval, masked, ir_ty))
            return TypedVal(out_uval, strip_atomic(lv.ty), bit_width=lv.bit_width)

        res = fb.fresh_reg(ir_ty)
        is_vol = is_volatile_type(lv.ty)
        if is_atomic_type(lv.ty):
            fb.emit(AtomicLoad(res, lv.addr, ir_ty, MemoryOrder.SEQ_CST, volatile=is_vol))
            return TypedVal(res, strip_atomic(lv.ty))

        fb.emit(Load(res, lv.addr, ir_ty, volatile=is_vol))
        return TypedVal(res, strip_atomic(lv.ty))

    def store_lvalue(self, lv: LValue, rhs: TypedVal) -> TypedVal:
        fb = self._s.cur_fb()
        if isinstance(lv.ty, RecordRefType):
            fb.emit(Blit(dst=lv.addr, src=rhs.val, size=self._s.layout.size_of(lv.ty)))
            return TypedVal(lv.addr, lv.ty)

        conv = self._s.convert(rhs, lv.ty)
        ir_ty = self._s.typeconv.to_ir_scalar(lv.ty)

        if is_atomic_type(lv.ty):
            fb.emit(AtomicStore(lv.addr, conv.val, ir_ty, MemoryOrder.SEQ_CST, volatile=is_volatile_type(lv.ty)))
            return conv

        if lv.bit_width is not None and lv.bit_offset is not None:
            stor_bytes = lv.bit_storage_bytes if lv.bit_storage_bytes is not None else ir_ty.byte_size
            stor_ty = _unsigned_ir_for_bytes(stor_bytes)
            uwide_ty = IR_U64 if stor_bytes == 8 else IR_U32
            old_raw = fb.fresh_reg(stor_ty)
            fb.emit(Load(old_raw, lv.addr, stor_ty, volatile=is_volatile_type(lv.ty)))
            old_w: IrValue = old_raw
            if stor_ty != uwide_ty:
                old_w = fb.fresh_reg(uwide_ty)
                fb.emit(Cast(old_w, old_raw, uwide_ty))
            new_w: IrValue = conv.val
            if conv.val.ir_type() != uwide_ty:
                new_w = fb.fresh_reg(uwide_ty)
                fb.emit(Cast(new_w, conv.val, uwide_ty))
            field_mask = (1 << lv.bit_width) - 1
            clear_mask = ~(field_mask << lv.bit_offset)
            masked_old = fb.fresh_reg(uwide_ty)
            fb.emit(BinOp(masked_old, BinOpKind.AND, old_w, IntConst(clear_mask, uwide_ty)))
            masked_new = fb.fresh_reg(uwide_ty)
            fb.emit(BinOp(masked_new, BinOpKind.AND, new_w, IntConst(field_mask, uwide_ty)))
            shifted_new = fb.fresh_reg(uwide_ty)
            fb.emit(BinOp(shifted_new, BinOpKind.SHL, masked_new, IntConst(lv.bit_offset, uwide_ty)))
            combined = fb.fresh_reg(uwide_ty)
            fb.emit(BinOp(combined, BinOpKind.OR, masked_old, shifted_new))
            store_val: IrValue = combined
            if stor_ty != uwide_ty:
                store_val = fb.fresh_reg(stor_ty)
                fb.emit(Cast(store_val, combined, stor_ty))
            fb.emit(Store(lv.addr, store_val, stor_ty, volatile=is_volatile_type(lv.ty)))
            if lv.bit_width >= ir_ty.bit_width:
                return TypedVal(conv.val, conv.ty, bit_width=lv.bit_width)
            reg_bits = 64 if (ir_ty.bit_width == 64 or stor_bytes == 8) else 32
            if ir_ty.is_signed:
                swide_ty = IR_I64 if reg_bits == 64 else IR_I32
                sw_val: IrValue = conv.val
                if conv.val.ir_type() != swide_ty:
                    sw_val = fb.fresh_reg(swide_ty)
                    fb.emit(Cast(sw_val, conv.val, swide_ty))
                sh = reg_bits - lv.bit_width
                t1 = fb.fresh_reg(swide_ty)
                fb.emit(BinOp(t1, BinOpKind.SHL, sw_val, IntConst(sh, swide_ty)))
                t2 = fb.fresh_reg(swide_ty)
                fb.emit(BinOp(t2, BinOpKind.SHR, t1, IntConst(sh, swide_ty)))
                out_sval: IrValue = t2
                if ir_ty != swide_ty:
                    out_sval = fb.fresh_reg(ir_ty)
                    fb.emit(Cast(out_sval, t2, ir_ty))
                return TypedVal(out_sval, conv.ty, bit_width=lv.bit_width)
            out_uval: IrValue = masked_new
            if uwide_ty != ir_ty:
                out_uval = fb.fresh_reg(ir_ty)
                fb.emit(Cast(out_uval, masked_new, ir_ty))
            return TypedVal(out_uval, conv.ty, bit_width=lv.bit_width)

        fb.emit(Store(lv.addr, conv.val, ir_ty, volatile=is_volatile_type(lv.ty)))
        return conv

    ##
    # Unary, binary, ternary, and assignment lowering.

    def _lower_unary(self, node: UnaryExpr) -> TypedVal:
        op = node.op

        if op == '&':
            lv = self.lower_lvalue(node.operand)
            return TypedVal(lv.addr, PtrType(lv.ty))

        if op == '*':
            return self.load_lvalue(self.lower_lvalue(node))

        if op in ('++', '--', 'post++', 'post--'):
            lv = self.lower_lvalue(node.operand)
            delta = 1 if op in ('++', 'post++') else -1

            if is_atomic_type(lv.ty) and not isinstance(lv.ty, FloatType):
                fb = self._s.cur_fb()
                clean_ty = strip_atomic(lv.ty)
                ir_ty = self._s.typeconv.to_ir_scalar(clean_ty)
                step = self._s.layout.size_of(clean_ty.pointee) if isinstance(clean_ty, PtrType) else 1
                rmw_op = AtomicRmwKind.ADD if delta > 0 else AtomicRmwKind.SUB
                old_r = fb.fresh_reg(ir_ty)
                fb.emit(AtomicRmw(old_r, rmw_op, lv.addr, IntConst(step, ir_ty), ir_ty, MemoryOrder.SEQ_CST))
                if op in ('post++', 'post--'):
                    return TypedVal(old_r, clean_ty)
                if isinstance(clean_ty, PtrType):
                    return TypedVal(self._s.ptr_add_const(old_r, delta * step), clean_ty)
                new_r = fb.fresh_reg(ir_ty)
                fb.emit(BinOp(new_r, BinOpKind.ADD if delta > 0 else BinOpKind.SUB, old_r, IntConst(step, ir_ty)))
                return TypedVal(new_r, clean_ty)

            old = self.load_lvalue(lv)
            new_val = self._emit_inc_dec(old, delta)
            stored = self.store_lvalue(lv, new_val)
            return stored if op in ('++', '--') else old

        if op == '!':
            if isinstance(node.operand, CallExpr):
                mc = self._builtins.try_lower_memcmp_zero(node.operand, want_equal=True)
                if mc is not None:
                    return mc
            val = self.lower_expr(node.operand)
            ir_ty = self._s.typeconv.to_ir_scalar(decay_type(val.ty))
            zero: IrValue = FloatConst(0.0, ir_ty) if ir_ty.is_float else IntConst(0, ir_ty)
            res = self._s.cur_fb().fresh_reg(IR_I32)
            self._s.cur_fb().emit(CmpOp(res, CmpPred.EQ, val.val, zero))
            return TypedVal(res, C_INT)

        val = self.lower_expr(node.operand)

        if op == '+':
            if is_integer_type(val.ty):
                return self._s.convert(val, self._s.layout.promote_int(val.ty, bit_width=val.bit_width))
            return val

        if op == '-':
            if is_integer_type(val.ty):
                val = self._s.convert(val, self._s.layout.promote_int(val.ty, bit_width=val.bit_width))
            ir_ty = self._s.typeconv.to_ir_scalar(val.ty)
            res = self._s.cur_fb().fresh_reg(ir_ty)
            self._s.cur_fb().emit(UnaryOp(res, UnaryOpKind.NEG, val.val))
            return TypedVal(res, val.ty)

        if op == '~':
            val = self._s.convert(val, self._s.layout.promote_int(val.ty, bit_width=val.bit_width))
            ir_ty = self._s.typeconv.to_ir_scalar(val.ty)
            res = self._s.cur_fb().fresh_reg(ir_ty)
            self._s.cur_fb().emit(UnaryOp(res, UnaryOpKind.BITNOT, val.val))
            return TypedVal(res, val.ty)

        raise LowerError(f'unsupported unary operator: {op!r}', location=node.span.to_location())

    def _emit_inc_dec(self, val: TypedVal, delta: int) -> TypedVal:
        fb = self._s.cur_fb()

        if isinstance(val.ty, PtrType):
            stride = self._s.layout.size_of(val.ty.pointee)
            return TypedVal(self._s.ptr_add_const(val.val, delta * stride), val.ty)

        if isinstance(val.ty, FloatType):
            ir_ty = self._s.typeconv.to_ir_scalar(val.ty)
            res = fb.fresh_reg(ir_ty)
            fb.emit(BinOp(res, BinOpKind.ADD, val.val, FloatConst(float(delta), ir_ty)))
            return TypedVal(res, val.ty)

        promoted = self._s.layout.promote_int(val.ty, bit_width=val.bit_width)
        pv = self._s.convert(val, promoted)
        ir_ty = self._s.typeconv.to_ir_scalar(promoted)
        res = fb.fresh_reg(ir_ty)
        fb.emit(BinOp(res, BinOpKind.ADD, pv.val, IntConst(delta, ir_ty)))
        return self._s.convert(TypedVal(res, promoted), val.ty)

    def _lower_binary(self, node: BinaryExpr) -> TypedVal:
        if node.op == '&&':
            return self._lower_logical_and(node.left, node.right)

        if node.op == '||':
            return self._lower_logical_or(node.left, node.right)

        if node.op in ('==', '!='):
            want_eq = node.op == '=='
            if isinstance(node.left, CallExpr) and self._s.const_eval.try_eval_pure_int(node.right) == 0:
                mc = self._builtins.try_lower_memcmp_zero(node.left, want_equal=want_eq)
                if mc is not None:
                    return mc
            if isinstance(node.right, CallExpr) and self._s.const_eval.try_eval_pure_int(node.left) == 0:
                mc = self._builtins.try_lower_memcmp_zero(node.right, want_equal=want_eq)
                if mc is not None:
                    return mc

        left = self.lower_expr(node.left)
        right = self.lower_expr(node.right)
        return self._emit_binary_values(node.op, left, right, span=node.span)

    def _emit_binary_values(self, op: str, left: TypedVal, right: TypedVal, *, span: SourceSpan) -> TypedVal:
        fb = self._s.cur_fb()
        lt = decay_type(left.ty)
        rt = decay_type(right.ty)

        if op == '+' and isinstance(lt, PtrType):
            return TypedVal(self._s.emit_ptr_index(left.val, lt, right), lt)

        if op == '+' and isinstance(rt, PtrType):
            return TypedVal(self._s.emit_ptr_index(right.val, rt, left), rt)

        if op == '-' and isinstance(lt, PtrType) and not isinstance(rt, PtrType):
            idx64 = self._s.convert(right, C_LONG).val
            neg_idx = fb.fresh_reg(IR_I64)
            fb.emit(UnaryOp(neg_idx, UnaryOpKind.NEG, idx64))
            return TypedVal(self._s.emit_ptr_index(left.val, lt, TypedVal(neg_idx, C_LONG)), lt)

        if op == '-' and isinstance(lt, PtrType) and isinstance(rt, PtrType):
            li = fb.fresh_reg(IR_I64)
            ri = fb.fresh_reg(IR_I64)
            fb.emit(Cast(li, left.val, IR_I64))
            fb.emit(Cast(ri, right.val, IR_I64))
            diff = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(diff, BinOpKind.SUB, li, ri))
            stride = self._s.layout.size_of(lt.pointee)
            if stride > 1:
                # Exact division by `stride = 2^k * m` (`m` odd): arithmetic shift by `k`, then `* (m^-1 mod 2^64)`.
                k = (stride & -stride).bit_length() - 1
                m = stride >> k
                if k > 0:
                    shifted = fb.fresh_reg(IR_I64)
                    fb.emit(BinOp(shifted, BinOpKind.SHR, diff, IntConst(k, IR_I64)))
                    diff = shifted
                if m > 1:
                    inv = pow(m, -1, 1 << 64)
                    if inv >= (1 << 63):
                        inv -= 1 << 64
                    quot = fb.fresh_reg(IR_I64)
                    fb.emit(BinOp(quot, BinOpKind.MUL, diff, IntConst(inv, IR_I64)))
                    diff = quot
            return TypedVal(diff, self._s.layout.ptrdiff_t())

        if op in _CMP_MAP:
            pred = _CMP_MAP[op]
            if isinstance(lt, PtrType) or isinstance(rt, PtrType):
                lv_val = self._s.convert(left, C_VOID_PTR).val
                rv_val = self._s.convert(right, C_VOID_PTR).val
            else:
                common = self._s.layout.usual_arith_type(
                    lt,
                    rt,
                    lhs_bit_width=left.bit_width,
                    rhs_bit_width=right.bit_width,
                )
                lv_val = self._s.convert(left, common).val
                rv_val = self._s.convert(right, common).val
            res = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(res, pred, lv_val, rv_val))
            return TypedVal(res, C_INT)

        if op in ('<<', '>>'):
            l_prom = self._s.layout.promote_int(lt, bit_width=left.bit_width)
            lconv = self._s.convert(left, l_prom)
            rconv = self._s.convert(right, l_prom)
            ir_ty = self._s.typeconv.to_ir_scalar(l_prom)
            res = fb.fresh_reg(ir_ty)
            fb.emit(BinOp(res, _BINOP_MAP[op], lconv.val, rconv.val))
            return TypedVal(res, l_prom)

        if op in _BINOP_MAP:
            common = self._s.layout.usual_arith_type(
                lt,
                rt,
                lhs_bit_width=left.bit_width,
                rhs_bit_width=right.bit_width,
            )
            lconv = self._s.convert(left, common)
            rconv = self._s.convert(right, common)
            ir_ty = self._s.typeconv.to_ir_scalar(common)
            res = fb.fresh_reg(ir_ty)
            fb.emit(BinOp(res, _BINOP_MAP[op], lconv.val, rconv.val))
            return TypedVal(res, common)

        raise LowerError(f'unsupported binary operator: {op!r}', location=span.to_location())

    def _lower_logical_and(self, left_node: ExprNode, right_node: ExprNode) -> TypedVal:
        fb = self._s.cur_fb()
        lcond = self._s.to_cond_i32(self.lower_expr(left_node))
        lhs_blk = fb.current_label
        rhs_lbl = fb.fresh_label('and_rhs_')
        end_lbl = fb.fresh_label('and_end_')
        fb.terminate(Branch(lcond, rhs_lbl, end_lbl))

        fb.switch_to(rhs_lbl)
        rcond = self._s.to_cond_i32(self.lower_expr(right_node))
        rhs_end = fb.current_label
        fb.terminate(Jump(end_lbl))

        fb.switch_to(end_lbl)
        res = fb.fresh_reg(IR_I32)
        fb.emit(Phi(res, ((lhs_blk, IntConst(0, IR_I32)), (rhs_end, rcond))))
        return TypedVal(res, C_INT)

    def _lower_logical_or(self, left_node: ExprNode, right_node: ExprNode) -> TypedVal:
        fb = self._s.cur_fb()
        lcond = self._s.to_cond_i32(self.lower_expr(left_node))
        lhs_blk = fb.current_label
        rhs_lbl = fb.fresh_label('or_rhs_')
        end_lbl = fb.fresh_label('or_end_')
        fb.terminate(Branch(lcond, end_lbl, rhs_lbl))

        fb.switch_to(rhs_lbl)
        rcond = self._s.to_cond_i32(self.lower_expr(right_node))
        rhs_end = fb.current_label
        fb.terminate(Jump(end_lbl))

        fb.switch_to(end_lbl)
        res = fb.fresh_reg(IR_I32)
        fb.emit(Phi(res, ((lhs_blk, IntConst(1, IR_I32)), (rhs_end, rcond))))
        return TypedVal(res, C_INT)

    def _lower_ternary(self, node: TernaryExpr) -> TypedVal:
        # Fold pure compile-time constant conditions (e.g. glibc `<math.h>` `sizeof(x) == sizeof(float) ? ... : ...`)
        # without lowering the dead branch, while still preserving C11's combined result type.
        if node.if_true is not None:
            const_cond = self._s.const_eval.try_eval_pure_int(node.cond)
            if const_cond is not None:
                res_ty = self.infer_expr_type(node)
                chosen = self.lower_expr(node.if_true if const_cond != 0 else node.if_false)
                if isinstance(res_ty, VoidType):
                    return TypedVal(IntConst(0, IR_I32), C_VOID)
                return self._s.convert(chosen, res_ty)

        fb = self._s.cur_fb()
        cond_raw = self.lower_expr(node.cond)
        cond_i32 = self._s.to_cond_i32(cond_raw)
        then_lbl = fb.fresh_label('tern_t_')
        else_lbl = fb.fresh_label('tern_f_')
        end_lbl = fb.fresh_label('tern_end_')
        fb.terminate(Branch(cond_i32, then_lbl, else_lbl))

        fb.switch_to(then_lbl)
        tval = cond_raw if node.if_true is None else self.lower_expr(node.if_true)
        t_end = fb.current_label
        t_term = fb.is_terminated

        fb.switch_to(else_lbl)
        fval = self.lower_expr(node.if_false)
        f_end = fb.current_label
        f_term = fb.is_terminated

        tt = decay_type(tval.ty)
        ft = decay_type(fval.ty)
        if isinstance(tt, VoidType) or isinstance(ft, VoidType):
            if not t_term:
                fb.switch_to(t_end)
                fb.terminate(Jump(end_lbl))
            if not f_term:
                fb.switch_to(f_end)
                fb.terminate(Jump(end_lbl))
            fb.switch_to(end_lbl)
            if t_term and f_term:
                fb.terminate(Unreachable())
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        t_node = node.if_true if node.if_true is not None else node.cond
        res_ty = self._merge_ternary_types(
            t_node,
            node.if_false,
            tt,
            ft,
            l_bw=tval.bit_width,
            r_bw=fval.bit_width,
        )

        incoming: list[tuple[str, IrValue]] = []
        if not t_term:
            fb.switch_to(t_end)
            tc = self._s.convert(tval, res_ty)
            t_final = fb.current_label
            fb.terminate(Jump(end_lbl))
            incoming.append((t_final, tc.val))

        if not f_term:
            fb.switch_to(f_end)
            fc = self._s.convert(fval, res_ty)
            f_final = fb.current_label
            fb.terminate(Jump(end_lbl))
            incoming.append((f_final, fc.val))

        fb.switch_to(end_lbl)
        if not incoming:
            fb.terminate(Unreachable())
            return TypedVal(IntConst(0, IR_I32), res_ty)
        if len(incoming) == 1:
            return TypedVal(incoming[0][1], res_ty)
        ir_ty = IR_PTR if isinstance(res_ty, RecordRefType) else self._s.typeconv.to_ir_type(res_ty)
        res = fb.fresh_reg(ir_ty)
        fb.emit(Phi(res, tuple(incoming)))
        return TypedVal(res, res_ty)

    def _lower_assign(self, node: AssignExpr) -> TypedVal:
        lv = self.lower_lvalue(node.target)
        if node.op == '=':
            rhs = self.lower_expr(node.value)
            return self.store_lvalue(lv, rhs)
        base_op = node.op[:-1]
        if is_atomic_type(lv.ty) and base_op in _ATOMIC_COMPOUND_RMW and not isinstance(lv.ty, FloatType):
            fb = self._s.cur_fb()
            clean_ty = strip_atomic(lv.ty)
            ir_ty = self._s.typeconv.to_ir_scalar(clean_ty)
            rhs = self.lower_expr(node.value)
            if isinstance(clean_ty, PtrType):
                idx64 = self._s.convert(rhs, C_LONG).val
                stride = self._s.layout.size_of(clean_ty.pointee)
                if stride != 1:
                    scaled = fb.fresh_reg(IR_I64)
                    fb.emit(BinOp(scaled, BinOpKind.MUL, idx64, IntConst(stride, IR_I64)))
                    rhs_val: IrValue = scaled
                else:
                    rhs_val = idx64
            else:
                rhs_val = self._s.convert(rhs, clean_ty).val
            old_r = fb.fresh_reg(ir_ty)
            fb.emit(AtomicRmw(old_r, _ATOMIC_COMPOUND_RMW[base_op], lv.addr, rhs_val, ir_ty, MemoryOrder.SEQ_CST))
            res_r = fb.fresh_reg(ir_ty)
            fb.emit(BinOp(res_r, _BINOP_MAP[base_op], old_r, rhs_val))
            return TypedVal(res_r, clean_ty)
        old = self.load_lvalue(lv)
        rhs = self.lower_expr(node.value)
        computed = self._emit_binary_values(base_op, old, rhs, span=node.span)
        return self.store_lvalue(lv, computed)

    ##
    # Calls & compiler builtins (delegated to `BuiltinLowerer`).

    def _lower_call(self, node: CallExpr) -> TypedVal:
        fb = self._s.cur_fb()
        if isinstance(node.callee, IdentExpr):
            builtin_res = self._builtins.try_lower_call(node.callee.name, node.args, node.span)
            if builtin_res is not None:
                return builtin_res

        callee_val: IrValue
        ftype: FuncType | None = None
        callee_noreturn = False
        if isinstance(node.callee, IdentExpr):
            sym = self._s.scopes.lookup_symbol(node.callee.name)
            callee_noreturn = self._s.is_noreturn_symbol(node.callee.name, sym)
            if sym is not None and sym.kind is SymKind.FUNC and isinstance(sym.ty, FuncType):
                callee_val = SymAddr(sym.ir_name, extern=False)
                ftype = sym.ty
            elif sym is not None:
                loaded = self._lower_ident(node.callee)
                callee_val = loaded.val
                if isinstance(loaded.ty, PtrType) and isinstance(loaded.ty.pointee, FuncType):
                    ftype = loaded.ty.pointee
            else:
                callee_val = SymAddr(node.callee.name, extern=False)
                self._s.declared_externs.add(node.callee.name)
                ftype = FuncType(ret=C_INT, params=(), vararg=True, unprototyped=True)
        else:
            loaded = self.lower_expr(node.callee)
            callee_val = loaded.val
            dty = decay_type(loaded.ty)
            if isinstance(dty, PtrType) and isinstance(dty.pointee, FuncType):
                ftype = dty.pointee

        if ftype is None:
            raise TypeCheckError(
                'called object is not a function or function pointer',
                location=node.span.to_location(),
            )

        call_args: list[CallArg] = []
        fixed_n = len(ftype.params)
        vararg_start = fixed_n if (ftype.vararg or ftype.unprototyped) else None

        for idx, arg_node in enumerate(node.args):
            if idx < fixed_n:
                param_ty = ftype.params[idx].ty
                if (ld_conv := self._try_lower_long_double_lit_as(arg_node, param_ty)) is not None:
                    call_args.append(CallArg(ld_conv.val, self._s.typeconv.to_ir_type(param_ty)))
                    continue
                av = self.lower_expr(arg_node)
                if isinstance(param_ty, RecordRefType):
                    call_args.append(CallArg(av.val, self._s.typeconv.to_ir_type(param_ty)))
                else:
                    cv = self._s.convert(av, param_ty)
                    call_args.append(CallArg(cv.val, self._s.typeconv.to_ir_type(param_ty)))
            else:
                av = self.lower_expr(arg_node)
                promo_ty = self._s.layout.default_vararg_promote(decay_type(av.ty), bit_width=av.bit_width)
                if isinstance(promo_ty, RecordRefType):
                    call_args.append(CallArg(av.val, self._s.typeconv.to_ir_type(promo_ty)))
                else:
                    cv = self._s.convert(av, promo_ty)
                    call_args.append(CallArg(cv.val, self._s.typeconv.to_ir_type(promo_ty)))

        ret_ir = self._s.typeconv.to_ir_type(ftype.ret)
        if isinstance(ftype.ret, VoidType):
            fb.emit(Call(None, callee_val, tuple(call_args), IR_VOID, vararg_start=vararg_start))
            if callee_noreturn:
                fb.terminate(Unreachable())
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        res = fb.fresh_reg(ret_ir)
        fb.emit(Call(res, callee_val, tuple(call_args), ret_ir, vararg_start=vararg_start))
        if callee_noreturn:
            fb.terminate(Unreachable())
            return TypedVal(res, ftype.ret)
        if isinstance(ftype.ret, RecordRefType):
            slot = fb.alloca(self._s.layout.size_of(ftype.ret), self._s.layout.align_of(ftype.ret), prefix='ret_agg_')
            fb.emit(Blit(dst=slot, src=res, size=self._s.layout.size_of(ftype.ret)))
            return TypedVal(slot, ftype.ret)
        return TypedVal(res, ftype.ret)

    def _emit_va_stack_read(
            self,
            stk_slot: IrValue,
            dst: IrValue,
            size: int,
            align: int,
    ) -> None:
        """
        Read a `size`-byte aggregate from a `va_list` stack pointer slot and advance the slot by `align_up(size, 8)`.
        """

        fb = self._s.cur_fb()
        stk = fb.fresh_reg(IR_PTR)
        fb.emit(Load(stk, stk_slot, IR_PTR))
        if align > 8:
            stk_i = fb.fresh_reg(IR_I64)
            fb.emit(Cast(stk_i, stk, IR_I64))
            add_i = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(add_i, BinOpKind.ADD, stk_i, IntConst(align - 1, IR_I64)))
            aln_i = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(aln_i, BinOpKind.AND, add_i, IntConst(-align, IR_I64)))
            stk = fb.fresh_reg(IR_PTR)
            fb.emit(Cast(stk, aln_i, IR_PTR))
        fb.emit(Blit(dst=dst, src=stk, size=size))
        step = (size + 7) & ~7
        next_stk = self._s.ptr_add_const(stk, step)
        fb.emit(Store(stk_slot, next_stk, IR_PTR))

    def _lower_va_arg_record(self, ap_val: IrValue, arg_cty: RecordRefType) -> TypedVal:
        """Lower `va_arg(ap, struct/union T)` per SysV AMD64 / AAPCS64 / Apple ARM64 ABI."""

        # Validate that all aggregate fields are supported by the target ABI (e.g. fail closed on 16B long double).
        self._s.typeconv.ensure_typedef(arg_cty.record_id)
        rl = self._s.layout.record_layout(arg_cty.record_id)
        size = rl.size
        align = rl.align
        fb = self._s.cur_fb()
        dst = fb.alloca(max(1, size), max(8, align), prefix='va_agg_')
        if size == 0:
            return TypedVal(dst, arg_cty)

        if self._s.target.arch is Arch.AMD64:
            classes = self._s.typeconv.classify_sysv_amd64_record(arg_cty.record_id)
            stk_slot = self._s.ptr_add_const(ap_val, 8)
            if not classes:
                self._emit_va_stack_read(stk_slot, dst, size, align)
                return TypedVal(dst, arg_cty)

            need_gp = sum(1 for c in classes if c == 'INTEGER')
            need_fp = sum(1 for c in classes if c == 'SSE')
            gp_slot = ap_val
            fp_slot = self._s.ptr_add_const(ap_val, 4)

            gp_off: IrValue | None = None
            fp_off: IrValue | None = None
            fits: IrValue | None = None

            if need_gp > 0:
                gp_off = fb.fresh_reg(IR_U32)
                fb.emit(Load(gp_off, gp_slot, IR_U32))
                gp_ok = fb.fresh_reg(IR_I32)
                fb.emit(CmpOp(gp_ok, CmpPred.LE, gp_off, IntConst(48 - need_gp * 8, IR_U32)))
                fits = gp_ok

            if need_fp > 0:
                fp_off = fb.fresh_reg(IR_U32)
                fb.emit(Load(fp_off, fp_slot, IR_U32))
                fp_ok = fb.fresh_reg(IR_I32)
                fb.emit(CmpOp(fp_ok, CmpPred.LE, fp_off, IntConst(176 - need_fp * 16, IR_U32)))
                if fits is None:
                    fits = fp_ok
                else:
                    both = fb.fresh_reg(IR_I32)
                    fb.emit(BinOp(both, BinOpKind.AND, fits, fp_ok))
                    fits = both

            reg_lbl = fb.fresh_label('va_reg_')
            stk_lbl = fb.fresh_label('va_stk_')
            done_lbl = fb.fresh_label('va_done_')
            fb.terminate(Branch(check.not_none(fits), reg_lbl, stk_lbl))

            fb.switch_to(reg_lbl)
            reg_save = fb.fresh_reg(IR_PTR)
            fb.emit(Load(reg_save, self._s.ptr_add_const(ap_val, 16), IR_PTR))
            cur_gp = gp_off
            cur_fp = fp_off
            for idx, cls in enumerate(classes):
                chunk = min(8, size - idx * 8)
                dst_p = self._s.ptr_add_const(dst, idx * 8)
                if cls == 'INTEGER':
                    cur_gp_v = check.not_none(cur_gp)
                    off64 = fb.fresh_reg(IR_I64)
                    fb.emit(Cast(off64, cur_gp_v, IR_I64))
                    src_p = fb.fresh_reg(IR_PTR)
                    fb.emit(PtrAdd(src_p, reg_save, off64))
                    fb.emit(Blit(dst=dst_p, src=src_p, size=chunk))
                    nxt_gp = fb.fresh_reg(IR_U32)
                    fb.emit(BinOp(nxt_gp, BinOpKind.ADD, cur_gp_v, IntConst(8, IR_U32)))
                    cur_gp = nxt_gp
                else:
                    cur_fp_v = check.not_none(cur_fp)
                    off64 = fb.fresh_reg(IR_I64)
                    fb.emit(Cast(off64, cur_fp_v, IR_I64))
                    src_p = fb.fresh_reg(IR_PTR)
                    fb.emit(PtrAdd(src_p, reg_save, off64))
                    fb.emit(Blit(dst=dst_p, src=src_p, size=chunk))
                    nxt_fp = fb.fresh_reg(IR_U32)
                    fb.emit(BinOp(nxt_fp, BinOpKind.ADD, cur_fp_v, IntConst(16, IR_U32)))
                    cur_fp = nxt_fp

            if need_gp > 0 and cur_gp is not None:
                fb.emit(Store(gp_slot, cur_gp, IR_U32))
            if need_fp > 0 and cur_fp is not None:
                fb.emit(Store(fp_slot, cur_fp, IR_U32))
            fb.terminate(Jump(done_lbl))

            fb.switch_to(stk_lbl)
            self._emit_va_stack_read(stk_slot, dst, size, align)
            fb.terminate(Jump(done_lbl))

            fb.switch_to(done_lbl)
            return TypedVal(dst, arg_cty)

        # ARM64 (AAPCS64 Linux & Apple ARM64).
        hfa = self._s.typeconv.classify_arm64_record_hfa(arg_cty.record_id)
        if hfa is None and size > 16:
            # Passed indirectly via a hidden pointer argument.
            ptr = fb.fresh_reg(IR_PTR)
            fb.emit(VaArg(ptr, ap_val, IR_PTR))
            fb.emit(Blit(dst=dst, src=ptr, size=size))
            return TypedVal(dst, arg_cty)

        if self._s.target.os is TargetOs.DARWIN:
            self._emit_va_stack_read(ap_val, dst, size, max(8, align))
            return TypedVal(dst, arg_cty)

        # Linux AAPCS64 `struct __va_list`:
        # `__stack (+0), __gr_top (+8), __vr_top (+16), __gr_offs (+24), __vr_offs (+28)`.
        reg_lbl = fb.fresh_label('va_reg_')
        stk_lbl = fb.fresh_label('va_stk_')
        done_lbl = fb.fresh_label('va_done_')

        if hfa is not None:
            base_kind, count = hfa
            elem_sz = 4 if base_kind is FloatKind.FLOAT else 8
            offs_slot = self._s.ptr_add_const(ap_val, 28)
            vr_offs = fb.fresh_reg(IR_I32)
            fb.emit(Load(vr_offs, offs_slot, IR_I32))
            next_vr = fb.fresh_reg(IR_I32)
            fb.emit(BinOp(next_vr, BinOpKind.ADD, vr_offs, IntConst(count * 16, IR_I32)))
            fits = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(fits, CmpPred.LE, next_vr, IntConst(0, IR_I32)))
            fb.terminate(Branch(fits, reg_lbl, stk_lbl))

            fb.switch_to(reg_lbl)
            vr_top = fb.fresh_reg(IR_PTR)
            fb.emit(Load(vr_top, self._s.ptr_add_const(ap_val, 16), IR_PTR))
            off64 = fb.fresh_reg(IR_I64)
            fb.emit(Cast(off64, vr_offs, IR_I64))
            base_p = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(base_p, vr_top, off64))
            fb.emit(Store(offs_slot, next_vr, IR_I32))
            for k in range(count):
                fb.emit(Blit(
                    dst=self._s.ptr_add_const(dst, k * elem_sz),
                    src=self._s.ptr_add_const(base_p, k * 16),
                    size=elem_sz,
                ))
            fb.terminate(Jump(done_lbl))

            fb.switch_to(stk_lbl)
            fb.emit(Store(offs_slot, IntConst(0, IR_I32), IR_I32))
            self._emit_va_stack_read(ap_val, dst, size, align)
            fb.terminate(Jump(done_lbl))

            fb.switch_to(done_lbl)
            return TypedVal(dst, arg_cty)

        # Non-HFA <= 16B composite passed in 1-2 GP registers (or stack).
        nreg = ((size + 7) & ~7) // 8
        offs_slot = self._s.ptr_add_const(ap_val, 24)
        gr_offs = fb.fresh_reg(IR_I32)
        fb.emit(Load(gr_offs, offs_slot, IR_I32))
        if align == 16:
            add_o = fb.fresh_reg(IR_I32)
            fb.emit(BinOp(add_o, BinOpKind.ADD, gr_offs, IntConst(15, IR_I32)))
            aln_o = fb.fresh_reg(IR_I32)
            fb.emit(BinOp(aln_o, BinOpKind.AND, add_o, IntConst(-16, IR_I32)))
            gr_offs = aln_o
        next_gr = fb.fresh_reg(IR_I32)
        fb.emit(BinOp(next_gr, BinOpKind.ADD, gr_offs, IntConst(nreg * 8, IR_I32)))
        fits = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(fits, CmpPred.LE, next_gr, IntConst(0, IR_I32)))
        fb.terminate(Branch(fits, reg_lbl, stk_lbl))

        fb.switch_to(reg_lbl)
        gr_top = fb.fresh_reg(IR_PTR)
        fb.emit(Load(gr_top, self._s.ptr_add_const(ap_val, 8), IR_PTR))
        off64 = fb.fresh_reg(IR_I64)
        fb.emit(Cast(off64, gr_offs, IR_I64))
        src_p = fb.fresh_reg(IR_PTR)
        fb.emit(PtrAdd(src_p, gr_top, off64))
        fb.emit(Store(offs_slot, next_gr, IR_I32))
        fb.emit(Blit(dst=dst, src=src_p, size=size))
        fb.terminate(Jump(done_lbl))

        fb.switch_to(stk_lbl)
        fb.emit(Store(offs_slot, IntConst(0, IR_I32), IR_I32))
        self._emit_va_stack_read(ap_val, dst, size, align)
        fb.terminate(Jump(done_lbl))

        fb.switch_to(done_lbl)
        return TypedVal(dst, arg_cty)

    def _lower_va_list_ptr(self, node: ExprNode) -> IrValue:
        lv = self.lower_lvalue(node)
        if isinstance(lv.ty, PtrType) and isinstance(lv.ty.pointee, RecordRefType):
            # AMD64 SysV `va_list` parameter decays from `struct[1]` to `struct *`; load the pointer.
            return self.load_lvalue(lv).val
        return lv.addr
