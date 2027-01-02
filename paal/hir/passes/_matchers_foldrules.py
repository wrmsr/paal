# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'fold_constants' (fingerprint=508307dc5500fd6f)."""
import typing as ta
from builtins import bool as _T_bool
from builtins import bytes as _T_bytes
from builtins import dict as _T_dict
from builtins import float as _T_float
from builtins import frozendict as _T_frozendict
from builtins import frozenset as _T_frozenset
from builtins import int as _T_int
from builtins import set as _T_set
from builtins import str as _T_str

from ..ir.ops import BoolNot as _T_BoolNot
from ..ir.ops import BoolOf as _T_BoolOf
from ..ir.ops import BoolToInt as _T_BoolToInt
from ..ir.ops import BoxBool as _T_BoxBool
from ..ir.ops import BoxFloat as _T_BoxFloat
from ..ir.ops import BoxInt as _T_BoxInt
from ..ir.ops import BuildTuple as _T_BuildTuple
from ..ir.ops import BytesConcat as _T_BytesConcat
from ..ir.ops import BytesItem as _T_BytesItem
from ..ir.ops import Close as _T_Close
from ..ir.ops import Const as _T_Const
from ..ir.ops import ConstBool as _T_ConstBool
from ..ir.ops import ConstFloat as _T_ConstFloat
from ..ir.ops import ConstInt as _T_ConstInt
from ..ir.ops import Contains as _T_Contains
from ..ir.ops import DictGet as _T_DictGet
from ..ir.ops import DictItem as _T_DictItem
from ..ir.ops import Dup as _T_Dup
from ..ir.ops import FloatAbs as _T_FloatAbs
from ..ir.ops import FloatCompare as _T_FloatCompare
from ..ir.ops import FloatToInt as _T_FloatToInt
from ..ir.ops import GuardIs as _T_GuardIs
from ..ir.ops import GuardListOrTuple as _T_GuardListOrTuple
from ..ir.ops import GuardType as _T_GuardType
from ..ir.ops import IntAbs as _T_IntAbs
from ..ir.ops import IntBinary as _T_IntBinary
from ..ir.ops import IntBitCount as _T_IntBitCount
from ..ir.ops import IntBitLength as _T_IntBitLength
from ..ir.ops import IntCompare as _T_IntCompare
from ..ir.ops import IntMask as _T_IntMask
from ..ir.ops import IntToFloat as _T_IntToFloat
from ..ir.ops import IntToStr as _T_IntToStr
from ..ir.ops import IsNone as _T_IsNone
from ..ir.ops import IsSame as _T_IsSame
from ..ir.ops import IsTrue as _T_IsTrue
from ..ir.ops import IsTypeVersion as _T_IsTypeVersion
from ..ir.ops import Length as _T_Length
from ..ir.ops import MaterializeLocal as _T_MaterializeLocal
from ..ir.ops import Null as _T_Null
from ..ir.ops import Ord as _T_Ord
from ..ir.ops import SetAdd as _T_SetAdd
from ..ir.ops import SetDiscard as _T_SetDiscard
from ..ir.ops import StoreDictItem as _T_StoreDictItem
from ..ir.ops import StrConcat as _T_StrConcat
from ..ir.ops import Truth as _T_Truth
from ..ir.ops import TupleFloatItem as _T_TupleFloatItem
from ..ir.ops import TupleIntItem as _T_TupleIntItem
from ..ir.ops import TypeOf as _T_TypeOf
from ..ir.ops import UnboxFloat as _T_UnboxFloat
from ..ir.ops import UnboxInt as _T_UnboxInt
from ..ir.ops import UnboxIntIndex as _T_UnboxIntIndex
from ..ir.ops import UnboxNumber as _T_UnboxNumber
from ..matching.patterns import _strip_dup_impl as _ext_strip_dup
from .foldrules import _fold_bool_not_const as _h__fold_bool_not_const
from .foldrules import _fold_bool_not_not as _h__fold_bool_not_not
from .foldrules import _fold_bool_of_box as _h__fold_bool_of_box
from .foldrules import _fold_bool_of_const as _h__fold_bool_of_const
from .foldrules import _fold_bool_to_int_const as _h__fold_bool_to_int_const
from .foldrules import _fold_box_float_unbox as _h__fold_box_float_unbox
from .foldrules import _fold_box_int_unbox as _h__fold_box_int_unbox
from .foldrules import _fold_bytes_concat as _h__fold_bytes_concat
from .foldrules import _fold_bytes_item_const as _h__fold_bytes_item_const
from .foldrules import _fold_close_immortal_const as _h__fold_close_immortal_const
from .foldrules import _fold_close_noop as _h__fold_close_noop
from .foldrules import _fold_container_box_int_key as _h__fold_container_box_int_key
from .foldrules import _fold_contains_dict_box_int as _h__fold_contains_dict_box_int
from .foldrules import _fold_contains_set_box_int as _h__fold_contains_set_box_int
from .foldrules import _fold_float_abs_const as _h__fold_float_abs_const
from .foldrules import _fold_float_compare_const as _h__fold_float_compare_const
from .foldrules import _fold_float_to_int_const as _h__fold_float_to_int_const
from .foldrules import _fold_guard_is_const as _h__fold_guard_is_const
from .foldrules import _fold_guard_list_or_tuple as _h__fold_guard_list_or_tuple
from .foldrules import _fold_guard_type_known as _h__fold_guard_type_known
from .foldrules import _fold_int_abs_const as _h__fold_int_abs_const
from .foldrules import _fold_int_add_zero as _h__fold_int_add_zero
from .foldrules import _fold_int_binary_const as _h__fold_int_binary_const
from .foldrules import _fold_int_bitop_box_int as _h__fold_int_bitop_box_int
from .foldrules import _fold_int_compare_const as _h__fold_int_compare_const
from .foldrules import _fold_int_compare_self as _h__fold_int_compare_self
from .foldrules import _fold_int_mask_box_int as _h__fold_int_mask_box_int
from .foldrules import _fold_int_mask_const as _h__fold_int_mask_const
from .foldrules import _fold_int_minmax_self as _h__fold_int_minmax_self
from .foldrules import _fold_int_mul_one as _h__fold_int_mul_one
from .foldrules import _fold_int_mul_zero as _h__fold_int_mul_zero
from .foldrules import _fold_int_sub_self as _h__fold_int_sub_self
from .foldrules import _fold_int_sub_zero as _h__fold_int_sub_zero
from .foldrules import _fold_int_to_float_const as _h__fold_int_to_float_const
from .foldrules import _fold_int_to_str_ci as _h__fold_int_to_str_ci
from .foldrules import _fold_int_to_str_const as _h__fold_int_to_str_const
from .foldrules import _fold_is_none_const as _h__fold_is_none_const
from .foldrules import _fold_is_none_typed as _h__fold_is_none_typed
from .foldrules import _fold_is_same_const as _h__fold_is_same_const
from .foldrules import _fold_is_same_disjoint_types as _h__fold_is_same_disjoint_types
from .foldrules import _fold_is_same_fresh_vs_const as _h__fold_is_same_fresh_vs_const
from .foldrules import _fold_is_same_self as _h__fold_is_same_self
from .foldrules import _fold_is_true_box_bool as _h__fold_is_true_box_bool
from .foldrules import _fold_is_true_const as _h__fold_is_true_const
from .foldrules import _fold_is_type_version_const as _h__fold_is_type_version_const
from .foldrules import _fold_is_type_version_typed as _h__fold_is_type_version_typed
from .foldrules import _fold_length_build_tuple as _h__fold_length_build_tuple
from .foldrules import _fold_length_const as _h__fold_length_const
from .foldrules import _fold_ord_const as _h__fold_ord_const
from .foldrules import _fold_str_concat as _h__fold_str_concat
from .foldrules import _fold_truth_box_float as _h__fold_truth_box_float
from .foldrules import _fold_truth_box_int as _h__fold_truth_box_int
from .foldrules import _fold_truth_build_tuple as _h__fold_truth_build_tuple
from .foldrules import _fold_truth_const as _h__fold_truth_const
from .foldrules import _fold_tuple_float_item_const as _h__fold_tuple_float_item_const
from .foldrules import _fold_tuple_int_item_const as _h__fold_tuple_int_item_const
from .foldrules import _fold_type_of as _h__fold_type_of
from .foldrules import _fold_unbox_float_box as _h__fold_unbox_float_box
from .foldrules import _fold_unbox_float_mat as _h__fold_unbox_float_mat
from .foldrules import _fold_unbox_int_box as _h__fold_unbox_int_box
from .foldrules import _fold_unbox_int_const as _h__fold_unbox_int_const
from .foldrules import _fold_unbox_int_index_box as _h__fold_unbox_int_index_box
from .foldrules import _fold_unbox_int_index_const as _h__fold_unbox_int_index_const
from .foldrules import _fold_unbox_int_index_mat as _h__fold_unbox_int_index_mat
from .foldrules import _fold_unbox_int_mat as _h__fold_unbox_int_mat
from .foldrules import _fold_unbox_number_box_float as _h__fold_unbox_number_box_float
from .foldrules import _fold_unbox_number_box_int as _h__fold_unbox_number_box_int
from .foldrules import _fold_unbox_number_const_float as _h__fold_unbox_number_const_float
from .foldrules import _fold_unbox_number_const_int as _h__fold_unbox_number_const_int
from .foldrules import _fold_unbox_number_mat as _h__fold_unbox_number_mat
from .foldrules import _track_unbox_float as _h__track_unbox_float
from .foldrules import _track_unbox_int as _h__track_unbox_int


