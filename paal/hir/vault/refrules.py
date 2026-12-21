"""Declarative compiled dispatch rules for `ObjRef` resolution (`resolve_ref`)."""
import struct
import sys
import types
import typing as ta

from ..matching import CompiledMatcher
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher
from .keys import code_digest
from .refs import _CELL_TYPE
from .refs import _SGA_TYPE
from .refs import SINGLETON_BY_NAME
from .refs import CellContentsRef
from .refs import CodeConstRef
from .refs import CodeNameRef
from .refs import CodeSelfRef
from .refs import DictItemRef
from .refs import FuncClosureCellRef
from .refs import FuncCodeRef
from .refs import FuncDefaultsRef
from .refs import FuncKwDefaultsRef
from .refs import InstanceSlotAttrRef
from .refs import ModuleAttrRef
from .refs import ModuleDictRef
from .refs import ModuleRef
from .refs import ObjTypeRef
from .refs import OwnBuiltinsDictRef
from .refs import OwnGlobalAttrRef
from .refs import OwnGlobalsDictRef
from .refs import PrimitiveRef
from .refs import QualnameRef
from .refs import ResolveContext
from .refs import ResolveError
from .refs import SingletonRef
from .refs import TupleItemRef
from .refs import TypeAttrRef
from .refs import _safe_type_dict
from .refs import _unwrap_descriptor
from .refs import resolve_ref


##


_MISSING: object = object()


def _r_code_self(ctx: ResolveContext, _ref: CodeSelfRef) -> object:
    return ctx.code


def _r_code_const(ctx: ResolveContext, ref: CodeConstRef) -> object:
    cur: object = ctx.code.co_consts
    for idx in ref.path:
        if (
                type(cur) is not tuple or
                not (0 <= idx < len(cur))
        ):
            raise ResolveError(f'invalid co_consts path {ref.path}')
        cur = cur[idx]
    return cur


def _r_code_name(ctx: ResolveContext, ref: CodeNameRef) -> object:
    names = ctx.code.co_names
    if not (0 <= ref.index < len(names)):
        raise ResolveError(f'invalid co_names index {ref.index}')
    return names[ref.index]


def _r_singleton(_ctx: ResolveContext, ref: SingletonRef) -> object:
    if ref.name not in SINGLETON_BY_NAME:
        raise ResolveError(f'unknown singleton {ref.name!r}')
    return SINGLETON_BY_NAME[ref.name]


def _r_own_globals(ctx: ResolveContext, _ref: OwnGlobalsDictRef) -> object:
    if ctx.own_globals is None or type(ctx.own_globals) is not dict:
        raise ResolveError('own_globals not available')
    return ctx.own_globals


def _r_own_builtins(ctx: ResolveContext, _ref: OwnBuiltinsDictRef) -> object:
    if ctx.own_builtins is None or type(ctx.own_builtins) is not dict:
        raise ResolveError('own_builtins not available')
    return ctx.own_builtins


def _r_own_global_attr(ctx: ResolveContext, ref: OwnGlobalAttrRef) -> object:
    d = ctx.own_builtins if ref.from_builtins else ctx.own_globals
    if d is None or type(d) is not dict:
        raise ResolveError(f'own global {ref.name!r} missing')
    val = d.get(ref.name, _MISSING)
    if val is _MISSING:
        raise ResolveError(f'own global {ref.name!r} missing')
    if type(val) is types.LazyImportType:
        raise ResolveError(f'own global {ref.name!r} is a lazy import')
    return val


def _r_module(_ctx: ResolveContext, ref: ModuleRef) -> object:
    mod = sys.modules.get(ref.module)
    if type(mod) is not types.ModuleType:
        raise ResolveError(f'module {ref.module!r} not loaded')
    return mod


