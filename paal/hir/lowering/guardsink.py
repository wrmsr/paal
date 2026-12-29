"""
Layer-5 lowering capability: `GuardDeoptSink` interface and `StandardGuardDeoptSink` implementation.

Owns cold deopt queueing (`leaving`, `leave_labels`, `shared_leave_bodies`, `leave_off_home`), miss-recording
trampolines (`miss_tramps`), and guard/unbox emission (`must`, `must_recording`, `guard_type`, `present`, `unbox_int`).
"""
import abc
import types
import typing as ta

from ... import _rt
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...utils import check
from ...utils.abstract import Abstract
from ..ir.graphs import Block
from ..ir.ops import LoadField
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .assets import RuntimeAssets
from .framesync import FrameSync
from .inputs import DEFAULT_LOWER_FEEDBACK
from .inputs import LowerFeedback
from .lowerrecords import LeavingRecord
from .lowerrecords import MissTarget
from .lowerrecords import MissTramp
from .lowerrecords import RefillSpec
from .mirstate import MirEmitter


if ta.TYPE_CHECKING:
    from ..profiling.store import ProfileStore


##


_LONG = _rt.get_long_layout()
_TYPE = _rt.get_type_layout()

_RECEIVER_MISS_OPS = frozenset({
    'LOAD_ATTR',
    'STORE_ATTR',
    'LOAD_SPECIAL',
    'TO_BOOL',
})

_OPERAND_MISS_ARITY: ta.Mapping[str, int] = frozendict({
    'BINARY_OP': 2,
    'COMPARE_OP': 2,
    'CONTAINS_OP': 2,
    'UNARY_NEGATIVE': 1,
    'UNARY_INVERT': 1,
    'GET_ITER': 1,
    'UNPACK_SEQUENCE': 1,
    'DELETE_ATTR': 1,
    'STORE_SUBSCR': 3,
})


class GuardDeoptSink(Abstract):
    """Cold deopt target queueing, miss-recording guard checks, type checks, and compact int unboxing."""

    @property
    @abc.abstractmethod
    def leaving(self) -> list[LeavingRecord]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def leave_off_home(self) -> Temp | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def shared_leave_bodies(self) -> dict[ta.Any, str]:
        raise NotImplementedError

    @abc.abstractmethod
    def top_leave_body_key(
            self,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: RefillSpec | None,
    ) -> ta.Any:
        raise NotImplementedError

    @abc.abstractmethod
    def leave(
            self,
            state: FrameState,
            refill: RefillSpec | None = None,
            miss_targets: tuple[MissTarget, ...] = (),
    ) -> str:
        """The label of the block that hands the frame to the interpreter at `state`."""

        raise NotImplementedError

    @abc.abstractmethod
    def leave_with_refill(
            self,
            state: FrameState,
            globals_addr: int,
            builtins_addr: int,
            name_addr: int,
            cell: int,
    ) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def must(self, flag: MirValue, state: FrameState) -> None:
        """Leave if `flag` is zero; carry on in a fresh block if it is not."""

        raise NotImplementedError

    @abc.abstractmethod
    def miss_leave(self, state: FrameState, arg: Value, obj: MirValue, miss: str) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def must_recording(self, flag: MirValue, arg: Value, obj: MirValue, state: FrameState) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def guard_type(self, obj: MirValue, type_addr: int, miss: str) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def present(self, op: UnboxInt | UnboxFloat, miss: str) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def unbox_int(self, op: UnboxInt) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_miss_tramps(self) -> None:
        raise NotImplementedError


