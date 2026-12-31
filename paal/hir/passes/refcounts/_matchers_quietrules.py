# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'quiet_release_effects' (fingerprint=cac220e5316dfcbb)."""
import typing as ta

from ...ir.ops import BuildDict as _T_BuildDict
from ...ir.ops import BuildList as _T_BuildList
from ...ir.ops import BuildTuple as _T_BuildTuple
from ...ir.ops import CallC as _T_CallC
from ...ir.ops import Close as _T_Close
from ...ir.ops import DeleteField as _T_DeleteField
from ...ir.ops import DictGet as _T_DictGet
from ...ir.ops import DictItem as _T_DictItem
from ...ir.ops import DictPop as _T_DictPop
from ...ir.ops import Dup as _T_Dup
from ...ir.ops import GuardType as _T_GuardType
from ...ir.ops import Item as _T_Item
from ...ir.ops import ListAppend as _T_ListAppend
from ...ir.ops import LoadField as _T_LoadField
from ...ir.ops import LoadStack as _T_LoadStack
from ...ir.ops import LoadTupleItem as _T_LoadTupleItem
from ...ir.ops import MaterializeLocal as _T_MaterializeLocal
from ...ir.ops import ReadGlobal as _T_ReadGlobal
from ...ir.ops import SetDiscard as _T_SetDiscard
from ...ir.ops import SetFuncAttr as _T_SetFuncAttr
from ...ir.ops import StoreDictItem as _T_StoreDictItem
from ...ir.ops import StoreField as _T_StoreField
from ...ir.ops import StoreListInt as _T_StoreListInt
from ...ir.ops import StoreListSlice as _T_StoreListSlice
from ...ir.ops import StoreLocal as _T_StoreLocal
from ...ir.ops import SwapLocal as _T_SwapLocal
from ...ir.ops import TupleItem as _T_TupleItem
from ...ir.ops import TypeOf as _T_TypeOf
from ...ir.ops import UnboxFloat as _T_UnboxFloat
from ...ir.ops import UnboxInt as _T_UnboxInt
from ...ir.ops import UnboxNumber as _T_UnboxNumber
from ...ir.ops import VirtualDictIter as _T_VirtualDictIter
from ...ir.ops import VirtualEnumIter as _T_VirtualEnumIter
from ...ir.ops import VirtualSeqIter as _T_VirtualSeqIter
from ...ir.ops import VirtualSetIter as _T_VirtualSetIter
from ...ir.ops import VirtualTupleIter as _T_VirtualTupleIter
from ...ir.ops import VirtualZipIter as _T_VirtualZipIter
from .quietrules import _q_build_composite as _h__q_build_composite
from .quietrules import _q_call_c as _h__q_call_c
from .quietrules import _q_close as _h__q_close
from .quietrules import _q_delete_field as _h__q_delete_field
from .quietrules import _q_dict_pop as _h__q_dict_pop
from .quietrules import _q_dict_read as _h__q_dict_read
from .quietrules import _q_dup as _h__q_dup
from .quietrules import _q_guard_type as _h__q_guard_type
from .quietrules import _q_item as _h__q_item
from .quietrules import _q_load_field as _h__q_load_field
from .quietrules import _q_load_stack as _h__q_load_stack
from .quietrules import _q_local_write as _h__q_local_write
from .quietrules import _q_read_global as _h__q_read_global
from .quietrules import _q_set_discard as _h__q_set_discard
from .quietrules import _q_steal_arg1 as _h__q_steal_arg1
from .quietrules import _q_store_dict_item as _h__q_store_dict_item
from .quietrules import _q_store_field as _h__q_store_field
from .quietrules import _q_store_list_int as _h__q_store_list_int
from .quietrules import _q_store_list_slice as _h__q_store_list_slice
from .quietrules import _q_tuple_item as _h__q_tuple_item
from .quietrules import _q_type_of as _h__q_type_of
from .quietrules import _q_unbox as _h__q_unbox
from .quietrules import _q_virtual_ref_iter as _h__q_virtual_ref_iter
from .quietrules import _q_virtual_tuple_iter as _h__q_virtual_tuple_iter


##


MATCHER_NAME: str = 'quiet_release_effects'
IMPLEMENTATION_KEY: str = '76dc52ccc072cbe88bf27c5a1481693329b6629650f49ff70ebd1232f6bc182b'
FINGERPRINT: str = 'cac220e5316dfcbbf37b3fd8f6a3688eaeb7016164bc2b48686614dc9021933f'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_q_load_stack',
    '_q_load_field',
    '_q_unbox',
    '_q_guard_type',
    '_q_tuple_item',
    '_q_item',
    '_q_dict_read',
    '_q_read_global',
    '_q_type_of',
    '_q_dup',
    '_q_close',
    '_q_local_write',
    '_q_store_field',
    '_q_delete_field',
    '_q_store_list_int',
    '_q_store_list_slice',
    '_q_store_dict_item',
    '_q_set_discard',
    '_q_dict_pop',
    '_q_call_c',
    '_q_build_composite',
    '_q_steal_arg1',
    '_q_virtual_ref_iter',
    '_q_virtual_tuple_iter',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_LoadStack: _h__q_load_stack,
    _T_LoadField: _h__q_load_field,
    _T_UnboxInt: _h__q_unbox,
    _T_UnboxFloat: _h__q_unbox,
    _T_UnboxNumber: _h__q_unbox,
    _T_GuardType: _h__q_guard_type,
    _T_TupleItem: _h__q_tuple_item,
    _T_LoadTupleItem: _h__q_tuple_item,
    _T_Item: _h__q_item,
    _T_DictItem: _h__q_dict_read,
    _T_DictGet: _h__q_dict_read,
    _T_ReadGlobal: _h__q_read_global,
    _T_TypeOf: _h__q_type_of,
    _T_Dup: _h__q_dup,
    _T_Close: _h__q_close,
    _T_StoreLocal: _h__q_local_write,
    _T_SwapLocal: _h__q_local_write,
    _T_MaterializeLocal: _h__q_local_write,
    _T_StoreField: _h__q_store_field,
    _T_DeleteField: _h__q_delete_field,
    _T_StoreListInt: _h__q_store_list_int,
    _T_StoreListSlice: _h__q_store_list_slice,
    _T_StoreDictItem: _h__q_store_dict_item,
    _T_SetDiscard: _h__q_set_discard,
    _T_DictPop: _h__q_dict_pop,
    _T_CallC: _h__q_call_c,
    _T_BuildTuple: _h__q_build_composite,
    _T_BuildList: _h__q_build_composite,
    _T_BuildDict: _h__q_build_composite,
    _T_ListAppend: _h__q_steal_arg1,
    _T_SetFuncAttr: _h__q_steal_arg1,
    _T_VirtualDictIter: _h__q_virtual_ref_iter,
    _T_VirtualEnumIter: _h__q_virtual_ref_iter,
    _T_VirtualSeqIter: _h__q_virtual_ref_iter,
    _T_VirtualSetIter: _h__q_virtual_ref_iter,
    _T_VirtualTupleIter: _h__q_virtual_tuple_iter,
    _T_VirtualZipIter: _h__q_virtual_tuple_iter,
})
FALLBACK = None
