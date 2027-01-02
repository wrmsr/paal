"""Compile-time C11 integer constant expression evaluator over native `paal.tools.c.parsing.ast` nodes."""
import typing as ta

from ..errors import TypeCheckError
from ..parsing import AlignofExpr
from ..parsing import BinaryExpr
from ..parsing import BuiltinOffsetofExpr
from ..parsing import BuiltinTypesCompatExpr
from ..parsing import CallExpr
from ..parsing import CastExpr
from ..parsing import CharLitExpr
from ..parsing import CommaExpr
from ..parsing import ExprNode
from ..parsing import FloatLitExpr
from ..parsing import GenericExpr
from ..parsing import IdentExpr
from ..parsing import IndexExpr
from ..parsing import IntLitExpr
from ..parsing import LabelAddrExpr
from ..parsing import MemberExpr
from ..parsing import SizeofExpr
from ..parsing import StringLitExpr
from ..parsing import TernaryExpr
from ..parsing import TypeNameNode
from ..parsing import UnaryExpr
from ..types import C_INT
from ..types import C_UINT
from ..types import C_ULLONG
from ..types import C_USHORT
from ..types import ArrayType
from ..types import CType
from ..types import FloatKind
from ..types import FloatType
from ..types import IntType
from ..types import LayoutCalculator
from ..types import PtrType
from ..types import RecordRefType
from ..types import as_int_type
from ..types import strip_quals
from ..types import types_compatible
from .literals import parse_char_literal
from .literals import parse_float_literal
from .literals import parse_int_literal
from .literals import parse_string_parts_typed
from .literals import trunc_f32
from .scopes import ScopeStack
from .scopes import SymKind


##


