"""
Generic type-parameter extraction, AST caching, and type-argument unification/inference for `x.llpy2.sema`.

Supports both Python 3.15 PEP 695 generics (`class Vec[T]:`, `def swap[T](...):`) and classic `ta.TypeVar` /
`ta.Generic[T]`, plus compile-time `type[T]` parameters (`def alloc[T](self: Ref[Arena], ty: type[T]) -> MutRef[T]:`).
"""
import ast
import inspect
import textwrap
import types
import typing as ta

from paal.utils import dataclasses as dc

from ..errors import SemaError
from ..types import StructSpec
from .nodes import SourceSpan
from .types import ArraySType
from .types import AtomicSType
from .types import FnPtrSType
from .types import PtrSType
from .types import RefSType
from .types import StructSType
from .types import SType
from .types import TypeParamSType


##
# Cached AST parsing (shared by AOT, MIR fast-path, and Simulator).


_AST_CACHE: dict[types.FunctionType, tuple[ast.FunctionDef, str]] = {}


def get_cached_ast(fn: types.FunctionType) -> tuple[ast.FunctionDef, str]:
    """Parse and cache `(ast.FunctionDef, filename)` for a Python function object."""

    attached = getattr(fn, '__llpy2_ast__', None)
    if attached is not None:
        return attached

    cached = _AST_CACHE.get(fn)
    if cached is not None:
        return cached

    src = textwrap.dedent(inspect.getsource(fn))
    filename = inspect.getsourcefile(fn) or '<llpy2>'
    _, start_line = inspect.getsourcelines(fn)
    tree = ast.parse(src, filename=filename)
    ast.increment_lineno(tree, start_line - 1)

    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            res = (node, filename)
            _AST_CACHE[fn] = res
            return res

    raise SemaError(f'could not locate FunctionDef AST for {fn.__qualname__}')


def span_of(node: ast.AST, filename: str) -> SourceSpan:
    return SourceSpan(
        filename=filename,
        lineno=getattr(node, 'lineno', 0),
        col_offset=getattr(node, 'col_offset', 0),
    )


##
# Generic template parameter inspection.


@dc.dataclass(frozen=True, slots=True)
class TypeArgParamInfo:
    """Describes a compile-time `ty: type[T]` parameter omitted from runtime ABI arguments."""

    param_index: int
    param_name: str
    type_var_name: str


def extract_fn_type_params(fdef: ast.FunctionDef, ns: ta.Mapping[str, ta.Any]) -> tuple[str, ...]:
    """Collect PEP 695 `def f[T, U](...)` and classic `TypeVar` parameter names referenced in a function signature."""

    names: list[str] = []

    for tp in getattr(fdef, 'type_params', ()):
        if isinstance(tp, ast.TypeVar) and tp.name not in names:
            names.append(tp.name)

    def scan_ann(node: ast.AST | None) -> None:
        if node is None:
            return
        for child in ast.walk(node):
            if isinstance(child, ast.Name) and child.id not in names:
                obj = ns.get(child.id)
                if isinstance(obj, ta.TypeVar):
                    names.append(child.id)

    for arg in fdef.args.args:
        scan_ann(arg.annotation)
    scan_ann(fdef.returns)

    return tuple(names)


def detect_type_value_param(ann: ast.expr | None) -> str | None:
    """If `ann` is `type[T]` or `ta.Type[T]`, return `'T'`; otherwise `None`."""

    if not isinstance(ann, ast.Subscript):
        return None

    head = (
        ann.value.id if isinstance(ann.value, ast.Name)
        else (ann.value.attr if isinstance(ann.value, ast.Attribute) else None)
    )
    if head not in ('type', 'Type'):
        return None

    if isinstance(ann.slice, ast.Name):
        return ann.slice.id

    return None


def find_type_value_params(fdef: ast.FunctionDef, skip_first: bool = False) -> tuple[TypeArgParamInfo, ...]:
    out: list[TypeArgParamInfo] = []
    start = 1 if skip_first else 0
    for idx, arg in enumerate(fdef.args.args[start:], start=start):
        tvar = detect_type_value_param(arg.annotation)
        if tvar is not None:
            out.append(TypeArgParamInfo(
                param_index=idx,
                param_name=arg.arg,
                type_var_name=tvar,
            ))
    return tuple(out)


##
# Type pattern unification for generic function & struct-constructor type-argument inference.


def unify_stype(
        pattern: SType,
        concrete: SType,
        bindings: dict[str, SType],
        *,
        allow_ptr_ref_coerce: bool = True,
) -> None:
    """Unify a template `SType` (containing `TypeParamSType`) against a concrete argument `SType`."""

    if isinstance(pattern, TypeParamSType):
        existing = bindings.get(pattern.name)
        if existing is None:
            bindings[pattern.name] = concrete
        elif existing != concrete:
            raise SemaError(
                f'conflicting inferred types for type parameter {pattern.name!r}: '
                f'{existing!r} vs {concrete!r}',
            )
        return

    if isinstance(pattern, PtrSType):
        if isinstance(concrete, PtrSType):
            unify_stype(pattern.elem, concrete.elem, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)
            return

        if allow_ptr_ref_coerce and isinstance(concrete, RefSType):
            unify_stype(pattern.elem, concrete.elem, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)
            return

        if isinstance(concrete, ArraySType):
            unify_stype(pattern.elem, concrete.elem, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)
            return

        return

    if isinstance(pattern, RefSType):
        if isinstance(concrete, (RefSType, PtrSType)):
            unify_stype(pattern.elem, concrete.elem, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)
            return
        # Value argument passed to a `Ref[T]` parameter (e.g. struct method or borrowed arg).
        unify_stype(pattern.elem, concrete, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)
        return

    if isinstance(pattern, ArraySType) and isinstance(concrete, ArraySType):
        unify_stype(pattern.elem, concrete.elem, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)
        return

    if isinstance(pattern, AtomicSType) and isinstance(concrete, AtomicSType):
        unify_stype(pattern.elem, concrete.elem, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)
        return

    if isinstance(pattern, StructSType) and isinstance(concrete, StructSType):
        if (pattern.origin_name or pattern.name) == (concrete.origin_name or concrete.name):
            for pa, ca in zip(pattern.type_args, concrete.type_args):
                unify_stype(pa, ca, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)

        return

    if isinstance(pattern, FnPtrSType) and isinstance(concrete, FnPtrSType):
        for (_, pp), (_, cp) in zip(pattern.sig.params, concrete.sig.params):
            unify_stype(pp, cp, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)

        unify_stype(pattern.sig.ret, concrete.sig.ret, bindings, allow_ptr_ref_coerce=allow_ptr_ref_coerce)


def struct_template_has_params(spec: StructSpec) -> bool:
    return bool(spec.type_params)
