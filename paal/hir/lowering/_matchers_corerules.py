# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lower_core' (fingerprint=111abff473adbd87)."""
import typing as ta

from ..ir.ops import BoolNot as _T_BoolNot
from ..ir.ops import BoolOf as _T_BoolOf
from ..ir.ops import BoxBool as _T_BoxBool
from ..ir.ops import BoxFloat as _T_BoxFloat
from ..ir.ops import BoxInt as _T_BoxInt
from ..ir.ops import Close as _T_Close
from ..ir.ops import Const as _T_Const
from ..ir.ops import ConstBool as _T_ConstBool
from ..ir.ops import ConstFloat as _T_ConstFloat
from ..ir.ops import ConstInt as _T_ConstInt
from ..ir.ops import DictIterVal as _T_DictIterVal
from ..ir.ops import Dup as _T_Dup
from ..ir.ops import EnumIdx as _T_EnumIdx
from ..ir.ops import ExtractOut as _T_ExtractOut
from ..ir.ops import FloatBinary as _T_FloatBinary
from ..ir.ops import FloatCompare as _T_FloatCompare
from ..ir.ops import FloatIterVal as _T_FloatIterVal
from ..ir.ops import FloatSqrt as _T_FloatSqrt
from ..ir.ops import FloatToInt as _T_FloatToInt
from ..ir.ops import FloatTrig as _T_FloatTrig
from ..ir.ops import Generic as _T_Generic
from ..ir.ops import GetAttrDefault as _T_GetAttrDefault
from ..ir.ops import GetIter as _T_GetIter
from ..ir.ops import GuardFunction as _T_GuardFunction
from ..ir.ops import GuardGlobal as _T_GuardGlobal
from ..ir.ops import GuardIs as _T_GuardIs
from ..ir.ops import GuardNoFrameObject as _T_GuardNoFrameObject
from ..ir.ops import GuardType as _T_GuardType
from ..ir.ops import GuardUnshadowed as _T_GuardUnshadowed
from ..ir.ops import IntBinary as _T_IntBinary
from ..ir.ops import IntCompare as _T_IntCompare
from ..ir.ops import IntToFloat as _T_IntToFloat
from ..ir.ops import IntWideChain as _T_IntWideChain
from ..ir.ops import IsNone as _T_IsNone
from ..ir.ops import IsSame as _T_IsSame
from ..ir.ops import IsTrue as _T_IsTrue
from ..ir.ops import IterItem as _T_IterItem
from ..ir.ops import LoadField as _T_LoadField
from ..ir.ops import LoadLocal as _T_LoadLocal
from ..ir.ops import LoadStack as _T_LoadStack
from ..ir.ops import MaterializeLocal as _T_MaterializeLocal
from ..ir.ops import Null as _T_Null
from ..ir.ops import ObjectGetAttr as _T_ObjectGetAttr
from ..ir.ops import PopExcept as _T_PopExcept
from ..ir.ops import RangeIdx as _T_RangeIdx
from ..ir.ops import ReadGlobal as _T_ReadGlobal
from ..ir.ops import Release as _T_Release
from ..ir.ops import Resumed as _T_Resumed
from ..ir.ops import StoreLocal as _T_StoreLocal
from ..ir.ops import SwapLocal as _T_SwapLocal
from ..ir.ops import UnboxFloat as _T_UnboxFloat
from ..ir.ops import UnboxInt as _T_UnboxInt
from ..ir.ops import UnboxNumber as _T_UnboxNumber
from ..ir.ops import VirtualBoundMethod as _T_VirtualBoundMethod
from ..ir.ops import VirtualDict as _T_VirtualDict
from ..ir.ops import VirtualDictIter as _T_VirtualDictIter
from ..ir.ops import VirtualEmptyDict as _T_VirtualEmptyDict
from ..ir.ops import VirtualEnumIter as _T_VirtualEnumIter
from ..ir.ops import VirtualFunc as _T_VirtualFunc
from ..ir.ops import VirtualList as _T_VirtualList
from ..ir.ops import VirtualRangeIter as _T_VirtualRangeIter
from ..ir.ops import VirtualRecord as _T_VirtualRecord
from ..ir.ops import VirtualSeqIter as _T_VirtualSeqIter
from ..ir.ops import VirtualSetIter as _T_VirtualSetIter
from ..ir.ops import VirtualTuple as _T_VirtualTuple
from ..ir.ops import VirtualTupleIter as _T_VirtualTupleIter
from ..ir.ops import VirtualZipIter as _T_VirtualZipIter
from ..ir.ops import ZipVal as _T_ZipVal
from .corerules import _lower_bool_not as _h__lower_bool_not
from .corerules import _lower_bool_of as _h__lower_bool_of
from .corerules import _lower_box_bool as _h__lower_box_bool
from .corerules import _lower_box_float as _h__lower_box_float
from .corerules import _lower_box_int as _h__lower_box_int
from .corerules import _lower_close as _h__lower_close
from .corerules import _lower_const as _h__lower_const
from .corerules import _lower_const_bool as _h__lower_const_bool
from .corerules import _lower_const_float as _h__lower_const_float
from .corerules import _lower_const_int as _h__lower_const_int
from .corerules import _lower_dict_iter_val as _h__lower_dict_iter_val
from .corerules import _lower_dup as _h__lower_dup
from .corerules import _lower_enum_idx as _h__lower_enum_idx
from .corerules import _lower_extract_out as _h__lower_extract_out
from .corerules import _lower_float_binary as _h__lower_float_binary
from .corerules import _lower_float_compare as _h__lower_float_compare
from .corerules import _lower_float_iter_val as _h__lower_float_iter_val
from .corerules import _lower_float_sqrt as _h__lower_float_sqrt
from .corerules import _lower_float_to_int as _h__lower_float_to_int
from .corerules import _lower_float_trig as _h__lower_float_trig
from .corerules import _lower_generic as _h__lower_generic
from .corerules import _lower_get_iter as _h__lower_get_iter
from .corerules import _lower_getattr_default as _h__lower_getattr_default
from .corerules import _lower_guard_function as _h__lower_guard_function
from .corerules import _lower_guard_global as _h__lower_guard_global
from .corerules import _lower_guard_is as _h__lower_guard_is
from .corerules import _lower_guard_no_frame_object as _h__lower_guard_no_frame_object
from .corerules import _lower_guard_type as _h__lower_guard_type
from .corerules import _lower_guard_unshadowed as _h__lower_guard_unshadowed
from .corerules import _lower_int_binary as _h__lower_int_binary
from .corerules import _lower_int_compare as _h__lower_int_compare
from .corerules import _lower_int_to_float as _h__lower_int_to_float
from .corerules import _lower_int_wide_chain as _h__lower_int_wide_chain
from .corerules import _lower_is_none as _h__lower_is_none
from .corerules import _lower_is_same as _h__lower_is_same
from .corerules import _lower_is_true as _h__lower_is_true
from .corerules import _lower_iter_item as _h__lower_iter_item
from .corerules import _lower_load_field as _h__lower_load_field
from .corerules import _lower_load_local as _h__lower_load_local
from .corerules import _lower_load_stack as _h__lower_load_stack
from .corerules import _lower_materialize_local as _h__lower_materialize_local
from .corerules import _lower_null as _h__lower_null
from .corerules import _lower_object_getattribute as _h__lower_object_getattribute
from .corerules import _lower_pop_except as _h__lower_pop_except
from .corerules import _lower_range_idx as _h__lower_range_idx
from .corerules import _lower_read_global as _h__lower_read_global
from .corerules import _lower_release as _h__lower_release
from .corerules import _lower_resumed as _h__lower_resumed
from .corerules import _lower_store_local as _h__lower_store_local
from .corerules import _lower_swap_local as _h__lower_swap_local
from .corerules import _lower_unbox_float as _h__lower_unbox_float
from .corerules import _lower_unbox_int as _h__lower_unbox_int
from .corerules import _lower_unbox_number as _h__lower_unbox_number
from .corerules import _lower_virtual_dict_iter as _h__lower_virtual_dict_iter
from .corerules import _lower_virtual_enum_iter as _h__lower_virtual_enum_iter
from .corerules import _lower_virtual_noop as _h__lower_virtual_noop
from .corerules import _lower_virtual_range_iter as _h__lower_virtual_range_iter
from .corerules import _lower_virtual_seq_iter as _h__lower_virtual_seq_iter
from .corerules import _lower_virtual_set_iter as _h__lower_virtual_set_iter
from .corerules import _lower_virtual_tuple_iter as _h__lower_virtual_tuple_iter
from .corerules import _lower_virtual_zip_iter as _h__lower_virtual_zip_iter
from .corerules import _lower_zip_val as _h__lower_zip_val


