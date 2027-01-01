# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'builtin_plain_calls' (fingerprint=2c8207105344cc8b)."""
import typing as ta
from _abc import get_cache_token as _C_get_cache_token
from builtins import abs as _C_abs
from builtins import bool as _T_bool
from builtins import bytearray as _T_bytearray
from builtins import bytes as _T_bytes
from builtins import chr as _C_chr
from builtins import dict as _T_dict
from builtins import divmod as _C_divmod
from builtins import float as _T_float
from builtins import getattr as _C_getattr
from builtins import int as _Q_int
from builtins import int as _T_int
from builtins import isinstance as _C_isinstance
from builtins import issubclass as _C_issubclass
from builtins import len as _C_len
from builtins import list as _T_list
from builtins import max as _C_max
from builtins import min as _C_min
from builtins import object as _Q_object
from builtins import ord as _C_ord
from builtins import set as _T_set
from builtins import str as _T_str
from builtins import tuple as _T_tuple
from builtins import type as _T_type
from math import cos as _C_cos
from math import sin as _C_sin
from math import sqrt as _C_sqrt
from types import BuiltinFunctionType as _T_builtin_function_or_method
from weakref import ReferenceType as _T_ReferenceType

from .builtinrules import _p_abc_cache_token as _h__p_abc_cache_token
from .builtinrules import _p_abs as _h__p_abs
from .builtinrules import _p_bool as _h__p_bool
from .builtinrules import _p_chr as _h__p_chr
from .builtinrules import _p_divmod as _h__p_divmod
from .builtinrules import _p_empty_bytearray as _h__p_empty_bytearray
from .builtinrules import _p_empty_container as _h__p_empty_container
from .builtinrules import _p_getattr as _h__p_getattr
from .builtinrules import _p_getattr_default as _h__p_getattr_default
from .builtinrules import _p_identity_ctor as _h__p_identity_ctor
from .builtinrules import _p_int_from_bytes as _h__p_int_from_bytes
from .builtinrules import _p_isinstance as _h__p_isinstance
from .builtinrules import _p_issubclass as _h__p_issubclass
from .builtinrules import _p_len as _h__p_len
from .builtinrules import _p_math_cos as _h__p_math_cos
from .builtinrules import _p_math_sin as _h__p_math_sin
from .builtinrules import _p_math_sqrt as _h__p_math_sqrt
from .builtinrules import _p_max2 as _h__p_max2
from .builtinrules import _p_min2 as _h__p_min2
from .builtinrules import _p_object_delattr as _h__p_object_delattr
from .builtinrules import _p_object_getattribute as _h__p_object_getattribute
from .builtinrules import _p_object_setattr as _h__p_object_setattr
from .builtinrules import _p_ord as _h__p_ord
from .builtinrules import _p_type as _h__p_type
from .builtinrules import _p_weakref_new as _h__p_weakref_new

_C_object___getattribute__ = _Q_object.__getattribute__
_C_object___setattr__ = _Q_object.__setattr__
_C_object___delattr__ = _Q_object.__delattr__
_C_int_from_bytes = _Q_int.from_bytes


##


MATCHER_NAME: str = 'builtin_plain_calls'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '2c8207105344cc8b4b6ebfb3adbf915d2dbfc63d531a5ce0439c679f334e8a65'
DISPATCH_BY: ta.Any = ('obj',)
RULE_NAMES: tuple[str, ...] = (
    '_p_object_getattribute',
    '_p_object_setattr',
    '_p_object_delattr',
    '_p_bool',
    '_p_identity_ctor',
    '_p_empty_bytearray',
    '_p_empty_container',
    '_p_math_sqrt',
    '_p_math_sin',
    '_p_math_cos',
    '_p_abs',
    '_p_min2',
    '_p_max2',
    '_p_divmod',
    '_p_chr',
    '_p_ord',
    '_p_type',
    '_p_isinstance',
    '_p_issubclass',
    '_p_len',
    '_p_int_from_bytes',
    '_p_weakref_new',
    '_p_getattr',
    '_p_getattr_default',
    '_p_abc_cache_token',
)


def _match_object___getattribute__(ctx, op):
    _f0 = op.obj
    if _f0 is _C_object___getattribute__:
        _f1 = op.nargs
        if _f1 == 2:
            return _h__p_object_getattribute(ctx, op)
    return None


def _match_object___setattr__(ctx, op):
    _f0 = op.obj
    if _f0 is _C_object___setattr__:
        _f1 = op.nargs
        if _f1 == 3:
            return _h__p_object_setattr(ctx, op)
    return None


def _match_object___delattr__(ctx, op):
    _f0 = op.obj
    if _f0 is _C_object___delattr__:
        _f1 = op.nargs
        if _f1 == 2:
            return _h__p_object_delattr(ctx, op)
    return None


def _match_bool(ctx, op):
    _f0 = op.obj
    if _f0 is _T_bool:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_bool(ctx, op)
    return None


def _match_str(ctx, op):
    _f0 = op.obj
    if _f0 is _T_str:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_identity_ctor(ctx, op)
    return None


def _match_int(ctx, op):
    _f0 = op.obj
    if _f0 is _T_int:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_identity_ctor(ctx, op)
    return None


def _match_float(ctx, op):
    _f0 = op.obj
    if _f0 is _T_float:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_identity_ctor(ctx, op)
    return None


def _match_bytes(ctx, op):
    _f0 = op.obj
    if _f0 is _T_bytes:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_identity_ctor(ctx, op)
    return None


