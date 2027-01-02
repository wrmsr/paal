# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'verify_ops' (fingerprint=956d8b5f785f1bb8)."""
import typing as ta

from .ops import AllocInstance as _T_AllocInstance
from .ops import ArrayBuf as _T_ArrayBuf
from .ops import ArrayCacheLoad as _T_ArrayCacheLoad
from .ops import ArrayCacheSuspend as _T_ArrayCacheSuspend
from .ops import ArrayDoubleItem as _T_ArrayDoubleItem
from .ops import ArrayIntItem as _T_ArrayIntItem
from .ops import ArrayUnlock as _T_ArrayUnlock
from .ops import BuildDict as _T_BuildDict
from .ops import BuildEmptyDict as _T_BuildEmptyDict
from .ops import BuildEmptySet as _T_BuildEmptySet
from .ops import BuildIntList as _T_BuildIntList
from .ops import BuildList as _T_BuildList
from .ops import BuildTuple as _T_BuildTuple
from .ops import ByteArrayItem as _T_ByteArrayItem
from .ops import BytesConcat as _T_BytesConcat
from .ops import BytesItem as _T_BytesItem
from .ops import CallGetter as _T_CallGetter
from .ops import Compare as _T_Compare
from .ops import DictGet as _T_DictGet
from .ops import DictItem as _T_DictItem
from .ops import DictPop as _T_DictPop
from .ops import ExtractOut as _T_ExtractOut
from .ops import Generic as _T_Generic
from .ops import IntAbs as _T_IntAbs
from .ops import IntBinary as _T_IntBinary
from .ops import IntListAppend as _T_IntListAppend
from .ops import IntListCheckLen as _T_IntListCheckLen
from .ops import IntListItem as _T_IntListItem
from .ops import IntListLen as _T_IntListLen
from .ops import IntListPop as _T_IntListPop
from .ops import IntListReduce as _T_IntListReduce
from .ops import IntListStore as _T_IntListStore
from .ops import IntToFloat as _T_IntToFloat
from .ops import IntToStr as _T_IntToStr
from .ops import IntWideChain as _T_IntWideChain
from .ops import Item as _T_Item
from .ops import LoadMember as _T_LoadMember
from .ops import MakeContainer as _T_MakeContainer
from .ops import MaterializeLocal as _T_MaterializeLocal
from .ops import ObjectLock as _T_ObjectLock
from .ops import PolyEq as _T_PolyEq
from .ops import Release as _T_Release
from .ops import SetAdd as _T_SetAdd
from .ops import SetDiscard as _T_SetDiscard
from .ops import StoreArrayDouble as _T_StoreArrayDouble
from .ops import StoreArrayInt as _T_StoreArrayInt
from .ops import StoreByteArrayItem as _T_StoreByteArrayItem
from .ops import StoreDictItem as _T_StoreDictItem
from .ops import StoreField as _T_StoreField
from .ops import StoreListInt as _T_StoreListInt
from .ops import StoreMember as _T_StoreMember
from .ops import StrConcat as _T_StrConcat
from .ops import StructCheckOffset as _T_StructCheckOffset
from .ops import StructPack as _T_StructPack
from .ops import StructPackInto as _T_StructPackInto
from .ops import StructUnpackByteArray as _T_StructUnpackByteArray
from .ops import StructUnpackBytes as _T_StructUnpackBytes
from .ops import TupleFloatItem as _T_TupleFloatItem
from .ops import TupleIntItem as _T_TupleIntItem
from .ops import TupleSplice as _T_TupleSplice
from .ops import VirtualDict as _T_VirtualDict
from .ops import VirtualFunc as _T_VirtualFunc
from .ops import VirtualList as _T_VirtualList
from .ops import VirtualRangeIter as _T_VirtualRangeIter
from .ops import VirtualSeqIter as _T_VirtualSeqIter
from .ops import VirtualTupleIter as _T_VirtualTupleIter
from .ops import VirtualZipIter as _T_VirtualZipIter
from .ops import ZipVal as _T_ZipVal
from .verifyrules import _v_alloc_instance as _h__v_alloc_instance
from .verifyrules import _v_array_buf as _h__v_array_buf
from .verifyrules import _v_array_cache_load as _h__v_array_cache_load
from .verifyrules import _v_array_cache_suspend as _h__v_array_cache_suspend
from .verifyrules import _v_array_item as _h__v_array_item
from .verifyrules import _v_array_unlock as _h__v_array_unlock
from .verifyrules import _v_build_dict as _h__v_build_dict
from .verifyrules import _v_build_empty as _h__v_build_empty
from .verifyrules import _v_build_int_list as _h__v_build_int_list
from .verifyrules import _v_build_seq as _h__v_build_seq
from .verifyrules import _v_bytearray_item as _h__v_bytearray_item
from .verifyrules import _v_bytes_item as _h__v_bytes_item
from .verifyrules import _v_call_getter as _h__v_call_getter
from .verifyrules import _v_compare as _h__v_compare
from .verifyrules import _v_concat as _h__v_concat
from .verifyrules import _v_dict_pop as _h__v_dict_pop
from .verifyrules import _v_extract_out as _h__v_extract_out
from .verifyrules import _v_generic as _h__v_generic
from .verifyrules import _v_int_abs as _h__v_int_abs
from .verifyrules import _v_int_binary as _h__v_int_binary
from .verifyrules import _v_int_list_append_or_len as _h__v_int_list_append_or_len
from .verifyrules import _v_int_list_check_len as _h__v_int_list_check_len
from .verifyrules import _v_int_list_item_or_store as _h__v_int_list_item_or_store
from .verifyrules import _v_int_list_pop_or_reduce as _h__v_int_list_pop_or_reduce
from .verifyrules import _v_int_to_float as _h__v_int_to_float
from .verifyrules import _v_int_to_str as _h__v_int_to_str
from .verifyrules import _v_int_wide_chain as _h__v_int_wide_chain
from .verifyrules import _v_item as _h__v_item
from .verifyrules import _v_load_member as _h__v_load_member
from .verifyrules import _v_make_container as _h__v_make_container
from .verifyrules import _v_materialize_local as _h__v_materialize_local
from .verifyrules import _v_object_lock as _h__v_object_lock
from .verifyrules import _v_poly_eq as _h__v_poly_eq
from .verifyrules import _v_ref_key_2 as _h__v_ref_key_2
from .verifyrules import _v_ref_key_3 as _h__v_ref_key_3
from .verifyrules import _v_release as _h__v_release
from .verifyrules import _v_store_array_double as _h__v_store_array_double
from .verifyrules import _v_store_array_int as _h__v_store_array_int
from .verifyrules import _v_store_bytearray_item as _h__v_store_bytearray_item
from .verifyrules import _v_store_field as _h__v_store_field
from .verifyrules import _v_store_list_int as _h__v_store_list_int
from .verifyrules import _v_store_member as _h__v_store_member
from .verifyrules import _v_struct_check_offset as _h__v_struct_check_offset
from .verifyrules import _v_struct_pack as _h__v_struct_pack
from .verifyrules import _v_struct_unpack as _h__v_struct_unpack
from .verifyrules import _v_tuple_int_item as _h__v_tuple_int_item
from .verifyrules import _v_tuple_splice as _h__v_tuple_splice
from .verifyrules import _v_virtual_dict as _h__v_virtual_dict
from .verifyrules import _v_virtual_func as _h__v_virtual_func
from .verifyrules import _v_virtual_list as _h__v_virtual_list
from .verifyrules import _v_virtual_range_iter as _h__v_virtual_range_iter
from .verifyrules import _v_virtual_seq_iter as _h__v_virtual_seq_iter
from .verifyrules import _v_virtual_tuple_iter as _h__v_virtual_tuple_iter
from .verifyrules import _v_virtual_zip_iter as _h__v_virtual_zip_iter
from .verifyrules import _v_zip_val as _h__v_zip_val


