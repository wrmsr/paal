# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'pea_stepping' (fingerprint=0330f9735c10682d)."""
import typing as ta

from paal.hir.ir.ops import AllocInstance as _T_AllocInstance
from paal.hir.ir.ops import BoolOf as _T_BoolOf
from paal.hir.ir.ops import BuildDict as _T_BuildDict
from paal.hir.ir.ops import BuildEmptyDict as _T_BuildEmptyDict
from paal.hir.ir.ops import BuildList as _T_BuildList
from paal.hir.ir.ops import BuildTuple as _T_BuildTuple
from paal.hir.ir.ops import CallC as _T_CallC
from paal.hir.ir.ops import CallRecord as _T_CallRecord
from paal.hir.ir.ops import Close as _T_Close
from paal.hir.ir.ops import Contains as _T_Contains
from paal.hir.ir.ops import DictGet as _T_DictGet
from paal.hir.ir.ops import DictItem as _T_DictItem
from paal.hir.ir.ops import DictPop as _T_DictPop
from paal.hir.ir.ops import Dup as _T_Dup
from paal.hir.ir.ops import GuardEmptyDict as _T_GuardEmptyDict
from paal.hir.ir.ops import GuardListOrTuple as _T_GuardListOrTuple
from paal.hir.ir.ops import GuardNoDict as _T_GuardNoDict
from paal.hir.ir.ops import GuardNonNull as _T_GuardNonNull
from paal.hir.ir.ops import GuardTupleLen as _T_GuardTupleLen
from paal.hir.ir.ops import GuardType as _T_GuardType
from paal.hir.ir.ops import GuardUnshadowed as _T_GuardUnshadowed
from paal.hir.ir.ops import IsInstance as _T_IsInstance
from paal.hir.ir.ops import IsInstanceKnown as _T_IsInstanceKnown
from paal.hir.ir.ops import IsNone as _T_IsNone
from paal.hir.ir.ops import IsSame as _T_IsSame
from paal.hir.ir.ops import Item as _T_Item
from paal.hir.ir.ops import Length as _T_Length
from paal.hir.ir.ops import ListAppend as _T_ListAppend
from paal.hir.ir.ops import ListExtend as _T_ListExtend
from paal.hir.ir.ops import ListToTuple as _T_ListToTuple
from paal.hir.ir.ops import LoadField as _T_LoadField
from paal.hir.ir.ops import LoadLocal as _T_LoadLocal
from paal.hir.ir.ops import LoadMember as _T_LoadMember
from paal.hir.ir.ops import LoadTupleItem as _T_LoadTupleItem
from paal.hir.ir.ops import MaterializeLocal as _T_MaterializeLocal
from paal.hir.ir.ops import Release as _T_Release
from paal.hir.ir.ops import Resumed as _T_Resumed
from paal.hir.ir.ops import StoreDictItem as _T_StoreDictItem
from paal.hir.ir.ops import StoreField as _T_StoreField
from paal.hir.ir.ops import StoreListInt as _T_StoreListInt
from paal.hir.ir.ops import StoreLocal as _T_StoreLocal
from paal.hir.ir.ops import StoreMember as _T_StoreMember
from paal.hir.ir.ops import SwapLocal as _T_SwapLocal
from paal.hir.ir.ops import Truth as _T_Truth
from paal.hir.ir.ops import TupleCompare as _T_TupleCompare
from paal.hir.ir.ops import TupleEqual as _T_TupleEqual
from paal.hir.ir.ops import TupleItem as _T_TupleItem
from paal.hir.ir.ops import TypeOf as _T_TypeOf
from paal.hir.ir.ops import UnboxFloat as _T_UnboxFloat
from paal.hir.ir.ops import UnboxInt as _T_UnboxInt
from paal.hir.ir.ops import UnboxNumber as _T_UnboxNumber
from paal.hir.ir.ops import UnpackList as _T_UnpackList
from paal.hir.passes.escape.pea.steprules import _step_alloc_dict as _h__step_alloc_dict
from paal.hir.passes.escape.pea.steprules import _step_alloc_empty_dict as _h__step_alloc_empty_dict
from paal.hir.passes.escape.pea.steprules import _step_alloc_instance as _h__step_alloc_instance
from paal.hir.passes.escape.pea.steprules import _step_alloc_list as _h__step_alloc_list
from paal.hir.passes.escape.pea.steprules import _step_alloc_record as _h__step_alloc_record
from paal.hir.passes.escape.pea.steprules import _step_alloc_tuple as _h__step_alloc_tuple
from paal.hir.passes.escape.pea.steprules import _step_call_c as _h__step_call_c
from paal.hir.passes.escape.pea.steprules import _step_close as _h__step_close
from paal.hir.passes.escape.pea.steprules import _step_contains as _h__step_contains
from paal.hir.passes.escape.pea.steprules import _step_dict_get as _h__step_dict_get
from paal.hir.passes.escape.pea.steprules import _step_dict_item as _h__step_dict_item
from paal.hir.passes.escape.pea.steprules import _step_dict_pop as _h__step_dict_pop
from paal.hir.passes.escape.pea.steprules import _step_dup as _h__step_dup
from paal.hir.passes.escape.pea.steprules import _step_guard_empty_dict as _h__step_guard_empty_dict
from paal.hir.passes.escape.pea.steprules import _step_guard_list_or_tuple as _h__step_guard_list_or_tuple
from paal.hir.passes.escape.pea.steprules import _step_guard_no_dict as _h__step_guard_no_dict
from paal.hir.passes.escape.pea.steprules import _step_guard_non_null as _h__step_guard_non_null
from paal.hir.passes.escape.pea.steprules import _step_guard_tuple_len as _h__step_guard_tuple_len
from paal.hir.passes.escape.pea.steprules import _step_guard_type as _h__step_guard_type
from paal.hir.passes.escape.pea.steprules import _step_guard_unshadowed as _h__step_guard_unshadowed
from paal.hir.passes.escape.pea.steprules import _step_is_none as _h__step_is_none
from paal.hir.passes.escape.pea.steprules import _step_is_same as _h__step_is_same
from paal.hir.passes.escape.pea.steprules import _step_isinstance as _h__step_isinstance
from paal.hir.passes.escape.pea.steprules import _step_item as _h__step_item
from paal.hir.passes.escape.pea.steprules import _step_length as _h__step_length
from paal.hir.passes.escape.pea.steprules import _step_list_append as _h__step_list_append
from paal.hir.passes.escape.pea.steprules import _step_list_extend as _h__step_list_extend
from paal.hir.passes.escape.pea.steprules import _step_list_to_tuple as _h__step_list_to_tuple
from paal.hir.passes.escape.pea.steprules import _step_load_field as _h__step_load_field
from paal.hir.passes.escape.pea.steprules import _step_load_local as _h__step_load_local
from paal.hir.passes.escape.pea.steprules import _step_load_member as _h__step_load_member
from paal.hir.passes.escape.pea.steprules import _step_materialize_local as _h__step_materialize_local
from paal.hir.passes.escape.pea.steprules import _step_release as _h__step_release
from paal.hir.passes.escape.pea.steprules import _step_resumed as _h__step_resumed
from paal.hir.passes.escape.pea.steprules import _step_store_dict_item as _h__step_store_dict_item
from paal.hir.passes.escape.pea.steprules import _step_store_field as _h__step_store_field
from paal.hir.passes.escape.pea.steprules import _step_store_list_int as _h__step_store_list_int
from paal.hir.passes.escape.pea.steprules import _step_store_member as _h__step_store_member
from paal.hir.passes.escape.pea.steprules import _step_store_or_swap_local as _h__step_store_or_swap_local
from paal.hir.passes.escape.pea.steprules import _step_truth as _h__step_truth
from paal.hir.passes.escape.pea.steprules import _step_tuple_compare as _h__step_tuple_compare
from paal.hir.passes.escape.pea.steprules import _step_tuple_equal as _h__step_tuple_equal
from paal.hir.passes.escape.pea.steprules import _step_tuple_item as _h__step_tuple_item
from paal.hir.passes.escape.pea.steprules import _step_type_of as _h__step_type_of
from paal.hir.passes.escape.pea.steprules import _step_unbox_scalar as _h__step_unbox_scalar
from paal.hir.passes.escape.pea.steprules import _step_unpack_list as _h__step_unpack_list


##


MATCHER_NAME: str = 'pea_stepping'
IMPLEMENTATION_KEY: str = '255e1d6b09a55fa192e70bc26667d044e0edbe29263043e33962f52b10673d23'
FINGERPRINT: str = '0330f9735c10682dd1a9328426521a0ee6488750dcc0004a21e3f7e48d86e2d1'
RULE_NAMES: tuple[str, ...] = (
    '_step_alloc_instance',
    '_step_alloc_record',
    '_step_alloc_tuple',
    '_step_alloc_list',
    '_step_alloc_empty_dict',
    '_step_alloc_dict',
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
