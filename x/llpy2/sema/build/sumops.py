"""
Sum-type coercion (implicit upcasting/packing), `isinstance`/`is None` predicates, and narrowing helpers
for `x.llpy2.sema.build`.
"""
import ast
import typing as ta

from paal.utils import check

from ...errors import SemaError
from ..nodes import SAddrOf
from ..nodes import SBoolOp
from ..nodes import SCast
from ..nodes import SCmpOp
from ..nodes import SCompare
from ..nodes import SConst
from ..nodes import SExpr
from ..nodes import SField
from ..nodes import SFieldInit
from ..nodes import SourceSpan
from ..nodes import SStructInit
from ..types import S_BOOL
from ..types import S_NONE
from ..types import S_U32
from ..types import NoneSType
from ..types import NullableSType
from ..types import PtrSType
from ..types import RefSType
from ..types import StructSType
from ..types import SType
from ..types import is_float_st
from ..types import is_int_st
from ..types import strip_atomic_st
from ..unions import SumTypeRegistry
from .registry import FunctionScope
from .typeann import TypeAnnotationResolver


##


def coerce_to_expected(
        expr: SExpr,
        expected: SType,
        sp: SourceSpan,
        sums: SumTypeRegistry,
) -> SExpr:
    """Implicitly pack/upcast `expr` into `expected` (`T -> T | None`, `Circle -> Shape`, `None -> Ptr`)."""

    exp = strip_atomic_st(expected)
    ety = strip_atomic_st(expr.ty)

    if ety == exp:
        return expr

    # Automatic value -> `Ref[T]` / `MutRef[T]` borrow coercion at call/init sites (checked by OwnershipChecker!).
    if isinstance(exp, RefSType) and ety == exp.elem:
        return SAddrOf(ty=exp, span=sp, target=expr)

    if isinstance(exp, PtrSType) and isinstance(ety, NoneSType):
        return SConst(ty=exp, span=sp, value=0, cval=0)

    if isinstance(exp, NullableSType):
        if isinstance(ety, NoneSType):
            return SConst(ty=exp, span=sp, value=0, cval=0)
        if ety == exp.elem:
            return SCast(ty=exp, span=sp, value=expr)
        if isinstance(ety, PtrSType) and isinstance(exp.elem, PtrSType) and ety.elem == exp.elem.elem:
            return SCast(ty=exp, span=sp, value=expr)
        if isinstance(ety, RefSType) and isinstance(exp.elem, RefSType) and ety.elem == exp.elem.elem:
            return SCast(ty=exp, span=sp, value=expr)
        return expr

    if isinstance(exp, StructSType) and exp.is_sum:
        sinst = sums.lookup_sum(exp.name)
        if sinst is None:
            return expr

        vspec = sinst.variant_for(ety)
        if vspec is not None:
            return _pack_sum_variant(sinst.name, exp, vspec.tag, vspec.payload_offset, vspec.is_unit, expr, sp)

        # Allow literal int/float constants to pack into a sum with a unique int/float variant (e.g. `u32 | None`).
        if isinstance(expr, SConst) and is_int_st(ety):
            int_vars = [v for v in sinst.variants if is_int_st(v.ty)]
            if len(int_vars) == 1:
                iv = int_vars[0]
                casted = SCast(ty=iv.ty, span=sp, value=expr, cval=expr.cval)
                return _pack_sum_variant(sinst.name, exp, iv.tag, iv.payload_offset, iv.is_unit, casted, sp)

        if isinstance(expr, SConst) and is_float_st(ety):
            flt_vars = [v for v in sinst.variants if is_float_st(v.ty)]
            if len(flt_vars) == 1:
                fv = flt_vars[0]
                casted = SCast(ty=fv.ty, span=sp, value=expr, cval=expr.cval)
                return _pack_sum_variant(sinst.name, exp, fv.tag, fv.payload_offset, fv.is_unit, casted, sp)

        # Allow `None` literal into `Ptr[T]` variant inside a wider sum if `None` isn't a variant itself.
        if isinstance(ety, NoneSType):
            ptr_vars = [v for v in sinst.variants if isinstance(v.ty, PtrSType)]
            if len(ptr_vars) == 1:
                pv = ptr_vars[0]
                null_c = SConst(ty=pv.ty, span=sp, value=0, cval=0)
                return _pack_sum_variant(sinst.name, exp, pv.tag, pv.payload_offset, pv.is_unit, null_c, sp)

    return expr


