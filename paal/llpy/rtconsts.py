"""
Zero-dependency runtime constant & ctypes inline-cache table addresses shared by `paal.llpy.lib` and `paal.hir.vault`.

Kept strictly free of `paal.mir`, `paal.llpy.types`, `paal.llpy.compiler`, and `paal.hir` imports so warm Vault
restarts (`lazy_compiler=True`) can materialize cached `LL_STUB`s and compiled artifacts without importing the
`llpy`/`mir` compiler modules.
"""
import array
import builtins
import collections
import ctypes as ct
import itertools
import re
import sys
import types

from .. import _rt
from ..cpy.layout import object_layout


##
# CPython layouts & helpers


_OBJ = object_layout()
_ROTE = _rt.get_rote_layout()


def _probe_meth_o(descr: object) -> int:
    ml = ct.c_void_p.from_address(id(descr) + _OBJ.method_descr_method_offset).value or 0
    if not ml:
        return 0
    flags = ct.c_int.from_address(ml + _OBJ.methoddef_flags_offset).value
    if flags != _OBJ.meth_o:
        return 0
    return ct.c_void_p.from_address(ml + _OBJ.methoddef_meth_offset).value or 0


def _probe_gen_send_meth() -> int:
    meth = _probe_meth_o(types.GeneratorType.send)
    if not meth:
        return 0
    c_ml = ct.c_void_p.from_address(id(types.CoroutineType.send) + _OBJ.method_descr_method_offset).value or 0
    if not c_ml:
        return 0
    c_meth = ct.c_void_p.from_address(c_ml + _OBJ.methoddef_meth_offset).value or 0
    if c_meth != meth:
        return 0
    return meth


_PINNED_CSTRS: list[ct.Array[ct.c_char]] = []


def _pin_cstr(s: bytes) -> int:
    buf = ct.create_string_buffer(s)
    _PINNED_CSTRS.append(buf)
    return ct.addressof(buf)


##
# Process-wide mutable ctypes inline-cache tables


# 1024-entry cache-line-aligned (64-byte) seqlock cache for `ll_resolve_method`:
# layout per entry (8 x u64): [seq, wlock_u8, keys, name, (keys_ver<<32)|tp_ver, tp, fn, pad]
_ABSENT_KEY_CACHE = (ct.c_uint64 * (1024 * 8))()
ABSENT_KEY_CACHE_ADDR: int = ct.addressof(_ABSENT_KEY_CACHE)


def _alloc_aligned_u64_buf(count: int, align: int = 64) -> tuple[ct.Array[ct.c_uint64], int]:
    extra = (align + 7) // 8
    raw = (ct.c_uint64 * (count + extra))()
    base = ct.addressof(raw)
    aligned = (base + align - 1) & ~(align - 1)
    return raw, aligned


# Direct-mapped / set-associative caches for `paal.llpy.lib.typechecks` (pinned for process lifetime):
_PLAIN_CLASS_BITS = 10
_ABC_SUBMETA_BITS = 8
_ABC_BITS = 10
_ABC_WAYS = 4
_INST_BITS = 10
_ABC_NO_GENERATION = 0xFFFF_FFFF_FFFF_FFFF

_PLAIN_CLASS_BUF = (ct.c_uint64 * (2 * (1 << _PLAIN_CLASS_BITS)))()
_ABC_SUBMETA_BUF = (ct.c_uint64 * (2 * (1 << _ABC_SUBMETA_BITS)))()
_ABC_YES_BUF, ABC_YES_ADDR = _alloc_aligned_u64_buf(_ABC_WAYS * (1 << _ABC_BITS))
_ABC_NO_BUF, ABC_NO_ADDR = _alloc_aligned_u64_buf(_ABC_WAYS * (1 << _ABC_BITS))
_INST_YES_BUF = (ct.c_uint64 * (1 << _INST_BITS))()
_INST_NO_BUF = (ct.c_uint64 * (1 << _INST_BITS))()
_ABC_GEN_BUF = ct.c_uint64(_ABC_NO_GENERATION)
_ABC_MUTEX_BUF = ct.c_uint64(0)

PLAIN_CLASS_CACHE_ADDR: int = ct.addressof(_PLAIN_CLASS_BUF)
ABC_SUBMETA_CACHE_ADDR: int = ct.addressof(_ABC_SUBMETA_BUF)
INST_YES_ADDR: int = ct.addressof(_INST_YES_BUF)
INST_NO_ADDR: int = ct.addressof(_INST_NO_BUF)
ABC_GEN_ADDR: int = ct.addressof(_ABC_GEN_BUF)
ABC_MUTEX_ADDR: int = ct.addressof(_ABC_MUTEX_BUF)


