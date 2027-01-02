# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'hoist_ops' (fingerprint=dc019b85ad2e707c)."""
import typing as ta

from ...ir.ops import ArrayBuf as _T_ArrayBuf
from ...ir.ops import ArrayLen as _T_ArrayLen
from ...ir.ops import Const as _T_Const
from ...ir.ops import ConstBool as _T_ConstBool
from ...ir.ops import ConstFloat as _T_ConstFloat
from ...ir.ops import ConstInt as _T_ConstInt
from ...ir.ops import Contains as _T_Contains
from ...ir.ops import DictGet as _T_DictGet
from ...ir.ops import DictItem as _T_DictItem
from ...ir.ops import FloatAbs as _T_FloatAbs
from ...ir.ops import FloatBinary as _T_FloatBinary
from ...ir.ops import FloatCompare as _T_FloatCompare
from ...ir.ops import FloatNeg as _T_FloatNeg
from ...ir.ops import FloatSqrt as _T_FloatSqrt
from ...ir.ops import FloatToInt as _T_FloatToInt
from ...ir.ops import FloatTrig as _T_FloatTrig
from ...ir.ops import GuardCFunction as _T_GuardCFunction
from ...ir.ops import GuardCell as _T_GuardCell
from ...ir.ops import GuardClassVersion as _T_GuardClassVersion
from ...ir.ops import GuardFunction as _T_GuardFunction
from ...ir.ops import GuardGlobal as _T_GuardGlobal
from ...ir.ops import GuardIs as _T_GuardIs
from ...ir.ops import GuardNoDict as _T_GuardNoDict
from ...ir.ops import GuardType as _T_GuardType
from ...ir.ops import GuardUnshadowed as _T_GuardUnshadowed
from ...ir.ops import GuardVersionSet as _T_GuardVersionSet
from ...ir.ops import IntBinary as _T_IntBinary
from ...ir.ops import IntCompare as _T_IntCompare
from ...ir.ops import IntToFloat as _T_IntToFloat
from ...ir.ops import IntWideChain as _T_IntWideChain
from ...ir.ops import Length as _T_Length
from ...ir.ops import LoadField as _T_LoadField
from ...ir.ops import LoadMember as _T_LoadMember
from ...ir.ops import LoadTupleItem as _T_LoadTupleItem
from ...ir.ops import ReadGlobal as _T_ReadGlobal
from ...ir.ops import TupleFloatItem as _T_TupleFloatItem
from ...ir.ops import TupleIntItem as _T_TupleIntItem
from ...ir.ops import TupleItem as _T_TupleItem
from ...ir.ops import UnboxFloat as _T_UnboxFloat
from ...ir.ops import UnboxInt as _T_UnboxInt
from ...ir.ops import UnboxNumber as _T_UnboxNumber
from .hoistrules import _h_array_buf as _h__h_array_buf
from .hoistrules import _h_array_len as _h__h_array_len
from .hoistrules import _h_compare as _h__h_compare
from .hoistrules import _h_const as _h__h_const
from .hoistrules import _h_const_bool as _h__h_const_bool
from .hoistrules import _h_const_float as _h__h_const_float
from .hoistrules import _h_const_int as _h__h_const_int
from .hoistrules import _h_contains as _h__h_contains
from .hoistrules import _h_dict_read as _h__h_dict_read
from .hoistrules import _h_float_binary as _h__h_float_binary
from .hoistrules import _h_float_trig as _h__h_float_trig
from .hoistrules import _h_float_unary_checked as _h__h_float_unary_checked
from .hoistrules import _h_float_unary_pure as _h__h_float_unary_pure
from .hoistrules import _h_guard_cell as _h__h_guard_cell
from .hoistrules import _h_guard_cfunction as _h__h_guard_cfunction
from .hoistrules import _h_guard_class_version as _h__h_guard_class_version
from .hoistrules import _h_guard_function as _h__h_guard_function
from .hoistrules import _h_guard_global as _h__h_guard_global
from .hoistrules import _h_guard_is as _h__h_guard_is
from .hoistrules import _h_guard_no_dict as _h__h_guard_no_dict
from .hoistrules import _h_guard_type as _h__h_guard_type
from .hoistrules import _h_guard_unshadowed as _h__h_guard_unshadowed
from .hoistrules import _h_guard_version_set as _h__h_guard_version_set
from .hoistrules import _h_int_binary as _h__h_int_binary
from .hoistrules import _h_int_to_float as _h__h_int_to_float
from .hoistrules import _h_int_wide_chain as _h__h_int_wide_chain
from .hoistrules import _h_length as _h__h_length
from .hoistrules import _h_load_field as _h__h_load_field
from .hoistrules import _h_load_member as _h__h_load_member
from .hoistrules import _h_read_global as _h__h_read_global
from .hoistrules import _h_tuple_int_item as _h__h_tuple_int_item
from .hoistrules import _h_tuple_item as _h__h_tuple_item
from .hoistrules import _h_unbox as _h__h_unbox


