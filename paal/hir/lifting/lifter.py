"""
Bytecode to the graph.

The lifter walks the decoded blocks in reverse postorder with the frame as the bytecode leaves it at each point, as
values: the operand stack, and each local's current value. An instruction either becomes typed instructions on those
values - where what is known of them, or what the profile says of the site, allows - or stays itself: a `Generic`,
which runs on the frame.

What the walk keeps true:

- A local's frame slot holds the local's value - a store is made where the bytecode makes it - unless the local is
  *pending*: its value a machine number (the result of typed arithmetic), kept as one, with the slot left showing
  what it showed - a number, or nothing: something whose release runs nothing. A pending local gets its object
  (`MaterializeLocal`) before anything that can run Python or look at the frame; the two instructions that do so
  only on a side path of theirs - a back-edge's periodic check, FOR_ITER - write pending locals back on that path
  themselves (the lowering's). The object is always the local's one object: a second name for a pending local
  (`y = x`), a reference to it kept on the stack, its return, all go through the local's own.
- The operand stack is not in the frame until an instruction needs it there. A generic instruction's frame state has
  only objects on it (machine numbers are boxed before one); a typed instruction's may have machine numbers, which
  are boxed only on the path that leaves.
- An entry is `owned` when its reference is the stack's to give up. A typed instruction that consumes an owned
  operand closes it after everything that can leave has passed: the interpreter, taking over, runs the instruction
  again on operands that are still there.
- Where blocks meet, each stack entry and each local whose value differs by the way in is a phi. A stack entry that
  is the same kind of machine number every way in stays one; otherwise it is made an owned object on every edge (in
  a block of the edge's own where its source has another way to go). A local pending every way in stays pending.
- Where a loop comes back, what it brings is not known when its first block is lifted. What is known is which locals
  the loop's blocks store to at all (`_loops`: read off the bytecode, exactly): a local none of them stores is on
  the way back what it was on the way in. A local every store to which in the loop looks like the result of typed
  arithmetic (the profile's word) is taken to be a machine number all the way round; an edge that brings it as
  anything else unboxes it there, behind a guard that leaves to the interpreter at the loop's first instruction.
"""
import array as _array
import ctypes as ct
import opcode
import struct
import sys
import types
import typing as ta

from ... import _rt
from ...bytecode.codeattrs import code_bytes
from ...bytecode.codeattrs import code_cellvars
from ...bytecode.codeattrs import has_cellvars
from ...bytecode.consumers import consuming_call_across
from ...bytecode.decoding import Block as DecodedBlock
from ...bytecode.decoding import DecodedCode
from ...bytecode.decoding import DecodedInstr
from ...bytecode.decoding import UnsupportedError
from ...bytecode.decoding import decode
from ...clean import is_scratch_thread
from ...cpy.layout import object_layout
from ...opinfo.intrinsics import BuildContainer
from ...sites.handlers import HandlerLandingInfo
from ...sites.handlers import handler_unseen_info
from ...utils import check
from ...utils import dataclasses as dc
from ...utils.arena import Arena
from ..ir import ops as _ops
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import ResumePoint
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.graphs import Term
from ..ir.graphs import Yield
from ..ir.ops import AllocInstance
from ..ir.ops import BackEdge
from ..ir.ops import BoolBitop
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoolToInt
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildDict
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import ByteArrayExtend
from ..ir.ops import ByteArraySlice
from ..ir.ops import BytesConcat
from ..ir.ops import BytesEqual
from ..ir.ops import BytesSlice
from ..ir.ops import Call
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallKnown
from ..ir.ops import CheckBreaker
from ..ir.ops import Close
from ..ir.ops import Compare
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import CopyFreeVars
from ..ir.ops import Dup
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import FloatNeg
from ..ir.ops import Generic
from ..ir.ops import GuardCell
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardEmptyDict
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardType
from ..ir.ops import IntArithObj
from ..ir.ops import IntBinary
from ..ir.ops import IntBitop
from ..ir.ops import IntCompare
from ..ir.ops import IntCompareObj
from ..ir.ops import IntToFloat
from ..ir.ops import IntToStr
from ..ir.ops import IntUnary
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import IsTypeVersion
from ..ir.ops import Landing
from ..ir.ops import Length
from ..ir.ops import ListRepeat
from ..ir.ops import ListSlice
from ..ir.ops import ListSliceStep
from ..ir.ops import ListToTuple
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadStack
from ..ir.ops import MakeContainer
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import PolyEq
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import SetBinop
from ..ir.ops import SetFuncAttr
from ..ir.ops import StoreField
from ..ir.ops import StoreListSlice
from ..ir.ops import StoreLocal
from ..ir.ops import StrConcat
from ..ir.ops import StrEqual
from ..ir.ops import StrRepeat
from ..ir.ops import StrSlice
from ..ir.ops import SwapLocal
from ..ir.ops import TupleCompare
from ..ir.ops import TupleConcat
from ..ir.ops import TupleEqual
from ..ir.ops import TupleSlice
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
from ..ir.ops import UnboxNumber
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..profiling.kinds.branches import Branches
from ..profiling.kinds.callees import Callees
from ..profiling.kinds.empty_dicts import EmptyDicts
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.receivers import Receivers
from ..profiling.profile import Profile
from ..profiling.recording import Recorder
from ..profiling.recording import Recording
from .attributes import AttributeRules
from .builtins import SUBSCR
from .builtins import BuiltinRules
from .calls import CallRules
from .calls import is_truthy_or_none
from .errors import HirUnsupportedError
from .inlining import NO_BOUND_SELF
from .inlining import Inliner
from .leaves import LeafRules
from .plans import NO_CALL_PLANS
from .plans import CallPlans
from .plans import plan_dunder_method
from .plans import plan_property
from .rules import Lifting
from .tracking import IMMUTABLE_TYPES
from .tracking import NO_FINALIZER
from .tracking import NO_SPLICED_SITES
from .tracking import NUMBERS
from .tracking import SAFE
from .tracking import UNBOUND
from .tracking import Entry
from .tracking import Inline
from .tracking import Local
from .tracking import NotInlinedError
from .tracking import Safe
from .tracking import SplicedSites
from .tracking import State
from .tracking import TypeFact
from .tracking import Unbound
from .tracking import fixed_type
from .tracking import is_definition
from .tracking import is_pending


##


# what a loop is made over -> the step the lowering has for it (lowering.loops)
_LOOP_KINDS: ta.Mapping[type, str] = {
    list: 'list',
    tuple: 'tuple',
    range: 'range',
    types.GeneratorType: 'generator',
}

_ITER_LOOP_KINDS: ta.Mapping[type, str] = {
    type(iter([])): 'list',
    type(iter(())): 'tuple',
    type(iter(range(0))): 'range',
    types.GeneratorType: 'generator',
}

# Exact element type unconditionally yielded by a built-in C iterator (never a subclass).
_ITER_ELEM_TYPES: ta.Mapping[type, type] = {
    type(iter(range(0))): int,
    type(iter(b'')): int,
    type(iter(bytearray())): int,
    type(iter('')): str,
}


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


_CODEUNIT = object_layout().codeunit_size
_CELL_REF = object_layout().cell_ref_offset
_LEN_ML: int = ct.c_void_p.from_address(id(len) + object_layout().cfunction_ml_offset).value or 0
_HAS_DEFAULT_FACTORY: object = getattr(dc, '_HAS_DEFAULT_FACTORY')

_CO_VARARGS = 0x04
_CO_VARKEYWORDS = 0x08

# BINARY_OP's oparg (the NB_ codes, in place or not) -> the operation
_ARITH: ta.Mapping[int, str] = {
    0: 'add', 13: 'add',
    10: 'sub', 23: 'sub',
    5: 'mul', 18: 'mul',
    11: 'div', 24: 'div',
    8: 'pow', 21: 'pow',
}

_BITWISE_OPARGS = frozenset({1, 14, 7, 20, 12, 25, 3, 16, 9, 22})

_INT_ONLY_OPS: ta.Mapping[int, str] = {
    1: 'and', 14: 'and',
    7: 'or', 20: 'or',
    12: 'xor', 25: 'xor',
    3: 'lshift', 16: 'lshift',
    9: 'rshift', 22: 'rshift',
    2: 'floordiv', 15: 'floordiv',
    6: 'mod', 19: 'mod',
}

_INT_ARITH = frozenset({
    'add',
    'sub',
    'mul',
})

_SET_BINOPS: ta.Mapping[int, str] = {
    7: 'or', 20: 'ior',
    1: 'and', 14: 'iand',
    10: 'sub', 23: 'isub',
    12: 'xor', 25: 'ixor',
}

_DUNDER_BINOPS: ta.Mapping[int, str] = {
    0: '__add__',
    5: '__mul__',
    10: '__sub__',
    11: '__truediv__',
}

_INT_BINARY_OPS = _INT_ARITH | frozenset(_INT_ONLY_OPS.values())

_COMPARE: ta.Mapping[int, str] = {
    0: 'lt',
    1: 'le',
    2: 'eq',
    3: 'ne',
    4: 'gt',
    5: 'ge',
}

_DUNDER_COMPARES: ta.Mapping[str, str] = {
    'lt': '__lt__',
    'le': '__le__',
    'eq': '__eq__',
    'ne': '__ne__',
    'gt': '__gt__',
    'ge': '__ge__',
}

