# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'forward_loads_effects' (fingerprint=492cdee1e650e2a6)."""
import typing as ta

from ..ir.ops import ArrayAppendInt as _T_ArrayAppendInt
from ..ir.ops import ArrayPopInt as _T_ArrayPopInt
from ..ir.ops import BuildDict as _T_BuildDict
from ..ir.ops import BuildEmptyDict as _T_BuildEmptyDict
from ..ir.ops import BuildEmptySet as _T_BuildEmptySet
from ..ir.ops import BuildList as _T_BuildList
from ..ir.ops import BuildTuple as _T_BuildTuple
from ..ir.ops import ByteArrayExtend as _T_ByteArrayExtend
from ..ir.ops import ByteArrayExtendZero as _T_ByteArrayExtendZero
from ..ir.ops import CallC as _T_CallC
from ..ir.ops import CallRecord as _T_CallRecord
from ..ir.ops import Close as _T_Close
from ..ir.ops import DictPop as _T_DictPop
from ..ir.ops import GuardType as _T_GuardType
from ..ir.ops import ListAppend as _T_ListAppend
from ..ir.ops import ListExtend as _T_ListExtend
from ..ir.ops import LoadLocal as _T_LoadLocal
from ..ir.ops import MaterializeLocal as _T_MaterializeLocal
from ..ir.ops import Release as _T_Release
from ..ir.ops import SetAdd as _T_SetAdd
from ..ir.ops import SetBinop as _T_SetBinop
from ..ir.ops import SetDiscard as _T_SetDiscard
from ..ir.ops import SetFuncAttr as _T_SetFuncAttr
from ..ir.ops import SetIorSub as _T_SetIorSub
from ..ir.ops import StoreDictItem as _T_StoreDictItem
from ..ir.ops import StoreField as _T_StoreField
from ..ir.ops import StoreListInt as _T_StoreListInt
from ..ir.ops import StoreLocal as _T_StoreLocal
from ..ir.ops import StoreMember as _T_StoreMember
from ..ir.ops import SwapLocal as _T_SwapLocal
from ..ir.ops import UnboxFloat as _T_UnboxFloat
from ..ir.ops import UnboxInt as _T_UnboxInt
from ..ir.ops import VirtualDictIter as _T_VirtualDictIter
from ..ir.ops import VirtualEnumIter as _T_VirtualEnumIter
from ..ir.ops import VirtualSeqIter as _T_VirtualSeqIter
from ..ir.ops import VirtualSetIter as _T_VirtualSetIter
from ..ir.ops import VirtualTupleIter as _T_VirtualTupleIter
from ..ir.ops import VirtualZipIter as _T_VirtualZipIter
from .loadrules import _ef_build_composite as _h__ef_build_composite
from .loadrules import _ef_build_empty as _h__ef_build_empty
from .loadrules import _ef_call_c as _h__ef_call_c
from .loadrules import _ef_call_record as _h__ef_call_record
from .loadrules import _ef_clear_mlens as _h__ef_clear_mlens
from .loadrules import _ef_close as _h__ef_close
from .loadrules import _ef_dict_pop as _h__ef_dict_pop
from .loadrules import _ef_guard_type as _h__ef_guard_type
from .loadrules import _ef_list_append as _h__ef_list_append
from .loadrules import _ef_load_local as _h__ef_load_local
from .loadrules import _ef_materialize_local as _h__ef_materialize_local
from .loadrules import _ef_release as _h__ef_release
from .loadrules import _ef_set_binop as _h__ef_set_binop
from .loadrules import _ef_set_func_attr as _h__ef_set_func_attr
from .loadrules import _ef_set_ior_sub as _h__ef_set_ior_sub
from .loadrules import _ef_store_dict_item as _h__ef_store_dict_item
from .loadrules import _ef_store_field as _h__ef_store_field
from .loadrules import _ef_store_list_int as _h__ef_store_list_int
from .loadrules import _ef_store_local as _h__ef_store_local
from .loadrules import _ef_store_member as _h__ef_store_member
from .loadrules import _ef_swap_local as _h__ef_swap_local
from .loadrules import _ef_unbox as _h__ef_unbox
from .loadrules import _ef_virtual_ref_iter as _h__ef_virtual_ref_iter
from .loadrules import _ef_virtual_tuple_iter as _h__ef_virtual_tuple_iter


##


MATCHER_NAME: str = 'forward_loads_effects'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '492cdee1e650e2a6dc1cc5c71889c4282e57537dc1011c0908a61d9760ada506'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_ef_store_member',
    '_ef_store_field',
    '_ef_unbox',
    '_ef_close',
    '_ef_release',
    '_ef_virtual_ref_iter',
    '_ef_virtual_tuple_iter',
    '_ef_store_local',
    '_ef_swap_local',
    '_ef_load_local',
    '_ef_materialize_local',
    '_ef_build_composite',
    '_ef_call_record',
    '_ef_build_empty',
    '_ef_list_append',
    '_ef_set_func_attr',
    '_ef_clear_mlens',
    '_ef_set_binop',
    '_ef_set_ior_sub',
    '_ef_store_list_int',
    '_ef_store_dict_item',
    '_ef_dict_pop',
    '_ef_call_c',
    '_ef_guard_type',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_StoreMember: _h__ef_store_member,
    _T_StoreField: _h__ef_store_field,
    _T_UnboxInt: _h__ef_unbox,
    _T_UnboxFloat: _h__ef_unbox,
    _T_Close: _h__ef_close,
    _T_Release: _h__ef_release,
    _T_VirtualDictIter: _h__ef_virtual_ref_iter,
    _T_VirtualEnumIter: _h__ef_virtual_ref_iter,
    _T_VirtualSeqIter: _h__ef_virtual_ref_iter,
    _T_VirtualSetIter: _h__ef_virtual_ref_iter,
    _T_VirtualTupleIter: _h__ef_virtual_tuple_iter,
    _T_VirtualZipIter: _h__ef_virtual_tuple_iter,
    _T_StoreLocal: _h__ef_store_local,
    _T_SwapLocal: _h__ef_swap_local,
    _T_LoadLocal: _h__ef_load_local,
    _T_MaterializeLocal: _h__ef_materialize_local,
    _T_BuildTuple: _h__ef_build_composite,
    _T_BuildList: _h__ef_build_composite,
    _T_BuildDict: _h__ef_build_composite,
    _T_CallRecord: _h__ef_call_record,
    _T_BuildEmptyDict: _h__ef_build_empty,
    _T_BuildEmptySet: _h__ef_build_empty,
    _T_ListAppend: _h__ef_list_append,
    _T_SetFuncAttr: _h__ef_set_func_attr,
    _T_ListExtend: _h__ef_clear_mlens,
    _T_ByteArrayExtend: _h__ef_clear_mlens,
    _T_ByteArrayExtendZero: _h__ef_clear_mlens,
    _T_SetAdd: _h__ef_clear_mlens,
    _T_SetDiscard: _h__ef_clear_mlens,
    _T_ArrayAppendInt: _h__ef_clear_mlens,
    _T_ArrayPopInt: _h__ef_clear_mlens,
    _T_SetBinop: _h__ef_set_binop,
    _T_SetIorSub: _h__ef_set_ior_sub,
    _T_StoreListInt: _h__ef_store_list_int,
    _T_StoreDictItem: _h__ef_store_dict_item,
    _T_DictPop: _h__ef_dict_pop,
    _T_CallC: _h__ef_call_c,
    _T_GuardType: _h__ef_guard_type,
})
FALLBACK = None
