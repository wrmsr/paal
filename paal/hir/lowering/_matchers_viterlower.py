# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lower_viter_for_iter' (fingerprint=43ba3f62f3fa6738)."""
import typing as ta

from ..ir.ops import VirtualDictIter as _T_VirtualDictIter
from ..ir.ops import VirtualEnumIter as _T_VirtualEnumIter
from ..ir.ops import VirtualRangeIter as _T_VirtualRangeIter
from ..ir.ops import VirtualSeqIter as _T_VirtualSeqIter
from ..ir.ops import VirtualSetIter as _T_VirtualSetIter
from ..ir.ops import VirtualTupleIter as _T_VirtualTupleIter
from ..ir.ops import VirtualZipIter as _T_VirtualZipIter
from .termrules import _vi_dict as _h__vi_dict
from .termrules import _vi_range as _h__vi_range
from .termrules import _vi_seq_or_enum as _h__vi_seq_or_enum
from .termrules import _vi_set as _h__vi_set
from .termrules import _vi_tuple as _h__vi_tuple
from .termrules import _vi_zip as _h__vi_zip


##


MATCHER_NAME: str = 'lower_viter_for_iter'
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = '43ba3f62f3fa673805aba297681b384d534d8f1d019eb9c4ddca2c1e4040b93d'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_vi_seq_or_enum',
    '_vi_tuple',
    '_vi_zip',
    '_vi_range',
    '_vi_dict',
    '_vi_set',
)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_VirtualSeqIter: _h__vi_seq_or_enum,
    _T_VirtualEnumIter: _h__vi_seq_or_enum,
    _T_VirtualTupleIter: _h__vi_tuple,
    _T_VirtualZipIter: _h__vi_zip,
    _T_VirtualRangeIter: _h__vi_range,
    _T_VirtualDictIter: _h__vi_dict,
    _T_VirtualSetIter: _h__vi_set,
})
FALLBACK = None
