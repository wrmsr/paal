# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lifter_control' (fingerprint=e0e76e6c7cc3a129)."""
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
IMPLEMENTATION_KEY: str = '660640e4643c3499a90f6e7d156efc01b61e7ad5e62b80abc1cae76dc17a6bb8'
FINGERPRINT: str = 'e0e76e6c7cc3a12935d690a70f9b2b8dde405915e30c9a182863cfada4d35fa8'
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
