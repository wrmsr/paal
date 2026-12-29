"""
Declarative callable-keyed matcher for inline method-descriptor calls (`CallRules.builtin`, receiver non-NULL).

Dispatches O(1) on `callee.obj` across `object.__init__`, `list.{append,extend}`, `array.array.{append,pop}`,
`dict.{get,pop}`, `frozendict.get`, `set.{isdisjoint,add,discard}`, `frozenset.isdisjoint`, and
`int.{bit_length,bit_count}` with AOT-compiled C descriptor bindings.
"""
import array
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ...ir.ops import IntBitCount
from ...ir.ops import IntBitLength
from ...matching import RuleBuilder
from ...matching import RuleSet
from ...matching import define_matcher
from ...matching import in_pat
from ..inlining.common import LiftInstrFn
from .builtinops import BuiltinOpEmitters


##


class BuiltinCallSite(ta.NamedTuple):
    """Compact site view passed into keyed builtin/method dispatch rules."""

    obj: object
    instr: DecodedInstr
    nargs: int
    lift_instr: LiftInstrFn


##


_rb = RuleBuilder[BuiltinOpEmitters, bool](
    name='builtin_method_calls',
    dispatch_by='obj',
    infallible=True,
)


@_rb.on_key(object.__init__, attrs={'nargs': 0}, group='object')
def _m_object_init(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.object_init(site.instr)


@_rb.on_key(object.__getattribute__, attrs={'nargs': 1}, group='object')
def _m_object_getattribute(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.object_getattribute(site.instr, is_method=True)


@_rb.on_key(list.append, attrs={'nargs': 1}, group='list')
def _m_list_append(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.list_append(site.instr)


@_rb.on_key(list.extend, attrs={'nargs': 1}, group='list')
def _m_list_extend(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.list_extend(site.instr)


@_rb.on_key(bytearray.extend, attrs={'nargs': 1}, group='bytes')
def _m_bytearray_extend(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.bytearray_extend(site.instr)


@_rb.on_key(array.array.append, attrs={'nargs': 1}, group='array')
def _m_array_append(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.array_append(site.instr)


@_rb.on_key(array.array.pop, attrs={'nargs': 0}, group='array')
def _m_array_pop(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.array_pop(site.instr)


@_rb.on_key(dict.get, attrs={'nargs': in_pat(1, 2)}, group='dict')
def _m_dict_get(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.dict_get(site.instr, frozen=False)


@_rb.on_key(frozendict.get, attrs={'nargs': in_pat(1, 2)}, group='dict')
def _m_frozendict_get(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.dict_get(site.instr, frozen=True)


@_rb.on_key(dict.pop, attrs={'nargs': in_pat(1, 2)}, group='dict')
def _m_dict_pop(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.dict_pop(site.instr)


@_rb.on_key(set.isdisjoint, frozenset.isdisjoint, attrs={'nargs': 1}, group='set')
def _m_set_isdisjoint(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.set_isdisjoint(site.instr)


@_rb.on_key(set.issubset, frozenset.issubset, attrs={'nargs': 1}, group='set')
def _m_set_issubset(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.set_compare(site.instr, swap=False)


@_rb.on_key(set.issuperset, frozenset.issuperset, attrs={'nargs': 1}, group='set')
def _m_set_issuperset(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.set_compare(site.instr, swap=True)


@_rb.on_key(set.difference, frozenset.difference, attrs={'nargs': 1}, group='set')
def _m_set_difference(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.set_binop_method(site.instr, op='sub')


@_rb.on_key(set.intersection, frozenset.intersection, attrs={'nargs': 1}, group='set')
def _m_set_intersection(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.set_binop_method(site.instr, op='and')


@_rb.on_key(set.union, frozenset.union, attrs={'nargs': 1}, group='set')
def _m_set_union(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.set_binop_method(site.instr, op='or')


@_rb.on_key(set.symmetric_difference, frozenset.symmetric_difference, attrs={'nargs': 1}, group='set')
def _m_set_symmetric_difference(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.set_binop_method(site.instr, op='xor')


@_rb.on_key(set.add, attrs={'nargs': 1}, group='set')
def _m_set_add(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.set_mut(site.instr, is_add=True)


@_rb.on_key(set.discard, attrs={'nargs': 1}, group='set')
def _m_set_discard(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.containers.set_mut(site.instr, is_add=False)


@_rb.on_key(int.bit_length, attrs={'nargs': 0}, group='int')
def _m_int_bit_length(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.int_bitop(site.instr, IntBitLength)


@_rb.on_key(int.bit_count, attrs={'nargs': 0}, group='int')
def _m_int_bit_count(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.int_bitop(site.instr, IntBitCount)


@_rb.on_key(int.__dict__['from_bytes'], attrs={'nargs': in_pat(1, 2)}, group='int')
def _m_int_from_bytes(ctx: BuiltinOpEmitters, site: BuiltinCallSite) -> bool:
    return ctx.int_from_bytes_classmethod(site.instr)


_DEFAULT_METHOD_RULES: RuleSet[BuiltinOpEmitters, bool] = _rb.build()


def default_builtin_method_rules() -> RuleSet[BuiltinOpEmitters, bool]:
    return _DEFAULT_METHOD_RULES


default_builtin_method_matcher = define_matcher(default_builtin_method_rules, module=__name__)
