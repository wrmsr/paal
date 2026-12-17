# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'eliminate_immutable_guards' (fingerprint=baf25a1d3caf93c2)."""
import typing as ta

from ..ir.ops import CallLruCache as _T_CallLruCache
from ..ir.ops import Contains as _T_Contains
from ..ir.ops import DictGet as _T_DictGet
from ..ir.ops import DictItem as _T_DictItem
from ..ir.ops import DictLookupTuple2 as _T_DictLookupTuple2
from ..ir.ops import DictPop as _T_DictPop
from ..ir.ops import GuardIs as _T_GuardIs
from ..ir.ops import GuardNonNull as _T_GuardNonNull
from ..ir.ops import GuardType as _T_GuardType
from ..ir.ops import IsTypeVersion as _T_IsTypeVersion
from ..ir.ops import Ord as _T_Ord
from ..ir.ops import SetAdd as _T_SetAdd
from ..ir.ops import SetDiscard as _T_SetDiscard
from ..ir.ops import StoreDictItem as _T_StoreDictItem
from ..ir.ops import TypeOf as _T_TypeOf
from ..ir.ops import UnboxFloat as _T_UnboxFloat
from ..ir.ops import UnboxInt as _T_UnboxInt
from ..ir.ops import UnboxIntIndex as _T_UnboxIntIndex
from ..ir.ops import UnboxNumber as _T_UnboxNumber
from .guardrules import _g_call_lru_cache as _h__g_call_lru_cache
from .guardrules import _g_contains as _h__g_contains
from .guardrules import _g_dict_lookup_tuple2 as _h__g_dict_lookup_tuple2
from .guardrules import _g_guard_is as _h__g_guard_is
from .guardrules import _g_guard_non_null as _h__g_guard_non_null
from .guardrules import _g_guard_type as _h__g_guard_type
from .guardrules import _g_is_type_version as _h__g_is_type_version
from .guardrules import _g_keyed_container_op as _h__g_keyed_container_op
from .guardrules import _g_ord as _h__g_ord
from .guardrules import _g_type_of as _h__g_type_of
from .guardrules import _g_unbox_int_index as _h__g_unbox_int_index
from .guardrules import _g_unbox_scalar as _h__g_unbox_scalar


##


MATCHER_NAME: str = 'eliminate_immutable_guards'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = 'baf25a1d3caf93c265ce970bba6e27f8bad2fd6f8bdcd90a629d051af24b3a27'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_g_guard_non_null',
    '_g_guard_is',
    '_g_guard_type',
    '_g_is_type_version',
    '_g_type_of',
    '_g_unbox_int_index',
    '_g_unbox_scalar',
    '_g_keyed_container_op',
    '_g_contains',
    '_g_ord',
    '_g_dict_lookup_tuple2',
    '_g_call_lru_cache',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_GuardNonNull: _h__g_guard_non_null,
    _T_GuardIs: _h__g_guard_is,
    _T_GuardType: _h__g_guard_type,
    _T_IsTypeVersion: _h__g_is_type_version,
    _T_TypeOf: _h__g_type_of,
    _T_UnboxIntIndex: _h__g_unbox_int_index,
    _T_UnboxInt: _h__g_unbox_scalar,
    _T_UnboxFloat: _h__g_unbox_scalar,
    _T_UnboxNumber: _h__g_unbox_scalar,
    _T_DictItem: _h__g_keyed_container_op,
    _T_DictGet: _h__g_keyed_container_op,
    _T_DictPop: _h__g_keyed_container_op,
    _T_StoreDictItem: _h__g_keyed_container_op,
    _T_SetAdd: _h__g_keyed_container_op,
    _T_SetDiscard: _h__g_keyed_container_op,
    _T_Contains: _h__g_contains,
    _T_Ord: _h__g_ord,
    _T_DictLookupTuple2: _h__g_dict_lookup_tuple2,
    _T_CallLruCache: _h__g_call_lru_cache,
})
FALLBACK = None
