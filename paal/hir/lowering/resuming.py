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
from ...mir.nodes import CC_DEFAULT
from ...mir.nodes import CC_PRESERVE_ALL
from ...mir.nodes import Const as MirConst
from ...mir.nodes import ScalarConst
from ...mir.nodes import Value as MirValue
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.graphs import ForIter
from ..ir.graphs import Leave
from ..ir.ops import Call
from ..ir.ops import CallGetter
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualTuple
from ..ir.optraits import NO_RELEASE_STATIC_OPS
from ..ir.optraits import NO_RELEASE_VALUE_OPS
from ..ir.optraits import VIRTUAL_STATIC_VALUE_OPS
from ..ir.optraits import VIRTUAL_VALUE_OPS
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .depstracker import DepsTracker
from .entries import FOR_ITER_STUB
from .excpads import ExceptionPads
from .frameaddr import FrameAddressing
from .framesync import FrameSync
from .loops import Step
from .loops import for_iter
from .materializer import ValueMaterializer
from .mirstate import MirEmitter
from .releases import emit_close_if_nofin
from .releases import release_val_type


##


# hir_finish_pushed's `result` sentinel (push nothing), `next_offsets` bits (push extra NULL / discard result),
# and `flags` bit (2-word stride carrying per-level ctor_inst pointers).
_NO_RESULT = 1
_DISCARD_RESULT = 1 << 29
_PUSH_NULL = 1 << 30
_HAS_CTORS = 2

_RESUMING_BINOPS: ta.Mapping[int, str] = frozendict({
    0: 'PyNumber_Add',
    5: 'PyNumber_Multiply',
    10: 'PyNumber_Subtract',
    11: 'PyNumber_TrueDivide',
    26: 'PyObject_GetItem',
})


# Tagged sentinels passed to `hir_push_callee` so VirtualEmptyDict / VirtualTuple(1..2) are served from the
# per-thread C scratch pool with zero inline allocation or `sr_close` at call-out sites.
_VIRT_EMPTY_DICT = 4
_VIRT_TUPLE1 = 8
_VIRT_TUPLE2 = 12

_OBJ = object_layout()


def packed_next_offset(cf: CalleeFrame) -> int:
    """Encode the exact continuation word consumed by hir_finish_pushed."""

    if cf.next_offset < 0:
        return -1
    return cf.next_offset | (_PUSH_NULL if cf.push_null else 0) | (_DISCARD_RESULT if cf.discard_result else 0)


@dc.dataclass(slots=True)
class ActiveCallee:
    """A lazily materialized spliced callee frame chain active across a single call-out instruction."""

    state: FrameState = dc.field() | dc.field_options(repr_fn='short')
    # outermost (depth 1) to innermost
    chain: list[CalleeFrame] = dc.field() | dc.field_options(repr_fn='short')
    ck_frame: MirValue
    ck_lp: MirValue
    ck_nlp: int
    # boxed machine numbers placed in caller's stack below base
    made: list[MirValue] = dc.field() | dc.field_options(repr_fn='short')
    callee_temps: list[MirValue] = (
        dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    )  # temps kept alive for borrowed callee frame slots
    virt_ctors: tuple[MirValue | None, ...] = (
        dc.field(default=()) | dc.field_options(repr_fn='short')
    )  # materialized virtual ctor_inst refs (stolen by _finish_pushed, closed on normal return)
    has_virt: bool = False    # any frame in chain materialized a pooled VirtualEmptyDict / VirtualTuple
    pops: int = 0             # lent inputs left on ck_frame to close & pop on cold finish
    raised_label: str | None = None


