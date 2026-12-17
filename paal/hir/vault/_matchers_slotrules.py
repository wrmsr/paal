# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'resolve_patch_slot' (fingerprint=188576676f70bceb)."""
import typing as ta

from .artifact import BodyCellSlot as _T_BodyCellSlot
from .artifact import CStrSlot as _T_CStrSlot
from .artifact import CTargetSlot as _T_CTargetSlot
from .artifact import CodeStateSlot as _T_CodeStateSlot
from .artifact import DeoptTableSlot as _T_DeoptTableSlot
from .artifact import DepSetSlot as _T_DepSetSlot
from .artifact import FloatBitsSlot as _T_FloatBitsSlot
from .artifact import FuncVersionSlot as _T_FuncVersionSlot
from .artifact import GetSetSlot as _T_GetSetSlot
from .artifact import HelperSlot as _T_HelperSlot
from .artifact import ImmutableVectorcallSlot as _T_ImmutableVectorcallSlot
from .artifact import KeysVersionSlot as _T_KeysVersionSlot
from .artifact import ObjAddrSlot as _T_ObjAddrSlot
from .artifact import RawU64Slot as _T_RawU64Slot
from .artifact import RecordFieldSlot as _T_RecordFieldSlot
from .artifact import RuntimeAddrSlot as _T_RuntimeAddrSlot
from .artifact import SiteWordsSlot as _T_SiteWordsSlot
from .artifact import SubtypeTableSlot as _T_SubtypeTableSlot
from .artifact import TypeVersionSlot as _T_TypeVersionSlot
from .slotrules import _s_body_cell as _h__s_body_cell
from .slotrules import _s_c_target as _h__s_c_target
from .slotrules import _s_code_state as _h__s_code_state
from .slotrules import _s_cstr as _h__s_cstr
from .slotrules import _s_deopt_table as _h__s_deopt_table
from .slotrules import _s_dep_set as _h__s_dep_set
from .slotrules import _s_float_bits as _h__s_float_bits
from .slotrules import _s_func_version as _h__s_func_version
from .slotrules import _s_getset as _h__s_getset
from .slotrules import _s_helper as _h__s_helper
from .slotrules import _s_immutable_vectorcall as _h__s_immutable_vectorcall
from .slotrules import _s_keys_version as _h__s_keys_version
from .slotrules import _s_obj_addr as _h__s_obj_addr
from .slotrules import _s_raw_u64 as _h__s_raw_u64
from .slotrules import _s_record_field as _h__s_record_field
from .slotrules import _s_runtime_addr as _h__s_runtime_addr
from .slotrules import _s_site_words as _h__s_site_words
from .slotrules import _s_subtype_table as _h__s_subtype_table
from .slotrules import _s_type_version as _h__s_type_version


##


MATCHER_NAME: str = 'resolve_patch_slot'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = '188576676f70bceb19b316f8a87ca052e65162aa2add9cf0a80e56fe706c621e'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_s_raw_u64',
    '_s_deopt_table',
    '_s_helper',
    '_s_runtime_addr',
    '_s_obj_addr',
    '_s_float_bits',
    '_s_cstr',
    '_s_code_state',
    '_s_type_version',
    '_s_keys_version',
    '_s_func_version',
    '_s_c_target',
    '_s_getset',
    '_s_immutable_vectorcall',
    '_s_site_words',
    '_s_subtype_table',
    '_s_body_cell',
    '_s_dep_set',
    '_s_record_field',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_RawU64Slot: _h__s_raw_u64,
    _T_DeoptTableSlot: _h__s_deopt_table,
    _T_HelperSlot: _h__s_helper,
    _T_RuntimeAddrSlot: _h__s_runtime_addr,
    _T_ObjAddrSlot: _h__s_obj_addr,
    _T_FloatBitsSlot: _h__s_float_bits,
    _T_CStrSlot: _h__s_cstr,
    _T_CodeStateSlot: _h__s_code_state,
    _T_TypeVersionSlot: _h__s_type_version,
    _T_KeysVersionSlot: _h__s_keys_version,
    _T_FuncVersionSlot: _h__s_func_version,
    _T_CTargetSlot: _h__s_c_target,
    _T_GetSetSlot: _h__s_getset,
    _T_ImmutableVectorcallSlot: _h__s_immutable_vectorcall,
    _T_SiteWordsSlot: _h__s_site_words,
    _T_SubtypeTableSlot: _h__s_subtype_table,
    _T_BodyCellSlot: _h__s_body_cell,
    _T_DepSetSlot: _h__s_dep_set,
    _T_RecordFieldSlot: _h__s_record_field,
})
FALLBACK = None
