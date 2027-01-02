"""
Layer-6 lowering capability: `CallOutCoordinator` interface and `StandardCallOutCoordinator` implementation.

Coordinates framed/spliced/frameless call-out boundaries, periodic checks inside spliced callees, pure-callee raises,
frameless resume/throw exits, and direct exception landings.
"""
import abc
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ...cpy.layout import object_layout
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Value as MirValue
from ...utils import check
from ...utils.abstract import Abstract
from ..ir.ops import Landing
from ..ir.ops import Op
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import viter_owned_ref_args
from ..ir.states import FrameState
from .assets import RuntimeAssets
from .frameaddr import FrameAddressing
from .frameless import FramelessHelper
from .framelessplan import FRAMELESS_THROW_LEAF
from .framesync import FrameSync
from .guardsink import GuardDeoptSink
from .lowerrecords import is_made_stack_entry
from .materializer import ValueMaterializer
from .mirstate import MirEmitter
from .resuming import CalleeResumer


##


_OBJ = object_layout()
_LL = _rt.get_ll_layout()
_TSTATE_EXC_INFO_OFF: int = _LL['tstate_exc_info_offset']


class CallOutCoordinator(Abstract):
    """Coordinates framed, spliced-callee, and frameless call-outs, resumes, and direct exception landings."""

    @property
    @abc.abstractmethod
    def frameless(self) -> FramelessHelper | None:
        raise NotImplementedError

    @abc.abstractmethod
    def call_out(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
    ) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def call_out_side(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
    ) -> list[MirValue]:
        raise NotImplementedError

    @abc.abstractmethod
    def end_call_out_side(
            self,
            op: Op,
            out: MirValue | None,
            made: ta.Sequence[MirValue],
    ) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def call_out_aside(self, instr: DecodedInstr, state: FrameState) -> list[MirValue]:
        raise NotImplementedError

    @abc.abstractmethod
    def finish_active_callee(self, op: Op, out: MirValue | None) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_pure_callee_raised(self, instr: DecodedInstr, state: FrameState) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def callee_periodic(
            self,
            instr: DecodedInstr,
            state: FrameState,
            cont: str,
            *,
            deopt_on_pending: bool = False,
    ) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_frameless_throw(self, instr: DecodedInstr, state: FrameState) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_leave_or_resume(self, state: FrameState) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def land(
            self,
            landing: Landing,
            state: FrameState,
            *,
            after_call_out: bool = False,
            exc_val: MirValue | None = None,
    ) -> None:
        raise NotImplementedError


