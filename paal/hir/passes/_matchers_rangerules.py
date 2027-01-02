# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'analyze_int_ranges' (fingerprint=14f1eeb85569e37a)."""
import typing as ta

from ..ir.ops import ArrayAppendInt as _T_ArrayAppendInt
from ..ir.ops import ArrayIntItem as _T_ArrayIntItem
from ..ir.ops import ArrayLen as _T_ArrayLen
from ..ir.ops import BisectInt as _T_BisectInt
from ..ir.ops import BoolToInt as _T_BoolToInt
from ..ir.ops import BoxInt as _T_BoxInt
from ..ir.ops import ByteArrayItem as _T_ByteArrayItem
from ..ir.ops import BytesItem as _T_BytesItem
from ..ir.ops import BytesSliceToInt as _T_BytesSliceToInt
from ..ir.ops import BytesToInt as _T_BytesToInt
from ..ir.ops import ConstInt as _T_ConstInt
from ..ir.ops import EnumIdx as _T_EnumIdx
from ..ir.ops import IntAbs as _T_IntAbs
from ..ir.ops import IntBinary as _T_IntBinary
from ..ir.ops import IntBitCount as _T_IntBitCount
from ..ir.ops import IntBitLength as _T_IntBitLength
from ..ir.ops import IntCompare as _T_IntCompare
from ..ir.ops import IntListItem as _T_IntListItem
from ..ir.ops import IntListLen as _T_IntListLen
from ..ir.ops import IntListPop as _T_IntListPop
from ..ir.ops import IntListReduce as _T_IntListReduce
from ..ir.ops import IntListStore as _T_IntListStore
from ..ir.ops import IntMask as _T_IntMask
from ..ir.ops import IntWideChain as _T_IntWideChain
from ..ir.ops import Item as _T_Item
from ..ir.ops import Length as _T_Length
from ..ir.ops import LoadMember as _T_LoadMember
from ..ir.ops import MaterializeLocal as _T_MaterializeLocal
from ..ir.ops import Ord as _T_Ord
from ..ir.ops import RangeIdx as _T_RangeIdx
from ..ir.ops import StoreArrayInt as _T_StoreArrayInt
from ..ir.ops import StoreByteArrayItem as _T_StoreByteArrayItem
from ..ir.ops import StoreMember as _T_StoreMember
from ..ir.ops import StrOrdItem as _T_StrOrdItem
from ..ir.ops import StructCheckOffset as _T_StructCheckOffset
from ..ir.ops import StructPack as _T_StructPack
from ..ir.ops import StructPackInto as _T_StructPackInto
from ..ir.ops import StructUnpackByteArray as _T_StructUnpackByteArray
from ..ir.ops import StructUnpackBytes as _T_StructUnpackBytes
from ..ir.ops import TupleFloatItem as _T_TupleFloatItem
from ..ir.ops import TupleIntItem as _T_TupleIntItem
from ..ir.ops import UnboxInt as _T_UnboxInt
from ..ir.ops import ZipVal as _T_ZipVal
from ..ir.reps import Rep as _Q_Rep
from .rangerules import _range_array_append_int as _h__range_array_append_int
from .rangerules import _range_array_int_item as _h__range_array_int_item
from .rangerules import _range_bit_count as _h__range_bit_count
from .rangerules import _range_bit_length as _h__range_bit_length
from .rangerules import _range_bool_to_int as _h__range_bool_to_int
from .rangerules import _range_byte_item as _h__range_byte_item
from .rangerules import _range_bytes_to_int as _h__range_bytes_to_int
from .rangerules import _range_const_int as _h__range_const_int
from .rangerules import _range_int_abs as _h__range_int_abs
from .rangerules import _range_int_binary as _h__range_int_binary
from .rangerules import _range_int_compare as _h__range_int_compare
from .rangerules import _range_int_list_item as _h__range_int_list_item
from .rangerules import _range_int_list_pop as _h__range_int_list_pop
from .rangerules import _range_int_list_reduce as _h__range_int_list_reduce
from .rangerules import _range_int_list_store as _h__range_int_list_store
from .rangerules import _range_int_mask as _h__range_int_mask
from .rangerules import _range_int_wide_chain as _h__range_int_wide_chain
from .rangerules import _range_item_nonneg as _h__range_item_nonneg
from .rangerules import _range_length as _h__range_length
from .rangerules import _range_load_member as _h__range_load_member
from .rangerules import _range_nonneg_s59 as _h__range_nonneg_s59
from .rangerules import _range_ord as _h__range_ord
from .rangerules import _range_range_idx as _h__range_range_idx
from .rangerules import _range_store_array_int as _h__range_store_array_int
from .rangerules import _range_store_bytearray_item as _h__range_store_bytearray_item
from .rangerules import _range_store_member as _h__range_store_member
from .rangerules import _range_str_ord_item as _h__range_str_ord_item
from .rangerules import _range_struct_check_offset as _h__range_struct_check_offset
from .rangerules import _range_struct_pack as _h__range_struct_pack
from .rangerules import _range_struct_pack_into as _h__range_struct_pack_into
from .rangerules import _range_struct_unpack_bytearray as _h__range_struct_unpack_bytearray
from .rangerules import _range_struct_unpack_bytes as _h__range_struct_unpack_bytes
from .rangerules import _range_tuple_float_item as _h__range_tuple_float_item
from .rangerules import _range_tuple_int_item as _h__range_tuple_int_item
from .rangerules import _range_unbox_int_box as _h__range_unbox_int_box
from .rangerules import _range_unbox_int_mat as _h__range_unbox_int_mat
from .rangerules import _range_zip_val as _h__range_zip_val

