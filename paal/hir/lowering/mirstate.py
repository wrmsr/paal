"""
Layer-1 lowering capability: `MirEmitter` interface and `MirState` implementation.

Owns the `FrameFunctionBuilder`, SSA value table, label/continuation generator, per-function scratch/phi/viter homes,
and read-only compilation metadata (`graph`, `code`, `arch`, `fast`, `relocating`, `direct_entries`, `fl_state`).
Holds zero references to higher lowering capabilities.
"""
import abc
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ...cpy.builder import FrameFunctionBuilder
from ...cpy.layout import object_layout
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...targets import get_native_target
from ...utils import check
from ...utils.abstract import Abstract
from ..ir.graphs import Block
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import BytesConcat
from ..ir.ops import ConstInt
from ..ir.ops import Leaf
from ..ir.ops import LoadField
from ..ir.ops import ReadGlobal
from ..ir.ops import StrConcat
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.values import Phi
from ..ir.values import Value
from .inputs import LowerOptions
from .inputs import LowerTarget
from .inputs import LowerVariant
from .lowerrecords import FramelessState
from .lowerrecords import ResumedLiveness
from .lowerrecords import VirtualIterHomes


if ta.TYPE_CHECKING:
    from .resuming import ActiveCallee


##


_OBJ = object_layout()
_LL = _rt.get_ll_layout()

# The two bools, by address: a flag is made the one or the other by arithmetic.
_PY_TRUE_ADDR = id(True)
_PY_FALSE_ADDR = id(False)


