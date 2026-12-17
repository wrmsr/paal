# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'resolve_obj_ref' (fingerprint=6d4389a8c56d2905)."""
import typing as ta

from .refrules import _r_cell_contents as _h__r_cell_contents
from .refrules import _r_code_const as _h__r_code_const
from .refrules import _r_code_name as _h__r_code_name
from .refrules import _r_code_self as _h__r_code_self
from .refrules import _r_dict_item as _h__r_dict_item
from .refrules import _r_func_closure_cell as _h__r_func_closure_cell
from .refrules import _r_func_code as _h__r_func_code
from .refrules import _r_func_defaults as _h__r_func_defaults
from .refrules import _r_func_kwdefaults as _h__r_func_kwdefaults
from .refrules import _r_instance_slot_attr as _h__r_instance_slot_attr
from .refrules import _r_module as _h__r_module
from .refrules import _r_module_attr as _h__r_module_attr
from .refrules import _r_module_dict as _h__r_module_dict
from .refrules import _r_obj_type as _h__r_obj_type
from .refrules import _r_own_builtins as _h__r_own_builtins
from .refrules import _r_own_global_attr as _h__r_own_global_attr
from .refrules import _r_own_globals as _h__r_own_globals
from .refrules import _r_primitive as _h__r_primitive
from .refrules import _r_qualname as _h__r_qualname
from .refrules import _r_singleton as _h__r_singleton
from .refrules import _r_tuple_item as _h__r_tuple_item
from .refrules import _r_type_attr as _h__r_type_attr
from .refs import CellContentsRef as _T_CellContentsRef
from .refs import CodeConstRef as _T_CodeConstRef
from .refs import CodeNameRef as _T_CodeNameRef
from .refs import CodeSelfRef as _T_CodeSelfRef
from .refs import DictItemRef as _T_DictItemRef
from .refs import FuncClosureCellRef as _T_FuncClosureCellRef
from .refs import FuncCodeRef as _T_FuncCodeRef
from .refs import FuncDefaultsRef as _T_FuncDefaultsRef
from .refs import FuncKwDefaultsRef as _T_FuncKwDefaultsRef
from .refs import InstanceSlotAttrRef as _T_InstanceSlotAttrRef
from .refs import ModuleAttrRef as _T_ModuleAttrRef
from .refs import ModuleDictRef as _T_ModuleDictRef
from .refs import ModuleRef as _T_ModuleRef
from .refs import ObjTypeRef as _T_ObjTypeRef
from .refs import OwnBuiltinsDictRef as _T_OwnBuiltinsDictRef
from .refs import OwnGlobalAttrRef as _T_OwnGlobalAttrRef
from .refs import OwnGlobalsDictRef as _T_OwnGlobalsDictRef
from .refs import PrimitiveRef as _T_PrimitiveRef
from .refs import QualnameRef as _T_QualnameRef
from .refs import SingletonRef as _T_SingletonRef
from .refs import TupleItemRef as _T_TupleItemRef
from .refs import TypeAttrRef as _T_TypeAttrRef


##


MATCHER_NAME: str = 'resolve_obj_ref'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = '6d4389a8c56d29053fbd983534da9e700e52ba259c713fa14648bbbf8819b911'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_r_code_self',
    '_r_code_const',
    '_r_code_name',
    '_r_singleton',
    '_r_own_globals',
    '_r_own_builtins',
    '_r_own_global_attr',
    '_r_module',
    '_r_module_dict',
    '_r_module_attr',
    '_r_qualname',
    '_r_type_attr',
    '_r_obj_type',
    '_r_func_code',
    '_r_func_defaults',
    '_r_func_kwdefaults',
    '_r_func_closure_cell',
    '_r_cell_contents',
    '_r_tuple_item',
    '_r_dict_item',
    '_r_instance_slot_attr',
    '_r_primitive',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_CodeSelfRef: _h__r_code_self,
    _T_CodeConstRef: _h__r_code_const,
    _T_CodeNameRef: _h__r_code_name,
    _T_SingletonRef: _h__r_singleton,
    _T_OwnGlobalsDictRef: _h__r_own_globals,
    _T_OwnBuiltinsDictRef: _h__r_own_builtins,
    _T_OwnGlobalAttrRef: _h__r_own_global_attr,
    _T_ModuleRef: _h__r_module,
    _T_ModuleDictRef: _h__r_module_dict,
    _T_ModuleAttrRef: _h__r_module_attr,
    _T_QualnameRef: _h__r_qualname,
    _T_TypeAttrRef: _h__r_type_attr,
    _T_ObjTypeRef: _h__r_obj_type,
    _T_FuncCodeRef: _h__r_func_code,
    _T_FuncDefaultsRef: _h__r_func_defaults,
    _T_FuncKwDefaultsRef: _h__r_func_kwdefaults,
    _T_FuncClosureCellRef: _h__r_func_closure_cell,
    _T_CellContentsRef: _h__r_cell_contents,
    _T_TupleItemRef: _h__r_tuple_item,
    _T_DictItemRef: _h__r_dict_item,
    _T_InstanceSlotAttrRef: _h__r_instance_slot_attr,
    _T_PrimitiveRef: _h__r_primitive,
})
FALLBACK = None