##
# Pinned immutable tables, tuples, C strings, and Python string fragments


SMALL_INT_STR_MIN: int = -64
SMALL_INT_STR_MAX: int = 1024
SMALL_INT_STR_COUNT: int = SMALL_INT_STR_MAX - SMALL_INT_STR_MIN
_SMALL_INT_STRS: tuple[str, ...] = tuple(str(i) for i in range(SMALL_INT_STR_MIN, SMALL_INT_STR_MAX))
SMALL_INT_STRS_ITEMS_ADDR: int = id(_SMALL_INT_STRS) + _OBJ.tuple_items_offset

_KW_KEY: tuple[str, ...] = ('key',)
_KW_REV: tuple[str, ...] = ('reverse',)
_KW_KEY_REV: tuple[str, ...] = ('key', 'reverse')
KW_KEY_ADDR: int = id(_KW_KEY)
KW_REV_ADDR: int = id(_KW_REV)
KW_KEY_REV_ADDR: int = id(_KW_KEY_REV)

ERR_MIN_EMPTY_ADDR: int = _pin_cstr(b'min() iterable argument is empty')
ERR_MAX_EMPTY_ADDR: int = _pin_cstr(b'max() iterable argument is empty')
ERR_LIST_MODIFIED_ADDR: int = _pin_cstr(b'list modified during sort')
ERR_LEN_NEG_ADDR: int = _pin_cstr(b'__len__() should return >= 0')

_STR_CLASS = sys.intern('__class__')
_STR_GETATTR = sys.intern('__getattr__')
_STR_ORIGIN = sys.intern('__origin__')
_STR_INSTANCECHECK = sys.intern('__instancecheck__')
_STR_SUBCLASSCHECK = sys.intern('__subclasscheck__')
_STR_SEND = sys.intern('send')
_STR_KEYS = sys.intern('keys')
_STR_TUPLE_NEW = sys.intern('_tuple_new')
_SETSTATE_NAME = sys.intern('__setstate__')

_ERR_QUOTE = "'"
_ERR_NOT_ITER = "' object is not an iterator"
_INIT_ERR_PREFIX = "__init__() should return None, not '"
_NOT_A_SET_SUFFIX = "' object is not a set"
_ERR_STORE_LOCALS = 'no locals found when storing '
_ERR_DEL_LOCALS = 'no locals when deleting '
_ERR_LIST_EXTEND = 'Value after * must be an iterable, not '
_ERR_NOT_MAPPING = "' object is not a mapping"
_ERR_AITER = "'async for' requires an object with __aiter__ method, got "
_ERR_ANEXT = "'async for' received an object from __aiter__ that does not implement __anext__: "
_ERR_RAISE_CALL_PRE = 'calling '
_ERR_RAISE_CALL_MID = ' should have returned an instance of BaseException, not '

STR_CLASS_ADDR: int = id(_STR_CLASS)
STR_GETATTR_ADDR: int = id(_STR_GETATTR)
STR_ORIGIN_ADDR: int = id(_STR_ORIGIN)
STR_INSTANCECHECK_ADDR: int = id(_STR_INSTANCECHECK)
STR_SUBCLASSCHECK_ADDR: int = id(_STR_SUBCLASSCHECK)
STR_SEND_ADDR: int = id(_STR_SEND)
STR_KEYS_ADDR: int = id(_STR_KEYS)
STR_TUPLE_NEW_ADDR: int = id(_STR_TUPLE_NEW)
STR_TUPLE_NEW_HASH: int = hash(_STR_TUPLE_NEW)
SETSTATE_NAME_ADDR: int = id(_SETSTATE_NAME)

