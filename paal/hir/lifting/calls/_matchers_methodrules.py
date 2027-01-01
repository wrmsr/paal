# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'builtin_method_calls' (fingerprint=7b2c73f0b13e713c)."""
import typing as ta
from array import array as _Q_array
from builtins import bytearray as _Q_bytearray
from builtins import dict as _Q_dict
from builtins import frozendict as _Q_frozendict
from builtins import frozenset as _Q_frozenset
from builtins import int as _Q_int
from builtins import list as _Q_list
from builtins import object as _Q_object
from builtins import set as _Q_set

from .methodrules import _m_array_append as _h__m_array_append
from .methodrules import _m_array_pop as _h__m_array_pop
from .methodrules import _m_bytearray_extend as _h__m_bytearray_extend
from .methodrules import _m_dict_get as _h__m_dict_get
from .methodrules import _m_dict_pop as _h__m_dict_pop
from .methodrules import _m_frozendict_get as _h__m_frozendict_get
from .methodrules import _m_int_bit_count as _h__m_int_bit_count
from .methodrules import _m_int_bit_length as _h__m_int_bit_length
from .methodrules import _m_int_from_bytes as _h__m_int_from_bytes
from .methodrules import _m_list_append as _h__m_list_append
from .methodrules import _m_list_extend as _h__m_list_extend
from .methodrules import _m_object_getattribute as _h__m_object_getattribute
from .methodrules import _m_object_init as _h__m_object_init
from .methodrules import _m_set_add as _h__m_set_add
from .methodrules import _m_set_difference as _h__m_set_difference
from .methodrules import _m_set_discard as _h__m_set_discard
from .methodrules import _m_set_intersection as _h__m_set_intersection
from .methodrules import _m_set_isdisjoint as _h__m_set_isdisjoint
from .methodrules import _m_set_issubset as _h__m_set_issubset
from .methodrules import _m_set_issuperset as _h__m_set_issuperset
from .methodrules import _m_set_symmetric_difference as _h__m_set_symmetric_difference
from .methodrules import _m_set_union as _h__m_set_union

_C_object___init__ = _Q_object.__init__
_C_object___getattribute__ = _Q_object.__getattribute__
_C_list_append = _Q_list.append
_C_list_extend = _Q_list.extend
_C_bytearray_extend = _Q_bytearray.extend
_C_array_append = _Q_array.append
_C_array_pop = _Q_array.pop
_C_dict_get = _Q_dict.get
_C_frozendict_get = _Q_frozendict.get
_C_dict_pop = _Q_dict.pop
_C_set_isdisjoint = _Q_set.isdisjoint
_C_frozenset_isdisjoint = _Q_frozenset.isdisjoint
_C_set_issubset = _Q_set.issubset
_C_frozenset_issubset = _Q_frozenset.issubset
_C_set_issuperset = _Q_set.issuperset
_C_frozenset_issuperset = _Q_frozenset.issuperset
_C_set_difference = _Q_set.difference
_C_frozenset_difference = _Q_frozenset.difference
_C_set_intersection = _Q_set.intersection
_C_frozenset_intersection = _Q_frozenset.intersection
_C_set_union = _Q_set.union
_C_frozenset_union = _Q_frozenset.union
_C_set_symmetric_difference = _Q_set.symmetric_difference
_C_frozenset_symmetric_difference = _Q_frozenset.symmetric_difference
_C_set_add = _Q_set.add
_C_set_discard = _Q_set.discard
_C_int_bit_length = _Q_int.bit_length
_C_int_bit_count = _Q_int.bit_count
_C_int_from_bytes = _Q_int.__dict__['from_bytes']


##


