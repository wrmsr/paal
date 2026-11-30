"""
Frameless register-passing compiled-to-compiled direct entries (`fast_frameless_entry`).

A qualifying optimizing-tier function gets a second entry point in its `CodeMemory`:

    fast_entry(tstate, func, tid, a0, ..., a_{n-1}) -> PyObject* | 2 (DEOPT) | 4 (RESUME) | NULL

On the hot path (normal return):
- Zero `_PyInterpreterFrame` allocation, initialization, linking, unlinking, or teardown.
- Zero `localsplus` zero-fill or `SrXClose` teardown loop: read-only argument locals live directly in
  argument registers as borrowed stackrefs (`a_i | Py_TAG_DEFERRED`), and only locals written by
  `StoreLocal`/`SwapLocal`/`MaterializeLocal` get QBE-promoted `alloc8` slots.
- Zero caller stack flush, zero `ll_local_int`/`ll_local_float` materialization, and zero
  `paal_hir_push_callee`/`paal_hir_leave_callee` when called from a spliced body.

On any cold guard miss, `Raise`, cold `Release` finalizer, `BackEdge` periodic check, or nested
frameless-miss:
- Prologue misses (before any mutation or recursion-depth decrement) return `FRAMELESS_DEOPT` (2),
  telling the caller to take the normal framed `CALL_KNOWN`/`CALL_BOUND` path.
- Body exits push the function's live locals/stack (and any spliced callee chain) onto the per-thread
  `paal_tls_frameless_deopt` stack via `paal_hir_frameless_push_deopt`, close the function's own written
  locals, restore `py_recursion_remaining`, and return `FRAMELESS_RESUME` (4). Intermediate frameless
  callers push their own frame state and propagate `4` until the outermost framed caller flushes its
  frame and invokes `paal_hir_frameless_finish`, which materializes real `_PyInterpreterFrame`s in
  outermost-to-innermost order and finishes execution in `_PyEval_EvalFrameDefault`.
"""
import itertools
import types
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.ops import BoxBool
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallEx
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import Compare
from ..ir.ops import Const
from ..ir.ops import ConstInt
from ..ir.ops import CopyFreeVars
from ..ir.ops import DeleteField
from ..ir.ops import Generic
from ..ir.ops import IsSubclass
from ..ir.ops import Leaf
from ..ir.ops import LoadStack
from ..ir.ops import MakeContainer
from ..ir.ops import MakeGen1
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import StoreField
from ..ir.ops import StoreLocal
from ..ir.ops import SwapLocal
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import WeakrefNew
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.values import Value
from .entries import layout as entry_layout


if ta.TYPE_CHECKING:
    from .mirlowering import Lowerer


##


# Small invalid-pointer sentinels returned by `fast_frameless_entry` so callers distinguish all three
# rare paths (`NULL == 0`, `DEOPT == 2`, `RESUME == 4`) from a valid `PyObject *` in one `u64(res) > 4` check.
FRAMELESS_DEOPT: int = 2
FRAMELESS_RESUME: int = 4
FRAMELESS_THROW_LEAF: int = -2

FRAMELESS_MAX_ARGS: int = 5
FRAMELESS_MAX_BLOCKS: int = 48
FRAMELESS_MAX_MACHINE_BYTES: int = 24576

_CO_OPTIMIZED = 0x0001
_CO_NEWLOCALS = 0x0002
_CO_VARARGS = 0x0004
_CO_VARKEYWORDS = 0x0008
_CO_GEN_FLAGS = 0x0020 | 0x0080 | 0x0100 | 0x0200

_OBJ = object_layout()

_DISALLOWED_OPS: tuple[type[Op], ...] = (
    Generic,
    LoadStack,
    CallEx,
    CallBuiltin,
    CallGetter,
    CallMapCtor,
    DeleteField,
    IsSubclass,
    Leaf,
    Compare,
    MakeContainer,
    MakeGen1,
    VirtualTupleIter,
    WeakrefNew,
)


