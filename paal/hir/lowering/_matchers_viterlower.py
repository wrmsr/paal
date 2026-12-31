# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lower_viter_for_iter' (fingerprint=cb3badf1e207e396)."""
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
IMPLEMENTATION_KEY: str = '76dc52ccc072cbe88bf27c5a1481693329b6629650f49ff70ebd1232f6bc182b'
FINGERPRINT: str = 'cb3badf1e207e396b12168b2b1c13ac13843d09452241e5433fba4904c495c75'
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
