# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'frameless_op_allowed' (fingerprint=16a3c0e30de31f8d)."""
import typing as ta

from ..ir.ops import Call as _T_Call
from ..ir.ops import CallBound as _T_CallBound
from ..ir.ops import CallBuiltin as _T_CallBuiltin
from ..ir.ops import CallC as _T_CallC
from ..ir.ops import CallEx as _T_CallEx
from ..ir.ops import CallGetter as _T_CallGetter
from ..ir.ops import CallKnown as _T_CallKnown
from ..ir.ops import CallMapCtor as _T_CallMapCtor
from ..ir.ops import CallRecord as _T_CallRecord
from ..ir.ops import Compare as _T_Compare
from ..ir.ops import DeleteField as _T_DeleteField
from ..ir.ops import Generic as _T_Generic
from ..ir.ops import GetAttrDefault as _T_GetAttrDefault
from ..ir.ops import IsInstance as _T_IsInstance
from ..ir.ops import IsInstanceKnown as _T_IsInstanceKnown
from ..ir.ops import IsSubclass as _T_IsSubclass
from ..ir.ops import Leaf as _T_Leaf
from ..ir.ops import LoadField as _T_LoadField
from ..ir.ops import LoadStack as _T_LoadStack
from ..ir.ops import MakeContainer as _T_MakeContainer
from ..ir.ops import MakeGen1 as _T_MakeGen1
from ..ir.ops import ObjectGetAttr as _T_ObjectGetAttr
from ..ir.ops import StoreField as _T_StoreField
from .framelessrules import _fa_call as _h__fa_call
from .framelessrules import _fa_call_bound as _h__fa_call_bound
from .framelessrules import _fa_call_builtin as _h__fa_call_builtin
from .framelessrules import _fa_call_c as _h__fa_call_c
from .framelessrules import _fa_call_getter as _h__fa_call_getter
from .framelessrules import _fa_call_known as _h__fa_call_known
from .framelessrules import _fa_call_record as _h__fa_call_record
from .framelessrules import _fa_compare as _h__fa_compare
from .framelessrules import _fa_disallow as _h__fa_disallow
from .framelessrules import _fa_generic as _h__fa_generic
from .framelessrules import _fa_isinstance as _h__fa_isinstance
from .framelessrules import _fa_issubclass as _h__fa_issubclass
from .framelessrules import _fa_leaf as _h__fa_leaf
from .framelessrules import _fa_load_field as _h__fa_load_field
from .framelessrules import _fa_load_stack as _h__fa_load_stack
from .framelessrules import _fa_site_getattr as _h__fa_site_getattr
from .framelessrules import _fa_store_field as _h__fa_store_field


##


MATCHER_NAME: str = 'frameless_op_allowed'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '16a3c0e30de31f8dd608f85586e61098160ec58f803e101a2e9e048664fc2b20'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_fa_disallow',
    '_fa_generic',
    '_fa_load_stack',
    '_fa_leaf',
    '_fa_call',
    '_fa_compare',
    '_fa_call_builtin',
    '_fa_isinstance',
    '_fa_issubclass',
    '_fa_call_c',
    '_fa_call_record',
    '_fa_store_field',
    '_fa_load_field',
    '_fa_site_getattr',
    '_fa_call_known',
    '_fa_call_bound',
    '_fa_call_getter',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_CallEx: _h__fa_disallow,
    _T_CallMapCtor: _h__fa_disallow,
    _T_DeleteField: _h__fa_disallow,
    _T_MakeContainer: _h__fa_disallow,
    _T_MakeGen1: _h__fa_disallow,
    _T_Generic: _h__fa_generic,
    _T_LoadStack: _h__fa_load_stack,
    _T_Leaf: _h__fa_leaf,
    _T_Call: _h__fa_call,
    _T_Compare: _h__fa_compare,
    _T_CallBuiltin: _h__fa_call_builtin,
    _T_IsInstance: _h__fa_isinstance,
    _T_IsInstanceKnown: _h__fa_isinstance,
    _T_IsSubclass: _h__fa_issubclass,
    _T_CallC: _h__fa_call_c,
    _T_CallRecord: _h__fa_call_record,
    _T_StoreField: _h__fa_store_field,
    _T_LoadField: _h__fa_load_field,
    _T_ObjectGetAttr: _h__fa_site_getattr,
    _T_GetAttrDefault: _h__fa_site_getattr,
    _T_CallKnown: _h__fa_call_known,
    _T_CallBound: _h__fa_call_bound,
    _T_CallGetter: _h__fa_call_getter,
})
FALLBACK = None
