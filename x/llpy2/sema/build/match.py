"""
Pattern-matching lowering (`MatchBuilder`) for `int`, `IntEnum`, structural sum types (`A | B`, `T | None`),
nullable pointer niches (`Ptr[T] | None`, `Ref[T] | None`), and tagged `@enum`s.

Supports:
- Guards (`case pat if cond:`) across all match forms (guarded arms do not satisfy exhaustiveness)
- OR-patterns (`case A() | B():`, `case Color.RED | Color.GREEN:`, `case 1 | 2:`)
- Positional & keyword `@struct` field destructuring (`case Rect(w, h):`, `case Circle(r=r):`) and `as`-bindings
- `None` singleton matching + remaining-variant capture (`case None: ... case x: ...`)
- Sound by-ref binding (`Ref[V]`/`MutRef[V]`) for affine payloads when matching through `Ref`/`Ptr`
- Exhaustiveness checking for `IntEnum`, structural unions, nullable pointers, and `@enum`s
"""
import ast
import typing as ta

from paal.utils import check

from ...errors import SemaError
from ..astcache import span_of
from ..enums import EnumInstantiator
from ..enums import EnumMatchValidator
from ..enums import InstantiatedEnum
from ..nodes import SCast
from ..nodes import SCmpOp
from ..nodes import SCompare
from ..nodes import SConst
from ..nodes import SEnumMatch
from ..nodes import SEnumMatchArm
from ..nodes import SExpr
from ..nodes import SIf
from ..nodes import SMatch
from ..nodes import SMatchCase
from ..nodes import SourceSpan
from ..nodes import SStmt
from ..nodes import SVarDecl
from ..types import S_BOOL
from ..types import S_NONE
from ..types import NoneSType
from ..types import NullableSType
from ..types import PtrSType
from ..types import RefSType
from ..types import ScalarSType
from ..types import SemaTypeSystem
from ..types import StructSType
from ..types import SType
from ..types import is_affine_st
from ..types import strip_atomic_st
from ..unions import InstantiatedSum
from ..unions import SumTypeRegistry
from ..unions import SumVariantSpec
from .intrinsics import ExprLowering
from .registry import FunctionScope
from .typeann import TypeAnnotationResolver


BuildStmtListFn: ta.TypeAlias = ta.Callable[[ta.Sequence[ast.stmt], FunctionScope], tuple[SStmt, ...]]


##