##


MATCHER_NAME: str = 'verify_ops'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '956d8b5f785f1bb8c261ef822a710c1d913ee7c70e7a0140a115a528fd7e3c01'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_v_virtual_list',
    '_v_virtual_dict',
    '_v_build_empty',
    '_v_build_dict',
    '_v_alloc_instance',
    '_v_materialize_local',
    '_v_build_int_list',
    '_v_int_list_item_or_store',
    '_v_int_list_append_or_len',
    '_v_int_list_pop_or_reduce',
    '_v_int_list_check_len',
    '_v_int_binary',
    '_v_int_wide_chain',
    '_v_int_abs',
    '_v_virtual_seq_iter',
    '_v_virtual_func',
    '_v_virtual_tuple_iter',
    '_v_virtual_zip_iter',
    '_v_zip_val',
    '_v_int_to_float',
    '_v_virtual_range_iter',
    '_v_dict_pop',
    '_v_release',
    '_v_make_container',
    '_v_build_seq',
    '_v_concat',
    '_v_tuple_splice',
    '_v_int_to_str',
    '_v_ref_key_2',
    '_v_ref_key_3',
    '_v_load_member',
    '_v_store_member',
    '_v_struct_pack',
    '_v_struct_check_offset',
    '_v_struct_unpack',
    '_v_array_buf',
    '_v_object_lock',
    '_v_store_field',
    '_v_array_unlock',
    '_v_array_cache_load',
    '_v_array_cache_suspend',
    '_v_tuple_int_item',
    '_v_bytes_item',
    '_v_bytearray_item',
    '_v_store_bytearray_item',
    '_v_item',
    '_v_store_list_int',
    '_v_array_item',
    '_v_store_array_double',
    '_v_store_array_int',
    '_v_poly_eq',
    '_v_extract_out',
    '_v_call_getter',
    '_v_compare',
    '_v_generic',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_VirtualList: _h__v_virtual_list,
    _T_VirtualDict: _h__v_virtual_dict,
    _T_BuildEmptyDict: _h__v_build_empty,
    _T_BuildEmptySet: _h__v_build_empty,
    _T_BuildDict: _h__v_build_dict,
    _T_AllocInstance: _h__v_alloc_instance,
    _T_MaterializeLocal: _h__v_materialize_local,
    _T_BuildIntList: _h__v_build_int_list,
    _T_IntListItem: _h__v_int_list_item_or_store,
    _T_IntListStore: _h__v_int_list_item_or_store,
    _T_IntListAppend: _h__v_int_list_append_or_len,
    _T_IntListLen: _h__v_int_list_append_or_len,
    _T_IntListPop: _h__v_int_list_pop_or_reduce,
    _T_IntListReduce: _h__v_int_list_pop_or_reduce,
    _T_IntListCheckLen: _h__v_int_list_check_len,
    _T_IntBinary: _h__v_int_binary,
    _T_IntWideChain: _h__v_int_wide_chain,
    _T_IntAbs: _h__v_int_abs,
    _T_VirtualSeqIter: _h__v_virtual_seq_iter,
    _T_VirtualFunc: _h__v_virtual_func,
    _T_VirtualTupleIter: _h__v_virtual_tuple_iter,
    _T_VirtualZipIter: _h__v_virtual_zip_iter,
    _T_ZipVal: _h__v_zip_val,
    _T_IntToFloat: _h__v_int_to_float,
    _T_VirtualRangeIter: _h__v_virtual_range_iter,
    _T_DictPop: _h__v_dict_pop,
    _T_Release: _h__v_release,
    _T_MakeContainer: _h__v_make_container,
    _T_BuildTuple: _h__v_build_seq,
    _T_BuildList: _h__v_build_seq,
    _T_StrConcat: _h__v_concat,
    _T_BytesConcat: _h__v_concat,
    _T_TupleSplice: _h__v_tuple_splice,
    _T_IntToStr: _h__v_int_to_str,
    _T_SetAdd: _h__v_ref_key_2,
    _T_SetDiscard: _h__v_ref_key_2,
    _T_DictItem: _h__v_ref_key_2,
    _T_DictGet: _h__v_ref_key_3,
    _T_StoreDictItem: _h__v_ref_key_3,
    _T_LoadMember: _h__v_load_member,
    _T_StoreMember: _h__v_store_member,
    _T_StructPack: _h__v_struct_pack,
    _T_StructPackInto: _h__v_struct_pack,
    _T_StructCheckOffset: _h__v_struct_check_offset,
    _T_StructUnpackBytes: _h__v_struct_unpack,
    _T_StructUnpackByteArray: _h__v_struct_unpack,
    _T_ArrayBuf: _h__v_array_buf,
    _T_ObjectLock: _h__v_object_lock,
    _T_StoreField: _h__v_store_field,
    _T_ArrayUnlock: _h__v_array_unlock,
    _T_ArrayCacheLoad: _h__v_array_cache_load,
    _T_ArrayCacheSuspend: _h__v_array_cache_suspend,
    _T_TupleIntItem: _h__v_tuple_int_item,
    _T_TupleFloatItem: _h__v_tuple_int_item,
    _T_BytesItem: _h__v_bytes_item,
    _T_ByteArrayItem: _h__v_bytearray_item,
    _T_StoreByteArrayItem: _h__v_store_bytearray_item,
    _T_Item: _h__v_item,
    _T_StoreListInt: _h__v_store_list_int,
    _T_ArrayDoubleItem: _h__v_array_item,
    _T_ArrayIntItem: _h__v_array_item,
    _T_StoreArrayDouble: _h__v_store_array_double,
    _T_StoreArrayInt: _h__v_store_array_int,
    _T_PolyEq: _h__v_poly_eq,
    _T_ExtractOut: _h__v_extract_out,
    _T_CallGetter: _h__v_call_getter,
    _T_Compare: _h__v_compare,
    _T_Generic: _h__v_generic,
})
FALLBACK = None
