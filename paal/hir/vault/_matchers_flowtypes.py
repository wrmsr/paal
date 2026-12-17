# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'vault_flow_type' (fingerprint=8e96179b73576b1d)."""
import typing as ta

from ..ir.ops import AllocInstance as _T_AllocInstance
from ..ir.ops import CallRecord as _T_CallRecord
from ..ir.ops import Dup as _T_Dup
from ..ir.ops import GuardIs as _T_GuardIs
from ..ir.ops import GuardType as _T_GuardType
from ..ir.ops import GuardUnshadowed as _T_GuardUnshadowed
from ..ir.ops import GuardVersionSet as _T_GuardVersionSet
from ..ir.ops import LoadLocal as _T_LoadLocal
from ..ir.ops import StoreField as _T_StoreField
from ..ir.ops import StoreLocal as _T_StoreLocal
from ..ir.ops import SwapLocal as _T_SwapLocal
from ..ir.ops import VirtualRecord as _T_VirtualRecord
from .flowtypes import _ft_alloc_instance as _h__ft_alloc_instance
from .flowtypes import _ft_dup as _h__ft_dup
from .flowtypes import _ft_guard_is as _h__ft_guard_is
from .flowtypes import _ft_guard_type as _h__ft_guard_type
from .flowtypes import _ft_guard_unshadowed as _h__ft_guard_unshadowed
from .flowtypes import _ft_guard_version_set as _h__ft_guard_version_set
from .flowtypes import _ft_load_local as _h__ft_load_local
from .flowtypes import _ft_record as _h__ft_record
from .flowtypes import _ft_store_field as _h__ft_store_field
from .flowtypes import _ft_store_local as _h__ft_store_local


##


MATCHER_NAME: str = 'vault_flow_type'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = '8e96179b73576b1d5eae37b86a244c6a779091c7120c46edc76be62135b6c362'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_ft_guard_type',
    '_ft_guard_version_set',
    '_ft_guard_unshadowed',
    '_ft_guard_is',
    '_ft_store_field',
    '_ft_alloc_instance',
    '_ft_record',
    '_ft_load_local',
    '_ft_store_local',
    '_ft_dup',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_GuardType: _h__ft_guard_type,
    _T_GuardVersionSet: _h__ft_guard_version_set,
    _T_GuardUnshadowed: _h__ft_guard_unshadowed,
    _T_GuardIs: _h__ft_guard_is,
    _T_StoreField: _h__ft_store_field,
    _T_AllocInstance: _h__ft_alloc_instance,
    _T_CallRecord: _h__ft_record,
    _T_VirtualRecord: _h__ft_record,
    _T_LoadLocal: _h__ft_load_local,
    _T_StoreLocal: _h__ft_store_local,
    _T_SwapLocal: _h__ft_store_local,
    _T_Dup: _h__ft_dup,
})
FALLBACK = None
