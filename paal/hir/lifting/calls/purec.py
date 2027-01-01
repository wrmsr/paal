"""
Declarative pure-C call classification (`PureCSpec` table), low-level builtin/C helper tables, and bound-method maps.

Replaces the 373-line `_pure_c_info` if-chain with an O(1) `frozendict[object, PureCSpec]` table plus a small
bound-C-method lookup table (`BOUND_PURE_C_SPECS`) for `re.Pattern` and `struct.Struct` instances.
"""
import abc
import array
import builtins
import collections
import contextvars
import ctypes as ct
import dataclasses as dc
import io
import math
import re
import struct
import types
import typing as ta

from ....cpy.layout import object_layout
from ...ir.ops import Call
from ...ir.ops import CallC
from ...ir.ops import Const
from ...ir.ops import CTarget
from ...ir.values import Value
from ...profiling.kinds.operand_types import Seen


##


_OBJ = object_layout()
_NONE_TYPE = type(None)

_cjson: ta.Any
try:
    import _json as _cjson
except ImportError:
    _cjson = None

_JSON_ENCODE_STR: tuple[object, ...] = tuple(
    fn for fn in (
        getattr(_cjson, 'encode_basestring_ascii', None),
        getattr(_cjson, 'encode_basestring', None),
    ) if fn is not None
)

_RE_PATTERN_MATCH: frozenset[object] = frozenset({
    re.Pattern.match,
    re.Pattern.search,
    re.Pattern.fullmatch,
})
_RE_PATTERN_MATCH_IDS: frozenset[int] = frozenset(id(x) for x in _RE_PATTERN_MATCH)

_ARRAY_PURE_TYPECODES: frozenset[str] = frozenset({
    'b',
    'B',
    'h',
    'H',
    'i',
    'I',
    'l',
    'L',
    'q',
    'Q',
    'f',
    'd',
})

_PURE_C_ENCODINGS: frozenset[str] = frozenset({
    'utf-8',
    'utf8',
    'ascii',
    'latin-1',
    'latin1',
    'iso-8859-1',
    'iso8859-1',
})

_PURE_C_ERRORS: frozenset[str] = frozenset({
    'strict',
    'ignore',
    'replace',
    'surrogateescape',
    'xmlcharrefreplace',
    'backslashreplace',
    'namereplace',
    'surrogatepass',
})

_STRUCT_PACK_ARG_TYPES: tuple[type, ...] = (
    int,
    float,
    bool,
    bytes,
    bytearray,
)

_INT_OR_NONE: tuple[type, ...] = (int, _NONE_TYPE)
_INT_OR_FLOAT: tuple[type, ...] = (int, float)
_BYTES_OR_BA: tuple[type, ...] = (bytes, bytearray)
_STR_OR_BYTES: tuple[type, ...] = (str, bytes)


def _word(addr: int) -> int:
    return ct.c_void_p.from_address(addr).value or 0


def _is_pure_array_typecode(obj: object) -> bool:
    return type(obj) is str and obj in _ARRAY_PURE_TYPECODES


def _is_pure_encoding(obj: object) -> bool:
    return type(obj) is str and obj.lower().replace('_', '-') in _PURE_C_ENCODINGS


def _is_utf8_encoding(obj: object) -> bool:
    return type(obj) is str and obj.lower().replace('_', '-') in ('utf-8', 'utf8')


def _is_pure_errors(obj: object) -> bool:
    return type(obj) is str and obj in _PURE_C_ERRORS


##
# Declarative PureCSpec table


@dc.dataclass(frozen=True, slots=True)
class PureCSpec:
    """
    Contract for a C callable proven to execute pure C with zero Python callbacks, zero frame inspection,
    and zero `__del__` execution when its arity and argument type requirements hold.
    """

    min_args: int = 0
    max_args: int | None = 0
    mutates: bool = False
    ret_type: type | None = None
    arg_reqs: tuple[tuple[type, ...], ...] = ()
    vararg_req: tuple[type, ...] | None = None
    check_const_arg0: ta.Callable[[object], bool] | None = None
    check_const_arg0_n2: ta.Callable[[object], bool] | None = None
    check_const_arg1: ta.Callable[[object], bool] | None = None


