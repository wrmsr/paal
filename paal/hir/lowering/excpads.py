"""
Layer-4 lowering capability: `ExceptionPads` interface and `StandardExceptionPads` implementation.

Owns exception-handler landing pads (`PadSpec`), virtual-tuple-iter/owned-virtual-record error trampolines
(`VtiErrTramp`), frameless error trampolines (`FlErrTramp`), traceback recording, and the function's error exit block.
"""
import abc
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...cpy.conventions import ERROR_LABEL
from ...cpy.conventions import ERROR_RAW_LABEL
from ...cpy.layout import object_layout
from ...mir import Ty
from ...mir.nodes import ScalarConst
from ...utils import check
from ...utils.abstract import Abstract
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import viter_owned_ref_args
from ..ir.states import FrameState
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .frameaddr import FrameAddressing
from .lowerrecords import FlErrTramp
from .lowerrecords import PadSpec
from .lowerrecords import VtiErrTramp
from .mirstate import MirEmitter


##


_OBJ = object_layout()


class ExceptionPads(Abstract):
    """Exception landing-pad queueing, traceback emission, and error trampoline generation."""

    @abc.abstractmethod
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
        """The label to jump to when `instr` raises: error exit, or a landing pad into its handler."""

        raise NotImplementedError

    @abc.abstractmethod
    def traceback_here(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def pad_targets(self) -> set[int]:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_all_pads_and_tramps(
            self,
            emit_frameless_throw: ta.Callable[[DecodedInstr, FrameState], None],
    ) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_error_exit(self) -> None:
        raise NotImplementedError


class StandardExceptionPads(ExceptionPads):
    """Concrete Layer-4 `ExceptionPads` depending on `MirEmitter`, `RuntimeAssets`, `FrameAddressing`, `ArrayLocks`."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            locks: ArrayLocks,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._locks = locks
        self._pads: dict[tuple[int, int, int, int, bool, bool], str] = {}
        self._pad_specs: list[PadSpec] = []
        self._vti_err_tramps: list[VtiErrTramp] = []
        self._fl_err_tramps: list[FlErrTramp] = []

    def pad_targets(self) -> set[int]:
        return {p.handler.target for p in self._pad_specs}

    def traceback_here(self) -> None:
        mir = self._mir
        mir.b.call(
            self._assets.helper('ll_traceback_here'),
            [(Ty.L, mir.tstate), (Ty.L, mir.caller_frame)],
            ty=None,
        )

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
        mir = self._mir
        if mir.fl_state is not None:
            tramp = mir.cont(cold=True)
            self._fl_err_tramps.append(FlErrTramp(tramp, instr, state))
            return tramp

        if (ac := mir.active_callee) is not None:
            if ac.raised_label is None:
                ac.raised_label = mir.cont(cold=True)
            return ac.raised_label

        h = instr.handler
        if h is None:
            base_lbl = ERROR_LABEL if traceback else ERROR_RAW_LABEL
            lo_lvl = 0
        else:
            depth = len(state.stack) - taken
            restored = restored and h.lasti
            key = (h.target, h.level, depth, instr.offset if h.lasti and not restored else -1, traceback, restored)
            pad_lbl = self._pads.get(key)
            if pad_lbl is None:
                pad_lbl = self._pads[key] = mir.cont(cold=True)
                self._pad_specs.append(PadSpec(pad_lbl, h, depth, instr.offset, traceback, restored))

            base_lbl = pad_lbl
            lo_lvl = h.level

        base = len(state.stack) - taken
        hi = max(lo_lvl, base)
        vtis = tuple(
            e.value
            for e in state.stack[lo_lvl:hi]
            if isinstance(e.value, (VirtualTupleIter, VirtualZipIter))
        )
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
            tramp = mir.cont(cold=True)
            self._vti_err_tramps.append(VtiErrTramp(tramp, vtis, tuple(owned_vrs), drops, base_lbl))
            return tramp

        return base_lbl

    def _emit_pad(self, pad: PadSpec) -> None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        h = pad.handler
        b.heading('hir (handler)', here=False)
        b.block(pad.label, cold=True)
        self._locks.emit_unlock_all_array_locks()

        base_slot = mir.nlp + h.level
        above = max(0, pad.depth - h.level)
        lasti_unit = (pad.offset // _OBJ.codeunit_size) if (h.lasti and not pad.restored) else 0
        if base_slot < 0x10000 and above < 0x10000 and lasti_unit < (1 << 29):
            packed = (
                base_slot |
                (above << 16) |
                ((1 << 32) if pad.traceback else 0) |
                ((1 << 33) if h.lasti else 0) |
                ((1 << 34) if (h.lasti and pad.restored) else 0) |
                (lasti_unit << 35)
            )
            bc_arg = b.bytecode if (h.lasti and pad.restored) else ScalarConst(0)
            b.call(
                assets.helper('ll_enter_exception_handler'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.caller_frame),
                    (Ty.L, bc_arg),
                    (Ty.L, ScalarConst(packed)),
                ],
                ty=None,
            )
            b.jmp(f'bb{h.target}')
            return

        if pad.traceback:
            self.traceback_here()

        exc = check.not_none(b.call(
            assets.helper('PyErr_GetRaisedException'),
            [],
            ty=Ty.L,
        ))
        if above > 0:
            b.call(
                assets.helper('ll_close_slots'),
                [(Ty.L, addr.slot(base_slot)), (Ty.L, ScalarConst(above))],
                ty=None,
            )

        slot = h.level
        if h.lasti and pad.restored:
            ip = b.load(b.add(mir.caller_frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
            index = b.div(b.sub(ip, b.bytecode), _OBJ.codeunit_size)
            b.store(
                b.add(b.mul(index, _OBJ.stackref_int_scale), _OBJ.stackref_int_tag),
                addr.slot(mir.nlp + slot),
                ty=Ty.L,
            )
            slot += 1

        elif h.lasti:
            b.store(ScalarConst(_OBJ.tag_int(lasti_unit)), addr.slot(mir.nlp + slot), ty=Ty.L)
            slot += 1

        b.store(b.sr_steal(exc), addr.slot(mir.nlp + slot), ty=Ty.L)
        addr.set_frame_sp(slot + 1)
        b.jmp(f'bb{h.target}')

    def emit_all_pads_and_tramps(
            self,
            emit_frameless_throw: ta.Callable[[DecodedInstr, FrameState], None],
    ) -> None:
        mir = self._mir
        assets = self._assets
        b = mir.b

        for pad in self._pad_specs:
            self._emit_pad(pad)

        for vti_rec in self._vti_err_tramps:
            b.block(vti_rec.label, cold=True)
            need_exc = bool(vti_rec.vtis or vti_rec.owned_vrs or vti_rec.drops)
            exc = (
                check.not_none(b.call(assets.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
                if need_exc else None
            )
            for vti in vti_rec.vtis:
                for a in viter_owned_ref_args(vti):
                    b.sr_xclose(mir.val(a))

            for vr in vti_rec.owned_vrs:
                for k, a in enumerate(vr.args[1:]):
                    if vr.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))

            for dv in vti_rec.drops:
                b.sr_xclose(mir.val(dv))

            if exc is not None:
                b.call(assets.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)

            b.jmp(vti_rec.base_label)

        for fl_rec in self._fl_err_tramps:
            b.block(fl_rec.label, cold=True)
            emit_frameless_throw(fl_rec.instr, fl_rec.state)

    def emit_error_exit(self) -> None:
        b = self._mir.b
        b.heading('hir (error exit)', here=False)
        b.block(ERROR_LABEL, cold=True)
        self._locks.emit_unlock_all_array_locks()
        self.traceback_here()
        b.jmp(ERROR_RAW_LABEL)
        b.block(ERROR_RAW_LABEL, cold=True)
        self._locks.emit_unlock_all_array_locks()
        self._locks.emit_free_all_int_lists()
        b.ret(0)
