# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'pea_stepping' (fingerprint=ce7e2bad0e0e1673)."""
import typing as ta

from ....ir.ops import AllocInstance as _T_AllocInstance
from ....ir.ops import BoolOf as _T_BoolOf
from ....ir.ops import BuildDict as _T_BuildDict
from ....ir.ops import BuildEmptyDict as _T_BuildEmptyDict
from ....ir.ops import BuildList as _T_BuildList
from ....ir.ops import BuildTuple as _T_BuildTuple
from ....ir.ops import CallBound as _T_CallBound
from ....ir.ops import CallC as _T_CallC
from ....ir.ops import CallKnown as _T_CallKnown
from ....ir.ops import CallRecord as _T_CallRecord
from ....ir.ops import Close as _T_Close
from ....ir.ops import Contains as _T_Contains
from ....ir.ops import DictGet as _T_DictGet
from ....ir.ops import DictItem as _T_DictItem
from ....ir.ops import DictPop as _T_DictPop
from ....ir.ops import Dup as _T_Dup
from ....ir.ops import GuardEmptyDict as _T_GuardEmptyDict
from ....ir.ops import GuardListOrTuple as _T_GuardListOrTuple
from ....ir.ops import GuardNoDict as _T_GuardNoDict
from ....ir.ops import GuardNonNull as _T_GuardNonNull
from ....ir.ops import GuardTupleLen as _T_GuardTupleLen
from ....ir.ops import GuardType as _T_GuardType
from ....ir.ops import GuardUnshadowed as _T_GuardUnshadowed
from ....ir.ops import IsInstance as _T_IsInstance
from ....ir.ops import IsInstanceKnown as _T_IsInstanceKnown
from ....ir.ops import IsNone as _T_IsNone
from ....ir.ops import IsSame as _T_IsSame
from ....ir.ops import Item as _T_Item
from ....ir.ops import Length as _T_Length
from ....ir.ops import ListAppend as _T_ListAppend
from ....ir.ops import ListExtend as _T_ListExtend
from ....ir.ops import ListToTuple as _T_ListToTuple
from ....ir.ops import LoadField as _T_LoadField
from ....ir.ops import LoadLocal as _T_LoadLocal
from ....ir.ops import LoadMember as _T_LoadMember
from ....ir.ops import LoadTupleItem as _T_LoadTupleItem
from ....ir.ops import MaterializeLocal as _T_MaterializeLocal
from ....ir.ops import Release as _T_Release
from ....ir.ops import Resumed as _T_Resumed
from ....ir.ops import StoreDictItem as _T_StoreDictItem
from ....ir.ops import StoreField as _T_StoreField
from ....ir.ops import StoreListInt as _T_StoreListInt
from ....ir.ops import StoreLocal as _T_StoreLocal
from ....ir.ops import StoreMember as _T_StoreMember
from ....ir.ops import SwapLocal as _T_SwapLocal
from ....ir.ops import Truth as _T_Truth
from ....ir.ops import TupleCompare as _T_TupleCompare
from ....ir.ops import TupleEqual as _T_TupleEqual
from ....ir.ops import TupleItem as _T_TupleItem
from ....ir.ops import TypeOf as _T_TypeOf
from ....ir.ops import UnboxFloat as _T_UnboxFloat
from ....ir.ops import UnboxInt as _T_UnboxInt
from ....ir.ops import UnboxNumber as _T_UnboxNumber
from ....ir.ops import UnpackList as _T_UnpackList
from .steprules_access import _step_call_c as _h__step_call_c
from .steprules_access import _step_dict_get as _h__step_dict_get
from .steprules_access import _step_dict_item as _h__step_dict_item
from .steprules_access import _step_dict_pop as _h__step_dict_pop
from .steprules_access import _step_item as _h__step_item
from .steprules_access import _step_list_append as _h__step_list_append
from .steprules_access import _step_list_extend as _h__step_list_extend
from .steprules_access import _step_list_to_tuple as _h__step_list_to_tuple
from .steprules_access import _step_load_field as _h__step_load_field
from .steprules_access import _step_load_member as _h__step_load_member
from .steprules_access import _step_store_dict_item as _h__step_store_dict_item
from .steprules_access import _step_store_field as _h__step_store_field
from .steprules_access import _step_store_list_int as _h__step_store_list_int
from .steprules_access import _step_store_member as _h__step_store_member
from .steprules_access import _step_tuple_compare as _h__step_tuple_compare
from .steprules_access import _step_tuple_equal as _h__step_tuple_equal
from .steprules_access import _step_tuple_item as _h__step_tuple_item
from .steprules_access import _step_unpack_list as _h__step_unpack_list
from .steprules_alloc import _step_alloc_dict as _h__step_alloc_dict
from .steprules_alloc import _step_alloc_empty_dict as _h__step_alloc_empty_dict
from .steprules_alloc import _step_alloc_instance as _h__step_alloc_instance
from .steprules_alloc import _step_alloc_list as _h__step_alloc_list
from .steprules_alloc import _step_alloc_multi_ret as _h__step_alloc_multi_ret
from .steprules_alloc import _step_alloc_record as _h__step_alloc_record
from .steprules_alloc import _step_alloc_tuple as _h__step_alloc_tuple
from .steprules_alloc import _step_close as _h__step_close
from .steprules_alloc import _step_dup as _h__step_dup
from .steprules_alloc import _step_load_local as _h__step_load_local
from .steprules_alloc import _step_materialize_local as _h__step_materialize_local
from .steprules_alloc import _step_release as _h__step_release
from .steprules_alloc import _step_resumed as _h__step_resumed
from .steprules_alloc import _step_store_or_swap_local as _h__step_store_or_swap_local
from .steprules_alloc import _step_unbox_scalar as _h__step_unbox_scalar
from .steprules_guards import _step_contains as _h__step_contains
from .steprules_guards import _step_guard_empty_dict as _h__step_guard_empty_dict
from .steprules_guards import _step_guard_list_or_tuple as _h__step_guard_list_or_tuple
from .steprules_guards import _step_guard_no_dict as _h__step_guard_no_dict
from .steprules_guards import _step_guard_non_null as _h__step_guard_non_null
from .steprules_guards import _step_guard_tuple_len as _h__step_guard_tuple_len
from .steprules_guards import _step_guard_type as _h__step_guard_type
from .steprules_guards import _step_guard_unshadowed as _h__step_guard_unshadowed
from .steprules_guards import _step_is_none as _h__step_is_none
from .steprules_guards import _step_is_same as _h__step_is_same
from .steprules_guards import _step_isinstance as _h__step_isinstance
from .steprules_guards import _step_length as _h__step_length
from .steprules_guards import _step_truth as _h__step_truth
from .steprules_guards import _step_type_of as _h__step_type_of


