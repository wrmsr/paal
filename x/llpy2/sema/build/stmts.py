"""
Statement and control-flow lowering (`StmtBuilder`) for `x.llpy2.sema.build`.

Handles variable declarations, assignments, implicit sum-type coercions, `is None` / `isinstance` control-flow
narrowing, `defer`, `drop`, `raise` / `try` / `except` / `else` / `finally`, `with`, loops, and delegates `match`
lowering to `MatchBuilder`.
"""
import ast
import typing as ta

from ...decls import GlobalVar
from ...errors import SemaError
from ...types import Error
from ..astcache import span_of
from ..enums import EnumInstantiator
from ..enums import EnumMatchValidator
from ..nodes import SAssign
from ..nodes import SAugAssign
from ..nodes import SBinOpKind
from ..nodes import SBreak
from ..nodes import SCall
from ..nodes import SConst
from ..nodes import SContinue
from ..nodes import SDefer
from ..nodes import SDrop
from ..nodes import SEnumMatch
from ..nodes import SExceptHandler
from ..nodes import SExpr
from ..nodes import SExprStmt
from ..nodes import SForRange
from ..nodes import SIf
from ..nodes import SourceSpan
from ..nodes import SRaise
from ..nodes import SReturn
from ..nodes import SStmt
from ..nodes import SStructInit
from ..nodes import STry
from ..nodes import SVar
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
from ..unions import SumTypeRegistry
from .calls import CallBuilder
from .exprs import binop_kind
from .intrinsics import ExprLowering
from .match import MatchBuilder
from .registry import FunctionScope
from .registry import ModuleRegistry
from .sumops import coerce_to_expected
from .sumops import extract_narrowing
from .typeann import TypeAnnotationResolver


##


def _definitely_terminates(stmts: ta.Sequence[SStmt]) -> bool:
    for s in stmts:
        if isinstance(s, (SReturn, SBreak, SContinue, SRaise)):
            return True
        if isinstance(s, SIf) and s.orelse:
            if _definitely_terminates(s.body) and _definitely_terminates(s.orelse):
                return True
        if isinstance(s, SEnumMatch):
            if all(_definitely_terminates(a.body) for a in s.arms) and (
                s.default_body is None or _definitely_terminates(s.default_body)
            ):
                return True
    return False


