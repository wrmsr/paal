"""
The arm64 operand vocabulary: everything that may appear in an Arm64Instruction's operand tuple. Memory operands are
distinct types per addressing mode (offset vs pre/post-index) so each load/store form can state exactly what it accepts.
"""
import enum
import typing as ta

from ....utils import check
from ....utils import dataclasses as dc
from ....utils.enum import Enum
from ...labels import Label
from ...relocations import SymbolRef
from .registers import Arm64Register
from .registers import Arm64RegisterKind


type Arm64Operand = ta.Union[  # noqa
    Arm64Register,
    int,
    SymbolRef,
    Label,
    Arm64Condition,
    Arm64Barrier,
    Arm64BtiKind,
    Arm64SysReg,
    Arm64RegShift,
    Arm64ShiftedImmediate,
    Arm64MemOffset,
    Arm64MemPreIndex,
    Arm64MemPostIndex,
    Arm64MemReg,
    Arm64VecElem,
    Arm64VecRegList,
]


##


class Arm64Condition(Enum):
    EQ = 0
    NE = 1
    CS = 2
    CC = 3
    MI = 4
    PL = 5
    VS = 6
    VC = 7
    HI = 8
    LS = 9
    GE = 10
    LT = 11
    GT = 12
    LE = 13
    AL = 14
    NV = 15

    @property
    def inverted(self) -> Arm64Condition:
        check.state(self.value < 14, 'al/nv have no meaningful inversion')

        return Arm64Condition(self.value ^ 1)


class Arm64Barrier(Enum):
    """`dmb` barrier domains (the CRm field); only the subset we use."""

    ISHLD = 0b1001
    ISHST = 0b1010
    ISH = 0b1011
    SY = 0b1111


class Arm64BtiKind(Enum):
    """`bti` target kinds (the hint op2<7:6> bits)."""

    NONE = 0b00
    C = 0b01
    J = 0b10
    JC = 0b11


class Arm64SysReg(Enum):
    """System register encodings for `mrs` (bits 19:5: op0[0]:op1:CRn:CRm:op2)."""

    TPIDR_EL0 = 0x5e82  # op0=3 (low bit 1), op1=3, CRn=13, CRm=0, op2=2
    TPIDRRO_EL0 = 0x5e83  # op0=3 (low bit 1), op1=3, CRn=13, CRm=0, op2=3


class Arm64ShiftKind(Enum):
    LSL = 0
    LSR = 1
    ASR = 2


class Arm64VecElemKind(Enum):
    """Element width for indexed NEON vector lane operands (`vN.<elem>[lane]`)."""

    B = enum.auto()  # 8-bit lane (.b[0..15])
    H = enum.auto()  # 16-bit lane (.h[0..7])
    S = enum.auto()  # 32-bit lane (.s[0..3])
    D = enum.auto()  # 64-bit lane (.d[0..1])


_VEC_ELEM_LANES: ta.Mapping[Arm64VecElemKind, int] = frozendict({
    Arm64VecElemKind.B: 16,
    Arm64VecElemKind.H: 8,
    Arm64VecElemKind.S: 4,
    Arm64VecElemKind.D: 2,
})


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Arm64RegShift:
    """The optional shift on the second register of an arithmetic instruction."""

    kind: Arm64ShiftKind
    amount: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Arm64ShiftedImmediate:
    """
    A `#imm, lsl #shift` immediate pair, as used by the wide moves (shift 0/16/32/48) and add/sub (shift 0/12).
    Which (value, shift) combinations are legal is each instruction field's business.
    """

    value: int
    shift: int = 0

    def __post_init__(self) -> None:
        if self.value < 0:
            raise ValueError(f'shifted immediate value must be non-negative: {self.value}')
        if self.shift < 0:
            raise ValueError(f'shifted immediate shift must be non-negative: {self.shift}')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Arm64MemOffset:
    """`[base]` / `[base, #offset]` / `[base, #:lo12:sym]`-style addressing."""

    base: Arm64Register
    offset: int | SymbolRef = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Arm64MemPreIndex:
    """`[base, #offset]!` addressing."""

    base: Arm64Register
    offset: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Arm64MemPostIndex:
    """`[base], #offset` addressing."""

    base: Arm64Register
    offset: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Arm64MemReg:
    """`[base, index]` or `[base, index, lsl #shift]` register-offset addressing."""

    base: Arm64Register
    index: Arm64Register
    shift: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Arm64VecElem:
    """An indexed NEON vector register lane, e.g. `v0.d[0]` or `v15.d[1]`."""

    index: int
    elem: Arm64VecElemKind
    lane: int

    def __post_init__(self) -> None:
        if not (0 <= self.index < 32):
            raise ValueError(f'vector register index out of range: {self.index}')
        max_lanes = _VEC_ELEM_LANES[self.elem]
        if not (0 <= self.lane < max_lanes):
            raise ValueError(f'vector lane out of range for .{self.elem.name.lower()}: {self.lane}')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Arm64VecRegList:
    """A consecutive NEON vector register list, e.g. `{v0.16b}` or `{v31.16b, v0.16b}` (wraps mod 32)."""

    start: int
    count: int
    kind: Arm64RegisterKind

    def __post_init__(self) -> None:
        if not (0 <= self.start < 32):
            raise ValueError(f'vector register list start out of range: {self.start}')
        if not (1 <= self.count <= 4):
            raise ValueError(f'vector register list count out of range: {self.count}')
