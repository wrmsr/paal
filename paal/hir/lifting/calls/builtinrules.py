"""
Declarative callable-keyed matcher for inline plain builtin calls (`CallRules.builtin`, receiver NULL).

Dispatches O(1) on `callee.obj` across `object.{__setattr__,__delattr__}`, `bool`, identity constructors
(`str`, `int`, `float`, `bytes`, `tuple`), `math.{sqrt,sin,cos}`, `abs`, `min`, `max`, `chr`, `type`, `isinstance`,
`issubclass`, `len`, `ord`, `int.from_bytes`, `weakref.ref`, `getattr`, empty container constructors
(`list`, `dict`, `set`, `tuple`), and `abc.get_cache_token`.
"""
import abc
import builtins
import math
import weakref

from ...matching import RuleBuilder
from ...matching import RuleSet
from ...matching import define_matcher
from ...matching import in_pat
from .builtinops import BuiltinOpEmitters
from .methodrules import BuiltinCallSite


##


_rb = RuleBuilder[BuiltinOpEmitters, bool](
    name='builtin_plain_calls',
    dispatch_by='obj',
    infallible=True,
)


@_rb.on_key(object.__getattribute__, attrs={'nargs': 2}, group='object')
def _p_object_getattribute(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.object_getattribute(site.instr, is_method=False)


@_rb.on_key(object.__setattr__, attrs={'nargs': 3}, group='object')
def _p_object_setattr(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.object_setattr(site.instr)


@_rb.on_key(object.__delattr__, attrs={'nargs': 2}, group='object')
def _p_object_delattr(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.object_delattr(site.instr)


@_rb.on_key(bool, attrs={'nargs': 1}, group='ctor')
def _p_bool(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.bool_of(site.instr)


@_rb.on_key(str, int, float, bytes, bytearray, tuple, attrs={'nargs': 1}, group='ctor')
def _p_identity_ctor(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.identity_ctor(site.instr, site.obj)  # type: ignore[arg-type]


@_rb.on_key(bytearray, attrs={'nargs': 0}, group='ctor')
def _p_empty_bytearray(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.empty_bytearray(site.instr)


@_rb.on_key(list, dict, set, tuple, attrs={'nargs': 0}, group='ctor')
def _p_empty_container(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.empty_container(site.obj)  # type: ignore[arg-type]


@_rb.on_key(math.sqrt, attrs={'nargs': 1}, group='math')
def _p_math_sqrt(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.math_sqrt(site.instr)


@_rb.on_key(math.sin, attrs={'nargs': 1}, group='math')
def _p_math_sin(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.math_trig(site.instr, 'sin')


@_rb.on_key(math.cos, attrs={'nargs': 1}, group='math')
def _p_math_cos(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.math_trig(site.instr, 'cos')


@_rb.on_key(builtins.abs, attrs={'nargs': 1}, group='math')
def _p_abs(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.abs_of(site.instr)


@_rb.on_key(builtins.min, attrs={'nargs': 2}, group='math')
def _p_min2(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.minmax2_of(site.instr, 'min')


@_rb.on_key(builtins.max, attrs={'nargs': 2}, group='math')
def _p_max2(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.minmax2_of(site.instr, 'max')


@_rb.on_key(builtins.divmod, attrs={'nargs': 2}, group='math')
def _p_divmod(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.divmod_of(site.instr)


@_rb.on_key(builtins.chr, attrs={'nargs': 1}, group='text')
def _p_chr(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.chr_of(site.instr)


@_rb.on_key(builtins.ord, attrs={'nargs': 1}, group='text')
def _p_ord(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.ord_of(site.instr)


@_rb.on_key(type, attrs={'nargs': 1}, group='type')
def _p_type(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.type_of(site.instr)


@_rb.on_key(isinstance, attrs={'nargs': 2}, group='type')
def _p_isinstance(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.is_instance(site.instr)


@_rb.on_key(issubclass, attrs={'nargs': 2}, group='type')
def _p_issubclass(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.is_subclass(site.instr)


@_rb.on_key(len, attrs={'nargs': 1}, group='container')
def _p_len(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.len_of(site.instr, site.lift_instr)


@_rb.on_key(int.from_bytes, attrs={'nargs': in_pat(1, 2)}, group='int')
def _p_int_from_bytes(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.int_from_bytes(site.instr)


@_rb.on_key(weakref.ref, attrs={'nargs': 1}, group='weakref')
def _p_weakref_new(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.weakref_new(site.instr)


@_rb.on_key(builtins.getattr, attrs={'nargs': 2}, group='object')
def _p_getattr(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.getattr_method(site.instr)


@_rb.on_key(builtins.getattr, attrs={'nargs': 3}, group='object')
def _p_getattr_default(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.getattr_default(site.instr)


@_rb.on_key(abc.get_cache_token, attrs={'nargs': 0}, group='abc')
def _p_abc_cache_token(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.abc_cache_token(site.instr)


_DEFAULT_PLAIN_RULES: RuleSet[BuiltinOpEmitters, bool] = _rb.build()


def default_builtin_plain_rules() -> RuleSet[BuiltinOpEmitters, bool]:
    return _DEFAULT_PLAIN_RULES


default_builtin_plain_matcher = define_matcher(default_builtin_plain_rules, module=__name__)
