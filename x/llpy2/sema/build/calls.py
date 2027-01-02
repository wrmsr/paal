"""
Call resolution, method dispatch, struct/enum construction, and generic call monomorphization for `x.llpy2.sema`.
"""
import ast
import enum as py_enum
import types as pytypes
import typing as ta

from paal.tools.c.types import C_INT
from paal.utils import check
from paal.utils import dataclasses as dc

from ...decls import ExternFn
from ...decls import FnMeta
from ...decls import get_borrows_from
from ...decls import get_fn_meta
from ...decls import get_raises
from ...decls import is_consume_method
from ...errors import SemaError
from ...types import StructSpec
from ...types import get_struct_spec
from ..astcache import AstSourceCache
from ..enums import EnumInstantiator
from ..enums import InstantiatedEnum
from ..generics import TypeArgParamInfo
from ..generics import extract_fn_type_params
from ..generics import find_type_value_params
from ..generics import unify_stype
from ..nodes import SAddrOf
from ..nodes import SCall
from ..nodes import SConst
from ..nodes import SExpr
from ..nodes import SFieldInit
from ..nodes import SIndirectCall
from ..nodes import SIntrinsicCall
from ..nodes import SourceSpan
from ..nodes import SStructInit
from ..types import S_NONE
from ..types import S_U32
from ..types import FnPtrSType
from ..types import InstantiatedStruct
from ..types import PtrSType
from ..types import RefSType
from ..types import ScalarSType
from ..types import SemaTypeSystem
from ..types import SFuncSig
from ..types import StructSType
from ..types import SType
from ..types import VoidSType
from ..types import mangle_generic
from ..types import scalar_name_to_stype
from ..types import strip_atomic_st
from ..unions import SumTypeRegistry
from .intrinsics import ExprLowering
from .intrinsics import IntrinsicBuilder
from .registry import FunctionScope
from .registry import ModuleRegistry
from .registry import root_var_name
from .sumops import build_isinstance_expr
from .sumops import coerce_to_expected
from .typeann import TypeAnnotationResolver
from .typeann import build_fn_ns
from .typeann import struct_module_ns


##


