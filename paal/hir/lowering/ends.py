"""
How a block ends where it does not simply go on: an exception raised or raised again, a generator's value yielded,
a value sent to what it delegates to (docs/83).

Each is the interpreter's instruction on the frame, which the lowering has put in order first: its operands are in
their slots, and what it leaves is where the interpreter leaves it - for the handler a raise unwinds to, for
whoever resumes a generator, for the interpreter if it takes the frame over. They are the terminators of the
graph (graphs.Raise, Yield, Send); until docs/83 the built-in tier's lowering emitted them.
"""
from ...bytecode.decoding import DecodedInstr
from ...cpy.conventions import YIELD_FROM_TAG
from ...cpy.conventions import YIELD_TAG
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.states import FrameState
from ..lifting.errors import HirUnsupportedError
from .assets import RuntimeAssets
from .entrymeta import SEND_STUB
from .excpads import ExceptionPads
from .frameaddr import FrameAddressing
from .mirstate import MirEmitter


##


_OBJ = object_layout()


class EndsLowering:
    """Capability-injected lowering collaborator for `Raise`, `Yield`, and `Send` block terminators."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            exc: ExceptionPads,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._exc = exc

    def raise_varargs(self, instr: DecodedInstr, state: FrameState) -> None:
        """
        RAISE_VARARGS(oparg): the exception and its cause, as many as there are, taken from the stack and handed to the
        runtime - which always leaves an exception set - and the unwinding begun at this instruction. `raise X` enters
        this frame in the traceback (ceval's `error:`); a bare `raise` raises the handled exception again, whose
        traceback has the frame already (docs/41).
        """

        mir = self._mir
        addr = self._addr
        b = mir.b
        oparg = instr.oparg
        if oparg > 2:
            raise HirUnsupportedError('raise', f'RAISE_VARARGS {oparg} at {instr.offset}')
        depth = len(state.stack)
        base = depth - oparg

        def taken(at: int) -> MirValue:
            return b.sr_as_obj_steal(b.load(addr.stack_slot(at), ty=Ty.L))

        exc: MirValue = taken(base) if oparg >= 1 else MirConst(0)
        cause: MirValue = taken(base + 1) if oparg == 2 else MirConst(0)
        addr.set_sp(base)
        b.set_instr_ptr(instr.offset)
        b.call(self._assets.helper('ll_raise'), [(Ty.L, mir.tstate), (Ty.L, exc), (Ty.L, cause)], ty=Ty.W)
        b.jmp(self._exc.raised(instr, state, taken=oparg, traceback=oparg != 0))

    def reraise(self, instr: DecodedInstr, state: FrameState) -> None:
        """
        RERAISE(oparg): the exception on top is taken and set as the one raised, and the unwinding goes on from this
        instruction - to a handler around it, or out of the frame - with no new traceback entry (docs/41). With an
        oparg the frame's instruction pointer is first put back to the `lasti` below it - the tagged index of the
        instruction that first raised, which the landing pad pushed - so that the traceback, and a handler further out
        that asks for `lasti`, have the original fault and not this instruction (docs/70).
        """

        mir = self._mir
        addr = self._addr
        b = mir.b
        if instr.oparg not in (0, 1, 2):
            raise HirUnsupportedError('raise', f'RERAISE {instr.oparg} at {instr.offset}')
        depth = len(state.stack)
        n_in = instr.opinfo.pops(instr.oparg)
        base = depth - n_in
        if instr.oparg:
            index = b.sar(b.load(addr.stack_slot(base), ty=Ty.L), _OBJ.stackref_int_shift)
            ip = b.add(b.bytecode, b.mul(index, _OBJ.codeunit_size))
            b.store(ip, b.add(mir.frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)

        exc = b.sr_as_obj_steal(b.load(addr.stack_slot(base + instr.oparg), ty=Ty.L))
        b.call(self._assets.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)  # (which takes it)
        after = base + instr.opinfo.pushes(instr.oparg)
        addr.set_sp(after)
        b.jmp(self._exc.raised(instr, state, taken=depth - after, traceback=False, restored=bool(instr.oparg)))

    def yield_value(self, instr: DecodedInstr, state: FrameState) -> None:
        """
        YIELD_VALUE (retval -- value): the frame left as the interpreter leaves it - the instruction pointer at the
        next instruction, where it would go on; the stack pointer below the value, where whoever resumes pushes what
        was sent - and the value returned as an object of its own, tagged for the runtime (which does the rest of the
        suspension). Never raises. Its oparg 1 is a `yield from` passing on what its receiver yielded: the same, the
        generator left "suspended in a yield from" - the receiver on top of its stack, where throw() and close() look.
        """

        addr = self._addr
        b = self._mir.b
        if instr.oparg not in (0, 1):
            raise HirUnsupportedError('yield', f'YIELD_VALUE {instr.oparg} at {instr.offset}')
        depth = len(state.stack)
        value = b.sr_as_obj_steal(b.load(addr.stack_slot(depth - 1), ty=Ty.L))
        addr.set_sp(depth - 1)
        b.set_instr_ptr(instr.offset + _OBJ.codeunit_size)
        b.ret(b.or_(value, YIELD_TAG | (YIELD_FROM_TAG if instr.oparg else 0)))

    def send(self, instr: DecodedInstr, state: FrameState, finished: str, yielded: str) -> None:
        """
        SEND (receiver, null_or_index, v -- receiver, null_or_index, retval), as the interpreter makes it under an
        eval-frame hook: the runtime gives the receiver the value (or steps a 3.15 virtual iterator when
        `null_or_index` is a tagged int and `v` is `None`) and says how that ended. Yielded: the value replaces `v`,
        and the block goes on to the YIELD_VALUE. Finished: its return value does, and SEND jumps to its target.
        Raised: `v` is given up and the unwinding sees `(receiver, null_or_index)`.
        """

        mir = self._mir
        assets = self._assets
        addr = self._addr
        b = mir.b
        depth = len(state.stack)
        top = addr.stack_slot(depth - 1)
        idx_slot = addr.stack_slot(depth - 2)
        receiver_sr = b.load(addr.stack_slot(depth - 3), ty=Ty.L)
        v = b.sr_as_obj_borrow(b.load(top, ty=Ty.L))
        addr.set_sp(depth)  # (the receiver's code is any Python: all operands are the frame's meanwhile)
        b.set_instr_ptr(instr.offset)
        out = mir.send_home
        helper = SEND_STUB if assets.has_helper(SEND_STUB) else 'll_send'
        how = check.not_none(b.call(
            assets.helper(helper),
            [(Ty.L, mir.tstate), (Ty.L, mir.frame), (Ty.L, receiver_sr), (Ty.L, idx_slot), (Ty.L, v), (Ty.L, out)],
            ty=Ty.W,
        ))
        # (the slot emptied, then what it held given up: docs/42)
        sent = b.load(top, ty=Ty.L)
        b.store(b.sr_null(), top, ty=Ty.L)
        b.sr_close(sent)
        ok = mir.cont()
        b.jnz(b.cmp('csltw', how, 0, ty=Ty.W), self._exc.raised(instr, state, taken=1), ok)
        b.block(ok)
        b.store(b.sr_steal(b.load(out, ty=Ty.L)), top, ty=Ty.L)
        b.jnz(how, finished, yielded)