ERR_QUOTE_ADDR: int = id(_ERR_QUOTE)
QUOTE_STR_ADDR: int = ERR_QUOTE_ADDR
ERR_NOT_ITER_ADDR: int = id(_ERR_NOT_ITER)
INIT_ERR_PREFIX_ADDR: int = id(_INIT_ERR_PREFIX)
NOT_A_SET_SUFFIX_ADDR: int = id(_NOT_A_SET_SUFFIX)
ERR_STORE_LOCALS_ADDR: int = id(_ERR_STORE_LOCALS)
ERR_DEL_LOCALS_ADDR: int = id(_ERR_DEL_LOCALS)
ERR_LIST_EXTEND_ADDR: int = id(_ERR_LIST_EXTEND)
ERR_NOT_MAPPING_ADDR: int = id(_ERR_NOT_MAPPING)
ERR_AITER_ADDR: int = id(_ERR_AITER)
ERR_ANEXT_ADDR: int = id(_ERR_ANEXT)
ERR_RAISE_CALL_PRE_ADDR: int = id(_ERR_RAISE_CALL_PRE)
ERR_RAISE_CALL_MID_ADDR: int = id(_ERR_RAISE_CALL_MID)


##
# Builtin singletons, types, descriptors, and probed C method pointers


EMPTY_STR_ADDR: int = id('')
EMPTY_BYTES_ADDR: int = id(b'')
EMPTY_TUPLE_ADDR: int = id(())

TYPE_ERROR_ADDR: int = id(TypeError)
ATTR_ERROR_ADDR: int = id(AttributeError)
VALUE_ERROR_ADDR: int = id(ValueError)
OVERFLOW_ERROR_ADDR: int = id(OverflowError)
INDEX_ERROR_ADDR: int = id(IndexError)
NAME_ERROR_ADDR: int = id(NameError)
RUNTIME_ERROR_ADDR: int = id(RuntimeError)
SYSTEM_ERROR_ADDR: int = id(SystemError)
UNBOUND_LOCAL_ERROR_ADDR: int = id(UnboundLocalError)
STOP_ITER_ADDR: int = id(StopIteration)
STOP_ASYNC_ITER_ADDR: int = id(StopAsyncIteration)

SLICE_TYPE_ADDR: int = _ROTE['slice_type_addr']
MAP_TYPE_ADDR: int = id(map)
FILTER_TYPE_ADDR: int = id(filter)
ZIP_TYPE_ADDR: int = id(zip)
ACCUMULATE_TYPE_ADDR: int = id(itertools.accumulate)
CHAIN_TYPE_ADDR: int = id(itertools.chain)
DEQUE_ITER_TYPE_ADDR: int = id(type(iter(collections.deque())))
ARRAY_TYPE_ADDR: int = id(array.array)
ARRAYITER_TYPE_ADDR: int = id(type(iter(array.array('i'))))
METHOD_WRAPPER_TYPE_ADDR: int = id(type(object().__repr__))
SRE_MATCH_TYPE_ADDR: int = id(re.Match)

BUILTIN_SUM_ADDR: int = id(builtins.sum)
BUILTIN_NEXT_ADDR: int = id(builtins.next)
LIST_SORT_ADDR: int = id(list.sort)
DICT_VALUES_ADDR: int = id(dict.values)
DICT_ITEMS_ADDR: int = id(dict.items)
FROZENDICT_VALUES_ADDR: int = id(frozendict.values)
FROZENDICT_ITEMS_ADDR: int = id(frozendict.items)
TUPLE_NEW_ADDR: int = id(tuple.__new__)
OBJECT_SETATTR_ADDR: int = id(object.__setattr__)
_OBJECT_CLASS_DESCR = object.__dict__['__class__']
OBJECT_CLASS_DESCR_ADDR: int = id(_OBJECT_CLASS_DESCR)

STR_STRIP_ADDR: int = id(str.strip)
STR_LSTRIP_ADDR: int = id(str.lstrip)
STR_RSTRIP_ADDR: int = id(str.rstrip)
STR_LOWER_ADDR: int = id(str.lower)
STR_UPPER_ADDR: int = id(str.upper)
STR_STARTSWITH_ADDR: int = id(str.startswith)
STR_ENDSWITH_ADDR: int = id(str.endswith)
STR_FIND_ADDR: int = id(str.find)
STR_SPLIT_ADDR: int = id(str.split)
STR_ISDIGIT_ADDR: int = id(str.isdigit)
STR_ISALPHA_ADDR: int = id(str.isalpha)
STR_ISALNUM_ADDR: int = id(str.isalnum)
STR_ISSPACE_ADDR: int = id(str.isspace)
BYTES_JOIN_ADDR: int = id(bytes.join)
INT_TO_BYTES_ADDR: int = id(int.to_bytes)

ARRAY_APPEND_METH: int = _probe_meth_o(array.array.append)
GEN_SEND_METH: int = _probe_gen_send_meth()


##
# Exported table for Vault relocation registration


