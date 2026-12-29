# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lower_viter_for_iter' (fingerprint=17237f9e61c1ec24)."""
import typing as ta

from ..ir.ops import VirtualDictIter as _T_VirtualDictIter
from ..ir.ops import VirtualEnumIter as _T_VirtualEnumIter
from ..ir.ops import VirtualRangeIter as _T_VirtualRangeIter
from ..ir.ops import VirtualSeqIter as _T_VirtualSeqIter
from ..ir.ops import VirtualSetIter as _T_VirtualSetIter
from ..ir.ops import VirtualTupleIter as _T_VirtualTupleIter
from .termrules import _vi_dict as _h__vi_dict
from .termrules import _vi_range as _h__vi_range
from .termrules import _vi_seq_or_enum as _h__vi_seq_or_enum
from .termrules import _vi_set as _h__vi_set
from .termrules import _vi_tuple as _h__vi_tuple


##


MATCHER_NAME: str = 'lower_viter_for_iter'
IMPLEMENTATION_KEY: str = '76dc52ccc072cbe88bf27c5a1481693329b6629650f49ff70ebd1232f6bc182b'
FINGERPRINT: str = '17237f9e61c1ec242e98b26cc2b00d7746aa550056f180264c5ef77118b3ccd2'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_vi_seq_or_enum',
    '_vi_tuple',
    '_vi_range',
    '_vi_dict',
    '_vi_set',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_VirtualSeqIter: _h__vi_seq_or_enum,
    _T_VirtualEnumIter: _h__vi_seq_or_enum,
    _T_VirtualTupleIter: _h__vi_tuple,
    _T_VirtualRangeIter: _h__vi_range,
    _T_VirtualDictIter: _h__vi_dict,
    _T_VirtualSetIter: _h__vi_set,
})
FALLBACK = None
