"""
The MIR node hierarchy: a type-based (Java-style) mirror of the slice of QBE IL the baseline tier emits. These are plain
data nodes - the renderer turns a Function into QBE IL for qbe, as records its Builder takes or as the equivalent
text (render.py, docs/56). The hierarchy, not a `kind` enum, is the discriminator: render/lowering code branches on
`isinstance`.

This is deliberately the minimum QBE needed for v1 (loads/stores, integer arithmetic for address math, direct and
indirect calls, and the jmp/jnz/ret terminators), grown as the tiers needed more.
"""
import typing as ta

from ..utils import dataclasses as dc
from ..utils.arena import Arena
from ..utils.arena import arena_clear_list
from ..utils.enum import Enum


##


class Ty(Enum):
    """
    The QBE base types v1 uses: a 64-bit long (pointers, _PyStackRef), a 32-bit word (oparg, bools), and a 64-bit
    double (float-arithmetic fast path: the unboxed ob_fval, passed to/from PyFloat_FromDouble in an FP register).
    """

    W = 'w'
    L = 'l'
    S = 's'
    D = 'd'


##
# values (instruction operands)


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True)
class Value:
    """Base for anything that can appear as an operand."""


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
@dc.class_extra_options(cache_hash=True)
class Temp(Value):
    """An SSA temporary, rendered ``%name``."""

    name: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
@dc.class_extra_options(cache_hash=True)
class Const(Value):
    """An integer constant (including full 64-bit addresses baked in at compile time)."""

    value: int


##
# instructions (a body element; may define a result Temp)


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True)
class Inst:
    """Base for non-terminator instructions."""

    if ta.TYPE_CHECKING:
        @property
        def dst(self) -> Temp | None: ...


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed='auto')
class Comment(Inst):
    """
    A diagnostic note, rendered ``# text`` (the comments switch, docs/47). It defines and uses nothing: every pass lets
    it through, and qbe either drops it or carries it to the asm beside its block's label - the code is the same.

    `heading`: it says what the code after it is part of (an instruction of hir's graph), and is said again at the top
    of every block opened under it - by the builder, by an expansion - since a block is laid out where the backend
    puts it, a cold one after everything, and the asm's reader (x/hirlines.py) knows a block only by its comments.
    """

    dst: ta.ClassVar[Temp | None] = None
    text: str
    heading: bool = False


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Copy(Inst):
    dst: Temp
    ty: Ty
    src: Value


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Bin(Inst):
    """Base for two-operand arithmetic; the concrete subclass carries the QBE mnemonic in ``op``."""

    dst: Temp
    ty: Ty
    lhs: Value
    rhs: Value

    op: ta.ClassVar[str]


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Add(Bin):
    op = 'add'


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Sub(Bin):
    op = 'sub'


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Mul(Bin):
    op = 'mul'


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Div(Bin):
    op = 'div'  # signed for integers; IEEE division for d/s


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Udiv(Bin):
    op = 'udiv'  # unsigned integer division


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Rem(Bin):
    op = 'rem'  # signed integer remainder


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Urem(Bin):
    op = 'urem'  # unsigned integer remainder


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class And(Bin):
    op = 'and'


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Or(Bin):
    op = 'or'


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Xor(Bin):
    op = 'xor'


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Shl(Bin):
    op = 'shl'


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Sar(Bin):
    op = 'sar'  # arithmetic shift right


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Shr(Bin):
    op = 'shr'  # logical shift right


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Cmp(Inst):
    """
    A QBE comparison: ``dst = op lhs, rhs`` producing a 0/1 in ``ty`` (w or l). ``op`` carries the full type-suffixed
    mnemonic (``cnew``/``ceqw``/``ceql``/``csltw``/...) so the operand width is in the mnemonic, the result in ``ty``.
    Renders exactly like a Bin; kept a distinct node because ``op`` is per-instance, not a subclass constant.
    """

    dst: Temp
    ty: Ty
    op: str
    lhs: Value
    rhs: Value


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Load(Inst):
    """
    Load from ``addr`` into a ``ty``-sized dst. ``op`` overrides the QBE load mnemonic (default ``load{ty}``); e.g.
    ``loaduw`` loads a 32-bit value zero-extended into an ``l`` dst - to unbox a PyLong digit without over-reading.
    ``atomic`` marks a relaxed/acquire atomic load for TSan instrumentation (no-op on normal builds).
    """

    dst: Temp
    ty: Ty
    addr: Value
    op: str | None = None
    atomic: ta.Literal['relaxed', 'acquire'] | None = None


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Store(Inst):
    """
    Store a ``ty``-sized value to ``addr`` (rendered ``storel``/``storew``). ``op`` overrides the QBE store mnemonic,
    for a narrower store of a ``w`` value: ``storeh`` (16 bits), ``storeb`` (8). ``atomic`` marks a relaxed/release
    atomic store for TSan instrumentation (no-op on normal builds).
    """

    dst: ta.ClassVar[Temp | None] = None
    ty: Ty
    val: Value
    addr: Value
    op: str | None = None
    atomic: ta.Literal['relaxed', 'release'] | None = None


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class RetAddr(Inst):
    """Read the caller's return address (``__builtin_return_address(0)``) into a 64-bit temp."""

    dst: Temp


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class CasB(Inst):
    """
    Atomic byte compare-and-swap: ``dst =w casb addr, packed`` where ``packed = (desired << 8) | expected`` is a
    compile-time constant (``0 <= expected, desired <= 255``). Returns 1 if ``*(uint8_t*)addr == expected`` and was
    atomically replaced with ``desired``, else 0.
    """

    dst: Temp
    addr: Value
    packed: Value


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Conv(Inst):
    """
    A unary conversion (QBE ``%dst =<ty> <op> <src>``). Used for ``sltof`` - a signed 64-bit int to an IEEE double -
    when a mixed ``int OP float`` coerces its integer operand before the machine float op, and ``cast`` - a double's
    bits as an int.
    """

    dst: Temp
    ty: Ty
    op: str
    src: Value


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed='auto')
class Alloc(Inst):
    """
    Stack-allocate ``size`` bytes (8-aligned) in the function's frame; ``dst`` is a pointer to it. QBE requires these in
    the start block. Used for the trace optimizer's loop-carried scratch: GC-invisible per-invocation storage for an
    unboxed int held across a loop back-edge (a baked static buffer would race across threads in free-threaded builds,
    so it must be stack-local).
    """

    dst: Temp
    size: int = 8


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Arg:
    """One argument of a call: its type and value."""

    ty: Ty
    val: Value


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Call(Inst):
    """A call through ``fn`` (a Temp holding an address, or a Const address). ``dst``/``ty`` are None for void calls."""

    dst: Temp | None
    ty: Ty | None
    fn: Value
    args: tuple[Arg, ...]


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class ColdCall(Inst):
    """
    Resuming cold stackmap call lowered to QBE ``coldmap``: observes ``vals`` with zero hot-path register pressure and
    invokes ``handler(ctx, fp, reg_save, site_id)``, returning its 64-bit result in ``dst`` (when non-None).
    """

    dst: Temp | None
    site_id: int
    handler: int
    ctx: int
    vals: tuple[Value, ...]
    handler_sym: str | None = None
    handler_off: int = 0
    handler_indirect: bool = False
    ctx_sym: str | None = None
    ctx_off: int = 0
    ctx_indirect: bool = False


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Phi(Inst):
    """
    An SSA join: ``dst`` takes the value of the incoming edge control arrived by - ``incoming`` is ((pred label, value),
    ...). QBE requires phis at the head of their block. Values otherwise flow between blocks through memory (the frame);
    phis are for the expansions' own diamonds, whose arms compute one value differently.
    """

    dst: Temp
    ty: Ty
    incoming: tuple[tuple[str, Value], ...]


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Macro(Inst):
    """
    A semantic instruction with no QBE spelling of its own: an operation of the *runtime* (a _PyStackRef close, a
    refcount, a frame-field update) rather than of the machine. Optimization passes reason about these directly - what a
    close means is visible here, where after expansion it would be a scatter of loads, compares and branches - and a
    legalization pass then expands each into plain MIR before rendering. The renderer refuses any that remain.

    Uniform shape so passes can walk defs/uses without knowing every subclass: an optional result and a tuple of
    operands. Concrete macros (and their expansions) live with the runtime they model - see paal/cpy.
    """

    dst: Temp | None
    args: tuple[Value, ...]

    # True if the op may run arbitrary code or reach a safepoint (GC, another thread's stop-the-world): anything that
    # can observe the frame. Passes that drop or sink frame-state updates must keep them ahead of every such op.
    observes_frame: ta.ClassVar[bool] = True


