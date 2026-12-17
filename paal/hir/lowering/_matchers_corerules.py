# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lower_core' (fingerprint=9693ac42110f85c1)."""
import typing as ta

from paal.hir.ir.ops import BoolNot as _T_BoolNot
from paal.hir.ir.ops import BoolOf as _T_BoolOf
from paal.hir.ir.ops import BoxBool as _T_BoxBool
from paal.hir.ir.ops import BoxFloat as _T_BoxFloat
from paal.hir.ir.ops import BoxInt as _T_BoxInt
from paal.hir.ir.ops import Close as _T_Close
from paal.hir.ir.ops import Const as _T_Const
from paal.hir.ir.ops import ConstBool as _T_ConstBool
from paal.hir.ir.ops import ConstFloat as _T_ConstFloat
from paal.hir.ir.ops import ConstInt as _T_ConstInt
from paal.hir.ir.ops import DictIterVal as _T_DictIterVal
from paal.hir.ir.ops import Dup as _T_Dup
from paal.hir.ir.ops import EnumIdx as _T_EnumIdx
from paal.hir.ir.ops import FloatBinary as _T_FloatBinary
from paal.hir.ir.ops import FloatCompare as _T_FloatCompare
from paal.hir.ir.ops import FloatSqrt as _T_FloatSqrt
from paal.hir.ir.ops import FloatToInt as _T_FloatToInt
from paal.hir.ir.ops import FloatTrig as _T_FloatTrig
from paal.hir.ir.ops import Generic as _T_Generic
from paal.hir.ir.ops import GetIter as _T_GetIter
from paal.hir.ir.ops import GuardFunction as _T_GuardFunction
from paal.hir.ir.ops import GuardGlobal as _T_GuardGlobal
from paal.hir.ir.ops import GuardIs as _T_GuardIs
from paal.hir.ir.ops import GuardNoFrameObject as _T_GuardNoFrameObject
from paal.hir.ir.ops import GuardType as _T_GuardType
from paal.hir.ir.ops import GuardUnshadowed as _T_GuardUnshadowed
from paal.hir.ir.ops import IntBinary as _T_IntBinary
from paal.hir.ir.ops import IntCompare as _T_IntCompare
from paal.hir.ir.ops import IntToFloat as _T_IntToFloat
from paal.hir.ir.ops import IsNone as _T_IsNone
from paal.hir.ir.ops import IsSame as _T_IsSame
from paal.hir.ir.ops import IsTrue as _T_IsTrue
from paal.hir.ir.ops import IterItem as _T_IterItem
from paal.hir.ir.ops import LoadField as _T_LoadField
from paal.hir.ir.ops import LoadLocal as _T_LoadLocal
from paal.hir.ir.ops import LoadStack as _T_LoadStack
from paal.hir.ir.ops import MaterializeLocal as _T_MaterializeLocal
from paal.hir.ir.ops import Null as _T_Null
from paal.hir.ir.ops import RangeIdx as _T_RangeIdx
from paal.hir.ir.ops import ReadGlobal as _T_ReadGlobal
from paal.hir.ir.ops import Release as _T_Release
from paal.hir.ir.ops import Resumed as _T_Resumed
from paal.hir.ir.ops import StoreLocal as _T_StoreLocal
from paal.hir.ir.ops import SwapLocal as _T_SwapLocal
from paal.hir.ir.ops import UnboxFloat as _T_UnboxFloat
from paal.hir.ir.ops import UnboxInt as _T_UnboxInt
from paal.hir.ir.ops import UnboxNumber as _T_UnboxNumber
from paal.hir.ir.ops import VirtualBoundMethod as _T_VirtualBoundMethod
from paal.hir.ir.ops import VirtualDict as _T_VirtualDict
from paal.hir.ir.ops import VirtualDictIter as _T_VirtualDictIter
from paal.hir.ir.ops import VirtualEmptyDict as _T_VirtualEmptyDict
from paal.hir.ir.ops import VirtualEnumIter as _T_VirtualEnumIter
from paal.hir.ir.ops import VirtualList as _T_VirtualList
from paal.hir.ir.ops import VirtualRangeIter as _T_VirtualRangeIter
from paal.hir.ir.ops import VirtualRecord as _T_VirtualRecord
from paal.hir.ir.ops import VirtualSeqIter as _T_VirtualSeqIter
from paal.hir.ir.ops import VirtualSetIter as _T_VirtualSetIter
from paal.hir.ir.ops import VirtualTuple as _T_VirtualTuple
from paal.hir.ir.ops import VirtualTupleIter as _T_VirtualTupleIter
from paal.hir.lowering.corerules import _lower_bool_not as _h__lower_bool_not
from paal.hir.lowering.corerules import _lower_bool_of as _h__lower_bool_of
from paal.hir.lowering.corerules import _lower_box_bool as _h__lower_box_bool
from paal.hir.lowering.corerules import _lower_box_float as _h__lower_box_float
from paal.hir.lowering.corerules import _lower_box_int as _h__lower_box_int
from paal.hir.lowering.corerules import _lower_close as _h__lower_close
from paal.hir.lowering.corerules import _lower_const as _h__lower_const
from paal.hir.lowering.corerules import _lower_const_bool as _h__lower_const_bool
from paal.hir.lowering.corerules import _lower_const_float as _h__lower_const_float
from paal.hir.lowering.corerules import _lower_const_int as _h__lower_const_int
from paal.hir.lowering.corerules import _lower_dict_iter_val as _h__lower_dict_iter_val
from paal.hir.lowering.corerules import _lower_dup as _h__lower_dup
from paal.hir.lowering.corerules import _lower_enum_idx as _h__lower_enum_idx
from paal.hir.lowering.corerules import _lower_float_binary as _h__lower_float_binary
from paal.hir.lowering.corerules import _lower_float_compare as _h__lower_float_compare
from paal.hir.lowering.corerules import _lower_float_sqrt as _h__lower_float_sqrt
from paal.hir.lowering.corerules import _lower_float_to_int as _h__lower_float_to_int
from paal.hir.lowering.corerules import _lower_float_trig as _h__lower_float_trig
from paal.hir.lowering.corerules import _lower_generic as _h__lower_generic
from paal.hir.lowering.corerules import _lower_get_iter as _h__lower_get_iter
from paal.hir.lowering.corerules import _lower_guard_function as _h__lower_guard_function
from paal.hir.lowering.corerules import _lower_guard_global as _h__lower_guard_global
from paal.hir.lowering.corerules import _lower_guard_is as _h__lower_guard_is
from paal.hir.lowering.corerules import _lower_guard_no_frame_object as _h__lower_guard_no_frame_object
from paal.hir.lowering.corerules import _lower_guard_type as _h__lower_guard_type
from paal.hir.lowering.corerules import _lower_guard_unshadowed as _h__lower_guard_unshadowed
from paal.hir.lowering.corerules import _lower_int_binary as _h__lower_int_binary
from paal.hir.lowering.corerules import _lower_int_compare as _h__lower_int_compare
from paal.hir.lowering.corerules import _lower_int_to_float as _h__lower_int_to_float
from paal.hir.lowering.corerules import _lower_is_none as _h__lower_is_none
from paal.hir.lowering.corerules import _lower_is_same as _h__lower_is_same
from paal.hir.lowering.corerules import _lower_is_true as _h__lower_is_true
from paal.hir.lowering.corerules import _lower_iter_item as _h__lower_iter_item
from paal.hir.lowering.corerules import _lower_load_field as _h__lower_load_field
from paal.hir.lowering.corerules import _lower_load_local as _h__lower_load_local
from paal.hir.lowering.corerules import _lower_load_stack as _h__lower_load_stack
from paal.hir.lowering.corerules import _lower_materialize_local as _h__lower_materialize_local
from paal.hir.lowering.corerules import _lower_null as _h__lower_null
from paal.hir.lowering.corerules import _lower_range_idx as _h__lower_range_idx
from paal.hir.lowering.corerules import _lower_read_global as _h__lower_read_global
from paal.hir.lowering.corerules import _lower_release as _h__lower_release
from paal.hir.lowering.corerules import _lower_resumed as _h__lower_resumed
from paal.hir.lowering.corerules import _lower_store_local as _h__lower_store_local
from paal.hir.lowering.corerules import _lower_swap_local as _h__lower_swap_local
from paal.hir.lowering.corerules import _lower_unbox_float as _h__lower_unbox_float
from paal.hir.lowering.corerules import _lower_unbox_int as _h__lower_unbox_int
from paal.hir.lowering.corerules import _lower_unbox_number as _h__lower_unbox_number
from paal.hir.lowering.corerules import _lower_virtual_dict_iter as _h__lower_virtual_dict_iter
from paal.hir.lowering.corerules import _lower_virtual_enum_iter as _h__lower_virtual_enum_iter
from paal.hir.lowering.corerules import _lower_virtual_noop as _h__lower_virtual_noop
from paal.hir.lowering.corerules import _lower_virtual_range_iter as _h__lower_virtual_range_iter
from paal.hir.lowering.corerules import _lower_virtual_seq_iter as _h__lower_virtual_seq_iter
from paal.hir.lowering.corerules import _lower_virtual_set_iter as _h__lower_virtual_set_iter
from paal.hir.lowering.corerules import _lower_virtual_tuple_iter as _h__lower_virtual_tuple_iter