class MatchBuilder:
    """Builds typed match statements with exhaustiveness, guards, destructuring, and sound ref-bindings."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            enums: EnumInstantiator,
            sums: SumTypeRegistry,
            match_validator: EnumMatchValidator,
            type_ann: TypeAnnotationResolver,
            exprs: ExprLowering,
    ) -> None:
        super().__init__()

        self._types = types
        self._enums = enums
        self._sums = sums
        self._match_validator = match_validator
        self._type_ann = type_ann
        self._exprs = exprs

    def build_match(
            self,
            stmt: ast.Match,
            sp: SourceSpan,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> SStmt:
        subj = self._exprs.build_expr(stmt.subject, scope)
        sty = strip_atomic_st(subj.ty)

        if isinstance(sty, NullableSType):
            return self._build_nullable_match(stmt, subj, sty, sp=sp, scope=scope, build_stmts=build_stmts)

        if isinstance(sty, StructSType) and sty.is_sum:
            return self._build_sum_match(
                stmt, subj, sty, via_ptr=False, subj_is_mut=False, sp=sp, scope=scope, build_stmts=build_stmts,
            )

        if isinstance(sty, (RefSType, PtrSType)) and isinstance(sty.elem, StructSType) and sty.elem.is_sum:
            subj_is_mut = sty.is_mut if isinstance(sty, RefSType) else (not sty.is_const)
            return self._build_sum_match(
                stmt, subj, sty.elem, via_ptr=True, subj_is_mut=subj_is_mut, sp=sp, scope=scope,
                build_stmts=build_stmts,
            )

        if isinstance(sty, StructSType) and sty.is_enum:
            return self._build_enum_match(
                stmt, subj, sty, via_ptr=False, subj_is_mut=False, sp=sp, scope=scope, build_stmts=build_stmts,
            )

        if isinstance(sty, (RefSType, PtrSType)) and isinstance(sty.elem, StructSType) and sty.elem.is_enum:
            subj_is_mut = sty.is_mut if isinstance(sty, RefSType) else (not sty.is_const)
            return self._build_enum_match(
                stmt, subj, sty.elem, via_ptr=True, subj_is_mut=subj_is_mut, sp=sp, scope=scope,
                build_stmts=build_stmts,
            )

        return self._build_int_match(stmt, subj, sty, sp=sp, scope=scope, build_stmts=build_stmts)

    ##
    # 1. Integer & `IntEnum` match (`SMatch`).

    def _build_int_match(
            self,
            stmt: ast.Match,
            subj: SExpr,
            sty: SType,
            *,
            sp: SourceSpan,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> SMatch:
        cases: list[SMatchCase] = []
        default_body: tuple[SStmt, ...] | None = None
        default_binding_name: str | None = None
        covered_unguarded: set[int] = set()
        has_unguarded_default = False

        for case in stmt.cases:
            pat = case.pattern
            case_sp = span_of(pat, scope.filename)

            if isinstance(pat, ast.MatchAs) and pat.pattern is None:
                if case.guard is not None:
                    raise SemaError(f'{case_sp.fmt()}: guarded wildcard `case _ if ...` is not supported in int match')
                bname = pat.name
                saved = scope.locals.get(bname) if bname is not None else None
                if bname is not None:
                    scope.locals[bname] = sty
                try:
                    default_body = build_stmts(case.body, scope)
                    default_binding_name = bname
                finally:
                    if bname is not None:
                        if saved is None:
                            scope.locals.pop(bname, None)
                        else:
                            scope.locals[bname] = saved
                has_unguarded_default = True
                continue

            vals = tuple(self._extract_match_ints(pat, scope))
            guard = self._exprs.build_expr(case.guard, scope) if case.guard is not None else None
            body = build_stmts(case.body, scope)
            cases.append(SMatchCase(values=vals, body=body, guard=guard))
            if guard is None:
                covered_unguarded.update(vals)

        if isinstance(sty, ScalarSType) and sty.enum_members and not has_unguarded_default:
            missing = [mname for mname, mval in sty.enum_members if mval not in covered_unguarded]
            if missing:
                mstr = ', '.join(f'{sty.name}.{m}' for m in missing)
                raise SemaError(f'{sp.fmt()}: non-exhaustive match on IntEnum {sty.name!r}; missing: {mstr}')

        return SMatch(
            span=sp,
            subject=subj,
            cases=tuple(cases),
            default_body=default_body,
            default_binding_name=default_binding_name,
        )

    def _extract_match_ints(self, pat: ast.pattern, scope: FunctionScope) -> list[int]:
        if isinstance(pat, ast.MatchValue):
            return [self._type_ann.eval_const_int(pat.value, scope.ns, const_locals=scope.const_locals)]

        if isinstance(pat, ast.MatchSingleton) and isinstance(pat.value, bool):
            return [1 if pat.value else 0]

        if isinstance(pat, ast.MatchOr):
            out: list[int] = []
            for p in pat.patterns:
                out.extend(self._extract_match_ints(p, scope))
            return out

        raise SemaError(f'unsupported match pattern in llpy2: {type(pat).__name__}')

    ##
    # 2. Nullable pointer-niche match (`Ptr[T] | None`, `Ref[T] | None`).

    def _build_nullable_match(
            self,
            stmt: ast.Match,
            subj: SExpr,
            nty: NullableSType,
            *,
            sp: SourceSpan,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> SStmt:
        none_body: tuple[SStmt, ...] | None = None
        some_body: tuple[SStmt, ...] | None = None
        some_var: str | None = None

        for case in stmt.cases:
            pat = case.pattern
            case_sp = span_of(pat, scope.filename)
            if case.guard is not None:
                raise SemaError(f'{case_sp.fmt()}: guards are not yet supported on nullable pointer match')

            if isinstance(pat, ast.MatchSingleton) and pat.value is None:
                none_body = build_stmts(case.body, scope)
                continue

            if isinstance(pat, ast.MatchAs) and pat.pattern is None:
                bname = pat.name
                saved = scope.locals.get(bname) if bname is not None else None
                if bname is not None:
                    scope.locals[bname] = nty.elem
                try:
                    body = build_stmts(case.body, scope)
                finally:
                    if bname is not None:
                        if saved is None:
                            scope.locals.pop(bname, None)
                        else:
                            scope.locals[bname] = saved
                if none_body is None and some_body is None:
                    # Wildcard matched first covers both.
                    none_body = body
                    some_body = body
                    some_var = bname
                else:
                    some_body = body
                    some_var = bname
                continue

            raise SemaError(f'{case_sp.fmt()}: unsupported nullable pointer match pattern {type(pat).__name__}')

        if none_body is None or some_body is None:
            raise SemaError(f'{sp.fmt()}: non-exhaustive match on nullable type {nty!r}')

        is_null = SCompare(
            ty=S_BOOL,
            span=sp,
            ops=(SCmpOp.EQ,),
            operands=(subj, SConst(ty=nty, span=sp, value=0, cval=0)),
            common_tys=(nty,),
        )
        if some_var is not None:
            bind_decl = SVarDecl(
                span=sp,
                name=some_var,
                ty=nty.elem,
                init=SCast(ty=nty.elem, span=sp, value=subj),
            )
            some_body = (bind_decl, *some_body)

        return SIf(span=sp, cond=is_null, body=none_body, orelse=some_body)

    ##
    # 3. Structural sum-type match (`A | B`, `T | None`).

    def _build_sum_match(
            self,
            stmt: ast.Match,
            subj: SExpr,
            sum_st: StructSType,
            *,
            via_ptr: bool,
            subj_is_mut: bool,
            sp: SourceSpan,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> SEnumMatch:
        sinst = self._sums.lookup_sum(sum_st.name)
        if sinst is None:
            raise SemaError(f'{sp.fmt()}: sum type metadata not found for {sum_st.name!r}')

        arms: list[SEnumMatchArm] = []
        covered_tags: set[int] = set()
        default_body: tuple[SStmt, ...] | None = None
        has_unguarded_default = False

        for case in stmt.cases:
            pat = case.pattern
            case_sp = span_of(pat, scope.filename)

            # `case _:` wildcard
            if isinstance(pat, ast.MatchAs) and pat.pattern is None and pat.name is None:
                if case.guard is not None:
                    raise SemaError(f'{case_sp.fmt()}: guarded wildcard `case _ if ...` is not supported')
                default_body = build_stmts(case.body, scope)
                has_unguarded_default = True
                continue

            # `case x:` capture of the single remaining uncovered variant (e.g. `match opt: case None: ... case x: ...`)
            if isinstance(pat, ast.MatchAs) and pat.pattern is None and pat.name is not None:
                rem = [v for v in sinst.variants if v.tag not in covered_tags]
                if len(rem) != 1:
                    raise SemaError(
                        f'{case_sp.fmt()}: bare capture `case {pat.name}:` on sum type {sinst.name!r} is only '
                        f'valid when exactly 1 variant remains uncovered (remaining: {len(rem)})',
                    )
                vspec = rem[0]
                arm = self._build_sum_single_binding_arm(
                    vspec=vspec,
                    bname=pat.name,
                    guard_node=case.guard,
                    body_nodes=case.body,
                    via_ptr=via_ptr,
                    subj_is_mut=subj_is_mut,
                    scope=scope,
                    build_stmts=build_stmts,
                )
                arms.append(arm)
                if arm.guard is None:
                    covered_tags.add(vspec.tag)
                continue

            # `case None:`
            if isinstance(pat, ast.MatchSingleton) and pat.value is None:
                none_vspec = sinst.variant_for(S_NONE)
                if none_vspec is None:
                    raise SemaError(f'{case_sp.fmt()}: `None` is not a variant of sum type {sinst.name!r}')
                guard = self._exprs.build_expr(case.guard, scope) if case.guard is not None else None
                body = build_stmts(case.body, scope)
                arms.append(SEnumMatchArm(
                    variant_name='None',
                    tag=none_vspec.tag,
                    binding_name=None,
                    binding_ty=None,
                    payload_offset=0,
                    body=body,
                    guard=guard,
                ))
                if guard is None:
                    covered_tags.add(none_vspec.tag)
                continue

            # `case Point() | Circle():` OR-pattern (non-binding variants)
            if isinstance(pat, ast.MatchOr):
                tags: list[int] = []
                names: list[str] = []
                for subp in pat.patterns:
                    vs = self._resolve_sum_or_subpattern(subp, sinst, case_sp, scope)
                    tags.append(vs.tag)
                    names.append(f'v{vs.tag}')
                guard = self._exprs.build_expr(case.guard, scope) if case.guard is not None else None
                body = build_stmts(case.body, scope)
                arms.append(SEnumMatchArm(
                    variant_name='_or_'.join(names),
                    tag=tags[0],
                    extra_tags=tuple(tags[1:]),
                    binding_name=None,
                    binding_ty=None,
                    payload_offset=0,
                    body=body,
                    guard=guard,
                ))
                if guard is None:
                    covered_tags.update(tags)
                continue

            # `case Circle(r) as c:` or `case Circle() as c:`
            as_name: str | None = None
            inner_pat: ast.pattern = pat
            if isinstance(pat, ast.MatchAs) and pat.pattern is not None:
                as_name = pat.name
                inner_pat = pat.pattern

            if isinstance(inner_pat, ast.MatchClass):
                arm = self._build_sum_class_arm(
                    pat=inner_pat,
                    as_name=as_name,
                    guard_node=case.guard,
                    body_nodes=case.body,
                    sinst=sinst,
                    via_ptr=via_ptr,
                    subj_is_mut=subj_is_mut,
                    case_sp=case_sp,
                    scope=scope,
                    build_stmts=build_stmts,
                )
                arms.append(arm)
                if arm.guard is None:
                    covered_tags.add(arm.tag)
                continue

            raise SemaError(f'{case_sp.fmt()}: unsupported sum match pattern {type(pat).__name__}')

        if not has_unguarded_default:
            missing = [v for v in sinst.variants if v.tag not in covered_tags]
            if missing:
                mstr = ', '.join(repr(v.ty) for v in missing)
                raise SemaError(
                    f'{sp.fmt()}: non-exhaustive match on sum type {sinst.name!r}; missing variant(s): {mstr}',
                )

        return SEnumMatch(
            span=sp,
            subject=subj,
            enum_ty=sum_st,
            via_ptr=via_ptr,
            arms=tuple(arms),
            default_body=default_body,
        )

    def _resolve_sum_class_variant(
            self,
            cls_node: ast.expr,
            sinst: InstantiatedSum,
            sp: SourceSpan,
            scope: FunctionScope,
    ) -> SumVariantSpec:
        # Support unsubscripted generic class patterns (e.g. `case Vec() as vr:` on `Vec[u64] | None`),
        # since Python grammar forbids subscripted class names in `match` class patterns.
        if (sp_spec := self._type_ann.lookup_struct_spec_expr(cls_node, scope.ns)) is not None and sp_spec.type_params:
            matches = [
                v for v in sinst.variants
                if isinstance(v.ty, StructSType) and v.ty.origin_name == sp_spec.name
            ]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                raise SemaError(
                    f'{sp.fmt()}: ambiguous generic pattern {sp_spec.name!r} matching multiple variants '
                    f'in {sinst.name!r}',
                )
            raise SemaError(f'{sp.fmt()}: generic type {sp_spec.name!r} is not a variant of sum type {sinst.name!r}')

        vty = self._type_ann.resolve_ann(cls_node, scope.ns, scope.type_env, const_locals=scope.const_locals)
        vspec = sinst.variant_for(vty)
        if vspec is None:
            raise SemaError(f'{sp.fmt()}: type {vty!r} is not a variant of sum type {sinst.name!r}')
        return vspec

    def _resolve_sum_or_subpattern(
            self,
            pat: ast.pattern,
            sinst: InstantiatedSum,
            sp: SourceSpan,
            scope: FunctionScope,
    ) -> SumVariantSpec:
        if isinstance(pat, ast.MatchSingleton) and pat.value is None:
            vs = sinst.variant_for(S_NONE)
            if vs is None:
                raise SemaError(f'{sp.fmt()}: `None` is not a variant of sum type {sinst.name!r}')
            return vs

        if isinstance(pat, ast.MatchClass):
            if pat.patterns or pat.kwd_patterns:
                raise SemaError(f'{sp.fmt()}: OR-pattern branches cannot bind sub-patterns')
            return self._resolve_sum_class_variant(pat.cls, sinst, sp, scope)

        raise SemaError(f'{sp.fmt()}: unsupported OR-pattern branch {type(pat).__name__}')

    def _build_sum_single_binding_arm(
            self,
            *,
            vspec: SumVariantSpec,
            bname: str | None,
            guard_node: ast.expr | None,
            body_nodes: list[ast.stmt],
            via_ptr: bool,
            subj_is_mut: bool,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> SEnumMatchArm:
        by_ref = False
        bty: SType | None = None
        if bname is not None and not isinstance(vspec.ty, NoneSType):
            if via_ptr and is_affine_st(vspec.ty, self._types.field_stypes_of):
                by_ref = True
                bty = RefSType(vspec.ty, is_mut=subj_is_mut)
            else:
                bty = vspec.ty

        saved = scope.locals.get(bname) if bname is not None else None
        if bname is not None and bty is not None:
            scope.locals[bname] = bty
        try:
            guard = self._exprs.build_expr(guard_node, scope) if guard_node is not None else None
            body = build_stmts(body_nodes, scope)
        finally:
            if bname is not None:
                if saved is None:
                    scope.locals.pop(bname, None)
                else:
                    scope.locals[bname] = saved

        return SEnumMatchArm(
            variant_name=f'v{vspec.tag}',
            tag=vspec.tag,
            binding_name=bname if bty is not None else None,
            binding_ty=bty,
            payload_offset=vspec.payload_offset,
            body=body,
            guard=guard,
            by_ref=by_ref,
        )

    def _build_sum_class_arm(
            self,
            *,
            pat: ast.MatchClass,
            as_name: str | None,
            guard_node: ast.expr | None,
            body_nodes: list[ast.stmt],
            sinst: InstantiatedSum,
            via_ptr: bool,
            subj_is_mut: bool,
            case_sp: SourceSpan,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> SEnumMatchArm:
        vspec = self._resolve_sum_class_variant(pat.cls, sinst, case_sp, scope)
        vty = vspec.ty

        sub_bindings: list[tuple[str, SType, int]] = []
        binding_name: str | None = None
        binding_ty: SType | None = None
        by_ref = False

        if as_name is not None and not isinstance(vspec.ty, NoneSType):
            binding_name = as_name
            if via_ptr and is_affine_st(vspec.ty, self._types.field_stypes_of):
                by_ref = True
                binding_ty = RefSType(vspec.ty, is_mut=subj_is_mut)
            else:
                binding_ty = vspec.ty

        if pat.patterns or pat.kwd_patterns:
            if isinstance(vty, StructSType):
                inst = self._types.get_instantiated(vty.name)
                if inst is None:
                    raise SemaError(f'{case_sp.fmt()}: cannot destructure non-instantiated struct {vty.name!r}')
                if len(pat.patterns) > len(inst.fields):
                    raise SemaError(
                        f'{case_sp.fmt()}: pattern for {vty.name} has {len(pat.patterns)} positional fields, '
                        f'expected at most {len(inst.fields)}',
                    )
                for idx, subp in enumerate(pat.patterns):
                    if not (isinstance(subp, ast.MatchAs) and subp.pattern is None):
                        raise SemaError(f'{case_sp.fmt()}: struct destructure subpattern must be a name or `_`')
                    if subp.name is not None:
                        _, foff, fty = inst.fields[idx]
                        sub_bindings.append((subp.name, fty, vspec.payload_offset + foff))

                fields_map = {fn_: (foff, fty) for fn_, foff, fty in inst.fields}
                for kattr, subp in zip(pat.kwd_attrs, pat.kwd_patterns):
                    if kattr not in fields_map:
                        raise SemaError(f'{case_sp.fmt()}: struct {vty.name!r} has no field {kattr!r}')
                    if not (isinstance(subp, ast.MatchAs) and subp.pattern is None):
                        raise SemaError(f'{case_sp.fmt()}: struct destructure subpattern must be a name or `_`')
                    if subp.name is not None:
                        foff, fty = fields_map[kattr]
                        sub_bindings.append((subp.name, fty, vspec.payload_offset + foff))
            else:
                if len(pat.patterns) != 1 or pat.kwd_patterns:
                    raise SemaError(f'{case_sp.fmt()}: scalar variant pattern expects 1 positional binding')
                subp = pat.patterns[0]
                if not (isinstance(subp, ast.MatchAs) and subp.pattern is None):
                    raise SemaError(f'{case_sp.fmt()}: scalar variant pattern must be a name or `_`')
                if subp.name is not None:
                    binding_name = subp.name
                    binding_ty = vty

        saved: dict[str, SType | None] = {}
        if binding_name is not None and binding_ty is not None:
            saved[binding_name] = scope.locals.get(binding_name)
            scope.locals[binding_name] = binding_ty
        for sname, sty_, _ in sub_bindings:
            saved.setdefault(sname, scope.locals.get(sname))
            scope.locals[sname] = sty_

        try:
            guard = self._exprs.build_expr(guard_node, scope) if guard_node is not None else None
            body = build_stmts(body_nodes, scope)
        finally:
            for k, prev in saved.items():
                if prev is None:
                    scope.locals.pop(k, None)
                else:
                    scope.locals[k] = prev

        return SEnumMatchArm(
            variant_name=vty.name if isinstance(vty, (StructSType, ScalarSType)) else f'v{vspec.tag}',
            tag=vspec.tag,
            binding_name=binding_name,
            binding_ty=binding_ty,
            payload_offset=vspec.payload_offset,
            body=body,
            guard=guard,
            by_ref=by_ref,
            sub_bindings=tuple(sub_bindings),
        )

    ##
    # 4. Nominal `@enum` match (`SEnumMatch`).

    def _build_enum_match(
            self,
            stmt: ast.Match,
            subj: SExpr,
            enum_st: StructSType,
            *,
            via_ptr: bool,
            subj_is_mut: bool,
            sp: SourceSpan,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> SEnumMatch:
        einst = self._enums.lookup_enum(enum_st.name)
        if einst is None:
            raise SemaError(f'{sp.fmt()}: enum metadata not found for {enum_st.name!r}')

        arms: list[SEnumMatchArm] = []
        seen_variants: list[str] = []
        default_body: tuple[SStmt, ...] | None = None
        has_unguarded_default = False

        for case in stmt.cases:
            pat = case.pattern
            case_sp = span_of(pat, scope.filename)

            if isinstance(pat, ast.MatchAs) and pat.pattern is None and pat.name is None:
                if case.guard is not None:
                    raise SemaError(f'{case_sp.fmt()}: guarded wildcard `case _ if ...` is not supported')
                default_body = build_stmts(case.body, scope)
                has_unguarded_default = True
                continue

            if isinstance(pat, ast.MatchOr):
                arm, vnames = self._build_enum_or_arm(pat, case.guard, case.body, einst, case_sp, scope, build_stmts)
                if arm.guard is None:
                    seen_variants.extend(vnames)
                arms.append(arm)
                continue

            if isinstance(pat, ast.MatchValue) and isinstance(pat.value, ast.Attribute):
                arm = self._build_enum_unit_arm(pat.value, case.guard, case.body, einst, case_sp, scope, build_stmts)
                if arm.guard is None:
                    seen_variants.append(arm.variant_name)
                arms.append(arm)
                continue

            if isinstance(pat, ast.MatchClass) and isinstance(pat.cls, ast.Attribute):
                arm = self._build_enum_class_arm(
                    pat,
                    case.guard,
                    case.body,
                    einst,
                    via_ptr=via_ptr,
                    subj_is_mut=subj_is_mut,
                    case_sp=case_sp,
                    scope=scope,
                    build_stmts=build_stmts,
                )
                if arm.guard is None:
                    seen_variants.append(arm.variant_name)
                arms.append(arm)
                continue

            raise SemaError(
                f'{case_sp.fmt()}: unsupported enum match pattern {type(pat).__name__}; '
                f'expected `{einst.spec.name}.VARIANT(...)` or `_`',
            )

        self._match_validator.validate(
            enum_inst=einst,
            seen_variants=seen_variants,
            has_wildcard=has_unguarded_default,
            span=sp,
        )

        return SEnumMatch(
            span=sp,
            subject=subj,
            enum_ty=enum_st,
            via_ptr=via_ptr,
            arms=tuple(arms),
            default_body=default_body,
        )

    def _build_enum_or_arm(
            self,
            pat: ast.MatchOr,
            guard_node: ast.expr | None,
            body_nodes: list[ast.stmt],
            einst: InstantiatedEnum,
            case_sp: SourceSpan,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> tuple[SEnumMatchArm, list[str]]:
        tags: list[int] = []
        vnames: list[str] = []
        for subp in pat.patterns:
            if isinstance(subp, ast.MatchValue) and isinstance(subp.value, ast.Attribute):
                vname = self._validate_enum_pattern_head(subp.value, einst, case_sp, scope)
                vspec = einst.variant_by_name(vname)
                if vspec is None or not vspec.is_unit:
                    raise SemaError(f'{case_sp.fmt()}: invalid unit variant {vname!r} in OR-pattern')
                tags.append(vspec.tag)
                vnames.append(vname)
            elif isinstance(subp, ast.MatchClass) and isinstance(subp.cls, ast.Attribute):
                vname = self._validate_enum_pattern_head(subp.cls, einst, case_sp, scope)
                vspec = einst.variant_by_name(vname)
                if vspec is None:
                    raise SemaError(f'{case_sp.fmt()}: enum {einst.spec.name!r} has no variant {vname!r}')
                if subp.kwd_patterns or any(
                    not (isinstance(sp_, ast.MatchAs) and sp_.pattern is None and sp_.name is None)
                    for sp_ in subp.patterns
                ):
                    raise SemaError(f'{case_sp.fmt()}: OR-pattern branches cannot bind payload variables')
                tags.append(vspec.tag)
                vnames.append(vname)
            else:
                raise SemaError(f'{case_sp.fmt()}: unsupported OR-pattern branch {type(subp).__name__}')

        guard = self._exprs.build_expr(guard_node, scope) if guard_node is not None else None
        body = build_stmts(body_nodes, scope)
        arm = SEnumMatchArm(
            variant_name=vnames[0],
            tag=tags[0],
            extra_tags=tuple(tags[1:]),
            binding_name=None,
            binding_ty=None,
            payload_offset=0,
            body=body,
            guard=guard,
        )
        return arm, vnames

    def _build_enum_unit_arm(
            self,
            attr: ast.Attribute,
            guard_node: ast.expr | None,
            body_nodes: list[ast.stmt],
            einst: InstantiatedEnum,
            case_sp: SourceSpan,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> SEnumMatchArm:
        vname = self._validate_enum_pattern_head(attr, einst, case_sp, scope)
        vspec = einst.variant_by_name(vname)
        if vspec is None:
            raise SemaError(f'{case_sp.fmt()}: enum {einst.spec.name!r} has no variant {vname!r}')

        if not vspec.is_unit:
            raise SemaError(
                f'{case_sp.fmt()}: payload variant {einst.spec.name}.{vname} must be matched with '
                f'`case {einst.spec.name}.{vname}(val):` or `case {einst.spec.name}.{vname}(_):`',
            )

        guard = self._exprs.build_expr(guard_node, scope) if guard_node is not None else None
        body = build_stmts(body_nodes, scope)
        return SEnumMatchArm(
            variant_name=vname,
            tag=vspec.tag,
            binding_name=None,
            binding_ty=None,
            payload_offset=0,
            body=body,
            guard=guard,
        )

    def _build_enum_class_arm(
            self,
            pat: ast.MatchClass,
            guard_node: ast.expr | None,
            body_nodes: list[ast.stmt],
            einst: InstantiatedEnum,
            *,
            via_ptr: bool,
            subj_is_mut: bool,
            case_sp: SourceSpan,
            scope: FunctionScope,
            build_stmts: BuildStmtListFn,
    ) -> SEnumMatchArm:
        cls_attr = check.isinstance(pat.cls, ast.Attribute)
        vname = self._validate_enum_pattern_head(cls_attr, einst, case_sp, scope)
        vspec = einst.variant_by_name(vname)
        if vspec is None:
            raise SemaError(f'{case_sp.fmt()}: enum {einst.spec.name!r} has no variant {vname!r}')

        if vspec.is_unit:
            if pat.patterns or pat.kwd_patterns:
                raise SemaError(
                    f'{case_sp.fmt()}: unit variant {einst.spec.name}.{vname}() takes no payload patterns',
                )
            guard = self._exprs.build_expr(guard_node, scope) if guard_node is not None else None
            body = build_stmts(body_nodes, scope)
            return SEnumMatchArm(
                variant_name=vname,
                tag=vspec.tag,
                binding_name=None,
                binding_ty=None,
                payload_offset=0,
                body=body,
                guard=guard,
            )

        if len(pat.patterns) != 1 or pat.kwd_patterns:
            raise SemaError(
                f'{case_sp.fmt()}: variant {einst.spec.name}.{vname}(val) expects exactly 1 payload pattern',
            )

        subpat = pat.patterns[0]
        if not (isinstance(subpat, ast.MatchAs) and subpat.pattern is None):
            raise SemaError(
                f'{case_sp.fmt()}: enum payload pattern must be a variable name or `_`',
            )

        bname = subpat.name
        raw_bty = check.not_none(vspec.payload_ty)
        by_ref = bool(
            bname is not None and
            via_ptr and
            is_affine_st(raw_bty, self._types.field_stypes_of),
        )
        bty: SType = RefSType(raw_bty, is_mut=subj_is_mut) if by_ref else raw_bty

        saved_local = scope.locals.get(bname) if bname is not None else None
        if bname is not None:
            scope.locals[bname] = bty

        try:
            guard = self._exprs.build_expr(guard_node, scope) if guard_node is not None else None
            body = build_stmts(body_nodes, scope)
        finally:
            if bname is not None:
                if saved_local is None:
                    scope.locals.pop(bname, None)
                else:
                    scope.locals[bname] = saved_local

        return SEnumMatchArm(
            variant_name=vname,
            tag=vspec.tag,
            binding_name=bname,
            binding_ty=bty if bname is not None else None,
            payload_offset=vspec.payload_offset,
            body=body,
            guard=guard,
            by_ref=by_ref,
        )

    def _validate_enum_pattern_head(
            self,
            attr: ast.Attribute,
            einst: InstantiatedEnum,
            sp: SourceSpan,
            scope: FunctionScope,
    ) -> str:
        esp = self._type_ann.lookup_enum_spec_expr(attr.value, scope.ns)
        if esp is not None and esp.name != einst.spec.name:
            raise SemaError(
                f'{sp.fmt()}: match pattern refers to enum {esp.name!r}, expected {einst.spec.name!r}',
            )

        if esp is None and isinstance(attr.value, ast.Name) and attr.value.id != einst.spec.name:
            raise SemaError(
                f'{sp.fmt()}: match pattern refers to {attr.value.id!r}, expected enum {einst.spec.name!r}',
            )

        return attr.attr
