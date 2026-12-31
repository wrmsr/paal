# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'hoist_entry_facts' (fingerprint=f8fc453207c85e47)."""
import typing as ta

from ...ir.ops import AllocInstance as _T_AllocInstance
from ...ir.ops import BoxBool as _T_BoxBool
from ...ir.ops import BoxFloat as _T_BoxFloat
from ...ir.ops import BoxInt as _T_BoxInt
from ...ir.ops import BuildDict as _T_BuildDict
from ...ir.ops import BuildEmptyDict as _T_BuildEmptyDict
from ...ir.ops import BuildEmptySet as _T_BuildEmptySet
from ...ir.ops import BuildList as _T_BuildList
from ...ir.ops import BuildTuple as _T_BuildTuple
from ...ir.ops import ByteArrayItem as _T_ByteArrayItem
from ...ir.ops import ByteArrayNew as _T_ByteArrayNew
from ...ir.ops import ByteArraySlice as _T_ByteArraySlice
from ...ir.ops import BytesNew as _T_BytesNew
from ...ir.ops import Call as _T_Call
from ...ir.ops import CallBound as _T_CallBound
from ...ir.ops import CallBuiltin as _T_CallBuiltin
from ...ir.ops import CallC as _T_CallC
from ...ir.ops import CallEx as _T_CallEx
from ...ir.ops import CallKnown as _T_CallKnown
from ...ir.ops import CallLruCache as _T_CallLruCache
from ...ir.ops import CallMapCtor as _T_CallMapCtor
from ...ir.ops import CallRecord as _T_CallRecord
from ...ir.ops import Chr as _T_Chr
from ...ir.ops import Const as _T_Const
from ...ir.ops import DictGet as _T_DictGet
from ...ir.ops import DictItem as _T_DictItem
from ...ir.ops import DictIterVal as _T_DictIterVal
from ...ir.ops import DictPop as _T_DictPop
from ...ir.ops import Dup as _T_Dup
from ...ir.ops import Generic as _T_Generic
from ...ir.ops import GetAttrDefault as _T_GetAttrDefault
from ...ir.ops import GetIter as _T_GetIter
from ...ir.ops import GuardCFunction as _T_GuardCFunction
from ...ir.ops import GuardFieldIs as _T_GuardFieldIs
from ...ir.ops import GuardListOrTuple as _T_GuardListOrTuple
from ...ir.ops import GuardNonNull as _T_GuardNonNull
from ...ir.ops import GuardTupleLen as _T_GuardTupleLen
from ...ir.ops import GuardType as _T_GuardType
from ...ir.ops import GuardVersionSet as _T_GuardVersionSet
from ...ir.ops import IntArithObj as _T_IntArithObj
from ...ir.ops import IntToStr as _T_IntToStr
from ...ir.ops import Item as _T_Item
from ...ir.ops import IterItem as _T_IterItem
from ...ir.ops import ListRepeat as _T_ListRepeat
from ...ir.ops import ListToTuple as _T_ListToTuple
from ...ir.ops import LoadField as _T_LoadField
from ...ir.ops import LoadGetSet as _T_LoadGetSet
from ...ir.ops import LoadLocal as _T_LoadLocal
from ...ir.ops import LoadMember as _T_LoadMember
from ...ir.ops import LoadStack as _T_LoadStack
from ...ir.ops import LoadTupleItem as _T_LoadTupleItem
from ...ir.ops import MakeBoundMethod as _T_MakeBoundMethod
from ...ir.ops import MakeFunction as _T_MakeFunction
from ...ir.ops import MaterializeLocal as _T_MaterializeLocal
from ...ir.ops import ObjectGetAttr as _T_ObjectGetAttr
from ...ir.ops import ObjectLock as _T_ObjectLock
from ...ir.ops import ReadGlobal as _T_ReadGlobal
from ...ir.ops import Resumed as _T_Resumed
from ...ir.ops import SetAdd as _T_SetAdd
from ...ir.ops import SetAndLen as _T_SetAndLen
from ...ir.ops import SetBinop as _T_SetBinop
from ...ir.ops import SetCompare as _T_SetCompare
from ...ir.ops import SetDiscard as _T_SetDiscard
from ...ir.ops import SetIorSub as _T_SetIorSub
from ...ir.ops import SetIsDisjoint as _T_SetIsDisjoint
from ...ir.ops import StoreByteArrayItem as _T_StoreByteArrayItem
from ...ir.ops import StoreLocal as _T_StoreLocal
from ...ir.ops import StoreMember as _T_StoreMember
from ...ir.ops import StrConcat as _T_StrConcat
from ...ir.ops import StrRepeat as _T_StrRepeat
from ...ir.ops import StrSlice as _T_StrSlice
from ...ir.ops import StructCheckOffset as _T_StructCheckOffset
from ...ir.ops import StructPack as _T_StructPack
from ...ir.ops import StructPackInto as _T_StructPackInto
from ...ir.ops import StructUnpackByteArray as _T_StructUnpackByteArray
from ...ir.ops import StructUnpackBytes as _T_StructUnpackBytes
from ...ir.ops import SwapLocal as _T_SwapLocal
from ...ir.ops import TupleConcat as _T_TupleConcat
from ...ir.ops import TupleItem as _T_TupleItem
from ...ir.ops import TupleSlice as _T_TupleSlice
from ...ir.ops import TupleSplice as _T_TupleSplice
from ...ir.ops import TypeOf as _T_TypeOf
from ...ir.ops import UnboxFloat as _T_UnboxFloat
from ...ir.ops import UnboxInt as _T_UnboxInt
from ...ir.ops import UnboxNumber as _T_UnboxNumber
from ...ir.ops import UnpackItem as _T_UnpackItem
from ...ir.ops import VirtualDict as _T_VirtualDict
from ...ir.ops import VirtualDictIter as _T_VirtualDictIter
from ...ir.ops import VirtualEnumIter as _T_VirtualEnumIter
from ...ir.ops import VirtualList as _T_VirtualList
from ...ir.ops import VirtualRangeIter as _T_VirtualRangeIter
from ...ir.ops import VirtualRecord as _T_VirtualRecord
from ...ir.ops import VirtualSeqIter as _T_VirtualSeqIter
from ...ir.ops import VirtualSetIter as _T_VirtualSetIter
from ...ir.ops import VirtualTupleIter as _T_VirtualTupleIter
from ...ir.ops import VirtualZipIter as _T_VirtualZipIter
from ...ir.ops import WeakrefGet as _T_WeakrefGet
from ...ir.ops import WeakrefNew as _T_WeakrefNew
from ...ir.ops import ZipVal as _T_ZipVal
from .factrules import _f_bind_local as _h__f_bind_local
from .factrules import _f_build_tuple as _h__f_build_tuple
from .factrules import _f_dup as _h__f_dup
from .factrules import _f_generic as _h__f_generic
from .factrules import _f_guard_tuple_len as _h__f_guard_tuple_len
from .factrules import _f_guard_type as _h__f_guard_type
from .factrules import _f_guard_version_set as _h__f_guard_version_set
from .factrules import _f_load_local as _h__f_load_local
from .factrules import _f_load_stack as _h__f_load_stack
from .factrules import _f_non_null_def as _h__f_non_null_def
from .factrules import _f_proves_arg0 as _h__f_proves_arg0
from .factrules import _f_unbox as _h__f_unbox