RT_CONST_NAMES: tuple[str, ...] = (
    'ABSENT_KEY_CACHE_ADDR',
    'PLAIN_CLASS_CACHE_ADDR',
    'ABC_SUBMETA_CACHE_ADDR',
    'ABC_YES_ADDR',
    'ABC_NO_ADDR',
    'INST_YES_ADDR',
    'INST_NO_ADDR',
    'ABC_GEN_ADDR',
    'ABC_MUTEX_ADDR',
    'SMALL_INT_STRS_ITEMS_ADDR',
    'KW_KEY_ADDR',
    'KW_REV_ADDR',
    'KW_KEY_REV_ADDR',
    'ERR_MIN_EMPTY_ADDR',
    'ERR_MAX_EMPTY_ADDR',
    'ERR_LIST_MODIFIED_ADDR',
    'ERR_LEN_NEG_ADDR',
    'STR_CLASS_ADDR',
    'STR_GETATTR_ADDR',
    'STR_ORIGIN_ADDR',
    'STR_INSTANCECHECK_ADDR',
    'STR_SUBCLASSCHECK_ADDR',
    'STR_SEND_ADDR',
    'STR_KEYS_ADDR',
    'STR_TUPLE_NEW_ADDR',
    'STR_TUPLE_NEW_HASH',
    'SETSTATE_NAME_ADDR',
    'ERR_QUOTE_ADDR',
    'ERR_NOT_ITER_ADDR',
    'INIT_ERR_PREFIX_ADDR',
    'NOT_A_SET_SUFFIX_ADDR',
    'ERR_STORE_LOCALS_ADDR',
    'ERR_DEL_LOCALS_ADDR',
    'ERR_LIST_EXTEND_ADDR',
    'ERR_NOT_MAPPING_ADDR',
    'ERR_AITER_ADDR',
    'ERR_ANEXT_ADDR',
    'ERR_RAISE_CALL_PRE_ADDR',
    'ERR_RAISE_CALL_MID_ADDR',
    'EMPTY_STR_ADDR',
    'EMPTY_BYTES_ADDR',
    'EMPTY_TUPLE_ADDR',
    'TYPE_ERROR_ADDR',
    'ATTR_ERROR_ADDR',
    'VALUE_ERROR_ADDR',
    'OVERFLOW_ERROR_ADDR',
    'INDEX_ERROR_ADDR',
    'NAME_ERROR_ADDR',
    'RUNTIME_ERROR_ADDR',
    'SYSTEM_ERROR_ADDR',
    'UNBOUND_LOCAL_ERROR_ADDR',
    'STOP_ITER_ADDR',
    'STOP_ASYNC_ITER_ADDR',
    'SLICE_TYPE_ADDR',
    'MAP_TYPE_ADDR',
    'FILTER_TYPE_ADDR',
    'ZIP_TYPE_ADDR',
    'ACCUMULATE_TYPE_ADDR',
    'CHAIN_TYPE_ADDR',
    'DEQUE_ITER_TYPE_ADDR',
    'ARRAY_TYPE_ADDR',
    'ARRAYITER_TYPE_ADDR',
    'METHOD_WRAPPER_TYPE_ADDR',
    'SRE_MATCH_TYPE_ADDR',
    'BUILTIN_SUM_ADDR',
    'BUILTIN_NEXT_ADDR',
    'LIST_SORT_ADDR',
    'DICT_VALUES_ADDR',
    'DICT_ITEMS_ADDR',
    'FROZENDICT_VALUES_ADDR',
    'FROZENDICT_ITEMS_ADDR',
    'TUPLE_NEW_ADDR',
    'OBJECT_SETATTR_ADDR',
    'OBJECT_CLASS_DESCR_ADDR',
    'STR_STRIP_ADDR',
    'STR_LSTRIP_ADDR',
    'STR_RSTRIP_ADDR',
    'STR_LOWER_ADDR',
    'STR_UPPER_ADDR',
    'STR_STARTSWITH_ADDR',
    'STR_ENDSWITH_ADDR',
    'STR_FIND_ADDR',
    'STR_SPLIT_ADDR',
    'STR_ISDIGIT_ADDR',
    'STR_ISALPHA_ADDR',
    'STR_ISALNUM_ADDR',
    'STR_ISSPACE_ADDR',
    'BYTES_JOIN_ADDR',
    'INT_TO_BYTES_ADDR',
    'ARRAY_APPEND_METH',
    'GEN_SEND_METH',
)