class CalleeResumer:
    """Lowering helpers for spliced-callee frame chains, call-outs, releases, loops, and resuming exits."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            deps: DepsTracker,
            locks: ArrayLocks,
            mat: ValueMaterializer,
            frames: FrameSync,
            exc: ExceptionPads,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._deps = deps
        self._locks = locks
        self._mat = mat
        self._frames = frames
        self._exc = exc
        self._shared_exits: dict[ta.Any, tuple[str, FrameState, CalleeFrame, tuple[Value, ...], bool]] = {}
        self._emitted_exits: set[str] = set()

    def shared_exit_label(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            caller_drops: tuple[Value, ...],
            *,
            vm_fo_handled: bool = False,
    ) -> str:
        mir = self._mir
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window
        owned_win = tuple(
            entry.value.number
            for entry in state.stack[base:]
            if (
                entry.owned and
                not entry.dup and
                entry.value.rep is Rep.REF and
                (
                    (isinstance(entry.value, VirtualRecord) and bool(entry.value.owned_mask)) or
                    type(entry.value) not in NO_RELEASE_VALUE_OPS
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
                if (
                    entry.owned and
                    not entry.dup and
                    isinstance(entry.value, VirtualRecord) and
                    bool(entry.value.owned_mask)
                )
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
            lbl = mir.cont(cold=True)
            self._shared_exits[key] = (lbl, state, outermost, caller_drops, vm_fo_handled)
            return lbl
        return existing[0]

    def _emit_raised_window_cleanup(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            caller_drops: tuple[Value, ...],
            *,
            skip_bound_method: bool = False,
    ) -> None:
        mir = self._mir
        b = mir.b
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window
        no_rel = NO_RELEASE_STATIC_OPS if skip_bound_method else NO_RELEASE_VALUE_OPS
        seen_vr: set[int] = set()
        closed_vals: set[int] = set()

        def close_vr(v: Value) -> None:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                seen_vr.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))
                        closed_vals.add(id(a))

        for _, v in state.pending:
            close_vr(v)

        for entry in state.stack[:base]:
            if entry.owned and not entry.dup:
                close_vr(entry.value)

        for entry in state.stack[base:]:
            v = entry.value
            if entry.owned and not entry.dup and isinstance(v, VirtualRecord) and v.owned_mask:
                close_vr(v)
            elif (
                entry.owned and
                not entry.dup and
                v.rep is Rep.REF and
                type(v) not in no_rel and
                (not skip_bound_method or not isinstance(v, VirtualBoundMethod))
            ):
                b.sr_xclose(mir.val(v))
                closed_vals.add(id(v))

        for v in caller_drops:
            if id(v) not in closed_vals:
                b.sr_xclose(mir.val(v))

        b.jmp(self._exc.raised(call, state, taken=window, vrs_closed=True, drops_closed=True))

    def emit_shared_exits(self) -> None:
        """Emit deduplicated cold resumed-exit tails shared across all exits of each outermost spliced call site."""

        mir = self._mir
        b = mir.b
        for lbl, state, outermost, caller_drops, vm_fo_handled in list(self._shared_exits.values()):
            if lbl in self._emitted_exits:
                continue
            self._emitted_exits.add(lbl)
            call = state.instr
            window = outermost.window
            b.block(lbl, cold=True)
            result = b.load(check.not_none(mir.resumed_home), ty=Ty.L)
            raised = mir.cont(cold=True)
            if (
                mir.fl_state is None and
                state.pending and
                not isinstance(outermost.resumed.term, Leave) and
                call.opinfo.pushes(call.oparg) in (0, 1)
            ):
                if vm_fo_handled:
                    not_deopt = mir.cont(cold=True)
                    b.jnz(b.cmp('ceql', result, DEOPT_SENTINEL, ty=Ty.W), mir.ret_deopt_label(), not_deopt)
                    b.block(not_deopt, cold=True)
                    b.jnz_nonnull(result, mir.label(outermost.resumed), raised)
                else:
                    ret_chk = mir.cont(cold=True)
                    fo_leave = mir.cont(cold=True)
                    b.jnz_nonnull(result, ret_chk, raised)
                    b.block(ret_chk, cold=True)
                    frame_obj = b.load(b.add(mir.caller_frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
                    b.jnz_nonnull(frame_obj, fo_leave, mir.label(outermost.resumed))
                    b.block(fo_leave, cold=True)
                    for v in caller_drops:
                        b.sr_xclose(mir.val(v))
                    if call.opinfo.pushes(call.oparg) == 1:
                        self._frames.emit_leave_after_op(
                            call,
                            state,
                            window,
                            (b.sr_steal(result),),
                            taken=False,
                            drops_closed=True,
                        )
                    else:
                        b.sr_xclose(b.sr_steal(result))
                        self._frames.emit_leave_after_op(
                            call,
                            state,
                            window,
                            (),
                            taken=False,
                            drops_closed=True,
                        )
            else:
                b.jnz_nonnull(result, mir.label(outermost.resumed), raised)
            b.block(raised, cold=True)
            self._emit_raised_window_cleanup(state, outermost, caller_drops)

    def _own(self, v: Value) -> MirValue:
        """A reference to what `v` is, for a frame to own: a new one to an object, a machine number's own object."""

        mir = self._mir
        mat = self._mat
        if is_virtual_value(v):
            return mat.materialize_virtual(v)
        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            return mir.b.sr_steal(mat.box(mir.val(v), v.rep))
        if v.rep is Rep.BOOL:
            return mir.bool_ref(mir.val(v))
        if isinstance(v, Null):
            return mir.b.sr_null()

        # A call window's self/kwargs slot can hold runtime PyStackRef_NULL through a Phi or generic LOAD_ATTR.
        # `_own` runs exclusively in cold resuming/deopt stubs: one helper call avoids expanding hot refcount blocks.
        return check.not_none(mir.b.call(self._assets.helper('ll_sr_new_nullable'), [(Ty.L, mir.obj(v))], ty=Ty.L))

    def _push_form(self, v: Value, extras: list[MirValue]) -> tuple[MirValue, MirValue | None]:
        """A stackref to pass in `values[]` to `hir_push_callee`, plus a temporary boxed ref to close after."""

        mir = self._mir
        mat = self._mat
        if isinstance(v, VirtualEmptyDict):
            return MirConst(_VIRT_EMPTY_DICT), None

        if isinstance(v, VirtualTuple):
            if (
                1 <= len(v.args) <= 2 and
                all(
                    a.rep is Rep.REF and
                    type(a) not in VIRTUAL_VALUE_OPS
                    for a in v.args
                )
            ):
                for a in v.args:
                    extras.append(mir.val(a))
                return MirConst(_VIRT_TUPLE1 if len(v.args) == 1 else _VIRT_TUPLE2), None

            ref = mat.materialize_virtual(v)
            return ref, ref

        if isinstance(v, (VirtualBoundMethod, VirtualFunc, VirtualRecord, VirtualList, VirtualDict)):
            ref = mat.materialize_virtual(v)
            return ref, ref

        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            ref = mir.b.sr_steal(mat.box(mir.val(v), v.rep))
            return ref, ref

        if v.rep is Rep.BOOL:
            return mir.bool_ref(mir.val(v)), None
        if isinstance(v, Null):
            return mir.b.sr_null(), None
        return mir.val(v), None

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
        mir = self._mir
        b = mir.b
        home = check.not_none(mir.callee_home)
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
            self._assets.helper('hir_push_callee'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, prev),
                (Ty.L, b.copy(id(cf.func))),
                (Ty.L, home),
                (Ty.L, ScalarConst(shape)),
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
            virt_ctors: ta.Sequence[MirValue | None] | None = None,
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        b = mir.b
        home = check.not_none(mir.callee_home)
        has_ctors = any(cf.ctor_inst is not None for cf in chain)
        stride = 2 if has_ctors else 1
        active_ctors = [cf.ctor_inst for cf in chain if cf.ctor_inst is not None]
        b.call(assets.helper('hir_own_pushed'), [(Ty.L, mir.caller_frame), (Ty.L, ck_frame)], ty=None)
        callee_drops, _ = mir.resumed_liveness.split_drops(state, chain[0])
        skipped: set[int] = set()
        for v in callee_drops:
            if any(v is ci for ci in active_ctors) and id(v) not in skipped:
                skipped.add(id(v))
            else:
                b.sr_xclose(mir.val(v))

        for level, cf in enumerate(reversed(chain)):
            if level == 0 and leaf_start:
                raw = -1

            elif level == 0 and leaf_offset is not None:
                raw = leaf_offset

            else:
                raw = packed_next_offset(cf)

            b.store(ScalarConst(raw), b.add(home, 8 * level * stride), ty=Ty.L)
            if has_ctors:
                orig_idx = len(chain) - 1 - level
                if cf.ctor_inst is None:
                    ci_word: MirValue = MirConst(0)
                elif virt_ctors is not None and orig_idx < len(virt_ctors) and virt_ctors[orig_idx] is not None:
                    ci_word = b.sr_as_obj_steal(check.not_none(virt_ctors[orig_idx]))
                elif is_virtual_value(cf.ctor_inst):
                    ci_word = b.sr_as_obj_steal(self._mat.materialize_virtual(cf.ctor_inst))
                else:
                    ci_word = b.sr_as_obj_steal(mir.val(cf.ctor_inst))
                b.store(ci_word, b.add(home, 8 * (level * stride + 1)), ty=Ty.L)

        return check.not_none(b.call(
            assets.helper('hir_finish_pushed'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.caller_frame),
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
        mir = self._mir
        b = mir.b
        call = state.instr
        window = outermost.window
        for tmp in callee_temps:
            b.sr_close(tmp)

        callee_drops, caller_drops = mir.resumed_liveness.split_drops(state, outermost)
        if not dropped:
            for v in callee_drops:
                b.sr_xclose(mir.val(v))

        if not made:
            lbl = self.shared_exit_label(state, outermost, caller_drops, vm_fo_handled=False)
            b.store(result, check.not_none(mir.resumed_home), ty=Ty.L)
            b.jmp(lbl)
            return

        returned, raised = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz_nonnull(result, returned, raised)
        b.block(raised, cold=True)
        self._emit_raised_window_cleanup(state, outermost, caller_drops, skip_bound_method=True)
        b.block(returned, cold=True)
        if (
                mir.fl_state is None and
                state.pending and
                not isinstance(outermost.resumed.term, Leave) and
                call.opinfo.pushes(call.oparg) in (0, 1)
        ):
            fo_leave = mir.cont(cold=True)
            fo_ok = mir.cont(cold=True)
            frame_obj = b.load(b.add(mir.caller_frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
            b.block(fo_leave, cold=True)
            for v in caller_drops:
                b.sr_xclose(mir.val(v))
            if call.opinfo.pushes(call.oparg) == 1:
                self._frames.emit_leave_after_op(
                    call,
                    state,
                    window,
                    (b.sr_steal(result),),
                    taken=False,
                    drops_closed=True,
                )
            else:
                b.sr_xclose(b.sr_steal(result))
                self._frames.emit_leave_after_op(call, state, window, (), taken=False, drops_closed=True)
            b.block(fo_ok, cold=True)
        for form in made:
            b.sr_close(form)  # (the stack's machine numbers stay machine numbers, where the code goes on)
        b.store(result, check.not_none(mir.resumed_home), ty=Ty.L)
        b.jmp(mir.label(outermost.resumed))

    def begin_call_out(
            self,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
            aside: bool = False,
            saved_exc: MirValue | None = None,
    ) -> None:
        mir = self._mir
        addr = self._addr
        mat = self._mat
        frames = self._frames
        b = mir.b
        chain = check.not_none(state.callee).chain()
        outermost = chain[0]
        base = len(state.stack) - outermost.window
        mat.begin_virt_cache()
        try:
            objects = frames.flush(state)
            made: list[MirValue] = []
            for depth, entry in enumerate(state.stack[:base]):
                if frames.held.get(mir.nlp + depth) != entry:
                    form = mat.frame_form(entry, objects)
                    b.store(form, addr.slot(mir.nlp + depth), ty=Ty.L)
                    if (
                        entry.dup or
                        (
                            entry.local is None and
                            (
                                entry.value.rep in (Rep.INT, Rep.FLOAT) or
                                type(entry.value) in VIRTUAL_STATIC_VALUE_OPS
                            )
                        )
                    ):
                        made.append(form)

            if not aside:
                frames.forget_from(base)
            addr.set_sp(base)
            mat.materialize_viter_slots(state, limit=base, sliced_only=True)
            b.set_instr_ptr(state.instr.offset)
            prev: MirValue = mir.caller_frame
            callee_temps: list[MirValue] = []
            virt_ctors: list[MirValue | None] = []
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
                ok, fail = mir.cont(cold=in_cold), mir.cont(cold=True)
                b.jnz_nonnull(pushed, ok, fail)
                b.block(fail, cold=True)
                if saved_exc is not None:
                    b.sr_xclose(b.sr_steal(saved_exc))

                if idx == 0:
                    self._emit_resumed_exit(state, outermost, MirConst(0), made, callee_temps)
                else:
                    unwound = self._finish_pushed(
                        state,
                        prev,
                        chain[:idx],
                        MirConst(0),
                        virt_ctors=virt_ctors,
                    )
                    self._emit_resumed_exit(state, outermost, unwound, made, callee_temps, dropped=True)

                b.block(ok, cold=in_cold)
                if cf.ctor_inst is not None and is_virtual_value(cf.ctor_inst):
                    virt_ctors.append(mat.materialize_virtual(cf.ctor_inst))
                else:
                    virt_ctors.append(None)
                prev = pushed
        finally:
            mat.end_virt_cache()

        ck_lp = b.add(prev, _OBJ.frame_localsplus_offset)
        ck_nlp = code_nlocalsplus(chain[-1].func.__code__)
        mir.active_callee = ActiveCallee(
            state=state,
            chain=chain,
            ck_frame=prev,
            ck_lp=ck_lp,
            ck_nlp=ck_nlp,
            made=made,
            callee_temps=callee_temps,
            virt_ctors=tuple(virt_ctors),
            has_virt=chain_has_virt,
        )

    def end_call_out(self, op: Op, out: MirValue | None) -> None:
        mir = self._mir
        ac = check.not_none(mir.active_callee)
        mir.active_callee = None
        b = mir.b
        state = ac.state
        chain = ac.chain
        outermost = chain[0]
        check_breaker = 1 if isinstance(op, (Call, CallGetter)) else 0
        flags = check_breaker | (0 if mir.graph.observed else 2) | (4 if ac.has_virt else 0)
        cont = mir.cont()
        cold = mir.cont(cold=True)
        if mir.sides == mir.force_side:
            b.jmp(cold)
        else:
            left = check.not_none(b.call(
                self._assets.helper('hir_leave_callee'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.caller_frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, mir.entry_breaker),
                    (Ty.W, MirConst(flags)),
                ],
                ty=Ty.W,
            ))
            b.jnz(left, cold, cont)

        mir.sides += 1

        finished = mir.cont(cold=True)
        b.block(cold, cold=True)
        res_arg: MirValue
        if op.rep is None:
            res_arg = MirConst(_NO_RESULT)

        elif op.rep is Rep.BOOL:
            res_arg = b.sr_as_obj_steal(mir.bool_ref(check.not_none(out)))

        else:
            res_arg = b.sr_as_obj_steal(check.not_none(out))

        res_cold = self._finish_pushed(
            state,
            ac.ck_frame,
            chain,
            res_arg,
            pops=ac.pops,
            flags=check_breaker,
            virt_ctors=ac.virt_ctors,
        )
        b.store(res_cold, check.not_none(mir.resumed_home), ty=Ty.L)
        b.jmp(finished)

        if ac.raised_label is not None:
            b.block(ac.raised_label, cold=True)
            res_exc = self._finish_pushed(state, ac.ck_frame, chain, MirConst(0), virt_ctors=ac.virt_ctors)
            b.store(res_exc, check.not_none(mir.resumed_home), ty=Ty.L)
            b.jmp(finished)

        b.block(finished, cold=True)
        final_res = b.load(check.not_none(mir.resumed_home), ty=Ty.L)
        self._emit_resumed_exit(state, outermost, final_res, ac.made, ac.callee_temps, dropped=True)

        b.block(cont)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        for vc in ac.virt_ctors:
            if vc is not None:
                b.sr_close(vc)

    def emit_pure_callee_raised(self, instr: DecodedInstr, state: FrameState) -> None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        self._locks.emit_unlock_all_array_locks()
        exc = check.not_none(b.call(assets.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        self.begin_call_out(state, aside=True, saved_exc=exc)
        ac = check.not_none(mir.active_callee)
        mir.active_callee = None
        outermost = ac.chain[0]
        b.call(assets.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        res_exc = self._finish_pushed(state, ac.ck_frame, ac.chain, MirConst(0), virt_ctors=ac.virt_ctors)
        self._emit_resumed_exit(state, outermost, res_exc, ac.made, ac.callee_temps, dropped=True)

    def callee_periodic(
            self,
            instr: DecodedInstr,
            state: FrameState,
            cont: str,
            *,
            deopt_on_pending: bool = False,
    ) -> None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        self.begin_call_out(state, aside=True)
        ac = check.not_none(mir.active_callee)
        mir.active_callee = None
        outermost = ac.chain[0]
        periodic_sym = 'll_check_periodic_no_python' if deopt_on_pending else 'll_check_periodic'
        pm_sym = f'pm_all_{periodic_sym}'
        use_pm = assets.can_resolve_helper(pm_sym)
        went = check.not_none(b.call(
            assets.helper(pm_sym if use_pm else periodic_sym),
            [(Ty.L, mir.tstate), (Ty.L, ac.ck_frame)],
            ty=Ty.L,
            cc=CC_PRESERVE_ALL if use_pm else CC_DEFAULT,
        ))
        checked, raised_lbl, hand_over, go_on = (
            mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True))
        b.jnz_nonnull(went, checked, raised_lbl)
        b.block(raised_lbl, cold=True)
        self._locks.emit_unlock_all_array_locks()
        res_exc = self._finish_pushed(state, ac.ck_frame, ac.chain, MirConst(0), virt_ctors=ac.virt_ctors)
        self._emit_resumed_exit(state, outermost, res_exc, ac.made, ac.callee_temps, dropped=True)
        b.block(checked, cold=True)
        b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), hand_over, go_on)
        b.block(go_on, cold=True)
        back_lbl = mir.cont(cold=True)
        if mir.sides == mir.force_side:
            b.jmp(hand_over)
        else:
            left = check.not_none(b.call(
                assets.helper('hir_leave_callee'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.caller_frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, mir.entry_breaker),
                    (Ty.W, MirConst((0 if mir.graph.observed else 2) | (4 if ac.has_virt else 0))),
                ],
                ty=Ty.W,
            ))
            b.jnz(left, hand_over, back_lbl)

        mir.sides += 1
        b.block(back_lbl, cold=True)
        self._deps.emit_deps_cold_check(hand_over)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        for vc in ac.virt_ctors:
            if vc is not None:
                b.sr_close(vc)
        b.jmp(cont)
        b.block(hand_over, cold=True)
        self._locks.emit_unlock_all_array_locks()
        res_cold = self._finish_pushed(
            state,
            ac.ck_frame,
            ac.chain,
            MirConst(_NO_RESULT),
            leaf_offset=instr.resume_offset,
            virt_ctors=ac.virt_ctors,
        )
        self._emit_resumed_exit(state, outermost, res_cold, ac.made, ac.callee_temps, dropped=True)

    def _emit_note_resume(self, callee: CalleeFrame, outermost: CalleeFrame) -> None:
        if outermost.quiet:
            return
        mir = self._mir
        # (counted as a leave of this code is, at the call - until the engine has held the count against
        # the site's executions and kept the splice: docs/81; also credit the spliced callee's own site
        # so cold-branch / guard exits inside spliced bodies propagate despecialization cleanly, except
        # under synthetic `Forcing` test builds so forced leaves do not pollute shared callee states!)
        callee_sa = 0 if mir.is_forced else _rt.code_state_addr(callee.func.__code__)
        mir.b.call(
            self._assets.helper('hir_note_resume'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.caller_frame),
                (Ty.L, mir.b.copy(callee_sa) if callee_sa else MirConst(0)),
                (Ty.W, MirConst(callee.instr.offset if callee_sa else 0)),
            ],
            ty=None,
        )

    def _emit_replay_compare(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            made_window: list[MirValue],
            made: list[MirValue],
            base: int,
            window: int,
    ) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        call = state.instr
        check.state(window == 2)
        cmp_res = check.not_none(b.call(
            assets.helper('PyObject_RichCompare'),
            [
                (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                (Ty.W, MirConst(call.oparg >> 5)),
            ],
            ty=Ty.L,
        ))
        b.call(assets.helper('ll_close_slots'), [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))], ty=None)
        addr.set_sp(base)
        if not (call.oparg & 16):
            return cmp_res

        ok_cmp, bad_cmp = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz_nonnull(cmp_res, ok_cmp, bad_cmp)
        b.block(bad_cmp, cold=True)
        self._emit_resumed_exit(state, outermost, MirConst(0), made)
        b.block(ok_cmp, cold=True)
        truth = check.not_none(b.call(assets.helper('PyObject_IsTrue'), [(Ty.L, cmp_res)], ty=Ty.W))
        b.call(assets.helper('Py_DecRef'), [(Ty.L, cmp_res)], ty=None)
        good_t, err_t = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), err_t, good_t)
        b.block(err_t, cold=True)
        self._emit_resumed_exit(state, outermost, MirConst(0), made)
        b.block(good_t, cold=True)
        true_lbl, false_lbl = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(truth, true_lbl, false_lbl)
        b.block(true_lbl, cold=True)
        self._emit_resumed_exit(state, outermost, b.copy(id(True)), made)
        b.block(false_lbl, cold=True)
        self._emit_resumed_exit(state, outermost, b.copy(id(False)), made)
        return None

    def _emit_replay_contains(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            made_window: list[MirValue],
            made: list[MirValue],
            base: int,
            window: int,
    ) -> None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        call = state.instr
        check.state(window == 2)
        present = check.not_none(b.call(
            assets.helper('PySequence_Contains'),
            [
                (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                (Ty.L, b.sr_as_obj_borrow(made_window[0])),
            ],
            ty=Ty.W,
        ))
        b.call(assets.helper('ll_close_slots'), [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))], ty=None)
        addr.set_sp(base)
        good_c, err_c = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(b.cmp('csltw', present, 0, ty=Ty.W), err_c, good_c)
        b.block(err_c, cold=True)
        self._emit_resumed_exit(state, outermost, MirConst(0), made)
        b.block(good_c, cold=True)
        flag = b.cmp('cnew', present, 0, ty=Ty.W)
        if call.oparg & 1:
            flag = b.cmp('ceqw', flag, 0, ty=Ty.W)
        true_lbl, false_lbl = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(flag, true_lbl, false_lbl)
        b.block(true_lbl, cold=True)
        self._emit_resumed_exit(state, outermost, b.copy(id(True)), made)
        b.block(false_lbl, cold=True)
        self._emit_resumed_exit(state, outermost, b.copy(id(False)), made)

    def _emit_replay_getter(
            self,
            state: FrameState,
            outermost: CalleeFrame,
            made_window: list[MirValue],
            base: int,
            window: int,
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        call = state.instr
        check.state(
            (call.opinfo.name == 'LOAD_ATTR' and window == 1) or
            (call.opinfo.name == 'LOAD_SUPER_ATTR' and window == 3),
        )
        entered_through = _rt.code_state_addr(outermost.func.__code__)
        if call.opinfo.name == 'LOAD_SUPER_ATTR':
            check.state(bool(entered_through))
            b.call(assets.helper('ll_close_slots'), [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(2))], ty=None)
            me_sr = b.load(addr.slot(mir.nlp + base + 2), ty=Ty.L)
            b.store(b.sr_null(), addr.slot(mir.nlp + base + 2), ty=Ty.L)
            b.store(me_sr, addr.slot(mir.nlp + base), ty=Ty.L)

        if entered_through:
            return check.not_none(b.call(
                assets.helper('ll_call_getter'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.caller_frame),
                    (Ty.L, addr.slot(mir.nlp + base)),
                    (Ty.L, b.copy(id(outermost.func))),
                    (Ty.L, b.copy(entered_through)),
                ],
                ty=Ty.L,
            ))

        result = check.not_none(b.call(
            assets.helper('ll_getattr'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.caller_frame),
                (Ty.L, mir.obj(state.stack[base].value)),
                (Ty.W, MirConst(call.oparg)),
            ],
            ty=Ty.L,
        ))
        b.store(b.sr_null(), addr.slot(mir.nlp + base), ty=Ty.L)
        addr.set_sp(base)
        b.sr_close(made_window[0])
        return result

    def _emit_replay_store_or_binop(
            self,
            opname: str,
            oparg: int,
            made_window: list[MirValue],
            base: int,
            window: int,
    ) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        if opname == 'STORE_ATTR':
            check.state(window == 2)
            rc = check.not_none(b.call(
                assets.helper('PyObject_SetAttr'),
                [
                    (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                    (Ty.L, b.copy(id(mir.names[oparg]))),
                    (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                ],
                ty=Ty.W,
            ))
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))],
                ty=None,
            )
            addr.set_sp(base)
            return b.mul(b.cmp('ceqw', rc, 0, ty=Ty.L), b.copy(id(None)))

        if opname == 'STORE_SUBSCR':
            check.state(window == 3)
            rc = check.not_none(b.call(
                assets.helper('PyObject_SetItem'),
                [
                    (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                    (Ty.L, b.sr_as_obj_borrow(made_window[2])),
                    (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                ],
                ty=Ty.W,
            ))
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))],
                ty=None,
            )
            addr.set_sp(base)
            return b.mul(b.cmp('ceqw', rc, 0, ty=Ty.L), b.copy(id(None)))

        if opname == 'BINARY_OP' and (binop_sym := _RESUMING_BINOPS.get(oparg)) is not None:
            check.state(window == 2)
            result = check.not_none(b.call(
                assets.helper(binop_sym),
                [
                    (Ty.L, b.sr_as_obj_borrow(made_window[0])),
                    (Ty.L, b.sr_as_obj_borrow(made_window[1])),
                ],
                ty=Ty.L,
            ))
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))],
                ty=None,
            )
            addr.set_sp(base)
            return result

        return None

    def _emit_replay_undone_call(
            self,
            state: FrameState,
            callee: CalleeFrame,
            outermost: CalleeFrame,
            made: list[MirValue],
            base: int,
            window: int,
    ) -> None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        call = state.instr
        tstate, frame = mir.tstate, mir.caller_frame
        made_window = [self._own(entry.value) for entry in state.stack[base:]]
        for at, ref in enumerate(made_window):
            b.store(ref, addr.slot(mir.nlp + base + at), ty=Ty.L)
        addr.set_sp(len(state.stack))
        self._emit_note_resume(callee, outermost)

        opname = call.opinfo.name
        result: MirValue
        if opname == 'CALL':
            result = check.not_none(b.call(
                assets.helper('rt_call_py'),
                [(Ty.L, tstate), (Ty.L, frame), (Ty.L, addr.slot(mir.nlp + base)), (Ty.W, MirConst(call.oparg))],
                ty=Ty.L,
            ))

        elif opname == 'CALL_KW':
            result = check.not_none(b.call(
                assets.helper('rt_call_kw_py'),
                [(Ty.L, tstate), (Ty.L, frame), (Ty.L, addr.slot(mir.nlp + base)), (Ty.W, MirConst(call.oparg))],
                ty=Ty.L,
            ))

        elif opname == 'CALL_FUNCTION_EX':
            result = check.not_none(b.call(
                assets.helper('rt_call_function_ex'),
                [(Ty.L, tstate), (Ty.L, frame), (Ty.L, addr.slot(mir.nlp + base))],
                ty=Ty.L,
            ))
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(mir.nlp + base)), (Ty.L, MirConst(window))],
                ty=None,
            )
            addr.set_sp(base)

        elif (sb_res := self._emit_replay_store_or_binop(opname, call.oparg, made_window, base, window)) is not None:
            result = sb_res

        elif opname == 'COMPARE_OP':
            cmp_out = self._emit_replay_compare(state, outermost, made_window, made, base, window)
            if cmp_out is None:
                return
            result = cmp_out

        elif opname == 'CONTAINS_OP':
            self._emit_replay_contains(state, outermost, made_window, made, base, window)
            return

        else:
            result = self._emit_replay_getter(state, outermost, made_window, base, window)

        self._emit_resumed_exit(state, outermost, result, made)

    def _emit_push_done_chain(
            self,
            state: FrameState,
            callee: CalleeFrame,
            chain: list[CalleeFrame],
            outermost: CalleeFrame,
            base: int,
            made: list[MirValue],
    ) -> None:
        mir = self._mir
        b = mir.b
        self._addr.set_sp(base)
        self._emit_note_resume(callee, outermost)
        prev: MirValue = mir.caller_frame
        callee_temps: list[MirValue] = []
        for idx, cf in enumerate(chain):
            off = cf.instr.resume_offset if idx == len(chain) - 1 else cf.instr.offset
            pushed, _ = self._push_callee_frame(prev, cf, off, temps_out=callee_temps)
            ok, fail = mir.cont(cold=True), mir.cont(cold=True)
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

    def emit_resuming(
            self,
            label: str,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: tuple[int, int, int, int] | None,
    ) -> None:
        mir = self._mir
        addr = self._addr
        mat = self._mat
        b = mir.b
        callee = check.not_none(state.callee)
        chain = callee.chain()
        outermost = chain[0]
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window

        b.heading('hir (way out)', here=False)
        b.block(label, cold=True)
        self._locks.emit_unlock_all_array_locks()
        mat.begin_virt_cache()
        try:
            objects = self._frames.flush(state)
            made: list[MirValue] = []  # the objects made of the stack's machine numbers, for as long as the callee runs
            for depth, entry in enumerate(state.stack[:base]):
                if held.get(mir.nlp + depth) != entry:
                    form = mat.frame_form(entry, objects)
                    b.store(form, addr.slot(mir.nlp + depth), ty=Ty.L)
                    if (
                        entry.dup or
                        (
                            entry.local is None and
                            (
                                entry.value.rep in (Rep.INT, Rep.FLOAT) or
                                type(entry.value) in VIRTUAL_STATIC_VALUE_OPS
                            )
                        )
                    ):
                        made.append(form)

            b.set_instr_ptr(call.offset)
            mat.materialize_viter_slots(state, limit=base, sliced_only=True)
            if refill is not None:
                globals_addr, builtins_addr, name_addr, cell = refill
                addr.set_sp(base)
                b.call(
                    self._assets.helper('rt_global_watch_refill_in'),
                    [
                        (Ty.L, b.copy(globals_addr)),
                        (Ty.L, b.copy(builtins_addr)),
                        (Ty.L, MirConst(name_addr)),
                        (Ty.L, MirConst(cell)),
                    ],
                    ty=None,
                )

            if not callee.done:
                self._emit_replay_undone_call(state, callee, outermost, made, base, window)
                return

            self._emit_push_done_chain(state, callee, chain, outermost, base, made)
        finally:
            mat.end_virt_cache()

    def release_in_body(self, op: Release, *, leave: bool) -> None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        state = check.not_none(op.state)
        ref = mir.val(op.args[0])
        slow = mir.cont(cold=True)
        cont = mir.cont()
        if leave or mir.sides == mir.force_side:
            b.jmp(slow)
        else:
            emit_close_if_nofin(mir, assets, ref, slow, cont, val_type=release_val_type(op.args[0]))

        mir.sides += 1

        b.block(slow, cold=True)
        self.begin_call_out(state, aside=True)
        ac = check.not_none(mir.active_callee)
        mir.active_callee = None
        outermost = ac.chain[0]
        b.sr_xclose(ref)
        if leave or op.quiet:
            for other in op.args[1:]:
                b.sr_xclose(mir.val(other))
            res_cold = self._finish_pushed(
                state,
                ac.ck_frame,
                ac.chain,
                MirConst(_NO_RESULT),
                virt_ctors=ac.virt_ctors,
            )
            self._emit_resumed_exit(state, outermost, res_cold, ac.made, ac.callee_temps, dropped=True)
            b.block(cont)
            return

        left_lbl, back_lbl = mir.cont(cold=True), mir.cont(cold=True)
        went = check.not_none(b.call(
            assets.helper('hir_leave_callee'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, mir.caller_frame),
                (Ty.L, ac.ck_frame),
                (Ty.L, mir.entry_breaker),
                (Ty.W, MirConst((0 if mir.graph.observed else 2) | (4 if ac.has_virt else 0))),
            ],
            ty=Ty.W,
        ))
        b.jnz(went, left_lbl, back_lbl)

        b.block(left_lbl, cold=True)
        for other in op.args[1:]:
            b.sr_xclose(mir.val(other))
        res_cold = self._finish_pushed(
            state,
            ac.ck_frame,
            ac.chain,
            MirConst(_NO_RESULT),
            virt_ctors=ac.virt_ctors,
        )
        self._emit_resumed_exit(state, outermost, res_cold, ac.made, ac.callee_temps, dropped=True)
        b.block(back_lbl, cold=True)
        self._deps.emit_deps_cold_check(left_lbl)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        for vc in ac.virt_ctors:
            if vc is not None:
                b.sr_close(vc)
        b.jmp(cont)
        b.block(cont)

    def _emit_for_iter_callee_branch_exit(
            self,
            state: FrameState,
            ac: ActiveCallee,
            *,
            finish_result: MirValue,
            leaf_offset: int,
            target_lbl: str,
    ) -> None:
        mir = self._mir
        b = mir.b
        outermost = ac.chain[0]
        cold_lbl, back_lbl = mir.cont(cold=True), mir.cont()

        if mir.sides == mir.force_side:
            b.jmp(cold_lbl)
        else:
            went = check.not_none(b.call(
                self._assets.helper('hir_leave_callee'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.caller_frame),
                    (Ty.L, ac.ck_frame),
                    (Ty.L, mir.entry_breaker),
                    (Ty.W, MirConst((0 if mir.graph.observed else 2) | (4 if ac.has_virt else 0))),
                ],
                ty=Ty.W,
            ))
            b.jnz(went, cold_lbl, back_lbl)

        mir.sides += 1
        b.block(cold_lbl, cold=True)
        res = self._finish_pushed(
            state,
            ac.ck_frame,
            ac.chain,
            finish_result,
            leaf_offset=leaf_offset,
            virt_ctors=ac.virt_ctors,
        )
        self._emit_resumed_exit(state, outermost, res, ac.made, ac.callee_temps, dropped=True)

        b.block(back_lbl)
        self._deps.emit_deps_cold_check(cold_lbl)
        for form in ac.made:
            b.sr_close(form)
        for tmp in ac.callee_temps:
            b.sr_close(tmp)
        for vc in ac.virt_ctors:
            if vc is not None:
                b.sr_close(vc)
        b.jmp(target_lbl)

    def for_iter_callee(self, term: ForIter) -> None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        state = term.state
        callee = check.not_none(state.callee)
        iter_val = mir.val(callee.stack[-2].value)
        iter_home = check.not_none(mir.iter_home)
        iter_idx_home = check.not_none(mir.iter_idx_home)
        exhausted, body = mir.label(term.exhausted), mir.label(term.body)

        def callee_generic(iter_ref: MirValue) -> None:
            self.begin_call_out(state, aside=True)
            ac = check.not_none(mir.active_callee)
            mir.active_callee = None
            outermost = ac.chain[0]
            b.store(b.sr_null(), iter_idx_home, ty=Ty.L)
            helper = FOR_ITER_STUB if term.kind == 'generator' and assets.has_helper(FOR_ITER_STUB) else 'll_for_iter'
            next_o = check.not_none(b.call(
                assets.helper(helper),
                [(Ty.L, mir.tstate), (Ty.L, ac.ck_frame), (Ty.L, iter_ref), (Ty.L, iter_idx_home)],
                ty=Ty.L,
            ))
            got, no_next = mir.cont(), mir.cont()
            b.jnz_nonnull(next_o, got, no_next)

            b.block(got)
            b.store(b.sr_steal(next_o), iter_home, ty=Ty.L)
            self._emit_for_iter_callee_branch_exit(
                state,
                ac,
                finish_result=next_o,
                leaf_offset=term.body_at.resume_offset,
                target_lbl=body,
            )

            b.block(no_next)
            err = check.not_none(b.call(assets.helper('ll_err_occurred'), [(Ty.L, mir.tstate)], ty=Ty.L))
            raised_lbl, gone = mir.cont(cold=True), mir.cont()
            b.jnz_nonnull(err, raised_lbl, gone)
            b.block(raised_lbl, cold=True)
            res_exc = self._finish_pushed(state, ac.ck_frame, ac.chain, MirConst(0), virt_ctors=ac.virt_ctors)
            self._emit_resumed_exit(state, outermost, res_exc, ac.made, ac.callee_temps, dropped=True)

            b.block(gone)
            self._emit_for_iter_callee_branch_exit(
                state,
                ac,
                finish_result=MirConst(_NO_RESULT),
                leaf_offset=term.exhausted_at.resume_offset,
                target_lbl=exhausted,
            )

        for_iter(
            mir,
            assets,
            self._addr,
            self._deps,
            self._locks,
            self._mat,
            Step(
                instr=term.instr,
                depth=term.instr.stack_depth,
                exhausted=exhausted,
                body=body,
                exhausted_at=term.exhausted_at,
                body_at=term.body_at,
                kind=term.kind,
                raised=mir.oom(),
                flush=None,
                iter_ref=iter_val,
                idx_slot=iter_idx_home,
                next_slot=iter_home,
                callee_generic=callee_generic,
            ),
        )