def _r_module_dict(_ctx: ResolveContext, ref: ModuleDictRef) -> object:
    mod = sys.modules.get(ref.module)
    if type(mod) is not types.ModuleType:
        raise ResolveError(f'module {ref.module!r} not loaded')
    md = mod.__dict__
    if type(md) is not dict:
        raise ResolveError(f'module {ref.module!r} __dict__ is not dict')
    return md


def _r_module_attr(_ctx: ResolveContext, ref: ModuleAttrRef) -> object:
    mod = sys.modules.get(ref.module)
    if type(mod) is not types.ModuleType:
        raise ResolveError(f'module {ref.module!r} not loaded')
    md = mod.__dict__
    if type(md) is not dict:
        raise ResolveError(f'module attr {ref.module}.{ref.name} missing')
    val = md.get(ref.name, _MISSING)
    if val is _MISSING:
        raise ResolveError(f'module attr {ref.module}.{ref.name} missing')
    if type(val) is types.LazyImportType:
        raise ResolveError(f'module attr {ref.module}.{ref.name} is a lazy import')
    return val


def _r_qualname(_ctx: ResolveContext, ref: QualnameRef) -> object:
    mod = sys.modules.get(ref.module)
    if type(mod) is not types.ModuleType:
        raise ResolveError(f'module {ref.module!r} not loaded')
    parts = ref.qualname.split('.')
    md = mod.__dict__
    if type(md) is not dict:
        raise ResolveError(f'qualname root {ref.module}.{parts[0]} missing')
    cur: object = md.get(parts[0], _MISSING)
    if cur is _MISSING:
        raise ResolveError(f'qualname root {ref.module}.{parts[0]} missing')
    if type(cur) is types.LazyImportType:
        raise ResolveError(f'qualname root {ref.module}.{parts[0]} is a lazy import')
    for part in parts[1:]:
        if not issubclass(type(cur), type):
            raise ResolveError(f'non-type intermediate in {ref.module}.{ref.qualname}')
        td = _safe_type_dict(ta.cast(type, cur))
        cur = td.get(part, _MISSING)
        if cur is _MISSING:
            raise ResolveError(f'qualname part {part!r} missing on {ref.module}.{ref.qualname}')
        if type(cur) is types.LazyImportType:
            raise ResolveError(f'qualname part {part!r} on {ref.module}.{ref.qualname} is a lazy import')
    return _unwrap_descriptor(cur, ref.unwrap)


def _r_type_attr(ctx: ResolveContext, ref: TypeAttrRef) -> object:
    owner = resolve_ref(ref.owner, ctx)
    if not issubclass(type(owner), type):
        raise ResolveError(f'TypeAttrRef owner is not a type: {type(owner)}')
    td = _safe_type_dict(ta.cast(type, owner))
    val = td.get(ref.attr, _MISSING)
    if val is _MISSING:
        raise ResolveError(f'attr {ref.attr!r} missing in type dict')
    if type(val) is types.LazyImportType:
        raise ResolveError(f'attr {ref.attr!r} in type dict is a lazy import')
    return _unwrap_descriptor(val, ref.unwrap)


def _r_obj_type(ctx: ResolveContext, ref: ObjTypeRef) -> object:
    return type(resolve_ref(ref.inner, ctx))


def _r_func_code(ctx: ResolveContext, ref: FuncCodeRef) -> object:
    fn = resolve_ref(ref.func, ctx)
    if type(fn) is not types.FunctionType:
        raise ResolveError(f'FuncCodeRef target is not function: {type(fn)}')
    code = fn.__code__
    if ref.expected_digest and code_digest(code) != ref.expected_digest:
        raise ResolveError(f'function code digest mismatch for {fn.__qualname__}')
    return code


def _r_func_defaults(ctx: ResolveContext, ref: FuncDefaultsRef) -> object:
    fn = resolve_ref(ref.func, ctx)
    if type(fn) is not types.FunctionType:
        raise ResolveError(f'FuncDefaultsRef target is not function: {type(fn)}')
    defs = fn.__defaults__
    if defs is None:
        raise ResolveError('function __defaults__ is None')
    return defs