def _build_pure_c_specs() -> ta.Mapping[object, PureCSpec]:
    specs: dict[object, PureCSpec] = {
        array.array: PureCSpec(
            min_args=1,
            max_args=2,
            ret_type=array.array,
            arg_reqs=((), (array.array, bytes, bytearray)),
            check_const_arg0=_is_pure_array_typecode,
        ),
        bytes: PureCSpec(min_args=1, max_args=1, ret_type=bytes, arg_reqs=((int, bytes, bytearray),)),
        bytearray: PureCSpec(min_args=1, max_args=1, ret_type=bytearray, arg_reqs=((int, bytes, bytearray),)),
        range: PureCSpec(min_args=1, max_args=3, ret_type=range, vararg_req=(int,)),
        builtins.id: PureCSpec(min_args=1, max_args=1, ret_type=int),
        builtins.callable: PureCSpec(min_args=1, max_args=1, ret_type=bool),
        builtins.hash: PureCSpec(
            min_args=1,
            max_args=1,
            ret_type=int,
            arg_reqs=((int, float, str, bytes, bool, _NONE_TYPE),),
        ),
        abc.get_cache_token: PureCSpec(min_args=0, max_args=0, ret_type=int),
        io.StringIO.write: PureCSpec(min_args=1, max_args=1, mutates=True, ret_type=int),
        io.StringIO.getvalue: PureCSpec(min_args=0, max_args=0, ret_type=str),
        io.BytesIO.getvalue: PureCSpec(min_args=0, max_args=0, ret_type=bytes),
        io.BytesIO.read: PureCSpec(min_args=0, max_args=1, mutates=True, ret_type=bytes, arg_reqs=(_INT_OR_NONE,)),
        io.BytesIO.tell: PureCSpec(min_args=0, max_args=0, ret_type=int),
        io.BytesIO.seek: PureCSpec(min_args=1, max_args=2, mutates=True, ret_type=int, vararg_req=(int,)),
        io.BytesIO.write: PureCSpec(min_args=1, max_args=1, mutates=True, ret_type=int, arg_reqs=(_BYTES_OR_BA,)),
        list.append: PureCSpec(min_args=1, max_args=1, mutates=True, ret_type=_NONE_TYPE),
        list.pop: PureCSpec(min_args=0, max_args=1, mutates=True, ret_type=None, arg_reqs=((int,),)),
        list.reverse: PureCSpec(min_args=0, max_args=0, mutates=True, ret_type=_NONE_TYPE),
        list.copy: PureCSpec(min_args=0, max_args=0, ret_type=list),
        bytearray.copy: PureCSpec(min_args=0, max_args=0, ret_type=bytearray),
        bytearray.clear: PureCSpec(min_args=0, max_args=0, mutates=True, ret_type=_NONE_TYPE),
        bytearray.append: PureCSpec(min_args=1, max_args=1, mutates=True, ret_type=_NONE_TYPE, arg_reqs=((int,),)),
        bytearray.extend: PureCSpec(
            min_args=1,
            max_args=1,
            mutates=True,
            ret_type=_NONE_TYPE,
            arg_reqs=(_BYTES_OR_BA,),
        ),
        str.encode: PureCSpec(
            min_args=0,
            max_args=2,
            ret_type=bytes,
            arg_reqs=((), (str,)),
            check_const_arg0=_is_pure_encoding,
            check_const_arg1=_is_pure_errors,
        ),
        bytes.decode: PureCSpec(
            min_args=0,
            max_args=2,
            ret_type=str,
            arg_reqs=((), (str,)),
            check_const_arg0=_is_pure_encoding,
            check_const_arg0_n2=_is_utf8_encoding,
        ),
        bytes.translate: PureCSpec(
            min_args=1,
            max_args=2,
            ret_type=bytes,
            arg_reqs=((bytes, _NONE_TYPE), (bytes,)),
        ),
        memoryview.tobytes: PureCSpec(min_args=0, max_args=0, ret_type=bytes),
        set.copy: PureCSpec(min_args=0, max_args=0, ret_type=set),
        collections.deque.pop: PureCSpec(min_args=0, max_args=0, mutates=True, ret_type=None),
        collections.deque.popleft: PureCSpec(min_args=0, max_args=0, mutates=True, ret_type=None),
        dict.keys: PureCSpec(min_args=0, max_args=0, ret_type=None),
        dict.values: PureCSpec(min_args=0, max_args=0, ret_type=None),
        dict.items: PureCSpec(min_args=0, max_args=0, ret_type=None),
        dict.copy: PureCSpec(min_args=0, max_args=0, ret_type=dict),
        frozendict.keys: PureCSpec(min_args=0, max_args=0, ret_type=None),
        frozendict.values: PureCSpec(min_args=0, max_args=0, ret_type=None),
        frozendict.items: PureCSpec(min_args=0, max_args=0, ret_type=None),
        frozendict.copy: PureCSpec(min_args=0, max_args=0, ret_type=frozendict),
        str.replace: PureCSpec(min_args=2, max_args=3, ret_type=str, arg_reqs=((), (), (int,))),
        str.join: PureCSpec(min_args=1, max_args=1, ret_type=str, arg_reqs=((list, tuple),)),
        int.to_bytes: PureCSpec(min_args=1, max_args=1, ret_type=bytes, arg_reqs=((int,),)),
        re.Match.group: PureCSpec(min_args=0, max_args=None, ret_type=None, vararg_req=(int, str)),
        re.Match.groups: PureCSpec(min_args=0, max_args=1, ret_type=tuple),
        re.Match.groupdict: PureCSpec(min_args=0, max_args=1, ret_type=dict),
        struct.calcsize: PureCSpec(min_args=1, max_args=1, ret_type=int, arg_reqs=(_STR_OR_BYTES,)),
        struct.pack: PureCSpec(
            min_args=1,
            max_args=None,
            ret_type=bytes,
            arg_reqs=(_STR_OR_BYTES,),
            vararg_req=_STRUCT_PACK_ARG_TYPES,
        ),
        struct.pack_into: PureCSpec(
            min_args=3,
            max_args=None,
            mutates=True,
            ret_type=_NONE_TYPE,
            arg_reqs=(_STR_OR_BYTES, (bytearray,), (int,)),
            vararg_req=_STRUCT_PACK_ARG_TYPES,
        ),
        struct.unpack: PureCSpec(min_args=2, max_args=2, ret_type=tuple, arg_reqs=(_STR_OR_BYTES, _BYTES_OR_BA)),
        struct.unpack_from: PureCSpec(
            min_args=2,
            max_args=3,
            ret_type=tuple,
            arg_reqs=(_STR_OR_BYTES, _BYTES_OR_BA, (int,)),
        ),
        struct.Struct.pack: PureCSpec(min_args=0, max_args=None, ret_type=bytes, vararg_req=_STRUCT_PACK_ARG_TYPES),
        struct.Struct.pack_into: PureCSpec(
            min_args=2,
            max_args=None,
            mutates=True,
            ret_type=_NONE_TYPE,
            arg_reqs=((bytearray,), (int,)),
            vararg_req=_STRUCT_PACK_ARG_TYPES,
        ),
        struct.Struct.unpack: PureCSpec(min_args=1, max_args=1, ret_type=tuple, arg_reqs=(_BYTES_OR_BA,)),
        struct.Struct.unpack_from: PureCSpec(
            min_args=1,
            max_args=2,
            ret_type=tuple,
            arg_reqs=(_BYTES_OR_BA, (int,)),
        ),
        math.frexp: PureCSpec(min_args=1, max_args=1, ret_type=tuple, arg_reqs=(_INT_OR_FLOAT,)),
        math.gcd: PureCSpec(min_args=0, max_args=None, ret_type=int, vararg_req=(int,)),
        list.insert: PureCSpec(min_args=2, max_args=2, mutates=True, ret_type=_NONE_TYPE, arg_reqs=((int,), ())),
        io.BytesIO.getbuffer: PureCSpec(min_args=0, max_args=0, ret_type=memoryview),
        contextvars.ContextVar.get: PureCSpec(min_args=0, max_args=1, ret_type=None),
    }

    def _add(objs: ta.Iterable[object], spec: PureCSpec) -> None:
        for obj in objs:
            specs[obj] = spec

    _add(_JSON_ENCODE_STR, PureCSpec(min_args=1, max_args=1, ret_type=str))
    _add((str.lower, str.upper), PureCSpec(min_args=0, max_args=0, ret_type=str))
    _add(
        (str.isalpha, str.isdigit, str.isalnum, str.isspace, str.islower, str.isupper, str.isascii),
        PureCSpec(min_args=0, max_args=0, ret_type=bool),
    )
    _add((bytes.lower, bytes.upper), PureCSpec(min_args=0, max_args=0, ret_type=bytes))
    _add((str.strip, str.lstrip, str.rstrip), PureCSpec(min_args=0, max_args=1, ret_type=str))
    _add(
        (str.startswith, str.endswith),
        PureCSpec(min_args=1, max_args=3, ret_type=bool, arg_reqs=((), _INT_OR_NONE, _INT_OR_NONE)),
    )
    _add(
        (str.find, str.rfind, str.index, str.rindex, str.count),
        PureCSpec(min_args=1, max_args=3, ret_type=int, arg_reqs=((), _INT_OR_NONE, _INT_OR_NONE)),
    )
    _add((str.split, str.rsplit), PureCSpec(min_args=0, max_args=2, ret_type=list, arg_reqs=((), (int,))))
    _add((str.removeprefix, str.removesuffix), PureCSpec(min_args=1, max_args=1, ret_type=str))
    _add((str.partition, str.rpartition), PureCSpec(min_args=1, max_args=1, ret_type=tuple))
    _add(
        (bytes.strip, bytes.lstrip, bytes.rstrip),
        PureCSpec(min_args=0, max_args=1, ret_type=bytes, arg_reqs=((bytes, _NONE_TYPE),)),
    )
    _add(
        (bytes.startswith, bytes.endswith),
        PureCSpec(min_args=1, max_args=3, ret_type=bool, arg_reqs=((bytes,), _INT_OR_NONE, _INT_OR_NONE)),
    )
    _add(
        (bytes.find, bytes.rfind, bytes.count),
        PureCSpec(min_args=1, max_args=3, ret_type=int, arg_reqs=((bytes, int), _INT_OR_NONE, _INT_OR_NONE)),
    )
    _add(
        (bytearray.startswith, bytearray.endswith),
        PureCSpec(min_args=1, max_args=3, ret_type=bool, arg_reqs=(_BYTES_OR_BA, _INT_OR_NONE, _INT_OR_NONE)),
    )
    _add(
        (bytearray.find, bytearray.rfind, bytearray.index, bytearray.rindex, bytearray.count),
        PureCSpec(
            min_args=1,
            max_args=3,
            ret_type=int,
            arg_reqs=((bytes, bytearray, int), _INT_OR_NONE, _INT_OR_NONE),
        ),
    )
    # Note: `re.Pattern.{match,search,fullmatch}` are intentionally excluded from `PURE_C_SPECS` because `_sre`
    # calls `PyErr_CheckSignals()` every 4096 steps, which can run arbitrary Python signal handlers.
    _add((re.Match.start, re.Match.end), PureCSpec(min_args=0, max_args=1, ret_type=int, arg_reqs=((int,),)))
    specs[re.Match.span] = PureCSpec(min_args=0, max_args=1, ret_type=tuple, arg_reqs=((int,),))
    _add(
        (math.fabs, math.sqrt, math.log, math.log2, math.log10, math.exp, math.sin, math.cos, math.tan),
        PureCSpec(min_args=1, max_args=1, ret_type=float, arg_reqs=(_INT_OR_FLOAT,)),
    )
    _add(
        (math.isnan, math.isinf, math.isfinite),
        PureCSpec(min_args=1, max_args=1, ret_type=bool, arg_reqs=(_INT_OR_FLOAT,)),
    )
    _add(
        (math.floor, math.ceil, math.trunc),
        PureCSpec(min_args=1, max_args=1, ret_type=int, arg_reqs=(_INT_OR_FLOAT,)),
    )
    _add(
        (math.atan2, math.hypot, math.copysign, math.ldexp),
        PureCSpec(min_args=2, max_args=2, ret_type=float, arg_reqs=(_INT_OR_FLOAT, _INT_OR_FLOAT)),
    )

    return frozendict(specs)


