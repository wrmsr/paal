# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa
"""Prebuilt compiled matcher for 'lower_call_builtin_framed' (fingerprint=e07d76c65d017c00)."""
import typing as ta

from .builtinlower import _fr_all_any as _h__fr_all_any
from .builtinlower import _fr_bool1 as _h__fr_bool1
from .builtinlower import _fr_container1 as _h__fr_container1
from .builtinlower import _fr_default as _h__fr_default
from .builtinlower import _fr_len as _h__fr_len
from .builtinlower import _fr_list_clear as _h__fr_list_clear
from .builtinlower import _fr_list_sort as _h__fr_list_sort
from .builtinlower import _fr_minmax as _h__fr_minmax
from .builtinlower import _fr_next as _h__fr_next
from .builtinlower import _fr_object_init as _h__fr_object_init
from .builtinlower import _fr_sorted as _h__fr_sorted
from .builtinlower import _fr_sum as _h__fr_sum
from .builtinlower import _fr_weakref_call as _h__fr_weakref_call
from .builtinlower import _fr_weakref_new as _h__fr_weakref_new


##


MATCHER_NAME: str = 'lower_call_builtin_framed'
IMPLEMENTATION_KEY: str = '76dc52ccc072cbe88bf27c5a1481693329b6629650f49ff70ebd1232f6bc182b'
FINGERPRINT: str = 'e07d76c65d017c00b86bd89245a4122ff6e9099dce876cf35c597f733771136a'
DISPATCH_BY: ta.Any = ('kind',)
RULE_NAMES: tuple[str, ...] = (
    '_fr_len',
    '_fr_bool1',
    '_fr_weakref_new',
    '_fr_weakref_call',
    '_fr_all_any',
    '_fr_sum',
    '_fr_container1',
    '_fr_minmax',
    '_fr_list_sort',
    '_fr_list_clear',
    '_fr_sorted',
    '_fr_next',
    '_fr_object_init',
    '_fr_default',
)


def _match_fallback(ctx, op):
    return _h__fr_default(ctx, op)


DISPATCH: ta.Mapping[ta.Any, ta.Callable[..., ta.Any]] = frozendict({
    'len': _h__fr_len,
    'bool1': _h__fr_bool1,
    'weakref_new': _h__fr_weakref_new,
    'weakref_call': _h__fr_weakref_call,
    'all': _h__fr_all_any,
    'any': _h__fr_all_any,
    'sum1': _h__fr_sum,
    'sum2': _h__fr_sum,
    'list1': _h__fr_container1,
    'tuple1': _h__fr_container1,
    'set1': _h__fr_container1,
    'min1': _h__fr_minmax,
    'max1': _h__fr_minmax,
    'min_key': _h__fr_minmax,
    'max_key': _h__fr_minmax,
    'list_sort': _h__fr_list_sort,
    'list_sort_key': _h__fr_list_sort,
    'list_sort_rev': _h__fr_list_sort,
    'list_sort_kr': _h__fr_list_sort,
    'list_sort_rk': _h__fr_list_sort,
    'list_clear': _h__fr_list_clear,
    'sorted1': _h__fr_sorted,
    'sorted_key': _h__fr_sorted,
    'sorted_rev': _h__fr_sorted,
    'sorted_kr': _h__fr_sorted,
    'sorted_rk': _h__fr_sorted,
    'next1': _h__fr_next,
    'next2': _h__fr_next,
    'object_init': _h__fr_object_init,
})
FALLBACK = _match_fallback
