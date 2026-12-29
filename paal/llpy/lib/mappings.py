"""Polymorphic pure containment stubs and re-export facade for dict, set, and attr MIR intrinsics."""
import typing as ta

from ..layouts import PyList
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyTuple
from ..layouts import PyUnicode
from ..types import NULL
from ..types import bool_
from ..types import cpy
from ..types import i32
from ..types import i64
from ..types import load_ptr
from ..types import load_u8
from ..types import mir_fn
from ..types import mir_inline
from ..types import mutex_trylock
from ..types import mutex_unlock
from ..types import ptr
from ..types import stub_call
from ..types import u64
from ..types import unlikely
from . import attrs
from . import dicts
from . import mappingcommon
from . import sets
from .attrs import store_attr_slot_keep_fast_inline  # noqa: F401
from .attrs import store_attr_values_fresh_inline  # noqa: F401
from .attrs import store_attr_values_keep_fast_inline  # noqa: F401
from .containers import SMALL_INT_NEG
from .containers import SMALL_INT_SPAN
from .containers import SMALL_INT_STRIDE
from .containers import SMALL_INT_ZERO_ADDR
from .dicts import dict_lookup_tuple2_inline  # noqa: F401
from .dicts import dict_probe0_contains_gen_inline  # noqa: F401
from .dicts import dict_probe0_contains_str_inline  # noqa: F401
from .dicts import dict_probe0_gen_inline  # noqa: F401
from .dicts import dict_probe0_i64_contains_inline  # noqa: F401
from .dicts import dict_probe0_i64_inline  # noqa: F401
from .dicts import dict_probe0_str_inline  # noqa: F401
from .dicts import ll_dict_probe_any_noout
from .dicts import lru_cache_hit_inline  # noqa: F401
from .mappingcommon import ASCII_OBJECT_SIZE
from .mappingcommon import BOOL_TYPE_ADDR
from .mappingcommon import DICT_TYPE_ADDR
from .mappingcommon import FROZENDICT_TYPE_ADDR
from .mappingcommon import FROZENSET_TYPE_ADDR
from .mappingcommon import INT_TYPE_ADDR
from .mappingcommon import LIST_TYPE_ADDR
from .mappingcommon import LONG_BOTH_COMPACT_LIMIT
from .mappingcommon import LONG_SIGN_MASK
from .mappingcommon import NONE_ADDR
from .mappingcommon import SET_TYPE_ADDR
from .mappingcommon import TRUE_ADDR
from .mappingcommon import TUPLE_TYPE_ADDR
from .mappingcommon import UNICODE_COMPACT_ASCII_MASK
from .mappingcommon import UNICODE_COMPACT_ASCII_VALUE
from .mappingcommon import UNICODE_TYPE_ADDR
from .mappingcommon import int_hash_inline  # noqa: F401
from .mappingcommon import is_unique_unlocked
from .mappingcommon import ll_poly_eq_empty_dict  # noqa: F401
from .mappingcommon import ll_poly_eq_empty_list  # noqa: F401
from .mappingcommon import ll_poly_eq_none  # noqa: F401
from .mappingcommon import ll_poly_eq_obj  # noqa: F401
from .mappingcommon import ll_poly_eq_str  # noqa: F401
from .mappingcommon import poly_eq_inline  # noqa: F401
from .mappingcommon import ptr_hash_inline  # noqa: F401
from .mappingcommon import pure_key_equal
from .mappingcommon import str_hash_inline  # noqa: F401
from .sets import ll_set_probe_pure
from .sets import set_iter_step_inline  # noqa: F401
from .sets import set_probe0_i64_inline  # noqa: F401
from .sets import set_probe0_int_inline  # noqa: F401
from .sets import set_probe0_str_inline  # noqa: F401


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# String & polymorphic pure containment


