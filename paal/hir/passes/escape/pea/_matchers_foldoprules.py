# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'pea_apply_fold_op' (fingerprint=218f3f1dc0ff5eb9)."""
import typing as ta

from .foldoprules import _fo_checked_member as _h__fo_checked_member
from .foldoprules import _fo_const_bool as _h__fo_const_bool
from .foldoprules import _fo_const_int as _h__fo_const_int
from .foldoprules import _fo_const_ref as _h__fo_const_ref
from .foldoprules import _fo_default as _h__fo_default
from .foldoprules import _fo_delete as _h__fo_delete
from .foldoprules import _fo_guard_cls_ver as _h__fo_guard_cls_ver
from .foldoprules import _fo_guard_not_none as _h__fo_guard_not_none
from .foldoprules import _fo_load_ref as _h__fo_load_ref
from .foldoprules import _fo_load_scalar_box as _h__fo_load_scalar_box
from .foldoprules import _fo_nested_alias as _h__fo_nested_alias
from .foldoprules import _fo_release_dtors as _h__fo_release_dtors
from .foldoprules import _fo_replace_val as _h__fo_replace_val
from .foldoprules import _fo_store_none as _h__fo_store_none
from .foldoprules import _fo_strip_release as _h__fo_strip_release
from .foldoprules import _fo_tuple2_cmp as _h__fo_tuple2_cmp
from .foldoprules import _fo_tuple2_dict as _h__fo_tuple2_dict
from .foldoprules import _fo_tuple2_eq as _h__fo_tuple2_eq
from .foldoprules import _fo_tuple_contains as _h__fo_tuple_contains


##


MATCHER_NAME: str = 'pea_apply_fold_op'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '218f3f1dc0ff5eb93ac6a727d6ecfc24481f1797c135fecbc7804d25c9e39bcd'
DISPATCH_BY: ta.Any = ('kind',)
RULE_NAMES: tuple[str, ...] = (
    '_fo_delete',
    '_fo_store_none',
    '_fo_replace_val',
    '_fo_const_bool',
    '_fo_const_int',
    '_fo_const_ref',
    '_fo_load_ref',
    '_fo_load_scalar_box',
    '_fo_nested_alias',
    '_fo_release_dtors',
    '_fo_strip_release',
    '_fo_guard_cls_ver',
    '_fo_guard_not_none',
    '_fo_checked_member',
    '_fo_tuple2_eq',
    '_fo_tuple2_cmp',
    '_fo_tuple2_dict',
    '_fo_tuple_contains',
    '_fo_default',
)


def _match_fallback(ctx, op):
    return _h__fo_default(ctx, op)


DISPATCH: ta.Mapping[ta.Any, ta.Callable[..., ta.Any]] = frozendict({
    'delete': _h__fo_delete,
    'store_none': _h__fo_store_none,
    'replace_val': _h__fo_replace_val,
    'const_bool': _h__fo_const_bool,
    'const_int': _h__fo_const_int,
    'const_ref': _h__fo_const_ref,
    'load_ref': _h__fo_load_ref,
    'load_scalar_box': _h__fo_load_scalar_box,
    'nested_alias': _h__fo_nested_alias,
    'release_dtors': _h__fo_release_dtors,
    'strip_release': _h__fo_strip_release,
    'guard_cls_ver': _h__fo_guard_cls_ver,
    'guard_not_none': _h__fo_guard_not_none,
    'checked_member': _h__fo_checked_member,
    'tuple2_eq': _h__fo_tuple2_eq,
    'tuple2_cmp': _h__fo_tuple2_cmp,
    'tuple2_dict': _h__fo_tuple2_dict,
    'tuple_contains': _h__fo_tuple_contains,
})
FALLBACK = _match_fallback