MATCHER_NAME: str = 'builtin_method_calls'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '7b2c73f0b13e713c9498d1955e78ae37d0c7544bc4e0dce5fd7cf405e660f09c'
DISPATCH_BY: ta.Any = ('obj',)
RULE_NAMES: tuple[str, ...] = (
    '_m_object_init',
    '_m_object_getattribute',
    '_m_list_append',
    '_m_list_extend',
    '_m_bytearray_extend',
    '_m_array_append',
    '_m_array_pop',
    '_m_dict_get',
    '_m_frozendict_get',
    '_m_dict_pop',
    '_m_set_isdisjoint',
    '_m_set_issubset',
    '_m_set_issuperset',
    '_m_set_difference',
    '_m_set_intersection',
    '_m_set_union',
    '_m_set_symmetric_difference',
    '_m_set_add',
    '_m_set_discard',
    '_m_int_bit_length',
    '_m_int_bit_count',
    '_m_int_from_bytes',
)


def _match_object___init__(ctx, op):
    _f0 = op.obj
    if _f0 is _C_object___init__:
        _f1 = op.nargs
        if _f1 == 0:
            return _h__m_object_init(ctx, op)
    return None


def _match_object___getattribute__(ctx, op):
    _f0 = op.obj
    if _f0 is _C_object___getattribute__:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_object_getattribute(ctx, op)
    return None


def _match_list_append(ctx, op):
    _f0 = op.obj
    if _f0 is _C_list_append:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_list_append(ctx, op)
    return None


def _match_list_extend(ctx, op):
    _f0 = op.obj
    if _f0 is _C_list_extend:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_list_extend(ctx, op)
    return None


def _match_bytearray_extend(ctx, op):
    _f0 = op.obj
    if _f0 is _C_bytearray_extend:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_bytearray_extend(ctx, op)
    return None


def _match_array_append(ctx, op):
    _f0 = op.obj
    if _f0 is _C_array_append:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_array_append(ctx, op)
    return None


def _match_array_pop(ctx, op):
    _f0 = op.obj
    if _f0 is _C_array_pop:
        _f1 = op.nargs
        if _f1 == 0:
            return _h__m_array_pop(ctx, op)
    return None


def _match_dict_get(ctx, op):
    _f0 = op.obj
    if _f0 is _C_dict_get:
        _f1 = op.nargs
        if _f1 in (1, 2):
            return _h__m_dict_get(ctx, op)
    return None


def _match_frozendict_get(ctx, op):
    _f0 = op.obj
    if _f0 is _C_frozendict_get:
        _f1 = op.nargs
        if _f1 in (1, 2):
            return _h__m_frozendict_get(ctx, op)
    return None


def _match_dict_pop(ctx, op):
    _f0 = op.obj
    if _f0 is _C_dict_pop:
        _f1 = op.nargs
        if _f1 in (1, 2):
            return _h__m_dict_pop(ctx, op)
    return None


def _match_set_isdisjoint(ctx, op):
    _f0 = op.obj
    if _f0 is _C_set_isdisjoint:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_isdisjoint(ctx, op)
    return None


def _match_frozenset_isdisjoint(ctx, op):
    _f0 = op.obj
    if _f0 is _C_frozenset_isdisjoint:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_isdisjoint(ctx, op)
    return None


def _match_set_issubset(ctx, op):
    _f0 = op.obj
    if _f0 is _C_set_issubset:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_issubset(ctx, op)
    return None


def _match_frozenset_issubset(ctx, op):
    _f0 = op.obj
    if _f0 is _C_frozenset_issubset:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_issubset(ctx, op)
    return None


def _match_set_issuperset(ctx, op):
    _f0 = op.obj
    if _f0 is _C_set_issuperset:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_issuperset(ctx, op)
    return None


def _match_frozenset_issuperset(ctx, op):
    _f0 = op.obj
    if _f0 is _C_frozenset_issuperset:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_issuperset(ctx, op)
    return None


def _match_set_difference(ctx, op):
    _f0 = op.obj
    if _f0 is _C_set_difference:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_difference(ctx, op)
    return None


