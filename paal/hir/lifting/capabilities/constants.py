"""Shared constants, tables, and small pure helpers for HIR bytecode lifting."""
import ctypes as ct
import opcode
import sys
import types
import typing as ta

from ....cpy.layout import object_layout
from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.ops import BuildDict
from ...ir.ops import Const
from ...ir.ops import Dup
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ..tracking import Entry
from ..tracking import Local
from ..tracking import State


##


# what a loop is made over -> the step the lowering has for it (lowering.loops)
_LOOP_KINDS: ta.Mapping[type, str] = frozendict({
    list: 'list',
    tuple: 'tuple',
    range: 'range',
    types.GeneratorType: 'generator',
})

_ITER_LOOP_KINDS: ta.Mapping[type, str] = frozendict({
    type(iter([])): 'list',
    type(iter(())): 'tuple',
    type(iter(range(0))): 'range',
    types.GeneratorType: 'generator',
})

# Exact element type unconditionally yielded by a built-in C iterator (never a subclass).
_ITER_ELEM_TYPES: ta.Mapping[type, type] = frozendict({
    type(iter(range(0))): int,
    type(iter(b'')): int,
    type(iter(bytearray())): int,
    type(iter('')): str,
    type(iter('\u00e9')): str,
})

_VIRTUAL_STACK_OPS = frozenset({
    VirtualTuple,
    VirtualEmptyDict,
    VirtualBoundMethod,
    VirtualFunc,
})

_VIRTUAL_CONTAINER_OPS = frozenset({
    VirtualTuple,
    VirtualEmptyDict,
})

_CODEUNIT = object_layout().codeunit_size
_CELL_REF = object_layout().cell_ref_offset
_LEN_ML: int = ct.c_void_p.from_address(id(len) + object_layout().cfunction_ml_offset).value or 0
_HAS_DEFAULT_FACTORY: object = getattr(dc, '_HAS_DEFAULT_FACTORY')

_CO_VARARGS = 0x04
_CO_VARKEYWORDS = 0x08

# BINARY_OP's oparg (the NB_ codes, in place or not) -> the operation
_ARITH: ta.Mapping[int, str] = frozendict({
    0: 'add', 13: 'add',
    10: 'sub', 23: 'sub',
    5: 'mul', 18: 'mul',
    11: 'div', 24: 'div',
    8: 'pow', 21: 'pow',
})

_BITWISE_OPARGS = frozenset({1, 14, 7, 20, 12, 25, 3, 16, 9, 22})

_INT_ONLY_OPS: ta.Mapping[int, str] = frozendict({
    1: 'and', 14: 'and',
    7: 'or', 20: 'or',
    12: 'xor', 25: 'xor',
    3: 'lshift', 16: 'lshift',
    9: 'rshift', 22: 'rshift',
    2: 'floordiv', 15: 'floordiv',
    6: 'mod', 19: 'mod',
})

_INT_ARITH = frozenset({
    'add',
    'sub',
    'mul',
})

_SET_BINOPS: ta.Mapping[int, str] = frozendict({
    7: 'or', 20: 'ior',
    1: 'and', 14: 'iand',
    10: 'sub', 23: 'isub',
    12: 'xor', 25: 'ixor',
})

_DUNDER_BINOPS: ta.Mapping[int, str] = frozendict({
    0: '__add__',
    5: '__mul__',
    10: '__sub__',
    11: '__truediv__',
})

_INT_BINARY_OPS = _INT_ARITH | frozenset(_INT_ONLY_OPS.values())

_COMPARE: ta.Mapping[int, str] = frozendict({
    0: 'lt',
    1: 'le',
    2: 'eq',
    3: 'ne',
    4: 'gt',
    5: 'ge',
})

_DUNDER_COMPARES: ta.Mapping[str, str] = frozendict({
    'lt': '__lt__',
    'le': '__le__',
    'eq': '__eq__',
    'ne': '__ne__',
    'gt': '__gt__',
    'ge': '__ge__',
})

_POLY_EQ_BUILTINS: frozenset[type] = frozenset({
    type(None),
    str,
    int,
    bool,
    float,
    list,
    tuple,
    dict,
    frozendict,
    bytes,
    bytearray,
    set,
    frozenset,
})

_POLY_EQ_CONTAINER_SKIP: frozenset[type] = frozenset({
    list,
    dict,
    frozendict,
    set,
    frozenset,
})

_POLY_EQ_SAME_SKIP: frozenset[type] = _POLY_EQ_CONTAINER_SKIP | {float}

_IDENTITY_EQ_TYPES: frozenset[type] = frozenset((
    type,
    type(None),
    types.FunctionType,
    types.ModuleType,
    object,
    sentinel,
))

_COMPACT_LIMIT = 1 << 59
_EXACT_FLOAT_INT = 1 << 53

# generic instructions that change what a local's slot holds, by the index in their oparg
_SLOT_WRITERS = frozenset({
    'LOAD_FAST_AND_CLEAR',
    'DELETE_FAST',
})

# generic instructions after which nothing known of the locals is kept
_LOCAL_WRITERS = _SLOT_WRITERS | frozenset({
    'MAKE_CELL',
    'COPY_FREE_VARS',
    'DELETE_DEREF',
})