_POLY_EQ_BUILTINS = frozenset({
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

_POLY_EQ_CONTAINER_SKIP = frozenset({
    list,
    dict,
    frozendict,
    set,
    frozenset,
})

_POLY_EQ_SAME_SKIP = _POLY_EQ_CONTAINER_SKIP | {float}

_IDENTITY_EQ_TYPES: tuple[type, ...] = (
    type,
    type(None),
    types.FunctionType,
    types.ModuleType,
    object,
    sentinel,
)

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
_STORES: ta.Mapping[str, ta.Callable[[int], int]] = {
    'STORE_FAST': lambda arg: arg,
    'STORE_FAST_LOAD_FAST': lambda arg: arg >> 4,
    'STORE_FAST_STORE_FAST': lambda arg: arg >> 4,
}


# How many of a function's locals are machine numbers at once. Each is a value carried round every loop it lives
# through and an object for every way out of the code to make: past a point the code is all ways out (a loop of
# seventy number locals was 1.6 MB, and half a minute in the back end before it gave up - docs/87). The ones past
# the count are objects in their slots, as any other local is.
_MAX_NUMBER_LOCALS = 16

_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)


def _build_dict_has_unique_str_keys(bd: BuildDict) -> bool:
    n = len(bd.args) // 2
    seen: set[str] = set()
    for i in range(n):
        ka = bd.args[2 * i]
        if not (isinstance(ka, Const) and type(ka.obj) is str) or ka.obj in seen:
            return False
        seen.add(ka.obj)
    return True


# Profitability limits for splicing bodies that still contain frame-pushing un-inlined call-outs (tunable for hirvary):
# - MAX_UNCONDITIONAL_CALLOUTS: max call-outs allowed when EVERY returning path executes at least one call-out.
# - MAX_MONO_CALLOUTS: max call-outs allowed when caller type/const info monomorphized a polymorphic site in the body.
# - MAX_CONDITIONAL_CALLOUTS: max call-outs allowed on a slow branch when at least one returning path has 0 call-outs.
# - MAX_LOOP_CALLOUTS: max frame-pushing call-outs allowed inside a loop of a spliced body.
# - MAX_VARARGS_WRAPPER_OPS: max lifted ops for splicing a `*args`/`**kwargs` wrapper with 1 unconditional call-out.
MAX_UNCONDITIONAL_CALLOUTS: int = 0
MAX_MONO_CALLOUTS: int = 1
MAX_CONDITIONAL_CALLOUTS: int = 2
MAX_LOOP_CALLOUTS: int = 0
MAX_VARARGS_WRAPPER_OPS: int = 55


@dc.dataclass(slots=True)
class _Arrival:
    block: Block  # the edge's own block: where its phi values are made
    state: State


@dc.dataclass(slots=True)
class _Join:
    arrivals: list[_Arrival] = dc.field(default_factory=list)
    # (None: the entry is one constant whichever way the block is entered - it is that, and no phi)
    stack_phis: list[Phi | None] = dc.field(default_factory=list)
    local_phis: dict[int, Phi] = dc.field(default_factory=dict)
    live_phis: dict[int, Phi] = dc.field(default_factory=dict)  # (the flags of locals not pending every way in)
    entry_locals: list[Local] = dc.field(default_factory=list)
    opened: bool = False


class Lifter(Lifting):
    def __init__(
            self,
            code: types.CodeType,
            decoded: DecodedCode,
            *,
            nlocalsplus: int,
            profile: Profile,
            profiles: ta.Callable[[types.CodeType], Profile | None] | None = None,
            observed: bool = False,
            dicts: tuple[dict, dict] | None = None,
            watched: bool = False,
            despecialize: ta.AbstractSet[int] = frozenset(),
            big_ints: ta.AbstractSet[int] = frozenset(),
            managed_dict: ta.AbstractSet[int] = frozenset(),
            calls: CallPlans = NO_CALL_PLANS,
            plan_callee: ta.Callable[
                [types.CodeType, Profile, DecodedCode], tuple[CallPlans, ta.Sequence[object]],
            ] | None = None,
            spliced: SplicedSites = NO_SPLICED_SITES,
            recording: Recording | None = None,
            speculates: bool = True,
            direct_entries: bool = True,
            runnable: ta.Callable[[DecodedInstr], bool] | None = None,
            calls_python: ta.Callable[[DecodedInstr], bool] | None = None,
            check_abort: ta.Callable[[], None] | None = None,
            frameless_cache: dict[int, bool] | None = None,
            unboxed_sig_cache: dict[int, int] | None = None,
    ) -> None:
        super().__init__()

        # an instruction left as it is: whether the lowering can run it at all (None: any), and whether it is a
        # call of Python's, after which a debugger is asked after as after a call of the graph's (None: the
        # lowering asks)
        self._runnable = runnable
        self._check_abort = check_abort
        self._calls_python = calls_python
        self._frameless_cache = frameless_cache
        self._unboxed_sig_cache = unboxed_sig_cache

        # what the engine says of the sites whose bodies are spliced in: counted, quiet (tracking.SplicedSites)
        self._spliced = spliced

        # The instructions, by offset, whose typed forms kept leaving for the interpreter in code made before (the
        # engine's storms name them): each stays itself, whatever the profile says of it. A call so named is a call
        # - no body spliced in; a loop whose first instruction is so named carries no local as a machine number
        # (the guard on the way round is what left).
        self._despecialized = frozenset(despecialize)
        self._big_ints = frozenset(big_ints)
        self._managed_dict = frozenset(managed_dict)
        self._callee_despecialized: frozenset[int] = frozenset()
        self._callee_managed_dict: frozenset[int] = frozenset()

        # The code is compiled for `dicts` and for no others: its entry asks that the frame runs with that very
        # pair (the lowering's check, docs/76), so what a global is *in those dicts* is what it is for the frame.
        # A function's own LOAD_GLOBAL of a definition - a function, a class, a builtin, a module - is then a
        # guard on the name's watched cell and the object as a constant (`_load_global`). A generator's code too:
        # every resumption comes in through the same entry, and the check with it.
        self._watched = watched and dicts is not None

        # The PUSH_NULL the read just lifted has done the work of: the very next instruction, lifted as nothing.
        # Said per lift and taken at once - a body spliced in is lifted again at every call site of its function,
        # and what one lift of a read did is not what the next must do.
        self._null_done: tuple[types.CodeType, int] | None = None
        self._resumed = False  # the code has a yield: set by `lift`
        self._await_end: DecodedInstr | None = None
        self._await_done: bool = False
        # Unescaped local functions created by MAKE_FUNCTION (+ optional SET_FUNCTION_ATTRIBUTE 8 closure)
        self._local_funcs: dict[Value, tuple[types.CodeType, tuple[Value, ...] | None]] = {}
        self._local_genexprs: dict[Value, tuple[types.CodeType, tuple[Value, ...] | None]] = {}
        self._range_args: dict[Value, tuple[Value, Value, Value]] = {}
        self._hint_types: dict[Value, type | None] = {}

        # the globals and builtins the code runs with, where there is one such pair to name: read at compile time
        # for what a global is, which the compiled code then asks again (a guard) each time it relies on it
        self._dicts = dicts

        # How the frame is taken to stand once Python has run inside an instruction (docs/74). Not `observed`: as
        # this code left it, unless a frame object exists by then - the one way Python writes a frame's locals - in
        # which case the interpreter goes on (a guard after the instruction). That keeps what is known of the frame
        # across calls, and is wrong for a frame something does look at: an exception passing through makes the
        # frame object (its traceback's), and so does whatever walks the stack - logging, for one - and from then on
        # every such guard leaves. `observed`: nothing is asked; after anything that can run Python the frame is
        # read again - locals and stack - from where the interpreter keeps them. For a function whose guards keep
        # leaving.
        self._observed = observed

        # The compile takes for granted what nothing has told it, where that is the likely case (a tier's
        # `speculates`): beside what a profile says, which a compile made from none simply does not have.
        self._speculates = speculates
        self._direct_entries = direct_entries

        # instructions lifted already, with the one before them (by offset): the lifter passes them over
        # instructions lifted with the one before them (`take`): by the code they are of, and their offset
        self._taken: set[tuple[types.CodeType, int]] = set()
        # Unmutated spliced-callee `**kwargs` `BuildDict`s with unique constant `str` keys (invalidated on any
        # call/clobber/mutation/join so `BUILD_MAP 0; LOAD_FAST kw; DICT_MERGE 1; CALL_FUNCTION_EX` can forward them).
        self.fresh_varkw_dicts: set[Value] = set()

        # locals are read again after Python ran, where they can be, in place of the guard (`_forget_locals`); the
        # observed form reads everything again as it is
        self._rereads = not observed

        self._code = code
        self._decoded = decoded
        self._nlocalsplus = nlocalsplus
        self._profile = profile
        self._profiles = profiles  # another function's profile, for a body spliced in
        self._inline: Inline | None = None
        self._dispatch: Dispatch | None = None  # the ways in, where there are several, and the block it ends
        self._dispatch_at: Block | None = None
        self._handlers: set[str] = set()  # the blocks that are exception handlers' first

        # The handlers a raise can be elided into (paal.sites.handlers; ops.Landing), by the handler's offset:
        # (landing block label, exception builtin name) - the block gone on with instead, past the handler's match.
        self._landings: dict[int, tuple[str, str, HandlerLandingInfo]] = {}
        self._landing_entries: dict[str, Block] = {}

        self._by_label = {b.label: b for b in decoded.blocks}
        self._ordered = sorted(decoded.instrs, key=lambda i: i.offset)
        self._at = {instr.offset: at for at, instr in enumerate(self._ordered)}

        self._graph: Graph = None  # type: ignore[assignment]
        self._arena: Arena = None  # type: ignore[assignment]
        self._blocks: dict[str, Block] = {}
        self._preds: dict[str, int] = {}
        self._phi_home: dict[Phi, str] = {}  # a phi -> the block it is of (its label)
        self._typed_loop_phis: dict[Phi, type] = {}  # loop stack phi -> expected exact iterator type
        self._entry_states: dict[str, State] = {}
        self._joins: dict[str, _Join] = {}

        # a loop's first block -> the locals the loop's blocks store to: the kind of machine number every store to it
        # looks to be of, or None
        self._loops: dict[str, dict[int, Rep | None]] = {}
        self._loop_unprofiled_ints: dict[str, set[int]] = {}
        self._loop_members: dict[str, frozenset[str]] = {}
        self._loop_reentered: set[str] = set()
        self._loop_number_locals: frozenset[int] = frozenset()
        self._cur: Block = None  # type: ignore[assignment]
        self._state: State = None  # type: ignore[assignment]

        # where each instruction of the code being lifted is: offset -> (its block, its index there). Of one
        # decoded code at a time - the function's own, or a spliced body's - and held with it.
        self._sites_of: DecodedCode | None = None
        self._sites: dict[int, tuple[DecodedBlock, int]] = {}
        self._attributes = AttributeRules(self)
        self._calls = CallRules(self, calls)
        self._plan_callee = plan_callee
        self._callee_plans: dict[types.CodeType, tuple[CallPlans, ta.Sequence[object]]] = {}
        self._leaves = LeafRules(self)
        self._builtins = BuiltinRules(self)
        self._inliner = Inliner(self)
        # what this compile's code records (profiling.recording): a `Record` before each instruction a probe watches
        self._recorder = Recorder(self, recording) if recording is not None and recording.probes else None

    # what a rule works through (Lifting)

    @property
    def arena(self) -> Arena:
        return self._arena

    @property
    def state(self) -> State:
        return self._state

    @state.setter
    def state(self, value: State) -> None:
        self._state = value

    @property
    def code(self) -> types.CodeType:
        return self._code

    @code.setter
    def code(self, value: types.CodeType) -> None:
        self._code = value

    @property
    def profile(self) -> Profile:
        return self._profile

    @profile.setter
    def profile(self, value: Profile) -> None:
        self._profile = value

    @property
    def big_ints(self) -> frozenset[int]:
        return self._big_ints

    @big_ints.setter
    def big_ints(self, value: frozenset[int]) -> None:
        self._big_ints = value

    @property
    def callee_despecialized(self) -> frozenset[int]:
        return self._callee_despecialized

    @callee_despecialized.setter
    def callee_despecialized(self, value: frozenset[int]) -> None:
        self._callee_despecialized = value

    @property
    def callee_managed_dict(self) -> frozenset[int]:
        return self._callee_managed_dict

    @callee_managed_dict.setter
    def callee_managed_dict(self, value: frozenset[int]) -> None:
        self._callee_managed_dict = value

    @property
    def inline(self) -> Inline | None:
        return self._inline

    @inline.setter
    def inline(self, value: Inline | None) -> None:
        self._inline = value

    @property
    def observed(self) -> bool:
        return self._observed

    @property
    def speculates(self) -> bool:
        return self._speculates

    @property
    def direct_entries(self) -> bool:
        return self._direct_entries

    @property
    def await_end(self) -> DecodedInstr | None:
        return self._await_end

    @property
    def await_done(self) -> bool:
        return self._await_done

    @await_done.setter
    def await_done(self, value: bool) -> None:
        self._await_done = value

    def local_func(self, val: Value) -> tuple[types.CodeType, tuple[Value, ...] | None] | None:
        return self._local_funcs.get(val)

    def local_genexpr(self, val: Value) -> tuple[types.CodeType, tuple[Value, ...] | None] | None:
        return self._local_genexprs.get(val)

    def range_args(self, val: Value) -> tuple[Value, Value, Value] | None:
        return self._range_args.get(val)

    def note_range_args(self, range_val: Value, args: tuple[Value, Value, Value]) -> None:
        self._range_args[range_val] = args

    def is_local_func_unescaped(self, fn_val: Value) -> bool:
        """Whether `fn_val` (from MAKE_FUNCTION) has never escaped to any call, heap store, or container."""

        if self._observed:
            return False

        for blk in self._graph.blocks:
            for op in blk.ops:
                if fn_val not in op.args:
                    continue
                if isinstance(op, (StoreLocal, SwapLocal, Release, Close, Dup, MaterializeLocal)):
                    continue
                if isinstance(op, SetFuncAttr) and op.args[0] is fn_val and fn_val not in op.args[1:]:
                    continue
                return False

            if isinstance(blk.term, Return) and blk.term.value is fn_val:
                return False

        return True

    def use_managed_dict(self, instr: DecodedInstr, cls: type) -> bool:
        """
        Whether an inline-values LoadField / GuardUnshadowed on `cls` at `instr` should emit the cold materialized
        managed-dict fallback (only for classes whose 30-key inline table already overflowed, or sites promoted after
        a `valid == 0` storm, keeping the 99.9% `valid == 1` fast path completely straight-line and call-free).
        """

        if self._inline is None:
            if instr.offset in self._managed_dict:
                return True

        elif self._inline.call_state.instr.offset in self._managed_dict or instr.offset in self._callee_managed_dict:
            return True

        return _rt.type_keys_overflowed(cls)

    @property
    def cur(self) -> Block:
        return self._cur

    @cur.setter
    def cur(self, value: Block) -> None:
        self._cur = value

    @property
    def graph(self) -> Graph:
        return self._graph

    @property
    def decoded(self) -> DecodedCode:
        return self._decoded

    @decoded.setter
    def decoded(self, value: DecodedCode) -> None:
        self._decoded = value

    @property
    def ordered(self) -> list[DecodedInstr]:
        return self._ordered

    @ordered.setter
    def ordered(self, value: list[DecodedInstr]) -> None:
        self._ordered = value

    @property
    def at(self) -> dict[int, int]:
        return self._at

    @at.setter
    def at(self, value: dict[int, int]) -> None:
        self._at = value

    @property
    def taken(self) -> set[tuple[types.CodeType, int]]:
        return self._taken

    @taken.setter
    def taken(self, value: set[tuple[types.CodeType, int]]) -> None:
        self._taken = value

    @property
    def null_done(self) -> tuple[types.CodeType, int] | None:
        return self._null_done

    @null_done.setter
    def null_done(self, value: tuple[types.CodeType, int] | None) -> None:
        self._null_done = value

    @property
    def calls(self) -> CallRules:
        return self._calls

    @calls.setter
    def calls(self, value: CallRules) -> None:
        self._calls = value

    @property
    def profiles(self) -> ta.Callable[[types.CodeType], Profile | None] | None:
        return self._profiles

    @property
    def spliced(self) -> SplicedSites:
        return self._spliced

    def is_counted_splice(self, offset: int) -> bool:
        return self._recorder is not None and offset in self._recorder.only_for('executions')

    @property
    def plan_callee(
            self,
    ) -> ta.Callable[[types.CodeType, Profile, DecodedCode], tuple[CallPlans, ta.Sequence[object]]] | None:
        return self._plan_callee

    @property
    def callee_plans(self) -> dict[types.CodeType, tuple[CallPlans, ta.Sequence[object]]]:
        return self._callee_plans

    def emit(self, op: Op) -> Op:
        return self._emit(op)

    def emit_at(self, op: Op, *, block: Block | None = None) -> Op:
        return self._emit(op, block=block)

    def boxed(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Entry:
        return self._boxed(entry, block=block, state=state)

    def owned(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Value:
        return self._owned(entry, block=block, state=state)

    def float_of(self, entry: Entry, taken_for: type | None, state: FrameState) -> Value:
        return self._float_of(entry, taken_for, state)

    def type_of(self, entry: Entry) -> type | None:
        return self._type_of(entry)

    def release_at(
            self,
            instr: DecodedInstr,
            held: ta.Sequence[Value | None],
            *,
            then: DecodedInstr | None = None,
    ) -> None:
        self._release(instr, held, then=then)

    def frame_state_at(
            self,
            instr: DecodedInstr,
            state: State | None = None,
            *,
            next_instr: DecodedInstr | None = None,
    ) -> FrameState:
        return self._frame_state(instr, state, next_instr=next_instr)

    def release_number(self, entry: Entry) -> None:
        self._release_number(entry)

    def ran_python_at(
            self,
            then: DecodedInstr,
            *,
            block: Block | None = None,
            state: State | None = None,
    ) -> None:
        self._ran_python(then, block=block, state=state)

    def number_fed(self, store: DecodedInstr) -> Rep | None:
        return self._number_fed(store)

    def lift_instr(self, instr: DecodedInstr) -> None:
        self._instr(instr)

    def meet(self, block: Block, ends: ta.Sequence[tuple[Block, State]]) -> State:
        return self._meet(block, ends)

    def loop_kind(self, for_iter: DecodedInstr) -> str | None:
        return self._loop_kind(for_iter)

    def call_splice_function(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            bound_self: object = NO_BOUND_SELF,
            bound_self_val: Value | None = None,
            ctor_inst: Value | None = None,
            extra_drop: Value | None = None,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            guard_is: tuple[Value, object] | None = None,
            forbid_not_implemented: bool = False,
            require_nonneg_int: bool = False,
            varargs_tuple: Value | None = None,
    ) -> bool:
        return self._splice_function(
            instr,
            func,
            nparams,
            window,
            kwnames=kwnames,
            explicit_args=explicit_args,
            bound_self=bound_self,
            bound_self_val=bound_self_val,
            ctor_inst=ctor_inst,
            extra_drop=extra_drop,
            swap_pair=swap_pair,
            rotate_setitem=rotate_setitem,
            discard_result=discard_result,
            guard_self=guard_self,
            guard_other=guard_other,
            guard_prop=guard_prop,
            guard_is=guard_is,
            forbid_not_implemented=forbid_not_implemented,
            require_nonneg_int=require_nonneg_int,
            varargs_tuple=varargs_tuple,
        )

    @staticmethod
    def inlining_limits() -> tuple[int, int, int, int, int]:
        return (
            MAX_UNCONDITIONAL_CALLOUTS,
            MAX_MONO_CALLOUTS,
            MAX_CONDITIONAL_CALLOUTS,
            MAX_LOOP_CALLOUTS,
            MAX_VARARGS_WRAPPER_OPS,
        )

    def frame_state(self, instr: DecodedInstr, *, next_instr: DecodedInstr | None = None) -> FrameState:
        return self._frame_state(instr, next_instr=next_instr)

    def guard_type(self, v: Value, cls: type, version: int, state: FrameState) -> None:
        self._guard_type(v, cls, version, state)

    def known_type(self, v: Value) -> type | None:
        fact = self._state.types.get(v)
        return fact.cls if fact is not None else v.type

    def hint_type(self, v: Value) -> type | None:
        if not self._speculates or self._observed:
            return None
        if isinstance(v, AllocInstance):
            return v.cls
        return self._hint_types.get(v)

    def taken_for(self, entry: Entry, profiled: type | None) -> type | None:
        return self._guess(entry, profiled)

    def as_object(self, entry: Entry) -> Entry:
        return self._boxed(entry)

    def int_of(self, entry: Entry, state: FrameState) -> Value:
        return self._int_of(entry, state)

    def number_val(self, entry: Entry, known: type | None, state: FrameState) -> Value:
        return self._number_val(entry, known, state)

    def array_elem_kind(self, instr: DecodedInstr, container: Value | None = None) -> type | None:
        return self._array_elem_kind(instr, container)

    def _array_consumer_kind(
            self,
            block: DecodedBlock,
            start_idx: int,
            init_depth: int = 0,
            visited: set[int] | None = None,
    ) -> type | None:
        """
        Infer `int` vs `float` (or `None` if indeterminate) for the value pushed at `start_idx` (with `init_depth`
        items above it) by scanning forward in `block` to its direct stack consumer.
        """

        depth = init_depth
        for nxt in block.instrs[start_idx + 1:]:
            oi = nxt.opinfo
            pops = oi.pops(nxt.oparg)
            if depth < pops:
                pos = pops - 1 - depth
                name = oi.name
                if name == 'BINARY_OP':
                    if nxt.oparg == SUBSCR and pos == 1:
                        return int
                    if nxt.oparg in _BITWISE_OPARGS:
                        return int
                    op = _ARITH.get(nxt.oparg)
                    if op == 'div':
                        return float
                    prof = self._profile.operand_types(nxt.offset)
                    if prof is not None and len(prof) == 2:
                        if float in prof:
                            return float
                        if prof[pos] is int:
                            return int

                elif name == 'UNARY_INVERT':
                    return int

                elif name == 'LOAD_ATTR':
                    if self._code.co_names[nxt.oparg >> 1] in ('bit_count', 'bit_length'):
                        return int

                elif name == 'STORE_SUBSCR':
                    if pos == 2:
                        return int
                    if pos == 0:
                        prof = self._profile.operand_types(nxt.offset)
                        nums = self._profile.operand_numbers(nxt.offset)
                        if prof is not None and len(prof) >= 1 and prof[0] is int and not (nums and nums[0]):
                            return int

                elif name == 'COMPARE_OP':
                    prof = self._profile.operand_types(nxt.offset)
                    if prof is not None and len(prof) == 2:
                        if float in prof:
                            return float
                        if prof[pos] is int:
                            return int

                elif name == 'CALL':
                    cal = self._profile.read(Callees, nxt.offset)
                    if cal is not None and cal.kind == 'class' and cal.cls is range:
                        return int

                elif name == 'STORE_FAST':
                    return self._local_array_kind(nxt.oparg, visited)

                elif name == 'STORE_FAST_LOAD_FAST':
                    return self._local_array_kind(nxt.oparg >> 4, visited)

                elif name == 'STORE_FAST_STORE_FAST':
                    return self._local_array_kind((nxt.oparg >> 4) if pos == 1 else (nxt.oparg & 15), visited)

                elif name == 'LIST_APPEND':
                    return object

                return None

            depth = depth - pops + oi.pushes(nxt.oparg)

        return None

    def _local_array_kind(self, slot: int, visited: set[int] | None = None) -> type | None:
        """Scan `self._decoded` for typed consumers of local `slot` to distinguish `int` vs `float` array loads."""

        if visited is None:
            visited = set()
        if slot in visited:
            return None
        visited.add(slot)
        saw_int = False
        for blk in self._decoded.blocks:
            for j, bi in enumerate(blk.instrs):
                bname = bi.opinfo.name
                if bname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
                    if bi.oparg == slot:
                        k = self._array_consumer_kind(blk, j, 0, visited)
                        if k is float:
                            return float
                        if k is int:
                            saw_int = True

                elif bname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                    hi, lo = bi.oparg >> 4, bi.oparg & 15
                    if hi == slot:
                        k = self._array_consumer_kind(blk, j, 1, visited)
                        if k is float:
                            return float
                        if k is int:
                            saw_int = True

                    if lo == slot:
                        k = self._array_consumer_kind(blk, j, 0, visited)
                        if k is float:
                            return float
                        if k is int:
                            saw_int = True

        return int if saw_int else None

    def _array_slot_store_kind(self, slot: int) -> type | None:
        """Check `STORE_SUBSCR` / `BINARY_OP []` sites on local `slot` for profiled `int` vs `float` element types."""

        saw_int = False
        for blk in self._decoded.blocks:
            instrs = blk.instrs
            for j, bi in enumerate(instrs):
                bname = bi.opinfo.name
                if bname == 'STORE_SUBSCR' and j >= 1:
                    # `val, arr, idx -> STORE_SUBSCR`: check if `arr` was loaded from `slot`.
                    hit_slot = False
                    if (
                        j >= 2 and
                        instrs[j - 2].opinfo.name in ('LOAD_FAST', 'LOAD_FAST_BORROW') and
                        instrs[j - 2].oparg == slot
                    ):
                        hit_slot = True
                    elif (
                        instrs[j - 1].opinfo.name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW') and
                        (instrs[j - 1].oparg >> 4) == slot
                    ):
                        hit_slot = True

                    if hit_slot:
                        prof = self._profile.operand_types(bi.offset)
                        nums = self._profile.operand_numbers(bi.offset)
                        if prof is not None and len(prof) >= 1:
                            if prof[0] is float or (nums and nums[0]):
                                return float
                            if prof[0] is int:
                                saw_int = True

        return int if saw_int else None

    def _array_elem_kind(self, instr: DecodedInstr, container: Value | None = None) -> type | None:
        """
        Infer whether `array.array[i]` at `instr` produces `int` or `float` (or `None` when indeterminate).
        Prefer the exact runtime typecode observed by `OperandTypes` (`ARRAY_INT` / `ARRAY_DBL`), falling back to
        consumer/store inference only when the profile recorded mixed or unspecialized array typecodes.
        """

        prof_elem = self._profile.operand_array_elem(instr.offset)
        if prof_elem in (int, float):
            return prof_elem

        site = self._site(instr)
        if site is None:
            return None
        block, idx = site
        k = self._array_consumer_kind(block, idx, 0)
        if k in (int, float):
            return k

        c = container
        while isinstance(c, Dup):
            c = c.args[0]
        if isinstance(c, LoadLocal):
            sk = self._array_slot_store_kind(c.index)
            if sk is not None:
                return sk

        if k is object:
            return None

        return None

    def release(
            self,
            instr: DecodedInstr,
            held: ta.Sequence[Value | None],
            *,
            then: DecodedInstr | None = None,
    ) -> None:
        self._release(instr, held, then=then)

    def pin(self, obj: object) -> None:
        self._graph.pins.append(obj)

    def pin_synth_tuple(self, tup: tuple[ta.Any, ...]) -> None:
        if is_scratch_thread():
            for item in tup:
                self._graph.pins.append(item)
            self._graph.synth_tuples.add(id(tup))
        else:
            self._graph.pins.append(tup)

    def can_call_out(self, instr: DecodedInstr) -> bool:
        ctx = self._inline
        if ctx is None:
            return True
        if ctx.resumed is None or self._observed:
            return False
        callee = self._profile.read(Callees, instr.offset)
        if callee is not None:
            return callee.kind != 'never'
        seen = self._profile.read(OperandTypes, instr.offset)
        if seen is not None:
            return all(s.types > 0 for s in seen)
        recv = self._profile.read(Receivers, instr.offset)
        if recv is not None:
            return recv.things > 0
        return True

    def call_out(self, *, quiet: bool = False, skip_top: int = 0, keep_locals: bool = False) -> None:
        if not quiet:
            self._state.clear_types()

        if self._inline is not None:
            self._inline.callouts += 1
            if self._inline.in_loop:
                self._inline.loop_callouts += 1
            self._materialize_stack(skip_top=skip_top)
            return

        if not keep_locals:
            self._materialize_locals()
        self._materialize_stack(skip_top=skip_top)

    def runs_no_python(self, instr: DecodedInstr) -> bool:
        return self._runs_no_python(instr)

    def ran_python(self, then: DecodedInstr, *, defer_frame_guard: bool = False) -> None:
        self.fresh_varkw_dicts.clear()
        self._state.clear_types()
        if self._inline is not None:
            self._inline.done = True
            self._inline.ran_python = True
            return

        self._ran_python(then, defer_frame_guard=defer_frame_guard)

    def after(self, instr: DecodedInstr) -> DecodedInstr:
        return self._after(instr)

    _ELIDABLE_EXCS: ta.ClassVar[tuple[tuple[str, type[BaseException]], ...]] = (
        ('AttributeError', AttributeError),
        ('KeyError', KeyError),
    )

    def _find_landings(self, order: ta.Sequence[DecodedBlock]) -> None:
        # Only in code compiled for its dicts: the handler's exception name is then a name of those dicts, which a
        # guard at each read holds to the builtin (see `landing`).
        if not self._watched or self._dicts is None or not _rt.global_watch_available():
            return
        globals_, builtins_ = self._dicts
        if type(globals_) is not dict or type(builtins_) is not dict:
            return
        avail = [
            exc_name
            for exc_name, exc_cls in self._ELIDABLE_EXCS
            if globals_.get(exc_name, builtins_.get(exc_name)) is exc_cls
        ]
        if not avail:
            return
        seen: set[int] = set()
        for block in order:
            for instr in block.instrs:
                h = instr.handler
                if h is None or h.target in seen:
                    continue
                seen.add(h.target)
                entry = self._by_label.get(f'bb{h.target}')
                if entry is None or len(entry.successors) != 2:
                    continue

                for exc_name in avail:
                    info = handler_unseen_info(
                        self._decoded,
                        h,
                        self._code.co_names,
                        self._code.co_consts,
                        exc_name,
                    )
                    if info is not None and all(g in globals_ or g in builtins_ for g in info.globals_read):
                        # (handler match's first block branches to re-raise when taken, else into body)
                        self._landings[h.target] = (entry.successors[1], exc_name, info)
                        break

    def landing(self, instr: DecodedInstr, state: FrameState, exc_name: str = 'AttributeError') -> Landing | None:
        if self._inline is not None:
            if self._inline.parent_frame is not None or instr.handler is not None:
                return None
            caller_instr = self._inline.call_state.instr
            h = caller_instr.handler
            lasti_off = caller_instr.offset
        else:
            h = instr.handler
            lasti_off = instr.offset

        if h is None:
            return None
        found = self._landings.get(h.target)
        if found is None or found[1] != exc_name:
            return None
        info = found[2]
        if info.int_locals or info.scalar_locals:
            if self._inline is not None:
                return None
            st_locals = self._state.locals
            for idx in info.int_locals:
                lv = st_locals[idx]
                if not (isinstance(lv, Value) and (lv.rep is Rep.INT or self.known_type(lv) is int)):
                    return None

            for idx in info.scalar_locals:
                lv = st_locals[idx]
                if lv is UNBOUND:
                    continue

                if not (
                    isinstance(lv, Value) and
                    (
                        lv.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL) or
                        self.known_type(lv) in (int, float, str, bytes, bool, type(None))
                    )
                ):
                    return None

        exc_cls = AttributeError if exc_name == 'AttributeError' else KeyError
        globals_, builtins_ = check.not_none(self._dicts)
        if exc_name in globals_ and type(globals_[exc_name]) is types.LazyImportType:
            return None
        resolved_globals: list[tuple[str, object]] = []
        for gname in info.globals_read:
            if gname in globals_:
                gval = globals_[gname]

            elif gname in builtins_:
                gval = builtins_[gname]

            else:
                return None

            if type(gval) is types.LazyImportType:
                return None
            resolved_globals.append((gname, gval))

        self._emit(self._arena.alloc(
            GuardGlobal,
            global_name=exc_name,
            obj=exc_cls,
            globals=globals_,
            builtins=builtins_,
            own=True,
            state=state,
        ))
        for gname, gval in resolved_globals:
            self.pin(gval)
            self._emit(self._arena.alloc(
                GuardGlobal,
                global_name=gname,
                obj=gval,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=state,
            ))

        return Landing(
            entry=self._landing_entries[found[0]],
            level=h.level,
            lasti=lasti_off if h.lasti else None,
        )

    def skip(self, instr: DecodedInstr) -> None:
        self._null_done = (self._code, instr.offset)

    def _site(self, instr: DecodedInstr) -> tuple[DecodedBlock, int] | None:
        """The block `instr` is in, and where in it."""

        decoded = self._decoded
        if self._sites_of is not decoded:
            self._sites_of = decoded
            self._sites = {i.offset: (block, k) for block in decoded.blocks for k, i in enumerate(block.instrs)}

        pair = self._sites.get(instr.offset)
        return pair if pair is not None and pair[0].instrs[pair[1]] is instr else None

    def _one_constant(self, v: Value, through: set[Value]) -> Value | None:
        """
        The constant `v` is whichever way it was come by - itself, or what every way into a phi's block brings,
        the ways of every such block all lifted (a loop's way back among them) - else None.
        """

        if isinstance(v, (Const, Null)):
            return v
        if not isinstance(v, Phi) or len(v.incoming) != self._preds.get(self._phi_home.get(v, ''), -1):
            return None
        through.add(v)
        found: Value | None = None
        for incoming in v.incoming:
            if incoming in through:
                continue  # (round a loop, or by another way to a phi being asked: itself, whatever it is)
            one = self._one_constant(incoming, through)
            if one is None or (found is not None and one is not found):
                return None
            found = one

        return found

    def settle(self, depth: int) -> Value:
        st = self._state
        entry = st.stack[-depth]
        if isinstance(entry.value, Phi) and entry.local is None:
            one = self._one_constant(entry.value, set())
            if one is not None:
                # (a constant's reference is counted by nobody: the phi's, one of those, is simply let go)
                st.stack[-depth] = Entry(one)

        return st.stack[-depth].value

    def take(self, instr: DecodedInstr) -> None:
        self._taken.add((self._code, instr.offset))

    def next_in_block(self, instr: DecodedInstr) -> DecodedInstr | None:
        site = self._site(instr)
        if site is None or site[1] + 1 >= len(site[0].instrs):
            return None
        return site[0].instrs[site[1] + 1]

    def paired_null(self, instr: DecodedInstr) -> DecodedInstr | None:
        decoded = self._decoded
        site = self._site(instr)
        if site is None:
            return None
        block, k = site
        if k + 2 >= len(block.instrs) or block.instrs[k + 1].opinfo.name != 'PUSH_NULL':
            return None  # (not the very next instruction of the same block, with something after it)
        # (only where a CALL takes the pair: CALL_FUNCTION_EX takes its callable with no self beside it)
        if consuming_call_across(decoded, block, k) is None:
            return None
        return block.instrs[k + 1]

    # the graph's shape

    def _ways(self, block: DecodedBlock) -> tuple[str, ...]:
        """
        Where a block can go: the bytecode's own edges, and - from any instruction of it a handler protects - the
        handler. For the order blocks are lifted in and for what a loop consists of; nothing is carried along the
        way to a handler, which finds what it needs in the frame.
        """

        cut = self._cut(block)
        ways = list(block.successors) if cut is None else []
        for instr in block.instrs if cut is None else block.instrs[:cut + 1]:
            if instr.handler is not None:
                label = f'bb{instr.handler.target}'
                if label in self._by_label and label not in ways:
                    ways.append(label)

        return tuple(ways)

    @staticmethod
    def _cut(block: DecodedBlock) -> int | None:
        """
        Where in a block the interpreter takes the frame for good: at an instruction this code never runs
        (_INTERPRETED) - the index of the first, if the block has one. Nothing of the block after it is lifted, and
        the block goes nowhere.
        """

        for at, instr in enumerate(block.instrs):
            if instr.opinfo.name in _INTERPRETED:
                return at

        return None

    def _order(self) -> list[DecodedBlock]:
        """The blocks reached from the entry - handlers too, from what they protect - in reverse postorder."""

        entry = self._by_label[self._decoded.entry_label]
        seen = {entry.label}
        post: list[DecodedBlock] = []
        stack: list[tuple[DecodedBlock, int]] = [(entry, 0)]
        ways = {b.label: self._ways(b) for b in self._decoded.blocks}
        while stack:
            block, i = stack.pop()
            if i < len(ways[block.label]):
                stack.append((block, i + 1))
                nxt = self._by_label[ways[block.label][i]]
                if nxt.label not in seen:
                    seen.add(nxt.label)
                    stack.append((nxt, 0))
            else:
                post.append(block)

        post.reverse()
        return post

    def _code_returns_rep(self, code: types.CodeType) -> Rep | None:
        """
        Return `Rep.INT` or `Rep.FLOAT` for tiny pure functions whose every `RETURN_VALUE` is immediately fed by a
        uniform primitive int/float op, literal, unboxed `PyMemberDef`, `len(...)`, or profiled `array.array` subscript.
        """

        if len(code_bytes(code)) > 96:
            return None
        try:
            dec = decode(code, refuse_instrumented=True)
        except UnsupportedError:
            return None

        cprof = self._profiles(code) if self._profiles is not None else None
        c_big: ta.Container[int] = getattr(cprof, 'big_ints', ()) if cprof is not None else ()
        c_despec: ta.Container[int] = getattr(cprof, 'despecialized', ()) if cprof is not None else ()
        instrs = sorted(dec.instrs, key=lambda i: i.offset)
        out: Rep | None = None

        for idx, ins in enumerate(instrs):
            if ins.opinfo.name != 'RETURN_VALUE':
                continue
            if idx == 0:
                return None
            p = instrs[idx - 1]
            pn = p.opinfo.name
            rep: Rep | None = None

            if pn == 'LOAD_SMALL_INT':
                rep = Rep.INT

            elif pn == 'LOAD_CONST':
                c = code.co_consts[p.oparg]
                if type(c) is int and -_COMPACT_LIMIT < c < _COMPACT_LIMIT:
                    rep = Rep.INT
                elif type(c) is float:
                    rep = Rep.FLOAT

            elif pn == 'LOAD_ATTR' and not (p.oparg & 1) and cprof is not None and p.offset not in c_despec:
                recv = cprof.read(Receivers, p.offset)
                if recv is not None and recv.one is not None:
                    pm = _rt.plan_member_attr(recv.one, sys.intern(code.co_names[p.oparg >> 1]))
                    if pm is not None:
                        mkind = pm[2]
                        if mkind in ('i8', 'u8', 'i16', 'u16', 'i32', 'u32'):
                            rep = Rep.INT
                        elif mkind in ('f32', 'f64'):
                            rep = Rep.FLOAT

            elif pn == 'CALL' and cprof is not None and p.offset not in c_despec:
                cal = cprof.read(Callees, p.offset)
                if cal is not None and cal.kind == 'builtin' and cal.addr == _LEN_ML:
                    rep = Rep.INT

            elif pn == 'BINARY_OP':
                if p.oparg == SUBSCR:
                    if (
                        cprof is not None and
                        p.offset not in c_big and
                        p.offset not in c_despec and
                        not cprof.operand_big_int(p.offset)
                    ):
                        seen = cprof.operand_types(p.offset)
                        if seen is not None and len(seen) == 2 and seen[0] is _array.array and seen[1] is int:
                            elem = cprof.operand_array_elem(p.offset)
                            if elem is int:
                                rep = Rep.INT
                            elif elem is float:
                                rep = Rep.FLOAT

                elif _INT_ONLY_OPS.get(p.oparg) in ('and', 'or', 'xor', 'lshift', 'rshift', 'floordiv', 'mod'):
                    if cprof is None or (p.offset not in c_big and not cprof.operand_big_int(p.offset)):
                        rep = Rep.INT

                elif (aop := _ARITH.get(p.oparg)) is not None:
                    if aop in ('add', 'sub') and idx >= 2:
                        pp = instrs[idx - 2]
                        if pp.opinfo.name == 'LOAD_SMALL_INT':
                            rep = Rep.INT
                        elif pp.opinfo.name == 'LOAD_CONST' and type(code.co_consts[pp.oparg]) is int:
                            rep = Rep.INT

                    if (
                        rep is None and cprof is not None and
                        p.offset not in c_big and
                        p.offset not in c_despec and
                        not cprof.operand_big_int(p.offset)
                    ):
                        seen = cprof.operand_types(p.offset)
                        if seen is not None and len(seen) == 2 and set(seen) <= {int, float}:
                            if float in seen or aop == 'div':
                                rep = Rep.FLOAT
                            elif aop in _INT_ARITH:
                                rep = Rep.INT

            if rep is None:
                return None
            if out is None:
                out = rep
            elif out is not rep:
                return None

        return out

    def _number_fed(self, store: DecodedInstr) -> Rep | None:
        """What kind of machine number the instruction laid out before a store leaves, going by the profile."""

        at = self._at[store.offset]
        if at == 0:
            return None
        prev = self._ordered[at - 1]
        pname = prev.opinfo.name
        if pname == 'LOAD_SMALL_INT':
            return Rep.INT

        if pname == 'LOAD_COMMON_CONSTANT':
            c = _COMMON_CONSTANTS[prev.oparg]
            if type(c) is int:
                return Rep.INT
            return None

        if pname == 'LOAD_CONST':
            c = self._code.co_consts[prev.oparg]
            if type(c) is int and -_COMPACT_LIMIT < c < _COMPACT_LIMIT:
                return Rep.INT
            if type(c) is float:
                return Rep.FLOAT
            return None

        if pname == 'UNARY_NEGATIVE':
            if prev.offset in self._big_ints:
                return None
            seen_u = self._profile.operand_types(prev.offset)
            if seen_u == (int,):
                return Rep.INT
            if seen_u == (float,):
                return Rep.FLOAT
            return None

        if pname == 'LOAD_ATTR' and not (prev.oparg & 1):
            recv = self._profile.read(Receivers, prev.offset)
            if recv is not None and recv.one is not None:
                attr_name = sys.intern(self._code.co_names[prev.oparg >> 1])
                pm = _rt.plan_member_attr(recv.one, attr_name)
                if pm is not None:
                    mkind = pm[2]
                    if mkind in ('i8', 'u8', 'i16', 'u16', 'i32', 'u32'):
                        return Rep.INT
                    if mkind in ('f32', 'f64'):
                        return Rep.FLOAT
                prop = plan_property(recv.one, attr_name)
                if prop is not None:
                    return self._code_returns_rep(prop.getter.__code__)
            return None

        if pname == 'CALL':
            bplan = self._calls._plans.builtin.get(prev.offset)  # noqa: SLF001
            if bplan is not None and bplan.kind == 'len':
                return Rep.INT
            cal = self._profile.read(Callees, prev.offset)
            if cal is not None and cal.kind == 'function' and cal.code is not None:
                return self._code_returns_rep(cal.code)
            return None

        if pname != 'BINARY_OP':
            return None
        if prev.offset in self._big_ints or self._profile.operand_big_int(prev.offset):
            return None

        if prev.oparg == SUBSCR:
            seen = self._profile.operand_types(prev.offset)
            if seen is not None and len(seen) == 2 and seen[0] is _array.array and seen[1] is int:
                return Rep.INT if self._array_elem_kind(prev) is int else Rep.FLOAT
            return None

        op = _ARITH.get(prev.oparg)
        if op is None:
            if _INT_ONLY_OPS.get(prev.oparg) is not None:
                seen = self._profile.operand_types(prev.offset)
                if seen is not None and len(seen) == 2 and seen[0] is int and seen[1] is int:
                    return Rep.INT

            return None

        seen = self._profile.operand_types(prev.offset)
        if seen is None or len(seen) != 2:
            return None

        if set(seen) <= {int, float}:
            if float in seen or op == 'div':
                return Rep.FLOAT
            return Rep.INT if op in _INT_ARITH else None

        nums = self._profile.operand_numbers(prev.offset)
        if nums is not None and len(nums) == 2 and (seen[0] in (int, float) or nums[0]) and \
                (seen[1] in (int, float) or nums[1]):
            if op == 'div' or float in seen:
                return Rep.FLOAT

        return None

    def _scan_loops(self, order: list[DecodedBlock]) -> None:
        """
        For each block an edge comes back to: the locals stored to in the loop - every block that reaches the edge's
        source without passing through that block.
        """

        position = {b.label: at for at, b in enumerate(order)}
        preds: dict[str, list[str]] = {}
        for b in order:
            for s in self._ways(b):
                preds.setdefault(s, []).append(b.label)

        members: dict[str, set[str]] = {}
        for b in order:
            for s in self._ways(b):
                if position[s] > position[b.label]:
                    continue
                body = members.setdefault(s, {s})
                work = [b.label]
                while work:
                    label = work.pop()
                    if label in body:
                        continue
                    body.add(label)
                    work.extend(preds.get(label, ()))

        _non_num_prev = frozenset({
            'LOAD_CONST',
            'LOAD_COMMON_CONSTANT',
            'BUILD_LIST',
            'BUILD_TUPLE',
            'BUILD_MAP',
            'BUILD_SET',
            'BUILD_SLICE',
            'BUILD_STRING',
            'MAKE_FUNCTION',
            'FORMAT_SIMPLE',
            'FORMAT_WITH_SPEC',
        })

        for header, body in members.items():
            found: dict[int, Rep | None] = {}
            arith_fed: set[int] = set()
            conflicts: set[int] = set()

            def note_conflict(index: int) -> None:
                conflicts.add(index)  # noqa: B023
                found[index] = None  # noqa: B023

            def note(index: int, rep: Rep | None, *, is_arith: bool = False, definite_non_num: bool = False) -> None:
                if definite_non_num:
                    note_conflict(index)
                    return
                if index in conflicts:  # noqa: B023
                    found[index] = None  # noqa: B023
                    return
                if rep is not None:
                    prev_rep = found.get(index)  # noqa: B023
                    if prev_rep is not None and prev_rep is not rep:
                        note_conflict(index)
                        return
                    found[index] = rep  # noqa: B023
                    if is_arith:
                        arith_fed.add(index)  # noqa: B023
                else:
                    # Unknown store (e.g. `pos, esc = parse_escape(...)`): keep a `BINARY_OP` / `UNARY_NEGATIVE`
                    # numeric loop counter unboxed (`_number_of` unboxes the cold incoming edge once); otherwise
                    # leave `None` so constant-only mixed stores don't over-speculate.
                    found.setdefault(index, None)  # noqa: B023

            seen_unknown: set[int] = set()
            unprof_int: set[int] = set()
            for label in body:
                for instr in self._by_label[label].instrs:
                    name = instr.opinfo.name
                    if name in _STORES:
                        idx = _STORES[name](instr.oparg)
                        fed = self._number_fed(instr)
                        at_i = self._at[instr.offset]
                        prev_ins = self._ordered[at_i - 1] if at_i > 0 else None
                        prev_name = prev_ins.opinfo.name if prev_ins is not None else ''
                        if (
                                fed is None and
                                prev_ins is not None and
                                prev_name == 'BINARY_OP' and
                                prev_ins.offset not in self._big_ints and
                                not self._profile.operand_big_int(prev_ins.offset) and
                                (
                                    (ot_seen := self._profile.read(OperandTypes, prev_ins.offset)) is None or
                                    (len(ot_seen) == 2 and ot_seen[0].types == 0 and (
                                        ot_seen[1].types == 0 or ot_seen[1].cls is int
                                    ))
                                ) and
                                at_i >= 3
                        ):
                            prev2 = self._ordered[at_i - 2]
                            prev3 = self._ordered[at_i - 3]
                            rhs_int = (
                                prev2.opinfo.name == 'LOAD_SMALL_INT' or
                                (prev2.opinfo.name == 'LOAD_CONST' and type(self._code.co_consts[prev2.oparg]) is int
                                 and -_COMPACT_LIMIT < self._code.co_consts[prev2.oparg] < _COMPACT_LIMIT)
                            )
                            lhs_same = (
                                prev3.opinfo.name in ('LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK') and
                                prev3.oparg == idx
                            )
                            if rhs_int and lhs_same and (
                                    _INT_ONLY_OPS.get(prev_ins.oparg) is not None or
                                    _ARITH.get(prev_ins.oparg) in ('add', 'sub')
                            ):
                                fed = Rep.INT
                                unprof_int.add(idx)
                        is_arith = fed is not None and prev_name in ('BINARY_OP', 'UNARY_NEGATIVE', 'LOAD_ATTR', 'CALL')
                        def_non_num = fed is None and prev_name in _non_num_prev
                        if fed is None and not def_non_num:
                            seen_unknown.add(idx)
                        note(idx, fed, is_arith=is_arith, definite_non_num=def_non_num)
                        if name == 'STORE_FAST_STORE_FAST':
                            idx2 = instr.oparg & 15
                            seen_unknown.add(idx2)
                            note(idx2, None)  # (the second value down: nothing is read off for it)

                    elif name in _SLOT_WRITERS:
                        note_conflict(instr.oparg)

                    elif name in _LOCAL_WRITERS:
                        for index in range(self._nlocalsplus):
                            note_conflict(index)

            # Drop speculative unboxing for locals that had unknown stores unless actively fed by arithmetic
            # (or when speculation is off).
            for idx in seen_unknown:
                if not self._speculates or idx not in arith_fed:
                    found[idx] = None

            if self._observed or any(
                    self._by_label[label].instrs[-1].opinfo.control == 'yield' or
                    label in self._handlers or label in self._landing_entries or
                    any(lbl == label for lbl, _, _ in self._landings.values())
                    for label in body
            ):
                # The loop is left and come back into - a generator's, at a yield; any, at a handler. Its first
                # block is no longer the one way in, and what was known before the loop is not known where it is
                # come back into. No local is taken to be on the way back what it was on the way in: each is a
                # phi, or read from the frame.
                self._loop_reentered.add(header)
                for index in range(self._nlocalsplus):
                    found.setdefault(index, None)

            if self._by_label[header].instrs[0].offset in self._despecialized:
                found = dict.fromkeys(found)  # (stored to in the loop, and that is all that is said of each)
            self._loops[header] = found
            self._loop_unprofiled_ints[header] = unprof_int
            self._loop_members[header] = frozenset(body)

        self._loop_number_locals = frozenset(
            index for found in self._loops.values() for index, rep in found.items() if rep is not None
        )

    # emitting

    def _emit(self, op: Op, *, block: Block | None = None) -> Op:
        if self.fresh_varkw_dicts and isinstance(op, (
            _ops.StoreDictItem,
            _ops.DictPop,
            Generic,
            _ops.Leaf,
            Call,
            CallC,
            CallBuiltin,
            CallKnown,
            _ops.CallBound,
            _ops.CallEx,
            _ops.CallGetter,
            _ops.CallMapCtor,
            _ops.CallLruCache,
        )):
            self.fresh_varkw_dicts.clear()
        self._graph.add(op)
        (block if block is not None else self._cur).ops.append(op)
        return op

    @staticmethod
    def _virtual_drops(stack: ta.Sequence[Entry]) -> list[Value]:
        out: list[Value] = []
        for e in stack:
            if isinstance(e.value, VirtualBoundMethod):
                out.append(e.value.args[0])
                if e.value.obj_owned:
                    out.append(e.value.args[1])

        return out

    def _frame_state(
            self,
            instr: DecodedInstr,
            state: State | None = None,
            *,
            next_instr: DecodedInstr | None = None,
    ) -> FrameState:
        st = state if state is not None else self._state
        ar = self._arena
        ctx = self._inline
        if ctx is not None:
            # in a body spliced in: the frame at the call, and the references the body holds
            own = [*ctx.deferred, *(ta.cast(Value, st.locals[i]) for i in sorted(ctx.owned_locals))]
            own += [e.value for e in st.stack if e.owned and e.value.rep is Rep.REF]
            own += self._virtual_drops(st.stack)
            cs = ctx.call_state
            if ctx.resumed is None:
                return ar.alloc(FrameState, cs.instr, cs.stack, cs.pending, cs.live, (*cs.drops, *own), cs.callee)
            # ... and, where the body can say so, where it has got to: the callee's own frame at `instr`
            if any(v is not UNBOUND and not isinstance(v, Value) for v in st.locals):
                raise NotInlinedError('a local of the body that is not a value')
            callee = ar.alloc(
                CalleeFrame,
                check.not_none(ctx.func),
                instr,
                tuple(v if isinstance(v, Value) else None for v in st.locals),
                tuple(ar.alloc(StackEntry, e.value, e.owned, e.local) for e in st.stack),
                ctx.resumed,
                ctx.done or (ctx.parent_frame is not None and ctx.parent_frame.done),
                ctx.window,
                ctx.quiet,
                ctx.parent_frame,
                next_instr.resume_offset if next_instr is not None else -1,
                next_instr is not None and instr.opinfo.name == 'GET_ITER',
                ctx.ctor_inst,
            )
            return ar.alloc(FrameState, cs.instr, cs.stack, cs.pending, cs.live, (*cs.drops, *own), callee)

        return ar.alloc(
            FrameState,
            instr,
            tuple(ar.alloc(StackEntry, e.value, e.owned, e.local) for e in st.stack),
            tuple((i, ta.cast(Value, v)) for i, v in enumerate(st.locals) if is_pending(v)),
            tuple((i, flag) for i, flag in sorted(st.live.items()) if is_pending(st.locals[i])),
            tuple(self._virtual_drops(st.stack)),
        )

    # values

    def _box_number(self, v: Value, *, block: Block | None = None, state: State | None = None) -> Value:
        st = state if state is not None else self._state
        if v.rep is Rep.INT:
            box = self._emit(self._arena.alloc(BoxInt, args=[v]), block=block)
            st.ints[box] = v
        else:
            box = self._emit(self._arena.alloc(BoxFloat, args=[v]), block=block)
            st.floats[box] = v

        return box

    def _materialize_local(self, index: int, *, block: Block | None = None, state: State | None = None) -> Value:
        """A pending local gets its object. Borrows of the local on the stack become borrows of that."""

        st = state if state is not None else self._state
        v = ta.cast(Value, st.locals[index])
        flag = st.live.pop(index, None)
        obj: Value
        if flag is not None:
            # (where the flag is clear the slot is as it should be - empty, perhaps: the local is read from there)
            obj = self._emit(self._arena.alloc(MaterializeLocal, index=index, args=[v, flag]), block=block)
            st.locals[index] = None
            return obj

        if self._inline is not None:
            obj = self._box_number(v, block=block, state=st)  # (no slot: the body's local holds the object)
            self._inline.owned_locals.add(index)
        else:
            obj = self._emit(
                self._arena.alloc(
                    MaterializeLocal, index=index, args=[v], type=int if v.rep is Rep.INT else float,
                ), block=block)
            (st.ints if v.rep is Rep.INT else st.floats)[obj] = v

        st.locals[index] = obj
        for e in st.stack:
            if e.local == index:
                e.value, e.owned, e.local = obj, False, None

        return obj

    def _materialize_locals(self) -> None:
        for index, v in enumerate(self._state.locals):
            if is_pending(v):
                self._materialize_local(index)

    def _boxed(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Entry:
        """`entry` as an object: a machine number boxed (an owned reference), a flag as True or False."""

        st = state if state is not None else self._state
        v = entry.value
        if entry.local is not None:
            return Entry(self._materialize_local(entry.local, block=block, state=st), owned=False)
        if isinstance(v, VirtualEmptyDict):
            return Entry(self._emit(self._arena.alloc(BuildEmptyDict), block=block), owned=True)

        if isinstance(v, VirtualDict):
            if not v.args:
                return Entry(self._emit(self._arena.alloc(BuildEmptyDict), block=block), owned=True)
            elems_d = [self._boxed(Entry(a, owned=False), block=block, state=st) for a in v.args]
            made_d = self._emit(
                self._arena.alloc(
                    BuildDict,
                    args=[e.value for e in elems_d],
                    owned=tuple(e.owned for e in elems_d),
                ),
                block=block,
            )
            return Entry(made_d, owned=True)

        if isinstance(v, VirtualTuple):
            if not v.args:
                return Entry(self._emit(self._arena.alloc(Const, obj=(), type=tuple), block=block), owned=False)
            elems = [self._boxed(Entry(a, owned=False), block=block, state=st) for a in v.args]
            made = self._emit(
                self._arena.alloc(BuildTuple, args=[e.value for e in elems], owned=tuple(e.owned for e in elems)),
                block=block,
            )
            return Entry(made, owned=True)

        if v.rep is Rep.REF:
            return entry
        if v.rep in NUMBERS:
            return Entry(self._box_number(v, block=block, state=st), owned=True)
        return Entry(self._emit(self._arena.alloc(BoxBool, args=[v]), block=block), owned=False)

    def _materialize_stack(self, *, skip_top: int = 0) -> None:
        st = self._state
        limit = len(st.stack) - skip_top if skip_top else len(st.stack)
        for at in range(limit):
            st.stack[at] = self._boxed(st.stack[at])

    def _owned(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Value:
        """`entry` as an object reference that is the taker's own."""

        st = state if state is not None else self._state
        boxed = self._boxed(entry, block=block, state=st)
        v = boxed.value
        if boxed.owned or isinstance(v, (Const, Null, BoxBool)):
            # (a constant's reference is tagged: nothing is counted for it, and closing it is nothing)
            return v

        dup = self._emit(self._arena.alloc(Dup, args=[v], type=v.type), block=block)
        if v in st.ints:
            st.ints[dup] = st.ints[v]
        if v in st.floats:
            st.floats[dup] = st.floats[v]
        return dup

    def _type_of(self, entry: Entry) -> type | None:
        v = entry.value
        if v.rep is Rep.INT:
            return int
        if v.rep is Rep.FLOAT:
            return float
        if v.rep is Rep.BOOL:
            return bool
        if v.type is not None:
            return v.type
        if v in self._state.ints:
            return int
        if v in self._state.floats:
            return float
        return None

    def _int_of(self, entry: Entry, state: FrameState) -> Value:
        v = entry.value
        if v.rep is Rep.INT:
            return v
        twin = self._state.ints.get(v)
        if twin is not None:
            return twin

        if isinstance(v, Const) and type(v.obj) is int and -_COMPACT_LIMIT < v.obj < _COMPACT_LIMIT:
            twin = self._emit(self._arena.alloc(ConstInt, value=v.obj))
        else:
            twin = self._emit(self._arena.alloc(UnboxInt, args=[v], state=state))

        self._state.ints[v] = twin
        return twin

    def _int_to_float(self, v: Value, *, exact: bool = False, state: FrameState | None = None) -> Value:
        if isinstance(v, ConstInt):
            if exact and abs(v.value) > _EXACT_FLOAT_INT:
                return self._emit(self._arena.alloc(IntToFloat, args=[v], exact=True, state=state))
            # (a float object to read the double out of: converted where the code runs, the back end would make
            # the constant a datum of its own - and the code has nowhere to keep one)
            obj = float(v.value)
            self._graph.pins.append(obj)
            return self._emit(self._arena.alloc(ConstFloat, obj=obj))

        return self._emit(self._arena.alloc(IntToFloat, args=[v], exact=exact, state=state if exact else None))

    def _float_of(
            self,
            entry: Entry,
            taken_for: type | None,
            state: FrameState,
            *,
            exact: bool = False,
    ) -> Value:
        v = entry.value
        if v.rep is Rep.FLOAT:
            return v
        if v.rep is Rep.INT:
            return self._int_to_float(v, exact=exact, state=state)
        twin = self._state.floats.get(v)
        if twin is not None:
            return twin

        if taken_for is int:  # (a mixed operation's int operand: exactly a double when |x| <= 2**53)
            if isinstance(v, Const) and type(v.obj) is int and (not exact or abs(v.obj) <= _EXACT_FLOAT_INT):
                try:
                    fobj = float(v.obj)
                except OverflowError:
                    pass
                else:
                    self._graph.pins.append(fobj)
                    return self._emit(self._arena.alloc(ConstFloat, obj=fobj))

            return self._int_to_float(self._int_of(entry, state), exact=exact, state=state)

        if isinstance(v, Const) and type(v.obj) is float:
            twin = self._emit(self._arena.alloc(ConstFloat, obj=v.obj))
        else:
            twin = self._emit(self._arena.alloc(UnboxFloat, args=[v], state=state))

        self._state.floats[v] = twin
        return twin

    def _number_val(
            self,
            entry: Entry,
            known: type | None,
            state: FrameState,
            *,
            exact: bool = False,
    ) -> Value:
        """Unbox an operand that may be either exact `float` or compact `int` into a `Rep.FLOAT`."""

        v = entry.value
        if v.rep is Rep.FLOAT:
            return v
        if v.rep is Rep.INT:
            return self._int_to_float(v, exact=exact, state=state)
        if v in self._state.floats:
            return self._state.floats[v]
        if v in self._state.ints:
            return self._int_to_float(self._state.ints[v], exact=exact, state=state)
        if known is int:
            return self._float_of(entry, int, state, exact=exact)
        if known is float:
            return self._float_of(entry, float, state, exact=exact)

        if isinstance(v, Const):
            if type(v.obj) is float:
                twin: Value = self._emit(self._arena.alloc(ConstFloat, obj=v.obj))
                self._state.floats[v] = twin
                return twin

            if type(v.obj) is int and (not exact or abs(v.obj) <= _EXACT_FLOAT_INT):
                try:
                    fobj = float(v.obj)
                except OverflowError:
                    pass
                else:
                    self._graph.pins.append(fobj)
                    return self._emit(self._arena.alloc(ConstFloat, obj=fobj))

        return self._emit(self._arena.alloc(UnboxNumber, args=[v], state=state))

    def _release_number(self, entry: Entry) -> None:
        if entry.owned and entry.value.rep is Rep.REF:
            self._emit(self._arena.alloc(Close, args=[entry.value]))

    def _guess(self, entry: Entry, profiled: type | None) -> type | None:
        """What to take an operand for: what it is known to be, else what the profile has seen it be."""

        known = self._type_of(entry)
        return known if known is not None else profiled

    # instructions

    def _generic(
            self,
            instr: DecodedInstr,
            *,
            then: DecodedInstr | None = None,
    ) -> Generic:
        # `then`: where the interpreter goes on if Python ran in the instruction and may have written this frame's
        # locals - the next instruction unless said; a branch's two ways are the caller's to guard.
        oi = instr.opinfo
        if self._inline is not None:
            raise NotInlinedError(oi.name)
        n_in = oi.pops(instr.oparg)
        n_out = oi.pushes(instr.oparg)
        if self._runnable is not None and not self._runnable(instr):
            raise HirUnsupportedError('generic', f'{oi.name} at {instr.offset}')
        quiet = self._runs_no_python(instr)
        if not quiet:
            self._state.clear_types()
        self._materialize_locals()
        self._materialize_stack()
        st = self._state
        if n_in > len(st.stack):
            raise HirUnsupportedError('stack', f'{oi.name} at {instr.offset} takes more than the stack has')
        op = ta.cast(Generic, self._emit(self._arena.alloc(
            Generic,
            instr=instr,
            args=[e.value for e in st.stack[len(st.stack) - n_in:]],
            state=self._frame_state(instr),
            rep=Rep.BOOL if oi.control == 'branch' else None,
        )))
        del st.stack[len(st.stack) - n_in:]
        base = len(st.stack)
        for j in range(n_out):
            st.stack.append(Entry(self._emit(self._arena.alloc(LoadStack, depth=base + j)), owned=True))

        if oi.name in _LOCAL_WRITERS:
            st.locals = [None] * len(st.locals)
            st.live.clear()
            st.needs_frame_guard_mask = 0

        if not quiet and oi.control == 'next':
            after = then if then is not None else self._after(instr)
            if self._calls_python is not None and self._calls_python(instr):
                self._emit(self._arena.alloc(CheckBreaker, instr=instr, state=self._frame_state(after)))
            self._ran_python(after)

        return op

    def _as_itself(self, instr: DecodedInstr) -> None:
        """`instr` with no typed form: by its recipe where that is one call (lifting.leaves), else as it is."""

        # (an instruction that writes the frame's locals stays the lifter's to follow: `_generic`)
        if instr.opinfo.name in _LOCAL_WRITERS or not self._leaves.leaf(instr):
            self._generic(instr)

    @staticmethod
    def _runs_no_python(instr: DecodedInstr) -> bool:
        name = instr.opinfo.name

        # (CALL_INTRINSIC_1's INTRINSIC_STOPITERATION_ERROR: every generator's own handler, which looks at the
        # exception's type and may wrap it)
        return name in _NO_PYTHON or (name == 'CALL_INTRINSIC_1' and instr.oparg == _STOPITERATION_ERROR)

    def _ran_python(
            self,
            then: DecodedInstr,
            *,
            block: Block | None = None,
            state: State | None = None,
            defer_frame_guard: bool = False,
    ) -> None:
        """
        Python may have run, with the frame in order and the whole operand stack in it: it may have written a local
        through `f_locals`. See `_observed` for the two things done about it.
        """

        st = state if state is not None else self._state
        if self._observed:
            self._forget(block=block, state=state)

        elif self._rereads and self._forget_locals(st):
            st.needs_frame_guard_mask = 0

        elif (
                block is None and self._inline is None and not st.live and
                (defer_frame_guard or not any(is_pending(v) for v in st.locals)) and
                not any(e.local is not None for e in st.stack)
        ):
            # Defer GuardNoFrameObject until a stale cached local is actually read, a droppable store relies on it, or
            # a multi-predecessor join merges it: eliminates back-to-back frame guards across consecutive calls and
            # trailing guards right before return, while freshly stored locals clear their own bit.
            mask = st.needs_frame_guard_mask
            for i, v in enumerate(st.locals):
                if v is not None:
                    mask |= 1 << i
            st.needs_frame_guard_mask = mask

        else:
            self._guard_frame(then, block=block, state=st)

    def _flush_frame_guard(self, instr: DecodedInstr) -> None:
        st = self._state
        if st.needs_frame_guard_mask:
            st.needs_frame_guard_mask = 0
            self._guard_frame(instr)

    def _guard_cached_locals(self, instr: DecodedInstr, *indices: int) -> None:
        st = self._state
        if st.needs_frame_guard_mask and any((st.needs_frame_guard_mask >> i) & 1 for i in indices):
            self._flush_frame_guard(instr)

    def _forget_locals(self, st: State) -> bool:
        """
        The other answer to "Python ran" (docs/82): where every local this code knows anything of is a reference in
        its slot, nothing is asked - what is known of the locals is dropped, and each is read from the frame when
        it is next used. A load where the guard was a load, a test and a branch at every call, and a slot written
        through `f_locals` meanwhile is simply read. (What the operand stack holds stays: nothing writes that, and
        an object a local was rebound away from is kept by the frame object that did it - CPython's
        f_overwritten_fast_locals.) False - the guard it is - where a local is held as a machine number, or is
        known to be one: read again it would be unboxed again.
        """

        if (
            st.live or
            any(st.number(v) is not None for v in st.locals) or
            any(e.local is not None for e in st.stack) or
            any(st.droppable(st.locals[i]) for i in self._loop_number_locals)
        ):
            return False

        st.locals = [None] * len(st.locals)
        return True

    def _forget(self, *, block: Block | None = None, state: State | None = None) -> None:
        """Nothing is known of the frame but what it holds: every local, and every stack entry, is read again."""

        st = state if state is not None else self._state
        st.locals = [None] * len(st.locals)
        st.live.clear()
        st.needs_frame_guard_mask = 0
        st.stack = [
            # (whatever kind of reference the slot holds is the stack's to give up: giving up a borrow is nothing)
            Entry(self._emit(self._arena.alloc(LoadStack, depth=depth), block=block), owned=True)
            for depth in range(len(st.stack))
        ]
        st.clear_types()

    def _after(self, instr: DecodedInstr) -> DecodedInstr:
        at = self._at[instr.offset] + 1
        if at >= len(self._ordered):
            raise HirUnsupportedError('layout', f'nothing follows {instr.opinfo.name} at {instr.offset}')
        return self._ordered[at]

    def _guard_frame(self, then: DecodedInstr, *, block: Block | None = None, state: State | None = None) -> None:
        # Python ran (docs/74): it may have written a local of this frame through `f_locals` - which takes a frame
        # object, so one that exists now is the sign. The interpreter goes on from `then`, reading the locals where
        # they are.
        self._emit(self._arena.alloc(GuardNoFrameObject, state=self._frame_state(then, state)), block=block)

    def _load_fast(self, index: int, *, borrow: bool, instr: DecodedInstr | None = None, guard: bool = True) -> None:
        st = self._state
        ctx = self._inline
        if ctx is not None:
            if index >= len(st.locals) or index in ctx.maybe_unbound:
                raise NotInlinedError('maybe unbound or freevar local')
            cur = st.locals[index]
            if not isinstance(cur, Value):
                raise NotInlinedError('unbound local')

            if cur.rep is not Rep.REF or borrow:
                st.stack.append(Entry(cur, owned=False))
            else:
                st.stack.append(Entry(self._owned(Entry(cur, owned=False)), owned=True))

            return

        if guard and ((st.needs_frame_guard_mask >> index) & 1):
            self._flush_frame_guard(check.not_none(instr))
        cur = st.locals[index]
        if is_pending(cur) and index in st.live:
            self._materialize_local(index)  # (its number may not be its value: read from the frame)
            cur = None

        if is_pending(cur):
            if borrow:
                st.stack.append(Entry(ta.cast(Value, cur), owned=False, local=index))
                return

            cur = self._materialize_local(index)  # (a reference of its own to it: there is one object, the local's)

        elif not isinstance(cur, Value):
            cur = st.locals[index] = self._emit(self._arena.alloc(LoadLocal, index=index))

        if borrow:
            st.stack.append(Entry(cur, owned=False))
        else:
            st.stack.append(Entry(self._owned(Entry(cur, owned=False)), owned=True))

    def _load_fast_check(self, index: int, instr: DecodedInstr) -> None:
        st = self._state
        ctx = self._inline
        if ctx is not None:
            if (
                index >= len(st.locals) or
                index in ctx.maybe_unbound or
                not isinstance(st.locals[index], Value) or
                isinstance(st.locals[index], (Null, Phi))
            ):
                raise NotInlinedError('LOAD_FAST_CHECK of maybe_unbound local')

            self._load_fast(index, borrow=False, instr=instr)
            return

        if (st.needs_frame_guard_mask >> index) & 1:
            self._flush_frame_guard(instr)
        cur = st.locals[index]
        if is_pending(cur) and index in st.live:
            self._materialize_local(index)
            cur = None

        if is_pending(cur):
            self._load_fast(index, borrow=False, instr=instr)
            return

        val = cur if isinstance(cur, Value) else self._emit(self._arena.alloc(LoadLocal, index=index))
        self._emit(self._arena.alloc(GuardNonNull, args=[val], state=self._frame_state(instr)))
        st.locals[index] = val
        st.stack.append(Entry(self._owned(Entry(val, owned=False)), owned=True))

    def _delete_fast_in_body(self, index: int, instr: DecodedInstr) -> bool:
        ctx = self._inline
        if ctx is None:
            return False
        st = self._state
        if index >= len(st.locals) or index in ctx.maybe_unbound:
            return False
        cur = st.locals[index]
        if not isinstance(cur, Value) or any(e.local == index for e in st.stack):
            return False

        if index in ctx.owned_locals:
            if ctx.in_loop and any(e.value is cur and not e.owned for e in st.stack):
                return False
            ctx.owned_locals.discard(index)
            if ctx.in_loop:
                self._release(instr, [cur])
            else:
                ctx.deferred.append(cur)

        st.locals[index] = UNBOUND
        return True

    def _load_fast_and_clear(self, index: int, instr: DecodedInstr) -> bool:
        if self._inline is not None:
            return self._load_fast_and_clear_in_body(index)
        if self._observed:
            return False
        st = self._state
        if any(e.local == index for e in st.stack):
            self._materialize_local(index)
        cur = st.locals[index]
        st.live.pop(index, None)
        stale = bool((st.needs_frame_guard_mask >> index) & 1)
        if stale and is_pending(cur):
            self._flush_frame_guard(instr)
        st.needs_frame_guard_mask &= ~(1 << index)
        if cur is UNBOUND and not stale:
            st.stack.append(Entry(self._emit(self._arena.alloc(Null)), owned=False))
            return True
        if is_pending(cur):
            self._emit(self._arena.alloc(StoreLocal, index=index, args=[self._emit(self._arena.alloc(Null))]))
            st.stack.append(Entry(ta.cast(Value, cur), owned=False))
            st.locals[index] = UNBOUND
            return True
        old = self._emit(self._arena.alloc(SwapLocal, index=index, args=[self._emit(self._arena.alloc(Null))]))
        st.stack.append(Entry(old, owned=True))
        st.locals[index] = UNBOUND
        return True

    def _load_fast_and_clear_in_body(self, index: int) -> bool:
        ctx = self._inline
        if ctx is None:
            return False
        st = self._state
        if index in ctx.maybe_unbound:
            raise NotInlinedError('LOAD_FAST_AND_CLEAR of maybe_unbound local')
        cur = st.locals[index]
        if cur is UNBOUND:
            st.stack.append(Entry(self._emit(self._arena.alloc(Null)), owned=False))

        elif isinstance(cur, Value):
            was_owned = index in ctx.owned_locals
            ctx.owned_locals.discard(index)
            st.stack.append(Entry(cur, owned=was_owned))

        else:
            raise NotInlinedError('LOAD_FAST_AND_CLEAR')

        st.locals[index] = UNBOUND
        return True

    def _store_fast(self, index: int, *, instr: DecodedInstr | None = None, guard: bool = True) -> Value | None:
        """
        Store the top of the stack to a local. The result is the reference the local held, where giving that up may
        run something: the caller's to release, when the instruction's stores are all made.
        """

        st = self._state
        ctx = self._inline
        if guard and ctx is None and ((st.needs_frame_guard_mask >> index) & 1) and st.droppable(st.locals[index]):
            self._flush_frame_guard(check.not_none(instr))
        entry = st.stack.pop()
        if any(e.local == index for e in st.stack):
            self._materialize_local(index)  # (a borrow of the local still on the stack: of its object as it is now)

        if ctx is not None:
            ctx.maybe_unbound.discard(index)
            old_owned: Value | None = None
            if index in ctx.owned_locals:
                ctx.owned_locals.discard(index)
                old_val = ta.cast(Value, st.locals[index])
                if ctx.in_loop:
                    old_owned = old_val
                else:
                    ctx.deferred.append(old_val)

            if (
                isinstance(entry.value, Null) or
                (
                    isinstance(entry.value, Phi) and
                    all(isinstance(x, Null) or x is entry.value for x in entry.value.incoming)
                )
            ):
                st.locals[index] = UNBOUND

            elif (
                isinstance(entry.value, (VirtualTuple, VirtualEmptyDict)) or
                (entry.value.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL) and entry.local is None)
            ):
                st.locals[index] = entry.value

            else:
                st.locals[index] = self._owned(entry)
                ctx.owned_locals.add(index)

            return old_owned

        old = st.locals[index]
        old_safe = st.droppable(old)
        st.live.pop(index, None)  # (stored to: whatever it becomes, it is that)
        st.needs_frame_guard_mask &= ~(1 << index)
        if (
            entry.value.rep in NUMBERS and
            entry.local is None and
            old_safe and
            (is_pending(old) or sum(1 for v in st.locals if is_pending(v)) < _MAX_NUMBER_LOCALS)
        ):
            # stays a machine number: nothing is boxed and nothing stored - the slot keeps what it shows, whose
            # release runs nothing whenever it comes
            st.locals[index] = entry.value
            return None

        value = self._owned(entry)
        if isinstance(value, Null):
            st.locals[index] = UNBOUND
        elif isinstance(value, SwapLocal):
            # A value restored from `LOAD_FAST_AND_CLEAR`'s `SwapLocal(Null)` may be NULL at runtime: never cache it
            # as a non-NULL SSA local.
            st.locals[index] = None
        else:
            st.locals[index] = value
        if old_safe:
            self._emit(self._arena.alloc(StoreLocal, index=index, args=[value]))
            return None

        return self._emit(self._arena.alloc(SwapLocal, index=index, args=[value]))

    def _release(
            self,
            instr: DecodedInstr,
            held: ta.Sequence[Value | None],
            *,
            then: DecodedInstr | None = None,
    ) -> None:
        """Give up the references `instr` has taken out of the frame, which is now as the instruction leaves it."""

        st = self._state
        refs: list[Value] = []
        for v in held:
            if v is None or isinstance(v, (Const, Null, BoxBool)):
                continue
            kt = self.known_type(v)
            if kt in (bool, type(None)):
                continue  # immortal singletons (True, False, None)

            if kt in NO_FINALIZER or v in st.ints or v in st.floats:
                self._emit(self._arena.alloc(Close, args=[v]))  # (runs nothing)
            else:
                refs.append(v)

        if not refs:
            return

        if self._inline is not None:
            if not self._inline.in_loop:
                self._inline.deferred.extend(refs)  # (given up when the body is done: nothing runs inside it)
                return

            next_i = then if then is not None else self._after(instr)
            state = self._frame_state(instr, next_instr=next_i)
            for at in range(len(refs)):
                self._emit(self._arena.alloc(Release, args=refs[at:], state=state, at=instr, observed=False))
            self._inline.done = True
            self._inline.ran_python = True
            st.clear_types()
            return

        if self._observed:
            self._materialize_locals()
            self._materialize_stack()

        state = self._frame_state(then if then is not None else self._after(instr))
        for at in range(len(refs)):
            self._emit(self._arena.alloc(Release, args=refs[at:], state=state, at=instr, observed=self._observed))
        st.clear_types()  # (Python may have run)
        if self._observed:
            self._forget()

    def _pop_top(self, instr: DecodedInstr) -> None:
        st = self._state
        entry = st.stack.pop()
        if not entry.owned or entry.value.rep is not Rep.REF:
            pass

        elif self._type_of(entry) in NO_FINALIZER:
            self._emit(self._arena.alloc(Close, args=[entry.value]))

        else:
            self._release(instr, [entry.value])

    def _polymorphic_number_binary(
            self,
            instr: DecodedInstr,
            op: str,
            left: Entry,
            right: Entry,
            lt: type | None,
            rt: type | None,
    ) -> bool:
        """Polymorphic `int | float` `+`, `-`, `*` preserving exact Python result type (`int` iff both `int`)."""

        fver = _rt.type_version(float)
        if not fver:
            return False

        if any(
            e.value.rep is not Rep.REF or
            e.local is not None or
            isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
            for e, t in ((left, lt), (right, rt))
            if t is None
        ):
            return False

        same_val = (
            lt is None and
            rt is None and
            (
                left.value is right.value or
                (isinstance(right.value, Dup) and right.value.args[0] is left.value) or
                (isinstance(left.value, Dup) and left.value.args[0] is right.value)
            )
        )
        if lt is None and rt is None and not same_val:
            iver = _rt.type_version(int)
            if not iver:
                return False

            def cond_li() -> Value:
                return self._emit(self._arena.alloc(IsTypeVersion, args=[left.value], cls=int, version=iver))

            def cond_ri() -> Value:
                return self._emit(self._arena.alloc(IsTypeVersion, args=[right.value], cls=int, version=iver))

            def arm_ii() -> bool:
                st_arm = self._state
                st_arm.types[left.value] = TypeFact(int, iver)
                st_arm.types[right.value] = TypeFact(int, iver)
                s = self._frame_state(instr)
                al, ar = st_arm.stack[-2], st_arm.stack[-1]
                lv = self._int_of(al, s)
                rv = self._int_of(ar, s)
                res = self._emit(self._arena.alloc(IntBinary, op=op, args=[lv, rv], state=s))
                del st_arm.stack[-2:]
                self._release_number(al)
                self._release_number(ar)
                st_arm.stack.append(Entry(res))
                return True

            def arm_ff() -> bool:
                st_arm = self._state
                s = self._frame_state(instr)
                al, ar = st_arm.stack[-2], st_arm.stack[-1]
                lv = self._number_val(al, None, s)
                rv = self._number_val(ar, None, s)
                res = self._emit(self._arena.alloc(FloatBinary, op=op, args=[lv, rv], state=s))
                del st_arm.stack[-2:]
                self._release_number(al)
                self._release_number(ar)
                st_arm.stack.append(Entry(res))
                return True

            return self._inliner.split_conjunction(
                (cond_li, cond_ri),
                arm_ii,
                arm_ff,
                then_note=f'num {op} ii',
                else_note=f'num {op} ff',
                join_note=f'num {op} join',
            )

        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        if lt is None:
            def cond_left() -> Value:
                self.pin(float)
                return self._emit(self._arena.alloc(IsTypeVersion, args=[left.value], cls=float, version=fver))

            def arm_left_float() -> bool:
                st_arm = self._state
                st_arm.types[left.value] = TypeFact(float, fver)
                if same_val:
                    st_arm.types[right.value] = TypeFact(float, fver)
                s = self._frame_state(instr)
                al, ar = st_arm.stack[-2], st_arm.stack[-1]
                lv = self._float_of(al, float, s)
                rv = lv if same_val else self._number_val(ar, rt, s)
                res = self._emit(self._arena.alloc(FloatBinary, op=op, args=[lv, rv], state=s))
                del st_arm.stack[-2:]
                self._release_number(al)
                self._release_number(ar)
                st_arm.stack.append(Entry(res))
                return True

            arms.append((cond_left, arm_left_float, f'num {op} lf'))

        if rt is None and not same_val:
            def cond_right() -> Value:
                self.pin(float)
                return self._emit(self._arena.alloc(IsTypeVersion, args=[right.value], cls=float, version=fver))

            def arm_right_float() -> bool:
                st_arm = self._state
                st_arm.types[right.value] = TypeFact(float, fver)
                s = self._frame_state(instr)
                al, ar = st_arm.stack[-2], st_arm.stack[-1]
                lv = self._int_to_float(self._int_of(al, s))
                rv = self._float_of(ar, float, s)
                res = self._emit(self._arena.alloc(FloatBinary, op=op, args=[lv, rv], state=s))
                del st_arm.stack[-2:]
                self._release_number(al)
                self._release_number(ar)
                st_arm.stack.append(Entry(res))
                return True

            arms.append((cond_right, arm_right_float, f'num {op} rf'))

        def arm_both_int() -> bool:
            st_arm = self._state
            s = self._frame_state(instr)
            al, ar = st_arm.stack[-2], st_arm.stack[-1]
            lv = self._int_of(al, s)
            rv = lv if same_val else self._int_of(ar, s)
            res = self._emit(self._arena.alloc(IntBinary, op=op, args=[lv, rv], state=s))
            del st_arm.stack[-2:]
            self._release_number(al)
            self._release_number(ar)
            st_arm.stack.append(Entry(res))
            return True

        arms.append((None, arm_both_int, f'num {op} ii'))
        return self.split_polymorphic(arms, join_note=f'num {op} join')

    def _binary_op(self, instr: DecodedInstr) -> None:
        st = self._state
        op = _ARITH.get(instr.oparg)
        int_only = _INT_ONLY_OPS.get(instr.oparg) if op is None else None
        if op is None and int_only is None:
            if instr.oparg != SUBSCR or not self._builtins.subscript(instr):
                self._as_itself(instr)
            return

        left, right = st.stack[-2], st.stack[-1]
        profiled = self._profile.operand_types(instr.offset) or (None, None)
        lt, rt = self._guess(left, profiled[0]), self._guess(right, profiled[1])
        state = self._frame_state(instr)
        result: Value
        set_op = _SET_BINOPS.get(instr.oparg)
        if set_op is not None and lt is set and rt in (set, frozenset) and not self._observed and \
                self._exact_pair(left, right, set, state, rhs_cls=rt):
            res_set = self._emit(self._arena.alloc(SetBinop, op=set_op, args=[left.value, right.value], state=state))
            del st.stack[-2:]
            self._release_number(left)
            self._release_number(right)
            st.stack.append(Entry(res_set, owned=True))
            return

        force_big = instr.offset in self._big_ints or self._profile.operand_big_int(instr.offset)
        if int_only is not None:
            if lt is bool and rt is bool and int_only in ('and', 'or', 'xor'):
                lb_v = left.value if left.value.rep is Rep.BOOL else self._emit(
                    self._arena.alloc(BoolOf, args=[self._boxed(left).value], state=state))
                rb_v = right.value if right.value.rep is Rep.BOOL else self._emit(
                    self._arena.alloc(BoolOf, args=[self._boxed(right).value], state=state))
                res_bool = self._emit(self._arena.alloc(BoolBitop, op=int_only, args=[lb_v, rb_v]))
                del st.stack[-2:]
                self._release_number(left)
                self._release_number(right)
                st.stack.append(Entry(res_bool))
                return

            if lt is int and rt is int:
                is_big_input = force_big or any(self._is_big_int_val(e.value) for e in (left, right))
                if int_only in ('floordiv', 'mod'):
                    if is_big_input:
                        lb = self._boxed(left)
                        rb = self._boxed(right)
                        res_a = self._emit(self._arena.alloc(
                            IntArithObj, op=int_only, args=[lb.value, rb.value], state=state,
                        ))
                        del st.stack[-2:]
                        self._release_number(lb)
                        self._release_number(rb)
                        st.stack.append(Entry(res_a, owned=True))
                        return

                    result = self._emit(self._arena.alloc(
                        IntBinary,
                        op=int_only, args=[self._int_of(left, state), self._int_of(right, state)], state=state))
                    del st.stack[-2:]
                    self._release_number(left)
                    self._release_number(right)
                    st.stack.append(Entry(result))
                    return

                # 59-bit Rep.INT covers all 32-bit unsigned ints (AES/hashing) and register masks with zero boxing;
                # sites that see >59-bit ints (e.g. MASK64, 64-bit arm64 register masks, multi-word bignums) or
                # constant shifts outside 0..58 (e.g. `x64 >> 63`, `1 << 63`) are either caught statically or promoted
                # directly via `big_ints` -> `IntBitop`.
                bad_const_shift = False
                if int_only in ('lshift', 'rshift'):
                    if isinstance(right.value, Const) and type(right.value.obj) is int:
                        bad_const_shift = not (0 <= right.value.obj < 59)

                    elif isinstance(right.value, ConstInt):
                        bad_const_shift = not (0 <= right.value.value < 59)

                if not is_big_input and not bad_const_shift:
                    lv = self._int_of(left, state)
                    rv = self._int_of(right, state)
                    no_leave = (
                        self._inline is not None and (
                            int_only in ('and', 'or', 'xor') or
                            (int_only == 'rshift' and isinstance(rv, ConstInt) and 0 <= rv.value < 59)
                        )
                    )
                    result = self._emit(self._arena.alloc(
                        IntBinary,
                        op=int_only,
                        args=[lv, rv],
                        checked=not no_leave,
                        state=None if no_leave else state,
                    ))
                    del st.stack[-2:]
                    self._release_number(left)
                    self._release_number(right)
                    st.stack.append(Entry(result))
                    return

                lb = self._boxed(left)
                rb = self._boxed(right)
                res_b = self._emit(self._arena.alloc(IntBitop, op=int_only, args=[lb.value, rb.value], state=state))
                del st.stack[-2:]
                self._release_number(lb)
                self._release_number(rb)
                st.stack.append(Entry(res_b, owned=True))
                return

            self._as_itself(instr)
            return

        op = check.not_none(op)
        if lt is int and rt is int and op in _INT_ARITH:
            is_big_arith = force_big or any(self._is_big_int_val(e.value) for e in (left, right))
            if is_big_arith:
                lb = self._boxed(left)
                rb = self._boxed(right)
                res_a = self._emit(self._arena.alloc(IntArithObj, op=op, args=[lb.value, rb.value], state=state))
                del st.stack[-2:]
                self._release_number(lb)
                self._release_number(rb)
                st.stack.append(Entry(res_a, owned=True))
                return

            result = self._emit(self._arena.alloc(
                IntBinary,
                op=op, args=[self._int_of(left, state), self._int_of(right, state)], state=state))

        elif {lt, rt} <= {int, bool} and bool in (lt, rt) and op in ('add', 'sub', 'mul'):
            def _int_or_bool_val(e: Entry, t: type | None) -> Value:
                if t is bool:
                    bv = e.value if e.value.rep is Rep.BOOL else self._emit(
                        self._arena.alloc(BoolOf, args=[self._boxed(e).value], state=state))
                    return self._emit(self._arena.alloc(BoolToInt, args=[bv]))

                return self._int_of(e, state)

            result = self._emit(self._arena.alloc(
                IntBinary,
                op=op, args=[_int_or_bool_val(left, lt), _int_or_bool_val(right, rt)], state=state))

        elif (
            instr.oparg == 5 and
            not self._observed and
            (
                (lt is list and rt is int) or
                (lt is int and rt is list)
            )
        ):
            lst_e, n_e = (left, right) if lt is list else (right, left)
            if (
                lst_e.value.rep is Rep.REF and
                lst_e.local is None and
                not isinstance(lst_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
            ):
                ver = _rt.type_version(list)
                if self._type_of(lst_e) is list or ver:
                    if self._type_of(lst_e) is not list:
                        self._guard_type(lst_e.value, list, ver, state)
                    n_val = self._int_of(n_e, state)
                    res_lr = self._emit(self._arena.alloc(ListRepeat, args=[lst_e.value, n_val], state=state))
                    del st.stack[-2:]
                    self._release_number(left)
                    self._release_number(right)
                    st.stack.append(Entry(res_lr, owned=True))
                    return

            self._as_itself(instr)
            return

        elif (
            instr.oparg in (5, 18) and
            not self._observed and
            (
                (lt is str and rt in (int, None)) or
                (lt in (int, None) and rt is str)
            )
        ):
            str_e, n_e = (left, right) if lt is str else (right, left)
            if (
                str_e.value.rep is Rep.REF and
                str_e.local is None and
                not isinstance(str_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                (
                    n_e.value.rep is Rep.INT or
                    (
                        n_e.value.rep is Rep.REF and
                        n_e.local is None and
                        not isinstance(n_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                    )
                )
            ):
                ver = _rt.type_version(str)
                if self._type_of(str_e) is str or ver:
                    if self._type_of(str_e) is not str:
                        self._guard_type(str_e.value, str, ver, state)
                    n_val = self._int_of(n_e, state)
                    res_sr = self._emit(self._arena.alloc(StrRepeat, args=[str_e.value, n_val], state=state))
                    del st.stack[-2:]
                    self._release_number(left)
                    self._release_number(right)
                    st.stack.append(Entry(res_sr, owned=True))
                    return

            self._as_itself(instr)
            return

        elif {lt, rt} <= {int, float} and (float in (lt, rt) or op == 'div'):
            exact_div = op == 'div' and lt is int and rt is int
            result = self._emit(self._arena.alloc(
                FloatBinary,
                op=op,
                args=[
                    self._float_of(left, lt, state, exact=exact_div),
                    self._float_of(right, rt, state, exact=exact_div),
                ],
                state=state,
            ))

        elif (
            op == 'add' and
            lt is str and
            rt is str and
            not self._observed and
            self._strs(left, right, state)
        ):
            res = self._emit(self._arena.alloc(StrConcat, args=[left.value, right.value]))
            del st.stack[-2:]
            self._release_number(left)
            self._release_number(right)
            st.stack.append(Entry(res, owned=True))
            return

        elif (
            op == 'add' and
            lt is bytes and
            rt is bytes and
            not self._observed and
            self._exact_pair(left, right, bytes, state)
        ):
            res = self._emit(self._arena.alloc(BytesConcat, args=[left.value, right.value]))
            del st.stack[-2:]
            self._release_number(left)
            self._release_number(right)
            st.stack.append(Entry(res, owned=True))
            return

        elif (
            op == 'add' and
            lt is tuple and
            rt is tuple and
            not self._observed and
            self._exact_pair(left, right, tuple, state)
        ):
            res_tc = self._emit(self._arena.alloc(TupleConcat, args=[left.value, right.value], state=state))
            del st.stack[-2:]
            st.stack.append(Entry(res_tc, owned=True))
            to_rel = [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF]
            if to_rel:
                self._release(instr, to_rel)
            return

        elif (
            instr.oparg == 13 and
            lt is bytearray and
            rt is bytes and
            not self._observed and
            left.value.rep is Rep.REF and
            left.local is None and
            right.value.rep is Rep.REF and
            right.local is None and
            not isinstance(left.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
            not isinstance(right.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            ba_ver = _rt.type_version(bytearray)
            b_ver = _rt.type_version(bytes)
            if (self._type_of(left) is bytearray or ba_ver) and (self._type_of(right) is bytes or b_ver):
                if self._type_of(left) is not bytearray:
                    self._guard_type(left.value, bytearray, ba_ver, state)
                if self._type_of(right) is not bytes:
                    self._guard_type(right.value, bytes, b_ver, state)
                self._emit(self._arena.alloc(ByteArrayExtend, args=[left.value, right.value], state=state))
                del st.stack[-2:]
                if right.owned:
                    self._release(instr, [right.value])
                if left.owned:
                    st.stack.append(Entry(left.value, owned=True))
                else:
                    st.stack.append(Entry(self._emit(self._arena.alloc(
                        Dup, args=[left.value], type=bytearray,
                    )), owned=True))
                if self._inline is not None:
                    self._inline.done = True
                return

            self._as_itself(instr)
            return

        elif (
            (nums := self._profile.operand_numbers(instr.offset)) is not None and
            len(nums) == 2 and
            (lt in (int, float) or nums[0]) and
            (rt in (int, float) or nums[1]) and
            all(
                e.value.rep in (Rep.INT, Rep.FLOAT) or
                (
                    e.value.rep is Rep.REF and
                    e.local is None and
                    not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                )
                for e in (left, right)
            )
        ):
            if op == 'div' or lt is float or rt is float:
                exact_num = op == 'div'
                result = self._emit(self._arena.alloc(
                    FloatBinary,
                    op=op,
                    args=[
                        self._number_val(left, lt, state, exact=exact_num),
                        self._number_val(right, rt, state, exact=exact_num),
                    ],
                    state=state,
                ))

            elif self._polymorphic_number_binary(instr, op, left, right, lt, rt):
                return

            else:
                self._as_itself(instr)
                return

        else:
            if (
                not self._observed and
                instr.oparg in _DUNDER_BINOPS and
                self.can_call_out(instr) and
                lt is not None and
                rt is not None and
                (rt is lt or not issubclass(rt, lt)) and
                left.value.rep is Rep.REF and
                left.local is None and
                not isinstance(left.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
            ):
                dunder = plan_dunder_method(lt, _DUNDER_BINOPS[instr.oparg])
                if dunder is not None:
                    guard_other: tuple[type, int] | None = None
                    other_ok = True
                    if right.value.rep is Rep.REF and right.local is None and self._type_of(right) is not rt:
                        rt_ver = _rt.type_version(rt)
                        if rt_ver:
                            guard_other = (rt, rt_ver)
                        else:
                            other_ok = False

                    if other_ok and self.splice(
                            instr, dunder.func, 2, 2,
                            guard_self=(left.value, lt, dunder.version),
                            guard_other=guard_other,
                            forbid_not_implemented=True,
                    ):
                        self.pin(lt)
                        if guard_other is not None:
                            self.pin(rt)
                        return

            self._as_itself(instr)
            return

        del st.stack[-2:]
        self._release_number(left)
        self._release_number(right)
        st.stack.append(Entry(result))

    def _binary_slice(self, instr: DecodedInstr) -> bool:
        if self._observed:
            return False
        st = self._state
        container, start, stop = st.stack[-3], st.stack[-2], st.stack[-1]
        if (
                container.value.rep is not Rep.REF or
                container.local is not None or
                isinstance(container.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        profiled = self._profile.operand_types(instr.offset) or (None, None, None)
        cls = self._guess(container, profiled[0])
        if cls not in (str, list, bytes, bytearray, tuple):
            return False

        start_none = isinstance(start.value, Const) and start.value.obj is None
        stop_none = isinstance(stop.value, Const) and stop.value.obj is None
        st_t = None if start_none else self._guess(start, profiled[1])
        sp_t = None if stop_none else self._guess(stop, profiled[2])
        if (not start_none and st_t is not int) or (not stop_none and sp_t is not int):
            return False

        ver = _rt.type_version(cls)
        if not ver:
            return False

        state = self._frame_state(instr)
        if self._type_of(container) is not cls:
            self._guard_type(container.value, cls, ver, state)

        start_v = self._emit(self._arena.alloc(ConstInt, value=0)) if start_none else self._int_of(start, state)

        if cls is str:
            stop_v = (
                self._emit(self._arena.alloc(Length, kind=str, args=[container.value], state=state))
                if stop_none else
                self._int_of(stop, state)
            )
            res: Value = self._emit(self._arena.alloc(StrSlice, args=[container.value, start_v, stop_v]))

        elif cls is bytes:
            stop_v = self._emit(self._arena.alloc(ConstInt, value=0)) if stop_none else self._int_of(stop, state)
            none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
            res = self._emit(self._arena.alloc(
                BytesSlice, args=[container.value, start_v, stop_v], none_mask=none_mask, state=state,
            ))

        elif cls is bytearray:
            stop_v = self._emit(self._arena.alloc(ConstInt, value=0)) if stop_none else self._int_of(stop, state)
            none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
            res = self._emit(self._arena.alloc(
                ByteArraySlice, args=[container.value, start_v, stop_v], none_mask=none_mask, state=state,
            ))

        elif cls is tuple:
            stop_v = self._emit(self._arena.alloc(ConstInt, value=0)) if stop_none else self._int_of(stop, state)
            none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
            res = self._emit(self._arena.alloc(
                TupleSlice, args=[container.value, start_v, stop_v], none_mask=none_mask, state=state,
            ))

        else:
            stop_v = self._emit(self._arena.alloc(ConstInt, value=0)) if stop_none else self._int_of(stop, state)
            none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
            res = self._emit(self._arena.alloc(ListSlice, args=[container.value, start_v, stop_v], none_mask=none_mask))

        del st.stack[-3:]
        st.stack.append(Entry(res, owned=True))
        if container.owned:
            self._release(instr, [container.value])
        if not start_none:
            self._release_number(start)
        if not stop_none:
            self._release_number(stop)
        return True

    def _store_slice(self, instr: DecodedInstr) -> bool:
        if self._observed or self._inline is not None:
            return False

        st = self._state
        value, container, start, stop = st.stack[-4], st.stack[-3], st.stack[-2], st.stack[-1]
        if (
                container.value.rep is not Rep.REF or
                container.local is not None or
                isinstance(container.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
                value.value.rep is not Rep.REF or
                value.local is not None or
                isinstance(value.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        profiled = self._profile.operand_types(instr.offset)
        start_none = isinstance(start.value, Const) and start.value.obj is None
        stop_none = isinstance(stop.value, Const) and stop.value.obj is None
        st_t = None if start_none else self._guess(start, profiled[2] if profiled else None)
        sp_t = None if stop_none else self._guess(stop, profiled[3] if profiled else None)
        if (not start_none and st_t not in (None, int)) or (not stop_none and sp_t not in (None, int)):
            return False

        cls = self._type_of(container)
        if cls is not None and cls is not list:
            return False

        if (
            cls is None and
            profiled is not None and
            profiled[1] is not None and
            profiled[1] is not list
        ):
            return False
        ver = _rt.type_version(list)
        if not ver:
            return False
        state = self._frame_state(instr)
        if cls is not list:
            self._guard_type(container.value, list, ver, state)
        start_v = self._emit(self._arena.alloc(ConstInt, value=0)) if start_none else self._int_of(start, state)
        stop_v = self._emit(self._arena.alloc(ConstInt, value=0)) if stop_none else self._int_of(stop, state)
        none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
        self._emit(self._arena.alloc(
            StoreListSlice,
            args=[container.value, start_v, stop_v, value.value],
            none_mask=none_mask,
            state=state,
        ))
        del st.stack[-4:]
        to_rel: list[Value] = []
        if value.owned:
            to_rel.append(value.value)
        if container.owned:
            to_rel.append(container.value)
        if to_rel:
            self._release(instr, to_rel)
        if not start_none:
            self._release_number(start)
        if not stop_none:
            self._release_number(stop)
        return True

    @staticmethod
    def _identity_const(entry: Entry, side: int) -> tuple[int, type, int] | None:
        if not isinstance(entry.value, Const):
            return None
        ct = type(entry.value.obj)
        if ct in _IDENTITY_EQ_TYPES:
            return side, ct, 0

        if getattr(ct, '__eq__', None) is object.__eq__ and getattr(ct, '__ne__', None) is object.__ne__:
            ver = _rt.type_version(ct)
            if ver:
                return side, ct, ver

        return None

    @staticmethod
    def _is_plain_int_cmp(tp: type | None) -> bool:
        if tp is None:
            return False
        if tp is int or tp is bool:
            return True
        return (
            issubclass(tp, int) and
            getattr(tp, '__eq__', None) is int.__eq__ and
            getattr(tp, '__ne__', None) is int.__ne__ and
            getattr(tp, '__lt__', None) is int.__lt__ and
            getattr(tp, '__le__', None) is int.__le__ and
            getattr(tp, '__gt__', None) is int.__gt__ and
            getattr(tp, '__ge__', None) is int.__ge__
        )

    @staticmethod
    def _is_big_int_val(v: Value) -> bool:
        if isinstance(v, (IntBitop, IntUnary, IntArithObj)):
            return True
        if isinstance(v, Const) and type(v.obj) is int and not (-_COMPACT_LIMIT < v.obj < _COMPACT_LIMIT):
            return True

        if isinstance(v, ReadGlobal) and type(v.globals) is dict:
            gval = dict.get(v.globals, v.global_name)
            if type(gval) is int and not (-_COMPACT_LIMIT < gval < _COMPACT_LIMIT):
                return True

        if isinstance(v, Phi):
            return any(
                isinstance(x, (IntBitop, IntUnary, IntArithObj)) or
                (isinstance(x, Const) and type(x.obj) is int and not (-_COMPACT_LIMIT < x.obj < _COMPACT_LIMIT))
                for x in v.incoming
            )

        return False

    @staticmethod
    def _is_poly_eq_safe_cls(tp: type) -> bool:
        return (
            tp in _POLY_EQ_BUILTINS or
            (
                getattr(tp, '__eq__', None) is object.__eq__ and
                getattr(tp, '__ne__', None) is object.__ne__
            )
        )

    @classmethod
    def _can_poly_eq(cls, lt: type | None, rt: type | None) -> bool:
        if lt is not None and not cls._is_poly_eq_safe_cls(lt):
            return False
        if rt is not None and not cls._is_poly_eq_safe_cls(rt):
            return False
        if (lt is None and rt in _POLY_EQ_CONTAINER_SKIP) or (rt is None and lt in _POLY_EQ_CONTAINER_SKIP):
            return False
        if lt is not None and rt is not None:
            if lt is rt and lt in _POLY_EQ_SAME_SKIP:
                return False
            pair = {lt, rt}
            if (
                    pair <= {bytes, bytearray} or
                    pair <= {set, frozenset} or
                    pair <= {dict, frozendict} or
                    (float in pair and pair <= {int, bool, float})
            ):
                return False
        return True

    @staticmethod
    def _is_compact_entry(entry: Entry, st: State) -> bool:
        return (
            entry.value.rep is Rep.INT or
            entry.value in st.ints or
            (
                isinstance(entry.value, Const) and
                type(entry.value.obj) is int and
                -_COMPACT_LIMIT < entry.value.obj < _COMPACT_LIMIT
            )
        )

    def _compare_op(self, instr: DecodedInstr) -> None:
        st = self._state
        cond = _COMPARE.get(instr.oparg >> 5)
        left, right = st.stack[-2], st.stack[-1]
        profiled = self._profile.operand_types(instr.offset) or (None, None)
        lt, rt = self._guess(left, profiled[0]), self._guess(right, profiled[1])
        state = self._frame_state(instr)
        result: Value
        if cond is not None and lt is int and rt is int:
            is_big_cmp = (
                instr.offset in self._big_ints or
                self._profile.operand_big_int(instr.offset) or
                any(self._is_big_int_val(e.value) for e in (left, right))
            )
            if is_big_cmp:
                l_unbox = left.value.rep is Rep.INT or left.value in st.ints
                r_unbox = right.value.rep is Rep.INT or right.value in st.ints
                l_i64_const = (
                    isinstance(left.value, Const) and type(left.value.obj) is int and
                    -(1 << 63) <= left.value.obj < (1 << 63)
                )
                r_i64_const = (
                    isinstance(right.value, Const) and type(right.value.obj) is int and
                    -(1 << 63) <= right.value.obj < (1 << 63)
                )
                if (l_unbox and r_i64_const) or (r_unbox and l_i64_const):
                    lv = (
                        self._int_of(left, state) if l_unbox else
                        self._emit(self._arena.alloc(ConstInt, value=ta.cast(Const, left.value).obj))
                    )
                    rv = (
                        self._int_of(right, state) if r_unbox else
                        self._emit(self._arena.alloc(ConstInt, value=ta.cast(Const, right.value).obj))
                    )
                    result = self._emit(self._arena.alloc(IntCompare, cond=cond, args=[lv, rv]))
                else:
                    lb = self._boxed(left)
                    rb = self._boxed(right)
                    result = self._emit(self._arena.alloc(
                        IntCompareObj,
                        cond=cond, cls_l=int, cls_r=int, args=[lb.value, rb.value], state=state))
                    del st.stack[-2:]
                    self._release_number(lb)
                    self._release_number(rb)
                    st.stack.append(Entry(result))
                    return
            else:
                # Straight-line `UnboxInt + IntCompare` by default: zero call-clobber diamonds, caches unboxed ints in
                # `st.ints` across `if/elif` chains, and enables `Release -> Close` demotion. Sites that actually see
                # big ints (>= 2**30) or >64-bit literals promote directly via `big_ints` -> `IntCompareObj`.
                has_huge_const = any(
                    isinstance(e.value, Const) and
                    type(e.value.obj) is int and
                    not (-(1 << 63) <= e.value.obj < (1 << 63))
                    for e in (left, right)
                )
                if has_huge_const and all(
                    e.value.rep is Rep.REF and
                    e.local is None and
                    not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                    for e in (left, right)
                ):
                    result = self._emit(self._arena.alloc(
                        IntCompareObj,
                        cond=cond,
                        cls_l=int,
                        cls_r=int,
                        args=[left.value, right.value],
                        state=state,
                    ))
                    del st.stack[-2:]
                    self._release_number(left)
                    self._release_number(right)
                    st.stack.append(Entry(result))
                    return

                l_i64_const = (
                    isinstance(left.value, Const) and
                    type(left.value.obj) is int and
                    -(1 << 63) <= left.value.obj < (1 << 63)
                )
                r_i64_const = (
                    isinstance(right.value, Const) and
                    type(right.value.obj) is int and
                    -(1 << 63) <= right.value.obj < (1 << 63)
                )
                lv = (
                    self._emit(self._arena.alloc(ConstInt, value=ta.cast(Const, left.value).obj))
                    if l_i64_const else
                    self._int_of(left, state)
                )
                rv = (
                    self._emit(self._arena.alloc(ConstInt, value=ta.cast(Const, right.value).obj))
                    if r_i64_const else
                    self._int_of(right, state)
                )
                result = self._emit(self._arena.alloc(IntCompare, cond=cond, args=[lv, rv]))

        elif (
                cond is not None and
                (
                    (self._is_plain_int_cmp(lt) and self._is_plain_int_cmp(rt)) or
                    (lt is not None and lt is not int and self._is_plain_int_cmp(lt) and rt is None) or
                    (rt is not None and rt is not int and self._is_plain_int_cmp(rt) and lt is None)
                ) and
                all(
                    e.value.rep in (Rep.INT, Rep.BOOL) or (
                        e.value.rep is Rep.REF and
                        e.local is None and
                        not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                    )
                    for e in (left, right)
                )
        ):
            plain_hints = tuple(dict.fromkeys(
                c_hint for c_hint in (lt, rt)
                if c_hint is not None and c_hint not in (int, bool)
            ))
            vers: list[tuple[type, int]] = []
            for c_hint in plain_hints:
                ver = _rt.type_version(c_hint)
                if not ver:
                    self._as_itself(instr)
                    return
                vers.append((c_hint, ver))

            for c_hint, ver in vers:
                self._emit(self._arena.alloc(
                    GuardClassVersion,
                    args=[self._emit(self._arena.alloc(Const, obj=c_hint, type=type))],
                    version=ver,
                    state=state,
                ))
                self.pin(c_hint)

            has_unboxed = any(
                e.value.rep in (Rep.INT, Rep.BOOL) or e.value in st.ints
                for e in (left, right)
            )
            is_big_cmp = (
                instr.offset in self._big_ints or
                self._profile.operand_big_int(instr.offset) or
                any(self._is_big_int_val(e.value) for e in (left, right))
            )
            has_huge_const = any(
                isinstance(e.value, Const) and isinstance(e.value.obj, int) and
                not (-(1 << 63) <= int(e.value.obj) < (1 << 63))
                for e in (left, right)
            )
            if has_unboxed and not is_big_cmp and not has_huge_const:
                def _unbox_cmp(e: Entry, tp: type | None, other_tp: type | None) -> Value:
                    if e.value.rep is Rep.INT or e.value in st.ints:
                        return self._int_of(e, state)
                    if e.value.rep is Rep.BOOL:
                        return self._emit(self._arena.alloc(BoolToInt, args=[e.value]))
                    if (
                            isinstance(e.value, Const) and
                            self._is_plain_int_cmp(type(e.value.obj)) and
                            -(1 << 63) <= int(e.value.obj) < (1 << 63)
                    ):
                        return self._emit(self._arena.alloc(ConstInt, value=int(e.value.obj)))
                    if tp is int:
                        return self._int_of(e, state)
                    cls_hint = tp if tp is not None else other_tp
                    return self._emit(self._arena.alloc(UnboxIntIndex, cls=cls_hint, args=[e.value], state=state))

                lv = _unbox_cmp(left, lt, rt)
                rv = _unbox_cmp(right, rt, lt)
                result = self._emit(self._arena.alloc(IntCompare, cond=cond, args=[lv, rv]))
                del st.stack[-2:]
                owned_sub = [
                    e.value
                    for e, tp in ((left, lt), (right, rt))
                    if e.owned
                    and e.value.rep is Rep.REF
                    and tp not in (int, bool)
                ]
                if owned_sub:
                    st.stack.append(Entry(result))
                    for e, tp in ((left, lt), (right, rt)):
                        if e.owned and e.value.rep is Rep.REF and tp in (int, bool):
                            self._release_number(e)
                    self._release(instr, owned_sub)
                else:
                    self._release_number(left)
                    self._release_number(right)
                    st.stack.append(Entry(result))
                return

            lb = self._boxed(left) if left.value.rep is not Rep.REF else left
            rb = self._boxed(right) if right.value.rep is not Rep.REF else right
            result = self._emit(self._arena.alloc(
                IntCompareObj,
                cond=cond,
                cls_l=lt if lt is not None else rt,
                cls_r=rt if rt is not None else lt,
                args=[lb.value, rb.value],
                state=state,
            ))
            del st.stack[-2:]
            self._release_number(lb)
            self._release_number(rb)
            st.stack.append(Entry(result))
            return

        elif cond is not None and {lt, rt} <= {int, float} and float in (lt, rt):
            result = self._emit(self._arena.alloc(
                FloatCompare,
                cond=cond,
                args=[
                    self._float_of(left, lt, state, exact=True),
                    self._float_of(right, rt, state, exact=True),
                ],
            ))

        elif (
                cond is not None and
                (nums := self._profile.operand_numbers(instr.offset)) is not None and
                len(nums) == 2 and
                (lt in (int, float) or nums[0]) and (rt in (int, float) or nums[1]) and
                all(
                    e.value.rep in (Rep.INT, Rep.FLOAT) or
                    (
                        e.value.rep is Rep.REF and
                        e.local is None and
                        not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                    )
                    for e in (left, right)
                )
        ):
            result = self._emit(self._arena.alloc(
                FloatCompare,
                cond=cond,
                args=[
                    self._number_val(left, lt, state, exact=True),
                    self._number_val(right, rt, state, exact=True),
                ],
            ))

        elif (
                cond in ('eq', 'ne') and
                lt is str and
                rt is str and
                self._strs(left, right, state)
        ):
            # two strs, equal or not (docs/86): a flag, the operands where they are - and giving a str up runs
            # nothing
            result = self._emit(self._arena.alloc(StrEqual, negate=cond == 'ne', args=[left.value, right.value]))

        elif (
                cond in ('eq', 'ne') and
                lt is bytes and
                rt is bytes and
                self._exact_pair(left, right, bytes, state)
        ):
            result = self._emit(self._arena.alloc(BytesEqual, negate=cond == 'ne', args=[left.value, right.value]))

        elif (
                cond in ('eq', 'ne') and
                lt is tuple and
                rt is tuple and
                self._exact_pair(left, right, tuple, state)
        ):
            res_t = self._emit(self._arena.alloc(
                TupleEqual, negate=cond == 'ne', args=[left.value, right.value], state=state,
            ))
            del st.stack[-2:]
            st.stack.append(Entry(res_t))
            self._release(instr, [e.value for e in (left, right) if e.owned])
            return

        elif (
                cond in ('lt', 'le', 'gt', 'ge') and
                lt is tuple and
                rt is tuple and
                self._exact_pair(left, right, tuple, state)
        ):
            res_tc = self._emit(self._arena.alloc(TupleCompare, op=cond, args=[left.value, right.value], state=state))
            del st.stack[-2:]
            st.stack.append(Entry(res_tc))
            self._release(instr, [e.value for e in (left, right) if e.owned])
            return

        elif (
                cond in ('eq', 'ne') and
                lt is type(None) and
                rt is type(None) and
                left.value.rep is Rep.REF and
                left.local is None and
                right.value.rep is Rep.REF and
                right.local is None and
                not isinstance(left.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                not isinstance(right.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            if self._type_of(left) is not type(None):
                self._emit(self._arena.alloc(GuardIs, args=[left.value], obj=None, state=state))
            if self._type_of(right) is not type(None):
                self._emit(self._arena.alloc(GuardIs, args=[right.value], obj=None, state=state))
            result = self._emit(self._arena.alloc(ConstBool, value=(cond == 'eq')))
            del st.stack[-2:]
            st.stack.append(Entry(result))
            self._release(instr, [e.value for e in (left, right) if e.owned])
            return

        elif (
            cond in ('eq', 'ne') and
            lt is not None and
            lt is rt and
            lt not in (int, float, str) and
            (
                lt is sentinel or
                (
                    getattr(lt, '__eq__', None) is object.__eq__ and
                    getattr(lt, '__ne__', None) is object.__ne__
                )
            ) and
            left.value.rep is Rep.REF and
            left.local is None and
            right.value.rep is Rep.REF and
            right.local is None and
            not isinstance(left.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
            not isinstance(right.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
            (ver := _rt.type_version(lt))
        ):
            # Two instances of a single type whose __eq__/__ne__ is object's identity comparison (e.g. enum.Enum).
            if self._type_of(left) is not lt:
                self._guard_type(left.value, lt, ver, state)
            if self._type_of(right) is not lt:
                self._guard_type(right.value, lt, ver, state)
            same = self._emit(self._arena.alloc(IsSame, args=[left.value, right.value]))
            result = self._emit(self._arena.alloc(BoolNot, args=[same])) if cond == 'ne' else same
            del st.stack[-2:]
            st.stack.append(Entry(result))
            self._release(instr, [e.value for e in (left, right) if e.owned])
            return

        else:
            if (
                    not self._observed and
                    cond is not None and
                    cond in _DUNDER_COMPARES and
                    self.can_call_out(instr) and
                    lt is not None and
                    rt is not None and
                    (rt is lt or not issubclass(rt, lt)) and
                    left.value.rep is Rep.REF and
                    left.local is None and
                    not isinstance(left.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                    (dunder := plan_dunder_method(lt, _DUNDER_COMPARES[cond])) is not None
            ):
                guard_other: tuple[type, int] | None = None
                other_ok = True
                if right.value.rep is Rep.REF and right.local is None and self._type_of(right) is not rt:
                    rt_ver = _rt.type_version(rt)
                    if rt_ver:
                        guard_other = (rt, rt_ver)
                    else:
                        other_ok = False

                if other_ok and self.splice(
                        instr,
                        dunder.func,
                        2,
                        2,
                        guard_self=(left.value, lt, dunder.version),
                        guard_other=guard_other,
                        forbid_not_implemented=True,
                ):
                    self.pin(lt)
                    if guard_other is not None:
                        self.pin(rt)
                    if instr.oparg & 16:
                        top = st.stack[-1]
                        if top.value.rep is not Rep.BOOL:
                            if isinstance(top.value, Const):
                                st.stack[-1] = Entry(self._emit(self._arena.alloc(
                                    ConstBool, value=bool(top.value.obj),
                                )))
                            else:
                                st.stack[-1] = Entry(self._emit(self._arena.alloc(IsTrue, args=[top.value])))
                    return

            if (
                cond in ('eq', 'ne') and
                not self._observed and
                bool(instr.oparg & 16) and
                self._inline is None and
                self.can_call_out(instr) and
                left.value.rep is Rep.REF and
                left.local is None and
                right.value.rep is Rep.REF and
                right.local is None and
                not isinstance(left.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                not isinstance(right.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                (id_info := self._identity_const(right, 1) or self._identity_const(left, 0)) is not None
            ):
                side, const_cls, const_ver = id_info
                if const_ver:
                    const_v = right.value if side == 1 else left.value
                    self._guard_type(const_v, const_cls, const_ver, state)
                    self.pin(const_cls)

                self.call_out()
                left, right = st.stack[-2], st.stack[-1]
                then = self._after(instr)
                result = self._emit(self._arena.alloc(
                    Compare,
                    args=[left.value, right.value],
                    instr=instr,
                    op=instr.oparg >> 5,
                    as_bool=True,
                    identity_side=side,
                    state=self._frame_state(instr),
                    rep=Rep.BOOL,
                ))
                del st.stack[-2:]
                st.stack.append(Entry(result))
                self._release(instr, [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF])
                self.ran_python(then)
                return

            if (
                    cond in ('eq', 'ne') and
                    not self._observed and
                    self._speculates and
                    (
                        instr.offset not in self._callee_despecialized
                        if self._inline is not None else
                        instr.offset not in self._despecialized
                    ) and
                    left.value.rep is Rep.REF and
                    left.local is None and
                    right.value.rep is Rep.REF and
                    right.local is None and
                    not isinstance(left.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                    not isinstance(right.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                    self._can_poly_eq(lt, rt)
            ):
                neg = cond == 'ne'
                if isinstance(right.value, Const) and right.value.obj is None:
                    res_pe = self._emit(self._arena.alloc(
                        PolyEq, mode='none', negate=neg, args=[left.value], state=state,
                    ))
                elif isinstance(left.value, Const) and left.value.obj is None:
                    res_pe = self._emit(self._arena.alloc(
                        PolyEq, mode='none', negate=neg, args=[right.value], state=state,
                    ))
                elif self.known_type(right.value) is str:
                    res_pe = self._emit(self._arena.alloc(
                        PolyEq, mode='str', negate=neg, args=[left.value, right.value], state=state,
                    ))
                elif self.known_type(left.value) is str:
                    res_pe = self._emit(self._arena.alloc(
                        PolyEq, mode='str', negate=neg, args=[right.value, left.value], state=state,
                    ))
                else:
                    res_pe = self._emit(self._arena.alloc(
                        PolyEq, mode='obj', negate=neg, args=[left.value, right.value], state=state,
                    ))
                del st.stack[-2:]
                st.stack.append(Entry(res_pe))
                self._release(instr, [e.value for e in (left, right) if e.owned])
                return

            if self._inline is not None and self.can_call_out(instr):
                self.call_out()
                left, right = st.stack[-2], st.stack[-1]
                as_bool = bool(instr.oparg & 16)
                then = self._after(instr)
                result = self._emit(self._arena.alloc(
                    Compare,
                    args=[left.value, right.value],
                    instr=instr,
                    op=instr.oparg >> 5,
                    as_bool=as_bool,
                    state=self._frame_state(instr, next_instr=then),
                    rep=Rep.BOOL if as_bool else Rep.REF,
                ))
                del st.stack[-2:]
                st.stack.append(Entry(result, owned=not as_bool))
                self._release(instr, [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF])
                self.ran_python(then)
                return

            self._as_itself(instr)
            return

        del st.stack[-2:]
        self._release_number(left)
        self._release_number(right)
        st.stack.append(Entry(result))

    def can_elide_empty_kwargs(self, instr: DecodedInstr) -> bool:
        if not self._speculates or instr.oparg != 0:
            return False
        if self._inline is None and instr.offset in self._despecialized:
            return False
        site = self._site(instr)
        if site is None or site[1] + 3 >= len(site[0].instrs):
            return False
        load, merge, call = site[0].instrs[site[1] + 1:site[1] + 4]
        if (
                load.opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or
                (merge.opinfo.name, merge.oparg) != ('DICT_MERGE', 1) or
                call.opinfo.name != 'CALL_FUNCTION_EX'
        ):
            return False

        lv = self._state.locals[load.oparg]
        if self._inline is not None:
            return isinstance(lv, VirtualEmptyDict) or (isinstance(lv, BuildDict) and lv in self.fresh_varkw_dicts)
        if not (self._code.co_flags & _CO_VARKEYWORDS):
            return False
        varkw_idx = self._code.co_argcount + self._code.co_kwonlyargcount + bool(self._code.co_flags & _CO_VARARGS)
        return (
            load.oparg == varkw_idx and
            (
                lv is None or
                lv is SAFE or
                (
                    isinstance(lv, Value) and
                    lv.rep is Rep.REF and
                    not isinstance(lv, VirtualTuple))
            )
        )

    def _no_keywords(self, instr: DecodedInstr) -> bool:
        """
        `f(*args, **kwargs)` where `kwargs` holds nothing (docs/86): BUILD_MAP 0, the local, DICT_MERGE - a dict
        made and the local's keys copied into it, for CALL_FUNCTION_EX to take apart again. Where the local is
        an empty dict - no keyword was given: a wrapper's usual call - nothing is made: the three are a guard
        that it is, and the call's keywords are none at all, which is what an empty dict says to whatever is
        called. A local that does hold something leaves, and the interpreter makes the dict.
        """

        if not self._speculates or instr.oparg != 0:
            return False
        site = self._site(instr)
        if site is None or site[1] + 3 >= len(site[0].instrs):
            return False  # (not three more instructions of this block)
        load, merge, call = site[0].instrs[site[1] + 1:site[1] + 4]
        if (
            load.opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or
            (merge.opinfo.name, merge.oparg) != ('DICT_MERGE', 1) or
            call.opinfo.name != 'CALL_FUNCTION_EX'
        ):
            return False

        st = self._state
        state = self._frame_state(instr)  # (the interpreter's, should it take over: about to make the dict)
        if self._inline is not None:
            cur = st.locals[load.oparg]
            if isinstance(cur, BuildDict) and cur in self.fresh_varkw_dicts:
                # Unmutated spliced `**kwargs` `BuildDict` forwarded directly into `CALL_FUNCTION_EX`:
                # push a `VirtualDict` snapshot of its `(k, v)` pairs so `call_ex` can splice directly (or
                # materialize an exact fresh copy if the callee is not spliced).
                st.stack.append(Entry(self._emit(self._arena.alloc(VirtualDict, args=list(cur.args)))))
                self.take(load)
                self.take(merge)
                return True
            if not isinstance(cur, VirtualEmptyDict):
                return False
        else:
            if not (self._code.co_flags & _CO_VARKEYWORDS):
                return False
            varkw_idx = self._code.co_argcount + self._code.co_kwonlyargcount + bool(self._code.co_flags & _CO_VARARGS)
            if load.oparg != varkw_idx:
                return False
            seen_kw = self._profile.read(EmptyDicts, merge.offset)
            if seen_kw is not None and (seen_kw & 2):
                return False

        self._load_fast(load.oparg, borrow=True, instr=instr)
        entry = st.stack.pop()
        if entry.value.rep is not Rep.REF or entry.local is not None or isinstance(entry.value, VirtualTuple):
            return False
        if not isinstance(entry.value, VirtualEmptyDict):
            self._emit(self._arena.alloc(GuardEmptyDict, args=[entry.value], state=state))
        st.stack.append(Entry(self._emit(self._arena.alloc(Null))))
        self.take(load)
        self.take(merge)
        return True

    def _strs(self, left: Entry, right: Entry, state: FrameState) -> bool:
        """Hold two operands to being exactly strs - a guard for each not known to be one. False: not here."""

        return self._exact_pair(left, right, str, state)

    def _exact_pair(
            self,
            left: Entry,
            right: Entry,
            cls: type,
            state: FrameState,
            *,
            rhs_cls: type | None = None,
    ) -> bool:
        """Hold two REF operands to being exact instances of `cls` (and optional `rhs_cls`). False if unguardable."""

        r_cls = cls if rhs_cls is None else rhs_cls
        l_ver = _rt.type_version(cls)
        r_ver = l_ver if r_cls is cls else _rt.type_version(r_cls)
        if (
                not l_ver or
                not r_ver or
                any(
                    e.value.rep is not Rep.REF or
                    e.local is not None or
                    isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                    for e in (left, right)
                )
        ):
            return False

        for entry, want_cls, want_ver in (
                (left, cls, l_ver),
                (right, r_cls, r_ver),
        ):
            if self._type_of(entry) is not want_cls:
                self._guard_type(entry.value, want_cls, want_ver, state)

        return True

    def _instr(self, instr: DecodedInstr) -> None:
        st = self._state
        name = instr.opinfo.name
        arg = instr.oparg
        if self._null_done is not None:
            done, self._null_done = self._null_done, None
            if done != (self._code, instr.offset) or name != 'PUSH_NULL':
                raise HirUnsupportedError('fused', f'{name} at {instr.offset} follows a read that took its PUSH_NULL')
            return  # (the read before it pushed what it pushes)

        if (self._code, instr.offset) in self._taken:
            self._taken.discard((self._code, instr.offset))
            return  # (lifted with the instruction before it)

        if self._recorder is not None:
            self._recorder.before(instr)

        if self._inline is None and instr.offset in self._despecialized and name in _SPECULATED:
            # (a call so named is a call - no body spliced in, no builtin's answer found here - by its plan)
            if name == 'CALL' and self._calls.call(instr, speculate=False):
                return

            if name == 'CALL_KW' and self._calls.call_kw(instr):
                return

            self._as_itself(instr)

        elif self._inline is not None and instr.offset in self._callee_despecialized and name in _SPECULATED:
            # Propagate callee storm despecialization into spliced bodies: keep direct non-speculative calls when
            # possible, else abort splicing so the caller invokes the callee's own compiled code with Generic fallback.
            if name == 'CALL' and self._calls.call(instr, speculate=False):
                return

            if name == 'CALL_KW' and self._calls.call_kw(instr):
                return

            raise NotInlinedError('callee site despecialized')

        elif name == 'LOAD_FAST_BORROW':
            self._load_fast(arg, borrow=True, instr=instr)

        elif name == 'LOAD_FAST':
            self._load_fast(arg, borrow=False, instr=instr)

        elif name == 'LOAD_FAST_CHECK':
            self._load_fast_check(arg, instr)

        elif name == 'LOAD_FAST_BORROW_LOAD_FAST_BORROW':
            self._guard_cached_locals(instr, arg >> 4, arg & 15)
            self._load_fast(arg >> 4, borrow=True, instr=instr, guard=False)
            self._load_fast(arg & 15, borrow=True, instr=instr, guard=False)

        elif name == 'LOAD_FAST_LOAD_FAST':
            self._guard_cached_locals(instr, arg >> 4, arg & 15)
            self._load_fast(arg >> 4, borrow=False, instr=instr, guard=False)
            self._load_fast(arg & 15, borrow=False, instr=instr, guard=False)

        elif name == 'LOAD_FAST_AND_CLEAR' and self._load_fast_and_clear(arg, instr):
            pass

        elif name == 'DELETE_FAST' and self._delete_fast_in_body(arg, instr):
            pass

        elif (
                name == 'DICT_MERGE' and
                arg == 1 and
                len(st.stack) >= 2 and
                isinstance(st.stack[-1].value, VirtualEmptyDict)
        ):
            st.stack.pop()

        elif (
                name == 'DICT_MERGE' and
                arg == 1 and
                len(st.stack) >= 2 and
                st.stack[-2].owned and
                isinstance(st.stack[-2].value, BuildEmptyDict) and
                st.stack[-1].owned and
                isinstance(st.stack[-1].value, BuildDict) and
                (nxt_dm := self.next_in_block(instr)) is not None and
                nxt_dm.opinfo.name == 'CALL_FUNCTION_EX' and
                _build_dict_has_unique_str_keys(st.stack[-1].value)
        ):
            src_e = st.stack.pop()
            dst_e = st.stack.pop()
            self._emit(self._arena.alloc(Close, args=[dst_e.value]))
            st.stack.append(src_e)

        elif name == 'STORE_FAST':
            self._release(instr, [self._store_fast(arg, instr=instr)])

        elif name == 'STORE_FAST_STORE_FAST':
            i1, i2 = arg >> 4, arg & 15
            if (
                self._inline is None and
                (
                    (((st.needs_frame_guard_mask >> i1) & 1) and st.droppable(st.locals[i1])) or
                    (i2 != i1 and ((st.needs_frame_guard_mask >> i2) & 1) and st.droppable(st.locals[i2]))
                )
            ):
                self._flush_frame_guard(instr)

            self._release(
                instr,
                [self._store_fast(i1, instr=instr, guard=False),
                 self._store_fast(i2, instr=instr, guard=False)],
            )

        elif name == 'STORE_FAST_LOAD_FAST':
            dst_i, src_i = arg >> 4, arg & 15
            if (
                self._inline is None and
                (
                    (((st.needs_frame_guard_mask >> dst_i) & 1) and st.droppable(st.locals[dst_i])) or
                    (src_i != dst_i and ((st.needs_frame_guard_mask >> src_i) & 1))
                )
            ):
                self._flush_frame_guard(instr)

            old = self._store_fast(dst_i, instr=instr, guard=False)
            self._load_fast(src_i, borrow=False, instr=instr, guard=False)
            self._release(instr, [old])

        elif name == 'LOAD_CONST':
            obj = self._code.co_consts[arg]
            st.stack.append(Entry(self._emit(self._arena.alloc(Const, obj=obj, type=type(obj)))))

        elif name == 'LOAD_SMALL_INT':
            st.stack.append(Entry(self._emit(self._arena.alloc(Const, obj=arg, type=int))))

        elif name == 'LOAD_COMMON_CONSTANT':
            obj = _COMMON_CONSTANTS[arg]
            st.stack.append(Entry(self._emit(self._arena.alloc(Const, obj=obj, type=type(obj)))))

        elif name == 'PUSH_NULL':
            st.stack.append(Entry(self._emit(self._arena.alloc(Null))))

        elif name == 'BUILD_MAP' and self._no_keywords(instr):
            pass

        elif name == 'COPY_FREE_VARS':
            if self._inline is None and arg > 0:
                self._emit(self._arena.alloc(CopyFreeVars, count=arg, base=self._nlocalsplus - arg))

        elif name == 'BUILD_TUPLE' and self._builtins.classes_asked_about(instr):
            pass

        elif (
                name in ('BUILD_TUPLE', 'BUILD_LIST', 'BUILD_SET', 'BUILD_MAP', 'BUILD_STRING', 'BUILD_SLICE') and
                self._build_container(instr)
        ):
            pass

        elif name == 'UNPACK_SEQUENCE' and self._builtins.unpack_sequence(instr):
            pass

        elif name == 'LIST_APPEND' and self._builtins.list_append(instr):
            pass

        elif name == 'LIST_EXTEND' and self._builtins.list_extend(instr):
            pass

        elif name in ('POP_TOP', 'END_FOR'):
            self._pop_top(instr)

        elif name == 'POP_ITER':
            # 3.15 POP_ITER (iter, index_or_null -- ): index_or_null is a tagged int or NULL (no refcount).
            st.stack.pop()
            self._pop_top(instr)

        elif name == 'COPY':
            entry = st.stack[-arg]
            nxt = self.next_in_block(instr)
            value_only = (
                nxt is not None and nxt.opinfo.name == 'COMPARE_OP' and (nxt.oparg >> 5) in _COMPARE
            )
            if entry.value.rep is Rep.BOOL or (entry.value.rep in NUMBERS and entry.local is None and value_only):
                st.stack.append(Entry(entry.value))
            else:
                # a second reference to one object: a number is made its object first
                st.stack[-arg] = entry = self._boxed(entry)
                st.stack.append(Entry(self._owned(Entry(entry.value, owned=False)), owned=True))

        elif name == 'SWAP':
            st.stack[-1], st.stack[-arg] = st.stack[-arg], st.stack[-1]

        elif name == 'LOAD_SUPER_ATTR' and self._attributes.load_super(instr):
            pass

        elif name == 'LOAD_SPECIAL' and self._attributes.load_special(instr):
            pass

        elif name == 'LOAD_ATTR' and (self._attributes.own_value(instr) or self._attributes.load(instr)):
            pass

        elif name == 'STORE_ATTR' and self._attributes.store(instr):
            pass

        elif name == 'DELETE_ATTR' and self._attributes.delete(instr):
            pass

        elif name == 'STORE_SUBSCR' and self._builtins.store_subscript(instr):
            pass

        elif name == 'LOAD_DEREF' and self._load_deref(instr):
            pass

        elif name == 'STORE_DEREF' and self._store_deref(instr):
            pass

        elif name == 'LOAD_GLOBAL' and self._load_global(instr):
            pass

        elif name == 'LOAD_GLOBAL' and self._body_global(instr):
            pass

        elif name == 'CALL' and self._calls.builtin(instr):
            pass

        elif name == 'CALL' and self._call(instr):
            pass

        elif name == 'CALL' and self._call_polymorphic(instr):
            pass

        elif name == 'CALL' and self._calls.call(instr):
            pass

        elif name == 'CALL_KW' and (
                self._call_kw(instr) or self._call_polymorphic(instr, kw=True) or self._calls.call_kw(instr)
        ):
            pass

        elif name == 'CALL_FUNCTION_EX' and self._call_ex(instr):
            pass

        elif name == 'BINARY_OP':
            self._binary_op(instr)

        elif name == 'BINARY_SLICE' and self._binary_slice(instr):
            pass

        elif name == 'STORE_SLICE' and self._store_slice(instr):
            pass

        elif name == 'COMPARE_OP':
            self._compare_op(instr)

        elif name == 'CONTAINS_OP' and self._builtins.contains(instr):
            pass

        elif name == 'GET_ITER':
            if not self._builtins.get_iter(instr):
                self._as_itself(instr)

        elif name == 'END_SEND' and self._end_send(instr):
            pass

        elif name == 'SET_FUNCTION_ATTRIBUTE' and self._set_func_attr(instr):
            pass

        elif name == 'MAKE_FUNCTION':
            code_top = st.stack[-1].value if st.stack else None
            self._as_itself(instr)
            if (
                    self._inline is None and
                    isinstance(code_top, Const) and
                    type(code_top.obj) is types.CodeType and
                    st.stack
            ):
                fn_val = st.stack[-1].value
                co = code_top.obj
                if self._inliner.plain(co):
                    self._local_funcs[fn_val] = (co, None)

                elif (
                        (co.co_flags & 0x2AF) == 0x23 and  # CO_OPTIMIZED | CO_NEWLOCALS | CO_GENERATOR
                        co.co_argcount == 1 and
                        co.co_kwonlyargcount == 0 and
                        not has_cellvars(co) and
                        len(code_bytes(co)) >= 4
                ):
                    self._local_genexprs[fn_val] = (co, None)

        elif name == 'TO_BOOL' and (self._to_bool(instr) or self._builtins.truth(instr)):
            pass

        elif name == 'IS_OP' and self._is_op(instr):
            pass

        elif name == 'UNARY_NOT' and st.stack[-1].value.rep is Rep.BOOL:
            top_v = st.stack[-1].value
            if isinstance(top_v, ConstBool):
                st.stack[-1] = Entry(self._emit(self._arena.alloc(ConstBool, value=not top_v.value)))
            else:
                st.stack[-1] = Entry(self._emit(self._arena.alloc(BoolNot, args=[top_v])))

        elif name == 'UNARY_NEGATIVE' and self._unary_negative(instr):
            pass

        elif name == 'UNARY_INVERT' and self._unary_invert(instr):
            pass

        elif name == 'FORMAT_SIMPLE' and (self._format_str_noop(instr) or self._format_int(instr)):
            pass

        elif name == 'CONVERT_VALUE' and arg == 1 and (self._format_str_noop(instr) or self._format_int(instr)):
            pass

        elif name == 'CALL_INTRINSIC_1' and arg == _LIST_TO_TUPLE and self._list_to_tuple(instr):
            pass

        else:
            self._as_itself(instr)

    def _list_to_tuple(self, instr: DecodedInstr) -> bool:
        """CALL_INTRINSIC_1 6 (INTRINSIC_LIST_TO_TUPLE): exact `list` -> `ListToTuple`."""

        st = self._state
        if self._observed or not st.stack:
            return False
        top = st.stack[-1]
        v = top.value
        if (
                v.rep is not Rep.REF or top.local is not None or
                isinstance(v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False
        state = self._frame_state(instr)
        if self._type_of(top) is not list:
            ver = _rt.type_version(list)
            if not ver:
                return False
            self._guard_type(v, list, ver, state)
        res = self._emit(self._arena.alloc(ListToTuple, args=[v], state=state))
        st.stack.pop()
        st.stack.append(Entry(res, owned=True))
        if top.owned:
            self._release(instr, [v])
        return True

    def _unary_negative(self, instr: DecodedInstr) -> bool:
        st = self._state
        top = st.stack[-1]
        profiled = self._profile.operand_types(instr.offset) or (None,)
        lt = self._guess(top, profiled[0])
        state = self._frame_state(instr)
        if lt is int:
            force_big = instr.offset in self._big_ints or self._profile.operand_big_int(instr.offset)
            if not force_big and not self._is_big_int_val(top.value) and self._is_compact_entry(top, st):
                zero = self._emit(self._arena.alloc(ConstInt, value=0))
                res = self._emit(self._arena.alloc(
                    IntBinary, op='sub', args=[zero, self._int_of(top, state)], state=state,
                ))
                st.stack.pop()
                self._release_number(top)
                st.stack.append(Entry(res))
                return True

            if not isinstance(top.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
                tb = self._boxed(top)
                res_u = self._emit(self._arena.alloc(IntUnary, op='neg', args=[tb.value], state=state))
                st.stack.pop()
                self._release_number(tb)
                st.stack.append(Entry(res_u, owned=True))
                return True

        if lt is float:
            res_f = self._emit(self._arena.alloc(FloatNeg, args=[self._float_of(top, lt, state)]))
            st.stack.pop()
            self._release_number(top)
            st.stack.append(Entry(res_f))
            return True

        return False

    def _unary_invert(self, instr: DecodedInstr) -> bool:
        st = self._state
        top = st.stack[-1]
        profiled = self._profile.operand_types(instr.offset) or (None,)
        lt = self._guess(top, profiled[0])
        if lt is not int:
            return False
        state = self._frame_state(instr)
        force_big = instr.offset in self._big_ints or self._profile.operand_big_int(instr.offset)
        if not force_big and not self._is_big_int_val(top.value):
            neg1 = self._emit(self._arena.alloc(ConstInt, value=-1))
            res = self._emit(self._arena.alloc(IntBinary, op='xor', args=[self._int_of(top, state), neg1], state=state))
            st.stack.pop()
            self._release_number(top)
            st.stack.append(Entry(res))
            return True

        if not isinstance(top.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            tb = self._boxed(top)
            res_u = self._emit(self._arena.alloc(IntUnary, op='invert', args=[tb.value], state=state))
            st.stack.pop()
            self._release_number(tb)
            st.stack.append(Entry(res_u, owned=True))
            return True

        return False

    def _end_send(self, instr: DecodedInstr) -> bool:
        """END_SEND (receiver, index_or_null, value -- value): close the finished sub-iterator and keep value on top."""

        st = self._state
        if len(st.stack) < 3:
            return False
        recv = st.stack[-3]
        if recv.value.rep is not Rep.REF or recv.local is not None:
            return False
        val = st.stack.pop()
        st.stack.pop()
        st.stack.pop()
        st.stack.append(val)
        if recv.owned:
            self._release(instr, [recv.value])
        return True

    def _set_func_attr(self, instr: DecodedInstr) -> bool:
        """SET_FUNCTION_ATTRIBUTE (attr, func -- func): pure C install of closure/defaults/kwdefaults/annotations."""

        st = self._state
        if len(st.stack) < 2:
            return False
        func = st.stack[-1]
        if func.value.rep is not Rep.REF or func.local is not None:
            return False
        orig_attr = st.stack[-2].value
        attr = self._boxed(st.stack[-2])
        self._emit(self._arena.alloc(SetFuncAttr, args=[func.value, attr.value], oparg=instr.oparg, owned=attr.owned))
        if func.value in self._local_funcs:
            if instr.oparg == 8 and isinstance(orig_attr, (VirtualTuple, BuildTuple)):
                self._local_funcs[func.value] = (self._local_funcs[func.value][0], tuple(orig_attr.args))
            else:
                del self._local_funcs[func.value]

        if func.value in self._local_genexprs:
            if instr.oparg == 8 and isinstance(orig_attr, (VirtualTuple, BuildTuple)):
                self._local_genexprs[func.value] = (self._local_genexprs[func.value][0], tuple(orig_attr.args))
            else:
                del self._local_genexprs[func.value]

        del st.stack[-2:]
        st.stack.append(func)
        return True

    def _format_str_noop(self, instr: DecodedInstr) -> bool:
        """FORMAT_SIMPLE / CONVERT_VALUE 1 (`!s`) on an exact `str` is a pure identity no-op."""

        st = self._state
        top = st.stack[-1]
        v = top.value
        if v.rep is not Rep.REF or top.local is not None or isinstance(
                v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False

        if self.known_type(v) is str:
            return True
        seen = self._profile.operand_types(instr.offset)
        if seen and seen[0] is str and (version := _rt.type_version(str)):
            self._guard_type(v, str, version, self._frame_state(instr))
            return True

        return False

    def _format_int(self, instr: DecodedInstr) -> bool:
        """FORMAT_SIMPLE / CONVERT_VALUE 1 (`!s`) on an exact `int` -> pure `IntToStr` (no frame sync, frameless)."""

        st = self._state
        top = st.stack[-1]
        v = top.value
        if v.rep is Rep.INT:
            res = self._emit(self._arena.alloc(IntToStr, args=[v]))
            st.stack.pop()
            self._release_number(top)
            st.stack.append(Entry(res, owned=True))
            return True

        if v.rep is not Rep.REF or top.local is not None or isinstance(
                v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False

        if self.known_type(v) is not int:
            seen = self._profile.operand_types(instr.offset)
            if not (seen and seen[0] is int and (version := _rt.type_version(int))):
                return False
            self._guard_type(v, int, version, self._frame_state(instr))

        res = self._emit(self._arena.alloc(IntToStr, args=[v]))
        st.stack[-1] = Entry(res, owned=True)
        if top.owned:
            self._release(instr, [v])
        return True

    def _build_container(self, instr: DecodedInstr) -> bool:
        st = self._state
        opname = instr.opinfo.name
        n = instr.oparg

        if opname == 'BUILD_STRING' and 2 <= n <= 16 and len(st.stack) >= n:
            pieces = st.stack[len(st.stack) - n:]
            if all(
                    e.value.rep is Rep.REF and
                    e.local is None and
                    not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                    self.known_type(e.value) is str
                    for e in pieces
            ):
                del st.stack[len(st.stack) - n:]
                res = self._emit(self._arena.alloc(StrConcat, args=[e.value for e in pieces], type=str))
                st.stack.append(Entry(res, owned=True))
                self._release(instr, [e.value for e in pieces if e.owned])
                return True

        if (
                opname in ('BUILD_LIST', 'BUILD_MAP') and
                n == 0 and
                len(st.stack) >= 1 and
                not self._observed and
                self._speculates and
                self._recorder is None and
                (
                    instr.offset not in self._callee_despecialized
                    if self._inline is not None else
                    instr.offset not in self._despecialized
                )
        ):
            nxt = self.next_in_block(instr)
            if (
                    nxt is not None and
                    nxt.opinfo.name == 'COMPARE_OP' and
                    (cmp_cond := _COMPARE.get(nxt.oparg >> 5)) in ('eq', 'ne') and
                    (
                        nxt.offset not in self._callee_despecialized
                        if self._inline is not None else
                        nxt.offset not in self._despecialized
                    )
            ):
                lhs = st.stack[-1]
                if (
                        lhs.value.rep is Rep.REF and
                        lhs.local is None and
                        not isinstance(lhs.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                ):
                    prof_cmp = self._profile.operand_types(nxt.offset) or (None, None)
                    lhs_t = self._guess(lhs, prof_cmp[0])
                    if lhs_t is None or self._is_poly_eq_safe_cls(lhs_t):
                        state = self._frame_state(instr)
                        res = self._emit(self._arena.alloc(
                            PolyEq,
                            mode='empty_list' if opname == 'BUILD_LIST' else 'empty_dict',
                            negate=cmp_cond == 'ne',
                            args=[lhs.value],
                            state=state,
                        ))
                        st.stack[-1] = Entry(res)
                        if lhs.owned:
                            self._release(nxt, [lhs.value])
                        self.take(nxt)
                        return True

        if opname == 'BUILD_TUPLE' and n == 0:
            st.stack.append(Entry(self._emit(self._arena.alloc(Const, obj=(), type=tuple))))
            return True

        if opname == 'BUILD_MAP' and n == 0:
            st.stack.append(Entry(self._emit(self._arena.alloc(BuildEmptyDict)), owned=True))
            return True

        if opname == 'BUILD_MAP' and 1 <= n <= 8 and len(st.stack) >= 2 * n:
            raw_kv = st.stack[len(st.stack) - 2 * n:]
            pure_keys = True
            for ki in range(n):
                ke = raw_kv[2 * ki]
                kt = self._type_of(ke)
                if kt not in (str, int, bytes, bool, type(None)):
                    pure_keys = False
                    break
            if pure_keys:
                taken_kv = [self._boxed(e) for e in raw_kv]
                del st.stack[len(st.stack) - 2 * n:]
                made_bd = self._emit(self._arena.alloc(
                    BuildDict,
                    args=[e.value for e in taken_kv],
                    owned=tuple(e.owned for e in taken_kv),
                ))
                st.stack.append(Entry(made_bd, owned=True))
                return True

        if (
                opname == 'BUILD_TUPLE' and
                1 <= n <= 8 and
                len(st.stack) >= n and
                not self._observed and
                self._recorder is None
        ):
            nxt = self.next_in_block(instr)
            if (
                nxt is not None and
                (
                    (nxt.opinfo.name == 'BINARY_OP' and nxt.oparg == SUBSCR) or
                    nxt.opinfo.name == 'STORE_SUBSCR' or
                    (nxt.opinfo.name == 'UNPACK_SEQUENCE' and nxt.oparg == n)
                )
            ):
                elems = st.stack[len(st.stack) - n:]
                if all(
                        not e.owned and
                        not isinstance(e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                        for e in elems
                ):
                    del st.stack[len(st.stack) - n:]
                    st.stack.append(Entry(self._emit(self._arena.alloc(VirtualTuple, args=[e.value for e in elems]))))
                    return True

        if (
                opname == 'BUILD_SLICE' and
                n == 3 and
                len(st.stack) >= 4 and
                not self._observed and
                self._inline is None and
                self._recorder is None and
                instr.offset not in self._despecialized
        ):
            nxt = self.next_in_block(instr)
            if (
                    nxt is not None and
                    nxt.opinfo.name == 'BINARY_OP' and
                    nxt.oparg == SUBSCR and
                    nxt.offset not in self._despecialized
            ):
                container, start, stop, step = st.stack[-4], st.stack[-3], st.stack[-2], st.stack[-1]
                if (
                        container.value.rep is Rep.REF and
                        container.local is None and
                        not isinstance(container.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                ):
                    prof_sub = self._profile.operand_types(nxt.offset) or (None, None)
                    c_cls = self._guess(container, prof_sub[0])
                    start_none = isinstance(start.value, Const) and start.value.obj is None
                    stop_none = isinstance(stop.value, Const) and stop.value.obj is None
                    st_t = None if start_none else self._guess(start, None)
                    sp_t = None if stop_none else self._guess(stop, None)
                    step_t = self._guess(step, None)
                    if (
                            c_cls is list and
                            (start_none or st_t in (None, int)) and
                            (stop_none or sp_t in (None, int)) and
                            step_t in (None, int)
                    ):
                        ver = _rt.type_version(list)
                        if ver:
                            state = self._frame_state(instr)
                            if self._type_of(container) is not list:
                                self._guard_type(container.value, list, ver, state)
                            start_v = self._emit(self._arena.alloc(
                                ConstInt, value=0,
                            )) if start_none else self._int_of(start, state)
                            stop_v = self._emit(self._arena.alloc(
                                ConstInt, value=0,
                            )) if stop_none else self._int_of(stop, state)
                            step_v = self._int_of(step, state)
                            none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
                            res = self._emit(self._arena.alloc(
                                ListSliceStep,
                                args=[container.value, start_v, stop_v, step_v],
                                none_mask=none_mask,
                                state=state,
                            ))
                            del st.stack[-4:]
                            st.stack.append(Entry(res, owned=True))
                            if container.owned:
                                self._release(nxt, [container.value])
                            if not start_none:
                                self._release_number(start)
                            if not stop_none:
                                self._release_number(stop)
                            self._release_number(step)
                            self._taken.add((self._code, nxt.offset))
                            return True

        if opname in ('BUILD_TUPLE', 'BUILD_LIST') and n <= 8 and len(st.stack) >= n:
            want_bl_state = False
            if opname == 'BUILD_LIST' and not self._observed and self._inline is None:
                site = self._site(instr)
                if site is not None and any(
                        bi.opinfo.name == 'CALL_INTRINSIC_1' and bi.oparg == _LIST_TO_TUPLE
                        for bi in site[0].instrs[site[1] + 1:]
                ):
                    want_bl_state = True

            if n == 0:
                bl_state = self._frame_state(instr) if want_bl_state else None
                made = self._emit(self._arena.alloc(BuildList, args=[], owned=(), state=bl_state))
                st.stack.append(Entry(made, owned=True))
                return True

            taken = [self._boxed(e) for e in st.stack[len(st.stack) - n:]]
            st.stack[len(st.stack) - n:] = taken
            bl_state = self._frame_state(instr) if want_bl_state else None
            del st.stack[len(st.stack) - n:]
            op_cls = BuildTuple if opname == 'BUILD_TUPLE' else BuildList
            made = self._emit(op_cls(
                args=[e.value for e in taken],
                owned=tuple(e.owned for e in taken),
                state=bl_state,
            ))
            st.stack.append(Entry(made, owned=True))
            return True

        if self._inline is None or not self.can_call_out(instr):
            return False
        shape = next((i for i in instr.opinfo.recipe if isinstance(i, BuildContainer)), None)
        if shape is None:
            return False
        n_in = instr.opinfo.pops(instr.oparg)
        if len(st.stack) < n_in:
            return False
        self.call_out()
        taken = st.stack[len(st.stack) - n_in:]
        then = self._after(instr)
        made = self._emit(self._arena.alloc(
            MakeContainer,
            args=[e.value for e in taken],
            instr=instr,
            shim=shape.shim,
            state=self._frame_state(instr, next_instr=then),
        ))
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(made, owned=True))
        self._release(instr, [e.value for e in taken if e.owned and e.value.rep is Rep.REF])
        self.ran_python(then)
        return True

    def _is_op(self, instr: DecodedInstr) -> bool:
        """IS_OP of two references: which objects they are, compared; then each given up as the instruction does."""

        st = self._state
        left, right = st.stack[-2], st.stack[-1]

        # Machine scalars (`Rep.INT` / `Rep.FLOAT` / `Rep.BOOL`) have exact immutable types (`int` / `float` / `bool`):
        # when the other operand has a provably disjoint type (e.g. a sentinel `Const(object())` or `None` in
        # `if x is _MISSING:`), fold straight to `ConstBool` without boxing or falling back to `Leaf IS_OP`.
        def _is_exact_type(entry: Entry) -> type | None:
            v = entry.value
            if v.rep is Rep.INT:
                return int

            if v.rep is Rep.FLOAT:
                return float

            if v.rep is Rep.BOOL:
                return bool

            if isinstance(v, VirtualTuple):
                return tuple

            if isinstance(v, VirtualEmptyDict):
                return dict

            return self.known_type(v)

        lt_pre = _is_exact_type(left)
        rt_pre = _is_exact_type(right)
        pre_disjoint = (
            (lt_pre is not None and rt_pre is not None and lt_pre is not rt_pre) or
            (
                (lt_pre in IMMUTABLE_TYPES or lt_pre is object) and
                isinstance(right.value, Const) and
                type(right.value.obj) is not lt_pre
            ) or
            (
                (rt_pre in IMMUTABLE_TYPES or rt_pre is object) and
                isinstance(left.value, Const) and
                type(left.value.obj) is not rt_pre
            )
        )
        if pre_disjoint and (
                left.value.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL) or
                right.value.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL)
        ):
            # Only short-circuit before boxing if neither side is a virtual container holding un-released refs.
            if (
                    not isinstance(left.value, (VirtualTuple, VirtualEmptyDict)) and
                    not isinstance(right.value, (VirtualTuple, VirtualEmptyDict))
            ):
                del st.stack[-2:]
                flag = self._emit(self._arena.alloc(ConstBool, value=bool(instr.oparg & 1)))
                st.stack.append(Entry(flag))
                rels = [
                    entry.value
                    for entry in (left, right)
                    if entry.owned and entry.value.rep is Rep.REF
                ]
                if rels:
                    self._release(instr, rels)
                return True

        if left.value.rep is Rep.BOOL or isinstance(left.value, (VirtualTuple, VirtualEmptyDict)):
            left = self._boxed(left)

        if right.value.rep is Rep.BOOL or isinstance(right.value, (VirtualTuple, VirtualEmptyDict)):
            right = self._boxed(right)

        if left.value.rep is not Rep.REF or right.value.rep is not Rep.REF:
            return False  # (a machine number has no object to be the same as another: the instruction makes one)

        del st.stack[-2:]
        lt = self.known_type(left.value)
        rt = self.known_type(right.value)
        disjoint = (
            (lt is not None and rt is not None and lt is not rt) or
            (
                (lt in IMMUTABLE_TYPES or lt is object) and
                isinstance(right.value, Const) and
                type(right.value.obj) is not lt
            ) or
            (
                (rt in IMMUTABLE_TYPES or rt is object) and
                isinstance(left.value, Const) and
                type(left.value.obj) is not rt
            ) or
            (
                lt is not None and
                isinstance(right.value, Const) and
                type(right.value.obj) is object and
                lt is not object
            ) or
            (
                rt is not None and
                isinstance(left.value, Const) and
                type(left.value.obj) is object and
                rt is not object
            )
        )
        if isinstance(left.value, Const) and isinstance(right.value, Const):
            flag = self._emit(self._arena.alloc(
                ConstBool, value=(left.value.obj is right.value.obj) ^ bool(instr.oparg & 1),
            ))

        elif disjoint:
            flag = self._emit(self._arena.alloc(ConstBool, value=bool(instr.oparg & 1)))

        else:
            flag = self._emit(self._arena.alloc(IsSame, args=[left.value, right.value]))
            if instr.oparg & 1:
                flag = self._emit(self._arena.alloc(BoolNot, args=[flag]))

        st.stack.append(Entry(flag))
        self._release(instr, [entry.value for entry in (left, right) if entry.owned])
        return True

    def _to_bool(self, instr: DecodedInstr) -> bool:
        """TO_BOOL of what is a bool already (TO_BOOL_BOOL): known to be one, or seen to be and asked."""

        st = self._state
        top = st.stack[-1]
        if isinstance(top.value, Const) and type(top.value.obj) is bool:
            st.stack[-1] = Entry(self._emit(self._arena.alloc(ConstBool, value=top.value.obj)))
            return True

        if self._type_of(top) is bool:
            return True
        if is_truthy_or_none(top.value):
            flag = self._emit(self._arena.alloc(
                BoolNot, args=[self._emit(self._arena.alloc(IsNone, args=[top.value]))],
            ))
            st.stack[-1] = Entry(flag)
            if top.owned:
                self._release(instr, [top.value])
            return True
        seen = self._profile.operand_types(instr.offset)
        if not seen or seen[0] is not bool or top.value.rep is not Rep.REF or top.local is not None:
            return False
        flag = self._emit(self._arena.alloc(BoolOf, args=[top.value], state=self._frame_state(instr)))
        st.stack[-1] = Entry(flag)  # (True and False are nobody's to count: the reference is simply dropped)
        return True

    # objects

    def _guard_type(self, v: Value, cls: type, version: int, state: FrameState) -> None:
        st = self._state
        if st.types.get(v) == TypeFact(cls, version):
            return
        self._emit(self._arena.alloc(GuardType, args=[v], cls=cls, version=version, state=state))
        st.types[v] = TypeFact(cls, version)
        if v not in self._hint_types:
            self._hint_types[v] = cls
        elif self._hint_types[v] is not cls:
            self._hint_types[v] = None
        self._graph.pins.append(cls)

    def _load_deref(self, instr: DecodedInstr) -> bool:
        """
        LOAD_DEREF: what the cell in the local's slot holds, a new reference taken as an instance value's is - the
        value read, counted, and seen to be the cell's still. An empty cell is the interpreter's to say so.
        """

        if self._inline is not None:
            return self._load_free(instr, self._inline)
        cell = self._emit(self._arena.alloc(
            LoadLocal, index=instr.oparg,
        ))  # (the cell itself: its slot holds it for the frame's life)
        value = self._emit(self._arena.alloc(
            LoadField,
            args=[cell], offset=_CELL_REF, valid_offset=0, state=self._frame_state(instr)))
        self._state.stack.append(Entry(value, owned=True))
        return True

    def _store_deref(self, instr: DecodedInstr) -> bool:
        """STORE_DEREF: atomically swap the cell's `ob_ref` slot and release the overwritten value."""

        if self._inline is not None or self._observed:
            return False
        ver = _rt.type_version(types.CellType)
        if not ver:
            return False
        st = self._state
        val = st.stack[-1]
        if val.local is not None or val.value.rep is not Rep.REF or isinstance(
                val.value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-1] = val = self.as_object(val)

        state = self._frame_state(instr)
        cell = self._emit(self._arena.alloc(LoadLocal, index=instr.oparg))
        was = self._emit(self._arena.alloc(
            StoreField,
            args=[cell, val.value],
            instr=instr,
            version=ver,
            offset=_CELL_REF,
            attr='',
            slot=True,
            keeps=True,
            owned=val.owned,
            rep=Rep.REF,
            state=state,
        ))
        st.stack.pop()
        self._release(instr, [was])
        return True

    def _load_free(self, instr: DecodedInstr, body: Inline) -> bool:
        """
        LOAD_DEREF in the body of a closure spliced in (docs/87). The body has no frame for its cells to be in, and
        needs none: the function it is of is known as an object - that is what was spliced - and a function's cells
        are its own for good. So the cell is a constant of this code's. What it holds is read as the top-level form
        reads it; or, where that is a definition - a function, a class, a module: what a closure mostly closes
        over to call - it is taken to stay that, behind a guard that compares the cell's word, and is a constant
        too: something a call can know.
        """

        code = self._code
        at = instr.oparg - (code.co_nlocals + len(code_cellvars(code)))
        if body.local_cells is not None:
            if not 0 <= at < len(body.local_cells):
                return False
            cell_val = body.local_cells[at]
            value = self._emit(self._arena.alloc(
                LoadField,
                args=[cell_val], offset=_CELL_REF, valid_offset=0, state=self._frame_state(instr)))
            self._state.stack.append(Entry(value, owned=True))
            return True

        if body.func is None:
            return False
        closure = body.func.__closure__
        if closure is None or not 0 <= at < len(closure):
            return False
        cell = closure[at]
        self._graph.pins.append(cell)
        state = self._frame_state(instr)
        try:
            held = cell.cell_contents
        except ValueError:
            return False  # (empty: the interpreter's to say so)

        if is_definition(held) or held is _HAS_DEFAULT_FACTORY:
            self._emit(self._arena.alloc(GuardCell, cell=cell, obj=held, state=state))
            self._graph.pins.append(held)
            self._state.stack.append(Entry(self._emit(self._arena.alloc(Const, obj=held, type=fixed_type(held)))))
            return True

        where = self._emit(self._arena.alloc(Const, obj=cell))
        value = self._emit(self._arena.alloc(LoadField, args=[where], offset=_CELL_REF, valid_offset=0, state=state))
        self._state.stack.append(Entry(value, owned=True))
        return True

    def _load_global(self, instr: DecodedInstr) -> bool:
        """
        LOAD_GLOBAL of a name that is, as the compile finds it, a plain function a call might splice: the load as
        ever (through its cell), then a guard that what was loaded is that function - after which the stack holds
        the function itself, as a constant, for the CALL to recognize.
        """

        if self._inline is not None or self._dicts is None:
            return False
        name = self._code.co_names[instr.oparg >> 1]
        globals_, builtins_ = self._dicts
        in_globals = name in globals_
        found = globals_[name] if in_globals else builtins_.get(name)
        if type(found) is types.LazyImportType:
            return False
        const_range = (
            type(found) is range and
            (nxt_g := self.next_in_block(instr)) is not None and
            nxt_g.opinfo.name == 'GET_ITER' and
            found.step != 0 and
            -_COMPACT_LIMIT < found.start < _COMPACT_LIMIT and
            -_COMPACT_LIMIT < found.stop < _COMPACT_LIMIT and
            -_COMPACT_LIMIT < found.step < _COMPACT_LIMIT
        )
        const_ascii_frozenset = (
            type(found) is frozenset and
            len(found) <= 128 and
            all(type(c) is str and len(c) == 1 and ord(c) < 128 for c in found)
        )
        const_struct = type(found) is struct.Struct
        if (
                self._watched and
                (is_definition(found) or const_range or const_ascii_frozenset or const_struct) and
                type(globals_) is dict and
                type(builtins_) is dict and
                _rt.global_watch_available()
        ):
            # A definition, in code compiled for these dicts: no instruction run on the frame at all. The guard
            # asks the name's watched cell whether it is still this object - a load and a comparison - and leaves
            # to the interpreter, which reads the name itself, where it is not. Only for definitions: a global the
            # program keeps assigning would leave every time (and the generic read below serves it).
            st = self._state
            self._emit(self._arena.alloc(
                GuardGlobal,
                global_name=name,
                obj=found,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=self._frame_state(instr),
            ))
            self._graph.pins.append(found)
            st.stack.append(Entry(self._emit(self._arena.alloc(Const, obj=found, type=fixed_type(found)))))
            if instr.oparg & 1:
                st.stack.append(Entry(self._emit(self._arena.alloc(Null))))
            return True

        if (
                self._watched and
                (name in globals_ or name in builtins_) and
                type(globals_) is dict and
                type(builtins_) is dict and
                _rt.global_watch_available()
        ):
            # Any other global, in code compiled for these dicts: whatever it is now, read from the name's watched
            # cell - no instruction run on the frame, and no wager on which object it is.
            st = self._state
            value = self._emit(self._arena.alloc(
                ReadGlobal,
                global_name=name,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=self._frame_state(instr),
            ))
            st.stack.append(Entry(value, owned=True))
            if instr.oparg & 1:
                st.stack.append(Entry(self._emit(self._arena.alloc(Null))))
            return True

        if type(found) is not types.FunctionType or not Inliner.plain(found.__code__):
            return False
        self._as_itself(instr)
        st = self._state
        with_null = instr.oparg & 1
        at = len(st.stack) - 1 - with_null
        loaded = st.stack[at].value
        self._emit(self._arena.alloc(GuardIs, args=[loaded], obj=found, state=self._frame_state(self._after(instr))))
        self._graph.pins.append(found)
        self._emit(self._arena.alloc(
            Close, args=[loaded],
        ))  # (the function is kept alive by this code: nothing is freed)
        st.stack[at] = Entry(self._emit(self._arena.alloc(Const, obj=found, type=type(found))))
        if with_null:
            st.stack[at + 1] = Entry(self._emit(self._arena.alloc(Null)))
        return True

    def _body_global(self, instr: DecodedInstr) -> bool:
        """
        LOAD_GLOBAL in a body spliced in (docs/76): the function is known, so its globals and builtins are - the
        name is looked up now, a guard asks each time that it is still that object, and the stack holds the object
        as a constant (kept alive by this code). So a body that reads a module's constant, or calls a function of
        its module - whose body may then be spliced in turn - is one that can be spliced.
        """

        ctx = self._inline
        if ctx is None or not _rt.global_watch_available():
            return False
        func = ctx.func
        if func is not None:
            globals_ = func.__globals__
            builtins_ = func.__builtins__  # type: ignore[attr-defined,unused-ignore]

        elif self._dicts is not None:
            globals_, builtins_ = self._dicts

        else:
            return False

        if type(globals_) is not dict or type(builtins_) is not dict:
            return False
        name = self._code.co_names[instr.oparg >> 1]
        if name in globals_:
            found = globals_[name]

        elif name in builtins_:
            found = builtins_[name]

        else:
            return False

        if type(found) is types.LazyImportType:
            return False

        st = self._state
        self._emit(self._arena.alloc(
            GuardGlobal,
            global_name=name,
            obj=found,
            globals=globals_,
            builtins=builtins_,
            state=self._frame_state(instr),
        ))
        self._graph.pins.append(found)
        if func is not None:
            self._graph.pins.append(func)
        st.stack.append(Entry(self._emit(self._arena.alloc(Const, obj=found, type=fixed_type(found)))))
        if instr.oparg & 1:
            st.stack.append(Entry(self._emit(self._arena.alloc(Null))))
        return True

    # inlining / call dispatch (delegated to Inliner in inlining.py)

    def _call(self, instr: DecodedInstr) -> bool:
        return self._inliner.call(instr)

    def _call_kw(self, instr: DecodedInstr) -> bool:
        return self._inliner.call_kw(instr)

    def _call_ex(self, instr: DecodedInstr) -> bool:
        return self._inliner.call_ex(instr)

    def _call_polymorphic(self, instr: DecodedInstr, *, kw: bool = False) -> bool:
        return self._inliner.call_polymorphic(instr, kw=kw)

    def split_polymorphic(
            self,
            arms: ta.Sequence[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]],
            *,
            join_note: str = 'poly join',
    ) -> bool:
        return self._inliner.split_polymorphic(arms, join_note=join_note)

    def splice(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            guard_is: tuple[Value, object] | None = None,
            forbid_not_implemented: bool = False,
            require_nonneg_int: bool = False,
    ) -> bool:
        return self._inliner.splice(
            instr,
            func,
            nparams,
            window,
            swap_pair=swap_pair,
            rotate_setitem=rotate_setitem,
            discard_result=discard_result,
            guard_self=guard_self,
            guard_other=guard_other,
            guard_prop=guard_prop,
            guard_is=guard_is,
            forbid_not_implemented=forbid_not_implemented,
            require_nonneg_int=require_nonneg_int,
        )

    def _splice_function(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            bound_self: object = NO_BOUND_SELF,
            bound_self_val: Value | None = None,
            ctor_inst: Value | None = None,
            extra_drop: Value | None = None,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            guard_is: tuple[Value, object] | None = None,
            forbid_not_implemented: bool = False,
            require_nonneg_int: bool = False,
            varargs_tuple: Value | None = None,
    ) -> bool:
        return self._inliner.splice_function(
            instr,
            func,
            nparams,
            window,
            kwnames=kwnames,
            explicit_args=explicit_args,
            bound_self=bound_self,
            bound_self_val=bound_self_val,
            ctor_inst=ctor_inst,
            extra_drop=extra_drop,
            swap_pair=swap_pair,
            rotate_setitem=rotate_setitem,
            discard_result=discard_result,
            guard_self=guard_self,
            guard_other=guard_other,
            guard_prop=guard_prop,
            guard_is=guard_is,
            forbid_not_implemented=forbid_not_implemented,
            require_nonneg_int=require_nonneg_int,
            varargs_tuple=varargs_tuple,
        )

    def _meet(self, block: Block, ends: ta.Sequence[tuple[Block, State]]) -> State:
        """
        The state `block` is entered with where the ways out of a spliced body come together: each of `ends` jumps
        to it. A stack entry that differs by the way is a phi; a local that does is put in the frame and read from
        there.
        """

        first = ends[0][1]
        mask = 0
        for _, s in ends:
            mask |= s.needs_frame_guard_mask
        st = State(
            [],
            [],
            {k: v for k, v in first.ints.items() if all(s.ints.get(k) is v for _, s in ends)},
            {k: v for k, v in first.floats.items() if all(s.floats.get(k) is v for _, s in ends)},
            {k: v for k, v in first.types.items() if all(s.types.get(k) == v for _, s in ends)},
            {},
            {k: v for k, v in first.poly_types.items() if all(s.poly_types.get(k) == v for _, s in ends)},
            mask,
        )
        for index in range(len(first.locals)):
            vals = [s.locals[index] for _, s in ends]
            flags = [s.live.get(index) for _, s in ends]
            if all(v is vals[0] for v in vals) and all(f is flags[0] for f in flags):
                st.locals.append(vals[0])
                if flags[0] is not None:
                    st.live[index] = flags[0]
                if vals[0] is None:
                    st.needs_frame_guard_mask &= ~(1 << index)
                continue

            for end, s in ends:
                if is_pending(s.locals[index]):
                    self._materialize_local(index, block=end, state=s)

            st.locals.append(None)
            st.needs_frame_guard_mask &= ~(1 << index)

        for depth in range(len(first.stack)):
            entries = [s.stack[depth] for _, s in ends]
            head = entries[0]
            if all(e.value is head.value and e.owned == head.owned and e.local == head.local for e in entries):
                st.stack.append(dc.replace(head))
                continue

            if (
                isinstance(head.value, Const) and
                all(
                    isinstance(e.value, Const) and
                    e.value.obj is head.value.obj and
                    e.local is None
                    for e in entries
                )
            ):
                st.stack.append(Entry(self._emit(self._arena.alloc(
                    Const, obj=head.value.obj, type=head.value.type,
                ), block=block)))
                continue

            if (
                isinstance(head.value, Null) and
                all(
                    isinstance(e.value, Null) and
                    e.local is None
                    for e in entries
                )
            ):
                st.stack.append(Entry(self._emit(self._arena.alloc(Null), block=block)))
                continue

            reps = {e.value.rep for e in entries}
            phi = ta.cast(Phi, self._graph.add(self._arena.alloc(Phi, rep=Rep.REF)))
            if len(reps) == 1 and head.value.rep is not Rep.REF and all(e.local is None for e in entries):
                phi.rep = head.value.rep
                phi.incoming = [e.value for e in entries]
                st.stack.append(Entry(phi))
            else:
                phi.incoming = [self._owned(e, block=end, state=s) for (end, s), e in zip(ends, entries)]
                st.stack.append(Entry(phi, owned=True))

            kinds = {v.type for v in phi.incoming}
            if len(kinds) == 1:
                phi.type = next(iter(kinds))

            if phi.rep is Rep.REF:
                inc_tfs: list[TypeFact | None] = []
                for (_, s), e, inc_v in zip(ends, entries, phi.incoming):
                    tf = s.types.get(e.value) or s.types.get(inc_v)
                    if tf is None:
                        t_cls = inc_v.type or e.value.type
                        if t_cls is not None and t_cls in IMMUTABLE_TYPES:
                            t_ver = _rt.type_version(t_cls)
                            if t_ver:
                                tf = TypeFact(t_cls, t_ver)

                    inc_tfs.append(tf)

                head_tf = inc_tfs[0]
                if head_tf is not None and head_tf.version and all(t == head_tf for t in inc_tfs):
                    st.types[phi] = head_tf
                    phi.type = head_tf.cls

            block.phis.append(phi)

        for end, _ in ends:
            end.term = self._arena.alloc(Jump, target=block)
            block.preds.append(end)

        return st

    # edges

    def _edge(self, source: Block, label: str, state: State, *, two_way: bool) -> Block:
        """
        Record that `source` goes to the block `label` with `state`; the block its terminator names for that. Where
        several edges meet, an edge whose source has another way to go gets a block of its own: what its values need
        done to them to be the phis' is done there.
        """

        target = self._blocks[label]
        if self._preds[label] == 1:
            self._entry_states[label] = state
            target.preds = [source]
            return target

        join = self._joins.setdefault(label, _Join())
        if two_way:
            edge = self._graph.new_block('edge')
            edge.preds = [source]
            edge.loop = source.loop
            edge.term = self._arena.alloc(Jump, target=target)
        else:
            edge = source

        arrival = _Arrival(edge, state.copy())
        join.arrivals.append(arrival)
        if join.opened:  # a back edge: the block is lifted, its phis are waiting for this
            self._feed(label, join, arrival)
        return edge if two_way else target

    def _number_of(self, index: int, rep: Rep, arrival: _Arrival, first: DecodedInstr) -> Value:
        """
        An edge's value for a local the block it enters takes to be a machine number: what the edge knows it as, or
        read out of the local's object - behind a guard, where the edge does not know the object to be one: the
        interpreter enters the block instead.
        """

        st, blk = arrival.state, arrival.block
        cur = st.locals[index]
        if isinstance(cur, Value) and cur.rep is rep and index not in st.live:
            return cur

        if is_pending(cur):
            flagged = index in st.live
            cur = self._materialize_local(index, block=blk, state=st)  # (the other kind of number: the guard's)
            if flagged:
                cur = None  # (what the slot holds, if anything)

        maybe_null = not isinstance(cur, Value)
        if not isinstance(cur, Value):
            cur = st.locals[index] = self._emit(self._arena.alloc(LoadLocal, index=index), block=blk)
        twins = st.ints if rep is Rep.INT else st.floats
        twin = twins.get(cur)
        if twin is not None:
            return twin

        if (
                rep is Rep.INT and
                isinstance(cur, Const) and
                type(cur.obj) is int and
                -_COMPACT_LIMIT < cur.obj < _COMPACT_LIMIT
        ):
            twin = self._emit(self._arena.alloc(ConstInt, value=cur.obj), block=blk)

        elif rep is Rep.FLOAT and isinstance(cur, Const) and type(cur.obj) is float:
            twin = self._emit(self._arena.alloc(ConstFloat, obj=cur.obj), block=blk)

        else:
            unbox = UnboxInt if rep is Rep.INT else UnboxFloat
            twin = self._emit(
                unbox(args=[cur], state=self._frame_state(first, st), maybe_null=maybe_null),
                block=blk,
            )

        twins[cur] = twin
        return twin

    def _feed(self, label: str, join: _Join, arrival: _Arrival) -> None:
        target = self._blocks[label]
        first = self._by_label[label].instrs[0]
        st, blk = arrival.state, arrival.block
        target.preds.append(blk)
        for at, phi in enumerate(join.stack_phis):
            if phi is not None and phi.rep is Rep.REF:
                # one phi for the entry, whoever brings it: an object, the stack's own
                st.stack[at] = Entry(self._owned(st.stack[at], block=blk, state=st), owned=True)

        for phi, entry in zip(join.stack_phis, st.stack):
            if phi is not None:
                phi.incoming.append(entry.value)

        incoming: dict[int, Value] = {}
        flags: dict[int, Value] = {}

        # Locals the block was lifted taking to be what they were on the way in - nothing in the loop stores to
        # them - which this way round has forgotten, or read again: Python ran on it, and nothing was asked then
        # (`_forget_locals`). Asked here, once for the trip: with no frame object, nothing wrote them, and each is
        # in its slot what the block takes it to be.
        reread = {
            index
            for index, want in enumerate(join.entry_locals)
            if self._rereads
            and index not in join.local_phis
            and (
                (isinstance(want, (Value, Unbound)) and st.locals[index] is None) or
                (
                    isinstance(want, Value) and
                    isinstance(cur := st.locals[index], LoadLocal) and
                    cur.index == index and
                    cur is not want
                )
            )
        }
        if reread or st.needs_frame_guard_mask:
            st.needs_frame_guard_mask = 0
            self._guard_frame(first, block=blk, state=st)

        for index, want in enumerate(join.entry_locals):
            local_phi = join.local_phis.get(index)
            cur = st.locals[index]
            if local_phi is not None and local_phi.rep is not Rep.REF:
                rep = check.not_none(local_phi.rep)
                live_phi = join.live_phis.get(index)
                if live_phi is None:
                    incoming[index] = self._number_of(index, rep, arrival, first)

                elif cur is None or isinstance(cur, (Unbound, Safe)):
                    # no value this way in, or one the slot has: the number means nothing, and the flag says so
                    incoming[index] = self._emit(
                        self._arena.alloc(
                            ConstInt, value=0,
                        ) if rep is Rep.INT else
                        self._arena.alloc(ConstFloat, obj=_ZERO),
                        block=blk,
                    )
                    flags[index] = self._emit(self._arena.alloc(ConstBool, value=False), block=blk)

                elif isinstance(cur, Value) and cur.rep is rep:
                    incoming[index] = cur
                    flags[index] = st.live.get(index) or self._emit(self._arena.alloc(ConstBool, value=True), block=blk)

                else:
                    incoming[index] = self._number_of(index, rep, arrival, first)
                    flags[index] = self._emit(self._arena.alloc(ConstBool, value=True), block=blk)

            elif isinstance(want, Safe):
                if is_pending(cur):
                    self._materialize_local(index, block=blk, state=st)

                elif not st.droppable(cur):
                    # the loop stored something not known to be a number: asked, here
                    asked = self._loops.get(label, {}).get(index)
                    if asked is None:
                        raise HirUnsupportedError('join', f'local {index} into {label}')
                    self._number_of(index, asked, arrival, first)

            elif local_phi is not None:
                if is_pending(cur):
                    cur = self._materialize_local(index, block=blk, state=st)
                if not isinstance(cur, Value):
                    cur = self._emit(self._arena.alloc(LoadLocal, index=index), block=blk)
                incoming[index] = cur

            elif isinstance(want, Value):
                # the block has the local as one value whichever way it is entered: what this edge brings is that
                # value still (its object made, perhaps) - the loop, by `_loops`, stores nothing to it
                if isinstance(cur, Value) and cur is not want and \
                        st.ints.get(cur) is not want and st.floats.get(cur) is not want and index not in reread:
                    raise HirUnsupportedError('join', f'local {index} into {label} is {cur.name}, was {want.name}')

            elif is_pending(cur):
                self._materialize_local(index, block=blk, state=st)  # (the block reads the frame for it)

        for index, local_phi in join.local_phis.items():
            local_phi.incoming.append(incoming[index])
        for index, live_phi in join.live_phis.items():
            live_phi.incoming.append(flags[index])

    def _open(self, block: DecodedBlock) -> State:
        """The state a block where several edges meet is entered with: phis, fed by the edges recorded so far."""

        join = self._joins[block.label]
        target = self._blocks[block.label]
        looping = block.label in self._loops
        if not looping and len(join.arrivals) == 1:
            a = join.arrivals[0]
            target.preds = [a.block]
            join.opened = True
            return a.state.copy()

        first = join.arrivals[0].state
        stores = self._loops.get(block.label, {}) if looping else {}
        unprof_ints = self._loop_unprofiled_ints.get(block.label, ()) if looping else ()
        st = State(
            [],
            [],
            {k: v for k, v in first.ints.items() if all(a.state.ints.get(k) is v for a in join.arrivals)},
            {k: v for k, v in first.floats.items() if all(a.state.floats.get(k) is v for a in join.arrivals)},
            # (where a loop comes back: only IMMUTABLE_TYPES survive, since nothing can change them)
            {
                k: v for k, v in first.types.items()
                if (v.cls in IMMUTABLE_TYPES if looping else True) and
                all(a.state.types.get(k) == v for a in join.arrivals)
            },
        )

        def phi_of(rep: Rep) -> Phi:
            phi = ta.cast(Phi, self._graph.add(self._arena.alloc(Phi, rep=rep)))
            target.phis.append(phi)
            self._phi_home[phi] = block.label
            return phi

        for depth in range(len(first.stack)):
            # a machine number every way in brings as one stays one (not where a loop comes back: what it brings is
            # not known yet, nor a borrow of a pending local: the local's object is one thing); anything else meets
            # as an owned object
            entries = [a.state.stack[depth] for a in join.arrivals]
            same = entries[0].value
            if not looping and isinstance(same, (Const, Null)) and all(e.value is same for e in entries):
                # One constant, whichever way in: it stays that. `f(a if c else b)` - the callable and the nothing
                # beside it lie on the stack across the branch, and a call that finds a phi where its callable is
                # can be nothing but the general call.
                join.stack_phis.append(None)
                st.stack.append(dc.replace(entries[0]))
                continue

            reps = {e.value.rep for e in entries}
            plain = len(reps) == 1 and not looping and all(e.local is None for e in entries)
            phi = phi_of(check.not_none(next(iter(reps))) if plain else Rep.REF)
            join.stack_phis.append(phi)
            st.stack.append(Entry(phi, owned=phi.rep is Rep.REF))

        # Classify locals before assigning the `_MAX_NUMBER_LOCALS` budget so loops prioritize locals actually
        # modified inside the loop over dead/invariant pending locals from earlier in the function (which are
        # materialized once on the loop entry edge via `_feed` when the budget is exceeded).
        n_locals = len(first.locals)
        local_infos: list[tuple[
            list[Local],
            bool,
            Rep | None,
            bool,
            bool,
            Rep | None,
            list[Value | None],
            bool,
            bool,
            Value | None,
        ]] = []
        pred_cands: list[int] = []
        inv_pending: list[int] = []
        merge_pending: list[int] = []
        stack_borrowed = {e.local for a in join.arrivals for e in a.state.stack if e.local is not None}

        for index in range(n_locals):
            vals = [a.state.locals[index] for a in join.arrivals]
            bound = all(isinstance(v, Value) for v in vals)
            reps = {v.rep for v in vals if isinstance(v, Value)}
            rep = next(iter(reps)) if bound and len(reps) == 1 else None
            droppable = all(a.state.droppable(a.state.locals[index]) for a in join.arrivals)
            stored = index in stores
            predicted = stores.get(index)
            if any(a.state.number(a.state.locals[index]) not in (None, predicted) for a in join.arrivals):
                # (the other kind of number on the way in - `total = 0`, then floats: its guard would never pass)
                predicted = None

            if predicted is Rep.INT and index in unprof_ints and not all(
                    a.state.number(a.state.locals[index]) is Rep.INT for a in join.arrivals
            ):
                predicted = None

            if predicted is Rep.INT and any(
                isinstance(v, (IntBitop, IntUnary, IntArithObj)) or
                (
                    isinstance(v, Const) and
                    (
                        type(v.obj) is not int or
                        not (-_COMPACT_LIMIT < v.obj < _COMPACT_LIMIT)
                    )
                ) or (
                    isinstance(v, Value) and
                    v.type is not None and
                    v.type is not int
                )
                for v in vals
            ):
                predicted = None

            if (
                predicted is Rep.FLOAT and
                any(
                    (isinstance(v, Const) and type(v.obj) is not float) or
                    (isinstance(v, Value) and v.type is not None and v.type is not float)
                    for v in vals
                )
            ):
                predicted = None

            lives = [a.state.live.get(index) for a in join.arrivals]
            flagged = any(f is not None for f in lives)
            same_local = all(v is vals[0] for v in vals) and all(f is lives[0] for f in lives) and not stored
            same_pending_val: Value | None = None
            if not same_local and not looping and not stored and bound and any(is_pending(v) for v in vals):
                # Avoid cold-branch materialization contamination: when a hot arm keeps a local as a pending machine
                # number and a cold arm only materialized/boxed it (carrying its twin in `ints`/`floats` or as a
                # compact numeric value), keep the join unboxed instead of emitting `MaterializeLocal` on the hot arm.
                num_reps = {a.state.number(v) for a, v in zip(join.arrivals, vals)}
                if len(num_reps) == 1:
                    cand_rep = next(iter(num_reps))
                    if cand_rep in NUMBERS:
                        valid_num = True
                        if cand_rep is Rep.INT and any(
                            isinstance(v, (IntBitop, IntUnary, IntArithObj)) or
                            (
                                isinstance(v, Const) and
                                (
                                    type(v.obj) is not int or
                                    not (-_COMPACT_LIMIT < v.obj < _COMPACT_LIMIT)
                                )
                            ) or (
                                isinstance(v, Value) and
                                v.type is not None and
                                v.type is not int
                            )
                            for v in vals
                        ):
                            valid_num = False
                        elif (
                            cand_rep is Rep.FLOAT and
                            any(
                                (isinstance(v, Const) and type(v.obj) is not float) or
                                (isinstance(v, Value) and v.type is not None and v.type is not float)
                                for v in vals
                            )
                        ):
                            valid_num = False
                        if valid_num:
                            if all(f is lives[0] for f in lives):
                                raws: list[Value | None] = []
                                for a, v in zip(join.arrivals, vals):
                                    if isinstance(v, Value) and v.rep is cand_rep:
                                        raws.append(v)
                                    elif isinstance(v, Value):
                                        tw = a.state.ints if cand_rep is Rep.INT else a.state.floats
                                        raws.append(tw.get(v))
                                    else:
                                        raws.append(None)
                                if raws[0] is not None and all(rv is raws[0] for rv in raws):
                                    same_pending_val = raws[0]
                            if same_pending_val is None:
                                rep = cand_rep

            local_infos.append((
                vals,
                bound,
                rep,
                droppable,
                stored,
                predicted,
                lives,
                flagged,
                same_local,
                same_pending_val,
            ))
            if same_local:
                if is_pending(vals[0]):
                    inv_pending.append(index)
            elif same_pending_val is not None:
                inv_pending.append(index)
            elif predicted is not None and (bound or droppable):
                pred_cands.append(index)
            elif rep in NUMBERS and not stored:
                merge_pending.append(index)

        spill_inv: set[int] = set()
        if (
                looping and
                self._inline is None and
                len(pred_cands) + len(inv_pending) + len(merge_pending) > _MAX_NUMBER_LOCALS
        ):
            # Find which locals are actually read anywhere in the loop body so dead setup locals spill first.
            loop_reads: set[int] = set()
            for lbl in self._loop_members.get(block.label, ()):
                for ins in self._by_label[lbl].instrs:
                    nm = ins.opinfo.name
                    if nm in ('LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK', 'LOAD_FAST_AND_CLEAR'):
                        loop_reads.add(ins.oparg)
                    elif nm in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                        loop_reads.add(ins.oparg >> 4)
                        loop_reads.add(ins.oparg & 0xF)
                    elif nm == 'STORE_FAST_LOAD_FAST':
                        loop_reads.add(ins.oparg & 0xF)

            # Reserve budget for: (1) stack-borrowed invariant pending locals, (2) loop-stored numbers,
            # (3) invariant pending locals read inside the loop, (4) remaining invariant pending locals.
            pinned_inv = [i for i in inv_pending if i in stack_borrowed]
            free_inv_used = [i for i in inv_pending if i not in stack_borrowed and i in loop_reads]
            free_inv_dead = [i for i in inv_pending if i not in stack_borrowed and i not in loop_reads]
            budget = _MAX_NUMBER_LOCALS - len(pinned_inv)
            budget = max(0, budget - min(budget, len(pred_cands)))
            keep_inv: set[int] = set(pinned_inv)
            for i in free_inv_used:
                if budget > 0:
                    keep_inv.add(i)
                    budget -= 1
            for i in free_inv_dead:
                if budget > 0:
                    keep_inv.add(i)
                    budget -= 1
            spill_inv = {i for i in inv_pending if i not in keep_inv}

        numbers = 0  # the locals that are machine numbers in the block, so far (_MAX_NUMBER_LOCALS)
        for index in range(n_locals):
            (
                vals,
                bound,
                rep,
                droppable,
                stored,
                predicted,
                lives,
                flagged,
                same_local,
                same_pending_val,
            ) = (
                local_infos[index]
            )
            local: Local
            if same_local:
                if index in spill_inv:
                    # Materialized once on entry edge by `_feed` so loop-modified locals keep unboxed slots.
                    local = None
                else:
                    local = vals[0]  # (where a loop comes back: nothing in the loop stores to it)
                    if lives[0] is not None:
                        st.live[index] = lives[0]

            elif same_pending_val is not None and numbers < _MAX_NUMBER_LOCALS:
                local = same_pending_val
                if lives[0] is not None:
                    st.live[index] = lives[0]

            elif not looping and self._rereads and all(
                    isinstance(v, LoadLocal) and v.index == index for v in vals):
                # (each way in read the slot again, after Python ran on it: the slot is what the block has - a
                # phi of the readings would carry each to the meeting for a use that may not come)
                local = None

            elif predicted is not None and (bound or droppable) and numbers < _MAX_NUMBER_LOCALS:
                # What the loop stores to it looks to be a machine number: taken to be one all the way round. Where
                # it is not bound every way in - a loop's own temporary, first stored to inside it - a flag goes
                # round with the number, saying whether the number is the local's value yet.
                local = join.local_phis.setdefault(index, phi_of(predicted))
                if not bound or flagged:
                    st.live[index] = join.live_phis.setdefault(index, phi_of(Rep.BOOL))

            elif rep in NUMBERS and not stored and numbers < _MAX_NUMBER_LOCALS:
                local = join.local_phis.setdefault(index, phi_of(rep))
                if flagged:
                    st.live[index] = join.live_phis.setdefault(index, phi_of(Rep.BOOL))

            elif bound and not flagged:
                local = join.local_phis.setdefault(index, phi_of(Rep.REF))

            elif droppable and not looping:
                local = SAFE

            else:
                # (unbound on one way and not on another, or - where a loop comes back - whatever the loop leaves it)
                local = None

            st.locals.append(local)
            numbers += is_pending(local)

        join.entry_locals = list(st.locals)
        join.opened = True
        for arrival in join.arrivals:
            self._feed(block.label, join, arrival)

        if not looping:
            for local_phi in join.local_phis.values():
                if local_phi.rep is Rep.REF:
                    ints = {a.state.ints.get(v) for a, v in zip(join.arrivals, local_phi.incoming)}
                    if len(ints) == 1 and (iv := next(iter(ints))) is not None:
                        st.ints[local_phi] = iv
                    floats = {a.state.floats.get(v) for a, v in zip(join.arrivals, local_phi.incoming)}
                    if len(floats) == 1 and (fv := next(iter(floats))) is not None:
                        st.floats[local_phi] = fv

        for phi in target.phis:
            types_ = {v.type for v in phi.incoming}
            if not looping and len(types_) == 1:
                phi.type = next(iter(types_))

        return st

    # blocks

    def _await_target(self, block: DecodedBlock) -> str | None:
        """
        Recognize an immediate `await <call>` tail (`CALL`/`CALL_KW`, `GET_AWAITABLE`, `PUSH_NULL`,
        `LOAD_COMMON_CONSTANT None` / `LOAD_CONST None` -> `SEND(end, yield)` -> `YIELD_VALUE 1` ->
        `JUMP_BACKWARD_NO_INTERRUPT(send)` with `end` starting at `END_SEND`). Returns `end_label` so a
        direct-awaited coroutine can skip coroutine allocation and `SEND`.
        """

        if self._inline is not None or self._recorder is not None or self._observed:
            return None
        instrs = block.instrs
        if len(instrs) < 4 or len(block.successors) != 1 or instrs[-1].opinfo.control != 'next':
            return None
        call_ins, await_ins, null_ins, none_ins = instrs[-4], instrs[-3], instrs[-2], instrs[-1]
        none_ok = (
            (none_ins.opinfo.name == 'LOAD_COMMON_CONSTANT' and _COMMON_CONSTANTS[none_ins.oparg] is None) or
            (none_ins.opinfo.name == 'LOAD_CONST' and self._code.co_consts[none_ins.oparg] is None)
        )
        if (
                call_ins.opinfo.name not in ('CALL', 'CALL_KW') or
                await_ins.opinfo.name != 'GET_AWAITABLE' or
                await_ins.oparg not in (0, 1, 2) or
                null_ins.opinfo.name != 'PUSH_NULL' or
                not none_ok
        ):
            return None

        send_lbl = block.successors[0]
        send_blk = self._by_label.get(send_lbl)
        if (
                send_blk is None or
                len(send_blk.instrs) != 1 or
                send_blk.instrs[0].opinfo.name != 'SEND' or
                len(send_blk.successors) != 2 or
                self._cut(send_blk) is not None
        ):
            return None

        end_lbl, yield_lbl = send_blk.successors
        end_blk = self._by_label.get(end_lbl)
        yield_blk = self._by_label.get(yield_lbl)
        if (
                end_blk is None or
                not end_blk.instrs or
                end_blk.instrs[0].opinfo.name != 'END_SEND' or
                yield_blk is None or
                len(yield_blk.instrs) != 1 or
                yield_blk.instrs[0].opinfo.name != 'YIELD_VALUE' or
                yield_blk.instrs[0].oparg != 1 or
                len(yield_blk.successors) != 1
        ):
            return None

        res_blk = self._by_label.get(yield_blk.successors[0])
        if (
                res_blk is None or
                not res_blk.instrs or
                res_blk.instrs[-1].opinfo.name != 'JUMP_BACKWARD_NO_INTERRUPT' or
                res_blk.successors != (send_lbl,)
        ):
            return None

        # Ensure `send_blk` is only entered from this block and its own yield-resume loop.
        if self._preds.get(send_lbl, 0) != 2:
            return None
        return end_lbl

    def _any_all_genexpr_target(self, block: DecodedBlock) -> tuple[object, str, str] | None:
        """
        Recognize CPython 3.15's bytecode-inlined `any(<genexpr>)` / `all(<genexpr>)` loop immediately following
        `CALL 0; PUSH_NULL` at the end of `block`:
            CALL 0, PUSH_NULL -> for_blk(FOR_ITER -> ex_lbl, body_lbl)
            body_lbl: TO_BOOL, POP_JUMP_IF_{TRUE|FALSE}(short_lbl, back_lbl)
            back_lbl: JUMP_BACKWARD -> for_blk
        Returns `(any|all, ex_lbl, short_lbl)` when matched and `for_blk` is only entered from `block` + `back_lbl`.
        """

        if self._inline is not None or self._recorder is not None or self._observed:
            return None
        if (
                len(block.instrs) < 2 or
                block.instrs[-2].opinfo.name != 'CALL' or
                block.instrs[-2].oparg != 0 or
                block.instrs[-1].opinfo.name != 'PUSH_NULL'
        ):
            return None
        if len(block.successors) != 1 or block.instrs[-1].opinfo.control != 'next':
            return None
        for_lbl = block.successors[0]
        if self._preds.get(for_lbl, 0) != 2:
            return None
        for_blk = self._by_label.get(for_lbl)
        if (
                for_blk is None or
                len(for_blk.instrs) != 1 or
                for_blk.instrs[0].opinfo.name != 'FOR_ITER' or
                len(for_blk.successors) != 2 or
                self._cut(for_blk) is not None
        ):
            return None

        ex_lbl, body_lbl = for_blk.successors
        body_blk = self._by_label.get(body_lbl)
        if (
                body_blk is None or
                len(body_blk.instrs) != 2 or
                body_blk.instrs[0].opinfo.name != 'TO_BOOL' or
                body_blk.instrs[1].opinfo.name not in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') or
                len(body_blk.successors) != 2
        ):
            return None

        short_lbl, back_lbl = body_blk.successors
        back_blk = self._by_label.get(back_lbl)
        if (
                back_blk is None or
                len(back_blk.instrs) != 1 or
                back_blk.instrs[0].opinfo.name != 'JUMP_BACKWARD' or
                back_blk.successors != (for_lbl,)
        ):
            return None

        reducer: object = any if body_blk.instrs[1].opinfo.name == 'POP_JUMP_IF_TRUE' else all
        return reducer, ex_lbl, short_lbl

    def _block(self, block: DecodedBlock) -> None:
        if block.label not in self._joins and block.label not in self._entry_states:
            return  # unreachable block (e.g. SEND/YIELD_VALUE loop bypassed by direct await)
        target = self._blocks[block.label]
        self._cur = target
        self._state = st = self._open(block) if block.label in self._joins else self._entry_states.pop(block.label)
        if len(st.stack) != block.entry_depth:
            raise HirUnsupportedError(
                'stack',
                f'{block.label} entered {len(st.stack)} deep, expected {block.entry_depth}',
            )

        cut = self._cut(block)
        if cut is not None:
            for instr in block.instrs[:cut]:
                self._instr(instr)
            self._materialize_locals()
            self._materialize_stack()
            self._cur.term = self._arena.alloc(Leave, state=self._frame_state(block.instrs[cut]))
            return

        if (end_lbl := self._await_target(block)) is not None:
            for instr in block.instrs[:-4]:
                self._instr(instr)
            self._await_end = self._by_label[end_lbl].instrs[0]
            self._await_done = False
            try:
                self._instr(block.instrs[-4])
            finally:
                self._await_end = None

            if self._await_done:
                self._await_done = False
                self._cur.term = self._arena.alloc(
                    Jump,
                    target=self._edge(self._cur, end_lbl, self._state, two_way=False),
                )
                return

            self._instr(block.instrs[-3])
            self._instr(block.instrs[-2])
            self._instr(block.instrs[-1])
            self._cur.term = self._arena.alloc(
                Jump, target=self._edge(self._cur, block.successors[0], self._state, two_way=False),
            )
            return

        if (aa_info := self._any_all_genexpr_target(block)) is not None:
            for ins in block.instrs[:-2]:
                self._instr(ins)
            aa_reducer, aa_ex_lbl, aa_short_lbl = aa_info
            if self._inliner.try_fuse_any_all_genexpr(block.instrs[-2], aa_reducer, aa_ex_lbl, aa_short_lbl):
                return
            self._instr(block.instrs[-2])
            self._instr(block.instrs[-1])
            self._cur.term = self._arena.alloc(
                Jump, target=self._edge(self._cur, block.successors[0], self._state, two_way=False),
            )
            return

        last = block.instrs[-1]
        control = last.opinfo.control
        instrs_body = block.instrs if (control == 'next' and self._recorder is None) else block.instrs[:-1]
        idx_i = 0
        while idx_i < len(instrs_body):
            ins = instrs_body[idx_i]
            if (
                    self._inline is None and
                    self._recorder is None and
                    ins.opinfo.name == 'CALL' and
                    ins.oparg == 0 and
                    idx_i + 1 < len(instrs_body) and
                    instrs_body[idx_i + 1].opinfo.name == 'CALL' and
                    instrs_body[idx_i + 1].oparg == 1 and
                    self._inliner.try_fuse_genexpr(ins, instrs_body[idx_i + 1])
            ):
                idx_i += 2
                continue

            self._instr(ins)
            idx_i += 1

        term: Term
        if control != 'next' and self._recorder is not None:
            self._recorder.before(last)  # (an instruction that ends its block is lifted below, not by `_instr`)

        if control == 'next':
            if self._recorder is not None:
                self._instr(last)
            term = self._arena.alloc(
                Jump,
                target=self._edge(self._cur, block.successors[0], self._state, two_way=False),
            )

        elif control == 'jump':
            if last.opinfo.name == 'JUMP_BACKWARD':
                # the periodic check, with locals pending: written back on the way that may run Python, by the
                # lowering - which then asks after the frame itself (ops.BackEdge)
                if self._observed:
                    self._materialize_locals()  # (nothing pending in a frame that is read again after)
                self._materialize_stack()
                self._emit(self._arena.alloc(BackEdge, instr=last, state=self._frame_state(last)))
                if self._observed:
                    self._forget()  # (it may run a signal's handler)

            term = self._arena.alloc(
                Jump, target=self._edge(self._cur, block.successors[0], self._state, two_way=False),
            )

        elif control == 'return':
            entry = self._state.stack.pop()
            if entry.local is not None or isinstance(entry.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
                entry = self._boxed(entry)  # (the local's or virtual's own object, as the interpreter returns it)
            term = self._arena.alloc(Return, value=entry.value, owned=entry.owned)

        elif control == 'branch':
            term = self._branch(block, last)

        elif control == 'for_iter':
            term = self._for_iter(block, last)

        elif control == 'yield':
            term = self._yield(block, last)

        elif control == 'send':
            term = self._send(block, last)

        elif control in ('raise', 'reraise'):
            self._materialize_locals()  # (making the exception is Python, and what is raised takes the frame)
            self._materialize_stack()
            term = self._arena.alloc(Raise, instr=last, state=self._frame_state(last))

        else:
            raise HirUnsupportedError('control', f'{last.opinfo.name} at {last.offset}')

        self._cur.term = term

    def _is_const_return_block(self, blk: DecodedBlock) -> bool:
        if not blk.instrs:
            return False
        last = blk.instrs[-1]
        if last.opinfo.control != 'return':
            return False
        return all(i.opinfo.name in _COLD_CONST_RET_PRE for i in blk.instrs[:-1])

    def _is_always_raising_call_block(self, blk: DecodedBlock) -> bool:
        """
        True for tiny zero-sample cold blocks (e.g. `check(False)` / `die(...)` / `err(...)`) whose only call is to
        a known global function proven by its decoded bytecode to raise unconditionally (or on constant falsy arg 0).
        Safe as a pure cold-branch-pruning heuristic because pruning emits `Leave` to run the exact bytecode.
        """

        if self._dicts is None or not blk.instrs or len(blk.instrs) > 8:
            return False
        first = blk.instrs[0]
        if first.opinfo.name != 'LOAD_GLOBAL':
            return False
        gname = self._code.co_names[first.oparg >> 1]
        globals_, builtins_ = self._dicts
        if type(globals_) is not dict or type(builtins_) is not dict:
            return False
        fn = globals_.get(gname)
        if fn is None and gname not in globals_:
            fn = builtins_.get(gname)
        if type(fn) is not types.FunctionType:
            return False
        code = fn.__code__
        if len(code_bytes(code)) > 160:
            return False
        try:
            dec = decode(code, refuse_instrumented=True)
        except UnsupportedError:
            return False
        if any(i.handler is not None for i in dec.instrs):
            return False
        if not any(b.instrs and b.instrs[-1].opinfo.control in ('raise', 'reraise') for b in dec.blocks):
            return False

        # Case 1: unconditional raiser (zero `return` blocks anywhere in callee, e.g. `die(...)`, `err(...)`).
        if not any(b.instrs and b.instrs[-1].opinfo.control == 'return' for b in dec.blocks):
            return True

        # Case 2: assertion helper (`if not cond: raise ...`) invoked with a constant falsy arg 0.
        if len(blk.instrs) < 3:
            return False
        a0 = blk.instrs[1]
        falsy_arg0 = False
        if a0.opinfo.name == 'LOAD_CONST':
            c = self._code.co_consts[a0.oparg]
            falsy_arg0 = c is False or c is None or (type(c) is int and c == 0)
        elif a0.opinfo.name == 'LOAD_SMALL_INT':
            falsy_arg0 = a0.oparg == 0
        elif a0.opinfo.name == 'LOAD_COMMON_CONSTANT':
            c = _COMMON_CONSTANTS[a0.oparg]
            falsy_arg0 = c is False or c is None
        if not falsy_arg0:
            return False

        by_lbl = {b.label: b for b in dec.blocks}
        eb = by_lbl.get(dec.entry_label)
        if eb is None or len(eb.successors) != 2:
            return False
        e_ins = [i for i in eb.instrs if i.opinfo.name != 'RESUME']
        if not (
                len(e_ins) in (2, 3) and
                e_ins[0].opinfo.name in ('LOAD_FAST', 'LOAD_FAST_BORROW') and
                e_ins[0].oparg == 0 and
                e_ins[-1].opinfo.name == 'POP_JUMP_IF_TRUE' and
                (len(e_ins) == 2 or e_ins[1].opinfo.name == 'TO_BOOL')
        ):
            return False

        # Verify every reachable block on the falsy (`fall`) arm ends in `raise`/`reraise` (never `return`).
        fall_lbl = eb.successors[1]
        seen: set[str] = set()
        work = [fall_lbl]
        saw_raise = False
        while work:
            lbl = work.pop()
            if lbl in seen:
                continue
            seen.add(lbl)
            b = by_lbl.get(lbl)
            if b is None or not b.instrs:
                return False
            ctrl = b.instrs[-1].opinfo.control
            if ctrl == 'return':
                return False
            if ctrl in ('raise', 'reraise'):
                saw_raise = True
                continue
            if not b.successors:
                return False
            work.extend(b.successors)
        return saw_raise

    def _cold_arm_worth_pruning(
            self,
            cold_lbl: str,
            hot_lbl: str,
            by_label: ta.Mapping[str, DecodedBlock],
            *,
            in_inline: bool,
    ) -> bool:
        if cold_lbl == hot_lbl:
            return False
        blk = by_label.get(cold_lbl)
        if blk is None:
            return False

        if (
                len(blk.instrs) == 1 and
                blk.instrs[0].opinfo.control == 'jump' and
                len(blk.successors) == 1 and
                blk.successors[0] != hot_lbl
        ):
            nxt = by_label.get(blk.successors[0])
            if nxt is not None:
                blk = nxt

        if not in_inline and self._is_always_raising_call_block(blk):
            return True

        if not in_inline and len(self._code.co_code) > 512:
            # In large non-frameless functions, pruning a mid-function non-terminating cold branch risks kicking
            # hundreds of lines of hot code into `_PyEval_EvalFrameDefault` on a single rare case; only prune
            # terminating arms (`return`/`raise`) there.
            if not blk.instrs or blk.instrs[-1].opinfo.control not in ('return', 'raise', 'reraise'):
                return False

        for instr in blk.instrs:
            name = instr.opinfo.name
            if name in _COLD_HARMFUL_OPS or name in _INTERPRETED:
                return True

            if name in ('LOAD_ATTR', 'STORE_ATTR') and self._profile.read(Receivers, instr.offset) is None:
                return True

            if name in ('BINARY_OP', 'BINARY_SUBSCR', 'STORE_SUBSCR') and \
                    self._profile.read(OperandTypes, instr.offset) is None:
                return True

        if in_inline and self._is_const_return_block(blk):
            hot_blk = by_label.get(hot_lbl)
            if hot_blk is not None and not self._is_const_return_block(hot_blk):
                return True

        return False

    def is_reraise_only_handler(self, instr: DecodedInstr) -> bool:
        if instr.handler is None:
            return False
        start = f'bb{instr.handler.target}'
        if start not in self._by_label:
            return False
        seen: set[str] = set()
        work = [start]
        while work:
            lbl = work.pop()
            if lbl in seen:
                continue
            seen.add(lbl)
            if len(seen) > 16:
                return False
            blk = self._by_label.get(lbl)
            if blk is None or not blk.instrs:
                return False
            for ins in blk.instrs:
                if ins.opinfo.name in ('CHECK_EXC_MATCH', 'POP_EXCEPT', 'CLEANUP_THROW'):
                    return False
            ctrl = blk.instrs[-1].opinfo.control
            if ctrl == 'reraise':
                continue
            if ctrl in ('return', 'yield', 'send'):
                return False
            for s in blk.successors:
                if s not in seen:
                    work.append(s)
        return bool(seen)

    def is_cold_exc_handler(self, instr: DecodedInstr) -> bool:
        """
        Whether `instr.handler` starts with a profiled `except <Exc>:` match (`CHECK_EXC_MATCH` ->
        `POP_JUMP_IF_FALSE`) whose `Branches` counter recorded zero executions during first-tier profiling.
        """

        if instr.handler is None or not self._speculates:
            return False
        lbl = f'bb{instr.handler.target}'
        if self._inline is None:
            blk = self._by_label.get(lbl)
        else:
            blk = next((b for b in self._decoded.blocks if b.label == lbl), None)
        if blk is None or not blk.instrs:
            return False
        last = blk.instrs[-1]
        if last.opinfo.name != 'POP_JUMP_IF_FALSE':
            return False
        if not any(i.opinfo.name == 'CHECK_EXC_MATCH' for i in blk.instrs):
            return False
        counts = self._profile.read(Branches, last.offset)
        return counts is not None and sum(counts) == 0

    def is_state_frameless(self, state_addr: int) -> bool:
        if self._frameless_cache is not None:
            cached = self._frameless_cache.get(state_addr)
            if cached is not None:
                return cached
            res = _rt.state_frameless_status(state_addr) == 1
            self._frameless_cache[state_addr] = res
            return res
        return _rt.state_frameless_status(state_addr) == 1

    def state_unboxed_sig(self, state_addr: int) -> int:
        if self._unboxed_sig_cache is not None:
            cached = self._unboxed_sig_cache.get(state_addr)
            if cached is not None:
                return cached
            res = _rt.state_unboxed_sig(state_addr)
            self._unboxed_sig_cache[state_addr] = res
            return res
        return _rt.state_unboxed_sig(state_addr)

    def cold_branch_way(
            self,
            last: DecodedInstr,
            when_set: str,
            when_clear: str,
            by_label: ta.Mapping[str, DecodedBlock],
            *,
            in_inline: bool,
    ) -> int | None:
        if self._recorder is not None or self._observed:
            return None
        if last.offset in (self._callee_despecialized if in_inline else self._despecialized):
            return None
        counts = self._profile.read(Branches, last.offset)
        if counts is None:
            return None

        name = last.opinfo.name
        if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE'):
            if counts[0] != 0 or counts[3] != 0:
                return None
            c0, c1 = counts[2], counts[1]

        elif name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE'):
            c0, c1 = counts[0], counts[1] + counts[2] + counts[3]

        else:
            return None

        if c0 == 0 and c1 >= _COLD_BRANCH_MIN:
            cold, cold_lbl, hot_lbl = 0, when_set, when_clear

        elif c1 == 0 and c0 >= _COLD_BRANCH_MIN:
            cold, cold_lbl, hot_lbl = 1, when_clear, when_set

        else:
            return None

        if not self._cold_arm_worth_pruning(cold_lbl, hot_lbl, by_label, in_inline=in_inline):
            return None

        if not in_inline:
            # Never prune a top-level branch arm that can reach an unopened loop header, exception handler, or
            # yield/send resume point. Reaching an already-opened enclosing loop header (e.g. a cold `elif` tail
            # continuing the loop) is safe: simply stop walking past that header.
            cur_site = self._site(last)
            cur_label = cur_site[0].label if cur_site is not None else ''
            seen: set[str] = set()
            work = [cold_lbl]
            while work:
                lbl = work.pop()
                if lbl in seen or lbl == hot_lbl:
                    continue
                seen.add(lbl)
                if lbl in self._loops:
                    if (
                            lbl in self._joins and self._joins[lbl].opened and
                            cur_label in self._loop_members.get(lbl, ())
                    ):
                        continue
                    return None
                if lbl in self._handlers or lbl in self._landing_entries:
                    return None
                blk = by_label.get(lbl)
                if blk is not None:
                    if blk.instrs and blk.instrs[-1].opinfo.control in ('yield', 'send'):
                        return None
                    for s in self._ways(blk):
                        if s not in seen:
                            work.append(s)

        return cold

    def _branch(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        st = self._state
        taken, fall = block.successors
        name = last.opinfo.name
        top = st.stack[-1]
        cond: Value
        when_set, when_clear = taken, fall
        ran = False
        given_up: Value | None = None
        close_on_hot: Value | None = None
        cold_way: int | None = None
        pre_state: FrameState | None = None
        if (
                name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') and
                top.value.rep in (Rep.BOOL, Rep.REF) and
                not isinstance(top.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            # What these two pop is True or False itself: the compiler puts a TO_BOOL before them unless the
            # instruction before makes one of the two (a comparison, `in`, `is`, `not`), and the interpreter's own
            # test is which of the two objects it is. So is this one, whatever is known of the value's type; and
            # the reference, to an object nobody counts, is simply dropped.
            if name == 'POP_JUMP_IF_FALSE':
                when_set, when_clear = fall, taken
            if not isinstance(top.value, (Const, ConstBool)):
                cold_way = self.cold_branch_way(last, when_set, when_clear, self._by_label, in_inline=False)
                if cold_way is not None:
                    pre_state = self._frame_state(last)
            st.stack.pop()
            cond = top.value if top.value.rep is Rep.BOOL else self._emit(self._arena.alloc(IsTrue, args=[top.value]))

        elif (
                name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and
                top.value.rep is Rep.REF and
                not isinstance(top.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            # Which object it is, asked; then the reference given up. None is nobody's to count: only on the way
            # where the value is something else is there anything to give up - there, on that edge, where it is a
            # reference of the stack's own to an object whose release may run something.
            if name == 'POP_JUMP_IF_NOT_NONE':
                when_set, when_clear = fall, taken
            if not isinstance(top.value, (Const, ConstBool, VirtualTuple, VirtualEmptyDict)):
                cold_way = self.cold_branch_way(last, when_set, when_clear, self._by_label, in_inline=False)
                if cold_way is not None:
                    pre_state = self._frame_state(last)
            st.stack.pop()
            cond = self._emit(self._arena.alloc(IsNone, args=[top.value]))
            if top.owned and self._type_of(top) not in NO_FINALIZER:
                given_up = top.value

            elif cold_way is not None and top.owned and top.value.rep is Rep.REF:
                close_on_hot = top.value

            else:
                self._release_number(top)

        else:
            cond = self._generic(last)
            ran = name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE')  # (a value not None is closed)

        source = self._cur
        ways: list[Block] = []
        if ran and self._observed:
            self._forget()
            ran = False

        for way, label in enumerate((when_set, when_clear)):
            if way == cold_way and pre_state is not None:
                cold_blk = self._graph.new_block('cold branch')
                cold_blk.preds = [source]
                cold_blk.loop = source.loop
                cold_blk.term = self._arena.alloc(Leave, state=pre_state)
                ways.append(cold_blk)

            elif ran:
                ways.append(self._guarded_edge(source, label, st.copy()))

            elif given_up is not None and way == 1:
                ways.append(self._releasing_edge(source, label, st.copy(), last, given_up))

            elif close_on_hot is not None and way == 1:
                edge = self._graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                self._emit(self._arena.alloc(Close, args=[close_on_hot]), block=edge)
                edge.term = self._arena.alloc(Jump, target=self._edge(edge, label, st.copy(), two_way=False))
                ways.append(edge)

            else:
                ways.append(self._edge(source, label, st.copy(), two_way=True))

        return self._arena.alloc(Branch, cond=cond, then=ways[0], orelse=ways[1])

    def _releasing_edge(self, source: Block, label: str, state: State, at: DecodedInstr, value: Value) -> Block:
        """An edge through a block of its own that first gives up `value`: what the branch `at` tested and popped."""

        edge = self._graph.new_block('edge')
        edge.preds = [source]
        edge.loop = source.loop
        outer = (self._cur, self._state)
        self._cur, self._state = edge, state
        try:
            self._release(at, [value], then=self._by_label[label].instrs[0])
            self._cur.term = self._arena.alloc(Jump, target=self._edge(self._cur, label, self._state, two_way=False))
        finally:
            self._cur, self._state = outer

        return edge

    def _guarded_edge(self, source: Block, label: str, state: State, *, note: str = 'edge') -> Block:
        """An edge through a block of its own that first asks whether Python, having run, took a frame object."""

        edge = self._graph.new_block(note)
        edge.preds = [source]
        edge.loop = source.loop
        self._ran_python(self._by_label[label].instrs[0], block=edge, state=state)
        edge.term = self._arena.alloc(Jump, target=self._edge(edge, label, state, two_way=False))
        return edge

    def _yield(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        """
        The frame is left - by YIELD_VALUE, or by RETURN_GENERATOR, which is the interpreter's to run (it makes the
        generator). Whoever resumes it comes in through the dispatch, to the instruction after: with the frame as
        it was left there, by this code or by the interpreter, of which nothing is known but how deep its stack is.
        """

        self._materialize_locals()
        self._materialize_stack()
        state = self._frame_state(last)
        label = block.successors[0]
        check.not_none(self._dispatch).resumes.append(
            # (the instruction after: where the frame's instr_ptr is left)
            ResumePoint(last.offset + _CODEUNIT, self._enter_from_frame(label, 'resume')))
        if last.opinfo.name == 'YIELD_VALUE':
            return self._arena.alloc(Yield, instr=last, state=state)
        return self._arena.alloc(Leave, state=state)

    def _enter_from_frame(self, label: str, note: str) -> Block:
        """
        A way into the block `label` from outside the graph - a resumption, a landing pad - as a block of its own:
        nothing is known of the frame but how deep its stack is, and what is on it is the stack's own.
        """

        target = self._by_label[label]
        entry = self._graph.new_block(note)
        entry.preds = [check.not_none(self._dispatch_at)]
        entry.loop = self._blocks[label].loop
        state = State(
            [Entry(self._emit(self._arena.alloc(
                LoadStack, depth=d,
            ), block=entry), owned=True) for d in range(target.entry_depth)],
            [None] * self._nlocalsplus,
            {},
            {},
        )
        entry.term = self._arena.alloc(Jump, target=self._edge(entry, label, state, two_way=False))
        return entry

    def is_static_null(self, v: Value) -> bool:
        """
        Whether `v` is guaranteed to remain `Null` across loop iterations. In a generator (`self._resumed`), a
        `YIELD_VALUE` resume point added after lifting `FOR_ITER` can re-enter the loop with a CPython virtual
        iterator's tagged int in `stack[-1]`, so a loop-header `Phi` is only statically `Null` when `not self._resumed`.
        """

        if isinstance(v, Null):
            return True
        if self._resumed and self._inline is None:
            return False
        return isinstance(v, Phi) and bool(v.incoming) and all(isinstance(x, Null) for x in v.incoming)

    def _send(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        # (the receiver's code is Python: it runs with nothing pending, and each way out asks after the frame)
        self._materialize_locals()
        self._materialize_stack()
        st = self._state
        st.clear_types()
        source = self._cur
        state = self._frame_state(last)
        finished_label, yielded_label = block.successors
        idx_mut = len(st.stack) >= 2 and not self.is_static_null(st.stack[-2].value)
        ways: list[Block] = []
        for label, note in ((finished_label, 'send finished'), (yielded_label, 'send yielded')):
            after = st.copy()
            edge = self._graph.new_block(note)
            edge.preds = [source]
            edge.loop = source.loop
            # 3.15 SEND may mutate the virtual-iterator index slot in place; reload if not statically Null.
            if idx_mut:
                after.stack[-2] = Entry(self._emit(self._arena.alloc(
                    LoadStack, depth=len(st.stack) - 2,
                ), block=edge), owned=True)
            # the value sent has been given up; what came back is in its place
            after.stack[-1] = Entry(self._emit(self._arena.alloc(
                LoadStack, depth=len(st.stack) - 1,
            ), block=edge), owned=True)
            self._ran_python(self._by_label[label].instrs[0], block=edge, state=after)
            edge.term = self._arena.alloc(Jump, target=self._edge(edge, label, after, two_way=False))
            ways.append(edge)

        return self._arena.alloc(Send, instr=last, state=state, finished=ways[0], yielded=ways[1])

    def _for_iter(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        # (run with locals pending: where the iterator's `__next__` is Python, the lowering writes them back before
        # it and asks after the frame when it returns - on that path alone. `observed`: with none pending, and the
        # frame read again each way out)
        if self._observed:
            self._materialize_locals()
        self._materialize_stack()
        st = self._state
        st.clear_types()
        source = self._cur
        state = self._frame_state(last)
        exhausted_label, body_label = block.successors
        # 3.15 FOR_ITER may mutate the virtual-iterator index slot (stack[-1]) in place; reload when not statically
        # Null so SSA never aliases the pre-step tagged index with the post-step tagged index.
        idx_mut = bool(st.stack) and not self.is_static_null(st.stack[-1].value)
        # each way out through a block of its own; the item the body's way leaves on the frame is picked up in its
        body_state = st.copy()
        body_edge = self._graph.new_block('for body')
        body_edge.preds = [source]
        body_edge.loop = source.loop
        if idx_mut:
            body_state.stack[-1] = Entry(self._emit(self._arena.alloc(
                LoadStack, depth=len(st.stack) - 1,
            ), block=body_edge), owned=True)
        elem_cls: type | None = None
        if not self._observed and len(st.stack) >= 2:
            it_v = st.stack[-2].value
            it_cls = it_v.type
            if (
                    it_cls is None and
                    isinstance(it_v, Phi) and
                    self._phi_home.get(it_v) == block.label and
                    block.label in self._loop_members and
                    block.label not in self._loop_reentered and
                    it_v.incoming and
                    (cand := it_v.incoming[0].type) is not None and
                    cand in _ITER_ELEM_TYPES and
                    all(inc.type is cand for inc in it_v.incoming)
            ):
                it_cls = cand
                self._typed_loop_phis[it_v] = cand
            if it_cls is not None:
                elem_cls = _ITER_ELEM_TYPES.get(it_cls)
        item_v = self._emit(
            self._arena.alloc(LoadStack, depth=len(st.stack), non_null=True, type=elem_cls),
            block=body_edge,
        )
        body_state.stack.append(Entry(item_v, owned=True))
        if elem_cls is not None and (ever := _rt.type_version(elem_cls)):
            body_state.types[item_v] = TypeFact(elem_cls, ever)
        if self._observed:
            self._forget(block=body_edge, state=body_state)
        body_edge.term = self._arena.alloc(Jump, target=self._edge(body_edge, body_label, body_state, two_way=False))
        exhausted_edge = self._graph.new_block('for exhausted')
        exhausted_edge.preds = [source]
        exhausted_state = st.copy()
        if idx_mut:
            exhausted_state.stack[-1] = Entry(
                self._emit(self._arena.alloc(LoadStack, depth=len(st.stack) - 1), block=exhausted_edge),
                owned=True,
            )
        if self._observed:
            self._forget(block=exhausted_edge, state=exhausted_state)
        exhausted_edge.term = self._arena.alloc(
            Jump, target=self._edge(exhausted_edge, exhausted_label, exhausted_state, two_way=False),
        )
        return self._arena.alloc(
            ForIter,
            instr=last,
            state=state,
            exhausted=exhausted_edge,
            body=body_edge,
            exhausted_at=self._by_label[exhausted_label].instrs[0],
            body_at=self._by_label[body_label].instrs[0],
            kind=self._loop_kind(last),
        )

    def _loop_kind(self, for_iter: DecodedInstr) -> str | None:
        """
        What the loop `for_iter` steps has been made over: what its GET_ITER - the nearest one before it in the
        bytecode - was handed, where that has been one type of those the lowering has a path for. (A wrong answer
        costs time and nothing else: the lowering asks the iterator itself.)
        """

        if self._state is not None and len(self._state.stack) >= 2:
            top_v = self._state.stack[-2].value
            if isinstance(top_v, CallKnown) and top_v.is_generator:
                return 'generator'
            if isinstance(top_v, Call) and not isinstance(top_v, (CallC, CallBuiltin)):
                return 'generator'
            if top_v.type is types.GeneratorType:
                return 'generator'

        before = [i for i in self._decoded.instrs if i.offset < for_iter.offset and i.opinfo.name == 'GET_ITER']
        if not before:
            return None
        seen = self._profile.operand_types(before[-1].offset)
        if seen is None or len(seen) != 1 or seen[0] is None:
            return None
        return _LOOP_KINDS.get(seen[0])

    def lift(self) -> Graph:
        code = self._code
        order = self._order()
        resumed = self._resumed = any(block.instrs[-1].opinfo.control == 'yield' for block in order)
        self._handlers = {
            f'bb{instr.handler.target}'
            for block in order for instr in block.instrs
            if instr.handler is not None and f'bb{instr.handler.target}' in self._by_label
        }
        send_resumes: set[str] = {
            block.successors[0]
            for block in order
            if (
                resumed and
                block.instrs[-1].opinfo.control == 'send' and
                self._cut(block) is None and
                block.successors[0] in self._by_label and
                self._by_label[block.successors[0]].instrs[0].opinfo.name == 'END_SEND'
            )
        }
        for block in order:
            for succ in block.successors if self._cut(block) is None else ():
                self._preds[succ] = self._preds.get(succ, 0) + 1

        for label in self._handlers:
            self._preds[label] = self._preds.get(label, 0) + 1  # (the way in from a landing pad)
        for label in send_resumes:
            self._preds[label] = self._preds.get(label, 0) + 1  # (the way in from paal_yf_step at END_SEND)
        self._find_landings(order)
        landing_labels = {lbl for lbl, _, _ in self._landings.values()}
        for label in landing_labels:
            self._preds[label] = self._preds.get(label, 0) + 1  # (the way in from a read that found nothing)

        entry_label = self._decoded.entry_label

        # A function that begins with a loop - `while self._pending:` as its first statement: its first block is
        # come back to. The graph then starts in a block of its own, which is one more way into that one.
        looped_entry = bool(self._preds.get(entry_label))
        if looped_entry:
            self._preds[entry_label] += 1
        code = self._code
        argcount = (
            code.co_argcount +
            code.co_kwonlyargcount +
            (1 if code.co_flags & 0x04 else 0) +
            (1 if code.co_flags & 0x08 else 0)
        )
        never_called = frozenset(
            ins.offset
            for ins in self._decoded.instrs
            if ins.opinfo.name in ('CALL', 'CALL_KW')
            and (cal := self._profile.read(Callees, ins.offset)) is not None
            and cal.kind == 'never'
        ) if self._speculates else frozenset()
        self._graph = graph = Graph(
            decoded=self._decoded,
            nlocalsplus=self._nlocalsplus,
            entry=None,  # type: ignore[arg-type]
            argcount=argcount,
            observed=self._observed,
            despecialized=self._despecialized,
            never_called=never_called,
        )
        self._arena = graph.arena
        loops = [
            (i.target, i.offset)
            for i in self._decoded.instrs
            if i.target is not None
            and i.target <= i.offset
        ]
        for block in order:
            hb = graph.new_block(block.label)
            hb.loop = any(lo <= block.offset <= hi for lo, hi in loops)
            self._blocks[block.label] = hb

        graph.entry = self._blocks[entry_label]
        start: Block | None = None
        if looped_entry:
            start = graph.entry = graph.new_block('start')

        if resumed or self._handlers:
            # code with more ways in than its first instruction: a generator's, resumed where its frame was left;
            # a handler, entered from a landing pad
            first = self._by_label[entry_label].instrs[0]
            self._dispatch_at = graph.new_block('dispatch')
            self._dispatch = self._arena.alloc(Dispatch, start=graph.entry, start_offset=first.resume_offset)
            self._dispatch_at.term = self._dispatch
            graph.entry.preds = [self._dispatch_at]
            graph.entry = self._dispatch_at

        self._scan_loops(order)
        for label in sorted(self._handlers):
            self._dispatch.handlers.append(  # type: ignore[union-attr]
                ResumePoint(
                    self._by_label[label].offset,
                    self._enter_from_frame(label, 'handler'),
                ),
            )

        for label in sorted(landing_labels):
            entry = self._landing_entries[label] = self._enter_from_frame(label, 'landing')
            self._dispatch.landings.append(  # type: ignore[union-attr]
                ResumePoint(
                    self._by_label[label].offset,
                    entry,
                ))

        for label in sorted(send_resumes):
            self._dispatch.resumes.append(  # type: ignore[union-attr]
                ResumePoint(
                    self._by_label[label].offset,
                    self._enter_from_frame(label, 'resume'),
                ))

        self._cur = start if start is not None else self._blocks[entry_label]
        nargs = code.co_argcount + code.co_kwonlyargcount + \
            bool(code.co_flags & _CO_VARARGS) + bool(code.co_flags & _CO_VARKEYWORDS)
        locals_: list[Local] = []
        for index in range(self._nlocalsplus):
            if index < nargs:
                locals_.append(self._emit(self._arena.alloc(LoadLocal, index=index)))

            elif index < code.co_nlocals:
                locals_.append(UNBOUND)

            else:
                locals_.append(None)

        entered = State([], locals_, {}, {})
        if start is not None:
            start.term = self._arena.alloc(Jump, target=self._edge(start, entry_label, entered, two_way=False))
        else:
            self._entry_states[entry_label] = entered

        for block in order:
            if self._check_abort is not None:
                self._check_abort()
            self._block(block)
        for phi, want_cls in self._typed_loop_phis.items():
            if not phi.incoming or not all(_phi_preserves_type(inc, phi, want_cls) for inc in phi.incoming):
                raise HirUnsupportedError('join', f'loop stack phi {phi.name} changed type')
        return graph

    def dispose(self) -> None:
        """Break lifter <-> rule helper cycles so temporary lifting state is reclaimed immediately by refcounting."""

        self._attributes = None  # type: ignore[assignment]
        self._calls = None  # type: ignore[assignment]
        self._leaves = None  # type: ignore[assignment]
        self._builtins = None  # type: ignore[assignment]
        self._inliner = None  # type: ignore[assignment]
        self._recorder = None
        self._graph = None  # type: ignore[assignment]
        self._arena = None  # type: ignore[assignment]
        self._joins.clear()
        self._entry_states.clear()
        self._blocks.clear()
        self._phi_home.clear()
        self._typed_loop_phis.clear()
        self._loop_reentered.clear()
        self._sites.clear()

    def dispose_graph(self) -> None:
        """Dispose any partially constructed `Graph` when lifting aborts with an exception."""

        graph = self._graph
        if graph is not None:
            self._graph = None  # type: ignore[assignment]
            self._arena = None  # type: ignore[assignment]
            graph.dispose()


def lift(
        code: types.CodeType,
        decoded: DecodedCode,
        *,
        nlocalsplus: int,
        profile: Profile,
        profiles: ta.Callable[[types.CodeType], Profile | None] | None = None,
        observed: bool = False,
        dicts: tuple[dict, dict] | None = None,
        watched: bool = False,
        despecialize: ta.AbstractSet[int] = frozenset(),
        big_ints: ta.AbstractSet[int] = frozenset(),
        managed_dict: ta.AbstractSet[int] = frozenset(),
        calls: CallPlans = NO_CALL_PLANS,
        plan_callee: ta.Callable[
            [
                types.CodeType,
                Profile,
                DecodedCode,
            ],
            tuple[
                CallPlans,
                ta.Sequence[object],
            ],
        ] | None = None,
        spliced: SplicedSites = NO_SPLICED_SITES,
        recording: Recording | None = None,
        speculates: bool = True,
        direct_entries: bool = True,
        runnable: ta.Callable[[DecodedInstr], bool] | None = None,
        calls_python: ta.Callable[[DecodedInstr], bool] | None = None,
        check_abort: ta.Callable[[], None] | None = None,
        frameless_cache: dict[int, bool] | None = None,
        unboxed_sig_cache: dict[int, int] | None = None,
) -> Graph:
    lifter = Lifter(
        code,
        decoded,
        nlocalsplus=nlocalsplus,
        profile=profile,
        profiles=profiles,
        observed=observed,
        dicts=dicts,
        watched=watched,
        despecialize=despecialize,
        big_ints=big_ints,
        managed_dict=managed_dict,
        calls=calls,
        plan_callee=plan_callee,
        spliced=spliced,
        recording=recording,
        speculates=speculates,
        direct_entries=direct_entries,
        runnable=runnable,
        calls_python=calls_python,
        check_abort=check_abort,
        frameless_cache=frameless_cache,
        unboxed_sig_cache=unboxed_sig_cache,
    )
    try:
        return lifter.lift()
    except BaseException:
        lifter.dispose_graph()
        raise
    finally:
        lifter.dispose()