def _match_frozenset_difference(ctx, op):
    _f0 = op.obj
    if _f0 is _C_frozenset_difference:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_difference(ctx, op)
    return None


def _match_set_intersection(ctx, op):
    _f0 = op.obj
    if _f0 is _C_set_intersection:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_intersection(ctx, op)
    return None


def _match_frozenset_intersection(ctx, op):
    _f0 = op.obj
    if _f0 is _C_frozenset_intersection:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_intersection(ctx, op)
    return None


def _match_set_union(ctx, op):
    _f0 = op.obj
    if _f0 is _C_set_union:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_union(ctx, op)
    return None


def _match_frozenset_union(ctx, op):
    _f0 = op.obj
    if _f0 is _C_frozenset_union:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_union(ctx, op)
    return None


def _match_set_symmetric_difference(ctx, op):
    _f0 = op.obj
    if _f0 is _C_set_symmetric_difference:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_symmetric_difference(ctx, op)
    return None


def _match_frozenset_symmetric_difference(ctx, op):
    _f0 = op.obj
    if _f0 is _C_frozenset_symmetric_difference:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_symmetric_difference(ctx, op)
    return None


def _match_set_add(ctx, op):
    _f0 = op.obj
    if _f0 is _C_set_add:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_add(ctx, op)
    return None


def _match_set_discard(ctx, op):
    _f0 = op.obj
    if _f0 is _C_set_discard:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__m_set_discard(ctx, op)
    return None


def _match_int_bit_length(ctx, op):
    _f0 = op.obj
    if _f0 is _C_int_bit_length:
        _f1 = op.nargs
        if _f1 == 0:
            return _h__m_int_bit_length(ctx, op)
    return None


def _match_int_bit_count(ctx, op):
    _f0 = op.obj
    if _f0 is _C_int_bit_count:
        _f1 = op.nargs
        if _f1 == 0:
            return _h__m_int_bit_count(ctx, op)
    return None


def _match_int_from_bytes(ctx, op):
    _f0 = op.obj
    if _f0 is _C_int_from_bytes:
        _f1 = op.nargs
        if _f1 in (1, 2):
            return _h__m_int_from_bytes(ctx, op)
    return None


DISPATCH: ta.Mapping[ta.Any, ta.Callable[..., ta.Any]] = frozendict({
    _C_object___init__: _match_object___init__,
    _C_object___getattribute__: _match_object___getattribute__,
    _C_list_append: _match_list_append,
    _C_list_extend: _match_list_extend,
    _C_bytearray_extend: _match_bytearray_extend,
    _C_array_append: _match_array_append,
    _C_array_pop: _match_array_pop,
    _C_dict_get: _match_dict_get,
    _C_frozendict_get: _match_frozendict_get,
    _C_dict_pop: _match_dict_pop,
    _C_set_isdisjoint: _match_set_isdisjoint,
    _C_frozenset_isdisjoint: _match_frozenset_isdisjoint,
    _C_set_issubset: _match_set_issubset,
    _C_frozenset_issubset: _match_frozenset_issubset,
    _C_set_issuperset: _match_set_issuperset,
    _C_frozenset_issuperset: _match_frozenset_issuperset,
    _C_set_difference: _match_set_difference,
    _C_frozenset_difference: _match_frozenset_difference,
    _C_set_intersection: _match_set_intersection,
    _C_frozenset_intersection: _match_frozenset_intersection,
    _C_set_union: _match_set_union,
    _C_frozenset_union: _match_frozenset_union,
    _C_set_symmetric_difference: _match_set_symmetric_difference,
    _C_frozenset_symmetric_difference: _match_frozenset_symmetric_difference,
    _C_set_add: _match_set_add,
    _C_set_discard: _match_set_discard,
    _C_int_bit_length: _match_int_bit_length,
    _C_int_bit_count: _match_int_bit_count,
    _C_int_from_bytes: _match_int_from_bytes,
})
FALLBACK = None
