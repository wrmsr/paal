"""
The graph to MIR.

A typed instruction is lowered here, on its values where they are. An instruction left as it is works on the frame
(lowering.generic): the frame is first made what the instruction's frame state says - each stack entry stored to
its slot unless the slot is known to hold it already, the stack pointer set - and what the instruction leaves in
the frame is what the `LoadStack`s after it read. What raises goes to the frame's exit, or through a landing pad
into a handler - a block of the graph, or, one the graph does not have, the interpreter taking the frame over at
the handler's first instruction.

Ownership is strictly acyclic (no `dispose()` needed):

    Lowerer -> FramelessHelper -> DeoptEmitter -> CalleeResumer -> LowerContext (_LowerState + LowerInputs)
"""
import ctypes as ct
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ...cpy.builder import FrameFunctionBuilder
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.conventions import ERROR_LABEL
from ...cpy.conventions import ERROR_RAW_LABEL
from ...cpy.conventions import PERIODIC_EVERY
from ...cpy.layout import object_layout
from ...llpy.compiler import pop_inline_ast_cache
from ...llpy.compiler import push_inline_ast_cache
from ...mir import Ty
from ...mir.nodes import ColdCall
from ...mir.nodes import ColdExit
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Function
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...sites.caches import GlobalCacheCells
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.graphs import Block
from ..ir.graphs import Dispatch
from ..ir.graphs import Graph
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.ops import ArrayBuf
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import ArrayUnlock
from ..ir.ops import BackEdge
from ..ir.ops import BoxInt
from ..ir.ops import CallBound
from ..ir.ops import CallKnown
from ..ir.ops import Const
from ..ir.ops import FloatBinary
from ..ir.ops import Generic
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardVersionSet
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import Landing
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import MaterializeLocal
from ..ir.ops import Op
from ..ir.ops import PopExcept
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import StoreField
from ..ir.ops import StoreLocal
from ..ir.ops import StoreMember
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.optraits import CAN_LEAVE_OPS
from ..ir.optraits import NO_RELEASE_REF_OR_RANGE_OPS
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from ..lifting.plans import SitePlans
from ..matching import CompiledMatcher
from ..matching import RuleSet
from ..matching import compile_matcher
from . import arith
from . import attributes as _attributes  # noqa: F401  (its rules)
from . import builtins as _builtins  # noqa: F401  (its rules)
from . import callc as _callc  # noqa: F401  (its rules)
from . import calls as _calls  # noqa: F401  (its rules)
from . import fields
from . import generic
from . import leaves as _leaves  # noqa: F401  (its rules)
from . import releases
from . import typechecks as _typechecks  # noqa: F401  (its rules)
from . import virtuals
from .context import OOM_MESSAGE
from .context import SMALL_INT_COUNT
from .context import SMALL_INT_HI
from .context import SMALL_INT_LO
from .context import SMALL_INT_STRIDE
from .context import SMALL_INT_ZERO
from .context import WATCHED_WORD
from .context import CallOutMade
from .context import FramelessState
from .context import HeldSlots
from .context import LeavingRecord
from .context import LowerContext
from .context import LowerInputs
from .context import RefillSpec
from .context import VirtualIterHomes
from .context import is_made_stack_entry
from .deoptemit import DeoptEmitter
from .deoptvm import DEOPT_TABLE_PLACEHOLDER
from .deoptvm import DeoptTableBuilder
from .deps import DepSet
from .frameless import FRAMELESS_THROW_LEAF
from .frameless import FramelessHelper
from .frameless import frameless_active_plan
from .frameless import frameless_params
from .frameless import is_reachable_const_none
from .frameless import reachable_from
from .framelessplan import FRAMELESS_SOFT_DEOPT
from .resuming import ActiveCallee
from .resuming import CalleeResumer
from .rules import SKIP_OUT
from .rules import Emitter
from .rules import LowerResult
from .sitewords import SiteWords
from .termrules import TermLowerCtx
from .termrules import default_term_matcher


if ta.TYPE_CHECKING:
    from ..profiling.store import ProfileStore


##


_OBJ = object_layout()
_LL = _rt.get_ll_layout()
_TSTATE_EXC_INFO_OFF: int = _LL['tstate_exc_info_offset']
_NONE_ADDR: int = _LL['none_addr']
_LONG = _rt.get_long_layout()
_FLOAT = _rt.get_float_layout()
_TYPE = _rt.get_type_layout()

_TY: ta.Mapping[Rep, Ty] = frozendict({
    Rep.REF: Ty.L,
    Rep.INT: Ty.L,
    Rep.FLOAT: Ty.D,
    Rep.BOOL: Ty.W,
})

_INT_COMPARES: ta.Mapping[str, str] = frozendict({
    'lt': 'csltl',
    'le': 'cslel',
    'eq': 'ceql',
    'ne': 'cnel',
    'gt': 'csgtl',
    'ge': 'csgel',
})

_FLOAT_COMPARES: ta.Mapping[str, str] = frozendict({
    'lt': 'cltd',
    'le': 'cled',
    'eq': 'ceqd',
    'ne': 'cned',
    'gt': 'cgtd',
    'ge': 'cged',
})

_IMMUTABLETYPE = 1 << 8
_ONE_FLOAT = 1.0
SMALL_MAX_BLOCKS: int = 24
SMALL_MAX_OPS: int = 250
COMPACT_MAX_BLOCKS: int = 64
COMPACT_MAX_OPS: int = 320

_ZERO_FLOAT = 0.0
_WATCHED_WORD = WATCHED_WORD


_DEFAULT_LOWER_TABLE_FN: ta.Callable[
    [],
    ta.Mapping[type, ta.Callable[[ta.Any, ta.Any], LowerResult | None]],
] | None = None


def _get_default_lower_table() -> ta.Mapping[type, ta.Callable[[ta.Any, ta.Any], LowerResult | None]]:
    global _DEFAULT_LOWER_TABLE_FN
    fn = _DEFAULT_LOWER_TABLE_FN
    if fn is None:
        from .corerules import default_lower_table  # noqa: PLC0415

        _DEFAULT_LOWER_TABLE_FN = fn = default_lower_table
    return fn()


##
# Acyclic HIR -> MIR lowerer