##


MATCHER_NAME: str = 'hoist_ops'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = 'dc019b85ad2e707c5492db92c6988517c551f217695635254e2ad7bb53bd9153'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_h_tuple_item',
    '_h_load_field',
    '_h_load_member',
    '_h_read_global',
    '_h_dict_read',
    '_h_const',
    '_h_const_int',
    '_h_const_float',
    '_h_const_bool',
    '_h_unbox',
    '_h_guard_is',
    '_h_guard_cfunction',
    '_h_guard_type',
    '_h_length',
    '_h_contains',
    '_h_int_to_float',
    '_h_float_unary_pure',
    '_h_float_unary_checked',
    '_h_float_trig',
    '_h_compare',
    '_h_float_binary',
    '_h_int_binary',
    '_h_int_wide_chain',
    '_h_tuple_int_item',
    '_h_array_buf',
    '_h_array_len',
    '_h_guard_function',
    '_h_guard_class_version',
    '_h_guard_global',
    '_h_guard_cell',
    '_h_guard_version_set',
    '_h_guard_unshadowed',
    '_h_guard_no_dict',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_LoadTupleItem: _h__h_tuple_item,
    _T_TupleItem: _h__h_tuple_item,
    _T_LoadField: _h__h_load_field,
    _T_LoadMember: _h__h_load_member,
    _T_ReadGlobal: _h__h_read_global,
    _T_DictItem: _h__h_dict_read,
    _T_DictGet: _h__h_dict_read,
    _T_Const: _h__h_const,
    _T_ConstInt: _h__h_const_int,
    _T_ConstFloat: _h__h_const_float,
    _T_ConstBool: _h__h_const_bool,
    _T_UnboxInt: _h__h_unbox,
    _T_UnboxFloat: _h__h_unbox,
    _T_UnboxNumber: _h__h_unbox,
    _T_GuardIs: _h__h_guard_is,
    _T_GuardCFunction: _h__h_guard_cfunction,
    _T_GuardType: _h__h_guard_type,
    _T_Length: _h__h_length,
    _T_Contains: _h__h_contains,
    _T_IntToFloat: _h__h_int_to_float,
    _T_FloatNeg: _h__h_float_unary_pure,
    _T_FloatAbs: _h__h_float_unary_pure,
    _T_FloatSqrt: _h__h_float_unary_checked,
    _T_FloatToInt: _h__h_float_unary_checked,
    _T_FloatTrig: _h__h_float_trig,
    _T_IntCompare: _h__h_compare,
    _T_FloatCompare: _h__h_compare,
    _T_FloatBinary: _h__h_float_binary,
    _T_IntBinary: _h__h_int_binary,
    _T_IntWideChain: _h__h_int_wide_chain,
    _T_TupleIntItem: _h__h_tuple_int_item,
    _T_TupleFloatItem: _h__h_tuple_int_item,
    _T_ArrayBuf: _h__h_array_buf,
    _T_ArrayLen: _h__h_array_len,
    _T_GuardFunction: _h__h_guard_function,
    _T_GuardClassVersion: _h__h_guard_class_version,
    _T_GuardGlobal: _h__h_guard_global,
    _T_GuardCell: _h__h_guard_cell,
    _T_GuardVersionSet: _h__h_guard_version_set,
    _T_GuardUnshadowed: _h__h_guard_unshadowed,
    _T_GuardNoDict: _h__h_guard_no_dict,
})
FALLBACK = None