def _r_func_kwdefaults(ctx: ResolveContext, ref: FuncKwDefaultsRef) -> object:
    fn = resolve_ref(ref.func, ctx)
    if type(fn) is not types.FunctionType:
        raise ResolveError(f'FuncKwDefaultsRef target is not function: {type(fn)}')
    kw = fn.__kwdefaults__
    if type(kw) is not dict:
        raise ResolveError('function __kwdefaults__ is not dict')
    return kw


def _r_func_closure_cell(ctx: ResolveContext, ref: FuncClosureCellRef) -> object:
    fn = resolve_ref(ref.func, ctx)
    if type(fn) is not types.FunctionType:
        raise ResolveError(f'FuncClosureCellRef target is not function: {type(fn)}')
    cl = fn.__closure__
    if cl is None or not (0 <= ref.index < len(cl)):
        raise ResolveError(f'closure index {ref.index} out of range')
    return cl[ref.index]


def _r_cell_contents(ctx: ResolveContext, ref: CellContentsRef) -> object:
    cell = resolve_ref(ref.cell, ctx)
    if type(cell) is not _CELL_TYPE:
        raise ResolveError(f'CellContentsRef target is not cell: {type(cell)}')
    try:
        return ta.cast(ta.Any, cell).cell_contents
    except ValueError:
        raise ResolveError('empty closure cell') from None


def _r_tuple_item(ctx: ResolveContext, ref: TupleItemRef) -> object:
    tup = resolve_ref(ref.owner, ctx)
    if type(tup) is not tuple or not (0 <= ref.index < len(tup)):
        raise ResolveError(f'tuple index {ref.index} out of range')
    return tup[ref.index]


def _r_dict_item(ctx: ResolveContext, ref: DictItemRef) -> object:
    dobj = resolve_ref(ref.owner, ctx)
    if type(dobj) is not dict:
        raise ResolveError(f'dict key {ref.key!r} missing')
    val = dobj.get(ref.key, _MISSING)
    if val is _MISSING:
        raise ResolveError(f'dict key {ref.key!r} missing')
    return val


def _r_instance_slot_attr(ctx: ResolveContext, ref: InstanceSlotAttrRef) -> object:
    owner = resolve_ref(ref.owner, ctx)
    tp = type(owner)
    # Only permit raw dict / safe CPython internal descriptors (e.g. typing._SpecialGenericAlias.__origin__).
    if _SGA_TYPE is not None and tp is _SGA_TYPE and ref.attr == '__origin__':
        return object.__getattribute__(owner, '__origin__')

    if tp is types.MethodType:
        if ref.attr == '__func__':
            return ta.cast(types.MethodType, owner).__func__
        if ref.attr == '__self__':
            return ta.cast(types.MethodType, owner).__self__

    if tp is types.BuiltinFunctionType and ref.attr == '__self__':
        return ta.cast(ta.Any, owner).__self__
    if tp is types.CodeType and ref.attr == 'co_consts':
        return ta.cast(types.CodeType, owner).co_consts
    if tp is types.CodeType and ref.attr == 'co_names':
        return ta.cast(types.CodeType, owner).co_names
    if tp is types.FunctionType and ref.attr == '__globals__':
        return ta.cast(types.FunctionType, owner).__globals__

    if tp is types.FunctionType and ref.attr == '__builtins__':
        fb: object = object.__getattribute__(owner, '__builtins__')
        if type(fb) is dict:
            return fb
        if type(fb) is types.ModuleType and type(fb.__dict__) is dict:
            return fb.__dict__
        raise ResolveError(f'unsupported function __builtins__ type {type(fb)}')

    # Safe instance __dict__ read without triggering __getattribute__ or descriptors:
    try:
        od = object.__getattribute__(owner, '__dict__')
    except AttributeError:
        raise ResolveError(f'cannot safely read {ref.attr!r} on {tp}') from None

    if type(od) is not dict:
        raise ResolveError(f'instance dict attr {ref.attr!r} missing')
    val = od.get(ref.attr, _MISSING)
    if val is _MISSING:
        raise ResolveError(f'instance dict attr {ref.attr!r} missing')
    return val


