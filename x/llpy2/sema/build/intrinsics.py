"""
Built-in core intrinsic lowering (`move`, `addr_of`, `deref`, `cast`, `sizeof`, `atomic_*`, ...) for `x.llpy2.sema`.
"""
import abc
import ast
import types as pytypes
import typing as ta

from paal.tools.c.ir import MemoryOrder
from paal.tools.c.types import PtrType
from paal.tools.c.types import strip_atomic
from paal.utils.abstract import Abstract

from ...errors import SemaError
from ..nodes import SAddrOf
from ..nodes import SAtomicKind
from ..nodes import SAtomicOp
from ..nodes import SCast
from ..nodes import SConst
from ..nodes import SCStr
from ..nodes import SDeref
from ..nodes import SExpr
from ..nodes import SMove
from ..nodes import SourceSpan
from ..nodes import SStackAlloc
from ..nodes import SZeroInit
from ..types import S_BOOL
from ..types import S_CSTR
from ..types import S_U64
from ..types import S_VOID
from ..types import S_VOID_PTR
from ..types import PtrSType
from ..types import ScalarSType
from ..types import SemaTypeSystem
from ..types import StructSType
from ..types import SType
from ..types import is_float_st
from ..types import is_int_st
from ..types import is_ptr_like_st
from ..types import pointee_st
from ..types import strip_atomic_st
from .registry import FunctionScope
from .typeann import TypeAnnotationResolver


##


class ExprLowering(Abstract):
    """Narrow interface allowing call & intrinsic builders to lower sub-expressions without cyclic references."""

    @abc.abstractmethod
    def build_expr(self, node: ast.expr, scope: FunctionScope) -> SExpr:
        raise NotImplementedError

    @abc.abstractmethod
    def build_lval(self, node: ast.expr, scope: FunctionScope) -> SExpr:
        raise NotImplementedError


_ATOMIC_RMW_KINDS: ta.Mapping[str, SAtomicKind] = frozendict({
    'atomic_fetch_add': SAtomicKind.ADD,
    'atomic_fetch_sub': SAtomicKind.SUB,
    'atomic_exchange': SAtomicKind.XCHG,
})