def _pack_sum_variant(
        sum_name: str,
        sum_ty: StructSType,
        tag: int,
        payload_offset: int,
        is_unit: bool,
        value: SExpr,
        sp: SourceSpan,
) -> SStructInit:
    inits: list[SFieldInit] = [
        SFieldInit(
            name='_tag',
            offset=0,
            ty=S_U32,
            value=SConst(ty=S_U32, span=sp, value=tag, cval=tag),
        ),
    ]
    if not is_unit:
        inits.append(SFieldInit(
            name=f'_v{tag}',
            offset=payload_offset,
            ty=value.ty,
            value=value,
        ))

    return SStructInit(
        ty=sum_ty,
        span=sp,
        struct_name=sum_name,
        field_inits=tuple(inits),
    )


def build_is_none_expr(
        subj: SExpr,
        *,
        negated: bool,
        sp: SourceSpan,
        sums: SumTypeRegistry,
) -> SExpr:
    """Lower `subj is None` / `subj is not None` for nullable pointers, tagged sum types, and scalars."""

    sty = strip_atomic_st(subj.ty)
    cmp_op = SCmpOp.NE if negated else SCmpOp.EQ

    if isinstance(sty, NoneSType):
        res = negated is False
        return SConst(ty=S_BOOL, span=sp, value=res, cval=res)

    if isinstance(sty, (NullableSType, PtrSType, RefSType)):
        zero = SConst(ty=sty, span=sp, value=0, cval=0)
        return SCompare(ty=S_BOOL, span=sp, ops=(cmp_op,), operands=(subj, zero), common_tys=(sty,))

    via_ptr = False
    sum_st: StructSType | None = None
    if isinstance(sty, StructSType) and sty.is_sum:
        sum_st = sty
    elif isinstance(sty, (RefSType, PtrSType)) and isinstance(sty.elem, StructSType) and sty.elem.is_sum:
        sum_st = sty.elem
        via_ptr = True

    if sum_st is not None:
        sinst = check.not_none(sums.lookup_sum(sum_st.name))
        none_tag = sinst.tag_of(S_NONE)
        if none_tag is None:
            res = negated
            return SConst(ty=S_BOOL, span=sp, value=res, cval=res)
        tag_expr = SField(ty=S_U32, span=sp, base=subj, field='_tag', offset=0, via_ptr=via_ptr)
        tag_c = SConst(ty=S_U32, span=sp, value=none_tag, cval=none_tag)
        return SCompare(ty=S_BOOL, span=sp, ops=(cmp_op,), operands=(tag_expr, tag_c), common_tys=(S_U32,))

    # Non-nullable value (e.g. `i64` or concrete `@struct`): statically never `None`.
    res = negated
    return SConst(ty=S_BOOL, span=sp, value=res, cval=res)


def build_isinstance_expr(
        subj: SExpr,
        target_tys: ta.Sequence[SType],
        sp: SourceSpan,
        sums: SumTypeRegistry,
) -> SExpr:
    """Lower `isinstance(subj, T)` / `isinstance(subj, (A, B))` into a tag or null-pointer check."""

    sty = strip_atomic_st(subj.ty)
    targets = tuple(target_tys)

    if isinstance(sty, NullableSType):
        wants_none = any(isinstance(t, NoneSType) for t in targets)
        wants_elem = any(t == sty.elem or t == sty.elem.elem for t in targets)
        if wants_none and wants_elem:
            return SConst(ty=S_BOOL, span=sp, value=True, cval=True)
        if wants_none:
            return build_is_none_expr(subj, negated=False, sp=sp, sums=sums)
        if wants_elem:
            return build_is_none_expr(subj, negated=True, sp=sp, sums=sums)
        return SConst(ty=S_BOOL, span=sp, value=False, cval=False)

    via_ptr = False
    sum_st: StructSType | None = None
    if isinstance(sty, StructSType) and sty.is_sum:
        sum_st = sty
    elif isinstance(sty, (RefSType, PtrSType)) and isinstance(sty.elem, StructSType) and sty.elem.is_sum:
        sum_st = sty.elem
        via_ptr = True

    if sum_st is not None:
        sinst = check.not_none(sums.lookup_sum(sum_st.name))
        matched_tags: list[int] = []
        for t in targets:
            tg = sinst.tag_of(t)
            if tg is not None and tg not in matched_tags:
                matched_tags.append(tg)

        if not matched_tags:
            return SConst(ty=S_BOOL, span=sp, value=False, cval=False)

        if len(matched_tags) == len(sinst.variants):
            return SConst(ty=S_BOOL, span=sp, value=True, cval=True)

        tag_expr = SField(ty=S_U32, span=sp, base=subj, field='_tag', offset=0, via_ptr=via_ptr)
        cmps = tuple(
            SCompare(
                ty=S_BOOL,
                span=sp,
                ops=(SCmpOp.EQ,),
                operands=(tag_expr, SConst(ty=S_U32, span=sp, value=tg, cval=tg)),
                common_tys=(S_U32,),
            )
            for tg in matched_tags
        )
        if len(cmps) == 1:
            return cmps[0]
        return SBoolOp(ty=S_BOOL, span=sp, is_and=False, values=cmps)

    # Concrete non-sum subject: static type match!
    inner = sty.elem if isinstance(sty, (RefSType, PtrSType)) else sty
    matched = any(t in (sty, inner) for t in targets)
    return SConst(ty=S_BOOL, span=sp, value=matched, cval=matched)