PURE_C_SPECS: ta.Mapping[object, PureCSpec] = _build_pure_c_specs()
_PURE_C_SPECS_BY_ID: ta.Mapping[int, PureCSpec] = frozendict({id(k): v for k, v in PURE_C_SPECS.items()})

BOUND_PURE_C_SPECS: ta.Mapping[tuple[type, str], PureCSpec] = frozendict({
    (struct.Struct, 'pack'): PURE_C_SPECS[struct.Struct.pack],
    (struct.Struct, 'pack_into'): PURE_C_SPECS[struct.Struct.pack_into],
    (struct.Struct, 'unpack'): PURE_C_SPECS[struct.Struct.unpack],
    (struct.Struct, 'unpack_from'): PURE_C_SPECS[struct.Struct.unpack_from],
})


def _check_arg_reqs(
        arg_types: tuple[type | None, ...],
        reqs: ta.Sequence[tuple[int, tuple[type, ...]]],
        *,
        allow_guards: bool,
        observed_args: tuple[Seen | None, ...],
) -> tuple[tuple[int, tuple[type, ...]], ...] | None:
    guards: list[tuple[int, tuple[type, ...]]] = []
    for idx, allowed in reqs:
        t = arg_types[idx]
        if type(t) is type and t in allowed:
            continue
        if t is None and allow_guards:
            obs = observed_args[idx] if idx < len(observed_args) else None
            if obs is not None:
                if obs.types == 1 and obs.cls is not None and not (type(obs.cls) is type and obs.cls in allowed):
                    return None
                if obs.types >= 2:
                    if obs.number:
                        if not (int in allowed and float in allowed):
                            return None
                    elif len(allowed) == 1:
                        return None
            guards.append((idx, allowed))
        else:
            return None
    return tuple(guards)