def _prim_int(_ctx: ResolveContext, data: ta.Any) -> object:
    return int(data)


def _prim_float(_ctx: ResolveContext, data: ta.Any) -> object:
    return struct.unpack('<d', data)[0]


def _prim_str(_ctx: ResolveContext, data: ta.Any) -> object:
    return sys.intern(data)


def _prim_bytes(_ctx: ResolveContext, data: ta.Any) -> object:
    return bytes(data)


def _prim_tuple(ctx: ResolveContext, data: ta.Any) -> object:
    return tuple(resolve_ref(item, ctx) for item in data)


def _prim_frozenset(ctx: ResolveContext, data: ta.Any) -> object:
    return frozenset(resolve_ref(item, ctx) for item in data)


def _prim_frozendict(ctx: ResolveContext, data: ta.Any) -> object:
    return frozendict((resolve_ref(kr, ctx), resolve_ref(vr, ctx)) for kr, vr in data)


_PRIMITIVE_HANDLERS: ta.Mapping[str, ta.Callable[[ResolveContext, ta.Any], object]] = frozendict({
    'int': _prim_int,
    'float': _prim_float,
    'str': _prim_str,
    'bytes': _prim_bytes,
    'tuple': _prim_tuple,
    'frozenset': _prim_frozenset,
    'frozendict': _prim_frozendict,
})


def _r_primitive(ctx: ResolveContext, ref: PrimitiveRef) -> object:
    fn = _PRIMITIVE_HANDLERS.get(ref.kind)
    if fn is None:
        raise ResolveError(f'unknown primitive kind {ref.kind!r}')
    return fn(ctx, ref.data)


##


def build_ref_resolver_ruleset() -> RuleSet[ResolveContext, object]:
    rb: RuleBuilder[ResolveContext, object] = RuleBuilder(name='resolve_obj_ref', infallible=True)
    rb.dispatch(CodeSelfRef, _r_code_self)
    rb.dispatch(CodeConstRef, _r_code_const)
    rb.dispatch(CodeNameRef, _r_code_name)
    rb.dispatch(SingletonRef, _r_singleton)
    rb.dispatch(OwnGlobalsDictRef, _r_own_globals)
    rb.dispatch(OwnBuiltinsDictRef, _r_own_builtins)
    rb.dispatch(OwnGlobalAttrRef, _r_own_global_attr)
    rb.dispatch(ModuleRef, _r_module)
    rb.dispatch(ModuleDictRef, _r_module_dict)
    rb.dispatch(ModuleAttrRef, _r_module_attr)
    rb.dispatch(QualnameRef, _r_qualname)
    rb.dispatch(TypeAttrRef, _r_type_attr)
    rb.dispatch(ObjTypeRef, _r_obj_type)
    rb.dispatch(FuncCodeRef, _r_func_code)
    rb.dispatch(FuncDefaultsRef, _r_func_defaults)
    rb.dispatch(FuncKwDefaultsRef, _r_func_kwdefaults)
    rb.dispatch(FuncClosureCellRef, _r_func_closure_cell)
    rb.dispatch(CellContentsRef, _r_cell_contents)
    rb.dispatch(TupleItemRef, _r_tuple_item)
    rb.dispatch(DictItemRef, _r_dict_item)
    rb.dispatch(InstanceSlotAttrRef, _r_instance_slot_attr)
    rb.dispatch(PrimitiveRef, _r_primitive)
    return rb.build()


default_ref_resolver_matcher: ta.Callable[[], CompiledMatcher[ResolveContext, object]] = define_matcher(
    build_ref_resolver_ruleset,
    module=__name__,
)
