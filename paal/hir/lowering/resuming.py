"""
Spliced-callee frame materialization, resuming, in-body call-outs, in-body releases, and in-body ForIter (docs/79).

Extracted from `mirlowering.py` so `Lowerer` stays focused on straight-line HIR -> MIR lowering while spliced-body
frame chains, cold resuming exits, and in-body side-exit paths live in one cohesive unit.
"""
import typing as ta

from ... import _rt
from ...bytecode.codeattrs import code_nlocalsplus
from ...bytecode.decoding import DecodedInstr
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Value as MirValue
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.graphs import Block
from ..ir.graphs import ForIter
from ..ir.graphs import Leave
from ..ir.ops import BoxBool
from ..ir.ops import Call
from ..ir.ops import CallGetter
from ..ir.ops import Const
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .entries import FOR_ITER_STUB
from .loops import Step
from .loops import for_iter


if ta.TYPE_CHECKING:
    from .mirlowering import Lowerer


##


# paal_hir_finish_pushed's `result` sentinel (push nothing), `next_offsets` bits (push extra NULL / discard result),
# and `flags` bit (2-word stride carrying per-level ctor_inst pointers).
_NO_RESULT = 1
_DISCARD_RESULT = 1 << 29
_PUSH_NULL = 1 << 30
_HAS_CTORS = 2

_RESUMING_BINOPS: ta.Mapping[int, str] = {
    0: 'PyNumber_Add',
    5: 'PyNumber_Multiply',
    10: 'PyNumber_Subtract',
    11: 'PyNumber_TrueDivide',
    26: 'PyObject_GetItem',
}


# Tagged sentinels passed to `paal_hir_push_callee` so VirtualEmptyDict / VirtualTuple(1..2) are served from the
# per-thread C scratch pool with zero inline allocation or `sr_close` at call-out sites.
_VIRT_EMPTY_DICT = 4
_VIRT_TUPLE1 = 8
_VIRT_TUPLE2 = 12

_OBJ = object_layout()


@dc.dataclass(slots=True)
class ActiveCallee:
    """A lazily materialized spliced callee frame chain active across a single call-out instruction."""

    state: FrameState
    chain: list[CalleeFrame]  # outermost (depth 1) to innermost
    ck_frame: MirValue
    ck_lp: MirValue
    ck_nlp: int
    made: list[MirValue]      # boxed machine numbers placed in caller's stack below base
    callee_temps: list[MirValue] = dc.field(default_factory=list)  # temps kept alive for borrowed callee frame slots
    has_virt: bool = False    # any frame in chain materialized a pooled VirtualEmptyDict / VirtualTuple
    pops: int = 0             # lent inputs left on ck_frame to close & pop on cold finish
    raised_label: str | None = None


