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
import struct
import sys
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_cellvars
from ....bytecode.consumers import consuming_call_across
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....clean import is_scratch_thread
from ....sites.handlers import HandlerLandingInfo
from ....utils import check
from ....utils.arena import Arena
from ...ir import ops as _ops
from ...ir.graphs import Block
from ...ir.graphs import Dispatch
from ...ir.graphs import Graph
from ...ir.graphs import Jump
from ...ir.graphs import ResumePoint
from ...ir.graphs import Return
from ...ir.ops import AllocInstance
from ...ir.ops import BoxBool
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import BuildDict
from ...ir.ops import BuildEmptyDict
from ...ir.ops import BuildTuple
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import Dup
from ...ir.ops import Generic
from ...ir.ops import GuardCell
from ...ir.ops import GuardGlobal
from ...ir.ops import GuardIs
from ...ir.ops import GuardNoFrameObject
from ...ir.ops import GuardNonNull
from ...ir.ops import GuardType
from ...ir.ops import IntToFloat
from ...ir.ops import Landing
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadStack
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import Op
from ...ir.ops import ReadGlobal
from ...ir.ops import Release
from ...ir.ops import SetFuncAttr
from ...ir.ops import StoreField
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualTuple
from ...ir.optraits import CALL_OPS
from ...ir.reps import Rep
from ...ir.states import CalleeFrame
from ...ir.states import FrameState
from ...ir.states import StackEntry
from ...ir.values import Phi
from ...ir.values import Value
from ...matching import CompiledMatcher
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.receivers import Receivers
from ...profiling.profile import Profile
from ...profiling.recording import Recorder
from ...profiling.recording import Recording
from ..attributes import AttributeRules
from ..builtins import BuiltinRules
from ..calls import CallRules
from ..errors import HirUnsupportedError
from ..inlining import NO_BOUND_SELF
from ..inlining import Inliner
from ..leaves import LeafRules
from ..plans import NO_CALL_PLANS
from ..plans import CallPlans
from ..rules import Lifting
from ..tracking import NO_FINALIZER
from ..tracking import NO_SPLICED_SITES
from ..tracking import NUMBERS
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import Local
from ..tracking import NotInlinedError
from ..tracking import SplicedSites
from ..tracking import State
from ..tracking import TypeFact
from ..tracking import fixed_type
from ..tracking import is_definition
from ..tracking import is_pending
from .arith import ArithLifter
from .arrays import ArrayTypeInferrer
from .constants import _CELL_REF
from .constants import _CO_VARARGS
from .constants import _CO_VARKEYWORDS
from .constants import _COMPACT_LIMIT
from .constants import _EXACT_FLOAT_INT
from .constants import _HAS_DEFAULT_FACTORY
from .constants import _LOCAL_WRITERS
from .constants import _MAX_NUMBER_LOCALS
from .constants import _NO_PYTHON
from .constants import _SPECULATED
from .constants import _STOPITERATION_ERROR
from .constants import _Join
from .constants import _phi_preserves_type
from .containers import ContainerAndOpLifter
from .control import ControlLifter
from .controlrules import default_control_matcher
from .instrrules import default_instr_matcher
from .joins import JoinAndLoopLifter


##


_UNESCAPED_LOCAL_FUNC_OPS = frozenset({
    StoreLocal,
    SwapLocal,
    Release,
    Close,
    Dup,
    MaterializeLocal,
})

_VARKW_CLOBBER_OPS = CALL_OPS | frozenset({
    _ops.StoreDictItem,
    _ops.DictPop,
    Generic,
    _ops.Leaf,
    _ops.CallGetter,
    _ops.CallMapCtor,
})


