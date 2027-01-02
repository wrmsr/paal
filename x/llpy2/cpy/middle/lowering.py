"""
Statement & function lowerer for `x.llpy2.cpy.middle`: compiles a `@middle` function AST into a lowered `@cpy.pyfunc`
function ready for `PyExtensionCompiler` (with automatic `PyRef`-style owned-slot cleanup, `@pyclass` parameter type
guards, `isinstance` type narrowing, `raise` translation, and `for x in xs:` list iteration).
"""
import ast
import types as pytypes
import typing as ta

from paal.utils import check
from paal.utils import dataclasses as dc

from ...decls import ExternFn
from ...decls import GlobalVar
from ...decls import addr_of
from ...decls import cast
from ...decls import cstr
from ...decls import global_var
from ...decls import zero_init
from ...sema.astcache import AstSourceCache
from ...types import Array
from ...types import Ptr
from ...types import bool_
from ...types import f64
from ...types import i32
from ...types import i64
from ...types import u64
from ...types import void
from ..types import PyObj
from ..types import pyfunc
from .capi import CapiCatalog
from .exprs import MiddleExprEnv
from .exprs import MiddleExprLowerer
from .refscope import OwnedRefScopeTracker
from .refscope import ast_as_u64
from .refscope import ast_call
from .refscope import ast_cstr
from .refscope import ast_name
from .refscope import ast_null_pyobj
from .spec import MiddleConfig
from .spec import MiddleError
from .spec import MiddleFnMeta
from .types import MT_DICT
from .types import MT_I64
from .types import MT_LIST
from .types import MT_OBJ
from .types import MT_STR
from .types import MT_VOID
from .types import FastDictMT
from .types import MiddleType
from .types import MiddleTypeResolver
from .types import NativeScalarMT
from .types import PyClassMT
from .types import is_pyobj_mt
from .types import ll_type_name_of


##
# Output value object of lowering one `@middle` function.


@dc.dataclass(frozen=True, slots=True)
class LoweredMiddleFn:
    pyfunc_fn: pytypes.FunctionType
    used_extern_fns: tuple[ExternFn, ...]
    used_globals: tuple[GlobalVar, ...]
    used_pyclasses: tuple[type, ...]


##
# Constructor-injected statement & function lowerer.


