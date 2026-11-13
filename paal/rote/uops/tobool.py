"""
TO_BOOL's forms: a bool is its own truth; None is false; an int is false when zero, a str or a list when empty; an
instance of a type with nothing to say about truth (the type's version in the cache) is true.
"""

from ...mir.nodes import Ty
from ...mir.nodes import Value
from ..layout import FALSE
from ..layout import TRUE
from ..layout import L
from ..site import Site
from ..site import uop
from .operands import guard_exact
from .operands import int_tag
from .operands import truth


##


def _replace(s: Site, flag: Value) -> None:
    # (value -- res): True or False in the value's place, and the value closed. (Where ceval skips the close - the
    # zero, the empty str: both immortal - this does not branch to skip what is a no-op.)
    value = s.pop()
    s.push(truth(s, flag))
    s.close(value)


@uop('_TO_BOOL_BOOL')
def _to_bool_bool(s: Site) -> None:
    # (value -- value): EXIT_IF(!PyStackRef_BoolCheck(value))
    guard_exact(s, 0, L.bool_type_addr)


@uop('_TO_BOOL_INT')
def _to_bool_int(s: Site) -> None:
    # (value -- res): EXIT_IF(!PyLong_CheckExact(value_o)), then !_PyLong_IsZero - the tag's sign bits
    guard_exact(s, 0, L.int_type_addr)
    sign = s.b.and_(int_tag(s, s.obj(s.peek())), L.sign_mask)
    _replace(s, s.b.cmp('cnel', sign, L.long_sign_zero, ty=Ty.L))


@uop('_TO_BOOL_LIST')
def _to_bool_list(s: Site) -> None:
    # (value -- res): PyList_GET_SIZE(value_o) != 0. The list may be the last reference to its items: its close can
    # run anything, as any close may
    size = s.b.load(s.b.add(s.obj(s.peek()), L.var_size_offset), ty=Ty.L)
    _replace(s, s.b.cmp('cnel', size, 0, ty=Ty.L))


@uop('_TO_BOOL_NONE')
def _to_bool_none(s: Site) -> None:
    # (value -- res): EXIT_IF(!PyStackRef_IsNone(value)); None is not closed
    s.exit_unless(s.b.sr_is_none(s.peek()))
    s.pop()
    s.push(s.b.sr_immortal(FALSE))


@uop('_TO_BOOL_STR')
def _to_bool_str(s: Site) -> None:
    # (value -- res): value_o != &_Py_STR(empty) - there is one empty str
    value_o = s.obj(s.peek())
    _replace(s, s.b.cmp('cnel', value_o, L.empty_str_addr, ty=Ty.L))


@uop('_REPLACE_WITH_TRUE')
def _replace_with_true(s: Site) -> None:
    # (value -- res)
    value = s.pop()
    s.push(s.b.sr_immortal(TRUE))
    s.close(value)