class MirEmitter(Abstract):
    """Leaf MIR building surface: `FrameFunctionBuilder`, SSA values, labels, homes, and compile metadata."""

    @property
    @abc.abstractmethod
    def b(self) -> FrameFunctionBuilder:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def graph(self) -> Graph:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def code(self) -> types.CodeType:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def arch(self) -> str:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def fast(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def relocating(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def direct_entries(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def is_compact(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def is_small(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def inline_fast(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def force_leave(self) -> int | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def force_side(self) -> int | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def is_forced(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def tstate(self) -> MirValue:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def tid(self) -> MirValue:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def frame(self) -> MirValue:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def caller_frame(self) -> MirValue:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def nlp(self) -> int:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def names(self) -> tuple[str, ...]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def fl_state(self) -> FramelessState | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def viter(self) -> VirtualIterHomes:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def resumed_liveness(self) -> ResumedLiveness:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def active_callee(self) -> ActiveCallee | None:
        raise NotImplementedError

    @active_callee.setter
    @abc.abstractmethod
    def active_callee(self, value: ActiveCallee | None) -> None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def entry_breaker(self) -> MirValue:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def trips(self) -> Temp:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def send_home(self) -> Temp:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def thread_code_state(self) -> MirValue:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def scratch(self) -> Temp:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def meet(self) -> Temp:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def meet_w(self) -> Temp:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def callee_home(self) -> Temp | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def resumed_home(self) -> Temp | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def iter_home(self) -> Temp | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def iter_idx_home(self) -> Temp | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def homes(self) -> dict[Phi, Temp]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def handler_entries(self) -> dict[int, Block]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def first_at(self) -> dict[int, DecodedInstr]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def leaves(self) -> int:
        raise NotImplementedError

    @leaves.setter
    @abc.abstractmethod
    def leaves(self, value: int) -> None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def sides(self) -> int:
        raise NotImplementedError

    @sides.setter
    @abc.abstractmethod
    def sides(self, value: int) -> None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def forced_leave(self) -> bool:
        raise NotImplementedError

    @forced_leave.setter
    @abc.abstractmethod
    def forced_leave(self, value: bool) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def val(self, v: Value) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def has_val(self, v: Value) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def set_val(self, v: Value, mv: MirValue) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def obj(self, v: Value) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def bool_ref(self, flag: MirValue) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def label(self, block: Block) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def cont(self, *, cold: bool = False) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def note(self, instr: DecodedInstr) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def next_offset_of(self, offset: int) -> int:
        raise NotImplementedError

    @abc.abstractmethod
    def ret_deopt_label(self) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def oom(self) -> str:
        raise NotImplementedError


class MirState(MirEmitter):
    """Concrete Layer-1 MIR state owning the `FrameFunctionBuilder`, SSA value map, and per-function homes."""

    def __init__(
            self,
            target: LowerTarget,
            options: LowerOptions,
            variant: LowerVariant,
            b: FrameFunctionBuilder,
            *,
            fl_state: FramelessState | None,
            coro_order: list[Block] | None,
    ) -> None:
        super().__init__()

        graph = target.graph
        self._b = b
        self._graph = graph
        self._code = target.code
        self._notes = options.notes
        self._header = options.header
        self._arch: str = options.arch if options.arch is not None else get_native_target().arch
        self._fast = options.fast
        self._relocating = options.relocating
        self._direct_entries = options.direct_entries
        self._force_leave = variant.force_leave
        self._force_side = variant.force_side
        self._names: tuple[str, ...] = target.code.co_names
        self._nlp: int = graph.nlocalsplus
        self._frame: MirValue = b.frame
        self._tstate: MirValue = b.tstate
        self._fl_state: FramelessState | None = fl_state
        self._resumed_liveness = ResumedLiveness(graph)

        self._next_off: dict[int, int] | None = None
        self.coro_rset: set[Block] | None = set(coro_order) if coro_order is not None else None
        self.coro_phi_owner: dict[Phi, Block] = (
            {phi: blk for blk in coro_order for phi in blk.phis} if coro_order is not None else {}
        )

        self._k: int = 0
        self.entry_ivers: Temp | None = None
        self._trips: Temp | None = None
        self._send_home: Temp | None = None
        self.tcs_home: Temp | None = None
        self.tcs_val: Temp | None = None

        self._first_at = {blk.offset: blk.instrs[0] for blk in graph.decoded.blocks}
        root = graph.entry.term
        self._handler_entries: dict[int, Block] = (
            {r.offset: r.block for r in root.handlers} if isinstance(root, Dispatch) else {}
        )

        self._t: dict[Value, MirValue] = {}
        self._default_home: Temp | None = None
        self._default_home_w: Temp | None = None
        self._scratch: Temp | None = None
        self._callee_home: Temp | None = None
        self._resumed_home: Temp | None = None
        self._iter_home: Temp | None = None
        self._iter_idx_home: Temp | None = None

        self._homes: dict[Phi, Temp] = {}
        self._viter = VirtualIterHomes()
        self._active_callee: ActiveCallee | None = None
        self._ret_deopt_lbl: str | None = None
        self._oom_lbl: str | None = None

        self._leaves: int = 0
        self._sides: int = 0
        self._is_small: bool = False
        self._is_compact: bool = False
        self._forced_leave: bool = False

    # Properties

    @property
    def b(self) -> FrameFunctionBuilder:
        return self._b

    @property
    def graph(self) -> Graph:
        return self._graph

    @property
    def code(self) -> types.CodeType:
        return self._code

    @property
    def header(self) -> str | None:
        return self._header

    @property
    def arch(self) -> str:
        return self._arch

    @property
    def fast(self) -> bool:
        return self._fast

    @property
    def relocating(self) -> bool:
        return self._relocating

    @property
    def direct_entries(self) -> bool:
        return self._direct_entries

    @property
    def is_compact(self) -> bool:
        return self._is_compact

    @property
    def is_small(self) -> bool:
        return self._is_small

    def set_size_flags(self, *, is_small: bool, is_compact: bool) -> None:
        self._is_small = is_small
        self._is_compact = is_compact

    @property
    def inline_fast(self) -> bool:
        return (self._is_compact or self._b.in_loop) and not self._b.cur_cold

    @property
    def force_leave(self) -> int | None:
        return self._force_leave

    @property
    def force_side(self) -> int | None:
        return self._force_side

    @property
    def is_forced(self) -> bool:
        return self._force_leave is not None or self._force_side is not None

    @property
    def tstate(self) -> MirValue:
        return self._tstate

    @property
    def tid(self) -> MirValue:
        return self._b.tid

    @property
    def frame(self) -> MirValue:
        ac = self._active_callee
        return ac.ck_frame if ac is not None else self._frame

    @property
    def caller_frame(self) -> MirValue:
        return self._frame

    @property
    def nlp(self) -> int:
        return self._nlp

    @property
    def names(self) -> tuple[str, ...]:
        if (ac := self._active_callee) is not None:
            return ac.chain[-1].func.__code__.co_names
        return self._names

    @property
    def fl_state(self) -> FramelessState | None:
        return self._fl_state

    @property
    def viter(self) -> VirtualIterHomes:
        return self._viter

    @property
    def resumed_liveness(self) -> ResumedLiveness:
        return self._resumed_liveness

    @property
    def active_callee(self) -> ActiveCallee | None:
        return self._active_callee

    @active_callee.setter
    def active_callee(self, value: ActiveCallee | None) -> None:
        self._active_callee = value

    @property
    def entry_breaker(self) -> MirValue:
        return check.not_none(self.entry_ivers)

    @property
    def trips(self) -> Temp:
        return check.not_none(self._trips)

    def set_trips(self, t: Temp | None) -> None:
        self._trips = t

    @property
    def send_home(self) -> Temp:
        return check.not_none(self._send_home)

    def set_send_home(self, t: Temp | None) -> None:
        self._send_home = t

    @property
    def thread_code_state(self) -> MirValue:
        return check.not_none(self.tcs_val)

    @property
    def scratch(self) -> Temp:
        return check.not_none(self._scratch)

    @property
    def meet(self) -> Temp:
        return check.not_none(self._default_home)

    @property
    def meet_w(self) -> Temp:
        return check.not_none(self._default_home_w)

    @property
    def callee_home(self) -> Temp | None:
        return self._callee_home

    @property
    def resumed_home(self) -> Temp | None:
        return self._resumed_home

    @property
    def iter_home(self) -> Temp | None:
        return self._iter_home

    @property
    def iter_idx_home(self) -> Temp | None:
        return self._iter_idx_home

    @property
    def homes(self) -> dict[Phi, Temp]:
        return self._homes

    @property
    def handler_entries(self) -> dict[int, Block]:
        return self._handler_entries

    @property
    def first_at(self) -> dict[int, DecodedInstr]:
        return self._first_at

    @property
    def leaves(self) -> int:
        return self._leaves

    @leaves.setter
    def leaves(self, value: int) -> None:
        self._leaves = value

    @property
    def sides(self) -> int:
        return self._sides

    @sides.setter
    def sides(self, value: int) -> None:
        self._sides = value

    @property
    def forced_leave(self) -> bool:
        return self._forced_leave

    @forced_leave.setter
    def forced_leave(self, value: bool) -> None:
        self._forced_leave = value

    @property
    def has_ret_deopt(self) -> str | None:
        return self._ret_deopt_lbl

    @property
    def has_oom(self) -> str | None:
        return self._oom_lbl

    # Value / label / helper methods

    def val(self, v: Value) -> MirValue:
        return self._t[v]

    def has_val(self, v: Value) -> bool:
        return v in self._t

    def set_val(self, v: Value, mv: MirValue) -> None:
        self._t[v] = mv

    def obj(self, v: Value) -> MirValue:
        return self._b.sr_as_obj_borrow(self._t[v])

    def bool_ref(self, flag: MirValue) -> MirValue:
        b = self._b
        norm = b.cmp('cnew', flag, 0, ty=Ty.L)
        if self._relocating:
            t_true = b.copy(_PY_TRUE_ADDR | _OBJ.stackref_tag_refcnt)
            t_false = b.copy(_PY_FALSE_ADDR | _OBJ.stackref_tag_refcnt)
            delta = b.sub(t_true, t_false)
            return b.add(t_false, b.mul(norm, delta))
        addr = b.add(_PY_FALSE_ADDR, b.mul(norm, _PY_TRUE_ADDR - _PY_FALSE_ADDR))
        return b.or_(addr, _OBJ.stackref_tag_refcnt)

    def label(self, block: Block) -> str:
        return f'h{block.number}'

    def cont(self, *, cold: bool = False) -> str:
        self._k += 1
        lbl = f'k{self._k}'
        if cold or self._b.cur_cold:
            self._b.mark_cold(lbl)
        return lbl

    def note(self, instr: DecodedInstr) -> None:
        notes = self._notes
        if notes is not None:
            self._b.comment(notes.get(instr.offset, f'{instr.offset} {instr.opinfo.name}'))

    def next_offset_of(self, offset: int) -> int:
        if self._next_off is None:
            ins = self._graph.decoded.instrs
            self._next_off = {ins[i].offset: ins[i + 1].offset for i in range(len(ins) - 1)}
        return self._next_off[offset]

    def ret_deopt_label(self) -> str:
        if self._ret_deopt_lbl is None:
            self._ret_deopt_lbl = self.cont(cold=True)
        return self._ret_deopt_lbl

    def oom(self) -> str:
        if self._oom_lbl is None:
            self._oom_lbl = self.cont(cold=True)
        return self._oom_lbl

    # Entry-prologue home allocation & TCS lookup

    def emit_tcs_lookup(self) -> None:
        if self.tcs_home is None:
            return

        # Resolve `ThreadCodeState *` ONCE in the framed entry block so framed->frameless call sites inside hot loops
        # stay branch-free and call-free (Design A frameless tracking).
        b = self._b
        tcs_fast, tcs_chk, tcs_hit, tcs_slow, tcs_done = (
            self.cont(),
            self.cont(),
            self.cont(),
            self.cont(cold=True),
            self.cont(),
        )
        tlbc_idx = b.load(b.add(self._tstate, _LL['tstate_tlbc_index_offset']), ty=Ty.L, op='loadsw')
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
                self._tstate,
                ty=Ty.W,
            ),
            tcs_hit,
            tcs_slow,
        )
        b.block(tcs_hit)
        b.store(tcs_cand, self.tcs_home, ty=Ty.L)
        b.jmp(tcs_done)
        b.block(tcs_slow, cold=True)
        tcs_s = check.not_none(b.call(b.copy(_LL['tcs_get_slow_addr']), [(Ty.L, self._tstate)], ty=Ty.L))
        b.store(tcs_s, self.tcs_home, ty=Ty.L)
        b.jmp(tcs_done)
        b.block(tcs_done)
        self.tcs_val = b.load(self.tcs_home, ty=Ty.L)

    def alloc_viter_and_phi_homes(self, order: list[Block]) -> None:
        b = self._b
        vi = self._viter
        for block in order:
            for phi in block.phis:
                self._homes[phi] = b.alloc8(8)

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
        b = self._b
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
            self._default_home = b.alloc8(8)

        if any(op.MEETS_W for block in order for op in block.ops):
            self._default_home_w = b.alloc8(4)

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
            self._scratch = b.alloc8(8 * words)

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
            self._iter_home = b.alloc8(8)
            self._iter_idx_home = b.alloc8(8)

        if callees and self._fl_state is None:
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
            self._callee_home = b.alloc8(8 * max_slots)
            self._resumed_home = b.alloc8(8)
            b.store(MirConst(0), self._resumed_home, ty=Ty.L)
