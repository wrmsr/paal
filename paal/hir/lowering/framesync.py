"""
Layer-4 lowering capability: `FrameSync` interface and `StandardFrameSync` implementation.

Owns the per-block `held` slot cache, pending `call_out_made` cleanup queue, frame local flushing, operand-stack
synchronization, side call-out framing, and post-op/post-call interpreter leave emission.
"""
import abc
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...cpy.conventions import DEOPT_SENTINEL
from ...mir import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ...utils.abstract import Abstract
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualRecord
from ..ir.ops import is_raw_int_list_val
from ..ir.optraits import NO_RELEASE_STATIC_OPS
from ..ir.optraits import is_virtual_composite
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .arraylocks import ArrayLocks
from .frameaddr import FrameAddressing
from .lowerrecords import CallOutMade
from .lowerrecords import HeldSlots
from .lowerrecords import is_made_stack_entry
from .materializer import ValueMaterializer
from .mirstate import MirEmitter


##


class FrameSync(Abstract):
    """Per-block frame-slot cache (`held`), pending local flush, stack sync, and post-op leave helpers."""

    @property
    @abc.abstractmethod
    def held(self) -> HeldSlots:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def call_out_made(self) -> CallOutMade:
        raise NotImplementedError

    @abc.abstractmethod
    def reset_held(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def drain_call_out_made(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def forget_from(self, depth: int) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def has_held_from(self, depth: int) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def consumed(self, state: FrameState, inputs: int, *, popped: bool = False) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def left(self, depth: int, value: Value, ref: MirValue) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def flush(self, state: FrameState) -> dict[int, MirValue]:
        raise NotImplementedError

    @abc.abstractmethod
    def sync(
            self,
            state: FrameState,
            objects: ta.Mapping[int, MirValue] | None = None,
            *,
            made_out: CallOutMade | None = None,
            close_limit: int | None = None,
    ) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def order_frame(self, state: FrameState) -> list[MirValue]:
        raise NotImplementedError

    @abc.abstractmethod
    def call_out_side_top(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
    ) -> list[MirValue]:
        raise NotImplementedError

    @abc.abstractmethod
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
        raise NotImplementedError

    @abc.abstractmethod
    def emit_leave_after_call(
            self,
            instr: DecodedInstr,
            state: FrameState,
            n_in: int,
            res_obj: MirValue,
            *,
            taken: bool = False,
    ) -> None:
        raise NotImplementedError


class StandardFrameSync(FrameSync):
    """Concrete Layer-4 `FrameSync` depending on `MirEmitter`, `FrameAddressing`, `ValueMaterializer`, `ArrayLocks`."""

    def __init__(
            self,
            mir: MirEmitter,
            addr: FrameAddressing,
            mat: ValueMaterializer,
            locks: ArrayLocks,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._addr = addr
        self._mat = mat
        self._locks = locks
        self._held: HeldSlots = {}
        self._call_out_made: CallOutMade = []

    @property
    def held(self) -> HeldSlots:
        return self._held

    @property
    def call_out_made(self) -> CallOutMade:
        return self._call_out_made

    def reset_held(self) -> None:
        self._held = {}

    def drain_call_out_made(self) -> None:
        if not self._call_out_made:
            return

        b = self._mir.b
        for slot, entry, form in self._call_out_made:
            if self._held.get(slot) == entry:
                b.store(b.sr_null(), self._addr.slot(slot), ty=Ty.L)
                del self._held[slot]
            b.sr_close(form)
        self._call_out_made.clear()

    def forget_from(self, depth: int) -> None:
        nlp = self._mir.nlp
        for slot in [s for s in self._held if s >= nlp + depth]:
            del self._held[slot]

    def has_held_from(self, depth: int) -> bool:
        nlp = self._mir.nlp
        return any(s >= nlp + depth for s in self._held)

    def consumed(self, state: FrameState, inputs: int, *, popped: bool = False) -> None:
        if (ac := self._mir.active_callee) is not None:
            if popped:
                ac.pops = inputs
            return

        depth = len(state.stack) - inputs
        self.forget_from(depth)
        if popped:
            self._addr.set_frame_sp(depth)

    def left(self, depth: int, value: Value, ref: MirValue) -> None:
        mir = self._mir
        mir.b.store(ref, self._addr.slot(mir.nlp + depth), ty=Ty.L)
        self._held[mir.nlp + depth] = StackEntry(value, True)
        self._addr.set_frame_sp(depth + 1)

    def flush(self, state: FrameState) -> dict[int, MirValue]:
        mir = self._mir
        mat = self._mat
        live = dict(state.live)
        borrowed = {e.local for e in state.stack if e.local is not None}
        out: dict[int, MirValue] = {}
        for index, v in state.pending:
            need = index in borrowed
            if is_virtual_composite(v):
                ref = mat.materialize_vr(
                    index,
                    v,
                    mir.val(live[index]) if index in live else None,
                )
                if need:
                    out[index] = ref
                continue

            if is_raw_int_list_val(v):
                ref = mat.materialize_local_int_list(
                    index,
                    v,
                    mir.val(live[index]) if index in live else None,
                )
                if need:
                    out[index] = ref
                continue

            res = mat.materialize_local(
                index,
                mir.val(v),
                check.not_none(v.rep),
                mir.val(live[index]) if index in live else None,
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
        nlp = self._mir.nlp
        mat = self._mat
        limit = len(state.stack) if close_limit is None else close_limit
        for depth, entry in enumerate(state.stack):
            slot = nlp + depth
            if self._held.get(slot) == entry:
                continue

            form = mat.frame_form(entry, objects)
            mat.store_viter_slot(slot, entry, form)
            self._held[slot] = entry
            if made_out is not None and depth < limit and is_made_stack_entry(entry):
                made_out.append((slot, entry, form))

        self._addr.set_frame_sp(len(state.stack))

    def order_frame(self, state: FrameState) -> list[MirValue]:
        mir = self._mir
        b = mir.b
        mat = self._mat
        mat.begin_virt_cache()
        try:
            objects = self.flush(state)
            made: list[MirValue] = []
            for depth, entry in enumerate(state.stack):
                slot = mir.nlp + depth
                if self._held.get(slot) == entry:
                    continue

                form = mat.frame_form(entry, objects)
                b.store(form, self._addr.slot(slot), ty=Ty.L)
                if is_made_stack_entry(entry):
                    made.append(form)
        finally:
            mat.end_virt_cache()

        self._addr.set_frame_sp(len(state.stack))
        return made

    def call_out_side_top(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
    ) -> list[MirValue]:
        mir = self._mir
        b = mir.b
        mat = self._mat
        mat.begin_virt_cache()
        try:
            objects = self.flush(state)
            made: list[MirValue] = []
            base = len(state.stack) - (take or pop)
            for depth, entry in enumerate(state.stack[:base]):
                slot = mir.nlp + depth
                if self._held.get(slot) == entry:
                    continue

                form = mat.frame_form(entry, objects)
                b.store(form, self._addr.slot(slot), ty=Ty.L)
                if is_made_stack_entry(entry):
                    made.append(form)

            if take:
                for depth in range(base, len(state.stack)):
                    entry = state.stack[depth]
                    slot = mir.nlp + depth
                    if self._held.get(slot) != entry:
                        b.store(mat.frame_form(entry, objects), self._addr.slot(slot), ty=Ty.L)

                self._addr.set_frame_sp(len(state.stack))
            else:
                self._addr.set_frame_sp(base)
        finally:
            mat.end_virt_cache()

        b.set_instr_ptr(instr.offset)
        return made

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
        mir = self._mir
        b = mir.b
        base = len(state.stack) - n_in
        next_off = mir.next_offset_of(instr.offset)
        self._locks.emit_unlock_all_array_locks()
        self._mat.materialize_viter_slots(state, limit=base)

        seen: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))

        for entry in state.stack[:base]:
            v = entry.value
            if entry.owned and not entry.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))

        if not taken:
            drop_ids = {id(d) for d in state.drops}
            for entry in state.stack[base:]:
                v = entry.value
                if isinstance(v, VirtualBoundMethod):
                    if id(v.args[0]) not in drop_ids:
                        b.sr_xclose(mir.val(v.args[0]))
                    if v.obj_owned and id(v.args[1]) not in drop_ids:
                        b.sr_xclose(mir.val(v.args[1]))

                elif isinstance(v, VirtualRecord) and entry.owned and not entry.dup and v.owned_mask:
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            b.sr_xclose(mir.val(a))

                elif (
                    entry.owned and
                    not entry.dup and
                    v.rep is Rep.REF and
                    type(v) not in NO_RELEASE_STATIC_OPS and
                    not is_raw_int_list_val(v)
                ):
                    b.sr_xclose(mir.val(v))

        if not drops_closed:
            for v in state.drops:
                b.sr_xclose(mir.val(v))

        if not generic_done:
            for j, form in enumerate(res_forms):
                b.store(form, self._addr.stack_slot(base + j), ty=Ty.L)
            self._addr.set_frame_sp(base + len(res_forms))

        b.set_instr_ptr(next_off)
        self._locks.emit_free_all_int_lists()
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
        self.emit_leave_after_op(instr, state, n_in, (self._mir.b.sr_steal(res_obj),), taken=taken)
