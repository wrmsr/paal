import types
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...utils import dataclasses as dc
from ...utils.arena import Arena
from .values import Value


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed='auto')
class StackEntry:
    """
    One operand-stack entry. `owned`: the entry holds a reference of its own, which whoever consumes the entry gives
    up; an entry that is not owned is a borrow of something that outlives it - a local, a constant. `dup`: lazy cold
    `Dup` eliminated from the hot path; cold leaving/side paths materialize a fresh owned reference via `sr_dup`.
    """

    value: Value
    owned: bool = False
    # a borrow of this pending local (see FrameState): where the frame is put in order the entry is a borrow of the
    # object the local gets there - the same one - and `value` is the local's machine number
    local: int | None = None
    dup: bool = False


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed='auto')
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
    done: bool = False
    # how many entries of the caller's stack, from the top, the spliced instruction takes: a CALL's window, the
    # one owner of an attribute read whose getter is the body
    window: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    # the way out is not counted (docs/81): the engine has counted this site's ways out against its executions once,
    # in code made for that, and kept the splice
    quiet: bool = False
    # an enclosing spliced body's frame (depth > 1), whose operand stack is truncated below this call's window
    parent: CalleeFrame | None = None
    # byte offset of the instruction following `instr` in this callee's code (for resuming in the interpreter after
    # an in-body call-out or nested splice returns); -1 where none is needed
    next_offset: int = dc.field(default=-1) | dc.field_struct_options(unboxed='i32')
    # whether an extra NULL is pushed after the call's result on resuming this frame (method-form LOAD_ATTR property,
    # or 3.15 2-slot GET_ITER leaf)
    push_null: bool = False
    # newly allocated instance for a constructor splice (outermost frame only): returned on normal interpreter finish
    # of `__init__` (which returns None) and closed on exception
    ctor_inst: Value | None = None
    # whether the callee's return value is discarded on resuming this parent frame (STORE_ATTR property setter)
    discard_result: bool = False

    def chain(self) -> list[CalleeFrame]:
        """The spliced frames from outermost (depth 1) to this innermost one."""

        out: list[CalleeFrame] = []
        cur: CalleeFrame | None = self
        while cur is not None:
            out.append(cur)
            cur = cur.parent

        out.reverse()
        return out

    def values(self) -> ta.Iterator[Value]:
        if self.parent is not None:
            yield from self.parent.values()
        if self.ctor_inst is not None:
            yield self.ctor_inst

        for v in self.locals:
            if v is not None:
                yield v

        for e in self.stack:
            yield e.value

    def replaced(self, repl: ta.Mapping[Value, Value], arena: Arena | None = None) -> CalleeFrame:
        if arena is not None:
            return arena.alloc(
                CalleeFrame,
                self.func,
                self.instr,
                tuple(repl.get(v, v) if v is not None else None for v in self.locals),
                tuple(arena.alloc(StackEntry, repl.get(e.value, e.value), e.owned, e.local, e.dup) for e in self.stack),
                self.resumed,
                self.done,
                self.window,
                self.quiet,
                self.parent.replaced(repl, arena) if self.parent is not None else None,
                self.next_offset,
                self.push_null,
                repl.get(self.ctor_inst, self.ctor_inst) if self.ctor_inst is not None else None,
                self.discard_result,
            )

        return CalleeFrame(
            self.func,
            self.instr,
            tuple(repl.get(v, v) if v is not None else None for v in self.locals),
            tuple(StackEntry(repl.get(e.value, e.value), e.owned, e.local, e.dup) for e in self.stack),
            self.resumed,
            self.done,
            self.window,
            self.quiet,
            self.parent.replaced(repl) if self.parent is not None else None,
            self.next_offset,
            self.push_null,
            repl.get(self.ctor_inst, self.ctor_inst) if self.ctor_inst is not None else None,
            self.discard_result,
        )

    def replace_borrowed_dup(self, dup_val: Value, src_val: Value, arena: Arena | None = None) -> CalleeFrame:
        if arena is not None:
            return arena.alloc(
                CalleeFrame,
                self.func,
                self.instr,
                tuple(src_val if v is dup_val else v for v in self.locals),
                tuple(
                    arena.alloc(StackEntry, src_val, e.owned, e.local, e.dup) if e.value is dup_val else e
                    for e in self.stack
                ),
                self.resumed,
                self.done,
                self.window,
                self.quiet,
                self.parent.replace_borrowed_dup(dup_val, src_val, arena) if self.parent is not None else None,
                self.next_offset,
                self.push_null,
                self.ctor_inst,
                self.discard_result,
            )

        return CalleeFrame(
            self.func,
            self.instr,
            tuple(src_val if v is dup_val else v for v in self.locals),
            tuple(
                StackEntry(src_val, e.owned, e.local, e.dup) if e.value is dup_val else e
                for e in self.stack
            ),
            self.resumed,
            self.done,
            self.window,
            self.quiet,
            self.parent.replace_borrowed_dup(dup_val, src_val) if self.parent is not None else None,
            self.next_offset,
            self.push_null,
            self.ctor_inst,
            self.discard_result,
        )


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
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

    def active_depth(self) -> int:
        """The operand-stack depth of the frame currently executing (the innermost spliced callee, or this frame)."""

        return len(self.callee.stack) if self.callee is not None else len(self.stack)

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

    def replaced(self, repl: ta.Mapping[Value, Value], arena: Arena | None = None) -> FrameState:
        if not any(v in repl for v in self.values()):
            return self

        if arena is not None:
            return arena.alloc(
                FrameState,
                self.instr,
                tuple(arena.alloc(StackEntry, repl.get(e.value, e.value), e.owned, e.local, e.dup) for e in self.stack),
                tuple((i, repl.get(v, v)) for i, v in self.pending),
                tuple((i, repl.get(v, v)) for i, v in self.live),
                tuple(repl.get(v, v) for v in self.drops),
                self.callee.replaced(repl, arena) if self.callee is not None else None,
            )

        return FrameState(
            self.instr,
            tuple(StackEntry(repl.get(e.value, e.value), e.owned, e.local, e.dup) for e in self.stack),
            tuple((i, repl.get(v, v)) for i, v in self.pending),
            tuple((i, repl.get(v, v)) for i, v in self.live),
            tuple(repl.get(v, v) for v in self.drops),
            self.callee.replaced(repl) if self.callee is not None else None,
        )

    def replace_borrowed_dup(self, dup_val: Value, src_val: Value, arena: Arena | None = None) -> FrameState:
        """
        Rewrite a hot-path-eliminated `dup_val = Dup(src_val)`:
        - `stack`: if `owned=True`, mark `dup=True` so cold leave paths take a fresh ref via `sr_dup(src_val)`.
        - `drops`: drop `dup_val` (no ref was taken on the hot path, so nothing to close on deopt).
        - `callee`: replace with `src_val` (callee push owns all slots via `paal_hir_own_pushed`).
        """

        if not any(v is dup_val for v in self.values()):
            return self

        if arena is not None:
            return arena.alloc(
                FrameState,
                self.instr,
                tuple(
                    arena.alloc(StackEntry, src_val, e.owned, e.local, e.dup or e.owned) if e.value is dup_val else e
                    for e in self.stack
                ),
                self.pending,
                self.live,
                tuple(v for v in self.drops if v is not dup_val),
                self.callee.replace_borrowed_dup(dup_val, src_val, arena) if self.callee is not None else None,
            )

        return FrameState(
            self.instr,
            tuple(
                StackEntry(src_val, e.owned, e.local, e.dup or e.owned) if e.value is dup_val else e
                for e in self.stack
            ),
            self.pending,
            self.live,
            tuple(v for v in self.drops if v is not dup_val),
            self.callee.replace_borrowed_dup(dup_val, src_val) if self.callee is not None else None,
        )