def pure_c_info(
        obj: object,
        arg_types: tuple[type | None, ...],
        *,
        arg_vals: tuple[Value, ...] = (),
        allow_guards: bool = True,
        observed_args: tuple[Seen | None, ...] = (),
        specs: ta.Mapping[object, PureCSpec] = PURE_C_SPECS,
        bound_specs: ta.Mapping[tuple[type, str], PureCSpec] = BOUND_PURE_C_SPECS,
) -> tuple[bool, type | None, tuple[tuple[int, tuple[type, ...]], ...]] | None:
    """
    If calling `obj` (a `CTarget`) with arguments of exact types `arg_types` is strictly proven to execute pure C
    with zero Python callbacks, zero frame inspection, and zero `__del__` execution, return
    `(mutates, ret_type, arg_guards)`. Otherwise return `None`.
    """

    if specs is PURE_C_SPECS:
        spec = _PURE_C_SPECS_BY_ID.get(id(obj))
    else:
        spec = next((v for k, v in specs.items() if k is obj), None)
    if spec is None and (type(obj) is types.BuiltinFunctionType or id(type(obj)) == _OBJ.cmethod_type_addr):
        self_t = type(getattr(obj, '__self__', None))
        bname = getattr(obj, '__name__', None)
        if type(self_t) is type and isinstance(bname, str):
            spec = bound_specs.get((self_t, bname))
    if spec is None:
        return None

    n = len(arg_types)
    if n < spec.min_args or (spec.max_args is not None and n > spec.max_args):
        return None

    if spec.check_const_arg0 is not None and n >= 1:
        if not (arg_vals and isinstance(arg_vals[0], Const) and spec.check_const_arg0(arg_vals[0].obj)):
            return None

    if spec.check_const_arg0_n2 is not None and n == 2:
        if not (
            allow_guards and
            arg_vals and
            isinstance(arg_vals[0], Const) and
            spec.check_const_arg0_n2(arg_vals[0].obj)
        ):
            return None

    if spec.check_const_arg1 is not None and n >= 2:
        if not (len(arg_vals) >= 2 and isinstance(arg_vals[1], Const) and spec.check_const_arg1(arg_vals[1].obj)):
            return None

    reqs: list[tuple[int, tuple[type, ...]]] = []
    n_fixed = len(spec.arg_reqs)
    for i in range(n):
        if i < n_fixed:
            allowed = spec.arg_reqs[i]
            if allowed:
                reqs.append((i, allowed))
        elif spec.vararg_req is not None:
            reqs.append((i, spec.vararg_req))

    if not reqs:
        return (spec.mutates, spec.ret_type, ())

    guards = _check_arg_reqs(arg_types, reqs, allow_guards=allow_guards, observed_args=observed_args)
    if guards is None:
        return None
    return (spec.mutates, spec.ret_type, guards)


