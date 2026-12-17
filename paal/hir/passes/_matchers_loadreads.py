# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'forward_loads_reads' (fingerprint=e01293f71d712d0f)."""
import typing as ta

from ..ir.ops import Contains as _T_Contains
from ..ir.ops import ContainsDictInt as _T_ContainsDictInt
from ..ir.ops import DictGet as _T_DictGet
from ..ir.ops import DictItem as _T_DictItem
from ..ir.ops import Length as _T_Length
from ..ir.ops import LoadField as _T_LoadField
from ..ir.ops import LoadMember as _T_LoadMember
from ..ir.ops import LoadTupleItem as _T_LoadTupleItem
from ..ir.ops import ReadGlobal as _T_ReadGlobal
from ..ir.ops import TupleItem as _T_TupleItem
from ..ir.ops import TypeOf as _T_TypeOf
from .loadrules import _rd_dict_contains as _h__rd_dict_contains
from .loadrules import _rd_dict_get as _h__rd_dict_get
from .loadrules import _rd_dict_item as _h__rd_dict_item
from .loadrules import _rd_length as _h__rd_length
from .loadrules import _rd_load_field as _h__rd_load_field
from .loadrules import _rd_load_member as _h__rd_load_member
from .loadrules import _rd_read_global as _h__rd_read_global
from .loadrules import _rd_tuple_item as _h__rd_tuple_item
from .loadrules import _rd_type_of as _h__rd_type_of


##


MATCHER_NAME: str = 'forward_loads_reads'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = 'e01293f71d712d0f1b16494cc1989010f28e7122869081bec44af357952d03b2'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_rd_load_field',
    '_rd_load_member',
    '_rd_read_global',
    '_rd_tuple_item',
    '_rd_type_of',
    '_rd_length',
    '_rd_dict_item',
    '_rd_dict_get',
    '_rd_dict_contains',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_LoadField: _h__rd_load_field,
    _T_LoadMember: _h__rd_load_member,
    _T_ReadGlobal: _h__rd_read_global,
    _T_LoadTupleItem: _h__rd_tuple_item,
    _T_TupleItem: _h__rd_tuple_item,
    _T_TypeOf: _h__rd_type_of,
    _T_Length: _h__rd_length,
    _T_DictItem: _h__rd_dict_item,
    _T_DictGet: _h__rd_dict_get,
    _T_Contains: _h__rd_dict_contains,
    _T_ContainsDictInt: _h__rd_dict_contains,
})
FALLBACK = None