##


MATCHER_NAME: str = 'fold_constants'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '508307dc5500fd6f8599d8e71cada812c87b12b0ee997d3bd99b435a3c482091'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_fold_is_same_self',
    '_fold_int_binary_const',
    '_fold_is_same_const',
    '_fold_is_same_fresh_vs_const',
    '_fold_is_none_const',
    '_fold_is_type_version_const',
    '_fold_int_add_zero',
    '_fold_int_sub_zero',
    '_fold_int_mul_one',
    '_fold_int_compare_const',
    '_fold_unbox_int_box',
    '_fold_unbox_int_mat',
    '_fold_unbox_int_const',
    '_fold_unbox_float_box',
    '_fold_unbox_float_mat',
    '_fold_int_sub_self',
    '_fold_int_mul_zero',
    '_fold_int_minmax_self',
    '_fold_is_same_disjoint_types',
    '_fold_is_none_typed',
    '_fold_is_true_box_bool',
    '_fold_is_true_const',
    '_fold_is_type_version_typed',
    '_fold_type_of',
    '_fold_bool_of_box',
    '_fold_bool_of_const',
    '_fold_bool_not_const',
    '_fold_bool_not_not',
    '_fold_bool_to_int_const',
    '_fold_truth_build_tuple',
    '_fold_truth_box_int',
    '_fold_truth_box_float',
    '_fold_truth_const',
    '_fold_int_abs_const',
    '_fold_float_abs_const',
    '_fold_int_compare_self',
    '_fold_float_compare_const',
    '_fold_int_to_float_const',
    '_fold_float_to_int_const',
    '_fold_ord_const',
    '_fold_int_to_str_ci',
    '_fold_int_to_str_const',
    '_fold_str_concat',
    '_fold_bytes_concat',
    '_fold_length_build_tuple',
    '_fold_length_const',
    '_fold_unbox_int_index_box',
    '_fold_unbox_int_index_mat',
    '_fold_unbox_int_index_const',
    '_fold_unbox_number_box_float',
    '_fold_unbox_number_box_int',
    '_fold_unbox_number_mat',
    '_fold_unbox_number_const_float',
    '_fold_unbox_number_const_int',
    '_fold_box_int_unbox',
    '_fold_box_float_unbox',
    '_fold_close_noop',
    '_fold_close_immortal_const',
    '_fold_guard_is_const',
    '_fold_guard_type_known',
    '_fold_guard_list_or_tuple',
    '_fold_contains_set_box_int',
    '_fold_contains_dict_box_int',
    '_fold_container_box_int_key',
    '_fold_int_bitop_box_int',
    '_fold_int_mask_const',
    '_fold_int_mask_box_int',
    '_fold_tuple_int_item_const',
    '_fold_tuple_float_item_const',
    '_fold_bytes_item_const',
    '_track_unbox_int',
    '_track_unbox_float',
)


