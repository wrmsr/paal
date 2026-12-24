"""
Shared lifting inputs, mutable per-lift state, and leaf `LiftContext` implementing `Lifting` with zero
collaborator references.
"""
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_bytes
from ....bytecode.codeattrs import code_cellvars
from ....bytecode.consumers import consuming_call_across
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import UnsupportedError
from ....bytecode.decoding import decode
from ....clean import is_scratch_thread
from ....sites.handlers import HandlerLandingInfo
from ....sites.handlers import handler_stop_value_info
from ....sites.handlers import handler_unseen_info
from ....utils import check
from ....utils import dataclasses as dc
from ...ir import ops as _ops
from ...ir.graphs import Block
from ...ir.graphs import Dispatch
from ...ir.graphs import Graph
from ...ir.graphs import Return
from ...ir.ops import AllocInstance
from ...ir.ops import BoxBool
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import BuildDict
from ...ir.ops import BuildEmptyDict
from ...ir.ops import BuildTuple
from ...ir.ops import Call
from ...ir.ops import CallBuiltin
from ...ir.ops import CallC
from ...ir.ops import CallKnown
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import Dup
from ...ir.ops import Generic
from ...ir.ops import GuardCell
from ...ir.ops import GuardGlobal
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
from ...ir.ops import PopExcept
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
from ...profiling.kinds.branches import Branches
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.receivers import Receivers
from ...profiling.profile import Profile
from ..errors import HirUnsupportedError
from ..inlining.common import DEFAULT_INLINING_CONFIG
from ..inlining.common import InliningConfig
from ..inlining.common import SpliceBudget
from ..plans import NO_CALL_PLANS
from ..plans import CallPlans
from ..rules import Lifting
from ..tracking import NO_FINALIZER
from ..tracking import NO_SPLICED_SITES
from ..tracking import NUMBERS
from ..tracking import SAFE
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import NotInlinedError
from ..tracking import SplicedSites
from ..tracking import State
from ..tracking import TypeFact
from ..tracking import fixed_type
from ..tracking import is_definition
from ..tracking import is_pending
from .constants import _CELL_REF
from .constants import _CO_VARARGS
from .constants import _CO_VARKEYWORDS
from .constants import _COLD_BRANCH_MIN
from .constants import _COLD_CONST_RET_PRE
from .constants import _COLD_HARMFUL_OPS
from .constants import _COMMON_CONSTANTS
from .constants import _COMPACT_LIMIT
from .constants import _EXACT_FLOAT_INT
from .constants import _HAS_DEFAULT_FACTORY
from .constants import _INTERPRETED
from .constants import _LOCAL_WRITERS
from .constants import _LOOP_KINDS
from .constants import _MAX_NUMBER_LOCALS
from .constants import _NO_PYTHON
from .constants import _STOPITERATION_ERROR
from .constants import _Join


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

