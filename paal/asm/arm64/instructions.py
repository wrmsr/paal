"""
An Arm64Instruction is the central currency: one machine instruction as a mnemonic plus typed operands. The encoder,
decoder, printer, text parser, and fluent assembler all produce or consume these.

Mnemonics are the canonical lowercase spellings, including condition-suffixed branch forms ('b.eq') - conditional
branches are distinct mnemonics, while instructions taking a condition *operand* (cset, csel) carry an Arm64Condition in
their operand tuple.
"""
from ...utils import dataclasses as dc
from .operands import Arm64Operand


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Arm64Instruction:
    mnemonic: str
    operands: tuple[Arm64Operand, ...] = ()

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self.mnemonic!r}, {", ".join(map(repr, self.operands))})'