##


MATCHER_NAME: str = 'pea_stepping'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = 'ce7e2bad0e0e167387c3dbed85d23be7f94267a90dae9cb6c2fc70d11a3ea88e'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_step_alloc_instance',
    '_step_alloc_record',
    '_step_alloc_tuple',
    '_step_alloc_list',
    '_step_alloc_empty_dict',
    '_step_alloc_dict',
    '_step_alloc_multi_ret',
    '_step_resumed',
    '_step_unbox_scalar',
    '_step_dup',
    '_step_close',
    '_step_release',
    '_step_load_local',
    '_step_store_or_swap_local',
    '_step_materialize_local',
    '_step_guard_type',
    '_step_guard_non_null',
    '_step_guard_no_dict',
    '_step_guard_unshadowed',
    '_step_guard_tuple_len',
    '_step_guard_list_or_tuple',
    '_step_guard_empty_dict',
    '_step_contains',
    '_step_is_none',
    '_step_is_same',
    '_step_type_of',
    '_step_isinstance',
    '_step_length',
    '_step_truth',
    '_step_load_field',
    '_step_load_member',
    '_step_tuple_item',
    '_step_item',
    '_step_unpack_list',
    '_step_list_to_tuple',
    '_step_dict_item',
    '_step_dict_get',
    '_step_call_c',
    '_step_list_append',
    '_step_list_extend',
    '_step_store_list_int',
    '_step_store_dict_item',
    '_step_dict_pop',
    '_step_store_field',
    '_step_store_member',
    '_step_tuple_equal',
    '_step_tuple_compare',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_AllocInstance: _h__step_alloc_instance,
    _T_CallRecord: _h__step_alloc_record,
    _T_BuildTuple: _h__step_alloc_tuple,
    _T_BuildList: _h__step_alloc_list,
    _T_BuildEmptyDict: _h__step_alloc_empty_dict,
    _T_BuildDict: _h__step_alloc_dict,
    _T_CallKnown: _h__step_alloc_multi_ret,
    _T_CallBound: _h__step_alloc_multi_ret,
    _T_Resumed: _h__step_resumed,
    _T_UnboxInt: _h__step_unbox_scalar,
    _T_UnboxFloat: _h__step_unbox_scalar,
    _T_UnboxNumber: _h__step_unbox_scalar,
    _T_BoolOf: _h__step_unbox_scalar,
    _T_Dup: _h__step_dup,
    _T_Close: _h__step_close,
    _T_Release: _h__step_release,
    _T_LoadLocal: _h__step_load_local,
    _T_StoreLocal: _h__step_store_or_swap_local,
    _T_SwapLocal: _h__step_store_or_swap_local,
    _T_MaterializeLocal: _h__step_materialize_local,
    _T_GuardType: _h__step_guard_type,
    _T_GuardNonNull: _h__step_guard_non_null,
    _T_GuardNoDict: _h__step_guard_no_dict,
    _T_GuardUnshadowed: _h__step_guard_unshadowed,
    _T_GuardTupleLen: _h__step_guard_tuple_len,
    _T_GuardListOrTuple: _h__step_guard_list_or_tuple,
    _T_GuardEmptyDict: _h__step_guard_empty_dict,
    _T_Contains: _h__step_contains,
    _T_IsNone: _h__step_is_none,
    _T_IsSame: _h__step_is_same,
    _T_TypeOf: _h__step_type_of,
    _T_IsInstance: _h__step_isinstance,
    _T_IsInstanceKnown: _h__step_isinstance,
    _T_Length: _h__step_length,
    _T_Truth: _h__step_truth,
    _T_LoadField: _h__step_load_field,
    _T_LoadMember: _h__step_load_member,
    _T_TupleItem: _h__step_tuple_item,
    _T_LoadTupleItem: _h__step_tuple_item,
    _T_Item: _h__step_item,
    _T_UnpackList: _h__step_unpack_list,
    _T_ListToTuple: _h__step_list_to_tuple,
    _T_DictItem: _h__step_dict_item,
    _T_DictGet: _h__step_dict_get,
    _T_CallC: _h__step_call_c,
    _T_ListAppend: _h__step_list_append,
    _T_ListExtend: _h__step_list_extend,
    _T_StoreListInt: _h__step_store_list_int,
    _T_StoreDictItem: _h__step_store_dict_item,
    _T_DictPop: _h__step_dict_pop,
    _T_StoreField: _h__step_store_field,
    _T_StoreMember: _h__step_store_member,
    _T_TupleEqual: _h__step_tuple_equal,
    _T_TupleCompare: _h__step_tuple_compare,
})
FALLBACK = None