_ELIDABLE_EXCS: tuple[tuple[str, type[BaseException]], ...] = (
    ('AttributeError', AttributeError),
    ('KeyError', KeyError),
    ('IndexError', IndexError),
    ('StopIteration', StopIteration),
)
_ELIDABLE_EXC_MAP: ta.Mapping[str, type[BaseException]] = frozendict(_ELIDABLE_EXCS)


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LiftInputs:
    """Immutable inputs and tuning configuration for a single bytecode-to-HIR lift."""

    code: types.CodeType
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    nlocalsplus: int
    profile: Profile = dc.field() | dc.field_options(repr_fn='short')
    profiles: ta.Callable[[types.CodeType], Profile | None] | None = (
        dc.field(default=None) | dc.field_options(repr_fn='or_none')
    )
    observed: bool = False
    dicts: tuple[dict, dict] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    watched: bool = False
    despecialized: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    big_ints: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    managed_dict: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    calls: CallPlans = dc.field(default=NO_CALL_PLANS) | dc.field_options(repr_fn='short')
    plan_callee: ta.Callable[
        [types.CodeType, Profile, DecodedCode],
        tuple[CallPlans, ta.Sequence[object]],
    ] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    spliced: SplicedSites = NO_SPLICED_SITES
    speculates: bool = True
    direct_entries: bool = True
    runnable: ta.Callable[[DecodedInstr], bool] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    calls_python: ta.Callable[[DecodedInstr], bool] | None = (
        dc.field(default=None) | dc.field_options(repr_fn='or_none')
    )
    check_abort: ta.Callable[[], None] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    frameless_cache: dict[int, bool] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    unboxed_sig_cache: dict[int, int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    allow_instrumented: bool = False
    inlining: InliningConfig = DEFAULT_INLINING_CONFIG
    is_recording: bool = False
    counted_splice_offsets: ta.AbstractSet[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class _LiftState:
    """Mutable working state shared across all lifting collaborators (zero collaborator refs)."""

    code: types.CodeType
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    profile: Profile = dc.field() | dc.field_options(repr_fn='short')
    call_plans: CallPlans = dc.field() | dc.field_options(repr_fn='short')
    big_ints: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    by_label: dict[str, DecodedBlock] = dc.field() | dc.field_options(repr_fn='short')
    ordered: list[DecodedInstr] = dc.field() | dc.field_options(repr_fn='short')
    at: dict[int, int] = dc.field() | dc.field_options(repr_fn='short')
    callee_despecialized: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    callee_managed_dict: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    inline: Inline | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    dispatch: Dispatch | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    dispatch_at: Block | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    handlers: set[str] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    landings: dict[int, tuple[str, frozenset[str], HandlerLandingInfo]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    landing_pop_except_offsets: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    in_stopval_landing: bool = False
    landing_entries: dict[str, Block] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    graph: Graph = dc.field(default=None) | dc.field_options(repr_fn='short')  # type: ignore[assignment]
    blocks: dict[str, Block] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    preds: dict[str, int] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    phi_home: dict[Phi, str] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    typed_loop_phis: dict[Phi, type] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    entry_states: dict[str, State] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    joins: dict[str, _Join] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    loops: dict[str, dict[int, Rep | None]] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    loop_unprofiled_ints: dict[str, set[int]] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    loop_members: dict[str, frozenset[str]] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    loop_reentered: set[str] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    loop_number_locals: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    cur: Block = dc.field(default=None) | dc.field_options(repr_fn='short')  # type: ignore[assignment]
    state: State = dc.field(default=None) | dc.field_options(repr_fn='short')  # type: ignore[assignment]
    sites_of: DecodedCode | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    sites: dict[int, tuple[DecodedBlock, int]] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    null_done: tuple[int, int] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    resumed: bool = False
    await_end: DecodedInstr | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    await_done: bool = False
    taken: set[tuple[int, int]] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    fresh_varkw_dicts: set[Value] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    local_funcs: dict[Value, tuple[types.CodeType, tuple[Value, ...] | None]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    local_genexprs: dict[Value, tuple[types.CodeType, tuple[Value, ...] | None]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    range_args: dict[Value, tuple[Value, Value, Value]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    hint_types: dict[Value, type | None] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    callee_plans: dict[types.CodeType, tuple[CallPlans, ta.Sequence[object]]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    budget: SpliceBudget = dc.field(default_factory=SpliceBudget)


##


class LiftContext(Lifting):
    """Leaf context owning `LiftInputs` + `_LiftState` and all graph-emitting / frame-state primitives."""

    def __init__(self, inputs: LiftInputs) -> None:
        super().__init__()

        self._inputs = inputs
        ordered = sorted(inputs.decoded.instrs, key=lambda i: i.offset)
        self._st = _LiftState(
            code=inputs.code,
            decoded=inputs.decoded,
            profile=inputs.profile,
            call_plans=inputs.calls,
            big_ints=inputs.big_ints,
            by_label={b.label: b for b in inputs.decoded.blocks},
            ordered=ordered,
            at={instr.offset: at for at, instr in enumerate(ordered)},
        )

    # Inputs & state accessors

    @property
    def inputs(self) -> LiftInputs:
        return self._inputs

    @property
    def st(self) -> _LiftState:
        return self._st

    @property
    def graph(self) -> Graph:
        return self._st.graph

    @property
    def cur(self) -> Block:
        return self._st.cur

    @cur.setter
    def cur(self, value: Block) -> None:
        self._st.cur = value

    @property
    def state(self) -> State:
        return self._st.state

    @state.setter
    def state(self, value: State) -> None:
        self._st.state = value

    @property
    def code(self) -> types.CodeType:
        return self._st.code

    @code.setter
    def code(self, value: types.CodeType) -> None:
        self._st.code = value

    @property
    def decoded(self) -> DecodedCode:
        return self._st.decoded

    @decoded.setter
    def decoded(self, value: DecodedCode) -> None:
        self._st.decoded = value

    @property
    def profile(self) -> Profile:
        return self._st.profile

    @profile.setter
    def profile(self, value: Profile) -> None:
        self._st.profile = value

    @property
    def call_plans(self) -> CallPlans:
        return self._st.call_plans

    @call_plans.setter
    def call_plans(self, value: CallPlans) -> None:
        self._st.call_plans = value

    @property
    def big_ints(self) -> frozenset[int]:
        return self._st.big_ints

    @big_ints.setter
    def big_ints(self, value: frozenset[int]) -> None:
        self._st.big_ints = value

    @property
    def callee_despecialized(self) -> frozenset[int]:
        return self._st.callee_despecialized

    @callee_despecialized.setter
    def callee_despecialized(self, value: frozenset[int]) -> None:
        self._st.callee_despecialized = value

    @property
    def callee_managed_dict(self) -> frozenset[int]:
        return self._st.callee_managed_dict

    @callee_managed_dict.setter
    def callee_managed_dict(self, value: frozenset[int]) -> None:
        self._st.callee_managed_dict = value

    @property
    def inline(self) -> Inline | None:
        return self._st.inline

    @inline.setter
    def inline(self, value: Inline | None) -> None:
        self._st.inline = value

    @property
    def ordered(self) -> list[DecodedInstr]:
        return self._st.ordered

    @ordered.setter
    def ordered(self, value: list[DecodedInstr]) -> None:
        self._st.ordered = value

    @property
    def at(self) -> dict[int, int]:
        return self._st.at

    @at.setter
    def at(self, value: dict[int, int]) -> None:
        self._st.at = value

    @property
    def taken(self) -> set[tuple[int, int]]:
        return self._st.taken

    @taken.setter
    def taken(self, value: set[tuple[int, int]]) -> None:
        self._st.taken = value

    @property
    def null_done(self) -> tuple[int, int] | None:
        return self._st.null_done

    @null_done.setter
    def null_done(self, value: tuple[int, int] | None) -> None:
        self._st.null_done = value

    @property
    def await_end(self) -> DecodedInstr | None:
        return self._st.await_end

    @await_end.setter
    def await_end(self, value: DecodedInstr | None) -> None:
        self._st.await_end = value

    @property
    def await_done(self) -> bool:
        return self._st.await_done

    @await_done.setter
    def await_done(self, value: bool) -> None:
        self._st.await_done = value

    @property
    def fresh_varkw_dicts(self) -> set[Value]:
        return self._st.fresh_varkw_dicts

    @property
    def local_funcs(self) -> dict[Value, tuple[types.CodeType, tuple[Value, ...] | None]]:
        return self._st.local_funcs

    @property
    def local_genexprs(self) -> dict[Value, tuple[types.CodeType, tuple[Value, ...] | None]]:
        return self._st.local_genexprs

    @property
    def callee_plans(self) -> dict[types.CodeType, tuple[CallPlans, ta.Sequence[object]]]:
        return self._st.callee_plans

    @property
    def budget(self) -> SpliceBudget:
        return self._st.budget

    @property
    def by_label(self) -> dict[str, DecodedBlock]:
        return self._st.by_label

    @property
    def blocks(self) -> dict[str, Block]:
        return self._st.blocks

    @property
    def preds(self) -> dict[str, int]:
        return self._st.preds

    @property
    def phi_home(self) -> dict[Phi, str]:
        return self._st.phi_home

    @property
    def typed_loop_phis(self) -> dict[Phi, type]:
        return self._st.typed_loop_phis

    @property
    def entry_states(self) -> dict[str, State]:
        return self._st.entry_states

    @property
    def joins(self) -> dict[str, _Join]:
        return self._st.joins

    @property
    def loops(self) -> dict[str, dict[int, Rep | None]]:
        return self._st.loops

    @property
    def loop_unprofiled_ints(self) -> dict[str, set[int]]:
        return self._st.loop_unprofiled_ints

    @property
    def loop_members(self) -> dict[str, frozenset[str]]:
        return self._st.loop_members

    @property
    def loop_reentered(self) -> set[str]:
        return self._st.loop_reentered

    @property
    def loop_number_locals(self) -> frozenset[int]:
        return self._st.loop_number_locals

    @loop_number_locals.setter
    def loop_number_locals(self, value: frozenset[int]) -> None:
        self._st.loop_number_locals = value

    @property
    def handlers(self) -> set[str]:
        return self._st.handlers

    @handlers.setter
    def handlers(self, value: set[str]) -> None:
        self._st.handlers = value

    @property
    def landings(self) -> dict[int, tuple[str, frozenset[str], HandlerLandingInfo]]:
        return self._st.landings

    @property
    def in_stopval_landing(self) -> bool:
        return self._st.in_stopval_landing

    @in_stopval_landing.setter
    def in_stopval_landing(self, value: bool) -> None:
        self._st.in_stopval_landing = value

    @property
    def landing_entries(self) -> dict[str, Block]:
        return self._st.landing_entries

    @property
    def dispatch(self) -> Dispatch | None:
        return self._st.dispatch

    @dispatch.setter
    def dispatch(self, value: Dispatch | None) -> None:
        self._st.dispatch = value

    @property
    def dispatch_at(self) -> Block | None:
        return self._st.dispatch_at

    @dispatch_at.setter
    def dispatch_at(self, value: Block | None) -> None:
        self._st.dispatch_at = value

    @property
    def resumed(self) -> bool:
        return self._st.resumed

    @resumed.setter
    def resumed(self, value: bool) -> None:
        self._st.resumed = value

    @property
    def nlocalsplus(self) -> int:
        return self._inputs.nlocalsplus

    @property
    def observed(self) -> bool:
        return self._inputs.observed

    @property
    def rereads(self) -> bool:
        return not self._inputs.observed

    @property
    def speculates(self) -> bool:
        return self._inputs.speculates

    @property
    def direct_entries(self) -> bool:
        return self._inputs.direct_entries

    @property
    def dicts(self) -> tuple[dict, dict] | None:
        return self._inputs.dicts

    @property
    def watched(self) -> bool:
        return self._inputs.watched and self._inputs.dicts is not None

    @property
    def despecialized(self) -> frozenset[int]:
        return self._inputs.despecialized

    @property
    def spliced(self) -> SplicedSites:
        return self._inputs.spliced

    @property
    def profiles(self) -> ta.Callable[[types.CodeType], Profile | None] | None:
        return self._inputs.profiles

    @property
    def plan_callee(
            self,
    ) -> ta.Callable[[types.CodeType, Profile, DecodedCode], tuple[CallPlans, ta.Sequence[object]]] | None:
        return self._inputs.plan_callee

    @property
    def allow_instrumented(self) -> bool:
        return self._inputs.allow_instrumented

    @property
    def inlining(self) -> InliningConfig:
        return self._inputs.inlining

    @property
    def is_recording(self) -> bool:
        return self._inputs.is_recording

    def is_counted_splice(self, offset: int) -> bool:
        return offset in self._inputs.counted_splice_offsets

    def inlining_limits(self) -> tuple[int, int, int, int, int]:
        cfg = self._inputs.inlining
        return (
            cfg.max_unconditional_callouts,
            cfg.max_mono_callouts,
            cfg.max_conditional_callouts,
            cfg.max_loop_callouts,
            cfg.max_varargs_wrapper_ops,
        )

    def init_graph(self, graph: Graph) -> None:
        self._st.graph = graph

    def dispose_graph(self) -> None:
        """Dispose any partially constructed `Graph` when lifting aborts with an exception."""

        graph = self._st.graph
        if graph is not None:
            self._st.graph = None  # type: ignore[assignment]
            graph.dispose()

    # Local-function / range / type / cache queries

    def local_func(self, val: Value) -> tuple[types.CodeType, tuple[Value, ...] | None] | None:
        return self._st.local_funcs.get(val)

    def local_genexpr(self, val: Value) -> tuple[types.CodeType, tuple[Value, ...] | None] | None:
        return self._st.local_genexprs.get(val)

    def range_args(self, val: Value) -> tuple[Value, Value, Value] | None:
        return self._st.range_args.get(val)

    def note_range_args(self, range_val: Value, args: tuple[Value, Value, Value]) -> None:
        self._st.range_args[range_val] = args

    def is_local_func_unescaped(self, fn_val: Value) -> bool:
        """Whether `fn_val` (from MAKE_FUNCTION) has never escaped to any call, heap store, or container."""

        if self._inputs.observed:
            return False

        for blk in self._st.graph.blocks:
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

        st = self._st
        if st.inline is None:
            if instr.offset in self._inputs.managed_dict:
                return True
        elif (
                st.inline.call_state.instr.offset in self._inputs.managed_dict or
                instr.offset in st.callee_managed_dict
        ):
            return True

        return _rt.type_keys_overflowed(cls)

    def known_type(self, v: Value) -> type | None:
        fact = self._st.state.types.get(v)
        return fact.cls if fact is not None else v.type

    def hint_type(self, v: Value) -> type | None:
        if not self._inputs.speculates or self._inputs.observed:
            return None
        if isinstance(v, AllocInstance):
            return v.cls
        return self._st.hint_types.get(v)

    def is_state_frameless(self, state_addr: int) -> bool:
        cache = self._inputs.frameless_cache
        if cache is not None:
            cached = cache.get(state_addr)
            if cached is not None:
                return cached
            res = _rt.state_frameless_status(state_addr) == 1
            cache[state_addr] = res
            return res

        return _rt.state_frameless_status(state_addr) == 1

    def state_unboxed_sig(self, state_addr: int) -> int:
        cache = self._inputs.unboxed_sig_cache
        if cache is not None:
            cached = cache.get(state_addr)
            if cached is not None:
                return cached
            res = _rt.state_unboxed_sig(state_addr)
            cache[state_addr] = res
            return res

        return _rt.state_unboxed_sig(state_addr)

    def is_static_null(self, v: Value) -> bool:
        """
        Whether `v` is guaranteed to remain `Null` across loop iterations. In a generator (`self.resumed`), a
        `YIELD_VALUE` resume point added after lifting `FOR_ITER` can re-enter the loop with a CPython virtual
        iterator's tagged int in `stack[-1]`, so a loop-header `Phi` is only statically `Null` when `not self.resumed`.
        """

        if isinstance(v, Null):
            return True
        if self._st.resumed and self._st.inline is None:
            return False
        return isinstance(v, Phi) and bool(v.incoming) and all(isinstance(x, Null) for x in v.incoming)

    def site(self, instr: DecodedInstr) -> tuple[DecodedBlock, int] | None:
        """The block `instr` is in, and where in it."""

        st = self._st
        decoded = st.decoded
        if st.sites_of is not decoded:
            st.sites_of = decoded
            st.sites = {i.offset: (block, k) for block in decoded.blocks for k, i in enumerate(block.instrs)}

        pair = st.sites.get(instr.offset)
        return pair if pair is not None and pair[0].instrs[pair[1]] is instr else None

    def _one_constant(self, v: Value, through: set[Value]) -> Value | None:
        if isinstance(v, (Const, Null)):
            return v
        st = self._st
        if not isinstance(v, Phi) or len(v.incoming) != st.preds.get(st.phi_home.get(v, ''), -1):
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
        st = self._st.state
        entry = st.stack[-depth]
        if isinstance(entry.value, Phi) and entry.local is None:
            one = self._one_constant(entry.value, set())
            if one is not None:
                # (a constant's reference is counted by nobody: the phi's, one of those, is simply let go)
                st.stack[-depth] = Entry(one)

        return st.stack[-depth].value

    def take(self, instr: DecodedInstr) -> None:
        self._st.taken.add((id(self._st.code), instr.offset))

    def skip(self, instr: DecodedInstr) -> None:
        self._st.null_done = (id(self._st.code), instr.offset)

    def next_in_block(self, instr: DecodedInstr) -> DecodedInstr | None:
        site = self.site(instr)
        if site is None or site[1] + 1 >= len(site[0].instrs):
            return None
        return site[0].instrs[site[1] + 1]

    def paired_null(self, instr: DecodedInstr) -> DecodedInstr | None:
        site = self.site(instr)
        if site is None:
            return None
        block, k = site
        if k + 2 >= len(block.instrs) or block.instrs[k + 1].opinfo.name != 'PUSH_NULL':
            return None
        if consuming_call_across(self._st.decoded, block, k) is None:
            return None
        return block.instrs[k + 1]

    def can_elide_empty_kwargs(self, instr: DecodedInstr) -> bool:
        st = self._st
        if not self._inputs.speculates or instr.oparg != 0:
            return False
        if st.inline is None and instr.offset in self._inputs.despecialized:
            return False

        site = self.site(instr)
        if site is None or site[1] + 3 >= len(site[0].instrs):
            return False
        load, merge, call = site[0].instrs[site[1] + 1:site[1] + 4]
        if (
                load.opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or
                (merge.opinfo.name, merge.oparg) != ('DICT_MERGE', 1) or
                call.opinfo.name != 'CALL_FUNCTION_EX'
        ):
            return False

        lv = st.state.locals[load.oparg]
        if st.inline is not None:
            return isinstance(lv, VirtualEmptyDict) or (isinstance(lv, BuildDict) and lv in st.fresh_varkw_dicts)
        if not (st.code.co_flags & _CO_VARKEYWORDS):
            return False
        varkw_idx = st.code.co_argcount + st.code.co_kwonlyargcount + bool(st.code.co_flags & _CO_VARARGS)
        return (
            load.oparg == varkw_idx and
            (
                lv is None or
                lv is SAFE or
                (
                    isinstance(lv, Value) and
                    lv.rep is Rep.REF and
                    not isinstance(lv, VirtualTuple)
                )
            )
        )

    # Emitting & frame states

    def emit(self, op: Op) -> Op:
        return self.emit_at(op)

    def emit_at(self, op: Op, *, block: Block | None = None) -> Op:
        st = self._st
        if st.fresh_varkw_dicts and type(op) in _VARKW_CLOBBER_OPS:
            st.fresh_varkw_dicts.clear()
        st.graph.add(op)
        (block if block is not None else st.cur).ops.append(op)
        return op

    def pin(self, obj: object) -> None:
        self._st.graph.pins.append(obj)

    def record_class_assumption(
            self,
            kind: str,
            cls: type,
            attr: str,
            expected: object = None,
            *,
            flag: bool = False,
            extra_obj: object = None,
            extra_str: str = '',
    ) -> None:
        self._st.graph.class_assumptions.append((kind, cls, attr, expected, flag, extra_obj, extra_str))

    def pin_synth_tuple(self, tup: tuple[ta.Any, ...]) -> None:
        graph = self._st.graph
        if is_scratch_thread():
            for item in tup:
                graph.pins.append(item)
            graph.synth_tuples.add(id(tup))
        else:
            graph.pins.append(tup)

    @staticmethod
    def _virtual_drops(stack: ta.Sequence[Entry]) -> list[Value]:
        out: list[Value] = []
        for e in stack:
            if isinstance(e.value, VirtualBoundMethod):
                out.append(e.value.args[0])
                if e.value.obj_owned:
                    out.append(e.value.args[1])
        return out

    def frame_state(self, instr: DecodedInstr, *, next_instr: DecodedInstr | None = None) -> FrameState:
        return self.frame_state_at(instr, next_instr=next_instr)

    def frame_state_at(
            self,
            instr: DecodedInstr,
            state: State | None = None,
            *,
            next_instr: DecodedInstr | None = None,
    ) -> FrameState:
        st = state if state is not None else self._st.state
        ctx = self._st.inline
        if ctx is not None:
            own = [*ctx.deferred, *(ta.cast(Value, st.locals[i]) for i in sorted(ctx.owned_locals))]
            own += [e.value for e in st.stack if e.owned and e.value.rep is Rep.REF]
            own += self._virtual_drops(st.stack)
            cs = ctx.call_state
            if ctx.resumed is None:
                return FrameState(cs.instr, cs.stack, cs.pending, cs.live, (*cs.drops, *own), cs.callee)

            if any(v is not UNBOUND and not isinstance(v, Value) for v in st.locals):
                raise NotInlinedError('a local of the body that is not a value')

            callee = CalleeFrame(
                check.not_none(ctx.func),
                instr,
                tuple(v if isinstance(v, Value) else None for v in st.locals),
                tuple(StackEntry(e.value, e.owned, e.local) for e in st.stack),
                ctx.resumed,
                ctx.done or (ctx.parent_frame is not None and ctx.parent_frame.done),
                ctx.window,
                ctx.quiet,
                ctx.parent_frame,
                next_instr.resume_offset if next_instr is not None else -1,
                next_instr is not None and instr.opinfo.name == 'GET_ITER',
                ctx.ctor_inst,
            )
            return FrameState(cs.instr, cs.stack, cs.pending, cs.live, (*cs.drops, *own), callee)

        return FrameState(
            instr,
            tuple(StackEntry(e.value, e.owned, e.local) for e in st.stack),
            tuple((i, ta.cast(Value, v)) for i, v in enumerate(st.locals) if is_pending(v)),
            tuple((i, flag) for i, flag in sorted(st.live.items()) if is_pending(st.locals[i])),
            tuple(self._virtual_drops(st.stack)),
        )

    # Value boxing, unboxing, materialization, and guards

    def box_number(self, v: Value, *, block: Block | None = None, state: State | None = None) -> Value:
        st = state if state is not None else self._st.state
        if v.rep is Rep.INT:
            box = self.emit_at(BoxInt(args=[v]), block=block)
            st.ints[box] = v
        else:
            box = self.emit_at(BoxFloat(args=[v]), block=block)
            st.floats[box] = v
        return box

    def materialize_local(self, index: int, *, block: Block | None = None, state: State | None = None) -> Value:
        """A pending local gets its object. Borrows of the local on the stack become borrows of that."""

        st = state if state is not None else self._st.state
        v = ta.cast(Value, st.locals[index])
        flag = st.live.pop(index, None)
        obj: Value
        if flag is not None:
            obj = self.emit_at(MaterializeLocal(index=index, args=[v, flag]), block=block)
            st.locals[index] = None
            return obj

        if self._st.inline is not None:
            obj = self.box_number(v, block=block, state=st)
            self._st.inline.owned_locals.add(index)
        else:
            obj = self.emit_at(
                MaterializeLocal(
                    index=index,
                    args=[v],
                    type=int if v.rep is Rep.INT else float,
                ),
                block=block,
            )
            (st.ints if v.rep is Rep.INT else st.floats)[obj] = v

        st.locals[index] = obj
        for e in st.stack:
            if e.local == index:
                e.value, e.owned, e.local = obj, False, None

        return obj

    def materialize_locals(self) -> None:
        for index, v in enumerate(self._st.state.locals):
            if is_pending(v):
                self.materialize_local(index)

    def materialize_virtual_empty_dict(
            self,
            v: VirtualEmptyDict,
            *,
            block: Block | None = None,
            state: State | None = None,
            inline: Inline | None = None,
            take_local: int | None = None,
            skip_entry: Entry | None = None,
    ) -> tuple[Value, bool]:
        """
        Materialize a mutable `VirtualEmptyDict` into a single real `BuildEmptyDict` while preserving object
        identity across all aliased locals and stack entries in `state`.

        When `take_local` is provided (CFG join moving slot `take_local` into an owned `Phi`), ownership of that
        slot's reference transfers directly to the caller instead of `inline.owned_locals`.
        """

        st = state if state is not None else self._st.state
        ctx = inline if inline is not None else (
            self._st.inline if (state is None or state is self._st.state) else None
        )
        d = self.emit_at(BuildEmptyDict(), block=block)
        slots = [i for i, lv in enumerate(st.locals) if lv is v] if ctx is not None else []

        if take_local is not None and ctx is not None:
            st.locals[take_local] = d
            for sk in slots:
                if sk == take_local:
                    continue
                dk = self.emit_at(Dup(args=[d], type=dict), block=block)
                st.locals[sk] = dk
                ctx.owned_locals.add(sk)
            for e in st.stack:
                if e.value is v:
                    e.value, e.owned = d, False
            return d, True

        if slots and ctx is not None:
            st.locals[slots[0]] = d
            ctx.owned_locals.add(slots[0])
            for sk in slots[1:]:
                dk = self.emit_at(Dup(args=[d], type=dict), block=block)
                st.locals[sk] = dk
                ctx.owned_locals.add(sk)
            for e in st.stack:
                if e.value is v:
                    e.value, e.owned = d, False
            return d, False

        for e in st.stack:
            if e is not skip_entry and e.value is v:
                dk = self.emit_at(Dup(args=[d], type=dict), block=block)
                e.value, e.owned = dk, True
        return d, True

    def boxed(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Entry:
        """`entry` as an object: a machine number boxed (an owned reference), a flag as True or False."""

        st = state if state is not None else self._st.state
        v = entry.value
        if entry.local is not None:
            return Entry(self.materialize_local(entry.local, block=block, state=st), owned=False)

        if isinstance(v, VirtualEmptyDict):
            d, own = self.materialize_virtual_empty_dict(v, block=block, state=st, skip_entry=entry)
            return Entry(d, owned=own)

        if isinstance(v, VirtualDict):
            if not v.args:
                return Entry(self.emit_at(BuildEmptyDict(), block=block), owned=True)
            elems_d = [self.boxed(Entry(a, owned=False), block=block, state=st) for a in v.args]
            made_d = self.emit_at(
                BuildDict(
                    args=[e.value for e in elems_d],
                    owned=tuple(e.owned for e in elems_d),
                ),
                block=block,
            )
            return Entry(made_d, owned=True)

        if isinstance(v, VirtualTuple):
            if not v.args:
                return Entry(self.emit_at(Const(obj=(), type=tuple), block=block), owned=False)
            elems = [self.boxed(Entry(a, owned=False), block=block, state=st) for a in v.args]
            made = self.emit_at(
                BuildTuple(args=[e.value for e in elems], owned=tuple(e.owned for e in elems)),
                block=block,
            )
            return Entry(made, owned=True)

        if v.rep is Rep.REF:
            return entry
        if v.rep in NUMBERS:
            return Entry(self.box_number(v, block=block, state=st), owned=True)
        return Entry(self.emit_at(BoxBool(args=[v]), block=block), owned=False)

    def as_object(self, entry: Entry) -> Entry:
        return self.boxed(entry)

    def materialize_stack(self, *, skip_top: int = 0) -> None:
        st = self._st.state
        limit = len(st.stack) - skip_top if skip_top else len(st.stack)
        for at in range(limit):
            st.stack[at] = self.boxed(st.stack[at])

    def owned(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Value:
        """`entry` as an object reference that is the taker's own."""

        st = state if state is not None else self._st.state
        boxed = self.boxed(entry, block=block, state=st)
        v = boxed.value
        if boxed.owned or isinstance(v, (Const, Null, BoxBool)):
            return v

        dup = self.emit_at(Dup(args=[v], type=v.type), block=block)
        if v in st.ints:
            st.ints[dup] = st.ints[v]
        if v in st.floats:
            st.floats[dup] = st.floats[v]
        return dup

    def type_of(self, entry: Entry) -> type | None:
        v = entry.value
        if v.rep is Rep.INT:
            return int
        if v.rep is Rep.FLOAT:
            return float
        if v.rep is Rep.BOOL:
            return bool
        if v.type is not None:
            return v.type
        if v in self._st.state.ints:
            return int
        if v in self._st.state.floats:
            return float
        return None

    def guess(self, entry: Entry, profiled: type | None) -> type | None:
        """What to take an operand for: what it is known to be, else what the profile has seen it be."""

        known = self.type_of(entry)
        return known if known is not None else profiled

    def taken_for(self, entry: Entry, profiled: type | None) -> type | None:
        return self.guess(entry, profiled)

    def int_of(self, entry: Entry, state: FrameState) -> Value:
        v = entry.value
        if v.rep is Rep.INT:
            return v
        st = self._st.state
        twin = st.ints.get(v)
        if twin is not None:
            return twin

        if isinstance(v, Const) and type(v.obj) is int and -_COMPACT_LIMIT < v.obj < _COMPACT_LIMIT:
            twin = self.emit_at(ConstInt(value=v.obj))
        else:
            twin = self.emit_at(UnboxInt(args=[v], state=state))

        st.ints[v] = twin
        return twin

    def int_to_float(self, v: Value, *, exact: bool = False, state: FrameState | None = None) -> Value:
        if isinstance(v, ConstInt):
            if exact and abs(v.value) > _EXACT_FLOAT_INT:
                return self.emit_at(IntToFloat(args=[v], exact=True, state=state))
            obj = float(v.value)
            self._st.graph.pins.append(obj)
            return self.emit_at(ConstFloat(obj=obj))

        return self.emit_at(IntToFloat(args=[v], exact=exact, state=state if exact else None))

    def float_of(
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
            return self.int_to_float(v, exact=exact, state=state)

        st = self._st.state
        twin = st.floats.get(v)
        if twin is not None:
            return twin

        if taken_for is int:
            if isinstance(v, Const) and type(v.obj) is int and (not exact or abs(v.obj) <= _EXACT_FLOAT_INT):
                try:
                    fobj = float(v.obj)
                except OverflowError:
                    pass
                else:
                    self._st.graph.pins.append(fobj)
                    return self.emit_at(ConstFloat(obj=fobj))

            return self.int_to_float(self.int_of(entry, state), exact=exact, state=state)

        if isinstance(v, Const) and type(v.obj) is float:
            twin = self.emit_at(ConstFloat(obj=v.obj))
        else:
            twin = self.emit_at(UnboxFloat(args=[v], state=state))

        st.floats[v] = twin
        return twin

    def number_val(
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
            return self.int_to_float(v, exact=exact, state=state)

        st = self._st.state
        if v in st.floats:
            return st.floats[v]
        if v in st.ints:
            return self.int_to_float(st.ints[v], exact=exact, state=state)
        if known is int:
            return self.float_of(entry, int, state, exact=exact)
        if known is float:
            return self.float_of(entry, float, state, exact=exact)

        if isinstance(v, Const):
            if type(v.obj) is float:
                twin: Value = self.emit_at(ConstFloat(obj=v.obj))
                st.floats[v] = twin
                return twin

            if type(v.obj) is int and (not exact or abs(v.obj) <= _EXACT_FLOAT_INT):
                try:
                    fobj = float(v.obj)
                except OverflowError:
                    pass
                else:
                    self._st.graph.pins.append(fobj)
                    return self.emit_at(ConstFloat(obj=fobj))

        return self.emit_at(UnboxNumber(args=[v], state=state))

    def release_number(self, entry: Entry) -> None:
        if entry.owned and entry.value.rep is Rep.REF:
            self.emit_at(Close(args=[entry.value]))

    def guard_type(self, v: Value, cls: type, version: int, state: FrameState) -> None:
        st = self._st.state
        if st.types.get(v) == TypeFact(cls, version):
            return
        self.emit_at(GuardType(args=[v], cls=cls, version=version, state=state))
        st.types[v] = TypeFact(cls, version)
        hints = self._st.hint_types
        if v not in hints:
            hints[v] = cls
        elif hints[v] is not cls:
            hints[v] = None
        self._st.graph.pins.append(cls)

    # Call-outs, generic fallback, frame guards, and locals

    def can_call_out(self, instr: DecodedInstr) -> bool:
        ctx = self._st.inline
        if ctx is None:
            return True
        if ctx.resumed is None or self._inputs.observed:
            return False

        prof = self._st.profile
        callee = prof.read(Callees, instr.offset)
        if callee is not None:
            return callee.kind != 'never'
        seen = prof.read(OperandTypes, instr.offset)
        if seen is not None:
            return all(s.types > 0 for s in seen)
        recv = prof.read(Receivers, instr.offset)
        if recv is not None:
            return recv.things > 0
        return True

    def call_out(self, *, quiet: bool = False, skip_top: int = 0, keep_locals: bool = False) -> None:
        if not quiet:
            self._st.state.clear_types()

        ctx = self._st.inline
        if ctx is not None:
            ctx.callouts += 1
            if ctx.in_loop:
                ctx.loop_callouts += 1
            self.materialize_stack(skip_top=skip_top)
            return

        if not keep_locals:
            self.materialize_locals()
        self.materialize_stack(skip_top=skip_top)

    def runs_no_python(self, instr: DecodedInstr) -> bool:
        name = instr.opinfo.name
        return name in _NO_PYTHON or (name == 'CALL_INTRINSIC_1' and instr.oparg == _STOPITERATION_ERROR)

    def ran_python(self, then: DecodedInstr, *, defer_frame_guard: bool = False) -> None:
        st = self._st
        st.fresh_varkw_dicts.clear()
        st.state.clear_types()
        if st.inline is not None:
            st.inline.done = True
            st.inline.ran_python = True
            return

        self.ran_python_at(then, defer_frame_guard=defer_frame_guard)

    def ran_python_at(
            self,
            then: DecodedInstr,
            *,
            block: Block | None = None,
            state: State | None = None,
            defer_frame_guard: bool = False,
    ) -> None:
        """
        Python may have run, with the frame in order and the whole operand stack in it: it may have written a local
        through `f_locals`. See `observed` for the two things done about it.
        """

        st = state if state is not None else self._st.state
        if self._inputs.observed:
            self.forget(block=block, state=state)

        elif self.rereads and self.forget_locals(st):
            st.needs_frame_guard_mask = 0

        elif (
                block is None and
                self._st.inline is None and
                not st.live and
                (defer_frame_guard or not any(is_pending(v) for v in st.locals)) and
                not any(e.local is not None for e in st.stack)
        ):
            mask = st.needs_frame_guard_mask
            for i, v in enumerate(st.locals):
                if v is not None:
                    mask |= 1 << i
            st.needs_frame_guard_mask = mask

        else:
            self.guard_frame(then, block=block, state=st)

    def flush_frame_guard(self, instr: DecodedInstr) -> None:
        st = self._st.state
        if st.needs_frame_guard_mask:
            st.needs_frame_guard_mask = 0
            self.guard_frame(instr)

    def guard_cached_locals(self, instr: DecodedInstr, *indices: int) -> None:
        st = self._st.state
        if st.needs_frame_guard_mask and any((st.needs_frame_guard_mask >> i) & 1 for i in indices):
            self.flush_frame_guard(instr)

    def forget_locals(self, st: State) -> bool:
        if (
                st.live or
                any(st.number(v) is not None for v in st.locals) or
                any(e.local is not None for e in st.stack) or
                any(st.droppable(st.locals[i]) for i in self._st.loop_number_locals)
        ):
            return False

        st.locals = [None] * len(st.locals)
        return True

    def forget(
            self,
            *,
            block: Block | None = None,
            state: State | None = None,
            keep_stack: bool = False,
    ) -> None:
        """
        Nothing is known of the frame but what it holds: every local, and (unless `keep_stack` is set, e.g. after a
        `BackEdge` whose fast path does not spill operand stack slots to the frame) every stack entry, is read again.
        """

        st = state if state is not None else self._st.state
        st.locals = [None] * len(st.locals)
        st.live.clear()
        st.needs_frame_guard_mask = 0
        if not keep_stack:
            st.stack = [
                Entry(self.emit_at(LoadStack(depth=depth), block=block), owned=True)
                for depth in range(len(st.stack))
            ]
        st.clear_types()

    def after(self, instr: DecodedInstr) -> DecodedInstr:
        at = self._st.at[instr.offset] + 1
        if at >= len(self._st.ordered):
            raise HirUnsupportedError('layout', f'nothing follows {instr.opinfo.name} at {instr.offset}')
        return self._st.ordered[at]

    def guard_frame(self, then: DecodedInstr, *, block: Block | None = None, state: State | None = None) -> None:
        self.emit_at(
            GuardNoFrameObject(state=self.frame_state_at(then, state)),
            block=block,
        )

    def generic(
            self,
            instr: DecodedInstr,
            *,
            then: DecodedInstr | None = None,
    ) -> Generic:
        oi = instr.opinfo
        if self._st.inline is not None:
            raise NotInlinedError(oi.name)
        n_in = oi.pops(instr.oparg)
        n_out = oi.pushes(instr.oparg)
        if self._inputs.runnable is not None and not self._inputs.runnable(instr):
            raise HirUnsupportedError('generic', f'{oi.name} at {instr.offset}')

        quiet = self.runs_no_python(instr)
        if not quiet:
            self._st.state.clear_types()
        self.materialize_locals()
        self.materialize_stack()
        st = self._st.state
        if n_in > len(st.stack):
            raise HirUnsupportedError('stack', f'{oi.name} at {instr.offset} takes more than the stack has')

        op = ta.cast(Generic, self.emit_at(Generic(
            instr=instr,
            args=[e.value for e in st.stack[len(st.stack) - n_in:]],
            state=self.frame_state_at(instr),
            rep=Rep.BOOL if oi.control == 'branch' else None,
        )))
        del st.stack[len(st.stack) - n_in:]
        base = len(st.stack)
        for j in range(n_out):
            st.stack.append(Entry(self.emit_at(LoadStack(depth=base + j)), owned=True))

        if oi.name in _LOCAL_WRITERS:
            st.locals = [None] * len(st.locals)
            st.live.clear()
            st.needs_frame_guard_mask = 0

        if not quiet and oi.control == 'next':
            after = then if then is not None else self.after(instr)
            if self._inputs.calls_python is not None and self._inputs.calls_python(instr):
                self.emit_at(CheckBreaker(instr=instr, state=self.frame_state_at(after)))
            self.ran_python_at(after)

        return op

    def load_fast(self, index: int, *, borrow: bool, instr: DecodedInstr | None = None, guard: bool = True) -> None:
        st = self._st.state
        ctx = self._st.inline
        if ctx is not None:
            if index >= len(st.locals) or index in ctx.maybe_unbound:
                raise NotInlinedError('maybe unbound or freevar local')
            cur = st.locals[index]
            if not isinstance(cur, Value):
                raise NotInlinedError('unbound local')

            if cur.rep is not Rep.REF or borrow:
                st.stack.append(Entry(cur, owned=False))
            else:
                st.stack.append(Entry(self.owned(Entry(cur, owned=False)), owned=True))
            return

        if guard and ((st.needs_frame_guard_mask >> index) & 1):
            self.flush_frame_guard(check.not_none(instr))

        cur = st.locals[index]
        if is_pending(cur) and index in st.live:
            self.materialize_local(index)
            cur = None

        if is_pending(cur):
            if borrow:
                st.stack.append(Entry(ta.cast(Value, cur), owned=False, local=index))
                return
            cur = self.materialize_local(index)

        elif not isinstance(cur, Value):
            cur = st.locals[index] = self.emit_at(LoadLocal(index=index))

        if borrow:
            st.stack.append(Entry(cur, owned=False))
        else:
            st.stack.append(Entry(self.owned(Entry(cur, owned=False)), owned=True))

    def load_fast_check(self, index: int, instr: DecodedInstr) -> None:
        st = self._st.state
        ctx = self._st.inline
        if ctx is not None:
            if (
                    index >= len(st.locals) or
                    index in ctx.maybe_unbound or
                    not isinstance(st.locals[index], Value) or
                    isinstance(st.locals[index], (Null, Phi))
            ):
                raise NotInlinedError('LOAD_FAST_CHECK of maybe_unbound local')
            self.load_fast(index, borrow=False, instr=instr)
            return

        if (st.needs_frame_guard_mask >> index) & 1:
            self.flush_frame_guard(instr)

        cur = st.locals[index]
        if is_pending(cur) and index in st.live:
            self.materialize_local(index)
            cur = None

        if is_pending(cur):
            self.load_fast(index, borrow=False, instr=instr)
            return

        val = cur if isinstance(cur, Value) else self.emit_at(LoadLocal(index=index))
        self.emit_at(GuardNonNull(args=[val], state=self.frame_state_at(instr)))
        st.locals[index] = val
        st.stack.append(Entry(self.owned(Entry(val, owned=False)), owned=True))

    def delete_fast_in_body(self, index: int, instr: DecodedInstr) -> bool:
        ctx = self._st.inline
        if ctx is None:
            if self._inputs.observed:
                return False
            st = self._st.state
            if any(e.local == index for e in st.stack):
                return False
            cur = st.locals[index]
            stale = bool((st.needs_frame_guard_mask >> index) & 1)
            if stale or not isinstance(cur, Value) or not st.droppable(cur):
                return False
            st.live.pop(index, None)
            self.emit_at(StoreLocal(index=index, args=[self.emit_at(Null())]))
            st.locals[index] = UNBOUND
            return True
        st = self._st.state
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
                self.release(instr, [cur])
            else:
                ctx.deferred.append(cur)

        st.locals[index] = UNBOUND
        return True

    def load_fast_and_clear(self, index: int, instr: DecodedInstr) -> bool:
        if self._st.inline is not None:
            return self.load_fast_and_clear_in_body(index)
        if self._inputs.observed:
            return False

        st = self._st.state
        if any(e.local == index for e in st.stack):
            self.materialize_local(index)

        cur = st.locals[index]
        st.live.pop(index, None)
        stale = bool((st.needs_frame_guard_mask >> index) & 1)
        if stale and is_pending(cur):
            self.flush_frame_guard(instr)
        st.needs_frame_guard_mask &= ~(1 << index)

        if cur is UNBOUND and not stale:
            st.stack.append(Entry(self.emit_at(Null()), owned=False))
            return True

        if is_pending(cur):
            self.emit_at(StoreLocal(index=index, args=[self.emit_at(Null())]))
            st.stack.append(Entry(ta.cast(Value, cur), owned=False))
            st.locals[index] = UNBOUND
            return True

        old = self.emit_at(SwapLocal(index=index, args=[self.emit_at(Null())]))
        st.stack.append(Entry(old, owned=True))
        st.locals[index] = UNBOUND
        return True

    def load_fast_and_clear_in_body(self, index: int) -> bool:
        ctx = self._st.inline
        if ctx is None:
            return False
        st = self._st.state
        if index in ctx.maybe_unbound:
            raise NotInlinedError('LOAD_FAST_AND_CLEAR of maybe_unbound local')
        cur = st.locals[index]
        if cur is UNBOUND:
            st.stack.append(Entry(self.emit_at(Null()), owned=False))
        elif isinstance(cur, Value):
            was_owned = index in ctx.owned_locals
            ctx.owned_locals.discard(index)
            st.stack.append(Entry(cur, owned=was_owned))
        else:
            raise NotInlinedError('LOAD_FAST_AND_CLEAR')

        st.locals[index] = UNBOUND
        return True

    def store_fast(self, index: int, *, instr: DecodedInstr | None = None, guard: bool = True) -> Value | None:
        st = self._st.state
        ctx = self._st.inline
        if guard and ctx is None and ((st.needs_frame_guard_mask >> index) & 1) and st.droppable(st.locals[index]):
            self.flush_frame_guard(check.not_none(instr))

        entry = st.stack.pop()
        if any(e.local == index for e in st.stack):
            self.materialize_local(index)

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
                st.locals[index] = self.owned(entry)
                ctx.owned_locals.add(index)

            return old_owned

        old = st.locals[index]
        old_safe = st.droppable(old)
        st.live.pop(index, None)
        st.needs_frame_guard_mask &= ~(1 << index)
        if (
                entry.value.rep in NUMBERS and
                entry.local is None and
                old_safe and
                (is_pending(old) or sum(1 for v in st.locals if is_pending(v)) < _MAX_NUMBER_LOCALS)
        ):
            st.locals[index] = entry.value
            return None

        value = self.owned(entry)
        if isinstance(value, Null):
            st.locals[index] = UNBOUND
        elif isinstance(value, SwapLocal):
            st.locals[index] = None
        else:
            st.locals[index] = value

        if old_safe:
            self.emit_at(StoreLocal(index=index, args=[value]))
            return None

        return self.emit_at(SwapLocal(index=index, args=[value]))

    def store_fast_store_fast(self, instr: DecodedInstr) -> None:
        st = self._st.state
        i1, i2 = instr.oparg >> 4, instr.oparg & 15
        if (
                self._st.inline is None and
                (
                    (((st.needs_frame_guard_mask >> i1) & 1) and st.droppable(st.locals[i1])) or
                    (i2 != i1 and ((st.needs_frame_guard_mask >> i2) & 1) and st.droppable(st.locals[i2]))
                )
        ):
            self.flush_frame_guard(instr)

        self.release(
            instr,
            [
                self.store_fast(i1, instr=instr, guard=False),
                self.store_fast(i2, instr=instr, guard=False),
            ],
        )

    def store_fast_load_fast(self, instr: DecodedInstr) -> None:
        st = self._st.state
        dst_i, src_i = instr.oparg >> 4, instr.oparg & 15
        if (
                self._st.inline is None and
                (
                    (((st.needs_frame_guard_mask >> dst_i) & 1) and st.droppable(st.locals[dst_i])) or
                    (src_i != dst_i and ((st.needs_frame_guard_mask >> src_i) & 1))
                )
        ):
            self.flush_frame_guard(instr)

        old = self.store_fast(dst_i, instr=instr, guard=False)
        self.load_fast(src_i, borrow=False, instr=instr, guard=False)
        self.release(instr, [old])

    def release(
            self,
            instr: DecodedInstr,
            held: ta.Sequence[Value | None],
            *,
            then: DecodedInstr | None = None,
    ) -> None:
        self.release_at(instr, held, then=then)

    def release_at(
            self,
            instr: DecodedInstr,
            held: ta.Sequence[Value | None],
            *,
            then: DecodedInstr | None = None,
    ) -> None:
        """Give up the references `instr` has taken out of the frame, which is now as the instruction leaves it."""

        st = self._st.state
        refs: list[Value] = []
        for v in held:
            if v is None or isinstance(v, (Const, Null, BoxBool)):
                continue
            kt = self.known_type(v)
            if kt in (bool, type(None)):
                continue

            if kt in NO_FINALIZER or v in st.ints or v in st.floats:
                self.emit_at(Close(args=[v]))
            else:
                refs.append(v)

        if not refs:
            return

        ctx = self._st.inline
        if ctx is not None:
            if not ctx.in_loop:
                ctx.deferred.extend(refs)
                return

            next_i = then if then is not None else self.after(instr)
            state = self.frame_state_at(instr, next_instr=next_i)
            for at in range(len(refs)):
                self.emit_at(Release(args=refs[at:], state=state, at=instr, observed=False))
            ctx.done = True
            ctx.ran_python = True
            st.clear_types()
            return

        if self._inputs.observed:
            self.materialize_locals()
            self.materialize_stack()

        state = self.frame_state_at(then if then is not None else self.after(instr))
        for at in range(len(refs)):
            self.emit_at(Release(args=refs[at:], state=state, at=instr, observed=self._inputs.observed))
        st.clear_types()
        if self._inputs.observed:
            self.forget()

    def pop_top(self, instr: DecodedInstr) -> None:
        entry = self._st.state.stack.pop()
        if not entry.owned or entry.value.rep is not Rep.REF:
            pass
        elif self.type_of(entry) in NO_FINALIZER:
            self.emit_at(Close(args=[entry.value]))
        else:
            self.release(instr, [entry.value])

    # Cells & spliced-body globals

    def load_deref(self, instr: DecodedInstr) -> bool:
        ctx = self._st.inline
        if ctx is not None:
            return self.load_free(instr, ctx)

        cell = self.emit_at(LoadLocal(index=instr.oparg))
        value = self.emit_at(LoadField(
            args=[cell],
            offset=_CELL_REF,
            valid_offset=0,
            state=self.frame_state_at(instr),
        ))
        self._st.state.stack.append(Entry(value, owned=True))
        return True

    def store_deref(self, instr: DecodedInstr) -> bool:
        if self._st.inline is not None or self._inputs.observed:
            return False
        ver = _rt.type_version(types.CellType)
        if not ver:
            return False

        st = self._st.state
        val = st.stack[-1]
        if (
                val.local is not None or
                val.value.rep is not Rep.REF or
                isinstance(val.value, (VirtualTuple, VirtualEmptyDict))
        ):
            st.stack[-1] = val = self.as_object(val)

        state = self.frame_state_at(instr)
        cell = self.emit_at(LoadLocal(index=instr.oparg))
        was = self.emit_at(StoreField(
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
        self.release(instr, [was])
        return True

    def load_free(self, instr: DecodedInstr, body: Inline) -> bool:
        code = self._st.code
        at = instr.oparg - (code.co_nlocals + len(code_cellvars(code)))
        if body.local_cells is not None:
            if not 0 <= at < len(body.local_cells):
                return False
            cell_val = body.local_cells[at]
            value = self.emit_at(LoadField(
                args=[cell_val],
                offset=_CELL_REF,
                valid_offset=0,
                state=self.frame_state_at(instr),
            ))
            self._st.state.stack.append(Entry(value, owned=True))
            return True

        if body.func is None:
            return False
        closure = body.func.__closure__
        if closure is None or not 0 <= at < len(closure):
            return False

        cell = closure[at]
        self._st.graph.pins.append(cell)
        state = self.frame_state_at(instr)
        try:
            held = cell.cell_contents
        except ValueError:
            return False

        if is_definition(held) or held is _HAS_DEFAULT_FACTORY:
            self.emit_at(GuardCell(cell=cell, obj=held, state=state))
            self._st.graph.pins.append(held)
            self._st.state.stack.append(Entry(self.emit_at(Const(obj=held, type=fixed_type(held)))))
            return True

        where = self.emit_at(Const(obj=cell))
        value = self.emit_at(LoadField(args=[where], offset=_CELL_REF, valid_offset=0, state=state))
        self._st.state.stack.append(Entry(value, owned=True))
        return True

    def body_global(self, instr: DecodedInstr) -> bool:
        ctx = self._st.inline
        if ctx is None or not _rt.global_watch_available():
            return False

        func = ctx.func
        if func is not None:
            globals_ = func.__globals__
            builtins_ = func.__builtins__  # type: ignore[attr-defined,unused-ignore]
        elif self._inputs.dicts is not None:
            globals_, builtins_ = self._inputs.dicts
        else:
            return False

        if type(globals_) is not dict or type(builtins_) is not dict:
            return False

        name = self._st.code.co_names[instr.oparg >> 1]
        if name in globals_:
            found = globals_[name]
        elif name in builtins_:
            found = builtins_[name]
        else:
            return False

        if type(found) is types.LazyImportType:
            return False

        st = self._st.state
        self.emit_at(GuardGlobal(
            global_name=name,
            obj=found,
            globals=globals_,
            builtins=builtins_,
            state=self.frame_state_at(instr),
        ))
        self._st.graph.pins.append(found)
        if func is not None:
            self._st.graph.pins.append(func)
        st.stack.append(Entry(self.emit_at(Const(obj=found, type=fixed_type(found)))))
        if instr.oparg & 1:
            st.stack.append(Entry(self.emit_at(Null())))
        return True

    # CFG shape, exception landings, cold-branch pruning, and loop-kind queries

    @staticmethod
    def cut(block: DecodedBlock) -> int | None:
        """
        Where in a block the interpreter takes the frame for good: at an instruction this code never runs
        (_INTERPRETED) - the index of the first, if the block has one.
        """

        for at, instr in enumerate(block.instrs):
            if instr.opinfo.name in _INTERPRETED:
                return at
        return None

    def block_ways(self, block: DecodedBlock) -> tuple[str, ...]:
        """Where a block can go: bytecode edges plus exception handlers protecting its instructions."""

        cut = self.cut(block)
        ways = list(block.successors) if cut is None else []
        for instr in block.instrs if cut is None else block.instrs[:cut + 1]:
            if instr.handler is not None:
                label = f'bb{instr.handler.target}'
                if label in self._st.by_label and label not in ways:
                    ways.append(label)
        return tuple(ways)

    def pop_except(self, instr: DecodedInstr) -> bool:
        if (
                self._st.inline is not None or
                self._inputs.observed or
                (not self._st.in_stopval_landing and instr.offset not in self._st.landing_pop_except_offsets)
        ):
            return False
        st = self._st.state
        if not st.stack:
            return False
        self.settle(1)
        top = st.stack.pop()
        val = top.value
        if val.rep is not Rep.REF:
            st.stack.append(top)
            return False
        if not top.owned:
            val = self.emit_at(Dup(args=[val], type=val.type))
        state = self.frame_state(instr)
        then = self.after(instr)
        self.emit_at(PopExcept(args=[val], next_offset=then.resume_offset, state=state))
        return True

    def find_landings(self, order: ta.Sequence[DecodedBlock]) -> None:
        if not self.watched or self._inputs.dicts is None or not _rt.global_watch_available():
            return
        globals_, builtins_ = self._inputs.dicts
        if type(globals_) is not dict or type(builtins_) is not dict:
            return

        avail = [
            exc_name
            for exc_name, exc_cls in _ELIDABLE_EXCS
            if globals_.get(exc_name, builtins_.get(exc_name)) is exc_cls
        ]
        if not avail:
            return
        avail_set = frozenset(avail)

        st = self._st
        code = st.code
        argcount = (
            code.co_argcount +
            code.co_kwonlyargcount +
            bool(code.co_flags & 0x04) +
            bool(code.co_flags & 0x08)
        )
        seen: set[int] = set()
        for block in order:
            for instr in block.instrs:
                h = instr.handler
                if h is None or h.target in seen:
                    continue
                seen.add(h.target)
                entry = st.by_label.get(f'bb{h.target}')
                if entry is None or len(entry.successors) != 2:
                    continue

                matched_unseen = False
                for exc_name in avail:
                    info = handler_unseen_info(
                        st.decoded,
                        h,
                        code.co_names,
                        code.co_consts,
                        exc_name,
                    )
                    if info is None or not all(g in globals_ or g in builtins_ for g in info.globals_read):
                        continue
                    exc_names = info.exc_names or (exc_name,)
                    all_valid_excs = True
                    for ename in exc_names:
                        if ename in globals_:
                            ev = globals_[ename]
                        elif ename in builtins_:
                            ev = builtins_[ename]
                        else:
                            all_valid_excs = False
                            break
                        if (
                                type(ev) is types.LazyImportType or
                                not (isinstance(ev, type) and issubclass(ev, BaseException))
                        ):
                            all_valid_excs = False
                            break
                    if not all_valid_excs:
                        continue
                    matched = frozenset(en for en in exc_names if en in avail_set)
                    st.landings[h.target] = (entry.successors[1], matched, info)
                    if info.pop_except_offset >= 0:
                        st.landing_pop_except_offsets.add(info.pop_except_offset)
                    matched_unseen = True
                    break

                if not matched_unseen and 'StopIteration' in avail_set and not self.observed:
                    body_blk = st.by_label.get(entry.successors[1])
                    if body_blk is not None and self.cut(body_blk) is None:
                        sinfo = handler_stop_value_info(
                            st.decoded,
                            h,
                            code.co_names,
                            code.co_consts,
                            argcount=argcount,
                            nlocals=code.co_nlocals,
                        )
                        if sinfo is not None and all(g in globals_ or g in builtins_ for g in sinfo.globals_read):
                            st.landings[h.target] = (
                                f'stopval@{h.target}:{entry.successors[1]}',
                                frozenset({'StopIteration'}),
                                sinfo,
                            )

    def landing(self, instr: DecodedInstr, state: FrameState, exc_name: str = 'AttributeError') -> Landing | None:
        st = self._st
        if st.inline is not None:
            if st.inline.parent_frame is not None or instr.handler is not None:
                return None
            caller_instr = st.inline.call_state.instr
            h = caller_instr.handler
            lasti_off = caller_instr.offset
        else:
            h = instr.handler
            lasti_off = instr.offset

        if h is None:
            return None
        found = st.landings.get(h.target)
        if found is None or exc_name not in found[1]:
            return None

        info = found[2]
        is_stop_val = info.stop_exc_local >= 0
        if is_stop_val and (st.inline is not None or self.observed):
            return None

        if info.int_locals or info.scalar_locals:
            if st.inline is not None:
                return None
            st_locals = st.state.locals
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
            if (
                    not is_stop_val and
                    any((st.state.needs_frame_guard_mask >> idx) & 1 for idx in (*info.int_locals, *info.scalar_locals))
            ):
                self.flush_frame_guard(instr)

        exc_cls = _ELIDABLE_EXC_MAP[exc_name]
        globals_, builtins_ = check.not_none(self._inputs.dicts)
        exc_names = info.exc_names or (exc_name,)
        resolved_excs: list[tuple[str, object]] = []
        for ename in exc_names:
            if ename == exc_name:
                if ename in globals_ and type(globals_[ename]) is types.LazyImportType:
                    return None
                resolved_excs.append((ename, exc_cls))
            else:
                if ename in globals_:
                    ev = globals_[ename]
                elif ename in builtins_:
                    ev = builtins_[ename]
                else:
                    return None
                if type(ev) is types.LazyImportType or not (isinstance(ev, type) and issubclass(ev, BaseException)):
                    return None
                resolved_excs.append((ename, ev))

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

        for ename, eobj in resolved_excs:
            if eobj is not exc_cls:
                self.pin(eobj)
            self.emit_at(GuardGlobal(
                global_name=ename,
                obj=eobj,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=state,
            ))
        for gname, gval in resolved_globals:
            self.pin(gval)
            self.emit_at(GuardGlobal(
                global_name=gname,
                obj=gval,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=state,
            ))

        return Landing(
            entry=st.landing_entries[found[0]],
            level=h.level,
            lasti=lasti_off if h.lasti else None,
            exc_value=is_stop_val,
            exc_needs_int=info.stop_val_needs_int,
        )

    @staticmethod
    def _is_const_return_block(blk: DecodedBlock) -> bool:
        if not blk.instrs:
            return False
        if blk.instrs[-1].opinfo.control != 'return':
            return False
        return all(i.opinfo.name in _COLD_CONST_RET_PRE for i in blk.instrs[:-1])

    def _is_always_raising_call_block(self, blk: DecodedBlock) -> bool:
        if self._inputs.dicts is None or not blk.instrs or len(blk.instrs) > 8:
            return False
        first = blk.instrs[0]
        if first.opinfo.name != 'LOAD_GLOBAL':
            return False
        gname = self._st.code.co_names[first.oparg >> 1]
        globals_, builtins_ = self._inputs.dicts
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
            dec = decode(code, refuse_instrumented=not self._inputs.allow_instrumented)
        except UnsupportedError:
            return False

        if any(i.handler is not None for i in dec.instrs):
            return False
        if not any(b.instrs and b.instrs[-1].opinfo.control in ('raise', 'reraise') for b in dec.blocks):
            return False
        if not any(b.instrs and b.instrs[-1].opinfo.control == 'return' for b in dec.blocks):
            return True

        if len(blk.instrs) < 3:
            return False
        a0 = blk.instrs[1]
        falsy_arg0 = False
        if a0.opinfo.name == 'LOAD_CONST':
            c = self._st.code.co_consts[a0.oparg]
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

        seen: set[str] = set()
        work = [eb.successors[1]]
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

        if not in_inline and len(self._st.code.co_code) > 512:
            if not blk.instrs or blk.instrs[-1].opinfo.control not in ('return', 'raise', 'reraise'):
                return False

        prof = self._st.profile
        for instr in blk.instrs:
            name = instr.opinfo.name
            if name in _COLD_HARMFUL_OPS or name in _INTERPRETED:
                return True
            if name in ('LOAD_ATTR', 'STORE_ATTR') and prof.read(Receivers, instr.offset) is None:
                return True
            if (
                    name in ('BINARY_OP', 'BINARY_SUBSCR', 'STORE_SUBSCR') and
                    prof.read(OperandTypes, instr.offset) is None
            ):
                return True

        if in_inline and self._is_const_return_block(blk):
            hot_blk = by_label.get(hot_lbl)
            if hot_blk is not None and not self._is_const_return_block(hot_blk):
                return True

        return False

    def is_reraise_only_handler(self, instr: DecodedInstr) -> bool:
        if instr.handler is None:
            return False
        by_label = self._st.by_label
        start = f'bb{instr.handler.target}'
        if start not in by_label:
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
            blk = by_label.get(lbl)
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
        if instr.handler is None or not self._inputs.speculates:
            return False
        st = self._st
        lbl = f'bb{instr.handler.target}'
        if st.inline is None:
            blk = st.by_label.get(lbl)
        else:
            blk = next((b for b in st.decoded.blocks if b.label == lbl), None)
        if blk is None or not blk.instrs:
            return False
        last = blk.instrs[-1]
        if last.opinfo.name != 'POP_JUMP_IF_FALSE':
            return False
        if not any(i.opinfo.name == 'CHECK_EXC_MATCH' for i in blk.instrs):
            return False
        counts = st.profile.read(Branches, last.offset)
        return counts is not None and sum(counts) == 0

    def cold_branch_way(
            self,
            last: DecodedInstr,
            when_set: str,
            when_clear: str,
            by_label: ta.Mapping[str, DecodedBlock],
            *,
            in_inline: bool,
    ) -> int | None:
        if self._inputs.is_recording or self._inputs.observed:
            return None
        st = self._st
        if last.offset in (st.callee_despecialized if in_inline else self._inputs.despecialized):
            return None
        counts = st.profile.read(Branches, last.offset)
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
            cur_site = self.site(last)
            cur_label = cur_site[0].label if cur_site is not None else ''
            seen: set[str] = set()
            work = [cold_lbl]
            while work:
                lbl = work.pop()
                if lbl in seen or lbl == hot_lbl:
                    continue
                seen.add(lbl)
                if lbl in st.loops:
                    if (
                            lbl in st.joins and
                            st.joins[lbl].opened and
                            cur_label in st.loop_members.get(lbl, ())
                    ):
                        continue
                    return None
                if lbl in st.handlers or lbl in st.landing_entries:
                    return None
                blk = by_label.get(lbl)
                if blk is not None:
                    if blk.instrs and blk.instrs[-1].opinfo.control in ('yield', 'send'):
                        return None
                    for s in self.block_ways(blk):
                        if s not in seen:
                            work.append(s)

        return cold

    def loop_kind(self, for_iter: DecodedInstr) -> str | None:
        st = self._st
        if st.state is not None and len(st.state.stack) >= 2:
            top_v = st.state.stack[-2].value
            if isinstance(top_v, CallKnown) and top_v.is_generator:
                return 'generator'
            if isinstance(top_v, Call) and not isinstance(top_v, (CallC, CallBuiltin)):
                return 'generator'
            if top_v.type is types.GeneratorType:
                return 'generator'

        before = [i for i in st.decoded.instrs if i.offset < for_iter.offset and i.opinfo.name == 'GET_ITER']
        if not before:
            return None
        seen = st.profile.operand_types(before[-1].offset)
        if seen is None or len(seen) != 1 or seen[0] is None:
            return None
        return _LOOP_KINDS.get(seen[0])
