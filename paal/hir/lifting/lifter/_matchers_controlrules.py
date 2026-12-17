# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lifter_control' (fingerprint=20aab666e0046646)."""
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
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = '20aab666e0046646310a1d725f76f56f9fb7b7ba18fad8d2078e341ed5e0e1e5'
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