class MiddleAstLowerer:
    """Transforms a `@middle` function into a `@cpy.pyfunc` function backed by explicit `x.llpy2` AST."""

    def __init__(
            self,
            *,
            type_resolver: MiddleTypeResolver,
            capi: CapiCatalog,
            expr_lowerer: MiddleExprLowerer | None = None,
            config: MiddleConfig | None = None,
            ast_cache: AstSourceCache | None = None,
    ) -> None:
        super().__init__()

        self._types = type_resolver
        self._capi = capi
        self._cfg = config if config is not None else MiddleConfig()
        self._ast_cache = ast_cache if ast_cache is not None else AstSourceCache()
        self._exprs = (
            expr_lowerer
            if expr_lowerer is not None
            else MiddleExprLowerer(type_resolver=type_resolver, config=self._cfg)
        )

    def lower_function(
            self,
            meta: MiddleFnMeta,
            *,
            cls_type_globals: ta.Mapping[str, GlobalVar],
    ) -> LoweredMiddleFn:
        fdef, filename = self._ast_cache.get(meta.fn)
        fn_ns = self._build_fn_ns(meta.fn)

        ret_mt = self._types.resolve_annotation(fdef.returns, fn_ns)
        used_capi_fns: set[str] = set()
        used_capi_vars: set[str] = set()
        used_pyclasses: set[type] = set()

        tracker = OwnedRefScopeTracker(ret_mt=ret_mt, used_capi_fns=used_capi_fns)
        var_types: dict[str, MiddleType] = {}

        ll_args: list[ast.arg] = []
        param_guards: list[ast.stmt] = []

        for arg in fdef.args.args:
            pmt = self._types.resolve_annotation(arg.annotation, fn_ns)
            var_types[arg.arg] = pmt
            ll_args.append(ast.arg(arg=arg.arg, annotation=ast_name(ll_type_name_of(pmt))))

            if isinstance(pmt, PyClassMT) and not self._cfg.no_fast_pyclass:
                used_pyclasses.add(pmt.cls)
                used_capi_vars.add('PyExc_TypeError')
                used_capi_fns.add('PyErr_SetString')
                param_guards.append(self._emit_pyclass_param_guard(arg.arg, pmt, tracker))

        env = MiddleExprEnv(
            var_types=var_types,
            fn_ns=fn_ns,
            tracker=tracker,
            used_capi_fns=used_capi_fns,
            used_capi_vars=used_capi_vars,
            used_pyclasses=used_pyclasses,
            stmt_temps=[],
        )

        body_stmts = self._lower_stmts(fdef.body, env)

        # Ensure fallthrough returns cleanly with full owned-ref cleanup.
        if not body_stmts or not isinstance(body_stmts[-1], ast.Return):
            body_stmts.extend(self._emit_implicit_return(ret_mt, env))

        full_body = tracker.expand_cleanups([
            *tracker.emit_entry_decls(),
            *param_guards,
            *body_stmts,
        ])

        new_fdef = ast.FunctionDef(
            name=meta.fn.__name__,
            args=ast.arguments(
                posonlyargs=[],
                args=ll_args,
                vararg=None,
                kwonlyargs=[],
                kw_defaults=[],
                kwarg=None,
                defaults=[],
            ),
            body=full_body,
            decorator_list=[],
            returns=ast_name(ll_type_name_of(ret_mt)),
            type_comment=None,
            type_params=[],
        )
        ast.fix_missing_locations(new_fdef)

        synth_fn, used_ext_fns, used_gvars = self._synthesize_pyfunc(
            meta=meta,
            new_fdef=new_fdef,
            filename=filename,
            used_capi_fns=used_capi_fns,
            used_capi_vars=used_capi_vars,
            used_pyclasses=used_pyclasses,
            cls_type_globals=cls_type_globals,
        )

        return LoweredMiddleFn(
            pyfunc_fn=synth_fn,
            used_extern_fns=used_ext_fns,
            used_globals=used_gvars,
            used_pyclasses=tuple(used_pyclasses),
        )

    ##
    # Statement lowering with per-statement temporary draining & type narrowing.

    def _lower_stmts(self, stmts: list[ast.stmt], env: MiddleExprEnv) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for stmt in stmts:
            out.extend(self._lower_stmt(stmt, env))

        return out

    def _drain_stmt_temps(self, env: MiddleExprEnv, *, skip: str | None = None) -> list[ast.stmt]:
        if not env.stmt_temps:
            return []

        stmts = [
            env.tracker.emit_clear_slot(t)
            for t in reversed(env.stmt_temps)
            if t != skip
        ]
        env.stmt_temps.clear()
        return stmts

    def _lower_stmt(self, stmt: ast.stmt, env: MiddleExprEnv) -> list[ast.stmt]:
        if isinstance(stmt, ast.Pass):
            return []

        if isinstance(stmt, ast.Break):
            return [ast.Break()]

        if isinstance(stmt, ast.Continue):
            return [ast.Continue()]

        if isinstance(stmt, ast.Expr):
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                return []

            env.stmt_temps.clear()
            res = self._exprs.lower(stmt.value, env)
            out = list(res.stmts)
            if res.mt != MT_VOID and res.owned_temp is None and not isinstance(res.expr, ast.Name):
                out.append(ast.Expr(value=res.expr))
            out.extend(self._drain_stmt_temps(env))
            return out

        if isinstance(stmt, ast.AnnAssign):
            return self._lower_ann_assign(stmt, env)

        if isinstance(stmt, ast.Assign):
            return self._lower_assign(stmt, env)

        if isinstance(stmt, ast.AugAssign):
            return self._lower_aug_assign(stmt, env)

        if isinstance(stmt, ast.Return):
            return self._lower_return(stmt, env)

        if isinstance(stmt, ast.Raise):
            return self._lower_raise(stmt, env)

        if isinstance(stmt, ast.If):
            return self._lower_if(stmt, env)

        if isinstance(stmt, ast.While):
            return self._lower_while(stmt, env)

        if isinstance(stmt, ast.For):
            return self._lower_for(stmt, env)

        raise MiddleError(f'unsupported statement in @middle function: {type(stmt).__name__}')

    def _lower_ann_assign(self, stmt: ast.AnnAssign, env: MiddleExprEnv) -> list[ast.stmt]:
        if not isinstance(stmt.target, ast.Name):
            raise MiddleError('@middle annotated assignment target must be a variable name')

        vname = stmt.target.id
        target_mt = self._types.resolve_annotation(stmt.annotation, env.fn_ns)
        is_new = vname not in env.var_types
        env.var_types[vname] = target_mt

        env.stmt_temps.clear()
        if is_pyobj_mt(target_mt):
            env.tracker.register_owned(vname)
            if stmt.value is None:
                return []

            val = self._exprs.box_to_pyobj(self._exprs.lower(stmt.value, env), env)
            out = list(val.stmts)
            out.extend(self._assign_to_owned_var(vname, val.expr, val.owned_temp, env))
            out.extend(self._drain_stmt_temps(env, skip=val.owned_temp))
            return out

        scalar_mt = check.isinstance(target_mt, NativeScalarMT)
        if stmt.value is None:
            zero_v: ast.expr = ast.Constant(
                0.0 if scalar_mt.kind == 'float' else (False if scalar_mt.kind == 'bool' else 0),
            )
            return [ast.AnnAssign(
                target=ast_name(vname, store=True),
                annotation=ast_name(scalar_mt.ll_name),
                value=zero_v,
                simple=1,
            )]

        val_n = self._exprs.unbox_to_native(self._exprs.lower(stmt.value, env), scalar_mt, env)
        out = list(val_n.stmts)
        if is_new:
            out.append(ast.AnnAssign(
                target=ast_name(vname, store=True),
                annotation=ast_name(scalar_mt.ll_name),
                value=val_n.expr,
                simple=1,
            ))
        else:
            out.append(ast.Assign(targets=[ast_name(vname, store=True)], value=val_n.expr))
        out.extend(self._drain_stmt_temps(env))
        return out

    def _lower_assign(self, stmt: ast.Assign, env: MiddleExprEnv) -> list[ast.stmt]:
        if len(stmt.targets) != 1:
            raise MiddleError('chained assignment is not supported in @middle functions')

        tgt = stmt.targets[0]
        env.stmt_temps.clear()

        if isinstance(tgt, ast.Name):
            vname = tgt.id
            raw_val = self._exprs.lower(stmt.value, env)
            existing_mt = env.var_types.get(vname)

            if existing_mt is None:
                env.var_types[vname] = raw_val.mt
                if is_pyobj_mt(raw_val.mt):
                    env.tracker.register_owned(vname)
                    out = list(raw_val.stmts)
                    out.extend(self._assign_to_owned_var(vname, raw_val.expr, raw_val.owned_temp, env))
                    out.extend(self._drain_stmt_temps(env, skip=raw_val.owned_temp))
                    return out

                raw_scalar_mt = check.isinstance(raw_val.mt, NativeScalarMT)
                out = list(raw_val.stmts)
                out.append(ast.AnnAssign(
                    target=ast_name(vname, store=True),
                    annotation=ast_name(raw_scalar_mt.ll_name),
                    value=raw_val.expr,
                    simple=1,
                ))
                out.extend(self._drain_stmt_temps(env))
                return out

            if is_pyobj_mt(existing_mt):
                boxed = self._exprs.box_to_pyobj(raw_val, env)
                if not env.tracker.is_owned(vname):
                    raise MiddleError(f'cannot reassign borrowed parameter {vname!r} in @middle; bind a local instead')

                out = list(boxed.stmts)
                out.extend(self._assign_to_owned_var(vname, boxed.expr, boxed.owned_temp, env))
                out.extend(self._drain_stmt_temps(env, skip=boxed.owned_temp))
                return out

            ex_scalar_mt = check.isinstance(existing_mt, NativeScalarMT)
            unb = self._exprs.unbox_to_native(raw_val, ex_scalar_mt, env)
            out = list(unb.stmts)
            out.append(ast.Assign(targets=[ast_name(vname, store=True)], value=unb.expr))
            out.extend(self._drain_stmt_temps(env))
            return out

        if isinstance(tgt, ast.Subscript):
            return self._lower_subscript_assign(tgt, stmt.value, env)

        if isinstance(tgt, ast.Attribute):
            return self._lower_attr_assign(tgt, stmt.value, env)

        raise MiddleError(f'unsupported assignment target in @middle: {type(tgt).__name__}')

    def _lower_subscript_assign(self, tgt: ast.Subscript, val_node: ast.expr, env: MiddleExprEnv) -> list[ast.stmt]:
        base = self._exprs.box_to_pyobj(self._exprs.lower(tgt.value, env), env)
        key = self._exprs.box_to_pyobj(self._exprs.lower(tgt.slice, env), env)
        val = self._exprs.box_to_pyobj(self._exprs.lower(val_node, env), env)
        rc_var = env.tracker.alloc_scalar_temp('_mset')

        out: list[ast.stmt] = [*base.stmts, *key.stmts, *val.stmts]

        if not self._cfg.no_fast_dict and isinstance(base.mt, FastDictMT):
            env.used_capi_vars.add('PyDict_Type')
            env.used_capi_fns.update(('PyDict_SetItem', 'PyObject_SetItem'))
            is_exact_dict = ast.Compare(
                left=ast_as_u64(self._exprs.ob_type_expr(base.expr)),
                ops=[ast.Eq()],
                comparators=[ast_as_u64(ast_call('addr_of', ast_name('PyDict_Type')))],
            )
            out.append(ast.AnnAssign(
                target=ast_name(rc_var, store=True),
                annotation=ast_name('i32'),
                value=ast.Constant(0),
                simple=1,
            ))
            out.append(ast.If(
                test=is_exact_dict,
                body=[ast.Assign(
                    targets=[ast_name(rc_var, store=True)],
                    value=ast_call('PyDict_SetItem', base.expr, key.expr, val.expr),
                )],
                orelse=[ast.Assign(
                    targets=[ast_name(rc_var, store=True)],
                    value=ast_call('PyObject_SetItem', base.expr, key.expr, val.expr),
                )],
            ))
        else:
            env.used_capi_fns.add('PyObject_SetItem')
            out.append(ast.AnnAssign(
                target=ast_name(rc_var, store=True),
                annotation=ast_name('i32'),
                value=ast_call('PyObject_SetItem', base.expr, key.expr, val.expr),
                simple=1,
            ))

        out.append(env.tracker.emit_negative_check(rc_var))
        out.extend(self._drain_stmt_temps(env))
        return out

    def _lower_attr_assign(self, tgt: ast.Attribute, val_node: ast.expr, env: MiddleExprEnv) -> list[ast.stmt]:
        base = self._exprs.lower(tgt.value, env)

        # Fast path: direct native C-struct field store on `@cpy.pyclass`!
        if (
            not self._cfg.no_fast_pyclass and
            isinstance(base.mt, PyClassMT) and
            tgt.attr in base.mt.field_types
        ):
            env.used_pyclasses.add(base.mt.cls)
            f_mt = base.mt.field_types[tgt.attr]
            val_n = self._exprs.unbox_to_native(self._exprs.lower(val_node, env), f_mt, env)
            ptr_cast = ast_call(
                'cast',
                ast.Subscript(value=ast_name('Ptr'), slice=ast_name(base.mt.cls_name), ctx=ast.Load()),
                base.expr,
            )
            lhs_attr = ast.Attribute(
                value=ast.Attribute(value=ptr_cast, attr='deref', ctx=ast.Load()),
                attr=tgt.attr,
                ctx=ast.Store(),
            )
            out = [*base.stmts, *val_n.stmts, ast.Assign(targets=[lhs_attr], value=val_n.expr)]
            out.extend(self._drain_stmt_temps(env))
            return out

        base_b = self._exprs.box_to_pyobj(base, env)
        val_b = self._exprs.box_to_pyobj(self._exprs.lower(val_node, env), env)
        env.used_capi_fns.add('PyObject_SetAttrString')
        rc_var = env.tracker.alloc_scalar_temp('_msat')

        out = [
            *base_b.stmts,
            *val_b.stmts,
            ast.AnnAssign(
                target=ast_name(rc_var, store=True),
                annotation=ast_name('i32'),
                value=ast_call('PyObject_SetAttrString', base_b.expr, ast_cstr(tgt.attr), val_b.expr),
                simple=1,
            ),
            env.tracker.emit_negative_check(rc_var),
            *self._drain_stmt_temps(env),
        ]
        return out

    def _lower_aug_assign(self, stmt: ast.AugAssign, env: MiddleExprEnv) -> list[ast.stmt]:
        # Desugar `x += y` cleanly to `x = x + y` so both native scalars AND owned `PyObj` safe-swap work uniformly!
        load_tgt = self._store_to_load(stmt.target)
        desugared = ast.Assign(
            targets=[stmt.target],
            value=ast.BinOp(left=load_tgt, op=stmt.op, right=stmt.value),
        )
        return self._lower_assign(desugared, env)

    def _lower_return(self, stmt: ast.Return, env: MiddleExprEnv) -> list[ast.stmt]:
        actual_ret_mt = env.tracker.ret_mt

        env.stmt_temps.clear()
        if stmt.value is None or actual_ret_mt == MT_VOID:
            return [env.tracker.emit_cleanup_marker(), ast.Return(value=None)]

        if isinstance(actual_ret_mt, NativeScalarMT):
            val_n = self._exprs.unbox_to_native(self._exprs.lower(stmt.value, env), actual_ret_mt, env)
            res_var = env.tracker.alloc_scalar_temp('_mret')
            return [
                *val_n.stmts,
                ast.AnnAssign(
                    target=ast_name(res_var, store=True),
                    annotation=ast_name(actual_ret_mt.ll_name),
                    value=val_n.expr,
                    simple=1,
                ),
                env.tracker.emit_cleanup_marker(),
                ast.Return(value=ast_name(res_var)),
            ]

        val_b = self._exprs.box_to_pyobj(self._exprs.lower(stmt.value, env), env)
        out = list(val_b.stmts)

        if val_b.owned_temp is not None:
            # Steal ownership of `val_b.owned_temp` directly into caller with ZERO extra incref/decref!
            out.append(env.tracker.emit_cleanup_marker(keep=val_b.owned_temp))
            out.append(ast.Return(value=ast_name(val_b.owned_temp)))
            env.stmt_temps.clear()
            return out

        if isinstance(val_b.expr, ast.Name) and env.tracker.is_owned(val_b.expr.id):
            out.append(env.tracker.emit_cleanup_marker(keep=val_b.expr.id))
            out.append(ast.Return(value=ast_name(val_b.expr.id)))
            env.stmt_temps.clear()
            return out

        # Borrowed parameter being returned -> `Py_NewRef` so caller gets a strong reference!
        env.used_capi_fns.add('Py_NewRef')
        ret_var = env.tracker.alloc_scalar_temp('_mret')
        out.append(ast.AnnAssign(
            target=ast_name(ret_var, store=True),
            annotation=ast_name('PyObj'),
            value=ast_call('Py_NewRef', val_b.expr),
            simple=1,
        ))
        out.append(env.tracker.emit_cleanup_marker())
        out.append(ast.Return(value=ast_name(ret_var)))
        env.stmt_temps.clear()
        return out

    def _lower_raise(self, stmt: ast.Raise, env: MiddleExprEnv) -> list[ast.stmt]:
        if stmt.exc is None:
            raise MiddleError('bare `raise` without exception is not yet supported in @middle')

        exc_name: str | None = None
        msg_text = ''

        if isinstance(stmt.exc, ast.Call) and isinstance(stmt.exc.func, ast.Name):
            exc_name = stmt.exc.func.id
            if stmt.exc.args and isinstance(stmt.exc.args[0], ast.Constant) and isinstance(stmt.exc.args[0].value, str):
                msg_text = stmt.exc.args[0].value

        elif isinstance(stmt.exc, ast.Name):
            exc_name = stmt.exc.id

        if exc_name is None or exc_name not in self._capi.exception_names:
            raise MiddleError(
                f'unsupported `raise` exception {ast.dump(stmt.exc)}; '
                f'supported: {sorted(self._capi.exception_names)}',
            )

        c_exc_sym = self._capi.exception_names[exc_name]
        env.used_capi_vars.add(c_exc_sym)
        env.used_capi_fns.add('PyErr_SetString')

        return [
            ast.Expr(value=ast_call('PyErr_SetString', ast_name(c_exc_sym), ast_cstr(msg_text or exc_name))),
            *env.tracker.emit_error_return_stmts(),
        ]

    def _lower_if(self, stmt: ast.If, env: MiddleExprEnv) -> list[ast.stmt]:
        env.stmt_temps.clear()
        c_stmts, c_expr = self._exprs.to_condition(self._exprs.lower(stmt.test, env), env)
        cond_var = env.tracker.alloc_scalar_temp('_mcond')

        pre: list[ast.stmt] = [
            *c_stmts,
            ast.AnnAssign(target=ast_name(cond_var, store=True), annotation=ast_name('bool_'), value=c_expr, simple=1),
            *self._drain_stmt_temps(env),
        ]

        # Type narrowing inside `if isinstance(x, MyPyClass / list / dict / str):`!
        narrowed = self._detect_type_narrowing(stmt.test, env)
        saved_type: MiddleType | None = None
        if narrowed is not None and not self._cfg.no_type_narrowing:
            n_var, n_mt = narrowed
            saved_type = env.var_types.get(n_var)
            env.var_types[n_var] = n_mt

        then_body = self._lower_stmts(stmt.body, env)

        if narrowed is not None and not self._cfg.no_type_narrowing:
            n_var, _ = narrowed
            if saved_type is not None:
                env.var_types[n_var] = saved_type

        else_body = self._lower_stmts(stmt.orelse, env)

        pre.append(ast.If(test=ast_name(cond_var), body=then_body or [ast.Pass()], orelse=else_body))
        return pre

    def _detect_type_narrowing(self, test: ast.expr, env: MiddleExprEnv) -> tuple[str, MiddleType] | None:
        if not (
            isinstance(test, ast.Call) and
            isinstance(test.func, ast.Name) and
            test.func.id == 'isinstance' and
            len(test.args) == 2 and
            isinstance(test.args[0], ast.Name) and
            isinstance(test.args[1], ast.Name) and
            test.args[0].id in env.var_types
        ):
            return None

        vname = test.args[0].id
        cname = test.args[1].id

        if (pm := self._types.lookup_pyclass(cname, env.fn_ns)) is not None:
            return vname, pm

        builtin_narrow: dict[str, MiddleType] = {
            'list': MT_LIST,
            'dict': MT_DICT,
            'str': MT_STR,
        }
        if cname in builtin_narrow:
            return vname, builtin_narrow[cname]

        return None

    def _lower_while(self, stmt: ast.While, env: MiddleExprEnv) -> list[ast.stmt]:
        env.stmt_temps.clear()
        c_stmts, c_expr = self._exprs.to_condition(self._exprs.lower(stmt.test, env), env)

        if not c_stmts and not env.stmt_temps:
            body = self._lower_stmts(stmt.body, env)
            return [ast.While(test=c_expr, body=body or [ast.Pass()], orelse=[])]

        cond_var = env.tracker.alloc_scalar_temp('_mwcond')
        loop_body: list[ast.stmt] = [
            *c_stmts,
            ast.AnnAssign(target=ast_name(cond_var, store=True), annotation=ast_name('bool_'), value=c_expr, simple=1),
            *self._drain_stmt_temps(env),
            ast.If(test=ast.UnaryOp(op=ast.Not(), operand=ast_name(cond_var)), body=[ast.Break()], orelse=[]),
            *self._lower_stmts(stmt.body, env),
        ]
        return [ast.While(test=ast.Constant(True), body=loop_body, orelse=[])]

    def _lower_for(self, stmt: ast.For, env: MiddleExprEnv) -> list[ast.stmt]:
        if not isinstance(stmt.target, ast.Name):
            raise MiddleError('@middle `for` target must be a simple variable name')

        vname = stmt.target.id

        # 1. Native unboxed `for i in range(...)`: zero Python objects!
        if isinstance(stmt.iter, ast.Call) and isinstance(stmt.iter.func, ast.Name) and stmt.iter.func.id == 'range':
            env.stmt_temps.clear()
            r_stmts: list[ast.stmt] = []
            r_args: list[ast.expr] = []
            for a in stmt.iter.args:
                ua = self._exprs.unbox_to_native(self._exprs.lower(a, env), MT_I64, env)
                r_stmts.extend(ua.stmts)
                r_args.append(ua.expr)

            env.var_types[vname] = MT_I64
            pre = [*r_stmts, *self._drain_stmt_temps(env)]
            body = self._lower_stmts(stmt.body, env)
            pre.append(ast.For(
                target=ast_name(vname, store=True),
                iter=ast.Call(func=ast_name('range'), args=r_args, keywords=[]),
                body=body or [ast.Pass()],
                orelse=[],
            ))
            return pre

        # 2. Sequence iteration (`for item in xs:`): lowers to `i = 0..len(xs); item = xs[i]` with list fast path!
        env.stmt_temps.clear()
        seq_l = self._exprs.box_to_pyobj(self._exprs.lower(stmt.iter, env), env)
        seq_var = env.tracker.alloc_temp('_mseq')
        len_var = env.tracker.alloc_scalar_temp('_mslen')
        idx_var = env.tracker.alloc_scalar_temp('_msidx')

        pre = list(seq_l.stmts)
        pre.extend(self._assign_to_owned_var(seq_var, seq_l.expr, seq_l.owned_temp, env))
        pre.extend(self._drain_stmt_temps(env, skip=seq_l.owned_temp))

        env.var_types[seq_var] = seq_l.mt
        len_l = self._exprs.lower_len(ast_name(seq_var), env)
        pre.extend(len_l.stmts)
        pre.append(ast.AnnAssign(
            target=ast_name(len_var, store=True),
            annotation=ast_name('i64'),
            value=len_l.expr,
            simple=1,
        ))
        pre.extend(self._drain_stmt_temps(env))

        env.var_types[idx_var] = MT_I64
        env.var_types[vname] = MT_OBJ
        env.tracker.register_owned(vname)

        elem_l = self._exprs.lower(
            ast.Subscript(value=ast_name(seq_var), slice=ast_name(idx_var), ctx=ast.Load()),
            env,
        )
        iter_assign = [
            *elem_l.stmts,
            *self._assign_to_owned_var(vname, elem_l.expr, elem_l.owned_temp, env),
            *self._drain_stmt_temps(env, skip=elem_l.owned_temp),
        ]
        body = [*iter_assign, *self._lower_stmts(stmt.body, env)]

        pre.append(ast.For(
            target=ast_name(idx_var, store=True),
            iter=ast.Call(func=ast_name('range'), args=[ast_name(len_var)], keywords=[]),
            body=body,
            orelse=[],
        ))
        return pre

    ##
    # Ownership transfer, parameter guards & function synthesis.

    def _assign_to_owned_var(
            self,
            target_name: str,
            val_expr: ast.expr,
            owned_temp: str | None,
            env: MiddleExprEnv,
    ) -> list[ast.stmt]:
        stmts = env.tracker.emit_swap_owned(target_name, val_expr, new_is_owned=(owned_temp is not None))
        if owned_temp is not None:
            stmts.append(ast.Assign(targets=[ast_name(owned_temp, store=True)], value=ast_null_pyobj()))

        return stmts

    def _emit_pyclass_param_guard(
            self,
            param_name: str,
            pm: PyClassMT,
            tracker: OwnedRefScopeTracker,
    ) -> ast.stmt:
        type_sym = f'__llpy2_cls_type_{pm.cls_name}'
        ob_type = self._exprs.ob_type_expr(ast_name(param_name))
        mismatch = ast.Compare(
            left=ast_as_u64(ob_type),
            ops=[ast.NotEq()],
            comparators=[ast_as_u64(ast_name(type_sym))],
        )
        return ast.If(
            test=mismatch,
            body=[
                ast.Expr(value=ast_call(
                    'PyErr_SetString',
                    ast_name('PyExc_TypeError'),
                    ast_cstr(f'expected {pm.cls_name} instance for parameter {param_name!r}'),
                )),
                *tracker.emit_error_return_stmts(),
            ],
            orelse=[],
        )

    def _emit_implicit_return(self, ret_mt: MiddleType, env: MiddleExprEnv) -> list[ast.stmt]:
        if ret_mt == MT_VOID:
            return [env.tracker.emit_cleanup_marker(), ast.Return(value=None)]

        if is_pyobj_mt(ret_mt):
            env.used_capi_vars.add('_Py_NoneStruct')
            env.used_capi_fns.add('Py_NewRef')
            none_ptr = ast_call('cast', ast_name('PyObj'), ast_call('addr_of', ast_name('_Py_NoneStruct')))
            ret_v = env.tracker.alloc_scalar_temp('_mnone')
            return [
                ast.AnnAssign(
                    target=ast_name(ret_v, store=True),
                    annotation=ast_name('PyObj'),
                    value=ast_call('Py_NewRef', none_ptr),
                    simple=1,
                ),
                env.tracker.emit_cleanup_marker(),
                ast.Return(value=ast_name(ret_v)),
            ]

        ret_scalar = check.isinstance(ret_mt, NativeScalarMT)
        z = ast.Constant(0.0 if ret_scalar.kind == 'float' else (False if ret_scalar.kind == 'bool' else 0))
        return [env.tracker.emit_cleanup_marker(), ast.Return(value=z)]

    def _store_to_load(self, node: ast.expr) -> ast.expr:
        if isinstance(node, ast.Name):
            return ast_name(node.id)

        if isinstance(node, ast.Attribute):
            return ast.Attribute(value=node.value, attr=node.attr, ctx=ast.Load())

        if isinstance(node, ast.Subscript):
            return ast.Subscript(value=node.value, slice=node.slice, ctx=ast.Load())

        raise MiddleError(f'unsupported augmented assignment target: {type(node).__name__}')

    def _build_fn_ns(self, fn_obj: pytypes.FunctionType) -> dict[str, ta.Any]:
        ns: dict[str, ta.Any] = dict(fn_obj.__globals__)
        if fn_obj.__closure__ and fn_obj.__code__.co_freevars:
            for k, cell in zip(fn_obj.__code__.co_freevars, fn_obj.__closure__):
                try:
                    ns[k] = cell.cell_contents
                except ValueError:
                    pass
        return ns

    def _synthesize_pyfunc(
            self,
            *,
            meta: MiddleFnMeta,
            new_fdef: ast.FunctionDef,
            filename: str,
            used_capi_fns: set[str],
            used_capi_vars: set[str],
            used_pyclasses: set[type],
            cls_type_globals: ta.Mapping[str, GlobalVar],
    ) -> tuple[pytypes.FunctionType, tuple[ExternFn, ...], tuple[GlobalVar, ...]]:
        synth_ns: dict[str, ta.Any] = {
            'PyObj': PyObj,
            'Ptr': Ptr,
            'Array': Array,
            'i32': i32,
            'i64': i64,
            'u64': u64,
            'f64': f64,
            'bool_': bool_,
            'void': void,
            'cast': cast,
            'addr_of': addr_of,
            'cstr': cstr,
            'zero_init': zero_init,
        }

        ext_fns: list[ExternFn] = []
        for fname in sorted(used_capi_fns):
            ef = self._capi.fn(fname)
            synth_ns[fname] = ef
            ext_fns.append(ef)

        gvars: list[GlobalVar] = []
        for vname in sorted(used_capi_vars):
            gv = self._capi.var(vname)
            synth_ns[vname] = gv
            gvars.append(gv)

        for pcls in used_pyclasses:
            synth_ns[pcls.__name__] = pcls
            tsym = f'__llpy2_cls_type_{pcls.__name__}'
            tgv = cls_type_globals.get(tsym)
            if tgv is None:
                tgv = global_var(tsym, PyObj, init=0)
            synth_ns[tsym] = tgv
            gvars.append(tgv)

        mod = ast.Module(body=[new_fdef], type_ignores=[])
        ast.fix_missing_locations(mod)
        code = compile(mod, filename, 'exec')
        exec(code, synth_ns)  # noqa: S102

        synth_fn = synth_ns[new_fdef.name]
        setattr(synth_fn, '__llpy2_ast__', (new_fdef, filename))
        pyfunc(name=meta.py_name, doc=meta.doc)(synth_fn)

        return synth_fn, tuple(ext_fns), tuple(gvars)