##
# Low-level helper tables and bound C method table


LL_BUILTIN_TYPES: ta.Mapping[str, type | None] = frozendict({
    'all': bool,
    'any': bool,
    'list1': list,
    'tuple1': tuple,
    'set1': set,
    'sorted1': list,
    'sorted_key': list,
    'sorted_rev': list,
    'sorted_kr': list,
    'sorted_rk': list,
    'list_sort': _NONE_TYPE,
    'list_sort_key': _NONE_TYPE,
    'list_sort_rev': _NONE_TYPE,
    'list_sort_kr': _NONE_TYPE,
    'list_sort_rk': _NONE_TYPE,
    'list_clear': _NONE_TYPE,
})

PURE_C_LL_HELPERS: ta.Mapping[tuple[object, int], str] = frozendict({
    (array.array, 1): 'll_type_call1',
    (array.array, 2): 'll_type_call2',
    (bytes, 1): 'll_type_call1',
    (bytearray, 1): 'll_type_call1',
    (range, 1): 'll_type_call1',
    (range, 2): 'll_type_call2',
    (range, 3): 'll_type_call3',
    (str.strip, 0): 'll_str_strip0',
    (str.lstrip, 0): 'll_str_lstrip0',
    (str.rstrip, 0): 'll_str_rstrip0',
    (str.lower, 0): 'll_str_lower',
    (str.upper, 0): 'll_str_upper',
    (str.startswith, 1): 'll_str_startswith1',
    (str.endswith, 1): 'll_str_endswith1',
    (str.join, 1): 'll_str_join',
    (str.isdigit, 0): 'll_str_isdigit',
    (str.isalpha, 0): 'll_str_isalpha',
    (str.isalnum, 0): 'll_str_isalnum',
    (str.isspace, 0): 'll_str_isspace',
    (str.find, 1): 'll_str_find1',
    (str.find, 2): 'll_str_find2',
    (str.split, 1): 'll_str_split1',
    (int.to_bytes, 1): 'll_int_to_bytes1',
    (dict.copy, 0): 'll_dict_copy',
    (bytes.decode, 2): 'll_bytes_decode_utf8_2',
})

