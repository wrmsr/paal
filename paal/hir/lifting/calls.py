"""
Calls as instructions of the graph.

A builtin called by its own name whose answer is a load and a comparison - `type(x)`, `isinstance(x, C)` - is no call
at all: the callable is known to be the builtin, a constant on the stack, which is what a global read of a
definition leaves there behind its guard.

Every other CALL is a call the code makes itself (ops.Call and its kinds), by the site's plan (paal.sites.calls):
one known function entered through its code's runtime state, a C function called directly, a builtin whose work is
one step - or, with no plan, the runtime's general call. What the graph knows of the callable is used: a constant
callable is not asked what it is.
"""
import abc
import array
import bisect
import builtins
import collections
import ctypes as ct
import io
import math
import opcode
import re
import struct
import sys
import types
import typing as ta
import weakref

from ... import _rt
from ...bytecode.codeattrs import code_bytes
from ...bytecode.codeattrs import has_cellvars
from ...bytecode.codeattrs import has_freevars
from ...bytecode.decoding import DecodedInstr
from ...cpy.layout import lru_cache_layout
from ...cpy.layout import object_layout
from ...sites.caches import BuiltinCall
from ...sites.caches import KnownCall
from ...sites.calls import _abc_shortcut
from ...utils import dataclasses as dc
from ..ir.ops import MEMBER_FLOAT_KINDS
from ..ir.ops import MEMBER_INT_KINDS
from ..ir.ops import MEMBER_LOAD_LEAVES
from ..ir.ops import MEMBER_STORE_LEAVES
from ..ir.ops import UNBOXED_RET_INT
from ..ir.ops import AbcToken
from ..ir.ops import AllocInstance
from ..ir.ops import ArrayAppendInt
from ..ir.ops import ArrayPopInt
from ..ir.ops import BisectInt
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoolToInt
from ..ir.ops import BoxBool
from ..ir.ops import BoxInt
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildEmptySet
from ..ir.ops import BuildList
from ..ir.ops import BytesToInt
from ..ir.ops import Call
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallKnown
from ..ir.ops import CallLruCache
from ..ir.ops import CallRecord
from ..ir.ops import CheckBreaker
from ..ir.ops import Chr
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import CTarget
from ..ir.ops import DeleteField
from ..ir.ops import DictGet
from ..ir.ops import DictLookupTuple2
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import FloatAbs
from ..ir.ops import FloatBinary
from ..ir.ops import FloatSqrt
from ..ir.ops import FloatToInt
from ..ir.ops import FloatTrig
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardIs
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntBitCount
from ..ir.ops import IntBitLength
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IntToStr
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsNone
from ..ir.ops import IsSubclass
from ..ir.ops import IsSubclassKnown
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadTupleItem
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Ord
from ..ir.ops import ReadGlobal
from ..ir.ops import ResolveMethod
from ..ir.ops import SetAdd
from ..ir.ops import SetDiscard
from ..ir.ops import SetIsDisjoint
from ..ir.ops import StoreField
from ..ir.ops import StoreMember
from ..ir.ops import StructCheckOffset
from ..ir.ops import StructPack
from ..ir.ops import StructPackInto
from ..ir.ops import StructUnpackByteArray
from ..ir.ops import StructUnpackBytes
from ..ir.ops import Truth
from ..ir.ops import TypeOf
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualTuple
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.ops import is_s59_int
from ..ir.ops import unpack_unboxed_sig
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.structs import parse_struct_format
from ..ir.values import Value
from ..profiling.kinds.callees import Callee
from ..profiling.kinds.callees import Callees
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.operand_types import Seen
from ..profiling.profile import EmptyProfile
from .attributes import can_unbox_for_member
from .attributes import unbox_for_member
from .builtins import TRUTHS
from .builtins import is_pure_key_cls
from .builtins import is_pure_or_tuple_key_cls
from .plans import CallPlans
from .plans import plan_delete_via_object
from .plans import plan_dunder_method
from .plans import plan_member_store
from .rules import Lifting
from .tracking import IMMUTABLE_TYPES
from .tracking import NUMBERS
from .tracking import SAFE
from .tracking import Entry
from .tracking import TypeFact
from .tracking import fixed_type
from .tracking import may_be_null


##


_OBJ = object_layout()

_GETATTR_ML = ct.c_void_p.from_address(id(builtins.getattr) + _OBJ.cfunction_ml_offset).value or 0

_INT_FROM_BYTES_REF = int.from_bytes
_INT_FROM_BYTES_ML = ct.c_void_p.from_address(id(_INT_FROM_BYTES_REF) + _OBJ.cfunction_ml_offset).value or 0

# the builtin plans this engine makes an instruction of (`isinstance` and `type(x)` have typed forms above; where
# those do not apply the call stays as it is)
BUILTIN_KINDS = frozenset({'len', 'bool1', 'weakref_new', 'weakref_call', 'object_init'})

# instructions whose value is never the NULL a self slot holds when there is no self
_NEVER_NULL = (
    Const,
    LoadLocal,
    LoadField,
    LoadTupleItem,
    Dup,
    MaterializeLocal,
    ReadGlobal,
    TypeOf,
    Call,
)

# the C calling conventions called directly, and the argument count each takes (None: any, up to the vector's size)
_C_ARGS_MAX = 8


def _word(addr: int) -> int:
    return ct.c_void_p.from_address(addr).value or 0


def _plain_classes(asked: object) -> bool:
    """Whether `asked` is a class whose metaclass is `type`, or a tuple of nothing but such."""

    if type(asked) is tuple:
        return bool(asked) and all(type(item) is type for item in asked)
    return type(asked) is type


def _exact_plain_types(asked: object) -> tuple[type, ...]:
    if type(asked) is type:
        return (asked,)
    if type(asked) is tuple and 1 <= len(asked) <= 6 and all(type(item) is type for item in asked):
        return asked
    return ()


def _abc_or_sga_kind(asked: object) -> tuple[str, type] | None:
    if not _rt.abc_counter_addr():
        return None
    if type(asked) is abc.ABCMeta:
        return ('abc', ta.cast(type, asked))
    sga = getattr(ta, '_SpecialGenericAlias', None)
    if sga is not None and type(asked) is sga:
        origin = getattr(asked, '__origin__', None)
        if type(origin) is abc.ABCMeta:
            return ('sga_abc', ta.cast(type, origin))

    return None


# built-in container types whose length is one load (or a pure C call for deque)
_LENGTHS: frozenset[type] = frozenset({
    list,
    tuple,
    str,
    bytes,
    bytearray,
    dict,
    frozendict,
    set,
    frozenset,
    array.array,
    collections.deque,
})

_cjson: ta.Any
try:
    import _json as _cjson
except ImportError:
    _cjson = None

_JSON_ENCODE_STR: frozenset[object] = frozenset(
    fn for fn in (
        getattr(_cjson, 'encode_basestring_ascii', None),
        getattr(_cjson, 'encode_basestring', None),
    ) if fn is not None
)

_STR_ZERO_ARG: frozenset[object] = frozenset({
    str.lower,
    str.upper,
    str.isalpha,
    str.isdigit,
    str.isalnum,
    str.isspace,
    str.islower,
    str.isupper,
    str.isascii,
})

_STR_STRIP: frozenset[object] = frozenset({
    str.strip,
    str.lstrip,
    str.rstrip,
})

_STR_SEARCH: frozenset[object] = frozenset({
    str.startswith,
    str.endswith,
    str.find,
    str.rfind,
    str.index,
    str.rindex,
    str.count,
})

_STR_SPLIT: frozenset[object] = frozenset({
    str.split,
    str.rsplit,
})

_STR_ONE_STR: frozenset[object] = frozenset({
    str.removeprefix,
    str.removesuffix,
    str.partition,
    str.rpartition,
})

_BYTES_ZERO_ARG: frozenset[object] = frozenset({
    bytes.lower,
    bytes.upper,
})

_BYTES_STRIP: frozenset[object] = frozenset({
    bytes.strip,
    bytes.lstrip,
    bytes.rstrip,
})

_BYTES_SEARCH: frozenset[object] = frozenset({
    bytes.startswith,
    bytes.endswith,
    bytes.find,
    bytes.rfind,
    bytes.count,
})

_BYTEARRAY_BOOL_SEARCH: frozenset[object] = frozenset({
    bytearray.startswith,
    bytearray.endswith,
})

_BYTEARRAY_INT_SEARCH: frozenset[object] = frozenset({
    bytearray.find,
    bytearray.rfind,
    bytearray.index,
    bytearray.rindex,
    bytearray.count,
})

_BYTEARRAY_SEARCH: frozenset[object] = (
    _BYTEARRAY_BOOL_SEARCH |
    _BYTEARRAY_INT_SEARCH
)

_STRUCT_PACK_ARG_TYPES: frozenset[type] = frozenset({
    int,
    float,
    bool,
    bytes,
    bytearray,
})

_MATH_PURE_1_FLOAT: frozenset[object] = frozenset({
    math.fabs,
    math.sqrt,
    math.log,
    math.log2,
    math.log10,
    math.exp,
    math.sin,
    math.cos,
    math.tan,
})

_MATH_PURE_1_BOOL: frozenset[object] = frozenset({
    math.isnan,
    math.isinf,
    math.isfinite,
})

_MATH_PURE_1_INT: frozenset[object] = frozenset({
    math.floor,
    math.ceil,
    math.trunc,
})

_MATH_PURE_2_FLOAT: frozenset[object] = frozenset({
    math.atan2,
    math.hypot,
    math.copysign,
    math.ldexp,
})

_DICT_ZERO_ARG: frozenset[object] = frozenset({
    dict.keys,
    dict.values,
    dict.items,
    dict.copy,
    frozendict.keys,
    frozendict.values,
    frozendict.items,
    frozendict.copy,
})

_RE_PATTERN_MATCH: frozenset[object] = frozenset({
    re.Pattern.match,
    re.Pattern.search,
    re.Pattern.fullmatch,
})

_RE_MATCH_POS: frozenset[object] = frozenset({
    re.Match.end,
    re.Match.start,
    re.Match.span,
})

_NONE_TYPE = type(None)

_IDENTITY_CTORS: frozenset[type] = frozenset({
    str,
    int,
    float,
    bytes,
    tuple,
})

_abc_inited = False


def _ensure_abc_setup() -> None:
    global _abc_inited
    if not _abc_inited:
        _abc_shortcut()
        _abc_inited = True


_STR_BOOL_ZERO: frozenset[object] = frozenset({
    str.isalpha,
    str.isdigit,
    str.isalnum,
    str.isspace,
    str.islower,
    str.isupper,
    str.isascii,
})

_STR_STR_ZERO: frozenset[object] = frozenset({
    str.lower,
    str.upper,
})

_STR_BOOL_SEARCH: frozenset[object] = frozenset({
    str.startswith,
    str.endswith,
})

_STR_INT_SEARCH: frozenset[object] = frozenset({
    str.find,
    str.rfind,
    str.index,
    str.rindex,
    str.count,
})

_BYTES_BOOL_SEARCH: frozenset[object] = frozenset({
    bytes.startswith,
    bytes.endswith,
})

_BYTES_INT_SEARCH: frozenset[object] = frozenset({
    bytes.find,
    bytes.rfind,
    bytes.count,
})


_CO_CORO_SYNC_MASK = 0x2AF  # CO_OPTIMIZED | CO_NEWLOCALS | CO_VARARGS | CO_VARKEYWORDS | CO_GEN/CORO/ASYNC_GEN
_CO_CORO_SYNC_WANT = 0x83   # CO_OPTIMIZED | CO_NEWLOCALS | CO_COROUTINE
_OP_RETURN_GENERATOR = opcode.opmap['RETURN_GENERATOR']
_OP_POP_TOP = opcode.opmap['POP_TOP']


def _is_coro_sync_candidate(code: types.CodeType) -> bool:
    cb = code_bytes(code)
    return (
        (code.co_flags & _CO_CORO_SYNC_MASK) == _CO_CORO_SYNC_WANT and
        code.co_kwonlyargcount == 0 and
        not has_cellvars(code) and
        not has_freevars(code) and
        0 <= code.co_argcount <= 5 and
        len(cb) >= 4 and
        cb[0] == _OP_RETURN_GENERATOR and
        cb[2] == _OP_POP_TOP
    )


_LL_BUILTIN_TYPES: dict[str, type | None] = {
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
    'list_sort': type(None),
    'list_sort_key': type(None),
    'list_sort_rev': type(None),
    'list_sort_kr': type(None),
    'list_sort_rk': type(None),
    'list_clear': type(None),
}

_PURE_C_LL_HELPERS: dict[tuple[object, int], str] = {
    (array.array, 1): 'paal_type_call1',
    (array.array, 2): 'paal_type_call2',
    (bytes, 1): 'paal_type_call1',
    (bytearray, 1): 'paal_type_call1',
    (range, 1): 'paal_type_call1',
    (range, 2): 'paal_type_call2',
    (range, 3): 'paal_type_call3',
    (str.strip, 0): 'paal_str_strip0',
    (str.lstrip, 0): 'paal_str_lstrip0',
    (str.rstrip, 0): 'paal_str_rstrip0',
    (str.lower, 0): 'paal_str_lower',
    (str.upper, 0): 'paal_str_upper',
    (str.startswith, 1): 'paal_str_startswith1',
    (str.endswith, 1): 'paal_str_endswith1',
    (str.join, 1): 'paal_str_join',
    (str.isdigit, 0): 'paal_str_isdigit',
    (str.isalpha, 0): 'paal_str_isalpha',
    (str.isalnum, 0): 'paal_str_isalnum',
    (str.isspace, 0): 'paal_str_isspace',
    (str.find, 1): 'paal_str_find1',
    (str.find, 2): 'paal_str_find2',
    (str.split, 1): 'paal_str_split1',
    (int.to_bytes, 1): 'paal_int_to_bytes1',
    (dict.copy, 0): 'll_dict_copy',
}

_NONPURE_C_LL_HELPERS: dict[tuple[object, int], str] = {
    (str.join, 1): 'paal_str_join',
    (bytes.join, 1): 'paal_bytes_join',
}


def _ll_builtin_kind(obj: object, nargs: int, arg0: Value | None) -> str | None:
    if nargs == 1:
        if obj is builtins.all:
            return 'all'
        if obj is builtins.any:
            return 'any'
        if obj is builtins.sum:
            return 'sum1'
        if obj is builtins.min:
            return 'min1'
        if obj is builtins.max:
            return 'max1'
        if obj is builtins.sorted:
            return 'sorted1'

        if obj is builtins.list or obj is builtins.tuple:
            # Keep `list(map(f, xs))` / `tuple(map(f, xs))` as plain Call for `EscapeAnalysis._fuse_map_ctor`.
            if (
                    type(arg0) is Call and not arg0.kw and arg0.instr.oparg == 2 and
                    isinstance(arg0.args[0], Const) and arg0.args[0].obj is map
            ):
                return None

            return 'list1' if obj is builtins.list else 'tuple1'

        if obj is builtins.set:
            return 'set1'

    elif nargs == 2 and obj is builtins.sum:
        return 'sum2'

    return None


def _ll_kw_builtin_kind(obj: object, has_self: bool, nargs: int, kwnames: object) -> str | None:
    if not has_self:
        if nargs == 2 and obj in (builtins.min, builtins.max) and kwnames == ('key',):
            return 'max_key' if obj is builtins.max else 'min_key'

        if obj is builtins.sorted:
            if nargs == 2 and kwnames == ('key',):
                return 'sorted_key'
            if nargs == 2 and kwnames == ('reverse',):
                return 'sorted_rev'
            if nargs == 3 and kwnames == ('key', 'reverse'):
                return 'sorted_kr'
            if nargs == 3 and kwnames == ('reverse', 'key'):
                return 'sorted_rk'

    elif obj is list.sort:
        if nargs == 1 and kwnames == ('key',):
            return 'list_sort_key'
        if nargs == 1 and kwnames == ('reverse',):
            return 'list_sort_rev'
        if nargs == 2 and kwnames == ('key', 'reverse'):
            return 'list_sort_kr'
        if nargs == 2 and kwnames == ('reverse', 'key'):
            return 'list_sort_rk'

    return None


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


def _build_pure_bound_ml_map() -> dict[int, tuple[object, CTarget]]:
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
        re.Pattern.match,
        re.Pattern.search,
        re.Pattern.fullmatch,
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

    return out