_E_Rep_INT = _Q_Rep.INT


##


MATCHER_NAME: str = 'analyze_int_ranges'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '14f1eeb85569e37ac38b79a1a455fefb24afa46d78a97808bec031d5a2d31f2c'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_range_const_int',
    '_range_bool_to_int',
    '_range_length',
    '_range_nonneg_s59',
    '_range_bit_count',
    '_range_bit_length',
    '_range_int_mask',
    '_range_int_wide_chain',
    '_range_ord',
    '_range_str_ord_item',
    '_range_tuple_int_item',
    '_range_tuple_float_item',
    '_range_item_nonneg',
    '_range_int_list_item',
    '_range_int_list_pop',
    '_range_int_list_reduce',
    '_range_int_list_store',
    '_range_byte_item',
    '_range_array_int_item',
    '_range_bytes_to_int',
    '_range_load_member',
    '_range_struct_check_offset',
    '_range_struct_unpack_bytes',
    '_range_struct_unpack_bytearray',
    '_range_struct_pack',
    '_range_struct_pack_into',
    '_range_unbox_int_box',
    '_range_unbox_int_mat',
    '_range_range_idx',
    '_range_zip_val',
    '_range_int_abs',
    '_range_int_binary',
    '_range_int_compare',
    '_range_store_member',
    '_range_store_array_int',
    '_range_store_bytearray_item',
    '_range_array_append_int',
)


def _match_LoadMember(ctx, op):
    _f0 = op.rep
    if _f0 is _E_Rep_INT:
        _r = _h__range_load_member(ctx, op)
        if _r is not None:
            return _r
    return None


def _match_StructUnpackBytes(ctx, op):
    _f0 = op.rep
    if _f0 is _E_Rep_INT:
        _r = _h__range_struct_unpack_bytes(ctx, op)
        if _r is not None:
            return _r
    return None


def _match_UnboxInt(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _f1 = op.maybe_null
        if _f1 == False:
            _a2 = _args0[0]
            _tp3 = type(_a2)
            if _tp3 is _T_BoxInt:
                _r = _h__range_unbox_int_box(ctx, op, _a2)
                if _r is not None:
                    return _r
            elif _tp3 is _T_MaterializeLocal:
                _r = _h__range_unbox_int_mat(ctx, op, _a2)
                if _r is not None:
                    return _r
    return None


def _match_ZipVal(ctx, op):
    _f0 = op.rep
    if _f0 is _E_Rep_INT:
        _r = _h__range_zip_val(ctx, op)
        if _r is not None:
            return _r
    return None


def _match_StoreMember(ctx, op):
    _f0 = op.checked
    if _f0 == True:
        _f1 = op.kind
        if _f1 in {'i16', 'i32', 'i8', 'u16', 'u32', 'u64', 'u8'}:
            _r = _h__range_store_member(ctx, op)
            if _r is not None:
                return _r
    return None


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_ConstInt: _h__range_const_int,
    _T_BoolToInt: _h__range_bool_to_int,
    _T_Length: _h__range_length,
    _T_ArrayLen: _h__range_nonneg_s59,
    _T_EnumIdx: _h__range_nonneg_s59,
    _T_BisectInt: _h__range_nonneg_s59,
    _T_IntListLen: _h__range_nonneg_s59,
    _T_IntBitCount: _h__range_bit_count,
    _T_IntBitLength: _h__range_bit_length,
    _T_IntMask: _h__range_int_mask,
    _T_IntWideChain: _h__range_int_wide_chain,
    _T_Ord: _h__range_ord,
    _T_StrOrdItem: _h__range_str_ord_item,
    _T_TupleIntItem: _h__range_tuple_int_item,
    _T_TupleFloatItem: _h__range_tuple_float_item,
    _T_Item: _h__range_item_nonneg,
    _T_IntListItem: _h__range_int_list_item,
    _T_IntListPop: _h__range_int_list_pop,
    _T_IntListReduce: _h__range_int_list_reduce,
    _T_IntListStore: _h__range_int_list_store,
    _T_BytesItem: _h__range_byte_item,
    _T_ByteArrayItem: _h__range_byte_item,
    _T_ArrayIntItem: _h__range_array_int_item,
    _T_BytesToInt: _h__range_bytes_to_int,
    _T_BytesSliceToInt: _h__range_bytes_to_int,
    _T_LoadMember: _match_LoadMember,
    _T_StructCheckOffset: _h__range_struct_check_offset,
    _T_StructUnpackBytes: _match_StructUnpackBytes,
    _T_StructUnpackByteArray: _h__range_struct_unpack_bytearray,
    _T_StructPack: _h__range_struct_pack,
    _T_StructPackInto: _h__range_struct_pack_into,
    _T_UnboxInt: _match_UnboxInt,
    _T_RangeIdx: _h__range_range_idx,
    _T_ZipVal: _match_ZipVal,
    _T_IntAbs: _h__range_int_abs,
    _T_IntBinary: _h__range_int_binary,
    _T_IntCompare: _h__range_int_compare,
    _T_StoreMember: _match_StoreMember,
    _T_StoreArrayInt: _h__range_store_array_int,
    _T_StoreByteArrayItem: _h__range_store_bytearray_item,
    _T_ArrayAppendInt: _h__range_array_append_int,
})
FALLBACK = None
