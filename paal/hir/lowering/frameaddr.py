"""
Layer-2 lowering capability: `FrameAddressing` interface and `StandardFrameAddressing` implementation.

Computes physical frame local/stack slot addresses, stack pointer updates, and interpreter hand-over without depending
on boxing, materialization, or deopt sinks (breaking the slot <-> materializer cycle).
"""
import abc

from ...bytecode.decoding import DecodedInstr
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...utils.abstract import Abstract
from .mirstate import MirEmitter


##


_OBJ = object_layout()


class FrameAddressing(Abstract):
    """Pure physical frame slot addressing and stack-pointer manipulation."""

    @property
    @abc.abstractmethod
    def lp(self) -> Temp:
        raise NotImplementedError

    @abc.abstractmethod
    def slot(self, index: int) -> Temp:
        """The address of the frame's slot `index` - a local's, or one of the operand stack's above them."""

        raise NotImplementedError

    @abc.abstractmethod
    def local_slot(self, index: int) -> Temp:
        """The address of the active frame's slot for local (or cell) `index`."""

        raise NotImplementedError

    @abc.abstractmethod
    def stack_slot(self, depth: int) -> Temp:
        """The address of the active frame's slot for the operand stack entry at `depth`."""

        raise NotImplementedError

    @abc.abstractmethod
    def set_frame_sp(self, depth: int) -> None:
        """Set the caller frame's stack pointer to operand-stack `depth` (no-op in frameless mode)."""

        raise NotImplementedError

    @abc.abstractmethod
    def set_sp(self, depth: int) -> None:
        """Set the active frame's stack pointer (callee frame if active, else caller frame) to `depth`."""

        raise NotImplementedError

    @abc.abstractmethod
    def hand_over(self, instr: DecodedInstr) -> None:
        """Hand the caller frame straight back to the interpreter at `instr`."""

        raise NotImplementedError


class StandardFrameAddressing(FrameAddressing):
    """Concrete Layer-2 `FrameAddressing` implementation depending strictly downward on `MirEmitter`."""

    def __init__(self, mir: MirEmitter) -> None:
        super().__init__()

        self._mir = mir
        self._lp: Temp = Temp('lp')

    @property
    def lp(self) -> Temp:
        return self._lp

    def init_framed_lp(self) -> Temp:
        b = self._mir.b
        self._lp = b.localsplus()
        b.fn.meta['localsplus'] = self._lp
        b.fn.meta['nlocalsplus'] = self._mir.nlp
        return self._lp

    def slot(self, index: int) -> Temp:
        mir = self._mir
        if (fl_st := mir.fl_state) is not None:
            return fl_st.slot(index)

        return mir.b.add(self._lp, index * 8)

    def local_slot(self, index: int) -> Temp:
        mir = self._mir
        if (ac := mir.active_callee) is not None:
            return mir.b.add(ac.ck_lp, index * 8)

        return self.slot(index)

    def stack_slot(self, depth: int) -> Temp:
        mir = self._mir
        if (ac := mir.active_callee) is not None:
            return mir.b.add(ac.ck_lp, (ac.ck_nlp + depth) * 8)

        return self.slot(mir.nlp + depth)

    def set_frame_sp(self, depth: int) -> None:
        mir = self._mir
        if mir.fl_state is not None:
            return

        mir.b.set_stacktop(mir.nlp + depth)

    def set_sp(self, depth: int) -> None:
        mir = self._mir
        if (ac := mir.active_callee) is not None:
            b = mir.b
            b.store(
                b.add(ac.ck_lp, (ac.ck_nlp + depth) * 8),
                b.add(ac.ck_frame, _OBJ.frame_stackpointer_offset),
                ty=Ty.L,
            )
            return

        self.set_frame_sp(depth)

    def hand_over(self, instr: DecodedInstr) -> None:
        self.set_frame_sp(instr.stack_depth)
        self._mir.b.set_instr_ptr(instr.resume_offset)
        self._mir.b.ret(DEOPT_SENTINEL)