def sum_variants_of(ty: SType, sums: SumTypeRegistry) -> tuple[SType, ...] | None:
    """Return all variant types if `ty` is a sum type (or ref/ptr to sum) or `NullableSType`, else None."""

    raw = strip_atomic_st(ty)
    if isinstance(raw, NullableSType):
        return (S_NONE, raw.elem)

    if isinstance(raw, StructSType) and raw.is_sum:
        sinst = sums.lookup_sum(raw.name)
        return tuple(v.ty for v in sinst.variants) if sinst is not None else None

    if isinstance(raw, (RefSType, PtrSType)) and isinstance(raw.elem, StructSType) and raw.elem.is_sum:
        sinst = sums.lookup_sum(raw.elem.name)
        return tuple(v.ty for v in sinst.variants) if sinst is not None else None

    return None


def narrow_variant_lval(
        var_expr: SExpr,
        orig_ty: SType,
        narrowed_ty: SType,
        sp: SourceSpan,
        sums: SumTypeRegistry,
) -> SExpr:
    """Project a narrowed sum/nullable variable to its active variant without copying."""

    raw = strip_atomic_st(orig_ty)

    if isinstance(narrowed_ty, NoneSType):
        return SConst(ty=S_NONE, span=sp, value=0, cval=0)

    if isinstance(raw, NullableSType):
        return SCast(ty=narrowed_ty, span=sp, value=var_expr)

    if isinstance(raw, StructSType) and raw.is_sum:
        sinst = check.not_none(sums.lookup_sum(raw.name))
        vspec = sinst.variant_for(narrowed_ty)
        if vspec is None:
            raise SemaError(f'{sp.fmt()}: internal error: narrowed type {narrowed_ty!r} not in sum {raw.name!r}')
        if vspec.is_unit and isinstance(narrowed_ty, StructSType):
            return SStructInit(ty=narrowed_ty, span=sp, struct_name=narrowed_ty.name, field_inits=())
        return SField(
            ty=narrowed_ty,
            span=sp,
            base=var_expr,
            field=f'_v{vspec.tag}',
            offset=vspec.payload_offset,
            via_ptr=False,
        )

    if isinstance(raw, (RefSType, PtrSType)) and isinstance(raw.elem, StructSType) and raw.elem.is_sum:
        sinst = check.not_none(sums.lookup_sum(raw.elem.name))
        vspec = sinst.variant_for(narrowed_ty)
        if vspec is None:
            raise SemaError(f'{sp.fmt()}: internal error: narrowed type {narrowed_ty!r} not in sum {raw.elem.name!r}')
        if vspec.is_unit and isinstance(narrowed_ty, StructSType):
            return SStructInit(ty=narrowed_ty, span=sp, struct_name=narrowed_ty.name, field_inits=())
        return SField(
            ty=narrowed_ty,
            span=sp,
            base=var_expr,
            field=f'_v{vspec.tag}',
            offset=vspec.payload_offset,
            via_ptr=True,
        )

    return var_expr