_PURE_BOUND_ML_MAP: dict[int, tuple[object, CTarget]] = _build_pure_bound_ml_map()


def is_truthy_or_none(v: Value) -> bool:
    """True when `v` is proven to be either `None` or an always-truthy builtin object (e.g. `re.Match`)."""

    if isinstance(v, CallC):
        if v.bound_descr in _RE_PATTERN_MATCH:
            return True
        if v.args and isinstance(v.args[0], Const) and v.args[0].obj in _RE_PATTERN_MATCH:
            return True
    return False


def _pure_c_info(
        obj: object,
        arg_types: tuple[type | None, ...],
        *,
        arg_vals: tuple[Value, ...] = (),
        allow_guards: bool = True,
        observed_args: tuple[Seen | None, ...] = (),
) -> tuple[bool, type | None, tuple[tuple[int, tuple[type, ...]], ...]] | None:
    """
    If calling `obj` (a `CTarget`) with arguments of exact types `arg_types` is strictly proven to execute pure C
    with zero Python callbacks, zero frame inspection, and zero `__del__` execution, return
    `(mutates, ret_type, arg_guards)` where `mutates` is True if visible state changes, `ret_type` is the exact
    guaranteed return type (or None if polymorphic), and `arg_guards` lists `(arg_index, allowed_types)` inline
    runtime type checks required for any statically-unknown (`None`) argument. Otherwise None.
    """

    n = len(arg_types)

    def _chk(reqs: ta.Sequence[tuple[int, tuple[type, ...]]]) -> tuple[tuple[int, tuple[type, ...]], ...] | None:
        guards: list[tuple[int, tuple[type, ...]]] = []
        for idx, allowed in reqs:
            t = arg_types[idx]
            if t in allowed:
                continue
            if t is None and allow_guards:
                obs = observed_args[idx] if idx < len(observed_args) else None
                if obs is not None:
                    if obs.types == 1 and obs.cls is not None and obs.cls not in allowed:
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

    if obj is array.array:
        if (
            n >= 1 and
            arg_vals and
            isinstance(arg_vals[0], Const) and
            type(arg_vals[0].obj) is str and
            arg_vals[0].obj in _ARRAY_PURE_TYPECODES
        ):
            if n == 1:
                return (False, array.array, ())
            if n == 2 and (g := _chk([(1, (array.array, bytes, bytearray))])) is not None:
                return (False, array.array, g)
        return None

    if obj is bytes:
        if n == 1 and (g := _chk([(0, (int, bytes, bytearray))])) is not None:
            return (False, bytes, g)
        return None

    if obj is bytearray:
        if n == 1 and (g := _chk([(0, (int, bytes, bytearray))])) is not None:
            return (False, bytearray, g)
        return None

    if obj is range:
        if 1 <= n <= 3 and (g := _chk([(i, (int,)) for i in range(n)])) is not None:
            return (False, range, g)
        return None

    if obj is builtins.id:
        return (False, int, ()) if n == 1 else None

    if obj is abc.get_cache_token:
        return (False, int, ()) if n == 0 else None

    if obj in _JSON_ENCODE_STR:
        return (False, str, ()) if n == 1 else None

    if obj is io.StringIO.write:
        return (True, int, ()) if n == 1 else None

    if obj is io.StringIO.getvalue:
        return (False, str, ()) if n == 0 else None

    if obj is io.BytesIO.getvalue:
        return (False, bytes, ()) if n == 0 else None

    if obj is io.BytesIO.read:
        if n == 0:
            return (True, bytes, ())
        if n == 1 and (g := _chk(((0, (int, _NONE_TYPE)),))) is not None:
            return (True, bytes, g)
        return None

    if obj is io.BytesIO.tell:
        return (False, int, ()) if n == 0 else None

    if obj is io.BytesIO.seek:
        if n in (1, 2) and (g := _chk([(i, (int,)) for i in range(n)])) is not None:
            return (True, int, g)
        return None

    if obj is io.BytesIO.write:
        if n == 1 and (g := _chk(((0, (bytes, bytearray)),))) is not None:
            return (True, int, g)
        return None

    if obj is list.append:
        return (True, _NONE_TYPE, ()) if n == 1 else None

    if obj is list.pop:
        if n == 0:
            return (True, None, ())
        if n == 1 and (g := _chk(((0, (int,)),))) is not None:
            return (True, None, g)
        return None

    if obj is list.reverse:
        return (True, _NONE_TYPE, ()) if n == 0 else None

    if obj is list.copy:
        return (False, list, ()) if n == 0 else None

    if obj is bytearray.copy:
        return (False, bytearray, ()) if n == 0 else None

    if obj is bytearray.clear:
        return (True, _NONE_TYPE, ()) if n == 0 else None

    if obj is bytearray.append:
        if n == 1 and (g := _chk(((0, (int,)),))) is not None:
            return (True, _NONE_TYPE, g)
        return None

    if obj is bytearray.extend:
        if n == 1 and (g := _chk(((0, (bytes, bytearray)),))) is not None:
            return (True, _NONE_TYPE, g)
        return None

    if obj is str.encode:
        if n == 0:
            return (False, bytes, ())
        if (
            n == 1 and
            arg_vals and
            isinstance(arg_vals[0], Const) and
            type(arg_vals[0].obj) is str and
            arg_vals[0].obj.lower().replace('_', '-') in _PURE_C_ENCODINGS
        ):
            return (False, bytes, ())
        return None

    if obj is bytes.decode:
        if n == 0:
            return (False, str, ())
        if (
            n == 1 and
            arg_vals and
            isinstance(arg_vals[0], Const) and
            type(arg_vals[0].obj) is str and
            arg_vals[0].obj.lower().replace('_', '-') in _PURE_C_ENCODINGS
        ):
            return (False, str, ())
        return None

    if obj is set.copy:
        return (False, set, ()) if n == 0 else None

    if obj is collections.deque.pop or obj is collections.deque.popleft:
        return (True, None, ()) if n == 0 else None

    if obj in _DICT_ZERO_ARG:
        ret = dict if obj is dict.copy else frozendict if obj is frozendict.copy else None
        return (False, ret, ()) if n == 0 else None

    if obj in _STR_ZERO_ARG:
        return (False, bool if obj in _STR_BOOL_ZERO else str, ()) if n == 0 else None

    if obj in _BYTES_ZERO_ARG:
        return (False, bytes, ()) if n == 0 else None

    if obj in _STR_STRIP:
        return (False, str, ()) if n <= 1 else None

    if obj in _STR_SEARCH:
        rt = bool if obj in _STR_BOOL_SEARCH else int
        if n == 1:
            return (False, rt, ())
        if n in (2, 3) and (g := _chk([(i, (int, _NONE_TYPE)) for i in range(1, n)])) is not None:
            return (False, rt, g)
        return None

    if obj in _STR_SPLIT:
        if n <= 1:
            return (False, list, ())
        if n == 2 and (g := _chk(((1, (int,)),))) is not None:
            return (False, list, g)
        return None

    if obj is str.replace:
        if n == 2:
            return (False, str, ())
        if n == 3 and (g := _chk(((2, (int,)),))) is not None:
            return (False, str, g)
        return None

    if obj in _STR_ONE_STR:
        return (False, tuple if obj in (str.partition, str.rpartition) else str, ()) if n == 1 else None

    if obj is str.join:
        if n == 1 and (g := _chk(((0, (list, tuple)),))) is not None:
            return (False, str, g)
        return None

    if obj is int.to_bytes:
        if n == 1 and (g := _chk(((0, (int,)),))) is not None:
            return (False, bytes, g)
        return None

    if obj in _BYTES_STRIP:
        if n == 0:
            return (False, bytes, ())
        if n == 1 and (g := _chk(((0, (bytes, _NONE_TYPE)),))) is not None:
            return (False, bytes, g)
        return None

    if obj in _BYTES_SEARCH:
        rt = bool if obj in _BYTES_BOOL_SEARCH else int
        first_allowed: tuple[type, ...] = (bytes, int) if obj in _BYTES_INT_SEARCH else (bytes,)
        if (
            1 <= n <= 3 and
            (g := _chk([(0, first_allowed), *((i, (int, _NONE_TYPE)) for i in range(1, n))])) is not None
        ):
            return (False, rt, g)
        return None

    if obj in _BYTEARRAY_SEARCH:
        rt_ba = bool if obj in _BYTEARRAY_BOOL_SEARCH else int
        first_ba_allowed: tuple[type, ...] = (
            (bytes, bytearray, int) if obj in _BYTEARRAY_INT_SEARCH else (bytes, bytearray)
        )
        if 1 <= n <= 3 and (
                g := _chk([(0, first_ba_allowed), *((i, (int, _NONE_TYPE)) for i in range(1, n))])
        ) is not None:
            return (False, rt_ba, g)
        return None

    if obj in _RE_PATTERN_MATCH or (
        (type(obj) is types.BuiltinFunctionType or id(type(obj)) == _OBJ.cmethod_type_addr) and
        type(getattr(obj, '__self__', None)) is re.Pattern and
        getattr(obj, '__name__', None) in ('match', 'search', 'fullmatch')
    ):
        if 1 <= n <= 3 and (g := _chk([(0, (str,)), *((i, (int,)) for i in range(1, n))])) is not None:
            return (False, None, g)
        return None

    if obj in _RE_MATCH_POS:
        ret_t: type = tuple if obj is re.Match.span else int
        if n == 0:
            return (False, ret_t, ())
        if n == 1 and (g := _chk(((0, (int,)),))) is not None:
            return (False, ret_t, g)
        return None

    if obj is re.Match.group:
        if (g := _chk([(i, (int, str)) for i in range(n)])) is not None:
            return (False, None, g)
        return None

    if obj is re.Match.groups:
        return (False, tuple, ()) if n <= 1 else None

    if obj is re.Match.groupdict:
        return (False, dict, ()) if n <= 1 else None

    if obj is struct.calcsize:
        if n == 1 and (g := _chk(((0, (str, bytes)),))) is not None:
            return (False, int, g)
        return None

    if obj is struct.pack:
        pack_t = tuple(_STRUCT_PACK_ARG_TYPES)
        if n >= 1 and (g := _chk([(0, (str, bytes)), *((i, pack_t) for i in range(1, n))])) is not None:
            return (False, bytes, g)
        return None

    if obj is struct.pack_into:
        pack_t = tuple(_STRUCT_PACK_ARG_TYPES)
        if (
            n >= 3 and
            (g := _chk([(0, (str, bytes)), (1, (bytearray,)), (2, (int,)), *((i, pack_t) for i in range(3, n))]))
            is not None
        ):
            return (True, _NONE_TYPE, g)
        return None

    if obj is struct.unpack:
        if n == 2 and (g := _chk(((0, (str, bytes)), (1, (bytes, bytearray))))) is not None:
            return (False, tuple, g)
        return None

    if obj is struct.unpack_from:
        if (
            n in (2, 3) and
            (g := _chk([(0, (str, bytes)), (1, (bytes, bytearray)), *((2, (int,)) for _ in range(n - 2))])) is not None
        ):
            return (False, tuple, g)
        return None

    if obj is struct.Struct.pack or (
        (type(obj) is types.BuiltinFunctionType or id(type(obj)) == _OBJ.cmethod_type_addr) and
        type(getattr(obj, '__self__', None)) is struct.Struct and
        getattr(obj, '__name__', None) == 'pack'
    ):
        pack_t = tuple(_STRUCT_PACK_ARG_TYPES)
        if (g := _chk([(i, pack_t) for i in range(n)])) is not None:
            return (False, bytes, g)
        return None

    if obj is struct.Struct.pack_into or (
        (type(obj) is types.BuiltinFunctionType or id(type(obj)) == _OBJ.cmethod_type_addr) and
        type(getattr(obj, '__self__', None)) is struct.Struct and
        getattr(obj, '__name__', None) == 'pack_into'
    ):
        pack_t = tuple(_STRUCT_PACK_ARG_TYPES)
        if n >= 2 and (g := _chk([(0, (bytearray,)), (1, (int,)), *((i, pack_t) for i in range(2, n))])) is not None:
            return (True, _NONE_TYPE, g)
        return None

    if obj is struct.Struct.unpack or (
        (type(obj) is types.BuiltinFunctionType or id(type(obj)) == _OBJ.cmethod_type_addr) and
        type(getattr(obj, '__self__', None)) is struct.Struct and
        getattr(obj, '__name__', None) == 'unpack'
    ):
        if n == 1 and (g := _chk(((0, (bytes, bytearray)),))) is not None:
            return (False, tuple, g)
        return None

    if obj is struct.Struct.unpack_from or (
        (type(obj) is types.BuiltinFunctionType or id(type(obj)) == _OBJ.cmethod_type_addr) and
        type(getattr(obj, '__self__', None)) is struct.Struct and
        getattr(obj, '__name__', None) == 'unpack_from'
    ):
        if n in (1, 2) and (g := _chk([(0, (bytes, bytearray)), *((1, (int,)) for _ in range(n - 1))])) is not None:
            return (False, tuple, g)
        return None

    if obj in _MATH_PURE_1_FLOAT:
        if n == 1 and (g := _chk(((0, (int, float)),))) is not None:
            return (False, float, g)
        return None

    if obj in _MATH_PURE_1_BOOL:
        if n == 1 and (g := _chk(((0, (int, float)),))) is not None:
            return (False, bool, g)
        return None

    if obj in _MATH_PURE_1_INT:
        if n == 1 and (g := _chk(((0, (int, float)),))) is not None:
            return (False, int, g)
        return None

    if obj in _MATH_PURE_2_FLOAT:
        if n == 2 and (g := _chk(((0, (int, float)), (1, (int, float))))) is not None:
            return (False, float, g)
        return None

    if obj is math.frexp:
        if n == 1 and (g := _chk(((0, (int, float)),))) is not None:
            return (False, tuple, g)
        return None

    return None