class CalleeResumer:
    """Lowering helpers for spliced-callee frame chains, call-outs, releases, loops, and resuming exits."""

    def __init__(self, lowerer: Lowerer) -> None:
        super().__init__()

        self._lo = lowerer
        self._shared_exits: dict[ta.Any, tuple[str, FrameState, CalleeFrame, tuple[Value, ...], bool]] = {}
        self._emitted_exits: set[str] = set()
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
            if isinstance(v, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                vid = id(v)
                if vid not in seen_virt:
                    seen_virt.add(vid)
                    stack.extend(v.args)
        return False

    def _is_live_at_resumed(self, resumed: Block, v: Value) -> bool:
        key = (resumed, v)
        cached = self._live_at_resumed.get(key)
        if cached is not None:
            return cached

        def_blocks = self._def_blocks
        if def_blocks is None:
            def_blocks = {}
            for blk in self._lo.graph.blocks:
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

    def _split_drops(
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
            if self._is_live_at_resumed(resumed, v):
                caller_d.append(v)
            else:
                callee_d.append(v)
        return tuple(callee_d), tuple(caller_d)

    def _shared_exit_label(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            caller_drops: tuple[Value, ...],
            *,
            vm_fo_handled: bool = False,
    ) -> str:
        lo = self._lo
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window
        owned_win = tuple(
            entry.value.number
            for entry in state.stack[base:]
            if entry.owned
            and not entry.dup
            and entry.value.rep is Rep.REF
            and (
                (isinstance(entry.value, VirtualRecord) and bool(entry.value.owned_mask)) or
                not isinstance(
                    entry.value,
                    (
                        Const,
                        Null,
                        BoxBool,
                        VirtualTuple,
                        VirtualList,
                        VirtualDict,
                        VirtualEmptyDict,
                        VirtualBoundMethod,
                        VirtualRecord,
                    ),
                )
            )
        )
        owned_below = (
            tuple(
                v.number
                for _, v in state.pending
                if isinstance(v, VirtualRecord) and bool(v.owned_mask)
            ),
            tuple(
                entry.value.number
                for entry in state.stack[:base]
                if entry.owned
                and not entry.dup
                and isinstance(entry.value, VirtualRecord)
                and bool(entry.value.owned_mask)
            ),
        )
        vti_below = tuple(
            entry.value.number
            for entry in state.stack[:base]
            if type(entry.value).__name__ == 'VirtualTupleIter'
        )
        key = (
            outermost.resumed.number,
            call.offset,
            window,
            len(state.stack),
            owned_win,
            owned_below,
            vti_below,
            tuple((idx, v.number) for idx, v in state.pending),
            tuple(v.number for v in caller_drops),
            vm_fo_handled,
        )
        existing = self._shared_exits.get(key)
        if existing is None:
            lbl = lo.cont(cold=True)
            self._shared_exits[key] = (lbl, state, outermost, caller_drops, vm_fo_handled)
            return lbl
        return existing[0]

    def emit_shared_exits(self) -> None:
        """Emit deduplicated cold resumed-exit tails shared across all exits of each outermost spliced call site."""

        lo = self._lo
        b = lo.b
        for lbl, state, outermost, caller_drops, vm_fo_handled in list(self._shared_exits.values()):
            if lbl in self._emitted_exits:
                continue
            self._emitted_exits.add(lbl)
            call = state.instr
            window = outermost.window
            base = len(state.stack) - window
            b.block(lbl, cold=True)
            result = b.load(check.not_none(lo.resumed_home), ty=Ty.L)
            raised = lo.cont(cold=True)
            if (
                    lo.frameless is None and
                    state.pending and
                    not isinstance(outermost.resumed.term, Leave) and
                    call.opinfo.pushes(call.oparg) in (0, 1)
            ):
                if vm_fo_handled:
                    not_deopt = lo.cont(cold=True)
                    b.jnz(b.cmp('ceql', result, DEOPT_SENTINEL, ty=Ty.W), lo.ret_deopt_label(), not_deopt)
                    b.block(not_deopt, cold=True)
                    b.jnz_nonnull(result, lo.label(outermost.resumed), raised)
                else:
                    ret_chk = lo.cont(cold=True)
                    fo_leave = lo.cont(cold=True)
                    b.jnz_nonnull(result, ret_chk, raised)
                    b.block(ret_chk, cold=True)
                    frame_obj = b.load(b.add(lo.caller_frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
                    b.jnz_nonnull(frame_obj, fo_leave, lo.label(outermost.resumed))
                    b.block(fo_leave, cold=True)
                    for v in caller_drops:
                        b.sr_xclose(lo.val(v))
                    if call.opinfo.pushes(call.oparg) == 1:
                        lo.emit_leave_after_op(
                            call, state, window, (b.sr_steal(result),), taken=False, drops_closed=True,
                        )
                    else:
                        b.sr_xclose(b.sr_steal(result))
                        lo.emit_leave_after_op(call, state, window, (), taken=False, drops_closed=True)
            else:
                b.jnz_nonnull(result, lo.label(outermost.resumed), raised)
            b.block(raised, cold=True)
            seen_vr: set[int] = set()
            closed_vals: set[int] = set()
            for _, v in state.pending:
                if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                    seen_vr.add(id(v))
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            b.sr_xclose(lo.val(a))
                            closed_vals.add(id(a))

            for entry in state.stack[:base]:
                v = entry.value
                if (
                        entry.owned and
                        not entry.dup and
                        isinstance(v, VirtualRecord) and
                        v.owned_mask and
                        id(v) not in seen_vr
                ):
                    seen_vr.add(id(v))
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            b.sr_xclose(lo.val(a))
                            closed_vals.add(id(a))

            for entry in state.stack[base:]:
                v = entry.value
                if entry.owned and not entry.dup and isinstance(v, VirtualRecord) and v.owned_mask:
                    if id(v) not in seen_vr:
                        seen_vr.add(id(v))
                        for k, a in enumerate(v.args[1:]):
                            if v.owned_mask & (1 << k):
                                b.sr_xclose(lo.val(a))
                                closed_vals.add(id(a))

                elif (
                        entry.owned and
                        not entry.dup and
                        v.rep is Rep.REF and
                        not isinstance(
                            v,
                            (
                                Const,
                                Null,
                                BoxBool,
                                VirtualTuple,
                                VirtualList,
                                VirtualDict,
                                VirtualEmptyDict,
                                VirtualBoundMethod,
                                VirtualRecord,
                            ),
                        )
                ):
                    b.sr_xclose(lo.val(v))
                    closed_vals.add(id(v))

            for v in caller_drops:
                if id(v) not in closed_vals:
                    b.sr_xclose(lo.val(v))

            b.jmp(lo.raised(call, state, taken=window, vrs_closed=True, drops_closed=True))

    def _own(self, v: Value) -> MirValue:
        """A reference to what `v` is, for a frame to own: a new one to an object, a machine number's own object."""

        lo = self._lo
        if isinstance(v, (VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)):
            return lo.materialize_virtual(v)
        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            return lo.b.sr_steal(lo.box(lo.val(v), v.rep))
        if v.rep is Rep.BOOL:
            return lo.bool_ref(lo.val(v))
        if isinstance(v, Null):
            return lo.b.sr_null()

        # A call window's self/kwargs slot can hold runtime PyStackRef_NULL through a Phi or generic LOAD_ATTR.
        # `_own` runs exclusively in cold resuming/deopt stubs: one helper call avoids expanding hot refcount blocks.
        b = lo.b
        return check.not_none(b.call(lo.helper('ll_sr_new_nullable'), [(Ty.L, lo.obj(v))], ty=Ty.L))

    def _push_form(self, v: Value, extras: list[MirValue]) -> tuple[MirValue, MirValue | None]:
        """A stackref to pass in `values[]` to `paal_hir_push_callee`, plus a temporary boxed ref to close after."""

        lo = self._lo
        if isinstance(v, VirtualEmptyDict):
            return MirConst(_VIRT_EMPTY_DICT), None

        if isinstance(v, VirtualTuple):
            if (
                1 <= len(v.args) <= 2 and
                all(
                    a.rep is Rep.REF and
                    not isinstance(
                        a,
                        (
                            VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict,
                            VirtualBoundMethod, VirtualRecord,
                        ),
                    )
                    for a in v.args
                )
            ):
                for a in v.args:
                    extras.append(lo.val(a))
                return MirConst(_VIRT_TUPLE1 if len(v.args) == 1 else _VIRT_TUPLE2), None

            ref = lo.materialize_virtual(v)
            return ref, ref

        if isinstance(v, (VirtualBoundMethod, VirtualRecord, VirtualList, VirtualDict)):
            ref = lo.materialize_virtual(v)
            return ref, ref

        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            ref = lo.b.sr_steal(lo.box(lo.val(v), v.rep))
            return ref, ref

        if v.rep is Rep.BOOL:
            return lo.bool_ref(lo.val(v)), None
        if isinstance(v, Null):
            return lo.b.sr_null(), None
        return lo.val(v), None

    def _push_callee_frame(
            self,
            prev: MirValue,
            cf: CalleeFrame,
            offset: int,
            *,
            take: int = 0,
            pop: int = 0,
            temps_out: list[MirValue],
    ) -> tuple[MirValue, bool]:
        lo = self._lo
        b = lo.b
        home = check.not_none(lo.callee_home)
        extras: list[MirValue] = []
        has_virt = False
        at = 0
        for v in cf.locals:
            if v is None:
                b.store(b.sr_null(), b.add(home, 8 * at), ty=Ty.L)
            else:
                ref, tmp = self._push_form(v, extras)
                if isinstance(ref, MirConst) and ref.value in (_VIRT_EMPTY_DICT, _VIRT_TUPLE1, _VIRT_TUPLE2):
                    has_virt = True
                b.store(ref, b.add(home, 8 * at), ty=Ty.L)
                if tmp is not None:
                    temps_out.append(tmp)

            at += 1

        pushed_stack = cf.stack[:len(cf.stack) - pop] if pop else cf.stack
        for entry in pushed_stack:
            ref, tmp = self._push_form(entry.value, extras)
            if isinstance(ref, MirConst) and ref.value in (_VIRT_EMPTY_DICT, _VIRT_TUPLE1, _VIRT_TUPLE2):
                has_virt = True
            b.store(ref, b.add(home, 8 * at), ty=Ty.L)
            if tmp is not None:
                temps_out.append(tmp)
            at += 1

        for ex in extras:
            b.store(ex, b.add(home, 8 * at), ty=Ty.L)
            at += 1

        shape = (
            len(cf.locals) |
            (len(pushed_stack) << 16) |
            (offset << 32) |
            (take << 56) |
            ((1 << 62) if has_virt else 0)
        )
        frame = check.not_none(b.call(
            lo.helper('paal_hir_push_callee'),
            [
                (Ty.L, lo.tstate),
                (Ty.L, prev),
                (Ty.L, b.copy(id(cf.func))),
                (Ty.L, home),
                (Ty.L, MirConst(shape)),
            ],
            ty=Ty.L,
        ))
        return frame, has_virt

    def _finish_pushed(
            self,
            state: FrameState,
            ck_frame: MirValue,
            chain: ta.Sequence[CalleeFrame],
            result: MirValue,
            *,
            pops: int = 0,
            flags: int = 0,
            leaf_start: bool = False,
            leaf_offset: int | None = None,
    ) -> MirValue:
        lo = self._lo
        b = lo.b
        home = check.not_none(lo.callee_home)
        has_ctors = any(cf.ctor_inst is not None for cf in chain)
        stride = 2 if has_ctors else 1
        active_ctors = [cf.ctor_inst for cf in chain if cf.ctor_inst is not None]
        b.call(lo.helper('paal_hir_own_pushed'), [(Ty.L, lo.caller_frame), (Ty.L, ck_frame)], ty=None)
        callee_drops, _ = self._split_drops(state, chain[0])
        skipped: set[int] = set()
        for v in callee_drops:
            if any(v is ci for ci in active_ctors) and id(v) not in skipped:
                skipped.add(id(v))
            else:
                b.sr_xclose(lo.val(v))

        for level, cf in enumerate(reversed(chain)):
            if level == 0 and leaf_start:
                raw = -1

            elif level == 0 and leaf_offset is not None:
                raw = leaf_offset

            elif cf.next_offset >= 0:
                raw = (
                    cf.next_offset |
                    (_PUSH_NULL if cf.push_null else 0) |
                    (_DISCARD_RESULT if cf.discard_result else 0)
                )

            else:
                raw = -1

            b.store(MirConst(raw), b.add(home, 8 * level * stride), ty=Ty.L)
            if has_ctors:
                ci_word: MirValue = (
                    b.sr_as_obj_steal(lo.val(cf.ctor_inst)) if cf.ctor_inst is not None else MirConst(0)
                )
                b.store(ci_word, b.add(home, 8 * (level * stride + 1)), ty=Ty.L)

        return check.not_none(b.call(
            lo.helper('paal_hir_finish_pushed'),
            [
                (Ty.L, lo.tstate),
                (Ty.L, lo.caller_frame),
                (Ty.L, ck_frame),
                (Ty.L, result),
                (Ty.W, MirConst(pops)),
                (Ty.L, home),
                (Ty.W, MirConst(flags | (_HAS_CTORS if has_ctors else 0))),
            ],
            ty=Ty.L,
        ))

    def _emit_resumed_exit(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            result: MirValue,
            made: ta.Sequence[MirValue],
            callee_temps: ta.Sequence[MirValue] = (),
            *,
            dropped: bool = False,
    ) -> None:
        lo = self._lo
        b = lo.b
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window
        for tmp in callee_temps:
            b.sr_close(tmp)

        callee_drops, caller_drops = self._split_drops(state, outermost)
        if not dropped:
            for v in callee_drops:
                b.sr_xclose(lo.val(v))

        if not made:
            lbl = self._shared_exit_label(state, outermost, caller_drops, vm_fo_handled=False)
            b.store(result, check.not_none(lo.resumed_home), ty=Ty.L)
            b.jmp(lbl)
            return

        returned, raised = lo.cont(cold=True), lo.cont(cold=True)
        b.jnz_nonnull(result, returned, raised)
        b.block(raised, cold=True)
        seen_vr_r: set[int] = set()
        closed_vals_r: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr_r:
                seen_vr_r.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(lo.val(a))
                        closed_vals_r.add(id(a))

        for entry in state.stack[:base]:
            v = entry.value
            if (
                    entry.owned and
                    not entry.dup and
                    isinstance(v, VirtualRecord) and
                    v.owned_mask and
                    id(v) not in seen_vr_r
            ):
                seen_vr_r.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(lo.val(a))
                        closed_vals_r.add(id(a))

        for entry in state.stack[base:]:
            v = entry.value
            if entry.owned and not entry.dup and isinstance(v, VirtualRecord) and v.owned_mask:
                if id(v) not in seen_vr_r:
                    seen_vr_r.add(id(v))
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            b.sr_xclose(lo.val(a))
                            closed_vals_r.add(id(a))

            elif (
                entry.owned and
                not entry.dup and
                v.rep is Rep.REF and
                not isinstance(
                    v,
                    (
                        Const,
                        Null,
                        BoxBool,
                        VirtualTuple,
                        VirtualEmptyDict,
                        VirtualBoundMethod,
                        VirtualRecord,
                    ),
                )
            ):
                b.sr_xclose(lo.val(v))
                closed_vals_r.add(id(v))

        for v in caller_drops:
            if id(v) not in closed_vals_r:
                b.sr_xclose(lo.val(v))

        b.jmp(lo.raised(call, state, taken=window, vrs_closed=True, drops_closed=True))
        b.block(returned, cold=True)
        if (
                lo.frameless is None and
                state.pending and
                not isinstance(outermost.resumed.term, Leave) and
                call.opinfo.pushes(call.oparg) in (0, 1)
        ):
            fo_leave = lo.cont(cold=True)
            fo_ok = lo.cont(cold=True)
            frame_obj = b.load(b.add(lo.caller_frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
            b.block(fo_leave, cold=True)
            for v in caller_drops:
                b.sr_xclose(lo.val(v))
            if call.opinfo.pushes(call.oparg) == 1:
                lo.emit_leave_after_op(
                    call,
                    state,
                    window,
                    (b.sr_steal(result),),
                    taken=False,
                    drops_closed=True,
                )
            else:
                b.sr_xclose(b.sr_steal(result))
                lo.emit_leave_after_op(call, state, window, (), taken=False, drops_closed=True)
            b.block(fo_ok, cold=True)
        for form in made:
            b.sr_close(form)  # (the stack's machine numbers stay machine numbers, where the code goes on)
        b.store(result, check.not_none(lo.resumed_home), ty=Ty.L)
        b.jmp(lo.label(outermost.resumed))

    def begin_call_out(
            self,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
            aside: bool = False,
            saved_exc: MirValue | None = None,
    ) -> None:
        lo = self._lo
        b = lo.b
        chain = check.not_none(state.callee).chain()
        outermost = chain[0]
        base = len(state.stack) - outermost.window
        lo.begin_virt_cache()
        try:
            objects = lo.flush(state)
            made: list[MirValue] = []
            for depth, entry in enumerate(state.stack[:base]):
                if lo.held.get(lo.nlp + depth) != entry:
                    form = lo.frame_form(entry, objects)
                    b.store(form, lo.slot(lo.nlp + depth), ty=Ty.L)
                    if (
                        entry.dup or
                        (
                            entry.local is None and
                            (
                                entry.value.rep in (Rep.INT, Rep.FLOAT) or
                                isinstance(
                                    entry.value,
                                    (
                                        VirtualTuple,
                                        VirtualEmptyDict,
                                        VirtualBoundMethod,
                                        VirtualRecord,
                                    ),
                                )
                            )
                        )
                    ):
                        made.append(form)

            if not aside:
                lo.forget_from(base)
            lo.set_sp(base)
            lo.materialize_viter_slots(state, limit=base, sliced_only=True)
            b.set_instr_ptr(state.instr.offset)
            prev: MirValue = lo.caller_frame
            callee_temps: list[MirValue] = []
            chain_has_virt = False
            in_cold = aside or bool(b.cur_block and b.cur_block.cold)
            for idx, cf in enumerate(chain):
                cf_take = take if idx == len(chain) - 1 else 0
                cf_pop = pop if idx == len(chain) - 1 else 0
                pushed, frame_has_virt = self._push_callee_frame(
                    prev,
                    cf,
                    cf.instr.offset,
                    take=cf_take,
                    pop=cf_pop,
                    temps_out=callee_temps,
                )
                if frame_has_virt:
                    chain_has_virt = True
                ok, fail = lo.cont(cold=in_cold), lo.cont(cold=True)
                b.jnz_nonnull(pushed, ok, fail)
                b.block(fail, cold=True)
                if saved_exc is not None:
                    b.sr_xclose(b.sr_steal(saved_exc))

                if idx == 0:
                    self._emit_resumed_exit(state, outermost, MirConst(0), made, callee_temps)
                else:
                    unwound = self._finish_pushed(state, prev, chain[:idx], MirConst(0))
                    self._emit_resumed_exit(state, outermost, unwound, made, callee_temps, dropped=True)

                b.block(ok, cold=in_cold)
                prev = pushed
        finally:
            lo.end_virt_cache()

        ck_lp = b.add(prev, _OBJ.frame_localsplus_offset)
        ck_nlp = code_nlocalsplus(chain[-1].func.__code__)
        lo.active_callee = ActiveCallee(
            state=state,
            chain=chain,
            ck_frame=prev,
            ck_lp=ck_lp,
            ck_nlp=ck_nlp,
            made=made,
            callee_temps=callee_temps,
            has_virt=chain_has_virt,
        )

    def end_call_out(self, op: Op, out: MirValue | None) -> None:
        lo = self._lo
        ac = check.not_none(lo.active_callee)
        lo.active_callee = None
        b = lo.b
        state = ac.state
        chain = ac.chain
        outermost = chain[0]
        check_breaker = 1 if isinstance(op, (Call, CallGetter)) else 0
        flags = check_breaker | (0 if lo.graph.observed else 2) | (4 if ac.has_virt else 0)
        cont = lo.cont()
        cold = lo.cont(cold=True)
        if lo.sides == lo.force_side:
            b.jmp(cold)
        else:
            left = check.not_none(b.call(
                lo.helper('paal_hir_leave_callee'),
                [
                    (Ty.L, lo.tstate),
                    (Ty.L, lo.caller_frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, lo.entry_breaker),
                    (Ty.W, MirConst(flags)),
                ],
                ty=Ty.W,
            ))
            b.jnz(left, cold, cont)

        lo.sides += 1

        finished = lo.cont(cold=True)
        b.block(cold, cold=True)
        res_arg: MirValue
        if op.rep is None:
            res_arg = MirConst(_NO_RESULT)

        elif op.rep is Rep.BOOL:
            res_arg = b.sr_as_obj_steal(lo.bool_ref(check.not_none(out)))

        else:
            res_arg = b.sr_as_obj_steal(check.not_none(out))

        res_cold = self._finish_pushed(state, ac.ck_frame, chain, res_arg, pops=ac.pops, flags=check_breaker)
        b.store(res_cold, check.not_none(lo.resumed_home), ty=Ty.L)
        b.jmp(finished)

        if ac.raised_label is not None:
            b.block(ac.raised_label, cold=True)
            res_exc = self._finish_pushed(state, ac.ck_frame, chain, MirConst(0))
            b.store(res_exc, check.not_none(lo.resumed_home), ty=Ty.L)
            b.jmp(finished)

        b.block(finished, cold=True)
        final_res = b.load(check.not_none(lo.resumed_home), ty=Ty.L)
        self._emit_resumed_exit(state, outermost, final_res, ac.made, ac.callee_temps, dropped=True)

        b.block(cont)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)

    def emit_pure_callee_raised(self, instr: DecodedInstr, state: FrameState) -> None:
        lo = self._lo
        b = lo.b
        lo.emit_unlock_all_array_locks()
        exc = check.not_none(b.call(lo.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        self.begin_call_out(state, aside=True, saved_exc=exc)
        ac = check.not_none(lo.active_callee)
        lo.active_callee = None
        outermost = ac.chain[0]
        b.call(lo.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        res_exc = self._finish_pushed(state, ac.ck_frame, ac.chain, MirConst(0))
        self._emit_resumed_exit(state, outermost, res_exc, ac.made, ac.callee_temps, dropped=True)

    def callee_periodic(
            self,
            instr: DecodedInstr,
            state: FrameState,
            cont: str,
            *,
            deopt_on_pending: bool = False,
    ) -> None:
        lo = self._lo
        b = lo.b
        self.begin_call_out(state, aside=True)
        ac = check.not_none(lo.active_callee)
        lo.active_callee = None
        outermost = ac.chain[0]
        periodic_sym = 'paal_check_periodic_no_python' if deopt_on_pending else 'paal_check_periodic'
        went = check.not_none(b.call(
            lo.helper(periodic_sym), [(Ty.L, lo.tstate), (Ty.L, ac.ck_frame)], ty=Ty.L))
        checked, raised_lbl, hand_over, go_on = (
            lo.cont(cold=True), lo.cont(cold=True), lo.cont(cold=True), lo.cont(cold=True))
        b.jnz_nonnull(went, checked, raised_lbl)
        b.block(raised_lbl, cold=True)
        lo.emit_unlock_all_array_locks()
        res_exc = self._finish_pushed(state, ac.ck_frame, ac.chain, MirConst(0))
        self._emit_resumed_exit(state, outermost, res_exc, ac.made, ac.callee_temps, dropped=True)
        b.block(checked, cold=True)
        b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), hand_over, go_on)
        b.block(go_on, cold=True)
        back_lbl = lo.cont(cold=True)
        if lo.sides == lo.force_side:
            b.jmp(hand_over)
        else:
            left = check.not_none(b.call(
                lo.helper('paal_hir_leave_callee'),
                [
                    (Ty.L, lo.tstate),
                    (Ty.L, lo.caller_frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, lo.entry_breaker),
                    (Ty.W, MirConst((0 if lo.graph.observed else 2) | (4 if ac.has_virt else 0))),
                ],
                ty=Ty.W,
            ))
            b.jnz(left, hand_over, back_lbl)

        lo.sides += 1
        b.block(back_lbl, cold=True)
        lo.emit_deps_cold_check(hand_over)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        b.jmp(cont)
        b.block(hand_over, cold=True)
        lo.emit_unlock_all_array_locks()
        res_cold = self._finish_pushed(
            state, ac.ck_frame, ac.chain, MirConst(_NO_RESULT), leaf_offset=instr.resume_offset)
        self._emit_resumed_exit(state, outermost, res_cold, ac.made, ac.callee_temps, dropped=True)

    def emit_resuming(
            self,
            label: str,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: tuple[int, int, int, int] | None,
    ) -> None:
        """
        A way out of the body of a call spliced in, which says where the body has got to (states.CalleeFrame, docs/79).
        This frame is put in order as it stands while the call is being made - its stack below the call's window, the
        call the instruction being run. Then the call's result is had another way: the call made after all, where
        nothing the body did can be seen; otherwise the callee's frame described - its locals and its stack, each a
        reference made for it - and made by the runtime, the interpreter finishing the callee from it. Then the body's
        own references are given up, and this code goes on where the graph says, with the result; or, the callee having
        raised, where the call's errors go - the window, which a call would have taken, given up first.
        """

        lo = self._lo
        b = lo.b
        callee = check.not_none(state.callee)
        chain = callee.chain()
        outermost = chain[0]
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window
        b.heading('hir (way out)', here=False)
        b.block(label, cold=True)
        lo.emit_unlock_all_array_locks()
        lo.begin_virt_cache()
        try:
            objects = lo.flush(state)
            made: list[MirValue] = []  # the objects made of the stack's machine numbers, for as long as the callee runs
            for depth, entry in enumerate(state.stack[:base]):
                if held.get(lo.nlp + depth) != entry:
                    form = lo.frame_form(entry, objects)
                    b.store(form, lo.slot(lo.nlp + depth), ty=Ty.L)
                    if (
                        entry.dup or
                        (
                            entry.local is None and
                            (
                                entry.value.rep in (Rep.INT, Rep.FLOAT) or
                                isinstance(
                                    entry.value,
                                    (
                                        VirtualTuple,
                                        VirtualEmptyDict,
                                        VirtualBoundMethod,
                                        VirtualRecord,
                                    ),
                                )
                            )
                        )
                    ):
                        made.append(form)

            b.set_instr_ptr(call.offset)
            lo.materialize_viter_slots(state, limit=base, sliced_only=True)
            if refill is not None:
                globals_addr, builtins_addr, name_addr, cell = refill
                lo.set_sp(base)
                b.call(
                    lo.helper('paal_global_watch_refill_in'),
                    [(Ty.L, b.copy(globals_addr)), (Ty.L, b.copy(builtins_addr)),
                     (Ty.L, MirConst(name_addr)), (Ty.L, MirConst(cell))],
                    ty=None)

            tstate, frame = lo.tstate, lo.caller_frame
            if not callee.done:
                # Nothing the body did can be seen: the call is made after all, by the runtime's own call - the callee's
                # code runs it from its start. The window it takes is one made for it (the caller's own references to
                # the callable and the arguments are given up where every way out of the body gives them up).
                made_window = [self._own(entry.value) for entry in state.stack[base:]]
                for at, ref in enumerate(made_window):
                    b.store(ref, lo.slot(lo.nlp + base + at), ty=Ty.L)
                lo.set_sp(len(state.stack))
                if not outermost.quiet:
                    # (counted as a leave of this code is, at the call - until the engine has held the count against
                    # the site's executions and kept the splice: docs/81; also credit the spliced callee's own site
                    # so cold-branch / guard exits inside spliced bodies propagate despecialization cleanly, except
                    # under synthetic `Forcing` test builds so forced leaves do not pollute shared callee states!)
                    callee_sa = 0 if lo.is_forced else _rt.code_state_addr(callee.func.__code__)
                    b.call(
                        lo.helper('paal_hir_note_resume'),
                        [
                            (Ty.L, tstate),
                            (Ty.L, frame),
                            (Ty.L, b.copy(callee_sa) if callee_sa else MirConst(0)),
                            (Ty.W, MirConst(callee.instr.offset if callee_sa else 0)),
                        ],
                        ty=None,
                    )

                if call.opinfo.name == 'CALL':
                    result = check.not_none(b.call(
                        lo.helper('paal_call_py'),
                        [(Ty.L, tstate), (Ty.L, frame), (Ty.L, lo.slot(lo.nlp + base)),
                         (Ty.W, MirConst(call.oparg))],
                        ty=Ty.L,
                    ))

                elif call.opinfo.name == 'CALL_KW':
                    result = check.not_none(b.call(
                        lo.helper('paal_call_kw_py'),
                        [(Ty.L, tstate), (Ty.L, frame), (Ty.L, lo.slot(lo.nlp + base)),
                         (Ty.W, MirConst(call.oparg))],
                        ty=Ty.L,
                    ))

                elif call.opinfo.name == 'CALL_FUNCTION_EX':
                    result = check.not_none(b.call(
                        lo.helper('paal_call_function_ex'),
                        [(Ty.L, tstate), (Ty.L, frame), (Ty.L, lo.slot(lo.nlp + base))],
                        ty=Ty.L,
                    ))
                    b.call(
                        lo.helper('paal_close_slots'),
                        [(Ty.L, lo.slot(lo.nlp + base)), (Ty.L, MirConst(window))],
                        ty=None,
                    )
                    lo.set_sp(base)

                elif call.opinfo.name == 'STORE_ATTR':
                    check.state(window == 2)
                    rc = check.not_none(b.call(
                        lo.helper('PyObject_SetAttr'),
                        [
                            (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                            (Ty.L, b.copy(id(lo.names[call.oparg]))),
                            (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                        ],
                        ty=Ty.W,
                    ))
                    b.call(
                        lo.helper('paal_close_slots'),
                        [(Ty.L, lo.slot(lo.nlp + base)), (Ty.L, MirConst(window))],
                        ty=None,
                    )
                    lo.set_sp(base)
                    result = b.mul(b.cmp('ceqw', rc, 0, ty=Ty.L), b.copy(id(None)))

                elif call.opinfo.name == 'STORE_SUBSCR':
                    check.state(window == 3)
                    rc = check.not_none(b.call(
                        lo.helper('PyObject_SetItem'),
                        [
                            (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                            (Ty.L, b.sr_as_obj_borrow(made_window[2])),
                            (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                        ],
                        ty=Ty.W,
                    ))
                    b.call(
                        lo.helper('paal_close_slots'),
                        [(Ty.L, lo.slot(lo.nlp + base)), (Ty.L, MirConst(window))],
                        ty=None,
                    )
                    lo.set_sp(base)
                    result = b.mul(b.cmp('ceqw', rc, 0, ty=Ty.L), b.copy(id(None)))

                elif call.opinfo.name == 'BINARY_OP' and (binop_sym := _RESUMING_BINOPS.get(call.oparg)) is not None:
                    check.state(window == 2)
                    result = check.not_none(b.call(
                        lo.helper(binop_sym),
                        [
                            (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                            (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                        ],
                        ty=Ty.L,
                    ))
                    b.call(
                        lo.helper('paal_close_slots'),
                        [(Ty.L, lo.slot(lo.nlp + base)), (Ty.L, MirConst(window))],
                        ty=None,
                    )
                    lo.set_sp(base)

                elif call.opinfo.name == 'COMPARE_OP':
                    check.state(window == 2)
                    cmp_res = check.not_none(b.call(
                        lo.helper('PyObject_RichCompare'),
                        [
                            (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                            (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                            (Ty.W, MirConst(call.oparg >> 5)),
                        ],
                        ty=Ty.L,
                    ))
                    b.call(
                        lo.helper('paal_close_slots'),
                        [(Ty.L, lo.slot(lo.nlp + base)), (Ty.L, MirConst(window))],
                        ty=None,
                    )
                    lo.set_sp(base)
                    if call.oparg & 16:
                        ok_cmp, bad_cmp = lo.cont(cold=True), lo.cont(cold=True)
                        b.jnz_nonnull(cmp_res, ok_cmp, bad_cmp)
                        b.block(bad_cmp, cold=True)
                        self._emit_resumed_exit(state, outermost, MirConst(0), made)
                        b.block(ok_cmp, cold=True)
                        truth = check.not_none(b.call(
                            lo.helper('PyObject_IsTrue'), [(Ty.L, cmp_res)], ty=Ty.W))
                        b.call(lo.helper('Py_DecRef'), [(Ty.L, cmp_res)], ty=None)
                        good_t, err_t = lo.cont(cold=True), lo.cont(cold=True)
                        b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), err_t, good_t)
                        b.block(err_t, cold=True)
                        self._emit_resumed_exit(state, outermost, MirConst(0), made)
                        b.block(good_t, cold=True)
                        true_lbl, false_lbl = lo.cont(cold=True), lo.cont(cold=True)
                        b.jnz(truth, true_lbl, false_lbl)
                        b.block(true_lbl, cold=True)
                        self._emit_resumed_exit(state, outermost, b.copy(id(True)), made)
                        b.block(false_lbl, cold=True)
                        self._emit_resumed_exit(state, outermost, b.copy(id(False)), made)
                        return
                    result = cmp_res

                else:
                    # ... or, the body being a property's getter, the getter called after all: its frame pushed with
                    # the owner moved in, through its code's runtime state (CPython's LOAD_ATTR_PROPERTY, as the
                    # built-in tier calls a getter it does not splice: docs/55) - the guards this code has made are
                    # the read's. Where that code has no state to be entered through, the interpreter's own attribute
                    # read of the owner, lent to it: the reference made for it given up after, its slot emptied first.
                    check.state(
                        (call.opinfo.name == 'LOAD_ATTR' and window == 1) or
                        (call.opinfo.name == 'LOAD_SUPER_ATTR' and window == 3),
                    )
                    entered_through = _rt.code_state_addr(outermost.func.__code__)
                    if call.opinfo.name == 'LOAD_SUPER_ATTR':
                        check.state(bool(entered_through))
                        b.call(
                            lo.helper('paal_close_slots'),
                            [(Ty.L, lo.slot(lo.nlp + base)), (Ty.L, MirConst(2))],
                            ty=None,
                        )
                        me_sr = b.load(lo.slot(lo.nlp + base + 2), ty=Ty.L)
                        b.store(b.sr_null(), lo.slot(lo.nlp + base + 2), ty=Ty.L)
                        b.store(me_sr, lo.slot(lo.nlp + base), ty=Ty.L)

                    if entered_through:
                        result = check.not_none(b.call(
                            lo.helper('paal_call_getter'),
                            [(Ty.L, tstate), (Ty.L, frame), (Ty.L, lo.slot(lo.nlp + base)),
                             (Ty.L, b.copy(id(outermost.func))), (Ty.L, b.copy(entered_through))],
                            ty=Ty.L,
                        ))
                    else:
                        result = check.not_none(b.call(
                            lo.helper('paal_getattr'),
                            [(Ty.L, tstate), (Ty.L, frame), (Ty.L, lo.obj(state.stack[base].value)),
                             (Ty.W, MirConst(call.oparg))],
                            ty=Ty.L,
                        ))
                        b.store(b.sr_null(), lo.slot(lo.nlp + base), ty=Ty.L)
                        lo.set_sp(base)
                        b.sr_close(made_window[0])

                self._emit_resumed_exit(state, outermost, result, made)
            else:
                lo.set_sp(base)
                if not outermost.quiet:
                    callee_sa = 0 if lo.is_forced else _rt.code_state_addr(callee.func.__code__)
                    b.call(
                        lo.helper('paal_hir_note_resume'),
                        [
                            (Ty.L, tstate),
                            (Ty.L, frame),
                            (Ty.L, b.copy(callee_sa) if callee_sa else MirConst(0)),
                            (Ty.W, MirConst(callee.instr.offset if callee_sa else 0)),
                        ],
                        ty=None,
                    )
                prev: MirValue = frame
                callee_temps: list[MirValue] = []
                for idx, cf in enumerate(chain):
                    off = cf.instr.resume_offset if idx == len(chain) - 1 else cf.instr.offset
                    pushed, _ = self._push_callee_frame(prev, cf, off, temps_out=callee_temps)
                    ok, fail = lo.cont(cold=True), lo.cont(cold=True)
                    b.jnz_nonnull(pushed, ok, fail)
                    b.block(fail, cold=True)
                    if idx == 0:
                        self._emit_resumed_exit(state, outermost, MirConst(0), made, callee_temps)
                    else:
                        unwound = self._finish_pushed(state, prev, chain[:idx], MirConst(0))
                        self._emit_resumed_exit(state, outermost, unwound, made, callee_temps, dropped=True)

                    b.block(ok, cold=True)
                    prev = pushed

                finished = self._finish_pushed(state, prev, chain, MirConst(_NO_RESULT), leaf_start=True)
                self._emit_resumed_exit(state, outermost, finished, made, callee_temps, dropped=True)
        finally:
            lo.end_virt_cache()

    def release_in_body(self, op: Release, *, leave: bool) -> None:
        lo = self._lo
        b = lo.b
        state = check.not_none(op.state)
        ref = lo.val(op.args[0])
        slow = lo.cont(cold=True)
        cont = lo.cont()
        if leave or lo.sides == lo.force_side:
            b.jmp(slow)
        elif op.quiet:
            lo._emit_close_if_nofin(ref, slow, cont, val_type=op.args[0].type)  # noqa: SLF001
        else:
            b.jnz(b.sr_close_fast(ref), slow, cont)

        lo.sides += 1

        b.block(slow, cold=True)
        self.begin_call_out(state, aside=True)
        ac = check.not_none(lo.active_callee)
        lo.active_callee = None
        outermost = ac.chain[0]
        b.sr_xclose(ref)
        if leave or op.quiet:
            for other in op.args[1:]:
                b.sr_xclose(lo.val(other))
            res_cold = self._finish_pushed(state, ac.ck_frame, ac.chain, MirConst(_NO_RESULT))
            self._emit_resumed_exit(state, outermost, res_cold, ac.made, ac.callee_temps, dropped=True)
            b.block(cont)
            return

        left_lbl, back_lbl = lo.cont(cold=True), lo.cont(cold=True)
        went = check.not_none(b.call(
            lo.helper('paal_hir_leave_callee'),
            [
                (Ty.L, lo.tstate),
                (Ty.L, lo.caller_frame),
                (Ty.L, ac.ck_frame),
                (Ty.L, lo.entry_breaker),
                (Ty.W, MirConst((0 if lo.graph.observed else 2) | (4 if ac.has_virt else 0))),
            ],
            ty=Ty.W,
        ))
        b.jnz(went, left_lbl, back_lbl)

        b.block(left_lbl, cold=True)
        for other in op.args[1:]:
            b.sr_xclose(lo.val(other))
        res_cold = self._finish_pushed(state, ac.ck_frame, ac.chain, MirConst(_NO_RESULT))
        self._emit_resumed_exit(state, outermost, res_cold, ac.made, ac.callee_temps, dropped=True)
        b.block(back_lbl, cold=True)
        lo.emit_deps_cold_check(left_lbl)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        b.jmp(cont)
        b.block(cont)

    def for_iter_callee(self, term: ForIter) -> None:
        lo = self._lo
        b = lo.b
        state = term.state
        callee = check.not_none(state.callee)
        iter_val = lo.val(callee.stack[-2].value)
        iter_home = check.not_none(lo.iter_home)
        iter_idx_home = check.not_none(lo.iter_idx_home)
        exhausted, body = lo.label(term.exhausted), lo.label(term.body)

        def callee_generic(iter_ref: MirValue) -> None:
            self.begin_call_out(state, aside=True)
            ac = check.not_none(lo.active_callee)
            lo.active_callee = None
            outermost = ac.chain[0]
            b.store(b.sr_null(), iter_idx_home, ty=Ty.L)
            helper = FOR_ITER_STUB if term.kind == 'generator' and lo.has_helper(FOR_ITER_STUB) else 'paal_for_iter'
            next_o = check.not_none(b.call(
                lo.helper(helper),
                [(Ty.L, lo.tstate), (Ty.L, ac.ck_frame), (Ty.L, iter_ref), (Ty.L, iter_idx_home)],
                ty=Ty.L,
            ))
            got, no_next = lo.cont(), lo.cont()
            b.jnz_nonnull(next_o, got, no_next)

            b.block(got)
            b.store(b.sr_steal(next_o), iter_home, ty=Ty.L)
            got_cold, got_back = lo.cont(cold=True), lo.cont()
            if lo.sides == lo.force_side:
                b.jmp(got_cold)
            else:
                went = check.not_none(b.call(
                    lo.helper('paal_hir_leave_callee'),
                    [
                        (Ty.L, lo.tstate),
                        (Ty.L, lo.caller_frame),
                        (Ty.L, ac.ck_frame),
                        (Ty.L, lo.entry_breaker),
                        (Ty.W, MirConst((0 if lo.graph.observed else 2) | (4 if ac.has_virt else 0))),
                    ],
                    ty=Ty.W,
                ))
                b.jnz(went, got_cold, got_back)

            lo.sides += 1
            b.block(got_cold, cold=True)
            res_b = self._finish_pushed(
                state, ac.ck_frame, ac.chain, next_o, leaf_offset=term.body_at.resume_offset)
            self._emit_resumed_exit(state, outermost, res_b, ac.made, dropped=True)
            b.block(got_back)
            lo.emit_deps_cold_check(got_cold)
            for form in ac.made:
                b.sr_close(form)
            b.jmp(body)

            b.block(no_next)
            err = check.not_none(b.call(lo.helper('paal_err_occurred'), [(Ty.L, lo.tstate)], ty=Ty.L))
            raised_lbl, gone = lo.cont(cold=True), lo.cont()
            b.jnz_nonnull(err, raised_lbl, gone)
            b.block(raised_lbl, cold=True)
            res_exc = self._finish_pushed(state, ac.ck_frame, ac.chain, MirConst(0))
            self._emit_resumed_exit(state, outermost, res_exc, ac.made, dropped=True)

            b.block(gone)
            gone_cold, gone_back = lo.cont(cold=True), lo.cont()
            if lo.sides == lo.force_side:
                b.jmp(gone_cold)
            else:
                went2 = check.not_none(b.call(
                    lo.helper('paal_hir_leave_callee'),
                    [
                        (Ty.L, lo.tstate),
                        (Ty.L, lo.caller_frame),
                        (Ty.L, ac.ck_frame),
                        (Ty.L, lo.entry_breaker),
                        (Ty.W, MirConst((0 if lo.graph.observed else 2) | (4 if ac.has_virt else 0))),
                    ],
                    ty=Ty.W,
                ))
                b.jnz(went2, gone_cold, gone_back)

            lo.sides += 1
            b.block(gone_cold, cold=True)
            res_e = self._finish_pushed(
                state, ac.ck_frame, ac.chain, MirConst(_NO_RESULT), leaf_offset=term.exhausted_at.resume_offset)
            self._emit_resumed_exit(state, outermost, res_e, ac.made, dropped=True)
            b.block(gone_back)
            lo.emit_deps_cold_check(gone_cold)
            for form in ac.made:
                b.sr_close(form)
            b.jmp(exhausted)

        for_iter(lo, Step(
            instr=term.instr,
            depth=term.instr.stack_depth,
            exhausted=exhausted,
            body=body,
            exhausted_at=term.exhausted_at,
            body_at=term.body_at,
            kind=term.kind,
            raised=lo.oom(),
            flush=None,
            iter_ref=iter_val,
            idx_slot=iter_idx_home,
            next_slot=iter_home,
            callee_generic=callee_generic,
        ))