class Lowerer(Emitter):
    """
    Thin HIR -> MIR orchestrator composing acyclic lowering collaborators (`LowerContext`, `CalleeResumer`,
    `DeoptEmitter`, and optional `FramelessHelper`).

    Holds zero reference cycles with its collaborators and frees immediately by refcounting without manual disposal.
    """

    def __init__(
            self,
            graph: Graph,
            code: types.CodeType,
            *,
            helpers: dict[str, int],
            name: str,
            notes: dict[int, str] | None = None,
            header: str | None = None,
            site_plans: SitePlans | None = None,
            force_leave: int | None = None,
            force_side: int | None = None,
            direct_entries: bool = False,
            use_deps: bool = True,
            arch: str | None = None,
            frameless: bool = False,
            coro_start: Block | None = None,
            unboxed_sig: int = 0,
            fast: bool = False,
            miss_store: ProfileStore | None = None,
            callee_stores: ta.Mapping[types.CodeType, ProfileStore] | None = None,
            check_abort: ta.Callable[[], None] | None = None,
            unboxed_sig_cache: dict[int, int] | None = None,
            relocating: bool = False,
            rules: RuleSet[Lowerer, LowerResult] | None = None,
            matcher: CompiledMatcher[Lowerer, LowerResult] | None = None,
            term_matcher: CompiledMatcher[TermLowerCtx, None] | None = None,
    ) -> None:
        super().__init__()

        self._init_matchers(rules=rules, matcher=matcher, term_matcher=term_matcher)

        inputs = LowerInputs(
            graph=graph,
            code=code,
            helpers=helpers,
            name=name,
            notes=notes,
            header=header,
            site_plans=site_plans,
            force_leave=force_leave,
            force_side=force_side,
            direct_entries=direct_entries,
            use_deps=use_deps,
            arch=arch,
            frameless=frameless,
            coro_start=coro_start,
            unboxed_sig=unboxed_sig,
            fast=fast,
            miss_store=miss_store,
            callee_stores=callee_stores,
            check_abort=check_abort,
            unboxed_sig_cache=unboxed_sig_cache,
            relocating=relocating,
        )

        b = FrameFunctionBuilder(
            name,
            params=frameless_params(code.co_argcount + code.co_kwonlyargcount) if frameless else None,
        )
        if notes is not None:
            b.fn.meta['comments'] = True

        coro_order = reachable_from(coro_start) if coro_start is not None else None
        fl_state: FramelessState | None = None
        if frameless:
            if coro_order is not None:
                fl_order: list[Block] = coro_order
                bailed_at: dict[Block, Op] = {}
            else:
                fl_order, bailed_at = frameless_active_plan(
                    graph,
                    id(code),
                    _rt.code_state_addr(code),
                )
            fl_state = FramelessState(
                graph=graph,
                code=code,
                b=b,
                coro_start=coro_start,
                unboxed_sig=unboxed_sig,
                active_order=fl_order,
                bailed_at=bailed_at,
            )

        order = coro_order if coro_order is not None else graph.reachable()
        self._ctx = LowerContext(
            inputs,
            b,
            fl_state=fl_state,
            coro_order=coro_order,
            order=order,
        )
        self._resuming = CalleeResumer(self._ctx)
        self._deopt_emit = DeoptEmitter(self._ctx, self._resuming)
        self._fl: FramelessHelper | None = FramelessHelper(self._ctx, self._deopt_emit) if frameless else None

    def _init_matchers(
            self,
            *,
            rules: RuleSet[Lowerer, LowerResult] | None,
            matcher: CompiledMatcher[Lowerer, LowerResult] | None,
            term_matcher: CompiledMatcher[TermLowerCtx, None] | None,
    ) -> None:
        if matcher is not None:
            self._lower_table: ta.Mapping[type, ta.Callable[..., LowerResult | None]] = matcher.table
            self._lower_fallback: ta.Callable[..., LowerResult | None] | None = matcher.fallback

        elif rules is not None:
            cm = compile_matcher(rules)
            self._lower_table = cm.table
            self._lower_fallback = cm.fallback

        else:
            self._lower_table = _get_default_lower_table()
            self._lower_fallback = None

        self._term_matcher: CompiledMatcher[TermLowerCtx, None] = (
            term_matcher if term_matcher is not None else default_term_matcher()
        )
        self._term_table = self._term_matcher.table
        self._term_fallback = self._term_matcher.fallback

    #
    # Public collaborator & context accessors

    @property
    def ctx(self) -> LowerContext:
        return self._ctx

    @property
    def viter(self) -> VirtualIterHomes:
        return self._ctx.viter

    @property
    def resuming(self) -> CalleeResumer:
        return self._resuming

    @property
    def deopt_emit(self) -> DeoptEmitter:
        return self._deopt_emit

    @property
    def frameless(self) -> FramelessHelper | None:
        return self._fl

    @property
    def deopt_table(self) -> DeoptTableBuilder:
        return self._ctx.deopt_table

    @property
    def use_deopt_vm(self) -> bool:
        return self._ctx.use_deopt_vm

    @property
    def words(self) -> SiteWords:
        return self._ctx.words

    @property
    def deps(self) -> DepSet:
        return self._ctx.deps

    @property
    def body_cells(self) -> GlobalCacheCells | None:
        return self._ctx.body_cells

    @body_cells.setter
    def body_cells(self, value: GlobalCacheCells | None) -> None:
        self._ctx.st.body_cells = value

    @property
    def body_cell(self) -> dict[GuardGlobal | ReadGlobal, int]:
        return self._ctx.body_cell

    @property
    def watched_ops(self) -> set[Op]:
        return self._ctx.watched_ops

    @property
    def subtype_tables(self) -> dict[tuple[ta.Any, ...], int]:
        return self._ctx.subtype_tables

    @property
    def skip_mon_ops(self) -> set[Op]:
        return self._ctx.st.skip_mon_ops

    @property
    def deferred_tuples(self) -> list[tuple[_rt.RawWords, tuple[ta.Any, ...]]]:
        return self._ctx.deferred_tuples

    @property
    def leaves(self) -> int:
        return self._ctx.leaves

    @leaves.setter
    def leaves(self, value: int) -> None:
        self._ctx.leaves = value

    @property
    def sides(self) -> int:
        return self._ctx.sides

    @sides.setter
    def sides(self, value: int) -> None:
        self._ctx.sides = value

    @property
    def active_callee(self) -> ActiveCallee | None:
        return self._ctx.active_callee

    @active_callee.setter
    def active_callee(self, value: ActiveCallee | None) -> None:
        self._ctx.active_callee = value

    @property
    def fast(self) -> bool:
        return self._ctx.fast

    @property
    def is_compact(self) -> bool:
        return self._ctx.is_compact

    @property
    def forced_leave(self) -> bool:
        return self._ctx.st.forced_leave

    #
    # Emitter interface (delegated to leaf LowerContext)

    @property
    def b(self) -> FrameFunctionBuilder:
        return self._ctx.b

    @property
    def code(self) -> types.CodeType:
        return self._ctx.code

    @property
    def graph(self) -> Graph:
        return self._ctx.graph

    @property
    def tstate(self) -> MirValue:
        return self._ctx.tstate

    @property
    def frame(self) -> MirValue:
        return self._ctx.frame

    @property
    def caller_frame(self) -> MirValue:
        return self._ctx.caller_frame

    @property
    def nlp(self) -> int:
        return self._ctx.nlp

    @property
    def held(self) -> HeldSlots:
        return self._ctx.held

    @property
    def force_side(self) -> int | None:
        return self._ctx.force_side

    @property
    def is_forced(self) -> bool:
        return self._ctx.is_forced

    @property
    def callee_home(self) -> Temp | None:
        return self._ctx.callee_home

    @property
    def resumed_home(self) -> Temp | None:
        return self._ctx.resumed_home

    @property
    def iter_home(self) -> Temp | None:
        return self._ctx.iter_home

    @property
    def iter_idx_home(self) -> Temp | None:
        return self._ctx.iter_idx_home

    @property
    def entry_breaker(self) -> MirValue:
        return self._ctx.entry_breaker

    @property
    def trips(self) -> Temp:
        return self._ctx.trips

    @property
    def tid(self) -> MirValue:
        return self._ctx.tid

    @property
    def arch(self) -> str:
        return self._ctx.arch

    @property
    def inline_fast(self) -> bool:
        return self._ctx.inline_fast

    @property
    def direct_entries(self) -> bool:
        return self._ctx.direct_entries

    @property
    def relocating(self) -> bool:
        return self._ctx.relocating

    @property
    def names(self) -> tuple[str, ...]:
        return self._ctx.names

    @property
    def send_home(self) -> Temp:
        return self._ctx.send_home

    @property
    def thread_code_state(self) -> MirValue:
        return self._ctx.thread_code_state

    @property
    def scratch(self) -> Temp:
        return self._ctx.scratch

    @property
    def meet(self) -> Temp:
        return self._ctx.meet

    @property
    def meet_w(self) -> Temp:
        return self._ctx.meet_w

    @property
    def has_deps(self) -> bool:
        return self._ctx.has_deps

    @property
    def array_lock_count(self) -> int:
        return self._ctx.array_lock_count

    @property
    def array_cache_count(self) -> int:
        return self._ctx.array_cache_count

    @property
    def array_cache_buf(self) -> Temp:
        return self._ctx.array_cache_buf

    def val(self, v: Value) -> MirValue:
        return self._ctx.val(v)

    def obj(self, v: Value) -> MirValue:
        return self._ctx.obj(v)

    def label(self, block: Block) -> str:
        return self._ctx.label(block)

    def cont(self, *, cold: bool = False) -> str:
        return self._ctx.cont(cold=cold)

    def leave(self, state: FrameState, refill: RefillSpec | None = None) -> str:
        return self._ctx.leave(state, refill)

    def leave_with_refill(
            self,
            state: FrameState,
            globals_addr: int,
            builtins_addr: int,
            name_addr: int,
            cell: int,
    ) -> str:
        return self._ctx.leave_with_refill(state, globals_addr, builtins_addr, name_addr, cell)

    def must(self, flag: MirValue, state: FrameState) -> None:
        self._ctx.must(flag, state)

    def must_recording(self, flag: MirValue, arg: Value, obj: MirValue, state: FrameState) -> None:
        self._ctx.must_recording(flag, arg, obj, state)

    def miss_leave(self, state: FrameState, arg: Value, obj: MirValue, miss: str) -> str:
        return self._ctx.miss_leave(state, arg, obj, miss)

    def guard_type(self, obj: MirValue, type_addr: int, miss: str) -> None:
        self._ctx.guard_type(obj, type_addr, miss)

    def present(self, op: UnboxInt | UnboxFloat, miss: str) -> None:
        self._ctx.present(op, miss)

    def unbox_int(self, op: UnboxInt) -> MirValue:
        return self._ctx.unbox_int(op)

    def helper(self, name: str) -> Temp:
        return self._ctx.helper(name)

    def has_helper(self, name: str) -> bool:
        return self._ctx.has_helper(name)

    def can_resolve_helper(self, name: str) -> bool:
        return self._ctx.can_resolve_helper(name)

    def fn(self, addr: int) -> Temp:
        return self._ctx.fn(addr)

    def address(self, name: str) -> int:
        return self._ctx.address(name)

    def state_unboxed_sig(self, state_addr: int) -> int:
        return self._ctx.state_unboxed_sig(state_addr)

    def set_sp(self, depth: int) -> None:
        self._ctx.set_sp(depth)

    def set_frame_sp(self, depth: int) -> None:
        self._ctx.set_frame_sp(depth)

    def const(self, obj: object) -> MirValue:
        return self._ctx.const(obj)

    def bool_ref(self, flag: MirValue) -> MirValue:
        return self._ctx.bool_ref(flag)

    def note(self, instr: DecodedInstr) -> None:
        self._ctx.note(instr)

    def slot(self, index: int) -> Temp:
        return self._ctx.slot(index)

    def stack_slot(self, depth: int) -> Temp:
        return self._ctx.stack_slot(depth)

    def local_slot(self, index: int) -> Temp:
        return self._ctx.local_slot(index)

    def flush(self, state: FrameState) -> dict[int, MirValue]:
        return self._ctx.flush(state)

    def sync(
            self,
            state: FrameState,
            objects: ta.Mapping[int, MirValue] | None = None,
            *,
            made_out: CallOutMade | None = None,
            close_limit: int | None = None,
    ) -> None:
        self._ctx.sync(state, objects, made_out=made_out, close_limit=close_limit)

    @property
    def call_out_made(self) -> CallOutMade:
        return self._ctx.st.call_out_made

    def order_frame(self, state: FrameState) -> list[MirValue]:
        return self._ctx.order_frame(state)

    def close_owned_vrs(self, state: FrameState) -> None:
        self._ctx.close_owned_vrs(state)

    def frame_form(self, entry: StackEntry, objects: ta.Mapping[int, MirValue] | None = None) -> MirValue:
        return self._ctx.frame_form(entry, objects)

    def store_viter_slot(self, slot: int, entry: StackEntry, form: MirValue) -> None:
        self._ctx.store_viter_slot(slot, entry, form)

    def forget_from(self, depth: int) -> None:
        self._ctx.forget_from(depth)

    def has_held_from(self, depth: int) -> bool:
        return self._ctx.has_held_from(depth)

    def box(self, raw: MirValue, rep: Rep) -> MirValue:
        return self._ctx.box(raw, rep)

    def box_int_sr(self, raw: MirValue) -> MirValue:
        return self._ctx.box_int_sr(raw)

    def materialize_virtual(
            self,
            v: VirtualTuple | VirtualList | VirtualDict | VirtualEmptyDict | VirtualBoundMethod | VirtualRecord,
    ) -> MirValue:
        return self._ctx.materialize_virtual(v)

    def materialize_viter_slots(
            self,
            state: FrameState,
            *,
            limit: int | None = None,
            sliced_only: bool = False,
    ) -> None:
        self._ctx.materialize_viter_slots(state, limit=limit, sliced_only=sliced_only)

    def materialize_local(
            self,
            index: int,
            raw: MirValue,
            rep: Rep,
            live: MirValue | None = None,
            *,
            load_result: bool = True,
    ) -> MirValue | None:
        return self._ctx.materialize_local(index, raw, rep, live, load_result=load_result)

    def materialize_vr(
            self,
            index: int,
            vr: VirtualRecord | VirtualTuple | VirtualList | VirtualDict,
            live: MirValue | None = None,
    ) -> MirValue:
        return self._ctx.materialize_vr(index, vr, live)

    def begin_virt_cache(self) -> None:
        self._ctx.begin_virt_cache()

    def end_virt_cache(self) -> None:
        self._ctx.end_virt_cache()

    def next_offset_of(self, offset: int) -> int:
        return self._ctx.next_offset_of(offset)

    def ret_deopt_label(self) -> str:
        return self._ctx.ret_deopt_label()

    def oom(self) -> str:
        return self._ctx.oom()

    def is_watched(self, op: Op) -> bool:
        return self._ctx.is_watched(op)

    def emit_deps_cold_check(self, hand_over: str) -> None:
        self._ctx.emit_deps_cold_check(hand_over)

    def site_words(self, count: int = 1, initial: int = 0) -> int:
        return self._ctx.site_words(count, initial)

    def subtype_table(self, op: GuardVersionSet) -> int:
        return self._ctx.subtype_table(op)

    def array_lock_slot(self, slot: int) -> MirValue:
        return self._ctx.array_lock_slot(slot)

    def array_cache_slot(self, slot: int) -> MirValue:
        return self._ctx.array_cache_slot(slot)

    def emit_clear_array_cache(self, lo: int, count: int) -> None:
        self._ctx.emit_clear_array_cache(lo, count)

    def emit_unlock_array_slot(self, slot: int) -> None:
        self._ctx.emit_unlock_array_slot(slot)

    def emit_unlock_all_array_locks(self, *, hot: bool = False) -> None:
        self._ctx.emit_unlock_all_array_locks(hot=hot)

    def emit_has_any_array_lock(self) -> MirValue:
        return self._ctx.emit_has_any_array_lock()

    def consumed(self, state: FrameState, inputs: int, *, popped: bool = False) -> None:
        self._ctx.consumed(state, inputs, popped=popped)

    def left(self, depth: int, value: Value, ref: MirValue) -> None:
        self._ctx.left(depth, value, ref)

    def raised(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            taken: int = 0,
            traceback: bool = True,
            restored: bool = False,
            vrs_closed: bool = False,
            drops_closed: bool = False,
    ) -> str:
        return self._ctx.raised(
            instr,
            state,
            taken=taken,
            traceback=traceback,
            restored=restored,
            vrs_closed=vrs_closed,
            drops_closed=drops_closed,
        )

    def emit_leave_after_op(
            self,
            instr: DecodedInstr,
            state: FrameState,
            n_in: int,
            res_forms: ta.Sequence[MirValue],
            *,
            taken: bool = False,
            generic_done: bool = False,
            drops_closed: bool = False,
    ) -> None:
        self._ctx.emit_leave_after_op(
            instr,
            state,
            n_in,
            res_forms,
            taken=taken,
            generic_done=generic_done,
            drops_closed=drops_closed,
        )

    def emit_leave_after_call(
            self,
            instr: DecodedInstr,
            state: FrameState,
            n_in: int,
            res_obj: MirValue,
            *,
            taken: bool = False,
    ) -> None:
        self._ctx.emit_leave_after_call(instr, state, n_in, res_obj, taken=taken)

    #
    # Collaborator-coordinating Emitter operations

    def emit_frameless_throw(self, instr: DecodedInstr, state: FrameState) -> None:
        check.not_none(self._fl).emit_resume_exit(
            state,
            offset=instr.offset,
            next_offset=FRAMELESS_THROW_LEAF,
        )

    def finish_active_callee(self, op: Op, out: MirValue | None) -> None:
        if self._ctx.active_callee is not None:
            self._resuming.end_call_out(op, out)

    def emit_leave_or_resume(self, state: FrameState) -> None:
        if self._fl is not None:
            self._fl.emit_resume_exit(state)
        else:
            self._ctx.b.jmp(self._ctx.leave(state))

    def call_out(self, instr: DecodedInstr, state: FrameState, *, take: int = 0, pop: int = 0) -> None:
        ctx = self._ctx
        if state.callee is None:
            st = ctx.st
            ctx.begin_virt_cache()
            try:
                if pop:
                    objects = ctx.flush(state)
                    base = len(state.stack) - pop
                    for depth, entry in enumerate(state.stack[:base]):
                        slot = ctx.nlp + depth
                        if ctx.held.get(slot) != entry:
                            form = ctx.frame_form(entry, objects)
                            ctx.b.store(form, ctx.slot(slot), ty=Ty.L)
                            ctx.held[slot] = entry
                            if is_made_stack_entry(entry):
                                st.call_out_made.append((slot, entry, form))

                    ctx.forget_from(base)
                    ctx.set_frame_sp(base)
                else:
                    objects_sync = ctx.flush(state) if state.pending else None
                    ctx.sync(
                        state,
                        objects_sync,
                        made_out=st.call_out_made,
                        close_limit=len(state.stack) - take,
                    )
            finally:
                ctx.end_virt_cache()

            ctx.b.set_instr_ptr(instr.offset)
            return

        self._resuming.begin_call_out(state, take=take, pop=pop)

    def call_out_side(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
    ) -> list[MirValue]:
        if state.callee is not None:
            self._resuming.begin_call_out(state, take=take, pop=pop, aside=True)
            return []

        return self._ctx.call_out_side_top(instr, state, take=take, pop=pop)

    def end_call_out_side(self, op: Op, out: MirValue | None, made: ta.Sequence[MirValue]) -> None:
        ctx = self._ctx
        if ctx.active_callee is not None:
            self._resuming.end_call_out(op, out)
            return

        for form in made:
            ctx.b.sr_close(form)

        restore_sp = (max(ctx.held) - ctx.nlp + 1) if ctx.held else 0
        ctx.set_frame_sp(restore_sp)

    def call_out_aside(self, instr: DecodedInstr, state: FrameState) -> list[MirValue]:
        made = self._ctx.order_frame(state)
        self._ctx.b.set_instr_ptr(instr.offset)
        return made

    def emit_pure_callee_raised(self, instr: DecodedInstr, state: FrameState) -> None:
        self._resuming.emit_pure_callee_raised(instr, state)

    def callee_periodic(
            self,
            instr: DecodedInstr,
            state: FrameState,
            cont: str,
            *,
            deopt_on_pending: bool = False,
    ) -> None:
        self._resuming.callee_periodic(instr, state, cont, deopt_on_pending=deopt_on_pending)

    def land(
            self,
            landing: Landing,
            state: FrameState,
            *,
            after_call_out: bool = False,
            exc_val: MirValue | None = None,
    ) -> None:
        ctx = self._ctx
        b = ctx.b
        if self._fl is not None:
            self._fl.emit_resume_exit(state)
            return

        if not after_call_out:
            objects = ctx.flush(state)
            for depth, entry in enumerate(state.stack):
                if ctx.held.get(ctx.nlp + depth) != entry:
                    b.store(ctx.frame_form(entry, objects), ctx.slot(ctx.nlp + depth), ty=Ty.L)

            ctx.set_frame_sp(len(state.stack))
            b.set_instr_ptr(state.instr.offset)

        above = len(state.stack) - landing.level
        if above > 0:
            b.call(
                ctx.helper('ll_close_slots'),
                [(Ty.L, ctx.slot(ctx.nlp + landing.level)), (Ty.L, MirConst(above))],
                ty=None,
            )

        for entry in state.stack[landing.level:]:
            if isinstance(entry.value, VirtualTupleIter):
                for a in entry.value.args:
                    b.sr_xclose(ctx.val(a))

        if after_call_out:
            ctx.close_owned_vrs(state)

        if state.drops:
            ctx.set_frame_sp(landing.level)
            for v in state.drops:
                b.sr_xclose(ctx.val(v))

        slot = landing.level
        if landing.lasti is not None:
            b.store(MirConst(_OBJ.tag_int(landing.lasti // _OBJ.codeunit_size)), ctx.slot(ctx.nlp + slot), ty=Ty.L)
            slot += 1

        # Inline `tstate->exc_info->exc_value` load (fast-paths `NULL` -> immortal `None` with zero C calls).
        ei = b.load(b.add(ctx.tstate, _TSTATE_EXC_INFO_OFF), ty=Ty.L)
        prev_exc = b.load(ei, ty=Ty.L)
        no_prev, has_prev, got_prev = ctx.cont(), ctx.cont(cold=True), ctx.cont()
        b.jnz_nonnull(prev_exc, has_prev, no_prev)
        b.block(no_prev)
        none_sr = ctx.const(None)
        no_prev_lbl = check.not_none(b.cur_block).label
        b.jmp(got_prev)
        b.block(has_prev, cold=True)
        prev_sr = b.sr_new(prev_exc)
        has_prev_lbl = check.not_none(b.cur_block).label
        b.jmp(got_prev)
        b.block(got_prev)
        handled = b.tmp()
        b.emit(MirPhi(handled, Ty.L, ((no_prev_lbl, none_sr), (has_prev_lbl, prev_sr))))
        b.store(handled, ctx.slot(ctx.nlp + slot), ty=Ty.L)
        b.store(exc_val if exc_val is not None else ctx.const(None), ctx.slot(ctx.nlp + slot + 1), ty=Ty.L)
        ctx.set_frame_sp(slot + 2)
        b.jmp(ctx.label(landing.entry))

    #
    # Op and terminator lowering helpers (used by corerules & termrules)

    def emit_int_binary(self, op: IntBinary) -> MirValue:
        return arith.emit_int_binary(self, op)

    def emit_float_binary(
            self,
            op: str,
            left: MirValue,
            right: MirValue,
            miss: str,
            *,
            const_right: float | None = None,
    ) -> MirValue:
        return arith.emit_float_binary(self, op, left, right, miss, const_right=const_right)

    def emit_load_field(self, op: LoadField) -> MirValue:
        return fields.emit_load_field(self, op)

    def emit_read_global(self, op: ReadGlobal) -> MirValue:
        return fields.emit_read_global(self, op)

    def emit_virtual_range_iter(self, op: VirtualRangeIter) -> MirValue:
        return virtuals.emit_virtual_range_iter(self._ctx, op)

    def emit_store_local(self, op: StoreLocal) -> None:
        ctx = self._ctx
        b = ctx.b
        addr = ctx.slot(op.index)
        old = b.load(addr, ty=Ty.L)
        b.store(ctx.val(op.args[0]), addr, ty=Ty.L)
        b.sr_xclose(old)

    def emit_release(self, op: Release, *, leave: bool) -> None:
        releases.emit_release(self, op, leave=leave)

    def emit_generic(self, op: Generic) -> MirValue | None:
        ctx = self._ctx
        instr = op.instr
        oi = instr.opinfo
        state = check.not_none(op.state)
        if (
                self._fl is not None and
                oi.name == 'LOAD_ATTR' and
                (instr.oparg & 1) == 0 and
                state.callee is None
        ):
            b = ctx.b
            base = len(state.stack) - 1
            owner_entry = state.stack[base]
            owner_val = owner_entry.value
            words = self.site_words(9)
            name = ctx.names[instr.oparg >> 1]
            res = check.not_none(b.call(
                ctx.helper('ll_getattr_site_frameless'),
                [
                    (Ty.L, ctx.obj(owner_val)),
                    (Ty.L, b.copy(id(name))),
                    (Ty.L, b.copy(words)),
                    (Ty.L, b.tid),
                ],
                ty=Ty.L,
            ))
            ok_ga, miss_ga = ctx.cont(), ctx.cont(cold=True)
            b.jnz_nonnull(res, ok_ga, miss_ga)
            b.block(miss_ga, cold=True)
            self._fl.emit_resume_exit(state, offset=instr.offset, next_offset=FRAMELESS_SOFT_DEOPT, is_leaf=True)
            b.block(ok_ga)
            res_sr = b.sr_steal(res)
            needs_close = (
                owner_entry.owned and
                not owner_entry.dup and
                owner_entry.local is None and
                owner_val.rep is Rep.REF and
                not (isinstance(owner_val, LoadLocal) and owner_val.index in self._fl.unboxed_arg_set) and
                type(owner_val) not in NO_RELEASE_REF_OR_RANGE_OPS
            )
            if needs_close:
                need_fin = check.not_none(b.call(
                    ctx.helper('ll_close_sr_if_nofin'),
                    [(Ty.L, ctx.val(owner_val)), (Ty.L, ctx.tstate), (Ty.L, b.tid)],
                    ty=Ty.W,
                ))
                closed_ga, fin_ga = ctx.cont(), ctx.cont(cold=True)
                b.jnz(need_fin, fin_ga, closed_ga)
                b.block(fin_ga, cold=True)
                self._fl.emit_resume_exit(state, pending_drop=res_sr)
                b.block(closed_ga)
            b.store(res_sr, ctx.stack_slot(base), ty=Ty.L)
            return None

        if state.callee is None:
            close_limit = generic.generic_preserved_limit(instr, len(state.stack))
            ctx.begin_virt_cache()
            try:
                objects = ctx.flush(state) if state.pending else None
                ctx.sync(state, objects, made_out=ctx.st.call_out_made, close_limit=close_limit)
            finally:
                ctx.end_virt_cache()
        else:
            ctx.sync(state)

        ctx.note(instr)
        flag = generic.lower_generic(self, op)
        ctx.forget_from(len(state.stack) - oi.pops(instr.oparg))

        if oi.control == 'next' and self._fl is None and state.callee is None and state.pending:
            b = ctx.b
            fo_ok, fo_leave = ctx.cont(), ctx.cont(cold=True)
            frame_obj = b.load(b.add(ctx.caller_frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
            b.block(fo_leave, cold=True)
            ctx.emit_leave_after_op(instr, state, oi.pops(instr.oparg), (), taken=True, generic_done=True)
            b.block(fo_ok)

        return flag

    def emit_jump(self, block: Block, target: Block) -> None:
        ctx = self._ctx
        st = ctx.st
        if target.phis:
            at = next(i for i, p in enumerate(target.preds) if p is block)
            for phi in target.phis:
                ctx.b.store(ctx.val(phi.incoming[at]), st.homes[phi], ty=_TY[check.not_none(phi.rep)])

        ctx.b.jmp(ctx.label(target))

    def emit_return(self, term: Return) -> None:
        ctx = self._ctx
        b = ctx.b
        v = term.value
        ctx.emit_unlock_all_array_locks(hot=True)
        ctx.set_frame_sp(0)

        if self._fl is not None and self._fl.unboxed_ret_int:
            if v.rep is Rep.INT:
                ub_ret: MirValue = ctx.val(v)

            elif isinstance(v, Const) and type(v.obj) is int:
                ub_ret = MirConst(v.obj)

            elif isinstance(v, BoxInt):
                ub_ret = ctx.val(v.args[0])
                if v not in self._fl.skip_return_mats and term.owned:
                    b.sr_xclose(ctx.val(v))

            elif isinstance(v, MaterializeLocal):
                ub_ret = ctx.val(v.args[0])

            else:
                raise TypeError(f'unexpected unboxed_ret_int return value: {v!r}')

            self._fl.emit_epilogue_cleanup()
            b.ret(ub_ret)
            return

        if v.rep is Rep.INT:
            raw = ctx.val(v)
            if isinstance(raw, MirConst) and SMALL_INT_LO <= raw.value < SMALL_INT_HI:
                ret_v: MirValue = MirConst(_OBJ.small_int_addr(raw.value))
            else:
                fast, slow = ctx.cont(), ctx.cont(cold=True)
                b.jnz(b.cmp('cultl', b.sub(raw, SMALL_INT_LO), SMALL_INT_COUNT, ty=Ty.W), fast, slow)
                b.block(fast)
                r_f = b.add(SMALL_INT_ZERO, b.mul(raw, SMALL_INT_STRIDE))
                if self._fl is not None:
                    self._fl.emit_epilogue_cleanup()
                b.ret(r_f)
                b.block(slow, cold=True)
                r_s = ctx.box(raw, Rep.INT)
                if self._fl is not None:
                    self._fl.emit_epilogue_cleanup()
                b.ret(r_s)
                return

        elif v.rep is Rep.FLOAT:
            ret_v = ctx.box(ctx.val(v), Rep.FLOAT)

        else:
            ret_v = b.sr_as_obj_steal(ctx.frame_form(StackEntry(v, term.owned)))

        if self._fl is not None:
            self._fl.emit_epilogue_cleanup()
        b.ret(ret_v)

    #
    # Main lowering pipeline

    def _op(self, op: Op) -> None:
        ctx = self._ctx
        st = ctx.st
        b = ctx.b
        forced = False

        if op in st.check_deps_before:
            b.heading('hir CheckDeps')
            ctx.must(ctx.deps_ok(), check.not_none(op.state))

        b.heading(f'hir Generic {op.instr.opinfo.name}' if isinstance(op, Generic) else f'hir {op.mnemonic}')
        can_leave = (
            type(op) in CAN_LEAVE_OPS or
            op.LEAVES or
            type(op) is VirtualRangeIter or
            (type(op) is IntAbs and op.checked)
        )
        if (
            op.state is not None and
            can_leave and
            not (type(op) is FloatBinary and op.op not in ('div', 'pow')) and
            not (type(op) is IntBinary and (op.op in ('min', 'max', 'and', 'or', 'xor') or not op.checked)) and
            not (type(op) is IntAbs and not op.checked) and
            not (type(op) is StoreField and op.fresh) and
            not (type(op) is StoreMember and not op.checked)
        ):
            forced = st.leaves == ctx.inputs.force_leave
            if forced and type(op) not in (Release, PopExcept):
                b.jmp(ctx.leave(op.state))
                b.block(ctx.cont())

            st.leaves += 1

        if self._fl is not None and op in self._fl.skip_return_mats:
            return

        st.forced_leave = forced
        rule = self._lower_table.get(type(op))
        if rule is not None:
            res = rule(self, op)
        elif self._lower_fallback is not None:
            res = self._lower_fallback(self, op)
        else:
            raise TypeError(op)

        if res is SKIP_OUT:
            return

        if st.active_callee is not None:
            self._resuming.end_call_out(op, res)

        if st.call_out_made:
            for slot, entry, form in st.call_out_made:
                if st.held.get(slot) == entry:
                    b.store(b.sr_null(), ctx.slot(slot), ty=Ty.L)
                    del st.held[slot]
                b.sr_close(form)
            st.call_out_made.clear()

        if op.rep is not None:
            st.t[op] = check.not_none(res)

    def _try_batch_array_unlocks(self, ops: list[Op], i: int, bail_op: Op | None) -> int | None:
        ctx = self._ctx
        n_ops = len(ops)
        if not (
            ctx.can_resolve_helper('ll_unlock_array_slots') and
            i + 1 < n_ops and
            isinstance(ops[i + 1], ArrayUnlock)
        ):
            return None

        j = i + 1
        while j < n_ops and isinstance(ops[j], ArrayUnlock) and ops[j] is not bail_op:
            j += 1

        if j - i < 2:
            return None

        run_slots = [ta.cast(ArrayUnlock, ops[k]).slot for k in range(i, j)]
        if not all(0 <= s < ctx.array_lock_count for s in run_slots):
            return None

        lo_s = min(run_slots)
        hi_s = max(run_slots)
        if hi_s - lo_s + 1 != len(run_slots) or len(set(run_slots)) != len(run_slots):
            return None

        ctx.b.call(
            ctx.helper('ll_unlock_array_slots'),
            [(Ty.L, ctx.array_lock_slot(lo_s)), (Ty.L, MirConst(hi_s - lo_s + 1))],
            ty=None,
        )
        return j

    def _block(self, block: Block) -> None:
        ctx = self._ctx
        st = ctx.st
        b = ctx.b
        b.in_loop = block.loop
        b.heading('hir (block)', here=False)
        b.block(ctx.label(block))
        st.held = {}
        check.state(not st.call_out_made)

        for phi in block.phis:
            st.t[phi] = b.load(st.homes[phi], ty=_TY[check.not_none(phi.rep)])

        ops = block.ops[2:] if (self._fl is not None and block is self._fl.coro_start) else block.ops
        bail_op = self._fl.bailed_at.get(block) if self._fl is not None else None
        i = 0
        n_ops = len(ops)
        while i < n_ops:
            op = ops[i]
            if (
                self._fl is not None and
                self._fl.coro_sync and
                isinstance(op, Release) and
                not op.quiet and
                st.coro_rset is not None and
                all(is_reachable_const_none(a, st.coro_rset, st.coro_phi_owner) for a in op.args)
            ):
                i += 1
                continue

            if self._fl is not None and op is bail_op:
                self._fl.emit_resume_exit(check.not_none(op.state))
                return

            if isinstance(op, ArrayUnlock):
                nxt_i = self._try_batch_array_unlocks(ops, i, bail_op)
                if nxt_i is not None:
                    i = nxt_i
                    continue

            st.cur_cold_deps = op in st.cold_deps_ops
            self._op(op)
            i += 1

        st.cur_cold_deps = block in st.cold_deps_for_iter
        term = block.term
        b.heading(f'hir {type(term).__name__}')
        tctx = TermLowerCtx(self, block)
        tfn = self._term_table.get(type(term))
        if tfn is not None:
            tfn(tctx, term)
        elif (tfb := self._term_fallback) is not None:
            tfb(tctx, term)

    def _handler(self, target: int) -> None:
        ctx = self._ctx
        st = ctx.st
        ctx.b.heading('hir (handler)', here=False)
        ctx.b.block(f'bb{target}', cold=True)
        entry = st.handler_entries.get(target)
        if entry is not None:
            ctx.b.jmp(ctx.label(entry))
        else:
            ctx.hand_over(st.first_at[target])

    def _emit_leaving(self, leaving: LeavingRecord, top_counts: ta.Mapping[ta.Any, int] | None = None) -> None:
        ctx = self._ctx
        st = ctx.st
        b = ctx.b
        state = leaving.state

        if self._fl is not None:
            b.heading('hir (frameless leave)', here=False)
            b.block(leaving.label, cold=True)
            self._fl.emit_resume_exit(state, miss_targets=leaving.miss_targets)
            return

        refill_t = (
            (
                leaving.refill.globals_addr,
                leaving.refill.builtins_addr,
                leaving.refill.name_addr,
                leaving.refill.cell,
            )
            if leaving.refill is not None else None
        )

        if state.callee is not None:
            if ctx.use_deopt_vm:
                self._deopt_emit.emit_spliced_resuming(
                    leaving.label,
                    state,
                    leaving.held,
                    refill_t,
                    leaving.miss_targets,
                )
            else:
                self._resuming.emit_resuming(leaving.label, state, leaving.held, refill_t)
            return

        if ctx.use_deopt_vm:
            self._deopt_emit.emit_framed_leave(
                leaving.label,
                state,
                leaving.held,
                refill_t,
                leaving.miss_targets,
            )
            return

        dynamic_off = False
        body_label = leaving.label
        if leaving.refill is None and st.leave_off_home is not None and top_counts is not None:
            bk = ctx.top_leave_body_key(state, leaving.held, None)
            if top_counts.get(bk, 0) >= 2:
                shared = st.shared_leave_bodies.get(bk)
                first = shared is None
                if shared is None:
                    shared = st.shared_leave_bodies[bk] = ctx.cont(cold=True)

                b.block(leaving.label, cold=True)
                b.store(MirConst(state.instr.resume_offset), st.leave_off_home, ty=Ty.L)
                b.jmp(shared)
                if not first:
                    return

                body_label = shared
                dynamic_off = True

        b.heading('hir (leave)', here=False)
        b.block(body_label, cold=True)
        ctx.emit_unlock_all_array_locks()
        ctx.begin_virt_cache()
        try:
            objects = ctx.flush(state)
            forms: dict[int, MirValue] = {}
            for depth, entry in enumerate(state.stack):
                if leaving.held.get(ctx.nlp + depth) != entry:
                    forms[depth] = ctx.frame_form(entry, objects)
        finally:
            ctx.end_virt_cache()

        for depth, form in forms.items():
            ctx.store_viter_slot(ctx.nlp + depth, state.stack[depth], form)

        ctx.set_frame_sp(len(state.stack))
        if dynamic_off:
            off = b.load(check.not_none(st.leave_off_home), ty=Ty.L)
            b.store(b.add(b.bytecode, off), b.add(ctx.caller_frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
        else:
            b.set_instr_ptr(state.instr.resume_offset)

        if (refill := leaving.refill) is not None:
            b.call(
                ctx.helper('rt_global_watch_refill_in'),
                [
                    (Ty.L, b.copy(refill.globals_addr)),
                    (Ty.L, b.copy(refill.builtins_addr)),
                    (Ty.L, MirConst(refill.name_addr)),
                    (Ty.L, MirConst(refill.cell)),
                ],
                ty=None,
            )

        ctx.materialize_viter_slots(state)
        ctx.close_owned_vrs(state)
        for v in state.drops:
            b.sr_xclose(ctx.val(v))

        b.ret(DEOPT_SENTINEL)

    def _emit_entry_guards_and_arrays(self) -> None:
        ctx = self._ctx
        st = ctx.st
        b = ctx.b

        if self._fl is not None:
            self._fl.emit_prologue()
        else:
            if (watched := ctx.watch_dicts) is not None:
                same_globals, same_builtins, other = ctx.cont(), ctx.cont(), ctx.cont(cold=True)
                g = b.load(b.add(ctx.caller_frame, _OBJ.frame_globals_offset), ty=Ty.L)
                b.jnz(b.cmp('ceql', g, watched[0], ty=Ty.W), same_globals, other)
                b.block(same_globals)
                bi = b.load(b.add(ctx.caller_frame, _OBJ.frame_builtins_offset), ty=Ty.L)
                b.jnz(b.cmp('ceql', bi, watched[1], ty=Ty.W), same_builtins, other)
                b.block(other, cold=True)
                root = ctx.graph.entry.term
                if isinstance(root, Dispatch) and root.resumes:
                    b.ret(DEOPT_SENTINEL)
                else:
                    ctx.hand_over(ctx.graph.decoded.instrs[0])

                b.block(same_builtins)

            if ctx.deps.has_deps:
                deps_ok, deps_bad = ctx.cont(), ctx.cont(cold=True)
                b.jnz(ctx.deps_ok(), deps_ok, deps_bad)
                b.block(deps_bad, cold=True)
                root = ctx.graph.entry.term
                if isinstance(root, Dispatch) and root.resumes:
                    b.ret(DEOPT_SENTINEL)
                else:
                    ctx.hand_over(ctx.graph.decoded.instrs[0])

                b.block(deps_ok)

            ctx.emit_tcs_lookup()

        for slot in range(st.array_lock_count):
            b.store(0, ctx.array_lock_slot(slot), ty=Ty.L)

        if st.array_cache_count > 0:
            cbuf = check.not_none(st.array_cache_buf)
            b.store(0, cbuf, ty=Ty.L)
            for slot in range(st.array_cache_count):
                sp = ctx.array_cache_slot(slot)
                b.store(0, sp, ty=Ty.L)
                b.store(0, b.add(sp, 8), ty=Ty.L)
                b.store(0, b.add(sp, 16), ty=Ty.L)

    def _emit_cold_sections(self) -> None:
        ctx = self._ctx
        st = ctx.st
        b = ctx.b
        done: set[int] = set()
        emitted = 0

        def targets() -> set[int]:
            return {p.handler.target for p in st.pad_specs}

        top_counts: dict[ta.Any, int] = {}
        counted = 0
        while emitted < len(st.leaving) or len(done) < len(targets()):
            if st.leave_off_home is not None and counted < len(st.leaving):
                for lv in st.leaving[counted:]:
                    if lv.state.callee is None and lv.refill is None:
                        bk = ctx.top_leave_body_key(lv.state, lv.held, None)
                        top_counts[bk] = top_counts.get(bk, 0) + 1

                counted = len(st.leaving)

            for leaving in st.leaving[emitted:]:
                self._emit_leaving(leaving, top_counts)
                emitted += 1

            self._resuming.emit_shared_exits()
            for target in sorted(targets() - done):
                done.add(target)
                self._handler(target)

        for pad in st.pad_specs:
            ctx.emit_pad(pad)

        for vti_rec in st.vti_err_tramps:
            b.block(vti_rec.label, cold=True)
            need_exc = bool(vti_rec.owned_vrs or vti_rec.drops)
            exc = (
                check.not_none(b.call(ctx.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
                if need_exc else None
            )
            for vti in vti_rec.vtis:
                for a in vti.args:
                    b.sr_xclose(ctx.val(a))

            for vr in vti_rec.owned_vrs:
                for k, a in enumerate(vr.args[1:]):
                    if vr.owned_mask & (1 << k):
                        b.sr_xclose(ctx.val(a))

            for dv in vti_rec.drops:
                b.sr_xclose(ctx.val(dv))

            if exc is not None:
                b.call(ctx.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)

            b.jmp(vti_rec.base_label)

        for fl_rec in st.fl_err_tramps:
            b.block(fl_rec.label, cold=True)
            self.emit_frameless_throw(fl_rec.instr, fl_rec.state)

        for mt_rec in st.miss_tramps:
            b.block(mt_rec.label, cold=True)
            for mt in mt_rec.targets:
                cargs: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(mt.word_addr)), (Ty.L, mt.obj_val)]
                if mt.extra_word is not None:
                    cargs.append((Ty.L, b.copy(mt.extra_word) if mt.extra_word else MirConst(0)))
                b.call(ctx.helper(mt.helper_name), cargs, ty=None)
            b.jmp(mt_rec.base_miss)

        if st.ret_deopt_lbl is not None:
            b.block(st.ret_deopt_lbl, cold=True)
            b.ret(DEOPT_SENTINEL)

        if st.oom is not None:
            b.block(st.oom, cold=True)
            b.call(ctx.helper('Py_FatalError'), [(Ty.L, MirConst(ct.addressof(OOM_MESSAGE)))], ty=None)
            b.ret(0)

        if self._fl is not None:
            self._fl.emit_prologue_deopt_block()
        else:
            b.heading('hir (error exit)', here=False)
            b.block(ERROR_LABEL, cold=True)
            ctx.emit_unlock_all_array_locks()
            ctx.traceback_here()
            b.jmp(ERROR_RAW_LABEL)
            b.block(ERROR_RAW_LABEL, cold=True)
            ctx.emit_unlock_all_array_locks()
            b.ret(0)

        if st.deopt_table.has_sites and not self.relocating:
            rw = st.deopt_table.allocate_raw_words()
            tbl_addr = rw.addr
            for blk in b.fn.blocks:
                for idx_i, inst in enumerate(blk.insts):
                    if isinstance(inst, ColdCall) and inst.ctx == DEOPT_TABLE_PLACEHOLDER:
                        blk.insts[idx_i] = dc.replace(inst, ctx=tbl_addr)
                if isinstance(blk.term, ColdExit) and blk.term.ctx == DEOPT_TABLE_PLACEHOLDER:
                    blk.term = dc.replace(blk.term, ctx=tbl_addr)

    def _lower_body(self) -> Function:
        ctx = self._ctx
        st = ctx.st
        b = ctx.b
        order = self._fl.active_order if self._fl is not None else ctx.graph.reachable()
        total_ops = sum(len(blk.ops) for blk in order)
        st.is_small = len(order) <= SMALL_MAX_BLOCKS and total_ops <= SMALL_MAX_OPS
        st.is_compact = len(order) <= COMPACT_MAX_BLOCKS and total_ops <= COMPACT_MAX_OPS

        b.block('start')
        if ctx.inputs.header is not None:
            b.comment(ctx.inputs.header)

        if self._fl is not None:
            self._fl.init_slots(order)
        else:
            st.lp = b.localsplus()
            b.fn.meta['localsplus'] = st.lp
            b.fn.meta['nlocalsplus'] = st.nlp

        st.entry_ivers = b.and_(
            b.load(b.add(st.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed'),
            ~_OBJ.eval_events_mask,
        )

        st.trips = None
        if any(isinstance(op, BackEdge) for blk in order for op in blk.ops):
            st.trips = b.alloc8(8)
            root = ctx.graph.entry.term
            resumed = isinstance(root, Dispatch) and bool(root.resumes)
            b.store(PERIODIC_EVERY if resumed else 1, st.trips, ty=Ty.L)

        if any(isinstance(blk.term, Send) for blk in order):
            st.send_home = b.alloc8(8)

        max_alock = max(
            (op.lock_slot for blk in order for op in blk.ops if isinstance(op, ArrayBuf) and op.lock_slot >= 0),
            default=-1,
        )
        if max_alock >= 0 and ctx.can_resolve_helper('PyMutex_Unlock'):
            st.array_lock_count = max_alock + 1
            st.array_lock_buf = b.alloc8(8 * st.array_lock_count)

        max_acache = max(
            (s for blk in order for op in blk.ops if isinstance(op, ArrayCacheLoad) for s, _, _, _ in op.specs),
            default=-1,
        )
        if max_acache >= 0 and ctx.can_resolve_helper('ll_array_cache_load_batch'):
            st.array_cache_count = max_acache + 1
            st.array_cache_buf = b.alloc8(8 + 24 * st.array_cache_count)

        ctx.alloc_viter_and_phi_homes(order)
        ctx.alloc_scratch_and_callee_homes(order)
        if self._fl is None and any(
                (
                    isinstance(op, CallKnown) and (
                        op.await_coro or
                        (op.unboxed_sig and op.rep is Rep.INT) or
                        (
                            ctx.inputs.direct_entries and
                            op.exact and
                            not op.is_generator and
                            op.self_known and
                            not op.observed
                        )
                    )
                ) or
                (
                    isinstance(op, CallBound) and (
                        (op.unboxed_sig and op.rep is Rep.INT) or
                        (ctx.inputs.direct_entries and not op.observed)
                    )
                )
                for block in order
                for op in block.ops
        ):
            st.tcs_home = b.alloc8(8)
        self._emit_entry_guards_and_arrays()

        entry_blk = (
            self._fl.coro_start if self._fl is not None and self._fl.coro_start is not None else
            order[0] if self._fl is not None else
            ctx.graph.entry
        )
        b.jmp(ctx.label(entry_blk))

        check_abort = ctx.inputs.check_abort
        for block in order:
            if check_abort is not None:
                check_abort()
            self._block(block)

        b.in_loop = False
        self._emit_cold_sections()
        return b.fn

    def lower(self) -> Function:
        prev_ast_cache = push_inline_ast_cache()
        try:
            return self._lower_body()
        finally:
            pop_inline_ast_cache(prev_ast_cache)
            if self._ctx.deps.has_deps:
                self._ctx.deps.finalize()