class CallRules:
    def __init__(self, lifting: Lifting, plans: CallPlans) -> None:
        super().__init__()

        self._l = lifting
        self._plans = plans

    def has_record(self, offset: int) -> bool:
        return offset in self._plans.records

    def builtin(self, instr: DecodedInstr) -> bool:
        """CALL of `type`, `isinstance`, `len`, `weakref()`, or `object.__init__`."""

        st = self._l.state
        nargs = instr.oparg
        if len(st.stack) < nargs + 2:
            return False

        callee, nothing = self._l.settle(nargs + 2), self._l.settle(nargs + 1)
        if nargs == 0 and isinstance(callee, Const) and callee.obj is object.__init__ and not may_be_null(nothing, st):
            self_entry = st.stack[-1]
            del st.stack[-2:]
            st.stack.append(Entry(self._l.emit(self._l.arena.alloc(Const, obj=None, type=type(None)))))
            if self_entry.owned and self_entry.value.rep is Rep.REF:
                self._l.release(instr, [self_entry.value])
            return True

        if (
            nargs == 1 and
            isinstance(callee, Const) and
            callee.obj is list.append and
            not may_be_null(nothing, st) and
            not self._l.observed and
            st.stack[-2].value.rep is Rep.REF and
            st.stack[-2].local is None and
            (recv_cls := self._l.known_type(st.stack[-2].value)) is not None and issubclass(recv_cls, list)
        ):
            recv = st.stack[-2]
            arg_entry = self._l.as_object(st.stack[-1])
            self._l.emit(self._l.arena.alloc(ListAppend, args=[recv.value, arg_entry.value], owned=arg_entry.owned))
            del st.stack[-3:]
            st.stack.append(Entry(self._l.emit(self._l.arena.alloc(Const, obj=None, type=type(None)))))
            if self._l.inline is not None:
                self._l.inline.done = True
            if recv.owned:
                self._l.release(instr, [recv.value])
            return True

        if (
            nargs == 1 and
            isinstance(callee, Const) and
            callee.obj is array.array.append and
            not may_be_null(nothing, st) and
            not self._l.observed and
            st.stack[-2].value.rep is Rep.REF and
            st.stack[-2].local is None and
            self._l.known_type(st.stack[-2].value) is array.array
        ):
            recv = st.stack[-2]
            arg_e = st.stack[-1]
            ival_a: Value | None = None
            state_a = self._l.frame_state(instr)

            if arg_e.value.rep is Rep.INT:
                ival_a = arg_e.value
            elif arg_e.value.rep is Rep.REF and arg_e.local is None:
                arg_cls_a = self._l.known_type(arg_e.value)
                obs_a = self._observed_call_args(instr.offset, 1) if arg_cls_a is None else ()
                if (
                    arg_cls_a is int or
                    (obs_a and obs_a[0] is not None and obs_a[0].one is int and not obs_a[0].big_int)
                ):
                    ival_a = self._l.emit(self._l.arena.alloc(UnboxInt, args=[arg_e.value], state=state_a))

            if ival_a is not None:
                self._l.emit(self._l.arena.alloc(ArrayAppendInt, args=[recv.value, ival_a], state=state_a))
                del st.stack[-3:]
                st.stack.append(Entry(self._l.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
                if self._l.inline is not None:
                    self._l.inline.done = True
                rel_a = [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF]
                if rel_a:
                    self._l.release(instr, rel_a)
                return True

        if (
            nargs == 0 and
            isinstance(callee, Const) and
            callee.obj is array.array.pop and
            not may_be_null(nothing, st) and
            not self._l.observed and
            st.stack[-1].value.rep is Rep.REF and
            st.stack[-1].local is None and
            self._l.known_type(st.stack[-1].value) is array.array
        ):
            recv = st.stack[-1]
            state_p = self._l.frame_state(instr)
            pop_v = self._l.emit(self._l.arena.alloc(ArrayPopInt, args=[recv.value], state=state_p))
            del st.stack[-2:]
            st.stack.append(Entry(pop_v))
            if self._l.inline is not None:
                self._l.inline.done = True
            if recv.owned:
                self._l.release(instr, [recv.value])
            return True

        if (
            nargs == 1 and
            isinstance(callee, Const) and
            callee.obj is list.extend and
            not may_be_null(nothing, st) and
            not self._l.observed and
            (self._l.inline is None or self._l.inline.resumed is not None) and
            st.stack[-2].value.rep is Rep.REF and
            st.stack[-2].local is None and
            st.stack[-1].value.rep is Rep.REF and
            st.stack[-1].local is None and
            (recv_cls := self._l.known_type(st.stack[-2].value)) is not None and
            issubclass(recv_cls, list) and
            (
                isinstance(st.stack[-1].value, VirtualTuple) or
                self._l.known_type(st.stack[-1].value) in (list, tuple)
            )
        ):
            recv, arg_entry = st.stack[-2], st.stack[-1]
            state = self._l.frame_state(instr)
            if isinstance(arg_entry.value, VirtualTuple):
                for elem in arg_entry.value.args:
                    obj = self._l.as_object(Entry(elem, owned=False))
                    self._l.emit(self._l.arena.alloc(ListAppend, args=[recv.value, obj.value], owned=obj.owned))
            else:
                self._l.emit(self._l.arena.alloc(ListExtend, args=[recv.value, arg_entry.value], state=state))

            del st.stack[-3:]
            st.stack.append(Entry(self._l.emit(self._l.arena.alloc(Const, obj=None, type=type(None)))))
            if self._l.inline is not None:
                self._l.inline.done = True
            self._l.release(instr, [e.value for e in (recv, arg_entry) if e.owned and e.value.rep is Rep.REF])
            return True

        if (
            nargs in (1, 2) and
            isinstance(callee, Const) and
            callee.obj in (dict.get, frozendict.get) and
            not may_be_null(nothing, st) and
            not self._l.observed
        ):
            if self._dict_get(instr, frozen=callee.obj is frozendict.get):
                return True

        if (
            nargs in (1, 2) and
            isinstance(callee, Const) and
            callee.obj is dict.pop and
            not may_be_null(nothing, st) and
            not self._l.observed
        ):
            if self._dict_pop(instr):
                return True

        if (
            nargs == 1 and
            isinstance(callee, Const) and
            callee.obj in (set.isdisjoint, frozenset.isdisjoint) and
            not may_be_null(nothing, st) and
            not self._l.observed and
            st.stack[-2].value.rep is Rep.REF and
            st.stack[-2].local is None and
            self._l.known_type(st.stack[-2].value) in (set, frozenset) and
            st.stack[-1].value.rep is Rep.REF and
            st.stack[-1].local is None and
            not isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
            self._l.known_type(st.stack[-1].value) in (None, set, frozenset)
        ):
            recv, arg_e = st.stack[-2], st.stack[-1]
            res_dj = self._l.emit(self._l.arena.alloc(
                SetIsDisjoint,
                args=[recv.value, arg_e.value],
                state=self._l.frame_state(instr),
            ))
            del st.stack[-3:]
            st.stack.append(Entry(res_dj))
            self._l.release(instr, [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF])
            return True

        if (
            nargs == 0 and
            isinstance(callee, Const) and
            callee.obj in (int.bit_length, int.bit_count) and
            not may_be_null(nothing, st) and
            not self._l.observed
        ):
            recv = st.stack[-1]
            op_cls: type[IntBitLength | IntBitCount] = (
                IntBitLength if callee.obj is int.bit_length else IntBitCount
            )
            if recv.value.rep is Rep.INT:
                res_i = self._l.emit(op_cls(args=[recv.value], unboxed=True, state=self._l.frame_state(instr)))
                del st.stack[-2:]
                st.stack.append(Entry(res_i))
                return True

            if (
                recv.value.rep is Rep.REF and
                recv.local is None and
                self._l.known_type(recv.value) in (int, bool)
            ):
                res_i = self._l.emit(op_cls(args=[recv.value], unboxed=False, state=self._l.frame_state(instr)))
                del st.stack[-2:]
                st.stack.append(Entry(res_i))
                if recv.owned:
                    self._l.release(instr, [recv.value])
                return True

        if (
            nargs == 1 and
            isinstance(callee, Const) and
            callee.obj in (set.add, set.discard) and
            not may_be_null(nothing, st) and
            not self._l.observed and
            st.stack[-2].value.rep is Rep.REF and
            st.stack[-2].local is None and
            self._l.known_type(st.stack[-2].value) is set
        ):
            recv = st.stack[-2]
            key_e = st.stack[-1]
            if key_e.value.rep is Rep.INT:
                state = self._l.frame_state(instr)
                if callee.obj is set.add:
                    self._l.emit(self._l.arena.alloc(SetAdd, key_type=int, args=[recv.value, key_e.value], state=state))
                    del st.stack[-3:]
                    st.stack.append(Entry(self._l.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
                    if self._l.inline is not None:
                        self._l.inline.done = True
                    if recv.owned:
                        self._l.release(instr, [recv.value])
                    return True

                was = self._l.emit(self._l.arena.alloc(
                    SetDiscard, key_type=int, args=[recv.value, key_e.value], state=state,
                ))
                del st.stack[-3:]
                st.stack.append(Entry(self._l.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
                if self._l.inline is not None:
                    self._l.inline.done = True
                rel_list: list[Value | None] = [was]
                if recv.owned:
                    rel_list.append(recv.value)
                self._l.release(instr, rel_list)
                return True

            if self._allow_pure_call_key(instr, key_e):
                if (
                    key_e.value.rep is not Rep.REF or
                    key_e.local is not None or
                    isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                ):
                    key_e = st.stack[-1] = self._l.as_object(key_e)

                state = self._l.frame_state(instr)
                if callee.obj is set.add:
                    self._l.emit(self._l.arena.alloc(SetAdd, args=[recv.value, key_e.value], state=state))
                    del st.stack[-3:]
                    st.stack.append(Entry(self._l.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
                    if self._l.inline is not None:
                        self._l.inline.done = True
                    self._l.release(instr, [e.value for e in (recv, key_e) if e.owned and e.value.rep is Rep.REF])
                    return True

                was = self._l.emit(self._l.arena.alloc(SetDiscard, args=[recv.value, key_e.value], state=state))
                del st.stack[-3:]
                st.stack.append(Entry(self._l.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
                if self._l.inline is not None:
                    self._l.inline.done = True
                rel_list = [was]
                rel_list.extend(e.value for e in (recv, key_e) if e.owned and e.value.rep is Rep.REF)
                self._l.release(instr, rel_list)
                return True

        if not isinstance(nothing, Null):
            return False

        if nargs == 3 and isinstance(callee, Const) and callee.obj is object.__setattr__ and not self._l.observed:
            if self._object_setattr(instr):
                return True

        if nargs == 2 and isinstance(callee, Const) and callee.obj is object.__delattr__ and not self._l.observed:
            if self._object_delattr(instr):
                return True

        if nargs == 1 and isinstance(callee, Const) and callee.obj is bool:
            return self._bool_of(instr)

        if nargs == 1 and isinstance(callee, Const) and callee.obj in _IDENTITY_CTORS:
            if self._identity_ctor(instr, callee.obj):
                return True

        if nargs == 1 and isinstance(callee, Const) and callee.obj is math.sqrt and not self._l.observed:
            if self._math_sqrt(instr):
                return True

        if nargs == 1 and isinstance(callee, Const) and callee.obj in (math.sin, math.cos) and not self._l.observed:
            if self._math_trig(instr, 'sin' if callee.obj is math.sin else 'cos'):
                return True

        if nargs == 1 and isinstance(callee, Const) and callee.obj is builtins.abs and not self._l.observed:
            if self._abs_of(instr):
                return True

        if (
            nargs == 2 and
            isinstance(callee, Const) and
            callee.obj in (builtins.min, builtins.max) and
            not self._l.observed
        ):
            if self._minmax2_of(instr, 'min' if callee.obj is builtins.min else 'max'):
                return True

        if nargs == 1 and isinstance(callee, Const) and callee.obj is builtins.chr and not self._l.observed:
            if self._chr_of(instr):
                return True

        if nargs == 0 and self._l.profile.called_instance(instr.offset) is weakref.ref:
            return self._weakref_get(instr)

        # Unboxed machine numbers (`Rep.INT`/`Rep.FLOAT`/`Rep.BOOL`) always carry exact immutable Python types
        # (`int`/`float`/`bool`), so `type(x)` and plain `isinstance(x, C)` fold directly without boxing or callouts.
        if nargs == 1 and st.stack[-1].value.rep in NUMBERS:
            if isinstance(callee, Const) and callee.obj is type:
                return self._type_of(instr)
            if (
                not isinstance(callee, Const) and
                callee.rep is Rep.REF and
                st.stack[-3].local is None and
                self._l.profile.called_class(instr.offset) is type
            ):
                held_t = st.stack[-3]
                self._l.emit(self._l.arena.alloc(GuardIs, args=[callee], obj=type, state=self._l.frame_state(instr)))
                return self._type_of(instr, held_t)

        if (
            nargs == 2 and
            isinstance(callee, Const) and
            callee.obj is isinstance and
            st.stack[-2].value.rep in NUMBERS and
            st.stack[-1].value.rep is Rep.REF and
            st.stack[-1].local is None
        ):
            if self._is_instance(instr):
                return True

        if any(e.value.rep is not Rep.REF or e.local is not None for e in st.stack[len(st.stack) - nargs:]):
            return False  # (a machine number has no object to ask: the call makes one)

        if not isinstance(callee, Const):
            # `type`, `getattr`, `object.__setattr__`, or `object.__delattr__` come by some other way than their name -
            # a closure cell (`__dataclass__object_setattr`, `type_ = type`, `getattr_ = getattr`), an attribute - and
            # seen to be what is called here: held to it by a guard.
            held = st.stack[-(nargs + 2)]
            if callee.rep is not Rep.REF or held.local is not None:
                return False

            if nargs == 3 and not self._l.observed:
                seen_callee = self._l.profile.read(Callees, instr.offset)
                if (
                    seen_callee is not None and
                    seen_callee.kind == 'instance' and
                    seen_callee.cls is types.WrapperDescriptorType and
                    seen_callee.addr == id(object.__setattr__)
                ):
                    return self._object_setattr(instr, guard_callee=(held, object.__setattr__))

            if nargs in (1, 2) and not self._l.observed:
                seen_callee = self._l.profile.read(Callees, instr.offset)
                if seen_callee is not None and seen_callee.kind == 'builtin' and seen_callee.addr == _INT_FROM_BYTES_ML:
                    if self._int_from_bytes(instr, guard_callee=(held, _INT_FROM_BYTES_REF)):
                        return True

            if nargs == 2 and not self._l.observed:
                seen_callee = self._l.profile.read(Callees, instr.offset)
                if seen_callee is not None and seen_callee.kind == 'builtin' and seen_callee.addr == _GETATTR_ML:
                    return self._getattr_method(instr, guard_callee=(held, builtins.getattr))

                if (
                    seen_callee is not None and
                    seen_callee.kind == 'instance' and
                    seen_callee.cls is types.WrapperDescriptorType and
                    seen_callee.addr == id(object.__delattr__)
                ):
                    return self._object_delattr(instr, guard_callee=(held, object.__delattr__))

            if nargs == 1 and self._l.profile.called_class(instr.offset) is type:
                self._l.emit(self._l.arena.alloc(GuardIs, args=[callee], obj=type, state=self._l.frame_state(instr)))
                return self._type_of(instr, held)

            return False

        if callee.obj is type and nargs == 1:
            return self._type_of(instr)

        if callee.obj is isinstance and nargs == 2:
            return self._is_instance(instr)

        if callee.obj is issubclass and nargs == 2:
            return self._is_subclass(instr)

        if callee.obj is len and nargs == 1:
            return self._len_of(instr)

        if callee.obj is builtins.ord and nargs == 1 and not self._l.observed:
            if self._ord_of(instr):
                return True

        if (
            nargs in (1, 2) and
            not self._l.observed and
            type(callee.obj) is types.BuiltinFunctionType and
            getattr(callee.obj, '__self__', None) is int and
            getattr(callee.obj, '__name__', None) == 'from_bytes'
        ):
            if self._int_from_bytes(instr):
                return True

        if (
            callee.obj is weakref.ref and
            nargs == 1 and
            not self._l.observed and
            (self._l.inline is None or self._l.inline.resumed is not None)
        ):
            return self._weakref_new(instr)

        if callee.obj is builtins.getattr and nargs == 2 and not self._l.observed:
            return self._getattr_method(instr)

        if nargs == 0 and not self._l.observed:
            if callee.obj is list:
                made = self._l.emit(self._l.arena.alloc(BuildList, args=[], owned=()))
                del st.stack[-2:]
                st.stack.append(Entry(made, owned=True))
                return True

            if callee.obj is dict:
                made = self._l.emit(self._l.arena.alloc(BuildEmptyDict))
                del st.stack[-2:]
                st.stack.append(Entry(made, owned=True))
                return True

            if callee.obj is set:
                made = self._l.emit(self._l.arena.alloc(BuildEmptySet))
                del st.stack[-2:]
                st.stack.append(Entry(made, owned=True))
                return True

            if callee.obj is tuple:
                made = self._l.emit(self._l.arena.alloc(Const, obj=(), type=tuple))
                del st.stack[-2:]
                st.stack.append(Entry(made, owned=False))
                return True

        if callee.obj is abc.get_cache_token and nargs == 0 and not self._l.observed:
            _ensure_abc_setup()
            counter_addr = _rt.abc_counter_addr()
            if counter_addr:
                tok = self._l.emit(self._l.arena.alloc(AbcToken, addr=counter_addr, state=self._l.frame_state(instr)))
                del st.stack[-2:]
                st.stack.append(Entry(tok))
                return True

        return False

    def _math_sqrt(self, instr: DecodedInstr) -> bool:
        """Pure inline hardware `sqrtsd`/`fsqrt` for `math.sqrt(x)` on float, int, or polymorphic int|float inputs."""

        lf = self._l
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        nums = lf.profile.operand_numbers(instr.offset)
        is_num = bool(nums and nums[0])
        if arg.value.rep not in (Rep.FLOAT, Rep.INT) and at not in (float, int) and not is_num:
            return False
        state = lf.frame_state(instr)
        fval = lf.number_val(arg, at, state) if (is_num and at is None) else lf.float_of(arg, at, state)
        res = lf.emit(self._l.arena.alloc(FloatSqrt, args=[fval], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned and arg.value.rep is Rep.REF:
            lf.release(instr, [arg.value])
        return True

    def _math_trig(self, instr: DecodedInstr, op_name: str) -> bool:
        """Direct unboxed libm `sin`/`cos` for `math.sin(x)` / `math.cos(x)` on float, int, or int|float inputs."""

        lf = self._l
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        nums = lf.profile.operand_numbers(instr.offset)
        is_num = bool(nums and nums[0])
        if arg.value.rep not in (Rep.FLOAT, Rep.INT) and at not in (float, int) and not is_num:
            return False
        state = lf.frame_state(instr)
        fval = lf.number_val(arg, at, state) if (is_num and at is None) else lf.float_of(arg, at, state)
        res = lf.emit(self._l.arena.alloc(FloatTrig, op=op_name, args=[fval], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned and arg.value.rep is Rep.REF:
            lf.release(instr, [arg.value])
        return True

    def _abs_of(self, instr: DecodedInstr) -> bool:
        """Inline unboxed `abs(x)` for exact `int` (s59) or `float` (sign-bit clear)."""

        lf = self._l
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        if arg.value.rep is Rep.INT or (arg.value.rep is Rep.REF and at is int):
            state = lf.frame_state(instr)
            iv = lf.int_of(arg, state)
            res = lf.emit(self._l.arena.alloc(IntAbs, args=[iv], state=state))

        elif arg.value.rep is Rep.FLOAT or (arg.value.rep is Rep.REF and at is float):
            state = lf.frame_state(instr)
            fv = lf.float_of(arg, at, state)
            res = lf.emit(self._l.arena.alloc(FloatAbs, args=[fv]))

        else:
            return False

        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned and arg.value.rep is Rep.REF:
            lf.release(instr, [arg.value])
        return True

    def _minmax2_of(self, instr: DecodedInstr, kind: str) -> bool:
        """Inline unboxed 2-arg `min(a, b)` / `max(a, b)` when both operands are exact `int` or both `float`."""

        lf = self._l
        st = lf.state
        left, right = st.stack[-2], st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        lt = lf.taken_for(left, seen[0] if seen and len(seen) >= 2 else None)
        rt = lf.taken_for(right, seen[1] if seen and len(seen) >= 2 else None)
        is_int_l = left.value.rep is Rep.INT or (left.value.rep is Rep.REF and lt is int)
        is_int_r = right.value.rep is Rep.INT or (right.value.rep is Rep.REF and rt is int)
        is_flt_l = left.value.rep is Rep.FLOAT or (left.value.rep is Rep.REF and lt is float)
        is_flt_r = right.value.rep is Rep.FLOAT or (right.value.rep is Rep.REF and rt is float)
        if is_int_l and is_int_r:
            state = lf.frame_state(instr)
            lv = lf.int_of(left, state)
            rv = lf.int_of(right, state)
            res = lf.emit(self._l.arena.alloc(IntBinary, op=kind, args=[lv, rv], state=state))

        elif is_flt_l and is_flt_r:
            state = lf.frame_state(instr)
            lv = lf.float_of(left, lt, state)
            rv = lf.float_of(right, rt, state)
            res = lf.emit(self._l.arena.alloc(FloatBinary, op=kind, args=[lv, rv], state=state))

        else:
            return False

        del st.stack[-4:]
        st.stack.append(Entry(res))
        rels = [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF]
        if rels:
            lf.release(instr, rels)
        return True

    def _ord_of(self, instr: DecodedInstr) -> bool:
        """Inline `ord(c)` for 1-char compact `str` or 1-byte `bytes` returning unboxed `Rep.INT`."""

        lf = self._l
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        if at is not None and at not in (str, bytes):
            return False
        state = lf.frame_state(instr)
        res = lf.emit(self._l.arena.alloc(Ord, args=[arg.value], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned:
            lf.release(instr, [arg.value])
        return True

    def _int_from_bytes(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        """Unsigned `int.from_bytes(b[, 'big'|'little'])` on exact `bytes` -> unboxed `Rep.INT` (`BytesToInt`)."""

        lf = self._l
        st = lf.state
        nargs = instr.oparg
        b_e = st.stack[-nargs]
        if (
            b_e.value.rep is not Rep.REF or
            b_e.local is not None or
            isinstance(b_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        big_endian = True
        if nargs == 2:
            ord_e = st.stack[-1]
            if not (isinstance(ord_e.value, Const) and ord_e.value.obj in ('big', 'little')):
                return False
            big_endian = ord_e.value.obj == 'big'

        seen = lf.profile.operand_types(instr.offset)
        bt = lf.taken_for(b_e, seen[0] if seen else None)
        if bt is not bytes:
            return False

        ver = _rt.type_version(bytes)
        if lf.known_type(b_e.value) is not bytes and not ver:
            return False

        state = lf.frame_state(instr)
        if guard_callee is not None:
            lf.pin(guard_callee[1])
            lf.emit(self._l.arena.alloc(
                GuardCFunction, args=[guard_callee[0].value], func=guard_callee[1], state=state,
            ))

        if lf.known_type(b_e.value) is not bytes:
            lf.guard_type(b_e.value, bytes, ver, state)

        res = lf.emit(self._l.arena.alloc(BytesToInt, big_endian=big_endian, args=[b_e.value], state=state))
        n_in = nargs + 2
        popped = st.stack[len(st.stack) - n_in:]
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(res))
        rels = [e.value for e in popped if e.owned and e.value.rep is Rep.REF]
        if rels:
            lf.release(instr, rels)
        return True

    def _chr_of(self, instr: DecodedInstr) -> bool:
        """Inline `chr(i)` returning immortal ASCII singleton for `0 <= i < 128`."""

        lf = self._l
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        if arg.value.rep is not Rep.INT and at is not int:
            return False
        state = lf.frame_state(instr)
        iv = lf.int_of(arg, state)
        res = lf.emit(self._l.arena.alloc(Chr, args=[iv], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res, owned=True))
        if arg.owned and arg.value.rep is Rep.REF:
            lf.release(instr, [arg.value])
        return True

    def _identity_ctor(self, instr: DecodedInstr, cls: type) -> bool:
        """Pure identity fast-path for `str(s)`, `int(i)`, `float(f)`, `bytes(b)`, `tuple(t)`, and `float(int)`."""

        lf = self._l
        st = lf.state
        arg = st.stack[-1]
        v = arg.value
        if arg.local is not None:
            return False

        if v.rep is Rep.INT:
            if cls is int:
                del st.stack[-3:]
                st.stack.append(arg)
                return True

            if cls is float:
                f = lf.emit(self._l.arena.alloc(IntToFloat, args=[v]))
                del st.stack[-3:]
                st.stack.append(Entry(f))
                return True

            if cls is str:
                s = lf.emit(self._l.arena.alloc(IntToStr, args=[v]))
                del st.stack[-3:]
                st.stack.append(Entry(s, owned=True))
                return True

            return False

        if v.rep is Rep.FLOAT:
            if cls is float:
                del st.stack[-3:]
                st.stack.append(arg)
                return True

            if cls is int:
                iv = lf.emit(self._l.arena.alloc(FloatToInt, args=[v], state=lf.frame_state(instr)))
                del st.stack[-3:]
                st.stack.append(Entry(iv))
                return True

            return False

        if v.rep is not Rep.REF or isinstance(v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        known = lf.known_type(v)
        if known is None:
            cal = lf.profile.read(Callees, instr.offset)
            seen_cls = cal.arg0_cls if cal is not None else None
        else:
            seen_cls = known

        if seen_cls is cls:
            if known is not cls:
                ver = _rt.type_version(cls)
                if not ver:
                    return False
                lf.guard_type(v, cls, ver, lf.frame_state(instr))

            del st.stack[-3:]
            if arg.owned:
                st.stack.append(arg)
            else:
                st.stack.append(Entry(lf.emit(self._l.arena.alloc(Dup, args=[v], type=cls)), owned=True))

            return True

        if cls is float and seen_cls is int:
            u = lf.emit(self._l.arena.alloc(UnboxInt, args=[v], state=lf.frame_state(instr)))
            f = lf.emit(self._l.arena.alloc(IntToFloat, args=[u]))
            del st.stack[-3:]
            st.stack.append(Entry(f))
            if arg.owned:
                lf.release(instr, [v])
            return True

        if cls is int and seen_cls is float:
            state = lf.frame_state(instr)
            fv = lf.float_of(arg, float, state)
            iv = lf.emit(self._l.arena.alloc(FloatToInt, args=[fv], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(iv))
            if arg.owned:
                lf.release(instr, [v])
            return True

        if cls is str and seen_cls is int:
            if known is not int:
                ver = _rt.type_version(int)
                if not ver:
                    return False
                lf.guard_type(v, int, ver, lf.frame_state(instr))

            s = lf.emit(self._l.arena.alloc(IntToStr, args=[v]))
            del st.stack[-3:]
            st.stack.append(Entry(s, owned=True))
            if arg.owned:
                lf.release(instr, [v])
            return True

        return False

    def _weakref_new(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        arg = st.stack[-1]
        if isinstance(arg.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            arg = st.stack[-1] = lf.as_object(arg)
        ref = lf.emit(self._l.arena.alloc(
            WeakrefNew,
            args=[arg.value],
            instr=instr,
            type=weakref.ReferenceType,
            state=lf.frame_state(instr),
        ))
        del st.stack[-3:]
        st.stack.append(Entry(ref, owned=True))
        if arg.owned:
            lf.release(instr, [arg.value])
        return True

    def _getattr_method(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        """
        Fused `getattr(obj, name)(*args, **kwargs)` or `getattr(obj, name)(a, b)`: when followed in the same block by
        pure argument setup and `CALL` or `CALL_FUNCTION_EX` (with virtual or elidable empty kwargs), resolve the
        method directly in pure C without allocating a `PyMethodObject`.
        """

        lf = self._l
        st = lf.state
        obj_e, name_e = st.stack[-2], st.stack[-1]
        if (
            obj_e.value.rep is not Rep.REF or
            obj_e.local is not None or
            isinstance(obj_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
            name_e.value.rep is not Rep.REF or
            name_e.local is not None or
            isinstance(name_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        name_cls = lf.known_type(name_e.value)
        if name_cls is not None and name_cls is not str:
            return False
        cur = lf.next_in_block(instr)
        if cur is None or cur.opinfo.name != 'PUSH_NULL':
            return False
        rel = 1
        # Track whether the CALL_FUNCTION_EX arguments and kwargs can be consumed without syncing `VirtualBoundMethod`.
        saw_ex_args = False
        saw_ex_kw = False
        matched = False
        for _ in range(12):
            cur = lf.next_in_block(cur)
            if cur is None:
                break
            opname = cur.opinfo.name
            if opname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
                lv = st.locals[cur.oparg]
                if lv is None or lv is SAFE:
                    if rel == 1:
                        saw_ex_args = True

                elif not isinstance(lv, Value):
                    break

                elif rel == 1 and isinstance(lv, VirtualTuple):
                    if len(lv.args) <= 8 and all(a.rep not in NUMBERS for a in lv.args):
                        saw_ex_args = True

                elif rel == 1 and lv.rep is Rep.REF and not isinstance(lv, (VirtualEmptyDict, VirtualBoundMethod)):
                    saw_ex_args = True

                elif lv.rep is not Rep.REF or isinstance(lv, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
                    break

                rel += 1

            elif opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                lv1, lv2 = st.locals[cur.oparg >> 4], st.locals[cur.oparg & 15]
                if not (
                    (lv1 is None or lv1 is SAFE or (isinstance(lv1, Value) and lv1.rep is Rep.REF)) and
                    (lv2 is None or lv2 is SAFE or (isinstance(lv2, Value) and lv2.rep is Rep.REF))
                ):
                    break

                rel += 2

            elif opname in ('LOAD_CONST', 'LOAD_SMALL_INT', 'LOAD_COMMON_CONSTANT', 'PUSH_NULL'):
                if opname == 'PUSH_NULL' and rel == 2:
                    saw_ex_kw = True
                rel += 1

            elif opname == 'BUILD_MAP' and cur.oparg == 0:
                if rel == 2 and saw_ex_args and lf.can_elide_empty_kwargs(cur):
                    matched = True
                break

            elif opname == 'CALL_FUNCTION_EX':
                matched = rel == 3 and saw_ex_args and saw_ex_kw
                break

            elif opname == 'CALL':
                matched = rel == cur.oparg + 1
                break

            else:
                break

        if not matched:
            return False
        state = lf.frame_state(instr)
        if guard_callee is not None:
            held_e, expected = guard_callee
            lf.emit(self._l.arena.alloc(GuardIs, args=[held_e.value], obj=expected, state=state))

        fn = lf.emit(self._l.arena.alloc(ResolveMethod, args=[obj_e.value, name_e.value], state=state))
        vbm = lf.emit(self._l.arena.alloc(VirtualBoundMethod, args=[fn, obj_e.value], obj_owned=obj_e.owned))
        del st.stack[-4:]
        st.stack.append(Entry(vbm, owned=False))
        if guard_callee is not None and guard_callee[0].owned:
            lf.emit(self._l.arena.alloc(Close, args=[guard_callee[0].value]))
        if name_e.owned:
            lf.release(instr, [name_e.value])
        return True

    def _call_arg0_impure_tuple(self, offset: int) -> bool:
        lf = self._l
        seen_raw = lf.profile.read(OperandTypes, offset)
        if seen_raw is not None and len(seen_raw) >= 1 and seen_raw[0].impure_tuple:
            return True
        cal = lf.profile.read(Callees, offset)
        return cal is not None and cal.arg0_impure_tuple

    def _allow_pure_call_key(self, instr: DecodedInstr, key_e: Entry) -> bool:
        lf = self._l
        if self._call_arg0_impure_tuple(instr.offset):
            return False
        key_cls = lf.known_type(key_e.value)
        if key_cls is not None:
            return is_pure_or_tuple_key_cls(key_cls)
        seen_ops = lf.profile.operand_types(instr.offset)
        obs_cls = seen_ops[0] if seen_ops else None
        cal = lf.profile.read(Callees, instr.offset)
        if obs_cls is None and cal is not None:
            obs_cls = cal.arg0_cls
        if obs_cls is not None:
            return is_pure_or_tuple_key_cls(obs_cls)
        seen_raw = lf.profile.read(OperandTypes, instr.offset)
        if (
            not lf.speculates or
            (lf.inline is not None and isinstance(lf.profile, EmptyProfile)) or
            (cal is not None and cal.kind == 'never') or
            (seen_raw is not None and len(seen_raw) >= 1 and seen_raw[0].types == 0)
        ):
            return False
        return True

    def _dict_get(self, instr: DecodedInstr, *, frozen: bool = False) -> bool:
        lf = self._l
        st = lf.state
        nargs = instr.oparg
        n_in = nargs + 2
        recv = st.stack[-n_in + 1]
        key_e = st.stack[-n_in + 2]
        want_cls = frozendict if frozen else dict
        if recv.value.rep is not Rep.REF or recv.local is not None or lf.known_type(recv.value) is not want_cls:
            return False
        if (
                not self._call_arg0_impure_tuple(instr.offset) and
                isinstance(key_e.value, VirtualTuple) and len(key_e.value.args) == 2
        ):
            k0_v, k1_v = key_e.value.args
            k0_cls = lf.known_type(k0_v)
            k1_cls = lf.known_type(k1_v)
            if (
                    k0_v.rep is Rep.REF and k1_v.rep is Rep.REF and not isinstance(
                        k0_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod),
                    ) and not isinstance(
                        k1_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod),
                    ) and (k0_cls is None or is_pure_key_cls(k0_cls)) and (k1_cls is None or is_pure_key_cls(k1_cls))
            ):
                if nargs == 1:
                    def_e = Entry(lf.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE)))
                else:
                    def_e = st.stack[-1] = lf.as_object(st.stack[-1])
                val = lf.emit(self._l.arena.alloc(
                    DictLookupTuple2,
                    mode='get',
                    frozen=frozen,
                    k0_cls=k0_cls,
                    k1_cls=k1_cls,
                    args=[recv.value, k0_v, k1_v, def_e.value],
                    state=lf.frame_state(instr),
                ))
                del st.stack[-n_in:]
                st.stack.append(Entry(val, owned=True))
                lf.release(instr, [e.value for e in (recv, def_e) if e.owned and e.value.rep is Rep.REF])
                return True

        if isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        use_int_key = key_e.value.rep is Rep.INT
        if not use_int_key and not self._allow_pure_call_key(instr, key_e):
            return False
        if not use_int_key and (key_e.value.rep is not Rep.REF or key_e.local is not None):
            key_e = st.stack[-n_in + 2] = lf.as_object(key_e)

        if nargs == 1:
            def_e = Entry(lf.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE)))
        else:
            def_e = st.stack[-1] = lf.as_object(st.stack[-1])

        val = lf.emit(self._l.arena.alloc(
            DictGet,
            args=[recv.value, key_e.value, def_e.value],
            frozen=frozen,
            state=lf.frame_state(instr),
        ))
        del st.stack[-n_in:]
        st.stack.append(Entry(val, owned=True))
        lf.release(instr, [e.value for e in (recv, key_e, def_e) if e.owned and e.value.rep is Rep.REF])
        return True

    def _dict_pop(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        nargs = instr.oparg
        n_in = nargs + 2
        recv = st.stack[-n_in + 1]
        key_e = st.stack[-n_in + 2]
        if recv.value.rep is not Rep.REF or recv.local is not None or lf.known_type(recv.value) is not dict:
            return False
        if isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        if not self._allow_pure_call_key(instr, key_e):
            return False
        if key_e.value.rep is not Rep.REF or key_e.local is not None:
            key_e = st.stack[-n_in + 2] = lf.as_object(key_e)

        if nargs == 1:
            args = [recv.value, key_e.value]
            rel_entries: tuple[Entry, ...] = (recv, key_e)
        else:
            def_e = st.stack[-1] = lf.as_object(st.stack[-1])
            args = [recv.value, key_e.value, def_e.value]
            rel_entries = (recv, key_e, def_e)

        val = lf.emit(self._l.arena.alloc(DictPop, args=args, has_default=nargs == 2, state=lf.frame_state(instr)))
        del st.stack[-n_in:]
        st.stack.append(Entry(val, owned=True))
        if lf.inline is not None:
            lf.inline.done = True
        lf.release(instr, [e.value for e in rel_entries if e.owned and e.value.rep is Rep.REF])
        return True

    def _object_setattr(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        lf = self._l
        st = lf.state
        body = lf.inline
        if body is not None and body.resumed is None:
            return False
        owner, name_e, val_e = st.stack[-3], st.stack[-2], st.stack[-1]
        if not (isinstance(name_e.value, Const) and type(name_e.value.obj) is str):
            return False
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        cls = lf.known_type(owner.value)
        if cls is None and body is None:
            cal = lf.profile.read(Callees, instr.offset)
            cls = cal.arg0_cls if cal is not None else None

        if cls is None:
            return False
        iname = sys.intern(name_e.value.obj)
        planned = _rt.plan_field_store(cls, iname, True)
        if planned is None:
            mplan = plan_member_store(cls, iname, via_object_setattr=True)
            if mplan is None or not can_unbox_for_member(lf, val_e, mplan.kind):
                return False
            state = lf.frame_state(instr)
            if guard_callee is not None:
                gc_e, gc_obj = guard_callee
                lf.emit(self._l.arena.alloc(GuardIs, args=[gc_e.value], obj=gc_obj, state=state))
                lf.pin(gc_obj)
            lf.guard_type(owner.value, cls, mplan.version, state)
            raw_val = unbox_for_member(lf, val_e, mplan.kind, state)
            lf.emit(self._l.arena.alloc(
                StoreMember,
                args=[owner.value, raw_val],
                offset=mplan.offset,
                kind=mplan.kind,
                attr=iname,
                cls=cls,
                via_object_setattr=True,
                state=state if mplan.kind in MEMBER_STORE_LEAVES else None,
            ))
            lf.pin(cls)
            del st.stack[-5:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
            if body is not None and not (not body.in_loop and owner.value is body.ctor_inst):
                body.done = True
            rel_m: list[Value | None] = [
                e.value for e in (owner, val_e) if e.owned and e.value.rep is Rep.REF
            ]
            if guard_callee is not None and guard_callee[0].owned:
                rel_m.append(guard_callee[0].value)
            if rel_m:
                lf.release(instr, rel_m)
            return True

        if val_e.local is not None:
            return False
        kind, version, offset = planned
        slot = kind == 'slot'
        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            lf.emit(self._l.arena.alloc(GuardIs, args=[gc_e.value], obj=gc_obj, state=lf.frame_state(instr)))
            lf.pin(gc_obj)

        rel_inputs = [owner.value] if owner.owned else []
        if guard_callee is not None and guard_callee[0].owned:
            rel_inputs.append(guard_callee[0].value)

        if body is not None:
            if val_e.value.rep is not Rep.REF or isinstance(val_e.value, (VirtualTuple, VirtualEmptyDict)):
                st.stack[-1] = val_e = lf.as_object(val_e)
            steal = val_e.owned and val_e.value is not owner.value
            if val_e.owned and not steal:
                rel_inputs.append(val_e.value)
            was = lf.emit(self._l.arena.alloc(
                StoreField,
                args=[owner.value, val_e.value],
                instr=instr,
                version=version,
                offset=offset,
                slot=slot,
                keeps=True,
                owned=steal,
                rep=Rep.REF,
                state=lf.frame_state(instr),
            ))
            lf.pin(cls)
            del st.stack[-5:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
            if not (not body.in_loop and owner.value is body.ctor_inst):
                body.done = True
            if body.in_loop:
                lf.release(instr, [was, *rel_inputs])
            else:
                body.deferred.append(was)
                lf.release(instr, rel_inputs)

            return True

        if val_e.value.rep is not Rep.REF or isinstance(val_e.value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-1] = val_e = lf.as_object(val_e)
        steal = val_e.owned and val_e.value is not owner.value
        if val_e.owned and not steal:
            rel_inputs.append(val_e.value)
        was = lf.emit(self._l.arena.alloc(
            StoreField,
            args=[owner.value, val_e.value],
            instr=instr,
            version=version,
            offset=offset,
            slot=slot,
            keeps=True,
            owned=steal,
            rep=Rep.REF,
            state=lf.frame_state(instr),
        ))
        lf.pin(cls)
        del st.stack[-5:]
        st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
        lf.release(instr, [was, *rel_inputs])
        return True

    def _object_delattr(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        lf = self._l
        st = lf.state
        if not lf.can_call_out(instr):
            return False
        owner, name_e = st.stack[-2], st.stack[-1]
        if not (isinstance(name_e.value, Const) and type(name_e.value.obj) is str):
            return False
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        cls = lf.known_type(owner.value)
        if cls is None and lf.inline is None:
            cal = lf.profile.read(Callees, instr.offset)
            cls = cal.arg0_cls if cal is not None else None

        if cls is None:
            return False
        attr = sys.intern(name_e.value.obj)
        plan = plan_delete_via_object(cls, attr)
        if plan is None:
            return False

        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            lf.emit(self._l.arena.alloc(GuardIs, args=[gc_e.value], obj=gc_obj, state=lf.frame_state(instr)))
            lf.pin(gc_obj)

        lf.call_out()
        owner = st.stack[-2]
        then = lf.after(instr)
        state = lf.frame_state(instr, next_instr=then)
        lf.guard_type(owner.value, cls, plan.version, state)
        lf.pin(attr)
        res = lf.emit(self._l.arena.alloc(
            DeleteField,
            args=[owner.value],
            instr=instr,
            attr=attr,
            offset=plan.offset,
            valid_offset=plan.valid_offset,
            consumed=4,
            via_object_delattr=True,
            rep=Rep.REF,
            type=_NONE_TYPE,
            state=state,
        ))
        del st.stack[-4:]
        st.stack.append(Entry(res, owned=False))
        rel = [owner.value] if owner.owned else []
        if guard_callee is not None and guard_callee[0].owned:
            rel.append(guard_callee[0].value)
        if rel:
            lf.release(instr, rel)
        lf.ran_python(then)
        return True

    def _bool_of(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        x = st.stack[-1]
        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=bool(x.value.args), type=bool))))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=False, type=bool))))
            return True

        if x.value.rep is Rep.INT:
            flag = lf.emit(self._l.arena.alloc(
                IntCompare, cond='ne', args=[x.value, lf.emit(self._l.arena.alloc(ConstInt, value=0))],
            ))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(BoxBool, args=[flag]))))
            return True

        if x.value.rep is Rep.BOOL:
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(BoxBool, args=[x.value]))))
            return True

        if x.value.rep is not Rep.REF or x.local is not None:
            return False

        if is_truthy_or_none(x.value):
            flag = lf.emit(self._l.arena.alloc(BoolNot, args=[lf.emit(self._l.arena.alloc(IsNone, args=[x.value]))]))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(BoxBool, args=[flag]))))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        cls = lf.known_type(x.value)
        if cls is None and lf.inline is None and not lf.observed:
            cal = lf.profile.read(Callees, instr.offset)
            arg_cls = cal.arg0_cls if cal is not None else None
            if arg_cls is _NONE_TYPE:
                lf.emit(self._l.arena.alloc(GuardIs, args=[x.value], obj=None, state=lf.frame_state(instr)))
                cls = _NONE_TYPE

            elif arg_cls is bool or (arg_cls is not None and arg_cls in TRUTHS):
                ver = _rt.type_version(arg_cls)
                if ver:
                    lf.guard_type(x.value, arg_cls, ver, lf.frame_state(instr))
                    cls = arg_cls

        if cls is bool:
            del st.stack[-3:]
            st.stack.append(x)
            return True

        if cls is _NONE_TYPE:
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=False, type=bool))))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        if cls in TRUTHS:
            flag = lf.emit(self._l.arena.alloc(Truth, kind=cls, args=[x.value]))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(BoxBool, args=[flag]))))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        return False

    def _len_of(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        x = st.stack[-1]
        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(ConstInt, value=len(x.value.args)))))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(ConstInt, value=0))))
            return True

        def _len_kind(c: type | None) -> type | None:
            if c is None:
                return None
            if c in _LENGTHS:
                return c
            if issubclass(c, list) and getattr(c, '__len__', None) is list.__len__:
                return list
            if issubclass(c, tuple) and getattr(c, '__len__', None) is tuple.__len__:
                return tuple
            return None

        cls = lf.known_type(x.value)
        kind = _len_kind(cls)
        target_cls = cls
        if kind is None and not lf.observed:
            if target_cls is None:
                cal = lf.profile.read(Callees, instr.offset)
                target_cls = cal.arg0_cls if cal is not None else None
            if target_cls is not None:
                arg_kind = _len_kind(target_cls)
                if arg_kind is not None:
                    ver = _rt.type_version(target_cls)
                    if ver:
                        lf.guard_type(x.value, target_cls, ver, lf.frame_state(instr))
                        kind = arg_kind
                elif lf.speculates and lf.can_call_out(instr):
                    dunder = plan_dunder_method(target_cls, '__len__')
                    if dunder is not None and lf.splice(
                            instr,
                            dunder.func,
                            1,
                            3,
                            guard_self=(x.value, target_cls, dunder.version),
                            require_nonneg_int=True,
                    ):
                        lf.pin(target_cls)
                        return True

        if kind is None and lf.inline is None:
            return False  # (at top level, let CallBuiltin len keep its profiled plan when type is unknown)
        length = lf.emit(self._l.arena.alloc(Length, kind=kind, args=[x.value], state=lf.frame_state(instr)))
        del st.stack[-3:]
        st.stack.append(Entry(length))
        if x.owned:
            lf.release(instr, [x.value])
        return True

    def _type_of(self, instr: DecodedInstr, callee: Entry | None = None) -> bool:
        lf = self._l
        st = lf.state
        x = st.stack[-1]
        if x.value.rep is Rep.INT:
            num_cls: type | None = int
        elif x.value.rep is Rep.FLOAT:
            num_cls = float
        elif x.value.rep is Rep.BOOL:
            num_cls = bool
        else:
            num_cls = None
        if num_cls is not None:
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=num_cls, type=type))))
            if callee is not None and callee.owned:
                lf.emit(self._l.arena.alloc(Close, args=[callee.value]))
            return True

        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=tuple, type=type))))
            if callee is not None and callee.owned:
                lf.emit(self._l.arena.alloc(Close, args=[callee.value]))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=dict, type=type))))
            if callee is not None and callee.owned:
                lf.emit(self._l.arena.alloc(Close, args=[callee.value]))
            return True

        known = lf.known_type(x.value)
        if known is None and isinstance(x.value, Const) and type(x.value.obj) is type:
            # A class whose metaclass is `type` cannot have its `__class__` reassigned in CPython.
            known = type

        if known is not None:
            lf.pin(known)
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=known, type=type))))
            if callee is not None and callee.owned:
                lf.emit(self._l.arena.alloc(Close, args=[callee.value]))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        found = lf.emit(self._l.arena.alloc(TypeOf, args=[x.value]))
        del st.stack[-3:]
        st.stack.append(Entry(found, owned=True))
        if callee is not None and callee.owned:
            lf.emit(self._l.arena.alloc(
                Close, args=[callee.value],
            ))  # (`type`, by the guard: giving it up runs nothing)
        if x.owned:
            lf.release(instr, [x.value])
        return True

    def _weakref_get(self, instr: DecodedInstr) -> bool:
        """A weak reference called with nothing: what it refers to, or None (`self._owner()`)."""

        lf = self._l
        st = lf.state
        ref = st.stack[-2]
        version = _rt.type_version(weakref.ref)
        if ref.value.rep is not Rep.REF or ref.local is not None or not version:
            return False
        lf.guard_type(ref.value, weakref.ref, version, lf.frame_state(instr))
        got = lf.emit(self._l.arena.alloc(WeakrefGet, args=[ref.value]))
        del st.stack[-2:]
        st.stack.append(Entry(got, owned=True))
        if ref.owned:
            lf.release(instr, [ref.value])
        return True

    def _guard_abc_types(self, origin: type, state: FrameState) -> bool:
        lf = self._l
        meta_ver = _rt.type_version(abc.ABCMeta)
        abc_ver = _rt.type_version(origin)
        if not meta_ver or not abc_ver:
            return False
        lf.emit(self._l.arena.alloc(
            GuardClassVersion,
            args=[lf.emit(self._l.arena.alloc(Const, obj=abc.ABCMeta))],
            version=meta_ver,
            state=state,
        ))
        lf.emit(self._l.arena.alloc(
            GuardClassVersion, args=[lf.emit(self._l.arena.alloc(Const, obj=origin))], version=abc_ver, state=state,
        ))
        lf.pin(abc.ABCMeta)
        lf.pin(origin)
        return True

    def _kept(self, asked: Value, state: FrameState) -> tuple[bool, bool, tuple[type, ...]]:
        """
        Whether what `isinstance` is asked about is one thing at this site, and of the kind a site keeps its
        answers for (ops.IsInstance.cached / abc_cached): a constant; or a global that is such a thing now -
        `SCALAR_TYPES = (str, int, float)`, `ta.Mapping`, `ta.Sequence` - held to being that very object by a guard.
        Returns `(cached, abc_cached, exact_types)`.
        """

        lf = self._l
        if isinstance(asked, Const):
            if _plain_classes(asked.obj):
                return True, False, _exact_plain_types(asked.obj)

            if (ak := _abc_or_sga_kind(asked.obj)) is not None:
                if ak[0] == 'abc' and self._guard_abc_types(ak[1], state):
                    return False, True, ()

                if ak[0] == 'sga_abc' and (lay := _rt.sga_origin_layout()) is not None:
                    if self._guard_abc_types(ak[1], state):
                        sga_ver, val_off, valid_off = lay
                        lf.guard_type(asked, type(asked.obj), sga_ver, state)
                        lf.emit(self._l.arena.alloc(
                            GuardFieldIs,
                            args=[asked],
                            offset=val_off,
                            valid_offset=valid_off,
                            obj=ak[1],
                            state=state,
                        ))
                        return False, True, ()

            return False, False, ()

        if isinstance(asked, ReadGlobal):
            now = asked.globals.get(asked.global_name, asked.builtins.get(asked.global_name))
            if _plain_classes(now):
                lf.emit(self._l.arena.alloc(GuardIs, args=[asked], obj=now, state=state))
                lf.pin(now)
                return True, False, _exact_plain_types(now)

            if (ak := _abc_or_sga_kind(now)) is not None:
                if ak[0] == 'abc' and _rt.type_version(abc.ABCMeta) and _rt.type_version(ak[1]):
                    lf.emit(self._l.arena.alloc(GuardIs, args=[asked], obj=now, state=state))
                    lf.pin(now)
                    self._guard_abc_types(ak[1], state)
                    return False, True, ()

                if (
                        ak[0] == 'sga_abc' and
                        (lay := _rt.sga_origin_layout()) is not None and
                        _rt.type_version(abc.ABCMeta) and _rt.type_version(ak[1])
                ):
                    sga_ver, val_off, valid_off = lay
                    lf.emit(self._l.arena.alloc(GuardIs, args=[asked], obj=now, state=state))
                    lf.pin(now)
                    self._guard_abc_types(ak[1], state)
                    lf.guard_type(asked, type(now), sga_ver, state)
                    lf.emit(self._l.arena.alloc(
                        GuardFieldIs,
                        args=[asked],
                        offset=val_off,
                        valid_offset=valid_off,
                        obj=ak[1],
                        state=state,
                    ))
                    return False, True, ()

        return False, False, ()

    def _is_instance(self, instr: DecodedInstr) -> bool:
        _ensure_abc_setup()
        lf = self._l
        st = lf.state
        if isinstance(st.stack[-2].value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-2] = lf.as_object(st.stack[-2])
        if isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-1] = lf.as_object(st.stack[-1])

        if not lf.observed:
            obj, cls = st.stack[-2], st.stack[-1]
            obj_t: type | None
            if obj.value.rep is Rep.INT:
                obj_t = int
            elif obj.value.rep is Rep.FLOAT:
                obj_t = float
            elif obj.value.rep is Rep.BOOL:
                obj_t = bool
            else:
                obj_t = lf.known_type(obj.value)
            if obj_t is not None and isinstance(cls.value, Const):
                target_cls = cls.value.obj
                plain_target = (
                    type(target_cls) is type or
                    (type(target_cls) is tuple and all(type(c) is type for c in target_cls))
                )
                if plain_target:
                    ans = issubclass(obj_t, target_cls)
                    if ans or obj_t in IMMUTABLE_TYPES:
                        answer = lf.emit(self._l.arena.alloc(ConstBool, value=ans))
                        del st.stack[-4:]
                        st.stack.append(Entry(answer))
                        lf.release(
                            instr,
                            [e.value for e in (obj, cls) if e.owned and e.value.rep is Rep.REF],
                        )
                        return True

        if st.stack[-2].value.rep is not Rep.REF:
            return False

        if lf.inline is not None:
            # In a body with no frame nothing may run: the answer where it is to be had without (the type itself,
            # what the runtime remembers), and the body's way out where it is not.
            obj, cls = st.stack[-2], st.stack[-1]
            state = lf.frame_state(instr)
            cached, abc_cached, exact_types = self._kept(cls.value, state)
            answer = lf.emit(self._l.arena.alloc(
                IsInstanceKnown,
                args=[obj.value, cls.value],
                cached=cached,
                abc_cached=abc_cached,
                exact_types=exact_types,
                state=state,
            ))
            del st.stack[-4:]
            st.stack.append(Entry(answer))
            lf.release(instr, [e.value for e in (obj, cls) if e.owned])
            return True

        if lf.observed:
            # (its answer is a flag of this code's own, and its common way stores nothing: code that reads the
            # stack back from the frame after it would find neither - there it stays the call it is)
            return False

        lf.call_out()
        obj, cls = st.stack[-2], st.stack[-1]
        state = lf.frame_state(instr)
        cached, abc_cached, exact_types = self._kept(cls.value, state)
        answer = lf.emit(self._l.arena.alloc(
            IsInstance,
            args=[obj.value, cls.value],
            instr=instr,
            cached=cached,
            abc_cached=abc_cached,
            exact_types=exact_types,
            state=state,
        ))
        del st.stack[-4:]
        st.stack.append(Entry(answer))
        lf.release(instr, [e.value for e in (obj, cls) if e.owned])
        lf.ran_python(lf.after(instr))
        return True

    def _is_subclass(self, instr: DecodedInstr) -> bool:
        _ensure_abc_setup()
        lf = self._l
        st = lf.state
        if isinstance(st.stack[-2].value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-2] = lf.as_object(st.stack[-2])
        if isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-1] = lf.as_object(st.stack[-1])

        if lf.inline is not None:
            derived, cls = st.stack[-2], st.stack[-1]
            state = lf.frame_state(instr)
            answer = lf.emit(self._l.arena.alloc(IsSubclassKnown, args=[derived.value, cls.value], state=state))
            del st.stack[-4:]
            st.stack.append(Entry(answer))
            lf.release(instr, [e.value for e in (derived, cls) if e.owned])
            return True

        if lf.observed:
            return False
        lf.call_out()
        derived, cls = st.stack[-2], st.stack[-1]
        state = lf.frame_state(instr)
        answer = lf.emit(self._l.arena.alloc(IsSubclass, args=[derived.value, cls.value], instr=instr, state=state))
        del st.stack[-4:]
        st.stack.append(Entry(answer))
        lf.release(instr, [e.value for e in (derived, cls) if e.owned])
        lf.ran_python(lf.after(instr))
        return True

    # the calls that are calls

    def call_kw(self, instr: DecodedInstr) -> bool:
        """CALL_KW: the runtime's call, which binds the keywords (the window's last entry is their names)."""

        lf = self._l
        st = lf.state
        n_in = instr.oparg + 3
        if not lf.can_call_out(instr) or len(st.stack) < n_in:
            return False
        lf.call_out()
        window = st.stack[len(st.stack) - n_in:]
        then = lf.after(instr)
        callee_kw, recv_kw, kw_names = window[0].value, window[1].value, window[-1].value
        has_self_kw = self._has_self(recv_kw)
        op_kw: Call
        if (
            not lf.observed and
            isinstance(callee_kw, Const) and
            has_self_kw is not None and
            isinstance(kw_names, Const) and
            (kw_kind := _ll_kw_builtin_kind(callee_kw.obj, has_self_kw, instr.oparg, kw_names.obj)) is not None
        ):
            op_kw = self._l.arena.alloc(
                CallBuiltin,
                kind=kw_kind,
                func_addr=id(callee_kw.obj),
                sure=True,
                kw=True,
                type=_LL_BUILTIN_TYPES.get(kw_kind),
                args=[e.value for e in window],
                instr=instr,
                state=lf.frame_state(instr, next_instr=then),
                observed=False,
            )
        else:
            op_kw = self._l.arena.alloc(
                Call,
                args=[e.value for e in window], instr=instr,
                state=lf.frame_state(instr, next_instr=then),
                observed=lf.observed,
                kw=True,
            )

        result = lf.emit(op_kw)
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(result, owned=True))
        if lf.inline is not None or isinstance(op_kw, CallBuiltin):
            lf.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        if lf.inline is None:
            lf.emit(self._l.arena.alloc(CheckBreaker, instr=instr, state=lf.frame_state(then)))
        lf.ran_python(then)
        return True

    def call(
            self,
            instr: DecodedInstr,
            *,
            speculate: bool = True,
            known_fn: types.FunctionType | None = None,
    ) -> bool:
        """
        CALL with positional arguments, as a call instruction of the graph's own. `speculate` False: at a site a
        storm named - nothing that leaves where the callable is not the one it was.
        """

        lf = self._l
        plans = self._plans
        st = lf.state
        nargs = instr.oparg
        n_in = nargs + 2
        many = nargs > _C_ARGS_MAX  # (more than a C call is made with: a plain call, the window the frame's)
        if len(st.stack) < n_in:
            return False
        # (asked before the frame is put in order for the call: what is known of the receiver's type holds up to it)
        callee, receiver = lf.settle(n_in), lf.settle(n_in - 1)

        # Constant-format `struct.{pack,pack_into,unpack,unpack_from}` / `Struct.{...}` lowered directly to scalar
        # HIR ops + `VirtualTuple` (zero `_struct` C call, zero `BoxInt`, zero 1-tuple allocation on `unpack(...)[0]`).
        if (
            speculate and
            not lf.observed and
            isinstance(callee, Const) and
            (lf.inline is None or lf.inline.resumed is not None) and
            self._struct_call(instr, callee, receiver)
        ):
            return True

        target = None if many else self._c_target(callee, receiver, nargs)

        # Pure non-callback C calls (e.g. array.array, list.pop, StringIO.write, str.startswith,
        # encode_basestring_ascii, Pattern.match, Match.end, abc.get_cache_token): zero frame sync, zero callee-frame
        # push on hot path, zero callout budget consumed; cold error path still pushes the exact callee frame.
        pure_target = target
        if (
            pure_target is None and
            not many and
            isinstance(callee, Const) and
            isinstance(receiver, Null) and
            (
                callee.obj in (array.array, bytes, bytearray) or
                (callee.obj is range and lf.inline is None)
            )
        ):
            pure_target = CTarget(0, _OBJ.meth_fastcall | _OBJ.meth_keywords, id(callee.obj), 0)
        if (
            pure_target is not None and
            not lf.observed and
            isinstance(callee, Const) and
            (lf.inline is None or lf.inline.resumed is not None)
        ):
            arg_entries = st.stack[len(st.stack) - nargs:] if nargs else []
            arg_types = tuple(lf.taken_for(e, None) for e in arg_entries)
            arg_vals = tuple(e.value for e in arg_entries)
            obs_args = self._observed_call_args(instr.offset, nargs) if speculate and nargs else ()
            info = _pure_c_info(
                callee.obj,
                arg_types,
                arg_vals=arg_vals,
                allow_guards=speculate,
                observed_args=obs_args,
            )
            if info is not None:
                mutates, ret_type, arg_guards = info
                base_idx = len(st.stack) - n_in
                for idx in range(base_idx, len(st.stack)):
                    st.stack[idx] = lf.as_object(st.stack[idx])
                window = st.stack[base_idx:]
                then = lf.after(instr)
                if target is None:
                    lf.pin(callee.obj)
                ll_helper = _PURE_C_LL_HELPERS.get((callee.obj, nargs))
                result = lf.emit(self._l.arena.alloc(
                    CallC,
                    method=pure_target.self_addr is None,
                    target=pure_target,
                    pure=True,
                    mutates=mutates,
                    ll_helper=ll_helper,
                    arg_guards=arg_guards,
                    args=[e.value for e in window],
                    instr=instr,
                    state=lf.frame_state(instr, next_instr=then),
                    observed=False,
                    type=ret_type,
                ))
                del st.stack[base_idx:]
                st.stack.append(Entry(result, owned=True))
                if mutates and lf.inline is not None:
                    lf.inline.done = True
                lf.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
                return True

        # Dynamic bound pure C methods (e.g. `self._fp_read(n)`, `self._fp_write(b)`, `append(x)`): the bound
        # `PyCFunctionObject`/`PyCMethodObject` instance varies per receiver, while its static `PyMethodDef*` (`m_ml`)
        # is constant and already recorded by `Callees`. Guard `ob_type` + `m_ml` + `receiver is NULL` + `arg_guards`,
        # load `m_self` directly, and invoke the C function without frame sync or callee-frame push (frameless-safe).
        if (
            target is None and
            not many and
            speculate and
            not lf.observed and
            not isinstance(callee, Const) and
            (lf.inline is None or lf.inline.resumed is not None)
        ):
            cal = lf.profile.read(Callees, instr.offset)
            if (
                cal is not None and
                cal.kind == 'builtin' and
                (bentry := _PURE_BOUND_ML_MAP.get(cal.addr)) is not None
            ):
                bdescr, btarget = bentry
                bflags = btarget.flags
                if (
                    bflags in (
                        _OBJ.meth_fastcall,
                        _OBJ.meth_fastcall | _OBJ.meth_keywords,
                        _OBJ.meth_method | _OBJ.meth_fastcall | _OBJ.meth_keywords,
                    ) or
                    (bflags == _OBJ.meth_o and nargs == 1) or
                    (bflags == _OBJ.meth_noargs and nargs == 0)
                ):
                    arg_entries = st.stack[len(st.stack) - nargs:] if nargs else []
                    arg_types = tuple(lf.taken_for(e, None) for e in arg_entries)
                    arg_vals = tuple(e.value for e in arg_entries)
                    obs_args = self._observed_call_args(instr.offset, nargs, cal=cal) if nargs else ()
                    info = _pure_c_info(bdescr, arg_types, arg_vals=arg_vals, allow_guards=True, observed_args=obs_args)
                    if info is not None:
                        mutates, ret_type, arg_guards = info
                        base_idx = len(st.stack) - n_in
                        for idx in range(base_idx, len(st.stack)):
                            st.stack[idx] = lf.as_object(st.stack[idx])
                        window = st.stack[base_idx:]
                        then = lf.after(instr)
                        lf.pin(bdescr)
                        result = lf.emit(self._l.arena.alloc(
                            CallC,
                            method=False,
                            target=btarget,
                            pure=True,
                            mutates=mutates,
                            ll_helper=_PURE_C_LL_HELPERS.get((bdescr, nargs)),
                            arg_guards=arg_guards,
                            bound_descr=bdescr,
                            bound_ml=cal.addr,
                            args=[e.value for e in window],
                            instr=instr,
                            state=lf.frame_state(instr, next_instr=then),
                            observed=False,
                            type=ret_type,
                        ))
                        del st.stack[base_idx:]
                        st.stack.append(Entry(result, owned=True))
                        if mutates and lf.inline is not None:
                            lf.inline.done = True
                        lf.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
                        return True

        # Fast `object.__new__(Cls)` -> inline `AllocInstance(Cls)` (e.g. `LineStart.__new__(LineStart)` in
        # `.clone()` / `__copy__`): enables lock-free `StoreField(fresh=True)`, framelessness, and splicing.
        if (
            speculate and
            nargs == 1 and
            not lf.observed and
            isinstance(callee, Const) and
            callee.obj is object.__new__ and
            isinstance(receiver, Null)
        ):
            cls_e = st.stack[-1]
            if isinstance(cls_e.value, Const) and type(cls_e.value.obj) is type:
                cls_t = cls_e.value.obj
                if _rt.plan_ctor_alloc(cls_t) and (ver := _rt.type_version(cls_t)):
                    state = lf.frame_state(instr)
                    lf.emit(self._l.arena.alloc(GuardClassVersion, args=[cls_e.value], version=ver, state=state))
                    lf.pin(cls_t)
                    inst = lf.emit(self._l.arena.alloc(AllocInstance, cls=cls_t, version=ver, instr=instr, state=state))
                    del st.stack[-n_in:]
                    st.stack.append(Entry(inst, owned=True))
                    st.types[inst] = TypeFact(cls_t, ver)
                    return True

        # Pure free-threaded binary search for `bisect.bisect_right` / `bisect.bisect_left` on `tuple[int]`/`list[int]`:
        if (
            speculate and
            nargs == 2 and
            not lf.observed and
            isinstance(callee, Const) and
            isinstance(receiver, Null) and
            callee.obj in (bisect.bisect_right, bisect.bisect_left) and
            (lf.inline is None or lf.inline.resumed is not None)
        ):
            base_idx = len(st.stack) - n_in
            lst_e = st.stack[-2]
            x_e = st.stack[-1]
            if (
                lst_e.value.rep is Rep.REF and
                not isinstance(lst_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                lf.known_type(lst_e.value) in (None, list, tuple) and
                (
                    x_e.value.rep is Rep.INT or
                    (
                        x_e.value.rep is Rep.REF and
                        not isinstance(x_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                        lf.known_type(x_e.value) in (None, int)
                    )
                )
            ):
                if lst_e.local is not None:
                    lst_e = st.stack[-2] = lf.as_object(lst_e)
                if x_e.value.rep is not Rep.INT and x_e.local is not None:
                    x_e = st.stack[-1] = lf.as_object(x_e)
                state = lf.frame_state(instr)
                x_i64 = lf.int_of(x_e, state)
                window = st.stack[base_idx:]
                res = lf.emit(self._l.arena.alloc(
                    BisectInt,
                    right=(callee.obj is bisect.bisect_right),
                    args=[lst_e.value, x_i64],
                    state=state,
                ))
                del st.stack[base_idx:]
                st.stack.append(Entry(res, owned=False))
                lf.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
                return True

        # Fast cache-hit lookup for 1-arg unbounded `@functools.cache` (`maxsize=None`, `typed=False`):
        # zero tuple allocation, zero Python callbacks, frameless-safe & callsite-specialized on `key_cls`.
        if (
            speculate and
            nargs == 1 and
            not lf.observed and
            isinstance(callee, Const) and
            isinstance(receiver, Null) and
            (lf.inline is None or lf.inline.resumed is not None)
        ):
            lru_lay = lru_cache_layout()
            wobj = callee.obj
            w_any: ta.Any = wobj
            if (
                lru_lay.valid and
                type(wobj) is lru_lay.wrapper_type and
                w_any.cache_info().maxsize is None and
                not w_any.cache_parameters().get('typed') and
                w_any.cache_info().hits > 0
            ):
                base_idx = len(st.stack) - n_in
                for idx in range(base_idx, len(st.stack)):
                    st.stack[idx] = lf.as_object(st.stack[idx])
                window = st.stack[base_idx:]
                arg_cls = lf.known_type(window[2].value)
                if arg_cls not in (str, int):
                    arg_cls = None
                then = lf.after(instr)
                lf.pin(wobj)
                result = lf.emit(self._l.arena.alloc(
                    CallLruCache,
                    wrapper=wobj,
                    key_cls=arg_cls,
                    args=[e.value for e in window],
                    instr=instr,
                    state=lf.frame_state(instr, next_instr=then),
                    observed=False,
                ))
                del st.stack[base_idx:]
                st.stack.append(Entry(result, owned=True))
                lf.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
                return True

        # Pure record constructor (both top-level and inside spliced bodies): runs no Python on its fast path (leaves
        # on miss, pushes callee frame only on cold OOM), skips call_out/CheckBreaker/ran_python and preserves type
        # facts while recording the fresh instance's exact TypeFact.
        record = plans.records.get(instr.offset) if speculate and not many else None
        if (
            record is not None and
            (lf.inline is None or lf.inline.resumed is not None) and
            not lf.observed and
            isinstance(callee, Const) and
            id(callee.obj) == record[0].type_addr and
            isinstance(receiver, Null)
        ):
            base_idx = len(st.stack) - n_in
            for idx in range(base_idx, len(st.stack)):
                st.stack[idx] = lf.as_object(st.stack[idx])
            window = st.stack[base_idx:]
            then = lf.after(instr)
            result = lf.emit(self._l.arena.alloc(
                CallRecord,
                ctor=record[0],
                cell=record[1],
                pure=True,
                type=callee.obj,
                args=[e.value for e in window],
                instr=instr,
                state=lf.frame_state(instr, next_instr=then),
                observed=False,
            ))
            del st.stack[base_idx:]
            st.stack.append(Entry(result, owned=True))
            st.types[result] = TypeFact(callee.obj, record[0].version)
            lf.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
            return True

        if not lf.can_call_out(instr):
            return False

        if (
            isinstance(callee, Const) and
            type(callee.obj) is types.MethodType and
            type(callee.obj.__func__) is types.FunctionType and
            isinstance(receiver, Null)
        ):
            # Constant bound Python method (e.g. a module global or closure cell): unwrap directly into (func, self)
            # so CallKnown can push the function's frame without going through PyMethodObject vectorcall.
            m_func = callee.obj.__func__
            m_self = callee.obj.__self__
            lf.pin(m_func)
            lf.pin(m_self)
            st.stack[-n_in] = Entry(lf.emit(self._l.arena.alloc(Const, obj=m_func, type=fixed_type(m_func))))
            st.stack[-n_in + 1] = Entry(lf.emit(self._l.arena.alloc(Const, obj=m_self, type=fixed_type(m_self))))
            callee, receiver = st.stack[-n_in].value, st.stack[-n_in + 1].value

        builtin = plans.builtin.get(instr.offset) if speculate else None
        if builtin is not None and builtin.kind not in BUILTIN_KINDS:
            builtin = None  # (a kind with no instruction of the graph's: a call like any other)
        dunder = plans.dunder.get(instr.offset) if speculate else None
        if dunder is not None and isinstance(receiver, Null):
            # An instance called (docs/71, docs/82): its type's `__call__` is a plain function, and the call is that
            # function's, the instance its self - what the interpreter comes to through the type's call slot, a
            # bound method and a second call. The type, at its version, vouches for the function; the window's
            # callable and its empty self slot become the function and the instance.
            cls, version, func = dunder
            lf.guard_type(callee, cls, version, lf.frame_state(instr))
            lf.pin(cls)
            lf.pin(func)
            st.stack[-n_in + 1] = st.stack[-n_in]
            st.stack[-n_in] = Entry(lf.emit(self._l.arena.alloc(Const, obj=func, type=fixed_type(func))))
            callee, receiver = st.stack[-n_in].value, st.stack[-n_in + 1].value
            if lf.splice(instr, func, nargs + 1, n_in):
                return True  # (the function is a constant now, as any method found on a type is: its body)
            target = None if many else self._c_target(callee, receiver, nargs)

        has_self_pre = self._has_self(receiver)
        then = lf.after(instr)
        known = plans.known.get(instr.offset) if speculate and not many else None
        if known is None and not many and known_fn is not None:
            known = self._known_for_func(known_fn, nargs)

        if known is None and not many and (speculate or isinstance(callee, Const)):
            # (no plan from what the site was seen to call - and the graph knows what is called all the same: a
            # function found on a type by an instance called or by `super()`, one a closure holds; for a Const
            # function CallKnown has no deopt guard so it stays safe even at despecialized sites)
            known = self._known_function(callee, nargs)

        fl_keep_locals = False
        fl_skip_ub_mask = 0
        if (
            not many and
            not lf.observed and
            lf.inline is None and
            lf.speculates and
            lf.direct_entries and
            then is not None and
            record is None and
            builtin is None and
            target is None and
            not (
                isinstance(callee, Const) and
                has_self_pre is True and
                nargs == 0 and
                callee.obj in (list.sort, list.clear)
            ) and
            not (
                isinstance(callee, Const) and
                has_self_pre is False and
                _ll_builtin_kind(callee.obj, nargs, st.stack[-nargs].value if nargs >= 1 else None) is not None
            ) and
            known is not None and
            not known.is_generator and
            known.expected_self >= 0 and
            has_self_pre is not None and
            has_self_pre == (known.expected_self == 1) and
            0 <= nargs + known.expected_self <= 7 and
            not (
                isinstance(callee, Const) and
                (type(callee.obj) is not types.FunctionType or id(callee.obj.__code__) != known.code_addr)
            ) and
            _rt.state_frameless_status(known.state_addr) != -1
        ):
            fl_keep_locals = True
            cand_ub_pre = lf.state_unboxed_sig(known.state_addr)
            if cand_ub_pre > 0:
                pre_mask, _, pre_np = unpack_unboxed_sig(cand_ub_pre)
                if pre_np == nargs + known.expected_self and pre_mask:
                    fl_skip_ub_mask = pre_mask

        if fl_skip_ub_mask:
            lf.call_out(keep_locals=True, skip_top=n_in)
            base_w = len(st.stack) - n_in
            arg_start = 1 if has_self_pre else 2
            for j in range(n_in):
                ent = st.stack[base_w + j]
                arg_i = j - arg_start
                if arg_i >= 0 and ((fl_skip_ub_mask >> arg_i) & 1) and ent.value.rep is Rep.INT:
                    continue
                st.stack[base_w + j] = lf.as_object(ent)
        else:
            lf.call_out(keep_locals=fl_keep_locals)

        window = st.stack[len(st.stack) - n_in:]
        callee, receiver = window[0].value, window[1].value
        has_self = has_self_pre if has_self_pre is not None else self._has_self(receiver)
        # (what every kind of call instruction is made with)
        common: dict[str, ta.Any] = dict(
            args=[e.value for e in window], instr=instr, state=lf.frame_state(instr, next_instr=then),
            observed=lf.observed)

        c = plans.c.get(instr.offset) if speculate else None
        if many:
            builtin = known = c = None  # (a plain call: the window is the frame's, however long)
        op: Call | None = None
        if record is not None and has_self is not True and (
                not isinstance(callee, Const) or id(callee.obj) == record[0].type_addr):
            # (a callable the graph knows to be something else is a call like any other)
            op = self._l.arena.alloc(CallRecord, ctor=record[0], cell=record[1], **common)

        elif builtin is not None:
            op = self._builtin(builtin, callee, has_self, common)

        elif (
            not many and
            isinstance(callee, Const) and
            not lf.observed and
            has_self is True and
            nargs == 0 and
            callee.obj is list.sort
        ):
            op = self._l.arena.alloc(
                CallBuiltin,
                kind='list_sort',
                func_addr=id(list.sort),
                sure=True,
                type=type(None),
                **common,
            )

        elif (
                not many and
                isinstance(callee, Const) and
                not lf.observed and
                has_self is True and
                nargs == 0 and
                callee.obj is list.clear and
                (recv_cls_clr := self._l.known_type(receiver)) is not None and
                issubclass(recv_cls_clr, list)
        ):
            op = self._l.arena.alloc(
                CallBuiltin,
                kind='list_clear',
                func_addr=id(list.clear),
                sure=True,
                type=type(None),
                **common,
            )

        elif (
            not many and
            isinstance(callee, Const) and
            has_self is False and
            not lf.observed and
            (ll_kind := _ll_builtin_kind(callee.obj, nargs, window[2].value if nargs >= 1 else None)) is not None
        ):
            op = self._l.arena.alloc(
                CallBuiltin,
                kind=ll_kind,
                func_addr=id(callee.obj),
                sure=True,
                type=_LL_BUILTIN_TYPES.get(ll_kind),
                **common,
            )

        elif target is not None:
            np_helper = (
                _NONPURE_C_LL_HELPERS.get((callee.obj, nargs))
                if (not lf.observed and isinstance(callee, Const) and target.self_addr is None) else None
            )
            op = self._l.arena.alloc(
                CallC, method=target.self_addr is None, target=target, ll_helper=np_helper, **common,
            )

        elif known is not None:
            op = self._known(known, callee, has_self, common, force_is_function=known_fn is not None)
            if (
                isinstance(op, CallKnown) and
                op.is_generator and
                op.exact and
                op.self_known and
                lf.await_end is not None and
                lf.inline is None and
                lf.speculates and
                lf.direct_entries and
                not lf.observed and
                0 <= instr.oparg + (1 if op.has_self else 0) <= 7
            ):
                target_code: types.CodeType | None = (
                    lf.code if op.code_addr == id(lf.code) else
                    callee.obj.__code__ if isinstance(callee, Const) and type(callee.obj) is types.FunctionType
                    else None
                )
                if (
                    target_code is not None and
                    _is_coro_sync_candidate(target_code) and
                    (target_code is lf.code or _rt.state_frameless_status(op.state_addr) == 1)
                ):
                    op = dc.replace(op, await_coro=True)
                    result = lf.emit(op)
                    del st.stack[len(st.stack) - n_in:]
                    st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=None, type=type(None))), owned=False))
                    st.stack.append(Entry(lf.emit(self._l.arena.alloc(Null)), owned=False))
                    st.stack.append(Entry(result, owned=True))
                    st.clear_types()
                    lf.await_done = True
                    return True

            if (
                isinstance(op, CallKnown) and
                not op.is_generator and
                op.exact and
                op.self_known and
                not op.observed and
                lf.inline is None and
                lf.speculates and
                lf.direct_entries and
                then is not None
            ):
                ub_call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
                if 0 <= len(ub_call_args) <= 7:
                    ub_sig = lf.state_unboxed_sig(op.state_addr)
                    if ub_sig > 0:
                        ub_mask, ub_ret, ub_nparams = unpack_unboxed_sig(ub_sig)
                        if ub_ret == UNBOXED_RET_INT and ub_nparams == len(ub_call_args):
                            ub_ok = True
                            for arg_i, a in enumerate(ub_call_args):
                                if (ub_mask >> arg_i) & 1:
                                    if not (
                                        a.rep is Rep.INT or
                                        isinstance(a, BoxInt) or
                                        (isinstance(a, Const) and is_s59_int(a.obj)) or
                                        (
                                            isinstance(a, MaterializeLocal) and
                                            len(a.args) == 1 and
                                            a.args[0].rep is Rep.INT
                                        ) or
                                        (
                                            a.rep is Rep.REF and
                                            not isinstance(a, (
                                                Null,
                                                VirtualTuple,
                                                VirtualEmptyDict,
                                                VirtualBoundMethod,
                                                VirtualRecord,
                                            ))
                                        )
                                    ):
                                        ub_ok = False
                                        break

                            if ub_ok and op.state is not None:
                                ub_state = op.state
                                new_ub_args: list[Value] = []
                                for arg_i, a in enumerate(ub_call_args):
                                    if (ub_mask >> arg_i) & 1:
                                        if a.rep is Rep.INT or (isinstance(a, Const) and is_s59_int(a.obj)):
                                            new_ub_args.append(a)
                                        elif isinstance(a, BoxInt) or (
                                            isinstance(a, MaterializeLocal) and
                                            len(a.args) == 1 and
                                            a.args[0].rep is Rep.INT
                                        ):
                                            new_ub_args.append(a.args[0])
                                        else:
                                            new_ub_args.append(lf.emit(
                                                self._l.arena.alloc(UnboxInt, args=[a], state=ub_state),
                                            ))
                                    else:
                                        new_ub_args.append(a)
                                op.args = (
                                    [op.args[0], *new_ub_args]
                                    if op.has_self else [op.args[0], op.args[1], *new_ub_args]
                                )
                                op.unboxed_sig = ub_sig
                                op.rep = Rep.INT
                                op.type = int

        elif c is not None and (
            not isinstance(callee, Const) or
            type(callee.obj) in (types.MethodDescriptorType, types.BuiltinFunctionType)
        ):
            op = self._l.arena.alloc(CallC, method=c.kind == 'method', **common)

        if op is None:
            vc = (
                _rt.immutable_vectorcall(callee.obj)
                if not lf.observed and isinstance(callee, Const) and has_self is False else 0
            )
            op = self._l.arena.alloc(Call, vectorcall=vc, **common)

        elif lf.inline is not None and isinstance(callee, Const):
            seen_callee = lf.profile.read(Callees, instr.offset)
            if seen_callee is None or seen_callee.kind == 'several':
                lf.inline.monomorphized = True

        result = lf.emit(op)
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(result, owned=result.rep is Rep.REF))
        if lf.inline is not None or isinstance(op, (CallC, CallBuiltin, CallRecord)):
            # (the window was lent, or duplicated into a lazily materialized callee frame: release the stack's own)
            lf.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])

        if lf.inline is None:
            lf.emit(self._l.arena.alloc(CheckBreaker, instr=instr, state=lf.frame_state(then)))
        lf.ran_python(then, defer_frame_guard=fl_keep_locals and isinstance(op, CallKnown))
        return True

    def _struct_call(self, instr: DecodedInstr, callee: Const, receiver: Value) -> bool:
        """
        Specialize constant-format `struct.{pack,pack_into,unpack,unpack_from}` and `Struct.{...}` calls into
        direct scalar HIR ops (`StructPack`, `StructPackInto`, `StructCheckOffset` + `StructUnpackBytes`,
        `StructUnpackByteArray`) wrapped in `VirtualTuple` for `unpack`/`unpack_from`.
        """

        lf = self._l
        st = lf.state
        nargs = instr.oparg
        n_in = nargs + 2
        base_idx = len(st.stack) - n_in
        arg_entries = st.stack[base_idx + 2:] if nargs else []

        obj = callee.obj
        op_kind: str
        fmt_obj: object
        arg_start: int

        if isinstance(receiver, Null) and obj in (
                struct.pack,
                struct.pack_into,
                struct.unpack,
                struct.unpack_from,
        ):
            if nargs < 1 or not isinstance(arg_entries[0].value, Const):
                return False
            op_kind = obj.__name__
            fmt_obj = arg_entries[0].value.obj
            arg_start = 1

        elif (
            isinstance(receiver, Null) and
            (type(obj) is types.BuiltinFunctionType or id(type(obj)) == _OBJ.cmethod_type_addr) and
            type(getattr(obj, '__self__', None)) is struct.Struct
        ):
            bname = getattr(obj, '__name__', '')
            if bname not in ('pack', 'pack_into', 'unpack', 'unpack_from'):
                return False
            op_kind = bname
            fmt_obj = obj.__self__.format
            arg_start = 0

        elif (
            isinstance(receiver, Const) and
            type(receiver.obj) is struct.Struct and
            obj in (
                struct.Struct.pack,
                struct.Struct.pack_into,
                struct.Struct.unpack,
                struct.Struct.unpack_from,
            )
        ):
            op_kind = obj.__name__
            fmt_obj = receiver.obj.format
            arg_start = 0

        elif (
            isinstance(receiver, Null) and
            obj in (
                struct.Struct.pack,
                struct.Struct.pack_into,
                struct.Struct.unpack,
                struct.Struct.unpack_from,
            ) and
            nargs >= 1 and
            isinstance(arg_entries[0].value, Const) and
            type(arg_entries[0].value.obj) is struct.Struct
        ):
            op_kind = obj.__name__
            fmt_obj = arg_entries[0].value.obj.format
            arg_start = 1

        else:
            return False

        plan = parse_struct_format(fmt_obj)
        if plan is None:
            return False

        vals = arg_entries[arg_start:]
        virt_types = (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)

        def _can_int_arg(e: Entry, *, allow_wide_ref: bool = False) -> bool:
            v = e.value

            if isinstance(v, virt_types):
                return False

            if v.rep in (Rep.INT, Rep.BOOL):
                return True

            if v.rep is not Rep.REF:
                return False

            if isinstance(v, Const):
                return type(v.obj) is int and (allow_wide_ref or is_s59_int(v.obj))

            kt = lf.known_type(v)
            return kt in (None, int)

        def _can_field_arg(e: Entry, fkind: str) -> bool:
            v = e.value

            if isinstance(v, virt_types):
                return False

            if fkind in ('i8', 'u8', 'i16', 'u16', 'i32', 'u32'):
                return _can_int_arg(e, allow_wide_ref=False)

            if fkind in ('i64', 'u64'):
                return _can_int_arg(e, allow_wide_ref=True)

            if fkind in ('f32', 'f64'):
                if v.rep in (Rep.FLOAT, Rep.INT):
                    return True

                if v.rep is not Rep.REF:
                    return False

                if isinstance(v, Const):
                    if type(v.obj) is float:
                        return True

                    if type(v.obj) is int:
                        try:
                            float(v.obj)
                        except OverflowError:
                            return False
                        return True

                    return False

                kt = lf.known_type(v)
                return kt in (None, float, int)

            # bool ('?')
            if v.rep in (Rep.BOOL, Rep.INT):
                return True

            if v.rep is Rep.REF:
                return (isinstance(v, Const) and type(v.obj) is bool) or lf.known_type(v) is bool

            return False

        def _prep_int(e: Entry, state: FrameState) -> Value:
            v = e.value

            if v.rep is Rep.INT:
                return v

            if v.rep is Rep.BOOL:
                return lf.emit(self._l.arena.alloc(BoolToInt, args=[v]))

            return lf.int_of(e, state)

        def _prep_field(e: Entry, fkind: str, state: FrameState) -> Value:
            v = e.value

            if fkind in ('i8', 'u8', 'i16', 'u16', 'i32', 'u32'):
                return _prep_int(e, state)

            if fkind in ('i64', 'u64'):
                if v.rep is Rep.INT:
                    return v

                if v.rep is Rep.BOOL:
                    return lf.emit(self._l.arena.alloc(BoolToInt, args=[v]))

                if isinstance(v, Const) and is_s59_int(v.obj):
                    return lf.emit(self._l.arena.alloc(ConstInt, value=v.obj))

                # Keep wide/unknown REF int as Rep.REF so full 64-bit values never deopt on 59-bit UnboxInt.
                return v

            if fkind in ('f32', 'f64'):
                if v.rep is Rep.FLOAT:
                    return v

                if v.rep is Rep.INT:
                    return lf.emit(self._l.arena.alloc(IntToFloat, args=[v], exact=False))

                if isinstance(v, Const) and type(v.obj) is int:
                    fobj = float(v.obj)
                    lf.pin(fobj)
                    return lf.emit(self._l.arena.alloc(ConstFloat, obj=fobj))

                kt = lf.known_type(v)
                return lf.number_val(e, kt if kt in (float, int) else None, state)

            # bool ('?')
            if v.rep is Rep.BOOL:
                return v

            if v.rep is Rep.INT:
                return lf.emit(self._l.arena.alloc(
                    IntCompare, cond='ne', args=[v, lf.emit(self._l.arena.alloc(ConstInt, value=0))],
                ))

            if isinstance(v, Const) and type(v.obj) is bool:
                return lf.emit(self._l.arena.alloc(ConstBool, value=v.obj))

            return lf.emit(self._l.arena.alloc(BoolOf, args=[v], state=state))

        state = lf.frame_state(instr)
        window = list(st.stack[base_idx:])

        if op_kind == 'pack':
            if len(vals) != len(plan.fields):
                return False

            if not all(_can_field_arg(e, f.kind) for e, f in zip(vals, plan.fields)):
                return False

            prepared = [_prep_field(e, f.kind, state) for e, f in zip(vals, plan.fields)]
            res = lf.emit(self._l.arena.alloc(
                StructPack,
                plan=plan,
                checked_mask=(1 << len(plan.fields)) - 1,
                args=prepared,
                state=state,
            ))
            del st.stack[base_idx:]
            st.stack.append(Entry(res, owned=True))
            rels = [e.value for e in window if e.owned and e.value.rep is Rep.REF]
            if rels:
                lf.release(instr, rels)
            return True

        if op_kind == 'pack_into':
            if len(vals) != 2 + len(plan.fields):
                return False
            buf_e, off_e = vals[0], vals[1]
            fvals = vals[2:]
            if buf_e.value.rep is not Rep.REF or buf_e.local is not None or isinstance(buf_e.value, virt_types):
                return False
            buf_kt = lf.known_type(buf_e.value)
            if buf_kt is not None and buf_kt is not bytearray:
                return False
            if buf_kt is None:
                if not lf.speculates:
                    return False
                obs = self._observed_call_args(instr.offset, nargs)
                if arg_start < len(obs) and obs[arg_start] is not None:
                    seen_b = obs[arg_start]
                    if seen_b is not None and (seen_b.types != 1 or seen_b.cls is not bytearray):
                        return False
            if not _can_int_arg(off_e) or not all(_can_field_arg(e, f.kind) for e, f in zip(fvals, plan.fields)):
                return False
            if buf_kt is not bytearray:
                ba_ver = _rt.type_version(bytearray)
                if not ba_ver:
                    return False
                lf.guard_type(buf_e.value, bytearray, ba_ver, state)
            off_v = _prep_int(off_e, state)
            non_neg = isinstance(off_v, ConstInt) and off_v.value >= 0
            prepared = [_prep_field(e, f.kind, state) for e, f in zip(fvals, plan.fields)]
            lf.emit(self._l.arena.alloc(
                StructPackInto,
                plan=plan,
                checked_mask=(1 << len(plan.fields)) - 1,
                non_neg=non_neg,
                args=[buf_e.value, off_v, *prepared],
                state=state,
            ))
            if lf.inline is not None:
                lf.inline.done = True
            del st.stack[base_idx:]
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Const, obj=None, type=type(None))), owned=False))
            rels = [e.value for e in window if e.owned and e.value.rep is Rep.REF]
            if rels:
                lf.release(instr, rels)
            return True

        # unpack / unpack_from
        exact = op_kind == 'unpack'
        u_off_e: Entry | None
        if exact:
            if len(vals) != 1:
                return False
            buf_e, u_off_e = vals[0], None
        else:
            if len(vals) not in (1, 2):
                return False
            buf_e = vals[0]
            u_off_e = vals[1] if len(vals) == 2 else None

        if buf_e.value.rep is not Rep.REF or buf_e.local is not None or isinstance(buf_e.value, virt_types):
            return False
        if u_off_e is not None and not _can_int_arg(u_off_e):
            return False

        buf_cls = lf.known_type(buf_e.value)
        if buf_cls is None:
            if not lf.speculates:
                return False
            obs = self._observed_call_args(instr.offset, nargs)
            seen_buf = obs[arg_start] if arg_start < len(obs) else None
            if seen_buf is not None:
                if seen_buf.types != 1 or seen_buf.cls not in (bytes, bytearray):
                    return False
                buf_cls = seen_buf.cls
            elif arg_start == 1 and lf.profile.read(Callees, instr.offset) is not None:
                # `Callees` only records `arg0_cls` (`fmt`/`Struct`), never `arg1` (`buf`).
                buf_cls = bytes
            else:
                return False

        if buf_cls not in (bytes, bytearray):
            return False
        if buf_cls is bytearray and len(plan.fields) != 1:
            return False

        if lf.known_type(buf_e.value) is not buf_cls:
            bver = _rt.type_version(buf_cls)
            if not bver:
                return False
            lf.guard_type(buf_e.value, buf_cls, bver, state)

        off_v = (
            lf.emit(self._l.arena.alloc(ConstInt, value=0))
            if u_off_e is None else _prep_int(u_off_e, state)
        )
        non_neg = u_off_e is None or (isinstance(off_v, ConstInt) and off_v.value >= 0)

        field_vals: list[Value] = []
        if buf_cls is bytes:
            eff_off = lf.emit(self._l.arena.alloc(
                StructCheckOffset,
                size=plan.size,
                exact=exact,
                non_neg=non_neg,
                args=[buf_e.value, off_v],
                state=state,
            ))

            for f in plan.fields:
                f_rep = (
                    Rep.INT if f.kind in MEMBER_INT_KINDS
                    else Rep.FLOAT if f.kind in MEMBER_FLOAT_KINDS
                    else Rep.BOOL
                )
                f_state = state if f.kind in MEMBER_LOAD_LEAVES else None
                field_vals.append(lf.emit(self._l.arena.alloc(
                    StructUnpackBytes,
                    offset=f.offset,
                    kind=f.kind,
                    big_endian=f.big_endian,
                    rep=f_rep,
                    args=[buf_e.value, eff_off],
                    state=f_state,
                )))

        else:
            f0 = plan.fields[0]
            f_rep = (
                Rep.INT if f0.kind in MEMBER_INT_KINDS
                else Rep.FLOAT if f0.kind in MEMBER_FLOAT_KINDS
                else Rep.BOOL
            )
            field_vals.append(lf.emit(self._l.arena.alloc(
                StructUnpackByteArray,
                total_size=plan.size,
                offset=f0.offset,
                kind=f0.kind,
                big_endian=f0.big_endian,
                exact=exact,
                non_neg=non_neg,
                rep=f_rep,
                args=[buf_e.value, off_v],
                state=state,
            )))

        vt = lf.emit(self._l.arena.alloc(VirtualTuple, args=field_vals))
        del st.stack[base_idx:]
        st.stack.append(Entry(vt, owned=False))
        rels = [e.value for e in window if e.owned and e.value.rep is Rep.REF]
        if rels:
            lf.release(instr, rels)
        return True

    def _observed_call_args(
            self,
            offset: int,
            nargs: int,
            *,
            cal: Callee | None = None,
    ) -> tuple[Seen | None, ...]:
        """Recorded argument types for a CALL site from OperandTypes (1..2 args) / Callees.arg0_cls (1..3 args)."""

        lf = self._l
        if nargs in (1, 2):
            seen_ops = lf.profile.read(OperandTypes, offset)
            if seen_ops is not None:
                return seen_ops
        if nargs in (1, 2, 3):
            if cal is None:
                cal = lf.profile.read(Callees, offset)
            if cal is not None and cal.arg0_cls is not None:
                return (Seen(1, cal.arg0_cls),)
        return ()

    def _has_self(self, receiver: Value) -> bool | None:
        """Whether the self slot holds a self, where the graph says: None where only the frame does."""

        if isinstance(receiver, Null):
            return False

        if isinstance(receiver, MaterializeLocal) and len(receiver.args) > 1:
            return None

        if isinstance(receiver, _NEVER_NULL) or not may_be_null(receiver, self._l.state):
            return True

        return None

    def _known_for_func(self, func: types.FunctionType, nargs: int) -> KnownCall | None:
        code = func.__code__
        if (code.co_flags & 0x0D) != 0x01 or code.co_kwonlyargcount:  # (CO_OPTIMIZED, no *args, no **kwargs)
            return None
        expected_self = code.co_argcount - nargs
        if expected_self < 0:
            return None  # (more arguments than parameters: the general call's TypeError)
        if expected_self > 1:
            expected_self = -1  # (trailing parameters left to their defaults)
        addr = _rt.code_state_addr(code)
        if not addr:
            return None
        self._l.pin(code)
        return KnownCall(id(code), addr, expected_self, bool(code.co_flags & 0x2A0))

    def _known_function(self, callee: Value, nargs: int) -> KnownCall | None:
        """
        The plan of a call whose callable is a constant here and a plain function - as the planner every engine
        shares makes one from what a site was seen to call (paal.sites.calls.plan_known_calls: the same terms).
        """

        if not isinstance(callee, Const) or type(callee.obj) is not types.FunctionType:
            return None
        return self._known_for_func(callee.obj, nargs)

    def _known(
            self,
            plan: KnownCall,
            callee: Value,
            has_self: bool | None,
            common: dict[str, ta.Any],
            *,
            force_is_function: bool = False,
    ) -> Call | None:
        is_function = force_is_function
        if isinstance(callee, Const):
            func = callee.obj
            if type(func) is not types.FunctionType or id(func.__code__) != plan.code_addr:
                return None  # (the site's one function is not what is called here now: the call as it comes)
            is_function = True

        exact = plan.expected_self >= 0
        expects_self = plan.expected_self == 1
        self_known = False
        if exact and has_self is not None:
            # (a self slot known to be the other way: the arguments are not the parameters, and the runtime binds)
            exact = self_known = has_self == expects_self

        return self._l.arena.alloc(
            CallKnown,
            code_addr=plan.code_addr,
            state_addr=plan.state_addr,
            exact=exact,
            has_self=expects_self,
            is_function=is_function,
            self_known=self_known,
            is_generator=plan.is_generator,
            **common,
        )

    def _builtin(
            self,
            plan: BuiltinCall,
            callee: Value,
            has_self: bool | None,
            common: dict[str, ta.Any],
    ) -> Call | None:
        with_self = plan.kind == 'object_init'  # (the one shape with a self: the pair a super() lookup pushed)
        if has_self is not None and has_self != with_self:
            return None
        sure = (
            plan.kind != 'weakref_call' and
            has_self is not None and
            isinstance(callee, Const) and
            id(callee.obj) == plan.func_addr
        )
        if isinstance(callee, Const) and not sure and plan.kind != 'weakref_call':
            return None  # (a constant that is not the builtin)
        return self._l.arena.alloc(CallBuiltin, kind=plan.kind, func_addr=plan.func_addr, sure=sure, **common)

    def _c_target(self, callee: Value, receiver: Value, nargs: int) -> CTarget | None:
        """
        The C function a constant callable is, where its call can be made directly: a builtin function with
        nothing below it; a method descriptor whose receiver is known to be of exactly the descriptor's type - as
        CPython's CALL_BUILTIN_* and CALL_METHOD_DESCRIPTOR_* ask at each call. The calling convention is one of
        the four those instructions take, with the arguments it takes.
        """

        if not isinstance(callee, Const):
            return None
        obj = callee.obj
        tp = type(obj)
        self_addr: int | None
        cls_addr = 0
        if (tp is types.BuiltinFunctionType or id(tp) == _OBJ.cmethod_type_addr) and isinstance(receiver, Null):
            ml = _word(id(obj) + _OBJ.cfunction_ml_offset)
            self_addr = _word(id(obj) + _OBJ.cfunction_self_offset)
            if id(tp) == _OBJ.cmethod_type_addr:
                cls_addr = _word(id(obj) + _OBJ.cmethod_class_offset)

        elif (
            tp is types.MethodDescriptorType and
            (recv_cls := self._l.known_type(receiver)) is not None and
            issubclass(recv_cls, obj.__objclass__)
        ):
            ml = _word(id(obj) + _OBJ.method_descr_method_offset)
            self_addr = None
            cls_addr = id(obj.__objclass__)

        else:
            return None

        flags = ct.c_int.from_address(ml + _OBJ.methoddef_flags_offset).value
        meth = _word(ml + _OBJ.methoddef_meth_offset)
        fast = flags in (_OBJ.meth_fastcall, _OBJ.meth_fastcall | _OBJ.meth_keywords)
        meth_fast = cls_addr != 0 and flags == (_OBJ.meth_method | _OBJ.meth_fastcall | _OBJ.meth_keywords)
        if not (
            fast or meth_fast or
            (flags == _OBJ.meth_o and nargs == 1) or
            (flags == _OBJ.meth_noargs and nargs == 0)
        ):
            return None

        self._l.pin(obj)
        return CTarget(meth, flags, self_addr, cls_addr if meth_fast else 0)
