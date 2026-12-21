# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'validate_vault_record' (fingerprint=62b2e292d06bf12f)."""
import typing as ta

from .validation import CTargetCheck as _T_CTargetCheck
from .validation import CellValueCheck as _T_CellValueCheck
from .validation import ClassAttrCheck as _T_ClassAttrCheck
from .validation import DeletePlanCheck as _T_DeletePlanCheck
from .validation import FieldPlanCheck as _T_FieldPlanCheck
from .validation import FuncCheck as _T_FuncCheck
from .validation import GetSetCheck as _T_GetSetCheck
from .validation import GlobalValueCheck as _T_GlobalValueCheck
from .validation import ImmortalCheck as _T_ImmortalCheck
from .validation import ImmutableVectorcallCheck as _T_ImmutableVectorcallCheck
from .validation import InlineKeysPreseed as _T_InlineKeysPreseed
from .validation import LruCacheCheck as _T_LruCacheCheck
from .validation import NoDictCheck as _T_NoDictCheck
from .validation import RecordCtorCheck as _T_RecordCtorCheck
from .validation import RuntimeSetupCheck as _T_RuntimeSetupCheck
from .validation import StorePlanCheck as _T_StorePlanCheck
from .validation import TypeCheck as _T_TypeCheck
from .validation import UnshadowedCheck as _T_UnshadowedCheck
from .validation import ValueEqualCheck as _T_ValueEqualCheck
from .validrules import _v_c_target as _h__v_c_target
from .validrules import _v_cell_value as _h__v_cell_value
from .validrules import _v_class_attr as _h__v_class_attr
from .validrules import _v_delete_plan as _h__v_delete_plan
from .validrules import _v_field_plan as _h__v_field_plan
from .validrules import _v_func as _h__v_func
from .validrules import _v_getset as _h__v_getset
from .validrules import _v_global_value as _h__v_global_value
from .validrules import _v_immortal as _h__v_immortal
from .validrules import _v_immutable_vectorcall as _h__v_immutable_vectorcall
from .validrules import _v_inline_keys_preseed as _h__v_inline_keys_preseed
from .validrules import _v_lru_cache as _h__v_lru_cache
from .validrules import _v_no_dict as _h__v_no_dict
from .validrules import _v_record_ctor as _h__v_record_ctor
from .validrules import _v_runtime_setup as _h__v_runtime_setup
from .validrules import _v_store_plan as _h__v_store_plan
from .validrules import _v_type_check as _h__v_type_check
from .validrules import _v_unshadowed as _h__v_unshadowed
from .validrules import _v_value_equal as _h__v_value_equal


##


MATCHER_NAME: str = 'validate_vault_record'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = '62b2e292d06bf12f0f14cc5234e776187757ddd8d82f2dc6a70b799930f53446'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_v_runtime_setup',
    '_v_type_check',
    '_v_inline_keys_preseed',
    '_v_field_plan',
    '_v_store_plan',
    '_v_delete_plan',
    '_v_unshadowed',
    '_v_no_dict',
    '_v_getset',
    '_v_func',
    '_v_global_value',
    '_v_cell_value',
    '_v_c_target',
    '_v_lru_cache',
    '_v_record_ctor',
    '_v_immortal',
    '_v_immutable_vectorcall',
    '_v_value_equal',
    '_v_class_attr',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_RuntimeSetupCheck: _h__v_runtime_setup,
    _T_TypeCheck: _h__v_type_check,
    _T_InlineKeysPreseed: _h__v_inline_keys_preseed,
    _T_FieldPlanCheck: _h__v_field_plan,
    _T_StorePlanCheck: _h__v_store_plan,
    _T_DeletePlanCheck: _h__v_delete_plan,
    _T_UnshadowedCheck: _h__v_unshadowed,
    _T_NoDictCheck: _h__v_no_dict,
    _T_GetSetCheck: _h__v_getset,
    _T_FuncCheck: _h__v_func,
    _T_GlobalValueCheck: _h__v_global_value,
    _T_CellValueCheck: _h__v_cell_value,
    _T_CTargetCheck: _h__v_c_target,
    _T_LruCacheCheck: _h__v_lru_cache,
    _T_RecordCtorCheck: _h__v_record_ctor,
    _T_ImmortalCheck: _h__v_immortal,
    _T_ImmutableVectorcallCheck: _h__v_immutable_vectorcall,
    _T_ValueEqualCheck: _h__v_value_equal,
    _T_ClassAttrCheck: _h__v_class_attr,
})
FALLBACK = None
