# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lifter_instr' (fingerprint=22d663dc6c0615f8)."""
import typing as ta

from .instrrules import _r_binary_op as _h__r_binary_op
from .instrrules import _r_binary_slice as _h__r_binary_slice
from .instrrules import _r_build_list as _h__r_build_list
from .instrrules import _r_build_map as _h__r_build_map
from .instrrules import _r_build_set as _h__r_build_set
from .instrrules import _r_build_slice as _h__r_build_slice
from .instrrules import _r_build_string as _h__r_build_string
from .instrrules import _r_build_tuple as _h__r_build_tuple
from .instrrules import _r_call as _h__r_call
from .instrrules import _r_call_function_ex as _h__r_call_function_ex
from .instrrules import _r_call_intrinsic_list_to_tuple as _h__r_call_intrinsic_list_to_tuple
from .instrrules import _r_call_kw as _h__r_call_kw
from .instrrules import _r_compare_op as _h__r_compare_op
from .instrrules import _r_contains_op as _h__r_contains_op
from .instrrules import _r_convert_value_str as _h__r_convert_value_str
from .instrrules import _r_copy as _h__r_copy
from .instrrules import _r_copy_free_vars as _h__r_copy_free_vars
from .instrrules import _r_default_instr as _h__r_default_instr
from .instrrules import _r_delete_attr as _h__r_delete_attr
from .instrrules import _r_delete_fast as _h__r_delete_fast
from .instrrules import _r_dict_merge as _h__r_dict_merge
from .instrrules import _r_end_send as _h__r_end_send
from .instrrules import _r_format_simple as _h__r_format_simple
from .instrrules import _r_get_iter as _h__r_get_iter
from .instrrules import _r_is_op as _h__r_is_op
from .instrrules import _r_list_append as _h__r_list_append
from .instrrules import _r_list_extend as _h__r_list_extend
from .instrrules import _r_load_attr as _h__r_load_attr
from .instrrules import _r_load_common_constant as _h__r_load_common_constant
from .instrrules import _r_load_const as _h__r_load_const
from .instrrules import _r_load_deref as _h__r_load_deref
from .instrrules import _r_load_fast as _h__r_load_fast
from .instrrules import _r_load_fast_and_clear as _h__r_load_fast_and_clear
from .instrrules import _r_load_fast_borrow as _h__r_load_fast_borrow
from .instrrules import _r_load_fast_borrow_pair as _h__r_load_fast_borrow_pair
from .instrrules import _r_load_fast_check as _h__r_load_fast_check
from .instrrules import _r_load_fast_pair as _h__r_load_fast_pair
from .instrrules import _r_load_global as _h__r_load_global
from .instrrules import _r_load_small_int as _h__r_load_small_int
from .instrrules import _r_load_special as _h__r_load_special
from .instrrules import _r_load_super_attr as _h__r_load_super_attr
from .instrrules import _r_make_function as _h__r_make_function
from .instrrules import _r_pop_except as _h__r_pop_except
from .instrrules import _r_pop_iter as _h__r_pop_iter
from .instrrules import _r_pop_top as _h__r_pop_top
from .instrrules import _r_push_null as _h__r_push_null
from .instrrules import _r_set_func_attr as _h__r_set_func_attr
from .instrrules import _r_store_attr as _h__r_store_attr
from .instrrules import _r_store_deref as _h__r_store_deref
from .instrrules import _r_store_fast as _h__r_store_fast
from .instrrules import _r_store_fast_load_fast as _h__r_store_fast_load_fast
from .instrrules import _r_store_fast_store_fast as _h__r_store_fast_store_fast
from .instrrules import _r_store_slice as _h__r_store_slice
from .instrrules import _r_store_subscr as _h__r_store_subscr
from .instrrules import _r_swap as _h__r_swap
from .instrrules import _r_to_bool as _h__r_to_bool
from .instrrules import _r_unary_invert as _h__r_unary_invert
from .instrrules import _r_unary_negative as _h__r_unary_negative
from .instrrules import _r_unary_not as _h__r_unary_not
from .instrrules import _r_unpack_sequence as _h__r_unpack_sequence


##


MATCHER_NAME: str = 'lifter_instr'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = '22d663dc6c0615f8457439db37c57031e52316a0a973a1aac77f273118fb82e7'
DISPATCH_BY: ta.Any = ('opinfo', 'name')
RULE_NAMES: tuple[str, ...] = (
    '_r_load_fast_borrow',
    '_r_load_fast',
    '_r_load_fast_check',
    '_r_load_fast_borrow_pair',
    '_r_load_fast_pair',
    '_r_load_fast_and_clear',
    '_r_delete_fast',
    '_r_pop_except',
    '_r_dict_merge',
    '_r_store_fast',
    '_r_store_fast_store_fast',
    '_r_store_fast_load_fast',
    '_r_load_const',
    '_r_load_small_int',
    '_r_load_common_constant',
    '_r_push_null',
    '_r_copy_free_vars',
    '_r_build_tuple',
    '_r_build_list',
    '_r_build_map',
    '_r_build_set',
    '_r_build_string',
    '_r_build_slice',
    '_r_unpack_sequence',
    '_r_list_append',
    '_r_list_extend',
    '_r_pop_top',
    '_r_pop_iter',
    '_r_copy',
    '_r_swap',
    '_r_load_super_attr',
    '_r_load_special',
    '_r_load_attr',
    '_r_store_attr',
    '_r_delete_attr',
    '_r_store_subscr',
    '_r_load_deref',
    '_r_store_deref',
    '_r_load_global',
    '_r_call',
    '_r_call_kw',
    '_r_call_function_ex',
    '_r_binary_op',
    '_r_binary_slice',
    '_r_store_slice',
    '_r_compare_op',
    '_r_contains_op',
    '_r_get_iter',
    '_r_end_send',
    '_r_set_func_attr',
    '_r_make_function',
    '_r_to_bool',
    '_r_is_op',
    '_r_unary_not',
    '_r_unary_negative',
    '_r_unary_invert',
    '_r_format_simple',
    '_r_convert_value_str',
    '_r_call_intrinsic_list_to_tuple',
    '_r_default_instr',
)


