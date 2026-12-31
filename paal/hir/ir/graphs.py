import sys
import typing as ta

from ...bytecode.decoding import DecodedCode
from ...bytecode.decoding import DecodedInstr
from ...cpy.layout import object_layout
from ...utils import dataclasses as dc
from .ops import Op
from .states import FrameState
from .values import Phi
from .values import Value


##


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Term:
    """How a block ends."""

    def successors(self) -> ta.Sequence[Block]:
        return ()

    def operands(self) -> ta.Sequence[Value]:
        return ()

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        pass

    def retarget(self, old: Block, new: Block) -> None:
        pass


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Jump(Term):
    target: Block = dc.field() | dc.field_options(repr_fn='short')

    def successors(self) -> ta.Sequence[Block]:
        return (self.target,)

    def retarget(self, old: Block, new: Block) -> None:
        if self.target is old:
            self.target = new


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Branch(Term):
    """To `then` when the flag `cond` is set, else to `orelse`."""

    cond: Value = dc.field() | dc.field_options(repr_fn='short')
    then: Block = dc.field() | dc.field_options(repr_fn='short')
    orelse: Block = dc.field() | dc.field_options(repr_fn='short')

    def successors(self) -> ta.Sequence[Block]:
        return (self.then, self.orelse)

    def operands(self) -> ta.Sequence[Value]:
        return (self.cond,)

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        self.cond = repl.get(self.cond, self.cond)

    def retarget(self, old: Block, new: Block) -> None:
        if self.then is old:
            self.then = new
        if self.orelse is old:
            self.orelse = new


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Return(Term):
    """Return `value`; `owned`: its reference is this code's to hand over."""

    value: Value = dc.field() | dc.field_options(repr_fn='short')
    owned: bool

    def operands(self) -> ta.Sequence[Value]:
        return (self.value,)

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        self.value = repl.get(self.value, self.value)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Leave(Term):
    """The interpreter takes the frame over at `state`: an instruction this code does not run itself."""

    state: FrameState = dc.field() | dc.field_options(repr_fn='short')

    def operands(self) -> ta.Sequence[Value]:
        return tuple(self.state.values())

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        self.state = self.state.replaced(repl)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class ForIter(Term):
    """
    FOR_ITER on the frame as `state` has it (lowering.loops): to `body` with the next item left on the frame's stack
    above the iterator, to `exhausted` with the stack as it was.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    state: FrameState = dc.field() | dc.field_options(repr_fn='short')
    exhausted: Block = dc.field() | dc.field_options(repr_fn='short')
    body: Block = dc.field() | dc.field_options(repr_fn='short')
    # the first instruction of the bytecode's block each way: where the interpreter goes on if it must
    exhausted_at: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    body_at: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    # what the loop has been seen made over - the profile's finding at its GET_ITER: 'list', 'tuple', 'range',
    # 'generator'; None where it says nothing, or more than one thing (lowering.loops)
    kind: str | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    # Optional explicit virtual iterator (e.g. `VirtualDictIter` in a fused `<genexpr>` loop) whose yielded
    # item is read via `DictIterVal` rather than `frame->stackpointer`.
    viter: Value | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')

    def successors(self) -> ta.Sequence[Block]:
        return (self.exhausted, self.body)

    def operands(self) -> ta.Sequence[Value]:
        if self.viter is not None:
            return (*self.state.values(), self.viter)
        return tuple(self.state.values())

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        self.state = self.state.replaced(repl)
        if self.viter is not None:
            self.viter = repl.get(self.viter, self.viter)

    def retarget(self, old: Block, new: Block) -> None:
        if self.exhausted is old:
            self.exhausted = new
        if self.body is old:
            self.body = new


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Raise(Term):
    """
    RAISE_VARARGS or RERAISE as the interpreter runs it, on the frame as `state` has it: the exception goes out of
    the frame, or through a landing pad to a handler (lowering.ends).
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    state: FrameState = dc.field() | dc.field_options(repr_fn='short')

    def operands(self) -> ta.Sequence[Value]:
        return tuple(self.state.values())

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        self.state = self.state.replaced(repl)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Yield(Term):
    """
    YIELD_VALUE on the frame as `state` has it (lowering.ends): the frame is left as the interpreter leaves it - to
    be resumed by this code (`Dispatch`) or by the interpreter - and the value on top of its stack returned.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    state: FrameState = dc.field() | dc.field_options(repr_fn='short')

    def operands(self) -> ta.Sequence[Value]:
        return tuple(self.state.values())

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        self.state = self.state.replaced(repl)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Send(Term):
    """
    SEND on the frame as `state` has it (lowering.ends): the receiver given the value on top of the stack. To
    `yielded` with what it yielded in that value's place, to `finished` with what it returned.
    """

    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    state: FrameState = dc.field() | dc.field_options(repr_fn='short')
    finished: Block = dc.field() | dc.field_options(repr_fn='short')
    yielded: Block = dc.field() | dc.field_options(repr_fn='short')

    def successors(self) -> ta.Sequence[Block]:
        return (self.finished, self.yielded)

    def operands(self) -> ta.Sequence[Value]:
        return tuple(self.state.values())

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        self.state = self.state.replaced(repl)

    def retarget(self, old: Block, new: Block) -> None:
        if self.finished is old:
            self.finished = new
        if self.yielded is old:
            self.yielded = new


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ResumePoint:
    offset: int  # the bytecode offset the frame's instr_ptr is at
    block: Block = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class SplicedSiteRecord:
    """Measured size and loop/PEA context of one committed outer spliced call site."""

    offset: int
    loop_depth: int
    cond_depth: int
    has_virtual_arg: bool
    pea_saved_ops: int
    lifted_ops: int
    lifted_blocks: int


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Dispatch(Term):
    """
    The ways into code that has more than one - the graph's first block ends in this.

    A generator's code is entered once per resumption (docs/61), wherever the frame was suspended. The frame's
    instr_ptr says where: at the function's first instruction (`start`: its own call), or just past one of the
    instructions it is left by (`resumes`), where the frame is whatever was left there - by this code or by the
    interpreter. Anywhere else, the frame is the interpreter's. Code that is no generator's starts at `start`.

    An exception handler is entered from a landing pad, which has unwound the frame's stack to the handler's
    level and pushed the exception: `handlers`, by the handler's bytecode offset. Nothing jumps there
    from this block; they are its successors because that is where they are entered from - outside.
    """

    start: Block = dc.field() | dc.field_options(repr_fn='short')
    start_offset: int = dc.field() | dc.field_options(unboxed='i32')
    resumes: list[ResumePoint] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    handlers: list[ResumePoint] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    # Where a raise this code elides goes on (ops.Landing): past a handler's match, with the frame as the match
    # would have left it. Entered from the instruction that would have raised - the read that found its attribute
    # absent - and, like a handler, from the frame: by the bytecode offset of the block gone on with.
    landings: list[ResumePoint] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')

    def successors(self) -> ta.Sequence[Block]:
        return (
            self.start,
            *(r.block for r in self.resumes),
            *(r.block for r in self.handlers),
            *(r.block for r in self.landings),
        )

    def retarget(self, old: Block, new: Block) -> None:
        if self.start is old:
            self.start = new
        self.resumes = [ResumePoint(r.offset, new if r.block is old else r.block) for r in self.resumes]
        self.handlers = [ResumePoint(r.offset, new if r.block is old else r.block) for r in self.handlers]
        self.landings = [ResumePoint(r.offset, new if r.block is old else r.block) for r in self.landings]


STATE_TERM_TYPES: tuple[type[Leave | ForIter | Raise | Yield | Send], ...] = (Leave, ForIter, Raise, Yield, Send)
STATE_TERM_SET: frozenset[type[Term]] = frozenset(STATE_TERM_TYPES)

NON_CLOBBERING_TERM_TYPES: tuple[type[Jump | Branch | Return | Leave], ...] = (Jump, Branch, Return, Leave)
NON_CLOBBERING_TERM_SET: frozenset[type[Term]] = frozenset(NON_CLOBBERING_TERM_TYPES)


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Block:
    number: int = dc.field() | dc.field_options(unboxed='i32')
    note: str = ''
    phis: list[Phi] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    ops: list[Op] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    term: Term | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    # a phi's incoming values are in this order
    preds: list[Block] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    loop: bool = False  # in a loop's body

    @property
    def name(self) -> str:
        return f'b{self.number}'

    def successors(self) -> ta.Sequence[Block]:
        return self.term.successors() if self.term is not None else ()


@dc.dataclass(eq=False, kw_only=True, slots=True)
class Graph:
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    nlocalsplus: int
    entry: Block = dc.field() | dc.field_options(repr_fn='short')
    argcount: int = 0
    blocks: list[Block] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    next_value: int = 0
    # objects the lowered code refers to by address and the code object does not keep alive itself: the compiled
    # code's metadata holds them for as long as the code
    pins: list[ta.Any] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    # `id(tup)` for tuples synthesized during lifting on `paal-scratch` (e.g. `classes_asked_about`): lowered via a
    # deferred 8-byte cell populated with a clean-heap tuple on commit so scratch GC pages are never pinned.
    synth_tuples: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    # lifted to read the frame again after anything that can run Python, asking nothing (the lifter's `observed`)
    observed: bool = False
    # The instructions (by offset) lifted as themselves whatever the profile says: code made from an earlier graph
    # kept leaving for the interpreter there (the engine's storms). A pass must not put a way out back at one.
    despecialized: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    # CALL/CALL_KW offsets with `Callees` recording `kind == 'never'` (0 executions during tier-1 profiling):
    # eligible for cold-branch frameless bailout so never-taken error/resize calls never disqualify the hot path.
    never_called: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    # Offsets of unprofiled ops (0 tier-1 samples in Receivers / OperandTypes): eligible for cold-loop bailout.
    never_profiled: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    # calls of known functions left as calls for want of the callee's profile - which a later compile may have
    held_back: int = 0
    # the instructions (by offset) whose place a body spliced in has taken, with ways out of its own (docs/79): what
    # a leave counted there is - a way out of the body, which the engine holds against the site's executions
    # before it gives the splice up (docs/81)
    spliced: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    # Committed outer splice site measurements (used by post-lift retraction and structured diagnostics).
    spliced_records: list[SplicedSiteRecord] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    # Outer call offsets retracted on a bounded re-lift (e.g. frameless block rescue or overshoot).
    retracted_spliced: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    # Append-only lists tracking every Block and Phi ever created on this graph (including pruned dead-loop blocks and
    # detached/dead phis) so `dispose()` breaks 100% of non-GC IR cycles immediately by refcounting.
    _all_blocks: list[Block] = dc.field(default_factory=list, repr=False, compare=False)
    _all_phis: list[Phi] = dc.field(default_factory=list, repr=False, compare=False)
    # Class-level attribute/method/property/dunder/super/ctor assumptions baked behind type-version guards:
    # `(kind, cls, attr, expected_obj, flag, extra_obj, extra_str)`. Consumed by `paal/hir/vault` to emit
    # `ClassAttrCheck` validation records so Process 2 rejects stale artifacts after Process-1 class mutations.
    class_assumptions: list[tuple[str, type, str, ta.Any, bool, ta.Any, str]] = (
        dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    )
    # True when compiling a relocatable Vault artifact: passes restrict immortality assumptions to objects
    # guaranteed immortal in every CPython 3.15t process (both `.pyc` and cold `.py` source imports).
    relocating: bool = False

    def __post_init__(self) -> None:
        if self.blocks:
            self._all_blocks.extend(self.blocks)
        if self.entry is not None and self.entry not in self._all_blocks:
            self._all_blocks.append(self.entry)

    def add(self, value: Value) -> Value:
        value.number = self.next_value
        self.next_value += 1
        if isinstance(value, Phi):
            self._all_phis.append(value)
        return value

    def new_block(self, note: str = '') -> Block:
        b = Block(number=len(self.blocks), note=note)
        self.blocks.append(b)
        self._all_blocks.append(b)
        return b

    def values(self) -> ta.Iterator[Value]:
        for b in self.blocks:
            yield from b.phis
            yield from b.ops

    def replace(self, repl: ta.Mapping[Value, Value]) -> None:
        """Every use of a key of `repl` becomes a use of its value (chains followed)."""

        if not repl:
            return
        closed: dict[Value, Value] = {}
        for old in repl:
            new = repl[old]
            seen = {old}
            while new in repl and new not in seen:
                seen.add(new)
                new = repl[new]

            closed[old] = new

        for b in self.blocks:
            for phi in b.phis:
                phi.replace_operands(closed)
            for op in b.ops:
                if op.state is not None:
                    op.args = [closed.get(v, v) for v in op.args]
                    op.state = op.state.replaced(closed)
                else:
                    op.replace_operands(closed)
            if b.term is not None:
                term = b.term
                if isinstance(term, STATE_TERM_TYPES):
                    term.state = term.state.replaced(closed)
                else:
                    term.replace_operands(closed)

    def reachable(self) -> list[Block]:
        """The blocks reachable from the entry, in reverse postorder."""

        seen: set[int] = set()
        post: list[Block] = []
        stack: list[tuple[Block, int]] = [(self.entry, 0)]
        seen.add(id(self.entry))
        while stack:
            block, i = stack.pop()
            succs = block.successors()
            if i < len(succs):
                stack.append((block, i + 1))
                nxt = succs[i]
                if id(nxt) not in seen:
                    seen.add(id(nxt))
                    stack.append((nxt, 0))
            else:
                post.append(block)

        post.reverse()
        return post

    def truncate_blocks(self, mark: int) -> None:
        """Dispose and remove blocks from `mark` onward, breaking Block <-> Term / Phi cycles immediately."""

        blocks = self.blocks
        for i in range(mark, len(blocks)):
            block = blocks[i]
            block.preds.clear()
            for phi in block.phis:
                phi.incoming.clear()
            block.phis.clear()
            block.ops.clear()
            block.term = None
        del blocks[mark:]

    def dispose(self) -> None:
        """Break Block <-> Term / Phi cycles across every block and phi ever allocated on this graph."""

        for block in self._all_blocks:
            block.preds.clear()
            for phi in block.phis:
                phi.incoming.clear()
            block.phis.clear()
            block.ops.clear()
            block.term = None
        for block in self.blocks:
            block.preds.clear()
            for phi in block.phis:
                phi.incoming.clear()
            block.phis.clear()
            block.ops.clear()
            block.term = None
        for phi in self._all_phis:
            phi.incoming.clear()
        self.blocks.clear()
        self.entry = None  # type: ignore[assignment]
        self._all_blocks.clear()
        self._all_phis.clear()
        self.pins.clear()
        self.class_assumptions.clear()

    def __del__(self) -> None:
        if self._all_blocks or self._all_phis or self.blocks:
            self.dispose()


def dominators(order: ta.Sequence[Block]) -> dict[Block, Block | None]:
    """Each block's immediate dominator (None for the entry), for blocks given in reverse postorder."""

    index = {b: i for i, b in enumerate(order)}
    idom: dict[Block, Block | None] = {order[0]: None}

    def meet(a: Block, b: Block) -> Block:
        while a is not b:
            while index[a] > index[b]:
                a = ta.cast(Block, idom[a])
            while index[b] > index[a]:
                b = ta.cast(Block, idom[b])

        return a

    changed = True
    while changed:
        changed = False
        for b in order[1:]:
            new: Block | None = None
            for p in b.preds:
                if p not in index or (p not in idom and p is not order[0]):
                    continue
                new = p if new is None else meet(p, new)

            if new is not None and idom.get(b) is not new:
                idom[b] = new
                changed = True

    return idom