# cpy: Objects/unicodeobject.c:PyUnicode_Contains
@mir_inline
def contains_str_fast(haystack: ptr, needle: ptr) -> i32:
    nu = PyUnicode(needle)
    hu = PyUnicode(haystack)
    if (
            nu.length == 1 and
            (nu.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE and
            (hu.state & UNICODE_COMPACT_ASCII_MASK) == UNICODE_COMPACT_ASCII_VALUE
    ):
        hlen: i64 = hu.length
        if hlen == 0:
            return 0
        ch: i32 = i32(load_u8(needle, ASCII_OBJECT_SIZE))
        return 1 if cpy.memchr(haystack + ASCII_OBJECT_SIZE, ch, u64(hlen)) != NULL else 0

    return cpy.PyUnicode_Contains(haystack, needle)


# cpy: Objects/unicodeobject.c:PyUnicode_Contains
@mir_fn
def ll_contains_str(haystack: ptr, needle: ptr) -> i32:
    return contains_str_fast(haystack, needle)


# cpy: Objects/abstract.c:PySequence_Contains, Objects/tupleobject.c:tuple_contains
# cpy: Objects/listobject.c:list_contains
@mir_fn
def ll_contains_pure(haystack: ptr, needle: ptr, tid: u64) -> i32:
    htp: ptr = PyObj(haystack).ob_type
    if htp == UNICODE_TYPE_ADDR:
        return contains_str_fast(haystack, needle) if PyObj(needle).ob_type == UNICODE_TYPE_ADDR else -1
    if htp in (DICT_TYPE_ADDR, FROZENDICT_TYPE_ADDR):
        return stub_call(ll_dict_probe_any_noout, haystack, needle, tid)
    if htp in (SET_TYPE_ADDR, FROZENSET_TYPE_ADDR):
        return stub_call(ll_set_probe_pure, haystack, needle, tid)

    if htp == TUPLE_TYPE_ADDR:
        t = PyTuple(haystack)
        n: i64 = t.ob_size
        i: i64 = 0
        while i < n:
            eq: i32 = pure_key_equal(t.ob_item[i], needle)
            if eq != 0:
                return eq
            i += 1

        return 0

    if htp == LIST_TYPE_ADDR:
        if unlikely(not mutex_trylock(haystack)):
            return -1
        l_obj = PyList(haystack)
        n_l: i64 = l_obj.ob_size
        items_l: ptr = l_obj.ob_item
        i_l: i64 = 0
        res_l: i32 = 0
        while i_l < n_l:
            eq_l: i32 = pure_key_equal(load_ptr(items_l, i_l * 8), needle)
            if eq_l != 0:
                res_l = eq_l
                break

            i_l += 1

        mutex_unlock(haystack)
        return res_l

    return -1


# cpy: Objects/listobject.c:list_contains
@mir_fn
def ll_contains_list_int(lst: ptr, needle: i64, tid: u64) -> i32:
    is_uniq: bool_ = is_unique_unlocked(lst, tid)
    if not is_uniq:
        if unlikely(not mutex_trylock(lst)):
            return -1

    l_obj = PyList(lst)
    n: i64 = l_obj.ob_size
    items: ptr = l_obj.ob_item
    i: i64 = 0
    res: i32 = 0
    small_target: ptr = (
        ptr(SMALL_INT_ZERO_ADDR + needle * SMALL_INT_STRIDE)
        if u64(needle + SMALL_INT_NEG) < u64(SMALL_INT_SPAN)
        else NULL
    )
    small_lo: u64 = u64(SMALL_INT_ZERO_ADDR - SMALL_INT_NEG * SMALL_INT_STRIDE)
    small_bytes: u64 = u64(SMALL_INT_SPAN * SMALL_INT_STRIDE)
    while i < n:
        item: ptr = load_ptr(items, i * 8)
        if item == small_target and small_target != NULL:
            res = 1
            break
        if u64(item) - small_lo < small_bytes:
            i += 1
            continue
        tp: ptr = PyObj(item).ob_type
        if tp == INT_TYPE_ADDR:
            lg = PyLong(item)
            tag: u64 = lg.lv_tag
            if tag < u64(LONG_BOTH_COMPACT_LIMIT):
                sign: i64 = 1 - i64(tag & u64(LONG_SIGN_MASK))
                val: i64 = sign * i64(lg.ob_digit[0])
                if val == needle:
                    res = 1
                    break
            else:
                res = -1
                break

        elif tp == BOOL_TYPE_ADDR:
            bval: i64 = 1 if item == TRUE_ADDR else 0
            if bval == needle:
                res = 1
                break

        elif item == NONE_ADDR or tp == UNICODE_TYPE_ADDR:
            pass

        else:
            res = -1
            break

        i += 1

    if not is_uniq:
        mutex_unlock(lst)
    return res


# cpy: Objects/listobject.c:list_contains
@mir_fn
def ll_contains_list_pure(lst: ptr, needle: ptr, tid: u64) -> i32:
    is_uniq: bool_ = is_unique_unlocked(lst, tid)
    if not is_uniq:
        if unlikely(not mutex_trylock(lst)):
            return -1

    l_obj = PyList(lst)
    n: i64 = l_obj.ob_size
    items: ptr = l_obj.ob_item
    i: i64 = 0
    res: i32 = 0
    while i < n:
        eq: i32 = pure_key_equal(load_ptr(items, i * 8), needle)
        if eq != 0:
            res = eq
            break

        i += 1

    if not is_uniq:
        mutex_unlock(lst)
    return res


##
# Registration


def register(reg: StubRegistry) -> None:
    mappingcommon.register(reg)
    dicts.register(reg)
    sets.register(reg)
    attrs.register(reg)

    reg.register('ll_contains_str', ll_contains_str)
    reg.register('ll_contains_pure', ll_contains_pure)
    reg.register('ll_contains_list_int', ll_contains_list_int)
    reg.register('ll_contains_list_pure', ll_contains_list_pure)