def _match_DICT_MERGE(ctx, op):
    _f0 = op.oparg
    if _f0 == 1:
        return _h__r_dict_merge(ctx, op)
    return _h__r_default_instr(ctx, op)


def _match_CONVERT_VALUE(ctx, op):
    _f0 = op.oparg
    if _f0 == 1:
        return _h__r_convert_value_str(ctx, op)
    return _h__r_default_instr(ctx, op)


def _match_CALL_INTRINSIC_1(ctx, op):
    _f0 = op.oparg
    if _f0 == 6:
        return _h__r_call_intrinsic_list_to_tuple(ctx, op)
    return _h__r_default_instr(ctx, op)


def _match_fallback(ctx, op):
    return _h__r_default_instr(ctx, op)


DISPATCH: ta.Mapping[ta.Any, ta.Callable[..., ta.Any]] = frozendict({
    'LOAD_FAST_BORROW': _h__r_load_fast_borrow,
    'LOAD_FAST': _h__r_load_fast,
    'LOAD_FAST_CHECK': _h__r_load_fast_check,
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW': _h__r_load_fast_borrow_pair,
    'LOAD_FAST_LOAD_FAST': _h__r_load_fast_pair,
    'LOAD_FAST_AND_CLEAR': _h__r_load_fast_and_clear,
    'DELETE_FAST': _h__r_delete_fast,
    'POP_EXCEPT': _h__r_pop_except,
    'DICT_MERGE': _match_DICT_MERGE,
    'STORE_FAST': _h__r_store_fast,
    'STORE_FAST_STORE_FAST': _h__r_store_fast_store_fast,
    'STORE_FAST_LOAD_FAST': _h__r_store_fast_load_fast,
    'LOAD_CONST': _h__r_load_const,
    'LOAD_SMALL_INT': _h__r_load_small_int,
    'LOAD_COMMON_CONSTANT': _h__r_load_common_constant,
    'PUSH_NULL': _h__r_push_null,
    'COPY_FREE_VARS': _h__r_copy_free_vars,
    'BUILD_TUPLE': _h__r_build_tuple,
    'BUILD_LIST': _h__r_build_list,
    'BUILD_MAP': _h__r_build_map,
    'BUILD_SET': _h__r_build_set,
    'BUILD_STRING': _h__r_build_string,
    'BUILD_SLICE': _h__r_build_slice,
    'UNPACK_SEQUENCE': _h__r_unpack_sequence,
    'LIST_APPEND': _h__r_list_append,
    'LIST_EXTEND': _h__r_list_extend,
    'POP_TOP': _h__r_pop_top,
    'END_FOR': _h__r_pop_top,
    'POP_ITER': _h__r_pop_iter,
    'COPY': _h__r_copy,
    'SWAP': _h__r_swap,
    'LOAD_SUPER_ATTR': _h__r_load_super_attr,
    'LOAD_SPECIAL': _h__r_load_special,
    'LOAD_ATTR': _h__r_load_attr,
    'STORE_ATTR': _h__r_store_attr,
    'DELETE_ATTR': _h__r_delete_attr,
    'STORE_SUBSCR': _h__r_store_subscr,
    'LOAD_DEREF': _h__r_load_deref,
    'STORE_DEREF': _h__r_store_deref,
    'LOAD_GLOBAL': _h__r_load_global,
    'CALL': _h__r_call,
    'CALL_KW': _h__r_call_kw,
    'CALL_FUNCTION_EX': _h__r_call_function_ex,
    'BINARY_OP': _h__r_binary_op,
    'BINARY_SLICE': _h__r_binary_slice,
    'STORE_SLICE': _h__r_store_slice,
    'COMPARE_OP': _h__r_compare_op,
    'CONTAINS_OP': _h__r_contains_op,
    'GET_ITER': _h__r_get_iter,
    'END_SEND': _h__r_end_send,
    'SET_FUNCTION_ATTRIBUTE': _h__r_set_func_attr,
    'MAKE_FUNCTION': _h__r_make_function,
    'TO_BOOL': _h__r_to_bool,
    'IS_OP': _h__r_is_op,
    'UNARY_NOT': _h__r_unary_not,
    'UNARY_NEGATIVE': _h__r_unary_negative,
    'UNARY_INVERT': _h__r_unary_invert,
    'FORMAT_SIMPLE': _h__r_format_simple,
    'CONVERT_VALUE': _match_CONVERT_VALUE,
    'CALL_INTRINSIC_1': _match_CALL_INTRINSIC_1,
})
FALLBACK = _match_fallback
