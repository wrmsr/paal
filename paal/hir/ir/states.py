import dataclasses as dc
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

    def values(self) -> ta.Iterator[Value]:
        for e in self.stack:
            yield e.value
        for _, v in self.pending:
            yield v
        for _, v in self.live:
            yield v
        yield from self.drops

    def replaced(self, repl: ta.Mapping[Value, Value]) -> FrameState:
        if not any(v in repl for v in self.values()):
            return self
        return FrameState(
            self.instr,
            tuple(StackEntry(repl.get(e.value, e.value), e.owned, e.local) for e in self.stack),
            tuple((i, repl.get(v, v)) for i, v in self.pending),
            tuple((i, repl.get(v, v)) for i, v in self.live),
            tuple(repl.get(v, v) for v in self.drops),
        )