##


MATCHER_NAME: str = 'hoist_entry_facts'
IMPLEMENTATION_KEY: str = '76dc52ccc072cbe88bf27c5a1481693329b6629650f49ff70ebd1232f6bc182b'
FINGERPRINT: str = 'f8fc453207c85e47ae3648803a2a76e53494e6538621a06756ffcd161286a35f'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_f_non_null_def',
    '_f_build_tuple',
    '_f_load_local',
    '_f_load_stack',
    '_f_bind_local',
    '_f_generic',
    '_f_dup',
    '_f_guard_type',
    '_f_guard_version_set',
    '_f_guard_tuple_len',
    '_f_proves_arg0',
    '_f_unbox',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_AllocInstance: _h__f_non_null_def,
    _T_BoxBool: _h__f_non_null_def,
    _T_BoxFloat: _h__f_non_null_def,
    _T_BoxInt: _h__f_non_null_def,
    _T_BuildDict: _h__f_non_null_def,
    _T_BuildEmptyDict: _h__f_non_null_def,
    _T_BuildEmptySet: _h__f_non_null_def,
    _T_BuildList: _h__f_non_null_def,
    _T_ByteArrayNew: _h__f_non_null_def,
    _T_ByteArraySlice: _h__f_non_null_def,
    _T_BytesNew: _h__f_non_null_def,
    _T_Call: _h__f_non_null_def,
    _T_CallBound: _h__f_non_null_def,
    _T_CallBuiltin: _h__f_non_null_def,
    _T_CallC: _h__f_non_null_def,
    _T_CallEx: _h__f_non_null_def,
    _T_CallKnown: _h__f_non_null_def,
    _T_CallLruCache: _h__f_non_null_def,
    _T_CallMapCtor: _h__f_non_null_def,
    _T_CallRecord: _h__f_non_null_def,
    _T_Chr: _h__f_non_null_def,
    _T_Const: _h__f_non_null_def,
    _T_DictGet: _h__f_non_null_def,
    _T_DictItem: _h__f_non_null_def,
    _T_DictIterVal: _h__f_non_null_def,
    _T_DictPop: _h__f_non_null_def,
    _T_GetAttrDefault: _h__f_non_null_def,
    _T_GetIter: _h__f_non_null_def,
    _T_IntArithObj: _h__f_non_null_def,
    _T_IntToStr: _h__f_non_null_def,
    _T_Item: _h__f_non_null_def,
    _T_IterItem: _h__f_non_null_def,
    _T_ListRepeat: _h__f_non_null_def,
    _T_ListToTuple: _h__f_non_null_def,
    _T_LoadField: _h__f_non_null_def,
    _T_LoadGetSet: _h__f_non_null_def,
    _T_LoadTupleItem: _h__f_non_null_def,
    _T_MakeBoundMethod: _h__f_non_null_def,
    _T_MakeFunction: _h__f_non_null_def,
    _T_ObjectGetAttr: _h__f_non_null_def,
    _T_ReadGlobal: _h__f_non_null_def,
    _T_Resumed: _h__f_non_null_def,
    _T_SetBinop: _h__f_non_null_def,
    _T_SetIorSub: _h__f_non_null_def,
    _T_StrConcat: _h__f_non_null_def,
    _T_StrRepeat: _h__f_non_null_def,
    _T_StrSlice: _h__f_non_null_def,
    _T_StructPack: _h__f_non_null_def,
    _T_TupleConcat: _h__f_non_null_def,
    _T_TupleItem: _h__f_non_null_def,
    _T_TupleSlice: _h__f_non_null_def,
    _T_TupleSplice: _h__f_non_null_def,
    _T_TypeOf: _h__f_non_null_def,
    _T_UnpackItem: _h__f_non_null_def,
    _T_VirtualDict: _h__f_non_null_def,
    _T_VirtualDictIter: _h__f_non_null_def,
    _T_VirtualEnumIter: _h__f_non_null_def,
    _T_VirtualList: _h__f_non_null_def,
    _T_VirtualRangeIter: _h__f_non_null_def,
    _T_VirtualRecord: _h__f_non_null_def,
    _T_VirtualSeqIter: _h__f_non_null_def,
    _T_VirtualSetIter: _h__f_non_null_def,
    _T_VirtualTupleIter: _h__f_non_null_def,
    _T_VirtualZipIter: _h__f_non_null_def,
    _T_WeakrefGet: _h__f_non_null_def,
    _T_WeakrefNew: _h__f_non_null_def,
    _T_ZipVal: _h__f_non_null_def,
    _T_BuildTuple: _h__f_build_tuple,
    _T_LoadLocal: _h__f_load_local,
    _T_LoadStack: _h__f_load_stack,
    _T_StoreLocal: _h__f_bind_local,
    _T_SwapLocal: _h__f_bind_local,
    _T_MaterializeLocal: _h__f_bind_local,
    _T_Generic: _h__f_generic,
    _T_Dup: _h__f_dup,
    _T_GuardType: _h__f_guard_type,
    _T_GuardVersionSet: _h__f_guard_version_set,
    _T_GuardTupleLen: _h__f_guard_tuple_len,
    _T_ByteArrayItem: _h__f_proves_arg0,
    _T_GuardCFunction: _h__f_proves_arg0,
    _T_GuardFieldIs: _h__f_proves_arg0,
    _T_GuardListOrTuple: _h__f_proves_arg0,
    _T_GuardNonNull: _h__f_proves_arg0,
    _T_LoadMember: _h__f_proves_arg0,
    _T_ObjectLock: _h__f_proves_arg0,
    _T_SetAdd: _h__f_proves_arg0,
    _T_SetAndLen: _h__f_proves_arg0,
    _T_SetCompare: _h__f_proves_arg0,
    _T_SetDiscard: _h__f_proves_arg0,
    _T_SetIsDisjoint: _h__f_proves_arg0,
    _T_StoreByteArrayItem: _h__f_proves_arg0,
    _T_StoreMember: _h__f_proves_arg0,
    _T_StructCheckOffset: _h__f_proves_arg0,
    _T_StructPackInto: _h__f_proves_arg0,
    _T_StructUnpackByteArray: _h__f_proves_arg0,
    _T_StructUnpackBytes: _h__f_proves_arg0,
    _T_UnboxInt: _h__f_unbox,
    _T_UnboxFloat: _h__f_unbox,
    _T_UnboxNumber: _h__f_unbox,
})
FALLBACK = None
