"""Register and shifted-register operand fields for arm64."""
import typing as ta

from .....utils import check
from .....utils import dataclasses as dc
from ....errors import DecodingError
from ..operands import Arm64RegShift
from ..operands import Arm64ShiftKind
from ..operands import Arm64VecElem
from ..operands import Arm64VecElemKind
from ..operands import Arm64VecRegList
from ..registers import Arm64Register
from ..registers import Arm64RegisterKind
from ..registers import find_register
from .base import Arm64OperandField
from .base import EncodedOperand


##


_GP_BASE_KINDS: ta.AbstractSet[Arm64RegisterKind] = frozenset([
    Arm64RegisterKind.X,
    Arm64RegisterKind.W,
])

_FP_KINDS: ta.AbstractSet[Arm64RegisterKind] = frozenset([
    Arm64RegisterKind.B,
    Arm64RegisterKind.H,
    Arm64RegisterKind.S,
    Arm64RegisterKind.D,
    Arm64RegisterKind.Q,
    Arm64RegisterKind.V8B,
    Arm64RegisterKind.V16B,
    Arm64RegisterKind.V4H,
    Arm64RegisterKind.V8H,
    Arm64RegisterKind.V2S,
    Arm64RegisterKind.V4S,
    Arm64RegisterKind.V2D,
])


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class RegField(Arm64OperandField):
    """
    A 5-bit register number. `base` is the register kind for numbers 0..30 (or 0..31 for fp views); `alt31` is what
    number 31 means here (SP/WSP or XZR/WZR), or None if 31 is not allowed.
    """

    shift: int
    base: Arm64RegisterKind
    alt31: Arm64RegisterKind | None = None

    def __post_init__(self) -> None:
        check.arg(self.base in _GP_BASE_KINDS or (self.base in _FP_KINDS and self.alt31 is None))

    @property
    def bit_mask(self) -> int:
        return 0b11111 << self.shift

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, Arm64Register):
            return False
        return v.kind is self.base or (self.alt31 is not None and v.kind is self.alt31)

    def encode(self, v: ta.Any) -> EncodedOperand:
        r = check.isinstance(v, Arm64Register)
        return r.index << self.shift, None

    def decode(self, word: int) -> ta.Any:
        idx = (word >> self.shift) & 0b11111
        if idx == 31 and self.base in _GP_BASE_KINDS:
            if self.alt31 is None:
                raise DecodingError(f'register number 31 not allocated at bit {self.shift}')
            return find_register(self.alt31, 31)
        return find_register(self.base, idx)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class DupRegField(Arm64OperandField):
    """
    A 5-bit register encoded identically at two bit offsets (used for the `ror` alias of `extr Rd, Rn, Rn, #s` and the
    NEON `mov Vd.16b, Vn.16b` alias of `orr Vd.16b, Vn.16b, Vn.16b`).
    """

    shift1: int
    shift2: int
    base: Arm64RegisterKind
    alt31: Arm64RegisterKind | None = None

    def __post_init__(self) -> None:
        check.arg(self.base in _GP_BASE_KINDS or (self.base in _FP_KINDS and self.alt31 is None))

    @property
    def bit_mask(self) -> int:
        return (0b11111 << self.shift1) | (0b11111 << self.shift2)

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, Arm64Register):
            return False
        return v.kind is self.base or (self.alt31 is not None and v.kind is self.alt31)

    def encode(self, v: ta.Any) -> EncodedOperand:
        r = check.isinstance(v, Arm64Register)
        return (r.index << self.shift1) | (r.index << self.shift2), None

    def decode(self, word: int) -> ta.Any:
        idx1 = (word >> self.shift1) & 0b11111
        idx2 = (word >> self.shift2) & 0b11111
        if idx1 != idx2:
            raise DecodingError('duplicated register fields disagree')
        if idx1 == 31 and self.base in _GP_BASE_KINDS:
            if self.alt31 is None:
                raise DecodingError(f'register number 31 not allocated at bit {self.shift1}')
            return find_register(self.alt31, 31)
        return find_register(self.base, idx1)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class VecElemField(Arm64OperandField):
    """An indexed NEON vector element (`vN.d[lane]`), packing a 5-bit register index and lane bits."""

    reg_shift: int
    lane_shift: int
    lane_bits: int
    elem: Arm64VecElemKind

    @property
    def bit_mask(self) -> int:
        return (0b11111 << self.reg_shift) | (((1 << self.lane_bits) - 1) << self.lane_shift)

    def matches(self, v: ta.Any) -> bool:
        return (
            isinstance(v, Arm64VecElem) and
            v.elem is self.elem and
            0 <= v.index < 32 and
            0 <= v.lane < (1 << self.lane_bits)
        )

    def encode(self, v: ta.Any) -> EncodedOperand:
        e = check.isinstance(v, Arm64VecElem)
        return (e.index << self.reg_shift) | (e.lane << self.lane_shift), None

    def decode(self, word: int) -> Arm64VecElem:
        reg = (word >> self.reg_shift) & 0b11111
        lane = (word >> self.lane_shift) & ((1 << self.lane_bits) - 1)
        return Arm64VecElem(reg, self.elem, lane)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class VecRegListField(Arm64OperandField):
    """A consecutive NEON vector register list (`{vn.16b, ...}`), encoding the start register index."""

    shift: int
    count: int
    kind: Arm64RegisterKind

    def __post_init__(self) -> None:
        check.arg(self.kind in _FP_KINDS)
        check.arg(1 <= self.count <= 4)

    @property
    def bit_mask(self) -> int:
        return 0b11111 << self.shift

    def matches(self, v: ta.Any) -> bool:
        return (
            isinstance(v, Arm64VecRegList) and
            v.count == self.count and
            v.kind is self.kind and
            0 <= v.start < 32
        )

    def encode(self, v: ta.Any) -> EncodedOperand:
        vl = check.isinstance(v, Arm64VecRegList)
        return vl.start << self.shift, None

    def decode(self, word: int) -> Arm64VecRegList:
        return Arm64VecRegList((word >> self.shift) & 0b11111, self.count, self.kind)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class RegShiftField(Arm64OperandField):
    """Add/sub shifted register. Bit 15 must be clear in the word form."""

    width: int

    @property
    def bit_mask(self) -> int:
        return (3 << 22) | ((self.width - 1) << 10)

    def matches(self, v: ta.Any) -> bool:
        return (
            isinstance(v, Arm64RegShift) and
            isinstance(v.kind, Arm64ShiftKind) and
            type(v.amount) is int and
            0 <= v.amount < self.width
        )

    def bits(self, v: Arm64RegShift) -> int | None:
        if not self.matches(v):
            return None
        return (v.kind.value << 22) | (v.amount << 10)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.not_none(self.bits(v)), None

    def decode(self, word: int) -> Arm64RegShift:
        kind = (word >> 22) & 3
        if kind == 3:
            raise DecodingError('reserved arithmetic register shift')
        return Arm64RegShift(Arm64ShiftKind(kind), (word >> 10) & (self.width - 1))