class StandardCallOutCoordinator(CallOutCoordinator):
    """Concrete Layer-6 `CallOutCoordinator` composing lower capabilities, `CalleeResumer`, and `FramelessHelper`."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            mat: ValueMaterializer,
            frames: FrameSync,
            guards: GuardDeoptSink,
            resuming: CalleeResumer,
            frameless: FramelessHelper | None,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._mat = mat
        self._frames = frames
        self._guards = guards
        self._resuming = resuming
        self._fl = frameless

    @property
    def frameless(self) -> FramelessHelper | None:
        return self._fl

    def emit_frameless_throw(self, instr: DecodedInstr, state: FrameState) -> None:
        check.not_none(self._fl).emit_resume_exit(
            state,
            offset=instr.offset,
            next_offset=FRAMELESS_THROW_LEAF,
        )

    def finish_active_callee(self, op: Op, out: MirValue | None) -> None:
        if self._mir.active_callee is not None:
            self._resuming.end_call_out(op, out)

    def emit_leave_or_resume(self, state: FrameState) -> None:
        if self._fl is not None:
            self._fl.emit_resume_exit(state)
        else:
            self._mir.b.jmp(self._guards.leave(state))

    def call_out(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
    ) -> None:
        if state.callee is None:
            mir = self._mir
            addr = self._addr
            mat = self._mat
            frames = self._frames
            mat.begin_virt_cache()
            try:
                if pop:
                    objects = frames.flush(state)
                    base = len(state.stack) - pop
                    for depth, entry in enumerate(state.stack[:base]):
                        slot = mir.nlp + depth
                        if frames.held.get(slot) != entry:
                            form = mat.frame_form(entry, objects)
                            mir.b.store(form, addr.slot(slot), ty=Ty.L)
                            frames.held[slot] = entry
                            if is_made_stack_entry(entry):
                                frames.call_out_made.append((slot, entry, form))

                    frames.forget_from(base)
                    addr.set_frame_sp(base)
                else:
                    objects_sync = frames.flush(state) if state.pending else None
                    frames.sync(
                        state,
                        objects_sync,
                        made_out=frames.call_out_made,
                        close_limit=len(state.stack) - take,
                    )
            finally:
                mat.end_virt_cache()

            mir.b.set_instr_ptr(instr.offset)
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

        return self._frames.call_out_side_top(instr, state, take=take, pop=pop)

    def end_call_out_side(
            self,
            op: Op,
            out: MirValue | None,
            made: ta.Sequence[MirValue],
    ) -> None:
        mir = self._mir
        if mir.active_callee is not None:
            self._resuming.end_call_out(op, out)
            return

        for form in made:
            mir.b.sr_close(form)

        held = self._frames.held
        restore_sp = (max(held) - mir.nlp + 1) if held else 0
        self._addr.set_frame_sp(restore_sp)

    def call_out_aside(self, instr: DecodedInstr, state: FrameState) -> list[MirValue]:
        made = self._frames.order_frame(state)
        self._mir.b.set_instr_ptr(instr.offset)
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
        mir = self._mir
        assets = self._assets
        addr = self._addr
        mat = self._mat
        frames = self._frames
        b = mir.b
        if self._fl is not None:
            self._fl.emit_resume_exit(state)
            return

        if not after_call_out:
            objects = frames.flush(state)
            for depth, entry in enumerate(state.stack):
                if frames.held.get(mir.nlp + depth) != entry:
                    b.store(mat.frame_form(entry, objects), addr.slot(mir.nlp + depth), ty=Ty.L)

            addr.set_frame_sp(len(state.stack))
            b.set_instr_ptr(state.instr.offset)

        above = len(state.stack) - landing.level
        if above > 0:
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(mir.nlp + landing.level)), (Ty.L, MirConst(above))],
                ty=None,
            )

        for entry in state.stack[landing.level:]:
            if isinstance(entry.value, (VirtualTupleIter, VirtualZipIter)):
                for a in viter_owned_ref_args(entry.value):
                    b.sr_xclose(mir.val(a))

        if after_call_out:
            mat.close_owned_vrs(state)

        if state.drops:
            addr.set_frame_sp(landing.level)
            for v in state.drops:
                b.sr_xclose(mir.val(v))

        slot = landing.level
        if landing.lasti is not None:
            b.store(MirConst(_OBJ.tag_int(landing.lasti // _OBJ.codeunit_size)), addr.slot(mir.nlp + slot), ty=Ty.L)
            slot += 1

        # Inline `tstate->exc_info->exc_value` load (fast-paths `NULL` -> immortal `None` with zero C calls).
        ei = b.load(b.add(mir.tstate, _TSTATE_EXC_INFO_OFF), ty=Ty.L)
        prev_exc = b.load(ei, ty=Ty.L)
        no_prev, has_prev, got_prev = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz_nonnull(prev_exc, has_prev, no_prev)
        b.block(no_prev)
        none_sr = assets.const(None)
        no_prev_lbl = check.not_none(b.cur_block).label
        b.jmp(got_prev)
        b.block(has_prev, cold=True)
        prev_sr = b.sr_new(prev_exc)
        has_prev_lbl = check.not_none(b.cur_block).label
        b.jmp(got_prev)
        b.block(got_prev)
        handled = b.tmp()
        b.emit(MirPhi(handled, Ty.L, ((no_prev_lbl, none_sr), (has_prev_lbl, prev_sr))))
        b.store(handled, addr.slot(mir.nlp + slot), ty=Ty.L)
        b.store(exc_val if exc_val is not None else assets.const(None), addr.slot(mir.nlp + slot + 1), ty=Ty.L)
        addr.set_frame_sp(slot + 2)
        b.jmp(mir.label(landing.entry))
