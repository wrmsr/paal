# ruff: noqa: SLF001
"""
What rote's site and uop emitters use of the generic eager-localsplus lowering (paal.rote.lowering._Lowering), in one
place.

rote lowers an instruction inside the lowering's walk of the function - through its `site_hook` - and so works with its
builder, its frame conventions and its exits. `Host` is that surface and nothing else: everything the emitters borrow
from the lowering they ride on is a method here, by a public name.
"""
import opcode
import typing as ta

from ..bytecode.decoding import DecodedInstr
from ..cpy.builder import FrameFunctionBuilder
from ..mir.nodes import Alloc
from ..mir.nodes import Temp
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..utils import check
from .layout import L
from .lowering import Env
from .lowering import _Lowering


##


_Before: ta.TypeAlias = tuple[DecodedInstr | None, DecodedInstr | None]
_COMMON_CONSTANTS: tuple[object, ...] = tuple(opcode._common_constants)  # type: ignore[attr-defined]  # noqa: SLF001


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
        """The runtime's state for the code object this function is of (RtCodeState: _rt/rt.hh)."""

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

    def constant_operand(self, instr: DecodedInstr, n: int) -> type | None:
        """
        The exact type of `instr`'s nth operand from the top of the stack (0 or 1), where the instruction that pushed
        it pushed a constant: LOAD_SMALL_INT, or LOAD_CONST of an int, a float or a str. None for anything else - or
        for what cannot be told from the instructions just before `instr` in its block (its block: what is there
        always ran).

        A guard on such an operand's type is true every time. ceval makes it all the same - its instructions do not
        know one another - and a function unrolled does (docs/69): `x + 1`, `i < n` against a literal, `d['k']`.
        """

        # (the two instructions before each, in its block: made once per function, kept with it)
        meta = self._lo._b.fn.meta
        table: dict[int, _Before] | None = meta.get('rote_before')
        if table is None:
            table = meta['rote_before'] = {}
            for block in self._lo._decoded.blocks:
                before: _Before = (None, None)
                for i in block.instrs:
                    table[i.offset] = before
                    before = (i, before[0])

        last, second = table.get(instr.offset, (None, None))
        if last is None:
            return None
        if n == 0:
            return self._pushed_constant(last)
        # the item below the top: pushed by the instruction before one that only pushed
        oi = last.opinfo
        if n == 1 and second is not None and oi.pops(last.oparg) == 0 and oi.pushes(last.oparg) == 1 and \
                oi.control == 'next':
            return self._pushed_constant(second)

        return None

    def _pushed_constant(self, instr: DecodedInstr) -> type | None:
        name = instr.opinfo.name
        if name == 'LOAD_SMALL_INT':
            return int
        if name == 'LOAD_COMMON_CONSTANT':
            val = _COMMON_CONSTANTS[instr.oparg]
            if type(val) is int:
                return int if abs(val) < L.compact_value_limit else None
            tp = type(val)
            return tp if (tp is float or tp is str) else None
        consts = self._lo._consts
        if name == 'LOAD_CONST' and consts is not None:
            val = consts[instr.oparg]
            if type(val) is int:
                return int if abs(val) < L.compact_value_limit else None
            tp = type(val)
            return tp if (tp is float or tp is str) else None

        return None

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