_PURE_C_LL_HELPERS_BY_ID: ta.Mapping[tuple[int, int], str] = frozendict({
    (id(k), n): v for (k, n), v in PURE_C_LL_HELPERS.items()
})

NONPURE_C_LL_HELPERS: ta.Mapping[tuple[object, int], str] = frozendict({
    (str.join, 1): 'll_str_join_ts',
    (bytes.join, 1): 'll_bytes_join_ts',
    (types.CoroutineType.send, 1): 'll_gen_send',
    (types.GeneratorType.send, 1): 'll_gen_send',
})
_NONPURE_C_LL_HELPERS_BY_ID: ta.Mapping[tuple[int, int], str] = frozendict({
    (id(k), n): v for (k, n), v in NONPURE_C_LL_HELPERS.items()
})


def pure_c_ll_helper(obj: object, nargs: int) -> str | None:
    return _PURE_C_LL_HELPERS_BY_ID.get((id(obj), nargs))


def nonpure_c_ll_helper(obj: object, nargs: int) -> str | None:
    return _NONPURE_C_LL_HELPERS_BY_ID.get((id(obj), nargs))


_LL_BUILTIN_1: ta.Mapping[object, str] = frozendict({
    builtins.all: 'all',
    builtins.any: 'any',
    builtins.sum: 'sum1',
    builtins.min: 'min1',
    builtins.max: 'max1',
    builtins.sorted: 'sorted1',
    builtins.set: 'set1',
    builtins.next: 'next1',
})
_LL_BUILTIN_1_BY_ID: ta.Mapping[int, str] = frozendict({id(k): v for k, v in _LL_BUILTIN_1.items()})

_LL_KW_BUILTINS: ta.Mapping[tuple[object, bool, int, tuple[str, ...]], str] = frozendict({
    (builtins.min, False, 2, ('key',)): 'min_key',
    (builtins.max, False, 2, ('key',)): 'max_key',
    (builtins.sorted, False, 2, ('key',)): 'sorted_key',
    (builtins.sorted, False, 2, ('reverse',)): 'sorted_rev',
    (builtins.sorted, False, 3, ('key', 'reverse')): 'sorted_kr',
    (builtins.sorted, False, 3, ('reverse', 'key')): 'sorted_rk',
    (list.sort, True, 1, ('key',)): 'list_sort_key',
    (list.sort, True, 1, ('reverse',)): 'list_sort_rev',
    (list.sort, True, 2, ('key', 'reverse')): 'list_sort_kr',
    (list.sort, True, 2, ('reverse', 'key')): 'list_sort_rk',
})
_LL_KW_BUILTINS_BY_ID: ta.Mapping[tuple[int, bool, int, tuple[str, ...]], str] = frozendict({
    (id(k), hs, n, kw): v for (k, hs, n, kw), v in _LL_KW_BUILTINS.items()
})