def _pkg_limit(name: str, default: int) -> int:
    pkg = sys.modules.get(check.not_none(__package__))
    if pkg is None:
        return default
    return int(getattr(pkg, name, default))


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
            instr_matcher: CompiledMatcher | None = None,
            control_matcher: CompiledMatcher | None = None,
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

        self._instr_matcher = instr_matcher if instr_matcher is not None else default_instr_matcher()
        self._instr_table = self._instr_matcher.table
        self._instr_fallback = self._instr_matcher.fallback
        self._control_matcher = control_matcher if control_matcher is not None else default_control_matcher()
        self._control_table = self._control_matcher.table
        self._control_fallback = self._control_matcher.fallback
        self._arrays = ArrayTypeInferrer(self)
        self._arith = ArithLifter(self)
        self._containers = ContainerAndOpLifter(self)
        self._joins_lifter = JoinAndLoopLifter(self)
        self._control = ControlLifter(self)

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
                if type(op) in _UNESCAPED_LOCAL_FUNC_OPS:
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
        return self._joins_lifter.number_fed(store)

    def lift_instr(self, instr: DecodedInstr) -> None:
        self._instr(instr)

    def meet(self, block: Block, ends: ta.Sequence[tuple[Block, State]]) -> State:
        return self._joins_lifter.meet(block, ends)

    def loop_kind(self, for_iter: DecodedInstr) -> str | None:
        return self._control.loop_kind(for_iter)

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
            _pkg_limit('MAX_UNCONDITIONAL_CALLOUTS', 0),
            _pkg_limit('MAX_MONO_CALLOUTS', 1),
            _pkg_limit('MAX_CONDITIONAL_CALLOUTS', 2),
            _pkg_limit('MAX_LOOP_CALLOUTS', 0),
            _pkg_limit('MAX_VARARGS_WRAPPER_OPS', 55),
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
        return self._arrays.array_elem_kind(instr, container)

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

    def landing(self, instr: DecodedInstr, state: FrameState, exc_name: str = 'AttributeError') -> Landing | None:
        return self._control.landing(instr, state, exc_name)

    def can_elide_empty_kwargs(self, instr: DecodedInstr) -> bool:
        return self._containers.can_elide_empty_kwargs(instr)

    def is_reraise_only_handler(self, instr: DecodedInstr) -> bool:
        return self._control.is_reraise_only_handler(instr)

    def is_cold_exc_handler(self, instr: DecodedInstr) -> bool:
        return self._control.is_cold_exc_handler(instr)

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
        return self._control.cold_branch_way(last, when_set, when_clear, by_label, in_inline=in_inline)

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

    def _edge(self, source: Block, label: str, state: State, *, two_way: bool) -> Block:
        return self._joins_lifter.edge(source, label, state, two_way=two_way)

    # emitting

    def _emit(self, op: Op, *, block: Block | None = None) -> Op:
        if self.fresh_varkw_dicts and type(op) in _VARKW_CLOBBER_OPS:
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
                ),
                block=block,
            )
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

    # generic / frame / locals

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
                block is None and
                self._inline is None and
                not st.live and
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

    def _store_fast_store_fast(self, instr: DecodedInstr) -> None:
        st = self._state
        i1, i2 = instr.oparg >> 4, instr.oparg & 15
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
            [
                self._store_fast(i1, instr=instr, guard=False),
                self._store_fast(i2, instr=instr, guard=False),
            ],
        )

    def _store_fast_load_fast(self, instr: DecodedInstr) -> None:
        st = self._state
        dst_i, src_i = instr.oparg >> 4, instr.oparg & 15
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

    # instruction dispatch

    def _instr(self, instr: DecodedInstr) -> None:
        name = instr.opinfo.name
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
            return

        if self._inline is not None and instr.offset in self._callee_despecialized and name in _SPECULATED:
            # Propagate callee storm despecialization into spliced bodies: keep direct non-speculative calls when
            # possible, else abort splicing so the caller invokes the callee's own compiled code with Generic fallback.
            if name == 'CALL' and self._calls.call(instr, speculate=False):
                return
            if name == 'CALL_KW' and self._calls.call_kw(instr):
                return
            raise NotInlinedError('callee site despecialized')

        fn = self._instr_table.get(name)
        if fn is not None:
            fn(self, instr)
        elif (fb := self._instr_fallback) is not None:
            fb(self, instr)

    # objects / cells / globals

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
            LoadField, args=[cell], offset=_CELL_REF, valid_offset=0, state=self._frame_state(instr),
        ))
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
        if (
                val.local is not None or
                val.value.rep is not Rep.REF or
                isinstance(val.value, (VirtualTuple, VirtualEmptyDict))
        ):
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
                LoadField, args=[cell_val], offset=_CELL_REF, valid_offset=0, state=self._frame_state(instr),
            ))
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

    # driver & cleanup

    def lift(self) -> Graph:
        code = self._code
        ctrl = self._control
        order = ctrl.order()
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
                ctrl.cut(block) is None and
                block.successors[0] in self._by_label and
                self._by_label[block.successors[0]].instrs[0].opinfo.name == 'END_SEND'
            )
        }
        for block in order:
            for succ in block.successors if ctrl.cut(block) is None else ():
                self._preds[succ] = self._preds.get(succ, 0) + 1

        for label in self._handlers:
            self._preds[label] = self._preds.get(label, 0) + 1  # (the way in from a landing pad)
        for label in send_resumes:
            self._preds[label] = self._preds.get(label, 0) + 1  # (the way in from paal_yf_step at END_SEND)
        ctrl.find_landings(order)
        landing_labels = {lbl for lbl, _, _ in self._landings.values()}
        for label in landing_labels:
            self._preds[label] = self._preds.get(label, 0) + 1  # (the way in from a read that found nothing)

        entry_label = self._decoded.entry_label

        # A function that begins with a loop - `while self._pending:` as its first statement: its first block is
        # come back to. The graph then starts in a block of its own, which is one more way into that one.
        looped_entry = bool(self._preds.get(entry_label))
        if looped_entry:
            self._preds[entry_label] += 1
        argcount = (
            code.co_argcount +
            code.co_kwonlyargcount +
            (1 if code.co_flags & 0x04 else 0) +
            (1 if code.co_flags & 0x08 else 0)
        )
        never_called = frozenset(
            ins.offset
            for ins in self._decoded.instrs
            if ins.opinfo.name in ('CALL', 'CALL_KW') and
            (cal := self._profile.read(Callees, ins.offset)) is not None and
            cal.kind == 'never'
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
            if i.target is not None and i.target <= i.offset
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

        self._joins_lifter.scan_loops(order)
        for label in sorted(self._handlers):
            self._dispatch.handlers.append(  # type: ignore[union-attr]
                ResumePoint(
                    self._by_label[label].offset,
                    ctrl.enter_from_frame(label, 'handler'),
                ),
            )

        for label in sorted(landing_labels):
            entry = self._landing_entries[label] = ctrl.enter_from_frame(label, 'landing')
            self._dispatch.landings.append(  # type: ignore[union-attr]
                ResumePoint(
                    self._by_label[label].offset,
                    entry,
                ),
            )

        for label in sorted(send_resumes):
            self._dispatch.resumes.append(  # type: ignore[union-attr]
                ResumePoint(
                    self._by_label[label].offset,
                    ctrl.enter_from_frame(label, 'resume'),
                ),
            )

        self._cur = start if start is not None else self._blocks[entry_label]
        nargs = (
            code.co_argcount +
            code.co_kwonlyargcount +
            bool(code.co_flags & _CO_VARARGS) +
            bool(code.co_flags & _CO_VARKEYWORDS)
        )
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
            ctrl.block(block)
        for phi, want_cls in self._typed_loop_phis.items():
            if not phi.incoming or not all(_phi_preserves_type(inc, phi, want_cls) for inc in phi.incoming):
                raise HirUnsupportedError('join', f'loop stack phi {phi.name} changed type')
        return graph

    def dispose(self) -> None:
        """Break lifter <-> rule helper cycles so temporary lifting state is reclaimed immediately by refcounting."""

        self._arrays = None  # type: ignore[assignment]
        self._arith = None  # type: ignore[assignment]
        self._containers = None  # type: ignore[assignment]
        self._joins_lifter = None  # type: ignore[assignment]
        self._control = None  # type: ignore[assignment]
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