##
# terminators (every block ends in exactly one)


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True)
class Term:
    """Base for block terminators."""


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Jmp(Term):
    target: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Jnz(Term):
    cond: Value
    if_true: str
    if_false: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Ret(Term):
    value: Value | None


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class ColdExit(Term):
    """
    Terminating cold stackmap exit lowered to QBE ``coldexit``: observes ``vals`` with zero hot-path register pressure,
    invokes ``handler(ctx, fp, reg_save, site_id)``, and returns its 64-bit result from the enclosing function.
    """

    site_id: int
    handler: int
    ctx: int
    vals: tuple[Value, ...]
    handler_sym: str | None = None
    handler_off: int = 0
    handler_indirect: bool = False
    ctx_sym: str | None = None
    ctx_off: int = 0
    ctx_indirect: bool = False


##
# structure


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed='auto')
class Block:
    label: str
    insts: list[Inst] = dc.field(default_factory=list)
    term: Term | None = None
    # a cold block (docs/54): a guard's miss, a generic fallback, a deopt, an error pad - rendered after every hot
    # block, so the hot path is contiguous machine code (every block ends in its own terminator: order is layout only)
    cold: bool = False
    # a block of a loop's body, as its producer saw it (docs/56): code that runs many times per entry of the function,
    # where an expansion's inline fast path pays for its size. A policy hint for the passes; never rendered.
    loop: bool = False


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Param:
    ty: Ty
    temp: Temp


@dc.dataclass(slots=True)
class Function:
    name: str
    ret: Ty | None
    params: list[Param]
    blocks: list[Block] = dc.field(default_factory=list)

    # facts a producer records for passes (e.g. the frame layout the lowering used); never rendered
    meta: dict[str, ta.Any] = dc.field(default_factory=dict)
    arena: Arena = dc.field(default_factory=Arena, repr=False, compare=False)

    def dispose(self, *, close_arena: bool = True) -> None:
        for b in self.blocks:
            arena_clear_list(b.insts)
            b.term = None
        arena_clear_list(self.blocks)
        self.params.clear()
        self.meta.clear()
        if close_arena:
            self.arena.close()

    def __del__(self) -> None:
        if self.blocks or self.params:
            # Break cycles here; `Arena.__dealloc__` closes `self.arena` safely even if GC runs on a foreign thread.
            self.dispose(close_arena=False)