def _match_bytearray(ctx, op):
    _f0 = op.obj
    if _f0 is _T_bytearray:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_identity_ctor(ctx, op)
        elif _f1 == 0:
            return _h__p_empty_bytearray(ctx, op)
    return None


def _match_tuple(ctx, op):
    _f0 = op.obj
    if _f0 is _T_tuple:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_identity_ctor(ctx, op)
        elif _f1 == 0:
            return _h__p_empty_container(ctx, op)
    return None


def _match_list(ctx, op):
    _f0 = op.obj
    if _f0 is _T_list:
        _f1 = op.nargs
        if _f1 == 0:
            return _h__p_empty_container(ctx, op)
    return None


def _match_dict(ctx, op):
    _f0 = op.obj
    if _f0 is _T_dict:
        _f1 = op.nargs
        if _f1 == 0:
            return _h__p_empty_container(ctx, op)
    return None


def _match_set(ctx, op):
    _f0 = op.obj
    if _f0 is _T_set:
        _f1 = op.nargs
        if _f1 == 0:
            return _h__p_empty_container(ctx, op)
    return None


def _match_sqrt(ctx, op):
    _f0 = op.obj
    if _f0 is _C_sqrt:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_math_sqrt(ctx, op)
    return None


def _match_sin(ctx, op):
    _f0 = op.obj
    if _f0 is _C_sin:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_math_sin(ctx, op)
    return None


def _match_cos(ctx, op):
    _f0 = op.obj
    if _f0 is _C_cos:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_math_cos(ctx, op)
    return None


def _match_abs(ctx, op):
    _f0 = op.obj
    if _f0 is _C_abs:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_abs(ctx, op)
    return None


def _match_min(ctx, op):
    _f0 = op.obj
    if _f0 is _C_min:
        _f1 = op.nargs
        if _f1 == 2:
            return _h__p_min2(ctx, op)
    return None


def _match_max(ctx, op):
    _f0 = op.obj
    if _f0 is _C_max:
        _f1 = op.nargs
        if _f1 == 2:
            return _h__p_max2(ctx, op)
    return None


def _match_divmod(ctx, op):
    _f0 = op.obj
    if _f0 is _C_divmod:
        _f1 = op.nargs
        if _f1 == 2:
            return _h__p_divmod(ctx, op)
    return None


def _match_chr(ctx, op):
    _f0 = op.obj
    if _f0 is _C_chr:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_chr(ctx, op)
    return None


def _match_ord(ctx, op):
    _f0 = op.obj
    if _f0 is _C_ord:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_ord(ctx, op)
    return None


def _match_type(ctx, op):
    _f0 = op.obj
    if _f0 is _T_type:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_type(ctx, op)
    return None


def _match_isinstance(ctx, op):
    _f0 = op.obj
    if _f0 is _C_isinstance:
        _f1 = op.nargs
        if _f1 == 2:
            return _h__p_isinstance(ctx, op)
    return None


def _match_issubclass(ctx, op):
    _f0 = op.obj
    if _f0 is _C_issubclass:
        _f1 = op.nargs
        if _f1 == 2:
            return _h__p_issubclass(ctx, op)
    return None


def _match_len(ctx, op):
    _f0 = op.obj
    if _f0 is _C_len:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_len(ctx, op)
    return None


def _match_int_from_bytes(ctx, op):
    _f0 = op.obj
    if type(_f0) is _T_builtin_function_or_method:
        _f1 = op.nargs
        if _f1 in (1, 2):
            return _h__p_int_from_bytes(ctx, op)
    return None


def _match_ReferenceType(ctx, op):
    _f0 = op.obj
    if _f0 is _T_ReferenceType:
        _f1 = op.nargs
        if _f1 == 1:
            return _h__p_weakref_new(ctx, op)
    return None


def _match_getattr(ctx, op):
    _f0 = op.obj
    if _f0 is _C_getattr:
        _f1 = op.nargs
        if _f1 == 2:
            return _h__p_getattr(ctx, op)
        elif _f1 == 3:
            return _h__p_getattr_default(ctx, op)
    return None


def _match_get_cache_token(ctx, op):
    _f0 = op.obj
    if _f0 is _C_get_cache_token:
        _f1 = op.nargs
        if _f1 == 0:
            return _h__p_abc_cache_token(ctx, op)
    return None


DISPATCH: ta.Mapping[ta.Any, ta.Callable[..., ta.Any]] = frozendict({
    _C_object___getattribute__: _match_object___getattribute__,
    _C_object___setattr__: _match_object___setattr__,
    _C_object___delattr__: _match_object___delattr__,
    _T_bool: _match_bool,
    _T_str: _match_str,
    _T_int: _match_int,
    _T_float: _match_float,
    _T_bytes: _match_bytes,
    _T_bytearray: _match_bytearray,
    _T_tuple: _match_tuple,
    _T_list: _match_list,
    _T_dict: _match_dict,
    _T_set: _match_set,
    _C_sqrt: _match_sqrt,
    _C_sin: _match_sin,
    _C_cos: _match_cos,
    _C_abs: _match_abs,
    _C_min: _match_min,
    _C_max: _match_max,
    _C_divmod: _match_divmod,
    _C_chr: _match_chr,
    _C_ord: _match_ord,
    _T_type: _match_type,
    _C_isinstance: _match_isinstance,
    _C_issubclass: _match_issubclass,
    _C_len: _match_len,
    _C_int_from_bytes: _match_int_from_bytes,
    _T_ReferenceType: _match_ReferenceType,
    _C_getattr: _match_getattr,
    _C_get_cache_token: _match_get_cache_token,
})
FALLBACK = None
