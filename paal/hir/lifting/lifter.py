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
import dataclasses as dc
import sys
import types
import typing as ta

from ... import _rt
from ...bytecode.consumers import consuming_call_across
from ...bytecode.decoding import Block as DecodedBlock
from ...bytecode.decoding import DecodedCode
from ...bytecode.decoding import DecodedInstr
from ...bytecode.decoding import UnsupportedError
from ...bytecode.decoding import decode
from ...cpy.layout import object_layout
from ...opinfo.intrinsics import BuildContainer
from ...sites.handlers import handler_cannot_see
from ...utils import check
from ...utils.dataclasses import replace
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
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import CallBound
from ..ir.ops import CallEx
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
from ..ir.ops import Generic
from ..ir.ops import GuardCell
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardEmptyDict
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardType
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import IterItem
from ..ir.ops import Landing
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadStack
from ..ir.ops import MakeContainer
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import Resumed
from ..ir.ops import StoreLocal
from ..ir.ops import StrEqual
from ..ir.ops import SwapLocal
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..profiling.kinds.callees import Callees
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.receivers import Receivers
from ..profiling.profile import EmptyProfile
from ..profiling.profile import Profile
from ..profiling.recording import Recorder
from ..profiling.recording import Recording
from .attributes import AttributeRules
from .builtins import SUBSCR
from .builtins import BuiltinRules
from .calls import CallRules
from .errors import HirUnsupportedError
from .leaves import LeafRules
from .plans import NO_CALL_PLANS
from .plans import CallPlans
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
_LOOP_KINDS: ta.Mapping[type, str] = {list: 'list', tuple: 'tuple', range: 'range', types.GeneratorType: 'generator'}
_ITER_LOOP_KINDS: ta.Mapping[type, str] = {
    type(iter([])): 'list',
    type(iter(())): 'tuple',
    type(iter(range(0))): 'range',
    types.GeneratorType: 'generator',
}


_CODEUNIT = object_layout().codeunit_size
_CELL_REF = object_layout().cell_ref_offset
_METHOD_FUNC = object_layout().method_func_offset
_METHOD_SELF = object_layout().method_self_offset
_CMETHOD_TYPE_ADDR = object_layout().cmethod_type_addr
_NO_BOUND_SELF = object()

_CO_OPTIMIZED = 0x01
_CO_VARARGS = 0x04
_CO_VARKEYWORDS = 0x08
_CO_GENERATOR_FLAGS = 0x2A0  # CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR
_MAX_BOUND_PARAMS = 16

# BINARY_OP's oparg (the NB_ codes, in place or not) -> the operation
_ARITH: ta.Mapping[int, str] = {0: 'add', 13: 'add', 10: 'sub', 23: 'sub', 5: 'mul', 18: 'mul', 11: 'div', 24: 'div'}
_INT_ARITH = frozenset({'add', 'sub', 'mul'})
_COMPARE: ta.Mapping[int, str] = {0: 'lt', 1: 'le', 2: 'eq', 3: 'ne', 4: 'gt', 5: 'ge'}

_COMPACT_LIMIT = 1 << 30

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

_ZERO = 0.0  # (a float object to read a number that means nothing out of)

# Instructions this code never runs: the frame is the interpreter's from there on. CLEANUP_THROW is the handler of an
# exception thrown into a suspended `yield from` or `await` - which only a throw() or a close() reaches, and those are
# the interpreter's (docs/61).
_INTERPRETED = frozenset({'CLEANUP_THROW'})

