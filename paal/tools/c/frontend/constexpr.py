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
from ..types import IntType
from ..types import LayoutCalculator
from ..types import PtrType
from ..types import RecordRefType
from ..types import as_int_type
from ..types import strip_quals
from ..types import types_compatible
from .literals import parse_char_literal
from .literals import parse_int_literal
from .literals import parse_string_parts_typed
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
                off = self._eval_zero_member_offset(node.operand)
                if off is not None:
                    st = self._layout.size_t()
                    return self._wrap_int(off, st), st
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
            if isinstance(node.expr, UnaryExpr) and node.expr.op == '&':
                off = self._eval_zero_member_offset(node.expr.operand)
                if off is not None:
                    if dst_it is not None:
                        return self._wrap_int(off, dst_it), dst_it
                    st = self._layout.size_t()
                    return self._wrap_int(off, st), st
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

    def _eval_zero_member_offset(self, node: ExprNode) -> int | None:
        if isinstance(node, IndexExpr):
            base_off = self._eval_zero_member_offset(node.base)
            if base_off is not None:
                base_ty = self._zero_member_type(node.base)
                if isinstance(base_ty, ArrayType):
                    return base_off + self.eval_int(node.index) * self._layout.size_of(base_ty.elem)
                if isinstance(base_ty, PtrType):
                    return base_off + self.eval_int(node.index) * self._layout.size_of(base_ty.pointee)
            return None

        if isinstance(node, MemberExpr):
            if node.via_ptr:
                if isinstance(node.base, CastExpr):
                    ptr_ty = self._resolve_type_name(node.base.type_name)
                    if isinstance(ptr_ty, PtrType) and isinstance(ptr_ty.pointee, RecordRefType):
                        fl = self._layout.record_layout(ptr_ty.pointee.record_id).by_name.get(node.member)
                        if fl is not None:
                            return fl.offset
            else:
                base_off = self._eval_zero_member_offset(node.base)
                if base_off is not None:
                    inner_ty = self._zero_member_type(node.base)
                    if isinstance(inner_ty, RecordRefType):
                        fl = self._layout.record_layout(inner_ty.record_id).by_name.get(node.member)
                        if fl is not None:
                            return base_off + fl.offset
        return None

    def _zero_member_type(self, node: ExprNode) -> CType | None:
        if isinstance(node, IndexExpr):
            base_ty = self._zero_member_type(node.base)
            if isinstance(base_ty, ArrayType):
                return base_ty.elem
            if isinstance(base_ty, PtrType):
                return base_ty.pointee
            return None

        if isinstance(node, MemberExpr):
            if node.via_ptr and isinstance(node.base, CastExpr):
                ptr_ty = self._resolve_type_name(node.base.type_name)
                if isinstance(ptr_ty, PtrType) and isinstance(ptr_ty.pointee, RecordRefType):
                    fl = self._layout.record_layout(ptr_ty.pointee.record_id).by_name.get(node.member)
                    return fl.ty if fl is not None else None
            base_ty = self._zero_member_type(node.base)
            if isinstance(base_ty, RecordRefType):
                fl = self._layout.record_layout(base_ty.record_id).by_name.get(node.member)
                return fl.ty if fl is not None else None
        return None
