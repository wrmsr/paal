# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lower_call_builtin_frameless' (fingerprint=d43a85b9a2e0c600)."""
import typing as ta

from .builtinlower import _fl_all_any as _h__fl_all_any
from .builtinlower import _fl_bool1 as _h__fl_bool1
from .builtinlower import _fl_default as _h__fl_default
from .builtinlower import _fl_len as _h__fl_len
from .builtinlower import _fl_list_clear as _h__fl_list_clear
from .builtinlower import _fl_object_init as _h__fl_object_init
from .builtinlower import _fl_seq1 as _h__fl_seq1
from .builtinlower import _fl_weakref_call as _h__fl_weakref_call


##


MATCHER_NAME: str = 'lower_call_builtin_frameless'
IMPLEMENTATION_KEY: str = '905cf085e430778a42fff5efcbf9e6567a904acb813da7e94ba993f8d6be040e'
FINGERPRINT: str = 'd43a85b9a2e0c60024c871d2ec41e271fc7d40b241bbb12993c3919478c4d6b1'
DISPATCH_BY: ta.Any = ('kind',)
RULE_NAMES: tuple[str, ...] = (
    '_fl_object_init',
    '_fl_list_clear',
    '_fl_weakref_call',
    '_fl_all_any',
    '_fl_bool1',
    '_fl_seq1',
    '_fl_len',
    '_fl_default',
)


def _match_fallback(ctx, op):
    return _h__fl_default(ctx, op)


DISPATCH: ta.Mapping[ta.Any, ta.Callable[..., ta.Any]] = frozendict({
    'object_init': _h__fl_object_init,
    'list_clear': _h__fl_list_clear,
    'weakref_call': _h__fl_weakref_call,
    'all': _h__fl_all_any,
    'any': _h__fl_all_any,
    'bool1': _h__fl_bool1,
    'list1': _h__fl_seq1,
    'tuple1': _h__fl_seq1,
    'set1': _h__fl_seq1,
    'len': _h__fl_len,
})
FALLBACK = _match_fallback
