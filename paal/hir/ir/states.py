import dataclasses as dc
import types
import typing as ta

from ...bytecode.decoding import DecodedInstr
from .values import Value


##


@dc.dataclass(frozen=True)
class StackEntry:
    """
    One operand-stack entry. `owned`: the entry holds a reference of its own, which whoever consumes the entry gives
    up; an entry that is not owned is a borrow of something that outlives it - a local, a constant.
    """

    value: Value
    owned: bool = False
    # a borrow of this pending local (see FrameState): where the frame is put in order the entry is a borrow of the
    # object the local gets there - the same one - and `value` is the local's machine number
    local: int | None = None


@dc.dataclass(frozen=True)
class CalleeFrame:
    """
    The frame the body of a call spliced into its caller would have - it has none - on arriving at `instr`, an
    instruction of the callee's own code: every local of the callee (None: nothing is bound to it), and its operand
    stack. A body that cannot go on in this code gets its result another way (docs/79), and the caller's code then
    goes on at `resumed` - a block of the graph - with it, as after a call:

    - where nothing the body has done can be seen (`done` unset: it has read and computed), the call is made after
      all - the callee's own code runs it, from its start;
    - where something can (`done`: a store), the frame is made as this says and the interpreter runs the callee
      from `instr` to its end. What the body did before is done, once.
    """

    func: types.FunctionType
    instr: DecodedInstr
    locals: tuple[Value | None, ...]
    stack: tuple[StackEntry, ...]
    resumed: ta.Any  # the graph's block (graphs.Block) the caller goes on at
    # two words kept with the code, by address: how often this call's body has gone on in the interpreter, and when
    # that was last looked at (the runtime's check that the splice is worth having)
    site: int = 0
    done: bool = False
    # how many entries of the caller's stack, from the top, the spliced instruction takes: a CALL's window, the
    # one owner of an attribute read whose getter is the body
    window: int = 0

    def values(self) -> ta.Iterator[Value]:
        for v in self.locals:
            if v is not None:
                yield v
        for e in self.stack:
            yield e.value

    def replaced(self, repl: ta.Mapping[Value, Value]) -> CalleeFrame:
        return CalleeFrame(
            self.func,
            self.instr,
            tuple(repl.get(v, v) if v is not None else None for v in self.locals),
            tuple(StackEntry(repl.get(e.value, e.value), e.owned, e.local) for e in self.stack),
            self.resumed,
            self.site,
            self.done,
            self.window,
        )


@dc.dataclass(frozen=True)
class FrameState:
    """
    The frame as the interpreter would have it on arriving at `instr`: what is on the operand stack, bottom first.
    Locals are in the frame already (a store to one is made where the bytecode makes it), except for those in
    `pending`: a local whose current value is held as a machine number, its frame slot showing a value it had before
    (one whose release runs nothing). Putting the frame in order gives each such local its object.
    """

    instr: DecodedInstr
    stack: tuple[StackEntry, ...] = ()
    pending: tuple[tuple[int, Value], ...] = ()  # (local index, its current value), by index
    # For a pending local that is not one every way here - round a loop it is first stored to inside, say, where on
    # the way in it has no value at all: the flag that says whether the number is its value now. Where the flag is
    # clear the local is what its slot shows (nothing, maybe) and the number means nothing.
    live: tuple[tuple[int, Value], ...] = ()
    # References held by code this frame does not show - the body of a call spliced in, whose frame never was: given
    # up on the way out. The interpreter makes the call itself, from `instr`.
    drops: tuple[Value, ...] = ()
    # ... unless the body says where it has got to (`callee`): then `instr` is the call still, the frame as the
    # call found it, and the way out is the callee's - its frame made and finished by the interpreter - after which
    # this frame's code goes on, past the call. `drops` are given up all the same: the callee's frame is given
    # references of its own.
    callee: CalleeFrame | None = None

    def values(self) -> ta.Iterator[Value]:
        for e in self.stack:
            yield e.value
        for _, v in self.pending:
            yield v
        for _, v in self.live:
            yield v
        yield from self.drops
        if self.callee is not None:
            yield from self.callee.values()

    def replaced(self, repl: ta.Mapping[Value, Value]) -> FrameState:
        if not any(v in repl for v in self.values()):
            return self
        return FrameState(
            self.instr,
            tuple(StackEntry(repl.get(e.value, e.value), e.owned, e.local) for e in self.stack),
            tuple((i, repl.get(v, v)) for i, v in self.pending),
            tuple((i, repl.get(v, v)) for i, v in self.live),
            tuple(repl.get(v, v) for v in self.drops),
            self.callee.replaced(repl) if self.callee is not None else None,
        )
