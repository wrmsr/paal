# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lifter_control' (fingerprint=97b62f9c37fdf0b4)."""
import typing as ta

from .controlrules import _r_branch as _h__r_branch
from .controlrules import _r_for_iter as _h__r_for_iter
from .controlrules import _r_jump as _h__r_jump
from .controlrules import _r_next as _h__r_next
from .controlrules import _r_raise as _h__r_raise
from .controlrules import _r_return as _h__r_return
from .controlrules import _r_send as _h__r_send
from .controlrules import _r_unsupported as _h__r_unsupported
from .controlrules import _r_yield as _h__r_yield


##


MATCHER_NAME: str = 'lifter_control'
IMPLEMENTATION_KEY: str = '76dc52ccc072cbe88bf27c5a1481693329b6629650f49ff70ebd1232f6bc182b'
FINGERPRINT: str = '97b62f9c37fdf0b4cb04c4599166200615b794ad3b300b533d09cee53a80965b'
DISPATCH_BY: ta.Any = ('opinfo', 'control')
RULE_NAMES: tuple[str, ...] = (
    '_r_next',
    '_r_jump',
    '_r_return',
    '_r_branch',
    '_r_for_iter',
    '_r_yield',
    '_r_send',
    '_r_raise',
    '_r_unsupported',
)


def _match_fallback(ctx, op):
    return _h__r_unsupported(ctx, op)


DISPATCH: ta.Mapping[ta.Any, ta.Callable[..., ta.Any]] = frozendict({
    'next': _h__r_next,
    'jump': _h__r_jump,
    'return': _h__r_return,
    'branch': _h__r_branch,
    'for_iter': _h__r_for_iter,
    'yield': _h__r_yield,
    'send': _h__r_send,
    'raise': _h__r_raise,
    'reraise': _h__r_raise,
})
FALLBACK = _match_fallback