class StandardGuardDeoptSink(GuardDeoptSink):
    """Concrete Layer-5 `GuardDeoptSink` depending strictly on `MirEmitter`, `RuntimeAssets`, and `FrameSync`."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            frames: FrameSync,
            feedback: LowerFeedback = DEFAULT_LOWER_FEEDBACK,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._frames = frames
        self._miss_store = feedback.miss_store
        self._callee_stores = feedback.callee_stores

        self._leaving: list[LeavingRecord] = []
        self._leave_labels: dict[ta.Any, str] = {}
        self._leave_off_home: Temp | None = None
        self._shared_leave_bodies: dict[ta.Any, str] = {}
        self._miss_tramps: list[MissTramp] = []
        self._pinned_callee_stores: set[int] = set()

    def init_leave_off_home(self, order: list[Block]) -> None:
        mir = self._mir
        if (
            mir.fl_state is None and
            not self._assets.use_deopt_vm and
            any(
                (op.state is not None and op.state.callee is None)
                for block in order
                for op in block.ops
            )
        ):
            self._leave_off_home = mir.b.alloc8(8)

    @property
    def leaving(self) -> list[LeavingRecord]:
        return self._leaving

    @property
    def leave_off_home(self) -> Temp | None:
        return self._leave_off_home

    @property
    def shared_leave_bodies(self) -> dict[ta.Any, str]:
        return self._shared_leave_bodies

    def top_leave_body_key(
            self,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: RefillSpec | None,
    ) -> ta.Any:
        return (
            tuple((e.value.number, e.owned, e.local, e.dup) for e in state.stack),
            tuple((idx, v.number) for idx, v in state.pending),
            tuple((idx, v.number) for idx, v in state.live),
            tuple(v.number for v in state.drops),
            tuple(sorted((slot, e.value.number, e.owned, e.local, e.dup) for slot, e in held.items())),
            refill,
        )

    def leave(
            self,
            state: FrameState,
            refill: RefillSpec | None = None,
            miss_targets: tuple[MissTarget, ...] = (),
    ) -> str:
        mir = self._mir
        nlp = mir.nlp
        held_map = self._frames.held
        miss_sig = (
            tuple(
                (
                    mt.helper_name,
                    mt.word_addr,
                    mt.obj_val.name if isinstance(mt.obj_val, Temp) else check.isinstance(mt.obj_val, MirConst).value,
                    mt.extra_word,
                    mt.is_sr,
                )
                for mt in miss_targets
            )
            if miss_targets else ()
        )
        if (callee := state.callee) is not None:
            chain = callee.chain()
            outermost = chain[0]
            base = len(state.stack) - outermost.window
            held = {
                slot: entry
                for slot, entry in held_map.items()
                if (
                    slot - nlp < base and
                    state.stack[slot - nlp] == entry
                )
            }
            held_sig = tuple(sorted((slot, e.value.number, e.owned, e.local, e.dup) for slot, e in held.items()))
            if not callee.done:
                key: ta.Any = (
                    'ru',
                    outermost.resumed.number,
                    outermost.window,
                    outermost.quiet,
                    id(outermost.func),
                    0 if outermost.quiet else id(callee.func),
                    0 if outermost.quiet else callee.instr.offset,
                    state.instr.offset,
                    tuple((e.value.number, e.owned, e.local, e.dup) for e in state.stack),
                    tuple((idx, v.number) for idx, v in state.pending),
                    tuple((idx, v.number) for idx, v in state.live),
                    tuple(v.number for v in state.drops),
                    held_sig,
                    refill,
                    miss_sig,
                )
            else:
                chain_sig = tuple(
                    (
                        id(cf.func),
                        cf.instr.offset,
                        cf.instr.resume_offset,
                        tuple(v.number if v is not None else -1 for v in cf.locals),
                        tuple((e.value.number, e.owned, e.local, e.dup) for e in cf.stack),
                        cf.next_offset,
                        cf.push_null,
                        cf.discard_result,
                        cf.ctor_inst.number if cf.ctor_inst is not None else -1,
                    )
                    for cf in chain
                )
                key = (
                    'rd',
                    outermost.resumed.number,
                    outermost.window,
                    outermost.quiet,
                    state.instr.offset,
                    tuple((e.value.number, e.owned, e.local, e.dup) for e in state.stack),
                    tuple((idx, v.number) for idx, v in state.pending),
                    tuple((idx, v.number) for idx, v in state.live),
                    tuple(v.number for v in state.drops),
                    held_sig,
                    refill,
                    chain_sig,
                    miss_sig,
                )
        else:
            held = {
                slot: entry
                for slot, entry in held_map.items()
                if (
                    slot - nlp < len(state.stack) and
                    state.stack[slot - nlp] == entry
                )
            }
            key = ('top', state.instr.resume_offset, self.top_leave_body_key(state, held, refill), miss_sig)

        lbl = self._leave_labels.get(key)
        if lbl is None:
            lbl = self._leave_labels[key] = mir.cont(cold=True)
            self._leaving.append(LeavingRecord(lbl, state, held, refill, miss_targets))

        return lbl

    def leave_with_refill(
            self,
            state: FrameState,
            globals_addr: int,
            builtins_addr: int,
            name_addr: int,
            cell: int,
    ) -> str:
        return self.leave(state, RefillSpec(globals_addr, builtins_addr, name_addr, cell))

    def must(self, flag: MirValue, state: FrameState) -> None:
        mir = self._mir
        ok = mir.cont()
        mir.b.jnz(flag, ok, self.leave(state))
        mir.b.block(ok)

    def _miss_targets(
            self,
            state: FrameState,
            arg: Value,
            obj: MirValue,
    ) -> tuple[MissTarget, ...]:
        mir = self._mir
        if mir.force_leave is not None:
            return ()

        pin_store: ProfileStore | None = None
        if state.callee is not None:
            cf = state.callee
            target_code = cf.func.__code__
            store = self._callee_stores.get(target_code) if self._callee_stores is not None else None
            if store is None:
                return ()
            pin_store = store
            instr = cf.instr
            stack = cf.stack
        else:
            store = self._miss_store
            if store is None:
                return ()
            target_code = mir.code
            instr = state.instr
            stack = state.stack

        def _slot_addr(pname: str, off: int, count: int) -> int:
            if pin_store is not None:
                # Read-only lookup on a spliced callee's existing `miss_store` slot.
                addr, cur_count = store.address_and_count(pname, off)
                return addr if addr != 0 and cur_count >= count else 0
            return store.words(pname, off, count)

        opname = instr.opinfo.name
        out: tuple[MissTarget, ...] = ()
        if opname in _RECEIVER_MISS_OPS:
            if stack and stack[-1].value is arg:
                addr = _slot_addr('receivers', instr.offset, 6)
                if addr != 0:
                    out = (MissTarget('ll_profile_owner', addr, obj),)

        elif opname == 'CONTAINS_OP' and stack and stack[-1].value is arg:
            addr = _slot_addr('receivers', instr.offset, 6)
            if addr != 0:
                out = (MissTarget('ll_profile_owner', addr, obj),)

        elif opname == 'BINARY_OP' and instr.oparg == 26 and len(stack) >= 2 and stack[-2].value is arg:
            addr = _slot_addr('receivers', instr.offset, 6)
            if addr != 0:
                out = (MissTarget('ll_profile_owner', addr, obj),)

        elif opname in ('CALL', 'CALL_KW'):
            window = instr.oparg + (3 if opname == 'CALL_KW' else 2)
            if len(stack) >= window:
                callee_val = stack[len(stack) - window].value
                rec_obj: MirValue | None = None
                rec_is_sr = False
                if callee_val is arg:
                    rec_obj = obj
                elif isinstance(arg, LoadField) and arg.args and arg.args[0] is callee_val and mir.has_val(callee_val):
                    if self._assets.use_deopt_vm:
                        rec_obj = mir.val(callee_val)
                        rec_is_sr = True
                    else:
                        rec_obj = mir.obj(callee_val)

                if rec_obj is not None:
                    addr = _slot_addr('callees', instr.offset, 7)
                    if addr != 0:
                        has_nested = any(isinstance(nc, types.CodeType) for nc in target_code.co_consts)
                        caller_code_addr = id(target_code) if has_nested else 0
                        out = (MissTarget('ll_profile_callee_ex', addr, rec_obj, caller_code_addr, rec_is_sr),)

        else:
            arity = _OPERAND_MISS_ARITY.get(opname)
            if arity is not None and len(stack) >= arity:
                base = len(stack) - arity
                slots = [slot for slot in range(arity) if stack[base + slot].value is arg]
                if slots:
                    addr = _slot_addr('operand_types', instr.offset, arity)
                    if addr != 0:
                        out = tuple(
                            MissTarget('ll_profile_seen_operand', addr + slot * 8, obj)
                            for slot in slots
                        )

        if out and pin_store is not None and id(pin_store) not in self._pinned_callee_stores:
            self._pinned_callee_stores.add(id(pin_store))
            mir.graph.pins.append(pin_store)

        return out

    def miss_leave(self, state: FrameState, arg: Value, obj: MirValue, miss: str) -> str:
        targets = self._miss_targets(state, arg, obj)
        if not targets:
            return miss

        if self._assets.use_deopt_vm:
            return self.leave(state, miss_targets=targets)

        lbl = self._mir.cont(cold=True)
        self._miss_tramps.append(MissTramp(lbl, targets, miss))
        return lbl

    def must_recording(self, flag: MirValue, arg: Value, obj: MirValue, state: FrameState) -> None:
        mir = self._mir
        ok = mir.cont()
        miss = self.miss_leave(state, arg, obj, self.leave(state))
        mir.b.jnz(flag, ok, miss)
        mir.b.block(ok)

    def guard_type(self, obj: MirValue, type_addr: int, miss: str) -> None:
        mir = self._mir
        b = mir.b
        ok = mir.cont()
        tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp, type_addr, ty=Ty.W), ok, miss)
        b.block(ok)

    def present(self, op: UnboxInt | UnboxFloat, miss: str) -> None:
        if op.maybe_null:
            mir = self._mir
            b = mir.b
            there = mir.cont()
            b.jnz(b.sr_is_null(mir.val(op.args[0])), miss, there)
            b.block(there)

    def unbox_int(self, op: UnboxInt) -> MirValue:
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        miss = self.leave(state)
        self.present(op, miss)
        obj = mir.obj(op.args[0])
        rec_miss = self.miss_leave(state, op.args[0], obj, miss)
        self.guard_type(obj, _LONG['int_type_addr'], rec_miss)
        tag = b.load(b.add(obj, _LONG['tag_offset']), ty=Ty.L)
        compact, wide, two_digit, done = mir.cont(), mir.cont(cold=True), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), compact, wide)
        b.block(compact)
        # (1 - (lv_tag & sign mask)) * ob_digit[0]: the digit a 30-bit value loaded zero-extended
        digit = b.load_u32(b.add(obj, _LONG['digit_offset']))
        sign = b.sub(1, b.and_(tag, _LONG['sign_mask']))
        val1 = b.mul(sign, digit)
        b.jmp(done)
        b.block(wide, cold=True)
        # Inline 2-digit PyLong unbox (`|x| < 2**59`, e.g. 32-bit bitwise/crypto words) without helper call.
        three_digit_limit = (_LONG['both_compact_limit'] >> 1) * 3
        b.jnz(b.cmp('cultl', tag, three_digit_limit, ty=Ty.W), two_digit, rec_miss)
        b.block(two_digit, cold=True)
        d0 = b.load_u32(b.add(obj, _LONG['digit_offset']))
        d1 = b.load_u32(b.add(obj, _LONG['digit_offset'] + 4))
        mag = b.or_(b.shl(d1, 30, ty=Ty.L), d0)
        sign2 = b.sub(1, b.and_(tag, _LONG['sign_mask']))
        val2 = b.mul(sign2, mag)
        b.jnz(
            b.cmp('ceql', b.sar(b.shl(val2, 4, ty=Ty.L), 4, ty=Ty.L), val2, ty=Ty.W),
            done,
            rec_miss,
        )
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((compact, val1), (two_digit, val2))))
        return out

    def emit_miss_tramps(self) -> None:
        b = self._mir.b
        assets = self._assets
        for mt_rec in self._miss_tramps:
            b.block(mt_rec.label, cold=True)
            for mt in mt_rec.targets:
                cargs: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(mt.word_addr)), (Ty.L, mt.obj_val)]
                if mt.extra_word is not None:
                    cargs.append((Ty.L, b.copy(mt.extra_word) if mt.extra_word else MirConst(0)))
                b.call(assets.helper(mt.helper_name), cargs, ty=None)
            b.jmp(mt_rec.base_miss)