def _match_IsSame(ctx, op):
    _args0 = op.args
    if len(_args0) == 2:
        _a1 = _args0[1]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        _a3 = _args0[0]
        _e4 = _ext_strip_dup(_a3) if type(_a3) is _T_Dup else _a3
        if _e2 is _e4:
            _r = _h__fold_is_same_self(ctx, _e4)
            if _r is not None:
                return _r
        if type(_e2) is _T_Const:
            if type(_e4) is _T_Const:
                _r = _h__fold_is_same_const(ctx, op, _e4, _e2)
                if _r is not None:
                    return _r
            _r = _h__fold_is_same_fresh_vs_const(ctx, op, _e4, _e2)
            if _r is not None:
                return _r
        if type(_e4) is _T_Const:
            _r = _h__fold_is_same_fresh_vs_const(ctx, op, _e2, _e4)
            if _r is not None:
                return _r
        _r = _h__fold_is_same_disjoint_types(ctx, op, _e4, _e2)
        if _r is not None:
            return _r
    return None


def _match_IntBinary(ctx, op):
    _args0 = op.args
    if len(_args0) == 2:
        _a1 = _args0[1]
        if type(_a1) is _T_ConstInt:
            _a2 = _args0[0]
            if type(_a2) is _T_ConstInt:
                _r = _h__fold_int_binary_const(ctx, op, _a2, _a1)
                if _r is not None:
                    return _r
            _f3 = op.op
            if _f3 == 'add':
                _f4 = _a1.value
                if _f4 == 0:
                    _r = _h__fold_int_add_zero(ctx, op, _a2, _a1)
                    if _r is not None:
                        return _r
        _f5 = op.op
        if _f5 == 'add':
            _a6 = _args0[0]
            if type(_a6) is _T_ConstInt:
                _f7 = _a6.value
                if _f7 == 0:
                    _r = _h__fold_int_add_zero(ctx, op, _a1, _a6)
                    if _r is not None:
                        return _r
        elif _f5 == 'sub':
            if type(_a1) is _T_ConstInt:
                _f8 = _a1.value
                if _f8 == 0:
                    _a9 = _args0[0]
                    _r = _h__fold_int_sub_zero(ctx, op, _a9, _a1)
                    if _r is not None:
                        return _r
            _a10 = _args0[0]
            if _a1 is _a10:
                _r = _h__fold_int_sub_self(ctx, _a10)
                if _r is not None:
                    return _r
        elif _f5 == 'mul':
            if type(_a1) is _T_ConstInt:
                _f11 = _a1.value
                if _f11 == 1:
                    _a12 = _args0[0]
                    _r = _h__fold_int_mul_one(ctx, op, _a12, _a1)
                    if _r is not None:
                        return _r
            _a13 = _args0[0]
            if type(_a13) is _T_ConstInt:
                _f14 = _a13.value
                if _f14 == 1:
                    _r = _h__fold_int_mul_one(ctx, op, _a1, _a13)
                    if _r is not None:
                        return _r
            if type(_a1) is _T_ConstInt:
                _f15 = _a1.value
                if _f15 == 0:
                    _r = _h__fold_int_mul_zero(ctx, op, _a13, _a1)
                    if _r is not None:
                        return _r
            if type(_a13) is _T_ConstInt:
                _f16 = _a13.value
                if _f16 == 0:
                    _r = _h__fold_int_mul_zero(ctx, op, _a1, _a13)
                    if _r is not None:
                        return _r
        _a17 = _args0[0]
        if _a1 is _a17:
            if _f5 in ('min', 'max'):
                _r = _h__fold_int_minmax_self(ctx, _a17)
                if _r is not None:
                    return _r
    return None


