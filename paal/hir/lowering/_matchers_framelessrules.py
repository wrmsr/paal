# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'frameless_op_allowed' (fingerprint=73d78f7d13eedea6)."""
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
from ..ir.ops import IsInstance as _T_IsInstance
from ..ir.ops import IsInstanceKnown as _T_IsInstanceKnown
from ..ir.ops import IsSubclass as _T_IsSubclass
from ..ir.ops import Leaf as _T_Leaf
from ..ir.ops import LoadField as _T_LoadField
from ..ir.ops import LoadStack as _T_LoadStack
from ..ir.ops import MakeContainer as _T_MakeContainer
from ..ir.ops import MakeGen1 as _T_MakeGen1
from ..ir.ops import StoreField as _T_StoreField
from .framelessrules import _fa_call_bound as _h__fa_call_bound
from .framelessrules import _fa_call_builtin as _h__fa_call_builtin
from .framelessrules import _fa_call_c as _h__fa_call_c
from .framelessrules import _fa_call_known as _h__fa_call_known
from .framelessrules import _fa_call_record as _h__fa_call_record
from .framelessrules import _fa_compare as _h__fa_compare
from .framelessrules import _fa_disallow as _h__fa_disallow
from .framelessrules import _fa_isinstance as _h__fa_isinstance
from .framelessrules import _fa_load_field as _h__fa_load_field
from .framelessrules import _fa_load_stack as _h__fa_load_stack
from .framelessrules import _fa_store_field as _h__fa_store_field


##


MATCHER_NAME: str = 'frameless_op_allowed'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = '73d78f7d13eedea67c12f8f3b98c13f55288e6cc29a2074d1f23b8a421f0863e'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_fa_disallow',
    '_fa_load_stack',
    '_fa_compare',
    '_fa_call_builtin',
    '_fa_isinstance',
    '_fa_call_c',
    '_fa_call_record',
    '_fa_store_field',
    '_fa_load_field',
    '_fa_call_known',
    '_fa_call_bound',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_Call: _h__fa_disallow,
    _T_Generic: _h__fa_disallow,
    _T_CallEx: _h__fa_disallow,
    _T_CallGetter: _h__fa_disallow,
    _T_CallMapCtor: _h__fa_disallow,
    _T_DeleteField: _h__fa_disallow,
    _T_Leaf: _h__fa_disallow,
    _T_MakeContainer: _h__fa_disallow,
    _T_MakeGen1: _h__fa_disallow,
    _T_IsSubclass: _h__fa_disallow,
    _T_LoadStack: _h__fa_load_stack,
    _T_Compare: _h__fa_compare,
    _T_CallBuiltin: _h__fa_call_builtin,
    _T_IsInstance: _h__fa_isinstance,
    _T_IsInstanceKnown: _h__fa_isinstance,
    _T_CallC: _h__fa_call_c,
    _T_CallRecord: _h__fa_call_record,
    _T_StoreField: _h__fa_store_field,
    _T_LoadField: _h__fa_load_field,
    _T_CallKnown: _h__fa_call_known,
    _T_CallBound: _h__fa_call_bound,
})
FALLBACK = None