# the instructions whose typed forms stand behind guards on what the profile or a plan said - the ones a storm can
# name, and that are then lifted as themselves
_SPECULATED = frozenset({
    'LOAD_ATTR',
    'LOAD_SPECIAL',
    'LOAD_SUPER_ATTR',
    'STORE_ATTR',
    'DELETE_ATTR',
    'STORE_SUBSCR',
    'LOAD_GLOBAL',
    'CALL',
    'CALL_KW',
    'BINARY_OP',
    'COMPARE_OP',
    'CONTAINS_OP',
    'BUILD_MAP',
    'TO_BOOL',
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

_MAX_INLINE_DEPTH = 4
_MAX_INLINE_INSTRS = 84
_MAX_INLINE_INSTRS_WRAPPER = 130
_MAX_INLINE_SOFT_INSTRS = 48
_MAX_INLINE_LIFTED_OPS = 85
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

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

_CO_NOT_PLAIN = 0x20 | 0x80 | 0x100 | 0x200  # generators, coroutines of each kind


def _called_as_type(cls: type) -> bool:
    """Whether `cls`'s metaclass calls it as `type` does (no custom `__call__` above `type`)."""

    meta_mro = ta.cast('tuple[type, ...]', type(cls).__mro__)
    return all('__call__' not in k.__dict__ for k in meta_mro if k is not type and k is not object)


def _returns_only_none(decoded: DecodedCode, code: types.CodeType) -> bool:
    """Whether every RETURN_VALUE in `decoded` is immediately preceded in its block by `LOAD_CONST None`."""

    consts = code.co_consts
    for block in decoded.blocks:
        for i, ins in enumerate(block.instrs):
            if ins.opinfo.name != 'RETURN_VALUE':
                continue
            if i == 0:
                return False
            prev = block.instrs[i - 1]
            if prev.opinfo.name != 'LOAD_CONST' or consts[prev.oparg] is not None:
                return False
    return True


class _Exit(ta.NamedTuple):
    """One way out of a spliced body: where it returns."""

    block: Block    # the block it has got to
    state: State   # the body's state there
    held: Inline   # what the body holds there
    result: Entry


@dc.dataclass()
class _Arrival:
    block: Block  # the edge's own block: where its phi values are made
    state: State


@dc.dataclass()
class _Join:
    arrivals: list[_Arrival] = dc.field(default_factory=list)
    # (None: the entry is one constant whichever way the block is entered - it is that, and no phi)
    stack_phis: list[Phi | None] = dc.field(default_factory=list)
    local_phis: dict[int, Phi] = dc.field(default_factory=dict)
    live_phis: dict[int, Phi] = dc.field(default_factory=dict)  # (the flags of locals not pending every way in)
    entry_locals: list[Local] = dc.field(default_factory=list)
    opened: bool = False


@dc.dataclass()
class _BodyArrival:
    block: Block
    state: State
    ctx: Inline


@dc.dataclass()
class _BodyJoin:
    arrivals: list[_BodyArrival] = dc.field(default_factory=list)
    stack_phis: list[Phi | None] = dc.field(default_factory=list)
    local_phis: dict[int, Phi] = dc.field(default_factory=dict)
    deferred_phis: list[Phi | None] = dc.field(default_factory=list)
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
            calls: CallPlans = NO_CALL_PLANS,
            plan_callee: ta.Callable[
                [types.CodeType, Profile, DecodedCode], tuple[CallPlans, tuple[object, ...]],
            ] | None = None,
            spliced: SplicedSites = NO_SPLICED_SITES,
            recording: Recording | None = None,
            speculates: bool = True,
            runnable: ta.Callable[[DecodedInstr], bool] | None = None,
            calls_python: ta.Callable[[DecodedInstr], bool] | None = None,
    ) -> None:
        super().__init__()
        # an instruction left as it is: whether the lowering can run it at all (None: any), and whether it is a
        # call of Python's, after which a debugger is asked after as after a call of the graph's (None: the
        # lowering asks)
        self._runnable = runnable
        self._calls_python = calls_python

        # what the engine says of the sites whose bodies are spliced in: counted, quiet (tracking.SplicedSites)
        self._spliced = spliced

        # The instructions, by offset, whose typed forms kept leaving for the interpreter in code made before (the
        # engine's storms name them): each stays itself, whatever the profile says of it. A call so named is a call
        # - no body spliced in; a loop whose first instruction is so named carries no local as a machine number
        # (the guard on the way round is what left).
        self._despecialized = frozenset(despecialize)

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
        # instructions lifted already, with the one before them (by offset): the lifter passes them over
        # instructions lifted with the one before them (`take`): by the code they are of, and their offset
        self._taken: set[tuple[types.CodeType, int]] = set()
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
        self._landings: dict[int, tuple[str, str]] = {}
        self._landing_entries: dict[str, Block] = {}

        self._by_label = {b.label: b for b in decoded.blocks}
        self._ordered = sorted(decoded.instrs, key=lambda i: i.offset)
        self._at = {instr.offset: at for at, instr in enumerate(self._ordered)}

        self._graph: Graph = None  # type: ignore[assignment]
        self._blocks: dict[str, Block] = {}
        self._preds: dict[str, int] = {}
        self._phi_home: dict[Phi, str] = {}  # a phi -> the block it is of (its label)
        self._entry_states: dict[str, State] = {}
        self._joins: dict[str, _Join] = {}
        # a loop's first block -> the locals the loop's blocks store to: the kind of machine number every store to it
        # looks to be of, or None
        self._loops: dict[str, dict[int, Rep | None]] = {}
        self._cur: Block = None  # type: ignore[assignment]
        self._state: State = None  # type: ignore[assignment]

        # where each instruction of the code being lifted is: offset -> (its block, its index there). Of one
        # decoded code at a time - the function's own, or a spliced body's - and held with it.
        self._sites_of: DecodedCode | None = None
        self._sites: dict[int, tuple[DecodedBlock, int]] = {}
        self._attributes = AttributeRules(self)
        self._calls = CallRules(self, calls)
        self._plan_callee = plan_callee
        self._callee_plans: dict[types.CodeType, tuple[CallPlans, tuple[object, ...]]] = {}
        self._leaves = LeafRules(self)
        self._builtins = BuiltinRules(self)
        # what this compile's code records (profiling.recording): a `Record` before each instruction a probe watches
        self._recorder = Recorder(self, recording) if recording is not None and recording.probes else None

    # what a rule works through (Lifting)

    @property
    def state(self) -> State:
        return self._state

    @property
    def code(self) -> types.CodeType:
        return self._code

    @property
    def profile(self) -> Profile:
        return self._profile

    @property
    def inline(self) -> Inline | None:
        return self._inline

    @property
    def observed(self) -> bool:
        return self._observed

    def emit(self, op: Op) -> Op:
        return self._emit(op)

    def frame_state(self, instr: DecodedInstr, *, next_instr: DecodedInstr | None = None) -> FrameState:
        return self._frame_state(instr, next_instr=next_instr)

    def guard_type(self, v: Value, cls: type, version: int, state: FrameState) -> None:
        self._guard_type(v, cls, version, state)

    def known_type(self, v: Value) -> type | None:
        fact = self._state.types.get(v)
        return fact.cls if fact is not None else v.type

    def taken_for(self, entry: Entry, profiled: type | None) -> type | None:
        return self._guess(entry, profiled)

    def as_object(self, entry: Entry) -> Entry:
        return self._boxed(entry)

    def int_of(self, entry: Entry, state: FrameState) -> Value:
        return self._int_of(entry, state)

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

    def call_out(self, *, quiet: bool = False, skip_top: int = 0) -> None:
        if not quiet:
            self._state.clear_types()
        if self._inline is not None:
            self._inline.callouts += 1
            if self._inline.in_loop:
                self._inline.loop_callouts += 1
            self._materialize_stack(skip_top=skip_top)
            return
        self._materialize_locals()
        self._materialize_stack(skip_top=skip_top)

    def runs_no_python(self, instr: DecodedInstr) -> bool:
        return self._runs_no_python(instr)

    def ran_python(self, then: DecodedInstr) -> None:
        self._state.clear_types()
        if self._inline is not None:
            self._inline.done = True
            self._inline.ran_python = True
            return
        self._ran_python(then)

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
            exc_name for exc_name, exc_cls in self._ELIDABLE_EXCS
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
                    if handler_cannot_see(self._decoded, h, self._code.co_names, exc_name):
                        # (handler match's first block branches to re-raise when taken, else into body)
                        self._landings[h.target] = (entry.successors[1], exc_name)
                        break

    def landing(self, instr: DecodedInstr, state: FrameState, exc_name: str = 'AttributeError') -> Landing | None:
        h = instr.handler
        if self._inline is not None or h is None:
            return None
        found = self._landings.get(h.target)
        if found is None or found[1] != exc_name:
            return None
        exc_cls = AttributeError if exc_name == 'AttributeError' else KeyError
        globals_, builtins_ = check.not_none(self._dicts)
        self._emit(GuardGlobal(
            global_name=exc_name, obj=exc_cls, globals=globals_, builtins=builtins_, own=True,
            state=state))
        return Landing(
            entry=self._landing_entries[found[0]],
            level=h.level,
            lasti=instr.offset if h.lasti else None,
        )

    def skip(self, instr: DecodedInstr) -> None:
        self._null_done = (self._code, instr.offset)

    def _site(self, instr: DecodedInstr) -> tuple[DecodedBlock, int] | None:
        """The block `instr` is in, and where in it."""

        decoded = self._decoded
        if self._sites_of is not decoded:
            self._sites_of = decoded
            self._sites = {i.offset: (block, k) for block in decoded.blocks for k, i in enumerate(block.instrs)}
        block, k = self._sites[instr.offset]
        return (block, k) if block.instrs[k] is instr else None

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

    def _number_fed(self, store: DecodedInstr) -> Rep | None:
        """What kind of machine number the instruction laid out before a store leaves, going by the profile."""

        at = self._at[store.offset]
        if at == 0:
            return None
        prev = self._ordered[at - 1]
        if prev.opinfo.name != 'BINARY_OP' or (op := _ARITH.get(prev.oparg)) is None:
            return None
        seen = self._profile.operand_types(prev.offset)
        if seen is None or len(seen) != 2 or not set(seen) <= {int, float}:
            return None
        if float in seen:
            return Rep.FLOAT
        return Rep.INT if op in _INT_ARITH else None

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
        for header, body in members.items():
            found: dict[int, Rep | None] = {}

            def note(index: int, rep: Rep | None) -> None:
                found[index] = rep if found.get(index, rep) is rep else None  # noqa: B023

            for label in body:
                for instr in self._by_label[label].instrs:
                    name = instr.opinfo.name
                    if name in _STORES:
                        note(_STORES[name](instr.oparg), self._number_fed(instr))
                        if name == 'STORE_FAST_STORE_FAST':
                            note(instr.oparg & 15, None)  # (the second value down: nothing is read off for it)
                    elif name in _SLOT_WRITERS:
                        note(instr.oparg, None)
                    elif name in _LOCAL_WRITERS:
                        for index in range(self._nlocalsplus):
                            note(index, None)
            if self._observed or any(
                    self._by_label[label].instrs[-1].opinfo.control == 'yield' or
                    label in self._handlers or label in self._landing_entries or
                    any(lbl == label for lbl, _ in self._landings.values())
                    for label in body
            ):
                # The loop is left and come back into - a generator's, at a yield; any, at a handler. Its first
                # block is no longer the one way in, and what was known before the loop is not known where it is
                # come back into. No local is taken to be on the way back what it was on the way in: each is a
                # phi, or read from the frame.
                for index in range(self._nlocalsplus):
                    found.setdefault(index, None)
            if self._by_label[header].instrs[0].offset in self._despecialized:
                found = dict.fromkeys(found)  # (stored to in the loop, and that is all that is said of each)
            self._loops[header] = found

    # emitting

    def _emit(self, op: Op, *, block: Block | None = None) -> Op:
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
        ctx = self._inline
        if ctx is not None:
            # in a body spliced in: the frame at the call, and the references the body holds
            own = [*ctx.deferred, *(ta.cast(Value, st.locals[i]) for i in sorted(ctx.owned_locals))]
            own += [e.value for e in st.stack if e.owned and e.value.rep is Rep.REF]
            own += self._virtual_drops(st.stack)
            if ctx.resumed is None:
                return replace(ctx.call_state, drops=(*ctx.call_state.drops, *own))
            # ... and, where the body can say so, where it has got to: the callee's own frame at `instr`
            if any(v is not UNBOUND and not isinstance(v, Value) for v in st.locals):
                raise NotInlinedError('a local of the body that is not a value')
            callee = CalleeFrame(
                ctx.func,
                instr,
                tuple(v if isinstance(v, Value) else None for v in st.locals),
                tuple(StackEntry(e.value, e.owned, e.local) for e in st.stack),
                ctx.resumed,
                ctx.done or (ctx.parent_frame is not None and ctx.parent_frame.done),
                ctx.window,
                ctx.quiet,
                ctx.parent_frame,
                next_instr.resume_offset if next_instr is not None else -1,
                False,
                ctx.ctor_inst,
            )
            return replace(ctx.call_state, drops=(*ctx.call_state.drops, *own), callee=callee)
        return FrameState(
            instr,
            tuple(StackEntry(e.value, e.owned, e.local) for e in st.stack),
            tuple((i, ta.cast(Value, v)) for i, v in enumerate(st.locals) if is_pending(v)),
            tuple((i, flag) for i, flag in sorted(st.live.items()) if is_pending(st.locals[i])),
            tuple(self._virtual_drops(st.stack)),
        )

    # values

    def _box_number(self, v: Value, *, block: Block | None = None, state: State | None = None) -> Value:
        st = state if state is not None else self._state
        if v.rep is Rep.INT:
            box = self._emit(BoxInt(args=[v]), block=block)
            st.ints[box] = v
        else:
            box = self._emit(BoxFloat(args=[v]), block=block)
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
            obj = self._emit(MaterializeLocal(index=index, args=[v, flag]), block=block)
            st.locals[index] = None
            return obj
        if self._inline is not None:
            obj = self._box_number(v, block=block, state=st)  # (no slot: the body's local holds the object)
            self._inline.owned_locals.add(index)
        else:
            obj = self._emit(
                MaterializeLocal(index=index, args=[v], type=int if v.rep is Rep.INT else float), block=block)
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
            return Entry(self._emit(BuildEmptyDict(), block=block), owned=True)
        if isinstance(v, VirtualTuple):
            if not v.args:
                return Entry(self._emit(Const(obj=(), type=tuple), block=block), owned=False)
            elems = [self._boxed(Entry(a, owned=False), block=block, state=st) for a in v.args]
            made = self._emit(
                BuildTuple(args=[e.value for e in elems], owned=tuple(e.owned for e in elems)),
                block=block,
            )
            return Entry(made, owned=True)
        if v.rep is Rep.REF:
            return entry
        if v.rep in NUMBERS:
            return Entry(self._box_number(v, block=block, state=st), owned=True)
        return Entry(self._emit(BoxBool(args=[v]), block=block), owned=False)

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
        dup = self._emit(Dup(args=[v], type=v.type), block=block)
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
            twin = self._emit(ConstInt(value=v.obj))
        else:
            twin = self._emit(UnboxInt(args=[v], state=state))
        self._state.ints[v] = twin
        return twin

    def _int_to_float(self, v: Value) -> Value:
        if isinstance(v, ConstInt):
            # (a float object to read the double out of: converted where the code runs, the back end would make
            # the constant a datum of its own - and the code has nowhere to keep one)
            obj = float(v.value)
            self._graph.pins.append(obj)
            return self._emit(ConstFloat(obj=obj))
        return self._emit(IntToFloat(args=[v]))

    def _float_of(self, entry: Entry, taken_for: type | None, state: FrameState) -> Value:
        v = entry.value
        if v.rep is Rep.FLOAT:
            return v
        if v.rep is Rep.INT:
            return self._int_to_float(v)
        twin = self._state.floats.get(v)
        if twin is not None:
            return twin
        if taken_for is int:  # (a mixed operation's int operand: exactly a double, in the compact range)
            return self._int_to_float(self._int_of(entry, state))
        if isinstance(v, Const) and type(v.obj) is float:
            twin = self._emit(ConstFloat(obj=v.obj))
        else:
            twin = self._emit(UnboxFloat(args=[v], state=state))
        self._state.floats[v] = twin
        return twin

    def _release_number(self, entry: Entry) -> None:
        if entry.owned and entry.value.rep is Rep.REF:
            self._emit(Close(args=[entry.value]))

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
        op = ta.cast(Generic, self._emit(Generic(
            instr=instr,
            args=[e.value for e in st.stack[len(st.stack) - n_in:]],
            state=self._frame_state(instr),
            rep=Rep.BOOL if oi.control == 'branch' else None,
        )))
        del st.stack[len(st.stack) - n_in:]
        base = len(st.stack)
        for j in range(n_out):
            st.stack.append(Entry(self._emit(LoadStack(depth=base + j)), owned=True))
        if oi.name in _LOCAL_WRITERS:
            st.locals = [None] * len(st.locals)
            st.live.clear()
            st.needs_frame_guard = False
        if not quiet and oi.control == 'next':
            after = then if then is not None else self._after(instr)
            if self._calls_python is not None and self._calls_python(instr):
                self._emit(CheckBreaker(instr=instr, state=self._frame_state(after)))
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

    def _ran_python(self, then: DecodedInstr, *, block: Block | None = None, state: State | None = None) -> None:
        """
        Python may have run, with the frame in order and the whole operand stack in it: it may have written a local
        through `f_locals`. See `_observed` for the two things done about it.
        """

        st = state if state is not None else self._state
        if self._observed:
            self._forget(block=block, state=state)
        elif self._rereads and self._forget_locals(st):
            st.needs_frame_guard = False
        elif (
                block is None and self._inline is None and not st.live and
                not any(is_pending(v) for v in st.locals) and not any(e.local is not None for e in st.stack)
        ):
            # Defer GuardNoFrameObject until a cached local is actually read, a droppable store relies on it, or a
            # multi-predecessor join merges it: eliminates back-to-back frame guards across consecutive calls and
            # trailing guards right before return.
            st.needs_frame_guard = True
        else:
            self._guard_frame(then, block=block, state=st)

    def _flush_frame_guard(self, instr: DecodedInstr) -> None:
        st = self._state
        if st.needs_frame_guard:
            st.needs_frame_guard = False
            self._guard_frame(instr)

    def _guard_cached_locals(self, instr: DecodedInstr, *indices: int) -> None:
        st = self._state
        if st.needs_frame_guard and any(st.locals[i] is not None for i in indices):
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

        if st.live or any(st.number(v) is not None for v in st.locals) or any(e.local is not None for e in st.stack):
            return False
        st.locals = [None] * len(st.locals)
        return True

    def _forget(self, *, block: Block | None = None, state: State | None = None) -> None:
        """Nothing is known of the frame but what it holds: every local, and every stack entry, is read again."""

        st = state if state is not None else self._state
        st.locals = [None] * len(st.locals)
        st.live.clear()
        st.needs_frame_guard = False
        st.stack = [
            # (whatever kind of reference the slot holds is the stack's to give up: giving up a borrow is nothing)
            Entry(self._emit(LoadStack(depth=depth), block=block), owned=True)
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
        self._emit(GuardNoFrameObject(state=self._frame_state(then, state)), block=block)

    def _load_fast(self, index: int, *, borrow: bool, instr: DecodedInstr | None = None) -> None:
        st = self._state
        ctx = self._inline
        if ctx is not None:
            if index in ctx.maybe_unbound:
                raise NotInlinedError('maybe unbound local')
            cur = st.locals[index]
            if not isinstance(cur, Value):
                raise NotInlinedError('unbound local')
            if cur.rep is not Rep.REF or borrow:
                st.stack.append(Entry(cur, owned=False))
            else:
                st.stack.append(Entry(self._owned(Entry(cur, owned=False)), owned=True))
            return
        if st.needs_frame_guard and st.locals[index] is not None:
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
            cur = st.locals[index] = self._emit(LoadLocal(index=index))
        if borrow:
            st.stack.append(Entry(cur, owned=False))
        else:
            st.stack.append(Entry(self._owned(Entry(cur, owned=False)), owned=True))

    def _load_fast_and_clear_in_body(self, index: int) -> bool:
        ctx = self._inline
        if ctx is None:
            return False
        st = self._state
        if index in ctx.maybe_unbound:
            raise NotInlinedError('LOAD_FAST_AND_CLEAR of maybe_unbound local')
        cur = st.locals[index]
        if cur is UNBOUND:
            st.stack.append(Entry(self._emit(Null()), owned=False))
        elif isinstance(cur, Value):
            was_owned = index in ctx.owned_locals
            ctx.owned_locals.discard(index)
            st.stack.append(Entry(cur, owned=was_owned))
        else:
            raise NotInlinedError('LOAD_FAST_AND_CLEAR')
        st.locals[index] = UNBOUND
        return True

    def _store_fast(self, index: int, *, instr: DecodedInstr | None = None) -> Value | None:
        """
        Store the top of the stack to a local. The result is the reference the local held, where giving that up may
        run something: the caller's to release, when the instruction's stores are all made.
        """

        st = self._state
        ctx = self._inline
        if ctx is None and st.needs_frame_guard and st.droppable(st.locals[index]):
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
            if isinstance(entry.value, Null) or (
                    isinstance(entry.value, Phi) and
                    all(isinstance(x, Null) or x is entry.value for x in entry.value.incoming)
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
        if entry.value.rep in NUMBERS and entry.local is None and old_safe and (
                is_pending(old) or sum(1 for v in st.locals if is_pending(v)) < _MAX_NUMBER_LOCALS):
            # stays a machine number: nothing is boxed and nothing stored - the slot keeps what it shows, whose
            # release runs nothing whenever it comes
            st.locals[index] = entry.value
            return None
        value = self._owned(entry)
        st.locals[index] = value
        if old_safe:
            self._emit(StoreLocal(index=index, args=[value]))
            return None
        return self._emit(SwapLocal(index=index, args=[value]))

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
            if self.known_type(v) in NO_FINALIZER or v in st.ints or v in st.floats:
                self._emit(Close(args=[v]))  # (runs nothing)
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
                self._emit(Release(args=refs[at:], state=state, at=instr, observed=False))
            self._inline.done = True
            self._inline.ran_python = True
            st.clear_types()
            return
        if self._observed:
            self._materialize_locals()
            self._materialize_stack()
        state = self._frame_state(then if then is not None else self._after(instr))
        for at in range(len(refs)):
            self._emit(Release(args=refs[at:], state=state, at=instr, observed=self._observed))
        st.clear_types()  # (Python may have run)
        if self._observed:
            self._forget()

    def _pop_top(self, instr: DecodedInstr) -> None:
        st = self._state
        entry = st.stack.pop()
        if not entry.owned or entry.value.rep is not Rep.REF:
            pass
        elif self._type_of(entry) in NO_FINALIZER:
            self._emit(Close(args=[entry.value]))
        else:
            self._release(instr, [entry.value])

    def _binary_op(self, instr: DecodedInstr) -> None:
        st = self._state
        op = _ARITH.get(instr.oparg)
        if op is None:
            if instr.oparg != SUBSCR or not self._builtins.subscript(instr):
                self._as_itself(instr)
            return
        left, right = st.stack[-2], st.stack[-1]
        profiled = self._profile.operand_types(instr.offset) or (None, None)
        lt, rt = self._guess(left, profiled[0]), self._guess(right, profiled[1])
        state = self._frame_state(instr)
        result: Value
        if lt is int and rt is int and op in _INT_ARITH:
            result = self._emit(IntBinary(
                op=op, args=[self._int_of(left, state), self._int_of(right, state)], state=state))
        elif {lt, rt} <= {int, float} and float in (lt, rt):
            result = self._emit(FloatBinary(
                op=op, args=[self._float_of(left, lt, state), self._float_of(right, rt, state)], state=state))
        else:
            self._as_itself(instr)
            return
        del st.stack[-2:]
        self._release_number(left)
        self._release_number(right)
        st.stack.append(Entry(result))

    def _compare_op(self, instr: DecodedInstr) -> None:
        st = self._state
        cond = _COMPARE.get(instr.oparg >> 5)
        left, right = st.stack[-2], st.stack[-1]
        profiled = self._profile.operand_types(instr.offset) or (None, None)
        lt, rt = self._guess(left, profiled[0]), self._guess(right, profiled[1])
        state = self._frame_state(instr)
        result: Value
        if cond is not None and lt is int and rt is int:
            result = self._emit(IntCompare(cond=cond, args=[self._int_of(left, state), self._int_of(right, state)]))
        elif cond is not None and {lt, rt} <= {int, float} and float in (lt, rt):
            result = self._emit(FloatCompare(
                cond=cond, args=[self._float_of(left, lt, state), self._float_of(right, rt, state)]))
        elif cond in ('eq', 'ne') and lt is str and rt is str and self._strs(left, right, state):
            # two strs, equal or not (docs/86): a flag, the operands where they are - and giving a str up runs
            # nothing
            result = self._emit(StrEqual(negate=cond == 'ne', args=[left.value, right.value]))
        elif (
                cond in ('eq', 'ne') and lt is not None and lt is rt and lt not in (int, float, str) and
                getattr(lt, '__eq__', None) is object.__eq__ and getattr(lt, '__ne__', None) is object.__ne__ and
                left.value.rep is Rep.REF and left.local is None and
                right.value.rep is Rep.REF and right.local is None and
                not isinstance(left.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                not isinstance(right.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                (ver := _rt.type_version(lt))
        ):
            # Two instances of a single type whose __eq__/__ne__ is object's identity comparison (e.g. enum.Enum).
            if self._type_of(left) is not lt:
                self._guard_type(left.value, lt, ver, state)
            if self._type_of(right) is not lt:
                self._guard_type(right.value, lt, ver, state)
            same = self._emit(IsSame(args=[left.value, right.value]))
            result = self._emit(BoolNot(args=[same])) if cond == 'ne' else same
            del st.stack[-2:]
            st.stack.append(Entry(result))
            self._release(instr, [e.value for e in (left, right) if e.owned])
            return
        elif self._inline is not None and self.can_call_out(instr):
            self.call_out()
            left, right = st.stack[-2], st.stack[-1]
            as_bool = bool(instr.oparg & 16)
            then = self._after(instr)
            result = self._emit(Compare(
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
        else:
            self._as_itself(instr)
            return
        del st.stack[-2:]
        self._release_number(left)
        self._release_number(right)
        st.stack.append(Entry(result))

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
        if load.opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or \
                (merge.opinfo.name, merge.oparg) != ('DICT_MERGE', 1) or call.opinfo.name != 'CALL_FUNCTION_EX':
            return False
        st = self._state
        state = self._frame_state(instr)  # (the interpreter's, should it take over: about to make the dict)
        if self._inline is not None:
            cur = st.locals[load.oparg]
            if not isinstance(cur, VirtualEmptyDict):
                return False
        else:
            if not (self._code.co_flags & _CO_VARKEYWORDS):
                return False
            varkw_idx = self._code.co_argcount + self._code.co_kwonlyargcount + bool(self._code.co_flags & _CO_VARARGS)
            if load.oparg != varkw_idx:
                return False
        self._load_fast(load.oparg, borrow=True, instr=instr)
        entry = st.stack.pop()
        if entry.value.rep is not Rep.REF or entry.local is not None or isinstance(entry.value, VirtualTuple):
            return False
        if not isinstance(entry.value, VirtualEmptyDict):
            self._emit(GuardEmptyDict(args=[entry.value], state=state))
        st.stack.append(Entry(self._emit(Null())))
        self.take(load)
        self.take(merge)
        return True

    def _strs(self, left: Entry, right: Entry, state: FrameState) -> bool:
        """Hold two operands to being exactly strs - a guard for each not known to be one. False: not here."""

        version = _rt.type_version(str)
        if not version or any(e.value.rep is not Rep.REF or e.local is not None for e in (left, right)):
            return False
        for entry in (left, right):
            if self._type_of(entry) is not str:
                self._guard_type(entry.value, str, version, state)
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
        elif name == 'LOAD_FAST_BORROW':
            self._load_fast(arg, borrow=True, instr=instr)
        elif name == 'LOAD_FAST':
            self._load_fast(arg, borrow=False, instr=instr)
        elif name == 'LOAD_FAST_BORROW_LOAD_FAST_BORROW':
            self._guard_cached_locals(instr, arg >> 4, arg & 15)
            self._load_fast(arg >> 4, borrow=True, instr=instr)
            self._load_fast(arg & 15, borrow=True, instr=instr)
        elif name == 'LOAD_FAST_LOAD_FAST':
            self._guard_cached_locals(instr, arg >> 4, arg & 15)
            self._load_fast(arg >> 4, borrow=False, instr=instr)
            self._load_fast(arg & 15, borrow=False, instr=instr)
        elif name == 'LOAD_FAST_AND_CLEAR' and self._load_fast_and_clear_in_body(arg):
            pass
        elif name == 'STORE_FAST':
            self._release(instr, [self._store_fast(arg, instr=instr)])
        elif name == 'STORE_FAST_STORE_FAST':
            if self._inline is None and st.needs_frame_guard and (
                    st.droppable(st.locals[arg >> 4]) or st.droppable(st.locals[arg & 15])):
                self._flush_frame_guard(instr)
            self._release(instr, [self._store_fast(arg >> 4, instr=instr), self._store_fast(arg & 15, instr=instr)])
        elif name == 'STORE_FAST_LOAD_FAST':
            if self._inline is None and st.needs_frame_guard and (
                    st.droppable(st.locals[arg >> 4]) or st.locals[arg & 15] is not None):
                self._flush_frame_guard(instr)
            old = self._store_fast(arg >> 4, instr=instr)
            self._load_fast(arg & 15, borrow=False, instr=instr)
            self._release(instr, [old])
        elif name == 'LOAD_CONST':
            obj = self._code.co_consts[arg]
            st.stack.append(Entry(self._emit(Const(obj=obj, type=type(obj)))))
        elif name == 'LOAD_SMALL_INT':
            st.stack.append(Entry(self._emit(Const(obj=arg, type=int))))
        elif name == 'PUSH_NULL':
            st.stack.append(Entry(self._emit(Null())))
        elif name == 'BUILD_MAP' and self._no_keywords(instr):
            pass
        elif name == 'COPY_FREE_VARS':
            if self._inline is None and arg > 0:
                self._emit(CopyFreeVars(count=arg, base=self._nlocalsplus - arg))
        elif name == 'BUILD_TUPLE' and self._builtins.classes_asked_about(instr):
            pass
        elif name in ('BUILD_TUPLE', 'BUILD_LIST', 'BUILD_SET', 'BUILD_MAP', 'BUILD_STRING', 'BUILD_SLICE') and \
                self._build_container(instr):
            pass
        elif name == 'UNPACK_SEQUENCE' and self._builtins.unpack_sequence(instr):
            pass
        elif name == 'LIST_APPEND' and self._builtins.list_append(instr):
            pass
        elif name in ('POP_TOP', 'POP_ITER', 'END_FOR'):
            self._pop_top(instr)
        elif name == 'COPY':
            entry = st.stack[-arg]
            if entry.value.rep is Rep.BOOL:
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
        elif name == 'COMPARE_OP':
            self._compare_op(instr)
        elif name == 'CONTAINS_OP' and self._builtins.contains(instr):
            pass
        elif name == 'GET_ITER' and self._builtins.get_iter(instr):
            pass
        elif name == 'TO_BOOL' and (self._to_bool(instr) or self._builtins.truth(instr)):
            pass
        elif name == 'IS_OP' and self._is_op(instr):
            pass
        elif name == 'UNARY_NOT' and st.stack[-1].value.rep is Rep.BOOL:
            top_v = st.stack[-1].value
            if isinstance(top_v, ConstBool):
                st.stack[-1] = Entry(self._emit(ConstBool(value=not top_v.value)))
            else:
                st.stack[-1] = Entry(self._emit(BoolNot(args=[top_v])))
        else:
            self._as_itself(instr)

    def _build_container(self, instr: DecodedInstr) -> bool:
        st = self._state
        opname = instr.opinfo.name
        n = instr.oparg
        if opname == 'BUILD_TUPLE' and n == 0:
            st.stack.append(Entry(self._emit(Const(obj=(), type=tuple))))
            return True
        if opname == 'BUILD_MAP' and n == 0:
            st.stack.append(Entry(self._emit(BuildEmptyDict()), owned=True))
            return True
        if opname in ('BUILD_TUPLE', 'BUILD_LIST') and n <= 8 and len(st.stack) >= n:
            if n == 0:
                made = self._emit(BuildList(args=[], owned=()))
                st.stack.append(Entry(made, owned=True))
                return True
            taken = [self._boxed(e) for e in st.stack[len(st.stack) - n:]]
            del st.stack[len(st.stack) - n:]
            op_cls = BuildTuple if opname == 'BUILD_TUPLE' else BuildList
            made = self._emit(op_cls(
                args=[e.value for e in taken],
                owned=tuple(e.owned for e in taken),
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
        made = self._emit(MakeContainer(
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
        if left.value.rep is Rep.BOOL or isinstance(left.value, (VirtualTuple, VirtualEmptyDict)):
            left = self._boxed(left)
        if right.value.rep is Rep.BOOL or isinstance(right.value, (VirtualTuple, VirtualEmptyDict)):
            right = self._boxed(right)
        if left.value.rep is not Rep.REF or right.value.rep is not Rep.REF:
            return False  # (a machine number has no object to be the same as another: the instruction makes one)
        del st.stack[-2:]
        if isinstance(left.value, Const) and isinstance(right.value, Const):
            flag = self._emit(ConstBool(value=(left.value.obj is right.value.obj) ^ bool(instr.oparg & 1)))
        else:
            flag = self._emit(IsSame(args=[left.value, right.value]))
            if instr.oparg & 1:
                flag = self._emit(BoolNot(args=[flag]))
        st.stack.append(Entry(flag))
        self._release(instr, [entry.value for entry in (left, right) if entry.owned])
        return True

    def _to_bool(self, instr: DecodedInstr) -> bool:
        """TO_BOOL of what is a bool already (TO_BOOL_BOOL): known to be one, or seen to be and asked."""

        st = self._state
        top = st.stack[-1]
        if isinstance(top.value, Const) and type(top.value.obj) is bool:
            st.stack[-1] = Entry(self._emit(ConstBool(value=top.value.obj)))
            return True
        if self._type_of(top) is bool:
            return True
        seen = self._profile.operand_types(instr.offset)
        if not seen or seen[0] is not bool or top.value.rep is not Rep.REF or top.local is not None:
            return False
        flag = self._emit(BoolOf(args=[top.value], state=self._frame_state(instr)))
        st.stack[-1] = Entry(flag)  # (True and False are nobody's to count: the reference is simply dropped)
        return True

    # objects

    def _guard_type(self, v: Value, cls: type, version: int, state: FrameState) -> None:
        st = self._state
        if st.types.get(v) == TypeFact(cls, version):
            return
        self._emit(GuardType(args=[v], cls=cls, version=version, state=state))
        st.types[v] = TypeFact(cls, version)
        self._graph.pins.append(cls)

    def _load_deref(self, instr: DecodedInstr) -> bool:
        """
        LOAD_DEREF: what the cell in the local's slot holds, a new reference taken as an instance value's is - the
        value read, counted, and seen to be the cell's still. An empty cell is the interpreter's to say so.
        """

        if self._inline is not None:
            return self._load_free(instr, self._inline)
        cell = self._emit(LoadLocal(index=instr.oparg))  # (the cell itself: its slot holds it for the frame's life)
        value = self._emit(LoadField(
            args=[cell], offset=_CELL_REF, valid_offset=0, state=self._frame_state(instr)))
        self._state.stack.append(Entry(value, owned=True))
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
        closure = body.func.__closure__
        at = instr.oparg - (code.co_nlocals + len(code.co_cellvars))
        if closure is None or not 0 <= at < len(closure):
            return False
        cell = closure[at]
        self._graph.pins.append(cell)
        state = self._frame_state(instr)
        try:
            held = cell.cell_contents
        except ValueError:
            return False  # (empty: the interpreter's to say so)
        if is_definition(held):
            self._emit(GuardCell(cell=cell, obj=held, state=state))
            self._graph.pins.append(held)
            self._state.stack.append(Entry(self._emit(Const(obj=held, type=fixed_type(held)))))
            return True
        where = self._emit(Const(obj=cell))
        value = self._emit(LoadField(args=[where], offset=_CELL_REF, valid_offset=0, state=state))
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
        found = globals_.get(name, builtins_.get(name))
        if (
                self._watched and
                is_definition(found) and
                type(globals_) is dict and
                type(builtins_) is dict and
                _rt.global_watch_available()
        ):
            # A definition, in code compiled for these dicts: no instruction run on the frame at all. The guard
            # asks the name's watched cell whether it is still this object - a load and a comparison - and leaves
            # to the interpreter, which reads the name itself, where it is not. Only for definitions: a global the
            # program keeps assigning would leave every time (and the generic read below serves it).
            st = self._state
            self._emit(GuardGlobal(
                global_name=name, obj=found, globals=globals_, builtins=builtins_, own=True,
                state=self._frame_state(instr)))
            self._graph.pins.append(found)
            st.stack.append(Entry(self._emit(Const(obj=found, type=fixed_type(found)))))
            if instr.oparg & 1:
                st.stack.append(Entry(self._emit(Null())))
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
            value = self._emit(ReadGlobal(
                global_name=name, globals=globals_, builtins=builtins_, own=True, state=self._frame_state(instr)))
            st.stack.append(Entry(value, owned=True))
            if instr.oparg & 1:
                st.stack.append(Entry(self._emit(Null())))
            return True
        if type(found) is not types.FunctionType or not self._plain(found.__code__):
            return False
        self._as_itself(instr)
        st = self._state
        with_null = instr.oparg & 1
        at = len(st.stack) - 1 - with_null
        loaded = st.stack[at].value
        self._emit(GuardIs(args=[loaded], obj=found, state=self._frame_state(self._after(instr))))
        self._graph.pins.append(found)
        self._emit(Close(args=[loaded]))  # (the function is kept alive by this code: nothing is freed)
        st.stack[at] = Entry(self._emit(Const(obj=found, type=type(found))))
        if with_null:
            st.stack[at + 1] = Entry(self._emit(Null()))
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
        globals_ = func.__globals__
        builtins_ = func.__builtins__  # type: ignore[attr-defined]
        if type(globals_) is not dict or type(builtins_) is not dict:
            return False
        name = self._code.co_names[instr.oparg >> 1]
        if name in globals_:
            found = globals_[name]
        elif name in builtins_:
            found = builtins_[name]
        else:
            return False
        st = self._state
        self._emit(GuardGlobal(
            global_name=name, obj=found, globals=globals_, builtins=builtins_, state=self._frame_state(instr)))
        self._graph.pins.extend((found, func))
        st.stack.append(Entry(self._emit(Const(obj=found, type=fixed_type(found)))))
        if instr.oparg & 1:
            st.stack.append(Entry(self._emit(Null())))
        return True

    @staticmethod
    def _plain(code: types.CodeType) -> bool:
        """A function's code is of the kind whose call can be spliced at all (no generator/coroutine, no cellvars)."""

        # (a closure's is: its free variables are read from the cells of the function the body is of - which is
        # known as an object wherever a body is spliced. One that makes cells of its own is not.)
        return not (code.co_flags & _CO_NOT_PLAIN or code.co_cellvars)

    def _splice_profiled_call(
            self,
            instr: DecodedInstr,
            callee: Value,
            recv: Value,
            nargs: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
    ) -> bool:
        """
        Speculatively splice a dynamic callable (e.g. a callback or cached bound method loaded via `LoadField`)
        when `Callees` recorded a single `PyFunctionObject` (directly or as `im_func` of a `PyMethodObject`).
        Rolls back every emitted guard cleanly if the callee is not profitable to splice.
        """

        if isinstance(callee, (Const, Null, VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or \
                callee.rep is not Rep.REF:
            return False
        cal = self._profile.read(Callees, instr.offset)
        if cal is None or cal.func is None:
            return False
        fn = ta.cast(types.FunctionType, cal.func)
        if any(c is fn.__code__ for c in self._code.co_consts) or not self._plain(fn.__code__):
            return False
        st = self._state
        start = self._cur
        ops_mark = len(start.ops)
        pins_mark = len(self._graph.pins)
        blocks_mark = len(self._graph.blocks)
        saved_types = dict(st.types)
        if cal.kind == 'function':
            nparams = nargs if isinstance(recv, Null) else nargs + 1
            self._emit(GuardIs(args=[callee], obj=fn, state=self._frame_state(instr)))
            self.pin(fn)
            if self._splice_function(instr, fn, nparams, window, kwnames=kwnames):
                return True
        elif cal.kind == 'bound' and isinstance(recv, Null):
            m_ver = _rt.type_version(types.MethodType)
            if m_ver:
                gstate = self._frame_state(instr)
                self._guard_type(callee, types.MethodType, m_ver, gstate)
                im_func = self._emit(LoadField(args=[callee], offset=_METHOD_FUNC, valid_offset=0, state=gstate))
                self._emit(GuardIs(
                    args=[im_func], obj=fn, state=replace(gstate, drops=(*gstate.drops, im_func)),
                ))
                self.pin(fn)
                self._emit(Close(args=[im_func]))
                im_self = self._emit(LoadField(args=[callee], offset=_METHOD_SELF, valid_offset=0, state=gstate))
                if self._splice_function(
                        instr, fn, nargs + 1, window, kwnames=kwnames,
                        bound_self_val=im_self, extra_drop=im_self,
                ):
                    return True
        del start.ops[ops_mark:]
        del self._graph.pins[pins_mark:]
        del self._graph.blocks[blocks_mark:]
        st.types = saved_types
        return False

    def _call(self, instr: DecodedInstr) -> bool:
        """CALL of a known function, bound method, or heap class with positional arguments: splice or bind."""

        if not self.can_call_out(instr):
            return False
        st = self._state
        nargs = instr.oparg
        if len(st.stack) < nargs + 2:
            return False
        recv = self.settle(nargs + 1)
        callee = self.settle(nargs + 2)
        if isinstance(callee, VirtualBoundMethod) and isinstance(recv, Null):
            n_in = nargs + 2
            st.stack[-n_in] = Entry(callee.args[0], owned=True)
            st.stack[-n_in + 1] = Entry(callee.args[1], owned=callee.obj_owned)
            return False  # (falls through to CallRules.call -> CALL_FOUND with [func, self, args...])
        if not isinstance(callee, Const):
            return self._splice_profiled_call(instr, callee, recv, nargs, nargs + 2)
        obj = callee.obj
        if type(obj) is types.FunctionType:
            # (callable, self or nothing, the arguments: with a self - a method read off its receiver - it is the first)
            nparams = nargs if isinstance(recv, Null) else nargs + 1
            if self._splice_function(instr, obj, nparams, nargs + 2):
                return True
            code = obj.__code__
            if nparams < code.co_argcount or code.co_kwonlyargcount > 0:
                return self._call_bound(instr, obj, nparams, nargs + 2)
            return False
        if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType and isinstance(recv, Null):
            fn = obj.__func__
            if self._splice_function(instr, fn, nargs + 1, nargs + 2, bound_self=obj.__self__):
                return True
            code = fn.__code__
            if nargs + 1 < code.co_argcount or code.co_kwonlyargcount > 0:
                return self._call_bound(instr, fn, nargs + 1, nargs + 2, bound_self=obj.__self__)
            return False
        if isinstance(obj, type) and isinstance(recv, Null) and not self._calls.has_record(instr.offset):
            return self._call_ctor(instr, callee, obj, nargs, nargs + 2)
        return False

    def _call_kw(self, instr: DecodedInstr) -> bool:
        """CALL_KW of a known function, bound method, or heap class with constant keyword names: splice or bind."""

        if not self.can_call_out(instr):
            return False
        st = self._state
        nargs = instr.oparg
        if len(st.stack) < nargs + 3:
            return False
        kwnames_v = self.settle(1)
        if not isinstance(kwnames_v, Const) or type(kwnames_v.obj) is not tuple:
            return False
        recv = self.settle(nargs + 2)
        callee = self.settle(nargs + 3)
        if not isinstance(callee, Const):
            return self._splice_profiled_call(instr, callee, recv, nargs, nargs + 3, kwnames=kwnames_v.obj)
        obj = callee.obj
        if type(obj) is types.FunctionType:
            nparams = nargs if isinstance(recv, Null) else nargs + 1
            return (
                self._splice_function(instr, obj, nparams, nargs + 3, kwnames=kwnames_v.obj) or
                self._call_bound(instr, obj, nparams, nargs + 3, kwnames=kwnames_v.obj)
            )
        if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType and isinstance(recv, Null):
            fn = obj.__func__
            return (
                self._splice_function(
                    instr, fn, nargs + 1, nargs + 3, kwnames=kwnames_v.obj, bound_self=obj.__self__,
                ) or
                self._call_bound(instr, fn, nargs + 1, nargs + 3, kwnames=kwnames_v.obj, bound_self=obj.__self__)
            )
        if isinstance(obj, type) and isinstance(recv, Null):
            return self._call_ctor(instr, callee, obj, nargs, nargs + 3, kwnames=kwnames_v.obj)
        return False

    def _call_ex(self, instr: DecodedInstr) -> bool:
        """
        CALL_FUNCTION_EX:
        - With VirtualTuple `*args` and empty `**kwargs` (Null or VirtualEmptyDict): splice, compile-time bind,
          or unpack directly into `CallEx(virtual=True)` (zero tuple/dict allocation via `paal_rt_call_vec`).
        - Otherwise: lower to `CallEx(virtual=False)` (`paal_rt_call_ex` fast direct-entry path).
        """

        if not self.can_call_out(instr):
            return False
        st = self._state
        if len(st.stack) < 4:
            return False
        kw_v = self.settle(1)
        args_v = self.settle(2)
        recv_v = self.settle(3)
        func_v = self.settle(4)
        if (
                isinstance(kw_v, (Null, VirtualEmptyDict)) and
                isinstance(args_v, VirtualTuple) and
                isinstance(recv_v, Null)
        ):
            explicit = tuple(args_v.args)
            if isinstance(func_v, Const):
                obj = func_v.obj
                if type(obj) is types.FunctionType:
                    if self._splice_function(instr, obj, len(explicit), 4, explicit_args=explicit):
                        return True
                    if all(a.rep not in NUMBERS for a in explicit) and self._call_bound(
                            instr, obj, len(explicit), 4, explicit_args=explicit):
                        return True
                elif type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType:
                    fn = obj.__func__
                    if self._splice_function(
                            instr, fn, len(explicit) + 1, 4, explicit_args=explicit, bound_self=obj.__self__):
                        return True
                    if all(a.rep not in NUMBERS for a in explicit) and self._call_bound(
                            instr, fn, len(explicit) + 1, 4, explicit_args=explicit, bound_self=obj.__self__):
                        return True
                elif isinstance(obj, type):
                    if self._call_ctor(instr, func_v, obj, len(explicit), 4, explicit_args=explicit):
                        return True
            if (
                    isinstance(func_v, VirtualBoundMethod) and
                    len(explicit) <= 8 and
                    all(a.rep not in NUMBERS for a in explicit)
            ):
                self.call_out(skip_top=4)
                arg_refs = [
                    self._emit(BoxBool(args=[a])) if a.rep is Rep.BOOL else a
                    for a in explicit
                ]
                window = st.stack[len(st.stack) - 4:]
                then = self._after(instr)
                result = self._emit(CallEx(
                    args=[func_v.args[0], func_v.args[1], *arg_refs],
                    instr=instr,
                    state=self._frame_state(instr, next_instr=then),
                    observed=self._observed,
                    virtual=True,
                ))
                del st.stack[len(st.stack) - 4:]
                st.stack.append(Entry(result, owned=True))
                to_release: list[Value] = [func_v.args[0]]
                if func_v.obj_owned:
                    to_release.append(func_v.args[1])
                to_release.extend(
                    e.value for e in window[1:]
                    if e.owned and e.value.rep is Rep.REF and not isinstance(
                        e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                )
                self._release(instr, to_release)
                if self._inline is None:
                    self._emit(CheckBreaker(instr=instr, state=self._frame_state(then)))
                self.ran_python(then)
                return True
            if (
                    len(explicit) <= 8 and
                    all(a.rep not in NUMBERS for a in explicit) and
                    not isinstance(func_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                    func_v.rep is Rep.REF and st.stack[-4].local is None
            ):
                self.call_out(skip_top=4)
                arg_refs = [
                    self._emit(BoxBool(args=[a])) if a.rep is Rep.BOOL else a
                    for a in explicit
                ]
                window = st.stack[len(st.stack) - 4:]
                then = self._after(instr)
                result = self._emit(CallEx(
                    args=[window[0].value, *arg_refs],
                    instr=instr,
                    state=self._frame_state(instr, next_instr=then),
                    observed=self._observed,
                    virtual=True,
                ))
                del st.stack[len(st.stack) - 4:]
                st.stack.append(Entry(result, owned=True))
                self._release(instr, [
                    e.value for e in window
                    if e.owned and e.value.rep is Rep.REF and not isinstance(
                        e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                ])
                if self._inline is None:
                    self._emit(CheckBreaker(instr=instr, state=self._frame_state(then)))
                self.ran_python(then)
                return True
        if self._observed:
            return False
        self.call_out()
        window = st.stack[len(st.stack) - 4:]
        then = self._after(instr)
        result = self._emit(CallEx(
            args=[e.value for e in window],
            instr=instr,
            state=self._frame_state(instr, next_instr=then),
            observed=False,
            virtual=False,
        ))
        del st.stack[len(st.stack) - 4:]
        st.stack.append(Entry(result, owned=True))
        self._release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        if self._inline is None:
            self._emit(CheckBreaker(instr=instr, state=self._frame_state(then)))
        self.ran_python(then)
        return True

    def _call_bound(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            bound_self: object = _NO_BOUND_SELF,
            ctor_cls: type | None = None,
            ctor_ver: int = 0,
            ctor_meta_ver: int = 0,
            ctor_callee: Value | None = None,
    ) -> bool:
        """
        Compile-time argument binding for an un-spliced plain function (or heap-class `__init__`): guard function
        version/defaults/kwdefaults (and class version if `ctor_cls`), allocate instance if constructor, then emit
        `CallBound` to enter `CALL_BOUND` direct entry with zero runtime keyword/default binding.
        """

        if not self.can_call_out(instr):
            return False
        if ctor_cls is not None and self._observed:
            return False
        code = func.__code__
        if (code.co_flags & (_CO_VARARGS | _CO_VARKEYWORDS | _CO_OPTIMIZED)) != _CO_OPTIMIZED:
            return False
        if code.co_flags & _CO_GENERATOR_FLAGS:
            return False
        argcount = code.co_argcount
        posonly = code.co_posonlyargcount
        kwonly = code.co_kwonlyargcount
        total_params = argcount + kwonly
        if total_params > _MAX_BOUND_PARAMS:
            return False
        version = _rt.code_version(code)
        state_addr = _rt.code_state_addr(code)
        if not version or not state_addr:
            return False
        nkw = len(kwnames)
        if nkw > nparams or any(type(k) is not str for k in kwnames) or len(set(kwnames)) != nkw:
            return False
        npos = nparams - nkw
        if npos > argcount:
            return False

        func_defaults = func.__defaults__
        defaults = func_defaults or ()
        func_kwdefaults = func.__kwdefaults__
        kw_slots: list[int] = []
        param_names = code.co_varnames
        filled = [False] * total_params
        for i in range(npos):
            filled[i] = True
        for k_obj in kwnames:
            k_name = ta.cast(str, k_obj)
            idx = -1
            for cand in range(posonly, total_params):
                if param_names[cand] == k_name:
                    idx = cand
                    break
            if idx < 0 or filled[idx]:
                return False
            filled[idx] = True
            kw_slots.append(idx)

        first_default = argcount - len(defaults)
        pos_defaults: list[tuple[int, object]] = []
        for i in range(argcount):
            if not filled[i]:
                if i < first_default:
                    return False
                pos_defaults.append((i, defaults[i - first_default]))
        kw_defaults: list[tuple[int, str, object]] = []
        for i in range(argcount, total_params):
            if not filled[i]:
                pname = param_names[i]
                if (
                        type(func_kwdefaults) is not dict or pname not in func_kwdefaults or
                        not _rt.global_watch_available() or not _is_immortal(pname)
                ):
                    return False
                kw_defaults.append((i, pname, func_kwdefaults[pname]))

        # Emit all guards BEFORE call_out or AllocInstance so any miss leaves cleanly at `instr`.
        st = self._state
        guard_state = self._frame_state(instr)
        if ctor_cls is not None:
            callee_v = check.not_none(ctor_callee)
            self._emit(GuardClassVersion(args=[callee_v], version=ctor_ver, state=guard_state))
            if ctor_meta_ver:
                self._guard_type(callee_v, type(ctor_cls), ctor_meta_ver, guard_state)
            self.pin(ctor_cls)
        self._emit(GuardFunction(
            func=func, version=version, code=code, defaults=func_defaults, kwdefaults=func_kwdefaults,
            state=guard_state, own=_rt.entry_mode() == 'vectorcall',
        ))
        self.pin(func)
        self.pin(code)
        if func_defaults is not None:
            self.pin(func_defaults)
        if func_kwdefaults is not None:
            self.pin(func_kwdefaults)
        if kw_defaults:
            kw_dict = check.not_none(func_kwdefaults)
            for _, pname, kw_val in kw_defaults:
                self._emit(GuardGlobal(
                    global_name=pname, obj=kw_val, globals=kw_dict, builtins=kw_dict,
                    own=False, state=guard_state,
                ))

        self.call_out(skip_top=window if explicit_args is not None else 0)
        inst: Value | None = None
        if ctor_cls is not None:
            inst = self._emit(AllocInstance(cls=ctor_cls, instr=instr, state=self._frame_state(instr)))

        arg_vals: list[Value] = []
        has_prefix = inst is not None or bound_self is not _NO_BOUND_SELF
        if inst is not None:
            arg_vals.append(inst)
        elif bound_self is not _NO_BOUND_SELF:
            self.pin(bound_self)
            arg_vals.append(self._emit(Const(obj=bound_self, type=fixed_type(bound_self))))
        if explicit_args is not None:
            for a in explicit_args:
                arg_vals.append(self._emit(BoxBool(args=[a])) if a.rep is Rep.BOOL else a)
        else:
            args_end = len(st.stack) - (1 if kwnames else 0)
            n_stack_args = nparams - (1 if has_prefix else 0)
            for at in range(args_end - n_stack_args, args_end):
                arg_vals.append(st.stack[at].value)

        bound_vals: list[Value | None] = [None] * total_params
        for i in range(npos):
            bound_vals[i] = arg_vals[i]
        for j, slot in enumerate(kw_slots):
            bound_vals[slot] = arg_vals[npos + j]
        for i, default in pos_defaults:
            self.pin(default)
            bound_vals[i] = self._emit(Const(obj=default, type=fixed_type(default)))
        for i, _, kw_val in kw_defaults:
            self.pin(kw_val)
            bound_vals[i] = self._emit(Const(obj=kw_val, type=fixed_type(kw_val)))

        func_const = self._emit(Const(obj=func, type=fixed_type(func)))
        then = self._after(instr)
        win_entries = st.stack[len(st.stack) - window:]
        result = self._emit(CallBound(
            args=[func_const, *(check.not_none(v) for v in bound_vals)],
            instr=instr,
            state=self._frame_state(instr, next_instr=then),
            observed=self._observed,
            window_size=window,
            state_addr=state_addr,
            ctor=ctor_cls is not None,
        ))
        del st.stack[len(st.stack) - window:]
        st.stack.append(Entry(result, owned=True))
        self._release(instr, [
            e.value for e in win_entries
            if e.owned and e.value.rep is Rep.REF and not isinstance(e.value, (VirtualTuple, VirtualEmptyDict))
        ])
        if self._inline is None:
            self._emit(CheckBreaker(instr=instr, state=self._frame_state(then)))
        self.ran_python(then)
        return True

    def _call_ctor(
            self,
            instr: DecodedInstr,
            callee: Value,
            cls: type,
            nargs: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
    ) -> bool:
        """
        Heap-class constructor splicing (or direct `CallBound` fallback when `__init__` is too large to splice):
        guard class (+ metaclass) version, allocate with `AllocInstance`, and either return directly (0-arg
        `object.__init__`), splice `cls.__init__`, or call `cls.__init__` through `CALL_BOUND`.
        """

        if self._observed or not _rt.plan_ctor_alloc(cls):
            return False
        ver = _rt.type_version(cls)
        if not ver:
            return False
        meta_ver = 0
        if type(cls) is not type:
            if not _called_as_type(cls):
                return False
            meta_ver = _rt.type_version(type(cls))
            if not meta_ver:
                return False
        init: object = None
        for k in cls.__mro__:
            if '__init__' in k.__dict__:
                init = k.__dict__['__init__']
                break
        st = self._state
        if init is object.__init__ and not kwnames and nargs == 0:
            state = self._frame_state(instr)
            self._emit(GuardClassVersion(args=[callee], version=ver, state=state))
            if meta_ver:
                self._guard_type(callee, type(cls), meta_ver, state)
            self.pin(cls)
            inst = self._emit(AllocInstance(cls=cls, version=ver, instr=instr, state=state))
            del st.stack[len(st.stack) - window:]
            st.stack.append(Entry(inst, owned=True))
            st.types[inst] = TypeFact(cls, ver)
            return True
        if (self._inline is not None and self._inline.resumed is None) or type(init) is not types.FunctionType:
            return False
        if self._plain(init.__code__):
            start = self._cur
            ops_mark = len(start.ops)
            pins_mark = len(self._graph.pins)
            blocks_mark = len(self._graph.blocks)
            saved_types = dict(st.types)
            state = self._frame_state(instr)
            self._emit(GuardClassVersion(args=[callee], version=ver, state=state))
            if meta_ver:
                self._guard_type(callee, type(cls), meta_ver, state)
            self.pin(cls)
            inst = self._emit(AllocInstance(cls=cls, version=ver, instr=instr, state=state))
            st.types[inst] = TypeFact(cls, ver)
            if self._splice_function(
                    instr, init, nargs + 1, window,
                    kwnames=kwnames, explicit_args=explicit_args, bound_self_val=inst, ctor_inst=inst,
            ):
                return True
            del start.ops[ops_mark:]
            del self._graph.pins[pins_mark:]
            del self._graph.blocks[blocks_mark:]
            st.types = saved_types
        if explicit_args is not None and any(a.rep in NUMBERS for a in explicit_args):
            return False
        return self._call_bound(
            instr, init, nargs + 1, window,
            kwnames=kwnames, explicit_args=explicit_args,
            ctor_cls=cls, ctor_ver=ver, ctor_meta_ver=meta_ver, ctor_callee=callee,
        )

    @staticmethod
    def _is_dispatchable_callable(fn: object, *, kw: bool = False) -> bool:
        tp = type(fn)
        if isinstance(fn, type) or tp is types.FunctionType or (
                tp is types.MethodType and type(ta.cast(types.MethodType, fn).__func__) is types.FunctionType
        ):
            return True
        if kw:
            return False
        return (
            tp is types.BuiltinFunctionType or
            tp is types.MethodDescriptorType or
            id(tp) == _CMETHOD_TYPE_ADDR
        )

    def _call_polymorphic(self, instr: DecodedInstr, *, kw: bool = False) -> bool:
        """
        CALL / CALL_KW whose callable is a 2..4-way Phi of constant callables (e.g. from polymorphic method LOAD_ATTR):
        branch on identity across unique callables and dispatch/splice each arm with its constant callable and, where
        unambiguous, its restored receiver type fact.
        """

        if not self.can_call_out(instr):
            return False
        st = self._state
        nargs = instr.oparg
        n_in = nargs + (3 if kw else 2)
        if len(st.stack) < n_in:
            return False
        if kw:
            kwnames_v = self.settle(1)
            if not isinstance(kwnames_v, Const) or type(kwnames_v.obj) is not tuple:
                return False
        self.settle(n_in - 1)
        callee = self.settle(n_in)
        if not isinstance(callee, Phi) or not 2 <= len(callee.incoming) <= 4:
            return False
        if not all(isinstance(c, Const) for c in callee.incoming):
            return False
        unique_fns: list[object] = []
        for c in callee.incoming:
            fn_obj = ta.cast(Const, c).obj
            if not any(fn_obj is u for u in unique_fns):
                unique_fns.append(fn_obj)
        if len(unique_fns) < 2 or not any(self._is_dispatchable_callable(fn, kw=kw) for fn in unique_fns):
            return False
        poly_info = st.poly_types.get(callee)

        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        last_i = len(unique_fns) - 1
        for i, fn_obj in enumerate(unique_fns):
            def make_cond(target: object = fn_obj) -> Value:
                self.pin(target)
                return self._emit(IsSame(args=[callee, self._emit(Const(obj=target, type=fixed_type(target)))]))

            def run_arm(target: object = fn_obj) -> bool:
                arm_st = self._state
                self.pin(target)
                arm_st.stack[-n_in] = Entry(self._emit(Const(obj=target, type=fixed_type(target))))
                if poly_info is not None:
                    matches = [(owner_v, tf) for obj_m, owner_v, tf in poly_info if obj_m is target]
                    if len(matches) == 1:
                        arm_st.types[matches[0][0]] = matches[0][1]
                if kw:
                    return self._call_kw(instr) or self._calls.call_kw(instr)
                return self._calls.builtin(instr) or self._call(instr) or self._calls.call(instr)

            arms.append((make_cond if i < last_i else None, run_arm, f'call poly {i + 1}'))

        return self.split_polymorphic(arms, join_note='call poly join')

    @staticmethod
    def _copy_inline(c: Inline) -> Inline:
        return replace(
            c,
            owned_locals=set(c.owned_locals),
            maybe_unbound=set(c.maybe_unbound),
            deferred=list(c.deferred),
        )

    def split_polymorphic(
            self,
            arms: ta.Sequence[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]],
            *,
            join_note: str = 'poly join',
    ) -> bool:
        if len(arms) < 2:
            return False
        start = self._cur
        base_state = self._state
        base_inline = self._inline
        ops_mark = len(start.ops)
        pins_mark = len(self._graph.pins)
        blocks_mark = len(self._graph.blocks)
        saved_null_done = self._null_done
        saved_taken = set(self._taken)
        saved_spliced = set(self._graph.spliced)
        saved_held_back = self._graph.held_back

        def rollback() -> bool:
            self._cur = start
            self._state = base_state
            self._inline = base_inline
            start.term = None
            del start.ops[ops_mark:]
            del self._graph.pins[pins_mark:]
            del self._graph.blocks[blocks_mark:]
            self._null_done = saved_null_done
            self._taken = saved_taken
            self._graph.spliced = saved_spliced
            self._graph.held_back = saved_held_back
            return False

        try:
            dispatch = start
            ends: list[tuple[Block, State, Inline | None]] = []
            last_i = len(arms) - 1
            for i, (make_cond, arm_fn, note) in enumerate(arms):
                if i < last_i:
                    if make_cond is None:
                        return rollback()
                    self._cur = dispatch
                    self._state = base_state
                    self._inline = base_inline
                    cond = make_cond()
                    arm_blk = self._graph.new_block(note)
                    arm_blk.preds = [dispatch]
                    arm_blk.loop = start.loop
                    next_blk = self._graph.new_block(arms[last_i][2] if i + 1 == last_i else f'check {i + 1}')
                    next_blk.preds = [dispatch]
                    next_blk.loop = start.loop
                    dispatch.term = Branch(cond=cond, then=arm_blk, orelse=next_blk)
                    dispatch = next_blk
                else:
                    arm_blk = dispatch

                self._cur = arm_blk
                self._state = base_state.copy()
                self._inline = self._copy_inline(base_inline) if base_inline is not None else None
                if not arm_fn() or self._cur.term is not None:
                    return rollback()
                ends.append((self._cur, self._state, self._inline))

            depth = len(ends[0][1].stack)
            if any(len(s.stack) != depth for _, s, _ in ends):
                return rollback()

            join_blk = self._graph.new_block(join_note)
            join_blk.loop = start.loop
            self._cur = join_blk
            if base_inline is None:
                self._inline = None
                self._state = self._meet(join_blk, [(b, s) for b, s, _ in ends])
            else:
                self._state, self._inline = self._meet_inline(
                    join_blk,
                    [(b, s, check.not_none(c)) for b, s, c in ends],
                )
            return True
        except (NotInlinedError, HirUnsupportedError):
            return rollback()

    def _meet_inline(
            self,
            block: Block,
            ends: ta.Sequence[tuple[Block, State, Inline]],
    ) -> tuple[State, Inline]:
        _, first_s, first_c = ends[0]
        st = State(
            [],
            [],
            {k: v for k, v in first_s.ints.items() if all(s.ints.get(k) is v for _, s, _ in ends)},
            {k: v for k, v in first_s.floats.items() if all(s.floats.get(k) is v for _, s, _ in ends)},
            {k: v for k, v in first_s.types.items() if all(s.types.get(k) == v for _, s, _ in ends)},
            {},
            {k: v for k, v in first_s.poly_types.items() if all(s.poly_types.get(k) == v for _, s, _ in ends)},
        )
        ctx = self._copy_inline(first_c)
        ctx.owned_locals = set()
        ctx.maybe_unbound = set()
        ctx.deferred = []
        ctx.done = any(c.done for _, _, c in ends)
        ctx.ran_python = any(c.ran_python for _, _, c in ends)
        ctx.callouts = max(c.callouts for _, _, c in ends)
        ctx.loop_callouts = max(c.loop_callouts for _, _, c in ends)
        ctx.monomorphized = any(c.monomorphized for _, _, c in ends)

        max_def = max(len(c.deferred) for _, _, c in ends)
        for j in range(max_def):
            vals = [c.deferred[j] if j < len(c.deferred) else None for _, _, c in ends]
            if vals[0] is not None and all(v is vals[0] for v in vals):
                ctx.deferred.append(vals[0])
            else:
                phi = ta.cast(Phi, self._graph.add(Phi(rep=Rep.REF)))
                phi.incoming = [
                    v if v is not None else self._emit(Null(), block=blk)
                    for (blk, _, _), v in zip(ends, vals)
                ]
                block.phis.append(phi)
                ctx.deferred.append(phi)

        for index in range(len(first_s.locals)):
            lvs = [s.locals[index] for _, s, _ in ends]
            owns = [index in c.owned_locals for _, _, c in ends]
            unbs = [lv is UNBOUND or index in c.maybe_unbound for (_, _, c), lv in zip(ends, lvs)]
            if all(lv is lvs[0] for lv in lvs) and all(o == owns[0] for o in owns) and all(u == unbs[0] for u in unbs):
                st.locals.append(lvs[0])
                if owns[0]:
                    ctx.owned_locals.add(index)
                if unbs[0]:
                    ctx.maybe_unbound.add(index)
                continue
            if not any(unbs) and not any(owns) and all(isinstance(lv, Value) for lv in lvs):
                reps = {ta.cast(Value, lv).rep for lv in lvs}
                if len(reps) == 1 and next(iter(reps)) is not Rep.REF:
                    phi = ta.cast(Phi, self._graph.add(Phi(rep=next(iter(reps)))))
                    phi.incoming = [ta.cast(Value, lv) for lv in lvs]
                    block.phis.append(phi)
                    st.locals.append(phi)
                    continue
            phi = ta.cast(Phi, self._graph.add(Phi(rep=Rep.REF)))
            incoming: list[Value] = []
            for blk, s, c in ends:
                cur = s.locals[index]
                if cur is UNBOUND:
                    incoming.append(self._emit(Null(), block=blk))
                elif index in c.owned_locals:
                    incoming.append(ta.cast(Value, cur))
                else:
                    incoming.append(self._owned(Entry(ta.cast(Value, cur), owned=False), block=blk, state=s))
            phi.incoming = incoming
            block.phis.append(phi)
            st.locals.append(phi)
            ctx.owned_locals.add(index)
            if any(unbs):
                ctx.maybe_unbound.add(index)

        for depth in range(len(first_s.stack)):
            entries = [s.stack[depth] for _, s, _ in ends]
            head = entries[0]
            if all(e.value is head.value and e.owned == head.owned and e.local == head.local for e in entries):
                st.stack.append(replace(head))
                continue
            if isinstance(head.value, Const) and all(
                    isinstance(e.value, Const) and e.value.obj is head.value.obj and e.local is None for e in entries):
                st.stack.append(Entry(self._emit(Const(obj=head.value.obj, type=head.value.type), block=block)))
                continue
            if isinstance(head.value, Null) and all(isinstance(e.value, Null) and e.local is None for e in entries):
                st.stack.append(Entry(self._emit(Null(), block=block)))
                continue
            reps = {e.value.rep for e in entries}
            phi = ta.cast(Phi, self._graph.add(Phi(rep=Rep.REF)))
            if len(reps) == 1 and head.value.rep is not Rep.REF and all(e.local is None for e in entries):
                phi.rep = head.value.rep
                phi.incoming = [e.value for e in entries]
                st.stack.append(Entry(phi))
            else:
                phi.incoming = [self._owned(e, block=blk, state=s) for (blk, s, _), e in zip(ends, entries)]
                st.stack.append(Entry(phi, owned=True))
            kinds = {v.type for v in phi.incoming}
            if len(kinds) == 1:
                phi.type = next(iter(kinds))
            block.phis.append(phi)

        for blk, _, _ in ends:
            blk.term = Jump(target=block)
            block.preds.append(blk)
        return st, ctx

    def splice(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            swap_pair: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
    ) -> bool:
        return self._splice_function(
            instr, func, nparams, window, swap_pair=swap_pair, discard_result=discard_result,
            guard_self=guard_self, guard_prop=guard_prop)

    def _get_callee_plans(
            self,
            code: types.CodeType,
            profile: Profile,
            decoded: DecodedCode,
    ) -> tuple[CallPlans, tuple[object, ...]]:
        if self._plan_callee is None:
            return NO_CALL_PLANS, ()
        cached = self._callee_plans.get(code)
        if cached is None:
            cached = self._callee_plans[code] = self._plan_callee(code, profile, decoded)
        return cached

    def _splice_function(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            bound_self: object = _NO_BOUND_SELF,
            bound_self_val: Value | None = None,
            ctor_inst: Value | None = None,
            extra_drop: Value | None = None,
            swap_pair: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
    ) -> bool:
        """
        The body of `func` in place of `instr`, which takes the top `window` entries of the stack - the last
        `nparams` of them (before `kwnames` for `CALL_KW`, or `explicit_args` for `CALL_FUNCTION_EX`) the function's
        arguments - and leaves the function's result. Supports positional, keyword, default, kwonly, `*args`, and
        empty `**kwargs` binding with virtual `*args`/`**kwargs` elision.
        """

        st = self._state
        code = func.__code__
        depth = self._inline.depth + 1 if self._inline is not None else 1
        version = _rt.code_version(code)
        if depth > _MAX_INLINE_DEPTH or not version or not self._plain(code):
            return False
        argcount = code.co_argcount
        posonly = code.co_posonlyargcount
        kwonly = code.co_kwonlyargcount
        has_varargs = bool(code.co_flags & _CO_VARARGS)
        has_varkw = bool(code.co_flags & _CO_VARKEYWORDS)
        nkw = len(kwnames)
        if nkw > nparams or any(type(k) is not str for k in kwnames) or len(set(kwnames)) != nkw:
            return False
        npos = nparams - nkw
        if npos > argcount and not has_varargs:
            return False
        if has_varargs and npos - argcount > 8:
            return False

        # Pre-validate positional, keyword, default, and kwdefault binding before touching the graph.
        func_defaults = func.__defaults__
        defaults = func_defaults or ()
        func_kwdefaults = func.__kwdefaults__
        kw_slots: list[int] = []
        param_names = code.co_varnames
        filled = [False] * (argcount + kwonly)
        for i in range(min(npos, argcount)):
            filled[i] = True
        for k_obj in kwnames:
            k_name = ta.cast(str, k_obj)
            idx = -1
            for cand in range(posonly, argcount + kwonly):
                if param_names[cand] == k_name:
                    idx = cand
                    break
            if idx < 0 or filled[idx]:
                return False  # (unknown/posonly/duplicate kwarg or non-empty **kwargs: runtime handles)
            filled[idx] = True
            kw_slots.append(idx)

        first_default = argcount - len(defaults)
        pos_defaults: list[tuple[int, object]] = []
        for i in range(argcount):
            if not filled[i]:
                if i < first_default:
                    return False
                pos_defaults.append((i, defaults[i - first_default]))
        kw_defaults: list[tuple[int, str, object]] = []
        for i in range(argcount, argcount + kwonly):
            if not filled[i]:
                pname = param_names[i]
                if (
                        type(func_kwdefaults) is not dict or pname not in func_kwdefaults or
                        not _rt.global_watch_available() or not _is_immortal(pname)
                ):
                    return False
                kw_defaults.append((i, pname, func_kwdefaults[pname]))

        try:
            decoded = decode(code, refuse_instrumented=True)
        except UnsupportedError:
            return False
        if ctor_inst is not None and not _returns_only_none(decoded, code):
            return False
        max_instrs = _MAX_INLINE_INSTRS_WRAPPER if (kwonly or has_varargs or has_varkw) else _MAX_INLINE_INSTRS
        order = self._body_of(decoded, handlers=True, max_instrs=max_instrs)
        if order is None:
            return False
        raw_instrs = sum(len(b.instrs) for b in order)

        # everything below is undone if the body turns out not to be one to splice
        outer = (
            self._state, self._code, self._profile, self._inline, self._at, self._ordered, self._decoded, self._calls,
        )
        outer_inline = self._inline
        start = self._cur
        mark, pins, blocks_mark = len(start.ops), len(self._graph.pins), len(self._graph.blocks)
        taken_mark = set(self._taken)
        caller = st.copy()
        self._state = caller
        exits: list[_Exit] = []
        callee_kept: tuple[object, ...] = ()
        cfg_loop_callouts = 0
        cfg_mono = False
        try:
            # the arguments, as values: a borrow of a pending local as its object
            arg_vals: list[Value] = []
            has_bound = bound_self_val is not None or bound_self is not _NO_BOUND_SELF
            if bound_self_val is not None:
                arg_vals.append(bound_self_val)
            elif bound_self is not _NO_BOUND_SELF:
                self._graph.pins.append(bound_self)
                arg_vals.append(self._emit(Const(obj=bound_self, type=fixed_type(bound_self))))
            if explicit_args is not None:
                arg_vals.extend(explicit_args)
            else:
                args_end = len(caller.stack) - (1 if kwnames else 0)
                n_stack_args = nparams - (1 if has_bound else 0)
                for at in range(args_end - n_stack_args, args_end):
                    entry = caller.stack[at]
                    if entry.local is not None:
                        caller.stack[at] = entry = self._boxed(entry)
                    arg_vals.append(entry.value)
                if swap_pair and len(arg_vals) == 2:
                    arg_vals[0], arg_vals[1] = arg_vals[1], arg_vals[0]
            call_state = self._frame_state(instr)
            if ctor_inst is not None:
                call_state = replace(call_state, drops=(*call_state.drops, ctor_inst))
            if extra_drop is not None:
                call_state = replace(call_state, drops=(*call_state.drops, extra_drop))
            if guard_self is not None:
                self._guard_type(guard_self[0], guard_self[1], guard_self[2], call_state)
            if guard_prop is not None:
                p_obj, p_ver, fget_off, fget_valid, p_getter = guard_prop
                held = self._emit(Const(obj=p_obj))
                self._guard_type(held, type(p_obj), p_ver, call_state)
                fget_val = self._emit(LoadField(
                    args=[held], offset=fget_off, valid_offset=fget_valid, state=call_state))
                self._emit(GuardIs(
                    args=[fget_val], obj=p_getter, state=replace(call_state, drops=(*call_state.drops, fget_val))))
                self._emit(Close(args=[fget_val]))
                self._graph.pins.append(p_obj)
            self._emit(GuardFunction(
                func=func, version=version, code=code, defaults=func_defaults, kwdefaults=func_kwdefaults,
                state=call_state,
                # (a session with no hook: compiled functions are given this runtime's vectorcall)
                own=_rt.entry_mode() == 'vectorcall'))
            if func_defaults is not None:
                self._graph.pins.append(func_defaults)  # (compared by address: it must not be another's)
            if func_kwdefaults is not None:
                self._graph.pins.append(func_kwdefaults)

            params: list[Local] = [UNBOUND] * (argcount + kwonly)
            for i in range(min(npos, argcount)):
                params[i] = arg_vals[i]
            for j, slot in enumerate(kw_slots):
                params[slot] = arg_vals[npos + j]
            for i, default in pos_defaults:
                params[i] = self._emit(Const(obj=default, type=fixed_type(default)))
                self._graph.pins.append(default)
            if kw_defaults:
                kw_dict = check.not_none(func_kwdefaults)
                for i, pname, kw_val in kw_defaults:
                    self._emit(GuardGlobal(
                        global_name=pname, obj=kw_val, globals=kw_dict, builtins=kw_dict,
                        own=False, state=call_state))
                    params[i] = self._emit(Const(obj=kw_val, type=fixed_type(kw_val)))
                    self._graph.pins.append(kw_val)
            if has_varargs:
                extra = arg_vals[argcount:npos]
                # Never nest a VirtualTuple/VirtualEmptyDict inside another VirtualTuple.
                clean_extra = [
                    self._boxed(Entry(v, owned=False)).value if isinstance(v, (VirtualTuple, VirtualEmptyDict)) else v
                    for v in extra
                ]
                params.append(self._emit(VirtualTuple(args=clean_extra)))
            if has_varkw:
                params.append(self._emit(VirtualEmptyDict()))

            total_params = len(params)
            if outer_inline is None:
                ctx = Inline(call_state, total_params, depth, func, window=window, ctor_inst=ctor_inst)
                # (the engine's say of this site - docs/81: its ways out are not counted any more)
                ctx.quiet = instr.offset in self._spliced.quiet
                # (the block the caller goes on at when the interpreter has finished the callee: reached, as the
                # graph has it, by a branch never taken - the ways there are the body's ways out, which are no
                # edges of the graph)
                resumed = self._graph.new_block('resumed')
                first = self._graph.new_block('spliced')
                for made in (resumed, first):
                    made.preds = [start]
                    made.loop = start.loop
                start.term = Branch(cond=self._emit(ConstBool(value=True)), then=first, orelse=resumed)
                self._cur = first
                ctx.resumed = resumed
            else:
                parent_cal = check.not_none(call_state.callee)
                parent_frame = replace(
                    parent_cal,
                    stack=parent_cal.stack[:len(parent_cal.stack) - window],
                    next_offset=self._after(instr).resume_offset,
                    push_null=instr.opinfo.name == 'LOAD_ATTR' and bool(instr.oparg & 1),
                    discard_result=discard_result,
                )
                ctx = Inline(
                    replace(call_state, callee=None),
                    total_params,
                    depth,
                    func,
                    in_loop=outer_inline.in_loop,
                    resumed=outer_inline.resumed,
                    done=parent_frame.done,
                    window=window,
                    quiet=outer_inline.quiet,
                    parent_frame=parent_frame,
                    ctor_inst=ctor_inst,
                )
            inner = State(
                [],
                params + [UNBOUND] * (len(code.co_varnames) - total_params),
                dict(caller.ints),
                dict(caller.floats),
                dict(caller.types),
            )
            profile = self._profiles(code) if self._profiles is not None else None
            if profile is None:
                self._graph.held_back += 1  # (the callee has not run compiled yet: a later compile may splice it)
                callee_calls = NO_CALL_PLANS
            else:
                callee_calls, callee_kept = self._get_callee_plans(code, profile, decoded)
            self._state, self._code, self._inline = inner, code, ctx
            self._profile = profile if profile is not None else EmptyProfile()
            self._calls = CallRules(self, callee_calls)
            self._ordered = sorted(decoded.instrs, key=lambda i: i.offset)
            self._at = {i.offset: n for n, i in enumerate(self._ordered)}
            self._decoded = decoded
            cfg_loop_callouts, cfg_mono = self._splice_cfg(order, exits, outer_in_loop=ctx.in_loop)
            if not exits:
                raise NotInlinedError('no way through it returns')
            if profile is None and self._profiles is not None and any(
                    isinstance(b.term, Leave) and
                    b.term.state is not None and
                    b.term.state.callee is not None and
                    b.term.state.callee.instr.opinfo.name in _SPECULATED
                    for b in self._graph.blocks[blocks_mark:]
            ):
                # Callee has not profiled yet (`held_back` was incremented so caller will re-tier once callee
                # profiles): do not splice a body containing speculative Leave traps that would storm and
                # permanently despecialize the call site before re-tiering.
                raise NotInlinedError('unprofiled callee has unlifted leave')
            lifted_ops = sum(len(b.ops) for b in self._graph.blocks[blocks_mark:])
            if raw_instrs > _MAX_INLINE_SOFT_INSTRS and lifted_ops > _MAX_INLINE_LIFTED_OPS:
                raise NotInlinedError('body too large after folding')
            if outer_inline is None:
                if self._observed and any(w.held.ran_python for w in exits):
                    raise NotInlinedError('observed')
                if cfg_loop_callouts > MAX_LOOP_CALLOUTS:
                    raise NotInlinedError('loop call-outs')
                max_co = max(w.held.callouts for w in exits)
                if max_co > 0:
                    any_mono = cfg_mono or any(w.held.monomorphized for w in exits)
                    varargs_wrapper = (has_varargs or has_varkw) and lifted_ops <= MAX_VARARGS_WRAPPER_OPS
                    if all(w.held.callouts > 0 for w in exits):
                        limit = max(
                            MAX_UNCONDITIONAL_CALLOUTS,
                            MAX_MONO_CALLOUTS if any_mono else 0,
                            1 if varargs_wrapper else 0,
                        )
                        if max_co > limit:
                            raise NotInlinedError('unconditional call-outs')
                    elif max_co > MAX_CONDITIONAL_CALLOUTS:
                        raise NotInlinedError('too many call-outs')
        except (NotInlinedError, HirUnsupportedError):
            self._cur = start
            self._null_done = None
            start.term = None
            del start.ops[mark:]
            del self._graph.pins[pins:]
            del self._graph.blocks[blocks_mark:]
            self._taken = taken_mark
            (
                self._state, self._code, self._profile, self._inline,
                self._at, self._ordered, self._decoded, self._calls,
            ) = outer
            return False
        _, self._code, self._profile, self._inline, self._at, self._ordered, self._decoded, self._calls = outer
        self._graph.pins += [func, code, *callee_kept]
        resumed_at: Block | None = ctx.resumed if outer_inline is None else None
        if resumed_at is not None and not self._resumes_at(resumed_at):
            # (nothing of the body can fail to go on: the block is not one, and the body simply follows)
            start.term = Jump(target=check.not_none(start.term).successors()[0])
            resumed_at = None
        if resumed_at is not None:
            self._graph.spliced.add(instr.offset)  # (a leave counted at this instruction is a way out of the body)

        # each way out of the body, back in the caller: the call's operands gone, its result in their place
        ends: list[tuple[Block, State]] = []
        added_deferred: list[list[Value]] = []
        for way in exits:
            after = caller.copy()
            # (what the body learned of the caller's values holds after it; if Python ran, drop caller's type facts)
            after.ints.update(way.state.ints)
            after.floats.update(way.state.floats)
            if way.held.ran_python:
                after.clear_types()
                after.types.update(way.state.types)
            else:
                after.types.update(way.state.types)
                after.poly_types.update(way.state.poly_types)
            self._cur, self._state = way.block, after
            operands = after.stack[len(after.stack) - window:]
            del after.stack[len(after.stack) - window:]
            if discard_result:
                extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []
            elif ctor_inst is not None:
                after.stack.append(Entry(ctor_inst, owned=True))
                extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []
            else:
                after.stack.append(way.result)
                extra_ret = []
            leftovers = [
                *way.held.deferred,
                *(ta.cast(Value, way.state.locals[i]) for i in sorted(way.held.owned_locals)),
                *extra_ret,
                *([extra_drop] if extra_drop is not None else []),
            ]
            if outer_inline is not None:
                mark_def = len(outer_inline.deferred)
                self._release(instr, [*(e.value for e in operands if e.owned and e.value.rep is Rep.REF), *leftovers])
                added_deferred.append(outer_inline.deferred[mark_def:])
                del outer_inline.deferred[mark_def:]
            else:
                self._release(instr, [*(e.value for e in operands if e.owned and e.value.rep is Rep.REF), *leftovers])
            ends.append((self._cur, self._state))
        if resumed_at is not None:
            # ... and the way the interpreter finished the callee: its result, where the call's would be - Python
            # has run, as in any call
            after = caller.copy()
            self._cur, self._state = resumed_at, after
            operands = after.stack[len(after.stack) - window:]
            del after.stack[len(after.stack) - window:]
            after.clear_types()
            result = self._emit(Resumed(depth=len(after.stack), observed=self._observed and not discard_result))
            if not discard_result:
                after.stack.append(Entry(result, owned=True))
            res_drops = [result] if discard_result else []
            self._release(instr, [*res_drops, *(e.value for e in operands if e.owned and e.value.rep is Rep.REF)])
            then = self._after(instr)
            if instr.opinfo.name in ('CALL', 'CALL_KW', 'CALL_FUNCTION_EX'):
                self._emit(CheckBreaker(instr=instr, state=self._frame_state(then)))
            self._ran_python(then)
            # Where every other way out of the body leaves a machine number, this one's object is taken for one too
            # - a guard, with the interpreter going on past the call where it is not - so that the ways meet as
            # numbers: the body's own result is not made an object for the sake of the way seldom taken.
            if not discard_result:
                reps = {Rep.REF} if ctor_inst is not None else {way.result.value.rep for way in exits}
                rep = next(iter(reps)) if len(reps) == 1 else Rep.REF
                if rep is not Rep.REF:
                    st = self._state
                    top = st.stack[-1]
                    state = self._frame_state(then)
                    number: Value
                    if rep is Rep.INT:
                        number = self._int_of(top, state)
                    elif rep is Rep.FLOAT:
                        number = self._float_of(top, float, state)
                    else:
                        number = self._emit(BoolOf(args=[top.value], state=state))
                    st.stack[-1] = Entry(number)
                    self._release_number(top)
            ends.append((self._cur, self._state))
        if len(ends) == 1:
            self._cur, self._state = ends[0]
            if outer_inline is not None:
                outer_inline.deferred.extend(added_deferred[0])
                outer_inline.done = outer_inline.done or exits[0].held.done
                outer_inline.ran_python = outer_inline.ran_python or exits[0].held.ran_python
                outer_inline.callouts += exits[0].held.callouts
                outer_inline.loop_callouts += max(
                    cfg_loop_callouts, exits[0].held.callouts if outer_inline.in_loop else 0)
                outer_inline.monomorphized = outer_inline.monomorphized or cfg_mono or exits[0].held.monomorphized
        else:
            self._cur = self._graph.new_block('after call')
            self._cur.loop = start.loop
            if outer_inline is not None:
                max_def = max((len(a) for a in added_deferred), default=0)
                for j in range(max_def):
                    incoming = [
                        added[j] if j < len(added) else self._emit(Null(), block=end_blk)
                        for (end_blk, _), added in zip(ends, added_deferred)
                    ]
                    if all(v is incoming[0] for v in incoming):
                        outer_inline.deferred.append(incoming[0])
                    else:
                        phi = ta.cast(Phi, self._graph.add(Phi(rep=Rep.REF)))
                        phi.incoming.extend(incoming)
                        self._cur.phis.append(phi)
                        outer_inline.deferred.append(phi)
                outer_inline.done = outer_inline.done or any(w.held.done for w in exits)
                outer_inline.ran_python = outer_inline.ran_python or any(w.held.ran_python for w in exits)
                max_exit_co = max(w.held.callouts for w in exits)
                outer_inline.callouts += max_exit_co
                outer_inline.loop_callouts += max(
                    cfg_loop_callouts, max_exit_co if outer_inline.in_loop else 0)
                outer_inline.monomorphized = (
                    outer_inline.monomorphized or cfg_mono or any(w.held.monomorphized for w in exits))
            self._state = self._meet(self._cur, ends)
        return True

    def _resumes_at(self, block: Block) -> bool:
        """Whether any frame state made so far says the interpreter may finish a callee and go on at `block`."""

        def there(state: FrameState | None) -> bool:
            return state is not None and state.callee is not None and state.callee.resumed is block

        for b in self._graph.blocks[block.number:]:
            if any(there(op.state) for op in b.ops) or (isinstance(b.term, (Leave, ForIter)) and there(b.term.state)):
                return True
        return False

    def _body_instr(self, instr: DecodedInstr) -> bool:
        """
        Lift one instruction of a body being spliced in. False: this way through the body ends here - `instr` is
        one this code has no form for in a body, and the interpreter goes on: from `instr`, in the callee, where
        the body can say where it has got to (docs/79); else from the body's call, which it makes itself.
        """

        ctx = self._inline
        if ctx is None:
            self._instr(instr)
            return True
        cur, mark = self._cur, len(self._cur.ops)
        before = self._state.copy()
        held = (
            set(ctx.owned_locals),
            set(ctx.maybe_unbound),
            list(ctx.deferred),
            ctx.done,
            ctx.ran_python,
            ctx.callouts,
            ctx.loop_callouts,
            ctx.monomorphized,
        )
        try:
            self._instr(instr)
        except NotInlinedError:
            if self._cur is not cur or self._inline is not ctx:
                raise  # (not undone from here)
            del cur.ops[mark:]
            self._state = before
            (
                ctx.owned_locals,
                ctx.maybe_unbound,
                ctx.deferred,
                ctx.done,
                ctx.ran_python,
                ctx.callouts,
                ctx.loop_callouts,
                ctx.monomorphized,
            ) = held
            cur.term = Leave(state=self._frame_state(instr))
            return False
        return True

    def _body_of(
            self,
            decoded: DecodedCode,
            *,
            handlers: bool = False,
            max_instrs: int = _MAX_INLINE_INSTRS,
    ) -> list[DecodedBlock] | None:
        """
        The reachable blocks of a body that may be spliced, in reverse postorder: supports diamonds without
        duplicating shared tails and supports `while` and `for` loops. Rejects generators/coroutines and bodies
        whose non-raise instruction count exceeds `max_instrs`.
        """

        by_label = {b.label: b for b in decoded.blocks}
        entry = by_label[decoded.entry_label]
        seen = {entry.label}
        post: list[DecodedBlock] = []
        stack: list[tuple[DecodedBlock, int]] = [(entry, 0)]
        while stack:
            block, i = stack.pop()
            if i < len(block.successors):
                stack.append((block, i + 1))
                nxt = by_label[block.successors[i]]
                if nxt.label not in seen:
                    seen.add(nxt.label)
                    stack.append((nxt, 0))
            else:
                post.append(block)
        post.reverse()
        live_count = 0
        total_count = 0
        for block in post:
            n = len(block.instrs)
            total_count += n
            if total_count > max_instrs * 3:
                return None
            if not self._only_raises(by_label, block):
                live_count += n
                if live_count > max_instrs:
                    return None
            control = block.instrs[-1].opinfo.control
            if control not in ('next', 'jump', 'branch', 'return', 'for_iter', 'raise', 'reraise'):
                return None
            if not handlers and any(i.handler is not None for i in block.instrs):
                return None
        return post

    def _only_raises(
            self,
            body: ta.Mapping[str, DecodedBlock],
            block: DecodedBlock,
            seen: frozenset[str] = frozenset(),
    ) -> bool:
        if block.label in seen:
            return False
        control = block.instrs[-1].opinfo.control
        if control in ('raise', 'reraise'):
            return True
        if control not in ('next', 'jump', 'branch') or not block.successors:
            return False
        next_seen = seen | {block.label}
        return all(self._only_raises(body, body[s], next_seen) for s in block.successors)

    def _body_number_of(self, index: int, rep: Rep, arrival: _BodyArrival, first: DecodedInstr) -> Value:
        st, blk, ctx = arrival.state, arrival.block, arrival.ctx
        cur = st.locals[index]
        if isinstance(cur, Value) and cur.rep is rep:
            return cur
        if not isinstance(cur, Value):
            raise NotInlinedError('unbound numeric local in body')
        if cur.rep is not Rep.REF:
            raise NotInlinedError('mismatched numeric local rep in body')
        twins = st.ints if rep is Rep.INT else st.floats
        twin = twins.get(cur)
        if twin is None:
            if rep is Rep.INT and isinstance(cur, Const) and type(cur.obj) is int and \
                    -_COMPACT_LIMIT < cur.obj < _COMPACT_LIMIT:
                twin = self._emit(ConstInt(value=cur.obj), block=blk)
            elif rep is Rep.FLOAT and isinstance(cur, Const) and type(cur.obj) is float:
                twin = self._emit(ConstFloat(obj=cur.obj), block=blk)
            else:
                unbox = UnboxInt if rep is Rep.INT else UnboxFloat
                twin = self._emit(unbox(args=[cur], state=self._frame_state(first, st)), block=blk)
            twins[cur] = twin
        if index in ctx.owned_locals:
            if any(e.value is cur and not e.owned for e in st.stack):
                raise NotInlinedError('borrowed numeric local on stack')
            self._emit(Close(args=[cur]), block=blk)
            ctx.owned_locals.discard(index)
        return twin

    def _scan_body_loops(
            self,
            order: list[DecodedBlock],
            by_label: ta.Mapping[str, DecodedBlock],
    ) -> tuple[dict[str, set[str]], set[str], dict[str, dict[int, Rep | None]]]:
        pos = {b.label: i for i, b in enumerate(order)}
        preds: dict[str, list[str]] = {}
        for b in order:
            for s in b.successors:
                preds.setdefault(s, []).append(b.label)
        members: dict[str, set[str]] = {}
        for b in order:
            for s in b.successors:
                if pos[s] > pos[b.label]:
                    continue
                loop_body = members.setdefault(s, {s})
                work = [b.label]
                while work:
                    lbl = work.pop()
                    if lbl in loop_body:
                        continue
                    loop_body.add(lbl)
                    work.extend(preds.get(lbl, ()))
        in_loop = {lbl for m in members.values() for lbl in m}
        stores: dict[str, dict[int, Rep | None]] = {}
        for header, loop_body in members.items():
            found: dict[int, Rep | None] = {}

            def note(index: int, rep: Rep | None) -> None:
                found[index] = rep if found.get(index, rep) is rep else None  # noqa: B023

            for lbl in loop_body:
                for instr in by_label[lbl].instrs:
                    name = instr.opinfo.name
                    if name in _STORES:
                        note(_STORES[name](instr.oparg), self._number_fed(instr))
                        if name == 'STORE_FAST_STORE_FAST':
                            note(instr.oparg & 15, None)
                    elif name in _SLOT_WRITERS:
                        note(instr.oparg, None)
                    elif name in _LOCAL_WRITERS:
                        for index in range(len(self._code.co_varnames)):
                            note(index, None)
            stores[header] = found
        return members, in_loop, stores

    def _splice_cfg(
            self,
            order: list[DecodedBlock],
            exits: list[_Exit],
            *,
            outer_in_loop: bool,
    ) -> tuple[int, bool]:
        """
        Lift a spliced body's CFG in reverse postorder into the caller's graph. Shared tails meet at SSA joins
        instead of duplicating paths, and `while`/`for` loops keep their loop headers with local/stack phis,
        in-place `Release`, `BackEdge`, and `ForIter`.
        """

        by_label = {b.label: b for b in order}
        loop_members, in_loop_blocks, loop_stores = self._scan_body_loops(order, by_label)
        entry_label = order[0].label
        start = self._cur
        preds: dict[str, int] = {}
        for b in order:
            for s in b.successors:
                preds[s] = preds.get(s, 0) + 1
        entry_looped = entry_label in loop_members or preds.get(entry_label, 0) > 0
        if entry_looped:
            preds[entry_label] = preds.get(entry_label, 0) + 1

        body_blocks: dict[str, Block] = {}
        for b in order:
            if b.label == entry_label and not entry_looped:
                hb = start
                hb.loop = start.loop or (b.label in in_loop_blocks)
            else:
                hb = self._graph.new_block(f'spliced {b.label}')
                hb.loop = start.loop or (b.label in in_loop_blocks)
            body_blocks[b.label] = hb

        entry_states: dict[str, tuple[State, Inline]] = {}
        joins: dict[str, _BodyJoin] = {}
        max_loop_co = 0
        any_mono = False

        def copy_ctx(c: Inline) -> Inline:
            return replace(
                c,
                owned_locals=set(c.owned_locals),
                maybe_unbound=set(c.maybe_unbound),
                deferred=list(c.deferred),
            )

        def body_feed(label: str, join: _BodyJoin, arrival: _BodyArrival) -> None:
            nonlocal max_loop_co, any_mono
            if arrival.ctx.loop_callouts > max_loop_co:
                max_loop_co = arrival.ctx.loop_callouts
            if arrival.ctx.monomorphized:
                any_mono = True
            saved = (self._cur, self._state, self._inline)
            self._cur, self._state, self._inline = arrival.block, arrival.state, arrival.ctx
            try:
                target = body_blocks[label]
                first_instr = by_label[label].instrs[0]
                target.preds.append(arrival.block)
                for at, phi in enumerate(join.stack_phis):
                    if phi is not None:
                        if phi.rep is Rep.REF:
                            owned_v = self._owned(arrival.state.stack[at], block=arrival.block, state=arrival.state)
                            arrival.state.stack[at] = Entry(owned_v, owned=True)
                        phi.incoming.append(arrival.state.stack[at].value)
                for j, dphi in enumerate(join.deferred_phis):
                    if dphi is not None:
                        val = (
                            arrival.ctx.deferred[j]
                            if j < len(arrival.ctx.deferred)
                            else self._emit(Null(), block=arrival.block)
                        )
                        dphi.incoming.append(val)
                for index, local_phi in join.local_phis.items():
                    cur = arrival.state.locals[index]
                    if local_phi.rep is not Rep.REF:
                        rep = check.not_none(local_phi.rep)
                        local_phi.incoming.append(self._body_number_of(index, rep, arrival, first_instr))
                    elif cur is UNBOUND:
                        local_phi.incoming.append(self._emit(Null(), block=arrival.block))
                    elif index in arrival.ctx.owned_locals:
                        local_phi.incoming.append(ta.cast(Value, cur))
                    else:
                        owned_l = self._owned(
                            Entry(ta.cast(Value, cur), owned=False), block=arrival.block, state=arrival.state)
                        local_phi.incoming.append(owned_l)
                for index, want in enumerate(join.entry_locals):
                    if index not in join.local_phis:
                        cur = arrival.state.locals[index]
                        if cur is not want:
                            raise NotInlinedError(f'body join invariant local {index}')
            finally:
                self._cur, self._state, self._inline = saved

        def body_edge(source: Block, label: str, state: State, ctx: Inline, *, two_way: bool) -> Block:
            target = body_blocks[label]
            needs_join = preds.get(label, 0) > 1 or label in loop_members
            if not needs_join:
                if label in entry_states:
                    raise NotInlinedError('irreducible body cfg')
                entry_states[label] = (state.copy(), copy_ctx(ctx))
                target.preds = [source]
                return target
            join = joins.setdefault(label, _BodyJoin())
            if two_way:
                edge = self._graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                edge.term = Jump(target=target)
            else:
                edge = source
            arrival = _BodyArrival(edge, state.copy(), copy_ctx(ctx))
            join.arrivals.append(arrival)
            if join.opened:
                body_feed(label, join, arrival)
            return edge if two_way else target

        def body_open(block: DecodedBlock) -> tuple[State, Inline]:
            join = joins[block.label]
            target = body_blocks[block.label]
            looping = block.label in loop_members
            stores = loop_stores.get(block.label, {}) if looping else {}
            if not looping and len(join.arrivals) == 1:
                a = join.arrivals[0]
                target.preds = [a.block]
                join.opened = True
                return a.state.copy(), copy_ctx(a.ctx)

            first_a = join.arrivals[0]
            st = State(
                [],
                [],
                {k: v for k, v in first_a.state.ints.items() if all(a.state.ints.get(k) is v for a in join.arrivals)},
                {
                    k: v for k, v in first_a.state.floats.items()
                    if all(a.state.floats.get(k) is v for a in join.arrivals)
                },
                {
                    k: v for k, v in first_a.state.types.items()
                    if (v.cls in IMMUTABLE_TYPES if looping else True) and
                    all(a.state.types.get(k) == v for a in join.arrivals)
                },
            )
            ctx = copy_ctx(first_a.ctx)
            ctx.owned_locals = set()
            ctx.maybe_unbound = set()
            ctx.deferred = []
            ctx.done = looping or any(a.ctx.done for a in join.arrivals)
            ctx.ran_python = looping or any(a.ctx.ran_python for a in join.arrivals)
            ctx.callouts = max(a.ctx.callouts for a in join.arrivals)
            ctx.loop_callouts = max(a.ctx.loop_callouts for a in join.arrivals)
            ctx.monomorphized = any(a.ctx.monomorphized for a in join.arrivals)

            def phi_of(rep: Rep) -> Phi:
                phi = ta.cast(Phi, self._graph.add(Phi(rep=rep)))
                target.phis.append(phi)
                return phi

            for depth in range(len(first_a.state.stack)):
                entries = [a.state.stack[depth] for a in join.arrivals]
                head = entries[0]
                if not looping and all(
                        e.value is head.value and e.owned == head.owned and e.local == head.local for e in entries):
                    join.stack_phis.append(None)
                    st.stack.append(replace(head))
                    continue
                reps = {e.value.rep for e in entries}
                plain = (
                    not looping and len(reps) == 1 and head.value.rep is not Rep.REF and
                    all(e.local is None for e in entries)
                )
                phi = phi_of(check.not_none(head.value.rep) if plain else Rep.REF)
                join.stack_phis.append(phi)
                st.stack.append(Entry(phi, owned=phi.rep is Rep.REF))

            max_def = max((len(a.ctx.deferred) for a in join.arrivals), default=0)
            for j in range(max_def):
                vals_d = [a.ctx.deferred[j] if j < len(a.ctx.deferred) else None for a in join.arrivals]
                if vals_d[0] is not None and all(v is vals_d[0] for v in vals_d):
                    join.deferred_phis.append(None)
                    ctx.deferred.append(vals_d[0])
                else:
                    dphi = phi_of(Rep.REF)
                    join.deferred_phis.append(dphi)
                    ctx.deferred.append(dphi)

            for index in range(len(first_a.state.locals)):
                vals = [a.state.locals[index] for a in join.arrivals]
                owned_flags = [index in a.ctx.owned_locals for a in join.arrivals]
                unbound_flags = [
                    a.state.locals[index] is UNBOUND or index in a.ctx.maybe_unbound for a in join.arrivals]
                stored = index in stores
                if (
                        not stored and
                        all(v is vals[0] for v in vals) and
                        all(o == owned_flags[0] for o in owned_flags) and
                        all(u == unbound_flags[0] for u in unbound_flags)
                ):
                    st.locals.append(vals[0])
                    if owned_flags[0]:
                        ctx.owned_locals.add(index)
                    if unbound_flags[0]:
                        ctx.maybe_unbound.add(index)
                    continue
                all_bound = not any(unbound_flags)
                reps = {v.rep for v in vals if isinstance(v, Value)}
                predicted = stores.get(index) if looping else None
                if predicted is not None and any(
                        a.state.number(a.state.locals[index]) not in (None, predicted) for a in join.arrivals):
                    predicted = None
                if predicted is not None and any(
                        isinstance(a.state.locals[index], Value) and
                        index in a.ctx.owned_locals and
                        any(e.value is a.state.locals[index] and not e.owned for e in a.state.stack)
                        for a in join.arrivals
                ):
                    predicted = None
                if not looping and all_bound and len(reps) == 1 and next(iter(reps)) is not Rep.REF and \
                        not any(owned_flags):
                    phi = join.local_phis[index] = phi_of(check.not_none(next(iter(reps))))
                    st.locals.append(phi)
                elif predicted is not None and all_bound:
                    phi = join.local_phis[index] = phi_of(predicted)
                    st.locals.append(phi)
                else:
                    phi = join.local_phis[index] = phi_of(Rep.REF)
                    st.locals.append(phi)
                    ctx.owned_locals.add(index)
                    if any(unbound_flags):
                        ctx.maybe_unbound.add(index)

            join.entry_locals = list(st.locals)
            join.opened = True
            for arrival in join.arrivals:
                body_feed(block.label, join, arrival)
            if not looping:
                for phi in target.phis:
                    types_ = {v.type for v in phi.incoming}
                    if len(types_) == 1:
                        phi.type = next(iter(types_))
            return st, ctx

        init_ctx = check.not_none(self._inline)
        if entry_looped:
            start.term = Jump(target=body_edge(start, entry_label, self._state, init_ctx, two_way=False))
        else:
            entry_states[entry_label] = (self._state, init_ctx)

        for block in order:
            if block.label in joins:
                st, ctx = body_open(block)
            elif block.label in entry_states:
                st, ctx = entry_states.pop(block.label)
            else:
                continue  # (unreachable: every predecessor left via Leave or _only_raises)
            self._cur = body_blocks[block.label]
            self._state = st
            self._inline = ctx
            ctx.in_loop = outer_in_loop or (block.label in in_loop_blocks)
            if len(st.stack) != block.entry_depth:
                raise NotInlinedError('body stack depth mismatch')

            if self._only_raises(by_label, block):
                self._cur.term = Leave(state=self._frame_state(block.instrs[0]))
                continue

            left_early = False
            for instr in block.instrs[:-1]:
                if not self._body_instr(instr):
                    left_early = True
                    break
            if left_early:
                continue

            st = self._state
            ctx = check.not_none(self._inline)
            if ctx.loop_callouts > max_loop_co:
                max_loop_co = ctx.loop_callouts
            if ctx.monomorphized:
                any_mono = True
            last = block.instrs[-1]
            control = last.opinfo.control
            resumable = ctx.resumed is not None

            if control == 'return':
                if len(st.stack) != 1:
                    raise NotInlinedError('stack')
                entry = st.stack.pop()
                if isinstance(entry.value, (VirtualTuple, VirtualEmptyDict)):
                    result = self._boxed(entry)
                elif entry.value.rep is not Rep.REF or entry.local is not None:
                    result = Entry(entry.value)
                elif entry.owned:
                    result = entry
                else:
                    result = Entry(self._owned(entry), owned=True)
                exits.append(_Exit(self._cur, st, ctx, result))
            elif control == 'next':
                if not self._body_instr(last):
                    continue
                ctx = check.not_none(self._inline)
                if ctx.loop_callouts > max_loop_co:
                    max_loop_co = ctx.loop_callouts
                if ctx.monomorphized:
                    any_mono = True
                self._cur.term = Jump(
                    target=body_edge(self._cur, block.successors[0], self._state, ctx, two_way=False))
            elif control == 'jump':
                if last.opinfo.name == 'JUMP_BACKWARD':
                    self._emit(BackEdge(instr=last, state=self._frame_state(last, next_instr=last)))
                    ctx.done = True
                    ctx.ran_python = True
                self._cur.term = Jump(target=body_edge(self._cur, block.successors[0], st, ctx, two_way=False))
            elif control == 'for_iter':
                if not resumable:
                    raise NotInlinedError('FOR_ITER')
                st.clear_types()
                ctx.done = True
                ctx.ran_python = True
                source = self._cur
                state = self._frame_state(last)
                kind = self._loop_kind(last)
                if kind is None:
                    it_v = st.stack[-1].value
                    if it_v.type is not None and it_v.type in _ITER_LOOP_KINDS:
                        kind = _ITER_LOOP_KINDS[it_v.type]
                    elif isinstance(it_v, Phi) and it_v.incoming and (in_t := it_v.incoming[0].type) is not None:
                        kind = _ITER_LOOP_KINDS.get(in_t)
                exhausted_label, body_label = block.successors
                body_state = st.copy()
                body_edge_blk = self._graph.new_block('for body')
                body_edge_blk.preds = [source]
                body_edge_blk.loop = source.loop
                body_state.stack.append(Entry(self._emit(IterItem(), block=body_edge_blk), owned=True))
                body_edge_blk.term = Jump(
                    target=body_edge(body_edge_blk, body_label, body_state, ctx, two_way=False))
                exh_edge_blk = self._graph.new_block('for exhausted')
                exh_edge_blk.preds = [source]
                exh_edge_blk.loop = start.loop or (exhausted_label in in_loop_blocks)
                exh_edge_blk.term = Jump(
                    target=body_edge(exh_edge_blk, exhausted_label, st.copy(), ctx, two_way=False))
                source.term = ForIter(
                    instr=last,
                    state=state,
                    exhausted=exh_edge_blk,
                    body=body_edge_blk,
                    exhausted_at=by_label[exhausted_label].instrs[0],
                    body_at=by_label[body_label].instrs[0],
                    kind=kind,
                )
            elif control == 'branch':
                taken, fall = block.successors
                name = last.opinfo.name
                top = st.stack[-1]
                cond: Value
                ways = (taken, fall)
                given_up: Value | None = None
                if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') and top.value.rep in (Rep.BOOL, Rep.REF):
                    st.stack.pop()
                    if top.value.rep is Rep.BOOL:
                        cond = top.value
                    elif isinstance(top.value, Const) and type(top.value.obj) is bool:
                        cond = self._emit(ConstBool(value=top.value.obj))
                    else:
                        cond = self._emit(IsTrue(args=[top.value]))
                    if name == 'POP_JUMP_IF_FALSE':
                        ways = (fall, taken)
                elif name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and top.value.rep is Rep.REF and \
                        top.local is None:
                    st.stack.pop()
                    if isinstance(top.value, Const):
                        cond = self._emit(ConstBool(value=top.value.obj is None))
                    elif isinstance(top.value, (VirtualTuple, VirtualEmptyDict)):
                        cond = self._emit(ConstBool(value=False))
                    else:
                        cond = self._emit(IsNone(args=[top.value]))
                    if top.owned:
                        if self._type_of(top) in NO_FINALIZER:
                            self._emit(Close(args=[top.value]))
                        else:
                            given_up = top.value
                    if name == 'POP_JUMP_IF_NOT_NONE':
                        ways = (fall, taken)
                elif resumable:
                    self._cur.term = Leave(state=self._frame_state(last))
                    continue
                else:
                    raise NotInlinedError(name)
                source = self._cur
                if isinstance(cond, ConstBool):
                    way_i = 0 if cond.value else 1
                    chosen = ways[way_i]
                    if given_up is not None and way_i == 1:
                        self._release(last, [given_up], then=by_label[chosen].instrs[0])
                    source.term = Jump(target=body_edge(source, chosen, self._state, ctx, two_way=False))
                else:
                    targets: list[Block] = []
                    for way_i, label in enumerate(ways):
                        if given_up is not None and way_i == 1:
                            edge = self._graph.new_block('edge')
                            edge.preds = [source]
                            edge.loop = source.loop
                            edge_st = st.copy()
                            edge_ctx = copy_ctx(ctx)
                            saved = (self._cur, self._state, self._inline)
                            self._cur, self._state, self._inline = edge, edge_st, edge_ctx
                            try:
                                self._release(last, [given_up], then=by_label[label].instrs[0])
                                self._cur.term = Jump(
                                    target=body_edge(self._cur, label, self._state, edge_ctx, two_way=False))
                            finally:
                                self._cur, self._state, self._inline = saved
                            targets.append(edge)
                        else:
                            targets.append(body_edge(source, label, st, ctx, two_way=True))
                    source.term = Branch(cond=cond, then=targets[0], orelse=targets[1])
            else:
                if not resumable:
                    raise NotInlinedError(last.opinfo.name)
                self._cur.term = Leave(state=self._frame_state(last))

        return max_loop_co, any_mono

    def _meet(self, block: Block, ends: ta.Sequence[tuple[Block, State]]) -> State:
        """
        The state `block` is entered with where the ways out of a spliced body come together: each of `ends` jumps
        to it. A stack entry that differs by the way is a phi; a local that does is put in the frame and read from
        there.
        """

        first = ends[0][1]
        st = State(
            [],
            [],
            {k: v for k, v in first.ints.items() if all(s.ints.get(k) is v for _, s in ends)},
            {k: v for k, v in first.floats.items() if all(s.floats.get(k) is v for _, s in ends)},
            {k: v for k, v in first.types.items() if all(s.types.get(k) == v for _, s in ends)},
            {},
            {k: v for k, v in first.poly_types.items() if all(s.poly_types.get(k) == v for _, s in ends)},
            any(s.needs_frame_guard for _, s in ends),
        )
        for index in range(len(first.locals)):
            vals = [s.locals[index] for _, s in ends]
            flags = [s.live.get(index) for _, s in ends]
            if all(v is vals[0] for v in vals) and all(f is flags[0] for f in flags):
                st.locals.append(vals[0])
                if flags[0] is not None:
                    st.live[index] = flags[0]
                continue
            for end, s in ends:
                if is_pending(s.locals[index]):
                    self._materialize_local(index, block=end, state=s)
            st.locals.append(None)
        for depth in range(len(first.stack)):
            entries = [s.stack[depth] for _, s in ends]
            head = entries[0]
            if all(e.value is head.value and e.owned == head.owned and e.local == head.local for e in entries):
                st.stack.append(replace(head))
                continue
            if isinstance(head.value, Const) and all(
                    isinstance(e.value, Const) and e.value.obj is head.value.obj and e.local is None for e in entries):
                st.stack.append(Entry(self._emit(Const(obj=head.value.obj, type=head.value.type), block=block)))
                continue
            if isinstance(head.value, Null) and all(
                    isinstance(e.value, Null) and e.local is None for e in entries):
                st.stack.append(Entry(self._emit(Null(), block=block)))
                continue
            reps = {e.value.rep for e in entries}
            phi = ta.cast(Phi, self._graph.add(Phi(rep=Rep.REF)))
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
            block.phis.append(phi)
        for end, _ in ends:
            end.term = Jump(target=block)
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
            edge.term = Jump(target=target)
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
            cur = st.locals[index] = self._emit(LoadLocal(index=index), block=blk)
        twins = st.ints if rep is Rep.INT else st.floats
        twin = twins.get(cur)
        if twin is not None:
            return twin
        if rep is Rep.INT and isinstance(cur, Const) and type(cur.obj) is int and \
                -_COMPACT_LIMIT < cur.obj < _COMPACT_LIMIT:
            twin = self._emit(ConstInt(value=cur.obj), block=blk)
        elif rep is Rep.FLOAT and isinstance(cur, Const) and type(cur.obj) is float:
            twin = self._emit(ConstFloat(obj=cur.obj), block=blk)
        else:
            unbox = UnboxInt if rep is Rep.INT else UnboxFloat
            twin = self._emit(
                unbox(args=[cur], state=self._frame_state(first, st), maybe_null=maybe_null), block=blk)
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
            index for index, want in enumerate(join.entry_locals)
            if self._rereads and index not in join.local_phis and (
                (isinstance(want, (Value, Unbound)) and st.locals[index] is None) or
                (isinstance(want, Value) and isinstance(cur := st.locals[index], LoadLocal) and cur.index == index
                 and cur is not want))
        }
        if reread or (st.needs_frame_guard and any(v is not None for v in st.locals)):
            st.needs_frame_guard = False
            self._guard_frame(first, block=blk, state=st)
        else:
            st.needs_frame_guard = False
        for index, want in enumerate(join.entry_locals):
            local_phi = join.local_phis.get(index)
            cur = st.locals[index]
            if local_phi is not None and local_phi.rep is not Rep.REF:
                rep = check.not_none(local_phi.rep)
                live_phi = join.live_phis.get(index)
                if live_phi is None:
                    incoming[index] = self._number_of(index, rep, arrival, first)
                elif isinstance(cur, (Unbound, Safe)):
                    # no value this way in, or one the slot has: the number means nothing, and the flag says so
                    incoming[index] = self._emit(
                        ConstInt(value=0) if rep is Rep.INT else ConstFloat(obj=_ZERO), block=blk)
                    flags[index] = self._emit(ConstBool(value=False), block=blk)
                elif isinstance(cur, Value) and cur.rep is rep:
                    incoming[index] = cur
                    flags[index] = st.live.get(index) or self._emit(ConstBool(value=True), block=blk)
                else:
                    incoming[index] = self._number_of(index, rep, arrival, first)
                    flags[index] = self._emit(ConstBool(value=True), block=blk)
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
                    cur = self._emit(LoadLocal(index=index), block=blk)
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
        first = join.arrivals[0].state
        looping = len(join.arrivals) < self._preds[block.label]
        stores = self._loops.get(block.label, {}) if looping else {}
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
            phi = ta.cast(Phi, self._graph.add(Phi(rep=rep)))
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
                st.stack.append(replace(entries[0]))
                continue
            reps = {e.value.rep for e in entries}
            plain = len(reps) == 1 and not looping and all(e.local is None for e in entries)
            phi = phi_of(check.not_none(next(iter(reps))) if plain else Rep.REF)
            join.stack_phis.append(phi)
            st.stack.append(Entry(phi, owned=phi.rep is Rep.REF))
        numbers = 0  # the locals that are machine numbers in the block, so far (_MAX_NUMBER_LOCALS)
        for index in range(len(first.locals)):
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
            local: Local
            lives = [a.state.live.get(index) for a in join.arrivals]
            flagged = any(f is not None for f in lives)
            if all(v is vals[0] for v in vals) and all(f is lives[0] for f in lives) and not stored:
                local = vals[0]  # (where a loop comes back: nothing in the loop stores to it)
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
            elif bound:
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
        for phi in target.phis:
            types_ = {v.type for v in phi.incoming}
            if not looping and len(types_) == 1:
                phi.type = next(iter(types_))
        return st

    # blocks

    def _block(self, block: DecodedBlock) -> None:
        target = self._blocks[block.label]
        self._cur = target
        self._state = st = self._open(block) if block.label in self._joins else self._entry_states.pop(block.label)
        if len(st.stack) != block.entry_depth:
            raise HirUnsupportedError(
                'stack', f'{block.label} entered {len(st.stack)} deep, expected {block.entry_depth}')

        cut = self._cut(block)
        if cut is not None:
            for instr in block.instrs[:cut]:
                self._instr(instr)
            self._materialize_locals()
            self._materialize_stack()
            self._cur.term = Leave(state=self._frame_state(block.instrs[cut]))
            return

        last = block.instrs[-1]
        control = last.opinfo.control
        for instr in block.instrs[:-1]:
            self._instr(instr)

        term: Term
        if control != 'next' and self._recorder is not None:
            self._recorder.before(last)  # (an instruction that ends its block is lifted below, not by `_instr`)
        if control == 'next':
            self._instr(last)
            term = Jump(target=self._edge(self._cur, block.successors[0], self._state, two_way=False))
        elif control == 'jump':
            if last.opinfo.name == 'JUMP_BACKWARD':
                # the periodic check, with locals pending: written back on the way that may run Python, by the
                # lowering - which then asks after the frame itself (ops.BackEdge)
                if self._observed:
                    self._materialize_locals()  # (nothing pending in a frame that is read again after)
                self._materialize_stack()
                self._emit(BackEdge(instr=last, state=self._frame_state(last)))
                if self._observed:
                    self._forget()  # (it may run a signal's handler)
            term = Jump(target=self._edge(self._cur, block.successors[0], self._state, two_way=False))
        elif control == 'return':
            entry = self._state.stack.pop()
            if entry.local is not None:
                entry = self._boxed(entry)  # (the local's own object, as the interpreter returns it)
            term = Return(value=entry.value, owned=entry.owned)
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
            term = Raise(instr=last, state=self._frame_state(last))
        else:
            raise HirUnsupportedError('control', f'{last.opinfo.name} at {last.offset}')
        self._cur.term = term

    def _branch(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        st = self._state
        taken, fall = block.successors
        name = last.opinfo.name
        top = st.stack[-1]
        cond: Value
        when_set, when_clear = taken, fall
        ran = False
        given_up: Value | None = None
        if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') and top.value.rep in (Rep.BOOL, Rep.REF):
            # What these two pop is True or False itself: the compiler puts a TO_BOOL before them unless the
            # instruction before makes one of the two (a comparison, `in`, `is`, `not`), and the interpreter's own
            # test is which of the two objects it is. So is this one, whatever is known of the value's type; and
            # the reference, to an object nobody counts, is simply dropped.
            st.stack.pop()
            cond = top.value if top.value.rep is Rep.BOOL else self._emit(IsTrue(args=[top.value]))
            if name == 'POP_JUMP_IF_FALSE':
                when_set, when_clear = fall, taken
        elif name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and top.value.rep is Rep.REF:
            # Which object it is, asked; then the reference given up. None is nobody's to count: only on the way
            # where the value is something else is there anything to give up - there, on that edge, where it is a
            # reference of the stack's own to an object whose release may run something.
            st.stack.pop()
            cond = self._emit(IsNone(args=[top.value]))
            if top.owned and self._type_of(top) not in NO_FINALIZER:
                given_up = top.value
            else:
                self._release_number(top)
            if name == 'POP_JUMP_IF_NOT_NONE':
                when_set, when_clear = fall, taken
        else:
            cond = self._generic(last)
            ran = name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE')  # (a value not None is closed)
        source = self._cur
        ways: list[Block] = []
        if ran and self._observed:
            self._forget()
            ran = False
        for way, label in enumerate((when_set, when_clear)):
            if ran:
                ways.append(self._guarded_edge(source, label, st.copy()))
            elif given_up is not None and way == 1:
                ways.append(self._releasing_edge(source, label, st.copy(), last, given_up))
            else:
                ways.append(self._edge(source, label, st.copy(), two_way=True))
        return Branch(cond=cond, then=ways[0], orelse=ways[1])

    def _releasing_edge(self, source: Block, label: str, state: State, at: DecodedInstr, value: Value) -> Block:
        """An edge through a block of its own that first gives up `value`: what the branch `at` tested and popped."""

        edge = self._graph.new_block('edge')
        edge.preds = [source]
        edge.loop = source.loop
        outer = (self._cur, self._state)
        self._cur, self._state = edge, state
        try:
            self._release(at, [value], then=self._by_label[label].instrs[0])
            self._cur.term = Jump(target=self._edge(self._cur, label, self._state, two_way=False))
        finally:
            self._cur, self._state = outer
        return edge

    def _guarded_edge(self, source: Block, label: str, state: State, *, note: str = 'edge') -> Block:
        """An edge through a block of its own that first asks whether Python, having run, took a frame object."""

        edge = self._graph.new_block(note)
        edge.preds = [source]
        edge.loop = source.loop
        self._ran_python(self._by_label[label].instrs[0], block=edge, state=state)
        edge.term = Jump(target=self._edge(edge, label, state, two_way=False))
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
            return Yield(instr=last, state=state)
        return Leave(state=state)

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
            [Entry(self._emit(LoadStack(depth=d), block=entry), owned=True) for d in range(target.entry_depth)],
            [None] * self._nlocalsplus,
            {},
            {},
        )
        entry.term = Jump(target=self._edge(entry, label, state, two_way=False))
        return entry

    def _send(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        # (the receiver's code is Python: it runs with nothing pending, and each way out asks after the frame)
        self._materialize_locals()
        self._materialize_stack()
        st = self._state
        st.clear_types()
        source = self._cur
        state = self._frame_state(last)
        finished_label, yielded_label = block.successors
        ways: list[Block] = []
        for label, note in ((finished_label, 'send finished'), (yielded_label, 'send yielded')):
            after = st.copy()
            edge = self._graph.new_block(note)
            edge.preds = [source]
            edge.loop = source.loop
            # the value sent has been given up; what came back is in its place
            after.stack[-1] = Entry(self._emit(LoadStack(depth=len(st.stack) - 1), block=edge), owned=True)
            self._ran_python(self._by_label[label].instrs[0], block=edge, state=after)
            edge.term = Jump(target=self._edge(edge, label, after, two_way=False))
            ways.append(edge)
        return Send(instr=last, state=state, finished=ways[0], yielded=ways[1])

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
        # each way out through a block of its own; the item the body's way leaves on the frame is picked up in its
        body_state = st.copy()
        body_edge = self._graph.new_block('for body')
        body_edge.preds = [source]
        body_edge.loop = source.loop
        body_state.stack.append(Entry(self._emit(LoadStack(depth=len(st.stack)), block=body_edge), owned=True))
        if self._observed:
            self._forget(block=body_edge, state=body_state)
        body_edge.term = Jump(target=self._edge(body_edge, body_label, body_state, two_way=False))
        exhausted_edge = self._graph.new_block('for exhausted')
        exhausted_edge.preds = [source]
        exhausted_state = st.copy()
        if self._observed:
            self._forget(block=exhausted_edge, state=exhausted_state)
        exhausted_edge.term = Jump(target=self._edge(exhausted_edge, exhausted_label, exhausted_state, two_way=False))
        return ForIter(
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
        for block in order:
            for succ in block.successors if self._cut(block) is None else ():
                self._preds[succ] = self._preds.get(succ, 0) + 1
        for label in self._handlers:
            self._preds[label] = self._preds.get(label, 0) + 1  # (the way in from a landing pad)
        self._find_landings(order)
        landing_labels = {lbl for lbl, _ in self._landings.values()}
        for label in landing_labels:
            self._preds[label] = self._preds.get(label, 0) + 1  # (the way in from a read that found nothing)

        entry_label = self._decoded.entry_label
        # A function that begins with a loop - `while self._pending:` as its first statement: its first block is
        # come back to. The graph then starts in a block of its own, which is one more way into that one.
        looped_entry = bool(self._preds.get(entry_label))
        if looped_entry:
            self._preds[entry_label] += 1
        self._graph = graph = Graph(
            decoded=self._decoded, nlocalsplus=self._nlocalsplus, entry=None,  # type: ignore[arg-type]
            observed=self._observed, despecialized=self._despecialized)
        loops = [
            (i.target, i.offset) for i in self._decoded.instrs if i.target is not None and i.target <= i.offset]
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
            self._dispatch = Dispatch(start=graph.entry, start_offset=first.resume_offset)
            self._dispatch_at.term = self._dispatch
            graph.entry.preds = [self._dispatch_at]
            graph.entry = self._dispatch_at
        self._scan_loops(order)
        for label in sorted(self._handlers):
            self._dispatch.handlers.append(  # type: ignore[union-attr]
                ResumePoint(self._by_label[label].offset, self._enter_from_frame(label, 'handler')))
        for label in sorted(landing_labels):
            entry = self._landing_entries[label] = self._enter_from_frame(label, 'landing')
            self._dispatch.landings.append(  # type: ignore[union-attr]
                ResumePoint(self._by_label[label].offset, entry))

        self._cur = start if start is not None else self._blocks[entry_label]
        nargs = code.co_argcount + code.co_kwonlyargcount + \
            bool(code.co_flags & _CO_VARARGS) + bool(code.co_flags & _CO_VARKEYWORDS)
        locals_: list[Local] = []
        for index in range(self._nlocalsplus):
            if index < nargs:
                locals_.append(self._emit(LoadLocal(index=index)))
            elif index < code.co_nlocals:
                locals_.append(UNBOUND)
            else:
                locals_.append(None)
        entered = State([], locals_, {}, {})
        if start is not None:
            start.term = Jump(target=self._edge(start, entry_label, entered, two_way=False))
        else:
            self._entry_states[entry_label] = entered

        for block in order:
            self._block(block)
        return graph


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
        calls: CallPlans = NO_CALL_PLANS,
        plan_callee: ta.Callable[
            [types.CodeType, Profile, DecodedCode], tuple[CallPlans, tuple[object, ...]],
        ] | None = None,
        spliced: SplicedSites = NO_SPLICED_SITES,
        recording: Recording | None = None,
        speculates: bool = True,
        runnable: ta.Callable[[DecodedInstr], bool] | None = None,
        calls_python: ta.Callable[[DecodedInstr], bool] | None = None,
) -> Graph:
    return Lifter(
        code, decoded,
        nlocalsplus=nlocalsplus, profile=profile, profiles=profiles, observed=observed, dicts=dicts,
        watched=watched, despecialize=despecialize, calls=calls, plan_callee=plan_callee, spliced=spliced,
        recording=recording, speculates=speculates,
        runnable=runnable, calls_python=calls_python,
    ).lift()
