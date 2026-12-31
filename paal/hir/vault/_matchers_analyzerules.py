# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'vault_analyze_op' (fingerprint=7b07a6670500f5ca)."""
import typing as ta

from ..ir.ops import AbcToken as _T_AbcToken
from ..ir.ops import AllocInstance as _T_AllocInstance
from ..ir.ops import ArrayCacheLoad as _T_ArrayCacheLoad
from ..ir.ops import ArrayDoubleItem as _T_ArrayDoubleItem
from ..ir.ops import ArrayIntItem as _T_ArrayIntItem
from ..ir.ops import Call as _T_Call
from ..ir.ops import CallBound as _T_CallBound
from ..ir.ops import CallBuiltin as _T_CallBuiltin
from ..ir.ops import CallC as _T_CallC
from ..ir.ops import CallEx as _T_CallEx
from ..ir.ops import CallGetter as _T_CallGetter
from ..ir.ops import CallKnown as _T_CallKnown
from ..ir.ops import CallLruCache as _T_CallLruCache
from ..ir.ops import CallMapCtor as _T_CallMapCtor
from ..ir.ops import CallRecord as _T_CallRecord
from ..ir.ops import Const as _T_Const
from ..ir.ops import ConstFloat as _T_ConstFloat
from ..ir.ops import ConstInt as _T_ConstInt
from ..ir.ops import DeleteField as _T_DeleteField
from ..ir.ops import GetAttrDefault as _T_GetAttrDefault
from ..ir.ops import GuardCFunction as _T_GuardCFunction
from ..ir.ops import GuardCell as _T_GuardCell
from ..ir.ops import GuardClassVersion as _T_GuardClassVersion
from ..ir.ops import GuardFieldIs as _T_GuardFieldIs
from ..ir.ops import GuardFunction as _T_GuardFunction
from ..ir.ops import GuardGlobal as _T_GuardGlobal
from ..ir.ops import GuardIs as _T_GuardIs
from ..ir.ops import GuardNoDict as _T_GuardNoDict
from ..ir.ops import GuardType as _T_GuardType
from ..ir.ops import GuardUnshadowed as _T_GuardUnshadowed
from ..ir.ops import GuardVersionSet as _T_GuardVersionSet
from ..ir.ops import IntCompareObj as _T_IntCompareObj
from ..ir.ops import IntMask as _T_IntMask
from ..ir.ops import IntWideChain as _T_IntWideChain
from ..ir.ops import IsInstance as _T_IsInstance
from ..ir.ops import IsInstanceKnown as _T_IsInstanceKnown
from ..ir.ops import IsTypeVersion as _T_IsTypeVersion
from ..ir.ops import Leaf as _T_Leaf
from ..ir.ops import LoadField as _T_LoadField
from ..ir.ops import LoadGetSet as _T_LoadGetSet
from ..ir.ops import LoadMember as _T_LoadMember
from ..ir.ops import LoadTupleItem as _T_LoadTupleItem
from ..ir.ops import MakeBoundMethod as _T_MakeBoundMethod
from ..ir.ops import MakeGen1 as _T_MakeGen1
from ..ir.ops import ReadGlobal as _T_ReadGlobal
from ..ir.ops import StoreArrayDouble as _T_StoreArrayDouble
from ..ir.ops import StoreArrayInt as _T_StoreArrayInt
from ..ir.ops import StoreField as _T_StoreField
from ..ir.ops import StoreMember as _T_StoreMember
from ..ir.ops import UnboxIntIndex as _T_UnboxIntIndex
from ..ir.ops import VirtualRecord as _T_VirtualRecord
from .analyzerules import _an_abc_token as _h__an_abc_token
from .analyzerules import _an_alloc_instance as _h__an_alloc_instance
from .analyzerules import _an_array_cache_load as _h__an_array_cache_load
from .analyzerules import _an_array_item_op as _h__an_array_item_op
from .analyzerules import _an_call_bound as _h__an_call_bound
from .analyzerules import _an_call_builtin as _h__an_call_builtin
from .analyzerules import _an_call_c as _h__an_call_c
from .analyzerules import _an_call_getter as _h__an_call_getter
from .analyzerules import _an_call_known as _h__an_call_known
from .analyzerules import _an_call_lru_cache as _h__an_call_lru_cache
from .analyzerules import _an_call_map_ctor as _h__an_call_map_ctor
from .analyzerules import _an_call_vectorcall as _h__an_call_vectorcall
from .analyzerules import _an_const as _h__an_const
from .analyzerules import _an_const_float as _h__an_const_float
from .analyzerules import _an_const_int as _h__an_const_int
from .analyzerules import _an_delete_field as _h__an_delete_field
from .analyzerules import _an_getattr_default as _h__an_getattr_default
from .analyzerules import _an_guard_cell as _h__an_guard_cell
from .analyzerules import _an_guard_cfunction as _h__an_guard_cfunction
from .analyzerules import _an_guard_class_version as _h__an_guard_class_version
from .analyzerules import _an_guard_field_is as _h__an_guard_field_is
from .analyzerules import _an_guard_function as _h__an_guard_function
from .analyzerules import _an_guard_global as _h__an_guard_global
from .analyzerules import _an_guard_is as _h__an_guard_is
from .analyzerules import _an_guard_no_dict as _h__an_guard_no_dict
from .analyzerules import _an_guard_type as _h__an_guard_type
from .analyzerules import _an_guard_unshadowed as _h__an_guard_unshadowed
from .analyzerules import _an_guard_version_set as _h__an_guard_version_set
from .analyzerules import _an_int_compare_obj as _h__an_int_compare_obj
from .analyzerules import _an_int_mask as _h__an_int_mask
from .analyzerules import _an_int_wide_chain as _h__an_int_wide_chain
from .analyzerules import _an_is_type_version as _h__an_is_type_version
from .analyzerules import _an_isinstance as _h__an_isinstance
from .analyzerules import _an_leaf as _h__an_leaf
from .analyzerules import _an_load_field as _h__an_load_field
from .analyzerules import _an_load_getset as _h__an_load_getset
from .analyzerules import _an_load_member as _h__an_load_member
from .analyzerules import _an_load_tuple_item as _h__an_load_tuple_item
from .analyzerules import _an_make_bound_method as _h__an_make_bound_method
from .analyzerules import _an_make_gen1 as _h__an_make_gen1
from .analyzerules import _an_read_global as _h__an_read_global
from .analyzerules import _an_record_with_ctor as _h__an_record_with_ctor
from .analyzerules import _an_store_field as _h__an_store_field
from .analyzerules import _an_store_member as _h__an_store_member
from .analyzerules import _an_unbox_int_index as _h__an_unbox_int_index
from .analyzerules import _an_virtual_record as _h__an_virtual_record


