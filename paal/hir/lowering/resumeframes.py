"""
Spliced-callee frame push/finish mechanics and shared cold resumed-exit tails (`CalleeFramePusher`).

Holds the deduplicated shared-exit registry and `hir_push_callee` / `hir_finish_pushed` emitters, depending
strictly downward on `MirEmitter`, `RuntimeAssets`, `ValueMaterializer`, `FrameSync`, and `ExceptionPads`.
"""
import typing as ta

from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import ScalarConst
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Leave
from ..ir.ops import Null
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualTuple
from ..ir.ops import is_raw_int_list_val
from ..ir.optraits import NO_RELEASE_STATIC_OPS
from ..ir.optraits import NO_RELEASE_VALUE_OPS
from ..ir.optraits import VIRTUAL_VALUE_OPS
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.values import Value
from .assets import RuntimeAssets
from .excpads import ExceptionPads
from .framesync import FrameSync
from .materializer import ValueMaterializer
from .mirstate import MirEmitter


##


# `hir_finish_pushed`'s `result` sentinel (push nothing), `next_offsets` bits (push extra NULL / discard result),
# and `flags` bit (2-word stride carrying per-level ctor_inst pointers).
NO_RESULT = 1
_DISCARD_RESULT = 1 << 29
_PUSH_NULL = 1 << 30
_HAS_CTORS = 2

# Tagged sentinels passed to `hir_push_callee` so VirtualEmptyDict / VirtualTuple(1..2) are served from the
# per-thread C scratch pool with zero inline allocation or `sr_close` at call-out sites.
_VIRT_EMPTY_DICT = 4
_VIRT_TUPLE1 = 8
_VIRT_TUPLE2 = 12

_OBJ = object_layout()


def packed_next_offset(cf: CalleeFrame) -> int:
    """Encode the exact continuation word consumed by `hir_finish_pushed`."""

    if cf.next_offset < 0:
        return -1
    return cf.next_offset | (_PUSH_NULL if cf.push_null else 0) | (_DISCARD_RESULT if cf.discard_result else 0)


class CalleeFramePusher:
    """Pushes and finishes spliced callee frames and emits shared cold resumed-exit tails."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            mat: ValueMaterializer,
            frames: FrameSync,
            exc: ExceptionPads,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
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
            if type(entry.value).__name__ in ('VirtualTupleIter', 'VirtualZipIter')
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
                not is_raw_int_list_val(v) and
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

    def own_value(self, v: Value) -> MirValue:
        """A reference to what `v` is, for a frame to own: a new one to an object, a machine number's own object."""

        mir = self._mir
        mat = self._mat
        if is_virtual_value(v):
            return mat.materialize_virtual(v)
        if is_raw_int_list_val(v):
            return mat.materialize_int_list(v)
        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            return mir.b.sr_steal(mat.box(mir.val(v), v.rep))
        if v.rep is Rep.BOOL:
            return mir.bool_ref(mir.val(v))
        if isinstance(v, Null):
            return mir.b.sr_null()

        # A call window's self/kwargs slot can hold runtime PyStackRef_NULL through a Phi or generic LOAD_ATTR.
        # `own_value` runs exclusively in cold resuming/deopt stubs: one helper call avoids expanding hot refcounts.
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

        if is_raw_int_list_val(v):
            ref = mat.materialize_int_list(v)
            return ref, ref

        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            ref = mir.b.sr_steal(mat.box(mir.val(v), v.rep))
            return ref, ref

        if v.rep is Rep.BOOL:
            return mir.bool_ref(mir.val(v)), None
        if isinstance(v, Null):
            return mir.b.sr_null(), None
        return mir.val(v), None

    def push_callee_frame(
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

    def finish_pushed(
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

    def emit_resumed_exit(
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
