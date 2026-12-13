"""
An Amd64Instruction is one machine instruction: an AT&T mnemonic (width-suffixed where the width is not implied by a
register operand - addq/movl/...) plus typed operands in AT&T source order (source first, destination last).
"""
from ...utils import dataclasses as dc
from .operands import Amd64Operand


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, unboxed='auto')
class Amd64Instruction:
    mnemonic: str
    operands: tuple[Amd64Operand, ...] = ()
    lock: bool = False  # the 0xF0 lock prefix, for atomic read-modify-write on a memory operand

    def __repr__(self) -> str:
        lk = 'lock ' if self.lock else ''
        return f'{self.__class__.__name__}({lk}{self.mnemonic!r}, {", ".join(map(repr, self.operands))})'