def dominates(idom: ta.Mapping[Block, Block | None], a: Block, b: Block) -> bool:
    cur: Block | None = b
    while cur is not None:
        if cur is a:
            return True
        cur = idom.get(cur)

    return False


##
# Immortality checks (live vs portable across `.pyc` and cold `.py` imports)


_RAW_IS_IMMORTAL: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)
_OBJ_LAYOUT = object_layout()
_SMALL_INT_LO: int = -_OBJ_LAYOUT.small_int_neg_count
_SMALL_INT_HI: int = _OBJ_LAYOUT.small_int_pos_count


def is_portably_immortal(obj: object) -> bool:
    """
    True iff `obj` is guaranteed immortal in every CPython 3.15t process, regardless of whether modules were imported
    from precompiled `.pyc` files (where `marshal` immortalizes `co_consts`) or cold `.py` sources (where
    `builtins.compile()` suppresses `co_consts` immortalization for `tuple`/`bytes`/`slice`/`frozenset`/`float`/
    `complex`/non-small `int`).
    """

    if not _RAW_IS_IMMORTAL(obj):
        return False

    if obj is None or obj is True or obj is False or obj is Ellipsis or obj is NotImplemented:
        return True

    tp = type(obj)
    if tp is int:
        return _SMALL_INT_LO <= ta.cast(int, obj) < _SMALL_INT_HI

    if tp is str:
        return sys.intern(ta.cast(str, obj)) is obj

    if tp is tuple:
        return len(ta.cast('tuple[object, ...]', obj)) == 0

    if tp is bytes:
        return len(ta.cast(bytes, obj)) == 0

    # Static C types (`int`, `str`, `list`, `dict`, ...) are statically immortal across all processes;
    # heap types fail `_RAW_IS_IMMORTAL(obj)` above unless marked `Py_TPFLAGS_IMMORTALTYPE`.
    return isinstance(obj, type)


def is_graph_immortal(graph: Graph, obj: object) -> bool:
    """Immortality check respecting `graph.relocating` (portable subset for Vault compiles, live check otherwise)."""

    if graph.relocating:
        return is_portably_immortal(obj)
    return _RAW_IS_IMMORTAL(obj)