##


MATCHER_NAME: str = 'vault_analyze_op'
IMPLEMENTATION_KEY: str = '76dc52ccc072cbe88bf27c5a1481693329b6629650f49ff70ebd1232f6bc182b'
FINGERPRINT: str = '7b07a6670500f5caa3b7ef8d5b8cc63ab9b5666266ef629643913452146d45a9'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_an_const_int',
    '_an_int_mask',
    '_an_int_wide_chain',
    '_an_const',
    '_an_const_float',
    '_an_guard_is',
    '_an_guard_cfunction',
    '_an_guard_type',
    '_an_guard_version_set',
    '_an_is_type_version',
    '_an_guard_class_version',
    '_an_guard_unshadowed',
    '_an_guard_no_dict',
    '_an_load_field',
    '_an_getattr_default',
    '_an_load_tuple_item',
    '_an_load_member',
    '_an_store_member',
    '_an_guard_field_is',
    '_an_store_field',
    '_an_delete_field',
    '_an_load_getset',
    '_an_guard_cell',
    '_an_guard_global',
    '_an_read_global',
    '_an_guard_function',
    '_an_make_bound_method',
    '_an_alloc_instance',
    '_an_unbox_int_index',
    '_an_int_compare_obj',
    '_an_isinstance',
    '_an_abc_token',
    '_an_call_map_ctor',
    '_an_call_known',
    '_an_call_bound',
    '_an_call_getter',
    '_an_make_gen1',
    '_an_call_builtin',
    '_an_call_lru_cache',
    '_an_call_c',
    '_an_virtual_record',
    '_an_record_with_ctor',
    '_an_call_vectorcall',
    '_an_array_cache_load',
    '_an_array_item_op',
    '_an_leaf',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_ConstInt: _h__an_const_int,
    _T_IntMask: _h__an_int_mask,
    _T_IntWideChain: _h__an_int_wide_chain,
    _T_Const: _h__an_const,
    _T_ConstFloat: _h__an_const_float,
    _T_GuardIs: _h__an_guard_is,
    _T_GuardCFunction: _h__an_guard_cfunction,
    _T_GuardType: _h__an_guard_type,
    _T_GuardVersionSet: _h__an_guard_version_set,
    _T_IsTypeVersion: _h__an_is_type_version,
    _T_GuardClassVersion: _h__an_guard_class_version,
    _T_GuardUnshadowed: _h__an_guard_unshadowed,
    _T_GuardNoDict: _h__an_guard_no_dict,
    _T_LoadField: _h__an_load_field,
    _T_GetAttrDefault: _h__an_getattr_default,
    _T_LoadTupleItem: _h__an_load_tuple_item,
    _T_LoadMember: _h__an_load_member,
    _T_StoreMember: _h__an_store_member,
    _T_GuardFieldIs: _h__an_guard_field_is,
    _T_StoreField: _h__an_store_field,
    _T_DeleteField: _h__an_delete_field,
    _T_LoadGetSet: _h__an_load_getset,
    _T_GuardCell: _h__an_guard_cell,
    _T_GuardGlobal: _h__an_guard_global,
    _T_ReadGlobal: _h__an_read_global,
    _T_GuardFunction: _h__an_guard_function,
    _T_MakeBoundMethod: _h__an_make_bound_method,
    _T_AllocInstance: _h__an_alloc_instance,
    _T_UnboxIntIndex: _h__an_unbox_int_index,
    _T_IntCompareObj: _h__an_int_compare_obj,
    _T_IsInstance: _h__an_isinstance,
    _T_IsInstanceKnown: _h__an_isinstance,
    _T_AbcToken: _h__an_abc_token,
    _T_CallMapCtor: _h__an_call_map_ctor,
    _T_CallKnown: _h__an_call_known,
    _T_CallBound: _h__an_call_bound,
    _T_CallGetter: _h__an_call_getter,
    _T_MakeGen1: _h__an_make_gen1,
    _T_CallBuiltin: _h__an_call_builtin,
    _T_CallLruCache: _h__an_call_lru_cache,
    _T_CallC: _h__an_call_c,
    _T_VirtualRecord: _h__an_virtual_record,
    _T_CallRecord: _h__an_record_with_ctor,
    _T_Call: _h__an_call_vectorcall,
    _T_CallEx: _h__an_call_vectorcall,
    _T_ArrayCacheLoad: _h__an_array_cache_load,
    _T_ArrayDoubleItem: _h__an_array_item_op,
    _T_ArrayIntItem: _h__an_array_item_op,
    _T_StoreArrayDouble: _h__an_array_item_op,
    _T_StoreArrayInt: _h__an_array_item_op,
    _T_Leaf: _h__an_leaf,
})
FALLBACK = None
