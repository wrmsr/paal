"""
Statement and control-flow lowering (`StmtBuilder`) for `x.llpy2.sema.build`.
"""
import ast
import typing as ta

from paal.utils import check

from ...decls import GlobalVar
from ...errors import SemaError
from ..astcache import span_of
from ..enums import EnumInstantiator
from ..enums import EnumMatchValidator
from ..enums import InstantiatedEnum
from ..nodes import SAssign
from ..nodes import SAugAssign
from ..nodes import SBinOpKind
from ..nodes import SBreak
from ..nodes import SConst
from ..nodes import SContinue
from ..nodes import SDrop
from ..nodes import SEnumMatch
from ..nodes import SEnumMatchArm
from ..nodes import SExpr
from ..nodes import SExprStmt
from ..nodes import SForRange
from ..nodes import SIf
from ..nodes import SMatch
from ..nodes import SMatchCase
from ..nodes import SourceSpan
from ..nodes import SReturn
from ..nodes import SStmt
from ..nodes import SVarDecl
from ..nodes import SWhile
from ..nodes import SWith
from ..nodes import SWithItem
from ..types import S_I64
from ..types import PtrSType
from ..types import RefSType
from ..types import SemaTypeSystem
from ..types import SFuncSig
from ..types import StructSType
from ..types import SType
from ..types import VoidSType
from ..types import decay_st
from ..types import is_int_st
from ..types import strip_atomic_st
from .exprs import binop_kind
from .intrinsics import ExprLowering
from .registry import FunctionScope
from .registry import ModuleRegistry
from .typeann import TypeAnnotationResolver


##