class CallBuilder:
    """Lowers direct, indirect, generic, static/instance method, struct/enum ctor, and intrinsic calls."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            enums: EnumInstantiator,
            sums: SumTypeRegistry,
            registry: ModuleRegistry,
            type_ann: TypeAnnotationResolver,
            ast_cache: AstSourceCache,
            intrinsics: IntrinsicBuilder,
    ) -> None:
        super().__init__()

        self._types = types
        self._enums = enums
        self._sums = sums
        self._registry = registry
        self._type_ann = type_ann
        self._ast_cache = ast_cache
        self._intrinsics = intrinsics

    def _coerce_call_args(
            self,
            args: ta.Sequence[SExpr],
            sig: SFuncSig,
            sp: SourceSpan,
    ) -> tuple[SExpr, ...]:
        out: list[SExpr] = []
        for idx, arg in enumerate(args):
            if idx < len(sig.params):
                _, pty = sig.params[idx]
                out.append(coerce_to_expected(arg, pty, sp, self._sums))
            else:
                out.append(arg)
        return tuple(out)

    def _check_call_raises(
            self,
            callee_name: str,
            raises: tuple[SType, ...],
            scope: FunctionScope,
            sp: SourceSpan,
    ) -> None:
        for ety in raises:
            if not scope.can_raise(ety):
                raise SemaError(
                    f'{sp.fmt()}: unhandled error {ety!r} from call to {callee_name!r}; '
                    f'catch it with `try/except` or declare `@raises(...)` on the caller',
                )

    def build_call(
            self,
            node: ast.Call,
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SExpr:
        if isinstance(node.func, ast.Attribute):
            return self._build_attr_call(node.func, node.args, node.keywords, sp, scope, exprs)

        if isinstance(node.func, ast.Subscript):
            return self._build_subscript_call(node.func, node.args, node.keywords, sp, scope, exprs)

        if not isinstance(node.func, ast.Name):
            raise SemaError(f'{sp.fmt()}: unsupported call target in llpy2: {ast.dump(node.func)}')

        return self._build_named_call(
            node.func.id,
            node.args,
            node.keywords,
            sp,
            scope,
            exprs,
            callee_node=node.func,
        )

    def _build_attr_call(
            self,
            func: ast.Attribute,
            args: list[ast.expr],
            keywords: list[ast.keyword],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SExpr:
        if (
            isinstance(func.value, ast.Name) and
            func.value.id not in scope.locals and
            func.value.id not in self._registry.globals_map and
            isinstance(scope.ns.get(func.value.id), pytypes.ModuleType)
        ):
            return self._build_named_call(
                func.attr,
                args,
                keywords,
                sp,
                scope,
                exprs,
                mod=scope.ns[func.value.id],
            )

        static_target = self._try_resolve_static_method_target(func.value, scope)
        if static_target is not None:
            return self._build_static_method_call(static_target, func.attr, args, sp, scope, exprs)

        enum_target = self._try_resolve_static_enum_target(func.value, scope)
        if enum_target is not None:
            return self._build_enum_attr_call(enum_target, func.attr, args, sp, scope, exprs)

        obj_expr = exprs.build_expr(func.value, scope)
        return self._build_instance_method_call(obj_expr, func.attr, args, sp, scope, exprs)

    def _build_subscript_call(
            self,
            func: ast.Subscript,
            args: list[ast.expr],
            keywords: list[ast.keyword],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SExpr:
        if (sp_spec := self._type_ann.lookup_struct_spec_expr(func.value, scope.ns)) is not None:
            slice_elts = func.slice.elts if isinstance(func.slice, ast.Tuple) else [func.slice]
            targs = tuple(
                self._type_ann.resolve_ann(el, scope.ns, scope.type_env, const_locals=scope.const_locals)
                for el in slice_elts
            )
            inst = self._type_ann.instantiate_struct(sp_spec, targs, scope.ns)
            return self._build_struct_init(inst, args, keywords, sp, scope, exprs)

        if (gfn := self._lookup_generic_fn_expr(func.value, scope)) is not None:
            slice_elts = func.slice.elts if isinstance(func.slice, ast.Tuple) else [func.slice]
            targs = tuple(
                self._type_ann.resolve_ann(el, scope.ns, scope.type_env, const_locals=scope.const_locals)
                for el in slice_elts
            )
            return self._build_generic_fn_call(gfn, targs, args, sp, scope, exprs)

        dst_ty = self._type_ann.resolve_ann(func, scope.ns, scope.type_env, const_locals=scope.const_locals)
        val = exprs.build_expr(args[0], scope)
        return self._intrinsics.make_cast(val, dst_ty, sp)

    def _try_resolve_static_method_target(
            self,
            node: ast.expr,
            scope: FunctionScope,
    ) -> InstantiatedStruct | None:
        if isinstance(node, ast.Name):
            if node.id in scope.locals or node.id in self._registry.globals_map:
                return None

            if (spec := self._type_ann.lookup_struct_spec_expr(node, scope.ns)) is not None:
                if spec.type_params:
                    if all(tp in scope.type_env for tp in spec.type_params):
                        targs = tuple(scope.type_env[tp] for tp in spec.type_params)
                        return self._type_ann.instantiate_struct(spec, targs, scope.ns)
                    raise SemaError(f'generic struct {spec.name!r} static method call needs explicit type arguments')
                return self._type_ann.instantiate_struct(spec, (), scope.ns)

            return None

        if isinstance(node, ast.Subscript):
            if (spec := self._type_ann.lookup_struct_spec_expr(node.value, scope.ns)) is not None:
                slice_elts = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
                targs = tuple(
                    self._type_ann.resolve_ann(el, scope.ns, scope.type_env, const_locals=scope.const_locals)
                    for el in slice_elts
                )
                return self._type_ann.instantiate_struct(spec, targs, scope.ns)

        return None

    def _try_resolve_static_enum_target(
            self,
            node: ast.expr,
            scope: FunctionScope,
    ) -> InstantiatedEnum | None:
        if isinstance(node, ast.Name):
            if node.id in scope.locals or node.id in self._registry.globals_map:
                return None

            if (esp := self._type_ann.lookup_enum_spec_expr(node, scope.ns)) is not None:
                if esp.type_params:
                    if all(tp in scope.type_env for tp in esp.type_params):
                        targs = tuple(scope.type_env[tp] for tp in esp.type_params)
                        return self._type_ann.instantiate_enum(esp, targs, scope.ns)
                    raise SemaError(f'generic enum {esp.name!r} constructor/method needs explicit type arguments')
                return self._type_ann.instantiate_enum(esp, (), scope.ns)

            return None

        if isinstance(node, ast.Subscript):
            if (esp := self._type_ann.lookup_enum_spec_expr(node.value, scope.ns)) is not None:
                slice_elts = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
                targs = tuple(
                    self._type_ann.resolve_ann(el, scope.ns, scope.type_env, const_locals=scope.const_locals)
                    for el in slice_elts
                )
                return self._type_ann.instantiate_enum(esp, targs, scope.ns)

        return None

    def _build_enum_attr_call(
            self,
            einst: InstantiatedEnum,
            attr_name: str,
            raw_args: list[ast.expr],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SExpr:
        if (vspec := einst.variant_by_name(attr_name)) is not None:
            field_inits: list[SFieldInit] = [
                SFieldInit(
                    name='_tag',
                    offset=0,
                    ty=S_U32,
                    value=SConst(ty=S_U32, span=sp, value=vspec.tag, cval=vspec.tag),
                ),
            ]

            if vspec.is_unit:
                if raw_args:
                    raise SemaError(f'{sp.fmt()}: unit variant {einst.name}.{attr_name}() takes no arguments')
            else:
                if len(raw_args) != 1:
                    raise SemaError(
                        f'{sp.fmt()}: variant {einst.name}.{attr_name}() expects 1 payload argument, '
                        f'got {len(raw_args)}',
                    )
                pty = check.not_none(vspec.payload_ty)
                pval = exprs.build_expr(raw_args[0], scope)
                field_inits.append(SFieldInit(
                    name=attr_name,
                    offset=vspec.payload_offset,
                    ty=pty,
                    value=pval,
                ))

            return SStructInit(
                ty=einst.stype,
                span=sp,
                struct_name=einst.name,
                field_inits=tuple(field_inits),
            )

        mfn = einst.spec.static_methods.get(attr_name)
        if not isinstance(mfn, pytypes.FunctionType):
            raise SemaError(f'{sp.fmt()}: enum {einst.name!r} has no variant or static method {attr_name!r}')

        return self._build_type_static_call(
            owner_name=einst.name,
            spec_name=einst.spec.name,
            spec_cls=einst.spec.cls,
            inst_type_env=einst.type_env,
            method_name=attr_name,
            mfn=mfn,
            raw_args=raw_args,
            sp=sp,
            scope=scope,
            exprs=exprs,
        )

    def _build_static_method_call(
            self,
            inst: InstantiatedStruct,
            method_name: str,
            raw_args: list[ast.expr],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SCall:
        mfn = inst.spec.static_methods.get(method_name)
        if not isinstance(mfn, pytypes.FunctionType):
            raise SemaError(f'{sp.fmt()}: struct {inst.name!r} has no static method {method_name!r}')

        return self._build_type_static_call(
            owner_name=inst.name,
            spec_name=inst.spec.name,
            spec_cls=inst.spec.cls,
            inst_type_env=inst.type_env,
            method_name=method_name,
            mfn=mfn,
            raw_args=raw_args,
            sp=sp,
            scope=scope,
            exprs=exprs,
        )

    def _build_type_static_call(
            self,
            *,
            owner_name: str,
            spec_name: str,
            spec_cls: type,
            inst_type_env: ta.Mapping[str, SType],
            method_name: str,
            mfn: pytypes.FunctionType,
            raw_args: list[ast.expr],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SCall:
        fdef, filename = self._ast_cache.get(mfn)
        ns = build_fn_ns(mfn)
        ns[spec_name] = spec_cls

        base_env = dict(inst_type_env)
        extra_tparams = tuple(tp for tp in extract_fn_type_params(fdef, ns) if tp not in base_env)
        tv_params = find_type_value_params(fdef, skip_first=False)

        call_env, rt_args, skip_names, tv_aliases = self._bind_call_generics(
            fdef=fdef,
            ns=ns,
            base_env=base_env,
            extra_tparams=extra_tparams,
            explicit_targs=(),
            tv_params=tv_params,
            raw_args=raw_args,
            param_offset=0,
            sp=sp,
            scope=scope,
            exprs=exprs,
        )

        extra_vals = tuple(call_env[tp] for tp in extra_tparams)
        ir_name = mangle_generic(f'{owner_name}__{method_name}', extra_vals)
        sig = self._registry.enqueue_fn(
            ir_name=ir_name,
            fn_obj=mfn,
            fdef=fdef,
            filename=filename,
            ns=ns,
            type_env=call_env,
            meta=FnMeta(
                fn=mfn,
                export=False,
                inline=True,
                borrows_from=get_borrows_from(mfn),
                raises=get_raises(mfn),
            ),
            fn_spec={},
            is_method=False,
            is_raii_exit=False,
            default_self_ty=None,
            skip_param_names=skip_names,
            type_param_aliases=tv_aliases,
        )
        entry = self._registry.fn_sigs[ir_name]
        self._check_call_raises(ir_name, entry.sig.raises, scope, sp)
        return SCall(
            ty=sig.ret,
            span=sp,
            callee_name=ir_name,
            args=self._coerce_call_args(rt_args, sig, sp),
            callee_sig=sig,
            is_extern=False,
            is_method=False,
            borrows_from=entry.borrows_from,
            raises=entry.sig.raises,
        )

    def _build_instance_method_call(
            self,
            obj_expr: SExpr,
            method_name: str,
            raw_args: list[ast.expr],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SCall:
        oty = strip_atomic_st(obj_expr.ty)
        if isinstance(oty, (PtrSType, RefSType)) and isinstance(oty.elem, StructSType):
            st = oty.elem
            self_arg = obj_expr
        elif isinstance(oty, StructSType):
            st = oty
            self_arg = SAddrOf(ty=RefSType(st, is_mut=True), span=sp, target=obj_expr)
        else:
            raise SemaError(f'{sp.fmt()}: cannot call method {method_name!r} on non-struct type {oty!r}')

        inst = self._types.get_instantiated(st.name)
        if inst is not None:
            methods_map = inst.spec.methods
            spec_name = inst.spec.name
            spec_cls = inst.spec.cls
            inst_type_env = inst.type_env
        elif (einst := self._enums.lookup_enum(st.name)) is not None:
            methods_map = einst.spec.methods
            spec_name = einst.spec.name
            spec_cls = einst.spec.cls
            inst_type_env = einst.type_env
        else:
            raise SemaError(f'{sp.fmt()}: type {st.name!r} has no @ll.struct or @ll.enum definition')

        mfn = methods_map.get(method_name)
        if not isinstance(mfn, pytypes.FunctionType):
            raise SemaError(f'{sp.fmt()}: type {st.name!r} has no method {method_name!r}')

        fdef, filename = self._ast_cache.get(mfn)
        ns = build_fn_ns(mfn)
        ns[spec_name] = spec_cls

        base_env = dict(inst_type_env)
        extra_tparams = tuple(tp for tp in extract_fn_type_params(fdef, ns) if tp not in base_env)
        tv_params = find_type_value_params(fdef, skip_first=True)

        if extra_tparams or tv_params:
            call_env, rt_args, skip_names, tv_aliases = self._bind_call_generics(
                fdef=fdef,
                ns=ns,
                base_env=base_env,
                extra_tparams=extra_tparams,
                explicit_targs=(),
                tv_params=tv_params,
                raw_args=raw_args,
                param_offset=1,
                sp=sp,
                scope=scope,
                exprs=exprs,
            )
            extra_vals = tuple(call_env[tp] for tp in extra_tparams)
            ir_name = mangle_generic(f'{st.name}__{method_name}', extra_vals)
            self._registry.enqueue_fn(
                ir_name=ir_name,
                fn_obj=mfn,
                fdef=fdef,
                filename=filename,
                ns=ns,
                type_env=call_env,
                meta=FnMeta(
                    fn=mfn,
                    export=False,
                    inline=True,
                    borrows_from=get_borrows_from(mfn),
                    consumes_self=is_consume_method(mfn),
                    raises=get_raises(mfn),
                ),
                fn_spec={},
                is_method=True,
                is_raii_exit=False,
                default_self_ty=RefSType(st, is_mut=False),
                skip_param_names=skip_names,
                type_param_aliases=tv_aliases,
            )
            all_args = (self_arg, *rt_args)
        else:
            ir_name = f'{st.name}__{method_name}'
            if ir_name not in self._registry.fn_sigs:
                self._registry.enqueue_fn(
                    ir_name=ir_name,
                    fn_obj=mfn,
                    fdef=fdef,
                    filename=filename,
                    ns=ns,
                    type_env=base_env,
                    meta=FnMeta(
                        fn=mfn,
                        export=False,
                        inline=True,
                        borrows_from=get_borrows_from(mfn),
                        consumes_self=is_consume_method(mfn),
                        raises=get_raises(mfn),
                    ),
                    fn_spec={},
                    is_method=True,
                    is_raii_exit=(method_name == '__exit__'),
                    default_self_ty=RefSType(st, is_mut=False),
                )
            all_args = (self_arg, *(exprs.build_expr(a, scope) for a in raw_args))

        entry = self._registry.fn_sigs[ir_name]
        if entry.mutates_self and scope.is_method and root_var_name(obj_expr) == 'self':
            scope.mutates_self = True

        self._check_call_raises(entry.ir_name, entry.sig.raises, scope, sp)
        return SCall(
            ty=entry.sig.ret,
            span=sp,
            callee_name=entry.ir_name,
            args=self._coerce_call_args(all_args, entry.sig, sp),
            callee_sig=entry.sig,
            is_extern=entry.is_extern,
            is_method=True,
            consumes_self=entry.consumes_self,
            mutates_self=entry.mutates_self,
            borrows_from=entry.borrows_from,
            raises=entry.sig.raises,
        )

    def _lookup_generic_fn_expr(self, node: ast.expr, scope: FunctionScope) -> pytypes.FunctionType | None:
        if isinstance(node, ast.Name):
            if node.id in self._registry.fn_templates:
                return self._registry.fn_templates[node.id]
            obj = scope.ns.get(node.id)
            if isinstance(obj, pytypes.FunctionType) and get_fn_meta(obj) is not None:
                return obj
        return None

    def _build_generic_fn_call(
            self,
            fn_obj: pytypes.FunctionType,
            explicit_targs: tuple[SType, ...],
            raw_args: list[ast.expr],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SCall:
        meta = get_fn_meta(fn_obj) or FnMeta(fn=fn_obj)
        fdef, filename = self._ast_cache.get(fn_obj)
        ns = build_fn_ns(fn_obj)
        tparams = extract_fn_type_params(fdef, ns)
        tv_params = find_type_value_params(fdef, skip_first=False)

        call_env, rt_args, skip_names, tv_aliases = self._bind_call_generics(
            fdef=fdef,
            ns=ns,
            base_env={},
            extra_tparams=tparams,
            explicit_targs=explicit_targs,
            tv_params=tv_params,
            raw_args=raw_args,
            param_offset=0,
            sp=sp,
            scope=scope,
            exprs=exprs,
        )
        tvals = tuple(call_env[tp] for tp in tparams)
        base_name = meta.symbol_name or fn_obj.__name__
        ir_name = mangle_generic(base_name, tvals)

        sig = self._registry.enqueue_fn(
            ir_name=ir_name,
            fn_obj=fn_obj,
            fdef=fdef,
            filename=filename,
            ns=ns,
            type_env=call_env,
            meta=dc.replace(meta, export=False, inline=True),
            fn_spec={},
            is_method=False,
            is_raii_exit=False,
            default_self_ty=None,
            skip_param_names=skip_names,
            type_param_aliases=tv_aliases,
        )
        entry = self._registry.fn_sigs[ir_name]
        self._check_call_raises(ir_name, entry.sig.raises, scope, sp)
        return SCall(
            ty=sig.ret,
            span=sp,
            callee_name=ir_name,
            args=self._coerce_call_args(rt_args, sig, sp),
            callee_sig=sig,
            is_extern=False,
            borrows_from=entry.borrows_from,
            raises=entry.sig.raises,
        )

    def _bind_call_generics(
            self,
            *,
            fdef: ast.FunctionDef,
            ns: ta.Mapping[str, ta.Any],
            base_env: dict[str, SType],
            extra_tparams: tuple[str, ...],
            explicit_targs: tuple[SType, ...],
            tv_params: tuple[TypeArgParamInfo, ...],
            raw_args: list[ast.expr],
            param_offset: int,
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> tuple[dict[str, SType], list[SExpr], frozenset[str], dict[str, SType]]:
        bindings = dict(base_env)

        if explicit_targs:
            if len(explicit_targs) != len(extra_tparams):
                raise SemaError(
                    f'{sp.fmt()}: {fdef.name!r} expects {len(extra_tparams)} type arg(s), got {len(explicit_targs)}',
                )
            bindings.update(zip(extra_tparams, explicit_targs))

        tv_by_call_idx = {tv.param_index - param_offset: tv for tv in tv_params}
        skip_names = frozenset(tv.param_name for tv in tv_params)
        tv_aliases: dict[str, SType] = {}

        rt_args: list[SExpr] = []
        rt_param_indices: list[int] = []
        for call_idx, arg_node in enumerate(raw_args):
            if call_idx in tv_by_call_idx:
                tv = tv_by_call_idx[call_idx]
                resolved = self._type_ann.resolve_ann(
                    arg_node,
                    scope.ns,
                    scope.type_env,
                    const_locals=scope.const_locals,
                )
                bindings[tv.type_var_name] = resolved
                tv_aliases[tv.param_name] = resolved
            else:
                rt_args.append(exprs.build_expr(arg_node, scope))
                rt_param_indices.append(call_idx + param_offset)

        missing = [tp for tp in extra_tparams if tp not in bindings]
        if missing:
            for p_idx, arg_expr in zip(rt_param_indices, rt_args):
                if p_idx < len(fdef.args.args):
                    ann = fdef.args.args[p_idx].annotation
                    pat_ty = self._type_ann.resolve_ann(ann, ns, bindings, allow_unresolved_tparams=True)
                    unify_stype(pat_ty, arg_expr.ty, bindings)

        still_missing = [tp for tp in extra_tparams if tp not in bindings]
        if still_missing:
            raise SemaError(f'{sp.fmt()}: could not infer type parameter(s) {still_missing} for {fdef.name!r}')

        return bindings, rt_args, skip_names, tv_aliases

    def _build_named_call(
            self,
            name: str,
            args: list[ast.expr],
            keywords: list[ast.keyword],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
            *,
            mod: pytypes.ModuleType | None = None,
            callee_node: ast.expr | None = None,
    ) -> SExpr:
        if name == 'isinstance' and mod is None:
            if len(args) != 2:
                raise SemaError(f'{sp.fmt()}: isinstance(val, Type) expects 2 arguments')
            subj = exprs.build_expr(args[0], scope)
            t_node = args[1]
            t_elts = t_node.elts if isinstance(t_node, ast.Tuple) else [t_node]
            target_tys: list[SType] = []
            for te in t_elts:
                if (
                    (isinstance(te, ast.Constant) and te.value is None) or
                    (isinstance(te, ast.Name) and te.id == 'None')
                ):
                    target_tys.append(S_NONE)
                elif (
                    (sp_spec := self._type_ann.lookup_struct_spec_expr(te, scope.ns)) is not None and
                    sp_spec.type_params
                ):
                    from .sumops import sum_variants_of
                    sv = sum_variants_of(subj.ty, self._sums) or (subj.ty,)
                    for cv in sv:
                        inner_cv = cv.elem if isinstance(cv, (RefSType, PtrSType)) else cv
                        if isinstance(inner_cv, StructSType) and inner_cv.origin_name == sp_spec.name:
                            target_tys.append(cv)
                else:
                    target_tys.append(
                        self._type_ann.resolve_ann(te, scope.ns, scope.type_env, const_locals=scope.const_locals),
                    )
            return build_isinstance_expr(subj, target_tys, sp, self._sums)

        if (sc := scalar_name_to_stype(name)) is not None and not isinstance(sc, VoidSType):
            return self._intrinsics.make_cast(exprs.build_expr(args[0], scope), sc, sp)

        if name in self._registry.intrinsics:
            ispec = self._registry.intrinsics[name]
            n_const = ispec.num_const_args
            split = len(args) - n_const
            rt_args = tuple(exprs.build_expr(a, scope) for a in (args[:split] if n_const else args))
            c_args = (
                tuple(
                    self._type_ann.eval_const_int(a, scope.ns, const_locals=scope.const_locals)
                    for a in args[split:]
                )
                if n_const
                else ()
            )
            return SIntrinsicCall(ty=ispec.ret_ty, span=sp, name=ispec.name, args=rt_args, const_args=c_args)

        intr = self._intrinsics.try_build(name, args, sp, scope, exprs)
        if intr is not None:
            return intr

        obj = getattr(mod, name, None) if mod is not None else scope.ns.get(name)
        if isinstance(obj, type) and issubclass(obj, py_enum.IntEnum) and len(args) == 1:
            members = tuple((m.name, int(m.value)) for m in obj)
            ety = ScalarSType(obj.__name__, C_INT, enum_members=members)
            return self._intrinsics.make_cast(exprs.build_expr(args[0], scope), ety, sp)

        if (st_spec := get_struct_spec(obj)) is not None:
            if st_spec.type_params:
                inst = self._infer_generic_struct_ctor(st_spec, args, keywords, sp, scope, exprs)
            else:
                inst = self._type_ann.instantiate_struct(st_spec, (), scope.ns)
            return self._build_struct_init(inst, args, keywords, sp, scope, exprs)

        if name in self._registry.fn_templates:
            return self._build_generic_fn_call(self._registry.fn_templates[name], (), args, sp, scope, exprs)

        if name in self._registry.fn_sigs:
            entry = self._registry.fn_sigs[name]
            if entry.is_extern:
                self._registry.mark_extern_symbol(entry.ir_name)
            self._check_call_raises(entry.ir_name, entry.sig.raises, scope, sp)
            built_args = tuple(exprs.build_expr(a, scope) for a in args)
            return SCall(
                ty=entry.sig.ret,
                span=sp,
                callee_name=entry.ir_name,
                args=self._coerce_call_args(built_args, entry.sig, sp),
                callee_sig=entry.sig,
                is_extern=entry.is_extern,
                consumes_self=entry.consumes_self,
                mutates_self=entry.mutates_self,
                borrows_from=entry.borrows_from,
                raises=entry.sig.raises,
                cc=entry.cc,
            )

        if isinstance(obj, pytypes.FunctionType) and (meta := get_fn_meta(obj)) is not None:
            fdef, filename = self._ast_cache.get(obj)
            ns = build_fn_ns(obj)
            if extract_fn_type_params(fdef, ns) or find_type_value_params(fdef):
                self._registry.register_fn_template(obj.__name__, obj)
                return self._build_generic_fn_call(obj, (), args, sp, scope, exprs)

            ir_name = meta.symbol_name or obj.__name__
            self._registry.enqueue_fn(
                ir_name=ir_name,
                fn_obj=obj,
                fdef=fdef,
                filename=filename,
                ns=ns,
                type_env={},
                meta=meta,
                fn_spec={},
                is_method=False,
                is_raii_exit=False,
                default_self_ty=None,
            )
            entry = self._registry.fn_sigs[ir_name]
            self._check_call_raises(entry.ir_name, entry.sig.raises, scope, sp)
            built_args = tuple(exprs.build_expr(a, scope) for a in args)
            return SCall(
                ty=entry.sig.ret,
                span=sp,
                callee_name=entry.ir_name,
                args=self._coerce_call_args(built_args, entry.sig, sp),
                callee_sig=entry.sig,
                is_extern=entry.is_extern,
                consumes_self=entry.consumes_self,
                mutates_self=entry.mutates_self,
                borrows_from=entry.borrows_from,
                raises=entry.sig.raises,
            )

        if isinstance(obj, ExternFn):
            sig = self._registry.register_extern_fn(obj, scope.ns)
            self._registry.mark_extern_symbol(obj.name)
            built_args = tuple(exprs.build_expr(a, scope) for a in args)
            return SCall(
                ty=sig.ret,
                span=sp,
                callee_name=obj.name,
                args=self._coerce_call_args(built_args, sig, sp),
                callee_sig=sig,
                is_extern=True,
                cc=obj.cc,
            )

        if name in self._registry.c_funcs:
            sig = self._registry.c_funcs[name]
            self._registry.mark_extern_symbol(name, sig=sig)
            built_args = tuple(exprs.build_expr(a, scope) for a in args)
            return SCall(
                ty=sig.ret,
                span=sp,
                callee_name=name,
                args=self._coerce_call_args(built_args, sig, sp),
                callee_sig=sig,
                is_extern=True,
            )

        if callee_node is not None and (name in scope.locals or name in self._registry.globals_map):
            fn_val = exprs.build_lval(callee_node, scope)
            fty = strip_atomic_st(fn_val.ty)
            if isinstance(fty, FnPtrSType):
                built_args = tuple(exprs.build_expr(a, scope) for a in args)
                return SIndirectCall(
                    ty=fty.sig.ret,
                    span=sp,
                    callee=fn_val,
                    args=self._coerce_call_args(built_args, fty.sig, sp),
                    callee_sig=fty.sig,
                )

        raise SemaError(f'{sp.fmt()}: unknown call target in llpy2: {name!r}')

    def _infer_generic_struct_ctor(
            self,
            spec: StructSpec,
            args: list[ast.expr],
            keywords: list[ast.keyword],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> InstantiatedStruct:
        bindings: dict[str, SType] = {}
        ns = struct_module_ns(spec)
        ns.update(scope.ns)

        pos_exprs = [exprs.build_expr(a, scope) for a in args]
        kw_exprs = {kw.arg: exprs.build_expr(kw.value, scope) for kw in keywords if kw.arg is not None}

        for idx, arg_expr in enumerate(pos_exprs):
            if idx < len(spec.fields):
                pat = self._resolve_field_pattern(spec.fields[idx].type_expr, ns)
                unify_stype(pat, arg_expr.ty, bindings)

        fields_by_name = {f.name: f for f in spec.fields}
        for kname, arg_expr in kw_exprs.items():
            if kname in fields_by_name:
                pat = self._resolve_field_pattern(fields_by_name[kname].type_expr, ns)
                unify_stype(pat, arg_expr.ty, bindings)

        missing = [tp for tp in spec.type_params if tp not in bindings]
        if missing:
            raise SemaError(f'{sp.fmt()}: could not infer type parameter(s) {missing} for struct {spec.name!r}')

        targs = tuple(bindings[tp] for tp in spec.type_params)
        return self._type_ann.instantiate_struct(spec, targs, scope.ns)

    def _resolve_field_pattern(self, type_expr: ta.Any, ns: ta.Mapping[str, ta.Any]) -> SType:
        if isinstance(type_expr, str):
            node = ast.parse(type_expr, mode='eval').body
            return self._type_ann.resolve_ann(node, ns, {}, allow_unresolved_tparams=True)
        return self._type_ann.resolve_descriptor(type_expr, ns, {})

    def _build_struct_init(
            self,
            inst: InstantiatedStruct,
            args: list[ast.expr],
            keywords: list[ast.keyword],
            sp: SourceSpan,
            scope: FunctionScope,
            exprs: ExprLowering,
    ) -> SStructInit:
        fields_by_name = {fname: (off, fty) for fname, off, fty in inst.fields}
        inits: list[SFieldInit] = []

        for idx, arg in enumerate(args):
            if idx >= len(inst.spec.fields):
                raise SemaError(f'{sp.fmt()}: too many positional args to {inst.name}()')
            fname = inst.spec.fields[idx].name
            off, fty = fields_by_name[fname]
            val = coerce_to_expected(exprs.build_expr(arg, scope), fty, sp, self._sums)
            inits.append(SFieldInit(name=fname, offset=off, ty=fty, value=val))

        for kw in keywords:
            if kw.arg is None or kw.arg not in fields_by_name:
                raise SemaError(f'{sp.fmt()}: unknown field {kw.arg!r} in {inst.name}()')
            off, fty = fields_by_name[kw.arg]
            val = coerce_to_expected(exprs.build_expr(kw.value, scope), fty, sp, self._sums)
            inits.append(SFieldInit(name=kw.arg, offset=off, ty=fty, value=val))

        return SStructInit(
            ty=inst.stype,
            span=sp,
            struct_name=inst.name,
            field_inits=tuple(inits),
        )