def extract_narrowing(
        test: ast.expr,
        scope: FunctionScope,
        sums: SumTypeRegistry,
        type_ann: TypeAnnotationResolver,
) -> tuple[dict[str, tuple[SType, ...]], dict[str, tuple[SType, ...]]]:
    """Return `(then_updates, else_updates)` narrowing maps for `is None`, `isinstance`, `not`, `and`, `or`."""

    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        t_map, f_map = extract_narrowing(test.operand, scope, sums, type_ann)
        return f_map, t_map

    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        merged_t: dict[str, tuple[SType, ...]] = {}
        for v in test.values:
            vt, _ = extract_narrowing(v, scope, sums, type_ann)
            for k, rem in vt.items():
                if k in merged_t:
                    merged_t[k] = tuple(t for t in merged_t[k] if t in rem)
                else:
                    merged_t[k] = rem
        return merged_t, {}

    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
        merged_f: dict[str, tuple[SType, ...]] = {}
        for v in test.values:
            _, vf = extract_narrowing(v, scope, sums, type_ann)
            for k, rem in vf.items():
                if k in merged_f:
                    merged_f[k] = tuple(t for t in merged_f[k] if t in rem)
                else:
                    merged_f[k] = rem
        return {}, merged_f

    # `x is None` / `x is not None`
    if (
        isinstance(test, ast.Compare) and
        len(test.ops) == 1 and
        isinstance(test.ops[0], (ast.Is, ast.IsNot, ast.Eq, ast.NotEq))
    ):
        lhs, rhs = test.left, test.comparators[0]
        var_name: str | None = None
        if isinstance(lhs, ast.Name) and isinstance(rhs, ast.Constant) and rhs.value is None:
            var_name = lhs.id
        elif isinstance(rhs, ast.Name) and isinstance(lhs, ast.Constant) and lhs.value is None:
            var_name = rhs.id

        if var_name is not None and var_name in scope.locals:
            cur_vars = scope.narrowed.get(var_name) or sum_variants_of(scope.locals[var_name], sums)
            if cur_vars is not None:
                is_neg = isinstance(test.ops[0], (ast.IsNot, ast.NotEq))
                none_part = tuple(v for v in cur_vars if v == S_NONE)
                non_none = tuple(v for v in cur_vars if v != S_NONE)
                if is_neg:
                    return {var_name: non_none}, {var_name: none_part}
                return {var_name: none_part}, {var_name: non_none}

    # `isinstance(x, T)` / `isinstance(x, (A, B))`
    if (
        isinstance(test, ast.Call) and
        isinstance(test.func, ast.Name) and
        test.func.id == 'isinstance' and
        len(test.args) == 2 and
        isinstance(test.args[0], ast.Name)
    ):
        var_name = test.args[0].id
        if var_name in scope.locals:
            cur_vars = scope.narrowed.get(var_name) or sum_variants_of(scope.locals[var_name], sums)
            if cur_vars is not None:
                t_node = test.args[1]
                t_elts = t_node.elts if isinstance(t_node, ast.Tuple) else [t_node]
                targets: list[SType] = []
                for te in t_elts:
                    if (
                        (isinstance(te, ast.Constant) and te.value is None) or
                        (isinstance(te, ast.Name) and te.id == 'None')
                    ):
                        targets.append(S_NONE)
                    elif (
                        (sp_spec := type_ann.lookup_struct_spec_expr(te, scope.ns)) is not None and
                        sp_spec.type_params
                    ):
                        for cv in cur_vars:
                            inner_cv = cv.elem if isinstance(cv, (RefSType, PtrSType)) else cv
                            if isinstance(inner_cv, StructSType) and inner_cv.origin_name == sp_spec.name:
                                targets.append(cv)
                    else:
                        targets.append(
                            type_ann.resolve_ann(te, scope.ns, scope.type_env, const_locals=scope.const_locals),
                        )
                pos = tuple(
                    v for v in cur_vars
                    if v in targets or (isinstance(v, (RefSType, PtrSType)) and v.elem in targets)
                )
                neg = tuple(v for v in cur_vars if v not in pos)
                t_out = {var_name: pos} if pos else {}
                f_out = {var_name: neg} if neg else {}
                return t_out, f_out

    return {}, {}
