# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'analyze_int_ranges' (fingerprint=466d51c995de4db5)."""
import typing as ta

from paal.hir.ir.ops import ArrayAppendInt as _T_ArrayAppendInt
from paal.hir.ir.ops import ArrayLen as _T_ArrayLen
from paal.hir.ir.ops import BisectInt as _T_BisectInt
from paal.hir.ir.ops import BoolToInt as _T_BoolToInt
from paal.hir.ir.ops import BoxInt as _T_BoxInt
from paal.hir.ir.ops import ByteArrayItem as _T_ByteArrayItem
from paal.hir.ir.ops import BytesItem as _T_BytesItem
from paal.hir.ir.ops import BytesSliceToInt as _T_BytesSliceToInt
from paal.hir.ir.ops import BytesToInt as _T_BytesToInt
from paal.hir.ir.ops import ConstInt as _T_ConstInt
from paal.hir.ir.ops import EnumIdx as _T_EnumIdx
from paal.hir.ir.ops import IntAbs as _T_IntAbs
from paal.hir.ir.ops import IntBinary as _T_IntBinary
from paal.hir.ir.ops import IntBitCount as _T_IntBitCount
from paal.hir.ir.ops import IntBitLength as _T_IntBitLength
from paal.hir.ir.ops import IntCompare as _T_IntCompare
from paal.hir.ir.ops import Length as _T_Length
from paal.hir.ir.ops import LoadMember as _T_LoadMember
from paal.hir.ir.ops import MaterializeLocal as _T_MaterializeLocal
from paal.hir.ir.ops import Ord as _T_Ord
from paal.hir.ir.ops import RangeIdx as _T_RangeIdx
from paal.hir.ir.ops import StoreArrayInt as _T_StoreArrayInt
from paal.hir.ir.ops import StoreMember as _T_StoreMember
from paal.hir.ir.ops import StrOrdItem as _T_StrOrdItem
from paal.hir.ir.ops import StructCheckOffset as _T_StructCheckOffset
from paal.hir.ir.ops import StructPack as _T_StructPack
from paal.hir.ir.ops import StructPackInto as _T_StructPackInto
from paal.hir.ir.ops import StructUnpackByteArray as _T_StructUnpackByteArray
from paal.hir.ir.ops import StructUnpackBytes as _T_StructUnpackBytes
from paal.hir.ir.ops import UnboxInt as _T_UnboxInt
from paal.hir.passes.rangerules import _range_array_append_int as _h__range_array_append_int
from paal.hir.passes.rangerules import _range_bit_count as _h__range_bit_count
from paal.hir.passes.rangerules import _range_bit_length as _h__range_bit_length
from paal.hir.passes.rangerules import _range_bool_to_int as _h__range_bool_to_int
from paal.hir.passes.rangerules import _range_byte_item as _h__range_byte_item
from paal.hir.passes.rangerules import _range_bytes_to_int as _h__range_bytes_to_int
from paal.hir.passes.rangerules import _range_const_int as _h__range_const_int
from paal.hir.passes.rangerules import _range_int_abs as _h__range_int_abs
from paal.hir.passes.rangerules import _range_int_binary as _h__range_int_binary
from paal.hir.passes.rangerules import _range_int_compare as _h__range_int_compare
from paal.hir.passes.rangerules import _range_length as _h__range_length
from paal.hir.passes.rangerules import _range_load_member as _h__range_load_member
from paal.hir.passes.rangerules import _range_nonneg_s59 as _h__range_nonneg_s59
from paal.hir.passes.rangerules import _range_ord as _h__range_ord
from paal.hir.passes.rangerules import _range_range_idx as _h__range_range_idx
from paal.hir.passes.rangerules import _range_store_array_int as _h__range_store_array_int
from paal.hir.passes.rangerules import _range_store_member as _h__range_store_member
from paal.hir.passes.rangerules import _range_str_ord_item as _h__range_str_ord_item
from paal.hir.passes.rangerules import _range_struct_check_offset as _h__range_struct_check_offset
from paal.hir.passes.rangerules import _range_struct_pack as _h__range_struct_pack
from paal.hir.passes.rangerules import _range_struct_pack_into as _h__range_struct_pack_into
from paal.hir.passes.rangerules import _range_struct_unpack_bytearray as _h__range_struct_unpack_bytearray
from paal.hir.passes.rangerules import _range_struct_unpack_bytes as _h__range_struct_unpack_bytes
from paal.hir.passes.rangerules import _range_unbox_int_box as _h__range_unbox_int_box
from paal.hir.passes.rangerules import _range_unbox_int_mat as _h__range_unbox_int_mat
import paal.hir.ir.reps as _mod_paal_hir_ir_reps

_E_Rep_INT = _mod_paal_hir_ir_reps.Rep.INT


##


MATCHER_NAME: str = 'analyze_int_ranges'
IMPLEMENTATION_KEY: str = '255e1d6b09a55fa192e70bc26667d044e0edbe29263043e33962f52b10673d23'
FINGERPRINT: str = '466d51c995de4db5d2c3e4d0b09d2fc30d32cb647cd9ef30701aeeef61608847'
RULE_NAMES: tuple[str, ...] = (
    '_range_const_int',
    '_range_bool_to_int',
    '_range_length',
    '_range_nonneg_s59',
    '_range_bit_count',
    '_range_bit_length',
    '_range_ord',
    '_range_str_ord_item',
    '_range_byte_item',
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
    '_range_int_abs',
    '_range_int_binary',
    '_range_int_compare',
    '_range_store_member',
    '_range_store_array_int',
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
        _a1 = _args0[0]
        _tp2 = type(_a1)
        if _tp2 is _T_BoxInt:
            _f3 = op.maybe_null
            if _f3 == False:
                _r = _h__range_unbox_int_box(ctx, op, _a1)
                if _r is not None:
                    return _r
        elif _tp2 is _T_MaterializeLocal:
            _f4 = op.maybe_null
            if _f4 == False:
                _r = _h__range_unbox_int_mat(ctx, op, _a1)
                if _r is not None:
                    return _r
    return None


def _match_StoreMember(ctx, op):
    _f0 = op.checked
    if _f0 == True:
        _f1 = op.kind
        if _f1 in ('i16', 'i32', 'i8', 'u16', 'u32', 'u64', 'u8'):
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
    _T_IntBitCount: _h__range_bit_count,
    _T_IntBitLength: _h__range_bit_length,
    _T_Ord: _h__range_ord,
    _T_StrOrdItem: _h__range_str_ord_item,
    _T_BytesItem: _h__range_byte_item,
    _T_ByteArrayItem: _h__range_byte_item,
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
    _T_IntAbs: _h__range_int_abs,
    _T_IntBinary: _h__range_int_binary,
    _T_IntCompare: _h__range_int_compare,
    _T_StoreMember: _match_StoreMember,
    _T_StoreArrayInt: _h__range_store_array_int,
    _T_ArrayAppendInt: _h__range_array_append_int,
})
FALLBACK = None
