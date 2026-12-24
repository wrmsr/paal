"""
Acyclic lowering inputs, shared mutable state (`_LowerState`), and leaf MIR emission context (`LowerContext`).

Ownership flows strictly downward with zero back-references or cycles:

    LowerInputs + _LowerState
               │
               ▼
          LowerContext      (leaf MIR/frame/slot/box/flush/deopt-record primitives)
               ▲
               │
         CalleeResumer(ctx)
               ▲
               │
          DeoptEmitter(ctx, resuming)
               ▲
               │
         FramelessHelper(ctx, deopt_emit)
               ▲
               │
            Lowerer         (thin orchestrator; zero cycles, no manual dispose())
"""
import ctypes as ct
import itertools
import sys
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ...bytecode.decoding import HandlerInfo
from ...cpy.builder import FrameFunctionBuilder
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.conventions import ERROR_LABEL
from ...cpy.conventions import ERROR_RAW_LABEL
from ...cpy.layout import object_layout
from ...llpy import emit_inline
from ...llpy.lib.containers import box_float_freelist_inline as _ll_box_float_freelist_inline
from ...llpy.lib.containers import box_int_freelist_inline as _ll_box_int_freelist_inline
from ...llpy.types import MTYPES as _LL_MTYPES
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...sites.caches import GlobalCacheCells
from ...targets import get_native_target
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.graphs import Block
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.ops import UNBOXED_RET_INT
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import BoxBool
from ..ir.ops import BytesConcat
from ..ir.ops import Const
from ..ir.ops import ConstInt
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardVersionSet
from ..ir.ops import Leaf
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import StrConcat
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import unpack_unboxed_sig
from ..ir.optraits import NO_RELEASE_STATIC_OPS
from ..ir.optraits import VIRTUAL_VALUE_OPS
from ..ir.optraits import is_virtual_composite
from ..ir.optraits import is_virtual_ref_iter
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..lifting.errors import HirUnsupportedError
from ..lifting.plans import SitePlans
from ..lifting.subtypes import populate_version_table
from . import depsplan
from . import releases
from . import virtuals
from .deoptvm import DeoptTableBuilder
from .deps import DepSet
from .sitewords import SiteWords


if ta.TYPE_CHECKING:
    from ..profiling.store import ProfileStore
    from .resuming import ActiveCallee


##


_EMPTY_DEPS: DepSet = DepSet()

_OBJ = object_layout()
_LL = _rt.get_ll_layout()
_OB_MUTEX_OFF = _LL['ob_mutex_offset']
_LONG = _rt.get_long_layout()
_TYPE = _rt.get_type_layout()

# What Py_FatalError is told when an allocation fails where the code cannot go back (docs/74): a buffer that lives as
# long as the process, since compiled code holds its address.
OOM_MESSAGE = ct.create_string_buffer(b'JIT: out of memory in compiled code')

HeldSlots: ta.TypeAlias = dict[int, StackEntry]  # frame slot -> the stack entry it is known to hold
CallOutMade: ta.TypeAlias = list[tuple[int, StackEntry, MirValue]]


def is_made_stack_entry(entry: StackEntry) -> bool:
    """Whether `frame_form(entry)` allocates/increfs a fresh owned stackref that must be closed on continuation."""

    return (
        entry.dup or
        type(entry.value) in VIRTUAL_VALUE_OPS or
        (entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT))
    )


# The two bools, by address: a flag is made the one or the other by arithmetic.
_PY_TRUE_ADDR = id(True)
_PY_FALSE_ADDR = id(False)

# sys._is_immortal (3.15): is the object immortal now - and so for good.
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

# CPython 3.15 static small ints [-neg_count, pos_count): contiguous immortal PyLongObject array.
SMALL_INT_LO = -_OBJ.small_int_neg_count
SMALL_INT_HI = _OBJ.small_int_pos_count
SMALL_INT_COUNT = SMALL_INT_HI - SMALL_INT_LO
SMALL_INT_ZERO = _OBJ.small_int_addr(0)
SMALL_INT_STRIDE = _OBJ.small_int_stride

# The runtime's refill of a global cell's watched word, as a compile calls it (the thread stays attached).
_WATCH_REFILL = ct.PYFUNCTYPE(None, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_void_p)
WATCHED_WORD = 3 * 8  # where in a global cell the watched word is (GlobalCell.ref)

_RECEIVER_MISS_OPS = frozenset({
    'LOAD_ATTR',
    'STORE_ATTR',
    'LOAD_SPECIAL',
    'TO_BOOL',
})

_OPERAND_MISS_ARITY: ta.Mapping[str, int] = frozendict({
    'BINARY_OP': 2,
    'COMPARE_OP': 2,
    'CONTAINS_OP': 2,
    'UNARY_NEGATIVE': 1,
    'UNARY_INVERT': 1,
    'GET_ITER': 1,
    'UNPACK_SEQUENCE': 1,
    'DELETE_ATTR': 1,
    'STORE_SUBSCR': 3,
})


