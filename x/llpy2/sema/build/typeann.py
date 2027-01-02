"""
Type annotation, descriptor, and constant-integer resolution for `x.llpy2.sema.build`.
"""
import ast
import inspect
import types as pytypes
import typing as ta

from paal.tools.c.types import RecordRefType

from ...enums import EnumSpec
from ...enums import get_enum_spec
from ...errors import SemaError
from ...types import SCALAR_TYPES
from ...types import LlGenericAlias
from ...types import StructSpec
from ...types import get_struct_spec
from ..enums import EnumInstantiator
from ..enums import InstantiatedEnum
from ..types import S_NONE
from ..types import S_VOID
from ..types import ArraySType
from ..types import AtomicSType
from ..types import FnPtrSType
from ..types import InstantiatedStruct
from ..types import NullableSType
from ..types import PtrSType
from ..types import RefSType
from ..types import SemaTypeSystem
from ..types import SFuncSig
from ..types import StructSType
from ..types import SType
from ..types import TypeParamSType
from ..types import scalar_name_to_stype
from ..unions import SumTypeRegistry


##
# Namespace construction helpers.


def build_fn_ns(fn_obj: pytypes.FunctionType) -> dict[str, ta.Any]:
    ns: dict[str, ta.Any] = dict(SCALAR_TYPES)
    ns.update(fn_obj.__globals__)

    if fn_obj.__closure__ and fn_obj.__code__.co_freevars:
        for k, cell in zip(fn_obj.__code__.co_freevars, fn_obj.__closure__):
            try:
                ns[k] = cell.cell_contents
            except ValueError:
                pass

    return ns


def struct_module_ns(spec: StructSpec) -> dict[str, ta.Any]:
    mod = inspect.getmodule(spec.cls)
    ns: dict[str, ta.Any] = dict(SCALAR_TYPES)

    if mod is not None:
        ns.update(vars(mod))

    ns[spec.name] = spec.cls
    return ns


def enum_module_ns(spec: EnumSpec) -> dict[str, ta.Any]:
    mod = inspect.getmodule(spec.cls)
    ns: dict[str, ta.Any] = dict(SCALAR_TYPES)

    if mod is not None:
        ns.update(vars(mod))

    ns[spec.name] = spec.cls
    return ns


def contains_tparam(ty: SType) -> bool:
    if isinstance(ty, TypeParamSType):
        return True

    if isinstance(ty, (PtrSType, RefSType, ArraySType, AtomicSType, NullableSType)):
        return contains_tparam(ty.elem)

    if isinstance(ty, StructSType):
        return any(contains_tparam(a) for a in ty.type_args)

    return False


##
# Constructor-injected type annotation & generic instantiation resolver.