class IntrinsicBuilder:
    """Lowers built-in `x.llpy2` intrinsics and typed casts into semantic IR nodes."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            type_ann: TypeAnnotationResolver,
    ) -> None:
        super().__init__()

        self._types = types
        self._type_ann = type_ann

    def make_cast(self, val: SExpr, dst_ty: SType, sp: SourceSpan) -> SExpr:
        to_bool = isinstance(dst_ty, ScalarSType) and dst_ty == S_BOOL
        cval = val.cval

        if cval is not None:
            if to_bool:
                return SConst(ty=S_BOOL, span=sp, value=bool(cval), cval=bool(cval))

            if isinstance(dst_ty, ScalarSType) and is_int_st(dst_ty):
                return SConst(ty=dst_ty, span=sp, value=int(cval), cval=int(cval))

            if isinstance(dst_ty, ScalarSType) and is_float_st(dst_ty):
                return SConst(ty=dst_ty, span=sp, value=float(cval), cval=float(cval))

            if is_ptr_like_st(dst_ty) or (
                isinstance(dst_ty, ScalarSType) and isinstance(strip_atomic(dst_ty.ctype), PtrType)
            ):
                return SConst(ty=dst_ty, span=sp, value=int(cval), is_addr=(int(cval) != 0), cval=int(cval))

        return SCast(ty=dst_ty, span=sp, value=val, to_bool=to_bool)

    def try_build(
            self,
            name: str,
            args: list[ast.expr],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SExpr | None:
        if name == 'move':
            if len(args) != 1:
                raise SemaError(f'{sp.fmt()}: move() expects 1 argument')
            val = exprs.build_expr(args[0], scope)
            return SMove(ty=val.ty, span=sp, target=val)

        if name == 'addr_of':
            lv = exprs.build_lval(args[0], scope)
            return SAddrOf(ty=PtrSType(lv.ty), span=sp, target=lv)

        if name == 'deref':
            pv = exprs.build_expr(args[0], scope)
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: deref() requires a pointer or ref')
            return SDeref(ty=pt, span=sp, ptr=pv)

        if name == 'cast':
            dst_ty = self._type_ann.resolve_ann(
                args[0],
                scope.ns,
                scope.type_env,
                const_locals=scope.const_locals,
            )
            val = exprs.build_expr(args[1], scope)
            return self.make_cast(val, dst_ty, sp)

        if name == 'sizeof':
            sty = self._type_ann.resolve_ann(
                args[0],
                scope.ns,
                scope.type_env,
                const_locals=scope.const_locals,
            )
            sz = self._types.size_of(sty)
            return SConst(ty=S_U64, span=sp, value=sz, cval=sz)

        if name == 'alignof':
            sty = self._type_ann.resolve_ann(
                args[0],
                scope.ns,
                scope.type_env,
                const_locals=scope.const_locals,
            )
            al = self._types.align_of(sty)
            return SConst(ty=S_U64, span=sp, value=al, cval=al)

        if name == 'offsetof':
            sty = self._type_ann.resolve_ann(
                args[0],
                scope.ns,
                scope.type_env,
                const_locals=scope.const_locals,
            )
            if not isinstance(sty, StructSType):
                raise SemaError(f'{sp.fmt()}: offsetof first arg must be a struct/union type')
            if not (isinstance(args[1], ast.Constant) and isinstance(args[1].value, str)):
                raise SemaError(f'{sp.fmt()}: offsetof second arg must be a field name string literal')
            off, _ = self._types.field_info(sty, args[1].value)
            return SConst(ty=S_U64, span=sp, value=off, cval=off)

        if name == 'cstr':
            if not (isinstance(args[0], ast.Constant) and isinstance(args[0].value, str)):
                raise SemaError(f'{sp.fmt()}: cstr() expects a string literal')
            return SCStr(ty=S_CSTR, span=sp, text=args[0].value)

        if name == 'stack_alloc':
            sz = self._type_ann.eval_const_int(args[0], scope.ns, const_locals=scope.const_locals)
            al = (
                self._type_ann.eval_const_int(args[1], scope.ns, const_locals=scope.const_locals)
                if len(args) > 1
                else 16
            )
            return SStackAlloc(ty=S_VOID_PTR, span=sp, size=sz, align=al)

        if name == 'zero_init':
            zty = self._type_ann.resolve_ann(
                args[0],
                scope.ns,
                scope.type_env,
                const_locals=scope.const_locals,
            )
            return SZeroInit(ty=zty, span=sp)

        if name in ('likely', 'unlikely'):
            v = exprs.build_expr(args[0], scope)
            return self.make_cast(v, S_BOOL, sp)

        if name.startswith('atomic_'):
            return self._try_build_atomic(name, args, sp, scope, exprs)

        return None

    def _try_build_atomic(
            self,
            name: str,
            args: list[ast.expr],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SExpr | None:
        if name == 'atomic_fence':
            order = self._eval_mem_order(args[0], scope) if args else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=S_VOID,
                span=sp,
                kind=SAtomicKind.FENCE,
                ptr=None,
                value=None,
                expected_ptr=None,
                order=order,
            )

        if name == 'atomic_load':
            pv = exprs.build_expr(args[0], scope)
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: atomic_load requires a pointer')
            vty = strip_atomic_st(pt)
            order = self._eval_mem_order(args[1], scope) if len(args) > 1 else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=vty,
                span=sp,
                kind=SAtomicKind.LOAD,
                ptr=pv,
                value=None,
                expected_ptr=None,
                order=order,
            )

        if name == 'atomic_store':
            pv = exprs.build_expr(args[0], scope)
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: atomic_store requires a pointer')
            vv = exprs.build_expr(args[1], scope)
            order = self._eval_mem_order(args[2], scope) if len(args) > 2 else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=S_VOID,
                span=sp,
                kind=SAtomicKind.STORE,
                ptr=pv,
                value=vv,
                expected_ptr=None,
                order=order,
            )

        if name in _ATOMIC_RMW_KINDS:
            pv = exprs.build_expr(args[0], scope)
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: {name} requires a pointer')
            vty = strip_atomic_st(pt)
            vv = exprs.build_expr(args[1], scope)
            order = self._eval_mem_order(args[2], scope) if len(args) > 2 else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=vty,
                span=sp,
                kind=_ATOMIC_RMW_KINDS[name],
                ptr=pv,
                value=vv,
                expected_ptr=None,
                order=order,
            )

        if name == 'atomic_cas':
            pv = exprs.build_expr(args[0], scope)
            expv = exprs.build_expr(args[1], scope)
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: atomic_cas requires a pointer')
            desv = exprs.build_expr(args[2], scope)
            succ = self._eval_mem_order(args[3], scope) if len(args) > 3 else MemoryOrder.SEQ_CST
            fail = self._eval_mem_order(args[4], scope) if len(args) > 4 else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=S_BOOL,
                span=sp,
                kind=SAtomicKind.CAS,
                ptr=pv,
                value=desv,
                expected_ptr=expv,
                order=succ,
                fail_order=fail,
            )

        return None

    def _eval_mem_order(self, node: ast.expr, scope: FunctionScope) -> MemoryOrder:
        if isinstance(node, ast.Name) and node.id in scope.ns:
            obj = scope.ns[node.id]
            if isinstance(obj, MemoryOrder):
                return obj

        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod_obj = scope.ns.get(node.value.id)
            if isinstance(mod_obj, pytypes.ModuleType):
                attr = getattr(mod_obj, node.attr, None)
                if isinstance(attr, MemoryOrder):
                    return attr

        return MemoryOrder.SEQ_CST
