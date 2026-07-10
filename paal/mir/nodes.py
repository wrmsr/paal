"""
The MIR node hierarchy: a type-based (Java-style) mirror of the slice of QBE IL the baseline tier emits. These are
plain data nodes - a renderer turns a Function into QBE IL text, which (for now) is handed to the existing pyqbe stack.
The hierarchy, not a `kind` enum, is the discriminator: render/lowering code branches on `isinstance`.

This is deliberately the minimum QBE needed for v1 (loads/stores, integer arithmetic for address math, direct and
indirect calls, and the jmp/jnz/ret terminators). It will grow and, per the plan, eventually build pyqbe IR / pyasm
directly with no text in the middle.
"""
import dataclasses as dc
import enum
import typing as ta


##


class Ty(enum.Enum):
    """The QBE base types v1 uses: a 64-bit long (pointers, _PyStackRef) and a 32-bit word (oparg, bools)."""

    W = 'w'
    L = 'l'


##
# values (instruction operands)


class Value:
    """Base for anything that can appear as an operand."""


@dc.dataclass(frozen=True)
class Temp(Value):
    """An SSA temporary, rendered ``%name``."""

    name: str


@dc.dataclass(frozen=True)
class Const(Value):
    """An integer constant (including full 64-bit addresses baked in at compile time)."""

    value: int


##
# instructions (a body element; may define a result Temp)


class Inst:
    """Base for non-terminator instructions."""


@dc.dataclass(frozen=True)
class Copy(Inst):
    dst: Temp
    ty: Ty
    src: Value


@dc.dataclass(frozen=True)
class Bin(Inst):
    """Base for two-operand arithmetic; the concrete subclass carries the QBE mnemonic in ``op``."""

    dst: Temp
    ty: Ty
    lhs: Value
    rhs: Value

    op: ta.ClassVar[str]


class Add(Bin):
    op = 'add'


class Sub(Bin):
    op = 'sub'


class Mul(Bin):
    op = 'mul'


@dc.dataclass(frozen=True)
class Cmp(Inst):
    """A QBE comparison: ``dst = op lhs, rhs`` producing a 0/1 in ``ty`` (w or l). ``op`` carries the full type-suffixed
    mnemonic (``cnew``/``ceqw``/``ceql``/``csltw``/...) so the operand width is in the mnemonic, the result in ``ty``.
    Renders exactly like a Bin; kept a distinct node because ``op`` is per-instance, not a subclass constant."""

    dst: Temp
    ty: Ty
    op: str
    lhs: Value
    rhs: Value


@dc.dataclass(frozen=True)
class Load(Inst):
    """Load a ``ty``-sized value from ``addr`` (rendered ``loadl``/``loadw``)."""

    dst: Temp
    ty: Ty
    addr: Value


@dc.dataclass(frozen=True)
class Store(Inst):
    """Store a ``ty``-sized value to ``addr`` (rendered ``storel``/``storew``)."""

    ty: Ty
    val: Value
    addr: Value


@dc.dataclass(frozen=True)
class Arg:
    """One argument of a call: its type and value."""

    ty: Ty
    val: Value


@dc.dataclass(frozen=True)
class Call(Inst):
    """A call through ``fn`` (a Temp holding an address, or a Const address). ``dst``/``ty`` are None for void calls."""

    dst: Temp | None
    ty: Ty | None
    fn: Value
    args: tuple[Arg, ...]


##
# terminators (every block ends in exactly one)


class Term:
    """Base for block terminators."""


@dc.dataclass(frozen=True)
class Jmp(Term):
    target: str


@dc.dataclass(frozen=True)
class Jnz(Term):
    cond: Value
    if_true: str
    if_false: str


@dc.dataclass(frozen=True)
class Ret(Term):
    value: Value | None


##
# structure


@dc.dataclass
class Block:
    label: str
    insts: list[Inst] = dc.field(default_factory=list)
    term: Term | None = None


@dc.dataclass(frozen=True)
class Param:
    ty: Ty
    temp: Temp


@dc.dataclass
class Function:
    name: str
    ret: Ty | None
    params: list[Param]
    blocks: list[Block] = dc.field(default_factory=list)