class StmtBuilder:
    """Lowers Python AST statements into typed `SStmt` nodes with narrowing, `defer`, `try/raise`, and `match`."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            enums: EnumInstantiator,
            sums: SumTypeRegistry,
            match_validator: EnumMatchValidator,
            registry: ModuleRegistry,
            type_ann: TypeAnnotationResolver,
            exprs: ExprLowering,
            calls: CallBuilder,
    ) -> None:
        super().__init__()

        self._types = types
        self._enums = enums
        self._sums = sums
        self._registry = registry
        self._type_ann = type_ann
        self._exprs = exprs
        self._calls = calls
        self._match = MatchBuilder(
            types=types,
            enums=enums,
            sums=sums,
            match_validator=match_validator,
            type_ann=type_ann,
            exprs=exprs,
        )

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
            if (
                isinstance(stmt.value, ast.Call) and
                isinstance(stmt.value.func, ast.Name) and
                stmt.value.func.id == 'defer'
            ):
                return (self._build_defer_stmt(stmt.value, sp, scope),)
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
            saved_narrow = dict(scope.narrowed)
            try:
                body = self.build_stmt_list(stmt.body, scope)
            finally:
                scope.narrowed = saved_narrow
            return (SWhile(span=sp, cond=cond, body=body),)

        if isinstance(stmt, ast.For):
            return (self._build_for(stmt, sp, scope),)

        if isinstance(stmt, ast.Match):
            return (self._match.build_match(stmt, sp, scope, self.build_stmt_list),)

        if isinstance(stmt, ast.With):
            return (self._build_with(stmt, sp, scope),)

        if isinstance(stmt, ast.Raise):
            return (self._build_raise(stmt, sp, scope),)

        if isinstance(stmt, ast.Try):
            return (self._build_try(stmt, sp, scope),)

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
            for dunder in ('__del__', '__exit__'):
                cand = f'{target_st.name}__{dunder}'
                if cand in self._registry.fn_sigs:
                    exit_fn = cand
                    exit_sig = self._registry.fn_sigs[cand].sig
                    break

        return SDrop(span=sp, var_name=vname, ty=vty, exit_fn=exit_fn, exit_sig=exit_sig)

    def _build_defer_stmt(self, call: ast.Call, sp: SourceSpan, scope: FunctionScope) -> SDefer:
        if not call.args:
            raise SemaError(f'{sp.fmt()}: defer() expects a callable as its first argument')

        synth = ast.Call(func=call.args[0], args=call.args[1:], keywords=call.keywords)
        ast.copy_location(synth, call)
        deferred_call = self._calls.build_call(synth, sp, scope, self._exprs)

        if isinstance(deferred_call, SCall) and deferred_call.raises:
            raise SemaError(
                f'{sp.fmt()}: deferred call to {deferred_call.callee_name!r} cannot raise errors',
            )

        return SDefer(span=sp, call=deferred_call)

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
        scope.narrowed.pop(vname, None)

        init_expr = self._exprs.build_expr(stmt.value, scope) if stmt.value is not None else None
        if init_expr is not None:
            init_expr = coerce_to_expected(init_expr, ty, sp, self._sums)

        return SVarDecl(span=sp, name=vname, ty=ty, init=init_expr)

    def _build_assign(self, stmt: ast.Assign, sp: SourceSpan, scope: FunctionScope) -> SStmt:
        if len(stmt.targets) != 1:
            raise SemaError(f'{sp.fmt()}: chained assignment is not supported in llpy2')

        tgt = stmt.targets[0]
        val = self._exprs.build_expr(stmt.value, scope)

        if isinstance(tgt, ast.Name) and tgt.id == '_':
            if isinstance(val.ty, StructSType) and (val.ty.affine or val.ty.region):
                dname = f'__discard_{sp.lineno}_{sp.col_offset}'
                return SVarDecl(span=sp, name=dname, ty=val.ty, init=val)
            return SExprStmt(span=sp, expr=val)

        if isinstance(tgt, ast.Name):
            if tgt.id not in scope.locals and tgt.id not in self._registry.globals_map:
                obj = scope.ns.get(tgt.id)
                if not isinstance(obj, GlobalVar):
                    scope.locals[tgt.id] = val.ty
                    scope.const_locals.pop(tgt.id, None)
                    scope.narrowed.pop(tgt.id, None)
                    return SVarDecl(span=sp, name=tgt.id, ty=val.ty, init=val)

            if tgt.id in scope.locals:
                orig_ty = scope.locals[tgt.id]
                val = coerce_to_expected(val, orig_ty, sp, self._sums)
                scope.narrowed.pop(tgt.id, None)
                return SAssign(span=sp, target=SVar(ty=orig_ty, span=sp, name=tgt.id), value=val)

        lval = self._exprs.build_lval(tgt, scope)
        val = coerce_to_expected(val, lval.ty, sp, self._sums)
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

        val = self._exprs.build_expr(stmt.value, scope)
        val = coerce_to_expected(val, scope.ret_ty, sp, self._sums)
        return SReturn(span=sp, value=val)

    ##
    # `if` with `is None` / `isinstance` control-flow narrowing.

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

        then_upd, else_upd = extract_narrowing(test_node, scope, self._sums, self._type_ann)
        saved_narrow = dict(scope.narrowed)

        scope.narrowed = {**saved_narrow, **then_upd}
        body = self.build_stmt_list(stmt.body, scope)

        scope.narrowed = {**saved_narrow, **else_upd}
        orelse = self.build_stmt_list(stmt.orelse, scope) if stmt.orelse else ()

        # If the `then` branch definitely terminates (e.g. `if x is None: return -1`), keep the else-narrowing!
        then_term = _definitely_terminates(body)
        else_term = _definitely_terminates(orelse) if orelse else False
        if then_term and not orelse and else_upd:
            scope.narrowed = {**saved_narrow, **else_upd}
        elif else_term and not then_term and then_upd:
            scope.narrowed = {**saved_narrow, **then_upd}
        else:
            scope.narrowed = saved_narrow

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
        saved_narrow = dict(scope.narrowed)
        try:
            body = self.build_stmt_list(stmt.body, scope)
        finally:
            scope.narrowed = saved_narrow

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

    ##
    # Zero-cost `raise` / `try` / `except` / `else` / `finally`.

    def _check_raise_allowed(self, err_ty: SType, scope: FunctionScope, sp: SourceSpan) -> None:
        if isinstance(err_ty, StructSType) and err_ty.is_sum:
            sinst = self._sums.lookup_sum(err_ty.name)
            if sinst is not None:
                for v in sinst.variants:
                    if not scope.can_raise(v.ty):
                        raise SemaError(
                            f'{sp.fmt()}: cannot raise {v.ty!r} without declaring `@raises(...)` or catching it',
                        )
                return

        if not scope.can_raise(err_ty):
            raise SemaError(
                f'{sp.fmt()}: cannot raise {err_ty!r} without declaring `@raises(...)` on the function '
                f'or catching it in `try/except`',
            )

    def _build_raise(self, stmt: ast.Raise, sp: SourceSpan, scope: FunctionScope) -> SRaise:
        if stmt.cause is not None:
            raise SemaError(f'{sp.fmt()}: `raise ... from ...` is not supported in llpy2')

        if stmt.exc is None:
            if scope.active_except_ty is None:
                raise SemaError(f'{sp.fmt()}: bare `raise` is only valid inside an `except` handler')
            self._check_raise_allowed(scope.active_except_ty, scope, sp)
            return SRaise(span=sp, value=None, error_ty=scope.active_except_ty)

        # Support bare unit-error class `raise EmptyInputError` (no parens) as well as `raise EmptyInputError()`.
        if (sp_spec := self._type_ann.lookup_struct_spec_expr(stmt.exc, scope.ns)) is not None and not sp_spec.fields:
            inst = self._type_ann.instantiate_struct(sp_spec, (), scope.ns)
            val: SExpr = SStructInit(ty=inst.stype, span=sp, struct_name=inst.name, field_inits=())
            self._check_raise_allowed(val.ty, scope, sp)
            return SRaise(span=sp, value=val, error_ty=val.ty)

        val = self._exprs.build_expr(stmt.exc, scope)
        self._check_raise_allowed(val.ty, scope, sp)
        return SRaise(span=sp, value=val, error_ty=val.ty)

    def _resolve_except_types(
            self,
            handler: ast.ExceptHandler,
            scope: FunctionScope,
    ) -> tuple[tuple[SType, ...], bool]:
        if handler.type is None:
            return (), True

        t_node = handler.type
        if isinstance(t_node, ast.Name):
            obj = scope.ns.get(t_node.id)
            if obj is Error or obj is Exception or obj is BaseException:
                return (), True

        t_elts = t_node.elts if isinstance(t_node, ast.Tuple) else [t_node]
        resolved: list[SType] = []
        for te in t_elts:
            if isinstance(te, ast.Name):
                obj = scope.ns.get(te.id)
                if obj is Error or obj is Exception or obj is BaseException:
                    return (), True
            resolved.append(
                self._type_ann.resolve_ann(te, scope.ns, scope.type_env, const_locals=scope.const_locals),
            )

        return self._sums.canonicalize_error_types(resolved), False

    def _build_try(self, stmt: ast.Try, sp: SourceSpan, scope: FunctionScope) -> STry:
        parsed_handlers: list[tuple[ast.ExceptHandler, tuple[SType, ...], bool]] = []
        has_catch_all = False
        caught_set: set[SType] = set()

        for h in stmt.handlers:
            etys, is_all = self._resolve_except_types(h, scope)
            parsed_handlers.append((h, etys, is_all))
            if is_all:
                has_catch_all = True
            else:
                caught_set.update(etys)

        pushed_catch: frozenset[SType] | None = None if has_catch_all else frozenset(caught_set)
        saved_narrow = dict(scope.narrowed)
        if stmt.handlers:
            scope.caught_errors.append(pushed_catch)
        try:
            body = self.build_stmt_list(stmt.body, scope)
        finally:
            if stmt.handlers:
                scope.caught_errors.pop()
            scope.narrowed = saved_narrow

        # Discover all error types that can actually be raised inside `body` (for catch-all `as e` typing).
        raised_in_body = _collect_raised_types(body)

        handlers_out: list[SExceptHandler] = []
        for h, etys, is_all in parsed_handlers:
            hsp = span_of(h, scope.filename)
            var_name = h.name
            var_ty: SType | None = None
            if is_all:
                if raised_in_body:
                    var_ty = (
                        raised_in_body[0]
                        if len(raised_in_body) == 1
                        else self._sums.make_union(raised_in_body)
                    )
            elif len(etys) == 1:
                var_ty = etys[0]
            elif len(etys) > 1:
                var_ty = self._sums.make_union(etys)

            if var_name is not None and var_ty is None:
                raise SemaError(f'{hsp.fmt()}: catch-all `except ... as {var_name}` has no typed errors in try body')

            saved_local = scope.locals.get(var_name) if var_name is not None else None
            prev_active = scope.active_except_ty
            if var_name is not None and var_ty is not None:
                scope.locals[var_name] = var_ty
            scope.active_except_ty = var_ty
            scope.narrowed = dict(saved_narrow)
            try:
                h_body = self.build_stmt_list(h.body, scope)
            finally:
                scope.active_except_ty = prev_active
                scope.narrowed = saved_narrow
                if var_name is not None:
                    if saved_local is None:
                        scope.locals.pop(var_name, None)
                    else:
                        scope.locals[var_name] = saved_local

            handlers_out.append(SExceptHandler(
                span=hsp,
                error_tys=etys,
                catch_all=is_all,
                var_name=var_name,
                var_ty=var_ty,
                body=h_body,
            ))

        orelse = self.build_stmt_list(stmt.orelse, scope) if stmt.orelse else ()
        finalbody = self.build_stmt_list(stmt.finalbody, scope) if stmt.finalbody else ()

        return STry(
            span=sp,
            body=body,
            handlers=tuple(handlers_out),
            orelse=orelse,
            finalbody=finalbody,
        )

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
            del_sym = f'{gty.name}____del__'

            enter_fn = enter_sym if enter_sym in self._registry.fn_sigs else None
            enter_sig = self._registry.fn_sigs[enter_sym].sig if enter_fn is not None else None
            if exit_sym in self._registry.fn_sigs:
                exit_fn: str | None = exit_sym
                exit_sig: SFuncSig | None = self._registry.fn_sigs[exit_sym].sig
            elif del_sym in self._registry.fn_sigs:
                exit_fn = del_sym
                exit_sig = self._registry.fn_sigs[del_sym].sig
            else:
                exit_fn = None
                exit_sig = None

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


def _collect_raised_types(stmts: ta.Sequence[SStmt]) -> tuple[SType, ...]:
    """Collect all error types that can escape `stmts` (from `SRaise` and fallible `SCall`s)."""

    found: dict[SType, None] = {}

    def _walk_expr(e: SExpr | None) -> None:
        if e is None:
            return
        if isinstance(e, SCall):
            for r in e.raises:
                found[r] = None
            for a in e.args:
                _walk_expr(a)
        elif hasattr(e, 'operands'):
            for op in getattr(e, 'operands'):
                _walk_expr(op)
        elif hasattr(e, 'values'):
            for v in getattr(e, 'values'):
                _walk_expr(v)
        elif hasattr(e, 'args'):
            for a in getattr(e, 'args'):
                _walk_expr(a)
        for attr in ('lhs', 'rhs', 'operand', 'cond', 'if_true', 'if_false', 'base', 'index', 'ptr', 'target', 'value', 'callee'):  # noqa: E501
            sub = getattr(e, attr, None)
            if isinstance(sub, SExpr):
                _walk_expr(sub)
        if hasattr(e, 'field_inits'):
            for fi in getattr(e, 'field_inits'):
                _walk_expr(fi.value)

    def _walk_stmts(ss: ta.Sequence[SStmt]) -> None:
        for s in ss:
            if isinstance(s, SRaise) and s.error_ty is not None:
                found[s.error_ty] = None
                _walk_expr(s.value)
            elif isinstance(s, SExprStmt):
                _walk_expr(s.expr)
            elif isinstance(s, SVarDecl):
                _walk_expr(s.init)
            elif isinstance(s, (SAssign, SAugAssign)):
                _walk_expr(s.target)
                _walk_expr(s.value)
            elif isinstance(s, SReturn):
                _walk_expr(s.value)
            elif isinstance(s, SIf):
                _walk_expr(s.cond)
                _walk_stmts(s.body)
                _walk_stmts(s.orelse)
            elif isinstance(s, SWhile):
                _walk_expr(s.cond)
                _walk_stmts(s.body)
            elif isinstance(s, SForRange):
                _walk_expr(s.start)
                _walk_expr(s.stop)
                _walk_expr(s.step)
                _walk_stmts(s.body)
            elif isinstance(s, SWith):
                for it in s.items:
                    _walk_expr(it.guard_expr)
                _walk_stmts(s.body)
            elif isinstance(s, SEnumMatch):
                _walk_expr(s.subject)
                for arm in s.arms:
                    _walk_expr(arm.guard)
                    _walk_stmts(arm.body)
                if s.default_body is not None:
                    _walk_stmts(s.default_body)
            elif isinstance(s, STry):
                inner = set(_collect_raised_types(s.body))
                has_all = any(h.catch_all for h in s.handlers)
                if not has_all:
                    caught = {et for h in s.handlers for et in h.error_tys}
                    for uncaught in inner - caught:
                        found[uncaught] = None
                for h in s.handlers:
                    _walk_stmts(h.body)
                _walk_stmts(s.orelse)
                _walk_stmts(s.finalbody)

    _walk_stmts(stmts)
    return tuple(found.keys())
