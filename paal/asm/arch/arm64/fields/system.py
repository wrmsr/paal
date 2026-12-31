"""Condition-code, barrier, BTI, and system-register operand fields for arm64."""
import typing as ta

from .....utils import check
from .....utils import dataclasses as dc
from ....errors import DecodingError
from ..operands import Arm64Barrier
from ..operands import Arm64BtiKind
from ..operands import Arm64Condition
from ..operands import Arm64SysReg
from .base import Arm64OperandField
from .base import EncodedOperand


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class CondField(Arm64OperandField):
    """A condition-code operand (cset/csel/csinc); `invert` handles cset's inverted-condition encoding."""

    shift: int
    invert: bool = False

    @property
    def bit_mask(self) -> int:
        return 0b1111 << self.shift

    def matches(self, v: ta.Any) -> bool:
        if not isinstance(v, Arm64Condition):
            return False
        return not self.invert or v.value < 14  # al/nv cannot be inverted

    def encode(self, v: ta.Any) -> EncodedOperand:
        c = check.isinstance(v, Arm64Condition)
        if self.invert:
            c = c.inverted
        return c.value << self.shift, None

    def decode(self, word: int) -> ta.Any:
        c = Arm64Condition((word >> self.shift) & 0b1111)
        if self.invert:
            if c.value >= 14:
                raise DecodingError('al/nv condition in inverted-condition alias')
            c = c.inverted
        return c


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class BarrierField(Arm64OperandField):
    @property
    def bit_mask(self) -> int:
        return 0b1111 << 8

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Arm64Barrier)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.isinstance(v, Arm64Barrier).value << 8, None

    def decode(self, word: int) -> ta.Any:
        v = (word >> 8) & 0b1111
        try:
            return Arm64Barrier(v)
        except ValueError:
            raise DecodingError(f'unsupported barrier domain: {v:#x}') from None


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class BtiField(Arm64OperandField):
    @property
    def bit_mask(self) -> int:
        return 0b11 << 6

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Arm64BtiKind)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.isinstance(v, Arm64BtiKind).value << 6, None

    def decode(self, word: int) -> ta.Any:
        return Arm64BtiKind((word >> 6) & 0b11)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class SysRegField(Arm64OperandField):
    """System register field in `mrs` (bits 19:5)."""

    @property
    def bit_mask(self) -> int:
        return 0x7fff << 5

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Arm64SysReg)

    def encode(self, v: ta.Any) -> EncodedOperand:
        return check.isinstance(v, Arm64SysReg).value << 5, None

    def decode(self, word: int) -> ta.Any:
        v = (word >> 5) & 0x7fff
        try:
            return Arm64SysReg(v)
        except ValueError:
            raise DecodingError(f'unsupported system register: {v:#x}') from None
