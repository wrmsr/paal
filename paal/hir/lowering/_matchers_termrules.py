# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lower_terms' (fingerprint=4a713f81b48fb259)."""
import typing as ta

from ..ir.graphs import Branch as _T_Branch
from ..ir.graphs import Dispatch as _T_Dispatch
from ..ir.graphs import ForIter as _T_ForIter
from ..ir.graphs import Jump as _T_Jump
from ..ir.graphs import Leave as _T_Leave
from ..ir.graphs import Raise as _T_Raise
from ..ir.graphs import Return as _T_Return
from ..ir.graphs import Send as _T_Send
from ..ir.graphs import Yield as _T_Yield
from .termrules import _t_branch as _h__t_branch
from .termrules import _t_default as _h__t_default
from .termrules import _t_dispatch as _h__t_dispatch
from .termrules import _t_for_iter as _h__t_for_iter
from .termrules import _t_jump as _h__t_jump
from .termrules import _t_leave as _h__t_leave
from .termrules import _t_raise as _h__t_raise
from .termrules import _t_return as _h__t_return
from .termrules import _t_send as _h__t_send
from .termrules import _t_yield as _h__t_yield


##


MATCHER_NAME: str = 'lower_terms'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = '4a713f81b48fb25913a201345680fbf5d9918d39b0131deb30516b131e6ca5a9'
DISPATCH_BY: ta.Any = 'type'
RULE_NAMES: tuple[str, ...] = (
    '_t_jump',
    '_t_branch',
    '_t_return',
    '_t_leave',
    '_t_dispatch',
    '_t_raise',
    '_t_yield',
    '_t_send',
    '_t_for_iter',
    '_t_default',
)


def _match_fallback(ctx, op):
    return _h__t_default(ctx, op)


DISPATCH: ta.Mapping[type, ta.Callable[..., ta.Any]] = frozendict({
    _T_Jump: _h__t_jump,
    _T_Branch: _h__t_branch,
    _T_Return: _h__t_return,
    _T_Leave: _h__t_leave,
    _T_Dispatch: _h__t_dispatch,
    _T_Raise: _h__t_raise,
    _T_Yield: _h__t_yield,
    _T_Send: _h__t_send,
    _T_ForIter: _h__t_for_iter,
})
FALLBACK = _match_fallback