def is_frameless_op_allowed(
        op: Op,
        *,
        self_code_addr: int = 0,
        self_state_addr: int = 0,
) -> bool:
    """Whether `op` can be lowered directly inside a frameless entry (outside a cold `Raise` exit tail)."""

    if type(op) is Call or isinstance(op, _DISALLOWED_OPS):
        return False
    if isinstance(op, CallC) and not op.pure:
        return False
    if isinstance(op, CallRecord) and not (op.pure and len(op.args) - 2 <= op.SCRATCH):
        return False
    if isinstance(op, StoreField) and not (op.fresh or op.keeps):
        return False
    if isinstance(op, CallKnown):
        total = op.instr.oparg + (1 if op.has_self else 0)
        if not (op.exact and not op.is_generator and op.self_known and 0 <= total <= FRAMELESS_MAX_ARGS):
            return False
        if self_code_addr and op.code_addr != self_code_addr and _rt.state_frameless_status(op.state_addr) != 1:
            return False
    if isinstance(op, CallBound):
        nparams = len(op.args) - 1
        if op.ctor or not (0 <= nparams <= FRAMELESS_MAX_ARGS):
            return False
        if self_state_addr and op.state_addr != self_state_addr and _rt.state_frameless_status(op.state_addr) != 1:
            return False
    return True


def can_frameless(graph: Graph, code: types.CodeType) -> bool:
    """Whether `graph`/`code` can safely emit a frameless register-passing entry alongside its normal entry."""

    if graph.observed:
        return False
    flags = code.co_flags
    if flags & (_CO_GEN_FLAGS | _CO_VARARGS | _CO_VARKEYWORDS):
        return False
    if (flags & (_CO_OPTIMIZED | _CO_NEWLOCALS)) != (_CO_OPTIMIZED | _CO_NEWLOCALS):
        return False
    if code.co_kwonlyargcount != 0 or code.co_cellvars:
        return False
    if not (0 <= code.co_argcount <= FRAMELESS_MAX_ARGS):
        return False
    if code.co_exceptiontable:
        return False
    order = graph.reachable()
    if len(order) > FRAMELESS_MAX_BLOCKS:
        return False
    self_code_addr = id(code)
    self_state_addr = _rt.code_state_addr(code)
    for blk in order:
        term = blk.term
        if isinstance(term, Dispatch):
            if term.resumes:
                return False
        elif isinstance(term, ForIter):
            if (
                    term.state.callee is not None or
                    not term.state.stack or
                    not isinstance(
                        term.state.stack[-1].value,
                        (VirtualSeqIter, VirtualEnumIter, VirtualRangeIter),
                    )
            ):
                return False
        elif not isinstance(term, (Jump, Branch, Return, Leave, Raise)):
            return False

        states: list[FrameState] = []
        bailed_raise = False
        for op in blk.ops:
            if not is_frameless_op_allowed(op, self_code_addr=self_code_addr, self_state_addr=self_state_addr):
                if isinstance(term, Raise) and op.state is not None:
                    states.append(op.state)
                    bailed_raise = True
                    break
                return False
            if op.state is not None:
                states.append(op.state)
        if not bailed_raise and isinstance(term, (Leave, Raise, ForIter)) and term.state is not None:
            states.append(term.state)

        for st in states:
            if st.callee is not None:
                for cf in st.callee.chain():
                    if cf.ctor_inst is not None or cf.push_null or cf.discard_result:
                        return False
    return True


def frameless_params(argcount: int) -> list[tuple[Ty, str]]:
    """MIR parameter list for a frameless entry of `argcount` positional arguments."""

    return [(Ty.L, 'tstate'), (Ty.L, 'func'), (Ty.L, 'tid'), *((Ty.L, f'a{i}') for i in range(argcount))]