def ll_builtin_kind(obj: object, nargs: int, arg0: Value | None) -> str | None:
    if nargs == 1:
        kind = _LL_BUILTIN_1_BY_ID.get(id(obj))
        if kind is not None:
            return kind
        if obj is builtins.list or obj is builtins.tuple:
            # Keep `list(map(f, xs))` / `tuple(map(f, xs))` as plain Call for `EscapeAnalysis._fuse_map_ctor`.
            if (
                type(arg0) is Call and
                not arg0.kw and
                arg0.instr.oparg == 2 and
                isinstance(arg0.args[0], Const) and
                arg0.args[0].obj is map
            ):
                return None
            return 'list1' if obj is builtins.list else 'tuple1'
        return None
    if nargs == 2:
        if obj is builtins.sum:
            return 'sum2'
        if obj is builtins.next:
            return 'next2'
    return None


def ll_kw_builtin_kind(obj: object, has_self: bool, nargs: int, kwnames: object) -> str | None:
    if type(kwnames) is not tuple:
        return None
    try:
        return _LL_KW_BUILTINS_BY_ID.get((id(obj), has_self, nargs, kwnames))
    except TypeError:
        return None


def _build_pure_bound_ml_map() -> ta.Mapping[int, tuple[object, CTarget]]:
    descrs: tuple[object, ...] = (
        io.BytesIO.read,
        io.BytesIO.write,
        io.BytesIO.tell,
        io.BytesIO.seek,
        io.BytesIO.getvalue,
        io.StringIO.write,
        io.StringIO.getvalue,
        list.append,
        list.pop,
        list.copy,
        list.reverse,
        bytearray.append,
        bytearray.extend,
        bytearray.copy,
        bytearray.clear,
        bytearray.count,
        bytearray.find,
        bytearray.rfind,
        bytearray.index,
        bytearray.rindex,
        bytearray.startswith,
        bytearray.endswith,
        re.Match.start,
        re.Match.end,
        re.Match.span,
        re.Match.groups,
        re.Match.groupdict,
        struct.Struct.pack,
        struct.Struct.pack_into,
        struct.Struct.unpack,
        struct.Struct.unpack_from,
        str.encode,
        bytes.decode,
        bytes.translate,
        memoryview.tobytes,
        dict.keys,
        dict.values,
        dict.items,
        dict.copy,
        set.copy,
        collections.deque.pop,
        collections.deque.popleft,
    )

    out: dict[int, tuple[object, CTarget]] = {}
    for d in descrs:
        if type(d) is not types.MethodDescriptorType:
            continue
        ml = _word(id(d) + _OBJ.method_descr_method_offset)
        if not ml:
            continue
        flags = ct.c_int.from_address(ml + _OBJ.methoddef_flags_offset).value
        meth = _word(ml + _OBJ.methoddef_meth_offset)
        cls_addr = id(d.__objclass__)
        fast = flags in (_OBJ.meth_fastcall, _OBJ.meth_fastcall | _OBJ.meth_keywords)
        meth_fast = flags == (_OBJ.meth_method | _OBJ.meth_fastcall | _OBJ.meth_keywords)
        if fast or meth_fast or flags in (_OBJ.meth_o, _OBJ.meth_noargs):
            out[ml] = (d, CTarget(meth, flags, None, cls_addr if meth_fast else 0))

    return frozendict(out)


PURE_BOUND_ML_MAP: ta.Mapping[int, tuple[object, CTarget]] = _build_pure_bound_ml_map()


def is_truthy_or_none(v: Value) -> bool:
    """True when `v` is proven to be either `None` or an always-truthy builtin object (e.g. `re.Match`)."""

    if isinstance(v, CallC):
        if id(v.bound_descr) in _RE_PATTERN_MATCH_IDS:
            return True
        if v.args and isinstance(v.args[0], Const) and id(v.args[0].obj) in _RE_PATTERN_MATCH_IDS:
            return True
    return False