# generic instructions that run nothing which could look at this frame or write its locals
_NO_PYTHON = frozenset({
    'MAKE_CELL',
    'COPY_FREE_VARS',
    'LOAD_FAST_CHECK',
    'LOAD_FAST_AND_CLEAR',
    'LOAD_DEREF',
    'LOAD_CLOSURE',
    'PUSH_EXC_INFO',
    'CHECK_EXC_MATCH',  # (PyErr_GivenExceptionMatches of an exception and a class: PyType_IsSubtype)
})

_STOPITERATION_ERROR = 3  # (pycore_intrinsics.h: INTRINSIC_STOPITERATION_ERROR)

_LIST_TO_TUPLE = 6  # (pycore_intrinsics.h: INTRINSIC_LIST_TO_TUPLE)

_ZERO = 0.0  # (a float object to read a number that means nothing out of)

# Instructions this code never runs: the frame is the interpreter's from there on. CLEANUP_THROW is the handler of an
# exception thrown into a suspended `yield from` or `await` - which only a throw() or a close() reaches, and those are
# the interpreter's (docs/61).
_INTERPRETED = frozenset({
    'CLEANUP_THROW',
})

_COLD_BRANCH_MIN = 16
_COLD_HARMFUL_OPS = frozenset({
    'CALL',
    'CALL_KW',
    'CALL_EX',
    'CALL_FUNCTION_EX',
    'CALL_INTRINSIC_1',
    'CALL_INTRINSIC_2',
    'RAISE_VARARGS',
    'RERAISE',
    'FOR_ITER',
    'GET_ITER',
    'YIELD_VALUE',
    'SEND',
    'BUILD_LIST',
    'BUILD_MAP',
    'BUILD_SET',
})

_COMMON_CONSTANTS: tuple[object, ...] = tuple(opcode._common_constants)  # type: ignore[attr-defined]  # noqa: SLF001

_COLD_CONST_RET_PRE = frozenset({
    'LOAD_CONST',
    'LOAD_SMALL_INT',
    'LOAD_COMMON_CONSTANT',
    'POP_TOP',
})

# the instructions whose typed forms stand behind guards on what the profile or a plan said - the ones a storm can
# name, and that are then lifted as themselves
_SPECULATED = frozenset({
    'LOAD_ATTR',
    'LOAD_SPECIAL',
    'LOAD_SUPER_ATTR',
    'STORE_ATTR',
    'DELETE_ATTR',
    'STORE_SUBSCR',
    'STORE_SLICE',
    'LOAD_GLOBAL',
    'LOAD_FAST_CHECK',
    'CALL',
    'CALL_KW',
    'BINARY_OP',
    'BINARY_SLICE',
    'COMPARE_OP',
    'CONTAINS_OP',
    'BUILD_MAP',
    'LIST_EXTEND',
    'TO_BOOL',
    'UNARY_INVERT',
    'UNARY_NEGATIVE',
    'UNPACK_SEQUENCE',
})

# the instructions that store the top of the stack to a local: the local's index, of their oparg
_STORES: ta.Mapping[str, ta.Callable[[int], int]] = frozendict({
    'STORE_FAST': lambda arg: arg,
    'STORE_FAST_LOAD_FAST': lambda arg: arg >> 4,
    'STORE_FAST_STORE_FAST': lambda arg: arg >> 4,
})


# How many of a function's locals are machine numbers at once. Each is a value carried round every loop it lives
# through and an object for every way out of the code to make: past a point the code is all ways out (a loop of
# seventy number locals was 1.6 MB, and half a minute in the back end before it gave up - docs/87). The ones past
# the count are objects in their slots, as any other local is.
_MAX_NUMBER_LOCALS = 16

_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)


##


def is_plain_ref_entry(entry: Entry) -> bool:
    """Whether `entry` is an un-borrowed, non-virtual `Rep.REF` value."""

    return (
        entry.value.rep is Rep.REF and
        entry.local is None and
        type(entry.value) not in _VIRTUAL_STACK_OPS
    )


def _phi_preserves_type(val: Value, root: Phi, want_cls: type) -> bool:
    """Whether `val` is guaranteed to equal `root` or carry exact `want_cls` through any `Dup`/diamond `Phi`s."""

    seen: set[Value] = set()
    work: list[Value] = [val]
    while work:
        cur = work.pop()
        while isinstance(cur, Dup):
            cur = cur.args[0]
        if cur is root or cur.type is want_cls or cur in seen:
            continue
        seen.add(cur)
        if isinstance(cur, Phi) and cur.incoming:
            work.extend(cur.incoming)
        else:
            return False
    return True


def _build_dict_has_unique_str_keys(bd: BuildDict) -> bool:
    n = len(bd.args) // 2
    seen: set[str] = set()
    for i in range(n):
        ka = bd.args[2 * i]
        if not (isinstance(ka, Const) and type(ka.obj) is str) or ka.obj in seen:
            return False
        seen.add(ka.obj)
    return True


@dc.dataclass(slots=True)
class _Arrival:
    # the edge's own block: where its phi values are made
    block: Block = dc.field() | dc.field_options(repr_fn='short')
    state: State = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class _Join:
    arrivals: list[_Arrival] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    # (None: the entry is one constant whichever way the block is entered - it is that, and no phi)
    stack_phis: list[Phi | None] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    local_phis: dict[int, Phi] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    live_phis: dict[int, Phi] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )  # (the flags of locals not pending every way in)
    entry_locals: list[Local] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    opened: bool = False
