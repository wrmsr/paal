"""
Expression lowerer for `x.llpy2.cpy.middle`: compiles hybrid static/dynamic Python expressions into explicit
`x.llpy2` ASTs with automatic boxing/unboxing, free-threaded `list`/`dict`/`@pyclass` fast paths, and owned-ref
temporaries tracked by `OwnedRefScopeTracker`.
"""
import ast
import typing as ta

from paal.utils import dataclasses as dc

from .capi import PY_RICH_CMP_CODES
from .refscope import OwnedRefScopeTracker
from .refscope import ast_as_u64
from .refscope import ast_call
from .refscope import ast_cstr
from .refscope import ast_name
from .refscope import ast_null_pyobj
from .spec import MiddleConfig
from .spec import MiddleError
from .types import MT_BOOL
from .types import MT_DICT
from .types import MT_F64
from .types import MT_I64
from .types import MT_LIST
from .types import MT_OBJ
from .types import MT_STR
from .types import MT_VOID
from .types import FastDictMT
from .types import FastListMT
from .types import MiddleType
from .types import MiddleTypeResolver
from .types import NativeScalarMT
from .types import PyClassMT
from .types import is_native_mt
from .types import is_pyobj_mt


##
# Lowered expression result & per-function mutable lowering state passed explicitly (no god objects).


@dc.dataclass(frozen=True, slots=True)
class LoweredExpr:
    stmts: tuple[ast.stmt, ...]
    expr: ast.expr
    mt: MiddleType
    owned_temp: str | None = None


@dc.dataclass(slots=True)
class MiddleExprEnv:
    """Per-function state passed explicitly into `MiddleExprLowerer.lower(...)`."""

    var_types: dict[str, MiddleType]
    fn_ns: ta.Mapping[str, ta.Any]
    tracker: OwnedRefScopeTracker
    used_capi_fns: set[str]
    used_capi_vars: set[str]
    used_pyclasses: set[type]
    stmt_temps: list[str]


_PY_BINOP_CAPI: ta.Mapping[type[ast.operator], str] = frozendict({
    ast.Add: 'PyNumber_Add',
    ast.Sub: 'PyNumber_Subtract',
    ast.Mult: 'PyNumber_Multiply',
    ast.Div: 'PyNumber_TrueDivide',
    ast.FloorDiv: 'PyNumber_FloorDivide',
    ast.Mod: 'PyNumber_Remainder',
})


_CMP_CODE_BY_OP: ta.Mapping[type[ast.cmpop], str] = frozendict({
    ast.Lt: 'lt',
    ast.LtE: 'le',
    ast.Eq: 'eq',
    ast.NotEq: 'ne',
    ast.Gt: 'gt',
    ast.GtE: 'ge',
})


##
# Constructor-injected hybrid expression lowerer.