##


MATCHER_NAME: str = 'lower_core'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '111abff473adbd877c796f2465c71fd58f84d3f3b3a23decd19a1c694208bc1f'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_lower_load_local',
    '_lower_extract_out',
    '_lower_load_stack',
    '_lower_store_local',
    '_lower_swap_local',
    '_lower_pop_except',
    '_lower_materialize_local',
    '_lower_const',
    '_lower_const_int',
    '_lower_const_bool',
    '_lower_const_float',
    '_lower_null',
    '_lower_dup',
    '_lower_close',
    '_lower_release',
    '_lower_unbox_int',
    '_lower_unbox_float',
    '_lower_unbox_number',
    '_lower_int_to_float',
    '_lower_float_to_int',
    '_lower_box_int',
    '_lower_box_float',
    '_lower_box_bool',
    '_lower_int_binary',
    '_lower_int_wide_chain',
    '_lower_float_binary',
    '_lower_float_sqrt',
    '_lower_float_trig',
    '_lower_int_compare',
    '_lower_float_compare',
    '_lower_is_true',
    '_lower_is_none',
    '_lower_is_same',
    '_lower_bool_of',
    '_lower_bool_not',
    '_lower_guard_type',
    '_lower_guard_unshadowed',
    '_lower_load_field',
    '_lower_object_getattribute',
    '_lower_getattr_default',
    '_lower_guard_is',
    '_lower_guard_global',
    '_lower_read_global',
    '_lower_guard_function',
    '_lower_guard_no_frame_object',
    '_lower_resumed',
    '_lower_get_iter',
    '_lower_iter_item',
    '_lower_enum_idx',
    '_lower_dict_iter_val',
    '_lower_zip_val',
    '_lower_range_idx',
    '_lower_float_iter_val',
    '_lower_virtual_noop',
    '_lower_virtual_seq_iter',
    '_lower_virtual_enum_iter',
    '_lower_virtual_tuple_iter',
    '_lower_virtual_zip_iter',
    '_lower_virtual_range_iter',
    '_lower_virtual_dict_iter',
    '_lower_virtual_set_iter',
    '_lower_generic',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_LoadLocal: _h__lower_load_local,
    _T_ExtractOut: _h__lower_extract_out,
    _T_LoadStack: _h__lower_load_stack,
    _T_StoreLocal: _h__lower_store_local,
    _T_SwapLocal: _h__lower_swap_local,
    _T_PopExcept: _h__lower_pop_except,
    _T_MaterializeLocal: _h__lower_materialize_local,
    _T_Const: _h__lower_const,
    _T_ConstInt: _h__lower_const_int,
    _T_ConstBool: _h__lower_const_bool,
    _T_ConstFloat: _h__lower_const_float,
    _T_Null: _h__lower_null,
    _T_Dup: _h__lower_dup,
    _T_Close: _h__lower_close,
    _T_Release: _h__lower_release,
    _T_UnboxInt: _h__lower_unbox_int,
    _T_UnboxFloat: _h__lower_unbox_float,
    _T_UnboxNumber: _h__lower_unbox_number,
    _T_IntToFloat: _h__lower_int_to_float,
    _T_FloatToInt: _h__lower_float_to_int,
    _T_BoxInt: _h__lower_box_int,
    _T_BoxFloat: _h__lower_box_float,
    _T_BoxBool: _h__lower_box_bool,
    _T_IntBinary: _h__lower_int_binary,
    _T_IntWideChain: _h__lower_int_wide_chain,
    _T_FloatBinary: _h__lower_float_binary,
    _T_FloatSqrt: _h__lower_float_sqrt,
    _T_FloatTrig: _h__lower_float_trig,
    _T_IntCompare: _h__lower_int_compare,
    _T_FloatCompare: _h__lower_float_compare,
    _T_IsTrue: _h__lower_is_true,
    _T_IsNone: _h__lower_is_none,
    _T_IsSame: _h__lower_is_same,
    _T_BoolOf: _h__lower_bool_of,
    _T_BoolNot: _h__lower_bool_not,
    _T_GuardType: _h__lower_guard_type,
    _T_GuardUnshadowed: _h__lower_guard_unshadowed,
    _T_LoadField: _h__lower_load_field,
    _T_ObjectGetAttr: _h__lower_object_getattribute,
    _T_GetAttrDefault: _h__lower_getattr_default,
    _T_GuardIs: _h__lower_guard_is,
    _T_GuardGlobal: _h__lower_guard_global,
    _T_ReadGlobal: _h__lower_read_global,
    _T_GuardFunction: _h__lower_guard_function,
    _T_GuardNoFrameObject: _h__lower_guard_no_frame_object,
    _T_Resumed: _h__lower_resumed,
    _T_GetIter: _h__lower_get_iter,
    _T_IterItem: _h__lower_iter_item,
    _T_EnumIdx: _h__lower_enum_idx,
    _T_DictIterVal: _h__lower_dict_iter_val,
    _T_ZipVal: _h__lower_zip_val,
    _T_RangeIdx: _h__lower_range_idx,
    _T_FloatIterVal: _h__lower_float_iter_val,
    _T_VirtualTuple: _h__lower_virtual_noop,
    _T_VirtualList: _h__lower_virtual_noop,
    _T_VirtualDict: _h__lower_virtual_noop,
    _T_VirtualEmptyDict: _h__lower_virtual_noop,
    _T_VirtualBoundMethod: _h__lower_virtual_noop,
    _T_VirtualFunc: _h__lower_virtual_noop,
    _T_VirtualRecord: _h__lower_virtual_noop,
    _T_VirtualSeqIter: _h__lower_virtual_seq_iter,
    _T_VirtualEnumIter: _h__lower_virtual_enum_iter,
    _T_VirtualTupleIter: _h__lower_virtual_tuple_iter,
    _T_VirtualZipIter: _h__lower_virtual_zip_iter,
    _T_VirtualRangeIter: _h__lower_virtual_range_iter,
    _T_VirtualDictIter: _h__lower_virtual_dict_iter,
    _T_VirtualSetIter: _h__lower_virtual_set_iter,
    _T_Generic: _h__lower_generic,
})
FALLBACK = None