class StmtBuilder:
    """Lowers Python AST statements into typed `SStmt` nodes with `spec=` pruning and exhaustive enum `match`."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            enums: EnumInstantiator,
            match_validator: EnumMatchValidator,
            registry: ModuleRegistry,
            type_ann: TypeAnnotationResolver,
            exprs: ExprLowering,
    ) -> None:
        super().__init__()

        self._types = types
        self._enums = enums
        self._match_validator = match_validator
        self._registry = registry
        self._type_ann = type_ann
        self._exprs = exprs

    def build_stmt_list(self, stmts: ta.Sequence[ast.stmt], scope: FunctionScope) -> tuple[SStmt, ...]:
        out: list[SStmt] = []
        for stmt in stmts:
            out.extend(self.build_stmt(stmt, scope))
        return tuple(out)

    def build_stmt(self, stmt: ast.stmt, scope: FunctionScope) -> tuple[SStmt, ...]:
        sp = span_of(stmt, scope.filename)

        if isinstance(stmt, (ast.Pass, ast.Global, ast.Delete)):
            return ()

        if isinstance(stmt, ast.Expr):
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                return ()
            if (
                isinstance(stmt.value, ast.Call) and
                isinstance(stmt.value.func, ast.Name) and
                stmt.value.func.id == 'drop'
            ):
                return (self._build_drop_stmt(stmt.value, sp, scope),)
            return (SExprStmt(span=sp, expr=self._exprs.build_expr(stmt.value, scope)),)

        if isinstance(stmt, ast.AnnAssign):
            return (self._build_ann_assign(stmt, sp, scope),)

        if isinstance(stmt, ast.Assign):
            return (self._build_assign(stmt, sp, scope),)

        if isinstance(stmt, ast.AugAssign):
            return (self._build_aug_assign(stmt, sp, scope),)

        if isinstance(stmt, ast.Return):
            return (self._build_return(stmt, sp, scope),)

        if isinstance(stmt, ast.If):
            return self._build_if(stmt, sp, scope)

        if isinstance(stmt, ast.While):
            cond = self._exprs.build_expr(stmt.test, scope)
            body = self.build_stmt_list(stmt.body, scope)
            return (SWhile(span=sp, cond=cond, body=body),)

        if isinstance(stmt, ast.For):
            return (self._build_for(stmt, sp, scope),)

        if isinstance(stmt, ast.Match):
            return (self._build_match(stmt, sp, scope),)

        if isinstance(stmt, ast.With):
            return (self._build_with(stmt, sp, scope),)

        if isinstance(stmt, ast.Break):
            return (SBreak(span=sp),)

        if isinstance(stmt, ast.Continue):
            return (SContinue(span=sp),)

        raise SemaError(f'{sp.fmt()}: unsupported Python statement in llpy2: {type(stmt).__name__}')

    def _build_drop_stmt(self, call: ast.Call, sp: SourceSpan, scope: FunctionScope) -> SDrop:
        if len(call.args) != 1 or not isinstance(call.args[0], ast.Name):
            raise SemaError(f'{sp.fmt()}: drop() expects a local variable name')

        vname = call.args[0].id
        if vname not in scope.locals:
            raise SemaError(f'{sp.fmt()}: drop() of undeclared variable {vname!r}')

        vty = scope.locals[vname]
        exit_fn: str | None = None
        exit_sig: SFuncSig | None = None

        target_st = vty.elem if isinstance(vty, RefSType) else vty
        if isinstance(target_st, StructSType):
            exit_sym = f'{target_st.name}____exit__'
            if exit_sym in self._registry.fn_sigs:
                exit_fn = exit_sym
                exit_sig = self._registry.fn_sigs[exit_sym].sig

        return SDrop(span=sp, var_name=vname, ty=vty, exit_fn=exit_fn, exit_sig=exit_sig)

    def _build_ann_assign(self, stmt: ast.AnnAssign, sp: SourceSpan, scope: FunctionScope) -> SVarDecl:
        if not isinstance(stmt.target, ast.Name):
            raise SemaError(f'{sp.fmt()}: annotated assignment target must be a variable name')

        vname = stmt.target.id
        ty = self._type_ann.resolve_ann(
            stmt.annotation,
            scope.ns,
            scope.type_env,
            const_locals=scope.const_locals,
        )
        scope.locals[vname] = ty
        scope.const_locals.pop(vname, None)

        init_expr = self._exprs.build_expr(stmt.value, scope) if stmt.value is not None else None
        return SVarDecl(span=sp, name=vname, ty=ty, init=init_expr)

    def _build_assign(self, stmt: ast.Assign, sp: SourceSpan, scope: FunctionScope) -> SStmt:
        if len(stmt.targets) != 1:
            raise SemaError(f'{sp.fmt()}: chained assignment is not supported in llpy2')

        tgt = stmt.targets[0]
        val = self._exprs.build_expr(stmt.value, scope)

        if isinstance(tgt, ast.Name) and tgt.id not in scope.locals and tgt.id not in self._registry.globals_map:
            obj = scope.ns.get(tgt.id)
            if not isinstance(obj, GlobalVar):
                scope.locals[tgt.id] = val.ty
                scope.const_locals.pop(tgt.id, None)
                return SVarDecl(span=sp, name=tgt.id, ty=val.ty, init=val)

        lval = self._exprs.build_lval(tgt, scope)
        scope.note_mutation(lval)
        return SAssign(span=sp, target=lval, value=val)

    def _build_aug_assign(self, stmt: ast.AugAssign, sp: SourceSpan, scope: FunctionScope) -> SAugAssign:
        lval = self._exprs.build_lval(stmt.target, scope)
        scope.note_mutation(lval)
        rhs = self._exprs.build_expr(stmt.value, scope)
        op = binop_kind(stmt.op)

        lty = decay_st(lval.ty)
        rty = decay_st(rhs.ty)
        ptr_stride = 0

        if isinstance(lty, PtrSType) and op in (SBinOpKind.ADD, SBinOpKind.SUB) and is_int_st(rty):
            ptr_stride = 1 if isinstance(lty.elem, VoidSType) else self._types.size_of(lty.elem)
            common_ty: SType = lty
        else:
            common_ty = self._types.common_arith_type(lty, rty)

        return SAugAssign(
            span=sp,
            target=lval,
            op=op,
            value=rhs,
            common_ty=common_ty,
            ptr_stride=ptr_stride,
        )

    def _build_return(self, stmt: ast.Return, sp: SourceSpan, scope: FunctionScope) -> SReturn:
        if stmt.value is None or isinstance(scope.ret_ty, VoidSType):
            if stmt.value is not None:
                return SReturn(span=sp, value=self._exprs.build_expr(stmt.value, scope))
            return SReturn(span=sp, value=None)

        return SReturn(span=sp, value=self._exprs.build_expr(stmt.value, scope))

    def _build_if(self, stmt: ast.If, sp: SourceSpan, scope: FunctionScope) -> tuple[SStmt, ...]:
        hint: ta.Literal['likely', 'unlikely'] | None = None
        test_node = stmt.test

        if (
            isinstance(test_node, ast.Call) and
            isinstance(test_node.func, ast.Name) and
            test_node.func.id in ('likely', 'unlikely') and
            len(test_node.args) == 1
        ):
            hint = 'likely' if test_node.func.id == 'likely' else 'unlikely'
            test_node = test_node.args[0]

        cond = self._exprs.build_expr(test_node, scope)

        if cond.cval is not None:
            chosen = stmt.body if bool(cond.cval) else stmt.orelse
            return self.build_stmt_list(chosen, scope)

        body = self.build_stmt_list(stmt.body, scope)
        orelse = self.build_stmt_list(stmt.orelse, scope) if stmt.orelse else ()
        return (SIf(span=sp, cond=cond, body=body, orelse=orelse, hint=hint),)

    def _build_for(self, stmt: ast.For, sp: SourceSpan, scope: FunctionScope) -> SForRange:
        if not (
            isinstance(stmt.target, ast.Name) and
            isinstance(stmt.iter, ast.Call) and
            isinstance(stmt.iter.func, ast.Name) and
            stmt.iter.func.id == 'range'
        ):
            raise SemaError(f'{sp.fmt()}: llpy2 `for` supports `for i in range(...)`')

        rargs = stmt.iter.args
        start: SExpr
        stop: SExpr
        step: SExpr

        if len(rargs) == 1:
            start = SConst(ty=S_I64, span=sp, value=0, cval=0)
            stop = self._exprs.build_expr(rargs[0], scope)
            step = SConst(ty=S_I64, span=sp, value=1, cval=1)
        elif len(rargs) == 2:
            start = self._exprs.build_expr(rargs[0], scope)
            stop = self._exprs.build_expr(rargs[1], scope)
            step = SConst(ty=S_I64, span=sp, value=1, cval=1)
        elif len(rargs) == 3:
            start = self._exprs.build_expr(rargs[0], scope)
            stop = self._exprs.build_expr(rargs[1], scope)
            step = self._exprs.build_expr(rargs[2], scope)
        else:
            raise SemaError(f'{sp.fmt()}: range() expects 1 to 3 arguments')

        iname = stmt.target.id
        var_is_new = iname not in scope.locals
        var_ty = scope.locals[iname] if not var_is_new else S_I64
        if var_is_new:
            scope.locals[iname] = var_ty

        step_neg = isinstance(step.cval, int) and step.cval < 0
        body = self.build_stmt_list(stmt.body, scope)
        return SForRange(
            span=sp,
            var_name=iname,
            var_ty=var_ty,
            var_is_new=var_is_new,
            start=start,
            stop=stop,
            step=step,
            step_negative=step_neg,
            body=body,
        )

    def _build_match(self, stmt: ast.Match, sp: SourceSpan, scope: FunctionScope) -> SStmt:
        subj = self._exprs.build_expr(stmt.subject, scope)
        sty = strip_atomic_st(subj.ty)

        if isinstance(sty, StructSType) and sty.is_enum:
            return self._build_enum_match(stmt, subj, sty, via_ptr=False, sp=sp, scope=scope)

        if isinstance(sty, (RefSType, PtrSType)) and isinstance(sty.elem, StructSType) and sty.elem.is_enum:
            return self._build_enum_match(stmt, subj, sty.elem, via_ptr=True, sp=sp, scope=scope)

        cases: list[SMatchCase] = []
        default_body: tuple[SStmt, ...] | None = None

        for case in stmt.cases:
            pat = case.pattern
            body = self.build_stmt_list(case.body, scope)
            if isinstance(pat, ast.MatchAs) and pat.pattern is None:
                default_body = body
            else:
                vals = tuple(self._extract_match_ints(pat, scope))
                cases.append(SMatchCase(values=vals, body=body))

        return SMatch(span=sp, subject=subj, cases=tuple(cases), default_body=default_body)

    def _build_enum_match(
            self,
            stmt: ast.Match,
            subj: SExpr,
            enum_st: StructSType,
            *,
            via_ptr: bool,
            sp: SourceSpan,
            scope: FunctionScope,
    ) -> SEnumMatch:
        einst = self._enums.lookup_enum(enum_st.name)
        if einst is None:
            raise SemaError(f'{sp.fmt()}: enum metadata not found for {enum_st.name!r}')

        arms: list[SEnumMatchArm] = []
        seen_variants: list[str] = []
        default_body: tuple[SStmt, ...] | None = None

        for case in stmt.cases:
            pat = case.pattern
            case_sp = span_of(pat, scope.filename)

            if isinstance(pat, ast.MatchAs) and pat.pattern is None and pat.name is None:
                default_body = self.build_stmt_list(case.body, scope)
                continue

            if isinstance(pat, ast.MatchValue) and isinstance(pat.value, ast.Attribute):
                arm = self._build_enum_unit_arm(pat.value, case.body, einst, case_sp, scope)
                seen_variants.append(arm.variant_name)
                arms.append(arm)
                continue

            if isinstance(pat, ast.MatchClass) and isinstance(pat.cls, ast.Attribute):
                arm = self._build_enum_class_arm(pat, case.body, einst, case_sp, scope)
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
            has_wildcard=(default_body is not None),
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

    def _build_enum_unit_arm(
            self,
            attr: ast.Attribute,
            body_nodes: list[ast.stmt],
            einst: InstantiatedEnum,
            case_sp: SourceSpan,
            scope: FunctionScope,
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

        body = self.build_stmt_list(body_nodes, scope)
        return SEnumMatchArm(
            variant_name=vname,
            tag=vspec.tag,
            binding_name=None,
            binding_ty=None,
            payload_offset=0,
            body=body,
        )

    def _build_enum_class_arm(
            self,
            pat: ast.MatchClass,
            body_nodes: list[ast.stmt],
            einst: InstantiatedEnum,
            case_sp: SourceSpan,
            scope: FunctionScope,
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
            body = self.build_stmt_list(body_nodes, scope)
            return SEnumMatchArm(
                variant_name=vname,
                tag=vspec.tag,
                binding_name=None,
                binding_ty=None,
                payload_offset=0,
                body=body,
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
        bty = check.not_none(vspec.payload_ty)
        saved_local = scope.locals.get(bname) if bname is not None else None
        if bname is not None:
            scope.locals[bname] = bty

        try:
            body = self.build_stmt_list(body_nodes, scope)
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

    def _extract_match_ints(self, pat: ast.pattern, scope: FunctionScope) -> list[int]:
        if isinstance(pat, ast.MatchValue):
            return [self._type_ann.eval_const_int(pat.value, scope.ns, const_locals=scope.const_locals)]

        if isinstance(pat, ast.MatchOr):
            out: list[int] = []
            for p in pat.patterns:
                out.extend(self._extract_match_ints(p, scope))
            return out

        raise SemaError(f'unsupported match pattern in llpy2: {type(pat).__name__}')

    def _build_with(self, stmt: ast.With, sp: SourceSpan, scope: FunctionScope) -> SWith:
        items: list[SWithItem] = []
        saved_locals = dict(scope.locals)

        for item in stmt.items:
            guard_expr = self._exprs.build_expr(item.context_expr, scope)
            if not isinstance(guard_expr.ty, StructSType):
                raise SemaError(f'{sp.fmt()}: `with` guard expression must evaluate to a @ll.struct value')

            gty = guard_expr.ty
            enter_sym = f'{gty.name}____enter__'
            exit_sym = f'{gty.name}____exit__'

            enter_fn = enter_sym if enter_sym in self._registry.fn_sigs else None
            enter_sig = self._registry.fn_sigs[enter_sym].sig if enter_fn is not None else None
            exit_fn = exit_sym if exit_sym in self._registry.fn_sigs else None
            exit_sig = self._registry.fn_sigs[exit_sym].sig if exit_fn is not None else None

            var_name: str | None = None
            var_ty: SType | None = None
            if item.optional_vars is not None:
                if not isinstance(item.optional_vars, ast.Name):
                    raise SemaError(f'{sp.fmt()}: `with ... as var` target must be a simple variable name')
                var_name = item.optional_vars.id
                var_ty = RefSType(gty, is_mut=True)
                scope.locals[var_name] = var_ty

            items.append(SWithItem(
                guard_expr=guard_expr,
                guard_ty=gty,
                var_name=var_name,
                var_ty=var_ty,
                enter_fn=enter_fn,
                enter_sig=enter_sig,
                exit_fn=exit_fn,
                exit_sig=exit_sig,
            ))

        body = self.build_stmt_list(stmt.body, scope)

        for it in items:
            if it.var_name is not None:
                if it.var_name in saved_locals:
                    scope.locals[it.var_name] = saved_locals[it.var_name]
                else:
                    scope.locals.pop(it.var_name, None)

        return SWith(span=sp, items=tuple(items), body=body)
