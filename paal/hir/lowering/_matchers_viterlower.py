# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lower_viter_for_iter' (fingerprint=33f544bc16b705f1)."""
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
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = '33f544bc16b705f119f1b6a92811fb40dbf521142cead65ad758026a5b80d75c'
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
