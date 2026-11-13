# ruff: noqa: SLF001
"""
What rote uses of the baseline's lowering (paal.baseline.lowering._Lowering), in one place.

rote lowers an instruction inside the baseline's walk of the function - through that lowering's `site_hook` - and so
works with its builder, its frame conventions and its exits. `Host` is that surface and nothing else: everything this
engine borrows from the lowering it rides on is a method here, by a public name.
"""
import typing as ta

from ..baseline.frontend import DecodedInstr
from ..baseline.lowering import Env
from ..baseline.lowering import _Lowering
from ..cpy.builder import FrameFunctionBuilder
from ..mir.nodes import Alloc
from ..mir.nodes import Temp
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..utils import check


##


class Host:
    def __init__(self, lowering: _Lowering) -> None:
        super().__init__()

        self._lo = lowering

    @property
    def b(self) -> FrameFunctionBuilder:
        """The function being built."""

        return self._lo._b

    @property
    def tstate(self) -> Temp:
        return self._lo._tstate

    @property
    def frame(self) -> Temp:
        return self._lo._frame

    @property
    def bytecode(self) -> Temp:
        """The running thread's copy of the function's bytecode: where its instructions and inline caches are."""

        return self._lo._b.param('bytecode')

    @property
    def code_state(self) -> Temp:
        """The runtime's state for the code object this function is of (PaalCodeState: _rt/rt.hh)."""

        return self._lo._b.param('cs')

    def stack_words(self, key: str, words: int) -> Temp:
        """
        The address of `words` words of this invocation's C stack, for what a C function wants a pointer to - a
        result parameter, a vector of arguments. One allocation per `key` for the whole function, made in its first
        block - an allocation anywhere else is made again each time it is reached - and first there, where it stays
        whatever the block is later split at. What is put there does not outlive the instruction that put it.
        """

        fn = self._lo._b.fn
        words_at: Temp | None = fn.meta.get(key)
        if words_at is None:
            words_at = fn.meta[key] = self._lo._b.tmp()
            fn.blocks[0].insts.insert(0, Alloc(words_at, 8 * words))
        return words_at

    def block(self, *, cold: bool = False) -> str:
        """A fresh block label (`cold`: laid out after the function's hot path)."""

        return self._lo._new_cont(cold=cold)

    def stack_slot(self, pos: int) -> Temp:
        """The address of the frame slot of operand-stack position `pos` (0: the bottom)."""

        return self._lo._slot_addr(self._lo._nlp + pos)

    def local_slot(self, index: int) -> Temp:
        """The address of the frame slot of local `index` (localsplus)."""

        return self._lo._slot_addr(index)

    def sync_sp(self, depth: int) -> None:
        """frame->stackpointer = the operand stack at `depth`."""

        self._lo._sync_sp(depth)

    def set_instr_ptr(self, instr: DecodedInstr) -> None:
        """frame->instr_ptr = this instruction."""

        self._lo._set_instr_ptr(instr)

    def error_dest(self, instr: DecodedInstr, depth: int) -> str:
        """Where an error raised by `instr` goes with the operand stack at `depth`: its handler's pad, or the exit."""

        return self._lo._error_dest(instr, depth)

    def exit_to_ceval(self, instr: DecodedInstr) -> None:
        """Hand the frame to the interpreter at `instr` (a terminator: the block ends here)."""

        self._lo._emit_deopt_to_ceval(instr)

    def sym(self, name: str) -> Temp:
        """The address of a runtime helper or an exported CPython symbol, as a call target."""

        return self._lo._fnptr(self._lo._h[name])

    def sym_addr(self, name: str) -> int:
        return self._lo._h[name]

    def call(self, name: str, args: ta.Sequence[tuple[Ty, Value | int]], *, ty: Ty = Ty.L) -> Temp:
        """Call a runtime helper or an exported CPython symbol by name; its result."""

        return check.not_none(self._lo._b.call(self.sym(name), args, ty=ty))

    def call_void(self, name: str, args: ta.Sequence[tuple[Ty, Value | int]]) -> None:
        self._lo._b.call(self.sym(name), args, ty=None)

    def call_addr(self, fn: Value, args: ta.Sequence[tuple[Ty, Value | int]], *, ty: Ty | None = Ty.L) -> Temp | None:
        """Call through a pointer the code computed (a method's C function, say)."""

        return self._lo._b.call(fn, args, ty=ty)

    def lower_default(self, instr: DecodedInstr) -> Env:
        """The baseline's own lowering of `instr`, this engine's hook out of the way."""

        hook, self._lo._site_hook = self._lo._site_hook, None
        try:
            return self._lo._instr(instr)
        finally:
            self._lo._site_hook = hook