class ConstExprEvaluator:
    """Evaluates C11 integer constant expressions (enum values, array lengths, case labels, static initializers)."""

    def __init__(
            self,
            *,
            layout: LayoutCalculator,
            scopes: ScopeStack,
            resolve_type_name: ta.Callable[[TypeNameNode], CType],
            infer_expr_type: ta.Callable[[ExprNode], CType] | None = None,
            select_generic: ta.Callable[[GenericExpr], ExprNode] | None = None,
            resolve_label_addr: ta.Callable[[str], int] | None = None,
    ) -> None:
        super().__init__()

        self._layout = layout
        self._scopes = scopes
        self._resolve_type_name = resolve_type_name
        self._infer_expr_type = infer_expr_type
        self._select_generic = select_generic
        self._resolve_label_addr = resolve_label_addr

    def set_infer_expr_type(self, fn: ta.Callable[[ExprNode], CType]) -> None:
        self._infer_expr_type = fn

    def set_select_generic(self, fn: ta.Callable[[GenericExpr], ExprNode]) -> None:
        self._select_generic = fn

    def set_resolve_label_addr(self, fn: ta.Callable[[str], int]) -> None:
        self._resolve_label_addr = fn

    def try_eval_pure_int(self, node: ExprNode) -> int | None:
        """Evaluate a side-effect-free compile-time integer constant expression, or return `None`."""

        try:
            return self.eval_int(node, allow_comma=False)
        except TypeCheckError:
            return None

    def _wrap_int(self, val: int, ty: IntType) -> int:
        if ty.is_bool:
            return 1 if val != 0 else 0
        bits = self._layout.int_size(ty) * 8
        mask = (1 << bits) - 1
        raw = val & mask
        if ty.signed and raw >= (1 << (bits - 1)):
            return raw - (1 << bits)
        return raw

    def _infer_int_type_opt(self, node: ExprNode) -> IntType | None:
        if self._infer_expr_type is None:
            return None
        try:
            return as_int_type(strip_quals(self._infer_expr_type(node)))
        except Exception:  # noqa: BLE001
            return None

    def eval_int(self, node: ExprNode, *, allow_comma: bool = True) -> int:
        return self.eval_int_typed(node, allow_comma=allow_comma)[0]

    def eval_int_typed(self, node: ExprNode, *, allow_comma: bool = True) -> tuple[int, IntType]:
        if isinstance(node, IntLitExpr):
            val, ty = parse_int_literal(node.raw, self._layout.target)
            it = as_int_type(ty) or C_INT
            return self._wrap_int(val, it), it

        if isinstance(node, CharLitExpr):
            val = parse_char_literal(node.raw, char_signed=self._layout.target.char_signed)
            s = node.raw.strip()
            if s.startswith("U'"):
                ct = C_UINT
            elif s.startswith("u'"):
                ct = C_USHORT
            else:
                ct = C_INT
            return self._wrap_int(val, ct), ct

        if isinstance(node, LabelAddrExpr):
            if self._resolve_label_addr is not None:
                pt = self._layout.ptrdiff_t()
                return self._wrap_int(self._resolve_label_addr(node.label), pt), pt
            raise TypeCheckError(
                f'label address &&{node.label} outside a function',
                location=node.span.to_location(),
            )

        if isinstance(node, IdentExpr):
            sym = self._scopes.lookup_symbol(node.name)
            if sym is not None and sym.kind is SymKind.ENUM_CONST and sym.enum_value is not None:
                it = as_int_type(sym.ty) or C_INT
                return self._wrap_int(sym.enum_value, it), it
            raise TypeCheckError(
                f'non-constant identifier in constant expression: {node.name!r}',
                location=node.span.to_location(),
            )

        if isinstance(node, SizeofExpr):
            st = self._layout.size_t()
            return self._wrap_int(self._eval_sizeof(node), st), st

        if isinstance(node, AlignofExpr):
            st = self._layout.size_t()
            return self._wrap_int(self._eval_alignof(node), st), st

        if isinstance(node, BuiltinOffsetofExpr):
            st = self._layout.size_t()
            return self._wrap_int(self._eval_builtin_offsetof(node), st), st

        if isinstance(node, BuiltinTypesCompatExpr):
            ta_ty = strip_quals(self._resolve_type_name(node.type_a))
            tb_ty = strip_quals(self._resolve_type_name(node.type_b))
            return (1 if types_compatible(ta_ty, tb_ty) else 0), C_INT

        if isinstance(node, GenericExpr):
            if self._select_generic is None:
                raise TypeCheckError('cannot evaluate _Generic in constant context', location=node.span.to_location())
            return self.eval_int_typed(self._select_generic(node), allow_comma=allow_comma)

        if isinstance(node, UnaryExpr):
            if node.op == '&':
                res = self._eval_const_lvalue_addr(node.operand)
                if res is not None:
                    st = self._layout.size_t()
                    return self._wrap_int(res[0], st), st
            val, ty = self.eval_int_typed(node.operand, allow_comma=allow_comma)
            if node.op == '!':
                return (0 if val else 1), C_INT
            pty = self._layout.promote_int(ty)
            pv = self._wrap_int(val, pty)
            if node.op == '+':
                return pv, pty
            if node.op == '-':
                return self._wrap_int(-pv, pty), pty
            if node.op == '~':
                return self._wrap_int(~pv, pty), pty
            raise TypeCheckError(
                f'unsupported unary operator in constant expression: {node.op!r}',
                location=node.span.to_location(),
            )

        if isinstance(node, BinaryExpr):
            op = node.op
            lv, lt = self.eval_int_typed(node.left, allow_comma=allow_comma)
            if op == '&&':
                ok = lv != 0 and self.eval_int_typed(node.right, allow_comma=allow_comma)[0] != 0
                return (1 if ok else 0), C_INT
            if op == '||':
                ok = lv != 0 or self.eval_int_typed(node.right, allow_comma=allow_comma)[0] != 0
                return (1 if ok else 0), C_INT
            rv, rt = self.eval_int_typed(node.right, allow_comma=allow_comma)
            if op in ('<<', '>>'):
                pty = self._layout.promote_int(lt)
                lv = self._wrap_int(lv, pty)
                bits = self._layout.int_size(pty) * 8
                if op == '<<':
                    if rv < 0 or rv >= bits:
                        return 0, pty
                    return self._wrap_int(lv << rv, pty), pty
                if rv < 0 or rv >= bits:
                    return (-1 if (pty.signed and lv < 0) else 0), pty
                if pty.signed:
                    return self._wrap_int(lv >> rv, pty), pty
                mask = (1 << bits) - 1
                return self._wrap_int((lv & mask) >> rv, pty), pty

            common = as_int_type(self._layout.usual_arith_type(lt, rt)) or C_INT
            a = self._wrap_int(lv, common)
            b = self._wrap_int(rv, common)
            if op == '+':
                return self._wrap_int(a + b, common), common
            if op == '-':
                return self._wrap_int(a - b, common), common
            if op == '*':
                return self._wrap_int(a * b, common), common
            if op == '/':
                if b == 0:
                    raise TypeCheckError('division by zero in constant expression', location=node.span.to_location())

                if common.signed:
                    q = abs(a) // abs(b)
                    if (a < 0) != (b < 0):
                        q = -q
                    return self._wrap_int(q, common), common
                return self._wrap_int(a // b, common), common

            if op == '%':
                if b == 0:
                    raise TypeCheckError('modulo by zero in constant expression', location=node.span.to_location())

                if common.signed:
                    q = abs(a) // abs(b)
                    if (a < 0) != (b < 0):
                        q = -q
                    return self._wrap_int(a - q * b, common), common
                return self._wrap_int(a % b, common), common

            if op == '&':
                return self._wrap_int(a & b, common), common
            if op == '|':
                return self._wrap_int(a | b, common), common
            if op == '^':
                return self._wrap_int(a ^ b, common), common
            if op == '==':
                return (1 if a == b else 0), C_INT
            if op == '!=':
                return (1 if a != b else 0), C_INT
            if op == '<':
                return (1 if a < b else 0), C_INT
            if op == '<=':
                return (1 if a <= b else 0), C_INT
            if op == '>':
                return (1 if a > b else 0), C_INT
            if op == '>=':
                return (1 if a >= b else 0), C_INT
            raise TypeCheckError(
                f'unsupported binary operator in constant expression: {op!r}',
                location=node.span.to_location(),
            )

        if isinstance(node, CommaExpr):
            if not allow_comma:
                raise TypeCheckError(
                    'comma expression is not a pure constant expression',
                    location=node.span.to_location(),
                )
            return self.eval_int_typed(node.exprs[-1], allow_comma=allow_comma)

        if isinstance(node, TernaryExpr):
            cond, cty = self.eval_int_typed(node.cond, allow_comma=allow_comma)
            if cond != 0:
                if node.if_true is None:
                    val, vty = cond, cty
                else:
                    val, vty = self.eval_int_typed(node.if_true, allow_comma=allow_comma)
                other_ty = self._infer_int_type_opt(node.if_false)
            else:
                val, vty = self.eval_int_typed(node.if_false, allow_comma=allow_comma)
                other_node = node.if_true if node.if_true is not None else node.cond
                other_ty = self._infer_int_type_opt(other_node)
            if other_ty is not None:
                res_ty = as_int_type(self._layout.usual_arith_type(vty, other_ty)) or vty
            else:
                res_ty = self._layout.promote_int(vty)
            return self._wrap_int(val, res_ty), res_ty

        if isinstance(node, CastExpr):
            dst_ty = self._resolve_type_name(node.type_name)
            dst_it = as_int_type(dst_ty)
            ptr_res = self._eval_const_ptr_addr(node.expr)
            if ptr_res is not None:
                if dst_it is not None:
                    return self._wrap_int(ptr_res[0], dst_it), dst_it
                st = self._layout.size_t()
                return self._wrap_int(ptr_res[0], st), st
            if dst_it is not None:
                fval = self._try_eval_const_float(node.expr)
                if fval is not None:
                    ival = (1 if fval != 0.0 else 0) if dst_it.is_bool else int(fval)
                    return self._wrap_int(ival, dst_it), dst_it
            val, vty = self.eval_int_typed(node.expr, allow_comma=allow_comma)
            if dst_it is not None:
                return self._wrap_int(val, dst_it), dst_it
            if isinstance(dst_ty, PtrType):
                st = self._layout.size_t()
                return self._wrap_int(val, st), st
            return val, vty

        if isinstance(node, CallExpr) and isinstance(node.callee, IdentExpr):
            bval = self._try_eval_builtin_call(node.callee.name, node.args, allow_comma=allow_comma)
            if bval is not None:
                return bval

        raise TypeCheckError(f'unsupported constant expression node: {type(node).__name__}')

    def _try_eval_builtin_call(
            self,
            name: str,
            args: ta.Sequence[ExprNode],
            *,
            allow_comma: bool,
    ) -> tuple[int, IntType] | None:
        if name == '__builtin_choose_expr' and len(args) >= 3:
            cond = self.eval_int(args[0], allow_comma=allow_comma)
            return self.eval_int_typed(args[1] if cond != 0 else args[2], allow_comma=allow_comma)

        if name in ('__builtin_expect', '__builtin_expect_with_probability') and args:
            return self.eval_int_typed(args[0], allow_comma=allow_comma)

        if name == '__builtin_constant_p' and args:
            try:
                self.eval_int_typed(args[0], allow_comma=allow_comma)
                return 1, C_INT
            except TypeCheckError:
                return 0, C_INT

        if len(args) != 1:
            return None

        if name in ('__builtin_clz', '__builtin_clzl', '__builtin_clzll'):
            bits = self._builtin_bit_width(name)
            v = self.eval_int(args[0], allow_comma=allow_comma) & ((1 << bits) - 1)
            return (bits if v == 0 else bits - v.bit_length()), C_INT

        if name in ('__builtin_ctz', '__builtin_ctzl', '__builtin_ctzll'):
            bits = self._builtin_bit_width(name)
            v = self.eval_int(args[0], allow_comma=allow_comma) & ((1 << bits) - 1)
            return (bits if v == 0 else (v & -v).bit_length() - 1), C_INT

        if name in ('__builtin_popcount', '__builtin_popcountl', '__builtin_popcountll'):
            bits = self._builtin_bit_width(name)
            v = self.eval_int(args[0], allow_comma=allow_comma) & ((1 << bits) - 1)
            return v.bit_count(), C_INT

        if name == '__builtin_bswap16':
            v = self.eval_int(args[0], allow_comma=allow_comma) & 0xFFFF
            return (((v & 0xFF) << 8) | (v >> 8)), C_USHORT

        if name == '__builtin_bswap32':
            v = self.eval_int(args[0], allow_comma=allow_comma) & 0xFFFFFFFF
            return int.from_bytes(v.to_bytes(4, 'big'), 'little'), C_UINT

        if name == '__builtin_bswap64':
            v = self.eval_int(args[0], allow_comma=allow_comma) & 0xFFFFFFFFFFFFFFFF
            return int.from_bytes(v.to_bytes(8, 'big'), 'little'), C_ULLONG

        return None

    def _builtin_bit_width(self, name: str) -> int:
        if name.endswith('ll'):
            return 64
        if name.endswith('l'):
            return self._layout.target.long_size * 8
        return self._layout.target.int_size * 8

    def _eval_sizeof(self, node: SizeofExpr) -> int:
        if isinstance(node.target, TypeNameNode):
            return self._layout.size_of(self._resolve_type_name(node.target))
        if isinstance(node.target, StringLitExpr):
            raw, esz = parse_string_parts_typed(node.target.parts)
            return len(raw) + esz
        if self._infer_expr_type is not None:
            return self._layout.size_of(self._infer_expr_type(node.target))
        raise TypeCheckError('cannot evaluate sizeof(expr) in constant context', location=node.span.to_location())

    def _eval_alignof(self, node: AlignofExpr) -> int:
        if isinstance(node.target, TypeNameNode):
            return self._layout.align_of(self._resolve_type_name(node.target))
        if self._infer_expr_type is not None:
            return self._layout.align_of(self._infer_expr_type(node.target))
        raise TypeCheckError('cannot evaluate _Alignof(expr)', location=node.span.to_location())

    def _eval_builtin_offsetof(self, node: BuiltinOffsetofExpr) -> int:
        cur_ty: CType = self._resolve_type_name(node.type_name)
        offset = 0
        for step in node.path:
            if isinstance(step, str):
                if not isinstance(cur_ty, RecordRefType):
                    raise TypeCheckError('offsetof field access on non-record type', location=node.span.to_location())
                fl = self._layout.record_layout(cur_ty.record_id).by_name.get(step)
                if fl is None:
                    raise TypeCheckError(f'offsetof unknown field {step!r}', location=node.span.to_location())
                offset += fl.offset
                cur_ty = fl.ty
            else:
                if not isinstance(cur_ty, ArrayType):
                    raise TypeCheckError('offsetof index on non-array type', location=node.span.to_location())
                idx = self.eval_int(step)
                offset += idx * self._layout.size_of(cur_ty.elem)
                cur_ty = cur_ty.elem
        return offset

    def _try_eval_const_float(self, node: ExprNode) -> float | None:
        """Evaluate a floating constant expression when cast directly to an integer (C11 §6.6 ¶6)."""

        if isinstance(node, FloatLitExpr):
            val, fty = parse_float_literal(node.raw)
            return trunc_f32(val) if (isinstance(fty, FloatType) and fty.kind is FloatKind.FLOAT) else val

        if isinstance(node, UnaryExpr) and node.op in ('+', '-'):
            inner = self._try_eval_const_float(node.operand)
            if inner is not None:
                return -inner if node.op == '-' else inner

        return None

    def _eval_const_ptr_addr(self, node: ExprNode) -> tuple[int, PtrType] | None:
        """Evaluate a constant integer-based pointer expression (e.g. `(T *)0x8`, `&((T *)0)->f`, ptr +/- idx)."""

        if isinstance(node, CastExpr):
            ty = self._resolve_type_name(node.type_name)
            if isinstance(ty, PtrType):
                inner_ptr = self._eval_const_ptr_addr(node.expr)
                if inner_ptr is not None:
                    return inner_ptr[0], ty
                try:
                    return self.eval_int(node.expr), ty
                except TypeCheckError:
                    return None
            return None

        if isinstance(node, UnaryExpr) and node.op == '&':
            lv = self._eval_const_lvalue_addr(node.operand)
            if lv is not None:
                return lv[0], PtrType(lv[1])
            return None

        if isinstance(node, BinaryExpr) and node.op in ('+', '-'):
            lp = self._eval_const_ptr_addr(node.left)
            if lp is not None:
                try:
                    idx = self.eval_int(node.right)
                except TypeCheckError:
                    return None
                if node.op == '-':
                    idx = -idx
                return lp[0] + idx * self._layout.size_of(lp[1].pointee), lp[1]
            if node.op == '+':
                rp = self._eval_const_ptr_addr(node.right)
                if rp is not None:
                    try:
                        idx = self.eval_int(node.left)
                    except TypeCheckError:
                        return None
                    return rp[0] + idx * self._layout.size_of(rp[1].pointee), rp[1]
            return None

        lv = self._eval_const_lvalue_addr(node)
        if lv is not None and isinstance(lv[1], ArrayType):
            return lv[0], PtrType(lv[1].elem)
        return None

    def _eval_const_lvalue_addr(self, node: ExprNode) -> tuple[int, CType] | None:
        """Evaluate the constant byte address and type of a constant-based lvalue (`((T *)base)->f[i]`)."""

        if isinstance(node, UnaryExpr) and node.op == '*':
            p = self._eval_const_ptr_addr(node.operand)
            if p is not None:
                return p[0], p[1].pointee
            return None

        if isinstance(node, IndexExpr):
            p = self._eval_const_ptr_addr(node.base)
            if p is not None:
                idx = self.eval_int(node.index)
                return p[0] + idx * self._layout.size_of(p[1].pointee), p[1].pointee
            p = self._eval_const_ptr_addr(node.index)
            if p is not None:
                idx = self.eval_int(node.base)
                return p[0] + idx * self._layout.size_of(p[1].pointee), p[1].pointee
            return None

        if isinstance(node, MemberExpr):
            if node.via_ptr:
                p = self._eval_const_ptr_addr(node.base)
                if p is not None and isinstance(p[1].pointee, RecordRefType):
                    fl = self._layout.record_layout(p[1].pointee.record_id).by_name.get(node.member)
                    if fl is not None:
                        return p[0] + fl.offset, fl.ty
            else:
                b = self._eval_const_lvalue_addr(node.base)
                if b is not None and isinstance(b[1], RecordRefType):
                    fl = self._layout.record_layout(b[1].record_id).by_name.get(node.member)
                    if fl is not None:
                        return b[0] + fl.offset, fl.ty
        return None