##
# Inputs, records, and grouped state containers


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LowerInputs:
    """Immutable configuration and inputs for one HIR -> MIR lowering invocation."""

    graph: Graph = dc.field() | dc.field_options(repr_fn='short')
    code: types.CodeType
    helpers: dict[str, int] = dc.field() | dc.field_options(repr_fn='short')
    name: str
    notes: dict[int, str] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    header: str | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    site_plans: SitePlans | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    force_leave: int | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    force_side: int | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    direct_entries: bool = False
    use_deps: bool = True
    arch: str | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    frameless: bool = False
    coro_start: Block | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    unboxed_sig: int = 0
    fast: bool = False
    miss_store: ProfileStore | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    callee_stores: ta.Mapping[types.CodeType, ProfileStore] | None = (
        dc.field(default=None) | dc.field_options(repr_fn='short')
    )
    check_abort: ta.Callable[[], None] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    unboxed_sig_cache: dict[int, int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    relocating: bool = False


@dc.dataclass(frozen=True, slots=True)
class RefillSpec:
    """A global cell's watched word to be filled again on the way out (a GuardGlobal that missed)."""

    globals_addr: int
    builtins_addr: int
    name_addr: int
    cell: int


@dc.dataclass(frozen=True, slots=True)
class PadSpec:
    """A landing pad of this engine's own: where an instruction of its own lowering goes when it has raised."""

    label: str
    handler: HandlerInfo
    depth: int   # the frame's stack depth at the raise
    offset: int  # the instruction's bytecode offset (pushed where the handler wants the faulting offset)
    traceback: bool = True  # the frame enters the exception's traceback here (not where it is raised again as it came)
    # the faulting instruction a handler is given is where the frame's instruction pointer is - a RERAISE has just
    # put it back to where the exception was first raised - and not this instruction (docs/70)
    restored: bool = False


@dc.dataclass(frozen=True, slots=True)
class MissTarget:
    """One cold-path profile-miss recording call emitted on a guard failure."""

    helper_name: str
    word_addr: int
    obj_val: MirValue
    extra_word: int | None = None
    is_sr: bool = False


@dc.dataclass(frozen=True, slots=True)
class LeavingRecord:
    """Deferred cold deopt block queued during hot-path lowering."""

    label: str
    state: FrameState = dc.field() | dc.field_options(repr_fn='short')
    held: ta.Mapping[int, StackEntry] = dc.field() | dc.field_options(repr_fn='short')
    refill: RefillSpec | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    miss_targets: tuple[MissTarget, ...] = dc.field(default=()) | dc.field_options(repr_fn='short')


@dc.dataclass(frozen=True, slots=True)
class VtiErrTramp:
    """Cold error-path trampoline closing live virtual tuple iterators, owned virtual records, and drops."""

    label: str
    vtis: tuple[VirtualTupleIter, ...] = dc.field() | dc.field_options(repr_fn='short')
    owned_vrs: tuple[VirtualRecord, ...] = dc.field() | dc.field_options(repr_fn='short')
    drops: tuple[Value, ...] = dc.field() | dc.field_options(repr_fn='short')
    base_label: str


@dc.dataclass(frozen=True, slots=True)
class FlErrTramp:
    """Cold frameless throw trampoline forwarding to `FramelessHelper.emit_resume_exit`."""

    label: str
    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    state: FrameState = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(frozen=True, slots=True)
class MissTramp:
    """Cold miss-recording trampoline used when `hir_deopt_vm` is unavailable."""

    label: str
    targets: tuple[MissTarget, ...] = dc.field() | dc.field_options(repr_fn='short')
    base_miss: str


@dc.dataclass(slots=True)
class VirtualIterHomes:
    """C-stack homes allocated for scalarized virtual iterators across loop iterations."""

    idx: dict[VirtualSeqIter | VirtualTupleIter | VirtualEnumIter, Temp] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    end: dict[VirtualSeqIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    range_cur: dict[VirtualRangeIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    range_rem: dict[VirtualRangeIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    range_step: dict[VirtualRangeIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    dict_pos: dict[VirtualDictIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    dict_used: dict[VirtualDictIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    dict_rem: dict[VirtualDictIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    set_pos: dict[VirtualSetIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    set_used: dict[VirtualSetIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    set_rem: dict[VirtualSetIter, Temp] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    enum_idx_home: Temp | None = None
    dict_val_home: Temp | None = None
    range_idx_home: Temp | None = None


class ResumedLiveness:
    """Pure read-only graph liveness analyzer partitioning `state.drops` across spliced callee resume boundaries."""

    __slots__ = ('_graph', '_def_blocks', '_live_at_resumed')

    def __init__(self, graph: Graph) -> None:
        super().__init__()

        self._graph = graph
        self._def_blocks: dict[Value, Block] | None = None
        self._live_at_resumed: dict[tuple[Block, Value], bool] = {}

    @staticmethod
    def _operands_use(operands: ta.Iterable[Value], target: Value) -> bool:
        stack = list(operands)
        seen_virt: set[int] = set()
        while stack:
            v = stack.pop()
            if v is target:
                return True

            if is_virtual_composite(v):
                vid = id(v)
                if vid not in seen_virt:
                    seen_virt.add(vid)
                    stack.extend(v.args)

        return False

    def is_live_at_resumed(self, resumed: Block, v: Value) -> bool:
        key = (resumed, v)
        cached = self._live_at_resumed.get(key)
        if cached is not None:
            return cached

        def_blocks = self._def_blocks
        if def_blocks is None:
            def_blocks = {}
            for blk in self._graph.blocks:
                for phi in blk.phis:
                    def_blocks[phi] = blk
                for op in blk.ops:
                    def_blocks[op] = blk
            self._def_blocks = def_blocks

        def_blk = def_blocks.get(v)
        if def_blk is resumed:
            self._live_at_resumed[key] = False
            return False

        visited: set[Block] = {resumed}
        work: list[Block] = [resumed]
        found = False
        while work:
            blk = work.pop()
            if blk is resumed:
                for phi in blk.phis:
                    if self._operands_use(phi.incoming, v):
                        found = True
                        break
                if found:
                    break

            for op in blk.ops:
                if self._operands_use(op.operands(), v):
                    found = True
                    break
            if found:
                break

            if blk.term is not None and self._operands_use(blk.term.operands(), v):
                found = True
                break

            for succ in blk.successors():
                for phi in succ.phis:
                    for pred, inc in zip(succ.preds, phi.incoming):
                        if pred is blk and self._operands_use((inc,), v):
                            found = True
                            break
                    if found:
                        break
                if found:
                    break

                if succ is def_blk:
                    continue

                if succ not in visited:
                    visited.add(succ)
                    work.append(succ)

            if found:
                break

        self._live_at_resumed[key] = found
        return found

    def split_drops(
            self,
            state: FrameState,
            outermost: CalleeFrame,
    ) -> tuple[tuple[Value, ...], tuple[Value, ...]]:
        """
        Partition `state.drops` into `(callee_drops, caller_drops)` relative to `outermost.resumed`.

        Values still live on entry to `outermost.resumed` (for example caller-owned `VirtualRecord` captures whose
        `Release` sits in `outermost.resumed` or later) must stay alive when the callee returns normally to
        `outermost.resumed`, and must only be closed on paths that bypass `outermost.resumed` (`raised`, `fo_leave`).
        """

        if not state.drops:
            return (), ()

        callee_d: list[Value] = []
        caller_d: list[Value] = []
        resumed = outermost.resumed
        for v in state.drops:
            if self.is_live_at_resumed(resumed, v):
                caller_d.append(v)
            else:
                callee_d.append(v)

        return tuple(callee_d), tuple(caller_d)


class FramelessState:
    """Pure mutable state & read-only slot queries for frameless/unboxed register-passing lowering."""

    __slots__ = (
        'nlp',
        'coro_start',
        'coro_sync',
        'argcount',
        'self_code_addr',
        'self_state_addr',
        'unboxed_sig',
        'unboxed_arg_mask',
        'unboxed_arg_set',
        'unboxed_ret_int',
        'skip_return_mats',
        'active_order',
        'bailed_at',
        'func',
        'arg_params',
        'written_locals',
        'local_slots',
        'stack_slots',
        'here',
        'deopt_buf',
        'deopt_prologue_lbl',
        'next_off',
    )

    def __init__(
            self,
            *,
            graph: Graph,
            code: types.CodeType,
            b: FrameFunctionBuilder,
            coro_start: Block | None,
            unboxed_sig: int,
            active_order: list[Block],
            bailed_at: dict[Block, Op],
    ) -> None:
        super().__init__()

        self.nlp: int = graph.nlocalsplus
        self.coro_start: Block | None = coro_start
        self.coro_sync: bool = coro_start is not None
        self.argcount: int = code.co_argcount + code.co_kwonlyargcount
        self.self_code_addr: int = id(code)
        self.self_state_addr: int = _rt.code_state_addr(code)
        self.unboxed_sig: int = unboxed_sig
        if unboxed_sig:
            ub_mask, ub_ret, _ = unpack_unboxed_sig(unboxed_sig)
            self.unboxed_arg_mask: int = ub_mask
            self.unboxed_arg_set: frozenset[int] = frozenset(
                i for i in range(self.argcount) if (ub_mask >> i) & 1
            )
            self.unboxed_ret_int: bool = ub_ret == UNBOXED_RET_INT
        else:
            self.unboxed_arg_mask = 0
            self.unboxed_arg_set = frozenset()
            self.unboxed_ret_int = False

        self.skip_return_mats: set[Op] = set()
        self.active_order: list[Block] = active_order
        self.bailed_at: dict[Block, Op] = bailed_at
        self.func: Temp = b.param('func')
        self.arg_params: tuple[Temp, ...] = tuple(b.param(f'a{i}') for i in range(self.argcount))
        self.written_locals: tuple[int, ...] = ()
        self.local_slots: dict[int, Temp] = {}
        self.stack_slots: dict[int, Temp] = {}
        self.here: Temp = Temp('__fl_here__')
        self.deopt_buf: Temp = Temp('__fl_deopt_buf__')
        self.deopt_prologue_lbl: str | None = None
        instrs = graph.decoded.instrs
        self.next_off: dict[int, int] = {
            a.offset: b_ins.offset for a, b_ins in itertools.pairwise(instrs)
        }

    def is_unboxed_load(self, v: Value) -> ta.TypeGuard[LoadLocal]:
        return isinstance(v, LoadLocal) and v.index in self.unboxed_arg_set

    def next_offset_of(self, offset: int) -> int:
        return self.next_off.get(offset, -1)

    def load_local(self, b: FrameFunctionBuilder, index: int) -> MirValue:
        if (slot := self.local_slots.get(index)) is not None:
            return b.load(slot, ty=Ty.L)

        if index < self.argcount:
            return b.sr_borrow(self.arg_params[index])

        return b.sr_null()

    def slot(self, index: int) -> Temp:
        if index < self.nlp:
            return self.local_slots[index]

        return self.stack_slots[index]


class _LowerState:
    """Shared mutable lowering state owned by `LowerContext` (strictly cycle-free; holds zero collaborator refs)."""

    __slots__ = (
        'b',
        'arch',
        'names',
        'nlp',
        'frame',
        'tstate',
        'fl_state',
        'resumed_liveness',
        'next_off',
        'coro_rset',
        'coro_phi_owner',
        'lp',
        'k',
        'entry_ivers',
        'trips',
        'send_home',
        'tcs_home',
        'tcs_val',
        'array_lock_buf',
        'array_lock_count',
        'array_cache_buf',
        'array_cache_count',
        'watch_dicts',
        'first_at',
        'handler_entries',
        't',
        'default_home',
        'default_home_w',
        'scratch',
        'callee_home',
        'resumed_home',
        'iter_home',
        'iter_idx_home',
        'pads',
        'pad_specs',
        'vti_err_tramps',
        'fl_err_tramps',
        'miss_tramps',
        'homes',
        'viter',
        'held',
        'call_out_made',
        'active_callee',
        'deopt_table',
        'use_deopt_vm',
        'ret_deopt_lbl',
        'leaving',
        'leave_labels',
        'leave_off_home',
        'shared_leave_bodies',
        'virt_cache',
        'words',
        'subtype_tables',
        'synth_tuples',
        'deferred_tuples',
        'deferred_tuple_cells',
        'pinned_callee_stores',
        'body_cell',
        'body_cells',
        'deps',
        'watched_ops',
        'check_deps_before',
        'cold_deps_ops',
        'cold_deps_for_iter',
        'skip_mon_ops',
        'cur_cold_deps',
        'oom',
        'leaves',
        'sides',
        'is_small',
        'is_compact',
        'forced_leave',
    )

    def __init__(
            self,
            inputs: LowerInputs,
            b: FrameFunctionBuilder,
            *,
            fl_state: FramelessState | None,
            coro_order: list[Block] | None,
            use_deopt_vm: bool,
    ) -> None:
        super().__init__()

        graph = inputs.graph
        self.b = b
        self.arch: str = inputs.arch if inputs.arch is not None else get_native_target().arch
        self.names: tuple[str, ...] = inputs.code.co_names
        self.nlp: int = graph.nlocalsplus
        self.frame: MirValue = b.frame
        self.tstate: MirValue = b.tstate
        self.fl_state: FramelessState | None = fl_state
        self.resumed_liveness = ResumedLiveness(graph)

        self.next_off: dict[int, int] | None = None
        self.coro_rset: set[Block] | None = set(coro_order) if coro_order is not None else None
        self.coro_phi_owner: dict[Phi, Block] = (
            {phi: blk for blk in coro_order for phi in blk.phis} if coro_order is not None else {}
        )

        self.lp: Temp = Temp('lp')
        self.k: int = 0
        self.entry_ivers: Temp | None = None
        self.trips: Temp | None = None
        self.send_home: Temp | None = None
        self.tcs_home: Temp | None = None
        self.tcs_val: Temp | None = None
        self.array_lock_buf: Temp | None = None
        self.array_lock_count: int = 0
        self.array_cache_buf: Temp | None = None
        self.array_cache_count: int = 0

        self.watch_dicts = inputs.site_plans.watch_dicts if inputs.site_plans is not None else None
        self.first_at = {blk.offset: blk.instrs[0] for blk in graph.decoded.blocks}
        root = graph.entry.term
        self.handler_entries: dict[int, Block] = (
            {r.offset: r.block for r in root.handlers} if isinstance(root, Dispatch) else {}
        )

        self.t: dict[Value, MirValue] = {}
        self.default_home: Temp | None = None
        self.default_home_w: Temp | None = None
        self.scratch: Temp | None = None
        self.callee_home: Temp | None = None
        self.resumed_home: Temp | None = None
        self.iter_home: Temp | None = None
        self.iter_idx_home: Temp | None = None

        self.pads: dict[tuple[int, int, int, int, bool, bool], str] = {}
        self.pad_specs: list[PadSpec] = []
        self.vti_err_tramps: list[VtiErrTramp] = []
        self.fl_err_tramps: list[FlErrTramp] = []
        self.miss_tramps: list[MissTramp] = []

        self.homes: dict[Phi, Temp] = {}
        self.viter = VirtualIterHomes()
        self.held: HeldSlots = {}
        self.call_out_made: CallOutMade = []
        self.active_callee: ActiveCallee | None = None
        self.deopt_table = DeoptTableBuilder()
        self.use_deopt_vm: bool = use_deopt_vm
        self.ret_deopt_lbl: str | None = None

        self.leaving: list[LeavingRecord] = []
        self.leave_labels: dict[ta.Any, str] = {}
        self.leave_off_home: Temp | None = None
        self.shared_leave_bodies: dict[ta.Any, str] = {}
        self.virt_cache: dict[VirtualRecord | VirtualTuple | VirtualList | VirtualDict, MirValue] | None = None

        self.words = SiteWords()
        self.subtype_tables: dict[tuple[ta.Any, ...], int] = {}
        self.synth_tuples: frozenset[int] = frozenset(graph.synth_tuples)
        self.deferred_tuples: list[tuple[_rt.RawWords, tuple[ta.Any, ...]]] = []
        self.deferred_tuple_cells: dict[int, int] = {}
        self.pinned_callee_stores: set[int] = set()

        self.body_cell: dict[GuardGlobal | ReadGlobal, int] = {}
        self.body_cells: GlobalCacheCells | None = None
        self.deps: DepSet = _EMPTY_DEPS
        self.watched_ops: set[Op] = set()
        self.check_deps_before: set[Op] = set()
        self.cold_deps_ops: set[Op] = set()
        self.cold_deps_for_iter: set[Block] = set()
        self.skip_mon_ops: set[Op] = set()
        self.cur_cold_deps: bool = False

        self.oom: str | None = None
        self.leaves: int = 0
        self.sides: int = 0
        self.is_small: bool = False
        self.is_compact: bool = False
        self.forced_leave: bool = False


##
# Leaf MIR lowering context


class LowerContext:
    """
    Leaf lowering service owning `inputs` and `_LowerState`.

    All lowering collaborators (`CalleeResumer`, `DeoptEmitter`, `FramelessHelper`, `virtuals`, `Lowerer`) depend
    strictly downward on `LowerContext`; `LowerContext` never holds a reference to any collaborator.
    """

    def __init__(
            self,
            inputs: LowerInputs,
            b: FrameFunctionBuilder,
            *,
            fl_state: FramelessState | None,
            coro_order: list[Block] | None,
            order: list[Block],
    ) -> None:
        super().__init__()

        self.inputs = inputs
        use_deopt_vm = self._can_resolve_in(inputs.helpers, 'hir_deopt_vm')
        self.st = _LowerState(
            inputs,
            b,
            fl_state=fl_state,
            coro_order=coro_order,
            use_deopt_vm=use_deopt_vm,
        )
        self._init_global_cells(order, inputs.helpers, use_deps=inputs.use_deps)
        self.st.k = 0

    @staticmethod
    def _can_resolve_in(helpers: dict[str, int], name: str) -> bool:
        if name in helpers:
            return True

        if type(helpers) is dict:
            return False

        try:
            _ = helpers[name]
            return True
        except (KeyError, AttributeError):
            return False

    def _init_global_cells(self, order: list[Block], helpers: dict[str, int], *, use_deps: bool) -> None:
        st = self.st
        guards = [op for block in order for op in block.ops if isinstance(op, (GuardGlobal, ReadGlobal))]
        checked = st.watch_dicts
        if any(guard.own and (id(guard.globals), id(guard.builtins)) != checked for guard in guards):
            # (the lifter and this must agree on which dicts the entry checks: never code without that check)
            raise HirUnsupportedError('global', "a guard on the function's own globals, and no check of them at entry")

        if use_deps and self.inputs.force_leave is None and self.inputs.force_side is None:
            plan = depsplan.plan_deps(self.inputs.graph, order, st.handler_entries)
            if plan is not None:
                st.deps = plan.deps
                st.watched_ops = plan.watched_ops
                st.check_deps_before = plan.check_deps_before
                st.cold_deps_ops = plan.cold_deps_ops
                st.cold_deps_for_iter = plan.cold_deps_for_iter
                st.skip_mon_ops = plan.skip_mon_ops

        cell_guards = [g for g in guards if g not in st.watched_ops]
        if cell_guards:
            st.body_cells = GlobalCacheCells.pooled(
                range(len(cell_guards)),
                alloc=_rt.global_cells_alloc,
                release=_rt.global_cells_release,
            )
            refill = _WATCH_REFILL(helpers['rt_global_watch_refill_in'])
            for index, guard in enumerate(cell_guards):
                cell = st.body_cell[guard] = st.body_cells.addr(index)
                refill(id(guard.globals), id(guard.builtins), id(guard.global_name), cell)

                # A word that did not fill - dicts the watcher does not take, a name it cannot key on - or that
                # holds something else already (the program rebound the name since the graph was made) would be a
                # guard that never passes: every call a way out to the interpreter. Such code is not made.
                word = _rt.atomic_read_u64(cell + WATCHED_WORD)
                if (word & ~3 != id(guard.obj)) if isinstance(guard, GuardGlobal) else not word:
                    raise HirUnsupportedError(
                        'global',
                        f'{guard.global_name}, read through a watched cell, cannot be watched',
                        # (a read of the function's own, in its own code - a global's value, a module's
                        # attribute: that one instruction can stay itself. A body's is its call's, and refused.)
                        site=(
                            check.not_none(guard.state).instr.offset
                            if isinstance(guard, ReadGlobal) or
                            check.not_none(guard.state).instr.opinfo.name == 'LOAD_ATTR'
                            else None
                        ),
                    )

    #
    # Core read/write accessors

    @property
    def b(self) -> FrameFunctionBuilder:
        return self.st.b

    @property
    def graph(self) -> Graph:
        return self.inputs.graph

    @property
    def code(self) -> types.CodeType:
        return self.inputs.code

    @property
    def arch(self) -> str:
        return self.st.arch

    @property
    def fast(self) -> bool:
        return self.inputs.fast

    @property
    def relocating(self) -> bool:
        return self.inputs.relocating

    @property
    def direct_entries(self) -> bool:
        return self.inputs.direct_entries

    @property
    def tstate(self) -> MirValue:
        return self.st.tstate

    @property
    def tid(self) -> MirValue:
        return self.st.b.tid

    @property
    def frame(self) -> MirValue:
        ac = self.st.active_callee
        return ac.ck_frame if ac is not None else self.st.frame

    @property
    def caller_frame(self) -> MirValue:
        return self.st.frame

    @property
    def nlp(self) -> int:
        return self.st.nlp

    @property
    def names(self) -> tuple[str, ...]:
        if (ac := self.st.active_callee) is not None:
            return ac.chain[-1].func.__code__.co_names

        return self.st.names

    @property
    def fl_state(self) -> FramelessState | None:
        return self.st.fl_state

    @property
    def thread_code_state(self) -> MirValue:
        return check.not_none(self.st.tcs_val)

    def emit_tcs_lookup(self) -> None:
        st = self.st
        if st.tcs_home is None:
            return

        # Resolve `ThreadCodeState *` ONCE in the framed entry block so framed->frameless call sites inside hot loops
        # stay branch-free and call-free (Design A frameless tracking).
        b = st.b
        tcs_fast, tcs_chk, tcs_hit, tcs_slow, tcs_done = (
            self.cont(),
            self.cont(),
            self.cont(),
            self.cont(cold=True),
            self.cont(),
        )
        tlbc_idx = b.load(b.add(st.tstate, _LL['tstate_tlbc_index_offset']), ty=Ty.L, op='loadsw')
        b.jnz(b.cmp('cultl', tlbc_idx, _LL['tcs_fast_slots'], ty=Ty.W), tcs_fast, tcs_slow)
        b.block(tcs_fast)
        tcs_cand = b.load(
            b.add(b.copy(_LL['tcs_fast_table_addr']), b.mul(tlbc_idx, 8)),
            ty=Ty.L,
            op='ldarl',
        )
        b.jnz(b.cmp('cnel', tcs_cand, 0, ty=Ty.W), tcs_chk, tcs_slow)
        b.block(tcs_chk)
        b.jnz(
            b.cmp(
                'ceql',
                b.load(b.add(tcs_cand, _LL['tcs_tstate_offset']), ty=Ty.L, atomic='relaxed'),
                st.tstate,
                ty=Ty.W,
            ),
            tcs_hit,
            tcs_slow,
        )
        b.block(tcs_hit)
        b.store(tcs_cand, st.tcs_home, ty=Ty.L)
        b.jmp(tcs_done)
        b.block(tcs_slow, cold=True)
        tcs_s = check.not_none(b.call(b.copy(_LL['tcs_get_slow_addr']), [(Ty.L, st.tstate)], ty=Ty.L))
        b.store(tcs_s, st.tcs_home, ty=Ty.L)
        b.jmp(tcs_done)
        b.block(tcs_done)
        st.tcs_val = b.load(st.tcs_home, ty=Ty.L)

    @property
    def viter(self) -> VirtualIterHomes:
        return self.st.viter

    @property
    def resumed_liveness(self) -> ResumedLiveness:
        return self.st.resumed_liveness

    @property
    def held(self) -> HeldSlots:
        return self.st.held

    @property
    def active_callee(self) -> ActiveCallee | None:
        return self.st.active_callee

    @active_callee.setter
    def active_callee(self, value: ActiveCallee | None) -> None:
        self.st.active_callee = value

    @property
    def deopt_table(self) -> DeoptTableBuilder:
        return self.st.deopt_table

    @property
    def use_deopt_vm(self) -> bool:
        return self.st.use_deopt_vm

    @property
    def words(self) -> SiteWords:
        return self.st.words

    @property
    def deps(self) -> DepSet:
        return self.st.deps

    @property
    def has_deps(self) -> bool:
        return self.st.cur_cold_deps

    @property
    def watch_dicts(self) -> tuple[int, int] | None:
        return self.st.watch_dicts

    @property
    def body_cells(self) -> GlobalCacheCells | None:
        return self.st.body_cells

    @property
    def body_cell(self) -> dict[GuardGlobal | ReadGlobal, int]:
        return self.st.body_cell

    @property
    def watched_ops(self) -> set[Op]:
        return self.st.watched_ops

    @property
    def subtype_tables(self) -> dict[tuple[ta.Any, ...], int]:
        return self.st.subtype_tables

    @property
    def deferred_tuples(self) -> list[tuple[_rt.RawWords, tuple[ta.Any, ...]]]:
        return self.st.deferred_tuples

    @property
    def is_compact(self) -> bool:
        return self.st.is_compact

    @property
    def is_small(self) -> bool:
        return self.st.is_small

    @property
    def inline_fast(self) -> bool:
        return (self.st.is_compact or self.st.b.in_loop) and not self.st.b.cur_cold

    @property
    def force_side(self) -> int | None:
        return self.inputs.force_side

    @property
    def is_forced(self) -> bool:
        return self.inputs.force_leave is not None or self.inputs.force_side is not None

    @property
    def leaves(self) -> int:
        return self.st.leaves

    @leaves.setter
    def leaves(self, value: int) -> None:
        self.st.leaves = value

    @property
    def sides(self) -> int:
        return self.st.sides

    @sides.setter
    def sides(self, value: int) -> None:
        self.st.sides = value

    @property
    def entry_breaker(self) -> MirValue:
        return check.not_none(self.st.entry_ivers)

    @property
    def trips(self) -> Temp:
        return check.not_none(self.st.trips)

    @property
    def send_home(self) -> Temp:
        return check.not_none(self.st.send_home)

    @property
    def scratch(self) -> Temp:
        return check.not_none(self.st.scratch)

    @property
    def meet(self) -> Temp:
        return check.not_none(self.st.default_home)

    @property
    def meet_w(self) -> Temp:
        return check.not_none(self.st.default_home_w)

    @property
    def callee_home(self) -> Temp | None:
        return self.st.callee_home

    @property
    def resumed_home(self) -> Temp | None:
        return self.st.resumed_home

    @property
    def iter_home(self) -> Temp | None:
        return self.st.iter_home

    @property
    def iter_idx_home(self) -> Temp | None:
        return self.st.iter_idx_home

    @property
    def array_lock_count(self) -> int:
        return self.st.array_lock_count

    @property
    def array_lock_buf(self) -> Temp | None:
        return self.st.array_lock_buf

    @property
    def array_cache_count(self) -> int:
        return self.st.array_cache_count

    @property
    def array_cache_buf(self) -> Temp:
        return check.not_none(self.st.array_cache_buf)

    @property
    def virt_cache(self) -> dict[VirtualRecord | VirtualTuple | VirtualList | VirtualDict, MirValue] | None:
        return self.st.virt_cache

    @virt_cache.setter
    def virt_cache(
            self,
            value: dict[VirtualRecord | VirtualTuple | VirtualList | VirtualDict, MirValue] | None,
    ) -> None:
        self.st.virt_cache = value

    def begin_virt_cache(self) -> None:
        self.st.virt_cache = {}

    def end_virt_cache(self) -> None:
        self.st.virt_cache = None

    def is_watched(self, op: Op) -> bool:
        return op in self.st.watched_ops

    #
    # Labels, symbols, values, and slots

    def label(self, block: Block) -> str:
        return f'h{block.number}'

    def cont(self, *, cold: bool = False) -> str:
        st = self.st
        st.k += 1
        lbl = f'k{st.k}'
        if cold or st.b.cur_cold:
            st.b.mark_cold(lbl)
        return lbl

    def next_offset_of(self, offset: int) -> int:
        st = self.st
        if st.next_off is None:
            ins = self.inputs.graph.decoded.instrs
            st.next_off = {ins[i].offset: ins[i + 1].offset for i in range(len(ins) - 1)}
        return st.next_off[offset]

    def ret_deopt_label(self) -> str:
        st = self.st
        if st.ret_deopt_lbl is None:
            st.ret_deopt_lbl = self.cont(cold=True)
        return st.ret_deopt_lbl

    def oom(self) -> str:
        st = self.st
        if st.oom is None:
            st.oom = self.cont(cold=True)
        return st.oom

    def helper(self, name: str) -> Temp:
        return self.st.b.copy(self.inputs.helpers[name])

    def has_helper(self, name: str) -> bool:
        return name in self.inputs.helpers

    def can_resolve_helper(self, name: str) -> bool:
        return self._can_resolve_in(self.inputs.helpers, name)

    def fn(self, addr: int) -> Temp:
        return self.st.b.copy(addr)

    def address(self, name: str) -> int:
        return self.inputs.helpers[name]

    def state_unboxed_sig(self, state_addr: int) -> int:
        cache = self.inputs.unboxed_sig_cache
        if cache is not None:
            cached = cache.get(state_addr)
            if cached is not None:
                return cached

            res = _rt.state_unboxed_sig(state_addr)
            cache[state_addr] = res
            return res

        return _rt.state_unboxed_sig(state_addr)

    def val(self, v: Value) -> MirValue:
        return self.st.t[v]

    def obj(self, v: Value) -> MirValue:
        """The object a stack reference refers to (its tag masked off)."""

        return self.st.b.sr_as_obj_borrow(self.st.t[v])

    def _deferred_tuple_cell(self, tup: tuple[ta.Any, ...]) -> int:
        st = self.st
        key = id(tup)
        addr = st.deferred_tuple_cells.get(key)
        if addr is None:
            cell = _rt.RawWords(1)
            addr = cell.addr
            st.deferred_tuple_cells[key] = addr
            st.deferred_tuples.append((cell, tup))
        return addr

    def const(self, obj: ta.Any) -> MirValue:
        st = self.st
        if st.synth_tuples and id(obj) in st.synth_tuples and not self.inputs.relocating:
            cell_addr = self._deferred_tuple_cell(obj)
            return st.b.sr_borrow(st.b.load(st.b.copy(cell_addr), ty=Ty.L))

        return st.b.sr_pinned(id(obj), immortal=_is_immortal(obj))

    def note(self, instr: DecodedInstr) -> None:
        notes = self.inputs.notes
        if notes is not None:
            self.st.b.comment(notes.get(instr.offset, f'{instr.offset} {instr.opinfo.name}'))

    def slot(self, index: int) -> Temp:
        """The address of the frame's slot `index` - a local's, or one of the operand stack's above them."""

        st = self.st
        if st.fl_state is not None:
            return st.fl_state.slot(index)

        return st.b.add(st.lp, index * 8)

    def stack_slot(self, depth: int) -> Temp:
        st = self.st
        if (ac := st.active_callee) is not None:
            return st.b.add(ac.ck_lp, (ac.ck_nlp + depth) * 8)

        return self.slot(st.nlp + depth)

    def local_slot(self, index: int) -> Temp:
        st = self.st
        if (ac := st.active_callee) is not None:
            return st.b.add(ac.ck_lp, index * 8)

        return self.slot(index)

    def set_frame_sp(self, depth: int) -> None:
        st = self.st
        if st.fl_state is not None:
            return

        st.b.set_stacktop(st.nlp + depth)

    def set_sp(self, depth: int) -> None:
        st = self.st
        if (ac := st.active_callee) is not None:
            st.b.store(
                st.b.add(ac.ck_lp, (ac.ck_nlp + depth) * 8),
                st.b.add(ac.ck_frame, _OBJ.frame_stackpointer_offset),
                ty=Ty.L,
            )
            return

        self.set_frame_sp(depth)

    def forget_from(self, depth: int) -> None:
        st = self.st
        for slot in [s for s in st.held if s >= st.nlp + depth]:
            del st.held[slot]

    def has_held_from(self, depth: int) -> bool:
        st = self.st
        return any(s >= st.nlp + depth for s in st.held)

    def consumed(self, state: FrameState, inputs: int, *, popped: bool = False) -> None:
        st = self.st
        if (ac := st.active_callee) is not None:
            if popped:
                ac.pops = inputs
            return

        depth = len(state.stack) - inputs
        self.forget_from(depth)
        if popped:
            self.set_frame_sp(depth)

    def left(self, depth: int, value: Value, ref: MirValue) -> None:
        st = self.st
        st.b.store(ref, self.slot(st.nlp + depth), ty=Ty.L)
        st.held[st.nlp + depth] = StackEntry(value, True)
        self.set_frame_sp(depth + 1)

    def site_words(self, count: int = 1, initial: int = 0) -> int:
        return self.st.words.words(count, initial)

    def subtype_table(self, op: GuardVersionSet) -> int:
        st = self.st
        key = (
            id(op.base),
            op.attr,
            op.kind,
            op.offset,
            op.member_kind,
            id(op.method_func),
            op.mask,
            op.extra_checks,
        )
        addr = st.subtype_tables.get(key)
        if addr is None:
            addr = st.words.words((op.mask + 1) // 2, 0)
            populate_version_table(addr, op.versions, op.mask)
            st.subtype_tables[key] = addr
        return addr

    #
    # Array lock & cache helpers

    def array_lock_slot(self, slot: int) -> MirValue:
        buf = check.not_none(self.st.array_lock_buf)
        return buf if slot == 0 else self.st.b.add(buf, 8 * slot)

    def array_cache_slot(self, slot: int) -> MirValue:
        return self.st.b.add(check.not_none(self.st.array_cache_buf), 8 + 24 * slot)

    def emit_clear_array_cache(self, lo: int, count: int) -> None:
        st = self.st
        if st.array_cache_count <= 0 or count <= 0 or not self.can_resolve_helper('ll_array_cache_clear'):
            return

        b = st.b
        cbuf = check.not_none(st.array_cache_buf)
        do_c, done_c = self.cont(cold=True), self.cont()
        b.jnz_nonnull(b.load(cbuf, ty=Ty.L), do_c, done_c)
        b.block(do_c, cold=True)
        b.call(
            self.helper('ll_array_cache_clear'),
            [(Ty.L, cbuf), (Ty.L, MirConst(lo)), (Ty.L, MirConst(count)), (Ty.L, b.tid)],
            ty=None,
        )
        b.jmp(done_c)
        b.block(done_c)

    def emit_unlock_array_slot(self, slot: int) -> None:
        st = self.st
        if slot < 0 or slot >= st.array_lock_count:
            return

        b = st.b
        ls = self.array_lock_slot(slot)
        p = b.load(ls, ty=Ty.L)
        do_u, done_u = self.cont(cold=True), self.cont()
        b.jnz_nonnull(p, do_u, done_u)
        b.block(do_u, cold=True)
        b.store(0, ls, ty=Ty.L)
        maddr = b.add(p, _OB_MUTEX_OFF)
        slow_u = self.cont(cold=True)
        b.jnz(b.casb(maddr, 1, 0), done_u, slow_u)
        b.block(slow_u, cold=True)
        b.call(self.helper('PyMutex_Unlock'), [(Ty.L, maddr)], ty=None)
        b.jmp(done_u)
        b.block(done_u)

    def emit_has_any_array_lock(self) -> MirValue:
        st = self.st
        if st.array_lock_count <= 0:
            return MirConst(0)

        b = st.b
        acc: MirValue = b.load(self.array_lock_slot(0), ty=Ty.L)
        for slot in range(1, st.array_lock_count):
            acc = b.or_(acc, b.load(self.array_lock_slot(slot), ty=Ty.L))
        return acc

    def emit_unlock_all_array_locks(self, *, hot: bool = False) -> None:
        st = self.st
        n = st.array_lock_count
        if n > 0:
            b = st.b
            if self.can_resolve_helper('ll_unlock_array_slots'):
                buf = check.not_none(st.array_lock_buf)
                if hot:
                    do_u, done_u = self.cont(cold=True), self.cont()
                    b.jnz_nonnull(self.emit_has_any_array_lock(), do_u, done_u)
                    b.block(do_u, cold=True)
                    b.call(self.helper('ll_unlock_array_slots'), [(Ty.L, buf), (Ty.L, MirConst(n))], ty=None)
                    b.jmp(done_u)
                    b.block(done_u)
                else:
                    b.call(self.helper('ll_unlock_array_slots'), [(Ty.L, buf), (Ty.L, MirConst(n))], ty=None)
            else:
                for slot in range(n - 1, -1, -1):
                    self.emit_unlock_array_slot(slot)

        if st.array_cache_count > 0:
            self.emit_clear_array_cache(0, st.array_cache_count)

    #
    # Dependency checks, close fast path, boxing, and materialization

    def deps_ok(self) -> MirValue:
        b = self.st.b
        # `DepBlock::valid` is initialized to 1 before `attach_code` release-publishes the entry and only
        # transitions monotonically 1 -> 0 on invalidation; readers seeing 1 read no newly-published memory.
        return b.cmp('cnel', b.load(b.copy(self.st.deps.addr), ty=Ty.L, atomic='relaxed'), 0, ty=Ty.W)

    def emit_deps_cold_check(self, hand_over: str) -> None:
        if not self.st.cur_cold_deps:
            return

        b = self.st.b
        still_ok = self.cont(cold=True)
        b.jnz(self.deps_ok(), still_ok, hand_over)
        b.block(still_ok, cold=True)

    def emit_close_if_nofin(
            self,
            ref: MirValue,
            slow: str,
            cont: str,
            *,
            val_type: type | None = None,
    ) -> None:
        releases.emit_close_if_nofin(self, ref, slow, cont, val_type=val_type)

    def hand_over(self, instr: DecodedInstr) -> None:
        self.set_frame_sp(instr.stack_depth)
        self.st.b.set_instr_ptr(instr.resume_offset)
        self.st.b.ret(DEOPT_SENTINEL)

    def traceback_here(self) -> None:
        st = self.st
        st.b.call(self.helper('ll_traceback_here'), [(Ty.L, st.tstate), (Ty.L, st.frame)], ty=None)

    def bool_ref(self, flag: MirValue) -> MirValue:
        b = self.st.b
        norm = b.cmp('cnew', flag, 0, ty=Ty.L)
        addr = b.add(_PY_FALSE_ADDR, b.mul(norm, _PY_TRUE_ADDR - _PY_FALSE_ADDR))
        return b.or_(addr, _OBJ.stackref_tag_refcnt)

    def box(self, raw: MirValue, rep: Rep) -> MirValue:
        """A new object for a machine number: an owned `PyObject *`."""

        st = self.st
        b = st.b
        cold = bool(b.cur_block and b.cur_block.cold)
        if rep is Rep.INT:
            if isinstance(raw, MirConst) and SMALL_INT_LO <= raw.value < SMALL_INT_HI:
                return MirConst(_OBJ.small_int_addr(raw.value))

            obj = b.call(self.helper('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L)

        elif not cold:
            if not self.inline_fast and self.can_resolve_helper('ll_box_float'):
                return check.not_none(b.call(
                    self.helper('ll_box_float'),
                    [(Ty.D, raw), (Ty.L, st.tstate), (Ty.L, b.tid)],
                    ty=Ty.L,
                ))

            fast = check.not_none(emit_inline(
                _ll_box_float_freelist_inline,
                b,
                {},
                [
                    (raw, _LL_MTYPES['f64']),
                    (st.tstate, _LL_MTYPES['ptr']),
                    (b.tid, _LL_MTYPES['u64']),
                ],
                arch=st.arch,
                label_prefix=self.cont(),
            ))
            fast_blk = check.not_none(b.cur_block).label
            done, slow = self.cont(), self.cont(cold=True)
            b.jnz_nonnull(fast, done, slow)
            b.block(slow, cold=True)
            slow_obj = check.not_none(b.call(self.helper('PyFloat_FromDouble'), [(Ty.D, raw)], ty=Ty.L))
            ok = self.cont(cold=True)
            b.jnz_nonnull(slow_obj, ok, self.oom())
            b.block(ok, cold=True)
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast), (ok, slow_obj))))
            return out

        else:
            obj = b.call(self.helper('PyFloat_FromDouble'), [(Ty.D, raw)], ty=Ty.L)

        obj = check.not_none(obj)
        ok = self.cont(cold=cold)
        b.jnz_nonnull(obj, ok, self.oom())
        b.block(ok, cold=cold)
        return obj

    def box_int_sr(self, raw: MirValue) -> MirValue:
        """Box a machine int into an owned `PyStackRef`, fast-pathing CPython's immortal small ints & ints freelist."""

        st = self.st
        b = st.b
        if isinstance(raw, MirConst) and SMALL_INT_LO <= raw.value < SMALL_INT_HI:
            return b.sr_pinned(_OBJ.small_int_addr(raw.value), immortal=True)

        cold = bool(b.cur_block and b.cur_block.cold)
        fast, non_small, done = self.cont(cold=cold), self.cont(cold=True), self.cont(cold=cold)
        b.jnz(b.cmp('cultl', b.sub(raw, SMALL_INT_LO), SMALL_INT_COUNT, ty=Ty.W), fast, non_small)
        b.block(fast, cold=cold)
        addr = b.add(SMALL_INT_ZERO, b.mul(raw, SMALL_INT_STRIDE))
        r_fast = b.or_(addr, _OBJ.stackref_tag_refcnt)
        b.jmp(done)
        b.block(non_small, cold=True)

        if self.can_resolve_helper('ll_box_int_nonsmall'):
            r_slow = check.not_none(b.call(
                self.helper('ll_box_int_nonsmall'),
                [(Ty.L, raw), (Ty.L, st.tstate), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
            b.jmp(done)
            b.block(done, cold=cold)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast, r_fast), (non_small, r_slow))))
            return out

        if not cold:
            fl_obj = check.not_none(emit_inline(
                _ll_box_int_freelist_inline,
                b,
                {},
                [
                    (raw, _LL_MTYPES['i64']),
                    (st.tstate, _LL_MTYPES['ptr']),
                    (b.tid, _LL_MTYPES['u64']),
                ],
                arch=st.arch,
                label_prefix=self.cont(cold=True),
            ))
            fl_sr = b.sr_steal(fl_obj)
            fl_blk = check.not_none(b.cur_block).label
            slow_c = self.cont(cold=True)
            b.jnz_nonnull(fl_obj, done, slow_c)
            b.block(slow_c, cold=True)
            obj = check.not_none(b.call(self.helper('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L))
            ok = self.cont(cold=True)
            b.jnz_nonnull(obj, ok, self.oom())
            b.block(ok, cold=True)
            r_slow = b.sr_steal(obj)
            b.jmp(done)
            b.block(done, cold=cold)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast, r_fast), (fl_blk, fl_sr), (ok, r_slow))))
            return out

        obj = check.not_none(b.call(self.helper('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L))
        ok = self.cont(cold=True)
        b.jnz_nonnull(obj, ok, self.oom())
        b.block(ok, cold=True)
        r_slow = b.sr_steal(obj)
        b.jmp(done)
        b.block(done, cold=cold)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast, r_fast), (ok, r_slow))))
        return out

    def materialize_virtual(
            self,
            v: VirtualTuple | VirtualList | VirtualDict | VirtualEmptyDict | VirtualBoundMethod | VirtualRecord,
    ) -> MirValue:
        return virtuals.materialize_virtual(self, v)

    def materialize_viter_slots(
            self,
            state: FrameState,
            *,
            limit: int | None = None,
            sliced_only: bool = False,
    ) -> None:
        virtuals.materialize_viter_slots(self, state, limit=limit, sliced_only=sliced_only)

    def store_viter_slot(self, slot: int, entry: StackEntry, form: MirValue) -> None:
        b = self.st.b
        if isinstance(entry.value, VirtualSeqIter) and entry.value.sliced:
            cold = bool(b.cur_block and b.cur_block.cold)
            do_st, done_st = self.cont(cold=cold), self.cont(cold=cold)
            idx = b.load(self.st.viter.idx[entry.value], ty=Ty.L)
            b.jnz(b.cmp('cnel', idx, -2, ty=Ty.W), do_st, done_st)
            b.block(do_st, cold=cold)
            b.store(form, self.slot(slot), ty=Ty.L)
            b.jmp(done_st)
            b.block(done_st, cold=cold)
        else:
            b.store(form, self.slot(slot), ty=Ty.L)

    def frame_form(self, entry: StackEntry, objects: ta.Mapping[int, MirValue] | None = None) -> MirValue:
        """
        A stack entry as its frame slot holds it: an owned reference as it is, a borrowed one tagged. `objects`: the
        references pending locals have just been given, for an entry that is a borrow of one.
        """

        b = self.st.b
        v = entry.value
        if entry.local is not None:
            return b.sr_borrow(check.not_none(objects)[entry.local])

        if is_virtual_value(v):
            return self.materialize_virtual(v)

        if is_virtual_ref_iter(v):
            return self.val(v.args[0])

        if isinstance(v, (VirtualRangeIter, VirtualTupleIter)):
            return self.const(None)

        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            return b.sr_steal(self.box(self.val(v), v.rep))

        if v.rep is Rep.BOOL:
            return self.bool_ref(self.val(v))

        if entry.dup:
            return b.sr_dup(self.val(v))

        if entry.owned or isinstance(v, (Const, Null, BoxBool)):
            return self.val(v)

        return b.sr_borrow(self.val(v))

    def materialize_local(
            self,
            index: int,
            raw: MirValue,
            rep: Rep,
            live: MirValue | None = None,
            *,
            load_result: bool = True,
    ) -> MirValue | None:
        st = self.st
        b = st.b
        addr = self.slot(index)
        if live is not None:
            cold = bool(b.cur_block and b.cur_block.cold)
            is_live, done = self.cont(cold=cold), self.cont(cold=cold)
            b.jnz(live, is_live, done)
            b.block(is_live, cold=cold)
            if rep is Rep.INT:
                b.call(
                    self.helper('ll_local_int'),
                    [(Ty.L, addr), (Ty.L, raw), (Ty.L, st.tstate), (Ty.L, b.tid)],
                    ty=None,
                )
            else:
                b.call(
                    self.helper('ll_local_float'),
                    [(Ty.L, addr), (Ty.D, raw), (Ty.L, st.tstate), (Ty.L, b.tid)],
                    ty=None,
                )

            b.jmp(done)
            b.block(done, cold=cold)

        elif rep is Rep.INT:
            b.call(
                self.helper('ll_local_int'),
                [(Ty.L, addr), (Ty.L, raw), (Ty.L, st.tstate), (Ty.L, b.tid)],
                ty=None,
            )

        else:
            b.call(
                self.helper('ll_local_float'),
                [(Ty.L, addr), (Ty.D, raw), (Ty.L, st.tstate), (Ty.L, b.tid)],
                ty=None,
            )

        return b.load(addr, ty=Ty.L) if load_result else None

    def materialize_vr(
            self,
            index: int,
            vr: VirtualRecord | VirtualTuple | VirtualList | VirtualDict,
            live: MirValue | None = None,
    ) -> MirValue:
        st = self.st
        b = st.b
        addr = self.slot(index)
        if live is not None:
            cold = bool(b.cur_block and b.cur_block.cold)
            is_live, done = self.cont(cold=cold), self.cont(cold=cold)
            b.jnz(live, is_live, done)
            b.block(is_live, cold=cold)
            saved_vc = st.virt_cache
            st.virt_cache = None
            try:
                ref = self.materialize_virtual(vr)
            finally:
                st.virt_cache = saved_vc
            old = b.load(addr, ty=Ty.L)
            b.store(ref, addr, ty=Ty.L)
            b.sr_xclose(old)
            b.jmp(done)
            b.block(done, cold=cold)
            return b.load(addr, ty=Ty.L)

        ref = self.materialize_virtual(vr)
        old = b.load(addr, ty=Ty.L)
        b.store(ref, addr, ty=Ty.L)
        b.sr_xclose(old)
        return ref

    def flush(self, state: FrameState) -> dict[int, MirValue]:
        """Every local pending in `state` gets its object: local index -> the reference its slot now holds."""

        live = dict(state.live)
        borrowed = {e.local for e in state.stack if e.local is not None}
        out: dict[int, MirValue] = {}
        for index, v in state.pending:
            need = index in borrowed
            if is_virtual_composite(v):
                ref = self.materialize_vr(
                    index,
                    v,
                    self.val(live[index]) if index in live else None,
                )
                if need:
                    out[index] = ref
                continue

            res = self.materialize_local(
                index,
                self.val(v),
                check.not_none(v.rep),
                self.val(live[index]) if index in live else None,
                load_result=need,
            )
            if need:
                out[index] = check.not_none(res)

        return out

    def sync(
            self,
            state: FrameState,
            objects: ta.Mapping[int, MirValue] | None = None,
            *,
            made_out: CallOutMade | None = None,
            close_limit: int | None = None,
    ) -> None:
        """Bring the frame's operand stack up to `state`, and the stack pointer."""

        st = self.st
        limit = len(state.stack) if close_limit is None else close_limit
        for depth, entry in enumerate(state.stack):
            slot = st.nlp + depth
            if st.held.get(slot) == entry:
                continue

            form = self.frame_form(entry, objects)
            self.store_viter_slot(slot, entry, form)
            st.held[slot] = entry
            if made_out is not None and depth < limit and is_made_stack_entry(entry):
                made_out.append((slot, entry, form))

        self.set_frame_sp(len(state.stack))

    def order_frame(self, state: FrameState) -> list[MirValue]:
        st = self.st
        b = st.b
        st.virt_cache = {}
        try:
            objects = self.flush(state)
            made: list[MirValue] = []
            for depth, entry in enumerate(state.stack):
                slot = st.nlp + depth
                if st.held.get(slot) == entry:
                    continue

                form = self.frame_form(entry, objects)
                b.store(form, self.slot(slot), ty=Ty.L)
                if is_made_stack_entry(entry):
                    made.append(form)
        finally:
            st.virt_cache = None

        self.set_frame_sp(len(state.stack))
        return made

    def close_owned_vrs(self, state: FrameState) -> None:
        b = self.st.b
        seen: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(self.val(a))

        for e in state.stack:
            v = e.value
            if e.owned and not e.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(self.val(a))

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
        b = self.st.b
        base = len(state.stack) - n_in
        next_off = self.next_offset_of(instr.offset)
        self.emit_unlock_all_array_locks()
        self.materialize_viter_slots(state, limit=base)

        seen: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(self.val(a))

        for entry in state.stack[:base]:
            v = entry.value
            if entry.owned and not entry.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(self.val(a))

        if not taken:
            drop_ids = {id(d) for d in state.drops}
            for entry in state.stack[base:]:
                v = entry.value
                if isinstance(v, VirtualBoundMethod):
                    if id(v.args[0]) not in drop_ids:
                        b.sr_xclose(self.val(v.args[0]))
                    if v.obj_owned and id(v.args[1]) not in drop_ids:
                        b.sr_xclose(self.val(v.args[1]))

                elif isinstance(v, VirtualRecord) and entry.owned and not entry.dup and v.owned_mask:
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            b.sr_xclose(self.val(a))

                elif (
                    entry.owned and
                    not entry.dup and
                    v.rep is Rep.REF and
                    type(v) not in NO_RELEASE_STATIC_OPS
                ):
                    b.sr_xclose(self.val(v))

        if not drops_closed:
            for v in state.drops:
                b.sr_xclose(self.val(v))

        if not generic_done:
            for j, form in enumerate(res_forms):
                b.store(form, self.stack_slot(base + j), ty=Ty.L)
            self.set_frame_sp(base + len(res_forms))

        b.set_instr_ptr(next_off)
        b.ret(DEOPT_SENTINEL)

    def emit_leave_after_call(
            self,
            instr: DecodedInstr,
            state: FrameState,
            n_in: int,
            res_obj: MirValue,
            *,
            taken: bool = False,
    ) -> None:
        self.emit_leave_after_op(instr, state, n_in, (self.st.b.sr_steal(res_obj),), taken=taken)

    #
    # Deopt queueing, guards, miss recording, and exception landing pads

    @staticmethod
    def top_leave_body_key(
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: RefillSpec | None,
    ) -> ta.Any:
        return (
            tuple((e.value.number, e.owned, e.local, e.dup) for e in state.stack),
            tuple((idx, v.number) for idx, v in state.pending),
            tuple((idx, v.number) for idx, v in state.live),
            tuple(v.number for v in state.drops),
            tuple(sorted((slot, e.value.number, e.owned, e.local, e.dup) for slot, e in held.items())),
            refill,
        )

    def leave(
            self,
            state: FrameState,
            refill: RefillSpec | None = None,
            miss_targets: tuple[MissTarget, ...] = (),
    ) -> str:
        """The label of the block that hands the frame to the interpreter at `state`."""

        st = self.st
        miss_sig = (
            tuple(
                (
                    mt.helper_name,
                    mt.word_addr,
                    mt.obj_val.name if isinstance(mt.obj_val, Temp) else check.isinstance(mt.obj_val, MirConst).value,
                    mt.extra_word,
                    mt.is_sr,
                )
                for mt in miss_targets
            )
            if miss_targets else ()
        )
        if (callee := state.callee) is not None:
            chain = callee.chain()
            outermost = chain[0]
            base = len(state.stack) - outermost.window
            held = {
                slot: entry
                for slot, entry in st.held.items()
                if (
                    slot - st.nlp < base and
                    state.stack[slot - st.nlp] == entry
                )
            }
            held_sig = tuple(sorted((slot, e.value.number, e.owned, e.local, e.dup) for slot, e in held.items()))
            if not callee.done:
                key: ta.Any = (
                    'ru',
                    outermost.resumed.number,
                    outermost.window,
                    outermost.quiet,
                    id(outermost.func),
                    0 if outermost.quiet else id(callee.func),
                    0 if outermost.quiet else callee.instr.offset,
                    state.instr.offset,
                    tuple((e.value.number, e.owned, e.local, e.dup) for e in state.stack),
                    tuple((idx, v.number) for idx, v in state.pending),
                    tuple((idx, v.number) for idx, v in state.live),
                    tuple(v.number for v in state.drops),
                    held_sig,
                    refill,
                    miss_sig,
                )
            else:
                chain_sig = tuple(
                    (
                        id(cf.func),
                        cf.instr.offset,
                        cf.instr.resume_offset,
                        tuple(v.number if v is not None else -1 for v in cf.locals),
                        tuple((e.value.number, e.owned, e.local, e.dup) for e in cf.stack),
                        cf.next_offset,
                        cf.push_null,
                        cf.discard_result,
                        cf.ctor_inst.number if cf.ctor_inst is not None else -1,
                    )
                    for cf in chain
                )
                key = (
                    'rd',
                    outermost.resumed.number,
                    outermost.window,
                    outermost.quiet,
                    state.instr.offset,
                    tuple((e.value.number, e.owned, e.local, e.dup) for e in state.stack),
                    tuple((idx, v.number) for idx, v in state.pending),
                    tuple((idx, v.number) for idx, v in state.live),
                    tuple(v.number for v in state.drops),
                    held_sig,
                    refill,
                    chain_sig,
                    miss_sig,
                )
        else:
            held = {
                slot: entry
                for slot, entry in st.held.items()
                if (
                    slot - st.nlp < len(state.stack) and
                    state.stack[slot - st.nlp] == entry
                )
            }
            key = ('top', state.instr.resume_offset, self.top_leave_body_key(state, held, refill), miss_sig)

        lbl = st.leave_labels.get(key)
        if lbl is None:
            lbl = st.leave_labels[key] = self.cont(cold=True)
            st.leaving.append(LeavingRecord(lbl, state, held, refill, miss_targets))

        return lbl

    def leave_with_refill(
            self,
            state: FrameState,
            globals_addr: int,
            builtins_addr: int,
            name_addr: int,
            cell: int,
    ) -> str:
        return self.leave(state, RefillSpec(globals_addr, builtins_addr, name_addr, cell))

    def must(self, flag: MirValue, state: FrameState) -> None:
        ok = self.cont()
        self.st.b.jnz(flag, ok, self.leave(state))
        self.st.b.block(ok)

    def _miss_targets(
            self,
            state: FrameState,
            arg: Value,
            obj: MirValue,
    ) -> tuple[MissTarget, ...]:
        if self.inputs.force_leave is not None:
            return ()

        st = self.st
        pin_store: ProfileStore | None = None
        if state.callee is not None:
            cf = state.callee
            target_code = cf.func.__code__
            callee_stores = self.inputs.callee_stores
            store = callee_stores.get(target_code) if callee_stores is not None else None
            if store is None:
                return ()
            pin_store = store
            instr = cf.instr
            stack = cf.stack
        else:
            store = self.inputs.miss_store
            if store is None:
                return ()
            target_code = self.inputs.code
            instr = state.instr
            stack = state.stack

        def _slot_addr(pname: str, off: int, count: int) -> int:
            if pin_store is not None:
                # Read-only lookup on a spliced callee's existing `miss_store` slot.
                addr, cur_count = store.address_and_count(pname, off)
                return addr if addr != 0 and cur_count >= count else 0
            return store.words(pname, off, count)

        opname = instr.opinfo.name
        out: tuple[MissTarget, ...] = ()
        if opname in _RECEIVER_MISS_OPS:
            if stack and stack[-1].value is arg:
                addr = _slot_addr('receivers', instr.offset, 6)
                if addr != 0:
                    out = (MissTarget('ll_profile_owner', addr, obj),)

        elif opname in ('CALL', 'CALL_KW'):
            window = instr.oparg + (3 if opname == 'CALL_KW' else 2)
            if len(stack) >= window:
                callee_val = stack[len(stack) - window].value
                rec_obj: MirValue | None = None
                rec_is_sr = False
                if callee_val is arg:
                    rec_obj = obj
                elif isinstance(arg, LoadField) and arg.args and arg.args[0] is callee_val and callee_val in st.t:
                    if st.use_deopt_vm:
                        rec_obj = self.val(callee_val)
                        rec_is_sr = True
                    else:
                        rec_obj = self.obj(callee_val)

                if rec_obj is not None:
                    addr = _slot_addr('callees', instr.offset, 7)
                    if addr != 0:
                        has_nested = any(isinstance(nc, types.CodeType) for nc in target_code.co_consts)
                        caller_code_addr = id(target_code) if has_nested else 0
                        out = (MissTarget('ll_profile_callee_ex', addr, rec_obj, caller_code_addr, rec_is_sr),)

        else:
            arity = _OPERAND_MISS_ARITY.get(opname)
            if arity is not None and len(stack) >= arity:
                base = len(stack) - arity
                slots = [slot for slot in range(arity) if stack[base + slot].value is arg]
                if slots:
                    addr = _slot_addr('operand_types', instr.offset, arity)
                    if addr != 0:
                        out = tuple(
                            MissTarget('ll_profile_seen_operand', addr + slot * 8, obj)
                            for slot in slots
                        )

        if out and pin_store is not None and id(pin_store) not in st.pinned_callee_stores:
            st.pinned_callee_stores.add(id(pin_store))
            self.inputs.graph.pins.append(pin_store)

        return out

    def miss_leave(self, state: FrameState, arg: Value, obj: MirValue, miss: str) -> str:
        targets = self._miss_targets(state, arg, obj)
        if not targets:
            return miss

        if self.st.use_deopt_vm:
            return self.leave(state, miss_targets=targets)

        lbl = self.cont(cold=True)
        self.st.miss_tramps.append(MissTramp(lbl, targets, miss))
        return lbl

    def must_recording(self, flag: MirValue, arg: Value, obj: MirValue, state: FrameState) -> None:
        ok = self.cont()
        miss = self.miss_leave(state, arg, obj, self.leave(state))
        self.st.b.jnz(flag, ok, miss)
        self.st.b.block(ok)

    def guard_type(self, obj: MirValue, type_addr: int, miss: str) -> None:
        b = self.st.b
        ok = self.cont()
        tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp, type_addr, ty=Ty.W), ok, miss)
        b.block(ok)

    def present(self, op: UnboxInt | UnboxFloat, miss: str) -> None:
        if op.maybe_null:
            b = self.st.b
            there = self.cont()
            b.jnz(b.sr_is_null(self.val(op.args[0])), miss, there)
            b.block(there)

    def unbox_int(self, op: UnboxInt) -> MirValue:
        b = self.st.b
        state = check.not_none(op.state)
        miss = self.leave(state)
        self.present(op, miss)
        obj = self.obj(op.args[0])
        rec_miss = self.miss_leave(state, op.args[0], obj, miss)
        self.guard_type(obj, _LONG['int_type_addr'], rec_miss)
        tag = b.load(b.add(obj, _LONG['tag_offset']), ty=Ty.L)
        compact, wide, two_digit, done = self.cont(), self.cont(cold=True), self.cont(cold=True), self.cont()
        b.jnz(b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), compact, wide)
        b.block(compact)
        # (1 - (lv_tag & sign mask)) * ob_digit[0]: the digit a 30-bit value loaded zero-extended
        digit = b.load_u32(b.add(obj, _LONG['digit_offset']))
        sign = b.sub(1, b.and_(tag, _LONG['sign_mask']))
        val1 = b.mul(sign, digit)
        b.jmp(done)
        b.block(wide, cold=True)
        # Inline 2-digit PyLong unbox (`|x| < 2**59`, e.g. 32-bit bitwise/crypto words) without helper call.
        three_digit_limit = (_LONG['both_compact_limit'] >> 1) * 3
        b.jnz(b.cmp('cultl', tag, three_digit_limit, ty=Ty.W), two_digit, rec_miss)
        b.block(two_digit, cold=True)
        d0 = b.load_u32(b.add(obj, _LONG['digit_offset']))
        d1 = b.load_u32(b.add(obj, _LONG['digit_offset'] + 4))
        mag = b.or_(b.shl(d1, 30, ty=Ty.L), d0)
        sign2 = b.sub(1, b.and_(tag, _LONG['sign_mask']))
        val2 = b.mul(sign2, mag)
        b.jnz(
            b.cmp('ceql', b.sar(b.shl(val2, 4, ty=Ty.L), 4, ty=Ty.L), val2, ty=Ty.W),
            done,
            rec_miss,
        )
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((compact, val1), (two_digit, val2))))
        return out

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
        st = self.st
        if st.fl_state is not None:
            tramp = self.cont(cold=True)
            st.fl_err_tramps.append(FlErrTramp(tramp, instr, state))
            return tramp

        if (ac := st.active_callee) is not None:
            if ac.raised_label is None:
                ac.raised_label = self.cont(cold=True)
            return ac.raised_label

        h = instr.handler
        if h is None:
            base_lbl = ERROR_LABEL if traceback else ERROR_RAW_LABEL
            lo_lvl = 0
        else:
            depth = len(state.stack) - taken
            restored = restored and h.lasti
            key = (h.target, h.level, depth, instr.offset if h.lasti and not restored else -1, traceback, restored)
            pad_lbl = st.pads.get(key)
            if pad_lbl is None:
                pad_lbl = st.pads[key] = self.cont(cold=True)
                st.pad_specs.append(PadSpec(pad_lbl, h, depth, instr.offset, traceback, restored))

            base_lbl = pad_lbl
            lo_lvl = h.level

        base = len(state.stack) - taken
        hi = max(lo_lvl, base)
        vtis = tuple(e.value for e in state.stack[lo_lvl:hi] if isinstance(e.value, VirtualTupleIter))
        owned_vrs: list[VirtualRecord] = []
        if not vrs_closed:
            seen_vr: set[int] = set()
            for _, v in state.pending:
                if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                    seen_vr.add(id(v))
                    owned_vrs.append(v)

            for e in state.stack[:base]:
                v = e.value
                if e.owned and not e.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                    seen_vr.add(id(v))
                    owned_vrs.append(v)

        drops = () if drops_closed else state.drops
        if vtis or owned_vrs or drops:
            tramp = self.cont(cold=True)
            st.vti_err_tramps.append(VtiErrTramp(tramp, vtis, tuple(owned_vrs), drops, base_lbl))
            return tramp

        return base_lbl

    def emit_pad(self, pad: PadSpec) -> None:
        st = self.st
        b = st.b
        h = pad.handler
        b.heading('hir (handler)', here=False)
        b.block(pad.label, cold=True)
        self.emit_unlock_all_array_locks()
        if pad.traceback:
            self.traceback_here()

        exc = check.not_none(b.call(
            self.helper('PyErr_GetRaisedException'),
            [(Ty.L, st.tstate)],
            ty=Ty.L,
        ))
        above = pad.depth - h.level
        if above > 0:
            b.call(
                self.helper('ll_close_slots'),
                [(Ty.L, self.slot(st.nlp + h.level)), (Ty.L, MirConst(above))],
                ty=None,
            )

        slot = h.level
        if h.lasti and pad.restored:
            ip = b.load(b.add(st.frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
            index = b.div(b.sub(ip, b.bytecode), _OBJ.codeunit_size)
            b.store(
                b.add(b.mul(index, _OBJ.stackref_int_scale), _OBJ.stackref_int_tag),
                self.slot(st.nlp + slot),
                ty=Ty.L,
            )
            slot += 1

        elif h.lasti:
            b.store(MirConst(_OBJ.tag_int(pad.offset // _OBJ.codeunit_size)), self.slot(st.nlp + slot), ty=Ty.L)
            slot += 1

        b.store(b.sr_steal(exc), self.slot(st.nlp + slot), ty=Ty.L)
        self.set_frame_sp(slot + 1)
        b.jmp(f'bb{h.target}')

    #
    # Home allocations

    def alloc_viter_and_phi_homes(self, order: list[Block]) -> None:
        st = self.st
        b = st.b
        vi = st.viter
        for block in order:
            for phi in block.phis:
                st.homes[phi] = b.alloc8(8)

            for op in block.ops:
                if isinstance(op, (VirtualSeqIter, VirtualTupleIter, VirtualEnumIter)):
                    vi.idx[op] = b.alloc8(8)
                    if isinstance(op, VirtualSeqIter) and op.sliced:
                        vi.end[op] = b.alloc8(8)
                    if isinstance(op, VirtualSeqIter) and op.unboxed_int and vi.range_idx_home is None:
                        vi.range_idx_home = b.alloc8(8)
                    if isinstance(op, VirtualEnumIter) and vi.enum_idx_home is None:
                        vi.enum_idx_home = b.alloc8(8)

                elif isinstance(op, VirtualRangeIter):
                    vi.range_cur[op] = b.alloc8(8)
                    vi.range_rem[op] = b.alloc8(8)
                    if not isinstance(op.args[2], ConstInt):
                        vi.range_step[op] = b.alloc8(8)
                    if vi.range_idx_home is None:
                        vi.range_idx_home = b.alloc8(8)

                elif isinstance(op, VirtualDictIter):
                    vi.dict_pos[op] = b.alloc8(8)
                    vi.dict_used[op] = b.alloc8(8)
                    vi.dict_rem[op] = b.alloc8(8)
                    if op.mode == 2 and vi.dict_val_home is None:
                        vi.dict_val_home = b.alloc8(8)

                elif isinstance(op, VirtualSetIter):
                    vi.set_pos[op] = b.alloc8(8)
                    vi.set_used[op] = b.alloc8(8)
                    vi.set_rem[op] = b.alloc8(8)

    def alloc_scratch_and_callee_homes(self, order: list[Block]) -> None:
        st = self.st
        b = st.b
        if any(
            (
                isinstance(op, LoadField) and
                (
                    op.has_default or
                    bool(op.cold_attr) or
                    (op.managed_dict and op.valid_offset > 0 and bool(op.attr))
                )
            ) or
            (isinstance(op, Leaf) and op.instr.opinfo.name == 'GET_AWAITABLE') or
            isinstance(op, ReadGlobal) or
            op.MEETS
            for block in order
            for op in block.ops
        ):
            st.default_home = b.alloc8(8)

        if any(op.MEETS_W for block in order for op in block.ops):
            st.default_home_w = b.alloc8(4)

        words = max((op.SCRATCH for block in order for op in block.ops), default=0)
        vti_words = max(
            (
                len(op.specs) * 3 if isinstance(op, ArrayCacheLoad) else
                1 if isinstance(op, VirtualSeqIter) else
                len(op.args)
                for block in order
                for op in block.ops
                if (
                    isinstance(op, (VirtualTupleIter, ArrayCacheLoad)) or
                    (isinstance(op, VirtualSeqIter) and op.unboxed_int) or
                    (isinstance(op, (StrConcat, BytesConcat)) and len(op.args) > 3)
                )
            ),
            default=0,
        )
        words = max(words, vti_words)
        if words:
            st.scratch = b.alloc8(8 * words)

        callees = [
            state.callee
            for block in order
            for state in (
                *(op.state for op in block.ops),
                block.term.state if isinstance(block.term, (Leave, ForIter)) else None,
            )
            if state is not None and state.callee is not None
        ]
        if any(isinstance(block.term, ForIter) and block.term.state.callee is not None for block in order):
            st.iter_home = b.alloc8(8)
            st.iter_idx_home = b.alloc8(8)

        if (
            st.fl_state is None and
            not st.use_deopt_vm and
            any(
                (op.state is not None and op.state.callee is None)
                for block in order
                for op in block.ops
            )
        ):
            st.leave_off_home = b.alloc8(8)

        if callees and st.fl_state is None:
            chains = [c.chain() for c in callees]

            def _virt_extra(vs: ta.Iterable[Value | None]) -> int:
                return sum(
                    len(v.args) for v in vs
                    if isinstance(v, VirtualTuple) and 1 <= len(v.args) <= 2
                )

            max_slots = max(
                *(
                    len(cf.locals) + len(cf.stack) +
                    _virt_extra(cf.locals) + _virt_extra(e.value for e in cf.stack)
                    for chain in chains
                    for cf in chain
                ),
                *(2 * len(chain) for chain in chains),
            )
            st.callee_home = b.alloc8(8 * max_slots)
            st.resumed_home = b.alloc8(8)
            b.store(MirConst(0), st.resumed_home, ty=Ty.L)

    def call_out_side_top(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
    ) -> list[MirValue]:
        st = self.st
        b = st.b
        st.virt_cache = {}
        try:
            objects = self.flush(state)
            made: list[MirValue] = []
            base = len(state.stack) - (take or pop)
            for depth, entry in enumerate(state.stack[:base]):
                slot = st.nlp + depth
                if st.held.get(slot) == entry:
                    continue

                form = self.frame_form(entry, objects)
                b.store(form, self.slot(slot), ty=Ty.L)
                if is_made_stack_entry(entry):
                    made.append(form)

            if take:
                for depth in range(base, len(state.stack)):
                    entry = state.stack[depth]
                    slot = st.nlp + depth
                    if st.held.get(slot) != entry:
                        b.store(self.frame_form(entry, objects), self.slot(slot), ty=Ty.L)

                self.set_frame_sp(len(state.stack))
            else:
                self.set_frame_sp(base)
        finally:
            st.virt_cache = None

        b.set_instr_ptr(instr.offset)
        return made
