"""
Internal lowering records, layout constants, `ResumedLiveness`, and `FramelessState`.

Pure data containers and read-only analyzers shared across lowering capability implementations with zero upward
collaborator dependencies.
"""
import itertools
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ...bytecode.decoding import HandlerInfo
from ...cpy.builder import FrameFunctionBuilder
from ...cpy.layout import object_layout
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import dataclasses as dc
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.ops import UNBOXED_RET_FLOAT
from ..ir.ops import UNBOXED_RET_INT
from ..ir.ops import UNBOXED_RET_MULTI
from ..ir.ops import UNBOXED_RET_OBJ
from ..ir.ops import LoadLocal
from ..ir.ops import Op
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_int_list_val
from ..ir.ops import unpack_unboxed_sig_full
from ..ir.optraits import VIRTUAL_VALUE_OPS
from ..ir.optraits import is_virtual_composite
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .entrymeta import OOM_MESSAGE  # noqa: F401


##


_OBJ = object_layout()

ZERO_FLOAT = 0.0
ONE_FLOAT = 1.0

HeldSlots: ta.TypeAlias = dict[int, StackEntry]  # frame slot -> the stack entry it is known to hold
CallOutMade: ta.TypeAlias = list[tuple[int, StackEntry, MirValue]]


def is_made_stack_entry(entry: StackEntry) -> bool:
    """Whether `frame_form(entry)` allocates/increfs a fresh owned stackref that must be closed on continuation."""

    return (
        entry.dup or
        type(entry.value) in VIRTUAL_VALUE_OPS or
        is_raw_int_list_val(entry.value) or
        (entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT))
    )


# CPython 3.15 static small ints [-neg_count, pos_count): contiguous immortal PyLongObject array.
SMALL_INT_LO: int = -_OBJ.small_int_neg_count
SMALL_INT_HI: int = _OBJ.small_int_pos_count
SMALL_INT_COUNT: int = SMALL_INT_HI - SMALL_INT_LO
SMALL_INT_ZERO: int = _OBJ.small_int_addr(0)
SMALL_INT_STRIDE: int = _OBJ.small_int_stride

WATCHED_WORD: int = 3 * 8  # where in a global cell the watched word is (GlobalCell.ref)


##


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
    vtis: tuple[VirtualTupleIter | VirtualZipIter, ...] = dc.field() | dc.field_options(repr_fn='short')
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

    idx: dict[VirtualSeqIter | VirtualTupleIter | VirtualEnumIter | VirtualZipIter, Temp] = (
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
    zip_val_homes: list[Temp] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    zip_range: dict[tuple[VirtualZipIter, int], tuple[Temp, Temp, Temp]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    range_idx_home: Temp | None = None
    float_iter_home: Temp | None = None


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
        'unboxed_int_arg_set',
        'unboxed_float_arg_mask',
        'unboxed_float_arg_set',
        'unboxed_ret_kind',
        'unboxed_ret_int',
        'unboxed_ret_float',
        'unboxed_ret_multi',
        'unboxed_out_reps',
        'out_buf',
        'multi_ret_ctors',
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
            info = unpack_unboxed_sig_full(unboxed_sig)
            self.unboxed_arg_mask: int = info.arg_int_mask
            self.unboxed_int_arg_set: frozenset[int] = frozenset(
                i for i in range(self.argcount) if (info.arg_int_mask >> i) & 1
            )
            self.unboxed_float_arg_mask: int = info.arg_float_mask
            self.unboxed_float_arg_set: frozenset[int] = frozenset(
                i for i in range(self.argcount) if (info.arg_float_mask >> i) & 1
            )
            self.unboxed_arg_set: frozenset[int] = self.unboxed_int_arg_set | self.unboxed_float_arg_set
            self.unboxed_ret_kind: int = info.ret_kind
            self.unboxed_ret_int: bool = info.ret_kind == UNBOXED_RET_INT
            self.unboxed_ret_float: bool = info.ret_kind == UNBOXED_RET_FLOAT
            self.unboxed_ret_multi: bool = info.ret_kind == UNBOXED_RET_MULTI
            self.unboxed_out_reps: tuple[Rep, ...] = info.out_reps
            self.out_buf: Temp | None = (
                b.param('out_buf')
                if info.ret_kind in (UNBOXED_RET_FLOAT, UNBOXED_RET_MULTI) else None
            )
        else:
            self.unboxed_arg_mask = 0
            self.unboxed_int_arg_set = frozenset()
            self.unboxed_float_arg_mask = 0
            self.unboxed_float_arg_set = frozenset()
            self.unboxed_arg_set = frozenset()
            self.unboxed_ret_kind = UNBOXED_RET_OBJ
            self.unboxed_ret_int = False
            self.unboxed_ret_float = False
            self.unboxed_ret_multi = False
            self.unboxed_out_reps = ()
            self.out_buf = None

        self.multi_ret_ctors: dict[Op, tuple[Value, ...]] = {}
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
        return isinstance(v, LoadLocal) and v.index in self.unboxed_int_arg_set

    def is_unboxed_float_load(self, v: Value) -> ta.TypeGuard[LoadLocal]:
        return isinstance(v, LoadLocal) and v.index in self.unboxed_float_arg_set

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