##


MATCHER_NAME: str = 'lower_core'
IMPLEMENTATION_KEY: str = '255e1d6b09a55fa192e70bc26667d044e0edbe29263043e33962f52b10673d23'
FINGERPRINT: str = '9693ac42110f85c100cf3188b71ffa61aabbe7930768d4295f46b81017cb88fe'
RULE_NAMES: tuple[str, ...] = (
    '_lower_load_local',
    '_lower_load_stack',
    '_lower_store_local',
    '_lower_swap_local',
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
    '_lower_range_idx',
    '_lower_virtual_noop',
    '_lower_virtual_seq_iter',
    '_lower_virtual_enum_iter',
    '_lower_virtual_tuple_iter',
    '_lower_virtual_range_iter',
    '_lower_virtual_dict_iter',
    '_lower_virtual_set_iter',
    '_lower_generic',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_LoadLocal: _h__lower_load_local,
    _T_LoadStack: _h__lower_load_stack,
    _T_StoreLocal: _h__lower_store_local,
    _T_SwapLocal: _h__lower_swap_local,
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
    _T_RangeIdx: _h__lower_range_idx,
    _T_VirtualTuple: _h__lower_virtual_noop,
    _T_VirtualList: _h__lower_virtual_noop,
    _T_VirtualDict: _h__lower_virtual_noop,
    _T_VirtualEmptyDict: _h__lower_virtual_noop,
    _T_VirtualBoundMethod: _h__lower_virtual_noop,
    _T_VirtualRecord: _h__lower_virtual_noop,
    _T_VirtualSeqIter: _h__lower_virtual_seq_iter,
    _T_VirtualEnumIter: _h__lower_virtual_enum_iter,
    _T_VirtualTupleIter: _h__lower_virtual_tuple_iter,
    _T_VirtualRangeIter: _h__lower_virtual_range_iter,
    _T_VirtualDictIter: _h__lower_virtual_dict_iter,
    _T_VirtualSetIter: _h__lower_virtual_set_iter,
    _T_Generic: _h__lower_generic,
})
FALLBACK = None