def _match_IsNone(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        if type(_e2) is _T_Const:
            _r = _h__fold_is_none_const(ctx, op, _e2)
            if _r is not None:
                return _r
        _r = _h__fold_is_none_typed(ctx, op, _e2)
        if _r is not None:
            return _r
    return None


def _match_IsTypeVersion(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_Const:
            _r = _h__fold_is_type_version_const(ctx, op, _a1)
            if _r is not None:
                return _r
        _r = _h__fold_is_type_version_typed(ctx, op, _a1)
        if _r is not None:
            return _r
    return None


def _match_IntCompare(ctx, op):
    _args0 = op.args
    if len(_args0) == 2:
        _a1 = _args0[0]
        if type(_a1) is _T_ConstInt:
            _a2 = _args0[1]
            if type(_a2) is _T_ConstInt:
                _r = _h__fold_int_compare_const(ctx, op, _a1, _a2)
                if _r is not None:
                    return _r
        _a3 = _args0[1]
        if _a3 is _a1:
            _r = _h__fold_int_compare_self(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_UnboxInt(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _f1 = op.maybe_null
        if _f1 is False:
            _a2 = _args0[0]
            _tp3 = type(_a2)
            if _tp3 is _T_BoxInt:
                _r = _h__fold_unbox_int_box(ctx, op, _a2)
                if _r is not None:
                    return _r
            elif _tp3 is _T_MaterializeLocal:
                _r = _h__fold_unbox_int_mat(ctx, op, _a2)
                if _r is not None:
                    return _r
            elif _tp3 is _T_Const:
                _f4 = _a2.obj
                if type(_f4) is _T_int:
                    _r = _h__fold_unbox_int_const(ctx, op, _a2)
                    if _r is not None:
                        return _r
            _r = _h__track_unbox_int(ctx, op, _a2)
            if _r is not None:
                return _r
    return None


def _match_UnboxFloat(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _f1 = op.maybe_null
        if _f1 is False:
            _a2 = _args0[0]
            _tp3 = type(_a2)
            if _tp3 is _T_BoxFloat:
                _r = _h__fold_unbox_float_box(ctx, op, _a2)
                if _r is not None:
                    return _r
            elif _tp3 is _T_MaterializeLocal:
                _r = _h__fold_unbox_float_mat(ctx, op, _a2)
                if _r is not None:
                    return _r
            _r = _h__track_unbox_float(ctx, op, _a2)
            if _r is not None:
                return _r
    return None


def _match_IsTrue(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _tp2 = type(_a1)
        if _tp2 is _T_BoxBool:
            _r = _h__fold_is_true_box_bool(ctx, op, _a1)
            if _r is not None:
                return _r
        elif _tp2 is _T_Const:
            _r = _h__fold_is_true_const(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_TypeOf(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        _r = _h__fold_type_of(ctx, op, _e2)
        if _r is not None:
            return _r
    return None


def _match_BoolOf(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _tp2 = type(_a1)
        if _tp2 is _T_BoxBool:
            _r = _h__fold_bool_of_box(ctx, op, _a1)
            if _r is not None:
                return _r
        elif _tp2 is _T_Const:
            _f3 = _a1.obj
            if type(_f3) is _T_bool:
                _r = _h__fold_bool_of_const(ctx, op, _a1)
                if _r is not None:
                    return _r
    return None


def _match_BoolNot(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _tp2 = type(_a1)
        if _tp2 is _T_ConstBool:
            _r = _h__fold_bool_not_const(ctx, op, _a1)
            if _r is not None:
                return _r
        elif _tp2 is _T_BoolNot:
            _r = _h__fold_bool_not_not(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_BoolToInt(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_ConstBool:
            _r = _h__fold_bool_to_int_const(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_Truth(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        _tp3 = type(_e2)
        if _tp3 is _T_BuildTuple:
            _r = _h__fold_truth_build_tuple(ctx, op, _e2)
            if _r is not None:
                return _r
        elif _tp3 is _T_BoxInt:
            _r = _h__fold_truth_box_int(ctx, op, _e2)
            if _r is not None:
                return _r
        elif _tp3 is _T_BoxFloat:
            _r = _h__fold_truth_box_float(ctx, op, _e2)
            if _r is not None:
                return _r
        elif _tp3 is _T_Const:
            _r = _h__fold_truth_const(ctx, op, _e2)
            if _r is not None:
                return _r
    return None


def _match_IntAbs(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_ConstInt:
            _r = _h__fold_int_abs_const(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_FloatAbs(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_ConstFloat:
            _r = _h__fold_float_abs_const(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_FloatCompare(ctx, op):
    _args0 = op.args
    if len(_args0) == 2:
        _a1 = _args0[0]
        if type(_a1) is _T_ConstFloat:
            _a2 = _args0[1]
            if type(_a2) is _T_ConstFloat:
                _r = _h__fold_float_compare_const(ctx, op, _a1, _a2)
                if _r is not None:
                    return _r
    return None


def _match_IntToFloat(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_ConstInt:
            _r = _h__fold_int_to_float_const(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_FloatToInt(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_ConstFloat:
            _r = _h__fold_float_to_int_const(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_Ord(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_Const:
            _f2 = _a1.obj
            if type(_f2) in (_T_str, _T_bytes):
                _r = _h__fold_ord_const(ctx, op, _a1)
                if _r is not None:
                    return _r
    return None


def _match_IntToStr(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        _tp3 = type(_e2)
        if _tp3 is _T_ConstInt:
            _r = _h__fold_int_to_str_ci(ctx, op, _e2)
            if _r is not None:
                return _r
        elif _tp3 is _T_Const:
            _f4 = _e2.obj
            if type(_f4) is _T_int:
                _r = _h__fold_int_to_str_const(ctx, op, _e2)
                if _r is not None:
                    return _r
    return None


def _match_Length(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _tp2 = type(_a1)
        if _tp2 is _T_BuildTuple:
            _r = _h__fold_length_build_tuple(ctx, op, _a1)
            if _r is not None:
                return _r
        elif _tp2 is _T_Const:
            _r = _h__fold_length_const(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_UnboxIntIndex(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _tp2 = type(_a1)
        if _tp2 is _T_BoxInt:
            _f3 = op.cls
            if _f3 in (None, _T_int):
                _r = _h__fold_unbox_int_index_box(ctx, op, _a1)
                if _r is not None:
                    return _r
        elif _tp2 is _T_MaterializeLocal:
            _f4 = op.cls
            if _f4 in (None, _T_int):
                _r = _h__fold_unbox_int_index_mat(ctx, op, _a1)
                if _r is not None:
                    return _r
        elif _tp2 is _T_Const:
            _f5 = _a1.obj
            if type(_f5) is _T_int:
                _f6 = op.cls
                if _f6 in (None, _T_int):
                    _r = _h__fold_unbox_int_index_const(ctx, op, _a1)
                    if _r is not None:
                        return _r
    return None


def _match_UnboxNumber(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _tp2 = type(_a1)
        if _tp2 is _T_BoxFloat:
            _r = _h__fold_unbox_number_box_float(ctx, op, _a1)
            if _r is not None:
                return _r
        elif _tp2 is _T_BoxInt:
            _r = _h__fold_unbox_number_box_int(ctx, op, _a1)
            if _r is not None:
                return _r
        elif _tp2 is _T_MaterializeLocal:
            _r = _h__fold_unbox_number_mat(ctx, op, _a1)
            if _r is not None:
                return _r
        elif _tp2 is _T_Const:
            _f3 = _a1.obj
            _tp4 = type(_f3)
            if _tp4 is _T_float:
                _r = _h__fold_unbox_number_const_float(ctx, op, _a1)
                if _r is not None:
                    return _r
            elif _tp4 is _T_int:
                _r = _h__fold_unbox_number_const_int(ctx, op, _a1)
                if _r is not None:
                    return _r
    return None


def _match_BoxInt(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_UnboxInt:
            _r = _h__fold_box_int_unbox(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_BoxFloat(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_UnboxFloat:
            _r = _h__fold_box_float_unbox(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_Close(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) in (_T_Null, _T_BoxBool):
            _r = _h__fold_close_noop(ctx, op, _a1)
            if _r is not None:
                return _r
        if type(_a1) is _T_Const:
            _r = _h__fold_close_immortal_const(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_GuardIs(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        if type(_a1) is _T_Const:
            _r = _h__fold_guard_is_const(ctx, op, _a1)
            if _r is not None:
                return _r
    return None


def _match_GuardType(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _r = _h__fold_guard_type_known(ctx, op, _a1)
        if _r is not None:
            return _r
    return None


def _match_GuardListOrTuple(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _r = _h__fold_guard_list_or_tuple(ctx, op, _a1)
        if _r is not None:
            return _r
    return None


def _match_Contains(ctx, op):
    _args0 = op.args
    if len(_args0) == 2:
        _a1 = _args0[0]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        if type(_e2) is _T_BoxInt:
            _f3 = op.kind
            if _f3 in (_T_set, _T_frozenset):
                _a4 = _args0[1]
                _r = _h__fold_contains_set_box_int(ctx, op, _e2, _a4)
                if _r is not None:
                    return _r
            if _f3 in (_T_dict, _T_frozendict):
                _a5 = _args0[1]
                _r = _h__fold_contains_dict_box_int(ctx, op, _e2, _a5)
                if _r is not None:
                    return _r
    return None


def _match_SetAdd(ctx, op):
    _args0 = op.args
    if len(_args0) >= 2:
        _a1 = _args0[1]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        if type(_e2) is _T_BoxInt:
            _a3 = _args0[0]
            _r = _h__fold_container_box_int_key(ctx, op, _a3, _e2)
            if _r is not None:
                return _r
    return None


def _match_SetDiscard(ctx, op):
    _args0 = op.args
    if len(_args0) >= 2:
        _a1 = _args0[1]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        if type(_e2) is _T_BoxInt:
            _a3 = _args0[0]
            _r = _h__fold_container_box_int_key(ctx, op, _a3, _e2)
            if _r is not None:
                return _r
    return None


def _match_DictItem(ctx, op):
    _args0 = op.args
    if len(_args0) >= 2:
        _a1 = _args0[1]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        if type(_e2) is _T_BoxInt:
            _a3 = _args0[0]
            _r = _h__fold_container_box_int_key(ctx, op, _a3, _e2)
            if _r is not None:
                return _r
    return None


def _match_DictGet(ctx, op):
    _args0 = op.args
    if len(_args0) >= 2:
        _a1 = _args0[1]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        if type(_e2) is _T_BoxInt:
            _a3 = _args0[0]
            _r = _h__fold_container_box_int_key(ctx, op, _a3, _e2)
            if _r is not None:
                return _r
    return None


def _match_StoreDictItem(ctx, op):
    _args0 = op.args
    if len(_args0) >= 2:
        _a1 = _args0[1]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        if type(_e2) is _T_BoxInt:
            _a3 = _args0[0]
            _r = _h__fold_container_box_int_key(ctx, op, _a3, _e2)
            if _r is not None:
                return _r
    return None


def _match_IntBitLength(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        if type(_e2) is _T_BoxInt:
            _r = _h__fold_int_bitop_box_int(ctx, op, _e2)
            if _r is not None:
                return _r
    return None


def _match_IntBitCount(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        if type(_e2) is _T_BoxInt:
            _r = _h__fold_int_bitop_box_int(ctx, op, _e2)
            if _r is not None:
                return _r
    return None


def _match_IntMask(ctx, op):
    _args0 = op.args
    if len(_args0) == 1:
        _a1 = _args0[0]
        _e2 = _ext_strip_dup(_a1) if type(_a1) is _T_Dup else _a1
        _tp3 = type(_e2)
        if _tp3 is _T_Const:
            _r = _h__fold_int_mask_const(ctx, op, _e2)
            if _r is not None:
                return _r
        elif _tp3 is _T_BoxInt:
            _r = _h__fold_int_mask_box_int(ctx, op, _e2)
            if _r is not None:
                return _r
    return None


def _match_TupleIntItem(ctx, op):
    _args0 = op.args
    if len(_args0) == 2:
        _a1 = _args0[0]
        if type(_a1) is _T_Const:
            _a2 = _args0[1]
            if type(_a2) is _T_ConstInt:
                _r = _h__fold_tuple_int_item_const(ctx, op, _a1, _a2)
                if _r is not None:
                    return _r
    return None


def _match_TupleFloatItem(ctx, op):
    _args0 = op.args
    if len(_args0) == 2:
        _a1 = _args0[0]
        if type(_a1) is _T_Const:
            _a2 = _args0[1]
            if type(_a2) is _T_ConstInt:
                _r = _h__fold_tuple_float_item_const(ctx, op, _a1, _a2)
                if _r is not None:
                    return _r
    return None


def _match_BytesItem(ctx, op):
    _args0 = op.args
    if len(_args0) == 2:
        _a1 = _args0[0]
        if type(_a1) is _T_Const:
            _a2 = _args0[1]
            if type(_a2) is _T_ConstInt:
                _r = _h__fold_bytes_item_const(ctx, op, _a1, _a2)
                if _r is not None:
                    return _r
    return None


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_IsSame: _match_IsSame,
    _T_IntBinary: _match_IntBinary,
    _T_IsNone: _match_IsNone,
    _T_IsTypeVersion: _match_IsTypeVersion,
    _T_IntCompare: _match_IntCompare,
    _T_UnboxInt: _match_UnboxInt,
    _T_UnboxFloat: _match_UnboxFloat,
    _T_IsTrue: _match_IsTrue,
    _T_TypeOf: _match_TypeOf,
    _T_BoolOf: _match_BoolOf,
    _T_BoolNot: _match_BoolNot,
    _T_BoolToInt: _match_BoolToInt,
    _T_Truth: _match_Truth,
    _T_IntAbs: _match_IntAbs,
    _T_FloatAbs: _match_FloatAbs,
    _T_FloatCompare: _match_FloatCompare,
    _T_IntToFloat: _match_IntToFloat,
    _T_FloatToInt: _match_FloatToInt,
    _T_Ord: _match_Ord,
    _T_IntToStr: _match_IntToStr,
    _T_StrConcat: _h__fold_str_concat,
    _T_BytesConcat: _h__fold_bytes_concat,
    _T_Length: _match_Length,
    _T_UnboxIntIndex: _match_UnboxIntIndex,
    _T_UnboxNumber: _match_UnboxNumber,
    _T_BoxInt: _match_BoxInt,
    _T_BoxFloat: _match_BoxFloat,
    _T_Close: _match_Close,
    _T_GuardIs: _match_GuardIs,
    _T_GuardType: _match_GuardType,
    _T_GuardListOrTuple: _match_GuardListOrTuple,
    _T_Contains: _match_Contains,
    _T_SetAdd: _match_SetAdd,
    _T_SetDiscard: _match_SetDiscard,
    _T_DictItem: _match_DictItem,
    _T_DictGet: _match_DictGet,
    _T_StoreDictItem: _match_StoreDictItem,
    _T_IntBitLength: _match_IntBitLength,
    _T_IntBitCount: _match_IntBitCount,
    _T_IntMask: _match_IntMask,
    _T_TupleIntItem: _match_TupleIntItem,
    _T_TupleFloatItem: _match_TupleFloatItem,
    _T_BytesItem: _match_BytesItem,
})
FALLBACK = None