class TypeAnnotationResolver:
    """Resolves AST annotations, runtime descriptors, generic structs/enums, and compile-time integer constants."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            enums: EnumInstantiator,
            sums: SumTypeRegistry,
            c_consts: ta.Mapping[str, int] = (),  # type: ignore[assignment]
    ) -> None:
        super().__init__()

        self._types = types
        self._enums = enums
        self._sums = sums
        self._c_consts: ta.Mapping[str, int] = c_consts or {}

    def instantiate_struct(
            self,
            spec: StructSpec,
            type_args: ta.Sequence[SType],
            ns: ta.Mapping[str, ta.Any],
    ) -> InstantiatedStruct:
        merged_ns = struct_module_ns(spec)
        merged_ns.update(ns)
        return self._types.instantiate_struct(
            spec,
            type_args,
            merged_ns,
            self.resolve_descriptor,
        )

    def instantiate_enum(
            self,
            spec: EnumSpec,
            type_args: ta.Sequence[SType],
            ns: ta.Mapping[str, ta.Any],
    ) -> InstantiatedEnum:
        merged_ns = enum_module_ns(spec)
        merged_ns.update(ns)
        return self._enums.instantiate(
            spec,
            type_args,
            merged_ns,
            self.resolve_descriptor,
        )

    def resolve_enum_descriptor(
            self,
            desc: ta.Any,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
    ) -> SType | None:
        if isinstance(desc, LlGenericAlias):
            if (esp := get_enum_spec(desc.origin)) is not None:
                targs = tuple(self.resolve_descriptor(a, ns, type_env) for a in desc.args)
                return self.instantiate_enum(esp, targs, ns).stype
            return None

        if isinstance(desc, EnumSpec):
            return self.instantiate_enum(desc, (), ns).stype

        if (esp := get_enum_spec(desc)) is not None:
            if esp.type_params:
                if all(tp in type_env for tp in esp.type_params):
                    targs = tuple(type_env[tp] for tp in esp.type_params)
                    return self.instantiate_enum(esp, targs, ns).stype
                raise SemaError(f'generic enum {esp.name!r} used without type arguments')
            return self.instantiate_enum(esp, (), ns).stype

        origin = ta.get_origin(desc)
        if origin is not None and (esp := get_enum_spec(origin)) is not None:
            targs = tuple(self.resolve_descriptor(a, ns, type_env) for a in ta.get_args(desc))
            return self.instantiate_enum(esp, targs, ns).stype

        return None

    def resolve_descriptor(
            self,
            desc: ta.Any,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
    ) -> SType:
        return self._types.descriptor_to_stype(desc, ns, type_env, self.resolve_type_str)

    def resolve_type_str(
            self,
            text: str,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
            *,
            const_locals: ta.Mapping[str, int | float | bool] = (),  # type: ignore[assignment]
    ) -> SType:
        if text in type_env:
            return type_env[text]

        if (sc := scalar_name_to_stype(text)) is not None:
            return sc

        if (st := self._types.lookup_struct(text)) is not None:
            return st

        try:
            node = ast.parse(text, mode='eval').body
        except SyntaxError as exc:
            raise SemaError(f'invalid type annotation string {text!r}: {exc}') from exc

        return self.resolve_ann(node, ns, type_env, const_locals=const_locals)

    def resolve_ann(
            self,
            ann: ast.expr | None,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
            *,
            allow_unresolved_tparams: bool = False,
            const_locals: ta.Mapping[str, int | float | bool] = (),  # type: ignore[assignment]
    ) -> SType:
        if ann is None:
            return S_VOID

        if isinstance(ann, ast.Constant) and ann.value is None:
            return S_VOID

        if isinstance(ann, ast.Constant) and isinstance(ann.value, str):
            return self.resolve_type_str(ann.value, ns, type_env, const_locals=const_locals)

        if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
            variants = self._collect_bitor_ann_variants(
                ann,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            return self._sums.make_union(variants)

        if isinstance(ann, ast.Name):
            return self._resolve_name_ann(
                ann.id,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
            )

        if isinstance(ann, ast.Attribute):
            if isinstance(ann.value, ast.Name) and isinstance(ns.get(ann.value.id), pytypes.ModuleType):
                mod_obj = ns[ann.value.id]
                if hasattr(mod_obj, ann.attr):
                    return self.resolve_descriptor(getattr(mod_obj, ann.attr), ns, type_env)

        if isinstance(ann, ast.Subscript):
            sub_ty = self._resolve_subscript_ann(
                ann,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            if sub_ty is not None:
                return sub_ty

        try:
            desc = eval(compile(ast.Expression(ann), '<ann>', 'eval'), {}, dict(ns))  # noqa: S307
            return self.resolve_descriptor(desc, ns, type_env)
        except Exception as exc:
            raise SemaError(f'cannot resolve annotation {ast.dump(ann)}: {exc}') from exc

    def _collect_bitor_ann_variants(
            self,
            node: ast.expr,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
            *,
            allow_unresolved_tparams: bool,
            const_locals: ta.Mapping[str, int | float | bool],
    ) -> list[SType]:
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            left = self._collect_bitor_ann_variants(
                node.left,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            right = self._collect_bitor_ann_variants(
                node.right,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            return left + right

        if (
            (isinstance(node, ast.Constant) and node.value is None) or
            (isinstance(node, ast.Name) and node.id == 'None')
        ):
            return [S_NONE]

        return [self.resolve_ann(
            node,
            ns,
            type_env,
            allow_unresolved_tparams=allow_unresolved_tparams,
            const_locals=const_locals,
        )]

    def _resolve_name_ann(
            self,
            name: str,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
            *,
            allow_unresolved_tparams: bool,
    ) -> SType:
        if name in type_env:
            return type_env[name]

        if (sc := scalar_name_to_stype(name)) is not None:
            return sc

        if (st := self._types.lookup_struct(name)) is not None:
            return st

        if name in ns:
            obj = ns[name]
            if isinstance(obj, ta.TypeVar):
                if obj.__name__ in type_env:
                    return type_env[obj.__name__]
                if allow_unresolved_tparams:
                    return TypeParamSType(obj.__name__)
                raise SemaError(f'unresolved generic type parameter {obj.__name__!r}')

            if (sp := get_struct_spec(obj)) is not None:
                if sp.type_params:
                    if all(tp in type_env for tp in sp.type_params):
                        targs = tuple(type_env[tp] for tp in sp.type_params)
                        return self.instantiate_struct(sp, targs, ns).stype
                    raise SemaError(f'generic struct {sp.name!r} used without type arguments')
                return self.instantiate_struct(sp, (), ns).stype

            if (esp := get_enum_spec(obj)) is not None:
                if esp.type_params:
                    if all(tp in type_env for tp in esp.type_params):
                        targs = tuple(type_env[tp] for tp in esp.type_params)
                        return self.instantiate_enum(esp, targs, ns).stype
                    raise SemaError(f'generic enum {esp.name!r} used without type arguments')
                return self.instantiate_enum(esp, (), ns).stype

            return self.resolve_descriptor(obj, ns, type_env)

        if allow_unresolved_tparams:
            return TypeParamSType(name)

        raise SemaError(f'unknown llpy2 type name: {name!r}')

    def _resolve_subscript_ann(
            self,
            ann: ast.Subscript,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
            *,
            allow_unresolved_tparams: bool,
            const_locals: ta.Mapping[str, int | float | bool],
    ) -> SType | None:
        head = (
            ann.value.id if isinstance(ann.value, ast.Name)
            else (ann.value.attr if isinstance(ann.value, ast.Attribute) else None)
        )

        if head == 'Optional':
            inner = self.resolve_ann(
                ann.slice,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            return self._sums.make_union((S_NONE, inner))

        if head == 'Union':
            slice_elts = ann.slice.elts if isinstance(ann.slice, ast.Tuple) else [ann.slice]
            variants = [
                S_NONE
                if (isinstance(el, ast.Constant) and el.value is None) or (isinstance(el, ast.Name) and el.id == 'None')
                else self.resolve_ann(
                    el,
                    ns,
                    type_env,
                    allow_unresolved_tparams=allow_unresolved_tparams,
                    const_locals=const_locals,
                )
                for el in slice_elts
            ]
            return self._sums.make_union(variants)

        if head in ('Ptr', 'ConstPtr'):
            inner = self.resolve_ann(
                ann.slice,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            return PtrSType(inner, is_const=(head == 'ConstPtr'))

        if head in ('Ref', 'MutRef'):
            inner = self.resolve_ann(
                ann.slice,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            return RefSType(inner, is_mut=(head == 'MutRef'))

        if head == 'Atomic':
            inner = self.resolve_ann(
                ann.slice,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            return AtomicSType(inner)

        if head == 'Array' and isinstance(ann.slice, ast.Tuple) and len(ann.slice.elts) == 2:
            elem = self.resolve_ann(
                ann.slice.elts[0],
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            n_val = self.eval_const_int(ann.slice.elts[1], ns, const_locals=const_locals)
            return ArraySType(elem, n_val)

        if head == 'FnPtr' and isinstance(ann.slice, ast.Tuple) and len(ann.slice.elts) == 2:
            pnode, rnode = ann.slice.elts
            pelts = pnode.elts if isinstance(pnode, (ast.List, ast.Tuple)) else [pnode]
            ptys = tuple(
                (
                    None,
                    self.resolve_ann(
                        pe,
                        ns,
                        type_env,
                        allow_unresolved_tparams=allow_unresolved_tparams,
                        const_locals=const_locals,
                    ),
                )
                for pe in pelts
            )
            rty = self.resolve_ann(
                rnode,
                ns,
                type_env,
                allow_unresolved_tparams=allow_unresolved_tparams,
                const_locals=const_locals,
            )
            return FnPtrSType(SFuncSig(params=ptys, ret=rty))

        sp = self.lookup_struct_spec_expr(ann.value, ns)
        if sp is not None:
            slice_elts = ann.slice.elts if isinstance(ann.slice, ast.Tuple) else [ann.slice]
            targs = tuple(
                self.resolve_ann(
                    el,
                    ns,
                    type_env,
                    allow_unresolved_tparams=allow_unresolved_tparams,
                    const_locals=const_locals,
                )
                for el in slice_elts
            )
            if allow_unresolved_tparams and any(contains_tparam(ta_) for ta_ in targs):
                dummy_ref = RecordRefType(record_id=-1, tag=sp.name, is_union=sp.is_union)
                return StructSType(
                    name=sp.name,
                    record_ref=dummy_ref,
                    affine=sp.affine or sp.region,
                    borrow=sp.borrow,
                    region=sp.region,
                    is_union=sp.is_union,
                    type_args=targs,
                    origin_name=sp.name,
                )
            return self.instantiate_struct(sp, targs, ns).stype

        esp = self.lookup_enum_spec_expr(ann.value, ns)
        if esp is not None:
            slice_elts = ann.slice.elts if isinstance(ann.slice, ast.Tuple) else [ann.slice]
            targs = tuple(
                self.resolve_ann(
                    el,
                    ns,
                    type_env,
                    allow_unresolved_tparams=allow_unresolved_tparams,
                    const_locals=const_locals,
                )
                for el in slice_elts
            )
            if allow_unresolved_tparams and any(contains_tparam(ta_) for ta_ in targs):
                dummy_ref = RecordRefType(record_id=-1, tag=esp.name, is_union=False)
                return StructSType(
                    name=esp.name,
                    record_ref=dummy_ref,
                    affine=esp.affine,
                    borrow=esp.borrow,
                    is_enum=True,
                    type_args=targs,
                    origin_name=esp.name,
                )
            return self.instantiate_enum(esp, targs, ns).stype

        return None

    def lookup_struct_spec_expr(self, node: ast.expr, ns: ta.Mapping[str, ta.Any]) -> StructSpec | None:
        if isinstance(node, ast.Name):
            if (tmpl := self._types.lookup_template(node.id)) is not None:
                return tmpl
            return get_struct_spec(ns.get(node.id))

        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod = ns.get(node.value.id)
            if isinstance(mod, pytypes.ModuleType) and hasattr(mod, node.attr):
                return get_struct_spec(getattr(mod, node.attr))

        return None

    def lookup_enum_spec_expr(self, node: ast.expr, ns: ta.Mapping[str, ta.Any]) -> EnumSpec | None:
        if isinstance(node, ast.Name):
            if (tmpl := self._enums.lookup_template(node.id)) is not None:
                return tmpl
            return get_enum_spec(ns.get(node.id))

        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod = ns.get(node.value.id)
            if isinstance(mod, pytypes.ModuleType) and hasattr(mod, node.attr):
                return get_enum_spec(getattr(mod, node.attr))

        return None

    def eval_const_int(
            self,
            node: ast.expr,
            ns: ta.Mapping[str, ta.Any],
            *,
            const_locals: ta.Mapping[str, int | float | bool] = (),  # type: ignore[assignment]
    ) -> int:
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return int(node.value)

        if isinstance(node, ast.Subscript):
            head = (
                node.value.id if isinstance(node.value, ast.Name)
                else (node.value.attr if isinstance(node.value, ast.Attribute) else None)
            )
            if head == 'Literal':
                return self.eval_const_int(node.slice, ns, const_locals=const_locals)

        if isinstance(node, ast.Name):
            if const_locals and node.id in const_locals:
                return int(const_locals[node.id])
            if node.id in self._c_consts:
                return self._c_consts[node.id]
            if node.id in ns and isinstance(ns[node.id], int):
                return int(ns[node.id])

        try:
            val = eval(compile(ast.Expression(node), '<const>', 'eval'), {}, dict(ns))  # noqa: S307
        except (NameError, SyntaxError, TypeError, ValueError, AttributeError) as exc:
            raise SemaError(f'expected compile-time integer constant: {ast.dump(node)}') from exc

        if ta.get_origin(val) is ta.Literal:
            largs = ta.get_args(val)
            if len(largs) == 1 and isinstance(largs[0], int):
                return int(largs[0])

        if isinstance(val, int):
            return int(val)

        raise SemaError(f'expected compile-time integer constant: {ast.dump(node)}')