class FramelessHelper:
    """Per-lowerer helper managing frameless register-passing entry prologue, locals, epilogue, and cold deopts."""

    def __init__(self, lowerer: Lowerer) -> None:
        super().__init__()

        self._lo = lowerer
        b = lowerer.b
        code = lowerer.code
        self.argcount: int = code.co_argcount
        self.self_code_addr: int = id(code)
        self.self_state_addr: int = _rt.code_state_addr(code)
        self.func: Temp = b.param('func')
        self.arg_params: tuple[Temp, ...] = tuple(b.param(f'a{i}') for i in range(self.argcount))
        self.written_locals: tuple[int, ...] = ()
        self.local_slots: dict[int, Temp] = {}
        self.here: Temp = Temp('__fl_here__')
        self.deopt_buf: Temp = Temp('__fl_deopt_buf__')
        self._deopt_prologue_lbl: str | None = None
        instrs = lowerer.graph.decoded.instrs
        self._next_off: dict[int, int] = {
            a.offset: b_ins.offset for a, b_ins in itertools.pairwise(instrs)
        }

    def next_offset_of(self, offset: int) -> int:
        return self._next_off.get(offset, -1)

    def init_slots(self, order: ta.Sequence[ta.Any]) -> None:
        """Analyze written locals and allocate C-stack homes for them plus the cold deopt packing buffer."""

        lo = self._lo
        b = lo.b
        written: set[int] = set()
        max_slots = lo.nlp
        for blk in order:
            bailed_raise = False
            for op in blk.ops:
                if not is_frameless_op_allowed(
                        op, self_code_addr=self.self_code_addr, self_state_addr=self.self_state_addr):
                    if isinstance(blk.term, Raise):
                        if (st := op.state) is not None:
                            for idx, _ in st.pending:
                                written.add(idx)
                            max_slots = max(max_slots, lo.nlp + len(st.stack))
                            if st.callee is not None:
                                for cf in st.callee.chain():
                                    max_slots = max(max_slots, len(cf.locals) + len(cf.stack))
                        bailed_raise = True
                        break
                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    written.add(op.index)
                elif isinstance(op, CopyFreeVars):
                    for idx in range(op.base, op.base + op.count):
                        written.add(idx)
                if (st := op.state) is not None:
                    for idx, _ in st.pending:
                        written.add(idx)
                    max_slots = max(max_slots, lo.nlp + len(st.stack))
                    if st.callee is not None:
                        for cf in st.callee.chain():
                            max_slots = max(max_slots, len(cf.locals) + len(cf.stack))
            term = blk.term
            if not bailed_raise and isinstance(term, (Leave, Raise, ForIter)) and (st := term.state) is not None:
                for idx, _ in st.pending:
                    written.add(idx)
                max_slots = max(max_slots, lo.nlp + len(st.stack))
                if st.callee is not None:
                    for cf in st.callee.chain():
                        max_slots = max(max_slots, len(cf.locals) + len(cf.stack))

        self.written_locals = tuple(sorted(written))
        self.here = b.alloc8(8)
        self.deopt_buf = b.alloc8(8 * max(1, max_slots))
        for idx in self.written_locals:
            self.local_slots[idx] = b.alloc8(8)

    def _prologue_deopt(self) -> str:
        if self._deopt_prologue_lbl is None:
            self._deopt_prologue_lbl = self._lo.cont(cold=True)
        return self._deopt_prologue_lbl

    def emit_prologue(self) -> None:
        """Emit compact frameless guards, commit recursion depth, and initialize written local slots."""

        lo = self._lo
        b = lo.b
        lay = entry_layout()
        miss = self._prologue_deopt()

        # 1. C stack soft limit
        c_ok = lo.cont()
        b.jnz(
            b.cmp('cugel', self.here, b.load(b.add(lo.tstate, lay.tstate_c_stack_soft_limit_offset), ty=Ty.L), ty=Ty.W),
            c_ok,
            miss,
        )
        b.block(c_ok)

        # 2. Python recursion depth remaining
        depth_at = b.add(lo.tstate, lay.tstate_py_recursion_remaining_offset)
        depth = b.load(depth_at, ty=Ty.W)
        d_ok = lo.cont()
        b.jnz(b.cmp('csgtw', depth, 0, ty=Ty.W), d_ok, miss)
        b.block(d_ok)

        # 3. Local code monitoring inactive
        mon = b.load(b.copy(id(lo.code) + _OBJ.code_monitoring_offset), ty=Ty.L)
        mon_ok, has_mon = lo.cont(), lo.cont(cold=True)
        b.jnz(b.cmp('ceql', mon, 0, ty=Ty.W), mon_ok, has_mon)
        b.block(has_mon, cold=True)
        tools = b.add(mon, _OBJ.monitoring_local_tools_offset)
        b.jnz(b.cmp('ceql', b.or_(b.load(tools, ty=Ty.L), b.load(b.add(tools, 3), ty=Ty.L)), 0, ty=Ty.W), mon_ok, miss)
        b.block(mon_ok)

        # 4. Watched globals/builtins match (checked on `func` directly, no `_PyInterpreterFrame`)
        if (watched := lo._watch_dicts) is not None:  # noqa: SLF001
            same_g, same_b = lo.cont(), lo.cont()
            g = b.load(b.add(self.func, lay.function_globals_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', g, watched[0], ty=Ty.W), same_g, miss)
            b.block(same_g)
            bi = b.load(b.add(self.func, lay.function_builtins_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', bi, watched[1], ty=Ty.W), same_b, miss)
            b.block(same_b)

        # 5. DepSet validity
        if lo.deps.has_deps:
            deps_ok = lo.cont()
            b.jnz(lo._deps_ok(), deps_ok, miss)  # noqa: SLF001
            b.block(deps_ok)

        # Commit: decrement py_recursion_remaining and initialize written local slots
        b.store(b.sub(depth, 1, ty=Ty.W), depth_at, ty=Ty.W)
        for idx in self.written_locals:
            slot = self.local_slots[idx]
            if idx < self.argcount:
                b.store(b.sr_borrow(self.arg_params[idx]), slot, ty=Ty.L)
            else:
                b.store(b.sr_null(), slot, ty=Ty.L)

    def emit_prologue_deopt_block(self) -> None:
        if self._deopt_prologue_lbl is not None:
            b = self._lo.b
            b.block(self._deopt_prologue_lbl, cold=True)
            b.ret(MirConst(FRAMELESS_DEOPT))

    def load_local(self, index: int) -> MirValue:
        if (slot := self.local_slots.get(index)) is not None:
            return self._lo.b.load(slot, ty=Ty.L)
        if index < self.argcount:
            return self._lo.b.sr_borrow(self.arg_params[index])
        return self._lo.b.sr_null()

    def slot(self, index: int) -> Temp:
        return self.local_slots[index]

    def emit_epilogue_cleanup(self) -> None:
        """Close every written local slot and restore `tstate->py_recursion_remaining`."""

        lo = self._lo
        b = lo.b
        lay = entry_layout()
        for idx in self.written_locals:
            b.sr_xclose(b.load(self.local_slots[idx], ty=Ty.L))
        depth_at = b.add(lo.tstate, lay.tstate_py_recursion_remaining_offset)
        b.store(b.add(b.load(depth_at, ty=Ty.W), 1, ty=Ty.W), depth_at, ty=Ty.W)

    def _pack_value(self, v: Value, temps: list[MirValue]) -> MirValue:
        lo = self._lo
        b = lo.b
        if isinstance(v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)):
            ref = lo.materialize_virtual(v)
            temps.append(ref)
            return ref
        if isinstance(v, VirtualSeqIter):
            raw_seq = lo.val(v.args[0])
            idx = b.load(lo._viter_idx[v], ty=Ty.L)  # noqa: SLF001
            helper = 'paal_make_rev_iter_steal' if v.reverse else 'paal_make_seq_iter_steal'
            it = check.not_none(b.call(lo.helper(helper), [(Ty.L, b.sr_borrow(raw_seq)), (Ty.L, idx)], ty=Ty.L))
            ok = lo.cont(cold=True)
            b.jnz_nonnull(it, ok, lo.oom())
            b.block(ok, cold=True)
            ref = b.sr_steal(it)
            temps.append(ref)
            return ref
        if isinstance(v, VirtualEnumIter):
            raw_seq = lo.val(v.args[0])
            idx = b.load(lo._viter_idx[v], ty=Ty.L)  # noqa: SLF001
            it = check.not_none(b.call(
                lo.helper('paal_make_enum_iter_steal'), [(Ty.L, b.sr_borrow(raw_seq)), (Ty.L, idx)], ty=Ty.L))
            ok = lo.cont(cold=True)
            b.jnz_nonnull(it, ok, lo.oom())
            b.block(ok, cold=True)
            ref = b.sr_steal(it)
            temps.append(ref)
            return ref
        if isinstance(v, VirtualRangeIter):
            cur = b.load(lo._vrange_cur[v], ty=Ty.L)  # noqa: SLF001
            rem = b.load(lo._vrange_rem[v], ty=Ty.L)  # noqa: SLF001
            step_v: MirValue = (
                MirConst(v.args[2].value)
                if isinstance(v.args[2], ConstInt)
                else b.load(lo._vrange_step[v], ty=Ty.L)  # noqa: SLF001
            )
            it = check.not_none(b.call(
                lo.helper('paal_make_range_iter'), [(Ty.L, cur), (Ty.L, rem), (Ty.L, step_v)], ty=Ty.L))
            ok = lo.cont(cold=True)
            b.jnz_nonnull(it, ok, lo.oom())
            b.block(ok, cold=True)
            ref = b.sr_steal(it)
            temps.append(ref)
            return ref
        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            ref = b.sr_steal(lo.box(lo.val(v), v.rep))
            temps.append(ref)
            return ref
        if v.rep is Rep.BOOL:
            return lo.bool_ref(lo.val(v))
        if isinstance(v, Null):
            return b.sr_null()
        return lo.val(v)

    def _pack_and_push_callee(
            self,
            cf: CalleeFrame,
            offset: int,
            *,
            is_leaf: bool,
            next_offset: int,
            pending_drop: MirValue,
            pop_stack: int = 0,
    ) -> None:
        lo = self._lo
        b = lo.b
        buf = self.deopt_buf
        temps: list[MirValue] = []
        at = 0
        for v in cf.locals:
            if v is None:
                b.store(b.sr_null(), b.add(buf, 8 * at), ty=Ty.L)
            else:
                b.store(self._pack_value(v, temps), b.add(buf, 8 * at), ty=Ty.L)
            at += 1
        stk = cf.stack[:len(cf.stack) - pop_stack] if pop_stack else cf.stack
        for entry in stk:
            b.store(self._pack_value(entry.value, temps), b.add(buf, 8 * at), ty=Ty.L)
            at += 1
        shape = len(cf.locals) | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
        b.call(
            lo.helper('paal_hir_frameless_push_deopt'),
            [
                (Ty.L, lo.tstate),
                (Ty.L, b.copy(id(cf.func))),
                (Ty.L, buf),
                (Ty.L, MirConst(shape)),
                (Ty.L, MirConst(next_offset)),
                (Ty.L, pending_drop),
            ],
            ty=None,
        )
        for t in temps:
            b.sr_close(t)

    def _pack_and_push_self(
            self,
            state: FrameState,
            offset: int,
            *,
            is_leaf: bool,
            next_offset: int,
            pending_drop: MirValue,
            pop_stack: int = 0,
    ) -> None:
        lo = self._lo
        b = lo.b
        buf = self.deopt_buf
        temps: list[MirValue] = []
        # Flush pending numeric locals into self.local_slots first so deopt_buf[idx] has exact values.
        objects = lo.flush(state)
        for idx in range(lo.nlp):
            if idx in objects:
                b.store(objects[idx], b.add(buf, 8 * idx), ty=Ty.L)
            else:
                b.store(self.load_local(idx), b.add(buf, 8 * idx), ty=Ty.L)
        stk = state.stack[:len(state.stack) - pop_stack] if pop_stack else state.stack
        for depth, entry in enumerate(stk):
            if entry.local is not None:
                ref: MirValue = b.sr_borrow(objects[entry.local])
            else:
                ref = self._pack_value(entry.value, temps)
            b.store(ref, b.add(buf, 8 * (lo.nlp + depth)), ty=Ty.L)
        shape = lo.nlp | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
        b.call(
            lo.helper('paal_hir_frameless_push_deopt'),
            [
                (Ty.L, lo.tstate),
                (Ty.L, self.func),
                (Ty.L, buf),
                (Ty.L, MirConst(shape)),
                (Ty.L, MirConst(next_offset)),
                (Ty.L, pending_drop),
            ],
            ty=None,
        )
        for t in temps:
            b.sr_close(t)

    def emit_resume_exit(
            self,
            state: FrameState,
            *,
            offset: int | None = None,
            next_offset: int = -1,
            pending_drop: MirValue | None = None,
            pop_stack: int = 0,
            is_leaf: bool = True,
            extra_drops: ta.Sequence[MirValue] = (),
            close_popped: bool = False,
    ) -> None:
        """
        Push this frameless function's live state (and any spliced callee chain) onto `paal_tls_frameless_deopt`,
        close owned local slots and drops, restore `py_recursion_remaining`, and return `FRAMELESS_RESUME`.
        """

        lo = self._lo
        b = lo.b
        drop_sr: MirValue = pending_drop if pending_drop is not None else b.sr_null()

        lo.begin_virt_cache()
        try:
            if (
                    state.callee is not None and
                    not state.callee.done and
                    is_leaf and
                    offset is None and
                    pending_drop is None and
                    pop_stack == 0
            ):
                # Nothing in the spliced body has taken visible effect yet: resume `self` at the call itself.
                self._pack_and_push_self(
                    state,
                    state.instr.offset,
                    is_leaf=True,
                    next_offset=-1,
                    pending_drop=b.sr_null(),
                    pop_stack=0,
                )
            elif state.callee is not None:
                chain = state.callee.chain()
                outermost = chain[0]
                # Push innermost -> outermost callee, then self (paal_hir_frameless_finish pops outermost first).
                for rev_i, cf in enumerate(reversed(chain)):
                    cf_leaf = is_leaf and rev_i == 0
                    if rev_i == 0:
                        cf_off = offset if offset is not None else cf.instr.resume_offset
                        cf_next = next_offset
                        cf_drop = drop_sr
                        cf_pop = pop_stack
                    else:
                        cf_off = cf.instr.offset
                        cf_next = cf.next_offset
                        cf_drop = b.sr_null()
                        cf_pop = 0
                    self._pack_and_push_callee(
                        cf,
                        cf_off,
                        is_leaf=cf_leaf,
                        next_offset=cf_next,
                        pending_drop=cf_drop,
                        pop_stack=cf_pop,
                    )
                self._pack_and_push_self(
                    state,
                    state.instr.offset,
                    is_leaf=False,
                    next_offset=self.next_offset_of(state.instr.offset),
                    pending_drop=b.sr_null(),
                    pop_stack=outermost.window,
                )
                # Close owned call-window inputs of the outermost splice (now superseded by the pushed callee frame).
                # Inner spliced-callee popped inputs are already owned and closed via `state.drops` below.
                base = len(state.stack) - outermost.window
                for entry in state.stack[base:]:
                    v = entry.value
                    if entry.owned and not entry.dup and v.rep is Rep.REF and not isinstance(
                            v,
                            (Const, Null, BoxBool, VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord),
                    ):
                        b.sr_xclose(lo.val(v))
            else:
                self_off = offset if offset is not None else state.instr.resume_offset
                self._pack_and_push_self(
                    state,
                    self_off,
                    is_leaf=is_leaf,
                    next_offset=next_offset,
                    pending_drop=drop_sr,
                    pop_stack=pop_stack,
                )
                if close_popped and pop_stack > 0:
                    for entry in state.stack[len(state.stack) - pop_stack:]:
                        v = entry.value
                        if isinstance(v, VirtualBoundMethod):
                            b.sr_xclose(lo.val(v.args[0]))
                            if v.obj_owned:
                                b.sr_xclose(lo.val(v.args[1]))
                        elif entry.owned and not entry.dup and v.rep is Rep.REF and not isinstance(
                                v, (Const, Null, BoxBool, VirtualTuple, VirtualEmptyDict, VirtualRecord)):
                            b.sr_xclose(lo.val(v))
        finally:
            lo.end_virt_cache()

        seen_vr: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                seen_vr.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(lo.val(a))
        for entry in state.stack:
            v = entry.value
            if entry.owned and not entry.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                seen_vr.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(lo.val(a))

        for v in state.drops:
            b.sr_xclose(lo.val(v))
        for d in extra_drops:
            b.sr_xclose(d)
        self.emit_epilogue_cleanup()
        b.ret(MirConst(FRAMELESS_RESUME))