class MiddleExprLowerer:
    """Lowers Python expressions in `@middle` functions to explicit `x.llpy2` ASTs."""

    def __init__(
            self,
            *,
            type_resolver: MiddleTypeResolver,
            config: MiddleConfig | None = None,
    ) -> None:
        super().__init__()

        self._types = type_resolver
        self._cfg = config if config is not None else MiddleConfig()

    def lower(self, node: ast.expr, env: MiddleExprEnv) -> LoweredExpr:
        if isinstance(node, ast.Constant):
            return self._lower_const(node, env)

        if isinstance(node, ast.Name):
            return self._lower_name(node, env)

        if isinstance(node, ast.UnaryOp):
            return self._lower_unary(node, env)

        if isinstance(node, ast.BinOp):
            return self._lower_binop(node, env)

        if isinstance(node, ast.BoolOp):
            return self._lower_boolop(node, env)

        if isinstance(node, ast.Compare):
            return self._lower_compare(node, env)

        if isinstance(node, ast.IfExp):
            return self._lower_ifexp(node, env)

        if isinstance(node, ast.Subscript):
            return self._lower_subscript(node, env)

        if isinstance(node, ast.Attribute):
            return self._lower_attribute(node, env)

        if isinstance(node, ast.Call):
            return self._lower_call(node, env)

        if isinstance(node, ast.List):
            return self._lower_list_lit(node, env)

        if isinstance(node, ast.Dict):
            return self._lower_dict_lit(node, env)

        raise MiddleError(f'unsupported expression in @middle function: {type(node).__name__}')

    def box_to_pyobj(self, lowered: LoweredExpr, env: MiddleExprEnv) -> LoweredExpr:
        """Convert any native scalar `LoweredExpr` into an owned `PyObj`; pass `PyObj` through as-is."""

        if is_pyobj_mt(lowered.mt):
            return lowered

        stmts = list(lowered.stmts)
        tmp = env.tracker.alloc_temp()
        env.stmt_temps.append(tmp)

        if lowered.mt == MT_VOID:
            env.used_capi_vars.add('_Py_NoneStruct')
            env.used_capi_fns.add('Py_NewRef')
            none_ptr = ast_call('cast', ast_name('PyObj'), ast_call('addr_of', ast_name('_Py_NoneStruct')))
            stmts.append(ast.Assign(targets=[ast_name(tmp, store=True)], value=ast_call('Py_NewRef', none_ptr)))
            return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

        if isinstance(lowered.mt, NativeScalarMT):
            if lowered.mt.kind == 'bool':
                env.used_capi_fns.add('PyBool_FromLong')
                arg = ast_call('i64', lowered.expr)
                stmts.append(ast.Assign(targets=[ast_name(tmp, store=True)], value=ast_call('PyBool_FromLong', arg)))

            elif lowered.mt.kind == 'float':
                env.used_capi_fns.add('PyFloat_FromDouble')
                arg = ast_call('f64', lowered.expr)
                stmts.append(ast.Assign(targets=[ast_name(tmp, store=True)], value=ast_call('PyFloat_FromDouble', arg)))

            elif lowered.mt.ll_name == 'u64':
                env.used_capi_fns.add('PyLong_FromUnsignedLongLong')
                stmts.append(ast.Assign(
                    targets=[ast_name(tmp, store=True)],
                    value=ast_call('PyLong_FromUnsignedLongLong', lowered.expr),
                ))

            else:
                env.used_capi_fns.add('PyLong_FromLongLong')
                arg = ast_call('i64', lowered.expr)
                stmts.append(ast.Assign(
                    targets=[ast_name(tmp, store=True)],
                    value=ast_call('PyLong_FromLongLong', arg),
                ))

            stmts.append(env.tracker.emit_null_check(tmp))
            return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

        raise MiddleError(f'cannot box {lowered.mt!r} to PyObj')

    def unbox_to_native(self, lowered: LoweredExpr, dst_mt: NativeScalarMT, env: MiddleExprEnv) -> LoweredExpr:
        """Convert a `PyObj` or native scalar `LoweredExpr` into `dst_mt` with error checking."""

        if isinstance(lowered.mt, NativeScalarMT):
            if lowered.mt == dst_mt:
                return lowered
            return LoweredExpr(
                stmts=lowered.stmts,
                expr=ast_call(dst_mt.ll_name, lowered.expr),
                mt=dst_mt,
            )

        stmts = list(lowered.stmts)
        sc = env.tracker.alloc_scalar_temp('_munb')

        if dst_mt.kind == 'bool':
            env.used_capi_fns.add('PyObject_IsTrue')
            stmts.append(ast.AnnAssign(
                target=ast_name(sc, store=True),
                annotation=ast_name('i32'),
                value=ast_call('PyObject_IsTrue', lowered.expr),
                simple=1,
            ))
            stmts.append(env.tracker.emit_negative_check(sc))
            return LoweredExpr(
                stmts=tuple(stmts),
                expr=ast.Compare(left=ast_name(sc), ops=[ast.NotEq()], comparators=[ast.Constant(0)]),
                mt=MT_BOOL,
            )

        if dst_mt.kind == 'float':
            env.used_capi_fns.add('PyFloat_AsDouble')
            stmts.append(ast.AnnAssign(
                target=ast_name(sc, store=True),
                annotation=ast_name('f64'),
                value=ast_call('PyFloat_AsDouble', lowered.expr),
                simple=1,
            ))
            stmts.append(env.tracker.emit_err_occurred_check())
            return LoweredExpr(stmts=tuple(stmts), expr=ast_name(sc), mt=MT_F64)

        env.used_capi_fns.add('PyLong_AsLongLong')
        stmts.append(ast.AnnAssign(
            target=ast_name(sc, store=True),
            annotation=ast_name('i64'),
            value=ast_call('PyLong_AsLongLong', lowered.expr),
            simple=1,
        ))
        stmts.append(ast.If(
            test=ast.Compare(left=ast_name(sc), ops=[ast.Eq()], comparators=[ast.Constant(-1)]),
            body=[env.tracker.emit_err_occurred_check()],
            orelse=[],
        ))
        expr: ast.expr = ast_name(sc) if dst_mt.ll_name == 'i64' else ast_call(dst_mt.ll_name, ast_name(sc))
        return LoweredExpr(stmts=tuple(stmts), expr=expr, mt=dst_mt)

    def to_condition(self, lowered: LoweredExpr, env: MiddleExprEnv) -> tuple[tuple[ast.stmt, ...], ast.expr]:
        if isinstance(lowered.mt, NativeScalarMT):
            return lowered.stmts, lowered.expr

        unb = self.unbox_to_native(lowered, MT_BOOL, env)
        return unb.stmts, unb.expr

    ##
    # Literal & identifier lowering.

    def _lower_const(self, node: ast.Constant, env: MiddleExprEnv) -> LoweredExpr:
        if isinstance(node.value, bool):
            return LoweredExpr(stmts=(), expr=ast.Constant(node.value), mt=MT_BOOL)

        if isinstance(node.value, int):
            return LoweredExpr(stmts=(), expr=ast.Constant(node.value), mt=MT_I64)

        if isinstance(node.value, float):
            return LoweredExpr(stmts=(), expr=ast.Constant(node.value), mt=MT_F64)

        if node.value is None:
            env.used_capi_vars.add('_Py_NoneStruct')
            env.used_capi_fns.add('Py_NewRef')
            tmp = env.tracker.alloc_temp()
            env.stmt_temps.append(tmp)
            none_ptr = ast_call('cast', ast_name('PyObj'), ast_call('addr_of', ast_name('_Py_NoneStruct')))
            st = ast.Assign(targets=[ast_name(tmp, store=True)], value=ast_call('Py_NewRef', none_ptr))
            return LoweredExpr(stmts=(st,), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

        if isinstance(node.value, str):
            env.used_capi_fns.add('PyUnicode_FromStringAndSize')
            tmp = env.tracker.alloc_temp()
            env.stmt_temps.append(tmp)
            raw_len = len(node.value.encode('utf-8'))
            st_call = ast.Assign(
                targets=[ast_name(tmp, store=True)],
                value=ast_call('PyUnicode_FromStringAndSize', ast_cstr(node.value), ast.Constant(raw_len)),
            )
            return LoweredExpr(
                stmts=(st_call, env.tracker.emit_null_check(tmp)),
                expr=ast_name(tmp),
                mt=MT_STR,
                owned_temp=tmp,
            )

        raise MiddleError(f'unsupported constant in @middle function: {node.value!r}')

    def _lower_name(self, node: ast.Name, env: MiddleExprEnv) -> LoweredExpr:
        if node.id in env.var_types:
            return LoweredExpr(stmts=(), expr=ast_name(node.id), mt=env.var_types[node.id])

        obj = env.fn_ns.get(node.id)
        if isinstance(obj, bool):
            return LoweredExpr(stmts=(), expr=ast.Constant(obj), mt=MT_BOOL)

        if isinstance(obj, int):
            return LoweredExpr(stmts=(), expr=ast.Constant(obj), mt=MT_I64)

        if isinstance(obj, float):
            return LoweredExpr(stmts=(), expr=ast.Constant(obj), mt=MT_F64)

        raise MiddleError(f'undeclared identifier {node.id!r} in @middle function')

    ##
    # Operators & comparisons.

    def _lower_unary(self, node: ast.UnaryOp, env: MiddleExprEnv) -> LoweredExpr:
        op_res = self.lower(node.operand, env)

        if isinstance(node.op, ast.Not):
            c_stmts, c_expr = self.to_condition(op_res, env)
            return LoweredExpr(stmts=c_stmts, expr=ast.UnaryOp(op=ast.Not(), operand=c_expr), mt=MT_BOOL)

        if isinstance(op_res.mt, NativeScalarMT):
            return LoweredExpr(
                stmts=op_res.stmts,
                expr=ast.UnaryOp(op=node.op, operand=op_res.expr),
                mt=op_res.mt,
            )

        if isinstance(node.op, ast.USub):
            env.used_capi_fns.add('PyNumber_Negative')
            tmp = env.tracker.alloc_temp()
            env.stmt_temps.append(tmp)
            stmts = [
                *op_res.stmts,
                ast.Assign(targets=[ast_name(tmp, store=True)], value=ast_call('PyNumber_Negative', op_res.expr)),
                env.tracker.emit_null_check(tmp),
            ]
            return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

        raise MiddleError(f'unsupported unary operator {type(node.op).__name__} on {op_res.mt!r}')

    def _lower_binop(self, node: ast.BinOp, env: MiddleExprEnv) -> LoweredExpr:
        lhs = self.lower(node.left, env)
        rhs = self.lower(node.right, env)

        if isinstance(lhs.mt, NativeScalarMT) and isinstance(rhs.mt, NativeScalarMT):
            if isinstance(node.op, ast.Div):
                l_f = ast_call('f64', lhs.expr)
                r_f = ast_call('f64', rhs.expr)
                return LoweredExpr(
                    stmts=(*lhs.stmts, *rhs.stmts),
                    expr=ast.BinOp(left=l_f, op=ast.Div(), right=r_f),
                    mt=MT_F64,
                )

            out_mt = MT_F64 if (lhs.mt.kind == 'float' or rhs.mt.kind == 'float') else lhs.mt
            return LoweredExpr(
                stmts=(*lhs.stmts, *rhs.stmts),
                expr=ast.BinOp(left=lhs.expr, op=node.op, right=rhs.expr),
                mt=out_mt,
            )

        capi_name = _PY_BINOP_CAPI.get(type(node.op))
        if capi_name is None:
            raise MiddleError(f'unsupported dynamic binary op {type(node.op).__name__}')

        lhs_b = self.box_to_pyobj(lhs, env)
        rhs_b = self.box_to_pyobj(rhs, env)
        env.used_capi_fns.add(capi_name)
        tmp = env.tracker.alloc_temp()
        env.stmt_temps.append(tmp)

        stmts = [
            *lhs_b.stmts,
            *rhs_b.stmts,
            ast.Assign(targets=[ast_name(tmp, store=True)], value=ast_call(capi_name, lhs_b.expr, rhs_b.expr)),
            env.tracker.emit_null_check(tmp),
        ]
        return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

    def _lower_boolop(self, node: ast.BoolOp, env: MiddleExprEnv) -> LoweredExpr:
        is_and = isinstance(node.op, ast.And)
        res_var = env.tracker.alloc_scalar_temp('_mbop')
        stmts: list[ast.stmt] = [
            ast.AnnAssign(
                target=ast_name(res_var, store=True),
                annotation=ast_name('bool_'),
                value=ast.Constant(is_and),
                simple=1,
            ),
        ]

        # Build nested short-circuiting `if` chain so RHS is only evaluated when needed.
        def _build_chain(idx: int) -> list[ast.stmt]:
            val = self.lower(node.values[idx], env)
            c_stmts, c_expr = self.to_condition(val, env)
            body = list(c_stmts)
            body.append(ast.Assign(targets=[ast_name(res_var, store=True)], value=c_expr))
            if idx + 1 < len(node.values):
                test: ast.expr = ast_name(res_var) if is_and else ast.UnaryOp(op=ast.Not(), operand=ast_name(res_var))
                body.append(ast.If(test=test, body=_build_chain(idx + 1), orelse=[]))
            return body

        stmts.extend(_build_chain(0))
        return LoweredExpr(stmts=tuple(stmts), expr=ast_name(res_var), mt=MT_BOOL)

    def _lower_compare(self, node: ast.Compare, env: MiddleExprEnv) -> LoweredExpr:
        if len(node.ops) != 1 or len(node.comparators) != 1:
            raise MiddleError('chained comparisons are not yet supported in @middle functions')

        op = node.ops[0]
        lhs = self.lower(node.left, env)
        rhs = self.lower(node.comparators[0], env)

        if isinstance(op, (ast.Is, ast.IsNot)):
            lhs_b = self.box_to_pyobj(lhs, env)
            rhs_b = self.box_to_pyobj(rhs, env)
            cmp_op: ast.cmpop = ast.Eq() if isinstance(op, ast.Is) else ast.NotEq()
            return LoweredExpr(
                stmts=(*lhs_b.stmts, *rhs_b.stmts),
                expr=ast.Compare(left=ast_as_u64(lhs_b.expr), ops=[cmp_op], comparators=[ast_as_u64(rhs_b.expr)]),
                mt=MT_BOOL,
            )

        if isinstance(op, (ast.In, ast.NotIn)):
            return self._lower_contains(lhs, rhs, negated=isinstance(op, ast.NotIn), env=env)

        if is_native_mt(lhs.mt) and is_native_mt(rhs.mt):
            return LoweredExpr(
                stmts=(*lhs.stmts, *rhs.stmts),
                expr=ast.Compare(left=lhs.expr, ops=[op], comparators=[rhs.expr]),
                mt=MT_BOOL,
            )

        code_key = _CMP_CODE_BY_OP.get(type(op))
        if code_key is None:
            raise MiddleError(f'unsupported comparison op {type(op).__name__}')

        lhs_b = self.box_to_pyobj(lhs, env)
        rhs_b = self.box_to_pyobj(rhs, env)
        env.used_capi_fns.add('PyObject_RichCompareBool')
        rc_var = env.tracker.alloc_scalar_temp('_mrcmp')
        stmts = [
            *lhs_b.stmts,
            *rhs_b.stmts,
            ast.AnnAssign(
                target=ast_name(rc_var, store=True),
                annotation=ast_name('i32'),
                value=ast_call(
                    'PyObject_RichCompareBool',
                    lhs_b.expr,
                    rhs_b.expr,
                    ast.Constant(PY_RICH_CMP_CODES[code_key]),
                ),
                simple=1,
            ),
            env.tracker.emit_negative_check(rc_var),
        ]
        return LoweredExpr(
            stmts=tuple(stmts),
            expr=ast.Compare(left=ast_name(rc_var), ops=[ast.NotEq()], comparators=[ast.Constant(0)]),
            mt=MT_BOOL,
        )

    def _lower_contains(
            self,
            key_l: LoweredExpr,
            container_l: LoweredExpr,
            *,
            negated: bool,
            env: MiddleExprEnv,
    ) -> LoweredExpr:
        key_b = self.box_to_pyobj(key_l, env)
        cont_b = self.box_to_pyobj(container_l, env)
        env.used_capi_fns.add('PyDict_Contains')
        rc_var = env.tracker.alloc_scalar_temp('_mhas')

        stmts = [
            *key_b.stmts,
            *cont_b.stmts,
            ast.AnnAssign(
                target=ast_name(rc_var, store=True),
                annotation=ast_name('i32'),
                value=ast_call('PyDict_Contains', cont_b.expr, key_b.expr),
                simple=1,
            ),
            env.tracker.emit_negative_check(rc_var),
        ]
        cmp_op: ast.cmpop = ast.Eq() if negated else ast.NotEq()
        return LoweredExpr(
            stmts=tuple(stmts),
            expr=ast.Compare(left=ast_name(rc_var), ops=[cmp_op], comparators=[ast.Constant(0)]),
            mt=MT_BOOL,
        )

    def _lower_ifexp(self, node: ast.IfExp, env: MiddleExprEnv) -> LoweredExpr:
        c_stmts, c_expr = self.to_condition(self.lower(node.test, env), env)
        t_res = self.lower(node.body, env)
        f_res = self.lower(node.orelse, env)

        if isinstance(t_res.mt, NativeScalarMT) and isinstance(f_res.mt, NativeScalarMT) and t_res.mt == f_res.mt:
            out_v = env.tracker.alloc_scalar_temp('_mifx')
            stmts: list[ast.stmt] = [
                *c_stmts,
                ast.AnnAssign(
                    target=ast_name(out_v, store=True),
                    annotation=ast_name(t_res.mt.ll_name),
                    value=ast.Constant(0.0 if t_res.mt.kind == 'float' else (False if t_res.mt.kind == 'bool' else 0)),
                    simple=1,
                ),
                ast.If(
                    test=c_expr,
                    body=[*t_res.stmts, ast.Assign(targets=[ast_name(out_v, store=True)], value=t_res.expr)],
                    orelse=[*f_res.stmts, ast.Assign(targets=[ast_name(out_v, store=True)], value=f_res.expr)],
                ),
            ]
            return LoweredExpr(stmts=tuple(stmts), expr=ast_name(out_v), mt=t_res.mt)

        t_b = self.box_to_pyobj(t_res, env)
        f_b = self.box_to_pyobj(f_res, env)
        tmp = env.tracker.alloc_temp()
        env.stmt_temps.append(tmp)

        t_body = list(t_b.stmts) + env.tracker.emit_swap_owned(tmp, t_b.expr, new_is_owned=(t_b.owned_temp is not None))
        if t_b.owned_temp is not None:
            t_body.append(ast.Assign(targets=[ast_name(t_b.owned_temp, store=True)], value=ast_null_pyobj()))

        f_body = list(f_b.stmts) + env.tracker.emit_swap_owned(tmp, f_b.expr, new_is_owned=(f_b.owned_temp is not None))
        if f_b.owned_temp is not None:
            f_body.append(ast.Assign(targets=[ast_name(f_b.owned_temp, store=True)], value=ast_null_pyobj()))

        stmts = [*c_stmts, ast.If(test=c_expr, body=t_body, orelse=f_body)]
        return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

    ##
    # Subscript, attribute, call & container literal lowering (with list/dict/@pyclass fast paths!).

    def _lower_subscript(self, node: ast.Subscript, env: MiddleExprEnv) -> LoweredExpr:
        base = self.box_to_pyobj(self.lower(node.value, env), env)
        idx = self.lower(node.slice, env)
        tmp = env.tracker.alloc_temp()
        env.stmt_temps.append(tmp)

        # Fast path 1: free-threaded `PyList_GetItemRef(xs, idx)` when `xs` is `FastListMT` and `idx` is native int!
        if (
            not self._cfg.no_fast_list and
            isinstance(base.mt, FastListMT) and
            isinstance(idx.mt, NativeScalarMT) and
            idx.mt.kind == 'int'
        ):
            env.used_capi_vars.add('PyList_Type')
            env.used_capi_fns.update(('PyList_GetItemRef', 'PyObject_GetItem', 'PyLong_FromLongLong'))

            idx_i64 = ast_call('i64', idx.expr)
            key_tmp = env.tracker.alloc_temp('_mkey')
            env.stmt_temps.append(key_tmp)

            is_exact_list = ast.Compare(
                left=ast_as_u64(self.ob_type_expr(base.expr)),
                ops=[ast.Eq()],
                comparators=[ast_as_u64(ast_call('addr_of', ast_name('PyList_Type')))],
            )
            fast_guard = ast.BoolOp(
                op=ast.And(),
                values=[
                    is_exact_list,
                    ast.Compare(left=idx_i64, ops=[ast.GtE()], comparators=[ast.Constant(0)]),
                ],
            )
            fast_body: list[ast.stmt] = [
                ast.Assign(
                    targets=[ast_name(tmp, store=True)],
                    value=ast_call('PyList_GetItemRef', base.expr, idx_i64),
                ),
                env.tracker.emit_null_check(tmp),
            ]
            slow_body: list[ast.stmt] = [
                ast.Assign(targets=[ast_name(key_tmp, store=True)], value=ast_call('PyLong_FromLongLong', idx_i64)),
                env.tracker.emit_null_check(key_tmp),
                ast.Assign(
                    targets=[ast_name(tmp, store=True)],
                    value=ast_call('PyObject_GetItem', base.expr, ast_name(key_tmp)),
                ),
                env.tracker.emit_clear_slot(key_tmp),
                env.tracker.emit_null_check(tmp),
            ]
            stmts = [*base.stmts, *idx.stmts, ast.If(test=fast_guard, body=fast_body, orelse=slow_body)]
            return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

        # Fast path 2: free-threaded `PyDict_GetItemRef(d, k, &tmp)` when `d` is `FastDictMT`!
        if not self._cfg.no_fast_dict and isinstance(base.mt, FastDictMT):
            idx_b = self.box_to_pyobj(idx, env)
            env.used_capi_vars.update(('PyDict_Type', 'PyExc_KeyError'))
            env.used_capi_fns.update(('PyDict_GetItemRef', 'PyErr_SetObject', 'PyObject_GetItem'))

            rc_var = env.tracker.alloc_scalar_temp('_mdrc')
            is_exact_dict = ast.Compare(
                left=ast_as_u64(self.ob_type_expr(base.expr)),
                ops=[ast.Eq()],
                comparators=[ast_as_u64(ast_call('addr_of', ast_name('PyDict_Type')))],
            )
            fast_body = [
                ast.AnnAssign(
                    target=ast_name(rc_var, store=True),
                    annotation=ast_name('i32'),
                    value=ast_call('PyDict_GetItemRef', base.expr, idx_b.expr, ast_call('addr_of', ast_name(tmp))),
                    simple=1,
                ),
                env.tracker.emit_negative_check(rc_var),
                ast.If(
                    test=ast.Compare(left=ast_name(rc_var), ops=[ast.Eq()], comparators=[ast.Constant(0)]),
                    body=[
                        ast.Expr(value=ast_call('PyErr_SetObject', ast_name('PyExc_KeyError'), idx_b.expr)),
                        *env.tracker.emit_error_return_stmts(),
                    ],
                    orelse=[],
                ),
            ]
            slow_body = [
                ast.Assign(
                    targets=[ast_name(tmp, store=True)],
                    value=ast_call('PyObject_GetItem', base.expr, idx_b.expr),
                ),
                env.tracker.emit_null_check(tmp),
            ]
            stmts = [*base.stmts, *idx_b.stmts, ast.If(test=is_exact_dict, body=fast_body, orelse=slow_body)]
            return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

        # Generic fallback: `PyObject_GetItem(base, idx)`.
        idx_b = self.box_to_pyobj(idx, env)
        env.used_capi_fns.add('PyObject_GetItem')
        stmts = [
            *base.stmts,
            *idx_b.stmts,
            ast.Assign(targets=[ast_name(tmp, store=True)], value=ast_call('PyObject_GetItem', base.expr, idx_b.expr)),
            env.tracker.emit_null_check(tmp),
        ]
        return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

    def _lower_attribute(self, node: ast.Attribute, env: MiddleExprEnv) -> LoweredExpr:
        base = self.lower(node.value, env)

        # Fast path: direct native C-struct field load on known `@cpy.pyclass` (ZERO C-API overhead!).
        if (
            not self._cfg.no_fast_pyclass and
            isinstance(base.mt, PyClassMT) and
            node.attr in base.mt.field_types
        ):
            env.used_pyclasses.add(base.mt.cls)
            f_mt = base.mt.field_types[node.attr]
            ptr_cast = ast_call(
                'cast',
                ast.Subscript(value=ast_name('Ptr'), slice=ast_name(base.mt.cls_name), ctx=ast.Load()),
                base.expr,
            )
            field_expr = ast.Attribute(
                value=ast.Attribute(value=ptr_cast, attr='deref', ctx=ast.Load()),
                attr=node.attr,
                ctx=ast.Load(),
            )
            return LoweredExpr(stmts=base.stmts, expr=field_expr, mt=f_mt)

        base_b = self.box_to_pyobj(base, env)
        env.used_capi_fns.add('PyObject_GetAttrString')
        tmp = env.tracker.alloc_temp()
        env.stmt_temps.append(tmp)
        stmts = [
            *base_b.stmts,
            ast.Assign(
                targets=[ast_name(tmp, store=True)],
                value=ast_call('PyObject_GetAttrString', base_b.expr, ast_cstr(node.attr)),
            ),
            env.tracker.emit_null_check(tmp),
        ]
        return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

    def _lower_call(self, node: ast.Call, env: MiddleExprEnv) -> LoweredExpr:
        if node.keywords:
            raise MiddleError('keyword arguments in calls are not yet supported in @middle functions')

        # 1. Built-in `len(x)` with fast `PyList_Size` path.
        if isinstance(node.func, ast.Name) and node.func.id == 'len' and len(node.args) == 1:
            return self.lower_len(node.args[0], env)

        # 2. Built-in `isinstance(x, PyClass)` -> O(1) `ob_type == __llpy2_cls_type_<Name>`.
        if isinstance(node.func, ast.Name) and node.func.id == 'isinstance' and len(node.args) == 2:
            return self._lower_isinstance(node.args[0], node.args[1], env)

        # 3. Explicit native conversions (`i64(x)`, `f64(x)`, `bool_(x)`, `int(x)`, `float(x)`, `bool(x)`).
        if isinstance(node.func, ast.Name) and len(node.args) == 1:
            conv_map: dict[str, NativeScalarMT] = {
                'i64': MT_I64,
                'int': MT_I64,
                'f64': MT_F64,
                'float': MT_F64,
                'bool_': MT_BOOL,
                'bool': MT_BOOL,
            }
            if node.func.id in conv_map:
                arg_l = self.lower(node.args[0], env)
                return self.unbox_to_native(arg_l, conv_map[node.func.id], env)

        # 4. Fast `xs.append(v)` on `FastListMT`.
        if (
            not self._cfg.no_fast_list and
            isinstance(node.func, ast.Attribute) and
            node.func.attr == 'append' and
            len(node.args) == 1
        ):
            recv = self.lower(node.func.value, env)
            if isinstance(recv.mt, FastListMT):
                arg_b = self.box_to_pyobj(self.lower(node.args[0], env), env)
                env.used_capi_fns.add('PyList_Append')
                rc_var = env.tracker.alloc_scalar_temp('_mapp')
                stmts = [
                    *recv.stmts,
                    *arg_b.stmts,
                    ast.AnnAssign(
                        target=ast_name(rc_var, store=True),
                        annotation=ast_name('i32'),
                        value=ast_call('PyList_Append', recv.expr, arg_b.expr),
                        simple=1,
                    ),
                    env.tracker.emit_negative_check(rc_var),
                ]
                return LoweredExpr(stmts=tuple(stmts), expr=ast.Constant(None), mt=MT_VOID)

        # 5. General dynamic Python callable via `PyObject_Vectorcall`.
        return self._lower_vectorcall(node.func, node.args, env)

    def lower_len(self, arg_node: ast.expr, env: MiddleExprEnv) -> LoweredExpr:
        arg_b = self.box_to_pyobj(self.lower(arg_node, env), env)
        out_var = env.tracker.alloc_scalar_temp('_mlen')
        stmts = list(arg_b.stmts)

        if not self._cfg.no_fast_list and isinstance(arg_b.mt, FastListMT):
            env.used_capi_vars.add('PyList_Type')
            env.used_capi_fns.update(('PyList_Size', 'PyObject_Length'))
            is_exact_list = ast.Compare(
                left=ast_as_u64(self.ob_type_expr(arg_b.expr)),
                ops=[ast.Eq()],
                comparators=[ast_as_u64(ast_call('addr_of', ast_name('PyList_Type')))],
            )
            stmts.append(ast.AnnAssign(
                target=ast_name(out_var, store=True),
                annotation=ast_name('i64'),
                value=ast.Constant(0),
                simple=1,
            ))
            stmts.append(ast.If(
                test=is_exact_list,
                body=[ast.Assign(targets=[ast_name(out_var, store=True)], value=ast_call('PyList_Size', arg_b.expr))],
                orelse=[
                    ast.Assign(targets=[ast_name(out_var, store=True)], value=ast_call('PyObject_Length', arg_b.expr)),
                ],
            ))
            stmts.append(env.tracker.emit_negative_check(out_var))
            return LoweredExpr(stmts=tuple(stmts), expr=ast_name(out_var), mt=MT_I64)

        env.used_capi_fns.add('PyObject_Length')
        stmts.append(ast.AnnAssign(
            target=ast_name(out_var, store=True),
            annotation=ast_name('i64'),
            value=ast_call('PyObject_Length', arg_b.expr),
            simple=1,
        ))
        stmts.append(env.tracker.emit_negative_check(out_var))
        return LoweredExpr(stmts=tuple(stmts), expr=ast_name(out_var), mt=MT_I64)

    def _lower_isinstance(self, obj_node: ast.expr, cls_node: ast.expr, env: MiddleExprEnv) -> LoweredExpr:
        obj_l = self.lower(obj_node, env)
        if not isinstance(cls_node, ast.Name):
            raise MiddleError('isinstance() second arg in @middle must be a type name')

        pm = self._types.lookup_pyclass(cls_node.id, env.fn_ns)
        if pm is not None:
            env.used_pyclasses.add(pm.cls)
            obj_b = self.box_to_pyobj(obj_l, env)
            type_sym = f'__llpy2_cls_type_{pm.cls_name}'
            return LoweredExpr(
                stmts=obj_b.stmts,
                expr=ast.Compare(
                    left=ast_as_u64(self.ob_type_expr(obj_b.expr)),
                    ops=[ast.Eq()],
                    comparators=[ast_as_u64(ast_name(type_sym))],
                ),
                mt=MT_BOOL,
            )

        builtin_type_syms = {
            'list': 'PyList_Type',
            'dict': 'PyDict_Type',
            'int': 'PyLong_Type',
            'float': 'PyFloat_Type',
            'str': 'PyUnicode_Type',
        }
        if cls_node.id in builtin_type_syms:
            c_sym = builtin_type_syms[cls_node.id]
            env.used_capi_vars.add(c_sym)
            obj_b = self.box_to_pyobj(obj_l, env)
            return LoweredExpr(
                stmts=obj_b.stmts,
                expr=ast.Compare(
                    left=ast_as_u64(self.ob_type_expr(obj_b.expr)),
                    ops=[ast.Eq()],
                    comparators=[ast_as_u64(ast_call('addr_of', ast_name(c_sym)))],
                ),
                mt=MT_BOOL,
            )

        raise MiddleError(f'unsupported isinstance() target {cls_node.id!r} in @middle function')

    def _lower_vectorcall(self, func_node: ast.expr, arg_nodes: list[ast.expr], env: MiddleExprEnv) -> LoweredExpr:
        callee_b = self.box_to_pyobj(self.lower(func_node, env), env)
        lowered_args = [self.box_to_pyobj(self.lower(a, env), env) for a in arg_nodes]
        env.used_capi_fns.add('PyObject_Vectorcall')

        stmts: list[ast.stmt] = [*callee_b.stmts]
        for la in lowered_args:
            stmts.extend(la.stmts)

        nargs = len(lowered_args)
        tmp = env.tracker.alloc_temp()
        env.stmt_temps.append(tmp)

        if nargs == 0:
            argv_ptr: ast.expr = ast_call(
                'cast',
                ast.Subscript(value=ast_name('Ptr'), slice=ast_name('PyObj'), ctx=ast.Load()),
                ast.Constant(0),
            )
        else:
            arr_var = env.tracker.alloc_scalar_temp('_margv')
            arr_ty = ast.Subscript(
                value=ast_name('Array'),
                slice=ast.Tuple(elts=[ast_name('PyObj'), ast.Constant(nargs)], ctx=ast.Load()),
                ctx=ast.Load(),
            )
            stmts.append(ast.AnnAssign(
                target=ast_name(arr_var, store=True),
                annotation=arr_ty,
                value=ast_call('zero_init', arr_ty),
                simple=1,
            ))
            for idx, la in enumerate(lowered_args):
                stmts.append(ast.Assign(
                    targets=[ast.Subscript(value=ast_name(arr_var), slice=ast.Constant(idx), ctx=ast.Store())],
                    value=la.expr,
                ))
            argv_ptr = ast_call(
                'cast',
                ast.Subscript(value=ast_name('Ptr'), slice=ast_name('PyObj'), ctx=ast.Load()),
                ast_name(arr_var),
            )

        stmts.append(ast.Assign(
            targets=[ast_name(tmp, store=True)],
            value=ast_call(
                'PyObject_Vectorcall',
                callee_b.expr,
                argv_ptr,
                ast_call('u64', ast.Constant(nargs)),
                ast_null_pyobj(),
            ),
        ))
        stmts.append(env.tracker.emit_null_check(tmp))
        return LoweredExpr(stmts=tuple(stmts), expr=ast_name(tmp), mt=MT_OBJ, owned_temp=tmp)

    def _lower_list_lit(self, node: ast.List, env: MiddleExprEnv) -> LoweredExpr:
        env.used_capi_fns.update(('PyList_New', 'PyList_SetItem', 'Py_IncRef'))
        lst_tmp = env.tracker.alloc_temp('_mlst')
        env.stmt_temps.append(lst_tmp)

        stmts: list[ast.stmt] = [
            ast.Assign(
                targets=[ast_name(lst_tmp, store=True)],
                value=ast_call('PyList_New', ast.Constant(len(node.elts))),
            ),
            env.tracker.emit_null_check(lst_tmp),
        ]

        for idx, elt in enumerate(node.elts):
            ev = self.box_to_pyobj(self.lower(elt, env), env)
            stmts.extend(ev.stmts)
            if ev.owned_temp is not None:
                # `PyList_SetItem` steals the reference! Clear temp ownership right after transfer.
                stmts.append(ast.Expr(value=ast_call('PyList_SetItem', ast_name(lst_tmp), ast.Constant(idx), ev.expr)))
                stmts.append(ast.Assign(targets=[ast_name(ev.owned_temp, store=True)], value=ast_null_pyobj()))
            else:
                stmts.append(ast.Expr(value=ast_call('Py_IncRef', ev.expr)))
                stmts.append(ast.Expr(value=ast_call('PyList_SetItem', ast_name(lst_tmp), ast.Constant(idx), ev.expr)))

        return LoweredExpr(stmts=tuple(stmts), expr=ast_name(lst_tmp), mt=MT_LIST, owned_temp=lst_tmp)

    def _lower_dict_lit(self, node: ast.Dict, env: MiddleExprEnv) -> LoweredExpr:
        env.used_capi_fns.update(('PyDict_New', 'PyDict_SetItem'))
        dict_tmp = env.tracker.alloc_temp('_mdct')
        env.stmt_temps.append(dict_tmp)

        stmts: list[ast.stmt] = [
            ast.Assign(targets=[ast_name(dict_tmp, store=True)], value=ast_call('PyDict_New')),
            env.tracker.emit_null_check(dict_tmp),
        ]

        for k_node, v_node in zip(node.keys, node.values):
            if k_node is None:
                raise MiddleError('dict unpacking (`{**d}`) is not yet supported in @middle functions')

            kv = self.box_to_pyobj(self.lower(k_node, env), env)
            vv = self.box_to_pyobj(self.lower(v_node, env), env)
            rc_var = env.tracker.alloc_scalar_temp('_mdset')
            stmts.extend(kv.stmts)
            stmts.extend(vv.stmts)
            stmts.append(ast.AnnAssign(
                target=ast_name(rc_var, store=True),
                annotation=ast_name('i32'),
                value=ast_call('PyDict_SetItem', ast_name(dict_tmp), kv.expr, vv.expr),
                simple=1,
            ))
            stmts.append(env.tracker.emit_negative_check(rc_var))

        return LoweredExpr(stmts=tuple(stmts), expr=ast_name(dict_tmp), mt=MT_DICT, owned_temp=dict_tmp)

    def ob_type_expr(self, pyobj_expr: ast.expr) -> ast.expr:
        ptr_cast = ast_call(
            'cast',
            ast.Subscript(value=ast_name('Ptr'), slice=ast_name('PyObject'), ctx=ast.Load()),
            pyobj_expr,
        )
        return ast.Attribute(
            value=ast.Attribute(value=ptr_cast, attr='deref', ctx=ast.Load()),
            attr='ob_type',
            ctx=ast.Load(),
        )
